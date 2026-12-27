"""Match the parts of a re-exported robot to the previous export's (same frame) by position and size.
Strict pass (centre < 1.5 mm, sizes < 1 mm), then loose (centre < 4 mm, sizes < 2 mm or 10 %), nearest
first, each part used once. Writes {new_name: previous_name} and the unmatched on each side.
Usage: blender --background --factory-startup --python rename_map.py -- <prev.txt> <new.txt> <out.json>
"""
import sys, re, json

prev_f, new_f, out_f = sys.argv[sys.argv.index("--") + 1:][:3]
pat = re.compile(r"^(\S+)\s+\S+\s+c\(\s*([-0-9.]+),\s*([-0-9.]+),\s*([-0-9.]+)\)\s+s\(\s*([0-9.]+),\s*([0-9.]+),\s*([0-9.]+)\)")

def load(path):
    rows = {}
    for line in open(path, encoding="utf-8"):
        m = pat.match(line)
        if m:
            v = [float(x) for x in m.groups()[1:]]
            rows[m.group(1)] = (v[:3], v[3:])
    return rows

prev, new = load(prev_f), load(new_f)
# coarse grid so the search is fast
grid = {}
for n, (c, s) in prev.items():
    grid.setdefault(tuple(int(x // 10) for x in c), []).append(n)

def near(c):
    k = [int(x // 10) for x in c]
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                yield from grid.get((k[0] + dx, k[1] + dy, k[2] + dz), [])

mapping, used = {}, set()
for tol_c, tol_s, rel in ((1.5, 1.0, 0.0), (4.0, 2.0, 0.10)):
    cands = []
    for n, (c, s) in new.items():
        if n in mapping:
            continue
        for p in near(c):
            if p in used:
                continue
            pc, ps = prev[p]
            d = sum((pc[i] - c[i]) ** 2 for i in range(3)) ** 0.5
            if d < tol_c and all(abs(ps[i] - s[i]) < max(tol_s, rel * ps[i]) for i in range(3)):
                cands.append((d, n, p))
    for d, n, p in sorted(cands):
        if n in mapping or p in used:
            continue
        mapping[n] = p; used.add(p)
json.dump({"new_to_prev": mapping, "matched": len(mapping), "new_parts": len(new), "prev_parts": len(prev),
           "new_unmatched": sorted(n for n in new if n not in mapping),
           "prev_unmatched": sorted(p for p in prev if p not in used)},
          open(out_f, "w", encoding="utf-8"), indent=0)
