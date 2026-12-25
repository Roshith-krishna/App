"""Behaviour checks for the Koi Pond and Dandelion scenes (camera-mode synthetic hands)."""
import os
import sys

D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, D)
sys.path.insert(0, os.path.dirname(D))
from smoke_test import *          # noqa: E402,F401


def main():
    ctx, mgr, pipe, dbg = build("camera")
    ctx.screen = pygame.Surface((config.W, config.H))
    names = [c.key for c in mgr.classes]

    def at(sx, sy, **kw):
        return make_hand(1 - sx / config.W + 0.03, sy / config.H, **kw)

    def start(key_name):
        mgr.go_menu()
        mgr.start_game(names.index(key_name))
        mgr.set_state("playing")
        return mgr.game

    def run(hands, secs):
        for i in range(int(secs / DT)):
            if i % 2 == 0:
                pipe.set(hands)
            frame(ctx, mgr, dbg)

    print("[koi] hold still -> a pearl drops, koi swim over and eat it")
    g = start("neon_pond")
    run([at(640, 360, open_hand=True)], 1.6)
    assert g.food or g.fed, "holding still should drop a pearl"
    run([at(640, 360, open_hand=True)], 8.0)
    print(f"   koi fed: {g.fed}")
    assert g.fed >= 1
    print("[koi] a fast wave scares the fish away from the hand")
    g = start("neon_pond")
    k = g.koi[0]
    k.x, k.y = 640, 360
    for i in range(60):
        cx = 640 + 300 * math.sin(i * 0.6)
        if i % 2 == 0:
            pipe.set([at(cx, 360, open_hand=True)])
        frame(ctx, mgr, dbg)
    assert max(kk.boost for kk in g.koi) > 0 or any(kk.speed > 300 for kk in g.koi), "fish should dart"
    print("[koi] lotus blooms when a hand is near")
    g = start("neon_pond")
    lo = g.lotus[0]
    run([at(lo["x"], lo["y"] - 50, open_hand=True)], 3.0)
    assert lo["open"] > 0.6, lo["open"]
    print(f"   lotus opened to {lo['open']:.2f}")
    print("[dandelion] hands swirl the seeds: vortex around a moving palm")
    g = start("dandelion")
    g._burst(g.heads[0], 1)
    run([], 3.0)
    n0 = int(g.alive.sum())
    assert n0 > 100
    run([at(640 + 200 * math.sin(0.3), 300, open_hand=True)], 2.0)
    assert g.sglow.max() > 0.1, "seeds near a hand should glow"
    print(f"   {n0} seeds airborne, glow near hand {g.sglow.max():.2f}")
    print("SCENE TESTS PASSED")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
