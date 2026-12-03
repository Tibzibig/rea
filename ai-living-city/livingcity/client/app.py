"""Jeu principal (Panda3D)."""
from __future__ import annotations

import math
import os

from panda3d.core import (AmbientLight, AntialiasAttrib, DirectionalLight, Fog, PointLight, Vec4, WindowProperties,
                          loadPrcFileData)

from ..config import GameConfig

loadPrcFileData("", """
window-title AI Living City
win-size 1280 720
framebuffer-multisample 1
multisamples 4
sync-video 1
textures-power-2 none
""")
if os.environ.get("LIVINGCITY_AUDIO", "1") == "0":
    loadPrcFileData("", "audio-library-name null")

from direct.showbase.ShowBase import ShowBase  # noqa: E402  (après la configuration)

from ..ai.dialogue import DialogueManager  # noqa: E402
from ..ai import persona  # noqa: E402
from ..sim.brain import ACTIVITY_LABELS  # noqa: E402
from ..sim.city import place_at  # noqa: E402
from ..sim.world import WorldSim  # noqa: E402
from ..ai.npc_talk import ConversationDirector  # noqa: E402
from ..sim.life import LifeMixin  # noqa: E402
from .actors import CarView, HumanView  # noqa: E402
from .human3d import HumanActor, available_models  # noqa: E402
from .city_view import build_city  # noqa: E402
from .interior_view import InteriorView  # noqa: E402
from .voice import VoiceBank, VoicePlayer  # noqa: E402
from .geom import box_node  # noqa: E402
from .hud import HUD  # noqa: E402

WALK, RUN = 2.6, 6.5
PLAYER_R = 0.35
MOVE_KEYS = {"forward": ("raw-w", "arrow_up"), "back": ("raw-s", "arrow_down"),
             "left": ("raw-a", "arrow_left"), "right": ("raw-d", "arrow_right"),
             "run": ("shift",), "brake": ("space",)}


class Game(ShowBase):
    def __init__(self, cfg: GameConfig | None = None, interactive: bool = True):
        super().__init__()
        self.cfg = cfg or GameConfig()
        self.interactive = interactive
        self.disableMouse()
        self.render.setAntialias(AntialiasAttrib.MMultisample)
        self.camLens.setFov(70)
        self.camLens.setNearFar(0.2, 1500)

        self.world = WorldSim(self.cfg.sim)
        self.player = self.world.add_player(self.cfg.player_name)
        self.dialogue = DialogueManager(self.world, self.cfg.ai)
        self.city_nodes = build_city(self.world.city, self.render)
        self.interiors = InteriorView(self.render)
        self._setup_lights()
        self.director = ConversationDirector(self.world, claude=self.dialogue.claude, seed=self.cfg.sim.seed)
        self.voices = None
        if os.environ.get("LIVINGCITY_VOICE", "1") != "0":
            cache = os.path.join(os.path.expanduser("~"), ".cache", "ai-living-city", "voices")
            self.voices = VoicePlayer(self, VoiceBank(), cache)

        self.player_view = HumanView(self.render, {"height": 1.78, "shirt": (0.95, 0.5, 0.1), "pants": (0.15, 0.2, 0.35),
                                                   "skin": (0.85, 0.68, 0.52), "hair": (0.15, 0.1, 0.07), "hair_style": "short",
                                                   "gender": "m", "player": True}, name="joueur", seed="player")
        self.npc_views: dict[str, HumanView | HumanActor] = {}
        # Prototypes d'habitants réalistes (MakeHuman) : chacun remplace un habitant de son sexe.
        self.human_models = available_models() if os.environ.get("LIVINGCITY_HUMANS3D", "1") != "0" else {}
        self.realistic = self._assign_realistic()
        self.car_views: dict[str, CarView] = {}
        self.beam = box_node("waypoint", 0.6, 0.6, 60, (1, 0.85, 0.2, 0.35), origin=(0.5, 0.5, 0))
        self.beam.reparentTo(self.render)
        self.beam.setTransparency(True)
        self.beam.setLightOff()
        self.beam.setDepthWrite(False)
        self.beam.hide()

        self.hud = HUD(self, self.world)
        self.hud.on_submit = self._submit_chat
        self.keys: dict[str, bool] = {}
        self.cam_yaw = 0.0
        self.cam_pitch = -12.0
        self.cam_dist = 6.0
        self.mouse_captured = False
        self.mode = "play"          # play | dialogue | menu | interact
        self.talk_npc = None
        self.talk_lines: list[str] = []
        self.talk_close_at = None
        self.menu_building = None
        self.menu_options: list[tuple[str, str]] = []
        self.interact_npc = None
        self.interact_options: list[tuple[str, str]] = []
        self.inside_view = None
        self._car_prev: dict[str, float] = {}
        self._light_timer = 0.0
        self.inspect = False
        self.time_mult = 1
        self.paused = False
        self.car_speed = 0.0
        self.focus_npc = None
        self.focus_building = None
        self.focus_car = None
        self.solid = self.world.city.solid_rects()

        self._bind_keys()
        if interactive:
            self.capture_mouse(True)
        self.hud.notify(f"Bienvenue à Valmont, {self.player.name}. Appuyez sur F1 pour l'aide.")
        self.hud.notify(f"Dialogue : {self.dialogue.status}")
        if self.voices is not None:
            self.hud.notify(self.voices.status)
        self.taskMgr.add(self._update, "update")

    # ================================================================== mise en place
    def _setup_lights(self) -> None:
        self.sun = DirectionalLight("sun")
        self.sun_np = self.render.attachNewNode(self.sun)
        self.render.setLight(self.sun_np)
        self.amb = AmbientLight("amb")
        self.render.setLight(self.render.attachNewNode(self.amb))
        self.fog = Fog("fog")
        self.fog.setExpDensity(0.0028)
        self.render.setFog(self.fog)
        # Nuanceur automatique : relief des textures (normal maps), éclairage par pixel.
        if os.environ.get("LIVINGCITY_LOWGFX", "0") != "1":
            self.render.setShaderAuto()
        if self.cfg.shadows:
            self.sun.setShadowCaster(True, 2048, 2048)
            lens = self.sun.getLens()
            lens.setFilmSize(160, 160)
            lens.setNearFar(1, 400)
        # Lampadaires les plus proches : vraies sources de lumière la nuit.
        self.lamp_lights = []
        for i in range(4):
            pl = PointLight(f"street_lamp_{i}")
            pl.setColor(Vec4(1.6, 1.35, 0.95, 1))
            pl.setAttenuation((0.4, 0.0, 0.012))
            np_ = self.render.attachNewNode(pl)
            self.lamp_lights.append(np_)

    def _day_night(self) -> None:
        h = self.world.clock.hour
        elev = math.sin((h - 6) / 12 * math.pi)          # >0 le jour
        day = max(0.0, min(1.0, elev * 2.5 + 0.3))
        dusk = max(0.0, 1 - abs(elev) * 4) * (1 if 5 < h < 21 else 0)
        sky = (0.05 + 0.45 * day + 0.35 * dusk, 0.07 + 0.6 * day + 0.12 * dusk, 0.15 + 0.75 * day - 0.05 * dusk)
        self.setBackgroundColor(*sky, 1)
        self.fog.setColor(*sky)
        sun_col = (0.15 + 0.85 * day + 0.3 * dusk, 0.15 + 0.8 * day + 0.1 * dusk, 0.25 + 0.65 * day)
        self.sun.setColor(Vec4(*sun_col, 1))
        self.amb.setColor(Vec4(0.18 + 0.32 * day, 0.2 + 0.32 * day, 0.3 + 0.28 * day, 1))
        ang = (h - 6) / 12 * 180
        self.sun_np.setHpr(35, -max(12.0, abs(math.sin(math.radians(ang))) * 70), 0)
        night = 1 - day
        self.night = night
        b = 0.4 + 1.6 * night
        self.city_nodes["bulbs"].setColorScale(b, b, b * 0.9, 1)
        # vitres : reflet bleuté le jour, lumière chaude des logements la nuit
        lw = self.city_nodes["lit_windows"]
        k = min(1.0, night * 1.4)
        lw.setColorScale(0.28 + 0.72 * k, 0.33 + 0.67 * k, 0.45 + 0.5 * k, 1)
        p = self.player
        if night > 0.45 and not p.inside:
            lamps = sorted(self.city_nodes["lamps"], key=lambda q: (q[0] - p.pos[0]) ** 2 + (q[1] - p.pos[1]) ** 2)[:len(self.lamp_lights)]
            for np_, (lx, ly) in zip(self.lamp_lights, lamps):
                np_.setPos(lx, ly, 5.9)
                self.render.setLight(np_)
        else:
            for np_ in self.lamp_lights:
                self.render.clearLight(np_)
        if self.cfg.shadows:
            self.sun_np.setPos(self.player.pos[0], self.player.pos[1], 0)

    def _bind_keys(self) -> None:
        for name, keys in MOVE_KEYS.items():
            for k in keys:
                self.accept(k, self._set_key, [name, True])
                self.accept(k + "-up", self._set_key, [name, False])
        self.accept("e", self._guard, [self.interact])
        self.accept("f", self._guard, [self.toggle_car])
        self.accept("g", self._guard, [self.hit])
        self.accept("tab", self._guard, [self.toggle_inspect])
        self.accept("m", self._guard, [self.hud.toggle_big_map])
        self.accept("t", self._guard, [self.cycle_time])
        self.accept("p", self._guard, [self.toggle_pause])
        self.accept("f1", self.hud.toggle_help)
        self.accept("f5", self.save)
        self.accept("f9", self.load)
        self.accept("escape", self.escape)
        self.accept("wheel_up", self._zoom, [-1])
        self.accept("wheel_down", self._zoom, [1])
        for i in range(1, 10):
            self.accept(str(i), self._menu_choice, [i - 1])
        self.accept("r", self._guard, [self.open_interactions])
        self.accept("mouse1", self._click)

    def _guard(self, fn) -> None:
        if self.mode == "play":
            fn()

    def _set_key(self, name: str, down: bool) -> None:
        self.keys[name] = down

    def _zoom(self, d: int) -> None:
        if self.mode == "play":
            self.cam_dist = max(2.5, min(18.0, self.cam_dist + d * 0.8))

    def _click(self) -> None:
        if self.mode == "play" and self.interactive and not self.mouse_captured:
            self.capture_mouse(True)

    def capture_mouse(self, on: bool) -> None:
        if not self.win or not self.interactive:
            return
        props = WindowProperties()
        props.setCursorHidden(on)
        props.setMouseMode(WindowProperties.M_confined if on else WindowProperties.M_absolute)
        self.win.requestProperties(props)
        self.mouse_captured = on
        if on:
            self.win.movePointer(0, self.win.getXSize() // 2, self.win.getYSize() // 2)

    # ================================================================== actions
    def escape(self) -> None:
        if self.mode == "dialogue":
            self.end_dialogue()
        elif self.mode in ("menu", "interact"):
            self.close_menu()
        elif self.inspect:
            self.toggle_inspect()
        elif not self.hud.help_bg.isHidden():
            self.hud.toggle_help()
        elif self.mouse_captured:
            self.capture_mouse(False)
            self.hud.notify("Souris libérée. Cliquez dans la fenêtre pour reprendre, Échap pour quitter.")
        else:
            self.userExit()

    def cycle_time(self) -> None:
        self.time_mult = {1: 4, 4: 16, 16: 1}[self.time_mult]
        self.hud.notify(f"Vitesse du temps : x{self.time_mult}")

    def toggle_pause(self) -> None:
        self.paused = not self.paused

    def interact(self) -> None:
        p = self.player
        if p.vehicle:
            return
        if self.focus_npc is not None:
            self.start_dialogue(self.focus_npc)
        elif p.inside:
            self.open_menu(self.world.city.buildings[p.inside])
        elif self.focus_building is not None:
            self.enter_building(self.focus_building)

    # ------------------------------------------------------------------ intérieurs
    def enter_building(self, b) -> bool:
        ok, msg = self.world.command(self.player.id, "enter_building", building_id=b.id)
        if not ok:
            # Logement non loué, commerce fermé… : le menu reste accessible depuis la porte (louer, etc.).
            opts = self.world.command(self.player.id, "building_menu", building_id=b.id)
            if msg:
                self.hud.notify(msg)
            if opts and opts[0][0] != "closed":
                self.open_menu(b)
            return False
        self.hud.notify(msg)
        self._show_inside(b)
        return True

    def _show_inside(self, b) -> None:
        it = self.world.interiors[b.id]
        self.inside_view = self.interiors.show(it, b.name)
        self.city_nodes["root"].hide()
        for v in self.car_views.values():
            v.destroy()
        self.car_views.clear()
        self.cam_dist = 3.6
        self.cam_pitch = -22
        self.cam_yaw = 0.0             # regard vers le fond de la pièce
        self._cam_snap = True

    def exit_building(self) -> None:
        msg = self.world.command(self.player.id, "exit_building")
        if msg:
            self.hud.notify(msg)
        self._show_outside()

    def _show_outside(self) -> None:
        self.interiors.hide()
        self.inside_view = None
        self.city_nodes["root"].show()
        self._cam_snap = True
        self.cam_dist = 6.0
        self.cam_pitch = -12

    def open_interactions(self) -> None:
        npc = self.focus_npc
        if npc is None or self.player.vehicle:
            return
        self.interact_npc = npc
        self.interact_options = list(LifeMixin.INTERACTIONS.items())
        self.mode = "interact"
        self.hud.show_menu(f"Avec {self.world.known_name(npc, self.player) or 'cette personne'}", self.interact_options)

    def start_dialogue(self, npc) -> bool:
        if not self.world.command(self.player.id, "start_talk", npc_id=npc.id):
            self.hud.notify(f"{npc.first} ne veut pas vous parler.")
            return False
        self.talk_npc = npc
        self.mode = "dialogue"
        self.capture_mouse(False)
        rel = self.world.relations.get(npc.id, self.player.id)
        title = f"{npc.name} — {npc.job_title}" + (f" ({rel.label()})" if rel and rel.familiarity > 8 else "")
        self.hud.open_dialogue(title)
        greet = self.dialogue.open(npc, self.player)
        self.talk_lines = [f"{npc.first} : {greet}"]
        self._speak(npc, greet, important=True)
        self.hud.set_dialogue_lines(self.talk_lines)
        self.talk_close_at = None
        return True

    def _submit_chat(self, text: str) -> None:
        text = text.strip()
        if not text or self.talk_npc is None:
            return
        if self.dialogue.say(self.talk_npc, self.player, text):
            self.talk_lines.append(f"Vous : {text}")
            self.talk_lines.append(f"{self.talk_npc.first} : …")
            self.hud.set_dialogue_lines(self.talk_lines)

    def end_dialogue(self) -> None:
        if self.talk_npc is not None:
            self.dialogue.close(self.talk_npc, self.player)
        self.talk_npc = None
        self.mode = "play"
        self.hud.close_dialogue()
        self.capture_mouse(True)

    def open_menu(self, b) -> None:
        opts = self.world.command(self.player.id, "building_menu", building_id=b.id)
        self.menu_building, self.menu_options = b, opts
        self.mode = "menu"
        self.hud.show_menu(b.name, opts)

    def _menu_choice(self, i: int) -> None:
        if self.mode == "interact":
            if i < len(self.interact_options):
                self.do_interaction(self.interact_options[i][0])
            return
        if self.mode != "menu" or i >= len(self.menu_options):
            return
        action = self.menu_options[i][0]
        msg = self.world.command(self.player.id, "building_action", building_id=self.menu_building.id, action=action)
        if msg:
            self.hud.notify(msg)
        self.close_menu()

    def close_menu(self) -> None:
        self.mode = "play"
        self.interact_npc = None
        self.hud.hide_menu()

    def do_interaction(self, action: str) -> dict:
        npc = self.interact_npc
        self.close_menu()
        if npc is None:
            return {}
        res = self.world.command(self.player.id, "interact", npc_id=npc.id, action=action)
        text = res.get("text", "")
        if res.get("ok") and text:
            self.world.say(npc, text, 4.5)
            self.hud.notify(f"{npc.first} : {text}")
            self._speak(npc, text, important=True)
        elif text:
            self.hud.notify(text)
        if action == "shove" and res.get("ok"):
            self.player_view.arms[1].setP(-90)
        return res

    def _speak(self, npc, text: str, important: bool = False) -> None:
        if self.voices is None:
            return
        view = self.npc_views.get(npc.id)
        self.voices.say(npc, text, view.root if view else None, important=important)

    def toggle_car(self) -> None:
        if self.player.vehicle:
            car = self.world.traffic.cars[self.player.vehicle]
            side = (math.cos(car.heading + math.pi / 2), math.sin(car.heading + math.pi / 2))
            exit_pos = (car.pos[0] + side[0] * 2.2, car.pos[1] + side[1] * 2.2)
            self.world.command(self.player.id, "exit_vehicle")
            self.player.pos = self._resolve(exit_pos)
            self.car_speed = 0.0
            self.cam_dist = 6.0
            self.player_view.root.show()
        elif self.focus_car is not None:
            if self.world.command(self.player.id, "enter_vehicle", car_id=self.focus_car.id):
                self.car_speed = self.focus_car.speed
                self.player.heading = self.focus_car.heading
                self.player.pos = self.focus_car.pos
                self.cam_dist = 10.0
                self.player_view.root.hide()

    def hit(self) -> None:
        if self.player.vehicle:
            return
        npc_id = self.world.command(self.player.id, "hit")
        if npc_id:
            self.player_view.arms[1].setP(-90)

    def toggle_inspect(self) -> None:
        self.inspect = not self.inspect
        if not self.inspect:
            self.hud.hide_card()

    def save(self) -> None:
        try:
            self.world.save(self.cfg.save_path)
            self.hud.notify(f"Partie sauvegardée ({os.path.basename(self.cfg.save_path)}).")
        except OSError as exc:
            self.hud.notify(f"Échec de la sauvegarde : {exc}")

    def load(self) -> None:
        if self.mode != "play":
            return
        try:
            self.world.load(self.cfg.save_path)
        except (OSError, ValueError, KeyError) as exc:
            self.hud.notify(f"Échec du chargement : {exc}")
            return
        for v in self.npc_views.values():
            v.destroy()
        self.npc_views.clear()
        self.player_view.root.show() if not self.player.vehicle else self.player_view.root.hide()
        if self.player.inside:
            self._show_inside(self.world.city.buildings[self.player.inside])
        else:
            self._show_outside()
        self.hud.notify("Partie chargée.")

    # ================================================================== boucle
    def _update(self, task):
        dt = min(globalClock.getDt(), 0.1)  # noqa: F821 (builtin Panda3D)
        self._mouse_look()
        p = self.player
        if p.vehicle:
            self._drive(dt)
        elif p.inside:
            self._walk_inside(dt)
        else:
            self._walk(dt)
        if p.inside:
            self.world.command(p.id, "move_inside", ipos=p.ipos, heading=p.iheading, speed=self._walk_speed)
        else:
            self.world.command(p.id, "move", pos=p.pos, heading=p.heading,
                               speed=self.car_speed if p.vehicle else self._walk_speed)
        if not self.paused:
            for _ in range(self.time_mult):
                self.world.update(dt)
            self.director.tick(dt * self.time_mult)
        for ev in self.world.drain_events():
            if ev.kind in ("notify", "crime", "arrest", "mission", "job"):
                self.hud.notify(ev.text)
            if ev.kind in ("npc_talk", "speech") and ev.who in self.npc_views:
                npc = self.world.by_id.get(ev.who)
                if npc is not None and (self.talk_npc is None or npc.id != self.talk_npc.id):
                    self._speak(npc, ev.text)
            if ev.kind == "arrest":
                if self.mode == "dialogue":
                    self.end_dialogue()
                elif self.mode in ("menu", "interact"):
                    self.close_menu()
                self.player_view.root.show()
                self.car_speed = 0.0
        if p.inside is None and self.inside_view is not None:     # sorti (arrestation, fin de service…)
            self._show_outside()
        elif p.inside and self.inside_view is None:
            self._show_inside(self.world.city.buildings[p.inside])
        if self.voices is not None:
            self.voices.poll()
        self._dialogue_tick()
        self._find_focus()
        self._sync_views(dt)
        self._camera()
        self._day_night()
        self.hud.update(self.player, self.time_mult, self.paused, self.dialogue.status)
        if self.inspect:
            self._update_card()
        return task.cont

    def _mouse_look(self) -> None:
        if not self.mouse_captured or self.mode != "play" or not self.mouseWatcherNode.hasMouse():
            return
        cx, cy = self.win.getXSize() // 2, self.win.getYSize() // 2
        md = self.win.getPointer(0)
        dx, dy = md.getX() - cx, md.getY() - cy
        if abs(dx) < 400 and abs(dy) < 400:
            self.cam_yaw -= dx * 0.18
            self.cam_pitch = max(-60.0, min(25.0, self.cam_pitch - dy * 0.12))
        self.win.movePointer(0, cx, cy)

    _walk_speed = 0.0

    def _walk(self, dt: float) -> None:
        if self.mode != "play":
            self._walk_speed = 0.0
            return
        fx = (1 if self.keys.get("forward") else 0) - (1 if self.keys.get("back") else 0)
        sx = (1 if self.keys.get("right") else 0) - (1 if self.keys.get("left") else 0)
        if fx == 0 and sx == 0:
            self._walk_speed = 0.0
            return
        yaw = math.radians(self.cam_yaw + 90)            # direction de la caméra (avant)
        fwd = (math.cos(yaw), math.sin(yaw))
        right = (fwd[1], -fwd[0])
        mx, my = fwd[0] * fx + right[0] * sx, fwd[1] * fx + right[1] * sx
        L = math.hypot(mx, my)
        mx, my = mx / L, my / L
        speed = RUN if self.keys.get("run") else WALK
        if self.player.hunger > 90:
            speed *= 0.7
        self._walk_speed = speed
        target = (self.player.pos[0] + mx * speed * dt, self.player.pos[1] + my * speed * dt)
        self.player.pos = self._resolve(target)
        want = math.atan2(my, mx)
        diff = (want - self.player.heading + math.pi) % (2 * math.pi) - math.pi
        self.player.heading += diff * min(1.0, dt * 12)

    def _walk_inside(self, dt: float) -> None:
        """Déplacement dans un intérieur (coordonnées locales, meubles solides, sortie par la porte)."""
        p = self.player
        it = self.world.interiors[p.inside]
        self._walk_speed = 0.0
        if self.mode != "play":
            return
        fx = (1 if self.keys.get("forward") else 0) - (1 if self.keys.get("back") else 0)
        sx = (1 if self.keys.get("right") else 0) - (1 if self.keys.get("left") else 0)
        if fx == 0 and sx == 0:
            return
        yaw = math.radians(self.cam_yaw + 90)
        fwd = (math.cos(yaw), math.sin(yaw))
        right = (fwd[1], -fwd[0])
        mx, my = fwd[0] * fx + right[0] * sx, fwd[1] * fx + right[1] * sx
        L = math.hypot(mx, my)
        mx, my = mx / L, my / L
        speed = (RUN * 0.6) if self.keys.get("run") else WALK * 0.8
        self._walk_speed = speed
        x, y = p.ipos
        nx, ny = x + mx * speed * dt, y + my * speed * dt
        door_x = it.door[0]
        if ny < 0.4 and abs(nx - door_x) < 0.75 and my < 0:          # on franchit la porte
            self.exit_building()
            return
        if not it.blocked(nx, ny, 0.28):
            x, y = nx, ny
        elif not it.blocked(nx, y, 0.28):
            x = nx
        elif not it.blocked(x, ny, 0.28):
            y = ny
        p.ipos = (x, y)
        want = math.atan2(my, mx)
        diff = (want - p.iheading + math.pi) % (2 * math.pi) - math.pi
        p.iheading += diff * min(1.0, dt * 12)

    def _resolve(self, p, r: float = PLAYER_R):
        """Repousse un cercle hors des bâtiments et le garde dans le quartier."""
        x, y = p
        for x0, y0, x1, y1 in self.solid:
            if x0 - r < x < x1 + r and y0 - r < y < y1 + r:
                pen = [(x - (x0 - r), -1, 0), ((x1 + r) - x, 1, 0), (y - (y0 - r), 0, -1), ((y1 + r) - y, 0, 1)]
                d, ux, uy = min(pen)
                x += ux * d
                y += uy * d
        lim = self.world.city.size
        x = max(-30.0, min(lim + 30.0, x))
        y = max(-30.0, min(lim + 30.0, y))
        return (x, y)

    def _drive(self, dt: float) -> None:
        car = self.world.traffic.cars.get(self.player.vehicle or "")
        if car is None:
            self.player.vehicle = None
            return
        throttle = (1 if self.keys.get("forward") else 0) - (1 if self.keys.get("back") else 0)
        steer = (1 if self.keys.get("left") else 0) - (1 if self.keys.get("right") else 0)
        if self.mode != "play":
            throttle = steer = 0
        v = self.car_speed
        if self.keys.get("brake"):
            v -= math.copysign(min(abs(v), 18 * dt), v)
        elif throttle > 0:
            v += (9 if v >= 0 else 16) * dt
        elif throttle < 0:
            v -= (16 if v > 0 else 5) * dt
        else:
            v -= math.copysign(min(abs(v), 3 * dt), v)
        v = max(-7.0, min(24.0, v))
        grip = max(-1.0, min(1.0, v / 6))
        self.player.heading += steer * dt * 1.9 * grip
        nx = self.player.pos[0] + math.cos(self.player.heading) * v * dt
        ny = self.player.pos[1] + math.sin(self.player.heading) * v * dt
        resolved = self._resolve((nx, ny), r=1.3)
        if math.dist(resolved, (nx, ny)) > 0.05:      # choc contre un mur
            if abs(v) > 8:
                self.hud.notify("Bam !")
            v *= -0.25
        for other in self.world.traffic.cars.values():
            if other is not car and math.dist(other.pos, resolved) < 3.0:
                if abs(v) > 6:
                    self.hud.notify("Accrochage !")
                v *= -0.3
                resolved = self.player.pos
                break
        self.player.pos = resolved
        self.car_speed = v

    def _dialogue_tick(self) -> None:
        for r in self.dialogue.poll():
            if self.talk_npc is None or r.npc_id != self.talk_npc.id:
                continue
            if self.talk_lines and self.talk_lines[-1].endswith(" : …"):
                self.talk_lines.pop()
            reply = r.data.get('reply', '…')
            self.talk_lines.append(f"{self.talk_npc.first} : {reply}")
            self._speak(self.talk_npc, reply, important=True)
            self.hud.set_dialogue_lines(self.talk_lines)
            if r.data.get("_ended"):
                self.talk_close_at = self.world.real_time + 3.0
        if self.mode == "dialogue" and self.talk_npc is not None:
            gone = self.talk_npc.talking_to != self.player.id or self.world.space_dist(self.player, self.talk_npc) > 6
            if gone and self.talk_close_at is None:
                self.talk_close_at = self.world.real_time + 1.5
            if self.talk_close_at is not None and self.world.real_time >= self.talk_close_at:
                self.end_dialogue()

    def _find_focus(self) -> None:
        p = self.player
        w = self.world
        self.focus_npc = self.focus_building = self.focus_car = None
        prompt = ""
        if self.mode == "play":
            if p.vehicle:
                prompt = "[F] Descendre   |   ZQSD : conduire   |   Espace : freiner"
            elif p.inside:
                b = w.city.buildings[p.inside]
                npc = w.nearest_npc_for(p, 2.2)
                if npc is not None:
                    self.focus_npc = npc
                    who = w.known_name(npc, p) or "cette personne"
                    prompt = f"[E] Parler à {who}   |   [R] Interagir   |   [Tab] Observer"
                else:
                    prompt = f"[E] {b.name} : actions"
                if math.dist(p.ipos, w.interiors[p.inside].door) < 2.0:
                    prompt += "   |   Sortir : marchez vers la porte"
            else:
                npc = w.nearest_npc_for(p, 2.6)
                if npc is not None:
                    self.focus_npc = npc
                    known = w.relations.get(npc.id, p.id)
                    who = npc.first if known and known.familiarity > 5 else "cette personne"
                    prompt = f"[E] Parler à {who}   |   [R] Interagir   |   [Tab] Observer"
                else:
                    for b in w.city.buildings.values():
                        if b.kind == "park" or b.id not in w.interiors:
                            continue
                        if math.dist(b.door, p.pos) < 3.2:
                            self.focus_building = b
                            if b.kind in ("home", "apartment") and p.home != b.id:
                                prompt = f"[E] {b.name}" + (" (louer un studio)" if b.kind == "apartment" and not p.home else " (logement privé)")
                            else:
                                prompt = f"[E] Entrer {place_at(b.name)}" + (" (chez vous)" if p.home == b.id else "")
                            break
                car = w.traffic.nearest_car(p.pos, 3.6)
                if car and car.driver in ("ai", None):
                    self.focus_car = car
                    extra = "voler la voiture (crime)" if car.driver == "ai" else "monter dans la voiture garée"
                    prompt = (prompt + "   |   " if prompt else "") + f"[F] {extra}"
        self.hud.prompt.setText(prompt)

    def _assign_realistic(self) -> dict[str, str]:
        """PNJ -> modèle réaliste. LIVINGCITY_PROTO="id_pnj:modèle,…" choisit ; sinon le premier
        adulte (22-45 ans, par identifiant) du même sexe que chaque modèle."""
        out: dict[str, str] = {}
        forced = os.environ.get("LIVINGCITY_PROTO", "")
        for item in filter(None, forced.split(",")):
            nid, _, model = item.partition(":")
            if model in self.human_models:
                out[nid] = model
        if forced:
            return out
        taken = set()
        for model, m in self.human_models.items():
            for npc in sorted(self.world.npcs, key=lambda n: n.id):
                if npc.id not in taken and npc.gender == m["gender"] and 22 <= npc.age <= 45:
                    out[npc.id] = model
                    taken.add(npc.id)
                    break
        return out

    def _npc_view(self, npc) -> HumanView | HumanActor:
        view = self.npc_views.get(npc.id)
        if view is None and npc.id in self.realistic:
            view = HumanActor(self.render, self.human_models[self.realistic[npc.id]], npc.name, seed=npc.id)
            self.npc_views[npc.id] = view
        if view is None:
            app = dict(npc.appearance)
            app["gender"] = npc.gender
            view = HumanView(self.render, app, npc.name, seed=npc.id)
            self.npc_views[npc.id] = view
        return view

    def _sync_views(self, dt: float) -> None:
        p = self.player
        w = self.world
        now = w.clock.minutes
        inside = p.inside
        # joueur
        if inside:
            ox, oy = self.interiors.to_world(*p.ipos)
            self.player_view.root.setPos(ox, oy, 0.0)
            self.player_view.root.setH(math.degrees(p.iheading) + 90)
            ppos = (ox, oy)
        else:
            self.player_view.root.setPos(p.pos[0], p.pos[1], 0.15 if not w.city.on_road(p.pos) else 0.0)
            self.player_view.root.setH(math.degrees(p.heading) + 90)
            ppos = p.pos
        self.player_view.animate(dt, self._walk_speed, talking=self.mode == "dialogue")
        if self.player_view.arms[1].getP() < -60:
            self.player_view.arms[1].setP(self.player_view.arms[1].getP() * 0.9)
        # PNJ visibles : ceux du même espace (rue, niveau « actif » ; ou même intérieur)
        if inside:
            visible = {n.id: n for n in w.occupants(inside)}
        else:
            visible = {n.id: n for n in w.active if not n.inside}
        for nid in list(self.npc_views):
            if nid not in visible:
                self.npc_views.pop(nid).destroy()
        for nid, npc in visible.items():
            view = self._npc_view(npc)
            if inside:
                ix, iy, ih, ipose = npc.ipos
                x, y = self.interiors.to_world(ix, iy)
                z = 0.0
                heading = ih
                pose = {"sit": "sit", "lie": "lie", "work": "work"}.get(ipose, "")
                moving = False
            else:
                x, y = npc.pos
                z = 0.15 if not w.city.on_road(npc.pos) else 0.0
                heading = npc.heading
                pose = npc.pose or ""
                moving = npc.moving
            if npc.injured_until > now:
                pose = "injured"
            elif npc.partner and not npc.talking_to and pose == "" and not moving:
                pose = "argue" if any(i.get("a") == nid or i.get("b") == nid for i in w.incidents.values()) else "talk"
            view.root.setPos(x, y, z)
            target_h = math.degrees(heading) + 90
            cur = view.root.getH()
            diff = (target_h - cur + 180) % 360 - 180
            view.root.setH(cur + diff * min(1.0, dt * 10))
            speed = (4.2 if npc.chase or npc.fleeing_until > w.real_time else npc.speed) if moving else 0.0
            talking = npc.talking_to is not None or npc.bubble_until > w.real_time
            view.animate(dt, speed, talking=talking, pose=pose if not (talking and pose in ("", "talk")) else "")
            view.set_emotion(npc.current_emotion(now))
            d = math.dist((x, y), ppos)
            view.set_lod(d > 32)
            if d < 10:
                label = f"{npc.first} ({ACTIVITY_LABELS.get(npc.activity, '')})"
                if npc.chase:
                    label = f"Agent {npc.last}"
                view.set_label(label)
            else:
                view.set_label(None)
            view.set_bubble(npc.bubble if npc.bubble_until > w.real_time and d < 30 else "")
        # voitures (dans la rue uniquement)
        night = getattr(self, "night", 0.0)
        for cid, car in w.traffic.cars.items():
            near = not inside and math.dist(car.pos, p.pos) < 260
            view = self.car_views.get(cid)
            if near and view is None:
                view = CarView(self.render, car.color, police=car.police, model=car.model)
                self.car_views[cid] = view
            elif not near and view is not None:
                self.car_views.pop(cid).destroy()
                continue
            if view:
                prev = self._car_prev.get(cid, car.speed)
                braking = car.speed < prev - 0.02 or (car.speed < 0.3 and car.driver == "ai")
                self._car_prev[cid] = car.speed
                view.set(car.pos[0], car.pos[1], car.heading)
                view.update(dt, car.speed, night, siren=car.siren, braking=braking)
        for cid in list(self.car_views):
            if cid not in w.traffic.cars:
                self.car_views.pop(cid).destroy()
        # feux tricolores (4 fois par seconde suffit)
        self._light_timer -= dt
        if self._light_timer <= 0 and not inside:
            self._light_timer = 0.25
            on, off = (1.6, 1.6, 1.6, 1), (0.12, 0.12, 0.12, 1)
            for node, group in self.city_nodes["lights"].items():
                for axis, heads in group.items():
                    state = w.traffic.light(node, axis)
                    for colour, np_ in heads.items():
                        np_.setColorScale(on if colour == state else off)
        # repère
        if p.waypoint and not inside:
            self.beam.show()
            self.beam.setPos(p.waypoint[0], p.waypoint[1], 0)
        else:
            self.beam.hide()

    def _camera(self) -> None:
        """Caméra « par-dessus l'épaule », amortie ; champ de vision élargi avec la vitesse."""
        p = self.player
        if p.vehicle and self.mode == "play" and abs(self.car_speed) > 2 and not self.keys.get("brake"):
            want = math.degrees(p.heading) - 90
            diff = (want - self.cam_yaw + 180) % 360 - 180
            self.cam_yaw += diff * 0.05
        yaw = math.radians(self.cam_yaw + 90)
        pitch = math.radians(self.cam_pitch)
        d = self.cam_dist
        if p.inside:
            tx, ty = self.interiors.to_world(*p.ipos)
            tz = 1.5
        else:
            tx, ty, tz = p.pos[0], p.pos[1], 1.6 if not p.vehicle else 1.8
        if self.mode == "dialogue" and self.talk_npc is not None:
            n = self.talk_npc
            nx, ny = self.interiors.to_world(*n.ipos[:2]) if p.inside else n.pos
            tx, ty = (tx + nx) / 2, (ty + ny) / 2
            d = 4.0 if not p.inside else 3.0
        # décalage d'épaule (à pied) : le personnage n'est pas au centre de l'écran
        shoulder = 0.55 if not p.vehicle and self.mode == "play" else 0.0
        rx, ry = math.sin(yaw) * shoulder, -math.cos(yaw) * shoulder
        tx2, ty2 = tx + rx, ty + ry
        cx = tx2 - math.cos(yaw) * math.cos(pitch) * d
        cy = ty2 - math.sin(yaw) * math.cos(pitch) * d
        cz = max(0.6, tz - math.sin(pitch) * d)
        if p.inside:
            it = self.world.interiors[p.inside]
            ox, oy = self.interiors.to_world(0, 0)
            cx = max(ox + 0.25, min(ox + it.w - 0.25, cx))
            cy = max(oy + 0.3, min(oy + it.d - 0.25, cy))
            cz = min(cz, 2.5)
            if self.mode == "play":
                # Pièce exiguë : on vise un point devant le joueur pour garder une vue sur la salle
                # au lieu de plonger à la verticale quand la caméra est collée au mur.
                tx2 += math.cos(yaw) * 2.0
                ty2 += math.sin(yaw) * 2.0
                tz = 1.1
        else:
            # la caméra ne traverse pas les murs : on la rapproche si besoin
            for k in range(12):
                if not any(x0 < cx < x1 and y0 < cy < y1 and cz < h for (x0, y0, x1, y1), h in self._solid_h()):
                    break
                d *= 0.8
                cx = tx2 - math.cos(yaw) * math.cos(pitch) * d
                cy = ty2 - math.sin(yaw) * math.cos(pitch) * d
        # ressort : la caméra rattrape sa cible sans à-coups
        cur = self.camera.getPos()
        k = 1.0 if self._cam_snap else min(1.0, globalClock.getDt() * 9)  # noqa: F821
        self._cam_snap = False
        self.camera.setPos(cur[0] + (cx - cur[0]) * k, cur[1] + (cy - cur[1]) * k, cur[2] + (cz - cur[2]) * k)
        self.camera.lookAt(tx2, ty2, tz)
        speed = abs(self.car_speed) if p.vehicle else self._walk_speed
        fov = 70 + min(14.0, speed * 0.55)
        cur_fov = self.camLens.getFov()[0]
        self.camLens.setFov(cur_fov + (fov - cur_fov) * 0.08)

    _cam_snap = True

    _solid_cache = None

    def _solid_h(self):
        if self._solid_cache is None:
            self._solid_cache = [(b.rect, b.height + 1) for b in self.world.city.buildings.values() if b.solid]
        return self._solid_cache

    def _update_card(self) -> None:
        w = self.world
        p = self.player
        npc = self.focus_npc
        if npc is None:
            cands = [n for n in w.active if not n.inside]
            if cands:
                npc = min(cands, key=lambda n: math.dist(n.pos, p.pos))
                if math.dist(npc.pos, p.pos) > 20:
                    npc = None
        if npc is None:
            self.hud.show_card("Aucun habitant à proximité.\n\n(Approchez-vous de quelqu'un.)")
            return
        rel = w.relations.get(npc.id, p.id)
        home = w.city.buildings[npc.home]
        wp = w.city.buildings.get(npc.workplace or "")
        n = npc.needs
        mems = npc.memory.recall(w.clock.minutes, subject=p.id, k=5)
        lines = [
            f"{npc.name}, {npc.age} ans",
            f"{npc.job_title}" + (f", {wp.name}" if wp else ""),
            f"Habite : {home.name}",
            f"Personnalité : {', '.join(persona.trait_words(npc.traits))}",
            f"Aime : {', '.join(npc.interests)}",
            f"Rêve : {npc.goal}",
            "",
            f"En ce moment : {w.describe_activity(npc)}",
            f"Humeur : {npc.mood_word()}   |   Argent : {int(npc.money)} €",
            f"Faim {int(n['hunger'])}  Énergie {int(n['energy'])}  Social {int(n['social'])}  Loisirs {int(n['fun'])}",
            "",
            ("Vous : " + (f"{rel.label()} (opinion {int(rel.affinity)}, confiance {int(rel.trust)})" if rel else "inconnu")),
            f"Connaît votre prénom : {w.known_name(npc, p) or 'non'}",
            f"Souvenirs ({len(npc.memory.episodes)}) :",
        ]
        for m in mems:
            lines.append(f"- [{persona.ago(w.clock.minutes, m.t)}] {m.text[:140]}")
        lines.append("")
        lines.append(f"Simulation : niveau {npc.tier} ({['actif', 'proche', 'lointain'][npc.tier]})")
        self.hud.show_card("\n".join(lines))


def main() -> None:
    Game().run()
