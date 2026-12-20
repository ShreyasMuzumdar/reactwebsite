"""Which parts on Shreybot's box-servo axis touch the servo body and the box?
Usage: blender --background --factory-startup --python shreybot_horn.py -- <in.usdz> <out.txt>
"""
import bpy, sys
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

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

def bvh(n):
    o = scene.objects[n]
    return BVHTree.FromPolygons([o.matrix_world @ v.co for v in o.data.vertices],
                                [tuple(p.vertices) for p in o.data.polygons])

def gap_mm(a, b):
    ta, ob = bvh(a), scene.objects[b]
    if ta.overlap(bvh(b)):
        return 0.0
    vs = ob.data.vertices
    return min(ta.find_nearest(ob.matrix_world @ vs[k].co)[3] for k in range(0, len(vs), max(1, len(vs) // 500))) * 1000

stack = ["Shreybot.039", "Shreybot.022", "Shreybot.018", "Shreybot.021", "Shreybot.019", "Shreybot.020"]
lines = []
for n in stack:
    o = scene.objects[n]
    p = [o.matrix_world @ Vector(c) for c in o.bound_box]
    s = (Vector((max(v.x for v in p), max(v.y for v in p), max(v.z for v in p))) -
         Vector((min(v.x for v in p), min(v.y for v in p), min(v.z for v in p)))) * 1000
    mats = sorted({o.material_slots[f.material_index].material.name for f in o.data.polygons
                   if o.material_slots and o.material_slots[f.material_index].material})
    touch = {m: round(gap_mm(n, m), 2) for m in ["Shreybot.044", "Shreybot.047"] + [x for x in stack if x != n]}
    lines.append(f"{n}: size {s.x:.1f} x {s.y:.1f} x {s.z:.1f}, material {mats[:2]}, gaps (mm) {touch}")
open(out, "w").write("\n".join(lines))
