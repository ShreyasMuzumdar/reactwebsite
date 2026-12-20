import { memo, Suspense, useEffect, useMemo, useRef, type MutableRefObject } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { ContactShadows, Environment, Grid, Html, OrbitControls, useGLTF, useProgress } from '@react-three/drei';
import * as THREE from 'three';
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib';

/** Joint data written into the .glb by scripts/rig_*.py (glTF extras -> userData). */
type JointMeta = {
  type: 'rotate' | 'translate' | 'follow' | 'spin' | 'mix' | 'motor' | 'map' | 'odom' | 'belt';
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
};

export type JointLimits = Record<string, { min: number; max: number }>;

export type DriveKeys = { w: boolean; a: boolean; s: boolean; d: boolean; q: boolean; e: boolean };

export type RigInput = {
  targets: Record<string, number>;   // joint (or group) -> value in degrees or metres
  keys: DriveKeys;                    // WASD + QE driving
  drive?: { x: number; y: number; w: number };   // slider driving, -1..1: forward, left, turn left
  resetPose: number;                  // bump to put the robot back at the start
};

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
const START_TARGET: [number, number, number] = [0, 0.14, 0];   // constant, so re-renders don't reset the view

function Robot({
  url, input, pose, onReady,
}: { url: string; input: MutableRefObject<RigInput>; pose: MutableRefObject<Pose>; onReady: (limits: JointLimits) => void }) {
  // Draco decoder bundled with the site (public/draco), so pages don't depend on Google's CDN
  const { scene } = useGLTF(url, `${import.meta.env.BASE_URL}draco/`, true);
  const current = useRef<Record<string, number>>({});
  const velocity = useRef<Record<string, number>>({});
  const mover = useRef<THREE.Group>(null);
  const lastReset = useRef(0);

  // Find every joint node and remember its rest pose
  const { joints, turnRadius } = useMemo(() => {
    const list: Joint[] = [];
    scene.updateMatrixWorld(true);
    scene.traverse((o) => {
      const raw = (o.userData as { joint?: string | JointMeta }).joint;
      if (!raw) return;
      const meta: JointMeta = typeof raw === 'string' ? JSON.parse(raw) : raw;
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
        const size = new THREE.Box3().setFromObject(o).getSize(new THREE.Vector3());
        j.radius = Math.max(size.y / 2, 0.01);
        // positive spin = rolling forward (+X), checked in world space so it holds however
        // the joint itself is oriented: the world axis must point along -Z (glTF: left = -Z)
        const worldAxis = j.axis.clone().applyQuaternion(o.getWorldQuaternion(new THREE.Quaternion()));
        if (worldAxis.z > 0) j.axis.negate();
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
    const centres = wheels.map((j) => new THREE.Box3().setFromObject(j.node).getCenter(new THREE.Vector3()));
    const mid = centres.reduce((a, c) => a.add(c), new THREE.Vector3()).multiplyScalar(1 / Math.max(centres.length, 1));
    const halfLen = Math.max(...centres.map((c) => Math.abs(c.x - mid.x)), 0.05);
    const halfWidth = Math.max(...centres.map((c) => Math.abs(c.z - mid.z)), 0.05);
    return { joints: list, turnRadius: halfLen + halfWidth };
  }, [scene]);

  // Centre the robot on the middle of its wheelbase (what a drivetrain turns about), with its
  // wheels on the floor; robots without wheel joints fall back to the bounding-box centre
  const offset = useMemo(() => {
    scene.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(scene);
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

  useEffect(() => {
    scene.traverse((o) => {
      if ((o as THREE.Mesh).isMesh) {
        o.castShadow = true;
        const mats = (o as THREE.Mesh).material;
        for (const m of Array.isArray(mats) ? mats : [mats]) {
          if (/carbon/i.test(m.name)) applyCarbonTwill(m);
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
    }

    // ---- mechanisms ease toward their slider targets
    // critically damped spring: starts from rest, glides, and settles without overshoot,
    // so every change (a slider or the next demo step) begins and ends smoothly
    const W = 5;
    for (const key of Object.keys(targets)) {
      if (current.current[key] === undefined) {
        current.current[key] = targets[key];   // open at the start pose, no animation from 0
        velocity.current[key] = 0;
        continue;
      }
      const c = current.current[key];
      let v = velocity.current[key] ?? 0;
      v += (W * W * (targets[key] - c) - 2 * W * v) * dt;
      const next = c + v * dt;
      const settled = Math.abs(targets[key] - next) < 1e-5 && Math.abs(v) < 1e-4;
      current.current[key] = settled ? targets[key] : next;
      velocity.current[key] = settled ? 0 : v;
    }

    // ---- driving: W/S forward-back, A/D strafe, Q/E turn (robot frame, +X = front)
    const ramp = 1 - Math.exp(-dt * ACCEL);
    // keys and the drive sliders add up (each capped at full speed)
    const cap = (v: number) => Math.max(-1, Math.min(1, v));
    const wantX = cap(Number(keys.w) - Number(keys.s) + (drive?.x ?? 0)) * MAX_SPEED;
    const wantY = cap(Number(keys.a) - Number(keys.d) + (drive?.y ?? 0)) * MAX_SPEED;   // + = left
    const wantW = cap(Number(keys.q) - Number(keys.e) + (drive?.w ?? 0)) * MAX_TURN;    // + = turn left
    p.vx += (wantX - p.vx) * ramp;
    p.vy += (wantY - p.vy) * ramp;
    p.w += (wantW - p.w) * ramp;
    p.yaw += p.w * dt;
    const cos = Math.cos(p.yaw), sin = Math.sin(p.yaw);
    // robot forward (+X) and left (-Z) in world space after turning by yaw
    p.x += (cos * p.vx - sin * p.vy) * dt;
    p.z += (-sin * p.vx - cos * p.vy) * dt;
    if (mover.current) {
      mover.current.position.set(p.x, 0, p.z);
      mover.current.rotation.y = p.yaw;
      mover.current.updateMatrixWorld();
      twillRobotInverse.value.copy(mover.current.matrixWorld).invert();
    }

    for (const j of joints) {
      const m = j.meta;
      const name = j.node.name;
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
        j.spin += (m.dir ?? 1) * (rim / (m.wheel_radius ?? 0.048)) * (m.rp ?? 0.019) * dt;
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
  });

  return (
    <group ref={mover}>
      <group position={offset}>
        <primitive object={scene} />
      </group>
      <ContactShadows position={[0, 0.001, 0]} opacity={0.55} scale={1.2} blur={2.4} far={0.6} />
    </group>
  );
}

/** Moves the camera with the robot so it stays in view while driving. */
function Follow({ pose }: { pose: MutableRefObject<Pose> }) {
  const controls = useThree((s) => s.controls) as OrbitControlsImpl | null;
  const camera = useThree((s) => s.camera);
  const last = useRef(new THREE.Vector3());
  useFrame(() => {
    if (!controls) return;
    const now = new THREE.Vector3(pose.current.x, 0, pose.current.z);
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

function Loader() {
  const { progress } = useProgress();
  return (
    <Html center>
      <div className="rig-loading">Loading 3D model… {Math.round(progress)}%</div>
    </Html>
  );
}

function RobotRig({
  url, input, onReady,
}: { url: string; input: MutableRefObject<RigInput>; onReady: (limits: JointLimits) => void }) {
  const pose = useRef<Pose>({ x: 0, z: 0, yaw: 0, vx: 0, vy: 0, w: 0 });
  return (
    <Canvas
      shadows
      dpr={[1, 2]}
      camera={{ fov: 32, position: [0.78, 0.5, 0.98], near: 0.01, far: 40 }}
      gl={{ antialias: true, toneMapping: THREE.NeutralToneMapping, toneMappingExposure: 0.85 }}
    >
      <ambientLight intensity={0.35} />
      <directionalLight position={[2, 3, 1.5]} intensity={1.1} />
      <Environment preset="studio" environmentIntensity={0.65} />
      <Grid
        infiniteGrid
        cellSize={0.05}
        sectionSize={0.5}
        cellThickness={0.6}
        sectionThickness={1.1}
        cellColor="#3a5a6e"
        sectionColor="#5fd3c3"
        fadeDistance={6}
        fadeStrength={1.5}
      />
      <Suspense fallback={<Loader />}>
        <Robot url={url} input={input} pose={pose} onReady={onReady} />
      </Suspense>
      <OrbitControls
        makeDefault
        target={START_TARGET}
        enableDamping
        minDistance={0.35}
        maxDistance={3}
        maxPolarAngle={Math.PI / 2 - 0.05}
      />
      <Follow pose={pose} />
    </Canvas>
  );
}

// The page re-renders on every keypress; the 3D view doesn't need to.
export default memo(RobotRig);
