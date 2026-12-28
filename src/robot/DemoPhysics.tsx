import { useMemo, useRef, useState, type MutableRefObject } from 'react';
import { useFrame } from '@react-three/fiber';
import { useGLTF } from '@react-three/drei';
import { CuboidCollider, CylinderCollider, Physics, RigidBody, TrimeshCollider, BallCollider, ConvexHullCollider, useBeforePhysicsStep, type RapierRigidBody } from '@react-three/rapier';
import * as THREE from 'three';
import type { RigInput } from './RobotRig';
import type { DemoPiece } from './robots';

/** All the triangles of an object's meshes, in that object's own frame (for a collider that moves with it).
 *  ownOnly: leave out other moving parts below it (child joints get their own solid). */
function trianglesOf(owner: THREE.Object3D, ownOnly = false): [Float32Array, Uint32Array] {
  owner.updateWorldMatrix(true, true);
  const toOwner = owner.matrixWorld.clone().invert();
  const pos: number[] = [];
  const idx: number[] = [];
  const v = new THREE.Vector3();
  const m = new THREE.Matrix4();
  const visit = (o: THREE.Object3D) => {
    if (ownOnly && o !== owner && o.name.startsWith('joint_')) return;
    o.children.forEach(visit);
    const mesh = o as THREE.Mesh;
    if (!mesh.isMesh) return;
    const g = mesh.geometry as THREE.BufferGeometry;
    const p = g.getAttribute('position');
    if (!p) return;
    m.multiplyMatrices(toOwner, mesh.matrixWorld);
    const base = pos.length / 3;
    for (let i = 0; i < p.count; i++) {
      v.fromBufferAttribute(p, i).applyMatrix4(m);
      pos.push(v.x, v.y, v.z);
    }
    if (g.index) for (let i = 0; i < g.index.count; i++) idx.push(base + g.index.getX(i));
    else for (let i = 0; i < p.count; i++) idx.push(base + i);
  };
  visit(owner);
  return [new Float32Array(pos), new Uint32Array(idx)];
}

const STEP = 1 / 240;       // physics step (s)
const HALF_BOX = 0.0254;    // freight box: 2 in cube
const BALL_R = 0.0349;      // cargo: 2.75 in ball
const HEX_R = 0.0381;       // pixel: hexagon 3 in across its corners
const HEX_H = 0.0127;       // pixel: 0.5 in thick
// POWERPLAY cone: 4 in across its base, 5 in tall, hollow (it drops over a 1 in junction pole); 4 mm walls
const CONE_R0 = 0.0508, CONE_R1 = 0.0215, CONE_H = 0.127, CONE_T = 0.004;
// INTO THE DEEP sample: 3.5 x 1.5 x 1.5 in, standing on end (half extents)
const SAMPLE_HALF: [number, number, number] = [0.01905, 0.04445, 0.01905];
const CONE_WEDGES = Array.from({ length: 16 }, (_, k) => {
  const pts: number[] = [];
  for (const a of [(k * Math.PI) / 8, ((k + 1) * Math.PI) / 8])
    for (const [r, y] of [[CONE_R0, -CONE_H / 2], [CONE_R1, CONE_H / 2], [CONE_R0 - CONE_T, -CONE_H / 2], [CONE_R1 - CONE_T, CONE_H / 2]])
      pts.push(r * Math.cos(a), y, r * Math.sin(a));
  return new Float32Array(pts);
});
const CONE_PROFILE = [[CONE_R0 - CONE_T, -CONE_H / 2], [CONE_R0, -CONE_H / 2], [CONE_R1, CONE_H / 2], [CONE_R1 - CONE_T, CONE_H / 2]].map(([r, y]) => new THREE.Vector2(r, y));
// the pixel's corners (a hexagonal prism, lying flat) for its convex collider
const HEX_POINTS = new Float32Array([0, 1].flatMap((s) => Array.from({ length: 6 }, (_, k) => [HEX_R * Math.cos((k * Math.PI) / 3 + Math.PI / 6), (s - 0.5) * HEX_H, HEX_R * Math.sin((k * Math.PI) / 3 + Math.PI / 6)]).flat()));

/**
 * A demo with real physics (Rapier). The floor and the field element (e.g. the shipping hub, its real CAD
 * triangles) are fixed; the part that carries a game piece (e.g. the deposit box) is a moving solid that follows
 * the robot's joints every frame; the piece is guided in through the intake, then left to the physics.
 * Everything is placed where the robot is when the demo starts.
 */
export default function DemoPhysics({ input, rootRef }: { input: MutableRefObject<RigInput>; rootRef: MutableRefObject<THREE.Object3D | null> }) {
  const cfg = input.current.scene!.cfg;
  return (
    <Physics gravity={[0, -9.81, 0]} timeStep={STEP}>
      <DemoWorld input={input} rootRef={rootRef} pieces={cfg.pieces} />
    </Physics>
  );
}

/** A field element from the official field CAD (e.g. the shipping hub, the backdrop): fixed, its exact triangles. */
function FieldModel({ url, bodyRef, viewRef }: { url: string; bodyRef: MutableRefObject<RapierRigidBody | null>; viewRef: MutableRefObject<THREE.Group | null> }) {
  const { scene: field } = useGLTF(`${import.meta.env.BASE_URL}${url}`, `${import.meta.env.BASE_URL}draco/`, true);
  const tris = useMemo(() => {
    // CAD surfaces can be thin, open shells: draw both sides so none of them vanish from any angle
    field.traverse((o) => {
      const mesh = o as THREE.Mesh;
      if (!mesh.isMesh) return;
      (Array.isArray(mesh.material) ? mesh.material : [mesh.material]).forEach((m) => { m.side = THREE.DoubleSide; });
    });
    return trianglesOf(field);
  }, [field]);
  return (
    <RigidBody ref={bodyRef} type="fixed" colliders={false} position={[0, -10, 0]}>
      <TrimeshCollider args={tris} friction={0.7} restitution={0} />
      <group ref={viewRef} visible={false}>
        <primitive object={field} />
      </group>
    </RigidBody>
  );
}

/** A junction built from the game manual (POWERPLAY has no field CAD): a pole on a base, with a yellow cap. */
function JunctionModel({ j, bodyRef, viewRef }: {
  j: { height: number; poleRadius: number; base: [number, number, number]; color?: string };
  bodyRef: MutableRefObject<RapierRigidBody | null>; viewRef: MutableRefObject<THREE.Group | null>;
}) {
  const [bw, bh, bd] = j.base;
  const poleLen = j.height - bh;
  return (
    <RigidBody ref={bodyRef} type="fixed" colliders={false} position={[0, -10, 0]}>
      <CuboidCollider args={[bw / 2, bh / 2, bd / 2]} position={[0, bh / 2, 0]} friction={0.7} />
      <CylinderCollider args={[poleLen / 2, j.poleRadius]} position={[0, bh + poleLen / 2, 0]} friction={0} />
      <group ref={viewRef} visible={false}>
        <mesh position={[0, bh / 2, 0]} castShadow receiveShadow>
          <boxGeometry args={[bw, bh, bd]} />
          <meshStandardMaterial color="#2b2b2b" roughness={0.8} />
        </mesh>
        <mesh position={[0, bh + poleLen / 2, 0]} castShadow>
          <cylinderGeometry args={[j.poleRadius, j.poleRadius, poleLen, 24]} />
          <meshStandardMaterial color={j.color ?? '#f2c21b'} roughness={0.5} />
        </mesh>
        <mesh position={[0, j.height + 0.004, 0]}>
          <cylinderGeometry args={[j.poleRadius * 1.05, j.poleRadius * 1.05, 0.008, 24]} />
          <meshStandardMaterial color="#202020" roughness={0.6} />
        </mesh>
      </group>
    </RigidBody>
  );
}
function DemoWorld({ input, rootRef, pieces }: { input: MutableRefObject<RigInput>; rootRef: MutableRefObject<THREE.Object3D | null>; pieces: DemoPiece[] }) {
  const cfg = input.current.scene!.cfg;
  const fieldBody = useRef<RapierRigidBody>(null);
  const floorBody = useRef<RapierRigidBody>(null);
  const fieldView = useRef<THREE.Group>(null);
  const solidBodies = useRef<Record<string, RapierRigidBody | null>>({});
  // each solid's pose at the previous frame and this one; every physics step in between gets its own point
  // on the way, so a slow frame never makes a part jump (and knock a piece through a thin wall)
  const poses = useRef<Record<string, { p0: THREE.Vector3; q0: THREE.Quaternion; p1: THREE.Vector3; q1: THREE.Quaternion }>>({});
  const frameSpan = useRef({ dt: 1 / 60, steps: 0 });
  const pieceBodies = useRef<Record<string, RapierRigidBody | null>>({});
  const pieceViews = useRef<Record<string, THREE.Group | null>>({});
  const placedKey = useRef(-1);
  const placed = useRef(new THREE.Matrix4());        // the robot's frame at its start,
  const atPick = useRef(new THREE.Matrix4());        // where it picks the piece up,
  const atScore = useRef(new THREE.Matrix4());       // and where it scores
  const opacity = useRef({ piece: 0, field: 0 });
  const stackViews = useRef<Record<string, THREE.Group | null>>({});
  const ghosts = useRef<Record<string, THREE.Mesh | null>>({});
  const dynamic = useRef<Record<string, boolean>>({});
  const aimed = useRef<Record<string, boolean>>({});
  const aimTmp = useMemo(() => ({ local: new THREE.Vector3(), target: new THREE.Vector3(), inv: new THREE.Matrix4(), m: new THREE.Matrix4(), q: new THREE.Quaternion(), q2: new THREE.Quaternion() }), []);
  const t = useMemo(() => ({ p: new THREE.Vector3(), q: new THREE.Quaternion(), q2: new THREE.Quaternion(), s: new THREE.Vector3(), m: new THREE.Matrix4(), rootInv: new THREE.Matrix4() }), []);

  // a piece's resting orientation in its carrier (e.g. a pixel lying along the depositor)
  const restOf = (p: DemoPiece) => new THREE.Quaternion().setFromEuler(new THREE.Euler(...((p.tilt ?? [0, 0, 0]).map((d) => THREE.MathUtils.degToRad(d)) as [number, number, number])));
  // the moving solids (each part's own triangles, in its own frame) and where each piece is handed over
  const solids = useRef<Record<string, { node: THREE.Object3D; tris: [Float32Array, Uint32Array] }>>({});
  const holds = useRef<Record<string, { node: THREE.Object3D; holdInNode: THREE.Matrix4; q0: THREE.Quaternion }>>({});
  const released = useRef<Record<string, boolean>>({});
  const blend = useRef<Record<string, { phase: string; from: THREE.Vector3; q: THREE.Quaternion; t0: number }>>({});
  const armed = useRef<Record<string, boolean>>({});
  const lastHeld = useRef<Record<string, { p: THREE.Vector3; t: number }>>({});
  const findNode = (name: string) => {
    const root = rootRef.current;
    return root ? root.getObjectByName(THREE.PropertyBinding.sanitizeNodeName(name)) ?? root.getObjectByName(name) ?? null : null;
  };
  const prepare = () => {
    const root = rootRef.current;
    if (!root) return false;
    root.updateWorldMatrix(true, true);
    t.rootInv.copy(root.matrixWorld).invert();
    for (const name of cfg.solids) {
      if (solids.current[name]) continue;
      const node = findNode(name);
      if (!node) return false;
      solids.current[name] = { node, tris: trianglesOf(node, true) };
    }
    for (const p of pieces) {
      if (holds.current[p.id]) continue;
      const node = findNode(p.hold.node);
      if (!node) return false;
      const inRoot = t.m.multiplyMatrices(t.rootInv, node.matrixWorld).clone();
      holds.current[p.id] = { node, holdInNode: inRoot.clone().invert(), q0: new THREE.Quaternion().setFromRotationMatrix(inRoot) };
    }
    for (const p of pieces) {
      for (const [name, cr] of Object.entries(p.carriers ?? {})) {
        const key = `${p.id}:${name}`;
        if (holds.current[key]) continue;
        const node = findNode(cr.node);
        if (!node) return false;
        const inRoot = t.m.multiplyMatrices(t.rootInv, node.matrixWorld).clone();
        holds.current[key] = { node, holdInNode: inRoot.clone().invert(), q0: new THREE.Quaternion().setFromRotationMatrix(inRoot) };
      }
    }
    return true;
  };
  // the solids' colliders need the robot loaded: render them once everything is found
  const [carriersReady, setCarriersReady] = useState(false);

  useBeforePhysicsStep(() => {
    const f = frameSpan.current;
    f.steps += 1;
    const a = Math.min(1, (f.steps * STEP) / f.dt);
    for (const name of cfg.solids) {
      const ps = poses.current[name];
      const b = solidBodies.current[name];
      if (!ps || !b) continue;
      b.setNextKinematicTranslation(t.p.lerpVectors(ps.p0, ps.p1, a));
      b.setNextKinematicRotation(t.q.slerpQuaternions(ps.q0, ps.q1, a));
    }
    // always score: the step a piece has left the robot and is falling, set its sideways speed (once) so that
    // its fall under gravity ends on the target; checked every step, so the frame rate doesn't matter
    const aim = cfg.aim;
    if (!aim) return;
    for (const p of pieces) {
      const b = pieceBodies.current[p.id];
      if (!b || !dynamic.current[p.id] || aimed.current[p.id]) continue;
      const tr = b.translation();
      const lv = b.linvel();
      const local = aimTmp.local.set(tr.x, tr.y, tr.z).applyMatrix4(aimTmp.inv.copy(atScore.current).invert());
      if (local.getComponent(aim.axis) <= aim.beyond || lv.y >= 0) continue;
      const T = aimTmp.target.set(...aim.target).applyMatrix4(atScore.current);
      const disc = lv.y * lv.y + 2 * 9.81 * (tr.y - T.y);
      if (disc > 0 && tr.y > T.y) {
        const time = (lv.y + Math.sqrt(disc)) / 9.81;            // until it's down at the target's height
        b.setLinvel({ x: (T.x - tr.x) / time, y: lv.y, z: (T.z - tr.z) / time }, true);
        b.setAngvel({ x: 0, y: 0, z: 0 }, true);
      }
      aimed.current[p.id] = true;
    }
  });

  useFrame((_, delta) => {
    const sc = input.current.scene;
    const root = rootRef.current;
    if (!sc || !root) return;
    if (!carriersReady) {
      if (input.current.arrived && prepare()) setCarriersReady(true);      // seats are measured with the robot at rest
      return;
    }
    input.current.sceneReady = true;      // the field model is loaded (this runs inside its Suspense) and the solids are known
    root.updateWorldMatrix(true, true);
    if (fieldView.current) fieldView.current.visible = sc.visible;
    for (const p of pieces) { const v = pieceViews.current[p.id]; if (v) v.visible = sc.visible; }
    // the moving solids follow the robot's joints: record this frame's pose; the steps in between interpolate
    frameSpan.current = { dt: Math.max(delta, 1e-4), steps: 0 };
    for (const name of cfg.solids) {
      const c = solids.current[name];
      if (!c) continue;
      c.node.matrixWorld.decompose(t.p, t.q, t.s);
      const ps = poses.current[name];
      if (!ps) poses.current[name] = { p0: t.p.clone(), q0: t.q.clone(), p1: t.p.clone(), q1: t.q.clone() };
      else { ps.p0.copy(ps.p1); ps.q0.copy(ps.q1); ps.p1.copy(t.p); ps.q1.copy(t.q); }
    }
    for (const g of Object.values(stackViews.current)) if (g) g.visible = sc.visible;
    if (!sc.visible) { opacity.current = { piece: 0, field: 0 }; return; }
    // the field element fades in once; each piece fades in when a loop starts and out when it ends
    const op = opacity.current, k = Math.min(delta, 0.05) / 0.5;
    if (placedKey.current !== sc.key) op.piece = 0;
    op.field = Math.min(1, op.field + k);
    op.piece = Math.max(0, Math.min(1, op.piece + (sc.fade ? -k : k)));
    const see = (g: THREE.Object3D | null, o: number) => g?.traverse((x) => {
      const mesh = x as THREE.Mesh;
      if (!mesh.isMesh) return;
      for (const m of Array.isArray(mesh.material) ? mesh.material : [mesh.material]) {
        m.userData.full ??= { opacity: m.opacity, transparent: m.transparent };
        if (m.transparent !== (o < 1 || m.userData.full.transparent)) { m.transparent = o < 1 || m.userData.full.transparent; m.needsUpdate = true; }
        m.opacity = m.userData.full.opacity * o;
      }
    });
    see(fieldView.current, op.field);
    for (const g of Object.values(stackViews.current)) see(g, op.field);
    for (const p of pieces) see(pieceViews.current[p.id], op.piece);
    // a new demo: place the floor, the field element and the pieces where the robot is now
    if (placedKey.current !== sc.key) {
      placedKey.current = sc.key;
      placed.current.copy(root.matrixWorld);
      const from = ([x, z, yaw]: [number, number, number]) => new THREE.Matrix4().makeTranslation(x, 0, z)
        .multiply(new THREE.Matrix4().makeRotationY(THREE.MathUtils.degToRad(yaw))).multiply(placed.current);
      atPick.current.copy(from(cfg.pick ?? [0, 0, 0]));
      atScore.current.copy(from(cfg.score ?? [0, 0, 0]));
      t.p.set(0, cfg.floor, 0).applyMatrix4(placed.current);
      floorBody.current?.setTranslation({ x: t.p.x, y: t.p.y - 0.05, z: t.p.z }, true);
      const fAt = cfg.field?.at ?? cfg.junction?.at ?? [0, -10, 0];
      t.m.copy(atScore.current).multiply(new THREE.Matrix4().makeTranslation(...fAt))
        .multiply(new THREE.Matrix4().makeRotationY(THREE.MathUtils.degToRad(cfg.field?.yaw ?? 0)));
      t.m.decompose(t.p, t.q, t.s);
      fieldBody.current?.setTranslation(t.p, true);
      fieldBody.current?.setRotation(t.q, true);
      for (const p of pieces) {
        const b = pieceBodies.current[p.id];
        if (!b) continue;
        b.setBodyType(2, true);                // kinematic (position based) until it's handed to the physics
        t.p.set(...p.start).applyMatrix4(atPick.current);
        b.setTranslation(t.p, true);          // straight to its start (no travelling there through the floor)
        b.setLinvel({ x: 0, y: 0, z: 0 }, true);
        b.setAngvel({ x: 0, y: 0, z: 0 }, true);
        pieceViews.current[p.id]?.position.copy(t.p);
        stackViews.current[p.id]?.position.copy(t.p);
        dynamic.current[p.id] = false;
        aimed.current[p.id] = false;
        released.current[p.id] = false;
        delete blend.current[p.id];
        armed.current[p.id] = false;
        delete lastHeld.current[p.id];
      }
    }
    const now = performance.now();
    // move a carried piece: its body for the physics, and its picture exactly where the robot has it this frame (the
    // physics ticks slightly out of step with the robot, which would show as a shimmer)
    const carryTo = (id: string, b: RapierRigidBody, at: THREE.Vector3, q: THREE.Quaternion) => {
      b.setNextKinematicTranslation(at);
      b.setNextKinematicRotation(q);
      pieceViews.current[id]?.position.copy(at);
      pieceViews.current[id]?.quaternion.copy(q);
    };
    for (const p of pieces) {
      const b = pieceBodies.current[p.id];
      const c = holds.current[p.id];
      if (!b || !c) continue;
      const st = sc.phases[p.id];
      const phase = st?.phase ?? 'floor';
      const ghost = ghosts.current[p.id];
      if (ghost) ghost.visible = phase !== 'floor' && !released.current[p.id];
      // the point where the carrier holds it now (follows the joints exactly) and how far the carrier has turned
      const held = new THREE.Vector3(...p.hold.at).applyMatrix4(c.holdInNode).applyMatrix4(c.node.matrixWorld);
      // a change of phase while carried blends smoothly from where it was to its new carrier (e.g. claw -> depositor)
      if (!blend.current[p.id] || blend.current[p.id].phase !== phase) {
        const v = pieceViews.current[p.id];
        blend.current[p.id] = { phase, from: v?.position.clone() ?? new THREE.Vector3(), q: v?.quaternion.clone() ?? new THREE.Quaternion(), t0: now };
      }
      const turnTo = (to: THREE.Quaternion) => {
        const k = Math.min(1, (now - blend.current[p.id].t0) / 600);
        return blend.current[p.id].q.clone().slerp(to, k * k * (3 - 2 * k));
      };
      const blendTo = (to: THREE.Vector3) => {
        const k = Math.min(1, (now - blend.current[p.id].t0) / 600);      // a gentle hand-over between carriers
        return blend.current[p.id].from.clone().lerp(to, k * k * (3 - 2 * k));
      };
      if (phase.startsWith('carry:')) {
        const name = phase.slice(6);
        const cc = holds.current[`${p.id}:${name}`];
        const cr = p.carriers?.[name];
        if (!cc || !cr) continue;
        const pt = new THREE.Vector3(...cr.at).applyMatrix4(cc.holdInNode).applyMatrix4(cc.node.matrixWorld);
        carryTo(p.id, b, blendTo(pt), turnTo(t.q2.setFromRotationMatrix(t.m.extractRotation(cc.node.matrixWorld)).multiply(new THREE.Quaternion().copy(cc.q0).invert()).multiply(restOf({ ...p, tilt: cr.tilt ?? p.tilt }))));
        continue;
      }
      if (phase === 'physics') {
        if (released.current[p.id]) {                       // in full physics: hands off, just draw it
          const tr = b.translation(), r = b.rotation(), v = pieceViews.current[p.id];
          v?.position.set(tr.x, tr.y, tr.z);
          v?.quaternion.set(r.x, r.y, r.z, r.w);
          continue;
        }
        t.rootInv.copy(root.matrixWorld).invert();
        t.q.setFromRotationMatrix(t.m.multiplyMatrices(t.rootInv, c.node.matrixWorld)).multiply(new THREE.Quaternion().copy(c.q0).invert());
        const deg = THREE.MathUtils.radToDeg(2 * Math.acos(Math.min(1, Math.abs(t.q.w))));
        const prev = lastHeld.current[p.id];
        // let go when the carrier has turned far enough, or when its release control comes on (e.g. wheels out)
        const rel = cfg.release;
        if (rel.control && (input.current.targets[rel.control] ?? 0) > (rel.above ?? 0.5)) armed.current[p.id] = true;
        const there = !rel.at || held.clone().applyMatrix4(t.m.copy(root.matrixWorld).invert()).getComponent(rel.at.axis) > rel.at.beyond;
        const go = (rel.control ? armed.current[p.id] : deg >= (rel.deg ?? 180)) && there && (!rel.still || !!input.current.arrived) && now - blend.current[p.id].t0 >= 600;      // not halfway through a hand-over
        if (go) {
          // let go: the carrier's own motion at this moment, plus a slide out of its opening; then it's physics
          const v = cfg.release.inherit !== false && prev && now > prev.t ? held.clone().sub(prev.p).divideScalar((now - prev.t) / 1000) : new THREE.Vector3();
          const push = new THREE.Vector3(...cfg.release.push);
          if (cfg.release.pushFrame === 'carrier') push.applyQuaternion(t.q);      // in the carrier's own (turned) frame
          v.add(push.applyQuaternion(new THREE.Quaternion().setFromRotationMatrix(t.m.extractRotation(root.matrixWorld))));
          b.setTranslation(held, true);
          b.setBodyType(0, true);
          b.setLinvel({ x: v.x, y: v.y, z: v.z }, true);
          b.setAngvel({ x: 0, y: 0, z: 0 }, true);           // any tumbling comes from what it hits
          dynamic.current[p.id] = true;
          released.current[p.id] = true;
          continue;
        }
        // riding in the carrier: exactly where it holds it (blending in after a hand-over), turned with it
        // square to the robot at rest, turned by however much the carrier has turned since: node now x (node at rest)^-1
        carryTo(p.id, b, blendTo(held), turnTo(t.q2.setFromRotationMatrix(t.m.extractRotation(c.node.matrixWorld)).multiply(new THREE.Quaternion().copy(c.q0).invert()).multiply(restOf(p))));
        lastHeld.current[p.id] = { p: held.clone(), t: now };
        continue;
      }
      const start = new THREE.Vector3(...p.start).applyMatrix4(atPick.current);
      let target = start;
      let tiltBlend = 0;
      if (phase === 'intake') {
        const u = Math.min(1, Math.max(0, (now - st.t0) / Math.max(1, st.dur)));
        const e = u * u * u * (u * (u * 6 - 15) + 10);
        const curve = new THREE.CatmullRomCurve3(
          [start, ...p.path.map((w) => new THREE.Vector3(...w).applyMatrix4(root.matrixWorld)), held], false, 'centripetal');
        target = curve.getPointAt(e);
        tiltBlend = e;
      }
      t.q.setFromRotationMatrix(t.m.extractRotation(atPick.current)).multiply(new THREE.Quaternion().slerp(restOf(p), tiltBlend));
      carryTo(p.id, b, target, t.q);
    }
  });

  return (
    <>
      <RigidBody ref={floorBody} type="fixed" colliders={false} position={[0, -10, 0]}>
        <CuboidCollider args={[4, 0.05, 4]} friction={0.8} />
      </RigidBody>
      {cfg.field && <FieldModel url={cfg.field.url} bodyRef={fieldBody} viewRef={fieldView} />}
      {cfg.junction && <JunctionModel j={cfg.junction} bodyRef={fieldBody} viewRef={fieldView} />}
      {carriersReady && cfg.solids.map((name) => (
        <RigidBody key={`solid-${name}`} ref={(b) => { solidBodies.current[name] = b; }} type="kinematicPosition" colliders={false}>
          <TrimeshCollider args={solids.current[name].tris} friction={0.25} />   {/* smooth polycarbonate: freight slides out */}
        </RigidBody>
      ))}
      {pieces.map((p) => (
        <RigidBody
          key={p.id}
          ref={(b) => { pieceBodies.current[p.id] = b; }}
          type="kinematicPosition"
          colliders={false}
          ccd
          position={[0, -10, 0]}
        >
          {p.shape === 'ball'
            ? <BallCollider args={[BALL_R]} mass={p.mass} friction={0.5} restitution={0.2} />
            : p.shape === 'sample'
              ? <CuboidCollider args={SAMPLE_HALF} mass={p.mass} friction={0.5} restitution={0.05} />
            : p.shape === 'cone'
              ? CONE_WEDGES.map((w, i) => <ConvexHullCollider key={i} args={[w]} mass={p.mass / CONE_WEDGES.length} friction={0.12} restitution={0.02} />)
            : p.shape === 'hex'
              ? <ConvexHullCollider args={[HEX_POINTS]} mass={p.mass} friction={0.5} restitution={0.02} />
              : <CuboidCollider args={[HALF_BOX, HALF_BOX, HALF_BOX]} mass={p.mass} friction={0.4} restitution={0.02} />}
        </RigidBody>
      ))}
      {pieces.map((p) => p.stack && (
        <group key={`stack-${p.id}`} ref={(g) => { stackViews.current[p.id] = g; }} visible={false}>
          {Array.from({ length: p.stack.count }, (_, i) => (
            <mesh key={i} position={[0, -(i + 1) * p.stack!.pitch, 0]} castShadow>
              <latheGeometry args={[CONE_PROFILE, 32]} />
              <meshStandardMaterial color={p.color} roughness={0.7} side={THREE.DoubleSide} />
            </mesh>
          ))}
        </group>
      ))}
      {pieces.map((p) => (
        <group key={p.id} ref={(g) => { pieceViews.current[p.id] = g; }} visible={false}>
          <mesh castShadow>
            {p.shape === 'ball' ? <sphereGeometry args={[BALL_R, 24, 16]} />
              : p.shape === 'sample' ? <boxGeometry args={[SAMPLE_HALF[0] * 2, SAMPLE_HALF[1] * 2, SAMPLE_HALF[2] * 2]} />
              : p.shape === 'cone' ? <latheGeometry args={[CONE_PROFILE, 32]} />
              : p.shape === 'hex' ? <cylinderGeometry args={[HEX_R, HEX_R, HEX_H, 6, 1, false, Math.PI / 3]} />
              : <boxGeometry args={[HALF_BOX * 2, HALF_BOX * 2, HALF_BOX * 2]} />}
            <meshStandardMaterial color={p.color ?? (p.shape === 'ball' || p.shape === 'hex' ? '#f2f2f2' : '#d9862f')} roughness={0.7} side={p.shape === 'cone' ? THREE.DoubleSide : THREE.FrontSide} />
          </mesh>
          {p.ghost && (
            <mesh ref={(g) => { ghosts.current[p.id] = g; }} renderOrder={10}>
            {p.shape === 'ball' ? <sphereGeometry args={[BALL_R, 24, 16]} />
              : p.shape === 'sample' ? <boxGeometry args={[SAMPLE_HALF[0] * 2, SAMPLE_HALF[1] * 2, SAMPLE_HALF[2] * 2]} />
              : p.shape === 'cone' ? <latheGeometry args={[CONE_PROFILE, 32]} />
              : p.shape === 'hex' ? <cylinderGeometry args={[HEX_R, HEX_R, HEX_H, 6, 1, false, Math.PI / 3]} />
              : <boxGeometry args={[HALF_BOX * 2, HALF_BOX * 2, HALF_BOX * 2]} />}
              <meshBasicMaterial color={p.color} transparent opacity={0.8} depthTest={false} depthWrite={false} />
            </mesh>
          )}
        </group>
      ))}
    </>
  );
}
