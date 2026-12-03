"""Plans des intérieurs (données pures, partagées par la simulation et le rendu).

Chaque bâtiment possède une pièce principale en coordonnées locales :
origine au coin sud-ouest, porte au milieu du mur sud (y = 0).
Les « places » (spots) disent où un habitant se tient selon son activité :
places assises, lits, postes de travail, comptoirs, rayons…
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

S, N, E, W = -math.pi / 2, math.pi / 2, 0.0, math.pi   # caps (direction du regard)


@dataclass
class Furniture:
    kind: str                    # counter, table, chair, shelf, bed, sofa, desk, stool, fridge, plant, cell, lift, boxes, tv, rug…
    rect: tuple[float, float, float, float]
    height: float
    color: tuple = (0.5, 0.4, 0.3)
    solid: bool = True


@dataclass
class Spot:
    kind: str                    # staff, seat, stool, browse, bed, sofa, desk, work, wait, stand, counter
    x: float
    y: float
    heading: float
    pose: str                    # stand, sit, lie, work
    taken_by: str | None = None


@dataclass
class Interior:
    building_id: str
    kind: str
    w: float
    d: float
    wall_color: tuple
    floor: str                   # wood, tiles, concrete, carpet
    furniture: list[Furniture] = field(default_factory=list)
    spots: list[Spot] = field(default_factory=list)

    @property
    def door(self) -> tuple[float, float]:
        return (self.w / 2, 0.0)

    @property
    def entry(self) -> tuple[float, float]:
        return (self.w / 2, 1.2)

    def counter_spot(self) -> tuple[float, float] | None:
        """Où le joueur se place pour être servi."""
        for f in self.furniture:
            if f.kind == "counter":
                x0, y0, x1, y1 = f.rect
                return ((x0 + x1) / 2, y0 - 0.9)
        return None

    def claim(self, npc_id: str, wanted: list[str], rng: random.Random) -> Spot | None:
        self.release(npc_id)
        for kind in wanted:
            free = [s for s in self.spots if s.kind == kind and s.taken_by is None]
            if free:
                spot = rng.choice(free)
                spot.taken_by = npc_id
                return spot
        return None

    def release(self, npc_id: str) -> None:
        for s in self.spots:
            if s.taken_by == npc_id:
                s.taken_by = None

    def blocked(self, x: float, y: float, r: float = 0.3) -> bool:
        if not (r < x < self.w - r and r < y < self.d - r):
            return True
        for f in self.furniture:
            if not f.solid:
                continue
            x0, y0, x1, y1 = f.rect
            if x0 - r < x < x1 + r and y0 - r < y < y1 + r:
                return True
        return False


WOOD = (0.45, 0.3, 0.18)
DARK = (0.18, 0.15, 0.13)
METAL = (0.6, 0.62, 0.65)
WHITE = (0.92, 0.92, 0.9)


def _table_with_chairs(it: Interior, cx, cy, n=2, color=WOOD, seat="seat"):
    it.furniture.append(Furniture("table", (cx - 0.5, cy - 0.5, cx + 0.5, cy + 0.5), 0.75, color))
    pos = [(cx, cy - 0.95, N), (cx, cy + 0.95, S), (cx - 0.95, cy, E), (cx + 0.95, cy, W)][:n]
    for x, y, h in pos:
        it.furniture.append(Furniture("chair", (x - 0.22, y - 0.22, x + 0.22, y + 0.22), 0.45, DARK, solid=False))
        it.spots.append(Spot(seat, x, y, h, "sit"))


def build_interior(building, rng_seed: int = 0) -> Interior | None:
    kind = building.kind
    if kind == "park":
        return None
    rng = random.Random(f"{building.id}:{rng_seed}")
    if kind == "cafe":
        it = Interior(building.id, kind, 14, 10, (0.86, 0.78, 0.66), "wood")
        it.furniture.append(Furniture("counter", (3, 7.4, 10, 8.3), 1.1, (0.5, 0.32, 0.2)))
        it.furniture.append(Furniture("shelf", (3, 9.4, 10, 10), 2.2, (0.4, 0.28, 0.18)))
        it.furniture.append(Furniture("coffee_machine", (4, 7.6, 5, 8.2), 1.6, METAL, solid=False))
        it.spots += [Spot("staff", 5.0, 8.9, S, "work"), Spot("staff", 8.0, 8.9, S, "work")]
        for cx, cy in ((2.5, 2.5), (6.0, 2.5), (11.5, 2.5), (11.5, 5.5), (2.5, 5.3)):
            _table_with_chairs(it, cx, cy, 2)
        it.spots.append(Spot("wait", 6.5, 6.4, N, "stand"))
        it.furniture.append(Furniture("plant", (0.3, 8.8, 1.0, 9.6), 1.4, (0.2, 0.5, 0.2)))
    elif kind == "bar":
        it = Interior(building.id, kind, 15, 10, (0.35, 0.2, 0.25), "wood")
        it.furniture.append(Furniture("counter", (2, 7.2, 12, 8.1), 1.15, (0.3, 0.16, 0.1)))
        it.furniture.append(Furniture("shelf", (2, 9.4, 12, 10), 2.4, (0.25, 0.14, 0.1)))
        it.spots += [Spot("staff", 5.0, 8.8, S, "work"), Spot("staff", 9.0, 8.8, S, "work")]
        for i in range(6):
            x = 3.0 + i * 1.6
            it.furniture.append(Furniture("stool", (x - 0.2, 6.3, x + 0.2, 6.7), 0.75, DARK, solid=False))
            it.spots.append(Spot("stool", x, 6.5, N, "sit"))
        for cx, cy in ((2.5, 2.5), (6.5, 2.5), (12.5, 2.5), (12.5, 5.0)):
            _table_with_chairs(it, cx, cy, 4, (0.25, 0.15, 0.1))
        it.furniture.append(Furniture("pool", (8.5, 3.6, 10.5, 4.8), 0.85, (0.1, 0.45, 0.2)))
    elif kind == "shop":
        it = Interior(building.id, kind, 14, 12, (0.95, 0.95, 0.92), "tiles")
        it.furniture.append(Furniture("counter", (1.0, 2.5, 3.5, 3.4), 1.0, (0.85, 0.5, 0.2)))
        it.spots.append(Spot("staff", 2.2, 4.1, S, "work"))
        it.spots.append(Spot("staff", 12.5, 11, S, "work"))
        for row in range(3):
            y = 5.0 + row * 2.4
            it.furniture.append(Furniture("shelf", (5.5, y, 12.5, y + 0.8), 1.8, (0.75, 0.75, 0.78)))
            for x in (6.5, 8.5, 10.5):
                it.spots.append(Spot("browse", x, y - 0.6, N, "stand"))
        it.furniture.append(Furniture("fridge", (0.3, 6, 1.1, 11), 2.0, (0.85, 0.9, 0.95)))
        it.spots += [Spot("browse", 1.7, 7.5, W, "stand"), Spot("browse", 1.7, 9.5, W, "stand")]
    elif kind == "office":
        it = Interior(building.id, kind, 16, 12, (0.85, 0.87, 0.9), "carpet")
        for r in range(3):
            for c in range(4):
                x, y = 2.5 + c * 3.5, 3.5 + r * 2.8
                it.furniture.append(Furniture("desk", (x - 0.8, y, x + 0.8, y + 0.7), 0.75, (0.8, 0.8, 0.78)))
                it.furniture.append(Furniture("monitor", (x - 0.3, y + 0.35, x + 0.3, y + 0.45), 1.15, (0.1, 0.1, 0.12), solid=False))
                it.spots.append(Spot("staff", x, y - 0.5, N, "work"))
        it.furniture.append(Furniture("plant", (0.3, 11.0, 1.0, 11.7), 1.6, (0.2, 0.5, 0.2)))
        it.furniture.append(Furniture("coffee_machine", (14.8, 0.4, 15.6, 1.0), 1.4, METAL))
        it.spots.append(Spot("wait", 14.5, 1.8, E, "stand"))
    elif kind == "police":
        it = Interior(building.id, kind, 16, 12, (0.78, 0.82, 0.88), "tiles")
        it.furniture.append(Furniture("counter", (5, 3.5, 11, 4.3), 1.15, (0.3, 0.35, 0.55)))
        it.spots += [Spot("staff", 6.5, 5.0, S, "work"), Spot("staff", 9.5, 5.0, S, "work")]
        for x in (3, 8, 13):
            it.furniture.append(Furniture("desk", (x - 0.8, 7.5, x + 0.8, 8.2), 0.75, (0.6, 0.6, 0.6)))
            it.spots.append(Spot("staff", x, 7.0, N, "work"))
        it.furniture.append(Furniture("cell", (12, 9.5, 16, 12), 2.6, METAL))
        it.furniture.append(Furniture("bench", (0.3, 1.5, 0.9, 4.5), 0.45, WOOD, solid=False))
        it.spots += [Spot("wait", 0.6, 2.2, E, "sit"), Spot("wait", 0.6, 3.6, E, "sit")]
    elif kind == "clinic":
        it = Interior(building.id, kind, 16, 12, (0.93, 0.96, 0.96), "tiles")
        it.furniture.append(Furniture("counter", (6, 3.5, 10, 4.3), 1.1, (0.3, 0.6, 0.45)))
        it.spots += [Spot("staff", 8, 5.0, S, "work"), Spot("staff", 12, 6.5, W, "work")]
        for i in range(4):
            x = 2 + i * 3.5
            it.furniture.append(Furniture("bed", (x - 0.5, 8.5, x + 0.5, 10.6), 0.6, WHITE))
            it.spots.append(Spot("bed", x, 9.6, N, "lie"))
        for y in (1.5, 2.5):
            it.furniture.append(Furniture("chair", (0.4, y - 0.2, 0.8, y + 0.2), 0.45, (0.2, 0.4, 0.6), solid=False))
            it.spots.append(Spot("wait", 0.6, y, E, "sit"))
    elif kind == "depot":
        it = Interior(building.id, kind, 18, 12, (0.7, 0.68, 0.6), "concrete")
        for r in range(2):
            it.furniture.append(Furniture("shelf", (2, 6 + r * 3, 16, 6.9 + r * 3), 3.0, (0.55, 0.45, 0.3)))
        it.furniture.append(Furniture("counter", (6, 2.8, 12, 3.6), 0.95, (0.85, 0.7, 0.15)))
        it.spots += [Spot("staff", 7.5, 4.2, S, "work"), Spot("staff", 10.5, 4.2, S, "work"),
                     Spot("staff", 4, 5.3, N, "work"), Spot("staff", 14, 5.3, N, "work")]
        it.furniture.append(Furniture("boxes", (15, 1, 17.5, 2.6), 1.2, (0.7, 0.55, 0.35)))
    elif kind == "garage":
        it = Interior(building.id, kind, 16, 12, (0.6, 0.6, 0.58), "concrete")
        it.furniture.append(Furniture("lift", (4, 4, 9, 8), 1.4, (0.8, 0.2, 0.15)))
        it.furniture.append(Furniture("counter", (11, 2.6, 15, 3.4), 1.0, (0.4, 0.4, 0.42)))
        it.furniture.append(Furniture("bench", (11, 9.5, 15.5, 10.3), 0.95, (0.5, 0.35, 0.2)))
        it.spots += [Spot("staff", 13, 4.0, S, "work"), Spot("staff", 3.3, 6, E, "work"), Spot("staff", 13, 8.9, N, "work")]
    else:   # home / apartment : un logement
        residents = max(1, building.capacity if kind == "home" else min(4, building.capacity // 3 + 1))
        it = Interior(building.id, kind, 12, 10, rng.choice([(0.9, 0.86, 0.78), (0.8, 0.85, 0.82), (0.88, 0.8, 0.8)]), "wood")
        beds = min(4, residents)
        for i in range(beds):
            x = 1.2 + i * 2.6
            it.furniture.append(Furniture("bed", (x - 0.8, 7.6, x + 0.8, 9.8), 0.55, rng.choice([(0.4, 0.5, 0.75), (0.75, 0.4, 0.4), (0.5, 0.65, 0.45)])))
            it.spots.append(Spot("bed", x, 8.8, S, "lie"))
        it.furniture.append(Furniture("sofa", (8.5, 2.0, 11.5, 2.9), 0.8, rng.choice([(0.5, 0.3, 0.25), (0.25, 0.3, 0.45), (0.45, 0.45, 0.45)])))
        it.spots += [Spot("sofa", 9.3, 2.5, S, "sit"), Spot("sofa", 10.7, 2.5, S, "sit")]
        it.furniture.append(Furniture("tv", (9.3, 0.2, 10.9, 0.45), 1.3, (0.08, 0.08, 0.1)))
        _table_with_chairs(it, 3.0, 4.0, 4)
        it.spots = [Spot("kitchen" if s.kind == "seat" else s.kind, s.x, s.y, s.heading, s.pose) for s in it.spots]
        it.furniture.append(Furniture("fridge", (0.2, 0.3, 1.0, 1.1), 1.9, WHITE))
        it.furniture.append(Furniture("kitchen", (1.1, 0.2, 4.0, 0.9), 0.95, (0.75, 0.75, 0.72)))
        it.furniture.append(Furniture("wardrobe", (11.2, 5.5, 11.9, 7.2), 2.1, WOOD))
        it.furniture.append(Furniture("rug", (7.5, 3.4, 11.5, 6.5), 0.01, (0.6, 0.25, 0.25), solid=False))
    return it


# Places voulues selon l'activité (par ordre de préférence).
WANTED = {
    "work": ["staff"], "patrol": ["staff"], "eat": ["seat", "kitchen", "stool"], "socialize": ["stool", "seat", "sofa"],
    "shop": ["browse"], "sleep": ["bed"], "relax": ["sofa", "kitchen"], "clinic": ["bed", "wait"],
}
