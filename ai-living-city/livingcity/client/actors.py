"""Personnages et véhicules en 3D (modèles procéduraux originaux, animation procédurale).

Humains : squelette articulé (bassin, torse, cou, tête, épaules, coudes,
hanches, genoux) en volumes lisses ; visage (yeux, sourcils, nez, bouche,
oreilles), coiffures, barbes, lunettes, tenues (manches courtes/longues, veste,
jupe, uniforme). Postures : marche, course, jogging, assis, couché, salut,
téléphone, dispute, travail, attente ; expressions selon l'émotion.
Niveau de détail : au-delà de 32 m, un modèle simplifié remplace le détaillé.
"""
from __future__ import annotations

import math
import random

from panda3d.core import NodePath, TextNode, TransparencyAttrib

from .geom import MeshBuilder

HAIR_STYLES = ["short", "short", "long", "bun", "curly", "bald", "ponytail", "crop"]
JACKETS = [(0.2, 0.22, 0.26), (0.35, 0.25, 0.15), (0.12, 0.14, 0.2), (0.45, 0.45, 0.42), (0.5, 0.15, 0.12)]
EMO_FACE = {   # (sourcils : angle, hauteur), bouche : (largeur, hauteur, courbure), inclinaison de la tête
    "joyeux": ((0, 0.004), (1.25, 0.8, 1), 4), "amusé": ((5, 0.004), (1.2, 1.2, 1), 3),
    "triste": ((-14, -0.002), (0.8, 0.6, -1), -14), "en colère": ((22, -0.006), (1.0, 0.6, -1), -3),
    "effrayé": ((-18, 0.01), (0.7, 1.6, 0), 2), "méfiant": ((12, -0.004), (0.8, 0.5, 0), -4),
    "surpris": ((-10, 0.012), (0.6, 1.8, 0), 4), "gêné": ((-8, 0.0), (0.7, 0.5, 0), -10),
}


def _shade(c, k):
    return tuple(max(0.0, min(1.0, x * k)) for x in c[:3])


class Overlay:
    """Nom et bulle de dialogue au-dessus d'un habitant (partagé par tous les modèles d'habitants).

    Attend self.root, self.label = None, self.bubble = None et self._bubble_text = "".
    """

    def set_label(self, text: str | None) -> None:
        if not text:
            if self.label:
                self.label.hide()
            return
        if not self.label:
            tn = TextNode("label")
            tn.setAlign(TextNode.ACenter)
            tn.setTextColor(1, 1, 1, 1)
            tn.setShadow(0.05, 0.05)
            tn.setShadowColor(0, 0, 0, 1)
            self.label = self.root.attachNewNode(tn)
            self.label.setZ(2.15)
            self.label.setScale(0.15)
            self.label.setBillboardPointEye()
            self.label.setLightOff()
            self.label.setShaderOff()
            self.label.setDepthOffset(1)
        tn = self.label.node()
        if tn.getText() != text:
            tn.setText(text)
        self.label.show()

    def set_bubble(self, text: str) -> None:
        if text == self._bubble_text:
            return
        self._bubble_text = text
        if not text:
            if self.bubble:
                self.bubble.hide()
            return
        if not self.bubble:
            tn = TextNode("bubble")
            tn.setAlign(TextNode.ACenter)
            tn.setTextColor(0.05, 0.05, 0.08, 1)
            tn.setCardColor(1, 1, 0.96, 0.92)
            tn.setCardAsMargin(0.4, 0.4, 0.25, 0.25)
            tn.setCardDecal(True)
            tn.setWordwrap(14)
            self.bubble = self.root.attachNewNode(tn)
            self.bubble.setZ(2.5)
            self.bubble.setScale(0.15)
            self.bubble.setBillboardPointEye()
            self.bubble.setLightOff()
            self.bubble.setShaderOff()
            self.bubble.setTransparency(TransparencyAttrib.MAlpha)
            self.bubble.setBin("fixed", 10)
            self.bubble.setDepthTest(False)
            self.bubble.setDepthWrite(False)
        self.bubble.node().setText(text)
        self.bubble.show()


class HumanView(Overlay):
    """Humanoïde articulé détaillé avec postures et expressions."""

    def __init__(self, parent: NodePath, app: dict, name: str = "", seed: int | str = 0):
        rng = random.Random(f"{name}:{seed}")
        self.app = app
        h = app.get("height", 1.75)
        build = app.get("build", 1.0)
        self.scale = h / 1.75
        female = app.get("gender") == "f" or (app.get("long_hair") and app.get("gender") is None)
        self.root = parent.attachNewNode("human")
        self.body = self.root.attachNewNode("body")
        self.body.setScale(self.scale)
        skin = app.get("skin", (0.9, 0.75, 0.6))
        hair = app.get("hair", (0.1, 0.1, 0.1))
        shirt = app.get("shirt", (0.5, 0.5, 0.5))
        pants = app.get("pants", (0.2, 0.2, 0.3))
        uniform = app.get("uniform", False)
        if uniform:
            shirt, pants = (0.16, 0.22, 0.42), (0.1, 0.12, 0.22)
        style = app.get("hair_style") or ("long" if app.get("long_hair") else rng.choice(HAIR_STYLES if female else
                                                                                         ["short", "short", "crop", "bald", "curly", "short"]))
        if female and style == "bald":
            style = "bun"
        long_sleeves = uniform or rng.random() < 0.55
        jacket = None if uniform or app.get("player") else (rng.choice(JACKETS) if rng.random() < 0.3 else None)
        skirt = female and not uniform and rng.random() < 0.3
        beard = (not female) and rng.random() < 0.3 and style != "bald" or (not female and style == "bald" and rng.random() < 0.5)
        glasses = rng.random() < 0.18
        shoes = rng.choice([(0.1, 0.08, 0.07), (0.85, 0.85, 0.85), (0.3, 0.2, 0.12), (0.12, 0.12, 0.15)])
        b = build
        hw = 0.165 * b if not female else 0.15 * b      # demi-largeur d'épaules
        # ------------------------------------------------------------ bassin
        self.pelvis = self.body.attachNewNode("pelvis")
        self.pelvis.setZ(0.95)
        mb = MeshBuilder("pelvis")
        mb.ellipsoid(0, 0.005, -0.01, 0.145 * b, 0.088 * b, 0.1, pants, 12, 6)
        if skirt:
            mb.cylinder((0, 0, 0.02), (0, 0, -0.42), 0.15 * b, 0.27 * b, pants, 14, caps=False, sy=0.75)
        mb.node().reparentTo(self.pelvis)
        # ------------------------------------------------------------ torse
        self.torso = self.pelvis.attachNewNode("torso")
        self.torso.setZ(0.03)
        mb = MeshBuilder("torso")
        top = jacket or shirt
        mb.cylinder((0, 0, -0.02), (0, 0, 0.3), 0.15 * b, (0.175 if not female else 0.16) * b, shirt, 14, caps=False, sy=0.62)
        mb.ellipsoid(0, 0, 0.34, hw + 0.02, 0.1 * b, 0.12, shirt, 14, 7)
        if female:
            mb.ellipsoid(0, -0.06 * b, 0.27, 0.12 * b, 0.05, 0.07, top, 12, 6)
        if jacket:                 # veste fermée sur un t-shirt visible au col
            mb.cylinder((0, 0, -0.07), (0, 0, 0.3), 0.158 * b, (0.183 if not female else 0.168) * b, jacket, 14, caps=False, sy=0.64)
            mb.ellipsoid(0, 0, 0.34, hw + 0.03, 0.108 * b, 0.125, jacket, 14, 7)
            mb.ellipsoid(0, -0.075 * b, 0.36, 0.05, 0.035, 0.06, shirt, 8, 4)
        if uniform:
            mb.box(0.06, -0.11 * b, 0.25, 0.11, -0.1 * b, 0.31, (0.95, 0.8, 0.2))             # insigne
            mb.box(-0.15 * b, -0.1 * b, -0.04, 0.15 * b, 0.09 * b, 0.02, (0.06, 0.06, 0.06))  # ceinturon
            mb.box(-0.15 * b, -0.104 * b, 0.12, 0.15 * b, -0.1 * b, 0.15, (0.85, 0.85, 0.9))  # bande
        mb.node().reparentTo(self.torso)
        # ------------------------------------------------------------ cou et tête
        neck = MeshBuilder("neck")
        neck.cylinder((0, 0, 0.4), (0, 0, 0.52), 0.05, 0.048, skin, 8, caps=False)
        neck.node().reparentTo(self.torso)
        self.head = self.torso.attachNewNode("head")
        self.head.setZ(0.52)
        self.face = self._build_head(skin, hair, style, beard, glasses, uniform, female, rng)
        # ------------------------------------------------------------ bras
        self.arms, self.elbows = [], []
        sleeve = jacket or shirt
        for side in (-1, 1):
            sh = self.torso.attachNewNode("shoulder")
            sh.setPos(side * (hw + 0.03), 0, 0.33)
            m = MeshBuilder("upperarm")
            m.capsule((0, 0, 0), (0, 0, -0.27), 0.052 * b, 0.043 * b, sleeve, 9)
            m.node().reparentTo(sh)
            el = sh.attachNewNode("elbow")
            el.setZ(-0.27)
            m = MeshBuilder("forearm")
            fore = sleeve if (long_sleeves or jacket) else skin
            m.capsule((0, 0, 0), (0, 0, -0.24), 0.042 * b, 0.034 * b, fore, 9)
            if fore is not skin:
                m.capsule((0, 0, -0.22), (0, 0, -0.245), 0.032, 0.03, skin, 8)
            m.ellipsoid(0, -0.005, -0.3, 0.038, 0.022, 0.06, skin, 9, 5)                         # main
            m.ellipsoid(side * -0.025, -0.012, -0.27, 0.014, 0.014, 0.035, skin, 6, 4)          # pouce
            m.node().reparentTo(el)
            self.arms.append(sh)
            self.elbows.append(el)
        # ------------------------------------------------------------ jambes
        self.legs, self.knees = [], []
        for side in (-1, 1):
            hip = self.pelvis.attachNewNode("hip")
            hip.setPos(side * 0.085 * b, 0, -0.03)
            m = MeshBuilder("thigh")
            m.capsule((0, 0, 0), (0, 0, -0.43), 0.075 * b, 0.055 * b, pants if not skirt else skin, 10)
            m.node().reparentTo(hip)
            kn = hip.attachNewNode("knee")
            kn.setZ(-0.43)
            m = MeshBuilder("shin")
            m.capsule((0, 0, 0), (0, 0, -0.41), 0.054 * b, 0.04 * b, pants if not skirt else skin, 10)
            m.ellipsoid(0, -0.05, -0.46, 0.055, 0.13, 0.05, shoes, 10, 5, z_min=-0.2)
            m.box(-0.055, -0.17, -0.5, 0.055, 0.08, -0.47, _shade(shoes, 0.5))                   # semelle
            m.node().reparentTo(kn)
            self.legs.append(hip)
            self.knees.append(kn)
        for part in [self.pelvis, self.torso, self.head] + self.arms + self.elbows + self.legs + self.knees:
            for ch in part.getChildren():
                if ch.node().isGeomNode():
                    ch.flattenStrong()
        # ------------------------------------------------------------ niveau de détail réduit
        self.low = self.root.attachNewNode("low")
        lm = MeshBuilder("low")
        s = 1.0
        lm.capsule((-0.085 * b, 0, 0.1), (-0.085 * b, 0, 0.9), 0.06, 0.07, pants, 5)
        lm.capsule((0.085 * b, 0, 0.1), (0.085 * b, 0, 0.9), 0.06, 0.07, pants, 5)
        lm.cylinder((0, 0, 0.9), (0, 0, 1.42), 0.15 * b, 0.17 * b, top, 6, sy=0.62)
        lm.capsule((-hw - 0.03, 0, 1.38), (-hw - 0.04, 0, 0.9), 0.045, 0.04, sleeve, 5)
        lm.capsule((hw + 0.03, 0, 1.38), (hw + 0.04, 0, 0.9), 0.045, 0.04, sleeve, 5)
        lm.ellipsoid(0, 0, 1.6, 0.1, 0.11, 0.125, skin, 6, 4)
        if style != "bald":
            lm.ellipsoid(0, 0.01, 1.64, 0.108, 0.118, 0.11, hair, 6, 3, z_min=-0.1)
        ln = lm.node()
        ln.reparentTo(self.low)
        ln.setScale(self.scale * s)
        ln.flattenStrong()
        self.low.hide()
        self.lod_far = False
        self.phase = rng.uniform(0, 6)
        self.pose = ""
        self.emotion = "neutre"
        self.label: NodePath | None = None
        self.bubble: NodePath | None = None
        self._bubble_text = ""
        self.name = name
        self.hit_timer = 0.0

    # ------------------------------------------------------------------ tête
    def _build_head(self, skin, hair, style, beard, glasses, uniform, female, rng):
        hd = self.head
        m = MeshBuilder("head")
        m.ellipsoid(0, 0, 0.11, 0.092, 0.105, 0.122, skin, 16, 10)                 # crâne
        m.ellipsoid(0, -0.03, 0.045, 0.07, 0.07, 0.06, skin, 12, 6)                # mâchoire
        m.ellipsoid(0, -0.104, 0.1, 0.016, 0.022, 0.03, _shade(skin, 0.95), 8, 5)  # nez
        for sx in (-1, 1):
            m.ellipsoid(sx * 0.092, 0.0, 0.1, 0.014, 0.025, 0.032, _shade(skin, 0.92), 8, 5)   # oreilles
            m.ellipsoid(sx * 0.036, -0.086, 0.13, 0.019, 0.012, 0.012, (0.96, 0.96, 0.94), 8, 4)  # blanc de l'œil
            iris = rng.choice([(0.25, 0.15, 0.08), (0.2, 0.35, 0.55), (0.25, 0.4, 0.25), (0.12, 0.08, 0.05)])
            m.ellipsoid(sx * 0.036, -0.096, 0.13, 0.009, 0.004, 0.009, iris, 6, 3)
        hair_c = hair
        if style in ("short", "crop", "curly", "long", "bun", "ponytail"):
            m.ellipsoid(0, 0.004, 0.122, 0.099, 0.112, 0.13 if style != "crop" else 0.125, hair_c, 16, 10,
                        z_min=0.42 if style != "crop" else 0.55)                    # dessus du crâne
            if style != "crop":
                m.ellipsoid(0, 0.03, 0.1, 0.098, 0.088, 0.125, hair_c, 14, 8)       # arrière et côtés
                m.ellipsoid(0, -0.07, 0.205, 0.075, 0.04, 0.03, hair_c, 10, 5)      # frange
        if style == "curly":
            for i in range(14):
                a = i / 14 * 2 * math.pi
                m.ellipsoid(math.cos(a) * 0.09, math.sin(a) * 0.095 + 0.01, 0.19 + (i % 3) * 0.02, 0.04, 0.04, 0.04, hair_c, 7, 4)
        if style == "long":
            m.ellipsoid(0, 0.05, 0.02, 0.105, 0.07, 0.2, hair_c, 12, 7)
        if style == "bun":
            m.ellipsoid(0, 0.1, 0.2, 0.05, 0.05, 0.05, hair_c, 10, 5)
        if style == "ponytail":
            m.capsule((0, 0.11, 0.14), (0, 0.15, -0.06), 0.035, 0.02, hair_c, 8)
        if beard:
            m.ellipsoid(0, -0.045, 0.035, 0.078, 0.07, 0.065, hair_c, 12, 6, z_min=-1.0)
            m.ellipsoid(0, -0.093, 0.075, 0.035, 0.01, 0.008, hair_c, 8, 3)         # moustache
        if glasses:
            for sx in (-1, 1):
                m.box(sx * 0.036 - 0.024, -0.112, 0.118, sx * 0.036 + 0.024, -0.108, 0.142, (0.08, 0.08, 0.08))
                m.box(sx * 0.036 - 0.02, -0.114, 0.122, sx * 0.036 + 0.02, -0.111, 0.138, (0.6, 0.7, 0.8))
            m.box(-0.012, -0.112, 0.13, 0.012, -0.108, 0.134, (0.08, 0.08, 0.08))
        if uniform:
            m.cylinder((0, 0.005, 0.18), (0, 0.005, 0.26), 0.1, 0.105, (0.08, 0.1, 0.2), 14)
            m.box(-0.08, -0.17, 0.18, 0.08, -0.05, 0.195, (0.04, 0.04, 0.05))
            m.box(-0.015, -0.106, 0.215, 0.015, -0.1, 0.245, (0.95, 0.8, 0.2))
        node = m.node()
        node.reparentTo(hd)
        node.flattenStrong()
        # parties mobiles : sourcils et bouche (expressions)
        face = {}
        brows = []
        for sx in (-1, 1):
            br = hd.attachNewNode("brow")
            br.setPos(sx * 0.036, -0.097, 0.158)
            bm = MeshBuilder("brow")
            bm.box(-0.022, -0.004, -0.004, 0.022, 0.004, 0.004, _shade(hair, 0.8))
            bm.node().reparentTo(br)
            brows.append((br, sx))
        mouth = hd.attachNewNode("mouth")
        mouth.setPos(0, -0.093, 0.062)
        mm = MeshBuilder("mouth")
        mm.ellipsoid(0, 0, 0, 0.024, 0.006, 0.006, (0.55, 0.22, 0.22) if female else (0.45, 0.25, 0.22), 10, 4)
        mm.node().reparentTo(mouth)
        face["brows"] = brows
        face["mouth"] = mouth
        return face

    # ------------------------------------------------------------------ animation
    def set_lod(self, far: bool) -> None:
        if far == self.lod_far:
            return
        self.lod_far = far
        if far:
            self.body.hide()
            self.low.show()
        else:
            self.low.hide()
            self.body.show()

    def set_emotion(self, emotion: str) -> None:
        if emotion == self.emotion:
            return
        self.emotion = emotion
        (bang, bz), (mw, mh, curve), _tilt = EMO_FACE.get(emotion, ((0, 0), (1, 1, 0), 0))
        for br, sx in self.face["brows"]:
            br.setR(-sx * bang)
            br.setZ(0.158 + bz)
        mo = self.face["mouth"]
        mo.setScale(mw, 1, mh)
        mo.setZ(0.062 + 0.006 * curve)

    def animate(self, dt: float, speed: float, talking: bool = False, pose: str = "") -> None:
        """speed en m/s ; pose : '', sit, lie, wave, phone, argue, work, jog, wait, injured, run, hit."""
        self.phase += dt
        ph = self.phase
        L, R = 0, 1
        arms, elbows, legs, knees = self.arms, self.elbows, self.legs, self.knees
        self.pelvis.setPosHpr(0, 0, 0.95, 0, 0, 0)
        self.body.setHpr(0, 0, 0)
        self.body.setPos(0, 0, 0)
        self.torso.setHpr(0, 0, 0)
        tilt = EMO_FACE.get(self.emotion, ((0, 0), (1, 1, 0), 0))[2]
        self.head.setHpr(0, tilt, 0)
        for el in elbows:
            el.setHpr(0, 0, 0)
        for k in knees:
            k.setHpr(0, 0, 0)
        for a in arms:
            a.setHpr(0, 0, 0)
        for lg in legs:
            lg.setHpr(0, 0, 0)
        moving = speed > 0.05 and pose not in ("sit", "lie", "injured")
        if moving:
            self.phase += dt * speed * 2.6
            ph = self.phase
            run = speed > 3.0 or pose in ("jog", "run")
            amp = min(1.0, 0.45 + speed * 0.12)
            sw = math.sin(ph)
            stride = 38 if run else 28
            legs[L].setP(sw * stride * amp)
            legs[R].setP(-sw * stride * amp)
            knees[L].setP(-max(0.0, -math.cos(ph)) * (75 if run else 45) * amp - 5)
            knees[R].setP(-max(0.0, math.cos(ph)) * (75 if run else 45) * amp - 5)
            arms[L].setP(-sw * (40 if run else 26) * amp)
            arms[R].setP(sw * (40 if run else 26) * amp)
            for a, s in ((arms[L], 1), (arms[R], -1)):
                a.setR(s * 6)
            for el in elbows:
                el.setP(-(85 if run else 18))
            bob = abs(math.cos(ph)) * (0.05 if run else 0.025) * amp
            self.body.setZ(bob)
            self.torso.setP(-8 if run else -2)
            self.torso.setH(sw * 6)
            if talking:
                self.head.setH(math.sin(ph * 0.7) * 10)
            return
        breathe = math.sin(ph * 1.7)
        self.torso.setP(breathe * 0.8)
        for a, s in ((arms[L], 1), (arms[R], -1)):
            a.setR(s * 4)
        for el in elbows:
            el.setP(-8)
        if pose in ("sit",):
            self.pelvis.setZ(0.5)
            for lg in legs:
                lg.setP(-88)
            for k in knees:
                k.setP(90)
            for el in elbows:
                el.setP(-55)
            for a in arms:
                a.setP(-20)
            if talking:
                elbows[R].setP(-70 + math.sin(ph * 5) * 20)
            self.head.setH(math.sin(ph * 0.3) * 8)
            return
        if pose in ("lie", "injured"):
            self.body.setP(-90 if pose == "lie" else 90)
            self.body.setZ(0.62 if pose == "lie" else 0.12)
            self.body.setY(0.9 if pose == "lie" else -0.9)
            for k in knees:
                k.setP(8)
            return
        if pose == "wave" or (pose == "hit"):
            arms[R].setR(-150 if pose == "wave" else 0)
            arms[R].setP(0 if pose == "wave" else -85)
            elbows[R].setR(math.sin(ph * 9) * 25 if pose == "wave" else 0)
            return
        if pose == "phone":
            arms[R].setP(-35)
            arms[R].setR(-25)
            elbows[R].setP(-140)
            self.head.setR(-6)
            self.head.setH(math.sin(ph * 0.4) * 15)
            return
        if pose == "argue":
            k = math.sin(ph * 4.5)
            arms[R].setP(-50 - k * 25)
            arms[L].setP(-30 + k * 20)
            elbows[R].setP(-60)
            elbows[L].setP(-70 - k * 20)
            self.torso.setP(-6 - k * 3)
            self.head.setH(math.sin(ph * 6) * 12)
            return
        if pose == "work":
            k = math.sin(ph * 3)
            for a in arms:
                a.setP(-35)
            elbows[L].setP(-60 + k * 15)
            elbows[R].setP(-60 - k * 15)
            self.head.setP(-12)
            return
        if talking:
            k = math.sin(ph * 4.2)
            arms[R].setP(-25 - k * 15)
            elbows[R].setP(-60 + k * 25)
            arms[L].setP(-5 + math.sin(ph * 2.1) * 8)
            self.head.setH(math.sin(ph * 1.3) * 8)
            self.head.setP(tilt + math.sin(ph * 3.1) * 4)
            return
        # attente : léger transfert de poids, regard qui balaye
        sway = math.sin(ph * 0.6)
        self.pelvis.setR(sway * 1.5)
        legs[L].setR(-sway * 2)
        legs[R].setR(-sway * 2)
        self.head.setH(math.sin(ph * 0.23) * 20 if pose == "wait" else math.sin(ph * 0.31) * 9)
        if pose == "wait":
            arms[L].setP(10)
            arms[R].setP(10)

    def destroy(self) -> None:
        self.root.removeNode()


# ====================================================================== véhicules
# Profils latéraux (x le long de la voiture, z en hauteur) : carrosserie basse et habitacle.
CAR_SPECS = {
    "sedan": dict(L=4.5, W=1.82, wheel=0.33, body=[(-2.25, 0.32), (2.2, 0.32), (2.28, 0.62), (2.1, 0.82), (0.95, 0.92), (-1.75, 0.96), (-2.25, 0.86)],
                  cabin=[(0.95, 0.92), (0.25, 1.4), (-1.05, 1.42), (-1.75, 0.96)]),
    "hatch": dict(L=3.9, W=1.75, wheel=0.31, body=[(-1.95, 0.32), (1.9, 0.32), (1.98, 0.6), (1.8, 0.8), (0.8, 0.9), (-1.9, 0.95), (-1.97, 0.7)],
                  cabin=[(0.8, 0.9), (0.15, 1.42), (-1.55, 1.44), (-1.9, 0.95)]),
    "suv": dict(L=4.7, W=1.95, wheel=0.4, body=[(-2.35, 0.42), (2.3, 0.42), (2.38, 0.8), (2.2, 1.05), (1.05, 1.12), (-2.3, 1.15), (-2.36, 0.9)],
                cabin=[(1.05, 1.12), (0.45, 1.75), (-2.1, 1.78), (-2.3, 1.15)]),
    "van": dict(L=5.2, W=2.0, wheel=0.36, body=[(-2.6, 0.38), (2.55, 0.38), (2.62, 0.8), (2.45, 1.05), (1.7, 1.15), (-2.6, 1.15)],
                cabin=[(1.7, 1.15), (1.05, 2.15), (-2.6, 2.2), (-2.6, 1.15)], cargo=True),
    "taxi": None, "police": None,
}
CAR_SPECS["taxi"] = dict(CAR_SPECS["sedan"])
CAR_SPECS["police"] = dict(CAR_SPECS["sedan"])


class CarView:
    def __init__(self, parent: NodePath, color, police: bool = False, model: str = "sedan"):
        if police:
            model = "police"
        spec = CAR_SPECS.get(model) or CAR_SPECS["sedan"]
        self.model = model
        self.root = parent.attachNewNode("car")
        L, W, wr = spec["L"], spec["W"], spec["wheel"]
        hw = W / 2
        glass = (0.12, 0.16, 0.22)
        dark = (0.07, 0.07, 0.08)
        chrome = (0.7, 0.72, 0.75)
        body_col = (0.95, 0.95, 0.97) if police else color
        mb = MeshBuilder("carbody")
        mb.prism_x(spec["body"], -hw, hw, body_col)
        cab = MeshBuilder("cabin")
        inset = 0.1
        cab.prism_x(spec["cabin"], -hw + inset, hw - inset, glass if not spec.get("cargo") else body_col)
        if spec.get("cargo"):     # fourgon : vitres à l'avant seulement
            (x0, z0), (x1, z1) = spec["cabin"][0], spec["cabin"][1]
            cab.prism_x([(x0 + 0.02, z0 + 0.02), (x1 + 0.02, z1 - 0.05), (x1 - 0.55, z1 - 0.05), (x1 - 0.55, z0 + 0.02)],
                        -hw + inset - 0.01, hw - inset + 0.01, glass)
        else:                     # montants et toit couleur carrosserie
            pts = spec["cabin"]
            top = [(pts[1][0] - 0.05, pts[1][1]), (pts[2][0] + 0.05, pts[2][1])]
            cab.box(top[1][0], -hw + inset + 0.02, top[0][1] - 0.02, top[0][0], hw - inset - 0.02, top[0][1] + 0.03, body_col)
            midx = (pts[0][0] + pts[3][0]) / 2
            for y0 in (-hw + inset - 0.01, hw - inset - 0.03):
                cab.box(midx - 0.06, y0, pts[0][1], midx + 0.06, y0 + 0.04, top[0][1], body_col)
        if police:   # bande et lettrage bleu
            mb.box(-L / 2 + 0.2, -hw - 0.005, 0.55, L / 2 - 0.3, hw + 0.005, 0.68, (0.1, 0.2, 0.6))
        if model == "taxi":
            mb.box(-0.35, -0.25, spec["cabin"][1][1] + 0.02, 0.25, 0.25, spec["cabin"][1][1] + 0.22, (1, 0.85, 0.1))
            for k in range(6):
                mb.box(-L / 2 + 0.6 + k * 0.5, -hw - 0.006, 0.7, -L / 2 + 0.85 + k * 0.5, hw + 0.006, 0.78, dark)
        # pare-chocs, calandre, rétroviseurs, poignées
        front = max(x for x, _ in spec["body"])
        back = min(x for x, _ in spec["body"])
        mb.box(front - 0.05, -hw + 0.05, 0.3, front + 0.06, hw - 0.05, 0.45, dark)
        mb.box(back - 0.06, -hw + 0.05, 0.3, back + 0.05, hw - 0.05, 0.45, dark)
        mb.box(front - 0.02, -0.45, 0.48, front + 0.03, 0.45, 0.62, _shade(dark, 2))
        for sy in (-1, 1):
            mx = spec["cabin"][0][0] - 0.1
            mb.box(mx - 0.08, sy * (hw + 0.13) - 0.06, 0.95, mx + 0.08, sy * (hw + 0.13) + 0.06, 1.05, body_col)
            for hx in (0.2, -0.8):
                mb.box(hx - 0.1, sy * (hw + 0.012) - 0.01, 0.78, hx + 0.1, sy * (hw + 0.012) + 0.01, 0.81, chrome)
        bn = mb.node()
        bn.reparentTo(self.root)
        cn = cab.node()
        cn.reparentTo(self.root)
        # roues (tournent)
        self.wheels = []
        wb = L / 2 - 0.85
        for fx in (-wb, wb):
            for sy in (-1, 1):
                pivot = self.root.attachNewNode("wheel")
                pivot.setPos(fx, sy * (hw - 0.12), wr)
                w = MeshBuilder("wheel")
                w.cylinder((0, -0.12, 0), (0, 0.12, 0), wr, wr, dark, 16)
                w.cylinder((0, sy * 0.125, 0), (0, sy * 0.128, 0), wr * 0.62, wr * 0.62, chrome, 10)
                for k in range(5):    # rayons
                    a = k / 5 * 2 * math.pi
                    w.box(math.cos(a) * wr * 0.3 - 0.03, sy * 0.126 - 0.004, math.sin(a) * wr * 0.3 - 0.03,
                          math.cos(a) * wr * 0.3 + 0.03, sy * 0.13 + 0.004, math.sin(a) * wr * 0.3 + 0.03, _shade(chrome, 0.6))
                wn = w.node()
                wn.reparentTo(pivot)
                wn.flattenStrong()
                self.wheels.append(pivot)
        # feux (émissifs)
        lights = MeshBuilder("lights")
        zf = 0.68 if model != "van" else 0.8
        for sy in (-1, 1):
            lights.ellipsoid(front + 0.01, sy * (hw - 0.3), zf, 0.04, 0.18, 0.07, (1, 0.97, 0.85), 8, 4)
        self.head = lights.node()
        self.head.reparentTo(self.root)
        self.head.setLightOff()
        tail = MeshBuilder("tail")
        for sy in (-1, 1):
            tail.box(back - 0.03, sy * (hw - 0.38) - 0.14, 0.62, back + 0.02, sy * (hw - 0.38) + 0.14, 0.78, (0.85, 0.05, 0.05))
        self.tail = tail.node()
        self.tail.reparentTo(self.root)
        self.tail.setLightOff()
        self.siren_nodes = []
        if police:
            z = spec["cabin"][1][1] + 0.03
            for sy, col in ((-1, (0.1, 0.25, 1.0)), (1, (1.0, 0.1, 0.1))):
                s = MeshBuilder("siren")
                s.box(-0.18, sy * 0.05, z, 0.18, sy * 0.55, z + 0.14, col)
                sn = s.node()
                sn.reparentTo(self.root)
                sn.setLightOff()
                self.siren_nodes.append(sn)
        bn.flattenStrong()
        cn.flattenStrong()
        self.spin = 0.0
        self.t = random.random() * 10

    def set(self, x, y, heading):
        self.root.setPos(x, y, 0)
        self.root.setH(math.degrees(heading))

    def update(self, dt: float, speed: float, night: float, siren: bool = False, braking: bool = False) -> None:
        self.t += dt
        self.spin = (self.spin + math.degrees(speed * dt / 0.33)) % 360
        for w in self.wheels:
            w.setR(self.spin)
        g = 1.0 + 2.5 * night
        self.head.setColorScale(g, g, g, 1)
        t = 1.0 + (1.5 if braking else 0) + 1.2 * night
        self.tail.setColorScale(t, t, t, 1)
        if self.siren_nodes:
            on = siren and int(self.t * 6) % 2 == 0
            for i, sn in enumerate(self.siren_nodes):
                lit = (on if i == 0 else not on) if siren else False
                k = 2.6 if lit else 0.35
                sn.setColorScale(k, k, k, 1)

    def destroy(self):
        self.root.removeNode()
