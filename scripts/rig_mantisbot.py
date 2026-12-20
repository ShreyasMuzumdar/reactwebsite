"""Rig MantisBot: fix colours, group parts into moving joints, export a GLB.

Blender is Z-up and works in metres; every number below is millimetres in
Blender's frame (X = front of robot, Y = left/right, Z = up). The joint
groups were worked out from the CAD layout, the docs and the photos.

Usage: blender --background --factory-startup --python rig_mantisbot.py -- <in.usdz> <out.glb> <outdir>
"""
import bpy, bmesh, sys, os, json, math
from mathutils import Vector, Matrix

src, dst, outdir = sys.argv[sys.argv.index("--") + 1:][:3]
os.makedirs(outdir, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.usd_import(filepath=src)
scene = bpy.context.scene
MM = 0.001
report = {}

# ------------------------------------------------------------------ helpers
meshes = [o for o in scene.objects if o.type == "MESH"]

def bbox_mm(o):
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))) / MM
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))) / MM
    return mn, mx

info = {o.name: bbox_mm(o) for o in meshes}
centre = {n: (a + b) / 2 for n, (a, b) in info.items()}
assigned = set()

def inside(name, x, y, z):
    """Whole part inside the box (each range is (lo, hi) in mm)."""
    mn, mx = info[name]
    return (x[0] <= mn.x and mx.x <= x[1] and y[0] <= mn.y and mx.y <= y[1]
            and z[0] <= mn.z and mx.z <= z[1])

def centred_in(name, x, y, z):
    c = centre[name]
    return x[0] <= c.x <= x[1] and y[0] <= c.y <= y[1] and z[0] <= c.z <= z[1]

def to_gltf(v):
    # Blender (x, y, z) Z-up  ->  glTF (x, z, -y) Y-up
    return [round(v[0], 6), round(v[2], 6), round(-v[1], 6)]

def make_joint(name, origin_mm, parent=None, **meta):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.02
    scene.collection.objects.link(e)
    e.location = Vector(origin_mm) * MM
    if parent:
        e.parent = parent
        e.matrix_parent_inverse = parent.matrix_world.inverted()
    meta["axis"] = to_gltf(meta["axis"])
    e["joint"] = json.dumps(meta)
    bpy.context.view_layer.update()
    return e

def attach(names, joint):
    for n in names:
        o = scene.objects[n]
        mw = o.matrix_world.copy()
        o.parent = joint
        o.matrix_world = mw
        assigned.add(n)
    bpy.context.view_layer.update()

def pick(test):
    return [n for n in info if n not in assigned and test(n)]

# --------------------------------------------------------------- 1. colours
# Carbon-fibre plates were exported with a texture whose mapping we drop, so
# give them the flat black they have on the real robot.
recoloured = []
for m in bpy.data.materials:
    if not m.use_nodes:
        continue
    bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not bsdf:
        continue
    textured = any(i.is_linked for i in (bsdf.inputs["Base Color"], bsdf.inputs["Normal"]))
    if textured:
        for inp in ("Base Color", "Normal", "Metallic", "Roughness"):
            for link in list(bsdf.inputs[inp].links):
                m.node_tree.links.remove(link)
        bsdf.inputs["Base Color"].default_value = (0.012, 0.012, 0.013, 1)
        bsdf.inputs["Metallic"].default_value = 0.0
        bsdf.inputs["Roughness"].default_value = 0.38
        recoloured.append(m.name)
        m.name = "Carbon_Fiber_Twill"          # lets the viewer draw the twill weave
report["recoloured_materials"] = recoloured

# ------------------------------------------------------ 2. weld + normals
welded = 0
for me in bpy.data.meshes:
    if me.users == 0 or not me.polygons:
        continue
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.to_mesh(me); bm.free()
    if "custom_normal" in me.attributes:
        me.attributes.remove(me.attributes["custom_normal"])
    me.set_sharp_from_angle(angle=math.radians(30))
    welded += 1
report["welded_meshes"] = welded

# ------------------------------------------------------------ 3. joints
PIVOT = (583.9, 292.5, 81.2)          # pivot shaft centre (axis along Y), from the bearings on it

# 3a. slide assembly that swings on the pivot
pivot_parts = pick(lambda n: inside(n, (520, 930), (222, 363), (-55, 160))
                   and (centre[n].z > 40 or centre[n].x > 840))
pivot = make_joint("joint_pivot", PIVOT, type="rotate", axis=(0, -1, 0),
                   min=0, max=70, unit="deg", label="Slide pivot")

# 3b. slides: three Misumi SAR330 three-step slides (300 mm rail, 345 mm stroke)
#     chained in a cascade. Matched to the slide-assembly OBJ: the top slide sits
#     under the 288 mm steel plate and its outer rail is fixed to the pivot; each
#     slide's inner rail drives the next slide's outer rail; the bottom slide's
#     inner rail carries the carriage. Within one SAR the intermediate member
#     moves half the stroke and the inner member the full stroke.
import numpy as np
RAILS = ["Body1.623", "Body1.622", "Body1.624",     # slide 1: outer, intermediate, inner
         "Body1.631", "Body1.629", "Body1.630",     # slide 2
         "Body1.638", "Body1.637", "Body1.639"]     # slide 3 (carriage hangs from 1.639)
RAIL_FRACTION = [0, 1/6, 2/6, 2/6, 3/6, 4/6, 4/6, 5/6, 1]
SAR330_STROKE_MM = 345
TRAVEL_MM = 3 * SAR330_STROKE_MM
P0 = Vector(PIVOT)

# the slides sit at a slight tilt: measure the rail direction from the rail itself
_rail = scene.objects["Body1.639"]
_v = np.array([tuple(_rail.matrix_world @ vv.co) for vv in _rail.data.vertices]) / MM
_vt = np.linalg.svd(_v - _v.mean(axis=0), full_matrices=False)[2]
AX = Vector(tuple(_vt[0])).normalized()
if AX.x < 0:
    AX = -AX
PERP = Vector((-AX.z, 0.0, AX.x)).normalized()         # across the stack, in the side plane
report["slide_tilt_deg"] = round(math.degrees(math.atan2(AX.z, AX.x)), 2)
report["slide_travel_mm"] = TRAVEL_MM

u_of = lambda n: (centre[n] - P0).dot(AX)
w_of = lambda n: (centre[n] - P0).dot(PERP)
rail_w = {r: w_of(r) for r in RAILS}
u_lo = min(u_of(r) for r in RAILS) - 150 - 5      # stop short of the pivot's own screws
u_hi = max(u_of(r) for r in RAILS) + 150 + 25
w_lo, w_hi = min(rail_w.values()) - 8, max(rail_w.values()) + 8

# small slide hardware (end blocks, pulleys, pins, screws) rides on the nearest rail
size_of = lambda n: info[n][1] - info[n][0]
slide_hw = {r: [] for r in RAILS}
for n in pivot_parts:
    # end blocks are 50 mm square; pulley stacks sit 20-35 mm to one side of the rails
    if n in RAILS or abs(centre[n].y - 292.5) > 40 or max(size_of(n)) > 62:
        continue
    if not (u_lo <= u_of(n) <= u_hi and w_lo <= w_of(n) <= w_hi):
        continue
    nearest = min(RAILS, key=lambda r: abs(rail_w[r] - w_of(n)))
    slide_hw[nearest].append(n)
report["slide_hardware_per_rail"] = {r: len(v) for r, v in slide_hw.items()}

# 3c. carriage. The claw housing and the claw were matched body-for-body to the
#     robot from the sub-assembly OBJs (scripts/match_obj.py), so membership comes
#     from Shreyas's own files instead of guessed boxes.
MATCH = json.load(open(os.environ["MATCH_JSON"]))
HOUSING = set(MATCH["housing"]["robot_parts"])          # rides the slides, stays still otherwise
CLAW = set(MATCH["claw"]["robot_parts"])                # bolted to the Sonic Hub
report["matched_parts"] = {"housing": len(HOUSING), "claw": len(CLAW)}

carriage = [n for n in pivot_parts if n not in RAILS
            and not any(n in v for v in slide_hw.values())
            and centre[n].x > 700 and centre[n].z < 66]
carriage = sorted(set(carriage) | HOUSING | CLAW)

extend = make_joint("joint_extend", PIVOT, parent=pivot, type="translate",
                    axis=tuple(AX), min=0, max=round(TRAVEL_MM * MM, 4), unit="m",
                    label="Slide extension")
rail_joints = []
for r, frac in zip(RAILS, RAIL_FRACTION):
    if frac == 0:
        continue                                     # slide 1 outer rail is fixed
    rj = make_joint(f"joint_rail_{r.replace('.', '_')}", PIVOT, parent=pivot, type="follow",
                    driver="joint_extend", factor=round(frac, 4), axis=tuple(AX))
    rail_joints.append((rj, r))

# 3d. differential wrist. The servos and the rest of the housing stay put. The red
#     housing between the servos (the yoke) tilts with pitch but does not roll; the claw
#     on the Sonic Hub, the output bevel gear, shaft and collars pitch and roll.
#     Side bevel gears turn on their own axle.
PITCH_PT = Vector((883.3, 292.5, 58.0))
ROLL_PT = Vector((885.2, 292.5, 35.8))
FINGER_L_PT = Vector((903.8, 280.5, -1.8))
FINGER_R_PT = Vector((903.8, 303.4, -1.8))

OUTPUT_STACK = ["Body1", "Body1.876", "Body1.857", "Body1.872", "Body2.052", "Body2.054",
                "Body3.044", "Body3.046"]                          # gear, shaft, collars
# the red housing between the servos tilts up and down with the claw (pitch) but does not roll:
# crossbar under the gears, the two side plates on the pitch axle, and the small block beside them,
# plus the aluminium bearing blocks and bearings that hold the output shaft
YOKE = ["Body10.019", "Body5.018", "Body6.019", "Body9.019",
        "Body1.825", "Body1.733", "Body1.837", "Body1.846", "Body1.744", "Body1.755"]
# each side bevel gear is several bodies: the gear, three hub pieces at 120 deg on its face,
# the axle, washers and the servo-end hub
SIDE_L = ["Body1.543", "Body1.554", "Body1.565", "Body1.571",
          "Body1.581", "Body1.646", "Body1.766", "Body2.047", "Body3.039", "Body1.621"]
SIDE_R = ["Body1.001", "Body1.495", "Body1.430", "Body1.588",
          "Body1.589", "Body1.710", "Body1.794", "Body2.049", "Body3.041", "Body1.655"]

def diameter(n):
    s = sorted(info[n][1] - info[n][0])
    return (s[1] + s[2]) / 2
RATIO = diameter("Body1") / ((diameter("Body1.543") + diameter("Body1.001")) / 2)
report["differential"] = {"output_gear_mm": round(diameter("Body1"), 1), "ratio": round(RATIO, 3)}

finger_l = [n for n in CLAW if centred_in(n, (878, 912), (272, 289), (-50, 6))]
finger_r = [n for n in CLAW if centred_in(n, (878, 912), (296, 312), (-50, 6))]
roll_parts = [n for n in CLAW if n not in finger_l + finger_r] + OUTPUT_STACK

# ---- collision-limited ranges: step the moving parts until they touch something
from mathutils.bvhtree import BVHTree

def proxy(names, max_tris=1500):
    """Lightweight copies of the parts (world mm) for collision checks."""
    V, F, off = [], [], 0
    for n in names:
        o = scene.objects[n]
        ntri = sum(len(p.vertices) - 2 for p in o.data.polygons)
        mod = None
        if ntri > max_tris:
            mod = o.modifiers.new("proxy", "DECIMATE")
            mod.ratio = max_tris / ntri
        ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
        m = ev.to_mesh()
        m.calc_loop_triangles()
        co = np.empty(len(m.vertices) * 3)
        m.vertices.foreach_get("co", co)
        mw = np.array(o.matrix_world)
        co = (co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]) / MM
        tri = np.empty(len(m.loop_triangles) * 3, dtype=np.int64)
        m.loop_triangles.foreach_get("vertices", tri)
        V.append(co)
        F.append(tri.reshape(-1, 3) + off)
        off += len(co)
        ev.to_mesh_clear()
        if mod:
            o.modifiers.remove(mod)
    return np.vstack(V), np.vstack(F)

def rotated(V, pt, axis, deg):
    k = np.array(axis, dtype=float); k /= np.linalg.norm(k)
    a = math.radians(deg)
    p = V - np.array(pt)
    p = p * math.cos(a) + np.cross(k, p) * math.sin(a) + np.outer(p @ k, k) * (1 - math.cos(a))
    return p + np.array(pt)

def sweep(moving, static, pt, axis, limit, step):
    """Largest angle (deg) the moving parts can turn before hitting a separate part.
    Parts already within 2 mm of the moving parts at rest (the bearings, bores,
    gears and mounts they sit in) are left out: they are what they turn against."""
    Vm, Fm = proxy(moving)
    bm0 = BVHTree.FromPolygons(Vm.tolist(), Fm.tolist())
    others = []
    k_ax = Vector(axis).normalized()
    for n in static:
        # shafts and spacers on the rotation axis can't be hit by turning around them
        d = centre[n] - Vector(pt)
        if (d - k_ax * d.dot(k_ax)).length < 3.0:
            continue
        Vs, Fs = proxy([n])
        sample = Vs[:: max(1, len(Vs) // 400)]
        dmin = min((bm0.find_nearest(tuple(v))[3] or 1e9) for v in sample)
        if dmin > 2.0:
            others.append(n)
    if not others:
        return limit
    Vs, Fs = proxy(others)
    bs = BVHTree.FromPolygons(Vs.tolist(), Fs.tolist())
    hit = lambda d: bool(BVHTree.FromPolygons(rotated(Vm, pt, axis, d).tolist(), Fm.tolist()).overlap(bs))
    ang = 0.0
    while ang + step <= limit and not hit(ang + step):
        ang += step
    if ang + step <= limit:                       # refine the last step
        fine = step / 6
        while ang + fine <= limit and not hit(ang + fine):
            ang += fine
        # record what it runs into, so the limit can be checked
        bmh = BVHTree.FromPolygons(rotated(Vm, pt, axis, ang + fine).tolist(), Fm.tolist())
        blockers = []
        for n in others:
            Vo, Fo = proxy([n])
            if BVHTree.FromPolygons(Vo.tolist(), Fo.tolist()).overlap(bmh):
                blockers.append(n)
        report.setdefault("blockers", {})[f"{axis}"] = [
            {"part": n, "centre": [round(v) for v in centre[n]], "size": [round(v) for v in (info[n][1] - info[n][0])]} for n in blockers[:8]]
    return round(ang, 1)

def near(pt, radius, exclude):
    return [n for n in info if n not in exclude and (centre[n] - pt).length < radius]

moving_pitch = sorted(set(roll_parts + YOKE + finger_l + finger_r))
static_wrist = near(PITCH_PT, 140, set(moving_pitch))
pitch_up = sweep(moving_pitch, static_wrist, PITCH_PT, (0, 1, 0), 180, 3)
pitch_down = sweep(moving_pitch, static_wrist, PITCH_PT, (0, -1, 0), 180, 3)
moving_roll = sorted(set(roll_parts + finger_l + finger_r))
static_roll = near(ROLL_PT, 140, set(moving_roll))
roll_a = sweep(moving_roll, static_roll, ROLL_PT, tuple(PERP), 360, 6)
roll_b = sweep(moving_roll, static_roll, ROLL_PT, tuple(-PERP), 360, 6)
ROLL_LIMIT = (-roll_b, roll_a) if max(roll_a, roll_b) < 360 else (-180, 180)
report["wrist_limits_deg"] = {"pitch": [-pitch_down, pitch_up], "roll": list(ROLL_LIMIT)}

wrist_pitch = make_joint("joint_wrist_pitch", tuple(PITCH_PT), parent=extend, type="rotate",
                         axis=(0, 1, 0), min=-pitch_down, max=pitch_up, unit="deg", label="Wrist pitch")
wrist_roll = make_joint("joint_wrist_roll", tuple(ROLL_PT), parent=wrist_pitch, type="rotate",
                        axis=tuple(PERP), min=ROLL_LIMIT[0], max=ROLL_LIMIT[1], unit="deg", label="Wrist roll")
grip_l = make_joint("joint_grip_l", tuple(FINGER_L_PT), parent=wrist_roll, type="rotate",
                    axis=tuple(-AX), min=0, max=25, unit="deg", label="Claw", group="grip")
grip_r = make_joint("joint_grip_r", tuple(FINGER_R_PT), parent=wrist_roll, type="rotate",
                    axis=tuple(AX), min=0, max=25, unit="deg", label="Claw", group="grip")
# The output gear meshes with the bottom of each side gear. For the teeth to roll together,
# a positive roll turns the left side gear backwards and the right one forwards about Y.
gear_l = make_joint("joint_sidegear_l", tuple(PITCH_PT), parent=extend, type="mix",
                    axis=(0, 1, 0), terms={"joint_wrist_pitch": 1, "joint_wrist_roll": round(-RATIO, 4)})
gear_r = make_joint("joint_sidegear_r", tuple(PITCH_PT), parent=extend, type="mix",
                    axis=(0, 1, 0), terms={"joint_wrist_pitch": 1, "joint_wrist_roll": round(RATIO, 4)})

attach(finger_l, grip_l)
attach(finger_r, grip_r)
attach(roll_parts, wrist_roll)
attach(YOKE, wrist_pitch)
attach(SIDE_L, gear_l)
attach(SIDE_R, gear_r)
attach([n for n in carriage if n not in assigned], extend)
for rj, r in rail_joints:
    attach([r] + slide_hw[r], rj)
attach(slide_hw[RAILS[0]], pivot)
attach([n for n in pivot_parts if n not in assigned], pivot)
FINGER_L, FINGER_R = finger_l, finger_r
report["wrist"] = {"claw (rolls)": len(roll_parts), "yoke (pitches)": len(YOKE),
                   "finger_l": len(finger_l), "finger_r": len(finger_r),
                   "side gears": [len(SIDE_L), len(SIDE_R)]}

# ---- slide pivot: rotate the whole slide assembly up until it reaches the U-channel
pivot_moving = [o.name for o in pivot.children_recursive if o.type == "MESH"]
pivot_static = [n for n in info if n not in set(pivot_moving)
                and (centre[n] - P0).length < 520 and centre[n].z > -20]
PIVOT_MAX = sweep(pivot_moving, pivot_static, PIVOT, (0, -1, 0), 130, 3)
meta = json.loads(pivot["joint"]); meta["max"] = PIVOT_MAX; pivot["joint"] = json.dumps(meta)
report["pivot_max_deg"] = PIVOT_MAX

# 3e. mecanum wheels (dead axle: only the wheel spins; the axle, its collars
#     and the standoffs beside the wheel stay put). Each wheel's size is
#     measured from its own body - the largest disc in the area - not assumed.
wheels = []
for label, (wx, wy) in {"fl": (818.5, 426.8), "fr": (818.5, 127.0),
                        "rl": (500.5, 426.8), "rr": (500.5, 127.0)}.items():
    near = [n for n in info if n not in assigned
            and centred_in(n, (wx - 60, wx + 60), (wy - 40, wy + 40), (-110, 10))]
    if not near:
        continue
    disc_area = lambda n: (info[n][1].x - info[n][0].x) * (info[n][1].z - info[n][0].z)
    body = max(near, key=disc_area)
    bmn, bmx = info[body]
    radius = max(bmx.x - bmn.x, bmx.z - bmn.z) / 2
    cx, cz = (bmn.x + bmx.x) / 2, (bmn.z + bmx.z) / 2
    y_lo, y_hi = bmn.y - 1.5, bmx.y + 1.5          # the wheel's own width
    def within_width(n):
        # the hub and its bolts sit near the centre and stand slightly proud of
        # the wheel's side plates, so they get a little extra room
        dist = math.hypot(centre[n].x - cx, centre[n].z - cz)
        slack = 6.0 if dist <= 0.6 * radius else 0.0
        return info[n][0].y >= y_lo - slack and info[n][1].y <= y_hi + slack
    parts = [n for n in near
             if within_width(n)                                             # within the wheel's width
             and math.hypot(centre[n].x - cx, centre[n].z - cz) <= radius  # centred inside the disc
             and max(info[n][1].x - info[n][0].x, info[n][1].z - info[n][0].z) <= 2 * radius + 1]
    side = 1 if wy > 276 else -1
    wj = make_joint(f"joint_wheel_{label}", (cx, (y_lo + y_hi) / 2, cz), type="spin",
                    axis=(0, 1, 0), group="drive", label="Drive")
    attach(parts, wj)
    wheels.append({"wheel": label, "spinning_parts": len(parts), "left_fixed": len(near) - len(parts),
                   "diameter_mm": round(radius * 2, 1), "width_mm": round(y_hi - y_lo - 3, 1),
                   "centre": [round(cx), round((y_lo + y_hi) / 2), round(cz)]})

report["groups"] = {
    "pivot (slides, mount)": len([o for o in pivot.children if o.type == "MESH"]),
    "moving slide rails": len(rail_joints),
    "extend (carriage)": len([o for o in extend.children if o.type == "MESH"]),
    "wrist pitch": len([o for o in wrist_pitch.children if o.type == "MESH"]),
    "wrist roll": len([o for o in wrist_roll.children if o.type == "MESH"]),
    "finger left / right": [len(FINGER_L), len(FINGER_R)],
    "wheels": wheels,
    "fixed (chassis)": len([n for n in info if n not in assigned]),
}

# --------------------------------------------- 4. colour-coded check renders
check = {"pivot": (0.2, 0.45, 1), "stage": (0.1, 0.8, 0.9), "extend": (0.15, 0.85, 0.25),
         "pitch": (1, 0.85, 0.1), "roll": (1, 0.5, 0.0), "grip": (1, 0.1, 0.8),
         "wheel": (0.6, 0.2, 1), "rail": (0.1, 0.8, 0.9), "sidegear": (1, 0.25, 0.25)}
def group_of(o):
    p = o.parent
    while p and not p.name.startswith("joint_"):
        p = p.parent
    if not p:
        return None
    for key in ("grip", "roll", "pitch", "sidegear", "rail", "extend", "pivot", "wheel"):
        if key in p.name:
            return key
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "OBJECT"
scene.render.resolution_x = scene.render.resolution_y = 900
for o in meshes:
    g = group_of(o)
    o.color = (*check[g], 1) if g else (0.55, 0.55, 0.55, 1)
allmn = Vector((min(info[n][0].x for n in info), min(info[n][0].y for n in info), min(info[n][0].z for n in info))) * MM
allmx = Vector((max(info[n][1].x for n in info), max(info[n][1].y for n in info), max(info[n][1].z for n in info))) * MM
ctr, span = (allmn + allmx) / 2, max(allmx - allmn) * 1.15
cam_data = bpy.data.cameras.new("cam"); cam_data.type = "ORTHO"; cam_data.ortho_scale = span
cam = bpy.data.objects.new("cam", cam_data); scene.collection.objects.link(cam); scene.camera = cam
cam_data.clip_end = span * 10
hidden = [o for o in meshes if centre[o.name].y < 110 or centre[o.name].y > 445]  # side plates
for name, d, rot in (("check_top", (0, 0, 1), (0, 0, 0)), ("check_side", (0, -1, 0), (math.pi / 2, 0, 0))):
    for o in hidden:
        o.hide_render = name == "check_side"
    cam.location = ctr + Vector(d) * span * 2
    cam.rotation_euler = rot
    scene.render.filepath = os.path.join(outdir, name + ".png")
    bpy.ops.render.render(write_still=True)
for o in meshes:
    o.hide_render = False
bpy.data.objects.remove(cam)

# ------------------------------------------------------------- 5. export
bpy.ops.export_scene.gltf(
    filepath=dst, export_format="GLB", export_apply=True, export_yup=True,
    export_texcoords=False, export_extras=True, export_draco_mesh_compression_enable=False,
)
report["raw_glb_mb"] = round(os.path.getsize(dst) / 1e6, 1)
with open(os.path.join(outdir, "rig_report.json"), "w") as f:
    json.dump(report, f, indent=1)
