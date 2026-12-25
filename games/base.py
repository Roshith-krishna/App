"""Base class every game derives from."""
import config
from engine.effects import ParticleBurst, Popups


class Game:
    key = "game"
    title = "Game"
    players = 1                     # 1 or 2 (shown on the menu / instructions)
    color = config.CYAN
    tagline = ""
    instructions = []
    score_label = "SCORE"
    badge = None                    # overrides the "1 PLAYER" tile text
    scene = False                   # True for interactive-art scenes (no scoring)

    def __init__(self, ctx):
        self.ctx = ctx
        self.r = ctx.renderer
        self.audio = ctx.audio
        self.input = ctx.input
        self.fx = ParticleBurst()
        self.popups = Popups(self.r)
        self.duration = config.GAME_DURATIONS.get(self.key)
        self.reset()

    # ----------------------------------------------------------- properties
    @property
    def W(self):
        return config.W

    @property
    def H(self):
        return config.H

    @property
    def time_left(self):
        return (self.duration - self.elapsed) if self.duration else 0.0

    # ------------------------------------------------------------ lifecycle
    def reset(self):
        self.scores = [0, 0]
        self.elapsed = 0.0
        self.finished = False
        self.result_title = "GAME OVER"
        self.result_lines = []
        self.paused = False
        self.fx.clear()
        self.popups.clear()

    def finish(self, title=None, lines=None):
        if self.finished:
            return
        self.finished = True
        if title:
            self.result_title = title
        if lines is not None:
            self.result_lines = lines

    def tick(self, dt):
        """Advance one frame (called by the manager only while playing)."""
        self.elapsed += dt
        self.update(dt)
        self.fx.update(dt)
        self.popups.update(dt)
        if self.duration and self.elapsed >= self.duration and not self.finished:
            self.on_time_up()

    def on_time_up(self):
        self.finish("TIME UP", [f"Score: {self.scores[0]}"])

    # ---------------------------------------------------------------- hooks
    def update(self, dt):
        raise NotImplementedError

    def draw(self, surf):
        raise NotImplementedError

    def handle_event(self, ev):
        pass

    def close(self):
        """Called when the game is left (menu/restart/results). Release resources here."""

    @staticmethod
    def is_open(p):
        """True for an open hand (all four fingers extended) or an un-clicked mouse."""
        if p.source == "mouse":
            return not p.pinching
        if p.source == "shadow":        # occlusion blobs carry no finger info: any hand-sized blob counts
            return True
        return all(p.extended)

    def scores_to_show(self):
        return [self.scores[0]]

    def hud_lines(self):
        return []

    # --------------------------------------------------------------- helpers
    def draw_effects(self, surf):
        self.fx.draw(surf)
        self.popups.draw(surf)

    def hand_pointers(self):
        return self.input.active
