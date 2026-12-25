"""Gesture helpers: smoothing, pinch/point detection, swipe and dwell logic.
All functions work on normalised coordinates unless noted otherwise."""
import math

import numpy as np

import config
from vision.hand_tracker import (WRIST, THUMB_TIP, INDEX_TIP, INDEX_PIP, MIDDLE_MCP,
                                 MIDDLE_TIP, MIDDLE_PIP, RING_TIP, RING_PIP,
                                 PINKY_TIP, PINKY_PIP)

PALM_IDS = (0, 5, 9, 13, 17)
_FINGER_PAIRS = ((INDEX_TIP, INDEX_PIP), (MIDDLE_TIP, MIDDLE_PIP),
                 (RING_TIP, RING_PIP), (PINKY_TIP, PINKY_PIP))


class OneEuro:
    """One-Euro filter (Casiez et al.): heavy smoothing when slow, low lag when fast."""

    def __init__(self, mincutoff=None, beta=None, dcutoff=1.0):
        self.mincutoff = mincutoff or config.ONE_EURO_MINCUTOFF
        self.beta = config.ONE_EURO_BETA if beta is None else beta
        self.dcutoff = dcutoff
        self.x = None
        self.dx = None
        self.t = None

    @staticmethod
    def _alpha(cutoff, dt):
        tau = 1.0 / (2.0 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / max(dt, 1e-4))

    def reset(self):
        self.x = self.dx = self.t = None

    def __call__(self, x, t):
        x = np.asarray(x, np.float64)
        if self.x is None:
            self.x, self.dx, self.t = x.copy(), np.zeros_like(x), t
            return x
        dt = max(t - self.t, 1e-4)
        self.t = t
        a_d = self._alpha(self.dcutoff, dt)
        dx = (x - self.x) / dt
        self.dx = a_d * dx + (1 - a_d) * self.dx
        speed = float(np.linalg.norm(self.dx))
        a = self._alpha(self.mincutoff + self.beta * speed * 100.0, dt)
        self.x = a * x + (1 - a) * self.x
        return self.x.copy()


class Hysteresis:
    """Boolean state with separate on/off thresholds (low value = active)."""

    def __init__(self, on, off):
        self.on, self.off, self.state = on, off, False

    def update(self, value):
        if self.state:
            if value > self.off:
                self.state = False
        elif value < self.on:
            self.state = True
        return self.state


def hand_features(lm, aspect=1.0):
    """lm: (21,3) landmarks -> dict with palm, pinch ratio, extended flags, pointing.
    `aspect` (frame width/height) un-squashes normalised coords so distances are isotropic."""
    xy = lm[:, :2] * np.array([aspect, 1.0])
    size = float(np.linalg.norm(xy[WRIST] - xy[MIDDLE_MCP])) + 1e-6
    pinch = float(np.linalg.norm(xy[THUMB_TIP] - xy[INDEX_TIP])) / size
    wrist = xy[WRIST]
    ext = [bool(np.linalg.norm(xy[t] - wrist) > np.linalg.norm(xy[p] - wrist) * 1.08)
           for t, p in _FINGER_PAIRS]
    return {
        "palm": lm[list(PALM_IDS), :2].mean(axis=0),
        "pinch_ratio": pinch,
        "extended": ext,                       # index, middle, ring, pinky
        "pointing": ext[0] and not ext[1] and not ext[2] and not ext[3],
        "size": size,
    }


class SwipeDetector:
    """Fires once when pointer speed spikes; returns 'left'|'right'|'up'|'down'|None."""

    def __init__(self, cooldown=0.6):
        self.cooldown = cooldown
        self._cool = 0.0

    def update(self, vel, dt):
        self._cool = max(0.0, self._cool - dt)
        if self._cool > 0:
            return None
        speed = math.hypot(vel[0], vel[1])
        if speed < config.SWIPE_SPEED * config.SCALE:
            return None
        self._cool = self.cooldown
        if abs(vel[0]) > abs(vel[1]):
            return "right" if vel[0] > 0 else "left"
        return "down" if vel[1] > 0 else "up"


class Dwell:
    """Accumulates time while `inside`; fires once when the duration is reached."""

    def __init__(self, duration=None):
        self.duration = duration or config.DWELL_TIME
        self.t = 0.0
        self._fired = False

    @property
    def progress(self):
        return min(1.0, self.t / self.duration)

    def reset(self):
        self.t, self._fired = 0.0, False

    def update(self, inside, dt):
        if not inside:
            self.t = max(0.0, self.t - dt * 2.5)
            self._fired = False
            return False
        self.t += dt
        if self.t >= self.duration and not self._fired:
            self._fired = True
            return True
        return False
