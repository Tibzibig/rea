"""Interface : informations, notifications, dialogue, menus, fiche PNJ, mini-carte."""
from __future__ import annotations

import math
import textwrap

from direct.gui.DirectGui import DGG, DirectEntry, DirectFrame
from direct.gui.OnscreenImage import OnscreenImage
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import PNMImage, SamplerState, Texture, TextNode, TransparencyAttrib

KIND_COLORS = {"home": (0.75, 0.6, 0.5), "apartment": (0.7, 0.65, 0.58), "office": (0.45, 0.55, 0.7),
               "shop": (0.95, 0.6, 0.2), "cafe": (0.6, 0.38, 0.25), "bar": (0.7, 0.25, 0.6),
               "police": (0.2, 0.35, 0.9), "depot": (0.9, 0.8, 0.2), "clinic": (0.2, 0.75, 0.4),
               "garage": (0.5, 0.5, 0.5), "park": (0.3, 0.65, 0.3)}

HELP = """COMMANDES
ZQSD / WASD : se déplacer      Maj : courir      Souris : caméra      Molette : zoom
E : parler à quelqu'un / entrer dans un bâtiment / actions à l'intérieur (acheter, travailler, dormir…)
R : interagir avec quelqu'un (saluer, complimenter, offrir, inviter, demander conseil, insulter, bousculer)
Pour sortir d'un bâtiment : marchez vers la porte.   Chiffres 1-9 : choisir dans un menu
F : monter / descendre d'une voiture (en voiture : ZQSD pour conduire, Espace : frein)
Tab : observer le PNJ le plus proche (identité, humeur, souvenirs, relation)
M : carte du quartier        G : bousculer (attention, ça a des conséquences !)
T : accélérer le temps       P : pause        F5 : sauvegarder      F9 : charger
F1 : afficher / masquer cette aide         Échap : fermer / quitter

En conversation : tapez librement votre phrase puis Entrée. Échap pour partir."""


def _t(text, pos, scale=0.05, align=TextNode.ALeft, fg=(1, 1, 1, 1), parent=None, wordwrap=None, mayChange=True):
    kw = dict(text=text, pos=pos, scale=scale, align=align, fg=fg, shadow=(0, 0, 0, 0.8), mayChange=mayChange)
    if parent is not None:
        kw["parent"] = parent
    if wordwrap:
        kw["wordwrap"] = wordwrap
    return OnscreenText(**kw)


class HUD:
    def __init__(self, base, world):
        self.base = base
        self.world = world
        a2d = base.a2dTopLeft
        self.info = _t("", (0.04, -0.08), 0.05, parent=a2d)
        self.wanted = _t("", (-0.04, -0.1), 0.065, align=TextNode.ARight, fg=(1, 0.85, 0.2, 1), parent=base.a2dTopRight)
        self.job = _t("", (-0.04, -0.24), 0.042, align=TextNode.ARight, fg=(0.85, 1, 0.85, 1), parent=base.a2dTopRight)
        self.ai_status = _t("", (-0.04, -0.17), 0.035, align=TextNode.ARight, fg=(0.8, 0.9, 1, 0.9), parent=base.a2dTopRight)
        self.waypoint = _t("", (0, -0.08), 0.05, align=TextNode.ACenter, fg=(1, 0.9, 0.3, 1), parent=base.a2dTopCenter)
        self.prompt = _t("", (0, 0.42), 0.055, align=TextNode.ACenter, fg=(1, 1, 1, 1), parent=base.a2dBottomCenter)
        self.notes: list[tuple[float, str]] = []
        self.notes_text = _t("", (0.04, -0.35), 0.045, parent=a2d, wordwrap=30)
        self.help = _t(HELP, (0, 0.55), 0.045, align=TextNode.ACenter, fg=(1, 1, 1, 1))
        self.help_bg = DirectFrame(frameColor=(0, 0, 0, 0.6), frameSize=(-1.25, 1.25, -0.05, 0.65), pos=(0, 0, 0))
        self.help_bg.setBin("background", 0)
        self.help.reparentTo(self.help_bg)
        self.help.setPos(0, 0.55)
        self.help_bg.show()
        # dialogue
        self.dlg = DirectFrame(frameColor=(0.05, 0.06, 0.1, 0.82), frameSize=(-1.3, 1.3, 0, 0.62),
                               parent=base.a2dBottomCenter, pos=(0, 0, 0.02))
        self.dlg_title = _t("", (-1.25, 0.55), 0.055, fg=(1, 0.85, 0.5, 1), parent=self.dlg)
        self.dlg_text = _t("", (-1.25, 0.47), 0.045, parent=self.dlg, wordwrap=55)
        self.entry = DirectEntry(parent=self.dlg, scale=0.045, pos=(-1.25, 0, 0.05), width=54, numLines=1,
                                 frameColor=(1, 1, 1, 0.9), text_fg=(0, 0, 0, 1), initialText="",
                                 focus=0, command=self._on_enter, suppressKeys=True)
        self.on_submit = None
        self.dlg.hide()
        # menu commerce
        self.menu = DirectFrame(frameColor=(0.05, 0.06, 0.1, 0.85), frameSize=(-0.8, 0.8, -0.35, 0.35), pos=(0, 0, 0.1))
        self.menu_text = _t("", (-0.75, 0.27), 0.05, parent=self.menu, wordwrap=30)
        self.menu.hide()
        # fiche PNJ
        self.card = DirectFrame(frameColor=(0.03, 0.04, 0.08, 0.82), frameSize=(-1.02, 0.0, -1.6, 0.0),
                                parent=base.a2dTopRight, pos=(-0.02, 0, -0.25))
        self.card_text = _t("", (-0.98, -0.06), 0.036, parent=self.card, wordwrap=26.5)
        self.card.hide()
        # mini-carte
        self.map_tex, self.map_scale = self._map_texture()
        self.mini = OnscreenImage(image=self.map_tex, pos=(-0.32, 0, 0.32), scale=0.28, parent=base.a2dBottomRight)
        self.mini.setTransparency(TransparencyAttrib.MAlpha)
        self.mini_player = DirectFrame(frameColor=(1, 1, 1, 1), frameSize=(-0.045, 0.045, -0.045, 0.045), parent=self.mini)
        self.mini_dir = DirectFrame(frameColor=(1, 0.2, 0.1, 1), frameSize=(-0.02, 0.02, 0, 0.11), parent=self.mini_player)
        self.mini_wp = DirectFrame(frameColor=(1, 0.9, 0.2, 1), frameSize=(-0.05, 0.05, -0.05, 0.05), parent=self.mini)
        for f in (self.mini_player, self.mini_dir, self.mini_wp):
            f.setTextureOff(1)
        self.mini_cops: list[DirectFrame] = []
        self.big_map = False

    # ------------------------------------------------------------------ carte
    def _map_texture(self):
        city = self.world.city
        N = 256
        lo, hi = -20.0, city.size + 20.0
        sc = N / (hi - lo)
        img = PNMImage(N, N, 4)
        img.fill(0.22, 0.32, 0.2)
        img.alphaFill(0.88)
        def rect(x0, y0, x1, y1, col):
            for py in range(max(0, int((y0 - lo) * sc)), min(N, int((y1 - lo) * sc) + 1)):
                for px in range(max(0, int((x0 - lo) * sc)), min(N, int((x1 - lo) * sc) + 1)):
                    img.setXel(px, N - 1 - py, *col)
        h = city.road_width / 2
        for i in range(city.n + 1):
            c = i * city.pitch
            rect(c - h, -h, c + h, city.size + h, (0.28, 0.28, 0.3))
            rect(-h, c - h, city.size + h, c + h, (0.28, 0.28, 0.3))
        for bx in range(city.n):
            for by in range(city.n):
                rect(*city.block_rect(bx, by), (0.62, 0.62, 0.6))
        for b in city.buildings.values():
            rect(*b.rect, KIND_COLORS.get(b.kind, (0.6, 0.6, 0.6)))
        tex = Texture("minimap")
        tex.load(img)
        tex.setMagfilter(SamplerState.FT_nearest)
        return tex, (lo, hi)

    def _map_xy(self, p):
        lo, hi = self.map_scale
        return ((p[0] - lo) / (hi - lo) * 2 - 1, (p[1] - lo) / (hi - lo) * 2 - 1)

    def toggle_big_map(self):
        self.big_map = not self.big_map
        if self.big_map:
            self.mini.reparentTo(self.base.aspect2d)
            self.mini.setPos(0, 0, 0)
            self.mini.setScale(0.85)
        else:
            self.mini.reparentTo(self.base.a2dBottomRight)
            self.mini.setPos(-0.32, 0, 0.32)
            self.mini.setScale(0.28)

    # ------------------------------------------------------------------ mise à jour
    def notify(self, text: str) -> None:
        self.notes.append((self.world.real_time, text))
        self.notes = self.notes[-6:]

    def update(self, player, time_mult: int, paused: bool, ai_status: str) -> None:
        w = self.world
        rep, n = w.relations.reputation(player.id)
        rep_word = "excellente" if rep > 35 else "bonne" if rep > 10 else "mauvaise" if rep < -10 else "neutre"
        hunger = "rassasié" if player.hunger < 40 else "un peu faim" if player.hunger < 75 else "affamé !"
        speed = "" if time_mult == 1 else f"   >> temps x{time_mult}"
        energy = getattr(player, "energy", 100.0)
        tired = "en forme" if energy > 60 else "fatigué" if energy > 25 else "épuisé !"
        where = ""
        if player.inside:
            where = f"\nDans : {w.city.buildings[player.inside].name}"
        self.info.setText(f"{w.clock.label()}{speed}{'   [PAUSE]' if paused else ''}\n"
                          f"{int(player.money)} €   |   {hunger}   |   énergie {int(energy)} ({tired}){where}\n"
                          f"Réputation : {rep_word} ({n} personne{'s' if n > 1 else ''} vous connai{'ssent' if n > 1 else 't'})\n"
                          f"Livraisons : {player.deliveries}")
        self.wanted.setText(f"RECHERCHÉ  {'#' * player.wanted}{'-' * (5 - player.wanted)}" if player.wanted else "")
        self.ai_status.setText(f"Dialogue : {ai_status}")
        self.job.setText(self._job_text(player))
        now = w.real_time
        self.notes = [(t, s) for t, s in self.notes if now - t < 8]
        self.notes_text.setText("\n".join(s for _, s in self.notes))
        if player.waypoint:
            d = math.dist(player.pos, player.waypoint)
            self.waypoint.setText(f"> {player.waypoint_label} : {w.city.direction_words(player.pos, player.waypoint)}" if d > 40
                                  else f"> {player.waypoint_label} : tout près")
            self.mini_wp.show()
            mx, my = self._map_xy(player.waypoint)
            self.mini_wp.setPos(mx, 0, my)
        else:
            self.waypoint.setText("")
            self.mini_wp.hide()
        mx, my = self._map_xy(player.pos)
        self.mini_player.setPos(mx, 0, my)
        self.mini_player.setR(90 - math.degrees(player.heading))
        cops = [c for c in w.npcs if c.chase == player.id and not c.inside]
        while len(self.mini_cops) < len(cops):
            cop = DirectFrame(frameColor=(0.2, 0.4, 1, 1), frameSize=(-0.04, 0.04, -0.04, 0.04), parent=self.mini)
            cop.setTextureOff(1)
            self.mini_cops.append(cop)
        for i, f in enumerate(self.mini_cops):
            if i < len(cops):
                x, y = self._map_xy(cops[i].pos)
                f.setPos(x, 0, y)
                f.show()
            else:
                f.hide()

    def _job_text(self, player) -> str:
        w = self.world
        lines = []
        if getattr(player, "home", None):
            lines.append(f"Logement : {w.city.buildings[player.home].name}")
        if getattr(player, "job", None):
            b = w.city.buildings.get(player.job_building or "")
            state = "EN SERVICE" if player.on_shift else "hors service"
            warn = f" — avertissements {player.warnings}/3" if player.warnings else ""
            lines.append(f"Emploi : {b.name if b else '?'} ({state}){warn}")
            if player.on_shift:
                lines.append(f"Servis : {player.shift_served}   Gagné aujourd'hui : {int(player.earned_today)} €")
                for o in player.orders[:3]:
                    wait = int(w.clock.minutes - o["t"])
                    lines.append(f"Commande : {o['item']} pour {o['name']} ({wait} min)")
                if player.orders:
                    lines.append("[E] pour servir")
        return "\n".join(lines)

    # ------------------------------------------------------------------ dialogue
    def open_dialogue(self, title: str) -> None:
        self.dlg_title.setText(title)
        self.dlg_text.setText("")
        self.entry.enterText("")
        self.dlg.show()
        self.entry["focus"] = 1

    def set_dialogue_lines(self, lines: list[str]) -> None:
        wrapped: list[str] = []
        for line in lines:
            wrapped += textwrap.wrap(line, 95) or [""]
        self.dlg_text.setText("\n".join(wrapped[-9:]))

    def close_dialogue(self) -> None:
        self.entry["focus"] = 0
        self.dlg.hide()

    def _on_enter(self, text: str) -> None:
        self.entry.enterText("")
        self.entry["focus"] = 1
        if self.on_submit:
            self.on_submit(text)

    # ------------------------------------------------------------------ menu / fiche
    def show_menu(self, title: str, options: list[tuple[str, str]]) -> None:
        lines = [title, ""] + [f"[{i + 1}] {label}" for i, (_, label) in enumerate(options)] + ["", "[Échap] Fermer"]
        self.menu_text.setText("\n".join(lines))
        self.menu.show()

    def hide_menu(self) -> None:
        self.menu.hide()

    def show_card(self, text: str) -> None:
        self.card_text.setText(text)
        self.card.show()

    def hide_card(self) -> None:
        self.card.hide()

    def toggle_help(self) -> None:
        if self.help_bg.isHidden():
            self.help_bg.show()
        else:
            self.help_bg.hide()
