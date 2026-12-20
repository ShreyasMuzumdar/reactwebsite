"""Render orthographic reference views and dump every part's position/size/material.
Usage: blender --background --factory-startup --python survey_usdz.py -- <in.usdz> <outdir>
"""
import bpy, sys, os, csv, math
from mathutils import Vector

src, outdir = sys.argv[sys.argv.index("--") + 1:][:2]
os.makedirs(outdir, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.usd_import(filepath=src)
scene = bpy.context.scene
meshes = [o for o in scene.objects if o.type == "MESH"]

# ---- part table (mm, Blender Z-up) ----
allpts = []
with open(os.path.join(outdir, "parts.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["name", "material", "cx", "cy", "cz", "sx", "sy", "sz", "tris"])
    for o in meshes:
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        allpts += pts
        mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))) * 1000
        mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))) * 1000
        c, s = (mn + mx) / 2, mx - mn
        mat = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else ""
        tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
        w.writerow([o.name, mat, round(c.x, 1), round(c.y, 1), round(c.z, 1), round(s.x, 1), round(s.y, 1), round(s.z, 1), tris])

mn = Vector((min(p.x for p in allpts), min(p.y for p in allpts), min(p.z for p in allpts)))
mx = Vector((max(p.x for p in allpts), max(p.y for p in allpts), max(p.z for p in allpts)))
center = (mn + mx) / 2
span = max(mx - mn) * 1.15

# ---- orthographic renders (Workbench, material colours) ----
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.display.shading.show_cavity = True
scene.render.resolution_x = scene.render.resolution_y = 900
scene.render.film_transparent = False
scene.world = bpy.data.worlds.new("w") if not scene.world else scene.world
scene.world.color = (0.75, 0.78, 0.82)

cam_data = bpy.data.cameras.new("cam")
cam_data.type = "ORTHO"
cam_data.ortho_scale = span
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

views = {
    "top":   ((0, 0, 1), (0, 0, 0)),
    "side":  ((0, -1, 0), (math.pi / 2, 0, 0)),
    "front": ((1, 0, 0), (math.pi / 2, 0, math.pi / 2)),
}
for name, (d, rot) in views.items():
    cam.location = center + Vector(d) * span * 2
    cam.rotation_euler = rot
    cam_data.clip_end = span * 10
    scene.render.filepath = os.path.join(outdir, f"{name}.png")
    bpy.ops.render.render(write_still=True)

with open(os.path.join(outdir, "views.txt"), "w") as f:
    f.write(f"center_mm {center.x*1000:.1f} {center.y*1000:.1f} {center.z*1000:.1f}\n")
    f.write(f"span_mm {span*1000:.1f}  (image is 900px across this span)\n")
    f.write("top: right=+X, up=+Y | side (from -Y): right=+X, up=+Z | front (from +X): right=+Y, up=+Z\n")
