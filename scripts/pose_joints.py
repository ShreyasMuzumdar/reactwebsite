"""Pose rig joints (by their own glTF axes) in a BlackBoxV2 .blend and render a close-up.
Usage: blender --background <file.blend> --python pose_joints.py -- <out.png> <json {joint: deg}> <target x,y,z> <dir x,y,z> <ortho>
"""
import bpy, sys, json, math
from mathutils import Matrix, Vector

out, poses, target, d, ortho = sys.argv[sys.argv.index("--") + 1:][:5]
poses = json.loads(poses)
scene = bpy.context.scene
for n in ("Body1:24", "Body1:32", "Body1:35", "Body1:45", "Body1:1519", "Body1:1520"):
    o = bpy.data.objects.get(n)
    if o:
        o.hide_render = True
for name, deg in poses.items():                      # parents first: order the JSON that way
    e = bpy.data.objects.get(name)
    if e is None or "joint" not in e:
        continue
    a = json.loads(e["joint"])["axis"]
    local = Vector((a[0], -a[2], a[1]))               # glTF (Y-up) -> Blender (Z-up)
    world = (e.matrix_world.to_3x3() @ local).normalized()
    p = e.matrix_world.translation.copy()
    e.matrix_world = Matrix.Translation(p) @ Matrix.Rotation(math.radians(deg), 4, world) @ Matrix.Translation(-p) @ e.matrix_world
    bpy.context.view_layer.update()
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.render.resolution_x, scene.render.resolution_y = 1000, 760
t = Vector(tuple(float(v) for v in target.split(",")))
dv = Vector(tuple(float(v) for v in d.split(","))).normalized()
cd = bpy.data.cameras.new("cam"); cd.type = "ORTHO"; cd.ortho_scale = float(ortho)
cam = bpy.data.objects.new("cam", cd); scene.collection.objects.link(cam); scene.camera = cam
cd.clip_end = 10
cam.location = t + dv * 1.5
cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler()
scene.render.filepath = out
bpy.ops.render.render(write_still=True)
