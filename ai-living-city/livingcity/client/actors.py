"""Personnages et véhicules en 3D (modèles procéduraux originaux, animation procédurale)."""
from __future__ import annotations

import math

from panda3d.core import NodePath, TextNode, TransparencyAttrib

from .geom import MeshBuilder, box_node


class HumanView:
    """Humanoïde articulé en volumes simples, animé par balancement des membres."""

    def __init__(self, parent: NodePath, app: dict, name: str = ""):
        h = app.get("height", 1.75)
        build = app.get("build", 1.0)
        s = h / 1.75
        self.root = parent.attachNewNode("human")
        self.body = self.root.attachNewNode("body")
        self.body.setScale(s)
        shirt = app.get("shirt", (0.5, 0.5, 0.5))
        pants = app.get("pants", (0.2, 0.2, 0.3))
        skin = app.get("skin", (0.9, 0.75, 0.6))
        hair = app.get("hair", (0.1, 0.1, 0.1))
        if app.get("uniform"):
            shirt, pants = (0.12, 0.17, 0.35), (0.1, 0.12, 0.22)
        if app.get("player"):
            shirt = app.get("shirt", (0.9, 0.45, 0.1))
        w = 0.42 * build
        # jambes (pivot à la hanche)
        self.legs = []
        for side in (-1, 1):
            hip = self.body.attachNewNode("hip")
            hip.setPos(side * 0.11 * build, 0, 0.92)
            leg = box_node("leg", 0.16 * build, 0.18, 0.9, pants, origin=(0.5, 0.5, 1.0))
            leg.reparentTo(hip)
            shoe = box_node("shoe", 0.17 * build, 0.28, 0.1, (0.12, 0.1, 0.1), origin=(0.5, 0.35, 1.0))
            shoe.reparentTo(hip)
            shoe.setZ(-0.82)
            self.legs.append(hip)
        torso = box_node("torso", w, 0.24 * build, 0.58, shirt, origin=(0.5, 0.5, 0.0))
        torso.reparentTo(self.body)
        torso.setZ(0.9)
        belt = box_node("belt", w + 0.01, 0.25 * build, 0.07, tuple(c * 0.6 for c in pants), origin=(0.5, 0.5, 0.0))
        belt.reparentTo(self.body)
        belt.setZ(0.9)
        neck = box_node("neck", 0.1, 0.1, 0.08, skin)
        neck.reparentTo(self.body)
        neck.setZ(1.48)
        self.head = self.body.attachNewNode("headpivot")
        self.head.setZ(1.55)
        box_node("head", 0.24, 0.26, 0.27, skin).reparentTo(self.head)
        hr = box_node("hair", 0.26, 0.28, 0.09, hair)
        hr.reparentTo(self.head)
        hr.setZ(0.23)
        if app.get("long_hair"):
            back = box_node("hairback", 0.26, 0.08, 0.32, hair, origin=(0.5, 0.0, 1.0))
            back.reparentTo(self.head)
            back.setPos(0, 0.12, 0.3)
        if app.get("uniform"):
            cap = box_node("cap", 0.28, 0.3, 0.07, (0.08, 0.1, 0.2))
            cap.reparentTo(self.head)
            cap.setZ(0.28)
            visor = box_node("visor", 0.24, 0.12, 0.02, (0.05, 0.05, 0.05))
            visor.reparentTo(self.head)
            visor.setPos(0, -0.18, 0.28)
            badge = box_node("badge", 0.06, 0.01, 0.07, (0.95, 0.8, 0.2))
            badge.reparentTo(self.body)
            badge.setPos(0.1, -0.125 * build, 1.3)
        for ex in (-0.06, 0.06):   # yeux
            eye = box_node("eye", 0.035, 0.01, 0.035, (0.05, 0.05, 0.05))
            eye.reparentTo(self.head)
            eye.setPos(ex, -0.132, 0.15)
        self.arms = []
        for side in (-1, 1):
            sh = self.body.attachNewNode("shoulder")
            sh.setPos(side * (w / 2 + 0.06), 0, 1.44)
            arm = box_node("arm", 0.11, 0.13, 0.58, shirt, origin=(0.5, 0.5, 1.0))
            arm.reparentTo(sh)
            hand = box_node("hand", 0.1, 0.11, 0.1, skin, origin=(0.5, 0.5, 1.0))
            hand.reparentTo(sh)
            hand.setZ(-0.58)
            self.arms.append(sh)
        # Moins d'appels de rendu : on fusionne les volumes de chaque partie articulée.
        static = self.body.attachNewNode("static")
        for child in list(self.body.getChildren()):
            if child.getName() in ("torso", "belt", "neck", "badge"):
                child.wrtReparentTo(static)
        static.flattenStrong()
        for part in self.legs + self.arms + [self.head]:
            part.flattenStrong()
        self.phase = 0.0
        self.label: NodePath | None = None
        self.bubble: NodePath | None = None
        self._bubble_text = ""
        self.name = name

    def animate(self, dt: float, speed: float, talking: bool = False) -> None:
        if speed > 0.05:
            self.phase += dt * speed * 3.2
            amp = min(0.9, 0.35 + speed * 0.12)
            sw = math.sin(self.phase)
            self.legs[0].setP(sw * 40 * amp)
            self.legs[1].setP(-sw * 40 * amp)
            self.arms[0].setP(-sw * 35 * amp)
            self.arms[1].setP(sw * 35 * amp)
            self.body.setZ(abs(math.cos(self.phase)) * 0.04 * amp)
        else:
            self.phase += dt
            for n in self.legs:
                n.setP(n.getP() * 0.8)
            self.arms[0].setP(self.arms[0].getP() * 0.8 + (math.sin(self.phase * 6) * 18 if talking else 0) * 0.2)
            self.arms[1].setP(self.arms[1].getP() * 0.8)
            self.body.setZ(math.sin(self.phase * 1.6) * 0.008)
        if talking:
            self.head.setH(math.sin(self.phase * 2.3) * 6)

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
            self.label.setScale(0.17)
            self.label.setBillboardPointEye()
            self.label.setLightOff()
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
            self.bubble.setZ(2.55)
            self.bubble.setScale(0.16)
            self.bubble.setBillboardPointEye()
            self.bubble.setLightOff()
            self.bubble.setTransparency(TransparencyAttrib.MAlpha)
            self.bubble.setBin("fixed", 10)
            self.bubble.setDepthTest(False)
            self.bubble.setDepthWrite(False)
        self.bubble.node().setText(text)
        self.bubble.show()

    def destroy(self) -> None:
        self.root.removeNode()


class CarView:
    def __init__(self, parent: NodePath, color, police: bool = False):
        self.root = parent.attachNewNode("car")
        mb = MeshBuilder("carbody")
        L, W = 4.4, 1.9
        dark = (0.08, 0.08, 0.09)
        mb.box(-L / 2, -W / 2, 0.35, L / 2, W / 2, 1.0, color, bottom=True)
        mb.box(-L / 2 + 1.0, -W / 2 + 0.12, 1.0, L / 2 - 1.3, W / 2 - 0.12, 1.55, (0.18, 0.24, 0.3))
        mb.box(-L / 2 + 1.05, -W / 2 + 0.15, 1.53, L / 2 - 1.35, W / 2 - 0.15, 1.6, color)
        for fx in (-1.35, 1.35):
            for fy in (-0.85, 0.85):
                mb.box(fx - 0.36, fy - 0.14, 0.0, fx + 0.36, fy + 0.14, 0.7, dark)
        mb.box(L / 2 - 0.02, -0.8, 0.6, L / 2 + 0.03, -0.45, 0.8, (1, 1, 0.85))
        mb.box(L / 2 - 0.02, 0.45, 0.6, L / 2 + 0.03, 0.8, 0.8, (1, 1, 0.85))
        mb.box(-L / 2 - 0.03, -0.8, 0.65, -L / 2 + 0.02, -0.5, 0.8, (0.8, 0.05, 0.05))
        mb.box(-L / 2 - 0.03, 0.5, 0.65, -L / 2 + 0.02, 0.8, 0.8, (0.8, 0.05, 0.05))
        if police:
            mb.box(-0.3, -0.6, 1.6, 0.3, -0.05, 1.75, (0.1, 0.2, 0.95))
            mb.box(-0.3, 0.05, 1.6, 0.3, 0.6, 1.75, (0.95, 0.1, 0.1))
        body = mb.node()
        body.reparentTo(self.root)

    def set(self, x, y, heading):
        self.root.setPos(x, y, 0)
        self.root.setH(math.degrees(heading))

    def destroy(self):
        self.root.removeNode()
