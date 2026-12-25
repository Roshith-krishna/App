"""Scene/state machine: menu -> instructions -> countdown -> playing <-> paused -> results -> menu."""
import math
import traceback

import pygame

import config
from engine.renderer import S
from ui.calibration_screen import CalibrationScreen
from ui.shadow_calibration import ShadowCalibrationScreen
from ui.hud import HUD
from ui.menu import Menu, draw_icon
from ui.widgets import Button


def load_game_classes():
    from games.fruit_ninja import FruitNinja
    from games.air_piano import AirPiano
    from games.particle_magic import ParticleMagic
    from games.ball_defender import BallDefender
    from games.air_pong import AirPong
    from games.tic_tac_toe import TicTacToe
    from games.whack_a_mole import WhackAMole
    from games.reaction_duel import ReactionDuel
    from games.rhythm_wall import RhythmWall
    from games.memory_pads import MemoryPads
    return [FruitNinja, AirPiano, ParticleMagic, BallDefender, RhythmWall,
            AirPong, TicTacToe, WhackAMole, ReactionDuel, MemoryPads]


def load_scene_classes():
    from games.butterflies import Butterflies
    from games.neon_pond import NeonPond
    from games.physics_rain import PhysicsRain
    from games.dandelion import Dandelion
    from games.led import ConcertLedWall
    from games.ascii import AsciiMirror
    return [Butterflies, NeonPond, PhysicsRain, Dandelion,ConcertLedWall,AsciiMirror]


class GameManager:
    def __init__(self, ctx, game_classes=None):
        self.ctx = ctx
        self.r = ctx.renderer
        games = game_classes or load_game_classes()
        scenes = load_scene_classes() if game_classes is None else []
        self.classes = games + scenes
        self.menu = Menu(ctx, self.classes, len(games))
        self.hud = HUD(ctx)
        self.calib_screen = CalibrationScreen(ctx)
        self.game = None
        self.game_index = 0
        self.state = "menu"
        self.state_t = 0.0
        self.fade = 1.0
        self.error_text = ""
        self.request_quit = False
        self.request_windowed = False
        self.t = 0.0
        self._fade_surf = None
        self._buttons = {}
        self._btn_w = None
        self._countdown_last = None

    # ------------------------------------------------------------ transitions
    def set_state(self, state):
        self.state = state
        self.state_t = 0.0
        self.fade = 1.0
        self._buttons = {}
        self._btn_w = None
        if state in ("menu", "results"):
            self.ctx.audio.stop_all()

    def _close_game(self):
        if self.game is not None:
            try:
                self.game.close()
            except Exception:
                pass

    def go_menu(self):
        self._close_game()
        self.game = None
        self.set_state("menu")

    def start_game(self, index):
        try:
            self._close_game()
            self.game_index = index
            self.game = self.classes[index](self.ctx)
            self.set_state("instructions")
        except Exception:
            self._fail("could not start game")

    def restart(self):
        if self.game is None:
            return
        try:
            self.game.reset()
            self.set_state("countdown")
        except Exception:
            self._fail("restart failed")

    def open_calibration(self):
        if self.ctx.input.mode == "shadow" and self.ctx.sensor is not None:
            self.calib_screen = ShadowCalibrationScreen(self.ctx)     # automatic, nothing to touch
        else:
            self.calib_screen = CalibrationScreen(self.ctx)           # fingertip calibration
            self.calib_screen.reset()
        self.set_state("calibration")

    def _fail(self, what):
        log = traceback.format_exc()
        print(f"[error] {what}:\n{log}")
        try:
            with open("spatial_arcade.log", "a") as fh:
                fh.write(f"{what}\n{log}\n")
        except OSError:
            pass
        self.error_text = f"Oops - {what}. Returning to the menu."
        self.game = None
        self.set_state("error")

    # ----------------------------------------------------------------- events
    def handle_event(self, ev):
        if ev.type != pygame.KEYDOWN:
            if self.state == "playing" and self.game:
                self._safe(lambda: self.game.handle_event(ev), "game event")
            return
        k = ev.key
        st = self.state
        if st == "calibration":
            self.calib_screen.handle_event(ev)
            return
        if k == pygame.K_ESCAPE and st in ("playing", "paused") and self.game and self.game.scene:
            self.go_menu()
            self.request_windowed = True
            return
        if k == pygame.K_c and st in ("menu", "instructions", "paused"):
            self.open_calibration()
        elif k == pygame.K_ESCAPE:
            if st == "menu":
                self.request_quit = True
            elif st == "playing":
                self.set_state("paused")
            elif st == "paused":
                self.set_state("playing")
            else:
                self.go_menu()
        elif k == pygame.K_m and st != "menu":
            self.go_menu()
        elif k == pygame.K_r and self.game and st in ("playing", "paused", "results", "instructions"):
            self.restart()
        elif k == pygame.K_p and st in ("playing", "paused"):
            self.set_state("paused" if st == "playing" else "playing")
        elif k in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER) and st == "instructions":
            self.set_state("countdown")
        elif st == "menu":
            act = self.menu.handle_event(ev)
            if act:
                self._do_menu(act)
        elif st == "playing" and self.game:
            self._safe(lambda: self.game.handle_event(ev), "game event")

    def _do_menu(self, act):
        if act[0] == "play":
            self.start_game(act[1])
        elif act[0] == "calibrate":
            self.open_calibration()
        elif act[0] == "mode":
            self.toggle_mode()

    def _mode_ok(self, mode):
        pl = self.ctx.pipeline
        if mode == "mouse":
            return True
        if pl is None:
            return False
        if mode == "shadow":
            return self.ctx.sensor is not None
        return bool(getattr(pl, "has_tracker", True))          # 'camera' = MediaPipe hand tracking

    def set_input_mode(self, mode):
        inp, pl = self.ctx.input, self.ctx.pipeline
        inp.set_mode(mode)
        if pl is not None:
            pl.track = (mode == "camera")                       # skip MediaPipe when not needed
            pl.set_want_frame(mode == "shadow", "shadow")
        if mode == "shadow" and self.ctx.sensor is not None and not self.ctx.sensor.ready:
            self.menu.show_notice("Shadow mode needs calibration - press C (takes ~10 s, keep clear of the camera)")

    def toggle_mode(self):
        order = ["shadow", "camera", "mouse"]
        cur = order.index(self.ctx.input.mode) if self.ctx.input.mode in order else 0
        for k in range(1, len(order) + 1):
            nxt = order[(cur + k) % len(order)]
            if self._mode_ok(nxt):
                self.set_input_mode(nxt)
                return
        pl = self.ctx.pipeline
        self.menu.show_notice(getattr(pl, "tracker_error", "") or "No other input mode available")

    def _safe(self, fn, what):
        try:
            return fn()
        except Exception:
            self._fail(what)

    # ----------------------------------------------------------------- update
    def update(self, dt):
        self.t += dt
        self.state_t += dt
        self.fade = max(0.0, self.fade - dt * 3.0)
        st = self.state
        ptrs = self.ctx.input.active
        if st == "menu":
            act = self.menu.update(dt)
            if act:
                self._do_menu(act)
        elif st == "calibration":
            self.calib_screen.update(dt)
            if self.calib_screen.done:
                if self.ctx.pipeline is not None:
                    self.ctx.pipeline.set_roi(self.ctx.calib.camera_roi())
                self.menu.show_notice("Calibration saved")
                self.go_menu()
            elif self.calib_screen.cancelled:
                self.go_menu()
        elif st == "instructions":
            btns = self._btns(("start", "START", config.GREEN, 0), ("back", "BACK", config.MAGENTA, 1))
            if btns["start"].update(ptrs, dt) or self.state_t >= config.INSTRUCTION_TIME:
                self.set_state("countdown")
            elif btns["back"].update(ptrs, dt):
                self.go_menu()
        elif st == "countdown":
            n = 3 - int(self.state_t)
            if n != self._countdown_last and n > 0:
                self.ctx.audio.play("tick")
            self._countdown_last = n
            if self.state_t >= 3.0:
                self.ctx.audio.play("go")
                self.game.reset()
                self.set_state("playing")
        elif st == "playing":
            act = None if self.game and self.game.scene else self.hud.update(dt)
            if act == "pause":
                self.set_state("paused")
            elif act == "restart":
                self.restart()
            elif act == "menu":
                self.go_menu()
            elif self.game is not None:
                self._safe(lambda: self.game.tick(dt), "game update")
                if self.game is not None and self.game.finished:
                    self._close_game()
                    self.ctx.audio.play("win")
                    self.set_state("results")
        elif st == "paused":
            btns = self._btns(("resume", "RESUME", config.GREEN, 0), ("restart", "RESTART", config.CYAN, 1),
                              ("menu", "MENU", config.MAGENTA, 2), big=True)
            if btns["resume"].update(ptrs, dt):
                self.set_state("playing")
            elif btns["restart"].update(ptrs, dt):
                self.restart()
            elif btns["menu"].update(ptrs, dt):
                self.go_menu()
        elif st == "results":
            btns = self._btns(("again", "PLAY AGAIN", config.GREEN, 0), ("menu", "MENU", config.MAGENTA, 1))
            if btns["again"].update(ptrs, dt):
                self.restart()
            elif btns["menu"].update(ptrs, dt) or self.state_t >= config.RESULT_TIME:
                self.go_menu()
            elif self.game is not None:
                self.game.fx.update(dt)
                self.game.popups.update(dt)
        elif st == "error":
            if self.state_t > 3.0:
                self.go_menu()

    # ------------------------------------------------------------------- draw
    def _btns(self, *specs, big=False):
        if self._btn_w != config.W or not self._buttons:
            self._btn_w = config.W
            W, H = config.W, config.H
            n = len(specs)
            bw, bh = (S(300), S(90)) if big else (S(260), S(70))
            gap = S(30)
            total = n * bw + (n - 1) * gap
            x0 = W // 2 - total // 2
            y = H // 2 + S(30) if big else H - S(120)
            self._buttons = {}
            for key, label, col, i in specs:
                self._buttons[key] = Button(label, (x0 + i * (bw + gap), y, bw, bh), col, size=32 if big else 28)
        return self._buttons

    def draw(self, surf, dt):
        r, W, H = self.r, config.W, config.H
        r.background(surf, dt, 1.0 if self.state == "menu" else 0.6)
        st = self.state
        try:
            if st == "menu":
                self.menu.draw(surf)
            elif st == "calibration":
                self.calib_screen.draw(surf)
            elif st == "instructions":
                self._draw_instructions(surf)
            elif st == "countdown":
                self._draw_countdown(surf)
            elif st in ("playing", "paused"):
                self.game.draw(surf)
                if self.game.scene:
                    r.text(surf, "ESC  Exit", 16, (W - S(28), S(25)), (160, 174, 183), "right", glow=False)
                else:
                    self.hud.draw(surf, self.game, self.t)
                if st == "paused":
                    self._dim(surf, 170)
                    r.text(surf, "Session paused", 52, (W // 2, H // 2 - S(90)), (235, 239, 242), glow=False)
                    for b in self._buttons.values():
                        b.draw(surf, r)
            elif st == "results":
                self._draw_results(surf)
            elif st == "error":
                r.text(surf, self.error_text, 36, (W // 2, H // 2), config.YELLOW)
        except Exception:
            if st in ("playing", "paused", "countdown", "instructions", "results"):
                self._fail("rendering failed")
            else:
                raise
        calibrating = st == "calibration" and self.ctx.input.mode == "shadow"
        if not calibrating:
            for p in self.ctx.input.all:                # fingertip cursors always on top
                r.cursor(surf, p)
        if self.fade > 0 and not calibrating:
            self._fade_overlay(surf, self.fade)
        wash = config.SHADOW_WASH
        if wash > 0 and self.ctx.input.mode == "shadow" and not calibrating:
            surf.fill((wash, wash, wash), special_flags=pygame.BLEND_ADD)   # light so dark scenes can be sensed

    def _dim(self, surf, alpha):
        if self._fade_surf is None or self._fade_surf.get_size() != (config.W, config.H):
            self._fade_surf = pygame.Surface((config.W, config.H))
            self._fade_surf.fill((0, 0, 0))
        self._fade_surf.set_alpha(int(alpha))
        surf.blit(self._fade_surf, (0, 0))

    def _fade_overlay(self, surf, f):
        self._dim(surf, 255 * min(1.0, f))

    def _draw_instructions(self, surf):
        r, W, H, g = self.r, config.W, config.H, self.game
        ink, muted, accent = (235, 239, 242), (145, 159, 169), (122, 205, 191)
        r.text(surf, "SESSION BRIEF", 17, (W // 2, S(56)), accent, glow=False)
        r.text(surf, g.title, 52, (W // 2, S(112)), ink, glow=False)
        r.text(surf, g.tagline, 24, (W // 2, S(168)), muted, glow=False)
        box = pygame.Rect(W // 2 - S(390), S(210), S(780), S(280))
        pygame.draw.rect(surf, (17, 22, 27), box, border_radius=14)
        pygame.draw.rect(surf, (42, 51, 59), box, 1, border_radius=14)
        for i, line in enumerate(g.instructions):
            r.text(surf, f"{i + 1:02d}", 18, (box.x + S(24), S(250) + i * S(64)), accent, "left", glow=False)
            r.text(surf, line, 22, (box.x + S(72), S(250) + i * S(64)), ink, "left", glow=False)
        left = max(0, config.INSTRUCTION_TIME - self.state_t)
        r.text(surf, f"Starting in {int(math.ceil(left))}", 18, (W // 2, H - S(150)), muted, glow=False)
        for b in self._buttons.values():
            b.draw(surf, r)

    def _draw_countdown(self, surf):
        r, W, H = self.r, config.W, config.H
        n = 3 - int(self.state_t)
        frac = self.state_t - int(self.state_t)
        size = 220 - int(60 * frac)
        r.text(surf, str(max(n, 1)), size, (W // 2, H // 2), (235, 239, 242), glow=False)
        r.text(surf, self.game.title, 36, (W // 2, H // 2 - S(190)), (122, 205, 191), glow=False)
        r.text(surf, "GET READY", 30, (W // 2, H // 2 + S(170)), config.WHITE, glow=False)

    def _draw_results(self, surf):
        r, W, H, g = self.r, config.W, config.H, self.game
        g.draw(surf)
        self._dim(surf, 190)
        g.draw_effects(surf)
        r.text(surf, g.result_title, 52, (W // 2, H // 2 - S(150)), (235, 239, 242), glow=False)
        for i, line in enumerate(g.result_lines):
            r.text(surf, line, 28, (W // 2, H // 2 - S(50) + i * S(52)), (215, 224, 230), glow=False)
        left = max(0, config.RESULT_TIME - self.state_t)
        r.text(surf, f"back to menu in {int(math.ceil(left))}", 22, (W // 2, H - S(150)), config.GREY, glow=False)
        for b in self._buttons.values():
            b.draw(surf, r)
