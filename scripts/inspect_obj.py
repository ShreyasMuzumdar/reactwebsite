"""Report the objects inside OBJ files: names, sizes, positions, materials.
Usage: blender --background --factory-startup --python inspect_obj.py -- <out.txt> <a.obj> [b.obj ...]
"""
import bpy, sys, os
from collections import Counter
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
out, files = args[0], args[1:]
lines = []

for path in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.obj_import(filepath=path, use_split_groups=True)  # one object per Fusion body
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    pts = []
    rows = []
    for o in objs:
        bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
        pts += bb
        mn = Vector((min(p.x for p in bb), min(p.y for p in bb), min(p.z for p in bb)))
        mx = Vector((max(p.x for p in bb), max(p.y for p in bb), max(p.z for p in bb)))
        c, s = (mn + mx) / 2, mx - mn
        mats = ",".join(sorted({m.name for m in o.data.materials if m}))[:40]
        tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
        rows.append((o.name, c, s, tris, mats))
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    lines.append(f"=== {os.path.basename(path)}: {len(objs)} objects, {sum(r[3] for r in rows):,} triangles")
    lines.append(f"    overall min {tuple(round(v, 4) for v in mn)}  max {tuple(round(v, 4) for v in mx)}  (Blender units, Z-up)")
    base = Counter(r[0].split(":")[0].rstrip("0123456789._- ") for r in rows)
    lines.append("    name stems: " + "; ".join(f"{k} x{v}" for k, v in base.most_common(40)))
    lines.append("    biggest objects (name | centre | size | tris | materials):")
    for r in sorted(rows, key=lambda r: -(r[2].x * r[2].y * r[2].z))[:45]:
        lines.append(f"      {r[0][:60]} | ({r[1].x:.4f},{r[1].y:.4f},{r[1].z:.4f}) | {r[2].x:.4f}x{r[2].y:.4f}x{r[2].z:.4f} | {r[3]} | {r[4]}")
    lines.append("")

with open(out, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
