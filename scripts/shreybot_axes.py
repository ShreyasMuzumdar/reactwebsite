"""Long-axis direction of Shreybot's slide rails and nearby X-Rail / channel parts.
Usage: blender --background --factory-startup --python shreybot_axes.py -- <in.usdz> <out.txt>
"""
import bpy, sys, math
import numpy as np
from mathutils import Matrix, Vector

src, out = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.usd_import(filepath=src)
scene = bpy.context.scene
for o in [o for o in scene.objects if o.type == "MESH"]:
    for s in bpy.context.selected_objects:
        s.select_set(False)
    o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="LOOSE"); bpy.ops.object.mode_set(mode="OBJECT")
for o in [o for o in scene.objects if o.parent is None]:
    o.matrix_world = Matrix.Scale(0.01, 4) @ o.matrix_world
bpy.context.view_layer.update()

def axis(name):
    o = scene.objects[name]
    v = np.array([tuple(o.matrix_world @ p.co) for p in o.data.vertices]) * 1000
    # area-free check: use the bounding extremes along the PCA axis, and also the
    # direction between the centroids of the bottom and top 10 % of vertices
    d = np.linalg.svd(v - v.mean(0), full_matrices=False)[2][0]
    if d[2] < 0:
        d = -d
    t = v @ d
    lo, hi = v[t < np.percentile(t, 10)].mean(0), v[t > np.percentile(t, 90)].mean(0)
    e = (hi - lo) / np.linalg.norm(hi - lo)
    tilt = lambda a: math.degrees(math.atan2(math.hypot(a[0], a[1]), a[2]))
    return d, e, tilt(d), tilt(e), float(t.max() - t.min())

lines = []
for n in ["Shreybot.013", "Shreybot.012", "Shreybot.008", "Shreybot.007", "Shreybot.005", "Shreybot.004",
          "Shreybot.045", "Shreybot.014", "Shreybot", "Shreybot.414", "Shreybot.415", "Shreybot.420", "Shreybot.421"]:
    d, e, td, te, L = axis(n)
    lines.append(f"{n:14} length {L:6.1f}  PCA axis ({d[0]:+.3f},{d[1]:+.3f},{d[2]:+.3f}) tilt {td:5.2f}deg | "
                 f"end-to-end ({e[0]:+.3f},{e[1]:+.3f},{e[2]:+.3f}) tilt {te:5.2f}deg")
open(out, "w").write("\n".join(lines))
