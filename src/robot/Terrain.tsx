import { useEffect, useMemo, useRef, type MutableRefObject } from 'react';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import { mergeVertices, toCreasedNormals } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { SEED, groundHeight, mulberry32, rocks, valueNoise } from './terrainField';

/**
 * Sahara dunes in the late afternoon: wind-shaped sand, a low golden sun with long shadows, a hazy pale blue sky, and rocks whose sandstone, dark varnish and drifted sand are splatted
 * together. The shapes come from terrainField.ts; everything here is drawn from code, with no image files.
 */

// the sun: low, off to one side, so the crests and rocks are raked with light
const SUN_UP = 0.31;                                                         // rise per metre of horizontal distance (17 deg)
const SUN_H: [number, number] = [-0.515, 0.857];                              // horizontal direction toward the sun (x, z)
const SUN = new THREE.Vector3(SUN_H[0], SUN_UP, SUN_H[1]).normalize();
const HAZE = '#dfc9a6';

const NEAR = 48;                                                             // finely meshed square round the start, m
const FAR = 420;                                                             // how far the dunes go before the haze takes them

const NOISE = /* glsl */ `
  float tHash(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
  float tNoise(vec2 p) {
    vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(tHash(i), tHash(i + vec2(1, 0)), f.x), mix(tHash(i + vec2(0, 1)), tHash(i + vec2(1, 1)), f.x), f.y);
  }`;

/** World position for the sand and splatting shaders. */
function withWorld(shader: { vertexShader: string }, extra = '', extraMain = '') {
  shader.vertexShader = shader.vertexShader
    .replace('#include <common>', `#include <common>\nvarying vec3 vTW;\n${extra}`)
    .replace('#include <project_vertex>', `#include <project_vertex>
      vec4 tw = vec4(transformed, 1.0);
      #ifdef USE_INSTANCING
        tw = instanceMatrix * tw;
      #endif
      vTW = (modelMatrix * tw).xyz;
      ${extraMain}`);
}

// ------------------------------------------------------------------------------------------------ sand

/** How much sun reaches a point past the dunes around it (1 = lit, 0 = in a dune's shadow), with a soft edge. */
function sunlight(x: number, y: number, z: number) {
  let hidden = -1e9;
  for (let d = 1.5; d < 90; d *= 1.28) {
    hidden = Math.max(hidden, (groundHeight(x + SUN_H[0] * d, z + SUN_H[1] * d) - y - d * SUN_UP) / (0.25 + d * 0.03));
  }
  return Math.min(1, Math.max(0, 0.5 - hidden * 0.9));
}

/** Drapes a flat grid (rows of `cols` points) over the dunes, with exact normals and the dunes' shadows on each other.
 *  Shadows are worked out at every `skip`-th point and blended between; `wrap` joins each row's end to its start. */
function drape(g: THREE.BufferGeometry, cols: number, skip: number, wrap: boolean, drop?: (x: number, z: number) => number) {
  const p = g.attributes.position as THREE.BufferAttribute;
  const nor = new Float32Array(p.count * 3), lit = new Float32Array(p.count), e = 0.12;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), z = p.getZ(i), y = groundHeight(x, z);
    const nx = (groundHeight(x - e, z) - groundHeight(x + e, z)) / (2 * e), nz = (groundHeight(x, z - e) - groundHeight(x, z + e)) / (2 * e);
    const l = Math.hypot(nx, 1, nz);
    nor.set([nx / l, 1 / l, nz / l], i * 3);
    p.setY(i, y - (drop ? drop(x, z) : 0));
  }
  const rows = p.count / cols, at = new Map<number, number>();
  const sample = (r: number, c: number) => {
    const i = Math.min(r, rows - 1) * cols + (wrap ? c % cols : Math.min(c, cols - 1));
    let v = at.get(i);
    if (v === undefined) at.set(i, v = sunlight(p.getX(i), groundHeight(p.getX(i), p.getZ(i)) + 0.05, p.getZ(i)));
    return v;
  };
  for (let i = 0; i < p.count; i++) {
    const r = Math.floor(i / cols), c = i % cols, r0 = Math.floor(r / skip) * skip, c0 = Math.floor(c / skip) * skip;
    const u = (r - r0) / skip, v = (c - c0) / skip;
    lit[i] = (sample(r0, c0) * (1 - v) + sample(r0, c0 + skip) * v) * (1 - u) + (sample(r0 + skip, c0) * (1 - v) + sample(r0 + skip, c0 + skip) * v) * u;
  }
  g.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
  g.setAttribute('aLit', new THREE.BufferAttribute(lit, 1));
  g.computeBoundingSphere();
  return g;
}

/** Rings out to the haze, each a little wider than the last; tucked just under the fine square where they overlap. */
function farGeometry() {
  const rings = 210, around = 640, r0 = 17;
  const pos = new Float32Array((rings + 1) * around * 3), idx: number[] = [];
  for (let i = 0; i <= rings; i++) {
    const r = r0 * Math.pow(FAR / r0, i / rings);
    for (let j = 0; j < around; j++) {
      const a = (j / around) * Math.PI * 2;
      pos.set([r * Math.cos(a), 0, r * Math.sin(a)], (i * around + j) * 3);
      if (i < rings) {
        const k = i * around + j, k1 = i * around + ((j + 1) % around);
        idx.push(k, k1, k + around, k1, k1 + around, k + around);
      }
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setIndex(idx);
  return drape(g, around, 2, true, (x, z) => 0.3 * Math.min(1, Math.max(0, NEAR / 2 - 0.2 - Math.max(Math.abs(x), Math.abs(z)))));
}

function sandMaterial() {
  const m = new THREE.MeshStandardMaterial({ color: '#ffffff', roughness: 0.96, metalness: 0 });
  m.onBeforeCompile = (s) => {
    withWorld(s, 'attribute float aLit;\nvarying float vLit;', 'vLit = aLit;');
    s.fragmentShader = s.fragmentShader
      .replace('#include <common>', `#include <common>
        varying vec3 vTW; varying float vLit;
        ${NOISE}
`)
      .replace('#include <map_fragment>', `#include <map_fragment>
        float px = length(fwidth(vTW.xz));                               // metres per pixel: fade the grain before it shimmers
        vec3 sandA = vec3(0.670, 0.430, 0.200), sandB = vec3(0.790, 0.560, 0.310), sandC = vec3(0.540, 0.310, 0.130);
        vec3 sand = mix(sandA, sandB, smoothstep(0.25, 0.8, tNoise(vTW.xz * 0.09) * 0.65 + tNoise(vTW.xz * 0.55) * 0.35));
        sand = mix(sand, sandC, 0.35 * smoothstep(0.55, 0.9, tNoise(vTW.xz * 0.23 + 19.0)));
        sand *= 1.0 + 0.16 * (tHash(floor(vTW.xz * 420.0)) - 0.5) * (1.0 - smoothstep(0.002, 0.007, px));
        diffuseColor.rgb = sand;`)
      .replace('#include <lights_fragment_begin>', `#include <lights_fragment_begin>
        reflectedLight.directDiffuse *= vLit; reflectedLight.directSpecular *= vLit;`)
      .replace('#include <lights_fragment_end>', `#include <lights_fragment_end>
        reflectedLight.indirectDiffuse *= vec3(0.36, 0.29, 0.31);   // deep, warm shade`);
  };
  return m;
}

// ------------------------------------------------------------------------------------------------ rocks

const TABLE = (() => { const r = mulberry32(SEED + 5); return Float32Array.from({ length: 4096 }, r); })();
/** Tileable noise for the rock textures. */
function tile(x: number, y: number, period: number, seed: number) {
  let v = 0, a = 0.5;
  for (let o = 0, n = period; o < 4; o++, n *= 2, a *= 0.5) {
    const fx = x * n, fy = y * n, i = Math.floor(fx), j = Math.floor(fy);
    const s = (t: number) => t * t * (3 - 2 * t), u = s(fx - i), w = s(fy - j);
    const at = (p: number, q: number) => TABLE[((p % n) * 127 + (q % n) * 311 + seed * 977 + o * 1663) & 4095];
    v += a * ((at(i, j) * (1 - u) + at(i + 1, j) * u) * (1 - w) + (at(i, j + 1) * (1 - u) + at(i + 1, j + 1) * u) * w);
  }
  return v / 0.9375;
}

/** One splat layer: colour in rgb, surface height in alpha (used to blend layers and to bump the surface). */
function layer(paint: (x: number, y: number) => [number, number, number, number]) {
  const n = 256, d = new Uint8Array(n * n * 4);
  for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
    const c = paint(i / n, j / n);
    for (let k = 0; k < 4; k++) d[(j * n + i) * 4 + k] = Math.round(255 * Math.min(1, Math.max(0, c[k])));
  }
  const t = new THREE.DataTexture(d, n, n);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.generateMipmaps = true; t.anisotropy = 8;
  t.needsUpdate = true;
  return t;
}

function rockLayers() {
  const crack = (x: number, y: number, s: number) => Math.pow(1 - Math.min(1, Math.abs(tile(x, y, 5, s) - 0.5) * 9), 3);
  return {
    // warm sandstone: soft bands, pits and hairline cracks
    stone: layer((x, y) => {
      const n = tile(x, y, 4, 1), g = tile(x, y, 32, 2), band = 0.5 + 0.5 * Math.sin((y * 9 + n * 1.6) * Math.PI * 2), c = crack(x, y, 3);
      const v = 0.72 + 0.22 * n + 0.1 * band + 0.22 * (g - 0.5) - 0.38 * c;
      return [0.74 * v, 0.55 * v, 0.38 * v, 0.35 * n + 0.2 * band + 0.45 * g - 0.5 * c + 0.1];
    }),
    // desert varnish: dark, slightly purple-brown, blotchy and hard
    varnish: layer((x, y) => {
      const n = tile(x, y, 6, 4), g = tile(x, y, 40, 5), c = crack(x, y, 6);
      const v = 0.6 + 0.5 * n + 0.3 * (g - 0.5) - 0.3 * c;
      return [0.52 * v, 0.38 * v, 0.30 * v, 0.6 * n + 0.3 * g - 0.4 * c + 0.1];
    }),
    // drifted sand
    sand: layer((x, y) => {
      const n = tile(x, y, 5, 7), g = tile(x, y, 64, 8), v = 0.88 + 0.12 * n + 0.18 * (g - 0.5);
      return [0.87 * v, 0.68 * v, 0.44 * v, 0.55 + 0.2 * n + 0.15 * g];
    }),
  };
}

function rockMaterial() {
  const m = new THREE.MeshStandardMaterial({ color: '#ffffff', roughness: 0.9, metalness: 0 });
  const tex = rockLayers();
  m.onBeforeCompile = (s) => {
    s.uniforms.tStone = { value: tex.stone }; s.uniforms.tVarnish = { value: tex.varnish }; s.uniforms.tSand = { value: tex.sand };
    withWorld(s, 'varying float vUp;', 'vUp = position.y;');              // height on the unit rock: 0 = where it meets the sand
    s.fragmentShader = s.fragmentShader
      .replace('#include <common>', `#include <common>
        varying vec3 vTW; varying float vUp;
        uniform sampler2D tStone, tVarnish, tSand;
        ${NOISE}
        vec4 tri(sampler2D t, vec3 p, vec3 w) {                          // the texture from all three sides, so nothing stretches
          return texture2D(t, p.zy) * w.x + texture2D(t, p.xz) * w.y + texture2D(t, p.xy) * w.z;
        }`)
      .replace('#include <map_fragment>', `#include <map_fragment>
        vec3 gN = inverseTransformDirection(normalize(vNormal), viewMatrix);
        vec3 w3 = pow(abs(gN), vec3(4.0)); w3 /= w3.x + w3.y + w3.z;
        vec3 q = vTW * 1.7;
        vec4 L0 = tri(tStone, q, w3), L1 = tri(tVarnish, q * 0.8 + 0.37, w3), L2 = tri(tSand, q * 1.3, w3);
        // splat weights: varnish in patches on exposed upper faces, sand caught on flat tops and banked round the foot
        float patchy = tNoise(vTW.xz * 5.0 + vTW.y * 3.0) * 0.6 + tNoise(vTW.zy * 11.0 + 5.0) * 0.4;
        float k1 = 0.8 * smoothstep(0.50, 0.78, patchy + 0.12 * gN.y);
        float k2 = max(smoothstep(0.90, 1.02, gN.y + 0.30 * (patchy - 0.5)) * 0.7, 1.0 - smoothstep(0.02, 0.34, vUp + 0.3 * (patchy - 0.5)));
        // height blend: at a border the layer that stands higher wins, so sand fills the cracks instead of cross-fading
        vec3 hB = vec3(L0.a + 1.0 - max(k1, k2), L1.a + k1 * (1.0 - k2), L2.a + k2 * 1.25);
        vec3 b3 = max(hB - (max(hB.x, max(hB.y, hB.z)) - 0.22), 0.0); b3 /= b3.x + b3.y + b3.z;
        diffuseColor.rgb = L0.rgb * b3.x + L1.rgb * b3.y + L2.rgb * b3.z;
        vec3 q2 = q + 0.012 * normalize(cross(gN, vec3(0.3, 1.0, 0.2))), q3 = q + 0.012 * normalize(cross(gN, cross(gN, vec3(0.3, 1.0, 0.2))));
        vec2 dH = vec2(tri(tStone, q2, w3).a, tri(tStone, q3, w3).a) - L0.a;
        dH = dH * b3.x + 0.6 * (vec2(tri(tVarnish, q2 * 0.8 + 0.37, w3).a, tri(tVarnish, q3 * 0.8 + 0.37, w3).a) - L1.a) * b3.y;`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
        roughnessFactor = 0.92 * b3.x + 0.62 * b3.y + 0.97 * b3.z;`)
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        vec3 t1 = normalize(cross(gN, vec3(0.3, 1.0, 0.2))), t2 = cross(gN, t1);
        normal = normalize((viewMatrix * vec4(normalize(gN - 2.2 * (dH.x * t1 + dH.y * t2)), 0.0)).xyz);`);
  };
  return m;
}

/** Broken stones: balls cut by a dozen random planes, so they have flat faces and worn edges. Unit size. */
function rockGeometries() {
  return [0, 1, 2, 3].map((k) => {
    const rnd = mulberry32(SEED + 101 * (k + 1));
    const cuts = Array.from({ length: 13 }, () => {
      const y = rnd() * 1.6 - 0.6, a = rnd() * Math.PI * 2, r = Math.sqrt(Math.max(0, 1 - y * y));
      return { n: new THREE.Vector3(r * Math.cos(a), y, r * Math.sin(a)).normalize(), d: 0.72 + rnd() * 0.24 };
    });
    let g: THREE.BufferGeometry = new THREE.IcosahedronGeometry(1, 5);
    g.deleteAttribute('normal'); g.deleteAttribute('uv');
    g = mergeVertices(g);
    const p = g.attributes.position as THREE.BufferAttribute, v = new THREE.Vector3();
    for (let i = 0; i < p.count; i++) {
      v.fromBufferAttribute(p, i).normalize();
      let r = 1.04;
      for (const c of cuts) { const f = c.n.dot(v); if (f > 0.05) r = Math.min(r, c.d / f); }
      r *= 1 + 0.05 * (valueNoise(v.x * 4 + 9 * k + 50, v.y * 4 + v.z * 3 + 50) - 0.5);
      p.setXYZ(i, v.x * r, v.y * r, v.z * r);
    }
    return toCreasedNormals(g, 0.45);
  });
}

// ------------------------------------------------------------------------------------------------ sky

const skyMaterial = () => new THREE.ShaderMaterial({
  side: THREE.BackSide, depthWrite: false, depthTest: false, fog: false, toneMapped: false,
  uniforms: { sun: { value: SUN }, haze: { value: new THREE.Color(HAZE).convertLinearToSRGB() } },
  vertexShader: 'varying vec3 vD; void main() { vD = position; gl_Position = projectionMatrix * vec4(mat3(viewMatrix) * position, 1.0); }',
  fragmentShader: /* glsl */ `
    varying vec3 vD; uniform vec3 sun, haze;
    ${NOISE}
    void main() {
      vec3 d = normalize(vD);
      float up = max(d.y, 0.0), s = max(dot(d, sun), 0.0);
      vec3 pale = vec3(0.735, 0.815, 0.850), high = vec3(0.475, 0.640, 0.760);
      vec3 c = mix(haze, pale, smoothstep(0.0, 0.15, up));
      c = mix(c, high, smoothstep(0.16, 0.85, up));
      c = mix(c, vec3(1.0, 0.90, 0.72), 0.55 * pow(s, 5.0) * (1.0 - 0.6 * up));      // the haze glows toward the sun
      c = mix(c, vec3(1.0, 0.97, 0.88), clamp(0.8 * pow(s, 90.0) + smoothstep(0.9992, 0.9996, s), 0.0, 1.0));
      vec2 q = d.xz / (up + 0.18);                                                   // thin high veils of dust
      float veil = tNoise(q * vec2(0.9, 2.6)) * 0.6 + tNoise(q * vec2(2.1, 6.0) + 4.0) * 0.4;
      c = mix(c, vec3(0.93, 0.90, 0.84), 0.20 * smoothstep(0.5, 0.85, veil) * smoothstep(0.03, 0.3, up));
      gl_FragColor = vec4(c + (tHash(gl_FragCoord.xy) - 0.5) / 255.0, 1.0);
    }`,
});

// ------------------------------------------------------------------------------------------------ the scene

export default function Terrain({ follow }: { follow: MutableRefObject<{ x: number; z: number }> }) {
  const world = useMemo(() => {
    const group = new THREE.Group(), sand = sandMaterial();
    const near = new THREE.Mesh(drape(new THREE.PlaneGeometry(NEAR, NEAR, 340, 340).rotateX(-Math.PI / 2), 341, 4, false), sand);
    const far = new THREE.Mesh(farGeometry(), sand);
    near.receiveShadow = true;
    group.add(near, far);

    const mat = rockMaterial(), m = new THREE.Matrix4(), q = new THREE.Quaternion(), c = new THREE.Color();
    rockGeometries().forEach((g, v) => {
      const mine = rocks.filter((r) => r.variant === v), im = new THREE.InstancedMesh(g, mat, mine.length);
      mine.forEach((r, i) => {
        q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), -Math.atan2(r.s, r.c));
        m.compose(new THREE.Vector3(r.x, r.base, r.z), q, new THREE.Vector3(r.rx, r.h, r.rz));
        im.setMatrixAt(i, m);
        im.setColorAt(i, c.setScalar(0.72 + 0.4 * r.tint));
      });
      im.castShadow = im.receiveShadow = true;
      group.add(im);
    });

    const sky = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 24), skyMaterial());
    sky.frustumCulled = false;
    sky.renderOrder = -10;
    group.add(sky);
    return group;
  }, []);

  useEffect(() => () => {
    world.traverse((o) => {
      const mesh = o as THREE.Mesh;
      mesh.geometry?.dispose();
      (mesh.material as THREE.Material | undefined)?.dispose();
    });
  }, [world]);

  const sun = useRef<THREE.DirectionalLight>(null);
  const target = useMemo(() => new THREE.Object3D(), []);
  useFrame(() => {
    const { x, z } = follow.current, y = groundHeight(x, z);
    if (!sun.current) return;
    sun.current.position.set(x, y + 0.6, z).addScaledVector(SUN, 22);
    target.position.set(x, y + 0.6, z);
    target.updateMatrixWorld();
  });

  return (
    <group>
      <fog attach="fog" args={[HAZE, 22, 330]} />
      <primitive object={world} />
      <primitive object={target} />
      <hemisphereLight args={['#a8b4d0', '#a8703c', 0.42]} />
      <directionalLight
        ref={sun}
        target={target}
        color="#ffbf7a"
        intensity={3.5}
        castShadow
        shadow-mapSize={[4096, 4096]}
        shadow-camera-left={-7}
        shadow-camera-right={7}
        shadow-camera-top={4.5}
        shadow-camera-bottom={-4.5}
        shadow-camera-near={2}
        shadow-camera-far={48}
        shadow-bias={-0.0003}
        shadow-normalBias={0.025}
      />
    </group>
  );
}
