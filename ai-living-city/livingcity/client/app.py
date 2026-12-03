"""Jeu principal (Panda3D)."""
from __future__ import annotations

import math
import os

from panda3d.core import (AmbientLight, AntialiasAttrib, DirectionalLight, Fog, Vec4, WindowProperties,
                          loadPrcFileData)

from ..config import GameConfig

loadPrcFileData("", """
window-title AI Living City
win-size 1280 720
framebuffer-multisample 1
multisamples 4
sync-video 1
textures-power-2 none
audio-library-name null
""")

from direct.showbase.ShowBase import ShowBase  # noqa: E402  (après la configuration)

from ..ai.dialogue import DialogueManager  # noqa: E402
from ..ai import persona  # noqa: E402
from ..sim.brain import ACTIVITY_LABELS  # noqa: E402
from ..sim.city import place_at  # noqa: E402
from ..sim.world import WorldSim  # noqa: E402
from .actors import CarView, HumanView  # noqa: E402
from .city_view import build_city  # noqa: E402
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
        self._setup_lights()

        self.player_view = HumanView(self.render, {"height": 1.78, "shirt": (0.95, 0.5, 0.1), "pants": (0.15, 0.2, 0.35),
                                                   "skin": (0.85, 0.68, 0.52), "hair": (0.15, 0.1, 0.07), "player": True})
        self.npc_views: dict[str, HumanView] = {}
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
        self.mode = "play"          # play | dialogue | menu
        self.talk_npc = None
        self.talk_lines: list[str] = []
        self.talk_close_at = None
        self.menu_building = None
        self.menu_options: list[tuple[str, str]] = []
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
        if self.cfg.shadows:
            self.sun.setShadowCaster(True, 2048, 2048)
            lens = self.sun.getLens()
            lens.setFilmSize(160, 160)
            lens.setNearFar(1, 400)
            self.render.setShaderAuto()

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
        b = 0.4 + 1.6 * night
        self.city_nodes["bulbs"].setColorScale(b, b, b * 0.9, 1)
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
        for i in range(1, 6):
            self.accept(str(i), self._menu_choice, [i - 1])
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
        elif self.mode == "menu":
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
        if self.player.vehicle:
            return
        if self.focus_npc is not None:
            self.start_dialogue(self.focus_npc)
        elif self.focus_building is not None:
            self.open_menu(self.focus_building)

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
        if self.mode != "menu" or i >= len(self.menu_options):
            return
        action = self.menu_options[i][0]
        msg = self.world.command(self.player.id, "building_action", building_id=self.menu_building.id, action=action)
        if msg:
            self.hud.notify(msg)
        self.close_menu()

    def close_menu(self) -> None:
        self.mode = "play"
        self.hud.hide_menu()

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
        self.hud.notify("Partie chargée.")

    # ================================================================== boucle
    def _update(self, task):
        dt = min(globalClock.getDt(), 0.1)  # noqa: F821 (builtin Panda3D)
        self._mouse_look()
        if self.player.vehicle:
            self._drive(dt)
        else:
            self._walk(dt)
        self.world.command(self.player.id, "move", pos=self.player.pos, heading=self.player.heading,
                           speed=self.car_speed if self.player.vehicle else self._walk_speed)
        if not self.paused:
            for _ in range(self.time_mult):
                self.world.update(dt)
        for ev in self.world.drain_events():
            if ev.kind in ("notify", "crime", "arrest", "mission"):
                self.hud.notify(ev.text)
            if ev.kind == "arrest":
                if self.mode == "dialogue":
                    self.end_dialogue()
                self.player_view.root.show()
                self.car_speed = 0.0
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
            self.talk_lines.append(f"{self.talk_npc.first} : {r.data.get('reply', '…')}")
            self.hud.set_dialogue_lines(self.talk_lines)
            if r.data.get("_ended"):
                self.talk_close_at = self.world.real_time + 3.0
        if self.mode == "dialogue" and self.talk_npc is not None:
            gone = self.talk_npc.talking_to != self.player.id or math.dist(self.talk_npc.pos, self.player.pos) > 6
            if gone and self.talk_close_at is None:
                self.talk_close_at = self.world.real_time + 1.5
            if self.talk_close_at is not None and self.world.real_time >= self.talk_close_at:
                self.end_dialogue()

    def _find_focus(self) -> None:
        p = self.player
        self.focus_npc = self.focus_building = self.focus_car = None
        prompt = ""
        if self.mode == "play":
            if p.vehicle:
                prompt = "[F] Descendre   |   ZQSD : conduire   |   Espace : freiner"
            else:
                best = None
                for npc in self.world.active:
                    if npc.inside:
                        continue
                    d = math.dist(npc.pos, p.pos)
                    if d < 2.6 and (best is None or d < best[0]):
                        best = (d, npc)
                if best:
                    npc = best[1]
                    self.focus_npc = npc
                    known = self.world.relations.get(npc.id, p.id)
                    who = npc.first if known and known.familiarity > 5 else "cette personne"
                    prompt = f"[E] Parler à {who}   |   [Tab] Observer"
                else:
                    for b in self.world.city.buildings.values():
                        if b.kind in ("home", "apartment", "park", "office"):
                            continue
                        if math.dist(b.door, p.pos) < 3.2:
                            self.focus_building = b
                            prompt = f"[E] Entrer {place_at(b.name)}"
                            break
                car = self.world.traffic.nearest_car(p.pos, 3.6)
                if car and car.driver in ("ai", None):
                    self.focus_car = car
                    extra = "voler la voiture (crime)" if car.driver == "ai" else "monter dans la voiture garée"
                    prompt = (prompt + "   |   " if prompt else "") + f"[F] {extra}"
        self.hud.prompt.setText(prompt)

    def _sync_views(self, dt: float) -> None:
        p = self.player
        w = self.world
        # joueur
        self.player_view.root.setPos(p.pos[0], p.pos[1], 0.15)
        self.player_view.root.setH(math.degrees(p.heading) + 90)
        self.player_view.animate(dt, self._walk_speed, talking=self.mode == "dialogue")
        if self.player_view.arms[1].getP() < -60:
            self.player_view.arms[1].setP(self.player_view.arms[1].getP() * 0.9)
        # PNJ visibles : uniquement le niveau « actif », hors bâtiments
        visible = {n.id: n for n in w.active if not n.inside}
        for nid in list(self.npc_views):
            if nid not in visible:
                self.npc_views.pop(nid).destroy()
        for nid, npc in visible.items():
            view = self.npc_views.get(nid)
            if view is None:
                view = HumanView(self.render, npc.appearance, npc.name)
                self.npc_views[nid] = view
            view.root.setPos(npc.pos[0], npc.pos[1], 0.15 if not w.city.on_road(npc.pos) else 0.0)
            target_h = math.degrees(npc.heading) + 90
            cur = view.root.getH()
            diff = (target_h - cur + 180) % 360 - 180
            view.root.setH(cur + diff * min(1.0, dt * 10))
            speed = (4.2 if npc.chase or npc.fleeing_until > w.real_time else npc.speed) if npc.moving else 0.0
            view.animate(dt, speed, talking=npc.talking_to is not None or npc.bubble_until > w.real_time)
            if npc.injured_until > w.clock.minutes:
                view.body.setR(80)
                view.body.setZ(0.3)
            else:
                view.body.setR(0)
            d = math.dist(npc.pos, p.pos)
            if d < 10:
                label = f"{npc.first} ({ACTIVITY_LABELS.get(npc.activity, '')})"
                if npc.chase:
                    label = f"Agent {npc.last}"
                view.set_label(label)
            else:
                view.set_label(None)
            view.set_bubble(npc.bubble if npc.bubble_until > w.real_time and d < 30 else "")
        # voitures
        for cid, car in w.traffic.cars.items():
            near = math.dist(car.pos, p.pos) < 260
            view = self.car_views.get(cid)
            if near and view is None:
                view = CarView(self.render, car.color, police=car.police)
                self.car_views[cid] = view
            elif not near and view is not None:
                self.car_views.pop(cid).destroy()
                continue
            if view:
                view.set(car.pos[0], car.pos[1], car.heading)
        # repère
        if p.waypoint:
            self.beam.show()
            self.beam.setPos(p.waypoint[0], p.waypoint[1], 0)
        else:
            self.beam.hide()

    def _camera(self) -> None:
        p = self.player
        if p.vehicle and self.mode == "play" and abs(self.car_speed) > 2 and not self.keys.get("brake"):
            want = math.degrees(p.heading) - 90
            diff = (want - self.cam_yaw + 180) % 360 - 180
            self.cam_yaw += diff * 0.05
        yaw = math.radians(self.cam_yaw + 90)
        pitch = math.radians(self.cam_pitch)
        d = self.cam_dist
        tx, ty, tz = p.pos[0], p.pos[1], 1.6 if not p.vehicle else 1.8
        if self.mode == "dialogue" and self.talk_npc is not None:
            n = self.talk_npc
            tx, ty = (p.pos[0] + n.pos[0]) / 2, (p.pos[1] + n.pos[1]) / 2
            d = 4.0
        cx = tx - math.cos(yaw) * math.cos(pitch) * d
        cy = ty - math.sin(yaw) * math.cos(pitch) * d
        cz = max(0.6, tz - math.sin(pitch) * d)
        # la caméra ne traverse pas les murs : on la rapproche si besoin
        for k in range(12):
            if not any(x0 < cx < x1 and y0 < cy < y1 and cz < h for (x0, y0, x1, y1), h in self._solid_h()):
                break
            d *= 0.8
            cx = tx - math.cos(yaw) * math.cos(pitch) * d
            cy = ty - math.sin(yaw) * math.cos(pitch) * d
        self.camera.setPos(cx, cy, cz)
        self.camera.lookAt(tx, ty, tz)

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
