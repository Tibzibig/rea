"""Vie de quartier V2 : intérieurs, interactions, métiers, logement, police, disputes.

Ce module est un « mixin » de WorldSim : il ajoute des systèmes sans changer
les API existantes. Toutes les actions du joueur restent des commandes
`world.command(pid, "nom", ...)`, prêtes pour le multijoueur.
"""
from __future__ import annotations

import math

from . import chatter
from .brain import is_open
from .interiors import WANTED, build_interior
from .jobs import JOBS, in_shift, job_for_building
from .memory import Memory

RENT = 90
COFFEE = 5
GIFT = 10
ORDER_TIMEOUT = 25.0      # minutes de jeu avant qu'un client parte
MAX_WARNINGS = 3


class LifeMixin:
    # ================================================================== initialisation
    def _init_life(self) -> None:
        self.interiors = {}
        for b in self.city.buildings.values():
            it = build_interior(b, self.cfg.seed)
            if it is not None:
                self.interiors[b.id] = it
        park = self.city.by_kind["park"][0]
        self.park = park
        self.benches = self.city.park_benches(park)
        self.bench_taken: dict[int, str] = {}
        self.incidents: dict[str, dict] = {}
        self.convos: dict[str, dict] = {}
        self.police_cars: dict[str, str] = {}    # id voiture -> id joueur poursuivi
        self._incident_seq = 0
        self._order_timer = 0.0
        self._compliments: dict[tuple[str, str], list[float]] = {}

    # ================================================================== espaces
    def _seat(self, npc) -> None:
        """Choisit la place d'un habitant dans le bâtiment où il se trouve."""
        it = self.interiors.get(npc.inside or "")
        if it is None:
            return
        spot = it.claim(npc.id, WANTED.get(npc.activity, []), self.rng)
        if spot is not None:
            npc.ipos = (spot.x, spot.y, spot.heading, spot.pose)
            return
        for _ in range(20):        # debout, à un endroit libre
            x, y = self.rng.uniform(1, it.w - 1), self.rng.uniform(1.5, it.d - 1)
            if not it.blocked(x, y, 0.4):
                npc.ipos = (x, y, self.rng.uniform(-math.pi, math.pi), "stand")
                return
        npc.ipos = (*it.entry, math.pi / 2, "stand")

    def _restore_seat(self, npc) -> None:
        """Après un chargement : reprend exactement la place sauvegardée si elle existe."""
        it = self.interiors.get(npc.inside or "")
        if it is None:
            return
        x, y = npc.ipos[0], npc.ipos[1]
        for sp in it.spots:
            if sp.taken_by is None and abs(sp.x - x) < 1e-6 and abs(sp.y - y) < 1e-6:
                sp.taken_by = npc.id
                return

    def _unseat(self, npc) -> None:
        it = self.interiors.get(npc.inside or "")
        if it is not None:
            it.release(npc.id)

    def same_space(self, player, npc) -> bool:
        return (player.inside or None) == (npc.inside or None)

    def space_dist(self, player, npc) -> float:
        """Distance joueur–PNJ dans le même espace (rue ou intérieur), sinon infini."""
        if not self.same_space(player, npc):
            return math.inf
        if player.inside:
            return math.dist(player.ipos, npc.ipos[:2])
        return math.dist(player.pos, npc.pos)

    def nearest_npc_for(self, player, radius: float):
        best = None
        pool = self.occupants(player.inside) if player.inside else self.active
        for npc in pool:
            d = self.space_dist(player, npc)
            if d < radius and (best is None or d < best[0]):
                best = (d, npc)
        return best[1] if best else None

    def can_enter(self, player, b) -> tuple[bool, str]:
        if b.kind == "park" or b.id not in self.interiors:
            return False, ""
        if player.vehicle:
            return False, "Sortez d'abord du véhicule."
        if b.kind in ("home", "apartment"):
            if player.home == b.id:
                return True, ""
            return False, "C'est un logement privé." + (" Vous pouvez louer un studio ici (touche E)." if b.kind == "apartment" and not player.home else "")
        if not is_open(b.kind, self.clock.hour) and player.job_building != b.id:
            return False, f"{b.name} est fermé à cette heure-ci."
        return True, ""

    def _cmd_enter_building(self, player, building_id: str) -> tuple[bool, str]:
        b = self.city.buildings[building_id]
        if math.dist(player.pos, b.door) > 6:
            return False, "Trop loin de la porte."
        ok, msg = self.can_enter(player, b)
        if not ok:
            return False, msg
        player.inside = b.id
        player.pos = b.door
        it = self.interiors[b.id]
        player.ipos = it.entry
        player.iheading = math.pi / 2
        for npc in self.npcs:            # un invité entre avec vous
            if npc.follow == player.id:
                self._follower_enter(npc, player)
        return True, f"Vous entrez : {b.name}."

    def _cmd_exit_building(self, player) -> str:
        if not player.inside:
            return ""
        b = self.city.buildings[player.inside]
        if player.on_shift and player.job_building == b.id:
            self._end_shift(player, forced=True)
        player.inside = None
        out = self._outside_of(b)
        player.pos = out
        for npc in self.npcs:
            if npc.follow == player.id and npc.inside == b.id:
                self._unseat(npc)
                npc.inside = None
                npc.pos = (out[0] + 0.8, out[1])
        return f"Vous sortez de {b.name}."

    def _outside_of(self, b) -> tuple[float, float]:
        """Point du trottoir juste devant la porte."""
        cx, cy = b.center
        dx, dy = b.door[0] - cx, b.door[1] - cy
        d = math.hypot(dx, dy) or 1.0
        return (b.door[0] + dx / d * 1.2, b.door[1] + dy / d * 1.2)

    def _cmd_move_inside(self, player, ipos, heading: float, speed: float) -> None:
        player.ipos = (float(ipos[0]), float(ipos[1]))
        player.iheading = heading
        player.speed = speed

    # ================================================================== interactions
    INTERACTIONS = {
        "greet": "Saluer", "compliment": "Faire un compliment", "gift": f"Offrir {GIFT} €",
        "invite": "Inviter à prendre un café", "help": "Demander un conseil", "insult": "Insulter",
        "shove": "Bousculer",
    }

    def _cmd_interact(self, player, npc_id: str, action: str) -> dict:
        npc = self.by_id[npc_id]
        if self.space_dist(player, npc) > 4.5:
            return {"ok": False, "text": "Approchez-vous d'abord."}
        if npc.activity == "sleep" and npc.inside:
            return {"ok": False, "text": f"{npc.first} dort."}
        if npc.fleeing_until > self.real_time:
            return {"ok": False, "text": f"{npc.first} s'enfuit."}
        rng = self.rng
        now = self.clock.minutes
        rel = self.relations.get(npc.id, player.id)
        aff = rel.affinity if rel else 0.0
        fam = rel.familiarity if rel else 0.0
        name = self.known_name(npc, player) or ""
        style = npc.profile.get("speech_style", "")
        catch = npc.profile.get("catchphrase", "")
        t = npc.traits
        mood = npc.mood()

        def react(key, **kw):
            return chatter.react(rng, key, style, catch, p=kw.get("p", name))

        def remember(text, importance, valence, kind="interaction"):
            npc.memory.add(Memory(now, kind, player.id, text, importance=importance, valence=valence))

        npc.heading = math.atan2(player.pos[1] - npc.pos[1], player.pos[0] - npc.pos[0])
        effect = "neutral"
        if action == "greet":
            if aff < -25:
                text, d_aff = react("greet_cold"), 0
            elif fam > 10 and aff > 10:
                text, d_aff = react("greet_friend"), 1.5
                npc.feel("joyeux", 0.3, now, 10)
                effect = "good"
            else:
                text, d_aff = react("greet_stranger"), 0.5
            self.relations.adjust(npc.id, player.id, affinity=d_aff, familiarity=2)
        elif action == "compliment":
            recent = [t0 for t0 in self._compliments.get((npc.id, player.id), []) if now - t0 < 90]
            self._compliments[(npc.id, player.id)] = recent + [now]
            if len(recent) >= 2:
                text = react("compliment_toomuch")
                self.relations.adjust(npc.id, player.id, affinity=-2, trust=-2)
                npc.feel("méfiant", 0.4, now, 20)
                effect = "bad"
            else:
                score = aff + t["agreeableness"] * 30 + mood * 20 + rng.uniform(-10, 10)
                if score > 15:
                    text = react("compliment_ok")
                    self.relations.adjust(npc.id, player.id, affinity=4, familiarity=2)
                    npc.feel("joyeux", 0.45, now, 25)
                    effect = "good"
                elif t["extraversion"] < 0.45:
                    text = react("compliment_shy")
                    self.relations.adjust(npc.id, player.id, affinity=2, familiarity=2)
                    npc.feel("gêné", 0.4, now, 15)
                    effect = "good"
                else:
                    text = react("compliment_cold")
                    self.relations.adjust(npc.id, player.id, affinity=-1, familiarity=1)
                    npc.feel("méfiant", 0.3, now, 15)
                remember("Cette personne m'a fait un compliment.", 3, 0.3, kind="compliment")
        elif action == "gift":
            if player.money < GIFT:
                return {"ok": False, "text": "Vous n'avez pas assez d'argent."}
            player.money -= GIFT
            npc.money += GIFT
            if fam < 5 and t["neuroticism"] > 0.6:
                text = react("gift_suspicious")
                self.relations.adjust(npc.id, player.id, affinity=2, familiarity=3)
                npc.feel("surpris", 0.5, now, 15)
            else:
                text = react("gift_happy")
                self.relations.adjust(npc.id, player.id, affinity=8, trust=4, familiarity=3)
                npc.feel("joyeux", 0.6, now, 40)
                effect = "good"
            remember(f"Cette personne m'a offert {GIFT} €.", 5, 0.6, kind="helped")
        elif action == "invite":
            cafe = self.city.nearest("cafe", player.pos)
            if not cafe or not is_open("cafe", self.clock.hour):
                return {"ok": False, "text": "Aucun café n'est ouvert à cette heure-ci."}
            busy = npc.activity in ("work", "patrol", "chase", "respond") or npc.talking_to not in (None, player.id)
            score = aff + t["extraversion"] * 30 + (60 - npc.needs["social"]) * 0.3 + mood * 15 + rng.uniform(-10, 10)
            if not busy and score > 12:
                text = react("invite_yes")
                npc.follow, npc.follow_until = player.id, now + 120
                npc.activity, npc.target, npc.path = "follow", cafe.id, []
                npc.talking_to = None
                npc.feel("joyeux", 0.4, now, 30)
                player.waypoint, player.waypoint_label = cafe.door, f"Café avec {npc.first} : {cafe.name}"
                self.relations.adjust(npc.id, player.id, affinity=2, familiarity=3)
                effect = "good"
            else:
                text = react("invite_no")
                self.relations.adjust(npc.id, player.id, familiarity=1)
        elif action == "help":
            tip = self._advice(npc, player)
            text = chatter.react(rng, "help_tip", style, "", p=tip)
            self.relations.adjust(npc.id, player.id, affinity=1, familiarity=2)
            effect = "info"
        elif action == "insult":
            self.relations.adjust(npc.id, player.id, affinity=-15, trust=-10, familiarity=3)
            remember("Cette personne m'a insulté sans raison.", 6, -0.7, kind="insult")
            if t["bravery"] > 0.55 or t["neuroticism"] < 0.35:
                text = react("insult_angry")
                npc.feel("en colère", 0.7, now, 40)
            else:
                text = react("insult_sad")
                npc.feel("triste", 0.6, now, 40)
            for w in self.occupants(npc.inside) if npc.inside else self.active:   # les témoins jugent
                if w is not npc and self.space_dist(player, w) < 10:
                    self.relations.adjust(w.id, player.id, affinity=-3, familiarity=1)
            effect = "bad"
        elif action == "shove":
            text = react("shoved")
            npc.feel("en colère", 0.6, now, 30)
            where = npc.pos
            self.report_crime(player, f"a bousculé {npc.name}", npc, 1, where)
            effect = "bad"
        else:
            return {"ok": False, "text": "?"}
        self.say(npc, text, 4.5)
        return {"ok": True, "text": text, "effect": effect, "emotion": npc.current_emotion(now)}

    def _advice(self, npc, player) -> str:
        """Un conseil utile tiré de ce que l'habitant sait du quartier."""
        rng = self.rng
        opts = []
        if not player.job:
            for j in JOBS.values():
                b = self.city.nearest(j.building_kind, npc.pos)
                if b:
                    opts.append(f"{b.name} cherche un {j.title}, ça paie {j.wage_per_hour:.0f} € de l'heure.")
        if not player.home:
            apt = self.city.nearest("apartment", npc.pos)
            if apt:
                opts.append(f"Il y a des studios à louer {place_at_name(apt.name)}, {RENT} € la semaine.")
        if player.wanted:
            opts.append("Si la police te cherche, change de tenue chez toi ou va payer ton amende au commissariat.")
        if player.hunger > 60:
            cafe = self.city.nearest("cafe", npc.pos)
            if cafe:
                opts.append(f"Tu as l'air affamé : {cafe.name}, c'est tout près.")
        opts.append(f"Moi, j'adore {npc.profile.get('likes', 'la cuisine')}, et il y a de bons endroits dans le coin.")
        return rng.choice(opts)

    # ================================================================== invité (suit le joueur)
    def _follower_enter(self, npc, player) -> None:
        self._unseat(npc)
        npc.inside = player.inside
        npc.pos = self.city.buildings[player.inside].door
        npc.path = []
        it = self.interiors[player.inside]
        spot = it.claim(npc.id, ["seat", "stool", "sofa", "kitchen"], self.rng)
        if spot:
            npc.ipos = (spot.x, spot.y, spot.heading, spot.pose)
        else:
            npc.ipos = (player.ipos[0] + 0.8, player.ipos[1], 0.0, "stand")

    def _follow(self, npc, dt: float) -> None:
        p = self.players.get(npc.follow or "")
        if p is None or self.clock.minutes > npc.follow_until or (not p.inside and math.dist(p.pos, npc.pos) > 80):
            self._end_follow(npc, sad=p is not None)
            return
        if p.inside:
            if npc.inside != p.inside:
                self._follower_enter(npc, p)
            return
        if npc.inside:
            self._unseat(npc)
            npc.inside = None
            npc.pos = p.pos
        d = math.dist(npc.pos, p.pos)
        if d > 2.0:
            self._step_toward(npc, p.pos, max(npc.speed * 1.5, min(4.2, d * 0.6)), dt)
        else:
            npc.moving = False
            npc.heading = math.atan2(p.pos[1] - npc.pos[1], p.pos[0] - npc.pos[0])

    def _end_follow(self, npc, sad: bool = False) -> None:
        npc.follow = None
        npc.activity = "idle"
        npc.until = self.clock.minutes
        if sad:
            self.say(npc, "Bon, je rentre, à plus tard !")

    def _step_toward(self, npc, target, speed: float, dt: float) -> None:
        dx, dy = target[0] - npc.pos[0], target[1] - npc.pos[1]
        d = math.hypot(dx, dy)
        if d < 1e-6:
            return
        step = min(d, speed * dt)
        nx, ny = npc.pos[0] + dx / d * step, npc.pos[1] + dy / d * step
        if self._blocked((nx, ny)):      # glisse le long d'un axe
            if not self._blocked((nx, npc.pos[1])):
                ny = npc.pos[1]
            elif not self._blocked((npc.pos[0], ny)):
                nx = npc.pos[0]
            else:
                nx, ny = npc.pos
        npc.pos = (nx, ny)
        npc.heading = math.atan2(dy, dx)
        npc.moving = True

    # ================================================================== menus de bâtiment (V2)
    def _life_menu(self, player, b) -> list[tuple[str, str]]:
        opts: list[tuple[str, str]] = []
        job = job_for_building(b.kind)
        if job:
            if player.job is None:
                opts.append(("apply_job", f"Postuler comme {job.title} ({job.wage_per_hour:.0f} €/h, {job.start:.0f}h-{job.end % 24:.0f}h)"))
            elif player.job_building == b.id:
                if not player.on_shift:
                    opts.append(("start_shift", f"Prendre mon service de {job.title}"))
                else:
                    for it in job.items:
                        opts.append((f"serve:{it}", f"Servir : {it}"))
                    opts.append(("end_shift", "Finir mon service"))
                opts.append(("quit_job", "Démissionner"))
        if b.kind in ("home", "apartment"):
            if player.home == b.id:
                opts += [("sleep", "Dormir 8 heures"), ("eat_home", f"Manger chez soi (provisions : {player.groceries})"),
                         ("outfit", "Changer de tenue")]
            elif b.kind == "apartment" and not player.home:
                opts.append(("rent", f"Louer un studio ici ({RENT} € / semaine)"))
        followers = [n for n in self.npcs if n.follow == player.id]
        if b.kind == "cafe" and followers and player.inside == b.id:
            opts.append(("coffee_with", f"Offrir un café à {followers[0].first} ({COFFEE * 2} €)"))
        return opts

    def _life_action(self, player, b, action: str) -> str | None:
        """Actions V2 ; renvoie None si l'action n'est pas gérée ici."""
        now = self.clock.minutes
        if action == "apply_job":
            job = job_for_building(b.kind)
            rep, n = self.relations.reputation(player.id)
            if player.job:
                return "Vous avez déjà un emploi."
            if player.wanted:
                return "« Revenez quand la police ne vous cherchera plus. »"
            if n and rep < job.min_reputation:
                return "« On a entendu parler de vous dans le quartier… Désolé, c'est non. »"
            player.job, player.job_building, player.warnings = job.key, b.id, 0
            for staff in self.staff_present(b):
                staff.memory.add(Memory(now, "event", player.id, f"Cette personne a été embauchée comme {job.title} à {b.name}.", importance=4, valence=0.3))
                self.relations.adjust(staff.id, player.id, familiarity=6, affinity=2)
            return f"Embauché comme {job.title} à {b.name} ! Service de {job.start:.0f}h à {job.end % 24:.0f}h, {job.wage_per_hour:.0f} €/h."
        if action == "quit_job":
            if player.on_shift:
                self._end_shift(player, forced=True)
            player.job = player.job_building = None
            return "Vous avez démissionné."
        if action == "start_shift":
            return self._start_shift(player, b)
        if action.startswith("serve:"):
            return self._serve(player, action[6:])
        if action == "end_shift":
            return self._end_shift(player)
        if action == "rent":
            if player.money < RENT:
                return "Vous n'avez pas assez d'argent pour le premier loyer."
            player.money -= RENT
            self.cash[b.id] = self.cash.get(b.id, 0) + RENT
            player.home, player.rent_until_day = b.id, self.clock.day + 7
            return f"Vous louez un studio à {b.name}. Entrez pour dormir, manger et vous changer."
        if action == "sleep":
            if player.home != b.id or player.inside != b.id:
                return "Il faut être chez vous pour dormir."
            if player.wanted:
                return "Impossible de dormir : la police vous recherche."
            self.skip(480)
            player.energy = 100.0
            player.hunger = min(100.0, player.hunger + 15)
            return f"Vous avez dormi 8 heures. Il est {self.clock.label()}."
        if action == "eat_home":
            if player.groceries <= 0:
                return "Le frigo est vide. Faites des courses à la supérette."
            player.groceries -= 1
            player.hunger = max(0.0, player.hunger - 40)
            return "Vous vous faites à manger."
        if action == "outfit":
            player.outfit = (player.outfit + 1) % 4
            seen = any(n.chase == player.id and math.dist(n.pos, player.pos) < 45 for n in self.npcs)
            if player.wanted and not seen:
                player.wanted -= 1
                if player.wanted == 0:
                    self.clear_wanted(player)
                return "Nouvelle tenue : la police vous reconnaît moins facilement."
            return "Vous changez de tenue."
        if action == "coffee_with":
            followers = [n for n in self.npcs if n.follow == player.id and n.inside == b.id]
            if not followers:
                return "Votre invité n'est pas là."
            if player.money < COFFEE * 2:
                return "Vous n'avez pas assez d'argent."
            npc = followers[0]
            player.money -= COFFEE * 2
            self.cash[b.id] = self.cash.get(b.id, 0) + COFFEE * 2
            player.hunger = max(0.0, player.hunger - 15)
            npc.needs["social"] = min(100.0, npc.needs["social"] + 30)
            npc.memory.add(Memory(now, "helped", player.id, f"J'ai pris un café avec cette personne à {b.name}. C'était agréable.",
                                  importance=6, valence=0.7))
            self.relations.adjust(npc.id, player.id, affinity=10, trust=6, familiarity=8)
            npc.feel("joyeux", 0.7, now, 60)
            self.say(npc, chatter.react(self.rng, "coffee_together", npc.profile.get("speech_style", "")), 5)
            npc.follow = None
            npc.activity, npc.target, npc.until = "socialize", b.id, now + 30
            return f"Vous prenez un café avec {npc.first}."
        return None

    # ================================================================== métiers
    def _start_shift(self, player, b) -> str:
        job = JOBS[player.job] if player.job else None
        if not job or player.job_building != b.id:
            return "Vous ne travaillez pas ici."
        if player.inside != b.id:
            return "Entrez d'abord dans le bâtiment."
        h = self.clock.hour
        if not in_shift(job, h) and not in_shift(job, (h + 0.25) % 24):
            return f"Votre service est de {job.start:.0f}h à {job.end % 24:.0f}h."
        late = in_shift(job, h) and (h - job.start) % 24 > 0.5
        player.on_shift = True
        player.shift_started = self.clock.minutes
        player.shift_served = player.shift_missed = player.shift_mistakes = 0
        player.orders = []
        self._order_timer = 0.0
        msg = f"Service commencé ({job.title}). Les commandes s'affichent en haut de l'écran."
        if late:
            msg += self._warn(player, "retard")
        return msg

    def _warn(self, player, why: str) -> str:
        player.warnings += 1
        reasons = {"retard": "vous êtes en retard", "early": "vous êtes parti avant la fin du service",
                   "missed": "trop de clients sont partis sans être servis", "mistakes": "trop d'erreurs de commande"}
        if player.warnings >= MAX_WARNINGS:
            b = self.city.buildings.get(player.job_building or "")
            player.job = player.job_building = None
            player.on_shift = False
            player.orders = []
            self.emit("job", f"Vous êtes licencié{' de ' + b.name if b else ''} ({reasons[why]}).")
            return f" Licencié : {reasons[why]}."
        self.emit("job", f"Avertissement {player.warnings}/{MAX_WARNINGS} : {reasons[why]}.")
        return f" Avertissement {player.warnings}/{MAX_WARNINGS} : {reasons[why]}."

    def _serve(self, player, item: str) -> str:
        if not player.on_shift:
            return "Vous n'êtes pas en service."
        if not player.orders:
            return "Aucune commande en attente."
        match = next((o for o in player.orders if o["item"] == item), None)
        rng = self.rng
        now = self.clock.minutes
        if match is None:
            o = player.orders[0]
            player.shift_mistakes += 1
            npc = self.by_id.get(o["who"] or "")
            if npc:
                self.say(npc, chatter.react(rng, "served_wrong", npc.profile.get("speech_style", "")))
                self.relations.adjust(npc.id, player.id, affinity=-2, familiarity=1)
                npc.feel("méfiant", 0.3, now, 10)
            msg = f"Erreur : {o['name']} voulait {o['item']}."
            if player.shift_mistakes % 3 == 0:
                msg += self._warn(player, "mistakes")
            return msg
        player.orders.remove(match)
        player.shift_served += 1
        npc = self.by_id.get(match["who"] or "")
        tip = 0
        if npc:
            rel = self.relations.get(npc.id, player.id)
            tip = max(0, round(rng.uniform(0, 2.5) + (rel.affinity / 25 if rel else 0) + (1 if now - match["t"] < 6 else 0)))
            self.say(npc, chatter.react(rng, "served_ok", npc.profile.get("speech_style", "")))
            self.relations.adjust(npc.id, player.id, affinity=2, familiarity=3)
            npc.memory.add(Memory(now, "event", player.id, f"Cette personne m'a servi {match['item']}.", importance=2, valence=0.2))
            npc.feel("joyeux", 0.25, now, 10)
            npc.money -= tip
        player.money += tip
        player.earned_today += tip
        return f"Commande servie à {match['name']}." + (f" Pourboire : {tip} €." if tip else "")

    def _end_shift(self, player, forced: bool = False) -> str:
        if not player.on_shift:
            return "Vous n'êtes pas en service."
        job = JOBS[player.job]
        hours = max(0.0, (self.clock.minutes - player.shift_started) / 60)
        pay = round(hours * job.wage_per_hour)
        player.money += pay
        player.earned_today += pay
        player.on_shift = False
        player.orders = []
        msg = f"Fin de service : {hours:.1f} h payées {pay} €, {player.shift_served} commande(s) servie(s)."
        h = self.clock.hour
        if in_shift(job, h) and (job.end - h) % 24 > 0.5 and hours > 0.05:
            msg += self._warn(player, "early")
        self.emit("job", msg)
        return msg

    def _job_tick(self, player, gdt: float) -> None:
        if not player.on_shift:
            return
        job = JOBS[player.job]
        b = self.city.buildings[player.job_building]
        now = self.clock.minutes
        h = self.clock.hour
        if not in_shift(job, h) and not in_shift(job, (h + 0.25) % 24):
            self._end_shift(player)
            return
        # Clients qui attendent trop longtemps.
        for o in list(player.orders):
            if now - o["t"] > ORDER_TIMEOUT:
                player.orders.remove(o)
                player.shift_missed += 1
                npc = self.by_id.get(o["who"] or "")
                if npc:
                    self.say(npc, chatter.react(self.rng, "order_left", npc.profile.get("speech_style", "")))
                    self.relations.adjust(npc.id, player.id, affinity=-4, familiarity=1)
                    npc.feel("en colère", 0.35, now, 15)
                    npc.memory.add(Memory(now, "event", player.id, f"J'ai attendu ma commande à {b.name} et personne ne m'a servi.",
                                          importance=3, valence=-0.4))
                    if npc.inside == b.id and npc.activity in ("eat", "socialize", "shop"):
                        npc.until = now
                self.emit("job", f"{o['name']} est parti sans être servi.")
                if player.shift_missed % 3 == 0:
                    self._warn(player, "missed")
                    if not player.on_shift:
                        return
        # Nouvelles commandes.
        self._order_timer += gdt
        if self._order_timer >= self.rng.uniform(3.5, 8.0) and len(player.orders) < 3:
            self._order_timer = 0.0
            ordering = {o["who"] for o in player.orders}
            customers = [n for n in self.occupants(b.id) if n.workplace != b.id and n.id not in ordering and n.activity != "sleep"]
            npc = self.rng.choice(customers) if customers else None
            item = self.rng.choice(job.items)
            name = npc.first if npc else self.rng.choice(["Un client", "Une cliente", "Un habitué"])
            player.orders.append({"who": npc.id if npc else None, "name": name, "item": item, "t": now})
            if npc:
                self.say(npc, chatter.pick(self.rng, chatter.ORDER, item=item))
            self.emit("job", f"Commande : {name} veut {item}.")

    # ================================================================== temps
    def skip(self, minutes: float) -> None:
        """Fait passer le temps (sommeil) : toute la ville continue de vivre, par pas de 5 min."""
        step = 5.0
        real_step = step * 60 / self.clock.time_scale
        for i in range(int(minutes // step)):
            self.real_time += real_step
            self.clock.minutes += step
            for npc in self.npcs:
                self._update_npc(npc, max_dt=real_step)
            for p in self.players.values():
                p.hunger = min(100.0, p.hunger + step * 0.03)
            if i % 6 == 5:
                self._social_tick()
        self._recompute_tiers()
        for c in self.convos.values():
            c["next"] = self.real_time

    def _player_life(self, player, dt: float) -> None:
        gdt = dt * self.clock.time_scale / 60
        player.energy = max(0.0, player.energy - gdt * 0.035)
        self._job_tick(player, gdt)
        if player.home and self.clock.day > player.rent_until_day:
            if player.money >= RENT:
                player.money -= RENT
                player.rent_until_day += 7
                self.emit("notify", f"Loyer payé : {RENT} €.")
            else:
                self.emit("notify", "Loyer impayé : vous perdez votre studio.")
                if player.inside == player.home:
                    self._cmd_exit_building(player)
                player.home = None

    # ================================================================== police en voiture
    def _police_cars_tick(self, dt: float) -> None:
        tr = self.traffic
        for p in self.players.values():
            if p.wanted >= 2 and p.id not in self.police_cars.values():
                cops = [n for n in self.npcs if n.chase == p.id and not n.in_vehicle]
                if cops:
                    cop = max(cops, key=lambda c: math.dist(c.pos, p.pos))
                    if math.dist(cop.pos, p.pos) > 50 or p.vehicle:
                        cid = f"police:{p.id}:{int(self.real_time * 10)}"
                        station = self.city.by_kind["police"][0]
                        car = tr.spawn_police(tr.nearest_node(station.door), cid, toward=tr.nearest_node(p.pos))
                        car.extra["chasing"] = p.id
                        self.police_cars[cid] = p.id
                        cop.in_vehicle = cid
                        cop.pos = car.pos
                        cop.inside = None
        for cid, pid in list(self.police_cars.items()):
            car = tr.cars.get(cid)
            p = self.players.get(pid)
            crew = [n for n in self.npcs if n.in_vehicle == cid]
            if car is None:
                for c in crew:
                    c.in_vehicle = None
                del self.police_cars[cid]
                continue
            if p is None or p.wanted == 0:
                for c in crew:
                    c.in_vehicle = None
                    c.pos = car.pos
                if p is None or math.dist(car.pos, p.pos) > 50 or car.driver is None:
                    tr.release(car)
                    del tr.cars[cid]
                    del self.police_cars[cid]
                else:
                    car.siren = False
                    car.driver = "ai"
                continue
            if car.driver == "police":
                goal = tr.nearest_node(p.pos)
                if not car.route and car.b != goal:
                    car.route = tr.route_to(car.b, goal, came_from=car.a)
                d = math.dist(car.pos, p.pos)
                for c in crew:
                    c.pos = car.pos
                if d < 14 and (not p.vehicle or p.speed < 2.0):
                    car.driver = None          # on se gare, l'équipage descend
                    car.speed = 0.0
                    tr.release(car)
                    for c in crew:
                        c.in_vehicle = None
                        c.pos = (car.pos[0] + 1.5, car.pos[1])
                        self.say(c, "Police ! Plus un geste !")
            elif not crew and p.vehicle and math.dist(car.pos, p.pos) > 60:
                # le suspect s'enfuit en voiture : un policier reprend le volant
                cops = [n for n in self.npcs if n.chase == p.id and math.dist(n.pos, car.pos) < 12]
                if cops:
                    cops[0].in_vehicle = cid
                    car.driver = "police"

    # ================================================================== disputes
    def start_dispute(self, a, b) -> str:
        now = self.clock.minutes
        self._incident_seq += 1
        iid = f"inc:{self._incident_seq}"
        for x, y in ((a, b), (b, a)):
            x.partner = y.id
            x.busy_until = self.real_time + 30
            x.moving = False
            x.pose = "argue"
            x.feel("en colère", 0.75, now, 40)
            x.memory.add(Memory(now, "dispute", y.id, f"Je me suis disputé avec {y.first}.", importance=5, valence=-0.6))
            self.relations.adjust(x.id, y.id, affinity=-8, trust=-5, familiarity=2)
        self.say(a, self.rng.choice(chatter.ARGUE), 4)
        pos = self.npc_xy(a)
        inc = {"id": iid, "a": a.id, "b": b.id, "pos": pos, "inside": a.inside, "until": self.real_time + 30,
               "cop": None, "line": self.real_time + 3.5}
        self.incidents[iid] = inc
        cops = [n for n in self.npcs if n.job_kind == "police" and n.activity == "patrol" and not n.chase
                and not n.respond and not n.in_vehicle and math.dist(self.npc_xy(n), pos) < 160]
        if cops:
            cop = min(cops, key=lambda c: math.dist(self.npc_xy(c), pos))
            cop.respond = iid
            inc["cop"] = cop.id
            if cop.inside:
                self._unseat(cop)
                cop.pos = self.city.buildings[cop.inside].door
                cop.inside = None
            dest = self.city.buildings.get(a.inside or "")
            cop.path = self.city.path_from_point(cop.pos, dest) if dest else self._path_to_point(cop.pos, pos)
            cop.activity = "respond"
        for p in self.players.values():
            if math.dist(p.pos, pos) < 60:
                self.emit("notify", f"Une dispute éclate entre {a.first} et {b.first}." + (" La police arrive." if cops else ""))
        return iid

    def _path_to_point(self, frm, to) -> list:
        blk = self.city.nearest_block(to)
        s = self.city.project_to_perimeter(*blk, to)
        b0 = self.city.nearest_block(frm)
        s0 = self.city.project_to_perimeter(*b0, frm)
        return [self.city.perimeter_point(*b0, s0)] + self.city.walk_path(b0, s0, blk, s) + [to]

    def _incidents_tick(self) -> None:
        for iid, inc in list(self.incidents.items()):
            a, b = self.by_id[inc["a"]], self.by_id[inc["b"]]
            if self.real_time >= inc["line"] and self.real_time < inc["until"]:
                speaker = a if self.rng.random() < 0.5 else b
                self.say(speaker, self.rng.choice(chatter.ARGUE), 3.2)
                inc["line"] = self.real_time + 3.5
            if self.real_time >= inc["until"]:
                self._close_incident(inc, by_cop=None)

    def _close_incident(self, inc, by_cop) -> None:
        now = self.clock.minutes
        for nid in (inc["a"], inc["b"]):
            n = self.by_id[nid]
            n.partner = None
            n.busy_until = 0.0
            n.pose = ""
            n.until = min(n.until, now + 1) if not n.path else n.until
            if by_cop:
                n.feel("méfiant", 0.5, now, 20)
                n.memory.add(Memory(now, "event", by_cop.id, f"{by_cop.first}, de la police, est intervenu pendant ma dispute.",
                                    importance=4, valence=-0.2))
        cop = self.by_id.get(inc["cop"] or "")
        if cop and cop.respond == inc["id"]:
            cop.respond = None
            cop.activity = "patrol"
            cop.until = now
        self.incidents.pop(inc["id"], None)

    def _respond(self, npc, dt: float) -> None:
        inc = self.incidents.get(npc.respond or "")
        if inc is None:
            npc.respond = None
            npc.activity = "patrol" if npc.job_kind == "police" else "idle"
            npc.until = self.clock.minutes
            return
        if npc.path:
            self._walk(npc, 2.6 * dt, obey_lights=False)
            return
        if inc["inside"] and npc.inside != inc["inside"]:
            npc.inside = inc["inside"]
            npc.ipos = (*self.interiors[inc["inside"]].entry, math.pi / 2, "stand")
        if not inc["inside"] and math.dist(npc.pos, inc["pos"]) > 2.5:
            self._step_toward(npc, inc["pos"], 2.6, dt)
            return
        self.say(npc, self.rng.choice(chatter.COP_CALM), 4)
        self._close_incident(inc, by_cop=npc)
        npc.memory.add(Memory(self.clock.minutes, "event", inc["a"], "Je suis intervenu sur une dispute.", importance=3, valence=-0.1))

    # ================================================================== conversations entre PNJ
    def conversation_candidates(self, limit: int = 6) -> list[tuple]:
        """Paires d'habitants proches, disponibles et qui se connaissent (ou se croisent dans un lieu social)."""
        free = [n for n in self.active if n.tier == 0 and self._available(n)]
        out = []
        seen = set()
        for i, a in enumerate(free):
            if a.id in seen:
                continue
            for b in free[i + 1:]:
                if b.id in seen or (a.inside or None) != (b.inside or None):
                    continue
                d = math.dist(a.ipos[:2], b.ipos[:2]) if a.inside else math.dist(a.pos, b.pos)
                if d > (4.5 if a.inside else 3.5):
                    continue
                rel = self.relations.get(a.id, b.id)
                social = a.inside and self.city.buildings[a.inside].kind in ("bar", "cafe") or a.activity in ("stroll", "bench")
                if (rel and rel.familiarity >= 10) or social:
                    out.append((a, b))
                    seen.update((a.id, b.id))
                    break
            if len(out) >= limit:
                break
        return out

    def _available(self, n) -> bool:
        return (not n.talking_to and not n.partner and not n.chase and not n.respond and not n.follow
                and n.activity not in ("sleep", "work", "patrol", "jog", "clinic") and n.busy_until <= self.real_time
                and n.fleeing_until <= self.real_time and not n.in_vehicle and n.injured_until <= self.clock.minutes)

    def start_npc_conversation(self, a, b, lines: list[tuple[str, str]], topic: str, effect: float = 1.0) -> bool:
        """Lance un échange : lines = [(id_locuteur, réplique), …], joué au fil du temps."""
        if not (self._available(a) and self._available(b)) or not lines:
            return False
        key = f"{a.id}|{b.id}"
        for x, y in ((a, b), (b, a)):
            x.partner = y.id
            x.busy_until = self.real_time + 3.6 * len(lines) + 2
            x.moving = False
            if not x.inside:
                x.heading = math.atan2(y.pos[1] - x.pos[1], y.pos[0] - x.pos[0])
        self.convos[key] = {"a": a.id, "b": b.id, "lines": list(lines), "i": 0, "next": self.real_time,
                            "topic": topic, "effect": effect}
        return True

    def _convos_tick(self) -> None:
        now = self.clock.minutes
        for key, c in list(self.convos.items()):
            a, b = self.by_id[c["a"]], self.by_id[c["b"]]
            if a.partner != b.id or b.partner != a.id:      # interrompue (dispute, joueur, police…)
                self.convos.pop(key, None)
                continue
            if self.real_time < c["next"]:
                continue
            if c["i"] < len(c["lines"]):
                sid, text = c["lines"][c["i"]]
                speaker = self.by_id.get(sid, a)
                self.say(speaker, text, 3.5)
                if speaker.tier == 0:
                    self.emit("npc_talk", text, speaker.id, partner=(b if speaker is a else a).id)
                c["i"] += 1
                c["next"] = self.real_time + max(2.6, min(5.0, 1.2 + len(text) / 18))
                continue
            for x, y in ((a, b), (b, a)):
                x.partner = None
                x.busy_until = 0.0
                x.memory.add(Memory(now, "talk", y.id, f"J'ai discuté avec {y.first} : {c['topic']}.", importance=2, valence=0.15 * c["effect"]))
                self.relations.adjust(x.id, y.id, affinity=1.5 * c["effect"], familiarity=3)
                x.needs["social"] = min(100.0, x.needs["social"] + 8)
            self.convos.pop(key, None)


def place_at_name(name: str) -> str:
    from .city import place_at
    return place_at(name)
