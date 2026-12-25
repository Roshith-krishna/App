"""Unified pointer input: MediaPipe hands (camera mode) or mouse+keyboard (mouse mode).

Every game only talks to `Pointer` objects in screen pixels, so all games work the
same with a camera, a projector, or just a mouse on a laptop.
"""
import math
import time

import numpy as np
import pygame

import config
from vision.gestures import OneEuro, Hysteresis, SwipeDetector, hand_features
from vision.hand_tracker import FINGERTIPS


class Pointer:
    """One tracked hand (or the mouse). Positions are in logical screen pixels."""

    def __init__(self, pid):
        self.id = pid                    # slot: 0 = player 1 (left), 1 = player 2 (right)
        self.source = "hand"
        self.tip = np.zeros(2)           # index fingertip (smoothed)
        self.prev_tip = np.zeros(2)
        self.palm = np.zeros(2)
        self.prev_palm = np.zeros(2)
        self.thumb = np.zeros(2)
        self.fingers = np.zeros((4, 2))  # index, middle, ring, pinky tips
        self.extended = [True, False, False, False]
        self.vel = np.zeros(2)           # px/s of the fingertip
        self.palm_vel = np.zeros(2)
        self.speed = 0.0
        self.palm_speed = 0.0
        self.pinching = False
        self.pinch_down = False          # edge: pinch started this frame
        self.pinch_up = False
        self.pointing = True
        self.pinch_ratio = 1.0
        self.visible = True
        self.lost = False                # held in place during tracking loss
        self.swipe = None                # 'left'/'right'/'up'/'down' on the frame it fires
        self.landmarks_px = None         # (21,2) for debug drawing
        self.trail = []                  # recent tip positions for cursor trail
        self.last_seen = time.perf_counter()
        # internals
        self._f_tip = OneEuro()
        self._f_palm = OneEuro()
        self._f_thumb = OneEuro()
        self._pinch = Hysteresis(config.PINCH_ON, config.PINCH_OFF)
        self._swipe = SwipeDetector()
        self._tgt_tip = np.zeros(2)
        self._tgt_palm = np.zeros(2)
        self._tgt_thumb = np.zeros(2)
        self._tgt_fingers = np.zeros((4, 2))
        self._first = True

    @property
    def color(self):
        return config.PLAYER_COLORS[self.id % 2]

    @property
    def zone(self):
        return 0 if self.tip[0] < config.W / 2 else 1

    def inside(self, rect):
        return rect[0] <= self.tip[0] <= rect[0] + rect[2] and rect[1] <= self.tip[1] <= rect[1] + rect[3]


class InputManager:
    def __init__(self, pipeline, calibration, mode="camera", sensor=None):
        self.sensor = sensor              # ShadowSensor (occlusion mode)
        self.pipeline = pipeline
        self.calib = calibration
        self.mode = mode                  # 'camera' (hand tracking) | 'shadow' (occlusion) | 'mouse'
        self.pointers = {}                # slot -> Pointer
        self._seq = -1
        self.raw_hands = []               # last detection result (camera coords) for debug
        self.raw_tip = None               # raw normalised camera coords of first hand
        self.p2_keys_active = False
        self._p2_pos = np.array([config.W * 0.75, config.H * 0.5])
        self._mouse_pinch = False
        self.hands_seen = 0

    # ------------------------------------------------------------------ API
    @property
    def raw_seq(self):
        return self._seq

    def set_mode(self, mode):
        self.mode = mode
        self.pointers.clear()
        self._seq = -1
        self.p2_keys_active = False

    @property
    def active(self):
        """Pointers that are really being tracked (not in tracking-loss hold)."""
        return [p for p in self.pointers.values() if p.visible and not p.lost]

    @property
    def all(self):
        return [p for p in self.pointers.values() if p.visible]

    def player_pointer(self, player, include_lost=True):
        p = self.pointers.get(player)
        if p is None or not p.visible:
            return None
        if p.lost and not include_lost:
            return None
        return p

    def any_pinch_down(self):
        return any(p.pinch_down for p in self.active)

    # --------------------------------------------------------------- update
    def update(self, dt, events=None):
        for p in self.pointers.values():
            p.pinch_down = p.pinch_up = False
            p.swipe = None
        if self.mode == "mouse":
            self._update_mouse(dt, events or [])
        elif self.mode == "shadow":
            self._update_shadow(dt)
        else:
            self._update_camera(dt)
        for slot in [s for s, p in self.pointers.items() if not p.visible]:
            del self.pointers[slot]

    # ---------------------------------------------------------- camera mode
    def _update_camera(self, dt):
        hands, seq, stamp = self.pipeline.latest() if self.pipeline else ([], -1, 0)
        if seq != self._seq:
            self._seq = seq
            self.raw_hands = hands
            self._ingest(hands, stamp)
        self._tail(dt)

    def _update_shadow(self, dt):
        """Occlusion mode: each thin blob in the shadow mask becomes a pointer (tip = fingertip estimate)."""
        sn = self.sensor
        if sn is None:
            return
        if sn.seq != self._seq:
            self._seq = sn.seq
            self.raw_hands = []
            self.hands_seen = len(sn.blobs)
            samples = []
            for b in sn.blobs:
                tip = np.array(b["tip"], np.float64)
                palm = np.array(b["centroid"], np.float64)
                samples.append({"tip": tip, "palm": palm, "thumb": tip.copy(),
                                "fingers": np.tile(tip, (4, 1)), "extended": [True] * 4,
                                "pointing": True, "pinch_ratio": 1.0, "scr": None, "raw": None,
                                "source": "shadow"})
            self._assign(samples, sn.stamp or time.perf_counter())
        self._tail(dt)

    def _tail(self, dt):
        now = time.perf_counter()
        for slot, p in list(self.pointers.items()):
            age = now - p.last_seen
            if age > 0.25 and not p.lost:       # detector stalled or hand vanished
                p.lost = True
            if p.lost:
                p.vel[:] = 0
                p.speed = 0.0
                if age > config.TRACK_LOSS_GRACE:
                    p.visible = False
        self._render_smooth(dt)

    def _ingest(self, hands, stamp):
        W, H = config.W, config.H
        scale = np.array([W, H], np.float64)
        self.hands_seen = len(hands)
        samples = []
        for h in hands[:config.MAX_HANDS]:
            feat = hand_features(h.landmarks, h.aspect)
            scr = np.clip(self.calib.map(h.landmarks[:, :2]), -0.05, 1.05) * scale
            samples.append({"tip": scr[8], "palm": scr[[0, 5, 9, 13, 17]].mean(axis=0), "thumb": scr[4],
                            "fingers": scr[list(FINGERTIPS)], "extended": feat["extended"],
                            "pointing": feat["pointing"], "pinch_ratio": feat["pinch_ratio"],
                            "scr": scr, "raw": h.landmarks[:, :2], "source": "hand"})
        self.raw_tip = samples[0]["raw"][8].copy() if samples else None
        self._assign(samples, stamp)

    def _assign(self, samples, stamp):
        """Match samples (hands or shadow blobs) to player slots: proximity first, then screen zone."""
        now = time.perf_counter()
        W = config.W
        unmatched = list(range(len(samples)))
        assigned = {}
        cand = []
        for slot, p in self.pointers.items():
            for i, s in enumerate(samples):
                cand.append((float(np.linalg.norm(p._tgt_tip - s["tip"])), slot, i))
        for d, slot, i in sorted(cand, key=lambda c: c[0]):
            if slot in assigned or i not in unmatched or d > 0.30 * W:
                continue
            assigned[slot] = i
            unmatched.remove(i)
        for i in sorted(unmatched, key=lambda k: samples[k]["tip"][0]):
            free = [s for s in (0, 1) if s not in assigned]
            if not free:
                break
            pref = 0 if samples[i]["tip"][0] < W / 2 else 1
            slot = pref if pref in free else free[0]
            assigned[slot] = i
            if slot not in self.pointers:
                self.pointers[slot] = Pointer(slot)
        for slot, p in self.pointers.items():
            if slot not in assigned:
                if not p.lost:
                    p.lost = True
                continue
            s = samples[assigned[slot]]
            t = stamp if stamp else now
            p.source = s["source"]
            p.lost = False
            p.visible = True
            p.last_seen = now
            p._tgt_tip = self._filter(p._f_tip, s["tip"], t)
            p._tgt_thumb = self._filter(p._f_thumb, s["thumb"], t)
            p._tgt_palm = self._filter(p._f_palm, s["palm"], t)
            fingers = np.asarray(s["fingers"], np.float64)
            p._tgt_fingers = fingers if p._first else 0.5 * p._tgt_fingers + 0.5 * fingers
            p.extended = s["extended"]
            p.pointing = s["pointing"]
            p.pinch_ratio = s["pinch_ratio"]
            was = p.pinching
            p.pinching = p._pinch.update(s["pinch_ratio"])
            if p.pinching and not was:
                p.pinch_down = True
            if was and not p.pinching:
                p.pinch_up = True
            p.landmarks_px = s["scr"]
            if p._first:
                p.tip[:] = p._tgt_tip
                p.prev_tip[:] = p._tgt_tip
                p.palm[:] = p._tgt_palm
                p.prev_palm[:] = p._tgt_palm
                p.thumb[:] = p._tgt_thumb
                p.fingers[:] = p._tgt_fingers
                p._first = False

    @staticmethod
    def _filter(f, value, t):
        return f(value, t)

    def _render_smooth(self, dt):
        """Run at render rate: ease pointers toward the latest detection (60 fps motion
        from a 30 fps camera) and derive per-frame velocity."""
        k = 1.0 - math.exp(-config.POINTER_RESPONSE * dt)
        for p in self.pointers.values():
            if p.source == "mouse" or not p.visible:
                continue
            p.prev_tip[:] = p.tip
            p.prev_palm[:] = p.palm
            if not p.lost:
                p.tip += (p._tgt_tip - p.tip) * k
                p.palm += (p._tgt_palm - p.palm) * k
                p.thumb += (p._tgt_thumb - p.thumb) * k
                p.fingers += (p._tgt_fingers - p.fingers) * k
            self._finish_pointer(p, dt)

    def _finish_pointer(self, p, dt):
        dt = max(dt, 1e-4)
        p.vel = (p.tip - p.prev_tip) / dt
        p.palm_vel = (p.palm - p.prev_palm) / dt
        p.speed = float(np.hypot(p.vel[0], p.vel[1]))
        p.palm_speed = float(np.hypot(p.palm_vel[0], p.palm_vel[1]))
        p.trail.append((float(p.tip[0]), float(p.tip[1])))
        if len(p.trail) > 14:
            del p.trail[0]
        if not p.lost:
            p.swipe = p._swipe.update(p.vel, dt)

    # ----------------------------------------------------------- mouse mode
    def _update_mouse(self, dt, events):
        W, H = config.W, config.H
        for ev in events:
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                self._mouse_pinch = True
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                self._mouse_pinch = False
        p = self.pointers.get(0)
        if p is None:
            p = self.pointers[0] = Pointer(0)
        p.source = "mouse"
        p.visible = True
        p.lost = False
        mx, my = pygame.mouse.get_pos()
        pos = np.array([mx, my], np.float64)
        p.prev_tip[:] = p.tip
        p.prev_palm[:] = p.palm
        if p._first:
            p.prev_tip[:] = pos
            p.prev_palm[:] = pos
            p._first = False
        p.tip[:] = pos
        p.palm[:] = pos
        p.thumb[:] = pos
        p.fingers[:] = pos
        p.extended = [True, False, False, False]
        was = p.pinching
        p.pinching = self._mouse_pinch
        p.pinch_down = p.pinching and not was
        p.pinch_up = was and not p.pinching
        p.landmarks_px = None
        self._finish_pointer(p, dt)
        # --- player 2 on the keyboard
        keys = pygame.key.get_pressed()
        dx = (keys[pygame.K_RIGHT] - keys[pygame.K_LEFT])
        dy = (keys[pygame.K_DOWN] - keys[pygame.K_UP])
        if dx or dy:
            self.p2_keys_active = True
        if self.p2_keys_active:
            q = self.pointers.get(1)
            if q is None:
                q = self.pointers[1] = Pointer(1)
            q.source = "mouse"
            q.visible = True
            q.lost = False
            spd = 750 * config.SCALE * (1.8 if (keys[pygame.K_RCTRL] or keys[pygame.K_LCTRL]) else 1.0)
            self._p2_pos += np.array([dx, dy], np.float64) * spd * dt
            self._p2_pos[0] = min(max(self._p2_pos[0], 0), W)
            self._p2_pos[1] = min(max(self._p2_pos[1], 0), H)
            q.prev_tip[:] = q.tip
            q.prev_palm[:] = q.palm
            if q._first:
                q.prev_tip[:] = self._p2_pos
                q.prev_palm[:] = self._p2_pos
                q._first = False
            q.tip[:] = self._p2_pos
            q.palm[:] = self._p2_pos
            q.thumb[:] = self._p2_pos
            q.fingers[:] = self._p2_pos
            was = q.pinching
            q.pinching = bool(keys[pygame.K_RSHIFT] or keys[pygame.K_RETURN] or keys[pygame.K_KP_ENTER])
            q.pinch_down = q.pinching and not was
            q.pinch_up = was and not q.pinching
            self._finish_pointer(q, dt)
