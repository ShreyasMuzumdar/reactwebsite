"""Import a USDZ in Blender, report its structure, and export an uncompressed GLB.

Usage: blender --background --factory-startup --python usdz_to_glb.py -- <in.usdz> <out.glb> <report.json>
"""
import bpy, sys, json, os
from collections import Counter
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
src, dst, report_path = args[0], args[1], args[2]

# start from an empty scene
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.usd_import(filepath=src)

meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
depsgraph = bpy.context.evaluated_depsgraph_get()

def tri_count(obj):
    ev = obj.evaluated_get(depsgraph)
    m = ev.to_mesh()
    n = sum(len(p.vertices) - 2 for p in m.polygons)
    ev.to_mesh_clear()
    return n

tris = {o.name: tri_count(o) for o in meshes}
total = sum(tris.values())

# world-space bounding box of the whole model
xs, ys, zs = [], [], []
for o in meshes:
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        xs.append(w.x); ys.append(w.y); zs.append(w.z)

# strip trailing numbers so "Screw_12" and "Screw_13" group together
def base(name):
    return name.rstrip("0123456789._- ")

report = {
    "objects": len(bpy.context.scene.objects),
    "meshes": len(meshes),
    "materials": len(bpy.data.materials),
    "total_triangles": total,
    "size": [round(max(xs) - min(xs), 4), round(max(ys) - min(ys), 4), round(max(zs) - min(zs), 4)] if xs else None,
    "heaviest_parts": sorted(tris.items(), key=lambda kv: -kv[1])[:15],
    "common_part_names": Counter(base(o.name) for o in meshes).most_common(20),
    "top_level": [o.name for o in bpy.context.scene.objects if o.parent is None][:30],
}

# CAD exports store every triangle with its own copy of its corners, which
# makes them impossible to simplify. Weld duplicate corners back together and
# rebuild normals: hard edges (over 30°) stay sharp, curved faces stay smooth.
# Works on each unique mesh once, so repeated parts (bolts etc.) stay shared.
import bmesh, math
welded = 0
verts_before = sum(len(m.vertices) for m in bpy.data.meshes)
for me in bpy.data.meshes:
    if me.users == 0 or len(me.polygons) == 0:
        continue
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.to_mesh(me)
    bm.free()
    # drop the imported per-corner normals so new ones can be computed
    for attr_name in ("custom_normal",):
        if attr_name in me.attributes:
            me.attributes.remove(me.attributes[attr_name])
    try:
        me.normals_split_custom_set([])  # older API fallback
    except Exception:
        pass
    me.set_sharp_from_angle(angle=math.radians(30))
    welded += 1
report["welded_meshes"] = welded
report["vertices_before_weld"] = verts_before
report["vertices_after_weld"] = sum(len(m.vertices) for m in bpy.data.meshes)
report["meshes_still_with_custom_normals"] = sum(1 for m in bpy.data.meshes if getattr(m, "has_custom_normals", False))

bpy.ops.export_scene.gltf(
    filepath=dst,
    export_format="GLB",
    export_apply=True,
    export_yup=True,
    export_draco_mesh_compression_enable=False,
    export_texcoords=False,  # CAD models have no textures, so UVs are dead weight
)
report["raw_glb_mb"] = round(os.path.getsize(dst) / 1e6, 1)

with open(report_path, "w") as f:
    json.dump(report, f, indent=1)
