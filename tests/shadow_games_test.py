"""Shadow-mode behaviour of the games, driven by injected occlusion masks (no camera needed)."""
import os
import sys

D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, D)
sys.path.insert(0, os.path.dirname(D))
from smoke_test import *          # noqa: E402,F401  (helpers + pygame/fake selection)
from vision.shadow import ShadowSensor  # noqa: E402


def build_shadow():
    config.apply_resolution(1280, 720)
    calib = Calibration()
    calib.compute([[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]])
    sensor = ShadowSensor(calib)
    sensor.off = np.zeros((sensor.SH, sensor.SW, 3), np.float32)
    sensor.gain = np.full((sensor.SH, sensor.SW, 3), 200, np.float32)
    assert sensor.ready
    pipe = FakePipeline()
    inp = InputManager(pipe, calib, "shadow", sensor)
    ctx = Context(Renderer(), Audio(True), inp, calib, pipe)
    ctx.sensor = sensor
    mgr = GameManager(ctx)
    ctx.screen = pygame.Surface((config.W, config.H))

    def boom(self, what):
        raise RuntimeError(f"manager caught error in: {what}\n{traceback.format_exc()}")
    GameManager._fail = boom
    return ctx, mgr, sensor, DebugView(ctx)


def grid_rect(rect):
    sx, sy = config.SHADOW_W / config.W, config.SHADOW_H / config.H
    return (int(rect[0] * sx), int(rect[1] * sy), int(np.ceil((rect[0] + rect[2]) * sx)), int(np.ceil((rect[1] + rect[3]) * sy)))


def mask_of(*rects):
    m = np.zeros((config.SHADOW_H, config.SHADOW_W), np.uint8)
    for r in rects:
        x0, y0, x1, y1 = grid_rect(r)
        m[y0:y1, x0:x1] = 255
    return m


def run(ctx, mgr, sensor, dbg, mask, secs):
    for i in range(int(secs / DT)):
        if i % 2 == 0:
            sensor.inject_mask(mask)
        frame(ctx, mgr, dbg)


def start(ctx, mgr, sensor, dbg, key_name):
    names = [c.key for c in mgr.classes]
    mgr.go_menu()
    mgr.start_game(names.index(key_name))
    frame(ctx, mgr, dbg, [key(pygame.K_SPACE)])
    run(ctx, mgr, sensor, dbg, mask_of(), 3.4)
    assert mgr.state == "playing", mgr.state
    return mgr.game


def main():
    ctx, mgr, sensor, dbg = build_shadow()

    print("[1] a thin arm blob becomes a pointer (fingertip = far end from where it joins the screen edge)")
    arm = (600, 380, 60, 340)          # reaches in from the bottom edge
    run(ctx, mgr, sensor, dbg, mask_of(arm), 0.5)
    ptrs = ctx.input.active
    assert len(ptrs) == 1 and ptrs[0].source == "shadow", ptrs
    print(f"   pointer tip at {ptrs[0].tip.round(0)} (arm top is y=380)")
    assert abs(ptrs[0].tip[1] - 380) < 60

    print("[2] menu: holding an arm over a tile selects it (dwell)")
    mgr.go_menu()
    mgr.menu.update(DT)
    rc = mgr.menu.rects[1]
    col = (rc.centerx - 30, rc.centery - 20, 60, config.H - rc.centery + 20)
    run(ctx, mgr, sensor, dbg, mask_of(col), 2.2)
    assert mgr.state == "instructions", mgr.state
    print("   dwell started:", mgr.game.title)

    print("[3] tic-tac-toe: cover cells with a hand, body-sized shadows are ignored")
    g = start(ctx, mgr, sensor, dbg, "tic_tac_toe")
    run(ctx, mgr, sensor, dbg, mask_of(), 1.0)
    for cell, who in ((4, "X"), (0, "O"), (2, "X"), (6, "O"), (7, "X")):
        rc = g.cell_rect(cell)
        run(ctx, mgr, sensor, dbg, mask_of((rc.x + rc.w * 0.2, rc.y + rc.h * 0.2, rc.w * 0.6, rc.h * 0.6)), 1.4)
        run(ctx, mgr, sensor, dbg, mask_of(), 1.0)
        assert g.cells[cell] == who, (cell, g.cells)
    print("   marks placed in turn:", g.cells)
    g = start(ctx, mgr, sensor, dbg, "tic_tac_toe")
    run(ctx, mgr, sensor, dbg, mask_of(), 1.0)
    b = g.board()
    run(ctx, mgr, sensor, dbg, mask_of((b.x, b.y, b.w, b.h * 0.8)), 3.0)         # a whole body over the board
    assert all(c is None for c in g.cells), g.cells
    print("   a body covering the whole board placed nothing")

    print("[4] piano: covering a key plays it; a body covering many keys does not")
    g = start(ctx, mgr, sensor, dbg, "air_piano")
    run(ctx, mgr, sensor, dbg, mask_of(), 0.5)
    k = [k for k in g.keys if not k["black"]][2]
    rc = g._sense_rect(k)
    n0 = g.notes_played
    run(ctx, mgr, sensor, dbg, mask_of((rc.x, rc.y, rc.w, rc.h)), 0.6)
    run(ctx, mgr, sensor, dbg, mask_of(), 0.4)
    assert g.notes_played == n0 + 1, (n0, g.notes_played)
    kb = [k for k in g.keys if k["black"]][1]
    run(ctx, mgr, sensor, dbg, mask_of(tuple(kb["rect"])), 0.6)
    run(ctx, mgr, sensor, dbg, mask_of(), 0.4)
    assert g.notes_played == n0 + 2
    first, last = g.keys[-1]["rect"], g.keys[0]["rect"]
    n1 = g.notes_played
    run(ctx, mgr, sensor, dbg, mask_of((0, g.H * 0.4, g.W, g.H * 0.6)), 1.0)
    assert g.notes_played == n1, "body-sized shadow must not play notes"
    print("   white key + black key played once each; full-width body ignored")

    print("[5] dandelion: a face-sized shadow over a head triggers the wish burst; a hand does not")
    g = start(ctx, mgr, sensor, dbg, "dandelion")
    h, h2 = g.heads[0], g.heads[1]
    run(ctx, mgr, sensor, dbg, mask_of(), 1.0)
    assert g.alive.sum() <= 3
    hand = (h2.x - 20, h2.y - 40, 40, 80)                      # a hand-sized blob over the second head
    run(ctx, mgr, sensor, dbg, mask_of(hand), 2.0)
    assert h2.burst_t is None and g.released < 20, g.released
    face = (h.x - h.R * 0.9, h.y - h.R * 0.9, h.R * 1.8, h.R * 1.8)
    run(ctx, mgr, sensor, dbg, mask_of(face), 2.2)
    run(ctx, mgr, sensor, dbg, mask_of(), 1.0)
    n = int(g.alive.sum())
    print(f"   {g.released} seeds released, {n} airborne, wish text timer {g.wish_t:.1f}")
    assert g.released > 150 and n > 150 and g.wish_t > 0
    run(ctx, mgr, sensor, dbg, mask_of(), 6.0)
    xs, ys = g.sx[g.alive], g.sy[g.alive]
    print(f"   after 6 s the cloud spreads: x std {xs.std():.0f}px, y std {ys.std():.0f}px, "
          f"{int(((xs < g.W * 0.35)).sum())} seeds on the far left, {int((xs > g.W * 0.65).sum())} on the far right")
    assert xs.std() > 220 and ys.std() > 130
    run(ctx, mgr, sensor, dbg, mask_of(), 12.0)
    assert h.att.sum() > h.N * 0.5, "the head should grow back"
    print("   head regrew")

    print("[6] calibration screen runs its stages and recovers from a simulated camera")
    ctx.input.set_mode("shadow")
    mgr.go_menu()
    mgr.open_calibration()
    assert mgr.state == "calibration" and type(mgr.calib_screen).__name__ == "ShadowCalibrationScreen"
    for _ in range(30):
        frame(ctx, mgr, dbg)
    frame(ctx, mgr, dbg, [key(pygame.K_ESCAPE)])
    frame(ctx, mgr, dbg)
    assert mgr.state == "menu", mgr.state
    print("SHADOW GAME TESTS PASSED")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
