"""Close-up render of BlackBox's intake from a .blend.
Usage: blender --background <BlackBox.blend> --python render_intake.py -- <out.png>
"""
import bpy, sys, math
from mathutils import Vector
_args = sys.argv[sys.argv.index("--") + 1:]
out = _args[0]
scene = bpy.context.scene
if len(_args) > 4:
    for _hn in _args[4].split(","):
        _ho = bpy.data.objects.get(_hn)
        if _ho is not None:
            _ho.hide_render = True
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.display.shading.show_cavity = True
scene.render.resolution_x, scene.render.resolution_y = 1400, 900
# intake centre: pre-turn (X -126, Y -130, Z 180) mm -> after the robot's 90 deg turn (-0.130, 0.126, 0.180) m
target = Vector(tuple(float(v) for v in _args[1].split(","))) if len(_args) > 1 else Vector((-0.130, 0.126, 0.175))
cam_data = bpy.data.cameras.new("cam"); cam_data.type = "ORTHO"; cam_data.ortho_scale = float(_args[2]) if len(_args) > 2 else 0.30
cam = bpy.data.objects.new("cam", cam_data); scene.collection.objects.link(cam); scene.camera = cam
cam_data.clip_start = 0.001; cam_data.clip_end = 10
_views = (("front", Vector((-1, 0.35, 0.45))), ("side", Vector((-0.25, 1, 0.15))))
if len(_args) > 3:
    _views = (("custom", Vector(tuple(float(v) for v in _args[3].split(",")))),)
for tag, d in _views:
    cam.location = target + d.normalized() * 1.5
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = out.replace(".png", f"_{tag}.png")
    bpy.ops.render.render(write_still=True)
