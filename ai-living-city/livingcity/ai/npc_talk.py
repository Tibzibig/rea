"""Conversations entre habitants (PNJ ↔ PNJ).

Le directeur repère des habitants proches et disponibles, puis leur fait tenir
un vrai échange :
- moteur local : répliques composées à partir de leurs fiches (métier, passions,
  humeur, émotion, souvenirs, opinion sur le quartier, relation) ;
- Claude (si configuré) : échange libre généré à partir des deux fiches,
  limité en fréquence et exécuté dans un thread pour ne jamais figer le jeu.

Les effets sont réels : souvenirs « j'ai discuté avec… », familiarité, affinité
selon le ton, et propagation des ragots entre les deux.
"""
from __future__ import annotations

import queue
import random
import threading

from . import claude_engine, persona


# ---------------------------------------------------------------- générateur local
def first_person(opinion: str) -> str:
    """« se plaint du bruit » -> « je me plains du bruit », « adore… » -> « j'adore… »."""
    verb, _, rest = opinion.partition(" ")
    if verb == "se":
        v2, _, rest2 = rest.partition(" ")
        conj = {"plaint": "plains"}.get(v2, v2)
        return f"je me {conj} {rest2}".strip()
    if verb[:1] in "aeéèêiouyh":
        return f"j'{opinion}"
    return f"je {opinion}"


def _tu(world, a, b) -> bool:
    return persona.uses_tu(a, world.relations.get(a.id, b.id))


def local_exchange(world, a, b, rng: random.Random) -> dict:
    """Compose un échange de 2 à 6 répliques cohérent avec l'état des deux habitants."""
    now = world.clock.minutes
    ra = world.relations.get(a.id, b.id)
    rb = world.relations.get(b.id, a.id)
    aff = ((ra.affinity if ra else 0) + (rb.affinity if rb else 0)) / 2
    tu_a = _tu(world, a, b)
    tu_b = _tu(world, b, a)
    va = "tu" if tu_a else "vous"

    def ta(t, v):            # registre de A envers B
        return t if tu_a else v

    def tb(t, v):            # registre de B envers A
        return t if tu_b else v
    lines: list[tuple[str, str]] = []

    def say(npc, text, opener=False):
        lines.append((npc.id, persona.stylize(npc, text, rng, now, opener)))

    # Ouverture
    if aff < -25:
        say(a, rng.choice([f"Tiens, {b.first}.", f"Ah. {b.first}.", "Encore toi…"]))
        say(b, rng.choice(["Qu'est-ce que tu veux ?", "Je n'ai pas le temps.", "Laisse-moi tranquille."]))
        if rng.random() < 0.5:
            say(a, rng.choice(["Pas la peine d'être désagréable.", "Comme tu voudras."]))
        return {"lines": lines, "topic": "un échange glacial", "effect": -1.0}
    known = ra is not None and ra.familiarity >= 10
    if known:
        say(a, rng.choice([f"Salut {b.first} ! Ça va ?", f"{b.first} ! Comment {'tu vas' if tu_a else 'allez-vous'} ?",
                           f"Oh, {b.first}, quelle bonne surprise !"]), opener=True)
    else:
        say(a, rng.choice(["Bonjour ! Belle journée, non ?" if 7 <= world.clock.hour < 19 else "Bonsoir ! Il fait frais ce soir.",
                           "Excusez-moi, on ne s'est pas déjà croisés ?", "Il y a du monde aujourd'hui, hein ?"]), opener=True)
    # Réponse selon l'humeur et l'émotion de B
    emo_b = b.current_emotion(now)
    if emo_b in ("triste", "en colère", "effrayé"):
        why = next((m.text for m in b.memory.recall(now, k=3) if m.valence < -0.3), "")
        say(b, f"Bof… je suis {emo_b}." + (f" {why}" if why and rng.random() < 0.7 else ""))
        say(a, rng.choice([f"Oh, je suis désolé. Si {va} {'as' if tu_a else 'avez'} besoin, je suis là.",
                           "Ça va s'arranger, courage.", "Mince… prends soin de toi."]))
        return {"lines": lines, "topic": "les soucis de " + b.first, "effect": 1.2}
    mood_b = b.mood()
    if not known:            # inconnus : B répond à la remarque, pas à « ça va ? »
        say(b, rng.choice(["Oui, c'est vrai !", "Ah ça, oui.", "Effectivement.", "Je ne crois pas, non… mais enchanté !"]
                          if "croisés" in lines[-1][1] else ["Oui, c'est vrai !", "Ah ça, oui.", "Effectivement.", "C'est animé, hein."]))
    else:
        say(b, rng.choice(["Très bien, merci !", "Ça va, la forme !"]) if mood_b > 0.2 else
        rng.choice(["Ça va, la routine.", "Pas mal, et toi ?" if _tu(world, b, a) else "Pas mal, et vous ?"]) if mood_b > -0.2 else
        rng.choice(["Fatigué, la journée est longue.", "Bof, pas terrible."]))

    # Sujet principal
    topics = []
    shared = set(a.interests) & set(b.interests)
    if shared:
        topics.append("shared")
    gossip = [m for m in a.memory.recall(now, k=5) if m.about.startswith("player:") and abs(m.valence) >= 0.3]
    if gossip:
        topics.append("gossip")
    if a.workplace:
        topics.append("work")
    topics += ["neighborhood", "food", "interest"]
    topic = rng.choice(topics)
    if topic == "shared":
        it = rng.choice(sorted(shared))
        say(a, f"Au fait, {va} {'suis' if tu_a else 'suivez'} toujours {it} ?")
        say(b, rng.choice([f"Évidemment ! {it.capitalize()}, c'est ma passion.", f"Plus que jamais. On devrait en parler autour d'un verre."]))
        label = it
    elif topic == "gossip":
        m = gossip[0]
        who = a.memory.fact(m.about, "name") or "la nouvelle tête du quartier"
        if m.valence < 0:
            say(a, rng.choice([f"{ta('Tu as', 'Vous avez')} entendu parler de {who} ? {ta('Méfie-toi', 'Méfiez-vous')}.",
                               f"{ta('Fais', 'Faites')} attention à {who}, il paraît que ça a mal tourné avec cette personne."]))
            say(b, rng.choice(["Ah bon ? Je ferai attention, merci.", "Sérieux ? On m'en a déjà parlé…"]))
        else:
            say(a, rng.choice([f"{'Tu connais' if tu_a else 'Vous connaissez'} {who} ? Quelqu'un de bien, vraiment.",
                               f"{who} m'a rendu service, c'est rare."]))
            say(b, rng.choice(["Ça fait plaisir d'entendre ça.", f"Je ne connais pas encore, mais si {tb('tu le dis', 'vous le dites')} !"]))
        label = f"{who}"
    elif topic == "work":
        wp = world.city.buildings.get(a.workplace)
        tired = a.needs["energy"] < 40
        say(a, f"Le travail {('à ' + wp.name) if wp else ''}, {'c’est épuisant en ce moment' if tired else 'ça se passe bien'}.")
        say(b, rng.choice(["Courage, le week-end arrive.", f"Au moins {tb('tu as', 'vous avez')} un travail !", f"{tb('Tu fais', 'Vous faites')} quoi exactement, déjà ?"]))
        if lines[-1][1].endswith("?"):
            say(a, f"Je suis {a.job_title}.")
        label = "le travail"
    elif topic == "neighborhood":
        op = (a.profile or {}).get("opinion", "trouve le quartier agréable")
        say(a, f"Moi, {first_person(op)}.")
        agree = b.traits["agreeableness"] > 0.5
        say(b, rng.choice(["Je suis bien d'accord.", "C'est vrai, ça."]) if agree else rng.choice(["Je ne sais pas, moi je m'y plais.", "Bof, c'est partout pareil."]))
        label = "le quartier"
    elif topic == "food":
        likes = (a.profile or {}).get("likes", "la cuisine")
        say(a, rng.choice([f"J'ai très envie de manger {likes}…", f"Ce soir, au menu : {likes}."]))
        say(b, rng.choice([f"Miam, {tb('tu m’invites', 'vous m’invitez')} ?", f"Moi je préfère {(b.profile or {}).get('likes', 'les pâtes')}.", "Ça donne faim, arrête !"]))
        label = "la cuisine"
    else:
        it = a.interests[0]
        say(a, rng.choice([f"En ce moment je ne pense qu'à {it}.", f"{ta('Tu t’intéresses', 'Vous vous intéressez')} à {it} ?"]))
        say(b, rng.choice([f"Pas trop, mais {tb('raconte', 'racontez')} !", "Un peu, oui. C'est sympa.", "Ah non, pas du tout, ha ha."]))
        label = it
    # Clôture
    if rng.random() < 0.7:
        say(b, rng.choice(["Bon, je file. À plus !", "Allez, bonne journée !", "On se voit bientôt !", "Je dois y aller, à la prochaine."]))
    effect = 1.0 if aff >= 0 else 0.3
    return {"lines": lines[:6], "topic": label, "effect": effect}


# ---------------------------------------------------------------- directeur
class ConversationDirector:
    """Déclenche régulièrement des conversations entre habitants proches du joueur."""

    def __init__(self, world, claude=None, seed: int = 0, interval: float = 5.0, claude_gap: float = 25.0):
        self.world = world
        self.claude = claude
        self.rng = random.Random(seed + 99)
        self.interval = interval
        self.claude_gap = claude_gap
        self._timer = 0.0
        self._last_claude = -1e9
        self._pending: set[str] = set()
        self._out: queue.Queue = queue.Queue()
        self.stats = {"local": 0, "claude": 0, "claude_errors": 0}

    def tick(self, dt: float) -> None:
        w = self.world
        while not self._out.empty():
            a_id, b_id, res = self._out.get()
            self._pending.discard(a_id)
            self._pending.discard(b_id)
            a, b = w.by_id[a_id], w.by_id[b_id]
            a.partner = b.partner = None
            if res is None:
                res = local_exchange(w, a, b, self.rng)
            else:
                self.stats["claude"] += 1
            self._start(a, b, res)
        self._timer += dt
        if self._timer < self.interval:
            return
        self._timer = 0.0
        for a, b in w.conversation_candidates(4):
            if a.id in self._pending or b.id in self._pending:
                continue
            if self.rng.random() > 0.35 + (a.traits["extraversion"] + b.traits["extraversion"]) * 0.25:
                continue
            if self.claude is not None and w.real_time - self._last_claude >= self.claude_gap:
                self._last_claude = w.real_time
                self._reserve(a, b)
                threading.Thread(target=self._ask_claude, args=(a, b), daemon=True).start()
            else:
                self._start(a, b, local_exchange(w, a, b, self.rng))
                self.stats["local"] += 1
            break

    def _reserve(self, a, b) -> None:
        w = self.world
        self._pending.update((a.id, b.id))
        for x, y in ((a, b), (b, a)):        # ils s'arrêtent et se font face pendant la réflexion
            x.partner = y.id
            x.busy_until = w.real_time + 15
            x.moving = False

    def _ask_claude(self, a, b) -> None:
        try:
            res = claude_engine.npc_exchange(self.claude, self.world, a, b)
            if not res["lines"]:
                res = None
        except Exception:
            self.stats["claude_errors"] += 1
            res = None
        self._out.put((a.id, b.id, res))

    def _start(self, a, b, res) -> None:
        w = self.world
        a.busy_until = b.busy_until = 0.0
        if w.start_npc_conversation(a, b, res["lines"], res["topic"], res["effect"]):
            w._meet(a, b)          # les ragots circulent aussi pendant la conversation
