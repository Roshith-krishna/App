"""Butterflies - luminous cyan-white butterflies float across the dark wall.

Designed for physical projection onto a beige/white wall: the background stays
near-black so only the multi-pass glowing butterflies, soft wing venation, subtle
lavender-blue rim tint, and drifting sparkle dust pop brightly.
"""
import math
import random

import numpy as np
import pygame

import config
from engine.effects import SparkleDust, make_blur_glow, make_radial_glow
from games.base import Game

MAX_PER_HAND = 10

# Luminous cyan-white palette tuned for physical beige/white walls
BUTTERFLY_TINTS = [
    # (core_rgb, inner_cyan, rim_tint, glow_rgb)
    ((250, 255, 255), (150, 240, 255), (175, 165, 255), (85, 215, 255)),
    ((245, 254, 255), (125, 232, 255), (160, 185, 255), (70, 200, 255)),
    ((255, 255, 255), (175, 248, 255), (195, 175, 255), (110, 225, 255)),
    ((242, 252, 255), (140, 226, 255), (145, 175, 255), (65, 195, 255)),
]


def _cubic_bezier(p0, p1, p2, p3, n=18):
    pts = []
    for i in range(n + 1):
        t = i / float(n)
        u = 1.0 - t
        x = (u**3) * p0[0] + 3 * (u**2) * t * p1[0] + 3 * u * (t**2) * p2[0] + (t**3) * p3[0]
        y = (u**3) * p0[1] + 3 * (u**2) * t * p1[1] + 3 * u * (t**2) * p2[1] + (t**3) * p3[1]
        pts.append((x, y))
    return pts


def _build_wing_polygons(cx, cy, s, side):
    """Organic rounded forewing & hindwing contours (oriented facing UP = -Y)."""
    def p(dx, dy):
        return (cx + side * dx * s, cy + dy * s)

    # Forewing (swept rounded tear-drop petal)
    fw = (
        _cubic_bezier(p(0.03, -0.04), p(0.32, -0.58), p(0.92, -0.78), p(1.04, -0.44), 14)
        + _cubic_bezier(p(1.04, -0.44), p(1.12, -0.18), p(0.88, 0.14), p(0.56, 0.16), 12)[1:]
        + _cubic_bezier(p(0.56, 0.16), p(0.30, 0.18), p(0.12, 0.10), p(0.03, -0.04), 8)[1:]
    )
    # Hindwing (delicate rounded scalloped lower petal)
    hw = (
        _cubic_bezier(p(0.03, 0.02), p(0.34, 0.06), p(0.72, 0.14), p(0.74, 0.42), 12)
        + _cubic_bezier(p(0.74, 0.42), p(0.76, 0.72), p(0.52, 0.90), p(0.28, 0.76), 12)[1:]
        + _cubic_bezier(p(0.28, 0.76), p(0.14, 0.66), p(0.06, 0.38), p(0.03, 0.02), 8)[1:]
    )
    return fw, hw


def _build_butterfly_variant(tint, size_px=120):
    """Pre-render a single high-detail additive-ready butterfly template & its flap frames."""
    core_rgb, inner_cyan, rim_tint, glow_rgb = tint
    W = H = int(size_px)
    cx = cy = W // 2
    s = W * 0.33

    # Layer 1: translucent wing base + warm lavender-blue rim tint
    wing_layer = pygame.Surface((W, H), pygame.SRCALPHA)
    vein_layer = pygame.Surface((W, H), pygame.SRCALPHA)

    for side in (-1, 1):
        fw, hw = _build_wing_polygons(cx, cy, s, side)

        # Soft outer lavender-blue rim
        pygame.draw.polygon(wing_layer, (*rim_tint, 175), hw)
        pygame.draw.polygon(wing_layer, (*rim_tint, 195), fw)

        # Slightly inset luminous cyan body
        fw_in, hw_in = _build_wing_polygons(cx, cy, s * 0.87, side)
        pygame.draw.polygon(wing_layer, (*inner_cyan, 215), hw_in)
        pygame.draw.polygon(wing_layer, (*inner_cyan, 235), fw_in)

        # Hot white inner wing core near thorax
        fw_core, hw_core = _build_wing_polygons(cx, cy, s * 0.58, side)
        pygame.draw.polygon(wing_layer, (*core_rgb, 240), hw_core)
        pygame.draw.polygon(wing_layer, (*core_rgb, 250), fw_core)

        # Delicate semi-transparent wing venation curves
        def vp(dx, dy):
            return (cx + side * dx * s, cy + dy * s)

        vein_col = (255, 255, 255, 110)
        soft_vein = (*rim_tint, 95)
        for end in ((0.92, -0.40), (0.86, -0.14), (0.64, 0.04)):
            pts = _cubic_bezier(vp(0.06, -0.02), vp(end[0] * 0.45, end[1] * 0.55 - 0.08),
                                vp(end[0] * 0.80, end[1] * 0.85), vp(*end), 8)
            pygame.draw.lines(vein_layer, vein_col, False, pts, 1)
        for end in ((0.64, 0.34), (0.52, 0.62), (0.28, 0.66)):
            pts = _cubic_bezier(vp(0.05, 0.08), vp(end[0] * 0.48, end[1] * 0.42),
                                vp(end[0] * 0.80, end[1] * 0.78), vp(*end), 8)
            pygame.draw.lines(vein_layer, soft_vein, False, pts, 1)

        # Subtle luminous outer rim contour
        pygame.draw.lines(vein_layer, (*core_rgb, 155), True, fw, 1)
        pygame.draw.lines(vein_layer, (*inner_cyan, 125), True, hw, 1)

    wing_layer.blit(vein_layer, (0, 0))

    # Build a crisp RGB version for additive bloom pass (black background)
    bloom_src = pygame.Surface((W, H))
    bloom_src.fill((0, 0, 0))
    bloom_src.blit(wing_layer, (0, 0))

    halo_mid = make_blur_glow(bloom_src, scale_div=3, passes=2, tint=inner_cyan)
    halo_wide = make_blur_glow(bloom_src, scale_div=6, passes=3, tint=glow_rgb)

    # Pre-render body + delicate antennae (drawn un-foreshortened on top)
    body = pygame.Surface((W, H), pygame.SRCALPHA)
    bw = max(2, int(s * 0.11))
    # Abdomen & thorax
    pygame.draw.ellipse(body, (*core_rgb, 240),
                        (cx - bw // 2, cy - int(s * 0.24), bw, int(s * 0.50)))
    pygame.draw.ellipse(body, (*inner_cyan, 210),
                        (cx - max(1, bw // 3), cy + int(s * 0.16), max(2, (bw * 2) // 3), int(s * 0.44)))
    # Head
    pygame.draw.circle(body, (*core_rgb, 255), (cx, cy - int(s * 0.28)), max(2, int(s * 0.065)))
    # Curved antennae with tiny glowing tips
    for side in (-1, 1):
        ant = _cubic_bezier(
            (cx + side * s * 0.03, cy - s * 0.30),
            (cx + side * s * 0.10, cy - s * 0.52),
            (cx + side * s * 0.24, cy - s * 0.66),
            (cx + side * s * 0.32, cy - s * 0.72),
            10,
        )
        pygame.draw.lines(body, (*core_rgb, 190), False, ant, 1)
        pygame.draw.circle(body, (255, 255, 255, 235), (int(ant[-1][0]), int(ant[-1][1])), max(1, int(s * 0.028)))

    # Pre-composite wings + bloom onto additive-ready RGB surface
    composite = pygame.Surface((W, H))
    composite.fill((0, 0, 0))
    composite.blit(halo_wide, (0, 0), special_flags=pygame.BLEND_ADD)
    composite.blit(halo_mid, (0, 0), special_flags=pygame.BLEND_ADD)
    composite.blit(wing_layer, (0, 0))

    # Quantize flap frames (horizontal foreshortening of wings, body stays crisp)
    flap_frames = []
    steps = 11
    for i in range(steps):
        # Range 0.18 (wings nearly closed) -> 1.00 (fully spread)
        frac = 0.18 + 0.82 * (i / float(steps - 1))
        nw = max(4, int(W * frac))
        scaled = pygame.transform.smoothscale(composite, (nw, H))
        frame = pygame.Surface((W, H))
        frame.fill((0, 0, 0))
        frame.blit(scaled, (cx - nw // 2, 0))
        frame.blit(body, (0, 0))
        flap_frames.append(frame)

    return flap_frames


class Bf:
    __slots__ = (
        "x", "y", "vx", "vy", "phase", "variant", "size", "perch", "ox", "oy",
        "cool", "seed", "heading", "ang", "bank", "panic", "rest_wall_t",
        "wall_x", "wall_y", "flap_rate", "spark_timer",
    )

    def __init__(self, W, H, n_variants):
        self.x = random.uniform(W * 0.06, W * 0.94)
        self.y = random.uniform(H * 0.08, H * 0.90)
        self.heading = random.uniform(0, math.tau)
        self.vx = math.cos(self.heading) * 40.0 * config.SCALE
        self.vy = math.sin(self.heading) * 40.0 * config.SCALE
        self.phase = random.uniform(0, math.tau)
        self.variant = random.randrange(n_variants)
        self.size = random.uniform(0.58, 1.18) * config.SCALE
        self.perch = None
        self.ox = self.oy = 0.0
        self.cool = random.uniform(0.0, 1.5)
        self.seed = random.uniform(0, 100.0)
        self.ang = self.heading
        self.bank = 0.0
        self.panic = 0.0
        self.rest_wall_t = 0.0
        self.wall_x = self.x
        self.wall_y = self.y
        self.flap_rate = random.uniform(9.5, 13.0)
        self.spark_timer = random.uniform(0.05, 0.35)


class Butterflies(Game):
    key = "butterflies"
    title = "Butterflies"
    players = 1
    scene = True
    badge = "INTERACTIVE ART"
    color = config.CYAN
    tagline = "Luminous cyan-white butterflies floating on your wall."
    instructions = [
        "Hold an OPEN hand still - butterflies gently land on it",
        "Move or wave near them for a startled scatter and sparkle dust",
        "Pinch to release perched butterflies all at once",
    ]

    def reset(self):
        super().reset()
        self.dust = SparkleDust(capacity=480)
        self._build_assets()
        self.bf = [Bf(self.W, self.H, len(self._variants)) for _ in range(28)]
        self.landed = 0
        self._ambient_glow = make_radial_glow(max(24, int(90 * config.SCALE)), (55, 195, 255), power=2.6, core_white=0.15)
        self._hand_glow = make_radial_glow(max(28, int(115 * config.SCALE)), (70, 210, 255), power=2.4, core_white=0.05)

    def _build_assets(self):
        """Pre-render all butterfly flap frames once on startup (zero per-frame blur)."""
        base_px = max(72, min(148, int(116 * config.SCALE)))
        self._variants = [_build_butterfly_variant(tint, base_px) for tint in BUTTERFLY_TINTS]
        self._base_px = base_px

    def scores_to_show(self):
        return []

    def hud_lines(self):
        return [f"ON YOUR HANDS: {self.landed}"] if self.landed else []

    def _takeoff(self, b, dx=0.0, dy=-1.0, burst=True):
        b.perch = None
        b.rest_wall_t = 0.0
        b.cool = random.uniform(1.6, 2.8)
        b.panic = 1.0 if burst else 0.35
        d = math.hypot(dx, dy)
        if d < 1e-4:
            a = random.uniform(-math.pi * 0.85, -math.pi * 0.15)
            dx, dy = math.cos(a), math.sin(a)
        else:
            dx, dy = dx / d, dy / d
        sp = random.uniform(190, 360) * config.SCALE if burst else 95 * config.SCALE
        b.vx = dx * sp + random.uniform(-90, 90) * config.SCALE
        b.vy = dy * sp - random.uniform(80, 170) * config.SCALE
        self.dust.emit(b.x, b.y, count=7 if burst else 3,
                       color=(195, 244, 255), speed=95.0, life=1.35, size=3.8, upward=28.0)

    def _asym_flap(self, phase):
        """Asymmetrical wing-flap waveform: snappy downstroke, relaxed glide on upstroke."""
        s = math.sin(phase)
        # Skew sinusoidal curve slightly so wings spend more time spread during glide
        w = 0.5 + 0.5 * math.cos(phase - 0.38 * s)
        return 0.18 + 0.82 * (w ** 0.78)

    def update(self, dt):
        W, H, s, t = self.W, self.H, config.SCALE, self.elapsed
        ptrs = self.input.active
        welcome = [p for p in ptrs if self.is_open(p) and p.palm_speed < 340 * s] if ptrs else []
        counts = {}
        for b in self.bf:
            if b.perch is not None:
                counts[b.perch] = counts.get(b.perch, 0) + 1

        if any(p.pinch_down for p in ptrs):
            released = False
            for b in self.bf:
                if b.perch is not None:
                    self._takeoff(b, burst=True)
                    released = True
                elif b.rest_wall_t > 0:
                    self._takeoff(b, burst=False)
            if released:
                self.audio.play("pop", 0.45)

        for b in self.bf:
            b.cool = max(0.0, b.cool - dt)
            b.panic = max(0.0, b.panic - dt * 0.65)

            # 1) Perched on an open hand
            if b.perch is not None:
                p = self.input.player_pointer(b.perch, include_lost=False)
                if p is None or p.palm_speed > 560 * s or not self.is_open(p):
                    dx = (b.x - p.palm[0]) if p is not None else 0.0
                    dy = (b.y - p.palm[1]) if p is not None else -1.0
                    self._takeoff(b, dx, dy, burst=True)
                else:
                    tx = p.palm[0] + b.ox
                    ty = p.palm[1] + b.oy + math.sin(t * 2.4 + b.seed) * 2.5 * s
                    k = 1.0 - math.exp(-10.0 * dt)
                    b.x += (tx - b.x) * k
                    b.y += (ty - b.y) * k
                    # Slow breathing wing flaps while resting on hand
                    b.phase += (1.9 + 1.1 * math.sin(t * 1.4 + b.seed)) * dt
                    target_ang = -math.pi / 2 + math.sin(t * 0.9 + b.seed) * 0.24
                    diff = (target_ang - b.ang + math.pi) % math.tau - math.pi
                    b.ang += diff * min(1.0, 6.0 * dt)
                    b.bank *= max(0.0, 1.0 - 4.0 * dt)
                    continue

            # 2) Resting calmly on the wall itself (slow breathing flaps)
            if b.rest_wall_t > 0:
                b.rest_wall_t -= dt
                # Check if hand/mouse/occlusion passes near to startle it
                startled = False
                for p in ptrs:
                    dx, dy = b.x - p.palm[0], b.y - p.palm[1]
                    if dx * dx + dy * dy < (165 * s) ** 2:
                        self._takeoff(b, dx, dy, burst=True)
                        startled = True
                        break
                if startled:
                    continue
                b.phase += (1.45 + 0.55 * math.sin(t * 1.2 + b.seed)) * dt
                b.ang += math.sin(t * 0.6 + b.seed) * 0.06 * dt
                continue

            # 3) Free-flight swirling curl drift
            swirl = (
                math.sin(t * 0.72 + b.seed + b.y * 0.004)
                + 0.65 * math.sin(t * 1.37 + b.seed * 2.1 + b.x * 0.003)
            )
            b.heading += swirl * (1.25 + b.panic * 1.8) * dt

            # Gentle soft margin steering so swarm stays framed on the wall
            mx, my = 80 * s, 72 * s
            if b.x < mx or b.x > W - mx or b.y < my or b.y > H - my:
                target = math.atan2(H * 0.48 - b.y, W * 0.50 - b.x)
                diff = (target - b.heading + math.pi) % math.tau - math.pi
                b.heading += diff * 2.8 * dt

            base_sp = (82.0 + 18.0 * math.sin(t * 0.9 + b.seed)) * s
            dvx = math.cos(b.heading) * base_sp
            dvy = math.sin(b.heading) * base_sp

            # Attraction toward slow open hands
            if b.cool <= 0:
                for p in welcome:
                    dx, dy = p.palm[0] - b.x, p.palm[1] - b.y
                    dist = math.hypot(dx, dy) + 1e-6
                    if dist < 520 * s:
                        pull = 1.0 - dist / (520 * s)
                        dvx += (dx / dist) * pull * 260 * s
                        dvy += (dy / dist) * pull * 260 * s
                        if dist < 52 * s and counts.get(p.id, 0) < MAX_PER_HAND:
                            b.perch = p.id
                            counts[p.id] = counts.get(p.id, 0) + 1
                            a = random.uniform(0, math.tau)
                            rad = math.sqrt(random.random()) * 58 * s
                            b.ox, b.oy = math.cos(a) * rad, math.sin(a) * rad
                            self.dust.emit(b.x, b.y, count=6, color=(205, 248, 255),
                                           speed=75.0, life=1.2, size=3.4, upward=16.0)
                            break

            # Startled scatter when a hand/mouse/blob passes close or waves quickly
            for p in ptrs:
                dx, dy = b.x - p.palm[0], b.y - p.palm[1]
                dist = math.hypot(dx, dy) + 1e-6
                speed_f = min(1.8, p.palm_speed / max(1.0, 420.0 * s))
                trig_r = (140.0 + 130.0 * speed_f) * s
                if dist < trig_r:
                    f = 1.0 - dist / trig_r
                    if p.palm_speed > 260 * s or dist < 95 * s:
                        # Upward lift + radial burst + tangential swirl turbulence
                        tx_, ty_ = -dy / dist, dx / dist
                        swirl_dir = 1.0 if math.sin(b.seed) >= 0 else -1.0
                        dvx += (dx / dist * 580 + tx_ * swirl_dir * 260) * f * s
                        dvy += (dy / dist * 460 - 240 + ty_ * swirl_dir * 160) * f * s
                        if b.panic < 0.45 and f > 0.35:
                            b.panic = min(1.0, b.panic + 0.7)
                            self.dust.emit(b.x, b.y, count=5, color=(190, 242, 255),
                                           speed=110.0, life=1.35, size=3.5, upward=30.0)

            # Occasionally settle briefly on the physical wall for natural rhythm
            if b.panic <= 0.05 and b.cool <= 0 and random.random() < 0.0011:
                b.rest_wall_t = random.uniform(2.5, 6.0)
                b.wall_x, b.wall_y = b.x, b.y
                b.vx = b.vy = 0.0
                b.cool = 4.0
                continue

            # Aerodynamic damping & velocity blend
            k = min(1.0, (2.4 + b.panic * 2.2) * dt)
            prev_ang = b.ang
            b.vx += (dvx - b.vx) * k
            b.vy += (dvy - b.vy) * k
            # Subtle wingbeat bobbing lift
            lift = math.cos(b.phase) * 26.0 * s * (0.5 + b.panic)
            b.x += b.vx * dt
            b.y += (b.vy - lift * 0.45) * dt

            speed = math.hypot(b.vx, b.vy)
            if speed > 8.0 * s:
                target_ang = math.atan2(b.vy, b.vx)
                diff = (target_ang - b.ang + math.pi) % math.tau - math.pi
                b.ang += diff * min(1.0, 7.5 * dt)
                # Banking tilt responds to turn rate
                turn = (b.ang - prev_ang + math.pi) % math.tau - math.pi
                b.bank += (max(-0.45, min(0.45, turn * 4.5)) - b.bank) * min(1.0, 6.0 * dt)

            # Climb vs glide flap speed coupling (climbing flaps faster than descending glide)
            climb = max(-0.6, min(1.4, -b.vy / max(1.0, 140.0 * s)))
            flap_hz = b.flap_rate * (0.85 + 0.55 * max(0.0, climb) + 1.05 * b.panic)
            # Asymmetrical stroke rate: faster downstroke
            stroke_mod = 1.25 if math.sin(b.phase) > 0 else 0.78
            b.phase += flap_hz * stroke_mod * dt

            # Delicate trailing sparkle dust
            b.spark_timer -= dt
            if b.spark_timer <= 0:
                b.spark_timer = random.uniform(0.16, 0.42) if b.panic < 0.25 else random.uniform(0.05, 0.14)
                self.dust.emit(b.x, b.y, count=1, color=(185, 240, 255),
                               speed=22.0 + 38.0 * b.panic, life=1.35, size=2.9, upward=14.0)

        self.dust.update(dt)
        self.landed = sum(1 for b in self.bf if b.perch is not None)

    def draw(self, surf, clear=True):
        s = config.SCALE
        # Very clean dark background so ONLY the glowing butterflies pop on a physical wall
        if clear:
            surf.fill((2, 3, 7))

        # Very faint hand glow so users see where butterflies want to perch
        hw = self._hand_glow.get_width() // 2
        for p in self.input.all:
            if self.is_open(p):
                g = self._hand_glow.copy()
                g.fill((40, 48, 55), special_flags=pygame.BLEND_MULT)
                surf.blit(g, (int(p.palm[0]) - hw, int(p.palm[1]) - hw), special_flags=pygame.BLEND_ADD)

        # Delicate drifting sparkle dust behind & around the butterflies
        self.dust.draw(surf)

        # Draw butterflies sorted back-to-front by vertical depth
        aw = self._ambient_glow.get_width() // 2
        for b in sorted(self.bf, key=lambda q: q.size):
            flap = self._asym_flap(b.phase)
            frames = self._variants[b.variant]
            idx = int(round((flap - 0.18) / 0.82 * (len(frames) - 1)))
            idx = max(0, min(len(frames) - 1, idx))
            spr = frames[idx]

            # Subtle soft projection aura behind each butterfly
            surf.blit(self._ambient_glow, (int(b.x) - aw, int(b.y) - aw), special_flags=pygame.BLEND_ADD)

            # Rotate sprite so -Y aligns with flight direction + slight banking wobble
            deg = -math.degrees(b.ang + math.pi / 2) + math.degrees(b.bank) * 0.25
            sc = b.size * (0.94 + 0.08 * flap)
            rot = pygame.transform.rotozoom(spr, deg, sc)
            rw, rh = rot.get_size()
            surf.blit(rot, (int(b.x) - rw // 2, int(b.y) - rh // 2), special_flags=pygame.BLEND_ADD)

        self.draw_effects(surf)
