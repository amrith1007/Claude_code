"""Upscale the Blender frames to 1080p and draw the type on top: round cards, subtitles, labels pinned to the 3D objects
(positions from out/proj, Blender's own camera projection). python compose.py [first last] → out/comp/c_00000.jpg"""
import sys, os, json, math
from multiprocessing import Pool
from PIL import Image, ImageDraw, ImageFont, ImageFilter
HERE = os.path.dirname(os.path.abspath(__file__))
FPS, W, H = 24, 1920, 1080
FONT = os.path.join(HERE, 'fonts', 'Archivo-VF.ttf'); MONO = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'
def font(px, weight='Bold'):
    f = ImageFont.truetype(FONT, px); f.set_variation_by_name(weight); return f
def mono(px): return ImageFont.truetype(MONO, px)
clamp = lambda x, a=0.0, b=1.0: max(a, min(b, x))
def vis(t, a, b, fade=.25): return clamp((t - a) / fade) * clamp((b - t) / fade)
RED = (224, 72, 62); GOLD = (232, 190, 90); WHITE = (244, 241, 234)

# ---------------- subtitles: each line split at sentence breaks, timed by letters
lines = json.load(open(f'{HERE}/lines.json')); durs = json.load(open(f'{HERE}/voices/dur.json'))
CUES = []
for L in lines:
    if L['id'].startswith('R'): continue                     # round lines are carried by the round card
    parts, cur = [], ''
    for w in L['text'].split():
        cur = (cur + ' ' + w).strip()
        if w[-1] in '.?!' and len(cur) > 14: parts.append(cur); cur = ''
    if cur: parts.append(cur)
    split = []
    for p in parts:                                   # long sentences break at a comma near the middle
        if len(p) > 50 and ',' in p:
            cs = [i for i, ch in enumerate(p) if ch == ',']; i = min(cs, key=lambda i: abs(i - len(p) / 2))
            split += [p[:i + 1], p[i + 2:]]
        else: split.append(p)
    merged = []
    for p in split:
        if merged and len(merged[-1]) + len(p) < 46: merged[-1] += ' ' + p
        else: merged.append(p)
    tot = sum(len(p) for p in merged); t = L['t']; d = durs[L['id']]
    for i, p in enumerate(merged):
        t1 = t + d * len(p) / tot
        CUES.append([t, t1 if i < len(merged) - 1 else t1 + 0.6, p]); t = t1
for a, b in zip(CUES, CUES[1:]): a[1] = min(max(a[1], a[0] + 1.6), b[0] - 0.04)

ROUNDS = [(5.0, 'ROUND 1', 'TRADE'), (13.5, 'ROUND 2', 'THE COIN'), (23.5, 'ROUND 3', 'THE BANK'),
          (37.0, 'ROUND 4', 'INFLATION'), (45.0, 'FINAL ROUND', 'TRUST')]
STACKS_B = [10, 9, 8, 7, 6, 5]; B_TIMES = [26.9, 29.6, 31.9, 33.1, 34.1, 35.0]

def alpha_text(layer, xy, text, f, fill, a, anchor='la'):
    d = ImageDraw.Draw(layer); d.text(xy, text, font=f, fill=(*fill, int(255 * a)), anchor=anchor)
def tag(layer, p, text, a, color=WHITE, px=30, up=70):
    """a pill label above an anchor point, with a leader line and a dot"""
    if a <= 0 or p is None or p[2] <= 0: return
    x, y = p[0], p[1]
    if not (-200 < x < W + 200 and -200 < y < H + 200): return
    d = ImageDraw.Draw(layer); f = font(px, 'SemiBold')
    tw = d.textlength(text, font=f); bx0, by1 = x - tw / 2 - 18, y - up; by0 = by1 - px - 22
    A = int(255 * a)
    d.line([(x, y), (x, by1)], fill=(*color, int(A * .8)), width=2); d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(*color, A))
    d.rounded_rectangle([bx0, by0, bx0 + tw + 36, by1], radius=10, fill=(12, 12, 14, int(A * .78)), outline=(*color, int(A * .55)), width=2)
    d.text((x, (by0 + by1) / 2), text, font=f, fill=(*color, A), anchor='mm')
def panel(layer, title, value, a, x=W - 90, y=86):
    if a <= 0: return
    d = ImageDraw.Draw(layer); A = int(255 * a)
    d.text((x, y), title, font=mono(22), fill=(*WHITE, int(A * .7)), anchor='ra')
    d.text((x, y + 34), value, font=font(76, 'Bold'), fill=(*GOLD, A), anchor='ra')

def compose(f):
    src = f'{HERE}/out/frames/f_{f:05d}.png'; dst = f'{HERE}/out/comp/c_{f:05d}.jpg'
    if os.path.exists(dst) and os.path.getmtime(dst) > os.path.getmtime(src) and not os.environ.get('FORCE'): return
    t = f / FPS
    im = Image.open(src).convert('RGB').resize((W, H), Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.2, 60, 2))
    P = json.load(open(f'{HERE}/out/proj/f_{f:05d}.json'))
    lay = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    # soft dark band at the top and bottom so type reads on any frame
    grad = Image.new('L', (1, H));
    for y in range(H): grad.putpixel((0, y), int(150 * max(0, 1 - y / 260) ** 1.6 + 170 * max(0, (y - H + 300) / 300) ** 1.6))
    im = Image.composite(Image.new('RGB', (W, H), (0, 0, 0)), im, grad.resize((W, H)))

    # intro title
    a = vis(t, 0.4, 4.6, .4)
    if a > 0:
        alpha_text(lay, (W / 2, 420), 'A GAME IN FOUR ROUNDS', mono(26), GOLD, a, 'mm')
        alpha_text(lay, (W / 2, 500), 'HOW MONEY WORKS', font(108, 'Black'), WHITE, a, 'mm')
    # round cards
    for t0, r, name in ROUNDS:
        a = vis(t, t0 + .3, t0 + 4.2, .3)
        if a > 0:
            alpha_text(lay, (W / 2, 70), r, mono(26), GOLD, a, 'ma')
            alpha_text(lay, (W / 2, 106), name, font(66, 'Black'), WHITE, a, 'ma')
    # station A: barter
    a = vis(t, 8.4, 12.9)
    tag(lay, P['bread'], 'has bread  ·  wants shoes', a); tag(lay, P['shoes'], 'has shoes  ·  wants fish', a)
    a = vis(t, 10.6, 12.9); tag(lay, P['mid'], 'NO TRADE', a, RED, 40, 40)
    a = vis(t, 20.5, 23.2); tag(lay, P['pbread'], 'bread = 2 coins', a, GOLD, 30, 140); tag(lay, P['pshoes'], 'shoes = 5 coins', a, GOLD, 30, 140)
    # station B: the bank
    a = vis(t, 25.0, 36.6); tag(lay, P['vault'], 'BANK', a, WHITE, 30, 40)
    total = 0
    for i, (n, ts) in enumerate(zip(STACKS_B, B_TIMES)):
        done = ts + n * (.085 if i == 0 else .07) + .35
        if t >= done: total += n * 10
        tag(lay, P[f'stack{i}'], f'{n * 10}', vis(t, done, 36.6), GOLD if i else WHITE, 32, 30)
    panel(lay, 'MONEY IN THE GAME', f'{total}', vis(t, 27.0, 36.6))
    a = vis(t, 27.5, 36.6)
    alpha_text(lay, (90, 86), '1 coin = 10', mono(24), WHITE, a * .85); alpha_text(lay, (90, 120), 'silver coin = kept by the bank', mono(24), WHITE, a * .85)
    # station C: inflation
    a = vis(t, 41.3, 44.8); tag(lay, P['cmid'], 'the same 3 crates', a, WHITE, 30, 30)
    price = 0
    for k in range(3):
        if t >= 38.6 + k * .1 + .3: price = k + 1
    for k in range(4):
        if t >= 40.9 + k * .6 + .33: price = 4 + k
    panel(lay, 'PRICE OF ONE CRATE', f'{price} coins', vis(t, 39.0, 44.8))
    # ending
    a = vis(t, 52.6, 99, .5)
    if a > 0:
        alpha_text(lay, (W / 2, 958), 'Money is trust.', font(84, 'Black'), WHITE, a, 'mm')
        alpha_text(lay, (W / 2, 1030), 'HOW MONEY WORKS', mono(24), GOLD, a, 'mm')
    # subtitles
    for t0, t1, txt in CUES:
        a = vis(t, t0, t1, .12)
        if a > 0:
            f_ = font(42, 'Medium'); tw = d.textlength(txt, font=f_)
            d.rounded_rectangle([W / 2 - tw / 2 - 24, 958, W / 2 + tw / 2 + 24, 1024], radius=8, fill=(0, 0, 0, int(150 * a)))
            alpha_text(lay, (W / 2, 991), txt, f_, WHITE, a, 'mm')
    im = Image.alpha_composite(im.convert('RGBA'), lay).convert('RGB')
    im.save(dst, quality=93)

if __name__ == '__main__':
    os.makedirs(f'{HERE}/out/comp', exist_ok=True)
    a, b = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (0, 1355)
    fr = [f for f in range(a, b + 1) if os.path.exists(f'{HERE}/out/frames/f_{f:05d}.png')]
    with Pool(int(os.environ.get('JOBS', '2'))) as p: p.map(compose, fr, chunksize=8)
    print('composed', len(fr))
    for c in CUES: print('%.2f-%.2f %s' % tuple(c))
