"""Moteur de dialogue local (sans réseau).

Ce n'est pas un arbre de dialogues figé : chaque réponse est composée à partir
de l'état réel du PNJ (métier, humeur, besoins, emploi du temps, lieux, proches),
de sa mémoire du joueur et de sa relation avec lui. Il comprend des intentions
simples en français. Il sert de secours quand Claude n'est pas configuré ;
pour des conversations vraiment libres, utilisez le fournisseur Claude.
"""
from __future__ import annotations

import random
import re

from ..sim.city import place_at, place_the
from . import persona

INTENTS: list[tuple[str, list[str]]] = [
    ("insult", [r"\bcon(nard|ne)?\b", r"\bidiot", r"d[ée]bile", r"ta gueule", r"\bnul(le)?\b", r"cr[ée]tin", r"imb[ée]cile", r"abruti", r"\bbouffon"]),
    ("threat", [r"\btuer\b", r"\bje vais te (frapper|taper|d[ée]foncer|buter)", r"\bmenace", r"\bt'?[ée]clater"]),
    ("tell_name", [r"je m'?appelle\s+([a-zà-ÿ\-]+)", r"mon (pr[ée])?nom (c'est|est)\s+([a-zà-ÿ\-]+)", r"\bmoi c'?est\s+([a-zà-ÿ\-]+)"]),
    ("bye", [r"au revoir", r"\b[àa] plus\b", r"\bbye\b", r"bonne (journ[ée]e|soir[ée]e|nuit)", r"\bciao\b", r"\ba\+", r"je (dois|vais) y aller", r"\badieu\b"]),
    ("memory", [r"souviens", r"rappelles", r"on s'est (d[ée]j[àa] )?(vu|rencontr)", r"tu me connais"]),
    ("directions", [r"o[ùu] (est|se trouve|sont|trouver)", r"comment (aller|on va|je vais)", r"je cherche", r"c'est o[ùu]", r"direction", r"le plus proche"]),
    ("ask_name", [r"comment (tu t'appelles|vous vous appelez|t'appelles)", r"\bton (pr[ée])?nom\b", r"votre nom", r"qui es[- ]tu", r"vous [êe]tes qui", r"t'es qui"]),
    ("how", [r"[çc]a va", r"comment (vas|allez|tu vas)", r"la forme", r"quoi de beau"]),
    ("gossip", [r"tu connais", r"vous connaissez", r"quoi de neuf", r"des nouvelles", r"potins?", r"ragots?", r"rumeurs?", r"il se passe quoi", r"ce qui se passe"]),
    ("origin", [r"d'o[ùu] (tu viens|viens-tu|vous venez|venez-vous|tu es|vous [êe]tes)", r"originaire", r"tu viens d'o[ùu]"]),
    ("food", [r"manger", r"\bplat\b", r"cuisine pr[ée]f[ée]r", r"tu aimes quoi comme", r"\bfaim\b"]),
    ("feel", [r"tu as l'air", r"vous avez l'air", r"[çc]a n'a pas l'air", r"qu'est-ce qui (ne )?va pas", r"tu (es|t'es) (triste|f[âa]ch)"]),
    ("job", [r"travail", r"boulot", r"m[ée]tier", r"dans la vie", r"\bjob\b", r"tu bosses", r"profession"]),
    ("activity", [r"tu fais quoi", r"que fais", r"qu'est-ce que tu fais", r"o[ùu] (tu vas|vas-tu|allez-vous)", r"tu vas o[ùu]"]),
    ("home", [r"o[ùu] (tu habites|habites-tu|vous habitez)", r"\bhabite"]),
    ("self", [r"parle[- ]moi de toi", r"passion", r"loisir", r"tu aimes", r"vous aimez", r"r[êe]ve", r"objectif", r"projet", r"hobby"]),
    ("family", [r"famille", r"amis?\b", r"enfants?", r"mari\b", r"femme\b", r"copain", r"copine"]),
    ("time", [r"quelle heure", r"l'heure"]),
    ("money", [r"argent", r"pr[êe]te", r"\bthunes?\b", r"\bsous\b", r"\bfric\b", r"euros?"]),
    ("compliment", [r"sympa", r"gentil", r"\bbelle?\b", r"cool", r"g[ée]nial", r"merci", r"super", r"top", r"adorable", r"j'adore"]),
    ("greet", [r"\bbonjour", r"\bsalut", r"\bcoucou", r"\bhello", r"\bbonsoir", r"\byo\b", r"\bwesh", r"\bhey\b"]),
    ("yes", [r"^\s*(oui|ouais|ok|d'accord|carr[ée]ment|grave|exact)"]),
    ("no", [r"^\s*(non|nan|pas du tout|jamais)"]),
]


def detect(text: str) -> list[tuple[str, re.Match | None]]:
    t = text.lower().strip()
    found = []
    for intent, pats in INTENTS:
        for p in pats:
            m = re.search(p, t)
            if m:
                found.append((intent, m))
                break
    return found


class OfflineEngine:
    name = "local"

    def __init__(self, seed: int = 0):
        self.rng = random.Random(seed)
        self.used: dict[str, set[str]] = {}

    def _pick(self, npc_id: str, options: list[str]) -> str:
        used = self.used.setdefault(npc_id, set())
        fresh = [o for o in options if o not in used] or options
        choice = self.rng.choice(fresh)
        used.add(choice)
        if len(used) > 200:
            used.clear()
        return choice

    # -------------------------------------------------------------- salutation
    def greeting(self, world, npc, player) -> str:
        return persona.stylize(npc, self._greeting(world, npc, player), self.rng, world.clock.minutes, opener=True)

    def _greeting(self, world, npc, player) -> str:
        rel = world.relations.get(npc.id, player.id)
        tu = persona.uses_tu(npc, rel)
        name = world.known_name(npc, player)
        mems = [m for m in npc.memory.recall(world.clock.minutes, subject=player.id, k=3) if m.about == player.id]
        t = npc.traits
        if npc.injured_until > world.clock.minutes:
            return self._pick(npc.id, ["Aïe… je suis blessé, laissez-moi.", "Vous voyez bien que je souffre…"])
        if rel and rel.affinity < -25:
            base = [f"Encore {'toi' if tu else 'vous'}… Qu'est-ce que {'tu veux' if tu else 'vous voulez'} ?",
                    "Je n'ai rien à vous dire.", f"{name + ', ' if name else ''}je me souviens de ce que {'tu as' if tu else 'vous avez'} fait."]
            return self._pick(npc.id, base)
        if mems and rel and rel.familiarity > 5:
            last = mems[0]
            when = persona.ago(world.clock.minutes, last.t)
            if name:
                opts = [f"Ah, {name} ! Ça me fait plaisir de {'te' if tu else 'vous'} revoir.",
                        f"{name} ! On s'est vus {when}, non ?", f"Tiens, revoilà {name}. Quoi de neuf ?"]
            else:
                opts = [f"Oh, {'c’est toi' if tu else 'c’est vous'} ! On s'est croisés {when}.",
                        f"Je {'te' if tu else 'vous'} reconnais, on s'est parlé {when}."]
            if last.kind == "helped":
                opts.append(f"Merci encore pour le colis{', ' + name if name else ''} !")
            return self._pick(npc.id, opts)
        busy = npc.activity in ("work", "patrol") or bool(npc.path)
        if t["extraversion"] > 0.6:
            opts = ["Bonjour ! Je ne crois pas qu'on se connaisse ?", "Salut ! Nouveau dans le quartier ?",
                    "Hé bonjour ! Belle journée, hein ?" if 7 < world.clock.hour < 20 else "Bonsoir ! Encore debout à cette heure ?"]
        elif t["agreeableness"] < 0.35:
            opts = ["Oui ?", "Qu'est-ce que vous voulez ?", "Je peux vous aider ? Faites vite."]
        else:
            opts = ["Bonjour.", "Bonjour, je peux vous aider ?", "Euh… bonjour ?"]
        if busy:
            opts = [o + (" Je suis un peu pressé." if self.rng.random() < 0.6 else "") for o in opts]
        return self._pick(npc.id, opts)

    # -------------------------------------------------------------- réponse
    def reply(self, world, npc, player, text: str, history: list[dict]) -> dict:
        rel = world.relations.get(npc.id, player.id)
        tu = persona.uses_tu(npc, rel)
        te, ton, tu_ = ("te", "ton", "tu") if tu else ("vous", "votre", "vous")
        name = world.known_name(npc, player)
        intents = detect(text)
        kinds = [k for k, _ in intents]
        if "food" in kinds or "origin" in kinds:      # question précise : pas de réponse générique « parle-moi de toi »
            kinds = [k for k in kinds if k != "self"]
        out = {"reply": "", "emotion": "neutre", "affinity_change": 0, "remember": "", "learned_player_name": "",
               "action": "none", "place": ""}
        parts: list[str] = []
        t = npc.traits
        mood = npc.mood()
        here = npc.pos

        if "insult" in kinds or "threat" in kinds:
            severe = "threat" in kinds
            out["affinity_change"] = -15 if severe else -7
            out["emotion"] = "effrayé" if severe and t["bravery"] < 0.5 else "en colère"
            out["remember"] = "Cette personne m'a menacé." if severe else "Cette personne m'a insulté."
            if severe and t["bravery"] < 0.5:
                parts.append(self._pick(npc.id, ["Vous me faites peur… Je m'en vais.", "Laissez-moi tranquille, j'appelle la police !"]))
                out["action"] = "call_police" if t["conscientiousness"] > 0.4 else "end_conversation"
            elif t["agreeableness"] < 0.4 or t["bravery"] > 0.7:
                parts.append(self._pick(npc.id, ["Répète un peu pour voir ?", "Tu me parles autrement, compris ?", "Dégage avant que ça tourne mal."]))
                out["action"] = "end_conversation"
            else:
                parts.append(self._pick(npc.id, ["C'est vraiment pas gentil…", "Pourquoi vous dites ça ? Je ne vous ai rien fait.", "Bon. Je crois que la conversation est terminée."]))
                out["action"] = "end_conversation"
            out["reply"] = " ".join(parts)
            return out

        if "tell_name" in kinds:
            m = dict(intents)["tell_name"]
            given = (m.group(m.lastindex) if m and m.lastindex else "").strip(" .!,").capitalize()
            if given and given.lower() not in ("pas", "le", "la"):
                out["learned_player_name"] = given
                out["affinity_change"] += 2
                parts.append(self._pick(npc.id, [f"Enchanté, {given} ! Moi c'est {npc.first}.", f"{given}, c'est joli. Je suis {npc.first}.",
                                                 f"Ravi de {te} connaître, {given}. {npc.first} {npc.last}, pour {te} servir."]))
                name = given

        if "greet" in kinds and not parts and len(history) > 1:
            parts.append(self._pick(npc.id, ["Re-bonjour !", "Oui, bonjour, on vient de se dire bonjour, non ?"]))
        elif "greet" in kinds and not parts:
            parts.append(self._pick(npc.id, ["Bonjour !", "Salut !", "Bonjour à " + te + " aussi."]))
            out["affinity_change"] += 1

        if "ask_name" in kinds:
            parts.append(self._pick(npc.id, [f"Je m'appelle {npc.first}. {npc.first} {npc.last}.", f"{npc.first}. Et {tu_} ?",
                                             f"Moi ? {npc.first} {npc.last}. On me connaît bien dans le coin."]))

        if "how" in kinds:
            mw = npc.mood_word()
            needs = persona.needs_words(npc)
            if mood > 0.2:
                parts.append(self._pick(npc.id, ["Ça va très bien, merci !", "Super bien, franchement.", f"Ça roule ! Je suis {mw}."]))
            elif mood < -0.2:
                why = f" Je {needs[0].replace('est ', 'suis ').replace('a faim', 'ai faim').replace('se sent', 'me sens').replace("s'ennuie", "m'ennuie")}." if needs else ""
                parts.append(self._pick(npc.id, ["Bof, pas terrible." + why, "Honnêtement ? Ça pourrait aller mieux." + why]))
            else:
                parts.append(self._pick(npc.id, ["Ça va, tranquille.", "On fait aller.", "Comme un lundi." if world.clock.weekday == 0 else "Ça va, la routine."]))
            parts.append(self._pick(npc.id, [f"Et {tu_} ?", ""]))

        if "job" in kinds:
            wp = world.city.buildings.get(npc.workplace or "")
            if wp:
                h1, h2 = int(npc.work_start) % 24, int(npc.work_end) % 24
                parts.append(self._pick(npc.id, [f"Je suis {npc.job_title} {place_at(wp.name)}, de {h1} h à {h2} h.",
                                                 f"{npc.job_title.capitalize()}, {place_at(wp.name)}. C'est {'pas mal' if mood > 0 else 'fatigant'}.",
                                                 f"Je bosse {place_at(wp.name)} comme {npc.job_title}."]))
            else:
                parts.append(f"Moi ? Je suis {npc.job_title}.")
            if "travail pour moi" in text.lower() or "embauche" in text.lower() or "cherche du travail" in text.lower():
                depot = world.city.by_kind["depot"][0]
                parts.append(f"Si {tu_} cherche{'s' if tu else 'z'} du travail, {'va' if tu else 'allez'} voir {place_at(depot.name)}, ils cherchent toujours des livreurs.")
                out["action"], out["place"] = "give_directions", depot.name

        if "activity" in kinds and "job" not in kinds:
            parts.append(f"Là ? {persona.activity_first_person(world, npc).capitalize()}.")

        if "home" in kinds:
            home = world.city.buildings[npc.home]
            if (rel and rel.trust > 45) or t["agreeableness"] > 0.7:
                parts.append(f"J'habite {place_at(home.name)}.")
            else:
                parts.append(self._pick(npc.id, ["Pas loin d'ici. Je ne donne pas mon adresse à des inconnus.", "Dans le quartier, c'est tout ce que je dirai."]))

        if "directions" in kinds:
            place = world.city.find_place(text)
            if place:
                d = world.city.direction_words(here, place.door)
                parts.append(self._pick(npc.id, [f"{place_the(place.name).capitalize() if place_the(place.name)[0].islower() else place.name} ? C'est {d}, {world.city.street_name(place.door)}.",
                                                 f"Pour {place_the(place.name)}, c'est {d}. {'Tu ne peux pas te' if tu else 'Vous ne pouvez pas vous'} tromper.",
                                                 f"Ah, {place_the(place.name)}… C'est {d}, {world.city.street_name(place.door)}."]))
                out["action"], out["place"] = "give_directions", place.name
            else:
                parts.append(self._pick(npc.id, ["Hmm, je ne vois pas de quoi tu parles." if tu else "Hmm, je ne vois pas de quoi vous parlez.",
                                                 "Aucune idée, désolé. Il y a le parc au centre, les commerces autour."]))

        if "time" in kinds:
            h = world.clock.hour
            parts.append(f"Il est {int(h)} h {int((h % 1) * 60):02d}.")

        if "memory" in kinds:
            mems = [m for m in npc.memory.about(player.id)]
            if not mems:
                parts.append(self._pick(npc.id, ["Non, désolé, je ne crois pas qu'on se connaisse.", "Hmm… non, ça ne me dit rien."]))
            else:
                m = max(mems, key=lambda m: (m.importance, m.t))
                txt = m.text.replace("Cette personne", "tu" if tu else "vous").replace("cette personne", "toi" if tu else "vous")
                parts.append(f"Oui, je me souviens. {persona.ago(world.clock.minutes, m.t).capitalize()} : {txt}")

        if "gossip" in kinds:
            target_name = None
            for other in world.npcs:
                if other.first.lower() in text.lower() and other is not npc:
                    target_name = other
                    break
            if target_name:
                r = world.relations.get(npc.id, target_name.id)
                if r and r.familiarity > 10:
                    view = "je l'adore" if r.affinity > 40 else "on s'entend bien" if r.affinity > 10 else "on ne se parle pas trop" if r.affinity > -15 else "je ne l'aime pas beaucoup"
                    parts.append(f"{target_name.first} ? C'est {('ma famille' if r.kind == 'family' else 'un' + ('e' if target_name.gender == 'f' else '') + ' ' + r.label())}, {target_name.job_title}. Franchement, {view}.")
                else:
                    parts.append(f"{target_name.first} ? Le nom me dit quelque chose, sans plus.")
            else:
                gos = [m for m in npc.memory.recall(world.clock.minutes, k=10) if m.kind in ("gossip", "crime") and m.about != player.id]
                about_player = [m for m in npc.memory.about(player.id) if m.kind == "gossip"]
                if about_player and t["agreeableness"] < 0.6:
                    parts.append(f"Ce qu'on raconte ? Justement… on parle de {te} dans le quartier. {about_player[-1].text}")
                elif gos:
                    parts.append(f"Il paraît que… {gos[0].text}")
                else:
                    people = persona.close_people(world, npc, 3)
                    if people:
                        parts.append(self._pick(npc.id, [f"Pas grand-chose. Je vois souvent {people[0].split(' (')[0]}, sinon c'est calme.",
                                                         "Rien de spécial, le quartier est tranquille en ce moment."]))
                    else:
                        parts.append("Rien de spécial, c'est calme.")

        if "self" in kinds:
            parts.append(self._pick(npc.id, [f"J'adore {npc.interests[0]}, et un peu {npc.interests[1]} aussi.",
                                             f"Mon truc, c'est {npc.interests[0]}. Et un jour, j'aimerais {persona.first_person_goal(npc.goal)}.",
                                             f"Mon rêve ? {persona.first_person_goal(npc.goal).capitalize()}. En attendant, {npc.interests[1]} me change les idées."]))

        if "family" in kinds:
            people = persona.close_people(world, npc, 3)
            if people:
                parts.append("Mes proches ? " + ", ".join(p.split(" (")[0] + " (" + p.split(" (")[1].split(",")[0] + ")" for p in people) + ".")
            else:
                parts.append("Je suis plutôt solitaire, en ce moment.")

        if "money" in kinds:
            if rel and rel.affinity > 50 and npc.money > 100:
                parts.append("Bon… pour toi, je veux bien dépanner, mais c'est la dernière fois." if tu else "Je ne prête pas d'argent, désolé.")
            else:
                parts.append(self._pick(npc.id, ["De l'argent ? Je n'en ai déjà pas assez pour moi.", "Si tu veux gagner de l'argent, le dépôt cherche des livreurs." if tu else "Le dépôt de livraison embauche, si vous cherchez du travail."]))
                out["affinity_change"] -= 1

        if "compliment" in kinds:
            out["affinity_change"] += 3
            out["emotion"] = "joyeux"
            parts.append(self._pick(npc.id, ["C'est gentil, merci !", "Oh, merci, ça fait plaisir.", "Ha ! Toi aussi, t'es sympa." if tu else "Merci, vous aussi."]))

        if "bye" in kinds:
            nm = f", {name}" if name else ""
            parts.append(self._pick(npc.id, [f"À plus{nm} !", f"Bonne journée{nm} !" if world.clock.hour < 18 else f"Bonne soirée{nm} !", f"Au revoir{nm}, à bientôt j'espère."]))
            out["action"] = "end_conversation"

        prof = npc.profile or {}
        if "origin" in kinds and prof:
            parts.append(self._pick(npc.id, [f"Je viens de {prof['origin']}.", f"Moi ? De {prof['origin']}, à la base.",
                                             f"Je suis originaire de {prof['origin']}. Et {prof.get('event_1p', 'je suis ici depuis longtemps')}."]))
        if "food" in kinds and prof:
            parts.append(self._pick(npc.id, [f"Ce que je préfère ? {prof['likes'].capitalize()}, sans hésiter.",
                                             f"J'adore {prof['likes']}. Par contre {prof['dislikes']}, très peu pour moi."
                                             if prof['likes'] != prof['dislikes'] else f"J'adore {prof['likes']}."]))
        if "feel" in kinds:
            emo = npc.current_emotion(world.clock.minutes)
            why = next((m.text for m in npc.memory.recall(world.clock.minutes, k=3) if abs(m.valence) > 0.3), "")
            if emo in ("en colère", "triste", "effrayé", "méfiant"):
                parts.append(f"Oui… je suis {emo}." + (f" {why}" if why else ""))
                if rel and rel.affinity > 20:
                    out["affinity_change"] += 2
            elif emo in ("joyeux", "amusé"):
                parts.append("Non, au contraire, je suis de bonne humeur !")
            else:
                parts.append("Ça va, juste une journée normale.")
        if "self" in kinds and prof and rel and rel.affinity > 60 and self.rng.random() < 0.5:
            parts.append(f"Je vais te confier un truc : je {prof['secret']}. Garde-le pour toi.")
            out["remember"] = out["remember"] or "J'ai confié un secret à cette personne."

        if not parts:
            if "yes" in kinds:
                parts.append(self._pick(npc.id, ["D'accord.", "Ah, bien.", "Je vois."]))
            elif "no" in kinds:
                parts.append(self._pick(npc.id, ["Ah bon ?", "Comme tu veux." if tu else "Comme vous voulez.", "Dommage."]))
            elif "?" in text:
                parts.append(self._pick(npc.id, ["Bonne question… je n'en sais trop rien.", "Aucune idée, honnêtement.", "Hmm, je ne saurais pas te dire." if tu else "Hmm, je ne saurais pas vous dire."]))
            else:
                parts.append(self._pick(npc.id, ["Ah oui ?", "Hmm, je vois.", "Intéressant.", "Ha, d'accord.", "Ah bon."]))

        # Relance naturelle, selon la personnalité.
        if out["action"] == "none" and t["extraversion"] > 0.5 and self.rng.random() < 0.5:
            if not name and "tell_name" not in kinds:
                parts.append(self._pick(npc.id, [f"Et {tu_}, c'est quoi {ton} nom ?", f"Au fait, {tu_} t'appelles comment ?" if tu else "Au fait, vous êtes… ?"]))
            else:
                parts.append(self._pick(npc.id, [f"{tu_.capitalize()} aime{'s' if tu else 'z'} {npc.interests[0]}, {tu_} ?",
                                                 f"Qu'est-ce qui {te} amène dans le coin ?", "Il fait bon aujourd'hui, non ?"]))
        if npc.needs["energy"] < 20 and out["action"] == "none" and self.rng.random() < 0.4:
            parts.append("Bon, excuse-moi, je suis crevé." if tu else "Excusez-moi, je suis épuisé.")
            out["action"] = "end_conversation"
        out["reply"] = persona.stylize(npc, " ".join(p for p in parts if p).strip(), self.rng, world.clock.minutes)
        if out["affinity_change"] > 0:
            out["emotion"] = out["emotion"] if out["emotion"] != "neutre" else "joyeux"
        return out
