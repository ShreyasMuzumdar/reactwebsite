"""ShreybotV2 mechanisms (new Fusion OBJ export), run inside scripts/rig_wheels.py after the wheels.

Ported from scripts/mech_Shreybot.py (the old USDZ rig): every old part name is replaced by its
counterpart in the new export (matched by position and size; same frame, offset under 1.1 mm),
parts are PARENTED to joints (never merged, so instanced meshes stay shared), and the drivetrain
extras from BlackBox (axles and gears spin with the wheels, motor pulleys, HTD belts) are added.
Units are mm before the robot is turned to face +X.
"""
import numpy as np
from mathutils.bvhtree import BVHTree

def make_mech_joint(name, origin_mm, parent=None, **meta):
    e = bpy.data.objects.new(name, None)
    scene.collection.objects.link(e)
    e.location = Vector(origin_mm) * MM
    if parent is not None:
        e.parent = parent
        e.matrix_parent_inverse = parent.matrix_world.inverted()
    meta["axis"] = to_gltf(meta["axis"])
    e["joint"] = json.dumps(meta)
    bpy.context.view_layer.update()
    return e

def attach_parts(names, joint, label=None, reassign=False):
    n = 0
    for nm in names:
        if (nm in assigned and not reassign) or nm not in scene.objects:
            continue
        o = scene.objects[nm]
        mw = o.matrix_world.copy()
        o.parent = joint
        o.matrix_world = mw
        assigned.add(nm)
        n += 1
    return n

mech = {}

# ---------------------------------------------------------------------------- drive axles
# Each wheel spins together with everything on its axle: the 100 mm hex axle, hub, drive gear and
# flanges, spacers (bearings too; they're round). The spin centre is the exact axle line: the median
# middle of the round parts' outlines (from their vertices), so nothing orbits.
def _wverts(n):
    o = scene.objects[n]; M = np.array(o.matrix_world)
    P = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", P)
    return (P.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]) / MM
axle_report = {}
for j in joints:
    e = j["obj"]
    ey, ez = e.location.y / MM, e.location.z / MM
    axles = [n for n in info if abs(centre[n].y - ey) < 4 and abs(centre[n].z - ez) < 4
             and size[n].x > 50 and max(size[n].y, size[n].z) < 10]          # Shreybot's axles are 63.5 mm
    if not axles:
        continue
    ax_n = min(axles, key=lambda n: abs(centre[n].x - e.location.x / MM))
    x0, x1 = info[ax_n][0].x - 2, info[ax_n][1].x + 2
    on_axle = [n for n in info if abs(centre[n].y - ey) < 3 and abs(centre[n].z - ez) < 3
               and x0 <= centre[n].x <= x1 and (n not in assigned or (scene.objects[n].parent == e))
               and (scene.objects[n].parent == e or max(size[n].y, size[n].z) <= 30)]   # not the square bearing blocks
    mids = []
    for n in on_axle:
        W = _wverts(n); sy_, sz_ = np.ptp(W[:, 1]), np.ptp(W[:, 2])
        if max(sy_, sz_) >= 6 and abs(sy_ - sz_) < 0.5:
            mids.append(((W[:, 1].max() + W[:, 1].min()) / 2, (W[:, 2].max() + W[:, 2].min()) / 2))
    if mids:
        ay, az = float(np.median([m[0] for m in mids])), float(np.median([m[1] for m in mids]))
        kids = list(e.children); keep = [k.matrix_world.copy() for k in kids]
        e.location = Vector((e.location.x, ay * MM, az * MM))
        bpy.context.view_layer.update()
        for k, mw in zip(kids, keep):
            k.matrix_world = mw
    added = 0
    for n in on_axle:
        if n in assigned:
            continue
        o = scene.objects[n]; mw = o.matrix_world.copy(); o.parent = e; o.matrix_world = mw
        assigned.add(n); added += 1
    axle_report[j["corner"]] = {"axle": ax_n, "parts_added": added, "centre_shift_mm": [round(ay - ey, 2), round(az - ez, 2)] if mids else None}
mech["drive_axles"] = axle_report

# ---------------------------------------------------------------------------- HTD timing belts
_belt_mat = bpy.data.materials.new("HTD_Belt_Black")
_belt_mat.use_nodes = True
_bb = next(nd for nd in _belt_mat.node_tree.nodes if nd.type == "BSDF_PRINCIPLED")
_bb.inputs["Base Color"].default_value = (0.012, 0.012, 0.012, 1)
_bb.inputs["Roughness"].default_value = 0.8

def _loop(c1, r1, c2, r2, steps=72):
    """Closed path around two pulleys (Y-Z plane, mm): open belt with external tangents."""
    c1, c2 = np.array(c1, float), np.array(c2, float)
    d = c2 - c1; D = np.linalg.norm(d); u = d / D
    beta = math.asin(max(-1.0, min(1.0, (r1 - r2) / D)))
    base = math.atan2(u[1], u[0])
    a1, a2 = base + math.pi / 2 + beta, base - math.pi / 2 - beta   # tangent points' angles on pulley 1
    pts = []
    span2 = (a1 - a2) % (2 * math.pi)                       # pulley 2 wraps the side facing away from pulley 1
    for k in range(steps + 1):
        a = a1 - span2 * k / steps
        pts.append(c2 + r2 * np.array([math.cos(a), math.sin(a)]))
    span1 = 2 * math.pi - span2
    for k in range(steps + 1):
        a = a2 - span1 * k / steps
        pts.append(c1 + r1 * np.array([math.cos(a), math.sin(a)]))
    return pts

def make_htd_belt(name, x, c1, rp1, c2, rp2, width=9.0, back=1.6, tooth_h=2.06, pitch=5.0):
    """HTD 5 mm belt: backing band outside the pitch line, teeth inside every 5 mm."""
    import bmesh as _bmb
    bm = _bmb.new()
    def band(r_in1, r_in2, r_out1, r_out2):
        inner = _loop(c1, r_in1, c2, r_in2); outer = _loop(c1, r_out1, c2, r_out2)
        rings = []
        for pi_, po_ in zip(inner, outer):
            rings.append([bm.verts.new(((x - width / 2) * MM, pi_[0] * MM, pi_[1] * MM)),
                          bm.verts.new(((x + width / 2) * MM, pi_[0] * MM, pi_[1] * MM)),
                          bm.verts.new(((x + width / 2) * MM, po_[0] * MM, po_[1] * MM)),
                          bm.verts.new(((x - width / 2) * MM, po_[0] * MM, po_[1] * MM))])
        for i in range(len(rings)):
            a, b = rings[i], rings[(i + 1) % len(rings)]
            for k in range(4):
                bm.faces.new((a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]))
    # backing: from the pitch line out
    band(rp1 + 0.2, rp2 + 0.2, rp1 + 0.2 + back, rp2 + 0.2 + back)
    # teeth: along the pitch line every 5 mm, pointing in
    path = _loop(c1, rp1, c2, rp2, steps=180)
    seg = [np.linalg.norm(path[(i + 1) % len(path)] - path[i]) for i in range(len(path))]
    total = float(sum(seg))
    n_teeth = max(1, int(round(total / pitch)))
    step = total / n_teeth
    acc, nxt, i = 0.0, 0.0, 0
    placed = 0
    while placed < n_teeth and i < len(path):
        if acc + seg[i] >= nxt:
            t = (nxt - acc) / max(seg[i], 1e-9)
            p = path[i] + (path[(i + 1) % len(path)] - path[i]) * t
            tan = path[(i + 1) % len(path)] - path[i]; tan /= np.linalg.norm(tan)
            nrm = np.array([-tan[1], tan[0]])
            # inward normal: towards the nearer pulley centre
            cc = np.array(c1) if np.linalg.norm(p - np.array(c1)) < np.linalg.norm(p - np.array(c2)) else np.array(c2)
            if np.dot(nrm, cc - p) < 0:
                nrm = -nrm
            corners = []
            for along, depth in ((-1.3, 0.2), (1.3, 0.2), (0.9, -tooth_h), (-0.9, -tooth_h)):
                q = p + tan * along - nrm * depth
                corners.append(q)
            vs = [bm.verts.new(((x + s * width / 2) * MM, q[0] * MM, q[1] * MM)) for s in (-1, 1) for q in corners]
            for f_ in ((0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
                bm.faces.new([vs[k] for k in f_])
            placed += 1
            nxt += step
        else:
            acc += seg[i]; i += 1
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.materials.append(_belt_mat)
    scene.collection.objects.link(bpy.data.objects.new(name, me))
    return total
# ---------------------------------------------------------------------------- drive motors
# Each wheel is belt-driven by a motor: the motor's output shaft, timing pulley and flanges spin in
# step with the wheel (same direction, x wheel pulley / motor pulley); the motor body stays still.
def _round_dia(n):
    W = _wverts(n); return max(np.ptp(W[:, 1]), np.ptp(W[:, 2])), (W[:, 1].max() + W[:, 1].min()) / 2, (W[:, 2].max() + W[:, 2].min()) / 2
motor_report = {}
for j in joints:
    e = j["obj"]; corner = j["corner"]
    wheel_parts = [ch.name for ch in e.children if ch.type == "MESH"]
    # the wheel's pulley: about 12 mm wide and 20-37 mm across (24 mm measured), on the axle
    wp = [n for n in wheel_parts if n in info and 10.5 < size[n].x < 13.5 and 20 < _round_dia(n)[0] < 37]
    if not wp:
        continue
    wpul = wp[0]; wdia = _round_dia(wpul)[0]; wx = centre[wpul].x
    # wheel radius from the wheel body's vertices (for the spin speed)
    wbody = max((n for n in wheel_parts if n in info), key=lambda n: max(size[n]))
    Wb = _wverts(wbody); wrad = float(np.hypot(Wb[:, 1] - e.location.y / MM, Wb[:, 2] - e.location.z / MM).max())
    # the motor pulley: a 12 mm-wide round part at the same X, on another line (not the wheel axle)
    cands = [n for n in info if n not in assigned and abs(centre[n].x - wx) < 4 and 10.5 < size[n].x < 13.5
             and 20 < _round_dia(n)[0] < 37 and math.hypot(centre[n].y - e.location.y / MM, centre[n].z - e.location.z / MM) > 60]
    if not cands:
        continue
    mpul = min(cands, key=lambda n: math.hypot(centre[n].y - e.location.y / MM, centre[n].z - e.location.z / MM))
    mdia, my, mz = _round_dia(mpul)
    # spinning: parts on the motor's axis within the output end (shaft, pulley, flanges); the motor's
    # can, gearbox, face and end cap (round parts over 30 mm and not steel) stay still
    shaft = [n for n in info if n not in assigned and abs(centre[n].y - my) < 2.5 and abs(centre[n].z - mz) < 2.5
             and size[n].x > 30 and max(size[n].y, size[n].z) < 12 and abs(centre[n].x - centre[mpul].x) < 50]
    xs_ = [centre[mpul].x] + [centre[n].x for n in shaft]
    lo, hi = min(info[n][0].x for n in [mpul] + shaft) - 8, max(info[n][1].x for n in [mpul] + shaft) + 8
    spin_parts = [n for n in info if n not in assigned and abs(centre[n].y - my) < 2.5 and abs(centre[n].z - mz) < 2.5
                  and lo <= centre[n].x <= hi and (n in shaft or n == mpul
                                                   or (max(size[n].y, size[n].z) < 45 and size[n].x < 3 and abs(centre[n].x - centre[mpul].x) < 10))]
    # align: slide the motor pulley (and its flanges) along the motor shaft so its groove (centred
    # between its flanges) lines up with the wheel pulley's groove
    def _groove_x(pul, pool):
        fl = sorted([n for n in pool if n != pul and n in info and size[n].x < 3 and abs(centre[n].x - centre[pul].x) < 10],
                    key=lambda n: centre[n].x)
        return ((centre[fl[0]].x + centre[fl[-1]].x) / 2 if len(fl) >= 2 else centre[pul].x), fl
    wgx, _wfl = _groove_x(wpul, wheel_parts)
    mgx, _mfl = _groove_x(mpul, spin_parts)
    dx = wgx - mgx
    if abs(dx) > 0.05:
        for n in [mpul] + _mfl:
            o = scene.objects[n]
            o.matrix_world = Matrix.Translation(Vector((dx * MM, 0, 0))) @ o.matrix_world
            info[n] = (info[n][0] + Vector((dx, 0, 0)), info[n][1] + Vector((dx, 0, 0)))
            centre[n] = centre[n] + Vector((dx, 0, 0))
    # HTD 5 mm timing belt (ServoCity 3412 style: 9 mm wide, black), on the pulleys' pitch circles
    rp_w, rp_m = (wdia + 1.14) / 2, (mdia + 1.14) / 2          # HTD-5: pitch diameter = OD + 1.14 mm
    belt_len = make_htd_belt(f"htd_belt_{corner}", wgx, (e.location.y / MM, e.location.z / MM), rp_w, (my, mz), rp_m)
    ratio = wdia / mdia
    mj = make_mech_joint(f"joint_motor_{corner}", ((lo + hi) / 2, my, mz), type="spin",
                         axis=(-1, 0, 0), wheel_radius=round(wrad * MM, 4), ratio=round(ratio, 4), label="Drive")
    motor_report[corner] = {"wheel_pulley": wpul, "motor_pulley": mpul, "ratio": round(ratio, 3),
                            "wheel_radius_mm": round(wrad, 1), "shaft": shaft, "aligned_mm": round(dx, 2), "belt_length_mm": round(belt_len, 1),
                            "spinning": attach_parts(spin_parts, mj)}
mech["drive_motors"] = motor_report


# the 76.2 mm pattern plates bolted to the frame beside each wheel (.51 .47 .95 .98) sit close enough
# to the axles that the wheel finder grabbed them: they are part of the frame, so release them
# (Shreyas: they were spinning when driving)
for _n in ("Body1:51", "Body1:47", "Body1:95", "Body1:98"):
    _o = scene.objects.get(_n)
    if _o is not None and _o.parent is not None and _o.parent.name.startswith("joint_wheel"):
        _mw = _o.matrix_world.copy(); _o.parent = None; _o.matrix_world = _mw
        assigned.discard(_n)
bpy.context.view_layer.update()

# old -> new frame offset measured by scripts/map_new.py (mm)
OFF = Vector((0.0, 0.3, 1.01))


# ---- slides: Long Robotics LRS-300 slides (8 x 20 x 300 mm, 300 mm compacted /
#      480 mm extended, so each slide extends 180 mm past the one behind it), stacked
#      back to back with 3D-printed inserts carrying V bearings. Per Shreyas's video:
#      a fixed base slide plus three moving slides, every gap opening by the same
#      amount, so the top slide travels 3 x 180 = 540 mm. Each insert rides with the
#      slide it sits against (1.5 mm away).
# From Shreyas's slide video: a base slide plus three moving slides, each extending
# 166.191 mm past the one below it at full extension (Fusion's dimension readout),
# so the top slide travels 3 x 166.191 = 498.6 mm.
# Each insert layer is one full-length insert split into top / centre / bottom pieces,
# and it rides with the slide on its base side (its top end lines up with that slide's).
STAGE_EXTENSION_MM = 166.191
TRAVEL_MM = 3 * STAGE_EXTENSION_MM
FRACTION = {
    "Body1:38": 0,                                                        # base slide
    "Body1:4": 1 / 3, "Body1:5": 1 / 3,                            # slide 1
    "Body1:2": 1 / 3, "Body1:6": 1 / 3, "Body1:3": 1 / 3,     # insert layer A
    "Body1:7": 2 / 3, "Body1:8": 2 / 3,                            # slide 2
    "Body1:9": 2 / 3, "Body1:11": 2 / 3, "Body1:10": 2 / 3,     # insert layer B
    "Body1:12": 1, "Body1:13": 1,                                    # slide 3
    "Body1:14": 1,                                                       # goBILDA plate on slide 3
}
_r = scene.objects["Body1:13"]
_v = np.array([tuple(_r.matrix_world @ vv.co) for vv in _r.data.vertices]) / MM
_d = np.linalg.svd(_v - _v.mean(0), full_matrices=False)[2][0]
SLIDE_AX = Vector(tuple(_d)).normalized()
if SLIDE_AX.z < 0:
    SLIDE_AX = -SLIDE_AX                                    # extends upward
rail_len = float((_v @ _d).max() - (_v @ _d).min())
ACROSS = Vector((0, SLIDE_AX.z, -SLIDE_AX.y)).normalized()  # across the stack, in the Y-Z plane
mech["slide"] = {"rail_mm": round(rail_len, 1), "travel_mm": TRAVEL_MM,
                 "tilt_deg_from_vertical": round(math.degrees(math.atan2(abs(SLIDE_AX.y), SLIDE_AX.z)), 1)}

# small hardware along the slides rides on the nearest slide body
members = {n: f for n, f in FRACTION.items()}
w_of = lambda n: centre[n].dot(ACROSS)
bodies = [n for n in FRACTION if n in info]
for n in list(info):
    if n in assigned or n in FRACTION or max(size[n]) > 80:      # includes the slides' end blocks
        continue
    c = centre[n]
    if -55 + OFF.x <= c.x <= 0 + OFF.x and -128 + OFF.y <= c.y <= -58 + OFF.y and -20 + OFF.z <= c.z <= 345 + OFF.z:
        members[n] = FRACTION[min(bodies, key=lambda b: abs(w_of(b) - w_of(n)))]

SERVO_SHAFT = Vector((0.0, -151.0 + OFF.y, 85.4 + OFF.z))                   # box servo output axis (along X)
# only the deposit box and the servo horn turn (the horn, .022, is the part that touches both
# the box and the servo output); the servo spline (.039) and the disc / screw / washers on
# the axis (.018, .021, .019, .020) ride the carriage without turning
BOX = ["Body1:40", "Body1:20"]
AXIS_STATIC = ["Body1:37", "Body1:18", "Body3", "Body1:19", "Body2"]
# servo body, its mounting plate, bearing blocks and screws ride the carriage but don't
# turn. Found by what is physically attached, not by a box: start from the servo body
# and the goBILDA plate on the top slide, then keep adding small parts that touch the
# group (within 0.6 mm) until nothing new touches it.
_bvh = {}
def bvh_of(n):
    if n not in _bvh:
        o = scene.objects[n]
        verts = [o.matrix_world @ v.co for v in o.data.vertices]
        _bvh[n] = BVHTree.FromPolygons(verts, [tuple(p.vertices) for p in o.data.polygons])
    return _bvh[n]

def touches(a, b, gap_mm=0.6):
    # quick reject on bounding boxes, then mesh-to-mesh distance
    (amn, amx), (bmn, bmx) = info[a], info[b]
    if any(amn[i] - gap_mm > bmx[i] or bmn[i] - gap_mm > amx[i] for i in range(3)):
        return False
    if bvh_of(a).overlap(bvh_of(b)):
        return True
    ob = scene.objects[b]
    verts = ob.data.vertices
    for k in range(0, len(verts), max(1, len(verts) // 300)):
        hit = bvh_of(a).find_nearest(ob.matrix_world @ verts[k].co)
        if hit[0] is not None and hit[3] * 1000 <= gap_mm:
            return True
    return False

seeds = ["Body2:1", "Body1:15"]                       # servo body + its plate
servo_group = set(seeds)
near_servo = [n for n in info if n not in assigned and n not in BOX and n not in members
              and n not in servo_group and max(size[n]) < 100
              and (centre[n] - centre["Body2:1"]).length < 120]
grew = True
while grew:
    grew = False
    for n in near_servo:
        if n not in servo_group and any(touches(g, n) for g in servo_group):
            servo_group.add(n)
            grew = True
for n in servo_group:
    members[n] = 1
for n in AXIS_STATIC:
    members[n] = 1
mech["servo_attached_parts"] = sorted(servo_group)

# ---- keep the deposit box out of the robot: at each slide height, find how far it can
#      tip before touching another part (chassis, slide stages at their own positions,
#      the servo/plate riding with it). Parts already touching it at rest are skipped.

def proxy_arrays(names, max_tris=1500):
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
        V.append(co); F.append(tri.reshape(-1, 3) + off); off += len(co)
        ev.to_mesh_clear()
        if mod:
            o.modifiers.remove(mod)
    if not V:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64)
    return np.vstack(V), np.vstack(F)

def rotate_pts(V, pt, axis, deg):
    k = np.array(axis, dtype=float); k /= np.linalg.norm(k)
    a = math.radians(deg)
    p = V - pt
    return p * math.cos(a) + np.cross(k, p) * math.sin(a) + np.outer(p @ k, k) * (1 - math.cos(a)) + pt

BOX_AXIS = np.array((-1.0, 0.0, 0.0))
BOX_PIVOT = np.array((centre["Body1:20"].x, SERVO_SHAFT.y, SERVO_SHAFT.z))
SLIDE_DIR = np.array(tuple(SLIDE_AX))
box_V, box_F = proxy_arrays(BOX)
box_rest = BVHTree.FromPolygons(box_V.tolist(), box_F.tolist())

# obstacles near the box, grouped by how far they travel with the slides
obstacles = {}
for n in info:
    if n in BOX or n not in scene.objects or (centre[n] - centre["Body1:40"]).length > 450:
        continue
    Vn, Fn = proxy_arrays([n])
    if len(Fn) == 0:
        continue
    near_rest = min((box_rest.find_nearest(tuple(v))[3] or 1e9) for v in Vn[:: max(1, len(Vn) // 300)]) * 1.0
    if near_rest < 1.0:
        continue                                   # what the box is mounted against
    f = members.get(n, 0.0)
    obstacles.setdefault(round(f, 4), []).append(n)
ob_arrays = {f: proxy_arrays(ns) for f, ns in obstacles.items()}

def box_hits(t_mm, deg):
    moved = rotate_pts(box_V + SLIDE_DIR * t_mm, BOX_PIVOT + SLIDE_DIR * t_mm, BOX_AXIS, deg)
    bb = BVHTree.FromPolygons(moved.tolist(), box_F.tolist())
    for f, (Vo, Fo) in ob_arrays.items():
        if len(Fo) and bb.overlap(BVHTree.FromPolygons((Vo + SLIDE_DIR * (f * t_mm)).tolist(), Fo.tolist())):
            return True
    return False

BOX_LIMITS = []
for s in np.linspace(0, 1, 21):
    t = float(s * TRAVEL_MM)
    ang = 0.0
    while ang + 3 <= 120 and not box_hits(t, ang + 3):
        ang += 3
    if ang + 3 <= 120:
        while ang + 0.5 <= 120 and not box_hits(t, ang + 0.5):
            ang += 0.5
    else:
        ang = 120.0
    BOX_LIMITS.append([round(t * MM, 4), round(ang, 1)])
mech["box_limit_by_slide"] = BOX_LIMITS

base_pt = centre["Body1:38"]
slide = make_mech_joint("joint_slide", tuple(base_pt), type="translate", axis=tuple(SLIDE_AX),
                        min=0, max=round(TRAVEL_MM * MM, 4), unit="m", label="Slides")
# up to 120 deg clockwise, as Shreyas set (tips the box away from the intake end)
box = make_mech_joint("joint_box", (centre["Body1:20"].x, SERVO_SHAFT.y, SERVO_SHAFT.z), parent=slide,
                      type="rotate", axis=(-1, 0, 0), min=0, max=120, unit="deg", label="Deposit box",
                      limit_by={"driver": "joint_slide", "points": BOX_LIMITS})
mech["box_parts"] = attach_parts(BOX, box, "deposit_box")
mech["carriage_parts"] = attach_parts([n for n, f in members.items() if f == 1], slide, "slide_carriage")
for k in (1, 2):
    frac = k / 3
    names = [n for n, f in members.items() if abs(f - frac) < 1e-6]
    j = make_mech_joint(f"joint_slide_stage_{k}", tuple(base_pt), type="follow", driver="joint_slide",
                        factor=round(frac, 4), axis=tuple(SLIDE_AX))
    mech[f"stage_{k}_parts"] = attach_parts(names, j, f"slide_stage_{k}")
mech["fixed_slide_parts"] = len([n for n, f in members.items() if f == 0])

# ---- tine rollers: shaft + tines + collars spin; flanged bearings stay in the frame
ROLLERS = {k: (y + OFF.y, z + OFF.z) for k, (y, z) in {"a": (-285.6, -15.3), "b": (-400.2, 22.3), "c": (-286.1, 79.9)}.items()}
BEARINGS = {"Body1:185", "Body1:186", "Body1:174", "Body1:173", "Body1:198", "Body1:199"}
# the bottom set of tines runs the opposite way: it lifts objects up into the depositor (Shreyas)
BOTTOM_ROLLER = min(ROLLERS, key=lambda k: ROLLERS[k][1])
for key, (ry, rz) in ROLLERS.items():
    parts = [n for n in info if n not in assigned and n not in BEARINGS
             and abs(centre[n].y - ry) <= 6 and abs(centre[n].z - rz) <= 6]
    xs = [centre[n].x for n in parts]
    j = make_mech_joint(f"joint_intake_{key}", ((min(xs) + max(xs)) / 2, ry, rz), type="motor",
                        axis=(1, 0, 0), group="intake", speed=-9.0 if key == BOTTOM_ROLLER else 9.0, label="Intake")
    mech[f"intake_{key}_parts"] = attach_parts(parts, j, f"intake_roller_{key}")

# ---- duck spinner: motor gear and wheel gear are the same size, so same speed, opposite way
# wheel, its hubs, gear and set screw (the Type C pattern mount under the gear, Body1:144,
# is bolted to the frame and holds the bearing, so it stays still)
DUCK_WHEEL = ["Body1:156", "Body1:155", "Body1:157", "Body1:154", "Body1:152",
              "Body1:153"]
DUCK_GEAR = ["Body1:149", "Body1:150", "Body1:151"]
jw = make_mech_joint("joint_duck_wheel", (-247.5 + OFF.x, -19.8 + OFF.y, 210 + OFF.z), type="motor", axis=(0, 0, 1),
                     group="duck", speed=6.0, label="Duck spinner")
jg = make_mech_joint("joint_duck_gear", (-209.6 + OFF.x, -19.8 + OFF.y, 200 + OFF.z), type="motor", axis=(0, 0, -1),
                     group="duck", speed=6.0, label="Duck spinner")
mech["duck_wheel_parts"] = attach_parts(DUCK_WHEEL, jw, "duck_wheel")
mech["duck_gear_parts"] = attach_parts(DUCK_GEAR, jg, "duck_motor_gear")
report["mechanisms"] = mech
