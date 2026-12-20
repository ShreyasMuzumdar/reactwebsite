"""Find a prepared robot's mecanum wheels (after the upright turn) from their vertices:
centres, axle direction, and the robot's centre, to work out which way is down and whether it is level.
Usage: blender --background <file.blend> --python wheel_find.py -- <out.txt>
"""
import bpy, sys, math
import numpy as np
from mathutils import Matrix

out = sys.argv[sys.argv.index("--") + 1]
R = np.array(Matrix.Rotation(math.radians(-90), 4, "X"))
lines, allpts = [], []
for o in bpy.data.objects:
    if o.type != "MESH" or not len(o.data.vertices):
        continue
    M = R @ np.array(o.matrix_world)
    P = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", P)
    W = (P.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]) * 1000
    lo, hi = W.min(0), W.max(0); ext = hi - lo
    allpts.append(lo); allpts.append(hi)
    s = np.sort(ext)
    # a whole mecanum wheel: two equal large dimensions (85-120 mm) and a width of 25-50 mm
    if 85 <= s[1] <= 120 and abs(s[2] - s[1]) < 3 and 25 <= s[0] <= 50:
        axis = "XYZ"[int(np.argmin(ext))]
        c = (lo + hi) / 2
        lines.append(f"{o.name:14} centre ({c[0]:8.1f},{c[1]:8.1f},{c[2]:8.1f})  extent ({ext[0]:6.1f},{ext[1]:6.1f},{ext[2]:6.1f})  axle {axis}  verts {len(W)}")
A = np.array(allpts)
lines.insert(0, f"robot box: x {A[:,0].min():.1f}..{A[:,0].max():.1f}  y {A[:,1].min():.1f}..{A[:,1].max():.1f}  z {A[:,2].min():.1f}..{A[:,2].max():.1f}")
open(out, "w").write("\n".join(lines))
