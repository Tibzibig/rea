"""Circulation routière : voitures autonomes sur le réseau de rues.

- Conduite à droite, une voie par sens.
- Les carrefours sont réservés par une voiture à la fois (pas de collision).
- Une voiture freine derrière une autre voiture, un piéton ou le joueur.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

LANE = 3.5
CAR_COLORS = [(0.75, 0.1, 0.1), (0.1, 0.25, 0.6), (0.9, 0.9, 0.92), (0.12, 0.12, 0.14), (0.55, 0.57, 0.6),
              (0.95, 0.75, 0.1), (0.2, 0.45, 0.25), (0.45, 0.2, 0.5), (0.9, 0.45, 0.1)]


@dataclass
class Car:
    id: str
    color: tuple
    a: tuple[int, int]
    b: tuple[int, int]
    pos: tuple[float, float] = (0.0, 0.0)
    heading: float = 0.0          # radians, 0 = +x
    speed: float = 0.0
    max_speed: float = 11.0
    seg: str = "edge"             # edge | turn
    t: float = 0.0                # distance parcourue sur le segment
    turn: tuple | None = None     # (p0, p1, p2, longueur, next_b)
    driver: str | None = "ai"     # "ai", identifiant joueur, ou None (garée)
    police: bool = False
    stolen: bool = False
    extra: dict = field(default_factory=dict)


class Traffic:
    def __init__(self, city, count: int, rng: random.Random):
        self.city = city
        self.rng = rng
        self.cars: dict[str, Car] = {}
        self.reservations: dict[tuple[int, int], str] = {}
        nodes = list(city.road_adj.keys())
        used = set()
        for i in range(count):
            for _ in range(50):
                a = rng.choice(nodes)
                b = rng.choice(city.road_adj[a])
                if (a, b) not in used:
                    break
            used.add((a, b))
            car = Car(f"car:{i}", rng.choice(CAR_COLORS), a, b, max_speed=rng.uniform(8.5, 12.5))
            car.t = rng.uniform(0, self.edge_len(a, b) * 0.7)
            car.pos, car.heading = self.edge_point(a, b, car.t)
            self.cars[car.id] = car
        # Quelques voitures garées le long des trottoirs.
        for j in range(max(3, count // 3)):
            a = rng.choice(nodes)
            b = rng.choice(city.road_adj[a])
            sx, sy = self.edge_start(a, b)
            d = self._dir(a, b)
            r = (d[1], -d[0])
            off = rng.uniform(8, self.edge_len(a, b) - 8)
            p = (sx + d[0] * off + r[0] * 2.6, sy + d[1] * off + r[1] * 2.6)
            car = Car(f"parked:{j}", rng.choice(CAR_COLORS), a, b, pos=p, heading=math.atan2(d[1], d[0]), driver=None)
            self.cars[car.id] = car

    # ------------------------------------------------------------ géométrie
    def _dir(self, a, b):
        pa, pb = self.city.intersection(*a), self.city.intersection(*b)
        dx, dy = pb[0] - pa[0], pb[1] - pa[1]
        L = math.hypot(dx, dy)
        return (dx / L, dy / L)

    def edge_start(self, a, b):
        pa = self.city.intersection(*a)
        d = self._dir(a, b)
        h = self.city.road_width / 2 + 1.5
        return (pa[0] + d[0] * h + d[1] * LANE, pa[1] + d[1] * h - d[0] * LANE)

    def edge_end(self, a, b):
        pb = self.city.intersection(*b)
        d = self._dir(a, b)
        h = self.city.road_width / 2 + 1.5
        return (pb[0] - d[0] * h + d[1] * LANE, pb[1] - d[1] * h - d[0] * LANE)

    def edge_len(self, a, b):
        return math.dist(self.edge_start(a, b), self.edge_end(a, b))

    def edge_point(self, a, b, t):
        s = self.edge_start(a, b)
        d = self._dir(a, b)
        return (s[0] + d[0] * t, s[1] + d[1] * t), math.atan2(d[1], d[0])

    def _plan_turn(self, car: Car):
        options = [n for n in self.city.road_adj[car.b] if n != car.a] or [car.a]
        nxt = self.rng.choice(options)
        p0 = self.edge_end(car.a, car.b)
        p2 = self.edge_start(car.b, nxt)
        d1 = self._dir(car.a, car.b)
        d2 = self._dir(car.b, nxt)
        cross = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(cross) < 1e-6:
            p1 = ((p0[0] + p2[0]) / 2, (p0[1] + p2[1]) / 2)
        else:  # intersection des deux droites
            t = ((p2[0] - p0[0]) * d2[1] - (p2[1] - p0[1]) * d2[0]) / cross
            p1 = (p0[0] + d1[0] * t, p0[1] + d1[1] * t)
        length = 0.0
        prev = p0
        for i in range(1, 9):
            q = _bez(p0, p1, p2, i / 8)
            length += math.dist(prev, q)
            prev = q
        car.turn = (p0, p1, p2, max(length, 0.1), nxt)

    # ------------------------------------------------------------ simulation
    def update(self, dt: float, obstacles: list[tuple[float, float]]) -> None:
        cars = [c for c in self.cars.values()]
        for car in cars:
            if car.driver != "ai":
                continue
            # Distance libre devant (voitures, piétons, joueurs).
            fx, fy = math.cos(car.heading), math.sin(car.heading)
            free = 30.0
            for other in cars:
                if other is car:
                    continue
                dx, dy = other.pos[0] - car.pos[0], other.pos[1] - car.pos[1]
                ahead = dx * fx + dy * fy
                side = abs(-dx * fy + dy * fx)
                if 0 < ahead < free and side < 2.4:
                    free = ahead - 5.0
            for ox, oy in obstacles:
                dx, dy = ox - car.pos[0], oy - car.pos[1]
                ahead = dx * fx + dy * fy
                side = abs(-dx * fy + dy * fx)
                if 0 < ahead < free + 3 and side < 2.2:
                    free = ahead - 3.5
            target = car.max_speed
            if car.seg == "turn":
                target = min(target, 5.5)
            if free < 14:
                target = min(target, max(0.0, free) * 0.7)
            if car.seg == "edge":
                remaining = self.edge_len(car.a, car.b) - car.t
                holder = self.reservations.get(car.b)
                if holder not in (None, car.id) and remaining < 12:
                    target = min(target, max(0.0, remaining - 1.0) * 0.8)
            acc = 4.0 if target > car.speed else 9.0
            car.speed += max(-acc * dt, min(acc * dt, target - car.speed))
            car.speed = max(0.0, car.speed)
            self._advance(car, car.speed * dt)

    def _advance(self, car: Car, dist: float) -> None:
        while dist > 0:
            if car.seg == "edge":
                L = self.edge_len(car.a, car.b)
                if car.t + dist < L:
                    car.t += dist
                    car.pos, car.heading = self.edge_point(car.a, car.b, car.t)
                    return
                holder = self.reservations.get(car.b)
                if holder not in (None, car.id):
                    car.t = L
                    car.speed = 0.0
                    car.pos, car.heading = self.edge_point(car.a, car.b, car.t)
                    return
                self.reservations[car.b] = car.id
                dist -= L - car.t
                self._plan_turn(car)
                car.seg, car.t = "turn", 0.0
            else:
                p0, p1, p2, L, nxt = car.turn
                if car.t + dist < L:
                    car.t += dist
                    u = car.t / L
                    q = _bez(p0, p1, p2, u)
                    dq = _bez_d(p0, p1, p2, u)
                    car.pos = q
                    if abs(dq[0]) + abs(dq[1]) > 1e-6:
                        car.heading = math.atan2(dq[1], dq[0])
                    return
                dist -= L - car.t
                if self.reservations.get(car.b) == car.id:
                    del self.reservations[car.b]
                car.a, car.b = car.b, nxt
                car.seg, car.t, car.turn = "edge", 0.0, None

    def release(self, car: Car) -> None:
        for node, holder in list(self.reservations.items()):
            if holder == car.id:
                del self.reservations[node]

    def nearest_car(self, p, radius: float = 4.0) -> Car | None:
        best = None
        for c in self.cars.values():
            d = math.dist(c.pos, p)
            if d < radius and (best is None or d < best[0]):
                best = (d, c)
        return best[1] if best else None


def _bez(p0, p1, p2, u):
    a = (1 - u) * (1 - u)
    b = 2 * (1 - u) * u
    c = u * u
    return (a * p0[0] + b * p1[0] + c * p2[0], a * p0[1] + b * p1[1] + c * p2[1])


def _bez_d(p0, p1, p2, u):
    return (2 * (1 - u) * (p1[0] - p0[0]) + 2 * u * (p2[0] - p1[0]),
            2 * (1 - u) * (p1[1] - p0[1]) + 2 * u * (p2[1] - p1[1]))
