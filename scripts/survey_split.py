"""Survey a robot exported as one merged mesh: split it into pieces, fix units,
write a part table and gridded orthographic views (for planning joints).
Usage: blender --background --factory-startup --python survey_split.py -- <in.usdz> <outdir>
"""
import bpy, sys, os, csv, math
from mathutils import Vector, Matrix

src, outdir = sys.argv[sys.argv.index("--") + 1:][:2]
os.makedirs(outdir, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.usd_import(filepath=src)
scene = bpy.context.scene
meshes = lambda: [o for o in scene.objects if o.type == "MESH"]

if len(meshes()) < 30:
    for o in list(meshes()):
        for s in bpy.context.selected_objects:
            s.select_set(False)
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.separate(type="LOOSE")
        bpy.ops.object.mode_set(mode="OBJECT")

bpy.context.view_layer.update()
pts = [o.matrix_world @ Vector(c) for o in meshes() for c in o.bound_box]
extent = max(max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3))
scale = 1.0
while extent * scale > 1.5:
    scale /= 10
if scale != 1.0:
    for o in [o for o in scene.objects if o.parent is None]:
        o.matrix_world = Matrix.Scale(scale, 4) @ o.matrix_world
    bpy.context.view_layer.update()

allpts = []
with open(os.path.join(outdir, "parts.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["name", "material", "cx", "cy", "cz", "sx", "sy", "sz", "tris"])
    for o in meshes():
        p = [o.matrix_world @ Vector(c) for c in o.bound_box]
        allpts += p
        mn = Vector((min(v.x for v in p), min(v.y for v in p), min(v.z for v in p))) * 1000
        mx = Vector((max(v.x for v in p), max(v.y for v in p), max(v.z for v in p))) * 1000
        c, s = (mn + mx) / 2, mx - mn
        mat = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else ""
        w.writerow([o.name, mat, *(round(v, 1) for v in c), *(round(v, 1) for v in s),
                    sum(len(q.vertices) - 2 for q in o.data.polygons)])

mn = Vector((min(p.x for p in allpts), min(p.y for p in allpts), min(p.z for p in allpts)))
mx = Vector((max(p.x for p in allpts), max(p.y for p in allpts), max(p.z for p in allpts)))
centre, span = (mn + mx) / 2, max(mx - mn) * 1.15

scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.display.shading.show_cavity = True
scene.render.resolution_x = scene.render.resolution_y = 900
cam_data = bpy.data.cameras.new("cam"); cam_data.type = "ORTHO"; cam_data.ortho_scale = span
cam = bpy.data.objects.new("cam", cam_data); scene.collection.objects.link(cam); scene.camera = cam
cam_data.clip_end = span * 10
for name, d, rot in (("top", (0, 0, 1), (0, 0, 0)), ("side", (0, -1, 0), (math.pi / 2, 0, 0)),
                     ("front", (1, 0, 0), (math.pi / 2, 0, math.pi / 2))):
    cam.location = centre + Vector(d) * span * 2
    cam.rotation_euler = rot
    scene.render.filepath = os.path.join(outdir, f"{name}.png")
    bpy.ops.render.render(write_still=True)

with open(os.path.join(outdir, "views.txt"), "w") as f:
    f.write(f"unit_scale {scale}\ncenter_mm {centre.x*1000:.1f} {centre.y*1000:.1f} {centre.z*1000:.1f}\n")
    f.write(f"span_mm {span*1000:.1f}  (900 px across)\n")
    f.write("top: right=+X, up=+Y | side (from -Y): right=+X, up=+Z | front (from +X): right=+Y, up=+Z\n")
    f.write(f"parts {len(meshes())}\n")
