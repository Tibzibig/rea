"""Mise en forme de l'identité et de la situation d'un PNJ (texte lisible).

Partagé par le moteur Claude (prompt) et le moteur local (réponses).
"""
from __future__ import annotations

import math


def trait_words(t: dict[str, float]) -> list[str]:
    words = []
    pick = [
        ("extraversion", "très sociable et bavard", "réservé et discret"),
        ("agreeableness", "chaleureux et bienveillant", "direct, voire abrupt"),
        ("conscientiousness", "organisé et sérieux", "désordonné et insouciant"),
        ("neuroticism", "anxieux et susceptible", "calme et posé"),
        ("openness", "curieux et ouvert d'esprit", "attaché à ses habitudes"),
        ("bravery", "courageux", "craintif"),
    ]
    for key, hi, lo in pick:
        v = t.get(key, 0.5)
        if v >= 0.62:
            words.append(hi)
        elif v <= 0.38:
            words.append(lo)
    return words or ["équilibré"]


def ago(now: float, t: float) -> str:
    m = max(0.0, now - t)
    if m < 5:
        return "à l'instant"
    if m < 60:
        return f"il y a {int(m)} minutes"
    if m < 24 * 60:
        h = int(m // 60)
        return f"il y a {h} heure{'s' if h > 1 else ''}"
    d = int(m // 1440)
    return "hier" if d == 1 else f"il y a {d} jours"


def uses_tu(npc, rel) -> bool:
    if "vouvoie" in npc.quirk:
        return False
    if "tutoie" in npc.quirk:
        return True
    if rel and rel.familiarity > 25:
        return True
    return npc.age < 35


def needs_words(npc) -> list[str]:
    n = npc.needs
    out = []
    if n["hunger"] > 70:
        out.append("a faim")
    if n["energy"] < 25:
        out.append("est épuisé")
    elif n["energy"] < 45:
        out.append("est un peu fatigué")
    if n["social"] < 25:
        out.append("se sent seul")
    if n["fun"] < 25:
        out.append("s'ennuie")
    if npc.money < 20:
        out.append("est presque fauché")
    return out


def close_people(world, npc, k: int = 5) -> list[str]:
    rels = []
    for other in world.npcs:
        r = world.relations.get(npc.id, other.id)
        if r and (r.kind == "family" or abs(r.affinity) >= 30) and r.familiarity >= 20:
            rels.append((abs(r.affinity) + (40 if r.kind == "family" else 0), other, r))
    rels.sort(key=lambda x: -x[0])
    return [f"{o.name} ({r.label()}, {o.job_title})" for _, o, r in rels[:k]]


def places_nearby(world, pos) -> list[str]:
    out = []
    for b in world.city.buildings.values():
        if b.kind in ("home", "apartment"):
            continue
        out.append((math.dist(b.door, pos), b))
    out.sort(key=lambda x: x[0])
    return [f"{b.name} ({world.city.direction_words(pos, b.door)}, {world.city.street_name(b.door)})" for _, b in out[:12]]


def memory_lines(world, npc, player, query: str, k: int = 7) -> list[str]:
    now = world.clock.minutes
    mems = npc.memory.recall(now, subject=player.id, query=query, k=k)
    lines = []
    for m in mems:
        about = "toi (le joueur)" if m.about == player.id else m.about
        lines.append(f"[{ago(now, m.t)}] ({about}) {m.text}")
    return lines


def first_person_goal(goal: str) -> str:
    out = goal
    for a, b in ((" se ", " me "), ("se ", "me "), (" son ", " mon "), (" sa ", " ma "), (" ses ", " mes ")):
        if out.startswith(a.strip() + " ") and a.startswith(" "):
            continue
        out = out.replace(a, b) if a.startswith(" ") else (b + out[len(a):] if out.startswith(a) else out)
    return out


def activity_first_person(world, npc) -> str:
    from ..sim.city import place_at
    if npc.path:
        dest = world.city.buildings.get(npc.target or "")
        return f"je vais {place_at(dest.name)}" if dest else "je me balade"
    where = f" {place_at(world.city.buildings[npc.inside].name)}" if npc.inside else ""
    return {
        "work": "je travaille", "patrol": "je suis en patrouille", "eat": "je mange un morceau", "shop": "je fais mes courses",
        "socialize": "je retrouve des amis", "stroll": "je me promène", "relax": "je me repose", "sleep": "j'essayais de dormir",
        "chase": "je poursuis quelqu'un", "clinic": "je vais me faire soigner",
    }.get(npc.activity, "je traîne un peu") + where
