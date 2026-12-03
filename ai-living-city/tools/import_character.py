"""Importe un personnage skinné (FBX binaire) comme habitant de la ville.

Usage : python tools/import_character.py FICHIER.fbx [--name meshy_m] [--height 1.80] [--gender m]
                                          [--tex-size 2048] [--disabled] [--keep-egg]

Sortie : humans/NOM/ (ou $LIVINGCITY_HUMANS/NOM/) — modèle, textures, animations et manifeste ;
ce dossier n'est pas versionné. Au lancement suivant du jeu, le personnage remplace l'apparence
d'un habitant adulte du même sexe ; cet habitant garde son IA, son emploi du temps et sa mémoire.

Squelettes pris en charge : 24 os de type « Hips, Spine02, Spine01, Spine, neck, Head, LeftShoulder,
LeftArm, LeftForeArm, LeftHand, LeftUpLeg, LeftLeg, LeftFoot, LeftToeBase… » (exports Meshy et
équivalents), repère Y vers le haut et regard vers +Z.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from livingcity.client.human3d import humans_dir  # noqa: E402
from tools.humans.character_import import import_character  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("fbx")
    ap.add_argument("--name", default="meshy_m")
    ap.add_argument("--height", type=float, default=1.80, help="taille en mètres (0 : garder celle du fichier)")
    ap.add_argument("--gender", default="m", choices=("m", "f"))
    ap.add_argument("--tex-size", type=int, default=2048)
    ap.add_argument("--disabled", action="store_true", help="construit mais non attribué par défaut")
    ap.add_argument("--keep-egg", action="store_true")
    a = ap.parse_args()
    m = import_character(a.fbx, humans_dir(), a.name, height=a.height or None, gender=a.gender,
                         tex_size=a.tex_size, enabled=not a.disabled, keep_egg=a.keep_egg)
    print(json.dumps({k: v for k, v in m.items() if k != "files"}, ensure_ascii=False, indent=1))
    print(f"animations : {', '.join(sorted(m['files']['body']))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
