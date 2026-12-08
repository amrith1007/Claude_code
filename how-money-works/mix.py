"""Announcer (PA treatment) + music box score + foley → out/mix.wav"""
import sys, os, json, numpy as np, soundfile as sf
from scipy.signal import resample_poly, fftconvolve
from scipy.ndimage import maximum_filter1d, uniform_filter1d
HERE = os.path.dirname(os.path.abspath(__file__)); LIB = os.environ.get('LIB', os.path.join(HERE, '../..'))
sys.path.insert(0, os.path.join(LIB, 'core/audio'))
import sfx
from sfx import SR, t_, env_exp, bp, lp, hp, noise, norm
def add(buf, x, at, g=1.0):
    s = int(round(at * SR)); e = min(len(buf), s + len(x))
    if e > s: buf[s:e] += x[:e - s] * g
rng = np.random.default_rng(42)
E = json.load(open(os.path.join(HERE, 'events.json'))); DUR = E['dur']; N = int(DUR * SR); tt = np.arange(N) / SR
mtof = lambda m: 440 * 2 ** ((m - 69) / 12)

# ---------- hall impulse response (synthetic): the announcement fills a big empty room
d = 1.6; ir = noise(d) * np.exp(-t_(d) / 0.38); ir = lp(ir, 5000); ir[0] = 0; ir /= np.abs(ir).max()
def hall(x, wet):
    y = fftconvolve(x, ir)[:len(x)]; y /= (np.abs(y).max() + 1e-9); return x + wet * y * np.abs(x).max()

# ---------- announcer: band-limited PA, light drive, slapback, hall
lines = json.load(open(os.path.join(HERE, 'lines.json')))
vo = np.zeros(N); vad = np.zeros(N)
for L in lines:
    y, sr = sf.read(os.path.join(HERE, 'voices', L['id'] + '.wav'))
    if y.ndim > 1: y = y.mean(1)
    y = resample_poly(y, SR, sr); y = y / (np.abs(y).max() + 1e-9)
    y = bp(y, 260, 5200, 3); y = np.tanh(y * 2.2) / np.tanh(2.2)               # PA horn: no lows, no air, a little drive
    y = sfx.compress(y, thr=.3, ratio=3, att=.003, rel=.1)
    y = np.concatenate([y, np.zeros(int(1.8 * SR))])
    slap = np.zeros_like(y); k = int(.11 * SR); slap[k:] = y[:-k] * .22         # second speaker down the hall
    y = hall(y + slap, .30); y = norm(y, .9)
    s = int(L['t'] * SR); e = min(N, s + len(y)); vo[s:e] += y[:e - s] * .75; vad[s:s + int(len(y) - 1.6 * SR)] = 1
vad = uniform_filter1d(maximum_filter1d(vad, int(.2 * SR)), int(.3 * SR)); duck = 1 - .6 * vad

# ---------- chime: three soft bell tones up, through the same PA hall
def bell(m, d=1.4):
    s = t_(d); f = mtof(m)
    return sum(a * np.sin(2 * np.pi * f * r * s) * np.exp(-s / tau) for r, a, tau in [(1, 1, .7), (2.0, .35, .35), (3.01, .15, .2), (4.2, .08, .1)])
def chime():
    x = np.zeros(int(2.6 * SR))
    for i, m in enumerate((76, 79, 83)): b = bell(m); s = int(i * .26 * SR); x[s:s + len(b)] += b * (1 - .1 * i)
    x = bp(x, 300, 6000); return norm(hall(x, .4), .8)

# ---------- score: a music box in A minor, 3/4 at 96 bpm, over a low drone and a clock tick
BEAT = 60 / 96
def mbox(m, v=1):
    d = 1.6; s = t_(d); f = mtof(m)
    x = sum(a * np.sin(2 * np.pi * f * r * s) * np.exp(-s / tau) for r, a, tau in [(1, 1, .55), (3.0, .25, .12), (5.4, .1, .05)])
    return x * v
mus = np.zeros(N)
MEL = [69, 72, 76, 74, 72, 71, 69, 71, 72, 64, 69, 71, 72, 74, 76, 72, 74, 71]          # original phrase, 6 bars of 3/4
t = 6.0; i = 0
while t < 49.0:
    if not (13.0 < t < 14.4 or 23.0 < t < 24.4 or 36.5 < t < 37.9 or 44.5 < t < 45.9):   # rests under each chime
        m = MEL[i % len(MEL)]; add(mus, mbox(m, .30 if i % 3 == 0 else .2), t)
        if i % 3 == 0: add(mus, mbox(m - 24, .12), t)
    t += BEAT; i += 1
drone = (np.sin(2 * np.pi * mtof(45) * tt) + .4 * np.sin(2 * np.pi * mtof(52) * tt) + .2 * np.sin(2 * np.pi * mtof(57) * tt + 1))
denv = np.clip(tt / 3, 0, 1) * (1 - np.clip((tt - 48.6) / .8, 0, 1)) * (1 + .5 * np.clip((tt - 40) / 8, 0, 1))
mus += lp(drone, 900) * denv * .06
for k in range(int(49 / .5)):                                                              # the clock
    s = t_(.025); tk = np.sin(2 * np.pi * 2900 * s) * env_exp(.025, .004) + hp(noise(.025), 5000) * env_exp(.025, .001) * .4
    add(mus, tk * (.10 if k % 2 else .14), k * .5)
end = sum(mbox(m, .25) for m in (57, 64, 69, 72, 76)); add(mus, end * 1.0, 52.6); add(mus, bell(81, 3.0) * .2, 52.6)

# ---------- foley
def clink(silver=False):
    d = .35; s = t_(d); p = .9 + rng.random() * .2
    fr = [(4180, .6, .09), (6230, .4, .05), (2890, .5, .12), (9100, .2, .03)]
    x = sum(a * np.sin(2 * np.pi * f * p * (1.08 if silver else 1) * s + rng.random() * 6) * np.exp(-s / tau) for f, a, tau in fr)
    x += hp(noise(d), 3000) * env_exp(d, .002) * .5
    return norm(x)
def coinland():
    x = np.zeros(int(1.4 * SR))
    for k, (dt, g) in enumerate([(0, 1), (.17, .55), (.29, .35), (.37, .22), (.43, .14)]): c = clink(); s = int(dt * SR); x[s:s + len(c)] += c * g
    s = t_(1.0); x[:len(s)] += np.sin(2 * np.pi * 2350 * s) * np.exp(-s / .45) * .15                 # the spin's ring
    return norm(x)
def thud(v=1):
    d = .25; s = t_(d); return norm(np.sin(2 * np.pi * 120 * s) * env_exp(d, .04) + bp(noise(d), 200, 1500) * env_exp(d, .01) * .5) * v
def bigcoin():
    d = 4.0; s = t_(d)
    x = np.sin(2 * np.pi * 48 * s * (1 - .1 * s)) * np.exp(-s / .5) * 1.2 + lp(noise(d), 300) * env_exp(d, .05) * .6
    x += sum(a * np.sin(2 * np.pi * f * s) * np.exp(-s / tau) for f, a, tau in [(612, .5, 1.6), (1530, .35, 1.0), (2740, .25, .6), (3990, .15, .4)])
    wob = 1 + .3 * np.sin(2 * np.pi * (6 + 10 * np.exp(-s)) * s) * np.exp(-s / 1.2)                     # a coin settling on its edge
    return norm(x * wob)
fol = np.zeros(N)
for e in E['ev']:
    ty = e['type']
    if ty == 'chime': add(fol, chime() * .32, e['t'])
    elif ty == 'clink': add(fol, clink(e.get('silver', False)) * .16 * e.get('g', 1), e['t'])
    elif ty == 'coinland': add(fol, coinland() * .32, e['t'])
    elif ty == 'hop': add(fol, thud(.4) * .3, e['t'])
    elif ty == 'thud': add(fol, thud() * .35, e['t'])
    elif ty == 'bigcoin': add(fol, bigcoin() * .6, e['t'])
    elif ty == 'whoosh': add(fol, sfx.whoosh(.7) * .15, e['t'])
room = lp(noise(DUR)[:N], 400); room = room / np.sqrt(np.mean(room ** 2)) * 10 ** (-56 / 20)

mono = mus * duck * .55 + fol + vo + room
st = np.stack([mono, mono], 1)
st[:, 0] += hall(mus * duck * .55, .5)[:N] * .15; st[:, 1] -= hall(mus * duck * .55, .5)[:N] * .15      # a little width on the music
for c in range(2): st[:, c] = sfx.limit(st[:, c], .95)
assert np.isfinite(st).all()
os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
sf.write(os.path.join(HERE, 'out', 'mix.wav'), st.astype(np.float32), SR, subtype='FLOAT')
db = lambda x: 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)
for L in lines:
    s = int(L['t'] * SR); e = s + int(2 * SR); print(L['id'], 'voice %.1f  music %.1f' % (db(vo[s:e]), db((mus * duck * .55)[s:e])))
