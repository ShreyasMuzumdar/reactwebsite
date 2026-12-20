"""List every loose part of an old .usdz export (same frame and naming as the old rig scripts):
name, material, centre and size in mm.
Usage: blender --background --factory-startup --python list_usdz.py -- <in.usdz> <out.txt>
"""
import bpy, sys
from collections import Counter
from mathutils import Matrix, Vector

src, out = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.usd_import(filepath=src)
scene = bpy.context.scene
meshes = lambda: [o for o in scene.objects if o.type == "MESH"]
if len(meshes()) < 30:                                    # merged exports: split, as the old rig did
    for o in meshes():
        for s in bpy.context.selected_objects:
            s.select_set(False)
        o.select_set(True); bpy.context.view_layer.objects.active = o
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.separate(type="LOOSE"); bpy.ops.object.mode_set(mode="OBJECT")
pts = [o.matrix_world @ Vector(c) for o in meshes() for c in o.bound_box]
ext = max(max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3))
scale = 1.0
while ext * scale > 1.5:
    scale /= 10
rows = []
for o in meshes():
    p = [o.matrix_world @ Vector(c) * scale for c in o.bound_box]
    mn = Vector((min(v.x for v in p), min(v.y for v in p), min(v.z for v in p))) * 1000
    mx = Vector((max(v.x for v in p), max(v.y for v in p), max(v.z for v in p))) * 1000
    c, s = (mn + mx) / 2, mx - mn
    used = Counter(o.material_slots[f.material_index].material.name for f in o.data.polygons
                   if o.material_slots and o.material_slots[f.material_index].material)
    mat = used.most_common(1)[0][0] if used else "-"
    rows.append(f"{o.name:15} {mat[:28]:28} c({c.x:7.1f},{c.y:6.1f},{c.z:6.1f}) s({s.x:5.1f},{s.y:5.1f},{s.z:5.1f})")
open(out, "w").write("\n".join(rows))
