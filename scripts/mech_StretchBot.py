"""StretchBot mechanisms, run inside scripts/rig_wheels.py (before the parts are merged).

Units are mm in Blender's frame (before the robot is turned to face +X).
From the docs, the linkage CAD and measurements:
  - horizontal extension: two SAR330 slides per side in cascade (like MantisBot),
    pushed by a slider-crank on each side: the rear link is driven by a goBILDA
    5-turn torque servo at its lower end, the front link connects the apex to the
    slide carriage. The links' angles are solved from the carriage position.
  - groups are built from what is actually attached (parts that touch, 0.6 mm)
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

def attach_parts(names, joint, label):
    objs = [scene.objects[n] for n in names if n in scene.objects and n not in assigned]
    assigned.update(o.name for o in objs)
    if not objs:
        return 0
    select_only(objs)
    bpy.ops.object.join()
    piece = bpy.context.view_layer.objects.active
    piece.name = label
    mw = piece.matrix_world.copy()
    piece.parent = joint
    piece.matrix_world = mw
    return len(objs)

_bvh = {}
def bvh_of(n):
    if n not in _bvh:
        o = scene.objects[n]
        _bvh[n] = BVHTree.FromPolygons([o.matrix_world @ v.co for v in o.data.vertices],
                                       [tuple(p.vertices) for p in o.data.polygons])
    return _bvh[n]

def touches(a, b, gap_mm=0.6):
    (amn, amx), (bmn, bmx) = info[a], info[b]
    if any(amn[i] - gap_mm > bmx[i] or bmn[i] - gap_mm > amx[i] for i in range(3)):
        return False
    if bvh_of(a).overlap(bvh_of(b)):
        return True
    # check both ways: a simple box has only a few corner vertices, which can all be far from
    # the other part even when its face sits right against that part's vertices
    for x, y in ((a, b), (b, a)):
        vs = scene.objects[y].data.vertices
        mw = scene.objects[y].matrix_world
        for k in range(0, len(vs), max(1, len(vs) // 300)):
            hit = bvh_of(x).find_nearest(mw @ vs[k].co)
            if hit[0] is not None and hit[3] * 1000 <= gap_mm:
                return True
    return False

mech = {}
P = "BlackBox."

# ---- slides: two SAR330 per side in cascade; the one against the chassis is fixed.
#      Members ordered outer, intermediate, inner (same fractions as MantisBot's chain).
FRACTION = {
    P + "108": 0, P + "110": 1 / 4, P + "109": 2 / 4,       # right slide 1
    P + "827": 2 / 4, P + "829": 3 / 4, P + "828": 1,       # right slide 2
    P + "610": 0, P + "611": 1 / 4, P + "609": 2 / 4,       # left slide 1
    P + "721": 2 / 4, P + "722": 3 / 4, P + "720": 1,       # left slide 2
}
SLIDE_DIR = Vector((0, 1, 0))
LINKS = {"rear_l": P + "837", "rear_r": P + "830", "front_l": P + "838", "front_r": P + "834"}
link_names = set(LINKS.values())

# slide hardware: small parts touching exactly one slide member ride with it
members = dict(FRACTION)
slide_zone = [n for n in info if n not in assigned and n not in members and n not in link_names
              and max(size[n]) < 60 and 120 < centre[n].z < 145 and -150 < centre[n].y < 175
              and (-105 < centre[n].x < -55 or 205 < centre[n].x < 255)]
for n in slide_zone:
    hit = [m for m in FRACTION if touches(m, n)]
    if len({FRACTION[m] for m in hit}) == 1:
        members[n] = FRACTION[hit[0]]

# ---- carriage + claw arm + claw: everything attached to the last inner members
inner_last = [P + "828", P + "720"]
# only slide members that move at other fractions block the growth (the links are their own
# joints: the bracket the front link pins to still rides with the carriage)
not_carriage = {m for m, f in FRACTION.items() if f != 1}
carriage = set(inner_last)
cand = [n for n in info if n not in assigned and n not in members and n not in link_names
        and max(size[n]) < 250 and centre[n].y > -60 and 40 < centre[n].z < 260]
grew = True
while grew:
    grew = False
    for n in cand:
        if n in carriage:
            continue
        if any(touches(m, n) for m in not_carriage):
            continue                                       # also touches something that doesn't ride along
        if any(touches(g, n) for g in carriage):
            carriage.add(n)
            grew = True
for n in carriage:
    members[n] = 1
mech["carriage_parts"] = len(carriage)

# the front links' carriage pin standoffs ride with the carriage
for n in (P + "831", P + "833"):
    members[n] = 1
    carriage.add(n)

# ---- left/right check: the two slide sides mirror across X = 73.8 mm (midpoint of both the
#      outer and the inner slide members). A side part whose mirror twin rides the slides gets
#      the same motion (a small modelling gap at a joint can hide it from the touch search).
MIRROR_X = 73.8
mirror_added = []
for _pass in range(3):
    added = False
    for n, f in list(members.items()):
        if n not in info or abs(centre[n].x - MIRROR_X) < 100:
            continue
        target = Vector((2 * MIRROR_X - centre[n].x, centre[n].y, centre[n].z))
        for m in info:
            if m in members or m in assigned or m in link_names:
                continue
            if abs(centre[m].x - target.x) > 3 or abs(centre[m].y - target.y) > 3 or abs(centre[m].z - target.z) > 3:
                continue
            if all(abs(size[m][i] - size[n][i]) < 1.5 for i in range(3)):
                members[m] = f
                if f == 1:
                    carriage.add(m)
                mirror_added.append(m)
                added = True
    if not added:
        break
mech["mirror_added"] = sorted(mirror_added)
# ---- claw lift arm: servos on the carriage swing the claw and its two black bars up to
#      hand the cone to the depositor. Pivot axis along X through (Y 94.9, Z 129.75).
#      Like Shreybot's box servo, the horns turn with the arm; the disc, screw, washers,
#      bearing blocks and their screws on the axis stay on the carriage.
LIFT_PIVOT = Vector((0.0, 94.9, 129.75))
HORNS = {P + "881", P + "851"}
LIFT_STATIC = {P + n for n in ("877", "880", "878", "879", "847", "850", "848", "849",
                               "884", "876", "846", "854", "891", "892", "893", "894",
                               "861", "862", "863", "864")}
arm = {P + "907", P + "908"} | HORNS
# search every part in the arm's zone that isn't fixed elsewhere (the claw base, its servo and
# bearing blocks weren't all reached by the carriage search), grown from the bars by touch
arm_zone = [n for n in info if n not in assigned and n not in LIFT_STATIC and n not in FRACTION
            and n not in link_names and members.get(n, 1) == 1 and centre[n].y >= 85
            and 0 < centre[n].x < 150 and 40 < centre[n].z < 260 and max(size[n]) < 250]
grew = True
while grew:
    grew = False
    for n in arm_zone:
        if n in arm:
            continue
        if any(touches(g, n, 1.0) for g in arm):
            arm.add(n)
            grew = True

# ---- claw jaws: one 39.7 mm gear each (1:1, so they turn opposite ways), vertical axes
JAWS = {"l": ([P + "924", P + "926", P + "921", P + "919"], (54.7, 326.6)),
        "r": ([P + "923", P + "927", P + "931", P + "934", P + "935"], (96.3, 326.2))}
jaw_sets = {}
for side, (names, xy) in JAWS.items():
    s = set(names)
    for n in arm:                                       # screws holding the jaw to its gear
        if n not in s and max(size[n]) < 15 and touches(names[0], n):
            s.add(n)
    jaw_sets[side] = (s, xy)
# open = the direction that moves the jaws apart
def jaw_open_sign(side):
    (s, (px, py)), (s2, _) = jaw_sets[side], jaw_sets["r" if side == "l" else "l"]
    c, c2 = centre[JAWS[side][0][0]], centre[JAWS["r" if side == "l" else "l"][0][0]]
    best = None
    for sg in (1, -1):
        a = math.radians(10 * sg)
        dx, dy = c.x - px, c.y - py
        rx, ry = px + dx * math.cos(a) - dy * math.sin(a), py + dx * math.sin(a) + dy * math.cos(a)
        d = math.hypot(rx - c2.x, ry - c2.y)
        if best is None or d > best[0]:
            best = (d, sg)
    return best[1]
mech["jaw_open_sign"] = {k: jaw_open_sign(k) for k in JAWS}
jaw_all = set().union(*(s for s, _ in jaw_sets.values()))
arm -= jaw_all
for n in arm | jaw_all:
    carriage.discard(n)
    members.pop(n, None)
mech["lift_arm_parts"] = len(arm)

# ---- depositor: two Misumi SAR340 slides (400 mm rail, 445 mm stroke) in cascade, the
#      member against the mount fixed; the ring depositor and aligner ride the last inner rail
SAR340_STROKE_MM = 445
DEP_TRAVEL_MM = 2 * SAR340_STROKE_MM
# .1345 / .1346: the blocks joining slide 1's inner rail to slide 2's outer rail (move at 1/2)
DEP_FRAC = {P + "1345": 2 / 4, P + "1346": 2 / 4,
            P + "1341": 0, P + "1342": 1 / 4, P + "1340": 2 / 4,
            P + "1496": 2 / 4, P + "1497": 3 / 4, P + "1495": 1}
_o = scene.objects[P + "1495"]
_v = np.array([tuple(_o.matrix_world @ vv.co) for vv in _o.data.vertices]) / MM
_d = np.linalg.svd(_v - _v.mean(0), full_matrices=False)[2][0]
DEP_DIR = Vector(tuple(_d)).normalized()
if DEP_DIR.z < 0:
    DEP_DIR = -DEP_DIR
mech["depositor_slide_tilt_deg"] = round(math.degrees(math.acos(min(1.0, DEP_DIR.z))), 1)
dep_members = dict(DEP_FRAC)
taken_now = set(members) | arm | jaw_all | link_names | set(DEP_FRAC)
dep_zone = [n for n in info if n not in assigned and n not in taken_now and max(size[n]) < 300
            and (centre[n] - centre[P + "1495"]).length < 420]
for n in dep_zone:                                      # slide hardware rides its member
    if max(size[n]) < 60:
        hit = [m for m in DEP_FRAC if touches(m, n)]
        if len({DEP_FRAC[m] for m in hit}) == 1:
            dep_members[n] = DEP_FRAC[hit[0]]
dep_block = {m for m, f in DEP_FRAC.items() if f != 1}
dep_carriage = {P + "1495"}
grew = True
while grew:
    grew = False
    for n in dep_zone:
        if n in dep_carriage or n in dep_members:
            continue
        if any(touches(m, n) for m in dep_block):
            continue
        # 1.0 mm here: the depositor's mounting plate (.960) sits 0.65 mm off the inner rail
        if any(touches(g, n, 1.0) for g in dep_carriage):
            dep_carriage.add(n)
            grew = True
for n in dep_carriage:
    dep_members[n] = 1
mech["depositor_carriage_parts"] = len(dep_carriage)

# ---- depositor rotation: a servo on the top slide turns the ring about its output axis
#      (along X through the horn). The horn, the bracket and the ring turn; the servo body
#      and its mounting plate stay on the slide. Grown from those three by touch.
DEP_SERVO_STATIC = {P + "967", P + "960"}
# the aligner (block, bracket and plate) is attached only to the top slide, as Shreyas
# confirmed; it sits within 1 mm of the ring bracket in the CAD but does not turn with it
ALIGNER = {P + "993", P + "994", P + "995"}
for n in ALIGNER:
    dep_carriage.add(n)
    dep_members[n] = 1
DEP_AXIS_PT = (centre[P + "961"].x, centre[P + "961"].y, centre[P + "961"].z)
dep_rot = {P + "961", P + "968", P + "969"}
grew = True
while grew:
    grew = False
    for n in list(dep_carriage) + dep_zone:
        if n in dep_rot or n in DEP_SERVO_STATIC or n in ALIGNER or n in DEP_FRAC or dep_members.get(n, 1) != 1:
            continue
        if any(touches(g, n, 1.0) for g in dep_rot):
            dep_rot.add(n)
            grew = True
for n in dep_rot:
    dep_carriage.discard(n)
    dep_members.pop(n, None)
mech["depositor_carriage_list"] = sorted(dep_carriage)
mech["depositor_rotate_list"] = sorted(dep_rot)

# ---- slider-crank geometry, per side (Y-Z plane, rotation about X)
def link_pivots(n):
    o = scene.objects[n]
    v = np.array([tuple(o.matrix_world @ p.co) for p in o.data.vertices]) / MM
    c = v.mean(0)
    _, _, vt = np.linalg.svd(v - c, full_matrices=False)
    t, w = (v - c) @ vt[0], (v - c) @ vt[1]
    half = 20.05     # hole centres are 20 mm in from each end (measured from the crank servo axis)
    return c + vt[0] * (t.min() + half), c + vt[0] * (t.max() - half)

def solve_apex(Pp, C, L1, L2, prev):
    d = np.linalg.norm(C - Pp)
    if d > L1 + L2 or d < abs(L1 - L2):
        return None
    a = (L1 * L1 - L2 * L2 + d * d) / (2 * d)
    h = math.sqrt(max(L1 * L1 - a * a, 0))
    base = Pp + a * (C - Pp) / d
    perp = np.array([-(C - Pp)[1], (C - Pp)[0]]) / d
    s1, s2 = base + h * perp, base - h * perp
    return s1 if np.linalg.norm(s1 - prev) < np.linalg.norm(s2 - prev) else s2

sides = {}
for side in ("l", "r"):
    r1, r2 = link_pivots(LINKS["rear_" + side])
    f1, f2 = link_pivots(LINKS["front_" + side])
    crank_pivot = r1 if r1[2] < r2[2] else r2           # rear link's low end (servo)
    rear_top = r2 if r1[2] < r2[2] else r1
    pin = f1 if f1[2] < f2[2] else f2                   # front link's low end (carriage)
    front_top = f2 if f1[2] < f2[2] else f1
    apex = (rear_top + front_top) / 2
    sides[side] = dict(Pv=crank_pivot, A=apex, C=pin, Xr=crank_pivot[0], Xf=pin[0])

def yz(p):
    return np.array([p[1], p[2]])

# extension range: until the links are nearly straight (toggle), within the slides' 690 mm
SLIDE_TRAVEL_MAX = 2 * 345
tables = {}
s_max = SLIDE_TRAVEL_MAX
for side, g in sides.items():
    Pp, A0, C0 = yz(g["Pv"]), yz(g["A"]), yz(g["C"])
    L1, L2 = np.linalg.norm(A0 - Pp), np.linalg.norm(A0 - C0)
    th0 = math.atan2(*(A0 - Pp)[::-1]); ps0 = math.atan2(*(A0 - C0)[::-1])
    rows, prev, s = [], A0, 0.0
    while s <= SLIDE_TRAVEL_MAX:
        C = C0 + np.array([1.0, 0.0]) * s
        A = solve_apex(Pp, C, L1, L2, prev)
        if A is None:
            break
        inner = math.degrees(math.acos(np.clip(np.dot(Pp - A, C - A) / (L1 * L2), -1, 1)))
        if inner > 170:                                  # stop short of the toggle point
            break
        th = math.atan2(*(A - Pp)[::-1]); ps = math.atan2(*(A - C)[::-1])
        rows.append((s, math.degrees(th - th0), math.degrees((ps - ps0) - (th - th0))))
        prev, s = A, s + 1.0
    tables[side] = rows
    s_max = min(s_max, rows[-1][0])
    g.update(L1=round(float(L1), 1), L2=round(float(L2), 1))
mech["extension_max_mm"] = s_max
mech["links_mm"] = {k: (v["L1"], v["L2"]) for k, v in sides.items()}

# ---- claw lift range: at several extensions, swing the arm and claw up until they would
#      touch another part (chassis, depositor at rest, slides and carriage at their own
#      positions). Parts the arm is mounted against are skipped.
def proxy_arrays(names, max_tris=1200):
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

lift_moving = sorted(arm | jaw_all)
mv_V, mv_F = proxy_arrays(lift_moving)
ob_groups = {}
for n in info:
    if n in arm or n in jaw_all or n in link_names or n not in scene.objects or max(size[n]) > 600:
        continue
    if (Vector((75, 94.9, 129.75)) - centre[n]).length > 650:
        continue
    if any(touches(g, n, 1.0) for g in lift_moving):
        continue                                        # what the arm is mounted against
    ob_groups.setdefault(round(members.get(n, 0.0), 4), []).append(n)
ob_arrays = {f: proxy_arrays(ns) for f, ns in ob_groups.items()}
PIV = np.array((0.0, 94.9, 129.75))
SDIR = np.array(tuple(SLIDE_DIR))

def lift_hits(t_mm, deg):
    moved = rotate_pts(mv_V + SDIR * t_mm, PIV + SDIR * t_mm, (1, 0, 0), deg)
    bb = BVHTree.FromPolygons(moved.tolist(), mv_F.tolist())
    for f, (Vo, Fo) in ob_arrays.items():
        if len(Fo) and bb.overlap(BVHTree.FromPolygons((Vo + SDIR * (f * t_mm)).tolist(), Fo.tolist())):
            return True
    return False

LIFT_MAX_DEG = 180
LIFT_LIMITS = []
for s in np.linspace(0, 1, 6):
    t = float(s * s_max)
    ang = 0.0
    while ang + 3 <= LIFT_MAX_DEG and not lift_hits(t, ang + 3):
        ang += 3
    if ang + 3 <= LIFT_MAX_DEG:
        while ang + 0.5 <= LIFT_MAX_DEG and not lift_hits(t, ang + 0.5):
            ang += 0.5
    else:
        ang = float(LIFT_MAX_DEG)
    LIFT_LIMITS.append([round(t * MM, 4), round(ang, 1)])
mech["lift_limit_by_extension"] = LIFT_LIMITS

# ---- depositor rotation range, both ways, at several depositor heights
rot_V, rot_F = proxy_arrays(sorted(dep_rot))
DDIR = np.array(tuple(DEP_DIR))
rot_groups = {}
for n in info:
    if n in dep_rot or n not in scene.objects or max(size[n]) > 600:
        continue
    if (Vector(DEP_AXIS_PT) - centre[n]).length > 550:
        continue
    if any(touches(g, n, 1.0) for g in dep_rot):
        continue                                        # what the ring is mounted against
    f = dep_members.get(n, 0.0) if n in dep_members else 0.0
    rot_groups.setdefault(round(f, 4), []).append(n)
rot_arrays = {f: proxy_arrays(ns) for f, ns in rot_groups.items()}
RPIV = np.array(DEP_AXIS_PT)

def rot_hits(t_mm, deg):
    moved = rotate_pts(rot_V + DDIR * t_mm, RPIV + DDIR * t_mm, (1, 0, 0), deg)
    bb = BVHTree.FromPolygons(moved.tolist(), rot_F.tolist())
    for f, (Vo, Fo) in rot_arrays.items():
        if len(Fo) and bb.overlap(BVHTree.FromPolygons((Vo + DDIR * (f * t_mm)).tolist(), Fo.tolist())):
            return True
    return False

def sweep(t, sign, limit=180):
    ang = 0.0
    while ang + 3 <= limit and not rot_hits(t, sign * (ang + 3)):
        ang += 3
    if ang + 3 <= limit:
        while ang + 0.5 <= limit and not rot_hits(t, sign * (ang + 0.5)):
            ang += 0.5
    else:
        ang = float(limit)
    return ang

ROT_MAX, ROT_MIN = [], []
for s in np.linspace(0, 1, 6):
    t = float(s * DEP_TRAVEL_MM)
    ROT_MAX.append([round(t * MM, 4), round(sweep(t, 1), 1)])
    ROT_MIN.append([round(t * MM, 4), 0.0])           # range set by Shreyas: 0 to +180 deg (never below 0)
mech["depositor_rotate_max_by_height"] = ROT_MAX
mech["depositor_rotate_min_by_height"] = ROT_MIN
def sample(rows, col):
    pts = [r for r in rows if r[0] <= s_max]
    step = max(1, len(pts) // 24)
    out = [[round(r[0] * MM, 4), round(r[col], 2)] for r in pts[::step]]
    if out[-1][0] < round(pts[-1][0] * MM, 4):
        out.append([round(pts[-1][0] * MM, 4), round(pts[-1][col], 2)])
    return out

# ---- joints
base_pt = centre[P + "108"]
extend = make_mech_joint("joint_extend", tuple(base_pt), type="translate", axis=tuple(SLIDE_DIR),
                         min=0, max=round(s_max * MM, 4), unit="m", label="Extension")
lift = make_mech_joint("joint_lift", (75.0, 94.9, 129.75), parent=extend, type="rotate", axis=(1, 0, 0),
                       min=0, max=max(a for _, a in LIFT_LIMITS), unit="deg", label="Claw lift",
                       limit_by={"driver": "joint_extend", "points": LIFT_LIMITS})
for side, (s, (px, py)) in jaw_sets.items():
    gear_z = centre[JAWS[side][0][1]].z
    j = make_mech_joint(f"joint_jaw_{side}", (px, py, gear_z), parent=lift, type="rotate",
                        axis=(0, 0, mech["jaw_open_sign"][side]), min=0, max=22.5, unit="deg",
                        group="grip", label="Claw")
    mech[f"jaw_{side}_parts"] = attach_parts(sorted(s), j, f"claw_jaw_{side}")
mech["lift_attached"] = attach_parts(sorted(arm), lift, "claw_lift_arm")
# the angle brackets the front links pin to (.1075 left, .1073 right) ride with the carriage, with the
# small parts bolted to them (Shreyas: they weren't extending). The pins are modelled with clearance,
# so nothing in the linkage touches them and they were left on the chassis.
PIN_BRACKETS = [P + "1075", P + "1073"]
_pin_added = []
for _b in PIN_BRACKETS:
    if _b not in info or _b in assigned:
        continue
    members[_b] = 1; _pin_added.append(_b)
    for n in info:
        if n in assigned or n in members or n in link_names or max(size[n]) >= 45:
            continue
        if (centre[n] - centre[_b]).length < 50 and touches(_b, n):
            members[n] = 1; _pin_added.append(n)
mech["pin_brackets_added"] = _pin_added
mech["carriage_attached"] = attach_parts([n for n, f in members.items() if f == 1], extend, "extension_carriage")
for k in (1, 2, 3):
    names = [n for n, f in members.items() if abs(f - k / 4) < 1e-6]
    j = make_mech_joint(f"joint_extend_member_{k}", tuple(base_pt), type="follow", driver="joint_extend",
                        factor=k / 4, axis=tuple(SLIDE_DIR))
    mech[f"member_{k}_of_4_parts"] = attach_parts(names, j, f"slide_member_{k}")

dep_base = centre[P + "1341"]
dep = make_mech_joint("joint_depositor", tuple(dep_base), type="translate", axis=tuple(DEP_DIR),
                      min=0, max=round(DEP_TRAVEL_MM * MM, 4), unit="m", label="Depositor")
dep_rot_j = make_mech_joint("joint_dep_rotate", DEP_AXIS_PT, parent=dep, type="rotate", axis=(1, 0, 0),
                          min=min(a for _, a in ROT_MIN), max=max(a for _, a in ROT_MAX), unit="deg",
                          label="Depositor rotate",
                          limit_by={"driver": "joint_depositor", "points": ROT_MAX, "min_points": ROT_MIN})
mech["depositor_rotate_attached"] = attach_parts(sorted(dep_rot), dep_rot_j, "depositor_ring")
mech["depositor_attached"] = attach_parts([n for n, f in dep_members.items() if f == 1], dep, "depositor_carriage")
for k in (1, 2, 3):
    names = [n for n, f in dep_members.items() if abs(f - k / 4) < 1e-6]
    j = make_mech_joint(f"joint_depositor_member_{k}", tuple(dep_base), type="follow", driver="joint_depositor",
                        factor=k / 4, axis=tuple(DEP_DIR))
    mech[f"dep_member_{k}_of_4_parts"] = attach_parts(names, j, f"depositor_member_{k}")

# crank servo drive: the horn and the adapter disc against the link turn with it (the
# links are modelled with clearance, so they're named rather than found by touch)
CRANK_DRIVE = {"l": [P + "1057", P + "1002"], "r": [P + "1056", P + "1032"]}
for side, g in sides.items():
    rear, front = LINKS["rear_" + side], LINKS["front_" + side]
    taken = set(members) | link_names | arm | jaw_all | set(dep_members)
    rear_parts = [rear] + CRANK_DRIVE[side] + [n for n in info if n not in assigned and n not in taken
                                               and n not in CRANK_DRIVE[side] and max(size[n]) < 45
                                               and (centre[n] - centre[rear]).length < 260 and touches(rear, n)]
    taken |= set(rear_parts)
    front_parts = [front] + [n for n in info if n not in assigned and n not in taken and max(size[n]) < 45
                             and (centre[n] - centre[front]).length < 260 and touches(front, n)]
    crank = make_mech_joint(f"joint_crank_{side}", (g["Xr"], g["Pv"][1], g["Pv"][2]), type="map",
                            driver="joint_extend", axis=(1, 0, 0), points=sample(tables[side], 1))
    coupler = make_mech_joint(f"joint_coupler_{side}", (g["Xf"], g["A"][1], g["A"][2]), parent=crank,
                              type="map", driver="joint_extend", axis=(1, 0, 0), points=sample(tables[side], 2))
    mech[f"crank_{side}_parts"] = attach_parts(rear_parts, crank, f"linkage_rear_{side}")
    mech[f"coupler_{side}_parts"] = attach_parts(front_parts, coupler, f"linkage_front_{side}")
    mech[f"crank_{side}_sweep_deg"] = round(tables[side][-1][1], 1)

report["mechanisms"] = mech
