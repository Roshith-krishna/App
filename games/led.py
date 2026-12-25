"""Concert LED Wall - live camera person cutout with cartoon cel-shading and stage VFX.

Designed as a drop-in Spatial Arcade scene (no changes needed to vision/ or main.py):
- Grabs frames from the existing background VisionPipeline via set_want_frame().
- Isolates the person on CPU with OpenCV MOG2 background subtraction (plus optional
  MediaPipe SelfieSegmentation if installed) with zero internet dependency.
- Stylizes the person into bold cartoon / comic cel-shading with crisp ink outlines,
  neon glowing edge aura, motion afterimages, LED pixel-grid scanlines, sweeping stage
  laser beams, motion-reactive equalizer bars, and impact shockwaves/sparks.

Controls:
- Pinch / Click (or keys 1-4): cycle visual style presets
- Key B: recapture empty background (for MOG2 fallback)
- Key E: toggle subtle LED dot-matrix overlay
"""
import collections
import math

import cv2
import numpy as np
import pygame

import config
from engine.effects import ShockwaveRings, make_radial_glow
from games.base import Game

# Style presets: (name, primary_rgb, secondary_rgb, outline_rgb, bg_tint_rgb, quant_levels)
PRESETS = [
    ("Arctic", (86, 190, 220), (119, 132, 225), (220, 241, 255), (8, 15, 24), 8),
    ("Amber", (235, 164, 78), (206, 86, 65), (255, 226, 182), (22, 13, 10), 8),
    ("Jade", (87, 198, 158), (68, 159, 189), (207, 255, 228), (8, 19, 17), 8),
    ("Violet", (172, 119, 226), (100, 133, 224), (237, 219, 255), (16, 11, 25), 8),
]


def _make_led_mask(w, h, step=6):
    """Pre-render a subtle LED wall scanline / dot-matrix vignette overlay."""
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(0, h, step):
        pygame.draw.line(surf, (0, 0, 0, 72), (0, y), (w, y), 1)
    for x in range(0, w, step * 2):
        pygame.draw.line(surf, (0, 0, 0, 32), (x, 0), (x, h), 1)
    return surf


class ConcertLedWall(Game):
    key = "concert_led_wall"
    title = "Concert LED Wall"
    players = 1
    scene = True
    badge = "LIVE STAGE VFX"
    color = config.MAGENTA
    tagline = "Step in front of the camera for live stage lighting."
    instructions = [
        "Stand in front of the camera to appear in the stage composition",
        "Move to drive the lighting and level display",
        "Pinch (or press 1-4) to switch concert LED visual styles, B to reset background",
    ]

    def reset(self):
        super().reset()
        self.preset_idx = 0
        self.led_overlay_on = True
        self.motion_energy = 0.0
        self.peak_energy = 0.0
        self.beat_cooldown = 0.0
        self.glitch_t = 0.0
        self.proc_w, self.proc_h = 384, 216

        # Register interest in camera frames via existing VisionPipeline
        self._pipeline = getattr(self.ctx, "pipeline", None)
        if self._pipeline is not None and hasattr(self._pipeline, "set_want_frame"):
            self._pipeline.set_want_frame(True, owner=self.key)

        # OpenCV MOG2 background subtractor (pure CPU, no downloads needed)
        self._bg_sub = cv2.createBackgroundSubtractorMOG2(
            history=260, varThreshold=32, detectShadows=False
        )
        self._morph_open = np.ones((3, 3), np.uint8)
        self._morph_close = np.ones((7, 7), np.uint8)
        self._prev_mask = None
        self._has_person = False
        self._person_center = (self.W * 0.5, self.H * 0.55)

        # Optional MediaPipe SelfieSegmentation (used automatically if available locally)
        self._mp_seg = None
        try:
            import mediapipe as mp
            if hasattr(mp, "solutions") and hasattr(mp.solutions, "selfie_segmentation"):
                self._mp_seg = mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=1)
        except Exception:
            self._mp_seg = None

        # Pre-rendered LED scanline mask & glow assets
        self._led_mask = _make_led_mask(self.W, self.H, step=max(4, int(6 * config.SCALE)))
        self._stage_glow = make_radial_glow(
            max(64, int(240 * config.SCALE)), (120, 40, 220), power=2.4, core_white=0.0
        )
        self.rings = ShockwaveRings(max_rings=16)

        # Equalizer bar state & afterimage echo buffer
        self._eq_bars = np.zeros(28, dtype=np.float32)
        self._echo_frames = collections.deque(maxlen=3)
        self._last_cartoon_surf = None
        self._bg_reset_flash = 0.0
        self._label_t = 2.6

    def close(self):
        if self._pipeline is not None and hasattr(self._pipeline, "set_want_frame"):
            self._pipeline.set_want_frame(False, owner=self.key)
        if self._mp_seg is not None:
            try:
                self._mp_seg.close()
            except Exception:
                pass
            self._mp_seg = None

    def scores_to_show(self):
        return []

    def hud_lines(self):
        name = PRESETS[self.preset_idx][0]
        return [f"STYLE: {name}", "PINCH / 1-4: SWITCH   B: BG"]

    def handle_event(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_1:
                self._set_preset(0)
            elif ev.key == pygame.K_2:
                self._set_preset(1)
            elif ev.key == pygame.K_3:
                self._set_preset(2)
            elif ev.key == pygame.K_4:
                self._set_preset(3)
            elif ev.key == pygame.K_b:
                self._reset_background()
            elif ev.key == pygame.K_e:
                self.led_overlay_on = not self.led_overlay_on

    def _set_preset(self, idx):
        self.preset_idx = idx % len(PRESETS)
        self._label_t = 2.2
        self._echo_frames.clear()
        col = PRESETS[self.preset_idx][1]
        self.rings.spawn(self._person_center[0], self._person_center[1], col,
                         start_r=40, end_r=min(self.W, self.H) * 0.58, width=10, life=0.55)
        self.audio.play("pop", 0.35)

    def _reset_background(self):
        self._bg_sub = cv2.createBackgroundSubtractorMOG2(
            history=260, varThreshold=32, detectShadows=False
        )
        self._prev_mask = None
        self._bg_reset_flash = 0.5
        self._echo_frames.clear()

    # -------------------------------------------------------- vision & cartoon
    def _segment_person(self, frame_bgr):
        """Return a binary/soft uint8 mask (proc_h, proc_w) where 255 = person."""
        if self._mp_seg is not None:
            try:
                rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
                res = self._mp_seg.process(rgb)
                if res.segmentation_mask is not None:
                    mask = (res.segmentation_mask > 0.45).astype(np.uint8) * 255
                    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self._morph_close)
                    return mask
            except Exception:
                pass

        # Fast CPU fallback: MOG2 with gentle learning rate so a still performer stays visible
        lr = 0.0015 if self._has_person else 0.015
        fg = self._bg_sub.apply(frame_bgr, learningRate=lr)
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, self._morph_open)
        fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, self._morph_close)
        # Keep only substantial contours so camera noise doesn't trigger fake cutouts
        contours, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        clean = np.zeros_like(fg)
        min_area = self.proc_w * self.proc_h * 0.025
        for c in contours:
            if cv2.contourArea(c) >= min_area:
                cv2.drawContours(clean, [c], -1, 255, thickness=cv2.FILLED)
        return clean

    def _stylize_person(self, frame_bgr, mask):
        """Preserve camera detail with a restrained stage color grade."""
        _, primary, secondary, outline, _, _ = PRESETS[self.preset_idx]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB).astype(np.float32)
        x = np.linspace(0, 1, self.proc_w, dtype=np.float32)[None, :, None]
        tint = np.array(primary, np.float32)[None, None, :] * (1 - x)
        tint = tint + np.array(secondary, np.float32)[None, None, :] * x
        graded = rgb * 0.87 + tint * 0.13
        alpha = cv2.GaussianBlur(mask, (5, 5), 0).astype(np.float32) / 255
        edge = cv2.subtract(cv2.dilate(mask, self._morph_open), mask)
        edge = cv2.GaussianBlur(edge, (7, 7), 0).astype(np.float32) / 255
        out = graded * alpha[..., None] + np.array(outline, np.float32) * edge[..., None] * 0.35
        out = np.clip(out, 0, 255).astype(np.uint8)
        surf = pygame.surfarray.make_surface(np.ascontiguousarray(out.swapaxes(0, 1)))
        return pygame.transform.smoothscale(surf, (self.W, self.H))

    # ------------------------------------------------------------------ update
    def update(self, dt):
        self.rings.update(dt)
        self.beat_cooldown = max(0.0, self.beat_cooldown - dt)
        self.glitch_t = max(0.0, self.glitch_t - dt)
        self._bg_reset_flash = max(0.0, self._bg_reset_flash - dt)
        self._label_t = max(0.0, self._label_t - dt)

        # Pinch/click cycles concert visual presets
        if any(p.pinch_down for p in self.input.active):
            self._set_preset(self.preset_idx + 1)

        # Process latest camera frame if available
        frame = None
        if self._pipeline is not None and hasattr(self._pipeline, "debug_frame"):
            frame = self._pipeline.debug_frame()

        if frame is not None:
            if config.MIRROR_UNCALIBRATED:
                frame = cv2.flip(frame, 1)
            small = cv2.resize(frame, (self.proc_w, self.proc_h), interpolation=cv2.INTER_AREA)
            mask = self._segment_person(small)

            # Check if a person is present + estimate center & motion energy
            area_frac = float(np.count_nonzero(mask)) / float(self.proc_w * self.proc_h)
            self._has_person = area_frac > 0.03
            if self._has_person:
                ys, xs = np.nonzero(mask)
                cx = float(np.mean(xs)) / self.proc_w * self.W
                cy = float(np.mean(ys)) / self.proc_h * self.H
                self._person_center = (cx, cy)

            if self._prev_mask is not None and self._prev_mask.shape == mask.shape:
                diff = cv2.absdiff(mask, self._prev_mask)
                raw_energy = float(np.mean(diff)) / 255.0 * 9.0
            else:
                raw_energy = 0.0
            self._prev_mask = mask

            self.motion_energy += (min(1.5, raw_energy) - self.motion_energy) * min(1.0, 9.0 * dt)
            self.peak_energy = max(self.peak_energy * (1.0 - 0.85 * dt), self.motion_energy)

            # High-energy dance/jump triggers stage shockwave, sparks & brief glitch
            if self.motion_energy > 0.58 and self.beat_cooldown <= 0.0 and self._has_person:
                self.beat_cooldown = 0.42
                self.glitch_t = 0.20
                col = PRESETS[self.preset_idx][1]
                cx, cy = self._person_center
                self.rings.spawn(cx, cy, col, start_r=45, end_r=min(self.W, self.H) * 0.55,
                                 width=12, life=0.58)
                self.fx.emit(cx, cy, 24, PRESETS[self.preset_idx][2], speed=380, life=0.65, size=4.5)

            if self._has_person:
                cartoon_surf = self._stylize_person(small, mask)
                if self.motion_energy > 0.16 and len(self._echo_frames) < self._echo_frames.maxlen:
                    self._echo_frames.append(cartoon_surf)
                elif self.motion_energy > 0.16:
                    self._echo_frames.append(cartoon_surf)
                self._last_cartoon_surf = cartoon_surf
            else:
                self._last_cartoon_surf = None
                self._echo_frames.clear()
        else:
            # Gentle idle pulse when no camera is connected
            self.motion_energy = 0.12 + 0.08 * math.sin(self.elapsed * 2.4)

        # Animate symmetric concert equalizer bars from motion energy
        n = len(self._eq_bars)
        t = self.elapsed
        for i in range(n):
            dist_center = abs((i / float(n - 1)) * 2.0 - 1.0)
            wave = 0.45 + 0.55 * abs(math.sin(t * (3.2 + dist_center * 2.8) + i * 0.65))
            target = (0.08 + self.motion_energy * 0.85) * (1.0 - 0.52 * dist_center) * wave
            if target > self._eq_bars[i]:
                self._eq_bars[i] += (target - self._eq_bars[i]) * min(1.0, 16.0 * dt)
            else:
                self._eq_bars[i] += (target - self._eq_bars[i]) * min(1.0, 4.5 * dt)

    # -------------------------------------------------------------------- draw
    def _draw_stage_beams(self, surf, t, primary, secondary):
        W, H = self.W, self.H
        energy = min(1.2, 0.35 + self.motion_energy)
        origins = [
            (W * 0.12, -20, primary, 0.45, 0.0),
            (W * 0.88, -20, secondary, -0.45, 1.4),
            (W * 0.36, -20, secondary, 0.30, 2.7),
            (W * 0.64, -20, primary, -0.30, 4.1),
        ]
        layer = pygame.Surface((W, H))
        layer.fill((0, 0, 0))
        for ox, oy, col, base_spd, phase in origins:
            ang = math.pi * 0.5 + math.sin(t * (0.55 + energy * 0.35) + phase) * 0.52 + base_spd * 0.15
            length = H * 1.45
            spread = 0.085 + 0.05 * energy
            p1 = (ox, oy)
            p2 = (ox + math.cos(ang - spread) * length, oy + math.sin(ang - spread) * length)
            p3 = (ox + math.cos(ang + spread) * length, oy + math.sin(ang + spread) * length)
            # Nested low intensity cones soften the edges of each stage beam.
            for band in range(12, 0, -1):
                width = spread * band / 12
                left = (ox + math.cos(ang - width) * length, oy + math.sin(ang - width) * length)
                right = (ox + math.cos(ang + width) * length, oy + math.sin(ang + width) * length)
                c = tuple(int(v * (0.012 + 0.012 * energy) * (1 - band / 14)) for v in col)
                pygame.draw.polygon(layer, c, [p1, left, right])
        surf.blit(layer, (0, 0), special_flags=pygame.BLEND_ADD)

    def _draw_equalizer(self, surf, primary, secondary):
        W, H = self.W, self.H
        n = len(self._eq_bars)
        gap = W / float(n)
        bw = max(4, int(gap * 0.64))
        max_h = H * 0.28
        for i, val in enumerate(self._eq_bars):
            bh = max(4, int(val * max_h))
            x = int(i * gap + (gap - bw) * 0.5)
            y = H - bh
            f = i / float(max(1, n - 1))
            col = (
                int(primary[0] * (1.0 - f) + secondary[0] * f),
                int(primary[1] * (1.0 - f) + secondary[1] * f),
                int(primary[2] * (1.0 - f) + secondary[2] * f),
            )
            dim = tuple(int(c * 0.38) for c in col)
            pygame.draw.rect(surf, dim, (x, y, bw, bh), border_radius=3)
            pygame.draw.rect(surf, col, (x, y, bw, min(bh, max(4, int(8 * config.SCALE)))), border_radius=2)

    def draw(self, surf):
        W, H, t = self.W, self.H, self.elapsed
        name, primary, secondary, outline, bg_tint, _ = PRESETS[self.preset_idx]

        # 1) Deep stage LED wall backdrop
        surf.fill(bg_tint)

        # 2) Subtle central stage halo
        gw = self._stage_glow.get_width() // 2
        glow = self._stage_glow.copy()
        pulse = 0.45 + 0.45 * min(1.0, self.motion_energy)
        glow.fill((int(primary[0] * pulse * 0.4), int(primary[1] * pulse * 0.4),
                   int(primary[2] * pulse * 0.4)), special_flags=pygame.BLEND_MULT)
        surf.blit(glow, (int(self._person_center[0]) - gw, int(self._person_center[1]) - gw),
                  special_flags=pygame.BLEND_ADD)

        # 3) Sweeping volumetric concert lasers / spotlight cones
        self._draw_stage_beams(surf, t, primary, secondary)

        # 4) Motion-reactive equalizer bars along the bottom of the LED wall
        self._draw_equalizer(surf, primary, secondary)

        # 5) Trailing neon echo afterimages behind the dancing performer
        if self._echo_frames:
            n_echo = len(self._echo_frames)
            for idx, e_surf in enumerate(list(self._echo_frames)[:-1]):
                fade = (idx + 1) / float(n_echo + 1) * 0.12
                tinted = e_surf.copy()
                c = primary if idx % 2 == 0 else secondary
                tinted.fill((int(c[0] * fade), int(c[1] * fade), int(c[2] * fade)),
                            special_flags=pygame.BLEND_MULT)
                surf.blit(tinted, (0, 0), special_flags=pygame.BLEND_ADD)

        # 6) Main live cartoon cel-shaded person cutout
        if self._last_cartoon_surf is not None:
            surf.blit(self._last_cartoon_surf, (0, 0), special_flags=pygame.BLEND_ADD)
        elif self._pipeline is None or not self._pipeline.ok:
            self.r.text(surf, "NO CAMERA FEED â€” CONNECT WEBCAM FOR LIVE CARTOON VFX",
                        26, (W // 2, H // 2), primary, glow=True)

        # 7) Impact shockwaves & flying sparks
        self.rings.draw(surf)
        self.draw_effects(surf)

        # 8) Optional LED wall texture
        if self.led_overlay_on:
            surf.blit(self._led_mask, (0, 0))

        # 9) Brief preset badge when switching styles
        if self._label_t > 0.0:
            self.r.text(surf, name, 26, (W // 2, int(H * 0.12)), outline, glow=False)
        if self._bg_reset_flash > 0.0:
            self.r.text(surf, "BACKGROUND RESET", 26, (W // 2, int(H * 0.20)), primary, glow=False)