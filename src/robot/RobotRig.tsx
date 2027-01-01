import { lazy, memo, Suspense, useEffect, useMemo, useRef, useState, type MutableRefObject } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { ContactShadows, Environment, Html, OrbitControls, useGLTF } from '@react-three/drei';
import * as THREE from 'three';
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib';
import type { DemoSceneCfg, PiecePhase, RobotView } from './robots';
import Terrain from './Terrain';
import Floor from './Floor';
import { mergeParts } from './mergeParts';
import ErrorBoundary from '../components/ErrorBoundary';
import { groundHeight, terrainHeight } from './terrainField';

// real-physics demos (Rapier) load only on robots that have one
const DemoPhysics = lazy(() => import('./DemoPhysics'));

/** Joint data written into the .glb by scripts/rig_*.py or scripts/urdf_to_glb.mjs (glTF extras -> userData). */
type JointMeta = {
  // steer: a swerve module's steering (turned to the way that module has to roll); swerve: its wheel (rolls along it)
  type: 'rotate' | 'translate' | 'follow' | 'spin' | 'mix' | 'motor' | 'map' | 'odom' | 'belt' | 'cable' | 'steer' | 'swerve';
  axis: [number, number, number];
  driver?: string;     // follow: joint whose value this one tracks
  factor?: number;     // follow: fraction of the driver's travel
  group?: string;      // joints that share one control (e.g. both claw fingers)
  terms?: Record<string, number>;
  speed?: number;      // motor: rad/s at full power
  drive?: Record<string, number>;   // motor: speed = sum of these controls x factor (e.g. in = +1, out = -1)
  roll?: [number, number];   // odom: the dead wheel's rolling direction (robot frame: forward, left)
  pos?: [number, number];    // odom: its position from the wheelbase centre (m, forward / left)
  radius?: number;           // odom: wheel radius (m)
  wheel_radius?: number;     // spin (motor pulley): the driven wheel's radius, to turn in step with it
  ratio?: number;            // spin (motor pulley): wheel pulley / motor pulley (belt drive)
  path?: [number, number, number][];   // belt: points on the pitch line, round both pulleys (joint frame)
  length?: number;           // belt: pitch length (m)
  teeth?: number;            // belt: tooth count (its children, in name order)
  dir?: number;              // belt: +1 / -1, which way it runs when the wheel rolls forward
  rp?: number;               // belt: the wheel pulley's pitch radius (m)
  phase?: number;            // belt: where the first tooth sits along the path (m), so teeth land in the pulley grooves
  stops?: { node: string; p: [number, number, number]; r: number; s: number }[];    // cable: its stops, in loop order
  width?: number;            // cable: belt width (m), across its plane
  thickness?: number;        // cable: belt thickness (m)
  closed?: boolean;          // cable: false = a cut belt with two ends (first and last stops)
  limit_by?: { driver: string; points: [number, number][]; min_points?: [number, number][] };   // max angle depends on another joint (collision limits)
  points?: [number, number][];   // map: angle (deg) as a function of the driver joint (e.g. linkage solved in the rig)
  min?: number;        // limits computed by the rig script (e.g. collision limits)
  max?: number;   // mix: angle = sum of (joint value x coefficient), e.g. differential side gears
};

type Joint = {
  node: THREE.Object3D;
  meta: JointMeta;
  basePos: THREE.Vector3;
  baseQuat: THREE.Quaternion;
  axis: THREE.Vector3;
  moveAxis: THREE.Vector3;  // translate/follow: the axis in the parent's frame (positions live there)
  spin: number;
  radius: number;      // wheels only, measured from the model
  corner: string;      // wheels only: fl / fr / rl / rr
  belt?: { pts: THREE.Vector3[]; cum: number[]; L: number; teeth: THREE.Object3D[] };   // belt joints
  module?: [number, number];   // steer / swerve: the module's steering axis from the drivetrain centre (m, forward / left)
  target?: number;             // steer: the angle it is turning to (rad)
};

export type JointLimits = Record<string, { min: number; max: number }>;

export type DriveKeys = { w: boolean; a: boolean; s: boolean; d: boolean; q: boolean; e: boolean };

export type RigInput = {
  targets: Record<string, number>;   // joint (or group) -> value in degrees or metres
  keys: DriveKeys;                    // WASD + QE driving
  drive?: { x: number; y: number; w: number };   // slider driving, -1..1: forward, left, turn left
  // a real-physics demo: shown from Play demo until Reset; key changes each time a demo starts
  scene?: { cfg: DemoSceneCfg; visible: boolean; fade?: boolean; key: number; phases: Record<string, PieceState> };
  resetPose: number;                  // bump to put the robot back at the start
  arrived?: boolean;                  // set by the 3D view every frame: every joint has reached its target
  sceneReady?: boolean;               // set by the demo's physics scene once its field model is loaded and in place
  flip?: string[];                    // joints whose axis the rig has backwards (turned round when the model loads)
  // a choreographed demo is playing: joints and the robot follow planned moves (motor-like ramp up, cruise, ramp down);
  // base = where the robot should be (x, z, turn in degrees, from its start); demoCam = the wide shot to ease to
  demoBase?: [number, number, number];
  demoCam?: DemoSceneCfg['camera'];
  demoSlow?: boolean;                 // a demo is playing: joints move more gently, so someone watching can follow
};

/** A belt or cable that follows moving pulleys (e.g. cascade slide rigging): rebuilt every frame. */
type CableRig = {
  mesh: THREE.Mesh;
  pts: { node: THREE.Object3D; rest: THREE.Vector3; restInv: THREE.Matrix4; r: number; s: number }[];
  n: THREE.Vector3; u: THREE.Vector3; v: THREE.Vector3; width: number; thick: number; closed: boolean;
};
const cableM = new THREE.Matrix4();
const cableM2 = new THREE.Matrix4();
const cableV = new THREE.Vector3();

/** Recompute a cable's path from where its pulleys are now and rebuild its band. */
function updateCable(cb: CableRig, root: THREE.Object3D) {
  root.updateWorldMatrix(true, false);
  cableM.copy(root.matrixWorld).invert();
  const N = cb.pts.length;
  const C: [number, number][] = [];
  let depth = 0;
  for (const pt of cb.pts) {
    pt.node.updateWorldMatrix(true, false);
    // how far the part it rides on has moved since rest, applied to the stop's rest position
    cableM2.multiplyMatrices(cableM, pt.node.matrixWorld).multiply(pt.restInv);
    cableV.copy(pt.rest).applyMatrix4(cableM2);
    C.push([cableV.dot(cb.u), cableV.dot(cb.v)]);
    depth += cableV.dot(cb.n);
  }
  depth /= N;
  // straight runs: tangent lines between consecutive pulleys (signed radius, + = counter-clockwise wrap)
  const tin: [number, number][] = new Array(N);
  const tout: [number, number][] = new Array(N);
  const runs = cb.closed ? N : N - 1;          // a cut belt has no run from its last stop back to its first
  for (let i = 0; i < runs; i++) {
    const k2 = (i + 1) % N;
    const r1 = cb.pts[i].r * cb.pts[i].s, r2 = cb.pts[k2].r * cb.pts[k2].s;
    const dx = C[k2][0] - C[i][0], dy = C[k2][1] - C[i][1];
    const L = Math.hypot(dx, dy) || 1e-9;
    const ux = dx / L, uy = dy / L;
    const k = Math.max(-1, Math.min(1, (r2 - r1) / L));
    const h = Math.sqrt(1 - k * k);
    const nx = k * ux - h * uy, ny = k * uy + h * ux;
    tout[i] = [C[i][0] - r1 * nx, C[i][1] - r1 * ny];
    tin[k2] = [C[k2][0] - r2 * nx, C[k2][1] - r2 * ny];
  }
  // round each pulley from where the cable arrives to where it leaves, in its wrap sense
  const path: [number, number][] = [];
  for (let i = 0; i < N; i++) {
    const p = cb.pts[i];
    // a cut belt starts where it leaves its first stop and ends where it reaches its last
    if (!cb.closed && i === 0) { path.push(tout[0]); continue; }
    if (!cb.closed && i === N - 1) { path.push(tin[N - 1]); continue; }
    const a0 = Math.atan2(tin[i][1] - C[i][1], tin[i][0] - C[i][0]);
    let a1 = Math.atan2(tout[i][1] - C[i][1], tout[i][0] - C[i][0]);
    if (p.s > 0) { while (a1 < a0) a1 += Math.PI * 2; } else { while (a1 > a0) a1 -= Math.PI * 2; }
    const steps = Math.max(1, Math.ceil(Math.abs(a1 - a0) / 0.2));
    for (let s = 0; s <= steps; s++) {
      const a = a0 + ((a1 - a0) * s) / steps;
      path.push([C[i][0] + p.r * Math.cos(a), C[i][1] + p.r * Math.sin(a)]);
    }
  }
  // a flat band: thickness in the plane, width along the plane's normal
  const M = path.length;
  const pos = new Float32Array(M * 4 * 3);
  const put = (idx: number, a: number, b: number, w: number) => {
    pos[idx * 3] = cb.u.x * a + cb.v.x * b + cb.n.x * (depth + w);
    pos[idx * 3 + 1] = cb.u.y * a + cb.v.y * b + cb.n.y * (depth + w);
    pos[idx * 3 + 2] = cb.u.z * a + cb.v.z * b + cb.n.z * (depth + w);
  };
  for (let i = 0; i < M; i++) {
    const pa = cb.closed ? path[(i - 1 + M) % M] : path[Math.max(i - 1, 0)];
    const pb = cb.closed ? path[(i + 1) % M] : path[Math.min(i + 1, M - 1)];
    let tx = pb[0] - pa[0], ty = pb[1] - pa[1];
    const tl = Math.hypot(tx, ty) || 1e-9;
    tx /= tl; ty /= tl;
    const ox = -ty * cb.thick * 0.5, oy = tx * cb.thick * 0.5;
    const [x, y] = path[i];
    put(i * 4, x - ox, y - oy, -cb.width / 2);
    put(i * 4 + 1, x - ox, y - oy, cb.width / 2);
    put(i * 4 + 2, x + ox, y + oy, cb.width / 2);
    put(i * 4 + 3, x + ox, y + oy, -cb.width / 2);
  }
  const geo = cb.mesh.geometry as THREE.BufferGeometry;
  const segs = cb.closed ? M : M - 1;
  if (!geo.index || geo.index.count !== segs * 4 * 6) {
    const idx: number[] = [];
    for (let i = 0; i < segs; i++) {
      const a = i * 4, b = ((i + 1) % M) * 4;
      for (let q = 0; q < 4; q++) {
        const q2 = (q + 1) % 4;
        idx.push(a + q, b + q, b + q2, a + q, b + q2, a + q2);
      }
    }
    geo.setIndex(idx);
  }
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.computeVertexNormals();
}
export type PieceState = { phase: PiecePhase; t0: number; dur: number };

/** A planned move: smooth start and stop (fifth-order curve), picking up from whatever speed it already has. */
type Move = { from: number; v0: number; to: number; t: number; T: number };
const moveAt = (m: Move): [number, number] => {
  if (m.t >= m.T) return [m.to, 0];
  const { t, T, v0 } = m, d = m.to - m.from;
  const c3 = (10 * d) / T ** 3 - (6 * v0) / T ** 2, c4 = (-15 * d) / T ** 4 + (8 * v0) / T ** 3, c5 = (6 * d) / T ** 5 - (3 * v0) / T ** 4;
  return [m.from + v0 * t + c3 * t ** 3 + c4 * t ** 4 + c5 * t ** 5, v0 + 3 * c3 * t ** 2 + 4 * c4 * t ** 3 + 5 * c5 * t ** 4];
};
// top speeds during demos: gentle enough to follow, in the range these robots really move
const DEMO_SPEED = { slide: 0.55, turn: 85, drive: 0.42, spin: 75 };   // m/s, deg/s, m/s, deg/s
const moveTime = (d: number, top: number) => Math.max(0.55, (1.875 * Math.abs(d)) / top);

/** Where the robot is on the floor, shared with the camera-follow helper. */
type Pose = { x: number; z: number; yaw: number; vx: number; vy: number; w: number };

const MAX_SPEED = 0.6;        // m/s across the floor
const MAX_TURN = 2.2;         // rad/s
const ACCEL = 6;              // how quickly speed ramps up / down
const tmpQ = new THREE.Quaternion();
const beltX = new THREE.Vector3();
const beltZ = new THREE.Vector3();
const beltM = new THREE.Matrix4();

/**
 * Carbon-fibre twill drawn in the shader, so it needs no texture or UVs (and adds
 * nothing to the download). 2x2 twill: 3 mm tows, each passing over two and under
 * two, which makes the diagonal steps. The two tow directions catch the light
 * differently, like the real weave.
 */
const twilled = new WeakSet<THREE.Material>();
// robot-space transform: the weave is computed in the robot's own frame, in real metres
// (mesh compression stores positions in a normalised range, and driving moves the robot)
const twillRobotInverse = { value: new THREE.Matrix4() };
function applyCarbonTwill(mat: THREE.Material) {
  if (twilled.has(mat) || !(mat as THREE.MeshStandardMaterial).isMeshStandardMaterial) return;
  twilled.add(mat);
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uRobotInv = twillRobotInverse;
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nuniform mat4 uRobotInv;\nvarying vec3 vTwPos;\nvarying vec3 vTwNrm;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvTwPos = (uRobotInv * modelMatrix * vec4(position, 1.0)).xyz;\nvTwNrm = mat3(uRobotInv) * mat3(modelMatrix) * normal;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>
varying vec3 vTwPos;
varying vec3 vTwNrm;
float twill(vec2 p) {                     // p in millimetres
  vec2 q = p / 3.0;                        // 3 mm tows
  vec2 c = floor(q);
  vec2 f = fract(q);
  bool warp = mod(c.x + c.y, 4.0) < 2.0;  // over two, under two
  float bulge = sin(3.14159 * (warp ? f.y : f.x));
  return warp ? 0.55 + 0.45 * bulge : 0.2 + 0.3 * bulge;
}`)
      .replace('#include <color_fragment>', `#include <color_fragment>
vec3 twN = abs(normalize(vTwNrm));
vec3 twP = vTwPos * 1000.0;
float tw = (twN.x > twN.y && twN.x > twN.z) ? twill(twP.yz) : ((twN.y > twN.z) ? twill(twP.xz) : twill(twP.xy));
// fade to the average weave tone once tows get smaller than a few pixels (no moire)
float twPix = length(fwidth(twP)) / 3.0;
tw = mix(0.42, tw, 1.0 - smoothstep(0.18, 0.45, twPix));
diffuseColor.rgb = diffuseColor.rgb * 0.6 + vec3(0.035) * tw;`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
roughnessFactor = clamp(roughnessFactor * (1.3 - 0.6 * tw), 0.12, 1.0);`);
  };
  mat.customProgramCacheKey = () => 'carbon-twill';
  mat.needsUpdate = true;
}
const START_TARGET: [number, number, number] = [0, 0.14, 0];
// terrain: points along a wheel's footprint (m, along the robot) where the ground is sampled
/** A part's box at rest, measured the first time it is asked for (joining parts changes how boxes come out). */
const restBoxes = new WeakMap<THREE.Object3D, THREE.Box3>();
function boxOf(o: THREE.Object3D, exact = false) {
  let b = restBoxes.get(o);
  if (!b) { o.updateWorldMatrix(true, true); restBoxes.set(o, (b = new THREE.Box3().setFromObject(o, exact))); }
  return b;
}

/** The soft shadow on the floor. Drawing it means drawing the whole robot again, so it is only redrawn while something moves. */
function SoftShadow({ scene, input, scale, far }: { scene: THREE.Object3D; input: MutableRefObject<RigInput>; scale: number; far: number }) {
  const [still, setStill] = useState(false);
  const watch = useRef({ nodes: [] as THREE.Object3D[], of: null as THREE.Object3D | null, sum: NaN, calm: 0 });
  useFrame(() => {
    const w = watch.current;
    if (w.of !== scene) {
      w.of = scene;
      w.nodes = [scene];
      scene.traverse((o) => { if ((o.userData as { joint?: unknown }).joint) w.nodes.push(o); });
    }
    let sum = 0;
    w.nodes.forEach((o, i) => { const p = o.position, q = o.quaternion; sum += (i + 1) * (p.x + 2 * p.y + 3 * p.z + 5 * q.x + 7 * q.y + 11 * q.z + 13 * q.w); });
    const moved = Math.abs(sum - w.sum) > 1e-7 || !Number.isFinite(w.sum) || !!input.current.scene?.visible;
    w.sum = sum;
    w.calm = moved ? 0 : w.calm + 1;
    if (moved && still) setStill(false);
    else if (w.calm === 15 && !still) setStill(true);
  });
  // changing 'frames' starts its count again, so coming to rest draws it once more in the final pose
  return <ContactShadows frames={still ? 1 : Infinity} position={[0, 0.001, 0]} opacity={0.55} scale={scale} blur={2.4} far={far} />;
}

const WHEEL_SAMPLES = [-0.1, -0.05, 0, 0.05, 0.1];   // constant, so re-renders don't reset the view

function Robot({
  url, input, pose, onReady, rootRef, shadow, terrain, maxTurn = MAX_TURN, sticky,
}: { url: string; input: MutableRefObject<RigInput>; pose: MutableRefObject<Pose>; onReady: (limits: JointLimits) => void;
    rootRef?: MutableRefObject<THREE.Object3D | null>; shadow?: { scale: number; far: number }; terrain?: RobotView['terrain']; maxTurn?: number; sticky?: RobotView['sticky'] }) {
  // Draco decoder bundled with the site (public/draco), so pages don't depend on Google's CDN
  const { scene } = useGLTF(url, `${import.meta.env.BASE_URL}draco/`, true);
  if (rootRef) rootRef.current = scene;
  const current = useRef<Record<string, number>>({});
  const velocity = useRef<Record<string, number>>({});
  const mover = useRef<THREE.Group>(null);
  const bind = useRef({ t: 0, from: 0, until: 0, free: 0, mode: '' });       // sticky swerve: when it is jammed (s)
  const stuckLabel = useRef<HTMLDivElement>(null);
  const moves = useRef<Record<string, Move>>({});                            // planned demo moves, per joint
  const baseMoves = useRef<[Move, Move, Move] | null>(null);                 // and for the robot itself (x, z, turn)
  const tilt = useRef<THREE.Group>(null);                                    // terrain: chassis height, pitch and roll
  const ride = useRef({ h: 0, pitch: 0, roll: 0, rock: 0, init: false });
  const lastReset = useRef(0);

  // Find every joint node and remember its rest pose
  const { joints, turnRadius } = useMemo(() => {
    boxOf(scene, true);                        // the robot's own box to the last vertex, so its wheels really touch the floor
    scene.traverse((o) => { if ((o.userData as { joint?: unknown }).joint) boxOf(o); });
    mergeParts(scene);
    const list: Joint[] = [];
    scene.updateMatrixWorld(true);
    scene.traverse((o) => {
      const raw = (o.userData as { joint?: string | JointMeta }).joint;
      if (!raw) return;
      const meta0: JointMeta = typeof raw === 'string' ? JSON.parse(raw) : raw;
      // a joint whose direction the rig got backwards (fixed per robot, e.g. StretchBot's ring): turn its axis round
      const meta: JointMeta = input.current.flip?.includes(o.name) ? { ...meta0, axis: meta0.axis.map((v) => -v) as typeof meta0.axis } : meta0;
      const j: Joint = {
        node: o, meta, basePos: o.position.clone(), baseQuat: o.quaternion.clone(),
        axis: new THREE.Vector3(...meta.axis).normalize(),
        // slide axes are stored in the joint's own frame; a joint's position is in its parent's
        // frame, so turn the axis by the joint's own rotation (matters for robots turned to face +X)
        moveAxis: new THREE.Vector3(...meta.axis).normalize().applyQuaternion(o.quaternion),
        spin: 0, radius: 0.05,
        corner: (o.name.match(/_(fl|fr|rl|rr)$/) ?? [])[1] ?? '',
      };
      if (meta.type === 'spin') {
        // wheel radius = half the wheel's height, measured from its geometry
        const size = boxOf(o).getSize(new THREE.Vector3());
        j.radius = Math.max(size.y / 2, 0.01);
        // positive spin = rolling forward (+X), checked in world space so it holds however
        // the joint itself is oriented: the world axis must point along -Z (glTF: left = -Z)
        const worldAxis = j.axis.clone().applyQuaternion(o.getWorldQuaternion(new THREE.Quaternion()));
        if (worldAxis.z > 0) j.axis.negate();
      }
      if (meta.type === 'swerve') {
        // swerve wheel: same rules as a mecanum wheel (radius from its height, + = rolling forward with the
        // module pointing forward), checked at rest where every module points forward
        const size = boxOf(o).getSize(new THREE.Vector3());
        j.radius = Math.max(size.y / 2, 0.01);
        const worldAxis = j.axis.clone().applyQuaternion(o.getWorldQuaternion(new THREE.Quaternion()));
        if (worldAxis.z > 0) j.axis.negate();
      }
      if (meta.type === 'steer') {
        // + = turning left (counter-clockwise seen from above): the world axis must point up
        const worldAxis = j.axis.clone().applyQuaternion(o.getWorldQuaternion(new THREE.Quaternion()));
        if (worldAxis.y < 0) j.axis.negate();
        j.target = 0;
      }
      if (meta.type === 'belt' && meta.path) {
        // a timing belt: its teeth (children, in name order) travel round this path
        const pts = meta.path.map((p) => new THREE.Vector3(...p));
        const cum = [0];
        for (let i = 0; i < pts.length; i++) cum.push(cum[i] + pts[i].distanceTo(pts[(i + 1) % pts.length]));
        const teeth = [...o.children].sort((a, b) => a.name.localeCompare(b.name));
        j.belt = { pts, cum, L: cum[cum.length - 1], teeth };
      }
      list.push(j);
    });
    // distance from the robot centre to the wheels, for turning on the spot
    // (only the wheels themselves: motor pulleys also use the spin type)
    const wheels = list.filter((j) => j.meta.type === 'spin' && /^joint_wheel_/.test(j.node.name));
    const centres = wheels.map((j) => boxOf(j.node).getCenter(new THREE.Vector3()));
    const mid = centres.reduce((a, c) => a.add(c), new THREE.Vector3()).multiplyScalar(1 / Math.max(centres.length, 1));
    const halfLen = Math.max(...centres.map((c) => Math.abs(c.x - mid.x)), 0.05);
    const halfWidth = Math.max(...centres.map((c) => Math.abs(c.z - mid.z)), 0.05);
    // swerve modules: where each steering axis is (forward, left) from the middle of the modules, so each
    // module can be pointed and rolled for the robot's motion; the wheel shares its module's position
    const steers = list.filter((j) => j.meta.type === 'steer');
    if (steers.length) {
      const at = steers.map((j) => j.node.getWorldPosition(new THREE.Vector3()));
      const sm = at.reduce((a, c) => a.add(c), new THREE.Vector3()).multiplyScalar(1 / at.length);
      const byCorner: Record<string, [number, number]> = {};
      steers.forEach((j, i) => { j.module = [at[i].x - sm.x, -(at[i].z - sm.z)]; byCorner[j.corner] = j.module; });
      for (const j of list) if (j.meta.type === 'swerve') j.module = byCorner[j.corner];
    }
    return { joints: list, turnRadius: halfLen + halfWidth };
  }, [scene]);
  // belts / cables that follow moving pulleys: their stops, and where each stop's part sits at rest
  const cables = useMemo(() => {
    const out: CableRig[] = [];
    scene.updateMatrixWorld(true);
    const rootInv = scene.matrixWorld.clone().invert();
    scene.traverse((o) => {
      const raw = (o.userData as { joint?: string | JointMeta }).joint;
      if (!raw) return;
      const meta0: JointMeta = typeof raw === 'string' ? JSON.parse(raw) : raw;
      // a joint whose direction the rig got backwards (fixed per robot, e.g. StretchBot's ring): turn its axis round
      const meta: JointMeta = input.current.flip?.includes(o.name) ? { ...meta0, axis: meta0.axis.map((v) => -v) as typeof meta0.axis } : meta0;
      if (meta.type !== 'cable' || !meta.stops) return;
      const pts = meta.stops.map((cp) => {
        // three.js strips ':' and '.' from node names, so look the part up the same way
        const node = scene.getObjectByName(THREE.PropertyBinding.sanitizeNodeName(cp.node)) ?? scene.getObjectByName(cp.node) ?? scene;
        return { node, rest: new THREE.Vector3(...cp.p), restInv: rootInv.clone().multiply(node.matrixWorld).invert(), r: cp.r, s: cp.s };
      });
      const n = new THREE.Vector3(...meta.axis).normalize();
      const u = new THREE.Vector3(1, 0, 0).addScaledVector(n, -n.x).normalize();
      const v = new THREE.Vector3().crossVectors(n, u);
      const mesh = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ color: 0x141414, roughness: 0.8, metalness: 0.05 }));
      mesh.name = `${o.name}_band`;
      mesh.frustumCulled = false;
      scene.add(mesh);
      out.push({ mesh, pts, n, u, v, width: meta.width ?? 0.008, thick: meta.thickness ?? 0.0016, closed: meta.closed !== false });
    });
    return out;
  }, [scene]);

  // Centre the robot on the middle of its wheelbase (what a drivetrain turns about), with its
  // wheels on the floor; robots without wheel joints fall back to the bounding-box centre
  const offset = useMemo(() => {
    scene.updateMatrixWorld(true);
    const box = boxOf(scene);
    const c = box.getCenter(new THREE.Vector3());
    const wheels: THREE.Vector3[] = [];
    scene.traverse((o) => {
      if (/^joint_wheel_/.test(o.name)) wheels.push(o.getWorldPosition(new THREE.Vector3()));
    });
    if (wheels.length) {
      c.x = wheels.reduce((s, p) => s + p.x, 0) / wheels.length;
      c.z = wheels.reduce((s, p) => s + p.z, 0) / wheels.length;
    }
    return new THREE.Vector3(-c.x, -box.min.y, -c.z);
  }, [scene]);

  // terrain: where each wheel sits at rest (robot frame), how far apart they are, and which way the rocker turns them
  const suspension = useMemo(() => {
    if (!terrain) return null;
    scene.updateMatrixWorld(true);
    const inv = scene.matrixWorld.clone().invert();
    const at = (o: THREE.Object3D) => o.getWorldPosition(new THREE.Vector3()).applyMatrix4(inv).add(offset);
    const wheel: Record<string, THREE.Vector3> = {};
    let radius = 0.1;
    for (const j of joints) {
      if (!/^joint_wheel_(fl|fr|rl|rr)$/.test(j.node.name)) continue;
      wheel[j.corner] = at(j.node);
      radius = j.radius;
    }
    const rocker = joints.find((j) => j.node.name === terrain.rocker);
    const flNode = joints.find((j) => j.node.name === 'joint_wheel_fl')?.node;
    if (!rocker || !flNode || Object.keys(wheel).length < 4) return null;
    // turn the rocker a little and see whether the front-left wheel goes up or down
    const y0 = at(flNode).y;
    rocker.node.quaternion.copy(rocker.baseQuat).multiply(new THREE.Quaternion().setFromAxisAngle(rocker.axis, 0.05));
    scene.updateMatrixWorld(true);
    const sign = Math.sign(at(flNode).y - y0) || 1;
    rocker.node.quaternion.copy(rocker.baseQuat);
    scene.updateMatrixWorld(true);
    return {
      wheel, radius, sign, limit: rocker.meta.max ?? 20,
      base: (wheel.fl.x + wheel.fr.x) / 2 - (wheel.rl.x + wheel.rr.x) / 2,    // front-rear wheel distance
      track: (wheel.fr.z + wheel.rr.z) / 2 - (wheel.fl.z + wheel.rl.z) / 2,   // left-right (left = -z)
    };
  }, [scene, joints, offset, terrain]);

  useEffect(() => {
    scene.traverse((o) => {
      if ((o as THREE.Mesh).isMesh) {
        o.castShadow = true;
        const mats = (o as THREE.Mesh).material;
        for (const m of Array.isArray(mats) ? mats : [mats]) {
          if (/carbon(?!ate)/i.test(m.name)) applyCarbonTwill(m);      // not polycarbonate
        }
      }
    });
    const limits: JointLimits = {};
    for (const j of joints) {
      if (j.meta.min !== undefined && j.meta.max !== undefined) limits[j.meta.group ?? j.node.name] = { min: j.meta.min, max: j.meta.max };
    }
    onReady(limits);
  }, [scene, joints, onReady]);

  useFrame((_, delta) => {
    const dt = Math.min(delta, 0.05);
    const { targets, keys, resetPose, drive } = input.current;
    const p = pose.current;

    if (resetPose !== lastReset.current) {
      lastReset.current = resetPose;
      Object.assign(p, { x: 0, z: 0, yaw: 0, vx: 0, vy: 0, w: 0 });
      baseMoves.current = null;
    }
    const base = input.current.demoBase;
    if (!base) { moves.current = {}; baseMoves.current = null; }

    // ---- mechanisms ease toward their slider targets
    // critically damped spring: starts from rest, glides, and settles without overshoot,
    // so every change (a slider or the next demo step) begins and ends smoothly
    // how quickly joints settle on their targets: gentler while a demo plays, so each move is easy to follow
    const W = input.current.demoSlow ? 2.4 : 5;
    let arrived = true;
    for (const key of Object.keys(targets)) {
      if (current.current[key] === undefined) {
        current.current[key] = targets[key];   // open at the start pose, no animation from 0
        velocity.current[key] = 0;
        continue;
      }
      const c = current.current[key];
      let v = velocity.current[key] ?? 0;
      if (base) {
        let m = moves.current[key];
        if (!m || m.to !== targets[key]) {
          // time from the distance and that joint's top speed; claws and rollers just take a moment
          const kind = key === 'grip' ? undefined : joints.find((j) => (j.meta.group ?? j.node.name) === key)?.meta.type;
          const d = targets[key] - c;
          const T = kind === 'translate' ? moveTime(d, DEMO_SPEED.slide) : kind === 'rotate' ? moveTime(d, DEMO_SPEED.turn) : 0.6;
          m = moves.current[key] = { from: c, v0: v, to: targets[key], t: Math.abs(d) < 1e-6 && Math.abs(v) < 1e-6 ? T : 0, T };
        }
        m.t += dt;
        [current.current[key], velocity.current[key]] = moveAt(m);
        if (m.t < m.T) arrived = false;
        continue;
      }
      v += (W * W * (targets[key] - c) - 2 * W * v) * dt;
      const next = c + v * dt;
      const settled = Math.abs(targets[key] - next) < 1e-5 && Math.abs(v) < 1e-4;
      current.current[key] = settled ? targets[key] : next;
      velocity.current[key] = settled ? 0 : v;
      if (Math.abs(targets[key] - current.current[key]) > Math.max(0.002, 0.01 * Math.abs(targets[key]))) arrived = false;
    }
    if (base) {
      const want: [number, number, number] = [base[0], base[1], THREE.MathUtils.degToRad(base[2])];
      const b = baseMoves.current;
      if (!b || b.some((m, i) => m.to !== want[i])) {
        const now = [p.x, p.z, p.yaw], vel = b ? b.map((m) => moveAt(m)[1]) : [0, 0, 0];
        const T = Math.max(moveTime(Math.hypot(want[0] - now[0], want[1] - now[1]), DEMO_SPEED.drive),
          moveTime(THREE.MathUtils.radToDeg(want[2] - now[2]), DEMO_SPEED.spin));
        const still = want.every((w, i) => Math.abs(w - now[i]) < 1e-6);
        baseMoves.current = want.map((w, i) => ({ from: now[i], v0: vel[i], to: w, t: still ? T : 0, T })) as [Move, Move, Move];
      }
      const [mx, mz, mw] = baseMoves.current!;
      for (const m of [mx, mz, mw]) m.t += dt;
      if (mx.t < mx.T) arrived = false;
    }
    input.current.arrived = arrived;

    // ---- driving: W/S forward-back, A/D strafe, Q/E turn (robot frame, +X = front)
    const ramp = 1 - Math.exp(-dt * ACCEL);
    // keys and the drive sliders add up (each capped at full speed)
    const cap = (v: number) => Math.max(-1, Math.min(1, v));
    let wantX = cap(Number(keys.w) - Number(keys.s) + (drive?.x ?? 0)) * MAX_SPEED;
    let wantY = cap(Number(keys.a) - Number(keys.d) + (drive?.y ?? 0)) * MAX_SPEED;   // + = left
    let wantW = cap(Number(keys.q) - Number(keys.e) + (drive?.w ?? 0)) * maxTurn;     // + = turn left
    // sticky swerve: turning (or, less often, strafing) can jam the modules part way round. The rover stops and its
    // wheels shudder until it works free; driving straight never jams, and letting go of the keys frees it at once
    let stuck = false;
    if (sticky && !base) {
      const s = bind.current;
      s.t += dt;
      const mode = Math.abs(wantW) > 0.1 * maxTurn ? 'turn'
        : Math.abs(wantY) > 0.1 * MAX_SPEED && Math.abs(wantY) >= Math.abs(wantX) ? 'strafe' : '';
      if (mode && s.t >= s.until && s.t >= s.free) {
        const [start, perSecond] = sticky[mode as 'turn' | 'strafe'];
        if (Math.random() < (mode === s.mode ? perSecond * dt : start)) {
          s.from = s.t + 0.12;                                 // the modules have begun to swing when it catches
          s.until = s.from + 1 + Math.random() * 1.8;
          s.free = s.until + 1.5;                              // once free, it runs for a bit before it can jam again
        }
      }
      if (!mode) s.until = s.free = 0;
      s.mode = mode;
      stuck = mode !== '' && s.t >= s.from && s.t < s.until;
      if (stuck) wantX = wantY = wantW = 0;
      if (stuckLabel.current) stuckLabel.current.style.opacity = stuck ? '1' : '0';
    }
    const grip = stuck ? 1 - Math.exp(-dt * 25) : ramp;        // it stops dead when it jams
    p.vx += (wantX - p.vx) * grip;
    p.vy += (wantY - p.vy) * grip;
    p.w += (wantW - p.w) * grip;
    const shudder = stuck ? Math.sin(bind.current.t * 55) : 0;
    if (!base) p.yaw += p.w * dt;
    const cos = Math.cos(p.yaw), sin = Math.sin(p.yaw);
    // robot forward (+X) and left (-Z) in world space after turning by yaw
    if (base && baseMoves.current) {
      // a demo: follow the planned drive; the speeds in the robot's own frame turn the wheels
      const [[x, vx], [z, vz], [yaw, w]] = baseMoves.current.map(moveAt);
      const cy = Math.cos(yaw), sy = Math.sin(yaw);
      Object.assign(p, { x, z, yaw, w, vx: cy * vx - sy * vz, vy: -sy * vx - cy * vz });
    } else {
      p.x += (cos * p.vx - sin * p.vy) * dt;
      p.z += (-sin * p.vx - cos * p.vy) * dt;
    }
    if (mover.current) {
      mover.current.position.set(p.x, 0, p.z);
      mover.current.rotation.y = p.yaw;
    }
    // ---- terrain: every wheel rests on the ground under it. Each side's legs rock to match the slope between its two
    // wheels (the crossbar turns the other side the opposite way), and the chassis takes the average: pitch from both
    // sides' front-rear slopes, roll and height from the two sides' mean heights
    if (suspension && tilt.current) {
      const S = suspension, R = S.radius, cy = Math.cos(p.yaw), sy = Math.sin(p.yaw);
      const under = (c: string) => {
        const w = S.wheel[c];
        const wx = p.x + cy * w.x + sy * w.z, wz = p.z - sy * w.x + cy * w.z;
        let top = -1e9;
        for (const d of WHEEL_SAMPLES) {                 // a wheel of radius R touches the highest point under it
          for (const e of [-0.04, 0.04]) {               // both edges of the tread
            const sx = wx + cy * d + sy * e, sz = wz - sy * d + cy * e;
            top = Math.max(top, terrainHeight(sx, sz) - (R - Math.sqrt(Math.max(R * R - d * d, 0))));
          }
        }
        return top;
      };
      const fl = under('fl'), rl = under('rl'), fr = under('fr'), rr = under('rr');
      const aL = Math.atan2(fl - rl, S.base), aR = Math.atan2(fr - rr, S.base);
      const pitch = (aL + aR) / 2;
      const lim = THREE.MathUtils.degToRad(S.limit);
      const rock = Math.max(-lim, Math.min(lim, aL - pitch));
      const midL = (fl + rl) / 2, midR = (fr + rr) / 2;
      const roll = Math.atan2(midL - midR, S.track);
      const r = ride.current, k = r.init ? 1 - Math.exp(-dt * 14) : 1;
      r.h += ((midL + midR) / 2 - r.h) * k; r.pitch += (pitch - r.pitch) * k; r.roll += (roll - r.roll) * k; r.rock += (rock - r.rock) * k;
      r.init = true;
      tilt.current.position.y = r.h;
      tilt.current.rotation.set(r.roll, 0, r.pitch, 'YXZ');
      current.current[terrain?.rocker ?? ''] = THREE.MathUtils.radToDeg(r.rock) * S.sign;
    }
    mover.current?.updateMatrixWorld();
    twillRobotInverse.value.copy((tilt.current ?? mover.current)?.matrixWorld ?? new THREE.Matrix4()).invert();

    const steerAt: Record<string, number> = {};   // swerve: each module's steering angle this frame, by corner
    for (const j of joints) {
      const m = j.meta;
      const name = j.node.name;
      if (m.type === 'steer' && j.module) {
        // swerve module: point it the way its steering axis moves (robot motion + turning about the centre);
        // of the two ways it could face, take the one nearer where it points now (the wheel just rolls backwards),
        // within its +-90 degree range; standing still it keeps its angle, like the real modules
        const [px, py] = j.module;
        const mvx = p.vx - p.w * py, mvy = p.vy + p.w * px;
        if (!stuck && Math.hypot(mvx, mvy) > 0.01) {
          const a = Math.atan2(mvy, mvx);
          const options = [a, a - Math.PI, a + Math.PI].filter((c) => Math.abs(c) <= Math.PI / 2 + 0.2);
          j.target = options.reduce((best, c) => (Math.abs(c - j.spin) < Math.abs(best - j.spin) ? c : best), options[0] ?? 0);
        }
        if (!stuck) j.spin += ((j.target ?? 0) - j.spin) * (1 - Math.exp(-dt * 12));   // jammed: held where it caught
        steerAt[j.corner] = j.spin;
        tmpQ.setFromAxisAngle(j.axis, j.spin + shudder * 0.025);
        j.node.quaternion.copy(j.baseQuat).multiply(tmpQ);
        continue;
      }
      if (m.type === 'swerve' && j.module) {
        // the wheel rolls at its module's speed along the way the module points
        const [px, py] = j.module;
        const a = steerAt[j.corner] ?? 0;
        const roll = (p.vx - p.w * py) * Math.cos(a) + (p.vy + p.w * px) * Math.sin(a);
        j.spin += (roll / j.radius) * dt;
        tmpQ.setFromAxisAngle(j.axis, j.spin);
        j.node.quaternion.copy(j.baseQuat).multiply(tmpQ);
        continue;
      }
      if (m.type === 'rotate') {
        let deg = current.current[m.group ?? name] ?? 0;
        if (m.limit_by) {
          // never past the collision limit for the driving joint's current position
          const d = current.current[m.limit_by.driver] ?? 0;
          const pts = m.limit_by.points;
          let max = pts[pts.length - 1][1];
          for (let k = 0; k < pts.length - 1; k++) {
            if (d <= pts[k + 1][0]) {
              const u = (d - pts[k][0]) / Math.max(pts[k + 1][0] - pts[k][0], 1e-9);
              max = pts[k][1] + (pts[k + 1][1] - pts[k][1]) * Math.min(Math.max(u, 0), 1);
              break;
            }
          }
          deg = Math.min(deg, max);
          if (m.limit_by.min_points) {
            const mp = m.limit_by.min_points;
            let min = mp[mp.length - 1][1];
            for (let k = 0; k < mp.length - 1; k++) {
              if (d <= mp[k + 1][0]) {
                const u = (d - mp[k][0]) / Math.max(mp[k + 1][0] - mp[k][0], 1e-9);
                min = mp[k][1] + (mp[k + 1][1] - mp[k][1]) * Math.min(Math.max(u, 0), 1);
                break;
              }
            }
            deg = Math.max(deg, min);
          }
        }
        tmpQ.setFromAxisAngle(j.axis, THREE.MathUtils.degToRad(deg));
        j.node.quaternion.copy(j.baseQuat).multiply(tmpQ);
      } else if (m.type === 'translate') {
        j.node.position.copy(j.basePos).addScaledVector(j.moveAxis, current.current[name] ?? 0);
      } else if (m.type === 'follow') {
        const v = (current.current[m.driver ?? ''] ?? 0) * (m.factor ?? 1);
        j.node.position.copy(j.basePos).addScaledVector(j.moveAxis, v);
      } else if (m.type === 'belt' && j.belt) {
        // the belt runs at the wheel pulley's rim speed; each tooth sits at its place along the path
        const t = p.w * turnRadius;
        const rim = { fl: p.vx + p.vy - t, fr: p.vx - p.vy + t, rl: p.vx - p.vy - t, rr: p.vx + p.vy + t }[
          j.corner as 'fl' | 'fr' | 'rl' | 'rr'] ?? p.vx;
        if (m.driver) {
          // a chain/belt driven by a joint: it has run (joint angle x pitch radius) round the loop
          j.spin = (m.dir ?? 1) * THREE.MathUtils.degToRad(current.current[m.driver] ?? 0) * (m.rp ?? 0.05);
        } else {
          j.spin += (m.dir ?? 1) * (rim / (m.wheel_radius ?? 0.048)) * (m.rp ?? 0.019) * dt;
        }
        const { pts, cum, L, teeth } = j.belt;
        const n = teeth.length;
        for (let i = 0; i < n; i++) {
          let s = (i * L / n + (m.phase ?? 0) + j.spin) % L;
          if (s < 0) s += L;
          let lo = 0, hi = pts.length - 1;
          while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (cum[mid] <= s) lo = mid; else hi = mid - 1; }
          const a = pts[lo], b = pts[(lo + 1) % pts.length];
          const f = (s - cum[lo]) / Math.max(cum[lo + 1] - cum[lo], 1e-9);
          teeth[i].position.lerpVectors(a, b, f);
          beltX.subVectors(b, a).normalize();
          beltZ.crossVectors(beltX, j.axis);
          beltM.makeBasis(beltX, j.axis, beltZ);
          teeth[i].quaternion.setFromRotationMatrix(beltM);
        }
      } else if (m.type === 'odom' && m.roll && m.pos) {
        // odometry dead wheel: spins with the floor's motion under it (robot frame: x forward,
        // y left, w counter-clockwise), like the real pods measuring the robot's travel
        const vx = p.vx - p.w * m.pos[1];
        const vy = p.vy + p.w * m.pos[0];
        j.spin += ((vx * m.roll[0] + vy * m.roll[1]) / (m.radius ?? 0.023)) * dt;
        tmpQ.setFromAxisAngle(j.axis, j.spin);
        j.node.quaternion.copy(j.baseQuat).multiply(tmpQ);
      } else if (m.type === 'map' && m.points && m.driver) {
        // angle looked up from the driver's position (linkages solved by the rig script)
        const d = current.current[m.driver] ?? 0;
        const pts = m.points;
        let deg = pts[pts.length - 1][1];
        if (d <= pts[0][0]) deg = pts[0][1];
        else for (let k = 0; k < pts.length - 1; k++) {
          if (d <= pts[k + 1][0]) {
            const u = (d - pts[k][0]) / Math.max(pts[k + 1][0] - pts[k][0], 1e-9);
            deg = pts[k][1] + (pts[k + 1][1] - pts[k][1]) * u;
            break;
          }
        }
        tmpQ.setFromAxisAngle(j.axis, THREE.MathUtils.degToRad(deg));
        j.node.quaternion.copy(j.baseQuat).multiply(tmpQ);
      } else if (m.type === 'motor') {
        // continuous spin while its switch is on (eases up to speed and back down)
        const power = m.drive
          ? Object.entries(m.drive).reduce((s, [k, f]) => s + (current.current[k] ?? 0) * f, 0)
          : current.current[m.group ?? name] ?? 0;
        j.spin += power * (m.speed ?? 6) * dt;
        tmpQ.setFromAxisAngle(j.axis, j.spin);
        j.node.quaternion.copy(j.baseQuat).multiply(tmpQ);
      } else if (m.type === 'mix') {
        let deg = 0;
        for (const [k, coef] of Object.entries(m.terms ?? {})) deg += (current.current[k] ?? 0) * coef;
        tmpQ.setFromAxisAngle(j.axis, THREE.MathUtils.degToRad(deg));
        j.node.quaternion.copy(j.baseQuat).multiply(tmpQ);
      } else if (m.type === 'spin') {
        // mecanum wheel speeds (m/s at the rim) for the requested motion
        const t = p.w * turnRadius;
        // roller layout measured from the CAD (bottom rollers: front-left / rear-right about -45 deg,
        // front-right / rear-left about +45 deg), as on Shreyas's robots: driving diagonally
        // forward-right spins front-right + rear-left while front-left + rear-right stop
        // diagonal driving spins front-right + rear-left and stops front-left + rear-right
        // (forward-right), matching the roller layout measured from the CAD and Shreyas's robots
        const rim = { fl: p.vx + p.vy - t, fr: p.vx - p.vy + t, rl: p.vx - p.vy - t, rr: p.vx + p.vy + t }[
          j.corner as 'fl' | 'fr' | 'rl' | 'rr'] ?? p.vx;
        // a motor's pulley turns in step with its wheel through the belt (ratio = wheel / motor pulley)
        j.spin += (rim / (m.wheel_radius ?? j.radius)) * (m.ratio ?? 1) * dt;
        tmpQ.setFromAxisAngle(j.axis, j.spin);
        j.node.quaternion.copy(j.baseQuat).multiply(tmpQ);
      }
    }
    // cables last, once every joint has moved this frame
    for (const cb of cables) updateCable(cb, scene);
  });

  return (
    <group ref={mover}>
      <group ref={tilt}>
        <group position={offset}>
          <primitive object={scene} />
        </group>
      </group>
      {sticky && (
        <Html position={[0, 1.15, 0]} center style={{ pointerEvents: 'none' }}>
          <div ref={stuckLabel} style={{
            opacity: 0, transition: 'opacity 0.15s', whiteSpace: 'nowrap', padding: '4px 10px', borderRadius: 8,
            background: 'rgba(120, 20, 20, 0.88)', color: '#fff', fontSize: 13,
          }}>Swerve stuck!</div>
        </Html>
      )}
      {!terrain && <SoftShadow scene={scene} input={input} scale={shadow?.scale ?? 1.2} far={shadow?.far ?? 0.6} />}
    </group>
  );
}

/** Moves the camera with the robot so it stays in view while driving. */
function Follow({ pose, terrain, input }: { pose: MutableRefObject<Pose>; terrain?: boolean; input: MutableRefObject<RigInput> }) {
  const controls = useThree((s) => s.controls) as OrbitControlsImpl | null;
  const camera = useThree((s) => s.camera);
  const last = useRef(new THREE.Vector3());
  useFrame(() => {
    if (!controls) return;
    // on terrain the view also rises and falls with the ground (the soil, not the rocks, so it doesn't jolt)
    const now = new THREE.Vector3(pose.current.x, terrain ? groundHeight(pose.current.x, pose.current.z) : 0, pose.current.z);
    if (input.current.demoCam) { last.current.copy(now); return; }     // the demo's wide shot stays put
    const step = now.clone().sub(last.current);
    if (step.lengthSq() > 0) {
      camera.position.add(step);
      controls.target.add(step);
      controls.update();
      last.current.copy(now);
    }
  });
  return null;
}

/** Eases to the demo's wide shot when it starts and back to the viewer's own view when it stops; orbiting by hand wins. */
function DemoCamera({ input }: { input: MutableRefObject<RigInput> }) {
  const controls = useThree((s) => s.controls) as OrbitControlsImpl | null;
  const camera = useThree((s) => s.camera);
  const st = useRef<{ on: boolean; t: number; busy: boolean; touched: boolean; home?: [THREE.Vector3, THREE.Vector3]; from: [THREE.Vector3, THREE.Vector3]; to: [THREE.Vector3, THREE.Vector3] }>(
    { on: false, t: 0, busy: false, touched: false, from: [new THREE.Vector3(), new THREE.Vector3()], to: [new THREE.Vector3(), new THREE.Vector3()] });
  useEffect(() => {
    if (!controls) return;
    const grab = () => { st.current.busy = false; st.current.touched = true; };
    controls.addEventListener('start', grab);
    return () => controls.removeEventListener('start', grab);
  }, [controls]);
  useFrame((_, delta) => {
    if (!controls) return;
    const s = st.current, cam = input.current.demoCam;
    const go = (pos: THREE.Vector3, target: THREE.Vector3) => {
      s.from = [camera.position.clone(), controls.target.clone()]; s.to = [pos, target]; s.t = 0; s.busy = true;
    };
    if (cam && !s.on) {
      s.on = true; s.touched = false; s.home = [camera.position.clone(), controls.target.clone()];
      // the shot is framed for a desktop-shaped view; in a narrower one (a phone) back up so nothing is cut off
      const t = new THREE.Vector3(...cam.target);
      const back = Math.max(1, 1.35 / (camera as THREE.PerspectiveCamera).aspect);
      go(new THREE.Vector3(...cam.position).sub(t).multiplyScalar(back).add(t), t);
    } else if (!cam && s.on) {
      s.on = false;
      if (!s.touched && s.home) go(...s.home);
    }
    if (!s.busy) return;
    s.t = Math.min(1, s.t + Math.min(delta, 0.05) / 1.6);
    const e = s.t ** 3 * (s.t * (s.t * 6 - 15) + 10);
    camera.position.lerpVectors(s.from[0], s.to[0], e);
    controls.target.lerpVectors(s.from[1], s.to[1], e);
    controls.update();
    if (s.t >= 1) s.busy = false;
  });
  return null;
}

function RobotRig({
  url, input, onReady,
  demoLoaded = false,
  onDemoError,
  view,
}: { url: string; input: MutableRefObject<RigInput>; onReady: (limits: JointLimits) => void; demoLoaded?: boolean; onDemoError?: () => void;
    view?: RobotView }) {
  const pose = useRef<Pose>({ x: 0, z: 0, yaw: 0, vx: 0, vy: 0, w: 0 });
  const rootRef = useRef<THREE.Object3D | null>(null);
  return (
    <Canvas
      shadows
      dpr={[1, 2]}
      camera={{ fov: 32, position: view?.camera ?? [0.78, 0.5, 0.98], near: view?.terrain ? 0.05 : 0.01, far: 2000 }}
      gl={{ antialias: true, toneMapping: THREE.NeutralToneMapping, toneMappingExposure: 0.85 }}
    >
      {!view?.terrain && <ambientLight intensity={0.35} />}
      {!view?.terrain && <directionalLight position={[2, 3, 1.5]} intensity={1.1} />}
      {/* the studio lighting comes from another server: without it, plain lights do */}
      <ErrorBoundary fallback={<hemisphereLight args={['#ffffff', '#8a8f98', view?.terrain ? 0.8 : 1.6]} />}>
        <Suspense fallback={null}>
          <Environment preset="studio" environmentIntensity={view?.terrain ? 0.4 : 0.65} />
        </Suspense>
      </ErrorBoundary>
      {view?.terrain ? <Terrain follow={pose} /> : <Floor />}
      <Suspense fallback={null}>
        <Robot url={url} input={input} pose={pose} onReady={onReady} rootRef={rootRef} shadow={view?.shadow} terrain={view?.terrain} maxTurn={view?.maxTurn} sticky={view?.sticky} />
      </Suspense>
      {input.current.scene && demoLoaded && (
        <ErrorBoundary fallback={null} onError={onDemoError}>
          <Suspense fallback={null}>
            <DemoPhysics input={input} rootRef={rootRef} />
          </Suspense>
        </ErrorBoundary>
      )}
      <OrbitControls
        makeDefault
        target={view?.target ?? START_TARGET}
        enableDamping
        minDistance={view?.minDistance ?? 0.35}
        maxDistance={view?.maxDistance ?? Infinity}
        maxPolarAngle={Math.PI / 2 - 0.05}
      />
      <Follow pose={pose} terrain={!!view?.terrain} input={input} />
      <DemoCamera input={input} />
    </Canvas>
  );
}

// The page re-renders on every keypress; the 3D view doesn't need to.
export default memo(RobotRig);
