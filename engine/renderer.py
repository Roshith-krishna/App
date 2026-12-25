"""Drawing helpers: neon text/panels, glow sprites, animated synthwave background, cursors.
Sizes passed in are in 1280x720 design units and scaled automatically."""
import glob
import math
import os

import numpy as np
import pygame

import config


def S(v):
    return int(v * config.SCALE)


class Renderer:
    def __init__(self):
        self._fonts = {}
        self._text_cache = {}
        self._glow = {}
        self._panels = {}
        self._font_path = None
        files = sorted(glob.glob(os.path.join(config.BASE_DIR, "assets", "fonts", "*.ttf")))
        if files:
            self._font_path = files[0]
        self._sky = None
        self._stars = np.random.random((90, 3))
        self.t = 0.0

    # ----------------------------------------------------------------- text
    def font(self, size):
        px = max(8, S(size))
        f = self._fonts.get(px)
        if f is None:
            f = pygame.font.Font(self._font_path, px)
            self._fonts[px] = f
        return f

    def text_surface(self, s, size, color, glow=True):
        key = (s, size, color, glow, config.W)
        img = self._text_cache.get(key)
        if img is not None:
            return img
        base = self.font(size).render(s, True, color)
        if glow:
            pad = max(6, S(size * 0.5))
            w, h = base.get_width() + 2 * pad, base.get_height() + 2 * pad
            layer = pygame.Surface((w, h), pygame.SRCALPHA)
            layer.blit(base, (pad, pad))
            small = pygame.transform.smoothscale(layer, (max(1, w // 5), max(1, h // 5)))
            blur = pygame.transform.smoothscale(small, (w, h))
            img = pygame.Surface((w, h), pygame.SRCALPHA)
            img.blit(blur, (0, 0))
            img.blit(blur, (0, 0))
            img.blit(layer, (0, 0))
        else:
            img = base
        if len(self._text_cache) > 400:
            self._text_cache.clear()
        self._text_cache[key] = img
        return img

    def text(self, surf, s, size, pos, color=config.WHITE, anchor="center", glow=True):
        img = self.text_surface(str(s), size, tuple(color), glow)
        r = img.get_rect()
        setattr(r, {"center": "center", "left": "midleft", "right": "midright",
                    "top": "midtop", "topleft": "topleft", "topright": "topright",
                    "bottom": "midbottom"}[anchor], (int(pos[0]), int(pos[1])))
        surf.blit(img, r)
        return r

    # ----------------------------------------------------------------- glow
    def glow(self, surf, pos, radius, color, intensity=1.0):
        """Additive radial glow. Sprites are cached per (radius bucket, colour, intensity level), so a
        frame never copies or re-dims a sprite - this used to be the most expensive call in the scenes."""
        radius = int(radius)
        step = 4 if radius < 120 else (8 if radius < 300 else 24)
        r = max(4, (radius // step) * step)
        q = int(round(max(0.0, min(1.0, intensity)) * 12))
        if q <= 0:
            return
        key = (r, color, q)
        spr = self._glow.get(key)
        if spr is None:
            yy, xx = np.mgrid[-r:r, -r:r]
            d = np.sqrt(xx * xx + yy * yy) / r
            a = np.clip(1.0 - d, 0.0, 1.0) ** 2
            arr = (a[..., None] * (np.array(color, np.float64) * (q / 12.0))).astype(np.uint8)
            spr = pygame.surfarray.make_surface(np.ascontiguousarray(arr.swapaxes(0, 1)))
            self._glow_bytes = getattr(self, "_glow_bytes", 0) + 12 * r * r
            if self._glow_bytes > 160 * 1024 * 1024:
                self._glow.clear()
                self._glow_bytes = 12 * r * r
            self._glow[key] = spr
        surf.blit(spr, (int(pos[0]) - r, int(pos[1]) - r), special_flags=pygame.BLEND_ADD)

    def neon_circle(self, surf, pos, radius, color, width=4, glow=True):
        if glow:
            self.glow(surf, pos, radius * 1.9, color, 0.55)
        pygame.draw.circle(surf, color, (int(pos[0]), int(pos[1])), int(radius), max(1, S(width)))

    def panel(self, surf, rect, color, fill_alpha=40, border=3, radius=16):
        rect = pygame.Rect(rect)
        key = (rect.w, rect.h, color, fill_alpha, border, radius)
        img = self._panels.get(key)
        if img is None:
            img = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
            pygame.draw.rect(img, (*color, fill_alpha), (0, 0, rect.w, rect.h), border_radius=S(radius))
            if border:
                pygame.draw.rect(img, (*color, 255), (0, 0, rect.w, rect.h), S(border),
                                 border_radius=S(radius))
            if len(self._panels) > 200:
                self._panels.clear()
            self._panels[key] = img
        surf.blit(img, rect.topleft)

    def progress_ring(self, surf, pos, radius, frac, color, width=6):
        if frac <= 0:
            return
        n = max(3, int(40 * frac))
        pts = [(pos[0] + math.cos(-math.pi / 2 + math.tau * frac * i / n) * radius,
                pos[1] + math.sin(-math.pi / 2 + math.tau * frac * i / n) * radius)
               for i in range(n + 1)]
        pygame.draw.lines(surf, color, False, pts, max(2, S(width)))

    # ----------------------------------------------------------- background
    def _make_sky(self):
        W, H = config.W, config.H
        y = np.linspace(0, 1, H)[:, None]
        hor = 0.55
        glow = np.exp(-((y - hor) / 0.22) ** 2)
        r = 6 + 70 * glow
        g = 6 + 14 * glow
        b = 18 + 80 * glow
        arr = np.repeat(np.stack([r, g, b], axis=-1), W, axis=1).astype(np.uint8)   # (H,W,3)
        self._sky = pygame.surfarray.make_surface(np.ascontiguousarray(arr.swapaxes(0, 1)))

    def background(self, surf, dt=0.0, intensity=1.0):
        """Quiet charcoal canvas shared by presentation screens."""
        self.t += dt
        W, H = config.W, config.H
        surf.fill((10, 13, 17))
        # Subtle structural rules keep text readable on a projected wall.
        pygame.draw.line(surf, (24, 30, 36), (0, S(112)), (W, S(112)), 1)
        pygame.draw.line(surf, (24, 30, 36), (0, H - S(54)), (W, H - S(54)), 1)

    # -------------------------------------------------------------- cursors
    def cursor(self, surf, p, show_label=True):
        col = p.color
        x, y = int(p.tip[0]), int(p.tip[1])
        dim = 0.35 if p.lost else 1.0
        c = tuple(int(v * dim) for v in col)
        tr = p.trail
        for i in range(1, len(tr)):
            f = i / len(tr)
            pygame.draw.line(surf, tuple(int(v * f * dim * 0.8) for v in col),
                             (int(tr[i - 1][0]), int(tr[i - 1][1])), (int(tr[i][0]), int(tr[i][1])),
                             max(1, int(S(8) * f)))
        self.glow(surf, (x, y), S(46), col, 0.7 * dim)
        if p.pinching:
            pygame.draw.circle(surf, c, (x, y), S(15))
        else:
            pygame.draw.circle(surf, c, (x, y), S(20), max(2, S(4)))
            pygame.draw.circle(surf, (255, 255, 255), (x, y), max(2, S(4)))
        if p.lost:
            pygame.draw.circle(surf, c, (x, y), S(30), 1)
        if show_label:
            self.text(surf, f"P{p.id + 1}", 20, (x, y - S(38)), c, glow=False)
