"""Nearest parts to a given part, with gaps, and their gaps to blocking parts (mm).
Usage: blender --background --factory-startup --python nearest_parts.py -- <in.usdz> <target> <blockers,comma> <out.txt>
"""
import bpy, sys
from mathutils import Vector
from mathutils.bvhtree import BVHTree

src, targets, blockers, out = sys.argv[sys.argv.index("--") + 1:][:4]
targets = [t for t in targets.split(",") if t]
blockers = [b for b in blockers.split(",") if b]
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
_t = {}
def tree(n):
    if n not in _t:
        o = scene.objects[n]
        _t[n] = BVHTree.FromPolygons([o.matrix_world @ v.co for v in o.data.vertices], [tuple(p.vertices) for p in o.data.polygons])
    return _t[n]
def bbox(n):
    o = scene.objects[n]
    p = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return Vector((min(v.x for v in p), min(v.y for v in p), min(v.z for v in p))), Vector((max(v.x for v in p), max(v.y for v in p), max(v.z for v in p)))
def gap(a, b):
    (amn, amx), (bmn, bmx) = bbox(a), bbox(b)
    if any(amn[i] - 0.02 > bmx[i] or bmn[i] - 0.02 > amx[i] for i in range(3)):
        return 99.0
    if tree(a).overlap(tree(b)):
        return 0.0
    best = 1e9
    for x, y in ((a, b), (b, a)):
        o = scene.objects[y]; vs = o.data.vertices
        for k in range(0, len(vs), max(1, len(vs) // 400)):
            d = tree(x).find_nearest(o.matrix_world @ vs[k].co)[3]
            if d is not None:
                best = min(best, d)
    return best * 1000
rows = []
for target in targets:
  for o in scene.objects:
    if o.type != "MESH" or o.name in targets:
        continue
    g = gap(target, o.name)
    if g < 5:
        mn, mx = bbox(o.name)
        s = (mx - mn) * 1000; c = (mn + mx) / 2 * 1000
        bl = {b: round(gap(o.name, b), 2) for b in blockers if b != o.name}
        bl = {k: v for k, v in bl.items() if v < 5}
        rows.append((g, f"[{target}] {o.name:16} gap {g:5.2f}  centre ({c.x:6.1f},{c.y:6.1f},{c.z:6.1f}) size {s.x:5.1f}x{s.y:5.1f}x{s.z:5.1f}  near blockers {bl}"))
open(out, "w").write("\n".join(r for _, r in sorted(rows)))
