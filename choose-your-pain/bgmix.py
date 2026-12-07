"""Background music from the user's reference clip (bg/ref_music.wav), looped with a crossfade to the film length,
faded out; the film's sound effects (no drone) on top → out/mix.wav"""
import sys, os, json, numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__)); LIB = os.environ.get('LIB', os.path.join(HERE, '../..'))
sys.path.insert(0, os.path.join(LIB, 'core/audio'))
import sfx
from sfx import SR, add
ev = json.load(open(os.path.join(HERE, 'events.json'))); DUR = ev['dur'] + 0.3; N = int(DUR * SR)
m, sr = sf.read(os.path.join(HERE, 'bg', 'ref_music.wav')); assert sr == SR
XF = int(1.0 * SR)
# find the loop start in the second copy that best matches the end of the first (minimises the seam)
tail = m[-XF:, 0]; best, bi = -1e9, 0
for s in range(0, int(3 * SR), 480):
    c = np.dot(tail, m[s:s + XF, 0]) / (np.linalg.norm(m[s:s + XF, 0]) + 1e-9)
    if c > best: best, bi = c, s
music = m.copy()
while len(music) < N:
    nxt = m[bi:]; f = np.linspace(0, 1, XF)[:, None]
    seam = music[-XF:] * np.sqrt(1 - f) + nxt[:XF] * np.sqrt(f)
    music = np.concatenate([music[:-XF], seam, nxt[XF:]])
music = music[:N]
fo = int(1.6 * SR); music[-fo:] *= np.linspace(1, 0, fo)[:, None] ** 1.5
print('loop point %.2f s, match %.2f' % (bi / SR, best))
# sound effects from mix.py, without the pad
os.environ['NO_PAD'] = '1'
import importlib.util
spec = importlib.util.spec_from_file_location('fxmix', os.path.join(HERE, 'mix.py')); fx = importlib.util.module_from_spec(spec); spec.loader.exec_module(fx)
eff, _ = sf.read(os.path.join(HERE, 'out', 'mix.wav'))
eff = eff[:N] if len(eff) >= N else np.pad(eff, ((0, N - len(eff)), (0, 0)))
out = music * 1.0 + eff * 0.45
for c in range(2): out[:, c] = sfx.limit(out[:, c], .95)
sf.write(os.path.join(HERE, 'out', 'mix.wav'), out.astype(np.float32), SR, subtype='FLOAT')
print('ok')
