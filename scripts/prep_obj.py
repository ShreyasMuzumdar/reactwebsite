"""Load a Fusion OBJ export once, fix units, analyse it, and save a working .blend.
Reports: identical parts (instancing), tiny/hidden parts, and what flat-aware (planar)
simplification would save on a sample of parts.
Usage: blender --background --factory-startup --python prep_obj.py -- <in.obj> <out_dir>
"""
import bpy, bmesh, sys, os, json, math, time, random
from mathutils import Matrix, Vector
import numpy as np

_a = sys.argv[sys.argv.index("--") + 1:]
src, outdir = _a[:2]
SPLIT = len(_a) > 2 and _a[2] == "split"          # split bodies into loose pieces (like the old USDZ rigs)
os.makedirs(outdir, exist_ok=True)
t0 = time.time()
rep = {}
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=src, use_split_objects=True, use_split_groups=True)
scene = bpy.context.scene
if SPLIT:
    for _o in bpy.context.selected_objects:
        _o.select_set(False)
    _ms = [o for o in scene.objects if o.type == "MESH"]
    for _o in _ms:
        _o.select_set(True)
    bpy.context.view_layer.objects.active = _ms[0]
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="LOOSE"); bpy.ops.object.mode_set(mode="OBJECT")
objs = [o for o in scene.objects if o.type == "MESH"]
rep["import_s"] = round(time.time() - t0)
rep["objects"] = len(objs)

# units: Fusion OBJ is usually cm; scale until the robot is under 1.5 m
pts = np.array([tuple(o.matrix_world @ Vector(cn)) for o in objs for cn in o.bound_box])
ext = float(np.ptp(pts, axis=0).max())
scale = 1.0
while ext * scale > 1.5:
    scale /= 10
rep["raw_extent"] = round(ext, 3); rep["unit_scale"] = scale
if scale != 1.0:
    for o in objs:
        o.data.transform(Matrix.Scale(scale, 4))
        o.location = o.location * scale

tris_total = 0
sig = {}
tiny, tiny_tris = [], 0
for o in objs:
    me = o.data
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bm.to_mesh(me); bm.free()
    me.calc_loop_triangles()
    nt = len(me.loop_triangles); tris_total += nt
    P = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", P); P = P.reshape(-1, 3) * 1000
    if len(P) < 3:
        continue
    c = P.mean(0)
    s = np.linalg.svd(P - c, full_matrices=False)[1]
    dims = np.sort(np.ptp((P - c) @ np.linalg.svd(P - c, full_matrices=False)[2].T, axis=0))
    area = sum(t.area for t in me.loop_triangles) * 1e6
    key = (len(me.vertices), nt, tuple(np.round(dims, 1)), round(area, 0))
    sig.setdefault(key, []).append((o.name, nt))
    if dims[-1] < 2.5:
        tiny.append(o.name); tiny_tris += nt
rep["triangles"] = tris_total

# identical parts: same vertex/face count, dimensions and area
groups = [v for v in sig.values() if len(v) > 1]
saved = sum(nt * (len(v) - 1) for v in groups for _, nt in v[:1])
rep["identical_groups"] = len(groups)
rep["parts_in_identical_groups"] = sum(len(v) for v in groups)
rep["triangles_saved_by_instancing"] = saved
rep["biggest_identical_groups"] = sorted(([len(v), v[0][1], v[0][0]] for v in groups), key=lambda x: -x[0] * x[1])[:12]
rep["tiny_parts_under_2.5mm"] = len(tiny); rep["tiny_triangles"] = tiny_tris

# flat-aware simplification on a sample: planar dissolve (1 deg) then re-triangulate
random.seed(1)
sample = random.sample(objs, min(150, len(objs)))
before = after = 0
for o in sample:
    me = o.data.copy()
    bm = bmesh.new(); bm.from_mesh(me)
    nb = len(bm.faces) if all(len(f.verts) == 3 for f in bm.faces) else sum(len(f.verts) - 2 for f in bm.faces)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(1.0), verts=bm.verts, edges=bm.edges)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    before += nb; after += len(bm.faces)
    bm.free(); bpy.data.meshes.remove(me)
rep["planar_sample_parts"] = len(sample)
rep["planar_sample_tris_before"] = before
rep["planar_sample_tris_after"] = after
rep["planar_keep_fraction"] = round(after / max(before, 1), 3)
rep["total_s"] = round(time.time() - t0)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(outdir, "work.blend"))
json.dump(rep, open(os.path.join(outdir, "prep_report.json"), "w"), indent=1)
