"""Side view of BlackBoxV2's intake with the top intake posed (joint degrees), carbon plates hidden.
Usage: blender --background <BlackBoxV2.blend> --python pose_intake.py -- <out.png> <deg>
"""
import bpy, sys, math
from mathutils import Matrix, Vector

out, deg = sys.argv[sys.argv.index("--") + 1:][:2]
deg = float(deg)
scene = bpy.context.scene
for n in ("Body1:24", "Body1:32", "Body1:35", "Body1:45", "Body1:1519", "Body1:1520"):
    o = bpy.data.objects.get(n)
    if o:
        o.hide_render = True
for name in ("joint_intake_lift", "joint_intake_horn"):
    e = bpy.data.objects.get(name)
    if e is None:
        continue
    p = e.matrix_world.translation.copy()
    # the joint axis is -X before the robot's turn to face +X, i.e. +Y in the final frame
    R = Matrix.Translation(p) @ Matrix.Rotation(math.radians(deg), 4, Vector((0, 1, 0))) @ Matrix.Translation(-p)
    e.matrix_world = R @ e.matrix_world
bpy.context.view_layer.update()
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.render.resolution_x, scene.render.resolution_y = 1100, 800
target = Vector((0.415, 0.04, -0.13))
cd = bpy.data.cameras.new("cam"); cd.type = "ORTHO"; cd.ortho_scale = 0.32
cam = bpy.data.objects.new("cam", cd); scene.collection.objects.link(cam); scene.camera = cam
cd.clip_end = 10
cam.location = target + Vector((0.0, 1.5, 0.1))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
scene.render.filepath = out
bpy.ops.render.render(write_still=True)
