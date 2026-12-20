"""Rig the drive wheels of a robot exported as .usdz, for the 3D robot page.

Works on any robot: wheels are found from the geometry (discs resting on the
ground), and each wheel's size comes from its own body, not from assumptions.
Robots exported as one merged mesh are split into their separate pieces first.

Usage: blender --background --factory-startup --python rig_wheels.py -- <in.usdz> <out.glb> <outdir>
"""
import bpy, bmesh, sys, os, json, math
from mathutils import Vector, Matrix

src, dst, outdir = sys.argv[sys.argv.index("--") + 1:][:3]
os.makedirs(outdir, exist_ok=True)
# a prepared .blend (from a Fusion OBJ export: parts already separate, identical parts sharing one
# mesh) is rigged without merging anything, so the shared meshes stay stored once
NO_JOIN = src.lower().endswith(".blend")
if NO_JOIN:
    bpy.ops.wm.open_mainfile(filepath=src)
    scene = bpy.context.scene
    _up = Matrix.Rotation(math.radians(-90), 4, "X")      # the OBJ was Z-up; the importer assumed Y-up
    for o in [o for o in scene.objects if o.parent is None]:
        o.matrix_world = _up @ o.matrix_world
    bpy.context.view_layer.update()
    # corrections to this particular export (scripts/fix_<Robot>.py), e.g. levelling it
    _fix = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(src)))), "scripts",
                        "fix_" + os.path.splitext(os.path.basename(src))[0] + ".py")
    if os.path.exists(_fix):
        exec(compile(open(_fix, encoding="utf-8").read(), _fix, "exec"), globals())
    # snap slipped wheels back onto their axles: OBJ exports sometimes leave a wheel a few mm off its
    # axle. The axle centre is the median centre of the round hardware on the wheel's axle line.
    import numpy as _np
    def _bbmm(o):
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        return (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))) * 1000,
                Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))) * 1000)
    _objs = [o for o in scene.objects if o.type == "MESH"]
    _B = {o.name: _bbmm(o) for o in _objs}
    _snapped = {}
    for _o in _objs:
        _lo, _hi = _B[_o.name]; _ext = _hi - _lo; _s = sorted(_ext)
        if not (85 <= _s[1] <= 125 and 25 <= _s[0] <= 50 and len(_o.data.vertices) > 20000):
            continue
        _ax = min(range(3), key=lambda i: _ext[i]); _perp = [i for i in range(3) if i != _ax]
        _c = (_lo + _hi) / 2
        _hw = []
        for _n, (_l2, _h2) in _B.items():
            if _n == _o.name:
                continue
            _c2 = (_l2 + _h2) / 2; _e2 = _h2 - _l2
            if abs(_c2[_ax] - _c[_ax]) > 120 or max(_e2[_perp[0]], _e2[_perp[1]]) > 45 or abs(_e2[_perp[0]] - _e2[_perp[1]]) > 1.0:
                continue
            if all(abs(_c2[i] - _c[i]) < 8 for i in _perp):
                _hw.append(_c2)
        if len(_hw) < 3:
            continue
        _d = Vector((0, 0, 0))
        for i in _perp:
            _d[i] = float(_np.median([h[i] for h in _hw])) - _c[i]
        if 0.5 < _d.length < 8:
            _movers = [_o] + [scene.objects[_n] for _n, (_l2, _h2) in _B.items() if _n != _o.name
                              and all(abs(((_l2 + _h2) / 2)[i] - _c[i]) < 1.0 for i in _perp)
                              and abs(((_l2 + _h2) / 2)[_ax] - _c[_ax]) < 30]
            for _m in _movers:
                _m.matrix_world = Matrix.Translation(_d * 0.001) @ _m.matrix_world
            _snapped[_o.name] = {"moved_mm": [round(v, 2) for v in _d], "parts": len(_movers)}
    bpy.context.view_layer.update()
    _export_fixes = globals().get("_export_fixes", {})
    _export_fixes["wheels_snapped_to_axles"] = _snapped
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.usd_import(filepath=src)
    scene = bpy.context.scene
MM = 0.001
report = {"source": os.path.basename(src)}
if "_export_fixes" in globals():
    report["export_fixes"] = _export_fixes

def meshes():
    return [o for o in scene.objects if o.type == "MESH"]

def select_only(objs, active=None):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or (objs[0] if objs else None)

# ------------------------------------------------ 1. split merged exports
report["objects_imported"] = len(meshes())
if len(meshes()) < 30:
    for o in list(meshes()):
        select_only([o])
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.separate(type="LOOSE")
        bpy.ops.object.mode_set(mode="OBJECT")
report["parts"] = len(meshes())

# ------------------------------------------------ 1b. units
# Some exports come in at the wrong unit scale (e.g. centimetres read as metres).
# An FTC robot is well under 1 m across, so scale down by 10x steps until it is.
bpy.context.view_layer.update()
_pts = [o.matrix_world @ Vector(c) for o in meshes() for c in o.bound_box]
_extent = max(max(p[i] for p in _pts) - min(p[i] for p in _pts) for i in range(3))
_scale = 1.0
while _extent * _scale > 1.5:
    _scale /= 10
if _scale != 1.0:
    S = Matrix.Scale(_scale, 4)
    for o in [o for o in scene.objects if o.parent is None]:
        o.matrix_world = S @ o.matrix_world
    bpy.context.view_layer.update()
report["unit_scale_applied"] = _scale

# ------------------------------------------------ 2. colours
# a) Some Fusion exports store sRGB colour values in the linear slot, which makes
#    every colour too pale (red -> salmon, black -> grey). Fusion names plain
#    colours "Opaque(R,G,B)", so check those: if the stored value equals R/255
#    the whole file needs converting.
# b) The export also drops material properties, so restore them from Fusion's
#    material names (steel, carbon fibre, clear polycarbonate, matte, glossy...).
import re
def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

def principled(m):
    if not m.use_nodes:
        return None
    return next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)

checks = []
for m in bpy.data.materials:
    hit = re.search(r"Opaque[_(]*(\d+)[_, ]+(\d+)[_, ]+(\d+)", m.name)
    b = principled(m)
    if hit and b and not b.inputs["Base Color"].is_linked:
        named = int(hit.group(1)) / 255
        stored = b.inputs["Base Color"].default_value[0]
        checks.append(abs(stored - named) < abs(stored - srgb_to_linear(named)))
SRGB_STORED = bool(checks) and sum(checks) > len(checks) / 2
report["colour_values_were_srgb"] = SRGB_STORED

recoloured = {}
for m in bpy.data.materials:
    b = principled(m)
    if not b:
        continue
    base = b.inputs["Base Color"]
    # textures lose their mapping without UVs: use the texture's average colour
    if base.is_linked:
        img = next((l.from_node.image for l in base.links if l.from_node.type == "TEX_IMAGE"), None)
        col = (0.05, 0.05, 0.05)
        if img and img.size[0] > 0:
            px = list(img.pixels)
            n = len(px) // 4
            col = tuple(sum(px[i::4]) / n for i in range(3))
        for link in list(base.links):
            m.node_tree.links.remove(link)
        base.default_value = (*col, 1)
    elif SRGB_STORED:
        base.default_value = (*(srgb_to_linear(v) for v in base.default_value[:3]), 1)
    for inp in ("Normal", "Metallic", "Roughness", "Alpha"):
        for link in list(b.inputs[inp].links):
            m.node_tree.links.remove(link)

    name = m.name.lower().replace("_", " ")
    metallic, rough, alpha = 0.0, 0.55, 1.0
    if "glossy" in name or "enamel" in name:
        rough = 0.22
    if "matte" in name:
        rough = 0.7
    if "powder coat" in name:
        rough = 0.6
    if "rubber" in name:
        rough = 0.9
    if any(k in name for k in ("steel", "aluminum", "aluminium", "chrome", "zinc", "brass", "copper")):
        metallic, rough = 1.0, 0.32
        if "black" in name:                                   # black-oxide steel
            base.default_value = (0.02, 0.02, 0.022, 1)
            rough = 0.45
        elif not any(k in name for k in ("brass", "copper")):
            base.default_value = (0.56, 0.57, 0.58, 1)        # satin metal
    if "carbon fiber" in name or "carbon fibre" in name:
        base.default_value = (0.004, 0.004, 0.0045, 1)
        rough = 0.32
    if any(k in name for k in ("polycarbonate", "acrylic", "glass")) and "clear" in name:
        alpha, rough = 0.28, 0.08
    elif "translucent" in name and "matte" not in name:
        # translucent glossy plastics stay see-through; translucent matte ones (servo housings)
        # read as solid grey, as on the real robot
        alpha, rough = 0.55, 0.15
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = rough
    b.inputs["Alpha"].default_value = alpha
    if alpha < 1:
        for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
            try:
                setattr(m, attr, val)
            except (AttributeError, TypeError):
                pass
    col = base.default_value
    recoloured[m.name] = {"colour": "#%02x%02x%02x" % tuple(int(min(1, max(0, v)) ** (1 / 2.2) * 255) for v in col[:3]),
                          "metallic": metallic, "roughness": rough, "alpha": alpha}
# colours confirmed from photos (scripts/colour_overrides.json)
# the overrides file lives in scripts/, two folders up from public/files/<robot>.usdz
_ov_file = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(src)))), "scripts", "colour_overrides.json")
_robot = os.path.splitext(os.path.basename(src))[0]
if os.path.exists(_ov_file):
    for _key, _hex in json.load(open(_ov_file, encoding="utf-8-sig")).get(_robot, {}).items():
        # the material itself and Blender's numbered copies of it ("name.001" from a second import)
        for _m in [m for m in bpy.data.materials if m.name == _key or re.fullmatch(re.escape(_key) + r"\.\d{3}", m.name)]:
            if not principled(_m):
                continue
            # an override is a hex colour, or {"colour": hex, "metallic": 0-1, "roughness": 0-1}
            _spec = _hex if isinstance(_hex, dict) else {"colour": _hex}
            _h = _spec["colour"]
            _rgb = [srgb_to_linear(int(_h[i:i + 2], 16) / 255) for i in (1, 3, 5)]
            principled(_m).inputs["Base Color"].default_value = (*_rgb, 1)
            for _k, _inp in (("metallic", "Metallic"), ("roughness", "Roughness")):
                if _k in _spec:
                    principled(_m).inputs[_inp].default_value = float(_spec[_k])
            recoloured[_m.name] = {**recoloured.get(_m.name, {}), **_spec, "override": True}
report["materials"] = recoloured

# ------------------------------------------------ 3. weld + normals
# Round parts (shafts, hubs, standoffs, pulleys, wheels, motor cans) come out of the CAD export
# with few sides. A part counts as round when nearly all its vertices sit on circles around one
# axis; for those, the edges running around the circumference are split and the new points
# pushed out onto the true circle (same shape, holes and caps; just more sides).
# off by default: Fusion's USDZ export triangulates curves adaptively (no clean rings), so the
# rebuild can't find circles reliably; set ROUND_SIDES=32 to try it on a cleaner export
ROUND_SIDES = int(os.environ.get("ROUND_SIDES", "0"))
round_report = {"parts": 0, "verts_added": 0}
def refine_round(bm):
    import numpy as np
    vs = list(bm.verts)
    if len(vs) < 12 or len(vs) > 6000:
        return
    P = np.array([v.co[:] for v in vs])
    ctr = P.mean(0)
    ext = float(np.ptp(P, axis=0).max())
    if ext <= 0:
        return
    tol = ext * 2e-4
    best = None
    for a in np.linalg.svd(P - ctr, full_matrices=False)[2]:
        d = P - ctr
        h = d @ a
        r = np.linalg.norm(d - np.outer(h, a), axis=1)
        keys = np.round(np.c_[h, r] / tol).astype(np.int64)
        _, inv, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
        inv = inv.ravel()
        frac = float((counts[inv] >= 6).mean())
        if best is None or frac > best[0]:
            best = (frac, a, h, r, inv, counts)
    frac, a, h, r, inv, counts = best
    if frac < 0.85:
        return
    sides = int(np.median(counts[counts >= 6]))
    if sides >= ROUND_SIDES:
        return
    cuts = int(math.ceil(ROUND_SIDES / sides)) - 1
    rings_at = {}
    for i in range(len(vs)):
        if counts[inv[i]] >= 6:
            rings_at.setdefault(int(round(h[i] / tol)), set()).add(float(r[i]))
    index = {v: i for i, v in enumerate(vs)}
    circ = [e for e in bm.edges if inv[index[e.verts[0]]] == inv[index[e.verts[1]]] and counts[inv[index[e.verts[0]]]] >= 6]
    if not circ:
        return
    before = set(bm.verts)
    bmesh.ops.subdivide_edges(bm, edges=circ, cuts=cuts, use_grid_fill=False)
    new = [v for v in bm.verts if v not in before]
    av = Vector(tuple(a)); cv = Vector(tuple(ctr))
    for v in new:
        dv = v.co - cv
        hv = dv.dot(av)
        radial = dv - av * hv
        rv = radial.length
        radii = rings_at.get(int(round(hv / tol)))
        if not radii or rv < 1e-12:
            continue
        target = min((x for x in radii if x >= rv - tol), default=None)
        if target is not None:
            v.co = cv + av * hv + radial.normalized() * target
    faces = list({f for v in new for f in v.link_faces})
    bmesh.ops.triangulate(bm, faces=faces, quad_method="BEAUTY", ngon_method="BEAUTY")
    round_report["parts"] += 1
    round_report["verts_added"] += len(new)
for me in bpy.data.meshes:
    if me.users == 0 or not me.polygons:
        continue
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    if ROUND_SIDES > 0:
        refine_round(bm)
    bm.to_mesh(me); bm.free()
    if "custom_normal" in me.attributes:
        me.attributes.remove(me.attributes["custom_normal"])
    # 40 deg: round parts exported with 10+ sides (shafts, hubs, motors, rims) shade smoothly,
    # while 45 deg chamfers and 90 deg corners stay sharp (60 deg smeared the chamfers around
    # holes in flat parts); costs no file size
    me.set_sharp_from_angle(angle=math.radians(40))

# ------------------------------------------------ 4. find the wheels
bpy.context.view_layer.update()
def bbox_mm(o):
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))) / MM,
            Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))) / MM)
info = {o.name: bbox_mm(o) for o in meshes()}
centre = {n: (a + b) / 2 for n, (a, b) in info.items()}
size = {n: b - a for n, (a, b) in info.items()}
ground = min(a.z for a, _ in info.values())

# a wheel body: round in X-Z (axle along Y) or Y-Z (axle along X), 60-160 mm across,
# narrower than it is wide, and resting on the ground
discs = []
for n in info:
    s, c = size[n], centre[n]
    for axle, (d1, d2, w) in (("y", (s.x, s.z, s.y)), ("x", (s.y, s.z, s.x))):
        dia = (d1 + d2) / 2
        if 60 <= dia <= 160 and abs(d1 - d2) <= 0.04 * dia and (15 if NO_JOIN else 8) <= w <= 0.7 * dia:
            discs.append((n, axle, dia))
# the drive wheels are the lowest of these discs: keep those whose bottom is within 40 mm of the
# lowest disc's bottom (the robot's lowest point can be an odometry pod or a bolt head instead)
if discs:
    _low = min(centre[n].z - dia / 2 for n, _, dia in discs)
    discs = [d for d in discs if (centre[d[0]].z - d[2] / 2) - _low <= (40 if NO_JOIN else 12)]
# group discs that belong to the same wheel (both side plates of one wheel, etc.)
wheels_found = []
for n, axle, dia in sorted(discs, key=lambda d: -d[2]):
    for w in wheels_found:
        if w["axle"] == axle and (centre[n] - w["c"]).length < dia / 2:
            w["discs"].append(n)
            break
    else:
        wheels_found.append({"axle": axle, "c": centre[n].copy(), "discs": [n], "dia": dia})
report["wheels_detected"] = len(wheels_found)
# diagnostics: the roundest big parts, whatever their size or height
_cands = []
for n in info:
    s, c = size[n], centre[n]
    for ax, (d1, d2, w) in (("y", (s.x, s.z, s.y)), ("x", (s.y, s.z, s.x)), ("z", (s.x, s.y, s.z))):
        dia = (d1 + d2) / 2
        if dia > 30 and abs(d1 - d2) <= 0.05 * dia and w < dia:
            _cands.append({"part": n, "axle": ax, "dia": round(dia, 1), "width": round(w, 1),
                           "height_above_ground": round(c.z - ground, 1), "centre": [round(v) for v in c]})
report["round_parts"] = sorted(_cands, key=lambda d: -d["dia"])[:14]
report["ground_mm"] = round(ground, 1)

# front of the robot = perpendicular to the axles (wheels roll forward along it)
axle = max({"x", "y"}, key=lambda a: sum(1 for w in wheels_found if w["axle"] == a)) if wheels_found else "y"
report["axle_direction"] = axle

assigned = set()
joints = []
for w in wheels_found:
    if w["axle"] != axle:
        continue
    body = max(w["discs"], key=lambda n: size[n].x * size[n].z if axle == "y" else size[n].y * size[n].z)
    mn, mx = info[body]
    if axle == "y":
        radius = max(mx.x - mn.x, mx.z - mn.z) / 2
        lo = min(info[n][0].y for n in w["discs"]) - 1.5
        hi = max(info[n][1].y for n in w["discs"]) + 1.5
    else:
        radius = max(mx.y - mn.y, mx.z - mn.z) / 2
        lo = min(info[n][0].x for n in w["discs"]) - 1.5
        hi = max(info[n][1].x for n in w["discs"]) + 1.5
    wc = (mn + mx) / 2
    along = (lambda v: v.y) if axle == "y" else (lambda v: v.x)
    radial = (lambda v: math.hypot(v.x - wc.x, v.z - wc.z)) if axle == "y" else (lambda v: math.hypot(v.y - wc.y, v.z - wc.z))
    parts = []
    for n in info:
        if n in assigned:
            continue
        d = radial(centre[n])
        if d > radius:
            continue
        slack = 6.0 if d <= 0.6 * radius else 0.0        # hub and its bolts stand proud of the side plates
        if along(info[n][0]) < lo - slack or along(info[n][1]) > hi + slack:
            continue
        s = size[n]
        across = max(s.x, s.z) if axle == "y" else max(s.y, s.z)
        if across > 2 * radius + 1:
            continue
        parts.append(n)
    assigned.update(parts)
    centre_w = Vector((wc.x, (lo + hi) / 2, wc.z)) if axle == "y" else Vector(((lo + hi) / 2, wc.y, wc.z))
    # angle of the roller touching the ground (what makes a mecanum wheel push
    # diagonally), measured in the robot's frame: 0 = along the direction of travel
    roller_angle = None
    rollers = [n for n in parts if 0.15 * radius < max(size[n]) < 0.9 * radius]
    if rollers:
        import numpy as np
        low = min(rollers, key=lambda n: centre[n].z)
        o = scene.objects[low]
        v = np.array([tuple(o.matrix_world @ vv.co) for vv in o.data.vertices])
        d = np.linalg.svd(v - v.mean(0), full_matrices=False)[2][0]
        fwd_c, side_c = (d[0], d[1]) if axle == "y" else (d[1], -d[0])
        ang = math.degrees(math.atan2(side_c, fwd_c))
        roller_angle = round((ang + 90) % 180 - 90, 1)
    joints.append({"parts": parts, "centre": centre_w, "dia": radius * 2, "width": hi - lo - 3, "roller_angle": roller_angle,
                   "rollers": sum(1 for n in parts if 0.15 * radius < max(size[n]) < 0.9 * radius)})

# label wheels front/rear and left/right around the middle of the wheelbase
if joints:
    mid = sum((j["centre"] for j in joints), Vector()) / len(joints)
    for j in joints:
        fwd = (j["centre"].x - mid.x) if axle == "y" else (j["centre"].y - mid.y)
        left = (j["centre"].y - mid.y) if axle == "y" else -(j["centre"].x - mid.x)
        j["corner"] = ("f" if fwd >= 0 else "r") + ("l" if left >= 0 else "r")
    if len({j["corner"] for j in joints}) < len(joints):          # e.g. 6-wheel drives
        for k, j in enumerate(sorted(joints, key=lambda j: j["corner"])):
            j["corner"] = f'{j["corner"]}{k}'

# ------------------------------------------------ 5. build joints, merge parts
def to_gltf(v):
    return [round(v[0], 6), round(v[2], 6), round(-v[1], 6)]

spin_axis = (0, 1, 0) if axle == "y" else (-1, 0, 0)    # positive spin = rolling forward
for j in joints:
    e = bpy.data.objects.new(f"joint_wheel_{j['corner']}", None)
    scene.collection.objects.link(e)
    e.location = j["centre"] * MM
    e["joint"] = json.dumps({"type": "spin", "axis": to_gltf(spin_axis), "group": "drive", "label": "Drive"})
    bpy.context.view_layer.update()
    objs = [scene.objects[n] for n in j["parts"]]
    if objs and NO_JOIN:
        for wo in objs:                                    # parts stay separate, parented to the wheel joint
            mw = wo.matrix_world.copy()
            wo.parent = e
            wo.matrix_world = mw
    elif objs:
        select_only(objs)
        bpy.ops.object.join()                              # one piece per wheel
        wheel = bpy.context.view_layer.objects.active
        wheel.name = f"wheel_{j['corner']}"
        mw = wheel.matrix_world.copy()
        wheel.parent = e
        wheel.matrix_world = mw
    j["obj"] = e

# robot-specific mechanisms (slides, servos, spinners): scripts/mech_<Robot>.py
_mech = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(src)))), "scripts",
                     "mech_" + os.path.splitext(os.path.basename(src))[0] + ".py")
if os.path.exists(_mech):
    exec(compile(open(_mech, encoding="utf-8").read(), _mech, "exec"), globals())

fixed = [o for o in meshes() if not (o.parent and o.parent.name.startswith("joint_"))]
if fixed and not NO_JOIN:
    select_only(fixed)
    bpy.ops.object.join()                                  # everything else is one piece
    bpy.context.view_layer.objects.active.name = "chassis"

# robots whose axles run along X get turned so the front is +X like the others
if axle == "x":
    rot = Matrix.Rotation(math.radians(-90), 4, "Z")      # +Y (front) -> +X
    for o in [o for o in scene.objects if o.parent is None]:
        o.matrix_world = rot @ o.matrix_world
    # the wheel joints turn with the robot, so their spin axis (stored in the joint's own
    # frame) is still correct - it must NOT be rewritten here

report["wheels"] = [{"corner": j["corner"], "spinning_parts": len(j["parts"]), "diameter_mm": round(j["dia"], 1),
                     "width_mm": round(j["width"], 1), "rollers_seen": j["rollers"], "bottom_roller_angle_deg": j["roller_angle"]} for j in joints]

# ------------------------------------------------ 6. check render (wheels purple)
for o in meshes():
    if o.name.startswith("wheel_"):
        o.color = (0.6, 0.2, 1, 1)
    elif o.parent and o.parent.name.startswith("joint_"):
        h = sum(map(ord, o.parent.name))                    # a distinct colour per mechanism
        o.color = ((h * 37 % 255) / 255, (h * 91 % 255) / 255, (h * 53 % 255) / 255, 1)
    else:
        o.color = (0.6, 0.6, 0.6, 1)
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "OBJECT"
scene.render.resolution_x, scene.render.resolution_y = 1200, 700
bpy.context.view_layer.update()
pts = [o.matrix_world @ Vector(c) for o in meshes() for c in o.bound_box]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
cam_data = bpy.data.cameras.new("cam"); cam_data.type = "ORTHO"; cam_data.ortho_scale = max(mx - mn) * 1.2
cam = bpy.data.objects.new("cam", cam_data); scene.collection.objects.link(cam); scene.camera = cam
ctr = (mn + mx) / 2
cam.location = ctr + Vector((0.9, -1.2, 0.7)).normalized() * max(mx - mn) * 3
cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
cam_data.clip_end = 100
scene.render.filepath = os.path.join(outdir, "wheels_check.png")
bpy.ops.render.render(write_still=True)
bpy.data.objects.remove(cam)

# ------------------------------------------------ 7. export
bpy.ops.export_scene.gltf(filepath=dst, export_format="GLB", export_apply=True, export_yup=True,
                          export_texcoords=False, export_extras=True,
                          export_draco_mesh_compression_enable=False)
report["raw_glb_mb"] = round(os.path.getsize(dst) / 1e6, 1)
with open(os.path.join(outdir, "report.json"), "w") as f:
    report["round_rebuild"] = round_report
    json.dump(report, f, indent=1)
