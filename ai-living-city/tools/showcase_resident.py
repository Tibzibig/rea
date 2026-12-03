"""Le premier habitant importé (FBX) dans la ville : captures, animations vues, IA, collisions, performance.

Usage : xvfb-run -a python tools/showcase_resident.py DOSSIER_SORTIE [MODELE]
        xvfb-run -a python tools/showcase_resident.py DOSSIER_SORTIE --bench   (temps d'image seul)
Prérequis : python tools/import_character.py FICHIER.fbx (modèle construit dans humans/).

Contrairement à showcase_humans.py, l'habitant n'est pas « posé » : c'est la simulation qui le
conduit (emploi du temps, trajets, rencontres). Le script suit l'habitant avec le joueur pour qu'il
reste visible, relève les animations réellement jouées et vérifie qu'il ne traverse aucun bâtiment.
Seules quelques scènes (gros plan, comparaison, rotation sur place) le placent explicitement.
"""
from __future__ import annotations

import collections
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from panda3d.core import ClockObject, Filename, loadPrcFileData  # noqa: E402

os.environ.setdefault("LIVINGCITY_AUDIO", "0")
loadPrcFileData("", "sync-video 0\nwin-size 1280 720")

from livingcity.client.actors import HumanView  # noqa: E402
from livingcity.client.app import Game  # noqa: E402
from livingcity.client.human3d import HumanActor  # noqa: E402
from livingcity.config import GameConfig  # noqa: E402


def _inside_solid(solids, pos) -> bool:
    return any(x0 + 0.05 < pos[0] < x1 - 0.05 and y0 + 0.05 < pos[1] < y1 - 0.05 for x0, y0, x1, y1 in solids)


def run(out: str, model: str = "meshy_m", bench: bool = False) -> dict:
    os.makedirs(out, exist_ok=True)
    cfg = GameConfig()
    cfg.ai.provider = "offline"
    cfg.save_path = os.path.join(out, "save.json")
    g = Game(cfg, interactive=False)
    g.hud.toggle_help()
    w, pl = g.world, g.player
    report: dict = {"realistic": dict(g.realistic), "shots": [], "checks": {}, "problems": []}
    clock = ClockObject.getGlobalClock()
    clock.setMode(ClockObject.MNonRealTime)
    clock.setFrameRate(30)
    times: list[float] = []

    def frames(n: int, follow=None):
        for _ in range(n):
            if follow is not None and not follow.inside:
                # Le joueur reste à quelques mètres : l'habitant est « actif » et donc dessiné.
                pl.inside = None
                pl.pos = g._resolve((follow.pos[0] + 3.0, follow.pos[1] + 2.0))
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

    mine = [nid for nid, m in g.realistic.items() if m == model]
    if not mine and bench and os.environ.get("LIVINGCITY_HUMANS3D") == "0":
        mine = [os.environ.get("LIVINGCITY_BENCH_NPC", "npc:0")]      # même habitant, apparence géométrique
    if not mine:
        report["error"] = f"modèle {model} absent ou non attribué (python tools/import_character.py …)"
        return report
    him = w.by_id[mine[0]]
    report["resident"] = {"id": him.id, "name": him.name, "age": him.age, "job": him.job_title,
                          "gender": him.gender, "traits": {k: round(v, 2) for k, v in vars(him.traits).items()}
                          if hasattr(him.traits, "__dict__") else str(him.traits)}
    report["checks"]["prototypes_off_by_default"] = not any(m.startswith("proto_") for m in g.realistic.values()) \
        or bool(os.environ.get("LIVINGCITY_HUMANS_ENABLE") or os.environ.get("LIVINGCITY_PROTO"))
    report["checks"]["one_realistic_resident"] = len(g.realistic) == 1
    solids = w.city.solid_rects()

    # 1. On avance le temps (x16) jusqu'à ce que l'habitant marche dans la rue, conduit par son IA.
    g.time_mult = 16
    w.clock.minutes += ((7.5 - w.clock.hour) % 24) * 60
    acts = collections.Counter()
    for _ in range(4000):
        frames(1, follow=him)
        acts[him.activity] += 1
        if not him.inside and him.moving and him.path and len(him.path) > 3:
            break
    g.time_mult = 1
    report["street_found_at"] = round(w.clock.hour, 2)
    if bench:
        frames(30, follow=him)
        times.clear()
        frames(150, follow=him)
        report["frame_ms_mean"] = round(1000 * sum(times) / len(times), 1)
        report["frame_ms_p95"] = round(1000 * sorted(times)[int(0.95 * len(times))], 1)
        report["realistic_views"] = sum(isinstance(v, HumanActor) for v in g.npc_views.values())
        report["views"] = len(g.npc_views)
        return report

    # 2. Il vit sa vie : on le suit en temps réel (x1), on relève les animations jouées.
    view = None
    seen = collections.Counter()
    off_path = []
    for i in range(900):
        frames(1, follow=him)
        view = g.npc_views.get(him.id)
        if not him.inside and _inside_solid(solids, him.pos):
            off_path.append((round(him.pos[0], 2), round(him.pos[1], 2)))
        if isinstance(view, HumanActor):
            seen[view.anim] += 1
            if i in (120, 420) and not him.inside:
                hx, hy = him.pos
                fx, fy = math.cos(him.heading), math.sin(him.heading)
                still(f"r0{1 if i == 120 else 2}_il_vit_sa_vie", (hx + fx * 4 - fy * 2.5, hy + fy * 4 + fx * 2.5, 1.9),
                      (hx, hy, 1.0))
    report["checks"]["view_is_realistic"] = isinstance(view, HumanActor)
    report["anims_seen_live"] = dict(seen)
    report["activities_before"] = dict(acts)
    report["activity_now"] = him.activity

    # 3. Rotation sur place (le corps pivote : piétinement) — scène placée, simulation en pause.
    g.paused = True

    def place(pos, heading, pose=""):
        him.inside = None
        him.path = []
        him.pos = pos
        him.heading = heading
        him.pose = pose
        him.moving = False
        him.partner = None
        him.talking_to = None
        him.bubble_until = 0
        him.injured_until = 0
        if him not in w.active:
            w.active.append(him)

    park = w.city.by_kind["park"][0]
    bx, by, bh = w.city.park_benches(park)[2]
    spot = (bx, by - 1.6)
    pl.pos = g._resolve((bx + 4.0, by - 3.0))
    place(spot, bh)
    frames(20)
    view = g.npc_views.get(him.id)
    turn = {}
    for label, dh in (("gauche", math.pi / 2), ("droite", -math.pi / 2)):
        place(spot, him.heading + dh)
        frames(3)
        turn[label] = view.anim
        frames(25)
        turn[label + "_apres"] = view.anim
    report["turn_in_place"] = turn

    # 4. Conversation avec le joueur : l'IA existante répond, se souvient et ajuste la relation.
    place(spot, bh)
    frames(45)                                   # il finit de se retourner avant de parler
    pl.pos = (spot[0] + 1.0, spot[1])
    w._recompute_tiers()
    rel0 = w.relations.get(him.id, pl.id)
    before = rel0.affinity if rel0 else 0.0     # aucune relation : premier contact
    r1 = w.command(pl.id, "interact", npc_id=him.id, action="compliment")
    r2 = w.command(pl.id, "interact", npc_id=him.id, action="help")
    after = w.relations.get(him.id, pl.id).affinity
    report["talk"] = {"compliment": r1.get("text") if isinstance(r1, dict) else str(r1),
                      "help": r2.get("text") if isinstance(r2, dict) else str(r2),
                      "affinity_before": round(before, 1), "affinity_after": round(after, 1),
                      "memories_about_player": [m.text for m in him.memory.about(pl.id)][:4],
                      "emotion": him.current_emotion(w.clock.minutes)}
    him.bubble = (r1.get("text") if isinstance(r1, dict) else "") or "Bonjour !"
    him.bubble_until = w.real_time + 999
    frames(3)
    turn_to_player = view.anim                   # il se tourne vers le joueur…
    frames(40)
    talk_anim = view.anim                        # … puis parle
    fx, fy = math.cos(bh), math.sin(bh)
    report["talk"]["faces_player"] = abs((math.atan2(pl.pos[1] - spot[1], pl.pos[0] - spot[0]) - him.heading + math.pi)
                                         % (2 * math.pi) - math.pi) < 0.35
    mx, my = (spot[0] + pl.pos[0]) / 2, (spot[1] + pl.pos[1]) / 2       # de profil, entre les deux
    nx, ny = -(pl.pos[1] - spot[1]), pl.pos[0] - spot[0]
    still("r03_conversation", (mx + nx * 3.5, my + ny * 3.5, 2.1), (mx, my, 1.45))
    report["talk"]["anim"] = talk_anim
    report["talk"]["anim_while_turning"] = turn_to_player
    him.bubble_until = 0

    # 5. Gros plan et comparaison avec les habitants actuels (géométriques) : le joueur s'écarte.
    pl.pos = g._resolve((spot[0] - 6.0 * fy, spot[1] + 6.0 * fx))
    place(spot, bh)
    frames(45)
    still("r04_gros_plan", (spot[0] + fx * 0.9 + 0.2, spot[1] + fy * 0.9, 1.68), (spot[0], spot[1], 1.62))
    still("r05_en_pied", (spot[0] + fx * 3.0 + 0.6, spot[1] + fy * 3.0, 1.2), (spot[0], spot[1], 0.95))
    other = next((n for n in w.active if n is not him and not n.inside and not isinstance(g.npc_views.get(n.id), HumanActor)
                  and isinstance(g.npc_views.get(n.id), HumanView)), None)
    if other:
        oth = {"pos": other.pos, "heading": other.heading, "path": other.path, "pose": other.pose, "moving": other.moving}
        other.pos = (spot[0] - 1.1 * fy, spot[1] + 1.1 * fx)
        other.heading, other.path, other.pose, other.moving = bh, [], "", False
        frames(10)
        mid = (spot[0] - 0.55 * fy, spot[1] + 0.55 * fx)
        still("r06_comparaison_ancien_habitant", (mid[0] + fx * 4.0, mid[1] + fy * 4.0, 1.4), (mid[0], mid[1], 0.95))
        report["comparison_with"] = {"name": other.name, "view": type(g.npc_views[other.id]).__name__}
        for k, v in oth.items():
            setattr(other, k, v)
    report["checks"]["never_inside_buildings_live"] = not off_path
    if off_path:
        report["problems"].append(f"positions dans un bâtiment : {off_path[:5]}")
    report["frame_ms_mean"] = round(1000 * sum(times) / max(1, len(times)), 1)
    return report


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = args[0] if args else "resident_out"
    r = run(out, args[1] if len(args) > 1 else "meshy_m", bench="--bench" in sys.argv)
    with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=1, default=str)
    print(json.dumps(r, ensure_ascii=False, indent=1, default=str))
