"""List the parts around Shreybot's slides with their real (per-face) material.
Usage: blender --background --factory-startup --python shreybot_slide_parts.py -- <in.usdz> <out.txt>
"""
import bpy, sys
from collections import Counter
from mathutils import Vector, Matrix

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

rows = []
for o in scene.objects:
    if o.type != "MESH":
        continue
    p = [o.matrix_world @ Vector(c) for c in o.bound_box]
    mn = Vector((min(v.x for v in p), min(v.y for v in p), min(v.z for v in p))) * 1000
    mx = Vector((max(v.x for v in p), max(v.y for v in p), max(v.z for v in p))) * 1000
    c, s = (mn + mx) / 2, mx - mn
    if not (-70 <= c.x <= 15 and -135 <= c.y <= -50 and -30 <= c.z <= 350):
        continue
    used = Counter(o.material_slots[f.material_index].material.name for f in o.data.polygons
                   if o.material_slots and o.material_slots[f.material_index].material)
    mat = used.most_common(1)[0][0] if used else "-"
    rows.append((c.z, f"{o.name:14} {mat[:30]:30} centre ({c.x:7.1f},{c.y:7.1f},{c.z:6.1f})  size {s.x:5.1f} x {s.y:5.1f} x {s.z:5.1f}  zmin {mn.z:6.1f} zmax {mx.z:6.1f}"))
with open(out, "w") as f:
    f.write("\n".join(r for _, r in sorted(rows, reverse=True)))
