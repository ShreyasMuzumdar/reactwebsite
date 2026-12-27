"""Check MantisBot's slide belt offline: pose the extension the way the viewer does (translate + follow
joints), rebuild the cable path with the viewer's math (updateCable in RobotRig.tsx), and render it side-on.
Usage: blender --background <MantisBot.blend> --python cable_check.py -- <out_prefix> <pivot_deg> <ext_pcts comma>
"""
import bpy, json, math, sys
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
out_prefix, pivot_deg, exts = argv[0], float(argv[1]), [float(x) for x in argv[2].split(",")]
sc = bpy.context.scene
objs = {o.name: o for o in sc.objects}

def gl_to_bl(a):            # glTF (x, y, z) -> Blender (x, -z, y)
    return Vector((a[0], -a[2], a[1]))

joints = {n: json.loads(o["joint"]) for n, o in objs.items() if "joint" in o}
rest = {n: objs[n].matrix_world.copy() for n in joints}
rest_local = {n: (objs[n].location.copy(), objs[n].rotation_quaternion.copy() if objs[n].rotation_mode == "QUATERNION" else objs[n].rotation_euler.to_quaternion()) for n in joints}
cable_meta = joints["joint_cable_slides"]
stops = cable_meta["stops"]
rest_node = {s["node"]: objs[s["node"]].matrix_world.copy() for s in stops}

def pose(pivot, ext_m):
    vals = {"joint_pivot": pivot, "joint_extend": ext_m}
    for n, m in joints.items():
        o = objs[n]
        loc, q = rest_local[n]
        o.rotation_mode = "QUATERNION"
        o.location = loc.copy(); o.rotation_quaternion = q.copy()
        if m["type"] == "rotate" and n in vals:
            ax = (q @ gl_to_bl(m["axis"])).normalized() if False else gl_to_bl(m["axis"]).normalized()
            o.rotation_quaternion = q @ Matrix.Rotation(math.radians(vals[n]), 4, ax).to_quaternion()
        elif m["type"] in ("translate", "follow"):
            if m["type"] == "translate":
                d = vals.get(n, 0.0)
            else:
                src = m.get("driver") or m.get("source") or "joint_extend"
                d = vals.get(src, 0.0) * float(m.get("factor", m.get("ratio", 1.0)))
            ax = (q @ gl_to_bl(m["axis"]).normalized())
            o.location = loc + ax * d
    bpy.context.view_layer.update()

def cable_path():
    n = gl_to_bl(cable_meta["axis"]).normalized()
    u = (Vector((1, 0, 0)) - n * n.x).normalized(); v = n.cross(u)
    C, depth = [], 0.0
    for s in stops:
        node = objs[s["node"]]
        M = node.matrix_world @ rest_node[s["node"]].inverted()
        p = M @ gl_to_bl(s["p"])
        C.append((p.dot(u), p.dot(v))); depth += p.dot(n)
    depth /= len(stops)
    N = len(stops); tin = [None] * N; tout = [None] * N
    closed = cable_meta.get("closed", True)
    for i in range(N if closed else N - 1):
        k2 = (i + 1) % N
        r1, r2 = stops[i]["r"] * stops[i]["s"], stops[k2]["r"] * stops[k2]["s"]
        dx, dy = C[k2][0] - C[i][0], C[k2][1] - C[i][1]
        L = math.hypot(dx, dy) or 1e-9
        ux, uy = dx / L, dy / L
        k = max(-1, min(1, (r2 - r1) / L)); h = math.sqrt(1 - k * k)
        nx, ny = k * ux - h * uy, k * uy + h * ux
        tout[i] = (C[i][0] - r1 * nx, C[i][1] - r1 * ny)
        tin[k2] = (C[k2][0] - r2 * nx, C[k2][1] - r2 * ny)
    path = []
    for i in range(N):
        s = stops[i]
        if not closed and i == 0:
            path.append(tout[0]); continue
        if not closed and i == N - 1:
            path.append(tin[N - 1]); continue
        a0 = math.atan2(tin[i][1] - C[i][1], tin[i][0] - C[i][0])
        a1 = math.atan2(tout[i][1] - C[i][1], tout[i][0] - C[i][0])
        if s["s"] > 0:
            while a1 < a0: a1 += 2 * math.pi
        else:
            while a1 > a0: a1 -= 2 * math.pi
        steps = max(1, math.ceil(abs(a1 - a0) / 0.2))
        for t in range(steps + 1):
            a = a0 + (a1 - a0) * t / steps
            path.append((C[i][0] + s["r"] * math.cos(a), C[i][1] + s["r"] * math.sin(a)))
    L = sum(math.dist(path[i], path[(i + 1) % len(path)]) for i in range(len(path) if closed else len(path) - 1))
    return [u * a + v * b + n * depth for a, b in path], L, closed
    return [u * a + v * b + n * depth for a, b in path], L

mat = bpy.data.materials.new("cable_check"); mat.diffuse_color = (1.0, 0.45, 0.0, 1)
for ob in sc.objects:
    if ob.type == "MESH" and any(sl.material and "Carbon" in sl.material.name for sl in ob.material_slots):
        ob.hide_render = True
sc.render.engine = "BLENDER_WORKBENCH"; sc.display.shading.light = "STUDIO"; sc.display.shading.color_type = "MATERIAL"
sc.render.resolution_x, sc.render.resolution_y = 1400, 700
cd = bpy.data.cameras.new("cc"); cd.type = "ORTHO"; cd.ortho_scale = 0.75; cd.clip_end = 10
cam = bpy.data.objects.new("cc", cd); sc.collection.objects.link(cam); sc.camera = cam
report = {}
for e in exts:
    pose(pivot_deg, e / 100 * 1.035)
    pts, L, closed = cable_path()
    me = bpy.data.meshes.new("cab"); vs = []; fs = []
    for i, p in enumerate(pts):
        a = pts[i - 1]; b = pts[(i + 1) % len(pts)]
        t = (b - a).normalized(); nrm = Vector((0, 1, 0)).cross(t).normalized() * 0.0012
        vs += [p - nrm + Vector((0, 0.006, 0)), p + nrm + Vector((0, 0.006, 0))]
    for i in range(len(pts) if closed else len(pts) - 1):
        j = (i + 1) % len(pts); fs.append((2 * i, 2 * i + 1, 2 * j + 1, 2 * j))
    me.from_pydata(vs, [], fs); me.materials.append(mat)
    ob = bpy.data.objects.new(f"cab_{e}", me); sc.collection.objects.link(ob)
    c = sum(pts, Vector()) / len(pts)
    cam.location = Vector((c.x, 0.2789 + 0.30, c.z)); cam.rotation_euler = (Vector((c.x, 0.2789, c.z)) - cam.location).to_track_quat("-Z", "Z").to_euler()
    cd.clip_start = 0.30 - 0.012
    cd.ortho_scale = max(0.55, (max(p.x for p in pts) - min(p.x for p in pts)) * 1.15)
    sc.render.filepath = f"{out_prefix}_{int(e)}.png"
    bpy.ops.render.render(write_still=True)
    ob.hide_render = True
    report[int(e)] = round(L * 1000, 1)
open(out_prefix + "_lengths.json", "w").write(json.dumps(report))
