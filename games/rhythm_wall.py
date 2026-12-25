"""Rhythm Wall - notes fall down six lanes; tap each lane on the glowing bar in time with the beat.
Every hit plays a melody note, so playing well sounds like music. 1 or 2 players."""
import math
import random

import pygame

import config
from games.base import Game

LANES = 6
BPM = 104
BEAT = 60.0 / BPM
TRAVEL = 1.6
LEAD = 2.6
PITCH = [0, 2, 4, 7, 9, 12]
LANE_COLS = [config.CYAN, (70, 170, 255), config.PURPLE, config.MAGENTA, (255, 90, 160), config.ORANGE]
PERFECT, GOOD = 0.13, 0.30


def build_chart(beats=92, seed=11):
    rng = random.Random(seed)
    notes, lane = [], 2
    for b in range(beats):
        density = 0.55 if b < 8 else 0.8
        slots = [0.0] + ([0.5] if b >= 8 and rng.random() < 0.35 else [])
        for off in slots:
            if rng.random() > density + (0.1 if off == 0 else 0):
                continue
            step = rng.choice([-2, -1, -1, 1, 1, 2]) if off else rng.choice([-3, -2, -1, 1, 2, 3])
            lane = min(LANES - 1, max(0, lane + step))
            notes.append({"t": LEAD + (b + off) * BEAT, "lane": lane, "state": 0, "pitch": PITCH[lane]})
    return notes


class RhythmWall(Game):
    key = "rhythm_wall"
    title = "Rhythm Wall"
    players = 2
    badge = "1-2 PLAYERS"
    color = config.MAGENTA
    tagline = "Tap the lanes to the beat - every hit plays the melody."
    instructions = ["Notes fall toward the glowing bar",
                    "TAP a lane with your finger as a note reaches the bar",
                    "Two players? Player 1 takes the left lanes, Player 2 the right"]

    def reset(self):
        super().reset()
        self.notes = build_chart()
        self.clock = 0.0
        self.last_beat = -1
        self.two_player = False
        self.combo = [0, 0]
        self.best_combo = [0, 0]
        self.hits = [0, 0]
        self.total = [0, 0]
        self.occ = [False] * LANES
        self.pulse = 0.0
        self.end_t = self.notes[-1]["t"] + 1.8

    # ---------------------------------------------------------------- geometry
    def lane_x(self, i):
        W = self.W
        w = W * 0.84 / LANES
        return W * 0.08 + w * (i + 0.5), w

    @property
    def bar_y(self):
        return self.H * 0.80

    def owner(self, lane):
        return (0 if lane < LANES // 2 else 1) if self.two_player else 0

    def scores_to_show(self):
        return self.scores[:2] if self.two_player else [self.scores[0]]

    def hud_lines(self):
        c = self.combo[0] if not self.two_player else max(self.combo)
        return [f"COMBO x{c}"] if c >= 3 else []

    # ------------------------------------------------------------------ logic
    def _fingers(self):
        for p in self.input.active:
            if p.source == "mouse":
                yield p, p.tip
            else:
                if p.extended[0] or not any(p.extended):
                    yield p, p.tip
                for fi in (1, 2, 3):
                    if p.extended[fi]:
                        yield p, p.fingers[fi]

    def update(self, dt):
        self.clock = self.elapsed
        if any(p.id == 1 for p in self.input.active):
            self.two_player = True
        # backing track (drums + bass pulse), scheduled from the game clock
        beat_i = int(math.floor((self.clock - LEAD + BEAT) / BEAT * 2)) if self.clock >= LEAD - BEAT else -1
        while self.last_beat < beat_i:
            self.last_beat += 1
            half = self.last_beat
            if half % 2 == 0:
                self.audio.play("kick", 0.8)
                self.pulse = 1.0
                if (half // 2) % 4 == 0:
                    self.audio.note(0, 0.18)
                if (half // 2) % 2 == 1:
                    self.audio.play("snare", 0.6)
            else:
                self.audio.play("hat", 0.6)
        self.pulse = max(0.0, self.pulse - dt * 3)
        # lane occupancy + tap edges
        occ = [False] * LANES
        bar_y, band = self.bar_y, self.H * 0.12
        for p, pt in self._fingers():
            for i in range(LANES):
                cx, w = self.lane_x(i)
                if abs(pt[0] - cx) < w * 0.5 and abs(pt[1] - bar_y) < band:
                    occ[i] = True
        taps = [occ[i] and not self.occ[i] for i in range(LANES)]
        for p in self.input.active:
            if p.pinch_down:
                for i in range(LANES):
                    cx, w = self.lane_x(i)
                    if abs(p.tip[0] - cx) < w * 0.5 and abs(p.tip[1] - bar_y) < band * 1.5:
                        taps[i] = True
        self.occ = occ
        for i in range(LANES):
            if not taps[i]:
                continue
            best = None
            for n in self.notes:
                if n["state"] == 0 and n["lane"] == i:
                    d = abs(n["t"] - self.clock)
                    if d <= GOOD and (best is None or d < best[0]):
                        best = (d, n)
            if best:
                self._judge(best[1], best[0])
        for n in self.notes:
            if n["state"] == 0 and self.clock - n["t"] > GOOD:
                n["state"] = 3
                o = self.owner(n["lane"])
                self.combo[o] = 0
                self.total[o] += 1
                cx, _ = self.lane_x(n["lane"])
                self.popups.add("MISS", cx, self.bar_y - 70 * config.SCALE, config.GREY, 34, 0.6)
        if self.clock > self.end_t:
            self._end()

    def _judge(self, n, d):
        o = self.owner(n["lane"])
        perfect = d <= PERFECT
        n["state"] = 1
        self.hits[o] += 1
        self.total[o] += 1
        self.combo[o] += 1
        self.best_combo[o] = max(self.best_combo[o], self.combo[o])
        mult = min(4, 1 + self.combo[o] // 10)
        pts = (100 if perfect else 50) * mult
        self.scores[o] += pts
        cx, _ = self.lane_x(n["lane"])
        col = LANE_COLS[n["lane"]]
        self.popups.add("PERFECT" if perfect else "GOOD", cx, self.bar_y - 70 * config.SCALE,
                        config.YELLOW if perfect else col, 38, 0.7)
        self.fx.emit(cx, self.bar_y, 24 if perfect else 12, col, 360, angle=-math.pi / 2, spread=2.4, life=0.7, size=4)
        self.audio.note(n["pitch"], 0.9)

    def _end(self):
        acc = [int(100 * self.hits[i] / self.total[i]) if self.total[i] else 0 for i in (0, 1)]
        if self.two_player:
            a, b = self.scores[0], self.scores[1]
            title = "DRAW!" if a == b else f"PLAYER {1 if a > b else 2} WINS!"
            lines = [f"{a}  -  {b}", f"accuracy P1 {acc[0]}%   P2 {acc[1]}%"]
        else:
            title = "SONG COMPLETE"
            lines = [f"Score: {self.scores[0]}", f"Accuracy {acc[0]}%   Best combo x{self.best_combo[0]}"]
        self.finish(title, lines)

    def on_time_up(self):
        self._end()

    # ------------------------------------------------------------------- draw
    def draw(self, surf):
        W, H, s = self.W, self.H, config.SCALE
        bar = self.bar_y
        for i in range(LANES):
            cx, w = self.lane_x(i)
            col = LANE_COLS[i]
            rc = pygame.Rect(int(cx - w / 2 + 3), int(H * 0.16), int(w - 6), int(H * 0.84))
            self.r.panel(surf, rc, col, 26 if not self.occ[i] else 70, 2, 10)
            if self.two_player:
                pc = config.PLAYER_COLORS[self.owner(i)]
                pygame.draw.line(surf, pc, (rc.x + 4, int(H * 0.16)), (rc.right - 4, int(H * 0.16)), 5)
        glow = 0.35 + 0.5 * self.pulse
        pygame.draw.line(surf, config.WHITE, (int(W * 0.08), int(bar)), (int(W * 0.92), int(bar)), max(3, int(6 * s)))
        self.r.glow(surf, (W / 2, bar), W * 0.5, (120, 60, 255), glow)
        if self.two_player:
            pygame.draw.line(surf, config.WHITE, (W // 2, int(H * 0.16)), (W // 2, H), 2)
        for n in self.notes:
            if n["state"] in (1, 3):
                continue
            dtn = n["t"] - self.clock
            if dtn > TRAVEL:
                continue
            cx, w = self.lane_x(n["lane"])
            y = bar - dtn / TRAVEL * (bar - H * 0.12)
            col = LANE_COLS[n["lane"]]
            r = int(w * 0.34)
            self.r.glow(surf, (cx, y), r * 2.6, col, 0.6)
            pygame.draw.circle(surf, col, (int(cx), int(y)), r)
            pygame.draw.circle(surf, config.WHITE, (int(cx), int(y)), max(3, r // 2), max(2, int(4 * s)))
        for i in range(LANES):
            if self.occ[i]:
                cx, w = self.lane_x(i)
                self.r.glow(surf, (cx, bar), w * 1.2, LANE_COLS[i], 0.8)
        if self.clock < LEAD - 0.5:
            self.r.text(surf, "GET READY - TAP THE LANES", 40, (W // 2, int(H * 0.45)), config.YELLOW)
        self.draw_effects(surf)
