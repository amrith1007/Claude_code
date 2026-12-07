"""Master without ffmpeg 7: measure integrated loudness with ffmpeg's ebur128 (any version), apply the gain,
then a 4x-oversampled true-peak limiter at −1.2 dBTP. out/mix.wav → out/master.wav. Prints the gain used."""
import os, re, subprocess, sys, numpy as np, soundfile as sf
from scipy.signal import resample_poly
HERE = os.path.dirname(os.path.abspath(__file__)); TARGET = -14.0
def lufs(path):
    r = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', r)[-1])
src = os.path.join(HERE, 'out', 'mix.wav'); x, sr = sf.read(src)
for it in range(3):
    tmp = os.path.join(HERE, 'out', 'master.wav')
    I = lufs(src if it == 0 else tmp)
    if it and abs(I - TARGET) < .3: break
    y = (x if it == 0 else y) * 10 ** ((TARGET - I) / 20)
    ceil = 10 ** (-1.2 / 20)
    for _ in range(4):                               # true-peak: reduce gain where the 4x upsampled peak is over
        up = resample_poly(y, 4, 1, axis=0); pk = np.abs(up).max(1)
        over = np.maximum(pk / ceil, 1.0)
        g = 1 / np.maximum.reduceat(over, np.arange(0, len(over), 4))[:len(y)]
        from scipy.ndimage import minimum_filter1d, uniform_filter1d
        g = minimum_filter1d(g, int(.004 * sr)); g = np.minimum(g, uniform_filter1d(g, int(.004 * sr)))
        y = y * g[:, None]
        if np.abs(resample_poly(y, 4, 1, axis=0)).max() <= ceil: break
    sf.write(tmp, y.astype(np.float32), sr, subtype='FLOAT')
    print(f'pass {it}: measured {I:.2f} LUFS')
print('final', lufs(os.path.join(HERE, 'out', 'master.wav')), 'LUFS')
