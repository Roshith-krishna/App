"""One-time helper: fetch the MediaPipe hand model (only needed for MediaPipe builds
that no longer bundle it). Run this while you have internet; the game itself never
touches the network."""
import os
import sys
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import config  # noqa: E402

os.makedirs(os.path.dirname(config.MODEL_PATH), exist_ok=True)
print("Downloading", config.MODEL_URL)
urllib.request.urlretrieve(config.MODEL_URL, config.MODEL_PATH)
print("Saved to", config.MODEL_PATH, os.path.getsize(config.MODEL_PATH) // 1024, "KB")
