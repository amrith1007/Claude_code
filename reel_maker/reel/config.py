"""Paths and fixed layout constants shared by every stage."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.environ.get("REEL_WORK", os.path.join(ROOT, "work"))
FONTS = os.path.join(WORK, "fonts")
MODELS = os.path.join(WORK, "models")
SEG_MODEL = os.path.join(MODELS, "seg2.tflite")
ASR_DIR = os.path.join(MODELS, "parakeet")

FPS = 30
W, H = 1080, 1920            # output canvas
BY, BH = 597, 726            # footage band
CARD = 3.8                   # end card length (s); the song's drop lands on its first frame

# "Work pixels": every source is cropped to its real picture and scaled so the wide-shot
# window is 1071x720, i.e. the geometry v11 was tuned on (a 1280x720 16:9 picture).
WORK_WIDE_H = 720
WORK_WIDE_W = 1072           # even; = 720 * W / BH rounded up
CLOSE_W = 700                # close-up window width in work pixels (zoom ~1.53 over the wide shot)

FFMPEG = os.environ.get("FFMPEG", "ffmpeg")
FFPROBE = os.environ.get("FFPROBE", "ffprobe")


def font_path(weight):
    return os.path.join(FONTS, f"InterDisplay-{weight}.ttf")
