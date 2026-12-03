"""Rendu des intérieurs (pièce principale de chaque bâtiment).

Les intérieurs sont construits à la demande, loin de la ville (x ≈ 5000), à partir
des plans partagés avec la simulation (`sim.interiors`). Les murs ne sont visibles
que de l'intérieur : la caméra peut rester derrière le joueur sans être masquée
(vue « en coupe »). Le mur sud a une ouverture pour la porte.
"""
from __future__ import annotations

from panda3d.core import NodePath, PointLight, TextNode, Vec4

from . import textures
from .geom import MeshBuilder

ORIGIN = (5000.0, 5000.0)
WALL_H = 3.0

FLOOR_TEX = {"wood": textures.wood_floor, "tiles": textures.tiles, "concrete": textures.concrete, "carpet": textures.carpet}


class InteriorView:
    def __init__(self, parent: NodePath):
        self.root = parent.attachNewNode("interiors")
        self.cache: dict[str, NodePath] = {}
        self.current: str | None = None

    @staticmethod
    def to_world(ix: float, iy: float) -> tuple[float, float]:
        return ORIGIN[0] + ix, ORIGIN[1] + iy

    def show(self, interior, title: str = "") -> NodePath:
        if self.current and self.current != interior.building_id:
            self.cache[self.current].hide()
        node = self.cache.get(interior.building_id)
        if node is None:
            node = build_interior_node(interior, self.root, title)
            self.cache[interior.building_id] = node
        node.show()
        self.current = interior.building_id
        return node

    def hide(self) -> None:
        if self.current:
            self.cache[self.current].hide()
        self.current = None


def build_interior_node(it, parent: NodePath, title: str = "") -> NodePath:
    root = parent.attachNewNode(f"interior_{it.building_id}")
    root.setPos(ORIGIN[0], ORIGIN[1], 0)
    w, d = it.w, it.d
    fl = MeshBuilder("floor")
    fl.flat(0, 0, w, d, 0.0, (1, 1, 1), uv_repeat=2.0)
    fn = fl.node()
    textures.apply(fn, FLOOR_TEX.get(it.floor, textures.wood_floor)())
    fn.reparentTo(root)

    walls = MeshBuilder("walls")
    col = it.wall_color
    dx0, dx1 = w / 2 - 0.8, w / 2 + 0.8
    # murs vus de l'intérieur uniquement (normales vers la pièce)
    walls.wall(0, 0, dx0, 0, 0, WALL_H, col, (0.5, 0.5), inward=True)
    walls.wall(dx1, 0, w, 0, 0, WALL_H, col, (0.5, 0.5), inward=True)
    walls.wall(dx0, 0, dx1, 0, 2.3, WALL_H, col, (0.5, 0.5), inward=True)
    walls.wall(w, 0, w, d, 0, WALL_H, col, (0.5, 0.5), inward=True)
    walls.wall(w, d, 0, d, 0, WALL_H, col, (0.5, 0.5), inward=True)
    walls.wall(0, d, 0, 0, 0, WALL_H, col, (0.5, 0.5), inward=True)
    walls.quad((0, d, WALL_H), (w, d, WALL_H), (w, 0, WALL_H), (0, 0, WALL_H), (0, 0, -1), tuple(min(1, c * 1.08) for c in col),
               ((0, 0), (w * 0.5, 0), (w * 0.5, d * 0.5), (0, d * 0.5)))        # plafond
    wn = walls.node()
    textures.apply(wn, textures.plaster(1))
    wn.reparentTo(root)

    deco = MeshBuilder("deco")
    base = tuple(c * 0.6 for c in col)
    for (x0, y0, x1, y1) in ((0, 0, dx0, 0.06), (dx1, 0, w, 0.06), (w - 0.06, 0, w, d), (0, d - 0.06, w, d), (0, 0, 0.06, d)):
        deco.box(x0, y0, 0, x1, y1, 0.12, base)                          # plinthes
    deco.box(dx0 - 0.1, 0, 0, dx0, 0.1, 2.4, (0.85, 0.84, 0.8))          # chambranle
    deco.box(dx1, 0, 0, dx1 + 0.1, 0.1, 2.4, (0.85, 0.84, 0.8))
    deco.box(dx0 - 0.1, 0, 2.3, dx1 + 0.1, 0.1, 2.4, (0.85, 0.84, 0.8))
    deco.flat(dx0, -0.6, dx1, 0.0, 0.005, (0.4, 0.3, 0.25))             # paillasson
    # fenêtres peintes sur les murs latéraux (lumière du jour)
    for y in [d * t for t in (0.3, 0.7)]:
        deco.quad((0.02, y + 0.6, 1.0), (0.02, y - 0.6, 1.0), (0.02, y - 0.6, 2.3), (0.02, y + 0.6, 2.3), (1, 0, 0), (0.7, 0.82, 0.95))
        deco.quad((w - 0.02, y - 0.6, 1.0), (w - 0.02, y + 0.6, 1.0), (w - 0.02, y + 0.6, 2.3), (w - 0.02, y - 0.6, 2.3), (-1, 0, 0), (0.7, 0.82, 0.95))
    # plafonniers
    for x in [w * t for t in (0.3, 0.7)]:
        for y in [d * t for t in (0.35, 0.75)]:
            deco.box(x - 0.35, y - 0.35, WALL_H - 0.05, x + 0.35, y + 0.35, WALL_H, (1, 0.97, 0.9))
    for f in it.furniture:
        _furniture(deco, f)
    dn = deco.node()
    dn.reparentTo(root)

    lamp = PointLight("interior_light")
    lamp.setColor(Vec4(0.9, 0.85, 0.75, 1))
    lamp.setAttenuation((0.6, 0.02, 0.004))
    ln = root.attachNewNode(lamp)
    ln.setPos(w / 2, d / 2, WALL_H - 0.4)
    root.setLight(ln)
    if title:
        tn = TextNode("interior_title")
        tn.setText(title)
        tn.setAlign(TextNode.ACenter)
        tn.setTextColor(0.2, 0.2, 0.25, 1)
        t = root.attachNewNode(tn)
        t.setScale(0.45)
        t.setPos(w / 2, d - 0.08, 2.4)
        t.setH(180)
        t.setLightOff()
        t.setShaderOff()
    root.flattenMedium()
    return root


def _furniture(mb: MeshBuilder, f) -> None:
    x0, y0, x1, y1 = f.rect
    h = f.height
    c = f.color
    dark = tuple(v * 0.6 for v in c)
    k = f.kind
    if k in ("table", "desk"):
        mb.box(x0, y0, h - 0.05, x1, y1, h, c)
        for lx, ly in ((x0 + 0.06, y0 + 0.06), (x1 - 0.06, y0 + 0.06), (x0 + 0.06, y1 - 0.06), (x1 - 0.06, y1 - 0.06)):
            mb.box(lx - 0.03, ly - 0.03, 0, lx + 0.03, ly + 0.03, h - 0.05, dark)
    elif k in ("chair", "stool"):
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        mb.box(x0, y0, h - 0.05, x1, y1, h, c)
        if k == "stool":
            mb.cylinder((cx, cy, 0), (cx, cy, h - 0.05), 0.04, 0.04, (0.6, 0.6, 0.62), 6)
            mb.cylinder((cx, cy, 0), (cx, cy, 0.02), 0.18, 0.18, (0.4, 0.4, 0.42), 10)
        else:
            for lx, ly in ((x0 + 0.03, y0 + 0.03), (x1 - 0.03, y0 + 0.03), (x0 + 0.03, y1 - 0.03), (x1 - 0.03, y1 - 0.03)):
                mb.box(lx - 0.02, ly - 0.02, 0, lx + 0.02, ly + 0.02, h - 0.05, c)
    elif k == "counter":
        mb.box(x0, y0, 0, x1, y1, h - 0.05, c)
        mb.box(x0 - 0.05, y0 - 0.08, h - 0.05, x1 + 0.05, y1 + 0.02, h, (0.85, 0.83, 0.8))
        mb.box(x0 + 0.1, y0 - 0.02, 0, x1 - 0.1, y0 + 0.02, 0.15, (0.15, 0.15, 0.15))
    elif k == "shelf":
        mb.box(x0, y0, 0, x1, y1, h, dark)
        n = int(h / 0.45)
        import random
        r = random.Random(int(x0 * 13 + y0 * 7))
        for s in range(1, n + 1):
            z = s * h / (n + 1)
            mb.box(x0 - 0.02, y0 - 0.02, z, x1 + 0.02, y1 + 0.02, z + 0.03, c)
            x = x0 + 0.05
            while x < x1 - 0.2:          # produits
                pw = r.uniform(0.12, 0.3)
                ph = r.uniform(0.15, 0.35)
                pc = r.choice([(0.85, 0.2, 0.2), (0.2, 0.45, 0.8), (0.95, 0.8, 0.2), (0.3, 0.7, 0.35), (0.9, 0.9, 0.88), (0.6, 0.35, 0.2)])
                if (y1 - y0) < (x1 - x0):
                    mb.box(x, y0 - 0.03, z + 0.03, x + pw, y1 + 0.03, z + 0.03 + ph, pc)
                x += pw + 0.04
    elif k == "bed":
        mb.box(x0, y0, 0, x1, y1, h - 0.15, (0.4, 0.28, 0.18))
        mb.box(x0 + 0.03, y0 + 0.03, h - 0.15, x1 - 0.03, y1 - 0.03, h, c)
        py = y1 - 0.45 if (y1 - y0) > (x1 - x0) else y0
        mb.box(x0 + 0.1, py, h, x1 - 0.1, py + 0.35, h + 0.12, (0.95, 0.95, 0.95))
        mb.box(x0, y1 - 0.05, 0, x1, y1, h + 0.5, (0.4, 0.28, 0.18))
    elif k == "sofa":
        mb.box(x0, y0, 0.1, x1, y1, 0.45, c)
        mb.box(x0, y1 - 0.25, 0.45, x1, y1, h, c)
        mb.box(x0, y0, 0.45, x0 + 0.2, y1, 0.65, c)
        mb.box(x1 - 0.2, y0, 0.45, x1, y1, 0.65, c)
    elif k in ("tv", "monitor"):
        mb.box(x0, y0, h - 0.6 if k == "tv" else h - 0.35, x1, y1, h, c)
        sc = (0.2, 0.35, 0.5)
        mb.quad((x0 + 0.04, y0 - 0.005, h - (0.56 if k == "tv" else 0.31)), (x1 - 0.04, y0 - 0.005, h - (0.56 if k == "tv" else 0.31)),
                (x1 - 0.04, y0 - 0.005, h - 0.04), (x0 + 0.04, y0 - 0.005, h - 0.04), (0, -1, 0), sc)
        if k == "tv":
            mb.box(x0, y0, 0, x1, y1 + 0.2, h - 0.65, (0.3, 0.22, 0.15))
    elif k == "plant":
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        r = (x1 - x0) / 2
        mb.cylinder((cx, cy, 0), (cx, cy, 0.45), r * 0.6, r * 0.75, (0.6, 0.35, 0.25), 10)
        mb.ellipsoid(cx, cy, h * 0.7, r, r, h * 0.35, c, 10, 6)
    elif k == "rug":
        mb.flat(x0, y0, x1, y1, 0.008, c)
        mb.flat(x0 + 0.2, y0 + 0.2, x1 - 0.2, y1 - 0.2, 0.01, tuple(v * 1.25 for v in c))
    elif k == "cell":
        mb.box(x0, y0, 0, x1, y0 + 0.05, 0.05, c)
        for i in range(int((x1 - x0) / 0.15)):
            x = x0 + i * 0.15
            mb.box(x, y0, 0, x + 0.03, y0 + 0.03, h, (0.4, 0.42, 0.45))
        mb.box(x0, y0, h - 0.05, x1, y0 + 0.05, h, (0.4, 0.42, 0.45))
        mb.box(x0 + 0.4, y1 - 0.9, 0, x0 + 2.2, y1 - 0.1, 0.45, (0.55, 0.55, 0.55))
    elif k == "lift":
        cx = (x0 + x1) / 2
        mb.box(x0, y0, 0, x0 + 0.3, y1, h, c)
        mb.box(x1 - 0.3, y0, 0, x1, y1, h, c)
        mb.box(x0, y0 + 0.5, h - 0.1, x1, y1 - 0.5, h, (0.3, 0.3, 0.32))
        _car_shell(mb, cx, (y0 + y1) / 2, h)
    elif k == "boxes":
        import random
        r = random.Random(int(x0 * 31))
        x = x0
        while x < x1 - 0.5:
            hh = r.uniform(0.4, h)
            mb.box(x, y0, 0, x + 0.6, y0 + 0.6, hh, tuple(v * r.uniform(0.85, 1.1) for v in c))
            if y1 - y0 > 1.2:
                mb.box(x, y0 + 0.7, 0, x + 0.6, y0 + 1.3, hh * 0.7, c)
            x += 0.7
    elif k == "fridge":
        mb.box(x0, y0, 0, x1, y1, h, c)
        if (y1 - y0) > 2:          # vitrine réfrigérée : portes vitrées
            mb.quad((x1 + 0.005, y0 + 0.1, 0.2), (x1 + 0.005, y1 - 0.1, 0.2), (x1 + 0.005, y1 - 0.1, h - 0.2),
                    (x1 + 0.005, y0 + 0.1, h - 0.2), (1, 0, 0), (0.55, 0.75, 0.85))
        else:
            mb.box(x0 + 0.05, y1, 0.9, x0 + 0.08, y1 + 0.04, 1.4, (0.6, 0.6, 0.6))
    elif k == "kitchen":
        mb.box(x0, y0, 0, x1, y1, h - 0.04, (0.9, 0.9, 0.88))
        mb.box(x0, y0, h - 0.04, x1, y1, h, (0.3, 0.3, 0.32))
        mb.box(x0, y0, 1.5, x1, y0 + 0.35, 2.2, (0.9, 0.9, 0.88))
    elif k == "wardrobe":
        mb.box(x0, y0, 0, x1, y1, h, c)
        mb.box(x0 - 0.01, (y0 + y1) / 2 - 0.01, 0.1, x0, (y0 + y1) / 2 + 0.01, h - 0.1, dark)
    elif k == "coffee_machine":
        mb.box(x0 + 0.1, y0 + 0.1, 1.1, x1 - 0.1, y1 - 0.1, h, c)
        mb.box(x0 + 0.3, y0 + 0.05, 1.15, x0 + 0.45, y0 + 0.15, 1.25, (0.95, 0.95, 0.95))
    elif k == "pool":
        mb.box(x0 - 0.1, y0 - 0.1, 0, x1 + 0.1, y1 + 0.1, h, (0.35, 0.2, 0.12))
        mb.flat(x0, y0, x1, y1, h + 0.005, c)
    elif k == "bench":
        mb.box(x0, y0, h - 0.06, x1, y1, h, c)
        mb.box(x0 + 0.05, y0 + 0.05, 0, x0 + 0.12, y1 - 0.05, h - 0.06, dark)
        mb.box(x1 - 0.12, y0 + 0.05, 0, x1 - 0.05, y1 - 0.05, h - 0.06, dark)
    else:
        mb.box(x0, y0, 0, x1, y1, h, c)


def _car_shell(mb, cx, cy, z):
    """Voiture en réparation sur le pont élévateur (vue de profil simplifiée)."""
    body = (0.3, 0.45, 0.6)
    mb.box(cx - 0.85, cy - 2.0, z, cx + 0.85, cy + 2.0, z + 0.7, body)
    mb.box(cx - 0.75, cy - 1.0, z + 0.7, cx + 0.75, cy + 0.9, z + 1.2, (0.25, 0.3, 0.36))
    for wx in (-0.85, 0.85):
        for wy in (-1.3, 1.3):
            mb.cylinder((cx + wx - 0.12, cy + wy, z + 0.05), (cx + wx + 0.12, cy + wy, z + 0.05), 0.33, 0.33, (0.1, 0.1, 0.1), 12)
