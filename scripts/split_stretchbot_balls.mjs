// StretchBot: the slides' bearing balls were merged into the static chassis, so they stayed behind when the slides ran
// out. Move them into their own joints: a ball rolls between two slide members, so it travels at their average speed.
// Needs @gltf-transform/core, /extensions, meshoptimizer. Usage: node split_stretchbot_balls.mjs in.glb out.glb
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { MeshoptDecoder, MeshoptEncoder } from 'meshoptimizer';
await MeshoptDecoder.ready; await MeshoptEncoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.decoder': MeshoptDecoder, 'meshopt.encoder': MeshoptEncoder });
const doc = await io.read(process.argv[2]), root = doc.getRoot();
const node = (n) => root.listNodes().find((x) => x.getName() === n);
if (node('joint_depositor_balls_1')) throw new Error('already split');
const mul = (m, p) => [0, 1, 2].map((i) => m[i] * p[0] + m[4 + i] * p[1] + m[8 + i] * p[2] + m[12 + i]);
const near = (v, list, tol) => list.findIndex((x) => Math.abs(v - x) < tol);
// which row a ball belongs to (robot frame, metres): depositor rows by depth across the slide, extension rows by side
const V = [0.865803, 0.500386], U = [-0.500386, 0.865803];
const rowOf = ([x, y, z]) => {
  const w = x * V[0] + y * V[1], s = x * U[0] + y * U[1];
  if (near(z, [0.0105, 0.0235], 0.0016) >= 0 && s > 0.19 && s < 0.36) { const k = near(w, [0.036, 0.042, 0.053, 0.0593], 0.0018); if (k >= 0) return `depositor ${k}`; }
  if (near(y, [0.124, 0.137], 0.0018) >= 0 && x > -0.05 && x < 0.07) {
    let k = near(z, [-0.0935, -0.0875, -0.0745, -0.0685], 0.0016); if (k < 0) k = near(z, [0.2415, 0.235, 0.2223, 0.216], 0.0016);
    if (k >= 0) return `extend ${k}`;
  }
  return null;
};
const count = {}, chassis = node('chassis'), M = chassis.getWorldMatrix(), made = {};
for (const pr of chassis.getMesh().listPrimitives()) {
  const A = pr.getAttribute('POSITION'), N = A.getCount(), I = pr.getIndices().getArray(), e = [], P = [];
  const id = new Map(), w = new Int32Array(N);
  for (let i = 0; i < N; i++) { A.getElement(i, e); const q = mul(M, e); P.push(q); const k = q.map((v) => Math.round(v * 2e4)).join(); if (!id.has(k)) id.set(k, id.size); w[i] = id.get(k); }
  const par = Int32Array.from({ length: id.size }, (_, i) => i), f = (x) => { while (par[x] !== x) { par[x] = par[par[x]]; x = par[x]; } return x; };
  for (let t = 0; t < I.length; t += 3) { const a = f(w[I[t]]); par[f(w[I[t + 1]])] = a; par[f(w[I[t + 2]])] = a; }
  const box = new Map();
  P.forEach((q, i) => { const r = f(w[i]); let b = box.get(r); if (!b) box.set(r, (b = { lo: [9, 9, 9], hi: [-9, -9, -9] })); q.forEach((v, k) => { b.lo[k] = Math.min(b.lo[k], v); b.hi[k] = Math.max(b.hi[k], v); }); });
  const row = new Map();
  for (const [r, b] of box) { const mx = Math.max(...b.hi.map((v, k) => v - b.lo[k])); if (mx < 0.0045) { const k = rowOf(b.lo.map((v, i) => (v + b.hi[i]) / 2)); if (k) { row.set(r, k); count[k] = (count[k] ?? 0) + 1; } } }
  if (!row.size) continue;
  const keep = [], out = {};
  for (let t = 0; t < I.length; t += 3) { const k = row.get(f(w[I[t]])); (k ? (out[k] ??= []) : keep).push(I[t], I[t + 1], I[t + 2]); }
  const subset = (tri) => {                                   // the same attributes, only the vertices these triangles use
    const map = new Map(), order = []; const idx = tri.map((i) => { if (!map.has(i)) { map.set(i, order.length); order.push(i); } return map.get(i); });
    const np = doc.createPrimitive().setMaterial(pr.getMaterial()).setMode(pr.getMode());
    for (const s of pr.listSemantics()) {
      const a = pr.getAttribute(s), n = a.getElementSize(), src = a.getArray(), dst = new src.constructor(order.length * n);
      order.forEach((o, i) => { for (let c = 0; c < n; c++) dst[i * n + c] = src[o * n + c]; });
      np.setAttribute(s, doc.createAccessor().setType(a.getType()).setNormalized(a.getNormalized()).setArray(dst).setBuffer(root.listBuffers()[0]));
    }
    return np.setIndices(doc.createAccessor().setType('SCALAR').setArray(order.length > 65535 ? new Uint32Array(idx) : new Uint16Array(idx)).setBuffer(root.listBuffers()[0]));
  };
  for (const [k, tri] of Object.entries(out)) (made[k] ??= []).push(subset(tri));
  if (keep.length) chassis.getMesh().addPrimitive(subset(keep));
  chassis.getMesh().removePrimitive(pr); pr.dispose();
}
const inv = (t, q) => (p) => { const d = p.map((v, i) => v - t[i]), [x, y, z, w] = [-q[0], -q[1], -q[2], q[3]]; const c = [y * d[2] - z * d[1], z * d[0] - x * d[2], x * d[1] - y * d[0]].map((v) => 2 * v); return [d[0] + w * c[0] + y * c[2] - z * c[1], d[1] + w * c[1] + z * c[0] - x * c[2], d[2] + w * c[2] + x * c[1] - y * c[0]]; };
for (const [k, prims] of Object.entries(made)) {
  const [set, i] = k.split(' '), like = node(`joint_${set}_member_1`), raw = like.getExtras().joint;
  const meta = { ...(typeof raw === 'string' ? JSON.parse(raw) : raw), factor: 0.125 + 0.25 * +i };
  const mesh = doc.createMesh(`${set}_balls_${+i + 1}`); prims.forEach((p) => mesh.addPrimitive(p));
  // the joint sits where that slide's members' joints do; the balls keep their place in the robot
  const T = like.getTranslation(), Q = like.getRotation(), into = inv(T, Q), o = into(mul(M, [0, 0, 0])), col = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map((a) => into(mul(M, a)).map((v, n) => v - o[n]));
  const child = doc.createNode(`${set}_balls_${+i + 1}`).setMesh(mesh).setMatrix([...col[0], 0, ...col[1], 0, ...col[2], 0, ...o, 1]);
  const joint = doc.createNode(`joint_${set}_balls_${+i + 1}`).setTranslation(T).setRotation(Q).setExtras({ joint: typeof raw === 'string' ? JSON.stringify(meta) : meta }).addChild(child);
  const parent = like.getParentNode(); if (parent) parent.addChild(joint); else root.listScenes()[0].addChild(joint);
}
root.listAccessors().forEach((a) => { if (a.listParents().length <= 1) a.dispose(); });
await io.write(process.argv[3], doc);
console.log(JSON.stringify(count));