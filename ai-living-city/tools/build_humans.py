"""Construit les habitants 3D réalistes (MakeHuman, CC0) au format Panda3D.

    python tools/build_humans.py            # télécharge les ressources si besoin, puis construit
    python tools/build_humans.py --only proto_f

Ressources utilisées (toutes publiées sous licence CC0 1.0 par la communauté MakeHuman) :
- dépôt github.com/makehumancommunity/makehuman, dossier makehuman/data : maillage de base,
  morphologies (âge, sexe, corpulence, origine), squelette « default » et unités faciales ;
- pack « makehuman_system_assets_cc0 » (mirror1.makehuman.net) : peaux, cheveux, vêtements,
  chaussures, yeux, sourcils, cils, dents.

Rien de tout cela n'est versionné : les fichiers générés vont dans humans/ (ou $LIVINGCITY_HUMANS),
les sources téléchargées dans humans/_sources.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tools.humans import anims, assemble, export, mh  # noqa: E402

REPO = "https://github.com/makehumancommunity/makehuman"
ASSETS_URL = "https://mirror1.makehuman.net/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip"
CORE_PATHS = ["makehuman/data/3dobjs", "makehuman/data/targets/macrodetails", "makehuman/data/rigs",
              "makehuman/data/poseunits", "LICENSE.md"]

# Prototypes : une habitante et un habitant complets (le reste de la ville garde encore les anciens modèles).
RECIPES = {
    "proto_f": assemble.Recipe(
        "proto_f", mh.Morph(gender=0.0, age=mh.age_value(29), muscle=0.5, weight=0.45, height=0.55),
        "young_caucasian_female", hair="ponytail01", clothes=["female_casualsuit01", "shoes02"],
        eye_color="brown", hair_tint=(0.42, 0.3, 0.22)),
    "proto_m": assemble.Recipe(
        "proto_m", mh.Morph(gender=1.0, age=mh.age_value(38), muscle=0.6, weight=0.55, height=0.6,
                            african=0.8, caucasian=0.2, asian=0.0),
        "middleage_african_male", hair="short02", clothes=["male_casualsuit04", "shoes01"],
        eyebrows="eyebrow002", eye_color="brownlight", hair_tint=(0.35, 0.3, 0.28)),
}


def humans_dir() -> str:
    return os.environ.get("LIVINGCITY_HUMANS") or os.path.join(ROOT, "humans")


def slug(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return t.replace(" ", "_").lower()


# ---------------------------------------------------------------------- sources
def fetch_sources(base: str) -> assemble.Sources:
    core_repo = os.path.join(base, "makehuman")
    core = os.path.join(core_repo, "makehuman", "data")
    if not os.path.exists(os.path.join(core, "rigs", "default.mhskel")):
        print("Téléchargement des données MakeHuman (CC0)…")
        if os.path.exists(core_repo):
            shutil.rmtree(core_repo)
        subprocess.run(["git", "clone", "--depth", "1", "--filter=blob:none", "--sparse", REPO, core_repo], check=True)
        subprocess.run(["git", "-C", core_repo, "sparse-checkout", "set", "--no-cone", *CORE_PATHS], check=True)
    assets = os.path.join(base, "assets")
    if not os.path.exists(os.path.join(assets, "skins")):
        z = os.path.join(base, "makehuman_system_assets_cc0.zip")
        if not os.path.exists(z):
            print("Téléchargement du pack de ressources MakeHuman (CC0, ~280 Mo)…")
            tmp = z + ".part"
            urllib.request.urlretrieve(ASSETS_URL, tmp)
            os.replace(tmp, z)
        tmpdir = assets + ".part"
        shutil.rmtree(tmpdir, ignore_errors=True)
        with zipfile.ZipFile(z) as zf:
            zf.extractall(tmpdir)
        # Le zip contient un dossier racine : on garde son contenu.
        inner = tmpdir
        entries = os.listdir(tmpdir)
        if len(entries) == 1 and os.path.isdir(os.path.join(tmpdir, entries[0])):
            inner = os.path.join(tmpdir, entries[0])
        os.replace(inner, assets)
        shutil.rmtree(tmpdir, ignore_errors=True)
    return assemble.Sources(core, assets)


# ---------------------------------------------------------------------- construction
def _to_bam(egg: str, bam: str) -> None:
    from panda3d.core import Filename, NodePath, loadPrcFileData
    loadPrcFileData("", "load-display none\naudio-library-name null")
    from direct.showbase import Loader as _L  # noqa: F401
    from panda3d.core import Loader
    node = Loader.getGlobalPtr().loadSync(Filename.fromOsSpecific(egg))
    if node is None:
        raise RuntimeError(f"Panda3D ne peut pas charger {egg}")
    NodePath(node).writeBamFile(Filename.fromOsSpecific(bam))


def build(src: assemble.Sources, rec: assemble.Recipe, out_root: str, keep_egg: bool = False) -> dict:
    t0 = time.time()
    out = os.path.join(out_root, rec.name)
    tmp = out + ".part"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    asm = assemble.assemble(src, rec, os.path.join(tmp, "tex"))
    export.write_egg(asm, os.path.join(tmp, "model.egg"))
    sk = asm.skeleton
    rig = anims.Rig(sk)
    files = {"model": "model.bam", "body": {}, "face": {}}
    for name in anims.BODY_ANIMS:
        frames, fps = anims.bake_body(rig, name)
        export.write_anim_egg(sk, frames, fps, os.path.join(tmp, f"body_{name}.egg"), ground=asm.ground)
        files["body"][name] = f"body_{name}.bam"
    units = mh.load_face_units(src.poseunits)
    for emo in anims.EXPRESSIONS:
        for talk in (False, True):
            key = emo + ("|talk" if talk else "")
            fname = f"face_{slug(emo)}{'_talk' if talk else ''}"
            frames, fps = anims.bake_face(rig, units, emo, talk)
            export.write_anim_egg(sk, frames, fps, os.path.join(tmp, fname + ".egg"), ground=asm.ground)
            files["face"][key] = fname + ".bam"
    for f in sorted(os.listdir(tmp)):
        if f.endswith(".egg"):
            _to_bam(os.path.join(tmp, f), os.path.join(tmp, f[:-4] + ".bam"))
            if not keep_egg:
                os.remove(os.path.join(tmp, f))
    head_h = float(rig.G["head"][2, 3] - asm.ground)
    manifest = {
        "name": rec.name, "gender": "f" if rec.morph.gender < 0.5 else "m",
        "height": float(max(p.pos[:, 2].max() for p in asm.parts) - asm.ground), "head_height": head_h,
        "files": files, "face_joints": rig.face_bones, "fps": anims.FPS,
        "cycle_speed": anims.CYCLE_SPEED, "sit_hip_height": anims.SIT_HIP_HEIGHT,
        "license": "CC0 1.0 (MakeHuman community assets, released September 2020)",
        "recipe": {"skin": rec.skin, "hair": rec.hair, "clothes": rec.clothes, "eyebrows": rec.eyebrows,
                   "eye_color": rec.eye_color},
    }
    with open(os.path.join(tmp, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    shutil.rmtree(out, ignore_errors=True)
    os.replace(tmp, out)
    print(f"{rec.name} : {sum(len(p.polys) for p in asm.parts)} polygones, {len(sk.names)} os, "
          f"{len(files['body'])} animations du corps, {len(files['face'])} du visage, {time.time() - t0:.1f} s")
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", nargs="*", help="noms des habitants à construire")
    ap.add_argument("--sources", help="dossier des sources téléchargées (défaut : humans/_sources)")
    ap.add_argument("--keep-egg", action="store_true", help="garde aussi les fichiers .egg lisibles")
    a = ap.parse_args(argv)
    out_root = humans_dir()
    src = fetch_sources(a.sources or os.path.join(out_root, "_sources"))
    for name in a.only or list(RECIPES):
        build(src, RECIPES[name], out_root, keep_egg=a.keep_egg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
