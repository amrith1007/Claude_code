"""Render a bee inside a cozy room with Blender (bpy).

Usage:  python bee_in_house.py [output.png]
Needs the `bpy` module (pip install bpy) or run with: blender -b -P bee_in_house.py
"""
import math
import os
import sys

import bpy
from mathutils import Vector

OUT = sys.argv[-1] if sys.argv[-1].endswith(".png") else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "bee_in_house.png")

# ---------------------------------------------------------------- reset
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def mat(name, color, rough=0.5, metal=0.0, transmission=0.0, alpha=1.0,
        emission=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Transmission Weight"].default_value = transmission
    b.inputs["Alpha"].default_value = alpha
    if emission:
        b.inputs["Emission Color"].default_value = (*emission, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m


def assign(obj, m):
    obj.data.materials.append(m)
    return obj


def smooth(obj):
    for p in obj.data.polygons:
        p.use_smooth = True
    return obj


def cube(name, loc, scale, m, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        mod = o.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 3
    return assign(o, m)


def sphere(name, loc, scale, m, seg=48):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    return assign(smooth(o), m)


def cyl(name, loc, r, depth, m, rot=(0, 0, 0), verts=48):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth,
                                        location=loc, rotation=rot)
    o = bpy.context.object
    o.name = name
    return assign(smooth(o), m)


# ---------------------------------------------------------------- materials
wood_floor = bpy.data.materials.new("WoodFloor")
wood_floor.use_nodes = True
nt = wood_floor.node_tree
bsdf = nt.nodes["Principled BSDF"]
bsdf.inputs["Roughness"].default_value = 0.35
tc = nt.nodes.new("ShaderNodeTexCoord")
mp = nt.nodes.new("ShaderNodeMapping")
mp.inputs["Scale"].default_value = (0.4, 4.0, 1)
brick = nt.nodes.new("ShaderNodeTexBrick")
brick.inputs["Scale"].default_value = 1.0
brick.inputs["Mortar Size"].default_value = 0.004
brick.inputs["Brick Width"].default_value = 1.0
brick.inputs["Row Height"].default_value = 0.25
brick.inputs["Color1"].default_value = (0.42, 0.22, 0.09, 1)
brick.inputs["Color2"].default_value = (0.30, 0.15, 0.06, 1)
brick.inputs["Mortar"].default_value = (0.08, 0.04, 0.02, 1)
noise = nt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 40.0
grain_map = nt.nodes.new("ShaderNodeMapping")
grain_map.inputs["Scale"].default_value = (0.15, 3.0, 1)
mix = nt.nodes.new("ShaderNodeMix")
mix.data_type = "RGBA"
mix.blend_type = "MULTIPLY"
mix.inputs["Factor"].default_value = 0.35
nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
nt.links.new(tc.outputs["Object"], grain_map.inputs["Vector"])
nt.links.new(mp.outputs["Vector"], brick.inputs["Vector"])
nt.links.new(grain_map.outputs["Vector"], noise.inputs["Vector"])
nt.links.new(brick.outputs["Color"], mix.inputs["A"])
nt.links.new(noise.outputs["Color"], mix.inputs["B"])
nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])

wall = mat("Wall", (0.85, 0.72, 0.55), rough=0.9)
trim = mat("Trim", (0.95, 0.93, 0.88), rough=0.4)
table_wood = mat("TableWood", (0.32, 0.16, 0.07), rough=0.3)
cloth = mat("Cloth", (0.75, 0.15, 0.12), rough=0.8)
glass = mat("Glass", (0.9, 0.95, 1.0), rough=0.02, transmission=1.0)
ceramic = mat("Vase", (0.15, 0.35, 0.65), rough=0.15)
stem = mat("Stem", (0.10, 0.35, 0.08), rough=0.6)
petal = mat("Petal", (1.0, 0.75, 0.1), rough=0.5)
centre = mat("FlowerCentre", (0.25, 0.12, 0.03), rough=0.8)
frame = mat("Frame", (0.55, 0.40, 0.12), rough=0.3, metal=0.6)
painting = mat("Painting", (0.25, 0.45, 0.55), rough=0.7)
sky = mat("Sky", (0.6, 0.8, 1.0), emission=(0.6, 0.8, 1.0), strength=4.0)

# Bee materials: stripes via wave texture along body axis
bee_body = bpy.data.materials.new("BeeBody")
bee_body.use_nodes = True
nt = bee_body.node_tree
bsdf = nt.nodes["Principled BSDF"]
bsdf.inputs["Roughness"].default_value = 0.55
bsdf.inputs["Coat Weight"].default_value = 0.3
tc = nt.nodes.new("ShaderNodeTexCoord")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
mathn = nt.nodes.new("ShaderNodeMath")
mathn.operation = "SINE"
mul = nt.nodes.new("ShaderNodeMath")
mul.operation = "MULTIPLY"
mul.inputs[1].default_value = 9.0
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.interpolation = "EASE"
ramp.color_ramp.elements[0].position = 0.45
ramp.color_ramp.elements[0].color = (0.02, 0.015, 0.01, 1)
ramp.color_ramp.elements[1].position = 0.55
ramp.color_ramp.elements[1].color = (1.0, 0.62, 0.02, 1)
nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
nt.links.new(sep.outputs["X"], mul.inputs[0])
nt.links.new(mul.outputs[0], mathn.inputs[0])
nt.links.new(mathn.outputs[0], ramp.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

bee_black = mat("BeeBlack", (0.02, 0.02, 0.02), rough=0.4)
bee_fuzz = mat("BeeThorax", (0.55, 0.35, 0.05), rough=0.9)
bee_eye = mat("BeeEye", (0.01, 0.01, 0.01), rough=0.05)
wing = bpy.data.materials.new("Wing")
wing.use_nodes = True
wb = wing.node_tree.nodes["Principled BSDF"]
wb.inputs["Base Color"].default_value = (0.85, 0.92, 1.0, 1)
wb.inputs["Roughness"].default_value = 0.05
wb.inputs["Transmission Weight"].default_value = 0.6
wb.inputs["Alpha"].default_value = 0.7
wb.inputs["Thin Film Thickness"].default_value = 450.0

# ---------------------------------------------------------------- room
cube("Floor", (0, 0, -0.05), (8, 6, 0.05), wood_floor)
cube("BackWallL", (-2.6, 3, 2), (2.4, 0.1, 2), wall)
cube("BackWallR", (2.6, 3, 2), (2.4, 0.1, 2), wall)
cube("BackWallBottom", (0, 3, 0.6), (0.2, 0.1, 0.6), wall)
cube("BackWallTop", (0, 3, 3.5), (0.2, 0.1, 0.5), wall)
cube("SideWall", (-3.5, 0, 2), (0.1, 5, 2), wall)
cube("Baseboard", (2, 2.88, 0.08), (6, 0.03, 0.08), trim)
# window: wide opening in back wall
for n in ("BackWallL", "BackWallR", "BackWallBottom", "BackWallTop"):
    bpy.data.objects.remove(bpy.data.objects[n])
cube("WallLeft", (-3.0, 3, 2), (2.0, 0.1, 2), wall)
cube("WallRight", (4.5, 3, 2), (3.5, 0.1, 2), wall)
cube("WallBelow", (0, 3, 0.55), (1.0, 0.1, 0.55), wall)
cube("WallAbove", (0, 3, 3.5), (1.0, 0.1, 0.5), wall)
cube("Sill", (0, 2.85, 1.12), (1.15, 0.2, 0.04), trim, bevel=0.01)
cube("FrameL", (-1.0, 2.95, 2.05), (0.05, 0.08, 0.95), trim)
cube("FrameR", (1.0, 2.95, 2.05), (0.05, 0.08, 0.95), trim)
cube("FrameT", (0, 2.95, 3.0), (1.05, 0.08, 0.05), trim)
cube("MullionV", (0, 2.97, 2.05), (0.025, 0.04, 0.95), trim)
cube("MullionH", (0, 2.97, 2.05), (1.0, 0.04, 0.025), trim)
cube("Pane", (0, 2.99, 2.05), (1.0, 0.005, 0.95), glass)
cube("SkyBackdrop", (0, 6, 2.5), (6, 0.05, 4), sky)
grass = mat("Grass", (0.25, 0.55, 0.15), emission=(0.25, 0.55, 0.15), strength=1.2)
hill = sphere("Hill", (-1.5, 5.8, -1.2), (4.0, 0.2, 2.9), grass)
hill2 = sphere("Hill2", (2.5, 5.7, -1.6), (4.5, 0.2, 3.0), grass)

# picture on the wall
cube("PictureFrame", (-2.2, 2.88, 2.2), (0.55, 0.03, 0.4), frame, bevel=0.02)
cube("Picture", (-2.2, 2.85, 2.2), (0.48, 0.01, 0.33), painting)

# ---------------------------------------------------------------- table
cyl("TableTop", (0.6, 0.6, 0.9), 0.9, 0.06, table_wood, verts=96)
cyl("TableLeg", (0.6, 0.6, 0.45), 0.07, 0.9, table_wood)
cyl("TableBase", (0.6, 0.6, 0.03), 0.4, 0.05, table_wood)
cyl("Cloth", (0.6, 0.6, 0.935), 0.55, 0.01, cloth, verts=96)

# vase + flowers
bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, location=(0.75, 0.85, 1.12))
vase = bpy.context.object
vase.scale = (0.16, 0.16, 0.2)
assign(smooth(vase), ceramic)
cyl("VaseNeck", (0.75, 0.85, 1.32), 0.07, 0.12, ceramic)


def flower(base, top, size, face=(-1.6, -2.6, 1.85)):
    base, top = Vector(base), Vector(top)
    d = top - base
    cyl("Stem", (base + top) / 2, 0.012, d.length, stem,
        rot=d.to_track_quat("Z", "Y").to_euler(), verts=12)
    head = bpy.data.objects.new("FlowerHead", None)
    scene.collection.objects.link(head)
    head.location = top
    # tilt the flower face partway toward the camera
    view = (Vector(face) - top).normalized()
    facing = (view + Vector((0, 0, 1.2))).normalized()
    head.rotation_euler = facing.to_track_quat("Z", "Y").to_euler()
    c = sphere("Centre", (0, 0, 0), (size * 0.35, size * 0.35, size * 0.18), centre, seg=24)
    c.parent = head
    for i in range(12):
        a = i * math.tau / 12
        p = Vector((math.cos(a), math.sin(a), 0)) * size * 0.62
        o = sphere("Petal", p, (size * 0.42, size * 0.15, size * 0.04), petal, seg=16)
        o.rotation_euler = (0, 0, a)
        o.parent = head


flower((0.75, 0.85, 1.3), (0.62, 0.78, 1.85), 0.22)
flower((0.75, 0.85, 1.3), (0.98, 0.95, 1.72), 0.2)
flower((0.75, 0.85, 1.3), (0.8, 1.08, 1.98), 0.21)

# ---------------------------------------------------------------- bee
bee = bpy.data.objects.new("Bee", None)
scene.collection.objects.link(bee)
parts = []

abdomen = sphere("Abdomen", (-0.22, 0, 0), (0.32, 0.2, 0.2), bee_body)
abdomen.rotation_euler = (0, math.radians(-10), 0)
parts.append(abdomen)
parts.append(sphere("Thorax", (0.12, 0, 0.03), (0.15, 0.15, 0.15), bee_fuzz))
parts.append(sphere("Head", (0.3, 0, 0.02), (0.1, 0.12, 0.11), bee_black))
for s in (1, -1):
    parts.append(sphere("Eye", (0.34, s * 0.085, 0.05), (0.05, 0.035, 0.07), bee_eye, seg=24))
    # antennae
    a = cyl("Antenna", (0.42, s * 0.05, 0.15), 0.008, 0.2, bee_black,
            rot=(s * math.radians(-20), math.radians(40), 0), verts=8)
    parts.append(a)
    parts.append(sphere("AntennaTip", (0.48, s * 0.085, 0.23), (0.02, 0.02, 0.02), bee_black, seg=12))
    # wings: sweep outward/back from the top of the thorax, tilted up
    for ang, ln, up in ((115, 0.34, 30), (140, 0.24, 22)):
        a = math.radians(ang)
        d = Vector((math.cos(a), s * math.sin(a), math.tan(math.radians(up)) * 0.6)).normalized()
        w = sphere("Wing", Vector((0.1, 0, 0.15)) + d * ln, (ln * 1.15, 0.13, 0.006), wing, seg=24)
        w.rotation_euler = (s * math.radians(-up), 0, s * a if s > 0 else -a)
        parts.append(w)
    # legs
    for i, x in enumerate((0.2, 0.1, 0.0)):
        leg = cyl("Leg", (x, s * 0.16, -0.12), 0.012, 0.22, bee_black,
                  rot=(s * math.radians(35), math.radians(-15 + i * 15), 0), verts=8)
        parts.append(leg)
stinger = cyl("Stinger", (-0.56, 0, -0.06), 0.015, 0.08, bee_black,
              rot=(0, math.radians(100), 0), verts=8)
parts.append(stinger)

for p in parts:
    p.parent = bee
bee.location = (-0.05, 0.6, 1.95)
bee.rotation_euler = (math.radians(-8), math.radians(-12), math.radians(-30))
bee.scale = (0.55, 0.55, 0.55)

# ---------------------------------------------------------------- lights & camera
bpy.ops.object.light_add(type="SUN", location=(0, 8, 6))
sun = bpy.context.object
sun.data.energy = 4.0
sun.data.color = (1.0, 0.9, 0.75)
sun.data.angle = math.radians(3)
sun.rotation_euler = (math.radians(-55), 0, math.radians(195))

bpy.ops.object.light_add(type="AREA", location=(2.5, -2.5, 3.2))
fill = bpy.context.object
fill.data.energy = 250
fill.data.size = 3
fill.data.color = (1.0, 0.85, 0.7)
fill.rotation_euler = (math.radians(50), 0, math.radians(40))

world = bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.4, 0.5, 0.6, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.3

bpy.ops.object.camera_add(location=(-1.6, -2.6, 1.85))
cam = bpy.context.object
scene.camera = cam
cam.data.lens = 40
target = Vector((0.25, 0.75, 1.6))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.dof.use_dof = True
cam.data.dof.focus_object = bee
cam.data.dof.aperture_fstop = 2.8

# ---------------------------------------------------------------- render
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = int(os.environ.get("SAMPLES", 128))
scene.cycles.use_denoising = True
scene.render.resolution_x = 1600
scene.render.resolution_y = 1000
scene.render.resolution_percentage = int(os.environ.get("RES_PCT", 100))
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print("Saved", OUT)
