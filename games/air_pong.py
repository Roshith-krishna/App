"""Air Pong - two players, two paddles, one ball."""
import math
import random

import config
from games.base import Game

WIN_SCORE = 7


class AirPong(Game):
    key = "air_pong"
    title = "Air Pong"
    players = 2
    color = config.MAGENTA
    tagline = f"First to {WIN_SCORE} wins."
    instructions = ["Player 1 stands on the left, Player 2 on the right",
                    "Move your hand up and down to move your paddle",
                    "If a player is missing, the CPU takes over"]

    def reset(self):
        super().reset()
        H = self.H
        self.pad_y = [H / 2, H / 2]
        self.lost_t = [0.0, 0.0]
        self.cpu = [False, False]
        self.ball = [self.W / 2, H / 2, 0.0, 0.0]
        self.serve_t = 1.5
        self.serve_dir = random.choice([-1, 1])
        self.last_hit = None
        self.rallies = 0
        self.longest = 0
        self.trail = []

    def scores_to_show(self):
        return self.scores[:2]

    # ---------------------------------------------------------------- geometry
    @property
    def pad_h(self):
        return 0.24 * self.H

    @property
    def pad_x(self):
        return [0.05 * self.W, 0.95 * self.W]

    def _serve(self, direction):
        s = config.SCALE
        a = random.uniform(-0.45, 0.45)
        sp = 520 * s
        self.ball = [self.W / 2, self.H / 2, math.cos(a) * sp * direction, math.sin(a) * sp]
        self.rallies = 0
        self.trail.clear()

    def update(self, dt):
        H, W, s = self.H, self.W, config.SCALE
        bx, by, vx, vy = self.ball
        ph = self.pad_h
        for i in (0, 1):
            p = self.input.player_pointer(i)
            if p is not None:
                self.lost_t[i] = 0.0
                self.cpu[i] = False
                target = p.palm[1] if p.source != "mouse" else p.tip[1]
            else:
                self.lost_t[i] += dt
                if self.lost_t[i] > 1.5:
                    self.cpu[i] = True
                target = self.pad_y[i]
                if self.cpu[i] and self.serve_t <= 0 and ((vx < 0) if i == 0 else (vx > 0)):
                    target = by + math.sin(self.elapsed * 1.3) * ph * 0.25
                elif self.cpu[i]:
                    target = H / 2
            max_step = (900 * s if self.cpu[i] else 99999) * dt
            new = self.pad_y[i] + (target - self.pad_y[i]) * (1 - math.exp(-26 * dt))
            new = self.pad_y[i] + max(-max_step, min(max_step, new - self.pad_y[i]))
            self.pad_y[i] = min(max(new, ph / 2), H - ph / 2)
        if self.serve_t > 0:
            self.serve_t -= dt
            if self.serve_t <= 0:
                self._serve(self.serve_dir)
                self.audio.play("go", 0.5)
            return
        r = 16 * s
        nx, ny = bx + vx * dt, by + vy * dt
        if ny < r:
            ny, vy = r, abs(vy)
            self.audio.play("bounce", 0.5)
        elif ny > H - r:
            ny, vy = H - r, -abs(vy)
            self.audio.play("bounce", 0.5)
        pw = 18 * s
        for i in (0, 1):
            px = self.pad_x[i]
            edge = px + pw / 2 if i == 0 else px - pw / 2
            toward = (vx < 0) if i == 0 else (vx > 0)
            crossed = (bx - r >= edge and nx - r < edge) if i == 0 else (bx + r <= edge and nx + r > edge)
            if toward and crossed:
                t = (edge - (bx - r if i == 0 else bx + r)) / ((nx - bx) or 1e-6)
                hy = by + (ny - by) * t
                if abs(hy - self.pad_y[i]) < ph / 2 + r:
                    off = max(-1.0, min(1.0, (hy - self.pad_y[i]) / (ph / 2)))
                    sp = min(1500 * s, math.hypot(vx, vy) * 1.07 + 12 * s)
                    ang = off * 1.0
                    vx = math.cos(ang) * sp * (1 if i == 0 else -1)
                    vy = math.sin(ang) * sp
                    nx = edge + (r + 1) * (1 if i == 0 else -1)
                    self.rallies += 1
                    self.longest = max(self.longest, self.rallies)
                    self.audio.play("hit")
                    col = config.PLAYER_COLORS[i]
                    self.fx.emit(edge, hy, 18, col, 340, angle=0 if i == 0 else math.pi, spread=2.2, life=0.5, size=4)
        self.ball = [nx, ny, vx, vy]
        self.trail.append((nx, ny))
        if len(self.trail) > 12:
            del self.trail[0]
        if nx < -r * 2 or nx > W + r * 2:
            winner = 1 if nx < 0 else 0
            self.scores[winner] += 1
            self.audio.play("point")
            self.popups.add("POINT!", W * (0.3 if winner == 0 else 0.7), H * 0.45, config.PLAYER_COLORS[winner], 64)
            self.fx.emit(max(0, min(W, nx)), ny, 40, config.PLAYER_COLORS[winner], 450, life=0.8, size=5)
            self.serve_t = 1.4
            self.serve_dir = -1 if winner == 0 else 1
            self.ball = [W / 2, H / 2, 0.0, 0.0]
            self.trail.clear()
            if self.scores[winner] >= WIN_SCORE:
                self._end(winner)

    def _end(self, winner):
        self.finish(f"PLAYER {winner + 1} WINS!", [f"{self.scores[0]}  -  {self.scores[1]}",
                                                   f"Longest rally: {self.longest}"])

    def on_time_up(self):
        if self.scores[0] == self.scores[1]:
            self.finish("DRAW", [f"{self.scores[0]}  -  {self.scores[1]}"])
        else:
            self._end(0 if self.scores[0] > self.scores[1] else 1)

    def draw(self, surf):
        import pygame
        W, H, s = self.W, self.H, config.SCALE
        for y in range(0, H, int(36 * s)):
            pygame.draw.line(surf, (60, 50, 110), (W // 2, y), (W // 2, y + int(18 * s)), 3)
        ph, pw = self.pad_h, int(18 * s)
        for i in (0, 1):
            col = config.PLAYER_COLORS[i]
            rect = pygame.Rect(int(self.pad_x[i] - pw / 2), int(self.pad_y[i] - ph / 2), pw, int(ph))
            self.r.glow(surf, rect.center, ph * 0.9, col, 0.4)
            pygame.draw.rect(surf, col, rect, border_radius=8)
            label = "CPU" if self.cpu[i] else f"P{i + 1}"
            self.r.text(surf, label, 20, (rect.centerx + (60 * s if i == 0 else -60 * s), rect.centery), col, glow=False)
        for k, (tx, ty) in enumerate(self.trail):
            f = k / max(1, len(self.trail))
            pygame.draw.circle(surf, (int(200 * f), int(200 * f), int(255 * f)), (int(tx), int(ty)), max(2, int(14 * s * f)))
        bx, by = self.ball[0], self.ball[1]
        if self.serve_t <= 0 or int(self.elapsed * 6) % 2 == 0:
            self.r.glow(surf, (bx, by), 50 * s, config.WHITE, 0.7)
            pygame.draw.circle(surf, config.WHITE, (int(bx), int(by)), int(16 * s))
        if self.serve_t > 0:
            self.r.text(surf, "GET READY", 40, (W // 2, int(H * 0.62)), config.YELLOW)
        self.draw_effects(surf)
