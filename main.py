#!/usr/bin/env python3
"""Spatial Arcade - projection-based interactive games controlled by your bare hands."""
import argparse
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np  # noqa: E402

import config  # noqa: E402


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="Spatial Arcade")
    ap.add_argument("--windowed", action="store_true", help="run in a window instead of fullscreen")
    ap.add_argument("--mode", choices=["shadow", "camera", "mouse"], default="camera",
                    help="camera = direct hand tracking (default); shadow = projection comparison; mouse = simulation")
    ap.add_argument("--mouse", action="store_true", help="shortcut for --mode mouse")
    ap.add_argument("--wash", type=int, default=None, help="shadow mode: light added to the whole scene (0-80, default 40)")
    ap.add_argument("--body-size", type=float, default=None,
                    help="shadow mode: blobs wider than this fraction of the screen width count as body (default 0.11)")
    ap.add_argument("--camera", type=int, default=config.CAMERA_INDEX, help="camera index (default 0)")
    ap.add_argument("--list-cameras", action="store_true", help="probe camera indices and exit")
    ap.add_argument("--display", type=int, default=0, help="monitor index for fullscreen (projector)")
    ap.add_argument("--res", default=f"{config.W}x{config.H}", help="logical render size, e.g. 1920x1080")
    ap.add_argument("--debug", action="store_true", help="start with the full-screen debug view")
    ap.add_argument("--calibrate", action="store_true", help="open calibration on start")
    ap.add_argument("--far", action="store_true",
                    help="use long-range hand tracking (default in camera mode)")
    ap.add_argument("--near", action="store_true",
                    help="use standard full-frame hand tracking at 640x480 by default")
    ap.add_argument("--cam-res", default=None, help="camera capture size, e.g. 1920x1080 (default 1920x1080 for camera mode; 640x480 with --near)")
    ap.add_argument("--no-audio", action="store_true")
    ap.add_argument("--no-mirror", action="store_true", help="do not mirror the camera before calibration")
    ap.add_argument("--game", type=int, default=0, help="start directly in item N (1-13: games then animations), for testing")
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.list_cameras:
        from vision.camera import list_cameras
        cams = list_cameras()
        print("Cameras found:" if cams else "No cameras found.")
        for i, w, h in cams:
            print(f"  index {i}: {w}x{h}")
        return 0
    try:
        w, h = [int(v) for v in args.res.lower().split("x")]
    except ValueError:
        print("--res must look like 1920x1080")
        return 2
    config.apply_resolution(w, h)
    if args.far and args.near:
        print("Choose either --far or --near")
        return 2
    config.FAR_MODE = args.far or (args.mode == "camera" and not args.near)
    cw, ch = (1920, 1080) if config.FAR_MODE else (config.CAM_W, config.CAM_H)
    if args.cam_res:
        try:
            cw, ch = [int(v) for v in args.cam_res.lower().split("x")]
        except ValueError:
            print("--cam-res must look like 1920x1080")
            return 2
    config.CAM_W, config.CAM_H = cw, ch
    if args.wash is not None:
        config.SHADOW_WASH = max(0, min(120, args.wash))
    if args.body_size is not None:
        config.SHADOW_BODY_KERNEL = max(0.03, min(0.4, args.body_size))
    if args.mouse:
        args.mode = "mouse"
    if args.no_mirror:
        config.MIRROR_UNCALIBRATED = False

    import pygame
    from engine.audio import Audio
    from engine.context import Context
    from engine.game_manager import GameManager
    from engine.input_manager import InputManager
    from engine.renderer import Renderer
    from ui.debug_view import DebugView
    from vision.calibration import Calibration
    from vision.pipeline import VisionPipeline
    from vision.shadow import ShadowSensor

    pygame.init()
    pygame.display.set_caption(config.TITLE)
    flags = pygame.SCALED
    if not args.windowed:
        flags |= pygame.FULLSCREEN
    try:
        screen = pygame.display.set_mode((config.W, config.H), flags, vsync=1, display=args.display)
    except Exception:
        screen = pygame.display.set_mode((config.W, config.H), flags)
    pygame.mouse.set_visible(False)
    clock = pygame.time.Clock()

    calib = Calibration()
    loaded = calib.load()
    sensor = ShadowSensor(calib)
    sensor_loaded = sensor.load()
    pipeline = None
    if args.mode != "mouse":
        pipeline = VisionPipeline(args.camera)
        pipeline.set_roi(calib.camera_roi())
        pipeline.track = args.mode == "camera"
        if args.mode == "shadow":
            pipeline.set_want_frame(True, "shadow")
        pipeline.start()
    mode = args.mode
    inp = InputManager(pipeline, calib, mode, sensor)
    ctx = Context(Renderer(), Audio(not args.no_audio), inp, calib, pipeline, args)
    ctx.sensor = sensor
    manager = GameManager(ctx)
    debug = DebugView(ctx)
    if args.debug:
        debug.set_mode(2)
    if args.game:
        manager.start_game(max(0, min(len(manager.classes) - 1, args.game - 1)))
    elif args.calibrate:
        manager.open_calibration()
    if pipeline is not None:
        pipeline.tracker_checked.wait(3.0)          # did MediaPipe's hand model load?
        t0 = time.time()
        while pipeline.status == "starting" and time.time() - t0 < 2.0:
            time.sleep(0.05)
        if args.mode == "camera" and not pipeline.has_tracker:
            print("[vision]", pipeline.tracker_error)
            print("[vision] hand tracking unavailable - using mouse mode instead")
            manager.set_input_mode("mouse")
            manager.menu.show_notice("Hand tracking unavailable - mouse mode (see console)")
    if inp.mode == "shadow" and not (sensor.ready and calib.calibrated):
        manager.menu.show_notice("Shadow mode needs calibration - press C (about 10 s, keep clear of the camera)")
    print(f"Spatial Arcade running - calibration {'loaded' if loaded else 'not found (press C)'}; "
          f"shadow model {'loaded' if sensor_loaded else 'missing'}; mode={inp.mode}")

    running = True
    fps_t, fps_n = time.perf_counter(), 0
    last = time.perf_counter()
    try:
        while running and not manager.request_quit:
            now = time.perf_counter()
            dt = min(now - last, 0.05)
            last = now
            events = pygame.event.get()
            for ev in events:
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN:
                    mods = pygame.key.get_mods()
                    if ev.key == pygame.K_q and mods & pygame.KMOD_CTRL:
                        running = False
                    elif ev.key == pygame.K_F11:
                        pygame.display.toggle_fullscreen()
                    elif ev.key == pygame.K_d:
                        debug.cycle()
                    elif ev.key == pygame.K_TAB:
                        manager.toggle_mode()
                        continue
                manager.handle_event(ev)
                if manager.request_windowed:
                    current = pygame.display.get_surface()
                    if current is not None and current.get_flags() & pygame.FULLSCREEN:
                        screen = pygame.display.set_mode((config.W, config.H), pygame.SCALED, vsync=1)
                    manager.request_windowed = False
            if inp.mode == "shadow" and pipeline is not None:
                sensor.update(pipeline)
            inp.update(dt, events)
            manager.update(dt)
            manager.draw(screen, dt)
            debug.draw(screen, ctx.fps, manager.state)
            if inp.mode == "shadow" and sensor.ready:
                # remember what we are projecting so the camera image can be compared against it
                small = pygame.transform.smoothscale(screen, (sensor.SW, sensor.SH))
                sensor.push_rendered(np.ascontiguousarray(pygame.surfarray.array3d(small).swapaxes(0, 1)))
            pygame.display.flip()
            clock.tick(config.FPS)
            fps_n += 1
            if time.perf_counter() - fps_t >= 0.5:
                ctx.fps = fps_n / (time.perf_counter() - fps_t)
                fps_t, fps_n = time.perf_counter(), 0
    except KeyboardInterrupt:
        pass
    except Exception:
        traceback.print_exc()
        with open("spatial_arcade.log", "a") as fh:
            fh.write(traceback.format_exc() + "\n")
        return 1
    finally:
        if pipeline is not None:
            pipeline.stop()
        pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
