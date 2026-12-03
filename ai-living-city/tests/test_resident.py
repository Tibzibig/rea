"""Premier habitant importé d'un FBX : conversion, squelette, animations, intégration à l'IA de la ville.

Niveaux :
- logique pure et simulation d'une journée (toujours exécutés) ;
- conversion du FBX ($LIVINGCITY_TEST_FBX : chemin du fichier .fbx du personnage) ;
- modèle construit par tools/import_character.py (humans/meshy_m) et démonstration en ville.
"""
import collections
import json
import math
import os
import shutil
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from livingcity.client import human3d  # noqa: E402
from livingcity.config import SimConfig  # noqa: E402
from livingcity.sim.world import WorldSim  # noqa: E402
from tools.humans import anims  # noqa: E402

FBX = os.environ.get("LIVINGCITY_TEST_FBX", "")
needs_fbx = pytest.mark.skipif(not os.path.exists(FBX), reason="FBX absent (définir LIVINGCITY_TEST_FBX)")
MODELS = human3d.available_models()
needs_model = pytest.mark.skipif("meshy_m" not in MODELS, reason="modèle non construit (python tools/import_character.py)")
MESHY = {"gender": "m", "default_enabled": True}
PROTOS = {"proto_f": {"gender": "f", "license": "CC0"}, "proto_m": {"gender": "m", "license": "CC0"}}


# ---------------------------------------------------------------------- attribution des modèles
def test_prototypes_are_kept_but_off_by_default():
    npcs = [SimpleNamespace(id=f"npc:{i}", gender=g, age=a)
            for i, (g, a) in enumerate((("m", 70), ("f", 30), ("m", 30), ("m", 33), ("f", 40)))]
    models = {"meshy_m": MESHY, **PROTOS}
    assert human3d.assign_models(npcs, models) == {"npc:2": "meshy_m"}           # un seul habitant
    both = human3d.assign_models(npcs, models, enable="proto_f,proto_m")
    assert both == {"npc:2": "meshy_m", "npc:1": "proto_f", "npc:3": "proto_m"}
    assert human3d.assign_models(npcs, models, forced="npc:4:proto_f") == {"npc:4": "proto_f"}
    assert human3d.assign_models(npcs, PROTOS) == {}


def test_turning_on_the_spot_picks_the_step_animation():
    # Logique de HumanActor._turning sans Panda3D : on simule la rotation de la racine.
    class Root:
        h = 0.0

        def getH(self):
            return self.h
    a = human3d.HumanActor.__new__(human3d.HumanActor)
    a.root, a._last_h, a._turn = Root(), None, ("", 0.0)
    a.manifest = {"files": {"body": {"turn_left": "", "turn_right": ""}}}
    assert a._turning(0.033, "idle") == "idle"
    a.root.h = 4.0                                     # 120°/s vers la gauche
    assert a._turning(0.033, "idle") == "turn_left"
    a.root.h = 0.0
    assert a._turning(0.033, "idle") == "turn_right"
    assert a._turning(0.033, "walk") == "walk"         # en marchant : pas de piétinement
    for _ in range(12):                                # immobile 0,4 s : retour au repos
        name = a._turning(0.033, "idle")
    assert name == "idle"


# ---------------------------------------------------------------------- une journée de sa vie
@pytest.fixture(scope="module")
def day():
    """Le même monde que le jeu (graine et population par défaut), 24 h de jeu, en suivant l'habitant
    qui reçoit le modèle importé."""
    w = WorldSim(SimConfig())
    p = w.add_player("Alex")
    nid = next(iter(human3d.assign_models(w.npcs, {"meshy_m": MESHY})))
    npc = w.by_id[nid]
    solids = w.city.solid_rects()
    acts, places, through_walls = collections.Counter(), set(), []
    start = w.clock.minutes
    while w.clock.minutes < start + 24 * 60:
        w.update(0.25)
        acts[npc.activity] += 1
        if npc.inside:
            places.add((npc.activity, npc.inside))
        elif any(x0 + 0.05 < npc.pos[0] < x1 - 0.05 and y0 + 0.05 < npc.pos[1] < y1 - 0.05
                 for x0, y0, x1, y1 in solids):
            through_walls.append(npc.pos)
    return w, p, npc, acts, places, through_walls


def test_resident_lives_a_full_day_with_the_existing_ai(day):
    w, p, npc, acts, places, through_walls = day
    assert npc.job_title and npc.home
    assert ("sleep", npc.home) in places                          # il dort chez lui
    assert ("work", npc.workplace) in places                      # il travaille sur son lieu de travail
    assert acts["eat"] > 0                                        # il mange
    assert acts["socialize"] + acts["talk"] > 0                   # il voit du monde
    assert not through_walls, through_walls[:5]                   # jamais à travers un bâtiment


def test_resident_talks_remembers_and_keeps_relations(day):
    w, p, npc, *_ = day
    if npc.inside:
        w._unseat(npc)
        npc.pos = w._outside_of(w.city.buildings[npc.inside])
        npc.inside = None
    npc.path, npc.activity, npc.until = [], "idle", w.clock.minutes + 60
    p.inside, p.pos = None, (npc.pos[0] + 1.0, npc.pos[1])
    w._recompute_tiers()
    r = w.command(p.id, "interact", npc_id=npc.id, action="gift")
    assert r["ok"] and w.relations.get(npc.id, p.id).affinity > 0
    assert npc.memory.about(p.id)
    assert npc.current_emotion(w.clock.minutes) in ("joyeux", "surpris")
    assert 0 <= npc.traits["extraversion"] <= 1                  # personnalité conservée


# ---------------------------------------------------------------------- conversion du FBX
@pytest.fixture(scope="module")
def rig():
    from tools.humans import fbx
    from tools.humans.character_import import skeleton_from_fbx
    ch = fbx.load(FBX)
    return ch, anims.Rig(skeleton_from_fbx(ch, 1.0), anims.HUMANOID24)


def _globals(rig, frame):
    g = {}
    for n in rig.sk.names:
        p = rig.sk.parent[n]
        M = frame.get(n, rig.L[n])
        g[n] = g[p] @ M if p else M
    return g


@needs_fbx
def test_fbx_skeleton_hierarchy_and_skin(rig):
    ch, r = rig
    assert len(ch.bones) == 24 and ch.parent["Hips"] is None
    chain, b = [], "LeftHand"
    while b:
        chain.append(b)
        b = ch.parent[b]
    assert chain == ["LeftHand", "LeftForeArm", "LeftArm", "LeftShoulder", "Spine", "Spine01", "Spine02", "Hips"]
    assert ch.parent["LeftToeBase"] == "LeftFoot" and ch.parent["Head"] == "neck"
    assert (ch.weights.sum(axis=1) > 0.99).all()                 # chaque sommet suit le squelette
    assert {"diffuse", "normal"} <= set(ch.textures)
    # Les sommets de chaque os entourent le segment de cet os (liaison maillage/squelette correcte).
    for bone, child in (("Head", "head_end"), ("LeftForeArm", "LeftHand"), ("RightLeg", "RightFoot"),
                        ("Spine01", "Spine")):
        k = ch.bones.index(bone)
        c = (ch.vertices * ch.weights[:, k:k + 1]).sum(0) / ch.weights[:, k].sum()
        a, b = ch.bind[bone][:3, 3], ch.bind[child][:3, 3]
        t = np.clip(np.dot(c - a, b - a) / np.dot(b - a, b - a), 0, 1)
        assert np.linalg.norm(c - (a + t * (b - a))) < 8, bone   # cm


@needs_fbx
def test_fbx_walk_run_and_turn(rig):
    _, r = rig
    ground = anims._ground(r, anims.Pose())
    for name, stride in (("walk", 0.25), ("run", 0.35)):
        frames, _ = anims.bake_body(r, name)
        lead = []
        for fr in frames:
            g = _globals(r, fr)
            lead.append(g["LeftFoot"][1, 3] - g["RightFoot"][1, 3])
            assert abs(anims.ground_height(r, g) - ground) < 0.005    # un pied au sol à chaque image
        assert min(lead) < -stride and max(lead) > stride, (name, min(lead), max(lead))
    for name, sign in (("turn_left", 1), ("turn_right", -1)):
        g = _globals(r, anims.bake_body(r, name)[0][0])
        fwd = g["Head"][:3, 2]                                    # z de la tête : vers l'avant (-Y) au repos
        yaw = math.degrees(math.atan2(-fwd[0], fwd[1]))
        assert sign * yaw > 5, (name, yaw)                        # le regard devance la rotation


@needs_fbx
def test_fbx_hand_and_body_targets(rig):
    _, r = rig
    ground = anims._ground(r, anims.Pose())
    top = r.sk.head["head_end"][2]
    hand = lambda g, s: g[f"{s}Hand"][:3, 3] + g[f"{s}Hand"][:3, 1] * 0.05
    g = _globals(r, anims.bake_body(r, "idle")[0][0])
    for s, sign in (("Left", 1), ("Right", -1)):                  # bras le long du corps
        h = hand(g, s)
        assert h[2] < r.G["Spine01"][2, 3] and 0.12 < sign * h[0] < 0.35
    g = _globals(r, anims.bake_body(r, "phone")[0][0])           # main droite à l'oreille droite
    assert np.linalg.norm(hand(g, "Right") - (g["Head"][:3, 3] + [-0.085, 0, 0.07])) < 0.08
    g = _globals(r, anims.bake_body(r, "wave")[0][0])            # main au-dessus de la tête, coude fléchi
    assert hand(g, "Right")[2] > top and g["RightForeArm"][2, 3] < top
    g = _globals(r, anims.bake_body(r, "sit")[0][0])
    assert abs(g["Hips"][2, 3] - ground - anims.SIT_HIP_HEIGHT) < 0.01
    g = _globals(r, anims.bake_body(r, "lie")[0][0])
    assert g["Head"][2, 3] - ground < 0.35


# ---------------------------------------------------------------------- modèle construit
@needs_model
def test_built_resident_model_and_actor():
    from panda3d.core import loadPrcFileData
    loadPrcFileData("", "window-type none\naudio-library-name null")
    from direct.showbase.ShowBase import ShowBase
    import builtins
    base = getattr(builtins, "base", None) or ShowBase()
    m = MODELS["meshy_m"]
    assert abs(m["height"] - 1.80) < 0.005 and m["default_enabled"] and m["face_joints"] == []
    assert set(m["files"]["body"]) == set(anims.BODY_ANIMS) | set(anims.EXTRA_ANIMS)
    assert os.path.getsize(os.path.join(m["dir"], "tex", "BakedMaterial_baseColor.png")) > 100000
    v = human3d.HumanActor(base.render, m, "Florian")
    assert not v.has_face and len(v.actor.getJoints()) == 24
    for _ in range(4):
        v.animate(0.1, 1.35)
    assert v.anim == "walk" and v._fade["body"] == []
    v.animate(0.1, 4.2)
    assert v.anim == "run"
    v.set_emotion("joyeux")
    v.animate(0.1, 0.0, talking=True)
    assert v.anim == "talk"
    v.set_lod(True)
    v.set_lod(False)
    v.set_label("Florian (travaille)")
    v.set_bubble("Bonjour !")
    v.destroy()


@needs_model
@pytest.mark.skipif(not os.environ.get("DISPLAY") and not shutil.which("xvfb-run"), reason="pas d'affichage")
def test_resident_in_city(tmp_path):
    cmd = [sys.executable, os.path.join(ROOT, "tools", "showcase_resident.py"), str(tmp_path)]
    if not os.environ.get("DISPLAY"):
        cmd = ["xvfb-run", "-a", "-s", "-screen 0 1280x720x24"] + cmd
    env = {k: v for k, v in os.environ.items() if k not in ("LIVINGCITY_PROTO", "LIVINGCITY_HUMANS_ENABLE")}
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=900, env=env)
    assert out.returncode == 0, out.stderr[-3000:]
    r = json.load(open(tmp_path / "report.json", encoding="utf-8"))
    assert all(r["checks"].values()), r["checks"]
    assert r["anims_seen_live"].get("walk", 0) > 100                # l'IA le fait marcher, l'animation suit
    assert r["turn_in_place"] == {"gauche": "turn_left", "gauche_apres": "idle",
                                  "droite": "turn_right", "droite_apres": "idle"}
    t = r["talk"]
    assert t["faces_player"] and t["anim"] == "talk" and t["affinity_after"] > t["affinity_before"]
    assert t["memories_about_player"]
    for shot in r["shots"]:
        assert os.path.getsize(shot) > 20000


# ---------------------------------------------------------------------- visionneuse web
def _glb(data: bytes):
    import struct
    assert data[:4] == b"glTF" and struct.unpack("<I", data[8:12])[0] == len(data)
    jl = struct.unpack("<I", data[12:16])[0]
    gltf = json.loads(data[20:20 + jl])
    binary = data[20 + jl + 8:]
    sizes = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
    types = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}

    def acc(i):
        a = gltf["accessors"][i]
        v = gltf["bufferViews"][a["bufferView"]]
        n = a["count"] * sizes[a["type"]]
        return np.frombuffer(binary, types[a["componentType"]], n, v["byteOffset"]).reshape(a["count"], -1)
    return gltf, acc


def _trs(t, q):
    x, y, z, w = q
    M = np.eye(4)
    M[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                 [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                 [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    M[:3, 3] = t
    return M


@needs_fbx
def test_web_viewer_glb_matches_the_game(tmp_path):
    """La page web montre le même squelette et les mêmes animations que le jeu."""
    from tools.humans import web_viewer
    from tools.humans.character_import import bake_all, prepare
    pr = prepare(FBX, str(tmp_path / "tex"), 1.80, 512)
    baked = bake_all(pr.sk)
    gltf, acc = _glb(web_viewer.build_glb(pr.sk, pr.part, pr.ground, baked, 512))
    names = [n["name"] for n in gltf["nodes"][:len(pr.sk.names)]]
    assert names == list(pr.sk.names) and len(gltf["animations"]) == len(baked) == 16
    pos = acc(gltf["meshes"][0]["primitives"][0]["attributes"]["POSITION"])
    assert abs(pos[:, 1].max() - pos[:, 1].min() - 1.80) < 0.005 and abs(pos[:, 1].min()) < 1e-4   # Y haut, pieds à 0
    assert pos[:, 2].max() > 0.1                                   # le nez est vers +Z (face à la caméra)
    C = web_viewer._C

    def globals_from(local):
        g = {}
        for j, n in enumerate(names):
            p = pr.sk.parent[n]
            g[n] = g[p] @ local[j] if p else local[j]
        return g
    rest = globals_from([_trs(nd["translation"], nd["rotation"]) for nd in gltf["nodes"][:len(names)]])
    ibm = acc(gltf["skins"][0]["inverseBindMatrices"])
    for j, n in enumerate(names):                                  # pose de repos = liaison de la peau
        assert np.allclose(rest[n] @ ibm[j].reshape(4, 4).T, np.eye(4), atol=1e-4)
    # Image 7 de la marche : les articulations sont exactement celles du jeu (converties en Y haut).
    anim = next(a for a in gltf["animations"] if a["name"] == "walk")
    frames, _ = baked["walk"]
    local = [_trs(gltf["nodes"][j]["translation"], gltf["nodes"][j]["rotation"]) for j in range(len(names))]
    for ch in anim["channels"]:
        j, path = ch["target"]["node"], ch["target"]["path"]
        val = acc(anim["samplers"][ch["sampler"]]["output"])[7]
        T = local[j]
        local[j] = _trs(val if path == "translation" else T[:3, 3], val if path == "rotation" else _quat_of(T))
    got = globals_from(local)
    from tools.humans import export
    rest_local = export.rest_locals(pr.sk, export.rest_globals(pr.sk))
    game = {}
    for n in names:
        p, M = pr.sk.parent[n], frames[7].get(n, rest_local[n])
        game[n] = game[p] @ M if p else M
    for n in ("LeftFoot", "RightHand", "Head"):
        want = C @ np.append(game[n][:3, 3] - [0, 0, pr.ground], 1)
        assert np.linalg.norm(got[n][:3, 3] - want[:3]) < 1e-4, n


def _quat_of(M):
    from tools.humans.web_viewer import _quat
    return _quat(M[:3, :3])
