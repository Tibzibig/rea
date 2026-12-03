"""Crée une page web (un seul fichier HTML) avec un habitant importé.

Usage : python tools/export_viewer.py FICHIER.fbx [--city] [--out page.html] [--name "Florian Duval"]
                                       [--height 1.80] [--tex-size 2048]

Sans --city : visionneuse du personnage et de toutes ses animations (habitant.html).
Avec --city : petite ville où l'on dirige le personnage et où l'on parle aux habitants à la voix
ou au clavier ; ils répondent à voix haute, avec Claude si l'on donne une clé, sinon avec un
moteur local (valmont.html).

La page s'ouvre d'un double-clic dans un navigateur, sans Internet. Elle contient le personnage :
ne la partagez que si la licence du modèle vous y autorise. La première fois, la commande installe
three.js et esbuild dans tools/web/node_modules (Node.js et npm requis).
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from livingcity.client.human3d import humans_dir  # noqa: E402
from tools.humans import web_viewer  # noqa: E402
from tools.humans.character_import import bake_all, prepare  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("fbx")
    ap.add_argument("--city", action="store_true", help="ville jouable avec dialogues (sinon : visionneuse)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--name", default="Florian Duval")
    ap.add_argument("--subtitle", default="30 ans, juriste — habitant de Valmont")
    ap.add_argument("--height", type=float, default=1.80)
    ap.add_argument("--tex-size", type=int, default=2048)
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as tex:
        pr = prepare(a.fbx, tex, a.height or None, a.tex_size)
        baked = bake_all(pr.sk)
        glb = web_viewer.build_glb(pr.sk, pr.part, pr.ground, baked, a.tex_size)
    info = {"name": a.name, "subtitle": f"{a.subtitle} · {pr.height:.2f} m".replace(".", ","),
            "labels": web_viewer.LABELS,
            "limits": "Ce modèle n'a ni os du visage ni doigts : pas d'expressions du visage, "
                      "et les mains restent ouvertes."}
    kind = "city" if a.city else "viewer"
    a.out = a.out or os.path.join(humans_dir(), "meshy_m", "valmont.html" if a.city else "habitant.html")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    size = web_viewer.write_html(glb, a.out, info, page_kind=kind)
    print(f"Page créée : {os.path.abspath(a.out)} ({size / 1e6:.1f} Mo, {len(baked)} animations)")
    print("Ouvrez-la d'un double-clic dans votre navigateur.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
