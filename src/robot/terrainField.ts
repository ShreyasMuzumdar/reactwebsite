/**
 * Rocky ground for robots that drive outdoors (a rover): gently rolling soil with rocks and the odd boulder scattered
 * over it. terrainHeight() is the one source of truth: the ground mesh and rocks are built from it, and the rover's
 * suspension samples it under each wheel, so the wheels ride on exactly what is drawn. Metres, glTF frame (y up).
 */

export const SIZE = 30;          // ground patch, m (square, centred on the start)
const CELL = 0.85;        // one rock at most per cell
export const SEED = 20261225;

const hash2 = (x: number, y: number) => {
  let h = Math.imul(x, 374761393) + Math.imul(y, 668265263) + SEED;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
};
export const smooth = (t: number) => t * t * (3 - 2 * t);
export function valueNoise(x: number, y: number) {
  const xi = Math.floor(x), yi = Math.floor(y), u = smooth(x - xi), v = smooth(y - yi);
  const a = hash2(xi, yi), b = hash2(xi + 1, yi), c = hash2(xi, yi + 1), d = hash2(xi + 1, yi + 1);
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
}

/** The soil surface without rocks: broad gentle hills (about +-0.3 m over 6-8 m), swells, smaller bumps, fine roughness. */
export function groundHeight(x: number, z: number) {
  return 0.6 * (valueNoise(x / 7.5 + 31.7, z / 7.5 + 23.3) - 0.5)
    + 0.24 * (valueNoise(x / 3.4 + 11.3, z / 3.4 + 7.1) - 0.5)
    + 0.07 * (valueNoise(x / 1.15 + 3.7, z / 1.15 + 19.2) - 0.5)
    + 0.016 * (valueNoise(x / 0.33 + 5.5, z / 0.33 + 1.9) - 0.5);
}

export type Rock = { x: number; z: number; rx: number; rz: number; h: number; c: number; s: number; base: number; variant: number; tint: number };

export function mulberry32(a: number) {
  return () => {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// rocks: half-buried ellipsoids, at most one per cell, so a point only has to check its own and the 8 neighbouring cells
export const rocks: Rock[] = [];
const rockCells = new Map<number, Rock[]>();
const cellKey = (i: number, j: number) => (i + 1000) * 4096 + (j + 1000);
{
  const rnd = mulberry32(SEED);
  const n = Math.ceil(SIZE / 2 / CELL);
  for (let i = -n; i < n; i++) {
    for (let j = -n; j < n; j++) {
      if (rnd() > 0.55) continue;
      const big = rnd() < 0.07;
      const r = big ? 0.2 + rnd() * 0.14 : 0.045 + rnd() * 0.13;
      const yaw = rnd() * Math.PI;
      const margin = Math.min(r * 1.3, CELL / 2);
      const x = (i + 0.5) * CELL + (rnd() - 0.5) * (CELL - 2 * margin) * 0.9;
      const z = (j + 0.5) * CELL + (rnd() - 0.5) * (CELL - 2 * margin) * 0.9;
      const rock: Rock = {
        x, z, rx: r * (0.8 + rnd() * 0.5), rz: r * (0.7 + rnd() * 0.45), h: r * (0.42 + rnd() * 0.32),
        c: Math.cos(yaw), s: Math.sin(yaw), base: groundHeight(x, z), variant: Math.floor(rnd() * 4), tint: rnd(),
      };
      rocks.push(rock);
      const k = cellKey(i, j);
      if (!rockCells.has(k)) rockCells.set(k, []);
      rockCells.get(k)!.push(rock);
    }
  }
}

/** Height of whatever is under (x, z): soil, or the top of a rock. */
export function terrainHeight(x: number, z: number) {
  let best = groundHeight(x, z);
  const ci = Math.floor(x / CELL), cj = Math.floor(z / CELL);
  for (let i = ci - 1; i <= ci + 1; i++) {
    for (let j = cj - 1; j <= cj + 1; j++) {
      const list = rockCells.get(cellKey(i, j));
      if (!list) continue;
      for (const r of list) {
        const dx = x - r.x, dz = z - r.z;
        const u = (dx * r.c + dz * r.s) / r.rx, v = (-dx * r.s + dz * r.c) / r.rz;
        const q = u * u + v * v;
        if (q < 1) best = Math.max(best, r.base + r.h * Math.sqrt(1 - q));
      }
    }
  }
  return best;
}

