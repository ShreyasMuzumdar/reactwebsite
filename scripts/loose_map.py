"""Looser second matching pass between an old part list and a new one (same frame after an offset).
Keeps every strict match from <map.json>, then matches the old parts in <wanted> (names, one per
line) that are still missing: centre within 6 mm, size within 3.5 mm or 15 %, nearest first, never
reusing a new part. Writes <out.json> {offset_mm, map, loose_added, still_missing}.
Usage: blender --background --factory-startup --python loose_map.py -- <old.txt> <new.txt> <map.json> <wanted.txt> <out.json>
"""
import sys, re, json

old_f, new_f, map_f, want_f, out_f = sys.argv[sys.argv.index("--") + 1:][:5]
pat = re.compile(r"^(\S+)\s+\S+\s+c\(\s*([-0-9.]+),\s*([-0-9.]+),\s*([-0-9.]+)\)\s+s\(\s*([0-9.]+),\s*([0-9.]+),\s*([0-9.]+)\)")

def load(path):
    rows = {}
    for line in open(path, encoding="utf-8"):
        m = pat.match(line)
        if m:
            v = [float(x) for x in m.groups()[1:]]
            rows[m.group(1)] = (v[:3], v[3:])
    return rows

old, new = load(old_f), load(new_f)
mj = json.load(open(map_f, encoding="utf-8"))
off = mj["offset_mm"]
mapping = {k: v for k, v in mj["map"].items() if v}
used = set(mapping.values())
wanted = [w.strip() for w in open(want_f, encoding="utf-8") if w.strip()]
cands = []
for n in wanted:
    if n in mapping or n not in old:
        continue
    (c, s) = old[n]
    t = [c[i] + off[i] for i in range(3)]
    for nn, (c2, s2) in new.items():
        d = sum((c2[i] - t[i]) ** 2 for i in range(3)) ** 0.5
        if d >= 6:
            continue
        if all(abs(s2[i] - s[i]) < max(3.5, 0.15 * s[i]) for i in range(3)):
            cands.append((d, n, nn))
added = 0
for d, n, nn in sorted(cands):
    if n in mapping or nn in used:
        continue
    mapping[n] = nn; used.add(nn); added += 1
missing = [n for n in wanted if n not in mapping]
json.dump({"offset_mm": off, "map": mapping, "loose_added": added, "still_missing": missing},
          open(out_f, "w", encoding="utf-8"), indent=0)
