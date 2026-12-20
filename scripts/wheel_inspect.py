"""Inspect the BlackBoxV2 wheels: which bodies share the rear wheels' meshes, and their orientation.
Usage: blender --background <BlackBoxV2.blend> --python wheel_inspect.py -- <out.txt>
"""
import bpy, sys, math
from mathutils import Matrix, Vector

out = sys.argv[sys.argv.index("--") + 1]
R = Matrix.Rotation(math.radians(-90), 4, "X")          # upright, as the rig does
lines = []
for name in ("Body1:298", "Body1:272", "Body1:285", "Body1:538"):
    o = bpy.data.objects.get(name)
    if o is None:
        lines.append(f"{name}: missing"); continue
    me = o.data
    users = [u.name for u in bpy.data.objects if u.type == "MESH" and u.data == me]
    M = R @ o.matrix_world
    # the wheel's axle: its mesh's thinnest direction, turned into the upright world frame
    import numpy as np
    P = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", P); P = P.reshape(-1, 3)
    vt = np.linalg.svd(P - P.mean(0), full_matrices=False)[2]
    ax_local = Vector(tuple(vt[2]))
    ax = (M.to_3x3() @ ax_local).normalized()
    c = M @ Vector(tuple(P.mean(0)))
    lines.append(f"{name}: mesh '{me.name}' shared by {users} | centre ({c.x*1000:.1f}, {c.y*1000:.1f}, {c.z*1000:.1f}) mm"
                 f" | axle ({ax.x:+.3f}, {ax.y:+.3f}, {ax.z:+.3f}) | {len(me.vertices)} verts")
open(out, "w").write("\n".join(lines))
