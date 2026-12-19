#!/usr/bin/env python3
"""
Money Empower - "Stop chasing money" vertical short (1080x1920, 30 fps).

A crowd of stick figures marches toward a cliff edge, each one chasing a coin
that dangles from a stick strapped to its own back. One figure stops, snaps
the stick, plants the coin, and the coin stack compounds on every beat of the
music until it lifts him high above the crowd.

Every visual is a pure function of time, so frames render in parallel.

    python3 make_short.py --audio song.mp4 --out money_empower_short.mp4
    python3 make_short.py --stills 1.0,2.7,9.0 --outdir previews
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

CAPTION_1 = "STOP CHASING MONEY."
CAPTION_2 = "MAKE IT WORK FOR YOU."
CAPTION_1_BEAT = 4
CAPTION_2_BEAT = 12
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


def ease_in(u, p=2):
    return clamp(u) ** p


def ease_io(u):
    u = clamp(u)
    return 0.5 - 0.5 * math.cos(math.pi * u)


def ease_back(u, s=1.7):
    u = clamp(u) - 1.0
    return u * u * ((s + 1) * u + s) + 1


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
STRING = 60.0
COIN_R = 15.0
OUTLINE = (0.025, 0.025, 0.03)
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
    J = dict(hip=hip, neck=neck, sh=sh, head=head, up=up, lean=P['lean'])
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


def foot_rel(q):
    q %= 1.0
    half = STRIDE * DUTY / 2
    if q < DUTY:
        return half - 2 * half * (q / DUTY), FOOT_Y
    u = (q - DUTY) / (1 - DUTY)
    return -half + 2 * half * ease_io(u), FOOT_Y - LIFT * math.sin(math.pi * u)


def walk_pose(p, lean=0.07, swing=0.42, dx=(0.0, 0.0)):
    """Heel strikes at p = 0 (near leg) and p = 0.5 (far leg): i.e. on the beats.
    `dx` moves the near / far foot target (used to land the last step on the brink)."""
    h = WALK_H - BOB * math.cos(4 * math.pi * p)
    hip = (0.0, -h)
    P = dict(hx=0.0, hy=-h, lean=lean, head=-0.06)
    for side, q, d in (('n', p, dx[0]), ('f', p + 0.5, dx[1])):
        fx, fy = foot_rel(q)
        P[side + 'l'] = ik2(hip, (fx + d, fy), THIGH, SHIN, -1)
    c = math.cos(2 * math.pi * p)
    an, af = -swing * c, swing * c
    P['na'] = (an + lean, 0.25 + 0.35 * clamp(an / swing))
    P['fa'] = (af + lean, 0.25 + 0.35 * clamp(af / swing))
    return P


def stand_pose(lean=0.0, head=0.0, drop=0.0, feet=(12.0, -10.0)):
    h = 181.0 - drop
    hip = (0.0, -h)
    P = dict(hx=0.0, hy=-h, lean=lean, head=head)
    P['nl'] = ik2(hip, (feet[0], FOOT_Y), THIGH, SHIN, -1)
    P['fl'] = ik2(hip, (feet[1], FOOT_Y), THIGH, SHIN, -1)
    P['na'] = (0.12 + lean, 0.25)
    P['fa'] = (-0.08 + lean, 0.2)
    return P


def front_pose(drop=0.0, arms='relaxed'):
    """Facing the camera: symmetric limbs, knees bend outward."""
    h = 182.0 - drop
    hip = (0.0, -h)
    P = dict(hx=0.0, hy=-h, lean=0.0, head=0.0)
    P['nl'] = ik2(hip, (28.0, FOOT_Y), THIGH, SHIN, -1)
    P['fl'] = ik2(hip, (-28.0, FOOT_Y), THIGH, SHIN, +1)
    sh = (0.0, -h - SHOULDER_AT * TORSO)
    if arms == 'relaxed':
        P['na'], P['fa'] = (0.50, -0.16), (-0.50, 0.16)
    elif arms == 'victory':
        P['na'], P['fa'] = (2.50, 0.18), (-2.50, -0.18)
    else:  # hands on hips, elbows out
        P['na'] = ik2(sh, (17.0, -h - 4.0), UARM, FARM, -1)
        P['fa'] = ik2(sh, (-17.0, -h - 4.0), UARM, FARM, +1)
    return P


def pole_points(J):
    lean = J['lean']
    up = J['up']
    fwd = (math.cos(lean), math.sin(lean))
    sh, hd = J['sh'], J['head']

    def at(base, f, u):
        return (base[0] + f * fwd[0] + u * up[0], base[1] + f * fwd[1] + u * up[1])

    p0 = at(sh, -9.0, -6.0)
    p1 = at(hd, -16.0, HEAD_R + 30.0)
    c1 = at(hd, -8.0, HEAD_R + 66.0)
    c2 = at(hd, 80.0, HEAD_R + 68.0)
    p2 = at(hd, 150.0, HEAD_R + 40.0)
    return p0, p1, c1, c2, p2


def rig(P, psi, reach=0.0, near_target=None, near_u=0.0, near_sign=1):
    """Resolve the arms after the body: the far arm reaches for the dangling coin,
    the near arm can be pulled toward an IK target."""
    J0 = joints(P)
    pts = pole_points(J0)
    tip = pts[4]
    coin = (tip[0] + STRING * math.sin(psi), tip[1] + STRING * math.cos(psi))
    P = dict(P)
    if reach > 0:
        ik = ik2(J0['sh'], (coin[0] - 6.0, coin[1] + 4.0), UARM, FARM, +1)
        P['fa'] = lerp2(P['fa'], ik, reach)
    if near_target is not None and near_u > 0:
        ik = ik2(J0['sh'], near_target, UARM, FARM, near_sign)
        P['na'] = lerp2(P['na'], ik, near_u)
    return joints(P), pts, coin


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


def draw_pole(ctx, pts, col):
    p0, p1, c1, c2, p2 = pts
    for wdt, c in ((8.5, OUTLINE), (5.0, col)):
        ctx.move_to(*p0)
        ctx.line_to(*p1)
        ctx.curve_to(c1[0], c1[1], c2[0], c2[1], p2[0], p2[1])
        ctx.set_line_width(wdt)
        ctx.set_source_rgb(*c)
        ctx.stroke()


def draw_string(ctx, a, b, col, alpha=0.9):
    ctx.move_to(*a)
    ctx.line_to(*b)
    ctx.set_line_width(2.0)
    ctx.set_source_rgba(col[0], col[1], col[2], alpha)
    ctx.stroke()


GOLD_HI = (1.0, 0.94, 0.66)
GOLD_MID = (0.97, 0.76, 0.20)
GOLD_LO = (0.66, 0.43, 0.04)
GOLD_INK = (0.42, 0.26, 0.0)


def draw_coin(ctx, cx, cy, r, b=1.0, sx=1.0, sy=1.0):
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(sx, sy)
    g = cairo.RadialGradient(-r * 0.35, -r * 0.4, r * 0.05, 0, 0, r * 1.05)
    g.add_color_stop_rgb(0.0, *mul3(GOLD_HI, b))
    g.add_color_stop_rgb(0.55, *mul3(GOLD_MID, b))
    g.add_color_stop_rgb(1.0, *mul3(GOLD_LO, b))
    ctx.arc(0, 0, r, 0, 2 * math.pi)
    ctx.set_source(g)
    ctx.fill_preserve()
    ctx.set_source_rgb(*mul3(GOLD_INK, b))
    ctx.set_line_width(max(1.0, r * 0.13))
    ctx.stroke()
    ctx.arc(0, 0, r * 0.72, 0, 2 * math.pi)
    ctx.set_source_rgba(*mul3((0.62, 0.40, 0.0), b), 0.9)
    ctx.set_line_width(max(0.8, r * 0.075))
    ctx.stroke()
    if r * min(sx, sy) * 2 > 12:
        ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(r * 1.18)
        xb, yb, tw, th, _, _ = ctx.text_extents("$")
        ctx.move_to(-(xb + tw / 2), -(yb + th / 2))
        ctx.set_source_rgb(*mul3((0.50, 0.31, 0.0), b))
        ctx.show_text("$")
    ctx.restore()


def draw_body(ctx, J, body, far):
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


def draw_near_arm(ctx, J, body):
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
    dict(reach=False, feet=938.0, s=0.74, body=0.30, far=0.21, blur=2.1, refl=0.10, coin=0.42, pole=0.19),
    dict(reach=False, feet=1036.0, s=0.82, body=0.42, far=0.30, blur=1.5, refl=0.12, coin=0.58, pole=0.26),
    dict(reach=True, feet=1133.0, s=0.91, body=0.58, far=0.42, blur=0.8, refl=0.14, coin=0.78, pole=0.35),
    dict(reach=True, feet=1228.0, s=1.00, body=0.76, far=0.55, blur=0.0, refl=0.17, coin=1.00, pole=0.47),
]
FLOOR_BACK_Y, FLOOR_FRONT_Y = 880.0, 1290.0
EDGE_BACK_X, EDGE_FRONT_X = 846.0, 812.0
CLIFF_PTS = [(806, 1345), (817, 1398), (801, 1452), (810, 1515), (795, 1585), (805, 1650),
             (790, 1725), (799, 1805), (786, 1890), (793, 1990), (780, 2400)]


def edge_x(y):
    return lerp(EDGE_BACK_X, EDGE_FRONT_X, (y - FLOOR_BACK_Y) / (FLOOR_FRONT_Y - FLOOR_BACK_Y))


def build_crowd():
    crowd = []
    for r, R in enumerate(ROWS):
        rng = random.Random(1234 + 77 * r)
        s = R['s']
        v = SPEED * s
        ex = edge_x(R['feet']) + 26 * s
        x = ex + v * 2.2 - rng.uniform(0, 160 * s)
        xmin = -240 - v * DURATION
        while x > xmin:
            ph = rng.choice([0.0, 0.5])
            psi = rng.uniform(0, 2 * math.pi)
            rng.uniform(1.4, 2.8), rng.choice([1, 1, 1, -1])    # retired draws, kept so
            shade = rng.uniform(-0.035, 0.035)                  # the crowd layout stays
            rng.uniform(0.7, 1.0)                               # exactly as it was
            crowd.append(dict(row=r, x0=x, ph=ph, psi=psi, shade=shade,
                              seed=rng.uniform(0, 10)))
            x -= rng.uniform(155, 210) * s
    return crowd


# --------------------------------------------------------------------------
# walking off the edge
#
# Nobody steps onto thin air: a walker's last foothold is the last footstep that
# lands within half a step of the brink, or else the next step, shortened so it
# lands right on the brink. The step after that finds nothing: the standing knee
# gives way and the body topples forward over the planted foot like an inverted
# pendulum, leaves the edge with the speed and spin it picked up, and falls
# ballistically, arms flung up and legs running on air. The foot that pushed off
# slides over the lip of the rock before it drops, a foot that swings against
# the cliff face is stopped by it, and a collision guard keeps every other limb
# (and the stick and coin) outside the rock: anything that would touch it pushes
# the figure clear, and it never slides back in.
# --------------------------------------------------------------------------
HALF = STRIDE * DUTY / 2            # a foot lands this far ahead of the hip ...
LEAD = STRIDE / 2 - HALF            # ... and is this far behind it at the next heel strike
BRINK = 6.0                         # last foothold: foot centre this far behind the edge
G_FALL = 2300.0                     # gravity (local units / s^2)
TOPPLE_K = 8.0                      # pendulum stiffness while tipping over the planted foot
BUCKLE = 26.0                       # the standing knee gives way: the hip drops this much ...
BRACE_T = 0.22                      # ... over this long, as the other foot finds nothing
BETA_REL = (0.45, 0.6)              # body angle over the foot when the foot leaves the edge
KEEP = (0.12, 0.22)                 # share of the forward speed kept once airborne ...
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


def swing_psi(w, t):
    """The coin swinging on its string as the walker marches."""
    return -0.10 + 0.10 * math.sin(2 * math.pi * t / BEAT + w['psi'])


def fall_shape(w, t):
    """Unconstrained figure while falling: origin, then joints, stick and coin
    relative to it (local units, already turned by the body's pitch)."""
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
    # the coin's string keeps hanging (then flapping) in the world, not with the body
    u = smooth(tau / 0.4)
    psi = swing_psi(w, t) * (1 - u) + (-0.4 + 1.3 * math.sin(tau * 5 + w['seed'])) * u
    J, pts, coin = rig(P, psi + a, reach=(1.0 - smooth(tau / 0.25)) if R['reach'] else 0.0)
    J = dict(J)
    for k in POINTS:
        J[k] = rot((J[k][0] - org[0], J[k][1] - org[1]), c, s_)
    pts = tuple(rot((x - org[0], y - org[1]), c, s_) for (x, y) in pts)
    coin = rot((coin[0] - org[0], coin[1] - org[1]), c, s_)
    return ox, oy, J, pts, coin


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


def rock_push(w, ox, oy, J, pts, coin):
    """How far right the figure must move so that nothing of it is inside the cliff."""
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

    def line(a, b, r, n=5):
        for i in range(n):
            u = i / (n - 1.0)
            test(a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, r)

    for a_, b_ in SEGS:
        line(J[a_], J[b_], LIMB_R)
    test(J['head'][0], J['head'][1], HEAD_R + OUTL)
    p0, p1, c1, c2, p2 = pts
    line(p0, p1, 4.3, 3)
    for i in range(7):
        u = i / 6.0
        v_ = 1 - u
        test(v_ ** 3 * p1[0] + 3 * v_ * v_ * u * c1[0] + 3 * v_ * u * u * c2[0] + u ** 3 * p2[0],
             v_ ** 3 * p1[1] + 3 * v_ * v_ * u * c1[1] + 3 * v_ * u * u * c2[1] + u ** 3 * p2[1], 4.3)
    line(p2, coin, 1.5, 4)
    test(coin[0], coin[1], COIN_R + 2.0)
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
    _w['fall'] = plan_fall(_w)
    if -FALL_SHOW - 0.2 < _w['fall']['t_f'] < DURATION + 0.2:
        plan_pass(_w)
        plan_push(_w)


def walker_geom(w, t):
    """Returns (kind, world_x, world_y, J, pole_pts, coin, alpha); J, pole_pts and
    coin are in local units relative to (world_x, world_y)."""
    R = ROWS[w['row']]
    s = R['s']
    v = SPEED * s
    F = w['fall']
    if t < F['t_f']:
        P = walk_pose(t / CYCLE + w['ph'], dx=walk_dx(w, t))
        J, pts, coin = rig(P, swing_psi(w, t), reach=1.0 if R['reach'] else 0.0)
        return 'walk', w['x0'] + v * t, R['feet'], J, pts, coin, 1.0
    if 'push' not in F:                               # went over before the clip began
        return 'gone', 0.0, 0.0, None, None, None, 0.0
    tau = t - F['t_f']
    shape = fall_shape(w, t)
    ox, oy, J, pts, coin = shape
    return ('fall', ox + push_at(w, t, shape), oy, J, pts, coin,
            1.0 - smooth((tau - 0.55) / 0.95))


def draw_rigged(ctx, J, pts, coin, body, far, pole_col, coin_b, coin_r=COIN_R,
                show_pole=True, show_coin=True, string_from=None):
    if show_pole and pts is not None:
        draw_pole(ctx, pts, pole_col)
    draw_body(ctx, J, body, far)
    draw_near_arm(ctx, J, body)
    if show_coin and coin is not None:
        if string_from is not None:
            draw_string(ctx, string_from, coin, mix3(pole_col, (1, 1, 1), 0.35))
        draw_coin(ctx, coin[0], coin[1], coin_r, coin_b)


def draw_walker(ctx, w, t, alpha_mul=1.0, want='walk'):
    kind, x, y, J, pts, coin, alpha = walker_geom(w, t)
    if kind != want:
        return
    alpha *= alpha_mul
    if alpha <= 0.01:
        return
    R = ROWS[w['row']]
    s = R['s']
    body = gray(R['body'] + w['shade'])
    far = gray(R['far'] + w['shade'])

    def fn():
        ctx.save()
        ctx.translate(x, y)
        ctx.scale(s, s)
        draw_rigged(ctx, J, pts, coin, body, far, gray(R['pole']), R['coin'], string_from=pts[4])
        ctx.restore()

    if kind == 'walk':
        bbox = (x - 230 * s, y - 470 * s, 460 * s, 500 * s)
    else:
        bbox = (x - 520 * s, y - 520 * s, 1040 * s, 1040 * s)
    with_alpha(ctx, alpha, bbox, fn)


# --------------------------------------------------------------------------
# the hero
# --------------------------------------------------------------------------
HERO_S = 1.03
HERO_GROUND = 1258.0
HERO_X0 = 160.0
X_BRAKE = HERO_X0 + SPEED * HERO_S * B(2)
X_STOP = X_BRAKE + SPEED * HERO_S * (0.5 * BEAT) * 0.5
COIN_DX = 50.0
X_TOWER = X_STOP + COIN_DX * HERO_S
COIN_W, COIN_T = 74.0, 6.0
HOLD_POS = (58.0, -238.0)
CATCH_T = 0.5 * BEAT
TOWER_STEPS = [(8, 3), (9, 5), (10, 8), (11, 13), (12, 21), (13, 34), (14, 55), (15, 89)]


def tower_count(t, dur=0.24, s=1.6):
    if t < B(6):
        return 0.0
    prev = 1.0
    for k, c in TOWER_STEPS:
        if t < B(k):
            return prev
        u = (t - B(k)) / dur
        if u < 1:
            return prev + (c - prev) * ease_back(u, s)
        prev = c
    return prev


def tower_height(t):
    return tower_count(t) * COIN_T * HERO_S


def hero_psi(t):
    if t < B(2):
        return -0.10 + 0.10 * math.sin(2 * math.pi * t / BEAT + 0.7)
    tt = t - B(2)
    return (-0.10 * math.exp(-tt / 0.5)
            + 0.38 * math.sin(2 * math.pi * tt / 0.95) * math.exp(-tt / 0.9))


def hero_state(t):
    kb = t / BEAT
    p = t / CYCLE
    S = dict(x=X_STOP, ground=HERO_GROUND, white=0.0, pole=True, coin_mode='hang',
             coin_r=COIN_R, coin_flat=0.0, coin_pos=None, coin_behind=False, coin_spin=1.0)
    psi = hero_psi(t)
    near_target, near_u, reach, near_sign = None, 0.0, 0.0, 1

    if kb < 2.0:
        S['x'] = HERO_X0 + SPEED * HERO_S * t
        P, reach = walk_pose(p), 1.0
    elif kb < 2.5:
        u = seg(kb, 2.0, 2.5)
        S['x'] = X_BRAKE + SPEED * HERO_S * (0.5 * BEAT) * (u - u * u / 2)
        P = pose_blend(walk_pose(p), stand_pose(head=-0.1), smooth(u))
        reach = 1.0 - smooth(u)
    elif kb < 3.3:
        # reach back over the head and grab the stick
        u = smooth(seg(kb, 2.5, 3.2))
        P = stand_pose(head=-0.1 - 0.12 * u, lean=-0.02 * u)
        J0, pts0, _ = rig(P, psi)
        grab = (pts0[1][0] + 4.0, pts0[1][1] + 10.0)
        near_target, near_u, near_sign = lerp2(J0['nhand'], grab, u), 1.0, -1
    elif kb < 4.0:
        # strain against it (anticipation before the drop)
        u = ease_in(seg(kb, 3.3, 4.0))
        shake = 2.5 * math.sin(2 * math.pi * 13 * t) * u
        P = stand_pose(head=-0.22, lean=-0.02 - 0.06 * u, drop=8 * u)
        J0, pts0, _ = rig(P, psi)
        near_target = (pts0[1][0] + 4.0 + shake, pts0[1][1] + 10.0 + 3 * u)
        near_u, near_sign = 1.0, -1
    else:
        # the drop: rip the stick off, the coin flips into his hand
        S['pole'] = False
        S['white'] = 1.0
        S['coin_mode'] = 'hand'
        S['coin_r'] = lerp(COIN_R, 20.0, ease_out(seg(kb, 4.0, 4.5)))
        catch = (HOLD_POS[0] + 4.0, HOLD_POS[1] - 3.0)
        if kb < 5.45:
            P = stand_pose(head=lerp(-0.22, 0.3, ease_io(seg(kb, 4.1, 4.6))),
                           lean=lerp(-0.08, 0.04, ease_out(seg(kb, 4.0, 4.5))),
                           drop=8 * (1 - ease_out(seg(kb, 4.0, 4.3))))
            follow = (78.0, -392.0)
            if kb < 4.2:
                Js = SNAP_INFO['grab']
                near_target = lerp2(Js, follow, ease_out(seg(kb, 4.0, 4.2)))
            else:
                breathe = 2.0 * math.sin(2 * math.pi * (t - B(4.5)) / (2 * BEAT)) if kb > 4.5 else 0.0
                near_target = lerp2(follow, (HOLD_POS[0], HOLD_POS[1] + breathe), ease_io(seg(kb, 4.2, 4.5)))
            near_u = 1.0
            tau = t - DROP
            if tau < CATCH_T:
                c0 = SNAP_INFO['coin']
                g = 5000.0
                vx = (catch[0] - c0[0]) / CATCH_T
                vy = (catch[1] - c0[1] - 0.5 * g * CATCH_T ** 2) / CATCH_T
                S['coin_pos'] = (c0[0] + vx * tau, c0[1] + vy * tau + 0.5 * g * tau * tau)
                S['coin_spin'] = max(0.1, abs(math.cos(3 * math.pi * tau / CATCH_T)))
            else:
                S['coin_pos'] = (near_target[0] + 4.0, near_target[1] - 3.0)
        elif kb < 6.0:
            u = ease_io(seg(kb, 5.45, 5.95))
            P = stand_pose(head=0.28, lean=0.62 * u, drop=64 * u)
            floor_coin = (COIN_DX, -COIN_T / 2)
            near_target = lerp2(HOLD_POS, (floor_coin[0], floor_coin[1] - 6), u)
            near_u = 1.0
            S['coin_pos'] = lerp2((HOLD_POS[0] + 4, HOLD_POS[1] - 3), floor_coin, u)
            S['coin_flat'] = smooth(seg(kb, 5.72, 6.0))
        elif kb < 6.55:
            u = ease_io(seg(kb, 6.0, 6.55))
            P = stand_pose(head=0.28 * (1 - u) + 0.05 * u, lean=0.62 * (1 - u), drop=64 * (1 - u))
            near_target = lerp2((COIN_DX, -COIN_T - 6), (30.0, -95.0), u)
            near_u = 1.0 - u
            S['coin_mode'] = None
        elif kb < 7.0:
            u = seg(kb, 6.55, 7.0)
            S['x'] = lerp(X_STOP, X_TOWER, ease_io(u))
            S['ground'] = HERO_GROUND - COIN_T * HERO_S * smooth(seg(u, 0.4, 0.75))
            crouch = 18 * bump(u, 0.0, 0.18) * (1 - smooth(seg(u, 0.3, 0.5)))
            air = 34 * math.sin(math.pi * u)
            P = stand_pose(lean=0.12 * math.sin(math.pi * u), head=0.05, drop=crouch - air,
                           feet=(12.0 + 14 * math.sin(math.pi * u), -10.0 - 10 * math.sin(math.pi * u)))
            # tuck the feet up during the hop
            hip = (P['hx'], P['hy'])
            tuck = air * 0.75
            P['nl'] = ik2(hip, (12.0 + 18 * math.sin(math.pi * u), FOOT_Y - tuck), THIGH, SHIN, -1)
            P['fl'] = ik2(hip, (-10.0 - 6 * math.sin(math.pi * u), FOOT_Y - tuck), THIGH, SHIN, -1)
            S['coin_mode'] = None
        else:
            S['x'] = X_TOWER
            S['coin_mode'] = None
            S['ground'] = HERO_GROUND - tower_height(t)
            squash = 12 * bump(t, B(7), 0.07)
            for k, _ in TOWER_STEPS:
                squash += 10 * bump(t, B(k), 0.06)
            side = stand_pose(head=0.05, drop=squash)
            if kb < 16.0:
                front = front_pose(drop=squash, arms='relaxed')
                P = pose_blend(side, front, smooth(seg(kb, 7.2, 7.9)))
            elif kb < 17.6:
                P = pose_blend(front_pose(drop=squash, arms='relaxed'),
                               front_pose(drop=squash, arms='victory'), ease_out(seg(kb, 16.0, 16.28)))
            else:
                P = pose_blend(front_pose(drop=squash, arms='victory'),
                               front_pose(drop=squash, arms='hips'), ease_io(seg(kb, 17.6, 18.15)))

    J, pts, coin = rig(P, psi, reach=reach, near_target=near_target, near_u=near_u,
                       near_sign=near_sign)
    S['J'], S['pts'] = J, pts
    if S['coin_mode'] == 'hang':
        S['coin_pos'] = coin
    return S


def _snap_info():
    S = hero_state(DROP - 1e-4)
    J = S['J']
    return dict(grab=J['nhand'], coin=S['coin_pos'], pts=S['pts'])


SNAP_INFO = dict(grab=(0.0, -380.0), coin=(150.0, -338.0), pts=None)
SNAP_INFO.update(_snap_info())


def hero_glow(t):
    if t < DROP:
        return 0.0
    g = 0.7 + 1.0 * pulse(t, DROP, 0.22)
    for k in range(DROP_BEAT + 1, N_BEATS):
        g += (0.85 if k == 16 else 0.32) * pulse(t, B(k), 0.16)
    return g


def snapped_pole(t):
    """The stick flies off after the snap. Returns transformed pole points + alpha."""
    tau = t - DROP
    if tau < 0 or tau > 1.3:
        return None
    S0 = hero_state(DROP - 1e-4)
    pts = S0['pts']
    mx = sum(p[0] for p in pts) / len(pts)
    my = sum(p[1] for p in pts) / len(pts)
    ang = -6.5 * tau
    dx, dy = -230 * tau, -520 * tau + 0.5 * 2600 * tau * tau
    ca, sa = math.cos(ang), math.sin(ang)
    out = []
    for (px, py) in pts:
        rx, ry = px - mx, py - my
        out.append((mx + rx * ca - ry * sa + dx, my + rx * sa + ry * ca + dy))
    return out, 1.0 - smooth((tau - 0.5) / 0.8)


def draw_tower(ctx, t):
    count = tower_count(t)
    if count <= 0:
        return
    n = max(1, int(math.ceil(count - 1e-6)))
    h_total = count * COIN_T
    ct = h_total / n
    hw = COIN_W / 2

    def jit(i):
        return 2.0 * math.sin(i * 2.3) + 1.1 * math.sin(i * 5.7)

    g = cairo.LinearGradient(-hw, 0, hw, 0)
    for off, c in ((0.0, (0.40, 0.25, 0.02)), (0.16, (0.84, 0.60, 0.12)), (0.40, (1.0, 0.87, 0.45)),
                   (0.56, (0.98, 0.79, 0.28)), (0.82, (0.78, 0.54, 0.09)), (1.0, (0.36, 0.22, 0.01))):
        g.add_color_stop_rgb(off, *c)
    for i in range(n):
        ctx.rectangle(-hw + jit(i), -(i + 1) * ct, COIN_W, ct + 0.4)
    ctx.set_source(g)
    ctx.fill()
    for i in range(1, n):
        y = -i * ct
        ctx.move_to(-hw + jit(i), y)
        ctx.line_to(hw + jit(i), y)
    ctx.set_source_rgba(0.32, 0.19, 0.0, 0.8)
    ctx.set_line_width(1.1)
    ctx.stroke()
    # flash the coins that were just added (they enter at the bottom)
    prev = 1
    for k, c in TOWER_STEPS:
        if t >= B(k):
            a = 0.85 * pulse(t, B(k), 0.16)
            if a > 0.01:
                ctx.rectangle(-hw - 3, -(c - prev) * ct, COIN_W + 6, (c - prev) * ct)
                ctx.set_source_rgba(1.0, 0.95, 0.75, a)
                ctx.fill()
        prev = c
    # top face
    ctx.save()
    ctx.translate(jit(n - 1), -h_total)
    ctx.scale(1, 0.17)
    ctx.arc(0, 0, hw, 0, 2 * math.pi)
    ctx.restore()
    rg = cairo.LinearGradient(-hw, 0, hw, 0)
    rg.add_color_stop_rgb(0, 0.86, 0.64, 0.16)
    rg.add_color_stop_rgb(0.45, 1.0, 0.93, 0.62)
    rg.add_color_stop_rgb(1, 0.80, 0.56, 0.10)
    ctx.set_source(rg)
    ctx.fill_preserve()
    ctx.set_source_rgb(0.45, 0.29, 0.02)
    ctx.set_line_width(1.4)
    ctx.stroke()


def draw_hero(ctx, t):
    S = hero_state(t)
    J, pts = S['J'], S['pts']
    w = S['white']
    body = mix3(gray(0.95), gray(1.0), w)
    far = mix3(gray(0.72), gray(0.93), w)
    pole_col = gray(0.5)

    # tower (in world space, under the hero's feet)
    ctx.save()
    ctx.translate(X_TOWER, HERO_GROUND)
    ctx.scale(HERO_S, HERO_S)
    draw_tower(ctx, t)
    ctx.restore()

    ctx.save()
    ctx.translate(S['x'], S['ground'])
    ctx.scale(HERO_S, HERO_S)
    if S['pole']:
        draw_pole(ctx, pts, pole_col)
    draw_body(ctx, J, body, far)
    cp = S['coin_pos']
    mode = S['coin_mode']

    def coin():
        if cp is None or mode is None:
            return
        if S['pole']:
            draw_string(ctx, pts[4], cp, gray(0.7))
        f = S['coin_flat']
        r = S['coin_r']
        sx = lerp(S['coin_spin'], (COIN_W / 2) / r, f)
        sy = lerp(1.0, (COIN_T / 2) / r, f)
        draw_coin(ctx, cp[0], cp[1], r, 1.0, sx, sy)

    if S['coin_behind']:
        coin()
        draw_near_arm(ctx, J, body)
    else:
        draw_near_arm(ctx, J, body)
        coin()
    ctx.restore()

    sp = snapped_pole(t)
    if sp is not None:
        pp, a = sp
        ctx.save()
        ctx.translate(X_STOP, HERO_GROUND)
        ctx.scale(HERO_S, HERO_S)
        ctx.push_group()
        draw_pole(ctx, pp, pole_col)
        draw_string(ctx, pp[4], (pp[4][0] - 8, pp[4][1] + 46), gray(0.7))
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(a)
        ctx.restore()


def hero_world(t, local):
    S = hero_state(t)
    return (S['x'] + local[0] * HERO_S, S['ground'] + local[1] * HERO_S)


# --------------------------------------------------------------------------
# particles & ripples (deterministic)
# --------------------------------------------------------------------------
def build_fx():
    parts, ripples = [], []

    def burst(t0, x, y, n, sp, life, g, cols, seed, up=0.0, spread=math.pi, size=(2.5, 5.5)):
        rng = random.Random(seed)
        for _ in range(n):
            a = -math.pi / 2 + rng.uniform(-spread, spread)
            v = rng.uniform(*sp)
            parts.append(dict(t0=t0, x=x, y=y, vx=math.cos(a) * v, vy=math.sin(a) * v - up,
                              life=rng.uniform(0.6, 1.0) * life, g=g, col=rng.choice(cols),
                              size=rng.uniform(*size)))

    white = (1.0, 1.0, 1.0)
    golds = [(1.0, 0.85, 0.35), (1.0, 0.93, 0.6), (1.0, 0.75, 0.2)]
    S = hero_state(DROP + 1e-3)
    cx, cy = (S['x'] + S['coin_pos'][0] * HERO_S, S['ground'] + S['coin_pos'][1] * HERO_S)
    burst(DROP, cx, cy, 30, (260, 780), 0.75, 900, [white, white] + golds, 11)
    pts = hero_state(DROP - 1e-4)['pts']
    bx, by = X_STOP + pts[1][0] * HERO_S, HERO_GROUND + pts[1][1] * HERO_S
    burst(DROP, bx, by, 16, (200, 520), 0.6, 1200, [white], 12)
    burst(B(6), X_TOWER, HERO_GROUND - 4, 22, (140, 420), 0.65, 1400, golds, 13, spread=1.2)
    ripples.append(dict(t0=B(6), x=X_TOWER, y=HERO_GROUND, r=150, life=0.7, a=0.75))
    for i, (k, c) in enumerate(TOWER_STEPS):
        top = HERO_GROUND - c * COIN_T * HERO_S
        burst(B(k), X_TOWER, HERO_GROUND - 6, 8 + i, (180, 520), 0.55, 1500, golds, 20 + k, spread=1.35)
        ripples.append(dict(t0=B(k), x=X_TOWER, y=HERO_GROUND, r=120 + 12 * i, life=0.6, a=0.6))
        if k >= 12:
            burst(B(k), X_TOWER, top - 10, 6 + i, (120, 380), 0.6, 600, golds + [white], 40 + k)
    top = HERO_GROUND - 89 * COIN_T * HERO_S
    burst(B(16), X_TOWER, top - 200, 46, (300, 950), 1.15, 650, golds + [white, white], 77, size=(3, 7))
    for k in range(17, N_BEATS):
        burst(B(k), X_TOWER, top - 180, 10, (120, 360), 0.8, 300, golds + [white], 90 + k, size=(2, 4.5))
    return parts, ripples


PARTS, RIPPLES = build_fx()


def draw_fx(ctx, t):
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


def draw_rays(ctx, t):
    kb = t / BEAT
    if kb < 16:
        return
    a = 0.085 * smooth(seg(kb, 16.0, 16.6))
    for k in range(17, N_BEATS):
        a += 0.05 * pulse(t, B(k), 0.2)
    S = hero_state(t)
    cx, cy = X_TOWER, S['ground'] - 230 * HERO_S
    ctx.set_operator(cairo.OPERATOR_ADD)
    n = 10
    for i in range(n):
        ang = i * 2 * math.pi / n + 0.12 * (t - B(16)) + 0.2 * math.sin(i * 1.7)
        wdt = 0.05 + 0.025 * math.sin(i * 2.9)
        L = 1150
        g = cairo.RadialGradient(cx, cy, 30, cx, cy, L)
        g.add_color_stop_rgba(0, 1.0, 0.86, 0.45, a)
        g.add_color_stop_rgba(1, 1.0, 0.86, 0.45, 0.0)
        ctx.move_to(cx, cy)
        ctx.line_to(cx + L * math.cos(ang - wdt), cy + L * math.sin(ang - wdt))
        ctx.line_to(cx + L * math.cos(ang + wdt), cy + L * math.sin(ang + wdt))
        ctx.close_path()
        ctx.set_source(g)
        ctx.fill()
    ctx.set_operator(cairo.OPERATOR_OVER)


# --------------------------------------------------------------------------
# camera
# --------------------------------------------------------------------------
CAM_C = (470.0, 1080.0)


def camera(t):
    ty = 0.48 * tower_count(t, dur=0.6, s=0.0) * COIN_T * HERO_S
    z = 1.0 + 0.035 * smooth(seg(t, DROP, DURATION))
    for k in range(DROP_BEAT, N_BEATS):
        amp = 0.03 if k in (DROP_BEAT, 16) else 0.011
        z += amp * pulse(t, B(k), 0.11)
    return z, ty


def cam_matrix(t):
    z, ty = camera(t)
    return cairo.Matrix(z, 0, 0, z, CAM_C[0] * (1 - z), CAM_C[1] * (1 - z) + z * ty)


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
        self.cap = ImageFont.truetype(FONT_PATH, 40)
        self.wm = ImageFont.truetype(FONT_PATH, 25)
        self.tm = ImageFont.truetype(FONT_PATH, 13)
        self.track = 5.5
        self.wm_surf = self._watermark()

    def _line(self, draw, font, text, base_y, shown, frame, track, fill):
        widths = [font.getlength(c) for c in text]
        total = sum(widths) + track * (len(text) - 1)
        x = (W - total) / 2
        rng = random.Random(frame * 131 + len(text))
        for i, (ch, wd) in enumerate(zip(text, widths)):
            if i < shown:
                draw.text((x, base_y), ch, font=font, fill=fill, anchor='ls')
            elif i < shown + 3 and ch != ' ':
                g = rng.choice(SCRAMBLE)
                a = int(255 * (0.75 - 0.22 * (i - shown)))
                gx = x + (wd - font.getlength(g)) / 2
                draw.text((gx, base_y), g, font=font, fill=fill[:3] + (a,), anchor='ls')
            x += wd + track

    def caption(self, t, frame):
        band = Image.new('RGBA', (W, 150), (0, 0, 0, 0))
        d = ImageDraw.Draw(band)
        any_text = False
        for text, kbeat, base in ((CAPTION_1, CAPTION_1_BEAT, 62), (CAPTION_2, CAPTION_2_BEAT, 120)):
            t0 = B(kbeat)
            if t < t0:
                continue
            shown = int((t - t0) * 42.0)
            if shown <= 0 and (t - t0) < 1.0 / 42:
                shown = 0
            self._line(d, self.cap, text, base, min(shown, len(text)), frame, self.track,
                       (255, 255, 255, 255))
            any_text = True
        if not any_text:
            return None
        return pil_to_surface(band)

    def _watermark(self):
        img = Image.new('RGBA', (W, 60), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        track = 11.0
        widths = [self.wm.getlength(c) for c in BRAND]
        total = sum(widths) + track * (len(BRAND) - 1)
        x = (W - total) / 2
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

    def _blur(self, surf, arr, sigma, y0=0, y1=H):
        if sigma <= 0.05:
            return
        surf.flush()
        y0, y1 = max(0, int(y0)), min(H, int(y1))
        if y1 - y0 < 4:
            return
        arr[y0:y1] = cv2.GaussianBlur(arr[y0:y1], (0, 0), sigma)
        surf.mark_dirty()

    def _reflect(self, ctx, M, surf, feet_y, alpha, scene_clip):
        z = M.xx
        ys = M.transform_point(0, feet_y)[1]
        ctx.save()
        ctx.set_matrix(M)
        scene_clip(ctx)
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

    @staticmethod
    def floor_path(ctx):
        ctx.move_to(-600, FLOOR_BACK_Y)
        ctx.line_to(EDGE_BACK_X, FLOOR_BACK_Y)
        ctx.line_to(EDGE_FRONT_X, FLOOR_FRONT_Y)
        ctx.line_to(-600, FLOOR_FRONT_Y)
        ctx.close_path()

    def draw_set(self, ctx):
        # haze behind the crowd
        g = cairo.RadialGradient(430, 1000, 0, 430, 1000, 760)
        g.add_color_stop_rgba(0, 0.15, 0.15, 0.16, 1)
        g.add_color_stop_rgba(0.55, 0.07, 0.07, 0.075, 1)
        g.add_color_stop_rgba(1, 0, 0, 0, 0)
        ctx.rectangle(-600, -400, W + 1200, H + 900)
        ctx.set_source(g)
        ctx.fill()
        # floor top surface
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
        # strata
        rng = random.Random(5)
        for i in range(9):
            y = FLOOR_FRONT_Y + 60 + i * 95 + rng.uniform(-20, 20)
            ctx.move_to(-600, y)
            ctx.line_to(790 + rng.uniform(-10, 5), y + rng.uniform(-6, 6))
        ctx.set_source_rgba(1, 1, 1, 0.025)
        ctx.set_line_width(1.2)
        ctx.stroke()
        # front edge + jagged right edge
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
            # walkers
            self._clear(self.layer)
            lc.set_matrix(M)
            for w in members:
                for dt, a in echoes:
                    draw_walker(lc, w, t - dt, a, 'walk')
            top = M.transform_point(0, R['feet'] - 480 * R['s'])[1]
            bot = M.transform_point(0, R['feet'] + 40)[1]
            self._blur(self.layer, self.layer_a, R['blur'] * z, top - 20, bot + 20)
            self._reflect(ctx, M, self.layer, R['feet'], R['refl'], self.floor_path)
            ctx.save()
            ctx.identity_matrix()
            ctx.set_source_surface(self.layer, 0, 0)
            ctx.paint()
            ctx.restore()
            # fallers
            self._clear(self.layer)
            lc.set_matrix(M)
            drew = False
            for w in members:
                if walker_geom(w, t)[0] == 'fall' or walker_geom(w, t - 0.09)[0] == 'fall':
                    for dt, a in fall_echoes:
                        draw_walker(lc, w, t - dt, a, 'fall')
                    drew = True
            if drew:
                self._blur(self.layer, self.layer_a, (R['blur'] + 1.0) * z, top - 40, H)
                ctx.save()
                ctx.identity_matrix()
                ctx.set_source_surface(self.layer, 0, 0)
                ctx.paint()
                ctx.restore()

        self.draw_cliff(ctx)
        draw_rays(ctx, t)
        # hero layer + glow
        self._clear(self.hero)
        hc = cairo.Context(self.hero)
        hc.set_line_cap(cairo.LINE_CAP_ROUND)
        hc.set_line_join(cairo.LINE_JOIN_ROUND)
        hc.set_matrix(M)
        draw_hero(hc, t)
        self.hero.flush()
        gl = hero_glow(t)
        small = cv2.resize(self.hero_a, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        small = cv2.GaussianBlur(small, (0, 0), 5.0)
        self.glow_a[:] = cv2.resize(small, (W, H), interpolation=cv2.INTER_LINEAR)
        self.glow.mark_dirty()
        ctx.save()
        ctx.identity_matrix()
        ctx.set_source_rgba(0, 0, 0, 0.6)
        ctx.mask_surface(self.glow, 0, 0)
        ctx.restore()
        if gl > 0.01:
            ctx.save()
            ctx.identity_matrix()
            ctx.set_operator(cairo.OPERATOR_ADD)
            ctx.set_source_surface(self.glow, 0, 0)
            ctx.paint_with_alpha(min(1.0, gl))
            if gl > 1.0:
                ctx.paint_with_alpha(min(1.0, gl - 1.0))
            ctx.restore()
        self._reflect(ctx, M, self.hero, HERO_GROUND, 0.22, self.floor_path)
        ctx.save()
        ctx.set_matrix(M)
        draw_fx_ripples(ctx, t)
        ctx.restore()
        ctx.save()
        ctx.identity_matrix()
        ctx.set_source_surface(self.hero, 0, 0)
        ctx.paint()
        ctx.restore()
        ctx.save()
        ctx.set_matrix(M)
        draw_fx(ctx, t)
        ctx.restore()

        # screen-space finishing
        ctx.identity_matrix()
        fl = 0.42 * pulse(t, DROP, 0.09) + 0.22 * pulse(t, B(16), 0.12)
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


def draw_fx_ripples(ctx, t):
    ctx.set_operator(cairo.OPERATOR_ADD)
    for r in RIPPLES:
        tau = t - r['t0']
        if tau < 0 or tau > r['life']:
            continue
        u = tau / r['life']
        rad = r['r'] * ease_out(u)
        ctx.save()
        ctx.translate(r['x'], r['y'])
        ctx.scale(1, 0.16)
        ctx.arc(0, 0, max(1.0, rad), 0, 2 * math.pi)
        ctx.restore()
        ctx.set_line_width(3.0 * (1 - u) + 1)
        ctx.set_source_rgba(1.0, 0.82, 0.35, r['a'] * (1 - u) ** 1.5)
        ctx.stroke()
    ctx.set_operator(cairo.OPERATOR_OVER)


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
        surf = r.render(f)
        proc.stdin.write(bytes(surf.get_data()))
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError('ffmpeg failed for ' + path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--audio', help='song file (audio is cut from AUDIO_START)')
    ap.add_argument('--out', default=os.path.join(HERE, 'output', 'money_empower_short.mp4'))
    ap.add_argument('--stills', help='comma separated times in seconds to render as PNG')
    ap.add_argument('--outdir', default=os.path.join(HERE, 'output'))
    ap.add_argument('--workers', type=int, default=os.cpu_count() or 4)
    a = ap.parse_args()

    if a.stills:
        os.makedirs(a.outdir, exist_ok=True)
        r = Renderer()
        for s in a.stills.split(','):
            f = int(round(float(s) * FPS))
            surf = r.render(f)
            p = os.path.join(a.outdir, f'still_{float(s):05.2f}.png')
            surf.write_to_png(p)
            print(p)
        return

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='me_short_')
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
