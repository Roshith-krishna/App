"""Gesture-friendly buttons: press by pinching, clicking, or holding a fingertip still."""
import pygame

import config
from vision.gestures import Dwell


class Button:
    def __init__(self, label, rect, color=config.CYAN, allow_pinch=True, size=26, dwell=None):
        self.label = label
        self.rect = pygame.Rect(rect)
        self.color = color
        self.allow_pinch = allow_pinch
        self.size = size
        self.dwell = Dwell(dwell)
        self.hover = False
        self.flash = 0.0

    def update(self, pointers, dt):
        hov = None
        for p in pointers:
            if self.rect.collidepoint((int(p.tip[0]), int(p.tip[1]))):
                hov = p
                break
        self.hover = hov is not None
        self.flash = max(0.0, self.flash - dt)
        fired = False
        if hov is not None:
            if hov.pinch_down and (self.allow_pinch or hov.source == "mouse"):
                fired = True
        dwell_ok = hov is not None and hov.source != "mouse" and not hov.lost
        if self.dwell.update(dwell_ok, dt):
            fired = True
        if fired:
            self.dwell.reset()
            self.flash = 0.3
        return fired

    def draw(self, surf, r):
        rect = self.rect
        fill = (29, 39, 44) if self.hover else (20, 26, 32)
        border = (100, 177, 166) if self.hover else (48, 58, 66)
        pygame.draw.rect(surf, fill, rect, border_radius=8)
        pygame.draw.rect(surf, border, rect, 2 if self.hover else 1, border_radius=8)
        if self.dwell.progress > 0:
            fill = pygame.Rect(rect.x + 8, rect.bottom - 5, int((rect.w - 16) * self.dwell.progress), 2)
            pygame.draw.rect(surf, (122, 205, 191), fill, border_radius=2)
        r.text(surf, self.label, self.size, rect.center, (232, 237, 240), glow=False)
