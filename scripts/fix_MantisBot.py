"""Corrections to the MantisBot Fusion OBJ export, run by rig_wheels.py right after the upright turn.

Unlike BlackBox and Shreybot, this export was already Y-up, so the generic upright turn (-90 deg
about X) lies it on its side (the wheels end up on the -Y side). Turn it back (+90 deg about X).
"""
_back = Matrix.Rotation(math.radians(90), 4, "X")
for _o in [o for o in scene.objects if o.parent is None]:
    _o.matrix_world = _back @ _o.matrix_world
bpy.context.view_layer.update()
_export_fixes = {"upright_turn_undone": True}

# The new export doesn't include the claw: reuse the one from Shreyas's Claw.obj (Fusion OBJ, cm).
# Its transform onto the old robot was found by matching its bodies to the old robot's parts
# (scripts/match_obj.py, 30 of 31 bodies, 0.005 mm rms). From the old robot to this export, shift by
# where the side gears sit now vs then (the frame offset plus the wrist's own few mm).
import json as _json
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(src))))
_maps = os.path.join(_root, "scripts", "maps")
_CT = _json.load(open(os.path.join(_maps, "MantisBot_claw_transform.json"), encoding="utf-8"))["claw"]
_MP = _json.load(open(os.path.join(_maps, "MantisBot_map.json"), encoding="utf-8"))["map"]
def _ctr(o):
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return (lo + hi) / 2 * 1000, (hi - lo) * 1000
_mid_new = (_ctr(scene.objects[_MP["Body1.543"]])[0] + _ctr(scene.objects[_MP["Body1.001"]])[0]) / 2
_shift = _mid_new - Vector((883.3, 292.45, 58.0))
_R4 = Matrix.Identity(4)
for _i in range(3):
    for _k in range(3):
        _R4[_i][_k] = _CT["R"][_i][_k]
_place = Matrix.Translation((Vector(_CT["t"]) + _shift) * 0.001) @ _R4 @ Matrix.Scale(0.01, 4)
_before = set(scene.objects)
_robot = [o for o in scene.objects if o.type == "MESH"]
_rc = [(_ctr(o)) for o in _robot]
bpy.ops.wm.obj_import(filepath=os.path.join(os.path.dirname(os.path.abspath(src)), "Claw.obj"), use_split_groups=True)
_claw = [o for o in scene.objects if o not in _before and o.type == "MESH"]
_kept = _dropped = 0
for _o in _claw:
    _o.matrix_world = _place @ _o.matrix_world
bpy.context.view_layer.update()
# the claw body that never matched the old robot (Claw.obj's "Body1:30") is a duplicate servo horn sitting
# on the robot's own hyper hub (.30): leave it out (Shreyas)
import re as _re
_unmatched_bodies = {u["body"] for u in _CT.get("unmatched", [])}
for _o in list(_claw):
    if _re.sub(r"\.\d{3}$", "", _o.name) in _unmatched_bodies:
        _claw.remove(_o); bpy.data.objects.remove(_o, do_unlink=True); _dropped += 1
for _o in _claw:
    _c, _s = _ctr(_o)
    if any((_c - c2).length < 2.0 and all(abs(_s[i] - s2[i]) < 2.0 for i in range(3)) for c2, s2 in _rc):
        bpy.data.objects.remove(_o, do_unlink=True); _dropped += 1      # already in the new export
    else:
        _kept += 1
bpy.context.view_layer.update()
_export_fixes["claw_reused_from_Claw_obj"] = {"bodies_added": _kept, "duplicates_dropped": _dropped,
                                              "shift_mm": [round(v, 2) for v in _shift]}
