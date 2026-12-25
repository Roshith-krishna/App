"""Physics Rain - glowing balls fall like real objects; bounce them off your hands, ramps you
draw in the air (pinch + drag) and bright yellow sticky notes stuck on the wall."""
import math
import random

import numpy as np
import pygame

import config
from games.base import Game
from vision.objects import detect_notes

BALL_COLORS = [config.CYAN, config.MAGENTA, config.PURPLE, config.GREEN, config.WHITE, (80, 140, 255)]
STROKE_LIFE = 12.0
RESTITUTION = 0.80


class PhysicsRain(Game):
    key = "physics_rain"
    title = "Physics Rain"
    players = 1
    scene = True
    badge = "INTERACTIVE ART"
    color = config.GREEN
    tagline = "Real physics on a flat wall."
    instructions = ["Balls bounce off your hands like real objects",
                    "PINCH and drag to draw a ramp in the air",
                    "Stick a bright YELLOW note on the wall - the balls bounce off it too"]
    N = 46

    def reset(self):
        super().reset()
        n, W, H, s = self.N, self.W, self.H, config.SCALE
        self.pos = np.column_stack([np.random.uniform(0, W, n), np.random.uniform(-H, 0, n)])
        self.vel = np.zeros((n, 2))
        self.rad = np.random.uniform(9, 16, n) * s
        self.cidx = np.random.randint(0, len(BALL_COLORS), n)
        self.strokes = []           # dict(pts=[...], age=0.0)
        self.cur = {}               # pointer id -> stroke being drawn
        self.notes = []
        self.notes_t = 0.0
        self.frame_i = 0
        self.snd_t = 0.0
        self.note_mode = self.input.mode == "camera" and self.ctx.pipeline is not None
        self._want(self.note_mode)

    def _want(self, flag):
        pl = self.ctx.pipeline
        if pl is not None:
            pl.set_want_frame(flag, "physics_rain")

    def close(self):
        self._want(False)

    def scores_to_show(self):
        return []

    def hud_lines(self):
        return [f"STICKY NOTES: {'ON' if self.note_mode else 'OFF'}  (N)",
                f"RAMPS: {len(self.strokes)}"]

    def handle_event(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_n:
            self.note_mode = not self.note_mode
            self._want(self.note_mode)
            if not self.note_mode:
                self.notes = []

    # ---------------------------------------------------------------- physics
    def _hit_sound(self, strength):
        if strength > 120 * config.SCALE and self.elapsed - self.snd_t > 0.05:
            self.snd_t = self.elapsed
            self.audio.play("bounce", min(0.35, strength / (4000 * config.SCALE)))

    def _collide_segment(self, a, b, extra=0.0):
        ab = b - a
        L2 = float(ab @ ab)
        if L2 < 1e-6:
            return
        t = np.clip(((self.pos - a) @ ab) / L2, 0.0, 1.0)
        closest = a + ab * t[:, None]
        d = self.pos - closest
        dist = np.sqrt((d * d).sum(axis=1))
        hit = dist < (self.rad + extra)
        if not hit.any():
            return
        idx = np.nonzero(hit)[0]
        dd = dist[idx]
        n = d[idx] / np.maximum(dd, 1e-6)[:, None]
        degenerate = dd < 1e-6
        if degenerate.any():
            n[degenerate] = (0.0, -1.0)
        self.pos[idx] += n * (self.rad[idx] + extra - dd)[:, None]
        vn = (self.vel[idx] * n).sum(axis=1)
        m = vn < 0
        if m.any():
            self.vel[idx[m]] -= ((1 + RESTITUTION) * vn[m])[:, None] * n[m]
            self._hit_sound(float(-vn[m].max()))

    def _collide_circle(self, c, R, v):
        d = self.pos - c
        dist = np.sqrt((d * d).sum(axis=1))
        hit = dist < (self.rad + R)
        if not hit.any():
            return
        idx = np.nonzero(hit)[0]
        dd = dist[idx]
        n = d[idx] / np.maximum(dd, 1e-6)[:, None]
        n[dd < 1e-6] = (0.0, -1.0)
        self.pos[idx] = c + n * (self.rad[idx] + R + 0.5)[:, None]
        rel = self.vel[idx] - v
        vn = (rel * n).sum(axis=1)
        m = vn < 0
        if m.any():
            rel[m] -= ((1 + RESTITUTION) * vn[m])[:, None] * n[m]
            self.vel[idx] = rel + v * 0.6
            self._hit_sound(float(-vn[m].max()))

    def _segments(self):
        segs = []
        for st in self.strokes:
            pts = st["pts"]
            for i in range(1, len(pts)):
                segs.append((np.array(pts[i - 1], np.float64), np.array(pts[i], np.float64)))
        for poly in self.notes:
            for i in range(len(poly)):
                segs.append((poly[i], poly[(i + 1) % len(poly)]))
        return segs

    def update(self, dt):
        W, H, s = self.W, self.H, config.SCALE
        self.frame_i += 1
        # --- drawing ramps with pinch + drag
        for p in self.input.active:
            st = self.cur.get(p.id)
            if p.pinch_down or (p.pinching and st is None):
                st = {"pts": [tuple(p.tip)], "age": 0.0}
                self.cur[p.id] = st
                self.strokes.append(st)
                if len(self.strokes) > 14:
                    self.strokes.pop(0)
            elif p.pinching and st is not None:
                lx, ly = st["pts"][-1]
                if math.hypot(p.tip[0] - lx, p.tip[1] - ly) > 18 * s:
                    st["pts"].append((float(p.tip[0]), float(p.tip[1])))
            if (p.pinch_up or not p.pinching) and st is not None:
                self.cur.pop(p.id, None)
        for pid in [k for k in self.cur if not any(p.id == k for p in self.input.active)]:
            self.cur.pop(pid)
        for st in self.strokes:
            st["age"] += dt
        self.strokes = [st for st in self.strokes if st["age"] < STROKE_LIFE and
                        (len(st["pts"]) > 1 or st in self.cur.values())]
        # --- sticky notes from the camera (every 4th frame)
        pl = self.ctx.pipeline
        if self.note_mode and pl is not None and self.frame_i % 4 == 0:
            frame = pl.debug_frame()
            if frame is not None:
                found = detect_notes(frame, self.ctx.calib, W, H)
                if found or self.elapsed - self.notes_t > 0.6:
                    self.notes = found
                    self.notes_t = self.elapsed
        # --- integrate with 2 substeps
        segs = self._segments()
        circles = []
        for p in self.input.all:
            if not p.pinching:
                circles.append((p.palm, 72 * s, p.palm_vel))
            circles.append((p.tip, 20 * s, p.vel))
        h = dt / 2
        for _ in range(2):
            self.vel[:, 1] += 900 * s * h
            self.pos += self.vel * h
            for a, b in segs:
                self._collide_segment(a, b, 3 * s)
            for c, R, v in circles:
                self._collide_circle(np.asarray(c, np.float64), R, np.asarray(v, np.float64))
        self.pos[:, 0] = np.clip(self.pos[:, 0], 0, W)       # side walls keep the rain on stage
        sp = np.sqrt((self.vel * self.vel).sum(axis=1))
        fast = sp > 1500 * s
        if fast.any():
            self.vel[fast] *= (1500 * s / sp[fast])[:, None]
        gone = self.pos[:, 1] > H + 40 * s
        k = int(gone.sum())
        if k:
            self.pos[gone] = np.column_stack([np.random.uniform(0, W, k), np.random.uniform(-120, -20, k)])
            self.vel[gone] = np.column_stack([np.random.uniform(-40, 40, k), np.zeros(k)]) * s

    # ------------------------------------------------------------------- draw
    def draw(self, surf, clear=True):
        W, H, s = self.W, self.H, config.SCALE
        if clear:
            surf.fill((3, 4, 14))
        for st in self.strokes:
            pts = st["pts"]
            if len(pts) < 2:
                continue
            f = min(1.0, (STROKE_LIFE - st["age"]) / 2.0)
            col = (int(120 * f), int(255 * f), int(255 * f))
            ipts = [(int(x), int(y)) for x, y in pts]
            pygame.draw.lines(surf, col, False, ipts, max(3, int(7 * s)))
            self.r.glow(surf, ipts[len(ipts) // 2], 60 * s, config.CYAN, 0.25 * f)
        for poly in self.notes:
            pts = [(int(x), int(y)) for x, y in poly]
            pygame.draw.polygon(surf, config.YELLOW, pts, max(3, int(5 * s)))
            cx, cy = np.mean(poly, axis=0)
            self.r.glow(surf, (cx, cy), 120 * s, config.YELLOW, 0.35)
        sp = self.vel * 0.018
        for i in range(self.N):
            x, y = self.pos[i]
            if y < -20 or y > H + 20:
                continue
            col = BALL_COLORS[self.cidx[i]]
            r = int(self.rad[i])
            pygame.draw.line(surf, tuple(int(c * 0.5) for c in col), (int(x), int(y)),
                             (int(x - sp[i, 0]), int(y - sp[i, 1])), max(2, r))
            self.r.glow(surf, (x, y), r * 2.8, col, 0.5)
            pygame.draw.circle(surf, col, (int(x), int(y)), r)
            pygame.draw.circle(surf, (255, 255, 255), (int(x - r * 0.3), int(y - r * 0.3)), max(1, r // 4))
        for p in self.input.all:
            if not p.pinching:
                self.r.neon_circle(surf, p.palm, 72 * s, p.color, 3, glow=False)
        self.draw_effects(surf)
