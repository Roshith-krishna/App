"""Whack-a-Mole - smack the moles; 1 player or 2-player head-to-head."""
import math
import random

import numpy as np
import pygame

import config
from games.base import Game


class Mole:
    __slots__ = ("hole", "age", "stay", "golden", "hit", "hit_t", "by")

    def __init__(self, hole, stay, golden):
        self.hole, self.stay, self.golden = hole, stay, golden
        self.age = 0.0
        self.hit = False
        self.hit_t = 0.0
        self.by = -1

    RISE = 0.18

    def up(self):
        """0..1 how far out of the hole."""
        if self.hit:
            return max(0.0, 1.0 - self.hit_t * 4)
        if self.age < self.RISE:
            return self.age / self.RISE
        if self.age < self.RISE + self.stay:
            return 1.0
        return max(0.0, 1.0 - (self.age - self.RISE - self.stay) / self.RISE)

    def gone(self):
        return (self.hit and self.hit_t > 0.3) or self.age > 2 * self.RISE + self.stay


class WhackAMole(Game):
    key = "whack_a_mole"
    title = "Whack-a-Mole"
    players = 2
    color = config.ORANGE
    tagline = "Smack them before they hide! Golden moles are worth triple."
    instructions = ["Swat a mole with your hand or pinch on it",
                    "Faster hits earn bonus points",
                    "Two players? Both score - the higher total wins"]

    def reset(self):
        super().reset()
        self.moles = {}
        self.spawn_t = 0.8
        self.two_player = False
        self.hits = [0, 0]
        self.react = [[], []]
        self.misses_escaped = 0
        self.cols, self.rows = 4, 2

    def scores_to_show(self):
        return self.scores[:2] if self.two_player else [self.scores[0]]

    def hud_lines(self):
        out = []
        for i in range(2 if self.two_player else 1):
            if self.react[i]:
                out.append(f"P{i + 1} avg {int(1000 * sum(self.react[i]) / len(self.react[i]))} ms")
        return out

    def hole_pos(self, i):
        W, H = self.W, self.H
        top, bottom = int(H * 0.30), int(H * 0.96)
        cw = W / self.cols
        rh = (bottom - top) / self.rows
        return (cw * (i % self.cols + 0.5), top + rh * (i // self.cols + 0.62)), min(cw * 0.36, rh * 0.42)

    def update(self, dt):
        s = config.SCALE
        if any(p.id == 1 for p in self.input.active):
            self.two_player = True
        self.spawn_t -= dt
        n_holes = self.cols * self.rows
        max_active = 2 + int(self.elapsed / 18) + (1 if self.two_player else 0)
        if self.spawn_t <= 0:
            free = [h for h in range(n_holes) if h not in self.moles]
            if free and len(self.moles) < max_active:
                stay = max(0.55, 1.4 - self.elapsed * 0.017)
                h = random.choice(free)
                self.moles[h] = Mole(h, stay, random.random() < 0.12)
            self.spawn_t = max(0.3, 0.85 - self.elapsed * 0.01) * random.uniform(0.7, 1.2)
        for h, m in list(self.moles.items()):
            m.age += dt
            if m.hit:
                m.hit_t += dt
            if m.gone():
                if not m.hit:
                    self.misses_escaped += 1
                del self.moles[h]
        for p in self.input.active:
            for h, m in self.moles.items():
                if m.hit or m.up() < 0.4:
                    continue
                (cx, cy), rad = self.hole_pos(h)
                dist_now = math.hypot(p.tip[0] - cx, p.tip[1] - (cy - rad * 0.5))
                dist_prev = math.hypot(p.prev_tip[0] - cx, p.prev_tip[1] - (cy - rad * 0.5))
                swat = dist_now < rad * 1.05 and dist_prev >= rad * 1.05 and p.speed > 250 * s
                if p.pinch_down and dist_now < rad * 1.2 or swat:
                    self._hit(h, m, p, cx, cy, rad)

    def _hit(self, h, m, p, cx, cy, rad):
        s = config.SCALE
        m.hit, m.hit_t, m.by = True, 0.0, p.id
        react = max(0.0, m.age - Mole.RISE * 0.5)
        bonus = 5 if react < 0.5 else 0
        pts = (30 if m.golden else 10) + bonus
        slot = 0 if p.id == 0 else 1
        self.scores[slot] += pts
        self.hits[slot] += 1
        self.react[slot].append(react)
        col = config.YELLOW if m.golden else config.PLAYER_COLORS[slot]
        self.fx.emit(cx, cy - rad * 0.6, 26, col, 380, life=0.6, size=5)
        self.popups.add(f"+{pts}", cx, cy - rad * 1.5, col, 50)
        self.audio.play("whack")

    def draw(self, surf):
        s = config.SCALE
        for h in range(self.cols * self.rows):
            (cx, cy), rad = self.hole_pos(h)
            w, hh = int(rad * 2.1), int(rad * 0.7)
            hole = pygame.Rect(int(cx - w / 2), int(cy - hh / 2), w, hh)
            pygame.draw.ellipse(surf, (6, 4, 14), hole)
            m = self.moles.get(h)
            if m is not None:
                up = m.up()
                body_r = int(rad * 0.85)
                by = cy + hh * 0.1 - up * body_r * 1.25
                clip = pygame.Rect(int(cx - rad * 1.4), int(cy - rad * 2.6), int(rad * 2.8), int(rad * 2.6 + hh * 0.1))
                surf.set_clip(clip)
                col = (255, 205, 60) if m.golden else (170, 110, 72)
                if m.golden:
                    self.r.glow(surf, (cx, by), rad * 2, config.YELLOW, 0.5)
                pygame.draw.circle(surf, col, (int(cx), int(by)), body_r)
                pygame.draw.circle(surf, (230, 170, 140), (int(cx), int(by + body_r * 0.25)), int(body_r * 0.45))
                ex = int(body_r * 0.38)
                if m.hit:
                    for sx in (-1, 1):
                        pygame.draw.line(surf, (20, 20, 20), (cx + sx * ex - 7, by - 15), (cx + sx * ex + 7, by - 1), 3)
                        pygame.draw.line(surf, (20, 20, 20), (cx + sx * ex + 7, by - 15), (cx + sx * ex - 7, by - 1), 3)
                else:
                    for sx in (-1, 1):
                        pygame.draw.circle(surf, config.WHITE, (int(cx + sx * ex), int(by - body_r * 0.2)), max(3, int(body_r * 0.16)))
                        pygame.draw.circle(surf, (10, 10, 10), (int(cx + sx * ex), int(by - body_r * 0.2)), max(2, int(body_r * 0.07)))
                pygame.draw.circle(surf, (40, 20, 20), (int(cx), int(by + body_r * 0.1)), max(3, int(body_r * 0.12)))
                surf.set_clip(None)
            pygame.draw.ellipse(surf, config.ORANGE, hole, max(2, int(4 * s)))
            pygame.draw.arc(surf, (255, 190, 120), hole, math.pi, math.tau, max(2, int(5 * s)))
        self.draw_effects(surf)

    def _avg(self, i):
        return int(1000 * sum(self.react[i]) / len(self.react[i])) if self.react[i] else 0

    def on_time_up(self):
        if self.two_player:
            a, b = self.scores[0], self.scores[1]
            title = "DRAW!" if a == b else f"PLAYER {1 if a > b else 2} WINS!"
            lines = [f"{a}  -  {b}", f"avg reaction  P1 {self._avg(0)} ms   P2 {self._avg(1)} ms"]
        else:
            title = "TIME UP"
            lines = [f"Score: {self.scores[0]}", f"Moles whacked: {self.hits[0]}   avg reaction {self._avg(0)} ms"]
        self.finish(title, lines)
