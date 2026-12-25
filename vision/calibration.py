"""Camera -> projector coordinate mapping using a 4-point perspective transform."""
import json
import os

import cv2
import numpy as np

import config


def corner_targets(margin=None):
    """Normalised screen positions of the four calibration targets (TL, TR, BR, BL)."""
    m = config.CALIB_MARGIN if margin is None else margin
    return np.array([[m, m], [1 - m, m], [1 - m, 1 - m], [m, 1 - m]], np.float32)


class Calibration:
    def __init__(self):
        self.H = None                       # 3x3 homography, camera-norm -> screen-norm
        self.mirror = config.MIRROR_UNCALIBRATED

    @property
    def calibrated(self):
        return self.H is not None

    def compute(self, cam_points, screen_points=None):
        cam = np.asarray(cam_points, np.float32).reshape(4, 2)
        scr = corner_targets() if screen_points is None else np.asarray(screen_points, np.float32)
        H = cv2.getPerspectiveTransform(cam, scr)
        if not np.all(np.isfinite(H)):
            raise ValueError("degenerate calibration points")
        self.H = H.astype(np.float64)
        return self.H

    def clear(self):
        self.H = None

    def map(self, pts):
        """pts: (N,2) normalised camera coords -> (N,2) normalised screen coords."""
        pts = np.asarray(pts, np.float64).reshape(-1, 2)
        if self.H is None:
            out = pts.copy()
            if self.mirror:
                out[:, 0] = 1.0 - out[:, 0]
            return out
        ones = np.ones((len(pts), 1))
        p = np.hstack([pts, ones]) @ self.H.T
        w = np.where(np.abs(p[:, 2:3]) < 1e-9, 1e-9, p[:, 2:3])
        return p[:, :2] / w

    def camera_roi(self, margin=0.12):
        """Bounding box (x0,y0,x1,y1, normalised camera coords) of the projected wall, or None."""
        if self.H is None:
            return None
        try:
            inv = np.linalg.inv(self.H)
        except np.linalg.LinAlgError:
            return None
        corners = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float64)
        p = np.hstack([corners, np.ones((4, 1))]) @ inv.T
        pts = p[:, :2] / np.where(np.abs(p[:, 2:3]) < 1e-9, 1e-9, p[:, 2:3])
        x0, y0 = pts.min(axis=0) - margin
        x1, y1 = pts.max(axis=0) + margin
        return (float(max(0, x0)), float(max(0, y0)), float(min(1, x1)), float(min(1, y1)))

    # ------------------------------------------------------------ persistence
    def save(self, path=None):
        path = path or config.CALIB_PATH
        with open(path, "w") as fh:
            json.dump({"H": self.H.tolist()}, fh)

    def load(self, path=None):
        path = path or config.CALIB_PATH
        if not os.path.isfile(path):
            return False
        try:
            with open(path) as fh:
                H = np.array(json.load(fh)["H"], np.float64)
            if H.shape != (3, 3) or not np.all(np.isfinite(H)):
                return False
            self.H = H
            return True
        except Exception:
            return False
