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
  kind?: 'slider' | 'toggle';   // toggle = on/off switch (value 0 or 1)
  start?: number;        // value the page opens at and Reset returns to (default 0)
  offset?: number;       // added to the joint value: the slider reads (joint value - offset)
  excludes?: string[];   // toggle: switching this on switches these off
};

export type RobotInfo = {
  name: string;
  season: string;
  model: string;         // path under public/
  photo: string;
  docs: string;
  summary: string;
  controls: RobotControl[];
  demo: { pose: Pose; hold: number }[];   // hold = seconds before the next pose
};

export const robots: Record<string, RobotInfo> = {

  mantisbot: {
    name: 'MantisBot',
    season: 'FTC Into the Deep · Pioneer Robotics 12589',
    model: 'models/MantisBot.glb',
    photo: 'files/MantisBot.png',
    docs: 'https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/MantisBot',
    summary:
      'A dead-axle mecanum base, a single belt-driven slide that pivots and extends on the same axle, ' +
      'a bevel-gear differential claw, and a climb built into the slides.',
    controls: [
      { key: 'joint_pivot', label: 'Slide pivot', min: 0, max: 70, step: 1, unit: '°',
        hint: 'Slides swing up on the pivot shaft' },
      { key: 'joint_extend', label: 'Slide extension', min: 0, max: 100, step: 1, unit: '%', scale: 0.01035,
        hint: 'Three Misumi SAR330 slides in cascade, 1035 mm total' },
      { key: 'joint_wrist_pitch', label: 'Wrist pitch', min: -90, max: 90, step: 1, unit: '°',
        hint: 'Differential: both bevel gears turn the same way' },
      { key: 'joint_wrist_roll', label: 'Wrist roll', min: -180, max: 180, step: 1, unit: '°',
        hint: 'Differential: bevel gears turn opposite ways' },
      { key: 'grip', label: 'Claw', min: 0, max: 100, step: 1, unit: '% open', scale: 0.25,
        hint: 'Servo opens and closes the fingers' },
    ],
    demo: [
      { pose: { joint_pivot: 40 }, hold: 1.6 },
      { pose: { joint_extend: 80, grip: 100 }, hold: 1.8 },
      { pose: { joint_wrist_pitch: -60 }, hold: 1.2 },
      { pose: { joint_wrist_roll: 90 }, hold: 1.2 },
      { pose: { grip: 0 }, hold: 1.0 },
      { pose: { joint_wrist_roll: 0, joint_wrist_pitch: 0 }, hold: 1.2 },
      { pose: { joint_extend: 0 }, hold: 1.6 },
      { pose: { joint_pivot: 0 }, hold: 1.6 },
    ],
  },
  // Wheels rigged so far; mechanisms get added once each robot's parts are sorted out.
  stretchbot: {
    name: 'StretchBot',
    season: 'FTC POWERPLAY · Pioneer Robotics 12589',
    model: 'models/StretchBot.glb',
    photo: 'files/StretchBot.png',
    docs: 'https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/StretchBot',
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
      { key: 'joint_depositor', label: 'Depositor', min: 0, max: 100, step: 1, unit: '%', scale: 0.0089,
        hint: 'Ring depositor on two Misumi SAR340 slides, 890 mm' },
      { key: 'joint_dep_rotate', label: 'Depositor rotate', min: 0, max: 180, step: 1, unit: '°',
        hint: 'Servo on the top slide turns the ring; the aligner stays on the slide' },
    ],
    demo: [
      { pose: { grip: 45 }, hold: 1.3 },
      { pose: { joint_extend: 100 }, hold: 1.8 },
      { pose: { grip: 0 }, hold: 1.3 },
      { pose: { joint_extend: 0 }, hold: 1.6 },
      { pose: { joint_lift: 110 }, hold: 1.6 },
      { pose: { grip: 45 }, hold: 1.3 },
      { pose: { joint_lift: 90, grip: 0 }, hold: 1.4 },
      { pose: { joint_depositor: 100 }, hold: 2.2 },
      { pose: { joint_dep_rotate: 90 }, hold: 1.4 },
      { pose: { joint_dep_rotate: 0 }, hold: 1.4 },
      { pose: { joint_depositor: 0 }, hold: 2.0 },
    ],
  },

  blackbox: {
    name: 'BlackBox',
    season: 'FTC CENTERSTAGE · Pioneer Robotics 12589',
    model: 'models/BlackBox.glb',
    photo: 'files/BlackBox.png',
    docs: 'https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/BlackBox',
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
      { key: 'dep_in', label: 'Depositor wheels: in', min: 0, max: 1, step: 1, unit: '', kind: 'toggle',
        excludes: ['dep_out'], hint: 'Green compliant wheels pull pixels into the depositor' },
      { key: 'dep_out', label: 'Depositor wheels: out', min: 0, max: 1, step: 1, unit: '', kind: 'toggle',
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
    demo: [
      { pose: { intake: 1, dep_in: 1 }, hold: 2.0 },
      { pose: { intake: 0, dep_in: 0, joint_slide_tilt: 55 }, hold: 1.6 },
      { pose: { joint_extend: 70 }, hold: 2.0 },
      { pose: { joint_dep_tilt: 35 }, hold: 1.4 },
      { pose: { dep_out: 1 }, hold: 1.6 },
      { pose: { dep_out: 0, joint_dep_tilt: 0 }, hold: 1.4 },
      { pose: { joint_extend: 0 }, hold: 2.0 },
      { pose: { joint_slide_tilt: 0 }, hold: 1.6 },
    ],
  },

  shreybot: {
    name: 'Shreybot',
    season: 'Custom robot project',
    model: 'models/Shreybot.glb',
    photo: 'files/Shreybot.png',
    docs: 'https://shreyasmuzumdar.github.io/engineering-documentation/robot-docs/Shreybot',
    summary:
      'My first Pioneer Robotics robot (Freight Frenzy): hybrid tines intake, a Long Robotics ' +
      'LRS-300 slide stack and a servo-tipped deposit box.',
    controls: [
      { key: 'joint_slide', label: 'Slides', min: 0, max: 100, step: 1, unit: '%', scale: 0.004986,
        hint: 'Long Robotics LRS-300 slides: base + 3 moving, 498.6 mm total' },
      { key: 'joint_box', label: 'Deposit box', min: 0, max: 120, step: 1, unit: '°',
        hint: 'Servo tips the box up to 120° clockwise to dump freight' },
      { key: 'intake', label: 'Intake tines', min: 0, max: 1, step: 1, unit: '', kind: 'toggle',
        hint: 'Three tine rollers, motor driven' },
      { key: 'duck', label: 'Duck spinner', min: 0, max: 1, step: 1, unit: '', kind: 'toggle',
        hint: 'Motor gear drives the wheel gear' },
    ],
    demo: [
      { pose: { intake: 1 }, hold: 2.0 },
      { pose: { intake: 0, joint_slide: 100 }, hold: 1.8 },
      { pose: { joint_box: 120 }, hold: 1.4 },
      { pose: { joint_box: 0 }, hold: 1.0 },
      { pose: { joint_slide: 0 }, hold: 1.6 },
      { pose: { duck: 1 }, hold: 2.5 },
      { pose: { duck: 0 }, hold: 1.0 },
    ],
  },
};
