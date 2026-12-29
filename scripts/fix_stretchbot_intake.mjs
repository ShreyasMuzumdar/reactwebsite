// StretchBot: the intake's left angle bracket was in the static chassis, so it stayed behind when the intake ran out:
// move it onto the extension. The two small channels (and their plates) under the slides were on the extension but
// belong to the frame: move them to the fixed part of the robot.
// Needs @gltf-transform/core, /extensions, meshoptimizer. Usage: node fix_stretchbot_intake.mjs in.glb out.glb
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { MeshoptDecoder, MeshoptEncoder } from 'meshoptimizer';
await MeshoptDecoder.ready; await MeshoptEncoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.decoder': MeshoptDecoder, 'meshopt.encoder': MeshoptEncoder });
const doc = await io.read(process.argv[2]), root = doc.getRoot(), node = (n) => root.listNodes().find((x) => x.getName() === n);
if (node('extension_bracket_l')) throw new Error('already fixed');
const mul = (m, p) => [0, 1, 2].map((i) => m[i] * p[0] + m[4 + i] * p[1] + m[8 + i] * p[2] + m[12 + i]);
const inside = (b, lo, hi) => b.lo.every((v, i) => v > lo[i] - 0.001) && b.hi.every((v, i) => v < hi[i] + 0.001);
// take the loose pieces of a mesh that pick() names out of it; returns them as new primitives
function take(n, pick) {
  const M = n.getWorldMatrix(), mesh = n.getMesh(), got = [], sizes = [];
  for (const pr of mesh.listPrimitives()) {
    const A = pr.getAttribute('POSITION'), N = A.getCount(), I = pr.getIndices().getArray(), e = [], P = [], id = new Map(), w = new Int32Array(N);
    for (let i = 0; i < N; i++) { A.getElement(i, e); const q = mul(M, e); P.push(q); const k = q.map((v) => Math.round(v * 2e4)).join(); if (!id.has(k)) id.set(k, id.size); w[i] = id.get(k); }
    const par = Int32Array.from({ length: id.size }, (_, i) => i), f = (x) => { while (par[x] !== x) { par[x] = par[par[x]]; x = par[x]; } return x; };
    for (let t = 0; t < I.length; t += 3) { const a = f(w[I[t]]); par[f(w[I[t + 1]])] = a; par[f(w[I[t + 2]])] = a; }
    const box = new Map();
    P.forEach((q, i) => { const r = f(w[i]); let b = box.get(r); if (!b) box.set(r, (b = { lo: [9, 9, 9], hi: [-9, -9, -9] })); q.forEach((v, k) => { b.lo[k] = Math.min(b.lo[k], v); b.hi[k] = Math.max(b.hi[k], v); }); });
    const out = new Set([...box].filter(([, b]) => pick(b)).map(([r]) => r));
    if (!out.size) continue;
    for (const r of out) sizes.push(box.get(r).lo.concat(box.get(r).hi).map((v) => +v.toFixed(3)));
    const keep = [], away = [];
    for (let t = 0; t < I.length; t += 3) (out.has(f(w[I[t]])) ? away : keep).push(I[t], I[t + 1], I[t + 2]);
    const subset = (tri) => {
      const map = new Map(), order = [], idx = tri.map((i) => { if (!map.has(i)) { map.set(i, order.length); order.push(i); } return map.get(i); });
      const np = doc.createPrimitive().setMaterial(pr.getMaterial()).setMode(pr.getMode());
      for (const s of pr.listSemantics()) {
        const a = pr.getAttribute(s), c = a.getElementSize(), src = a.getArray(), dst = new src.constructor(order.length * c);
        order.forEach((o, i) => { for (let k = 0; k < c; k++) dst[i * c + k] = src[o * c + k]; });
        np.setAttribute(s, doc.createAccessor().setType(a.getType()).setNormalized(a.getNormalized()).setArray(dst).setBuffer(root.listBuffers()[0]));
      }
      return np.setIndices(doc.createAccessor().setType('SCALAR').setArray(order.length > 65535 ? new Uint32Array(idx) : new Uint16Array(idx)).setBuffer(root.listBuffers()[0]));
    };
    got.push(subset(away));
    if (keep.length) mesh.addPrimitive(subset(keep));
    mesh.removePrimitive(pr); pr.dispose();
  }
  return { got, sizes };
}
const gone = take(node('extension_carriage'), (b) => inside(b, [0.092, 0.037, -0.040], [0.130, 0.075, -0.002]) || inside(b, [0.092, 0.037, 0.151], [0.130, 0.075, 0.189]));
console.log('fixed to the frame', gone.sizes.length, JSON.stringify(gone.sizes));
const low = doc.createMesh('frame_channels'); gone.got.forEach((p) => low.addPrimitive(p));
const fixed = doc.createNode('frame_channels').setMesh(low).setMatrix(node('extension_carriage').getWorldMatrix());
root.listScenes()[0].addChild(fixed);
const chassis = node('chassis'), br = take(chassis, (b) => inside(b, [0.119, 0.112, -0.022], [0.158, 0.151, 0.017]) && b.hi[0] - b.lo[0] > 0.03);
console.log('moved', br.sizes.length, JSON.stringify(br.sizes));
if (gone.sizes.length !== 4 || br.sizes.length !== 1) throw new Error('unexpected pieces: nothing written');
const joint = node('joint_extend'), T = joint.getWorldTranslation(), q = joint.getWorldRotation(), M = chassis.getWorldMatrix();
const into = (p) => { const d = p.map((v, i) => v - T[i]), [x, y, z, w] = [-q[0], -q[1], -q[2], q[3]], c = [y * d[2] - z * d[1], z * d[0] - x * d[2], x * d[1] - y * d[0]].map((v) => 2 * v); return [d[0] + w * c[0] + y * c[2] - z * c[1], d[1] + w * c[1] + z * c[0] - x * c[2], d[2] + w * c[2] + x * c[1] - y * c[0]]; };
const o = into(mul(M, [0, 0, 0])), col = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map((a) => into(mul(M, a)).map((v, i) => v - o[i]));
const mesh = doc.createMesh('extension_bracket_l'); br.got.forEach((p) => mesh.addPrimitive(p));
joint.addChild(doc.createNode('extension_bracket_l').setMesh(mesh).setMatrix([...col[0], 0, ...col[1], 0, ...col[2], 0, ...o, 1]));
root.listAccessors().forEach((a) => { if (a.listParents().length <= 1) a.dispose(); });
await io.write(process.argv[3], doc);