"""Reduce the working copy without visible loss: drop hidden bearing balls and share the mesh
of identical parts (instancing). Then export a .glb for size testing.
Usage: blender --background <work.blend> --python prep_reduce.py -- <out_dir>
"""
import bpy, os, sys, json, time
import numpy as np
from mathutils import Matrix

outdir = sys.argv[sys.argv.index("--") + 1]
t0 = time.time()
rep = {}
scene = bpy.context.scene
objs = [o for o in scene.objects if o.type == "MESH"]

def verts(me):
    P = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", P)
    return P.reshape(-1, 3)

def signature(o):
    me = o.data
    P = verts(me) * 1000
    c = P.mean(0)
    vt = np.linalg.svd(P - c, full_matrices=False)[2]
    dims = np.sort(np.ptp((P - c) @ vt.T, axis=0))
    me.calc_loop_triangles()
    area = sum(t.area for t in me.loop_triangles) * 1e6
    return (len(me.vertices), len(me.loop_triangles), tuple(np.round(dims, 1)), round(area, 0)), dims

# 1. hidden: the slides' bearing balls (624 identical ~3.8 mm spheres)
groups = {}
for o in objs:
    key, dims = signature(o)
    groups.setdefault(key, []).append(o)
removed = 0
for key, members in list(groups.items()):
    nv, nt, dims, area = key
    if len(members) >= 100 and max(dims) < 5 and abs(dims[0] - dims[2]) < 0.2:      # many identical small spheres
        for o in members:
            bpy.data.objects.remove(o, do_unlink=True)
        removed += len(members)
        del groups[key]
rep["hidden_balls_removed"] = removed

# 2. instancing: duplicates share the master's mesh; position found by matching vertices (Kabsch)
def kabsch(A, B):
    ca, cb = A.mean(0), B.mean(0)
    H = (A - ca).T @ (B - cb)
    U, S, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    D = np.diag([1, 1, d])
    R = Vt.T @ D @ U.T
    return R, cb - R @ ca

shared = failed = 0
tris_saved = 0
for key, members in groups.items():
    if len(members) < 2:
        continue
    master = members[0]
    Am = verts(master.data)
    for o in members[1:]:
        Mw = np.array(o.matrix_world)
        B = verts(o.data) @ Mw[:3, :3].T + Mw[:3, 3]
        R, t = kabsch(Am, B)                       # master's mesh coordinates -> this copy in world
        rms = float(np.sqrt(((Am @ R.T + t - B) ** 2).sum(1).mean())) * 1000
        if rms > 0.01:                             # vertex order differs or not truly identical: keep as is
            failed += 1
            continue
        M = Matrix.Identity(4)
        for i in range(3):
            for j in range(3):
                M[i][j] = R[i, j]
            M[i][3] = t[i]
        old = o.data
        o.data = master.data
        o.matrix_world = M
        if old.users == 0:
            bpy.data.meshes.remove(old)
        shared += 1
        tris_saved += key[1]
rep["instanced_copies"] = shared
rep["instancing_mismatches_kept"] = failed
rep["triangles_saved"] = tris_saved
unique = {o.data.name: o.data for o in scene.objects if o.type == "MESH"}
for me in unique.values():
    me.calc_loop_triangles()
rep["unique_meshes"] = len(unique)
rep["unique_triangles"] = sum(len(me.loop_triangles) for me in unique.values())
rep["objects_now"] = len([o for o in scene.objects if o.type == "MESH"])

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(outdir, "work_reduced.blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(outdir, "test_raw.glb"), export_format="GLB",
                          export_apply=False, export_yup=True, use_selection=False)
rep["total_s"] = round(time.time() - t0)
json.dump(rep, open(os.path.join(outdir, "reduce_report.json"), "w"), indent=1)
