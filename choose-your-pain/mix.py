"""Sound for CHOOSE YOUR PAIN: dark pad, rolling ball noise driven by speed, spike ticks, the impale, the end hit → out/mix.wav"""
import sys, os, json, numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__)); LIB = os.environ.get('LIB', os.path.join(HERE, '../..'))
sys.path.insert(0, os.path.join(LIB, 'core/audio'))
import sfx
from sfx import SR, t_, env_exp, bp, lp, hp, noise, norm, add
ev = json.load(open(os.path.join(HERE, 'events.json'))); DUR = ev['dur'] + 0.3; N = int(DUR * SR); tt = np.arange(N) / SR
mtof = lambda m: 440 * 2 ** ((m - 69) / 12)
out = np.zeros((N, 2))

# 1. pad: A minor, slow swell; brightens to A major-ish lift at the end
def tone(f, amp_env, harm=((1, 1), (2, .3), (3, .12))):
    return sum(a * np.sin(2 * np.pi * f * k * tt + k) for k, a in harm) * amp_env
swell = np.clip(tt / 2.5, 0, 1) * np.clip((DUR - tt) / 1.5, 0, 1)
pad = sum(tone(mtof(m), swell * g) for m, g in [(45, .5), (52, .35), (57, .3), (60, .22), (64, .18)])
lift = np.clip((tt - 9.2) / 0.8, 0, 1) * np.clip((DUR - tt) / 1.5, 0, 1)
pad += sum(tone(mtof(m), lift * g) for m, g in [(69, .14), (73, .10), (76, .10)])
pad = lp(pad, 2500) * (0 if os.environ.get('NO_PAD') else .05)
out += pad[:, None]

# 2. rolling noise per ball, loudness from speed, pan from x
pos = [e for e in ev['ev'] if e['type'] == 'pos']
pt = np.array([e['t'] for e in pos])
for k, pn in (('a', -.15), ('b', .15)):
    x = np.array([e[k + 'x'] for e in pos]); y = np.array([e[k + 'y'] for e in pos])
    sp = np.hypot(np.gradient(x, pt), np.gradient(y, pt))
    spd = np.clip(np.interp(tt, pt, sp) / 400, 0, 1)
    r = bp(noise(DUR)[:N], 150, 900) * spd ** 1.3 * .18
    pan = np.clip(np.interp(tt, pt, x) / 1080 * 2 - 1, -.7, .7) * .6 + pn
    out[:, 0] += r * np.sqrt((1 - pan) / 2); out[:, 1] += r * np.sqrt((1 + pan) / 2)

# 3. spike ticks: metal scrape + a small pained thud
def spike():
    d = .14; s = t_(d)
    return norm(hp(noise(d), 3000) * env_exp(d, .01) + np.sin(2 * np.pi * 2600 * s) * env_exp(d, .02) * .5 + np.sin(2 * np.pi * 110 * s) * env_exp(d, .04) * .6)
def impale():
    d = 1.4; s = t_(d)
    x = np.sin(2 * np.pi * 52 * s * (1 - .2 * s)) * env_exp(d, .25) + lp(noise(d), 400) * env_exp(d, .05) * .6
    x += sum(np.sin(2 * np.pi * f * s) * env_exp(d, tau) * a for f, a, tau in [(1870, .35, .25), (2930, .2, .18), (4410, .12, .1)])
    return norm(x)
def end_hit():
    d = 3.0; s = t_(d)
    x = np.sin(2 * np.pi * 55 * s) * env_exp(d, .6) + sum(np.sin(2 * np.pi * mtof(m) * s) * env_exp(d, .9) * .25 for m in (81, 85, 88))
    return norm(x)
rng = np.random.default_rng(5)
for e in ev['ev']:
    if e['type'] == 'spike': add(out, spike() * .22, e['t'], 1, -.2 + rng.uniform(-.1, .1))
    elif e['type'] == 'impale': add(out, impale() * .5, e['t'], 1, .2)
    elif e['type'] == 'end': add(out, end_hit() * .35, e['t'], 1, 0)
for c in range(2): out[:, c] = sfx.limit(out[:, c], .95)
os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
sf.write(os.path.join(HERE, 'out', 'mix.wav'), out.astype(np.float32), SR, subtype='FLOAT')
print('ok', 20 * np.log10(np.abs(out).max()))
