"""Debug overlay: webcam feed, raw landmarks, mapped screen coordinates, timings."""
import cv2
import numpy as np
import pygame

import config
from engine.renderer import S
from vision.hand_tracker import CONNECTIONS


class DebugView:
    def __init__(self, ctx):
        self.ctx = ctx
        self.r = ctx.renderer
        self.mode = 0                  # 0 off, 1 overlay, 2 full
        self._surf = None

    def cycle(self):
        self.mode = (self.mode + 1) % 3
        self.ctx.pipeline and self.ctx.pipeline.set_want_frame(self.mode > 0)

    def set_mode(self, m):
        self.mode = m
        self.ctx.pipeline and self.ctx.pipeline.set_want_frame(m > 0)

    def _camera_surface(self):
        pl = self.ctx.pipeline
        if pl is None:
            return None
        frame = pl.debug_frame()
        if frame is None:
            return None
        h, w = frame.shape[:2]
        for hand in self.ctx.input.raw_hands:
            pts = [(int(x * w), int(y * h)) for x, y in hand.landmarks[:, :2]]
            for a, b in CONNECTIONS:
                cv2.line(frame, pts[a], pts[b], (255, 200, 0), 2)
            for i, p in enumerate(pts):
                cv2.circle(frame, p, 5 if i == 8 else 3, (0, 255, 255) if i == 8 else (255, 0, 255), -1)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        return pygame.image.frombuffer(rgb.tobytes(), (w, h), "RGB")

    def _panel(self, surf, img, rect, label, gray=False):
        pygame.draw.rect(surf, (10, 10, 20), rect)
        if img is not None:
            if gray or img.ndim == 2:
                img = np.repeat(img[..., None], 3, axis=2) if img.ndim == 2 else img
            sm = pygame.surfarray.make_surface(np.ascontiguousarray(img.swapaxes(0, 1)))
            surf.blit(pygame.transform.scale(sm, (rect[2], rect[3])), (rect[0], rect[1]))
        pygame.draw.rect(surf, config.CYAN, rect, 2)
        self.r.text(surf, label, 16, (rect[0] + 6, rect[1] + 12), config.WHITE, "left", glow=False)

    def _draw_shadow(self, surf, fps, state_name):
        sn, r, W, H = self.ctx.sensor, self.r, config.W, config.H
        if sn.mask is not None:                                    # tint what the sensor thinks is blocked
            tint = np.zeros((sn.SW, sn.SH, 3), np.uint8)
            tint[..., 0] = (sn.hands_mask.T > 0) * 150
            tint[..., 2] = (sn.hands_mask.T > 0) * 150
            tint[..., 1] = (sn.body_mask.T > 0) * 110
            big = pygame.transform.scale(pygame.surfarray.make_surface(tint), (W, H))
            surf.blit(big, (0, 0), special_flags=pygame.BLEND_ADD)
        for b in sn.blobs:
            pygame.draw.circle(surf, config.YELLOW, (int(b["tip"][0]), int(b["tip"][1])), int(12 * config.SCALE), 3)
        mask3 = None if sn.mask is None else np.stack([sn.hands_mask] * 3, axis=2)
        panels = [("camera, warped to screen", sn.obs_img), ("expected from what we project", sn.pred_img),
                  ("difference x4", sn.err_img), ("hands (white)", mask3)]
        if self.mode == 1:
            w, h = int(W * 0.15), int(H * 0.15)
            for i, (label, img) in enumerate(panels):
                self._panel(surf, img, (10 + i * (w + 8), H - h - 10, w, h), label)
            tx, ty = 14, H - h - 30 - 20 * len(self._lines(fps, state_name))
        else:
            surf.fill((8, 8, 14))
            w, h = W // 2 - 14, H // 2 - 14
            for i, (label, img) in enumerate(panels):
                self._panel(surf, img, (8 + (i % 2) * (w + 12), 8 + (i // 2) * (h + 12), w, h), label)
            for b in sn.blobs:
                x = 8 + (w + 12) * 1 + b["tip"][0] / W * w
                y = 8 + (h + 12) * 1 + b["tip"][1] / H * h
                pygame.draw.circle(surf, config.YELLOW, (int(x), int(y)), 8, 2)
            tx, ty = 14, H // 2 + 14
        if self.mode == 1:
            for i, (txt, col) in enumerate(self._lines(fps, state_name)):
                r.text(surf, txt, 16, (tx, ty + i * S(20)), col, "left", glow=False)

    def draw(self, surf, fps, state_name):
        if self.mode == 0:
            return
        r, W, H = self.r, config.W, config.H
        inp = self.ctx.input
        if inp.mode == "shadow" and self.ctx.sensor is not None:
            self._draw_shadow(surf, fps, state_name)
            return
        cam = self._camera_surface()
        # mapped landmarks drawn in projector space (verifies calibration)
        for p in inp.all:
            if p.landmarks_px is not None:
                lp = p.landmarks_px
                for a, b in CONNECTIONS:
                    pygame.draw.line(surf, p.color, (int(lp[a][0]), int(lp[a][1])), (int(lp[b][0]), int(lp[b][1])), 2)
                for q in lp:
                    pygame.draw.circle(surf, config.WHITE, (int(q[0]), int(q[1])), 3)
        if self.mode == 1:
            w, h = S(400), S(300)
            x, y = W - w - S(10), H - h - S(10)
            if cam is not None:
                surf.blit(pygame.transform.scale(cam, (w, h)), (x, y))
            else:
                pygame.draw.rect(surf, (20, 20, 30), (x, y, w, h))
                r.text(surf, "no camera frame", 20, (x + w // 2, y + h // 2), config.YELLOW, glow=False)
            pygame.draw.rect(surf, config.CYAN, (x, y, w, h), 2)
            tx, ty = x, y - S(8)
            lines_anchor = "bottom"
        else:
            surf.fill((8, 8, 14))
            ch = H
            cw = int(H * 4 / 3)
            if cam is not None:
                surf.blit(pygame.transform.scale(cam, (cw, ch)), (0, 0))
            else:
                r.text(surf, "no camera frame", 36, (cw // 2, H // 2), config.YELLOW, glow=False)
            for p in inp.all:                       # mapped skeleton again on top of the dark panel
                pass
            tx, ty = cw + S(14), S(14)
        lines = self._lines(fps, state_name)
        if self.mode == 1:
            ty = H - S(320) - len(lines) * S(20)
            tx = W - S(410)
        for i, (txt, col) in enumerate(lines):
            r.text(surf, txt, 16, (tx, ty + i * S(20)), col, "left", glow=False)

    def _lines(self, fps, state_name):
        ctx, inp, pl = self.ctx, self.ctx.input, self.ctx.pipeline
        L = [(f"state: {state_name}   input: {inp.mode}", config.WHITE),
             (f"render fps: {fps:5.1f}", config.GREEN)]
        if pl is not None:
            L.append((f"vision: {pl.status}  {pl.backend}", config.GREEN if pl.ok else config.YELLOW))
            L.append((f"vision fps {pl.fps:4.1f}  detect {pl.detect_ms:4.1f} ms", config.WHITE))
            if not pl.ok:
                L.append((pl.message[:60], config.YELLOW))
        L.append((f"calibrated: {ctx.calib.calibrated}  hands: {inp.hands_seen}", config.WHITE))
        sn = ctx.sensor
        if sn is not None and inp.mode == "shadow":
            L.append((f"shadow: ready={sn.ready}  {sn.proc_ms:4.1f} ms  blobs={len(sn.blobs)}  "
                      f"body={int((sn.body_mask > 0).sum())}px", config.GREEN if sn.ready else config.YELLOW))
            if sn.warning:
                L.append((sn.warning[:70], config.YELLOW))
        for p in inp.pointers.values():
            col = p.color
            L.append((f"P{p.id + 1} {'LOST' if p.lost else 'ok  '} {p.source}", col))
            L.append((f" tip  {p.tip[0]:6.0f},{p.tip[1]:5.0f}  n=({p.tip[0] / config.W:.3f},{p.tip[1] / config.H:.3f})", col))
            L.append((f" palm {p.palm[0]:6.0f},{p.palm[1]:5.0f}  vel {p.speed:6.0f} px/s", col))
            L.append((f" pinch {p.pinch_ratio:4.2f} {'PINCH' if p.pinching else '     '}  point {p.pointing}", col))
        if inp.raw_tip is not None:
            L.append((f"raw cam tip: {inp.raw_tip[0]:.3f}, {inp.raw_tip[1]:.3f}", config.GREY))
        return L
