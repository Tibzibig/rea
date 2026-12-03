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
