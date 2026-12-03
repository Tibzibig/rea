"""Construction 3D du quartier à partir de la simulation.

Routes en asphalte fissuré avec relief, trottoirs dallés et bordures,
passages piétons et lignes d'arrêt, feux tricolores pilotés par la simulation,
lampadaires, arbres, bancs. Bâtiments : matériaux par type (crépi, brique,
béton), fenêtres encadrées avec appuis, bandeaux d'étage, corniches, balcons,
vitrines et auvents, toits à deux pans en tuiles pour les maisons. Une partie
des fenêtres s'allume la nuit.
"""
from __future__ import annotations

import math
import random

from panda3d.core import NodePath, TextNode, TransparencyAttrib

from . import textures
from .geom import MeshBuilder

SIGN_COLORS = {"shop": (0.95, 0.55, 0.15), "cafe": (0.55, 0.3, 0.2), "bar": (0.6, 0.15, 0.5),
               "police": (0.15, 0.25, 0.7), "depot": (0.85, 0.7, 0.1), "clinic": (0.1, 0.6, 0.3),
               "garage": (0.4, 0.4, 0.4), "office": (0.2, 0.35, 0.5)}
GLASS = (0.22, 0.28, 0.36)
FRAME = (0.86, 0.85, 0.82)
FLOOR_H = 3.3


def build_city(city, parent: NodePath) -> dict:
    rng = random.Random(42)
    root = parent.attachNewNode("city")
    out = {"root": root, "lamps": [], "lights": {}}
    size = city.size
    margin = 140.0
    h = city.road_width / 2

    # ---------------------------------------------------------------- sol, routes, trottoirs
    ground = MeshBuilder("ground")
    ground.flat(-margin, -margin, size + margin, size + margin, -0.05, (1, 1, 1), uv_repeat=4)
    g = ground.node()
    textures.apply(g, textures.grass())
    g.reparentTo(root)

    roads = MeshBuilder("roads")
    for i in range(city.n + 1):
        c = i * city.pitch
        roads.flat(c - h, -h, c + h, size + h, 0.0, (1, 1, 1), uv_repeat=8)
        for j in range(city.n):      # tronçons est-ouest entre les carrefours (pas de double couche)
            roads.flat(j * city.pitch + h, c - h, (j + 1) * city.pitch - h, c + h, 0.0, (1, 1, 1), uv_repeat=8)
    r = roads.node()
    textures.apply(r, textures.asphalt())
    r.reparentTo(root)

    marks = MeshBuilder("marks")
    white = (0.9, 0.9, 0.86)
    for i in range(city.n + 1):
        c = i * city.pitch
        for j in range(city.n):
            a = j * city.pitch + h + 4
            b = (j + 1) * city.pitch - h - 4
            y = a
            while y < b:                                  # pointillés centraux
                marks.flat(c - 0.1, y, c + 0.1, min(y + 3, b), 0.02, white)
                marks.flat(y, c - 0.1, min(y + 3, b), c + 0.1, 0.02, white)
                y += 6
            # lignes d'arrêt avant chaque carrefour (côté droit de la chaussée)
            marks.flat(c, a - 1.2, c + h - 0.3, a - 0.8, 0.021, white)
            marks.flat(c - h + 0.3, b + 0.8, c, b + 1.2, 0.021, white)
            marks.flat(b + 0.8, c, b + 1.2, c + h - 0.3, 0.021, white)
            marks.flat(a - 1.2, c - h + 0.3, a - 0.8, c, 0.021, white)
    for i in range(city.n + 1):                       # passages piétons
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

    curbs = MeshBuilder("curbs")
    curb = (0.62, 0.62, 0.6)
    tops = MeshBuilder("sidewalk_tops")
    for bx in range(city.n):
        for by in range(city.n):
            x0, y0, x1, y1 = city.block_rect(bx, by)
            curbs.box(x0, y0, -0.05, x1, y1, 0.15, curb)
            tops.flat(x0 + 0.25, y0 + 0.25, x1 - 0.25, y1 - 0.25, 0.155, (1, 1, 1), uv_repeat=2)
    curbs.node().reparentTo(root)
    tp = tops.node()
    textures.apply(tp, textures.pavers())
    tp.reparentTo(root)

    # ---------------------------------------------------------------- bâtiments
    mats = {"plaster": MeshBuilder("walls_plaster"), "brick": MeshBuilder("walls_brick"),
            "concrete": MeshBuilder("walls_concrete")}
    trim = MeshBuilder("trim")            # cadres, appuis, bandeaux, corniches, balcons
    glass = MeshBuilder("glass")          # vitres éteintes
    lit = MeshBuilder("lit_windows")      # vitres qui s'allument la nuit
    roofs = MeshBuilder("roofs")
    tiles_mb = MeshBuilder("roof_tiles")
    details = MeshBuilder("details")
    for b in city.buildings.values():
        if b.kind == "park":
            _park(city, b, root, details, rng)
            continue
        _building(b, mats, trim, glass, lit, roofs, tiles_mb, details, root, rng)
    for name, mb in mats.items():
        n = mb.node()
        textures.apply(n, {"plaster": textures.plaster(), "brick": textures.brick(), "concrete": textures.concrete()}[name])
        n.reparentTo(root)
    trim.node().reparentTo(root)
    gl = glass.node()
    gl.reparentTo(root)
    rn = roofs.node()
    textures.apply(rn, textures.roof())
    rn.reparentTo(root)
    tn = tiles_mb.node()
    textures.apply(tn, textures.tiles_roof())
    tn.reparentTo(root)
    details.node().reparentTo(root)
    ln = lit.node()
    ln.setLightOff()
    ln.reparentTo(root)
    out["lit_windows"] = ln

    # ---------------------------------------------------------------- mobilier urbain
    furn = MeshBuilder("street_furniture")
    trees = MeshBuilder("trees")
    for bx in range(city.n):
        for by in range(city.n):
            x0, y0, x1, y1 = city.block_rect(bx, by)
            for k in range(4):
                cx, cy = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)][k]
                lx, ly = cx + (0.7 if k in (0, 3) else -0.7), cy + (0.7 if k in (0, 1) else -0.7)
                # lampadaire : mât, crosse vers la rue, tête
                ax, ay = (-1 if k in (0, 3) else 1), (-1 if k in (0, 1) else 1)
                furn.cylinder((lx, ly, 0.15), (lx, ly, 6.2), 0.09, 0.06, (0.18, 0.2, 0.22), 8)
                furn.cylinder((lx, ly, 6.1), (lx + ax * 1.2, ly + ay * 1.2, 6.35), 0.045, 0.045, (0.18, 0.2, 0.22), 6)
                hx, hy = lx + ax * 1.25, ly + ay * 1.25
                furn.box(hx - 0.3, hy - 0.3, 6.2, hx + 0.3, hy + 0.3, 6.45, (0.22, 0.22, 0.24))
                out["lamps"].append((hx, hy))
            for s in range(3):     # arbres d'alignement
                t = (s + 0.5) / 3
                for (tx, ty) in ((x0 + (x1 - x0) * t, y0 + 0.9), (x0 + (x1 - x0) * t, y1 - 0.9)):
                    if rng.random() < 0.6:
                        _tree(trees, tx, ty, rng, small=True)
                        furn.box(tx - 0.6, ty - 0.6, 0.155, tx + 0.6, ty + 0.6, 0.17, (0.3, 0.24, 0.18))
            # poubelles et bornes
            for _ in range(2):
                px, py = rng.uniform(x0 + 4, x1 - 4), y0 + 0.5
                furn.cylinder((px, py, 0.15), (px, py, 1.0), 0.25, 0.27, (0.2, 0.35, 0.25), 10)
    furn.node().reparentTo(root)
    trees.node().reparentTo(root)

    bulbs = MeshBuilder("bulbs")
    for lx, ly in out["lamps"]:
        bulbs.box(lx - 0.24, ly - 0.24, 6.12, lx + 0.24, ly + 0.24, 6.2, (1.0, 0.92, 0.7))
    bn = bulbs.node()
    bn.setLightOff()
    bn.reparentTo(root)
    out["bulbs"] = bn

    # ---------------------------------------------------------------- feux tricolores
    lights_root = root.attachNewNode("traffic_lights")
    poles = MeshBuilder("tl_poles")
    for i in range(city.n + 1):
        for j in range(city.n + 1):
            node = (i, j)
            cx, cy = i * city.pitch, j * city.pitch
            heads = {"ns": {c: MeshBuilder(f"tl_{c}") for c in ("red", "yellow", "green")},
                     "ew": {c: MeshBuilder(f"tl_{c}") for c in ("red", "yellow", "green")}}
            # Un feu par voie d'arrivée, à droite avant le carrefour, tourné vers les voitures qui arrivent.
            for axis, dx, dy in (("ns", 0, -1), ("ns", 0, 1), ("ew", -1, 0), ("ew", 1, 0)):
                # voiture arrivant depuis (dx, dy) : elle roule vers -(dx, dy), sa droite est (-dy, dx)… côté trottoir
                ax, ay = cx + dx * (h + 0.8) - dy * (h + 0.8), cy + dy * (h + 0.8) + dx * (h + 0.8)
                if not (-1 < ax < size + 1 and -1 < ay < size + 1):
                    continue
                poles.cylinder((ax, ay, 0.15), (ax, ay, 3.4), 0.07, 0.06, (0.15, 0.15, 0.16), 8)
                fx, fy = dx, dy       # la face des feux regarde vers les voitures qui arrivent
                bx0, by0 = ax - 0.18, ay - 0.18
                poles.box(bx0, by0, 2.3, ax + 0.18, ay + 0.18, 3.35, (0.1, 0.1, 0.11))
                for c, z in (("red", 3.1), ("yellow", 2.82), ("green", 2.54)):
                    col = {"red": (1, 0.12, 0.08), "yellow": (1, 0.75, 0.1), "green": (0.15, 1, 0.35)}[c]
                    heads[axis][c].ellipsoid(ax + fx * 0.19, ay + fy * 0.19, z, 0.1 if fx == 0 else 0.03,
                                             0.1 if fy == 0 else 0.03, 0.1, col, 10, 5)
            group = {}
            for axis in ("ns", "ew"):
                group[axis] = {}
                for c, mb in heads[axis].items():
                    n = mb.node()
                    n.reparentTo(lights_root)
                    n.setLightOff()
                    group[axis][c] = n
            out["lights"][node] = group
    poles.node().reparentTo(root)

    # ---------------------------------------------------------------- collines au loin
    hills = MeshBuilder("hills")
    hr = random.Random(9)
    for i in range(40):
        a = i / 40 * 2 * math.pi
        d = size / 2 + margin + hr.uniform(60, 160)
        cx, cy = size / 2 + math.cos(a) * d, size / 2 + math.sin(a) * d
        w = hr.uniform(60, 120)
        hills.ellipsoid(cx, cy, -5, w, w, hr.uniform(25, 70), (0.33, 0.43, 0.3), 14, 6, z_min=0.0)
    hills.node().reparentTo(root)

    static = root.attachNewNode("static")
    for ch in list(root.getChildren()):
        if ch.getName() not in ("lit_windows", "bulbs", "traffic_lights", "static") and not ch.node().isOfType(TextNode.getClassType()):
            ch.wrtReparentTo(static)
    static.flattenStrong()
    out["lit_windows"].flattenStrong()
    return out


# ====================================================================== bâtiments
def _building(b, mats, trim, glass, lit, roofs, tiles_mb, details, root, rng):
    x0, y0, x1, y1 = b.rect
    H = b.height
    kind = b.kind
    commercial = kind in ("shop", "cafe", "bar")
    if kind == "office":
        mat = "concrete"
    elif kind in ("apartment", "home") and rng.random() < 0.35:
        mat = "brick"
    elif kind in ("depot", "garage"):
        mat = "concrete"
    else:
        mat = "plaster"
    wall_col = (1, 1, 1) if mat == "brick" else b.color
    mb = mats[mat]
    us = 1 / 1.0 if mat == "brick" else 1 / 2.0
    mb.box(x0, y0, 0.15, x1, y1, H, wall_col, top=(0.35, 0.35, 0.35), uv_scale=(us, us))
    facing_south = b.door[1] < y0
    floors = max(1, int((H - 0.6) // FLOOR_H))
    lit_p = {"apartment": 0.45, "home": 0.5, "office": 0.35}.get(kind, 0.3)
    # Façades : 4 côtés, fenêtres par travée.
    sides = [((x0, y0), (x1, y0), (0, -1)), ((x1, y1), (x0, y1), (0, 1)), ((x1, y0), (x1, y1), (1, 0)), ((x0, y1), (x0, y0), (-1, 0))]
    for (ax, ay), (bx, by), (nx, ny) in sides:
        L = math.hypot(bx - ax, by - ay)
        ux, uy = (bx - ax) / L, (by - ay) / L
        street_front = (ny == -1 and facing_south) or (ny == 1 and not facing_south)
        bay = 3.6 if kind != "office" else 2.4
        n_bays = max(1, int(L // bay))
        off = (L - n_bays * bay) / 2
        for f in range(floors):
            z0 = 0.15 + f * FLOOR_H
            if f == 0 and (commercial or kind in ("police", "clinic", "depot", "garage")) and street_front:
                continue     # rez-de-chaussée sur rue : vitrine (voir plus bas)
            for k in range(n_bays):
                cu = off + (k + 0.5) * bay
                if f == 0 and street_front and abs((ax + ux * cu) - b.door[0]) < 2.2 and abs((ay + uy * cu) - b.door[1]) < 9:
                    continue  # la porte d'entrée occupe cette travée
                wx, wy = ax + ux * cu, ay + uy * cu
                if kind == "office":
                    ww, wz0, wz1 = bay * 0.42, z0 + 0.5, z0 + FLOOR_H - 0.35
                else:
                    ww, wz0, wz1 = 0.65, z0 + 0.95, z0 + 2.55
                target = lit if rng.random() < lit_p and kind not in ("depot", "garage") else glass
                _window(trim, target, wx, wy, ux, uy, nx, ny, ww, wz0, wz1, kind)
                if kind == "apartment" and f >= 1 and k % 2 == 0 and street_front:
                    _balcony(trim, wx, wy, ux, uy, nx, ny, z0)
            if f >= 1:       # bandeau d'étage
                _band(trim, ax, ay, bx, by, nx, ny, z0 - 0.08, z0 + 0.08, 0.08, tuple(c * 0.92 for c in FRAME))
        _band(trim, ax, ay, bx, by, nx, ny, H - 0.35, H, 0.25, tuple(c * 0.85 for c in FRAME))     # corniche
        _band(trim, ax, ay, bx, by, nx, ny, 0.15, 0.6, 0.06, (0.42, 0.4, 0.38))                  # soubassement
    # Toit
    if kind == "home":
        _gable(tiles_mb, x0 - 0.4, y0 - 0.4, x1 + 0.4, y1 + 0.4, H, min(3.2, (x1 - x0) * 0.3))
    else:
        roofs.box(x0 + 0.25, y0 + 0.25, H, x1 - 0.25, y1 - 0.25, H + 0.05, (0.55, 0.55, 0.55))
        _band(roofs, x0, y0, x1, y0, 0, -1, H, H + 0.8, 0.25, (0.5, 0.5, 0.5))
        _band(roofs, x1, y1, x0, y1, 0, 1, H, H + 0.8, 0.25, (0.5, 0.5, 0.5))
        _band(roofs, x1, y0, x1, y1, 1, 0, H, H + 0.8, 0.25, (0.5, 0.5, 0.5))
        _band(roofs, x0, y1, x0, y0, -1, 0, H, H + 0.8, 0.25, (0.5, 0.5, 0.5))
        for _ in range(rng.randint(1, 3 if H > 15 else 1)):
            cx, cy = rng.uniform(x0 + 3, x1 - 6), rng.uniform(y0 + 3, y1 - 6)
            roofs.box(cx, cy, H, cx + 2.5, cy + 2.0, H + 1.6, (0.62, 0.62, 0.64))
            roofs.cylinder((cx + 1.2, cy + 1.0, H + 1.6), (cx + 1.2, cy + 1.0, H + 2.1), 0.6, 0.6, (0.5, 0.5, 0.52), 10)
    # Porte, vitrine, enseigne, auvent
    dx = b.door[0]
    fy = y0 if facing_south else y1
    sgn = -1 if facing_south else 1
    details.box(dx - 1.1, fy + sgn * 0.02 - 0.1, 0.15, dx + 1.1, fy + sgn * 0.02 + 0.1, 2.75, (0.82, 0.8, 0.78))
    details.box(dx - 0.9, fy + sgn * 0.08 - 0.06, 0.15, dx + 0.9, fy + sgn * 0.08 + 0.06, 2.55,
                (0.3, 0.2, 0.13) if not commercial else (0.25, 0.3, 0.35))
    details.box(dx + 0.55, fy + sgn * 0.16 - 0.04, 1.1, dx + 0.65, fy + sgn * 0.16 + 0.04, 1.2, (0.85, 0.75, 0.3))
    if commercial or kind in ("police", "clinic", "depot", "garage"):
        sc = SIGN_COLORS.get(kind, (0.5, 0.5, 0.5))
        # vitrines de part et d'autre de la porte
        for xa, xb in ((x0 + 1.0, dx - 1.3), (dx + 1.3, x1 - 1.0)):
            if xb - xa < 1.0:
                continue
            details.box(xa - 0.12, fy + sgn * 0.05 - 0.1, 0.15, xb + 0.12, fy + sgn * 0.05 + 0.1, 0.7, (0.3, 0.3, 0.32))
            target = lit if kind != "garage" else glass
            target.quad(*_facing_quad(xa, xb, fy + sgn * 0.06, 0.7, 2.7, sgn), (0, sgn, 0), (0.55, 0.6, 0.65) if target is glass else (1, 0.88, 0.62))
            details.box(xa - 0.12, fy + sgn * 0.05 - 0.1, 2.7, xb + 0.12, fy + sgn * 0.05 + 0.1, 2.85, (0.3, 0.3, 0.32))
            for xm in [xa + (xb - xa) * t for t in (0.33, 0.66)]:
                details.box(xm - 0.04, fy + sgn * 0.08 - 0.03, 0.7, xm + 0.04, fy + sgn * 0.08 + 0.03, 2.7, (0.3, 0.3, 0.32))
        details.box(x0 + 1, fy + sgn * 0.35 - 0.18, 3.0, x1 - 1, fy + sgn * 0.35 + 0.18, 3.9, sc)
        _sign(root, b.name, ((x0 + x1) / 2, fy + sgn * 0.55), 3.45, facing_south)
        # auvent incliné rayé
        n_str = int((x1 - x0 - 2) / 1.0)
        for k in range(n_str):
            xa = x0 + 1 + k * 1.0
            col = sc if k % 2 == 0 else (0.95, 0.94, 0.9)
            details.quad((xa, fy + sgn * 0.1, 2.95), (xa + 1.0, fy + sgn * 0.1, 2.95), (xa + 1.0, fy + sgn * 1.9, 2.55),
                         (xa, fy + sgn * 1.9, 2.55), (0, sgn * 0.2, 0.98), col) if sgn < 0 else \
                details.quad((xa + 1.0, fy + sgn * 0.1, 2.95), (xa, fy + sgn * 0.1, 2.95), (xa, fy + sgn * 1.9, 2.55),
                             (xa + 1.0, fy + sgn * 1.9, 2.55), (0, sgn * 0.2, 0.98), col)
    elif kind != "home":
        _sign(root, b.name, (dx, fy + sgn * 0.25), 3.0, facing_south, scale=0.4)
    if kind == "police":
        details.cylinder((x0 + 2.15, y0 + 2.15, H), (x0 + 2.15, y0 + 2.15, H + 6), 0.06, 0.05, (0.8, 0.8, 0.8), 6)
        details.box(x0 + 2.2, y0 + 2.12, H + 4.6, x0 + 4.0, y0 + 2.18, H + 5.8, (0.2, 0.3, 0.8))


def _facing_quad(xa, xb, y, z0, z1, sgn):
    if sgn < 0:
        return (xa, y, z0), (xb, y, z0), (xb, y, z1), (xa, y, z1)
    return (xb, y, z0), (xa, y, z0), (xa, y, z1), (xb, y, z1)


def _window(trim, target, wx, wy, ux, uy, nx, ny, ww, z0, z1, kind):
    """Fenêtre : vitre en léger retrait, cadre, appui et linteau."""
    hw = ww / 2
    o = 0.02
    p0 = (wx - ux * hw + nx * o, wy - uy * hw + ny * o)
    p1 = (wx + ux * hw + nx * o, wy + uy * hw + ny * o)
    col = (1.0, 0.86, 0.6) if target.name == "lit_windows" else GLASS
    target.quad((p0[0], p0[1], z0), (p1[0], p1[1], z0), (p1[0], p1[1], z1), (p0[0], p0[1], z1), (nx, ny, 0), col)
    t = 0.07
    d = 0.1
    # montants et traverses (boîtes fines dépassant de la façade)
    def bx(a0, a1, z_0, z_1, depth=d):
        ca = (wx + ux * a0, wy + uy * a0)
        cb = (wx + ux * a1, wy + uy * a1)
        xs = sorted((ca[0], cb[0], ca[0] + nx * depth, cb[0] + nx * depth))
        ys = sorted((ca[1], cb[1], ca[1] + ny * depth, cb[1] + ny * depth))
        trim.box(xs[0], ys[0], z_0, xs[-1], ys[-1], z_1, FRAME)
    bx(-hw - t, -hw, z0, z1)
    bx(hw, hw + t, z0, z1)
    bx(-hw - t, hw + t, z1, z1 + t)
    bx(-hw - 0.12, hw + 0.12, z0 - 0.08, z0, depth=0.2)            # appui
    if kind != "office":
        bx(-0.025, 0.025, z0, z1, depth=0.05)                       # meneau
        bx(-hw, hw, (z0 + z1) / 2 + 0.25, (z0 + z1) / 2 + 0.29, depth=0.05)


def _balcony(trim, wx, wy, ux, uy, nx, ny, z0):
    hw = 1.1
    depth = 1.0
    xs = sorted((wx - ux * hw, wx + ux * hw, wx - ux * hw + nx * depth, wx + ux * hw + nx * depth))
    ys = sorted((wy - uy * hw, wy + uy * hw, wy - uy * hw + ny * depth, wy + uy * hw + ny * depth))
    trim.box(xs[0], ys[0], z0 - 0.05, xs[-1], ys[-1], z0 + 0.1, (0.75, 0.74, 0.72))
    rail = (0.18, 0.18, 0.2)
    fx, fy = wx + nx * depth, wy + ny * depth
    xs2 = sorted((fx - ux * hw, fx + ux * hw, fx - ux * hw + nx * 0.04, fx + ux * hw + nx * 0.04))
    ys2 = sorted((fy - uy * hw, fy + uy * hw, fy - uy * hw + ny * 0.04, fy + uy * hw + ny * 0.04))
    trim.box(xs2[0], ys2[0], z0 + 0.95, xs2[-1], ys2[-1], z0 + 1.0, rail)
    for k in range(9):
        a = -hw + k * (2 * hw / 8)
        px, py = fx + ux * a, fy + uy * a
        trim.box(px - 0.015, py - 0.015, z0 + 0.1, px + 0.015, py + 0.015, z0 + 0.95, rail)


def _band(mb, ax, ay, bx, by, nx, ny, z0, z1, depth, color):
    xs = sorted((ax, bx, ax + nx * depth, bx + nx * depth))
    ys = sorted((ay, by, ay + ny * depth, by + ny * depth))
    ext = depth   # recouvre les angles
    x_0, x_1 = xs[0] - (ext if ny else 0), xs[-1] + (ext if ny else 0)
    y_0, y_1 = ys[0] - (ext if nx else 0), ys[-1] + (ext if nx else 0)
    mb.box(x_0, y_0, z0, x_1, y_1, z1, color)


def _gable(mb, x0, y0, x1, y1, z, rise):
    """Toit à deux pans (faîtage selon x)."""
    cy = (y0 + y1) / 2
    col = (1, 1, 1)
    L = x1 - x0
    slope = math.hypot(cy - y0, rise)
    n1 = (0, -(rise), (cy - y0))
    nn = math.hypot(*n1)
    n1 = (0, n1[1] / nn, n1[2] / nn)
    mb.quad((x0, y0, z), (x1, y0, z), (x1, cy, z + rise), (x0, cy, z + rise), n1, col, ((0, 0), (L / 2, 0), (L / 2, slope / 2), (0, slope / 2)))
    mb.quad((x1, y1, z), (x0, y1, z), (x0, cy, z + rise), (x1, cy, z + rise), (0, -n1[1], n1[2]), col,
            ((0, 0), (L / 2, 0), (L / 2, slope / 2), (0, slope / 2)))
    mb.tri((x0, y1, z), (x0, y0, z), (x0, cy, z + rise), (0.8, 0.75, 0.7), (-1, 0, 0))
    mb.tri((x1, y0, z), (x1, y1, z), (x1, cy, z + rise), (0.8, 0.75, 0.7), (1, 0, 0))
    mb.box(x0 + L * 0.7, cy + 0.6, z + rise * 0.4, x0 + L * 0.7 + 0.7, cy + 1.3, z + rise + 0.9, (0.55, 0.3, 0.22))   # cheminée


# ====================================================================== parc et végétation
def _park(city, b, root, details: MeshBuilder, rng):
    x0, y0, x1, y1 = b.rect
    lawn = MeshBuilder("park_lawn")
    lawn.flat(x0, y0, x1, y1, 0.16, (1, 1, 1), uv_repeat=4)
    ln = lawn.node()
    textures.apply(ln, textures.grass())
    ln.reparentTo(root)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    path = (0.74, 0.68, 0.56)
    details.flat(cx - 1.5, y0 - 3, cx + 1.5, y1, 0.17, path)
    details.flat(x0, cy - 1.5, x1, cy + 1.5, 0.171, path)
    m = 2.5        # allée de jogging en boucle
    for (ax, ay, bx, by) in ((x0 + m - 0.7, y0 + m - 0.7, x1 - m + 0.7, y0 + m + 0.7), (x0 + m - 0.7, y1 - m - 0.7, x1 - m + 0.7, y1 - m + 0.7),
                             (x0 + m - 0.7, y0 + m - 0.7, x0 + m + 0.7, y1 - m + 0.7), (x1 - m - 0.7, y0 + m - 0.7, x1 - m + 0.7, y1 - m + 0.7)):
        details.flat(ax, ay, bx, by, 0.168, (0.6, 0.45, 0.38))
    # fontaine centrale
    details.cylinder((cx, cy, 0.17), (cx, cy, 0.7), 4.2, 4.2, (0.72, 0.72, 0.74), 24)
    details.cylinder((cx, cy, 0.7), (cx, cy, 0.71), 3.7, 3.7, (0.3, 0.5, 0.78), 24)
    details.cylinder((cx, cy, 0.7), (cx, cy, 2.0), 0.35, 0.25, (0.75, 0.75, 0.78), 12)
    details.cylinder((cx, cy, 2.0), (cx, cy, 2.15), 1.2, 1.2, (0.75, 0.75, 0.78), 16)
    trees = MeshBuilder("park_trees")
    for _ in range(26):
        tx, ty = rng.uniform(x0 + 4, x1 - 4), rng.uniform(y0 + 4, y1 - 4)
        if abs(tx - cx) < 10 and abs(ty - cy) < 10 or abs(tx - cx) < 3 or abs(ty - cy) < 3:
            continue
        _tree(trees, tx, ty, rng)
    trees.node().reparentTo(root)
    for bxp, byp, hd in city.park_benches(b):      # bancs (mêmes positions que la simulation)
        back = 1 if hd < 0 else -1                  # dossier derrière la personne assise
        details.box(bxp - 0.9, byp - 0.25, 0.45, bxp + 0.9, byp + 0.25, 0.52, (0.55, 0.36, 0.2))
        details.box(bxp - 0.9, byp + back * 0.25 - 0.04, 0.52, bxp + 0.9, byp + back * 0.25 + 0.04, 0.95, (0.55, 0.36, 0.2))
        for ex in (-0.8, 0.8):
            details.box(bxp + ex - 0.04, byp - 0.25, 0.17, bxp + ex + 0.04, byp + 0.25, 0.45, (0.15, 0.15, 0.16))


def _tree(mb: MeshBuilder, x, y, rng, small=False):
    th = rng.uniform(2.2, 3.0) if small else rng.uniform(3, 5)
    mb.cylinder((x, y, 0.15), (x, y, th + 0.5), 0.16 if small else 0.25, 0.1, (0.33, 0.24, 0.16), 7)
    r = rng.uniform(1.0, 1.5) if small else rng.uniform(1.8, 2.8)
    base = (0.2 + rng.uniform(-0.04, 0.04), 0.42 + rng.uniform(-0.08, 0.08), 0.17 + rng.uniform(-0.03, 0.03))
    for k in range(4 if small else 6):
        a = rng.uniform(0, 2 * math.pi)
        d = rng.uniform(0, r * 0.5)
        rr = r * rng.uniform(0.55, 0.85)
        sh = rng.uniform(0.85, 1.15)
        mb.ellipsoid(x + math.cos(a) * d, y + math.sin(a) * d, th + r * 0.5 + rng.uniform(-0.3, 0.6) * r * 0.6,
                     rr, rr, rr * 0.85, tuple(c * sh for c in base), 9, 6)


def _sign(root, text, pos, z, facing_south, scale=0.75):
    tn = TextNode("sign")
    tn.setText(text)
    tn.setAlign(TextNode.ACenter)
    tn.setTextColor(1, 1, 1, 1)
    np_ = root.attachNewNode(tn)
    np_.setScale(scale)
    np_.setPos(pos[0], pos[1], z)
    np_.setH(0 if facing_south else 180)
    np_.setTwoSided(False)
    np_.setLightOff()
    np_.setShaderOff()
    np_.setTransparency(TransparencyAttrib.MAlpha)
