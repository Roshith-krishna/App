"""Four-corner camera->projector calibration."""
import math
from collections import deque

import numpy as np
import pygame

import config
from engine.renderer import S
from ui.widgets import Button
from vision.calibration import corner_targets

LABELS = ["TOP-LEFT", "TOP-RIGHT", "BOTTOM-RIGHT", "BOTTOM-LEFT"]
HOLD_TIME = 1.4


class CalibrationScreen:
    def __init__(self, ctx):
        self.ctx = ctx
        self.r = ctx.renderer
        self.done = False
        self.cancelled = False
        self.reset()

    def reset(self):
        self.step = 0
        self.points = []
        self.hold = 0.0
        self.samples = deque(maxlen=10)
        self._last_seq = -1
        self.stage = "capture"          # capture | verify
        self.t = 0.0
        self.done = False
        self.cancelled = False
        self.msg = ""
        self._old_H = self.ctx.calib.H
        self.btn_save = self.btn_redo = None

    # ------------------------------------------------------------- helpers
    def _target_px(self, i):
        t = corner_targets()[i]
        return int(t[0] * config.W), int(t[1] * config.H)

    def _capture(self, raw):
        self.points.append(np.array(raw, np.float64))
        self.ctx.audio.play("select")
        self.step += 1
        self.hold = 0.0
        self.samples.clear()
        if self.step >= 4:
            try:
                self.ctx.calib.compute(np.array(self.points))
                self.stage = "verify"
                W, H = config.W, config.H
                self.btn_save = Button("SAVE", (W // 2 - S(260), H - S(110), S(230), S(60)), config.GREEN, size=30)
                self.btn_redo = Button("REDO", (W // 2 + S(30), H - S(110), S(230), S(60)), config.YELLOW, size=30)
            except Exception as exc:
                self.msg = f"Calibration failed ({exc}). Try again."
                self.reset()

    def handle_event(self, ev):
        if ev.type != pygame.KEYDOWN:
            return
        if ev.key == pygame.K_ESCAPE:
            self._cancel()
        elif self.stage == "capture" and ev.key == pygame.K_SPACE:
            raw = self.ctx.input.raw_tip
            if raw is not None:
                self._capture(raw)
        elif self.stage == "verify":
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_s):
                self._save()
            elif ev.key == pygame.K_r:
                self.reset()
            elif ev.key == pygame.K_x:
                self.ctx.calib.clear()
                self.cancelled = True

    def _cancel(self):
        self.ctx.calib.H = self._old_H
        self.cancelled = True

    def _save(self):
        try:
            self.ctx.calib.save()
        except Exception as exc:
            print(f"[calibration] could not save: {exc}")
        self.done = True

    # -------------------------------------------------------------- update
    def update(self, dt):
        self.t += dt
        inp = self.ctx.input
        if inp.mode != "camera":
            return
        if self.stage == "capture":
            raw = inp.raw_tip
            if inp.raw_seq != self._last_seq:
                self._last_seq = inp.raw_seq
                if raw is not None and inp.hands_seen > 0:
                    self.samples.append(np.array(raw, np.float64))
                else:
                    self.samples.clear()
            steady = False
            if len(self.samples) >= 6:
                arr = np.array(self.samples)
                steady = float(arr.std(axis=0).max()) < 0.012
            if steady:
                self.hold += dt
            else:
                self.hold = max(0.0, self.hold - dt * 2)
            if self.hold >= HOLD_TIME and len(self.samples) >= 6:
                self._capture(np.array(self.samples).mean(axis=0))
        else:
            pts = inp.active
            if self.btn_save.update(pts, dt):
                self._save()
            if self.btn_redo.update(pts, dt):
                self.reset()

    # ---------------------------------------------------------------- draw
    def draw(self, surf):
        r, W, H, t = self.r, config.W, config.H, self.t
        inp = self.ctx.input
        if inp.mode != "camera":
            r.text(surf, "Camera calibration", 44, (W // 2, H // 2 - S(30)), config.YELLOW)
            r.text(surf, "Press TAB to switch to camera mode, or ESC to go back", 28, (W // 2, H // 2 + S(30)), config.WHITE, glow=False)
            return
        # corner targets
        for i in range(4):
            x, y = self._target_px(i)
            if self.stage == "verify" or i < self.step:
                r.neon_circle(surf, (x, y), S(34), config.GREEN, 4)
                pygame.draw.circle(surf, config.GREEN, (x, y), S(8))
            elif i == self.step:
                rad = S(44 + 8 * math.sin(t * 5))
                r.neon_circle(surf, (x, y), rad, config.CYAN, 5)
                pygame.draw.line(surf, config.WHITE, (x - S(70), y), (x + S(70), y), 2)
                pygame.draw.line(surf, config.WHITE, (x, y - S(70)), (x, y + S(70)), 2)
                r.progress_ring(surf, (x, y), S(70), min(1.0, self.hold / HOLD_TIME), config.YELLOW, 8)
            else:
                pygame.draw.circle(surf, config.GREY, (x, y), S(24), 2)
        if self.stage == "capture":
            r.text(surf, f"CALIBRATION  {self.step + 1} / 4", 54, (W // 2, H // 2 - S(70)), (122, 205, 191), glow=False)
            r.text(surf, f"Touch the {LABELS[self.step]} target on the wall with your index finger", 28,
                   (W // 2, H // 2 - S(8)), config.WHITE, glow=False)
            r.text(surf, "Hold still until the ring fills   (operator: SPACE captures instantly, ESC cancels)",
                   20, (W // 2, H // 2 + S(30)), config.GREY, glow=False)
            if self.msg:
                r.text(surf, self.msg, 22, (W // 2, H // 2 + S(66)), config.YELLOW, glow=False)
            if inp.hands_seen == 0:
                r.text(surf, "No hand detected - is the camera seeing the wall?", 24,
                       (W // 2, H // 2 + S(100)), config.YELLOW, glow=False)
        else:
            r.text(surf, "TEST THE MAPPING", 54, (W // 2, H // 2 - S(70)), (122, 205, 191), glow=False)
            r.text(surf, "Move your finger around: the cursor must sit exactly under it.", 28,
                   (W // 2, H // 2 - S(8)), config.WHITE, glow=False)
            r.text(surf, "SAVE = keep (ENTER)    REDO = start again (R)    X = clear calibration", 20,
                   (W // 2, H // 2 + S(30)), config.GREY, glow=False)
            self.btn_save.draw(surf, r)
            self.btn_redo.draw(surf, r)
