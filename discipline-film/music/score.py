"""Original score for DISCIPLINE: motorik pulse in D dorian, 120 bpm, all synthesis (numpy).
Picture and music share the grid: Mon..Sun = the 7 degrees of D dorian; every block that lands in the first month plays its day.
python music/score.py  → music/score.wav"""
import sys, os, json, numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
LIB = os.environ.get('LIB', os.path.join(ROOT, '../..'))
sys.path.insert(0, os.path.join(LIB, 'core/audio'))
from sfx import SR, t_, env_exp, bp, lp, hp, noise, norm, add

BEAT, BAR = .5, 2.0
DUR = 44.5; N = int(DUR * SR)
rng = np.random.default_rng(7)
mtof = lambda m: 440 * 2 ** ((m - 69) / 12)
DOR = [0, 2, 3, 5, 7, 9, 10]                   # D dorian degrees
deg = lambda d, base=62: base + DOR[d % 7] + 12 * (d // 7)

def kick(v=1):
    d = .32; tt = t_(d); f = 48 + 70 * np.exp(-tt / .025)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * env_exp(d, .11) + hp(noise(d), 3000) * env_exp(d, .002) * .25
    return norm(x) * v
def snare(v=1):
    d = .2; tt = t_(d)
    return norm(bp(noise(d), 1200, 6000) * env_exp(d, .05) + np.sin(2 * np.pi * 190 * tt) * env_exp(d, .04) * .7) * v
def hat(v=1, d=.04):
    return norm(hp(noise(d), 7000) * env_exp(d, d / 4)) * v
def tick(v=1):
    d = .03; tt = t_(d); return norm(np.sin(2 * np.pi * 3400 * tt) * env_exp(d, .004) + hp(noise(d), 6000) * env_exp(d, .001) * .4) * v
def bass(m, d, v=1):
    f = mtof(m); tt = t_(d)
    x = sum(a * np.sin(2 * np.pi * f * k * tt) for k, a in [(1, 1), (2, .55), (3, .35), (4, .15)])
    e = np.minimum(1, tt / .006) * np.exp(-tt / (d * .7)) * np.minimum(1, (d - tt) / .02)
    return lp(x * e, 1800) * v
def marimba(m, v=1, ring=1.0):
    f = mtof(m); d = .9 * ring; tt = t_(d); k = (440 / f) ** .3
    x = sum(a * np.sin(2 * np.pi * f * r * tt) * np.exp(-tt / (tau * k * ring)) for r, a, tau in [(1, 1, .45), (3.93, .32, .10), (9.2, .1, .03)])
    x += hp(noise(d), 2000) * env_exp(d, .002) * .15
    return x * v
def glock(m, v=1, d=1.8):
    f = mtof(m); tt = t_(d)
    return sum(a * np.sin(2 * np.pi * f * r * tt) * np.exp(-tt / tau) for r, a, tau in [(1, 1, .9), (2.76, .45, .3), (5.4, .2, .12), (8.93, .08, .06)]) * v
def pad(m, d, v=1, att=.4):
    f = mtof(m); tt = t_(d)
    x = np.sin(2 * np.pi * f * tt) + .25 * np.sin(2 * np.pi * 2 * f * tt + .3) + .1 * np.sin(2 * np.pi * 3 * f * tt)
    e = np.minimum(1, tt / att) * np.minimum(1, (d - tt) / .8)
    return x * e * v

S = {k: np.zeros((N, 2)) for k in ['drums', 'bass', 'mar', 'glock', 'pad']}
def put(stem, x, at, g=1, pan=0): add(S[stem], np.asarray(x, float), at, g, pan)

# ---- 0–8: the exception alone: a soft eighth-note tick, out after 7.0
for i in range(int(7.0 / .25)):
    t = i * .25; put('drums', tick(), t, .30 if i % 2 else .45, .3 if i % 4 == 1 else -.15)

# ---- chord roots per bar (bar = 2 s)
ROOTS = {4: 38, 5: 38, 6: 41, 7: 36, 8: 38, 9: 46, 10: 38, 11: 41, 12: 36, 14: 38, 15: 38, 16: 38, 17: 38, 18: 46}
def band(t0, t1, kit=True, snr=False, hats=True, kick_v=1.0):
    t = t0
    while t < t1 - 1e-6:
        b = int(t // BAR); pos = round((t % BAR) / .25)       # eighth index 0..7
        if kit and pos in (0, 4, 5): put('drums', kick(), t, .55 * kick_v)
        if snr and pos in (2, 6): put('drums', snare(), t, .30)
        if hats: put('drums', hat(d=.06 if pos % 2 else .035), t, .09 if pos % 2 else .13, .25)
        if b in ROOTS: put('bass', bass(ROOTS[b], .22), t, .30 if pos % 2 else .38)
        t += .25

band(8.0, 18.0)                                  # rule: kick, hats, bass
band(18.0, 26.0, snr=True)                       # year: + snare
band(28.0, 34.0, kit=False)                      # return: hats + bass only
band(34.0, 38.0, snr=True)                       # resolve: full band

# ---- marimba: every block of the first month plays its weekday
from_cells = []
for w in range(4):
    for d in range(7):
        if w == 0: T = 8.0 + d * BEAT
        elif w == 1: T = 12.0 + d * .25
        else: T = 14.0 + ((w - 2) * 7 + d) * .125
        from_cells.append((T, w, d))
for T, w, d in from_cells:
    put('mar', marimba(deg(d, 62 + (12 if w >= 2 else 0)), ring=1.0 if w < 2 else .6), T, .5 if w < 2 else .32, -.2 + d * .07)
# year: one note per column (sixteenths), arpeggiating the bar's chord
CH = {10: [62, 65, 69, 72], 11: [65, 69, 72, 76], 12: [60, 64, 67, 72]}
for w in range(4, 52):
    T = 20.0 + (w - 4) * .125; b = int(T // BAR); ch = CH.get(b, [62, 65, 69, 72])
    put('mar', marimba(ch[(w * 3) % 4] + (12 if w % 8 == 7 else 0), ring=.5), T, .30, -.3 + .6 * ((w * 5) % 7) / 6)
# the rotate: a rising marimba run 18.0–20.0 on sixteenths (the grid turning)
for i in range(16): put('mar', marimba(deg(i % 7, 62 + 12 * (i // 7)), ring=.5), 18.0 + i * .125, .22, -.4 + i * .05)

# ---- 26–28: the gap: drums out, a low drone
put('pad', pad(50, 2.3, att=.3), 26.0, .16); put('pad', pad(57, 2.3, att=.3), 26.0, .10)
# return: a quiet pedal under the dot
put('pad', pad(50, 6.2, att=1.5), 28.0, .10)

# ---- 34–38: the dot lands: glockenspiel joins
MEL = [(34.0, 81), (34.5, 86), (35.0, 84), (35.5, 81), (36.0, 77), (36.5, 79), (37.0, 81), (37.5, 84)]
for t, m in MEL: put('glock', glock(m), t, .22, .2)
for i in range(16): put('mar', marimba([62, 65, 69, 72][i % 4] + (12 if i >= 8 else 0), ring=.6), 34.0 + i * .25, .26, -.25)

# ---- 38.0: the final chord, ringing out
for m, g in [(50, .14), (57, .12), (62, .10), (65, .09), (69, .08), (76, .06)]: put('pad', pad(m, 5.5, att=.02), 38.0, g)
for m in [62, 69, 74]: put('mar', marimba(m, ring=3.0), 38.0, .35)
put('glock', glock(86, d=4.0), 38.0, .30)
put('drums', kick(), 38.0, .6)

mix = S['drums'] * 1.0 + S['bass'] * 1.0 + S['mar'] * 1.0 + S['glock'] * 1.0 + S['pad'] * 1.0
assert np.isfinite(mix).all()
mix = mix / (np.abs(mix).max() + 1e-9) * .8
sf.write(os.path.join(HERE, 'score.wav'), mix.astype(np.float32), SR, subtype='FLOAT')
db = lambda x: 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)
for k, v in S.items(): print(f'{k:6s} {db(v):6.1f} dB')
# low-end balance: 20–120 Hz vs the rest
spec = np.abs(np.fft.rfft(mix[:, 0])) ** 2; fr = np.fft.rfftfreq(len(mix), 1 / SR)
lo = spec[(fr > 20) & (fr < 120)].sum(); rest = spec[(fr >= 120) & (fr < 12000)].sum()
print('low/rest %.1f dB' % (10 * np.log10(lo / rest)))
