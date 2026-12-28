// Turn a URDF (STL meshes + primitives) into a rigged .glb for the robot pages (robot.html?id=...).
// Usage: node scripts/urdf_to_glb.mjs <robot.urdf> <out.raw.glb> <map.json>
//
// The output follows the same conventions as the Blender rig scripts (rig_wheels.py / mech_*.py):
//  - each moving joint is a node named from the map, with its metadata as a JSON string in extras.joint
//    (RobotRig.tsx reads it): rotate / translate / follow / mix / steer / swerve
//  - glTF frame: robot front = +X, up = +Y, left = -Z, metres
//  - every joint node has geometry under it (an empty node is pruned by the optimize step)
//  - colours are the URDF rgba read as sRGB (same as the rover-urdf-viewer page)
// Each link's visuals are merged per material, so a URDF with hundreds of small primitives stays a few
// draw calls per link. STL triangles are welded and given creased normals (30 deg) so they simplify well.
import fs from 'node:fs';
import path from 'node:path';
import * as THREE from 'three';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js';
import { mergeGeometries, mergeVertices, toCreasedNormals } from 'three/addons/utils/BufferGeometryUtils.js';

const [urdfPath, outPath, mapPath] = process.argv.slice(2);
if (!urdfPath || !outPath || !mapPath) {
  console.error('usage: node urdf_to_glb.mjs <robot.urdf> <out.glb> <map.json>');
  process.exit(1);
}
const MAP = JSON.parse(fs.readFileSync(mapPath, 'utf8'));
const urdfDir = path.dirname(path.resolve(urdfPath));

// ---------- a small XML reader (URDF is plain generated XML: tags, attributes, no text content we need)
function parseXml(src) {
  src = src.replace(/<!--[\s\S]*?-->/g, '').replace(/<\?[\s\S]*?\?>/g, '');
  const root = { tag: '#root', attrs: {}, children: [] };
  const stack = [root];
  const re = /<\s*(\/?)\s*([\w:.-]+)((?:\s+[\w:.-]+\s*=\s*(?:"[^"]*"|'[^']*'))*)\s*(\/?)\s*>/g;
  let m;
  while ((m = re.exec(src))) {
    const [, closing, tag, attrSrc, selfClose] = m;
    if (closing) { stack.pop(); continue; }
    const attrs = {};
    for (const a of attrSrc.matchAll(/([\w:.-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/g)) attrs[a[1]] = a[2] ?? a[3];
    const el = { tag, attrs, children: [] };
    stack[stack.length - 1].children.push(el);
    if (!selfClose) stack.push(el);
  }
  return root.children[0];
}
const kids = (el, tag) => el.children.filter((c) => c.tag === tag);
const kid = (el, tag) => el.children.find((c) => c.tag === tag);
const nums = (s, d) => (s ? s.trim().split(/\s+/).map(Number) : d);

// ---------- STL (three's loader expects a browser-style ArrayBuffer)
const stlLoader = new STLLoader();
const stlCache = new Map();
function loadStl(filename) {
  const rel = filename.replace(/^package:\/\/[^/]+\//, '').replace(/^file:\/\//, '');
  // package:// paths are relative to the package root: next to the URDF (standalone copy) or one level up (urdf/ folder)
  let full = path.isAbsolute(rel) ? rel : path.join(urdfDir, rel);
  if (!fs.existsSync(full) && !path.isAbsolute(rel)) full = path.join(path.dirname(urdfDir), rel);
  if (!stlCache.has(full)) {
    const buf = fs.readFileSync(full);
    const geo = stlLoader.parse(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength));
    stlCache.set(full, geo);
  }
  return stlCache.get(full).clone();
}

/** URDF origin -> Matrix4 (rpy = fixed-axis roll, pitch, yaw: R = Rz(y) Ry(p) Rx(r)). */
function originMatrix(el) {
  const o = el && kid(el, 'origin');
  const xyz = nums(o?.attrs.xyz, [0, 0, 0]);
  const rpy = nums(o?.attrs.rpy, [0, 0, 0]);
  const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(rpy[0], rpy[1], rpy[2], 'ZYX'));
  return new THREE.Matrix4().compose(new THREE.Vector3(...xyz), q, new THREE.Vector3(1, 1, 1));
}

function visualGeometry(vis) {
  const g = kid(vis, 'geometry')?.children[0];
  if (!g) return null;
  let geo;
  if (g.tag === 'mesh') {
    if (!/\.stl$/i.test(g.attrs.filename)) { console.warn('skipping non-STL mesh', g.attrs.filename); return null; }
    geo = loadStl(g.attrs.filename);
    const s = nums(g.attrs.scale, [1, 1, 1]);
    geo.scale(s[0], s[1], s[2]);
  } else if (g.tag === 'box') {
    geo = new THREE.BoxGeometry(...nums(g.attrs.size));
  } else if (g.tag === 'cylinder') {
    const r = Number(g.attrs.radius), l = Number(g.attrs.length);
    geo = new THREE.CylinderGeometry(r, r, l, r > 0.02 ? 40 : 20).rotateX(Math.PI / 2);   // URDF cylinders run along Z
  } else if (g.tag === 'sphere') {
    geo = new THREE.SphereGeometry(Number(g.attrs.radius), 24, 16);
  } else return null;
  for (const k of Object.keys(geo.attributes)) if (k !== 'position') geo.deleteAttribute(k);
  if (geo.index) geo = geo.toNonIndexed();
  geo.applyMatrix4(originMatrix(vis));
  return geo;
}

/** Weld the triangle soup, keep edges over 30 deg sharp, and index it again. */
function tidy(geo) {
  let g = mergeVertices(geo, 1e-6);
  g = toCreasedNormals(g, THREE.MathUtils.degToRad(30));
  return mergeVertices(g, 1e-6);
}

// ---------- materials
const doc = parseXml(fs.readFileSync(urdfPath, 'utf8'));
const urdfColors = {};
for (const m of kids(doc, 'material')) {
  const c = kid(m, 'color');
  if (c) urdfColors[m.attrs.name] = nums(c.attrs.rgba);
}
const materials = new Map();
function material(name) {
  const key = name || 'default';
  if (materials.has(key)) return materials.get(key);
  const rgba = MAP.colors?.[name] ?? urdfColors[name] ?? MAP.defaultColor ?? [0.75, 0.75, 0.75, 1];
  const finish = MAP.finish?.[key] ?? {};
  const mat = new THREE.MeshStandardMaterial({
    name: key,
    color: new THREE.Color().setRGB(rgba[0], rgba[1], rgba[2], THREE.SRGBColorSpace),
    roughness: finish.roughness ?? 0.55,
    metalness: finish.metalness ?? 0.1,
    transparent: rgba[3] < 1,
    opacity: rgba[3],
    side: rgba[3] < 1 ? THREE.DoubleSide : THREE.FrontSide,
  });
  materials.set(key, mat);
  return mat;
}

// ---------- links: one merged mesh per material
// The map can also change what the website shows without touching the URDF:
//   drop:   { link: [[min xyz], [max xyz]] } (link frame, m) removes every visual that lies wholly inside that box
//   extras: [{ link, file, xyz, rpy, scale, material }] adds meshes (e.g. detailed CAD of a part the URDF keeps simple)
const linkEls = new Map(kids(doc, 'link').map((l) => [l.attrs.name, l]));
let triangles = 0;
function linkMeshes(name) {
  const el = linkEls.get(name);
  const byMat = new Map();
  const add = (matName, geo) => { if (!byMat.has(matName)) byMat.set(matName, []); byMat.get(matName).push(geo); };
  const drop = MAP.drop?.[name];
  let dropped = 0;
  for (const vis of kids(el, 'visual')) {
    const geo = visualGeometry(vis);
    if (!geo) continue;
    if (drop) {
      geo.computeBoundingBox();
      const b = geo.boundingBox;
      if (b.min.x >= drop[0][0] && b.min.y >= drop[0][1] && b.min.z >= drop[0][2] &&
          b.max.x <= drop[1][0] && b.max.y <= drop[1][1] && b.max.z <= drop[1][2]) { dropped++; continue; }
    }
    // a visual with no material of its own takes the link's default colour from the map, if given
    add(kid(vis, 'material')?.attrs.name || MAP.linkColor?.[name] || 'grey', geo);
  }
  if (drop) console.log(`${name}: dropped ${dropped} stand-in visuals`);
  for (const ex of (MAP.extras ?? []).filter((e) => e.link === name)) {
    const geo = loadStl(path.resolve(path.dirname(path.resolve(mapPath)), ex.file));   // relative to the map file
    for (const k of Object.keys(geo.attributes)) if (k !== 'position') geo.deleteAttribute(k);
    const s = ex.scale ?? 1;
    geo.scale(s, s, s);
    const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(...(ex.rpy ?? [0, 0, 0]), 'ZYX'));
    geo.applyMatrix4(new THREE.Matrix4().compose(new THREE.Vector3(...(ex.xyz ?? [0, 0, 0])), q, new THREE.Vector3(1, 1, 1)));
    add(ex.material ?? 'grey', geo.index ? geo.toNonIndexed() : geo);
    console.log(`${name}: added ${path.basename(ex.file)}`);
  }
  const out = [];
  for (const [matName, geos] of byMat) {
    const merged = tidy(mergeGeometries(geos, false));
    triangles += merged.index.count / 3;
    const mesh = new THREE.Mesh(merged, material(matName));
    mesh.name = `${name}__${matName}`;
    out.push(mesh);
  }
  return out;
}

// ---------- joints
const jointEls = kids(doc, 'joint');
const childJoints = new Map();
for (const j of jointEls) {
  const p = kid(j, 'parent').attrs.link;
  if (!childJoints.has(p)) childJoints.set(p, []);
  childJoints.get(p).push(j);
}
const childLinks = new Set(jointEls.map((j) => kid(j, 'child').attrs.link));
const rootLink = [...linkEls.keys()].find((l) => !childLinks.has(l));
const nameOf = (j) => MAP.joints?.[j.attrs.name]?.name ?? `joint_${j.attrs.name.replace(/[^A-Za-z0-9]+/g, '_')}`;
const byUrdfName = new Map(jointEls.map((j) => [j.attrs.name, j]));
const deg = (r) => Math.round(THREE.MathUtils.radToDeg(r) * 100) / 100;

function hasVisuals(link) {
  if (kids(linkEls.get(link), 'visual').length) return true;
  return (childJoints.get(link) ?? []).some((j) => hasVisuals(kid(j, 'child').attrs.link));
}

/** Joint metadata for RobotRig, from the URDF joint and its entry in the map. */
function jointMeta(j) {
  const cfg = MAP.joints?.[j.attrs.name] ?? {};
  const type = j.attrs.type;
  const axis = nums(kid(j, 'axis')?.attrs.xyz, [1, 0, 0]);
  const lim = kid(j, 'limit')?.attrs ?? {};
  const mimic = kid(j, 'mimic')?.attrs;
  if (cfg.type) return { ...cfg.meta, type: cfg.type, axis };            // e.g. steer / swerve, set by the map
  if (mimic) {
    const driver = byUrdfName.get(mimic.joint);
    const mult = Number(mimic.multiplier ?? 1);
    // a revolute mimic turns by (driver degrees x multiplier); a prismatic one follows the driver's travel
    if (type === 'prismatic') return { type: 'follow', axis, driver: nameOf(driver), factor: mult };
    return { type: 'mix', axis, terms: { [nameOf(driver)]: mult } };
  }
  if (type === 'revolute' || type === 'continuous') {
    const meta = { type: 'rotate', axis };
    if (type === 'revolute' && lim.lower !== undefined) { meta.min = deg(Number(lim.lower)); meta.max = deg(Number(lim.upper)); }
    return meta;
  }
  if (type === 'prismatic') return { type: 'translate', axis };
  return null;
}

const jointsOut = [];
function buildLink(link, node) {
  for (const m of linkMeshes(link)) node.add(m);
  for (const j of childJoints.get(link) ?? []) {
    const child = kid(j, 'child').attrs.link;
    if (!hasVisuals(child)) continue;                       // frames with nothing to show (base_frame, ee_frame)
    const jn = new THREE.Group();
    originMatrix(j).decompose(jn.position, jn.quaternion, jn.scale);
    const meta = jointMeta(j);
    if (meta) {
      jn.name = nameOf(j);
      jn.userData.joint = JSON.stringify(meta);
      jointsOut.push(`${j.attrs.name} -> ${jn.name} (${meta.type})`);
    } else {
      jn.name = `fixed_${child}`;
    }
    node.add(jn);
    buildLink(child, jn);
  }
}

// URDF frame -> glTF frame: the map gives the URDF directions of the robot's front, left and up
const axisVec = (s) => {
  const v = { '+x': [1, 0, 0], '-x': [-1, 0, 0], '+y': [0, 1, 0], '-y': [0, -1, 0], '+z': [0, 0, 1], '-z': [0, 0, -1] }[s.toLowerCase()];
  if (!v) throw new Error(`bad axis ${s}`);
  return new THREE.Vector3(...v);
};
const F = axisVec(MAP.frame.front), L = axisVec(MAP.frame.left), U = axisVec(MAP.frame.up);
// rows of the rotation: glTF x = front, y = up, z = -left
const toGltf = new THREE.Matrix4().set(
  F.x, F.y, F.z, 0,
  U.x, U.y, U.z, 0,
  -L.x, -L.y, -L.z, 0,
  0, 0, 0, 1,
);
if (Math.abs(toGltf.determinant() - 1) > 1e-6) throw new Error('frame.front / left / up must form a right-handed frame');

const scene = new THREE.Scene();
const robot = new THREE.Group();
robot.name = MAP.name ?? 'robot';
toGltf.decompose(robot.position, robot.quaternion, robot.scale);
const base = new THREE.Group();
base.name = rootLink;
robot.add(base);
buildLink(rootLink, base);
scene.add(robot);

// ---------- export (GLTFExporter reads its binary output through FileReader, which Node doesn't have)
globalThis.FileReader ??= class {
  readAsArrayBuffer(blob) { blob.arrayBuffer().then((b) => { this.result = b; this.onloadend?.(); this.onload?.({ target: this }); }); }
  readAsDataURL(blob) {
    blob.arrayBuffer().then((b) => {
      this.result = `data:${blob.type};base64,${Buffer.from(b).toString('base64')}`;
      this.onloadend?.(); this.onload?.({ target: this });
    });
  }
};
const glb = await new GLTFExporter().parseAsync(scene, { binary: true, onlyVisible: false });
fs.mkdirSync(path.dirname(path.resolve(outPath)), { recursive: true });
fs.writeFileSync(outPath, Buffer.from(glb));

const box = new THREE.Box3().setFromObject(scene);
const size = box.getSize(new THREE.Vector3());
console.log(`root link: ${rootLink}`);
console.log(`joints:\n  ${jointsOut.join('\n  ')}`);
console.log(`materials: ${[...materials.keys()].join(', ')}`);
console.log(`triangles: ${triangles.toLocaleString()}  size (m, front x up x side): ${size.x.toFixed(3)} x ${size.y.toFixed(3)} x ${size.z.toFixed(3)}`);
console.log(`wrote ${outPath} (${(fs.statSync(outPath).size / 1e6).toFixed(1)} MB)`);
