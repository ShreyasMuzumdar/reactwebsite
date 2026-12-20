"""Render a prepared robot .blend as the rig sees it after the upright turn (-90 deg about X).
Usage: blender --background <file.blend> --python render_preview.py -- <out_prefix>
Writes <out_prefix>_iso.png, <out_prefix>_side.png, <out_prefix>_front.png
"""
import bpy, sys, math
from mathutils import Matrix, Vector

out = sys.argv[sys.argv.index("--") + 1]
scene = bpy.context.scene
R = Matrix.Rotation(math.radians(-90), 4, "X")
for o in [o for o in scene.objects if o.parent is None]:
    o.matrix_world = R @ o.matrix_world
bpy.context.view_layer.update()
pts = [o.matrix_world @ Vector(c) for o in scene.objects if o.type == "MESH" for c in o.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
centre = (lo + hi) / 2
span = max(hi - lo)
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.render.resolution_x, scene.render.resolution_y = 900, 700
cd = bpy.data.cameras.new("cam"); cd.type = "ORTHO"; cd.ortho_scale = span * 1.25; cd.clip_end = 20
cam = bpy.data.objects.new("cam", cd); scene.collection.objects.link(cam); scene.camera = cam
for tag, d in (("iso", Vector((1, -1, 0.8))), ("side", Vector((1, 0, 0.05))), ("front", Vector((0, -1, 0.05)))):
    cam.location = centre + d.normalized() * span * 3
    cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = f"{out}_{tag}.png"
    bpy.ops.render.render(write_still=True)
print("extent mm", [round(v * 1000) for v in (hi - lo)], "lowest z mm", round(lo.z * 1000, 1))
