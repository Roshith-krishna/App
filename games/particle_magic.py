"""Particle Magic - thousands of glowing particles that follow, flee from or swirl around your hands."""
import math

import numpy as np
import pygame

import config
from games.base import Game

MODES = ["ATTRACT", "REPEL", "SWIRL"]
MODE_COL = [config.CYAN, config.MAGENTA, config.PURPLE]


class ParticleMagic(Game):
    key = "particle_magic"
    title = "Particle Magic"
    players = 1
    color = config.PURPLE
    tagline = "Conduct a living galaxy with your hands."
    instructions = ["Move your open hand through the particles",
                    "PINCH to switch: attract, repel, swirl",
                    "A fast swipe fires a shockwave"]
    score_label = "ENERGY"

    def reset(self):
        super().reset()
        n = config.PARTICLE_COUNT
        self.n = n
        rng = np.random.default_rng(7)
        arm = rng.integers(0, 4, n)
        r = rng.random(n) ** 0.65
        self.home_r = r
        self.home_th = arm * (math.pi / 2) + r * 3.2 + rng.normal(0, 0.18, n) * (0.4 + r)
        self.home_jit = rng.normal(0, 1, (n, 2)) * 0.012
        self.pos = np.zeros((n, 2))
        self.vel = np.zeros((n, 2))
        self._place_home(0.0)
        self.pos += self.home_jit * self.W
        mix = rng.random(n)
        c0, c1, c2 = np.array(config.CYAN), np.array(config.PURPLE), np.array(config.MAGENTA)
        t = (r * 0.75 + mix * 0.25)[:, None]
        self.base = np.where(t < 0.5, c0 + (c1 - c0) * (t * 2), c1 + (c2 - c1) * ((t - 0.5) * 2))
        self.bw, self.bh = self.W // 2, self.H // 2
        self.buf = np.zeros((self.bw, self.bh, 3), np.int16)
        self.mode = 2
        self.energy = 0.0
        self.mode_flash = 0.0

    def scores_to_show(self):
        return []

    def _home(self, t):
        W, H = self.W, self.H
        th = self.home_th + t * 0.10 * (1.2 - self.home_r)
        x = W / 2 + np.cos(th) * self.home_r * W * 0.46
        y = H / 2 + np.sin(th) * self.home_r * H * 0.42
        return x, y

    def _place_home(self, t):
        x, y = self._home(t)
        self.pos[:, 0], self.pos[:, 1] = x, y

    def handle_event(self, ev):
        if ev.type == pygame.KEYDOWN and pygame.K_1 <= ev.key <= pygame.K_3:
            self.mode = ev.key - pygame.K_1
            self.mode_flash = 1.0

    # ---------------------------------------------------------------- logic
    def _force(self, center, radius, strength, vel_hand, dt):
        d = center[None, :] - self.pos
        dist2 = (d * d).sum(axis=1)
        sigma2 = (radius * 0.55) ** 2
        fall = np.exp(-dist2 / (2 * sigma2))
        dist = np.sqrt(dist2) + 1.0
        dirn = d / dist[:, None]
        A = 4200 * config.SCALE * strength
        if self.mode == 0:
            acc = dirn * (fall * A)[:, None]
        elif self.mode == 1:
            acc = -dirn * (fall * A * 1.5)[:, None]
        else:
            perp = np.stack([-dirn[:, 1], dirn[:, 0]], axis=1)
            acc = (perp * 1.0 + dirn * 0.30) * (fall * A)[:, None]
        self.vel += acc * dt
        self.vel += (vel_hand[None, :] * fall[:, None]) * (3.5 * dt)     # drag along with the hand
        return fall

    def update(self, dt):
        s = config.SCALE
        t = self.elapsed
        hx, hy = self._home(t)
        home = np.stack([hx, hy], axis=1)
        self.vel += (home - self.pos) * (1.1 * dt)
        # gentle ambient flow
        self.vel[:, 0] += np.sin(self.pos[:, 1] * 0.013 + t * 0.8) * 14 * s * dt
        self.vel[:, 1] += np.cos(self.pos[:, 0] * 0.013 - t * 0.7) * 14 * s * dt
        touched = 0.0
        for p in self.input.active:
            if p.pinch_down:
                self.mode = (self.mode + 1) % 3
                self.mode_flash = 1.0
                self.audio.play("pop")
            f1 = self._force(p.palm, 240 * s, 1.0, p.palm_vel, dt)
            f2 = self._force(p.tip, 150 * s, 0.8, p.vel, dt)
            touched += float(f1.sum() + f2.sum())
            if p.swipe:
                d = self.pos - p.palm[None, :]
                dist = np.sqrt((d * d).sum(axis=1)) + 1.0
                fall = np.exp(-(dist / (380 * s)) ** 2)
                self.vel += d / dist[:, None] * (fall * 1100 * s)[:, None]
                self.audio.play("whack", 0.6)
        self.energy += touched * dt * 0.02
        self.vel *= max(0.0, 1.0 - 1.7 * dt)
        np.clip(self.vel, -2600 * s, 2600 * s, out=self.vel)
        self.pos += self.vel * dt
        self.mode_flash = max(0.0, self.mode_flash - dt * 1.5)

    # ----------------------------------------------------------------- draw
    def draw(self, surf):
        W, H = self.W, self.H
        buf = self.buf
        buf[:] = (buf * 205) >> 8                                   # trail decay
        speed = np.sqrt((self.vel * self.vel).sum(axis=1))
        k = (0.55 + 1.1 * np.minimum(1.0, speed / (900 * config.SCALE)))[:, None]
        col = (self.base * k).astype(np.int16)
        ix = (self.pos[:, 0] * 0.5).astype(np.int32)
        iy = (self.pos[:, 1] * 0.5).astype(np.int32)
        ok = (ix >= 0) & (ix < self.bw) & (iy >= 0) & (iy < self.bh)
        np.add.at(buf, (ix[ok], iy[ok]), col[ok])
        np.minimum(buf, 255, out=buf)
        small = pygame.surfarray.make_surface(buf.astype(np.uint8))
        big = pygame.transform.smoothscale(small, (W, H))
        surf.blit(big, (0, 0), special_flags=pygame.BLEND_ADD)
        mc = MODE_COL[self.mode]
        for p in self.input.all:
            self.r.glow(surf, p.palm, 170 * config.SCALE, mc, 0.55)
        self.r.text(surf, f"MODE: {MODES[self.mode]}", 30 + int(10 * self.mode_flash),
                    (W // 2, H - int(32 * config.SCALE)), mc)
        self.r.text(surf, "pinch to change  (keys 1-3)", 16, (W // 2, H - int(8 * config.SCALE)), config.GREY,
                    "bottom", glow=False)
        self.draw_effects(surf)

    def on_time_up(self):
        self.finish("MAGIC COMPLETE", [f"Energy released: {int(self.energy)}", "Thanks for playing!"])
