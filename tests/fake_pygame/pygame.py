"""Minimal headless stand-in for pygame, used ONLY by tests/smoke_test.py when real pygame
is not installed. It implements just the API surface Spatial Arcade touches, with real
NumPy-backed surfaces for the array functions, so logic/attribute/typing bugs surface."""
import numpy as np
import types

SRCALPHA, SCALED, FULLSCREEN = 1, 2, 4
BLEND_ADD, BLEND_MULT = 1, 4
QUIT, KEYDOWN, KEYUP, MOUSEBUTTONDOWN, MOUSEBUTTONUP = 256, 768, 769, 1025, 1026
KMOD_CTRL = 192
_keys = ["ESCAPE", "RETURN", "KP_ENTER", "SPACE", "UP", "DOWN", "LEFT", "RIGHT", "TAB", "RSHIFT",
         "RCTRL", "LCTRL", "F11"] + [chr(c) for c in range(ord("a"), ord("z") + 1)] + [str(i) for i in range(10)]
for i, k in enumerate(_keys):
    globals()["K_" + k] = 1000 + i


class error(Exception):
    pass


class Rect:
    def __init__(self, *a):
        if len(a) == 1:
            a = tuple(a[0])
        if len(a) == 2:
            a = (*a[0], *a[1])
        self.x, self.y, self.w, self.h = [int(v) for v in a]

    left = property(lambda s: s.x)
    top = property(lambda s: s.y)
    right = property(lambda s: s.x + s.w)
    bottom = property(lambda s: s.y + s.h)
    width = property(lambda s: s.w)
    height = property(lambda s: s.h)
    centerx = property(lambda s: s.x + s.w // 2)
    centery = property(lambda s: s.y + s.h // 2)
    center = property(lambda s: (s.x + s.w // 2, s.y + s.h // 2))
    topleft = property(lambda s: (s.x, s.y))

    def __getitem__(self, i):
        return (self.x, self.y, self.w, self.h)[i]

    def __iter__(self):
        return iter((self.x, self.y, self.w, self.h))

    def collidepoint(self, *p):
        if len(p) == 1:
            p = p[0]
        return self.x <= p[0] < self.x + self.w and self.y <= p[1] < self.y + self.h

    def inflate(self, dx, dy):
        return Rect(self.x - dx // 2, self.y - dy // 2, self.w + dx, self.h + dy)

    def __setattr__(self, k, v):
        if k in ("midleft", "midtop", "midbottom", "midright", "topleft", "topright", "center"):
            x, y = int(v[0]), int(v[1])
            if k == "center":
                self.x, self.y = x - self.w // 2, y - self.h // 2
            elif k == "midleft":
                self.x, self.y = x, y - self.h // 2
            elif k == "midright":
                self.x, self.y = x - self.w, y - self.h // 2
            elif k == "midtop":
                self.x, self.y = x - self.w // 2, y
            elif k == "midbottom":
                self.x, self.y = x - self.w // 2, y - self.h
            elif k == "topleft":
                self.x, self.y = x, y
            elif k == "topright":
                self.x, self.y = x - self.w, y
        else:
            object.__setattr__(self, k, v)


def _chk_color(c):
    assert len(c) in (3, 4) and all(isinstance(v, (int, np.integer)) and 0 <= v <= 255 for v in c), f"bad colour {c}"


class Surface:
    def __init__(self, size, flags=0):
        self.w, self.h = int(size[0]), int(size[1])
        self.arr = np.zeros((self.w, self.h, 3), np.uint8)
        self.alpha = 255
        self.clip = None

    def get_width(self): return self.w
    def get_height(self): return self.h
    def get_size(self): return (self.w, self.h)
    def get_rect(self): return Rect(0, 0, self.w, self.h)
    def copy(self):
        s = Surface((self.w, self.h)); s.arr = self.arr.copy(); return s
    def fill(self, c, special_flags=0): _chk_color(c)
    def set_alpha(self, a): self.alpha = a
    def set_at(self, p, c):
        _chk_color(c)
        assert isinstance(p[0], (int, np.integer)) and isinstance(p[1], (int, np.integer)), f"set_at needs ints {p}"
    def set_clip(self, r): self.clip = r
    def blit(self, src, dest, area=None, special_flags=0):
        assert isinstance(src, Surface)
        if isinstance(dest, Rect):
            dest = dest.topleft
        assert len(dest) >= 2 and all(isinstance(v, (int, np.integer)) for v in dest[:2]), f"blit dest must be ints: {dest}"


def _int2(p):
    assert len(p) == 2, p
    return p


class _Draw(types.SimpleNamespace):
    pass


def _pt_ok(p):
    assert len(p) == 2 and all(np.isfinite(v) for v in p), f"bad point {p}"


def circle(surf, color, center, radius, width=0, **kw):
    assert isinstance(surf, Surface); _chk_color(color); _pt_ok(center)
    assert isinstance(center[0], (int, np.integer)) or True
    assert radius >= 0 and np.isfinite(radius)
    assert isinstance(width, (int, np.integer)), f"circle width {width!r}"


def line(surf, color, a, b, width=1):
    assert isinstance(surf, Surface); _chk_color(color); _pt_ok(a); _pt_ok(b)
    assert isinstance(width, (int, np.integer)) and width >= 1, f"line width {width!r}"


def lines(surf, color, closed, pts, width=1):
    assert isinstance(surf, Surface); _chk_color(color)
    assert len(pts) >= 2, "lines needs >=2 points"
    for p in pts: _pt_ok(p)
    assert isinstance(width, (int, np.integer)) and width >= 1, f"lines width {width!r}"


def polygon(surf, color, pts, width=0):
    _chk_color(color); assert len(pts) >= 3
    for p in pts: _pt_ok(p)


def rect(surf, color, r, width=0, border_radius=0):
    _chk_color(color); Rect(r)
    assert isinstance(width, (int, np.integer)), f"rect width {width!r}"


def ellipse(surf, color, r, width=0):
    _chk_color(color); Rect(r); assert isinstance(width, (int, np.integer))


def arc(surf, color, r, a0, a1, width=1):
    _chk_color(color); Rect(r); assert isinstance(width, (int, np.integer))


draw = types.SimpleNamespace(circle=circle, line=line, lines=lines, polygon=polygon, rect=rect,
                             ellipse=ellipse, arc=arc)


def _smooth(surf, size):
    assert isinstance(surf, Surface)
    return Surface(size)


def _rotate(surf, angle):
    assert isinstance(surf, Surface) and np.isfinite(angle)
    return Surface((surf.w + 2, surf.h + 2))


transform = types.SimpleNamespace(smoothscale=_smooth, scale=_smooth, rotate=_rotate)


def _make_surface(arr):
    assert arr.ndim == 3 and arr.shape[2] == 3 and arr.dtype == np.uint8, f"make_surface {arr.shape} {arr.dtype}"
    s = Surface((arr.shape[0], arr.shape[1])); s.arr = arr; return s


surfarray = types.SimpleNamespace(make_surface=_make_surface, array3d=lambda surf: surf.arr.copy())


class _Sound:
    def __init__(self, arr): self.arr = arr
    def set_volume(self, v): assert 0 <= v <= 1.0001, f"volume {v}"
    def play(self): pass


def _make_sound(arr):
    assert arr.dtype == np.int16 and arr.ndim == 2 and arr.shape[1] == 2 and arr.flags["C_CONTIGUOUS"]
    return _Sound(arr)


sndarray = types.SimpleNamespace(make_sound=_make_sound)
_mixer_on = [False]
mixer = types.SimpleNamespace(pre_init=lambda *a: None, init=lambda *a: _mixer_on.__setitem__(0, True),
                              get_init=lambda: (44100, -16, 2) if _mixer_on[0] else None,
                              set_num_channels=lambda n: None, stop=lambda: None)


class Font:
    def __init__(self, path, size): self.size = size
    def render(self, text, aa, color):
        assert isinstance(text, str); _chk_color(color)
        return Surface((max(1, len(text) * self.size // 2), self.size))


font = types.SimpleNamespace(Font=Font)


class Clock:
    def tick(self, fps=0): return 16
    def get_fps(self): return 60.0


time = types.SimpleNamespace(Clock=Clock)
_pos = [640, 360]
_pressed = set()
mouse = types.SimpleNamespace(set_visible=lambda v: None, get_pos=lambda: tuple(_pos))


class _Keys:
    def __getitem__(self, k): return k in _pressed


key = types.SimpleNamespace(get_pressed=lambda: _Keys(), get_mods=lambda: 0)


class Event:
    def __init__(self, type, **kw):
        self.type = type; self.__dict__.update(kw)


_events = []
event = types.SimpleNamespace(get=lambda: [_events.pop(0) for _ in range(len(_events))], Event=Event)
display = types.SimpleNamespace(set_mode=lambda *a, **k: Surface(a[0]), set_caption=lambda s: None,
                                flip=lambda: None, toggle_fullscreen=lambda: None)
image = types.SimpleNamespace(frombuffer=lambda b, size, fmt: Surface(size))
init = lambda: (5, 0)
quit = lambda: None
