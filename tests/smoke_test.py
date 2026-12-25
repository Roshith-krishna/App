"""Headless end-to-end smoke test.

Uses real pygame (SDL dummy drivers) when installed, otherwise the strict stand-in in
tests/fake_pygame. Drives every game with synthetic MediaPipe hands (camera mode, through
the real calibration + smoothing + input code) and with mouse/keyboard simulation.

    python tests/smoke_test.py
"""
import math
import os
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
try:
    import pygame  # noqa: F401
    FAKE = False
except ImportError:
    sys.path.insert(0, os.path.join(ROOT, "tests", "fake_pygame"))
    import pygame  # noqa: E402
    FAKE = True

import numpy as np  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))      # real pygame needs a (dummy) display for fonts / surfaces

import config  # noqa: E402
from engine.audio import Audio  # noqa: E402
from engine.context import Context  # noqa: E402
from engine.game_manager import GameManager  # noqa: E402
from engine.input_manager import InputManager  # noqa: E402
from engine.renderer import Renderer  # noqa: E402
from ui.debug_view import DebugView  # noqa: E402
from vision.calibration import Calibration  # noqa: E402
from vision.hand_tracker import Hand  # noqa: E402

DT = 1 / 60.0
SC = float(os.environ.get("SMOKE_SCALE", "1"))      # <1 shortens the simulated play time (real pygame renders slowly)


def make_hand(cx, cy, pinch=False, open_hand=False):
    """Synthetic 21-landmark hand (normalised camera coords); index tip lands on (cx, cy)."""
    lm = np.zeros((21, 3), np.float32)
    lm[0, :2] = (cx, cy + 0.30)
    mcp_x = {5: -0.03, 9: 0.0, 13: 0.03, 17: 0.06}
    for base, dx in mcp_x.items():
        ext = open_hand or base == 5
        lm[base, :2] = (cx + dx, cy + 0.17)
        lm[base + 1, :2] = (cx + dx, cy + 0.10)
        lm[base + 2, :2] = (cx + dx, cy + (0.05 if ext else 0.12))
        lm[base + 3, :2] = (cx + dx, cy if ext else cy + 0.18)
    lm[8, :2] = (cx - 0.03, cy)
    for i, k in enumerate((1, 2, 3, 4)):
        lm[k, :2] = (cx - 0.05 - 0.01 * i, cy + 0.25 - 0.04 * i)
    if pinch:
        lm[4, :2] = (cx - 0.03, cy + 0.01)
    return Hand(lm)


class FakePipeline:
    status, message, fps, backend, detect_ms = "running", "fake", 30.0, "fake", 3.0
    ok = True

    def __init__(self):
        self.hands, self.seq = [], 0

    def set(self, hands):
        self.hands = hands
        self.seq += 1

    def latest(self):
        return self.hands, self.seq, self.seq / 30.0

    def set_want_frame(self, f, owner="debug"): pass
    def set_roi(self, roi): pass
    def debug_frame(self): return np.zeros((480, 640, 3), np.uint8)
    def stop(self): pass


def build(mode="camera"):
    config.apply_resolution(1280, 720)
    calib = Calibration()
    pipe = FakePipeline()
    inp = InputManager(pipe, calib, mode)
    ctx = Context(Renderer(), Audio(True), inp, calib, pipe)
    mgr = GameManager(ctx)

    def boom(self, what):
        raise RuntimeError(f"manager caught error in: {what}\n{traceback.format_exc()}")
    GameManager._fail = boom
    return ctx, mgr, pipe, DebugView(ctx)


def frame(ctx, mgr, dbg, events=()):
    ctx.input.update(DT, list(events))
    mgr.update(DT)
    scr = ctx.screen
    mgr.draw(scr, DT)
    dbg.draw(scr, 60.0, mgr.state)
    for ev in events:
        mgr.handle_event(ev)


def hands_path(i, two=False, pinch_every=45):
    """Camera-space hand positions: P1 sweeps the left half, optionally P2 the right half."""
    t = i * DT
    # camera coords are un-mirrored: screen x = 1 - cam x, so left screen == right camera
    cx1 = 0.75 - 0.20 * (0.5 + 0.5 * math.sin(t * 2.3))
    cy1 = 0.35 + 0.25 * math.sin(t * 3.1)
    hs = [make_hand(cx1, cy1, pinch=(i % pinch_every) < 6, open_hand=(i // 200) % 2 == 1)]
    if two:
        cx2 = 0.25 + 0.20 * (0.5 + 0.5 * math.cos(t * 1.9))
        cy2 = 0.4 + 0.25 * math.cos(t * 2.7)
        hs.append(make_hand(cx2, cy2, pinch=(i % (pinch_every + 13)) < 6))
    return hs


def key(k):
    return pygame.event.Event(pygame.KEYDOWN, key=k)


def run_game(ctx, mgr, pipe, dbg, idx, seconds, two, label):
    mgr.go_menu()
    mgr.start_game(idx)
    assert mgr.state == "instructions", mgr.state
    for _ in range(5):
        frame(ctx, mgr, dbg)
    frame(ctx, mgr, dbg, [key(pygame.K_SPACE)])
    assert mgr.state == "countdown", mgr.state
    for _ in range(int(3.2 / DT)):
        frame(ctx, mgr, dbg)
    assert mgr.state == "playing", f"{label}: state {mgr.state}"
    n = int(seconds * SC / DT)
    for i in range(n):
        if i % 2 == 0:
            pipe.set(hands_path(i, two))
        frame(ctx, mgr, dbg)
        if mgr.state != "playing":
            break
    g = mgr.game
    print(f"   {label:<34} ok  state={mgr.state:<8} scores={g.scores if g else None}")
    return g


def main():
    print(f"pygame: {'FAKE stand-in' if FAKE else pygame.version.ver}")
    ctx, mgr, pipe, dbg = build("camera")
    ctx.screen = pygame.Surface((config.W, config.H))

    print("[1] menu + synthetic hands (uncalibrated, mirrored)")
    for i in range(240):
        if i % 2 == 0:
            pipe.set(hands_path(i, True))
        frame(ctx, mgr, dbg)
    assert len(ctx.input.active) == 2, f"expected 2 pointers, got {len(ctx.input.active)}"
    p0, p1 = ctx.input.pointers[0], ctx.input.pointers[1]
    print(f"   pointers: P1 tip={p0.tip.round(0)} P2 tip={p1.tip.round(0)} speed={p0.speed:.0f}")
    assert p0.tip[0] < config.W / 2 < p1.tip[0], "player slots should follow screen zones"

    print("[2] every game, camera mode, two synthetic hands")
    for idx, cls in enumerate(mgr.classes):
        for dbgmode in (0,):
            run_game(ctx, mgr, pipe, dbg, idx, 14, True, f"{idx + 1}. {cls.title} (2 hands)")

    print("[3] every game, one hand only (single-player / CPU fallback)")
    for idx, cls in enumerate(mgr.classes):
        run_game(ctx, mgr, pipe, dbg, idx, 8, False, f"{idx + 1}. {cls.title} (1 hand)")

    print("[4] game completion -> results -> auto return to menu")
    for idx, cls in enumerate(mgr.classes):
        g = run_game(ctx, mgr, pipe, dbg, idx, 1.0, True, f"{idx + 1}. {cls.title} finish")
        if g.duration is None or cls.key in ("tic_tac_toe", "air_pong", "reaction_duel"):
            g.finish("TEST", ["forced"])
        else:
            g.elapsed = g.duration - 0.05
        for _ in range(int(0.5 / DT)):
            frame(ctx, mgr, dbg)
        assert mgr.state == "results", f"{cls.title}: expected results, got {mgr.state}"
        for _ in range(int((config.RESULT_TIME + 0.5) / DT)):
            frame(ctx, mgr, dbg)
        assert mgr.state == "menu", f"{cls.title}: expected menu, got {mgr.state}"
    print("   all games finish and return to the menu")

    print("[5] pause / restart / menu controls (keyboard + HUD)")
    run_game(ctx, mgr, pipe, dbg, 0, 1.0, True, "fruit ninja for controls")
    frame(ctx, mgr, dbg, [key(pygame.K_p)]); assert mgr.state == "paused"
    frame(ctx, mgr, dbg, [key(pygame.K_p)]); assert mgr.state == "playing"
    frame(ctx, mgr, dbg, [key(pygame.K_ESCAPE)]); assert mgr.state == "paused"
    frame(ctx, mgr, dbg, [key(pygame.K_r)]); assert mgr.state == "countdown"
    for _ in range(int(3.3 / DT)):
        frame(ctx, mgr, dbg)
    assert mgr.state == "playing"
    frame(ctx, mgr, dbg, [key(pygame.K_m)]); assert mgr.state == "menu"

    print("[6] dwell-select a tile with a still fingertip")
    mgr.go_menu()
    ctx.input.pointers.clear()
    mgr.menu.update(DT)
    rc = mgr.menu.rects[1]
    cam_x, cam_y = 1 - rc.centerx / config.W, rc.centery / config.H     # inverse of default mirrored mapping
    for i in range(int(2.0 / DT)):
        if i % 2 == 0:
            pipe.set([make_hand(cam_x + 0.03, cam_y)])
        frame(ctx, mgr, dbg)
        if mgr.state == "instructions":
            break
    assert mgr.state == "instructions" and mgr.game.key == "air_piano", f"dwell select failed: {mgr.state}"
    print("   dwell on tile 2 started Air Piano")

    print("[7] tracking loss grace + removal")
    mgr.go_menu()
    pipe.set([make_hand(0.5, 0.5)])
    for _ in range(10):
        frame(ctx, mgr, dbg)
    pipe.set([])
    frame(ctx, mgr, dbg)
    assert any(p.lost for p in ctx.input.pointers.values()), "pointer should be held as lost"
    time.sleep(config.TRACK_LOSS_GRACE + 0.1)
    frame(ctx, mgr, dbg)
    assert not ctx.input.pointers, "lost pointer should be removed after the grace period"
    print("   lost hand held, then dropped")

    print("[8] calibration (4 corners via SPACE, verify, save)")
    ctx.calib.clear()
    mgr.open_calibration()
    # camera sees the wall as a tilted quad; fingertip at each target
    quad = [(0.22, 0.28), (0.80, 0.22), (0.86, 0.82), (0.16, 0.76)]
    for qx, qy in quad:
        pipe.set([make_hand(qx + 0.03, qy)])
        frame(ctx, mgr, dbg)
        frame(ctx, mgr, dbg, [key(pygame.K_SPACE)])
    assert mgr.calib_screen.stage == "verify", mgr.calib_screen.stage
    assert ctx.calib.calibrated
    mapped = ctx.calib.map(np.array([[q[0], q[1]] for q in quad]))
    want = np.array([[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]])
    assert np.allclose(mapped, want, atol=1e-6), mapped
    for _ in range(5):
        frame(ctx, mgr, dbg)
    saved = os.path.join(ROOT, "tests", "_calib_test.json")
    config.CALIB_PATH = saved
    frame(ctx, mgr, dbg, [key(pygame.K_RETURN)])
    frame(ctx, mgr, dbg)
    assert mgr.state == "menu" and os.path.isfile(saved)
    c2 = Calibration()
    assert c2.load(saved) and np.allclose(c2.H, ctx.calib.H)
    os.remove(saved)
    print("   homography maps the camera quad onto the screen corners; save/load round-trips")
    # auto-capture by holding still
    ctx.calib.clear()
    mgr.open_calibration()
    for k, (qx, qy) in enumerate(quad):
        for i in range(int(2.2 / DT)):
            if i % 2 == 0:
                pipe.set([make_hand(qx + 0.03, qy)])
            frame(ctx, mgr, dbg)
            if mgr.calib_screen.step > k or mgr.calib_screen.stage == "verify":
                break
    assert mgr.calib_screen.stage == "verify", f"hold-to-capture failed (step {mgr.calib_screen.step})"
    print("   hold-still auto capture works")
    frame(ctx, mgr, dbg, [key(pygame.K_ESCAPE)])
    mgr.go_menu()

    print("[9] debug view modes")
    for m in (1, 2, 0):
        dbg.set_mode(m)
        pipe.set(hands_path(10, True))
        for _ in range(3):
            frame(ctx, mgr, dbg)
    dbg.set_mode(0)

    print("[10] mouse + keyboard simulation, all games")
    ctx2, mgr2, _, dbg2 = build("mouse")
    ctx2.screen = pygame.Surface((config.W, config.H))
    for idx, cls in enumerate(mgr2.classes):
        mgr2.go_menu()
        mgr2.start_game(idx)
        frame(ctx2, mgr2, dbg2, [key(pygame.K_SPACE)])
        for _ in range(int(3.2 / DT)):
            frame(ctx2, mgr2, dbg2)
        assert mgr2.state == "playing"
        for i in range(int(8 * SC / DT)):
            if FAKE:
                pygame._pos[:] = [int(640 + 500 * math.sin(i * DT * 3)), int(360 + 250 * math.cos(i * DT * 2.1))]
                if i % 40 == 0:
                    pygame._pressed.clear()
                    pygame._pressed.update({pygame.K_RIGHT if (i // 40) % 2 else pygame.K_LEFT, pygame.K_DOWN})
            evs = []
            if i % 50 == 0:
                evs.append(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(0, 0)))
            elif i % 50 == 5:
                evs.append(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=(0, 0)))
            frame(ctx2, mgr2, dbg2, evs)
        print(f"   {idx + 1}. {cls.title:<16} mouse ok  scores={mgr2.game.scores if mgr2.game else None}")
    if FAKE:
        pygame._pressed.clear()

    print("[11] higher resolution (1920x1080) renders")
    config.apply_resolution(1920, 1080)
    ctx3, mgr3, pipe3, dbg3 = build("camera")
    config.apply_resolution(1920, 1080)
    ctx3.screen = pygame.Surface((config.W, config.H))
    for idx in (0, 2, 5):
        run_game(ctx3, mgr3, pipe3, dbg3, idx, 3, True, f"{mgr3.classes[idx].title} @1080p")
    config.apply_resolution(1280, 720)
    print("\nALL SMOKE TESTS PASSED")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
