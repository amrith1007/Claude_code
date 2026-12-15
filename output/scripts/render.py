"""Render the vertical kinetic-caption edit, styled after the reference clip."""
import json, subprocess, sys, glob, numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

RAW, WORK, MODELS, BROLL, OUT = sys.argv[1:6]
FPS, W, H = 30, 1080, 1920
BAND_Y, BH = 629, 662
T0 = 3.15                    # source time of output frame 0
DUR = 23.47                  # ends right after "...behind you."
N = int(round(DUR * FPS))
TEXT_Y = 0.48 * BH           # caption centre line, in band coordinates
SPEAKER_SHOTS = [(3.15, 22.0), (25.867, 99)]   # source-time ranges where the speaker is on screen
BROLL_END = 7.70             # b-roll strip behind speaker until end of first sentence (source time)

MINT = np.array([90, 228, 216], np.float32)
CREAM = np.array([212, 194, 180], np.float32)
WHITE = np.array([248, 248, 248], np.float32)

# (text, style, start, end) in source seconds. s = small phrase, m = medium, mint/cream/white = huge word
CAPS = [
    ("there is something", "s", 3.28, 3.92),
    ("poetic", "mint", 3.92, 4.48),
    ("about a", "s", 4.48, 4.80),
    ("39-year-old man", "m", 4.80, 6.00),
    ("winning", "s", 6.00, 6.40),
    ("New Artist", "cream", 6.40, 6.96),
    ("of the Year.", "m", 6.96, 7.70),
    ("I don't know where you're at", "s", 7.76, 8.64),
    ("in your life", "s", 8.64, 9.28),
    ("or what you're going through,", "s", 9.28, 10.40),
    ("but I want to tell you to", "s", 10.48, 11.52),
    ("keep", "mint", 11.52, 11.76),
    ("going,", "mint", 11.76, 12.08),
    ("baby.", "cream", 12.08, 12.60),
    ("I want to tell you", "s", 12.64, 13.52),
    ("success", "white", 13.52, 13.92),
    ("is on the other side of it.", "s", 13.92, 15.45),
    ("I want to tell you", "s", 15.52, 16.24),
    ("it's going to be", "s", 16.24, 16.88),
    ("okay.", "mint", 16.88, 17.62),
    ("I want to tell you that", "s", 17.68, 19.04),
    ("windshield", "white", 19.04, 19.76),
    ("is bigger than the", "s", 19.76, 20.40),
    ("rearview", "cream", 20.40, 20.96),
    ("mirror", "cream", 20.96, 21.36),
    ("for a reason.", "s", 21.36, 22.20),
    ("because what's in front of you", "s", 22.24, 23.60),
    ("is so much more", "s", 23.60, 24.80),
    ("important", "mint", 24.80, 25.20),
    ("than what's", "s", 25.20, 25.76),
    ("behind", "white", 25.76, 26.16),
    ("you.", "cream", 26.16, 26.62),
]

F_BOLD = MODELS + "/Poppins-Bold.ttf"
F_XB = MODELS + "/Poppins-ExtraBold.ttf"


def text_mask(text, font_path, size):
    font = ImageFont.truetype(font_path, size)
    l, t, r, b = font.getbbox(text)
    pad = 20
    im = Image.new("L", (r - l + 2 * pad, b - t + 2 * pad), 0)
    ImageDraw.Draw(im).text((pad - l, pad - t), text, font=font, fill=255)
    return np.asarray(im, np.float32) / 255


def build_caption(text, style):
    if style == "s":
        m = text_mask(text, F_BOLD, 50)
    elif style == "m":
        m = text_mask(text, F_XB, 100)
        if m.shape[1] > 980:
            m = text_mask(text, F_XB, int(100 * 980 / m.shape[1]))
    else:
        size = 230
        m = text_mask(text, F_XB, size)
        if m.shape[1] > 960:
            m = text_mask(text, F_XB, int(size * 960 / m.shape[1]))
    return m


# ---------- load analysis ----------
frames = np.load(WORK + "/frames.npy", mmap_mode="r")
alpha = np.load(WORK + "/alpha.npy", mmap_mode="r")
faces = json.load(open(WORK + "/faces.json"))


def on_speaker(src_t):
    return any(a <= src_t < b for a, b in SPEAKER_SHOTS)


# smooth face boxes per shot (median of 9), fill gaps from nearest detection
fb = np.full((len(faces), 4), np.nan)
for i, f in enumerate(faces):
    if f and on_speaker(T0 + i / FPS):
        fb[i] = f[:4]
idx = np.where(~np.isnan(fb[:, 0]))[0]
for i in range(len(fb)):
    if np.isnan(fb[i, 0]) and on_speaker(T0 + i / FPS) and len(idx):
        fb[i] = fb[idx[np.argmin(abs(idx - i))]]
sm = fb.copy()
for i in range(len(fb)):
    win = fb[max(0, i - 4): i + 5]
    win = win[~np.isnan(win[:, 0])]
    if len(win) and on_speaker(T0 + i / FPS):
        sm[i] = np.median(win, 0)

yy, xx = np.mgrid[0:BH, 0:W].astype(np.float32)


def head_mask(i):
    """Person matte restricted to a feathered ellipse around the head."""
    if np.isnan(sm[i, 0]):
        return None
    x1, y1, x2, y2 = sm[i]
    w, h = x2 - x1, y2 - y1
    cx, cy, rx, ry = (x1 + x2) / 2, y1 + 0.42 * h, 0.78 * w, 0.80 * h
    d = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
    ell = np.clip((1.15 - d) / 0.3, 0, 1)
    return ell * (alpha[i].astype(np.float32) / 255)


# ---------- captions: placement + occlusion decision ----------
caps = []
for text, style, s, e in CAPS:
    m = build_caption(text, style)
    fs, fe = int(round((s - T0) * FPS)), int(round((e - T0) * FPS))
    fe = min(fe, N)
    caps.append(dict(text=text, style=style, mask=m, fs=fs, fe=fe, behind=False))

for c in caps:
    if c["style"] == "s":
        continue
    m = c["mask"]
    hh, ww = m.shape
    x0, y0 = int(W / 2 - ww / 2), int(TEXT_Y - hh / 2)
    occ = []
    for i in range(c["fs"], c["fe"], 2):
        hm = head_mask(i)
        if hm is None:
            continue
        occ.append((hm[y0:y0 + hh, x0:x0 + ww] * m).sum() / m.sum())
    frac = float(np.mean(occ)) if occ else 0.0
    c["behind"] = 0.0 < frac < 0.42
    print(f"{c['text']:<18} occluded {frac:.2f} -> {'behind head' if c['behind'] else 'in front'}")

# ---------- b-roll stills (graded variants) ----------
stills = []
for p in sorted(glob.glob(BROLL + "/*.png")):
    stills.append(np.asarray(Image.open(p).convert("RGB"), np.float32))
variants = []
for k, im in enumerate(stills):
    v = im
    if k % 3 == 1:   # punchy black & white
        g = v.mean(2, keepdims=True)
        v = np.clip((g - 128) * 1.35 + 118, 0, 255).repeat(3, 2)
    elif k % 3 == 2:  # 1.4x zoom crop
        z = cv2.resize(v, None, fx=1.4, fy=1.4)
        oy, ox = (z.shape[0] - BH) // 3, (z.shape[1] - W) // 2
        v = z[oy:oy + BH, ox:ox + W]
    else:            # darker, warmer grade
        v = np.clip(v * np.array([1.05, 0.92, 0.85]) * 0.85, 0, 255)
    variants.append(v.astype(np.float32))
order = [0, 6, 3, 9, 1, 7, 4, 10, 2, 8, 5, 11]
variants = [variants[i % len(variants)] for i in order]


def ease_out(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def colour_layer(c, t_rel, shape):
    hh, ww = shape
    st = c["style"]
    if st in ("s", "m", "white"):
        return np.broadcast_to(WHITE, (hh, ww, 3))
    base, acc = (MINT, CREAM) if st == "mint" else (CREAM, MINT)
    pos = -0.35 + 1.7 * t_rel
    xs = np.linspace(0, 1, ww, dtype=np.float32)
    g = np.exp(-((xs - pos) / 0.28) ** 2)[None, :, None]
    return np.broadcast_to(base * (1 - g) + acc * g, (hh, ww, 3))


# ---------- render ----------
enc = subprocess.Popen([
    "ffmpeg", "-v", "error", "-y",
    "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
    "-ss", str(T0), "-t", str(DUR), "-i", RAW,
    "-map", "0:v", "-map", "1:a",
    "-af", f"afade=t=in:d=0.05,afade=t=out:st={DUR - 0.12}:d=0.12,aresample=44100",
    "-ac", "2", "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", OUT], stdin=subprocess.PIPE)

for i in range(N):
    src_t = T0 + i / FPS
    band = frames[i].astype(np.float32)
    a = alpha[i].astype(np.float32)[..., None] / 255

    # intro: b-roll strip revealed behind the cut-out speaker
    if src_t < BROLL_END:
        tb = i / FPS
        sh = int(BH * (0.10 + 0.90 * ease_out(tb / 3.0)))
        y0 = int(np.clip(TEXT_Y - sh / 2, 0, BH - sh))
        img = variants[(i // 3) % len(variants)]
        strip = band.copy()
        strip[y0:y0 + sh] = img[y0:y0 + sh]
        band = strip * (1 - a) + frames[i].astype(np.float32) * a

    hm = head_mask(i) if on_speaker(src_t) else None

    for c in caps:
        if not (c["fs"] <= i < c["fe"]):
            continue
        k = i - c["fs"]
        dur = max(1, c["fe"] - c["fs"])
        sc = 0.86 + 0.14 * ease_out(k / 4)
        op = min(1.0, (k + 1) / 2)
        m = c["mask"]
        if sc < 0.999:
            m = cv2.resize(m, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
        hh, ww = m.shape
        x0, y0 = int(W / 2 - ww / 2), int(TEXT_Y - hh / 2)
        ys, xs = slice(max(0, y0), min(BH, y0 + hh)), slice(max(0, x0), min(W, x0 + ww))
        mm = m[ys.start - y0: ys.stop - y0, xs.start - x0: xs.stop - x0] * op
        if c["style"] == "s":   # soft shadow for the small phrases
            sh_m = cv2.GaussianBlur(mm, (0, 0), 4) * 0.45
            sh_m = np.roll(sh_m, 3, axis=0)
            band[ys, xs] *= (1 - sh_m[..., None])
        if c["behind"] and hm is not None:
            mm = mm * (1 - 0.64 * hm[ys, xs])   # head in front, text ghosted through at ~36%
        col = colour_layer(c, k / dur, mm.shape)
        band[ys, xs] = band[ys, xs] * (1 - mm[..., None]) + col * mm[..., None]

    out = np.zeros((H, W, 3), np.uint8)
    out[BAND_Y:BAND_Y + BH] = np.clip(band, 0, 255).astype(np.uint8)
    enc.stdin.write(out.tobytes())
    if i % 100 == 0:
        print("frame", i, "/", N, flush=True)

enc.stdin.close()
enc.wait()
print("done", OUT)
