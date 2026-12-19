"""Song handling: find the drop, and mix the song under the speech so the drop's first hit
lands exactly on the cut to the end card.

Levels are set by loudness (ITU BS.1770, via pyloudnorm), not fixed gains, so any song works:
  speech            -> -15 LUFS (ffmpeg loudnorm, as in v11)
  music under speech -> MUSIC_UNDER dB below the speech
  music on the card  -> DROP_LIFT dB above that (the drop is "slightly louder")
Each section is measured on its own, so a quiet build-up and a loud drop end up at an even level.
"""
import os, subprocess
import numpy as np, soundfile as sf
from . import config

SR = 44100
SPEECH_LUFS = -15.0
MUSIC_UNDER = 10.0
DROP_LIFT = 1.5


def load_song(path, out_wav):
    """Any audio/video file -> 44.1 kHz stereo wav."""
    subprocess.run([config.FFMPEG, "-v", "error", "-y", "-i", path, "-vn", "-ac", "2", "-ar", str(SR), out_wav], check=True)
    a, _ = sf.read(out_wav, always_2d=True)
    return a


# ------------------------------------------------------------------ drop detection
def _bands(mono, hop):
    """Per-hop energy (dB): full band and bass (30-150 Hz), 4096-sample windows."""
    n = 4096
    win = np.hanning(n)
    fr = np.fft.rfftfreq(n, 1 / SR)
    bass_bins = (fr > 30) & (fr < 150)
    k = (len(mono) - n) // hop
    full, bass = np.empty(k), np.empty(k)
    for i in range(k):
        x = mono[i * hop:i * hop + n]
        f = np.abs(np.fft.rfft(x * win)) ** 2
        full[i] = 10 * np.log10(f.sum() + 1e-12)
        bass[i] = 10 * np.log10(f[bass_bins].sum() + 1e-12)
    return full, bass


def find_drops(song, min_before=0.0, card=config.CARD):
    """Candidate drops, best first: [(score, time_of_first_hit, info)].

    A drop = a near-silent (or much quieter) gap, then a sudden jump in bass energy that stays up.
    Score = bass jump + loudness after the hit + how deep the gap is; drops that leave room for
    the whole soundbite before them (t >= min_before) and the card after them are preferred."""
    mono = song.mean(1)
    hop = int(SR * 0.05)
    full, bass = _bands(mono, hop)
    dt = hop / SR
    med = np.median(full)
    full = np.maximum(full, med - 45)                           # digital silence counts as "very quiet", not -inf
    bass = np.maximum(bass, np.median(bass) - 45)
    for jb, jf in [(8, 4), (5, 2.5), (2.5, 1)]:                 # relax if the song has no clean drop
        out = _candidates(full, bass, dt, med, jb, jf)
        if out: break
    if not out:
        i = int(np.argmax(np.convolve(np.diff(bass), np.ones(10), "same")))
        out = [[0.0, max(i, 1)]]
    return _rank(out, mono, dt, min_before, card)


def _candidates(full, bass, dt, med, jb, jf):
    out = []
    for i in range(int(1.0 / dt), len(full) - int(1.0 / dt)):
        pre = slice(i - int(0.6 / dt), i)                       # gap window
        post = slice(i + 1, i + 1 + int(1.5 / dt))              # what follows
        jump_b = np.mean(bass[post]) - np.min(bass[pre])
        jump_f = np.mean(full[post]) - np.mean(full[pre])
        if jump_b < jb or jump_f < jf: continue
        gap = med - np.min(full[pre])                           # how far the gap dips below normal
        after = np.mean(full[post]) - med
        score = jump_b + 0.7 * jump_f + 0.6 * max(gap, 0) + 0.8 * after
        out.append([score, i])
    return out


def _rank(out, mono, dt, min_before, card):
    # keep local maxima at least 2 s apart
    out.sort(reverse=True)
    picked = []
    for sc, i in out:
        if all(abs(i - j) * dt > 2.0 for _, j in picked):
            picked.append((sc, i))
    res = []
    dur = len(mono) / SR
    for sc, i in picked[:8]:
        t = refine_hit(mono, i * dt)
        pen = 0.0
        if t < min_before: pen += 8 + (min_before - t)          # song would have to start late
        if dur - t < card: pen += 20                            # card would run out of song
        res.append((round(float(sc - pen), 2), round(float(t), 3), dict(raw_score=round(float(sc), 2))))
    res.sort(reverse=True)
    return res


def refine_hit(mono, around):
    """Exact first hit near `around`: first 2.5 ms step where the short-term level climbs to
    within 12 dB of the level that follows (transient start)."""
    h = int(SR * 0.0025)
    a0 = max(int((around - 0.6) * SR), 0); a1 = min(int((around + 0.9) * SR), len(mono))
    seg = mono[a0:a1]
    n = len(seg) // h
    lv = 10 * np.log10((seg[:n * h].reshape(n, h) ** 2).mean(1) + 1e-12)
    sm = np.convolve(lv, np.ones(4) / 4, "same")
    k0 = int(np.argmin(sm[: int(0.7 / 0.0025)]))               # deepest point of the gap
    post = np.percentile(sm[k0:], 90)
    above = np.nonzero(sm[k0:] >= post - 12)[0]
    k = k0 + (above[0] if len(above) else 0)
    while k > k0 and lv[k - 1] > lv[k0] + 6: k -= 1              # walk back to the very start of the rise
    return (a0 + k * h) / SR


# ------------------------------------------------------------------ mix
def _lufs(x):
    import pyloudnorm as pyln
    if len(x) < SR * 0.5: return -70.0
    v = pyln.Meter(SR).integrated_loudness(x)
    return v if np.isfinite(v) else -70.0


def mix(speech_src, s0, s1, song, drop_t, out_wav, card=config.CARD, fps=config.FPS, tmp_dir=None):
    """Write the reel's stereo mix. Returns a report dict with the measured levels."""
    tmp_dir = tmp_dir or os.path.dirname(out_wav)
    cut = int(round((s1 - s0) * fps)) / fps                     # out-time of the card cut (frame accurate)
    tot = cut + int(round(card * fps)) / fps
    sp_wav = os.path.join(tmp_dir, "speech.wav")
    subprocess.run([config.FFMPEG, "-v", "error", "-y", "-ss", str(s0), "-t", str(s1 - s0), "-i", speech_src,
                    "-ac", "1", "-ar", str(SR), "-af", f"highpass=f=80,loudnorm=I={SPEECH_LUFS}:TP=-1.5:LRA=9", sp_wav], check=True)
    sp, _ = sf.read(sp_wav)
    n = int(round(tot * SR))
    speech = np.zeros(n); L = min(len(sp), int(cut * SR)); speech[:L] = sp[:L]
    f = int(0.04 * SR); speech[:f] *= np.linspace(0, 1, f)
    g = int(0.06 * SR); speech[L - g:L] *= np.linspace(1, 0, g)

    song_in = drop_t - cut
    i0 = int(round(song_in * SR))
    mus = np.zeros((n, 2))
    src0, dst0 = max(i0, 0), max(-i0, 0)                         # song starts late if the drop is early
    take = min(n - dst0, len(song) - src0)
    mus[dst0:dst0 + take] = song[src0:src0 + take]

    ci = int(cut * SR)
    sp_lufs = _lufs(speech[:ci])
    under_t = sp_lufs - MUSIC_UNDER
    drop_t_lufs = under_t + DROP_LIFT
    pre_l = _lufs(mus[dst0:ci]) if ci - dst0 > SR else -70
    post_l = _lufs(mus[ci:ci + int(min(2.5, card - 1.2) * SR)])
    g_pre = np.clip(under_t - pre_l, -40, 12) if pre_l > -69 else 0.0
    g_post = np.clip(drop_t_lufs - post_l, -40, 12) if post_l > -69 else g_pre
    t = np.arange(n) / SR
    gain_db = np.where(t < cut, g_pre, g_post)
    xf = int(0.03 * SR)                                         # 30 ms gain crossfade at the cut
    gain_db[ci - xf:ci] = np.linspace(g_pre, g_post, xf)
    gain = 10 ** (gain_db / 20)
    fi = int(0.4 * SR); gain[dst0:dst0 + fi] *= np.linspace(0, 1, fi)
    fo = int(1.1 * SR); gain[-fo:] *= np.linspace(1, 0, fo) ** 1.6
    mus = mus * gain[:, None]

    out = mus + speech[:, None]
    peak = np.abs(out).max()
    if peak > 0.97: out *= 0.97 / peak
    sf.write(out_wav, out, SR)
    fin_sp = _lufs(speech[:ci] * (0.97 / peak if peak > 0.97 else 1))
    sc = 0.97 / peak if peak > 0.97 else 1
    rep = dict(song_in=round(song_in, 3), cut=round(cut, 3), total=round(tot, 3),
               speech_lufs=round(fin_sp, 1),
               music_under_lufs=round(_lufs(mus[dst0:ci] * sc), 1),
               music_drop_lufs=round(_lufs(mus[ci:ci + int(min(2.5, card - 1.2) * SR)] * sc), 1),
               gain_pre_db=round(float(g_pre), 1), gain_post_db=round(float(g_post), 1), peak=round(float(peak), 2))
    rep["music_below_speech_db"] = round(rep["speech_lufs"] - rep["music_under_lufs"], 1)
    rep["drop_lift_db"] = round(rep["music_drop_lufs"] - rep["music_under_lufs"], 1)
    return rep
