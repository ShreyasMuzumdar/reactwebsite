import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent as RPointerEvent } from 'react';
import { useProgress } from '@react-three/drei';
import RobotRig, { type DriveKeys, type JointLimits, type PieceState, type RigInput } from './RobotRig';
import { robots, type Pose, type RobotPreset } from './robots';
import ThemeToggle from '../components/ThemeToggle';
import ErrorBoundary from '../components/ErrorBoundary';
import './RobotPage.css';

const base = import.meta.env.BASE_URL;
const NO_KEYS: DriveKeys = { w: false, a: false, s: false, d: false, q: false, e: false };
const KEY_LEGEND: [keyof DriveKeys, string][] = [
  ['q', 'Turn left'], ['w', 'Forward'], ['e', 'Turn right'],
  ['a', 'Strafe left'], ['s', 'Back'], ['d', 'Strafe right'],
];
// keyboard keys for the mechanisms (W/A/S/D and Q/E drive): pairs for sliders (up / down), digits for buttons
const RANGE_KEYS: [string, string][] = [
  ['r', 'f'], ['t', 'g'], ['y', 'h'], ['u', 'j'], ['i', 'k'], ['o', 'l'], ['z', 'x'], ['v', 'b'], ['n', 'm'],
];
const BUTTON_KEYS = ['1', '2', '3', '4', '5', '6', '7', '8', '9'];
const SWEEP_SECONDS = 2;   // holding a key moves a slider across its whole range in this time
// standard gamepad layout (Xbox / Logitech names; PlayStation: A = cross, B = circle, X = square, Y = triangle)
const PAD_NAMES = ['A', 'B', 'X', 'Y', 'LB', 'RB', 'LT', 'RT', 'Back', 'Start', 'LS', 'RS', 'D-pad ↑', 'D-pad ↓', 'D-pad ←', 'D-pad →'];
// demos play slowly, so someone watching can follow each step: every step's time is stretched by this much
const DEMO_PACE = 1.8;

const KEY_NAMES: Record<string, string> = { arrowup: '↑', arrowdown: '↓', arrowleft: '←', arrowright: '→', ' ': 'Space', pageup: 'PgUp', pagedown: 'PgDn' };
const keyName = (k: string) => KEY_NAMES[k.toLowerCase()] ?? k.toUpperCase();
const DEADZONE = 0.12;

type DriveMode = 'keyboard' | 'sliders' | 'controller';
type Drive = { x: number; y: number; w: number };   // -1..1: forward, left, turn left
const NO_DRIVE: Drive = { x: 0, y: 0, w: 0 };
// phones and tablets have no keyboard: they start on the on-screen joystick, with touch instructions
const TOUCH = window.matchMedia('(hover: none) and (pointer: coarse)').matches;
const WEBGL = (() => {
  try { return !!document.createElement('canvas').getContext('webgl2'); } catch { return false; }
})();
type Held = { ckey: string; dir: number; t: number };

/** Round joystick: drag the knob; up = forward, sideways = strafe; springs back when let go. */
function Joystick({ disabled, onMove }: { disabled: boolean; onMove: (x: number, y: number) => void }) {
  const pad = useRef<HTMLDivElement>(null);
  const [knob, setKnob] = useState({ dx: 0, dy: 0 });
  const active = useRef(false);
  const move = (e: RPointerEvent) => {
    const el = pad.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const rad = r.width / 2;
    let dx = e.clientX - (r.left + rad);
    let dy = e.clientY - (r.top + rad);
    const len = Math.hypot(dx, dy);
    const lim = rad * 0.72;                                    // how far the knob can travel
    if (len > lim) { dx *= lim / len; dy *= lim / len; }
    setKnob({ dx, dy });
    onMove(-dy / lim, -dx / lim);                              // up = forward, left = left
  };
  const release = () => {
    active.current = false;
    setKnob({ dx: 0, dy: 0 });
    onMove(0, 0);
  };
  return (
    <div
      ref={pad}
      className={`robot-joystick ${disabled ? 'disabled' : ''}`}
      role="application"
      aria-label="Joystick: drag up to drive forward, sideways to strafe"
      onPointerDown={(e) => {
        if (disabled) return;
        active.current = true;
        (e.target as Element).setPointerCapture?.(e.pointerId);
        move(e);
      }}
      onPointerMove={(e) => active.current && move(e)}
      onPointerUp={release}
      onPointerCancel={release}
      onLostPointerCapture={() => active.current && release()}
    >
      <span className="robot-joystick-ring" />
      <span className="robot-joystick-knob" style={{ transform: `translate(${knob.dx}px, ${knob.dy}px)` }} />
    </div>
  );
}

/** Shown over the 3D view until the model is in. */
function LoadingModel() {
  const { progress } = useProgress();
  return <div className="rig-loading" role="status">Loading 3D model… {Math.round(progress)}%</div>;
}

export default function RobotPage() {
  const id = new URLSearchParams(window.location.search).get('id')?.toLowerCase() ?? '';
  const robot = robots[id];

  const rest = useMemo(
    () => Object.fromEntries((robot?.controls ?? []).map((c) => [c.key, c.start ?? 0])) as Record<string, number>,
    [robot]
  );
  const [values, setValues] = useState<Record<string, number>>(rest);
  const [keys, setKeys] = useState<DriveKeys>(NO_KEYS);
  const [driveMode, setDriveMode] = useState<DriveMode>(TOUCH ? 'sliders' : 'keyboard');
  const [drive, setDrive] = useState<Drive>(NO_DRIVE);
  const [padName, setPadName] = useState<string | null>(null);   // a connected controller, if any
  const padDrive = useRef<Drive>({ ...NO_DRIVE });                // controller sticks, read every frame
  const [resetPose, setResetPose] = useState(0);
  // a real-physics demo: shown from Play demo until Reset; each demo step can change its pieces' phase
  const [sceneVis, setSceneVis] = useState(false);
  const [demoBase, setDemoBase] = useState<[number, number, number]>([0, 0, 0]);   // where the robot drives to in the demo
  const [fade, setFade] = useState(false);                // the scored piece fades away before the demo loops
  const [demoLoading, setDemoLoading] = useState(false);  // Play was pressed and the demo is still getting ready
  const [demoFailed, setDemoFailed] = useState(false);    // the demo's files could not be downloaded
  const [demoLoaded, setDemoLoaded] = useState(false);   // the demo's field model loads on the first Play
  const [sceneKey, setSceneKey] = useState(0);
  const [phases, setPhases] = useState<Record<string, PieceState>>({});
  const [ready, setReady] = useState(false);
  const [demoStep, setDemoStep] = useState<number | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const startTimer = useRef<number | undefined>(undefined);   // Play demo starts just after its reset
  const pulseTimers = useRef<Record<string, number>>({});
  const holding = useRef(new Set<string>());                   // hold controls being held right now
  const [limits, setLimits] = useState<JointLimits>({});
  const handleReady = useCallback((l: JointLimits) => { setLimits(l); setReady(true); }, []);

  // the controls with their ranges from the model (collision limits from the rig script) and their keys
  const controls = useMemo(() => {
    let r = 0;
    let b = 0;
    // keys a control or preset claims for itself; the automatic keys skip them (so nothing ends up on two keys)
    const claimed = new Set([...(robot?.controls ?? []).flatMap((c) => c.keys ?? []), ...(robot?.presets ?? []).flatMap((p) => p.keys), ...(robot?.stick?.keys ?? [])].map((k) => k.toLowerCase()));
    const nextButton = () => { while (b < BUTTON_KEYS.length && claimed.has(BUTTON_KEYS[b].toLowerCase())) b++; return BUTTON_KEYS[b++]; };
    const nextRange = () => { while (r < RANGE_KEYS.length && RANGE_KEYS[r].some((k) => claimed.has(k.toLowerCase()))) r++; return RANGE_KEYS[r++]; };
    return (robot?.controls ?? []).map((c0) => {
      const lim = c0.key !== 'grip' && c0.unit === '°' ? limits[c0.key] : undefined;
      const c = lim ? { ...c0, min: Math.round(lim.min - (c0.offset ?? 0)), max: Math.round(lim.max - (c0.offset ?? 0)) } : c0;
      const isButton = c.kind === 'toggle' || c.kind === 'pulse' || c.kind === 'hold';
      // a control with its own keys gets only those; the others get the next free automatic keys
      const auto = c.keys ? []
        : c.kind === 'direction' ? [nextButton(), nextButton()].filter(Boolean) as string[]
        : isButton ? [nextButton()].filter(Boolean) as string[] : (nextRange() ?? []);
      const keysFor = (c.keys ?? auto).map((k) => k.toLowerCase());
      return { ...c, keysFor };
    });
  }, [robot, limits]);
  const presets: RobotPreset[] = useMemo(() => robot?.presets ?? [], [robot]);

  // slider values -> joint values for the 3D view; driving comes from the keys, the joystick or a controller
  const input = useRef<RigInput>({ targets: {}, keys: NO_KEYS, resetPose: 0 });
  input.current = {
    keys: driveMode === 'keyboard' ? keys : NO_KEYS,
    drive: driveMode === 'sliders' ? drive : driveMode === 'controller' ? padDrive.current : undefined,
    resetPose,
    flip: robot?.flip,
    demoSlow: demoStep !== null,
    scene: robot?.scene ? { cfg: robot.scene, visible: sceneVis, fade, key: sceneKey, phases } : undefined,
    demoBase: robot?.scene && demoStep !== null ? demoBase : undefined,
    demoCam: robot?.scene && sceneVis ? robot.scene.camera : undefined,
    targets: Object.fromEntries(
      (robot?.controls ?? []).map((c) => [c.key, (values[c.key] ?? 0) * (c.scale ?? 1) + (c.offset ?? 0)])
    ),
  };

  useEffect(() => {
    document.title = robot ? `${robot.name} · 3D | Shreyas Muzumdar` : 'Robot not found | Shreyas Muzumdar';
  }, [robot]);

  // stopping the demo (the Stop button, or anything that takes over) also takes its scene away
  const stopDemo = useCallback(() => {
    window.clearTimeout(timer.current);
    window.clearTimeout(startTimer.current);
    setDemoStep(null);
    setDemoLoading(false);
    setSceneVis(false);
  }, []);
  const handleDemoError = useCallback(() => { stopDemo(); setDemoFailed(true); }, [stopDemo]);

  // actions shared by the keyboard, a controller and the on-screen buttons
  // a preset moves controls to set values, or steps them (add), within each control's range
  const applyPreset = useCallback((p: RobotPreset) => {
    stopDemo();
    setValues((v) => {
      const next = { ...v, ...((p.set ?? {}) as Record<string, number>) };
      for (const [k, d] of Object.entries((p.add ?? {}) as Record<string, number>)) {
        const c = robot?.controls.find((cc) => cc.key === k);
        next[k] = Math.max(c?.min ?? -Infinity, Math.min(c?.max ?? Infinity, (next[k] ?? 0) + d));
      }
      return next;
    });
  }, [stopDemo, robot]);
  const pulse = useCallback((key: string, seconds: number) => {
    stopDemo();
    window.clearTimeout(pulseTimers.current[key]);
    setValues((v) => ({ ...v, [key]: 1 }));
    pulseTimers.current[key] = window.setTimeout(() => setValues((v) => ({ ...v, [key]: 0 })), seconds * 1000);
  }, [stopDemo]);
  const toggle = useCallback((key: string, excludes?: string[]) => {
    stopDemo();
    setValues((v) => {
      const c = robot?.controls.find((cc) => cc.key === key);
      const lo = c?.min ?? 0, hi = c?.max ?? 1;
      const on = !((v[key] ?? lo) > lo);
      return { ...v, ...(on ? Object.fromEntries((excludes ?? []).map((x) => [x, 0])) : {}), [key]: on ? hi : lo };
    });
  }, [stopDemo, robot]);
  // a joystick from the driver controls (e.g. MantisBot's claw): keys, D-pad or the on-screen stick, moving its two
  // controls while held
  const stickKb = useRef({ l: false, r: false, u: false, d: false });
  const stickPad = useRef({ x: 0, y: 0 });
  const stickUi = useRef({ x: 0, y: 0 });
  useEffect(() => {
    const st = robot?.stick;
    if (!st) return;
    const cx = robot.controls.find((c) => c.key === st.x), cy = robot.controls.find((c) => c.key === st.y);
    let raf = 0, last = performance.now(), moving = false;
    const tick = (now: number) => {
      const dt = Math.min(0.1, (now - last) / 1000); last = now;
      const k = stickKb.current;
      const sx = Math.max(-1, Math.min(1, (k.r ? 1 : 0) - (k.l ? 1 : 0) + stickPad.current.x + stickUi.current.x));
      const sy = Math.max(-1, Math.min(1, (k.u ? 1 : 0) - (k.d ? 1 : 0) + stickPad.current.y + stickUi.current.y));
      if (sx || sy) {
        if (!moving) { stopDemo(); moving = true; }
        setValues((v) => {
          const nv = { ...v };
          if (cx && sx) nv[cx.key] = Math.max(cx.min, Math.min(cx.max, (v[cx.key] ?? 0) + sx * st.rate[0] * dt));
          if (cy && sy) nv[cy.key] = Math.max(cy.min, Math.min(cy.max, (v[cy.key] ?? 0) + sy * st.rate[1] * dt));
          return nv;
        });
      } else moving = false;
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [robot, stopDemo]);
  // a hold control: at its max while held, back to its min when let go
  const hold = useCallback((key: string, down: boolean) => {
    const c = robot?.controls.find((cc) => cc.key === key);
    if (!c) return;
    if (down) stopDemo();
    if (down) holding.current.add(key); else holding.current.delete(key);
    setValues((v) => ({ ...v, [key]: down ? c.max : c.min }));
  }, [robot, stopDemo]);
  // switching windows while holding a button: its release never arrives here, so let go of it now
  useEffect(() => {
    const letGo = () => [...holding.current].forEach((k) => hold(k, false));
    const hidden = () => { if (document.hidden) letGo(); };
    window.addEventListener('blur', letGo);
    document.addEventListener('visibilitychange', hidden);
    return () => {
      window.removeEventListener('blur', letGo);
      document.removeEventListener('visibilitychange', hidden);
    };
  }, [hold]);
  const direct = useCallback((key: string, dir: number) => {
    stopDemo();
    setValues((v) => ({ ...v, [key]: (v[key] ?? 0) === dir ? 0 : dir }));
  }, [stopDemo]);
  useEffect(() => () => Object.values(pulseTimers.current).forEach((t) => window.clearTimeout(t)), []);

  // held keys / buttons sweep their slider (full range in SWEEP_SECONDS), by the real time held:
  // each frame applies the time since the last update, and letting go applies the rest
  const held = useRef<Record<string, Held>>({});
  const sweep = useCallback((entries: Record<string, Held>, now: number) => {
    const list = Object.values(entries);
    if (!list.length) return;
    const steps = list.map((h) => {
      const dt = Math.max(0, (now - h.t) / 1000);
      h.t = now;
      return { ckey: h.ckey, dir: h.dir, dt };
    });
    setValues((v) => {
      const next = { ...v };
      for (const { ckey, dir, dt } of steps) {
        const c = controls.find((cc) => cc.key === ckey);
        if (!c) continue;
        const raw = (next[c.key] ?? 0) + dir * ((c.max - c.min) / SWEEP_SECONDS) * dt;
        next[c.key] = Math.max(c.min, Math.min(c.max, raw));
      }
      return next;
    });
  }, [controls]);
  useEffect(() => {
    let raf = 0;
    const tick = (now: number) => {
      sweep(held.current, now);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [sweep]);

  // Keyboard mode: WASD drive, Q/E turn, presets and every mechanism on its own keys (ignored while typing)
  useEffect(() => {
    if (driveMode !== 'keyboard') {
      setKeys(NO_KEYS);
      held.current = {};
      return;
    }
    const byKey: Record<string, { ckey: string; dir: number; kind: 'range' | 'toggle' | 'pulse' | 'direction' | 'hold'; excludes?: string[]; seconds?: number }> = {};
    for (const c of controls) {
      if (c.kind === 'direction') {
        if (c.keysFor[0]) byKey[c.keysFor[0]] = { ckey: c.key, dir: 1, kind: 'direction' };
        if (c.keysFor[1]) byKey[c.keysFor[1]] = { ckey: c.key, dir: -1, kind: 'direction' };
      } else if (c.kind === 'toggle' || c.kind === 'pulse' || c.kind === 'hold') {
        for (const k of c.keysFor) byKey[k] = { ckey: c.key, dir: 0, kind: c.kind, excludes: c.excludes, seconds: c.seconds };
      } else if (c.keysFor.length >= 2) {
        byKey[c.keysFor[0]] = { ckey: c.key, dir: 1, kind: 'range' };
        byKey[c.keysFor[1]] = { ckey: c.key, dir: -1, kind: 'range' };
      }
    }
    const presetByKey: Record<string, RobotPreset> = {};
    for (const p of presets) for (const k of p.keys) presetByKey[k.toLowerCase()] = p;
    const set = (e: KeyboardEvent, down: boolean) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if ((e.target as HTMLElement)?.tagName === 'TEXTAREA') return;
      const k = e.key.toLowerCase();
      if (k in NO_KEYS) {
        setKeys((prev) => (prev[k as keyof DriveKeys] === down ? prev : { ...prev, [k]: down }));
        return;
      }
      const sk = robot?.stick?.keys.map((x) => x.toLowerCase()) ?? [];
      const si = sk.indexOf(k);
      if (si >= 0) {
        e.preventDefault();                                     // arrow keys would otherwise scroll the page
        stickKb.current = { ...stickKb.current, [(['l', 'r', 'u', 'd'] as const)[si]]: down };
        return;
      }
      const p = presetByKey[k];
      if (p) {
        e.preventDefault();                                     // arrow keys would otherwise scroll the page
        if (down && !e.repeat) applyPreset(p);
        return;
      }
      const m = byKey[k];
      if (!m) return;
      e.preventDefault();
      if (m.kind === 'toggle') { if (down && !e.repeat) toggle(m.ckey, m.excludes); return; }
      if (m.kind === 'pulse') { if (down && !e.repeat) pulse(m.ckey, m.seconds ?? 1); return; }
      if (m.kind === 'direction') { if (down && !e.repeat) direct(m.ckey, m.dir); return; }
      if (m.kind === 'hold') { if (!e.repeat) hold(m.ckey, down); return; }
      const hk = `key:${k}`;
      if (down) {
        if (!held.current[hk]) { stopDemo(); held.current[hk] = { ckey: m.ckey, dir: m.dir, t: performance.now() }; }
      } else if (held.current[hk]) {
        sweep({ [hk]: held.current[hk] }, performance.now());
        delete held.current[hk];
      }
    };
    const onDown = (e: KeyboardEvent) => set(e, true);
    const onUp = (e: KeyboardEvent) => set(e, false);
    const clear = () => { setKeys(NO_KEYS); held.current = {}; stickKb.current = { l: false, r: false, u: false, d: false }; };
    window.addEventListener('keydown', onDown);
    window.addEventListener('keyup', onUp);
    window.addEventListener('blur', clear);
    return () => {
      window.removeEventListener('keydown', onDown);
      window.removeEventListener('keyup', onUp);
      window.removeEventListener('blur', clear);
    };
  }, [driveMode, controls, presets, stopDemo, applyPreset, toggle, pulse, direct, hold, sweep]);

  // a controller is optional: notice one being plugged in (or pressed), offer it, never switch on our own
  useEffect(() => {
    const find = () => {
      const gp = Array.from(navigator.getGamepads?.() ?? []).find((g) => g && g.connected);
      setPadName(gp ? gp.id.replace(/\s*\(.*\)\s*$/, '') || 'Controller' : null);
    };
    find();
    window.addEventListener('gamepadconnected', find);
    window.addEventListener('gamepaddisconnected', find);
    const poll = window.setInterval(find, 1500);              // some browsers only report it after a press
    return () => {
      window.removeEventListener('gamepadconnected', find);
      window.removeEventListener('gamepaddisconnected', find);
      window.clearInterval(poll);
    };
  }, []);
  useEffect(() => {
    if (!padName && driveMode === 'controller') setDriveMode(TOUCH ? 'sliders' : 'keyboard');
  }, [padName, driveMode]);

  // Controller mode: left stick drives and strafes, right stick turns, D-pad presets, buttons for mechanisms
  useEffect(() => {
    if (driveMode !== 'controller') {
      Object.assign(padDrive.current, NO_DRIVE);
      return;
    }
    const prev: boolean[] = [];
    let raf = 0;
    const dz = (v: number) => (Math.abs(v) < DEADZONE ? 0 : v);
    const tick = () => {
      const gp = Array.from(navigator.getGamepads?.() ?? []).find((g) => g && g.connected);
      if (gp) {
        padDrive.current.x = -dz(gp.axes[1] ?? 0);
        padDrive.current.y = -dz(gp.axes[0] ?? 0);
        padDrive.current.w = -dz(gp.axes[2] ?? 0);
        const sp = robot?.stick?.pad;
        if (sp) {
          const b = (n: number) => (gp.buttons[n]?.pressed ? 1 : 0);
          stickPad.current = { x: b(sp[1]) - b(sp[0]), y: b(sp[2]) - b(sp[3]) };
        }
        const now = performance.now();
        gp.buttons.forEach((btn, i) => {
          const down = btn.pressed || btn.value > 0.3;
          const was = prev[i] ?? false;
          prev[i] = down;
          if (down && !was) {
            const p = presets.find((pp) => pp.pad === i);
            if (p) { applyPreset(p); return; }
            const c = controls.find((cc) => cc.pad?.includes(i));
            if (!c) return;
            if (c.kind === 'toggle') toggle(c.key, c.excludes);
            else if (c.kind === 'pulse') pulse(c.key, c.seconds ?? 1);
            else if (c.kind === 'direction') direct(c.key, c.pad?.[0] === i ? 1 : -1);
            else if (c.kind === 'hold') hold(c.key, true);
            else { stopDemo(); held.current[`pad:${i}`] = { ckey: c.key, dir: c.pad?.[0] === i ? 1 : -1, t: now }; }
          } else if (!down && was && controls.some((cc) => cc.kind === 'hold' && cc.pad?.includes(i))) {
            const hc = controls.find((cc) => cc.kind === 'hold' && cc.pad?.includes(i));
            if (hc) hold(hc.key, false);
          } else if (!down && was && held.current[`pad:${i}`]) {
            sweep({ [`pad:${i}`]: held.current[`pad:${i}`] }, now);
            delete held.current[`pad:${i}`];
          }
        });
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      Object.assign(padDrive.current, NO_DRIVE);
      for (const k of Object.keys(held.current)) if (k.startsWith('pad:')) delete held.current[k];
    };
  }, [driveMode, controls, presets, applyPreset, toggle, pulse, direct, hold, stopDemo, sweep]);

  // Step through the demo poses
  useEffect(() => {
    if (demoStep === null || !robot) return;
    if (demoStep >= robot.demo.length) {
      // the demo loops like a video until Stop: back to the start, the game piece back on the floor
      const again = () => {
        setValues(rest);
        setPhases({});
        setFade(false);
        setSceneKey((k) => k + 1);
        setDemoStep(0);
      };
      if (!robot.scene) { again(); return; }
      setFade(true);                                      // the scored piece fades out, then a new one is there
      timer.current = window.setTimeout(again, 700);
      return () => window.clearTimeout(timer.current);
    }
    const { pose, hold, pieces, move, dwell = 0.25 } = robot.demo[demoStep];
    if (move) setDemoBase(move);
    setValues((v) => ({ ...v, ...(pose as Pose) } as Record<string, number>));
    if (pieces) {
      const now = performance.now();
      setPhases((ph) => ({ ...ph, ...Object.fromEntries(Object.entries(pieces).map(([id, phase]) => [id, { phase, t0: now, dur: robot.scene ? hold * 1000 : hold * 850 * DEMO_PACE }])) }));
    }
    // next step once this one's time is up AND the robot has reached the pose (so a slow computer still gets
    // there before the next move), or after 3x the time at most
    const started = performance.now();
    if (robot.scene) {
      // planned moves end exactly, so go on as soon as everything is there (plus the step's short pause)
      let there = 0;
      const check = () => {
        const now = performance.now(), waited = now - started;
        if (waited > 120 && input.current.arrived) there ||= now; else there = 0;
        if ((there && now - there >= dwell * 1000 && waited >= hold * 1000) || waited > 20000) setDemoStep((s) => (s === null ? null : s + 1));
        else timer.current = window.setTimeout(check, 30);
      };
      timer.current = window.setTimeout(check, 30);
      return () => window.clearTimeout(timer.current);
    }
    const next = () => {
      const waited = performance.now() - started;
      if ((input.current.arrived && waited >= hold * 1000 * DEMO_PACE) || waited >= hold * 3000 * DEMO_PACE) setDemoStep((s) => (s === null ? null : s + 1));
      else timer.current = window.setTimeout(next, 100);
    };
    timer.current = window.setTimeout(next, hold * 1000 * DEMO_PACE);
    return () => window.clearTimeout(timer.current);
  }, [demoStep, robot, rest]);

  if (!robot) {
    return (
      <div className="robot-page robot-missing">
        <p>That robot doesn’t have a 3D page yet.</p>
        <a className="robot-back" href={`${base}#robots`}>← Back to the portfolio</a>
      </div>
    );
  }

  const resetAll = () => {
    stopDemo();
    Object.values(pulseTimers.current).forEach((t) => window.clearTimeout(t));
    setValues(rest);
    setDrive(NO_DRIVE);
    setSceneVis(false);
    setPhases({});
    setResetPose((n) => n + 1);
  };
  // the key or controller button shown next to each control, for the mode in use
  const badge = (keysFor: string[], pad?: number[]) => {
    const labels = driveMode === 'controller'
      ? (pad ?? []).map((i) => PAD_NAMES[i] ?? `Button ${i}`)
      : driveMode === 'keyboard' ? keysFor.map(keyName) : [];
    return labels.length ? <span className="robot-keybadge">{labels.map((l) => <kbd key={l}>{l}</kbd>)}</span> : null;
  };
  const spin = (w: number) => ({
    onPointerDown: (e: RPointerEvent) => {
      (e.target as Element).setPointerCapture?.(e.pointerId);
      setDrive((d) => ({ ...d, w }));
    },
    onPointerUp: () => setDrive((d) => ({ ...d, w: 0 })),
    onPointerCancel: () => setDrive((d) => ({ ...d, w: 0 })),
    onLostPointerCapture: () => setDrive((d) => ({ ...d, w: 0 })),
  });
  const modes: DriveMode[] = ['sliders', ...(TOUCH ? [] : ['keyboard' as const]), ...(padName ? ['controller' as const] : [])];
  const modeName: Record<DriveMode, string> = { sliders: 'Joystick', keyboard: 'Keyboard', controller: 'Controller' };
  const hint = {
    keyboard: 'WASD to drive · Q/E to turn · keys on each control',
    sliders: 'Joystick to drive · hold a spin button to turn',
    controller: 'Left stick drives · right stick turns · buttons on each control',
  }[driveMode];

  const trouble = (text: string, retry: boolean) => (
    <div className="robot-trouble" role="alert">
      <p>{text}</p>
      <div>
        {retry && <button type="button" onClick={() => window.location.reload()}>Try again</button>}
        <a className="robot-back" href={`${base}#robots`}>← Back to the portfolio</a>
      </div>
    </div>
  );

  return (
    <div className="robot-page">
      <header className="robot-header">
        <a className="robot-back" href={`${base}#robots`}>← Portfolio</a>
        <div className="robot-heading">
          <h1>{robot.name}</h1>
          <p>{robot.season}</p>
        </div>
        <ThemeToggle />
      </header>

      <main className="robot-main">
        <section className="robot-stage" aria-label={`Interactive 3D model of ${robot.name}`}>
          {WEBGL ? (
            <ErrorBoundary fallback={trouble("The 3D model couldn't load. Check your connection and try again.", true)}>
              <RobotRig url={`${base}${robot.model}`} input={input} onReady={handleReady} demoLoaded={demoLoaded} onDemoError={handleDemoError} view={robot.view} />
              {!ready && <LoadingModel />}
            </ErrorBoundary>
          ) : trouble("This browser can't show 3D graphics. Try another browser, or turn on hardware acceleration in its settings.", false)}
          {ready && <span className="robot-stage-hint">{hint} · {TOUCH ? 'drag to look around · pinch to zoom' : 'drag to orbit · scroll to zoom'}</span>}
        </section>

        <aside className="robot-panel">
          <div className="robot-buttons">
            {robot.demo.length > 0 && (
              <button
                type="button"
                disabled={!ready || demoFailed}
                aria-busy={demoLoading}
                onClick={() => {
                  if (demoStep !== null || demoLoading) { resetAll(); return; }   // Stop demo (or cancel while loading): the robot fully resets
                  // Play demo: fully reset the robot first, then start once the reset has taken effect (the demo's
                  // scene is placed where the robot is when it starts, so that must be the start position)
                  resetAll();
                  setDemoLoaded(true);
                  setDemoLoading(true);
                  window.clearTimeout(startTimer.current);
                  // start once the reset has taken effect and the demo's scene is loaded (its model downloads on the
                  // first Play), so the game piece never arrives before the field element exists; at most a minute
                  const t0 = performance.now();
                  const begin = () => {
                    if (robot.scene && !(input.current.sceneReady && input.current.arrived) && performance.now() - t0 < 60000) { startTimer.current = window.setTimeout(begin, 100); return; }
                    setDemoLoading(false);
                    setPhases({});
                    setFade(false);
                    setDemoBase([0, 0, 0]);
                    setSceneKey((k) => k + 1);
                    setSceneVis(true);
                    setDemoStep(0);
                  };
                  startTimer.current = window.setTimeout(begin, 150);
                }}
              >
                {demoLoading ? <><span className="robot-loading-dot" aria-hidden="true" />Loading…</> : demoStep === null ? '▶ Play demo' : '■ Stop demo'}
              </button>
            )}
            <button type="button" className="secondary" disabled={!ready} onClick={resetAll}>
              Reset
            </button>
          </div>
          {demoFailed && (
            <p className="robot-demo-failed" role="alert">
              The demo couldn't load. You can still drive the robot, or <button type="button" onClick={() => window.location.reload()}>reload the page</button> to try again.
            </p>
          )}

          <div className="robot-drive">
            <div className="robot-drive-head">
              <h2>Drive</h2>
              {modes.length > 1 && <div className="robot-segment" role="radiogroup" aria-label="How to drive">
                {modes.map((m) => (
                  <button
                    key={m}
                    type="button"
                    role="radio"
                    aria-checked={driveMode === m}
                    className={driveMode === m ? 'active' : ''}
                    onClick={() => { setDriveMode(m); setDrive(NO_DRIVE); }}
                  >
                    {modeName[m]}
                  </button>
                ))}
              </div>}
            </div>
            {padName && driveMode !== 'controller' && (
              <p className="robot-pad-note">🎮 {padName} connected · choose Controller to drive with it</p>
            )}

            {driveMode === 'keyboard' && (
              <div className="robot-keys" aria-label="Keyboard driving controls">
                {KEY_LEGEND.map(([k, label]) => (
                  <span key={k} className={`robot-key ${keys[k] ? 'down' : ''}`} title={label}>
                    <kbd>{k.toUpperCase()}</kbd>
                    <small>{label}</small>
                  </span>
                ))}
              </div>
            )}
            {driveMode === 'sliders' && (
              <div className="robot-joydrive">
                <button type="button" className="robot-spin" disabled={!ready} aria-label="Spin left (hold)" {...spin(1)}>
                  ⟲<small>Spin left</small>
                </button>
                <Joystick disabled={!ready} onMove={(x, y) => setDrive((d) => ({ ...d, x, y }))} />
                <button type="button" className="robot-spin" disabled={!ready} aria-label="Spin right (hold)" {...spin(-1)}>
                  ⟳<small>Spin right</small>
                </button>
              </div>
            )}
            {driveMode === 'controller' && (
              <p className="robot-pad-note">🎮 {padName}: left stick drives and strafes, right stick turns.</p>
            )}
            <button type="button" className="robot-small-btn" disabled={!ready} onClick={() => setResetPose((n) => n + 1)}>
              Reset position
            </button>
          </div>

          {(presets.length > 0 || controls.some((c) => c.competition) || robot.stick) && (
            <div className="robot-presets">
              <h2>Competition controls</h2>
              <div className="robot-preset-row">
                {presets.map((p) => (
                  <button key={p.label} type="button" className="robot-preset" disabled={!ready} title={p.hint} onClick={() => applyPreset(p)}>
                    <span>{p.label}</span>
                    {badge(p.keys.map((k) => k.toLowerCase()), p.pad !== undefined ? [p.pad] : undefined)}
                  </button>
                ))}
                {controls.filter((c) => c.competition).flatMap((c) => {
                  if (c.kind === 'direction') {
                    const names = c.labels ?? ['In', 'Out'];
                    return [1, -1].map((dir, n) => (
                      <button
                        key={`${c.key}${dir}`}
                        type="button"
                        className={`robot-preset ${(values[c.key] ?? 0) === dir ? 'active' : ''}`}
                        disabled={!ready}
                        title={`${c.label}: ${names[n].toLowerCase()} (press again to stop)`}
                        onClick={() => direct(c.key, dir)}
                      >
                        <span>{c.label.split(' ')[0]} {names[n].toLowerCase()}</span>
                        {badge(c.keysFor[n] ? [c.keysFor[n]] : [], c.pad?.[n] !== undefined ? [c.pad[n]] : undefined)}
                      </button>
                    ));
                  }
                  if (c.kind === 'toggle') {
                    const on = (values[c.key] ?? 0) > 0;
                    return [(
                      <button key={c.key} type="button" className={`robot-preset ${on ? 'active' : ''}`} disabled={!ready} title={c.hint} onClick={() => toggle(c.key, c.excludes)}>
                        <span>{c.label}</span>
                        {badge(c.keysFor, c.pad)}
                      </button>
                    )];
                  }
                  if (c.kind === 'hold') {
                    const on = (values[c.key] ?? 0) > c.min;
                    const up = () => hold(c.key, false);
                    return [(
                      <button
                        key={c.key}
                        type="button"
                        className={`robot-preset ${on ? 'active' : ''}`}
                        disabled={!ready}
                        title={`${c.label}: hold to tip it all the way, let go to bring it back`}
                        onPointerDown={(e) => { (e.target as Element).setPointerCapture?.(e.pointerId); hold(c.key, true); }}
                        onPointerUp={up}
                        onPointerCancel={up}
                        onLostPointerCapture={up}
                      >
                        <span>{c.label}</span>
                        {badge(c.keysFor, c.pad)}
                      </button>
                    )];
                  }
                  if (c.kind === 'pulse') {
                    const on = (values[c.key] ?? 0) > 0;
                    return [(
                      <button key={c.key} type="button" className={`robot-preset ${on ? 'active' : ''}`} disabled={!ready} title={c.hint} onClick={() => pulse(c.key, c.seconds ?? 1)}>
                        <span>{on ? `${c.label}…` : c.label}</span>
                        {badge(c.keysFor, c.pad)}
                      </button>
                    )];
                  }
                  return [];
                })}
              </div>
              {robot.stick && (
                <div className="robot-stick">
                  <Joystick disabled={!ready} onMove={(f, l) => { stickUi.current = { x: -l, y: f }; }} />
                  <div className="robot-stick-text">
                    <span>{robot.stick.label}</span>
                    {badge(robot.stick.keys.map((k) => k.toLowerCase()), robot.stick.pad)}
                    <small>{robot.stick.hint}</small>
                  </div>
                </div>
              )}
            </div>
          )}

          {controls.some((c) => !c.competition) && <h2>Mechanisms</h2>}
          {controls.filter((c) => !c.competition).map((c) => {
            if (c.kind === 'pulse') {
              const on = (values[c.key] ?? 0) > 0;
              return (
                <div key={c.key} className="robot-toggle">
                  <button type="button" className={`robot-pulse ${on ? 'on' : ''}`} disabled={!ready} onClick={() => pulse(c.key, c.seconds ?? 1)}>
                    {on ? 'Running…' : `Run ${c.seconds ?? 1} s`}
                  </button>
                  <span>{c.label}{badge(c.keysFor, c.pad)}{c.hint && <small className="robot-control-hint"> · {c.hint}</small>}</span>
                </div>
              );
            }
            if (c.kind === 'toggle') {
              return (
                <label key={c.key} className="robot-toggle">
                  <input
                    type="checkbox"
                    checked={(values[c.key] ?? 0) > 0}
                    disabled={!ready}
                    onChange={() => toggle(c.key, c.excludes)}
                  />
                  <span>{c.label}{badge(c.keysFor, c.pad)}{c.hint && <small className="robot-control-hint"> · {c.hint}</small>}</span>
                </label>
              );
            }
            return (
            <label key={c.key} className="robot-control">
              <span className="robot-control-top">
                <span className="robot-control-label">{c.label}{badge(c.keysFor, c.pad)}</span>
                <span className="robot-control-value">{Math.round((values[c.key] ?? 0) * 100) / 100}{c.unit}</span>
              </span>
              <input
                type="range"
                min={c.min}
                max={c.max}
                step={c.step}
                value={values[c.key]}
                disabled={!ready}
                onChange={(e) => {
                  stopDemo();
                  setValues((v) => ({ ...v, [c.key]: Number(e.target.value) }));
                }}
              />
              {c.hint && <span className="robot-control-hint">{c.hint}</span>}
            </label>
            );
          })}

          <div className="robot-about">
            <p>{robot.summary}</p>
            <a href={robot.docs} target="_blank" rel="noopener noreferrer">Read the engineering docs →</a>
          </div>
        </aside>
      </main>
    </div>
  );
}
