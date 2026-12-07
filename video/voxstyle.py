"""Reusable explainer-documentary look: paper, highlighter, marker, torn cards.

Every video built on this module shares the same palette, fonts, texture,
motion timing and transitions, so episodes stay visually consistent.
Needs only Pillow, numpy and an ffmpeg binary.
"""
import functools
import math
import subprocess

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1920, 1080, 30

# ---------------------------------------------------------------- palette
PAPER = (237, 230, 214)
CARD = (250, 247, 239)
INK = (30, 28, 26)
MUTED = (115, 106, 94)
YELLOW = (255, 220, 60)
RED = (213, 56, 40)
GREEN = (40, 122, 86)
BLUE = (44, 92, 160)


# ---------------------------------------------------------------- fonts
@functools.lru_cache(None)
def _match(pattern):
    return subprocess.run(["fc-match", "-f", "%{file}", pattern],
                          capture_output=True, text=True).stdout.strip()


FONTS = {
    "head": "Inter Display:style=Black",   # headlines, numbers
    "bold": "Inter:style=Bold",            # card titles
    "semi": "Inter:style=SemiBold",
    "serif": "Caladea",                    # body copy
    "serif_b": "Caladea:bold",
    "serif_i": "Caladea:italic",
    "mono": "JetBrains Mono:bold",         # chapter tags, footnotes
}


@functools.lru_cache(None)
def font(kind, size):
    return ImageFont.truetype(_match(FONTS[kind]), size)


# ---------------------------------------------------------------- timing
def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def seg(t, start, dur):
    """0..1 progress of a step that starts at `start` and lasts `dur` seconds."""
    return clamp((t - start) / dur) if dur > 0 else float(t >= start)


def ease_out(p):
    return 1 - (1 - p) ** 3


def ease_in_out(p):
    return 4 * p ** 3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2


def back_out(p, s=1.7):
    return 1 + (s + 1) * (p - 1) ** 3 + s * (p - 1) ** 2


def jitter(i, seed=0, amp=1.5, hold=3):
    """Stop-motion 'boil': a small offset that changes every `hold` frames."""
    r = np.random.default_rng((i // hold) * 7919 + seed * 104729)
    dx, dy = r.uniform(-amp, amp, 2)
    return float(dx), float(dy)


# ---------------------------------------------------------------- texture
class Paper:
    def __init__(self, seed=7, pad=6):
        rng = np.random.default_rng(seed)
        w, h = W + 2 * pad, H + 2 * pad
        coarse = rng.normal(128, 40, (h // 8 + 1, w // 8 + 1)).clip(0, 255)
        coarse = Image.fromarray(coarse.astype(np.uint8)).resize((w, h), Image.BICUBIC)
        coarse = (np.asarray(coarse.filter(ImageFilter.GaussianBlur(6)), float) - 128) / 40
        fine = rng.normal(0, 2.5, (h, w))
        fib = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(fib)
        for _ in range(1600):
            x, y = rng.uniform(0, w), rng.uniform(0, h)
            a, ln = rng.uniform(0, math.pi), rng.uniform(8, 42)
            d.line([(x, y), (x + ln * math.cos(a), y + ln * math.sin(a))],
                   fill=int(rng.uniform(20, 70)))
        fib = np.asarray(fib.filter(ImageFilter.GaussianBlur(0.7)), float) / 255
        yy, xx = np.mgrid[0:h, 0:w]
        vx, vy = (xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2)
        vig = 1 - 0.12 * np.clip(0.6 * vx ** 2 + 0.8 * vy ** 2, 0, 1.5)
        arr = (np.array(PAPER, float) + (coarse * 5 + fine - fib * 16)[..., None]) * vig[..., None]
        self.img = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
        self.pad = pad
        self.grain = [rng.normal(0, 3.0, (H, W, 1)).astype(np.int16) for _ in range(6)]

    def frame(self, i):
        dx, dy = jitter(i, seed=99, amp=self.pad - 1)
        x, y = int(self.pad + dx), int(self.pad + dy)
        return self.img.crop((x, y, x + W, y + H))

    def finish(self, img, i):
        arr = np.asarray(img, np.int16) + self.grain[(i // 4) % len(self.grain)]
        return arr.clip(0, 255).astype(np.uint8).tobytes()


# ---------------------------------------------------------------- highlighter
@functools.lru_cache(None)
def _hl_mask(w, h, seed):
    r = np.random.default_rng(seed + 11)
    xs = np.linspace(0, w, 26)
    top = [(x, r.uniform(0, h * 0.14)) for x in xs]
    bot = [(x, h - r.uniform(0, h * 0.14)) for x in xs[::-1]]
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).polygon(top + bot, fill=255)
    streak = 0.80 + 0.20 * np.convolve(r.uniform(0, 1, h + 8), np.ones(9) / 9, "valid")[:h]
    arr = np.asarray(m, float) * streak[:, None] * 0.9
    return Image.fromarray(arr.astype(np.uint8))


def highlight(img, box, p, seed=0, color=YELLOW):
    """Marker swipe behind a box (x, y, w, h), revealed left-to-right by p."""
    if p <= 0:
        return
    x, y, w, h = (int(round(v)) for v in box)
    cw = max(1, int(w * clamp(p)))
    region = img.crop((x, y, x + cw, y + h))
    alpha = region.getchannel("A") if region.mode == "RGBA" else None
    rgb = region.convert("RGB")
    mult = ImageChops.multiply(rgb, Image.new("RGB", (cw, h), color))
    if alpha is not None:
        mult = mult.convert("RGBA")
        mult.putalpha(alpha)
    img.paste(mult, (x, y), _hl_mask(w, h, seed).crop((0, 0, cw, h)))


# ---------------------------------------------------------------- text
def layout(lines, fnt, x, top, line_h, align="center"):
    """Lay words out; returns [(word, x, baseline_y, width)]."""
    out, sp = [], fnt.getlength(" ")
    for li, line in enumerate(lines):
        words = line.split(" ")
        total = sum(fnt.getlength(w) for w in words) + sp * (len(words) - 1)
        cx = x - total / 2 if align == "center" else (x - total if align == "right" else x)
        y = top + li * line_h
        for wd in words:
            wl = fnt.getlength(wd)
            out.append((wd, cx, y, wl))
            cx += wl + sp
    return out


def span_box(words, a, b, size, pad=12):
    """Box around words a..b (inclusive) of one line, sized for a marker swipe."""
    x0 = words[a][1] - pad
    x1 = words[b][1] + words[b][3] + pad
    y = words[a][2]
    return (x0, y - size * 0.80, x1 - x0, size * 1.0)


def kinetic(img, words, fnt, t, start, step=0.11, fill=INK, colors=None,
            highlights=(), rise=16):
    """Words pop in one by one; highlights = [(a, b, start, dur, seed)]."""
    size = fnt.size
    for a, b, hs, hd, sd in highlights:
        highlight(img, span_box(words, a, b, size), ease_in_out(seg(t, hs, hd)), seed=sd)
    d = ImageDraw.Draw(img)
    for k, (wd, x, y, _) in enumerate(words):
        age = t - (start + k * step)
        if age < 0:
            continue
        dy = (1 - ease_out(seg(age, 0, 0.2))) * rise
        col = colors.get(k, fill) if colors else fill
        d.text((x, y + dy), wd, font=fnt, fill=col, anchor="ls")


def wrap(text, fnt, width):
    lines, cur = [], ""
    for wd in text.split():
        trial = (cur + " " + wd).strip()
        if fnt.getlength(trial) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    return lines + ([cur] if cur else [])


def typed(img, xy, text, fnt, t, start, cps=28, fill=INK, anchor="ls"):
    n = int(max(0, t - start) * cps)
    if n:
        ImageDraw.Draw(img).text(xy, text[:n], font=fnt, fill=fill, anchor=anchor)


# ---------------------------------------------------------------- marker strokes
def stroke(img, pts, p, color=RED, width=8, ss=3):
    """Anti-aliased marker line along pts, drawn up to fraction p."""
    if p <= 0 or len(pts) < 2:
        return
    pts = pts[:max(2, int(round(len(pts) * clamp(p))))]
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    pad = width + 4
    x0, y0 = int(min(xs)) - pad, int(min(ys)) - pad
    bw, bh = int(max(xs)) + pad - x0, int(max(ys)) + pad - y0
    layer = Image.new("RGBA", (bw * ss, bh * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    sp = [((x - x0) * ss, (y - y0) * ss) for x, y in pts]
    d.line(sp, fill=color + (235,), width=width * ss, joint="curve")
    r = width * ss / 2
    for cx, cy in (sp[0], sp[-1]):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color + (235,))
    layer = layer.resize((bw, bh), Image.LANCZOS)
    img.paste(layer, (x0, y0), layer)


def hand_ellipse(cx, cy, rx, ry, seed=0, turns=1.15, n=200):
    r = np.random.default_rng(seed)
    start, ph = r.uniform(0, math.tau), r.uniform(0, math.tau)
    pts = []
    for k in range(n):
        u = k / (n - 1)
        a = start - u * turns * math.tau
        s = 1 + 0.035 * math.sin(3 * a + ph) + (u - 0.5) * 0.07
        pts.append((cx + rx * s * math.cos(a), cy + ry * s * math.sin(a)))
    return pts


def hand_line(p0, p1, seed=0, n=50, wobble=2.5):
    r = np.random.default_rng(seed)
    ph, f = r.uniform(0, math.tau), r.uniform(1.2, 2.2)
    (x0, y0), (x1, y1) = p0, p1
    ln = math.hypot(x1 - x0, y1 - y0) or 1
    nx, ny = -(y1 - y0) / ln, (x1 - x0) / ln
    out = []
    for k in range(n):
        u = k / (n - 1)
        o = wobble * math.sin(f * math.tau * u + ph) * math.sin(math.pi * u)
        out.append((x0 + (x1 - x0) * u + nx * o, y0 + (y1 - y0) * u + ny * o))
    return out


def bezier(p0, c, p1, n=60):
    return [((1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * c[0] + u * u * p1[0],
             (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * c[1] + u * u * p1[1])
            for u in (k / (n - 1) for k in range(n))]


def arrow(img, p0, ctrl, p1, p, color=RED, width=7, head=30):
    pts = bezier(p0, ctrl, p1)
    stroke(img, pts, p / 0.8, color, width)
    hp = seg(p, 0.8, 0.2)
    if hp > 0:
        (ax, ay), (bx, by) = pts[-4], pts[-1]
        ang = math.atan2(by - ay, bx - ax)
        for s in (1, -1):
            a = ang + math.pi + s * math.radians(28)
            stroke(img, [(bx, by), (bx + head * math.cos(a), by + head * math.sin(a))],
                   hp, color, width)


# ---------------------------------------------------------------- torn paper
SHADOW = 26


def card(w, h, draw_fn=None, seed=0, bg=CARD):
    """Torn-edge paper card (RGBA, with soft shadow). draw_fn(rgb_img) adds content."""
    r = np.random.default_rng(seed + 3)

    def edge(a, b, n):
        return [(a[0] + (b[0] - a[0]) * k / n + r.uniform(-2.5, 2.5),
                 a[1] + (b[1] - a[1]) * k / n + r.uniform(-2.5, 2.5)) for k in range(n)]

    poly = (edge((2, 2), (w - 2, 2), w // 9) + edge((w - 2, 2), (w - 2, h - 2), h // 9)
            + edge((w - 2, h - 2), (2, h - 2), w // 9) + edge((2, h - 2), (2, 2), h // 9))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).polygon(poly, fill=255)
    body = Image.new("RGB", (w, h), bg)
    noise = r.normal(0, 3, (h, w, 1))
    body = Image.fromarray((np.asarray(body, float) + noise).clip(0, 255).astype(np.uint8))
    if draw_fn:
        draw_fn(body)
    S = SHADOW
    out = Image.new("RGBA", (w + 2 * S, h + 2 * S), (0, 0, 0, 0))
    sh = Image.new("L", out.size, 0)
    sh.paste(mask.point(lambda v: v * 0.32), (S + 5, S + 9))
    sh = sh.filter(ImageFilter.GaussianBlur(9))
    out.paste(Image.new("RGBA", out.size, (40, 30, 20, 255)), (0, 0), sh)
    out.paste(body, (S, S), mask)
    return out


def place(img, layer, center, angle=0.0, scale=1.0, alpha=1.0):
    """Paste an RGBA layer centred at `center`, rotated (deg) and scaled."""
    if alpha <= 0 or scale <= 0:
        return
    if scale != 1.0:
        layer = layer.resize((max(1, int(layer.width * scale)), max(1, int(layer.height * scale))),
                             Image.BICUBIC)
    if angle:
        layer = layer.rotate(angle, resample=Image.BICUBIC, expand=True)
    if alpha < 1:
        layer = layer.copy()
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    x, y = int(center[0] - layer.width / 2), int(center[1] - layer.height / 2)
    img.paste(layer, (x, y), layer)


def drop_in(p):
    """(dy, angle_extra, alpha) for a card dropping onto the page."""
    e = back_out(clamp(p))
    return (1 - e) * -60, (1 - e) * 6, clamp(p * 3)


# ---------------------------------------------------------------- chrome
def chapter_tag(img, label, t, start=0.15):
    d = ImageDraw.Draw(img)
    p = ease_out(seg(t, start, 0.25))
    if p <= 0:
        return
    d.rectangle((88, 78, 88 + 18 * p, 96), fill=RED)
    typed(img, (122, 97), label, font("mono", 26), t, start + 0.1, cps=40)


def wipe(img, p, seed=5):
    """Yellow ragged band. p 0..0.5 covers left-to-right, 0.5..1 uncovers."""
    if p <= 0 or p >= 1:
        return
    r = np.random.default_rng(seed)
    ys = np.linspace(-10, H + 10, 16)
    off = r.uniform(-40, 40, len(ys))
    if p < 0.5:
        x0, x1 = -80, ease_in_out(p * 2) * (W + 160)
    else:
        x0, x1 = ease_in_out((p - 0.5) * 2) * (W + 160), W + 80
    poly = [(x0 + o * (x0 > 0), y) for y, o in zip(ys, off)]
    poly += [(x1 + o * (x1 < W), y) for y, o in zip(ys[::-1], off[::-1])]
    ImageDraw.Draw(img).polygon(poly, fill=YELLOW)


# ---------------------------------------------------------------- film
class Film:
    """Scenes are (duration_s, fn(img, t_local, frame_index)). Cuts get a wipe."""

    def __init__(self, scenes, wipe_s=0.5):
        self.scenes, self.wipe_s = scenes, wipe_s
        self.cuts = np.cumsum([0] + [d for d, _ in scenes])
        self.duration = float(self.cuts[-1])
        self.paper = Paper()

    def render(self, i):
        t = i / FPS
        k = min(int(np.searchsorted(self.cuts, t, side="right")) - 1, len(self.scenes) - 1)
        img = self.paper.frame(i)
        self.scenes[k][1](img, t - self.cuts[k], i)
        hw = self.wipe_s / 2
        for c in self.cuts[1:-1]:
            if c - hw <= t < c + hw:
                wipe(img, (t - (c - hw)) / self.wipe_s, seed=int(c * 10))
        return self.paper.finish(img, i)

    def write(self, out, audio=None, frames=None):
        n = frames if frames is not None else int(round(self.duration * FPS))
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
        if audio:
            cmd += ["-i", audio, "-c:a", "aac", "-b:a", "160k", "-shortest"]
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", out]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for i in range(n):
            proc.stdin.write(self.render(i))
            if i % (FPS * 5) == 0:
                print(f"  frame {i}/{n}", flush=True)
        proc.stdin.close()
        if proc.wait():
            raise SystemExit("ffmpeg failed")

    def still(self, t, path):
        i = int(t * FPS)
        Image.frombytes("RGB", (W, H), self.render(i)).save(path)
