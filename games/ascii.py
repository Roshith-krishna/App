"""ASCII Mirror - live camera person / face rendered as a glowing ASCII art wall.

Designed as a drop-in Spatial Arcade scene (no changes needed to vision/ or main.py):
- Grabs frames from the existing VisionPipeline via set_want_frame().
- Pre-renders every ASCII glyph into a NumPy tile atlas once at startup, then
  assembles the full colored ASCII frame via vectorized NumPy indexing so it runs
  smoothly at 60 FPS on CPU without calling font.render() per character.
- Applies CLAHE local contrast enhancement so eyes, lips, and facial contours stay
  crisp even in dim projector-room lighting.

Controls:
- Pinch / Click (or keys 1-4): cycle visual palettes (Cyber Matrix, Neon Color,
  Warm Amber, Ice Hologram)
- Keys + / - (or D): cycle ASCII cell resolution (bold stage -> fine face detail)
- Key M: toggle Full-Frame vs. Person-Only cutout mode
- Key B: reset empty background (when in Person-Only cutout mode)
"""
import math

import cv2
import numpy as np
import pygame

import config
from engine.effects import make_blur_glow
from games.base import Game

# High-legibility luminance ramp (sparse/dark -> dense/bright)
ASCII_RAMP = " .'`^\",:;Il!i><~+_-?][}{1)(|/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$"

# Preset: (name, mode, fg_low_rgb, fg_high_rgb, bg_rgb, rain_rgb)
PRESETS = [
    ("CYBER MATRIX",  "mono",  (0, 75, 45),    (130, 255, 200), (2, 7, 5),     (0, 140, 85)),
    ("NEON COLOR",    "color", (0, 0, 0),      (255, 255, 255), (3, 3, 10),    (80, 120, 255)),
    ("WARM AMBER",    "mono",  (95, 36, 0),    (255, 214, 110), (8, 4, 1),     (160, 85, 20)),
    ("ICE HOLOGRAM",  "mono",  (36, 86, 175),  (220, 252, 255), (2, 5, 14),    (95, 185, 255)),
]

# Cell sizes in 1280x720 design units (larger = bolder from afar, smaller = finer face detail)
DENSITY_LEVELS = [14, 10, 8, 6]


def _make_scanlines(w, h, step=4, alpha=58):
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(0, h, step):
        pygame.draw.line(surf, (0, 0, 0, alpha), (0, y), (w, y), 1)
    return surf


def _build_glyph_atlas(ramp, cell_w, cell_h):
    """Pre-render every glyph in `ramp` into a float32 mask array (N, cell_h, cell_w)."""
    n = len(ramp)
    atlas = np.zeros((n, cell_h, cell_w), dtype=np.float32)
    font = None
    try:
        font = pygame.font.SysFont("consolas,dejavusansmono,couriernew,monospace",
                                   max(6, int(cell_h * 0.96)), bold=True)
    except Exception:
        font = None

    for idx, ch in enumerate(ramp):
        if ch == " ":
            continue
        tile = pygame.Surface((cell_w, cell_h))
        tile.fill((0, 0, 0))
        if font is not None:
            rendered = font.render(ch, True, (255, 255, 255))
            rw, rh = rendered.get_size()
            tile.blit(rendered, ((cell_w - rw) // 2, (cell_h - rh) // 2))
            arr = pygame.surfarray.array3d(tile).swapaxes(0, 1)[..., 0].astype(np.float32) / 255.0
            atlas[idx] = arr
        else:
            # Headless fallback (e.g. fake_pygame without SysFont)
            density = idx / float(max(1, n - 1))
            r = max(1, int(min(cell_w, cell_h) * 0.45 * math.sqrt(density)))
            cx, cy = cell_w // 2, cell_h // 2
            y0, y1 = max(0, cy - r), min(cell_h, cy + r + 1)
            x0, x1 = max(0, cx - r), min(cell_w, cx + r + 1)
            atlas[idx, y0:y1, x0:x1] = min(1.0, 0.35 + density * 0.65)
    return atlas


class AsciiMirror(Game):
    key = "ascii_mirror"
    title = "ASCII Mirror"
    players = 1
    scene = True
    badge = "LIVE ASCII ART"
    color = config.GREEN
    tagline = "See yourself projected as a glowing living ASCII portrait."
    instructions = [
        "Step in front of the camera for a live ASCII face & body portrait",
        "Pinch (or press 1-4) to switch Cyber Matrix, Neon Color, Amber, or Hologram",
        "Press D (or +/-) for finer detail, M for Person-Only cutout, B to reset BG",
    ]

    def reset(self):
        super().reset()
        self.preset_idx = 0
        self.density_idx = 1  # balanced default (10px tall cells)
        self.person_only = False
        self._label_t = 2.6
        self._bg_reset_flash = 0.0

        # Subscribe to camera feed via existing VisionPipeline
        self._pipeline = getattr(self.ctx, "pipeline", None)
        if self._pipeline is not None and hasattr(self._pipeline, "set_want_frame"):
            self._pipeline.set_want_frame(True, owner=self.key)

        # CLAHE local contrast enhancer keeps facial features readable in low light
        self._clahe = cv2.createCLAHE(clipLimit=2.4, tileGridSize=(8, 8))

        # Background subtractor for optional Person-Only cutout mode
        self._bg_sub = cv2.createBackgroundSubtractorMOG2(
            history=260, varThreshold=30, detectShadows=False
        )
        self._morph_open = np.ones((3, 3), np.uint8)
        self._morph_close = np.ones((7, 7), np.uint8)

        # Optional MediaPipe SelfieSegmentation (used automatically if available)
        self._mp_seg = None
        try:
            import mediapipe as mp
            if hasattr(mp, "solutions") and hasattr(mp.solutions, "selfie_segmentation"):
                self._mp_seg = mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=1)
        except Exception:
            self._mp_seg = None

        self._scanlines = _make_scanlines(self.W, self.H, step=max(3, int(4 * config.SCALE)), alpha=52)
        self._last_ascii_surf = None
        self._rebuild_grid()

    def _rebuild_grid(self):
        """Rebuild pre-rendered glyph atlas & falling matrix rain columns for current density."""
        cell_h = max(6, int(DENSITY_LEVELS[self.density_idx] * config.SCALE))
        cell_w = max(4, int(round(cell_h * 0.62)))
        self.cell_w = cell_w
        self.cell_h = cell_h
        self.cols = max(16, self.W // cell_w)
        self.rows = max(12, self.H // cell_h)
        self._out_w = self.cols * cell_w
        self._out_h = self.rows * cell_h
        self._atlas = _build_glyph_atlas(ASCII_RAMP, cell_w, cell_h)

        # Seed ambient falling rain streaks for the background
        rng = np.random.default_rng(17)
        self._rain_y = rng.uniform(-self.rows, self.rows, size=self.cols).astype(np.float32)
        self._rain_spd = rng.uniform(5.0, 16.0, size=self.cols).astype(np.float32)
        self._rain_len = rng.integers(5, 16, size=self.cols)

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
        mode = "PERSON" if self.person_only else "FULL"
        return [f"STYLE: {name}   [{mode}]", "PINCH / 1-4: STYLE   D: DETAIL   M: CUTOUT"]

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
            elif ev.key == pygame.K_m:
                self.person_only = not self.person_only
                self._label_t = 1.8
            elif ev.key == pygame.K_b:
                self._bg_sub = cv2.createBackgroundSubtractorMOG2(
                    history=260, varThreshold=30, detectShadows=False
                )
                self._bg_reset_flash = 0.5
            elif ev.key in (pygame.K_d, pygame.K_PLUS, pygame.K_EQUALS):
                self.density_idx = (self.density_idx + 1) % len(DENSITY_LEVELS)
                self._rebuild_grid()
                self._label_t = 1.6
            elif ev.key == pygame.K_MINUS:
                self.density_idx = (self.density_idx - 1) % len(DENSITY_LEVELS)
                self._rebuild_grid()
                self._label_t = 1.6

    def _set_preset(self, idx):
        self.preset_idx = idx % len(PRESETS)
        self._label_t = 2.2
        self.audio.play("pop", 0.3)

    # ----------------------------------------------------------- processing
    def _segment_mask(self, frame_bgr):
        if self._mp_seg is not None:
            try:
                rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
                res = self._mp_seg.process(rgb)
                if res.segmentation_mask is not None:
                    mask = (res.segmentation_mask > 0.45).astype(np.uint8) * 255
                    return cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self._morph_close)
            except Exception:
                pass
        fg = self._bg_sub.apply(frame_bgr, learningRate=0.0025)
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, self._morph_open)
        fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, self._morph_close)
        return fg

    def _render_ascii_frame(self, lum, color_rgb, mask=None):
        """Vectorized ASCII mosaic assembly (zero per-character font.render calls!)."""
        _, mode, fg_low, fg_high, bg_rgb, rain_rgb = PRESETS[self.preset_idx]
        rows, cols = self.rows, self.cols
        cw, ch = self.cell_w, self.cell_h
        n_chars = len(ASCII_RAMP)

        # Normalize luminance & map directly to glyph atlas indices
        lum_norm = np.clip(lum, 0.0, 1.0)
        if mask is not None:
            lum_norm = lum_norm * mask

        # Subtle ambient falling digital rain in dark/background areas
        row_idx = np.arange(rows, dtype=np.float32)[:, None]
        dist_head = self._rain_y[None, :] - row_idx
        rain_val = np.where((dist_head >= 0.0) & (dist_head < self._rain_len[None, :]),
                            1.0 - dist_head / np.maximum(1.0, self._rain_len[None, :]), 0.0)
        rain_mask = np.clip(rain_val * 0.42, 0.0, 1.0)

        # Combine rain into very dark regions so background feels alive
        bg_only = np.clip(1.0 - lum_norm * 2.2, 0.0, 1.0)
        eff_lum = np.clip(lum_norm + rain_mask * bg_only * 0.65, 0.0, 1.0)
        char_idx = np.clip((eff_lum * (n_chars - 1)).astype(np.int32), 0, n_chars - 1)

        # Vectorized tile lookup: (rows, cols, ch, cw) -> (rows*ch, cols*cw)
        tiles = self._atlas[char_idx]
        glyph_img = tiles.transpose(0, 2, 1, 3).reshape(rows * ch, cols * cw)

        # Colorize each cell cleanly
        if mode == "color":
            # Boost saturation & lift midtones so face glows vividly on a dark wall
            cell_rgb = np.clip(color_rgb * 1.25, 0.0, 255.0)
            if mask is not None:
                cell_rgb = cell_rgb * mask[..., None]
            rain_c = np.array(rain_rgb, dtype=np.float32)[None, None, :]
            cell_rgb = cell_rgb + rain_c * (rain_mask * bg_only)[..., None] * 0.55
        else:
            lo = np.array(fg_low, dtype=np.float32)[None, None, :]
            hi = np.array(fg_high, dtype=np.float32)[None, None, :]
            cell_rgb = lo + (hi - lo) * (eff_lum[..., None] ** 0.85)
            if mask is not None:
                rain_c = np.array(rain_rgb, dtype=np.float32)[None, None, :]
                cell_rgb = cell_rgb * (mask[..., None] * 0.92 + 0.08) + rain_c * (rain_mask * bg_only)[..., None]

        # Upsample cell colors via fast repeat (no blurry smudge across glyph edges)
        color_full = np.repeat(np.repeat(cell_rgb, ch, axis=0), cw, axis=1)
        bg = np.array(bg_rgb, dtype=np.float32)[None, None, :]
        out = bg + (color_full - bg) * glyph_img[..., None]
        out_u8 = np.clip(out, 0.0, 255.0).astype(np.uint8)

        surf = pygame.surfarray.make_surface(np.ascontiguousarray(out_u8.swapaxes(0, 1)))
        if self._out_w != self.W or self._out_h != self.H:
            surf = pygame.transform.smoothscale(surf, (self.W, self.H))
        return surf

    def _build_idle_luminance(self):
        """Animated pulsing wave silhouette when no camera feed is available."""
        t = self.elapsed
        yy, xx = np.mgrid[0:self.rows, 0:self.cols].astype(np.float32)
        nx = (xx / max(1.0, self.cols - 1)) * 2.0 - 1.0
        ny = (yy / max(1.0, self.rows - 1)) * 2.0 - 1.0
        d = np.sqrt(nx * nx * 1.4 + ny * ny)
        wave = 0.5 + 0.5 * np.sin(d * 7.5 - t * 3.2)
        envelope = np.exp(-d * d * 1.8)
        lum = np.clip(wave * envelope * 0.95, 0.0, 1.0)
        rgb = np.stack([
            np.clip(lum * 160.0 + 30.0, 0, 255),
            np.clip(lum * 235.0, 0, 255),
            np.clip(255.0 * envelope, 0, 255),
        ], axis=-1)
        return lum, rgb

    # ------------------------------------------------------------------ update
    def update(self, dt):
        self._label_t = max(0.0, self._label_t - dt)
        self._bg_reset_flash = max(0.0, self._bg_reset_flash - dt)

        # Advance ambient rain streaks
        self._rain_y += self._rain_spd * dt
        wrap = self._rain_y - self._rain_len > self.rows
        if np.any(wrap):
            self._rain_y[wrap] = -np.random.uniform(1.0, self.rows * 0.4, size=int(np.count_nonzero(wrap)))

        # Pinch/click cycles visual palette
        if any(p.pinch_down for p in self.input.active):
            self._set_preset(self.preset_idx + 1)

        frame = None
        if self._pipeline is not None and hasattr(self._pipeline, "debug_frame"):
            frame = self._pipeline.debug_frame()

        if frame is not None:
            if config.MIRROR_UNCALIBRATED:
                frame = cv2.flip(frame, 1)
            small = cv2.resize(frame, (self.cols, self.rows), interpolation=cv2.INTER_AREA)

            # High-clarity facial feature contrast enhancement (CLAHE)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            enhanced = self._clahe.apply(gray).astype(np.float32) / 255.0
            # Mild edge emphasis so eyes, nose & hair pop in ASCII
            gx = cv2.Sobel(enhanced, cv2.CV_32F, 1, 0, ksize=3)
            gy = cv2.Sobel(enhanced, cv2.CV_32F, 0, 1, ksize=3)
            edge = np.clip(np.sqrt(gx * gx + gy * gy) * 0.45, 0.0, 0.35)
            lum = np.clip((enhanced ** 1.05) * 0.88 + edge, 0.0, 1.0)

            color_rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).astype(np.float32)

            mask = None
            if self.person_only:
                raw_mask = self._segment_mask(cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA))
                mask_s = cv2.resize(raw_mask, (self.cols, self.rows), interpolation=cv2.INTER_AREA)
                mask = cv2.GaussianBlur(mask_s, (3, 3), 0).astype(np.float32) / 255.0

            self._last_ascii_surf = self._render_ascii_frame(lum, color_rgb, mask)
        else:
            lum, rgb = self._build_idle_luminance()
            self._last_ascii_surf = self._render_ascii_frame(lum, rgb, None)

    # -------------------------------------------------------------------- draw
    def draw(self, surf):
        name, _, _, fg_high, bg_rgb, _ = PRESETS[self.preset_idx]
        surf.fill(bg_rgb)

        if self._last_ascii_surf is not None:
            surf.blit(self._last_ascii_surf, (0, 0))
            # Soft phosphor bloom glow over the bright ASCII glyphs
            bloom = make_blur_glow(self._last_ascii_surf, scale_div=6, passes=1, tint=(120, 120, 120))
            surf.blit(bloom, (0, 0), special_flags=pygame.BLEND_ADD)

        # Subtle CRT scanlines for crisp LED / terminal wall texture
        surf.blit(self._scanlines, (0, 0))

        # Status notice if no camera is attached
        if self._pipeline is None or not getattr(self._pipeline, "ok", False):
            self.r.text(surf, "NO CAMERA FEED — SHOWING DEMO WAVE",
                        24, (self.W // 2, self.H - int(42 * config.SCALE)), fg_high, glow=True)

        if self._label_t > 0.0:
            mode = "PERSON CUTOUT" if self.person_only else "FULL FRAME"
            self.r.text(surf, f"{name}  •  {mode}", 32, (self.W // 2, int(self.H * 0.10)), fg_high, glow=True)
        if self._bg_reset_flash > 0.0:
            self.r.text(surf, "BACKGROUND RESET", 24, (self.W // 2, int(self.H * 0.18)), fg_high, glow=False)