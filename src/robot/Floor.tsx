import { useFrame } from '@react-three/fiber';
import { useMemo, useRef } from 'react';
import * as THREE from 'three';

// An endless floor grid. Each line is averaged over the area a pixel covers, so in the distance lines get fainter
// instead of piling up into a solid band; coarser lines (every 5 m, every 50 m) take over further out.
const VERT = `
  varying vec2 vPos;
  void main() {
    vec4 w = modelMatrix * vec4(position, 1.0);
    vPos = w.xz;
    gl_Position = projectionMatrix * viewMatrix * w;
  }`;
const FRAG = `
  precision highp float;
  varying vec2 vPos;
  uniform vec3 fine;
  uniform vec3 main_;
  // how much of this pixel the lines cover: every 'size' metres, 'width' wide, at least a pixel wide until 'most' of a cell
  float lines(float size, float width, float most) {
    vec2 q = vPos / size, px = max(fwidth(q), vec2(1e-6));
    vec2 w = clamp(px * 1.1, vec2(width / size), vec2(max(most, width / size)));
    vec2 a = q + 0.5 * px + 0.5 * w, b = q - 0.5 * px + 0.5 * w;
    vec2 c = (floor(a) * w + min(fract(a), w) - floor(b) * w - min(fract(b), w)) / px;
    c = clamp(c, 0.0, 1.0);
    return 1.0 - (1.0 - c.x) * (1.0 - c.y);
  }
  void main() {
    float f = lines(0.05, 0.0006, 0.02) * 0.55;
    float s = max(lines(0.5, 0.0014, 0.02), max(lines(5.0, 0.002, 0.02), lines(50.0, 0.002, 0.02))) * 0.8;
    float a = max(f, s);
    if (a < 0.002) discard;
    gl_FragColor = vec4(mix(fine, main_, s / max(f + s, 1e-4)), a);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }`;

export default function Floor() {
  const mesh = useRef<THREE.Mesh>(null);
  const uniforms = useMemo(() => ({ fine: { value: new THREE.Color('#3a5a6e') }, main_: { value: new THREE.Color('#5fd3c3') } }), []);
  // the sheet stays under the camera, so there is no edge to reach
  useFrame(({ camera }) => mesh.current?.position.set(camera.position.x, 0, camera.position.z));
  return (
    <mesh ref={mesh} rotation={[-Math.PI / 2, 0, 0]} frustumCulled={false} renderOrder={-1}>
      <planeGeometry args={[3000, 3000]} />
      <shaderMaterial vertexShader={VERT} fragmentShader={FRAG} uniforms={uniforms} transparent depthWrite={false} side={THREE.DoubleSide} />
    </mesh>
  );
}
