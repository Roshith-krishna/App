"""MediaPipe hand landmark detection with two interchangeable back-ends.

1. Legacy ``mp.solutions.hands``  - ships its model inside the wheel (fully offline).
2. ``mediapipe.tasks`` HandLandmarker - needs ``assets/models/hand_landmarker.task``
   (download once with ``python scripts/download_model.py``; nothing is fetched at runtime).
"""
import os

import numpy as np

import config

# Landmark indices (MediaPipe hand topology)
WRIST, THUMB_TIP, INDEX_MCP, INDEX_PIP, INDEX_TIP = 0, 4, 5, 6, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP = 9, 10, 12
RING_MCP, RING_PIP, RING_TIP = 13, 14, 16
PINKY_MCP, PINKY_PIP, PINKY_TIP = 17, 18, 20
FINGERTIPS = (INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP)
CONNECTIONS = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
               (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15),
               (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)]


class TrackerUnavailable(Exception):
    """Raised when no usable MediaPipe hand back-end exists."""


class Hand:
    __slots__ = ("landmarks", "label", "score", "aspect")

    def __init__(self, landmarks, label="", score=1.0, aspect=1.0):
        self.landmarks = landmarks      # (21, 3) float32, normalised camera coords
        self.label = label
        self.score = score
        self.aspect = aspect            # frame width / height, so gesture maths can use true proportions


class HandTracker:
    def __init__(self, max_hands=None, model_path=None, static=False):
        self.static = static            # True: every call is an independent image (tiles / crops)
        self.max_hands = max_hands or config.MAX_HANDS
        self.model_path = model_path or config.MODEL_PATH
        self.backend = None
        self._impl = None
        self._last_ts = 0
        try:
            import mediapipe as mp
        except Exception as exc:            # pragma: no cover - import problems
            raise TrackerUnavailable(f"mediapipe is not installed ({exc})")
        self._mp = mp
        if hasattr(mp, "solutions") and hasattr(mp.solutions, "hands"):
            self._impl = mp.solutions.hands.Hands(
                static_image_mode=static, max_num_hands=self.max_hands, model_complexity=0,
                min_detection_confidence=config.DETECT_CONF,
                min_tracking_confidence=config.TRACK_CONF)
            self.backend = "solutions"
        else:
            if not os.path.isfile(self.model_path):
                raise TrackerUnavailable(
                    "This MediaPipe build has no bundled hand model. Run "
                    "'python scripts/download_model.py' once (needs internet), or copy "
                    f"hand_landmarker.task to {self.model_path}")
            try:
                from mediapipe.tasks import python as mp_python
                from mediapipe.tasks.python import vision
                opts = vision.HandLandmarkerOptions(
                    base_options=mp_python.BaseOptions(model_asset_path=self.model_path),
                    running_mode=vision.RunningMode.IMAGE if static else vision.RunningMode.VIDEO,
                    num_hands=self.max_hands,
                    min_hand_detection_confidence=config.DETECT_CONF,
                    min_hand_presence_confidence=config.DETECT_CONF,
                    min_tracking_confidence=config.TRACK_CONF)
                self._impl = vision.HandLandmarker.create_from_options(opts)
            except Exception as exc:
                raise TrackerUnavailable(f"could not load hand model: {exc}")
            self.backend = "tasks"

    def detect(self, rgb, ts_ms):
        """rgb: contiguous uint8 HxWx3 array. Returns a list of Hand."""
        hands = []
        if self.backend == "solutions":
            rgb.flags.writeable = False
            res = self._impl.process(rgb)
            rgb.flags.writeable = True
            if res.multi_hand_landmarks:
                labels = res.multi_handedness or [None] * len(res.multi_hand_landmarks)
                for lm, hd in zip(res.multi_hand_landmarks, labels):
                    arr = np.array([(p.x, p.y, p.z) for p in lm.landmark], np.float32)
                    cls = hd.classification[0] if hd else None
                    hands.append(Hand(arr, cls.label if cls else "", cls.score if cls else 1.0))
        else:
            img = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
            if self.static:
                res = self._impl.detect(img)
            else:
                ts_ms = max(int(ts_ms), self._last_ts + 1)      # must be strictly increasing
                self._last_ts = ts_ms
                res = self._impl.detect_for_video(img, ts_ms)
            for i, lm in enumerate(res.hand_landmarks or []):
                arr = np.array([(p.x, p.y, p.z) for p in lm], np.float32)
                cat = res.handedness[i][0] if res.handedness else None
                hands.append(Hand(arr, cat.category_name if cat else "",
                                  cat.score if cat else 1.0))
        return hands

    def close(self):
        try:
            if self._impl is not None:
                self._impl.close()
        except Exception:
            pass
