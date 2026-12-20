"""Map the old (USDZ) BlackBox part names to bodies in the new OBJ export by position and size.
Usage: blender --background <work_reduced.blend> --python map_new.py -- <old_parts.txt> <out.json>
"""
import bpy, sys, re, json, math
import numpy as np
from mathutils import Matrix, Vector

_a = sys.argv[sys.argv.index("--") + 1:]
old_file, out = _a[:2]
MODE = _a[2] if len(_a) > 2 else "blackbox"            # orientation fix: blackbox | none | mantis
scene = bpy.context.scene
R = Matrix.Rotation(math.radians(-90), 4, "X")          # the OBJ was Z-up; the importer assumed Y-up
if MODE == "blackbox":                                 # levelled like scripts/fix_BlackBox.py
    R = Matrix.Rotation(math.atan2(-181.3 - (-209.0), 729.85 - 410.5), 4, "X") @ R
elif MODE == "mantis":                                 # MantisBot's export was already Y-up
    R = Matrix.Rotation(math.radians(90), 4, "X") @ R
new = []
for o in scene.objects:
    if o.type != "MESH":
        continue
    p = [R @ o.matrix_world @ Vector(c) for c in o.bound_box]
    mn = np.array([min(v[i] for v in p) for i in range(3)]) * 1000
    mx = np.array([max(v[i] for v in p) for i in range(3)]) * 1000
    new.append((o.name, (mn + mx) / 2, mx - mn))
names = [n for n, _, _ in new]
C = np.array([c for _, c, _ in new]); S = np.array([s for _, _, s in new])

old = []
for line in open(old_file, encoding="utf-8"):
    m = re.match(r"(\S+)\s+(\S+)\s+c\(\s*([-0-9.]+),\s*([-0-9.]+),\s*([-0-9.]+)\)\s+s\(\s*([0-9.]+),\s*([0-9.]+),\s*([0-9.]+)\)", line)
    if m:
        old.append((m.group(1), np.array([float(m.group(i)) for i in (3, 4, 5)]), np.array([float(m.group(i)) for i in (6, 7, 8)])))

def match(offset, tol_c=2.5, tol_s=None):
    res, used = {}, set()
    for n, c, s in old:
        d = np.linalg.norm(C - (c + offset), axis=1)
        # the old USDZ drew curves more coarsely, so allow 2 mm or 6 % of the size
        lim = np.maximum(2.0, 0.06 * s)
        ok = np.where((d < tol_c) & (np.abs(S - s) < lim).all(1))[0]
        ok = [i for i in ok if i not in used]
        if ok:
            i = min(ok, key=lambda k: d[k])
            res[n] = names[i]; used.add(i)
    return res

# try all 24 right-angle orientations; for each, line up the large distinctive parts by size to get
# the shift, then count how many old parts land on a new part of the same size
import itertools
C0, S0 = C.copy(), S.copy()
best = None
for perm in itertools.permutations(range(3)):
    for signs in itertools.product((1, -1), repeat=3):
        Q = np.zeros((3, 3))
        for r, (p, s_) in enumerate(zip(perm, signs)):
            Q[r, p] = s_
        if np.linalg.det(Q) < 0:
            continue
        C = C0 @ Q.T; S = np.abs(S0 @ Q.T)
        diffs = []
        for n, c, s in old:
            if s.max() < 80:
                continue
            j = np.argmin(np.abs(S - s).max(1))
            if np.abs(S[j] - s).max() < 0.8:
                diffs.append(C[j] - c)
        if len(diffs) < 3:
            continue
        offset = np.median(np.array(diffs), axis=0)
        res = match(offset)
        if best is None or len(res) > len(best[0]):
            best = (res, offset, Q.copy())
res, offset, Q = best
# second, looser pass for what the strict pass missed (coarse old tessellation inflates boxes;
# mechanisms can sit a few mm differently): centre within 6 mm, size within 3.5 mm or 15 %, nearest first
_used = set(names.index(v) for v in res.values())
_cands = []
for n, cc, ss in old:
    if n in res:
        continue
    d = np.linalg.norm(C - (cc + offset), axis=1)
    lim = np.maximum(3.5, 0.15 * ss)
    for i in np.where((d < 6.0) & (np.abs(S - ss) < lim).all(1))[0]:
        _cands.append((float(d[i]), n, int(i)))
_loose = 0
for dd, n, i in sorted(_cands):
    if n in res or i in _used:
        continue
    res[n] = names[i]; _used.add(i); _loose += 1
json.dump({"rotation": Q.tolist(), "offset_mm": [round(float(x), 2) for x in offset], "old_parts": len(old), "new_bodies": len(new),
           "matched": len(res), "loose_matches": _loose, "map": res}, open(out, "w"), indent=0)
