"""Checks the long-range tiling/tracking logic with a fake detector that, like MediaPipe,
can only see hands that fill a decent fraction of the image it is given."""
import os
import sys

D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(D))

import cv2
import numpy as np

import config
from vision.calibration import Calibration
from vision.far_tracker import FarHandTracker
from vision.hand_tracker import Hand

MIN_FRACTION = 0.15      # hand length / image side the fake detector needs


class FakeBase:
    backend = "fake"
    calls = 0

    def detect(self, img, ts):
        FakeBase.calls += 1
        gray = img[:, :, 0]
        ys, xs = np.nonzero(gray > 200)
        if len(xs) < 20:
            return []
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        h, w = img.shape[:2]
        length = max(x1 - x0, y1 - y0)
        if length / min(h, w) < MIN_FRACTION or x0 <= 1 or y0 <= 1 or x1 >= w - 2 or y1 >= h - 2:
            return []
        cx, cy = (x0 + x1) / 2 / w, (y0 + y1) / 2 / h
        lm = np.zeros((21, 3), np.float32)
        lm[:, 0], lm[:, 1] = cx, cy
        lm[0, 1] = cy + 0.25 * length / h
        lm[8, 1] = cy - 0.5 * length / h
        return [Hand(lm)]

    def close(self): pass


def frame_with_hand(cx, cy, length=80, W=1920, H=1080):
    img = np.zeros((H, W, 3), np.uint8)
    cv2.rectangle(img, (int(cx - length / 2), int(cy - length / 2)), (int(cx + length / 2), int(cy + length / 2)), (255, 255, 255), -1)
    return img


def main():
    # 1. a normal full-frame pass cannot see an 80 px hand in 1080p
    img = frame_with_hand(1300, 520)
    assert FakeBase().detect(img, 0) == [], "baseline should miss the tiny hand"
    # 2. far mode finds it, then tracks it as it moves with cheap crop-only passes
    far = FarHandTracker(FakeBase())
    found = None
    for i in range(30):
        hands = far.detect(frame_with_hand(1300, 520), i)
        if hands:
            found = i
            break
    assert found is not None, "tiled search never found the hand"
    print(f"far mode found an 80 px hand in 1080p after {found + 1} frame(s)")
    h = far.detect(frame_with_hand(1300, 520), 0)[0]
    assert abs(h.landmarks[:, 0].mean() * 1920 - 1300) < 3 and h.aspect > 1.7
    FakeBase.calls = 0
    for k in range(40):
        x = 1300 - k * 10
        hands = far.detect(frame_with_hand(x, 520 + k * 2), k)
        assert len(hands) >= 1, f"lost the hand while it moved (step {k})"
        assert abs(hands[0].landmarks[:, 0].mean() * 1920 - x) < 4
    print(f"tracked a moving hand for 40 frames with {FakeBase.calls / 40:.1f} detector calls/frame")
    # 3. two hands
    far2 = FarHandTracker(FakeBase())
    two = frame_with_hand(500, 400)
    cv2.rectangle(two, (1500 - 40, 700 - 40), (1500 + 40, 700 + 40), (255, 255, 255), -1)
    best = 0
    for i in range(40):
        best = max(best, len(far2.detect(two, i)))
    assert best == 2, f"expected two hands, got {best}"
    print("two distant hands found")
    # 4. ROI limits the search to the wall
    c = Calibration()
    c.compute([[0.25, 0.30], [0.75, 0.30], [0.75, 0.80], [0.25, 0.80]])
    roi = c.camera_roi(0.05)
    print("wall ROI (normalised camera coords):", [round(v, 2) for v in roi])
    far3 = FarHandTracker(FakeBase())
    far3.set_roi(roi)
    tiles = far3._tile_list(1080, 1920)
    full = FarHandTracker(FakeBase())._tile_list(1080, 1920)
    print(f"tiles to sweep: {len(tiles)} with ROI vs {len(full)} full-frame")
    assert len(tiles) < len(full)
    print("FAR TRACKER TESTS PASSED")


if __name__ == "__main__":
    main()
