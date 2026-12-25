# Spatial Arcade

Projection-based gesture games for a tech fest. A projector throws the games on a wall,
a webcam watches your hands (MediaPipe), and you play with bare hands - no touchscreen,
VR or controllers. Eight games, camera-to-projector calibration, mouse simulation for testing.

## Install
```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt                        # pygame, opencv-python, mediapipe, numpy, Panda3D
```
**Hand model (important):** newer MediaPipe wheels (0.10.2x+) no longer bundle the hand model.
Run once while online: `python scripts/download_model.py` (saves `assets/models/hand_landmarker.task`).
Older MediaPipe (<=0.10.14 with `mp.solutions`) needs nothing. After that, **no internet is needed at runtime**.
If the model is missing the app starts in mouse mode and tells you why.

## Launch
```bash
python main.py                 # fullscreen, direct long-range hand tracking
python main.py --windowed      # window for development
python main.py --mouse         # no camera: mouse + keyboard simulation
python main.py --debug         # start with full-screen debug view
python main.py --display 1     # fullscreen on monitor 1 (the projector)
python main.py --camera 1      # pick a camera index  (python main.py --list-cameras)
python main.py --res 1920x1080 # logical render size (default 1280x720, scaled to the projector)
python main.py --game 1        # jump straight into game N (testing)
python tests/smoke_test.py     # headless end-to-end test
python tests/feature_test.py   # butterflies / ramps / note detection / rhythm / memory checks
```

## Controls
| Input | Action |
|---|---|
| Hold fingertip on a tile / button ~1 s, or pinch | select |
| Mouse | Player 1 pointer, left click = pinch |
| Arrow keys (Ctrl = faster), Enter / Right-Shift | Player 2 pointer / pinch (mouse mode) |
| 1-8 / arrows + Enter | pick game in menu |
| P / Esc | pause, R restart, M menu, Space skips instructions |
| D | debug: off -> overlay -> full-screen camera view |
| C | calibration, Tab = switch camera/mouse mode, F11 fullscreen, Ctrl+Q quit |
| 1-3 (Particle Magic) | attract / repel / swirl |

Players: first hand seen on the left half of the wall = P1 (cyan), right half = P2 (magenta);
slots then follow each hand. A hand lost for <0.35 s is held in place (dimmed).

## Long-range hand tracking

Direct camera tracking is the default. It follows the index fingertip and maps it onto the wall after four-point calibration. Shadow sensing remains available with `python main.py --mode shadow` when hand landmarks are difficult to see.

`python main.py --debug --calibrate` starts the camera view and calibration. Press D to cycle debug views. Calibrate with the hand at the wall and keep the camera fixed. The default requests 1920x1080 and searches overlapping crops. Actual resolution depends on the camera and driver. A hand must occupy enough sharp, well-lit pixels for the model to recognize it.

Use `--cam-res 1280x720` if 1080p is slow or unsupported. Use `--near` for standard full-frame tracking at 640x480. The long-range mode can also be selected explicitly with `--far`.

Position the camera so the projected wall fills as much of its image as possible. A narrower lens or optical zoom can help. Check focus at the wall and add even light on the hand. Digital enlargement cannot recover missing detail. Tune `FAR_TILE_PX` and `FAR_TILES_PER_FRAME` in `config.py` if needed. Test the crop logic with `python tests/far_test.py`.

## Projector setup
1. Extend the desktop to the projector, run `python main.py --display 1` (or drag with `--windowed` then F11).
2. Set projector resolution to 16:9 (1080p/720p); disable keystone distortion or calibrate after setting it.
3. Mount the webcam near the projector looking at the same wall; the whole projected area must be visible.
4. Dim the room slightly (skin must stay visible to the camera), then press **C** and touch the 4 targets
   (hold still until the ring fills; operators can press Space). Test the cursor, then SAVE.
   Calibration is stored in `calibration.json`; delete it to reset. Re-run after moving camera or projector.

## Camera troubleshooting
* `python main.py --list-cameras` shows usable indices; pass `--camera N`.
* Black/missing feed: close other apps using the webcam; on Linux add yourself to the `video` group.
* Laggy: lower `PARTICLE_COUNT`/`--res` in config, ensure good light, use USB 3 port; check detect ms in debug (D).
* Cursor mirrored/offset: recalibrate (C). Uncalibrated mode mirrors like a selfie camera (`--no-mirror` to disable).
* Jittery: tune `ONE_EURO_MINCUTOFF` (lower = smoother) in `config.py`.
* Camera unplugged: the vision thread reconnects automatically; the game keeps running.

## Interactive animations (menu: ANIMATIONS button or key L)
* **Butterflies** - hold an OPEN hand still and up to 10 butterflies land on it; wave and they scatter; pinch releases all.
* **Neon Pond** - glowing koi; fingers make ripples, pinch drops food, slow hands attract fish, fast hands scare them.
* **Physics Rain** - balls bounce off hands, ramps you draw (pinch + drag, they fade after 12 s) and bright **yellow sticky notes**
  stuck on the wall (camera detection, toggle with N; keep yellow/orange out of other projected content, use a dark wall image).


## Games
Single: Fruit Ninja, Air Piano (13 keys, multi-finger, guided melodies), Particle Magic (4500 particles), Ball Defender.
Rhythm Wall (6 lanes, every hit plays a melody note, 1-2 players), Memory Pads (Simon-style, 1-2 players).
Two player: Air Pong (CPU fills in for a missing player), Tic-Tac-Toe (pinch/dwell), Whack-a-Mole (1-2 players, reaction times), Reaction Duel (split wall, decoys).

## Layout
`vision/` camera, MediaPipe tracker, threaded pipeline, gestures (One-Euro smoothing, pinch, swipe, dwell), homography calibration.
`engine/` input manager (hands/mouse -> Pointer), game manager (state machine), renderer, audio (synthesised offline), effects.
`games/` one file per game on `games/base.py`. `ui/` menu, HUD, calibration, debug view. Add a game: subclass `Game`, register in `engine/game_manager.py`.

## Presentation operation

Use the menu to select games or live scenes. L switches sections, C opens calibration,
D cycles the debug views, and F11 toggles fullscreen. Tab cycles available input modes.
The interface uses a charcoal background, restrained teal selection accents, and
consistent typography. Concert LED Wall offers Arctic, Amber, Jade, and Violet stage
looks with keys 1 through 4.

### Shadow sensing

Choose Shadow input and press C. Keep the projected area clear during the automatic
black, corner, white, and grey sequence. Confirm the verification view with Enter
when the hand mask aligns with your hand. Recalibrate after moving the camera or
projector or changing exposure or room lighting. If contrast is low, adjust camera
exposure and projector alignment before retrying. Press D to inspect the warped
camera image, expected projection, difference, and hand mask. Shadow mode requires
the camera to see the entire projected area and sufficient projected light.
