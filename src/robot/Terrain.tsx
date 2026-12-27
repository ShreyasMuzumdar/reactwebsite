import { useMemo, useRef, type MutableRefObject } from 'react';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import { mergeVertices } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { SEED, SIZE, groundHeight, mulberry32, rocks, smooth, valueNoise } from './terrainField';

/** Four lumpy rock shapes (unit size), shaded flat so their faces read like broken stone. */
function rockGeometries() {
  const out: THREE.BufferGeometry[] = [];
  for (let k = 0; k < 4; k++) {
    let g: THREE.BufferGeometry = new THREE.IcosahedronGeometry(1, 1);
    g.deleteAttribute('normal'); g.deleteAttribute('uv');
    g = mergeVertices(g);
    const p = g.attributes.position as THREE.BufferAttribute;
    const rnd = mulberry32(SEED + 101 * (k + 1));
    for (let i = 0; i < p.count; i++) {
      const f = 0.82 + rnd() * 0.3;
      p.setXYZ(i, p.getX(i) * f, p.getY(i) * f, p.getZ(i) * f);
    }
    g = g.toNonIndexed();
    g.computeVertexNormals();
    out.push(g);
  }
  return out;
}

/** The ground, the rocks, and a sun that follows the robot so it always casts a shadow on them. */
export default function Terrain({ follow }: { follow: MutableRefObject<{ x: number; z: number }> }) {
  const ground = useMemo(() => {
    const seg = 300;
    const g = new THREE.PlaneGeometry(SIZE, SIZE, seg, seg).rotateX(-Math.PI / 2);
    const p = g.attributes.position as THREE.BufferAttribute;
    const col = new Float32Array(p.count * 3);
    const soil = new THREE.Color('#9a6b4a'), dust = new THREE.Color('#b98d63'), dark = new THREE.Color('#6e4a33');
    const c = new THREE.Color();
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i), z = p.getZ(i);
      p.setY(i, groundHeight(x, z));
      const n1 = valueNoise(x / 1.7 + 40, z / 1.7 + 40), n2 = valueNoise(x / 0.25, z / 0.25);
      c.copy(soil).lerp(dust, smooth(n1)).lerp(dark, 0.35 * n2);
      col.set([c.r, c.g, c.b], i * 3);
    }
    g.setAttribute('color', new THREE.BufferAttribute(col, 3));
    g.computeVertexNormals();
    return g;
  }, []);

  const rockMeshes = useMemo(() => {
    const geos = rockGeometries();
    const mat = new THREE.MeshStandardMaterial({ roughness: 0.92, metalness: 0, flatShading: true });
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), c = new THREE.Color();
    const light = new THREE.Color('#8f7e70'), dark = new THREE.Color('#5a4a40');
    return geos.map((g, v) => {
      const mine = rocks.filter((r) => r.variant === v);
      const im = new THREE.InstancedMesh(g, mat, mine.length);
      mine.forEach((r, i) => {
        q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), -Math.atan2(r.s, r.c));
        m.compose(new THREE.Vector3(r.x, r.base, r.z), q, new THREE.Vector3(r.rx, r.h, r.rz));
        im.setMatrixAt(i, m);
        im.setColorAt(i, c.copy(dark).lerp(light, r.tint));
      });
      im.castShadow = true;
      im.receiveShadow = true;
      return im;
    });
  }, []);

  const sun = useRef<THREE.DirectionalLight>(null);
  const target = useMemo(() => new THREE.Object3D(), []);
  useFrame(() => {
    if (!sun.current) return;
    const { x, z } = follow.current;
    const y = groundHeight(x, z);
    sun.current.position.set(x + 2.2, y + 4.5, z + 1.6);
    target.position.set(x, y, z);
    target.updateMatrixWorld();
  });

  return (
    <group>
      <mesh geometry={ground} receiveShadow>
        <meshStandardMaterial vertexColors roughness={0.97} metalness={0} />
      </mesh>
      {rockMeshes.map((im, i) => <primitive key={i} object={im} />)}
      <primitive object={target} />
      <directionalLight
        ref={sun}
        target={target}
        intensity={1.25}
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-camera-left={-3}
        shadow-camera-right={3}
        shadow-camera-top={3}
        shadow-camera-bottom={-3}
        shadow-camera-near={0.5}
        shadow-camera-far={12}
        shadow-bias={-0.0004}
        shadow-normalBias={0.02}
      />
    </group>
  );
}
