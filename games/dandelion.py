"""Dandelion - a wish made of light.

Three glowing puffballs stand in a dark meadow. BLOW on one (shadow mode: your face covering it blocks
the light; or hold the mouse button / the B key near a head) and the wish happens: every seed lifts off in
a spiral, a ring of light rolls across the wall, and hundreds of luminous feathered seeds swirl through a
curl-noise wind that carries them *everywhere* - up, around, past your hands - before they slowly fade into
starlight. Hands act as vortices, so waving through the cloud makes the seeds orbit and sparkle.

Look: same family as the butterflies - additive, bloom-lit, pre-rendered sprites on near-black.
"""
import math
import random

import numpy as np
import pygame

import config
from games.base import Game

SEED_R = [10, 15, 21, 29]                       # sprite radius (design px) per size class
TINTS = [(150, 235, 255), (255, 214, 130)]      # cyan-white seeds, golden "wish" seeds
CAP = 560                                       # flying seeds
ROT_STEP = 12
NROT = 360 // ROT_STEP
LEVELS = (1.0, 0.72, 0.46, 0.24)
_BASE, _ROT, _MOTE, _MASK = {}, {}, {}, {}


def S(v):
    return v * config.SCALE


def _blur(src, div, passes, tint=None):
    w, h = src.get_size()
    work = src
    for _ in range(passes):
        tiny = pygame.transform.smoothscale(work, (max(2, w // div), max(2, h // div)))
        work = pygame.transform.smoothscale(tiny, (w, h))
    if tint is not None:
        work = work.copy()
        work.fill(tint, special_flags=pygame.BLEND_MULT)
    return work


def _dim(c, f):
    return (int(c[0] * f), int(c[1] * f), int(c[2] * f))


def base_sprite(idx, kind, stalk=True):
    """A single feathered parachute seed (additive-ready RGB on black), pivot at the centre."""
    key = (idx, kind, stalk, config.W)
    spr = _BASE.get(key)
    if spr is not None:
        return spr
    s = max(6, int(S(SEED_R[idx])))
    n = int(s * 3.8) | 1
    c = n // 2
    tint = TINTS[kind]
    surf = pygame.Surface((n, n))
    surf.fill((0, 0, 0))
    fil = (int(120 + 0.5 * tint[0] * 0.5), int(150 + 0.35 * tint[1]), int(160 + 0.35 * tint[2]))
    fil = tuple(min(255, v) for v in fil)
    cnt = 26 if stalk else 15
    for k in range(cnt):
        a = -math.pi / 2 + (k / (cnt - 1) - 0.5) * 2.6
        L = s * (0.86 + 0.14 * math.sin(k * 2.7))
        ex, ey = c + math.cos(a) * L, c + math.sin(a) * L
        pygame.draw.aaline(surf, fil, (c, c), (ex, ey))
        if s >= 14:                                                    # feathery barbs
            for m in range(1, 5):
                f = m / 5.0
                bx, by = c + math.cos(a) * L * f, c + math.sin(a) * L * f
                bl = s * 0.17 * (1 - f * 0.6)
                for sd in (-1, 1):
                    ba = a + sd * 0.75
                    pygame.draw.aaline(surf, _dim(fil, 0.5), (bx, by), (bx + math.cos(ba) * bl, by + math.sin(ba) * bl))
        pygame.draw.circle(surf, (255, 255, 255), (int(ex), int(ey)), max(1, s // 16))
    pygame.draw.circle(surf, (255, 255, 255), (c, c), max(1, s // 9))
    if stalk:
        sy = c + int(s * 0.95)
        pygame.draw.aaline(surf, (190, 175, 120), (c, c), (c, sy))
        body = (200, 160, 90) if kind == 0 else (255, 205, 100)
        pygame.draw.ellipse(surf, body, (c - max(1, s // 12), sy - max(1, s // 10), max(2, s // 6), max(3, int(s * 0.34))))
    out = pygame.Surface((n, n))
    out.fill((0, 0, 0))
    out.blit(_blur(surf, 5, 3, _dim(tint, 0.32)), (0, 0), special_flags=pygame.BLEND_ADD)
    out.blit(_blur(surf, 3, 2, _dim(tint, 0.42)), (0, 0), special_flags=pygame.BLEND_ADD)
    out.blit(surf, (0, 0), special_flags=pygame.BLEND_ADD)
    mk = _MASK.get(n)
    if mk is None:                                   # feather the edge so a halo never shows its square canvas
        yy, xx = np.mgrid[0:n, 0:n]
        d = np.hypot(xx - c, yy - c) / (n / 2.0)
        g = (np.clip(1 - d ** 2.2, 0, 1) ** 0.8 * 255).astype(np.uint8)
        mk = pygame.surfarray.make_surface(np.ascontiguousarray(np.stack([g, g, g], axis=2).swapaxes(0, 1)))
        _MASK[n] = mk
    out.blit(mk, (0, 0), special_flags=pygame.BLEND_MULT)
    _BASE[key] = out
    return out


def sprite(idx, kind, deg, level, stalk=True):
    q = int(round(deg / ROT_STEP)) % NROT
    key = (idx, kind, stalk, q, level, config.W)
    spr = _ROT.get(key)
    if spr is None:
        if level == 0:
            spr = pygame.transform.rotate(base_sprite(idx, kind, stalk), -q * ROT_STEP)
        else:
            spr = sprite(idx, kind, q * ROT_STEP, 0, stalk).copy()
            v = int(255 * LEVELS[level])
            spr.fill((v, v, v), special_flags=pygame.BLEND_MULT)
        _ROT[key] = spr
    return spr


def mote_sprite(size, level):
    key = (size, level, config.W)
    spr = _MOTE.get(key)
    if spr is None:
        r = max(3, int(S(size)))
        yy, xx = np.mgrid[-r:r, -r:r]
        d = np.sqrt(xx * xx + yy * yy) / r
        a = np.clip(1 - d, 0, 1) ** 2.4
        core = np.clip(1 - d * 3.2, 0, 1) ** 2
        v = (a * 200 + core * 255) * LEVELS[level]
        arr = np.stack([v * 0.85, v * 0.95, v], axis=2)
        spr = pygame.surfarray.make_surface(np.ascontiguousarray(np.clip(arr, 0, 255).astype(np.uint8).swapaxes(0, 1)))
        _MOTE[key] = spr
    return spr


def prewarm():
    for idx in range(4):
        for kind in (0, 1):
            for q in range(NROT):
                for lv in range(4):
                    sprite(idx, kind, q * ROT_STEP, lv, True)
    for idx in range(3):
        for q in range(NROT):
            for lv in range(4):
                sprite(idx, 0, q * ROT_STEP, lv, False)
    for size in (5, 8, 12):
        for lv in range(4):
            mote_sprite(size, lv)


class Head:
    def __init__(self, x, y, R, n, seed):
        rng = np.random.default_rng(seed)
        self.x, self.y, self.R, self.N = x, y, R, n
        i = np.arange(n) + 0.5
        z = 1 - 2 * i / n
        r = np.sqrt(1 - z * z)
        phi = i * math.pi * (3 - math.sqrt(5))
        self.vec = np.stack([r * np.cos(phi), r * np.sin(phi), z], axis=1)
        self.len = rng.uniform(0.93, 1.06, n)
        self.thr = rng.uniform(0.05, 1.0, n)
        self.rel = rng.uniform(0.0, 1.3, n)          # burst release delay
        self.att = np.ones(n, bool)
        self.strength = 0.0
        self.grow = 1.0
        self.phase = float(rng.uniform(0, 6))
        self.bare_t = 0.0
        self.hold = 0.0
        self.shake = 0.0
        self.burst_t = None
        self.tip_idx = 0


class Dandelion(Game):
    key = "dandelion"
    title = "Dandelion"
    players = 1
    scene = True
    badge = "INTERACTIVE ART"
    color = (190, 235, 255)
    tagline = "Make a wish."
    instructions = ["Stand in front of a dandelion and BLOW - your face covering it releases the wish",
                    "Wave your hands through the seeds and they orbit around you",
                    "No sensor? Hold the mouse button (or the B key) near a puffball"]

    # ---------------------------------------------------------------- setup
    def reset(self):
        super().reset()
        W, H = self.W, self.H
        self.heads = [Head(W * 0.30, H * 0.44, H * 0.20, 190, 1), Head(W * 0.64, H * 0.52, H * 0.135, 120, 2),
                      Head(W * 0.85, H * 0.38, H * 0.105, 90, 3)]
        n = CAP
        self.sx = np.zeros(n)
        self.sy = np.zeros(n)
        self.svx = np.zeros(n)
        self.svy = np.zeros(n)
        self.sswing = np.zeros(n)
        self.sphase = np.zeros(n)
        self.sage = np.zeros(n)
        self.slife = np.ones(n)
        self.ssize = np.zeros(n, int)
        self.skind = np.zeros(n, int)
        self.sglow = np.zeros(n)
        self.sdens = np.zeros(n)
        self.sox = np.random.uniform(-380, 380, n) * config.SCALE      # per-seed sampling offset decorrelates paths
        self.soy = np.random.uniform(-380, 380, n) * config.SCALE
        self.alive = np.zeros(n, bool)
        self._ptr = 0
        rng = random.Random(4)
        self.waves = []
        for _ in range(7):
            lam = rng.uniform(260, 760) * config.SCALE
            a = rng.uniform(0, math.tau)
            k = math.tau / lam
            self.waves.append((k * math.cos(a), k * math.sin(a), rng.uniform(-0.45, 0.45), rng.uniform(0, 6.28),
                               rng.uniform(15, 30) * config.SCALE / k))
        self.gust = np.zeros(2)
        self.magic = 0.0                       # energy of the last wish (decays)
        self.vortices = []                     # [x, y, strength, life, maxlife]
        self.rings = []                        # [x, y, r, maxr, life, maxlife]
        self.chimes = []                       # [due_time, semitone]
        self.released = 0
        self.wish_t = 0.0
        self.touched = False
        self.amb_t = 2.0
        mr = random.Random(8)
        self.mote = np.array([[mr.random() * W, mr.random() * H, mr.uniform(0, 6.28), mr.randint(0, 2)] for _ in range(150)])
        self.bokeh = [(mr.random(), mr.random(), mr.uniform(40, 110), mr.uniform(0, 6), mr.choice([(30, 70, 120), (25, 95, 105), (60, 55, 130)])) for _ in range(12)]
        self.blades = [(mr.random(), mr.uniform(0.04, 0.14), mr.uniform(0, 6), mr.random()) for _ in range(90)]
        self._bg = None
        self.timers = {}
        prewarm()

    def scores_to_show(self):
        return []

    def hud_lines(self):
        n = int(self.alive.sum())
        return [f"SEEDS IN THE WIND: {n}"] if n else []

    # ------------------------------------------------------------------ flow
    def flow(self, x, y, t):
        u = np.zeros_like(x)
        v = np.zeros_like(x)
        gain = 1.0 + 2.6 * self.magic
        for kx, ky, om, ph, amp in self.waves:
            c = np.cos(kx * x + ky * y + om * t + ph) * amp * gain
            u += ky * c
            v += -kx * c
        v -= S(3) * (0.5 + 0.5 * np.sin(x * 0.006 + t * 0.2))                            # faint thermals
        W, H = self.W, self.H
        for k, (fa, fb, sg) in enumerate(((0.23, 0.19, 1.0), (0.17, 0.29, -1.0), (0.31, 0.13, 1.0))):
            ex = W * (0.5 + 0.42 * math.sin(t * fa + k * 2.1))
            ey = H * (0.5 + 0.38 * math.cos(t * fb + k * 1.3))
            dx, dy = x - ex, y - ey
            d2 = dx * dx + dy * dy + S(150) ** 2
            G = sg * S(40000) * (0.25 + self.magic)
            u += -dy * G / d2
            v += dx * G / d2
        return u + self.gust[0], v + self.gust[1]

    # --------------------------------------------------------------- seeds
    def _spawn(self, x, y, vx, vy, size, kind, life=None, delay=0.0):
        i = self._ptr
        self._ptr = (self._ptr + 1) % CAP
        self.sx[i], self.sy[i], self.svx[i], self.svy[i] = x, y, vx, vy
        self.ssize[i], self.skind[i] = size, kind
        self.sphase[i] = random.uniform(0, 6.28)
        self.sswing[i] = random.uniform(-0.4, 0.4)
        self.sage[i] = -delay
        self.slife[i] = life or random.uniform(24, 42)
        self.sglow[i] = 0.0
        self.alive[i] = True
        return i

    def _rot(self, h, t):
        ay = 0.55 * math.sin(t * 0.5 + h.phase) + t * 0.06
        ax = 0.24 * math.sin(t * 0.37 + h.phase)
        cy, sy, cx, sx = math.cos(ay), math.sin(ay), math.cos(ax), math.sin(ax)
        Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
        Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
        return h.vec @ Ry @ Rx

    def _release(self, h, idx, t, burst):
        s = config.SCALE
        v = self._rot(h, t)[idx]
        px, py = h.x + v[0] * h.R * h.len[idx], h.y + v[1] * h.R * h.len[idx]
        out = np.array([v[0], v[1]])
        out /= (np.linalg.norm(out) + 1e-6)
        sp = S(120) if burst else S(60)
        size = max(0, min(3, h.tip_idx + 1 + random.choice([-1, 0, 0, 1])))
        kind = 1 if random.random() < (0.28 if burst else 0.1) else 0
        self._spawn(px, py, out[0] * sp + self.gust[0] * 0.4, out[1] * sp + self.gust[1] * 0.4, size, kind)
        h.att[idx] = False
        self.released += 1

    def _burst(self, h, dirx):
        t = self.elapsed
        h.burst_t = 0.0
        self.magic = min(1.4, self.magic + 1.0)
        self.vortices.append([h.x, h.y, S(1500000) * 1.0, 3.0, 3.0])
        self.rings.append([h.x, h.y, S(10), S(900), 1.6, 1.6])
        self.rings.append([h.x, h.y, S(10), S(560), 1.1, 1.1])
        self.fx.emit(h.x, h.y, 90, (190, 235, 255), 520, life=1.3, size=3)
        self.fx.emit(h.x, h.y, 50, (255, 220, 140), 380, life=1.6, size=4)
        self.audio.play("win", 0.7)
        for k, semi in enumerate((0, 4, 7, 12, 16, 19)):
            self.chimes.append([t + 0.12 * k, semi % 13])
        self.wish_t = 4.0
        for k in range(70):                              # starlight: wish-dust fades in all over the wall
            self._spawn(random.uniform(0.05, 0.95) * self.W, random.uniform(0.08, 0.92) * self.H, random.uniform(-20, 20), random.uniform(-20, 20),
                        random.choice([0, 0, 1]), 1 if random.random() < 0.6 else 0, life=random.uniform(14, 24), delay=random.uniform(0.2, 2.4))
        # extra "magic" seeds spiral out of the head as it blooms open
        for k in range(110):
            a = k * 0.41
            r = h.R * random.uniform(0.2, 1.0)
            sp = S(random.uniform(90, 330))
            ang = a + random.uniform(-0.3, 0.3)
            self._spawn(h.x + math.cos(a) * r, h.y + math.sin(a) * r,
                        math.cos(ang + 1.2) * sp * 0.6 + dirx * S(160), math.sin(ang + 1.2) * sp * 0.6 - S(60),
                        random.choice([0, 1, 1, 2]), 1 if random.random() < 0.4 else 0, delay=k * 0.012)

    # ---------------------------------------------------------------- blow
    def _blow(self, h):
        W = self.W
        amount, dirx = 0.0, None
        sn = self.ctx.sensor
        if self.input.mode == "shadow" and sn is not None and sn.ready:
            rc = (h.x - h.R * 1.15, h.y - h.R * 1.15, h.R * 2.3, h.R * 2.3)
            cov = sn.coverage(rc, "raw")
            if cov > 0.35:
                amount = min(1.0, (cov - 0.28) * 2.4)
                cen = sn.centroid((h.x - h.R * 3, h.y - h.R * 3, h.R * 6, h.R * 6), "raw")
                if cen is not None and abs(h.x - cen[0]) > 0.25 * h.R:
                    dirx = 1 if h.x > cen[0] else -1
        for p in self.input.active:
            if p.source == "mouse" and p.pinching and math.hypot(p.tip[0] - h.x, p.tip[1] - h.y) < h.R * 2.2:
                amount, dirx = 1.0, (1 if h.x >= p.tip[0] else -1)
        if pygame.key.get_pressed()[pygame.K_b]:
            amount = max(amount, 0.9)
        if dirx is None:
            dirx = 1 if h.x < W / 2 else -1
        return amount, dirx

    # --------------------------------------------------------------- update
    def update(self, dt):
        W, H, s, t = self.W, self.H, config.SCALE, self.elapsed
        ptrs = [p for p in self.input.active]
        target = np.zeros(2)
        for due in [c for c in self.chimes if c[0] <= t]:
            self.audio.note(due[1], 0.55)
            self.chimes.remove(due)
        for h in self.heads:
            amount, dirx = self._blow(h)
            for p in ptrs:
                if p.source != "mouse" and math.hypot(p.palm[0] - h.x, p.palm[1] - h.y) < h.R * 1.3 and p.speed > S(300):
                    amount = max(amount, min(0.55, p.speed / S(1600)))
                    dirx = 1 if p.vel[0] >= 0 else -1
            h.shake = amount
            if amount > 0:
                self.touched = True
                h.strength = min(1.3, h.strength + amount * dt * 0.55)
                target += np.array([dirx * 420.0 * amount * s, -80.0 * amount * s])
            h.hold = h.hold + dt if amount > 0.5 else max(0.0, h.hold - dt)
            if h.burst_t is None and h.hold > 0.45 and h.att.sum() > h.N * 0.4:
                self._burst(h, dirx)
            if h.burst_t is not None:
                h.burst_t += dt
                idxs = np.nonzero(h.att & (h.rel <= h.burst_t))[0]
                for i in idxs[:40]:
                    self._release(h, int(i), t, True)
                if not h.att.any():
                    h.burst_t = None
                    h.bare_t = 0.0
            else:
                n = 0
                for i in np.nonzero(h.att & (h.thr < h.strength))[0]:
                    if n >= 5:
                        break
                    n += 1
                    self._release(h, int(i), t, False)
            if h.att.sum() < 0.06 * h.N and h.burst_t is None:
                h.bare_t += dt
                if h.bare_t > 7.5:                                     # a fresh puffball grows back
                    h.att[:] = True
                    h.strength, h.grow, h.bare_t, h.hold = 0.0, 0.0, 0.0, 0.0
                    self.fx.emit(h.x, h.y, 30, (190, 235, 255), 140, life=1.2, size=3)
                    self.audio.play("pop", 0.4)
            if h.grow < 1.0:
                h.grow = min(1.0, h.grow + dt / 4.0)
        k = 1 - math.exp(-(3.5 if np.linalg.norm(target) > 1 else 0.9) * dt)
        self.gust += (target - self.gust) * k
        self.magic = max(0.0, self.magic - dt * 0.11)
        self.wish_t = max(0.0, self.wish_t - dt)
        # ambient: an occasional lone seed drifts in so the wall is never still
        self.amb_t -= dt
        if self.amb_t <= 0:
            self.amb_t = random.uniform(2.5, 5.0)
            self._spawn(random.choice([-S(30), W + S(30)]), random.uniform(0.2, 0.9) * H, 0, 0, random.choice([0, 1]), 0, life=30)
        self._update_seeds(dt, t, ptrs)
        for v in self.vortices:
            v[3] -= dt
        self.vortices = [v for v in self.vortices if v[3] > 0]
        for r in self.rings:
            r[2] += (r[3] - r[2]) * min(1.0, dt * 2.6)
            r[4] -= dt
        self.rings = [r for r in self.rings if r[4] > 0]
        # motes
        m = self.mote
        mx, my = self.flow(m[:, 0], m[:, 1], t)
        m[:, 0] += mx * 0.55 * dt
        m[:, 1] += my * 0.55 * dt - S(4) * dt
        m[:, 0] %= W
        m[:, 1] %= H

    def _update_seeds(self, dt, t, ptrs):
        a = self.alive
        if not a.any():
            return
        W, H, s = self.W, self.H, config.SCALE
        self.sage[a] += dt
        x, y = self.sx[a], self.sy[a]
        vx, vy = self.svx[a], self.svy[a]
        fx, fy = self.flow(x + self.sox[a], y + self.soy[a], t)
        fx += np.sin(t * 0.9 + self.sphase[a] * 3) * S(14)
        fy += np.cos(t * 0.8 + self.sphase[a] * 2) * S(14)
        # vortices (the wish burst) and hands
        for vx0, vy0, G, life, mx in self.vortices:
            f = (life / mx) ** 1.2
            dx, dy = x - vx0, y - vy0
            d2 = dx * dx + dy * dy + (S(110)) ** 2
            fx += (-dy * G * f / d2) * 0.9 + dx * G * f / d2 * 0.12
            fy += (dx * G * f / d2) * 0.9 + dy * G * f / d2 * 0.12
        glow = self.sglow[a]
        for p in ptrs:
            if p.source == "mouse" and not p.pinching and p.speed < S(5):
                pass
            dx, dy = x - p.palm[0], y - p.palm[1]
            d2 = dx * dx + dy * dy
            G = S(9500) + p.speed * S(22)
            sig2 = S(95) ** 2
            fall = np.exp(-d2 / (2 * (S(230) ** 2)))
            fx += (-dy * G / (d2 + sig2)) * 1.0 + p.vel[0] * 0.5 * fall
            fy += (dx * G / (d2 + sig2)) * 1.0 + p.vel[1] * 0.5 * fall
            glow = np.maximum(glow, fall)
        self.sglow[a] = glow * 0.93
        kd = 1.15 + 0.45 * (self.ssize[a] == 0)
        ax = (fx - vx) * kd
        ay = (fy - vy) * kd + S(20) * (1 + 0.3 * self.ssize[a]) + np.sin(t * 2.4 + self.sphase[a]) * S(16)
        hist0, _, _ = np.histogram2d(x, y, bins=(32, 18), range=((0, W), (0, H)))
        hist = (hist0 + np.roll(hist0, 1, 0) + np.roll(hist0, -1, 0) + np.roll(hist0, 1, 1) + np.roll(hist0, -1, 1)) / 5.0
        gx, gy = np.gradient(hist)
        ix = np.clip((x / W * 32).astype(int), 0, 31)
        iy = np.clip((y / H * 18).astype(int), 0, 17)
        ax -= gx[ix, iy] * S(320)                        # seeds politely spread out instead of piling up
        ay -= gy[ix, iy] * S(320)
        self.sdens[a] = hist[ix, iy]
        m = S(140)                                      # soft walls keep the cloud on stage
        ax += np.clip(m - x, 0, None) * 9.0 - np.clip(x - (W - m), 0, None) * 9.0
        ay += np.clip(m - y, 0, None) * 9.0 - np.clip(y - (H - m), 0, None) * 9.0
        vx += ax * dt
        vy += ay * dt
        sp = np.hypot(vx, vy)
        lim = S(520)
        over = sp > lim
        if over.any():
            vx[over] *= lim / sp[over]
            vy[over] *= lim / sp[over]
        x += vx * dt
        y += vy * dt
        lo, hi = S(20), W - S(20)
        bl, bh = x < lo, x > hi
        vx[bl], x[bl] = np.abs(vx[bl]) * 0.6, lo
        vx[bh], x[bh] = -np.abs(vx[bh]) * 0.6, hi
        bt, bb = y < S(20), y > H - S(30)
        vy[bt], y[bt] = np.abs(vy[bt]) * 0.6, S(20)
        vy[bb], y[bb] = -np.abs(vy[bb]) * 0.6, H - S(30)
        tilt = np.clip(-0.0 + vx * 0.0045 + np.sin(t * 1.3 + self.sphase[a]) * 0.12, -1.25, 1.25)
        sw = self.sswing[a]
        sw += (tilt - sw) * min(1.0, 4.0 * dt)
        self.sx[a], self.sy[a], self.svx[a], self.svy[a], self.sswing[a] = x, y, vx, vy, sw
        dead = self.sage[a] > self.slife[a]
        if dead.any():
            idx = np.nonzero(a)[0]
            self.alive[idx[dead]] = False

    # ------------------------------------------------------------------ draw
    def _background(self, surf):
        W, H = self.W, self.H
        if self._bg is None or self._bg.get_width() != W:
            y = np.linspace(0, 1, H)[None, :, None]
            top, mid, bot = np.array([3, 5, 18]), np.array([9, 24, 46]), np.array([4, 16, 18])
            col = np.where(y < 0.64, top + (mid - top) * (y / 0.64), mid + (bot - mid) * ((y - 0.64) / 0.36))
            self._bg = pygame.surfarray.make_surface(np.ascontiguousarray(np.repeat(col, W, axis=0).astype(np.uint8)))
        surf.blit(self._bg, (0, 0))

    def _stalk(self, surf, h, t):
        s = config.SCALE
        side = 1 if h.x < self.W / 2 else -1
        base = (h.x + side * S(40), self.H + 6)
        sway = math.sin(t * 0.6 + h.phase) * S(9)
        ctrl = ((base[0] + h.x) / 2 + side * S(46) + sway * 0.5, (base[1] + h.y) / 2)
        pts = []
        for k in range(16):
            u = k / 15
            pts.append((int((1 - u) ** 2 * base[0] + 2 * (1 - u) * u * ctrl[0] + u * u * (h.x + sway * 0.3)),
                        int((1 - u) ** 2 * base[1] + 2 * (1 - u) * u * ctrl[1] + u * u * (h.y + h.R * 0.15))))
        pygame.draw.lines(surf, (22, 70, 56), False, pts, max(3, int(S(6) * h.R / S(120))))
        pygame.draw.lines(surf, (80, 190, 150), False, pts, 1)

    def _draw_head(self, surf, h, t):
        s = config.SCALE
        cx = h.x + math.sin(t * 0.6 + h.phase) * S(6) + random.uniform(-1, 1) * S(4) * h.shake
        cy = h.y + random.uniform(-1, 1) * S(4) * h.shake
        R = h.R * (0.55 + 0.45 * h.grow)
        shown = int(h.N * min(1.0, 0.15 + h.grow))
        self.r.glow(surf, (cx, cy), R * 2.6, (110, 170, 255), 0.30)
        self.r.glow(surf, (cx, cy), R * 1.5, (200, 235, 255), 0.22)
        v = self._rot(h, t)
        order = np.argsort(v[:, 2])
        for i in order:
            if not h.att[i] or i >= shown:
                continue
            x, y, z = v[i]
            L = R * h.len[i]
            tx, ty = cx + x * L, cy + y * L
            lv = 1 if z > 0.25 else (2 if z > -0.2 else 3)
            if h.grow < 1.0:
                lv = min(3, lv + 1)
            shade = int(60 + 150 * (z * 0.5 + 0.5))
            pygame.draw.line(surf, (shade // 2, shade * 3 // 4, shade), (int(cx + x * R * 0.1), int(cy + y * R * 0.1)),
                             (int(tx), int(ty)), 1)
            deg = math.degrees(math.atan2(y, x)) + 90
            spr = sprite(h.tip_idx, 0, deg, lv, False)
            surf.blit(spr, (int(tx - spr.get_width() / 2), int(ty - spr.get_height() / 2)), special_flags=pygame.BLEND_ADD)
        if h.att.sum() < 0.3 * h.N:
            for k in range(16):
                a = k / 16 * math.tau
                pygame.draw.circle(surf, (110, 135, 120), (int(cx + math.cos(a) * R * 0.09), int(cy + math.sin(a) * R * 0.09)), max(1, int(S(2))))
            self.r.glow(surf, (cx, cy), R * 0.5, (160, 210, 255), 0.18)

    def draw(self, surf):
        W, H, s, t = self.W, self.H, config.SCALE, self.elapsed
        self._background(surf)
        self.r.glow(surf, (W * 0.82, H * 0.13), W * 0.36, (45, 75, 130), 0.4)                    # moonlight
        self.r.glow(surf, (self.heads[0].x, self.heads[0].y), H * 0.75, (30, 60, 120), 0.5)      # backlight of the hero head
        for bx, by, br, ph, col in self.bokeh:
            self.r.glow(surf, (bx * W + math.sin(t * 0.1 + ph) * 30, by * H * 0.75), br * s, col, 0.30)
        for h in sorted(self.heads, key=lambda q: q.R):
            self._stalk(surf, h, t)
        for h in sorted(self.heads, key=lambda q: q.R):
            self._draw_head(surf, h, t)
        # motes
        for mx, my, ph, sz in self.mote:
            tw = 0.5 + 0.5 * math.sin(t * 1.7 + ph * 3)
            lv = 0 if tw > 0.75 else (1 if tw > 0.45 else 2)
            spr = mote_sprite((5, 8, 12)[int(sz)], lv)
            surf.blit(spr, (int(mx - spr.get_width() / 2), int(my - spr.get_height() / 2)), special_flags=pygame.BLEND_ADD)
        # seeds
        idx = np.nonzero(self.alive & (self.sage > 0))[0]
        for i in idx:
            x, y = self.sx[i], self.sy[i]
            if x < -80 or x > W + 80 or y < -100 or y > H + 80:
                continue
            age, life = self.sage[i], self.slife[i]
            b = min(1.0, age / 0.6) * min(1.0, (life - age) / 5.0)
            b *= 0.62 + 0.24 * math.sin(t * 3.1 + self.sphase[i]) + self.sglow[i] * 0.5
            lv = 0 if b > 0.78 else (1 if b > 0.5 else (2 if b > 0.28 else (3 if b > 0.1 else -1)))
            if lv < 0:
                continue
            dn = self.sdens[i]                           # dense clumps are dimmed so they never blow out to white
            if dn > 5:
                lv = min(3, lv + (1 if dn < 9 else 2))
            spr = sprite(int(self.ssize[i]), int(self.skind[i]), math.degrees(self.sswing[i]), lv, True)
            surf.blit(spr, (int(x - spr.get_width() / 2), int(y - spr.get_height() / 2)), special_flags=pygame.BLEND_ADD)
        for x, y, r, mr, life, ml in self.rings:
            f = (life / ml) ** 1.5
            if f > 0.06:
                col = (int(150 * f), int(210 * f), int(255 * f))
                pygame.draw.circle(surf, col, (int(x), int(y)), int(r), max(1, int(S(3) * f + 1)))
                if r > S(30):
                    pygame.draw.circle(surf, tuple(int(c * 0.4) for c in col), (int(x), int(y)), int(r * 0.9), 1)
        for bx, bh, ph, depth in self.blades:                                # foreground grass
            x = int(bx * W)
            sway = math.sin(t * (0.8 + depth) + ph) * 14 * s * bh * 6
            pygame.draw.line(surf, (6 + int(10 * depth), 26 + int(28 * depth), 26), (x, H), (int(x + sway), int(H - bh * H)), max(2, int(3 * s)))
        for p in self.input.all:
            self.r.glow(surf, p.palm, 100 * s, (150, 215, 255), 0.18)
        if self.wish_t > 0:
            f = min(1.0, self.wish_t / 1.0, (4.0 - self.wish_t) / 0.8)
            self.r.text(surf, "make a wish", 54, (W // 2, int(H * 0.82)), (int(190 * f), int(225 * f), int(255 * f)), glow=True)
        elif not self.touched and t < 12:
            f = 0.5 + 0.5 * math.sin(t * 2.2)
            self.r.text(surf, "blow on the dandelion", 30, (W // 2, int(H * 0.9)), (int(120 * f), int(160 * f), int(190 * f)), glow=False)
        self.draw_effects(surf)
