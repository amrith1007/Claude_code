"""Render frames with Blender (bpy, Cycles CPU). python render.py <first> <last> [step]  → out/frames/f_00000.png + out/proj/f_00000.json"""
import sys, os, json, time, bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import scene
FPS = 24
a, b = int(sys.argv[1]), int(sys.argv[2]); step = int(sys.argv[3]) if len(sys.argv) > 3 else 1
samples = int(os.environ.get('SAMPLES', '24'))
sc = scene.build(); sc.cycles.samples = samples
if os.environ.get('PCT'): sc.render.resolution_percentage = int(os.environ['PCT'])
os.makedirs(f'{HERE}/out/frames', exist_ok=True); os.makedirs(f'{HERE}/out/proj', exist_ok=True)
for f in range(a, b + 1, step):
    out = f'{HERE}/out/frames/f_{f:05d}.png'
    if os.path.exists(out) and not os.environ.get('FORCE'): continue
    t = f / FPS; t0 = time.time()
    scene.pose(t)
    bpy.context.view_layer.update()
    proj = {}
    for k, p in scene.anchors(t).items():
        v = world_to_camera_view(sc, sc.camera, Vector(p)); proj[k] = [v.x * 1920, (1 - v.y) * 1080, v.z]
    json.dump(proj, open(f'{HERE}/out/proj/f_{f:05d}.json', 'w'))
    sc.render.filepath = out
    bpy.ops.render.render(write_still=True)
    print(f'frame {f} t={t:.2f} {time.time() - t0:.1f}s', flush=True)
