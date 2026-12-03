"""Lecture d'un personnage FBX binaire (7.x) : maillage, UV, peau (clusters), squelette, textures intégrées.

Pas de dépendance externe : le format FBX binaire est un arbre de nœuds dont les propriétés sont
des scalaires, des chaînes ou des tableaux (éventuellement compressés zlib). On n'interprète que ce
dont un personnage skinné a besoin. Les positions de liaison (« bind pose ») viennent des clusters
(TransformLink = matrice globale de l'os au moment de la liaison, Transform = celle du maillage),
ce qui évite de recalculer la chaîne de transformations FBX (pré-rotations, pivots…).
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass, field

import numpy as np

_SCALARS = {"Y": "<h", "C": "<?", "I": "<i", "F": "<f", "D": "<d", "L": "<q"}
_ARRAYS = {"f": "<f4", "d": "<f8", "l": "<i8", "i": "<i4", "b": "<u1"}


@dataclass
class Node:
    name: str
    props: list
    children: list = field(default_factory=list)

    def get(self, name: str) -> "Node | None":
        for c in self.children:
            if c.name == name:
                return c
        return None

    def all(self, name: str) -> list:
        return [c for c in self.children if c.name == name]


def parse(data: bytes) -> list[Node]:
    if not data.startswith(b"Kaydara FBX Binary"):
        raise ValueError("ce fichier n'est pas un FBX binaire (exportez en FBX binaire 7.x)")
    version = struct.unpack("<I", data[23:27])[0]
    big = version >= 7500
    head = "<QQQ" if big else "<III"
    hsize = struct.calcsize(head)

    def node(o):
        end, nprops, _ = struct.unpack(head, data[o:o + hsize])
        o += hsize
        nl = data[o]
        o += 1
        if end == 0:
            return None, o
        name = data[o:o + nl].decode("ascii", "replace")
        o += nl
        props = []
        for _ in range(nprops):
            t = chr(data[o])
            o += 1
            if t in _SCALARS:
                fmt = _SCALARS[t]
                sz = struct.calcsize(fmt)
                props.append(struct.unpack(fmt, data[o:o + sz])[0])
                o += sz
            elif t in "SR":
                ln = struct.unpack("<I", data[o:o + 4])[0]
                o += 4
                raw = data[o:o + ln]
                o += ln
                props.append(raw.decode("utf-8", "replace") if t == "S" else raw)
            elif t in _ARRAYS:
                n, enc, cl = struct.unpack("<III", data[o:o + 12])
                o += 12
                raw = data[o:o + cl]
                o += cl
                if enc == 1:
                    raw = zlib.decompress(raw)
                arr = np.frombuffer(raw, _ARRAYS[t])
                if len(arr) != n:
                    raise ValueError(f"tableau FBX tronqué dans {name}")
                props.append(arr)
            else:
                raise ValueError(f"type de propriété FBX inconnu : {t!r}")
        children = []
        while o < end:
            c, o = node(o)
            if c is None:
                break
            children.append(c)
        return Node(name, props, children), end

    out, o = [], 27
    while o < len(data) - hsize - 1:
        n, o2 = node(o)
        if n is None:
            break
        out.append(n)
        o = o2
    return out


def _obj_name(n: Node) -> str:
    return str(n.props[1]).split("\x00")[0]


def _props70(n: Node) -> dict:
    out = {}
    p = n.get("Properties70")
    if p:
        for q in p.all("P"):
            out[q.props[0]] = q.props[4:]
    return out


def _euler_xyz(deg) -> np.ndarray:
    x, y, z = np.radians(np.asarray(deg, dtype=float))
    cx, sx, cy, sy, cz, sz = np.cos(x), np.sin(x), np.cos(y), np.sin(y), np.cos(z), np.sin(z)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx                     # ordre FBX par défaut « XYZ » : X d'abord


def _local(n: Node) -> np.ndarray:
    p = _props70(n)
    if int(p.get("RotationOrder", (0,))[0]) != 0:
        raise ValueError(f"ordre de rotation FBX non pris en charge pour {_obj_name(n)}")
    M = np.eye(4)
    R = _euler_xyz(p.get("PreRotation", (0, 0, 0))) @ _euler_xyz(p.get("Lcl Rotation", (0, 0, 0)))
    M[:3, :3] = R @ np.diag(p.get("Lcl Scaling", (1, 1, 1)))
    M[:3, 3] = p.get("Lcl Translation", (0, 0, 0))
    return M


def _global(oid, objs, conns) -> np.ndarray:
    M = _local(objs[oid])
    for kind, src, dst, _ in conns:
        if src == oid and kind == "OO" and dst in objs and objs[dst].name == "Model":
            return _global(dst, objs, conns) @ M
    return M


@dataclass
class Character:
    vertices: np.ndarray            # (n, 3) repère FBX, position de liaison
    polygons: list                  # listes d'indices de sommets
    uv: np.ndarray                  # (m, 2)
    uv_index: list                  # pour chaque polygone : indices d'UV de ses coins
    bones: list                     # noms, parents d'abord
    parent: dict                    # os -> parent (None pour la racine du squelette)
    bind: dict                      # os -> matrice globale 4x4 au moment de la liaison (repère FBX)
    weights: np.ndarray             # (n, nb_os)
    textures: dict                  # rôle (diffuse, normal, roughness, metallic…) -> (nom, octets)
    unit_scale: float               # centimètres par unité FBX (UnitScaleFactor)
    up_axis: int
    front_axis: int
    front_sign: int
    creator: str = ""


def load(path: str) -> Character:
    with open(path, "rb") as f:
        top = parse(f.read())
    T = {n.name: n for n in top}
    gs = _props70(T["GlobalSettings"]) if "GlobalSettings" in T else {}
    objs = {n.props[0]: n for n in T["Objects"].children}
    conns = [(c.props[0], c.props[1], c.props[2], c.props[3] if len(c.props) > 3 else None)
             for c in T["Connections"].children]
    children_of: dict = {}
    for kind, src, dst, prop in conns:
        children_of.setdefault(dst, []).append((src, kind, prop))

    def kids(oid, cls=None, sub=None):
        out = []
        for src, _, _ in children_of.get(oid, []):
            n = objs.get(src)
            if n is not None and (cls is None or n.name == cls) and (sub is None or (len(n.props) > 2 and n.props[2] == sub)):
                out.append((src, n))
        return out

    geoms = [(i, n) for i, n in objs.items() if n.name == "Geometry" and n.props[2] == "Mesh"]
    if len(geoms) != 1:
        raise ValueError(f"le FBX doit contenir un seul maillage (trouvé : {len(geoms)})")
    gid, geo = geoms[0]
    V = geo.get("Vertices").props[0].reshape(-1, 3).astype(np.float64)
    pvi = geo.get("PolygonVertexIndex").props[0].astype(np.int64)
    polys, cur = [], []
    for k in pvi:
        if k < 0:
            cur.append(int(~k))
            polys.append(cur)
            cur = []
        else:
            cur.append(int(k))
    uvl = geo.get("LayerElementUV")
    if uvl is None:
        raise ValueError("le maillage n'a pas de coordonnées de texture (UV)")
    uv = uvl.get("UV").props[0].reshape(-1, 2).astype(np.float64)
    mapping = uvl.get("MappingInformationType").props[0]
    ref = uvl.get("ReferenceInformationType").props[0]
    if mapping == "ByPolygonVertex":
        idx = uvl.get("UVIndex").props[0].astype(np.int64) if ref == "IndexToDirect" else np.arange(len(pvi))
    elif mapping in ("ByVertice", "ByVertex"):
        flat = np.array([k if k >= 0 else ~k for k in pvi])
        idx = uvl.get("UVIndex").props[0][flat] if ref == "IndexToDirect" else flat
    else:
        raise ValueError(f"organisation des UV non prise en charge : {mapping}")
    uv_index, o = [], 0
    for p in polys:
        uv_index.append([int(i) for i in idx[o:o + len(p)]])
        o += len(p)

    # Squelette : modèles « LimbNode » et leur parenté.
    limbs = {i: n for i, n in objs.items() if n.name == "Model" and len(n.props) > 2 and n.props[2] == "LimbNode"}
    parent_id = {}
    for kind, src, dst, _ in conns:
        # Le parent est le modèle auquel l'os est relié ; certains exporteurs (Meshy) relient aussi
        # chaque os à son cluster de peau par une connexion « OO » qui n'est pas une parenté.
        if src in limbs and kind == "OO" and dst in objs and objs[dst].name == "Model":
            parent_id.setdefault(src, dst)
    name = {i: _obj_name(n) for i, n in limbs.items()}
    # Peau : un deformer Skin relié au maillage, ses clusters reliés chacun à un os.
    skins = [n for _, n in kids(gid, "Deformer", "Skin")]
    if not skins:
        raise ValueError("le maillage n'est pas lié à un squelette (aucune peau « Skin » dans le FBX)")
    skin_id = [i for i, n in objs.items() if n is skins[0]][0]
    bind, cluster_w = {}, {}
    mesh_bind = None
    for cid, cl in kids(skin_id, "Deformer", "Cluster"):
        bones = [s for s, _, _ in children_of.get(cid, []) if s in limbs]
        if not bones:
            continue
        b = name[bones[0]]
        bind[b] = cl.get("TransformLink").props[0].reshape(4, 4).T.copy()     # FBX : matrices par colonnes
        ix, w = cl.get("Indexes"), cl.get("Weights")
        if ix is not None and w is not None:
            cluster_w[b] = (ix.props[0].astype(np.int64), w.props[0].astype(np.float64))
    # Os sans cluster (extrémités) : matrice de la bind pose si présente, sinon parent + translation locale.
    for pose in (n for n in objs.values() if n.name == "Pose"):
        for pn in pose.all("PoseNode"):
            nid = pn.get("Node").props[0]
            if nid in limbs and name[nid] not in bind:
                bind[name[nid]] = pn.get("Matrix").props[0].reshape(4, 4).T.copy()
    order: list = []

    def visit(i):
        if name[i] in order:
            return
        p = parent_id.get(i)
        if p in limbs:
            visit(p)
        order.append(name[i])
    for i in sorted(limbs, key=lambda k: name[k]):
        visit(i)
    parent = {name[i]: (name[parent_id[i]] if parent_id.get(i) in limbs else None) for i in limbs}
    for b in order:
        if b not in bind:
            p = parent[b]
            if p is None or p not in bind:
                raise ValueError(f"position de liaison inconnue pour l'os {b}")
            t = _props70(limbs[[i for i in limbs if name[i] == b][0]]).get("Lcl Translation", (0, 0, 0))
            M = bind[p].copy()
            M[:3, 3] = bind[p][:3, :3] @ np.array(t, dtype=float) + bind[p][:3, 3]
            bind[b] = M
    # Sommets dans le repère de liaison : on applique la transformation globale du modèle « Mesh ».
    # (On n'utilise pas Cluster.Transform : selon l'exporteur, c'est la matrice du maillage ou
    # l'inverse de celle de l'os ; les transformations locales du modèle sont sans ambiguïté.)
    mesh_bind = np.eye(4)
    for kind, src, dst, _ in conns:
        if src == gid and dst in objs and objs[dst].name == "Model":
            mesh_bind = _global(dst, objs, conns)
            break
    V = (mesh_bind[:3, :3] @ V.T).T + mesh_bind[:3, 3]
    W = np.zeros((len(V), len(order)))
    col = {b: k for k, b in enumerate(order)}
    for b, (ix, w) in cluster_w.items():
        W[ix, col[b]] += w
    # Textures intégrées (nœuds « Video » avec contenu), rangées par rôle d'après la matière.
    videos = {}
    for vid, v in objs.items():
        if v.name == "Video":
            content = v.get("Content")
            raw = content.props[0] if content is not None and content.props else b""
            fn = (v.get("RelativeFilename") or v.get("Filename"))
            videos[vid] = (str(fn.props[0]).replace("\\", "/").split("/")[-1] if fn else _obj_name(v), raw)
    textures = {}
    for tid, t in objs.items():
        if t.name != "Texture":
            continue
        vid = [s for s, _, _ in children_of.get(tid, []) if s in videos]
        role = None
        for kind, src, dst, prop in conns:
            if src == tid and prop:
                role = {"DiffuseColor": "diffuse", "NormalMap": "normal", "Bump": "normal", "SpecularFactor": "roughness",
                        "ShininessExponent": "roughness", "ReflectionFactor": "metallic"}.get(prop, prop)
        fname = videos[vid[0]][0] if vid else _obj_name(t)
        low = fname.lower()
        if role is None or role not in ("diffuse", "normal", "roughness", "metallic"):
            role = ("normal" if "normal" in low else "roughness" if "rough" in low else "metallic" if "metal" in low else "diffuse")
        if vid and videos[vid[0]][1]:
            textures[role] = videos[vid[0]]
    creator = str(T["Creator"].props[0]) if "Creator" in T and T["Creator"].props else ""
    return Character(V, polys, uv, uv_index, order, parent, bind, W, textures,
                     float(gs.get("UnitScaleFactor", (1.0,))[0]), int(gs.get("UpAxis", (1,))[0]),
                     int(gs.get("FrontAxis", (2,))[0]), int(gs.get("FrontAxisSign", (1,))[0]), creator)
