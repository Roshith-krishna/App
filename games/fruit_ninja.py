"""Fruit Ninja - slice flying fruit with your fingertip."""
import math
import random

import numpy as np
import pygame

import config
from games.base import Game

# name, skin colour, flesh colour, radius
FRUITS = [
    ("watermelon", (30, 150, 70), (255, 70, 100), 54),
    ("orange", (255, 140, 30), (255, 205, 100), 44),
    ("lemon", (255, 225, 50), (255, 248, 170), 38),
    ("apple", (225, 40, 60), (255, 240, 200), 42),
    ("kiwi", (140, 100, 55), (150, 235, 70), 38),
    ("grape", (120, 60, 200), (205, 160, 245), 34),
    ("lime", (60, 190, 60), (205, 255, 150), 38),
]


def seg_point_dist(a, b, p):
    ab = b - a
    L2 = float(ab @ ab)
    if L2 < 1e-9:
        return float(np.linalg.norm(p - a))
    t = max(0.0, min(1.0, float((p - a) @ ab) / L2))
    return float(np.linalg.norm(p - (a + ab * t)))


class Fruit:
    __slots__ = ("x", "y", "vx", "vy", "r", "kind", "rot", "spin", "bomb", "dead")

    def __init__(self, x, y, vx, vy, kind, bomb):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.kind = kind
        self.r = (38 if bomb else kind[3]) * config.SCALE
        self.rot = random.random() * 6.28
        self.spin = random.uniform(-4, 4)
        self.bomb = bomb
        self.dead = False


class Half:
    __slots__ = ("x", "y", "vx", "vy", "r", "kind", "ang", "spin", "side", "life")

    def __init__(self, f, ang, side):
        self.x, self.y, self.r, self.kind = f.x, f.y, f.r, f.kind
        self.ang, self.side = ang, side
        nx, ny = -math.sin(ang) * side, math.cos(ang) * side
        self.vx = f.vx + nx * 160 * config.SCALE
        self.vy = f.vy + ny * 160 * config.SCALE - 60 * config.SCALE
        self.spin = side * random.uniform(1.5, 4)
        self.life = 2.0


def _arc(cx, cy, r, a0, n=14):
    return [(cx + math.cos(a0 + math.pi * i / n) * r, cy + math.sin(a0 + math.pi * i / n) * r)
            for i in range(n + 1)]


class FruitNinja(Game):
    key = "fruit_ninja"
    title = "Fruit Ninja"
    players = 1
    color = config.ORANGE
    tagline = "Slash through the fruit before time runs out!"
    instructions = ["Swipe your index finger fast across the fruit",
                    "Slice several fruits in one swipe for combos",
                    "Avoid the glowing bombs!"]

    def reset(self):
        super().reset()
        self.fruits, self.halves = [], []
        self.spawn_t = 0.8
        self.sliced = 0
        self.combo = 0
        self.combo_t = 0.0
        self.best_combo = 0
        self.flash = 0.0

    def hud_lines(self):
        return [f"COMBO x{self.combo}"] if self.combo >= 2 and self.combo_t > 0 else []

    # ---------------------------------------------------------------- logic
    def _spawn_wave(self):
        W, H, s = self.W, self.H, config.SCALE
        n = random.choice([1, 1, 2, 2, 3]) if self.elapsed > 6 else random.choice([1, 1, 2])
        g = 1250 * s
        for _ in range(n):
            x = random.uniform(0.12, 0.88) * W
            peak = random.uniform(0.45, 0.82) * H
            vy = -math.sqrt(2 * g * peak)
            t_up = -vy / g
            tx = random.uniform(0.2, 0.8) * W
            vx = (tx - x) / (2 * t_up) * random.uniform(0.6, 1.0)
            bomb = self.elapsed > 8 and random.random() < 0.14
            self.fruits.append(Fruit(x, H + 50 * s, vx, vy, random.choice(FRUITS), bomb))

    def update(self, dt):
        W, H, s = self.W, self.H, config.SCALE
        g = 1250 * s
        self.spawn_t -= dt
        if self.spawn_t <= 0:
            self._spawn_wave()
            self.spawn_t = max(0.45, 1.25 - self.elapsed * 0.012) * random.uniform(0.8, 1.2)
        for f in self.fruits:
            f.vy += g * dt
            f.x += f.vx * dt
            f.y += f.vy * dt
            f.rot += f.spin * dt
            if f.y > H + 120 * s and f.vy > 0:
                f.dead = True
        for h in self.halves:
            h.vy += g * dt
            h.x += h.vx * dt
            h.y += h.vy * dt
            h.ang += h.spin * dt
            h.life -= dt
        self.fruits = [f for f in self.fruits if not f.dead]
        self.halves = [h for h in self.halves if h.life > 0 and h.y < H + 150 * s]
        self.combo_t = max(0.0, self.combo_t - dt)
        if self.combo_t <= 0:
            self.combo = 0
        self.flash = max(0.0, self.flash - dt * 2.5)
        # slicing
        thr = config.SLICE_SPEED * s
        for p in self.input.active:
            if p.speed < thr:
                continue
            a, b = p.prev_tip, p.tip
            ang = math.atan2(b[1] - a[1], b[0] - a[0])
            n_cut = 0
            for f in self.fruits:
                if f.dead:
                    continue
                if seg_point_dist(a, b, np.array([f.x, f.y])) <= f.r + 8 * s:
                    f.dead = True
                    n_cut += 1
                    self._slice(f, ang)
        # keep the fruit list consistent
        self.fruits = [f for f in self.fruits if not f.dead]

    def _slice(self, f, ang):
        s = config.SCALE
        if f.bomb:
            self.scores[0] = max(0, self.scores[0] - 15)
            self.flash = 1.0
            self.combo = 0
            self.audio.play("bomb")
            self.fx.emit(f.x, f.y, 70, config.MAGENTA, 520, life=0.9, size=5)
            self.fx.emit(f.x, f.y, 40, config.WHITE, 380, life=0.6, size=3)
            self.popups.add("BOMB  -15", f.x, f.y - 40 * s, config.MAGENTA, 52)
            return
        self.sliced += 1
        self.combo = self.combo + 1 if self.combo_t > 0 else 1
        self.combo_t = 0.45
        self.best_combo = max(self.best_combo, self.combo)
        pts = 10 + 5 * (self.combo - 1)
        self.scores[0] += pts
        self.halves.append(Half(f, ang, 1))
        self.halves.append(Half(f, ang, -1))
        flesh = f.kind[2]
        self.fx.emit(f.x, f.y, 26, flesh, 420, life=0.7, size=5, gravity=900)
        self.fx.emit(f.x, f.y, 10, config.WHITE, 300, life=0.35, size=3)
        self.popups.add(f"+{pts}", f.x, f.y - f.r, flesh, 46 if self.combo < 3 else 58)
        self.audio.play("slice")
        self.audio.play("splat", 0.6)

    # ----------------------------------------------------------------- draw
    def _draw_fruit(self, surf, f):
        name, skin, flesh, _ = f.kind
        x, y, r = int(f.x), int(f.y), int(f.r)
        if f.bomb:
            self.r.glow(surf, (x, y), r * 2.2, config.MAGENTA, 0.55 + 0.25 * math.sin(self.elapsed * 12))
            pygame.draw.circle(surf, (18, 14, 30), (x, y), r)
            pygame.draw.circle(surf, config.MAGENTA, (x, y), r, max(2, int(4 * config.SCALE)))
            for k in range(2):
                a = f.rot + k * math.pi / 2
                dx, dy = math.cos(a) * r * 0.5, math.sin(a) * r * 0.5
                pygame.draw.line(surf, config.RED, (x - dx, y - dy), (x + dx, y + dy), max(3, int(5 * config.SCALE)))
            return
        self.r.glow(surf, (x, y), r * 2.0, flesh, 0.28)
        pygame.draw.circle(surf, skin, (x, y), r)
        pygame.draw.circle(surf, flesh, (x, y), int(r * 0.84))
        for k in range(5):
            a = f.rot + k * 1.2566
            pygame.draw.circle(surf, skin, (int(x + math.cos(a) * r * 0.45), int(y + math.sin(a) * r * 0.45)),
                               max(2, r // 12))
        pygame.draw.circle(surf, (255, 255, 255), (int(x - r * 0.35), int(y - r * 0.4)), max(2, r // 7))

    def _draw_half(self, surf, h):
        name, skin, flesh, _ = h.kind
        a0 = h.ang + (math.pi / 2 if h.side > 0 else -math.pi / 2)
        pts = _arc(h.x, h.y, h.r, a0)
        pygame.draw.polygon(surf, skin, pts)
        pygame.draw.polygon(surf, flesh, _arc(h.x, h.y, h.r * 0.84, a0))
        pygame.draw.line(surf, (255, 255, 255), pts[0], pts[-1], 2)

    def draw(self, surf):
        for h in self.halves:
            self._draw_half(surf, h)
        for f in self.fruits:
            self._draw_fruit(surf, f)
        # blade trails
        thr = config.SLICE_SPEED * config.SCALE * 0.7
        for p in self.input.all:
            tr = p.trail
            if p.speed > thr and len(tr) > 2:
                for i in range(1, len(tr)):
                    f = i / len(tr)
                    w = max(2, int(14 * config.SCALE * f))
                    pygame.draw.line(surf, (int(255 * f), int(255 * f), 255), (int(tr[i - 1][0]), int(tr[i - 1][1])),
                                     (int(tr[i][0]), int(tr[i][1])), w)
        self.draw_effects(surf)
        if self.flash > 0:
            c = (int(255 * self.flash), int(40 * self.flash), int(200 * self.flash))
            pygame.draw.rect(surf, c, (0, 0, self.W, self.H), max(2, int(40 * self.flash)))

    def on_time_up(self):
        self.finish("TIME UP", [f"Score: {self.scores[0]}", f"Fruits sliced: {self.sliced}   Best combo: x{self.best_combo}"])
