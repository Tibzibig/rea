"""Lecture des ressources MakeHuman (CC0) : maillage de base, morphologies, accessoires, squelette.

Toutes les coordonnées sont converties dans le repère du jeu (Panda3D) :
Z vers le haut, mètres, le personnage regarde vers -Y (comme les autres modèles du jeu).
MakeHuman : Y vers le haut, décimètres, le personnage regarde vers +Z.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

import numpy as np

# Passage MakeHuman -> jeu : (x, y, z) -> (x, -z, y) * 0,1
AXES = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, -1.0], [0.0, 1.0, 0.0]])
SCALE = 0.1


def to_game(v: np.ndarray) -> np.ndarray:
    return (v @ AXES.T) * SCALE


# ---------------------------------------------------------------------- OBJ
@dataclass
class Obj:
    v: np.ndarray                     # (n, 3) repère MakeHuman
    vt: np.ndarray                    # (m, 2)
    faces: list                       # [[(vi, ti), ...], ...]
    groups: list                      # nom de groupe de chaque face


def load_obj(path: str) -> Obj:
    vs, vts, faces, groups = [], [], [], []
    group = ""
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("v "):
                vs.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("vt "):
                vts.append([float(x) for x in line.split()[1:3]])
            elif line.startswith("f "):
                corners = []
                for tok in line.split()[1:]:
                    parts = tok.split("/")
                    vi = int(parts[0]) - 1
                    ti = int(parts[1]) - 1 if len(parts) > 1 and parts[1] else -1
                    corners.append((vi, ti))
                faces.append(corners)
                groups.append(group)
            elif line.startswith("g "):
                group = line.split(None, 1)[1].strip()
    vt = np.array(vts, dtype=np.float64) if vts else np.zeros((1, 2))
    return Obj(np.array(vs, dtype=np.float64), vt, faces, groups)


# ---------------------------------------------------------------------- morphologies
_TARGET_CACHE: dict[str, tuple[np.ndarray, np.ndarray]] = {}


def load_target(path: str) -> tuple[np.ndarray, np.ndarray]:
    t = _TARGET_CACHE.get(path)
    if t is None:
        rows = []
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line[:1].isdigit():
                    p = line.split()
                    rows.append((int(p[0]), float(p[1]), float(p[2]), float(p[3])))
        arr = np.array(rows) if rows else np.zeros((0, 4))
        t = (arr[:, 0].astype(np.int64), arr[:, 1:4])
        _TARGET_CACHE[path] = t
    return t


def _interp(value: float, names: list[str], points: list[float]) -> dict[str, float]:
    """Poids de chaque point d'ancrage pour une valeur continue (interpolation linéaire)."""
    if value <= points[0]:
        return {names[0]: 1.0}
    for i in range(len(points) - 1):
        a, b = points[i], points[i + 1]
        if value <= b:
            t = (value - a) / (b - a)
            out = {}
            if 1 - t > 1e-6:
                out[names[i]] = 1 - t
            if t > 1e-6:
                out[names[i + 1]] = t
            return out
    return {names[-1]: 1.0}


@dataclass
class Morph:
    """Paramètres de morphologie (mêmes conventions que MakeHuman, valeurs 0..1)."""
    gender: float = 0.0          # 0 femme, 1 homme
    age: float = 0.5             # 0 bébé (1 an), 0,1875 enfant (11 ans), 0,5 adulte (25 ans), 1 âgé (90 ans)
    muscle: float = 0.5
    weight: float = 0.5
    height: float = 0.5
    african: float = 0.0
    asian: float = 0.0
    caucasian: float = 1.0
    details: dict = field(default_factory=dict)     # cible -> poids (visage, corps), pour l'individualité


def age_value(years: float) -> float:
    if years < 11:
        return max(0.0, (years - 1) / 10 * 0.1875)
    if years < 25:
        return 0.1875 + (years - 11) / 14 * (0.5 - 0.1875)
    return min(1.0, 0.5 + (years - 25) / 65 * 0.5)


def macro_targets(tdir: str, m: Morph) -> list[tuple[str, float]]:
    md = os.path.join(tdir, "macrodetails")
    genders = _interp(m.gender, ["female", "male"], [0.0, 1.0])
    ages = _interp(m.age, ["baby", "child", "young", "old"], [0.0, 0.1875, 0.5, 1.0])
    muscles = _interp(m.muscle, ["minmuscle", "averagemuscle", "maxmuscle"], [0.0, 0.5, 1.0])
    weights = _interp(m.weight, ["minweight", "averageweight", "maxweight"], [0.0, 0.5, 1.0])
    out = []
    for g, wg in genders.items():
        for a, wa in ages.items():
            for mu, wm in muscles.items():
                for we, ww in weights.items():
                    out.append((os.path.join(md, f"universal-{g}-{a}-{mu}-{we}.target"), wg * wa * wm * ww))
                    if abs(m.height - 0.5) > 1e-3:
                        hname = "maxheight" if m.height > 0.5 else "minheight"
                        out.append((os.path.join(md, "height", f"{g}-{a}-{mu}-{we}-{hname}.target"),
                                    wg * wa * wm * ww * abs(m.height - 0.5) * 2))
            tot = m.african + m.asian + m.caucasian or 1.0
            for race in ("african", "asian", "caucasian"):
                wr = getattr(m, race) / tot
                if wr > 1e-4:
                    out.append((os.path.join(md, f"{race}-{g}-{a}.target"), wg * wa * wr))
    for rel, w in m.details.items():
        out.append((os.path.join(tdir, rel), w))
    return [(p, w) for p, w in out if w > 1e-5]


def morph_base(base: np.ndarray, tdir: str, m: Morph) -> np.ndarray:
    v = base.copy()
    for path, w in macro_targets(tdir, m):
        if not os.path.exists(path):
            raise FileNotFoundError(path)
        idx, d = load_target(path)
        np.add.at(v, idx, d * w)
    return v


# ---------------------------------------------------------------------- accessoires (vêtements, cheveux…)
@dataclass
class Proxy:
    name: str
    folder: str
    obj: Obj
    refs: np.ndarray            # (n, 3) indices de sommets du maillage de base
    weights: np.ndarray         # (n, 3)
    offsets: np.ndarray         # (n, 3)
    scale_refs: dict            # axe -> (v1, v2, dénominateur)
    delete_verts: set
    material: dict
    z_depth: int


def _parse_mhmat(path: str) -> dict:
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            k, _, val = line.partition(" ")
            out[k] = val.strip()
    out["_dir"] = os.path.dirname(path)
    return out


def load_mhclo(path: str) -> Proxy:
    folder = os.path.dirname(path)
    refs, weights, offsets, deletes = [], [], [], set()
    scales, info = {}, {}
    mode = None
    with open(path, encoding="utf-8", errors="replace") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            p = line.split()
            if p[0] == "verts":
                mode = "verts"
                continue
            if p[0] == "delete_verts":
                mode = "delete"
                continue
            if mode == "verts" and re.match(r"^-?\d", p[0]):
                if len(p) == 1:
                    refs.append((int(p[0]),) * 3)
                    weights.append((1.0, 0.0, 0.0))
                    offsets.append((0.0, 0.0, 0.0))
                else:
                    refs.append((int(p[0]), int(p[1]), int(p[2])))
                    weights.append((float(p[3]), float(p[4]), float(p[5])))
                    offsets.append((float(p[6]), float(p[7]), float(p[8])) if len(p) >= 9 else (0.0, 0.0, 0.0))
                continue
            if mode == "delete" and re.match(r"^\d", p[0]):
                i = 0
                while i < len(p):
                    if i + 2 < len(p) and p[i + 1] == "-":
                        deletes.update(range(int(p[i]), int(p[i + 2]) + 1))
                        i += 3
                    else:
                        deletes.add(int(p[i]))
                        i += 1
                continue
            # (les lignes de mots-clés peuvent apparaître après « verts » : le mode en cours est conservé)
            if p[0] in ("x_scale", "y_scale", "z_scale"):
                scales[p[0][0]] = (int(p[1]), int(p[2]), float(p[3]))
            else:
                info[p[0]] = " ".join(p[1:])
    obj = load_obj(os.path.join(folder, info.get("obj_file", "")))
    mat = _parse_mhmat(os.path.join(folder, info["material"])) if "material" in info else {}
    return Proxy(info.get("name", os.path.basename(folder)), folder, obj, np.array(refs, dtype=np.int64),
                 np.array(weights), np.array(offsets), scales, deletes, mat, int(info.get("z_depth", "50")))


def fit_proxy(px: Proxy, base: np.ndarray) -> np.ndarray:
    """Positions des sommets de l'accessoire sur le corps déformé (repère MakeHuman)."""
    s = np.ones(3)
    for i, ax in enumerate("xyz"):
        if ax in px.scale_refs:
            a, b, den = px.scale_refs[ax]
            s[i] = abs(base[a, i] - base[b, i]) / den
    r, w = px.refs, px.weights
    return (base[r[:, 0]] * w[:, 0, None] + base[r[:, 1]] * w[:, 1, None] + base[r[:, 2]] * w[:, 2, None]
            + px.offsets * s)


# ---------------------------------------------------------------------- squelette
@dataclass
class Skeleton:
    names: list                 # ordre parent avant enfant
    parent: dict
    head: dict                  # position (jeu)
    tail: dict
    frame: dict                 # matrice 3x3 (colonnes x, y, z ; y le long de l'os)
    weights: np.ndarray         # (n_base, n_os)


def load_skeleton(rig_dir: str, base_mh: np.ndarray) -> Skeleton:
    d = json.load(open(os.path.join(rig_dir, "default.mhskel")))
    joints = {k: to_game(base_mh[np.array(v)].mean(axis=0)) for k, v in d["joints"].items()}
    bones = d["bones"]
    order: list[str] = []
    seen = set()

    def visit(n):
        if n in seen:
            return
        p = bones[n]["parent"]
        if p:
            visit(p)
        seen.add(n)
        order.append(n)
    for n in sorted(bones):
        visit(n)
    head, tail, frame, parent = {}, {}, {}, {}
    for n in order:
        b = bones[n]
        parent[n] = b["parent"]
        h, t = joints[b["head"]], joints[b["tail"]]
        head[n], tail[n] = h, t
        y = t - h
        y = y / (np.linalg.norm(y) or 1.0)
        p1, p2, p3 = (joints[j] for j in d["planes"][b["rotation_plane"]])
        nrm = np.cross(p2 - p1, p3 - p2)
        x = nrm - np.dot(nrm, y) * y
        if np.linalg.norm(x) < 1e-8:
            x = np.cross(y, [0, 0, 1.0]) if abs(y[2]) < 0.9 else np.cross(y, [1.0, 0, 0])
        x = x / np.linalg.norm(x)
        z = np.cross(x, y)
        frame[n] = np.column_stack((x, y, z))
    w = json.load(open(os.path.join(rig_dir, "default_weights.mhw")))["weights"]
    W = np.zeros((len(base_mh), len(order)), dtype=np.float32)
    col = {n: i for i, n in enumerate(order)}
    for bone, lst in w.items():
        if bone in col:
            a = np.array(lst)
            W[a[:, 0].astype(np.int64), col[bone]] += a[:, 1]
    return Skeleton(order, parent, head, tail, frame, W)


# ---------------------------------------------------------------------- unités faciales
def load_face_units(poseunit_dir: str) -> dict[str, dict[str, np.ndarray]]:
    """Rotations locales (repère du jeu) de chaque unité faciale : nom -> os -> matrice 3x3."""
    names = json.load(open(os.path.join(poseunit_dir, "face-poseunits.json")))["framemapping"]
    joints, channels = [], []
    frames = []
    with open(os.path.join(poseunit_dir, "face-poseunits.bvh")) as f:
        motion = False
        for line in f:
            s = line.split()
            if not s:
                continue
            if motion:
                if s[0][0] in "-0123456789.":
                    frames.append([float(x) for x in s])
                continue
            if s[0] in ("ROOT", "JOINT"):
                joints.append(s[1])
            elif s[0] == "CHANNELS":
                channels.append(s[2:])
            elif s[0] == "MOTION":
                motion = True
    out: dict[str, dict[str, np.ndarray]] = {}
    for fi, name in enumerate(names):
        vals = frames[fi]
        k = 0
        rots = {}
        for j, ch in zip(joints, channels):
            R = np.eye(3)
            for c in ch:
                v = vals[k]
                k += 1
                if c.endswith("rotation") and abs(v) > 1e-6:
                    R = R @ axis_rot(_mh_axis(c[0]), v)       # ordre des canaux BVH : R = Rx · Ry · Rz
            if not np.allclose(R, np.eye(3), atol=1e-6):
                rots[j] = R
        out[name] = rots
    return out


def _mh_axis(c: str) -> np.ndarray:
    """Axe MakeHuman exprimé dans le repère du jeu."""
    return AXES @ np.eye(3)["XYZ".index(c)]


def axis_rot(axis, deg: float) -> np.ndarray:
    a = np.asarray(axis, dtype=np.float64)
    a = a / np.linalg.norm(a)
    t = np.radians(deg)
    c, s = np.cos(t), np.sin(t)
    x, y, z = a
    C = 1 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                     [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                     [z * x * C - y * s, z * y * C + x * s, c + z * z * C]])
