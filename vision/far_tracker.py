"""Long-range hand detection for small hands (2-3 m from the camera).

MediaPipe's palm detector looks at the whole image shrunk to ~192x192, so a hand that is only
60-90 px tall in a 1080p frame all but vanishes. This wrapper
  1. SEARCHES the wall area with overlapping square tiles (a few per frame, round-robin), and
  2. TRACKS each found hand with a tight crop around its last position (fast + high detail),
so the detector always sees the hand at a useful size. Output: hands with landmarks normalised
to the FULL frame, exactly like the normal tracker, so nothing downstream changes.
"""
import cv2
import numpy as np

import config
from vision.hand_tracker import Hand, WRIST, MIDDLE_MCP

INPUT_PX = 320          # crops are resized to this before detection


class _Track:
    def __init__(self, center, size):
        self.center = np.array(center, np.float64)     # px
        self.size = float(size)                        # wrist->middle-MCP length, px
        self.misses = 0


class FarHandTracker:
    def __init__(self, base, max_hands=None):
        self.base = base                    # HandTracker(static=True)
        self.backend = base.backend + "+far"
        self.max_hands = max_hands or config.MAX_HANDS
        self.roi = None                     # (x0,y0,x1,y1) normalised
        self.tracks = []
        self._tile_i = 0
        self._tiles = None
        self._tiles_key = None
        self.debug_tiles = []               # last searched tiles (px boxes), for the debug view

    # ------------------------------------------------------------------ API
    def set_roi(self, roi):
        self.roi = roi
        self._tiles = None

    def close(self):
        self.base.close()

    def detect(self, rgb, ts_ms):
        H, W = rgb.shape[:2]
        out = []
        kept = []
        for t in self.tracks:
            hand = self._detect_crop(rgb, t.center, self._track_side(t, H, W), t)
            if hand is not None:
                out.append(hand)
                kept.append(t)
            else:
                t.misses += 1
                if t.misses <= 2:
                    kept.append(t)
        self.tracks = kept
        # search for new hands while there is room, plus a slow background sweep
        if len(self.tracks) < self.max_hands or self._tile_i % 6 == 0:
            n_tiles = config.FAR_TILES_PER_FRAME if not self.tracks else 1     # cheap once a hand is held
            for _ in range(n_tiles):
                tile = self._next_tile(H, W)
                self.debug_tiles = [tile]
                x0, y0, side = tile
                for hand in self._detect_tile(rgb, x0, y0, side, H, W):
                    c, size = self._center_size(hand, H, W)
                    if all(np.linalg.norm(c - t.center) > max(t.size, size) * 1.2 for t in self.tracks):
                        if len(self.tracks) < self.max_hands:
                            self.tracks.append(_Track(c, size))
                            out.append(hand)
        for h in out:
            h.aspect = W / float(H)
        return out

    # -------------------------------------------------------------- internals
    def _track_side(self, t, H, W):
        side = int(max(256, t.size * config.FAR_TRACK_SCALE))
        return min(side, H, W)

    def _center_size(self, hand, H, W):
        xy = hand.landmarks[:, :2] * np.array([W, H])
        palm = xy[[0, 5, 9, 13, 17]].mean(axis=0)
        return palm, float(np.linalg.norm(xy[WRIST] - xy[MIDDLE_MCP]))

    def _tile_list(self, H, W):
        key = (H, W, self.roi)
        if self._tiles is not None and self._tiles_key == key:
            return self._tiles
        x0, y0, x1, y1 = (0.0, 0.0, 1.0, 1.0) if self.roi is None else self.roi
        rx0, ry0, rx1, ry1 = int(x0 * W), int(y0 * H), int(x1 * W), int(y1 * H)
        side = int(min(config.FAR_TILE_PX, H, W))
        step = max(1, side // 2)
        xs = list(range(rx0, max(rx0, rx1 - side) + 1, step)) or [rx0]
        ys = list(range(ry0, max(ry0, ry1 - side) + 1, step)) or [ry0]
        if xs[-1] + side < rx1:
            xs.append(min(W - side, rx1 - side))
        if ys[-1] + side < ry1:
            ys.append(min(H - side, ry1 - side))
        self._tiles = [(min(max(x, 0), W - side), min(max(y, 0), H - side), side) for y in ys for x in xs]
        self._tiles_key = key
        return self._tiles

    def _next_tile(self, H, W):
        tiles = self._tile_list(H, W)
        tile = tiles[self._tile_i % len(tiles)]
        self._tile_i += 1
        return tile

    def _run(self, rgb, x0, y0, side, H, W):
        crop = rgb[y0:y0 + side, x0:x0 + side]
        if side != INPUT_PX:
            crop = cv2.resize(crop, (INPUT_PX, INPUT_PX), interpolation=cv2.INTER_LINEAR)
        hands = self.base.detect(np.ascontiguousarray(crop), 0)
        for h in hands:        # crop-normalised -> full-frame-normalised
            h.landmarks[:, 0] = (h.landmarks[:, 0] * side + x0) / W
            h.landmarks[:, 1] = (h.landmarks[:, 1] * side + y0) / H
        return hands

    def _detect_tile(self, rgb, x0, y0, side, H, W):
        return self._run(rgb, x0, y0, side, H, W)

    def _detect_crop(self, rgb, center, side, track):
        H, W = rgb.shape[:2]
        x0 = int(min(max(center[0] - side / 2, 0), W - side))
        y0 = int(min(max(center[1] - side / 2, 0), H - side))
        hands = self._run(rgb, x0, y0, side, H, W)
        best, bd = None, 1e18
        for h in hands:
            c, size = self._center_size(h, H, W)
            d = float(np.linalg.norm(c - center))
            if d < bd:
                best, bd = (h, c, size), d
        if best is None or bd > side * 0.6:
            return None
        track.center, track.size, track.misses = best[1], best[2], 0
        return best[0]
