"""False-colour the main materials of a robot so they can be matched to photos.
Usage: blender --background --factory-startup --python material_map.py -- <in.usdz> <outdir>
"""
import bpy, sys, os, json, math
from mathutils import Vector, Matrix

src, outdir = sys.argv[sys.argv.index("--") + 1:][:2]
os.makedirs(outdir, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.usd_import(filepath=src)
scene = bpy.context.scene
objs = [o for o in scene.objects if o.type == "MESH"]

# same unit fix as the rig scripts
bpy.context.view_layer.update()
pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
extent = max(max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3))
scale = 1.0
while extent * scale > 1.5:
    scale /= 10
if scale != 1.0:
    for o in [o for o in scene.objects if o.parent is None]:
        o.matrix_world = Matrix.Scale(scale, 4) @ o.matrix_world
    bpy.context.view_layer.update()

# surface area per material (world units -> mm^2)
area = {}
for o in objs:
    mw = o.matrix_world
    sx = (mw.to_scale().x * 1000) ** 2
    for p in o.data.polygons:
        m = o.material_slots[p.material_index].material if o.material_slots else None
        if m:
            area[m.name] = area.get(m.name, 0) + p.area * sx
total = sum(area.values()) or 1

def describe(m):
    bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m.use_nodes else None
    if not bsdf:
        return {}
    c = bsdf.inputs["Base Color"]
    return {"colour": "#%02x%02x%02x" % tuple(int(max(0, min(1, v)) ** (1 / 2.2) * 255) for v in c.default_value[:3]),
            "textured": c.is_linked, "metallic": round(bsdf.inputs["Metallic"].default_value, 2),
            "roughness": round(bsdf.inputs["Roughness"].default_value, 2)}

ranked = sorted(area, key=lambda k: -area[k])
PALETTE = [(1, 0, 0), (0, 0.8, 0), (0, 0.3, 1), (1, 0.9, 0), (1, 0, 1), (0, 1, 1),
           (1, 0.5, 0), (0.6, 0.2, 1), (0.5, 1, 0.5), (1, 0.6, 0.7), (0.4, 0.25, 0.1), (0.2, 0.2, 0.2)]
NAMES = ["red", "green", "blue", "yellow", "magenta", "cyan", "orange", "purple", "mint", "pink", "brown", "charcoal"]
legend = []
for i, name in enumerate(ranked):
    m = bpy.data.materials[name]
    entry = {"material": name, "area_pct": round(100 * area[name] / total, 1), **describe(m)}
    if i < len(PALETTE):
        entry["shown_as"] = NAMES[i]
        m.diffuse_color = (*PALETTE[i], 1)
    else:
        m.diffuse_color = (0.85, 0.85, 0.85, 1)
    legend.append(entry)

scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.render.resolution_x, scene.render.resolution_y = 1100, 800
pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
ctr, span = (mn + mx) / 2, max(mx - mn)
cam_data = bpy.data.cameras.new("cam"); cam_data.type = "ORTHO"; cam_data.ortho_scale = span * 1.35
cam = bpy.data.objects.new("cam", cam_data); scene.collection.objects.link(cam); scene.camera = cam
cam_data.clip_end = span * 20
for tag, d in (("a", (1, -1, 0.8)), ("b", (-1, 1, 0.8))):
    cam.location = ctr + Vector(d).normalized() * span * 4
    cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(outdir, f"materials_{tag}.png")
    bpy.ops.render.render(write_still=True)

with open(os.path.join(outdir, "materials.json"), "w") as f:
    json.dump(legend, f, indent=1)
