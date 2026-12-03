import math
import time

import pytest

from livingcity.config import SimConfig
from livingcity.sim.city import City
from livingcity.sim.memory import Memory, MemoryStore
from livingcity.sim.world import WorldSim


def run(world, real_seconds, dt=0.25):
    for _ in range(int(real_seconds / dt)):
        world.update(dt)


@pytest.fixture(scope="module")
def world_day():
    """Un monde simulé pendant 24 h de jeu, sans joueur proche (tout en niveau lointain sauf le centre)."""
    w = WorldSim(SimConfig(seed=7, population=200))
    w.add_player("Test")
    snapshots = {}
    for hour in range(8, 8 + 25):
        target = hour * 60
        while w.clock.minutes < target:
            w.update(0.25)
        snapshots[hour % 24] = {
            "sleep": sum(1 for n in w.npcs if n.activity == "sleep"),
            "work": sum(1 for n in w.npcs if n.activity in ("work", "patrol") and n.inside or n.activity == "patrol"),
            "outside": sum(1 for n in w.npcs if not n.inside),
        }
    return w, snapshots


def test_walk_paths_stay_on_sidewalks():
    city = City(5, seed=3)
    solids = city.solid_rects()
    doors = [b for b in city.buildings.values()][::4]
    for a in doors:
        for b in doors:
            path = city.path_between_doors(a, b)
            assert path, (a.id, b.id)
            assert math.dist(path[-1], b.door) < 1e-6
            prev = a.door
            for p in path:
                for x0, y0, x1, y1 in solids:          # aucun point dans un bâtiment
                    assert not (x0 + 0.01 < p[0] < x1 - 0.01 and y0 + 0.01 < p[1] < y1 - 0.01)
                # segments axe-alignés (trottoirs et passages piétons), pas de diagonale à travers un pâté
                assert abs(p[0] - prev[0]) < 1e-6 or abs(p[1] - prev[1]) < 1e-6
                prev = p


def test_memory_consolidation_and_recall():
    st = MemoryStore(capacity=20)
    for i in range(60):
        st.add(Memory(t=i * 10, kind="event", about=f"npc:{i % 5}", text=f"événement banal numéro {i}", importance=1))
    st.add(Memory(t=600, kind="crime", about="player:1", text="Cette personne a frappé mon voisin", importance=9, valence=-0.9))
    assert len(st.episodes) <= 20
    assert any(m.kind == "summary" for m in st.episodes)
    top = st.recall(now=620, subject="player:1", query="voisin frappé", k=1)[0]
    assert top.about == "player:1" and top.kind == "crime"
    st.learn("player:1", "name", "Alex")
    assert MemoryStore.from_dict(st.to_dict()).fact("player:1", "name") == "Alex"


def test_daily_rhythm(world_day):
    w, snap = world_day
    assert snap[3]["sleep"] > 0.5 * len(w.npcs), snap[3]          # la nuit, la majorité dort
    assert snap[11]["sleep"] < 0.25 * len(w.npcs), snap[11]       # en journée, peu dorment
    assert snap[11]["work"] > snap[3]["work"]
    assert max(s["outside"] for s in snap.values()) > 10          # il y a du monde dans les rues
    assert w.stats["decisions"] > len(w.npcs) * 3                 # chacun a pris plusieurs décisions


def test_economy_moves(world_day):
    w, _ = world_day
    assert any(n.last_paid_day >= 0 for n in w.npcs if n.workplace)          # des salaires versés
    shops = [b.id for b in w.city.buildings.values() if b.kind in ("cafe", "shop", "bar")]
    assert sum(w.cash[s] for s in shops) > 500 * len(shops)                  # les commerces encaissent


def test_needs_stay_bounded(world_day):
    w, _ = world_day
    for n in w.npcs:
        for k, v in n.needs.items():
            assert 0 <= v <= 100, (n.id, k, v)
    hungry = sum(1 for n in w.npcs if n.needs["hunger"] > 95)
    assert hungry < len(w.npcs) * 0.1


def test_lod_tiers_all_simulated():
    w = WorldSim(SimConfig(seed=2, population=150))
    p = w.add_player("Test")
    run(w, 30)
    assert w.active and w.far
    for n in w.npcs:      # même les PNJ lointains ont été mis à jour récemment
        assert w.real_time - n.last_update < 3.0, (n.id, n.tier)
    # Déplacer le joueur change les niveaux.
    p.pos = (w.city.size, w.city.size)
    w._recompute_tiers()
    assert {n.id for n in w.active} != set()


def test_scales_to_thousands():
    cfg = SimConfig(seed=11, population=3000, blocks=10, traffic_cars=60)
    t0 = time.perf_counter()
    w = WorldSim(cfg)
    w.add_player("Test")
    init = time.perf_counter() - t0
    t0 = time.perf_counter()
    frames = 600            # 10 secondes réelles à 60 images/s
    for _ in range(frames):
        w.update(1 / 60)
    per_frame_ms = (time.perf_counter() - t0) / frames * 1000
    assert init < 20
    assert per_frame_ms < 16, f"{per_frame_ms:.2f} ms par image pour 3000 PNJ"


def test_deterministic_generation():
    a = WorldSim(SimConfig(seed=5, population=50))
    b = WorldSim(SimConfig(seed=5, population=50))
    assert [n.name for n in a.npcs] == [n.name for n in b.npcs]
    assert [n.home for n in a.npcs] == [n.home for n in b.npcs]


def test_save_and_load_roundtrip(tmp_path):
    w = WorldSim(SimConfig(seed=4, population=60))
    p = w.add_player("Test")
    run(w, 20)
    npc = w.npcs[3]
    npc.memory.learn(p.id, "name", "Test")
    p.money = 321
    path = tmp_path / "save.json"
    w.save(str(path))
    w2 = WorldSim(SimConfig(seed=4, population=60))
    w2.add_player("Test")
    w2.load(str(path))
    assert w2.by_id[npc.id].memory.fact(p.id, "name") == "Test"
    assert w2.players[p.id].money == 321
    assert abs(w2.clock.minutes - w.clock.minutes) < 1e-6
    run(w2, 5)   # la partie continue après chargement


def test_route_is_shortest_with_fewest_turns():
    """Les itinéraires (police, véhicules guidés) évitent l'escalier qui tourne à chaque carrefour."""
    from livingcity.sim.world import WorldSim
    from livingcity.config import SimConfig
    tr = WorldSim(SimConfig(seed=3, population=20)).traffic
    path = [(0, 0)] + tr.route_to((0, 0), (3, 3))
    assert len(path) == 7                                   # 6 tronçons : chemin le plus court
    dirs = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(path, path[1:])]
    turns = sum(1 for d1, d2 in zip(dirs, dirs[1:]) if d1 != d2)
    assert turns == 1, path
    # En arrivant par le sud, continuer tout droit vers le nord d'abord.
    path = tr.route_to((2, 2), (4, 4), came_from=(2, 1))
    assert path[0] == (2, 3), path
    car = tr.spawn_police((0, 0), "police:test", toward=(0, 4))
    assert car.b == (0, 1)
