"""Textures procédurales (façades, asphalte, herbe, pavés)."""
from __future__ import annotations

import random

from panda3d.core import PNMImage, SamplerState, Texture


def _tex(img: PNMImage, name: str) -> Texture:
    t = Texture(name)
    t.load(img)
    t.setWrapU(SamplerState.WM_repeat)
    t.setWrapV(SamplerState.WM_repeat)
    t.setMinfilter(SamplerState.FT_linear_mipmap_linear)
    t.setMagfilter(SamplerState.FT_linear)
    t.setAnisotropicDegree(4)
    return t


def facade(kind: str, seed: int = 0) -> Texture:
    """Une tuile = un module de façade (1 fenêtre). Blanche : la couleur vient des sommets."""
    rng = random.Random(seed)
    W, H = 64, 64
    img = PNMImage(W, H, 3)
    img.fill(0.92, 0.92, 0.92)
    for y in range(H):        # grain de crépi
        for x in range(W):
            n = rng.uniform(-0.04, 0.04)
            img.setXel(x, y, 0.92 + n, 0.92 + n, 0.92 + n)
    if kind in ("office",):
        wx0, wx1, wy0, wy1 = 4, 60, 6, 56
    elif kind in ("shop", "cafe", "bar", "garage", "depot"):
        wx0, wx1, wy0, wy1 = 8, 56, 14, 54
    else:
        wx0, wx1, wy0, wy1 = 18, 46, 16, 50
    glass = (0.25, 0.32, 0.42) if kind == "office" else (0.2, 0.24, 0.3)
    for y in range(wy0, wy1):
        for x in range(wx0, wx1):
            g = 0.9 + 0.2 * ((x + y) % 23 / 23)
            img.setXel(x, y, glass[0] * g, glass[1] * g, glass[2] * g)
    # cadre et appui de fenêtre
    for x in range(wx0 - 2, wx1 + 2):
        for y in (wy0 - 2, wy0 - 1, wy1, wy1 + 1):
            if 0 <= y < H:
                img.setXel(x, y, 0.75, 0.75, 0.72)
    for y in range(wy0, wy1):
        for x in (wx0 - 2, wx0 - 1, wx1, wx1 + 1):
            img.setXel(x, y, 0.75, 0.75, 0.72)
    if kind not in ("office",):
        mid = (wx0 + wx1) // 2
        for y in range(wy0, wy1):
            img.setXel(mid, y, 0.8, 0.8, 0.78)
    return _tex(img, f"facade_{kind}")


def asphalt() -> Texture:
    rng = random.Random(3)
    img = PNMImage(128, 128, 3)
    for y in range(128):
        for x in range(128):
            v = 0.26 + rng.uniform(-0.035, 0.035)
            img.setXel(x, y, v, v, v * 1.03)
    return _tex(img, "asphalt")


def pavement() -> Texture:
    rng = random.Random(4)
    img = PNMImage(64, 64, 3)
    for y in range(64):
        for x in range(64):
            v = 0.66 + rng.uniform(-0.03, 0.03)
            if x % 32 == 0 or y % 32 == 0:
                v = 0.5
            img.setXel(x, y, v, v * 0.98, v * 0.95)
    return _tex(img, "pavement")


def grass() -> Texture:
    rng = random.Random(5)
    img = PNMImage(128, 128, 3)
    for y in range(128):
        for x in range(128):
            g = rng.uniform(-0.06, 0.06)
            img.setXel(x, y, 0.28 + g, 0.5 + g * 1.5, 0.22 + g)
    return _tex(img, "grass")


def roof() -> Texture:
    rng = random.Random(6)
    img = PNMImage(32, 32, 3)
    for y in range(32):
        for x in range(32):
            v = 0.38 + rng.uniform(-0.05, 0.05)
            img.setXel(x, y, v, v, v)
    return _tex(img, "roof")
