"""Construction de géométrie procédurale (aucun modèle externe : tout est original)."""
from __future__ import annotations

from panda3d.core import (Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat,
                          GeomVertexWriter, NodePath)


class MeshBuilder:
    def __init__(self, name: str = "mesh"):
        self.name = name
        self.vdata = GeomVertexData(name, GeomVertexFormat.getV3n3c4t2(), Geom.UHStatic)
        self.v = GeomVertexWriter(self.vdata, "vertex")
        self.n = GeomVertexWriter(self.vdata, "normal")
        self.c = GeomVertexWriter(self.vdata, "color")
        self.t = GeomVertexWriter(self.vdata, "texcoord")
        self.tris = GeomTriangles(Geom.UHStatic)
        self.count = 0

    def quad(self, p0, p1, p2, p3, normal, color, uv=((0, 0), (1, 0), (1, 1), (0, 1))):
        """Quadrilatère p0→p1→p2→p3 dans le sens trigonométrique vu depuis la normale."""
        c = color if len(color) == 4 else (*color, 1.0)
        for p, t in zip((p0, p1, p2, p3), uv):
            self.v.addData3(*p)
            self.n.addData3(*normal)
            self.c.addData4(*c)
            self.t.addData2(*t)
        i = self.count
        self.tris.addVertices(i, i + 1, i + 2)
        self.tris.addVertices(i, i + 2, i + 3)
        self.count += 4

    def box(self, x0, y0, z0, x1, y1, z1, color, top=None, uv_scale=None, bottom=False):
        """Pavé aligné sur les axes. uv_scale=(su, sv) répète la texture sur les côtés."""
        top = top or color
        su, sv = uv_scale or (1.0, 1.0)
        wx, wy = (x1 - x0) * su, (y1 - y0) * su
        h = (z1 - z0) * sv
        self.quad((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), (0, -1, 0), color, ((0, 0), (wx, 0), (wx, h), (0, h)))
        self.quad((x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (0, 1, 0), color, ((0, 0), (wx, 0), (wx, h), (0, h)))
        self.quad((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1), (1, 0, 0), color, ((0, 0), (wy, 0), (wy, h), (0, h)))
        self.quad((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (-1, 0, 0), color, ((0, 0), (wy, 0), (wy, h), (0, h)))
        self.quad((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), (0, 0, 1), top, ((0, 0), (0.01, 0), (0.01, 0.01), (0, 0.01)))
        if bottom:
            self.quad((x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0), (0, 0, -1), color)

    def flat(self, x0, y0, x1, y1, z, color, uv_repeat=None):
        """Rectangle horizontal (sol, route, trottoir)."""
        if uv_repeat:
            ru, rv = (x1 - x0) / uv_repeat, (y1 - y0) / uv_repeat
            uv = ((0, 0), (ru, 0), (ru, rv), (0, rv))
        else:
            uv = ((0, 0), (1, 0), (1, 1), (0, 1))
        self.quad((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z), (0, 0, 1), color, uv)

    def node(self) -> NodePath:
        geom = Geom(self.vdata)
        geom.addPrimitive(self.tris)
        gn = GeomNode(self.name)
        gn.addGeom(geom)
        return NodePath(gn)


def box_node(name, sx, sy, sz, color, origin=(0.5, 0.5, 0.0)) -> NodePath:
    """Pavé de taille (sx, sy, sz) ; origin = point d'ancrage relatif (0..1) sur chaque axe."""
    mb = MeshBuilder(name)
    ox, oy, oz = origin
    mb.box(-sx * ox, -sy * oy, -sz * oz, sx * (1 - ox), sy * (1 - oy), sz * (1 - oz), color, bottom=True)
    return mb.node()
