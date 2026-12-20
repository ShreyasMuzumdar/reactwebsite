"""Dump materials and the assembly tree of a USDZ (for planning colours and joints).
Usage: blender --background --factory-startup --python inspect_usdz.py -- <in.usdz> <out.txt>
"""
import bpy, sys
from mathutils import Vector

src, out = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.usd_import(filepath=src)

lines = []
dg = bpy.context.evaluated_depsgraph_get()

def tris(o):
    if o.type != "MESH":
        return 0
    return sum(len(p.vertices) - 2 for p in o.data.polygons)

# ---- materials: colour, and how much of the robot uses each ----
mat_use = {}
for o in bpy.context.scene.objects:
    if o.type == "MESH":
        for slot in o.material_slots:
            if slot.material:
                mat_use[slot.material.name] = mat_use.get(slot.material.name, 0) + 1

lines.append("=== MATERIALS (name | base colour | metallic | roughness | objects) ===")
for m in sorted(bpy.data.materials, key=lambda m: -mat_use.get(m.name, 0)):
    col = met = rough = "?"
    if m.use_nodes:
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            c = bsdf.inputs["Base Color"]
            linked = "TEX " if c.is_linked else ""
            col = linked + "#%02x%02x%02x" % tuple(int(max(0, min(1, v)) ** (1 / 2.2) * 255) for v in c.default_value[:3])
            met = round(bsdf.inputs["Metallic"].default_value, 2)
            rough = round(bsdf.inputs["Roughness"].default_value, 2)
    lines.append(f"{m.name} | {col} | {met} | {rough} | {mat_use.get(m.name, 0)}")

# ---- assembly tree: groups with their size and position ----
def world_bbox(o):
    pts = []
    stack = [o]
    while stack:
        x = stack.pop()
        if x.type == "MESH":
            pts += [x.matrix_world @ Vector(c) for c in x.bound_box]
        stack.extend(x.children)
    if not pts:
        return None
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx

def subtree(o):
    n_mesh = n_tri = 0
    stack = [o]
    while stack:
        x = stack.pop()
        if x.type == "MESH":
            n_mesh += 1
            n_tri += tris(x)
        stack.extend(x.children)
    return n_mesh, n_tri

lines.append("\n=== ASSEMBLY TREE (groups only; size & centre in mm, Blender Z-up) ===")
def walk(o, depth):
    if o.type == "MESH" and not o.children:
        return
    n_mesh, n_tri = subtree(o)
    if n_mesh == 0:
        return
    bb = world_bbox(o)
    size = (bb[1] - bb[0]) * 1000
    ctr = (bb[0] + bb[1]) / 2 * 1000
    lines.append("  " * depth + f"{o.name}  [{n_mesh} parts]  size {size.x:.0f}x{size.y:.0f}x{size.z:.0f}  centre ({ctr.x:.0f},{ctr.y:.0f},{ctr.z:.0f})")
    if depth < 6:
        for c in sorted(o.children, key=lambda c: c.name):
            walk(c, depth + 1)

for root in [o for o in bpy.context.scene.objects if o.parent is None]:
    walk(root, 0)

with open(out, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
