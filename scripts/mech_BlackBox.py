"""BlackBoxV2 mechanisms (new Fusion OBJ export), run inside scripts/rig_wheels.py after the wheels.

Units are mm in Blender's frame before the robot is turned to face +X (front = +Y, left = -X).
Parts are separate objects (identical parts share one mesh), so they are PARENTED to their joints,
never merged.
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

# wheelbase centre (pre-turn frame, mm): the robot turns about it in the viewer
_wc = [j["centre"] for j in joints]
WB = (sum(c.x for c in _wc) / len(_wc), sum(c.y for c in _wc) / len(_wc))

def robot_frame(x, y):
    """pre-turn (x, y) mm -> robot frame (forward, left) m, relative to the wheelbase centre"""
    return [round((y - WB[1]) * MM, 4), round(-(x - WB[0]) * MM, 4)]

# ---- odometry pods: dead wheels riding on the floor; each spins with the floor's motion under it.
#      Wheel axle and centre from the wheel parts; axis = up x roll direction, spin = v.roll / r.
PODS = {"right": (["Body1:308", "Body1:346", "Body1:347"], "x"),
        "left": (["Body1:421", "Body1:422"], "x"),
        "middle": (["Body1:495", "Body1:496"], "y")}
def _pod_verts(names):
    out = []
    for n in names:
        o = scene.objects[n]; M = np.array(o.matrix_world)
        P = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", P)
        out.append(P.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])
    return np.vstack(out) / MM
ODOM_GREY = bpy.data.materials.new("Odometry_Grey")
ODOM_GREY.use_nodes = True
_og = next(nd for nd in ODOM_GREY.node_tree.nodes if nd.type == "BSDF_PRINCIPLED")
_og.inputs["Base Color"].default_value = (0.20, 0.20, 0.21, 1)   # a little darker so the details show
_og.inputs["Roughness"].default_value = 0.55
_og.inputs["Metallic"].default_value = 0.0
for pod, (wheel_parts, ax) in PODS.items():
    have = [n for n in wheel_parts if n in info]
    if not have:
        continue
    c = sum((centre[n] for n in have), Vector()) / len(have)
    # exact wheel centre from the wheel's own vertices (the middle of its round outline)
    _W = _pod_verts(have)
    if ax == "x":
        c = Vector((c.x, (_W[:, 1].max() + _W[:, 1].min()) / 2, (_W[:, 2].max() + _W[:, 2].min()) / 2))
    else:
        c = Vector(((_W[:, 0].max() + _W[:, 0].min()) / 2, c.y, (_W[:, 2].max() + _W[:, 2].min()) / 2))
    # radius from the wheel's vertices (bounding boxes are inflated by the levelling turn)
    _rs = []
    for n in have:
        _o = scene.objects[n]
        _M = np.array(_o.matrix_world)
        _P = np.empty(len(_o.data.vertices) * 3); _o.data.vertices.foreach_get("co", _P)
        _W = (_P.reshape(-1, 3) @ _M[:3, :3].T + _M[:3, 3]) / MM
        _rs.append(np.hypot(_W[:, 1] - c.y, _W[:, 2] - c.z).max() if ax == "x" else np.hypot(_W[:, 0] - c.x, _W[:, 2] - c.z).max())
    radius = float(max(_rs))
    # the wheel: its halves and hub plus the small rollers and parts on its axle
    # (bounding boxes are inflated ~8 % by the levelling turn, so allow for that)
    parts = [n for n in info if n not in assigned and max(size[n]) < radius * 2.3 + 2
             and ((abs(centre[n].x - c.x) < 12 and math.hypot(centre[n].y - c.y, centre[n].z - c.z) < radius + 1) if ax == "x"
                  else (abs(centre[n].y - c.y) < 12 and math.hypot(centre[n].x - c.x, centre[n].z - c.z) < radius + 1))]
    # rolling direction (robot frame) and wheel axis (pre-turn frame) = up x roll
    if ax == "x":
        roll, axis = [1.0, 0.0], (-1, 0, 0)          # rolls forward (+Y); up x +Y = -X
    else:
        roll, axis = [0.0, -1.0], (0, 1, 0)          # rolls along +X (= right); up x +X = +Y
    j = make_mech_joint(f"joint_odom_{pod}", (c.x, c.y, c.z), type="odom", axis=axis, roll=roll,
                        pos=robot_frame(c.x, c.y), radius=round(radius * MM, 4), label="Odometry")
    # the whole odometry wheel (halves, hub and rollers) light grey so the pods are easy to see
    for n in parts:
        if True:
            for _slot in scene.objects[n].material_slots:
                _slot.link = "OBJECT"
                _slot.material = ODOM_GREY
    mech[f"odom_{pod}"] = {"parts": attach_parts(parts, j), "radius_mm": round(radius, 1),
                           "pos_m": robot_frame(c.x, c.y)}

# ---------------------------------------------------------------------------- shared helpers
_bvh = {}
def bvh_of(n):
    if n not in _bvh:
        o = scene.objects[n]
        M = np.array(o.matrix_world)
        P = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", P)
        W = P.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
        _bvh[n] = BVHTree.FromPolygons(W.tolist(), [tuple(p.vertices) for p in o.data.polygons])
    return _bvh[n]

def touches(a, b, gap_mm=0.6):
    (amn, amx), (bmn, bmx) = info[a], info[b]
    if any(amn[i] - gap_mm > bmx[i] or bmn[i] - gap_mm > amx[i] for i in range(3)):
        return False
    if bvh_of(a).overlap(bvh_of(b)):
        return True
    for x, y in ((a, b), (b, a)):
        o = scene.objects[y]; M = np.array(o.matrix_world)
        P = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", P)
        W = P.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
        for k in range(0, len(W), max(1, len(W) // 300)):
            hit = bvh_of(x).find_nearest(tuple(W[k]))
            if hit[0] is not None and hit[3] / MM <= gap_mm:
                return True
    return False

def grow(seeds, pool, blockers, gap_mm=1.0):
    group = set(seeds)
    grew = True
    while grew:
        grew = False
        for n in pool:
            if n in group or n in blockers:
                continue
            if any(touches(g, n, gap_mm) for g in group):
                group.add(n)
                grew = True
    return group

def world_verts(names):
    out = []
    for n in names:
        o = scene.objects[n]; M = np.array(o.matrix_world)
        P = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", P)
        out.append(P.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])
    return np.vstack(out) / MM if out else np.zeros((0, 3))

def proxy_arrays(names, max_tris=1200):
    V, F, off = [], [], 0
    for n in names:
        o = scene.objects[n]
        me = o.data
        me.calc_loop_triangles()
        tri = np.empty(len(me.loop_triangles) * 3, dtype=np.int64); me.loop_triangles.foreach_get("vertices", tri)
        tri = tri.reshape(-1, 3)
        if len(tri) > max_tris:
            tri = tri[np.linspace(0, len(tri) - 1, max_tris).astype(int)]
        M = np.array(o.matrix_world)
        P = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", P)
        W = (P.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]) / MM
        V.append(W); F.append(tri + off); off += len(W)
    if not V:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64)
    return np.vstack(V), np.vstack(F)

def rotate_pts(V, pt, axis, deg):
    k = np.array(axis, dtype=float); k /= np.linalg.norm(k)
    a = math.radians(deg); p = V - pt
    return p * math.cos(a) + np.cross(k, p) * math.sin(a) + np.outer(p @ k, k) * (1 - math.cos(a)) + pt

def sweep(hits, sign, limit, step=3):
    ang = 0.0
    while ang + step <= limit and not hits(sign * (ang + step)):
        ang += step
    if ang + step <= limit:
        while ang + 0.5 <= limit and not hits(sign * (ang + 0.5)):
            ang += 0.5
    else:
        ang = float(limit)
    return ang

B = "Body1:"
CHASSIS = {n for n in info if max(size[n]) > 400} | {B + "24", B + "32", B + "35", B + "45", B + "1519", B + "1520"}

# ---------------------------------------------------------------------------- slides
# Three SAR330 per side in cascade (like MantisBot); each side's members ordered outward from its
# aluminium mount: outer, intermediate, inner. The fixed outer member is the one against the mount.
FRACTION = {B + "700": 0, B + "702": 1 / 6, B + "701": 2 / 6, B + "811": 2 / 6, B + "813": 3 / 6, B + "812": 4 / 6,
            B + "922": 4 / 6, B + "924": 5 / 6, B + "923": 1,
            B + "1174": 0, B + "1175": 1 / 6, B + "1173": 2 / 6, B + "1283": 2 / 6, B + "1284": 3 / 6, B + "1282": 4 / 6,
            B + "1065": 4 / 6, B + "1066": 5 / 6, B + "1064": 1}
MOUNTS = [B + "561", B + "926"]
EXT_TRAVEL_MM = 3 * 345
_v = world_verts([B + "923"])
_d = np.linalg.svd(_v - _v.mean(0), full_matrices=False)[2][0]
EXT_DIR = Vector(tuple(_d)).normalized()
if EXT_DIR.y < 0:
    EXT_DIR = -EXT_DIR
mech["slide_angle_deg"] = round(math.degrees(math.asin(abs(EXT_DIR.z))), 1)

xs = [centre[m].x for m in MOUNTS]
zmin = min(info[m][0].z for m in FRACTION)
ymin = min(info[m][0].y for m in FRACTION)
zone = [n for n in info if n not in assigned and n not in CHASSIS and min(xs) - 15 < centre[n].x < max(xs) + 15
        and centre[n].y > ymin - 100 and centre[n].z > zmin - 30]
members = dict(FRACTION)
for n in zone:                                          # slide hardware rides its member
    if n in members or max(size[n]) > 60:
        continue
    hit = [m for m in FRACTION if touches(m, n)]
    fr = sorted({FRACTION[m] for m in hit})
    if len(fr) == 1:
        members[n] = fr[0]
    elif len(fr) == 2 and max(size[n]) < 6:
        members[n] = (fr[0] + fr[1]) / 2

# tilt frame first (mounts + what's bolted to them), a barrier for the carriage search
moving_members = {m for m, f in FRACTION.items() if f > 0}
tf_pool = [n for n in zone if n not in members and not any(touches(m, n) for m in moving_members)]
tilt_frame = grow(MOUNTS, tf_pool, CHASSIS | set(FRACTION), gap_mm=0.6)

# carriage: everything attached to the last inner rails
blockers = {m for m, f in FRACTION.items() if f != 1} | set(MOUNTS) | CHASSIS | tilt_frame
carriage = grow([B + "923", B + "1064"], [n for n in zone if n not in members and n not in tilt_frame], blockers)
# the slide belt motors stand ahead of the inner rails' base end: they tilt but don't travel
_base_end = min(np.dot(np.array(tuple(centre[n])), np.array(tuple(EXT_DIR))) for n in (B + "923", B + "1064")) \
            - 0.5 * max(size[B + "923"])
belt_motors = {n for n in carriage if np.dot(np.array(tuple(centre[n])), np.array(tuple(EXT_DIR))) < _base_end - 5}
carriage -= belt_motors
tilt_frame |= belt_motors
for n in carriage:
    members[n] = 1
mech["carriage_parts"] = len(carriage)
mech["belt_motor_parts"] = len(belt_motors)

# tilt pivot: the centre of the two big servo-gearbox gears
GEARS = [B + "222", B + "245"]
TILT_PIVOT = ((xs[0] + xs[1]) / 2, sum(centre[g].y for g in GEARS) / 2, sum(centre[g].z for g in GEARS) / 2)
mech["tilt_pivot_mm"] = [round(v, 1) for v in TILT_PIVOT]
# the tilt servos stay on the chassis: grown from each side's servo body (.205 / .228), its block,
# plate and output pinion, never crossing into the mounts, gears or belt motors
for g in GEARS:
    tilt_frame.add(g)
GB_SEEDS = [B + n for n in ("205", "206", "207", "223", "228", "229", "230", "246")]
TILT_DRIVEN = list(MOUNTS) + list(GEARS)
gb_pool = [n for n in tilt_frame if n not in TILT_DRIVEN and n not in belt_motors
           and not any(touches(m, n) for m in TILT_DRIVEN)]
gearbox_static = grow([s for s in GB_SEEDS if s in info], gb_pool, set(TILT_DRIVEN) | belt_motors | set(FRACTION), gap_mm=0.6)
tilt_frame -= gearbox_static
mech["gearbox_static_parts"] = len(gearbox_static)

# tilt range: everything on the mounts swings about the gear axis; the side plates (facing along the
# axis) and parts turning on the pivot shaft aren't obstacles
tilt_moving = sorted(set(tilt_frame) | set(members))
tV, tF = proxy_arrays(tilt_moving)
def near_axis(n):
    return math.hypot(centre[n].y - TILT_PIVOT[1], centre[n].z - TILT_PIVOT[2]) < 40
obs = [n for n in info if n not in tilt_frame and n not in members and n not in assigned and n not in CHASSIS
       and 5 <= max(size[n]) < 600 and not near_axis(n)
       and (Vector(TILT_PIVOT) - centre[n]).length < 650]
# what the slide assembly is mounted against or sits on at rest isn't an obstacle
obs = [n for n in obs if not any(touches(g, n, 1.0) for g in tilt_moving)]
oV, oF = proxy_arrays(obs)
o_bvh = BVHTree.FromPolygons(oV.tolist(), oF.tolist()) if len(oF) else None
def tilt_hits(deg):
    if o_bvh is None:
        return False
    moved = rotate_pts(tV, np.array(TILT_PIVOT), (1, 0, 0), deg)
    return BVHTree.FromPolygons(moved.tolist(), tF.tolist()).overlap(o_bvh)
TILT_UP = sweep(tilt_hits, 1, 90)
TILT_DOWN = sweep(tilt_hits, -1, 20)
mech["slide_tilt_range_deg"] = [-TILT_DOWN, TILT_UP]

tilt = make_mech_joint("joint_slide_tilt", TILT_PIVOT, type="rotate", axis=(1, 0, 0),
                       min=-TILT_DOWN, max=TILT_UP, unit="deg", label="Slide tilt")
base_pt = centre[B + "700"]
ext = make_mech_joint("joint_extend", tuple(base_pt), parent=tilt, type="translate", axis=tuple(EXT_DIR),
                      min=0, max=round(EXT_TRAVEL_MM * MM, 4), unit="m", label="Slides")
mech["carriage_attached"] = attach_parts([n for n, f in members.items() if f == 1], ext)
for k, frac in enumerate(sorted({round(f, 6) for f in members.values() if 0 < f < 1})):
    names = [n for n, f in members.items() if abs(f - frac) < 1e-6]
    j = make_mech_joint(f"joint_slide_stage_{k}", tuple(base_pt), parent=tilt, type="follow",
                        driver="joint_extend", factor=round(frac, 4), axis=tuple(EXT_DIR))
    mech[f"stage_{round(frac, 3)}_parts"] = attach_parts(names, j)
mech["tilt_attached"] = attach_parts(sorted(set(tilt_frame) | {n for n, f in members.items() if f == 0}), tilt)
# ---------------------------------------------------------------------------- depositor
# Tilt: only the depositor, the square beam and the servo horn turn, about the horn's axis; the tilt
# servos and the standoffs between them stay on the carriage. Wheels: the two green compliant wheels
# spin in the clear plate's plane (about its normal), the right one opposite the left, with in/out
# buttons. Range 0-35 deg, limited by the slide tilt (the servo's mounting plate and the grey printed
# part are not obstacles).
DEP_HORN = [B + "1336", B + "1327"]
DEP_PIVOT = tuple(centre[B + "1336"])
DEP_STATIC = {B + n for n in ("1322", "1324", "1328", "1335", "1332", "1325")} | {B + "923", B + "1064"}
DEP_SEEDS = [B + n for n in ("1340", "1341", "1342", "1346", "1347", "1343", "1344", "1345", "1375", "1376", "1374", "1377")] + ["Body2:53"]
_seed = [n for n in DEP_SEEDS + DEP_HORN if n in info]
_lo = Vector((min(info[n][0][i] for n in _seed) for i in range(3))) - Vector((40, 40, 40))
_hi = Vector((max(info[n][1][i] for n in _seed) for i in range(3))) + Vector((40, 40, 40))
dep_pool = [n for n in info if n not in FRACTION and n not in MOUNTS and n not in CHASSIS and n not in tilt_frame
            and n not in DEP_STATIC and all(_lo[i] <= centre[n][i] <= _hi[i] for i in range(3))
            and not any(touches(s, n) for s in DEP_STATIC if s in info)]
dep = grow(_seed, dep_pool, DEP_STATIC, gap_mm=1.0)
# mirror check about the middle between the green wheels
_mx = (centre[B + "1375"].x + centre[B + "1376"].x) / 2
for n in list(dep):
    t = Vector((2 * _mx - centre[n].x, centre[n].y, centre[n].z))
    for m in dep_pool:
        if m not in dep and (centre[m] - t).length < 3 and all(abs(size[m][i] - size[n][i]) < 1.5 for i in range(3)):
            dep.add(m)
# wheels: about the clear plate's normal; centre measured in the plate's frame
_pv = world_verts([B + "1341"])
_pvt = np.linalg.svd(_pv - _pv.mean(0), full_matrices=False)[2]
WHEEL_AX = _pvt[2] if _pvt[2][2] >= 0 else -_pvt[2]
_frame = np.vstack([_pvt[0], _pvt[1], WHEEL_AX])
dep_wheel_sets = {}
for side, (wn, hub) in (("l", (B + "1375", B + "1374")), ("r", (B + "1376", B + "1377"))):
    _w = world_verts([wn]); _t = _w @ _frame.T
    _c = _frame.T @ ((_t.max(0) + _t.min(0)) / 2)
    parts = {wn, hub} | {n for n in dep if n not in (wn, hub) and max(size[n]) < 30
                         and np.linalg.norm(np.cross(np.array(tuple(centre[n])) - _c, WHEEL_AX)) < 4}
    dep_wheel_sets[side] = (parts & set(info), tuple(_c))
dep_wheels = set().union(*(s for s, _ in dep_wheel_sets.values()))
dep -= dep_wheels
mech["depositor_parts"] = len(dep)
mech["depositor_wheel_parts"] = {k: len(s) for k, (s, _) in dep_wheel_sets.items()}
mech["dep_wheel_axis"] = [round(float(a), 4) for a in WHEEL_AX]

# depositor tilt range vs slide tilt (slides retracted): tilt-assembly parts tested once, chassis
# parts at each slide tilt
dV, dF = proxy_arrays(sorted(dep | dep_wheels))
_near = [n for n in info if n not in dep and n not in dep_wheels and n not in CHASSIS and 5 <= max(size[n]) < 600
         and (Vector(DEP_PIVOT) - centre[n]).length < 450 and n not in (B + "1323", B + "1308")]
_near = [n for n in _near if not any(touches(g, n, 1.0) for g in (dep | dep_wheels))]
_on_tilt = set(members) | set(carriage) | set(tilt_frame)
T_V, T_F = proxy_arrays([n for n in _near if n in _on_tilt])
S_V, S_F = proxy_arrays([n for n in _near if n not in _on_tilt])
T_bvh = BVHTree.FromPolygons(T_V.tolist(), T_F.tolist()) if len(T_F) else None
DEP_MAX, DEP_MIN = [], []
for theta in range(0, 91, 10):
    S_bvh = (BVHTree.FromPolygons(rotate_pts(S_V, np.array(TILT_PIVOT), (1, 0, 0), -theta).tolist(), S_F.tolist())
             if len(S_F) else None)
    def dep_hits(deg, S_bvh=S_bvh):
        bb = BVHTree.FromPolygons(rotate_pts(dV, np.array(DEP_PIVOT), (1, 0, 0), deg).tolist(), dF.tolist())
        return bool((T_bvh and bb.overlap(T_bvh)) or (S_bvh and bb.overlap(S_bvh)))
    DEP_MAX.append([theta, round(sweep(dep_hits, 1, 35), 1)])
    DEP_MIN.append([theta, 0.0])
mech["depositor_tilt_max_by_slide_tilt"] = DEP_MAX

dep_j = make_mech_joint("joint_dep_tilt", DEP_PIVOT, parent=ext, type="rotate", axis=(1, 0, 0),
                        min=0, max=max(a for _, a in DEP_MAX), unit="deg", label="Depositor tilt",
                        limit_by={"driver": "joint_slide_tilt", "points": DEP_MAX, "min_points": DEP_MIN})
for side, (parts, wc) in dep_wheel_sets.items():
    sgn = 1 if side == "l" else -1
    wj = make_mech_joint(f"joint_dep_wheel_{side}", wc, parent=dep_j, type="motor",
                         axis=tuple(float(a) * sgn for a in WHEEL_AX), group="dep_wheels",
                         drive={"dep_in": -1, "dep_out": 1}, speed=8.0, label="Depositor wheels")
    mech[f"dep_wheel_{side}_attached"] = attach_parts(sorted(parts), wj, reassign=True)
mech["depositor_attached"] = attach_parts(sorted(dep), dep_j, reassign=True)
# ---------------------------------------------------------------------------- intake
# Same layout as the old BlackBox: shafts A (top), B (middle), D (back), E (lower) and the chain
# idler C spin together on one switch (chain + sprockets, one motor). The lift servo's horn (hub
# .1403, arm .1438) and the standoff (.1439 + screw .1440) at the arm's end turn about the servo's
# output axis (X); the servo body stays put.
LIFT = [B + "1403", B + "1438", B + "1439", B + "1440"]
_hub = centre[B + "1403"]
SHAFT_GUESS = {"a": (453, -96), "b": (456, -132), "d": (369, -144), "e": (405, -171), "c": (414, -132)}
taken = set(assigned) | set(LIFT) | dep | dep_wheels | set(members) | tilt_frame
shafts = {}
for k, (gy, gz) in SHAFT_GUESS.items():
    near_parts = [n for n in info if n not in taken and abs(centre[n].y - gy) < 5 and abs(centre[n].z - gz) < 5
                  and -215 < centre[n].x < 75]
    if not near_parts:
        continue
    ay = sum(centre[n].y for n in near_parts) / len(near_parts)
    az = sum(centre[n].z for n in near_parts) / len(near_parts)
    # 4.5 mm: the pulleys' set screws sit 4.1 mm off the axle and turn with it
    parts = [n for n in info if n not in taken and abs(centre[n].y - ay) < 4.5 and abs(centre[n].z - az) < 4.5
             and -215 < centre[n].x < 75]
    # the exact axis: the middle of each round part's own outline (from its vertices), median across
    # the round parts, so off-centre pieces (set screws, collars) can't pull it off and make it orbit
    _mids = []
    for n in parts:
        _W = world_verts([n]); _ey, _ez = np.ptp(_W[:, 1]), np.ptp(_W[:, 2])
        if max(_ey, _ez) >= 12 and abs(_ey - _ez) < 0.5:
            _mids.append(((_W[:, 1].max() + _W[:, 1].min()) / 2, (_W[:, 2].max() + _W[:, 2].min()) / 2))
    if _mids:
        ay, az = float(np.median([m[0] for m in _mids])), float(np.median([m[1] for m in _mids]))
    shafts[k] = (parts, (ay, az))
    taken |= set(parts)
mech["intake_shafts"] = {k: [len(p), round(a[0], 1), round(a[1], 1)] for k, (p, a) in shafts.items()}

# round belt pulleys: ~19.7 mm across, ~14 mm wide, on shafts A, B, D, E; groove from the vertices
def pulley_info(n, axis_yz):
    # measured around the pulley's own centre (a shaft's average axis can sit ~1 mm off)
    W = world_verts([n])
    cy, cz = (W[:, 1].max() + W[:, 1].min()) / 2, (W[:, 2].max() + W[:, 2].min()) / 2
    x, r = W[:, 0], np.hypot(W[:, 1] - cy, W[:, 2] - cz)
    return x, r, (cy, cz)
pulleys = {}
for k in ("a", "b", "d", "e"):
    if k not in shafts:
        continue
    parts, ayz = shafts[k]
    found = []
    for n in parts:
        x, r, own = pulley_info(n, ayz)
        if 9.0 < r.max() < 10.6 and 12 < np.ptp(x) < 16:
            rmax = r.max()
            fl = x[r >= rmax - 0.3]
            x0, x1 = fl.min(), fl.max()
            bins = np.round(x / 0.25) * 0.25
            inside = [b for b in np.unique(bins) if x0 + 0.4 < b < x1 - 0.4]
            if not inside:
                continue
            bottom = min(r[bins == b].max() for b in inside)
            found.append(((x0 + x1) / 2, np.array(own), bottom))
    pulleys[k] = sorted(found, key=lambda p: p[0])
mech["pulleys"] = {k: [[round(float(p[0]), 1), round(float(p[2]), 2)] for p in v] for k, v in pulleys.items()}

# O-ring belts: goBILDA 3405 round belt (5 mm cord) seated in the grooves, A <-> D and B <-> E
import bmesh as _bm
CORD_R = 2.5
_rub = bpy.data.materials.new("Rubber_Black")
_rub.use_nodes = True
_rb = next(nd for nd in _rub.node_tree.nodes if nd.type == "BSDF_PRINCIPLED")
_rb.inputs["Base Color"].default_value = (0.015, 0.015, 0.015, 1)
_rb.inputs["Roughness"].default_value = 0.85
def belt_points(p1, p2, arc_steps=28):
    (xa, ca, ra), (xb, cb, rb) = p1, p2
    u = (cb - ca) / np.linalg.norm(cb - ca); nrm = np.array([-u[1], u[0]]); base = math.atan2(nrm[1], nrm[0])
    pts = []
    for kk in range(arc_steps + 1):
        a = base - math.pi * kk / arc_steps; q = cb + rb * np.array([math.cos(a), math.sin(a)]); pts.append(np.array([xb, q[0], q[1]]))
    for kk in range(arc_steps + 1):
        a = base + math.pi - math.pi * kk / arc_steps; q = ca + ra * np.array([math.cos(a), math.sin(a)]); pts.append(np.array([xa, q[0], q[1]]))
    return pts
belt_count = 0
for top, bottom_shaft in (("a", "d"), ("b", "e")):
    for pa in pulleys.get(top, []):
        cands = pulleys.get(bottom_shaft, [])
        if not cands:
            continue
        pb = min(cands, key=lambda p: abs(p[0] - pa[0]))
        if abs(pb[0] - pa[0]) > 4:
            continue
        path = belt_points((pa[0], pa[1], pa[2] + CORD_R), (pb[0], pb[1], pb[2] + CORD_R))
        bm = _bm.new(); rings, seg = [], 10
        for i, p in enumerate(path):
            t = path[(i + 1) % len(path)] - path[i - 1]; t /= np.linalg.norm(t)
            side = np.cross(t, [0.0, 0.0, 1.0]) if abs(t[2]) < 0.9 else np.cross(t, [0.0, 1.0, 0.0]); side /= np.linalg.norm(side)
            up = np.cross(t, side)
            rings.append([bm.verts.new(tuple((p + CORD_R * (math.cos(2 * math.pi * kk / seg) * side + math.sin(2 * math.pi * kk / seg) * up)) * MM)) for kk in range(seg)])
        for i in range(len(rings)):
            r0, r1 = rings[i], rings[(i + 1) % len(rings)]
            for kk in range(seg):
                bm.faces.new((r0[kk], r0[(kk + 1) % seg], r1[(kk + 1) % seg], r1[kk]))
        me = bpy.data.meshes.new(f"oring_belt_{belt_count}"); bm.to_mesh(me); bm.free()
        for poly in me.polygons:
            poly.use_smooth = True
        me.materials.append(_rub)
        scene.collection.objects.link(bpy.data.objects.new(f"oring_belt_{belt_count}", me))
        belt_count += 1
mech["oring_belts_added"] = belt_count

# ---- top intake: the steel-plate frame with roller D, hinged on axle A (shaft A's hardware touches
#      both the steel and the clear plates; D only the steel ones; B, E and the idler only the clear).
#      It rests on the bottom intake and the lift servo swings it up 45 deg about axle A; roller D keeps
#      spinning and the A <-> D O-ring belts swing with it.
TOP_PLATES = [p for p in ("Body3:59", "Body3:60") if p in info]
CLEAR_PLATES = [B + "1381", B + "1382"]
A_parts = set(shafts["a"][0]); D_parts = set(shafts["d"][0])
other_shafts = set().union(*(set(p) for k, (p, _) in shafts.items() if k != "d"))
_tl = Vector((min(info[p][0][i] for p in TOP_PLATES) for i in range(3))) - Vector((60, 60, 60))
_th = Vector((max(info[p][1][i] for p in TOP_PLATES) for i in range(3))) + Vector((60, 60, 60))
_pool = [n for n in info if n not in assigned and n not in other_shafts and n not in D_parts and n not in LIFT
         and n not in CHASSIS and all(_tl[i] <= centre[n][i] <= _th[i] for i in range(3))]
# the top frame: parts between the two steel plates (in X) and within their outline (Y-Z); longer
# standoffs that span the clear plates belong to the bottom frame (this export leaves small gaps at the
# bolted joints, so touch alone doesn't hold the frame together)
_px = sorted(centre[p].x for p in TOP_PLATES)
_py0, _py1 = min(info[p][0].y for p in TOP_PLATES), max(info[p][1].y for p in TOP_PLATES)
_pz0, _pz1 = min(info[p][0].z for p in TOP_PLATES), max(info[p][1].z for p in TOP_PLATES)
top = set(TOP_PLATES) | {n for n in _pool if n not in CLEAR_PLATES and _px[0] - 3 <= centre[n].x <= _px[-1] + 3
                          and _py0 <= centre[n].y <= _py1 and _pz0 <= centre[n].z <= _pz1
                          and size[n].x < (_px[-1] - _px[0]) + 5}
HINGE = (-40.7, shafts["a"][1][0], shafts["a"][1][1])
mech["top_intake_parts"] = len(top)
# rest on the bottom intake: swing it down about the hinge until it touches
_mov = sorted(top | D_parts)
mV, mF = proxy_arrays(_mov)
_obs = [n for n in info if n not in top and n not in D_parts and n not in A_parts and n not in LIFT and n not in CHASSIS
        and 3 <= max(size[n]) < 600 and all(_tl[i] - 40 <= centre[n][i] <= _th[i] + 40 for i in range(3))]
_obs = [n for n in _obs if not any(touches(g, n, 1.0) for g in _mov)]
oV2, oF2 = proxy_arrays(_obs)
_ob = BVHTree.FromPolygons(oV2.tolist(), oF2.tolist()) if len(oF2) else None
def _top_hits(deg):
    if _ob is None:
        return False
    return BVHTree.FromPolygons(rotate_pts(mV, np.array(HINGE), (-1, 0, 0), deg).tolist(), mF.tolist()).overlap(_ob)
REST_DOWN = sweep(_top_hits, -1, 30)
LIFT_UP = 11.0 - REST_DOWN                      # Shreyas: lift 11 deg from resting so it doesn't hit anything
mech["top_intake_rest_deg"] = -REST_DOWN
mech["top_intake_lift_max_deg"] = LIFT_UP

# Shreyas: the screw on the top intake (.1506) isn't needed - delete it (anything left in the top
# group besides the steel plates)
_deleted = sorted(n for n in top if n not in TOP_PLATES)
for n in _deleted:
    bpy.data.objects.remove(scene.objects[n], do_unlink=True)
    info.pop(n, None)
top -= set(_deleted)
mech["top_intake_deleted"] = _deleted
top_j = make_mech_joint("joint_intake_lift", HINGE, type="rotate", axis=(-1, 0, 0),
                        min=-REST_DOWN, max=LIFT_UP, unit="deg", label="Intake lift")
mech["top_intake_attached"] = attach_parts(sorted(top), top_j)
_ad = [o for o in scene.objects if o.name.startswith("oring_belt_") and int(o.name.split("_")[-1]) < 4]
for o in _ad:                                       # the A <-> D belts swing with the top intake
    mw = o.matrix_world.copy(); o.parent = top_j; o.matrix_world = mw
# the lift servo's horn and standoff turn with the same control
horn_j = make_mech_joint("joint_intake_horn", (_hub.x, _hub.y, _hub.z), type="rotate", axis=(-1, 0, 0),
                         group="joint_intake_lift", min=-REST_DOWN, max=LIFT_UP, unit="deg")
mech["intake_lift_parts"] = attach_parts(LIFT, horn_j)
for k, (parts, (ay, az)) in shafts.items():
    j = make_mech_joint(f"joint_intake_{k}", (-40.7, ay, az), type="motor", axis=(1, 0, 0),
                        parent=top_j if k == "d" else None, group="intake", speed=9.0, label="Intake")
    mech[f"intake_{k}_attached"] = attach_parts(parts, j)
# ---------------------------------------------------------------------------- airplane launcher
# Right side, hook end. Servo 2 (.1/.2 + bracket "Body1") tilts the launch rail (.11) about its output
# axis to set the launch angle (up to 30 deg); servo 1 (.12/.13), mounted with the rail, swings the
# PIONEER ROBOTICS arm (.22) off the rail to release (up to 90 deg). Both are collision-limited.
RAIL = "Body1:11"
S2_BODY = {"Body1:1", "Body1:2", "Body1"}
S2_OUT = ["Body1:9", "Body1:4", "Body1:10"]
S1_OUT = ["Body1:20", "Body1:15", "Body1:21"]
ARM = "Body1:22"
if RAIL in info and ARM in info:
    _all = [RAIL, ARM] + S2_OUT + S1_OUT + ["Body1:12"]
    _lo = Vector((min(info[n][0][i] for n in _all) for i in range(3))) - Vector((40, 40, 40))
    _hi = Vector((max(info[n][1][i] for n in _all) for i in range(3))) + Vector((40, 40, 40))
    _lpool = [n for n in info if n not in assigned and n not in CHASSIS and n not in S2_BODY
              and all(_lo[i] <= centre[n][i] <= _hi[i] for i in range(3))]
    rail_grp = grow([RAIL] + [n for n in S2_OUT if n in info], _lpool, S2_BODY | CHASSIS, gap_mm=0.6)
    arm_grp = grow([ARM] + [n for n in S1_OUT if n in info], [n for n in rail_grp], {"Body1:12", "Body1:13", RAIL}, gap_mm=0.6)
    rail_grp -= arm_grp
    s2 = centre["Body1:9"]; s1 = centre["Body1:20"]
    RAIL_PIVOT = (s2.x, s2.y, s2.z); ARM_PIVOT = (s1.x, s1.y, s1.z)
    def _near_obs(moving, centre_pt, extra_skip=()):
        obs = [n for n in info if n not in moving and n not in extra_skip and n not in assigned and n not in CHASSIS
               and 3 <= max(size[n]) < 600 and (Vector(centre_pt) - centre[n]).length < 350]
        obs = [n for n in obs if not any(touches(g, n, 1.0) for g in moving)]
        V, F = proxy_arrays(obs)
        return BVHTree.FromPolygons(V.tolist(), F.tolist()) if len(F) else None
    # launch angle: the direction that raises the rail's higher end; collision-limited, up to 30 deg
    rV, rF = proxy_arrays(sorted(rail_grp | arm_grp))
    r_obs = _near_obs(rail_grp | arm_grp, RAIL_PIVOT)
    _rv = world_verts([RAIL]); _hi_pt = _rv[np.argmax(_rv[:, 2])]
    _test = rotate_pts(np.array([_hi_pt]), np.array(RAIL_PIVOT), (1, 0, 0), 5)[0]
    rsign = 1 if _test[2] > _hi_pt[2] else -1
    def _rail_hits(deg):
        if r_obs is None:
            return False
        return BVHTree.FromPolygons(rotate_pts(rV, np.array(RAIL_PIVOT), (rsign, 0, 0), deg).tolist(), rF.tolist()).overlap(r_obs)
    ANGLE_MAX = sweep(_rail_hits, 1, 30)
    # release: whichever way swings the arm off the rail without hitting anything, up to 90 deg
    aV, aF = proxy_arrays(sorted(arm_grp))
    a_obs = _near_obs(arm_grp, ARM_PIVOT)
    def _arm_hits_s(s):
        def h(deg):
            if a_obs is None:
                return False
            return BVHTree.FromPolygons(rotate_pts(aV, np.array(ARM_PIVOT), (s, 0, 0), deg).tolist(), aF.tolist()).overlap(a_obs)
        return h
    _up = sweep(_arm_hits_s(1), 1, 90); _dn = sweep(_arm_hits_s(-1), 1, 90)
    if _up == _dn:
        _tip = world_verts([ARM]); _t = _tip[np.argmax(np.linalg.norm(_tip - np.array(ARM_PIVOT), axis=1))]
        asign = 1 if rotate_pts(np.array([_t]), np.array(ARM_PIVOT), (1, 0, 0), 5)[0][2] > _t[2] else -1
        RELEASE_MAX = _up
    else:
        asign, RELEASE_MAX = (1, _up) if _up > _dn else (-1, _dn)
    asign = -asign                               # Shreyas: the release swings the other way
    RELEASE_MAX = _up if asign == 1 else _dn     # (collision-limited in that direction too)
    mech["launcher"] = {"rail_parts": len(rail_grp), "arm_parts": len(arm_grp), "angle_max_deg": ANGLE_MAX,
                        "release_max_deg": RELEASE_MAX}

    rail_j = make_mech_joint("joint_launcher_angle", RAIL_PIVOT, type="rotate", axis=(rsign, 0, 0),
                             min=0, max=ANGLE_MAX, unit="deg", label="Launcher angle")
    arm_j = make_mech_joint("joint_launcher_release", ARM_PIVOT, parent=rail_j, type="rotate", axis=(asign, 0, 0),
                            min=0, max=RELEASE_MAX, unit="deg", label="Launcher release")
    mech["launcher"]["rail_attached"] = attach_parts(sorted(rail_grp), rail_j)
    mech["launcher"]["arm_attached"] = attach_parts(sorted(arm_grp), arm_j)

# ---------------------------------------------------------------------------- extend the U-channel standoffs
# Shreyas: the four short standoffs on each side's lower slide-mount U-channel (left .1316-.1319,
# right .1312-.1315) are extended out until they meet the big slide-tilt gear (.222 / .245), so the
# slides connect to the gear the same way on both sides. Only the end towards the gear moves; each
# standoff gets its own mesh copy (they share one shape). Mounts and gears both tilt with the slides.
uc_report = {}
for gear, names in ((B + "222", [B + n for n in ("1316", "1317", "1318", "1319")]),
                    (B + "245", [B + n for n in ("1312", "1313", "1314", "1315")])):
    if gear not in info:
        continue
    GV = world_verts([gear])
    for so in names:
        o = scene.objects.get(so)
        if o is None:
            continue
        o.data = o.data.copy()
        M = o.matrix_world.copy(); Mi = M.inverted()
        W = [(M @ v.co) / MM for v in o.data.vertices]
        x0, x1 = min(w.x for w in W), max(w.x for w in W); xm = (x0 + x1) / 2
        cy_, cz_ = sum(w.y for w in W) / len(W), sum(w.z for w in W) / len(W)
        near = GV[(np.abs(GV[:, 1] - cy_) < 6) & (np.abs(GV[:, 2] - cz_) < 6)]
        if not len(near):
            near = GV
        if centre[gear].x < xm:                  # gear on the -X side: move the -X end out to its face
            face = float(near[:, 0].max()); d = x0 - face
            for v, w in zip(o.data.vertices, W):
                if w.x < xm:
                    v.co = Mi @ (Vector((w.x - d, w.y, w.z)) * MM)
        else:                                    # gear on the +X side
            face = float(near[:, 0].min()); d = face - x1
            for v, w in zip(o.data.vertices, W):
                if w.x > xm:
                    v.co = Mi @ (Vector((w.x + d, w.y, w.z)) * MM)
        o.data.update()
        uc_report[so] = {"extended_mm": round(d, 1), "meets_gear_at": round(face, 1)}
mech["uchannel_standoffs"] = uc_report
# ---------------------------------------------------------------------------- grey printed parts
# the 3D-printed part between the inner slides (.1308) and the depositor's hex holder (Body2:53),
# opaque grey as on the real robot; set per object so instanced copies elsewhere keep their colour
_grey = bpy.data.materials.new("Printed_Grey")
_grey.use_nodes = True
_gb = next(nd for nd in _grey.node_tree.nodes if nd.type == "BSDF_PRINCIPLED")
_gb.inputs["Base Color"].default_value = (0.22, 0.22, 0.23, 1)
_gb.inputs["Roughness"].default_value = 0.6
_gb.inputs["Metallic"].default_value = 0.0
for _n in (B + "1308", "Body2:53"):
    _o = scene.objects.get(_n)
    if _o is None:
        continue
    for _slot in _o.material_slots:
        _slot.link = "OBJECT"
        _slot.material = _grey
mech["grey_parts"] = [_n for _n in (B + "1308", "Body2:53") if scene.objects.get(_n)]
report["mechanisms"] = mech
