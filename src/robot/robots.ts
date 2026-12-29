// Robots that have an interactive 3D page (robot.html?id=<key>).
// Each entry's controls match the joint names baked into its .glb by the rig script.

export type Pose = Partial<Record<string, number>>;

export type RobotControl = {
  key: string;           // joint name in the .glb (or a group name, e.g. "grip")
  label: string;
  min: number;
  max: number;
  step: number;
  unit: string;          // shown next to the value
  scale?: number;        // slider value -> joint value (e.g. % -> metres)
  hint?: string;
  kind?: 'slider' | 'toggle' | 'pulse' | 'direction' | 'hold';   // direction = two buttons (e.g. intake In / Out): runs at +1 or -1, press again to stop; hold = at max while held, min when let go   // toggle = on/off switch; pulse = a button that runs it for "seconds"
  seconds?: number;      // pulse: how long one press runs it
  keys?: string[];       // keyboard keys (slider: [up, down]; toggle / pulse: [press]); default: assigned automatically
  pad?: number[];        // gamepad buttons, standard layout (slider: [up, down]; toggle / pulse: [press]; direction: [+1, -1])
  labels?: [string, string];   // direction: the two buttons' names (default In / Out)
  competition?: boolean;       // show it under Competition controls (with the presets) rather than Mechanisms
  start?: number;        // value the page opens at and Reset returns to (default 0)
  offset?: number;       // added to the joint value: the slider reads (joint value - offset)
  excludes?: string[];   // toggle: switching this on switches these off
};

/** Where a game piece is in a demo: on the floor, guided in through the intake, or under real physics. */
export type PiecePhase = 'floor' | 'intake' | 'physics' | `carry:${string}`;   // carry:<name>: riding one of the piece's named carriers
/** A game piece in a demo. Positions are in the robot's frame (glTF: x, y up, z), metres. */
export type DemoPiece = {
  id: string;
  shape: 'box' | 'ball' | 'hex' | 'cone' | 'sample';       // hex: a CENTERSTAGE pixel (3 in across, 0.5 in thick); cone: a POWERPLAY cone (hollow); sample: INTO THE DEEP (3.5 x 1.5 x 1.5 in, standing)
  color?: string;
  mass: number;                                             // kg
  start: [number, number, number];                          // on the floor, in front of the intake
  path: [number, number, number][];                         // through the intake, up to where it's handed over
  hold: { node: string; at: [number, number, number] };     // the part that carries it (a moving solid), and where in it
  tilt?: [number, number, number];                          // its orientation in the carrier at rest (degrees about x, y, z), e.g. lying along it
  // other parts that carry it on the way (e.g. a claw that hands it to the depositor): phase 'carry:<name>'; the
  // piece blends smoothly from one carrier to the next
  carriers?: Record<string, { node: string; at: [number, number, number]; tilt?: [number, number, number] }>;
  ghost?: boolean;                                          // while carried, show it faintly through whatever hides it
  stack?: { count: number; pitch: number };                 // more of them nested underneath (a cone stack), pitch = metres apart
};
/** A demo with real physics: the field element(s) the robot scores on, from the official field CAD, and the pieces. */
export type DemoSceneCfg = {
  floor: number;                                            // the floor's height in the robot's frame
  field?: { url: string; at: [number, number, number]; yaw?: number };  // e.g. the alliance shipping hub, placed relative to the robot (yaw in degrees about up)
  // a junction built from the game manual (no field CAD): a pole on a base; at = base centre on the floor
  junction?: { at: [number, number, number]; height: number; poleRadius: number; base: [number, number, number]; color?: string };
  // where the robot stands (x, z in metres, turn in degrees, from its start) to pick the piece up and to score it: the
  // pieces' start is placed for 'pick', the field element and aim for 'score', so the robot drives between them
  pick?: [number, number, number];
  score?: [number, number, number];
  camera?: { position: [number, number, number]; target: [number, number, number] };   // a wide shot of the whole cycle
  solids: string[];                                         // the moving parts a piece can touch (joint nodes), each a solid
  // so the piece always scores: once it has left the robot (its position along axis past 'beyond') and is falling,
  // set its sideways speed once so its fall under gravity ends at 'target' (everything else stays physics)
  aim?: { target: [number, number, number]; axis: 0 | 1 | 2; beyond: number };
  // a piece rides in its carrier until the carrier has turned 'deg', then goes to full physics with the carrier's
  // own motion plus 'push' out of its opening (robot frame, m/s)
  // released when the carrier has turned 'deg', or when control 'control' is switched on (e.g. depositor wheels out);
  // 'push' (m/s) in the robot's frame, or in the carrier's own frame when pushFrame is 'carrier'
  // 'at': only once the carried point is past 'beyond' along robot-frame 'axis' (e.g. the depositor at the backdrop);
  // a control arms the release and it stays armed until then, so slow frames can't release it early
  // inherit: start with the carrier's own motion (default; e.g. a tipping box flings it) or not (e.g. wheels feeding it out of a still depositor)
  release: { deg?: number; control?: string; at?: { axis: 0 | 1 | 2; beyond: number }; push: [number, number, number]; pushFrame?: 'robot' | 'carrier'; inherit?: boolean; still?: boolean; above?: number };   // above: let go once the control passes this (in the joint's own units)   // still: not before every joint has stopped
  pieces: DemoPiece[];
};
/** A one-press position from the real driver controls (e.g. slides to the top level). */
export type RobotPreset = {
  label: string;
  keys: string[];        // keyboard key(s), as KeyboardEvent.key
  pad?: number;          // gamepad button, standard layout (12-15 = D-pad up / down / left / right)
  set?: Pose;            // control values it moves to
  add?: Pose;            // or a step: added to the current values (e.g. slides further up the backdrop)
  hint?: string;
};
/** Camera and floor for a robot that isn't FTC-sized (metres, glTF frame: front +X, up +Y). Keep it a constant. */
export type RobotView = {
  camera: [number, number, number];      // where the camera starts
  target: [number, number, number];      // what it orbits round
  minDistance?: number;
  maxDistance?: number;
  shadow?: { scale: number; far: number };   // contact shadow: its size on the floor and how high it reaches
  gridFade?: number;                     // how far out the floor grid fades
  // rocky ground instead of the flat grid; the wheels follow it and 'rocker' (a joint with its own limits) is turned
  // to match the slope under each side's wheels, so the legs and chassis move like the real suspension
  terrain?: { rocker: string };
  maxTurn?: number;                      // top turning speed, rad/s (default 2.2, about a turn every 3 s)
  // swerve that sometimes binds, like the real one: the chance it sticks as the modules swing round to start a turn or a
  // strafe, and the chance per second while it keeps going. It frees itself after a moment, or when the keys are let go
  sticky?: { turn: [start: number, perSecond: number]; strafe: [start: number, perSecond: number] };
};

 type RobotInfo = {
  name: string;
  season: string;
  model: string;         // path under public/
  photo: string;
  docs: string;
  summary: string;
  controls: RobotControl[];
  presets?: RobotPreset[];   // the real driver presets, shown under Competition controls
  flip?: string[];           // joints whose direction the rig has backwards (their axis is turned round on load)
  // a joystick from the real driver controls (e.g. MantisBot's claw: x turns it, y tilts it); while held it moves the
  // two controls at 'rate' (units per second); keys: [left, right, up, down]; pad: controller buttons in the same order
  stick?: { label: string; x: string; y: string; rate: [number, number]; keys: [string, string, string, string]; pad?: [number, number, number, number]; hint?: string };
  // hold = least time for the step (s); move = where the robot drives during it; dwell = pause once it's there (s)
  demo: { pose: Pose; hold: number; pieces?: Record<string, PiecePhase>; move?: [number, number, number]; dwell?: number }[];
  scene?: DemoSceneCfg;      // a demo with real physics: the robot scores a game piece on a field element
  view?: RobotView;          // camera / floor scale for a robot much bigger than an FTC robot
};

export const robots: Record<string, RobotInfo> = {

  // Watney MKVIII (2026 rover), built by scripts/build-watney-mkviii.ps1 from rover-urdf-viewer's build_mkviii.py: the MKVII
  // chassis (with the website-only cameras, batteries and ZED) plus the new swerve on 21.12 degree legs and the new
  // arm (511 mm upper arm, 631 mm forearm, the MKVII claw). Same joint names and frames as MKVII; arm angles are the URDF
  // joint angles (0 = straight up). Joint limits in the URDF are still estimates.
  watneymkviii: {
    name: 'Watney MKVIII',
    season: 'URC / CIRC · 2026 rover · Northeastern University Rover Team',
    model: 'models/WatneyMKVIII.glb',
    photo: 'files/WatneyMKVIII.png',
    docs: 'https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/watney-mkviii',
    summary:
      'Northeastern\u2019s 2026 rover: Watney MKVII\u2019s chassis with a new swerve drive on 21\u00b0 legs and a new, ' +
      'longer six-axis arm. The legs still rock on an axle through the chassis, linked by a rear crossbar, so every wheel ' +
      'stays on the ground over rocks (drive it over them to see), and every module steers itself to the way it has to roll.',
    view: {
      camera: [3.05, 1.3, 3.95],
      target: [0, 0.82, 0],
      minDistance: 1.0,
      maxDistance: 10,
      shadow: { scale: 4.0, far: 2.0 },
      gridFade: 14,
      terrain: { rocker: 'joint_rocker' },
      maxTurn: 0.7,
    },
    controls: [
      { key: 'joint_turret', label: 'Turret', min: -135, max: 135, step: 1, unit: '°',
        hint: 'The whole arm turns on its base' },
      { key: 'joint_shoulder', label: 'Shoulder', min: -90, max: 110, step: 1, unit: '°', start: -30,
        hint: '0 = upper arm straight up, + leans it forward' },
      { key: 'joint_elbow', label: 'Elbow', min: -10, max: 180, step: 1, unit: '°', start: 120 },
      { key: 'joint_forearm_roll', label: 'Forearm roll', min: -180, max: 180, step: 1, unit: '°' },
      { key: 'joint_wrist_pitch', label: 'Wrist pitch', min: -100, max: 100, step: 1, unit: '°',
        hint: '+ tips the claw up' },
      { key: 'joint_wrist_roll', label: 'Wrist roll', min: -180, max: 180, step: 1, unit: '°' },
      { key: 'joint_claw', label: 'Claw', min: 0, max: 100, step: 1, unit: '% open', scale: 0.00028, start: 54,
        hint: 'Two jaws, 28 mm of travel each' },
    ],
    presets: [
      { label: 'Stow arm', keys: ['ArrowDown'], pad: 13,
        set: { joint_turret: 0, joint_shoulder: -30, joint_elbow: 120, joint_forearm_roll: 0, joint_wrist_pitch: 0, joint_wrist_roll: 0 },
        hint: 'Arm folded back over the deck' },
      { label: 'Reach forward', keys: ['ArrowUp'], pad: 12,
        set: { joint_turret: 0, joint_shoulder: 45, joint_elbow: 60, joint_forearm_roll: 0, joint_wrist_pitch: 15, joint_wrist_roll: 0 },
        hint: 'Arm out in front, claw level' },
      { label: 'Reach down', keys: ['ArrowLeft'], pad: 14,
        set: { joint_turret: 0, joint_shoulder: 82, joint_elbow: 88, joint_forearm_roll: 0, joint_wrist_pitch: 0, joint_wrist_roll: 0 },
        hint: 'Claw down to the ground in front of the wheels' },
      { label: 'Open claw', keys: ['c'], pad: 0, set: { joint_claw: 100 }, hint: 'Jaws fully open' },
      { label: 'Close claw', keys: ['p'], pad: 1, set: { joint_claw: 0 }, hint: 'Jaws closed' },
    ],
    // demo: pick something up off the ground in front and put it on a (pretend) table to the rover's right, then stow
    demo: [
      { pose: { joint_claw: 100, joint_shoulder: 45, joint_elbow: 75, joint_wrist_pitch: 0 }, hold: 1.8 },       // open the claw, arm out
      { pose: { joint_shoulder: 82, joint_elbow: 88 }, hold: 2.4 },                                                // reach down to the ground
      { pose: { joint_claw: 0 }, hold: 1.2 },                                                                       // grab
      { pose: { joint_shoulder: 45, joint_elbow: 75 }, hold: 2.0 },                                                // lift it
      { pose: { joint_turret: 90 }, hold: 2.4 },                                                                    // swing to the right
      { pose: { joint_shoulder: 45, joint_elbow: 60, joint_wrist_pitch: 15 }, hold: 2.0 },                         // out over the table
      { pose: { joint_claw: 100 }, hold: 1.2 },                                                                     // let go
      { pose: { joint_shoulder: 20, joint_elbow: 90, joint_wrist_pitch: 0 }, hold: 1.6 },                          // back off
      { pose: { joint_turret: 0, joint_shoulder: -30, joint_elbow: 120, joint_claw: 54 }, hold: 2.6 },             // stow
    ],
  },

  // Watney MKVII, from the 2025 rover URDF (rover-urdf-viewer) by scripts/run-urdf-robot.ps1: 2025 chassis and
  // swerve drive with the 2024 arm (no LD system or cameras in the model). The URDF's frames: chassis_base origin at
  // the shoulder pivot, +X left, -Y front, +Z up (scripts/maps/WatneyMKVII_urdf.json turns that to front +X).
  // Arm angles are the URDF joint angles (0 = arm straight up); the page opens at the URDF package's starting pose
  // (config/initial_positions.yaml: shoulder -30, elbow 120, claw 15 mm). Arm limits are still estimates.
  watneymkvii: {
    name: 'Watney MKVII',
    season: 'URC / CIRC · Northeastern University Rover Team',
    model: 'models/WatneyMKVII.glb',
    photo: 'files/WatneyMKVII.png',
    docs: 'https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/watney-mkvii',
    summary:
      'Northeastern\u2019s rover for the University Rover Challenge and the Canadian International Rover Challenge: ' +
      'four swerve modules on legs that rock freely on an axle through the chassis, linked by a rear crossbar, so every wheel ' +
      'stays on the ground over rocks (drive it over them to see), ' +
      'and a six-axis arm with a two-jaw claw. Drive it like the real thing: every module steers itself to the way it has to roll.',
    view: {
      camera: [2.8, 1.25, 3.65],
      target: [0, 0.8, 0],
      minDistance: 1.0,
      maxDistance: 9,
      shadow: { scale: 3.6, far: 2.0 },
      gridFade: 14,
      terrain: { rocker: 'joint_rocker' },
      maxTurn: 0.7,                        // the real rover turns much slower than an FTC robot: about a turn every 9 s
      // MKVII often got stuck, mostly when rotating and sometimes when strafing (made-up odds, tuned by feel)
      sticky: { turn: [0.5, 0.15], strafe: [0.2, 0.05] },
    },
    controls: [
      { key: 'joint_turret', label: 'Turret', min: -135, max: 135, step: 1, unit: '°',
        hint: 'The whole arm turns on its base' },
      { key: 'joint_shoulder', label: 'Shoulder', min: -85, max: 110, step: 1, unit: '°', start: -30,
        hint: '0 = upper arm straight up, + leans it forward' },
      { key: 'joint_elbow', label: 'Elbow', min: -10, max: 175, step: 1, unit: '°', start: 120,
        hint: 'Belt-driven from the base' },
      { key: 'joint_forearm_roll', label: 'Forearm roll', min: -180, max: 180, step: 1, unit: '°' },
      { key: 'joint_wrist_pitch', label: 'Wrist pitch', min: -100, max: 100, step: 1, unit: '°',
        hint: '+ tips the claw up' },
      { key: 'joint_wrist_roll', label: 'Wrist roll', min: -180, max: 180, step: 1, unit: '°' },
      { key: 'joint_claw', label: 'Claw', min: 0, max: 100, step: 1, unit: '% open', scale: 0.00028, start: 54,
        hint: 'Two jaws, 28 mm of travel each' },
    ],
    presets: [
      { label: 'Stow arm', keys: ['ArrowDown'], pad: 13,
        set: { joint_turret: 0, joint_shoulder: -30, joint_elbow: 120, joint_forearm_roll: 0, joint_wrist_pitch: 0, joint_wrist_roll: 0 },
        hint: 'Arm folded back over the deck' },
      { label: 'Reach forward', keys: ['ArrowUp'], pad: 12,
        set: { joint_turret: 0, joint_shoulder: 50, joint_elbow: 70, joint_forearm_roll: 0, joint_wrist_pitch: 30, joint_wrist_roll: 0 },
        hint: 'Arm out in front, claw level' },
      { label: 'Reach down', keys: ['ArrowLeft'], pad: 14,
        set: { joint_turret: 0, joint_shoulder: 95, joint_elbow: 70, joint_forearm_roll: 0, joint_wrist_pitch: 0, joint_wrist_roll: 0 },
        hint: 'Claw down to the ground in front of the wheels' },
      { label: 'Open claw', keys: ['c'], pad: 0, set: { joint_claw: 100 }, hint: 'Jaws fully open' },
      { label: 'Close claw', keys: ['p'], pad: 1, set: { joint_claw: 0 }, hint: 'Jaws closed' },
    ],
    // demo: pick something up off the ground in front and put it on a (pretend) table to the rover's right, then stow
    demo: [
      { pose: { joint_claw: 100, joint_shoulder: 50, joint_elbow: 70, joint_wrist_pitch: 0 }, hold: 1.8 },       // open the claw, arm out
      { pose: { joint_shoulder: 95, joint_elbow: 70 }, hold: 2.4 },                                                // reach down to the ground
      { pose: { joint_claw: 0 }, hold: 1.2 },                                                                       // grab
      { pose: { joint_shoulder: 50, joint_elbow: 70 }, hold: 2.0 },                                                // lift it
      { pose: { joint_turret: 90 }, hold: 2.4 },                                                                    // swing to the right
      { pose: { joint_shoulder: 40, joint_elbow: 55, joint_wrist_pitch: 34 }, hold: 2.0 },                         // out over the table
      { pose: { joint_claw: 100 }, hold: 1.2 },                                                                     // let go
      { pose: { joint_shoulder: 20, joint_elbow: 90, joint_wrist_pitch: 0 }, hold: 1.6 },                          // back off
      { pose: { joint_turret: 0, joint_shoulder: -30, joint_elbow: 120, joint_claw: 54 }, hold: 2.6 },             // stow
    ],
  },

  mantisbot: {
    name: 'MantisBot',
    season: 'FTC Into the Deep · Pioneer Robotics 12589',
    model: 'models/MantisBot.glb',
    photo: 'files/MantisBot.png',
    docs: 'https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/mantisbot',
    summary:
      'A dead-axle mecanum base, a single belt-driven slide that pivots and extends on the same axle, ' +
      'a bevel-gear differential claw, and a climb built into the slides.',
    controls: [
      { key: 'joint_pivot', label: 'Slide pivot', min: 0, max: 70, step: 1, unit: '°',
        hint: 'Slides swing up on the pivot shaft' },
      { key: 'joint_extend', label: 'Slide extension', min: 0, max: 100, step: 1, unit: '%', scale: 0.0084,                 // 840 mm: the belt's length allows no more
        hint: 'Three Misumi SAR330 slides in cascade, 1035 mm total' },
      { key: 'joint_wrist_pitch', label: 'Wrist pitch', min: -90, max: 90, step: 1, unit: '°',
        hint: 'Differential: both bevel gears turn the same way' },
      { key: 'joint_wrist_roll', label: 'Wrist roll', min: -180, max: 180, step: 1, unit: '°',
        hint: 'Differential: bevel gears turn opposite ways' },
      { key: 'grip', label: 'Claw', min: 0, max: 100, step: 1, unit: '% open', scale: 0.25, kind: 'toggle', keys: [' '], pad: [7], competition: true,
        hint: 'Servo opens and closes the fingers' },
    ],
    // the real driver controls: one button brings the slides up to the high basket, one opens the claw, small pivot
    // steps to bring the slides back down safely, and a joystick for the claw (x turns it, y tilts it)
    presets: [
      { label: 'High basket', keys: ['b'], pad: 3, set: { joint_pivot: 66, joint_extend: 98.6, joint_wrist_pitch: 0 }, hint: 'Slides up to the high basket (measured: the sample about 5 cm over the rim)' },
      { label: 'Pivot up', keys: ['PageUp'], pad: 5, add: { joint_pivot: 3 }, hint: 'Slides a little steeper' },
      { label: 'Pivot down', keys: ['PageDown'], pad: 4, add: { joint_pivot: -3 }, hint: 'Slides a little lower' },
      { label: 'Slides down', keys: ['n'], pad: 0, set: { joint_pivot: 0, joint_extend: 0, joint_wrist_pitch: 0, joint_wrist_roll: 0 }, hint: 'Slides in and down' },
    ],
    stick: { label: 'Claw joystick', x: 'joint_wrist_roll', y: 'joint_wrist_pitch', rate: [180, 120], keys: ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'], pad: [14, 15, 12, 13], hint: 'Left and right turn the claw; up and down tilt it' },    // INTO THE DEEP with real physics: the basket structure from the official field CAD (am-5400), facing the robot
    // with the high basket's opening right under the claw at the High basket pose (slides pivot 66, extension 98.6 % of 840 mm;
    // measured) and its post 10 cm clear of the robot's front; one sample (3.5 x 1.5 x 1.5 in, standing on end) is
    // gripped off the floor, carried up, and dropped into the high basket when the claw opens; from there it's physics
    scene: {
      pick: [0.25, 0, 0], score: [0.6, 0, 0],
      camera: { position: [-0.15, 1.2, 3.3], target: [0.42, 0.6, 0] },
      floor: -0.0746,
      field: { url: 'models/fields/itd_baskets.glb', at: [1.132, -0.0746, -0.306], yaw: 225 },
      solids: [],
      release: { control: 'grip', above: 15, at: { axis: 1, beyond: 0.7 }, push: [0, 0, 0], inherit: false },
      aim: { target: [1.107, 0.925, -0.3067], axis: 1, beyond: -10 },
      pieces: [
        {
          id: 's1', shape: 'sample', mass: 0.06, color: '#e3c21b',
          start: [1.0624, -0.0301, -0.3067],
          path: [],
          hold: { node: 'joint_wrist_roll', at: [0.9016, -0.0441, -0.3067] },   // standing between the fingers (measured)
        },
      ],
    },
    demo: [
      { pose: { grip: 100, joint_extend: 19.2 }, hold: 0, move: [0.25, 0, 0], dwell: 0.1 },                   // up to the sample, claw open
      { pose: { grip: 28 }, hold: 0, pieces: { s1: 'physics' }, dwell: 0.15 },                            // closed until the fingers touch its sides
      { pose: { joint_extend: 0, joint_pivot: 25 }, hold: 0, dwell: 0 },                                    // lift it clear, slides in
      { pose: { joint_pivot: 66 }, hold: 0, move: [0.27, 0, 0], dwell: 0 },                                 // arm up, the baskets straight ahead
      { pose: { joint_extend: 98.6 }, hold: 0, dwell: 0 },                                                    // full height before going in
      { pose: {}, hold: 0, move: [0.6, 0, 0], dwell: 0.3 },                                                 // forward, over the basket
      { pose: { grip: 100 }, hold: 0, dwell: 0.8 },
      { pose: {}, hold: 0, move: [0.27, 0, 0], dwell: 0 },
      { pose: { grip: 0, joint_extend: 0 }, hold: 0, dwell: 0 },                                            // slides right in first, so the arm clears the low basket
      { pose: { joint_pivot: 0 }, hold: 0, move: [0, 0, 0], dwell: 0.4 },                                   // then arm down on the way back
    ],
  },
  // Wheels rigged so far; mechanisms get added once each robot's parts are sorted out.
  stretchbot: {
    name: 'StretchBot',
    season: 'FTC POWERPLAY · Pioneer Robotics 12589',
    model: 'models/StretchBot.glb',
    photo: 'files/StretchBot.png',
    docs: 'https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/stretchbot',
    summary:
      'Our POWERPLAY robot. We won the State Championship and had the highest scoring match ' +
      'at the State Championship with 269 points.',
    controls: [
      { key: 'joint_extend', label: 'Extension', min: 0, max: 100, step: 1, unit: '%', scale: 0.00335,
        hint: '5-turn servos drive the linkages, two SAR330 slides per side, 335 mm' },
      { key: 'joint_lift', label: 'Claw lift', min: 0, max: 180, step: 1, unit: '°', start: 90,
        hint: 'Servos swing the claw up to hand the cone to the depositor' },
      { key: 'grip', label: 'Claw opening', min: 0, max: 45, step: 1, unit: '°', scale: 0.5,
        hint: 'Beveled claw, geared jaws' },
      { key: 'joint_depositor', label: 'Depositor', min: 0, max: 100, step: 1, unit: '%', scale: 0.0089, pad: [5, 4],
        hint: 'Ring depositor on two Misumi SAR340 slides, 890 mm' },
      { key: 'joint_dep_rotate', label: 'Drop cone', min: 0, max: 200, step: 1, kind: 'hold', keys: [' '], pad: [7], competition: true, unit: '°',
        hint: 'Servo on the top slide flips the ring over the pole while held, and brings it back when let go' },
    ],
    // the real driver controls: one button per junction height (the depositor raises the cone just clear of that
    // pole) and one to bring out the slides; holding Drop cone flips the ring over the
    // pole, letting go brings it back (the same way Shreybot's deposit box works)
    presets: [
      { label: 'High junction', keys: ['ArrowUp'], pad: 12, set: { joint_depositor: 70 }, hint: 'Depositor up for the high junction (33.5 in)' },
      { label: 'Medium junction', keys: ['ArrowLeft'], pad: 14, set: { joint_depositor: 37 }, hint: 'Depositor up for the medium junction (23.5 in)' },
      { label: 'Low junction', keys: ['ArrowDown'], pad: 13, set: { joint_depositor: 18 }, hint: 'Depositor up for the low junction (13.5 in), far enough back to reach past the frame' },
      { label: 'Slides out', keys: ['o'], pad: 0, set: { joint_extend: 100, joint_lift: 0 }, hint: 'Claw slides out, claw down to a cone' },
      { label: 'Depositor down', keys: ['n'], pad: 1, set: { joint_depositor: 0 }, hint: 'Depositor all the way down' },
    ],
    // POWERPLAY with real physics: no field CAD exists, so the high junction is built from the manual (1 in pole,
    // 33.5 in to its top). A cone (4 in base, 5 in tall, hollow, 72 g) is taken off a stack by its neck, swung over the
    // hoop and dropped in upside down (it hangs by its rim); the robot backs up until the pole sits in the V-shaped
    // guide under the hoop, the depositor stops with the cone 3 cm above the pole (70 %), and the hoop turns 200 degrees
    // (it starts leaning 20), which sets the cone upright with its opening over the pole: it just falls on. Jaw and hoop positions are measured from the model.
    scene: {
      pick: [0.3, 0, 0], score: [-0.31, 0, 0],
      camera: { position: [-0.25, 1.0, 2.95], target: [0.0, 0.56, 0] },
      floor: 0.0074,
      junction: { at: [-0.5152, 0.0074, 0.102], height: 0.851, poleRadius: 0.0127, base: [0.16, 0.006, 0.16] },
      solids: ['joint_depositor'],                       // the V-shaped pole guide is solid: the cone lands on it and rides down
      release: { control: 'joint_dep_rotate', still: true, at: { axis: 1, beyond: 0.3 }, push: [0, 0, 0], inherit: false },
      pieces: [
        {
          id: 'cone1', shape: 'cone', mass: 0.072, color: '#c4302b',
          start: [0.7262, 0.152, 0.0759],      // on top of a stack, its neck at the height of the jaws
          path: [], stack: { count: 3, pitch: 0.027 },
          carriers: { claw: { node: 'joint_lift', at: [0.0728, 0.4262, 0.0759], tilt: [0, 0, 90] } },
          hold: { node: 'joint_dep_rotate', at: [-0.078, 0.2878, 0.0983] },     // upside down in the hoop, hanging by its rim
          tilt: [0, 0, 160],                                                    // the hoop leans 20 degrees
        },
      ],
    },
    demo: [
      { pose: { grip: 45, joint_lift: 0 }, hold: 0, move: [0.3, 0, 0], dwell: 0 },                          // up to the cone, claw down and open
      { pose: { joint_extend: 100 }, hold: 0, dwell: 0.1 },
      { pose: { grip: 0 }, hold: 0, pieces: { cone1: 'carry:claw' }, dwell: 0.15 },
      { pose: { joint_lift: 90 }, hold: 0, dwell: 0.1 },                                                    // arm straight up, lifting the cone off the stack
      { pose: { joint_extend: 0 }, hold: 0, dwell: 0 },                                                     // then the slides come in
      { pose: { joint_lift: 114 }, hold: 0, dwell: 0.2 },                                                   // and over, nose down above the hoop
      { pose: { grip: 45 }, hold: 0.7, pieces: { cone1: 'physics' }, dwell: 0.1 },                         // let go: it drops into the hoop
      { pose: { joint_lift: 90, grip: 0, joint_depositor: 70 }, hold: 0, move: [-0.31, 0, 0] },            // back to the junction, depositor rising
      { pose: { joint_dep_rotate: 200 }, hold: 0, dwell: 0.6 },                                             // flip it upright over the pole
      { pose: { joint_dep_rotate: 0, joint_depositor: 0 }, hold: 0, move: [0, 0, 0], dwell: 0.4 },
    ],
  },

  blackbox: {
    name: 'BlackBox',
    season: 'FTC CENTERSTAGE · Pioneer Robotics 12589',
    model: 'models/BlackBox.glb',
    photo: 'files/BlackBox.png',
    docs: 'https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/blackbox',
    summary:
      'Our CENTERSTAGE robot. We reached the finals of the State Championship and averaged ' +
      'the highest autonomous score.',
    controls: [
      { key: 'joint_slide_tilt', label: 'Slide tilt', min: 0, max: 92, step: 1, unit: '°', start: 0, offset: -1.5,
        hint: 'Two goBILDA servo gearboxes tilt the slides' },
      { key: 'joint_extend', label: 'Slides', min: 0, max: 100, step: 1, unit: '%', scale: 0.01035,
        hint: 'Belt-driven Misumi slides, three per side, 1035 mm' },
      { key: 'joint_dep_tilt', label: 'Depositor tilt', min: 0, max: 35, step: 1, unit: '°',
        hint: 'Servo tips the depositor parallel to the backdrop' },
      { key: 'dep_in', label: 'Depositor wheels in', min: 0, max: 1, step: 1, unit: '', kind: 'toggle', keys: ['1'], pad: [0], competition: true,
        excludes: ['dep_out'], hint: 'Green compliant wheels pull pixels into the depositor' },
      { key: 'dep_out', label: 'Depositor wheels out', min: 0, max: 1, step: 1, unit: '', kind: 'toggle', keys: ['2'], pad: [1], competition: true,
        excludes: ['dep_in'], hint: 'Green compliant wheels push pixels out one at a time' },
      { key: 'joint_intake_lift', label: 'Intake lift', min: 0, max: 11, step: 1, unit: '°', start: 0, offset: -4.5,
        hint: 'Servo lifts the top intake (roller D) about the top axle' },
      { key: 'intake', label: 'Intake', min: 0, max: 1, step: 1, unit: '', kind: 'toggle',
        hint: 'Tines and O-ring belts on chain and sprockets, one motor' },
      { key: 'joint_launcher_angle', label: 'Launcher angle', min: 0, max: 30, step: 1, unit: '°',
        hint: 'Servo tilts the airplane launcher rail' },
      { key: 'joint_launcher_release', label: 'Launch airplane', min: 0, max: 1, step: 1, unit: '', kind: 'toggle', scale: 73,
        hint: 'Servo swings the arm off the rail to release the airplane' },
    ],
    // the real driver controls: three slide tilts so the depositor reaches the backdrop, and buttons to move it
    // up or down the backdrop (a camera set the distance in the robot; the demo starts at that distance)
    presets: [
      // each tilt also sets the depositor tilt so the depositor lies flush with the 60-degree panel (measured)
      { label: 'Tilt low', keys: ['ArrowDown'], pad: 13, set: { joint_slide_tilt: 21, joint_dep_tilt: 34 }, hint: 'Slides tilted low, depositor flush with the backdrop' },
      { label: 'Tilt medium', keys: ['ArrowLeft'], pad: 14, set: { joint_slide_tilt: 25, joint_dep_tilt: 30 }, hint: 'Slides tilted medium, depositor flush with the backdrop' },
      { label: 'Tilt steep', keys: ['ArrowUp'], pad: 12, set: { joint_slide_tilt: 30, joint_dep_tilt: 25 }, hint: 'Slides tilted steep, depositor flush with the backdrop' },
      { label: 'Up the backdrop', keys: ['PageUp'], pad: 5, add: { joint_extend: 5 }, hint: 'Slides out a step: the depositor climbs the backdrop' },
      { label: 'Down the backdrop', keys: ['PageDown'], pad: 4, add: { joint_extend: -5 }, hint: 'Slides in a step: the depositor comes down the backdrop' },
    ],
    // CENTERSTAGE with real physics: the backdrop from the official field CAD (am-5100), its frame against the
    // robot's back (where it scores from); one pixel goes intake -> depositor, rides to the measured scoring pose
    // (slides tilt 13, slides 29 %, depositor tilt 18: the depositor flush with the 60-degree panel, 0.4 mm off it)
    // and the wheels push it out of the wheel end at 0.22 m, below the panel's lowest raised strip (0.28 m), so it
    // slides to the bottom of the backdrop; from there it's physics
    scene: {
      pick: [-0.3, 0, 0], score: [0.4, 0, 0],
      camera: { position: [-0.75, 1.0, 1.95], target: [0.2, 0.3, 0] },
      floor: -0.1939,
      field: { url: 'models/fields/cs_backdrop.glb', at: [0.834, -0.1939, -0.036], yaw: -90 },
      solids: [],
      release: { control: 'dep_out', push: [-0.12, 0, 0], pushFrame: 'carrier', inherit: false },   // fed out of the depositor's lower end
      pieces: [
        {
          id: 'px1', shape: 'hex', mass: 0.03, color: '#a25cf0', ghost: true,
          start: [0.335, -0.1875, -0.036],
          path: [[0.385, -0.17, -0.036], [0.425, -0.135, -0.036]],
          hold: { node: 'joint_dep_tilt', at: [0.46, -0.0988, -0.0365] },     // the depositor's mouth, in line with the gap between its clear plates
          carriers: { seat: { node: 'joint_dep_tilt', at: [0.622, -0.0848, -0.0365], tilt: [0, 0, 4.95] } },   // between the plates (measured)
          tilt: [0, 0, 4.95],                                                 // the plates' angle at rest
        },
      ],
    },
    // the clear plates lean 5 degrees at rest, so slide tilt + depositor tilt = 55 lays them flat on the 60 degree backdrop
    demo: [
      { pose: { intake: 1, dep_in: 1 }, hold: 0, move: [-0.3, 0, 0], dwell: 0 },                            // up to the pixel, intake running
      { pose: {}, hold: 1.2, pieces: { px1: 'intake' }, dwell: 0 },
      { pose: {}, hold: 0.7, pieces: { px1: 'carry:seat' }, dwell: 0 },                                     // the wheels pull it in between the plates
      { pose: { intake: 0, dep_in: 0, joint_slide_tilt: 21, joint_dep_tilt: 34 }, hold: 0, move: [0.4, 0, 0] },   // back to the backdrop, depositor turning parallel to it
      { pose: { joint_extend: 44.4 }, hold: 0, dwell: 0.35 },                                               // out until the clear plate lies on it
      { pose: { dep_out: 1 }, hold: 2, pieces: { px1: 'physics' } },                                        // wheels out: the pixel slides down and off
      { pose: { dep_out: 0, joint_extend: 0 }, hold: 0, dwell: 0 },
      { pose: { joint_slide_tilt: 0, joint_dep_tilt: 0 }, hold: 0, move: [0, 0, 0], dwell: 0.4 },
    ],
  },

  shreybot: {
    name: 'Shreybot',
    season: 'Custom robot project',
    model: 'models/Shreybot.glb',
    photo: 'files/Shreybot.png',
    docs: 'https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/shreybot',
    summary:
      'My first Pioneer Robotics robot (Freight Frenzy): hybrid tines intake, a Long Robotics ' +
      'LRS-300 slide stack and a servo-tipped deposit box.',
    controls: [
      { key: 'joint_slide', label: 'Slides', min: 0, max: 100, step: 1, unit: '%', scale: 0.004986, pad: [5, 4],
        hint: 'Long Robotics LRS-300 slides: base + 3 moving, 498.6 mm total' },
      { key: 'joint_box', label: 'Deposit box', min: 0, max: 120, step: 1, kind: 'hold', keys: [' '], pad: [7], competition: true, unit: '°',
        hint: 'Servo tips the box up to 120° clockwise to dump freight' },
      { key: 'intake', label: 'Intake tines', min: -1, max: 1, step: 1, unit: '', kind: 'direction', labels: ['In', 'Out'], keys: ['1', '2'], pad: [0, 1], competition: true,
        hint: 'Three tine rollers, motor driven' },
      { key: 'duck', label: 'Duck spinner', min: 0, max: 1, step: 1, unit: '', kind: 'pulse', seconds: 3, competition: true,
        keys: ['c'], pad: [2], hint: 'One press spins the carousel wheel for 3 seconds' },
    ],
    // Freight Frenzy shipping hub: three levels
    presets: [
      { label: 'High level', keys: ['ArrowUp'], pad: 12, set: { joint_slide: 100 }, hint: 'Slides all the way up' },
      { label: 'Middle level', keys: ['ArrowLeft'], pad: 14, set: { joint_slide: 50 }, hint: 'Slides halfway up' },
      { label: 'Low level', keys: ['ArrowDown'], pad: 13, set: { joint_slide: 25 }, hint: 'Slides a quarter of the way up' },
    ],
    // Freight Frenzy with real physics: the red alliance shipping hub from the official field CAD (am-4500),
    // behind the robot, where the deposit chute pours (its bottom tier 5 mm clear of the chassis), and one
    // freight box (2 in cube, 50 g): guided in under the front tines, between the bottom and top tines, into
    // the deposit box; from there it's all physics: it rides the slides up and slides out onto the hub
    scene: {
      pick: [-0.3, 0, 0], score: [0.4, 0, 0],
      camera: { position: [0.35, 0.85, 2.3], target: [0.16, 0.38, 0] },
      floor: -0.102,
      field: { url: 'models/fields/ff_hub.glb', at: [0.235, -0.102, -0.123] },
      // the deposit box tips away from a plate on the slide carriage, which closes its back: both are solids
      solids: [],
      // the centre of the top tier's dish; aim once the box has left the chute (past its lip, towards the hub)
      aim: { target: [0.235, 0.27, -0.123], axis: 0, beyond: 0.0 },
      release: { deg: 95, push: [0.45, 0, 0] },
      pieces: [
        {
          id: 'box1', shape: 'box', mass: 0.05,
          start: [-0.44, -0.0766, -0.155],
          path: [[-0.38, -0.062, -0.152], [-0.33, -0.025, -0.148], [-0.28, 0.035, -0.142], [-0.22, 0.09, -0.134]],
          hold: { node: 'joint_box', at: [-0.138, 0.082, -0.129] },   // seated on the chute's floor (where physics settles it)
        },
      ],
    },
    demo: [
      { pose: { intake: 1 }, hold: 0, move: [-0.3, 0, 0], dwell: 0 },                                       // up to the freight, tines running
      { pose: {}, hold: 1.3, pieces: { box1: 'intake' }, dwell: 0.1 },
      { pose: { intake: 0, joint_slide: 100 }, hold: 0, pieces: { box1: 'physics' }, move: [0.4, 0, 0] },   // back to the hub, slides rising
      { pose: { joint_box: 120 }, hold: 0, dwell: 0.7 },
      { pose: { joint_box: 0 }, hold: 0, dwell: 0 },
      { pose: { joint_slide: 0 }, hold: 0, move: [0, 0, 0], dwell: 0.4 },
    ],

  },
};
