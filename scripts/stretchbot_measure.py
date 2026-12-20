"""Measure StretchBot's linkage bars and slide members (Blender frame, mm).
Usage: blender --background --factory-startup --python stretchbot_measure.py -- <in.usdz> <out.txt>
"""
import bpy, sys, math
import numpy as np
from mathutils import Vector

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
bpy.context.view_layer.update()

def verts(n):
    o = scene.objects[n]
    return np.array([tuple(o.matrix_world @ v.co) for v in o.data.vertices]) * 1000

lines = []
for n in ["BlackBox.837", "BlackBox.830", "BlackBox.834", "BlackBox.838"]:
    v = verts(n)
    c = v.mean(0)
    u, s, vt = np.linalg.svd(v - c, full_matrices=False)
    ax, wd = vt[0], vt[1]
    t, w = (v - c) @ ax, (v - c) @ wd
    length, width, thick = t.max() - t.min(), w.max() - w.min(), np.ptp((v - c) @ vt[2])
    e1 = c + ax * (t.min() + width / 2)          # pivot holes: half a bar-width in from each end
    e2 = c + ax * (t.max() - width / 2)
    lines.append(f"{n}: length {length:.1f} width {width:.1f} thick {thick:.1f} | pivots "
                 f"({e1[0]:.1f},{e1[1]:.1f},{e1[2]:.1f}) and ({e2[0]:.1f},{e2[1]:.1f},{e2[2]:.1f}) | axis ({ax[0]:+.3f},{ax[1]:+.3f},{ax[2]:+.3f})")
for n in ["BlackBox.108", "BlackBox.110", "BlackBox.109", "BlackBox.827", "BlackBox.829", "BlackBox.828",
          "BlackBox.609", "BlackBox.611", "BlackBox.610", "BlackBox.721", "BlackBox.722", "BlackBox.720"]:
    v = verts(n); c = v.mean(0)
    ax = np.linalg.svd(v - c, full_matrices=False)[2][0]
    if ax[1] < 0:
        ax = -ax
    t = (v - c) @ ax
    lines.append(f"{n}: centre ({c[0]:.1f},{c[1]:.1f},{c[2]:.1f}) axis ({ax[0]:+.4f},{ax[1]:+.4f},{ax[2]:+.4f}) "
                 f"y-range {v[:,1].min():.1f}..{v[:,1].max():.1f} length {t.max()-t.min():.1f}")
open(out, "w").write("\n".join(lines))
