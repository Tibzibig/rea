"""Assemblage d'un habitant MakeHuman et export au format Panda3D (EGG, puis BAM).

Le personnage est un modèle « skinné » : un squelette de 163 os et, pour chaque sommet,
jusqu'à 4 os qui l'influencent. Les animations sont des fichiers séparés (voir anims.py).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

import numpy as np

from . import mh

MAX_INFLUENCES = 4


@dataclass
class Part:
    name: str
    pos: np.ndarray                  # (n, 3) repère du jeu
    nrm: np.ndarray
    uv: np.ndarray
    polys: list                      # listes d'indices
    weights: np.ndarray              # (n, n_os)
    texture: str | None = None       # chemin de l'image
    alpha: bool = False
    two_sided: bool = False
    bin_order: int = 0
    color: tuple = (1.0, 1.0, 1.0, 1.0)
    normal_map: str | None = None    # carte de relief (espace tangent) ; nécessite tangentes et binormales


@dataclass
class Assembly:
    skeleton: mh.Skeleton
    parts: list = field(default_factory=list)
    ground: float = 0.0              # hauteur des pieds (on remet les pieds à z = 0)


def _normals(v: np.ndarray, faces: list) -> np.ndarray:
    n = np.zeros_like(v)
    for f in faces:
        idx = np.array(f)
        p = v[idx]
        # normale de Newell (polygone quelconque)
        nx = np.sum((p[:, 1] - np.roll(p[:, 1], -1)) * (p[:, 2] + np.roll(p[:, 2], -1)))
        ny = np.sum((p[:, 2] - np.roll(p[:, 2], -1)) * (p[:, 0] + np.roll(p[:, 0], -1)))
        nz = np.sum((p[:, 0] - np.roll(p[:, 0], -1)) * (p[:, 1] + np.roll(p[:, 1], -1)))
        n[idx] += (nx, ny, nz)
    L = np.linalg.norm(n, axis=1, keepdims=True)
    L[L == 0] = 1
    return n / L


def _limit(w: np.ndarray) -> np.ndarray:
    w = np.clip(w, 0, None)
    if w.shape[1] > MAX_INFLUENCES:
        keep = np.argsort(-w, axis=1)[:, :MAX_INFLUENCES]
        mask = np.zeros_like(w, dtype=bool)
        np.put_along_axis(mask, keep, True, axis=1)
        w = np.where(mask, w, 0)
    s = w.sum(axis=1, keepdims=True)
    s[s == 0] = 1
    return w / s


def build_part(name: str, obj: mh.Obj, verts_mh: np.ndarray, weights_v: np.ndarray, face_ok=None, **kw) -> Part:
    """Sépare les sommets par paire (position, UV) et calcule normales et poids."""
    faces = [f for i, f in enumerate(obj.faces) if face_ok is None or face_ok(i, f)]
    pos_game = mh.to_game(verts_mh)
    vnorm = _normals(pos_game, [[c[0] for c in f] for f in faces])
    key_index: dict = {}
    vi_list, ti_list, polys = [], [], []
    for f in faces:
        poly = []
        for vi, ti in f:
            k = (vi, ti)
            j = key_index.get(k)
            if j is None:
                j = len(vi_list)
                key_index[k] = j
                vi_list.append(vi)
                ti_list.append(ti)
            poly.append(j)
        polys.append(poly)
    vi_a = np.array(vi_list, dtype=np.int64)
    ti_a = np.array(ti_list, dtype=np.int64)
    uv = obj.vt[np.clip(ti_a, 0, None)] if len(obj.vt) > 1 else np.zeros((len(vi_a), 2))
    return Part(name, pos_game[vi_a], vnorm[vi_a], uv, polys, _limit(weights_v[vi_a]), **kw)


# ---------------------------------------------------------------------- matrices du squelette
def rest_globals(sk: mh.Skeleton) -> dict:
    G = {}
    for n in sk.names:
        M = np.eye(4)
        M[:3, :3] = sk.frame[n]
        M[:3, 3] = sk.head[n]
        G[n] = M
    return G


def rest_locals(sk: mh.Skeleton, G: dict) -> dict:
    L = {}
    for n in sk.names:
        p = sk.parent[n]
        L[n] = np.linalg.inv(G[p]) @ G[n] if p else G[n].copy()
    return L


def _fmt(x: float) -> str:
    s = f"{x:.5f}".rstrip("0").rstrip(".")
    return s if s not in ("-0", "") else "0"


def _mat_lines(M: np.ndarray) -> str:
    P = M.T              # Panda : vecteurs ligne, translation sur la dernière ligne
    return " ".join(_fmt(x) for x in P.flatten())


def write_egg(asm: Assembly, path: str, char_name: str = "human") -> None:
    sk = asm.skeleton
    G = rest_globals(sk)
    L = rest_locals(sk, G)
    out = ["<CoordinateSystem> { Z-up }", ""]
    texs = {}
    for p in asm.parts:
        for tex, extra in ((p.texture, ""), (p.normal_map, "<Scalar> envtype { normal } ")):
            if tex and tex not in texs:
                tname = f"tex{len(texs)}"
                texs[tex] = tname
                rel = os.path.relpath(tex, os.path.dirname(path)).replace(os.sep, "/")
                out.append(f'<Texture> {tname} {{ "{rel}" {extra}<Scalar> minfilter {{ linear_mipmap_linear }} '
                           f'<Scalar> magfilter {{ linear }} <Scalar> anisotropic-degree {{ 4 }} }}')
    out.append(f"<Group> {char_name} {{")
    out.append("  <Dart> { 1 }")
    # Maillages
    for p in asm.parts:
        out.append(f"  <Group> {p.name} {{")
        out.append(f"    <VertexPool> {p.name}_pool {{")
        for i in range(len(p.pos)):
            x, y, z = p.pos[i]
            nx, ny, nz = p.nrm[i]
            u, v = p.uv[i]
            out.append(f"      <Vertex> {i} {{ {_fmt(x)} {_fmt(y)} {_fmt(z - asm.ground)} "
                       f"<Normal> {{ {_fmt(nx)} {_fmt(ny)} {_fmt(nz)} }} <UV> {{ {_fmt(u)} {_fmt(v)} }} }}")
        out.append("    }")
        attrs = ""
        if p.texture:
            attrs += f"<TRef> {{ {texs[p.texture]} }} "
        if p.normal_map:
            attrs += f"<TRef> {{ {texs[p.normal_map]} }} "
        if p.color != (1.0, 1.0, 1.0, 1.0):
            attrs += "<RGBA> { " + " ".join(_fmt(c) for c in p.color) + " } "
        if p.two_sided:
            attrs += "<BFace> { 1 } "
        if p.alpha:
            attrs += "<Scalar> alpha { dual } "
        if p.bin_order:
            attrs += f"<Scalar> draw_order {{ {p.bin_order} }} <Scalar> bin {{ fixed }} "
        for poly in p.polys:
            out.append(f"    <Polygon> {{ {attrs}<VertexRef> {{ {' '.join(map(str, poly))} <Ref> {{ {p.name}_pool }} }} }}")
        out.append("  }")
    # Squelette et appartenances
    children: dict = {n: [] for n in sk.names}
    roots = []
    for n in sk.names:
        (children[sk.parent[n]] if sk.parent[n] else roots).append(n)
    col = {n: i for i, n in enumerate(sk.names)}

    def write_joint(n, depth):
        ind = "  " * depth
        M = L[n].copy()
        if not sk.parent[n]:
            M[2, 3] -= asm.ground
        out.append(f"{ind}<Joint> {n.replace(' ', '_')} {{")
        out.append(f"{ind}  <Transform> {{ <Matrix4> {{ {_mat_lines(M)} }} }}")
        c = col[n]
        for p in asm.parts:
            w = p.weights[:, c]
            nz = np.nonzero(w > 1e-3)[0]
            if not len(nz):
                continue
            groups: dict = {}
            for i in nz:
                groups.setdefault(round(float(w[i]), 3), []).append(int(i))
            for wv, ids in groups.items():
                out.append(f"{ind}  <VertexRef> {{ {' '.join(map(str, ids))} <Scalar> membership {{ {wv} }} <Ref> {{ {p.name}_pool }} }}")
        for ch in children[n]:
            write_joint(ch, depth + 1)
        out.append(f"{ind}}}")
    for r in roots:
        write_joint(r, 1)
    out.append("}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def write_anim_egg(sk: mh.Skeleton, frames: list, fps: int, path: str, char_name: str = "human",
                   ground: float = 0.0) -> None:
    """frames : liste de dict os -> matrice locale 4x4 (repère du jeu, colonnes).

    Un os absent d'une image garde sa pose de repos : chaque fichier décrit tout le squelette,
    ce qui permet de jouer le corps et le visage séparément (sous-parties de l'Actor).
    """
    from panda3d.core import LMatrix4f, LVecBase3f, decomposeMatrix
    from panda3d.egg import EggXfmSAnim
    rest = rest_locals(sk, rest_globals(sk))
    order = EggXfmSAnim.getStandardOrder()
    chans = {n: {c: [] for c in "ijkhprxyz"} for n in sk.names}
    for fr in frames:
        for n in sk.names:
            M = (fr[n] if n in fr else rest[n]).copy()
            if not sk.parent[n]:
                M[2, 3] -= ground
            P = M.T
            m = LMatrix4f(*[float(x) for x in P.flatten()])
            s, sh, hpr, t = LVecBase3f(), LVecBase3f(), LVecBase3f(), LVecBase3f()
            decomposeMatrix(m, s, sh, hpr, t)
            for c, v in zip("ijkhprxyz", (*s, *hpr, *t)):
                chans[n][c].append(v)
    children: dict = {n: [] for n in sk.names}
    roots = []
    for n in sk.names:
        (children[sk.parent[n]] if sk.parent[n] else roots).append(n)
    out = ["<CoordinateSystem> { Z-up }", "<Table> {", f"  <Bundle> {char_name} {{", '    <Table> "<skeleton>" {']

    def write(n, depth):
        ind = "  " * depth
        out.append(f"{ind}<Table> {n} {{")
        out.append(f"{ind}  <Xfm$Anim_S$> xform {{")
        out.append(f"{ind}    <Scalar> fps {{ {fps} }}")
        out.append(f"{ind}    <Char*> order {{ {order} }}")
        for c in "ijkhprxyz":
            vals = chans[n][c]
            if max(vals) - min(vals) < 1e-5:
                vals = vals[:1]
            out.append(f"{ind}    <S$Anim> {c} {{ <V> {{ {' '.join(_fmt(v) for v in vals)} }} }}")
        out.append(f"{ind}  }}")
        for ch in children[n]:
            write(ch, depth + 1)
        out.append(f"{ind}}}")
    for r in roots:
        write(r, 3)
    out += ["    }", "  }", "}"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def egg_to_bam(egg: str, bam: str) -> None:
    """Convertit un fichier EGG en BAM (chargement rapide). Les tangentes et binormales nécessaires
    aux cartes de relief sont calculées ici, à partir des normales et des UV."""
    from panda3d.core import DSearchPath, Filename, NodePath, loadPrcFileData
    from panda3d.egg import EggData, loadEggData
    loadPrcFileData("", "load-display none\naudio-library-name null")
    data = EggData()
    fn = Filename.fromOsSpecific(egg)
    if not data.read(fn):
        raise RuntimeError(f"Panda3D ne peut pas lire {egg}")
    data.resolveFilenames(DSearchPath(fn.getDirname()))     # textures relatives au fichier EGG
    data.recomputeTangentBinormalAuto()
    node = loadEggData(data)
    if node is None:
        raise RuntimeError(f"Panda3D ne peut pas charger {egg}")
    NodePath(node).writeBamFile(Filename.fromOsSpecific(bam))
