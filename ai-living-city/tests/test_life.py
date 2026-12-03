"""Tests des systèmes de la version 2 : intérieurs, interactions, métiers, logement,
feux piétons, police en voiture, disputes, conversations entre habitants."""
import math

import pytest

from livingcity.config import SimConfig
from livingcity.sim.jobs import JOBS
from livingcity.sim.world import WorldSim


def run(world, real_seconds, dt=0.25):
    for _ in range(int(real_seconds / dt)):
        world.update(dt)


def fresh(seed=11, population=160, hour=8.0):
    w = WorldSim(SimConfig(seed=seed, population=population, start_hour=hour))
    p = w.add_player("Alex")
    return w, p


def put_next_to(w, p, npc):
    """Place le joueur à côté d'un habitant dans la rue."""
    if npc.inside:
        w._unseat(npc)
        npc.pos = w._outside_of(w.city.buildings[npc.inside])
        npc.inside = None
    npc.path = []
    npc.activity, npc.until = "idle", w.clock.minutes + 60
    p.inside = None
    p.pos = (npc.pos[0] + 1.0, npc.pos[1])
    w._recompute_tiers()


def test_every_indoor_npc_has_a_place_inside():
    w, p = fresh()
    run(w, 200)       # ~1 h de jeu : chacun a rejoint son poste
    inside = [n for n in w.npcs if n.inside]
    assert inside, "personne n'est à l'intérieur ?"
    for n in inside:
        it = w.interiors[n.inside]
        x, y, h, pose = n.ipos
        assert 0 < x < it.w and 0 < y < it.d, (n.name, n.ipos)
        assert pose in ("stand", "sit", "lie", "work")
    # Personne ne partage une même place.
    taken = [(it.building_id, s.x, s.y) for it in w.interiors.values() for s in it.spots if s.taken_by]
    assert len(taken) == len(set(taken))
    # Ceux qui dorment sont couchés dans un lit, les employés à leur poste.
    sleepers = [n for n in inside if n.activity == "sleep"]
    workers = [n for n in inside if n.activity == "work"]
    assert all(n.ipos[3] == "lie" for n in sleepers if any(s.taken_by == n.id for s in w.interiors[n.inside].spots))
    assert workers and sum(n.ipos[3] == "work" for n in workers) >= len(workers) * 0.8


def test_player_enters_cafe_and_talks_to_staff_inside():
    w, p = fresh()
    run(w, 200)
    cafe = max(w.city.by_kind["cafe"], key=lambda c: sum(n.workplace == c.id for n in w.occupants(c.id)))
    p.pos = cafe.door
    ok, msg = w.command(p.id, "enter_building", building_id=cafe.id)
    assert ok, msg
    assert p.inside == cafe.id
    staff = [n for n in w.occupants(cafe.id) if n.workplace == cafe.id]
    assert staff, "le café devrait avoir du personnel à 8h"
    s = staff[0]
    p.ipos = (s.ipos[0], s.ipos[1] - 1.0)
    assert w.nearest_npc_for(p, 3.0) is not None
    assert w.command(p.id, "start_talk", npc_id=s.id)
    # Une maison privée est fermée au joueur.
    home = next(b for b in w.city.buildings.values() if b.kind == "home")
    w.command(p.id, "exit_building")
    assert p.inside is None
    p.pos = home.door
    ok, msg = w.command(p.id, "enter_building", building_id=home.id)
    assert not ok and "privé" in msg


def test_interactions_change_relations_emotions_and_memory():
    w, p = fresh()
    run(w, 10)
    npc = next(n for n in w.npcs if n.job_kind != "police" and n.age < 60)
    put_next_to(w, p, npc)
    p.money = 100
    r = w.command(p.id, "interact", npc_id=npc.id, action="gift")
    assert r["ok"] and p.money == 90
    rel = w.relations.get(npc.id, p.id)
    assert rel.affinity > 0
    assert npc.memory.about(p.id)
    assert npc.current_emotion(w.clock.minutes) in ("joyeux", "surpris")
    before = w.relations.get(npc.id, p.id).affinity
    r = w.command(p.id, "interact", npc_id=npc.id, action="insult")
    assert r["ok"] and r["effect"] == "bad"
    assert w.relations.get(npc.id, p.id).affinity <= before - 15
    assert npc.current_emotion(w.clock.minutes) in ("en colère", "triste")
    assert any(m.kind == "insult" for m in npc.memory.about(p.id))
    # Trop de compliments rend méfiant.
    for _ in range(3):
        r = w.command(p.id, "interact", npc_id=npc.id, action="compliment")
    assert r["effect"] == "bad"
    # Demander un conseil donne une information utile (métiers, logement…).
    r = w.command(p.id, "interact", npc_id=npc.id, action="help")
    assert r["ok"] and len(r["text"]) > 15


def test_invite_for_coffee_npc_follows_and_bond_grows():
    w, p = fresh(hour=9.5)
    run(w, 10)
    cands = [n for n in w.npcs if n.workplace is None and n.age < 70 and n.activity != "sleep"]
    npc = max(cands, key=lambda n: n.traits["extraversion"])
    put_next_to(w, p, npc)
    w.relations.adjust(npc.id, p.id, affinity=40, familiarity=20)
    r = w.command(p.id, "interact", npc_id=npc.id, action="invite")
    assert r["ok"] and npc.follow == p.id, r
    cafe = w.city.nearest("cafe", p.pos)
    # Le joueur marche jusqu'au café : l'invité suit.
    path = w.city.path_from_point(p.pos, cafe)
    for pt in path:
        while math.dist(p.pos, pt) > 0.1:
            d = math.dist(p.pos, pt)
            step = min(d, 1.4 * 0.25)
            p.pos = (p.pos[0] + (pt[0] - p.pos[0]) / d * step, p.pos[1] + (pt[1] - p.pos[1]) / d * step)
            w.update(0.25)
    assert math.dist(npc.pos, p.pos) < 6, "l'invité devrait suivre le joueur"
    ok, _ = w.command(p.id, "enter_building", building_id=cafe.id)
    assert ok
    w.update(0.25)
    assert npc.inside == cafe.id
    p.money = 50
    aff = w.relations.get(npc.id, p.id).affinity
    msg = w.command(p.id, "building_action", building_id=cafe.id, action="coffee_with")
    assert "café avec" in msg, msg
    assert w.relations.get(npc.id, p.id).affinity >= aff + 10
    assert npc.follow is None and npc.activity == "socialize"
    assert any("café" in m.text for m in npc.memory.about(p.id))


def test_job_full_shift_with_orders_wages_warnings_and_firing():
    w, p = fresh(hour=7.9)
    cafe = w.city.by_kind["cafe"][0]
    p.pos = cafe.door
    w.command(p.id, "enter_building", building_id=cafe.id)
    msg = w.command(p.id, "building_action", building_id=cafe.id, action="apply_job")
    assert "Embauché" in msg and p.job == "serveur"
    msg = w.command(p.id, "building_action", building_id=cafe.id, action="start_shift")
    assert p.on_shift, msg
    money0 = p.money
    served = 0
    # Une heure de jeu : on sert correctement chaque commande.
    end = w.clock.minutes + 60
    while w.clock.minutes < end:
        w.update(0.25)
        for o in list(p.orders):
            w.command(p.id, "building_action", building_id=cafe.id, action=f"serve:{o['item']}")
            served += 1
    assert served >= 4 and p.shift_served == served
    assert p.warnings == 0
    # Erreurs répétées -> avertissement.
    while len(p.orders) == 0:
        w.update(0.25)
    wrong = next(i for i in JOBS["serveur"].items if i != p.orders[0]["item"] and all(o["item"] != i for o in p.orders))
    for _ in range(3):
        w.command(p.id, "building_action", building_id=cafe.id, action=f"serve:{wrong}")
    assert p.warnings == 1
    # Partir avant la fin : paye au prorata + avertissement.
    msg = w.command(p.id, "building_action", building_id=cafe.id, action="end_shift")
    assert "payées" in msg and p.warnings == 2 and not p.on_shift
    assert p.money > money0 + 14       # au moins une heure payée
    # Clients ignorés : troisième avertissement = licenciement.
    w.command(p.id, "building_action", building_id=cafe.id, action="start_shift")
    end = w.clock.minutes + 240
    while w.clock.minutes < end and p.job:
        w.update(0.25)
    assert p.job is None and not p.on_shift, "le joueur aurait dû être licencié"


def test_rent_apartment_sleep_skips_time_and_city_keeps_living():
    w, p = fresh(hour=21.0)
    apt = w.city.by_kind["apartment"][0]
    p.pos = apt.door
    p.money = 200
    menu = dict(w.command(p.id, "building_menu", building_id=apt.id))
    assert "rent" in menu
    w.command(p.id, "building_action", building_id=apt.id, action="rent")
    assert p.home == apt.id and p.money == 110
    ok, _ = w.command(p.id, "enter_building", building_id=apt.id)
    assert ok
    p.energy = 10
    acts_before = [n.activity for n in w.npcs]
    t0 = w.clock.minutes
    msg = w.command(p.id, "building_action", building_id=apt.id, action="sleep")
    assert "dormi" in msg
    assert w.clock.minutes - t0 == pytest.approx(480)
    assert p.energy == 100
    changed = sum(a != n.activity for a, n in zip(acts_before, w.npcs))
    assert changed > len(w.npcs) * 0.3, "la ville doit avoir vécu pendant la nuit"
    assert w.clock.hour == pytest.approx(5.0)
    # Provisions : courses puis repas à la maison.
    p.groceries = 1
    p.hunger = 80
    w.command(p.id, "building_action", building_id=apt.id, action="eat_home")
    assert p.groceries == 0 and p.hunger == 40


def test_pedestrians_wait_for_the_light():
    w, p = fresh()
    city = w.city
    # Un passage piéton : coin (0,0,1) -> coin (1,0,0), on marche selon x (route nord-sud).
    a, b = city.corner(0, 0, 1), city.corner(1, 0, 0)
    node = w.traffic.nearest_node(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
    t_red = next(t / 10 for t in range(300) if w.traffic.light(node, "ns", t / 10) == "red")
    t_green = next(t / 10 for t in range(300) if w.traffic.light(node, "ns", t / 10) == "green")
    w.traffic.time = t_green
    assert w.must_wait_light(a, b)
    w.traffic.time = t_red
    assert not w.must_wait_light(a, b)
    # Pas d'attente sur le trottoir (pas de route traversée).
    assert not w.must_wait_light(city.corner(0, 0, 0), city.corner(0, 0, 1))
    # Un habitant réel s'arrête au bord puis traverse quand le feu passe au rouge pour les voitures.
    npc = w.npcs[0]
    w._unseat(npc)
    npc.inside, npc.pos, npc.path, npc.until, npc.tier = None, a, [b], math.inf, 0
    w.traffic.time = t_green
    w._walk(npc, 1.0)
    assert npc.pos == a and npc.pose == "wait"
    w.traffic.time = t_red
    w._walk(npc, 1.0)
    assert npc.pos != a


def test_police_car_chases_fleeing_driver_and_crew_steps_out():
    w, p = fresh()
    run(w, 5)
    station = w.city.by_kind["police"][0]
    far = max(w.city.buildings.values(), key=lambda b: math.dist(b.door, station.door))
    p.pos = w._outside_of(far)
    w._recompute_tiers()
    p.wanted = 3
    w._dispatch(p)
    run(w, 2)
    cars = [c for c in w.traffic.cars.values() if c.police]
    assert cars, "une voiture de police doit être envoyée"
    car = cars[0]
    crew = [n for n in w.npcs if n.in_vehicle == car.id]
    assert crew and car.siren
    d0 = math.dist(car.pos, p.pos)
    for _ in range(400):
        w.update(0.25)
        p.last_seen_by_police = w.real_time
        if car.driver is None:
            break
    assert car.driver is None, f"la voiture n'a pas rejoint le joueur ({math.dist(car.pos, p.pos):.0f} m, départ {d0:.0f} m)"
    assert not any(n.in_vehicle == car.id for n in w.npcs), "l'équipage descend"
    # Fin de la poursuite : la voiture disparaît quand le joueur s'éloigne.
    w.clear_wanted(p)
    p.pos = (p.pos[0] + 200, p.pos[1])
    run(w, 1)
    assert car.id not in w.traffic.cars


def test_dispute_and_police_intervention():
    w, p = fresh(hour=10)
    run(w, 5)
    a, b = [n for n in w.npcs if n.job_kind != "police" and n.activity != "sleep"][:2]
    park = w.park
    for n, dx in ((a, 0), (b, 1.2)):
        w._unseat(n)
        n.inside, n.path, n.pos = None, [], (park.door[0] + dx, park.door[1] + 3)
        n.activity, n.until = "stroll", w.clock.minutes + 120
    p.pos = (park.door[0], park.door[1] - 5)
    cop = next(n for n in w.npcs if n.job_kind == "police")
    w._unseat(cop)
    cop.inside, cop.pos, cop.activity, cop.path, cop.chase = None, (park.door[0] + 30, park.door[1] - 3), "patrol", [], None
    cop.until = w.clock.minutes + 300
    w._recompute_tiers()
    iid = w.start_dispute(a, b)
    assert w.incidents[iid]["cop"] is not None
    assert a.current_emotion(w.clock.minutes) == "en colère"
    assert w.relations.get(a.id, b.id).affinity < 0
    events = [e.text for e in w.drain_events()]
    assert any("dispute" in t for t in events)
    responder = w.by_id[w.incidents[iid]["cop"]]
    for _ in range(240):
        w.update(0.25)
        if iid not in w.incidents:
            break
    assert iid not in w.incidents
    assert a.partner is None and b.partner is None
    assert any("police" in m.text for m in a.memory.about(responder.id))


def test_npc_conversation_plays_lines_and_builds_relationship():
    w, p = fresh(hour=10)
    run(w, 3)
    a, b = [n for n in w.npcs if n.job_kind != "police" and n.activity != "sleep"][2:4]
    for n, dx in ((a, 0), (b, 1.5)):
        w._unseat(n)
        n.inside, n.path, n.pos = None, [], (w.park.door[0] + dx, w.park.door[1] + 4)
        n.activity, n.until = "stroll", w.clock.minutes + 200
    p.pos = (w.park.door[0], w.park.door[1])
    w._recompute_tiers()
    fam0 = w.relations.get(a.id, b.id).familiarity if w.relations.get(a.id, b.id) else 0
    lines = [(a.id, "Salut, ça va ?"), (b.id, "Très bien, et toi ?"), (a.id, "Tranquille.")]
    assert w.start_npc_conversation(a, b, lines, "la météo")
    w.drain_events()
    said = []
    for _ in range(80):
        w.update(0.25)
        said += [e.text for e in w.drain_events() if e.kind == "npc_talk"]
    assert said == [t for _, t in lines]
    assert a.partner is None and b.partner is None
    assert w.relations.get(a.id, b.id).familiarity > fam0
    assert any(m.kind == "talk" and m.about == b.id for m in a.memory.episodes)


def test_new_daily_activities_appear():
    w = WorldSim(SimConfig(seed=5, population=240, start_hour=6.0))
    w.add_player("Obs")
    seen = set()
    poses = set()
    while w.clock.minutes < 21 * 60:
        w.update(0.25)
        for n in w.npcs:
            seen.add(n.activity)
            poses.add(n.pose)
    assert {"jog", "bench", "stroll", "work", "eat"} <= seen
    assert {"jog", "sit"} <= poses


def test_save_load_v2_state(tmp_path):
    w, p = fresh(hour=9)
    run(w, 10)
    apt = w.city.by_kind["apartment"][0]
    p.pos, p.money = apt.door, 300
    w.command(p.id, "building_action", building_id=apt.id, action="rent")
    w.command(p.id, "enter_building", building_id=apt.id)
    npc = next(n for n in w.npcs if n.inside)
    npc.feel("joyeux", 0.8, w.clock.minutes, 120)
    path = tmp_path / "save.json"
    w.save(str(path))
    w2 = WorldSim(SimConfig(seed=11, population=160, start_hour=9))
    p2 = w2.add_player("Alex")
    w2.load(str(path))
    assert p2.home == apt.id and p2.inside == apt.id and isinstance(p2.ipos, tuple)
    n2 = w2.by_id[npc.id]
    assert n2.emotion == "joyeux" and n2.ipos == npc.ipos
    run(w2, 5)
