"""Find bright yellow sticky notes in the camera image and turn them into wall obstacles."""
import cv2
import numpy as np

# OpenCV HSV: H 0-179. Yellow/amber notes; avoid yellow/orange in projected content.
LOW = (18, 120, 150)
HIGH = (36, 255, 255)
_KERNEL = np.ones((5, 5), np.uint8)


def detect_notes(frame_bgr, calib, W, H, min_area=0.0012, max_notes=8):
    """Returns a list of (4,2) float arrays: note corners in screen pixels."""
    h, w = frame_bgr.shape[:2]
    small = cv2.resize(frame_bgr, (w // 2, h // 2)) if w > 320 else frame_bgr
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, LOW, HIGH)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, _KERNEL)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, _KERNEL)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    sh, sw = mask.shape[:2]
    out = []
    for c in sorted(contours, key=cv2.contourArea, reverse=True)[:max_notes]:
        if cv2.contourArea(c) < min_area * sw * sh:
            break
        box = cv2.boxPoints(cv2.minAreaRect(c)) / np.array([sw, sh], np.float32)
        scr = calib.map(box) * np.array([W, H], np.float64)
        out.append(scr)
    return out
