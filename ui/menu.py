"""Futuristic arcade home screen with eight gesture-selectable game tiles."""
import math

import pygame

import config
from engine.renderer import S
from ui.widgets import Button
from vision.gestures import Dwell


def draw_icon(r, surf, key, cx, cy, s, col, t):
    """Tiny procedural icons so no image assets are needed."""
    cx, cy = int(cx), int(cy)
    dk = tuple(int(c * 0.45) for c in col)
    if key == "fruit_ninja":
        pygame.draw.circle(surf, config.ORANGE, (cx, cy + s // 8), int(s * 0.62))
        pygame.draw.circle(surf, (255, 200, 120), (cx - s // 5, cy - s // 8), int(s * 0.14))
        pygame.draw.ellipse(surf, config.GREEN, (cx, cy - int(s * 0.78), int(s * 0.45), int(s * 0.22)))
        ph = (t * 1.4) % 1.0
        pygame.draw.line(surf, config.WHITE, (cx - s + int(2 * s * ph * 0.2), cy + s // 2),
                         (cx + s, cy - s // 2), max(2, S(5)))
        r.glow(surf, (cx, cy), int(s * 1.4), config.ORANGE, 0.45)
    elif key == "air_piano":
        kw = int(s * 0.38)
        for i in range(5):
            x = cx - int(kw * 2.5) + i * kw
            on = int(t * 2.5) % 5 == i
            pygame.draw.rect(surf, col if on else config.WHITE, (x, cy - s // 2, kw - 3, s), border_radius=4)
        for i in (0, 1, 3):
            x = cx - int(kw * 2.5) + (i + 1) * kw - kw // 4
            pygame.draw.rect(surf, (15, 15, 30), (x, cy - s // 2, kw // 2, int(s * 0.6)), border_radius=3)
    elif key == "particle_magic":
        for i in range(70):
            a = i * 0.45 + t * 1.2
            rad = s * 0.12 + i * s * 0.011
            c = (max(0, min(255, int(120 + 130 * math.sin(i * 0.1 + t)))),
                 int(60 + 60 * math.sin(i * 0.2)), 255)
            pygame.draw.circle(surf, c, (int(cx + math.cos(a) * rad), int(cy + math.sin(a) * rad * 0.8)),
                               max(1, int(S(3) * (1 - i / 90))))
        r.glow(surf, (cx, cy), int(s * 1.2), config.PURPLE, 0.5)
    elif key == "ball_defender":
        pygame.draw.arc(surf, col, (cx - s, cy - s // 3, 2 * s, int(s * 1.5)), 0.4, math.pi - 0.4, max(3, S(7)))
        by = cy - s // 2 + int((math.sin(t * 3) * 0.5 + 0.5) * s * 0.5)
        pygame.draw.circle(surf, config.YELLOW, (cx, by), int(s * 0.2))
        r.glow(surf, (cx, by), int(s * 0.6), config.YELLOW, 0.6)
    elif key == "air_pong":
        py = int(math.sin(t * 2) * s * 0.25)
        pygame.draw.rect(surf, config.CYAN, (cx - s, cy - s // 2 + py, int(s * 0.16), s), border_radius=4)
        pygame.draw.rect(surf, config.MAGENTA, (cx + s - int(s * 0.16), cy - s // 2 - py, int(s * 0.16), s), border_radius=4)
        bx = cx + int(math.sin(t * 3) * s * 0.7)
        pygame.draw.circle(surf, config.WHITE, (bx, cy + int(math.sin(t * 4.5) * s * 0.3)), int(s * 0.13))
    elif key == "tic_tac_toe":
        g = int(s * 0.42)
        for k in (-1, 1):
            pygame.draw.line(surf, col, (cx + k * g // 2 + 0, cy - int(s * 0.8)), (cx + k * g // 2, cy + int(s * 0.8)), 4)
            pygame.draw.line(surf, col, (cx - int(s * 0.8), cy + k * g // 2), (cx + int(s * 0.8), cy + k * g // 2), 4)
        pygame.draw.line(surf, config.CYAN, (cx - g - 10, cy - g - 10), (cx - g + 10, cy - g + 10), 4)
        pygame.draw.line(surf, config.CYAN, (cx - g + 10, cy - g - 10), (cx - g - 10, cy - g + 10), 4)
        pygame.draw.circle(surf, config.MAGENTA, (cx + g, cy + g), 11, 4)
    elif key == "whack_a_mole":
        hole = (int(cx - s * 0.8), int(cy + s * 0.2), int(s * 1.6), int(s * 0.5))
        pygame.draw.ellipse(surf, (10, 10, 25), hole)
        up = 0.5 + 0.5 * math.sin(t * 3)
        my = cy + int(s * 0.35 - up * s * 0.55)
        pygame.draw.circle(surf, (170, 110, 70), (cx, my), int(s * 0.46))
        pygame.draw.circle(surf, config.WHITE, (cx - s // 6, my - s // 8), max(2, s // 12))
        pygame.draw.circle(surf, config.WHITE, (cx + s // 6, my - s // 8), max(2, s // 12))
        pygame.draw.ellipse(surf, col, hole, 3)
    elif key == "rhythm_wall":
        for k, c in enumerate((config.CYAN, config.PURPLE, config.MAGENTA)):
            x = cx - s + int(k * s * 0.95)
            pygame.draw.rect(surf, tuple(int(v * 0.35) for v in c), (x - int(s * 0.3), cy - s, int(s * 0.6), 2 * s), border_radius=6)
            ny = cy - s + int(((t * 0.9 + k * 0.33) % 1.0) * 2 * s)
            pygame.draw.circle(surf, c, (x, ny), int(s * 0.22))
        pygame.draw.line(surf, config.WHITE, (cx - int(s * 1.3), cy + int(s * 0.7)), (cx + int(s * 1.3), cy + int(s * 0.7)), 3)
    elif key == "memory_pads":
        lit = int(t * 1.6) % 4
        for k, c in enumerate((config.CYAN, config.MAGENTA, config.YELLOW, config.GREEN)):
            px, py = cx + (k % 2 * 2 - 1) * int(s * 0.5), cy + (k // 2 * 2 - 1) * int(s * 0.5)
            pygame.draw.circle(surf, c if k == lit else tuple(int(v * 0.3) for v in c), (px, py), int(s * 0.42))
            pygame.draw.circle(surf, c, (px, py), int(s * 0.42), 3)
    elif key == "butterflies":
        fl = 0.25 + 0.75 * abs(math.sin(t * 4))
        for sd in (-1, 1):
            pygame.draw.polygon(surf, config.MAGENTA, [(cx, cy), (cx + sd * int(s * 1.1 * fl), cy - int(s * 0.8)),
                                                       (cx + sd * int(s * 1.5 * fl), cy - int(s * 0.1)), (cx + sd * int(s * 0.4), cy + int(s * 0.1))])
            pygame.draw.polygon(surf, config.PURPLE, [(cx, cy), (cx + sd * int(s * 1.0 * fl), cy + int(s * 0.2)),
                                                      (cx + sd * int(s * 0.9 * fl), cy + int(s * 0.8))])
        pygame.draw.line(surf, config.WHITE, (cx, cy - int(s * 0.4)), (cx, cy + int(s * 0.6)), 4)
        r.glow(surf, (cx, cy), int(s * 1.6), config.MAGENTA, 0.4)
    elif key == "neon_pond":
        for k in range(7):
            a = t * 1.2 - k * 0.35
            pygame.draw.circle(surf, config.ORANGE if k % 3 != 1 else config.WHITE,
                               (int(cx + math.cos(a) * s * 0.7 - k * s * 0.05), int(cy + math.sin(a * 1.0) * s * 0.4 + k * s * 0.08)),
                               max(3, int(s * (0.36 - k * 0.04))))
        for k in range(2):
            rr = int(((t * 0.6 + k * 0.5) % 1.0) * s * 1.3)
            if rr > 3:
                pygame.draw.circle(surf, config.CYAN, (cx, cy), rr, 2)
    elif key == "physics_rain":
        pygame.draw.line(surf, config.CYAN, (cx - int(s * 0.9), cy + int(s * 0.5)), (cx + int(s * 0.6), cy + int(s * 0.1)), 5)
        for k in range(4):
            by = cy - s + int(((t * 0.8 + k * 0.25) % 1.0) * s * 1.6)
            pygame.draw.circle(surf, (config.CYAN, config.MAGENTA, config.GREEN, config.PURPLE)[k],
                               (cx - int(s * 0.7) + k * int(s * 0.45), by), int(s * 0.16))
    elif key == "reaction_duel":
        pygame.draw.line(surf, config.GREY, (cx, cy - s), (cx, cy + s), 2)
        flash = int(t * 2) % 2 == 0
        pygame.draw.circle(surf, config.CYAN, (cx - s // 2, cy), int(s * 0.34), 0 if flash else 4)
        pygame.draw.circle(surf, config.MAGENTA, (cx + s // 2, cy), int(s * 0.34), 4 if flash else 0)
        pygame.draw.polygon(surf, config.YELLOW, [(cx + 6, cy - s // 2), (cx - 10, cy + 4), (cx + 2, cy + 4),
                                                  (cx - 6, cy + s // 2), (cx + 14, cy - 6), (cx + 2, cy - 6)])


class Menu:
    def __init__(self, ctx, game_classes, n_games=None):
        self.ctx = ctx
        self.r = ctx.renderer
        self.classes = game_classes
        self.n_games = n_games if n_games is not None else len(game_classes)
        self.page = 0                    # 0 = games, 1 = animations
        self.sel = 0
        self.dwells = [Dwell(1.1) for _ in game_classes]
        self.t = 0.0
        self.notice = ""
        self.notice_t = 0.0
        self._w = None
        self.rects = {}                  # global index -> Rect (current page only)
        self.btn_calib = self.btn_mode = self.btn_page = None

    def page_indices(self):
        n = len(self.classes)
        return list(range(0, self.n_games)) if self.page == 0 else list(range(self.n_games, n))

    def _layout(self):
        key = (config.W, self.page)
        if self._w == key:
            return
        self._w = key
        W, H = config.W, config.H
        gap = S(20)
        idxs = self.page_indices()
        cols = min(len(idxs), 5)
        rows = (len(idxs) + cols - 1) // cols
        top, bottom = S(145), H - S(130)
        tw = (W - gap * (cols + 1)) // cols
        th = min((bottom - top - gap * (rows - 1)) // rows, S(330))
        y0 = top + ((bottom - top) - (rows * th + (rows - 1) * gap)) // 2
        self.rects = {}
        for k, gi in enumerate(idxs):
            col, row = k % cols, k // cols
            self.rects[gi] = pygame.Rect(gap + col * (tw + gap), y0 + row * (th + gap), tw, th)
        if self.sel not in self.rects:
            self.sel = idxs[0]
        by = H - S(64)
        self.btn_calib = Button("CALIBRATE", (gap, by, S(190), S(44)), config.PURPLE, size=22)
        self.btn_page = Button("", (W // 2 - S(190), by, S(380), S(44)), config.GREEN, size=22)
        self.btn_mode = Button("MODE", (W - gap - S(250), by, S(250), S(44)), config.CYAN, size=22)

    def show_notice(self, text):
        self.notice, self.notice_t = text, 5.0

    def toggle_page(self):
        self.page = 1 - self.page
        self._w = None
        self.sel = self.page_indices()[0]

    def handle_event(self, ev):
        if ev.type == pygame.KEYDOWN:
            idxs = self.page_indices()
            pos = idxs.index(self.sel) if self.sel in idxs else 0
            cols = min(len(idxs), 5)
            if ev.key == pygame.K_RIGHT:
                pos = (pos + 1) % len(idxs)
            elif ev.key == pygame.K_LEFT:
                pos = (pos - 1) % len(idxs)
            elif ev.key == pygame.K_DOWN:
                pos = (pos + cols) % len(idxs)
            elif ev.key == pygame.K_UP:
                pos = (pos - cols) % len(idxs)
            elif ev.key == pygame.K_l:
                self.toggle_page()
                return None
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                return ("play", self.sel)
            elif pygame.K_1 <= ev.key <= pygame.K_9 and ev.key - pygame.K_1 < len(idxs):
                return ("play", idxs[ev.key - pygame.K_1])
            self.sel = idxs[pos]
        return None

    def update(self, dt):
        """Returns ('play', i) | ('calibrate',) | ('mode',) | None."""
        self._layout()
        self.t += dt
        self.notice_t = max(0.0, self.notice_t - dt)
        pointers = self.ctx.input.active
        action = None
        for gi, rect in self.rects.items():
            hov = None
            for p in pointers:
                if rect.collidepoint((int(p.tip[0]), int(p.tip[1]))):
                    hov = p
                    break
            if hov is not None:
                self.sel = gi
                if hov.pinch_down:
                    action = ("play", gi)
            hand = hov is not None and hov.source != "mouse" and not hov.lost
            if self.dwells[gi].update(hand, dt):
                action = ("play", gi)
        idxs = self.page_indices()
        for p in pointers:
            if p.swipe in ("right", "left") and self.sel in idxs:
                pos = (idxs.index(self.sel) + (1 if p.swipe == "right" else -1)) % len(idxs)
                self.sel = idxs[pos]
        if self.btn_calib.update(pointers, dt):
            action = ("calibrate",)
        if self.btn_mode.update(pointers, dt):
            action = ("mode",)
        self.btn_page.label = "ANIMATIONS  >" if self.page == 0 else "<  GAMES"
        if self.btn_page.update(pointers, dt):
            self.toggle_page()
            self.ctx.audio.play("click")
        if action:
            self.ctx.audio.play("select")
            for d in self.dwells:
                d.reset()
        return action

    def draw(self, surf):
        self._layout()
        r, W, H, t = self.r, config.W, config.H, self.t
        surf.fill((10, 13, 17))
        ink, muted, accent = (235, 239, 242), (145, 159, 169), (122, 205, 191)
        r.text(surf, "SPATIAL ARCADE", 38, (S(36), S(43)), ink, "left", glow=False)
        r.text(surf, "INTERACTIVE PRESENTATION SYSTEM", 15, (S(38), S(80)), muted, "left", glow=False)
        section = "GAMES" if self.page == 0 else "ANIMATIONS"
        r.text(surf, section + "    /    " + ("01" if self.page == 0 else "02"), 18,
               (W - S(36), S(46)), accent, "right", glow=False)
        pygame.draw.line(surf, (43, 52, 60), (S(36), S(112)), (W - S(36), S(112)), 1)
        for gi, rect in self.rects.items():
            cls = self.classes[gi]
            selected = gi == self.sel
            pygame.draw.rect(surf, (23, 32, 37) if selected else (17, 22, 27), rect, border_radius=12)
            pygame.draw.rect(surf, accent if selected else (42, 51, 59), rect,
                             2 if selected else 1, border_radius=12)
            local = self.page_indices().index(gi) + 1
            r.text(surf, f"{local:02d}", 15, (rect.x + S(15), rect.y + S(14)), muted, "topleft", glow=False)
            draw_icon(r, surf, cls.key, rect.centerx, rect.y + rect.h * .39,
                      int(min(rect.w, rect.h) * .19), cls.color, t)
            r.text(surf, cls.title, 23 if len(cls.title) < 15 else 19,
                   (rect.x + S(16), rect.y + rect.h * .74), ink, "left", glow=False)
            badge = "Interactive scene" if cls.scene else ("1 player" if cls.players == 1 else "2 players")
            r.text(surf, badge, 15, (rect.x + S(16), rect.y + rect.h * .88), muted, "left", glow=False)
            if self.dwells[gi].progress > 0:
                r.progress_ring(surf, (rect.right - S(24), rect.y + S(24)), S(12),
                                self.dwells[gi].progress, accent, 3)
        self.btn_page.label = "Animations" if self.page == 0 else "Games"
        self.btn_mode.label = f"Input  ·  {self.ctx.input.mode.title()}"
        self.btn_calib.label = "Calibration"
        for button in (self.btn_calib, self.btn_page, self.btn_mode):
            button.draw(surf, r)
        pygame.draw.line(surf, (43, 52, 60), (S(36), H - S(102)), (W - S(36), H - S(102)), 1)
        r.text(surf, "Arrows navigate    ·    1–9 open    ·    L switch view    ·    C calibrate    ·    D debug    ·    F11 fullscreen",
               15, (W // 2, H - S(84)), muted, glow=False)
        if self.notice_t > 0:
            r.text(surf, self.notice, 20, (W // 2, S(128)), (236, 193, 116), glow=False)
        pl = self.ctx.pipeline
        if self.ctx.input.mode != "mouse" and pl is not None and not pl.ok:
            r.text(surf, pl.message, 15, (W // 2, H - S(8)), (236, 193, 116), glow=False)
