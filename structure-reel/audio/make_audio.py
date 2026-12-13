#!/usr/bin/env python3
"""
Synthesises the soundtrack for the Structure reel from scratch (no samples):
a scene-locked dark pad, a ticking pulse, whooshes into every camera move,
impacts on every cut and small foley (glasses, paper rip, marker, bricks,
key, typing) on the on-screen events. Timings mirror index.html.

    python3 audio/make_audio.py   ->  audio/soundtrack.wav  (48 kHz stereo)

Needs numpy + scipy.
"""
import os
import wave
import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve

SR = 48000
DUR = 18.57
N = int(SR * DUR)
rng = np.random.default_rng(7)
mix = np.zeros((2, N))


def t_axis(d):
    return np.arange(int(d * SR)) / SR


def filt(x, kind, f):
    sos = butter(4, f, btype=kind, fs=SR, output='sos')
    return sosfilt(sos, x)


def place(sig, at, gain=1.0, pan=0.0):
    """Add mono or stereo `sig` at time `at` (s). pan -1..1."""
    i = int(at * SR)
    if i >= N:
        return
    if sig.ndim == 1:
        l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
        sig = np.vstack([sig * l * 1.414, sig * r * 1.414])
    j = min(N, i + sig.shape[1])
    if i < 0:
        sig, i = sig[:, -i:], 0
    mix[:, i:j] += sig[:, : j - i] * gain


# ---------------------------------------------------------------- one-shots
def env_exp(d, decay):
    return np.exp(-t_axis(d) / decay)


def impact(size=1.0):
    """Sub drop + body + transient."""
    d = 1.8
    t = t_axis(d)
    f = 30 + 45 * np.exp(-t / 0.09)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / (0.35 * size))
    body = filt(rng.standard_normal(len(t)), 'lowpass', 900) * np.exp(-t / 0.05)
    crack = filt(rng.standard_normal(len(t)), 'highpass', 2500) * np.exp(-t / 0.012)
    return sub + body * 0.5 + crack * 0.35


def whoosh(d, peak=0.7, lo=300, hi=5000, rev=False):
    """Noise swept through a bandpass; energy peaks at `peak` (0..1 of d)."""
    n = int(d * SR)
    noise = rng.standard_normal(n)
    out = np.zeros(n)
    blocks = 24
    edges = np.linspace(0, n, blocks + 1).astype(int)
    for b in range(blocks):
        k = (b + 0.5) / blocks
        fc = lo * (hi / lo) ** (np.exp(-((k - peak) ** 2) / 0.05))
        seg = noise[max(0, edges[b] - 2000): edges[b + 1]]
        y = filt(seg, 'bandpass', [fc * 0.55, min(fc * 1.8, SR / 2 - 100)])
        out[edges[b]: edges[b + 1]] = y[-(edges[b + 1] - edges[b]):]
    x = np.linspace(0, 1, n)
    env = np.where(x < peak, (x / peak) ** 2.2, np.exp(-(x - peak) / (1 - peak) * 4))
    out *= env
    return out[::-1] if rev else out


def tick(gain=1.0, f=4200):
    t = t_axis(0.05)
    return filt(rng.standard_normal(len(t)), 'bandpass', [f * 0.7, f * 1.4]) * np.exp(-t / 0.006) * gain


def thud(f0=140):
    t = t_axis(0.25)
    f = f0 * (0.6 + 0.4 * np.exp(-t / 0.04))
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.06)


def clink():
    t = t_axis(0.9)
    s = sum(a * np.sin(2 * np.pi * fr * t) * np.exp(-t / dc) for fr, a, dc in [(2140, 1, .25), (3420, .6, .16), (5230, .35, .09), (7010, .2, .05)])
    return s


def chime():
    t = t_axis(2.5)
    return sum(a * np.sin(2 * np.pi * fr * t) * np.exp(-t / dc) for fr, a, dc in [(659.3, 1, .9), (987.8, .5, .7), (1318.5, .35, .5), (1975.5, .15, .3)])


def rip():
    d = 0.42
    n = int(d * SR)
    clicks = (rng.random(n) < 0.035) * rng.standard_normal(n)
    s = filt(clicks + 0.25 * rng.standard_normal(n), 'bandpass', [900, 6500])
    x = np.linspace(0, 1, n)
    return s * np.sin(np.pi * x) ** 0.6 * (1 + 0.6 * np.sin(x * 60))


def scribble(d=0.42):
    t = t_axis(d)
    s = filt(rng.standard_normal(len(t)), 'bandpass', [1800, 4200])
    return s * (0.55 + 0.45 * np.sin(2 * np.pi * 11 * t)) * np.sin(np.pi * t / d) ** .5


def buzz(d=0.06):
    t = t_axis(d)
    s = np.sign(np.sin(2 * np.pi * 100 * t)) * 0.4 * np.exp(-t / 0.03)
    tk = tick(1, 3000)
    s[: len(tk)] += tk
    return s


def glass_tap():
    t = t_axis(0.35)
    return sum(a * np.sin(2 * np.pi * fr * t) * np.exp(-t / dc) for fr, a, dc in [(3100, 1, .07), (4650, .6, .05), (6200, .3, .03)])


# ---------------------------------------------------------------- music bed
def note(m):
    return 440 * 2 ** ((m - 69) / 12)


def pad(midis, t0, t1, gain=0.05):
    d = t1 - t0 + 0.6
    t = t_axis(d)
    s = np.zeros(len(t))
    for m in midis:
        f = note(m)
        for det in (-0.004, 0.0, 0.0045):
            for h in range(1, 9):
                if f * h > 6000:
                    break
                s += np.sin(2 * np.pi * f * (1 + det) * h * t + h * 1.7) / h
    s = filt(s, 'lowpass', 1400)
    env = np.minimum(1, t / 0.25) * np.clip((d - t) / 0.6, 0, 1)
    sl = s * env * gain
    stereo = np.vstack([sl, np.roll(sl, 240)])  # tiny Haas widening
    place(stereo, t0 - 0.05)


# scene-locked chords (A minor world, resolving brighter on the CTA)
chords = [
    (0.00, 4.10, [45, 57, 60, 64]),   # Am
    (4.10, 6.45, [41, 57, 60, 65]),   # F
    (6.45, 9.25, [38, 57, 62, 65]),   # Dm
    (9.25, 12.80, [40, 56, 59, 64]),  # E (tension)
    (12.80, 14.85, [45, 57, 60, 64]), # Am
    (14.85, DUR, [36, 55, 60, 64]),   # C (release)
]
for a, b, ch in chords:
    pad(ch, a, b)

# soft pulse: 116 bpm 8ths, muted under the hits
bpm = 116
step = 60 / bpm / 2
k = 0
t = 0.25
while t < DUR - 0.3:
    place(tick(0.10 if k % 2 else 0.18, 6500), t, pan=(-0.3 if k % 2 else 0.3))
    if k % 4 == 0:
        kt = t_axis(0.3)
        f = 50 + 70 * np.exp(-kt / 0.03)
        place(np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-kt / 0.11), t, 0.16)
    t += step
    k += 1

# ---------------------------------------------------------------- the cue sheet
# impacts on cuts / big type
for at, g in [(0.95, .45), (2.14, .9), (3.42, .45), (4.10, .55), (5.0, .8), (6.47, .45),
              (8.86, .95), (9.25, 1.0), (12.80, .9), (14.85, .7)]:
    place(impact(), at, g)

# whooshes (start, duration, peak, gain, pan)
for at, d, pk, g, pn in [(0.0, 0.95, .75, .35, -.4), (0.82, 0.35, .8, .22, .5), (1.02, 0.35, .8, .22, -.5),
                         (2.92, 0.52, .85, .45, 0), (3.92, 0.2, .95, .35, 0), (4.92, 0.28, .8, .4, .2),
                         (6.18, 0.3, .9, .45, 0), (8.64, 0.3, .8, .5, 0), (8.70, 0.45, .3, .3, .4),
                         (9.93, 0.4, .6, .35, .6), (12.52, 0.3, .95, .45, 0), (12.80, 0.3, .25, .45, -.6),
                         (14.55, 0.32, .95, .45, 0)]:
    place(whoosh(d, pk), at, g, pn)

# small foley
place(glass_tap(), 0.96, .25, -.2)
for i in range(4):
    place(tick(.35, 5200), 0.18 + i * .05)
for i in range(7):
    place(tick(.3, 4800), 0.82 + i * .045)
place(tick(.4, 3800), 1.55)
for i in range(14):
    place(tick(.25, 4400), 3.32 + i * .03)
place(scribble(.25), 3.62, .25)
for at in (4.34, 4.50, 4.64):
    place(buzz(), at, .35)
place(rip() * .6, 5.0, .45)  # stone cracking
for i in range(16):
    place(tick(.22, 3600 + 300 * (i % 4)), 5.15 + i * .045, pan=(i % 3 - 1) * .4)
for i in range(17):
    place(tick(.22, 4600), 6.8 + i * .032)
place(impact()[: int(.4 * SR)] * .4, 7.42, .5)
place(scribble(), 7.55, .5, .1)
for i in range(13):
    place(tick(.3, 3000), 7.95 + i * .035)
place(rip(), 8.70, .8, .1)
for i in range(30):
    place(thud(120 + (i % 5) * 12), 9.32 + (i // 6) * .07 + (i % 6) * .025, .22, (i % 6 - 2.5) / 4)
place(clink() * .4, 10.28, .3, .5)
place(tick(.6, 2500), 10.36)
for i in range(7):
    place(tick(.25, 4200), 10.6 + i * .045)
for i in range(9):
    place(tick(.22, 4400), 13.45 + i * .04)
place(clink(), 13.9, .35, .3)
place(chime(), 14.9, .22)
place(tick(.5, 3500), 15.0)
place(tick(.5, 3800), 15.27)
place(impact()[: int(.5 * SR)] * .3, 16.55, .35)
for i in range(11):
    place(tick(.55, 2600 + (i % 3) * 400), 16.9 + i * .055, pan=.1)
place(chime() * .6, 17.45, .2)

# ---------------------------------------------------------------- master
ir_t = t_axis(1.6)
ir = rng.standard_normal((2, len(ir_t))) * np.exp(-ir_t / 0.35)
ir = np.vstack([filt(ir[0], 'lowpass', 5000), filt(ir[1], 'lowpass', 5000)])
ir /= np.abs(ir).sum(axis=1, keepdims=True) ** .5 * 6
wet = np.vstack([fftconvolve(mix[c], ir[c])[:N] for c in range(2)])
out = mix + 0.35 * wet
out = filt(out, 'highpass', 28)
out[:, :int(.01 * SR)] *= np.linspace(0, 1, int(.01 * SR))
fade = int(0.5 * SR)
out[:, -fade:] *= np.linspace(1, 0, fade) ** 2
out /= np.abs(out).max()
out = np.tanh(out * 1.6) / np.tanh(1.6) * 0.89  # gentle limiter, ~-1 dBFS

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'soundtrack.wav')
pcm = (out.T * 32767).astype('<i2')
with wave.open(path, 'wb') as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print('wrote', path, f'{DUR:.2f}s')
