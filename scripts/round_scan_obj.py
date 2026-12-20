"""Run the round-part detector on every body in an OBJ export and summarise.
Usage: blender --background --factory-startup --python round_scan_obj.py -- <file.obj> <out.txt>
"""
import bpy, bmesh, sys
import numpy as np

src, out = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=src)
scene = bpy.context.scene
for o in [o for o in scene.objects if o.type == "MESH"]:
    for s in bpy.context.selected_objects:
        s.select_set(False)
    o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-6)
    bpy.ops.mesh.separate(type="LOOSE"); bpy.ops.object.mode_set(mode="OBJECT")

def ring_score(bm):
    P = np.array([v.co[:] for v in bm.verts])
    if len(P) < 12:
        return 0.0, 0
    ext = float(np.ptp(P, axis=0).max())
    m = P.mean(0)
    cands = list(np.linalg.svd(P - m, full_matrices=False)[2])
    N = np.array([f.normal[:] for f in bm.faces]); A = np.array([f.calc_area() for f in bm.faces])
    cands += list(np.linalg.eigh((N * A[:, None]).T @ N)[1].T)
    best = (0.0, 0)
    for a in cands:
        u = np.cross(a, [1, 0, 0] if abs(a[0]) < 0.9 else [0, 1, 0]); u /= np.linalg.norm(u); w = np.cross(a, u)
        q = np.c_[(P - m) @ u, (P - m) @ w]
        ctr = m + u * (q[:, 0].max() + q[:, 0].min()) / 2 + w * (q[:, 1].max() + q[:, 1].min()) / 2
        d = P - ctr; h = d @ a; r = np.linalg.norm(d - np.outer(h, a), axis=1)
        keys = np.round(np.c_[h, r] / (ext * 1e-3)).astype(np.int64)
        _, inv, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
        inv = inv.ravel()
        frac = float((counts[inv] >= 6).mean())
        if frac > best[0]:
            best = (frac, int(np.median(counts[counts >= 6])) if (counts >= 6).any() else 0)
    return best

rows, clean, partly, none = [], 0, 0, 0
for o in [o for o in scene.objects if o.type == "MESH"]:
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    frac, sides = ring_score(bm)
    bm.free()
    if frac >= 0.85:
        clean += 1
    elif frac >= 0.5:
        partly += 1
    else:
        none += 1
    rows.append((frac, f"{o.name[:40]:40} on-ring {frac:.2f} sides {sides}"))
rows.sort(key=lambda x: -x[0])
with open(out, "w") as f:
    f.write(f"bodies {len(rows)}: clean rings (>=85%) {clean}, partly (50-85%) {partly}, not ring-like {none}\n")
    f.write("\n".join(r for _, r in rows[:15]))
