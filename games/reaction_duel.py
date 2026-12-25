"""Reaction Duel - the screen is split in two; touch your target before your opponent does."""
import math
import random

import pygame

import config
from games.base import Game

WIN_ROUNDS = 5


class ReactionDuel(Game):
    key = "reaction_duel"
    title = "Reaction Duel"
    players = 2
    color = config.RED
    tagline = f"First to {WIN_ROUNDS} rounds. Be quick - and don't touch the red decoy!"
    instructions = ["Each player owns one half of the wall",
                    "Wait for the GO signal, then touch your green target",
                    "Touching the red decoy gives your opponent the point"]

    def reset(self):
        super().reset()
        self.phase = "wait"
        self.phase_t = random.uniform(1.5, 3.5)
        self.targets = [None, None]
        self.decoys = [None, None]
        self.msg = "WAIT FOR IT..."
        self.msg_col = config.YELLOW
        self.go_t = 0.0
        self.times = [[], []]
        self.last_ms = [0, 0]

    def scores_to_show(self):
        return self.scores[:2]

    def _new_round(self):
        W, H, s = self.W, self.H, config.SCALE
        u = random.uniform(0.2, 0.8)
        v = random.uniform(0.35, 0.85)
        R = 62 * s
        ys = v * H
        self.targets = [(W / 2 * u, ys), (W - W / 2 * u, ys)]
        self.decoys = [None, None]
        if random.random() < 0.55:
            for i in (0, 1):
                for _ in range(20):
                    dx = random.uniform(0.12, 0.88) * W / 2 + (W / 2 if i else 0)
                    dy = random.uniform(0.35, 0.88) * H
                    tx, ty = self.targets[i]
                    if math.hypot(dx - tx, dy - ty) > R * 3.2:
                        self.decoys[i] = (dx, dy)
                        break
        self.go_t = 0.0
        self.phase = "go"
        self.msg, self.msg_col = "GO!", config.GREEN
        self.audio.play("go")

    def _round_end(self, winner, reason, ms=None):
        if winner is not None:
            self.scores[winner] += 1
            self.audio.play("point")
            if ms is not None:
                self.times[winner].append(ms)
                self.last_ms[winner] = ms
            col = config.PLAYER_COLORS[winner]
            tx = self.W * (0.25 if winner == 0 else 0.75)
            self.fx.emit(tx, self.H * 0.5, 60, col, 500, life=0.9, size=5)
            self.msg, self.msg_col = reason, col
        else:
            self.msg, self.msg_col = reason, config.GREY
            self.audio.play("miss")
        self.phase, self.phase_t = "result", 1.6
        self.targets = [None, None]
        self.decoys = [None, None]
        if winner is not None and self.scores[winner] >= WIN_ROUNDS:
            self._finish_match(winner)

    def _finish_match(self, winner):
        avg = [int(sum(t) / len(t)) if t else 0 for t in self.times]
        self.finish(f"PLAYER {winner + 1} WINS!", [f"{self.scores[0]}  -  {self.scores[1]}",
                                                   f"avg reaction  P1 {avg[0]} ms   P2 {avg[1]} ms"])

    def update(self, dt):
        if self.phase in ("wait", "result"):
            self.phase_t -= dt
            if self.phase_t <= 0:
                if self.phase == "result":
                    self.phase, self.phase_t = "wait", random.uniform(1.5, 4.0)
                    self.msg, self.msg_col = "WAIT FOR IT...", config.YELLOW
                else:
                    self._new_round()
            return
        self.go_t += dt
        R = 62 * config.SCALE
        for p in self.input.active:
            for i in (0, 1):
                owner_ok = p.id == i or self.input.player_pointer(i) is None
                if not owner_ok:
                    continue
                t = self.targets[i]
                if t is not None and math.hypot(p.tip[0] - t[0], p.tip[1] - t[1]) < R:
                    self._round_end(i, f"PLAYER {i + 1}  {int(self.go_t * 1000)} ms", self.go_t * 1000)
                    return
                d = self.decoys[i]
                if d is not None and math.hypot(p.tip[0] - d[0], p.tip[1] - d[1]) < R * 0.85:
                    self._round_end(1 - i, f"PLAYER {i + 1} HIT THE DECOY!")
                    return
        if self.go_t > 3.0:
            self._round_end(None, "TOO SLOW - NO POINT")

    def on_time_up(self):
        a, b = self.scores[0], self.scores[1]
        if a == b:
            self.finish("DRAW!", [f"{a}  -  {b}"])
        else:
            self._finish_match(0 if a > b else 1)

    def draw(self, surf):
        W, H, s, t = self.W, self.H, config.SCALE, self.elapsed
        # zone tint + divider
        for i, col in enumerate(config.PLAYER_COLORS):
            x0 = 0 if i == 0 else W // 2
            self.r.glow(surf, (W * (0.25 if i == 0 else 0.75), H * 0.6), W * 0.3, tuple(int(c * 0.35) for c in col), 0.5)
            self.r.text(surf, f"PLAYER {i + 1}", 26, (int(W * (0.25 if i == 0 else 0.75)), int(H * 0.24)), col, glow=False)
        pygame.draw.line(surf, config.WHITE, (W // 2, int(H * 0.2)), (W // 2, H), max(2, int(5 * s)))
        self.r.glow(surf, (W // 2, H // 2), 260 * s, config.WHITE, 0.15)
        R = 62 * s
        pulse = 0.5 + 0.5 * math.sin(t * 14)
        for i in (0, 1):
            tg = self.targets[i]
            if tg is not None:
                self.r.glow(surf, tg, R * 2.4, config.GREEN, 0.6 + 0.3 * pulse)
                pygame.draw.circle(surf, config.GREEN, (int(tg[0]), int(tg[1])), int(R))
                pygame.draw.circle(surf, config.WHITE, (int(tg[0]), int(tg[1])), int(R * 0.45), max(2, int(5 * s)))
            d = self.decoys[i]
            if d is not None:
                self.r.glow(surf, d, R * 2.0, config.RED, 0.5)
                pygame.draw.circle(surf, config.RED, (int(d[0]), int(d[1])), int(R * 0.85))
                pygame.draw.line(surf, config.WHITE, (d[0] - R * 0.4, d[1] - R * 0.4), (d[0] + R * 0.4, d[1] + R * 0.4), max(3, int(7 * s)))
                pygame.draw.line(surf, config.WHITE, (d[0] + R * 0.4, d[1] - R * 0.4), (d[0] - R * 0.4, d[1] + R * 0.4), max(3, int(7 * s)))
        size = 84 if self.phase == "go" else 54
        self.r.text(surf, self.msg, size, (W // 2, int(H * 0.17)), self.msg_col)
        self.draw_effects(surf)
