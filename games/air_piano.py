"""Air Piano - play a 13-key keyboard in mid-air, optionally following a guided melody."""
import math

import numpy as np
import pygame

import config
from engine.audio import NOTE_NAMES
from games.base import Game

WHITE_SEMI = [0, 2, 4, 5, 7, 9, 11, 12]          # C D E F G A B C
BLACK_SEMI = [(1, 0), (3, 1), (6, 3), (8, 4), (10, 5)]   # (semitone, after-white-index)
SONGS = [
    [0, 0, 7, 7, 9, 9, 7, 5, 5, 4, 4, 2, 2, 0],            # Twinkle Twinkle
    [4, 4, 5, 7, 7, 5, 4, 2, 0, 0, 2, 4, 4, 2, 2],         # Ode to Joy
    [0, 2, 4, 0, 0, 2, 4, 0, 4, 5, 7, 4, 5, 7],            # Frere Jacques
]


class AirPiano(Game):
    key = "air_piano"
    title = "Air Piano"
    players = 1
    color = config.CYAN
    tagline = "Play music in the air."
    instructions = ["Cover a key with your hand (or tap it with a fingertip)",
                    "Use both hands for chords",
                    "Follow the pulsing key to play a melody for points"]
    score_label = "POINTS"

    def reset(self):
        super().reset()
        self.keys = []                  # dicts with rect, semitone, black
        self._build_keys()
        self.glow = [0.0] * 13          # activation per semitone
        self.held = {}                  # (pointer id, finger idx) -> semitone
        self.held_sh = set()            # semitones currently covered (shadow mode)
        self.song = SONGS[0]
        self.song_i = 0
        self.song_no = 0
        self.notes_played = 0
        self.melodies = 0

    def _build_keys(self):
        W, H = self.W, self.H
        m = int(W * 0.04)
        top = int(H * 0.36)
        bottom = int(H * 0.97)
        ww = (W - 2 * m) / 8.0
        self.keys = []
        for i, semi in enumerate(WHITE_SEMI):
            self.keys.append({"semi": semi, "black": False,
                              "rect": pygame.Rect(int(m + i * ww), top, int(ww) - 4, bottom - top)})
        bh = int((bottom - top) * 0.58)
        self.bk_h = bh
        bw = int(ww * 0.58)
        for semi, after in BLACK_SEMI:
            cx = m + (after + 1) * ww
            self.keys.append({"semi": semi, "black": True,
                              "rect": pygame.Rect(int(cx - bw / 2), top, bw, bh)})
        self.keys.sort(key=lambda k: (not k["black"]))      # black keys first for hit-testing
        self.key_by_semi = {}
        for k in self.keys:
            self.key_by_semi.setdefault(k["semi"], k)
        self.key_by_semi[12] = [k for k in self.keys if k["semi"] == 12][0]

    def _key_at(self, x, y):
        for k in self.keys:                                   # black keys come first
            if k["rect"].collidepoint(int(x), int(y)):
                return k
        return None

    def _sense_rect(self, k):
        rc = k["rect"]
        if k["black"]:
            return rc
        return pygame.Rect(rc.x + 10, rc.y + self.bk_h, rc.w - 20, rc.h - self.bk_h)   # part below the black keys

    def _shadow_update(self):
        """Shadow mode: a key plays when a hand covers it. A body covers many keys at once -> ignored."""
        sn = self.ctx.sensor
        if sn is None or not sn.ready:
            return
        active = set()
        for k in self.keys:
            c = sn.coverage(self._sense_rect(k), "hands")
            if c >= 0.35 or (k["semi"] in self.held_sh and c >= 0.15):      # hysteresis
                active.add(k["semi"])
        if len(active) > 5:
            active = set()
        for k in self.keys:
            if k["semi"] in active and k["semi"] not in self.held_sh:
                rc = k["rect"]
                self._press(k, (rc.centerx, rc.top + rc.h * 0.4))
        self.held_sh = active

    def update(self, dt):
        for i in range(13):
            self.glow[i] = max(0.0, self.glow[i] - dt * 2.2)
        if self.input.mode == "shadow":
            self._shadow_update()
            return
        seen = set()
        for p in self.input.active:
            for fi in range(4):
                if p.source == "hand" and not p.extended[fi]:
                    continue
                if p.source == "mouse" and fi > 0:
                    continue
                pt = p.fingers[fi]
                key = self._key_at(pt[0], pt[1])
                ident = (p.id, fi)
                seen.add(ident)
                semi = key["semi"] if key else None
                if self.held.get(ident) != semi:
                    self.held[ident] = semi
                    if semi is not None:
                        self._press(key, pt)
        for ident in [i for i in self.held if i not in seen]:
            del self.held[ident]

    def _press(self, key, pt):
        semi = key["semi"]
        self.audio.note(semi)
        self.glow[semi] = 1.0
        self.notes_played += 1
        c = (config.MAGENTA if key["black"] else config.CYAN)
        self.fx.emit(pt[0], key["rect"].top + 10, 14, c, 260, angle=-math.pi / 2, spread=1.6, life=0.8, size=4, gravity=-80)
        target = self.song[self.song_i]
        if semi == target:
            self.scores[0] += 10
            self.popups.add("+10", pt[0], key["rect"].top - 20, config.GREEN, 40)
            self.song_i += 1
            if self.song_i >= len(self.song):
                self.song_i = 0
                self.melodies += 1
                self.scores[0] += 50
                self.popups.add("MELODY! +50", self.W / 2, self.H * 0.28, config.YELLOW, 60)
                self.audio.play("win")
                self.song_no = (self.song_no + 1) % len(SONGS)
                self.song = SONGS[self.song_no]

    def hud_lines(self):
        return []

    def draw(self, surf):
        r, t = self.r, self.elapsed
        target = self.song[self.song_i]
        pulse = 0.5 + 0.5 * math.sin(t * 7)
        r.text(surf, "PLAY THE GLOWING KEY", 22, (self.W // 2, int(self.H * 0.31)), config.GREY, glow=False)
        for k in self.keys:
            rc = k["rect"]
            g = self.glow[k["semi"]]
            if k["black"]:
                base = (70, 52, 120) if self.input.mode == "shadow" else (14, 14, 30)   # brighter = easier to sense
                col = (int(base[0] + 240 * g), int(base[1] + 40 * g), int(base[2] + 200 * g))
                edge = config.MAGENTA
            else:
                base = (225, 232, 248)
                col = (int(base[0] * (1 - g) + 0 * g), int(base[1] * (1 - g) + 235 * g), int(base[2] * (1 - g) + 255 * g))
                edge = config.CYAN
            pygame.draw.rect(surf, col, rc, border_radius=10)
            pygame.draw.rect(surf, edge, rc, 3, border_radius=10)
            if g > 0.05:
                r.glow(surf, (rc.centerx, rc.top + rc.h // 3), rc.w * 1.4, edge, g)
            if k["semi"] == target and (k is self.key_by_semi[target]):
                pygame.draw.rect(surf, config.YELLOW, rc, 6, border_radius=10)
                r.glow(surf, rc.center, rc.w * 1.2, config.YELLOW, 0.4 + 0.4 * pulse)
            if not k["black"]:
                r.text(surf, NOTE_NAMES[k["semi"]], 30, (rc.centerx, rc.bottom - int(40 * config.SCALE)), (40, 40, 80), glow=False)
        # fingertip markers
        for p in self.input.all:
            for fi in range(4):
                if p.source == "hand" and not p.extended[fi]:
                    continue
                if p.source == "mouse" and fi > 0:
                    continue
                pygame.draw.circle(surf, p.color, (int(p.fingers[fi][0]), int(p.fingers[fi][1])), int(12 * config.SCALE), 3)
        self.draw_effects(surf)

    def on_time_up(self):
        self.finish("ENCORE!", [f"Points: {self.scores[0]}", f"Notes played: {self.notes_played}   Melodies: {self.melodies}"])
