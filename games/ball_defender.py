"""Ball Defender - use your palms as shields and bounce the incoming balls away."""
import math
import random

import numpy as np

import config
from games.base import Game


class Ball:
    __slots__ = ("x", "y", "vx", "vy", "r", "blocked", "hits", "ttl", "trail", "dead")

    def __init__(self, x, y, vx, vy, r):
        self.x, self.y, self.vx, self.vy, self.r = x, y, vx, vy, r
        self.blocked = False
        self.hits = 0
        self.ttl = 0.0
        self.trail = []
        self.dead = False


class BallDefender(Game):
    key = "ball_defender"
    title = "Ball Defender"
    players = 1
    color = config.YELLOW
    tagline = "Don't let a single ball reach the bottom!"
    instructions = ["Your open palms are shields",
                    "Bounce every ball back up - hand speed adds power",
                    "Missed balls cost points. Both hands work!"]

    def reset(self):
        super().reset()
        self.balls = []
        self.spawn_t = 1.0
        self.blocks = 0
        self.misses = 0
        self.juggles = 0
        self.alarm = 0.0

    def hud_lines(self):
        return [f"BLOCKED {self.blocks}   MISSED {self.misses}"]

    def _spawn(self):
        W, s = self.W, config.SCALE
        r = random.uniform(24, 34) * s
        x = random.uniform(0.1, 0.9) * W
        tx = random.uniform(0.1, 0.9) * W
        sp = (300 + self.elapsed * 5) * s * random.uniform(0.85, 1.2)
        ang = math.atan2(self.H * 0.9, tx - x)
        self.balls.append(Ball(x, -r, math.cos(ang) * sp, math.sin(ang) * sp, r))

    def update(self, dt):
        W, H, s = self.W, self.H, config.SCALE
        self.spawn_t -= dt
        live = sum(1 for b in self.balls if not b.blocked)
        if self.spawn_t <= 0 and live < 3 + int(self.elapsed / 12):
            self._spawn()
            self.spawn_t = max(0.5, 1.5 - self.elapsed * 0.017)
        elif self.spawn_t <= 0:
            self.spawn_t = 0.25
        self.alarm = max(0.0, self.alarm - dt * 2)
        blockers = [(p.palm, p.palm_vel, 78 * s, p) for p in self.input.all]
        vmax = 1700 * s
        for b in self.balls:
            b.x += b.vx * dt
            b.y += b.vy * dt
            b.trail.append((b.x, b.y))
            if len(b.trail) > 9:
                del b.trail[0]
            if b.x < b.r:
                b.x, b.vx = b.r, abs(b.vx)
                self.audio.play("bounce", 0.4)
            elif b.x > W - b.r:
                b.x, b.vx = W - b.r, -abs(b.vx)
                self.audio.play("bounce", 0.4)
            if b.blocked:
                b.ttl -= dt
                if b.y < b.r and b.vy < 0:
                    b.y, b.vy = b.r, abs(b.vy)
                if b.ttl <= 0 or b.y > H + 80 * s:
                    b.dead = True
            elif b.y > H + b.r:
                b.dead = True
                self.misses += 1
                self.scores[0] = max(0, self.scores[0] - 5)
                self.alarm = 1.0
                self.audio.play("miss")
                self.popups.add("MISS -5", b.x, H - 60 * s, config.RED, 48)
            # blockers
            for c, v, rad, p in blockers:
                dx, dy = b.x - c[0], b.y - c[1]
                dist = math.hypot(dx, dy)
                if dist < rad + b.r:
                    if dist < 1e-3:
                        nx, ny = 0.0, -1.0
                    else:
                        nx, ny = dx / dist, dy / dist
                    rvx, rvy = b.vx - v[0], b.vy - v[1]
                    vn = rvx * nx + rvy * ny
                    if vn < 0:
                        rvx -= 2 * vn * nx
                        rvy -= 2 * vn * ny
                        b.vx, b.vy = rvx + v[0] * 0.5, rvy + v[1] * 0.5
                        sp = math.hypot(b.vx, b.vy)
                        if sp > vmax:
                            b.vx, b.vy = b.vx / sp * vmax, b.vy / sp * vmax
                        elif sp < 420 * s:
                            b.vx, b.vy = b.vx / max(sp, 1) * 420 * s, b.vy / max(sp, 1) * 420 * s
                        self._block(b, p, sp)
                    b.x = c[0] + nx * (rad + b.r + 1)
                    b.y = c[1] + ny * (rad + b.r + 1)
        self._collide_balls()
        self.balls = [b for b in self.balls if not b.dead]

    def _block(self, b, p, speed):
        s = config.SCALE
        b.hits += 1
        b.ttl = 5.0
        if not b.blocked:
            b.blocked = True
            self.blocks += 1
            self.scores[0] += 10
            self.popups.add("+10", b.x, b.y - 40 * s, config.GREEN, 44)
        else:
            self.juggles += 1
            self.scores[0] += 3
            self.popups.add("+3", b.x, b.y - 40 * s, config.CYAN, 34)
        self.audio.play("hit", min(1.0, 0.4 + speed / (1500 * s)))
        self.fx.emit(b.x, b.y, 16, p.color, 300, life=0.5, size=4)

    def _collide_balls(self):
        bs = self.balls
        for i in range(len(bs)):
            for j in range(i + 1, len(bs)):
                a, c = bs[i], bs[j]
                dx, dy = c.x - a.x, c.y - a.y
                d = math.hypot(dx, dy)
                m = a.r + c.r
                if 0 < d < m:
                    nx, ny = dx / d, dy / d
                    rel = (a.vx - c.vx) * nx + (a.vy - c.vy) * ny
                    if rel > 0:
                        a.vx -= rel * nx
                        a.vy -= rel * ny
                        c.vx += rel * nx
                        c.vy += rel * ny
                    push = (m - d) / 2 + 0.5
                    a.x -= nx * push
                    a.y -= ny * push
                    c.x += nx * push
                    c.y += ny * push

    def draw(self, surf):
        W, H, s = self.W, self.H, config.SCALE
        import pygame
        # danger line
        a = 0.4 + 0.6 * self.alarm
        pygame.draw.line(surf, (int(255 * a), int(60 * a), int(80 * a)), (0, H - 4), (W, H - 4), max(2, int(6 * s)))
        for b in self.balls:
            col = config.CYAN if b.blocked else config.YELLOW
            for i, (tx, ty) in enumerate(b.trail):
                f = i / max(1, len(b.trail))
                pygame.draw.circle(surf, tuple(int(c * f * 0.5) for c in col), (int(tx), int(ty)), max(2, int(b.r * f * 0.8)))
            self.r.glow(surf, (b.x, b.y), b.r * 2.6, col, 0.7)
            pygame.draw.circle(surf, col, (int(b.x), int(b.y)), int(b.r))
            pygame.draw.circle(surf, (255, 255, 255), (int(b.x - b.r * 0.3), int(b.y - b.r * 0.3)), max(2, int(b.r * 0.25)))
        for p in self.input.all:
            self.r.neon_circle(surf, p.palm, 78 * s, p.color, 5)
            self.r.glow(surf, p.palm, 110 * s, p.color, 0.25)
        self.draw_effects(surf)

    def on_time_up(self):
        self.finish("TIME UP", [f"Score: {self.scores[0]}",
                                f"Blocked {self.blocks}   Missed {self.misses}   Juggles {self.juggles}"])
