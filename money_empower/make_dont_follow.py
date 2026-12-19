#!/usr/bin/env python3
"""
Money Empower - "Don't follow the crowd blindly" vertical short (1080x1920, 30 fps).

A blindfolded crowd marches toward a cliff edge. One walker's foot lands on
nothing; he catches his balance and tears his blindfold off on the drop.
Then he stands at the edge facing the crowd and pulls the blindfold off one
walker every other beat. Each person he frees stops, turns around and walks
away from the cliff, while everyone else keeps marching over the edge. At
the end he follows the people he freed.

Every visual is a pure function of time, so frames render in parallel.

    python3 make_dont_follow.py --audio song.mp4 --out output/money_empower_dont_follow.mp4
    python3 make_dont_follow.py --stills 2.2,2.7,4.6 --outdir previews
"""
import argparse
import math
import os
import random
import shutil
import subprocess
import tempfile
from multiprocessing import Pool

import cairo
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_PATH = os.path.join(HERE, "fonts", "ChakraPetch-SemiBold.ttf")

W, H, FPS = 1080, 1920, 30

# --------------------------------------------------------------------------
# Music timing, measured from "X-COOL (Ultra Slowed)":
#   ~91 BPM (0.6594 s per beat), first beat at 0.017 s, drop on beat 12 (7.93 s).
# The clip starts two bars in, so the drop lands on video beat 4 (2.64 s).
# --------------------------------------------------------------------------
BEAT = 0.6594
SONG_FIRST_BEAT = 0.017
AUDIO_START = SONG_FIRST_BEAT + 8 * BEAT          # 5.292 s into the song
N_BEATS = 20
DURATION = N_BEATS * BEAT                          # 13.19 s
ANIM_LEAD = 0.5 / FPS                              # centre visual hits on the audio


def B(k):
    return k * BEAT


DROP_BEAT = 4
DROP = B(DROP_BEAT)
SAVE_BEATS = (7, 9, 11, 13, 15)                    # a blindfold comes off on each

CAPTIONS = (("DON'T FOLLOW THE CROWD BLINDLY.", 4),
            ("OR YOU'LL FALL WITH THEM.", 12))
BRAND = "MONEY EMPOWER"


# --------------------------------------------------------------------------
# small maths helpers
# --------------------------------------------------------------------------
def clamp(x, a=0.0, b=1.0):
    return a if x < a else (b if x > b else x)


def lerp(a, b, u):
    return a + (b - a) * u


def lerp2(p, q, u):
    return (lerp(p[0], q[0], u), lerp(p[1], q[1], u))


def smooth(u):
    u = clamp(u)
    return u * u * (3 - 2 * u)


def ease_out(u, p=3):
    u = clamp(u)
    return 1 - (1 - u) ** p


def ease_io(u):
    u = clamp(u)
    return 0.5 - 0.5 * math.cos(math.pi * u)


def pulse(t, t0, decay):
    return 0.0 if t < t0 else math.exp(-(t - t0) / decay)


def bump(t, t0, peak):
    """0 -> 1 -> 0 impulse that peaks `peak` seconds after t0."""
    if t < t0:
        return 0.0
    x = (t - t0) / peak
    return x * math.exp(1 - x)


def seg(x, a, b):
    return clamp((x - a) / (b - a))


def mix3(c1, c2, u):
    return tuple(lerp(a, b, u) for a, b in zip(c1, c2))


def mul3(c, k):
    return tuple(clamp(x * k) for x in c)


def gray(v):
    return (v, v, v)


# --------------------------------------------------------------------------
# stick-figure rig (local units, figure faces +x, ground at y = 0, y down)
# --------------------------------------------------------------------------
HEAD_R, NECK, TORSO = 27.0, 11.0, 112.0
THIGH, SHIN, UARM, FARM = 88.0, 88.0, 66.0, 62.0
LIMB, OUTL = 19.0, 3.2
SHOULDER_AT = 0.84
FOOT_Y = -(LIMB / 2 + OUTL)          # foot end-point so the outline touches the floor
STRIDE, DUTY, LIFT, BOB = 190.0, 0.62, 30.0, 6.0
WALK_H = 181.0
CYCLE = 2 * BEAT                      # one stride = two steps = two beats
SPEED = STRIDE / CYCLE                # local units per second at scale 1
SAVED_STRIDE = 0.65 * STRIDE          # the freed walk away with shorter steps
OUTLINE = (0.025, 0.025, 0.03)
BAND_GOLD = (0.97, 0.73, 0.18)
POINTS = ('hip', 'neck', 'sh', 'head', 'nknee', 'nfoot', 'fknee', 'ffoot',
          'nelb', 'nhand', 'felb', 'fhand')


def ik2(base, target, a, b, sign):
    """Two-bone IK. Angles are measured from straight down, + toward +x.
    Returns (first segment angle, bend) where segment 2 angle = first + bend."""
    dx, dy = target[0] - base[0], target[1] - base[1]
    d = math.hypot(dx, dy)
    d = max(abs(a - b) + 1e-3, min(a + b - 1e-3, d))
    al = math.atan2(dx, dy)
    be = math.acos(clamp((a * a + d * d - b * b) / (2 * a * d), -1, 1))
    ga = math.acos(clamp((a * a + b * b - d * d) / (2 * a * b), -1, 1))
    return al - sign * be, sign * (math.pi - ga)


def pose_blend(p, q, u):
    if u <= 0:
        return p
    if u >= 1:
        return q
    r = {}
    for k in p:
        a, b = p[k], q[k]
        r[k] = lerp2(a, b, u) if isinstance(a, tuple) else lerp(a, b, u)
    return r


def joints(P):
    hip = (P['hx'], P['hy'])
    up = (math.sin(P['lean']), -math.cos(P['lean']))
    neck = (hip[0] + TORSO * up[0], hip[1] + TORSO * up[1])
    sh = (hip[0] + SHOULDER_AT * TORSO * up[0], hip[1] + SHOULDER_AT * TORSO * up[1])
    ha = P['lean'] + P['head']
    head = (neck[0] + (NECK + HEAD_R) * math.sin(ha), neck[1] - (NECK + HEAD_R) * math.cos(ha))
    J = dict(hip=hip, neck=neck, sh=sh, head=head, ha=ha, facing=1.0)
    for side in ('n', 'f'):
        u, b = P[side + 'l']
        k = (hip[0] + THIGH * math.sin(u), hip[1] + THIGH * math.cos(u))
        f = (k[0] + SHIN * math.sin(u + b), k[1] + SHIN * math.cos(u + b))
        J[side + 'knee'], J[side + 'foot'] = k, f
        u, b = P[side + 'a']
        e = (sh[0] + UARM * math.sin(u), sh[1] + UARM * math.cos(u))
        h = (e[0] + FARM * math.sin(u + b), e[1] + FARM * math.cos(u + b))
        J[side + 'elb'], J[side + 'hand'] = e, h
    return J


def foot_rel(q, stride=STRIDE):
    q %= 1.0
    half = stride * DUTY / 2
    if q < DUTY:
        return half - 2 * half * (q / DUTY), FOOT_Y
    u = (q - DUTY) / (1 - DUTY)
    return -half + 2 * half * ease_io(u), FOOT_Y - LIFT * math.sin(math.pi * u)


def walk_pose(p, lean=0.07, swing=0.34, fwd=0.22, stride=STRIDE, head=-0.04, dx=(0.0, 0.0)):
    """Heel strikes at p = 0 (near leg) and p = 0.5 (far leg): i.e. on the beats.
    `fwd` holds the arms a little forward, like someone walking blind.
    `dx` moves the near / far foot target (used to land the last step on the brink)."""
    h = WALK_H - BOB * math.cos(4 * math.pi * p)
    hip = (0.0, -h)
    P = dict(hx=0.0, hy=-h, lean=lean, head=head)
    for side, q, d in (('n', p, dx[0]), ('f', p + 0.5, dx[1])):
        fx, fy = foot_rel(q, stride)
        P[side + 'l'] = ik2(hip, (fx + d, fy), THIGH, SHIN, -1)
    c = math.cos(2 * math.pi * p)
    for side, a in (('n', -swing * c), ('f', swing * c)):
        P[side + 'a'] = (fwd + a + lean, 0.22 + 0.3 * clamp(a / swing))
    return P


def stand_pose(lean=0.0, head=0.0, drop=0.0, feet=(14.0, -12.0)):
    h = 181.0 - drop
    hip = (0.0, -h)
    P = dict(hx=0.0, hy=-h, lean=lean, head=head)
    P['nl'] = ik2(hip, (feet[0], FOOT_Y), THIGH, SHIN, -1)
    P['fl'] = ik2(hip, (feet[1], FOOT_Y), THIGH, SHIN, -1)
    P['na'] = (0.12 + lean, 0.25)
    P['fa'] = (-0.08 + lean, 0.2)
    return P


def band_geom(J, tt, seed):
    """Blindfold across the eyes plus two tails knotted at the back of the head."""
    ha = J['ha']
    f = (math.cos(ha), math.sin(ha))
    u = (math.sin(ha), -math.cos(ha))
    hx, hy = J['head']

    def at(a, b):
        return (hx + a * f[0] + b * u[0], hy + a * f[1] + b * u[1])

    yb = 0.08 * HEAD_R
    line = [at(-HEAD_R * 1.1, yb), at(HEAD_R * 1.1, yb)]
    knot = at(-HEAD_R * 0.9, yb)
    w1 = math.sin(tt * 9.0 + seed)
    w2 = math.sin(tt * 7.3 + seed * 1.3)
    t1 = [knot, at(-HEAD_R - 12, yb - 3 + 3 * w1), at(-HEAD_R - 26, yb - 9 + 6 * w1)]
    t2 = [knot, at(-HEAD_R - 8, yb - 11 + 2 * w2), at(-HEAD_R - 15, yb - 23 + 5 * w2)]
    return [line, t1, t2]


def figure(P, facing=1.0, band=False, tt=0.0, seed=0.0):
    """Joints (and blindfold) in local units, mirrored for `facing` (-1 = left).
    Values between -1 and 1 squash the figure: that is how it turns around."""
    J = joints(P)
    bp = band_geom(J, tt, seed) if band else None
    if facing != 1.0:
        J = dict(J)
        for k in POINTS:
            J[k] = (J[k][0] * facing, J[k][1])
        J['facing'] = facing
        if bp is not None:
            bp = [[(x * facing, y) for (x, y) in pts] for pts in bp]
    return J, bp


# --------------------------------------------------------------------------
# drawing primitives
# --------------------------------------------------------------------------
def polyline(ctx, pts):
    ctx.move_to(*pts[0])
    for p in pts[1:]:
        ctx.line_to(*p)


def limb(ctx, pts, col, w=LIMB, ow=OUTL):
    polyline(ctx, pts)
    ctx.set_line_width(w + 2 * ow)
    ctx.set_source_rgb(*OUTLINE)
    ctx.stroke_preserve()
    ctx.set_line_width(w)
    ctx.set_source_rgb(*col)
    ctx.stroke()


def draw_ribbon(ctx, pts, col):
    polyline(ctx, pts)
    ctx.set_line_width(9.5)
    ctx.set_source_rgb(*OUTLINE)
    ctx.stroke_preserve()
    ctx.set_line_width(6.0)
    ctx.set_source_rgb(*col)
    ctx.stroke()


def draw_band(ctx, head, bp, col):
    line, t1, t2 = bp
    draw_ribbon(ctx, t1, col)
    draw_ribbon(ctx, t2, col)
    ctx.save()
    ctx.arc(head[0], head[1], HEAD_R + OUTL * 0.5, 0, 2 * math.pi)
    ctx.clip()
    ctx.set_line_cap(cairo.LINE_CAP_BUTT)
    polyline(ctx, line)
    ctx.set_line_width(HEAD_R * 0.46 + 3.4)
    ctx.set_source_rgb(*OUTLINE)
    ctx.stroke_preserve()
    ctx.set_line_width(HEAD_R * 0.46)
    ctx.set_source_rgb(*col)
    ctx.stroke()
    ctx.restore()


def draw_char(ctx, J, body, far, band_col=None, bp=None):
    limb(ctx, [J['hip'], J['fknee'], J['ffoot']], far)
    limb(ctx, [J['sh'], J['felb'], J['fhand']], far)
    limb(ctx, [J['hip'], J['neck']], body)
    limb(ctx, [J['hip'], J['nknee'], J['nfoot']], body)
    hx, hy = J['head']
    ctx.arc(hx, hy, HEAD_R + OUTL, 0, 2 * math.pi)
    ctx.set_source_rgb(*OUTLINE)
    ctx.fill()
    ctx.arc(hx, hy, HEAD_R, 0, 2 * math.pi)
    ctx.set_source_rgb(*body)
    ctx.fill()
    if bp is not None:
        draw_band(ctx, J['head'], bp, band_col)
    limb(ctx, [J['sh'], J['nelb'], J['nhand']], body)


def with_alpha(ctx, alpha, bbox, fn):
    if alpha >= 0.999:
        fn()
        return
    ctx.save()
    ctx.rectangle(*bbox)
    ctx.clip()
    ctx.push_group()
    fn()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(alpha)
    ctx.restore()


# --------------------------------------------------------------------------
# scene layout
# --------------------------------------------------------------------------
ROWS = [  # back to front
    dict(feet=938.0, s=0.74, body=0.30, far=0.21, blur=2.1, refl=0.10, band=0.45),
    dict(feet=1036.0, s=0.82, body=0.42, far=0.30, blur=1.5, refl=0.12, band=0.60),
    dict(feet=1133.0, s=0.91, body=0.58, far=0.42, blur=0.8, refl=0.14, band=0.80),
    dict(feet=1228.0, s=1.00, body=0.76, far=0.55, blur=0.0, refl=0.17, band=1.00),
]
FRONT = len(ROWS) - 1
FLOOR_BACK_Y, FLOOR_FRONT_Y = 880.0, 1290.0
EDGE_BACK_X, EDGE_FRONT_X = 846.0, 812.0
CLIFF_PTS = [(806, 1345), (817, 1398), (801, 1452), (810, 1515), (795, 1585), (805, 1650),
             (790, 1725), (799, 1805), (786, 1890), (793, 1990), (780, 2400)]

X_HERO_STAND = 764.0                   # the hero turns round at the very edge
X_MEET = X_HERO_STAND - 101.0          # hip x of a walker when its blindfold comes off
SKIP_BEATS = (3, 5)                    # front-row gap: keeps the hero clear for his big moment


def edge_x(y):
    return lerp(EDGE_BACK_X, EDGE_FRONT_X, (y - FLOOR_BACK_Y) / (FLOOR_FRONT_Y - FLOOR_BACK_Y))


def build_crowd():
    crowd = []
    for r, R in enumerate(ROWS):
        rng = random.Random(4321 + 97 * r)
        s = R['s']
        v = SPEED * s
        ex = edge_x(R['feet']) + 26 * s
        xmax = ex + v * 2.2
        xmin = -260 - v * DURATION
        if r == FRONT:
            # Front row: one stride apart (two beats of travel), phased so a walker
            # reaches the hero exactly on every save beat.
            base = X_MEET - v * B(SAVE_BEATS[0])
            gap = STRIDE * s
            j0 = int(math.floor((xmin - base) / gap))
            j1 = int(math.ceil((xmax - base) / gap))
            xs = [base + j * gap for j in range(j0, j1 + 1)]
        else:
            xs = []
            x = xmax - rng.uniform(0, 160 * s)
            while x > xmin:
                xs.append(x)
                x -= rng.uniform(155, 210) * s
        for x0 in xs:
            save = None
            if r == FRONT:
                kb = (X_MEET - x0) / v / BEAT
                if any(abs(kb - k) < 1e-3 for k in SKIP_BEATS):
                    continue
                for k in SAVE_BEATS:
                    if abs(kb - k) < 1e-3:
                        save = k
            ph = rng.choice([0.0, 0.5])
            rng.uniform(1.4, 2.8), rng.choice([1, 1, 1, -1])    # retired draws, kept so
            shade = rng.uniform(-0.035, 0.035)                  # the crowd stays exactly
            rng.uniform(0.7, 1.0)                               # as it was
            crowd.append(dict(row=r, x0=x0, save=save, ph=ph, shade=shade,
                              seed=rng.uniform(0, 10)))
    return crowd


# --------------------------------------------------------------------------
# walking off the edge
#
# Nobody steps onto thin air: a walker's last foothold is the last footstep that
# lands within half a step of the brink, or else the next step, shortened so it
# lands right on the brink. The step after that finds nothing, so the body
# topples forward over the planted foot like an inverted pendulum, leaves the
# edge with the speed and spin it picked up, and falls ballistically, arms flung
# up and legs running on air. The foot that pushed off slides over the lip of the
# rock before it drops, a foot that swings against the cliff face is stopped by
# it, and a collision guard keeps every other limb outside the rock (anything
# that would touch it pushes the figure clear, and it never slides back in).
# --------------------------------------------------------------------------
HALF = STRIDE * DUTY / 2            # a foot lands this far ahead of the hip ...
LEAD = STRIDE / 2 - HALF            # ... and is this far behind it at the next heel strike
BRINK = 6.0                         # last foothold: foot centre this far behind the edge
G_FALL = 2300.0                     # gravity (local units / s^2)
TOPPLE_K = 8.0                      # pendulum stiffness while tipping over the planted foot
BUCKLE = 26.0                       # the standing knee gives way: the hip drops this much ...
BRACE_T = 0.22                      # ... over this long, as the other foot finds nothing
BETA_REL = (0.45, 0.6)              # body angle over the foot when the foot leaves the edge
KEEP = (0.12, 0.22)                # share of the forward speed kept once airborne ...
KEEP_AFTER = 0.1                    # ... after this long in the air (s)
W_LATE = (0.2, 0.9)                 # slow forward tumble while falling (rad/s)
K_SPIN = (4.0, 7.0)                 # how fast the topple spin settles into that tumble
TRAIL_LEG = (0.95, -1.35)           # falling: the leg that pushed off swings through, knee up
LEAD_LEG = (0.25, -0.5)             # ... the one that stepped into nothing reaches down
                                    # (thigh angle in the world, knee bend)
LIMB_R = LIMB / 2 + OUTL
WALL_GAP = 3.0                      # keep falling limbs this far off the rock (world px)
DROP_OFF = 0.08                     # the trailing foot leaves the brink over this long (s)
SEGS = (('hip', 'neck'), ('hip', 'nknee'), ('nknee', 'nfoot'), ('hip', 'fknee'),
        ('fknee', 'ffoot'), ('sh', 'nelb'), ('nelb', 'nhand'), ('sh', 'felb'), ('felb', 'fhand'))
TOPPLE_DT = 1.0 / 1200
PUSH_DT = 1.0 / 120
FALL_SHOW = 1.6                     # seconds a fall stays visible


def rot(p, c, s_):
    return (p[0] * c - p[1] * s_, p[0] * s_ + p[1] * c)


def plan_fall(w):
    """Last foothold on the brink, the moment the walker tips over it, and the topple."""
    R = ROWS[w['row']]
    s = R['s']
    v = SPEED * s
    step = v * BEAT                                   # one step, world units
    brink = edge_x(R['feet']) - BRINK * s
    # heel strike k (at k beats) plants a foot at x0 + k*step + HALF*s
    k = math.floor((brink - HALF * s - w['x0']) / step) + 1
    over = w['x0'] + k * step + HALF * s - brink      # how far past the brink step k would land
    under = step - over                               # how far short of it step k-1 landed
    if under <= step / 2:
        pk, shift, xp = k - 1, 0.0, brink - under     # step k-1 is the last foothold: as the
                                                      # body tips, that foot slips to the brink
    else:
        pk, shift, xp = k, -over, brink               # shorten step k so it lands on the brink
    q = (pk * 0.5 + w['ph']) % 1.0
    side = 0 if (q < 0.25 or q > 0.75) else 1         # 0 = near foot, 1 = far foot
    t_strike = pk * BEAT
    # it tips over once the hip is LEAD past the planted foot, or when the next
    # step comes down on nothing, whichever is first
    t_f = min((xp + LEAD * s - w['x0']) / v, t_strike + BEAT)
    rng = random.Random(int(w['seed'] * 1e6) + 7919 * w['row'])
    F = dict(side=side, shift=shift / s, t_strike=t_strike, t_f=t_f,
             xp=xp, slip=brink - xp, beta_rel=rng.uniform(*BETA_REL), w_late=rng.uniform(*W_LATE),
             k_spin=rng.uniform(*K_SPIN), keep=rng.uniform(*KEEP), phase=rng.uniform(0, 6.3))
    # the walking pose at the moment the foot finds nothing
    p_f = t_f / CYCLE + w['ph']
    h = WALK_H - BOB * math.cos(4 * math.pi * p_f)
    F['h'] = h
    foot = ((xp - w['x0'] - v * t_f) / s, FOOT_Y)      # planted foot, local (hip at (0, -h))
    d = (0.0 - foot[0], -h - foot[1])                 # planted foot -> hip
    F['foot'] = foot
    F['beta0'] = math.atan2(d[0], -d[1])
    rp = math.hypot(*d)
    om = SPEED * math.cos(F['beta0']) / rp
    b, bs, ws = F['beta0'], [F['beta0']], [om]
    while b < F['beta_rel'] and len(bs) < 2400:
        om += TOPPLE_K * math.sin(b) * TOPPLE_DT
        b += om * TOPPLE_DT
        bs.append(b)
        ws.append(om)
    F['bs'], F['ws'] = bs, ws
    F['t_rel'] = (len(bs) - 1) * TOPPLE_DT
    # the hip at release (body frame, after the knee buckled), relative to the
    # planted foot in the world (local units), and its velocity
    F['hy_rel'] = -h + BUCKLE * ease_out(F['t_rel'] / BRACE_T, 2)
    a_r = bs[-1] - F['beta0']
    hr = rot((d[0], F['hy_rel'] - foot[1]), math.cos(a_r), math.sin(a_r))
    F['hip_rel'] = hr
    F['v_rel'] = (-ws[-1] * hr[1], ws[-1] * hr[0])
    F['a_rel'], F['w_rel'] = a_r, ws[-1]
    return F


def topple_at(F, tau):
    i = tau / TOPPLE_DT
    j = min(int(i), len(F['bs']) - 2)
    u = clamp(i - j)
    return (lerp(F['bs'][j], F['bs'][j + 1], u) - F['beta0'],
            lerp(F['ws'][j], F['ws'][j + 1], u))


def fall_flail(tt, F, pitch):
    """Falling: arms flung up and legs running on air, both set in the world
    (whatever the body's pitch) so nothing swings back into the cliff."""
    ph = F['phase']
    a = math.sin(tt * 9.0 + ph)
    b = math.sin(tt * 7.3 + 1.7 * ph)
    c = math.sin(tt * 11.0 + 0.6 * ph)
    P = dict(hx=0.0, hy=F['hy_rel'], lean=0.0, head=-0.28 + 0.12 * c)
    P['na'] = (2.7 + 0.35 * a + pitch, 0.3 + 0.2 * b)
    P['fa'] = (3.35 + 0.35 * b + pitch, 0.25 - 0.2 * a)
    trail, lead = ('nl', 'fl') if F['side'] == 0 else ('fl', 'nl')
    P[trail] = (TRAIL_LEG[0] + 0.22 * a + pitch, TRAIL_LEG[1] + 0.2 * b)
    P[lead] = (LEAD_LEG[0] + 0.18 * b + pitch, LEAD_LEG[1] + 0.2 * c)
    return P


def brace_pose(P0, F):
    """Tipping over the planted foot: the free leg reaches down into nothing, the
    standing knee gives way, arms come up."""
    free = 'fl' if F['side'] == 0 else 'nl'
    brace = dict(P0)
    brace['hy'] = -F['h'] + BUCKLE
    brace['head'] = -0.18
    brace[free] = ik2((0.0, brace['hy']), (80.0, 30.0), THIGH, SHIN, -1)
    brace['na'] = (1.95, 0.2)
    brace['fa'] = (2.25, 0.12)
    return brace


def topple_pose(P0, F, tau):
    """Walking pose easing into the brace; the standing foot stays where it is."""
    P = pose_blend(P0, brace_pose(P0, F), ease_out(tau / BRACE_T, 2))
    stand = 'nl' if F['side'] == 0 else 'fl'
    P = dict(P)
    P[stand] = ik2((P['hx'], P['hy']), F['foot'], THIGH, SHIN, -1)
    return P


def walk_dx(w, t):
    """Foot offsets that land the walker's last step on the brink."""
    F = w.get('fall')
    if F is None or F['shift'] == 0.0:
        return (0.0, 0.0)
    sw = (1 - DUTY) * CYCLE                           # the swing that ends on the brink
    u = ease_io(seg(t, F['t_strike'] - sw, F['t_strike']))
    d = F['shift'] * u
    return (d, 0.0) if F['side'] == 0 else (0.0, d)


def fall_shape(w, t):
    """Unconstrained figure (origin, joints relative to it, blindfold) while falling."""
    F = w['fall']
    R = ROWS[w['row']]
    s = R['s']
    tau = t - F['t_f']
    P0 = walk_pose(F['t_f'] / CYCLE + w['ph'], dx=walk_dx(w, F['t_f']))
    hip0 = (0.0, F['hy_rel'])
    P = topple_pose(P0, F, min(tau, F['t_rel']))
    if tau <= F['t_rel']:
        a, _ = topple_at(F, tau)
        c, s_ = math.cos(a), math.sin(a)
        J, bp = figure(P, band=True, tt=t * 1.6, seed=w['seed'])
        org = F['foot']
        ox = F['xp'] + F['slip'] * smooth(tau / F['t_rel'])
        oy = R['feet'] + FOOT_Y * s
    else:
        tr = tau - F['t_rel']
        P, a, ox, oy = flight_frame(w, t, P)
        c, s_ = math.cos(a), math.sin(a)
        org = hip0
        # Feet never go into the rock. The trailing foot slides along the floor
        # until it has passed the brink, then drops off it; any foot that swings
        # against the cliff face is stopped there (the leg bends instead).
        Y, rw = R['feet'], LIMB_R * s
        E = edge_x(Y) + WALL_GAP
        Jt = joints(P)
        for side in 'nf':
            fp = Jt[side + 'foot']
            fw = rot((fp[0] - org[0], fp[1] - org[1]), c, s_)
            wx, wy = ox + fw[0] * s, oy + fw[1] * s
            nx, ny = wx, wy
            tp = F['t_pass'][side]
            if 0.0 < tp and tr < tp + DROP_OFF:               # on the floor at the edge
                floor = min(wy, Y - rw)
                if tr < tp:
                    ny = floor
                else:
                    ny = lerp(floor, wy, smooth((tr - tp) / DROP_OFF))
                    nx = max(wx, E + rw)
            elif wy > Y - rw:
                hw = rw if wy >= Y else math.sqrt(rw * rw - (Y - wy) ** 2)
                nx = max(wx, E + hw)
            if (nx, ny) != (wx, wy):
                back = rot(((nx - ox) / s, (ny - oy) / s), c, -s_)
                P = dict(P)
                P[side + 'l'] = ik2(hip0, (back[0] + org[0], back[1] + org[1]), THIGH, SHIN, -1)
        J, bp = figure(P, band=True, tt=t * 1.6, seed=w['seed'])
    J = dict(J)
    for k in POINTS:
        J[k] = rot((J[k][0] - org[0], J[k][1] - org[1]), c, s_)
    if bp is not None:
        bp = [[rot((x - org[0], y - org[1]), c, s_) for (x, y) in pts] for pts in bp]
    return ox, oy, J, bp


def flight_frame(w, t, P):
    """Airborne: pose (before the feet are kept off the rock), pitch and hip position."""
    F = w['fall']
    s = ROWS[w['row']]['s']
    tr = t - F['t_f'] - F['t_rel']
    a = (F['a_rel'] + F['w_late'] * tr
         + (F['w_rel'] - F['w_late']) * (1 - math.exp(-F['k_spin'] * tr)) / F['k_spin'])
    P = pose_blend(P, fall_flail(t, F, a), smooth(tr / 0.3))
    tx = 0.22
    vx, vy = F['v_rel']
    td = max(0.0, tr - KEEP_AFTER)
    dxl = vx * (min(tr, KEEP_AFTER) + F['keep'] * td
                + (1 - F['keep']) * tx * (1 - math.exp(-td / tx)))
    dyl = vy * tr + 0.5 * G_FALL * tr * tr
    ox = F['xp'] + F['slip'] + (F['hip_rel'][0] + dxl) * s
    oy = ROWS[w['row']]['feet'] + (FOOT_Y + F['hip_rel'][1] + dyl) * s
    return P, a, ox, oy


def plan_pass(w):
    """For each foot, when it (left to itself) is first clear past the brink:
    until then it can only slide over the floor at the top of the cliff."""
    F = w['fall']
    R = ROWS[w['row']]
    s = R['s']
    E = edge_x(R['feet']) + WALL_GAP
    rw = LIMB_R * s
    P0 = walk_pose(F['t_f'] / CYCLE + w['ph'], dx=walk_dx(w, F['t_f']))
    P_rel = topple_pose(P0, F, F['t_rel'])
    hip0 = (0.0, F['hy_rel'])
    F['t_pass'] = {'n': 1.5, 'f': 1.5}
    for i in range(361):
        tr = i / 240.0
        t = F['t_f'] + F['t_rel'] + tr
        P, a, ox, oy = flight_frame(w, t, P_rel)
        J = joints(P)
        for side in 'nf':
            if F['t_pass'][side] < 1.5:
                continue
            fp = J[side + 'foot']
            fw = rot((fp[0] - hip0[0], fp[1] - hip0[1]), math.cos(a), math.sin(a))
            if ox + fw[0] * s >= E + rw:
                F['t_pass'][side] = tr
        if max(F['t_pass'].values()) < 1.5:
            break


def rock_push(w, ox, oy, J, bp):
    """How far right the figure must move so that no limb is inside the cliff."""
    R = ROWS[w['row']]
    s = R['s']
    Y = R['feet']
    E = edge_x(Y) + WALL_GAP
    need = 0.0

    def test(px, py, r):
        nonlocal need
        wx, wy, rw = ox + px * s, oy + py * s, r * s
        if wy > Y - 0.65 * rw:
            need = max(need, E + rw - wx)

    for a_, b_ in SEGS:
        (ax, ay), (bx, by) = J[a_], J[b_]
        for i in range(5):
            u = i / 4.0
            test(ax + (bx - ax) * u, ay + (by - ay) * u, LIMB_R)
    test(J['head'][0], J['head'][1], HEAD_R + OUTL)
    if bp is not None:
        for pts in bp[1:]:
            for (px, py) in pts:
                test(px, py, 4.8)
    return need


def plan_push(w):
    """Running maximum of the push needed since the topple began (a body pushed
    off the rock never moves back into it)."""
    F = w['fall']
    n = int(FALL_SHOW / PUSH_DT) + 2
    acc, out = 0.0, []
    for i in range(n):
        t = F['t_f'] + i * PUSH_DT
        acc = max(acc, rock_push(w, *fall_shape(w, t)))
        out.append(acc)
    F['push'] = out


def push_at(w, t, shape):
    F = w['fall']
    i = (t - F['t_f']) / PUSH_DT
    j = int(i)
    tab = F['push']
    if j >= len(tab) - 1:
        base = tab[-1]
    else:
        base = lerp(tab[j], tab[j + 1], clamp(i - j))
    return max(base, rock_push(w, *shape))


CROWD = build_crowd()
for _w in CROWD:
    if _w['save'] is None:
        _w['fall'] = plan_fall(_w)
        if -FALL_SHOW - 0.2 < _w['fall']['t_f'] < DURATION + 0.2:
            plan_pass(_w)
            plan_push(_w)
SAVED_BY_BEAT = {w['save']: w for w in CROWD if w['save'] is not None}
SAVED_WALKERS = [SAVED_BY_BEAT[k] for k in SAVE_BEATS]


def saved_geom(w, t):
    """A walker whose blindfold came off: freeze, look down, turn round, walk away."""
    R = ROWS[w['row']]
    s = R['s']
    v = SPEED * s
    k = w['save']
    ts = B(k)
    tau = t - ts
    kb = tau / BEAT
    th = 0.14
    xs = w['x0'] + v * ts
    x_stop = xs + v * th / 2
    x = xs + v * (tau - tau * tau / (2 * th)) if tau < th else x_stop
    facing = 1.0
    startle = stand_pose(lean=-0.14, head=-0.2)
    startle['na'], startle['fa'] = (1.15, 0.6), (0.85, 0.5)
    look = stand_pose(lean=0.03, head=0.32)
    if kb < 0.3:
        P = pose_blend(walk_pose(t / CYCLE + w['ph']), startle, smooth(tau / 0.12))
    elif kb < 0.6:
        P = pose_blend(startle, look, smooth(seg(kb, 0.3, 0.6)))
    elif kb < 1.0:
        u = ease_io(seg(kb, 0.6, 1.0))
        P = pose_blend(look, stand_pose(), u)
        facing = math.cos(math.pi * u)
    else:
        tw = t - B(k + 1)
        P = pose_blend(stand_pose(), walk_pose(tw / CYCLE, lean=0.05, swing=0.38, fwd=0.0,
                                               stride=SAVED_STRIDE, head=0.0), smooth(tw / 0.2))
        x = x_stop - SPEED * 0.65 * s * tw
        facing = -1.0
    if abs(facing) < 0.08:
        facing = 0.08 if facing >= 0 else -0.08
    J, bp = figure(P, facing)
    return dict(kind='saved', x=x, y=R['feet'], J=J, bp=bp,
                awake=smooth(tau / 0.25), alpha=1.0)


def walker_geom(w, t):
    R = ROWS[w['row']]
    s = R['s']
    v = SPEED * s
    if w['save'] is not None and t >= B(w['save']):
        return saved_geom(w, t)
    F = w.get('fall')
    if F is None or t < F['t_f']:
        J, bp = figure(walk_pose(t / CYCLE + w['ph'], dx=walk_dx(w, t)), band=True, tt=t,
                       seed=w['seed'])
        return dict(kind='walk', x=w['x0'] + v * t, y=R['feet'], J=J, bp=bp, awake=0.0,
                    alpha=1.0)
    if 'push' not in F:                               # went over before the clip began
        return dict(kind='gone', x=0.0, y=0.0, J=None, bp=None, awake=0.0, alpha=0.0)
    tau = t - F['t_f']
    shape = fall_shape(w, t)
    ox, oy, J, bp = shape
    return dict(kind='fall', x=ox + push_at(w, t, shape), y=oy, J=J, bp=bp, awake=0.0,
                alpha=1.0 - smooth((tau - 0.55) / 0.95))


def draw_walker(ctx, w, t, alpha_mul=1.0, want='walk'):
    g = walker_geom(w, t)
    if g['kind'] != want:
        return
    alpha = g['alpha'] * alpha_mul
    if alpha <= 0.01:
        return
    R = ROWS[w['row']]
    s = R['s']
    body = gray(R['body'] + w['shade'])
    far = gray(R['far'] + w['shade'])
    if g['kind'] == 'saved':
        body = mix3(body, gray(0.97), g['awake'])
        far = mix3(far, gray(0.86), g['awake'])
    band = mul3(BAND_GOLD, R['band'])
    x, y = g['x'], g['y']

    def fn():
        ctx.save()
        ctx.translate(x, y)
        ctx.scale(s, s)
        draw_char(ctx, g['J'], body, far, band, g['bp'])
        ctx.restore()

    if g['kind'] == 'fall':
        bbox = (x - 440 * s, y - 440 * s, 880 * s, 880 * s)
    else:
        bbox = (x - 230 * s, y - 470 * s, 460 * s, 500 * s)
    with_alpha(ctx, alpha, bbox, fn)


# --------------------------------------------------------------------------
# the hero
# --------------------------------------------------------------------------
HERO_S = 1.03
HERO_GROUND = 1258.0                   # a lane in front of the crowd
V_HERO = SPEED * HERO_S
X_STUMBLE = 774.0                      # hip x when his foot finds nothing (beat 3)
HERO_X0 = X_STUMBLE - V_HERO * B(3)
X_BACK = X_HERO_STAND                  # where he ends up after pulling back from the drop
HERO_PH = 0.5                          # near-foot heel strike lands on beat 3
RIP_T = 0.16                           # seconds the torn blindfold stays in his hand
YANK_T = 0.15
OVERHEAD = (-34.0, -440.0)             # where the rip ends (local units)
OVER_SHOULDER = (-22.0, -360.0)        # where he flings the blindfolds he pulls off
REST_HAND = None                       # filled in below


def stumble_pose(tau):
    u = ease_out(clamp(tau / (0.25 * BEAT)))
    wob = 0.06 * math.sin(2 * math.pi * 2.8 * tau) * smooth(clamp((tau - 0.06) / 0.15))
    h = WALK_H - 12 * u
    hip = (0.0, -h)
    P = dict(hx=0.0, hy=-h, lean=0.08 + 0.34 * u + wob, head=0.22 * u)
    P['nl'] = ik2(hip, (61.0 + 8 * u, FOOT_Y + 34 * u), THIGH, SHIN, -1)
    P['fl'] = ik2(hip, (-46.0, FOOT_Y), THIGH, SHIN, -1)
    wm = 2 * math.pi * 2.3 * tau
    P['na'] = (lerp(0.2, 2.3 + 1.3 * math.sin(wm), u), 0.35)
    P['fa'] = (lerp(0.4, 2.3 + 1.3 * math.sin(wm + math.pi), u), 0.35)
    return P


def hands_to_face(P):
    J0 = joints(P)
    hx, hy = J0['head']
    P = dict(P)
    P['na'] = ik2(J0['sh'], (hx + 22.0, hy + 2.0), UARM, FARM, +1)
    P['fa'] = ik2(J0['sh'], (hx + 16.0, hy + 10.0), UARM, FARM, +1)
    return P


RECOVERED = hands_to_face(stand_pose(lean=-0.10, head=-0.05))
FACE_AT_DROP = joints(RECOVERED)['nhand']
REST_HAND = joints(stand_pose())['nhand']


def head_target(w, tt):
    """A walker's blindfold, in the hero's local units (hero faces left)."""
    g = walker_geom(w, tt)
    s = ROWS[w['row']]['s']
    hx = g['x'] + (g['J']['head'][0] + 10.0) * s
    hy = g['y'] + g['J']['head'][1] * s
    return ((X_HERO_STAND - hx) / HERO_S, (hy - HERO_GROUND) / HERO_S)


def save_arm(t):
    """(reach amount, near-hand IK target, blindfold in hand?) while freeing people."""
    for k in SAVE_BEATS:
        t0, t1 = B(k) - 0.5 * BEAT, B(k) + 0.85 * BEAT
        if t0 <= t < t1:
            grab = head_target(SAVED_BY_BEAT[k], min(t, B(k) - 1e-4))
            if t < B(k):
                u = ease_io(seg(t, t0, B(k)))
                return u, lerp2(REST_HAND, grab, u), False
            tau = t - B(k)
            if tau < YANK_T:
                return 1.0, lerp2(grab, OVER_SHOULDER, ease_out(tau / YANK_T)), True
            u = ease_io(seg(tau, YANK_T, t1 - B(k)))
            return 1.0 - u, lerp2(OVER_SHOULDER, REST_HAND, u), False
    return 0.0, None, False


def hero_state(t):
    kb = t / BEAT
    S = dict(x=X_STUMBLE, facing=1.0, band=True, in_hand=False, white=0.0)
    near_t = None
    if kb < 3.0:
        S['x'] = HERO_X0 + V_HERO * t
        P = walk_pose(t / CYCLE + HERO_PH)
    elif kb < 3.8:
        # his foot steps onto nothing: arms windmill, he teeters over the drop
        S['x'] = X_STUMBLE + 10 * ease_out(seg(kb, 3.0, 3.3))
        P = pose_blend(walk_pose(B(3) / CYCLE + HERO_PH), stumble_pose(t - B(3)),
                       smooth(seg(kb, 3.0, 3.12)))
    elif kb < 4.0:
        # pulls back from the edge, hands go to the blindfold
        u = ease_io(seg(kb, 3.8, 4.0))
        S['x'] = lerp(X_STUMBLE + 10, X_BACK, u)
        P = pose_blend(stumble_pose(B(3.8) - B(3)), RECOVERED, u)
    else:
        S['band'] = False
        S['white'] = 1.0
        if kb < 5.0:
            # the drop: rip it off, then look down at where the crowd is going
            tau = t - DROP
            S['x'] = X_BACK
            ul = ease_io(seg(kb, 4.25, 4.75))
            P = stand_pose(lean=lerp(-0.10, 0.12, ul), head=lerp(-0.05, 0.45, ul))
            P['fa'] = lerp2(RECOVERED['fa'], P['fa'], ease_io(seg(tau, 0.0, 0.3)))
            if tau < 0.13:
                near_t = lerp2(FACE_AT_DROP, OVERHEAD, ease_out(tau / 0.13))
            else:
                near_t = lerp2(OVERHEAD, REST_HAND, ease_io(seg(tau, RIP_T, 0.62)))
            S['in_hand'] = tau < RIP_T
        elif kb < 5.9:
            # step back from the edge and turn to face the crowd
            u = ease_io(seg(kb, 5.0, 5.9))
            S['x'] = lerp(X_BACK, X_HERO_STAND, u)
            S['facing'] = math.cos(math.pi * ease_io(seg(kb, 5.05, 5.55)))
            P = stand_pose(lean=lerp(0.12, -0.02, u), head=lerp(0.45, -0.06, u))
            hip = (P['hx'], P['hy'])
            s1 = math.sin(math.pi * seg(kb, 5.0, 5.45))
            s2 = math.sin(math.pi * seg(kb, 5.45, 5.9))
            P['nl'] = ik2(hip, (14.0, FOOT_Y - 20 * s1), THIGH, SHIN, -1)
            P['fl'] = ik2(hip, (-12.0, FOOT_Y - 20 * s2), THIGH, SHIN, -1)
        elif kb < 16.0:
            # pull the blindfold off whoever reaches him, one every other beat
            S['x'] = X_HERO_STAND
            S['facing'] = -1.0
            reach, near_t, S['in_hand'] = save_arm(t)
            bob = sum(6.0 * bump(t, B(k), 0.07) for k in range(6, 16))
            P = stand_pose(lean=-0.02 + 0.10 * reach, head=-0.06 - 0.15 * reach, drop=bob)
        elif kb < 17.0:
            # one last call to the people still walking
            S['x'] = X_HERO_STAND
            S['facing'] = -1.0
            P = stand_pose(lean=-0.04, head=-0.18)
            up = ease_out(seg(kb, 16.0, 16.25))
            down = ease_io(seg(kb, 16.55, 17.0))
            P['na'] = lerp2(lerp2(P['na'], (2.75, 0.12), up), P['na'], down)
        else:
            # follow the people he freed, away from the edge
            tw = t - B(17)
            S['x'] = X_HERO_STAND - SPEED * 0.65 * HERO_S * tw
            S['facing'] = -1.0
            P = pose_blend(stand_pose(), walk_pose(tw / CYCLE, lean=0.05, swing=0.38, fwd=0.0,
                                                   stride=SAVED_STRIDE, head=0.0), smooth(tw / 0.2))
    if near_t is not None:
        J0 = joints(P)
        P = dict(P)
        P['na'] = ik2(J0['sh'], near_t, UARM, FARM, +1)
    f = S['facing']
    if abs(f) < 0.08:
        f = 0.08 if f >= 0 else -0.08
    S['facing'] = f
    S['J'], S['bp'] = figure(P, f, band=S['band'], tt=t, seed=1.7)
    return S


def hero_world(S, p):
    return (S['x'] + p[0] * HERO_S, HERO_GROUND + p[1] * HERO_S)


def hero_glow(t):
    if t < DROP:
        return 0.0
    g = 0.7 + 1.0 * pulse(t, DROP, 0.22)
    for k in range(DROP_BEAT + 1, N_BEATS):
        g += (0.45 if k in SAVE_BEATS else 0.15) * pulse(t, B(k), 0.15)
    return g


def saved_glow(t):
    return 0.3 + sum(0.6 * pulse(t, B(k), 0.2) for k in SAVE_BEATS)


def draw_hero_layer(ctx, t):
    S = hero_state(t)
    body = mix3(gray(0.95), gray(1.0), S['white'])
    far = mix3(gray(0.72), gray(0.93), S['white'])
    ctx.save()
    ctx.translate(S['x'], HERO_GROUND)
    ctx.scale(HERO_S, HERO_S)
    draw_char(ctx, S['J'], body, far, BAND_GOLD, S['bp'])
    if S['in_hand']:
        hx, hy = S['J']['nhand']
        f = 1.0 if S['facing'] > 0 else -1.0
        fl = math.sin(t * 30.0)
        draw_ribbon(ctx, [(hx, hy), (hx - 9 * f, hy + 15 + 3 * fl), (hx - 3 * f, hy + 31)], BAND_GOLD)
    ctx.restore()


# --------------------------------------------------------------------------
# blindfolds thrown into the drop, sparks
# --------------------------------------------------------------------------
def build_bands():
    ev = []
    S = hero_state(DROP + RIP_T - 1e-4)
    x, y = hero_world(S, S['J']['nhand'])
    ev.append(dict(t0=DROP + RIP_T, x=x, y=y, vx=330.0, vy=-300.0, spin=6.0, seed=0.3))
    for i, k in enumerate(SAVE_BEATS):
        t0 = B(k) + YANK_T
        S = hero_state(t0 - 1e-4)
        x, y = hero_world(S, S['J']['nhand'])
        ev.append(dict(t0=t0, x=x, y=y, vx=360.0 + 35 * i, vy=-430.0 + 20 * i,
                       spin=-7.0 + 1.5 * i, seed=1.1 * i))
    return ev


def build_fx():
    parts = []

    def burst(t0, x, y, n, sp, life, g, cols, seed, size=(2.5, 5.5)):
        rng = random.Random(seed)
        for _ in range(n):
            a = -math.pi / 2 + rng.uniform(-math.pi, math.pi)
            v = rng.uniform(*sp)
            parts.append(dict(t0=t0, x=x, y=y, vx=math.cos(a) * v, vy=math.sin(a) * v,
                              life=rng.uniform(0.6, 1.0) * life, g=g, col=rng.choice(cols),
                              size=rng.uniform(*size)))

    white = (1.0, 1.0, 1.0)
    golds = [(1.0, 0.85, 0.35), (1.0, 0.93, 0.6), (1.0, 0.75, 0.2)]
    S = hero_state(DROP)
    x, y = hero_world(S, S['J']['head'])
    burst(DROP, x, y, 34, (220, 760), 0.8, 800, [white, white] + golds, 11)
    for k in SAVE_BEATS:
        w = SAVED_BY_BEAT[k]
        g = walker_geom(w, B(k) - 1e-4)
        s = ROWS[w['row']]['s']
        burst(B(k), g['x'] + g['J']['head'][0] * s, g['y'] + g['J']['head'][1] * s,
              18, (150, 480), 0.6, 900, golds + [white], 30 + k)
    return parts


BANDS = build_bands()
PARTS = build_fx()


def draw_bands(ctx, t):
    for e in BANDS:
        tau = t - e['t0']
        if tau < 0 or tau > 1.7:
            continue
        a = 1.0 - smooth((tau - 0.7) / 0.9)
        x = e['x'] + e['vx'] * tau + 10 * math.sin(4 * tau + e['seed'])
        y = e['y'] + e['vy'] * tau + 0.5 * 1500 * tau * tau
        ang = e['spin'] * tau
        ca, sa = math.cos(ang), math.sin(ang)
        pts = []
        for i in range(5):
            lx = (i - 2) * 12.0
            ly = 6.0 * math.sin(i * 1.4 + tau * 12 + e['seed'])
            pts.append((x + lx * ca - ly * sa, y + lx * sa + ly * ca))
        ctx.save()
        ctx.rectangle(x - 60, y - 60, 120, 120)
        ctx.clip()
        ctx.push_group()
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        draw_ribbon(ctx, pts, BAND_GOLD)
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(a)
        ctx.restore()


def draw_sparks(ctx, t):
    ctx.set_operator(cairo.OPERATOR_ADD)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for p in PARTS:
        tau = t - p['t0']
        if tau < 0 or tau > p['life']:
            continue
        a = (1 - tau / p['life']) ** 1.4
        x = p['x'] + p['vx'] * tau
        y = p['y'] + p['vy'] * tau + 0.5 * p['g'] * tau * tau
        vx, vy = p['vx'], p['vy'] + p['g'] * tau
        ctx.move_to(x - vx * 0.025, y - vy * 0.025)
        ctx.line_to(x, y)
        ctx.set_line_width(p['size'])
        ctx.set_source_rgba(*p['col'], a)
        ctx.stroke()
    ctx.set_operator(cairo.OPERATOR_OVER)


# --------------------------------------------------------------------------
# camera: push in on the edge for the stumble, a punch on the beats
# --------------------------------------------------------------------------
CAM_C = (720.0, 1080.0)


def cam_matrix(t):
    kb = t / BEAT
    z = 1.0 + 0.075 * (smooth(seg(kb, 2.3, 3.3)) - smooth(seg(kb, 4.9, 6.7)))
    z += 0.025 * smooth(seg(kb, 6.7, N_BEATS))
    for k in range(DROP_BEAT, N_BEATS):
        amp = 0.03 if k == DROP_BEAT else (0.016 if k in SAVE_BEATS else 0.008)
        z += amp * pulse(t, B(k), 0.11)
    shake = 5.0 * math.sin(t * 71.0) * pulse(t, B(3), 0.12)
    return cairo.Matrix(z, 0, 0, z, CAM_C[0] * (1 - z) + shake, CAM_C[1] * (1 - z))


# --------------------------------------------------------------------------
# text (PIL -> cairo)
# --------------------------------------------------------------------------
SCRAMBLE = "ABCDEFGHJKLMNPQRSTUVWXYZ0123456789$#%&"


def pil_to_surface(img):
    a = np.asarray(img.convert('RGBA'), dtype=np.uint16)
    alpha = a[..., 3:4]
    pm = (a[..., :3] * alpha + 127) // 255
    bgra = np.empty(a.shape, np.uint8)
    bgra[..., 0] = pm[..., 2]
    bgra[..., 1] = pm[..., 1]
    bgra[..., 2] = pm[..., 0]
    bgra[..., 3] = a[..., 3]
    bgra = np.ascontiguousarray(bgra)
    surf = cairo.ImageSurface.create_for_data(memoryview(bgra), cairo.FORMAT_ARGB32,
                                              img.width, img.height, img.width * 4)
    return surf, bgra


class Text:
    def __init__(self):
        size = 40
        while True:
            font = ImageFont.truetype(FONT_PATH, size)
            track = size * 0.1375
            widest = max(self._width(font, c, track) for c, _ in CAPTIONS)
            if widest <= 920 or size <= 28:
                break
            size -= 1
        self.cap, self.track = font, track
        self.wm = ImageFont.truetype(FONT_PATH, 25)
        self.tm = ImageFont.truetype(FONT_PATH, 13)
        self.wm_surf = self._watermark()

    @staticmethod
    def _width(font, text, track):
        return sum(font.getlength(c) for c in text) + track * (len(text) - 1)

    def _line(self, draw, text, base_y, shown, frame):
        font, track = self.cap, self.track
        widths = [font.getlength(c) for c in text]
        x = (W - (sum(widths) + track * (len(text) - 1))) / 2
        rng = random.Random(frame * 131 + len(text))
        for i, (ch, wd) in enumerate(zip(text, widths)):
            if i < shown:
                draw.text((x, base_y), ch, font=font, fill=(255, 255, 255, 255), anchor='ls')
            elif i < shown + 3 and ch != ' ':
                g = rng.choice(SCRAMBLE)
                a = int(255 * (0.75 - 0.22 * (i - shown)))
                gx = x + (wd - font.getlength(g)) / 2
                draw.text((gx, base_y), g, font=font, fill=(255, 255, 255, a), anchor='ls')
            x += wd + track

    def caption(self, t, frame):
        band = Image.new('RGBA', (W, 150), (0, 0, 0, 0))
        d = ImageDraw.Draw(band)
        any_text = False
        for (text, kbeat), base in zip(CAPTIONS, (62, 120)):
            t0 = B(kbeat)
            if t < t0:
                continue
            shown = min(int((t - t0) * 42.0), len(text))
            self._line(d, text, base, shown, frame)
            any_text = True
        return pil_to_surface(band) if any_text else None

    def _watermark(self):
        img = Image.new('RGBA', (W, 60), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        track = 11.0
        widths = [self.wm.getlength(c) for c in BRAND]
        x = (W - (sum(widths) + track * (len(BRAND) - 1))) / 2
        col = (128, 128, 128, 225)
        for ch, wd in zip(BRAND, widths):
            d.text((x, 40), ch, font=self.wm, fill=col, anchor='ls')
            x += wd + track
        d.text((x - track + 4, 26), "TM", font=self.tm, fill=col, anchor='ls')
        return pil_to_surface(img)


# --------------------------------------------------------------------------
# frame renderer
# --------------------------------------------------------------------------
class Renderer:
    def __init__(self):
        self.main = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        self.layer = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        self.hero = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        self.glow = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        self.layer_a = self._arr(self.layer)
        self.hero_a = self._arr(self.hero)
        self.glow_a = self._arr(self.glow)
        self.text = Text()

    @staticmethod
    def _arr(s):
        return np.ndarray((H, W, 4), np.uint8, buffer=s.get_data())

    @staticmethod
    def _clear(surf):
        c = cairo.Context(surf)
        c.set_operator(cairo.OPERATOR_CLEAR)
        c.paint()

    @staticmethod
    def _blur(surf, arr, sigma, y0=0, y1=H):
        if sigma <= 0.05:
            return
        surf.flush()
        y0, y1 = max(0, int(y0)), min(H, int(y1))
        if y1 - y0 < 4:
            return
        arr[y0:y1] = cv2.GaussianBlur(arr[y0:y1], (0, 0), sigma)
        surf.mark_dirty()

    @staticmethod
    def floor_path(ctx):
        ctx.move_to(-600, FLOOR_BACK_Y)
        ctx.line_to(EDGE_BACK_X, FLOOR_BACK_Y)
        ctx.line_to(EDGE_FRONT_X, FLOOR_FRONT_Y)
        ctx.line_to(-600, FLOOR_FRONT_Y)
        ctx.close_path()

    def _reflect(self, ctx, M, surf, feet_y, alpha):
        z = M.xx
        ys = M.transform_point(0, feet_y)[1]
        ctx.save()
        ctx.set_matrix(M)
        self.floor_path(ctx)
        ctx.clip()
        ctx.rectangle(-500, feet_y, W * 3, 600)
        ctx.clip()
        ctx.identity_matrix()
        pat = cairo.SurfacePattern(surf)
        pat.set_matrix(cairo.Matrix(1, 0, 0, -1, 0, 2 * ys))
        ctx.set_source(pat)
        mask = cairo.LinearGradient(0, ys, 0, ys + 170 * z)
        mask.add_color_stop_rgba(0, 0, 0, 0, alpha)
        mask.add_color_stop_rgba(1, 0, 0, 0, 0)
        ctx.mask(mask)
        ctx.restore()

    def _lit(self, ctx, M, surf, arr, ground, glow, refl):
        """Paint a figure layer with a dark separation halo, an additive glow and
        a floor reflection."""
        surf.flush()
        small = cv2.resize(arr, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        small = cv2.GaussianBlur(small, (0, 0), 5.0)
        self.glow_a[:] = cv2.resize(small, (W, H), interpolation=cv2.INTER_LINEAR)
        self.glow.mark_dirty()
        ctx.save()
        ctx.identity_matrix()
        ctx.set_source_rgba(0, 0, 0, 0.6)
        ctx.mask_surface(self.glow, 0, 0)
        ctx.restore()
        if glow > 0.01:
            self._paint(ctx, self.glow, cairo.OPERATOR_ADD, min(1.0, glow))
            if glow > 1.0:
                self._paint(ctx, self.glow, cairo.OPERATOR_ADD, min(1.0, glow - 1.0))
        self._reflect(ctx, M, surf, ground, refl)
        self._paint(ctx, surf)

    def _paint(self, ctx, surf, op=cairo.OPERATOR_OVER, alpha=1.0):
        ctx.save()
        ctx.identity_matrix()
        ctx.set_operator(op)
        ctx.set_source_surface(surf, 0, 0)
        ctx.paint_with_alpha(alpha)
        ctx.restore()

    def draw_set(self, ctx):
        g = cairo.RadialGradient(430, 1000, 0, 430, 1000, 760)
        g.add_color_stop_rgba(0, 0.15, 0.15, 0.16, 1)
        g.add_color_stop_rgba(0.55, 0.07, 0.07, 0.075, 1)
        g.add_color_stop_rgba(1, 0, 0, 0, 0)
        ctx.rectangle(-600, -400, W + 1200, H + 900)
        ctx.set_source(g)
        ctx.fill()
        self.floor_path(ctx)
        fg = cairo.LinearGradient(0, FLOOR_BACK_Y, 0, FLOOR_FRONT_Y)
        fg.add_color_stop_rgba(0, 0.10, 0.10, 0.105, 0.0)
        fg.add_color_stop_rgba(0.6, 0.12, 0.12, 0.125, 0.75)
        fg.add_color_stop_rgba(1, 0.17, 0.17, 0.175, 1)
        ctx.set_source(fg)
        ctx.fill()

    def draw_cliff(self, ctx):
        ctx.move_to(-600, FLOOR_FRONT_Y)
        ctx.line_to(EDGE_FRONT_X, FLOOR_FRONT_Y)
        for p in CLIFF_PTS:
            ctx.line_to(*p)
        ctx.line_to(-600, 2400)
        ctx.close_path()
        cg = cairo.LinearGradient(0, FLOOR_FRONT_Y, 0, 2300)
        cg.add_color_stop_rgb(0, 0.125, 0.125, 0.13)
        cg.add_color_stop_rgb(0.03, 0.085, 0.085, 0.09)
        cg.add_color_stop_rgb(0.5, 0.045, 0.045, 0.05)
        cg.add_color_stop_rgb(1, 0.012, 0.012, 0.014)
        ctx.set_source(cg)
        ctx.fill()
        rng = random.Random(5)
        for i in range(9):
            y = FLOOR_FRONT_Y + 60 + i * 95 + rng.uniform(-20, 20)
            ctx.move_to(-600, y)
            ctx.line_to(790 + rng.uniform(-10, 5), y + rng.uniform(-6, 6))
        ctx.set_source_rgba(1, 1, 1, 0.025)
        ctx.set_line_width(1.2)
        ctx.stroke()
        ctx.move_to(-600, FLOOR_FRONT_Y)
        ctx.line_to(EDGE_FRONT_X, FLOOR_FRONT_Y)
        ctx.set_source_rgba(0.62, 0.62, 0.64, 0.55)
        ctx.set_line_width(2.0)
        ctx.stroke()
        ctx.move_to(EDGE_FRONT_X, FLOOR_FRONT_Y)
        for p in CLIFF_PTS:
            ctx.line_to(*p)
        lg = cairo.LinearGradient(0, FLOOR_FRONT_Y, 0, 2000)
        lg.add_color_stop_rgba(0, 0.6, 0.6, 0.62, 0.55)
        lg.add_color_stop_rgba(1, 0.6, 0.6, 0.62, 0.0)
        ctx.set_source(lg)
        ctx.set_line_width(2.0)
        ctx.stroke()

    def render(self, frame):
        t = frame / FPS + ANIM_LEAD
        M = cam_matrix(t)
        z = M.xx
        ctx = cairo.Context(self.main)
        ctx.set_source_rgb(0, 0, 0)
        ctx.paint()
        ctx.set_matrix(M)
        self.draw_set(ctx)

        lc = cairo.Context(self.layer)
        lc.set_line_cap(cairo.LINE_CAP_ROUND)
        lc.set_line_join(cairo.LINE_JOIN_ROUND)
        echoes = ((0.08, 0.12), (0.04, 0.26), (0.0, 1.0))
        fall_echoes = ((0.09, 0.10), (0.06, 0.18), (0.03, 0.32), (0.0, 1.0))
        for r, R in enumerate(ROWS):
            members = [w for w in CROWD if w['row'] == r]
            self._clear(self.layer)
            lc.set_matrix(M)
            for w in members:
                for dt, a in echoes:
                    draw_walker(lc, w, t - dt, a, 'walk')
            top = M.transform_point(0, R['feet'] - 480 * R['s'])[1]
            bot = M.transform_point(0, R['feet'] + 40)[1]
            self._blur(self.layer, self.layer_a, R['blur'] * z, top - 20, bot + 20)
            self._reflect(ctx, M, self.layer, R['feet'], R['refl'])
            self._paint(ctx, self.layer)

            self._clear(self.layer)
            lc.set_matrix(M)
            drew = False
            for w in members:
                if walker_geom(w, t)['kind'] == 'fall' or walker_geom(w, t - 0.09)['kind'] == 'fall':
                    for dt, a in fall_echoes:
                        draw_walker(lc, w, t - dt, a, 'fall')
                    drew = True
            if drew:
                self._blur(self.layer, self.layer_a, (R['blur'] + 1.0) * z, top - 40, H)
                self._paint(ctx, self.layer)

        self.draw_cliff(ctx)

        # the people he has freed: lifted out of the crowd with a halo and a glow
        if t >= B(SAVE_BEATS[0]):
            self._clear(self.layer)
            lc.set_matrix(M)
            for w in SAVED_WALKERS:
                draw_walker(lc, w, t, 1.0, 'saved')
            self._lit(ctx, M, self.layer, self.layer_a, ROWS[FRONT]['feet'], saved_glow(t), 0.2)

        # the hero, on top of everything
        self._clear(self.hero)
        hc = cairo.Context(self.hero)
        hc.set_line_cap(cairo.LINE_CAP_ROUND)
        hc.set_line_join(cairo.LINE_JOIN_ROUND)
        hc.set_matrix(M)
        draw_hero_layer(hc, t)
        self._lit(ctx, M, self.hero, self.hero_a, HERO_GROUND, hero_glow(t), 0.22)

        ctx.save()
        ctx.set_matrix(M)
        draw_bands(ctx, t)
        draw_sparks(ctx, t)
        ctx.restore()

        # screen-space finishing
        ctx.identity_matrix()
        fl = 0.42 * pulse(t, DROP, 0.09)
        if fl > 0.004:
            ctx.set_operator(cairo.OPERATOR_ADD)
            ctx.set_source_rgba(1, 1, 1, fl)
            ctx.paint()
            ctx.set_operator(cairo.OPERATOR_OVER)
        vg = cairo.RadialGradient(W / 2, H * 0.55, 380, W / 2, H * 0.55, 1250)
        vg.add_color_stop_rgba(0, 0, 0, 0, 0)
        vg.add_color_stop_rgba(1, 0, 0, 0, 0.6)
        ctx.set_source(vg)
        ctx.paint()

        wm, _ = self.text.wm_surf
        ctx.set_source_surface(wm, 0, 1650)
        ctx.paint()
        cap = self.text.caption(t, frame)
        if cap is not None:
            ctx.set_source_surface(cap[0], 0, 338)
            ctx.paint()

        fade = smooth(seg(t, 0.0, 0.22)) * (1 - smooth(seg(t, DURATION - 0.55, DURATION - 0.05)))
        if fade < 0.999:
            ctx.set_source_rgba(0, 0, 0, 1 - fade)
            ctx.paint()
        self.main.flush()
        return self.main


# --------------------------------------------------------------------------
# output
# --------------------------------------------------------------------------
N_FRAMES = int(round(DURATION * FPS))


def render_chunk(args):
    i0, i1, path = args
    r = Renderer()
    cmd = ['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgra',
           '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
           '-vf', 'scale=out_color_matrix=bt709:out_range=tv',
           '-c:v', 'libx264', '-preset', 'slow', '-crf', '15', '-pix_fmt', 'yuv420p',
           '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(i0, i1):
        proc.stdin.write(bytes(r.render(f).get_data()))
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError('ffmpeg failed for ' + path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--audio', help='song file (audio is cut from AUDIO_START)')
    ap.add_argument('--out', default=os.path.join(HERE, 'output', 'money_empower_dont_follow.mp4'))
    ap.add_argument('--stills', help='comma separated times in seconds to render as PNG')
    ap.add_argument('--outdir', default=os.path.join(HERE, 'output'))
    ap.add_argument('--workers', type=int, default=os.cpu_count() or 4)
    a = ap.parse_args()

    if a.stills:
        os.makedirs(a.outdir, exist_ok=True)
        r = Renderer()
        for s in a.stills.split(','):
            f = int(round(float(s) * FPS))
            p = os.path.join(a.outdir, f'still_{float(s):05.2f}.png')
            r.render(f).write_to_png(p)
            print(p)
        return

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='me_follow_')
    n = max(1, a.workers)
    bounds = [round(i * N_FRAMES / n) for i in range(n + 1)]
    jobs = [(bounds[i], bounds[i + 1], os.path.join(tmp, f'seg{i:02d}.mp4')) for i in range(n)]
    print(f'rendering {N_FRAMES} frames ({DURATION:.2f} s) with {n} workers')
    with Pool(n) as pool:
        segs = pool.map(render_chunk, jobs)
    lst = os.path.join(tmp, 'list.txt')
    with open(lst, 'w') as fh:
        for s in segs:
            fh.write(f"file '{s}'\n")
    video = os.path.join(tmp, 'video.mp4')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst,
                    '-c', 'copy', video], check=True)
    dur = N_FRAMES / FPS
    if a.audio:
        # Decode to WAV first and cut by sample position: some sources carry a gap in
        # their AAC timestamps, so cutting the compressed stream by time can drift.
        wav = os.path.join(tmp, 'song.wav')
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', a.audio, '-vn', '-ac', '2',
                        '-ar', '44100', wav], check=True)
        af = (f'atrim=start={AUDIO_START:.4f}:duration={dur:.4f},asetpts=PTS-STARTPTS,'
              f'afade=t=in:st=0:d=0.03,afade=t=out:st={dur - 0.6:.3f}:d=0.6')
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', video, '-i', wav,
                        '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-af', af,
                        '-c:a', 'aac', '-b:a', '192k', '-ar', '44100', '-t', f'{dur:.4f}',
                        '-movflags', '+faststart', a.out], check=True)
    else:
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', video, '-c', 'copy',
                        '-movflags', '+faststart', a.out], check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    print('wrote', a.out)


if __name__ == '__main__':
    main()
