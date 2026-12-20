"""Shreybot: render the inside with candidate mechanism parts colour-coded.
Usage: blender --background --factory-startup --python shreybot_check.py -- <in.usdz> <outdir>
"""
import bpy, sys, os, math
from mathutils import Vector, Matrix

src, outdir = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.usd_import(filepath=src)
scene = bpy.context.scene
meshes = lambda: [o for o in scene.objects if o.type == "MESH"]
for o in list(meshes()):
    for s in bpy.context.selected_objects:
        s.select_set(False)
    o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="LOOSE"); bpy.ops.object.mode_set(mode="OBJECT")
for o in [o for o in scene.objects if o.parent is None]:
    o.matrix_world = Matrix.Scale(0.01, 4) @ o.matrix_world
bpy.context.view_layer.update()

groups = {
    "rail stage A (Y-83)":  (["Shreybot.005", "Shreybot.004", "Shreybot.045"], (0.2, 0.4, 1)),
    "rail stage B (Y-96)":  (["Shreybot.008", "Shreybot.007", "Shreybot.006"], (0, 0.85, 0.85)),
    "rail stage C (Y-108)": (["Shreybot.013", "Shreybot.012", "Shreybot.011", "Shreybot.014"], (0.2, 0.9, 0.2)),
    "box":                  (["Shreybot.047"], (1, 1, 1)),
    "front white part":     (["Shreybot.518", "Shreybot.519"], (1, 0, 0)),
    "intake discs":         (["Shreybot.162", "Shreybot.163", "Shreybot.164", "Shreybot.165"], (1, 0, 1)),
    "duck":                 (["Shreybot.475", "Shreybot.473", "Shreybot.468"], (1, 0.85, 0)),
    "top rails (Z280)":     (["Shreybot.009", "Shreybot.002"], (1, 0.5, 0)),
}
named = {n: col for names, col in groups.values() for n in names}
for o in meshes():
    p = [o.matrix_world @ Vector(c) for c in o.bound_box]
    s = Vector((max(v.x for v in p) - min(v.x for v in p), max(v.y for v in p) - min(v.y for v in p),
                max(v.z for v in p) - min(v.z for v in p))) * 1000
    if max(s) > 400 or (min(s) < 6 and max(s) > 300):        # side panels
        o.hide_render = True
    o.color = (*named[o.name], 1) if o.name in named else (0.45, 0.45, 0.48, 1)

scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "OBJECT"
scene.render.resolution_x = scene.render.resolution_y = 1000
pts = [o.matrix_world @ Vector(c) for o in meshes() if not o.hide_render for c in o.bound_box]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
ctr, span = (mn + mx) / 2, max(mx - mn) * 1.1
cam_data = bpy.data.cameras.new("cam"); cam_data.type = "ORTHO"; cam_data.ortho_scale = span
cam = bpy.data.objects.new("cam", cam_data); scene.collection.objects.link(cam); scene.camera = cam
cam_data.clip_end = span * 20
for name, d in (("side_x", (1, 0, 0)), ("iso", (0.9, -1.0, 0.75))):
    cam.location = ctr + Vector(d).normalized() * span * 4
    cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(outdir, f"check_{name}.png")
    bpy.ops.render.render(write_still=True)
open(os.path.join(outdir, "check_done.txt"), "w").write("\n".join(f"{k}: {v[0]}" for k, v in groups.items()))
