"""Habitants 3D réalistes : modèles skinnés, animations du corps et (si le squelette le permet) du visage.

Les modèles sont construits dans humans/ (ou $LIVINGCITY_HUMANS) et ne sont pas versionnés :
prototypes MakeHuman (CC0) par tools/build_humans.py, personnages FBX par tools/import_character.py. HumanActor offre la même interface que HumanView (root, body, arms, scale,
set_lod, set_emotion, animate, set_label, set_bubble, destroy) : le reste du jeu ne fait pas la
différence. Le corps et le visage sont deux sous-parties de l'Actor animées séparément : le corps
suit l'activité (marche, assis, téléphone…), le visage l'émotion (et la parole). Un modèle sans
os du visage (face_joints vide) n'a que la partie « body ».
"""
from __future__ import annotations

import json
import os

from panda3d.core import BoundingSphere, NodePath, Point3

from .actors import Overlay

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BLEND_TIME = 0.25            # secondes de fondu entre deux animations
TURN_SPEED = 45.0            # degrés/s : au-delà, un habitant immobile piétine en tournant
TURN_HOLD = 0.3              # secondes pendant lesquelles le piétinement continue après la rotation
EMOTIONS = ("neutre", "joyeux", "amusé", "triste", "en colère", "surpris", "effrayé", "méfiant", "gêné")


def humans_dir() -> str:
    return os.environ.get("LIVINGCITY_HUMANS") or os.path.join(ROOT, "humans")


def available_models() -> dict[str, dict]:
    """Modèles construits : nom -> manifeste (vide si aucun modèle n'a été construit)."""
    out = {}
    base = humans_dir()
    if not os.path.isdir(base):
        return out
    for name in sorted(os.listdir(base)):
        mf = os.path.join(base, name, "manifest.json")
        if os.path.exists(mf) and os.path.exists(os.path.join(base, name, "model.bam")):
            with open(mf, encoding="utf-8") as f:
                m = json.load(f)
            m["dir"] = os.path.join(base, name)
            out[name] = m
    return out


def body_anim_for(speed: float, talking: bool, pose: str, cycle_speed: dict) -> tuple[str, float]:
    """Animation du corps et vitesse de lecture pour l'état de l'habitant (même logique que HumanView)."""
    moving = speed > 0.05 and pose not in ("sit", "lie", "injured")
    if moving:
        name = "run" if speed > 3.0 or pose in ("jog", "run") else "walk"
        rate = max(0.4, min(2.2, speed / cycle_speed[name]))
        return name, rate
    if pose == "sit":
        return ("sit_talk" if talking else "sit"), 1.0
    if pose in ("lie", "injured", "wave", "phone", "argue", "work", "hit", "wait"):
        return pose, 1.0
    if talking or pose == "talk":
        return "talk", 1.0
    return "idle", 1.0


def enabled_by_default(manifest: dict) -> bool:
    """Les prototypes MakeHuman (sans ce champ) restent disponibles mais ne sont pas attribués d'office."""
    return bool(manifest.get("default_enabled", False))


def assign_models(npcs, models: dict[str, dict], forced: str = "", enable: str = "") -> dict[str, str]:
    """PNJ -> modèle réaliste ; les autres habitants gardent leur apparence actuelle.

    forced = "id_pnj:modèle,…" ($LIVINGCITY_PROTO) choisit exactement. Sinon chaque modèle actif par
    défaut, ou listé dans enable = "modèle,…" ($LIVINGCITY_HUMANS_ENABLE), va au premier adulte
    (22-45 ans, par identifiant) du même sexe. Les prototypes MakeHuman sont inactifs par défaut."""
    out: dict[str, str] = {}
    for item in filter(None, forced.split(",")):
        nid, _, model = item.rpartition(":")          # les identifiants contiennent eux-mêmes « : »
        if model in models:
            out[nid] = model
    if forced:
        return out
    extra = set(filter(None, enable.split(",")))
    taken = set()
    for model, m in models.items():
        if not (enabled_by_default(m) or model in extra):
            continue
        for npc in sorted(npcs, key=lambda n: n.id):
            if npc.id not in taken and npc.gender == m["gender"] and 22 <= npc.age <= 45:
                out[npc.id] = model
                taken.add(npc.id)
                break
    return out


class HumanActor(Overlay):
    """Habitant réaliste animé (corps toujours ; visage et expressions si le modèle en a)."""

    def __init__(self, parent: NodePath, manifest: dict, name: str = "", seed: int | str = 0):
        from direct.actor.Actor import Actor
        d = manifest["dir"]
        files = manifest["files"]
        anims = {k: os.path.join(d, v) for k, v in files["body"].items()}
        anims.update({"face:" + k: os.path.join(d, v) for k, v in files.get("face", {}).items()})
        self.manifest = manifest
        face_joints = list(manifest.get("face_joints") or [])
        self.has_face = bool(face_joints and files.get("face"))
        self.parts = ("body", "face") if self.has_face else ("body",)
        self.name = name
        self.root = parent.attachNewNode("human3d")
        self.actor = Actor(os.path.join(d, files["model"]), anims)
        self.actor.reparentTo(self.root)
        self.body = self.actor                     # compatibilité HumanView
        self.scale = manifest["height"] / 1.75
        if self.has_face:
            self.actor.makeSubpart("face", face_joints)
        self.actor.makeSubpart("body", [manifest.get("root_joint", "root")], face_joints)
        # Les sommets bougent avec le squelette : un volume englobant fixe (couché, bras levés…)
        # évite que des morceaux (cheveux) soient éliminés à tort par la caméra.
        for gn in self.actor.findAllMatches("**/+GeomNode"):
            gn.node().setBounds(BoundingSphere(Point3(0, 0, 0.9), 2.2))
            gn.node().setFinal(True)
        # Le jeu « lève le bras » du joueur pour un coup de poing : on reproduit ce signal.
        self.arms = [self.root.attachNewNode("arm.L"), self.root.attachNewNode("arm.R")]
        for part in self.parts:
            self.actor.enableBlend(partName=part)
        self._cur = {"body": None, "face": None}
        self._fade = {"body": [], "face": []}       # [(anim, effet)] en cours de disparition
        self._eff = {"body": 1.0, "face": 1.0}      # effet de l'animation courante (0 -> 1)
        self.emotion = "neutre"
        self.pose = ""
        self.anim = ""
        self.lod_far = False
        self.label = None
        self.bubble = None
        self._bubble_text = ""
        self.hit_timer = 0.0
        self._last_h = None
        self._turn = ("", 0.0)                       # (animation de piétinement, temps restant)
        self._play("body", "idle", 1.0)
        if self.has_face:
            self._play("face", "face:neutre", 1.0)

    # ------------------------------------------------------------------ lecture et fondus
    def _play(self, part: str, anim: str, rate: float) -> None:
        cur = self._cur[part]
        self.actor.setPlayRate(rate, anim, partName=part)
        if cur == anim:
            return
        # L'animation courante s'efface pendant que la nouvelle apparaît (fondu enchaîné).
        self._fade[part] = [(a, e) for a, e in self._fade[part] if a != anim]
        if cur:
            self._fade[part].append((cur, self._eff[part]))
        self._cur[part] = anim
        self._eff[part] = 0.0 if cur else 1.0
        self.actor.loop(anim, restart=part == "body", partName=part)
        self.actor.setControlEffect(anim, self._eff[part], partName=part)

    def _update_blend(self, part: str, dt: float) -> None:
        step = dt / BLEND_TIME
        if self._eff[part] < 1.0:
            self._eff[part] = min(1.0, self._eff[part] + step)
            self.actor.setControlEffect(self._cur[part], self._eff[part], partName=part)
        keep = []
        for a, e in self._fade[part]:
            e -= step
            if e <= 0:
                self.actor.stop(a, partName=part)
                self.actor.setControlEffect(a, 0.0, partName=part)
            else:
                self.actor.setControlEffect(a, e, partName=part)
                keep.append((a, e))
        self._fade[part] = keep

    # ------------------------------------------------------------------ interface HumanView
    def set_lod(self, far: bool) -> None:
        # Loin de la caméra, le visage ne se voit plus : on fige ses animations.
        if far == self.lod_far:
            return
        self.lod_far = far
        if not self.has_face:
            return
        if far:
            self.actor.stop(partName="face")
        else:
            self.actor.loop(self._cur["face"], restart=0, partName="face")

    def set_emotion(self, emotion: str) -> None:
        self.emotion = emotion if emotion in EMOTIONS else "neutre"

    def animate(self, dt: float, speed: float, talking: bool = False, pose: str = "") -> None:
        if self.arms[1].getP() < -60:          # coup de poing déclenché par le jeu
            self.hit_timer = 0.6
            self.arms[1].setP(0)
        if self.hit_timer > 0:
            self.hit_timer -= dt
            pose = "hit"
        name, rate = body_anim_for(speed, talking, pose, self.manifest["cycle_speed"])
        name = self._turning(dt, name)
        self.pose = pose
        self.anim = name
        self._play("body", name, rate)
        if self.has_face:
            self._play("face", f"face:{self.emotion}" + ("|talk" if talking else ""), 1.0)
        for part in self.parts:
            self._update_blend(part, dt)

    def _turning(self, dt: float, name: str) -> str:
        """Un habitant debout immobile que le jeu fait pivoter piétine (si le modèle a cette animation)."""
        h = self.root.getH()
        dh = 0.0 if self._last_h is None else (h - self._last_h + 180) % 360 - 180
        self._last_h = h
        if name not in ("idle", "wait", "talk") or "turn_left" not in self.manifest["files"]["body"]:
            self._turn = ("", 0.0)
            return name
        anim, left = self._turn
        if dt > 0 and abs(dh) / dt > TURN_SPEED:
            anim, left = ("turn_left" if dh > 0 else "turn_right"), TURN_HOLD
        else:
            left -= dt
        self._turn = (anim, left) if left > 0 else ("", 0.0)
        return self._turn[0] or name

    def destroy(self) -> None:
        self.actor.cleanup()
        self.root.removeNode()
