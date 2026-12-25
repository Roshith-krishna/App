"""Memory Pads - watch the light-and-sound sequence, then repeat it. 1 player, or 2 taking turns."""
import math
import random

import pygame

import config
from games.base import Game
from vision.gestures import Dwell

PAD_COLS = [config.CYAN, config.MAGENTA, config.YELLOW, config.GREEN]
PAD_SEMI = [0, 4, 7, 12]
NAMES = ["CYAN", "MAGENTA", "YELLOW", "GREEN"]


class MemoryPads(Game):
    key = "memory_pads"
    title = "Memory Pads"
    players = 2
    badge = "1-2 PLAYERS"
    color = config.GREEN
    tagline = "Watch. Remember. Repeat."
    instructions = ["Watch the pads light up and listen to the notes",
                    "Repeat the sequence: hold your finger still on a pad, or pinch it",
                    "Two players take turns - the one who slips up loses"]

    def reset(self):
        super().reset()
        self.seq = [random.randrange(4) for _ in range(3)]
        self.state = "intro"
        self.st = 1.4
        self.show_i = 0
        self.idx = 0
        self.turn = 0
        self.two_player = False
        self.lit = -1
        self.lit_t = 0.0
        self.dwell = [Dwell(0.4) for _ in range(4)]
        self.cool_pad = -1
        self.cool_t = 0.0
        self.in_t = 0.0
        self.msg = "WATCH CAREFULLY"

    def scores_to_show(self):
        return self.scores[:2] if self.two_player else [self.scores[0]]

    def hud_lines(self):
        return [f"SEQUENCE LENGTH {len(self.seq)}"]

    def pad_pos(self, i):
        return self.W * (0.17 + 0.22 * i), self.H * 0.55, self.W * 0.092

    def _light(self, i, dur=0.45):
        self.lit, self.lit_t = i, dur
        self.audio.note(PAD_SEMI[i], 0.9)
        x, y, r = self.pad_pos(i)
        self.fx.emit(x, y, 18, PAD_COLS[i], 300, life=0.7, size=4)

    def _selector(self):
        act = self.input.active
        mine = [p for p in act if p.id == self.turn]
        if mine:
            return mine[0]
        return act[0] if len(act) == 1 else None

    def update(self, dt):
        if any(p.id == 1 for p in self.input.active):
            self.two_player = True
        self.lit_t = max(0.0, self.lit_t - dt)
        if self.lit_t <= 0:
            self.lit = -1
        self.st -= dt
        if self.state == "intro":
            if self.st <= 0:
                self.state, self.show_i, self.st = "show", 0, 0.2
                self.msg = "WATCH CAREFULLY"
        elif self.state == "show":
            if self.st <= 0:
                if self.show_i >= len(self.seq):
                    self.state, self.idx, self.in_t = "input", 0, 0.0
                    self.cool_pad = -1
                    who = f"PLAYER {self.turn + 1}, " if self.two_player else ""
                    self.msg = f"{who}YOUR TURN!"
                else:
                    self._light(self.seq[self.show_i], 0.5)
                    self.show_i += 1
                    self.st = max(0.4, 0.75 - 0.02 * len(self.seq))
        elif self.state == "input":
            self._input(dt)
        elif self.state == "cheer":
            if self.st <= 0:
                self.state, self.show_i, self.st = "show", 0, 0.5
                self.msg = "WATCH CAREFULLY"
        elif self.state == "fail":
            if self.st <= 0:
                self._end()

    def _input(self, dt):
        self.in_t += dt
        limit = 6 + 1.6 * len(self.seq)
        p = self._selector()
        hover = -1
        if p is not None:
            for i in range(4):
                x, y, r = self.pad_pos(i)
                if math.hypot(p.tip[0] - x, p.tip[1] - y) < r:
                    hover = i
        self.cool_t = max(0.0, self.cool_t - dt)
        if hover != self.cool_pad or self.cool_t <= 0:
            self.cool_pad = -1            # re-arm when the finger leaves, or after a short hold (repeated pads)
        fired = -1
        for i in range(4):
            ok = (i == hover and i != self.cool_pad and p is not None and p.source != "mouse"
                  and not p.lost and p.speed < 240 * config.SCALE)
            if self.dwell[i].update(ok, dt):
                fired = i
            if i == hover and i != self.cool_pad and p is not None and p.pinch_down:
                fired = i
        if fired >= 0:
            self.dwell[fired].reset()
            self.cool_pad = fired
            self.cool_t = 0.6
            self._press(fired)
        elif self.in_t > limit and self.state == "input":
            self._fail("TIME'S UP!")

    def _press(self, i):
        if i == self.seq[self.idx]:
            self._light(i, 0.3)
            self.idx += 1
            if self.idx >= len(self.seq):
                self.scores[self.turn] = len(self.seq)
                self.audio.play("point", 0.6)
                self.popups.add("PERFECT!", self.W / 2, self.H * 0.30, config.YELLOW, 60, 1.0)
                self.seq.append(random.randrange(4))
                if self.two_player:
                    self.turn = 1 - self.turn
                self.state, self.st = "cheer", 1.1
                self.msg = "NICE!"
        else:
            self._fail("WRONG PAD!")

    def _fail(self, text):
        self.audio.play("buzz")
        self.state, self.st = "fail", 1.4
        self.msg = text
        self.fx.emit(self.W / 2, self.H * 0.55, 40, config.RED, 420, life=0.9, size=5)

    def _end(self):
        if self.two_player:
            w = 1 - self.turn
            self.finish(f"PLAYER {w + 1} WINS!", [f"Player {self.turn + 1} slipped up at length {len(self.seq)}",
                                                  f"{self.scores[0]}  -  {self.scores[1]}"])
        else:
            n = max(0, len(self.seq) - 1)
            self.finish("GAME OVER", [f"You remembered {n} steps in a row" if n else "Try again!",
                                      f"Score: {self.scores[0]}"])

    def draw(self, surf):
        W, H, s, t = self.W, self.H, config.SCALE, self.elapsed
        col = {"fail": config.RED, "cheer": config.YELLOW}.get(self.state, config.WHITE)
        self.r.text(surf, self.msg, 54, (W // 2, int(H * 0.24)), col)
        if self.two_player:
            self.r.text(surf, f"P{self.turn + 1} TURN", 26, (W // 2, int(H * 0.31)),
                        config.PLAYER_COLORS[self.turn], glow=False)
        for i in range(4):
            x, y, r = self.pad_pos(i)
            c = PAD_COLS[i]
            on = i == self.lit
            self.r.glow(surf, (x, y), r * (2.6 if on else 1.7), c, 1.0 if on else 0.22)
            body = c if on else tuple(int(v * 0.30) for v in c)
            pygame.draw.circle(surf, body, (int(x), int(y)), int(r))
            pygame.draw.circle(surf, c, (int(x), int(y)), int(r), max(3, int(6 * s)))
            if self.dwell[i].progress > 0:
                self.r.progress_ring(surf, (x, y), r * 0.78, self.dwell[i].progress, config.WHITE, 8)
        # progress dots
        n = len(self.seq)
        gap = min(34 * s, W * 0.8 / max(n, 1))
        x0 = W / 2 - gap * (n - 1) / 2
        for k in range(n):
            done = self.state == "input" and k < self.idx
            pygame.draw.circle(surf, config.GREEN if done else (70, 70, 110), (int(x0 + k * gap), int(H * 0.86)),
                               max(4, int(9 * s)))
        self.draw_effects(surf)
