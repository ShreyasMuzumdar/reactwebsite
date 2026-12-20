"""Preview the new OBJ-based BlackBox before re-rigging: stand it upright, apply the same colour
rules and 40 deg shading as the rig pipeline, export a .glb.
Usage: blender --background <work_reduced.blend> --python preview_new.py -- <out.glb> <rig_wheels.py>
"""
import bpy, bmesh, os, sys, math, json, re
from mathutils import Matrix, Vector

out, rig_script = sys.argv[sys.argv.index("--") + 1:][:2]
scene = bpy.context.scene

# 1. upright: the OBJ was Z-up, the importer assumed Y-up (+90 deg about X), so undo that
R = Matrix.Rotation(math.radians(-90), 4, "X")
for o in [o for o in scene.objects if o.parent is None]:
    o.matrix_world = R @ o.matrix_world
bpy.context.view_layer.update()
# sit it on the floor
zmin = min((o.matrix_world @ Vector(c)).z for o in scene.objects if o.type == "MESH" for c in o.bound_box)
for o in [o for o in scene.objects if o.parent is None]:
    o.location.z -= zmin

# 2. colours: run the rig pipeline's own colour section unchanged
code = open(rig_script, encoding="utf-8").read()
a = code.index("# ------------------------------------------------ 2. colours")
b = code.index("# ------------------------------------------------ 3. weld + normals")
report = {}
src = os.path.join(os.path.dirname(os.path.dirname(rig_script)), "public", "files", "BlackBox_new.usdz")
exec(code[a:b], globals())

# 3. shading: weld and 40 deg sharp edges, as in the rig pipeline (each shared mesh once)
for me in {o.data for o in scene.objects if o.type == "MESH"}:
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.to_mesh(me); bm.free()
    me.set_sharp_from_angle(angle=math.radians(40))

bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_yup=True, use_selection=False)
json.dump({"colour_values_were_srgb": report.get("colour_values_were_srgb"),
           "materials": len(report.get("materials", {}))}, open(out + ".json", "w"))
