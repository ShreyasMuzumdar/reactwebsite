// Procedurally generated circuit board for the site background.
//
// Traces are routed on a grid with 45° bends only. Every grid node and every
// diagonal crossing can be used once, so traces never overlap or cross, and
// every trace ends at something real: a solder pad, a via, or the edge of the
// screen. The RNG is seeded, so the board is identical every load.

export type Pad = { x: number; y: number; via: boolean };

export const VIEW_W = 960;
export const VIEW_H = 560;
const G = 8;                       // grid pitch (trace spacing)
const COLS = VIEW_W / G;
const ROWS = VIEW_H / G;
const EXT = 2;                     // off-screen margin so edge traces run out of view
const GW = COLS + EXT * 2;
const GH = ROWS + EXT * 2;

const X = (i: number) => i * G + G / 2;
const Y = (j: number) => j * G + G / 2;

// 8 directions, clockwise from "right" (screen y points down)
const DIRS: [number, number][] = [
  [1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1],
];

function mulberry32(seed: number) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

type Track = {
  nodes: [number, number][];      // grid nodes, in order
  anchor?: [number, number];      // world point on a chip edge (trace starts there)
  startPad: boolean;              // draw a pad at the start
  active: boolean;
  end: 'pad' | 'edge';
};

function generate() {
  const rand = mulberry32(12589);
  const between = (a: number, b: number) => a + rand() * (b - a);
  const int = (a: number, b: number) => Math.floor(between(a, b + 1));

  const occ = new Uint8Array(GW * GH);   // node in use
  const diag = new Uint8Array(GW * GH);  // grid square crossed by a diagonal
  const idx = (i: number, j: number) => i + EXT + (j + EXT) * GW;
  const inExt = (i: number, j: number) =>
    i >= -EXT && i < COLS + EXT && j >= -EXT && j < ROWS + EXT;
  const inBoard = (i: number, j: number) => i >= 0 && i < COLS && j >= 0 && j < ROWS;
  const isFree = (i: number, j: number) => inExt(i, j) && !occ[idx(i, j)];
  const square = (a: [number, number], b: [number, number]) =>
    idx(Math.min(a[0], b[0]), Math.min(a[1], b[1]));

  const tracks: Track[] = [];

  // Mark / unmark a whole track (nodes + diagonal squares)
  const setTrack = (t: Track, v: 0 | 1) => {
    t.nodes.forEach(([i, j], k) => {
      occ[idx(i, j)] = v;
      if (k > 0) {
        const p = t.nodes[k - 1];
        if (p[0] !== i && p[1] !== j) diag[square(p, [i, j])] = v;
      }
    });
  };

  type MoveResult = 'ok' | 'exit' | 'blocked';
  const canMove = (t: Track, d: number): MoveResult => {
    const [i, j] = t.nodes[t.nodes.length - 1];
    const ni = i + DIRS[d][0];
    const nj = j + DIRS[d][1];
    if (!inExt(ni, nj)) return 'exit';
    if (occ[idx(ni, nj)]) return 'blocked';
    if (d % 2 === 1 && diag[square([i, j], [ni, nj])]) return 'blocked';
    return 'ok';
  };

  // Route a group of parallel traces (a "bus") together.
  // The bus keeps a general heading and only jogs ±45° from it,
  // so parallel traces stay evenly spaced and never fold into each other.
  const routeBus = (bus: Track[], baseDir: number, maxSteps: number, minSteps: number) => {
    bus.forEach((t) => setTrack(t, 1));
    let dir = baseDir;
    let run = 0;
    let steps = 0;
    const minRun = 3;

    while (steps < maxSteps) {
      const active = bus.filter((t) => t.active);
      if (!active.length) break;

      const turns = dir === baseDir
        ? (rand() < 0.5 ? [(baseDir + 1) % 8, (baseDir + 7) % 8] : [(baseDir + 7) % 8, (baseDir + 1) % 8])
        : [baseDir];
      const wantTurn = run >= minRun && rand() < 0.16;
      const candidates = wantTurn ? [...turns, dir] : [dir, ...turns];

      let moved = false;
      for (const d of candidates) {
        if (d !== dir && run < 2) continue;                    // no tight zig-zags
        if (active.some((t) => canMove(t, d) === 'blocked')) continue;
        for (const t of active) {
          if (canMove(t, d) === 'exit') { t.active = false; t.end = 'edge'; continue; }
          const [i, j] = t.nodes[t.nodes.length - 1];
          const next: [number, number] = [i + DIRS[d][0], j + DIRS[d][1]];
          occ[idx(next[0], next[1])] = 1;
          if (d % 2 === 1) diag[square([i, j], next)] = 1;
          t.nodes.push(next);
        }
        if (d !== dir) { dir = d; run = 0; }
        run++;
        moved = true;
        break;
      }
      if (!moved) break;
      steps++;
    }

    // Too short to look like a real trace: throw it away and free the space
    if (steps < minSteps) {
      bus.forEach((t) => setTrack(t, 0));
      return false;
    }

    // Stagger the pad ends so they don't line up in a wall
    const padEnded = bus.filter((t) => t.end === 'pad');
    if (padEnded.length > 1) {
      const stagger = int(0, 2);
      const order = rand() < 0.5 ? padEnded : [...padEnded].reverse();
      order.forEach((t, k) => {
        const minLen = t.anchor ? 2 : 3;
        let trim = Math.min(k * stagger, t.nodes.length - minLen);
        while (trim-- > 0) {
          const last = t.nodes.pop()!;
          const prev = t.nodes[t.nodes.length - 1];
          occ[idx(last[0], last[1])] = 0;
          if (prev[0] !== last[0] && prev[1] !== last[1]) diag[square(prev, last)] = 0;
        }
      });
    }

    tracks.push(...bus);
    return true;
  };

  const newTrack = (i: number, j: number, startPad: boolean, anchor?: [number, number]): Track =>
    ({ nodes: [[i, j]], anchor, startPad, active: true, end: 'pad' });

  // ---------- 1. Buses running in from every edge ----------
  const edges: [number, (k: number) => [number, number], number][] = [
    [0, (k) => [-EXT, k], ROWS],              // left edge, heading right
    [4, (k) => [COLS + EXT - 1, k], ROWS],    // right edge, heading left
    [2, (k) => [k, -EXT], COLS],              // top edge, heading down
    [6, (k) => [k, ROWS + EXT - 1], COLS],    // bottom edge, heading up
  ];
  for (const [dir, at, len] of edges) {
    let k = int(0, 3);
    while (k < len) {
      const n = int(1, 6);
      const starts = Array.from({ length: n }, (_, m) => at(k + m)).filter(([i, j]) => isFree(i, j));
      if (starts.length) routeBus(starts.map(([i, j]) => newTrack(i, j, false)), dir, int(10, 70), 4);
      k += n + int(1, 4);
    }
  }

  // ---------- 3. Fill the remaining space ----------
  for (let attempt = 0; attempt < 9000; attempt++) {
    const i = int(0, COLS - 1);
    const j = int(0, ROWS - 1);
    if (occ[idx(i, j)]) continue;
    const dir = int(0, 7);
    const [sx, sy] = DIRS[(dir + 2) % 8];       // stack perpendicular to the heading
    const n = rand() < 0.35 ? 1 : int(2, 4);
    const starts: [number, number][] = Array.from({ length: n }, (_, m) => [i + sx * m, j + sy * m]);
    if (!starts.every(([a, b]) => inBoard(a, b) && isFree(a, b))) continue;
    routeBus(starts.map(([a, b]) => newTrack(a, b, true)), dir, int(6, 45), 5);
  }

  // ---------- Output: simplified polylines, pads and chips in viewBox units ----------
  const traces: string[] = [];
  const pads: Pad[] = [];
  for (const t of tracks) {
    const pts: [number, number][] = t.nodes.map(([i, j]) => [X(i), Y(j)]);
    if (t.anchor) pts.unshift(t.anchor);
    // drop points that sit in the middle of a straight run
    const simple = pts.filter((p, k) => {
      if (k === 0 || k === pts.length - 1) return true;
      const a = pts[k - 1], b = pts[k + 1];
      return (p[0] - a[0]) * (b[1] - p[1]) !== (p[1] - a[1]) * (b[0] - p[0]);
    });
    if (simple.length < 2) continue;
    traces.push(simple.map(([x, y]) => `${x},${y}`).join(' '));
    if (t.startPad) pads.push({ x: pts[0][0], y: pts[0][1], via: rand() < 0.2 });
    if (t.end === 'pad') {
      const [x, y] = pts[pts.length - 1];
      pads.push({ x, y, via: rand() < 0.2 });
    }
  }

  return { traces, pads };
}

export const circuit = generate();
