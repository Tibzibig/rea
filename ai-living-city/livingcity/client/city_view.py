"""Construction 3D du quartier à partir de la simulation (routes, bâtiments, parc, mobilier)."""
from __future__ import annotations

import math
import random

from panda3d.core import NodePath, TextNode, TransparencyAttrib

from . import textures
from .geom import MeshBuilder

SIGN_COLORS = {"shop": (0.95, 0.55, 0.15), "cafe": (0.55, 0.3, 0.2), "bar": (0.6, 0.15, 0.5),
               "police": (0.15, 0.25, 0.7), "depot": (0.85, 0.7, 0.1), "clinic": (0.1, 0.6, 0.3),
               "garage": (0.4, 0.4, 0.4), "office": (0.2, 0.35, 0.5)}


def build_city(city, parent: NodePath) -> dict:
    rng = random.Random(42)
    root = parent.attachNewNode("city")
    out = {"root": root, "lamps": []}
    size = city.size
    margin = 120.0

    # ---------------------------------------------------------------- sol, routes, trottoirs
    ground = MeshBuilder("ground")
    ground.flat(-margin, -margin, size + margin, size + margin, -0.05, (1, 1, 1), uv_repeat=6)
    g = ground.node()
    g.setTexture(textures.grass())
    g.reparentTo(root)

    roads = MeshBuilder("roads")
    h = city.road_width / 2
    for i in range(city.n + 1):
        c = i * city.pitch
        roads.flat(c - h, -h, c + h, size + h, 0.0, (1, 1, 1), uv_repeat=8)
        roads.flat(-h, c - h, size + h, c + h, 0.001, (1, 1, 1), uv_repeat=8)
    r = roads.node()
    r.setTexture(textures.asphalt())
    r.reparentTo(root)

    marks = MeshBuilder("marks")
    white = (0.92, 0.92, 0.88)
    for i in range(city.n + 1):
        c = i * city.pitch
        for j in range(city.n):
            a = j * city.pitch + h + 2
            b = (j + 1) * city.pitch - h - 2
            y = a
            while y < b:                                  # pointillés centraux
                marks.flat(c - 0.12, y, c + 0.12, min(y + 3, b), 0.02, white)
                marks.flat(y, c - 0.12, min(y + 3, b), c + 0.12, 0.02, white)
                y += 6
    # passages piétons : bandes à l'entrée de chaque carrefour
    for i in range(city.n + 1):
        for j in range(city.n + 1):
            cx, cy = i * city.pitch, j * city.pitch
            for k in range(-5, 6):
                o = k * 1.2
                for side in (-1, 1):
                    y = cy + side * (h + 1.4)
                    if 0 <= y <= size:
                        marks.flat(cx + o - 0.3, y - 1.1, cx + o + 0.3, y + 1.1, 0.022, white)
                    x = cx + side * (h + 1.4)
                    if 0 <= x <= size:
                        marks.flat(x - 1.1, cy + o - 0.3, x + 1.1, cy + o + 0.3, 0.022, white)
    marks.node().reparentTo(root)

    walks = MeshBuilder("sidewalks")
    curb = (0.55, 0.55, 0.53)
    for bx in range(city.n):
        for by in range(city.n):
            x0, y0, x1, y1 = city.block_rect(bx, by)
            walks.box(x0, y0, -0.05, x1, y1, 0.15, curb)
    walks.node().reparentTo(root)
    # le dessus des trottoirs : uv propres
    tops = MeshBuilder("sidewalk_tops")
    for bx in range(city.n):
        for by in range(city.n):
            x0, y0, x1, y1 = city.block_rect(bx, by)
            tops.flat(x0, y0, x1, y1, 0.16, (1, 1, 1), uv_repeat=2)
    tp = tops.node()
    tp.setTexture(textures.pavement())
    tp.reparentTo(root)

    # ---------------------------------------------------------------- bâtiments
    facade_tex = {}
    groups: dict[str, MeshBuilder] = {}
    roofs = MeshBuilder("roofs")
    details = MeshBuilder("details")
    for b in city.buildings.values():
        x0, y0, x1, y1 = b.rect
        if b.kind == "park":
            _park(city, b, root, details, rng)
            continue
        kind = b.kind if b.kind in ("office", "shop", "cafe", "bar", "garage", "depot") else "res"
        mb = groups.setdefault(kind, MeshBuilder(f"bld_{kind}"))
        if kind not in facade_tex:
            facade_tex[kind] = textures.facade(kind, seed=len(facade_tex))
        floor_h = 3.4
        col = b.color
        ground_floor = b.kind in ("shop", "cafe", "bar")
        mb.box(x0, y0, 0.15, x1, y1, b.height, col, top=(0.4, 0.4, 0.4), uv_scale=(1 / 3.6, 1 / floor_h))
        roofs.box(x0 - 0.3, y0 - 0.3, b.height, x1 + 0.3, y1 + 0.3, b.height + 0.6, (0.42, 0.4, 0.38))
        if b.kind == "home":   # toit à deux pans simplifié : un gros chapeau sombre
            roofs.box(x0 + 1, y0 + 1, b.height + 0.6, x1 - 1, y1 - 1, b.height + 2.2, (0.45, 0.22, 0.18))
        elif b.height > 20:    # édicules techniques
            for _ in range(rng.randint(1, 3)):
                cx, cy = rng.uniform(x0 + 3, x1 - 6), rng.uniform(y0 + 3, y1 - 6)
                roofs.box(cx, cy, b.height + 0.6, cx + 3, cy + 3, b.height + 3, (0.55, 0.55, 0.55))
        # porte
        dx = b.door[0]
        facing_south = b.door[1] < y0
        fy = y0 if facing_south else y1
        sgn = -1 if facing_south else 1
        details.box(dx - 1.0, fy + sgn * 0.05 - 0.15, 0.15, dx + 1.0, fy + sgn * 0.05 + 0.15, 2.6, (0.25, 0.18, 0.12))
        if ground_floor or b.kind in ("police", "depot", "clinic", "garage", "office"):
            sc = SIGN_COLORS.get(b.kind, (0.5, 0.5, 0.5))
            details.box(x0 + 1, fy + sgn * 0.4 - 0.2, 3.0, x1 - 1, fy + sgn * 0.4 + 0.2, 4.0, sc)
            _sign(root, b.name, ((x0 + x1) / 2, fy + sgn * 0.65), 3.5, facing_south)
            # auvent
            details.box(x0 + 1, fy + sgn * 0.2, 2.8, x1 - 1, fy + sgn * 1.8, 2.95, tuple(min(1, c * 1.2) for c in sc))
        if b.kind == "police":
            details.box(x0 + 2, y0 + 2, b.height + 0.6, x0 + 2.3, y0 + 2.3, b.height + 6, (0.8, 0.8, 0.8))
            details.box(x0 + 2.3, y0 + 2.2, b.height + 4.6, x0 + 4.0, y0 + 2.25, b.height + 5.8, (0.2, 0.3, 0.8))
    for kind, mb in groups.items():
        n = mb.node()
        n.setTexture(facade_tex[kind])
        n.reparentTo(root)
    rn = roofs.node()
    rn.setTexture(textures.roof())
    rn.reparentTo(root)
    details.node().reparentTo(root)

    # ---------------------------------------------------------------- mobilier urbain
    furn = MeshBuilder("street_furniture")
    for bx in range(city.n):
        for by in range(city.n):
            x0, y0, x1, y1 = city.block_rect(bx, by)
            for k in range(4):
                cx, cy = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)][k]
                lx, ly = cx + (0.7 if k in (0, 3) else -0.7), cy + (0.7 if k in (0, 1) else -0.7)
                furn.box(lx - 0.1, ly - 0.1, 0.15, lx + 0.1, ly + 0.1, 6.0, (0.2, 0.22, 0.24))
                furn.box(lx - 0.35, ly - 0.35, 5.9, lx + 0.35, ly + 0.35, 6.2, (0.25, 0.25, 0.27))
                out["lamps"].append((lx, ly))
            # arbres d'alignement
            for s in range(3):
                t = (s + 0.5) / 3
                for (tx, ty) in ((x0 + (x1 - x0) * t, y0 + 0.9), (x0 + (x1 - x0) * t, y1 - 0.9)):
                    if rng.random() < 0.6:
                        _tree(furn, tx, ty, rng, small=True)
    furn.node().reparentTo(root)

    # bulbes des lampadaires (s'allument la nuit)
    bulbs = MeshBuilder("bulbs")
    for lx, ly in out["lamps"]:
        bulbs.box(lx - 0.25, ly - 0.25, 5.65, lx + 0.25, ly + 0.25, 5.9, (1.0, 0.92, 0.7))
    bn = bulbs.node()
    bn.setLightOff()
    bn.reparentTo(root)
    out["bulbs"] = bn

    # ---------------------------------------------------------------- collines au loin
    hills = MeshBuilder("hills")
    hr = random.Random(9)
    for i in range(36):
        a = i / 36 * 2 * math.pi
        d = size / 2 + margin + hr.uniform(40, 120)
        cx, cy = size / 2 + math.cos(a) * d, size / 2 + math.sin(a) * d
        w = hr.uniform(40, 90)
        hills.box(cx - w, cy - w, -1, cx + w, cy + w, hr.uniform(15, 55), (0.35, 0.45, 0.33), top=(0.3, 0.42, 0.28))
    hills.node().reparentTo(root)

    root.flattenStrong()
    return out


def _tree(mb: MeshBuilder, x, y, rng, small=False):
    th = rng.uniform(2.2, 3.0) if small else rng.uniform(3, 5)
    mb.box(x - 0.15, y - 0.15, 0.15, x + 0.15, y + 0.15, th, (0.35, 0.25, 0.15))
    r = rng.uniform(1.0, 1.5) if small else rng.uniform(1.8, 2.8)
    green = (0.2 + rng.uniform(-0.05, 0.05), 0.45 + rng.uniform(-0.08, 0.08), 0.18)
    mb.box(x - r, y - r, th - 0.3, x + r, y + r, th + r * 1.3, green)
    mb.box(x - r * 0.6, y - r * 0.6, th + r * 1.2, x + r * 0.6, y + r * 0.6, th + r * 1.9, tuple(c * 1.1 for c in green))


def _park(city, b, root, details: MeshBuilder, rng):
    x0, y0, x1, y1 = b.rect
    lawn = MeshBuilder("park_lawn")
    lawn.flat(x0, y0, x1, y1, 0.16, (1, 1, 1), uv_repeat=6)
    ln = lawn.node()
    ln.setTexture(textures.grass())
    ln.reparentTo(root)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    path = (0.72, 0.66, 0.55)
    details.flat(cx - 1.5, y0 - 3, cx + 1.5, y1, 0.17, path)
    details.flat(x0, cy - 1.5, x1, cy + 1.5, 0.171, path)
    # fontaine centrale
    details.box(cx - 4, cy - 4, 0.17, cx + 4, cy + 4, 0.7, (0.7, 0.7, 0.72))
    details.box(cx - 3.4, cy - 3.4, 0.6, cx + 3.4, cy + 3.4, 0.65, (0.3, 0.5, 0.75))
    details.box(cx - 0.5, cy - 0.5, 0.65, cx + 0.5, cy + 0.5, 2.2, (0.75, 0.75, 0.78))
    for _ in range(26):
        tx, ty = rng.uniform(x0 + 3, x1 - 3), rng.uniform(y0 + 3, y1 - 3)
        if abs(tx - cx) < 4 or abs(ty - cy) < 4:
            continue
        _tree(details, tx, ty, rng)
    for k in range(8):   # bancs
        ang = k / 8 * 2 * math.pi
        bx, by = cx + math.cos(ang) * 8, cy + math.sin(ang) * 8
        details.box(bx - 0.9, by - 0.3, 0.45, bx + 0.9, by + 0.3, 0.55, (0.5, 0.33, 0.2))
        details.box(bx - 0.9, by - 0.3, 0.17, bx - 0.8, by + 0.3, 0.45, (0.2, 0.2, 0.2))
        details.box(bx + 0.8, by - 0.3, 0.17, bx + 0.9, by + 0.3, 0.45, (0.2, 0.2, 0.2))


def _sign(root, text, pos, z, facing_south):
    tn = TextNode("sign")
    tn.setText(text)
    tn.setAlign(TextNode.ACenter)
    tn.setTextColor(1, 1, 1, 1)
    np_ = root.attachNewNode(tn)
    np_.setScale(0.75)
    np_.setPos(pos[0], pos[1], z)
    np_.setH(0 if facing_south else 180)
    np_.setTwoSided(False)
    np_.setLightOff()
    np_.setTransparency(TransparencyAttrib.MAlpha)
