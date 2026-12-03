"""Import d'un personnage skinné (FBX) comme habitant du jeu : modèle, textures, animations, manifeste.

Le personnage garde son maillage, ses textures et ses proportions ; seuls changent le repère
(FBX : Y vers le haut, centimètres, regard vers +Z  ->  jeu : Z vers le haut, mètres, regard vers -Y)
et, si on le demande, l'échelle globale (taille cible). Les os reçoivent des repères propres
(axe Y le long de l'os, axe X de charnière) pour que les animations par rôles s'y appliquent.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from dataclasses import dataclass

import numpy as np

from . import anims, export, fbx, mh
from .assemble import _copy_tex

# FBX (Y haut, regard +Z, unités en cm)  ->  jeu (Z haut, regard -Y, mètres) : (x, -z, y) / 100
_AXES = np.array([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]])


def _tail_child(sk_heads: dict, parent: dict, b: str) -> str | None:
    kids = [c for c, p in parent.items() if p == b]
    if not kids:
        return None
    if len(kids) == 1:
        return kids[0]
    h = sk_heads[b]
    mid = [c for c in kids if abs(sk_heads[c][0] - h[0]) < 0.03] or kids      # enfant dans l'axe du corps
    return max(mid, key=lambda c: np.linalg.norm(sk_heads[c] - h))


def skeleton_from_fbx(ch: fbx.Character, scale: float) -> mh.Skeleton:
    if ch.up_axis != 1 or ch.front_axis != 2 or ch.front_sign != 1:
        raise ValueError("repère FBX non pris en charge (attendu : Y vers le haut, regard vers +Z)")
    k = ch.unit_scale / 100.0 * scale
    heads = {b: _AXES @ ch.bind[b][:3, 3] * k for b in ch.bones}
    tails, frames = {}, {}
    for b in ch.bones:
        c = _tail_child(heads, ch.parent, b)
        if c is not None and np.linalg.norm(heads[c] - heads[b]) > 1e-4:
            tails[b] = heads[c]
        else:
            p = ch.parent[b]
            d = heads[b] - heads[p] if p else np.array([0, 0, 0.1])
            d = d / (np.linalg.norm(d) or 1.0)
            tails[b] = heads[b] + d * 0.08                                   # extrémité : on prolonge
    for b in ch.bones:
        y = tails[b] - heads[b]
        y = y / np.linalg.norm(y)
        x = np.cross(y, [0, 1.0, 0])                     # charnière perpendiculaire à l'avant/arrière
        if np.linalg.norm(x) < 0.3:
            x = np.array([1.0, 0, 0]) - y * y[0]         # os horizontal vers l'avant (pied, orteils)
        x = x / np.linalg.norm(x)
        frames[b] = np.column_stack((x, y, np.cross(x, y)))
    return mh.Skeleton(list(ch.bones), dict(ch.parent), heads, tails, frames, ch.weights.astype(np.float32))


def _write_texture(name: str, raw: bytes, out_dir: str, max_size: int) -> str:
    tmp = tempfile.mkdtemp()
    try:
        src = os.path.join(tmp, name)
        with open(src, "wb") as f:
            f.write(raw)
        return _copy_tex(src, out_dir, max_size=max_size)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@dataclass
class Prepared:
    """Personnage converti dans le repère du jeu, prêt à exporter (jeu ou page web)."""
    ch: fbx.Character
    sk: mh.Skeleton
    part: export.Part
    ground: float                    # hauteur des pieds avant recalage à z = 0
    height: float
    scale: float


def prepare(fbx_path: str, tex_dir: str, height: float | None = 1.80, tex_size: int = 2048) -> Prepared:
    ch = fbx.load(fbx_path)
    raw_h = float(ch.vertices[:, 1].max() - ch.vertices[:, 1].min()) * ch.unit_scale / 100.0
    scale = (height / raw_h) if height else 1.0
    sk = skeleton_from_fbx(ch, scale)
    k = ch.unit_scale / 100.0 * scale
    pos = (_AXES @ ch.vertices.T).T * k
    ground = float(pos[:, 2].min())
    diffuse = normal = None
    if "diffuse" in ch.textures:
        diffuse = _write_texture(ch.textures["diffuse"][0], ch.textures["diffuse"][1], tex_dir, tex_size)
    if "normal" in ch.textures:
        normal = _write_texture(ch.textures["normal"][0], ch.textures["normal"][1], tex_dir, tex_size)
    # Maillage : un « Obj » (sommets + UV par coin) pour réutiliser la découpe et le calcul des normales.
    obj = mh.Obj(ch.vertices, ch.uv, [list(zip(p, t)) for p, t in zip(ch.polygons, ch.uv_index)],
                 ["body"] * len(ch.polygons))
    # build_part attend des sommets « MakeHuman » qu'il convertit lui-même : on lui donne l'inverse.
    verts_mh = (np.linalg.inv(mh.AXES) @ pos.T).T / mh.SCALE
    part = export.build_part("body", obj, verts_mh, sk.weights, texture=diffuse, two_sided=False)
    part.normal_map = normal
    return Prepared(ch, sk, part, ground, float(pos[:, 2].max() - ground), scale)


def bake_all(sk: mh.Skeleton) -> dict:
    """Toutes les animations du corps pour un squelette à 24 os : nom -> (images, fps)."""
    rig = anims.Rig(sk, anims.HUMANOID24)
    return {a: anims.bake_body(rig, a) for a in list(anims.BODY_ANIMS) + list(anims.EXTRA_ANIMS)}


def import_character(fbx_path: str, out_root: str, name: str, height: float | None = 1.80, gender: str = "m",
                     tex_size: int = 2048, enabled: bool = True, keep_egg: bool = False) -> dict:
    t0 = time.time()
    out = os.path.join(out_root, name)
    tmp = out + ".part"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    pr = prepare(fbx_path, os.path.join(tmp, "tex"), height, tex_size)
    ch, sk, ground, scale = pr.ch, pr.sk, pr.ground, pr.scale
    asm = export.Assembly(sk, [pr.part], ground)
    export.write_egg(asm, os.path.join(tmp, "model.egg"))
    files = {"model": "model.bam", "body": {}, "face": {}}
    for anim, (frames, fps) in bake_all(sk).items():
        export.write_anim_egg(sk, frames, fps, os.path.join(tmp, f"body_{anim}.egg"), ground=ground)
        files["body"][anim] = f"body_{anim}.bam"
    for f in sorted(os.listdir(tmp)):
        if f.endswith(".egg"):
            export.egg_to_bam(os.path.join(tmp, f), os.path.join(tmp, f[:-4] + ".bam"))
            if not keep_egg:
                os.remove(os.path.join(tmp, f))
    manifest = {
        "name": name, "gender": gender, "kind": "fbx",
        "height": pr.height, "head_height": float(sk.head[anims.HUMANOID24.head][2] - ground),
        "files": files, "face_joints": [], "root_joint": anims.HUMANOID24.root, "fps": anims.FPS,
        "cycle_speed": anims.CYCLE_SPEED, "sit_hip_height": anims.SIT_HIP_HEIGHT, "default_enabled": enabled,
        "source": {"file": os.path.basename(fbx_path), "creator": ch.creator, "bones": len(sk.names),
                   "vertices": int(len(ch.vertices)), "polygons": len(ch.polygons),
                   "textures": sorted(ch.textures), "scale_applied": round(scale, 5)},
        "license": "fourni par l'utilisateur (vérifier les droits du modèle avant toute diffusion)",
    }
    with open(os.path.join(tmp, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    shutil.rmtree(out, ignore_errors=True)
    os.replace(tmp, out)
    manifest["build_seconds"] = round(time.time() - t0, 1)
    return manifest
