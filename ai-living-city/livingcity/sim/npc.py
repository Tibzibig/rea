"""Données d'un PNJ et génération procédurale de la population."""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from .memory import MemoryStore

FIRST_F = ["Léa", "Inès", "Camille", "Nadia", "Sofia", "Chloé", "Amina", "Julie", "Manon", "Yasmine",
           "Clara", "Sarah", "Lina", "Emma", "Rose", "Fatou", "Mei", "Elena", "Agathe", "Zoé", "Margot",
           "Salomé", "Aïcha", "Louise", "Nora", "Hélène", "Brigitte", "Odile", "Priya", "Ana"]
FIRST_M = ["Lucas", "Karim", "Hugo", "Mathis", "Youssef", "Thomas", "Bilal", "Nathan", "Antoine",
           "Moussa", "Léo", "Rayan", "Julien", "Paul", "Samir", "Victor", "Malik", "Bastien", "Théo",
           "Omar", "Gaspard", "Jean", "Marcel", "Diego", "Kenji", "Ibrahim", "Florian", "Rémi", "Noé", "Arthur"]
LAST = ["Martin", "Benali", "Durand", "Moreau", "Nguyen", "Lefèvre", "Traoré", "Garnier", "Rossi",
        "Fontaine", "Haddad", "Chevalier", "Diallo", "Mercier", "Lambert", "Da Silva", "Roux", "Petit",
        "Kowalski", "Bertin", "Ferreira", "Marchand", "Okafor", "Lemaire", "Bouvier", "Caron", "Meyer",
        "Ait-Ali", "Perrin", "Vidal", "Tanaka", "Schmitt", "Leclerc", "Barbier", "Duval", "Renaud"]

INTERESTS = ["le football", "la cuisine", "les jeux vidéo", "la musique électro", "le jazz", "la lecture",
             "le jardinage", "la photo", "les voitures", "le cinéma", "la randonnée", "les échecs",
             "la danse", "la politique locale", "les séries", "le vélo", "la peinture", "la pêche",
             "le rap", "l'astronomie", "la mode", "la boxe", "les brocantes", "le théâtre"]

GOALS = ["économiser pour ouvrir son propre commerce", "trouver l'amour", "obtenir une promotion",
         "quitter le quartier un jour", "rembourser une dette", "passer plus de temps avec sa famille",
         "devenir musicien", "acheter une voiture", "reprendre ses études", "se remettre en forme",
         "retrouver un vieil ami perdu de vue", "vivre tranquillement sa retraite", "monter une association de quartier"]

QUIRKS = ["parle beaucoup avec les mains", "fait souvent des jeux de mots", "est toujours pressé",
          "se plaint de la météo", "cite des proverbes", "tutoie tout le monde", "vouvoie tout le monde",
          "est très curieux des nouveaux venus", "est un peu méfiant", "rit facilement",
          "est d'humeur sarcastique", "raconte des anecdotes sur le quartier", "est timide au premier abord"]

ORIGINS = ["Valmont même", "Marseille", "Lille", "Lyon", "Bordeaux", "la Bretagne", "Alger", "Dakar", "Lisbonne",
           "Naples", "Hanoï", "Casablanca", "Bamako", "un petit village du Jura", "Toulouse", "Strasbourg",
           "Port-au-Prince", "Varsovie", "Tunis", "Montréal", "la Réunion", "Kinshasa", "Nantes", "Grenoble"]
LIFE_EVENTS = ["a perdu son père il y a deux ans", "vient de divorcer", "s'est installé ici il y a six mois",
               "a gagné un petit tournoi local l'an dernier", "a fait le tour du monde à vingt ans",
               "a ouvert puis fermé un restaurant", "élève seul(e) ses enfants", "s'occupe de sa mère malade",
               "a grandi dans ce quartier et n'en est jamais parti", "a changé de métier à quarante ans",
               "a été champion de natation au lycée", "a failli devenir comédien", "vient de devenir grand-parent",
               "a passé dix ans à l'étranger", "a un chien nommé Biscotte"]
# Les mêmes événements, racontés à la première personne (même ordre).
LIFE_EVENTS_1P = ["j'ai perdu mon père il y a deux ans", "je viens de divorcer", "je me suis installé ici il y a six mois",
                  "j'ai gagné un petit tournoi local l'an dernier", "j'ai fait le tour du monde à vingt ans",
                  "j'ai ouvert puis fermé un restaurant", "j'élève seul mes enfants", "je m'occupe de ma mère malade",
                  "j'ai grandi dans ce quartier et je n'en suis jamais parti", "j'ai changé de métier à quarante ans",
                  "j'ai été champion de natation au lycée", "j'ai failli devenir comédien", "je viens de devenir grand-parent",
                  "j'ai passé dix ans à l'étranger", "j'ai un chien qui s'appelle Biscotte"]
SPEECH = [
    ("familier", "parle de façon familière et détendue, avec des expressions de tous les jours"),
    ("soutenu", "s'exprime avec soin, un vocabulaire précis et un ton poli"),
    ("argot", "parle avec de l'argot de quartier et quelques mots de verlan"),
    ("chaleureux", "parle avec chaleur et beaucoup d'empathie, appelle souvent les gens « mon grand » ou « ma belle »"),
    ("sec", "répond court, sans fioritures, parfois cassant"),
    ("bavard", "fait de longues phrases, digresse et raconte des anecdotes"),
    ("ironique", "manie l'ironie et l'humour pince-sans-rire"),
    ("timide", "hésite, cherche ses mots, s'excuse souvent"),
]
CATCHPHRASES = {
    "familier": ["Bref.", "C'est comme ça.", "Tranquille.", "Franchement…"],
    "soutenu": ["Voyez-vous,", "Je dois dire que", "Fort bien.", "En effet."],
    "argot": ["Wesh,", "Ma parole !", "C'est chaud.", "Grave."],
    "chaleureux": ["Mon grand,", "Ah, la vie !", "Prends soin de toi.", "Tu sais,"],
    "sec": ["Bon.", "Voilà.", "Et alors ?", "C'est tout."],
    "bavard": ["Alors écoute bien :", "D'ailleurs,", "Ça me rappelle une histoire…", "Bon, je m'égare."],
    "ironique": ["Quelle surprise.", "Évidemment.", "Formidable…", "Sans blague."],
    "timide": ["Euh…", "Pardon,", "Enfin, je crois.", "Si ça ne vous dérange pas…"],
}
FOODS = ["les crêpes", "le couscous", "les sushis", "la raclette", "les pâtes à la carbonara", "le poulet yassa",
         "le pho", "les tacos", "la ratatouille", "les pastéis de nata", "la pizza", "le mafé", "les gaufres"]
FEARS = ["les chiens", "le noir", "la solitude", "perdre son travail", "les hôpitaux", "l'avion", "la foule",
         "vieillir", "les araignées", "décevoir sa famille"]
SECRETS = ["écrit des poèmes en cachette", "a une dette de jeu", "rêve de quitter son travail", "a un faible pour un(e) voisin(e)",
           "chante sous la douche à tue-tête", "n'a jamais appris à nager", "garde une lettre jamais envoyée",
           "a menti sur son CV", "joue au loto chaque semaine en secret"]
OPINIONS = ["trouve que le quartier change trop vite", "adore l'ambiance du quartier", "trouve que la police est trop présente",
            "trouve que la police n'est jamais là quand il faut", "regrette les anciens commerces", "pense que le parc est le cœur du quartier",
            "se plaint du bruit des voitures", "trouve les gens d'ici trop curieux"]

JOB_TITLES = {
    "shop": ["caissier", "gérant de supérette"], "cafe": ["serveur", "barista"],
    "bar": ["barman", "serveur"], "office": ["comptable", "développeur", "assistant de direction",
                                              "graphiste", "chargé de clientèle", "juriste"],
    "police": ["agent de police"], "depot": ["livreur", "magasinier"], "clinic": ["infirmier", "médecin"],
    "garage": ["mécanicien"],
}
WAGES = {"shop": 95, "cafe": 85, "bar": 90, "office": 160, "police": 140, "depot": 100,
         "clinic": 170, "garage": 115}
# Heures d'ouverture (h début, h fin ; fin > 24 = après minuit)
OPEN_HOURS = {"shop": (7, 22), "cafe": (6, 19), "bar": (17, 26), "office": (8, 18), "police": (0, 24),
              "depot": (6, 20), "clinic": (0, 24), "garage": (8, 18), "park": (0, 24)}

SKIN = [(0.98, 0.86, 0.74), (0.93, 0.76, 0.6), (0.8, 0.6, 0.45), (0.62, 0.43, 0.3), (0.45, 0.3, 0.22), (0.33, 0.22, 0.16)]
HAIR = [(0.1, 0.08, 0.06), (0.3, 0.18, 0.1), (0.55, 0.35, 0.18), (0.85, 0.7, 0.4), (0.6, 0.6, 0.6), (0.5, 0.15, 0.08)]
CLOTH = [(0.8, 0.2, 0.2), (0.2, 0.4, 0.8), (0.95, 0.95, 0.9), (0.15, 0.15, 0.18), (0.3, 0.6, 0.35),
         (0.9, 0.7, 0.2), (0.55, 0.3, 0.6), (0.9, 0.5, 0.6), (0.45, 0.35, 0.25), (0.3, 0.7, 0.75)]
PANTS = [(0.15, 0.2, 0.35), (0.2, 0.2, 0.22), (0.45, 0.4, 0.33), (0.6, 0.55, 0.45), (0.3, 0.3, 0.35)]


@dataclass
class NPC:
    id: str
    first: str
    last: str
    gender: str
    age: int
    traits: dict[str, float]
    interests: list[str]
    goal: str
    quirk: str
    home: str
    workplace: str | None
    job_kind: str | None
    job_title: str
    wage: int
    work_start: float
    work_end: float
    wake: float
    bed: float
    appearance: dict
    money: float = 100.0
    needs: dict[str, float] = field(default_factory=lambda: {"hunger": 30.0, "energy": 80.0, "social": 60.0, "fun": 60.0})
    memory: MemoryStore = field(default_factory=MemoryStore)
    # état dynamique
    pos: tuple[float, float] = (0.0, 0.0)
    inside: str | None = None
    activity: str = "idle"
    target: str | None = None
    until: float = 0.0
    path: list = field(default_factory=list)
    speed: float = 1.4
    heading: float = 0.0
    moving: bool = False
    tier: int = 2
    talking_to: str | None = None
    injured_until: float = 0.0
    fleeing_until: float = 0.0
    chase: str | None = None          # police : identifiant poursuivi
    worked_today: float = 0.0
    last_paid_day: int = -1
    mood_bias: float = 0.0            # événements récents (+/-)
    bubble: str = ""
    bubble_until: float = 0.0         # temps réel
    plan_dur: float = 0.0             # durée prévue de l'activité à l'arrivée
    last_update: float = 0.0          # temps réel de la dernière mise à jour
    hits: int = 0
    wander_until: float = 0.0
    profile: dict = field(default_factory=dict)
    emotion: str = "neutre"           # neutre, joyeux, triste, en colère, effrayé, surpris, méfiant, gêné, amusé
    emotion_intensity: float = 0.0
    emotion_until: float = 0.0        # minute de jeu
    ipos: tuple = (0.0, 0.0, 0.0, "stand")   # position dans l'intérieur : x, y, cap, posture
    follow: str | None = None         # suit un joueur (invitation)
    follow_until: float = 0.0
    busy_until: float = 0.0           # temps réel : occupé (dispute, conversation entre PNJ)
    partner: str | None = None        # interlocuteur d'une conversation entre PNJ
    pose: str = ""                    # posture de rue (assis sur un banc, au téléphone, en train de courir…)
    in_vehicle: str | None = None     # policier transporté par une voiture
    respond: str | None = None        # police : incident auquel il se rend
    bench: int | None = None          # banc occupé dans le parc

    @property
    def name(self) -> str:
        return f"{self.first} {self.last}"

    def mood(self) -> float:
        n = self.needs
        base = (n["energy"] - 50) / 150 + (n["social"] - 50) / 200 + (n["fun"] - 50) / 200 - max(0, n["hunger"] - 60) / 120
        base -= (self.traits["neuroticism"] - 0.5) * 0.4
        return max(-1.0, min(1.0, base + self.mood_bias))

    def mood_word(self) -> str:
        m = self.mood()
        if self.injured_until > 0:
            return "blessé et sous le choc"
        if m > 0.45:
            return "de très bonne humeur"
        if m > 0.15:
            return "de bonne humeur"
        if m > -0.15:
            return "d'humeur neutre"
        if m > -0.45:
            return "un peu à cran"
        return "de mauvaise humeur"

    def feel(self, emotion: str, intensity: float, now: float, minutes: float = 30.0) -> None:
        """Déclenche une émotion (gardée si une émotion plus forte est en cours)."""
        if now < self.emotion_until and intensity < self.emotion_intensity and emotion != self.emotion:
            return
        self.emotion = emotion
        self.emotion_intensity = max(0.0, min(1.0, intensity))
        self.emotion_until = now + minutes * (0.5 + intensity)
        delta = {"joyeux": 0.25, "amusé": 0.15, "triste": -0.25, "en colère": -0.3, "effrayé": -0.35,
                 "méfiant": -0.1, "gêné": -0.05, "surpris": 0.0}.get(emotion, 0.0)
        self.mood_bias += delta * self.emotion_intensity

    def current_emotion(self, now: float) -> str:
        if now >= self.emotion_until:
            self.emotion, self.emotion_intensity = "neutre", 0.0
        return self.emotion

    def to_state(self) -> dict:
        return {
            "id": self.id, "money": self.money, "needs": self.needs, "memory": self.memory.to_dict(),
            "pos": list(self.pos), "inside": self.inside, "activity": self.activity, "target": self.target,
            "until": self.until, "path": [list(p) for p in self.path], "injured_until": self.injured_until,
            "worked_today": self.worked_today, "last_paid_day": self.last_paid_day, "mood_bias": self.mood_bias,
            "emotion": [self.emotion, self.emotion_intensity, self.emotion_until], "ipos": list(self.ipos),
        }

    def load_state(self, d: dict) -> None:
        self.money = d["money"]
        self.needs = d["needs"]
        self.memory = MemoryStore.from_dict(d["memory"])
        self.pos = tuple(d["pos"])
        self.inside = d["inside"]
        self.activity = d["activity"]
        self.target = d["target"]
        self.until = d["until"]
        self.path = [tuple(p) for p in d["path"]]
        self.injured_until = d["injured_until"]
        self.worked_today = d["worked_today"]
        self.last_paid_day = d["last_paid_day"]
        self.mood_bias = d["mood_bias"]
        self.emotion, self.emotion_intensity, self.emotion_until = d.get("emotion", ["neutre", 0.0, 0.0])
        self.ipos = tuple(d.get("ipos", (0.0, 0.0, 0.0, "stand")))
        self.follow = None
        self.partner = None
        self.in_vehicle = None
        self.respond = None
        self.bench = None
        self.pose = ""


FEMININE = {"caissier": "caissière", "gérant de supérette": "gérante de supérette", "serveur": "serveuse",
            "barman": "barmaid", "développeur": "développeuse", "graphiste": "graphiste",
            "chargé de clientèle": "chargée de clientèle", "agent de police": "agente de police", "livreur": "livreuse",
            "magasinier": "magasinière", "infirmier": "infirmière", "médecin": "médecin", "mécanicien": "mécanicienne",
            "retraité": "retraitée", "étudiant": "étudiante", "artiste indépendant": "artiste indépendante"}


def feminine(title: str) -> str:
    return FEMININE.get(title, title)


def generate_population(city, count: int, rng: random.Random) -> list[NPC]:
    homes = [b for b in city.buildings.values() if b.kind in ("home", "apartment")]
    workplaces = [b for b in city.buildings.values() if b.kind in JOB_TITLES]
    slots_home = [h for h in homes for _ in range(h.capacity)]
    rng.shuffle(slots_home)
    while len(slots_home) < count:              # surpopulation : on tasse
        slots_home.append(rng.choice(homes))
    slots_work = [w for w in workplaces for _ in range(w.capacity)]
    rng.shuffle(slots_work)
    # Les policiers d'abord, pour garantir des équipes 24h/24.
    slots_work.sort(key=lambda w: 0 if w.kind == "police" else 1)
    npcs: list[NPC] = []
    family_names: dict[str, str] = {}
    police_shift = 0
    for i in range(count):
        gender = rng.choice("fm")
        first = rng.choice(FIRST_F if gender == "f" else FIRST_M)
        home = slots_home[i]
        if home.id in family_names and rng.random() < 0.6:
            last = family_names[home.id]
        else:
            last = rng.choice(LAST)
            family_names.setdefault(home.id, last)
        age = int(rng.triangular(18, 85, 34))
        traits = {k: round(rng.betavariate(2.2, 2.2), 2) for k in
                  ("openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism")}
        traits["bravery"] = round(rng.betavariate(2, 2), 2)
        retired = age >= 66
        work = None
        if not retired and slots_work and rng.random() < 0.82:
            work = slots_work.pop()
        if work:
            kind = work.kind
            title = rng.choice(JOB_TITLES[kind])
            o, c = OPEN_HOURS[kind]
            if kind in ("police", "clinic"):
                shifts = [(6, 14), (14, 22), (22, 30)]
                ws, we = shifts[police_shift % 3]
                police_shift += 1
            elif kind == "bar":
                ws, we = 17, 26
            else:
                ws = o + rng.choice([0, 0, 1])
                we = min(c, ws + rng.choice([7, 8, 9]))
            wage = WAGES[kind] + rng.randint(-10, 25)
        else:
            kind, title, ws, we, wage = None, ("retraité" if retired else rng.choice(["étudiant", "sans emploi", "artiste indépendant"])), 0, 0, 0
        # Rythme de sommeil compatible avec le travail.
        if work and we > 24:
            wake, bed = 13.0, (we - 24) + 0.5
        elif work and ws < 7:
            wake, bed = ws - 1.0, 21.5
        elif work and ws >= 14:
            wake, bed = 9.5, 0.5
        else:
            wake = rng.uniform(6.0, 8.5) if work else rng.uniform(7.0, 10.0)
            bed = rng.uniform(22.0, 24.5)
        app = {"skin": rng.choice(SKIN), "hair": rng.choice(HAIR), "shirt": rng.choice(CLOTH),
               "pants": rng.choice(PANTS), "height": round(rng.uniform(1.6, 1.9) if gender == "m" else rng.uniform(1.52, 1.78), 2),
               "build": round(rng.uniform(0.85, 1.2), 2), "long_hair": gender == "f" and rng.random() < 0.7,
               "uniform": kind == "police"}
        npc = NPC(
            id=f"npc:{i}", first=first, last=last, gender=gender, age=age, traits=traits,
            interests=rng.sample(INTERESTS, 2), goal=rng.choice(GOALS), quirk=rng.choice(QUIRKS),
            home=home.id, workplace=work.id if work else None, job_kind=kind,
            job_title=feminine(title) if gender == "f" else title,
            wage=wage, work_start=float(ws), work_end=float(we), wake=round(wake, 2), bed=round(bed % 24, 2),
            appearance=app, money=round(rng.uniform(20, 400), 0),
            speed=rng.uniform(1.2, 1.6) * (0.85 if age > 65 else 1.0),
        )
        npc.needs = {"hunger": rng.uniform(10, 60), "energy": rng.uniform(50, 95),
                     "social": rng.uniform(30, 90), "fun": rng.uniform(30, 90)}
        npc.pos = home.door
        npc.inside = home.id
        npc.profile = generate_profile(npc, rng)
        npcs.append(npc)
    return npcs


def generate_profile(npc: NPC, rng: random.Random) -> dict:
    """Personnalité unique : histoire, façon de parler, goûts, peurs, secrets, voix."""
    t = npc.traits
    styles = [s for s in SPEECH]
    weights = []
    for key, _ in styles:
        w = 1.0
        if key == "soutenu":
            w += (npc.age > 50) * 1.5 + t["conscientiousness"]
        if key == "argot":
            w += (npc.age < 30) * 2.0 - (npc.age > 45) * 0.9
        if key == "chaleureux":
            w += t["agreeableness"] * 2
        if key == "sec":
            w += (1 - t["agreeableness"]) * 2
        if key == "bavard":
            w += t["extraversion"] * 2
        if key == "timide":
            w += (1 - t["extraversion"]) * 1.5 + t["neuroticism"]
        if key == "ironique":
            w += t["openness"]
        weights.append(max(0.05, w))
    style, style_desc = rng.choices(styles, weights)[0]
    origin = rng.choice(ORIGINS)
    k = rng.randrange(len(LIFE_EVENTS))
    event = LIFE_EVENTS[k]
    family = rng.choice(["vit seul(e)", "vit en couple", "vit avec ses enfants", "vit en colocation", "vit avec ses parents"]
                        if npc.age < 30 else ["vit seul(e)", "vit en couple", "vit avec ses enfants", "est veuf/veuve"])
    return {
        "origin": origin,
        "backstory": f"Originaire de {origin}, {npc.first} {event}. {npc.first} {family}.",
        "event_1p": LIFE_EVENTS_1P[k],
        "speech_style": style,
        "speech_desc": style_desc,
        "catchphrase": rng.choice(CATCHPHRASES[style]),
        "likes": rng.choice(FOODS),
        "dislikes": rng.choice([f for f in FOODS]),
        "fear": rng.choice(FEARS),
        "secret": rng.choice(SECRETS),
        "opinion": rng.choice(OPINIONS),
        # voix : identifiant de locuteur (modèles multi-voix) et débit propres à chaque habitant
        "voice_seed": rng.randrange(1_000_000),
        "voice_rate": round(rng.uniform(0.88, 1.12) * (1.06 if t["extraversion"] > 0.65 else 1.0) * (0.94 if npc.age > 65 else 1.0), 3),
        "voice_pitch": round(rng.uniform(0.94, 1.06), 3),
    }

