"""List parts in a box with their real (per-face) material, centre, size and round axis.
Usage: blender --background --factory-startup --python region_parts.py -- <in.usdz> <scale> <xmin,xmax,ymin,ymax,zmin,zmax> <out.txt>
"""
import bpy, sys
from collections import Counter
from mathutils import Vector, Matrix

src, scale, box, out = sys.argv[sys.argv.index("--") + 1:][:4]
scale = float(scale)
xmin, xmax, ymin, ymax, zmin, zmax = map(float, box.split(","))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.usd_import(filepath=src)
scene = bpy.context.scene
for o in [o for o in scene.objects if o.type == "MESH"]:
    for s in bpy.context.selected_objects:
        s.select_set(False)
    o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="LOOSE"); bpy.ops.object.mode_set(mode="OBJECT")
if scale != 1.0:
    for o in [o for o in scene.objects if o.parent is None]:
        o.matrix_world = Matrix.Scale(scale, 4) @ o.matrix_world
bpy.context.view_layer.update()
rows = []
for o in scene.objects:
    if o.type != "MESH":
        continue
    p = [o.matrix_world @ Vector(c) for c in o.bound_box]
    mn = Vector((min(v.x for v in p), min(v.y for v in p), min(v.z for v in p))) * 1000
    mx = Vector((max(v.x for v in p), max(v.y for v in p), max(v.z for v in p))) * 1000
    c, s = (mn + mx) / 2, mx - mn
    if not (xmin <= c.x <= xmax and ymin <= c.y <= ymax and zmin <= c.z <= zmax) or max(s) < 4:
        continue
    used = Counter(o.material_slots[f.material_index].material.name for f in o.data.polygons
                   if o.material_slots and o.material_slots[f.material_index].material)
    mat = used.most_common(1)[0][0] if used else "-"
    rnd = "/".join(a for a, (i, j) in (("X", (1, 2)), ("Y", (0, 2)), ("Z", (0, 1))) if abs(s[i] - s[j]) < 1.5 and s[i] > 8)
    rows.append((c.y, f"{o.name:15} {mat[:28]:28} c({c.x:7.1f},{c.y:6.1f},{c.z:6.1f}) s({s.x:5.1f},{s.y:5.1f},{s.z:5.1f}) {rnd}"))
open(out, "w").write("\n".join(r for _, r in sorted(rows)))
