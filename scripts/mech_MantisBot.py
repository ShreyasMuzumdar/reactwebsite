"""MantisBotV2 mechanisms (new Fusion OBJ export, split into loose pieces), run inside rig_wheels.py.

Ported from scripts/rig_mantisbot.py (the old USDZ rig): old part names are replaced by their
counterparts in the new export (scripts/maps/MantisBot_map.json, matched by position and size),
and the old joint code runs unchanged in the OLD frame: new positions are shifted back by the
measured offset, and every joint is shifted forward again when it is made. The wrist sits a few mm
differently, so its pivots are re-centred on the new side gears. Drivetrain extras from BlackBox
(axles and gears spin with the wheels, motor pulleys, HTD belts) run first, in the new frame.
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
             and size[n].x > 80 and max(size[n].y, size[n].z) < 10]
    if not axles:
        continue
    ax_n = min(axles, key=lambda n: abs(centre[n].x - e.location.x / MM))
    x0, x1 = info[ax_n][0].x - 2, info[ax_n][1].x + 2
    on_axle = [n for n in info if abs(centre[n].y - ey) < 3 and abs(centre[n].z - ez) < 3
               and x0 <= centre[n].x <= x1 and (n not in assigned or (scene.objects[n].parent == e))]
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
    # external tangents: the normal is (90 deg - beta) either side of the centre line, so the chain leaves
    # the small sprocket and meets the big one on their common tangents (equal sizes: beta = 0)
    a1, a2 = base + math.pi / 2 - beta, base - math.pi / 2 + beta   # tangent points' angles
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


# ---------------------------------------------------------------------------- old rig, old frame
_MAPS = os.path.join(os.path.dirname(os.path.abspath(_mech)), "maps")
_MJ = json.load(open(os.path.join(_MAPS, "MantisBot_map.json"), encoding="utf-8"))
_MAP = _MJ["map"]
OFF = Vector(tuple(_MJ["offset_mm"]))
MATCH_RAW = json.load(open(os.path.join(_MAPS, "MantisBot_match.json"), encoding="utf-8"))
_info_new, _centre_new = info, centre
info = {n: (a - OFF, b - OFF) for n, (a, b) in _info_new.items()}
centre = {n: (a + b) / 2 for n, (a, b) in info.items()}

def inside(name, x, y, z):
    mn, mx = info[name]
    return (x[0] <= mn.x and mx.x <= x[1] and y[0] <= mn.y and mx.y <= y[1]
            and z[0] <= mn.z and mx.z <= z[1])

def centred_in(name, x, y, z):
    c = centre[name]
    return x[0] <= c.x <= x[1] and y[0] <= c.y <= y[1] and z[0] <= c.z <= z[1]

def centred_in_w(name, x, y, z):                     # the same, for the re-centred wrist
    c = centre[name] - WOFF
    return x[0] <= c.x <= x[1] and y[0] <= c.y <= y[1] and z[0] <= c.z <= z[1]

def make_joint(name, origin_mm, parent=None, **meta):
    return make_mech_joint(name, tuple(Vector(origin_mm) + OFF), parent=parent, **meta)

def attach(names, joint):
    for n in names:
        if n not in scene.objects:
            continue
        o = scene.objects[n]
        mw = o.matrix_world.copy(); o.parent = joint; o.matrix_world = mw
        assigned.add(n)
    bpy.context.view_layer.update()

def pick(test):
    return [n for n in info if n not in assigned and test(n)]
from mathutils.bvhtree import BVHTree as _BVH
_bv = {}
def _bvh(n):
    if n not in _bv:
        o = scene.objects[n]; M = np.array(o.matrix_world)
        P = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", P)
        W = (P.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]) / MM
        _bv[n] = (_BVH.FromPolygons(W.tolist(), [tuple(p.vertices) for p in o.data.polygons]), W)
    return _bv[n]

def touching(a, b, gap_mm=0.6):
    (amn, amx), (bmn, bmx) = info[a], info[b]
    if any(amn[i] - gap_mm > bmx[i] or bmn[i] - gap_mm > amx[i] for i in range(3)):
        return False
    ta, Wa = _bvh(a); tb, Wb = _bvh(b)
    if ta.overlap(tb):
        return True
    for k in range(0, len(Wb), max(1, len(Wb) // 300)):
        hit = ta.find_nearest(tuple(Wb[k]))
        if hit[0] is not None and hit[3] <= gap_mm:
            return True
    return False

def grow_touching(seeds, pool, blockers, gap_mm=0.6):
    group = set(seeds); grew = True
    while grew:
        grew = False
        for n in pool:
            if n in group or n in blockers:
                continue
            if any(touching(g, n, gap_mm) for g in group):
                group.add(n); grew = True
    return group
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
RAILS = ["Body1:951", "Body1:950", "Body1:952",     # slide 1: outer, intermediate, inner
         "Body1:959", "Body1:957", "Body1:958",     # slide 2
         "Body1:965", "Body1:964", "Body1:966"]     # slide 3 (carriage hangs from 1.639)
RAIL_FRACTION = [0, 1/6, 2/6, 2/6, 3/6, 4/6, 4/6, 5/6, 1]
SAR330_STROKE_MM = 345
TRAVEL_MM = 3 * SAR330_STROKE_MM
P0 = Vector(PIVOT)

# the slides sit at a slight tilt: measure the rail direction from the rail itself
_rail = scene.objects["Body1:966"]
_v = np.array([tuple(_rail.matrix_world @ vv.co) for vv in _rail.data.vertices]) / MM - np.array(tuple(OFF))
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
MATCH = MATCH_RAW
HOUSING = {_MAP[n] for n in MATCH["housing"]["robot_parts"] if n in _MAP}          # rides the slides, stays still otherwise
CLAW = {_MAP[n] for n in MATCH["claw"]["robot_parts"] if n in _MAP}                # bolted to the Sonic Hub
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
# the wrist sits a few mm differently in the new export: re-centre its pivots on the side gears
WOFF = (centre["Body1:5"] + centre["Body1:1"]) / 2 - Vector((883.3, 292.45, 58.0))
report["wrist_offset_mm"] = [round(v, 2) for v in WOFF]
PITCH_PT = Vector((883.3, 292.5, 58.0)) + WOFF
ROLL_PT = Vector((885.2, 292.5, 35.8)) + WOFF
FINGER_L_PT = Vector((903.8, 280.5, -1.8)) + WOFF
FINGER_R_PT = Vector((903.8, 303.4, -1.8)) + WOFF

OUTPUT_STACK = ["Body1", "Body1:41", "Body1:38", "Body1:39", "Body2:2", "Body2:3",
                "Body3:2", "Body3:3"]                          # gear, shaft, collars
# the red housing between the servos tilts up and down with the claw (pitch) but does not roll:
# crossbar under the gears, the two side plates on the pitch axle, and the small block beside them,
# plus the aluminium bearing blocks and bearings that hold the output shaft
YOKE = ["Body10", "Body5", "Body6", "Body9",
        "MISSING_Body1.825", "Body1:30", "Body1:36", "Body1:37", "Body1:31", "Body1:32"]
# each side bevel gear is several bodies: the gear, three hub pieces at 120 deg on its face,
# the axle, washers and the servo-end hub
SIDE_L = ["Body1:5", "Body1:6", "MISSING_Body1.565", "Body1:8",
          "MISSING_Body1.581", "Body1:19", "Body1:33", "Body2", "Body3", "Body1:14"]
SIDE_R = ["Body1:1", "MISSING_Body1.495", "Body1:2", "Body1:4",
          "Body1:10", "Body1:28", "Body1:34", "Body2:1", "Body3:1", "Body1:23"]

def diameter(n):
    s = sorted(info[n][1] - info[n][0])
    return (s[1] + s[2]) / 2
# the gears are the same as on the old robot; the new export draws their teeth differently, which
# throws off a bounding-box diameter, so keep the ratio measured on the old rig
RATIO = 1.4881
report["differential"] = {"output_gear_mm": round(diameter("Body1"), 1), "ratio": round(RATIO, 3)}

# drop names with no counterpart in the new export (their neighbours are found by attachment)
OUTPUT_STACK = [n for n in OUTPUT_STACK if n in scene.objects]
YOKE = [n for n in YOKE if n in scene.objects]
SIDE_L = [n for n in SIDE_L if n in scene.objects]
SIDE_R = [n for n in SIDE_R if n in scene.objects]
# the two hyper hubs on the output shaft (.35 by the big gear, .30 below it) clamp to the shaft, so they
# pitch AND roll with the output gear (Shreyas); the left side gear's axle (.9) turns with its gear like
# the right one's (.10)
HYPER_HUBS = [h for h in ("Body1:35", "Body1:30") if h in scene.objects]
YOKE = [n for n in YOKE if n not in HYPER_HUBS]
OUTPUT_STACK = OUTPUT_STACK + [h for h in HYPER_HUBS if h not in OUTPUT_STACK]
if "Body1:9" in scene.objects and "Body1:9" not in SIDE_L:
    SIDE_L.append("Body1:9")
# the hyper hubs' screws (small parts touching a hub) ride with the hubs (Shreyas)
_hub_block = set(YOKE) | set(SIDE_L) | set(SIDE_R) | set(HOUSING) | set(RAILS) | set(OUTPUT_STACK)
HUB_SCREWS = sorted({n for n in info if n not in assigned and n not in _hub_block and n in scene.objects
                     and max(info[n][1] - info[n][0]) < 20
                     and any((centre[n] - centre[h]).length < 40 and touching(h, n) for h in HYPER_HUBS)})
# each hub's two steel screws pressed against it (.36/.37 on .35, .31/.32 on .30) were in the yoke;
# they're part of the hyper hubs, so they pitch and roll with them (Shreyas)
HUB_CLAMPS = [n for n in ("Body1:36", "Body1:37", "Body1:31", "Body1:32") if n in scene.objects]
YOKE = [n for n in YOKE if n not in HUB_CLAMPS]
HUB_SCREWS = sorted(set(HUB_SCREWS) | set(HUB_CLAMPS))
OUTPUT_STACK = OUTPUT_STACK + HUB_SCREWS
report["hyper_hub_screws"] = HUB_SCREWS
# claw pieces the matching missed (they sit a little differently in the new export): everything
# touching the matched claw pieces near the wrist, stopping at the housing, yoke, side gears and output
_cblock = set(HOUSING) | set(YOKE) | set(SIDE_L) | set(SIDE_R) | set(OUTPUT_STACK) | set(RAILS)
_cpool = [n for n in info if n not in assigned and n not in _cblock and n in scene.objects
          and (centre[n] - ROLL_PT).length < 90 and max(info[n][1] - info[n][0]) < 80]
_claw0 = len(CLAW)
# where the old claw's 30 pieces sat (centres, old frame), widened 3 mm and moved with the wrist
_CLAW_BOX = ((848.0, 907.0), (264.4, 320.3), (-19.5, 16.8))
CLAW = set(CLAW) | {n for n in _cpool if centred_in_w(n, *_CLAW_BOX) and max(info[n][1] - info[n][0]) < 70}
report["claw_parts"] = {"matched": _claw0, "with_attached": len(CLAW)}

# side-gear pieces the old names didn't cover (screws, hub pieces): small parts touching each side
# gear's group, near it, never crossing into the yoke, claw, output, housing or the other gear (Shreyas: a
# screw stayed behind when pitching)
_sblock = set(HOUSING) | set(YOKE) | set(OUTPUT_STACK) | set(CLAW) | set(RAILS) | set(SIDE_L) | set(SIDE_R)
_side_added = {}
for _tag, _lst in (("l", SIDE_L), ("r", SIDE_R)):
    if not _lst:
        continue
    _c0 = sum((centre[n] for n in _lst), Vector()) / len(_lst)
    _pool = [n for n in info if n not in assigned and n not in _sblock and n in scene.objects
             and (centre[n] - _c0).length < 40 and max(info[n][1] - info[n][0]) < 25]
    _new = sorted(grow_touching(_lst, _pool, _sblock - set(_lst)) - set(_lst))
    _lst.extend(_new); _sblock |= set(_new); _side_added[_tag] = _new
report["side_gear_added"] = _side_added
finger_l = [n for n in CLAW if centred_in_w(n, (878, 912), (272, 289), (-50, 6))]
finger_r = [n for n in CLAW if centred_in_w(n, (878, 912), (296, 312), (-50, 6))]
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
        co = (co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]) / MM - np.array(tuple(OFF))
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


# ---------------------------------------------------------------------------- gears in grey
# Shreyas: every gear grey. Gears share materials with other parts, so they're found by shape: a round
# part (two equal extents, 15-200 mm across) whose outline goes in and out regularly all the way
# round (a ring of teeth: 10-50 peaks, teeth 1.2-15 mm deep). Wheels are skipped. Set per
# object so instanced copies elsewhere keep their colour.
GEAR_GREY = bpy.data.materials.new("Gear_Grey")
GEAR_GREY.use_nodes = True
_gg = next(nd for nd in GEAR_GREY.node_tree.nodes if nd.type == "BSDF_PRINCIPLED")
_gg.inputs["Base Color"].default_value = (0.27, 0.28, 0.29, 1)      # medium grey (#8E9093 on screen)
_gg.inputs["Metallic"].default_value = 0.6
_gg.inputs["Roughness"].default_value = 0.42
_wheel_parts = {o.name for j in joints for o in j["obj"].children_recursive}
_gears = []
for _o in [o for o in scene.objects if o.type == "MESH" and o.name not in _wheel_parts]:
    _M = np.array(_o.matrix_world)
    _P = np.empty(len(_o.data.vertices) * 3); _o.data.vertices.foreach_get("co", _P)
    if len(_P) < 90:
        continue
    _W = (_P.reshape(-1, 3) @ _M[:3, :3].T + _M[:3, 3]) / MM
    _ext = np.ptp(_W, axis=0)
    _ax = int(np.argmin(_ext)); _pl = [i for i in range(3) if i != _ax]
    _d1, _d2 = _ext[_pl[0]], _ext[_pl[1]]
    if not (15 <= max(_d1, _d2) <= 200 and abs(_d1 - _d2) < 0.06 * max(_d1, _d2)):
        continue
    _c = (_W.max(0) + _W.min(0)) / 2
    _u, _v = _W[:, _pl[0]] - _c[_pl[0]], _W[:, _pl[1]] - _c[_pl[1]]
    _r = np.hypot(_u, _v); _a = np.arctan2(_v, _u)
    _bins = np.floor((_a + np.pi) / (2 * np.pi) * 240).astype(int) % 240
    _rmax = np.zeros(240)
    np.maximum.at(_rmax, _bins, _r)
    if (_rmax == 0).sum() > 24:
        continue
    _lo, _hi = np.percentile(_rmax[_rmax > 0], 10), _rmax.max()
    _depth = _hi - _lo
    if not (1.2 <= _depth <= 15):
        continue
    _thr = _lo + 0.6 * _depth
    _up = _rmax > _thr
    _peaks = int(np.sum(_up & ~np.roll(_up, 1)))
    if 10 <= _peaks <= 50:              # more than ~50 is ridges / facets (washers, collars, belt pulleys)
        for _slot in _o.material_slots:
            _slot.link = "OBJECT"; _slot.material = GEAR_GREY
        _gears.append([_o.name, round(float(max(_d1, _d2)), 1), _peaks])
mech["gears_grey"] = _gears
# ---------------------------------------------------------------------------- chassis motors like the slide motors
# Shreyas: the chassis (drive) motors should look like the slide motors. Their main bodies already share
# a material; the detail parts differ (e.g. the 17 mm output hubs and small pins are dark grey metallic on
# the slide motors). Each part on a chassis motor takes the material of the same-sized part on a slide
# motor (set per object). Motor axes (new frame, mm): slide motors along Y at (X 481, Z 73) and
# (X 485, Z 134); chassis motors along Y at (X 565, Z -42) and (X 743, Z -42).
SLIDE_MOTOR_LINES = [(481.0, 73.0, 200.0, 360.0), (485.0, 134.0, 265.0, 420.0)]
CHASSIS_MOTOR_LINES = [(565.0, -42.0, 140.0, 420.0), (743.0, -42.0, 140.0, 420.0)]
def _on_line(o, lx, lz, y0, y1):
    pts = [o.matrix_world @ Vector(cc) for cc in o.bound_box]
    c = Vector(((max(p.x for p in pts) + min(p.x for p in pts)) / 2, (max(p.y for p in pts) + min(p.y for p in pts)) / 2,
                (max(p.z for p in pts) + min(p.z for p in pts)) / 2)) / MM
    s = tuple(sorted(round((max(p[i] for p in pts) - min(p[i] for p in pts)) / MM * 2) / 2 for i in range(3)))
    return abs(c.x - lx) < 12 and abs(c.z - lz) < 12 and y0 <= c.y <= y1, s
_meshes = [o for o in scene.objects if o.type == "MESH"]
_slide_mat = {}
for _o in _meshes:
    for lx, lz, y0, y1 in SLIDE_MOTOR_LINES:
        ok, s = _on_line(_o, lx, lz, y0, y1)
        if ok and _o.material_slots and _o.material_slots[0].material:
            _slide_mat.setdefault(s, _o.material_slots[0].material)
_changed = 0
for _o in _meshes:
    for lx, lz, y0, y1 in CHASSIS_MOTOR_LINES:
        ok, s = _on_line(_o, lx, lz, y0, y1)
        if not ok:
            continue
        m = _slide_mat.get(s)
        if m is not None and _o.material_slots and _o.material_slots[0].material is not m:
            for _slot in _o.material_slots:
                _slot.link = "OBJECT"; _slot.material = m
            _changed += 1
mech["chassis_motor_parts_recoloured"] = _changed
# ---------------------------------------------------------------------------- chassis sprockets in line
# Shreyas: each chassis motor's sprocket should sit in the same plane as its wheel's sprocket. Slide the
# motor sprocket (and the small parts clamping it to the shaft) along the shaft (Y) until its mid-plane,
# measured from its vertices, lines up with the wheel sprocket's.
SPROCKET_PAIRS = [("Body1:458", "Body1:256"), ("Body1:688", "Body1:486"),
                  ("Body1:463", "Body1:268"), ("Body1:693", "Body1:498")]
def _ymid(n):
    W = _wverts(n)
    return (W[:, 1].max() + W[:, 1].min()) / 2, (W[:, 0].max() + W[:, 0].min()) / 2, (W[:, 2].max() + W[:, 2].min()) / 2
_spk = {}
for _mg, _wg in SPROCKET_PAIRS:
    if _mg not in scene.objects or _wg not in scene.objects:
        continue
    _my, _mx, _mz = _ymid(_mg); _wy = _ymid(_wg)[0]
    _d = _wy - _my
    if abs(_d) < 0.05:
        continue
    _movers = [_mg]
    for _o in [o for o in scene.objects if o.type == "MESH" and o.name != _mg]:
        _cy, _cx, _cz = _ymid(_o.name)
        _ext = np.ptp(_wverts(_o.name), axis=0)
        # the whole sprocket assembly: the flanges either side (to 45 mm across) and the hub / set-screw
        # pieces off the axis, within 8 mm of the sprocket along the shaft; not the motor shaft (40 mm long)
        if math.hypot(_cx - _mx, _cz - _mz) < 25 and abs(_cy - _my) <= 8 and max(_ext) <= 45 and _ext[1] < 20:
            _movers.append(_o.name)
    for _n in _movers:
        _o = scene.objects[_n]
        _o.matrix_world = Matrix.Translation(Vector((0, _d * MM, 0))) @ _o.matrix_world
    _spk[_mg] = {"moved_mm": round(float(_d), 2), "with": _movers[1:]}
bpy.context.view_layer.update()
mech["chassis_sprockets_aligned"] = _spk
# ---------------------------------------------------------------------------- right wrist servo rides the slides
# Shreyas: one servo wasn't moving with the slide system. The right wrist servo and its plate come in with
# the reused claw (Claw.obj) just outside the claw's region, so nothing claimed them and they stayed on the
# chassis. Everything still unattached within 30 mm of it (servo, plate, screws) rides the carriage.
WRIST_SERVO_R = Vector((870.0, 372.0, 76.0))            # new frame, mm
_ws = []
for _o in [o for o in scene.objects if o.type == "MESH" and o.parent is None]:
    _W = _wverts(_o.name)
    _cc = Vector(tuple((_W.max(0) + _W.min(0)) / 2))
    if (_cc - WRIST_SERVO_R).length < 30 and np.ptp(_W, axis=0).max() < 70:
        _mw = _o.matrix_world.copy(); _o.parent = extend; _o.matrix_world = _mw
        assigned.add(_o.name); _ws.append(_o.name)
bpy.context.view_layer.update()
mech["right_wrist_servo_to_carriage"] = _ws
# ---------------------------------------------------------------------------- chassis HTD belts (moving)
# Shreyas: HTD 5 mm belts (ServoCity 3412 style, 9 mm wide) on the chassis drive, and everything turning
# with the wheels: each wheel pulley (+ flanges, hub pieces) spins with its wheel; each motor pulley
# (+ flanges, hub pieces) and the motor shaft spin at the belt ratio (the motor body stays still); each
# belt is a fixed band plus separate teeth that the viewer moves round the belt's path at the pulleys'
# rim speed (a "belt" joint). Axles run along Y; belts lie in the X-Z plane at the pulleys' mid-plane.
CHASSIS_BELTS = [("Body1:458", "Body1:256"), ("Body1:688", "Body1:486"),
                 ("Body1:463", "Body1:268"), ("Body1:693", "Body1:498")]
_tooth_me = None
def _tooth_mesh():
    global _tooth_me
    if _tooth_me is None:
        import bmesh as _bmt
        bm = _bmt.new()
        # rounded HTD tooth: root 3.5 mm wide on the backing (Z 0.2), round tip 2.06 mm deep (along X =
        # tangent, Z = outward); extruded across the 9 mm width
        prof = [(-1.75, 0.25)] + [(-1.75 + 3.5 * k / 10, 0.2 - 2.26 * math.sin(math.pi * k / 10) ** 0.7) for k in range(1, 10)] + [(1.75, 0.25)]
        nP = len(prof)
        vs = [bm.verts.new((x * MM, s * 4.5 * MM, z * MM)) for s in (-1, 1) for x, z in prof]
        bm.faces.new([vs[k] for k in range(nP)][::-1]); bm.faces.new([vs[nP + k] for k in range(nP)])
        for k in range(nP):
            k2 = (k + 1) % nP
            bm.faces.new((vs[k], vs[k2], vs[nP + k2], vs[nP + k]))
        _tooth_me = bpy.data.meshes.new("htd_tooth"); bm.to_mesh(_tooth_me); bm.free()
        _tooth_me.materials.append(_belt_mat)
    return _tooth_me
def _assembly(centre_name, axis_xz, extra_long=False):
    """the pulley, its flanges and hub pieces (within 25 mm of the axis, 8 mm of the pulley along Y)"""
    my = _ymid(centre_name)[0]
    out = [centre_name]
    for o in [o for o in scene.objects if o.type == "MESH" and o.name != centre_name]:
        cy, cx, cz = _ymid(o.name)
        ext = np.ptp(_wverts(o.name), axis=0)
        if math.hypot(cx - axis_xz[0], cz - axis_xz[1]) >= 25:
            continue
        if abs(cy - my) <= 8 and max(ext) <= 45 and ext[1] < 20:
            out.append(o.name)
        elif extra_long and abs(cy - my) <= 30 and 30 <= ext[1] <= 60 and max(ext[0], ext[2]) < 12:
            out.append(o.name)                                   # the motor shaft
    return out
_belts = {}
_wjoints = [(j["obj"], j["corner"]) for j in joints]
for _k, (_mp, _wp) in enumerate(CHASSIS_BELTS):
    if _mp not in scene.objects or _wp not in scene.objects:
        continue
    _A, _Bv = _wverts(_mp), _wverts(_wp)
    def _xz_od(W):
        cx, cz = (W[:, 0].max() + W[:, 0].min()) / 2, (W[:, 2].max() + W[:, 2].min()) / 2
        return (cx, cz), max(np.ptp(W[:, 0]), np.ptp(W[:, 2]))
    (_c1, _od1), (_c2, _od2) = _xz_od(_A), _xz_od(_Bv)
    _yp = (_Bv[:, 1].max() + _Bv[:, 1].min()) / 2
    _rp1, _rp2 = (_od1 + 1.14) / 2, (_od2 + 1.14) / 2                       # HTD-5 pitch radii (mm)
    # the wheel this belt drives: the wheel joint nearest the wheel pulley (X, Y)
    _we, _corner = min(_wjoints, key=lambda wc: math.hypot(wc[0].location.x / MM - _c2[0], wc[0].location.y / MM - _yp))
    _wrad = None
    for _o in _we.children_recursive:
        if _o.type == "MESH":
            _e = np.ptp(_wverts(_o.name), axis=0)
            if max(_e) > 80:
                _wrad = max(_e) / 2
    _wrad = _wrad or 48.0
    # 1. the wheel pulley assembly spins with its wheel
    _wparts = _assembly(_wp, _c2)
    for _n in _wparts:
        if _n in assigned:
            continue
        _o = scene.objects[_n]; _mw = _o.matrix_world.copy(); _o.parent = _we; _o.matrix_world = _mw; assigned.add(_n)
    # 2. the motor pulley assembly and motor shaft spin at the belt ratio
    _mparts = [n for n in _assembly(_mp, _c1, extra_long=True) if n not in assigned]
    _mj = make_mech_joint(f"joint_motorpulley_{_corner}", (_c1[0], _yp, _c1[1]), type="spin", axis=(0, 1, 0),
                          wheel_radius=round(_wrad * MM, 4), ratio=round(_rp2 / _rp1, 4), label="Drive")
    for _n in _mparts:
        _o = scene.objects[_n]; _mw = _o.matrix_world.copy(); _o.parent = _mj; _o.matrix_world = _mw; assigned.add(_n)
    # 3. the belt: path round both pulleys on the pitch line, a fixed band, moving teeth
    _path2 = _loop(_c1, _rp1, _c2, _rp2, steps=48)
    _P3 = [np.array([p[0], _yp, p[1]]) for p in _path2]
    _seg = [np.linalg.norm(_P3[(i + 1) % len(_P3)] - _P3[i]) for i in range(len(_P3))]
    _L = float(sum(_seg)); _n_teeth = int(round(_L / 5.0))
    # band (backing outside the pitch line), static
    import bmesh as _bmb2
    _bm = _bmb2.new()
    def _ring(r1, r2):
        return [np.array([p[0], p[1]]) for p in _loop(_c1, r1, _c2, r2, steps=48)]
    # smooth on both sides (Shreyas): the band's inside rests on the pulleys' outer edge (pitch - 0.57 mm)
    _inn, _out = _ring(_rp1 - 0.55, _rp2 - 0.55), _ring(_rp1 + 1.9, _rp2 + 1.9)
    _rings = []
    for _pi, _po in zip(_inn, _out):
        _rings.append([_bm.verts.new((_pi[0] * MM, (_yp + _s * 4.5) * MM, _pi[1] * MM)) for _s in (-1, 1)] +
                      [_bm.verts.new((_po[0] * MM, (_yp + _s * 4.5) * MM, _po[1] * MM)) for _s in (1, -1)])
    for _i in range(len(_rings)):
        _r0, _r1 = _rings[_i], _rings[(_i + 1) % len(_rings)]
        for _q in range(4):
            _bm.faces.new((_r0[_q], _r0[(_q + 1) % 4], _r1[(_q + 1) % 4], _r1[_q]))
    _bme = bpy.data.meshes.new(f"htd_band_{_corner}"); _bm.to_mesh(_bme); _bm.free(); _bme.materials.append(_belt_mat)
    scene.collection.objects.link(bpy.data.objects.new(f"htd_band_{_corner}", _bme))
    # orientation: tooth X = tangent, Y = s * belt axis (+Y), Z = X x Y must point outward
    _t0 = _P3[1] - _P3[0]; _t0 /= np.linalg.norm(_t0)
    _outw = _P3[0] - np.array([_c2[0], _yp, _c2[1]]) if np.linalg.norm(_P3[0][[0, 2]] - np.array(_c2)) < np.linalg.norm(_P3[0][[0, 2]] - np.array(_c1)) else _P3[0] - np.array([_c1[0], _yp, _c1[1]])
    _flip = 1.0 if np.dot(np.cross(_t0, [0, 1.0, 0]), _outw) > 0 else -1.0
    # direction: positive wheel spin (about +Y, the viewer's convention) moves the belt along or against the path
    _iw = min(range(len(_P3)), key=lambda i: np.linalg.norm(_P3[i][[0, 2]] - np.array(_c2)) - _rp2 if True else 0)
    _iw = min(range(len(_P3)), key=lambda i: abs(np.linalg.norm(_P3[i][[0, 2]] - np.array(_c2)) - _rp2) + (0 if np.linalg.norm(_P3[i][[0, 2]] - np.array(_c2)) < np.linalg.norm(_P3[i][[0, 2]] - np.array(_c1)) else 1e6))
    _tw = _P3[(_iw + 1) % len(_P3)] - _P3[_iw]
    _rw = _P3[_iw] - np.array([_c2[0], _yp, _c2[1]])
    _dir = 1.0 if np.dot(np.cross([0, 1.0, 0], _rw), _tw) > 0 else -1.0
    _bj = make_mech_joint(f"joint_belt_{_corner}", (0, 0, 0), type="belt", axis=(0, _flip, 0),
                          path=[[round(v, 6) for v in to_gltf(tuple(p * MM))] for p in _P3],
                          length=round(_L * MM, 6), teeth=_n_teeth, dir=_dir,
                          wheel_radius=round(_wrad * MM, 4), rp=round(_rp2 * MM, 5), phase=0.0)
    _cum = np.concatenate([[0.0], np.cumsum(_seg)])
    # mesh with the pulleys: find each pulley's groove angles from its outline (24 teeth: the phase of
    # the 24th harmonic of its radius round the circle), put a belt tooth in a wheel-pulley groove, and
    # turn the motor pulley assembly (at most half a tooth) so a groove sits under a belt tooth too
    def _groove0(W, cc, N):
        u, v = W[:, 0] - cc[0], W[:, 2] - cc[1]
        r, a = np.hypot(u, v), np.arctan2(v, u)
        bins = np.floor((a + np.pi) / (2 * np.pi) * 720).astype(int) % 720
        rmax = np.zeros(720); np.maximum.at(rmax, bins, r)
        th = (np.arange(720) + 0.5) / 720 * 2 * np.pi - np.pi
        F = np.sum((rmax - rmax.mean()) * np.exp(-1j * N * th))
        return (np.angle(F) / N + np.pi / N)                       # a groove (between two crests)
    _N2, _N1 = int(round(2 * np.pi * _rp2 / 5.0)), int(round(2 * np.pi * _rp1 / 5.0))
    _g2 = _groove0(_wverts(_wp), _c2, _N2)
    # the path point on the wheel arc nearest a groove angle -> that arc length is a tooth position
    def _arc_s(cc, rp, ang):
        best = None
        for i, p in enumerate(_P3):
            if abs(math.hypot(p[0] - cc[0], p[2] - cc[1]) - rp) > 0.6:
                continue
            for kk in range(-_N2, _N2 + 1):
                d = math.atan2(p[2] - cc[1], p[0] - cc[0]) - (ang + kk * 2 * np.pi / _N2)
                d = (d + np.pi) % (2 * np.pi) - np.pi
                if best is None or abs(d) < abs(best[1]):
                    best = (i, d)
        i, d = best
        tdir = _P3[(i + 1) % len(_P3)] - _P3[i]; tdir /= np.linalg.norm(tdir)
        rvec = np.array([_P3[i][0] - cc[0], 0, _P3[i][2] - cc[1]])
        sgn = 1.0 if np.cross([0, 1.0, 0], rvec)[0] * tdir[0] + np.cross([0, 1.0, 0], rvec)[2] * tdir[2] < 0 else -1.0
        return _cum[i] - sgn * d * rp            # the groove is d behind this point (in the travel sense)
    _phase = float(_arc_s(_c2, _rp2, _g2)) % _L
    # motor pulley: rotate its assembly so its nearest groove sits under a belt tooth
    _g1 = _groove0(_wverts(_mp), _c1, _N1)
    _iq = min(range(len(_P3)), key=lambda i: abs(math.hypot(_P3[i][0] - _c1[0], _P3[i][2] - _c1[1]) - _rp1) + (0 if math.hypot(_P3[i][0] - _c1[0], _P3[i][2] - _c1[1]) < _rp1 + 0.6 else 1e6))
    _sq = _cum[_iq]; _k = round((_sq - _phase) / (_L / _n_teeth)); _st = _phase + _k * _L / _n_teeth
    _jq = int(np.searchsorted(_cum, _st % _L, side="right") - 1) % len(_P3)
    _tp = _P3[_jq]
    _at = math.atan2(_tp[2] - _c1[1], _tp[0] - _c1[0])
    _dlt = ((_at - _g1) + np.pi / _N1) % (2 * np.pi / _N1) - np.pi / _N1   # rotate the pulley by this (in-plane angle)
    _Rm = (Matrix.Translation((_c1[0] * MM, _yp * MM, _c1[1] * MM)) @ Matrix.Rotation(-_dlt, 4, "Y")
           @ Matrix.Translation((-_c1[0] * MM, -_yp * MM, -_c1[1] * MM)))
    for _n in _mparts:
        _o = scene.objects[_n]; _o.matrix_world = _Rm @ _o.matrix_world
    for _i in range(_n_teeth):
        _sarc = (_phase + _i * _L / _n_teeth) % _L
        _si = int(np.searchsorted(_cum, _sarc, side="right") - 1) % len(_P3)
        _fr = (_sarc - _cum[_si]) / max(_seg[_si], 1e-9)
        _pos = _P3[_si] + (_P3[(_si + 1) % len(_P3)] - _P3[_si]) * _fr
        _tg = _P3[(_si + 1) % len(_P3)] - _P3[_si]; _tg /= np.linalg.norm(_tg)
        _yv = np.array([0, _flip, 0.0]); _zv = np.cross(_tg, _yv)
        _Mt = Matrix(((_tg[0], _yv[0], _zv[0], _pos[0] * MM), (_tg[1], _yv[1], _zv[1], _pos[1] * MM),
                      (_tg[2], _yv[2], _zv[2], _pos[2] * MM), (0, 0, 0, 1)))
        _to = bpy.data.objects.new(f"htd_tooth_{_corner}_{_i:03d}", _tooth_mesh())
        scene.collection.objects.link(_to); _to.matrix_world = _Mt
        _to.parent = _bj; _to.matrix_parent_inverse = _bj.matrix_world.inverted(); _to.matrix_world = _Mt
    _bj["joint"] = json.dumps({**json.loads(_bj["joint"]), "phase": round(_phase * MM, 6)})
    _belts[_corner] = {"length_mm": round(_L, 1), "teeth": _n_teeth, "phase_mm": round(_phase, 2), "motor_pulley_turned_deg": round(math.degrees(_dlt), 2), "wheel_pulley_parts": len(_wparts),
                       "motor_parts": _mparts, "ratio": round(_rp2 / _rp1, 3), "dir": _dir, "flip": _flip}
bpy.context.view_layer.update()
# smooth belts: no teeth, so drop the moving teeth and their belt joints (the band stays)
for _o in [o for o in scene.objects if o.name.startswith("htd_tooth_") or o.name.startswith("joint_belt_")]:
    bpy.data.objects.remove(_o, do_unlink=True)
bpy.context.view_layer.update()
mech["chassis_belts"] = _belts
# ---------------------------------------------------------------------------- slide-pivot chain
# Shreyas: an 8 mm pitch steel chain (ServoCity 52-link loop style) on the slide pivot: from the pivot
# motor's 14T sprocket (.823) to the 42T sprocket (.711) that turns with the pivot. The motor sprocket is
# first slid along its shaft into the big sprocket's plane; when the slides pivot, the chain's links
# travel round the loop (a "belt" joint driven by the pivot angle) and the motor sprocket and its shaft
# turn 42/14 = 3x the pivot angle (a "mix" joint); the motor body stays still.
PIVOT_CHAIN = ("Body1:823", "Body1:711", 14, 42)       # drive sprocket, driven sprocket, teeth
_ds, _bs, _Nd, _Nb = PIVOT_CHAIN
if _ds in scene.objects and _bs in scene.objects:
    def _ring_plane(n):
        W = _wverts(n)
        cx, cz = (W[:, 0].max() + W[:, 0].min()) / 2, (W[:, 2].max() + W[:, 2].min()) / 2
        r = np.hypot(W[:, 0] - cx, W[:, 2] - cz)
        ring = W[r > 0.9 * r.max()]                                     # the tooth ring
        return (cx, cz), (ring[:, 1].max() + ring[:, 1].min()) / 2
    (_cd, _yd), (_cb, _yb) = _ring_plane(_ds), _ring_plane(_bs)
    # 1. slide the drive sprocket (and its hub pieces) into the big sprocket's plane
    _dparts = [n for n in _assembly(_ds, _cd) if scene.objects[n].parent is None]
    _dy = _yb - _yd
    for _n in _dparts:
        _o = scene.objects[_n]
        _o.matrix_world = Matrix.Translation(Vector((0, _dy * MM, 0))) @ _o.matrix_world
    # 2. the chain path round both pitch circles (8 mm pitch: pitch radius = 4 / sin(pi / N))
    _rpd, _rpb = 4.0 / math.sin(math.pi / _Nd), 4.0 / math.sin(math.pi / _Nb)
    _P3c = [np.array([p[0], _yb, p[1]]) for p in _loop(_cd, _rpd, _cb, _rpb, steps=60)]
    _segc = [np.linalg.norm(_P3c[(i + 1) % len(_P3c)] - _P3c[i]) for i in range(len(_P3c))]
    _Lc = float(sum(_segc)); _nl = int(round(_Lc / 8.0))
    # a chain link: two side plates either side of a roller, X = along the chain, Y = across, Z = out
    import bmesh as _bmc
    _bm = _bmc.new()
    def _box(x0, x1, y0, y1, z0, z1):
        vs = [_bm.verts.new((x * MM, y * MM, z * MM)) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
        for f_ in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
            _bm.faces.new([vs[k] for k in f_])
    _box(-5.6, 5.6, 2.9, 3.9, -3.6, 3.6); _box(-5.6, 5.6, -3.9, -2.9, -3.6, 3.6)
    _cyl = _bmc.ops.create_cone(_bm, cap_ends=True, cap_tris=False, segments=12, radius1=2.5 * MM, radius2=2.5 * MM, depth=5.8 * MM)
    _bmc.ops.rotate(_bm, verts=_cyl["verts"], cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(90), 3, "X"))
    _link_me = bpy.data.meshes.new("chain_link"); _bm.to_mesh(_link_me); _bm.free()
    _chain_mat = bpy.data.materials.new("Chain_Steel"); _chain_mat.use_nodes = True
    _cb_ = next(nd for nd in _chain_mat.node_tree.nodes if nd.type == "BSDF_PRINCIPLED")
    _cb_.inputs["Base Color"].default_value = (0.18, 0.185, 0.19, 1); _cb_.inputs["Metallic"].default_value = 0.85
    _cb_.inputs["Roughness"].default_value = 0.4
    _link_me.materials.append(_chain_mat)
    # orientation (Z outward) and running direction (positive pivot turns the big sprocket about the pivot axis)
    _t0 = _P3c[1] - _P3c[0]; _t0 /= np.linalg.norm(_t0)
    _near_b = np.linalg.norm(_P3c[0][[0, 2]] - np.array(_cb)) < np.linalg.norm(_P3c[0][[0, 2]] - np.array(_cd))
    _outw = _P3c[0] - np.array([(_cb if _near_b else _cd)[0], _yb, (_cb if _near_b else _cd)[1]])
    _flipc = 1.0 if np.dot(np.cross(_t0, [0, 1.0, 0]), _outw) > 0 else -1.0
    _pj = scene.objects.get("joint_pivot")
    _kax = json.loads(_pj["joint"])["axis"] if _pj is not None else [0, 0, 1]
    _k = np.array([_kax[0], -_kax[2], _kax[1]])                      # glTF -> Blender
    _ib = min(range(len(_P3c)), key=lambda i: abs(np.linalg.norm(_P3c[i][[0, 2]] - np.array(_cb)) - _rpb)
              + (0 if np.linalg.norm(_P3c[i][[0, 2]] - np.array(_cb)) < np.linalg.norm(_P3c[i][[0, 2]] - np.array(_cd)) else 1e6))
    _tb = _P3c[(_ib + 1) % len(_P3c)] - _P3c[_ib]
    _rb = _P3c[_ib] - np.array([_cb[0], _yb, _cb[1]])
    _dirc = 1.0 if np.dot(np.cross(_k, _rb), _tb) > 0 else -1.0
    _cj = make_mech_joint("joint_chain_pivot", (0, 0, 0), type="belt", axis=(0, _flipc, 0),
                          path=[[round(v, 6) for v in to_gltf(tuple(p * MM))] for p in _P3c],
                          length=round(_Lc * MM, 6), teeth=_nl, dir=_dirc, rp=round(_rpb * MM, 5),
                          driver="joint_pivot", phase=0.0)
    _cumc = np.concatenate([[0.0], np.cumsum(_segc)])
    for _i in range(_nl):
        _sarc = _i * _Lc / _nl
        _si = int(np.searchsorted(_cumc, _sarc, side="right") - 1) % len(_P3c)
        _fr = (_sarc - _cumc[_si]) / max(_segc[_si], 1e-9)
        _pos = _P3c[_si] + (_P3c[(_si + 1) % len(_P3c)] - _P3c[_si]) * _fr
        _tg = _P3c[(_si + 1) % len(_P3c)] - _P3c[_si]; _tg /= np.linalg.norm(_tg)
        _yv = np.array([0, _flipc, 0.0]); _zv = np.cross(_tg, _yv)
        _Mt = Matrix(((_tg[0], _yv[0], _zv[0], _pos[0] * MM), (_tg[1], _yv[1], _zv[1], _pos[1] * MM),
                      (_tg[2], _yv[2], _zv[2], _pos[2] * MM), (0, 0, 0, 1)))
        _lo = bpy.data.objects.new(f"chain_link_{_i:03d}", _link_me)
        scene.collection.objects.link(_lo); _lo.matrix_world = _Mt
        _lo.parent = _cj; _lo.matrix_parent_inverse = _cj.matrix_world.inverted(); _lo.matrix_world = _Mt
    # 3. the drive sprocket and the motor's output shaft turn 3x the pivot, same direction (chain drive)
    _sparts = [n for n in _assembly(_ds, _cd, extra_long=True) if scene.objects[n].parent is None]
    _sj = make_mech_joint("joint_pivot_motor_sprocket", (_cd[0], _yb, _cd[1]), type="mix",
                          axis=tuple(float(v) for v in _k), terms={"joint_pivot": round(float(_rpb / _rpd), 4)})
    for _n in _sparts:
        _o = scene.objects[_n]; _mw = _o.matrix_world.copy(); _o.parent = _sj; _o.matrix_world = _mw; assigned.add(_n)
    _cdist = math.dist(_cd, _cb)
    mech["pivot_chain"] = {"links": _nl, "length_mm": round(_Lc, 1), "centre_distance_mm": round(_cdist, 1),
                           "drive_sprocket_moved_mm": round(float(_dy), 2), "ratio": round(_rpb / _rpd, 3),
                           "dir": _dirc, "turning_parts": _sparts}
# ---------------------------------------------------------------------------- slide motor belt
# Shreyas: the belt from the upper slide-base motor's pulley (.818, 24T HTD, between flanges .819/.820)
# to the pulley on the pivot axle (Body2:59). Smooth on both sides like the chassis belts, resting on
# both pulleys, in the motor pulley's plane (centred between its flanges).
SLIDE_MOTOR_BELT = ("Body1:818", "Body2:59", ("Body1:819", "Body1:820"))
_mp2, _ap2, _fl2 = SLIDE_MOTOR_BELT
if _mp2 in scene.objects and _ap2 in scene.objects:
    def _xz_dia(n):
        W = _wverts(n)
        return ((W[:, 0].max() + W[:, 0].min()) / 2, (W[:, 2].max() + W[:, 2].min()) / 2), max(np.ptp(W[:, 0]), np.ptp(W[:, 2]))
    (_c1b, _od1b), (_c2b, _od2b) = _xz_dia(_mp2), _xz_dia(_ap2)
    _fys = [_ymid(n)[0] for n in _fl2 if n in scene.objects]
    _ypb = sum(_fys) / len(_fys) if len(_fys) == 2 else _ymid(_mp2)[0]
    _r1b, _r2b = (_od1b + 1.14) / 2, (_od2b + 1.14) / 2                 # HTD-5 pitch radii
    import bmesh as _bms
    _bm = _bms.new()
    _inn = [np.array(p) for p in _loop(_c1b, _r1b - 0.55, _c2b, _r2b - 0.55, steps=60)]
    _out = [np.array(p) for p in _loop(_c1b, _r1b + 1.9, _c2b, _r2b + 1.9, steps=60)]
    _rings = []
    for _pi, _po in zip(_inn, _out):
        _rings.append([_bm.verts.new((_pi[0] * MM, (_ypb + _s * 4.5) * MM, _pi[1] * MM)) for _s in (-1, 1)] +
                      [_bm.verts.new((_po[0] * MM, (_ypb + _s * 4.5) * MM, _po[1] * MM)) for _s in (1, -1)])
    for _i in range(len(_rings)):
        _r0, _r1 = _rings[_i], _rings[(_i + 1) % len(_rings)]
        for _q in range(4):
            _bm.faces.new((_r0[_q], _r0[(_q + 1) % 4], _r1[(_q + 1) % 4], _r1[_q]))
    _bme = bpy.data.meshes.new("htd_band_slide_motor"); _bm.to_mesh(_bme); _bm.free(); _bme.materials.append(_belt_mat)
    scene.collection.objects.link(bpy.data.objects.new("htd_band_slide_motor", _bme))
    _P2 = _loop(_c1b, _r1b, _c2b, _r2b, steps=60)
    _Lb = sum(math.dist(_P2[i], _P2[(i + 1) % len(_P2)]) for i in range(len(_P2)))
    mech["slide_motor_belt"] = {"length_mm": round(_Lb, 1), "teeth_equiv": round(_Lb / 5, 1),
                                "centre_distance_mm": round(math.dist(_c1b, _c2b), 1),
                                "pulley_od_mm": [round(float(_od1b), 1), round(float(_od2b), 1)], "plane_y": round(float(_ypb), 1)}
# ---------------------------------------------------------------------------- slide extension belt (cascade rigging)
# Shreyas's drawing: one continuous belt from the red pulley on the pivot axle (Body2:59) over the base
# idler, out to the far idler, then zig-zagging base <-> far over each stage's pulleys, to the carriage's
# anchor pins and back along the bottom round the red pulley. The viewer rebuilds it every frame from
# where its pulleys are (a "cable" joint: each stop = position, radius, wrap sense, the part it rides on),
# so it follows the stages as they extend and the slides as they pivot. Wrap sense in the X-Z plane
# (X = out along the slides, Z = up): +1 counter-clockwise, -1 clockwise.
SLIDE_RIGGING = [
    # (parts whose centre is the stop,   radius mm, sense, rides on)
    # one cut belt: it starts on one carriage anchor pin and ends on the other (Shreyas)
    (("Body1:948",),                       3.8, +1, "joint_rail_Body1:966"),       # belt end: carriage pin (base side)
    (("Body2:59",),                       20.0, -1, "joint_pivot"),               # red pulley (pivot axle)
    (("Body1:970", "Body1:972"),           5.25, -1, "joint_pivot"),               # base idler, top
    (("Body1:977", "Body1:979"),           5.25, -1, "joint_pivot"),               # far idler, top
    (("Body1:926", "Body1:928"),           5.25, +1, "joint_rail_Body1:952"),      # stage 1, base end
    (("Body1:940", "Body1:942"),           5.25, -1, "joint_rail_Body1:959"),      # stage 1, far end
    (("Body1:919", "Body1:921"),           5.25, +1, "joint_rail_Body1:958"),      # stage 2, base end
    (("Body1:933", "Body1:935"),           5.25, -1, "joint_rail_Body1:965"),      # stage 2, far end
    (("Body1:946",),                       3.8, +1, "joint_rail_Body1:966"),       # belt end: carriage pin (far side)
]
_stops, _ok = [], True
_ybelt = None
_pair_mids = []
for _parts, _rad, _sense, _node in SLIDE_RIGGING:
    _have = [p for p in _parts if p in scene.objects]
    if not _have or _node not in scene.objects:
        _ok = False; break
    _W = np.vstack([_wverts(p) for p in _have])
    _cx, _cz = (_W[:, 0].max() + _W[:, 0].min()) / 2, (_W[:, 2].max() + _W[:, 2].min()) / 2
    if len(_have) == 2:
        _pair_mids.append((_W[:, 1].max() + _W[:, 1].min()) / 2)         # each bearing pair's mid-plane
    _stops.append([_cx, _cz, _rad, _sense, _node])
if _ok:
    # the plane most of the pulleys share (the new top idler sits ~7 mm further over)
    _ybelt = float(np.median(_pair_mids)) if _pair_mids else 278.8
    # glTF node names lose ':' and '.' (three.js sanitises them); the viewer sanitises too
    make_mech_joint("joint_cable_slides", (0, 0, 0), type="cable", axis=(0, -1, 0), width=0.008, thickness=0.0016, closed=False,
                    stops=[{"node": n, "p": [round(v, 6) for v in to_gltf((x * MM, _ybelt * MM, z * MM))],
                             "r": round(r * MM, 6), "s": s} for x, z, r, s, n in _stops])
    # a joint with nothing under it is pruned by the Draco/optimize step, so give it a 0.2 mm triangle
    # hidden inside the red pulley's hub
    _cj = scene.objects["joint_cable_slides"]
    _kme = bpy.data.meshes.new("cable_keep")
    _sx0, _sz0 = _stops[1][0], _stops[1][1]
    _kme.from_pydata([((_sx0 + dx) * MM, _ybelt * MM, (_sz0 + dz) * MM) for dx, dz in ((0, 0), (0.2, 0), (0, 0.2))], [], [(0, 1, 2)])
    _kob = bpy.data.objects.new("cable_keep", _kme); scene.collection.objects.link(_kob)
    _kob.parent = _cj; _kob.matrix_parent_inverse = _cj.matrix_world.inverted()
    # the red pulley turns as the belt winds: extension (m) / its radius; the slide motor's pulley and
    # shaft follow through the motor belt (ratio = axle pulley / motor pulley pitch radius)
    _spool = scene.objects["Body2:59"]
    _sx, _sz = _stops[1][0], _stops[1][1]
    _rad_m = _stops[1][2] * MM
    # the red pulley runs on bearings on the pivot axle, so pivoting doesn't turn it (Shreyas): its spin joint
    # sits on the chassis, on the pivot axis, and only the extension turns it
    _sj = make_mech_joint("joint_slide_spool", (_sx, _ybelt, _sz), type="mix",
                          axis=(0, 1, 0), terms={"joint_extend": round(-math.degrees(1.0) / _rad_m, 3)})
    _mw = _spool.matrix_world.copy(); _spool.parent = _sj; _spool.matrix_world = _mw
    # bearing .878 (motor end of the red pulley) is fixed, and so are both rings of parts on its faces
    _fixed_ring = []
    for _o in [o for o in scene.objects if o.type == "MESH" and o.parent is not None and o.parent.name == "joint_pivot"]:
        _W = _wverts(_o.name)
        _cc = (_W.max(0) + _W.min(0)) / 2
        if 13.0 < math.hypot(_cc[0] - _sx, _cc[2] - _sz) < 14.5 and 242.5 < _cc[1] < 245.5 and np.ptp(_W, axis=0).max() < 9:
            _mw = _o.matrix_world.copy(); _o.parent = None; _o.matrix_world = _mw; _fixed_ring.append(_o.name)
    _mot = {}
    _smb = mech.get("slide_motor_belt")
    if _smb and "Body1:818" in scene.objects:
        _c1m = (_wverts("Body1:818")[:, 0].max() + _wverts("Body1:818")[:, 0].min()) / 2, (_wverts("Body1:818")[:, 2].max() + _wverts("Body1:818")[:, 2].min()) / 2
        _od1m, _od2m = _smb["pulley_od_mm"]
        _ratio = (_od2m + 1.14) / (_od1m + 1.14)
        _mparts2 = [n for n in _assembly("Body1:818", _c1m, extra_long=True) if scene.objects[n].parent is None]
        _mj2 = make_mech_joint("joint_slide_motor_pulley", (_c1m[0], _ybelt, _c1m[1]), type="mix", axis=(0, 1, 0),
                               terms={"joint_extend": round(-math.degrees(1.0) / _rad_m * _ratio, 3)})
        for _n in _mparts2:
            _o = scene.objects[_n]; _mw = _o.matrix_world.copy(); _o.parent = _mj2; _o.matrix_world = _mw; assigned.add(_n)
        _mot = {"motor_parts": _mparts2, "ratio": round(_ratio, 3)}
    mech["bearing_878_ring_fixed"] = _fixed_ring
    mech["slide_rigging"] = {"stops": [[round(x, 1), round(z, 1), r, s, n] for x, z, r, s, n in _stops],
                             "plane_y": round(float(_ybelt), 1), "spool_deg_per_m": round(math.degrees(1.0) / _rad_m, 1), **_mot}
else:
    mech["slide_rigging"] = "missing parts"
# back to the new frame for the rest of rig_wheels.py
info, centre = _info_new, _centre_new
report["mechanisms"] = mech
