"""Partie scriptée sans intervention, avec captures d'écran (tests et démonstrations).

Usage : python tools/autoplay.py DOSSIER_SORTIE
Sous Linux sans écran : xvfb-run -a python tools/autoplay.py DOSSIER_SORTIE
"""
from __future__ import annotations

import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from panda3d.core import ClockObject, Filename, loadPrcFileData  # noqa: E402

loadPrcFileData("", "sync-video 0\nwin-size 1280 720")

from livingcity.client.app import Game  # noqa: E402
from livingcity.config import GameConfig  # noqa: E402


def run(out: str) -> dict:
    os.makedirs(out, exist_ok=True)
    cfg = GameConfig()
    cfg.ai.provider = os.environ.get("LIVINGCITY_AI_PROVIDER", "offline")
    cfg.save_path = os.path.join(out, "save.json")
    g = Game(cfg, interactive=False)
    g.hud.toggle_help()
    report: dict = {"shots": [], "frames": 0}
    frame_times: list[float] = []

    clock = ClockObject.getGlobalClock()
    clock.setMode(ClockObject.MNonRealTime)
    clock.setFrameRate(30)

    def frames(n: int):
        for _ in range(n):
            t0 = time.perf_counter()
            g.taskMgr.step()
            frame_times.append(time.perf_counter() - t0)
            report["frames"] += 1

    def shot(name: str):
        frames(2)
        path = os.path.join(out, name + ".png")
        g.win.saveScreenshot(Filename.fromOsSpecific(path))
        report["shots"].append(path)

    frames(30)
    shot("01_arrivee_parc")
    # Se rendre au trottoir le plus fréquenté et attendre quelqu'un.
    g.cam_pitch = -18
    g.cam_dist = 9
    target = None
    for _ in range(600):
        frames(1)
        cands = [n for n in g.world.active if not n.inside and not n.talking_to and n.activity != "chase"]
        if cands:
            target = min(cands, key=lambda n: math.dist(n.pos, g.player.pos))
            if math.dist(target.pos, g.player.pos) < 40:
                break
    assert target is not None, "aucun PNJ visible"
    # Le joueur rejoint le PNJ.
    for _ in range(400):
        dx, dy = target.pos[0] - g.player.pos[0], target.pos[1] - g.player.pos[1]
        if math.hypot(dx, dy) < 1.8:
            break
        g.cam_yaw = math.degrees(math.atan2(dy, dx)) - 90
        g.keys["forward"] = True
        g.keys["run"] = True
        frames(1)
    g.keys.clear()
    frames(5)
    shot("02_rencontre_pnj")
    ok = g.start_dialogue(target)
    report["dialogue_started"] = ok
    replies = []
    if ok:
        for line in ["Bonjour ! Je m'appelle Alex, je viens d'arriver.", "Tu fais quoi dans la vie ?",
                     "Où est le café le plus proche ?"]:
            g._submit_chat(line)
            for _ in range(900):
                frames(1)
                if not g.talk_lines[-1].endswith(" : …"):
                    break
            replies.append(g.talk_lines[-1])
        shot("03_dialogue")
        g.end_dialogue()
    report["replies"] = replies
    report["npc_knows_name"] = g.world.known_name(target, g.player)
    g.inspect = True
    g.focus_npc = target
    frames(3)
    shot("04_fiche_pnj")
    g.inspect = False
    g.hud.hide_card()
    # Monter dans une voiture garée et conduire.
    parked = min((c for c in g.world.traffic.cars.values() if c.driver is None), key=lambda c: math.dist(c.pos, g.player.pos))
    g.player.pos = (parked.pos[0] + 2.5, parked.pos[1])
    frames(3)
    g.focus_car = parked
    g.toggle_car()
    report["in_car"] = g.player.vehicle
    g.keys["forward"] = True
    frames(90)
    g.keys.clear()
    shot("05_conduite")
    g.toggle_car()
    # Carte, puis passage à la nuit.
    g.hud.toggle_big_map()
    shot("06_carte")
    g.hud.toggle_big_map()
    g.world.clock.minutes += (22 - g.world.clock.hour) % 24 * 60
    for _ in range(3):
        frames(20)
    g.cam_pitch = -8
    shot("07_nuit")
    # Sauvegarde / chargement.
    g.save()
    g.load()
    report["clock"] = g.world.clock.label()
    report["avg_frame_ms"] = round(1000 * sum(frame_times) / len(frame_times), 2)
    report["visible_npcs"] = len(g.npc_views)
    g.destroy()
    return report


if __name__ == "__main__":
    import json
    print(json.dumps(run(sys.argv[1] if len(sys.argv) > 1 else "autoplay_out"), ensure_ascii=False, indent=1))
