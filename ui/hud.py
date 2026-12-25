"""In-game HUD: scores, timer and the pause / restart / menu dwell buttons."""
import math

import pygame

import config
from engine.renderer import S
from ui.widgets import Button


class HUD:
    def __init__(self, ctx):
        self.ctx = ctx
        self.r = ctx.renderer
        self._layout_w = None
        self.buttons = {}

    def _layout(self):
        W = config.W
        if self._layout_w == W:
            return
        self._layout_w = W
        bw, bh, gap, y = S(130), S(38), S(10), S(92)
        x0 = W // 2 - (3 * bw + 2 * gap) // 2
        spec = [("pause", "PAUSE", config.YELLOW), ("restart", "RESTART", config.CYAN),
                ("menu", "MENU", config.MAGENTA)]
        self.buttons = {}
        for i, (k, label, col) in enumerate(spec):
            self.buttons[k] = Button(label, (x0 + i * (bw + gap), y, bw, bh), col,
                                     allow_pinch=False, size=20, dwell=0.9)

    def update(self, dt):
        """Returns 'pause' | 'restart' | 'menu' | None."""
        self._layout()
        pointers = self.ctx.input.active
        for k, b in self.buttons.items():
            if b.update(pointers, dt):
                return k
        return None

    def draw(self, surf, game, t):
        self._layout()
        r, W = self.r, config.W
        # A compact information strip keeps controls consistent across games.
        pygame.draw.line(surf, (43, 52, 60), (S(28), S(85)), (W - S(28), S(85)), 1)
        # --- timer
        if game.duration:
            left = max(0.0, game.time_left)
            col = config.WHITE
            if left < 10:
                pulse = 0.5 + 0.5 * math.sin(t * 8)
                col = (255, int(70 + 150 * pulse), int(80 + 120 * pulse))
            r.text(surf, f"{int(math.ceil(left))}", 66, (W // 2, S(44)), col)
        # --- scores
        scores = game.scores_to_show()
        if scores:
            if len(scores) == 1:
                r.text(surf, game.score_label, 20, (S(40), S(20)), config.GREY, "left", glow=False)
                r.text(surf, f"{scores[0]}", 62, (S(40), S(58)), config.CYAN, "left")
            else:
                r.text(surf, "P1", 22, (S(40), S(20)), config.CYAN, "left", glow=False)
                r.text(surf, f"{scores[0]}", 62, (S(40), S(58)), config.CYAN, "left")
                r.text(surf, "P2", 22, (W - S(40), S(20)), config.MAGENTA, "right", glow=False)
                r.text(surf, f"{scores[1]}", 62, (W - S(40), S(58)), config.MAGENTA, "right")
        for i, line in enumerate(game.hud_lines()):
            r.text(surf, line, 24, (S(40), S(104) + i * S(28)), config.WHITE, "left", glow=False)
        for b in self.buttons.values():
            b.draw(surf, r)
