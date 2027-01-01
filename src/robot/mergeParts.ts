import * as THREE from 'three';

/**
 * Joins everything that moves together and has the same material into one mesh, so a robot of 1,800 parts is drawn in
 * about 140 pieces instead of 1,800. Done when the model loads, not in the file: there, parts that are used many times
 * (screws, channels) are stored once, which keeps the download small.
 * Belt teeth are left alone (each one travels on its own), and so are parts something else looks up by name.
 */
export function mergeParts(scene: THREE.Object3D) {
  if (scene.userData.merged) return;
  scene.userData.merged = true;
  scene.updateMatrixWorld(true);
  const metaOf = (o: THREE.Object3D) => {
    const raw = (o.userData as { joint?: string | { type: string; stops?: { node: string }[] } }).joint;
    return raw ? (typeof raw === 'string' ? JSON.parse(raw) as { type: string; stops?: { node: string }[] } : raw) : null;
  };
  const named = new Set<string>();
  scene.traverse((o) => metaOf(o)?.stops?.forEach((s) => { named.add(s.node); named.add(THREE.PropertyBinding.sanitizeNodeName(s.node)); }));

  type Part = { mesh: THREE.Mesh; toHost: THREE.Matrix4 };
  const groups = new Map<string, { host: THREE.Object3D; material: THREE.Material; parts: Part[] }>();
  const inverse = new Map<THREE.Object3D, THREE.Matrix4>();
  scene.traverse((o) => {
    const mesh = o as THREE.Mesh;
    if (!mesh.isMesh || (o as THREE.SkinnedMesh).isSkinnedMesh || (o as THREE.InstancedMesh).isInstancedMesh) return;
    if (Array.isArray(mesh.material) || mesh.children.length || metaOf(o) || named.has(o.name) || mesh.morphTargetInfluences?.length) return;
    const g = mesh.geometry;
    if (!g.index || !g.attributes.position || !g.attributes.normal || g.attributes.color) return;
    // the joint it rides on (or the robot itself)
    let host: THREE.Object3D = o.parent ?? scene;
    while (host !== scene && host.parent && !metaOf(host)) host = host.parent;
    if (metaOf(host)?.type === 'belt') return;
    if (!inverse.has(host)) inverse.set(host, host.matrixWorld.clone().invert());
    const key = `${host.uuid}|${mesh.material.uuid}`;
    let group = groups.get(key);
    if (!group) groups.set(key, (group = { host, material: mesh.material, parts: [] }));
    group.parts.push({ mesh, toHost: inverse.get(host)!.clone().multiply(mesh.matrixWorld) });
  });

  const spent = new Set<THREE.BufferGeometry>();
  for (const { host, material, parts } of groups.values()) {
    if (parts.length < 2) continue;
    let nv = 0, ni = 0;
    for (const { mesh } of parts) { nv += mesh.geometry.attributes.position.count; ni += mesh.geometry.index!.count; }
    const position = new Float32Array(nv * 3), normal = new Int16Array(nv * 3), index = nv > 65535 ? new Uint32Array(ni) : new Uint16Array(ni);
    const nm = new THREE.Matrix3();
    let v = 0, i = 0;
    for (const { mesh, toHost } of parts) {
      const { position: p, normal: n } = mesh.geometry.attributes, idx = mesh.geometry.index!, m = toHost.elements;
      const e = nm.getNormalMatrix(toHost).elements;
      for (let k = 0; k < p.count; k++) {
        const x = p.getX(k), y = p.getY(k), z = p.getZ(k), a = n.getX(k), b = n.getY(k), c = n.getZ(k), o = (v + k) * 3;
        position[o] = m[0] * x + m[4] * y + m[8] * z + m[12];
        position[o + 1] = m[1] * x + m[5] * y + m[9] * z + m[13];
        position[o + 2] = m[2] * x + m[6] * y + m[10] * z + m[14];
        const nx = e[0] * a + e[3] * b + e[6] * c, ny = e[1] * a + e[4] * b + e[7] * c, nz = e[2] * a + e[5] * b + e[8] * c;
        const l = 32767 / (Math.sqrt(nx * nx + ny * ny + nz * nz) || 1);
        normal[o] = nx * l; normal[o + 1] = ny * l; normal[o + 2] = nz * l;
      }
      // a mirrored part: turn its triangles round so they still face outwards
      const flip = toHost.determinant() < 0;
      for (let k = 0; k < idx.count; k += 3) {
        index[i++] = v + idx.getX(k);
        index[i++] = v + idx.getX(flip ? k + 2 : k + 1);
        index[i++] = v + idx.getX(flip ? k + 1 : k + 2);
      }
      v += p.count;
      spent.add(mesh.geometry);
      mesh.removeFromParent();
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(position, 3));
    geometry.setAttribute('normal', new THREE.BufferAttribute(normal, 3, true));
    geometry.setIndex(new THREE.BufferAttribute(index, 1));
    const merged = new THREE.Mesh(geometry, material);
    merged.name = `merged_${material.name}_${host.name}`;      // not starting with the joint's name: joints are found by it
    host.add(merged);
  }
  // free the originals nothing uses any more
  scene.traverse((o) => { if ((o as THREE.Mesh).isMesh) spent.delete((o as THREE.Mesh).geometry); });
  spent.forEach((g) => g.dispose());
}
