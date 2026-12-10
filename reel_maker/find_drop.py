"""Find drops in a song: big jumps in loudness / bass energy.
Usage: python find_drop.py SONG.wav [AROUND_SECONDS]
Without AROUND, prints a 2 s loudness/bass overview and the biggest jumps.
With AROUND, prints bass level in 50 ms steps near that time; the drop's first hit is
where the bass level jumps (e.g. 49 -> 67)."""
import sys
import numpy as np, soundfile as sf

a, sr = sf.read(sys.argv[1]); m = a.mean(1) if a.ndim > 1 else a
def bass(x):
    f = np.abs(np.fft.rfft(x * np.hanning(len(x)))); fr = np.fft.rfftfreq(len(x), 1 / sr)
    return 20 * np.log10(f[(fr > 30) & (fr < 150)].sum() + 1e-9)
rms = lambda x: 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)

if len(sys.argv) > 2:
    c = float(sys.argv[2]); h = int(sr * 0.1)
    for t in np.arange(c - 2.5, c + 1.0, 0.05):
        i = int(t * sr); print(f"{t:7.2f}s  bass {bass(m[i:i + h]):5.0f}  rms {rms(m[i:i + h]):5.0f}")
else:
    h = sr // 2; n = len(m) // h
    db = np.array([rms(m[i * h:(i + 1) * h]) for i in range(n)])
    lo = np.array([bass(m[i * h:(i + 1) * h]) for i in range(n)])
    for i in range(0, n, 4):
        print(f"{i / 2:6.0f}s  rms {db[i:i + 4].mean():6.1f}  bass {lo[i:i + 4].mean():6.1f}")
    jumps = sorted(((db[i:i + 8].mean() - db[i - 8:i].mean(), i / 2) for i in range(8, n - 8)), reverse=True)
    print("biggest jumps (dB, s):", [(round(d, 1), t) for d, t in jumps[:10]])
