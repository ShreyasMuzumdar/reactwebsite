import { useThree } from '@react-three/fiber';
import { useEffect, useMemo } from 'react';
import * as THREE from 'three';

// An endless floor grid. Each line is averaged over the area a pixel covers, so in the distance lines get fainter
// instead of piling up into a solid band; coarser lines (every 5 m, every 50 m) take over further out.
// There is no floor sheet: every pixel follows its own line of sight down to the ground, measured from the camera.
// (A sheet kilometres wide has corners so far away that rounding made the lines shake whenever the view turned.)
// It is drawn first, and everything else is painted over it: nothing in the scene is below the floor.
const VERT = `
  uniform mat4 unproject;
  varying vec3 vRay;
  void main() {
    vec4 v = unproject * vec4(position.xy, 1.0, 1.0);
    vRay = (vec4(v.xyz / v.w, 0.0) * viewMatrix).xyz;      // the view turned back into the world
    gl_Position = vec4(position.xy, 0.0, 1.0);
  }`;
const FRAG = `
  precision highp float;
  varying vec3 vRay;
  uniform vec3 eye;        // the camera: its height (y), and where it is within a 50 m cell (x, z)
  uniform vec3 fine;
  uniform vec3 main_;
  // how much of this pixel the lines cover: every 'size' metres, 'width' wide, at least a pixel wide until 'most' of a cell
  float lines(vec2 p, vec2 d, float size, float width, float most) {
    vec2 q = p / size, px = max(d / size, vec2(1e-6));
    vec2 w = clamp(px * 1.1, vec2(width / size), vec2(max(most, width / size)));
    px *= 1.4;                                              // a slightly soft edge, so lines glide between pixels
    vec2 a = q + 0.5 * px + 0.5 * w, b = q - 0.5 * px + 0.5 * w;
    vec2 c = (floor(a) * w + min(fract(a), w) - floor(b) * w - min(fract(b), w)) / px;
    c = clamp(c, 0.0, 1.0);
    return 1.0 - (1.0 - c.x) * (1.0 - c.y);
  }
  void main() {
    float t = -eye.y / vRay.y;
    vec3 hit = vRay * t;                                    // the ground point, from the camera
    vec2 p = hit.xz + eye.xz, d = fwidth(hit.xz);
    if (t <= 0.0 || dot(hit.xz, hit.xz) > 2.25e6) discard;  // sky, or past 1.5 km
    float f = lines(p, d, 0.05, 0.0006, 0.02) * 0.55;
    float s = max(lines(p, d, 0.5, 0.0014, 0.02), max(lines(p, d, 5.0, 0.002, 0.02), lines(p, d, 50.0, 0.002, 0.02))) * 0.8;
    float a = max(f, s);
    if (a < 0.002) discard;
    gl_FragColor = vec4(mix(fine, main_, s / max(f + s, 1e-4)), a);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }`;

const LAYER = 1;     // seen by the viewer's camera only, not by the one that draws the soft shadow under the robot

export default function Floor() {
  const camera = useThree((s) => s.camera);
  useEffect(() => {
    camera.layers.enable(LAYER);
    return () => camera.layers.disable(LAYER);
  }, [camera]);
  const uniforms = useMemo(() => ({
    unproject: { value: new THREE.Matrix4() },
    eye: { value: new THREE.Vector3(0, 1, 0) },            // changed in place: a plain number set here would not reach the material
    fine: { value: new THREE.Color('#3a5a6e') },
    main_: { value: new THREE.Color('#5fd3c3') },
  }), []);
  // read the camera at the moment of drawing, after everything that moves it has run
  const place = (_: unknown, __: unknown, view: THREE.Camera) => {
    const e = view.matrixWorld.elements;
    uniforms.unproject.value.copy(view.projectionMatrixInverse);
    uniforms.eye.value.set(e[12] % 50, e[13], e[14] % 50);
  };
  return (
    <mesh frustumCulled={false} renderOrder={-1} onBeforeRender={place} layers={LAYER}>
      <planeGeometry args={[2, 2]} />
      <shaderMaterial vertexShader={VERT} fragmentShader={FRAG} uniforms={uniforms} depthTest={false} depthWrite={false} blending={THREE.CustomBlending}
        blendSrc={THREE.SrcAlphaFactor} blendDst={THREE.OneMinusSrcAlphaFactor} blendSrcAlpha={THREE.OneFactor} blendDstAlpha={THREE.OneMinusSrcAlphaFactor} />
    </mesh>
  );
}
