/**
 * The architect's signals, drawn as things a building site actually has.
 *
 * Each prop answers "what is wrong with this building?" in the vocabulary of
 * construction rather than of a dashboard, and each maps to exactly one rule in
 * `analyzer/health.py` -- nothing here is decoration:
 *
 *   hazardBarrierGeometry  striped jersey barriers ringing the plot: a hotspot,
 *                          large and constantly being dug up. Unit X/Z is the
 *                          building's footprint (scaled per instance), Y is in
 *                          metres, so a barrier is waist-high on any building.
 *   rakingShoreGeometry    raking shores -- the timber/steel braces propped
 *                          against a wall that can no longer carry itself: an
 *                          oversized file. Scaled by the building's own
 *                          instance matrix, so X/Z in [-0.5, 0.5], Y in [0, 1].
 *   vacantBoardGeometry    a boarded-up entrance and a vacancy sign on a post:
 *                          an orphan candidate nobody imports. Unit X/Z is the
 *                          footprint, Y in metres.
 *   cyclePennantGeometry   a rooftop mast and a long pennant; every member of
 *                          one import cycle flies the same colour. Uniform
 *                          scale, y 0..~1.
 *
 * The two signals that are about a file's history rather than its structure:
 *
 *   zombieMarkGeometry     a plot with nothing on it: a low kerb, a bare slab
 *                          and a leaning board. A zombie is old, imported by
 *                          nobody, covered by no test and not a way in, and
 *                          the legend's own words for it are that a dead
 *                          building has no form to give it -- so this is the
 *                          form: the ground, and a sign saying why. X/Z is the
 *                          footprint (scaled per instance), Y in metres.
 *   revertMarkGeometry     a counterweight and a hook on the roof: this much of
 *                          the file's history was taken back. Uniform scale,
 *                          y 0..1, on the roof.
 *
 * The three far-tier forms below exist because a demoted building used to lose
 * every prop silently (Z-272). Each one is the same signal in four boxes:
 *
 *   hazardBarrierFarGeometry   four short posts with a stripe, so a cordoned
 *                              plot still reads as cordoned at 300 m. X/Z is
 *                              the footprint, Y in metres.
 *   zombieMarkFarGeometry      a low grey cap on the plot with one leaning
 *                              board: the "nothing here any more" form. X/Z is
 *                              the footprint, Y in metres.
 *   revertMarkFarGeometry      a single rail along the roof, tilted: the
 *                              "this much was taken back" form. Unit scale,
 *                              y 0..1, on the roof.
 */

import {
  PART_CROWN,
  PART_FIXED,
  box,
  cylinder,
  mergeColouredParts,
  mergeParts,
  paint,
  pennant,
  tag,
} from '../primitives.js';

const ORANGE = [1.0, 0.45, 0.12];
const WHITE = [0.96, 0.95, 0.9];
const CONCRETE = [0.72, 0.72, 0.7];

/** A thin box between two points: the one diagonal member the kit lacks. */
function brace(THREE, from, to, w) {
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

/**
 * The far tier's cordon: four posts and a rail, in unit-footprint X/Z.
 *
 * The detailed barrier is 40 triangles of striped jersey barrier; at 300 m that
 * is a smudge on the plate, and a smudge is not the same as "this plot is shut".
 * A rail at chest height with an orange stripe on it is, and it is six boxes
 * instead of forty triangles. A barrier with no far form was one of the losses
 * Z-272 was about.
 */
export function hazardBarrierFarGeometry(THREE) {
  const parts = [];
  const e = 0.58;
  const h = 2.2;
  for (const [px, pz] of [[-e, -e], [e, -e], [-e, e], [e, e]]) {
    parts.push(paint(THREE, box(THREE, { w: 0.12, d: 0.12, x: px, z: pz, y0: 0, y1: h, part: PART_FIXED }), [0.35, 0.36, 0.38]));
  }
  for (const z of [-e, e]) {
    parts.push(paint(THREE, box(THREE, { w: e * 2, d: 0.07, y0: h * 0.62, y1: h * 0.62 + 0.34, z, part: PART_FIXED }), ORANGE));
  }
  for (const x of [-e, e]) {
    parts.push(paint(THREE, box(THREE, { w: 0.07, d: e * 2, x, y0: h * 0.62, y1: h * 0.62 + 0.34, part: PART_FIXED }), ORANGE));
  }
  return mergeColouredParts(THREE, parts);
}

/**
 * The far tier's cleared plot: a grey cap and one leaning board.
 *
 * A zombie's legend row says a dead building has no form to give it, so the
 * near tier draws the ground and a sign. From three hundred metres the sign is
 * the whole message and it is one pixel, so what survives is the part that is
 * about the ground: a flat cap the plot's own plate does not have, and a board
 * at an angle so it catches light differently from the box it replaces.
 */
export function zombieMarkFarGeometry(THREE) {
  return mergeColouredParts(THREE, [
    paint(THREE, box(THREE, { w: 1, d: 1, y0: 0, y1: 0.5, part: PART_FIXED }), [0.4, 0.41, 0.44]),
    paint(THREE, box(THREE, { w: 0.06, d: 0.5, x: 0.2, y0: 0.5, y1: 2.6, part: PART_FIXED }), [0.62, 0.63, 0.66]),
  ]);
}

/**
 * The far tier's revert mark: one tilted rail instead of a hook and jib.
 *
 * A roof rail at 30 degrees is "something came down off this" at any distance;
 * a counterweight and a cable are not. Unit scale, y 0..1, seated on the roof.
 */
export function revertMarkFarGeometry(THREE) {
  return mergeColouredParts(THREE, [
    paint(THREE, tag(new THREE.BoxGeometry(0.16, 0.16, 3.4).applyMatrix4(new THREE.Matrix4().makeRotationX(0.5)), PART_FIXED, 0.1, 0.9), [0.95, 0.2, 0.33]),
    paint(THREE, box(THREE, { w: 0.4, d: 0.4, y0: 0, y1: 0.12, part: PART_FIXED }), [0.4, 0.4, 0.42]),
  ]);
}

/**
 * A ring of striped barriers just outside the footprint, with a gap on each
 * side the way a real cordon leaves a gate. Alternating orange and white
 * segments on a concrete foot; ~0.9 m tall.
 */
export function hazardBarrierGeometry(THREE) {
  const parts = [];
  const edge = 0.6; // outside the plot's own half-width of 0.5
  const segments = 5;
  const thick = 0.035;
  for (const side of [0, 1, 2, 3]) {
    for (let i = 0; i < segments; i++) {
      if (i === 2) continue; // the gate
      const t0 = -edge + (2 * edge * i) / segments;
      const t1 = t0 + (2 * edge) / segments - 0.02;
      const mid = (t0 + t1) / 2;
      const len = t1 - t0;
      const along = side % 2 === 0;
      const offset = side < 2 ? edge : -edge;
      const place = (g) => {
        if (along) g.translate(mid, 0, offset);
        else g.translate(offset, 0, mid);
        return g;
      };
      const w = along ? len : thick;
      const d = along ? thick : len;
      parts.push(paint(THREE, place(box(THREE, { w: along ? w : w * 1.6, d: along ? d * 1.6 : d, y0: 0, y1: 0.18, part: PART_FIXED })), CONCRETE));
      parts.push(paint(THREE, place(box(THREE, { w, d, y0: 0.18, y1: 0.9, part: PART_FIXED })), (i + side) % 2 ? WHITE : ORANGE));
    }
  }
  // A warning lamp on each corner post.
  for (const [x, z] of [[edge, edge], [-edge, edge], [edge, -edge], [-edge, -edge]]) {
    parts.push(paint(THREE, cylinder(THREE, { rTop: 0.02, rBottom: 0.025, y0: 0, y1: 1.3, x, z, segments: 6, part: PART_FIXED }), WHITE));
    parts.push(paint(THREE, tag(new THREE.SphereGeometry(0.05, 8, 4).translate(x, 1.35, z), PART_FIXED, 1.3, 1.4), ORANGE));
  }
  return mergeColouredParts(THREE, parts);
}

/**
 * Two raking shores on every face: a heavy diagonal raker from a sole plate
 * on the ground up to a wall plate at ~40% height, with a needle strut and a
 * wall plate so it reads as bracing rather than as a stray line.
 */
export function rakingShoreGeometry(THREE) {
  const parts = [];
  const reach = 0.22;
  for (const side of [0, 1, 2, 3]) {
    for (const t of [-0.26, 0.26]) {
      const rot = (p) => {
        const [x, y, z] = p;
        switch (side) {
          case 0: return [t + x, y, 0.5 + z];
          case 1: return [t + x, y, -0.5 - z];
          case 2: return [0.5 + z, y, t + x];
          default: return [-0.5 - z, y, t + x];
        }
      };
      parts.push(brace(THREE, rot([0, 0, reach]), rot([0, 0.42, 0.005]), 0.035));
      parts.push(brace(THREE, rot([0, 0, reach * 0.55]), rot([0, 0.22, 0.005]), 0.025));
      // Wall plate and sole plate.
      parts.push(brace(THREE, rot([0, 0.1, 0.004]), rot([0, 0.46, 0.004]), 0.03));
      parts.push(brace(THREE, rot([0, 0.005, 0.0]), rot([0, 0.005, reach + 0.03]), 0.04));
    }
  }
  return mergeParts(THREE, parts);
}

/**
 * A boarded-up entrance on the front face (two crossed planks over a
 * plywood panel) and a vacancy board on a post by the kerb.
 */
export function vacantBoardGeometry(THREE) {
  const PLY = [0.78, 0.63, 0.42];
  const PLANK = [0.55, 0.4, 0.25];
  const SIGN = [0.92, 0.9, 0.82];
  const POST = [0.35, 0.35, 0.38];
  const front = 0.5 + 0.012;
  return mergeColouredParts(THREE, [
    paint(THREE, box(THREE, { w: 0.32, d: 0.02, y0: 0, y1: 2.6, z: front, part: PART_FIXED }), PLY),
    paint(THREE, brace(THREE, [-0.15, 0.2, front + 0.015], [0.15, 2.4, front + 0.015], 0.05), PLANK),
    paint(THREE, brace(THREE, [0.15, 0.2, front + 0.02], [-0.15, 2.4, front + 0.02], 0.05), PLANK),
    paint(THREE, cylinder(THREE, { rTop: 0.02, rBottom: 0.02, y0: 0, y1: 2.4, x: 0.4, z: 0.66, segments: 6, part: PART_FIXED }), POST),
    paint(THREE, box(THREE, { w: 0.34, d: 0.02, y0: 1.5, y1: 2.3, x: 0.4, z: 0.68, part: PART_FIXED }), SIGN),
    // A red band across the sign, which is all a sign needs to say "vacant".
    paint(THREE, box(THREE, { w: 0.35, d: 0.025, y0: 1.8, y1: 1.98, x: 0.4, z: 0.68, part: PART_FIXED }), [0.85, 0.2, 0.18]),
  ]);
}

/** A rooftop mast with a long swallow-tail pennant, ~1 unit tall. */
export function cyclePennantGeometry(THREE) {
  return mergeParts(THREE, [
    box(THREE, { w: 0.12, d: 0.12, y0: 0, y1: 0.03, part: PART_FIXED }),
    cylinder(THREE, { rTop: 0.012, rBottom: 0.02, y0: 0.02, y1: 1.0, segments: 6, part: PART_FIXED }),
    tag(new THREE.SphereGeometry(0.03, 6, 4).translate(0, 1.01, 0), PART_FIXED, 0.98, 1.04),
    pennant(THREE, { poleX: 0, y0: 0.7, y1: 0.97, length: 0.55, part: PART_FIXED }),
    pennant(THREE, { poleX: 0, y0: 0.56, y1: 0.7, length: 0.3, part: PART_FIXED }),
  ]);
}

/**
 * A plot with nothing on it.
 *
 * The legend says a zombie is "drawn as nothing: a dead building has no form
 * to give it", which is the right instinct and the wrong drawing: an empty
 * plot is indistinguishable from a gap in the layout. So the mark is the
 * ground -- a kerb round the footprint and a bare slab where the building is
 * not -- plus a board on a leaning post. Unit X/Z is the footprint, Y in
 * metres, so a zombie on a tower-sized plot is a big empty yard and a zombie
 * on a shed's plot is a small one.
 */
export function zombieMarkGeometry(THREE) {
  const KERB = [0.55, 0.55, 0.58];
  const SLAB = [0.3, 0.3, 0.32];
  const BOARD = [0.86, 0.84, 0.78];
  const INK = [0.18, 0.17, 0.15];
  const edge = 0.56; // just outside the plot's own half-width of 0.5
  return mergeColouredParts(THREE, [
    paint(THREE, box(THREE, { w: edge * 2, d: 0.06, y0: 0, y1: 0.22, z: edge - 0.03, part: PART_FIXED }), KERB),
    paint(THREE, box(THREE, { w: edge * 2, d: 0.06, y0: 0, y1: 0.22, z: -edge + 0.03, part: PART_FIXED }), KERB),
    paint(THREE, box(THREE, { w: 0.06, d: edge * 2, y0: 0, y1: 0.22, x: edge - 0.03, part: PART_FIXED }), KERB),
    paint(THREE, box(THREE, { w: 0.06, d: edge * 2, y0: 0, y1: 0.22, x: -edge + 0.03, part: PART_FIXED }), KERB),
    paint(THREE, box(THREE, { w: 0.94, d: 0.94, y0: 0, y1: 0.05, part: PART_FIXED }), SLAB),
    // A post that leans, because a sign over a vacant plot is never straight.
    paint(THREE, brace(THREE, [-0.4, 0.05, 0.4], [-0.44, 2.5, 0.36], 0.07), [0.4, 0.4, 0.42]),
    paint(THREE, box(THREE, { w: 0.72, d: 0.05, y0: 1.35, y1: 2.2, x: -0.4, z: 0.4, part: PART_FIXED }), BOARD),
    paint(THREE, box(THREE, { w: 0.5, d: 0.06, y0: 1.95, y1: 2.06, x: -0.4, z: 0.4, part: PART_FIXED }), INK),
    paint(THREE, box(THREE, { w: 0.42, d: 0.06, y0: 1.74, y1: 1.85, x: -0.4, z: 0.4, part: PART_FIXED }), INK),
    paint(THREE, box(THREE, { w: 0.5, d: 0.06, y0: 1.53, y1: 1.64, x: -0.4, z: 0.4, part: PART_FIXED }), INK),
  ]);
}

/**
 * A hook block hung over a counterweight on the roof: the fire record's other
 * half, the share of a file's commits whose subject says the change was undone.
 *
 * The exact inverse question to smoke, and the vocabulary has to be the inverse
 * too: a hoist that has been winched back up. ~1 unit tall, seated on the roof
 * by the caller, the instance colour carrying the ratio.
 */
export function revertMarkGeometry(THREE) {
  const IRON = [0.44, 0.45, 0.48];
  const IRON_LIGHT = [0.68, 0.69, 0.72];
  const WEIGHT = [0.36, 0.37, 0.4];
  return mergeColouredParts(THREE, [
    paint(THREE, box(THREE, { w: 0.42, d: 0.42, y0: 0, y1: 0.05, part: PART_FIXED }), WEIGHT),
    // The gantry the hook runs in: two posts and a head beam.
    paint(THREE, box(THREE, { w: 0.05, d: 0.05, x: -0.16, y0: 0.05, y1: 0.9, part: PART_FIXED }), IRON),
    paint(THREE, box(THREE, { w: 0.05, d: 0.05, x: 0.16, y0: 0.05, y1: 0.9, part: PART_FIXED }), IRON),
    paint(THREE, box(THREE, { w: 0.42, d: 0.07, y0: 0.9, y1: 0.95, part: PART_CROWN }), IRON_LIGHT),
    paint(THREE, box(THREE, { w: 0.02, d: 0.02, y0: 0.66, y1: 0.9, part: PART_CROWN }), IRON),
    // The hook block, and the counterweight it has been winched back against.
    paint(THREE, box(THREE, { w: 0.16, d: 0.12, y0: 0.56, y1: 0.66, part: PART_CROWN }), IRON_LIGHT),
    paint(THREE, box(THREE, { w: 0.07, d: 0.05, y0: 0.5, y1: 0.56, part: PART_CROWN }), IRON),
    paint(THREE, box(THREE, { w: 0.13, d: 0.13, x: 0.16, y0: 0.2, y1: 0.56, part: PART_CROWN }), WEIGHT),
  ]);
}
