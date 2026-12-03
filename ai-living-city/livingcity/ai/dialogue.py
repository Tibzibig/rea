"""Gestion des conversations joueur ↔ PNJ.

- Les requêtes à Claude partent dans un thread : le jeu ne se fige jamais.
- Les effets (souvenirs, opinion, prénom appris, actions) sont appliqués au
  monde sur le thread principal, via `poll()`.
- En cas d'échec réseau ou d'absence de clé, le moteur local prend le relais.
"""
from __future__ import annotations

import queue
import threading
from dataclasses import dataclass, field

from ..config import AIConfig
from ..sim.memory import Memory
from . import claude_engine
from .offline import OfflineEngine, detect

TOPIC_LABELS = {"tell_name": "les présentations", "ask_name": "mon prénom", "job": "le travail",
                "directions": "le chemin à suivre", "self": "mes passions", "gossip": "les nouvelles du quartier",
                "family": "mes proches", "money": "l'argent", "memory": "nos rencontres passées",
                "how": "comment je vais", "home": "où j'habite", "compliment": "des compliments",
                "insult": "des insultes", "threat": "des menaces", "activity": "ce que je faisais", "time": "l'heure"}


@dataclass
class Session:
    npc_id: str
    player_id: str
    history: list[dict] = field(default_factory=list)   # {"who": "player"|"npc", "text": ...}
    pending: bool = False
    topics: list[str] = field(default_factory=list)
    affinity_total: int = 0


@dataclass
class Result:
    npc_id: str
    player_id: str
    data: dict
    engine: str


class DialogueManager:
    def __init__(self, world, cfg: AIConfig | None = None):
        self.world = world
        self.cfg = cfg or AIConfig()
        self.offline = OfflineEngine(seed=world.cfg.seed)
        self.claude = None
        self.status = "Moteur local (hors ligne)"
        if self.cfg.provider in ("auto", "claude"):
            try:
                if self.cfg.provider == "claude" or claude_engine.credentials_available():
                    self.claude = claude_engine.ClaudeEngine(self.cfg.model, self.cfg.effort, self.cfg.max_tokens, self.cfg.timeout_s)
                    self.status = f"Claude ({self.cfg.model})"
            except Exception as exc:  # paquet absent ou configuration invalide
                self.status = f"Moteur local (Claude indisponible : {type(exc).__name__})"
        self.sessions: dict[str, Session] = {}
        self._out: queue.Queue[Result] = queue.Queue()
        self._in: queue.Queue = queue.Queue()
        self._worker = threading.Thread(target=self._run, daemon=True)
        self._worker.start()

    # ---------------------------------------------------------------- API
    def open(self, npc, player) -> str:
        s = Session(npc.id, player.id)
        self.sessions[npc.id] = s
        line = self.offline.greeting(self.world, npc, player)
        s.history.append({"who": "npc", "text": line})
        return line

    def say(self, npc, player, text: str) -> bool:
        s = self.sessions.get(npc.id)
        if not s or s.pending or not text.strip():
            return False
        s.pending = True
        for intent, _ in detect(text):
            label = TOPIC_LABELS.get(intent)
            if label and label not in s.topics:
                s.topics.append(label)
        history = list(s.history)
        s.history.append({"who": "player", "text": text})
        profile = claude_engine.build_profile(self.world, npc, player, text) if self.claude else ""
        offline_reply = self.offline.reply(self.world, npc, player, text, history)  # calculé ici (accès au monde)
        self._in.put((npc.id, player.id, profile, history, text, offline_reply))
        return True

    def close(self, npc, player) -> None:
        s = self.sessions.pop(npc.id, None)
        if not s:
            return
        exchanges = sum(1 for h in s.history if h["who"] == "player")
        if exchanges:
            topics = ", ".join(s.topics[:5]) or "de tout et de rien"
            tone = "agréable" if s.affinity_total > 2 else "désagréable" if s.affinity_total < -2 else "banale"
            pname = self.world.known_name(npc, player) or "cette personne"
            npc.memory.add(Memory(self.world.clock.minutes, "talk", player.id,
                                  f"Conversation {tone} avec {pname} ({exchanges} échange{'s' if exchanges > 1 else ''}) ; on a parlé de : {topics}.",
                                  importance=min(7.0, 2 + exchanges * 0.6 + abs(s.affinity_total) * 0.3),
                                  valence=max(-1.0, min(1.0, s.affinity_total / 10))))
        self.world.command(player.id, "end_talk", npc_id=npc.id)

    def poll(self) -> list[Result]:
        """À appeler à chaque image : applique les réponses arrivées."""
        out = []
        while True:
            try:
                r = self._out.get_nowait()
            except queue.Empty:
                break
            self._apply(r)
            out.append(r)
        return out

    # ---------------------------------------------------------------- interne
    def _run(self) -> None:
        while True:
            npc_id, pid, profile, history, text, offline_reply = self._in.get()
            data, engine = None, "local"
            if self.claude is not None:
                try:
                    data = self.claude.reply(profile, history, text)
                    engine = "Claude"
                except Exception as exc:
                    self.status = f"Moteur local (erreur Claude : {type(exc).__name__})"
                    if type(exc).__name__ in ("AuthenticationError", "PermissionDeniedError", "NotFoundError"):
                        self.claude = None
            if data is None:
                data = offline_reply
            self._out.put(Result(npc_id, pid, data, engine))

    def _apply(self, r: Result) -> None:
        w = self.world
        npc = w.by_id[r.npc_id]
        player = w.players[r.player_id]
        d = r.data
        s = self.sessions.get(r.npc_id)
        if s:
            s.pending = False
            s.history.append({"who": "npc", "text": d.get("reply", "…")})
            s.affinity_total += int(d.get("affinity_change", 0))
        delta = int(d.get("affinity_change", 0))
        w.relations.adjust(npc.id, player.id, affinity=delta, trust=delta / 2, familiarity=2.5)
        npc.mood_bias += delta / 60
        emo = d.get("emotion", "neutre")
        if emo and emo != "neutre":
            npc.feel(emo, min(1.0, 0.3 + abs(delta) / 15), w.clock.minutes, 20)
        name = (d.get("learned_player_name") or "").strip()
        if name:
            npc.memory.learn(player.id, "name", name[:24])
        if d.get("remember"):
            npc.memory.add(Memory(w.clock.minutes, "talk", player.id, d["remember"][:200],
                                  importance=3 + min(5, abs(delta) / 2), valence=max(-1.0, min(1.0, delta / 10))))
        act = d.get("action", "none")
        if act == "give_directions" and d.get("place"):
            b = w.city.find_place(d["place"])
            if b:
                w.command(player.id, "set_waypoint", building_id=b.id)
                w.emit("notify", f"Repère ajouté : {b.name}")
        elif act == "call_police":
            w.report_crime(player, "a menacé quelqu'un", npc, 1, npc.pos)
        if act in ("end_conversation", "call_police"):
            d["_ended"] = True
