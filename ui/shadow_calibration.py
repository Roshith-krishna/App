"""Automatic projector<->camera calibration for shadow mode. Nothing to touch: the app flashes
black, four corner dots, white and grey, watches with the camera, and works everything out.
Keep people out of the camera's view for the ~10 seconds it takes."""
import cv2
import numpy as np
import pygame

import config
from engine.renderer import S
from vision.calibration import corner_targets

STAGES = ["black", "dot0", "dot1", "dot2", "dot3", "white", "grey"]
SETTLE = 1.1          # seconds to let projector + camera settle after each change
NFRAMES = 6           # camera frames averaged per stage


class ShadowCalibrationScreen:
    def __init__(self, ctx):
        self.ctx = ctx
        self.r = ctx.renderer
        self.reset()

    def reset(self):
        self.idx = 0
        self.t = 0.0
        self.acc = None
        self.n = 0
        self.last_seq = -1
        self.frames = {}
        self.stage = "run"             # run | verify | fail
        self.msg = ""
        self.done = False
        self.cancelled = False
        self.verify_t = 0.0
        self._old_H = self.ctx.calib.H
        if self.ctx.pipeline is not None:
            self.ctx.pipeline.set_want_frame(True, "shadow")

    # --------------------------------------------------------------- update
    def update(self, dt):
        pl = self.ctx.pipeline
        if self.stage == "verify":
            self.verify_t += dt
            if self.verify_t > 20:
                self.done = True
            return
        if self.stage != "run":
            return
        if pl is None or pl.status != "running":
            self.msg = "Camera not available"
            return
        self.msg = ""
        self.t += dt
        if self.t < SETTLE:
            return
        seq, stamp, f = pl.frame_snapshot()
        if seq != self.last_seq:
            self.last_seq = seq
            if f is not None:
                f = f.astype(np.float32)
                self.acc = f if self.acc is None else self.acc + f
                self.n += 1
        if self.n >= NFRAMES:
            self.frames[STAGES[self.idx]] = (self.acc / self.n).astype(np.uint8)
            self.idx += 1
            self.t, self.acc, self.n = 0.0, None, 0
            if self.idx >= len(STAGES):
                self._compute()

    def _compute(self):
        sn = self.ctx.sensor
        try:
            dots = [self.frames[f"dot{i}"] for i in range(4)]
            sn.calibrate_geometry(self.frames["black"], dots)
            sn.set_photometric(self.frames["black"], self.frames["white"], self.frames["grey"])
            self.ctx.calib.save()
            sn.save()
            self.stage = "verify"
            self.msg = sn.warning
        except Exception as exc:
            self.ctx.calib.H = self._old_H
            self.stage = "fail"
            self.msg = str(exc)

    def handle_event(self, ev):
        if ev.type != pygame.KEYDOWN:
            return
        if ev.key == pygame.K_ESCAPE:
            if self.stage != "verify":
                self.ctx.calib.H = self._old_H
            self.cancelled = True
        elif self.stage == "verify" and ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.done = True
        elif ev.key == pygame.K_r:
            self.reset()

    # ----------------------------------------------------------------- draw
    def draw(self, surf):
        W, H = config.W, config.H
        if self.stage == "run":
            name = STAGES[min(self.idx, len(STAGES) - 1)]
            if name == "white":
                surf.fill((255, 255, 255))
            elif name == "grey":
                surf.fill((128, 128, 128))
            else:
                surf.fill((0, 0, 0))
            if name.startswith("dot"):
                tx, ty = corner_targets()[int(name[3])]
                pygame.draw.circle(surf, (255, 255, 255), (int(tx * W), int(ty * H)), max(8, int(0.035 * H)))
            if self.msg:
                self.r.text(surf, self.msg, 28, (W // 2, H // 2), config.YELLOW, glow=False)
            return                      # NO text/graphics while measuring: they would pollute the camera frames
        surf.fill((10, 13, 17))
        for k in range(1, 8):
            pygame.draw.line(surf, (35, 46, 53), (W * k // 8, 0), (W * k // 8, H), 2)
        for k in range(1, 5):
            pygame.draw.line(surf, (35, 46, 53), (0, H * k // 5), (W, H * k // 5), 2)
        sn = self.ctx.sensor
        if self.stage == "verify":
            m = cv2.resize((sn.hands_mask > 0).astype(np.uint8) * 255, (W, H), interpolation=cv2.INTER_NEAREST)
            tint = np.zeros((W, H, 3), np.uint8)
            tint[..., 0] = m.T
            tint[..., 2] = m.T
            surf.blit(pygame.surfarray.make_surface(tint), (0, 0), special_flags=pygame.BLEND_ADD)
            self.r.text(surf, "CALIBRATED  -  wave your hand in front of the wall", 40, (W // 2, S(110)), (122, 205, 191), glow=False)
            self.r.text(surf, "Magenta should appear exactly where your hand/arm is (not your body).  ENTER = done, R = redo",
                        22, (W // 2, S(160)), config.WHITE, glow=False)
            if self.msg:
                self.r.text(surf, self.msg, 24, (W // 2, S(200)), config.YELLOW, glow=False)
        else:
            self.r.text(surf, "CALIBRATION FAILED", 56, (W // 2, H // 2 - S(60)), (231, 119, 106), glow=False)
            self.r.text(surf, self.msg[:110], 24, (W // 2, H // 2), config.WHITE, glow=False)
            self.r.text(surf, "R = try again   ESC = cancel", 24, (W // 2, H // 2 + S(50)), config.GREY, glow=False)
