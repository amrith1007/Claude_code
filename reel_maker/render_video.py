"""Render the video track of a vertical speech reel (no audio; see mix_audio.py).

Layout: 1080x1920 black canvas, footage band 1080x726 at y=597.
Cuts:   wide letterboxed shot -> head-tracked punch-in close-up -> logo end card.
B-roll: optional stock clips (BROLL list) cut in over chosen lines, same framing and grade.
Look:   per-shot levels, then a cinematic grade on the footage only (teal shadows, warm
        highlights, S-curve, matte blacks, vignette, fine grain); luminance-only sharpening.
Text:   every caption style is centred on one line (CAP_Y), aligned on cap height.
Font:   Inter Display (ExtraBold for phrases, Black for big words).
Glitch: optional RGB-split/slice bursts at cuts (GLITCH_ON, off by default).
Captions (per-clip list in CAPS):
  phrase - words appear one by one at their spoken timestamps
  track  - whole phrase, letters close in from wide spacing with a blur
  big    - giant word behind the speaker (fill hidden by the person mask,
           outline drawn over the person)
  tex    - giant word drawn as a negative (inverts the picture inside the letters)

Usage: python render_video.py [output.mp4]      (work folder: $REEL_WORK or ./work)
"""
import json, os, subprocess, sys, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import mediapipe as mp
from mediapipe.tasks.python import vision, BaseOptions

D = os.environ.get("REEL_WORK", os.path.join(os.path.dirname(os.path.abspath(__file__)), "work"))
SRC = f"{D}/raw/clean30.mp4"          # cropped, 30 fps copy of the raw clip (prepare.sh)
OUT = sys.argv[1] if len(sys.argv) > 1 else f"{D}/out/video_only.mp4"
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
FPS = 30
W, H = 1080, 1920
BY, BH = 597, 726                 # footage band
S0, S1, SCUT = 0.62, 15.95, 10.40  # source in / out / wide->close cut
CARD = 3.8
NSRC = int(round((S1 - S0) * FPS))
NCARD = int(round(CARD * FPS))
FONT = {k: f"{D}/fonts/InterDisplay-{k}.ttf" for k in ["Black", "ExtraBold", "Bold", "Light"]}

def ease(x):  # easeOutCubic
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3

# ---------------- captions (source times, from words.json) ----------------
words = json.load(open(f"{D}/raw/words.json"))
def W_(a, b):  # word timings for source range
    return [w for w in words if a - 0.01 <= w["s"] < b]

CAPS = [
    dict(kind="phrase", text="To be successful", a=0.80, b=2.44),
    dict(kind="phrase", text="at anything,", a=2.48, b=3.72),
    dict(kind="track", text="the truth is", a=3.76, b=4.76),
    dict(kind="phrase", text="you don't have to be", a=4.80, b=6.12),
    dict(kind="big", text="special.", a=6.16, b=7.24),
    dict(kind="phrase", text="You just have to be", a=7.28, b=8.52),
    dict(kind="track", text="what most people aren't.", a=8.56, b=10.40),
    dict(kind="big", text="Consistent,", a=10.48, b=11.72),
    dict(kind="big", text="determined,", a=11.76, b=12.76),
    dict(kind="phrase", text="and willing to work for it.", a=12.80, b=14.58),
    dict(kind="tex", text="no", a=14.64, b=14.94),
    dict(kind="tex", text="SHORTCUTS.", a=14.96, b=S1 + 0.1),
]

# ---------------- text helpers ----------------
_fc = {}
def font(name, size):
    k = (name, size)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(FONT[name], size)
    return _fc[k]

def line_width(f, text, track):
    return sum(f.getlength(c) for c in text) + track * (len(text) - 1)

def draw_line(draw, f, text, x, y, track, fill=255, stroke=0):
    for c in text:
        draw.text((x, y), c, font=f, fill=fill, stroke_width=stroke, stroke_fill=fill)
        x += f.getlength(c) + track

def capc(f):  # vertical centre of capital letters relative to the draw origin
    bb = f.getbbox("H")
    return (bb[1] + bb[3]) / 2

def wrap(f, text, maxw, track):
    lines, cur = [], ""
    for wd in text.split():
        t = (cur + " " + wd).strip()
        if line_width(f, t, track) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur); cur = wd
    lines.append(cur)
    return lines

# phrase caption: returns list of (alpha_image, reveal_time) per word, laid out centered
PH_SIZE, PH_TRACK, PH_LH = 74, -3, 0.98
def layout_phrase(cap, cy):
    f = font("ExtraBold", PH_SIZE)
    lines = wrap(f, cap["text"], 940, PH_TRACK)
    lh = PH_SIZE * PH_LH
    top = cy - capc(f) - (len(lines) - 1) * lh / 2
    tw = W_(cap["a"], cap["b"])
    times = [w["s"] for w in tw]
    items, wi = [], 0
    space = f.getlength(" ") + PH_TRACK
    for li, ln in enumerate(lines):
        x = (W - line_width(f, ln, PH_TRACK)) / 2
        y = top + li * lh
        for wd in ln.split():
            im = Image.new("L", (W, H), 0)
            draw_line(ImageDraw.Draw(im), f, wd, x, y, PH_TRACK)
            t = times[wi] if wi < len(times) else cap["a"]
            items.append((np.asarray(im, np.float32) / 255, t))
            x += line_width(f, wd, PH_TRACK) + space
            wi += 1
    return items

def render_track(cap, cy, prog):
    f = font("ExtraBold", PH_SIZE)
    extra = 0.55 * PH_SIZE * (1 - ease(prog))
    track = PH_TRACK + extra
    lines = wrap(f, cap["text"], 940, PH_TRACK)
    lh = PH_SIZE * PH_LH
    top = cy - capc(f) - (len(lines) - 1) * lh / 2
    im = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(im)
    for li, ln in enumerate(lines):
        x = (W - line_width(f, ln, track)) / 2
        draw_line(dr, f, ln, x, top + li * lh, track)
    a = np.asarray(im, np.float32) / 255
    return a

def big_layers(text, cy, maxw=1000):
    size = 400
    f = font("Black", size)
    while line_width(f, text, -0.04 * size) > maxw:
        size -= 4; f = font("Black", size)
    track = -0.04 * size
    asc, desc = f.getmetrics()
    x = (W - line_width(f, text, track)) / 2
    y = cy - capc(f)
    fill = Image.new("L", (W, H), 0); draw_line(ImageDraw.Draw(fill), f, text, x, y, track)
    fat = Image.new("L", (W, H), 0); draw_line(ImageDraw.Draw(fat), f, text, x, y, track, stroke=3)
    thin = fill.filter(ImageFilter.MinFilter(3))
    fa = np.asarray(fill, np.float32) / 255
    outline = np.clip(np.asarray(fat, np.float32) / 255 - np.asarray(thin, np.float32) / 255, 0, 1)
    return fa, outline

def make_texture(w, h, seed=7):
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), np.float32)
    for oct_, amp in [(6, 1.0), (12, .5), (24, .25), (48, .14), (96, .08)]:
        g = rng.random((oct_ * h // w + 2, oct_ + 2)).astype(np.float32)
        im = Image.fromarray((g * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
        acc += amp * np.asarray(im, np.float32) / 255
    acc = (acc - acc.min()) / (acc.max() - acc.min())
    caust = np.abs(np.sin(acc * 14.0)) ** 0.35          # water-like ridges
    v = np.clip(0.55 * acc + 0.45 * (1 - caust), 0, 1)
    deep = np.array([70, 140, 190], np.float32); light = np.array([235, 248, 255], np.float32)
    tex = deep[None, None] * (1 - v[..., None]) + light[None, None] * v[..., None]
    return tex
TEX = make_texture(W, H)

def tex_alpha(text, cy):
    size = 300
    f = font("Black", size)
    while line_width(f, text, -0.03 * size) > 980:
        size -= 4; f = font("Black", size)
    asc, _ = f.getmetrics()
    track = -0.03 * size
    im = Image.new("L", (W, H), 0)
    draw_line(ImageDraw.Draw(im), f, text, (W - line_width(f, text, track)) / 2, cy - capc(f), track)
    return im

# ---------------- pass 1: decode + segment ----------------
print("decoding + segmenting", flush=True)
seg = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
    base_options=BaseOptions(model_asset_path=f"{D}/models/seg2.tflite"),
    running_mode=vision.RunningMode.IMAGE, output_confidence_masks=True))
dec = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{S0}", "-i", SRC, "-frames:v", str(NSRC),
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
frames, masks = [], []
prev = None
for i in range(NSRC):
    buf = dec.stdout.read(1280 * 720 * 3)
    if len(buf) < 1280 * 720 * 3: break
    fr = np.frombuffer(buf, np.uint8).reshape(720, 1280, 3)
    r = seg.segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(fr)))
    m = 1.0 - np.squeeze(r.confidence_masks[0].numpy_view()).astype(np.float32)
    m = np.clip((m - 0.35) / 0.3, 0, 1)
    prev = m if prev is None else 0.55 * m + 0.45 * prev
    frames.append(fr); masks.append(prev.copy())
dec.wait()
N = len(frames)
print("frames", N, flush=True)

# head tracking for close-up: x-centroid of mask in top rows
hx = np.array([((m[30:260] > .5).mean(0) * np.arange(1280)).sum() / max((m[30:260] > .5).mean(0).sum(), 1) for m in masks])
k = np.exp(-0.5 * (np.arange(-60, 61) / 22.0) ** 2); k /= k.sum()
hx_s = np.convolve(np.pad(hx, 60, mode="edge"), k, mode="valid")

CW, CH, CY0 = 700, int(round(700 * BH / W)), 0

# ---------------- B-roll: (source start, source end, clip file, clip in-point) ----------------
BROLL = [
    (8.52, 10.44, "broll/3630.mp4", 4.0),     # "what most people aren't."  crowd crossing
    (10.44, 11.72, "broll/16346.mp4", 19.82), # "Consistent,"  alarm flips 5:59 -> 6:00 (flip at 20.2s)
    (11.72, 12.76, "broll/52101.mp4", 3.0),   # "determined,"  boxer
    (12.76, 14.58, "broll/20106.mp4", 4.4),   # "and willing to work for it."  sweat
]
broll_frames = {}
print("loading b-roll", flush=True)
for a, b, f, cin in BROLL:
    n = int(round((b - a) * FPS)) + 2
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(cin), "-i", f"{D}/{f}", "-frames:v", str(n),
                          "-vf", f"fps={FPS},scale={W}:{BH}:force_original_aspect_ratio=increase,crop={W}:{BH}",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, BH, W, 3)
    ms, prevb = [], None
    for x in fr:
        r = seg.segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(x)))
        m = np.clip(((1.0 - np.squeeze(r.confidence_masks[0].numpy_view()).astype(np.float32)) - 0.35) / 0.3, 0, 1)
        prevb = m if prevb is None else 0.55 * m + 0.45 * prevb
        ms.append(prevb.copy())
    broll_frames[a] = (fr, ms)

def broll_at(t):
    for a, b, f, cin in BROLL:
        if a <= t < b:
            fr, ms = broll_frames[a]
            k = min(int(round((t - a) * FPS)), len(fr) - 1)
            return fr[k], ms[k]
    return None
# ---- cinematic grade (footage only) ----
_GY, _GX = np.mgrid[0:BH, 0:W].astype(np.float32)
_R2 = ((_GX - W / 2) / (W / 2)) ** 2 + ((_GY - BH * 0.45) / (BH * 0.62)) ** 2
VIGNETTE = (1 - 0.30 * np.clip(_R2, 0, 1.6) ** 1.3)[..., None].astype(np.float32)
_grng = np.random.default_rng(3)
_levels = {}
def shot_levels(key, x):
    """Black/white point per shot (measured once on its first frame), blended 60% toward full range."""
    if key not in _levels:
        L = 0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2]
        lo, hi = np.percentile(L, 1.0), np.percentile(L, 99.6)
        lo = 0.6 * lo; hi = 1 - 0.4 * (1 - hi)
        _levels[key] = (lo, max(hi, lo + 0.3))
    lo, hi = _levels[key]
    return np.clip((x - lo) / (hi - lo), 0, 1)

def grade(img, key="shot"):
    x = img / 255.0
    x = shot_levels(key, x)
    L = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
    # tame the saturated red jacket a little, overall slight desat
    sat = 0.86
    x = L + (x - L) * sat
    redness = np.clip((x[..., 0:1] - np.maximum(x[..., 1:2], x[..., 2:3])) * 2.2, 0, 1)
    x = x - redness * (x - L) * 0.18
    # filmic S-curve
    s = x * x * (3 - 2 * x)
    x = x + (s - x) * 0.55
    # split tone: teal shadows, warm highlights
    L = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
    sh = (1 - L) ** 2; hi = L ** 2
    x = x + sh * np.array([-0.055, 0.010, 0.050], np.float32) + hi * np.array([0.050, 0.015, -0.045], np.float32)
    # matte blacks, soft highlight roll-off
    x = 0.035 + x * 0.94
    x = x * VIGNETTE
    # fine film grain (luma)
    x = x + _grng.normal(0, 0.005, x.shape[:2]).astype(np.float32)[..., None]
    return np.clip(x * 255.0, 0, 255)

def sharpen(a, radius, amount):
    """Unsharp mask on luminance only (no colour fringes). a: HxWx3 float 0..255."""
    L = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    Lb = np.asarray(Image.fromarray(np.clip(L, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius)), np.float32)
    d = L - Lb
    d = np.sign(d) * np.maximum(np.abs(d) - 1.5, 0)            # small threshold: don't sharpen noise
    return np.clip(a + amount * d[..., None], 0, 255)

def band(i, t):
    br = broll_at(t)
    if br is not None:
        mk = Image.fromarray((br[1] * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5))
        key = [a for a, b, f, c in BROLL if a <= t < b][0]
        return grade(sharpen(br[0].astype(np.float32), 1.2, 0.45), key), np.asarray(mk, np.float32) / 255
    fr, m = frames[i], masks[i]
    if t < SCUT:
        img = Image.fromarray(fr).resize((1291, BH), Image.LANCZOS).crop((105, 0, 1185, BH))
        mk = Image.fromarray((m * 255).astype(np.uint8)).resize((1291, BH), Image.BILINEAR).crop((105, 0, 1185, BH))
    else:
        cx = int(np.clip(hx_s[i] + 10, CW / 2, 1280 - CW / 2))
        box = (cx - CW // 2, CY0, cx - CW // 2 + CW, CY0 + CH)
        img = Image.fromarray(fr).crop(box).resize((W, BH), Image.LANCZOS)
        mk = Image.fromarray((m * 255).astype(np.uint8)).crop(box).resize((W, BH), Image.BILINEAR)
    mk = mk.filter(ImageFilter.GaussianBlur(1.5))
    if t < SCUT:
        a = sharpen(np.asarray(img, np.float32), 1.4, 0.9)
        return grade(a, "wide"), np.asarray(mk, np.float32) / 255
    a = sharpen(np.asarray(img, np.float32), 2.0, 1.25)
    return grade(a, "close"), np.asarray(mk, np.float32) / 255

# ---------------- pass 2: compose ----------------
CAP_Y = BY + 470                       # ONE text level for every caption style (lower part of the band)
phrase_cache = {}
big_cache = {}
tex_cache = {}
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "14", "-tune", "film",
                        "-pix_fmt", "yuv420p", OUT], stdin=subprocess.PIPE)
white = np.array([255, 255, 255], np.float32)

# ---------------- glitch bursts ----------------
GLITCH_AT = [6.16] + [a for a, b, f, c in BROLL] + [BROLL[-1][1]]   # "special." + every cut (source times)
ENV = [0.55, 1.0, 0.75, 0.45, 0.2]                                  # per-frame strength, starts 1 frame early

GLITCH_ON = False

def glitch_strength(t):
    if not GLITCH_ON: return 0.0
    for g in GLITCH_AT:
        k = int(round((t - g) * FPS)) + 1
        if 0 <= k < len(ENV): return ENV[k]
    return 0.0

def glitch(img, s, seed):
    """img: HxWx3 float. RGB split, displaced horizontal slices, scanlines, flash."""
    rng = np.random.default_rng(seed)
    h, w = img.shape[:2]
    out = img.copy()
    dx = int(round(22 * s))
    out[..., 0] = np.roll(img[..., 0], dx, axis=1)
    out[..., 2] = np.roll(img[..., 2], -dx, axis=1)
    for _ in range(int(3 + 9 * s)):
        y0 = int(rng.integers(0, h - 10)); hh = int(rng.integers(6, max(8, int(70 * s))))
        sh = int(rng.integers(-int(120 * s) - 1, int(120 * s) + 1))
        out[y0:y0 + hh] = np.roll(out[y0:y0 + hh], sh, axis=1)
        if rng.random() < 0.3 * s:                                   # occasional tinted slice
            out[y0:y0 + hh] = out[y0:y0 + hh] * np.array([0.6, 1.1, 1.25], np.float32)
    out[::3] *= 1 - 0.18 * s                                         # scanlines
    out += 18 * s                                                    # flash
    return np.clip(out, 0, 255)

def over(canvas, alpha, color):
    a = alpha[..., None]
    canvas *= (1 - a)
    canvas += a * color
    return canvas

for i in range(N):
    t = S0 + i / FPS
    canvas = np.zeros((H, W, 3), np.float32)
    bimg, bmask = band(i, t)
    canvas[BY:BY + BH] = bimg
    pmask = np.zeros((H, W), np.float32); pmask[BY:BY + BH] = bmask
    for ci, cap in enumerate(CAPS):
        if not (cap["a"] - 0.02 <= t < cap["b"] + 0.10): continue
        out_fade = 1 - np.clip((t - cap["b"]) / 0.10, 0, 1)
        if cap["kind"] == "phrase":
            if ci not in phrase_cache: phrase_cache[ci] = layout_phrase(cap, CAP_Y)
            acc = np.zeros((H, W), np.float32)
            for al, ts in phrase_cache[ci]:
                p = ease((t - ts + 0.02) / 0.12)
                if p <= 0: continue
                shift = int(round(14 * (1 - p)))
                a2 = np.roll(al, shift, axis=0) if shift else al
                acc = np.maximum(acc, a2 * p)
            acc *= out_fade
            sh = np.asarray(Image.fromarray((acc * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(8)), np.float32) / 255
            canvas = over(canvas, np.roll(sh, 4, 0) * 0.35, np.zeros(3, np.float32))
            canvas = over(canvas, acc, white)
        elif cap["kind"] == "track":
            prog = (t - cap["a"]) / 0.45
            a = render_track(cap, CAP_Y, prog) * ease((t - cap["a"]) / 0.18) * out_fade
            if prog < 1:
                a = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(4 * (1 - ease(prog)))), np.float32) / 255
            sh = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(8)), np.float32) / 255
            canvas = over(canvas, np.roll(sh, 4, 0) * 0.35, np.zeros(3, np.float32))
            canvas = over(canvas, a, white)
        elif cap["kind"] == "big":
            cy = CAP_Y
            if ci not in big_cache: big_cache[ci] = big_layers(cap["text"], cy)
            fa, ol = big_cache[ci]
            p = ease((t - cap["a"]) / 0.22)
            sc = 1.12 - 0.12 * p
            drift = -18 * (t - cap["a"]) / max(cap["b"] - cap["a"], .1)
            def tf(x):
                im = Image.fromarray((x * 255).astype(np.uint8))
                im = im.transform((W, H), Image.AFFINE, (1 / sc, 0, W / 2 - W / 2 / sc - drift, 0, 1 / sc, cy - cy / sc), Image.BILINEAR)
                return np.asarray(im, np.float32) / 255
            o = min(1, (t - cap["a"] + 0.02) / 0.12) * out_fade
            fa2, ol2 = tf(fa), tf(ol)
            alpha = (fa2 * (1 - pmask) + ol2 * pmask) * o
            canvas = over(canvas, alpha, white)
        elif cap["kind"] == "tex":
            if ci not in tex_cache: tex_cache[ci] = tex_alpha(cap["text"], CAP_Y)
            im = tex_cache[ci]
            p = ease((t - cap["a"]) / 0.15)
            if p < 1: im = im.filter(ImageFilter.GaussianBlur(10 * (1 - p)))
            a = np.asarray(im, np.float32) / 255 * min(1, p * 1.3) * out_fade
            canvas = canvas * (1 - a[..., None]) + (255.0 - canvas) * a[..., None]   # negative / invert
    gs = glitch_strength(t)
    if gs > 0:
        canvas[BY:BY + BH] = glitch(canvas[BY:BY + BH], gs, i)
    enc.stdin.write(np.clip(canvas, 0, 255).astype(np.uint8).tobytes())
    if i % 60 == 0: print("frame", i, flush=True)

# ---------------- end card ----------------
card = Image.open(f"{D}/logo.png").convert("RGB").resize((W, H), Image.LANCZOS)
# small punch on the drop: 1.06 -> 1.0 over ~0.3s, centred on the logo
LCX, LCY = W / 2, 880
for k in range(NCARD):
    sc = 1 + 0.06 * (1 - ease(k / 9))
    im = card if sc <= 1.0005 else card.transform((W, H), Image.AFFINE,
        (1 / sc, 0, LCX - LCX / sc, 0, 1 / sc, LCY - LCY / sc), Image.BICUBIC, fillcolor=(255, 255, 255))
    fr_ = np.asarray(im, np.float32)
    if GLITCH_ON and k < len(ENV) - 1:
        fr_ = glitch(fr_, ENV[k + 1], 9000 + k)
    enc.stdin.write(np.clip(fr_, 0, 255).astype(np.uint8).tobytes())
enc.stdin.close(); enc.wait()
print("video done", N, "+", NCARD, flush=True)
