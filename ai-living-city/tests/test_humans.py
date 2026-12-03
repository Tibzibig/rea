"""Habitants réalistes (MakeHuman) : squelette, animations, expressions et intégration au jeu.

Trois niveaux :
- logique pure (toujours exécutée) ;
- squelette et animations calculés (sources MakeHuman requises : humans/_sources ou $LIVINGCITY_MH_SOURCES) ;
- modèles construits par tools/build_humans.py (humans/ ou $LIVINGCITY_HUMANS) et démonstration en ville.
"""
import json
import math
import os
import shutil
import subprocess
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from livingcity.client import human3d  # noqa: E402
from livingcity.client.actors import EMO_FACE  # noqa: E402
from tools.humans import anims, mh  # noqa: E402


def _sources():
    base = os.environ.get("LIVINGCITY_MH_SOURCES") or os.path.join(human3d.humans_dir(), "_sources")
    core = os.path.join(base, "makehuman", "makehuman", "data")
    assets = os.path.join(base, "assets")
    if not os.path.exists(os.path.join(core, "rigs", "default.mhskel")):
        return None
    from tools.humans import assemble
    return assemble.Sources(core, assets)


SRC = _sources()
needs_sources = pytest.mark.skipif(SRC is None, reason="sources MakeHuman absentes (python tools/build_humans.py)")
MODELS = human3d.available_models()
needs_models = pytest.mark.skipif("proto_f" not in MODELS, reason="modèles non construits (python tools/build_humans.py)")


# ---------------------------------------------------------------------- logique pure
def test_body_anim_choice_matches_game_poses():
    cs = anims.CYCLE_SPEED
    assert human3d.body_anim_for(1.35, False, "", cs) == ("walk", 1.0)
    assert human3d.body_anim_for(4.2, False, "", cs)[0] == "run"
    assert human3d.body_anim_for(2.0, False, "jog", cs)[0] == "run"
    assert human3d.body_anim_for(1.0, False, "sit", cs) == ("sit", 1.0)        # assis : pas de marche
    assert human3d.body_anim_for(0, True, "sit", cs)[0] == "sit_talk"
    assert human3d.body_anim_for(0, True, "", cs)[0] == "talk"
    for pose in ("lie", "injured", "wave", "phone", "argue", "work", "hit", "wait"):
        assert human3d.body_anim_for(0, False, pose, cs)[0] == pose
        assert pose in anims.BODY_ANIMS
    assert human3d.body_anim_for(0, False, "", cs)[0] == "idle"


def test_every_game_emotion_has_an_expression():
    assert set(EMO_FACE) | {"neutre"} == set(anims.EXPRESSIONS) == set(human3d.EMOTIONS)


# ---------------------------------------------------------------------- squelette et animations
@pytest.fixture(scope="module")
def rig():
    from tools.humans import assemble
    morph = mh.Morph(gender=0.0, age=mh.age_value(29), muscle=0.5, weight=0.45, height=0.55)
    return anims.Rig(assemble.skeleton_only(SRC, morph))


def _globals(rig, frame):
    g = {}
    for n in rig.sk.names:
        p = rig.sk.parent[n]
        M = frame.get(n, rig.L[n])
        g[n] = g[p] @ M if p else M
    return g


@needs_sources
def test_skeleton_and_face_units(rig):
    assert len(rig.sk.names) == 163
    # Chaque sommet visible du corps est rattaché au squelette (l'export normalise à 4 influences) ;
    # seuls les sommets « auxiliaires » de MakeHuman (ajustement des vêtements) n'ont pas de poids.
    from tools.humans import assemble
    base = assemble.base_mesh(SRC)
    body = {c[0] for i, f in enumerate(base.faces) if base.groups[i] == "body" for c in f}
    assert rig.sk.weights.shape == (19158, 163) and (rig.sk.weights[sorted(body)].sum(axis=1) > 0.5).all()
    assert {"jaw", "eye.L", "eye.R"} <= rig.face_set and "head" not in rig.face_set
    units = mh.load_face_units(SRC.poseunits)
    for weights in anims.EXPRESSIONS.values():
        assert set(weights) <= set(units)            # chaque expression n'utilise que des unités existantes


@needs_sources
def test_walk_alternates_feet_and_stays_on_ground(rig):
    frames, fps = anims.bake_body(rig, "walk")
    ground = anims._ground(rig, anims.Pose())
    lead = []
    for fr in frames:
        g = _globals(rig, fr)
        fl, fr_ = g["foot.L"][:3, 3], g["foot.R"][:3, 3]
        lead.append(fl[1] - fr_[1])                  # < 0 : pied gauche devant (le personnage regarde -Y)
        assert abs(anims.ground_height(rig, g) - ground) < 0.005                # à chaque image, un appui touche le sol
    assert min(lead) < -0.25 and max(lead) > 0.25    # les pieds se croisent : vraie foulée (> 50 cm)
    assert fps == anims.FPS and len(frames) == round(anims.BODY_ANIMS["walk"][1] * fps)


@needs_sources
def test_poses_put_hands_and_hips_where_expected(rig):
    rest_ground = anims._ground(rig, anims.Pose())
    head = rig.G["head"][:3, 3]
    hand = lambda g, s: g[f"finger3-1.{s}"][:3, 3]
    # Debout au repos : bras le long du corps (mains sous la taille, près des hanches).
    g = _globals(rig, anims.bake_body(rig, "idle")[0][0])
    for s, sign in (("L", 1), ("R", -1)):
        h = hand(g, s)
        assert h[2] < rig.G["spine04"][2, 3] and 0.12 < sign * h[0] < 0.35
    # Téléphone : main droite à l'oreille droite.
    g = _globals(rig, anims.bake_body(rig, "phone")[0][0])
    assert np.linalg.norm(hand(g, "R") - (g["head"][:3, 3] + [-0.075, 0, 0.06])) < 0.12
    # Salut : main droite au-dessus de la tête.
    g = _globals(rig, anims.bake_body(rig, "wave")[0][0])
    assert hand(g, "R")[2] > head[2] + 0.15
    # Assis : bassin à la hauteur du banc, cuisses horizontales.
    g = _globals(rig, anims.bake_body(rig, "sit")[0][0])
    assert abs(g["root"][2, 3] - rest_ground - anims.SIT_HIP_HEIGHT) < 0.01
    knee = g["lowerleg01.L"][:3, 3]
    assert abs(knee[2] - g["upperleg02.L"][2, 3]) < 0.1 and knee[1] < g["root"][1, 3] - 0.3
    # Couché : tout le corps près du sol.
    g = _globals(rig, anims.bake_body(rig, "lie")[0][0])
    assert g["head"][2, 3] - rest_ground < 0.35 and g["root"][2, 3] - rest_ground < 0.2


@needs_sources
def test_expressions_move_the_right_face_parts(rig):
    units = mh.load_face_units(SRC.poseunits)
    neutral = _globals(rig, anims.bake_face(rig, units, "neutre", False)[0][30])
    jaw0 = neutral["jaw"][:3, 1]

    def frame(emo, talk=False, i=30):
        return _globals(rig, anims.bake_face(rig, units, emo, talk)[0][i])
    # Surpris : la bouche s'ouvre (la mâchoire tourne).
    assert math.degrees(math.acos(np.clip(np.dot(frame("surpris")["jaw"][:3, 1], jaw0), -1, 1))) > 4
    # Parler : la mâchoire bouge au fil de la boucle.
    talk = anims.bake_face(rig, units, "neutre", True)[0]
    angles = [math.degrees(math.acos(np.clip(np.dot(_globals(rig, f)["jaw"][:3, 1], jaw0), -1, 1))) for f in talk[::6]]
    assert max(angles) - min(angles) > 3
    # Le visage n'anime que les os du visage ; le corps jamais.
    assert set(talk[0]) == rig.face_set
    assert not set(anims.bake_body(rig, "idle")[0][0]) & rig.face_set


# ---------------------------------------------------------------------- modèles construits
@needs_models
def test_built_model_round_trip_and_actor_interface():
    from panda3d.core import loadPrcFileData
    loadPrcFileData("", "window-type none\naudio-library-name null")
    from direct.showbase.ShowBase import ShowBase
    import builtins
    base = getattr(builtins, "base", None) or ShowBase()
    m = MODELS["proto_f"]
    assert m["license"].startswith("CC0") and set(m["files"]["body"]) == set(anims.BODY_ANIMS)
    assert len(m["files"]["face"]) == 2 * len(anims.EXPRESSIONS)
    v = human3d.HumanActor(base.render, m, "Test")
    assert len(v.actor.getJoints()) == 163
    assert 1.5 < m["height"] < 1.9
    v.set_emotion("joyeux")
    for _ in range(4):                                          # 0,4 s : le fondu depuis « idle » est fini
        v.animate(0.1, 1.35, talking=False, pose="")
    assert v.anim == "walk" and v._cur["face"] == "face:joyeux" and v._fade["body"] == []
    v.animate(0.1, 0.0, talking=True, pose="sit")
    assert v.anim == "sit_talk" and v._cur["face"] == "face:joyeux|talk"
    assert [a for a, _ in v._fade["body"]] == ["walk"]          # fondu enchaîné en cours
    for _ in range(5):
        v.animate(0.1, 0.0, talking=True, pose="sit")
    assert v._fade["body"] == [] and v._eff["body"] == 1.0
    v.arms[1].setP(-90)                                         # coup de poing du joueur
    v.animate(0.05, 0.0)
    assert v.anim == "hit"
    v.set_label("Test (travaille)")
    v.set_bubble("Bonjour !")
    v.set_lod(True)
    v.set_lod(False)
    v.destroy()


@needs_models
@pytest.mark.skipif(not os.environ.get("DISPLAY") and not shutil.which("xvfb-run"), reason="pas d'affichage")
def test_showcase_in_city(tmp_path):
    cmd = [sys.executable, os.path.join(ROOT, "tools", "showcase_humans.py"), str(tmp_path)]
    if not os.environ.get("DISPLAY"):
        cmd = ["xvfb-run", "-a", "-s", "-screen 0 1280x720x24"] + cmd
    # Les prototypes sont désactivés par défaut : on les active pour leur démonstration.
    env = dict(os.environ, LIVINGCITY_HUMANS_ENABLE="proto_f,proto_m")
    env.pop("LIVINGCITY_PROTO", None)
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=900, env=env)
    assert out.returncode == 0, out.stderr[-3000:]
    r = json.load(open(tmp_path / "report.json", encoding="utf-8"))
    assert r["checks"] == {"view_is_realistic": True, "male_is_realistic": True}
    a = r["anims"]
    for shot, anim in (("h02_debout_idle", "idle"), ("h03_marche", "walk"), ("h04_course", "run"), ("h05_assise_banc", "sit"),
                       ("h06_telephone", "phone"), ("h07_salut", "wave"), ("h08_dispute", "argue"), ("h09_parle", "talk"),
                       ("h10_blessee", "injured")):
        assert a[shot]["anim"] == anim, (shot, a[shot])
    assert a["h09_parle"]["face"].endswith("|talk")
    for emo in human3d.EMOTIONS:
        assert a[f"visage_{emo}"]["face"] == f"face:{emo}"
    for shot in r["shots"]:
        assert os.path.getsize(shot) > 20000
