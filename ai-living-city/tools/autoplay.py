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

os.environ.setdefault("LIVINGCITY_AUDIO", "0")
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

    def still(name: str, cam, look):
        """Capture avec une caméra posée à la main (plans de démonstration)."""
        frames(1)
        g.camera.setPos(*cam)
        g.camera.lookAt(*look)
        g.graphicsEngine.renderFrame()
        path = os.path.join(out, name + ".png")
        g.win.saveScreenshot(Filename.fromOsSpecific(path))
        report["shots"].append(path)
        g._cam_snap = True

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
    # ------------------------------------------------------------------ V2
    w, pl = g.world, g.player
    w.clear_wanted(pl)

    def set_hour(h: float):
        w.clock.minutes += ((h - w.clock.hour) % 24) * 60
        frames(3)

    def goto(pos):
        pl.pos = g._resolve(pos)
        frames(4)

    # Interactions avec un habitant (menu R).
    cands = [n for n in w.active if not n.inside and n.activity not in ("chase", "sleep") and not n.chase]
    npc = min(cands, key=lambda n: math.dist(n.pos, pl.pos))
    goto((npc.pos[0] + 1.2, npc.pos[1]))
    g.cam_yaw = math.degrees(math.atan2(npc.pos[1] - pl.pos[1], npc.pos[0] - pl.pos[0])) - 90
    frames(2)
    g.focus_npc = npc
    g.open_interactions()
    report["interaction_menu"] = [k for k, _ in g.interact_options]
    shot("08_menu_interactions")
    results = {}
    for action in ("greet", "compliment", "help"):
        g.focus_npc = npc
        g.open_interactions()
        res = g.do_interaction(action)
        results[action] = res.get("text", "")
        frames(2)
    report["interactions"] = results
    report["interaction_emotion"] = npc.current_emotion(w.clock.minutes)
    shot("09_interaction")

    # Conversation spontanée entre deux habitants (directeur de conversations).
    g.director.interval = 1.0
    talk = None
    for _ in range(900):
        frames(1)
        for c in w.convos.values():
            a, b = w.by_id[c["a"]], w.by_id[c["b"]]
            if not a.inside and c["i"] >= 1:
                talk = (a, b, c)
                break
        if talk:
            break
    if talk:
        a, b, c = talk
        mx, my = (a.pos[0] + b.pos[0]) / 2, (a.pos[1] + b.pos[1]) / 2
        ux, uy = b.pos[0] - a.pos[0], b.pos[1] - a.pos[1]
        L = math.hypot(ux, uy) or 1.0
        nx, ny = -uy / L, ux / L                     # perpendiculaire : on les voit de profil
        goto((mx + nx * 6, my + ny * 6))
        frames(25)
        report["npc_conversation"] = {"a": a.name, "b": b.name, "topic": c.get("topic"), "lines": [t for _, t in c["lines"]]}
        side = 1 if not w.city.on_road((mx + nx * 3.2, my + ny * 3.2)) else -1
        still("10_conversation_pnj", (mx + nx * 3.4 * side, my + ny * 3.4 * side, 1.75), (mx, my, 1.35))
    report["director"] = dict(g.director.stats)

    # Gros plan : visages et expressions.
    near = sorted((n for n in w.active if not n.inside), key=lambda n: math.dist(n.pos, pl.pos))[:1]
    if near:
        n = near[0]
        n.feel("joyeux", 0.8, w.clock.minutes, 30)
        goto((n.pos[0] + 5, n.pos[1] - 5))
        frames(12)
        hx, hy = math.cos(n.heading), math.sin(n.heading)
        view = g.npc_views.get(n.id)
        z = 1.62 * (view.scale if view else 1.0)
        still("11_gros_plan", (n.pos[0] + hx * 1.25 + hy * 0.3, n.pos[1] + hy * 1.25 - hx * 0.3, z), (n.pos[0], n.pos[1], z - 0.06))

    # Intérieur et emploi : serveur au café.
    set_hour(7.9)
    cafe = w.city.by_kind["cafe"][0]
    goto(w._outside_of(cafe))
    entered = g.enter_building(cafe)
    report["entered_cafe"] = entered and pl.inside == cafe.id
    frames(10)
    shot("12_interieur_cafe")
    report["job_apply"] = w.command(pl.id, "building_action", building_id=cafe.id, action="apply_job")
    report["shift_start"] = w.command(pl.id, "building_action", building_id=cafe.id, action="start_shift")
    served, money0 = 0, pl.money
    # Le serveur se tient derrière le comptoir, face aux clients ; la caméra est côté salle.
    it = w.interiors[cafe.id]
    staff = [sp for sp in it.spots if sp.kind == "staff"]
    free = [sp for sp in staff if sp.taken_by is None] or staff
    pl.ipos = (free[-1].x + 0.9, free[-1].y)
    pl.iheading = -math.pi / 2
    g.cam_yaw, g.cam_pitch, g.cam_dist = 0.0, -14, 5.0
    shot_done = False
    for _ in range(1500):
        frames(1)
        if pl.orders and not shot_done and len(w.occupants(cafe.id)) >= 2:
            g.open_menu(cafe)
            frames(2)
            shot("13_service_commandes")
            g.close_menu()
            shot_done = True
        for o in list(pl.orders):
            msg = w.command(pl.id, "building_action", building_id=cafe.id, action=f"serve:{o['item']}")
            served += 1
        if served >= 3:
            break
    report["served"] = served
    report["shift_end"] = w.command(pl.id, "building_action", building_id=cafe.id, action="end_shift")
    report["wage_earned"] = round(pl.money - money0, 1)
    # Sortie par la porte, à pied.
    it = w.interiors[cafe.id]
    pl.ipos = (it.door[0], 1.0)
    g.cam_yaw = 180.0
    g.keys["forward"] = True
    for _ in range(60):
        frames(1)
        if not pl.inside:
            break
    g.keys.clear()
    report["exited_by_door"] = pl.inside is None
    frames(3)

    # Logement : louer un studio, y entrer, dormir.
    set_hour(21.0)
    apt = w.city.by_kind["apartment"][0]
    pl.money = max(pl.money, 200)
    goto(w._outside_of(apt))
    report["rent"] = w.command(pl.id, "building_action", building_id=apt.id, action="rent")
    report["entered_home"] = g.enter_building(apt)
    g.cam_yaw, g.cam_pitch, g.cam_dist = 0.0, -25, 3.6
    frames(8)
    shot("14_appartement")
    t0 = w.clock.minutes
    report["sleep"] = w.command(pl.id, "building_action", building_id=apt.id, action="sleep")
    report["slept_minutes"] = round(w.clock.minutes - t0)
    g.exit_building()
    frames(3)

    # Police : voiture avec gyrophare envoyée quand on est recherché.
    set_hour(14.0)
    station = w.city.by_kind["police"][0]
    far = max((b for b in w.city.buildings.values() if b.kind != "park"), key=lambda b: math.dist(b.door, station.door))
    goto(w._outside_of(far))
    pl.wanted = 3
    w._dispatch(pl)
    car = None
    report["police_car_spawned"] = False
    report["police_car_shot"] = False
    report["police_outcome"] = None
    for _ in range(2400):
        frames(1)
        pl.last_seen_by_police = w.real_time
        cars = [c for c in w.traffic.cars.values() if c.police]
        report["police_car_spawned"] |= bool(cars)
        if _ % 120 == 0:
            report.setdefault("police_trace", []).append(
                (round(w.real_time), pl.wanted, [round(math.dist(c.pos, pl.pos)) for c in cars]))
        if pl.wanted == 0:
            report["police_outcome"] = "arrêté (agents à pied ou équipage)"
            break
        if cars and not report["police_car_shot"] and math.dist(cars[0].pos, pl.pos) < 200 and cars[0].id in g.car_views:
            car = cars[0]
            if car.seg == "edge":
                # Caméra placée derrière la voiture en approche (sirène, gyrophare).
                hx, hy = math.cos(car.heading), math.sin(car.heading)
                g.camera.setPos(car.pos[0] - hx * 9 + hy * 2.5, car.pos[1] - hy * 9 - hx * 2.5, 3.2)
                g.camera.lookAt(car.pos[0] + hx * 4, car.pos[1] + hy * 4, 1.0)
                g.graphicsEngine.renderFrame()
                path = os.path.join(out, "15_voiture_police.png")
                g.win.saveScreenshot(Filename.fromOsSpecific(path))
                report["shots"].append(path)
                report["police_car_shot"] = True
                g._cam_snap = True
        if cars and cars[0].driver is None:
            report["police_outcome"] = "voiture garée, l'équipage descend"
            frames(20)
            dx, dy = cars[0].pos[0] - pl.pos[0], cars[0].pos[1] - pl.pos[1]
            L = math.hypot(dx, dy) or 1.0
            still("16_equipage_police", (pl.pos[0] - dx / L * 4 + dy / L * 1.5, pl.pos[1] - dy / L * 4 - dx / L * 1.5, 2.3),
                  (cars[0].pos[0], cars[0].pos[1], 1.0))
            break
    report["police_car"] = report["police_car_shot"]
    w.clear_wanted(pl)
    g.cam_pitch, g.cam_dist = -12, 6
    frames(5)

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
    if g.voices is not None:
        report["voices"] = {"status": g.voices.status, **g.voices.stats}
    g.destroy()
    return report


if __name__ == "__main__":
    import json
    print(json.dumps(run(sys.argv[1] if len(sys.argv) > 1 else "autoplay_out"), ensure_ascii=False, indent=1))
