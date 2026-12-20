"""Gaps between StretchBot's carriage parts and the claw-arm chain (mm).
Usage: blender --background --factory-startup --python stretchbot_gaps.py -- <in.usdz> <carriage.json> <out.txt>
"""
import bpy, sys, json
from mathutils import Vector
from mathutils.bvhtree import BVHTree

src, car_file, out = sys.argv[sys.argv.index("--") + 1:][:3]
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

def tree(n):
    o = scene.objects[n]
    return BVHTree.FromPolygons([o.matrix_world @ v.co for v in o.data.vertices], [tuple(p.vertices) for p in o.data.polygons])

def gap(a, b):
    ta, tb = tree(a), tree(b)
    if ta.overlap(tb):
        return 0.0
    best = 1e9
    for x, y in ((a, b), (b, a)):
        t, o = tree(x), scene.objects[y]
        vs = o.data.vertices
        for k in range(0, len(vs), max(1, len(vs) // 400)):
            d = t.find_nearest(o.matrix_world @ vs[k].co)[3]
            if d is not None:
                best = min(best, d)
    return best * 1000

carriage = json.load(open(car_file))
chain = ["BlackBox.1503", "BlackBox.1500", "BlackBox.907", "BlackBox.908", "BlackBox.831", "BlackBox.833"]
lines = []
for c in chain:
    near = sorted(((gap(c, m), m) for m in carriage if m != c), key=lambda x: x[0])[:3]
    others = sorted(((gap(c, m), m) for m in chain if m != c), key=lambda x: x[0])[:3]
    lines.append(f"{c}: nearest carriage parts {[(m, round(d, 2)) for d, m in near]} | nearest chain parts {[(m, round(d, 2)) for d, m in others]}")
open(out, "w").write("\n".join(lines))
