#!/usr/bin/env python3
"""Render a slow, cinematic Ken Burns style pan over a still food photo.

Every frame is resampled from the source with sub-pixel accuracy (no zoompan
jitter), then given a warm restaurant grade, a soft shallow-focus falloff,
a drifting candle-light glow, a vignette, film grain and fades.

Usage:
  python3 render_pan.py SOURCE.jpg OUT.mp4 --format wide|vertical [--seconds 12]
"""
import argparse
import subprocess

import numpy as np
from PIL import Image, ImageFilter


def ease(t):
    # Smooth ease-in-out (smootherstep) so the camera starts and settles gently.
    return t * t * t * (t * (t * 6 - 15) + 10)


def lerp(a, b, t):
    return a + (b - a) * t


def grade(img):
    """Warm, slightly contrasty restaurant grade."""
    a = np.asarray(img).astype(np.float32) / 255.0
    # Gentle S-curve for contrast.
    a = a + 0.18 * (a - 0.5) * (1 - np.abs(2 * a - 1))
    # Warm balance: lift reds, tame blues, golden highlights.
    lum = a.mean(axis=2, keepdims=True)
    warm = np.array([1.06, 1.0, 0.88], dtype=np.float32)
    a = a * warm
    a = a + (lum ** 2) * np.array([0.04, 0.02, -0.02], dtype=np.float32)
    # Saturation boost.
    lum = (a * np.array([0.299, 0.587, 0.114], dtype=np.float32)).sum(axis=2, keepdims=True)
    a = lum + (a - lum) * 1.15
    # Slightly crushed but warm blacks.
    a = 0.015 + a * 0.985
    a = a * np.array([1.0, 0.98, 0.95], dtype=np.float32) + np.array([0.01, 0.004, 0.0], dtype=np.float32)
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))


def radial(w, h, cx, cy, rx, ry):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)


def render(src_path, out_path, fmt, seconds, fps):
    src = Image.open(src_path).convert("RGB")
    sw, sh = src.size

    if fmt == "wide":
        W, H = 1920, 1080
        bar = 138  # 2.39:1 letterbox
        # Crop path in source pixels: (center x, center y, crop width).
        # Opens on the table and glass, tilts down and pushes into the dish.
        k0 = (sw / 2, 300.0, float(sw))
        k1 = (385.0, 700.0, 640.0)
        focus = (0.5, 0.55)
    else:
        W, H = 1080, 1920
        bar = 0
        # Drift from the left of the plate toward the spoon with a slow push-in.
        k0 = (330.0, sh / 2, sh * 9 / 16)
        k1 = (470.0, 590.0, 860 * 9 / 16)
        focus = (0.5, 0.5)

    graded = grade(src)
    # Soft background for the shallow-focus falloff.
    blurred = graded.filter(ImageFilter.GaussianBlur(5))

    # Precomputed per-frame masks.
    r = radial(W, H, W * focus[0], H * focus[1], W * 0.62, H * 0.62)
    dof = np.clip((r - 0.55) / 0.6, 0, 1)[..., None]  # 0 = sharp, 1 = soft
    vign = (1 - 0.55 * np.clip((r - 0.35) / 0.9, 0, 1) ** 1.6)[..., None]

    rng = np.random.default_rng(7)
    frames = int(seconds * fps)

    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
        "-c:v", "libx264", "-preset", "slow", "-crf", "16",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path,
    ]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    for i in range(frames):
        t = ease(i / (frames - 1))
        cx, cy, cw = (lerp(a, b, t) for a, b in zip(k0, k1))
        ch = cw * H / W
        s = cw / W  # source pixels per output pixel
        x0, y0 = cx - cw / 2, cy - ch / 2
        affine = (s, 0, x0, 0, s, y0)

        sharp = np.asarray(graded.transform((W, H), Image.AFFINE, affine, Image.BICUBIC), np.float32)
        soft = np.asarray(blurred.transform((W, H), Image.AFFINE, affine, Image.BICUBIC), np.float32)
        f = sharp * (1 - dof) + soft * dof

        # Drifting warm candle-light glow, with a gentle flicker.
        gx = W * lerp(0.25, 0.7, i / frames)
        gy = H * 0.3
        flick = 0.07 + 0.012 * np.sin(i * 0.37) + 0.008 * np.sin(i * 0.91)
        g = np.exp(-radial(W, H, gx, gy, W * 0.45, H * 0.45) ** 2)[..., None]
        f = f + g * flick * np.array([255, 170, 90], np.float32)

        f = f * vign
        f = f + rng.normal(0, 4.0, (H, W, 1)).astype(np.float32)  # film grain

        # Fade in / out.
        fade = min(1.0, i / (fps * 1.2), (frames - 1 - i) / (fps * 1.2))
        f = f * fade

        if bar:
            f[:bar] = 0
            f[-bar:] = 0

        enc.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes())

    enc.stdin.close()
    enc.wait()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--format", choices=["wide", "vertical"], default="wide")
    ap.add_argument("--seconds", type=float, default=12)
    ap.add_argument("--fps", type=int, default=30)
    a = ap.parse_args()
    render(a.src, a.out, a.format, a.seconds, a.fps)
