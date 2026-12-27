"""Compare two exports that share part names: the global offset (median over same-named parts) and the
parts that differ after removing it (new, missing, moved or resized).
Usage: blender --background --factory-startup --python diff_exports.py -- <prev.txt> <new.txt> <out.json>
"""
import sys, re, json, statistics

prev_f, new_f, out_f = sys.argv[sys.argv.index("--") + 1:][:3]
pat = re.compile(r"^(\S+)\s+(\S+)\s+c\(\s*([-0-9.]+),\s*([-0-9.]+),\s*([-0-9.]+)\)\s+s\(\s*([0-9.]+),\s*([0-9.]+),\s*([0-9.]+)\)")

def load(path):
    rows = {}
    for line in open(path, encoding="utf-8"):
        m = pat.match(line)
        if m:
            v = [float(x) for x in m.groups()[2:]]
            rows[m.group(1)] = (v[:3], v[3:], m.group(2))
    return rows

prev, new = load(prev_f), load(new_f)
common = [n for n in new if n in prev]
off = [statistics.median(new[n][0][i] - prev[n][0][i] for n in common) for i in range(3)]
same, moved = 0, []
for n in common:
    (c, s, mat), (pc, ps, pmat) = new[n], prev[n]
    d = sum((c[i] - off[i] - pc[i]) ** 2 for i in range(3)) ** 0.5
    ds = max(abs(s[i] - ps[i]) for i in range(3))
    if d < 0.5 and ds < 0.5:
        same += 1
    else:
        moved.append([n, round(d, 1), round(ds, 1), [round(c[i] - off[i], 1) for i in range(3)], [round(x, 1) for x in s], mat[:24]])
only_new = [[n, [round(new[n][0][i] - off[i], 1) for i in range(3)], [round(x, 1) for x in new[n][1]], new[n][2][:24]] for n in new if n not in prev]
only_prev = [[n, [round(x, 1) for x in prev[n][0]], [round(x, 1) for x in prev[n][1]], prev[n][2][:24]] for n in prev if n not in new]
json.dump({"offset_mm": [round(x, 3) for x in off], "common": len(common), "identical": same,
           "moved_or_resized": sorted(moved, key=lambda r: -max(r[4])), "only_in_new": sorted(only_new, key=lambda r: -max(r[2])),
           "only_in_prev": sorted(only_prev, key=lambda r: -max(r[2]))}, open(out_f, "w", encoding="utf-8"), indent=0)
