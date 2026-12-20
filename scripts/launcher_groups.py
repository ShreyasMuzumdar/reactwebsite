"""Colour-coded view of BlackBoxV2's launcher area (right side, hook end).
Usage: blender --background <BlackBoxV2.blend> --python launcher_groups.py -- <out.png>
"""
import bpy, sys
from mathutils import Vector

out = sys.argv[sys.argv.index("--") + 1]
scene = bpy.context.scene
GROUPS = {
    (1.0, 0.15, 0.15): ["Body1:12", "Body1:13", "Body1:20", "Body1:15", "Body1:21"],          # servo 1 + output
    (0.2, 0.5, 1.0): ["Body1:1", "Body1:2", "Body1", "Body1:9", "Body1:4", "Body1:10"],        # servo 2 + output
    (1.0, 0.6, 0.0): ["Body1:22"],                                                             # big round plate
    (0.3, 1.0, 0.3): ["Body1:5", "Body1:7", "Body1:3", "Body1:8"],                             # rods / pins
    (1.0, 1.0, 0.2): ["Body1:16", "Body1:18", "Body1:19", "Body1:14"],                          # standoffs
    (1.0, 0.3, 1.0): ["Body1:6", "Body1:17"],                                                  # small dark round parts
    (0.85, 0.85, 0.85): ["Body1:11"],                                                          # steel bracket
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
target = Vector((0.730, -0.110, 0.015))
cd = bpy.data.cameras.new("cam"); cd.type = "ORTHO"; cd.ortho_scale = 0.30
cam = bpy.data.objects.new("cam", cd); scene.collection.objects.link(cam); scene.camera = cam
cd.clip_end = 10
cam.location = target + Vector((-0.6, -1.3, 0.7))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
scene.render.filepath = out
bpy.ops.render.render(write_still=True)
