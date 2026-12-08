"""HOW MONEY WORKS — Blender scene, built and posed entirely from Python (bpy).
build() makes the set; pose(t) places every moving thing at time t (deterministic, any frame alone);
anchors() gives the world points the overlay text is pinned to."""
import math, bpy
from mathutils import Vector

DUR = 56.5
BASE_TOP = 0.30
COIN_R, COIN_H, PITCH = 0.25, 0.045, 0.049

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def seg(t, a, b): return clamp((t - a) / (b - a))
def lerp(a, b, p): return a + (b - a) * p
def eio(p): return p * p * p * (p * (6 * p - 15) + 10)        # quintic smooth
def eo(p): return 1 - (1 - p) ** 5

# ---------------------------------------------------------------- materials
def mat(name, color, rough=0.5, metal=0.0, extra=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*color, 1); b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    if extra: extra(m, b)
    return m

def walnut(m, b):
    nt = m.node_tree; N = nt.nodes
    tc = N.new('ShaderNodeTexCoord'); mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (0.08, 3.0, 1.0)
    wv = N.new('ShaderNodeTexNoise'); wv.inputs['Scale'].default_value = 6.0; wv.inputs['Detail'].default_value = 6; wv.inputs['Distortion'].default_value = 0.4
    cr = N.new('ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (0.10, 0.05, 0.025, 1); cr.color_ramp.elements[1].color = (0.24, 0.13, 0.07, 1)
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], wv.inputs['Vector'])
    nt.links.new(wv.outputs['Fac'], cr.inputs['Fac']); nt.links.new(cr.outputs['Color'], b.inputs['Base Color'])

def coin_rim(m, b):            # fine ridges on the edge, and a soft relief on the faces
    nt = m.node_tree; N = nt.nodes
    tc = N.new('ShaderNodeTexCoord'); wv = N.new('ShaderNodeTexWave'); wv.wave_type = 'RINGS'; wv.inputs['Scale'].default_value = 22.0
    bm = N.new('ShaderNodeBump'); bm.inputs['Strength'].default_value = 0.08
    nt.links.new(tc.outputs['Object'], wv.inputs['Vector']); nt.links.new(wv.outputs['Fac'], bm.inputs['Height']); nt.links.new(bm.outputs['Normal'], b.inputs['Normal'])

# ---------------------------------------------------------------- objects
def add_mesh(fn, name, m, loc=(0, 0, 0), **kw):
    fn(location=loc, **kw); o = bpy.context.active_object; o.name = name
    if m: o.data.materials.append(m)
    return o

def bevel(o, w=0.02, seg_=3):
    md = o.modifiers.new('bv', 'BEVEL'); md.width = w; md.segments = seg_; md.limit_method = 'ANGLE'
    bpy.context.view_layer.objects.active = o; bpy.ops.object.shade_smooth()
    return o

S = {}           # every posed object
A_X, B_X0, C_X = -7.0, 0.0, 9.5
STACKS_B = [10, 9, 8, 7, 6, 5]
B_TIMES = [26.9, 29.6, 31.9, 33.1, 34.1, 35.0]

def coin_obj(name, m, r=COIN_R, h=COIN_H):
    o = add_mesh(bpy.ops.mesh.primitive_cylinder_add, name, m, vertices=48, radius=r, depth=h)
    bevel(o, w=h * 0.25, seg_=2); return o

def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'
    sc.cycles.samples = 24; sc.cycles.use_denoising = True; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    sc.cycles.max_bounces = 3; sc.cycles.diffuse_bounces = 1; sc.cycles.glossy_bounces = 2; sc.cycles.transmission_bounces = 0; sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.05; sc.cycles.caustics_reflective = False; sc.cycles.caustics_refractive = False
    sc.render.use_persistent_data = True
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1920, 1080, 100
    sc.render.image_settings.file_format = 'PNG'
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.012, 0.014, 0.017, 1); w.node_tree.nodes['Background'].inputs['Strength'].default_value = 1.0

    M = {
        'floor': mat('floor', (0.030, 0.034, 0.040), 0.65),
        'walnut': mat('walnut', (0.2, 0.1, 0.05), 0.42, extra=walnut),
        'gold': mat('gold', (1.0, 0.72, 0.30), 0.26, 1.0, coin_rim),
        'silver': mat('silver', (0.86, 0.87, 0.90), 0.22, 1.0, coin_rim),
        'marble': mat('marble', (0.82, 0.80, 0.76), 0.30),
        'bread': mat('bread', (0.42, 0.18, 0.05), 0.6),
        'shoe': mat('shoe', (0.36, 0.04, 0.05), 0.45),
        'steel': mat('steel', (0.30, 0.32, 0.35), 0.38, 1.0),
        'crate': mat('crate', (0.55, 0.40, 0.22), 0.7),
    }
    # floor and a curved backdrop (cyclorama)
    fl = add_mesh(bpy.ops.mesh.primitive_plane_add, 'floor', M['floor'], size=80)
    bd = add_mesh(bpy.ops.mesh.primitive_cylinder_add, 'backdrop', M['floor'], (1.5, 10, 0), vertices=96, radius=12, depth=60)
    bd.rotation_euler = (0, math.pi / 2, 0); bd.scale = (1, 1, 1); bd.location = (1.5, 16, 12)
    # the board
    base = add_mesh(bpy.ops.mesh.primitive_cube_add, 'base', M['walnut'], (1.0, 0, BASE_TOP / 2), size=1)
    base.scale = (23.0, 3.6, BASE_TOP); bpy.ops.object.transform_apply(scale=True); bevel(base, 0.04, 3)

    # station A: two pedestals with goods
    for nm, x in (('pedA', A_X - 1.2), ('pedB', A_X + 1.2)):
        p = add_mesh(bpy.ops.mesh.primitive_cylinder_add, nm, M['marble'], (x, 0.15, BASE_TOP + 0.15), vertices=64, radius=0.48, depth=0.3); bevel(p, 0.02)
    br = add_mesh(bpy.ops.mesh.primitive_uv_sphere_add, 'bread', M['bread'], segments=48, ring_count=24, radius=1)
    br.scale = (0.42, 0.24, 0.19); bpy.ops.object.shade_smooth(); S['bread'] = br
    sh = add_mesh(bpy.ops.mesh.primitive_cube_add, 'shoes', M['shoe'], size=1); sh.scale = (0.56, 0.34, 0.26)
    bpy.ops.object.transform_apply(scale=True); bevel(sh, 0.035); S['shoes'] = sh
    S['coinA'] = coin_obj('coinA', M['gold'])
    S['priceBread'] = [coin_obj(f'pb{i}', M['gold']) for i in range(2)]
    S['priceShoes'] = [coin_obj(f'ps{i}', M['gold']) for i in range(5)]

    # station B: a vault and stacks of deposits / loans (bottom coin = the 10 % the bank keeps)
    v = add_mesh(bpy.ops.mesh.primitive_cube_add, 'vault', M['steel'], (B_X0 - 1.6, 0.55, BASE_TOP + 0.55), size=1)
    v.scale = (1.1, 0.9, 1.1); bpy.ops.object.transform_apply(scale=True); bevel(v, 0.06, 4)
    d = add_mesh(bpy.ops.mesh.primitive_cylinder_add, 'vaultdoor', M['silver'], (B_X0 - 1.6, 0.08, BASE_TOP + 0.55), vertices=64, radius=0.36, depth=0.06)
    d.rotation_euler = (math.pi / 2, 0, 0); bevel(d, 0.012)
    S['stacks'] = [[coin_obj(f'b{i}_{k}', M['silver'] if k == 0 else M['gold']) for k in range(n)] for i, n in enumerate(STACKS_B)]

    # station C: three crates of goods, a growing price stack behind each
    S['crates'] = []
    for i in range(3):
        c = add_mesh(bpy.ops.mesh.primitive_cube_add, f'crate{i}', M['crate'], (C_X - 1.0 + i * 1.0, 0.35, BASE_TOP + 0.26), size=0.52); bevel(c, 0.03)
    S['priceC'] = [[coin_obj(f'c{i}_{k}', M['gold']) for k in range(7)] for i in range(3)]

    # finale: one big coin
    S['big'] = coin_obj('big', M['gold'], r=1.0, h=0.16)

    # lights
    def area(name, loc, rot, energy, color, size):
        bpy.ops.object.light_add(type='AREA', location=loc); L = bpy.context.active_object; L.name = name
        L.data.energy = energy; L.data.color = color; L.data.size = size; L.rotation_euler = rot; return L
    area('key', (-5, -7, 8), (math.radians(45), 0, math.radians(-30)), 2600, (1.0, 0.86, 0.70), 5)
    area('rim', (6, 7, 5), (math.radians(-55), 0, math.radians(150)), 1200, (0.70, 0.82, 1.0), 4)
    area('top', (1, 0, 9), (0, 0, 0), 900, (1.0, 0.95, 0.88), 14)
    # camera
    bpy.ops.object.camera_add(); cam = bpy.context.active_object; sc.camera = cam; cam.data.lens = 35
    cam.data.dof.use_dof = True; cam.data.dof.aperture_fstop = 4.0
    S['cam'] = cam
    return sc

# ---------------------------------------------------------------- motion
def stack_z(k, top=BASE_TOP, h=COIN_H): return top + h / 2 + k * PITCH

def place(o, x, y, z, yaw=0.0, tilt=(0.0, 0.0), hide=False):
    o.location = (x, y, z); o.rotation_euler = (tilt[0], tilt[1], yaw)
    o.hide_render = hide

def cascade(coins, x, y, ts, dt=0.07, drop=0.5, top=BASE_TOP, from_xy=None, seed=0.0):
    """coins land bottom to top from ts; each drops (or arcs from from_xy) with an ease-out and an unwinding yaw"""
    for k, o in enumerate(coins):
        t0 = ts + k * dt; p = seg(T[0], t0, t0 + 0.32)
        if T[0] < t0: place(o, x, y, 0, hide=True); continue
        z1 = stack_z(k, top); jit = 0.012 * math.sin(k * 7.1 + seed)
        if from_xy:
            fx, fy, fz = from_xy; q = eo(p)
            px, py = lerp(fx, x, q), lerp(fy, y, q); pz = lerp(fz, z1, q) + math.sin(math.pi * q) * 0.6
        else:
            px, py, pz = x, y, z1 + drop * (1 - eo(p))
        place(o, px + jit, py + jit * .7, pz, yaw=(1 - eo(p)) * 1.6 + k * 0.7 + seed)

T = [0.0]
def ease_track(keys, t):
    """keys: [(time, value tuple)], eased between consecutive keys"""
    if t <= keys[0][0]: return keys[0][1]
    for (a, va), (b, vb) in zip(keys, keys[1:]):
        if t <= b: p = eio(seg(t, a, b)); return tuple(lerp(x, y, p) for x, y in zip(va, vb))
    return keys[-1][1]

CAM = [  # (time, (px,py,pz, tx,ty,tz))
    (0.0, (-14.0, -11.0, 6.2, -1.0, 0.0, 0.2)), (4.4, (-13.0, -9.5, 5.2, -2.5, 0.0, 0.3)),
    (6.2, (A_X, -4.7, 2.05, A_X, 0.0, 0.55)), (22.8, (A_X + 0.3, -4.2, 1.85, A_X, 0.0, 0.55)),
    (24.8, (B_X0 - 0.4, -6.2, 2.9, B_X0 + 0.7, 0.0, 0.7)), (36.0, (B_X0 + 4.2, -6.3, 3.2, B_X0 + 3.0, 0.0, 0.8)),
    (38.0, (C_X, -4.4, 2.4, C_X, 0.0, 0.5)), (44.8, (C_X - 0.3, -4.0, 2.2, C_X, 0.0, 0.5)),
    (47.6, (15.5, -11.0, 6.4, 2.5, 0.0, 0.2)), (48.6, (14.5, -10.5, 6.0, 2.0, 0.0, 0.2)),
    (51.0, (1.5, -9.0, 3.1, 1.5, -2.6, 0.3)), (56.5, (1.5, -8.3, 2.8, 1.5, -2.6, 0.3)),
]
BIG_XY = (1.5, -3.2)
T_BIG = 49.6; T_BIG_LAND = 50.3

def pose(t):
    T[0] = t
    # --- station A: trade
    bx0, sx0 = A_X - 1.2, A_X + 1.2; ped_top = BASE_TOP + 0.3
    hop1, hop2 = seg(t, 9.6, 10.4), seg(t, 11.0, 11.7)
    bx = lerp(bx0, A_X - 0.15, eio(hop1)); bx = lerp(bx, bx0, eio(hop2))
    bz = ped_top + 0.19 + 0.45 * math.sin(math.pi * hop1) * (hop1 < 1) + 0.35 * math.sin(math.pi * hop2) * (0 < hop2 < 1)
    if 0 < hop1 < 1 or 0 < hop2 < 1: pass
    elif hop1 >= 1 and hop2 <= 0: bz = BASE_TOP + 0.19     # resting on the board between the pedestals
    place(S['bread'], bx, 0.15, bz, yaw=0.15)
    wob = math.sin(seg(t, 10.4, 11.0) * math.pi * 3) * 0.12 * (1 - seg(t, 10.4, 11.0))
    place(S['shoes'], sx0, 0.15, ped_top + 0.13, yaw=-0.2 + wob)
    # --- station A: the coin drops between them
    tc0, tc1 = 16.6, 17.2
    if t < tc0: place(S['coinA'], A_X, -0.55, 0, hide=True)
    else:
        z1 = BASE_TOP + COIN_H / 2
        if t < tc1: p = seg(t, tc0, tc1); z = lerp(3.0, z1, p * p)
        else: u = t - tc1; z = z1 + abs(math.sin(u * 9)) * 0.18 * math.exp(-u * 5)
        spin = (1 - seg(t, tc1, tc1 + 1.2)) * math.sin(t * 6) * 0.35
        place(S['coinA'], A_X, -0.55, z, yaw=t * 2, tilt=(spin, 0))
    cascade(S['priceBread'], bx0, -0.85, 19.6, dt=0.12)
    cascade(S['priceShoes'], sx0, -0.85, 20.2, dt=0.12)
    # --- station B: deposit, loans
    for i, (coins, ts) in enumerate(zip(S['stacks'], B_TIMES)):
        x = B_X0 + i * 1.0
        src = None if i == 0 else (B_X0 + (i - 1) * 1.0, 0.0, stack_z(len(S['stacks'][i - 1])) + 0.2)
        cascade(coins, x, 0.0, ts, dt=0.085 if i == 0 else 0.07, drop=0.6, from_xy=src, seed=i)
    # --- station C: same goods, rising prices
    for i, coins in enumerate(S['priceC']):
        x = C_X - 1.0 + i * 1.0
        first, rest = coins[:3], coins[3:]
        cascade(first, x, -0.45, 38.6 + i * 0.25, dt=0.1)
        for k, o in enumerate(rest):
            t0 = 40.9 + k * 0.6 + i * 0.12; p = seg(t, t0, t0 + 0.35)
            if t < t0: place(o, x, -0.45, 0, hide=True); continue
            place(o, x, -0.45, stack_z(3 + k) + 0.6 * (1 - eo(p)), yaw=(1 - eo(p)) * 1.6 + k)
    # --- finale: the big coin falls, lands, settles
    big = S['big']; zl = 0.08
    if t < T_BIG: place(big, *BIG_XY, 0, hide=True)
    else:
        if t < T_BIG_LAND: p = seg(t, T_BIG, T_BIG_LAND); z = lerp(6.5, zl, p * p); tilt = (0.25 * (1 - p), 0.1)
        else:
            u = t - T_BIG_LAND; z = zl + abs(math.sin(u * 8)) * 0.25 * math.exp(-u * 6)
            tilt = (math.sin(u * 11) * 0.06 * math.exp(-u * 3), math.cos(u * 11) * 0.06 * math.exp(-u * 3))
        place(big, *BIG_XY, z, yaw=0.4 + 0.3 * seg(t, T_BIG, T_BIG_LAND), tilt=tilt)
    # --- camera
    px, py, pz, tx, ty, tz = ease_track(CAM, t)
    cam = S['cam']; cam.location = (px, py, pz)
    d = Vector((tx, ty, tz)) - Vector((px, py, pz))
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    cam.data.dof.focus_distance = d.length

def anchors(t):
    """world points the overlays are pinned to"""
    ped_top = BASE_TOP + 0.3
    a = {
        'bread': (A_X - 1.2, 0.15, ped_top + 0.75), 'shoes': (A_X + 1.2, 0.15, ped_top + 0.75),
        'mid': (A_X, 0.15, ped_top + 0.5),
        'pbread': (A_X - 1.2, -0.85, BASE_TOP + 0.25), 'pshoes': (A_X + 1.2, -0.85, BASE_TOP + 0.4),
        'vault': (B_X0 - 1.6, 0.55, BASE_TOP + 1.3),
        'cmid': (C_X, 0.35, BASE_TOP + 0.85), 'crates': (C_X, -0.45, BASE_TOP - 0.05),
    }
    for i, n in enumerate(STACKS_B): a[f'stack{i}'] = (B_X0 + i * 1.0, 0.0, stack_z(n) + 0.22)
    return a
