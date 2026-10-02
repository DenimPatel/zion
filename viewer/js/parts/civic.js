/**
 * Civic and landmark detail: the forms a repository reads as public buildings
 * and public furniture rather than as offices.
 *
 * A town hall, a grain silo, a monument, a downtown spire and a bus-factor
 * flag are the archetypes whose silhouette is doing all the talking -- an
 * office tower can be a box with a good wall shader, but a monument that is a
 * box is just a box. These builders spend the same kind of construction detail
 * the City Hall landmark spends on its own massing, at a fraction of the
 * triangle budget, so the few tiles the city means as civic actually read that
 * way from a street away.
 *
 * The plaza's furniture lives here too, because it is the same question asked
 * at a different scale: what a city puts in public so a reader can see a number
 * without opening a report. A crate on the quay (harbourCrateGeometry), a
 * survey mast carrying a folder's health grade (gradeMastGeometry), a column in
 * the census (censusColumnGeometry) and the pin that plots one folder on the
 * main sequence (mainSequenceDotGeometry).
 *
 * Every builder still lives in the unit box the massing primitives do: X and Z
 * in [-0.5, 0.5], Y in [0, 1], scaled per instance by (width, height, depth).
 * The PART_BODY fraction is the load-bearing number -- `WINDOWED` in `city.js`
 * gates the whole window pass on the archetype and the facade sizes its rows
 * from the body span -- so each body top is preserved exactly as `shapes.js`
 * had it: town halls stop at 0.6, silos and monuments at 0.86. Ornament rides
 * above that as PART_FIXED, PART_SETBACK or PART_CROWN and is free to move.
 *
 * The antenna is the one prop that exceeds the unit box (mast to y = 1.5):
 * its caller scales it by (spread, max(4, spread * 3), spread) and plants it
 * at a roofline, so its vertical extents are measured against that scale.
 */

import {
  PART_BODY,
  PART_CROWN,
  PART_FIXED,
  PART_PODIUM,
  PART_SETBACK,
  box,
  cylinder,
  dome,
  gable,
  mergeColouredParts,
  mergeParts,
  obelisk,
  paint,
  paintByPart,
  pennant,
  tag,
} from '../primitives.js';

export function townHallGeometry(THREE, options = {}) {
  const mid = Boolean(options.mid);
  // Five finishes inside one material. The archetype's own gold -- the colour
  // the Keys panel shows -- stays the base, and each zone is a multiplier over
  // it, the way `createCityHall` separates its stone from its trim, its roof and
  // its glass. Without that separation a town hall was a single flat colour and
  // read as a gold office block, which is exactly what it must not read as.
  const STONE = [0.8, 0.77, 0.7];
  const TRIM = [1.0, 0.98, 0.92];
  const ROOF = [0.5, 0.38, 0.26];
  const GLASS = [0.15, 0.18, 0.24];
  const DARK = [0.26, 0.23, 0.2];
  const GOLD = [1.0, 0.9, 0.55];
  const stone = (g) => paint(THREE, g, STONE);
  const trim = (g) => paint(THREE, g, TRIM);
  const roof = (g) => paint(THREE, g, ROOF);
  const glass = (g) => paint(THREE, g, GLASS);
  const dark = (g) => paint(THREE, g, DARK);
  const gold = (g) => paint(THREE, g, GOLD);

  const parts = [];

  // The podium: the reserved footprint and its skirt.
  const podium = stone(box(THREE, { w: 1.0, d: 1.0, y0: 0, y1: 0.05, part: PART_PODIUM }));
  const skirt = trim(box(THREE, { w: 0.88, d: 0.88, y0: 0.04, y1: 0.12, part: PART_FIXED }));
  parts.push(podium, skirt);

  // CRITICAL: the real massing with its top at y = 0.6. `WINDOWED` gates the
  // window pass on this archetype and the facade lays its rows out over the body
  // span, so this one number must not move.
  const massing = stone(box(THREE, { w: 0.78, d: 0.78, y0: 0.12, y1: 0.6, part: PART_BODY }));
  parts.push(massing);

  // A broad flight up to the front, each tread climbing toward the massing, so
  // the entrance reads as approached rather than as a wall with a hole in it.
  // Kept PART_FIXED: a staircase that lifted off its own steps under the
  // per-instance displacement would be a bug, not silhouette variety.
  for (let i = 0; i < 3; i += 1) {
    const y0 = 0.05 + i * 0.024;
    parts.push(trim(box(THREE, {
      w: 0.9 - i * 0.06,
      d: 0.07,
      z: -0.465 + i * 0.028,
      y0,
      y1: y0 + 0.026,
      part: PART_FIXED,
    })));
  }

  // The colonnade: six shafts standing proud of the body's front wall, with the
  // depth of the portico carried by bases and capitals rather than implied by
  // one flat box. The shafts are the pieces the eye counts, so they are the ones
  // worth their triangles -- and, being the pieces the eye counts, they are the
  // ones the mid tier keeps.
  const portico = [];
  for (let i = 0; i < 6; i += 1) {
    const x = (i - 2.5) * 0.132;
    portico.push(
      trim(cylinder(THREE, {
        rTop: 0.026, rBottom: 0.03, x, z: -0.42, y0: 0.15, y1: 0.58, segments: 6, part: PART_FIXED,
      })),
      trim(box(THREE, { w: 0.07, d: 0.07, x, z: -0.42, y0: 0.12, y1: 0.15, part: PART_FIXED })),
      trim(box(THREE, { w: 0.075, d: 0.075, x, z: -0.42, y0: 0.58, y1: 0.62, part: PART_FIXED }))
    );
  }

  // Flanks: pilasters to set the rhythm of the wall. The windows themselves are
  // left to the facade shader, which already lays its rows out over the body
  // span from the file's own floor count -- adding geometric openings on top of
  // that would fight the painted ones.
  for (const sx of [-1, 1]) {
    for (const z of [-0.24, 0, 0.24]) {
      parts.push(trim(box(THREE, {
        w: 0.03, d: 0.06, x: sx * 0.395, z, y0: 0.12, y1: 0.6, part: PART_FIXED,
      })));
    }
  }

  // Corner quoins: an alternating stack on each corner, the detail that makes a
  // masonry corner read as bonded rather than as two planes meeting.
  for (const sx of [-1, 1]) {
    for (const sz of [-1, 1]) {
      for (let i = 0; i < 3; i += 1) {
        const y0 = 0.14 + i * 0.146;
        parts.push(trim(box(THREE, {
          w: 0.05, d: 0.05, x: sx * 0.374, z: sz * 0.374, y0, y1: y0 + 0.062, part: PART_FIXED,
        })));
      }
    }
  }

  // Entablature: architrave, frieze and a cornice that overhangs -- the
  // horizontal band that ties the portico back into the massing.
  const entablature = [
    trim(box(THREE, { w: 0.92, d: 0.84, y0: 0.62, y1: 0.66, part: PART_FIXED })),
    trim(box(THREE, { w: 0.88, d: 0.8, y0: 0.66, y1: 0.7, part: PART_FIXED })),
    trim(box(THREE, { w: 0.96, d: 0.9, y0: 0.7, y1: 0.74, part: PART_FIXED })),
  ];
  parts.push(...entablature);

  // A balustrade around the roof: rail on all four sides, posts along the two
  // long ones. From above -- where the overview lives -- this is the line that
  // separates a civic roof from a flat top.
  parts.push(
    trim(box(THREE, { w: 0.9, d: 0.035, z: -0.42, y0: 0.76, y1: 0.8, part: PART_FIXED })),
    trim(box(THREE, { w: 0.9, d: 0.035, z: 0.42, y0: 0.76, y1: 0.8, part: PART_FIXED })),
    trim(box(THREE, { w: 0.035, d: 0.875, x: -0.43, y0: 0.76, y1: 0.8, part: PART_FIXED })),
    trim(box(THREE, { w: 0.035, d: 0.875, x: 0.43, y0: 0.76, y1: 0.8, part: PART_FIXED }))
  );
  for (const x of [-0.28, -0.09, 0.09, 0.28]) {
    parts.push(
      trim(box(THREE, { w: 0.04, d: 0.04, x, z: -0.42, y0: 0.74, y1: 0.8, part: PART_FIXED })),
      trim(box(THREE, { w: 0.04, d: 0.04, x, z: 0.42, y0: 0.74, y1: 0.8, part: PART_FIXED }))
    );
  }

  // A small gable over the entrance: the pediment that makes the door the door.
  // The roof itself stays flat so the lantern above has somewhere to stand.
  parts.push(trim(gable(THREE, { w: 0.6, d: 0.14, y0: 0.78, y1: 0.9, part: PART_FIXED })
    .translate(0, 0, -0.37)));
  // A clock in the pediment, the one detail every civic front of this kind has
  // and the reason a town hall is legible as a public building at a glance.
  parts.push(gold(
    cylinder(THREE, { rTop: 0.05, rBottom: 0.05, y0: -0.012, y1: 0.012, segments: 12 })
      .rotateX(Math.PI / 2)
      .translate(0, 0.84, -0.45)
  ));

  // The doorway, set back behind the columns on the body wall, with its own
  // little hood so the centre bay reads as an entrance.
  parts.push(
    dark(box(THREE, { w: 0.14, d: 0.02, z: -0.4, y0: 0.12, y1: 0.36, part: PART_FIXED })),
    roof(gable(THREE, { w: 0.18, d: 0.06, y0: 0.36, y1: 0.44, part: PART_FIXED }).translate(0, 0, -0.4))
  );

  // A columned lantern under a cornice and a dome: the cupola that gives the
  // silhouette its civic hat. SETBACK and CROWN, so the vertex shader may vary
  // its height the way it varies a tower's crown.
  const lantern = stone(box(THREE, { w: 0.28, d: 0.28, y0: 0.76, y1: 0.81, part: PART_SETBACK }));
  const drum = stone(cylinder(THREE, { rTop: 0.1, rBottom: 0.11, y0: 0.8, y1: 0.9, segments: 8, part: PART_SETBACK }));
  const cap = roof(dome(THREE, { radius: 0.105, y0: 0.91, height: 0.07, part: PART_CROWN }));
  parts.push(lantern, drum, cap);

  // ---- The mid tier's town hall (Z-291): podium, massing, the six portico
  // columns, the entablature, the lantern, the dome and the finial.
  //
  // The stair treads, the pilasters, the quoins, the balustrade posts, the
  // pediment gable, the clock face, the doorway and its hood all go -- and the
  // pediment and the clock are a real loss, because they are what makes a town
  // hall legible as civic. That is the trade the mid tier makes everywhere: it
  // keeps what the SILHOUETTE says and drops what the near view says, and a
  // town hall's silhouette is its lantern under a dome. Six columns and an
  // entablature survive because without them the front is a blank wall and the
  // building reads as a warehouse with a hat.
  if (mid) {
    return mergeColouredParts(THREE, [
      podium, skirt, massing,
      // Only the six SHAFTS of the colonnade, without their bases and capitals:
      // without bases or capitals a colonnade reads as six poles, and the bases
      // and capitals are two thirds of its triangles.
      ...portico.filter((_, i) => i % 3 === 0),
      ...entablature,
      lantern, drum, cap,
      gold(cylinder(THREE, { rTop: 0.001, rBottom: 0.01, y0: 0.975, y1: 1.0, segments: 4, part: PART_CROWN })),
    ]);
  }

  parts.push(...portico);
  parts.push(
    trim(cylinder(THREE, { rTop: 0.125, rBottom: 0.125, y0: 0.84, y1: 0.855, segments: 8, part: PART_FIXED })),
    trim(cylinder(THREE, { rTop: 0.14, rBottom: 0.14, y0: 0.895, y1: 0.915, segments: 8, part: PART_FIXED })),
    gold(cylinder(THREE, { rTop: 0.001, rBottom: 0.01, y0: 0.975, y1: 1.0, segments: 4, part: PART_CROWN })),
    gold(tag(new THREE.SphereGeometry(0.014, 6, 4).translate(0, 0.978, 0), PART_CROWN, 0.964, 0.992))
  );

  return mergeColouredParts(THREE, parts);
}

// [BODY, SETBACK, CROWN, PODIUM, FIXED] over the silo's own ochre: a concrete
// footing, a galvanised cap and grey steel ribs, ladder and catwalk.
const SILO_PALETTE = [
  [1.0, 1.0, 1.0],
  [0.9, 0.9, 0.9],
  [0.95, 1.05, 1.18],
  [1.12, 1.14, 1.16],
  [0.72, 0.78, 0.86],
];

export function siloGeometry(THREE, options = {}) {
  const mid = Boolean(options.mid);
  // Banding ribs every few metres up the drum: the single detail that makes a
  // smooth cylinder read as a grain silo rather than as a tank. Twelve-sided
  // where the body is fourteen, so the ribs cannot z-fight with the drum.
  const ribs = [];
  for (const y of [0.16, 0.3, 0.44, 0.58, 0.72]) {
    ribs.push(cylinder(THREE, {
      rTop: 0.47,
      rBottom: 0.47,
      y0: y,
      y1: y + 0.02,
      segments: 12,
      part: PART_FIXED,
    }));
  }

  // A ladder up the flank with a caged top: the human-scale detail that says
  // this drum is climbed, not just looked at. Kept on +X, where the unit box
  // still has room; the cage hoops are open half-cylinders, so they wrap the
  // ladder's outboard side without dropping a solid ring through the drum.
  const ladder = [];
  for (const z of [-0.05, 0.05]) {
    ladder.push(box(THREE, {
      w: 0.018,
      d: 0.018,
      x: 0.44,
      z,
      y0: 0.06,
      y1: 0.8,
      part: PART_FIXED,
    }));
  }
  for (let i = 0; i < 7; i += 1) {
    ladder.push(box(THREE, {
      w: 0.02,
      d: 0.1,
      x: 0.44,
      y0: 0.1 + i * 0.1,
      y1: 0.112 + i * 0.1,
      part: PART_FIXED,
    }));
  }
  for (const y of [0.28, 0.44, 0.6, 0.74]) {
    ladder.push(tag(
      new THREE.CylinderGeometry(0.045, 0.045, 0.012, 6, 1, true, 0, Math.PI)
        .translate(0.44, y, 0),
      PART_FIXED,
      y - 0.006,
      y + 0.006
    ));
  }
  for (const z of [-0.045, 0.045]) {
    ladder.push(box(THREE, {
      w: 0.012,
      d: 0.012,
      x: 0.485,
      z,
      y0: 0.26,
      y1: 0.76,
      part: PART_FIXED,
    }));
  }

  // A catwalk and its railing near the top: the platform the cap is serviced
  // from, and the reason the drum's silhouette is not a plain cylinder.
  const catwalk = [
    cylinder(THREE, {
      rTop: 0.49,
      rBottom: 0.49,
      y0: 0.78,
      y1: 0.8,
      segments: 14,
      part: PART_FIXED,
    }),
    cylinder(THREE, {
      rTop: 0.48,
      rBottom: 0.48,
      y0: 0.89,
      y1: 0.91,
      segments: 14,
      part: PART_FIXED,
    }),
  ];
  for (let i = 0; i < 8; i += 1) {
    const a = (i / 8) * Math.PI * 2;
    catwalk.push(box(THREE, {
      w: 0.02,
      d: 0.02,
      x: Math.cos(a) * 0.46,
      z: Math.sin(a) * 0.46,
      y0: 0.8,
      y1: 0.9,
      part: PART_FIXED,
    }));
  }

  const drum = cylinder(THREE, { rTop: 0.44, rBottom: 0.46, y0: 0.03, y1: 0.86, part: PART_BODY });
  const cap = cylinder(THREE, {
    rTop: 0.001,
    rBottom: 0.46,
    y0: 0.86,
    y1: 0.97,
    segments: 14,
    part: PART_CROWN,
  });
  const vent = cylinder(THREE, {
    rTop: 0.03,
    rBottom: 0.035,
    y0: 0.96,
    y1: 1.0,
    segments: 6,
    part: PART_CROWN,
  });
  // ---- The mid tier's silo (Z-291): the drum, the cone cap and the vent.
  //
  // A silo's whole silhouette is a cylinder with a cap, so the mid form is the
  // same three shapes at a third of the triangles: the drum drops from fourteen
  // sides to the eight the cap already uses, and the five banding ribs, the
  // eight-post catwalk and the twenty-piece caged ladder all go. A reader at
  // three hundred metres sees "a drum"; the ribs are what tells them it is a
  // grain silo rather than a tank, and that is a question you ask up close.
  if (mid) {
    return paintByPart(THREE, mergeParts(THREE, [
      box(THREE, { w: 1.0, d: 1.0, y0: 0, y1: 0.05, part: PART_PODIUM }),
      cylinder(THREE, { rTop: 0.44, rBottom: 0.46, y0: 0.03, y1: 0.86, segments: 8, part: PART_BODY }),
      cylinder(THREE, { rTop: 0.001, rBottom: 0.46, y0: 0.86, y1: 0.97, segments: 8, part: PART_CROWN }),
      cylinder(THREE, { rTop: 0.03, rBottom: 0.035, y0: 0.96, y1: 1.0, segments: 5, part: PART_CROWN }),
    ]), SILO_PALETTE);
  }

  return paintByPart(THREE, mergeParts(THREE, [
    box(THREE, { w: 1.0, d: 1.0, y0: 0, y1: 0.05, part: PART_PODIUM }),
    // CRITICAL: the drum, with its top at y = 0.86 exactly as before.
    drum,
    ...ribs,
    // A shallow cone cap with an aeration vent at its crown, so the drum is
    // closed the way a real grain silo is rather than left open to the sky.
    cap,
    vent,
    ...catwalk,
    ...ladder,
  ]), SILO_PALETTE);
}

// A monument paints its own materials (its instance colour is near white under
// the archetype lens): graded granite steps, a sandstone base, a marble shaft,
// bronze fittings and a gilded point.
const GRANITE = [[0.46, 0.47, 0.5], [0.54, 0.55, 0.58], [0.62, 0.63, 0.66]];
const SANDSTONE = [0.82, 0.74, 0.6];
const MARBLE = [0.93, 0.92, 0.88];
const BRONZE = [0.55, 0.4, 0.22];
const GILT = [1.0, 0.84, 0.42];

export function monumentGeometry(THREE, options = {}) {
  const mid = Boolean(options.mid);
  // Three shallow steps, each a little narrower than the one below: a single
  // plinth reads as a base, three read as something deliberately built up to,
  // the way real monuments are.
  const steps = [
    paint(THREE, box(THREE, { w: 1.0, d: 1.0, y0: 0, y1: 0.05, part: PART_PODIUM }), GRANITE[0]),
    paint(THREE, box(THREE, { w: 0.84, d: 0.84, y0: 0.045, y1: 0.09, part: PART_FIXED }), GRANITE[1]),
    paint(THREE, box(THREE, { w: 0.68, d: 0.68, y0: 0.085, y1: 0.13, part: PART_FIXED }), GRANITE[2]),
  ];
  const base = [
    paint(THREE, box(THREE, { w: 0.52, d: 0.52, y0: 0.125, y1: 0.21, part: PART_FIXED }), SANDSTONE),
    paint(THREE, box(THREE, { w: 0.58, d: 0.58, y0: 0.2, y1: 0.235, part: PART_FIXED }), MARBLE),
  ];
  // Corner posts on the base: the shafts that make the base a base and not
  // another step, holding the shaft as if it were carried rather than set down.
  const posts = [];
  for (const sx of [-1, 1]) {
    for (const sz of [-1, 1]) {
      posts.push(paint(THREE, box(THREE, {
        w: 0.07,
        d: 0.07,
        x: sx * 0.2,
        z: sz * 0.2,
        y0: 0.2,
        y1: 0.32,
        part: PART_FIXED,
      }), BRONZE));
    }
  }
  // A bronze wreath on the base's front face: eight short bars stood on a
  // circle. The kit has no torus, and a solid disc here would read as a
  // medallion rather than as the wreath a war memorial carries.
  const wreath = [];
  for (let i = 0; i < 8; i += 1) {
    const a = (i / 8) * Math.PI * 2;
    wreath.push(paint(THREE, tag(
      new THREE.BoxGeometry(0.022, 0.06, 0.016)
        .rotateZ(a)
        .translate(Math.cos(a) * 0.055, 0.17 + Math.sin(a) * 0.055, -0.266),
      PART_FIXED,
      0.09,
      0.25
    ), BRONZE));
  }

  const shaft = obelisk(THREE, { rTop: 0.2, rBottom: 0.32, y0: 0.22, y1: 0.86, part: PART_BODY });
  const cornice = obelisk(THREE, { rTop: 0.23, rBottom: 0.23, y0: 0.85, y1: 0.885, part: PART_FIXED });
  const pyramidion = obelisk(THREE, { rTop: 0.001, rBottom: 0.2, y0: 0.87, y1: 0.98, part: PART_CROWN });

  // ---- The mid tier's monument (Z-291): the stepped plinth, the base and the
  // shaft with its pyramidion.
  //
  // An obelisk is the easiest silhouette in the city to draw cheaply, because
  // the whole form is a taper on a base. What goes at this distance is the
  // bronze wreath (eight separate bars, invisible past a hundred metres), the
  // four corner posts and the ball finial -- the last of which is 1.5 cm of
  // sphere. The shaft and the pyramidion stay, because a monument without a
  // point is a wall.
  if (mid) {
    return mergeColouredParts(THREE, [
      ...steps,
      ...base,
      paint(THREE, shaft, MARBLE),
      paint(THREE, pyramidion, GILT),
    ]);
  }

  return mergeColouredParts(THREE, [
    ...steps,
    ...base,
    ...posts,
    // CRITICAL: the tapered obelisk shaft, with its top at y = 0.86.
    paint(THREE, shaft, MARBLE),
    // A cornice collar at the shaft/pyramidion seam -- the detail line real
    // obelisks carry at exactly that transition.
    paint(THREE, cornice, BRONZE),
    paint(THREE, pyramidion, GILT),
    // A small bronze ball finial, so the point is not the only note at the top.
    paint(THREE, tag(new THREE.SphereGeometry(0.015, 6, 4).translate(0, 0.985, 0), PART_CROWN, 0.97, 1.0), GILT),
    ...wreath,
  ]);
}

export function antennaGeometry(THREE) {
  // The mast is four tapering runs rather than one cone: at this scale the eye
  // reads the change of slope as a real guyed mast, and the runs give the
  // equipment ring and the guys something to attach to.
  const mast = [
    cylinder(THREE, {
      rTop: 0.03,
      rBottom: 0.055,
      y0: 0.04,
      y1: 0.55,
      segments: 6,
      part: PART_PODIUM,
    }),
    cylinder(THREE, {
      rTop: 0.016,
      rBottom: 0.03,
      y0: 0.55,
      y1: 1.0,
      segments: 6,
      part: PART_CROWN,
    }),
    cylinder(THREE, {
      rTop: 0.008,
      rBottom: 0.016,
      y0: 1.0,
      y1: 1.35,
      segments: 6,
      part: PART_CROWN,
    }),
    cylinder(THREE, {
      rTop: 0.001,
      rBottom: 0.008,
      y0: 1.35,
      y1: 1.5,
      segments: 6,
      part: PART_CROWN,
    }),
  ];

  // A service ring around the mast, with a railing lip and a cabinet on the
  // deck: the equipment a mast this tall actually carries, and the reason the
  // shaft is not a bare pole.
  const rig = [
    cylinder(THREE, {
      rTop: 0.1,
      rBottom: 0.1,
      y0: 0.5,
      y1: 0.53,
      segments: 8,
      part: PART_FIXED,
    }),
    cylinder(THREE, {
      rTop: 0.105,
      rBottom: 0.105,
      y0: 0.53,
      y1: 0.55,
      segments: 6,
      part: PART_FIXED,
    }),
    box(THREE, { w: 0.08, d: 0.06, x: 0.05, z: 0.05, y0: 0.53, y1: 0.6, part: PART_FIXED }),
  ];

  // Two dishes, a lower one facing +X and a higher one facing +Z, each with a
  // small feed rod -- so the mast reads as a communications spire rather than
  // a bare pole with a light on it.
  const dishes = [
    tag(new THREE.CylinderGeometry(0.055, 0.055, 0.012, 8).rotateZ(Math.PI / 2)
      .translate(0.13, 0.7, 0), PART_FIXED, 0.68, 0.72),
    tag(new THREE.CylinderGeometry(0.05, 0.05, 0.012, 8).rotateX(Math.PI / 2)
      .translate(0, 0.86, 0.12), PART_FIXED, 0.84, 0.88),
    box(THREE, { w: 0.06, d: 0.012, x: 0.17, z: 0, y0: 0.69, y1: 0.71, part: PART_FIXED }),
    box(THREE, { w: 0.012, d: 0.06, x: 0, z: 0.16, y0: 0.85, y1: 0.87, part: PART_FIXED }),
  ];

  // Guy wires leave the mast high and reach the roofline low and wide, so the
  // caller's (spread, tall, spread) scale turns them into real tie lines
  // instead of the flat zig-zag a unit-box drawing would give.
  const anchor = 0.42;
  const rise = 1.0;
  const tilt = Math.atan2(anchor, rise);
  const span = Math.hypot(anchor, rise);
  const wire = (about, sign, x, z) => {
    const geometry = new THREE.CylinderGeometry(0.004, 0.004, span, 4);
    if (about === 'z') geometry.rotateZ(sign * tilt);
    else geometry.rotateX(sign * tilt);
    geometry.translate(x, (rise + 0.05) / 2, z);
    return tag(geometry, PART_FIXED, 0, rise);
  };
  const guys = [
    wire('z', 1, anchor / 2, 0),
    wire('z', -1, -anchor / 2, 0),
    wire('x', -1, 0, anchor / 2),
    wire('x', 1, 0, -anchor / 2),
  ];

  return mergeParts(THREE, [
    box(THREE, { w: 0.18, d: 0.18, y0: 0, y1: 0.05, part: PART_PODIUM }),
    ...mast,
    ...rig,
    ...dishes,
    ...guys,
    // An aircraft warning light at the very tip -- the detail that makes a
    // real skyline's tallest spires legible as landmarks rather than masts.
    tag(new THREE.SphereGeometry(0.035, 8, 4).translate(0, 1.5, 0), PART_CROWN, 1.46, 1.55),
  ]);
}

export function soleTenantMarkerGeometry(THREE) {
  // Plate, collar, pole, finial, flag. The collar is there so the pole meets
  // the ground through a base instead of growing out of it; the finial is
  // there so the top of the pole is finished even when the pennant is edge-on
  // to the camera and vanishes to a line.
  return mergeParts(THREE, [
    box(THREE, { w: 0.16, d: 0.16, y0: 0, y1: 0.025, part: PART_FIXED }),
    cylinder(THREE, {
      rTop: 0.022,
      rBottom: 0.028,
      y0: 0.02,
      y1: 0.06,
      segments: 6,
      part: PART_FIXED,
    }),
    cylinder(THREE, {
      rTop: 0.012,
      rBottom: 0.018,
      y0: 0.05,
      y1: 0.84,
      segments: 6,
      part: PART_FIXED,
    }),
    tag(new THREE.SphereGeometry(0.03, 6, 4).translate(0, 0.855, 0), PART_CROWN, 0.83, 0.89),
    pennant(THREE, { poleX: 0, y0: 0.58, y1: 0.8, length: 0.3, part: PART_CROWN }),
  ]);
}

/**
 * A crate of third-party imports, stacked on the quay.
 *
 * The waterfront used to be a table in a card and nothing else: `externals`
 * had a whole column in the manifest and no form in the city, which is the one
 * place a reader can see that a repository leans on things it does not own.
 * Unit X/Z in [-0.5, 0.5], Y in [0, 1] -- the caller scales Y by how many files
 * import this package, so a crate's height is its reach.
 *
 * The quay pad, the corner posts and the ribbon are all PART_FIXED: this is a
 * crate, not a massing, and the massing shader must never move a piece of it.
 * The ribbon is red on every crate, and the *instance* colour is what
 * separates a declared package from one that is imported but missing from
 * requirements / pyproject / package.json.
 */
export function harbourCrateGeometry(THREE) {
  const TIMBER = [0.62, 0.47, 0.31];
  const TIMBER_DARK = [0.44, 0.32, 0.2];
  const RIBBON = [0.9, 0.2, 0.26];
  const STEEL = [0.5, 0.51, 0.54];
  // Slatted sides, four courses, so the stack reads as boards. Their pitch
  // stretches with the stack's height, which is the trade for one shared
  // geometry: at a quay this is a ribbed box, and that is what a container
  // stack reads as from the far side of a city.
  const course = (y, flip) => [
    paint(THREE, box(THREE, { w: 0.92, d: 0.06, y0: y, y1: y + 0.16, z: 0.45, part: PART_FIXED }), flip ? TIMBER_DARK : TIMBER),
    paint(THREE, box(THREE, { w: 0.92, d: 0.06, y0: y, y1: y + 0.16, z: -0.45, part: PART_FIXED }), flip ? TIMBER : TIMBER_DARK),
    paint(THREE, box(THREE, { w: 0.06, d: 0.92, y0: y, y1: y + 0.16, x: 0.45, part: PART_FIXED }), flip ? TIMBER : TIMBER_DARK),
    paint(THREE, box(THREE, { w: 0.06, d: 0.92, y0: y, y1: y + 0.16, x: -0.45, part: PART_FIXED }), flip ? TIMBER_DARK : TIMBER),
  ];
  const post = ([x, z]) =>
    paint(THREE, box(THREE, { w: 0.09, d: 0.09, y0: 0.03, y1: 1.0, x, z, part: PART_FIXED }), TIMBER_DARK);
  return mergeColouredParts(THREE, [
    // The pad it stands on, so a crate never looks like it is floating on the
    // plinth it was placed on.
    paint(THREE, box(THREE, { w: 1.06, d: 1.12, y0: 0, y1: 0.03, part: PART_FIXED }), [0.44, 0.45, 0.48]),
    ...course(0.08, false), ...course(0.28, true), ...course(0.48, false), ...course(0.68, true),
    paint(THREE, box(THREE, { w: 0.98, d: 0.98, y0: 0.03, y1: 0.08, part: PART_FIXED }), STEEL),
    paint(THREE, box(THREE, { w: 0.98, d: 0.98, y0: 0.93, y1: 0.98, part: PART_FIXED }), TIMBER_DARK),
    // Corner posts, taller than the courses they hold.
    ...[[0.45, 0.45], [0.45, -0.45], [-0.45, 0.45], [-0.45, -0.45]].map(post),
    // The quarantine ribbon: one band round the stack and a knot on the lid.
    paint(THREE, box(THREE, { w: 1.0, d: 1.0, y0: 0.55, y1: 0.63, part: PART_FIXED }), RIBBON),
    paint(THREE, box(THREE, { w: 0.16, d: 0.16, y0: 0.98, y1: 1.06, part: PART_CROWN }), RIBBON),
  ]);
}

/**
 * A survey mast carrying one folder's health grade.
 *
 * The grade has been a letter on a DOM label, which is a good place to read it
 * and no place to see it: a city whose good and bad quarters are all the same
 * height says nothing about itself from the air. The mast is the smallest
 * possible object that can hold a height -- a shaft and a cap plate -- so it
 * is visible over a district without standing in front of anything, and the
 * grade is the plate's colour rather than a texture, so it reads at any range.
 *
 * Unit X/Z in [-0.5, 0.5], Y in [0, 1]; the caller scales Y by the district's
 * own grade. The paint is near-white over a grey shaft so the instance colour
 * *is* the grade, with no second multiplier to muddy it.
 */
export function gradeMastGeometry(THREE) {
  const SHAFT = [0.78, 0.79, 0.82];
  const PLATE = [1.0, 1.0, 1.0];
  const COLLAR = [0.6, 0.61, 0.64];
  return mergeColouredParts(THREE, [
    paint(THREE, box(THREE, { w: 0.34, d: 0.34, y0: 0, y1: 0.03, part: PART_FIXED }), COLLAR),
    paint(THREE, box(THREE, { w: 0.16, d: 0.16, y0: 0.03, y1: 0.06, part: PART_FIXED }), COLLAR),
    // The shaft: three tapering courses, so it reads as a mast and not as a
    // post, and so a tall one has a silhouette rather than a rule.
    paint(THREE, box(THREE, { w: 0.075, d: 0.075, y0: 0.06, y1: 0.42, part: PART_FIXED }), SHAFT),
    paint(THREE, box(THREE, { w: 0.06, d: 0.06, y0: 0.42, y1: 0.72, part: PART_FIXED }), SHAFT),
    paint(THREE, box(THREE, { w: 0.045, d: 0.045, y0: 0.72, y1: 0.95, part: PART_FIXED }), SHAFT),
    // The cap plate: a wide, thin slab, the one part meant to be read.
    paint(THREE, box(THREE, { w: 0.46, d: 0.46, y0: 0.95, y1: 0.98, part: PART_FIXED }), PLATE),
    paint(THREE, box(THREE, { w: 0.3, d: 0.3, y0: 0.98, y1: 1.0, part: PART_FIXED }), PLATE),
  ]);
}

/**
 * One column of the census: a ledger pillar with a stepped cap, standing where
 * a reader can walk between two builds and see the change.
 *
 * Unit X/Z in [-0.5, 0.5], Y in [0, 1]; the caller scales Y by that build's
 * total for this signal. The plinth and the cap are wider than the shaft so a
 * short column still reads as a column and a tall one still reads as a
 * record rather than as a crane.
 */
export function censusColumnGeometry(THREE) {
  const STONE = [0.7, 0.68, 0.63];
  const STONE_DARK = [0.52, 0.5, 0.47];
  const CAP = [0.9, 0.87, 0.8];
  return mergeColouredParts(THREE, [
    paint(THREE, box(THREE, { w: 0.86, d: 0.86, y0: 0, y1: 0.035, part: PART_FIXED }), STONE_DARK),
    paint(THREE, box(THREE, { w: 0.68, d: 0.68, y0: 0.035, y1: 0.07, part: PART_FIXED }), STONE),
    paint(THREE, box(THREE, { w: 0.56, d: 0.56, y0: 0.07, y1: 0.94, part: PART_FIXED }), STONE),
    paint(THREE, box(THREE, { w: 0.66, d: 0.66, y0: 0.94, y1: 0.97, part: PART_FIXED }), STONE_DARK),
    paint(THREE, box(THREE, { w: 0.78, d: 0.78, y0: 0.97, y1: 1.0, part: PART_FIXED }), CAP),
  ]);
}

/**
 * One folder, plotted on the main sequence: a low disc with a raised rim, the
 * marker a scatter plot is made of, sized by how many files the folder holds.
 *
 * Unit X/Z in [-0.5, 0.5], Y in [0, 0.5] so the dot sits on the plane it is
 * plotted against rather than standing off it as a building would.
 */
export function mainSequenceDotGeometry(THREE) {
  const DOME = [0.94, 0.95, 0.98];
  const RIM = [0.6, 0.63, 0.68];
  return mergeColouredParts(THREE, [
    paint(THREE, cylinder(THREE, { rTop: 0.5, rBottom: 0.5, y0: 0, y1: 0.06, segments: 14, part: PART_FIXED }), RIM),
    paint(THREE, dome(THREE, { radius: 0.44, y0: 0.06, height: 0.44, part: PART_FIXED }), DOME),
  ]);
}

/**
 * A road's name plate, standing on the road it names (Z-277).
 *
 * `manifest.streetNames` is emitted by the analyzer and had no form in the city
 * at all: a whole column of the manifest -- eleven names in this repository, one
 * per street the layout drew -- read by nothing, so a reader could fly the whole
 * network and never learn that the wide road running north past the towers is
 * named and the alley behind it is not. `labels.js::streetLabelItems` already
 * printed them as DOM text floating over the carriageway; this is the thing they
 * were floating above.
 *
 * The form is a blade sign, because a blade sign is a road name: two posts on
 * the kerb line and a panel between them, standing in the carriageway the panel
 * is as wide as. The panel is deliberately not a texture -- text on a quad blurs
 * at every distance but one, which is why the DOM label exists -- so what is
 * drawn here is the plate and the name lands on it from `labels.js`.
 *
 * Unit X/Z in [-0.5, 0.5], Y in [0, 1]: the caller scales X to the street's own
 * width and Y to the sign's height, so a sign on a highway is wider than the
 * same sign on an alley by the road's own measure rather than by a constant.
 * Metres, not unit space, so it is placed at a street corner rather than scaled
 * into one.
 */
export function streetNamePlateGeometry(THREE) {
  const STEEL = [0.55, 0.57, 0.6];
  const PANEL = [0.16, 0.2, 0.28];
  const EDGE = [0.86, 0.88, 0.92];
  return mergeColouredParts(THREE, [
    // Two posts, standing on a kerb-line base plate so a sign is never a pair of
    // poles apparently hovering over the tarmac.
    paint(THREE, box(THREE, { w: 0.34, d: 0.34, x: -0.4, y0: 0, y1: 0.14, part: PART_FIXED }), STEEL),
    paint(THREE, box(THREE, { w: 0.34, d: 0.34, x: 0.4, y0: 0, y1: 0.14, part: PART_FIXED }), STEEL),
    paint(THREE, box(THREE, { w: 0.11, d: 0.11, x: -0.4, y0: 0.1, y1: 1.0, part: PART_FIXED }), STEEL),
    paint(THREE, box(THREE, { w: 0.11, d: 0.11, x: 0.4, y0: 0.1, y1: 1.0, part: PART_FIXED }), STEEL),
    // The panel: dark face, pale top edge so it catches the sky and reads as a
    // surface with letters on it rather than as a black bar.
    paint(THREE, box(THREE, { w: 1, d: 0.06, y0: 0.62, y1: 0.98, part: PART_FIXED }), PANEL),
    paint(THREE, box(THREE, { w: 1, d: 0.08, y0: 0.96, y1: 1.0, part: PART_FIXED }), EDGE),
  ]);
}

/**
 * The scale bar: a graduated rule lying on the ground (Z-289).
 *
 * A viewer with no scale is asking the reader to guess, and this city has real
 * metres in it -- a building is as tall as its file is long, and a district is
 * laid out on a grid measured in metres -- so the scale is knowable and was
 * simply not being told. Ten alternating four-metre segments with a post at each
 * end and the halfway mark: the classic surveyor's rule, because it is the form
 * that carries its own unit once.
 *
 * Unit X in [-0.5, 0.5] along the bar, Y in [0, 1] for its thickness (so it
 * sits ON the ground rather than being a line drawn in it), Z fixed. Metres, so
 * the caller sets its length to a round number of metres rather than scaling a
 * unit shape.
 */
export function scaleBarGeometry(THREE) {
  const LIGHT = [0.9, 0.91, 0.93];
  const DARK = [0.16, 0.17, 0.2];
  const POST = [0.4, 0.42, 0.45];
  const parts = [];
  // Five alternating four-metre segments plus the final four, so the bar is
  // 24 m long in its unit of 1 and can be scaled to 120 m, 240 m or 60 m and
  // still be a whole number of segments.
  for (let i = 0; i < 6; i++) {
    parts.push(paint(THREE, box(THREE, {
      w: 1 / 6, d: 1, x: -0.5 + (i + 0.5) / 6, y0: 0, y1: 0.35, part: PART_FIXED,
    }), i % 2 === 0 ? LIGHT : DARK));
  }
  // A post at each end and one at the midpoint: three verticals, so the bar
  // reads as a measured thing standing on the ground.
  for (const x of [-0.5, 0, 0.5]) {
    parts.push(paint(THREE, box(THREE, { w: 0.035, d: 1, x, y0: 0.3, y1: 0.9, part: PART_FIXED }), POST));
  }
  return mergeColouredParts(THREE, parts);
}

/**
 * The north mark: a plate on the ground with the letter N on it (Z-289).
 *
 * The layout has no north -- it has +X and -Z -- so this arrow points along -Z
 * and the label beside it says "layout north". That sentence is the whole reason
 * this mark exists: without it a reader who has been told the orientation came
 * from the import graph has to assume the arrow means something else, and an
 * unexplained compass is worse than none.
 *
 * Unit X/Z in [-0.5, 0.5], Y in [0, 1], with the arrow pointing toward -Z. The
 * caller lays it flat and rotates it if a repository ever does have a north.
 */
export function northArrowGeometry(THREE) {
  const PLATE = [0.2, 0.22, 0.27];
  const ARROW = [0.94, 0.95, 0.98];
  const STEM = [0.86, 0.87, 0.9];
  return mergeColouredParts(THREE, [
    paint(THREE, box(THREE, { w: 1, d: 1, y0: 0, y1: 0.06, part: PART_FIXED }), PLATE),
    // The point, toward -Z, and the shaft behind it.
    paint(THREE, tag(
      new THREE.ConeGeometry(0.26, 0.42, 3).rotateX(-Math.PI / 2).translate(0, 0.1, -0.24),
      PART_FIXED, 0.06, 0.32
    ), ARROW),
    paint(THREE, box(THREE, { w: 0.1, d: 0.4, y0: 0.06, y1: 0.1, z: 0.14, part: PART_FIXED }), STEM),
    // Two short rules at the plate's south edge, so the mark has an up and a
    // down as well as a point.
    paint(THREE, box(THREE, { w: 0.4, d: 0.06, y0: 0.06, y1: 0.1, z: 0.4, part: PART_FIXED }), STEM),
  ]);
}
