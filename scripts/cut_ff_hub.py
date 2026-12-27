"""Cut the red alliance shipping hub out of the official Freight Frenzy field CAD (am-4500), for the demo.
The prepared field is in file units where 1 unit = 10 m (cm OBJ scaled 1/1000), with up = -Y.
Output: the hub alone, metres, Z up, centred, with the field's floor surface at z = 0; floor tape left out.
"""
import bpy, json, math, traceback
import numpy as np
from mathutils import Matrix, Vector

OUT = r'__OUT__'
try:
    S = 10.0                       # file units -> metres
    HUB = (0.0610, -0.0285)        # red hub centre in file units (x, z)
    R = 0.026                      # 26 cm in file units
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
        if (max(xs) - min(xs)) > 0.05 and min(xs) < HUB[0] < max(xs) and min(zs) < HUB[1] < max(zs):
            tiles.append(o); continue                                 # big floor pieces under the hub
        flat = (max(ys) - min(ys)) < 0.0003                          # floor tape: under 3 mm thick
        if math.hypot(cx - HUB[0], cz - HUB[1]) < R and (max(xs) - min(xs)) < 0.06 and not flat:
            keep.append(o)
        else:
            drop.append(o)

    # leave out anything that reaches beyond the bottom tier (18 in across): thin field pieces next to the hub
    keep2 = []
    for o in keep:
        W = wv(o)
        (keep2 if np.hypot(W[:, 0] - HUB[0], W[:, 2] - HUB[1]).max() < 0.0235 else drop).append(o)
    keep = keep2

    # the floor's top surface right under the hub (up is -Y: the top is the most negative y there)
    tile_top = None
    for o in tiles:
        W = wv(o)
        near = W[np.hypot(W[:, 0] - HUB[0], W[:, 2] - HUB[1]) < 0.03]
        if len(near):
            m = float(near[:, 1].min())
            tile_top = m if tile_top is None else min(tile_top, m)
    # leave out pieces lying entirely below the floor surface (the foam tiles' interlocking edges)
    if tile_top is not None:
        below = [o for o in keep if float(wv(o)[:, 1].min()) >= tile_top - 0.00001]
        keep = [o for o in keep if o not in below]
        drop += below
    hub_low = max(float(wv(o)[:, 1].max()) for o in keep)         # the hub's lowest point (most positive y)
    floor_y = tile_top if tile_top is not None else hub_low

    bpy.data.batch_remove(drop + tiles)
    T = Matrix.Scale(S, 4) @ Matrix.Rotation(math.radians(-90), 4, 'X') @ Matrix.Translation(Vector((-HUB[0], -floor_y, -HUB[1])))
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
    # the CAD has some faces pointing inwards (they vanish in a browser, which draws only front faces):
    # make every face point outwards
    import bmesh
    for o in meshes:
        bm = bmesh.new(); bm.from_mesh(o.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        bm.to_mesh(o.data); bm.free()
    for i, o in enumerate(meshes):
        o.name = f'ff_hub_part_{i}'
    Z = np.vstack([np.array([v.co for v in o.data.vertices]) for o in meshes])
    rep = {'objects_in': len(keep), 'meshes_out': len(meshes), 'tris': sum(len(o.data.polygons) for o in meshes),
           'floor_found': tile_top is not None,
           'hub_lowest_below_floor_mm': round((hub_low - floor_y) * S * 1000, 1),
           'size_mm': [round(float(v) * 1000, 1) for v in (Z.max(0) - Z.min(0))],
           'z_range_mm': [round(float(Z[:, 2].min()) * 1000, 1), round(float(Z[:, 2].max()) * 1000, 1)]}
    json.dump(rep, open(OUT + '/ff_hub.json', 'w'), indent=1)
    bpy.ops.export_scene.gltf(filepath=OUT + '/ff_hub_raw.glb', export_format='GLB', export_apply=True, export_yup=True)
except BaseException:
    open(OUT + '/cut_error.txt', 'w').write(traceback.format_exc())
