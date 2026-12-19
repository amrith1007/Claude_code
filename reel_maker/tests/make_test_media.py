"""Synthetic test media for reel_maker (no real footage needed).

Makes, in OUT_DIR:
  speech_ui.mp4     1568x720 "screen recording": 16:9 picture with grey UI side panels (v11-like)
  speech_phone.mp4  1080x2340 portrait phone recording: 16:9 picture between black bars with UI text
  song.wav          45 s synthetic track: groove, a fake loudness bump at 12 s (no gap),
                    a near-silent gap, then the real drop with its first kick at exactly DROP_AT s
  logo.png          1080x1920 end card

The "speaker" is scikit-image's public-domain astronaut photo swaying left/right, voiced by espeak-ng.
Usage: python tests/make_test_media.py OUT_DIR
"""
import os, subprocess, sys
import numpy as np, soundfile as sf
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from skimage import data

DROP_AT = 31.0
SCRIPT = [
    "Hi everyone, welcome back to the channel.",
    "Today I want to talk about something people ask me all the time.",
    "Um, so, let me get into it.",
    "To be successful at anything, the truth is you don't have to be special.",
    "You just have to be what most people aren't.",
    "Consistent, determined, and willing to work for it.",
    "No shortcuts.",
    "Anyway, that's what I wanted to share with you today.",
    "Let me know what you think in the comments below.",
]


def speech(out_wav):
    parts, sr = [], 22050
    for i, s in enumerate(SCRIPT):
        tmp = out_wav + f".{i}.wav"
        subprocess.run(["espeak-ng", "-v", "en-us", "-s", "150", "-w", tmp, s], check=True)
        a, sr = sf.read(tmp); os.remove(tmp)
        parts += [a, np.zeros(int(sr * 0.45))]
    a = np.concatenate([np.zeros(int(sr * 0.6))] + parts)
    sf.write(out_wav, a / np.abs(a).max() * 0.7, sr)
    return len(a) / sr


def picture_frames(dur, fps=30, w=1280, h=720, sway=110):
    """Yield 16:9 frames: astronaut on a studio-like background, swaying, with slight camera noise."""
    ast = Image.fromarray(data.astronaut())                      # 512x512
    person = ast.resize((640, 640), Image.LANCZOS)
    yy, xx = np.mgrid[0:h, 0:w]
    bg = np.stack([40 + 30 * xx / w, 45 + 20 * yy / h, 60 + 40 * (1 - yy / h)], -1).astype(np.uint8)
    bg = Image.fromarray(bg).filter(ImageFilter.GaussianBlur(3))
    rng = np.random.default_rng(0)
    for i in range(int(dur * fps)):
        t = i / fps
        fr = bg.copy()
        x = int(w / 2 - 320 + sway * np.sin(t * 0.7))
        fr.paste(person, (x, h - 640 + int(6 * np.sin(t * 3))))
        a = np.asarray(fr, np.int16) + rng.integers(-3, 4, (h, w, 1))
        yield np.clip(a, 0, 255).astype(np.uint8)


def encode(frames, size, wav, out):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}",
                          "-r", "30", "-i", "-", "-i", wav, "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
                          "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", out], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(f.tobytes())
    p.stdin.close(); p.wait()


def ui_frames(dur):
    """1568x720: picture at x=144, grey UI panels left and right with icons and text."""
    font = ImageFont.load_default(size=22)
    for k, fr in enumerate(picture_frames(dur)):
        c = Image.new("RGB", (1568, 720), (38, 38, 42))
        d = ImageDraw.Draw(c)
        for j in range(6):
            d.rounded_rectangle((30, 60 + j * 105, 114, 144 + j * 105), 14, fill=(70, 70, 78))
            d.ellipse((1454, 60 + j * 105, 1538, 144 + j * 105), fill=(90, 90, 100))
        d.text((20, 690), f"REC 00:{k // 30:02d}", fill=(230, 60, 60), font=font)
        c.paste(Image.fromarray(fr), (144, 0))
        yield np.asarray(c)


def phone_frames(dur):
    """1080x2340 portrait: picture scaled to 1080x608 at y=866, black bars with white UI text."""
    font = ImageFont.load_default(size=44)
    for fr in picture_frames(dur):
        c = Image.new("RGB", (1080, 2340), (0, 0, 0))
        d = ImageDraw.Draw(c)
        d.text((40, 90), "9:41", fill="white", font=font)
        d.text((40, 640), "@speaker  -  Daily motivation", fill="white", font=font)
        d.text((40, 1700), "Like   Comment   Share", fill=(200, 200, 200), font=font)
        d.rounded_rectangle((40, 2150, 1040, 2260), 30, outline="white", width=4)
        c.paste(Image.fromarray(fr).resize((1080, 608), Image.LANCZOS), (0, 866))
        yield np.asarray(c)


def song(out):
    sr, dur, bpm = 44100, 45.0, 128
    n = int(sr * dur); t = np.arange(n) / sr; y = np.zeros(n)
    beat = 60 / bpm
    def kick(at, amp):
        i = int(at * sr); L = int(0.35 * sr)
        if i + L > n: return
        tt = np.arange(L) / sr
        y[i:i + L] += amp * np.sin(2 * np.pi * (50 + 90 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 9)
    def hat(at, amp):
        i = int(at * sr); L = int(0.05 * sr)
        if i + L > n: return
        y[i:i + L] += amp * np.random.default_rng(i).normal(0, 1, L) * np.exp(-np.arange(L) / sr * 80)
    pad = 0.08 * (np.sin(2 * np.pi * 220 * t) + np.sin(2 * np.pi * 277.2 * t) + np.sin(2 * np.pi * 329.6 * t))
    gap0 = DROP_AT - 0.8
    env = np.where(t < gap0, 1.0, 0.0) + np.where(t >= DROP_AT, 1.0, 0.0)
    env = np.convolve(env, np.ones(441) / 441, "same")
    y += pad * env
    bt = 0.0
    while bt < dur:                                      # groove: hats always, soft kicks before 12 s
        if bt < gap0 or bt >= DROP_AT: hat(bt + beat / 2, 0.12)
        if bt < 12: kick(bt, 0.25)
        elif bt < gap0: kick(bt, 0.45)                      # fake bump at 12 s: louder, but no gap
        bt += beat
    bt = DROP_AT
    while bt < dur:                                      # the drop: heavy kicks + sub bass
        kick(bt, 0.95); bt += beat
    sub = 0.35 * np.sin(2 * np.pi * 55 * t) * (t >= DROP_AT)
    y += sub
    y = np.tanh(y * 1.2) * 0.8
    sf.write(out, np.stack([y, y], 1), sr)


def logo(out):
    c = Image.new("RGB", (1080, 1920), "white")
    d = ImageDraw.Draw(c)
    d.ellipse((340, 680, 740, 1080), fill=(20, 20, 20))
    d.text((540, 1180), "TEST BRAND", fill=(20, 20, 20), font=ImageFont.load_default(size=80), anchor="mm")
    c.save(out)


if __name__ == "__main__":
    od = sys.argv[1]; os.makedirs(od, exist_ok=True)
    wav = f"{od}/speech_voice.wav"
    dur = speech(wav)
    encode(ui_frames(dur), (1568, 720), wav, f"{od}/speech_ui.mp4")
    encode(phone_frames(dur), (1080, 2340), wav, f"{od}/speech_phone.mp4")
    # plain 1080p (nothing to crop), full-screen portrait, and 4:3 letterboxed in 16:9 with black bars
    encode((np.asarray(Image.fromarray(f).resize((1920, 1080), Image.LANCZOS)) for f in picture_frames(dur)),
           (1920, 1080), wav, f"{od}/speech_plain1080.mp4")
    encode(picture_frames(dur, w=720, h=1280, sway=30), (720, 1280), wav, f"{od}/speech_portrait.mp4")
    def boxed():
        for f in picture_frames(dur, w=960, h=720, sway=60):
            c = np.zeros((720, 1280, 3), np.uint8); c[:, 160:1120] = f; yield c
    encode(boxed(), (1280, 720), wav, f"{od}/speech_4x3_pillarbox.mp4")
    song(f"{od}/song.wav")
    logo(f"{od}/logo.png")
    print(f"speech {dur:.1f}s, drop at {DROP_AT}s ->", od)
