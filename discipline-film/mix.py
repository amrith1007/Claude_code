"""Mix: score + voice-over + print foley + the exception's sine glide → out/mix.wav
Run events.mjs first (events.json). Foley is dry and close, no reverb (STYLE.md §7)."""
import sys, os, json, numpy as np, soundfile as sf
from scipy.signal import resample_poly
from scipy.ndimage import maximum_filter1d, uniform_filter1d
HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('LIB', os.path.join(HERE, '../..'))
sys.path.insert(0, os.path.join(LIB, 'core/audio'))
import sfx
from sfx import SR, t_, env_exp, bp, lp, hp, noise, norm, add

rng = np.random.default_rng(365)
ev = json.load(open(os.path.join(HERE, 'events.json')))
DUR = ev['dur']; N = int(DUR * SR)

def type_clack(v=1.0, big=False):
    d = .12 if big else .07; tt = t_(d); p = .92 + rng.random() * .16
    x = hp(noise(d), 2500) * env_exp(d, .0012) * .9
    x += sum(a * np.sin(2 * np.pi * f * p * tt + rng.random() * 6) * env_exp(d, tau) for f, a, tau in [(3300, .45, .010), (5100, .25, .006), (1250, .35, .016)])
    x += np.sin(2 * np.pi * (140 if big else 420) * p * tt) * env_exp(d, .03 if big else .012) * (.9 if big else .35)
    return norm(x) * v
def rule_line(v=1.0):
    d = .05; return norm(bp(noise(d), 3000, 9000) * np.sin(np.pi * t_(d) / d) ** 2) * v
def paper(v=1.0):
    d = .25; tt = t_(d)
    return norm(lp(noise(d), 900) * env_exp(d, .03) + np.sin(2 * np.pi * 110 * tt) * env_exp(d, .04) * .6 + hp(noise(d), 3000) * env_exp(d, .006) * .4) * v
def thunk(v=1.0):
    d = .12; tt = t_(d)
    return norm(np.sin(2 * np.pi * 95 * tt) * env_exp(d, .025) + bp(noise(d), 300, 1500) * env_exp(d, .006) * .6) * v
def slide(v=1.0, d=.25):
    tt = t_(d); return norm(bp(noise(d), 700, 5000) * np.sin(np.pi * tt / d) ** 1.5) * v
def snap(v=1.0):
    d = .05; tt = t_(d); p = .9 + rng.random() * .2
    return norm(hp(noise(d), 1500) * env_exp(d, .002) + np.sin(2 * np.pi * 1900 * p * tt) * env_exp(d, .007) * .6 + np.sin(2 * np.pi * 620 * p * tt) * env_exp(d, .01) * .4) * v
def thump(v=1.0):
    d = .5; tt = t_(d)
    return norm(np.sin(2 * np.pi * 58 * tt * (1 - .25 * tt)) * env_exp(d, .09) + lp(noise(d), 250) * env_exp(d, .02) * .4) * v

FOLEY = {
    'clackBig': (lambda e: type_clack(big=True), .34), 'clack': (lambda e: type_clack(), .16),
    'rule': (lambda e: rule_line(), .08), 'paper': (lambda e: paper(), .32), 'thunk': (lambda e: thunk(), .30),
    'slide': (lambda e: slide(d=e.get('d', .25)), .12), 'snap': (lambda e: snap(), .30), 'thump': (lambda e: thump(), .50),
}
fol = np.zeros((N, 2))
for e in ev['ev']:
    if e['type'] not in FOLEY: continue
    fn, gain = FOLEY[e['type']]
    add(fol, fn(e).astype(np.float64), e['t'], gain * e.get('g', 1), pan=float(rng.uniform(-.25, .25)))

# room tone: faint, dry paper room
room = lp(sfx.brown(DUR) if hasattr(sfx, 'brown') else noise(DUR), 600)[:N]
room = np.pad(room, (0, max(0, N - len(room))))[:N]
room = room / (np.sqrt(np.mean(room ** 2)) + 1e-9) * 10 ** (-52 / 20)
fol += room[:, None]

# the exception sings: a sine whose pitch follows its height, panned with its x
dots = [e for e in ev['ev'] if e['type'] == 'dot']
glide = np.zeros((N, 2))
if dots:
    ts = np.array([e['t'] for e in dots]); ys = np.array([e['y'] for e in dots]); xs = np.array([e['x'] for e in dots]); sq = np.array([e['sq'] for e in dots])
    tt = np.arange(N) / SR
    on = np.zeros(N); gap = np.diff(ts) > .1
    segs = np.split(np.arange(len(ts)), np.where(gap)[0] + 1)
    for sgi in segs:
        a, b = ts[sgi[0]], ts[sgi[-1]] + 1 / 24
        m = (tt >= a) & (tt < b); on[m] = 1
    f = 2 ** ((540 - np.interp(tt, ts, ys)) / 520) * 587.3          # D5 at mid-frame, higher when the dot is higher
    ph = np.cumsum(2 * np.pi * f / SR)
    vib = 1 + .004 * np.sin(2 * np.pi * 5.2 * tt)
    x = np.sin(ph * vib) + .12 * np.sin(2 * ph)
    env = uniform_filter1d(on, int(.12 * SR)) * (1 - np.interp(tt, ts, sq) * .0)
    pan = np.clip(np.interp(tt, ts, xs) / 1920 * 2 - 1, -.8, .8)
    x = x * env * .07
    glide[:, 0] = x * np.sqrt((1 - pan) / 2); glide[:, 1] = x * np.sqrt((1 + pan) / 2)

# voice-over: high-pass, compress, then place
lines = json.load(open(os.path.join(HERE, 'lines.json')))
vo = np.zeros((N, 2)); vad = np.zeros(N)
for L in lines:
    y, sr = sf.read(os.path.join(HERE, 'voices', L['id'] + '.wav'))
    if y.ndim > 1: y = y.mean(1)
    y = resample_poly(y, SR, sr); y = hp(y, 90); y = sfx.compress(y / (np.abs(y).max() + 1e-9), thr=.3, ratio=3, att=.003, rel=.1)
    y = norm(y, .9); add(vo, y, L['t'], .72)
    s = int(L['t'] * SR); vad[s:s + len(y)] = 1
vad = maximum_filter1d(vad, size=int(.16 * SR)); vad = uniform_filter1d(vad, size=int(.25 * SR))
duck = 1 - .68 * vad                                                 # ≈ −10 dB under the voice

mus, msr = sf.read(os.path.join(HERE, 'music', 'score.wav')); assert msr == SR
mus = mus[:N] if len(mus) >= N else np.pad(mus, ((0, N - len(mus)), (0, 0)))
mus = mus * duck[:, None] * .62
glide = glide * (1 - .5 * vad)[:, None]

mix = mus + vo + fol + glide
for c in range(2): mix[:, c] = sfx.limit(mix[:, c], .95)
assert np.isfinite(mix).all()
os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
sf.write(os.path.join(HERE, 'out', 'mix.wav'), mix.astype(np.float32), SR, subtype='FLOAT')
db = lambda x: 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)
print('peak %.2f dBFS' % (20 * np.log10(np.abs(mix).max())))
for L in lines:
    s = int(L['t'] * SR); e = s + int(sf.info(os.path.join(HERE, 'voices', L['id'] + '.wav')).duration * SR)
    print(f"{L['id']} voice {db(vo[s:e]):6.1f}  music {db(mus[s:e]):6.1f}  (voice − music {db(vo[s:e]) - db(mus[s:e]):4.1f} dB)")
for a, b in [(0, 8), (8, 18), (18, 26), (26, 28), (28, 34), (34, 38), (38, 44)]:
    s, e = int(a * SR), int(b * SR); print(f'{a:>2}-{b:<2} mix {db(mix[s:e]):6.1f}  music {db(mus[s:e]):6.1f}  foley {db(fol[s:e]):6.1f}  glide {db(glide[s:e]):6.1f}')
