"""Global configuration for Spatial Arcade.

Everything tweakable lives here so the rest of the code stays free of magic numbers.
Pixel-based thresholds are expressed for a 1280x720 canvas and scaled by SCALE.
"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- display ---
W, H = 1280, 720            # logical render resolution (16:9). Scaled to the projector.
FPS = 60
TITLE = "SPATIAL ARCADE"
SCALE = W / 1280.0          # recomputed by apply_resolution()


def apply_resolution(w, h):
    """Change the logical resolution (called once from main before anything else)."""
    global W, H, SCALE
    W, H = int(w), int(h)
    SCALE = W / 1280.0


# ----------------------------------------------------------------- colours ---
BG = (6, 6, 18)
CYAN = (0, 235, 255)
PURPLE = (150, 80, 255)
MAGENTA = (255, 45, 200)
YELLOW = (255, 220, 60)
GREEN = (60, 255, 140)
ORANGE = (255, 140, 40)
RED = (255, 70, 80)
WHITE = (240, 245, 255)
GREY = (110, 115, 140)
PLAYER_COLORS = [CYAN, MAGENTA]

# ------------------------------------------------------------------ vision ---
CAMERA_INDEX = 0
CAM_W, CAM_H, CAM_FPS = 640, 480, 30
MAX_HANDS = 2
FAR_MODE = False                # tiled + cropped detection for hands 2-3 m from the camera
FAR_TILE_PX = 448               # search window (px) - a distant hand should fill ~15-25% of it
FAR_TILES_PER_FRAME = 3         # search windows processed per frame (round-robin)
FAR_TRACK_SCALE = 3.4           # tracking crop = hand size x this
CAM_FOURCC = "MJPG"             # needed for 1080p @ 30 fps over USB 2
MIRROR_UNCALIBRATED = True      # selfie-style mirroring until calibration exists
DETECT_CONF = 0.6
TRACK_CONF = 0.5
MODEL_PATH = os.path.join(BASE_DIR, "assets", "models", "hand_landmarker.task")
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
             "hand_landmarker/float16/latest/hand_landmarker.task")
CALIB_PATH = os.path.join(BASE_DIR, "calibration.json")
CALIB_MARGIN = 0.10             # corner targets sit this fraction in from the edges

# ------------------------------------------------- shadow / occlusion sensing ---
SHADOW_W, SHADOW_H = 160, 90    # analysis grid (screen space)
SHADOW_HISTORY = 10             # rendered frames kept to absorb camera+projector latency
SHADOW_T0, SHADOW_T1 = 16.0, 0.10   # detection threshold = T0 + T1 * observed brightness
SHADOW_BODY_KERNEL = 0.11       # fraction of grid width: blobs wider than this are 'body' and are removed
SHADOW_MIN_AREA = 0.0022        # smallest blob (fraction of grid) that counts as a hand
SHADOW_WASH = 40                # faint light added everywhere so dark scenes can still be sensed (0 = off)
SHADOW_CAL_PATH = os.path.join(BASE_DIR, "shadow_cal.npz")

# ---------------------------------------------------------------- gestures ---
PINCH_ON = 0.30                 # thumb-index distance / hand size
PINCH_OFF = 0.45
SWIPE_SPEED = 1100              # px/s at 1280 wide
SLICE_SPEED = 450               # min fingertip speed that counts as a blade
TRACK_LOSS_GRACE = 0.35         # seconds a lost hand is held in place
DWELL_TIME = 1.0                # seconds to hold still over a button to press it
POINTER_RESPONSE = 38.0         # render-rate smoothing (1/s), higher = snappier
ONE_EURO_MINCUTOFF = 1.4
ONE_EURO_BETA = 0.012

# ------------------------------------------------------------------- games ---
GAME_DURATIONS = {
    "fruit_ninja": 60,
    "air_piano": 120,
    "particle_magic": 120,
    "ball_defender": 60,
    "whack_a_mole": 45,
    "reaction_duel": 90,
    "air_pong": 180,
    "tic_tac_toe": None,
    "rhythm_wall": 80,
    "memory_pads": None,
    "butterflies": None,      # art scenes run until you leave
    "neon_pond": None,
    "physics_rain": None,
}
INSTRUCTION_TIME = 10           # seconds before a game auto-starts
RESULT_TIME = 6                 # seconds the result screen shows before returning to menu
PARTICLE_COUNT = 4500           # Particle Magic population (lower on slow PCs)

# ------------------------------------------------------------------- audio ---
AUDIO_ENABLED = True
SAMPLE_RATE = 44100
