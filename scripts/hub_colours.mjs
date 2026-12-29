// Colour-accurate REV hubs on the FTC robots. One Control Hub and one Expansion Hub are built from Shreybot's CAD
// geometry with the real colours (from REV's product photos: black housing, orange / grey stripe, white band, white
// ports, amber XT30, orange port markings; printed logos left out), and put in place of every hub, same pose.
// Needs @gltf-transform/core, /extensions, draco3dgltf, meshoptimizer. Usage: node hub_colours.mjs <models in> <models out>
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS, KHRDracoMeshCompression } from '@gltf-transform/extensions';
import draco3d from 'draco3dgltf';
import { MeshoptDecoder, MeshoptEncoder } from 'meshoptimizer';
await MeshoptDecoder.ready; await MeshoptEncoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
  'draco3d.decoder': await draco3d.createDecoderModule(), 'draco3d.encoder': await draco3d.createEncoderModule(),
  'meshopt.decoder': MeshoptDecoder, 'meshopt.encoder': MeshoptEncoder });
const [IN, OUT] = process.argv.slice(2);
// which hub each robot has, in the order they are found: [what the CAD has, what to show]
const HUBS = {
  MantisBot: [['control', 'control'], ['expansion', 'expansion']],
  BlackBox: [['control', 'control'], ['control', 'expansion']],     // the CAD has two Control Hubs; robots may use only one
  StretchBot: [['control', 'control'], ['expansion', 'expansion']],
  Shreybot: [['expansion', 'expansion'], ['control', 'control']],
};
const lin = (h) => [1, 3, 5].map((i) => { const c = parseInt(h.slice(i, i + 2), 16) / 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; });
const COLOURS = { // sRGB, metallic, roughness
  housing: ['#24272c', 0, 0.55], header: ['#121317', 0, 0.5], port: ['#ececea', 0, 0.5], pin: ['#b9bcc0', 0.7, 0.4], xt30: ['#e08c00', 0, 0.55],
  orange: ['#e24a00', 0, 0.75], grey: ['#454d55', 0, 0.75], white: ['#e6e6e4', 0, 0.7] };   // a little deeper than the photos: the viewer's lighting lifts them

const sub = (a, b) => a.map((v, i) => v - b[i]), dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const mulP = (m, p) => [0, 1, 2].map((i) => m[i] * p[0] + m[4 + i] * p[1] + m[8 + i] * p[2] + m[12 + i]);
const mulN = (m, p) => { const q = [0, 1, 2].map((i) => m[i] * p[0] + m[4 + i] * p[1] + m[8 + i] * p[2]), l = Math.hypot(...q) || 1; return q.map((v) => v / l); };

// every loose piece of the model (robot frame), with where it came from
function pieces(doc) {
  const all = [];
  for (const node of doc.getRoot().listNodes()) {
    const mesh = node.getMesh(); if (!mesh) continue;
    const M = node.getWorldMatrix();
    for (const pr of mesh.listPrimitives()) {
      const A = pr.getAttribute('POSITION'), Nn = pr.getAttribute('NORMAL'), I = pr.getIndices().getArray(), e = [], P = [], NN = [], id = new Map(), w = new Int32Array(A.getCount());
      for (let i = 0; i < A.getCount(); i++) { A.getElement(i, e); const q = mulP(M, e); P.push(q); if (Nn) { Nn.getElement(i, e); NN.push(mulN(M, e)); } const k = q.map((v) => Math.round(v * 2e4)).join(); if (!id.has(k)) id.set(k, id.size); w[i] = id.get(k); }
      const par = Int32Array.from({ length: id.size }, (_, i) => i), f = (x) => { while (par[x] !== x) { par[x] = par[par[x]]; x = par[x]; } return x; };
      for (let t = 0; t < I.length; t += 3) { const a = f(w[I[t]]); par[f(w[I[t + 1]])] = a; par[f(w[I[t + 2]])] = a; }
      const g = new Map();
      P.forEach((q, i) => { const r = f(w[i]); let b = g.get(r); if (!b) g.set(r, (b = { node, mesh, pr, lo: [9, 9, 9], hi: [-9, -9, -9], tri: [], P, NN, I, mat: pr.getMaterial()?.getName() ?? '' })); q.forEach((v, k) => { b.lo[k] = Math.min(b.lo[k], v); b.hi[k] = Math.max(b.hi[k], v); }); });
      for (let t = 0; t < I.length; t += 3) g.get(f(w[I[t]])).tri.push(t);
      all.push(...g.values());
    }
  }
  return all;
}
function findHubs(C) {
  const hubs = [];
  for (const c of C) {
    const s = sub(c.hi, c.lo), o = [...s].sort((a, b) => b - a);
    if (!(o[0] > 0.134 && o[0] < 0.15 && o[1] > 0.095 && o[1] < 0.11 && o[2] < 0.036 && o[2] > 0.012)) continue;
    const m = c.lo.map((v, k) => (v + c.hi[k]) / 2), h = hubs.find((x) => Math.hypot(...sub(x.m, m)) < 0.025);
    if (!h) hubs.push({ m, lo: [...c.lo], hi: [...c.hi] }); else { h.lo = h.lo.map((v, k) => Math.min(v, c.lo[k])); h.hi = h.hi.map((v, k) => Math.max(v, c.hi[k])); }
  }
  for (const h of hubs) { h.c = h.lo.map((v, k) => (v + h.hi[k]) / 2); h.parts = C.filter((c) => c.lo.every((v, k) => v > h.lo[k] - 0.0035) && c.hi.every((v, k) => v < h.hi[k] + 0.0035)); }
  return hubs;
}
const midOf = (ps) => { const lo = [9, 9, 9], hi = [-9, -9, -9]; ps.forEach((p) => p.lo.forEach((v, k) => { lo[k] = Math.min(lo[k], v); hi[k] = Math.max(hi[k], p.hi[k]); })); return lo.map((v, k) => (v + hi[k]) / 2); };
const axisOf = (v) => { const k = v.map(Math.abs).indexOf(Math.max(...v.map(Math.abs))), r = [0, 0, 0]; r[k] = Math.sign(v[k]); return r; };

// ---- the two templates, in the hub's own frame: x = right, y = up, z = out of the front (seen as in REV's photo)
function template(h, kind) {
  const xt = midOf(h.parts.filter((p) => /221.221.13/.test(p.mat)));
  const s = sub(h.hi, h.lo), long = s.indexOf(Math.max(...s)), thin = s.indexOf(Math.min(...s));
  // the front is the side whose outermost face is the smaller one (the raised cover); the XT30 is at its top left
  const reach = (sg) => { const e = sg > 0 ? h.hi[thin] : h.lo[thin], q = h.parts.flatMap((c) => c.tri.flatMap((t) => [0, 1, 2].map((j) => c.P[c.I[t + j]]))).filter((p) => Math.abs(p[thin] - e) < 0.0006); return Math.max(...q.map((p) => p[long])) - Math.min(...q.map((p) => p[long])); };
  const x = [0, 0, 0], z = [0, 0, 0]; x[long] = -Math.sign(xt[long] - h.c[long]); z[thin] = reach(1) < reach(-1) ? 1 : -1;
  const y = cross(z, x), short = 3 - long - thin;
  if (dot(sub(xt, h.c), y) < 0) console.log(kind, 'CHECK: the XT30 is not at the top left', short);
  const F = (p) => { const d = sub(p, h.c); return [dot(d, x), dot(d, y), dot(d, z)]; }, FN = (n) => [dot(n, x), dot(n, y), dot(n, z)];
  const out = {}, add = (k, p, n) => { (out[k] ??= { p: [], n: [] }).p.push(...p); out[k].n.push(...n); };
  for (const c of h.parts) {
    const mid = F(c.lo.map((v, j) => (v + c.hi[j]) / 2)), xm = F(xt);
    const big = Math.max(...sub(c.hi, c.lo)) > 0.08, small = !big && Math.max(...sub(c.hi, c.lo)) > 0.004;
    const k = /221.221.13/.test(c.mat) || (small && Math.hypot(mid[0] - xm[0], mid[1] - xm[1]) < 0.011) ? 'xt30' : /69.69.69/.test(c.mat) || (!big && mid[1] < -0.036 && Math.abs(mid[0]) < 0.052) ? 'header' : big ? 'housing' : /247.247.229/.test(c.mat) ? 'port' : 'pin';
    for (const t of c.tri) for (let j = 0; j < 3; j++) { const i = c.I[t + j]; add(k, F(c.P[i]), FN(c.NN[i])); }
  }
  const H = out.housing.p, zmax = Math.max(...H.filter((_, i) => i % 3 === 2));
  let zmin = 9, faces = 0; for (let i = 2; i < H.length; i += 3) zmin = Math.min(zmin, H[i]);
  // the cover's flat top: its outline
  const T = [9, 9, -9, -9]; for (let i = 0; i < H.length; i += 3) if (H[i + 2] > zmax - 0.0006) { T[0] = Math.min(T[0], H[i]); T[1] = Math.min(T[1], H[i + 1]); T[2] = Math.max(T[2], H[i]); T[3] = Math.max(T[3], H[i + 1]); faces++; }
  console.log(`${kind}: front ${zmax > -zmin ? 'ok' : 'CHECK'} z ${(zmin * 1e3).toFixed(1)}..${(zmax * 1e3).toFixed(1)} mm, cover ${T.map((v) => (v * 1e3).toFixed(1)).join(' ')}, pieces ${h.parts.length}`);
  const quad = (k, pts, zz) => { const q = pts.map(([a, b]) => [a, b, zz]); add(k, [q[0], q[1], q[2], q[0], q[2], q[3]].flat(), Array(6).fill([0, 0, 1]).flat()); };
  const cx = (u) => T[0] + u * (T[2] - T[0]), cy = (v) => T[3] - v * (T[3] - T[1]), at = (u, v) => [cx(u), cy(v)], top = zmax + 0.00025;
  // stripe (slants from top right to bottom left) and the white band across its right side
  quad(kind === 'control' ? 'orange' : 'grey', [at(0.13, 0.985), at(0.475, 0.985), at(0.965, 0.015), at(0.62, 0.015)], top);
  quad('white', [at(0.253, 0.738), at(0.985, 0.738), at(0.985, 0.456), at(0.398, 0.456)], top + 0.00015);
  // orange port markings on the deck (positions from REV's photo, in mm from the hub's centre), only where the deck is flat
  const height = (px, py) => { let best = -9; for (let i = 0; i < H.length; i += 9) { const [ax, ay, az, bx, by, bz, gx, gy, gz] = H.slice(i, i + 9), d = (by - gy) * (ax - gx) + (gx - bx) * (ay - gy); if (Math.abs(d) < 1e-14) continue; const a = ((by - gy) * (px - gx) + (gx - bx) * (py - gy)) / d, b = ((gy - ay) * (px - gx) + (ax - gx) * (py - gy)) / d, c = 1 - a - b; if (a > -1e-6 && b > -1e-6 && c > -1e-6) best = Math.max(best, a * az + b * bz + c * gz); } return best; };
  const px = (x0, y0) => [(x0 - 1121.5) / 3685, -(y0 - 304) / 3685];
  let marks = 0;
  for (const [x0, y0, x1, y1] of [[1316, 247, 1386, 321], [1316, 411, 1386, 452], [1316, 152, 1336, 166], [861, 284, 921, 311], [861, 393, 921, 420], [861, 176, 873, 214], [889, 441, 921, 453], [918, 470, 951, 483]]) {
    // fill in small tiles, each at the deck's own height there
    const n = 12, m = 8, clip = ([a, b]) => [Math.max(-0.0705, Math.min(0.0705, a)), Math.max(-0.0503, Math.min(0.0503, b))], [ax, ay] = clip(px(x0, y0)), [bx, by] = clip(px(x1, y1));
    for (let i = 0; i < n; i++) for (let j = 0; j < m; j++) {
      const l = ax + ((bx - ax) * i) / n, r = ax + ((bx - ax) * (i + 1)) / n, t = ay + ((by - ay) * j) / m, b = ay + ((by - ay) * (j + 1)) / m;
      const hs = [[l, b], [r, b], [r, t], [l, t]].map(([a, c]) => height(a + (l + r - 2 * a) * 0.02, c + (t + b - 2 * c) * 0.02));
      if (Math.max(...hs) - Math.min(...hs) > 0.0002 || Math.min(...hs) < zmin + 0.004) continue;
      quad('orange', [[l, b], [r, b], [r, t], [l, t]], hs[0] + 0.0002); marks++;
    }
  }
  console.log('  port marking tiles', marks, '| colours', Object.entries(out).map(([k, v]) => `${k} ${v.p.length / 9}`).join(', '));
  return { out, x, y, z, raw: samplePts(h, F) };
}
function samplePts(h, F) { const s = []; for (const c of h.parts) for (let i = 0; i < c.tri.length; i += Math.max(1, Math.floor(c.tri.length / 60))) s.push(F(c.P[c.I[c.tri[i]]])); return s; }

const shrey = await io.read(`${IN}/Shreybot.glb`), sh = findHubs(pieces(shrey));
const TPL = { expansion: template(sh[0], 'expansion'), control: template(sh[1], 'control') };
// proper axis-aligned rotations, as [x, y, z] images
const ROT = []; for (const a of [[1, 0, 0], [0, 1, 0], [0, 0, 1]]) for (const sa of [1, -1]) for (const b of [[1, 0, 0], [0, 1, 0], [0, 0, 1]]) for (const sb of [1, -1]) if (!dot(a, b)) { const x = a.map((v) => v * sa || 0), y = b.map((v) => v * sb || 0); ROT.push([x, y, cross(x, y)]); }

for (const [robot, plan] of Object.entries(HUBS)) {
  const doc = await io.read(`${IN}/${robot}.glb`), root = doc.getRoot(), first = findHubs(pieces(doc)), hubs = first;
  if (hubs.length !== plan.length) throw new Error(`${robot}: ${hubs.length} hubs found`);
  const mats = {}, meshes = {}, buf = root.listBuffers()[0];
  const mat = (k) => (mats[k] ??= doc.createMaterial(`hub_${k}`).setBaseColorFactor([...lin(COLOURS[k][0]), 1]).setMetallicFactor(COLOURS[k][1]).setRoughnessFactor(COLOURS[k][2]).setDoubleSided(true));
  const hubMesh = (kind) => (meshes[kind] ??= (() => {
    const mesh = doc.createMesh(`rev_${kind}_hub`);
    for (const [k, v] of Object.entries(TPL[kind].out)) {
      const id = new Map(), p = [], n = [], idx = [];                          // share equal corners
      for (let i = 0; i < v.p.length; i += 3) { const key = [0, 1, 2].map((j) => Math.round(v.p[i + j] * 1e6)).join() + '|' + [0, 1, 2].map((j) => Math.round(v.n[i + j] * 100)).join(); if (!id.has(key)) { id.set(key, p.length / 3); p.push(v.p[i], v.p[i + 1], v.p[i + 2]); n.push(v.n[i], v.n[i + 1], v.n[i + 2]); } idx.push(id.get(key)); }
      mesh.addPrimitive(doc.createPrimitive().setMaterial(mat(k)).setAttribute('POSITION', doc.createAccessor().setType('VEC3').setArray(new Float32Array(p)).setBuffer(buf)).setAttribute('NORMAL', doc.createAccessor().setType('VEC3').setArray(new Float32Array(n)).setBuffer(buf)).setIndices(doc.createAccessor().setType('SCALAR').setArray(p.length / 3 > 65535 ? new Uint32Array(idx) : new Uint16Array(idx)).setBuffer(buf)));
    }
    return mesh;
  })());
  first.forEach((h0, hi) => {
    // look again each time: taking one hub out may have rebuilt the mesh the next one is in
    const h = hi ? findHubs(pieces(doc)).find((x) => Math.hypot(...sub(x.c, h0.c)) < 0.005) : h0;
    const [cad, show] = plan[hi], target = [];
    for (const c of h.parts) for (let i = 0; i < c.tri.length; i += Math.max(1, Math.floor(c.tri.length / 60))) target.push(sub(c.P[c.I[c.tri[i]]], h.c));
    const score = (R, src) => { let s = 0, n = 0; for (let i = 0; i < src.length; i += 4) { const p = src[i], q = [0, 1, 2].map((k) => R[0][k] * p[0] + R[1][k] * p[1] + R[2][k] * p[2]); let b = 9; for (const t of target) { const d = (t[0] - q[0]) ** 2 + (t[1] - q[1]) ** 2 + (t[2] - q[2]) ** 2; if (d < b) b = d; } s += Math.sqrt(b); n++; } return s / n; };
    const rank = ROT.map((R) => [score(R, TPL[cad].raw), R]).sort((a, b) => a[0] - b[0]), R = rank[0][1];
    // take the old hub out: whole nodes where possible, otherwise just its pieces
    const gone = new Map(); for (const c of h.parts) { if (!gone.has(c.node)) gone.set(c.node, []); gone.get(c.node).push(c); }
    let nodes = 0, cut = 0;
    for (const [node, cs] of gone) {
      const mesh = node.getMesh(), total = mesh.listPrimitives().reduce((s, p) => s + p.getIndices().getCount() / 3, 0), mine = cs.reduce((s, c) => s + c.tri.length, 0);
      if (mine === total) { node.setMesh(null); nodes++; continue; }
      if (root.listNodes().filter((x) => x.getMesh() === mesh).length > 1) throw new Error(`${robot} ${node.getName()}: shared mesh`);
      for (const pr of new Set(cs.map((c) => c.pr))) {
        const drop = new Set(cs.filter((c) => c.pr === pr).flatMap((c) => c.tri)), I = pr.getIndices().getArray(), keep = [];
        for (let t = 0; t < I.length; t += 3) if (!drop.has(t)) keep.push(I[t], I[t + 1], I[t + 2]);
        cut++;
        if (!keep.length) { mesh.removePrimitive(pr); pr.dispose(); continue; }
        const map = new Map(), order = [], idx = keep.map((i) => { if (!map.has(i)) { map.set(i, order.length); order.push(i); } return map.get(i); });
        const np = doc.createPrimitive().setMaterial(pr.getMaterial()).setMode(pr.getMode());
        for (const s of pr.listSemantics()) { const a = pr.getAttribute(s), c = a.getElementSize(), src = a.getArray(), dst = new src.constructor(order.length * c); order.forEach((o, i) => { for (let k = 0; k < c; k++) dst[i * c + k] = src[o * c + k]; }); np.setAttribute(s, doc.createAccessor().setType(a.getType()).setNormalized(a.getNormalized()).setArray(dst).setBuffer(buf)); }
        np.setIndices(doc.createAccessor().setType('SCALAR').setArray(order.length > 65535 ? new Uint32Array(idx) : new Uint16Array(idx)).setBuffer(buf));
        mesh.addPrimitive(np); mesh.removePrimitive(pr); pr.dispose();
      }
    }
    doc.getRoot().listScenes()[0].addChild(doc.createNode(`rev_${show}_hub`).setMesh(hubMesh(show)).setMatrix([...R[0], 0, ...R[1], 0, ...R[2], 0, ...h.c, 1]));
    console.log(`${robot} hub ${hi + 1}: ${cad} in the CAD -> ${show}; pose match ${(rank[0][0] * 1e3).toFixed(2)} mm (next best ${(rank[1][0] * 1e3).toFixed(2)}), removed ${nodes} nodes, cut ${cut} meshes`);
  });
  for (const m of root.listMeshes()) if (!root.listNodes().some((n) => n.getMesh() === m)) m.dispose();
  for (const n of root.listNodes()) if (!n.getMesh() && !n.listChildren().length && !n.getExtras()?.joint) n.dispose();
  for (const p of root.listMeshes().flatMap((m) => m.listPrimitives())) if (!p.getIndices()?.getCount()) p.dispose();
  root.listAccessors().forEach((a) => { if (a.listParents().length <= 1) a.dispose(); });
  root.listMaterials().forEach((a) => { if (a.listParents().length <= 1) a.dispose(); });
  if (root.listExtensionsUsed().some((e) => /draco/.test(e.extensionName))) doc.createExtension(KHRDracoMeshCompression).setEncoderOptions({ method: KHRDracoMeshCompression.EncoderMethod.EDGEBREAKER, encodeSpeed: 0, decodeSpeed: 5, quantizationBits: { POSITION: 13, NORMAL: 8 } });
  await io.write(`${OUT}/${robot}.glb`, doc);
}
