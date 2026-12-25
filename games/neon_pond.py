"""Koi Pond - luminous ink-and-light koi in dark water, in the same glowing style as the butterflies.

* Each koi is a smooth tapered body built from a swimming spine (follow-the-leader + travelling wave),
  shaded in bands, with irregular kohaku/sanke style patches, flowing veil tail, fluttering pectoral
  fins, eyes and barbels.
* The water has two layers of drifting caustic light; lily pads and lotus flowers sit on the surface and
  the lotus blooms as hands (or fish) come near.
* Hands make ripples. Hold still (or pinch / click) to drop a glowing pearl: the koi school over, eat it and
  flare with light. Fast waves scare them away.
"""
import math
import random

import numpy as np
import pygame

import config
from games.base import Game


def S(v):
    return v * config.SCALE      # design units -> pixels


# base, patch colours, tail tint, bloom (all 0..255)
KINDS = {
    "spirit": dict(base=(205, 245, 250), patch=[(120, 235, 255), (230, 255, 255)], tail=(150, 235, 255), bloom=(70, 200, 255)),
    "kohaku": dict(base=(250, 244, 232), patch=[(255, 82, 48), (255, 126, 70)], tail=(255, 205, 190), bloom=(255, 130, 90)),
    "ogon": dict(base=(255, 206, 96), patch=[(255, 236, 160), (255, 170, 60)], tail=(255, 225, 140), bloom=(255, 190, 80)),
    "sanke": dict(base=(246, 242, 238), patch=[(255, 70, 50), (40, 40, 56)], tail=(255, 220, 215), bloom=(255, 150, 130)),
    "asagi": dict(base=(110, 170, 225), patch=[(255, 140, 70), (170, 215, 255)], tail=(150, 200, 245), bloom=(90, 160, 255)),
}
ORDER = ["spirit", "kohaku", "spirit", "ogon", "sanke", "asagi", "spirit", "kohaku"]
NUM_KOI = 7        # 5-8; each koi costs ~1.5 ms per frame
NSEG = 18          # spine joints
NRES = 36          # resampled body points used for drawing


def shade(c, f):
    return (max(0, min(255, int(c[0] * f))), max(0, min(255, int(c[1] * f))), max(0, min(255, int(c[2] * f))))


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def pts(a):
    return np.asarray(a, dtype=np.float64).astype(np.int32).tolist()


def _profile(u):
    """Half-width profile 0..1 along the body (u = 0 nose, 1 tail root)."""
    cap = np.sqrt(np.clip(1 - ((0.17 - u) / 0.17) ** 2, 0, 1))
    body = np.where(u < 0.38, 1.0, (1 - (u - 0.38) / 0.62) ** 0.95 * 0.96 + 0.04)
    w = np.where(u < 0.17, cap, body)
    k = np.array([0.25, 0.5, 0.25])
    return np.convolve(np.pad(w, 1, mode="edge"), k, mode="valid")


U = np.linspace(0, 1, NRES)
PROFILE = _profile(U)


class Koi:
    def __init__(self, W, H, kind, size, depth):
        self.kind = KINDS[kind]
        self.kname = kind
        self.size = S(size)
        self.depth = depth                     # 0.8 (deep, dim) .. 1.0 (surface)
        self.x, self.y = random.uniform(0.15, 0.85) * W, random.uniform(0.2, 0.85) * H
        self.h = random.uniform(0, math.tau)
        self.speed = S(90)
        self.boost = 0.0
        self.target = (self.x, self.y)
        self.tt = 0.0
        self.seed = random.uniform(0, 50)
        self.glow = 0.0                        # flares after eating
        self.turn = 0.0
        self.seg = self.size * 0.40
        self.spine = [(self.x - math.cos(self.h) * i * self.seg, self.y - math.sin(self.h) * i * self.seg)
                      for i in range(NSEG)]
        rng = random.Random(int(self.seed * 1000))
        self.patches = []
        cols = self.kind["patch"]
        n = rng.randint(3, 5)
        starts = sorted(rng.uniform(0.10, 0.80) for _ in range(n))
        for i, u0 in enumerate(starts):
            ln = rng.uniform(0.12, 0.26)
            self.patches.append(dict(u0=u0, u1=min(0.97, u0 + ln), lf=rng.uniform(0.15, 0.95), rf=rng.uniform(0.15, 0.95),
                                     col=cols[i % len(cols)] if kind != "ogon" else cols[rng.randint(0, 1)],
                                     ph=rng.uniform(0, 6)))


class NeonPond(Game):
    key = "neon_pond"
    title = "Koi Pond"
    players = 1
    scene = True
    badge = "INTERACTIVE ART"
    color = config.CYAN
    tagline = "A living pond of light."
    instructions = ["Move your hand over the water to make ripples",
                    "Hold still to drop a glowing pearl - the koi come to eat it",
                    "Wave fast and they dart away; the lotus blooms as you pass"]

    # ---------------------------------------------------------------- setup
    def reset(self):
        super().reset()
        W, H = self.W, self.H
        depths = [1.0, 0.92, 1.0, 0.85, 0.95, 0.82, 1.0, 0.9]
        sizes = [31, 25, 29, 22, 26, 21, 24, 27]
        self.koi = [Koi(W, H, ORDER[i], sizes[i], depths[i]) for i in range(NUM_KOI)]
        self.ripples = []          # [x, y, r, maxr, colour]
        self.food = []             # [x, y, age]
        self.still = {}
        self.fed = 0
        rng = random.Random(5)
        self.pads = [(rng.uniform(0.04, 0.96), rng.uniform(0.08, 0.95), rng.uniform(28, 52), rng.uniform(0, 6)) for _ in range(9)]
        self.lotus = [dict(x=0.1 * W, y=0.82 * H, r=S(58), open=0.2), dict(x=0.9 * W, y=0.2 * H, r=S(52), open=0.2),
                      dict(x=0.55 * W, y=0.9 * H, r=S(44), open=0.2), dict(x=0.32 * W, y=0.14 * H, r=S(40), open=0.2)]
        self._caustics = None

    def scores_to_show(self):
        return []

    def hud_lines(self):
        return [f"KOI FED: {self.fed}"] if self.fed else []

    def ripple(self, x, y, col, maxr=150, n=1):
        for i in range(n):
            if len(self.ripples) < 80:
                self.ripples.append([x, y, S(6) - i * S(26), S(maxr), col])

    # --------------------------------------------------------------- update
    def update(self, dt):
        W, H, t = self.W, self.H, self.elapsed
        ptrs = self.input.active
        for p in ptrs:
            moved = math.hypot(p.tip[0] - p.prev_tip[0], p.tip[1] - p.prev_tip[1])
            acc = self.still.get(("m", p.id), 0.0) + moved
            if acc > S(55) and p.speed > S(70):
                acc = 0.0
                self.ripple(p.tip[0], p.tip[1], (90, 215, 235), 120)
            self.still[("m", p.id)] = acc
            drop = p.pinch_down
            if p.source != "mouse":                              # hold still = drop a pearl (no pinch needed)
                st = self.still.get(("s", p.id), 0.0)
                st = st + dt if p.speed < S(110) else min(0.0, st)
                if st > 1.0:
                    drop, st = True, -1.2
                self.still[("s", p.id)] = st
            if drop and len(self.food) < 8:
                self.food.append([p.tip[0], p.tip[1], 0.0])
                self.ripple(p.tip[0], p.tip[1], (255, 235, 170), 170, 3)
                self.audio.play("pop", 0.5)
        for f in self.food:
            f[2] += dt
        self.food = [f for f in self.food if f[2] < 16]
        for r in self.ripples:
            r[2] += S(165) * dt
        self.ripples = [r for r in self.ripples if r[2] < r[3]]
        for lo in self.lotus:                                    # lotus blooms near hands and fish
            near = any(math.hypot(p.palm[0] - lo["x"], p.palm[1] - lo["y"]) < S(300) for p in ptrs)
            near = near or any(math.hypot(k.x - lo["x"], k.y - lo["y"]) < S(150) for k in self.koi)
            lo["open"] += ((1.0 if near else 0.22) - lo["open"]) * min(1.0, dt * (1.6 if near else 0.5))
        for k in self.koi:
            self._update_koi(k, dt, t, ptrs, W, H)

    def _update_koi(self, k, dt, t, ptrs, W, H):
        k.tt -= dt
        k.boost = max(0.0, k.boost - dt)
        k.glow = max(0.0, k.glow - dt * 0.5)
        tx, ty = k.target
        food = None
        for f in self.food:
            d = math.hypot(f[0] - k.x, f[1] - k.y)
            if d < S(760) and (food is None or d < food[0]):
                food = (d, f)
        scared = False
        for p in ptrs:
            d = math.hypot(p.tip[0] - k.x, p.tip[1] - k.y)
            if p.speed > S(800) and d < S(280):
                k.boost = 1.0
                scared = True
                away = math.atan2(k.y - p.tip[1], k.x - p.tip[0])
                k.h += ((away - k.h + math.pi) % math.tau - math.pi) * min(1.0, dt * 6)
        if food and not scared:
            tx, ty = food[1][0], food[1][1]
            if food[0] < S(34):
                self.food.remove(food[1])
                self.fed += 1
                k.glow = 1.0
                self.fx.emit(tx, ty, 22, (255, 240, 190), 230, life=0.9, size=3)
                self.ripple(tx, ty, (255, 245, 200), 120, 3)
                self.audio.play("select", 0.35)
        elif not scared:
            curious = None
            for p in ptrs:
                d = math.hypot(p.tip[0] - k.x, p.tip[1] - k.y)
                if p.speed < S(180) and d < S(420):
                    curious = p
            if curious is not None:
                a = t * 0.7 + k.seed
                tx, ty = curious.tip[0] + math.cos(a) * S(120), curious.tip[1] + math.sin(a) * S(120)
            elif k.tt <= 0 or math.hypot(tx - k.x, ty - k.y) < S(70):
                k.target = (random.uniform(0.08, 0.92) * W, random.uniform(0.12, 0.9) * H)
                k.tt = random.uniform(3.5, 7)
                tx, ty = k.target
        vx, vy = tx - k.x, ty - k.y
        d = math.hypot(vx, vy) + 1e-6
        vx, vy = vx / d, vy / d
        for o in self.koi:                                       # keep a polite distance
            if o is k:
                continue
            dx, dy = k.x - o.x, k.y - o.y
            dd = math.hypot(dx, dy)
            lim = S(190)
            if 0 < dd < lim:
                f = (1 - dd / lim) * 1.6
                vx += dx / dd * f
                vy += dy / dd * f
        want = math.atan2(vy, vx)
        diff = (want - k.h + math.pi) % math.tau - math.pi
        rate = 3.6 if k.boost > 0 else 1.7
        step = max(-rate * dt, min(rate * dt, diff))
        k.h += step
        k.turn += (step / max(dt, 1e-4) - k.turn) * min(1.0, dt * 6)
        goal = S(430) if k.boost > 0 else (S(150) if food else S(98))
        k.speed += (goal * (0.85 + 0.15 * k.depth) - k.speed) * min(1.0, 2.5 * dt)
        k.x = min(max(k.x + math.cos(k.h) * k.speed * dt, 10), W - 10)
        k.y = min(max(k.y + math.sin(k.h) * k.speed * dt, 10), H - 10)
        if k.x <= 10 or k.x >= W - 10 or k.y <= 10 or k.y >= H - 10:
            k.target = (W / 2 + random.uniform(-200, 200), H / 2 + random.uniform(-120, 120))
            k.tt = 4
        k.spine[0] = (k.x, k.y)
        for i in range(1, NSEG):
            ax, ay = k.spine[i - 1]
            bx, by = k.spine[i]
            dx, dy = ax - bx, ay - by
            dd = math.hypot(dx, dy) + 1e-6
            if dd > k.seg:
                f = 1 - k.seg / dd
                k.spine[i] = (bx + dx * f, by + dy * f)
        k.wake = getattr(k, "wake", 0.0) - dt
        if k.boost > 0.5 and k.wake <= 0:
            k.wake = 0.22
            self.ripple(k.x, k.y, k.kind["bloom"], 105, 1)

    # ------------------------------------------------------------- geometry
    def _pose(self, k, t):
        """Resampled, undulating body: centre line, tangents, normals, half widths (all NRES long)."""
        P = np.array(k.spine, np.float64)
        seglen = np.hypot(*(P[1:] - P[:-1]).T)
        arc = np.concatenate([[0], np.cumsum(seglen)])
        s = U * arc[-1]
        C = np.stack([np.interp(s, arc, P[:, 0]), np.interp(s, arc, P[:, 1])], 1)
        T = np.zeros_like(C)
        T[1:-1] = C[2:] - C[:-2]
        T[0], T[-1] = C[1] - C[0], C[-1] - C[-2]
        T /= (np.hypot(T[:, 0], T[:, 1])[:, None] + 1e-9)                    # head -> tail
        N = np.stack([-T[:, 1], T[:, 0]], 1)
        sp = min(1.0, k.speed / S(260))
        amp = k.size * (0.09 + 0.34 * sp)
        off = amp * np.sin(t * (4.2 + 3.0 * sp) - U * 5.2 + k.seed) * (0.12 + 0.88 * U ** 1.45)
        C = C + N * off[:, None]
        T2 = np.zeros_like(C)                                                  # re-frame after the wave
        T2[1:-1] = C[2:] - C[:-2]
        T2[0], T2[-1] = C[1] - C[0], C[-1] - C[-2]
        T2 /= (np.hypot(T2[:, 0], T2[:, 1])[:, None] + 1e-9)
        N2 = np.stack([-T2[:, 1], T2[:, 0]], 1)
        w = PROFILE * k.size * 0.92
        return C, T2, N2, w

    # ----------------------------------------------------------------- draw
    def _make_caustics(self):
        W, H = self.W, self.H
        layers = []
        for seed, tint in ((3, (0.05, 0.17, 0.17)), (11, (0.07, 0.11, 0.20))):
            rng = np.random.default_rng(seed)
            w, h = W // 2, H // 2
            yy, xx = np.mgrid[0:h, 0:w]
            acc = np.zeros((h, w))
            for _ in range(7):
                kx, ky = int(rng.integers(1, 6)), int(rng.integers(1, 5))
                acc += np.sin(2 * math.pi * (kx * xx / w + ky * yy / h) + rng.uniform(0, 6.28)) * rng.uniform(0.6, 1.0)
            c = (1 - np.abs(acc) / np.abs(acc).max()) ** 26
            arr = (c[..., None] * 255 * np.array(tint)).astype(np.uint8)
            surf = pygame.surfarray.make_surface(np.ascontiguousarray(arr.swapaxes(0, 1)))
            layers.append(pygame.transform.smoothscale(surf, (W, H)))
        self._caustics = layers

    def _wrap_blit(self, surf, tex, ox, oy):
        W, H = self.W, self.H
        ox, oy = int(ox % W), int(oy % H)
        for dx in (ox - W, ox):
            for dy in (oy - H, oy):
                surf.blit(tex, (dx, dy), special_flags=pygame.BLEND_ADD)

    def _draw_koi(self, surf, k, t):
        C, T, N, w = self._pose(k, t)
        kind = k.kind
        dim = 0.55 + 0.45 * ((k.depth - 0.8) / 0.2)
        flare = 1.0 + 0.6 * k.glow
        base = kind["base"]
        sp = min(1.0, k.speed / S(260))
        size = k.size
        # ---- tail veil (behind the body)
        root, td = C[-1], T[-1]
        ntail = 13
        L = size * (3.9 + 0.9 * math.sin(k.seed))
        ja = np.arange(ntail)
        ang = (ja / (ntail - 1) - 0.5) * 1.25 * (1 + 0.16 * math.sin(t * 1.7 + k.seed))
        ca, sa = np.cos(ang), np.sin(ang)
        dirs = np.stack([td[0] * ca - td[1] * sa, td[0] * sa + td[1] * ca], 1)               # (n,2)
        nrms = np.stack([-dirs[:, 1], dirs[:, 0]], 1)
        Lj = L * (0.62 + 0.38 * np.cos(ang * 1.5))
        um = np.linspace(0, 1, 11)
        lat = (np.sin(t * 3.6 - um[None, :] * 5.0 + k.seed + ja[:, None] * 0.18) * size * (0.35 + 0.9 * sp) * um[None, :] ** 1.2
               - k.turn * size * 0.22 * um[None, :] ** 2)
        allp = root[None, None, :] + dirs[:, None, :] * (Lj[:, None] * um[None, :])[..., None] + nrms[:, None, :] * lat[..., None]
        strands = allp
        tc = kind["tail"]
        for j in range(ntail - 1):
            poly = np.concatenate([strands[j], strands[j + 1][::-1]])
            pygame.draw.polygon(surf, shade(mix(tc, kind["bloom"], 0.45), (0.16 + 0.06 * (j % 2)) * dim * flare), pts(poly))
        for j in range(ntail):
            st = strands[j]
            pygame.draw.lines(surf, shade(tc, 1.1 * dim * flare), False, pts(st[:5]), 1)
            pygame.draw.lines(surf, shade(tc, 0.75 * dim * flare), False, pts(st[4:8]), 1)
            pygame.draw.lines(surf, shade(tc, 0.40 * dim * flare), False, pts(st[7:]), 1)
        # ---- pectoral + pelvic fins
        fl = math.sin(t * 2.6 + k.seed)
        for side in (-1, 1):
            for (iu, scale) in ((int(NRES * 0.22), 1.0), (int(NRES * 0.58), 0.55)):
                nrm, tan = N[iu] * side, T[iu]
                r0 = C[iu] + nrm * w[iu] * 0.92
                r1 = C[iu + 3] + nrm * w[iu + 3] * 0.9
                spread = size * (1.0 + 0.45 * fl * side + 0.3 * sp) * scale
                tip = (r0 + r1) / 2 + tan * size * 2.0 * scale + nrm * spread
                m1 = r0 + nrm * spread * 0.6 + tan * size * 0.5 * scale
                m2 = tip + (r0 - r1) * 0.6 + nrm * spread * 0.1
                poly = [r0, m1, tip, m2, r1]
                pygame.draw.polygon(surf, shade(mix(kind["tail"], kind["bloom"], 0.4), 0.17 * dim * flare), pts(poly))
                pygame.draw.lines(surf, shade(kind["tail"], 0.85 * dim * flare), False, pts(poly), 1)
                for q in (0.35, 0.7):
                    pygame.draw.line(surf, shade(kind["tail"], 0.5 * dim), (int(r0[0]), int(r0[1])),
                                     (int(tip[0] * q + m1[0] * (1 - q)), int(tip[1] * q + m1[1] * (1 - q))), 1)
        # ---- body in shaded bands (edge dark -> centre bright = rounded, luminous volume)
        for bf, mf in zip((1.0, 0.80, 0.56, 0.30), (0.66, 0.86, 1.02, 1.16)):
            lp = C + N * (w * bf)[:, None]
            rp = C - N * (w * bf)[:, None]
            col = shade(base, mf * dim * flare)
            if bf == 1.0:
                col = mix(col, kind["bloom"], 0.22)
            if bf == 0.30:
                col = mix(col, (255, 255, 255), 0.25)
            pygame.draw.polygon(surf, col, pts(np.vstack([lp, rp[::-1]])))
        pygame.draw.lines(surf, shade(kind["bloom"], 0.9 * dim * flare), False, pts(C + N * w[:, None] * 0.98), 1)
        pygame.draw.lines(surf, shade(kind["bloom"], 0.9 * dim * flare), False, pts(C - N * w[:, None] * 0.98), 1)
        # ---- patches
        for pt in k.patches:
            i0, i1 = int(pt["u0"] * (NRES - 1)), int(pt["u1"] * (NRES - 1))
            if i1 - i0 < 3:
                continue
            uu = np.linspace(0, 1, i1 - i0 + 1)
            env = np.sin(np.pi * uu) ** 0.6 * (0.9 + 0.1 * np.sin(pt["ph"] + uu * 11))
            lw = w[i0:i1 + 1] * pt["lf"] * 0.85 * env
            rw = w[i0:i1 + 1] * pt["rf"] * 0.85 * env
            lp = C[i0:i1 + 1] + N[i0:i1 + 1] * lw[:, None]
            rp = C[i0:i1 + 1] - N[i0:i1 + 1] * rw[:, None]
            pygame.draw.polygon(surf, shade(pt["col"], 0.92 * dim * flare), pts(np.vstack([lp, rp[::-1]])))
        # ---- spine sheen, gill line, eyes, barbels
        pygame.draw.lines(surf, shade((255, 255, 255), 0.42 * dim), False, pts(C[int(NRES * 0.12):int(NRES * 0.9)]), 1)
        ig = int(NRES * 0.2)
        gill = [C[ig] + N[ig] * w[ig] * 0.85 + T[ig] * size * 0.1, C[ig] + T[ig] * size * 0.28,
                C[ig] - N[ig] * w[ig] * 0.85 + T[ig] * size * 0.1]
        pygame.draw.lines(surf, shade(base, 0.45 * dim), False, pts(gill), 1)
        ie = int(NRES * 0.075)
        for side in (-1, 1):
            e = C[ie] + N[ie] * side * w[ie] * 0.78
            pygame.draw.circle(surf, (8, 10, 20), (int(e[0]), int(e[1])), max(2, int(size * 0.13)))
            pygame.draw.circle(surf, (255, 255, 255), (int(e[0] - T[ie][0] * 1.5), int(e[1] - T[ie][1] * 1.5)),
                               max(1, int(size * 0.045)))
            m = C[1] + N[1] * side * w[2] * 0.4
            tipb = m - T[1] * size * 0.9 + N[1] * side * size * 0.5 + N[1] * math.sin(t * 4 + side) * size * 0.1
            pygame.draw.line(surf, shade(base, 0.8 * dim), (int(m[0]), int(m[1])), (int(tipb[0]), int(tipb[1])), 1)
        # ---- bioluminescent bloom
        gc = kind["bloom"]
        for iu, f in ((int(NRES * 0.15), 1.0), (int(NRES * 0.5), 0.8), (int(NRES * 0.85), 0.55)):
            self.r.glow(surf, (C[iu][0], C[iu][1]), size * 3.3 * f, gc, min(1.0, (0.34 + 0.55 * k.glow) * dim))

    def _draw_pad(self, surf, x, y, r, rot):
        n = 22
        a0 = rot + 0.22
        arr = [(x, y)]
        for i in range(n + 1):
            a = a0 + (math.tau - 0.44) * i / n
            arr.append((x + math.cos(a) * r, y + math.sin(a) * r * 0.78))
        pygame.draw.polygon(surf, (14, 70, 54), pts(arr))
        pygame.draw.lines(surf, (40, 170, 130), True, pts(arr[1:]), 1)
        for i in (3, 7, 11, 15, 19):
            a = a0 + (math.tau - 0.44) * i / n
            pygame.draw.line(surf, (22, 110, 84), (int(x), int(y)),
                             (int(x + math.cos(a) * r * 0.9), int(y + math.sin(a) * r * 0.7)), 1)
        self.r.glow(surf, (x, y), r * 1.6, (30, 140, 110), 0.12)

    def _draw_lotus(self, surf, lo, t):
        x, y, r, op = lo["x"], lo["y"], lo["r"], lo["open"]
        self.r.glow(surf, (x, y), r * (2.0 + 1.6 * op), (255, 130, 190), 0.12 + 0.35 * op)
        for ring, (cnt, rad, col) in enumerate(((10, 1.0, (255, 120, 180)), (8, 0.78, (255, 165, 205)), (6, 0.52, (255, 225, 238)))):
            for i in range(cnt):
                a = math.tau * i / cnt + ring * 0.3 + math.sin(t * 0.3 + ring) * 0.03
                length = r * rad * (0.35 + 0.65 * op)
                half = r * 0.17 * rad * (0.6 + 0.4 * op)
                cx, cy = x + math.cos(a) * length * 0.55, y + math.sin(a) * length * 0.55 * 0.8
                tipx, tipy = x + math.cos(a) * length, y + math.sin(a) * length * 0.8
                nx, ny = -math.sin(a), math.cos(a) * 0.8
                poly = [(x, y), (cx + nx * half, cy + ny * half), (tipx, tipy), (cx - nx * half, cy - ny * half)]
                pygame.draw.polygon(surf, shade(col, 0.55 + 0.45 * op), pts(poly))
                pygame.draw.lines(surf, shade((255, 255, 255), 0.35 + 0.4 * op), False, pts(poly[1:4]), 1)
        if op > 0.5:
            for i in range(9):
                a = i * 2.4
                pygame.draw.circle(surf, (255, 215, 90), (int(x + math.cos(a) * r * 0.16), int(y + math.sin(a) * r * 0.13)),
                                   max(1, int(r * 0.035)))

    def draw(self, surf):
        W, H, t = self.W, self.H, self.elapsed
        surf.fill((1, 7, 12))
        self.r.glow(surf, (W * 0.3, H * 0.35), W * 0.55, (0, 40, 56), 0.7)
        self.r.glow(surf, (W * 0.78, H * 0.72), W * 0.5, (20, 10, 50), 0.7)
        if self._caustics is None or self._caustics[0].get_width() != W:
            self._make_caustics()
        self._wrap_blit(surf, self._caustics[0], t * S(14), t * S(9))
        self._wrap_blit(surf, self._caustics[1], -t * S(10), t * S(12))
        for fx, fy, sz, ph in self.pads:
            self._draw_pad(surf, fx * W, fy * H + math.sin(t * 0.5 + ph) * S(4), S(sz), math.sin(t * 0.19 + ph) * 0.15 + ph)
        for lo in self.lotus:
            self._draw_lotus(surf, lo, t)
        for k in sorted(self.koi, key=lambda q: q.depth):
            self._draw_koi(surf, k, t)
        for x, y, r, mr, col in self.ripples:
            if r <= 2:
                continue
            f = (1 - r / mr) ** 1.1
            if f < 0.12:
                continue
            pygame.draw.circle(surf, shade(col, 1.0 * f), (int(x), int(y)), int(r), max(1, int(S(2))))
            if r > S(14):
                pygame.draw.circle(surf, shade(col, 0.4 * f), (int(x), int(y)), int(r * 0.82), 1)
        for f in self.food:
            pulse = 0.65 + 0.35 * math.sin(t * 6 + f[0])
            by = f[1] + math.sin(t * 2 + f[0]) * S(2)
            self.r.glow(surf, (f[0], by), S(46), (255, 225, 150), pulse)
            pygame.draw.circle(surf, (255, 248, 225), (int(f[0]), int(by)), max(3, int(S(6))))
        for p in self.input.all:
            self.r.glow(surf, p.tip, S(95), (110, 220, 235), 0.2)
        self.draw_effects(surf)
