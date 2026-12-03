"""Démonstration des habitants réalistes dans la ville (captures d'écran et contrôles).

Usage : LIVINGCITY_HUMANS_ENABLE=proto_f,proto_m xvfb-run -a python tools/showcase_humans.py DOSSIER_SORTIE
Prérequis : python tools/build_humans.py (modèles MakeHuman construits dans humans/). Les prototypes
sont désactivés par défaut dans le jeu : LIVINGCITY_HUMANS_ENABLE les attribue.

La simulation est mise en pause pendant les prises de vue : on place l'habitante prototype et on
lui donne chaque posture ou émotion, exactement comme le ferait la simulation (npc.pose, npc.moving,
npc.feel) ; c'est le vrai code de rendu du jeu (_sync_views -> HumanActor) qui l'anime.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from panda3d.core import ClockObject, Filename, loadPrcFileData  # noqa: E402

os.environ.setdefault("LIVINGCITY_AUDIO", "0")
loadPrcFileData("", "sync-video 0\nwin-size 1280 720")

from livingcity.client.app import Game  # noqa: E402
from livingcity.client.human3d import HumanActor  # noqa: E402
from livingcity.config import GameConfig  # noqa: E402


def run(out: str) -> dict:
    os.makedirs(out, exist_ok=True)
    cfg = GameConfig()
    cfg.ai.provider = "offline"
    cfg.save_path = os.path.join(out, "save.json")
    g = Game(cfg, interactive=False)
    g.hud.toggle_help()
    w, pl = g.world, g.player
    report: dict = {"shots": [], "realistic": dict(g.realistic), "checks": {}}
    if not g.realistic:
        report["error"] = "aucun modèle réaliste : lancez d'abord python tools/build_humans.py"
        return report
    clock = ClockObject.getGlobalClock()
    clock.setMode(ClockObject.MNonRealTime)
    clock.setFrameRate(30)
    times: list[float] = []

    def frames(n: int):
        for _ in range(n):
            t0 = time.perf_counter()
            g.taskMgr.step()
            times.append(time.perf_counter() - t0)

    def still(name: str, cam, look):
        g.camera.setPos(*cam)
        g.camera.lookAt(*look)
        g.graphicsEngine.renderFrame()
        path = os.path.join(out, name + ".png")
        g.win.saveScreenshot(Filename.fromOsSpecific(path))
        report["shots"].append(path)

    w.clock.minutes += ((14.5 - w.clock.hour) % 24) * 60
    frames(5)
    by_model = {m: w.by_id[nid] for nid, m in g.realistic.items()}
    her = by_model.get("proto_f") or next(iter(by_model.values()))
    him = by_model.get("proto_m")
    report["proto"] = {"name": her.name, "age": her.age, "job": her.job_title}
    park = w.city.by_kind["park"][0]
    bx, by, bh = w.city.park_benches(park)[2]

    def place(npc, pos, heading, pose="", moving=False, speed=0.0):
        npc.inside = None
        npc.path = []
        npc.pos = pos
        npc.heading = heading
        npc.pose = pose
        npc.moving = moving
        npc.speed = speed or npc.speed
        npc.partner = None
        npc.talking_to = None
        npc.bubble_until = 0
        npc.injured_until = 0

    # Le joueur se tient à côté du banc ; les prototypes deviennent « actifs » (proches du joueur).
    pl.pos = g._resolve((bx + 4.0, by - 3.0))
    place(her, (bx, by), bh)
    if him:
        place(him, (bx + 2.6, by - 2.2), bh + 2.6)
    frames(3)
    g.paused = True
    for n in (her, him):
        if n and n not in w.active:
            w.active.append(n)
    frames(5)
    view = g.npc_views.get(her.id)
    report["checks"]["view_is_realistic"] = isinstance(view, HumanActor)
    if not isinstance(view, HumanActor):
        return report
    fx, fy = math.cos(bh), math.sin(bh)              # direction du regard

    def front(dist, h, side=0.35, z_look=None, target=None):
        tx, ty = target or her.pos
        return ((tx + fx * dist - fy * side * dist, ty + fy * dist + fx * side * dist, h),
                (tx, ty, z_look if z_look is not None else h - 0.25))

    anims_seen = {}

    stand = (bx + fx * 1.8, by + fy * 1.8)            # devant le banc (assise : sur le banc)

    def pose_shot(name, pose, emotion="neutre", moving=False, speed=0.0, n=24, cam=None, talking=False, pos=None):
        place(her, pos or ((bx, by) if pose == "sit" else stand), bh, pose, moving, speed)
        her.feel(emotion, 0.9, w.clock.minutes, 60)
        if talking:
            her.bubble = "Bonjour ! Belle journée, non ?"
            her.bubble_until = w.real_time + 999
        for _ in range(n):
            if moving:                         # elle avance réellement le long de son regard
                her.pos = (her.pos[0] + fx * speed / 30, her.pos[1] + fy * speed / 30)
            frames(1)
        anims_seen[name] = {"anim": view.anim, "emotion": view.emotion,
                            "face": view._cur["face"], "rate": round(view.actor.getPlayRate(view.anim, "body"), 2)}
        c, l = cam or front(3.2, 1.25, z_look=0.9, target=her.pos)
        still(name, c, l)

    # 1. Plan d'ensemble : la nouvelle habitante au milieu des habitants actuels.
    place(her, (bx, by - 1.6), bh)
    frames(20)
    still("h01_dans_la_ville", (bx + fx * 7 + 4, by + fy * 7 - 3.5, 2.6), (bx, by - 1.6, 1.0))
    # 2. Postures et animations.
    pose_shot("h02_debout_idle", "")
    pose_shot("h03_marche", "", moving=True, speed=1.35, n=40,
              cam=None)
    # caméra latérale pour la marche
    c = (her.pos[0] - fy * 3.4, her.pos[1] + fx * 3.4, 1.2)
    still("h03_marche_profil", c, (her.pos[0], her.pos[1], 0.95))
    pose_shot("h04_course", "", moving=True, speed=4.2, n=30)
    still("h04_course_profil", (her.pos[0] - fy * 3.6, her.pos[1] + fx * 3.6, 1.2), (her.pos[0], her.pos[1], 0.95))
    pose_shot("h05_assise_banc", "sit", cam=front(3.0, 1.3, z_look=0.75, target=(bx, by)))
    pose_shot("h06_telephone", "phone")
    pose_shot("h07_salut", "wave", "joyeux")
    pose_shot("h08_dispute", "argue", "en colère")
    pose_shot("h09_parle", "", "amusé", talking=True)
    pose_shot("h10_blessee", "injured", "effrayé", pos=(bx, by - 1.8),
              cam=((bx + 2.4, by - 1.8 - 2.2, 1.7), (bx, by - 1.8, 0.2)))
    # 3. Expressions du visage (gros plans).
    head_z = 0.15 + view.manifest["head_height"] + 0.07
    for i, emo in enumerate(("neutre", "joyeux", "triste", "en colère", "surpris", "effrayé", "méfiant", "gêné", "amusé")):
        place(her, (bx, by - 1.6), bh)
        her.feel(emo, 0.95, w.clock.minutes, 60)
        frames(20)
        anims_seen[f"visage_{emo}"] = {"face": view._cur["face"]}
        c, l = front(0.78, head_z + 0.02, side=0.2, z_look=head_z - 0.01, target=(bx, by - 1.6))
        still(f"h2{i}_visage_{emo.replace(' ', '_')}", c, l)
    # 4. L'habitant prototype (homme).
    if him:
        mv = g.npc_views.get(him.id)
        place(him, (bx + 1.2, by - 1.6), bh)
        place(her, (bx - 0.2, by - 1.6), bh)
        him.feel("joyeux", 0.8, w.clock.minutes, 60)
        her.feel("amusé", 0.8, w.clock.minutes, 60)
        frames(20)
        report["checks"]["male_is_realistic"] = isinstance(mv, HumanActor)
        still("h30_les_deux_prototypes", (bx + 0.5 + fx * 3.6, by - 1.6 + fy * 3.6, 1.35), (bx + 0.5, by - 1.6, 1.0))
    report["anims"] = anims_seen
    report["frame_ms_mean"] = round(1000 * sum(times) / max(1, len(times)), 1)
    return report


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "showcase_out"
    r = run(out)
    with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
    print(json.dumps(r, ensure_ascii=False, indent=1))
