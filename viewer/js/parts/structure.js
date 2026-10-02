/**
 * The next layer of signals, drawn in the same construction-site vocabulary as
 * `health.js`. Each prop maps to exactly one rule in the analyzer:
 *
 *   noEntrySignGeometry    a red no-entry disc on a post at the plot corner:
 *                          an import that breaks the layering
 *                          (analyzer/architecture.py). Metres, at the origin.
 *   trafficConeGeometry    three traffic cones at the kerb: a risky file (a
 *                          hotspot, oversized or downtown) with no linked test
 *                          (analyzer/testmap.py). Metres, at the origin.
 *   crossBracingGeometry   steel X-bracing up every face: one function with 15+
 *                          decision points. Scaled by the building's instance
 *                          matrix, so X/Z in [-0.5, 0.5], Y in [0, 1].
 *   surveyStakeGeometry    a survey stake with a flag, tinted per instance:
 *                          changed since the baseline (analyzer/history.py).
 *                          Uniform scale, y 0..1.
 *   ownerNoticeGeometry    a purple notice board on two posts: CODEOWNERS names
 *                          someone who does not write this file
 *                          (analyzer/owners.py). Metres, at the origin.
 *
 * The three kerb-side props are real-world sized and placed by the caller at a
 * plot corner, never stretched by the footprint: a road sign is the same size
 * beside a kiosk and a tower, and a stretched disc stops reading as a sign.
 *   notePinGeometry        a map pin: the viewer's own note on a building.
 *                          Uniform scale, y 0..1.
 *
 * The third layer (impact, defects, debt, codes):
 *
 *   smokePlumeGeometry     smoke rising from an ember on the roof: commits
 *                          keep saying they fix this file (analyzer/health.py,
 *                          bug-prone). Uniform scale, y 0..1, on the roof.
 *   potholeGeometry        broken asphalt with a hazard-yellow rim, in the
 *                          road at the plot corner: TODO / FIXME / HACK / XXX
 *                          in the file's comments. Metres, at the origin;
 *                          the caller scales it with the marker count.
 *   codeNoticeGeometry     an orange notice on one post: a limit declared
 *                          under "codes" in .zion/rules.json is broken
 *                          (analyzer/architecture.py). Metres, at the origin.
 *   defectLampGeometry     a red warning lamp on a short mast: a defect-prone
 *                          file (analyzer/health.py). Uniform scale, y 0..1.
 *   hubCollarGeometry      a steel band around the shaft: a hub, imported by
 *                          many and importing many. X/Z in [-0.5, 0.5] with a
 *                          small overhang, Y in [0, 1]; scaled per building.
 *   debtTagGeometry        one yellow tag hung on the facade: one TODO/FIXME
 *                          marker. Metres, facing +Z, at the origin.
 *
 * Ground treatments and the debt scale (this wave):
 *
 *   debtHazeGeometry       a low cone of stacked rings on the plot: how much
 *                          debt a file carries, continuously rather than as
 *                          the one-or-more test the potholes use. X/Z in
 *                          [-0.5, 0.5], Y in [0, 1]; the caller scales it by
 *                          the marker count.
 *   debtPinGeometry        a marker pin at one TODO's own source line, for the
 *                          selected building. Metres, at the origin.
 *   kerbSegmentGeometry    a metre of kerb, so a district's edge can be drawn
 *                          as many short pieces at a real thickness instead of
 *                          one frame stretched by a long rect. X in [-0.5, 0.5]
 *                          and stretched to the piece's length, Y and Z in
 *                          metres.
 *   hazardKerbGeometry     the same kerb with the diagonal hatching a zone of
 *                          pain gets painted on the ground.
 */

import {
  PART_FIXED,
  box,
  cylinder,
  mergeColouredParts,
  mergeParts,
  paint,
  pennant,
  tag,
} from '../primitives.js';

const RED = [0.86, 0.12, 0.12];
const WHITE = [0.96, 0.95, 0.92];
const POST = [0.42, 0.43, 0.46];
const ORANGE = [1.0, 0.42, 0.08];

/**
 * A one-metre survey peg, for the demotion census (Z-272).
 *
 * The peg is the city's own vocabulary: `surveyStakeGeometry` is a survey stake
 * with a flag, and this is the same object without the flag, because there is
 * no per-file signal to attach here. A peg standing in a field IS the surveyor
 * saying "this corner is a data point, not a building", and a demoted building
 * is exactly that: a box standing where a file is, with none of the detail
 * that made the file legible. The census is then pegs on a grid at the
 * city's outer edge -- a measured field, which is what it is.
 *
 * Metres, at the origin. Painted steel rather than `instanceColor`, because it
 * is not per-building data and the far tier's material path is a plain box.
 */
export function surveyPegGeometry(THREE) {
  return mergeColouredParts(THREE, [
    paint(THREE, cylinder(THREE, { rTop: 0.05, rBottom: 0.07, y0: 0, y1: 1.15, segments: 5, part: PART_FIXED }), [0.78, 0.79, 0.82]),
    paint(THREE, box(THREE, { w: 0.34, d: 0.34, y0: 0, y1: 0.07, part: PART_FIXED }), [0.5, 0.51, 0.54]),
    paint(THREE, cylinder(THREE, { rTop: 0.0, rBottom: 0.1, y0: 1.15, y1: 1.32, segments: 5, part: PART_FIXED }), [0.86, 0.87, 0.9]),
  ]);
}

/**
 * A thin box between two points (same member `health.js` uses for shores). */
function strut(THREE, from, to, w) {
  const a = new THREE.Vector3(...from);
  const b = new THREE.Vector3(...to);
  const span = b.clone().sub(a);
  const geometry = new THREE.BoxGeometry(span.length() || 1e-4, w, w);
  geometry.applyQuaternion(
    new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(1, 0, 0), span.normalize())
  );
  geometry.translate((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2);
  return tag(geometry, PART_FIXED, Math.min(a.y, b.y), Math.max(a.y, b.y));
}

/** A disc facing +Z: a cylinder turned on its side. */
function disc(THREE, { radius, x, y, z, depth = 0.04 }) {
  const geometry = new THREE.CylinderGeometry(radius, radius, depth, 18);
  geometry.rotateX(Math.PI / 2);
  geometry.translate(x, y, z);
  return tag(geometry, PART_FIXED, y - radius, y + radius);
}

/**
 * A no-entry sign at the front-left corner of the plot, ~3 m tall: red disc,
 * white bar, on a grey post. Two faces, so it reads from either side.
 */
export function noEntrySignGeometry(THREE) {
  return mergeColouredParts(THREE, [
    paint(THREE, cylinder(THREE, { rTop: 0.05, rBottom: 0.06, y0: 0, y1: 2.4, segments: 6, part: PART_FIXED }), POST),
    paint(THREE, disc(THREE, { radius: 0.62, x: 0, y: 2.75, z: 0 }), RED),
    paint(THREE, box(THREE, { w: 0.82, d: 0.07, y0: 2.64, y1: 2.86, part: PART_FIXED }), WHITE),
  ]);
}

/** One traffic cone: a striped orange cone on a square base. */
function cone(THREE, x, z) {
  const parts = [
    paint(THREE, box(THREE, { w: 0.5, d: 0.5, y0: 0, y1: 0.05, x, z, part: PART_FIXED }), [0.12, 0.12, 0.12]),
    paint(THREE, cylinder(THREE, { rTop: 0.03, rBottom: 0.19, y0: 0.05, y1: 0.8, x, z, segments: 10, part: PART_FIXED }), ORANGE),
    paint(THREE, cylinder(THREE, { rTop: 0.105, rBottom: 0.13, y0: 0.4, y1: 0.52, x, z, segments: 10, part: PART_FIXED }), WHITE),
  ];
  return parts;
}

/** Three cones in a row along X, 0.7 m apart. */
export function trafficConeGeometry(THREE) {
  return mergeColouredParts(THREE, [...cone(THREE, -0.7, 0), ...cone(THREE, 0, 0), ...cone(THREE, 0.7, 0)]);
}

/**
 * Cross-bracing: on every face, a stack of X panels from the ground to the
 * roofline, with a horizontal tie between panels -- the exoskeleton a
 * structure gets when its frame is carrying more than it was designed to.
 */
export function crossBracingGeometry(THREE) {
  const parts = [];
  const panels = 4;
  const off = 0.508;
  const w = 0.012;
  for (const side of [0, 1, 2, 3]) {
    const at = (t, y) => {
      switch (side) {
        case 0: return [t, y, off];
        case 1: return [t, y, -off];
        case 2: return [off, y, t];
        default: return [-off, y, t];
      }
    };
    for (let i = 0; i < panels; i++) {
      const y0 = i / panels;
      const y1 = (i + 1) / panels;
      parts.push(strut(THREE, at(-0.42, y0), at(0.42, y1), w));
      parts.push(strut(THREE, at(0.42, y0), at(-0.42, y1), w));
      parts.push(strut(THREE, at(-0.45, y1), at(0.45, y1), w * 0.8));
    }
    parts.push(strut(THREE, at(-0.45, 0.002), at(-0.45, 1), w));
    parts.push(strut(THREE, at(0.45, 0.002), at(0.45, 1), w));
  }
  return mergeParts(THREE, parts);
}

/** A timber survey stake with a small flag; the flag colour rides in instanceColor. */
export function surveyStakeGeometry(THREE) {
  return mergeParts(THREE, [
    cylinder(THREE, { rTop: 0.02, rBottom: 0.03, y0: 0, y1: 1, segments: 5, part: PART_FIXED }),
    pennant(THREE, { poleX: 0, y0: 0.7, y1: 0.98, length: 0.42, part: PART_FIXED }),
    box(THREE, { w: 0.1, d: 0.1, y0: 0, y1: 0.05, part: PART_FIXED }),
  ]);
}

/**
 * The survey stake as the far tier draws it: a low band round the base and a
 * single tall fin above it, so one instance is legible at the distance where
 * the detailed stake's own pin is a sub-pixel dot.
 *
 * This exists because demotion used to be silent (Z-272). A building pushed to
 * the far tier lost every prop except the baseline ghost and the reader's own
 * note pins -- so a repository whose delta layer was switched on looked the
 * same whether a hundred changed files were near the camera or all of them were
 * over the horizon. The fin is the same meaning at a hundred metres: a marked
 * site. The white fin is painted rather than an instance colour, because the far
 * tier is a plain box by default (see the material comment in `city.js`); a
 * far-tier mesh that DID need per-instance colour would have to be declared
 * somewhere this file cannot reach, so the delta's added/unchanged distinction
 * stays a detailed-tier fact and the far tier says only "a stake is here".
 *
 * X/Z in [-0.5, 0.5], Y in [0, 1]; the caller scales it with the footprint.
 */
export function surveyStakeFarGeometry(THREE) {
  return mergeColouredParts(THREE, [
    paint(THREE, box(THREE, { w: 1, d: 1, y0: 0, y1: 0.1, part: PART_FIXED }), [0.62, 0.64, 0.68]),
    paint(THREE, box(THREE, { w: 0.1, d: 0.1, y0: 0.05, y1: 1, part: PART_FIXED }), [0.74, 0.76, 0.8]),
    paint(THREE, tag(new THREE.ConeGeometry(0.3, 0.42, 4).translate(0, 0.79, 0), PART_FIXED, 0.58, 1), [0.98, 0.98, 0.98]),
  ]);
}

/**
 * A NOTICE board with no board: the same two posts and a small head, in the
 * far tier's vocabulary.
 *
 * The far-tier form of the CODEOWNERS drift notice (Z-272). What the board
 * SAID is a three-line claim that does not survive at 400 m; what it MEANS --
 * someone marked this plot, and it is not the obvious person -- does. A red
 * head on two posts is that.
 *
 * Metres, at the origin, so the caller places it at a plot corner exactly as
 * the detailed notice is placed.
 */
export function ownerNoticeFarGeometry(THREE) {
  return mergeColouredParts(THREE, [
    paint(THREE, cylinder(THREE, { rTop: 0.05, rBottom: 0.06, y0: 0, y1: 1.4, x: -0.45, segments: 4, part: PART_FIXED }), POST),
    paint(THREE, cylinder(THREE, { rTop: 0.05, rBottom: 0.06, y0: 0, y1: 1.4, x: 0.45, segments: 4, part: PART_FIXED }), POST),
    paint(THREE, box(THREE, { w: 1.1, d: 0.08, y0: 0.85, y1: 1.5, part: PART_FIXED }), [0.85, 0.25, 0.3]),
  ]);
}

/**
 * A wireframe band round the base, at the far tier's scale.
 *
 * The hub collar's meaning is a band round the shaft, and a band is all it
 * needs to stay meaning at 300 m: the steel section is a detail, "this file is
 * imported by many and imports many" is the signal (Z-272). X/Z in [-0.5, 0.5]
 * with the same overhang the detailed collar has, Y in [0, 1], scaled by the
 * caller.
 */
export function hubCollarFarGeometry(THREE) {
  const o = 0.53;
  const t = 0.06;
  return mergeParts(THREE, [
    box(THREE, { w: o * 2, d: t, x: 0, z: o - t / 2, y0: 0, y1: 1, part: PART_FIXED }),
    box(THREE, { w: o * 2, d: t, x: 0, z: -o + t / 2, y0: 0, y1: 1, part: PART_FIXED }),
    box(THREE, { w: t, d: o * 2, x: o - t / 2, z: 0, y0: 0, y1: 1, part: PART_FIXED }),
    box(THREE, { w: t, d: o * 2, x: -o + t / 2, z: 0, y0: 0, y1: 1, part: PART_FIXED }),
  ]);
}

/** A notice board on two posts. */
export function ownerNoticeGeometry(THREE) {
  const PURPLE = [0.55, 0.36, 0.9];
  return mergeColouredParts(THREE, [
    paint(THREE, cylinder(THREE, { rTop: 0.035, rBottom: 0.04, y0: 0, y1: 2.0, x: -0.45, segments: 5, part: PART_FIXED }), POST),
    paint(THREE, cylinder(THREE, { rTop: 0.035, rBottom: 0.04, y0: 0, y1: 2.0, x: 0.45, segments: 5, part: PART_FIXED }), POST),
    paint(THREE, box(THREE, { w: 1.1, d: 0.05, y0: 1.2, y1: 2.05, part: PART_FIXED }), PURPLE),
    paint(THREE, box(THREE, { w: 0.8, d: 0.06, y0: 1.72, y1: 1.84, part: PART_FIXED }), WHITE),
    paint(THREE, box(THREE, { w: 0.6, d: 0.06, y0: 1.46, y1: 1.56, part: PART_FIXED }), WHITE),
  ]);
}

/** A map pin: a sphere on a needle, ~1 unit tall. */
export function notePinGeometry(THREE) {
  return mergeParts(THREE, [
    cylinder(THREE, { rTop: 0.03, rBottom: 0.005, y0: 0, y1: 0.7, segments: 6, part: PART_FIXED }),
    tag(new THREE.SphereGeometry(0.18, 12, 8).translate(0, 0.82, 0), PART_FIXED, 0.64, 1.0),
  ]);
}

const EMBER = [1.0, 0.42, 0.08];

/**
 * A smoke plume: low-poly puffs rising and drifting from an ember glow, dark
 * at the source and paler as the smoke thins. Unit scale, y 0..1, seated on
 * the roof by the caller -- it reads from any distance, where soot on a wall
 * would sit inside one form's setback and float off another's.
 */
export function smokePlumeGeometry(THREE) {
  const puffs = [
    // [x, y, z, radius, grey]
    [0, 0.12, 0, 0.14, 0.06],
    [0.05, 0.3, 0.02, 0.17, 0.1],
    [0.13, 0.5, -0.02, 0.2, 0.16],
    [0.24, 0.7, 0.03, 0.22, 0.24],
    [0.37, 0.88, 0, 0.2, 0.33],
  ];
  const parts = [paint(THREE, tag(new THREE.OctahedronGeometry(0.11, 0).translate(0, 0.06, 0), PART_FIXED, 0, 0.17), EMBER)];
  for (const [x, y, z, r, g] of puffs) {
    const puff = new THREE.IcosahedronGeometry(r, 1);
    puff.translate(x, y, z);
    parts.push(paint(THREE, tag(puff, PART_FIXED, y - r, y + r), [g, g * 0.96, g * 0.92]));
  }
  return mergeColouredParts(THREE, parts);
}

/** A flat disc standing `y0..y1` above the road. */
function patch(THREE, { radius, y0 = 0, y1, x, z, segments = 16 }) {
  return cylinder(THREE, { rTop: radius, rBottom: radius, y0, y1, x, z, segments, part: PART_FIXED });
}

/**
 * Two potholes and a crack, ringed in hazard yellow so they read from the air.
 * Raised a hand's width off the road: the district plate lies 3 cm above the
 * plinth, and anything flush with it disappears into it at range.
 */
export function potholeGeometry(THREE) {
  const RIM = [0.95, 0.8, 0.2];
  const HOLE = [0.03, 0.03, 0.035];
  return mergeColouredParts(THREE, [
    paint(THREE, patch(THREE, { radius: 0.7, y1: 0.12, x: 0, z: 0 }), RIM),
    paint(THREE, patch(THREE, { radius: 0.52, y1: 0.14, x: 0, z: 0 }), HOLE),
    paint(THREE, patch(THREE, { radius: 0.44, y1: 0.12, x: 1.05, z: 0.4, segments: 12 }), RIM),
    paint(THREE, patch(THREE, { radius: 0.3, y1: 0.14, x: 1.05, z: 0.4, segments: 12 }), HOLE),
    paint(THREE, box(THREE, { w: 1.0, d: 0.1, y0: 0, y1: 0.13, x: 0.5, z: -0.45, part: PART_FIXED }), HOLE),
  ]);
}

/** An orange code-violation notice on a single post, a white rule across it. */
export function codeNoticeGeometry(THREE) {
  const NOTICE = [1.0, 0.56, 0.1];
  return mergeColouredParts(THREE, [
    paint(THREE, cylinder(THREE, { rTop: 0.04, rBottom: 0.05, y0: 0, y1: 2.2, segments: 5, part: PART_FIXED }), POST),
    paint(THREE, box(THREE, { w: 0.9, d: 0.05, y0: 1.45, y1: 2.35, part: PART_FIXED }), NOTICE),
    paint(THREE, box(THREE, { w: 0.62, d: 0.06, y0: 1.95, y1: 2.05, part: PART_FIXED }), WHITE),
    paint(THREE, box(THREE, { w: 0.62, d: 0.06, y0: 1.7, y1: 1.78, part: PART_FIXED }), WHITE),
    paint(THREE, box(THREE, { w: 0.14, d: 0.06, y0: 1.53, y1: 1.63, part: PART_FIXED }), [0.1, 0.1, 0.1]),
  ]);
}

/** A red warning lamp on a mast, ~1 unit tall: a defect-prone file. */
export function defectLampGeometry(THREE) {
  const LAMP = [1.0, 0.16, 0.2];
  return mergeColouredParts(THREE, [
    paint(THREE, cylinder(THREE, { rTop: 0.025, rBottom: 0.035, y0: 0, y1: 0.62, segments: 6, part: PART_FIXED }), POST),
    paint(THREE, cylinder(THREE, { rTop: 0.12, rBottom: 0.12, y0: 0.6, y1: 0.66, segments: 10, part: PART_FIXED }), POST),
    paint(THREE, tag(new THREE.SphereGeometry(0.15, 12, 8).translate(0, 0.8, 0), PART_FIXED, 0.65, 0.95), LAMP),
    paint(THREE, cylinder(THREE, { rTop: 0.02, rBottom: 0.05, y0: 0.94, y1: 1.0, segments: 6, part: PART_FIXED }), POST),
  ]);
}

/** A steel collar around the shaft, a hair proud of each face. */
export function hubCollarGeometry(THREE) {
  const o = 0.53; // overhang past the facade so the band is never z-fighting it
  const t = 0.04;
  return mergeParts(THREE, [
    box(THREE, { w: o * 2, d: t, x: 0, z: o - t / 2, y0: 0, y1: 1, part: PART_FIXED }),
    box(THREE, { w: o * 2, d: t, x: 0, z: -o + t / 2, y0: 0, y1: 1, part: PART_FIXED }),
    box(THREE, { w: t, d: o * 2, x: o - t / 2, z: 0, y0: 0, y1: 1, part: PART_FIXED }),
    box(THREE, { w: t, d: o * 2, x: -o + t / 2, z: 0, y0: 0, y1: 1, part: PART_FIXED }),
  ]);
}

/** One yellow tag on a string, hung flat against a facade facing +Z. */
export function debtTagGeometry(THREE) {
  const YELLOW = [1.0, 0.83, 0.2];
  const INK = [0.18, 0.16, 0.1];
  return mergeColouredParts(THREE, [
    paint(THREE, box(THREE, { w: 0.02, d: 0.02, y0: 0.62, y1: 0.9, part: PART_FIXED }), INK),
    paint(THREE, box(THREE, { w: 0.62, d: 0.03, y0: 0, y1: 0.64, part: PART_FIXED }), YELLOW),
    paint(THREE, box(THREE, { w: 0.42, d: 0.035, y0: 0.38, y1: 0.44, part: PART_FIXED }), INK),
    paint(THREE, box(THREE, { w: 0.32, d: 0.035, y0: 0.22, y1: 0.27, part: PART_FIXED }), INK),
  ]);
}

/**
 * The debt a file has accumulated, as haze rather than as a count.
 *
 * One marker and forty are the same building to a `debt > 0` test, and forty
 * TODOs in one file is a different building from one. Four stacked rings,
 * each smaller and taller than the last, read as a plume whose spread and
 * height the caller scales by the marker count -- so the honest quantity is on
 * the ground instead of only in a report. Unit X/Z in [-0.5, 0.5], Y in [0, 1].
 */
export function debtHazeGeometry(THREE) {
  const parts = [];
  const rings = 4;
  for (let i = 0; i < rings; i += 1) {
    const t = i / rings;
    const radius = 0.5 - t * 0.16;
    parts.push(paint(
      THREE,
      cylinder(THREE, {
        rTop: radius,
        rBottom: radius,
        y0: 0.06 + t * 0.16,
        y1: 0.42 + t * 0.19,
        segments: 12,
        part: PART_FIXED,
      }),
      [0.92 - t * 0.35, 0.84 - t * 0.42, 0.42 - t * 0.3]
    ));
  }
  return mergeColouredParts(THREE, parts);
}

/**
 * A pin at one marker's own source line: a spike, a numbered cap and a small
 * card facing the street, so a TODO has a place rather than a number. Metres,
 * at the origin, the caller placing it along the footprint it belongs to.
 */
export function debtPinGeometry(THREE) {
  const YELLOW = [1.0, 0.83, 0.2];
  const INK = [0.16, 0.15, 0.12];
  return mergeColouredParts(THREE, [
    paint(THREE, box(THREE, { w: 0.34, d: 0.34, y0: 0, y1: 0.06, part: PART_FIXED }), INK),
    paint(THREE, cylinder(THREE, { rTop: 0.03, rBottom: 0.045, y0: 0.06, y1: 1.05, segments: 6, part: PART_FIXED }), INK),
    paint(THREE, cylinder(THREE, { rTop: 0.1, rBottom: 0.1, y0: 1.0, y1: 1.08, segments: 10, part: PART_FIXED }), YELLOW),
    paint(THREE, box(THREE, { w: 0.46, d: 0.04, y0: 0.5, y1: 0.86, z: 0.04, part: PART_FIXED }), YELLOW),
    paint(THREE, box(THREE, { w: 0.3, d: 0.05, y0: 0.7, y1: 0.75, z: 0.05, part: PART_FIXED }), INK),
    paint(THREE, box(THREE, { w: 0.22, d: 0.05, y0: 0.58, y1: 0.63, z: 0.05, part: PART_FIXED }), INK),
  ]);
}

/**
 * A metre of kerb: unit X in [-0.5, 0.5] so the caller stretches it lengthwise
 * while the height and thickness stay real, which is the whole reason a
 * district edge is drawn as many short pieces rather than as one frame scaled
 * by a rect that can be five to one.
 */
export function kerbSegmentGeometry(THREE) {
  const STONE = [0.62, 0.63, 0.66];
  return mergeColouredParts(THREE, [
    paint(THREE, box(THREE, { w: 1, d: 0.44, y0: 0, y1: 0.16, part: PART_FIXED }), STONE),
    paint(THREE, box(THREE, { w: 0.995, d: 0.3, y0: 0.16, y1: 0.2, part: PART_FIXED }), [0.78, 0.79, 0.82]),
  ]);
}

/**
 * The same kerb with the diagonal hatching a zone of pain is painted on: a
 * stable, concrete folder that everything leans on and nothing in it bends.
 * Unit X in [-0.5, 0.5], Y and Z in metres.
 */
export function hazardKerbGeometry(THREE) {
  const PAINT = [0.98, 0.94, 0.9];
  const parts = [
    paint(THREE, box(THREE, { w: 1, d: 0.5, y0: 0, y1: 0.2, part: PART_FIXED }), [0.86, 0.16, 0.24]),
  ];
  // Four slashes across the unit length, so a stretched piece repeats rather
  // than smearing one long stripe.
  for (let i = 0; i < 4; i += 1) {
    parts.push(paint(
      THREE,
      strut(THREE, [-0.42 + i * 0.21, 0.2, -0.24], [-0.21 + i * 0.21, 0.2, 0.24], 0.13),
      PAINT
    ));
  }
  return mergeColouredParts(THREE, parts);
}
