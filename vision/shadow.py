"""Occlusion ("shadow") sensing: compare what we PROJECT with what the camera SEES.

For every pixel we learn how bright the camera sees the wall when we project black, grey and
white (photometric calibration). From that we can PREDICT the camera image for any frame we
render. Wherever the real camera image is clearly different from the prediction, something is
between the projector and the wall (a hand, an arm, a head) - or casting a shadow on it.

No hand model, no landmarks: it works at any distance, in any skin tone, and is immune to the
projected light washing out the hand. Limits: it can only sense where the projection (or the
room light) is bright enough, so scenes are lifted with a faint "wash" (config.SHADOW_WASH).

Pipeline per camera frame:
    camera frame -> warp into screen space (homography) -> compare with the last K predictions
    (min error absorbs camera/projector latency) -> threshold -> clean up -> split BODY (wide
    blobs, removed) from HANDS (thin things such as arms) -> blobs with a fingertip estimate.
"""
import math
import os
import time
from collections import deque

import cv2
import numpy as np

import config
from vision.calibration import corner_targets

_K3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
_K5 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
CAM_W, CAM_H = 320, 240          # camera frames are shrunk to this before warping


class ShadowSensor:
    def __init__(self, calib):
        self.calib = calib
        self.SW, self.SH = config.SHADOW_W, config.SHADOW_H
        self.off = self.gain = None          # (SH,SW,3) float32 photometric model
        self.gamma = 1.0
        self._lut = np.arange(256, dtype=np.float32) / 255.0
        self.preds = deque(maxlen=config.SHADOW_HISTORY)
        z = np.zeros((self.SH, self.SW), np.uint8)
        self.mask, self.hands_mask, self.body_mask = z.copy(), z.copy(), z.copy()
        self.blobs = []
        self.seq = 0
        self.stamp = 0.0
        self.proc_ms = 0.0
        self.warning = ""
        self.obs_img = self.pred_img = self.err_img = None     # debug images (uint8)
        self._int_hands = self._int_raw = None
        self._M = None
        self._M_key = None
        self._cam_seq = -1
        self._finish_mask(z)

    # ----------------------------------------------------------------- state
    @property
    def ready(self):
        return self.calib.calibrated and self.off is not None

    # ------------------------------------------------------------ persistence
    def save(self, path=None):
        np.savez(path or config.SHADOW_CAL_PATH, off=self.off, gain=self.gain, gamma=self.gamma)

    def load(self, path=None):
        path = path or config.SHADOW_CAL_PATH
        if not os.path.isfile(path):
            return False
        try:
            d = np.load(path)
            off, gain = d["off"].astype(np.float32), d["gain"].astype(np.float32)
            if (off.shape != (self.SH, self.SW, 3) or gain.shape != off.shape
                    or not np.isfinite(off).all() or not np.isfinite(gain).all()
                    or not np.isfinite(float(d["gamma"])) or float(d["gamma"]) <= 0):
                return False
            self.off, self.gain = off, gain
            self._set_gamma(float(d["gamma"]))
            return True
        except Exception:
            return False

    def _set_gamma(self, g):
        self.gamma = g
        self._lut = (np.arange(256, dtype=np.float32) / 255.0) ** g

    # ------------------------------------------------------------- geometry
    def _matrix(self):
        H = self.calib.H
        key = None if H is None else H.tobytes()
        if key != self._M_key:
            self._M_key = key
            if H is None:
                self._M = None
            else:
                Cn = np.diag([1.0 / CAM_W, 1.0 / CAM_H, 1.0])
                S = np.diag([float(self.SW), float(self.SH), 1.0])
                self._M = S @ H @ Cn
        return self._M

    def warp(self, cam_bgr):
        """Camera frame -> (SH,SW,3) float32 RGB in screen space."""
        M = self._matrix()
        if M is None:
            raise RuntimeError("geometric calibration missing")
        small = cv2.resize(cam_bgr, (CAM_W, CAM_H), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        out = cv2.warpPerspective(rgb, M, (self.SW, self.SH), flags=cv2.INTER_LINEAR,
                                  borderMode=cv2.BORDER_REPLICATE)
        return out.astype(np.float32)

    @staticmethod
    def find_dot(black_bgr, dot_bgr):
        """Centre (normalised camera coords) of a projected bright dot, or None."""
        g0 = cv2.cvtColor(black_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
        g1 = cv2.cvtColor(dot_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
        d = cv2.GaussianBlur(np.clip(g1 - g0, 0, 255), (5, 5), 0)
        peak = float(d.max())
        if peak < 20:
            return None
        bw = (d > peak * 0.5).astype(np.uint8)
        cnts, _ = cv2.findContours(bw, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts:
            return None
        c = max(cnts, key=cv2.contourArea)
        if cv2.contourArea(c) < 8:
            return None
        m = cv2.moments(c)
        h, w = g0.shape
        return (m["m10"] / m["m00"] / w, m["m01"] / m["m00"] / h)

    def calibrate_geometry(self, black_bgr, dot_frames):
        """dot_frames: 4 camera frames, each showing ONE corner dot (TL, TR, BR, BL)."""
        pts = [self.find_dot(black_bgr, f) for f in dot_frames]
        if any(p is None for p in pts):
            bad = [i + 1 for i, p in enumerate(pts) if p is None]
            raise ValueError(f"could not see calibration dot(s) {bad} - is the whole wall in the camera view "
                             f"and the room not too bright?")
        self.calib.compute(np.array(pts, np.float64))
        self._M_key = None
        self.preds.clear()
        return pts

    def set_photometric(self, black_bgr, white_bgr, grey_bgr):
        B, Wh, G = self.warp(black_bgr), self.warp(white_bgr), self.warp(grey_bgr)
        contrast = (Wh - B).mean(axis=2)
        if float(np.median(contrast)) < 12:
            raise ValueError("Projection contrast is too low. Check projector alignment and camera exposure, then recalibrate.")
        gain = np.maximum(Wh - B, 10.0)
        r = np.clip((G - B) / gain, 0.03, 0.97)
        gam = float(np.clip(np.median(np.log(r) / math.log(128.0 / 255.0)), 0.6, 3.2))
        self.off, self.gain = B.astype(np.float32), gain.astype(np.float32)
        self._set_gamma(gam)
        sat = float((Wh >= 250).mean())
        self.warning = ("Camera is saturated by the white frame - lower the webcam exposure."
                        if sat > 0.25 else "")
        self.preds.clear()

    # ------------------------------------------------------------- run-time
    def push_rendered(self, small_rgb):
        """small_rgb: (SH,SW,3) uint8 copy of what is being projected right now."""
        if not self.ready:
            return
        pred = self.off + self.gain * self._lut[small_rgb]
        self.preds.append(pred)

    def update(self, pipeline):
        """Pull the newest camera frame from the vision thread (no-op if nothing new)."""
        seq, stamp, frame = pipeline.frame_snapshot()
        if frame is None or pipeline.status != "running" or time.perf_counter() - stamp > 1.0:
            if self.blobs or self.mask.any():
                self._finish_mask(np.zeros((self.SH, self.SW), np.uint8))
            return False
        if seq == self._cam_seq:
            return False
        self._cam_seq = seq
        self.process(frame)
        return True

    def process(self, cam_bgr):
        t0 = time.perf_counter()
        if not (self.ready and self.preds):
            self._finish_mask(np.zeros((self.SH, self.SW), np.uint8))
            return
        obs = self.warp(cam_bgr)
        best = None
        for p in self.preds:                       # min over recent predictions = latency tolerant
            e = np.abs(obs - p).max(axis=2)
            best = e if best is None else np.minimum(best, e)
        thr = config.SHADOW_T0 + config.SHADOW_T1 * obs.mean(axis=2)
        raw = ((best > thr).astype(np.uint8)) * 255
        # Ignore pixels outside the camera's actual field of view. The
        # replicated warp border otherwise looks like a persistent shadow.
        M = self._matrix()
        valid = cv2.warpPerspective(np.ones((CAM_H, CAM_W), np.uint8), M,
                                    (self.SW, self.SH), flags=cv2.INTER_NEAREST)
        raw[valid == 0] = 0
        raw = cv2.medianBlur(raw, 3)
        raw = cv2.morphologyEx(raw, cv2.MORPH_OPEN, _K3)
        raw = cv2.morphologyEx(raw, cv2.MORPH_CLOSE, _K5)
        self.obs_img = np.clip(obs, 0, 255).astype(np.uint8)
        self.pred_img = np.clip(self.preds[-1], 0, 255).astype(np.uint8)
        self.err_img = np.clip(best * 4, 0, 255).astype(np.uint8)
        self._finish_mask(raw)
        self.proc_ms = (time.perf_counter() - t0) * 1000.0

    def inject_mask(self, raw):
        """Testing / replay: feed a raw occlusion mask (SH,SW) directly."""
        self._finish_mask((np.asarray(raw) > 0).astype(np.uint8) * 255)

    # ----------------------------------------------------- mask post-process
    def _finish_mask(self, raw):
        SW, SH = self.SW, self.SH
        k = max(3, int(round(config.SHADOW_BODY_KERNEL * SW))) | 1
        se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
        body = cv2.morphologyEx(raw, cv2.MORPH_OPEN, se)
        # Remove the body itself with a small safety margin. A body-sized
        # dilation also erased hands and arms that touched the torso.
        body_d = cv2.dilate(body, _K3)
        hands = cv2.bitwise_and(raw, cv2.bitwise_not(body_d))
        hands = cv2.morphologyEx(hands, cv2.MORPH_OPEN, _K3)
        self.mask, self.body_mask, self.hands_mask = raw, body, hands
        self._int_raw = cv2.integral((raw > 0).astype(np.uint8))
        self._int_hands = cv2.integral((hands > 0).astype(np.uint8))
        self.blobs = self._extract_blobs(hands, body_d)
        self.seq += 1
        self.stamp = time.perf_counter()

    def _extract_blobs(self, hands, body_d):
        SW, SH = self.SW, self.SH
        n, labels, stats, cents = cv2.connectedComponentsWithStats(hands, connectivity=8)
        near_body = cv2.dilate(body_d, _K3) > 0
        sx, sy = config.W / SW, config.H / SH
        out = []
        order = sorted(range(1, n), key=lambda i: -stats[i, 4])[:4]
        for i in order:
            area = int(stats[i, 4])
            if area < config.SHADOW_MIN_AREA * SW * SH:
                continue
            x, y, w, h = [int(v) for v in stats[i, :4]]
            ys, xs = np.nonzero(labels[y:y + h, x:x + w] == i)
            xs, ys = xs + x, ys + y
            nb = near_body[ys, xs]
            if nb.any():
                base = (xs[nb].mean(), ys[nb].mean())          # where the arm joins the body
            else:
                border = (xs == 0) | (xs == SW - 1) | (ys == 0) | (ys == SH - 1)
                base = (xs[border].mean(), ys[border].mean()) if border.any() else (cents[i][0], float(ys.max()))
            d2 = (xs - base[0]) ** 2 + (ys - base[1]) ** 2
            j = int(d2.argmax())
            out.append({
                "tip": ((xs[j] + 0.5) * sx, (ys[j] + 0.5) * sy),
                "centroid": (cents[i][0] * sx, cents[i][1] * sy),
                "area": area / float(SW * SH),
                "bbox": (x * sx, y * sy, w * sx, h * sy),
            })
        return out

    # ----------------------------------------------------------------- queries
    def coverage(self, rect, which="hands"):
        """Fraction (0..1) of a screen-pixel rect (x,y,w,h) that is occluded."""
        SW, SH = self.SW, self.SH
        sx, sy = SW / float(config.W), SH / float(config.H)
        x, y, w, h = rect[0], rect[1], rect[2], rect[3]
        x0, y0 = max(0, int(math.floor(x * sx))), max(0, int(math.floor(y * sy)))
        x1, y1 = min(SW, int(math.ceil((x + w) * sx))), min(SH, int(math.ceil((y + h) * sy)))
        if x1 <= x0 or y1 <= y0:
            return 0.0
        I = self._int_hands if which == "hands" else self._int_raw
        s = int(I[y1, x1]) - int(I[y0, x1]) - int(I[y1, x0]) + int(I[y0, x0])
        return s / float((x1 - x0) * (y1 - y0))

    def centroid(self, rect, which="raw"):
        """Centre (screen px) of the occluded pixels inside rect, or None."""
        SW, SH = self.SW, self.SH
        sx, sy = SW / float(config.W), SH / float(config.H)
        x0, y0 = max(0, int(rect[0] * sx)), max(0, int(rect[1] * sy))
        x1, y1 = min(SW, int(math.ceil((rect[0] + rect[2]) * sx))), min(SH, int(math.ceil((rect[1] + rect[3]) * sy)))
        m = (self.mask if which == "raw" else self.hands_mask)[y0:y1, x0:x1]
        ys, xs = np.nonzero(m)
        if len(xs) == 0:
            return None
        return ((xs.mean() + x0 + 0.5) / sx, (ys.mean() + y0 + 0.5) / sy)
