"""Fully offline audio: every sound is synthesised with NumPy at start-up."""
import numpy as np
import pygame

import config

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B", "C"]
C4 = 261.6256


def _stereo(mono, vol=0.6):
    mono = np.clip(mono * vol, -1.0, 1.0)
    pcm = (mono * 32767).astype(np.int16)
    return np.ascontiguousarray(np.column_stack([pcm, pcm]))


def _env(n, attack=0.005, decay=4.0, sr=config.SAMPLE_RATE):
    t = np.arange(n) / sr
    return np.minimum(1.0, t / max(attack, 1e-4)) * np.exp(-decay * t)


def _piano(freq, dur=1.3, sr=config.SAMPLE_RATE):
    n = int(dur * sr)
    t = np.arange(n) / sr
    w = (np.sin(2 * np.pi * freq * t) + 0.5 * np.sin(4 * np.pi * freq * t) * np.exp(-3 * t)
         + 0.25 * np.sin(6 * np.pi * freq * t) * np.exp(-5 * t)
         + 0.12 * np.sin(8 * np.pi * freq * t) * np.exp(-7 * t))
    return w * _env(n, 0.004, 3.2) * 0.55


def _sweep(f0, f1, dur, decay=6.0, sr=config.SAMPLE_RATE):
    n = int(dur * sr)
    t = np.arange(n) / sr
    f = np.linspace(f0, f1, n)
    ph = 2 * np.pi * np.cumsum(f) / sr
    return np.sin(ph) * _env(n, 0.003, decay)


def _noise(dur, decay=14.0, hp=True, sr=config.SAMPLE_RATE):
    n = int(dur * sr)
    x = np.random.uniform(-1, 1, n)
    if hp:
        x = np.diff(x, prepend=0.0)
    return x * _env(n, 0.002, decay) * 0.8


def _mix(*parts):
    """Sum signals of different lengths (shorter ones are zero-padded)."""
    n = max(len(p) for p in parts)
    out = np.zeros(n)
    for p in parts:
        out[:len(p)] += p
    return out


class Audio:
    def __init__(self, enabled=True):
        self.enabled = False
        self.sounds = {}
        if not (enabled and config.AUDIO_ENABLED):
            return
        try:
            pygame.mixer.pre_init(config.SAMPLE_RATE, -16, 2, 512)
            if not pygame.mixer.get_init():
                pygame.mixer.init(config.SAMPLE_RATE, -16, 2, 512)
            pygame.mixer.set_num_channels(24)
            self._build()
            self.enabled = True
        except Exception as exc:                         # no audio device etc.
            print(f"[audio] disabled: {exc}")

    def _add(self, name, mono, vol=0.6):
        self.sounds[name] = pygame.sndarray.make_sound(_stereo(mono, vol))

    def _build(self):
        for i in range(13):                              # C4 .. C5 chromatic
            self._add(f"note{i}", _piano(C4 * 2 ** (i / 12.0)), 0.7)
        self._add("slice", _mix(_noise(0.16, 18), 0.3 * _sweep(1800, 500, 0.16, 20)), 0.5)
        self._add("splat", _mix(_noise(0.22, 12, hp=False) * 0.7, _sweep(300, 90, 0.2, 14) * 0.5), 0.6)
        self._add("bomb", _mix(_sweep(140, 35, 0.6, 4), _noise(0.6, 4, hp=False) * 0.7), 0.8)
        self._add("click", _sweep(900, 1300, 0.07, 30), 0.5)
        self._add("select", _sweep(500, 1200, 0.18, 12), 0.6)
        self._add("hit", _mix(_sweep(420, 180, 0.12, 22), _noise(0.05, 40) * 0.4), 0.6)
        self._add("bounce", _sweep(700, 500, 0.08, 28), 0.5)
        self._add("miss", _sweep(300, 90, 0.35, 6), 0.55)
        self._add("point", _sweep(600, 1100, 0.25, 8), 0.6)
        self._add("tick", _sweep(1500, 1500, 0.04, 60), 0.4)
        self._add("whack", _mix(_sweep(220, 70, 0.16, 18), _noise(0.06, 40) * 0.5), 0.7)
        self._add("pop", _sweep(300, 900, 0.1, 20), 0.5)
        self._add("go", _sweep(800, 1600, 0.3, 6), 0.7)
        self._add("place", _sweep(350, 700, 0.14, 14), 0.6)
        self._add("kick", _sweep(160, 42, 0.28, 9), 0.9)
        self._add("snare", _mix(_noise(0.16, 16), 0.5 * _sweep(240, 170, 0.12, 25)), 0.5)
        self._add("hat", _noise(0.05, 70), 0.3)
        self._add("buzz", _sweep(130, 95, 0.45, 3.5) * np.sign(_sweep(130, 95, 0.45, 0.01) + 1e-9), 0.45)
        sr = config.SAMPLE_RATE
        fan = np.concatenate([_piano(C4 * 2 ** (k / 12.0), 0.35) for k in (0, 4, 7, 12)])
        self._add("win", fan, 0.7)
        self._add("lose", np.concatenate([_piano(C4 * 2 ** (k / 12.0), 0.4) for k in (7, 3, 0, -5)]), 0.6)

    def play(self, name, vol=1.0):
        if not self.enabled:
            return
        snd = self.sounds.get(name)
        if snd is not None:
            snd.set_volume(vol)
            snd.play()

    def note(self, index, vol=1.0):
        self.play(f"note{int(index)}", vol)

    def stop_all(self):
        if self.enabled:
            pygame.mixer.stop()
