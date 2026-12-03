"""Prise de décision autonome des PNJ (IA par utilité).

Chaque PNJ évalue ses options selon ses besoins (faim, énergie, vie sociale,
loisirs), son argent, son emploi du temps, sa personnalité et l'heure.
Il choisit l'activité la plus utile, avec une part d'imprévisibilité.
Aucun script fixe : deux PNJ identiques au départ divergent vite.
"""
from __future__ import annotations

import random

from .npc import NPC, OPEN_HOURS


def in_window(h: float, start: float, end: float) -> bool:
    """h dans [start, end[ sur un cadran de 24 h ; end peut dépasser 24."""
    h %= 24
    if end <= start:
        end += 24
    if h < start:
        h += 24
    return start <= h < end


def is_open(kind: str, hour: float) -> bool:
    o, c = OPEN_HOURS.get(kind, (0, 24))
    return c - o >= 24 or in_window(hour, o, c)


def sleep_time(npc: NPC, hour: float) -> bool:
    return in_window(hour, npc.bed, npc.wake)


def work_time(npc: NPC, hour: float, weekday: int) -> bool:
    if not npc.workplace:
        return False
    if npc.job_kind not in ("police", "clinic", "bar", "cafe", "shop") and weekday >= 5:
        return False  # bureaux, dépôt, garage fermés le week-end
    return in_window(hour, npc.work_start, npc.work_end)


ACTIVITY_LABELS = {
    "sleep": "dort", "work": "travaille", "eat": "mange", "shop": "fait ses courses",
    "socialize": "voit du monde", "stroll": "se promène", "relax": "se repose chez soi",
    "patrol": "patrouille", "commute": "se déplace", "idle": "flâne", "flee": "s'enfuit",
    "chase": "poursuit un suspect", "talk": "discute", "injured": "est blessé", "clinic": "se fait soigner",
    "jog": "fait son jogging", "bench": "se repose sur un banc", "follow": "vous accompagne",
    "argue": "se dispute", "respond": "intervient sur une dispute",
}


def choose_activity(npc: NPC, world, rng: random.Random) -> tuple[str, str | None, float]:
    """Renvoie (activité, bâtiment cible, durée en minutes de jeu)."""
    hour = world.clock.hour
    wd = world.clock.weekday
    t = npc.traits
    n = npc.needs
    city = world.city
    here = world.npc_xy(npc)
    options: list[tuple[float, str, str | None, float]] = []

    def add(score, act, target, dur):
        options.append((score + rng.uniform(0, 12), act, target, dur))

    if npc.injured_until > world.clock.minutes:
        clinic = city.nearest("clinic", here)
        return ("clinic", clinic.id if clinic else npc.home, 120)

    if sleep_time(npc, hour):
        add(95 + (100 - n["energy"]) * 0.3, "sleep", npc.home, _minutes_until(hour, npc.wake))
    else:
        add((100 - n["energy"]) * 0.9 - 25, "sleep", npc.home, 90)

    if work_time(npc, hour, wd):
        dur = _minutes_until(hour, npc.work_end % 24)
        score = 80 + t["conscientiousness"] * 30 - max(0, n["energy"] < 15) * 40
        act = "patrol" if npc.job_kind == "police" else "work"
        add(score, act, npc.workplace, dur)

    # Manger : café si on a de l'argent et qu'il est ouvert, sinon à la maison.
    hunger_score = n["hunger"] * 1.1 - 20
    meal_hours = in_window(hour, 7, 9) or in_window(hour, 12, 14) or in_window(hour, 19, 21)
    if meal_hours:
        hunger_score += 18
    cafe = city.nearest("cafe", here)
    if cafe and is_open("cafe", hour) and npc.money > 15:
        add(hunger_score + t["extraversion"] * 10, "eat", cafe.id, rng.uniform(25, 50))
    add(hunger_score - 5, "eat", npc.home, 40)

    shop = city.nearest("shop", here)
    if shop and is_open("shop", hour) and npc.money > 25:
        add(18 + (n["hunger"] > 50) * 12 + rng.uniform(0, 10), "shop", shop.id, rng.uniform(12, 25))

    soc = (100 - n["social"]) * 0.7 + t["extraversion"] * 25 - 10
    if in_window(hour, 18, 24):
        soc += 15
    bars = [b for b in city.by_kind.get("bar", []) if is_open("bar", hour)]
    if bars and npc.money > 20 and npc.age < 75:
        add(soc + (in_window(hour, 19, 26) * 10), "socialize", rng.choice(bars).id, rng.uniform(60, 150))
    park = city.by_kind.get("park", [None])[0]
    if park and in_window(hour, 7, 21):
        add(soc * 0.6 + (100 - n["fun"]) * 0.4 + t["openness"] * 15, "stroll", park.id, rng.uniform(30, 80))
        if cafe and is_open("cafe", hour) and npc.money > 10:
            add(soc * 0.8, "socialize", cafe.id, rng.uniform(30, 70))
        if npc.age < 55 and n["energy"] > 50 and in_window(hour, 6, 21):
            sporty = (in_window(hour, 6, 9) or in_window(hour, 18, 21)) * 15
            add((100 - n["fun"]) * 0.3 + t["conscientiousness"] * 15 + sporty - 8, "jog", park.id, rng.uniform(20, 40))
        if npc.age > 45 or t["extraversion"] < 0.4:
            add(soc * 0.45 + (100 - n["energy"]) * 0.2 + 4, "bench", park.id, rng.uniform(20, 60))

    add(28 + t["neuroticism"] * 10 - t["extraversion"] * 10, "relax", npc.home, rng.uniform(40, 120))

    options.sort(reverse=True)
    _, act, target, dur = options[0]
    return act, target, max(10.0, dur)


def _minutes_until(hour: float, target_hour: float) -> float:
    d = (target_hour - hour) % 24
    return max(10.0, d * 60)
