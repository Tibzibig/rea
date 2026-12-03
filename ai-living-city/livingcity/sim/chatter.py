"""Petites répliques spontanées (bulles) : salutations, réactions, ragots.

Ces phrases courtes servent à la vie ambiante entre PNJ. Les vraies
conversations avec le joueur passent par le moteur de dialogue (ai/).
"""
from __future__ import annotations

import random

GREET = ["Salut {o} !", "Tiens, {o} ! Ça va ?", "Bonjour {o}.", "Oh, {o}, quelle surprise !", "Coucou {o} !",
         "{o} ! Ça fait un bail.", "Hé, {o}, tu vas bien ?"]
REPLY = ["Ça va, et toi ?", "Pas mal, la journée est longue.", "Je file, je suis en retard !",
         "On se voit plus tard ?", "Toujours la même routine…", "Super, et toi ?", "Bof, fatigué.",
         "Tu as entendu ce qui s'est passé ?", "Viens boire un café un de ces jours."]
COLD = ["Hm.", "…", "Tiens. Toi.", "Je n'ai pas le temps.", "Ouais, ouais."]
GOSSIP = ["Tu connais {p} ? {txt}", "Paraît que {p}… {txt}", "Méfie-toi de {p}.", "{p} ? Quelqu'un de bien, apparemment."]
TO_PLAYER_GOOD = ["Salut {p} !", "Hé, {p} ! Content de te voir.", "Bonjour {p} !", "{p} ! Toujours dans le coin ?"]
TO_PLAYER_BAD = ["Toi encore…", "Ne t'approche pas de moi.", "Je t'ai à l'œil, {p}.", "Va-t'en.", "On sait ce que tu as fait."]
FLEE = ["Au secours !", "Laissez-moi !", "À l'aide !", "Il est fou !", "Appelez la police !"]
HIT_BACK = ["Tu veux te battre ?!", "Ça ne va pas, non ?!", "Recommence et tu vas voir !"]


def pick(rng: random.Random, lines: list[str], **kw) -> str:
    return rng.choice(lines).format(**kw)


# ---------------------------------------------------------------- réactions aux interactions
REACT = {
    "greet_friend": ["Salut {p} !", "Hé, {p} ! Content de te voir.", "{p} ! Ça va ?"],
    "greet_stranger": ["Bonjour.", "Bonjour…?", "Euh, bonjour."],
    "greet_cold": ["Hm.", "…", "Ouais, ouais."],
    "compliment_ok": ["Oh, merci, c'est gentil !", "Ça fait plaisir à entendre.", "Vous êtes adorable."],
    "compliment_shy": ["Oh… euh, merci.", "Vous trouvez ? Merci…"],
    "compliment_cold": ["Garde tes compliments.", "C'est ça, oui."],
    "gift_happy": ["Vraiment ? Merci beaucoup !", "Oh, il ne fallait pas ! Merci !", "C'est trop gentil, merci !"],
    "gift_suspicious": ["Pourquoi vous me donnez ça ?", "C'est quoi l'arnaque ?", "Je… merci, mais c'est bizarre."],
    "invite_yes": ["Avec plaisir, je te suis !", "Un café ? Allez, d'accord !", "Bonne idée, j'ai besoin d'une pause."],
    "invite_no": ["Désolé, je n'ai pas le temps.", "Une autre fois, peut-être.", "Non merci."],
    "insult_angry": ["Pardon ?! Répète un peu ?", "Tu te prends pour qui ?", "Ça ne va pas, non ?"],
    "insult_sad": ["Pourquoi tu dis ça…", "C'est méchant…"],
    "help_ok": ["Bien sûr, je t'explique.", "Pas de souci, écoute."],
    "coffee_together": ["C'est sympa de prendre un café ensemble.", "Ça fait du bien, merci pour le café !"],
    "compliment_toomuch": ["Bon, ça suffit les compliments…", "Tu en fais un peu trop, non ?"],
    "help_tip": ["Bien sûr. {p}", "Écoute : {p}", "Alors, {p}"],
    "shoved": ["Hé ! Fais attention !", "Ça va pas de pousser comme ça ?!", "Non mais ho !"],
    "served_ok": ["Merci, c'est parfait !", "Super, merci !", "Impeccable, merci."],
    "served_wrong": ["Ce n'est pas ce que j'ai commandé…", "Euh, j'avais demandé autre chose.", "Vous vous êtes trompé."],
    "order_wait": ["Ça arrive bientôt ?", "Je commence à attendre, là…"],
    "order_left": ["Bon, tant pis, je m'en vais !", "J'ai attendu assez longtemps."],
}
ARGUE = ["Tu te fiches de moi ?!", "C'est toujours pareil avec toi !", "Arrête de raconter n'importe quoi !",
         "Je ne te parle plus !", "Tu vas me rendre ce que tu me dois ?", "Baisse d'un ton !", "C'est ta faute, pas la mienne !"]
COP_CALM = ["Bon, on se calme tous les deux !", "Police. Qu'est-ce qui se passe ici ?", "Circulez, et que je ne vous y reprenne pas."]
ORDER = ["Bonjour, je voudrais {item}, s'il vous plaît.", "{item}, s'il vous plaît !", "Pour moi ce sera {item}.",
         "Est-ce que je peux avoir {item} ?"]
STYLE_SPICE = {
    "argot": {"Bonjour.": "Wesh.", "Merci beaucoup": "Merci frère", "Avec plaisir": "Grave", "Ça ne va pas, non ?": "T'es sérieux là ?"},
    "soutenu": {"Salut": "Bonjour", "Hé, ": "Tiens, ", "Ça va ?": "Comment allez-vous ?", "je te suis": "je vous suis"},
}


def react(rng: random.Random, key: str, style: str = "", catch: str = "", p: str = "") -> str:
    line = rng.choice(REACT[key]).format(p=p or "toi")
    for a, b in STYLE_SPICE.get(style, {}).items():
        line = line.replace(a, b)
    if catch and rng.random() < 0.3 and key not in ("greet_cold",):
        line = f"{catch} {line[0].lower()}{line[1:]}" if catch.endswith((",", ":")) else f"{line} {catch}"
    return line.replace("  ", " ").strip()
