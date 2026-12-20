"""Debug the round-part detector on known round parts.
Usage: blender --background --factory-startup --python round_debug.py -- <in.usdz> <names,comma> <out.txt>
"""
import bpy, bmesh, sys
import numpy as np

src, names, out = sys.argv[sys.argv.index("--") + 1:][:3]
names = names.split(",")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.usd_import(filepath=src)
scene = bpy.context.scene
for o in [o for o in scene.objects if o.type == "MESH"]:
    for s in bpy.context.selected_objects:
        s.select_set(False)
    o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="LOOSE"); bpy.ops.object.mode_set(mode="OBJECT")
lines = []
for n in names:
    o = scene.objects.get(n)
    if o is None:
        lines.append(f"{n}: missing"); continue
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    P = np.array([v.co[:] for v in bm.verts])
    ext = float(np.ptp(P, axis=0).max()); tol = ext * 2e-4
    m = P.mean(0)
    vt = np.linalg.svd(P - m, full_matrices=False)[2]
    # axis candidates from face directions: on a turned part every side face points straight
    # out from the axis, so the axis is an eigenvector of the area-weighted normal matrix
    N = np.array([f.normal[:] for f in bm.faces]); A = np.array([f.calc_area() for f in bm.faces])
    M = (N * A[:, None]).T @ N
    ev = np.linalg.eigh(M)[1].T
    vt = np.vstack([ev, vt])
    res = []
    for k, a in enumerate(vt):
        # centre: middle of the outline in the plane across this axis
        u = np.cross(a, [1, 0, 0] if abs(a[0]) < 0.9 else [0, 1, 0]); u /= np.linalg.norm(u); w = np.cross(a, u)
        q = np.c_[(P - m) @ u, (P - m) @ w]
        mid = m + u * (q[:, 0].max() + q[:, 0].min()) / 2 + w * (q[:, 1].max() + q[:, 1].min()) / 2
        for label, ctr in (("mean", m), ("outline", mid)):
            d = P - ctr; h = d @ a; r = np.linalg.norm(d - np.outer(h, a), axis=1)
            for tf in (2e-4, 1e-3):
                keys = np.round(np.c_[h, r] / (ext * tf)).astype(np.int64)
                _, inv, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
                inv = inv.ravel()
                frac = float((counts[inv] >= 6).mean())
                sides = int(np.median(counts[counts >= 6])) if (counts >= 6).any() else 0
                res.append((frac, f"axis{k} {label} tol{tf}: on-ring {frac:.2f} sides {sides}"))
    res.sort(key=lambda x: -x[0])
    lines.append(f"{n} ({len(P)} verts, extent {ext*1000:.1f} mm): best -> " + " | ".join(r for _, r in res[:3]))
    bm.free()
open(out, "w").write("\n".join(lines))
