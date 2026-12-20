"""True lowest points (from vertices) of drive wheels and odometry-pod candidates, levelled frame.
Usage: blender --background <BlackBoxV2.blend> --python pod_inspect.py -- <out.txt>
"""
import bpy, sys, math
import numpy as np
from mathutils import Matrix

out = sys.argv[sys.argv.index("--") + 1]
R = Matrix.Rotation(math.atan2(-181.3 - (-209.0), 729.85 - 410.5), 4, "X") @ Matrix.Rotation(math.radians(-90), 4, "X")
names = ["Body1:298", "Body1:272", "Body1:285", "Body1:538",
         "Body1:308", "Body1:346", "Body1:347", "Body1:333", "Body1:315", "Body1:421", "Body1:422", "Body1:402", "Body1:386",
         "Body1:495", "Body1:496", "Body1:512", "Body1:455", "Body1:458", "Body1:460"]
lines = []
for n in names:
    o = bpy.data.objects.get(n)
    if o is None:
        lines.append(f"{n}: missing"); continue
    M = np.array(R @ o.matrix_world)
    P = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", P); P = P.reshape(-1, 3)
    W = (P @ M[:3, :3].T + M[:3, 3]) * 1000
    c = (W.max(0) + W.min(0)) / 2
    ext = W.max(0) - W.min(0)
    lines.append(f"{n:11} lowest {W[:,2].min():8.1f}  centre ({c[0]:7.1f},{c[1]:6.1f},{c[2]:7.1f})  extent ({ext[0]:5.1f},{ext[1]:5.1f},{ext[2]:5.1f})")
open(out, "w").write("\n".join(lines))
