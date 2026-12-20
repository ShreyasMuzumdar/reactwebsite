"""Measure the belt groove of BlackBox's round belt pulleys (axis along X).
Usage: blender --background --factory-startup --python pulley_groove.py -- <in.usdz> <names,comma> <out.txt>
"""
import bpy, sys
import numpy as np

src, names, out = sys.argv[sys.argv.index("--") + 1:][:3]
names = names.split(",")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.usd_import(filepath=src)
scene = bpy.context.scene
for o in [o for o in scene.objects if o.type == "MESH"]:
    for s in bpy.context.selected_objects:
        s.select_set(False)
    o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="LOOSE"); bpy.ops.object.mode_set(mode="OBJECT")
lines = []
for n in names:
    o = scene.objects[n]
    v = np.array([tuple(o.matrix_world @ p.co) for p in o.data.vertices]) * 1000
    cy, cz = (v[:, 1].max() + v[:, 1].min()) / 2, (v[:, 2].max() + v[:, 2].min()) / 2
    x = v[:, 0]; r = np.hypot(v[:, 1] - cy, v[:, 2] - cz)
    # outer profile: the largest radius at each position along the axle
    xs = np.unique(np.round(x, 2))
    prof = [(xx, r[np.abs(x - xx) < 0.02].max()) for xx in xs]
    rmax = max(p[1] for p in prof)
    inner = [p for p in prof if p[1] < rmax - 0.3]           # positions below the flanges
    flanges = [p for p in prof if p[1] >= rmax - 0.3]
    if inner:
        g = min(inner, key=lambda p: p[1])
        lines.append(f"{n}: axis Y {cy:.2f} Z {cz:.2f} | x {x.min():.2f}..{x.max():.2f} | flange r {rmax:.2f} at x "
                     f"{', '.join(f'{p[0]:.2f}' for p in flanges[:6])} | groove bottom r {g[1]:.2f} at x {g[0]:.2f} | profile "
                     + " ".join(f"({p[0]:.1f},{p[1]:.2f})" for p in prof))
    else:
        lines.append(f"{n}: no groove found; r max {rmax:.2f}")
open(out, "w").write("\n".join(lines))
