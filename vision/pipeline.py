"""Background thread: camera capture + hand detection, so the game loop never blocks."""
import threading
import time
import traceback

import cv2
import numpy as np

import config
from vision.camera import Camera
from vision.far_tracker import FarHandTracker
from vision.hand_tracker import HandTracker, TrackerUnavailable


class VisionPipeline(threading.Thread):
    def __init__(self, camera_index=None):
        super().__init__(name="VisionPipeline", daemon=True)
        self.camera = Camera(camera_index)
        self._stop_evt = threading.Event()
        self._lock = threading.Lock()
        self._hands = []
        self._seq = 0
        self._stamp = 0.0           # perf_counter of the last processed frame
        self._want_owners = set()
        self._debug_frame = None
        self.status = "starting"    # starting | running | no_camera | no_model | error
        self.message = "Starting camera..."
        self.fps = 0.0
        self.backend = ""
        self.detect_ms = 0.0
        self._roi = None
        self._tracker = None
        self.track = True                   # False = just deliver frames (shadow mode saves the CPU)
        self.has_tracker = False
        self.tracker_error = ""
        self.tracker_checked = threading.Event()

    # ----------------------------------------------------------- public API
    def latest(self):
        """-> (hands, seq, timestamp). `seq` increments for every processed frame."""
        with self._lock:
            return self._hands, self._seq, self._stamp

    def set_want_frame(self, flag, owner="debug"):
        """Ask the vision thread to keep a copy of each camera frame (debug view, note detection)."""
        if flag:
            self._want_owners.add(owner)
        else:
            self._want_owners.discard(owner)

    def frame_snapshot(self):
        """Return a frame and its matching sequence and capture timestamp atomically."""
        with self._lock:
            frame = None if self._debug_frame is None else self._debug_frame.copy()
            return self._seq, self._stamp, frame

    def debug_frame(self):
        with self._lock:
            return None if self._debug_frame is None else self._debug_frame.copy()

    def set_roi(self, roi):
        """Limit the far-mode search to the projected wall (normalised camera coords)."""
        self._roi = roi
        if self._tracker is not None and hasattr(self._tracker, "set_roi"):
            self._tracker.set_roi(roi)

    def stop(self):
        self._stop_evt.set()

    @property
    def ok(self):
        return self.status == "running"

    # --------------------------------------------------------------- thread
    def run(self):
        tracker = None
        try:
            if config.FAR_MODE:
                tracker = FarHandTracker(HandTracker(static=True))
            else:
                tracker = HandTracker()
            if hasattr(tracker, "set_roi"):
                tracker.set_roi(self._roi)
        except TrackerUnavailable as exc:      # camera-only operation is still useful (shadow mode)
            self.tracker_error = str(exc)
        except Exception as exc:
            self.tracker_error = f"tracker init failed: {exc}"
        self.has_tracker = tracker is not None
        self.backend = tracker.backend if tracker else "camera-only"
        self._tracker = tracker
        self.tracker_checked.set()
        rgb = None
        fails = 0
        t_fps, n_fps = time.perf_counter(), 0
        try:
            while not self._stop_evt.is_set():
                if not self.camera.is_open:
                    if not self.camera.open():
                        self.status = "no_camera"
                        self.message = f"Camera {self.camera.index} not available - retrying..."
                        with self._lock:
                            self._hands = []
                            self._seq += 1
                            self._stamp = time.perf_counter()
                        self._stop_evt.wait(1.0)
                        continue
                    fails = 0
                    rgb = np.empty_like(self.camera.frame)
                frame = self.camera.read()
                if frame is None:
                    fails += 1
                    if fails > 20:                  # unplugged / stalled -> reopen
                        self.camera.release()
                        self.status, self.message = "no_camera", "Camera lost - reconnecting..."
                    time.sleep(0.01)
                    continue
                fails = 0
                self.status, self.message = "running", f"{self.backend} @ camera {self.camera.index}"
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB, dst=rgb)
                t0 = time.perf_counter()
                try:
                    hands = tracker.detect(rgb, t0 * 1000.0) if (tracker is not None and self.track) else []
                except Exception:
                    traceback.print_exc()
                    hands = []
                self.detect_ms = (time.perf_counter() - t0) * 1000.0
                with self._lock:
                    self._hands = hands
                    self._seq += 1
                    self._stamp = t0
                    if self._want_owners:
                        if self._debug_frame is None or self._debug_frame.shape != frame.shape:
                            self._debug_frame = frame.copy()
                        else:
                            np.copyto(self._debug_frame, frame)
                n_fps += 1
                now = time.perf_counter()
                if now - t_fps >= 1.0:
                    self.fps = n_fps / (now - t_fps)
                    t_fps, n_fps = now, 0
        except Exception:
            traceback.print_exc()
            self.status, self.message = "error", "vision thread crashed (see log)"
        finally:
            if tracker is not None:
                tracker.close()
            self.camera.release()
