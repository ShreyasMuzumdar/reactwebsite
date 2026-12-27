"""Cut the (left) backdrop out of the official CENTERSTAGE field CAD (am-5100), for BlackBox's demo.
The prepared field: 1 unit = 10 m (cm OBJ scaled 1/1000), up = -Y; the field's interior is towards -Z.
Output: the backdrop alone, metres, Z up, origin at the centre of its frame's front base on the floor surface,
its scoring face towards -Y; field wall, trusses, floor tiles and tape left out.
"""
import bpy, json, math, traceback
import numpy as np
from mathutils import Matrix, Vector

OUT = r'__OUT__'
try:
    S = 10.0                                  # file units -> metres
    X0, X1 = -0.1240, -0.0556                 # the backdrop's footprint, file units (x -1240 .. -556 mm)
    Z0, Z1 = 0.1500, 0.2060                   # (z 1500 .. 2060 mm)
    FRONT = (-0.08983, 0.15107)               # frame front base centre (x, z): x -898.3 mm, z 1510.7 mm
    sc = bpy.context.scene

    def wv(o):
        V = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get('co', V); V = V.reshape(-1, 3)
        M = np.array(o.matrix_world)
        return V @ M[:3, :3].T + M[:3, 3]

    keep, drop, tiles = [], [], []
    for o in sc.objects:
        if o.type != 'MESH' or not len(o.data.vertices):
            drop.append(o); continue
        p = [o.matrix_world @ Vector(c) for c in o.bound_box]
        xs = [v.x for v in p]; ys = [v.y for v in p]; zs = [v.z for v in p]
        cx = (max(xs) + min(xs)) / 2; cz = (max(zs) + min(zs)) / 2
        if (max(xs) - min(xs)) > 0.05 and (max(zs) - min(zs)) > 0.05 and (max(ys) - min(ys)) < 0.005:
            tiles.append(o); continue                                  # floor tiles (big and flat), anywhere on the field
        inside = X0 < cx < X1 and Z0 < cz < Z1
        long_piece = (max(xs) - min(xs)) > 0.066                       # wider than the backdrop: wall panels, base strips, trusses
        outside = max(xs) > FRONT[0] + 0.0328 or min(xs) < FRONT[0] - 0.0328   # reaches past the panel's edges (652 mm wide)
        wall = 0.177 < cz < 0.182 and (max(zs) - min(zs)) < 0.004      # wall pieces and brackets in the field wall's plane
        flat = (max(ys) - min(ys)) < 0.0003                            # floor tape
        (keep if inside and not long_piece and not flat and not outside and not wall else drop).append(o)

    # the floor's top surface just in front of the backdrop (up is -Y: the top is the most negative y there)
    # the floor: the median top surface of the field's tiles (up is -Y: a tile's top is its most negative y)
    tops = [float(wv(o)[:, 1].min()) for o in tiles[:400]]
    tile_top = float(np.median(tops)) if tops else None
    # leave out pieces lying entirely below the floor surface (tile interlocks)
    if tile_top is not None:
        below = [o for o in keep if float(wv(o)[:, 1].min()) >= tile_top - 0.00001]
        keep = [o for o in keep if o not in below]
        drop += below
    low = max(float(wv(o)[:, 1].max()) for o in keep)
    floor_y = tile_top if tile_top is not None else low

    bpy.data.batch_remove(drop + tiles)
    # cm -> m, -Y up -> Z up (file z becomes Blender Y), origin at the frame front base centre on the floor
    T = Matrix.Scale(S, 4) @ Matrix.Rotation(math.radians(-90), 4, 'X') @ Matrix.Translation(Vector((-FRONT[0], -floor_y, -FRONT[1])))
    for o in keep:
        o.data = o.data.copy()
        o.data.transform(T @ o.matrix_world)
        o.matrix_world = Matrix.Identity(4)
    groups = {}
    for o in keep:
        m = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else '-'
        groups.setdefault(m, []).append(o)
    for m, objs in groups.items():
        if len(objs) > 1:
            with bpy.context.temp_override(active_object=objs[0], selected_editable_objects=objs):
                bpy.ops.object.join()
    meshes = [o for o in sc.objects if o.type == 'MESH']
    import bmesh
    for o in meshes:                                                    # every face pointing outwards
        bm = bmesh.new(); bm.from_mesh(o.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        bm.to_mesh(o.data); bm.free()
    for i, o in enumerate(meshes):
        o.name = f'cs_backdrop_part_{i}'
    Z = np.vstack([np.array([v.co for v in o.data.vertices]) for o in meshes])
    rep = {'objects_in': len(keep), 'meshes_out': len(meshes), 'tris': sum(len(o.data.polygons) for o in meshes),
           'floor_found': tile_top is not None, 'lowest_below_floor_mm': round((low - floor_y) * S * 1000, 1),
           'size_mm': [round(float(v) * 1000, 1) for v in (Z.max(0) - Z.min(0))],
           'x_range_mm': [round(float(Z[:, 0].min()) * 1000, 1), round(float(Z[:, 0].max()) * 1000, 1)],
           'y_range_mm': [round(float(Z[:, 1].min()) * 1000, 1), round(float(Z[:, 1].max()) * 1000, 1)],
           'z_range_mm': [round(float(Z[:, 2].min()) * 1000, 1), round(float(Z[:, 2].max()) * 1000, 1)]}
    json.dump(rep, open(OUT + '/cs_backdrop.json', 'w'), indent=1)
    bpy.ops.export_scene.gltf(filepath=OUT + '/cs_backdrop_raw.glb', export_format='GLB', export_apply=True, export_yup=True)
except BaseException:
    open(OUT + '/cut_error.txt', 'w').write(traceback.format_exc())
