"""Textures procédurales (numpy) avec cartes de relief (« normal maps »).

Tout est généré au lancement : crépi, briques, béton, asphalte fissuré, pavés,
herbe, parquet, carrelage, moquette. Chaque matériau fournit une texture de
couleur et, si demandé, une normal map dérivée d'une carte de hauteurs.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from panda3d.core import SamplerState, Texture, TextureStage

NORMAL_STAGE = TextureStage("normal")
NORMAL_STAGE.setMode(TextureStage.MNormal)


def _to_tex(arr: np.ndarray, name: str) -> Texture:
    """arr : (h, w, 3) flottants 0..1 -> texture RGB répétable avec mipmaps."""
    h, w, _ = arr.shape
    data = (np.clip(arr, 0, 1) * 255).astype(np.uint8)[::-1, :, ::-1]   # Panda : origine en bas, ordre BGR
    t = Texture(name)
    t.setup2dTexture(w, h, Texture.T_unsigned_byte, Texture.F_rgb)
    t.setRamImage(np.ascontiguousarray(data).tobytes())
    t.setWrapU(SamplerState.WM_repeat)
    t.setWrapV(SamplerState.WM_repeat)
    t.setMinfilter(SamplerState.FT_linear_mipmap_linear)
    t.setMagfilter(SamplerState.FT_linear)
    t.setAnisotropicDegree(8)
    return t


def _noise(rng: np.random.Generator, n: int, octaves: int = 4, base: int = 4) -> np.ndarray:
    """Bruit de valeur fractal, répétable (tuile sans couture)."""
    out = np.zeros((n, n))
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        cells = base * (2 ** o)
        grid = rng.random((cells, cells))
        rep = n // cells
        layer = np.kron(grid, np.ones((rep, rep)))
        # lissage par moyenne avec les voisins (tuile torique)
        for _ in range(2):
            layer = (layer + np.roll(layer, rep // 2 or 1, 0) + np.roll(layer, rep // 2 or 1, 1)
                     + np.roll(np.roll(layer, rep // 2 or 1, 0), rep // 2 or 1, 1)) / 4
        out += layer * amp
        tot += amp
        amp *= 0.5
    out /= tot
    return (out - out.min()) / (np.ptp(out) or 1)


def _normal_from_height(hmap: np.ndarray, strength: float) -> np.ndarray:
    dx = (np.roll(hmap, -1, 1) - np.roll(hmap, 1, 1)) * strength
    dy = (np.roll(hmap, -1, 0) - np.roll(hmap, 1, 0)) * strength
    n = np.dstack((-dx, dy, np.ones_like(hmap)))
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return n * 0.5 + 0.5


def _pair(color: np.ndarray, height: np.ndarray, name: str, strength: float):
    return _to_tex(color, name), _to_tex(_normal_from_height(height, strength), name + "_n")


def _gray(v: np.ndarray, tint=(1.0, 1.0, 1.0)) -> np.ndarray:
    return np.dstack([v * tint[0], v * tint[1], v * tint[2]])


# ------------------------------------------------------------------ matériaux
@lru_cache(maxsize=None)
def plaster(seed: int = 0):
    rng = np.random.default_rng(100 + seed)
    n = _noise(rng, 256, 5, 4)
    fine = rng.random((256, 256))
    h = n * 0.7 + fine * 0.3
    col = _gray(0.86 + (n - 0.5) * 0.08 + (fine - 0.5) * 0.05)
    return _pair(col, h, f"plaster{seed}", 1.2)


@lru_cache(maxsize=None)
def brick(seed: int = 0):
    """Briques rouges-brunes, joints en retrait (1 tuile = 1 m)."""
    rng = np.random.default_rng(200 + seed)
    S = 256
    y, x = np.mgrid[0:S, 0:S]
    rows = 16
    bh = S // rows
    row = y // bh
    offset = (row % 2) * (S // 8)
    bw = S // 4
    col_id = ((x + offset) % S) // bw
    mortar = ((y % bh) < 2) | (((x + offset) % bw) < 2)
    tint = rng.uniform(0.75, 1.15, (rows, 4))
    base = np.array([0.62, 0.3, 0.22])
    t = tint[row, col_id][..., None]
    noise = _noise(rng, S, 4, 8)[..., None]
    col = base * t * (0.9 + noise * 0.2)
    col = np.where(mortar[..., None], np.array([0.7, 0.68, 0.64]) * (0.95 + noise * 0.1), col)
    h = np.where(mortar, 0.0, 1.0) * 0.8 + noise[..., 0] * 0.2
    return _pair(col, h, f"brick{seed}", 2.5)


@lru_cache(maxsize=None)
def concrete(seed: int = 0):
    rng = np.random.default_rng(300 + seed)
    n = _noise(rng, 256, 5, 2)
    speck = (rng.random((256, 256)) > 0.985) * 0.12
    y, x = np.mgrid[0:256, 0:256]
    joints = ((y % 128) < 2) * 1.0          # joints de coffrage tous les 1,5 m
    h = n * 0.6 - joints * 0.5 - speck
    col = _gray(0.72 + (n - 0.5) * 0.12 - speck - joints * 0.08)
    return _pair(col, h, f"concrete{seed}", 1.0)


@lru_cache(maxsize=None)
def asphalt():
    rng = np.random.default_rng(3)
    S = 512
    n = _noise(rng, S, 6, 4)
    grain = rng.random((S, S))
    # fissures : marches aléatoires
    crack = np.zeros((S, S))
    for _ in range(10):
        px, py = rng.integers(0, S, 2)
        for _ in range(rng.integers(60, 200)):
            crack[py % S, px % S] = 1
            px += rng.integers(-1, 2)
            py += rng.integers(0, 2)
    patches = (_noise(rng, S, 2, 2) > 0.78) * 0.05
    v = 0.2 + n * 0.06 + grain * 0.06 - crack * 0.08 + patches
    col = _gray(v, (1.0, 1.0, 1.03))
    h = grain * 0.5 + n * 0.3 - crack * 0.8
    return _pair(col, h, "asphalt", 1.8)


@lru_cache(maxsize=None)
def pavers():
    """Dalles de trottoir 50 cm (1 tuile = 2 m)."""
    rng = np.random.default_rng(4)
    S = 256
    y, x = np.mgrid[0:S, 0:S]
    joint = ((x % 64) < 2) | ((y % 64) < 2)
    tile = rng.uniform(0.9, 1.08, (4, 4))[y // 64, x // 64]
    n = _noise(rng, S, 4, 8)
    v = (0.62 * tile + (n - 0.5) * 0.06)
    v = np.where(joint, 0.42, v)
    col = _gray(v, (1.0, 0.98, 0.94))
    h = np.where(joint, 0.0, 1.0) + n * 0.15
    return _pair(col, h, "pavers", 2.0)


@lru_cache(maxsize=None)
def grass():
    rng = np.random.default_rng(5)
    S = 256
    n = _noise(rng, S, 5, 4)
    blades = rng.random((S, S))
    g = n * 0.5 + blades * 0.5
    col = np.dstack((0.2 + g * 0.12, 0.38 + g * 0.22, 0.14 + g * 0.08))
    return _pair(col, g, "grass", 1.5)


@lru_cache(maxsize=None)
def wood_floor():
    rng = np.random.default_rng(6)
    S = 256
    y, x = np.mgrid[0:S, 0:S]
    plank = y // 32
    shift = rng.integers(0, S, 8)[plank]
    seam = ((y % 32) < 1) | (((x + shift) % 128) < 1)
    tone = rng.uniform(0.85, 1.12, 8)[plank]
    grain = np.sin((x + shift) * 0.15 + _noise(rng, S, 3, 4) * 12) * 0.5 + 0.5
    base = np.dstack((0.55 * tone, 0.36 * tone, 0.2 * tone)) * (0.85 + grain[..., None] * 0.2)
    col = np.where(seam[..., None], base * 0.55, base)
    return _pair(col, np.where(seam, 0, 1) + grain * 0.1, "wood_floor", 1.5)


@lru_cache(maxsize=None)
def tiles(seed: int = 0):
    rng = np.random.default_rng(7 + seed)
    S = 256
    y, x = np.mgrid[0:S, 0:S]
    joint = ((x % 128) < 3) | ((y % 128) < 3)
    n = _noise(rng, S, 3, 4)
    base = np.array([0.9, 0.9, 0.88]) if seed == 0 else np.array([0.78, 0.82, 0.86])
    col = np.where(joint[..., None], np.array([0.6, 0.6, 0.58]), base * (0.95 + n[..., None] * 0.08))
    return _pair(col, np.where(joint, 0, 1) * 1.0, f"tiles{seed}", 2.0)


@lru_cache(maxsize=None)
def carpet():
    rng = np.random.default_rng(8)
    n = rng.random((128, 128)) * 0.5 + _noise(rng, 128, 3, 8) * 0.5
    col = np.dstack((0.32 + n * 0.08, 0.36 + n * 0.08, 0.44 + n * 0.1))
    return _pair(col, n, "carpet", 1.0)


@lru_cache(maxsize=None)
def roof():
    rng = np.random.default_rng(9)
    n = _noise(rng, 128, 4, 4)
    g = rng.random((128, 128))
    col = _gray(0.34 + n * 0.08 + g * 0.05)
    return _pair(col, g * 0.6 + n * 0.4, "roof", 1.2)


@lru_cache(maxsize=None)
def tiles_roof():
    """Tuiles de toit en terre cuite (maisons)."""
    rng = np.random.default_rng(10)
    S = 128
    y, x = np.mgrid[0:S, 0:S]
    row = y // 16
    curve = np.abs(np.sin(((x + (row % 2) * 8) % 16) / 16 * np.pi))
    edge = (y % 16) / 16
    h = curve * 0.6 + edge * 0.4
    tone = rng.uniform(0.85, 1.1, (8, 8))[row % 8, (x // 16) % 8]
    col = np.dstack((0.55 * tone, 0.24 * tone, 0.16 * tone)) * (0.75 + h[..., None] * 0.35)
    return _pair(col, h, "tiles_roof", 3.0)


def apply(np_, pair, normal: bool = True) -> None:
    """Applique couleur (+ relief) à un nœud."""
    col, nrm = pair
    np_.setTexture(col)
    if normal:
        np_.setTexture(NORMAL_STAGE, nrm)


# Compatibilité avec la V1 (texture seule).
def pavement() -> Texture:
    return pavers()[0]
