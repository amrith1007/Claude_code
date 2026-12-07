"""'The Myth of Passive Income': a short explainer documentary.

Usage:  python video/passive_income.py [out.mp4] [--still SECONDS]
Built on voxstyle.py so later episodes share the same look.
"""
import functools
import math
import os
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from voxstyle import (CARD, FPS, GREEN, H, INK, MUTED, PAPER, RED, W, Film, arrow,  # noqa: E402
                      card, chapter_tag, clamp, drop_in, ease_in_out, ease_out, font,
                      hand_ellipse, hand_line, highlight, kinetic, layout, place, seg,
                      span_box, stroke, typed, wrap, jitter)

# ---------------------------------------------------------------- the numbers
MONTHLY, RATE, YEARS = 500, 0.07, 30
r = RATE / 12
months = np.arange(YEARS * 12 + 1)
BAL = MONTHLY * ((1 + r) ** months - 1) / r
PAID = MONTHLY * months.astype(float)
FV = BAL[-1]
GROWTH = FV - PAID[-1]
LATE_SHARE = ((BAL[-1] - PAID[-1]) - (BAL[-121] - PAID[-121])) / GROWTH
POT = round(FV, -4)                      # rounded pot used for the 4% example
ANNUAL = POT * 0.04
MONTHLY_DRAW = round(ANNUAL / 12, -1)


def money(v):
    return f"${v:,.0f}"


def word_centre(words, a, b, size):
    x, y, w, h = span_box(words, a, b, size, pad=0)
    return x + w / 2, y + h / 2, w, h


@functools.lru_cache(maxsize=64)
def note(text, w, seed, kind="serif_i", size=44, h=None):
    f = font(kind, size)
    lines = wrap(text, f, w - 60)
    h = h or int(len(lines) * size * 1.25 + 50)

    def draw(img):
        d = ImageDraw.Draw(img)
        for k, ln in enumerate(lines):
            d.text((w / 2, 30 + size + k * size * 1.25 - size * 0.2), ln, font=f, fill=INK,
                   anchor="ms")
    return card(w, h, draw, seed)


# ---------------------------------------------------------------- 00 cold open
def s_open(img, t, i):
    f = font("head", 150)
    typed(img, (W / 2, 330), "A SHORT DOCUMENTARY", font("mono", 30), t, 0.2, cps=30,
          fill=RED, anchor="ms")
    words = layout(["The myth of", "passive income"], f, W / 2, 520, 165)
    kinetic(img, words, f, t, 0.6, step=0.14, highlights=[(3, 4, 1.5, 0.55, 1)])
    cx, cy, w, h = word_centre(words, 3, 3, f.size)
    stroke(img, hand_ellipse(cx, cy, w / 2 + 45, h * 0.75, seed=2), seg(t, 2.6, 0.6), width=9)
    dy, da, al = drop_in(seg(t, 3.4, 0.5))
    place(img, note("Is it, though?", 420, 3), (1430, 860 + dy), -4 + da, alpha=al)


# ---------------------------------------------------------------- 01 promise
def s_promise(img, t, i):
    chapter_tag(img, "01 / THE PROMISE", t)
    f = font("head", 110)
    words = layout(["Money that arrives", "while you sleep."], f, W / 2, 400, 128)
    kinetic(img, words, f, t, 0.4, step=0.12)
    cx, cy, w, h = word_centre(words, 3, 5, f.size)
    stroke(img, hand_ellipse(cx, cy, w / 2 + 60, h * 0.85, seed=4), seg(t, 2.2, 0.7), width=9)
    arrow(img, (cx + w / 2 + 50, cy + 30), (1560, 560), (1520, 680), seg(t, 3.0, 0.5))
    dy, da, al = drop_in(seg(t, 3.4, 0.5))
    place(img, note("Mostly a sales pitch.", 520, 5), (1500, 760 + dy), -3 + da, alpha=al)
    fs = font("serif", 44)
    cap = layout(['Most "passive" income is front-loaded work, money — or both.'],
                 fs, W / 2, 930, 50)
    kinetic(img, cap, fs, t, 4.8, step=0.06, highlights=[(4, 4, 5.8, 0.45, 6)])


# ---------------------------------------------------------------- 02 trade
STREAMS = [("Digital products", "Courses, templates, e-books"),
           ("Content", "Blogs, videos, newsletters"),
           ("Rental property", "A down payment, then landlord duties"),
           ("Index funds", "Dividends and growth, bought with savings")]
STREAM_X = [330, 750, 1170, 1590]


@functools.lru_cache(None)
def stream_card(k):
    title, sub = STREAMS[k]

    def draw(img):
        d = ImageDraw.Draw(img)
        d.text((24, 62), title, font=font("bold", 38), fill=INK, anchor="ls")
        for j, ln in enumerate(wrap(sub, font("serif", 28), 300)):
            d.text((24, 110 + j * 34), ln, font=font("serif", 28), fill=MUTED, anchor="ls")
    return card(350, 190, draw, seed=20 + k)


def s_trade(img, t, i):
    chapter_tag(img, "02 / THE TRADE", t)
    f = font("head", 76)
    words = layout(["Every stream is paid for up front"], f, W / 2, 240, 80)
    kinetic(img, words, f, t, 0.3, step=0.09, highlights=[(5, 6, 1.3, 0.5, 7)])
    ax = 660
    p = ease_out(seg(t, 1.0, 0.9))
    arrow(img, (960, ax), (1360, ax), (1760, ax), p, color=INK, width=5, head=26)
    arrow(img, (960, ax), (560, ax), (160, ax), p, color=INK, width=5, head=26)
    typed(img, (160, 720), "PAID WITH TIME", font("mono", 30), t, 1.8, anchor="la")
    typed(img, (1760, 720), "PAID WITH MONEY", font("mono", 30), t, 1.8, anchor="ra")
    d = ImageDraw.Draw(img)
    for k, x in enumerate(STREAM_X):
        pk = seg(t, 2.6 + k * 0.9, 0.5)
        if pk <= 0:
            continue
        stroke(img, hand_line((x, 575), (x, ax - 12), seed=k, wobble=1.5), seg(pk, 0.4, 0.6),
               color=INK, width=3)
        rr = 11 * ease_out(seg(pk, 0.5, 0.5))
        d.ellipse((x - rr, ax - rr, x + rr, ax + rr), fill=RED)
        dy, da, al = drop_in(pk)
        jx, jy = jitter(i, k, 1.0)
        place(img, stream_card(k), (x + jx, 470 + dy + jy), (-2, 1.5, -1, 2)[k] + da, alpha=al)
    fs = font("serif", 44)
    cap = layout(["The question isn't whether you pay.", "It's which currency you pay in."],
                 fs, W / 2, 880, 58)
    kinetic(img, cap, fs, t, 7.4, step=0.07, highlights=[(7, 8, 8.9, 0.5, 8)])


# ---------------------------------------------------------------- 03 math
CX0, CX1, CY0, CY1, VMAX = 250, 1290, 900, 380, 650_000


def cpt(m, v):
    return CX0 + (CX1 - CX0) * m / (YEARS * 12), CY0 - (CY0 - CY1) * v / VMAX


def s_math(img, t, i):
    chapter_tag(img, "03 / THE MATH", t)
    f = font("head", 70)
    words = layout([f"What ${MONTHLY} a month can become"], f, W / 2, 215, 80)
    kinetic(img, words, f, t, 0.3, step=0.09, highlights=[(1, 3, 1.0, 0.5, 9)])
    typed(img, (W / 2, 272), f"Invested every month for {YEARS} years at an assumed "
          f"{RATE:.0%} average annual return", font("serif_i", 32), t, 0.9, cps=70,
          fill=MUTED, anchor="ms")
    d = ImageDraw.Draw(img)
    pa = seg(t, 1.4, 0.8)
    stroke(img, hand_line((CX0, CY0), (CX1 + 20, CY0), seed=1, wobble=1.2), pa, INK, 4)
    stroke(img, hand_line((CX0, CY0), (CX0, CY1 - 30), seed=2, wobble=1.2), pa, INK, 4)
    if pa >= 1:
        fm = font("mono", 22)
        for v in (200_000, 400_000, 600_000):
            _, y = cpt(0, v)
            for x in range(CX0 + 10, CX1, 28):
                d.line((x, y, x + 12, y), fill=(205, 196, 180), width=2)
            d.text((CX0 - 16, y), f"${v // 1000}k", font=fm, fill=MUTED, anchor="rm")
        for yr in (0, 10, 20, 30):
            x, _ = cpt(yr * 12, 0)
            d.text((x, CY0 + 36), f"Year {yr}", font=fm, fill=MUTED, anchor="mm")
    p = ease_in_out(seg(t, 2.6, 7.0))
    n = int(p * YEARS * 12)
    if n >= 1:
        ms = range(n + 1)
        top = [cpt(m, BAL[m]) for m in ms]
        mid = [cpt(m, PAID[m]) for m in ms]
        base = [cpt(n, 0), cpt(0, 0)]
        d.polygon(top + mid[::-1], fill=(250, 214, 96))
        d.polygon(mid + base, fill=(214, 205, 188))
        stroke(img, mid, 1, INK, 4)
        stroke(img, top, 1, RED, 6)
    # counters
    fl, m = font("mono", 26), max(n, 0)
    if t > 2.4:
        d.text((1400, 430), "YOU PUT IN", font=fl, fill=MUTED, anchor="ls")
        d.text((1400, 515), money(PAID[m]), font=font("head", 78), fill=INK, anchor="ls")
        d.text((1400, 610), "IT GREW TO", font=fl, fill=MUTED, anchor="ls")
        d.text((1400, 712), money(BAL[m]), font=font("head", 96), fill=RED, anchor="ls")
    pg = seg(t, 9.9, 0.4)
    if pg > 0:
        highlight(img, (1390, 765, 420, 100), ease_in_out(pg), seed=10)
        d.text((1400, 800), "FROM GROWTH", font=fl, fill=INK, anchor="ls")
        d.text((1400, 850), "+" + money(GROWTH), font=font("head", 52), fill=GREEN, anchor="ls")
    # annotation on the last decade
    x20, _ = cpt(240, 0)
    pe = seg(t, 11.0, 0.6)
    if pe > 0:
        ex = (x20 + cpt(360, 0)[0]) / 2
        stroke(img, hand_ellipse(ex, 610, 215, 240, seed=12), pe, width=8)
        arrow(img, (ex - 225, 640), (850, 690), (790, 585), seg(t, 11.6, 0.5))
        dy, da, al = drop_in(seg(t, 12.0, 0.5))
        txt = f"{LATE_SHARE:.0%} of the growth arrives in the last 10 years."
        place(img, note(txt, 520, 13, size=38), (540, 500 + dy), -3 + da, alpha=al)
    typed(img, (90, 1030), "Illustrative. Returns vary and are not guaranteed. Ignores taxes, "
          "fees and inflation.", font("mono", 20), t, 3.0, cps=90, fill=MUTED, anchor="ls")


# ---------------------------------------------------------------- 04 paycheck
def s_paycheck(img, t, i):
    chapter_tag(img, "04 / THE PAYCHECK", t)
    f = font("head", 70)
    words = layout(["Turning a pile into a paycheck"], f, W / 2, 230, 80)
    kinetic(img, words, f, t, 0.3, step=0.09, highlights=[(5, 5, 1.1, 0.45, 14)])
    fe = font("head", 112)
    eq = layout([f"{money(POT)} × 4% = {money(ANNUAL)}"], fe, W / 2, 520, 0)
    kinetic(img, eq, fe, t, 1.2, step=0.4, colors={1: MUTED, 3: MUTED, 4: RED}, rise=30)
    x, y, w, h = span_box(eq, 4, 4, fe.size, pad=0)
    stroke(img, hand_line((x - 10, 560), (x + w + 10, 552), seed=15, wobble=3), seg(t, 3.4, 0.4),
           width=9)
    fs = font("serif", 50)
    sub = layout([f"a year — about {money(MONTHLY_DRAW)} a month."], fs, W / 2, 660, 60)
    kinetic(img, sub, fs, t, 3.0, step=0.08, highlights=[(3, 6, 4.0, 0.5, 16)])
    dy, da, al = drop_in(seg(t, 5.6, 0.5))
    txt = ('The "4% rule" is a rule of thumb from 1990s US retirement research: withdraw '
           'about 4% in year one, then adjust for inflation.')
    place(img, note(txt, 1150, 17, kind="serif", size=34), (960, 860 + dy), -1 + da, alpha=al)


# ---------------------------------------------------------------- 05 catch
CATCH = [("Up-front cost", "Hours or savings, paid long before the first dollar comes back."),
         ("Upkeep", "Tenants call. Platforms change. Products need updating."),
         ("Risk", "Markets fall, algorithms shift, buyers move on.")]


@functools.lru_cache(maxsize=96)
def catch_card(k, hp):
    title, body = CATCH[k]

    def draw(img):
        d = ImageDraw.Draw(img)
        d.text((40, 120), str(k + 1), font=font("head", 100), fill=RED, anchor="ls")
        ft = font("bold", 52)
        highlight(img, (28, 160, ft.getlength(title) + 26, 62), hp, seed=30 + k)
        d.text((40, 212), title, font=ft, fill=INK, anchor="ls")
        fb = font("serif", 34)
        for j, ln in enumerate(wrap(body, fb, 420)):
            d.text((40, 280 + j * 44), ln, font=fb, fill=INK, anchor="ls")
    return card(500, 440, draw, seed=40 + k)


def s_catch(img, t, i):
    chapter_tag(img, "05 / THE CATCH", t)
    f = font("head", 76)
    words = layout(["Nothing stays passive for long"], f, W / 2, 230, 80)
    kinetic(img, words, f, t, 0.3, step=0.09, highlights=[(1, 2, 1.0, 0.5, 18)])
    for k, x in enumerate((400, 960, 1520)):
        pk = seg(t, 1.4 + k * 1.1, 0.5)
        if pk <= 0:
            continue
        hp = round(ease_in_out(seg(t, 1.9 + k * 1.1, 0.4)), 2)
        dy, da, al = drop_in(pk)
        jx, jy = jitter(i, k + 5, 1.0)
        place(img, catch_card(k, hp), (x + jx, 590 + dy + jy), (-2.5, 1.5, -1)[k] + da, alpha=al)
    fs = font("serif", 46)
    cap = layout(["Lower effort — not zero effort."], fs, W / 2, 960, 50)
    kinetic(img, cap, fs, t, 5.6, step=0.1, highlights=[(3, 4, 6.4, 0.5, 19)])


# ---------------------------------------------------------------- 06 outro
def s_outro(img, t, i):
    f = font("head", 120)
    a = layout(["Passive income isn't found."], f, W / 2, 470, 0)
    kinetic(img, a, f, t, 0.3, step=0.12)
    b = layout(["It's built."], f, W / 2, 640, 0)
    kinetic(img, b, f, t, 1.4, step=0.25, colors={1: RED})
    x, y, w, h = span_box(b, 1, 1, f.size, pad=0)
    stroke(img, hand_line((x - 5, 675), (x + w + 15, 668), seed=21, wobble=3), seg(t, 2.2, 0.4),
           width=10)
    typed(img, (W / 2, 960), "Illustrative figures. Not financial advice.", font("mono", 24),
          t, 3.0, cps=45, fill=MUTED, anchor="ms")
    fade = seg(t, 6.0, 1.0)
    if fade > 0:
        img.paste(Image.blend(img, Image.new("RGB", img.size, PAPER), fade))


SCENES = [(6, s_open), (9, s_promise), (14, s_trade), (16, s_math),
          (11, s_paycheck), (11, s_catch), (7, s_outro)]


# ---------------------------------------------------------------- score
def score(path, dur, cuts, sr=44100):
    """Soft lo-fi pad + plucks, with a paper swoosh on each cut."""
    t = np.arange(int(dur * sr)) / sr
    out = np.zeros((len(t), 2))
    hz = lambda n: 440 * 2 ** ((n - 69) / 12)  # noqa: E731
    chords = [(57, 60, 64, 67), (53, 57, 60, 64), (48, 55, 59, 64), (55, 59, 62, 64)]
    bar = 4.0
    for b in range(int(dur / bar) + 1):
        notes = chords[b % 4]
        s0, s1 = int(b * bar * sr), min(len(t), int((b + 1) * bar * sr + sr))
        if s0 >= len(t):
            break
        tt = t[s0:s1] - b * bar
        env = np.minimum(tt / 0.9, 1) * np.exp(-np.maximum(tt - bar, 0) * 4)
        for k, n in enumerate(notes):
            w = np.sin(math.tau * hz(n) * tt) + 0.25 * np.sin(math.tau * hz(n) * 2 * tt + 0.3)
            pan = 0.35 + 0.1 * k
            out[s0:s1, 0] += 0.045 * env * w * (1 - pan)
            out[s0:s1, 1] += 0.045 * env * w * pan
        bass = np.sin(math.tau * hz(notes[0] - 12) * tt) * env * 0.09
        out[s0:s1] += bass[:, None]
        for e in range(8):  # eighth-note plucks
            st = e * bar / 8
            idx = (tt >= st)
            pt = tt[idx] - st
            n = notes[(e * 3 + b) % 4] + 12
            pl = np.sin(math.tau * hz(n) * pt) * np.exp(-pt * 7) * 0.035
            ch = e % 2
            out[s0:s1][idx, ch] += pl
            out[s0:s1][idx, 1 - ch] += pl * 0.6
    rng = np.random.default_rng(1)
    for c in cuts:
        s0 = int((c - 0.25) * sr)
        ln = int(0.5 * sr)
        if s0 < 0 or s0 + ln > len(t):
            continue
        nz = np.convolve(rng.normal(0, 1, ln + 30), np.ones(30) / 30, "valid")[:ln]
        env = np.sin(np.linspace(0, math.pi, ln)) ** 2
        out[s0:s0 + ln] += (nz * env * 0.35)[:, None]
    fade = np.minimum(1, np.minimum(t / 1.0, (dur - t) / 2.5))[:, None]
    out = np.tanh(out * fade * 1.4)
    with wave.open(path, "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes((out * 32000).astype(np.int16).tobytes())


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    args = sys.argv[1:]
    film = Film(SCENES)
    if "--still" in args:
        k = args.index("--still")
        for s in args[k + 1:]:
            film.still(float(s), os.path.join(here, f"still_{s}.png"))
        sys.exit()
    out = args[0] if args else os.path.join(here, "passive_income.mp4")
    wav = os.path.splitext(out)[0] + ".wav"
    score(wav, film.duration, film.cuts[1:-1])
    print(f"Rendering {film.duration:.0f}s to {out}")
    film.write(out, audio=wav)
    os.remove(wav)
    print("Saved", out)
