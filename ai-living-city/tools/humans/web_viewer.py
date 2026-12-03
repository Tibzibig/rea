"""Visionneuse web d'un habitant importé : un seul fichier HTML, sans installation ni Internet.

Le personnage, ses textures et toutes ses animations sont écrits au format glTF binaire (GLB),
dans le repère glTF (Y vers le haut, mètres), puis intégrés à la page avec three.js.
Ce sont les mêmes animations que dans le jeu : elles viennent du même calcul (anims.bake_body).
"""
from __future__ import annotations

import base64
import json
import os
import struct
import subprocess

import numpy as np

from . import export, mh

WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
# Jeu (Z haut, regard -Y)  ->  glTF (Y haut, regard +Z) : (x, y, z) -> (x, z, -y)
_C = np.array([[1.0, 0, 0, 0], [0, 0, 1.0, 0], [0, -1.0, 0, 0], [0, 0, 0, 1.0]])

LABELS = {
    "idle": "Repos", "wait": "Attente", "walk": "Marche", "run": "Course",
    "turn_left": "Se tourne (gauche)", "turn_right": "Se tourne (droite)", "talk": "Parle",
    "wave": "Salue", "phone": "Téléphone", "argue": "Se dispute", "work": "Travaille",
    "hit": "Coup de poing", "sit": "Assis", "sit_talk": "Assis, parle", "lie": "Couché", "injured": "Blessé",
}


def _quat(R: np.ndarray) -> list:
    """Matrice de rotation 3x3 -> quaternion (x, y, z, w)."""
    t = np.trace(R)
    if t > 0:
        s = 2.0 * np.sqrt(t + 1.0)
        q = [(R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s, 0.25 * s]
    else:
        i = int(np.argmax(np.diag(R)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = 2.0 * np.sqrt(1.0 + R[i, i] - R[j, j] - R[k, k])
        q = [0.0] * 4
        q[i] = 0.25 * s
        q[j] = (R[j, i] + R[i, j]) / s
        q[k] = (R[k, i] + R[i, k]) / s
        q[3] = (R[k, j] - R[j, k]) / s
    q = np.array(q)
    return list(q / np.linalg.norm(q))


def _to_gltf(M: np.ndarray, ground: float = 0.0, root: bool = False) -> np.ndarray:
    M = M.copy()
    if root:
        M[2, 3] -= ground
    return _C @ M @ _C.T


class _Buf:
    def __init__(self):
        self.data = bytearray()
        self.views, self.accessors = [], []

    def add(self, arr: np.ndarray, comp: int, typ: str, target: int | None = None, minmax: bool = False) -> int:
        while len(self.data) % 4:
            self.data.append(0)
        raw = arr.tobytes()
        view = {"buffer": 0, "byteOffset": len(self.data), "byteLength": len(raw)}
        if target:
            view["target"] = target
        self.views.append(view)
        self.data += raw
        acc = {"bufferView": len(self.views) - 1, "componentType": comp, "count": int(arr.shape[0]), "type": typ}
        if minmax:
            flat = arr.reshape(arr.shape[0], -1)
            acc["min"] = [float(x) for x in flat.min(0)]
            acc["max"] = [float(x) for x in flat.max(0)]
        self.accessors.append(acc)
        return len(self.accessors) - 1

    def image(self, raw: bytes, mime: str) -> dict:
        while len(self.data) % 4:
            self.data.append(0)
        self.views.append({"buffer": 0, "byteOffset": len(self.data), "byteLength": len(raw)})
        self.data += raw
        return {"bufferView": len(self.views) - 1, "mimeType": mime}


def _jpeg(path: str, max_size: int, quality: int = 88) -> bytes:
    from panda3d.core import Filename, PNMImage, PNMFileTypeRegistry, loadPrcFileData
    loadPrcFileData("", f"jpeg-quality {quality}")
    img = PNMImage(Filename.fromOsSpecific(path))
    if img.getXSize() > max_size:
        small = PNMImage(max_size, max_size * img.getYSize() // img.getXSize(), 3)
        small.gaussianFilterFrom(1.0, img)
        img = small
    img.removeAlpha()
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "t.jpg")
        img.write(Filename.fromOsSpecific(out), PNMFileTypeRegistry.getGlobalPtr().getTypeFromExtension("jpg"))
        with open(out, "rb") as f:
            return f.read()


def build_glb(sk: mh.Skeleton, part: export.Part, ground: float, baked: dict, tex_size: int = 2048) -> bytes:
    """Personnage skinné + animations -> GLB (un seul maillage, une peau, une animation par nom)."""
    b = _Buf()
    n = len(part.pos)
    pos = part.pos.copy()
    pos[:, 2] -= ground
    pos = (pos @ _C[:3, :3].T).astype(np.float32)
    nrm = (part.nrm @ _C[:3, :3].T)
    nrm = (nrm / np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)).astype(np.float32)
    uv = np.column_stack((part.uv[:, 0], 1.0 - part.uv[:, 1])).astype(np.float32)   # glTF : v vers le bas
    tris = np.array([(p[0], p[i], p[i + 1]) for p in part.polys for i in range(1, len(p) - 1)], dtype=np.uint32)
    W = part.weights
    idx = np.argsort(-W, axis=1)[:, :4]
    wts = np.take_along_axis(W, idx, axis=1)
    wts = (wts / np.maximum(wts.sum(1, keepdims=True), 1e-9)).astype(np.float32)
    joints = idx.astype(np.uint16)
    attrs = {"POSITION": b.add(pos, 5126, "VEC3", 34962, minmax=True), "NORMAL": b.add(nrm, 5126, "VEC3", 34962),
             "TEXCOORD_0": b.add(uv, 5126, "VEC2", 34962), "JOINTS_0": b.add(joints, 5123, "VEC4", 34962),
             "WEIGHTS_0": b.add(wts, 5126, "VEC4", 34962)}
    ind = b.add(tris.reshape(-1), 5125, "SCALAR", 34963)
    G = export.rest_globals(sk)
    L = export.rest_locals(sk, G)
    names = list(sk.names)
    nodes = []
    for j, nm in enumerate(names):
        M = _to_gltf(L[nm], ground, root=not sk.parent[nm])
        nodes.append({"name": nm, "translation": [float(x) for x in M[:3, 3]], "rotation": _quat(M[:3, :3]),
                      "children": [k for k, c in enumerate(names) if sk.parent[c] == nm]})
    for nd in nodes:
        if not nd["children"]:
            del nd["children"]
    ibm = np.array([np.linalg.inv(_to_gltf(G[nm], ground, root=True)).T.reshape(-1) for nm in names], dtype=np.float32)
    root = next(i for i, nm in enumerate(names) if not sk.parent[nm])
    mesh_node = len(nodes)
    nodes.append({"name": "personnage", "mesh": 0, "skin": 0})
    images, textures, material = [], [], {"name": "peau", "pbrMetallicRoughness": {"metallicFactor": 0.0,
                                                                                  "roughnessFactor": 0.85}}
    if part.texture:
        images.append(b.image(_jpeg(part.texture, tex_size), "image/jpeg"))
        textures.append({"source": len(images) - 1, "sampler": 0})
        material["pbrMetallicRoughness"]["baseColorTexture"] = {"index": len(textures) - 1}
    if part.normal_map:
        images.append(b.image(_jpeg(part.normal_map, tex_size, 92), "image/jpeg"))
        textures.append({"source": len(images) - 1, "sampler": 0})
        material["normalTexture"] = {"index": len(textures) - 1}
    animations = []
    for name, (frames, fps) in baked.items():
        frames = list(frames) + [frames[0]]                      # boucle sans saut
        times = b.add(np.arange(len(frames), dtype=np.float32) / fps, 5126, "SCALAR", minmax=True)
        samplers, channels = [], []
        for j, nm in enumerate(names):
            mats = [_to_gltf(fr.get(nm, L[nm]), ground, root=not sk.parent[nm]) for fr in frames]
            rot = np.array([_quat(M[:3, :3]) for M in mats], dtype=np.float32)
            for k in range(1, len(rot)):                         # chemin le plus court entre deux images
                if np.dot(rot[k], rot[k - 1]) < 0:
                    rot[k] = -rot[k]
            samplers.append({"input": times, "output": b.add(rot, 5126, "VEC4"), "interpolation": "LINEAR"})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": j, "path": "rotation"}})
            if not sk.parent[nm]:
                tr = np.array([M[:3, 3] for M in mats], dtype=np.float32)
                samplers.append({"input": times, "output": b.add(tr, 5126, "VEC3"), "interpolation": "LINEAR"})
                channels.append({"sampler": len(samplers) - 1, "target": {"node": j, "path": "translation"}})
        animations.append({"name": name, "samplers": samplers, "channels": channels})
    gltf = {
        "asset": {"version": "2.0", "generator": "AI Living City"},
        "scene": 0, "scenes": [{"nodes": [root, mesh_node]}], "nodes": nodes,
        "meshes": [{"name": "corps", "primitives": [{"attributes": attrs, "indices": ind, "material": 0}]}],
        "materials": [material],
        "skins": [{"joints": list(range(len(names))), "skeleton": root,
                   "inverseBindMatrices": b.add(ibm.reshape(len(names), 16), 5126, "MAT4")}],
        "animations": animations,
        "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
        "buffers": [{"byteLength": 0}], "bufferViews": b.views, "accessors": b.accessors,
    }
    if images:
        gltf["images"], gltf["textures"] = images, textures
    while len(b.data) % 4:
        b.data.append(0)
    gltf["buffers"][0]["byteLength"] = len(b.data)
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    body = struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(b.data), 0x004E4942) + bytes(b.data)
    return struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body


def bundle_js(entry: str = "viewer.js") -> str:
    """Compile une page de tools/web (viewer.js ou city.js) et ses bibliothèques en un seul script.
    Installe les dépendances de tools/web/package-lock.json au premier lancement."""
    if not os.path.isdir(os.path.join(WEB_DIR, "node_modules", "@anthropic-ai", "sdk")):
        subprocess.run(["npm", "ci", "--no-audit", "--no-fund"], cwd=WEB_DIR, check=True)
    out = subprocess.run(["npx", "esbuild", entry, "--bundle", "--minify", "--format=iife", "--log-level=warning"],
                         cwd=WEB_DIR, check=True, capture_output=True, text=True)
    return out.stdout


PAGES = {"viewer": ("viewer.html", "viewer.js"), "city": ("city.html", "city.js")}


def write_html(glb: bytes, out_path: str, info: dict, js: str | None = None, page_kind: str = "viewer") -> int:
    template, entry = PAGES[page_kind]
    with open(os.path.join(WEB_DIR, template), encoding="utf-8") as f:
        page = f.read()
    js = (js or bundle_js(entry)).replace("</script", "<\\/script")
    page = page.replace("/*INFO*/null", json.dumps(info, ensure_ascii=False))
    page = page.replace("/*GLB*/", base64.b64encode(glb).decode())
    page = page.replace("/*BUNDLE*/", js)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(page)
    return os.path.getsize(out_path)
