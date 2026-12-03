"""Mémoire individuelle des PNJ.

Chaque PNJ possède :
- une mémoire épisodique (souvenirs datés, avec importance et charge émotionnelle) ;
- des faits appris (ex. le prénom qu'un joueur lui a donné) ;
- un mécanisme d'oubli et de consolidation : les souvenirs anciens et peu
  importants sont résumés puis effacés, comme une vraie mémoire.

La récupération combine récence, importance et pertinence (sujet + mots-clés),
pour ne donner au moteur de dialogue que les souvenirs utiles.
"""
from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field

_WORD = re.compile(r"[a-zà-ÿ0-9']{3,}")


def keywords(text: str) -> set[str]:
    stop = {"les", "des", "une", "est", "que", "qui", "pas", "pour", "avec", "dans", "sur", "mais",
            "tu", "vous", "moi", "toi", "suis", "elle", "lui", "ils", "son", "sa", "ses", "mon", "ton",
            "c'est", "j'ai", "the", "and", "aux", "par", "plus", "tout", "très", "bien"}
    return {w for w in _WORD.findall(text.lower()) if w not in stop}


@dataclass
class Memory:
    t: float                 # minute de jeu absolue
    kind: str                # met, talk, gift, aggression, crime, gossip, helped, fact, event, summary
    about: str               # identifiant du sujet (ex. "player:1", "npc:42", "place:bar_0")
    text: str
    importance: float = 3.0  # 1 (banal) à 10 (inoubliable)
    valence: float = 0.0     # -1 (négatif) à +1 (positif)
    source: str = "seen"     # seen | told:<npc id> | self

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class MemoryStore:
    capacity: int = 48
    episodes: list[Memory] = field(default_factory=list)
    facts: dict[str, dict[str, str]] = field(default_factory=dict)   # sujet -> {clé: valeur}

    def add(self, mem: Memory) -> Memory:
        # Fusion des répétitions récentes (évite 20 souvenirs "il m'a dit bonjour").
        for m in reversed(self.episodes[-6:]):
            if m.about == mem.about and m.kind == mem.kind and m.text == mem.text:
                m.t = mem.t
                m.importance = min(10.0, m.importance + 0.5)
                return m
        self.episodes.append(mem)
        if len(self.episodes) > self.capacity:
            self.consolidate(mem.t)
        return mem

    def learn(self, about: str, key: str, value: str) -> None:
        self.facts.setdefault(about, {})[key] = value

    def fact(self, about: str, key: str) -> str | None:
        return self.facts.get(about, {}).get(key)

    def about(self, subject: str) -> list[Memory]:
        return [m for m in self.episodes if m.about == subject]

    def knows(self, subject: str) -> bool:
        return subject in self.facts or any(m.about == subject for m in self.episodes)

    def score(self, m: Memory, now: float, subject: str | None, query_kw: set[str]) -> float:
        age_h = max(0.0, (now - m.t) / 60.0)
        recency = math.exp(-age_h / 48.0)                  # demi-vie ~ 1,4 jour de jeu
        relevance = 0.0
        if subject and m.about == subject:
            relevance += 1.0
        if query_kw:
            overlap = len(query_kw & keywords(m.text))
            relevance += min(1.0, overlap / 2)
        return recency * 1.0 + (m.importance / 10.0) * 1.2 + relevance * 1.5 + abs(m.valence) * 0.3

    def recall(self, now: float, subject: str | None = None, query: str = "", k: int = 6) -> list[Memory]:
        kw = keywords(query) if query else set()
        ranked = sorted(self.episodes, key=lambda m: self.score(m, now, subject, kw), reverse=True)
        return ranked[:k]

    def consolidate(self, now: float) -> None:
        """Résume les souvenirs les moins utiles par sujet, puis les oublie."""
        target = int(self.capacity * 0.75)
        ranked = sorted(self.episodes, key=lambda m: self.score(m, now, None, set()))
        to_forget = ranked[: max(0, len(self.episodes) - target)]
        if not to_forget:
            return
        groups: dict[str, list[Memory]] = {}
        for m in to_forget:
            if m.kind == "summary":
                continue
            groups.setdefault(m.about, []).append(m)
        forget_ids = {id(m) for m in to_forget}
        self.episodes = [m for m in self.episodes if id(m) not in forget_ids]
        for subject, mems in groups.items():
            val = sum(m.valence for m in mems) / len(mems)
            tone = "plutôt bons" if val > 0.15 else "plutôt mauvais" if val < -0.15 else "sans plus"
            kinds = sorted({m.kind for m in mems})
            text = f"Souvenirs vagues ({len(mems)}) liés à ce sujet, {tone} : " + ", ".join(kinds)
            existing = next((e for e in self.episodes if e.kind == "summary" and e.about == subject), None)
            if existing:
                existing.text = text
                existing.valence = (existing.valence + val) / 2
                existing.t = max(existing.t, max(m.t for m in mems))
            else:
                self.episodes.append(Memory(max(m.t for m in mems), "summary", subject, text,
                                            importance=min(6.0, 1.5 + len(mems) * 0.5), valence=val,
                                            source="self"))

    def to_dict(self) -> dict:
        return {"episodes": [m.to_dict() for m in self.episodes], "facts": self.facts}

    @classmethod
    def from_dict(cls, d: dict, capacity: int = 48) -> "MemoryStore":
        st = cls(capacity=capacity)
        st.episodes = [Memory(**m) for m in d.get("episodes", [])]
        st.facts = {k: dict(v) for k, v in d.get("facts", {}).items()}
        return st
