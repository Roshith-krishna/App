"""Shared services handed to every screen and game."""


class Context:
    def __init__(self, renderer, audio, input_manager, calibration, pipeline, args=None):
        self.renderer = renderer
        self.audio = audio
        self.input = input_manager
        self.calib = calibration
        self.pipeline = pipeline
        self.args = args
        self.fps = 0.0
        self.sensor = None          # ShadowSensor, set by main.py
