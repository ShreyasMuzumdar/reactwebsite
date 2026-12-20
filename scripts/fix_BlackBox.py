"""Corrections to the BlackBoxV2 Fusion OBJ export, run by rig_wheels.py right after the robot is
stood upright (upright frame, metres).

1. The back-right wheel (.272) and its hub (.269) slipped 5.2 mm down and 0.5 mm off their axle;
   the axle's bearings, collars and shaft are at Y 730.1, Z -209.0 mm. Put them back on it.
2. The whole export is tipped 5.0 deg nose-up: both intake-end axles sit at Z -181.3 mm and both
   hook-end axles at -209.0 mm, 318.5 mm apart. Level it so all four wheels touch the ground, as on
   the real robot (this also brings the slides back to their real angle).
"""
_shift = Vector((0.0, 0.5, 5.2)) * 0.001
for _n in ("Body1:272", "Body1:269"):
    _o = bpy.data.objects.get(_n)
    if _o is not None:
        _o.matrix_world = Matrix.Translation(_shift) @ _o.matrix_world
_pitch = math.atan2(-181.3 - (-209.0), 729.85 - 410.5)   # rise of the intake end over the wheelbase
_level = Matrix.Rotation(_pitch, 4, "X")
for _o in [o for o in scene.objects if o.parent is None]:
    _o.matrix_world = _level @ _o.matrix_world
bpy.context.view_layer.update()
_export_fixes = {"levelled_deg": round(math.degrees(_pitch), 2), "back_right_wheel_moved_mm": [0.0, 0.5, 5.2]}
# 3. Odometry pods: spring-loaded dead wheels that ride on the floor at the same level as the drive
#    wheels. The CAD shows them at full extension, hanging below the drive wheels (lowest points
#    -204.0 / -201.6 / -195.5 mm vs the drive wheels' -193.3 mm), so lift each pod by its gap.
#    Boxes are in the levelled frame (mm); only parts under 100 mm (the pod, not the chassis) move.
_PODS = {"right": ((85, 125, 615, 690, -215, -140), 10.7),
         "left": ((-215, -172, 615, 690, -215, -140), 8.3),
         "middle": ((-100, -15, 715, 780, -215, -140), 2.2)}
_pod_moved = {}
for _pod, ((x0, x1, y0, y1, z0, z1), _dz) in _PODS.items():
    _moved = []
    for _o in [o for o in scene.objects if o.type == "MESH"]:
        _pts = [_o.matrix_world @ Vector(c) for c in _o.bound_box]
        _mn = Vector((min(p.x for p in _pts), min(p.y for p in _pts), min(p.z for p in _pts))) * 1000
        _mx = Vector((max(p.x for p in _pts), max(p.y for p in _pts), max(p.z for p in _pts))) * 1000
        _c = (_mn + _mx) / 2
        if x0 <= _c.x <= x1 and y0 <= _c.y <= y1 and z0 <= _c.z <= z1 and max(_mx - _mn) < 100:
            _o.matrix_world = Matrix.Translation(Vector((0, 0, _dz * 0.001))) @ _o.matrix_world
            _moved.append(_o.name)
    _pod_moved[_pod] = len(_moved)
bpy.context.view_layer.update()
_export_fixes["odometry_pods_raised"] = _pod_moved