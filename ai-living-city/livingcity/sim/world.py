"""Le monde simulé : autorité unique sur l'état du jeu.

Niveaux de simulation (LOD) — tous les PNJ vivent en permanence :
- Tier 0 « actif »  (< 70 m d'un joueur)  : mis à jour à chaque image, rendus en 3D,
  peuvent parler au joueur et réagir à lui.
- Tier 1 « proche » (< 220 m)            : mis à jour 2 fois par seconde.
- Tier 2 « lointain »                     : répartis en paquets, chaque paquet mis à
  jour à tour de rôle (coût constant par image, quel que soit le nombre de PNJ).

Les trois niveaux exécutent exactement la même logique (besoins, décisions,
déplacements, économie, mémoire) ; seule la fréquence change. Un PNJ qui
s'éloigne puis revient a donc réellement continué sa journée.

Multijoueur : le client n'écrit jamais directement dans le monde, il passe par
`command(player_id, nom, **args)`. Un serveur dédié pourra exécuter ce module tel
quel et diffuser `snapshot(player_id)` aux clients.
"""
from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass, field

from ..config import SimConfig
from . import chatter
from .brain import ACTIVITY_LABELS, choose_activity, is_open
from .city import City, place_at
from .clock import GameClock
from .life import LifeMixin
from .memory import Memory
from .npc import NPC, generate_population
from .relations import RelationGraph
from .traffic import Traffic

RUN_SPEED = 4.0
POLICE_RUN = 4.6


@dataclass
class Player:
    id: str
    name: str
    pos: tuple[float, float] = (0.0, 0.0)
    heading: float = 0.0
    speed: float = 0.0
    money: float = 150.0
    hunger: float = 20.0
    wanted: int = 0
    vehicle: str | None = None
    mission: dict | None = None
    last_seen_by_police: float = 0.0
    waypoint: tuple[float, float] | None = None
    waypoint_label: str = ""
    deliveries: int = 0
    arrests: int = 0
    # --- V2 : intérieurs, logement, métier
    inside: str | None = None
    ipos: tuple[float, float] = (0.0, 0.0)
    iheading: float = 0.0
    energy: float = 85.0
    home: str | None = None
    rent_until_day: int = -1
    groceries: int = 0
    outfit: int = 0
    job: str | None = None
    job_building: str | None = None
    on_shift: bool = False
    shift_started: float = 0.0
    shift_served: int = 0
    shift_missed: int = 0
    shift_mistakes: int = 0
    warnings: int = 0
    orders: list = field(default_factory=list)
    earned_today: float = 0.0


@dataclass
class Event:
    kind: str          # notify, speech, crime, arrest, mission
    text: str
    who: str | None = None
    data: dict = field(default_factory=dict)


class WorldSim(LifeMixin):
    def __init__(self, cfg: SimConfig | None = None):
        self.cfg = cfg or SimConfig()
        self.rng = random.Random(self.cfg.seed)
        self.city = City(self.cfg.blocks, self.cfg.block_size, self.cfg.road_width,
                         self.cfg.sidewalk_inset, seed=self.cfg.seed)
        self.clock = GameClock(self.cfg.start_hour, self.cfg.time_scale)
        self.npcs: list[NPC] = generate_population(self.city, self.cfg.population, self.rng)
        self.by_id: dict[str, NPC] = {n.id: n for n in self.npcs}
        self.relations = RelationGraph()
        self.traffic = Traffic(self.city, self.cfg.traffic_cars, self.rng)
        self.players: dict[str, Player] = {}
        self.events: list[Event] = []
        self.cash: dict[str, float] = {b.id: 500.0 for b in self.city.buildings.values()}
        self.real_time = 0.0
        self._near_timer = 0.0
        self._far_timer = 0.0
        self._far_bucket = 0
        self._social_timer = 0.0
        self.active: list[NPC] = []
        self.near: list[NPC] = []
        self.far: list[NPC] = []
        self.stats = {"decisions": 0, "updates": 0, "gossip": 0}
        self._init_life()
        self._init_social_network()
        self._recompute_tiers()
        for npc in self.npcs:          # chaque PNJ démarre sa journée
            self._decide(npc)

    # ================================================================== réseau social
    def _init_social_network(self) -> None:
        rng = self.rng
        by_home: dict[str, list[NPC]] = {}
        by_work: dict[str, list[NPC]] = {}
        for n in self.npcs:
            by_home.setdefault(n.home, []).append(n)
            if n.workplace:
                by_work.setdefault(n.workplace, []).append(n)
        for group in by_home.values():
            for i, a in enumerate(group):
                for b in group[i + 1:]:
                    if a.last == b.last:
                        self.relations.link(a.id, b.id, "family", rng.uniform(30, 80), rng.uniform(70, 95))
                    elif rng.random() < 0.5:
                        self.relations.link(a.id, b.id, "neighbor", rng.uniform(-20, 40), rng.uniform(10, 40))
        for group in by_work.values():
            for i, a in enumerate(group):
                for b in group[i + 1:]:
                    self.relations.link(a.id, b.id, "coworker", rng.uniform(-25, 50), rng.uniform(30, 70))
        for a in self.npcs:            # quelques amitiés et rivalités à travers le quartier
            for _ in range(rng.randint(0, 3)):
                b = rng.choice(self.npcs)
                if b is not a and not self.relations.get(a.id, b.id):
                    if rng.random() < 0.8:
                        self.relations.link(a.id, b.id, "friend", rng.uniform(25, 80), rng.uniform(30, 80))
                    else:
                        self.relations.link(a.id, b.id, "rival", rng.uniform(-70, -25), rng.uniform(20, 50))

    # ================================================================== joueurs
    def add_player(self, name: str) -> Player:
        pid = f"player:{len(self.players) + 1}"
        park = self.city.by_kind["park"][0]
        p = Player(pid, name, pos=(park.door[0], park.door[1] - 4))
        self.players[pid] = p
        self._recompute_tiers()
        return p

    def command(self, pid: str, name: str, **kw):
        """Point d'entrée unique des actions des joueurs (prêt pour le réseau)."""
        player = self.players[pid]
        handler = getattr(self, f"_cmd_{name}")
        return handler(player, **kw)

    def _cmd_move(self, player: Player, pos, heading: float, speed: float) -> None:
        player.pos = (float(pos[0]), float(pos[1]))
        player.heading = heading
        player.speed = speed
        if player.vehicle:
            car = self.traffic.cars.get(player.vehicle)
            if car:
                car.pos, car.heading, car.speed = player.pos, heading, speed

    def _cmd_enter_vehicle(self, player: Player, car_id: str) -> str | None:
        car = self.traffic.cars.get(car_id)
        if not car or (car.driver not in ("ai", None)):
            return None
        if car.driver == "ai":
            self.traffic.release(car)
            self.report_crime(player, "a volé une voiture sous les yeux de son conducteur", None, 2, car.pos)
            self.emit("notify", "Vous avez volé une voiture ! Le conducteur s'enfuit.")
        elif not car.extra.get("owner") == player.id:
            self.report_crime(player, "a forcé une voiture garée", None, 1, car.pos, needs_witness=True)
        car.driver = player.id
        car.stolen = True
        player.vehicle = car.id
        return car.id

    def _cmd_exit_vehicle(self, player: Player) -> None:
        car = self.traffic.cars.get(player.vehicle or "")
        if car:
            car.driver = None
            car.speed = 0.0
        player.vehicle = None

    def _cmd_hit(self, player: Player) -> str | None:
        npc = self.nearest_npc(player.pos, 2.0)
        if not npc:
            return None
        npc.hits += 1
        npc.talking_to = None
        severity = 1
        if npc.hits >= 3:
            npc.injured_until = self.clock.minutes + 240
            npc.hits = 0
            severity = 2
        self.report_crime(player, f"a frappé {npc.name}", npc, severity, npc.pos)
        brave = npc.traits["bravery"] > 0.65 and npc.traits["agreeableness"] < 0.45
        self.say(npc, chatter.pick(self.rng, chatter.HIT_BACK if brave else chatter.FLEE))
        if not brave:
            npc.fleeing_until = self.real_time + 10
        return npc.id

    def _cmd_hit_by_car(self, player: Player, npc_id: str) -> None:
        npc = self.by_id[npc_id]
        if npc.injured_until > self.clock.minutes:
            return
        npc.injured_until = self.clock.minutes + 360
        npc.talking_to = None
        self.say(npc, "Aïe !!")
        self.report_crime(player, f"a renversé {npc.name} en voiture", npc, 2, npc.pos)
        self.emit("notify", f"Vous avez renversé {npc.name} !")

    def _cmd_start_talk(self, player: Player, npc_id: str) -> bool:
        npc = self.by_id[npc_id]
        if (not self.same_space(player, npc) or npc.talking_to or npc.activity == "sleep"
                or npc.fleeing_until > self.real_time or npc.chase or npc.respond):
            return False
        if npc.partner:                  # le joueur interrompt une conversation entre habitants
            other = self.by_id.get(npc.partner)
            npc.partner, npc.busy_until = None, 0.0
            if other and other.partner == npc.id:
                other.partner, other.busy_until = None, 0.0
        rel = self.relations.get(npc.id, player.id)
        if rel and rel.affinity < -55 and npc.traits["agreeableness"] < 0.6:
            self.say(npc, chatter.pick(self.rng, chatter.TO_PLAYER_BAD, p=self.known_name(npc, player) or "toi"))
            return False
        npc.talking_to = player.id
        npc.moving = False
        npc.heading = math.atan2(player.pos[1] - npc.pos[1], player.pos[0] - npc.pos[0])
        if not npc.memory.knows(player.id):
            npc.memory.add(Memory(self.clock.minutes, "met", player.id,
                                  f"J'ai rencontré pour la première fois une personne inconnue près de {self.place_name(npc.pos)}.",
                                  importance=4, valence=0.1))
        self.relations.adjust(npc.id, player.id, familiarity=4)
        return True

    def _cmd_end_talk(self, player: Player, npc_id: str) -> None:
        npc = self.by_id[npc_id]
        if npc.talking_to == player.id:
            npc.talking_to = None
            npc.until = min(npc.until, self.clock.minutes + 1)

    def _cmd_building_menu(self, player: Player, building_id: str) -> list[tuple[str, str]]:
        b = self.city.buildings[building_id]
        h = self.clock.hour
        opts: list[tuple[str, str]] = []
        life = self._life_menu(player, b)
        if b.kind in ("shop", "cafe", "bar", "depot", "clinic", "garage") and not is_open(b.kind, h):
            return life or [("closed", f"{b.name} est fermé à cette heure-ci.")]
        opts += life
        if b.kind == "shop":
            opts += [("buy_sandwich", "Acheter un sandwich (6 €)"), ("buy_groceries", "Faire des courses (25 €)")]
        elif b.kind == "cafe":
            opts += [("buy_coffee", "Prendre un café et un croissant (5 €)")]
        elif b.kind == "bar":
            opts += [("buy_drink", "Commander un verre (8 €)")]
        elif b.kind == "depot":
            if player.mission:
                opts += [("cancel_mission", "Abandonner la livraison en cours")]
            else:
                opts += [("take_mission", "Prendre une livraison (travail)")]
        elif b.kind == "police":
            if player.wanted:
                opts += [("pay_fine", f"Se rendre et payer l'amende ({60 * player.wanted} €)")]
            else:
                opts += [("info", "Le policier de l'accueil vous salue.")]
        elif b.kind == "clinic":
            opts += [("info", "La clinique est calme aujourd'hui.")]
        return opts

    def _cmd_building_action(self, player: Player, building_id: str, action: str) -> str:
        b = self.city.buildings[building_id]
        res = self._life_action(player, b, action)
        if res is not None:
            return res
        prices = {"buy_sandwich": (6, 35), "buy_groceries": (25, 60), "buy_coffee": (5, 15), "buy_drink": (8, 5)}
        if action in prices:
            price, food = prices[action]
            if player.money < price:
                return "Vous n'avez pas assez d'argent."
            player.money -= price
            self.cash[b.id] = self.cash.get(b.id, 0) + price
            player.hunger = max(0.0, player.hunger - food)
            if action == "buy_groceries":
                player.groceries += 3
            for staff in self.staff_present(b):
                self.relations.adjust(staff.id, player.id, affinity=1, familiarity=2)
                staff.memory.add(Memory(self.clock.minutes, "event", player.id,
                                        f"Cette personne est venue acheter quelque chose à {b.name}.", importance=2, valence=0.1))
            return f"Payé {price} €."
        if action == "take_mission":
            homes = [h for h in self.city.buildings.values() if h.kind in ("home", "apartment")]
            dest = self.rng.choice(homes)
            residents = [n for n in self.npcs if n.home == dest.id]
            recipient = self.rng.choice(residents) if residents else None
            reward = 30 + int(math.dist(b.door, dest.door) / 6)
            player.mission = {"kind": "delivery", "dest": dest.id, "reward": reward,
                              "recipient": recipient.id if recipient else None, "from": b.id}
            player.waypoint, player.waypoint_label = dest.door, f"Livraison : {dest.name}"
            who = f" pour {recipient.name}" if recipient else ""
            return f"Livraison{who} au {dest.name}. Récompense : {reward} €. (repère sur la boussole)"
        if action == "cancel_mission":
            player.mission = None
            player.waypoint = None
            return "Livraison abandonnée."
        if action == "pay_fine":
            fine = 60 * player.wanted
            player.money = max(0.0, player.money - fine)
            self.clear_wanted(player)
            return f"Vous avez payé {fine} €. Vous n'êtes plus recherché."
        if action in ("info", "closed"):
            return ""
        return "?"

    def _cmd_set_waypoint(self, player: Player, building_id: str | None) -> None:
        if building_id is None:
            player.waypoint = None
            return
        b = self.city.buildings[building_id]
        player.waypoint, player.waypoint_label = b.door, b.name

    # ================================================================== outils
    def emit(self, kind: str, text: str, who: str | None = None, **data) -> None:
        self.events.append(Event(kind, text, who, data))

    def drain_events(self) -> list[Event]:
        ev, self.events = self.events, []
        return ev

    def say(self, npc: NPC, text: str, seconds: float = 4.0) -> None:
        npc.bubble = text
        npc.bubble_until = self.real_time + seconds
        if npc.tier == 0:
            self.emit("speech", text, npc.id)

    def npc_xy(self, npc: NPC) -> tuple[float, float]:
        if npc.inside:
            return self.city.buildings[npc.inside].door
        return npc.pos

    def place_name(self, p) -> str:
        return self.city.street_name(p)

    def known_name(self, npc: NPC, player: Player) -> str | None:
        return npc.memory.fact(player.id, "name")

    def nearest_npc(self, p, radius: float) -> NPC | None:
        best = None
        for npc in self.active:
            if npc.inside:
                continue
            d = math.dist(npc.pos, p)
            if d < radius and (best is None or d < best[0]):
                best = (d, npc)
        return best[1] if best else None

    def staff_present(self, b) -> list[NPC]:
        return [n for n in self.npcs if n.inside == b.id and n.workplace == b.id and n.activity == "work"]

    def occupants(self, bid: str) -> list[NPC]:
        return [n for n in self.npcs if n.inside == bid]

    # ================================================================== boucle
    def update(self, real_dt: float) -> None:
        real_dt = min(real_dt, 0.25)
        self.real_time += real_dt
        self.clock.advance(real_dt)
        self._near_timer += real_dt
        self._far_timer += real_dt
        if self._near_timer >= self.cfg.near_tick:
            self._near_timer = 0.0
            self._recompute_tiers()
            for npc in self.near:
                self._update_npc(npc)
        for npc in self.active:
            self._update_npc(npc)
        if self._far_timer >= self.cfg.far_tick:
            self._far_timer = 0.0
            b = self._far_bucket
            nb = self.cfg.far_buckets
            for i in range(b, len(self.far), nb):
                self._update_npc(self.far[i])
            self._far_bucket = (b + 1) % nb
        obstacles = [p.pos for p in self.players.values() if not p.vehicle]
        obstacles += [n.pos for n in self.active if not n.inside]
        self.traffic.update(real_dt, obstacles)
        self._update_players(real_dt)
        self._police_cars_tick(real_dt)
        self._incidents_tick()
        self._convos_tick()
        self._social_timer += real_dt * self.clock.time_scale / 60
        if self._social_timer >= 3.0:
            self._social_timer = 0.0
            self._social_tick()
        self._ambient_reactions()

    def _recompute_tiers(self) -> None:
        players = [p.pos for p in self.players.values()]
        a2 = self.cfg.lod_active_radius ** 2
        n2 = self.cfg.lod_near_radius ** 2
        active, near, far = [], [], []
        for npc in self.npcs:
            x, y = self.npc_xy(npc)
            d2 = min(((x - px) ** 2 + (y - py) ** 2 for px, py in players), default=1e12)
            if npc.chase:          # un policier en poursuite reste précis
                d2 = min(d2, n2 - 1)
            if d2 < a2:
                npc.tier = 0
                active.append(npc)
            elif d2 < n2:
                npc.tier = 1
                near.append(npc)
            else:
                npc.tier = 2
                far.append(npc)
        self.active, self.near, self.far = active, near, far

    # ------------------------------------------------------------------ PNJ
    def _update_npc(self, npc: NPC, max_dt: float = 5.0) -> None:
        dt = self.real_time - npc.last_update
        npc.last_update = self.real_time
        if dt <= 0:
            return
        dt = min(dt, max_dt)
        gdt = dt * self.clock.time_scale / 60.0
        self.stats["updates"] += 1
        self._needs(npc, gdt)
        if npc.talking_to:
            p = self.players.get(npc.talking_to)
            if p and self.space_dist(p, npc) < 6:
                if npc.inside:
                    x, y, _h, pose = npc.ipos
                    npc.ipos = (x, y, math.atan2(p.ipos[1] - y, p.ipos[0] - x), pose)
                else:
                    npc.heading = math.atan2(p.pos[1] - npc.pos[1], p.pos[0] - npc.pos[0])
                npc.moving = False
                return
            npc.talking_to = None
        if npc.chase:
            self._police_chase(npc, dt)
            return
        if npc.respond:
            self._respond(npc, dt)
            return
        if npc.follow:
            self._follow(npc, dt)
            return
        if npc.partner and npc.busy_until > self.real_time:
            other = self.by_id.get(npc.partner)
            if other and not npc.inside:
                npc.heading = math.atan2(other.pos[1] - npc.pos[1], other.pos[0] - npc.pos[0])
            elif other and npc.inside:
                x, y, _h, pose = npc.ipos
                npc.ipos = (x, y, math.atan2(other.ipos[1] - y, other.ipos[0] - x), pose)
            npc.moving = False
            return
        if npc.partner:
            npc.partner = None
        if npc.fleeing_until > self.real_time and not npc.inside:
            self._flee(npc, dt)
            return
        if npc.path:
            self._walk(npc, npc.speed * dt * (2.0 if npc.activity == "jog" and npc.until != math.inf else 1.0))
            if not npc.path and npc.until == math.inf:   # fin d'un trajet (pas d'un pas de promenade)
                self._arrive(npc)
            return
        npc.moving = False
        if npc.activity in ("stroll", "patrol", "jog", "bench") and not npc.inside and self.clock.minutes < npc.until:
            if self.real_time > npc.wander_until:
                self._wander(npc)
            return
        if self.clock.minutes >= npc.until:
            self._finish_activity(npc)
            self._decide(npc)

    def _needs(self, npc: NPC, gdt: float) -> None:
        n = npc.needs
        act = npc.activity if not npc.path else "commute"
        n["hunger"] = min(100.0, n["hunger"] + 0.065 * gdt)
        if act == "sleep" and npc.inside:
            n["energy"] = min(100.0, n["energy"] + 0.22 * gdt)
        else:
            n["energy"] = max(0.0, n["energy"] - 0.055 * gdt)
        if act in ("socialize", "work", "stroll", "talk"):
            n["social"] = min(100.0, n["social"] + 0.12 * gdt)
        else:
            n["social"] = max(0.0, n["social"] - 0.04 * gdt)
        if act == "jog":
            n["energy"] = max(0.0, n["energy"] - 0.08 * gdt)
        if act in ("socialize", "stroll", "relax", "jog", "bench"):
            n["fun"] = min(100.0, n["fun"] + 0.1 * gdt)
        else:
            n["fun"] = max(0.0, n["fun"] - 0.03 * gdt)
        if act == "eat" and npc.inside:
            n["hunger"] = max(0.0, n["hunger"] - 1.6 * gdt)
        if act == "work" and npc.inside:
            npc.worked_today += gdt
        npc.mood_bias *= math.exp(-gdt / 600)

    def _decide(self, npc: NPC) -> None:
        self.stats["decisions"] += 1
        act, target, dur = choose_activity(npc, self, self.rng)
        npc.activity, npc.target, npc.plan_dur = act, target, dur
        dest = self.city.buildings.get(target) if target else None
        if dest is None:
            npc.until = self.clock.minutes + dur
            return
        if npc.inside == dest.id:
            npc.until = self.clock.minutes + dur
            self._seat(npc)
            return
        self._unseat(npc)
        start = self.city.buildings[npc.inside] if npc.inside else None
        if start:
            npc.pos = start.door
            npc.path = self.city.path_between_doors(start, dest)
        else:
            npc.path = self.city.path_from_point(npc.pos, dest)
        npc.inside = None
        npc.until = math.inf

    def _arrive(self, npc: NPC) -> None:
        dest = self.city.buildings.get(npc.target or "")
        npc.moving = False
        npc.until = self.clock.minutes + npc.plan_dur
        if dest is None:
            return
        if dest.kind == "park" or (npc.activity == "patrol"):
            npc.wander_until = 0.0
            return
        npc.inside = dest.id
        npc.pos = dest.door
        npc.pose = ""
        self._seat(npc)
        # Économie : on paie en arrivant.
        price = {"eat": 12 if dest.kind == "cafe" else 0, "shop": 28, "socialize": 18 if dest.kind == "bar" else 6}.get(npc.activity, 0)
        if price and npc.money >= price:
            npc.money -= price
            self.cash[dest.id] = self.cash.get(dest.id, 0) + price
            if npc.activity == "shop":
                npc.needs["hunger"] = max(0.0, npc.needs["hunger"] - 25)
        if dest.kind == "clinic" and npc.injured_until > 0:
            npc.injured_until = 0
            npc.memory.add(Memory(self.clock.minutes, "event", f"place:{dest.id}",
                                  f"J'ai été soigné à {dest.name}.", importance=5, valence=0.2))

    def _finish_activity(self, npc: NPC) -> None:
        if npc.bench is not None:
            self.bench_taken.pop(npc.bench, None)
            npc.bench = None
        if npc.pose in ("sit", "phone", "jog"):
            npc.pose = ""
        if npc.activity in ("work", "patrol") and npc.worked_today > 30 and npc.last_paid_day != self.clock.day:
            shift = (npc.work_end - npc.work_start) * 60
            pay = npc.wage * min(1.0, npc.worked_today / max(shift, 1))
            npc.money += round(pay)
            npc.last_paid_day = self.clock.day
            npc.worked_today = 0.0

    def _walk(self, npc: NPC, dist: float, obey_lights: bool = True) -> None:
        npc.moving = True
        if npc.pose not in ("jog",):
            npc.pose = ""
        while dist > 0 and npc.path:
            tx, ty = npc.path[0]
            if obey_lights and npc.tier < 2 and self.must_wait_light(npc.pos, (tx, ty)):
                npc.moving = False
                npc.pose = "wait"
                return
            dx, dy = tx - npc.pos[0], ty - npc.pos[1]
            d = math.hypot(dx, dy)
            if d <= dist:
                npc.pos = (tx, ty)
                npc.path.pop(0)
                dist -= d
            else:
                npc.pos = (npc.pos[0] + dx / d * dist, npc.pos[1] + dy / d * dist)
                npc.heading = math.atan2(dy, dx)
                dist = 0

    def must_wait_light(self, a, b) -> bool:
        """Un piéton au bord du trottoir attend le feu avant de traverser."""
        if math.dist(a, b) < 6 or self.city.on_road(a):
            return False
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        if not self.city.on_road(mid):
            return False
        node = self.traffic.nearest_node(mid)
        crossing_ns_road = abs(b[0] - a[0]) > abs(b[1] - a[1])   # on marche selon x : la route va selon y
        return self.traffic.light(node, "ns" if crossing_ns_road else "ew") != "red"

    def _wander(self, npc: NPC) -> None:
        dest = self.city.buildings.get(npc.target or "")
        if npc.activity == "jog" and dest is not None:
            x0, y0, x1, y1 = dest.rect
            m = 2.5
            loop = [(x0 + m, y0 + m), (x1 - m, y0 + m), (x1 - m, y1 - m), (x0 + m, y1 - m)]
            k = self.rng.randrange(4)
            npc.path = loop[k:] + loop[:k] + [loop[k]]
            npc.pose = "jog"
            npc.wander_until = self.real_time + 1
            return
        if npc.activity == "bench":
            if npc.bench is None:
                free = [i for i in range(len(self.benches)) if i not in self.bench_taken]
                if not free:
                    npc.activity = "stroll"
                    return
                i = self.rng.choice(free)
                self.bench_taken[i] = npc.id
                npc.bench = i
                bx, by, h = self.benches[i]
                npc.path = [(bx, by + 0.45 * math.sin(h))]
                npc.wander_until = self.real_time + 1
                return
            bx, by, h = self.benches[npc.bench]
            npc.heading = h
            npc.pose = "sit" if self.rng.random() > 0.15 else "phone"
            npc.wander_until = self.real_time + self.rng.uniform(20, 60)
            return
        if npc.activity == "patrol":
            others = [b for b in self.city.buildings.values() if b.kind != "park"]
            nxt = self.rng.choice(others)
            npc.path = self.city.path_from_point(npc.pos, nxt)[:10]
            npc.until = max(npc.until, self.clock.minutes)
            npc.wander_until = self.real_time + 3
            return
        if dest and dest.kind == "park":
            x0, y0, x1, y1 = dest.rect
            if self.rng.random() < 0.5:
                npc.path = [(self.rng.uniform(x0 + 3, x1 - 3), self.rng.uniform(y0 + 3, y1 - 3))]
            elif self.rng.random() < 0.3:
                npc.pose = "phone"
            npc.wander_until = self.real_time + self.rng.uniform(4, 15)

    def _flee(self, npc: NPC, dt: float) -> None:
        threat = min(self.players.values(), key=lambda p: math.dist(p.pos, npc.pos), default=None)
        if not threat:
            return
        dx, dy = npc.pos[0] - threat.pos[0], npc.pos[1] - threat.pos[1]
        d = math.hypot(dx, dy) or 1.0
        step = RUN_SPEED * dt
        nx, ny = npc.pos[0] + dx / d * step, npc.pos[1] + dy / d * step
        if not self._blocked((nx, ny)):
            npc.pos = (nx, ny)
        npc.heading = math.atan2(dy, dx)
        npc.moving = True
        npc.path = []
        if npc.fleeing_until - self.real_time < 0.3:
            npc.until = self.clock.minutes   # re-décider après la fuite

    def _blocked(self, p) -> bool:
        lim = self.city.size + 20
        if not (-20 < p[0] < lim and -20 < p[1] < lim):
            return True
        for x0, y0, x1, y1 in self.city.solid_rects():
            if x0 < p[0] < x1 and y0 < p[1] < y1:
                return True
        return False

    # ------------------------------------------------------------------ police
    def report_crime(self, player: Player, desc: str, victim: NPC | None, severity: int,
                     where, needs_witness: bool = False) -> int:
        witnesses = []
        for npc in self.active + self.near:
            if npc.inside or npc.activity == "sleep":
                continue
            if npc is victim or math.dist(npc.pos, where) < 30:
                witnesses.append(npc)
        callers = 0
        police_saw = False
        for w in witnesses:
            is_victim = w is victim
            text = f"J'ai vu quelqu'un qui {desc}." if not is_victim else f"Cette personne m'a agressé : elle {desc}."
            if self.known_name(w, player):
                text = text.replace("quelqu'un", self.known_name(w, player)).replace("Cette personne", self.known_name(w, player))
            w.memory.add(Memory(self.clock.minutes, "crime", player.id, text,
                                importance=min(10, 5 + severity * (2 if is_victim else 1)), valence=-0.9 if is_victim else -0.6))
            self.relations.adjust(w.id, player.id, affinity=-(30 if is_victim else 10) * severity,
                                  trust=-15 * severity, familiarity=5)
            w.mood_bias -= 0.3 if is_victim else 0.1
            if w.job_kind == "police" and w.activity == "patrol":
                police_saw = True
            call_p = 0.25 + w.traits["conscientiousness"] * 0.3 + w.traits["agreeableness"] * 0.2 + (0.4 if is_victim else 0)
            if self.rng.random() < call_p:
                callers += 1
            if not is_victim and w.traits["bravery"] < 0.5 and math.dist(w.pos, where) < 15:
                w.fleeing_until = self.real_time + self.rng.uniform(4, 9)
        if needs_witness and not witnesses:
            return 0
        if callers or police_saw:
            player.wanted = min(5, player.wanted + severity)
            msg = "Un policier vous a vu !" if police_saw else ("Un témoin a appelé la police !" if callers == 1 else f"{callers} témoins ont appelé la police !")
            self.emit("crime", msg, data={"wanted": player.wanted})
            self._dispatch(player)
        return len(witnesses)

    def _dispatch(self, player: Player) -> None:
        wanted_units = player.wanted + 1
        chasing = [n for n in self.npcs if n.chase == player.id]
        need = wanted_units - len(chasing)
        if need <= 0:
            return
        cops = [n for n in self.npcs if n.job_kind == "police" and not n.chase and n.injured_until < self.clock.minutes]
        on_duty = [c for c in cops if c.activity == "patrol"]
        off = [c for c in cops if c.activity != "patrol" and c.activity != "sleep"]
        pool = sorted(on_duty, key=lambda c: math.dist(self.npc_xy(c), player.pos)) + off
        station = self.city.by_kind["police"][0]
        for cop in pool[:need]:
            if cop.respond:
                inc = self.incidents.get(cop.respond)
                cop.respond = None
                if inc:
                    inc["cop"] = None
            if cop.inside:
                self._unseat(cop)
                cop.pos = station.door if cop.inside == station.id else self.city.buildings[cop.inside].door
                cop.inside = None
            cop.chase = player.id
            cop.path = []
            cop.activity = "chase"
        player.last_seen_by_police = self.real_time

    def _police_chase(self, npc: NPC, dt: float) -> None:
        player = self.players.get(npc.chase or "")
        if not player or player.wanted == 0:
            npc.chase = None
            npc.path = []
            npc.until = self.clock.minutes
            return
        if npc.in_vehicle:
            car = self.traffic.cars.get(npc.in_vehicle)
            if car:
                npc.pos = car.pos
                npc.moving = False
                return
            npc.in_vehicle = None
        if player.inside and npc.inside != player.inside and math.dist(npc.pos, player.pos) < 4:
            npc.inside = player.inside              # le policier entre dans le bâtiment
            npc.ipos = (*self.interiors[player.inside].entry, math.pi / 2, "stand")
        if npc.inside and npc.inside == player.inside:
            x, y = npc.ipos[:2]
            dx, dy = player.ipos[0] - x, player.ipos[1] - y
            di = math.hypot(dx, dy)
            if di < 1.3:
                self._arrest(player, npc)
                return
            step = min(di, POLICE_RUN * dt)
            npc.ipos = (x + dx / di * step, y + dy / di * step, math.atan2(dy, dx), "stand")
            player.last_seen_by_police = self.real_time
            return
        if npc.inside:
            self._unseat(npc)
            npc.pos = self.city.buildings[npc.inside].door
            npc.inside = None
        d = math.dist(npc.pos, player.pos)
        if d < 45:
            player.last_seen_by_police = self.real_time
        if d < 2.0 and not player.inside and (not player.vehicle or player.speed < 1.0):
            self._arrest(player, npc)
            return
        if d > 25:
            goal = npc.path[-1] if npc.path else None
            if goal is None or math.dist(goal, player.pos) > 12:
                blk = self.city.nearest_block(player.pos)
                s = self.city.project_to_perimeter(*blk, player.pos)
                start_blk = self.city.nearest_block(npc.pos)
                s0 = self.city.project_to_perimeter(*start_blk, npc.pos)
                npc.path = ([self.city.perimeter_point(*start_blk, s0)]
                            + self.city.walk_path(start_blk, s0, blk, s) + [player.pos])
            self._walk(npc, POLICE_RUN * dt, obey_lights=False)
        else:
            npc.path = []
            dx, dy = player.pos[0] - npc.pos[0], player.pos[1] - npc.pos[1]
            step = min(d, POLICE_RUN * dt)
            nx, ny = npc.pos[0] + dx / d * step, npc.pos[1] + dy / d * step
            if self._blocked((nx, ny)):      # contourne en glissant le long d'un axe
                if not self._blocked((nx, npc.pos[1])):
                    ny = npc.pos[1]
                elif not self._blocked((npc.pos[0], ny)):
                    nx = npc.pos[0]
                else:
                    nx, ny = npc.pos
            npc.pos = (nx, ny)
            npc.heading = math.atan2(dy, dx)
            npc.moving = True
        if self.rng.random() < dt * 0.15:
            self.say(npc, self.rng.choice(["Police ! Arrêtez-vous !", "Halte !", "On ne bouge plus !"]))

    def _arrest(self, player: Player, cop: NPC) -> None:
        fine = min(player.money, 100 * player.wanted)
        player.money -= fine
        player.arrests += 1
        if player.vehicle:
            self._cmd_exit_vehicle(player)
        if player.inside:
            self._cmd_exit_building(player)
        station = self.city.by_kind["police"][0]
        player.pos = (station.door[0], station.door[1] - 3)
        cop.memory.add(Memory(self.clock.minutes, "crime", player.id, "J'ai arrêté cette personne.", importance=7, valence=-0.4))
        self.emit("arrest", f"Arrêté par {cop.name} ! Amende : {int(fine)} €. Relâché devant le commissariat.",
                  data={"teleport": player.pos})
        self.clear_wanted(player)

    def clear_wanted(self, player: Player) -> None:
        player.wanted = 0
        for n in self.npcs:
            if n.chase == player.id:
                n.chase = None
                n.path = []
                n.activity = "patrol" if n.job_kind == "police" else "idle"
                n.until = self.clock.minutes
                if n.inside:
                    self._unseat(n)
                    n.pos = self.city.buildings[n.inside].door
                    n.inside = None

    # ------------------------------------------------------------------ joueurs
    def _update_players(self, dt: float) -> None:
        for p in self.players.values():
            self._player_life(p, dt)
            p.hunger = min(100.0, p.hunger + dt * self.clock.time_scale / 60 * 0.05)
            if p.wanted:
                if self.real_time - p.last_seen_by_police > 40:
                    p.wanted -= 1
                    p.last_seen_by_police = self.real_time
                    self.emit("notify", "La police perd votre trace…" if p.wanted == 0 else "Niveau de recherche en baisse.")
                    if p.wanted == 0:
                        self.clear_wanted(p)
                else:
                    self._dispatch(p)
            m = p.mission
            if m and m["kind"] == "delivery":
                dest = self.city.buildings[m["dest"]]
                if math.dist(p.pos, dest.door) < 4 and not p.vehicle and not p.inside:
                    p.money += m["reward"]
                    p.deliveries += 1
                    rec = self.by_id.get(m["recipient"] or "")
                    if rec:
                        rec.memory.add(Memory(self.clock.minutes, "helped", p.id,
                                              f"Cette personne m'a livré un colis à {dest.name}.", importance=4, valence=0.5))
                        self.relations.adjust(rec.id, p.id, affinity=8, trust=5, familiarity=6)
                    self.emit("mission", f"Livraison effectuée : +{m['reward']} €")
                    p.mission = None
                    p.waypoint = None
            if p.vehicle and p.speed > 4:
                for npc in self.active:
                    if not npc.inside and math.dist(npc.pos, p.pos) < 1.7:
                        self._cmd_hit_by_car(p, npc.id)

    # ------------------------------------------------------------------ vie sociale
    def _social_tick(self) -> None:
        """Rencontres entre PNJ au même endroit : liens et ragots (propagation de réputation)."""
        groups: dict[str, list[NPC]] = {}
        for n in self.npcs:
            if n.inside and n.activity not in ("sleep",):
                groups.setdefault(n.inside, []).append(n)
            elif not n.inside and n.activity in ("stroll", "bench") and not n.path:
                groups.setdefault("park", []).append(n)
        for members in groups.values():
            if len(members) < 2:
                continue
            for _ in range(max(1, len(members) // 3)):
                a, b = self.rng.sample(members, 2)
                self._meet(a, b)

    def _meet(self, a: NPC, b: NPC) -> None:
        rel_ab = self.relations.get(a.id, b.id)
        if (rel_ab and rel_ab.affinity < -35 and a.mood() < 0.1 and self.rng.random() < 0.2
                and self._available(a) and self._available(b) and a.tier < 2):
            self.start_dispute(a, b)
            return
        compat = 1 - abs(a.traits["extraversion"] - b.traits["extraversion"]) - abs(a.traits["openness"] - b.traits["openness"]) / 2
        shared = len(set(a.interests) & set(b.interests))
        delta = (compat - 0.4) * 3 + shared * 2 + (a.traits["agreeableness"] - 0.5) * 2
        self.relations.adjust(a.id, b.id, affinity=delta, familiarity=1.5)
        self.relations.adjust(b.id, a.id, affinity=delta, familiarity=1.5)
        for teller, listener in ((a, b), (b, a)):
            rel = self.relations.get(listener.id, teller.id)
            trust = (rel.trust if rel else 30) / 100
            for m in teller.memory.recall(self.clock.minutes, k=4):
                if not m.about.startswith("player:") or abs(m.valence) < 0.3 or m.source == f"told:{listener.id}":
                    continue
                if any(x.source == f"told:{teller.id}" and x.about == m.about for x in listener.memory.about(m.about)):
                    continue
                listener.memory.add(Memory(self.clock.minutes, "gossip", m.about,
                                           f"{teller.first} m'a raconté : « {m.text} »",
                                           importance=max(2.0, m.importance * 0.6), valence=m.valence * 0.7,
                                           source=f"told:{teller.id}"))
                opinion = self.relations.get(teller.id, m.about)
                if opinion:
                    self.relations.adjust(listener.id, m.about, affinity=opinion.affinity * 0.25 * trust, familiarity=1)
                name = teller.memory.fact(m.about, "name")
                if name and not listener.memory.fact(m.about, "name"):
                    listener.memory.learn(m.about, "name", name)
                self.stats["gossip"] += 1
                break

    def _ambient_reactions(self) -> None:
        """Bulles spontanées : salutations entre connaissances, réactions au joueur."""
        if self.rng.random() > 0.08:
            return
        rng = self.rng
        walkers = [n for n in self.active if not n.inside and not n.talking_to and not n.chase and not n.partner
                   and n.bubble_until < self.real_time]
        if not walkers:
            return
        a = rng.choice(walkers)
        for p in self.players.values():
            if math.dist(p.pos, a.pos) < 6 and not p.vehicle:
                rel = self.relations.get(a.id, p.id)
                if rel and rel.familiarity > 5:
                    name = self.known_name(a, p) or ""
                    if rel.affinity > 15:
                        self.say(a, chatter.pick(rng, chatter.TO_PLAYER_GOOD, p=name).replace(" !", " !").replace("  ", " ").strip())
                    elif rel.affinity < -15:
                        self.say(a, chatter.pick(rng, chatter.TO_PLAYER_BAD, p=name or "toi"))
                    return
        for b in walkers:
            if b is a or math.dist(a.pos, b.pos) > 4:
                continue
            rel = self.relations.get(a.id, b.id)
            if not rel or rel.familiarity < 15:
                continue
            if rel.affinity < -40 and rng.random() < 0.3 and self._available(a) and self._available(b):
                self.start_dispute(a, b)
            elif rel.affinity < -15:
                self.say(a, chatter.pick(rng, chatter.COLD))
            else:
                self.say(a, chatter.pick(rng, chatter.GREET, o=b.first))
                b.bubble = chatter.pick(rng, chatter.REPLY)
                b.bubble_until = self.real_time + 4.5
            self.relations.adjust(a.id, b.id, familiarity=0.5)
            return

    # ================================================================== multijoueur / sauvegarde
    def snapshot(self, pid: str, radius: float = 120.0) -> dict:
        p = self.players[pid]
        now = self.clock.minutes
        npcs = [{"id": n.id, "pos": n.pos, "h": n.heading, "moving": n.moving, "inside": n.inside,
                 "ipos": n.ipos if n.inside else None, "pose": n.pose, "emotion": n.current_emotion(now),
                 "bubble": n.bubble if n.bubble_until > self.real_time else ""}
                for n in self.npcs if (n.inside or None) == (p.inside or None) and math.dist(n.pos, p.pos) < radius]
        cars = [{"id": c.id, "pos": c.pos, "h": c.heading, "model": c.model, "siren": c.siren}
                for c in self.traffic.cars.values() if math.dist(c.pos, p.pos) < radius]
        others = [{"id": o.id, "name": o.name, "pos": o.pos, "h": o.heading, "inside": o.inside} for o in self.players.values() if o.id != pid]
        return {"t": now, "npcs": npcs, "cars": cars, "players": others}

    def describe_activity(self, npc: NPC) -> str:
        label = ACTIVITY_LABELS.get(npc.activity, npc.activity)
        if npc.path:
            dest = self.city.buildings.get(npc.target or "")
            return f"va {place_at(dest.name)}" if dest else "se déplace"
        if npc.partner and npc.busy_until > self.real_time:
            other = self.by_id.get(npc.partner)
            return f"discute avec {other.first}" if other and not npc.pose == "argue" else f"se dispute avec {other.first if other else '?'}"
        if npc.inside:
            return f"{label} ({self.city.buildings[npc.inside].name})"
        return label

    def save(self, path: str) -> None:
        data = {
            "version": 2, "seed": self.cfg.seed, "population": self.cfg.population, "clock": self.clock.minutes,
            "npcs": [n.to_state() for n in self.npcs], "relations": self.relations.to_list(),
            "players": {pid: {k: v for k, v in vars(p).items()} for pid, p in self.players.items()},
            "cash": self.cash,
            "cars": {c.id: {"pos": c.pos, "heading": c.heading, "driver": c.driver, "a": c.a, "b": c.b, "t": c.t, "seg": c.seg}
                     for c in self.traffic.cars.values() if not c.id.startswith("police:")},
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

    def load(self, path: str) -> None:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if data["seed"] != self.cfg.seed or data["population"] != self.cfg.population:
            raise ValueError("Sauvegarde créée avec une autre graine ou population.")
        self.clock.minutes = data["clock"]
        for st in data["npcs"]:
            npc = self.by_id[st["id"]]
            npc.load_state(st)
            npc.talking_to = None
            npc.chase = None
            npc.last_update = self.real_time
        self.relations = RelationGraph.from_list(data["relations"])
        self.cash = data["cash"]
        for pid, pd in data["players"].items():
            p = self.players.get(pid)
            if p is None:
                continue
            for k, v in pd.items():
                if k in ("pos", "waypoint", "ipos") and v is not None:
                    v = tuple(v)
                setattr(p, k, v)
        for cid in [c for c in self.traffic.cars if c.startswith("police:")]:
            del self.traffic.cars[cid]
        self.police_cars.clear()
        self.incidents.clear()
        self.convos.clear()
        self.bench_taken.clear()
        for it in self.interiors.values():
            for sp in it.spots:
                sp.taken_by = None
        for npc in self.npcs:
            if npc.inside:
                self._restore_seat(npc)
        self.traffic.reservations.clear()
        for cid, cd in data.get("cars", {}).items():
            car = self.traffic.cars.get(cid)
            if car:
                car.pos, car.heading = tuple(cd["pos"]), cd["heading"]
                car.driver = cd["driver"]
                car.a, car.b, car.t, car.seg = tuple(cd["a"]), tuple(cd["b"]), cd["t"], "edge" if cd["seg"] == "turn" else cd["seg"]
                if car.driver == "ai" and car.seg == "edge":
                    car.t = min(car.t, self.traffic.edge_len(car.a, car.b) - 0.5)
                    car.pos, car.heading = self.traffic.edge_point(car.a, car.b, car.t)
        self._recompute_tiers()
