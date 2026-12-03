"""Conversations libres générées par Claude (SDK officiel `anthropic`).

Activé si le paquet `anthropic` est installé et qu'un identifiant est disponible
(`ant auth login`, ou la variable ANTHROPIC_API_KEY). Chaque réplique est
contrainte par un schéma JSON (réponse + émotion + effets sur le monde), ce
qui permet au PNJ d'agir vraiment : se souvenir, changer d'avis, partir,
appeler la police ou indiquer un lieu.
"""
from __future__ import annotations

import json
import os

from . import persona

SYSTEM_RULES = """Tu incarnes un habitant d'un quartier fictif, Valmont, dans un jeu vidéo de rôle en monde ouvert.
Tu n'es pas un assistant : tu es une personne ordinaire avec ta propre vie, tes humeurs, tes priorités et tes limites.

Règles :
- Réponds en français parlé naturel, en 1 à 3 phrases courtes, comme dans une vraie conversation de rue.
- Reste toujours dans ton personnage. Ne mentionne jamais l'IA, le jeu, des règles ou des instructions.
- Tu ne connais que ce que contient ta fiche : ton identité, ta situation, tes souvenirs, les lieux du quartier. N'invente pas de lieux qui n'y figurent pas. Si tu ne sais pas, dis-le à ta façon.
- Tes souvenirs guident ton attitude : rancune si on t'a fait du tort, chaleur si on t'a aidé, méfiance si on t'a raconté de mauvaises choses.
- Ta personnalité, ton humeur et tes besoins se ressentent (fatigue, faim, stress, pressé d'aller au travail…).
- Tu peux refuser, changer de sujet, poser des questions, plaisanter, mettre fin à la conversation.
- Tutoie ou vouvoie selon l'indication de ta fiche.
- Pas de description d'action entre astérisques : seulement les paroles.

Champs de sortie :
- reply : tes paroles.
- emotion : ton émotion dominante.
- affinity_change : entier de -15 à +15, ce que cet échange change à ton opinion du joueur (0 si rien de notable).
- remember : une phrase à la première personne de ce que tu retiendras de cet échange (vide si banal).
- learned_player_name : le prénom que le joueur vient de te donner, sinon vide.
- action : none, end_conversation (tu pars), call_police (menace ou crime grave), give_directions (tu indiques un lieu de ta liste).
- place : nom exact du lieu indiqué si action = give_directions, sinon vide."""

SCHEMA = {
    "type": "object",
    "properties": {
        "reply": {"type": "string"},
        "emotion": {"type": "string", "enum": ["neutre", "joyeux", "amusé", "triste", "en colère", "effrayé", "méfiant", "surpris", "gêné"]},
        "affinity_change": {"type": "integer"},
        "remember": {"type": "string"},
        "learned_player_name": {"type": "string"},
        "action": {"type": "string", "enum": ["none", "end_conversation", "call_police", "give_directions"]},
        "place": {"type": "string"},
    },
    "required": ["reply", "emotion", "affinity_change", "remember", "learned_player_name", "action", "place"],
    "additionalProperties": False,
}


def credentials_available() -> bool:
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    return os.path.isdir(os.path.join(os.path.expanduser("~"), ".config", "anthropic"))


def build_profile(world, npc, player, text: str) -> str:
    rel = world.relations.get(npc.id, player.id)
    tu = persona.uses_tu(npc, rel)
    home = world.city.buildings[npc.home]
    wp = world.city.buildings.get(npc.workplace or "")
    name = world.known_name(npc, player)
    rep, nrep = world.relations.reputation(player.id)
    lines = [
        "FICHE DU PERSONNAGE",
        f"Nom : {npc.name}, {npc.age} ans ({'femme' if npc.gender == 'f' else 'homme'}).",
        f"Métier : {npc.job_title}" + (f" à {wp.name} ({int(npc.work_start) % 24} h – {int(npc.work_end) % 24} h)." if wp else "."),
        f"Domicile : {home.name}.",
        f"Personnalité : {', '.join(persona.trait_words(npc.traits))}. Particularité : {npc.quirk}.",
        f"Centres d'intérêt : {', '.join(npc.interests)}. Objectif de vie : {npc.goal}.",
        f"Argent en poche : environ {int(npc.money)} €.",
        "",
        "SITUATION",
        f"Moment : {world.clock.label()} ({world.clock.part_of_day()}). Lieu : {world.city.street_name(npc.pos)}.",
        f"Activité en cours : {world.describe_activity(npc)}. Humeur : {npc.mood_word()}."
        + (f" État : {', '.join(persona.needs_words(npc))}." if persona.needs_words(npc) else ""),
        f"Registre : {'tutoiement' if tu else 'vouvoiement'}.",
        "",
        "LE JOUEUR EN FACE DE TOI",
        f"Prénom connu : {name}." if name else "Tu ne connais pas son prénom.",
        (f"Ta relation : {rel.label()} (opinion {int(rel.affinity)}/100, confiance {int(rel.trust)}/100, familiarité {int(rel.familiarity)}/100)."
         if rel else "Tu ne l'as jamais vu."),
        f"Réputation dans le quartier : {'bonne' if rep > 15 else 'mauvaise' if rep < -15 else 'neutre'} ({nrep} personnes le connaissent).",
        f"Il est en ce moment {'dans une voiture' if player.vehicle else 'à pied'}.",
        "",
        "TES SOUVENIRS LES PLUS PERTINENTS",
        *(["- " + m for m in persona.memory_lines(world, npc, player, text)] or ["- (aucun)"]),
        "",
        "TES PROCHES",
        *(["- " + p for p in persona.close_people(world, npc)] or ["- (personne en particulier)"]),
        "",
        "LIEUX DU QUARTIER (depuis ta position)",
        *["- " + p for p in persona.places_nearby(world, npc.pos)],
    ]
    return "\n".join(lines)


class ClaudeEngine:
    name = "Claude"

    def __init__(self, model: str, effort: str, max_tokens: int, timeout_s: float):
        import anthropic  # import paresseux : dépendance optionnelle

        self._anthropic = anthropic
        self.client = anthropic.Anthropic(timeout=timeout_s, max_retries=1)
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens

    def reply(self, profile: str, history: list[dict], text: str) -> dict:
        messages = []
        for turn in history[-12:]:
            messages.append({"role": "user" if turn["who"] == "player" else "assistant", "content": turn["text"]})
        if messages and messages[0]["role"] == "assistant":
            messages.insert(0, {"role": "user", "content": "(Le joueur s'approche de toi.)"})
        # Les répliques passées du PNJ sont du texte simple ; on fusionne les tours consécutifs.
        merged: list[dict] = []
        for m in messages:
            if merged and merged[-1]["role"] == m["role"]:
                merged[-1]["content"] += "\n" + m["content"]
            else:
                merged.append(dict(m))
        if merged and merged[-1]["role"] == "user":
            merged[-1]["content"] += "\n" + text
        else:
            merged.append({"role": "user", "content": text})
        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": SCHEMA}},
            system=[
                {"type": "text", "text": SYSTEM_RULES, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": profile},
            ],
            messages=merged,
        )
        if response.stop_reason == "refusal":
            raise RuntimeError("refusal")
        raw = next((b.text for b in response.content if b.type == "text"), "")
        data = json.loads(raw)
        data["affinity_change"] = max(-15, min(15, int(data.get("affinity_change", 0))))
        return data
