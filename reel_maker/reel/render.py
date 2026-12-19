"""Render the video track of a vertical speech reel (no audio; see music.mix).

Layout: 1080x1920 black canvas, footage band 1080x726 at y=597.
Cuts:   wide letterboxed shot -> head-tracked punch-in close-up -> end card (logo or white).
B-roll: optional stock clips cut in over chosen lines, same framing and grade.
Look:   per-shot levels, then a cinematic grade on the footage only (teal shadows, warm
        highlights, S-curve, matte blacks, vignette, fine grain); luminance-only sharpening.
Text:   every caption style is centred on one line (CAP_Y), aligned on cap height.
Font:   Inter Display (ExtraBold for phrases, Black for big words).
Glitch: optional RGB-split/slice bursts at cuts (plan["glitch"], off by default).
Captions (plan["caps"]):
  phrase - words appear one by one at their spoken timestamps
  track  - whole phrase, letters close in from wide spacing with a blur
  big    - giant word behind the speaker (fill hidden by the person mask,
           outline drawn over the person)
  tex    - giant word drawn as a negative (inverts the picture inside the letters)

Everything clip-specific comes from the plan (see pipeline.py); the look is the approved v11 one.
The source is the normalised clip (media.normalize), so the numbers below are in "work pixels".
"""
import subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from . import config
from .config import W, H, BY, BH, FPS
from .media import decode_frames
from .segment import person_mask, Smoother

CAP_Y = BY + 470                       # ONE text level for every caption style (lower part of the band)


def ease(x):  # easeOutCubic
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


# ---------------- text helpers ----------------
_fc = {}
def font(name, size):
    k = (name, size)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(config.font_path(name), size)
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
    times = cap.get("t") or []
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
    x = (W - line_width(f, text, track)) / 2
    y = cy - capc(f)
    fill = Image.new("L", (W, H), 0); draw_line(ImageDraw.Draw(fill), f, text, x, y, track)
    fat = Image.new("L", (W, H), 0); draw_line(ImageDraw.Draw(fat), f, text, x, y, track, stroke=3)
    thin = fill.filter(ImageFilter.MinFilter(3))
    fa = np.asarray(fill, np.float32) / 255
    outline = np.clip(np.asarray(fat, np.float32) / 255 - np.asarray(thin, np.float32) / 255, 0, 1)
    return fa, outline


def tex_alpha(text, cy):
    size = 300
    f = font("Black", size)
    while line_width(f, text, -0.03 * size) > 980:
        size -= 4; f = font("Black", size)
    track = -0.03 * size
    im = Image.new("L", (W, H), 0)
    draw_line(ImageDraw.Draw(im), f, text, (W - line_width(f, text, track)) / 2, cy - capc(f), track)
    return im


# ---- cinematic grade (footage only) ----
_GY, _GX = np.mgrid[0:BH, 0:W].astype(np.float32)
_R2 = ((_GX - W / 2) / (W / 2)) ** 2 + ((_GY - BH * 0.45) / (BH * 0.62)) ** 2
VIGNETTE = (1 - 0.30 * np.clip(_R2, 0, 1.6) ** 1.3)[..., None].astype(np.float32)


class Grader:
    def __init__(self):
        self.rng = np.random.default_rng(3)
        self.levels = {}

    def shot_levels(self, key, x):
        """Black/white point per shot (measured once on its first frame), blended 60% toward full range."""
        if key not in self.levels:
            L = 0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2]
            lo, hi = np.percentile(L, 1.0), np.percentile(L, 99.6)
            lo = 0.6 * lo; hi = 1 - 0.4 * (1 - hi)
            self.levels[key] = (lo, max(hi, lo + 0.3))
        lo, hi = self.levels[key]
        return np.clip((x - lo) / (hi - lo), 0, 1)

    def __call__(self, img, key="shot"):
        x = img / 255.0
        x = self.shot_levels(key, x)
        L = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
        # tame saturated reds a little, overall slight desat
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
        x = x + self.rng.normal(0, 0.005, x.shape[:2]).astype(np.float32)[..., None]
        return np.clip(x * 255.0, 0, 255)


def sharpen(a, radius, amount):
    """Unsharp mask on luminance only (no colour fringes). a: HxWx3 float 0..255."""
    L = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    Lb = np.asarray(Image.fromarray(np.clip(L, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius)), np.float32)
    d = L - Lb
    d = np.sign(d) * np.maximum(np.abs(d) - 1.5, 0)            # small threshold: don't sharpen noise
    return np.clip(a + amount * d[..., None], 0, 255)


# ---------------- glitch bursts ----------------
ENV = [0.55, 1.0, 0.75, 0.45, 0.2]                                  # per-frame strength, starts 1 frame early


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


# ---------------- framing ----------------
CW = config.CLOSE_W
CH = int(round(CW * BH / W))
HEAD_ROWS = 230                        # v11 tracked the head in rows 30..260 of a 720 px picture


def analyse_framing(src, size, s0, nsrc, progress=None):
    """Pass 1: person masks -> smoothed head x per frame, head top, wide/close windows."""
    ww, wh = size
    sm = Smoother()
    small, tops = [], []                                # masks at half resolution (memory), head tops
    for i, fr in enumerate(decode_frames(src, size, s0, nsrc)):
        pm = sm(person_mask(fr)) > .5
        rows = np.nonzero(pm.mean(1) > 0.02)[0]
        tops.append(rows[0] if len(rows) else np.nan)
        small.append(pm[::2, ::2])
        if progress and i % 15 == 0: progress(i / max(nsrc, 1))
    n = len(small)
    tops = np.array(tops, np.float64)
    top = float(np.median(tops[~np.isnan(tops)])) if (~np.isnan(tops)).any() else 30.0
    r0 = int(max(top, 0)) // 2; r1 = min(int(max(top, 0)) + HEAD_ROWS, wh) // 2
    xs = []
    for pm in small:
        col = pm[r0:r1].mean(0)
        xs.append(2 * (col * np.arange(len(col))).sum() / col.sum() if col.sum() > 0.25 else np.nan)
    xs = np.array(xs, np.float64)
    if n == 0: raise RuntimeError("could not decode the soundbite from the video")
    good = ~np.isnan(xs)
    xs = np.interp(np.arange(n), np.nonzero(good)[0], xs[good]) if good.any() else np.full(n, ww / 2)
    k = np.exp(-0.5 * (np.arange(-60, 61) / 22.0) ** 2); k /= k.sum()
    hx_s = np.convolve(np.pad(xs, 60, mode="edge"), k, mode="valid")

    # wide shot: fill the band; landscape crops the sides (centred unless that cuts the speaker),
    # portrait crops top/bottom with the head near the top of the band.
    if ww / wh >= W / BH:
        scale = BH / wh
        sw, sh = int(round(ww * scale)), BH
        ox = int((sw - W) / 2)
        med = float(np.median(xs)) * scale
        if not (ox + 0.25 * W <= med <= ox + 0.75 * W):
            ox = int(np.clip(med - W / 2, 0, sw - W))
        oy = 0
    else:
        scale = W / ww
        sw, sh = W, int(round(wh * scale))
        ox = 0
        oy = int(np.clip(top * scale - 0.08 * BH, 0, sh - BH))
    wide = dict(scale_to=(sw, sh), box=(ox, oy, ox + W, oy + BH))
    win_top, win_h = oy / scale, BH / scale                       # wide window, in work pixels
    cy0 = int(np.clip(top - 0.08 * CH, win_top, max(win_top, win_top + win_h - CH)))
    cy0 = int(np.clip(cy0, 0, wh - CH))
    return dict(hx=hx_s, top=top, wide=wide, close_y=cy0, n=n)


# ---------------- B-roll ----------------
def load_broll(broll, progress=None):
    out = {}
    for a, b, f, cin in broll:
        n = int(round((b - a) * FPS)) + 2
        # fps filter resamples by timestamps, so 25 / 23.976 / 60 fps clips play at true speed
        raw = subprocess.run([config.FFMPEG, "-v", "error", "-ss", str(cin), "-i", f, "-frames:v", str(n),
                              "-vf", f"fps={FPS},scale={W}:{BH}:force_original_aspect_ratio=increase,crop={W}:{BH}",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        fr = np.frombuffer(raw, np.uint8).reshape(-1, BH, W, 3)
        sm = Smoother()
        ms = [sm(person_mask(x)).astype(np.float16) for x in fr]
        out[a] = (fr, ms)
    return out


# ---------------- end card ----------------
def load_card(logo_path):
    """1080x1920 card and the point the drop zoom is centred on (centre of the logo's content)."""
    if not logo_path:
        return Image.new("RGB", (W, H), (255, 255, 255)), (W / 2, H / 2)
    im = Image.open(logo_path)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA"); bg = Image.new("RGBA", im.size, (255, 255, 255, 255)); bg.alpha_composite(im); im = bg
    im = im.convert("RGB")
    a = np.asarray(im, np.int16)
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    bgc = tuple(int(v) for v in np.median(border, 0))
    if abs(im.width / im.height - W / H) < 0.02:
        card = im.resize((W, H), Image.LANCZOS)
    else:                                                          # fit inside, pad with its own background
        s = min(W / im.width, H / im.height)
        r = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
        card = Image.new("RGB", (W, H), bgc); card.paste(r, ((W - r.width) // 2, (H - r.height) // 2))
    c = np.asarray(card, np.int16)
    ys, xs = np.nonzero(np.abs(c - np.array(bgc)).max(2) > 30)
    centre = ((xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2) if len(xs) else (W / 2, H / 2)
    return card, centre


# ---------------- main ----------------
def render(plan, out_path, progress=None, log=print):
    """plan: dict with src, size, s0, s1, scut, caps, broll, logo, card, glitch (see pipeline)."""
    src, size = plan["src"], tuple(plan["size"])
    s0, s1, scut = plan["s0"], plan["s1"], plan["scut"]
    caps, broll = plan["caps"], [tuple(b) for b in plan.get("broll", [])]
    nsrc = int(round((s1 - s0) * FPS))
    ncard = int(round(plan.get("card", config.CARD) * FPS))
    P = progress or (lambda f, msg=None: None)

    log("framing: segmenting the speaker")
    fra = analyse_framing(src, size, s0, nsrc, progress=lambda f: P(0.25 * f, "tracking the speaker"))
    hx_s, cy0 = fra["hx"], fra["close_y"]
    sw, sh = fra["wide"]["scale_to"]; wbox = fra["wide"]["box"]
    ww = size[0]
    if broll: log(f"loading {len(broll)} B-roll clip(s)")
    broll_frames = load_broll(broll)
    grade = Grader()

    def broll_at(t):
        for a, b, f, cin in broll:
            if a <= t < b:
                fr, ms = broll_frames[a]
                k = min(int(round((t - a) * FPS)), len(fr) - 1)
                return fr[k], ms[k].astype(np.float32), a
        return None

    def band(i, t, fr, m):
        br = broll_at(t)
        if br is not None:
            mk = Image.fromarray((br[1] * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5))
            return grade(sharpen(br[0].astype(np.float32), 1.2, 0.45), br[2]), np.asarray(mk, np.float32) / 255
        if t < scut:
            img = Image.fromarray(fr).resize((sw, sh), Image.LANCZOS).crop(wbox)
            mk = Image.fromarray((m * 255).astype(np.uint8)).resize((sw, sh), Image.BILINEAR).crop(wbox)
        else:
            hi = min(i, len(hx_s) - 1)
            cx = int(np.clip(hx_s[hi] + 10, CW / 2, ww - CW / 2))
            box = (cx - CW // 2, cy0, cx - CW // 2 + CW, cy0 + CH)
            img = Image.fromarray(fr).crop(box).resize((W, BH), Image.LANCZOS)
            mk = Image.fromarray((m * 255).astype(np.uint8)).crop(box).resize((W, BH), Image.BILINEAR)
        mk = mk.filter(ImageFilter.GaussianBlur(1.5))
        if t < scut:
            a = sharpen(np.asarray(img, np.float32), 1.4, 0.9)
            return grade(a, "wide"), np.asarray(mk, np.float32) / 255
        a = sharpen(np.asarray(img, np.float32), 2.0, 1.25)
        return grade(a, "close"), np.asarray(mk, np.float32) / 255

    glitch_on = bool(plan.get("glitch", False))
    glitch_at = [c["a"] for c in caps if c["kind"] == "big"][:1] + [a for a, b, f, c in broll] + ([broll[-1][1]] if broll else [])

    def glitch_strength(t):
        if not glitch_on: return 0.0
        for g in glitch_at:
            k = int(round((t - g) * FPS)) + 1
            if 0 <= k < len(ENV): return ENV[k]
        return 0.0

    phrase_cache, big_cache, tex_cache = {}, {}, {}
    enc = subprocess.Popen([config.FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "14", "-tune", "film",
                            "-pix_fmt", "yuv420p", out_path], stdin=subprocess.PIPE)
    white = np.array([255, 255, 255], np.float32)
    sm = Smoother()
    log("compositing frames")
    n_done = 0
    for i, fr in enumerate(decode_frames(src, size, s0, nsrc)):
        t = s0 + i / FPS
        m = sm(person_mask(fr))
        canvas = np.zeros((H, W, 3), np.float32)
        bimg, bmask = band(i, t, fr, m)
        canvas[BY:BY + BH] = bimg
        pmask = np.zeros((H, W), np.float32); pmask[BY:BY + BH] = bmask
        for ci, cap in enumerate(caps):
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
                sh_ = np.asarray(Image.fromarray((acc * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(8)), np.float32) / 255
                canvas = over(canvas, np.roll(sh_, 4, 0) * 0.35, np.zeros(3, np.float32))
                canvas = over(canvas, acc, white)
            elif cap["kind"] == "track":
                prog = (t - cap["a"]) / 0.45
                a = render_track(cap, CAP_Y, prog) * ease((t - cap["a"]) / 0.18) * out_fade
                if prog < 1:
                    a = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(4 * (1 - ease(prog)))), np.float32) / 255
                sh_ = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(8)), np.float32) / 255
                canvas = over(canvas, np.roll(sh_, 4, 0) * 0.35, np.zeros(3, np.float32))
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
        n_done += 1
        if i % 15 == 0: P(0.25 + 0.7 * i / max(nsrc, 1), "compositing frames")

    # ---------------- end card ----------------
    card, (lcx, lcy) = load_card(plan.get("logo"))
    lcx, lcy = plan.get("logo_center") or (lcx, lcy)
    # small punch on the drop: 1.06 -> 1.0 over ~0.3s, centred on the logo
    for k in range(ncard):
        sc = 1 + 0.06 * (1 - ease(k / 9))
        im = card if sc <= 1.0005 else card.transform((W, H), Image.AFFINE,
            (1 / sc, 0, lcx - lcx / sc, 0, 1 / sc, lcy - lcy / sc), Image.BICUBIC, fillcolor=(255, 255, 255))
        fr_ = np.asarray(im, np.float32)
        if glitch_on and k < len(ENV) - 1:
            fr_ = glitch(fr_, ENV[k + 1], 9000 + k)
        enc.stdin.write(np.clip(fr_, 0, 255).astype(np.uint8).tobytes())
    enc.stdin.close(); enc.wait()
    if enc.returncode != 0:
        raise RuntimeError("video encode failed")
    P(0.97, "video encoded")
    log(f"video done: {n_done} + {ncard} frames")
    return dict(frames=n_done, card_frames=ncard, framing=dict(top=fra["top"], close_y=cy0, wide=fra["wide"]))
