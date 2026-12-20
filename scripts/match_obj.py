"""Match the bodies of sub-assembly OBJ files to parts of the full robot.

A body's surface area and its area-weighted centroid don't change under a rigid
move, so: match each OBJ body to robot parts with (nearly) the same area, then
find the single rigid transform (Kabsch + RANSAC) that lines the most matches
up. Every OBJ body that lands on a robot part of the same area is that part.

Usage: blender --background --factory-startup --python match_obj.py -- <robot.usdz> <out.json> <name=a.obj> [name=b.obj ...]
"""
import bpy, bmesh, sys, json, random
import numpy as np
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
robot_path, out_path, specs = args[0], args[1], args[2:]

def area_and_centroid(obj, scale):
    """Surface area (mm^2) and area-weighted centroid (mm) in world space."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.transform(obj.matrix_world)
    total, acc = 0.0, Vector((0, 0, 0))
    for f in bm.faces:
        a = f.calc_area()
        total += a
        acc += f.calc_center_median() * a
    bm.free()
    if total == 0:
        return 0.0, Vector((0, 0, 0))
    return total * scale * scale, (acc / total) * scale

# ---- robot parts (metres -> mm), only the slide / carriage / wrist region
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.usd_import(filepath=robot_path)
robot = {}
for o in bpy.context.scene.objects:
    if o.type != "MESH":
        continue
    a, c = area_and_centroid(o, 1000.0)
    if 560 < c.x < 960 and 180 < c.y < 410 and -90 < c.z < 180:
        robot[o.name] = (a, np.array(c))
names = list(robot)
r_area = np.array([robot[n][0] for n in names])
r_cent = np.array([robot[n][1] for n in names])

def kabsch(P, Q):
    """Rotation R and translation t with R @ P + t ~= Q (rows are points)."""
    pc, qc = P.mean(0), Q.mean(0)
    H = (P - pc).T @ (Q - qc)
    U, _, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    D = np.diag([1, 1, d])
    R = Vt.T @ D @ U.T
    return R, qc - R @ pc

result = {}
for spec in specs:
    label, path = spec.split("=", 1)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.obj_import(filepath=path, use_split_groups=True)
    bodies = []
    for o in bpy.context.scene.objects:
        if o.type == "MESH":
            a, c = area_and_centroid(o, 10.0)      # OBJ from Fusion is in cm
            bodies.append((o.name, a, np.array(c)))

    # candidate robot parts for each body: same surface area within 1 %
    cands = []
    for bname, a, c in bodies:
        idx = np.where(np.abs(r_area - a) <= 0.01 * a + 2.0)[0]
        cands.append(list(idx))

    # RANSAC: pick 3 bodies with distinctive areas, try their candidates, keep the
    # transform under which the most bodies land on a same-area robot part
    rng = random.Random(1)
    usable = [i for i, cs in enumerate(cands) if 0 < len(cs) <= 6]
    best = (0, None)
    for _ in range(4000):
        if len(usable) < 3:
            break
        tri = rng.sample(usable, 3)
        P = np.array([bodies[i][2] for i in tri])
        if np.linalg.matrix_rank(P - P.mean(0)) < 2:
            continue
        Q = np.array([r_cent[rng.choice(cands[i])] for i in tri])
        R, t = kabsch(P, Q)
        moved = (R @ np.array([b[2] for b in bodies]).T).T + t
        hits = sum(1 for i, m in enumerate(moved)
                   if cands[i] and np.min(np.linalg.norm(r_cent[cands[i]] - m, axis=1)) < 1.5)
        if hits > best[0]:
            best = (hits, (R, t))
    if best[1] is None:
        result[label] = {"error": "no alignment found"}
        continue

    # refine on all inliers, then assign each body to its robot part
    R, t = best[1]
    for _ in range(3):
        moved = (R @ np.array([b[2] for b in bodies]).T).T + t
        pairs = []
        for i, m in enumerate(moved):
            if cands[i]:
                d = np.linalg.norm(r_cent[cands[i]] - m, axis=1)
                if d.min() < 1.5:
                    pairs.append((i, cands[i][int(d.argmin())]))
        R, t = kabsch(np.array([bodies[i][2] for i, _ in pairs]), np.array([r_cent[j] for _, j in pairs]))
    moved = (R @ np.array([b[2] for b in bodies]).T).T + t
    matched, unmatched, used = {}, [], set()
    for i, m in enumerate(moved):
        d = np.linalg.norm(r_cent - m, axis=1)
        ok = [j for j in np.argsort(d)[:5] if d[j] < 1.5 and abs(r_area[j] - bodies[i][1]) <= 0.01 * bodies[i][1] + 2.0 and j not in used]
        if ok:
            used.add(ok[0])
            matched[bodies[i][0]] = names[ok[0]]
        else:
            unmatched.append({"body": bodies[i][0], "area": round(bodies[i][1], 1),
                              "lands_at": [round(v, 1) for v in m]})
    errs = [float(np.linalg.norm(r_cent[names.index(r)] - moved[[b[0] for b in bodies].index(o)]))
            for o, r in matched.items()]
    result[label] = {"bodies": len(bodies), "matched": len(matched), "rms_mm": round(float(np.sqrt(np.mean(np.square(errs)))), 3) if errs else None,
                     "robot_parts": sorted(set(matched.values())), "unmatched": unmatched,
                     "R": R.tolist(), "t": [float(v) for v in t],
                     "matched_bodies": matched}

with open(out_path, "w") as f:
    json.dump(result, f, indent=1)
