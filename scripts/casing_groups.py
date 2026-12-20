"""Colour-coded view of the grey casing between BlackBoxV2's slides.
Usage: blender --background <BlackBoxV2.blend> --python casing_groups.py -- <out.png>
"""
import bpy, sys
from mathutils import Vector

out = sys.argv[sys.argv.index("--") + 1]
scene = bpy.context.scene
GROUPS = {
    (0.3, 0.6, 1.0): ["Body1:1308"],                                   # grey casing
    (1.0, 0.55, 0.0): ["Body1:1311", "Body1:1310"],                    # big steel drums at the slide tops
    (1.0, 0.2, 1.0): ["Body1:1320", "Body1:1321"],                     # steel standoffs outside the mounts
    (0.3, 1.0, 0.3): ["Body1:1328", "Body1:1335", "Body1:1332", "Body1:1325"],   # grey standoffs inside
    (1.0, 1.0, 0.3): ["Body1:923", "Body1:1064"],                      # inner slide rails
}
named = {n: col for col, names in GROUPS.items() for n in names}
for o in scene.objects:
    if o.type != "MESH":
        continue
    if o.name in ("Body1:24", "Body1:32", "Body1:35", "Body1:45", "Body1:1519", "Body1:1520"):
        o.hide_render = True
        continue
    o.color = (*named.get(o.name, (0.22, 0.22, 0.24)), 1)
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "OBJECT"
scene.render.resolution_x, scene.render.resolution_y = 1200, 850
target = Vector((0.715, 0.041, 0.030))
cd = bpy.data.cameras.new("cam"); cd.type = "ORTHO"; cd.ortho_scale = 0.36
cam = bpy.data.objects.new("cam", cd); scene.collection.objects.link(cam); scene.camera = cam
cd.clip_end = 10
cam.location = target + Vector((0.9, 0.6, 1.0))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
scene.render.filepath = out
bpy.ops.render.render(write_still=True)
