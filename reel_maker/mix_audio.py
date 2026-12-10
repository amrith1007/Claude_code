"""Mix the reel's audio: trimmed, loudness-normalised speech over a song bed.

The song is started so that its drop (first hit at SONG_DROP seconds, found with
find_drop.py) lands exactly on the cut to the logo end card.

Usage: python mix_audio.py SONG_DROP_SECONDS   (work folder: $REEL_WORK or ./work)
Then mux:  ffmpeg -i work/out/video_only.mp4 -i work/out/mix.wav -c:v copy -c:a aac -shortest reel.mp4
"""
import os, sys, numpy as np, soundfile as sf, subprocess
D = os.environ.get("REEL_WORK", os.path.join(os.path.dirname(os.path.abspath(__file__)), "work"))
os.makedirs(f"{D}/out", exist_ok=True)
SR = 44100
S0, S1, CARD = 0.62, 15.95, 3.8
FPS = 30
CUT = int(round((S1 - S0) * FPS)) / FPS        # out-time of the logo cut (frame accurate)
TOT = CUT + int(round(CARD * FPS)) / FPS
SONG_DROP = float(sys.argv[1]) if len(sys.argv) > 1 else 79.08   # first hit of the drop
SONG_IN = SONG_DROP - CUT

subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(S0), "-t", str(S1 - S0), "-i", f"{D}/raw/clean30.mp4",
                "-ac", "1", "-ar", str(SR), "-af", "highpass=f=80,loudnorm=I=-15:TP=-1.5:LRA=9", f"{D}/out/speech.wav"], check=True)
sp, _ = sf.read(f"{D}/out/speech.wav")
n = int(round(TOT * SR))
speech = np.zeros(n); L = min(len(sp), int(CUT * SR)); speech[:L] = sp[:L]
f = int(0.04 * SR); speech[:f] *= np.linspace(0, 1, f)
g = int(0.06 * SR); speech[L - g:L] *= np.linspace(1, 0, g)

song, _ = sf.read(f"{D}/song.wav")
i0 = int(round(SONG_IN * SR))
mus = song[i0:i0 + n]

t = np.arange(n) / SR
MUSIC_DB, DROP_DB = -18.5, -19.8               # music gain under the speech / on the logo
gain_db = np.where(t < CUT, MUSIC_DB, DROP_DB)
gain = 10 ** (gain_db / 20)
fi = int(0.4 * SR); gain[:fi] *= np.linspace(0, 1, fi)
fo = int(1.1 * SR); gain[-fo:] *= np.linspace(1, 0, fo) ** 1.6
mus = mus * gain[:, None]

mix = mus + speech[:, None]
peak = np.abs(mix).max()
if peak > 0.97: mix *= 0.97 / peak
sf.write(f"{D}/out/mix.wav", mix, SR)
print(f"song in at {SONG_IN:.3f}s, cut at {CUT:.3f}s, total {TOT:.3f}s, peak {peak:.2f}")
