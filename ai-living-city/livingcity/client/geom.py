"""Construction de géométrie procédurale (aucun modèle externe : tout est original).

Chaque sommet porte position, normale, couleur, coordonnées de texture, tangente
et binormale : le nuanceur automatique de Panda3D peut ainsi appliquer des
« normal maps » (relief des briques, pavés, asphalte) et des ombres.
"""
from __future__ import annotations

import math

from panda3d.core import (Geom, GeomNode, GeomTriangles, GeomVertexArrayFormat, GeomVertexData, GeomVertexFormat,
                          GeomVertexWriter, InternalName, NodePath)


def _format() -> GeomVertexFormat:
    arr = GeomVertexArrayFormat()
    arr.addColumn(InternalName.getVertex(), 3, Geom.NTFloat32, Geom.CPoint)
    arr.addColumn(InternalName.getNormal(), 3, Geom.NTFloat32, Geom.CNormal)
    arr.addColumn(InternalName.getColor(), 4, Geom.NTFloat32, Geom.CColor)
    arr.addColumn(InternalName.getTexcoord(), 2, Geom.NTFloat32, Geom.CTexcoord)
    arr.addColumn(InternalName.getTangent(), 3, Geom.NTFloat32, Geom.CVector)
    arr.addColumn(InternalName.getBinormal(), 3, Geom.NTFloat32, Geom.CVector)
    fmt = GeomVertexFormat()
    fmt.addArray(arr)
    return GeomVertexFormat.registerFormat(fmt)


FORMAT = _format()


def _norm(v):
    L = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / L, v[1] / L, v[2] / L)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


class MeshBuilder:
    def __init__(self, name: str = "mesh"):
        self.name = name
        self.vdata = GeomVertexData(name, FORMAT, Geom.UHStatic)
        self.v = GeomVertexWriter(self.vdata, "vertex")
        self.n = GeomVertexWriter(self.vdata, "normal")
        self.c = GeomVertexWriter(self.vdata, "color")
        self.t = GeomVertexWriter(self.vdata, "texcoord")
        self.tg = GeomVertexWriter(self.vdata, "tangent")
        self.bn = GeomVertexWriter(self.vdata, "binormal")
        self.tris = GeomTriangles(Geom.UHStatic)
        self.count = 0

    def _vert(self, p, n, c, uv, tg=(1, 0, 0), bn=(0, 1, 0)):
        self.v.addData3(*p)
        self.n.addData3(*n)
        self.c.addData4(*c)
        self.t.addData2(*uv)
        self.tg.addData3(*tg)
        self.bn.addData3(*bn)
        self.count += 1
        return self.count - 1

    # ------------------------------------------------------------------ faces planes
    def quad(self, p0, p1, p2, p3, normal, color, uv=((0, 0), (1, 0), (1, 1), (0, 1))):
        """Quadrilatère p0→p1→p2→p3 dans le sens trigonométrique vu depuis la normale."""
        c = color if len(color) == 4 else (*color, 1.0)
        tg = _norm(_sub(p1, p0))
        bn = _norm(_sub(p3, p0))
        i = self.count
        for p, t in zip((p0, p1, p2, p3), uv):
            self._vert(p, normal, c, t, tg, bn)
        self.tris.addVertices(i, i + 1, i + 2)
        self.tris.addVertices(i, i + 2, i + 3)

    def tri(self, p0, p1, p2, color, normal=None):
        c = color if len(color) == 4 else (*color, 1.0)
        n = normal or _norm(_cross(_sub(p1, p0), _sub(p2, p0)))
        tg = _norm(_sub(p1, p0))
        i = self.count
        for p in (p0, p1, p2):
            self._vert(p, n, c, (p[0] * 0.5, p[2] * 0.5), tg, _cross(n, tg))
        self.tris.addVertices(i, i + 1, i + 2)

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
            uv = ((x0 / uv_repeat, y0 / uv_repeat), (x0 / uv_repeat + ru, y0 / uv_repeat),
                  (x0 / uv_repeat + ru, y0 / uv_repeat + rv), (x0 / uv_repeat, y0 / uv_repeat + rv))
        else:
            uv = ((0, 0), (1, 0), (1, 1), (0, 1))
        self.quad((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z), (0, 0, 1), color, uv)

    def wall(self, x0, y0, x1, y1, z0, z1, color, uv_scale=(1.0, 1.0), inward=False):
        """Mur vertical entre deux points (normale à droite du segment, ou à gauche si inward)."""
        L = math.hypot(x1 - x0, y1 - y0)
        nx, ny = (y1 - y0) / L, -(x1 - x0) / L
        if inward:
            x0, y0, x1, y1 = x1, y1, x0, y0
            nx, ny = -nx, -ny
        u, v = L * uv_scale[0], (z1 - z0) * uv_scale[1]
        self.quad((x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1), (nx, ny, 0), color, ((0, 0), (u, 0), (u, v), (0, v)))

    # ------------------------------------------------------------------ volumes lisses
    def ellipsoid(self, cx, cy, cz, rx, ry, rz, color, seg=12, rings=8, z_min=-1.0):
        """Ellipsoïde ; z_min (-1..1) coupe le bas (calotte, coiffure)."""
        c = color if len(color) == 4 else (*color, 1.0)
        base = self.count
        r0 = int(round((math.acos(max(-1.0, min(1.0, z_min))) / math.pi) * rings)) if z_min > -1 else rings
        for r in range(r0 + 1):
            th = math.pi * r / rings
            st, ct = math.sin(th), math.cos(th)
            for s in range(seg + 1):
                ph = 2 * math.pi * s / seg
                sx, sy = math.cos(ph) * st, math.sin(ph) * st
                p = (cx + rx * sx, cy + ry * sy, cz + rz * ct)
                n = _norm((sx / rx, sy / ry, ct / rz))
                self._vert(p, n, c, (s / seg, r / rings), _norm((-math.sin(ph), math.cos(ph), 0)), (0, 0, 1))
        for r in range(r0):
            for s in range(seg):
                a = base + r * (seg + 1) + s
                b = a + seg + 1
                self.tris.addVertices(a, b, a + 1)
                self.tris.addVertices(a + 1, b, b + 1)

    def cylinder(self, p0, p1, r0, r1, color, seg=10, caps=True, sy=1.0):
        """Tronc de cône de p0 (rayon r0) à p1 (rayon r1) ; sy aplatit la section (torse)."""
        c = color if len(color) == 4 else (*color, 1.0)
        axis = _sub(p1, p0)
        L = math.sqrt(sum(a * a for a in axis)) or 1e-6
        w = (axis[0] / L, axis[1] / L, axis[2] / L)
        ref = (1, 0, 0) if abs(w[0]) < 0.9 else (0, 1, 0)
        u = _norm(_cross(ref, w))
        v = _cross(w, u)
        if abs(w[2]) > 0.9:          # axe vertical : u = x, v = y (pour l'aplatissement sy)
            u, v = (1, 0, 0), (0, 1 if w[2] > 0 else -1, 0)
        slope = (r0 - r1) / L
        base = self.count
        for i, (p, r) in enumerate(((p0, r0), (p1, r1))):
            for s in range(seg + 1):
                a = 2 * math.pi * s / seg
                ca, sa = math.cos(a), math.sin(a) * sy
                d = (u[0] * ca + v[0] * sa, u[1] * ca + v[1] * sa, u[2] * ca + v[2] * sa)
                q = (p[0] + d[0] * r, p[1] + d[1] * r, p[2] + d[2] * r)
                n = _norm((d[0] + w[0] * slope, d[1] + w[1] * slope, d[2] + w[2] * slope))
                self._vert(q, n, c, (s / seg, i), w, _cross(n, w))
        for s in range(seg):
            a = base + s
            b = a + seg + 1
            self.tris.addVertices(a, a + 1, b)
            self.tris.addVertices(a + 1, b + 1, b)
        if caps:
            for p, r, sign in ((p0, r0, -1), (p1, r1, 1)):
                if r <= 0:
                    continue
                n = (w[0] * sign, w[1] * sign, w[2] * sign)
                center = self._vert(p, n, c, (0.5, 0.5))
                ring = []
                for s in range(seg):
                    a = 2 * math.pi * s / seg
                    ca, sa = math.cos(a), math.sin(a) * sy
                    q = (p[0] + (u[0] * ca + v[0] * sa) * r, p[1] + (u[1] * ca + v[1] * sa) * r, p[2] + (u[2] * ca + v[2] * sa) * r)
                    ring.append(self._vert(q, n, c, (0.5 + ca / 2, 0.5 + sa / 2)))
                for s in range(seg):
                    a, b = ring[s], ring[(s + 1) % seg]
                    if sign > 0:
                        self.tris.addVertices(center, a, b)
                    else:
                        self.tris.addVertices(center, b, a)

    def capsule(self, p0, p1, r0, r1, color, seg=10, sy=1.0):
        """Membre arrondi : tronc de cône + deux sphères aux extrémités."""
        self.cylinder(p0, p1, r0, r1, color, seg, caps=False, sy=sy)
        rings = max(4, seg // 2)
        self.ellipsoid(*p0, r0, r0 * sy, r0, color, seg, rings)
        self.ellipsoid(*p1, r1, r1 * sy, r1, color, seg, rings)

    def prism_x(self, profile, y0, y1, color, side_color=None):
        """Profil (x, z) étoilé autour de son centre, extrudé selon y de y0 à y1 (carrosseries)."""
        side_color = side_color or color
        n = len(profile)
        cx = sum(p[0] for p in profile) / n
        cz = sum(p[1] for p in profile) / n
        for y, ny in ((y0, -1), (y1, 1)):
            c = (*side_color, 1.0) if len(side_color) == 3 else side_color
            ctr = self._vert((cx, y, cz), (0, ny, 0), c, (cx * 0.25, cz * 0.25))
            ids = [self._vert((x, y, z), (0, ny, 0), c, (x * 0.25, z * 0.25)) for x, z in profile]
            for i in range(n):
                a, b = ids[i], ids[(i + 1) % n]
                if ny < 0:
                    self.tris.addVertices(ctr, a, b)
                else:
                    self.tris.addVertices(ctr, b, a)
        for i in range(n):          # bande extérieure
            (xa, za), (xb, zb) = profile[i], profile[(i + 1) % n]
            nx, nz = (zb - za), -(xb - xa)
            L = math.hypot(nx, nz) or 1
            nrm = (nx / L, 0, nz / L)
            self.quad((xa, y1, za), (xb, y1, zb), (xb, y0, zb), (xa, y0, za), nrm, color)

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
