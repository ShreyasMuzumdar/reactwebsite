"""List the new BlackBox bodies (upright frame, mm) with material, centre, size and round axes,
in the same format as the old part table.
Usage: blender --background <work_reduced.blend> --python list_new.py -- <out.txt>
"""
import bpy, sys, math
from collections import Counter
from mathutils import Matrix, Vector

_a = sys.argv[sys.argv.index("--") + 1:]
out = _a[0]
MODE = _a[1] if len(_a) > 1 else "blackbox"
R = Matrix.Rotation(math.radians(-90), 4, "X")
if MODE == "blackbox":
    R = Matrix.Rotation(math.atan2(-181.3 - (-209.0), 729.85 - 410.5), 4, "X") @ R
elif MODE == "mantis":
    R = Matrix.Rotation(math.radians(90), 4, "X") @ R
rows = []
for o in bpy.context.scene.objects:
    if o.type != "MESH":
        continue
    p = [R @ o.matrix_world @ Vector(c) for c in o.bound_box]
    mn = Vector((min(v.x for v in p), min(v.y for v in p), min(v.z for v in p))) * 1000
    mx = Vector((max(v.x for v in p), max(v.y for v in p), max(v.z for v in p))) * 1000
    c, s = (mn + mx) / 2, mx - mn
    used = Counter(o.material_slots[f.material_index].material.name for f in o.data.polygons
                   if o.material_slots and o.material_slots[f.material_index].material)
    mat = used.most_common(1)[0][0] if used else "-"
    rnd = "/".join(a for a, (i, j) in (("X", (1, 2)), ("Y", (0, 2)), ("Z", (0, 1))) if abs(s[i] - s[j]) < 1.5 and s[i] > 8)
    rows.append(f"{o.name:15} {mat[:28]:28} c({c.x:7.1f},{c.y:6.1f},{c.z:6.1f}) s({s.x:5.1f},{s.y:5.1f},{s.z:5.1f}) {rnd}")
open(out, "w").write("\n".join(rows))
