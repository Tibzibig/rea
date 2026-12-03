"""Relations entre individus (PNJ et joueurs) et réputation.

Le graphe est creux : seules les paires qui se connaissent sont stockées,
ce qui permet de monter à des milliers de PNJ.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass
class Relation:
    affinity: float = 0.0     # -100 (haine) .. +100 (amitié)
    trust: float = 30.0       # 0 .. 100
    familiarity: float = 0.0  # 0 (inconnu) .. 100 (très proche)
    kind: str = "acquaintance"  # family, friend, coworker, neighbor, rival, acquaintance

    def label(self) -> str:
        if self.kind == "family":
            return "famille"
        if self.affinity <= -50:
            return "ennemi"
        if self.affinity <= -15:
            return "en conflit"
        if self.familiarity < 8:
            return "inconnu"
        if self.affinity >= 55:
            return "ami proche"
        if self.affinity >= 25:
            return "ami"
        return {"coworker": "collègue", "neighbor": "voisin", "rival": "rival"}.get(self.kind, "connaissance")


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


class RelationGraph:
    def __init__(self) -> None:
        self._rel: dict[tuple[str, str], Relation] = {}

    def get(self, a: str, b: str) -> Relation | None:
        return self._rel.get((a, b))

    def ensure(self, a: str, b: str, kind: str = "acquaintance") -> Relation:
        r = self._rel.get((a, b))
        if r is None:
            r = Relation(kind=kind)
            self._rel[(a, b)] = r
        return r

    def adjust(self, a: str, b: str, affinity: float = 0.0, trust: float = 0.0,
               familiarity: float = 0.0) -> Relation:
        """Relation *de a envers b* (asymétrique : a peut aimer b sans réciprocité)."""
        r = self.ensure(a, b)
        r.affinity = _clamp(r.affinity + affinity, -100, 100)
        r.trust = _clamp(r.trust + trust, 0, 100)
        r.familiarity = _clamp(r.familiarity + familiarity, 0, 100)
        if r.affinity <= -40 and r.kind == "acquaintance":
            r.kind = "rival"
        return r

    def link(self, a: str, b: str, kind: str, affinity: float, familiarity: float) -> None:
        for x, y in ((a, b), (b, a)):
            r = self.ensure(x, y, kind)
            r.kind = kind
            r.affinity = affinity
            r.familiarity = familiarity
            r.trust = 50 + affinity / 3

    def known_by(self, b: str) -> list[tuple[str, Relation]]:
        return [(a, r) for (a, bb), r in self._rel.items() if bb == b]

    def friends_of(self, a: str, min_affinity: float = 20) -> list[str]:
        return [b for (aa, b), r in self._rel.items() if aa == a and r.affinity >= min_affinity]

    def reputation(self, subject: str) -> tuple[float, int]:
        """Réputation = opinion moyenne pondérée par la familiarité de ceux qui connaissent le sujet."""
        tot = w = 0.0
        n = 0
        for _a, r in self.known_by(subject):
            weight = 0.2 + r.familiarity / 100
            tot += r.affinity * weight
            w += weight
            n += 1
        return (tot / w if w else 0.0), n

    def to_list(self) -> list:
        return [[a, b, asdict(r)] for (a, b), r in self._rel.items()]

    @classmethod
    def from_list(cls, data: list) -> "RelationGraph":
        g = cls()
        for a, b, r in data:
            g._rel[(a, b)] = Relation(**r)
        return g

    def __len__(self) -> int:
        return len(self._rel)
