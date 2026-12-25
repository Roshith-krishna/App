"""Lightweight visual effects shared by all games: particle bursts, score popups,
shockwave rings, drifting sparkle dust, and cached NumPy/Pygame glow generators.

All heavy glow/blur surfaces are pre-rendered once and cached so runtime draws stay
strictly blit-based for smooth 60 FPS CPU performance.
"""
import math

import numpy as np
import pygame

import config


def _clamp_u8(x):
    return int(max(0, min(255, x)))


def rgb_array_to_surface(arr):
    """Convert an (H, W, 3) uint8 NumPy array to a Pygame Surface (additive-ready)."""
    return pygame.surfarray.make_surface(np.ascontiguousarray(arr.swapaxes(0, 1)))


def make_radial_glow(radius, color, power=2.2, core_white=0.0, ring=0.0):
    """Pre-render a smooth radial glow surface suitable for BLEND_ADD blitting.

    Args:
        radius: half-width/height in pixels.
        color: (R, G, B) tuple in 0..255.
        power: falloff exponent (higher = tighter glow).
        core_white: 0..1 hot white center boost.
        ring: 0..1 optional subtle halo ring near d ~ 0.65.
    """
    r = max(4, int(radius))
    yy, xx = np.mgrid[-r:r, -r:r].astype(np.float32)
    d = np.sqrt(xx * xx + yy * yy) / float(r)
    base = np.clip(1.0 - d, 0.0, 1.0) ** power
    if ring > 0.0:
        base = base + ring * np.exp(-((d - 0.65) / 0.12) ** 2)
    col = np.array(color, dtype=np.float32)[None, None, :]
    rgb = base[..., None] * col
    if core_white > 0.0:
        core = np.clip(1.0 - d * 2.4, 0.0, 1.0) ** 2.6
        rgb = rgb + (core * 255.0 * core_white)[..., None]
    return rgb_array_to_surface(np.clip(rgb, 0.0, 255.0).astype(np.uint8))


def make_neon_flare(radius, color, spikes=4):
    """Pre-render a soft star/cross corner flare for neon tube intersections."""
    r = max(6, int(radius))
    yy, xx = np.mgrid[-r:r, -r:r].astype(np.float32)
    d = np.sqrt(xx * xx + yy * yy) / float(r)
    ang = np.arctan2(yy, xx)
    radial = np.exp(-(d * 3.2) ** 2)
    rays = (np.abs(np.cos(ang * (spikes * 0.5))) ** 18) * np.exp(-d * 3.0)
    intensity = np.clip(radial * 0.9 + rays * 0.85, 0.0, 1.0)
    col = np.array(color, dtype=np.float32)[None, None, :]
    rgb = intensity[..., None] * col
    core = np.exp(-(d * 6.5) ** 2) * 255.0
    rgb = rgb + core[..., None]
    return rgb_array_to_surface(np.clip(rgb, 0.0, 255.0).astype(np.uint8))


def make_blur_glow(src_surf, scale_div=4, passes=2, tint=None):
    """Fast multi-pass box-like glow via smoothscale down/up (run at startup only)."""
    w, h = src_surf.get_size()
    sw, sh = max(2, w // scale_div), max(2, h // scale_div)
    work = src_surf.copy()
    for _ in range(passes):
        tiny = pygame.transform.smoothscale(work, (sw, sh))
        work = pygame.transform.smoothscale(tiny, (w, h))
    if tint is not None:
        work.fill((_clamp_u8(tint[0]), _clamp_u8(tint[1]), _clamp_u8(tint[2])),
                  special_flags=pygame.BLEND_MULT)
    return work


def make_gaussian_blur_surface(src_surf, sigma_passes=3, scale_div=4):
    """Alias for fast multi-pass blurred bloom surface (startup pre-render helper)."""
    return make_blur_glow(src_surf, scale_div=scale_div, passes=sigma_passes)


class ParticleBurst:
    """Fixed-size pool of fading sparks (no per-frame allocation of objects)."""

    def __init__(self, capacity=900):
        self.n = capacity
        self.pos = np.zeros((capacity, 2))
        self.vel = np.zeros((capacity, 2))
        self.life = np.zeros(capacity)
        self.maxlife = np.ones(capacity)
        self.size = np.ones(capacity)
        self.col = np.zeros((capacity, 3))
        self.grav = np.zeros(capacity)
        self._head = 0

    def emit(self, x, y, count, color, speed=320, angle=0.0, spread=math.tau,
             life=0.7, size=4, gravity=0.0):
        s = config.SCALE
        count = int(min(count, self.n))
        idx = (self._head + np.arange(count)) % self.n
        self._head = (self._head + count) % self.n
        a = angle + (np.random.random(count) - 0.5) * spread
        sp = speed * s * (0.35 + np.random.random(count) * 0.85)
        self.pos[idx] = (x, y)
        self.vel[idx, 0] = np.cos(a) * sp
        self.vel[idx, 1] = np.sin(a) * sp
        self.life[idx] = life * (0.6 + np.random.random(count) * 0.6)
        self.maxlife[idx] = self.life[idx]
        self.size[idx] = size * s * (0.6 + np.random.random(count) * 0.8)
        self.col[idx] = color
        self.grav[idx] = gravity * s

    def update(self, dt):
        alive = self.life > 0
        if not alive.any():
            return
        self.vel[alive, 1] += self.grav[alive] * dt
        self.pos[alive] += self.vel[alive] * dt
        self.vel[alive] *= max(0.0, 1.0 - 1.2 * dt)
        self.life[alive] -= dt

    def draw(self, surf):
        idx = np.nonzero(self.life > 0)[0]
        for i in idx:
            f = max(0.0, min(1.0, self.life[i] / self.maxlife[i]))
            c = self.col[i] * f
            pygame.draw.circle(surf, (_clamp_u8(c[0]), _clamp_u8(c[1]), _clamp_u8(c[2])),
                               (int(self.pos[i, 0]), int(self.pos[i, 1])),
                               max(1, int(self.size[i] * (0.4 + 0.6 * f))))

    def clear(self):
        self.life[:] = 0


class ShockwaveRings:
    """Expanding neon shockwave rings rendered with crisp core + additive soft halo."""

    def __init__(self, max_rings=24):
        self.max_rings = max_rings
        self.items = []

    def spawn(self, x, y, color, start_r=12, end_r=140, width=8, life=0.55):
        s = config.SCALE
        if len(self.items) >= self.max_rings:
            self.items.pop(0)
        self.items.append([float(x), float(y), tuple(color),
                           start_r * s, end_r * s, max(2, int(width * s)),
                           float(life), float(life)])

    def update(self, dt):
        if not self.items:
            return
        kept = []
        for it in self.items:
            it[6] -= dt
            if it[6] > 0:
                kept.append(it)
        self.items = kept

    def draw(self, surf):
        for x, y, col, r0, r1, w0, life, maxlife in self.items:
            t = 1.0 - life / maxlife
            ease = 1.0 - (1.0 - t) ** 3
            r = r0 + (r1 - r0) * ease
            fade = (1.0 - t) ** 1.6
            hw = max(1, int(r * 2 + w0 * 6))
            tmp = pygame.Surface((hw, hw))
            tmp.fill((0, 0, 0))
            cx = hw // 2
            outer = (_clamp_u8(col[0] * fade * 0.55),
                     _clamp_u8(col[1] * fade * 0.55),
                     _clamp_u8(col[2] * fade * 0.55))
            mid = (_clamp_u8(col[0] * fade),
                   _clamp_u8(col[1] * fade),
                   _clamp_u8(col[2] * fade))
            core = (_clamp_u8(255 * fade * 0.9),
                    _clamp_u8(255 * fade * 0.9),
                    _clamp_u8(255 * fade * 0.95))
            rad = max(2, int(r))
            pygame.draw.circle(tmp, outer, (cx, cx), rad, max(1, int(w0 * 2.6 * (1.0 - t * 0.5))))
            pygame.draw.circle(tmp, mid, (cx, cx), rad, max(1, int(w0 * 1.3 * (1.0 - t * 0.5))))
            pygame.draw.circle(tmp, core, (cx, cx), rad, max(1, int(w0 * 0.45 * (1.0 - t * 0.5))))
            surf.blit(tmp, (int(x) - cx, int(y) - cx), special_flags=pygame.BLEND_ADD)

    def clear(self):
        self.items.clear()


class SparkleDust:
    """Delicate drifting additive sparkle dust with sinusoidal curl drift & twinkle."""

    def __init__(self, capacity=420):
        self.n = capacity
        self.pos = np.zeros((capacity, 2), dtype=np.float32)
        self.vel = np.zeros((capacity, 2), dtype=np.float32)
        self.life = np.zeros(capacity, dtype=np.float32)
        self.maxlife = np.ones(capacity, dtype=np.float32)
        self.size = np.ones(capacity, dtype=np.float32)
        self.phase = np.zeros(capacity, dtype=np.float32)
        self.col = np.zeros((capacity, 3), dtype=np.float32)
        self._head = 0
        self._t = 0.0
        self._sprites = {}

    def _get_spark(self, r_px):
        r_px = max(3, int(r_px))
        spr = self._sprites.get(r_px)
        if spr is None:
            spr = make_radial_glow(r_px, (220, 248, 255), power=2.6, core_white=0.85)
            self._sprites[r_px] = spr
        return spr

    def emit(self, x, y, count=1, color=(210, 248, 255), speed=45.0,
             life=1.6, size=4.0, upward=18.0):
        s = config.SCALE
        count = int(min(count, self.n))
        idx = (self._head + np.arange(count)) % self.n
        self._head = (self._head + count) % self.n
        a = np.random.random(count) * math.tau
        sp = speed * s * (0.2 + np.random.random(count) * 0.9)
        self.pos[idx, 0] = x
        self.pos[idx, 1] = y
        self.vel[idx, 0] = np.cos(a) * sp
        self.vel[idx, 1] = np.sin(a) * sp - upward * s
        self.life[idx] = life * (0.55 + np.random.random(count) * 0.85)
        self.maxlife[idx] = self.life[idx]
        self.size[idx] = size * s * (0.6 + np.random.random(count) * 0.9)
        self.phase[idx] = np.random.random(count) * math.tau
        self.col[idx] = color

    def update(self, dt):
        self._t += dt
        alive = self.life > 0
        if not alive.any():
            return
        t = self._t
        ph = self.phase[alive]
        s = config.SCALE
        # Gentle curl-like swirl drift + light upward buoyancy
        self.vel[alive, 0] += np.sin(t * 2.1 + ph + self.pos[alive, 1] * 0.012) * 26.0 * s * dt
        self.vel[alive, 1] += (np.cos(t * 1.7 + ph + self.pos[alive, 0] * 0.010) * 18.0 - 12.0) * s * dt
        self.vel[alive] *= max(0.0, 1.0 - 1.6 * dt)
        self.pos[alive] += self.vel[alive] * dt
        self.life[alive] -= dt

    def draw(self, surf):
        idx = np.nonzero(self.life > 0)[0]
        if len(idx) == 0:
            return
        t = self._t
        for i in idx:
            f = max(0.0, min(1.0, self.life[i] / self.maxlife[i]))
            twinkle = 0.55 + 0.45 * math.sin(t * 7.5 + self.phase[i])
            alpha = math.sin(f * math.pi) * twinkle
            if alpha <= 0.04:
                continue
            x, y = int(self.pos[i, 0]), int(self.pos[i, 1])
            sz = max(2, int(self.size[i] * (0.55 + 0.45 * f)))
            c = self.col[i] * alpha
            cr, cg, cb = _clamp_u8(c[0]), _clamp_u8(c[1]), _clamp_u8(c[2])
            if sz >= 4:
                spr = self._get_spark(sz * 2).copy()
                spr.fill((cr, cg, cb), special_flags=pygame.BLEND_MULT)
                r = spr.get_width() // 2
                surf.blit(spr, (x - r, y - r), special_flags=pygame.BLEND_ADD)
            pygame.draw.circle(surf, (min(255, cr + 60), min(255, cg + 60), min(255, cb + 60)),
                               (x, y), max(1, int(sz * 0.38)))

    def clear(self):
        self.life[:] = 0


class Popups:
    """Floating '+10' style texts."""

    def __init__(self, renderer):
        self.r = renderer
        self.items = []

    def add(self, text, x, y, color=config.WHITE, size=44, life=0.9):
        self.items.append([text, float(x), float(y), color, size, life, life])

    def update(self, dt):
        for it in self.items:
            it[2] -= 70 * config.SCALE * dt
            it[5] -= dt
        self.items = [it for it in self.items if it[5] > 0]

    def draw(self, surf):
        for text, x, y, color, size, life, maxlife in self.items:
            f = max(0.0, life / maxlife)
            c = (_clamp_u8(color[0] * f), _clamp_u8(color[1] * f), _clamp_u8(color[2] * f))
            self.r.text(surf, text, size, (x, y), c, glow=False)

    def clear(self):
        self.items.clear()
