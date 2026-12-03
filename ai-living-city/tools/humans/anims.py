"""Animations des habitants, calculées sur le vrai squelette MakeHuman puis « cuites » en fichiers Panda3D.

Convention : une pose associe à chaque os une rotation locale C (3x3) appliquée autour de la tête
de l'os, après la transformation de repos : local_posé = local_repos · C. Deux façons de la décrire :
- world(os, axe, degrés) : rotation autour d'un axe du repère du monde au repos
  (X = gauche du personnage, Y = son dos, Z = haut) ; les rotations des parents s'y ajoutent ;
- bend(os, degrés, vers) : flexion autour de l'axe de charnière de l'os (normale de son plan de
  rotation MakeHuman), le sens étant choisi pour que l'os se plie « vers » une direction donnée.

Côté gauche (.L) décrit une fois ; le côté droit est obtenu par symétrie (miroir X).
Le visage (os enfants de « head ») est animé à part : expressions et clignements d'yeux.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from . import mh
from .export import rest_globals, rest_locals

FPS = 30
X, Y, Z = np.eye(3)
FWD, BACK, UP, DOWN = -Y, Y, Z, -Z
MIRROR = np.diag([-1.0, 1.0, 1.0])


@dataclass
class Pose:
    rot: dict = field(default_factory=dict)       # os -> 3x3 (local)
    offset: np.ndarray = field(default_factory=lambda: np.zeros(3))   # translation de la racine (m)

    def add(self, bone: str, C: np.ndarray) -> None:
        self.rot[bone] = self.rot[bone] @ C if bone in self.rot else C


@dataclass(frozen=True)
class BoneMap:
    """Rôle de chaque os pour un type de squelette (les animations sont décrites par rôles).

    Les noms d'os latéraux s'écrivent side_fmt.format(b=nom, s=sides[côté]).
    Les poids (k) répartissent une rotation sur plusieurs os d'une même chaîne.
    """
    sides: tuple                       # (code gauche, code droit)
    side_fmt: str
    root: str                          # racine : tout le corps tourne autour (couché)
    hips: str                          # rotation du buste au-dessus du bassin
    head: str                          # os de la tête ; ses enfants forment le visage
    spine: tuple                       # ((os, k), …) du bas vers le haut
    neck_head: tuple                   # ((os, k), …)
    shoulder: str | None
    upperarm: str
    upperarm_twist: str
    upperarm_last: str                 # dernier segment du bras (calcul du coude au repos)
    forearm: tuple                     # ((os, k), …)
    wrist: str
    thigh: str
    shin: tuple                        # ((os, k), …)
    foot: str
    toe: str
    fingers: bool = False
    arm_down: tuple | None = None      # (épaule, bras) en degrés pour ramener les bras le long du corps
    # Gestes visant un point précis (main à l'oreille, main au-dessus de la tête) : angles du bras
    # mesurés sur chaque squelette, car ses proportions et sa pose de repos les changent.
    arm_targets: dict = field(default_factory=lambda: {
        "wave": dict(raise_side=160, forward=0, elbow=35, twist=-20),
        "phone": dict(raise_side=70, forward=75, elbow=150, twist=0),
    })

    def side(self, base: str, side: str) -> str:
        return self.side_fmt.format(b=base, s=self.sides[0 if side == "L" else 1])


MAKEHUMAN = BoneMap(
    sides=("L", "R"), side_fmt="{b}.{s}", root="root", hips="spine05", head="head",
    spine=(("spine04", 0.2), ("spine03", 0.3), ("spine02", 0.3), ("spine01", 0.2)),
    neck_head=(("neck01", 0.3), ("neck02", 0.2), ("head", 0.5)),
    shoulder="shoulder01", upperarm="upperarm01", upperarm_twist="upperarm02", upperarm_last="upperarm02",
    forearm=(("lowerarm01", 0.5), ("lowerarm02", 0.5)), wrist="wrist",
    thigh="upperleg01", shin=(("lowerleg01", 0.5), ("lowerleg02", 0.5)), foot="foot", toe="toe1-1",
    fingers=True, arm_down=(6, 36))

# Squelette « humanoïde » à 24 os (Meshy, et la plupart des squelettes de type Mixamo sans doigts).
HUMANOID24 = BoneMap(
    sides=("Left", "Right"), side_fmt="{s}{b}", root="Hips", hips="Spine02", head="Head",
    spine=(("Spine02", 0.3), ("Spine01", 0.35), ("Spine", 0.35)),
    neck_head=(("neck", 0.45), ("Head", 0.55)),
    shoulder="Shoulder", upperarm="Arm", upperarm_twist="Arm", upperarm_last="Arm",
    forearm=(("ForeArm", 1.0),), wrist="Hand",
    thigh="UpLeg", shin=(("Leg", 1.0),), foot="Foot", toe="ToeBase",
    # Recherche sur le personnage Meshy : main à 1 cm de l'oreille ; main 4 cm au-dessus du crâne, coude fléchi.
    arm_targets={"wave": dict(raise_side=130, forward=0, elbow=70, twist=60),
                 "phone": dict(raise_side=50, forward=90, elbow=130, twist=0)})


class Rig:
    def __init__(self, sk: mh.Skeleton, bones: BoneMap = MAKEHUMAN):
        self.sk = sk
        self.bones = bones
        self.G = rest_globals(sk)
        self.L = rest_locals(sk, self.G)
        self.R = {n: self.G[n][:3, :3] for n in sk.names}
        kids: dict = {n: [] for n in sk.names}
        for n in sk.names:
            if sk.parent[n]:
                kids[sk.parent[n]].append(n)
        self.children = kids
        self.face_bones = list(kids[bones.head])
        face = set()
        stack = list(self.face_bones)
        while stack:
            b = stack.pop()
            face.add(b)
            stack += kids[b]
        self.face_set = face

    # ---------------------------------------------------------------- briques
    def world(self, bone: str, axis, deg: float) -> np.ndarray:
        R = self.R[bone]
        return R.T @ mh.axis_rot(axis, deg) @ R

    def bend(self, bone: str, deg: float, toward) -> np.ndarray:
        R = self.R[bone]
        sign = 1.0 if np.dot(R[:, 2], toward) >= 0 else -1.0     # +x local amène l'os vers son z local
        return mh.axis_rot(X, sign * deg)

    def twist(self, bone: str, deg: float) -> np.ndarray:
        return mh.axis_rot(Y, deg)

    # ---------------------------------------------------------------- évaluation
    def local_mats(self, pose: Pose) -> dict:
        out = {}
        for n in self.sk.names:
            M = self.L[n].copy()
            C = pose.rot.get(n)
            if C is not None:
                M[:3, :3] = M[:3, :3] @ C
            if not self.sk.parent[n]:
                M[:3, 3] = M[:3, 3] + pose.offset
            out[n] = M
        return out

    def globals(self, pose: Pose) -> dict:
        loc = self.local_mats(pose)
        g = {}
        for n in self.sk.names:
            p = self.sk.parent[n]
            g[n] = g[p] @ loc[n] if p else loc[n]
        return g

    def joint_pos(self, pose: Pose, bone: str, tail: bool = False) -> np.ndarray:
        g = self.globals(pose)[bone]
        if not tail:
            return g[:3, 3]
        length = np.linalg.norm(self.sk.tail[bone] - self.sk.head[bone])
        return g[:3, 3] + g[:3, 1] * length


# ====================================================================== corps
class Body:
    """Constructeur de poses du corps par rôles d'os, avec symétrie gauche/droite."""

    def __init__(self, rig: Rig):
        self.rig = rig
        bm = self.bm = rig.bones
        # Au repos, le coude est souvent déjà fléchi : on en tient compte pour que « elbow » soit
        # l'angle réel du coude (0 = bras tendu).
        ua, la = rig.R[bm.side(bm.upperarm_last, "L")][:, 1], rig.R[bm.side(bm.forearm[0][0], "L")][:, 1]
        self.rest_elbow = math.degrees(math.acos(float(np.clip(np.dot(ua, la), -1, 1))))
        if bm.arm_down is not None:
            self.arm_down = bm.arm_down
        else:
            # Écart du bras au repos (pose en « A » ou en « T ») mesuré dans le plan frontal.
            d = rig.R[bm.side(bm.upperarm, "L")][:, 1]
            abd = math.degrees(math.atan2(d[0], -d[2]))
            self.arm_down = (0.0, abd - 3.0)

    def bone(self, role: str, side: str | None = None) -> str:
        """Nom réel de l'os pour un rôle simple (« wrist », « root »…) ou un nom de base latéral."""
        base = getattr(self.bm, role, role)
        if isinstance(base, tuple):
            base = base[0][0]
        return self.bm.side(base, side) if side else base

    def _axis(self, axis, side):
        a = np.asarray(axis, dtype=float)
        return a if side == "L" else MIRROR @ a

    def _deg(self, axis, deg, side):
        # Une rotation miroir s'obtient en reflétant l'axe et en inversant l'angle.
        return deg if side == "L" else -deg

    def world(self, p: Pose, bone, axis, deg, side=None):
        if side:
            name = self.bm.side(bone, side)
            p.add(name, self.rig.world(name, self._axis(axis, side), self._deg(axis, deg, side)))
        else:
            p.add(bone, self.rig.world(bone, axis, deg))

    def bend(self, p: Pose, bone, deg, toward, side=None):
        name = self.bm.side(bone, side) if side else bone
        tw = self._axis(toward, side) if side else np.asarray(toward, float)
        p.add(name, self.rig.bend(name, deg, tw))

    # ------------------------------------------------------------ morceaux réutilisés
    def arm(self, p: Pose, side: str, raise_side=0.0, forward=0.0, elbow=10.0, twist=0.0, wrist=0.0):
        """raise_side : écart du bras par rapport au corps (0 = le long du corps, 90 = à l'horizontale).
        forward : bras vers l'avant (degrés). elbow : flexion du coude vers l'avant."""
        bm = self.bm
        # Pose de repos en « A » : on ramène d'abord le bras le long du corps.
        sh, ua = self.arm_down
        if bm.shoulder and sh:
            self.world(p, bm.shoulder, Y, sh, side)
        self.world(p, bm.upperarm, Y, ua - raise_side, side)
        if forward:
            self.world(p, bm.upperarm, X, -forward, side)
        if twist:
            self.world(p, bm.upperarm_twist, Z, twist, side)
        e = elbow - self.rest_elbow
        for b, k in bm.forearm:
            self.bend(p, b, e * k, FWD + 0.4 * UP, side)
        if wrist:
            self.bend(p, bm.wrist, wrist, FWD, side)

    def hand(self, p: Pose, side: str, curl=18.0, thumb=10.0):
        if not self.bm.fingers:
            return                                    # squelette sans doigts : mains figées
        palm = np.array([-0.55, -0.15, -0.8])
        for f in range(2, 6):
            for j in (1, 2, 3):
                self.bend(p, f"finger{f}-{j}", curl * (0.7 + 0.25 * j), palm, side)
        for j in (2, 3):
            self.bend(p, f"finger1-{j}", thumb, palm + FWD, side)

    def leg(self, p: Pose, side: str, hip=0.0, knee=0.0, ankle=0.0, spread=0.0):
        """hip : cuisse vers l'avant ; knee : flexion du genou ; ankle : pointe du pied vers le haut."""
        bm = self.bm
        if spread:
            self.world(p, bm.thigh, Y, spread, side)
        if hip:
            self.world(p, bm.thigh, X, -hip, side)
        if knee:
            for b, k in bm.shin:
                self.bend(p, b, knee * k, BACK, side)
        if ankle:
            self.world(p, bm.foot, X, -ankle, side)

    def spine(self, p: Pose, lean=0.0, turn=0.0, side_bend=0.0):
        """lean : buste vers l'avant ; turn : rotation vers la gauche ; side_bend : inclinaison."""
        for b, k in self.bm.spine:
            if lean:
                self.world(p, b, X, lean * k)          # os dirigés vers le haut : +X penche vers l'avant
            if turn:
                self.world(p, b, Z, turn * k)
            if side_bend:
                self.world(p, b, Y, side_bend * k)

    def head(self, p: Pose, nod=0.0, turn=0.0, tilt=0.0):
        """nod : tête qui penche vers l'avant ; turn : regarde à gauche ; tilt : penche vers l'épaule gauche."""
        for b, k in self.bm.neck_head:
            if nod:
                self.world(p, b, X, nod * k)
            if turn:
                self.world(p, b, Z, turn * k)
            if tilt:
                self.world(p, b, Y, tilt * k)

    def hips(self, p: Pose, turn=0.0, tilt=0.0):
        if turn:
            self.world(p, self.bm.hips, Z, turn)
        if tilt:
            self.world(p, self.bm.root, Y, tilt)


def _ground(rig: Rig, pose: Pose) -> float:
    return ground_height(rig, rig.globals(pose))


def ground_height(rig: Rig, g: dict) -> float:
    """Point le plus bas des pieds (talon, cheville ou orteils) pour des matrices globales données."""
    bm = rig.bones
    bones = (bm.side(bm.foot, "L"), bm.side(bm.foot, "R"), bm.side(bm.toe, "L"), bm.side(bm.toe, "R"))
    zs = []
    for b in bones:
        if b in g:
            zs.append(g[b][:3, 3][2])
            L = np.linalg.norm(rig.sk.tail[b] - rig.sk.head[b])
            zs.append((g[b][:3, 3] + g[b][:3, 1] * L)[2])
    return min(zs)


# ---------------------------------------------------------------------- cycles
def _relaxed(b: Body, p: Pose, arms=True, hands=True):
    if arms:
        b.arm(p, "L", raise_side=4, forward=3, elbow=12)
        b.arm(p, "R", raise_side=4, forward=3, elbow=12)
    if hands:
        b.hand(p, "L")
        b.hand(p, "R")


def anim_idle(b: Body, t: float, wait=False) -> Pose:
    p = Pose()
    w = 2 * math.pi * t
    br = math.sin(2 * w)                       # respiration (2 cycles par boucle)
    sway = math.sin(w)
    b.arm(p, "L", raise_side=4 + br * 0.8, forward=3 + (6 if wait else 0), elbow=12 + br * 1.5 + (10 if wait else 0))
    b.arm(p, "R", raise_side=4 + br * 0.8, forward=3 + (6 if wait else 0), elbow=12 + br * 1.5 + (10 if wait else 0))
    _relaxed(b, p, arms=False)
    b.spine(p, lean=-0.8 * br, side_bend=sway * 1.2)
    b.hips(p, tilt=sway * 1.5)
    b.leg(p, "L", spread=-sway * 1.5, knee=3 + max(0, sway) * 5)
    b.leg(p, "R", spread=-sway * 1.5, knee=3 + max(0, -sway) * 5)
    b.head(p, turn=math.sin(w + 1) * (22 if wait else 8), nod=math.sin(2 * w + 0.5) * 2)
    p.offset = np.array([sway * 0.012, 0, 0])
    return p


def anim_walk(b: Body, t: float, run=False) -> Pose:
    p = Pose()
    w = 2 * math.pi * t
    for side, ph in (("L", 0.0), ("R", math.pi)):
        s = math.sin(w + ph)
        c = math.cos(w + ph)
        if run:
            hip = 10 + 38 * s
            knee = 20 + 70 * max(0.0, c) ** 1.2 + 15 * max(0.0, s)
            ankle = 10 * c
        else:
            hip = 4 + 24 * s
            knee = 6 + 42 * max(0.0, c) ** 1.6
            ankle = 12 * max(0.0, -c) * (1 if s > 0 else 0.4) - 6 * max(0.0, c)
        b.leg(p, side, hip=hip, knee=knee, ankle=ankle)
        arm_sw = -(36 if run else 20) * s
        b.arm(p, side, raise_side=6 if run else 4, forward=arm_sw + (10 if run else 0),
              elbow=(82 if run else 16) + (10 if run else 8) * max(0.0, -s))
        b.hand(p, side, curl=40 if run else 22)
    b.spine(p, lean=12 if run else 3, turn=-(9 if run else 6) * math.sin(w))
    b.head(p, nod=-5 if run else 0, turn=(4 if run else 3) * math.sin(w))
    b.hips(p, turn=(8 if run else 6) * math.sin(w), tilt=2 * math.sin(w))
    bob = (0.05 if run else 0.022) * (math.cos(2 * w) * 0.5 + 0.5)
    p.offset = np.array([0.01 * math.sin(w), 0.0, bob - (0.06 if run else 0.012)])
    return p


def anim_sit(b: Body, t: float, talk=False) -> Pose:
    p = Pose()
    w = 2 * math.pi * t
    br = math.sin(2 * w)
    for s in "LR":
        b.leg(p, s, hip=86, knee=84, ankle=-4, spread=-4)
    k = math.sin(3 * w) if talk else 0.0
    b.arm(p, "L", raise_side=8, forward=24, elbow=58 + br)
    b.arm(p, "R", raise_side=10 + (8 if talk else 0), forward=26 + 14 * k, elbow=58 + (20 + 18 * k if talk else 0))
    _relaxed(b, p, arms=False)
    b.spine(p, lean=4 - br, turn=math.sin(w) * 3)
    b.head(p, turn=math.sin(w + 0.4) * 10, nod=4)
    return p


def anim_lie(b: Body, t: float, injured=False) -> Pose:
    p = Pose()
    w = 2 * math.pi * t
    br = math.sin(2 * w) * (2.5 if injured else 1.0)
    b.world(p, b.bone("root"), X, -90)                 # sur le dos, la tête vers l'arrière (+Y)
    b.arm(p, "L", raise_side=10, elbow=10)
    if injured:
        b.arm(p, "R", raise_side=60, forward=-10, elbow=80, twist=-90)   # main sur le ventre (recherche)
        b.leg(p, "L", hip=35, knee=70)
        b.leg(p, "R", hip=4, knee=6)
        b.head(p, turn=math.sin(w) * 12 - 8, nod=6)
    else:
        b.arm(p, "R", raise_side=10, elbow=10)
        b.leg(p, "L", hip=2, knee=4, spread=3)
        b.leg(p, "R", hip=2, knee=4, spread=3)
        b.head(p, turn=10)
    _relaxed(b, p, arms=False)
    b.spine(p, lean=br)
    return p


def anim_wave(b: Body, t: float) -> Pose:
    p = Pose()
    w = 2 * math.pi * t
    b.arm(p, "L", raise_side=4, forward=3, elbow=12)
    # Angles mesurés sur le squelette : main ~20 cm au-dessus de la base du crâne, à côté de la tête.
    b.arm(p, "R", **b.bm.arm_targets["wave"])
    b.world(p, b.bone("forearm", "R"), Y, 20 * math.sin(2 * w))   # l'avant-bras va et vient
    b.hand(p, "L")
    b.hand(p, "R", curl=4, thumb=0)
    b.head(p, turn=-6, tilt=-4)
    b.spine(p, side_bend=3)
    return p


def anim_hit(b: Body, t: float) -> Pose:
    p = Pose()
    k = math.sin(math.pi * min(1.0, t * 2.0)) if t < 0.5 else 0.0     # coup sur la première moitié
    b.arm(p, "L", raise_side=8, forward=40, elbow=110)                # garde
    b.arm(p, "R", raise_side=10, forward=40 + 50 * k, elbow=110 * (1 - k) + 10)
    b.hand(p, "L", curl=80, thumb=40)
    b.hand(p, "R", curl=80, thumb=40)
    b.spine(p, lean=6 + 6 * k, turn=18 * k)
    b.leg(p, "L", hip=18, knee=18)
    b.leg(p, "R", hip=-10, knee=10)
    return p


def anim_phone(b: Body, t: float) -> Pose:
    p = Pose()
    w = 2 * math.pi * t
    b.arm(p, "L", raise_side=4, forward=3, elbow=12)
    b.arm(p, "R", **b.bm.arm_targets["phone"])                       # main à l'oreille (recherche)
    b.bend(p, b.bone("wrist", "R"), 30, BACK)
    b.hand(p, "L")
    b.hand(p, "R", curl=45, thumb=25)
    b.head(p, tilt=-12, turn=math.sin(w) * 10, nod=3)
    b.leg(p, "L", knee=8 + 4 * math.sin(w))
    b.hips(p, tilt=1.5 * math.sin(w))
    return p


def anim_argue(b: Body, t: float) -> Pose:
    p = Pose()
    w = 2 * math.pi * t
    k = math.sin(3 * w)
    b.arm(p, "L", raise_side=18, forward=34 + 16 * k, elbow=80 - 25 * k)
    b.arm(p, "R", raise_side=20, forward=38 - 20 * k, elbow=72 + 25 * k)
    b.hand(p, "L", curl=8)
    b.hand(p, "R", curl=8)
    b.spine(p, lean=6 + 3 * k, turn=6 * math.sin(2 * w))
    b.head(p, turn=12 * math.sin(4 * w), nod=-4 + 4 * k)
    return p


def anim_work(b: Body, t: float) -> Pose:
    p = Pose()
    w = 2 * math.pi * t
    k = math.sin(3 * w)
    b.arm(p, "L", raise_side=12, forward=34 + 6 * k, elbow=72 + 12 * k)
    b.arm(p, "R", raise_side=12, forward=36 - 6 * k, elbow=72 - 12 * k)
    b.hand(p, "L", curl=30)
    b.hand(p, "R", curl=30)
    b.spine(p, lean=12)
    b.head(p, nod=18, turn=6 * math.sin(w))
    return p


def anim_talk(b: Body, t: float) -> Pose:
    p = Pose()
    w = 2 * math.pi * t
    k = math.sin(2 * w)
    b.arm(p, "L", raise_side=5, forward=4 + 4 * math.sin(w), elbow=16)
    b.arm(p, "R", raise_side=12 + 6 * k, forward=28 + 12 * k, elbow=70 + 20 * math.sin(3 * w), twist=-10)
    b.hand(p, "L")
    b.hand(p, "R", curl=10)
    b.spine(p, turn=3 * math.sin(w))
    b.head(p, turn=8 * math.sin(w + 0.6), nod=3 * math.sin(3 * w))
    return p


# nom -> (fonction, durée de la boucle en secondes, à poser au sol ?)
BODY_ANIMS = {
    "idle": (lambda b, t: anim_idle(b, t), 4.0, True),
    "wait": (lambda b, t: anim_idle(b, t, wait=True), 6.0, True),
    "walk": (lambda b, t: anim_walk(b, t), 1.1, True),
    "run": (lambda b, t: anim_walk(b, t, run=True), 0.7, True),
    "sit": (lambda b, t: anim_sit(b, t), 4.0, False),
    "sit_talk": (lambda b, t: anim_sit(b, t, talk=True), 3.0, False),
    "lie": (lambda b, t: anim_lie(b, t), 4.0, False),
    "injured": (lambda b, t: anim_lie(b, t, injured=True), 2.0, False),
    "wave": (anim_wave, 1.2, True),
    "hit": (anim_hit, 0.8, True),
    "phone": (anim_phone, 5.0, True),
    "argue": (anim_argue, 2.4, True),
    "work": (anim_work, 2.0, True),
    "talk": (anim_talk, 3.0, True),
}


def anim_turn(b: Body, t: float, direction: float = 1.0) -> Pose:
    """Piétinement sur place pendant une rotation du corps (le jeu fait tourner l'habitant).
    direction = +1 : vers sa gauche ; -1 : vers sa droite. Le buste et le regard devancent le bassin."""
    p = Pose()
    w = 2 * math.pi * t
    for side, ph in (("L", 0.0), ("R", math.pi)):
        lift = max(0.0, math.sin(w + ph))
        b.leg(p, side, hip=16 * lift, knee=30 * lift, ankle=-8 * lift)
        b.arm(p, side, raise_side=5, forward=4 - 6 * math.sin(w + ph), elbow=16)
        b.hand(p, side, curl=18)
    b.spine(p, turn=6 * direction, lean=2)
    b.head(p, turn=12 * direction, nod=2)
    b.hips(p, tilt=2 * math.sin(w))
    return p


# Animations propres aux personnages importés (les prototypes MakeHuman n'en ont pas besoin).
EXTRA_ANIMS = {
    "turn_left": (lambda b, t: anim_turn(b, t, 1.0), 1.0, True),
    "turn_right": (lambda b, t: anim_turn(b, t, -1.0), 1.0, True),
}
# Vitesse au sol des cycles (m/s) : la vitesse de lecture suit la vitesse réelle de l'habitant.
CYCLE_SPEED = {"walk": 1.35, "run": 3.6}
SIT_HIP_HEIGHT = 0.44         # bassin d'un habitant assis (fesses sur un banc à ~0,5 m)


def bake_body(rig: Rig, name: str) -> tuple[list, int]:
    """Images clés d'une animation du corps : os -> matrice locale (le visage reste au repos)."""
    fn, length, grounded = BODY_ANIMS[name] if name in BODY_ANIMS else EXTRA_ANIMS[name]
    b = Body(rig)
    n = max(2, int(round(length * FPS)))
    rest_ground = _ground(rig, Pose())
    hip_h = rig.G[rig.bones.root][2, 3] - rest_ground
    frames = []
    for i in range(n):
        p = fn(b, i / n)
        if grounded:
            # Le pied le plus bas touche toujours le sol : le rebond de la marche en découle.
            p.offset = np.array([p.offset[0], p.offset[1], 0.0])
            p.offset[2] = rest_ground - _ground(rig, p)
        elif name.startswith("sit"):
            p.offset = p.offset + np.array([0, 0, SIT_HIP_HEIGHT - hip_h])
        else:                                    # allongé : le bassin à 12 cm du sol
            p.offset = p.offset + np.array([0, 0, 0.12 - hip_h])
        mats = rig.local_mats(p)
        frames.append({k: v for k, v in mats.items() if k not in rig.face_set})
    return frames, FPS


# ====================================================================== visage
EXPRESSIONS = {
    "neutre": {},
    "joyeux": {"MouthLeftPullUp": 0.75, "MouthRightPullUp": 0.75, "LeftCheekUp": 0.55, "RightCheekUp": 0.55,
               "LeftLowerLidUp": 0.3, "RightLowerLidUp": 0.3, "JawDrop": 0.08, "LeftOuterBrowUp": 0.15, "RightOuterBrowUp": 0.15},
    "amusé": {"MouthLeftPullUp": 0.6, "MouthRightPullUp": 0.35, "LeftCheekUp": 0.35, "RightCheekUp": 0.2,
              "LeftLowerLidUp": 0.25, "RightLowerLidUp": 0.15, "LeftOuterBrowUp": 0.25},
    "triste": {"LeftInnerBrowUp": 0.85, "RightInnerBrowUp": 0.85, "MouthLeftPullDown": 0.6, "MouthRightPullDown": 0.6,
               "LeftUpperLidClosed": 0.25, "RightUpperLidClosed": 0.25, "LeftEyeDown": 0.35, "RightEyeDown": 0.35, "lowerLipUp": 0.2},
    "en colère": {"LeftBrowDown": 0.95, "RightBrowDown": 0.95, "NoseWrinkler": 0.45, "LeftLowerLidUp": 0.4, "RightLowerLidUp": 0.4,
                  "lowerLipUp": 0.35, "MouthLeftPlatysma": 0.3, "MouthRightPlatysma": 0.3, "UpperLipUp": 0.2},
    "surpris": {"LeftOuterBrowUp": 0.85, "RightOuterBrowUp": 0.85, "LeftInnerBrowUp": 0.8, "RightInnerBrowUp": 0.8,
                "LeftUpperLidOpen": 0.8, "RightUpperLidOpen": 0.8, "JawDrop": 0.45},
    "effrayé": {"LeftInnerBrowUp": 0.95, "RightInnerBrowUp": 0.95, "LeftOuterBrowUp": 0.3, "RightOuterBrowUp": 0.3,
                "LeftUpperLidOpen": 0.9, "RightUpperLidOpen": 0.9, "MouthLeftPullSide": 0.5, "MouthRightPullSide": 0.5,
                "JawDrop": 0.22, "MouthLeftPlatysma": 0.55, "MouthRightPlatysma": 0.55},
    "méfiant": {"LeftBrowDown": 0.55, "RightBrowDown": 0.2, "RightOuterBrowUp": 0.3, "LeftLowerLidUp": 0.55, "RightLowerLidUp": 0.35,
                "LeftUpperLidClosed": 0.2, "RightUpperLidClosed": 0.15, "MouthLeftPullSide": 0.3, "lowerLipUp": 0.2,
                "LeftEyeturnRight": 0.3, "RightEyeturnRight": 0.3},
    "gêné": {"LeftInnerBrowUp": 0.45, "RightInnerBrowUp": 0.45, "LeftEyeDown": 0.55, "RightEyeDown": 0.55,
             "LeftUpperLidClosed": 0.3, "RightUpperLidClosed": 0.3, "MouthLeftPullUp": 0.3, "LeftEyeturnLeft": 0.25, "RightEyeturnLeft": 0.25},
}
EXPRESSION_GAIN = 1.6         # les unités MakeHuman sont subtiles : on accentue pour la lisibilité en jeu
FACE_LOOP = 4.0               # secondes : un clignement par boucle (deux en parlant)


def _scaled(Rm: np.ndarray, w: float) -> np.ndarray:
    """Rotation R^w (même axe, angle multiplié par w)."""
    ang = math.acos(max(-1.0, min(1.0, (np.trace(Rm) - 1) / 2)))
    if ang < 1e-7 or abs(w) < 1e-7:
        return np.eye(3)
    axis = np.array([Rm[2, 1] - Rm[1, 2], Rm[0, 2] - Rm[2, 0], Rm[1, 0] - Rm[0, 1]]) / (2 * math.sin(ang))
    return mh.axis_rot(axis, math.degrees(ang) * w)


def face_pose(rig: Rig, units: dict, weights: dict) -> Pose:
    """Mélange d'unités faciales (rotations du monde au repos, comme dans le BVH MakeHuman)."""
    p = Pose()
    per_bone: dict = {}
    for unit, w in weights.items():
        if w <= 0 or unit not in units:
            continue
        for bone, Rm in units[unit].items():
            if bone in rig.face_set:
                per_bone[bone] = _scaled(Rm, w) @ per_bone.get(bone, np.eye(3))
    for bone, D in per_bone.items():
        R = rig.R[bone]
        p.rot[bone] = R.T @ D @ R
    return p


def _blink(t: float, at: float) -> float:
    d = abs(t - at)
    return max(0.0, 1.0 - d / 0.035) if d < 0.035 else 0.0


def bake_face(rig: Rig, units: dict, emotion: str, talking: bool) -> tuple[list, int]:
    base = EXPRESSIONS[emotion]
    n = int(FACE_LOOP * FPS)
    frames = []
    for i in range(n):
        t = i / n
        w = {k: min(1.0, v * EXPRESSION_GAIN) for k, v in base.items()}
        bl = max(_blink(t, 0.62), _blink(t, 0.18) if talking else 0.0)
        if bl:
            for s in ("Left", "Right"):
                k = f"{s}UpperLidClosed"
                w[k] = min(1.0, w.get(k, 0.0) + bl)
                w.pop(f"{s}UpperLidOpen", None) if bl > 0.5 else None
        if talking:
            # Syllabes : la mâchoire et les lèvres bougent à un rythme irrégulier (~4 syllabes/s).
            ph = 2 * math.pi * t * FACE_LOOP
            syl = max(0.0, math.sin(ph * 4.1) * 0.6 + math.sin(ph * 2.3 + 1.0) * 0.4)
            w["JawDrop"] = w.get("JawDrop", 0.0) + 0.32 * syl
            w["LipsKiss"] = w.get("LipsKiss", 0.0) + 0.25 * max(0.0, math.sin(ph * 1.7))
            w["UpperLipUp"] = w.get("UpperLipUp", 0.0) + 0.15 * syl
        p = face_pose(rig, units, w)
        mats = rig.local_mats(p)
        frames.append({k: mats[k] for k in rig.face_set})
    return frames, FPS
