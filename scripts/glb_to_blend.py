"""Make a .blend from a rigged robot .glb (joints come in as empties with their settings
stored as custom properties).
Usage: blender --background --factory-startup --python glb_to_blend.py -- <in.glb> <out.blend>
"""
import bpy, sys
src, out = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
# keep the joint settings readable in Blender's custom-properties panel
for o in bpy.context.scene.objects:
    if o.name.startswith("joint_") and "joint" in o:
        o.empty_display_type = "ARROWS"
        o.empty_display_size = 0.03
bpy.ops.wm.save_as_mainfile(filepath=out)
