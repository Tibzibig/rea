"""Télécharge les voix françaises Piper (synthèse vocale locale, hors ligne).

Usage : python tools/download_voices.py [dossier]   (par défaut : ./voices)

Les modèles viennent du dépôt public rhasspy/piper-voices (Hugging Face).
Chaque voix est accompagnée de sa fiche (MODEL_CARD) qui précise sa licence.
"""
from __future__ import annotations

import os
import sys
import urllib.request

BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR"
VOICES = [("siwis", "medium"), ("tom", "medium"), ("upmc", "medium")]


def fetch(url: str, dest: str) -> None:
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return
    tmp = dest + ".part"
    with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    os.replace(tmp, dest)


def main() -> int:
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "voices")
    os.makedirs(out, exist_ok=True)
    ok = 0
    for name, q in VOICES:
        stem = f"fr_FR-{name}-{q}"
        try:
            for suffix in (".onnx.json", ".onnx"):
                fetch(f"{BASE}/{name}/{q}/{stem}{suffix}", os.path.join(out, stem + suffix))
            fetch(f"{BASE}/{name}/{q}/MODEL_CARD", os.path.join(out, stem + ".MODEL_CARD"))
            print(f"ok   {stem}")
            ok += 1
        except Exception as exc:  # réseau indisponible, voix retirée…
            print(f"ÉCHEC {stem} : {exc}")
    print(f"{ok}/{len(VOICES)} voix dans {os.path.abspath(out)}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
