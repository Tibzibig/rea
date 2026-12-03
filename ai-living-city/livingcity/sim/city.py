"""Génération procédurale du quartier : routes, trottoirs, lots, bâtiments.

Repère : x vers l'est, y vers le nord, z vers le haut (comme Panda3D).
Le quartier est une grille de N x N pâtés de maisons séparés par des routes.
"""
from __future__ import annotations

import heapq
import math
import random
from dataclasses import dataclass, field

Vec2 = tuple[float, float]


@dataclass
class Building:
    id: str
    kind: str              # home, apartment, shop, cafe, bar, office, police, depot, clinic, garage, park
    name: str
    block: tuple[int, int]
    rect: tuple[float, float, float, float]   # x0, y0, x1, y1 (emprise au sol)
    height: float
    door: Vec2              # point d'accès sur le trottoir
    door_s: float           # position de la porte le long du périmètre du pâté
    capacity: int = 0       # habitants ou employés
    color: tuple[float, float, float] = (0.7, 0.7, 0.7)
    solid: bool = True      # bloque le joueur (faux pour un parc)

    @property
    def center(self) -> Vec2:
        x0, y0, x1, y1 = self.rect
        return ((x0 + x1) / 2, (y0 + y1) / 2)


# Noms originaux des commerces et lieux du quartier.
PLACE_NAMES = {
    "shop": ["Supérette du Canal", "Épicerie Lumière", "Marché des Tilleuls"],
    "cafe": ["Café des Quais", "Le Petit Kiosque", "Café Boréal"],
    "bar": ["Bar L'Écluse", "Le Néon Bleu", "Chez Mireille"],
    "office": ["Tour Hélios", "Bureaux Atlas", "Agence Volta", "Studio Prisme"],
    "police": ["Commissariat de Valmont"],
    "depot": ["Dépôt Rapide Express"],
    "clinic": ["Clinique Saint-Aubin"],
    "garage": ["Garage Moreau & Fils"],
    "park": ["Parc des Glycines"],
}

STREET_NAMES_X = ["Rue des Acacias", "Rue Pasteur", "Rue du Moulin", "Rue Victor-Lenoir",
                  "Rue des Forges", "Rue de la Gare", "Rue Saint-Clair", "Rue des Lilas",
                  "Rue Monge", "Rue du Port", "Rue Émile-Roux"]
STREET_NAMES_Y = ["Avenue de Valmont", "Boulevard Carnot", "Avenue des Lys", "Boulevard du Nord",
                  "Avenue Jean-Moulin", "Avenue de la République", "Boulevard Arago", "Avenue Foch",
                  "Avenue des Platanes", "Avenue Kléber", "Boulevard Sud"]


class City:
    def __init__(self, blocks: int = 5, block_size: float = 70.0, road_width: float = 14.0,
                 sidewalk_inset: float = 2.0, seed: int = 0):
        self.n = blocks
        self.block_size = block_size
        self.road_width = road_width
        self.inset = sidewalk_inset
        self.pitch = block_size + road_width
        self.size = self.n * self.pitch          # étendue des axes de routes : 0 .. size
        self.rng = random.Random(seed)
        self.buildings: dict[str, Building] = {}
        self.by_kind: dict[str, list[Building]] = {}
        self._dist_cache: dict[tuple, tuple[dict, dict]] = {}
        self._build_ped_graph()
        self._build_road_graph()
        self._generate_buildings()

    # ------------------------------------------------------------------ géométrie
    def block_rect(self, bx: int, by: int) -> tuple[float, float, float, float]:
        h = self.road_width / 2
        return (bx * self.pitch + h, by * self.pitch + h,
                (bx + 1) * self.pitch - h, (by + 1) * self.pitch - h)

    def walk_rect(self, bx: int, by: int) -> tuple[float, float, float, float]:
        x0, y0, x1, y1 = self.block_rect(bx, by)
        s = self.inset
        return (x0 + s, y0 + s, x1 - s, y1 - s)

    def corner(self, bx: int, by: int, k: int) -> Vec2:
        x0, y0, x1, y1 = self.walk_rect(bx, by)
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)][k]

    def perimeter_len(self, bx: int, by: int) -> float:
        x0, y0, x1, y1 = self.walk_rect(bx, by)
        return 2 * ((x1 - x0) + (y1 - y0))

    def corner_s(self, bx: int, by: int, k: int) -> float:
        x0, y0, x1, y1 = self.walk_rect(bx, by)
        w, h = x1 - x0, y1 - y0
        return [0.0, w, w + h, 2 * w + h][k]

    def perimeter_point(self, bx: int, by: int, s: float) -> Vec2:
        x0, y0, x1, y1 = self.walk_rect(bx, by)
        w, h = x1 - x0, y1 - y0
        s %= 2 * (w + h)
        if s < w:
            return (x0 + s, y0)
        if s < w + h:
            return (x1, y0 + (s - w))
        if s < 2 * w + h:
            return (x1 - (s - w - h), y1)
        return (x0, y1 - (s - 2 * w - h))

    def project_to_perimeter(self, bx: int, by: int, p: Vec2) -> float:
        x0, y0, x1, y1 = self.walk_rect(bx, by)
        w, h = x1 - x0, y1 - y0
        x = min(max(p[0], x0), x1)
        y = min(max(p[1], y0), y1)
        d = {"s": abs(y - y0), "e": abs(x1 - x), "n": abs(y1 - y), "w": abs(x - x0)}
        side = min(d, key=d.get)
        if side == "s":
            return x - x0
        if side == "e":
            return w + (y - y0)
        if side == "n":
            return w + h + (x1 - x)
        return 2 * w + h + (y1 - y)

    def block_of(self, p: Vec2) -> tuple[int, int] | None:
        bx = int(p[0] // self.pitch)
        by = int(p[1] // self.pitch)
        if 0 <= bx < self.n and 0 <= by < self.n:
            return (bx, by)
        return None

    def nearest_block(self, p: Vec2) -> tuple[int, int]:
        bx = min(max(int(p[0] // self.pitch), 0), self.n - 1)
        by = min(max(int(p[1] // self.pitch), 0), self.n - 1)
        return (bx, by)

    # ------------------------------------------------------------------ piétons
    def _build_ped_graph(self) -> None:
        """Nœuds = coins de trottoir ; arêtes = bords de pâté + passages piétons."""
        self.ped_adj: dict[tuple, list[tuple[tuple, float]]] = {}
        n = self.n
        for bx in range(n):
            for by in range(n):
                for k in range(4):
                    self.ped_adj[(bx, by, k)] = []
        def link(a, b):
            pa, pb = self.corner(*a), self.corner(*b)
            d = math.dist(pa, pb)
            self.ped_adj[a].append((b, d))
            self.ped_adj[b].append((a, d))
        for bx in range(n):
            for by in range(n):
                for k in range(4):
                    link((bx, by, k), (bx, by, (k + 1) % 4))
                if bx + 1 < n:
                    link((bx, by, 1), (bx + 1, by, 0))
                    link((bx, by, 2), (bx + 1, by, 3))
                if by + 1 < n:
                    link((bx, by, 3), (bx, by + 1, 0))
                    link((bx, by, 2), (bx, by + 1, 1))

    def _dijkstra(self, src: tuple) -> tuple[dict, dict]:
        cached = self._dist_cache.get(src)
        if cached:
            return cached
        dist = {src: 0.0}
        prev: dict = {}
        heap = [(0.0, src)]
        while heap:
            d, u = heapq.heappop(heap)
            if d > dist.get(u, math.inf):
                continue
            for v, w in self.ped_adj[u]:
                nd = d + w
                if nd < dist.get(v, math.inf):
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(heap, (nd, v))
        self._dist_cache[src] = (dist, prev)
        return dist, prev

    def _perim_route(self, bx: int, by: int, s_a: float, s_b: float) -> tuple[float, list[Vec2]]:
        """Chemin le plus court le long du périmètre d'un pâté (avec les coins traversés)."""
        L = self.perimeter_len(bx, by)
        corners = [self.corner_s(bx, by, k) for k in range(4)]
        fwd = (s_b - s_a) % L
        bwd = (s_a - s_b) % L
        pts: list[Vec2] = []
        if fwd <= bwd:
            for c in sorted(corners, key=lambda c: (c - s_a) % L):
                if 0 < (c - s_a) % L < fwd:
                    pts.append(self.perimeter_point(bx, by, c))
            dist = fwd
        else:
            for c in sorted(corners, key=lambda c: (s_a - c) % L):
                if 0 < (s_a - c) % L < bwd:
                    pts.append(self.perimeter_point(bx, by, c))
            dist = bwd
        pts.append(self.perimeter_point(bx, by, s_b))
        return dist, pts

    def walk_path(self, a_block: tuple[int, int], a_s: float,
                  b_block: tuple[int, int], b_s: float) -> list[Vec2]:
        """Liste de points de passage sur les trottoirs entre deux positions."""
        if a_block == b_block:
            return self._perim_route(*a_block, a_s, b_s)[1]
        best = None
        for ka in range(4):
            da, _ = self._perim_route(*a_block, a_s, self.corner_s(*a_block, ka))
            dist, _prev = self._dijkstra((*a_block, ka))
            for kb in range(4):
                node_b = (*b_block, kb)
                if node_b not in dist:
                    continue
                db, _ = self._perim_route(*b_block, self.corner_s(*b_block, kb), b_s)
                total = da + dist[node_b] + db
                if best is None or total < best[0]:
                    best = (total, ka, kb)
        assert best is not None
        _, ka, kb = best
        src = (*a_block, ka)
        _, prev = self._dijkstra(src)
        nodes = [(*b_block, kb)]
        while nodes[-1] != src:
            nodes.append(prev[nodes[-1]])
        nodes.reverse()
        pts = self._perim_route(*a_block, a_s, self.corner_s(*a_block, ka))[1]
        for node in nodes[1:]:
            pts.append(self.corner(*node))
        pts += self._perim_route(*b_block, self.corner_s(*b_block, kb), b_s)[1]
        return pts

    def path_between_doors(self, a: Building, b: Building) -> list[Vec2]:
        return self.walk_path(a.block, a.door_s, b.block, b.door_s)

    def path_from_point(self, p: Vec2, b: Building) -> list[Vec2]:
        blk = self.nearest_block(p)
        s = self.project_to_perimeter(*blk, p)
        return [self.perimeter_point(*blk, s)] + self.walk_path(blk, s, b.block, b.door_s)

    # ------------------------------------------------------------------ routes
    def intersection(self, i: int, j: int) -> Vec2:
        return (i * self.pitch, j * self.pitch)

    def _build_road_graph(self) -> None:
        self.road_adj: dict[tuple[int, int], list[tuple[int, int]]] = {}
        n = self.n
        for i in range(n + 1):
            for j in range(n + 1):
                nb = []
                for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    a, b = i + di, j + dj
                    if 0 <= a <= n and 0 <= b <= n:
                        nb.append((a, b))
                self.road_adj[(i, j)] = nb

    def street_name(self, p: Vec2) -> str:
        """Nom de la rue la plus proche (pour les indications des PNJ)."""
        gx = round(p[0] / self.pitch)
        gy = round(p[1] / self.pitch)
        dx = abs(p[0] - gx * self.pitch)
        dy = abs(p[1] - gy * self.pitch)
        if dx < dy:
            return STREET_NAMES_X[gx % len(STREET_NAMES_X)]
        return STREET_NAMES_Y[gy % len(STREET_NAMES_Y)]

    def on_road(self, p: Vec2) -> bool:
        h = self.road_width / 2
        mx = p[0] % self.pitch
        my = p[1] % self.pitch
        return mx < h or mx > self.pitch - h or my < h or my > self.pitch - h

    # ------------------------------------------------------------------ bâtiments
    def _generate_buildings(self) -> None:
        n = self.n
        rng = self.rng
        lots = []
        center = (n // 2, n // 2)
        for bx in range(n):
            for by in range(n):
                if (bx, by) == center:
                    continue
                for qx in (0, 1):
                    for qy in (0, 1):
                        lots.append((bx, by, qx, qy))
        rng.shuffle(lots)
        plan = (["police"] + ["shop"] * 3 + ["cafe"] * 3 + ["bar"] * 2 + ["office"] * 4
                + ["depot", "clinic", "garage"])
        # Les commerces sont placés en priorité près du parc central.
        lots.sort(key=lambda l: abs(l[0] - center[0]) + abs(l[1] - center[1]) + rng.random() * 2)
        assigned: list[tuple[tuple, str]] = []
        for i, lot in enumerate(lots):
            kind = plan[i] if i < len(plan) else rng.choice(["apartment", "apartment", "home"])
            assigned.append((lot, kind))
        counters: dict[str, int] = {}
        for (bx, by, qx, qy), kind in assigned:
            self._add_building(bx, by, qx, qy, kind, counters)
        # Parc central sur tout le pâté.
        x0, y0, x1, y1 = self.block_rect(*center)
        m = self.inset + 3
        door_s = self.corner_s(*center, 0) + (x1 - x0) / 2 - self.inset
        park = Building("park_0", "park", PLACE_NAMES["park"][0], center,
                        (x0 + m, y0 + m, x1 - m, y1 - m), 0.0,
                        self.perimeter_point(*center, door_s), door_s,
                        capacity=6, color=(0.3, 0.6, 0.3), solid=False)
        self._register(park)

    def _add_building(self, bx, by, qx, qy, kind, counters) -> None:
        rng = self.rng
        x0, y0, x1, y1 = self.block_rect(bx, by)
        half = self.block_size / 2
        lx0 = x0 + qx * half
        ly0 = y0 + qy * half
        lx1, ly1 = lx0 + half, ly0 + half
        street = 5.5          # recul côté rue (trottoir)
        inner = 2.0           # ruelle entre lots
        bx0 = lx0 + (street if qx == 0 else inner)
        bx1 = lx1 - (inner if qx == 0 else street)
        by0 = ly0 + (street if qy == 0 else inner)
        by1 = ly1 - (inner if qy == 0 else street)
        heights = {"apartment": (14, 32), "home": (6, 9), "office": (24, 46), "police": (10, 12),
                   "shop": (6, 8), "cafe": (6, 8), "bar": (6, 9), "depot": (8, 9),
                   "clinic": (12, 16), "garage": (6, 7)}
        lo, hi = heights.get(kind, (8, 12))
        height = rng.uniform(lo, hi)
        if kind == "home":   # maisons plus petites
            bx0 += 3; bx1 -= 3; by0 += 3; by1 -= 3
        # Porte : façade sud ou nord selon le lot, sur le trottoir.
        cx = (bx0 + bx1) / 2 + rng.uniform(-4, 4)
        wx0, wy0, wx1, wy1 = self.walk_rect(bx, by)
        door_pt = (cx, wy0 if qy == 0 else wy1)
        door_s = self.project_to_perimeter(bx, by, door_pt)
        idx = counters.get(kind, 0)
        counters[kind] = idx + 1
        if kind in PLACE_NAMES:
            names = PLACE_NAMES[kind]
            name = names[idx % len(names)]
            if idx >= len(names):
                name += f" {idx // len(names) + 1}"
        else:
            num = 2 + 2 * idx
            name = f"{num} {self.street_name(door_pt)}"
        capacity = {"apartment": rng.randint(10, 18), "home": rng.randint(2, 5), "office": 14,
                    "shop": 3, "cafe": 3, "bar": 3, "police": 8, "depot": 6, "clinic": 6,
                    "garage": 3}[kind]
        palette = {
            "apartment": [(0.78, 0.72, 0.62), (0.70, 0.55, 0.45), (0.62, 0.64, 0.68), (0.85, 0.8, 0.7)],
            "home": [(0.9, 0.85, 0.72), (0.75, 0.6, 0.5), (0.82, 0.78, 0.7)],
            "office": [(0.55, 0.62, 0.7), (0.45, 0.5, 0.58), (0.62, 0.66, 0.7)],
            "police": [(0.35, 0.42, 0.6)], "shop": [(0.85, 0.55, 0.3)], "cafe": [(0.6, 0.4, 0.3)],
            "bar": [(0.45, 0.28, 0.35)], "depot": [(0.6, 0.55, 0.4)], "clinic": [(0.9, 0.92, 0.95)],
            "garage": [(0.5, 0.5, 0.48)],
        }[kind]
        b = Building(f"{kind}_{idx}", kind, name, (bx, by), (bx0, by0, bx1, by1), height,
                     self.perimeter_point(bx, by, door_s), door_s, capacity, rng.choice(palette))
        self._register(b)

    def _register(self, b: Building) -> None:
        self.buildings[b.id] = b
        self.by_kind.setdefault(b.kind, []).append(b)

    def nearest(self, kind: str, p: Vec2) -> Building | None:
        cands = self.by_kind.get(kind, [])
        if not cands:
            return None
        return min(cands, key=lambda b: math.dist(b.door, p))

    def find_place(self, text: str) -> Building | None:
        """Retrouve un lieu à partir d'un nom ou d'un type cité dans une phrase."""
        t = text.lower()
        for b in self.buildings.values():
            if b.kind in ("home", "apartment"):
                continue
            if b.name.lower() in t:
                return b
        synonyms = {
            "police": ["police", "commissariat", "flic"], "shop": ["supérette", "superette", "épicerie", "epicerie", "magasin", "courses"],
            "cafe": ["café", "cafe", "kiosque"], "bar": ["bar", "boire un verre"], "park": ["parc", "jardin"],
            "clinic": ["clinique", "hôpital", "hopital", "médecin", "docteur"], "depot": ["dépôt", "depot", "livraison", "boulot", "travail"],
            "garage": ["garage", "mécanicien", "mecanicien"], "office": ["bureau", "tour"],
        }
        for kind, words in synonyms.items():
            if any(w in t for w in words):
                return self.by_kind.get(kind, [None])[0]
        return None

    def park_benches(self, b: "Building") -> list[tuple[float, float, float]]:
        """Bancs du parc (x, y, cap du regard d'une personne assise). Partagé avec le rendu."""
        x0, y0, x1, y1 = b.rect
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        out = []
        for k in range(8):
            ang = k / 8 * 2 * math.pi
            bx, by = cx + math.cos(ang) * 8, cy + math.sin(ang) * 8
            out.append((bx, by, math.pi / 2 if by >= cy else -math.pi / 2))
        return out

    def solid_rects(self) -> list[tuple[float, float, float, float]]:
        return [b.rect for b in self.buildings.values() if b.solid]

    def direction_words(self, frm: Vec2, to: Vec2) -> str:
        dx, dy = to[0] - frm[0], to[1] - frm[1]
        d = math.hypot(dx, dy)
        ang = math.degrees(math.atan2(dy, dx)) % 360
        dirs = ["à l'est", "au nord-est", "au nord", "au nord-ouest", "à l'ouest", "au sud-ouest", "au sud", "au sud-est"]
        word = dirs[int((ang + 22.5) // 45) % 8]
        if d < 40:
            return "juste à côté"
        return f"à environ {int(round(d, -1))} mètres {word}"


_FEM = ("Supérette", "Épicerie", "Clinique", "Tour", "Agence")
_PLURAL = ("Bureaux",)


def place_at(name: str) -> str:
    """« au Café des Quais », « à la Supérette du Canal », « chez Mireille »…"""
    first = name.split(" ")[0]
    if first.lower() == "chez":
        return name
    if name.startswith("Le "):
        return "au " + name[3:]
    if name.startswith("La "):
        return "à la " + name[3:]
    if name.startswith("L'"):
        return "à l'" + name[2:]
    if first in _PLURAL:
        return "aux " + name
    if first in _FEM:
        return ("à l'" if first[0] in "AEIOUÉÈ" else "à la ") + name
    return "au " + name


def place_the(name: str) -> str:
    """« le Café des Quais », « la Supérette du Canal »…"""
    first = name.split(" ")[0]
    if first.lower() == "chez" or name.startswith(("Le ", "La ", "L'")):
        return name
    if first in _PLURAL:
        return "les " + name
    if first in _FEM:
        return ("l'" if first[0] in "AEIOUÉÈ" else "la ") + name
    if first[0] in "AEIOUÉÈ":
        return "l'" + name
    if first[0].isdigit():
        return "le " + name
    return "le " + name
