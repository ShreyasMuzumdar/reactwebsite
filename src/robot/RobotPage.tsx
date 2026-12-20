import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent as RPointerEvent } from 'react';
import RobotRig, { type DriveKeys, type JointLimits, type RigInput } from './RobotRig';
import { robots, type Pose } from './robots';
import ThemeToggle from '../components/ThemeToggle';
import './RobotPage.css';

const base = import.meta.env.BASE_URL;
const NO_KEYS: DriveKeys = { w: false, a: false, s: false, d: false, q: false, e: false };
const KEY_LEGEND: [keyof DriveKeys, string][] = [
  ['q', 'Turn left'], ['w', 'Forward'], ['e', 'Turn right'],
  ['a', 'Strafe left'], ['s', 'Back'], ['d', 'Strafe right'],
];
// keyboard keys for the mechanisms (W/A/S/D and Q/E drive): pairs for sliders (up / down), digits for toggles
const RANGE_KEYS: [string, string][] = [
  ['r', 'f'], ['t', 'g'], ['y', 'h'], ['u', 'j'], ['i', 'k'], ['o', 'l'], ['z', 'x'], ['c', 'v'], ['b', 'n'],
];
const TOGGLE_KEYS = ['1', '2', '3', '4', '5', '6', '7', '8', '9'];
const SWEEP_SECONDS = 2;   // holding a key moves a slider across its whole range in this time

type DriveMode = 'keyboard' | 'sliders';
type Drive = { x: number; y: number; w: number };   // -1..1: forward, left, turn left
const NO_DRIVE: Drive = { x: 0, y: 0, w: 0 };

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

export default function RobotPage() {
  const id = new URLSearchParams(window.location.search).get('id')?.toLowerCase() ?? '';
  const robot = robots[id];

  const rest = useMemo(
    () => Object.fromEntries((robot?.controls ?? []).map((c) => [c.key, c.start ?? 0])) as Record<string, number>,
    [robot]
  );
  const [values, setValues] = useState<Record<string, number>>(rest);
  const [keys, setKeys] = useState<DriveKeys>(NO_KEYS);
  const [driveMode, setDriveMode] = useState<DriveMode>('keyboard');
  const [drive, setDrive] = useState<Drive>(NO_DRIVE);
  const [resetPose, setResetPose] = useState(0);
  const [ready, setReady] = useState(false);
  const [demoStep, setDemoStep] = useState<number | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const [limits, setLimits] = useState<JointLimits>({});
  const handleReady = useCallback((l: JointLimits) => { setLimits(l); setReady(true); }, []);

  // the controls with their ranges from the model (collision limits from the rig script) and their keys
  const controls = useMemo(() => {
    let r = 0;
    let t = 0;
    return (robot?.controls ?? []).map((c0) => {
      const lim = c0.key !== 'grip' && c0.unit === '°' ? limits[c0.key] : undefined;
      const c = lim ? { ...c0, min: Math.round(lim.min - (c0.offset ?? 0)), max: Math.round(lim.max - (c0.offset ?? 0)) } : c0;
      const keysFor = c.kind === 'toggle' ? (TOGGLE_KEYS[t++] ? [TOGGLE_KEYS[t - 1]] : []) : (RANGE_KEYS[r++] ?? []);
      return { ...c, keysFor };
    });
  }, [robot, limits]);

  // slider values -> joint values for the 3D view; driving comes from the keys or the joystick
  const input = useRef<RigInput>({ targets: {}, keys: NO_KEYS, resetPose: 0 });
  input.current = {
    keys: driveMode === 'keyboard' ? keys : NO_KEYS,
    drive: driveMode === 'sliders' ? drive : undefined,
    resetPose,
    targets: Object.fromEntries(
      (robot?.controls ?? []).map((c) => [c.key, (values[c.key] ?? 0) * (c.scale ?? 1) + (c.offset ?? 0)])
    ),
  };

  useEffect(() => {
    document.title = robot ? `${robot.name} · 3D | Shreyas Muzumdar` : 'Robot not found | Shreyas Muzumdar';
  }, [robot]);

  const stopDemo = useCallback(() => {
    window.clearTimeout(timer.current);
    setDemoStep(null);
  }, []);

  // Keyboard mode: WASD drive, Q/E turn, and every mechanism on its own keys (ignored while typing in a field)
  // slider key -> direction and the time it was last applied, while its key is down
  const held = useRef<Record<string, { dir: number; t: number }>>({});
  useEffect(() => {
    if (driveMode !== 'keyboard') {
      setKeys(NO_KEYS);
      held.current = {};
      return;
    }
    const byKey: Record<string, { key: string; dir: number; toggle: boolean; excludes?: string[] }> = {};
    for (const c of controls) {
      if (c.kind === 'toggle' && c.keysFor[0]) byKey[c.keysFor[0]] = { key: c.key, dir: 0, toggle: true, excludes: c.excludes };
      else if (c.keysFor.length === 2) {
        byKey[c.keysFor[0]] = { key: c.key, dir: 1, toggle: false };
        byKey[c.keysFor[1]] = { key: c.key, dir: -1, toggle: false };
      }
    }
    const set = (e: KeyboardEvent, down: boolean) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if ((e.target as HTMLElement)?.tagName === 'TEXTAREA') return;
      const k = e.key.toLowerCase();
      if (k in NO_KEYS) {
        setKeys((prev) => (prev[k as keyof DriveKeys] === down ? prev : { ...prev, [k]: down }));
        return;
      }
      const m = byKey[k];
      if (!m) return;
      e.preventDefault();
      if (m.toggle) {
        if (down && !e.repeat) {
          stopDemo();
          setValues((v) => {
            const on = !((v[m.key] ?? 0) > 0);
            return { ...v, ...(on ? Object.fromEntries((m.excludes ?? []).map((x) => [x, 0])) : {}), [m.key]: on ? 1 : 0 };
          });
        }
        return;
      }
      if (down) {
        if (!held.current[k]) { stopDemo(); held.current[k] = { dir: m.dir, t: performance.now() }; }
      } else if (held.current[k]) {
        sweep({ [k]: held.current[k] }, performance.now());     // apply the rest of the hold
        delete held.current[k];
      }
    };
    const onDown = (e: KeyboardEvent) => set(e, true);
    const onUp = (e: KeyboardEvent) => set(e, false);
    const clear = () => { setKeys(NO_KEYS); held.current = {}; };
    window.addEventListener('keydown', onDown);
    window.addEventListener('keyup', onUp);
    window.addEventListener('blur', clear);

    // while a mechanism key is held, sweep its slider (full range in SWEEP_SECONDS), by the real time
    // held: each frame applies the time since the last update, and letting go applies the rest
    function sweep(entries: Record<string, { dir: number; t: number }>, now: number) {
      const list = Object.entries(entries);
      if (!list.length) return;
      const steps = list.map(([k, h]) => {
        const dt = Math.max(0, (now - h.t) / 1000);
        h.t = now;
        return { k, dir: h.dir, dt };
      });
      setValues((v) => {
        const next = { ...v };
        for (const { k, dir, dt } of steps) {
          const c = controls.find((cc) => cc.key === byKey[k]?.key);
          if (!c) continue;
          const raw = (next[c.key] ?? 0) + dir * ((c.max - c.min) / SWEEP_SECONDS) * dt;
          next[c.key] = Math.max(c.min, Math.min(c.max, raw));
        }
        return next;
      });
    }
    let raf = 0;
    const tick = (now: number) => {
      sweep(held.current, now);
      raf = requestAnimationFrame(tick);
    };    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('keydown', onDown);
      window.removeEventListener('keyup', onUp);
      window.removeEventListener('blur', clear);
    };
  }, [driveMode, controls, stopDemo]);

  // Step through the demo poses
  useEffect(() => {
    if (demoStep === null || !robot) return;
    if (demoStep >= robot.demo.length) {
      setDemoStep(null);
      return;
    }
    const { pose, hold } = robot.demo[demoStep];
    setValues((v) => ({ ...v, ...(pose as Pose) } as Record<string, number>));
    timer.current = window.setTimeout(() => setDemoStep((s) => (s === null ? null : s + 1)), hold * 1000);
    return () => window.clearTimeout(timer.current);
  }, [demoStep, robot]);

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
    setValues(rest);
    setDrive(NO_DRIVE);
    setResetPose((n) => n + 1);
  };
  const showKeys = driveMode === 'keyboard';
  const keyBadge = (ks: string[]) =>
    showKeys && ks.length > 0 ? (
      <span className="robot-keybadge">{ks.map((k) => <kbd key={k}>{k.toUpperCase()}</kbd>)}</span>
    ) : null;
  const spin = (w: number) => ({
    onPointerDown: (e: RPointerEvent) => {
      (e.target as Element).setPointerCapture?.(e.pointerId);
      setDrive((d) => ({ ...d, w }));
    },
    onPointerUp: () => setDrive((d) => ({ ...d, w: 0 })),
    onPointerCancel: () => setDrive((d) => ({ ...d, w: 0 })),
    onLostPointerCapture: () => setDrive((d) => ({ ...d, w: 0 })),
  });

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
          <RobotRig url={`${base}${robot.model}`} input={input} onReady={handleReady} />
          {ready && (
            <span className="robot-stage-hint">
              {driveMode === 'keyboard' ? 'WASD to drive · Q/E to turn · keys on each mechanism' : 'Joystick to drive · hold a spin button to turn'} · drag to orbit · scroll to zoom
            </span>
          )}
        </section>

        <aside className="robot-panel">
          <div className="robot-buttons">
            {robot.demo.length > 0 && (
              <button
                type="button"
                disabled={!ready}
                onClick={() => (demoStep === null ? (setValues(rest), setDemoStep(0)) : stopDemo())}
              >
                {demoStep === null ? '▶ Play demo' : '■ Stop demo'}
              </button>
            )}
            <button type="button" className="secondary" disabled={!ready} onClick={resetAll}>
              Reset
            </button>
          </div>

          <div className="robot-drive">
            <div className="robot-drive-head">
              <h2>Drive</h2>
              <div className="robot-segment" role="radiogroup" aria-label="How to drive">
                {(['sliders', 'keyboard'] as DriveMode[]).map((m) => (
                  <button
                    key={m}
                    type="button"
                    role="radio"
                    aria-checked={driveMode === m}
                    className={driveMode === m ? 'active' : ''}
                    onClick={() => { setDriveMode(m); setDrive(NO_DRIVE); }}
                  >
                    {m === 'sliders' ? 'Sliders' : 'Keyboard'}
                  </button>
                ))}
              </div>
            </div>

            {driveMode === 'keyboard' ? (
              <div className="robot-keys" aria-label="Keyboard driving controls">
                {KEY_LEGEND.map(([k, label]) => (
                  <span key={k} className={`robot-key ${keys[k] ? 'down' : ''}`} title={label}>
                    <kbd>{k.toUpperCase()}</kbd>
                    <small>{label}</small>
                  </span>
                ))}
              </div>
            ) : (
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
            <button type="button" className="robot-small-btn" disabled={!ready} onClick={() => setResetPose((n) => n + 1)}>
              Reset position
            </button>
          </div>

          {controls.length > 0 && <h2>Mechanisms</h2>}
          {controls.map((c) => {
            if (c.kind === 'toggle') {
              return (
                <label key={c.key} className="robot-toggle">
                  <input
                    type="checkbox"
                    checked={(values[c.key] ?? 0) > 0}
                    disabled={!ready}
                    onChange={(e) => {
                      stopDemo();
                      const on = e.target.checked;
                      setValues((v) => ({
                        ...v,
                        ...(on ? Object.fromEntries((c.excludes ?? []).map((k) => [k, 0])) : {}),
                        [c.key]: on ? 1 : 0,
                      }));
                    }}
                  />
                  <span>{c.label}{keyBadge(c.keysFor)}{c.hint && <small className="robot-control-hint"> · {c.hint}</small>}</span>
                </label>
              );
            }
            return (
            <label key={c.key} className="robot-control">
              <span className="robot-control-top">
                <span className="robot-control-label">{c.label}{keyBadge(c.keysFor)}</span>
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
