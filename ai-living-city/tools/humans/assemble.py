"""Construction d'un habitant à partir d'une « recette » (morphologie, peau, cheveux, vêtements)."""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field

import numpy as np

from . import mh
from .export import Assembly, build_part


@dataclass
class Sources:
    core: str        # dossier data/ du dépôt MakeHuman (maillage, morphologies, squelette, unités faciales)
    assets: str      # pack « makehuman_system_assets_cc0 » (cheveux, vêtements, peaux, yeux…)

    @property
    def base_obj(self):
        return os.path.join(self.core, "3dobjs", "base.obj")

    @property
    def targets(self):
        return os.path.join(self.core, "targets")

    @property
    def rigs(self):
        return os.path.join(self.core, "rigs")

    @property
    def poseunits(self):
        return os.path.join(self.core, "poseunits")

    def asset(self, kind: str, name: str) -> str:
        folder = os.path.join(self.assets, kind, name)
        for f in sorted(os.listdir(folder)):
            if f.endswith(".mhclo"):
                return os.path.join(folder, f)
        raise FileNotFoundError(folder)


@dataclass
class Recipe:
    name: str
    morph: mh.Morph
    skin: str                                # dossier de skins/
    hair: str | None = None                  # dossier de hair/
    clothes: list = field(default_factory=list)
    eyebrows: str = "eyebrow001"
    eyelashes: str = "eyelashes01"
    eyes: str = "high-poly"
    eye_color: str = "brown"
    teeth: str = "teeth_base"
    hair_tint: tuple | None = None           # teinte multipliée à la texture des cheveux


_BASE = None


def base_mesh(src: Sources) -> mh.Obj:
    global _BASE
    if _BASE is None:
        _BASE = mh.load_obj(src.base_obj)
    return _BASE


def _texture(mat: dict, key: str = "diffuseTexture") -> str | None:
    t = mat.get(key)
    if not t:
        return None
    p = os.path.join(mat["_dir"], os.path.basename(t))
    return p if os.path.exists(p) else None


def _copy_tex(src_path: str | None, out_dir: str, max_size: int = 1024, opaque: bool = False,
              ao_path: str | None = None) -> str | None:
    """Copie (et réduit) une texture à côté du modèle.

    opaque : les trous de la texture (jean déchiré…) sont bouchés avec la couleur moyenne du tissu,
    car la peau dessous a été retirée. ao_path : occlusion ambiante multipliée dans la couleur.
    """
    if not src_path:
        return None
    os.makedirs(out_dir, exist_ok=True)
    dest = os.path.join(out_dir, os.path.basename(src_path))
    if os.path.exists(dest):
        return dest
    from panda3d.core import Filename, Texture
    tex = Texture()
    if not tex.read(Filename.fromOsSpecific(src_path)):
        shutil.copy(src_path, dest)
        return dest
    w, h = tex.getXSize(), tex.getYSize()
    img = np.frombuffer(bytes(tex.getRamImageAs("RGBA")), np.uint8).reshape(h, w, 4).astype(np.float32)
    if opaque:
        a = img[..., 3:4] / 255.0
        if a.min() < 0.99:
            mean = (img[..., :3] * a).sum(axis=(0, 1)) / max(a.sum(), 1.0)
            img[..., :3] = img[..., :3] * a + mean * (1 - a)
        img[..., 3] = 255
    if ao_path and os.path.exists(ao_path):
        ao = Texture()
        if ao.read(Filename.fromOsSpecific(ao_path)) and (ao.getXSize(), ao.getYSize()) == (w, h):
            a2 = np.frombuffer(bytes(ao.getRamImageAs("RGBA")), np.uint8).reshape(h, w, 4)[..., :1] / 255.0
            img[..., :3] *= 0.35 + 0.65 * a2
    f = 1
    while w // f > max_size:
        f *= 2
    if f > 1:
        img = img[: h // f * f, : w // f * f].reshape(h // f, f, w // f, f, 4).mean(axis=(1, 3))
    out = np.clip(img, 0, 255).astype(np.uint8)
    t2 = Texture()
    t2.setup2dTexture(out.shape[1], out.shape[0], Texture.T_unsigned_byte, Texture.F_rgba8)
    t2.setRamImageAs(out.tobytes(), "RGBA")
    t2.write(Filename.fromOsSpecific(dest))
    return dest


def assemble(src: Sources, rec: Recipe, tex_dir: str) -> Assembly:
    base = base_mesh(src)
    verts = mh.morph_base(base.v, src.targets, rec.morph)
    sk = mh.load_skeleton(src.rigs, verts)
    W = sk.weights
    asm = Assembly(sk)
    proxies = []
    for kind, name in ([("clothes", c) for c in rec.clothes] + ([("hair", rec.hair)] if rec.hair else [])
                       + [("eyebrows", rec.eyebrows), ("eyelashes", rec.eyelashes), ("eyes", rec.eyes), ("teeth", rec.teeth)]):
        proxies.append((kind, mh.load_mhclo(src.asset(kind, name))))
    deleted = set()
    for kind, px in proxies:
        if kind == "clothes":
            deleted |= px.delete_verts
    # Corps : seulement le groupe « body », sans les zones cachées par les vêtements.
    skin_mat = mh._parse_mhmat(os.path.join(src.assets, "skins", rec.skin, rec.skin + ".mhmat"))
    body = build_part("body", base, verts, W,
                      face_ok=lambda i, f: base.groups[i] == "body" and not any(c[0] in deleted for c in f),
                      texture=_copy_tex(_texture(skin_mat), tex_dir))
    asm.parts.append(body)
    feet = []
    for kind, px in proxies:
        # Une couche de vêtement plus profonde (chaussette sous le jean) disparaît là où une couche
        # supérieure masque la peau : ses faces dont toutes les références sont cachées ne se voient pas.
        hidden = set()
        for k2, other in proxies:
            if k2 == "clothes" and other is not px and other.z_depth > px.z_depth:
                hidden |= other.delete_verts
        face_ok = None
        if hidden:
            covered = np.array([all(int(r) in hidden for r in row) for row in px.refs])
            face_ok = lambda i, f, c=covered: not all(c[v] for v, _ in f)
        pv = mh.fit_proxy(px, verts)
        r, w = px.refs, px.weights
        pw = W[r[:, 0]] * w[:, 0, None] + W[r[:, 1]] * w[:, 1, None] + W[r[:, 2]] * w[:, 2, None]
        tex = _texture(px.material)
        if kind == "eyes":
            eye_mat = mh._parse_mhmat(os.path.join(src.assets, "eyes", "materials", rec.eye_color + ".mhmat"))
            tex = _texture(eye_mat) or tex
        alpha = kind in ("hair", "eyebrows", "eyelashes") or px.material.get("transparent", "False") == "True"
        part = build_part(f"{kind}_{px.name}".replace("-", "_"), px.obj, pv, pw, face_ok=face_ok,
                          texture=_copy_tex(tex, tex_dir, 512 if kind in ("eyes", "eyebrows", "eyelashes", "teeth") else 1024,
                                            opaque=kind == "clothes", ao_path=_texture(px.material, "aomapTexture")),
                          alpha=alpha, two_sided=kind in ("hair", "eyelashes", "eyebrows"),
                          bin_order=0,
                          color=(*rec.hair_tint, 1.0) if kind == "hair" and rec.hair_tint else (1.0, 1.0, 1.0, 1.0))
        asm.parts.append(part)
        if kind == "clothes" and "shoe" in px.name:
            feet.append(part.pos[:, 2].min())
    asm.ground = min(feet) if feet else body.pos[:, 2].min()
    return asm


def skeleton_only(src: Sources, morph: mh.Morph) -> mh.Skeleton:
    base = base_mesh(src)
    return mh.load_skeleton(src.rigs, mh.morph_base(base.v, src.targets, morph))
