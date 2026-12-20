"""Colour-coded side view of BlackBoxV2's intake (carbon side plates hidden).
Usage: blender --background <BlackBoxV2.blend> --python intake_groups.py -- <out.png>
"""
import bpy, sys, math
from mathutils import Vector

out = sys.argv[sys.argv.index("--") + 1]
scene = bpy.context.scene
HIDE = {"Body1:24", "Body1:32", "Body1:35", "Body1:45", "Body1:1519", "Body1:1520"}
GROUPS = {
    "steel plates (on the lift servo's axis)": (["Body3:59", "Body3:60"], (1.0, 0.55, 0.0)),
    "clear plates": (["Body1:1381", "Body1:1382"], (0.2, 0.5, 1.0)),
    "lift horn + standoff": (["Body1:1403", "Body1:1438", "Body1:1439", "Body1:1440"], (1.0, 0.0, 0.0)),
}
named = {n: col for names, col in GROUPS.values() for n in names}
# shafts by their spin joints (children of joint_intake_*)
SHAFT_COL = {"a": (1, 1, 0), "b": (0, 1, 1), "d": (1, 0, 1), "e": (0.3, 1, 0.3), "c": (1, 1, 1)}
for o in scene.objects:
    if o.type != "MESH":
        continue
    if o.name in HIDE:
        o.hide_render = True
        continue
    p = o.parent
    col = named.get(o.name)
    while col is None and p is not None:
        if p.name.startswith("joint_intake_") and p.name[-1] in SHAFT_COL:
            col = SHAFT_COL[p.name[-1]]
        p = p.parent
    o.color = (*(col or (0.35, 0.35, 0.37)), 1)
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "OBJECT"
scene.render.resolution_x, scene.render.resolution_y = 1300, 900
target = Vector((0.430, 0.040, -0.12))
cam_data = bpy.data.cameras.new("cam"); cam_data.type = "ORTHO"; cam_data.ortho_scale = 0.26
cam = bpy.data.objects.new("cam", cam_data); scene.collection.objects.link(cam); scene.camera = cam
cam_data.clip_end = 10
cam.location = target + Vector((0, -1.5, 0))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
scene.render.filepath = out
bpy.ops.render.render(write_still=True)
