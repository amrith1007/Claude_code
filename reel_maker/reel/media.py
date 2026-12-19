"""Probe inputs, find the real picture inside a recording, and make the normalised working copy.

The working copy (clean30.mp4) is the active picture only, at 30 fps, scaled to "work pixels"
(see config): landscape pictures become 720 px tall, portrait ones 1072 px wide. That keeps
every later number (band crop, close-up size, sharpening radii) the same as the v11 setup,
whatever the input resolution.
"""
import json, subprocess
import numpy as np
from . import config


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def probe(path):
    """Display size (rotation applied), duration, fps and whether there is an audio stream."""
    out = run([config.FFPROBE, "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
              capture_output=True).stdout
    d = json.loads(out)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    info = dict(duration=float(d["format"].get("duration", 0) or 0), has_audio=a is not None, has_video=v is not None)
    if v:
        w, h = int(v["width"]), int(v["height"])
        rot = 0
        for sd in v.get("side_data_list", []) or []:
            if "rotation" in sd: rot = int(float(sd["rotation"]))
        rot = int(v.get("tags", {}).get("rotate", rot))
        if abs(rot) % 180 == 90: w, h = h, w
        num, den = (v.get("avg_frame_rate") or v.get("r_frame_rate") or "30/1").split("/")
        info.update(width=w, height=h, fps=float(num) / max(float(den), 1) if float(num) else 30.0)
        if not info["duration"]: info["duration"] = float(v.get("duration", 0) or 0)
    return info


def sample_frames(path, n, width, duration=None, size=None):
    """n frames spread over the clip, scaled to `width` (even height). Returns (frames, (aw, ah))."""
    info = probe(path) if size is None or duration is None else dict(width=size[0], height=size[1], duration=duration)
    w, h, dur = info["width"], info["height"], info["duration"]
    aw = width; ah = int(round(width * h / w / 2)) * 2
    frames = []
    for k in range(n):
        t = dur * (k + 0.5) / n
        raw = run([config.FFMPEG, "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1",
                   "-vf", f"scale={aw}:{ah}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        if len(raw) == aw * ah * 3:
            frames.append(np.frombuffer(raw, np.uint8).reshape(ah, aw, 3))
    return np.array(frames), (aw, ah)


# ---------------------------------------------------------------- active picture detection
BLACK = 24          # luma below this in every sampled frame = letterbox / pillarbox bar


def _edge_profile(Y, cols):
    """For each boundary between neighbouring columns (cols=True) or rows, the fraction of lines
    crossing it with a strong step, mixed from its worst and average frame. A picture/UI
    boundary is a step that spans the whole frame in every frame."""
    if cols:
        frac = (np.abs(np.diff(Y, axis=2)) > 10).mean(1)              # (frames, aw-1)
    else:
        frac = (np.abs(np.diff(Y, axis=1)) > 10).mean(2)              # (frames, ah-1)
    return frac.min(0) * 0.5 + frac.mean(0) * 0.5


def _boundaries(edge, black_line, limit):
    """Candidate cut positions along one axis: strong full-length edges and black/non-black flips."""
    c = set()
    for i in range(1, len(edge) - 1):
        if edge[i] > 0.45 and edge[i] >= edge[i - 1] and edge[i] >= edge[i + 1]:
            c.add(i + 1)
    flips = np.nonzero(np.diff(black_line.astype(np.int8)))[0] + 1
    c.update(int(f) for f in flips)
    return sorted(x for x in c if 0 < x < limit)


def detect_active_area(path, info=None, log=print):
    """Return (x, y, w, h) of the real picture in display pixels.

    Looks at ~16 frames: drops black bars (dark in every frame), and strips bounded by a
    straight full-length edge whose content does not move (recorder / app UI), as long as the
    speaker stays inside. Falls back to the full frame."""
    from .segment import person_mask
    info = info or probe(path)
    W0, H0 = info["width"], info["height"]
    fr, (aw, ah) = sample_frames(path, 16, 640 if W0 >= H0 else 360, info["duration"], (W0, H0))
    if len(fr) < 3:
        return (0, 0, W0, H0)
    Y = (0.299 * fr[..., 0] + 0.587 * fr[..., 1] + 0.114 * fr[..., 2]).astype(np.float32)
    ymax = Y.max(0)
    motion = Y.std(0)
    black = ymax < BLACK
    person = np.mean([person_mask(f) > 0.5 for f in fr], 0)
    # picture noise level: motion of non-black pixels near the person
    pic = ~black
    ref = np.percentile(motion[pic], 60) if pic.any() else 1.0
    static_thr = float(np.clip(0.3 * ref, 0.25, 1.5))
    nonpic = black | (motion < static_thr)                            # pixels that look like bars/UI

    cols_black = black.mean(0) > 0.97
    rows_black = black.mean(1) > 0.97
    cx = _boundaries(_edge_profile(Y, True), cols_black, aw)
    cy = _boundaries(_edge_profile(Y, False), rows_black, ah)

    pm = person > 0.5
    ptot = pm.sum()
    if ptot < 0.002 * aw * ah:                                        # no person seen: only drop black bars
        pm = None

    def ok_strip(sl):
        s = nonpic[sl]
        return s.size > 0 and s.mean() > 0.9

    def keeps_person(x0, y0, x1, y1):
        return pm is None or pm[y0:y1, x0:x1].sum() >= 0.97 * ptot

    x0, y0, x1, y1 = 0, 0, aw, ah
    for x in cx:                                                       # left: innermost valid cut
        if x < aw * 0.45 and ok_strip(np.s_[:, :x]) and keeps_person(x, y0, x1, y1): x0 = max(x0, x)
    for x in reversed(cx):                                             # right
        if x > aw * 0.55 and ok_strip(np.s_[:, x:]) and keeps_person(x0, y0, x, y1): x1 = min(x1, x)
    for y in cy:                                                       # top
        if y < ah * 0.45 and ok_strip(np.s_[:y, x0:x1]) and keeps_person(x0, y, x1, y1): y0 = max(y0, y)
    for y in reversed(cy):                                             # bottom
        if y > ah * 0.55 and ok_strip(np.s_[y:, x0:x1]) and keeps_person(x0, y0, x1, y): y1 = min(y1, y)

    # back to display pixels, then snap each cut to the exact edge in full-resolution frames
    sx, sy = W0 / aw, H0 / ah
    full, _ = sample_frames(path, 4, W0, info["duration"], (W0, H0))
    YF = (0.299 * full[..., 0] + 0.587 * full[..., 1] + 0.114 * full[..., 2]).astype(np.float32)
    ex, ey = _edge_profile(YF, True), _edge_profile(YF, False)

    def snap(pos, scale, prof, inward):
        if pos in (0,):
            return 0
        c = int(round(pos * scale)); r = int(np.ceil(scale * 2))
        lo, hi = max(c - r, 1), min(c + r, len(prof))
        b = lo + int(np.argmax(prof[lo - 1:hi])) if hi > lo else c       # boundary between b-1 and b
        return b + 1 if inward > 0 else b - 1                              # one px inside, no seam

    X0 = snap(x0, sx, ex, +1); X1 = W0 if x1 >= aw else snap(x1, sx, ex, -1)
    Y0 = snap(y0, sy, ey, +1); Y1 = H0 if y1 >= ah else snap(y1, sy, ey, -1)
    X0, Y0 = int(np.ceil(X0 / 2) * 2), int(np.ceil(Y0 / 2) * 2)
    w, h = int((X1 - X0) // 2 * 2), int((Y1 - Y0) // 2 * 2)
    if w < 0.2 * W0 or h < 0.15 * H0 or not (0.4 < w / h < 2.8):
        log(f"active area looked wrong ({w}x{h}+{X0}+{Y0}); using the full frame")
        return (0, 0, W0 // 2 * 2, H0 // 2 * 2)
    return (X0, Y0, w, h)


def work_size(w, h):
    """Size of the normalised copy for a w x h picture (see module docstring)."""
    if w / h >= config.W / config.BH:                                  # wider than the band: fit height
        hh = config.WORK_WIDE_H
        return int(round(hh * w / h / 2)) * 2, hh
    ww = config.WORK_WIDE_W
    return ww, int(round(ww * h / w / 2)) * 2


def normalize(src, crop, out_video, out_wav16k):
    """Crop to the picture, scale to work pixels, 30 fps; plus 16 kHz mono wav for ASR."""
    x, y, w, h = crop
    ww, hh = work_size(w, h)
    run([config.FFMPEG, "-v", "error", "-y", "-i", src, "-vf", f"crop={w}:{h}:{x}:{y},scale={ww}:{hh},fps={config.FPS}",
         "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000", out_video])
    run([config.FFMPEG, "-v", "error", "-y", "-i", out_video, "-ac", "1", "-ar", "16000", out_wav16k])
    return ww, hh


def decode_frames(path, size, start, nframes):
    """Generator of RGB frames (work size) from `start` seconds, at the file's (30 fps) rate."""
    w, h = size
    p = subprocess.Popen([config.FFMPEG, "-v", "error", "-ss", f"{start}", "-i", path, "-frames:v", str(nframes),
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    n = w * h * 3
    try:
        for _ in range(nframes):
            buf = p.stdout.read(n)
            if len(buf) < n: break
            yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    finally:
        p.stdout.close(); p.wait()
