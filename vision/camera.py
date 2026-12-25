"""Robust webcam wrapper: reuses one frame buffer and can reopen after a disconnect."""
import sys
import time

import cv2
import numpy as np

import config


class Camera:
    def __init__(self, index=None, width=None, height=None, fps=None):
        self.index = config.CAMERA_INDEX if index is None else index
        self.width = width or config.CAM_W
        self.height = height or config.CAM_H
        self.fps = fps or config.CAM_FPS
        self.cap = None
        self.frame = None            # reused BGR buffer
        self._last_open_try = 0.0

    @property
    def is_open(self):
        return self.cap is not None and self.cap.isOpened()

    def open(self):
        self.release()
        backend = cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY
        try:
            cap = cv2.VideoCapture(self.index, backend)
        except Exception:
            return False
        if not cap or not cap.isOpened():
            return False
        if self.width > 640 and config.CAM_FOURCC:
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*config.CAM_FOURCC))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)   # always the freshest frame
        # Leave focus under the camera driver's control unless it is adjusted externally.
        self.cap = cap
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or self.width
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or self.height
        self.frame = np.zeros((h, w, 3), np.uint8)
        return True

    def read(self):
        """Return the (reused) frame, or None if the grab failed."""
        if not self.is_open:
            return None
        try:
            ok, frame = self.cap.read(self.frame)
            if ok and frame is not None:
                self.frame = frame
        except Exception:
            return None
        return self.frame if ok else None

    def release(self):
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
        self.cap = None


def list_cameras(max_index=6):
    """Probe camera indices; used by `python main.py --list-cameras`."""
    found = []
    backend = cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY
    for i in range(max_index):
        cap = cv2.VideoCapture(i, backend)
        if cap and cap.isOpened():
            ok, frame = cap.read()
            if ok:
                found.append((i, frame.shape[1], frame.shape[0]))
        if cap:
            cap.release()
        time.sleep(0.05)
    return found
