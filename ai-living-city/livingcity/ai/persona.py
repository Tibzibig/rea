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


# ---------------------------------------------------------------- façon de parler (V2)
_ARGOT = [("Bonjour", "Wesh"), ("bonjour", "wesh"), ("Je ne sais pas", "J'sais pas"), ("je ne sais pas", "j'sais pas"),
          ("C'est vraiment", "C'est trop"), ("fatigué", "crevé"), ("argent", "thunes"), ("voiture", "caisse"),
          ("Vraiment", "Grave"), ("D'accord", "Ça marche"), ("travail", "taf"), ("Super", "Trop bien")]
_SOUTENU = [("Salut", "Bonjour"), ("Ouais", "Oui"), ("crevé", "épuisé"), ("boulot", "travail"), ("Ha !", "Ah !"),
            ("T'es", "Vous êtes"), ("Bof", "Disons que")]
_EMO_OPENERS = {
    "en colère": ["Désolé, je suis à cran.", "Excuse-moi, je suis énervé."],
    "triste": ["Pardon, je n'ai pas trop le moral.", "Excuse-moi, je suis un peu triste aujourd'hui."],
    "effrayé": ["Vous m'avez fait peur…", "Je suis encore secoué…"],
    "joyeux": ["Ah, quelle bonne journée !", "Je suis de super humeur !"],
    "amusé": ["Ha ha !"],
    "méfiant": ["Hm.", "Qu'est-ce que vous me voulez, au juste ?"],
}


def stylize(npc, text: str, rng, now: float, opener: bool = False) -> str:
    """Applique le style de parole propre à l'habitant (et son émotion du moment)."""
    prof = npc.profile or {}
    style = prof.get("speech_style", "")
    if not text:
        return text
    if style == "argot":
        for a, b in _ARGOT:
            text = text.replace(a, b)
    elif style == "soutenu":
        for a, b in _SOUTENU:
            text = text.replace(a, b)
    elif style == "sec":
        sentences = text.split(". ")
        if len(sentences) > 2:               # va droit au but : deux phrases au plus
            text = ". ".join(sentences[:2])
            text = text if text.endswith((".", "!", "?", "…")) else text + "."
    elif style == "timide" and rng.random() < 0.5:
        text = "Euh… " + text[0].lower() + text[1:]
    elif style == "bavard" and rng.random() < 0.35:
        text += " " + rng.choice([f"D'ailleurs, {_life_event(npc)}.", f"Moi, je viens de {prof.get('origin', 'loin')}, d'ailleurs.",
                                  f"Et sinon, j'adore {prof.get('likes', 'la cuisine')}, mais bon, je m'égare."])
    elif style == "chaleureux" and rng.random() < 0.3:
        text += " " + rng.choice(["Prends soin de toi, hein.", "Ça me fait plaisir de discuter."])
    catch = prof.get("catchphrase", "")
    farewell = any(w in text.lower() for w in ("à plus", "prochaine", "bientôt", "je file", "bonne journée", "au revoir"))
    lead = catch.endswith((",", ":"))
    # Un tic en fin de phrase n'a pas de sens après une question (« Tu aimes le jazz ? En effet. »).
    if catch and rng.random() < 0.15 and catch not in text and not farewell and (lead or not text.rstrip().endswith("?")):
        text = f"{catch} {text[0].lower()}{text[1:]}" if lead else f"{text} {catch}"
    emo = npc.current_emotion(now) if hasattr(npc, "current_emotion") else "neutre"
    if opener and emo in _EMO_OPENERS and npc.emotion_intensity > 0.35:
        text = rng.choice(_EMO_OPENERS[emo]) + " " + text
    return fix_fr(text.replace("  ", " ").strip())


def _life_event(npc) -> str:
    return (npc.profile or {}).get("event_1p", "j'ai toujours vécu par ici")


_CONTRACT = [(" à le ", " au "), (" à les ", " aux "), (" de le ", " du "), (" de les ", " des "),
             (" À le ", " Au "), (" je a", " j'a"), (" je ai", " j'ai")]


def fix_fr(text: str) -> str:
    """Contractions françaises oubliées par l'assemblage des phrases (« à le jazz » -> « au jazz »)."""
    t = " " + text
    for a, b in _CONTRACT:
        t = t.replace(a, b)
    return t[1:]


def profile_lines(npc) -> list[str]:
    """Résumé de la personnalité unique, pour la fiche envoyée à Claude."""
    p = npc.profile or {}
    if not p:
        return []
    return [
        f"Histoire : {p['backstory']}",
        f"Façon de parler : {p['speech_desc']} (expression fétiche : « {p['catchphrase']} »).",
        f"Aime : {p['likes']}. N'aime pas : {p['dislikes']}. Peur : {p['fear']}.",
        f"Avis sur le quartier : {p['opinion']}.",
        f"Secret (ne le révèle qu'à quelqu'un de très proche, opinion > 60) : {p['secret']}.",
    ]
