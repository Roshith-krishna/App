"""Tic-Tac-Toe - neon wall board. Cover a cell with your hand (shadow mode), or point + pinch/hold.

Look follows the reference: glowing red-orange grid on dark red cells, yellow-orange X, blue O,
a "PLAYER X / YOUR TURN" banner on top.
"""
import math

import pygame

import config
from games.base import Game
from vision.gestures import Dwell

LINES = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]
GRID = (255, 70, 40)
CELL_FILL = (120, 18, 28)
X_COL = (255, 190, 30)
O_COL = (50, 120, 255)
COVER_ON = 0.30            # fraction of a cell that must be covered
BODY_CELLS = 4             # more cells than this covered at once = a body, ignore
HOLD_TIME = 0.9            # seconds a cell must stay covered to place a mark


def neon_line(surf, a, b, col, width):
    """Glowing line: wide dim passes, then the bright core."""
    pa, pb = (int(a[0]), int(a[1])), (int(b[0]), int(b[1]))
    for mult, k in ((3.4, 0.18), (2.2, 0.35), (1.4, 0.65)):
        pygame.draw.line(surf, tuple(int(v * k) for v in col), pa, pb, max(2, int(width * mult)))
    pygame.draw.line(surf, col, pa, pb, max(2, int(width)))
    pygame.draw.line(surf, tuple(min(255, v + 110) for v in col), pa, pb, max(1, int(width * 0.35)))


class TicTacToe(Game):
    key = "tic_tac_toe"
    title = "Tic-Tac-Toe"
    players = 2
    color = (255, 90, 50)
    tagline = "Classic strategy, projected on the wall."
    instructions = ["Players take turns - X goes first",
                    "Cover a square with your hand and hold it there to place your mark",
                    "Three in a row wins"]

    def reset(self):
        super().reset()
        self.cells = [None] * 9
        self.anim = [0.0] * 9
        self.turn = 0
        self.dwell = Dwell(HOLD_TIME)
        self.hover = -1
        self.cover = [0.0] * 9
        self.lock = 0.8                 # short lockout after each move
        self.win_line = None
        self.win_t = 0.0
        self.over_t = None
        self.wins = [0, 0]
        self.winner = None

    def scores_to_show(self):
        return self.wins

    # --------------------------------------------------------------- geometry
    def board(self):
        top = int(self.H * 0.22)
        size = min(self.H - top - int(24 * config.SCALE), int(self.W * 0.55))
        return pygame.Rect(self.W // 2 - size // 2, top, size, size)

    def cell_rect(self, i):
        b = self.board()
        c = b.w / 3.0
        return pygame.Rect(int(b.x + (i % 3) * c), int(b.y + (i // 3) * c), int(c), int(c))

    def cell_at(self, x, y):
        b = self.board()
        if not b.collidepoint(int(x), int(y)):
            return -1
        c = b.w / 3.0
        return int((y - b.y) // c) * 3 + int((x - b.x) // c)

    def _selector(self):
        act = self.input.active
        mine = [p for p in act if p.id == self.turn]
        if mine:
            return mine[0]
        return act[0] if len(act) == 1 else None

    # ------------------------------------------------------------------ logic
    def _hover_from_shadow(self):
        """The empty cell the player is covering (or -1). Body-sized shadows are rejected."""
        sn = self.ctx.sensor
        if sn is None or not sn.ready:
            return -1
        cov = []
        for i in range(9):
            rc = self.cell_rect(i)
            cov.append(sn.coverage((rc.x + rc.w * 0.15, rc.y + rc.h * 0.15, rc.w * 0.7, rc.h * 0.7), "hands"))
        self.cover = cov
        covered = [i for i in range(9) if cov[i] >= COVER_ON]
        if not covered or len(covered) > BODY_CELLS:
            return -1
        covered = [i for i in covered if self.cells[i] is None]
        return max(covered, key=lambda i: cov[i]) if covered else -1

    def update(self, dt):
        for i in range(9):
            if self.anim[i] < 1.0 and self.cells[i]:
                self.anim[i] = min(1.0, self.anim[i] + dt * 3.0)
        self.lock = max(0.0, self.lock - dt)
        if self.win_line is not None:
            self.win_t += dt
        if self.over_t is not None:
            self.over_t -= dt
            if self.over_t <= 0:
                self._end()
            return
        shadow = self.input.mode == "shadow"
        p = None
        if shadow:
            cell = self._hover_from_shadow()
        else:
            p = self._selector()
            cell = -1
            if p is not None:
                cell = self.cell_at(p.tip[0], p.tip[1])
                if cell >= 0 and self.cells[cell] is not None:
                    cell = -1
        if self.lock > 0:
            cell = -1
        if cell != self.hover:
            self.dwell.reset()
            self.hover = cell
        place = False
        if cell >= 0:
            if shadow:
                place = self.dwell.update(True, dt)
            else:
                if p is not None and p.pinch_down:
                    place = True
                if p is not None and p.source != "mouse" and not p.lost and self.dwell.update(True, dt):
                    place = True
        else:
            self.dwell.update(False, dt)
        if place:
            self._place(cell)

    def _place(self, i):
        mark = "X" if self.turn == 0 else "O"
        self.cells[i] = mark
        self.anim[i] = 0.0
        self.audio.play("place")
        rc = self.cell_rect(i)
        self.fx.emit(rc.centerx, rc.centery, 26, X_COL if self.turn == 0 else O_COL, 340, life=0.6, size=4)
        self.dwell.reset()
        self.hover = -1
        self.lock = 0.9
        for line in LINES:
            if all(self.cells[k] == mark for k in line):
                self.win_line = line
                self.winner = self.turn
                self.wins[self.turn] += 1
                self.over_t = 2.6
                self.audio.play("win")
                return
        if all(c is not None for c in self.cells):
            self.over_t = 1.8
            self.winner = None
            self.audio.play("lose")
            return
        self.turn = 1 - self.turn

    def _end(self):
        if self.winner is None:
            self.finish("DRAW!", ["Nobody wins this time"])
        else:
            self.finish(f"PLAYER {'X' if self.winner == 0 else 'O'} WINS!", ["What a game!"])

    # ------------------------------------------------------------------- draw
    def _draw_mark(self, surf, mark, rc, prog):
        cx, cy = rc.center
        r = rc.w * 0.27
        w = max(5, int(rc.w * 0.075))
        if mark == "X":
            a, b = min(1.0, prog * 2), max(0.0, prog * 2 - 1)
            neon_line(surf, (cx - r, cy - r), (cx - r + 2 * r * a, cy - r + 2 * r * a), X_COL, w)
            if b > 0:
                neon_line(surf, (cx + r, cy - r), (cx + r - 2 * r * b, cy - r + 2 * r * b), X_COL, w)
        else:
            n = max(2, int(54 * prog))
            pts = [(cx + math.cos(-math.pi / 2 + math.tau * prog * k / n) * r,
                    cy + math.sin(-math.pi / 2 + math.tau * prog * k / n) * r) for k in range(n + 1)]
            if prog >= 1.0:
                pygame.draw.circle(surf, (28, 14, 70), (int(cx), int(cy)), int(r - w * 0.4))
            for mult, k in ((2.6, 0.2), (1.7, 0.45)):
                pygame.draw.lines(surf, tuple(int(v * k) for v in O_COL), False, pts, max(2, int(w * mult)))
            pygame.draw.lines(surf, O_COL, False, pts, w)
            pygame.draw.lines(surf, (170, 205, 255), False, pts, max(1, int(w * 0.3)))
        self.r.glow(surf, (cx, cy), rc.w * 0.8, X_COL if mark == "X" else O_COL, 0.28 * prog)

    def _banner(self, surf, text, col):
        W, H = self.W, self.H
        rc = pygame.Rect(0, 0, int(W * 0.36), int(H * 0.085))
        rc.center = (W // 2, int(H * 0.15))
        self.r.panel(surf, rc, col, 90, 3, 22)
        self.r.glow(surf, rc.center, rc.w * 0.6, col, 0.25)
        self.r.text(surf, text, 30, rc.center, config.WHITE, glow=False)
        for sx in (-1, 1):                                    # little arrow decorations
            for k in range(2):
                x = rc.centerx + sx * (rc.w // 2 + 26 + k * 16)
                pygame.draw.polygon(surf, col, [(x, rc.centery - 7), (x + sx * 9, rc.centery + 5), (x - sx * 9, rc.centery + 5)])

    def draw(self, surf):
        r, s = self.r, config.SCALE
        b = self.board()
        c = b.w / 3.0
        pygame.draw.rect(surf, (22, 4, 10), b.inflate(30, 30), border_radius=int(18 * s))
        for i in range(9):
            fill = (170, 40, 40) if i == self.hover else CELL_FILL
            pygame.draw.rect(surf, fill, self.cell_rect(i).inflate(-8, -8), border_radius=int(8 * s))
        for k in range(0, 4):                                  # grid + frame
            neon_line(surf, (b.x + c * k, b.y), (b.x + c * k, b.bottom), GRID, max(2, int(3 * s)))
            neon_line(surf, (b.x, b.y + c * k), (b.right, b.y + c * k), GRID, max(2, int(3 * s)))
        r.glow(surf, b.center, b.w * 0.95, GRID, 0.18)
        if self.hover >= 0:
            rc = self.cell_rect(self.hover)
            r.progress_ring(surf, rc.center, rc.w * 0.34, self.dwell.progress, config.WHITE, 8)
        for i in range(9):
            if self.cells[i]:
                self._draw_mark(surf, self.cells[i], self.cell_rect(i), self.anim[i])
        if self.win_line is not None:
            a, z = self.cell_rect(self.win_line[0]).center, self.cell_rect(self.win_line[2]).center
            f = min(1.0, self.win_t * 3)
            neon_line(surf, a, (a[0] + (z[0] - a[0]) * f, a[1] + (z[1] - a[1]) * f), config.WHITE, max(5, int(9 * s)))
        if self.over_t is None:
            self._banner(surf, f"PLAYER {'X' if self.turn == 0 else 'O'}  /  YOUR TURN", X_COL if self.turn == 0 else O_COL)
        elif self.winner is not None:
            self._banner(surf, f"PLAYER {'X' if self.winner == 0 else 'O'} WINS!", config.YELLOW)
        else:
            self._banner(surf, "IT'S A DRAW", config.GREY)
        self.draw_effects(surf)
