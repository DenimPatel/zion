/**
 * Building the city: one InstancedMesh per archetype.
 *
 * Draw calls stay bounded by the number of archetypes (~8), not by the number
 * of buildings, so a 50,000-file repo renders in the same number of calls as a
 * 28-file one. Everything per-building -- footprint, height, tint, the fraction
 * of lit windows, the storey height, the facade family, how weathered it is and
 * the seed that decides its roofline -- rides in the instance matrix, the
 * instance colour, and six instanced attributes.
 *
 * That last part is the whole reason a large repository no longer looks like a
 * field of identical boxes. The massing comes from `shapes.js` (eight silhouettes
 * rather than one, varied per instance in the vertex shader) and the walls come
 * from `facade.js` (computed per fragment from the building's own metrics rather
 * than sampled from one shared bitmap). Neither costs a draw call.
 */

import {
  antennaGeometry,
  craneGeometry,
  farGeometry,
  midGeometry,
  nearGeometry,
  roofPropGeometry,
  scaffoldingGeometry,
  soleTenantMarkerGeometry,
} from './shapes.js';
import {
  beaconGeometry,
  beaconTiers,
} from './parts/beacons.js';
import {
  cyclePennantGeometry,
  hazardBarrierFarGeometry,
  hazardBarrierGeometry,
  rakingShoreGeometry,
  revertMarkFarGeometry,
  revertMarkGeometry,
  vacantBoardGeometry,
  zombieMarkFarGeometry,
  zombieMarkGeometry,
} from './parts/health.js';
import {
  codeNoticeGeometry,
  crossBracingGeometry,
  debtHazeGeometry,
  debtPinGeometry,
  hazardKerbGeometry,
  kerbSegmentGeometry,
  noEntrySignGeometry,
  notePinGeometry,
  ownerNoticeFarGeometry,
  potholeGeometry,
  smokePlumeGeometry,
  ownerNoticeGeometry,
  surveyStakeFarGeometry,
  surveyStakeGeometry,
  surveyPegGeometry,
  trafficConeGeometry,
  defectLampGeometry,
  hubCollarFarGeometry,
  hubCollarGeometry,
  debtTagGeometry,
} from './parts/structure.js';
import {
  censusColumnGeometry,
  gradeMastGeometry,
  harbourCrateGeometry,
  mainSequenceDotGeometry,
  northArrowGeometry,
  scaleBarGeometry,
  streetNamePlateGeometry,
} from './parts/civic.js';
import { harbourGantryGeometry } from './parts/construction.js';
import {
  hash32,
  makeMassingDepthMaterial,
  patchFacade,
  patchRoofProps,
  seedFor,
  stableHue,
  styleFor,
} from './facade.js';

/** Archetypes whose walls are walls. Parks and monuments get stone, not glass. */
const WINDOWED = new Set(['tower', 'slab', 'warehouse', 'silo', 'town_hall', 'ruin']);

const LANDMARK_SCALE = { town_hall: 1.15 };

/**
 * Archetypes whose detailed geometry carries per-vertex material colours: every
 * form. Massing forms are painted by part (a stone podium, a darker setback, a
 * metal crown, pale trim) over their archetype colour; parks, monuments and
 * the town hall paint every piece (lawn, water, marble, bronze, roof tiles).
 * The colours show only under the archetype lens -- any data lens turns them
 * off so each building is one flat colour again (see `recolour`).
 */
const PAINTED = new Set(['tower', 'slab', 'warehouse', 'silo', 'monument', 'town_hall', 'park', 'ruin']);

/**
 * Forms whose paint *is* their colour: multiplying a green lawn by a green
 * instance colour would go muddy, so under the archetype lens their detailed
 * tier takes a near-white base, still leaning toward its author's tint. The
 * town hall is not one of them: its stone was designed under its gold.
 */
const SELF_COLOURED = new Set(['park', 'monument']);
const PAINTED_BASE = 0xf2efe8;

/** The instance colour the archetype lens gives one building. */
function baseColourFor(THREE, archetype, detailed, multicolour, author) {
  if (detailed && multicolour && SELF_COLOURED.has(archetype)) {
    return tintFor(THREE, PAINTED_BASE, author, author ? 0.25 : 0);
  }
  return tintFor(THREE, ARCHETYPE_COLORS[archetype] || 0x777777, author, author ? 0.45 : 0);
}

/**
 * Where a flat roof actually is, as a fraction of the building's height.
 *
 * Only the two flat-topped office forms get clutter, and it sits on the top of
 * their *body* -- the terrace the setback rises out of -- rather than at some
 * fraction of the overall height, which would leave equipment hanging in the
 * air beside a crown. Gables, domes and pyramidions have nowhere to put a
 * water tank, so they get none.
 */
const ROOF_DECK = { tower: 0.73, slab: 0.91 };

/**
 * Detailed massing is ~50 triangles a building against the far tier's 12, so
 * the near tier is capped by count as well as by radius: past this many, the
 * furthest of them fall back to boxes rather than the frame rate falling over.
 *
 * At this budget a fully detailed near field is roughly 300,000 triangles --
 * about what one modest character model costs -- which is why the radius below
 * can afford to be generous.
 */
const MAX_DETAILED = 6000;

/** Every prop cluster's budget and ordering now lives in `PROP_BUDGETS`. */

/**
 * One total budget for the three beacon tiers, hottest first, not one per tier.
 *
 * The cap used to sit inside the per-tier loop, so a repository hot enough to
 * fill all three bands drew three times the budget and the sky filled with
 * lamps that all said "busy". Hottest-first is also the honest order to spend
 * it in: the tier split is what makes the three colours mean three things, so
 * the budget is spent across the tiers rather than inside each of them.
 */

/**
 * Legend ids the analyzer describes as numbers and that now have geometry.
 *
 * `analyzer/emit.py::LEGEND_SPEC_NO_LAYER` still lists these three, because
 * they had no layer to switch; that set has to lose them (and gain
 * `LEGEND_KEYS` rows) as soon as the HUD registers them. The list is exported
 * rather than duplicated here so the two sides cannot drift.
 */
export const NEW_LAYER_LEGEND_IDS = ['zombie', 'reverts', 'cohesion'];

// Road classes, as `analyzer/layout.py` emits them in each street's fifth
// field: 0 highway, 1 avenue, 2 street, 3 alley. Surface colour lightens and
// the surface rises a hair per class, so a narrower road never z-fights the
// wider one it meets. Plinths rise `PLINTH_STEP` per region level (capped at
// three) and every road sits on the plinth of the region it runs through.
export const ROAD_STYLE = [
  { name: 'Highway', colour: 0x1b1f28, marking: 0xf2c14e, edge: 0xd9dde4 },
  { name: 'Avenue', colour: 0x2a303c, marking: 0xe8ebef },
  { name: 'Street', colour: 0x394150 },
  { name: 'Alley', colour: 0x4d5566 },
];
export const PLINTH_STEP = 0.14;
const PLINTH_LEVELS = 3;
export function plinthTop(level) {
  return PLINTH_STEP * Math.min(PLINTH_LEVELS, Math.max(0, level || 0));
}

/**
 * How far above a surface something flat has to sit before it stops
 * z-fighting at range.
 *
 * This is the ONE declaration. `selection.js` used to carry a second copy of
 * the same 0.3 m with a comment pointing here, and four different ground layers
 * in this file used four different lifts for what is the same question --
 * "how far off this surface does a flat mark need to be to survive depth
 * precision at a few hundred metres with a 0.5 m near plane". A district plate
 * lies 3 cm over its plinth, which is not a margin at that range.
 */
export const GROUND_LIFT = 0.3;

/**
 * What sits on what, in one table, and the one constant above.
 *
 * Four different surfaces in this file each needed "a little above" and each
 * had invented its own number, so "the ground" meant four things and a reader
 * had to re-derive which one a given mark was on. The surfaces are genuinely
 * different -- a plate is 3 cm over its plinth, the plaza is the landmark's own
 * 0.09 units up, a plinth shadow has to be cast onto the level BELOW -- so the
 * table keeps them distinct. What it removes is the re-derivation, and the
 * literal `0.09` that `createCityHall` writes and `_addCivicGrounds` used to
 * re-state as `0.09 * scale`.
 *
 * `lift` is a function of what the mark is standing on, so one call site can
 * read its own height without a second number next to it.
 */
export const LIFT = {
  /** The 3 cm a district plate lies above its region plinth (`_addDistricts`). */
  plate: 0.03,
  /** Survey furniture and any other flat decal laid on that plate. */
  decal: GROUND_LIFT,
  /** A survey mast, grade mast and kerb: a real object standing on the plate. */
  standing: GROUND_LIFT,
  /** A plinth's contact shadow falls on the plinth of the level *below* it. */
  shadow: 0.035,
  /** A fixture bolted to the ground beside a plot, off the plate's own face. */
  groundProp: GROUND_LIFT,
};

/**
 * One instance budget PER PROP CLUSTER, and the ordering that spends it.
 *
 * `MAX_HEALTH_PROPS = 2000` was shared by fourteen unrelated clusters and spent
 * in candidate order -- district order, then the order the buildings happened to
 * arrive in -- so which 2000 survived was arbitrary. A repository with two
 * thousand zombies could use up the whole city's health-prop allowance before
 * the first defect lamp was drawn, and nothing on screen said so: the question
 * "there are two thousand hazard barriers and not one warning lamp -- what did
 * the cap cut?" had no answer anywhere.
 *
 * So every cluster gets its own budget, ranked by its OWN signal, and the
 * ranking is data rather than a comment: `by` is the number the mark already
 * means. Hotspots by commit heat, defect lamps by fix ratio, debt tags by
 * marker count, revert marks by revert ratio. A cluster that is not truncated
 * records nothing, and `city.propCaps` carries one row per cluster that was --
 * `kept`, `dropped`, and the `order` string naming the ranking that decided
 * it, so the disclosure is a fact about this build rather than a claim.
 *
 * `budget` is instances, not buildings: a cluster that draws several instances
 * per building (debt tags, survey-stake ghosts) is budgeted in the unit it
 * actually spends.
 */
export const PROP_BUDGETS = {
  'hazard-barriers': { budget: 2000, by: 'commit heat (descending)', rank: (p) => p.heat || 0 },
  'raking-shores': { budget: 600, by: 'drawn height (descending)', rank: (p) => p.height || 0 },
  'vacant-boards': { budget: 1200, by: 'footprint area (descending)', rank: (p) => (p.width || 0) * (p.depth || 0) },
  'cycle-pennants': { budget: 800, by: 'cycle id (ascending)', rank: (p) => -(p.cycle || 0) },
  'no-entry-signs': { budget: 1200, by: 'footprint area (descending)', rank: (p) => (p.width || 0) * (p.depth || 0) },
  'traffic-cones': { budget: 1500, by: 'footprint area (descending)', rank: (p) => (p.width || 0) * (p.depth || 0) },
  'owner-notices': { budget: 800, by: 'footprint area (descending)', rank: (p) => (p.width || 0) * (p.depth || 0) },
  potholes: { budget: 2500, by: 'marker count (descending)', rank: (p) => p.debt || 0 },
  'code-notices': { budget: 800, by: 'footprint area (descending)', rank: (p) => (p.width || 0) * (p.depth || 0) },
  'defect-lamps': { budget: 1200, by: 'fix ratio, then fix commits (descending)', rank: (p) => (p.fixRatio || 0) * 1000 + (p.fixCommits || 0) },
  'hub-collars': { budget: 1500, by: 'drawn height (descending)', rank: (p) => p.height || 0 },
  'debt-tags': { budget: 3000, by: 'marker count (descending), then drawn height', rank: (p) => (p.count || 0) * 1000 + (p.height || 0) },
  'debt-haze': { budget: 1500, by: 'marker count (descending)', rank: (p) => p.debt || 0 },
  'zombie-marks': { budget: 800, by: 'footprint area (descending)', rank: (p) => (p.width || 0) * (p.depth || 0) },
  'revert-marks': { budget: 800, by: 'revert ratio (descending)', rank: (p) => p.ratio || 0 },
  'cross-bracing': { budget: 2000, by: 'drawn height (descending)', rank: (p) => p.height || 0 },
  'smoke-plumes': { budget: 1200, by: 'drawn height (descending)', rank: (p) => p.height || 0 },
  'survey-stakes': { budget: 2500, by: 'footprint area (descending)', rank: (p) => (p.width || 0) * (p.depth || 0) },
  'survey-stakes-ghosts': { budget: 3000, by: 'baseline height (descending)', rank: (p) => p.height || 0 },
  'sole-tenant-markers': { budget: 2500, by: 'ownership share (descending)', rank: (p) => (p.share || 0) },
  'knowledge-flags': { budget: 2500, by: 'days since the owner left (descending)', rank: (p) => p.awayDays || 0 },
  // Continuous clusters with their own documented budget, already ranked by
  // their own number: roof plant by height, cranes by height, beacons by heat.
  cohesion: { budget: 2400, by: 'folder perimeter (descending)', rank: (p) => p.perimeter || 0 },
  'district-zone-rings': { budget: 1200, by: 'folder perimeter (descending)', rank: (p) => p.perimeter || 0 },
  'roof-props': { budget: 3000, by: 'drawn height (descending)', rank: (p) => p.height || 0 },
  cranes: { budget: 1500, by: 'drawn height (descending)', rank: (p) => p.height || 0 },
  'heat-beacons': { budget: 3000, by: 'heat (descending)', rank: (p) => p.heat || 0 },
  // The far tier's props. Same table, same rule, one row per cluster: a far
  // cluster is a prop cluster and its cap is disclosed like any other (Z-271,
  // Z-272).
  'survey-stakes-far': { budget: 6000, by: 'footprint area (descending)', rank: (p) => (p.width || 0) * (p.depth || 0) },
  'hazard-barriers-far': { budget: 6000, by: 'commit heat (descending)', rank: (p) => p.heat || 0 },
  'owner-notices-far': { budget: 4000, by: 'footprint area (descending)', rank: (p) => (p.width || 0) * (p.depth || 0) },
  'hub-collars-far': { budget: 6000, by: 'drawn height (descending)', rank: (p) => p.height || 0 },
  'zombie-marks-far': { budget: 4000, by: 'footprint area (descending)', rank: (p) => (p.width || 0) * (p.depth || 0) },
  'revert-marks-far': { budget: 4000, by: 'drawn height (descending)', rank: (p) => p.height || 0 },
};

/**
 * The prop clusters that have a far-tier form, and the one that already did.
 *
 * `survey-stake-ghosts` and `note-pins` are the exceptions the old comment
 * named: a baseline outline and a pin the reader placed themselves are both
 * drawn at every tier, and both are far tier's reason for existing (Z-291).
 * They are in this table with `far: true` so the census counts them as covered
 * rather than as a cluster with nothing to draw -- an exception nobody can
 * enumerate is not a rule.
 *
 * Every other row was detailed-tier only, so a building demoted to the far
 * tier silently lost ALL of them. That is about twenty-four clusters and it was
 * invisible: the `Hidden layers` check in the Keys panel reads `city.meshes`,
 * and the mesh was never removed -- the instances were simply not written --
 * so the panel said every layer was present while the city had quietly stopped
 * drawing cranes, cones, barricades, defect lamps, hub collars, survey stakes,
 * revert marks, road signs, code notices, potholes, smoke, bracing, the debt
 * haze and tags, and the remaining owner flags.
 */
export const FAR_TIER_PROPS = {
  'survey-stake-ghosts': true,
  'note-pins': true,
};

/** Every prop cluster this file can draw, in one list, for the demotion census. */
export const PROP_CLUSTERS = [
  'roof-props', 'cranes', 'heat-beacons', 'antennas', 'scaffolding',
  'cycle-pennants', 'defect-lamps', 'hub-collars', 'revert-marks',
  'note-pins', 'no-entry-signs', 'traffic-cones', 'owner-notices', 'potholes',
  'code-notices', 'debt-tags', 'debt-haze', 'cross-bracing', 'smoke-plumes',
  'survey-stakes', 'survey-stake-ghosts', 'sole-tenant-markers',
  'knowledge-flags', 'hazard-barriers', 'raking-shores', 'vacant-boards',
  'zombie-marks', 'district-cohesion-edges', 'district-zone-rings',
  'grade-masts', 'kerb-hazard', 'kerb-cohesion',
];

/**
 * What the far tier cost, counted on the last build.
 *
 * A disclosure, not a decoration: the demotion markers on the ground are
 * instanced from this count, and the HUD reads the same numbers. A city that
 * drops 60,000 buildings to the far tier and then draws a stake beside every
 * one of them would be lying about its own detail budget, and the count is what
 * stops that.
 */
function recordDemotion(city, demoted, total) {
  city.demoted = demoted;
  city.demotion = {
    demoted,
    total,
    // The twenty-four clusters that have no far-tier form and so simply do not
    // exist on a demoted building. The two exceptions are named rather than
    // implied, so a reader can see what DOES survive.
    missingProps: PROP_CLUSTERS.filter((name) => !FAR_TIER_PROPS[name]),
    keptProps: Object.keys(FAR_TIER_PROPS),
  };
}

/**
 * Spend one cluster's budget, ranked by that cluster's own signal, and record
 * what the cap cost.
 *
 * Returns the kept candidates and, when anything was dropped, a cap row for
 * `city.propCaps`. The row is the disclosure Z-271 asks for: `kept`, `dropped`
 * and the `order` that decided which was which, so "two thousand barriers and
 * no warning lamp" has an answer. The two halves of the same audit -- this
 * viewer-side row and `manifest.caps` from the analyzer -- meet in the HUD, and
 * `main.js` is where that happens.
 *
 * `city` is the `CityMesh`, so the record lands on the object the self-test
 * reads; `costOf` is how many instances a candidate spends, for the clusters
 * that draw more than one (debt tags, baseline ghosts).
 */
export function spendPropBudget(city, cluster, candidates, costOf) {
  const rule = PROP_BUDGETS[cluster];
  const cost = costOf || (() => 1);
  if (!rule || !candidates || !candidates.length) return candidates || [];
  const total = candidates.reduce((sum, c) => sum + cost(c), 0);
  if (total <= rule.budget) return candidates;
  // Highest `rank` first, and the candidate order only as the tie-break, so the
  // ranking is TOTAL: every drawn instance outranks every dropped one, which is
  // the implication `check('prop-caps-ranked')` asserts in both directions.
  const ranked = candidates
    .map((c, order) => ({ c, order, score: rule.rank(c) }))
    .sort((a, b) => (b.score - a.score) || (a.order - b.order));
  const kept = [];
  let spent = 0;
  for (const entry of ranked) {
    const price = cost(entry.c);
    // A candidate that does not fit is not "partly drawn": the budget is in
    // instances, and half a tag is not a tag. Anything left is reported.
    if (spent + price > rule.budget) continue;
    kept.push(entry.c);
    spent += price;
  }
  if (!city.propCaps) city.propCaps = [];
  city.propCaps.push({
    id: `props:${cluster}`,
    cluster,
    kept: spent,
    dropped: total - spent,
    candidates: total,
    budget: rule.budget,
    order: rule.by,
  });
  return kept;
}

/**
 * The height of the reserved City Hall plaza, in world metres.
 *
 * `createCityHall` draws the plaza disc at `y = 0.09` in the hall's own local
 * units and then scales the group, so the world height is `0.09 * scale` --
 * which `_addCivicGrounds` used to re-derive from a literal the landmark and
 * its consumer had to agree on by hand. `manifest.cityHall.plazaY` is where the
 * analyzer says the same number (Z-275's contract, `analyzer/layout.py::
 * CityLayout.city_hall`); until it ships, this reads the landmark's own
 * constant through one named function so there is exactly one `0.09` left in
 * the viewer, and the two agree by construction rather than by coincidence.
 */
const HALL_PLAZA_Y = 0.09;
export function plazaTopY(hall) {
  if (!hall) return 0;
  if (typeof hall.plazaY === 'number') return hall.plazaY;
  return HALL_PLAZA_Y * (hall.scale || 1);
}

/**
 * What a surface laid *on* something else wears: the lift above it, and the
 * polygon offset the selection overlay also uses, because a nineteen-metre
 * plane and a selection outline both resolve to the same depth buffer at range.
 */
const DECAL = {
  roughness: 0.95,
  metalness: 0,
  polygonOffset: true,
  polygonOffsetFactor: -2,
  polygonOffsetUnits: -2,
};

/**
 * One colour per import cycle, stable across rebuilds and far apart in hue.
 *
 * This one is a function of a *number* -- the cycle id -- rather than of a
 * name, so it is not FNV-1a and must not pretend to be: a cycle has no string
 * to hash, and hashing `"3"` would put it wherever cycle 37 lands. What it did
 * share with the three FNV-1a copies was only its shape, which is exactly the
 * thing a fourth contributor copies. It is now named for what it is -- a
 * golden-ratio sequence, the standard way to spread consecutive integers around
 * a hue wheel -- and `facade.js::hash32` is the one function that decides a
 * colour from a name.
 */
export function cycleColour(THREE, cycleId) {
  const hue = ((cycleId || 0) * 0.61803398875) % 1;
  return new THREE.Color().setHSL(hue, 0.75, 0.55);
}

// The health lens: each building takes the colour of its most pressing signal,
// in the order an architect would triage them.
export const HEALTH_COLOURS = {
  hotspot: 0xff4d2e,
  cycle: 0xb36bff,
  oversized: 0xff9a2e,
  knowledge: 0xffd23f,
  orphan: 0x8a8f99,
  violation: 0xe0245e,
  bugprone: 0xa0522d,
  codes: 0x2ec4b6,
  defect: 0xff2d55,
  hub: 0x3aa0ff,
  healthy: 0x56657a,
  // Not a health-lens band (every file with a TODO would drown the lens);
  // kept here so the pothole's colour has one home.
  debt: 0xdbbd38,
};

// Colours of the survey stakes and the delta lens (analyzer/history.py).
export const DELTA_COLOURS = { added: 0x3ddc84, grown: 0x4da3ff, shrunk: 0x9aa3ad, unchanged: 0x30343c };

/**
 * The revert mark's cool-to-hot ramp, and `HEALTH_COLOURS.hotspot` next to it.
 *
 * `HEALTH_COLOURS.hotspot` was literally the `heat` ramp's hot end
 * (0xff4d2e -> 0xff2d55 after a typo-free copy that is one value off), so a
 * defect and the top of the heat lens were two different reds that both claimed
 * to be "bad". Naming the pair here means the legend swatch, the mark on the
 * roof and the `reverts` key chip can only be the same two numbers.
 */
export const REVERT_RAMP = { cool: 0x6b7280, hot: HEALTH_COLOURS.defect };

/**
 * The colour ramps the Filter tab's lens key describes. Each lens is a
 * function of one building so the key can count how many resident buildings
 * fall in each band -- the key is the lens, not a second description of it.
 *
 * EVERY lens is here. `heat`, `era`, `territory` and `downtown` used to
 * hand-roll a `lerp` (or a pick of three literals) that the key then described
 * with a CSS gradient string typed out by hand beside it, so "stable to
 * hottest" in the key and the ramp the buildings actually carried were two
 * descriptions that could and did drift. A band here is the single statement:
 * `lensColour` grades toward `to`, `lensBand` counts it, and the key prints it.
 */
export const LENS_BANDS = {
  instability: [
    { label: 'stable foundation (I < 0.25)', colour: 0x2f9e6e, test: (b) => b.instability >= 0 && b.instability < 0.25 },
    { label: 'balanced (0.25–0.75)', colour: 0xd9b44a, test: (b) => b.instability >= 0.25 && b.instability <= 0.75 },
    { label: 'unstable leaf (I > 0.75)', colour: 0xe0533d, test: (b) => b.instability > 0.75 },
    { label: 'no resolved imports', colour: 0x3a3e46, test: (b) => !(b.instability >= 0) },
  ],
  tests: [
    { label: 'has a linked test', colour: 0x3ddc84, test: (b) => b.testedBy && b.testedBy.length > 0 },
    { label: 'untested, risky', colour: 0xff5a36, test: (b) => b.untestedRisk },
    { label: 'untested', colour: 0xc9894a, test: (b) => b.untested && !b.untestedRisk },
    { label: 'not source code', colour: 0x3a3e46, test: () => true },
  ],
  delta: [
    { label: 'added', colour: DELTA_COLOURS.added, test: (b) => b.delta === 'added' },
    { label: 'grown', colour: DELTA_COLOURS.grown, test: (b) => b.delta === 'grown' },
    { label: 'shrunk', colour: DELTA_COLOURS.shrunk, test: (b) => b.delta === 'shrunk' },
    { label: 'unchanged', colour: DELTA_COLOURS.unchanged, test: () => true },
  ],
  impact: [
    { label: 'reaches 50+ files (excluding tests and vendored)', colour: 0x5b21b6, test: (b) => (b.impact || 0) >= 50 },
    { label: '10–49 files (excluding tests and vendored)', colour: 0x8b5cf6, test: (b) => (b.impact || 0) >= 10 },
    { label: '1–9 files (excluding tests and vendored)', colour: 0xc4b5fd, test: (b) => (b.impact || 0) >= 1 },
    { label: 'nothing imports it (excluding tests and vendored)', colour: 0x33363d, test: () => true },
  ],
  trend: [
    { label: 'rising hotspot', colour: 0xff2d55, test: (b) => b.risingHotspot },
    { label: 'rising: busier this quarter', colour: 0xff8a3d, test: (b) => b.trend > 0 },
    { label: 'cooling: quieter this quarter', colour: 0x4d8dff, test: (b) => b.trend < 0 },
    { label: 'steady', colour: 0x4b5563, test: () => true },
  ],
  defects: [
    { label: 'defect-prone (top decile of fixes)', colour: 0xff2d55, test: (b) => b.isDefect },
    { label: 'bug-prone', colour: 0xa0522d, test: (b) => b.bugprone },
    { label: 'half or more of its commits are fixes', colour: 0xff8a3d, test: (b) => (b.fixCommits || 0) >= 2 && (b.fixRatio || 0) >= 0.5 },
    { label: 'some fix commits', colour: 0xd9c24a, test: (b) => (b.fixCommits || 0) > 0 },
    { label: 'no fix commits', colour: 0x3e4a44, test: () => true },
  ],
  debt: [
    { label: '5+ TODO / FIXME markers', colour: 0xffb000, test: (b) => (b.debtMarkers || []).length >= 5 },
    { label: '2–4', colour: 0xe0c050, test: (b) => (b.debtMarkers || []).length >= 2 },
    { label: '1', colour: 0xa89a5a, test: (b) => (b.debtMarkers || []).length === 1 },
    { label: 'none', colour: 0x3a3e46, test: () => true },
  ],
  depth: [
    { label: 'hub: many in, many out', colour: HEALTH_COLOURS.hub, test: (b) => b.isHub },
    { label: 'import chain 6+ deep', colour: 0xb36bff, test: (b) => (b.importDepth || 0) >= 6 },
    { label: '3–5 deep', colour: 0x7b83d9, test: (b) => (b.importDepth || 0) >= 3 },
    { label: '0–2 deep', colour: 0x3e4658, test: () => true },
  ],
  coupling: [
    { label: 'copied code (clone twin)', colour: 0x2fd4e0, test: (b) => (b.cloneOf || []).length > 0 },
    { label: 'hidden coupling (co-change, no import)', colour: 0xb07cff, test: (b) => (b.hiddenCoupling || []).length > 0 },
    { label: 'neither', colour: 0x3a3e46, test: () => true },
  ],
  complexity: [
    { label: '30+ decision points in one function', colour: 0xe0245e, test: (b) => (b.braceComplexity || 0) >= 30 },
    { label: '15–29', colour: 0xff9a2e, test: (b) => (b.braceComplexity || 0) >= 15 },
    { label: '8–14', colour: 0xd9c24a, test: (b) => (b.braceComplexity || 0) >= 8 },
    { label: 'under 8', colour: 0x4a6a5a, test: () => true },
  ],

  // ---- The four that used to be a hand-rolled lerp beside a hand-typed
  // gradient string in main.js::renderLensKey. Each `from`/`to` is the same
  // pair the lerp was already reading, so a building's colour is unchanged;
  // what changes is that the key can now COUNT the ramp instead of asserting it.

  /**
   * Heat: recent, decay-weighted churn, not lifetime totals (S4). The `value`
   * is the building's own heat, and the `label` is the key's own sentence.
   */
  heat: [
    {
      label: 'hottest third — actively churned',
      from: 0x4b5563,
      // The health lens's `hotspot` is the same red, read by name rather than
      // re-typed: the top of this ramp and a hotspot are the same judgement, and
      // two literals a digit apart is how they stopped being.
      to: HEALTH_COLOURS.hotspot,
      grade: (b) => Math.max(0, Math.min(1, b.heat || 0)),
      test: (b) => (b.heat || 0) >= 0.25,
    },
    {
      label: 'cool to amber — some churn',
      from: 0x4b5563,
      to: HEALTH_COLOURS.hotspot,
      grade: (b) => Math.max(0, Math.min(1, b.heat || 0)),
      test: (b) => (b.heat || 0) > 0,
    },
    {
      label: 'no recent churn',
      from: 0x4b5563,
      to: HEALTH_COLOURS.hotspot,
      grade: () => 0,
      test: () => true,
    },
  ],

  /**
   * Era: a tertile of the building's own age relative to the rest of the repo
   * (S3). Brick (old) -> concrete (mid) -> glass (new), which is what the three
   * literals were already picking from; the boundaries are the analyzer's own
   * tertile cuts, so the key can say how much of the city is in each.
   *
   * The catch-all carries the MID literal as its swatch, not a new grey: a
   * building the analyzer could not date is drawn in the middle tone (that is
   * what `eraColour`'s fallback always did), and a key chip in a colour the
   * city never paints is the exact drift this table exists to remove. The
   * label says why, which is the other half of it.
   */
  era: [
    { label: 'newest third', colour: 0xbfe3ef, test: (b) => b.era === 'new' },
    { label: 'middle third', colour: 0x8f97a3, test: (b) => b.era === 'mid' },
    { label: 'oldest third', colour: 0x8a5a44, test: (b) => b.era === 'old' },
    { label: 'no date in this history — drawn as the middle tone', colour: 0x8f97a3, test: () => true },
  ],

  /**
   * Territory: one author's share of a file's lines, brightened on the square
   * root so a 25% share already reads as half-lit. `value` is a function of
   * the author, because the lens carries one and the band has to follow the
   * picker's choice rather than a number baked in at build time.
   */
  territory: [
    {
      label: 'everything they wrote',
      from: 0x26282d,
      to: 0xffc24a,
      grade: (b, value) => Math.sqrt(Math.max(0, Math.min(1, value || 0))),
      test: (b, value) => (value || 0) >= 0.5,
    },
    {
      label: 'some of it',
      from: 0x26282d,
      to: 0xffc24a,
      grade: (b, value) => Math.sqrt(Math.max(0, Math.min(1, value || 0))),
      test: (b, value) => (value || 0) > 0,
    },
    {
      label: 'none of it — ghost grey',
      from: 0x26282d,
      to: 0xffc24a,
      grade: (b, value) => Math.sqrt(Math.max(0, Math.min(1, value || 0))),
      test: () => true,
    },
  ],

  /**
   * Downtown: structural centrality, from the layout's own position in the
   * import graph. Peripheral (dark) to most central (pale blue).
   */
  downtown: [
    {
      label: 'peripheral → most central',
      from: 0x2a2c31,
      to: 0x8fd6ff,
      grade: (b) => Math.max(0, Math.min(1, b.centrality || 0)),
      test: (b) => (b.centrality || 0) >= 0.5,
    },
    {
      label: 'at the edge of the graph',
      from: 0x2a2c31,
      to: 0x8fd6ff,
      grade: (b) => Math.max(0, Math.min(1, b.centrality || 0)),
      test: (b) => (b.centrality || 0) > 0,
    },
    {
      label: 'centrality 0 — lowest in its ranking (non-code files are never ranked)',
      from: 0x2a2c31,
      to: 0x8fd6ff,
      grade: () => 0,
      test: () => true,
    },
  ],
};

/**
 * The main-sequence lens is a property of the folder, not the file: every
 * building takes its district's distance from the main sequence (Martin's D).
 */
export const MAIN_SEQUENCE_BANDS = [
  { label: 'zone of pain: stable and concrete', colour: 0xe0245e, test: (d) => d && d.zone === 'pain' },
  { label: 'zone of uselessness: abstract, unused', colour: 0xb36bff, test: (d) => d && d.zone === 'uselessness' },
  { label: 'far from the main sequence (D > 0.5)', colour: 0xff9a2e, test: (d) => d && d.distance > 0.5 },
  { label: 'near the main sequence', colour: 0x2f9e6e, test: (d) => d && d.distance >= 0 },
  { label: 'too few types to say', colour: 0x3a3e46, test: () => true },
];

export function mainSequenceBand(district) {
  return MAIN_SEQUENCE_BANDS.find((band) => band.test(district)) || MAIN_SEQUENCE_BANDS[MAIN_SEQUENCE_BANDS.length - 1];
}

/**
 * One column per health signal in the census colonnade, and where that
 * signal's total is kept.
 *
 * The names are `analyzer/history.py::SIGNALS` verbatim -- schema, not
 * repository content, so the colonnade can be labelled while the city is
 * locked. The `key` is the field `analyzer/history.py::totals` files it under,
 * which is not always the plural of the signal's own name; a signal whose key
 * is missing from the census is simply not drawn, rather than drawn as zero.
 */
export const CENSUS_SIGNALS = [
  { name: 'hotspot', key: 'hotspots' },
  { name: 'oversized', key: 'oversized' },
  { name: 'cycle', key: 'cycles' },
  { name: 'violation', key: 'violations' },
  { name: 'orphan', key: 'orphans' },
  { name: 'knowledge', key: 'knowledge' },
  { name: 'untested', key: 'untested' },
  { name: 'drift', key: 'drift' },
  { name: 'bugprone', key: 'bugprone' },
  { name: 'codes', key: 'codes' },
  { name: 'defect', key: 'defects' },
  { name: 'rising', key: 'rising' },
  { name: 'hub', key: 'hubs' },
  { name: 'clone', key: 'clones' },
  { name: 'hiddencoupling', key: 'hiddenCoupling' },
];

/**
 * Debt pins for the selected building: enough to see a pattern, not a wall.
 */
const MAX_DEBT_PINS = 8;

/**
 * The district-plate kerbs. A piece is 24 triangles of plain kerbstone (48 for
 * the hazard one), so the whole city's kerb is one draw call and about
 * 100,000 triangles at the cap -- worth it for a layer that is the only thing
 * in the city showing a folder's cohesion, and bounded so it cannot become the
 * thing that costs a frame. The two budgets themselves are the `district-
 * zone-rings` and `district-cohesion-edges` rows of `PROP_BUDGETS`; what lives
 * here is the PIECE GEOMETRY, which is the part that has to stay a constant.
 */
const KERB_PIECES_PER_EDGE = 56;
const KERB_MIN_PITCH = 2.6;
const KERB_MAX_PITCH = 34;

/**
 * How many survey pegs the demotion census may put in the field (Z-272).
 *
 * Bounded, and one InstancedMesh, so saying the demotion out loud cannot become
 * the thing that costs a frame. A repository that demotes more than this gets
 * `demotionCensus.truncated` recorded alongside the field, so the bound is a
 * disclosed one rather than a silent slice.
 */
const MAX_DEMOTION_PEGS = 4000;

/**
 * How much further out than its district's radius the mid tier reaches (Z-291).
 *
 * The mid tier exists because the near set was chosen by a HARD radius cut: one
 * building inside the radius was a shaped tower with a crown, a roofline and a
 * setback, and the next one out was a cube. Two tiers put that cliff at an
 * arbitrary distance. A third puts a second edge at twice the radius, in a band
 * where the buildings are still recognisably buildings -- which is the whole
 * claim: a tower in the middle field is neither painted mass nor a box.
 *
 * Twice, not a large multiple: the mid massing is a real form and it costs real
 * triangles, and a radius the city rarely fits inside is a mid tier that is
 * really a near tier with extra steps. On a 378 m city with a 240 m district
 * radius, twice that is 480 m -- past the far side of the city from one corner,
 * short of it from the other, so the far box is a thing you see rather than a
 * thing that never happens.
 */
const MID_TIER_FACTOR = 2;

/** A building's district index, defensively: an unplaced building is district 0. */
function buildingDistrict(manifest, building) {
  return Number.isInteger(building.district) ? building.district : 0;
}

/**
 * Each district's centre, in world metres -- the number the layout already had
 * and the LOD budget had to re-guess.
 *
 * `districts[].cx/cy` is what `analyzer/emit.py` writes when it lays a folder
 * out; when a manifest is older and does not carry it, the rect's own midpoint
 * is the same number, so this never has to fall back to a guess about the
 * layout as a whole.
 */
function districtCentroids(manifest) {
  const out = [];
  for (const district of manifest.districts || []) {
    const [x, z, w, h] = district.rect;
    out.push({
      index: out.length,
      key: district.key,
      x: Number.isFinite(district.cx) ? district.cx : x + w / 2,
      z: Number.isFinite(district.cy) ? district.cy : z + h / 2,
      // The longest side of the rect, which is what "a size" means for a
      // district: the distance you have to see across it to read it.
      span: Math.max(w, h),
      diagonal: Math.hypot(w, h),
      // The layout's own count of what stands here -- the same number the
      // district's plate area is, so the LOD budget is shared out against the
      // data that already exists rather than a second count of the records.
      buildings: Math.max(0, district.buildings || 0),
    });
  }
  return out;
}

/**
 * The per-district LOD radii and the shared-out detail budget (Z-290).
 *
 * A district's radius is derived from ITS OWN size -- a quarter of the way to
 * see the whole of it -- clamped so a three-file folder does not get a 6 m
 * radius that would detail it from across the city, and a giant one does not get
 * 1800 m and take the whole frame's triangle budget on its own. The budget is
 * then shared out in proportion to how many buildings each district holds, so
 * every district is detailed at its own edge instead of the dense quarter of the
 * city consuming the whole allowance and leaving a sparse one all boxes.
 *
 * Returns the three things the caller and the self-test read: `radius` (the
 * largest district radius, which is what `refreshResident` compares travel
 * against), `perDistrict` (index -> radius) and `budget` (the total).
 */
function districtLodRadii(manifest, centroids, [bx, bz, bw, bh]) {
  const whole = Math.max(bw, bh) || 1;
  // The floor and ceiling the old global formula used, kept as the bounds of
  // the per-district one so nothing gets a radius the old code would have
  // refused outright -- and so a repository that happened to satisfy the old
  // formula district by district gets the same city, rather than a different
  // one dressed up as a fix.
  const floor = 240;
  const ceiling = Math.min(1800, whole);
  const radii = {};
  const budgets = {};
  let radius = 0;
  let budget = 0;
  let total = 0;
  for (const district of centroids) total += Math.max(0, district.buildings || 0);
  for (const district of centroids) {
    const own = Math.min(ceiling, Math.max(floor, district.diagonal * LOD_SPAN_FRACTION));
    radii[district.index] = own;
    if (own > radius) radius = own;
    // The count budget, shared out in proportion to how many buildings the
    // district holds -- `districts[].buildings`, the layout's own count, not a
    // second pass over the records. A district with no buildings gets nothing,
    // which is the point: the budget is for buildings.
    const share = total ? Math.round(((district.buildings || 0) / total) * MAX_DETAILED) : 0;
    // Every district gets at least its own worth, so a folder with a handful of
    // files is not rationed to zero by the arithmetic on a large repository.
    budgets[district.index] = Math.max(share, Math.min(district.buildings || 0, LOD_MIN_DISTRICT_BUDGET));
    budget += budgets[district.index];
  }
  if (!centroids.length) {
    radius = Math.min(1800, Math.max(floor, whole * LOD_SPAN_FRACTION));
    budget = MAX_DETAILED;
  }
  return { radius, radii, budgets, budget };
}

/** How far into a district the detail reaches, as a fraction of its diagonal. */
const LOD_SPAN_FRACTION = 0.4;
/** The floor on one district's share, so a small folder is never rationed away. */
const LOD_MIN_DISTRICT_BUDGET = 64;

/**
 * How many chips the ground lens key is built with (Z-289).
 *
 * Four is the widest band list any lens has (`complexity` and `era` both), so
 * one mesh serves every lens and a lens change is a recolour rather than a
 * rebuild. A lens with fewer bands leaves the unused chips at the seeded
 * near-black, and `lensKeyItems` returns only the live ones -- so the key
 * cannot show a band the active lens does not have.
 */
const MAX_LENS_KEY_BANDS = 4;

/**
 * The lengths the ground scale bar may be drawn at (Z-289), in world metres.
 *
 * Six of these divide into six whole graduations, and each is a number a reader
 * would choose: 60 m, 120 m, 180 m. The list is the whole point -- a bar whose
 * length is a function of the city's size but not of a number a person would
 * say is a ruler with no units on it.
 */
const SCALE_BAR_LENGTHS = [30, 60, 90, 120, 180, 240, 300, 360, 480, 600, 720, 960];

/**
 * The nesting level of the ground at a point: the innermost region containing
 * it, not the first.
 *
 * Regions nest, so a point inside three of them stands on the highest plinth.
 * Four different pieces of ground furniture had four copies of "search the
 * regions, keep the deepest" and one of them (the streets) forgot the second
 * clause; this is the one function, and it is what `plinthTop` needs in order
 * for anything drawn on the ground to be on the ground.
 */
export function levelAtPoint(manifest, regions, x, z) {
  let deepest = 0;
  for (const region of regions || []) {
    if ((region.level || 0) <= deepest) continue;
    const [rx, rz, rw, rh] = region.rect;
    if (x >= rx && x <= rx + rw && z >= rz && z <= rz + rh) deepest = region.level || 0;
  }
  return deepest;
}

/**
 * Whether one legend id means anything in this repository.
 *
 * `manifest.flags` is `analysis.flags.to_dict()`, which carries the analyzer's
 * own degeneration rules and nothing derived; the per-legend enablement -- the
 * three ids whose eligibility is a conjunction of other flags, and every id
 * that also needs the data to be non-empty -- lives on `manifest.legend`
 * (`emit.py::_enable_map`). Reading `flags` for those ids would silently answer
 * "false" and the layer would never be drawn.
 */
function legendEnabled(manifest, id) {
  const row = (manifest.legend || []).find((entry) => entry.id === id);
  return row ? row.enabled !== false : true;
}

/**
 * How much of each prop's own emissive survives in full daylight.
 *
 * A lamp that goes out completely reads as a broken model; a lamp at full
 * strength at noon reads as a city that never sleeps. These are the floors, and
 * `setGlow` takes each one to full as the sun goes down.
 */
const PROP_EMISSIVE = {
  antennas: 0.06,
  'defect-lamps': 0.12,
  'hub-collars': 0.15,
  'note-pins': 0.3,
};

/**
 * The first band a building falls in, for a banded lens.
 *
 * `value` is the one number a graded lens needs from outside the building --
 * the territory lens's author share -- and a band that does not need it ignores
 * it. A band is a test, so a lens whose bands are exhaustive counts every
 * resident building exactly once, which is what `deeper-lenses-keyed` asserts.
 */
export function lensBand(lens, building, value) {
  const bands = LENS_BANDS[lens];
  if (!bands) return null;
  return bands.find((band) => band.test(building, value)) || bands[bands.length - 1];
}

// Everything that stands on or around a building rather than being one: the
// History slider hides these while it replays the past, because a crane or a
// hazard barrier describes the city as it is now, not as it was then.
const PROP_PREFIXES = [
  'roof-props', 'cranes', 'heat-beacons', 'scaffolding', 'antennas', 'sole-tenant-markers', 'knowledge-flags',
  'hazard-barriers', 'raking-shores', 'vacant-boards', 'cycle-pennants', 'no-entry-signs', 'traffic-cones',
  'cross-bracing', 'survey-stakes', 'owner-notices', 'note-pins', 'smoke-plumes', 'potholes', 'code-notices',
  'defect-lamps', 'hub-collars', 'debt-tags', 'debt-haze', 'debt-pins', 'grade-masts', 'zombie-marks',
  'revert-marks', 'district-zone-rings', 'district-cohesion-edges', 'harbour-crates', 'harbour-gantries',
];

/**
 * The grade a folder's health score puts on the A-F ramp.
 *
 * One function for the DOM badge, the mast's plate and the district plate's
 * rim, so the letter on a label and the colour of a mast can never disagree
 * about the same folder.
 */
const GRADE_RAMP = {
  A: 0x4ade80,
  B: 0x9ad94f,
  C: 0xe8c33c,
  D: 0xf0913c,
  F: 0xe04a4a,
};

/** The colour a grade's mast plate takes. */
function gradeColour(grade) {
  return GRADE_RAMP[grade] || 0x6b7280;
}
export function healthSignal(building, flags = {}) {
  if (flags.hotspots && building.isHotspot) return 'hotspot';
  if (flags.defects && building.isDefect) return 'defect';
  if (flags.imports && building.cycle) return 'cycle';
  if (flags.layering && building.violations) return 'violation';
  if (flags.defects && building.bugprone) return 'bugprone';
  if (flags.hubs && building.isHub) return 'hub';
  if (building.oversized) return 'oversized';
  if (flags.codes && building.codeViolations && building.codeViolations.length) return 'codes';
  if (flags.knowledge && building.knowledgeRisk) return 'knowledge';
  if (flags.imports && building.orphan) return 'orphan';
  return 'healthy';
}

/**
 * The eight massing geometries, built once for the life of the page.
 *
 * Streaming rebuilds the city whenever the working set changes, and rebuilding
 * eight merged geometries on every chunk boundary would be a stutter for no
 * reason: they never depend on which buildings are resident.
 */
const MASSING_CACHE = new Map();

export const ARCHETYPE_COLORS = {
  tower: 0x8895a8,
  slab: 0x74808f,
  warehouse: 0x646d7a,
  silo: 0x9b8b6d,
  monument: 0xa093b0,
  town_hall: 0xd9a441,
  park: 0x4f7d4d,
  ruin: 0x4a4d55,
};

const ARCHETYPE_NAMES = {
  tower: 'tower',
  slab: 'slab',
  warehouse: 'warehouse',
  silo: 'silo',
  monument: 'monument',
  town_hall: 'town hall',
  park: 'park',
  ruin: 'ruin',
};

export function archetypeLabel(name) {
  return ARCHETYPE_NAMES[name] || name;
}

/** A second, decorrelated number from one seed, so X and Z jitter differ. */
function seedOffset(seed) {
  const x = Math.sin(seed * 127.1) * 43758.5453;
  return x - Math.floor(x);
}

/**
 * How tall one storey is on a given building, in metres.
 *
 * Where the parser found floors -- functions, classes, headings, notebook cells
 * -- the window rows *are* those floors: a three-function module gets three rows
 * of windows and a forty-class one gets forty, at a glance, from the street.
 * Files the parser could not read fall back to a seeded storey height so they
 * still differ from their neighbours.
 */
function storeyHeight(building, seed) {
  const floors = building.floors || 0;
  const height = building.height || 3;
  if (floors > 0) return Math.min(4.4, Math.max(2.5, height / floors));
  return 2.9 + seed * 1.4;
}

/**
 * A soft round glow, drawn once and reused by every beacon.
 *
 * The lamp's halo cannot be geometry: an additive icosahedron shows its own
 * facets and reads as a red ball bolted to the mast. A camera-facing point with
 * a radial falloff is a glow at any distance and any angle, and one `Points`
 * object carries every beacon in the city in a single draw call.
 */
function makeGlowTexture(THREE) {
  const size = 64;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext('2d');
  const gradient = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  gradient.addColorStop(0, 'rgba(255,255,255,1)');
  gradient.addColorStop(0.25, 'rgba(255,255,255,0.5)');
  gradient.addColorStop(0.6, 'rgba(255,255,255,0.12)');
  gradient.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, size, size);
  return new THREE.CanvasTexture(canvas);
}

/**
 * The census colonnade's axis: one signal name per column, set along the row
 * direction so a fourteen-letter name fits the depth of a row rather than
 * fighting the pitch of a metre and a half.
 *
 * `aspect` is the plate's width over its depth, and the canvas is sized to it,
 * because a texture stretched from an 8:1 canvas onto an 18:1 plate turns every
 * letter into a smear -- and a chart axis that cannot be read is worse than no
 * axis at all.
 */
function makeCensusLegendTexture(columns, aspect) {
  const width = 1024;
  const height = Math.max(96, Math.round(1024 / Math.max(1, aspect)));
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#2f3542';
  ctx.fillRect(0, 0, width, height);
  ctx.strokeStyle = 'rgba(216,201,164,0.28)';
  ctx.lineWidth = 2;
  const slot = width / columns.length;
  const label = Math.round(height * 0.3);
  columns.forEach((signal, index) => {
    ctx.beginPath();
    ctx.moveTo(index * slot, 4);
    ctx.lineTo(index * slot, height - 4);
    ctx.stroke();
    ctx.save();
    ctx.translate(index * slot + slot / 2 + label * 0.36, height / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.fillStyle = '#e6dcc4';
    ctx.font = `600 ${label}px system-ui, -apple-system, "Segoe UI", sans-serif`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(signal.name, 0, 0);
    ctx.restore();
  });
  return new THREE.CanvasTexture(canvas);
}

/**
 * The A/I plane the main-sequence dots sit on: a grid, the A + I = 1 diagonal,
 * and the two zones shaded, so a dot is read against the diagram rather than
 * against nothing. `I` runs along X and `A` up the canvas, which is the
 * orientation the SVG versions in `main.js` and `tour.js` use, so the three
 * drawings of this chart can be compared.
 */
function makeMainSequenceTexture(THREE) {
  const size = 512;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#232833';
  ctx.fillRect(0, 0, size, size);
  // The two zones, before the grid, so the grid draws over them.
  ctx.fillStyle = 'rgba(224,36,94,0.16)';
  ctx.beginPath();
  ctx.moveTo(0, size);
  ctx.lineTo(size, size);
  ctx.lineTo(size, 0);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = 'rgba(179,107,255,0.14)';
  ctx.beginPath();
  ctx.moveTo(0, 0);
  ctx.lineTo(size, 0);
  ctx.lineTo(0, size);
  ctx.closePath();
  ctx.fill();
  ctx.strokeStyle = 'rgba(180,190,210,0.22)';
  ctx.lineWidth = 1;
  for (let i = 1; i < 10; i += 1) {
    ctx.beginPath();
    ctx.moveTo((i * size) / 10, 0);
    ctx.lineTo((i * size) / 10, size);
    ctx.moveTo(0, (i * size) / 10);
    ctx.lineTo(size, (i * size) / 10);
    ctx.stroke();
  }
  // The main sequence itself: A + I = 1, corner to corner.
  ctx.strokeStyle = '#f2c14e';
  ctx.lineWidth = 4;
  ctx.setLineDash([16, 10]);
  ctx.beginPath();
  ctx.moveTo(0, size);
  ctx.lineTo(size, 0);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.strokeStyle = 'rgba(242,193,78,0.55)';
  ctx.lineWidth = 3;
  ctx.strokeRect(2, 2, size - 4, size - 4);
  ctx.font = '600 26px system-ui, -apple-system, "Segoe UI", sans-serif';
  ctx.fillStyle = '#e0245e';
  ctx.textAlign = 'right';
  ctx.fillText('zone of pain', size - 18, size - 20);
  ctx.fillStyle = '#b36bff';
  ctx.textAlign = 'left';
  ctx.fillText('uselessness', 18, 38);
  ctx.fillStyle = '#9fb0c6';
  ctx.textAlign = 'right';
  ctx.fillText('I  1.0', size - 18, size - 56);
  ctx.textAlign = 'left';
  ctx.fillText('A  1.0', 18, 76);
  const texture = new THREE.CanvasTexture(canvas);
  texture.anisotropy = 4;
  return texture;
}

/** Ground: dark asphalt with a faint grid so motion reads at low altitude. */
export function makeGroundTexture(THREE) {
  const size = 256;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#12161f';
  ctx.fillRect(0, 0, size, size);
  ctx.strokeStyle = 'rgba(148,163,184,0.10)';
  ctx.lineWidth = 1;
  for (let i = 0; i <= size; i += 32) {
    ctx.beginPath();
    ctx.moveTo(i, 0);
    ctx.lineTo(i, size);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(0, i);
    ctx.lineTo(size, i);
    ctx.stroke();
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  return texture;
}

/**
 * Categorical colours for languages: the common ones get fixed, clearly
 * different colours (close to what people already associate with them), and
 * anything else draws from a spare palette by a stable hash -- far apart in
 * hue, unlike a raw hash hue, where two languages often landed a shade apart.
 */
const LANGUAGE_COLOURS = {
  python: 0x4b8bd6, javascript: 0xf0d54a, typescript: 0x3fa7e6, java: 0xe07b39, go: 0x3fc8c8, rust: 0xd4674a,
  c: 0x8e9ab0, cpp: 0xd05a8a, csharp: 0x6fbf5c, kotlin: 0xa678e8, swift: 0xff8a4a, ruby: 0xd94545, php: 0x8f8fdc,
  scala: 0xdc4f63, shell: 0x8ccf6a, html: 0xe8663d, css: 0x9b6fe0, markdown: 0xb8c4d6, json: 0xc9a64a,
  yaml: 0xcf7fb0, notebook: 0xf29a45, sql: 0x5fb3a8, csv: 0xa89060, text: 0x9aa3ad, toml: 0xa0845c, xml: 0x7fa36a,
  vue: 0x4fc08d, svelte: 0xff6a3d, dart: 0x40b4c4, lua: 0x5a6ee0, r: 0x5b8fd1, julia: 0x9a5fc4, binary: 0x5d6470,
};
const SPARE_COLOURS = [0x56b4e9, 0xe69f00, 0x009e73, 0xf0e442, 0xcc79a7, 0xd55e00, 0x0072b2, 0x9ad0ec, 0xc9a0dc, 0x8dd3c7, 0xfb8072, 0xbebada];

/**
 * A stable, well-separated colour for any category name (a language, an author).
 *
 * The two call sites -- a language's category colour and an author's spare-
 * palette pick -- used to carry their own copies of the FNV-1a loop, and an
 * author tint in `tintFor` used a third copy to get a hue. They are the same
 * hash of the same string, so they are now one function (`facade.js::hash32`)
 * and cannot disagree; the values are byte-identical to what they were.
 */
export function categoryColour(text, table = LANGUAGE_COLOURS) {
  if (!text) return 0x777777;
  if (table && table[text] !== undefined) return table[text];
  return SPARE_COLOURS[hash32(text) % SPARE_COLOURS.length];
}

/**
 * Tint a base colour toward an author's hue.
 *
 * Only used when the manifest says authorship is meaningful; a single-author
 * repo falls back to the neutral palette rather than drawing a one-entry scale.
 */
function tintFor(THREE, baseHex, author, strength) {
  const base = new THREE.Color(baseHex);
  if (!author) return base;
  const authorColor = new THREE.Color().setHSL(stableHue(author), 0.42, 0.55);
  return base.clone().lerp(authorColor, strength);
}

/**
 * One building's colour under a lens, written into `out` (a THREE.Color).
 *
 * The city and the minimap both paint with this, so a district on the map is
 * the same colour as its buildings on screen.
 */
export function lensColour(THREE, source, lens, building, archetype, territoryAuthor, out) {
  const manifest = source.manifest;
  const authorTint = Boolean(manifest.flags && manifest.flags.authorship);
  if (lens === 'language') return out.set(categoryColour(source.s(building.language)));
  if (lens === 'author') {
    const author = authorTint ? source.s(building.author) : '';
    return out.set(author ? categoryColour(author, null) : 0x777777);
  }
  if (lens === 'mainsequence') return out.set(mainSequenceBand(manifest.districts && manifest.districts[building.district]).colour);
  // Every remaining lens is a table row. `heat`, `era`, `territory` and
  // `downtown` were four hand-rolled lerps that the key described with three
  // hand-typed CSS gradients; they are bands now, and the lerp below is the one
  // place a graded ramp is evaluated -- so the swatch the key prints is the ramp
  // the building carries, read from the same object.
  if (lens === 'territory') {
    // One author's territory: brightness is their share of the file's lines, so
    // where they wrote everything glows and where they wrote nothing is ghost
    // grey. The share is the one number the band cannot derive for itself,
    // because which author the lens is about is the reader's pick.
    const share = (building.authorShares || []).find(([name]) => source.s(name) === territoryAuthor);
    return gradeBand(THREE, out, lensBand('territory', building, share ? share[1] : 0), building, share ? share[1] : 0);
  }
  if (lens === 'era') return out.set(eraColour(building.era));
  if (LENS_BANDS[lens]) return gradeBand(THREE, out, lensBand(lens, building, 0), building, 0);
  if (lens === 'health') return out.set(HEALTH_COLOURS[healthSignal(building, manifest.flags || {})]);
  const author = authorTint ? source.s(building.author) : '';
  out.copy(tintFor(THREE, ARCHETYPE_COLORS[archetype] || 0x777777, author, author ? 0.45 : 0));
  const downtownEligible = Boolean(manifest.flags && manifest.flags.centrality);
  if (downtownEligible && building.downtown) out.lerp(new THREE.Color(0x8fd6ff), 0.4);
  return out;
}

/**
 * The colour a band grades to: one `lerp` for every ramp in `LENS_BANDS`.
 *
 * A flat band is its own colour; a graded one is `from` toward `to` by the
 * band's own `grade`, which is the number its label describes. There is no
 * fourth copy of this expression: `lensColour` and the lens key both land here,
 * which is the whole reason the four hand-rolled lerps went away.
 */
function gradeBand(THREE, out, band, building, value) {
  if (!band) return out.set(0x777777);
  if (band.colour !== undefined) return out.set(band.colour);
  return out.set(band.from).lerp(new THREE.Color(band.to), band.grade ? band.grade(building, value) : 0);
}

/** `#rrggbb` for one band colour -- the lens key's chip, and nothing else. */
function bandHex(colour) {
  return `#${(colour === undefined ? 0x777777 : colour).toString(16).padStart(6, '0')}`;
}

/**
 * The swatch one band prints as.
 *
 * A flat band is its colour; a ramp is a CSS gradient built FROM the band, so
 * the key's "stable to hottest" chip is the two colours the buildings are
 * actually graded between. This is what `main.js::renderLensKey` calls instead
 * of typing `linear-gradient(90deg,#4b5563,#ff4d2e)` beside the lerp it
 * describes -- the gradient is now derived from `LENS_BANDS`, so it cannot
 * drift from the ramp.
 */
export function lensBandSwatch(band) {
  if (!band) return bandHex(0x777777);
  if (band.colour !== undefined) return bandHex(band.colour);
  return `linear-gradient(90deg,${bandHex(band.from)},${bandHex(band.to)})`;
}

/**
 * The one author's share of one file's lines, as `lensColour` reads it.
 *
 * The territory lens is the only lens whose band cannot derive its own number:
 * which author the lens is about is the reader's pick, made in a dropdown, not
 * anything on the record. So the share is resolved here, once, and both the
 * colour and the key's count read it from this function.
 */
export function territoryShare(source, building, territoryAuthor) {
  if (!territoryAuthor) return 0;
  const share = (building.authorShares || []).find(([name]) => source.s(name) === territoryAuthor);
  return share ? share[1] : 0;
}

/**
 * The band a building falls in for any lens, with the outside numbers supplied.
 *
 * `main.js::renderLensKey` calls this rather than `lensBand` directly, so the
 * key and `lensColour` cannot disagree about which band a building is in --
 * which is the whole claim of `LENS_BANDS` being the one table.
 */
export function lensBandFor(lens, source, building, territoryAuthor) {
  if (lens === 'territory') {
    return lensBand(lens, building, territoryShare(source, building, territoryAuthor));
  }
  return lensBand(lens, building, 0);
}

/** The three era literals, named once so `LENS_BANDS.era` can list them. */
const ERA_COLOURS = { old: 0x8a5a44, mid: 0x8f97a3, new: 0xbfe3ef };
function eraColour(era) {
  return ERA_COLOURS[era] || ERA_COLOURS.mid;
}

export class CityMesh {
  constructor(THREE, source) {
    this.THREE = THREE;
    this.source = source;
    this.group = new THREE.Group();
    this.group.name = 'city';
    this.records = new Map(); // instanced mesh uuid -> building records
    this.meshes = new Map();  // instanced mesh uuid -> the mesh itself
    this.maxHeight = 1;
    // What each per-cluster cap actually cost on the last build: one row per
    // TRUNCATED cluster, `{ id, cluster, kept, dropped, candidates, budget,
    // order }`. Empty on a repository small enough that no cap bit, which is
    // the honest answer for that repository rather than a missing disclosure.
    // `main.js` renders it; nothing in here reads it back (Z-271).
    this.propCaps = [];
    // The far-tier demotion record (Z-272): how many of this build's buildings
    // fell to the far tier, and the marker cluster that says so on the ground.
    this.demoted = 0;
  }

  /**
   * Build the whole city from a list of building records.
   * Returns the THREE.Group; raycasting uses `this.records`.
   */
  build(buildings, options = {}) {
    const THREE = this.THREE;
    const manifest = this.source.manifest;
    const [bx, bz, bw, bh] = manifest.bounds;
    this.maxHeight = Math.max(1, ...buildings.map((b) => b.height || 0));

    // The manifest's degeneration flags decide whether a legend entry *can*
    // mean anything in this repository; the Keys panel decides whether the
    // reader wants it on screen. Each layer is therefore resolved as an
    // explicit option first, falling back to the flag, so switching one off by
    // hand is the same code path the flag already takes rather than a second
    // way of hiding geometry.
    const flag = (name) => Boolean(manifest.flags && manifest.flags[name]);
    const option = (name, fallback) =>
      options[name] === undefined ? fallback : Boolean(options[name]);
    const authorTint = option('authorTint', flag('authorship'));
    // Material colours under the archetype lens; one flat colour under any other.
    this.multicolour = options.multicolour === undefined ? true : Boolean(options.multicolour);
    const multicolour = this.multicolour;
    const litCap = options.litCap === undefined ? 1 : options.litCap;

    // Level of detail, budgeted PER DISTRICT against the centroids the layout
    // already computed (Z-290).
    //
    // It used to be two global guesses over a layout that already knows where
    // every district's centre is: `clamp(span * 0.75, 240, 1800)` and
    // `MAX_DETAILED = 6000`. Both guess wrong in the same direction. The
    // radius guesses from the WHOLE bounding square, so a repository whose
    // districts cluster in one corner gets a radius big enough to detail
    // everything and never exercises the far tier -- and `main.js`'s existing
    // "city fits inside one LOD radius" case proves that, which is a degenerate
    // repository being reported as a feature. The count is flat, so a
    // thousand-building district in the middle of a lake of impostors spends its
    // whole share on empty ground.
    //
    // A district's own size is the honest radius for it, and the budget is
    // shared out in proportion to how many buildings each district has, so
    // every district is detailed at ITS OWN edge. `lodRadius` is reported as the
    // largest of them: `main.js::refreshResident` compares the camera's travel
    // against it, and the old contract was "the radius" -- this keeps that
    // meaning while saying which districts it came from.
    const centroids = districtCentroids(manifest);
    const budgeted = districtLodRadii(manifest, centroids, [bx, bz, bw, bh]);
    // A single viewer-wide radius still wins when one is given, because a
    // self-test and a saved view both set it on purpose; the per-district
    // budgets stay in place, since an override of the RADIUS was never an
    // override of the count.
    const lodNear = options.lodNear !== undefined
      ? { radius: options.lodNear, radii: budgeted.radii, budgets: budgeted.budgets, budget: budgeted.budget }
      : budgeted;
    this.lodRadius = lodNear.radius;
    this.lodRadii = lodNear.radii;
    this.lodBudget = lodNear.budget;
    const detailBudget = options.lodNear !== undefined ? MAX_DETAILED : lodNear.budget;
    const cameraXZ = options.cameraXZ || null;
    const { radii, budgets } = lodNear;
    // An explicit radius override replaces every district's radius with that
    // one number -- that is what "one radius" means, and it is what a self-test
    // and a saved view mean when they set it.
    if (options.lodNear !== undefined) {
      for (const key of Object.keys(radii)) radii[key] = options.lodNear;
    }

    // Detail is budgeted twice: by radius, and then by count. The radius alone
    // is not enough -- a dense repository can put ten thousand buildings inside
    // it -- so the nearest share of the budget wins the detailed massing and the
    // rest fall to the mid tier or the far one. Nothing disappears; only its
    // triangle count does.
    const ranked = [];
    for (const building of buildings) {
      const dx = (building.x || 0) - (cameraXZ ? cameraXZ.x : 0);
      const dz = (building.y || 0) - (cameraXZ ? cameraXZ.z : 0);
      ranked.push({ building, distance: cameraXZ ? Math.hypot(dx, dz) : 0 });
    }
    if (cameraXZ && ranked.length > detailBudget) ranked.sort((a, b) => a.distance - b.distance);

    const byArchetype = new Map();
    ranked.forEach((entry, rank) => {
      const key = entry.building.archetype || 'warehouse';
      if (!byArchetype.has(key)) byArchetype.set(key, { near: [], mid: [], far: [] });
      const index = buildingDistrict(manifest, entry.building);
      // The three tests, in order, and each one has to be stated: this district's
      // OWN radius and this district's OWN share of the count budget (Z-290),
      // then the mid tier's wider reach (Z-291). A building inside both budget
      // and radius is near; a building past the radius but inside twice it is
      // MID; past that it is the far box. Before the mid tier, that second
      // boundary was the cliff -- one building a shaped tower, the next a cube,
      // with nothing between.
      if (rank < budgets[index] && entry.distance <= radii[index]) byArchetype.get(key).near.push(entry.building);
      else if (entry.distance <= radii[index] * MID_TIER_FACTOR) byArchetype.get(key).mid.push(entry.building);
      else byArchetype.get(key).far.push(entry.building);
    });

    const far = farGeometry(THREE);
    const weathering = option('weathering', flag('recency'));

    const matrix = new THREE.Matrix4();
    const colour = new THREE.Color();
    const roofCandidates = [];
    const craneCandidates = [];
    const beaconCandidates = [];
    const scaffoldCandidates = [];
    const antennaCandidates = [];
    const soleTenantCandidates = [];
    const knowledgeCandidates = [];
    const barrierCandidates = [];
    const shoreCandidates = [];
    const vacantCandidates = [];
    const pennantCandidates = [];
    const signCandidates = [];
    const coneCandidates = [];
    const braceCandidates = [];
    const stakeCandidates = [];
    const noticeCandidates = [];
    const pinCandidates = [];
    const ghostCandidates = [];
    const smokeCandidates = [];
    const potholeCandidates = [];
    const codeCandidates = [];
    const lampCandidates = [];
    const collarCandidates = [];
    const tagCandidates = [];
    const hazeCandidates = [];
    const zombieCandidates = [];
    const revertCandidates = [];
    // The far tier's own props, and the demotion census that counts them
    // (Z-272). Six lists, six instanced clusters, one draw call each: the
    // far-tier prop count is a function of the FEATURE SET and not of how many
    // buildings fell over the horizon.
    const farStakeCandidates = [];
    const farBarrierCandidates = [];
    const farNoticeCandidates = [];
    const farCollarCandidates = [];
    const farZombieCandidates = [];
    const farRevertCandidates = [];
    const notes = options.notes || null;
    const defectEligible = option('defects', flag('defects'));
    const hubEligible = option('hubs', flag('hubs'));
    const debtEligible = option('debt', flag('debt'));
    const violationEligible = option('violations', flag('layering'));
    const untestedEligible = option('untested', flag('tests'));
    const complexityEligible = option('complexity', flag('complexity'));
    const deltaEligible = option('delta', flag('delta'));
    const codeownersEligible = option('codeowners', flag('codeowners'));
    const hotspotEligible = option('hotspots', flag('hotspots'));
    const oversizedEligible = option('oversized', true);
    const orphanEligible = option('orphans', flag('imports'));
    const cycleEligible = option('cycles', flag('imports'));
    const knowledgeEligible = option('knowledge', flag('knowledge'));
    const churnEligible = option('churn', flag('churn'));
    const ageEligible = option('age', flag('age'));
    const downtownEligible = option('downtown', flag('centrality'));
    const bugproneEligible = option('bugprone', flag('defects'));
    const codesEligible = option('codes', flag('codes'));
    // The two that were numbers with no form: a zombie's conjunction of age,
    // imports and tests, and a revert ratio measured over commits whose
    // subject says the change was undone. Both are gated on the legend's own
    // enablement, which is where `emit.py::_enable_map` puts an eligibility
    // that is a conjunction of other flags.
    const zombieEligible = option('zombie', legendEnabled(manifest, 'zombie'));
    const revertEligible = option('reverts', legendEnabled(manifest, 'reverts'));
    const glass = new THREE.Color(0x8fd6ff);
    // Z-272: what the far tier is about to cost, counted as it is decided
    // rather than inferred afterwards. `demoted` is how many buildings take the
    // plain box; every one of them loses all but two of the thirty-plus prop
    // clusters, and that is the number the disclosure is made of.
    let demotedCount = 0;

    for (const [archetype, tiers] of byArchetype) {
      // Three tiers, three instanced meshes, one per archetype per tier. The
      // draw-call count is still a function of the feature set and not of the
      // building count -- a mid tier is three more meshes for a city that has
      // buildings in the mid band and none at all for a city that does not.
      for (const tier of ['near', 'mid', 'far']) {
      const members = tiers[tier];
      if (!members.length) continue;
      const detailed = tier === 'near';
      if (tier === 'far') demotedCount += members.length;
      const material = new THREE.MeshStandardMaterial({
        color: 0xffffff,
        roughness: archetype === 'park' ? 0.95 : archetype === 'monument' ? 0.32 : archetype === 'town_hall' ? 0.68 : 0.72,
        metalness: archetype === 'monument' ? 0.5 : 0.08,
        emissive: new THREE.Color(0xffffff),
        emissiveIntensity: 0,
        // Every detailed form paints its own materials in vertex colours --
        // see `parts/` -- so one material can carry the separation that makes a
        // building read as built rather than extruded. Only the detailed tier:
        // the far tier is a plain box with no colour attribute, and a material
        // that expects one renders it black. Off under a data lens.
        vertexColors: detailed && multicolour && PAINTED.has(archetype),
      });
      patchFacade(material, { hasWindows: WINDOWED.has(archetype), detail: detailed });

      // The mid tier's massing (Z-291): a real form -- a shaft, a setback and
      // a crown, which is what makes a tower read as a TOWER -- built with a
      // count per part small enough to stay cheap at a distance where a detailed
      // form is a dozen pixels wide. `mid:true` asks `shapes.js` for the
      // low-count part rather than the detailed one, so it is a LOD question
      // answered where the geometry is defined.
      const geometry = detailed
        ? nearGeometry(THREE, archetype, MASSING_CACHE).clone()
        : tier === 'mid'
          ? midGeometry(THREE, archetype, MASSING_CACHE).clone()
          : far.clone();
      const mesh = new THREE.InstancedMesh(geometry, material, members.length);
      mesh.name = `buildings-${archetype}${detailed ? '' : tier === 'mid' ? '-mid' : '-far'}`;
      mesh.castShadow = detailed && archetype !== 'park';
      mesh.receiveShadow = detailed;
      // The displaced crowns and setbacks have to reach the shadow map too.
      if (mesh.castShadow) mesh.customDepthMaterial = makeMassingDepthMaterial(THREE);

      // (lit, style, weather, hover) per instance, in one attribute. A
      // building already spends eleven of the sixteen vertex attribute slots
      // WebGL guarantees, and the highlight needs a channel of its own rather
      // than borrowing the lit-window one.
      const traits = new Float32Array(members.length * 4);
      const seeds = new Float32Array(members.length);
      const storeys = new Float32Array(members.length);
      const lit = new Float32Array(members.length);

      members.forEach((building, index) => {
        // The building stands on its district's plinth, and so does every prop
        // on it. `base` is the ground this building's own surface begins at: the
        // plinth of the region its district plate is laid on, which is up to
        // PLINTH_STEP * PLINTH_LEVELS = 0.42 m above the world datum. It used to
        // be computed and then thrown away -- the matrix said `y = 0` -- so in
        // every nested folder the first 0.42 m of every building was inside its
        // own plate, and the plinth shadow drew a step the buildings did not
        // stand on. `height` stays the drawn height above `base`, so every
        // rooftop prop below adds `base` back rather than re-deriving it.
        const districtRecord = manifest.districts && manifest.districts[building.district];
        const base = plinthTop(districtRecord ? districtRecord.level : 0);
        const x = (building.x || 0) + (building.width || 4) / 2;
        const z = (building.y || 0) + (building.depth || 4) / 2;
        // Civic forms are drawn a little larger than their plot. City Hall has a
        // reserved plaza; a town hall is one README among the blocks around it,
        // and at city scale a faithful footprint leaves it looking like any
        // other one of them. Scaling about the footprint centre keeps it on its
        // plot, and collision, hover and the detail report all still measure the
        // real footprint -- only the drawn massing is exaggerated.
        //
        // Everything downstream of the footprint -- the massing, and the props
        // that stand on it -- is measured from the *drawn* dimensions, or a
        // crane would be planted at the data height and sink into a roof that is
        // drawn fifteen percent higher.
        const landmark = LANDMARK_SCALE[archetype] || 1;
        const width = (building.width || 4) * landmark;
        const depth = (building.depth || 4) * landmark;
        const height = (building.height || 3) * landmark;
        matrix.makeScale(width, height, depth);
        matrix.setPosition(x, base, z);
        mesh.setMatrixAt(index, matrix);

        const author = authorTint ? this.source.s(building.author) : '';
        colour.copy(baseColourFor(THREE, archetype, detailed, multicolour, author));
        // Downtown: a glass tint on top of whatever archetype/author colour
        // already applies, so "this file is structurally central" reads
        // alongside the existing tint rather than replacing it.
        if (downtownEligible && building.downtown) colour.lerp(glass, 0.4);
        mesh.setColorAt(index, colour);

        // Parks and monuments carry no windows; everything else glows in
        // proportion to how documented it is.
        const value = building.lit === null || building.lit === undefined
          ? (archetype === 'park' ? 0 : 0.18)
          : building.lit;
        // A vacant building is boarded up: its windows go dark whatever its
        // documentation says, which is what makes a vacancy read from the air.
        const vacant = orphanEligible && building.orphan;
        lit[index] = vacant ? 0 : Math.min(litCap, Math.max(0, value));
        traits[index * 4] = lit[index];
        traits[index * 4 + 1] = styleFor(building);

        const seed = seedFor(building);
        seeds[index] = seed;
        storeys[index] = storeyHeight(building, seed);
        // Weathering only when the repository has enough history for "days
        // since last commit" to mean anything; a shallow clone gets clean walls
        // rather than a made-up patina. Saturates at two years.
        traits[index * 4 + 2] = weathering
          ? Math.min(1, (building.recencyDays || 0) / 730)
          : 0;

        // Detailed tier only. The far tier's massing is a plain box with no
        // terrace to stand on, so clutter there would either float above the
        // roofline or be buried inside it -- and at that range it is a pixel.
        const deck = ROOF_DECK[archetype];
        if (detailed && deck !== undefined && height > 9) {
          roofCandidates.push({ x, z, width, depth, height, deck, seed, base });
        }

        // Cranes mark the top decile of churn -- "this file is under active
        // construction" -- and only when the repo has enough commit history
        // for churn to mean anything (the same rule the legend already states).
        if (detailed && churnEligible && building.topChurn) {
          craneCandidates.push({ x, z, width, depth, height, seed, base });
        } else if (detailed && churnEligible && building.heat > 0) {
          // Below the crane's top-decile cutoff: a graded rooftop beacon
          // instead, so "somewhat active" is still visible and distinct from
          // "quiet". Bucketed by tier rather than a continuous shader.
          beaconCandidates.push({ x, z, width, depth, height, heat: building.heat, base });
        }

        // Scaffolding wraps the building's own exact footprint and height, so
        // it is built from the same matrix as the building itself rather than
        // a separately-scaled prop.
        if (detailed && ageEligible && building.isNew) {
          scaffoldCandidates.push(matrix.clone());
        }

        if (detailed && downtownEligible && building.downtown) {
          antennaCandidates.push({ x, z, width, depth, height, base });
        }

        // The owner has moved out: a red flag replaces the sole-tenant one, so
        // one corner never carries two flags that say nearly the same thing.
        if (detailed && knowledgeEligible && building.knowledgeRisk) {
          knowledgeCandidates.push({ x, z, width, depth, base, awayDays: building.ownerAwayDays || 0 });
        } else if (detailed && authorTint && building.soleTenant) {
          soleTenantCandidates.push({ x, z, width, depth, base, share: building.ownership || 0 });
        }

        if (detailed && hotspotEligible && building.isHotspot) {
          barrierCandidates.push({ x, z, width, depth, height, base, heat: building.heat || 0 });
        }
        if (detailed && oversizedEligible && building.oversized) {
          shoreCandidates.push({ x, z, width, depth, height, base });
        }
        if (detailed && vacant) {
          vacantCandidates.push({ x, z, width, depth, height, base });
        }
        if (detailed && cycleEligible && building.cycle) {
          pennantCandidates.push({ x, z, width, depth, height, cycle: building.cycle, base });
        }
        if (detailed && violationEligible && building.violations) {
          signCandidates.push({ x, z, width, depth, base });
        }
        if (detailed && untestedEligible && building.untestedRisk) {
          coneCandidates.push({ x, z, width, depth, base });
        }
        if (detailed && complexityEligible && building.braced) {
          braceCandidates.push({ x, z, width, depth, height, base });
        }
        if (detailed && deltaEligible && building.delta) {
          stakeCandidates.push({ x, z, width, depth, base, delta: building.delta });
        }
        // A ghost of the building as it stood at the baseline: any tier, so
        // the change reads from the plan view too. On the district's plinth,
        // like every other ground annotation -- a frame drawn at y = 0 is
        // buried up to PLINTH_STEP * 3 in a nested folder, which is the bottom
        // of the very box whose height the frame exists to show.
        if (deltaEligible && building.baselineHeight) {
          ghostCandidates.push({ x, z, width, depth, base, height: building.baselineHeight * landmark, delta: building.delta });
        }
        if (detailed && codeownersEligible && building.ownerDrift) {
          noticeCandidates.push({ x, z, width, depth, base });
        }
        // ---- The far tier's own props (Z-272). Each of these is a cluster the
        // detailed tier draws in full and the far tier had NO form for at all,
        // so a demoted building lost the signal entirely. They are pushed
        // unconditionally and filtered by tier below, so which clusters have a
        // far form is one `if` and not a judgement repeated per signal.
        if (!detailed && deltaEligible && building.delta) {
          farStakeCandidates.push({ x, z, width, depth, base });
        }
        if (!detailed && hotspotEligible && building.isHotspot) {
          farBarrierCandidates.push({ x, z, width, depth, height, base });
        }
        if (!detailed && codeownersEligible && building.ownerDrift) {
          farNoticeCandidates.push({ x, z, width, depth, base });
        }
        if (!detailed && hubEligible && building.isHub && height > 6) {
          farCollarCandidates.push({ x, z, width, depth, height, base });
        }
        if (!detailed && zombieEligible && building.zombie) {
          farZombieCandidates.push({ x, z, width, depth, height, base });
        }
        if (!detailed && revertEligible && building.revertRatio > 0.2) {
          farRevertCandidates.push({ x, z, width, depth, height, base });
        }
        if (detailed && bugproneEligible && building.bugprone) {
          smokeCandidates.push({ x, z, width, depth, height, base });
        }
        if (detailed && debtEligible && building.debt > 0) {
          potholeCandidates.push({ x, z, width, depth, base, debt: building.debt });
        }
        if (detailed && codesEligible && building.codeViolations && building.codeViolations.length) {
          codeCandidates.push({ x, z, width, depth, base });
        }
        if (detailed && defectEligible && building.isDefect) {
          lampCandidates.push({
            x, z, width, depth, height, base,
            fixRatio: building.fixRatio || 0,
            fixCommits: building.fixCommits || 0,
          });
        }
        if (detailed && hubEligible && building.isHub && height > 6) {
          collarCandidates.push({ x, z, width, depth, height, base });
        }
        if (detailed && debtEligible && building.debtMarkers && building.debtMarkers.length) {
          tagCandidates.push({ x, z, width, depth, height, base, count: Math.min(5, building.debtMarkers.length) });
        }
        // The continuous reading of the same thing: one marker and forty are
        // the same building to `debt > 0`, and they are not the same file.
        if (detailed && debtEligible && building.debt > 0) {
          hazeCandidates.push({ x, z, width, depth, base, debt: building.debt });
        }
        // Dead weight: old, imported by nobody, covered by no test, and not a
        // way in. Drawn as the empty plot that is what it is.
        if (detailed && zombieEligible && building.zombie) {
          zombieCandidates.push({ x, z, width, depth, base });
        }
        // The other half of the fire record: this much of its history was
        // taken back.
        if (detailed && revertEligible && building.revertRatio > 0.2) {
          revertCandidates.push({ x, z, width, depth, height, ratio: building.revertRatio, base });
        }
        // A note is the reader's own, so it is drawn at any tier: a pin you
        // placed should not vanish because you flew away from it.
        if (notes && notes.has(building.id)) {
          pinCandidates.push({ x, z, width, depth, height, base });
        }
      });

      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
      mesh.geometry.setAttribute('aTraits', new THREE.InstancedBufferAttribute(traits, 4));
      mesh.geometry.setAttribute('aSeed', new THREE.InstancedBufferAttribute(seeds, 1));
      mesh.geometry.setAttribute('aFloorH', new THREE.InstancedBufferAttribute(storeys, 1));
      // Keep the untouched colours so a hover highlight can be reverted exactly.
      if (mesh.instanceColor) {
        mesh.userData.baseColors = Float32Array.from(mesh.instanceColor.array);
      }
      mesh.userData.baseLit = Float32Array.from(lit);
      mesh.userData.baseEmissive = material.emissiveIntensity;

      this.records.set(mesh.uuid, members);
      this.meshes.set(mesh.uuid, mesh);
      this.group.add(mesh);
      }
    }
    far.dispose();

    this._addRoofProps(roofCandidates);
    this._addCranes(craneCandidates);
    this._addHeatBeacons(beaconCandidates);
    this._addScaffolding(scaffoldCandidates);
    this._addAntennas(antennaCandidates);
    this._addSoleTenantMarkers(soleTenantCandidates);
    this._addSoleTenantMarkers(knowledgeCandidates, 'knowledge-flags', 0xe8332a);
    this._addBarriers(barrierCandidates);
    this._addShores(shoreCandidates);
    this._addVacantBoards(vacantCandidates);
    this._addCyclePennants(pennantCandidates);
    // Kerb-side props at three different corners, so a building carrying all
    // three signals shows all three.
    this._addPlotProps(signCandidates, 'no-entry-signs', noEntrySignGeometry, (p) => [p.x - p.width / 2 - 0.9, p.z + p.depth / 2 + 0.9]);
    this._addPlotProps(coneCandidates, 'traffic-cones', trafficConeGeometry, (p) => [p.x, p.z + p.depth / 2 + 0.8]);
    this._addPlotProps(noticeCandidates, 'owner-notices', ownerNoticeGeometry, (p) => [p.x + p.width / 2 + 1.0, p.z + p.depth / 2 + 0.9]);
    // The third layer: potholes in the road behind the plot, a code notice at
    // the back-right corner, so neither sits on a kerb prop above.
    this._addPlotProps(potholeCandidates, 'potholes', potholeGeometry, (p) => [p.x - p.width / 2 - 0.8, p.z - p.depth / 2 - 0.8],
      (p) => Math.min(3, 1.3 + Math.log2(1 + p.debt) * 0.4));
    this._addPlotProps(codeCandidates, 'code-notices', codeNoticeGeometry, (p) => [p.x + p.width / 2 + 1.0, p.z - p.depth / 2 - 0.9]);
    this._addSmoke(smokeCandidates);
    this._addBracing(braceCandidates);
    this._addSurveyStakes(stakeCandidates);
    this._addNotePins(pinCandidates);
    this._addBaselineGhosts(ghostCandidates);
    this._addDefectLamps(lampCandidates);
    this._addHubCollars(collarCandidates);
    this._addDebtTags(tagCandidates);
    this._addDebtHaze(hazeCandidates);
    this._addZombieMarks(zombieCandidates);
    this._addRevertMarks(revertCandidates);
    this._addFarProps({
      'survey-stakes-far': farStakeCandidates,
      'hazard-barriers-far': farBarrierCandidates,
      'owner-notices-far': farNoticeCandidates,
      'hub-collars-far': farCollarCandidates,
      'zombie-marks-far': farZombieCandidates,
      'revert-marks-far': farRevertCandidates,
    });
    // What the far tier cost, said out loud. `recordDemotion` writes the counts
    // onto the city object AND puts a grid of survey pegs in the field beyond
    // the plate, so the demotion is a number and a thing on the ground rather
    // than twenty-four clusters quietly not being drawn.
    recordDemotion(this, demotedCount, buildings.length);
    this._addDemotionCensus(manifest, demotedCount);
    this._addGradeMasts(manifest.districts || []);
    this._addGround(bx, bz, bw, bh, buildings);
    this._addRegions(manifest.regions || []);
    this._addPlinthShadows(manifest.regions || []);
    this._addStreets(manifest.streets || []);
    this._addDistricts(manifest.districts || []);
    this._addDistrictTreatments(manifest.districts || [], legendEnabled(manifest, 'cohesion'));
    // The waterfront, the census and the main sequence are furniture rather
    // than props: they describe the city rather than the buildings in it, so
    // they are drawn on the frame band and the plaza and are not taken away by
    // the History slider the way a crane is.
    this._addHarbour(manifest.harbour, manifest.regions || []);
    this._addCivicGrounds(manifest);
    this._addStreetNamePlates(manifest);
    this._addSurveyMarks(manifest);
    return this.group;
  }

  /**
   * The far tier's own prop clusters -- the signals a demoted building would
   * otherwise have lost (Z-272).
   *
   * Six instanced meshes, one per signal, each a four-to-six-box form instead
   * of the detailed tier's forty triangles. A cluster with no candidates is not
   * built at all, in either direction: no empty `InstancedMesh` for a signal
   * this repository has none of, and no far cluster for a signal that has
   * candidates but no far geometry.
   *
   * The far tier's material is a plain coloured box -- no vertex colours, no
   * `instanceColor`, no per-instance attributes -- which is the same path the
   * far buildings take. That is why each geometry here paints its own steel
   * rather than asking for a per-building colour: a far-tier signal says WHAT it
   * is, and the per-building detail is the thing the reader is no longer close
   * enough to read.
   */
  _addFarProps(groups) {
    const THREE = this.THREE;
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.7, metalness: 0.06 });
    const matrix = new THREE.Matrix4();
    const builders = {
      // X/Z in [-0.5, 0.5] on the footprint, Y in metres: a kerb-side object
      // that is the same size beside a kiosk and a tower.
      'survey-stakes-far': { geometry: surveyStakeFarGeometry, place: (p) => {
        const size = Math.min(10, Math.max(2.2, Math.min(p.width, p.depth) * 0.5));
        return matrix.clone().makeScale(size, size * 0.9, size).setPosition(p.x, p.base || 0, p.z);
      } },
      'hazard-barriers-far': { geometry: hazardBarrierFarGeometry, place: (p) => {
        const spread = Math.min(p.width, p.depth) * 0.5;
        return matrix.clone().makeScale(spread * 2, Math.min(3.4, 1.6 + p.height * 0.05), spread * 2)
          .setPosition(p.x, p.base || 0, p.z);
      } },
      'owner-notices-far': { geometry: ownerNoticeFarGeometry, place: (p) =>
        matrix.clone().makeTranslation(p.x + p.width / 2 + 1, p.base || 0, p.z + p.depth / 2 + 0.9) },
      // Y in [0, 1] scaled by the building, so the band sits on the shaft at the
      // same height the detailed collar uses.
      'hub-collars-far': { geometry: hubCollarFarGeometry, place: (p) => {
        const band = Math.min(5, Math.max(1.6, p.height * 0.03));
        return matrix.clone().makeScale(p.width, band, p.depth)
          .setPosition(p.x, (p.base || 0) + p.height * 0.66, p.z);
      } },
      'zombie-marks-far': { geometry: zombieMarkFarGeometry, place: (p) =>
        matrix.clone().makeScale(p.width, Math.min(4, 0.6 + p.height * 0.2), p.depth)
          .setPosition(p.x, p.base || 0, p.z) },
      'revert-marks-far': { geometry: revertMarkFarGeometry, place: (p) => {
        const size = Math.min(20, Math.max(4, Math.min(p.width, p.depth) * 0.7));
        return matrix.clone().makeScale(size, size, size)
          .setPosition(p.x, (p.base || 0) + p.height, p.z);
      } },
    };
    for (const [name, candidates] of Object.entries(groups)) {
      const rule = builders[name];
      // `spendPropBudget` returns the list unchanged for a cluster with no row
      // in the table, and an empty list builds nothing -- which is the
      // implication the Keys-panel `hidden` check reads in both directions.
      const list = spendPropBudget(this, name, candidates || []);
      if (!rule || !list.length) continue;
      const mesh = new THREE.InstancedMesh(rule.geometry(THREE), material, list.length);
      mesh.name = name;
      mesh.raycast = () => {};
      list.forEach((plot, index) => mesh.setMatrixAt(index, rule.place(plot)));
      mesh.instanceMatrix.needsUpdate = true;
      this.group.add(mesh);
    }
  }

  /**
   * The road names, as plates standing on the road (Z-277).
   *
   * `manifest.streetNames` is `[[streetIndex, nameIdx]]` and the name is a
   * string-table index, so a locked city resolves to nothing and the streets are
   * simply unplated -- the same degradation the district names have, and
   * deliberately quieter: inventing "Street 4" would be a name the analyzer
   * never gave.
   *
   * Every plate sits on the road it names, and "on" is the part that was getting
   * it wrong: `streetLabelItems` in `labels.js` already reads the same array and
   * puts a DOM label at `plinthTop(deepest) + 1.2`, so a street inside a nested
   * folder had its name floating a metre above a plate it was not standing on.
   * The plate's own height comes from the same lookup, so the label and the
   * thing it names are on the same surface -- which is the invariant this whole
   * pass is about, and the reason the lookup is written once and shared.
   *
   * One InstancedMesh for every named road, oriented along each road's own long
   * axis, so the whole network costs one draw call whatever its length.
   */
  _addStreetNamePlates(manifest) {
    const pairs = manifest.streetNames || [];
    if (!pairs.length) return;
    const THREE = this.THREE;
    const source = this.source;
    const regions = manifest.regions || [];
    const list = [];
    for (const [index, nameIdx] of pairs) {
      const street = (manifest.streets || [])[index];
      if (!street) continue;
      const text = source && source.s ? source.s(nameIdx) : '';
      if (!text) continue;
      const [x, z, w, h] = street;
      const cx = x + w / 2;
      const cz = z + h / 2;
      list.push({ x: cx, z: cz, along: w >= h, span: Math.max(w, h), level: levelAtPoint(manifest, regions, cx, cz) });
    }
    if (!list.length) return;
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.6, metalness: 0.15 });
    const mesh = new THREE.InstancedMesh(streetNamePlateGeometry(THREE), material, list.length);
    mesh.name = 'street-name-plates';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    const quarter = new THREE.Matrix4().makeRotationY(Math.PI / 2);
    list.forEach((plate, index) => {
      // The panel is as wide as the carriageway it names, bounded so a highway
      // does not put a 40 m sign across a 14 m road, and at least a sign wide
      // so an alley still gets one.
      const length = Math.max(3.5, Math.min(12, plate.span * 0.72));
      matrix.makeScale(length, Math.min(5, Math.max(3, plate.span * 0.5)), 1);
      // A road running along Z has its long axis across the unit geometry's X.
      if (!plate.along) matrix.premultiply(quarter);
      matrix.setPosition(plate.x, plinthTop(plate.level) + LIFT.decal, plate.z);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
    // The plates' own anchors, so the DOM labels can sit ON the panel rather
    // than beside it: the panel's centre is at `y = 0.8` of the scaled height.
    this.streetPlates = pairs
      .map(([index, nameIdx]) => {
        const street = (manifest.streets || [])[index];
        if (!street) return null;
        const text = source && source.s ? source.s(nameIdx) : '';
        if (!text) return null;
        const [x, z, w, h] = street;
        const cx = x + w / 2;
        const cz = z + h / 2;
        const level = levelAtPoint(manifest, regions, cx, cz);
        const span = Math.max(w, h);
        const height = Math.min(5, Math.max(3, span * 0.5));
        return {
          text,
          x: cx,
          z: cz,
          y: plinthTop(level) + LIFT.decal + height * 0.8,
          level,
          kind: 'street',
        };
      })
      .filter(Boolean);
  }

  /**
   * The three marks a reader needs to measure the city and trust the view: a
   * scale bar, a north mark, and the live lens key (Z-289).
   *
   * All three are on the ground plane at the city's edge, in the frame band
   * rather than on the plate, and all three are instanced, so the most useful
   * thing in the viewer and the cheapest: three draw calls, bounded counts.
   *
   * The lens key is built from `LENS_BANDS` and re-coloured by `recolour` when
   * the lens changes, so the chips on the ground are the same bands the HUD key
   * counts and the same ramp `lensColour` grades with. A hand-typed gradient
   * here would drift from both within a week, and the whole point of a key on
   * the ground is that it cannot be out of date.
   */
  _addSurveyMarks(manifest) {
    const THREE = this.THREE;
    const [bx, bz, bw, bh] = manifest.bounds;
    const span = Math.max(bw, bh) || 1;
    // The band south of the plate, placed from the GROUND's own margin rather
    // than from a number of its own: `_addGround` pads the plate by
    // `max(40, span * 0.18)` on every side, and a mark placed 30 m out is on the
    // plate for a 40 m pad and hanging in the void for a 12 m one. Half the pad
    // in, which is on the ground for every pad the ground itself uses.
    //
    // The demotion census sits further out in the same strip when it exists, so
    // this is one pad further in and the two cannot overlap.
    const pad = Math.max(40, span * 0.18);
    const y = LIFT.plate;
    const z = bz + bh + pad * 0.55;
    const x0 = bx + bw / 2 - span * 0.42;

    // ---- The scale bar. Its length is a ROUND number of metres, chosen from
    // the city, so the reader can measure with it: a bar of 3/7 of the city is
    // not a scale bar, it is a decoration.
    // A round length that also divides into six whole segments, because the
    // bar's own graduations are six of them -- a bar labelled "100 m" with five
    // segments and a bit is a bar the reader has to do arithmetic on.
    const target = span / 5;
    const nice = SCALE_BAR_LENGTHS.find((n) => n >= target) || SCALE_BAR_LENGTHS[SCALE_BAR_LENGTHS.length - 1];
    const barLength = Math.min(span * 0.5, nice);
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.8, metalness: 0.02 });
    const bar = new THREE.InstancedMesh(scaleBarGeometry(THREE), material, 1);
    bar.name = 'scale-bar';
    bar.raycast = () => {};
    // Six equal segments over `barLength` world metres, so one segment is
    // `barLength / 6` metres and the whole bar is `barLength` metres: the number
    // in the label is the number of metres between the two end posts.
    const segment = barLength / 6;
    bar.setMatrixAt(0, new THREE.Matrix4().makeScale(barLength, 1, 3.5).setPosition(x0, y, z));
    bar.instanceMatrix.needsUpdate = true;
    this.group.add(bar);

    // ---- The north mark. The layout has no north, so the arrow points along
    // -Z and the label beside it says so; an unexplained compass is worse than
    // none.
    const arrow = new THREE.InstancedMesh(northArrowGeometry(THREE), material, 1);
    arrow.name = 'north-mark';
    arrow.raycast = () => {};
    const arrowSize = Math.max(9, Math.min(span * 0.06, 26));
    arrow.setMatrixAt(0, new THREE.Matrix4().makeScale(arrowSize, 1, arrowSize).setPosition(x0 + barLength + arrowSize, y, z));
    arrow.instanceMatrix.needsUpdate = true;
    this.group.add(arrow);

    // ---- The live lens key: one chip per band of the active lens, on the
    // ground, coloured from `LENS_BANDS` by `recolour`.
    const bands = MAX_LENS_KEY_BANDS;
    const chip = Math.max(4, Math.min(span * 0.03, 11));
    const key = new THREE.InstancedMesh(
      new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({ toneMapped: false }),
      bands
    );
    key.name = 'lens-key';
    key.raycast = () => {};
    for (let i = 0; i < bands; i++) {
      key.setMatrixAt(i, new THREE.Matrix4().makeScale(chip, 1, chip * 0.6)
        .setPosition(x0 + (i + 0.5) * chip * 1.5, y + GROUND_LIFT, z + chip * 1.4));
      // Seeded to the near-black a key chip should be until a lens is chosen:
      // an unlit chip is a chip that has not been given a ramp yet, and the
      // legend says so rather than drawing a colour nobody asked for.
      key.setColorAt(i, new THREE.Color(0x2a2c31));
    }
    key.instanceMatrix.needsUpdate = true;
    key.instanceColor.needsUpdate = true;
    this.group.add(key);

    this.surveyMarks = {
      // The two numbers a reader needs: the whole bar in metres, and one
      // graduation. Both are read off the drawn geometry, not restated.
      bar: { x: x0, z, metres: barLength, segment, length: barLength },
      arrow: { x: x0 + barLength + arrowSize, z, size: arrowSize },
      key: { x: x0, z: z + chip * 1.4, chip, bands },
    };
  }

  /**
   * The demotion census on the ground: one survey peg per demoted building,
   * in a grid beyond the city's plate (Z-272).
   *
   * A peg is the city's own surveying vocabulary, and here it means the only
   * thing it can honestly mean: this corner is a data point, not a building.
   * The field is bounded (`MAX_DEMOTION_PEGS`) and instanced, so the cost of
   * saying this out loud is one draw call and at most a few thousand boxes --
   * and a repository that demoted nothing gets NO field at all, which is the
   * right thing to show rather than an empty one.
   *
   * It is drawn on the ground band, not on the plate: it describes the city's
   * detail budget, not any one folder's, and the frame band already belongs to
   * the things that describe the city.
   */
  _addDemotionCensus(manifest, demoted) {
    // Cleared first, unconditionally: a rebuild that demotes nothing must not
    // leave the previous build's field of pegs standing, claiming a loss that
    // is no longer happening.
    this.demotionCensus = null;
    if (!demoted) return;
    const THREE = this.THREE;
    const pegs = Math.min(MAX_DEMOTION_PEGS, demoted);
    const [bx, bz, bw, bh] = manifest.bounds;
    const pad = Math.max(40, Math.max(bw, bh) * 0.18);
    // On the WEST margin, in the same band of ground `_addGround` lays down and
    // sized to FIT that band: a census that hung over the edge of the world
    // would be a census you could not see the end of. The margin is the field
    // and the count decides the pitch, so the two readings agree -- a margin
    // packed with pegs is a repository that demoted nearly everything, and a
    // margin with four pegs in it is a repository that demoted four.
    const field = pad * 0.85;
    const columns = Math.max(1, Math.ceil(Math.sqrt(pegs)));
    const rows = Math.max(1, Math.ceil(pegs / columns));
    const pitchX = field / columns;
    const pitchZ = field / rows;
    const originX = bx - pad + field / 2;
    const originZ = bz + bh / 2 - field / 2;
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.6, metalness: 0.2 });
    const mesh = new THREE.InstancedMesh(surveyPegGeometry(THREE), material, pegs);
    mesh.name = 'demotion-census';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    for (let i = 0; i < pegs; i++) {
      const column = i % columns;
      const row = Math.floor(i / columns);
      matrix.makeScale(1, 1, 1);
      matrix.setPosition(originX + (column + 0.5) * pitchX - field / 2, LIFT.plate, originZ + (row + 0.5) * pitchZ);
      mesh.setMatrixAt(i, matrix);
    }
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
    this.demotionCensus = {
      pegs,
      truncated: demoted - pegs,
      field: { x: originX, z: originZ, w: field, h: field, columns, rows, pitch: pitchX },
    };
  }

  /**
   * Rooftop plant, tanks and masts, for every detailed building tall enough to
   * have a roof worth looking at.
   * One instanced cluster, so the whole city's roofs are a single draw call, and
   * which pieces of the cluster survive is the same per-instance seed that
   * shaped the crown -- a building's roof and its roofline agree. Aerial is the
   * view people actually spend their time in, and a flat lid on every tower was
   * most of what made the overview read as a spreadsheet.
   */
  _addRoofProps(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    // Tallest first: on a crowded roofline the tall roofs are the ones in view.
    // The budget and that ordering are one table row now (Z-271), so a cap here
    // is recorded like every other rather than being a silent slice.
    const list = spendPropBudget(this, 'roof-props', candidates);

    const material = new THREE.MeshStandardMaterial({
      color: 0x6a7280,
      roughness: 0.68,
      metalness: 0.35,
    });
    patchRoofProps(material);

    const mesh = new THREE.InstancedMesh(roofPropGeometry(THREE), material, list.length);
    mesh.name = 'roof-props';
    mesh.castShadow = true;
    mesh.customDepthMaterial = makeMassingDepthMaterial(THREE);
    // Clutter is scenery, not a target: a mast must not steal the click that
    // belongs to the building it stands on.
    mesh.raycast = () => {};

    const matrix = new THREE.Matrix4();
    const seeds = new Float32Array(list.length);
    list.forEach((roof, index) => {
      // Sized off the smaller footprint dimension so clutter never overhangs,
      // and kept within a storey or two so it reads as equipment rather than as
      // another floor.
      const spread = Math.min(roof.width, roof.depth) * 0.8;
      const tall = Math.min(9, Math.max(2.5, spread * 1.15));
      matrix.makeScale(spread, tall, spread);
      // Sunk very slightly into the deck, so no gap opens under a tank when the
      // instance scale stretches a footprint. The roof is the building's drawn
      // height above the plinth it stands on, so the plinth goes back in.
      matrix.setPosition(
        roof.x + (roof.seed - 0.5) * roof.width * 0.16,
        (roof.base || 0) + roof.height * roof.deck - tall * 0.04,
        roof.z + (seedOffset(roof.seed) - 0.5) * roof.depth * 0.16
      );
      mesh.setMatrixAt(index, matrix);
      seeds[index] = roof.seed;
    });
    mesh.instanceMatrix.needsUpdate = true;
    mesh.geometry.setAttribute('aSeed', new THREE.InstancedBufferAttribute(seeds, 1));
    this.group.add(mesh);
  }

  /**
   * Construction cranes over the top decile of churn -- "this file is under
   * active construction", the same instanced-cluster technique as the roof
   * props above so churn at scale still costs one draw call.
   */
  _addCranes(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const list = spendPropBudget(this, 'cranes', candidates);

    const material = new THREE.MeshStandardMaterial({
      color: 0xd9a531,
      roughness: 0.55,
      metalness: 0.4,
    });

    const mesh = new THREE.InstancedMesh(craneGeometry(THREE), material, list.length);
    mesh.name = 'cranes';
    mesh.castShadow = true;
    mesh.customDepthMaterial = makeMassingDepthMaterial(THREE);
    // Scenery, not a target -- the click belongs to the building underneath.
    mesh.raycast = () => {};

    const matrix = new THREE.Matrix4();
    list.forEach((crane, index) => {
      const spread = Math.min(crane.width, crane.depth) * 0.6;
      const rotation = new THREE.Matrix4().makeRotationY(seedOffset(crane.seed) * Math.PI * 2);
      matrix.makeScale(spread, spread * 2.2, spread);
      matrix.premultiply(rotation);
      matrix.setPosition(
        crane.x + (crane.seed - 0.5) * crane.width * 0.5,
        (crane.base || 0) + crane.height,
        crane.z + (seedOffset(crane.seed) - 0.5) * crane.depth * 0.5
      );
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * Rooftop beacons: a graded signal for "how active is this file lately",
   * distinct from cranes (which mark only the top decile, "under active
   * construction right now"). Bucketed into three tiers rather than one
   * continuous shader -- three ordinary materials, three small instanced
   * meshes, the same technique `_addCranes`/`_addRoofProps` already use.
   */
  _addHeatBeacons(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const TIERS = beaconTiers();
    // One total budget, spent hottest-first across all three tiers, then split
    // into them. Capping each tier separately let a hot repository draw three
    // times the budget, and every lamp that survived was saying "busy" whether
    // it meant it -- the city filled with beacons because a *few* roofs were
    // busy, which is the one thing the tier colours exist to prevent.
    //
    // The consequence is worth stating: a repository hot enough that the top
    // 3000 candidates are all in the warning band now draws 3000 amber and no
    // grey. That is the honest reading of that repository -- every one of its
    // busiest roofs is in the warning band -- and it costs a third of what the
    // per-tier caps did to say the same thing.
    const budget = spendPropBudget(this, 'heat-beacons', candidates);
    const buckets = TIERS.map(() => []);
    for (const candidate of budget) {
      const tier = TIERS.findIndex((t) => candidate.heat <= t.max);
      buckets[Math.max(0, tier)].push(candidate);
    }

    // The glow is collected across every tier and drawn as two point clouds
    // rather than as one shell per tier: one steady for the dim band, one that
    // blinks for the amber and red warning bands. A camera-facing point is a
    // soft glow from any angle, where an additive icosahedron showed its facets.
    const steady = { positions: [], colours: [] };
    const warning = { positions: [], colours: [] };
    const glowColour = new THREE.Color();
    this._beaconGlow = [];

    buckets.forEach((bucket, tierIndex) => {
      if (!bucket.length) return;
      const tier = TIERS[tierIndex];
      // A muted tier tint, not the tier colour itself: a real obstruction light
      // is galvanised metal with a coloured lamp, so painting the whole fixture
      // amber or red made it read as a toy. The vertex colours keep the housing
      // dark, the steel colder and the lens near-white; the tier is carried by
      // the glow, which is where a lamp's colour actually is.
      const tint = new THREE.Color(0xffffff).lerp(new THREE.Color(tier.colour), 0.4);
      // No emissive here on purpose. three adds `emissive * emissiveIntensity`
      // uniformly across a material, so an emissive housing would glow as hard
      // as the lens and the fixture would read as one hot blob.
      const material = new THREE.MeshStandardMaterial({
        color: tint,
        vertexColors: true,
        roughness: 0.42,
        metalness: 0.3,
      });
      const mesh = new THREE.InstancedMesh(beaconGeometry(THREE), material, bucket.length);
      mesh.name = `heat-beacons-${tierIndex}`;
      mesh.raycast = () => {};

      const matrix = new THREE.Matrix4();
      bucket.forEach((beacon, index) => {
        const spread = Math.min(2.2, Math.max(0.7, Math.min(beacon.width, beacon.depth) * 0.35));
        const x = beacon.x + beacon.width * 0.18;
        const z = beacon.z + beacon.depth * 0.18;
        matrix.makeScale(spread, spread, spread);
        matrix.setPosition(x, (beacon.base || 0) + beacon.height, z);
        mesh.setMatrixAt(index, matrix);
        // The lamp sits at y = 0.915 in the beacon's own unit space.
        const target = tierIndex === 0 ? steady : warning;
        glowColour.set(tier.emissive);
        target.positions.push(x, (beacon.base || 0) + beacon.height + 0.915 * spread, z);
        target.colours.push(glowColour.r, glowColour.g, glowColour.b);
      });
      mesh.instanceMatrix.needsUpdate = true;
      this.group.add(mesh);
    });

    for (const [target, blinking] of [[steady, false], [warning, true]]) {
      if (!target.positions.length) continue;
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute('position', new THREE.Float32BufferAttribute(target.positions, 3));
      geometry.setAttribute('color', new THREE.Float32BufferAttribute(target.colours, 3));
      const material = new THREE.PointsMaterial({
        size: 2.6,
        map: makeGlowTexture(THREE),
        vertexColors: true,
        transparent: true,
        opacity: blinking ? 0.85 : 0.5,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
        sizeAttenuation: true,
        toneMapped: false,
      });
      const glow = new THREE.Points(geometry, material);
      // Named under `heat-beacons` so the Keys layer switch takes the glow with
      // the fixtures -- a glow left burning over a hidden beacon would lie.
      glow.name = blinking ? 'heat-beacons-glow-warning' : 'heat-beacons-glow-steady';
      glow.raycast = () => {};
      this.group.add(glow);
      // `base` is the authored opacity, `dim` the time of day's multiplier on
      // it: setGlow writes one and setBeaconPulse reads the other, so neither
      // can compound the other by running twice.
      this._beaconGlow.push({ material, base: material.opacity, dim: 1, blinking });
    }
  }

  /**
   * Blink the obstruction lights, the way the real ones blink.
   *
   * `seconds` is any monotonic render clock. The dim band stays lit -- a steady
   * grey beacon is the "somewhat active" signal -- while the amber and red
   * warning bands breathe, which is what separates them from one another.
   */
  setBeaconPulse(seconds) {
    if (!this._beaconGlow) return;
    const wave = 0.5 + 0.5 * Math.sin(seconds * 2.2);
    for (const entry of this._beaconGlow) {
      const opacity = entry.base * entry.dim;
      entry.material.opacity = entry.blinking ? opacity * (0.3 + 0.7 * wave) : opacity;
    }
  }

  /**
   * Re-tint every building by a different lens: archetype (the default,
   * matching how `build()` colours things), language, or author. The legend
   * guide shows a key for the health lens (see main.js::renderLensKey).
   *
   * Rewrites `baseColors` itself, not just the live instance colour, so a
   * hover highlight or an active filter reverts to the *new* lens rather than
   * snapping back to archetype colours.
   */
  recolour(lens) {
    const THREE = this.THREE;
    const colour = new THREE.Color();
    // Materials read only under the archetype lens: a data lens is a single
    // colour per building, so the paint is switched off rather than tinted.
    const multicolour = !lens || lens === 'archetype';
    this.multicolour = multicolour;

    for (const [uuid, members] of this.records) {
      const mesh = this.meshes.get(uuid);
      if (!mesh || !mesh.userData.baseColors) continue;
      const archetype = mesh.name.replace(/^buildings-/, '').replace(/-(far|mid)$/, '');
      const detailed = !/-mid$|-far$/.test(mesh.name);
      const painted = detailed && PAINTED.has(archetype) && Boolean(mesh.geometry.attributes.color);
      if (painted && mesh.material.vertexColors !== multicolour) {
        mesh.material.vertexColors = multicolour;
        mesh.material.needsUpdate = true;
      }
      const base = mesh.userData.baseColors;
      members.forEach((building, index) => {
        lensColour(THREE, this.source, lens, building, archetype, this.territoryAuthor, colour);
        base[index * 3] = colour.r;
        base[index * 3 + 1] = colour.g;
        base[index * 3 + 2] = colour.b;
        mesh.setColorAt(index, colour);
      });
      mesh.instanceColor.needsUpdate = true;
    }
    this._recolourLensKey(lens);
    // A filter's ghosting is relative to baseColors; redraw it against the
    // lens that just changed underneath it, rather than losing it.
    if (this._filtered) this.applyFilter(this._filtered.matchingIds);
  }

  /**
   * Ghost every building that does not match a filter, so "every README.md"
   * or "every .py file" reads at a glance without waiting for a rebuild.
   *
   * Same revertible-colour technique as `highlightDistrict`, run in the
   * opposite direction: matches keep their real colour, everything else is
   * lerped toward a dim, desaturated grey. `matchingIds` is a Set of building
   * ids (resident buildings only -- the id space is global, but a building
   * not currently loaded has no instance to dim).
   */
  applyFilter(matchingIds) {
    this.clearFilter();
    if (!matchingIds) return;
    const THREE = this.THREE;
    const ghost = new THREE.Color(0x2a2c31);
    const touched = [];

    for (const [uuid, members] of this.records) {
      const mesh = this.meshes.get(uuid);
      if (!mesh || !mesh.userData.baseColors) continue;
      const base = mesh.userData.baseColors;
      let any = false;
      members.forEach((building, index) => {
        if (matchingIds.has(building.id)) return;
        mesh.setColorAt(
          index,
          new THREE.Color(base[index * 3], base[index * 3 + 1], base[index * 3 + 2]).lerp(ghost, 0.82)
        );
        touched.push({ mesh, index });
        any = true;
      });
      if (any) mesh.instanceColor.needsUpdate = true;
    }
    this._filtered = { matchingIds, touched };
  }

  /**
   * Repaint the ground lens key for the lens just chosen (Z-289).
   *
   * The chips are built once, four of them, and this is where they take their
   * colours -- from `LENS_BANDS`, the same table `lensColour` grades with and
   * the same table the HUD key counts. So the ramp printed on the ground is the
   * ramp the buildings carry, and it changes when the lens changes instead of
   * being right once and wrong afterwards.
   *
   * A flat band paints its own colour. A graded one cannot be a single colour
   * and this does not pretend otherwise: the chip shows the band's `from` end
   * and `lensKeyItems` -- which the HUD reads -- carries the gradient, so the
   * ground chip and the HUD chip describe the same ramp in the two forms each
   * is good at. Unused chips stay near-black rather than being painted with a
   * band no lens has.
   */
  _recolourLensKey(lens) {
    const key = this.group.getObjectByName('lens-key');
    if (!key || !key.instanceColor) return;
    const THREE = this.THREE;
    const bands = LENS_BANDS[lens] || [];
    const colour = new THREE.Color();
    for (let i = 0; i < key.count; i++) {
      const band = bands[i];
      if (!band) colour.set(0x2a2c31);
      else if (band.colour !== undefined) colour.set(band.colour);
      else colour.set(band.from);
      key.setColorAt(i, colour);
    }
    key.instanceColor.needsUpdate = true;
    this.lensKeyBands = bands.length;
  }

  /**
   * The ground lens key's band labels, in world metres (Z-289).
   *
   * Returned rather than drawn, because a word on the ground is text and text on
   * a quad is unreadable at every distance but one -- the same reason the map
   * labels are DOM. `main.js` folds these into `context.labels.setItems`, which
   * is one line, and each band carries `lensBandSwatch`, so a chip in the HUD and
   * a chip on the ground cannot be different colours.
   */
  lensKeyItems(lens) {
    const marks = this.surveyMarks;
    if (!marks) return [];
    const bands = (LENS_BANDS[lens] || []).slice(0, marks.key.bands);
    return bands.map((band, i) => ({
      text: band.label,
      x: marks.key.x + (i + 0.5) * marks.key.chip * 1.5,
      z: marks.key.z + marks.key.chip * 1.4,
      y: GROUND_LIFT + LIFT.plate,
      level: 0,
      kind: 'district',
      swatch: lensBandSwatch(band),
      weight: 10,
    }));
  }

  clearFilter() {
    const previous = this._filtered;
    if (!previous) return;
    this._filtered = null;
    const byMesh = new Map();
    for (const { mesh, index } of previous.touched) {
      if (!byMesh.has(mesh)) byMesh.set(mesh, []);
      byMesh.get(mesh).push(index);
    }
    for (const [mesh, indices] of byMesh) {
      const base = mesh.userData.baseColors;
      if (!base) continue;
      for (const index of indices) {
        mesh.setColorAt(
          index,
          new this.THREE.Color(base[index * 3], base[index * 3 + 1], base[index * 3 + 2])
        );
      }
      mesh.instanceColor.needsUpdate = true;
    }
  }

  /**
   * Scaffolding on every building born in the newest slice of the repo's
   * history -- "new buildings still have scaffolding up" (S2). One instanced
   * mesh, matrices copied straight from the buildings themselves, so it
   * wraps each one exactly with no extra per-building draw call.
   */
  _addScaffolding(matrices) {
    if (!matrices.length) return;
    const THREE = this.THREE;
    const material = new THREE.MeshStandardMaterial({
      color: 0xe8b04b,
      roughness: 0.6,
      metalness: 0.5,
      transparent: true,
      opacity: 0.85,
    });
    const mesh = new THREE.InstancedMesh(scaffoldingGeometry(THREE), material, matrices.length);
    mesh.name = 'scaffolding';
    // Scenery around the building, not a separate click target.
    mesh.raycast = () => {};
    matrices.forEach((matrix, index) => mesh.setMatrixAt(index, matrix));
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * Antennas on downtown buildings -- the top slice of centrality (S8),
   * placed at each building's own roofline, one instanced mesh regardless of
   * how many towers the skyline's centre has.
   */
  _addAntennas(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const material = new THREE.MeshStandardMaterial({
      color: 0xd8ecf5,
      roughness: 0.3,
      metalness: 0.6,
      emissive: new THREE.Color(0xff5533),
      emissiveIntensity: 0.4,
    });
    const mesh = new THREE.InstancedMesh(antennaGeometry(THREE), material, candidates.length);
    mesh.name = 'antennas';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    candidates.forEach((tower, index) => {
      const spread = Math.min(tower.width, tower.depth) * 0.5;
      matrix.makeScale(spread, Math.max(4, spread * 3), spread);
      matrix.setPosition(tower.x, (tower.base || 0) + tower.height, tower.z);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * A small flag at one corner of every bus-factor-1 building's plot (S12):
   * one author owns almost all of it, and enough commits that it is not just
   * a file nobody else happened to touch yet.
   */
  _addSoleTenantMarkers(candidates, name = 'sole-tenant-markers', colour = 0xe4c85a) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const material = new THREE.MeshStandardMaterial({
      color: colour,
      roughness: 0.7,
      metalness: 0.1,
      side: THREE.DoubleSide,
    });
    const mesh = new THREE.InstancedMesh(soleTenantMarkerGeometry(THREE), material, candidates.length);
    mesh.name = name;
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    const rotation = new THREE.Matrix4();
    const scaleMatrix = new THREE.Matrix4();
    candidates.forEach((plot, index) => {
      const scale = Math.min(2.2, Math.max(0.9, Math.min(plot.width, plot.depth) * 0.3));
      scaleMatrix.makeScale(scale, scale, scale);
      // The pennant is a flat plane; a fixed orientation would face the same
      // way on every plot and vanish edge-on from most camera angles. A
      // per-instance rotation keeps it a visible triangle more often, the
      // way real flags on real poles do not all point one direction.
      rotation.makeRotationY(seedOffset(plot.width + plot.depth + index) * Math.PI * 2);
      matrix.multiplyMatrices(rotation, scaleMatrix);
      matrix.setPosition(plot.x + 0.6, plot.base || 0, plot.z + 0.6);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  _addGround(bx, bz, bw, bh, buildings) {
    const THREE = this.THREE;
    const pad = Math.max(40, Math.max(bw, bh) * 0.18);
    const texture = makeGroundTexture(THREE);
    texture.repeat.set(Math.max(1, bw / 24), Math.max(1, bh / 24));
    const ground = new THREE.Mesh(
      new THREE.PlaneGeometry(bw + pad * 2, bh + pad * 2),
      new THREE.MeshStandardMaterial({ map: texture, roughness: 1, metalness: 0 })
    );
    ground.rotation.x = -Math.PI / 2;
    ground.position.set(bx + bw / 2, 0, bz + bh / 2);
    ground.receiveShadow = true;
    ground.name = 'ground';
    this.group.add(ground);
  }

  /**
   * Striped barriers around every hotspot: large and constantly dug up.
   * Unit X/Z is the footprint, Y is metres, so a barrier is waist-high on a
   * bungalow and on a skyscraper alike.
   */
  _addBarriers(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const list = spendPropBudget(this, 'hazard-barriers', candidates);
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.6, metalness: 0.05 });
    const mesh = new THREE.InstancedMesh(hazardBarrierGeometry(THREE), material, list.length);
    mesh.name = 'hazard-barriers';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    list.forEach((plot, index) => {
      matrix.makeScale(plot.width + 1.2, 1, plot.depth + 1.2);
      matrix.setPosition(plot.x, plot.base || 0, plot.z);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * Raking shores braced against every oversized building: a wall that can no
   * longer carry itself. Scaled by the building's drawn footprint so the
   * braces meet the facade, but capped at a few storeys: a shore is a prop
   * at the base of a wall, not a second skeleton up the whole tower.
   */
  _addShores(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const matrix = new THREE.Matrix4();
    const list = spendPropBudget(this, 'raking-shores', candidates).map((plot) => {
      const tall = Math.min(plot.height, 14 + Math.min(plot.width, plot.depth) * 1.2);
      return matrix.clone().makeScale(plot.width, tall, plot.depth).setPosition(plot.x, plot.base || 0, plot.z);
    });
    const material = new THREE.MeshStandardMaterial({ color: 0x8a6a45, roughness: 0.8, metalness: 0.15 });
    const mesh = new THREE.InstancedMesh(rakingShoreGeometry(THREE), material, list.length);
    mesh.name = 'raking-shores';
    mesh.castShadow = true;
    mesh.raycast = () => {};
    list.forEach((matrix, index) => mesh.setMatrixAt(index, matrix));
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /** A boarded entrance and a vacancy sign on every orphan candidate. */
  _addVacantBoards(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const list = spendPropBudget(this, 'vacant-boards', candidates);
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.85, metalness: 0 });
    const mesh = new THREE.InstancedMesh(vacantBoardGeometry(THREE), material, list.length);
    mesh.name = 'vacant-boards';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    list.forEach((plot, index) => {
      matrix.makeScale(plot.width, 1, plot.depth);
      matrix.setPosition(plot.x, plot.base || 0, plot.z);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * A pennant on the roof of every file in an import cycle, the same colour
   * for every member of one cycle -- so a loop reads as a set of matching
   * flags across the skyline instead of as arcs, which at any real scale
   * turned into an unreadable tangle.
   */
  _addCyclePennants(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const list = spendPropBudget(this, 'cycle-pennants', candidates);
    const material = new THREE.MeshStandardMaterial({
      color: 0xffffff,
      roughness: 0.6,
      metalness: 0.1,
      side: THREE.DoubleSide,
      emissive: new THREE.Color(0x222222),
    });
    const mesh = new THREE.InstancedMesh(cyclePennantGeometry(THREE), material, list.length);
    mesh.name = 'cycle-pennants';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    const rotation = new THREE.Matrix4();
    list.forEach((roof, index) => {
      const size = Math.min(9, Math.max(3, Math.min(roof.width, roof.depth) * 0.55));
      matrix.makeScale(size, size, size);
      rotation.makeRotationY(seedOffset(roof.cycle * 7.13) * Math.PI * 2);
      matrix.premultiply(rotation);
      matrix.setPosition(roof.x - roof.width * 0.2, (roof.base || 0) + roof.height, roof.z - roof.depth * 0.2);
      mesh.setMatrixAt(index, matrix);
      mesh.setColorAt(index, cycleColour(THREE, roof.cycle));
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * A kerb-side prop, one instanced cluster per signal: the no-entry sign (a
   * layering violation), traffic cones (a risky file with no test) and the
   * owner notice (CODEOWNERS drift). Real-world size, grown a little with the
   * plot so it still reads beside a tower, and placed at `corner(plot)` on the
   * plinth the building stands on -- never stretched by the footprint.
   */
  _addPlotProps(candidates, name, geometryFor, corner, scaleOf = null) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    // The budget is looked up by the MESH NAME, so the shared helper spends the
    // right per-cluster allowance for whichever signal called it rather than
    // one shared number -- and a caller that invents a name falls through
    // unbudgeted, which is the same "an unbudgeted cluster is a new layer"
    // question the draw-call gate asks.
    const list = spendPropBudget(this, name, candidates);
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.6, metalness: 0.1 });
    const mesh = new THREE.InstancedMesh(geometryFor(THREE), material, list.length);
    mesh.name = name;
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    list.forEach((plot, index) => {
      const scale = scaleOf ? scaleOf(plot) : Math.min(3, Math.max(1.2, Math.sqrt(plot.width * plot.depth) * 0.12));
      const [x, z] = corner(plot);
      matrix.makeScale(scale, scale, scale);
      matrix.setPosition(x, plot.base || 0, z);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * The baseline's outline around a building that grew or shrank: a
   * wireframe box at the height it stood then. Grown buildings rise out of
   * their ghost; shrunk ones stand inside it. Named under `survey-stakes`, so
   * the delta switch and the History slider take it with the stakes.
   *
   * On the district's plinth, like the stakes it shares a name with. At
   * `y = 0` the frame's bottom edge was inside the plinth in a nested folder
   * -- up to PLINTH_STEP * PLINTH_LEVELS of it -- so the one edge of the box
   * that says "this is where the building started" was the one edge you could
   * not see.
   */
  _addBaselineGhosts(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const list = spendPropBudget(this, 'survey-stakes-ghosts', candidates);
    const geometry = new THREE.BoxGeometry(1, 1, 1).translate(0, 0.5, 0);
    const material = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      wireframe: true,
      transparent: true,
      opacity: 0.55,
      depthWrite: false,
    });
    const mesh = new THREE.InstancedMesh(geometry, material, list.length);
    mesh.name = 'survey-stakes-ghosts';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    const colour = new THREE.Color();
    list.forEach((plot, index) => {
      // A hair wider than the building, so the frame never z-fights a facade.
      matrix.makeScale(plot.width * 1.04, Math.max(0.5, plot.height), plot.depth * 1.04);
      matrix.setPosition(plot.x, plot.base || 0, plot.z);
      mesh.setMatrixAt(index, matrix);
      mesh.setColorAt(index, colour.set(DELTA_COLOURS[plot.delta] || DELTA_COLOURS.grown));
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    this.group.add(mesh);
  }

  /** A red warning lamp on the roof of a defect-prone file, lit so it reads at dusk. */
  _addDefectLamps(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const list = spendPropBudget(this, 'defect-lamps', candidates);
    const material = new THREE.MeshStandardMaterial({
      vertexColors: true,
      roughness: 0.4,
      emissive: new THREE.Color(0x5a0a10),
    });
    const mesh = new THREE.InstancedMesh(defectLampGeometry(THREE), material, list.length);
    mesh.name = 'defect-lamps';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    list.forEach((roof, index) => {
      const size = Math.min(7, Math.max(2.4, Math.min(roof.width, roof.depth) * 0.4));
      matrix.makeScale(size, size, size);
      // The opposite corner from the cycle pennant, so a file with both shows both.
      matrix.setPosition(roof.x + roof.width * 0.22, (roof.base || 0) + roof.height, roof.z + roof.depth * 0.22);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /** A steel collar around a hub's shaft, at two-thirds of its drawn height. */
  _addHubCollars(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const list = spendPropBudget(this, 'hub-collars', candidates);
    const material = new THREE.MeshStandardMaterial({
      color: HEALTH_COLOURS.hub,
      roughness: 0.35,
      metalness: 0.6,
      emissive: new THREE.Color(0x0a2a55),
    });
    const mesh = new THREE.InstancedMesh(hubCollarGeometry(THREE), material, list.length);
    mesh.name = 'hub-collars';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    list.forEach((plot, index) => {
      const band = Math.min(3.2, Math.max(1.2, plot.height * 0.04));
      matrix.makeScale(plot.width, band, plot.depth);
      matrix.setPosition(plot.x, (plot.base || 0) + plot.height * 0.66, plot.z);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * One yellow tag per debt marker (up to five a building), hung across the
   * south facade.
   *
   * This cluster spends its budget in TAGS, not in buildings, and it is ranked
   * by the marker count that decided how many tags a building gets -- the
   * budget used to be by summed marker count across a candidate list cut in
   * district order, so a building with five markers in a late district lost to
   * a building with one marker in an early one.
   */
  _addDebtTags(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const kept = spendPropBudget(this, 'debt-tags', candidates, (c) => c.count);
    const total = kept.reduce((sum, c) => sum + c.count, 0);
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.7 });
    const mesh = new THREE.InstancedMesh(debtTagGeometry(THREE), material, total);
    mesh.name = 'debt-tags';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    let index = 0;
    for (const plot of kept) {
      const size = Math.min(2.4, Math.max(1.1, plot.width * 0.16));
      const row = Math.min(plot.height * 0.5, 6 + size);
      for (let i = 0; i < plot.count && index < total; i++) {
        const along = plot.count === 1 ? 0 : (i / (plot.count - 1) - 0.5) * plot.width * 0.7;
        matrix.makeScale(size, size, size);
        matrix.setPosition(plot.x + along, Math.max(plot.base + 1.5, row - (i % 2) * size * 0.4), plot.z + plot.depth / 2 + 0.06);
        mesh.setMatrixAt(index++, matrix);
      }
    }
    mesh.count = index;
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * A file's debt as haze on its plot: a low plume whose spread and height grow
   * with the marker count.
   *
   * `building.debt > 0` is the only test anything made of debt used, so a file
   * with one TODO and a file with forty stood identically in the city and
   * differed only in a report. The haze is the continuous version, and it is
   * the one that reads from the air next to the building rather than in a
   * panel. Transparent and unlit: it is fog, not a fixture.
   */
  _addDebtHaze(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const list = spendPropBudget(this, 'debt-haze', candidates);
    const material = new THREE.MeshStandardMaterial({
      vertexColors: true,
      color: 0xffffff,
      roughness: 1,
      metalness: 0,
      transparent: true,
      opacity: 0.16,
      depthWrite: false,
      side: THREE.DoubleSide,
    });
    const mesh = new THREE.InstancedMesh(debtHazeGeometry(THREE), material, list.length);
    mesh.name = 'debt-haze';
    mesh.raycast = () => {};
    mesh.castShadow = false;
    const matrix = new THREE.Matrix4();
    list.forEach((plot, index) => {
      // Saturating, like the pothole scale beside it: a file with four
      // markers and one with four hundred both read as "deep in the red".
      const spread = Math.min(26, Math.max(7, Math.log2(1 + plot.debt) * 4.5));
      matrix.makeScale(spread, spread * 0.9, spread);
      matrix.setPosition(plot.x, plot.base || 0, plot.z);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * The empty plot a zombie is: a kerb, a bare slab and a sign, scaled by the
   * real footprint so the gap in the skyline is the file's own size.
   */
  _addZombieMarks(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const list = spendPropBudget(this, 'zombie-marks', candidates);
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.9, metalness: 0.05 });
    const mesh = new THREE.InstancedMesh(zombieMarkGeometry(THREE), material, list.length);
    mesh.name = 'zombie-marks';
    mesh.raycast = () => {};
    mesh.receiveShadow = true;
    const matrix = new THREE.Matrix4();
    list.forEach((plot, index) => {
      // X/Z are the footprint in metres and Y is metres too, so the mark is a
      // life-size yard rather than a stretched prop.
      const size = Math.max(plot.width, plot.depth);
      matrix.makeScale(size, Math.max(0.6, Math.min(1.6, size * 0.22)), size);
      matrix.setPosition(plot.x, plot.base || 0, plot.z);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * A hook block and counterweight on the roof of every file a quarter of whose
   * history was taken back. The exact inverse of smoke: churn says a file
   * changes, this says some of that changing was wrong.
   */
  _addRevertMarks(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const list = spendPropBudget(this, 'revert-marks', candidates);
    const material = new THREE.MeshStandardMaterial({
      vertexColors: true,
      color: 0xffffff,
      roughness: 0.45,
      metalness: 0.45,
    });
    const mesh = new THREE.InstancedMesh(revertMarkGeometry(THREE), material, list.length);
    mesh.name = 'revert-marks';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    const colour = new THREE.Color();
    // The same fire record `cycleColour` uses for imports, read the other way
    // round: heavy reverts go hot, a couple of them stay cool iron. The ramp is
    // `_addRevertMarks`'s own because it is a PROP's colour, not a lens's -- but
    // it is one named pair rather than two inline colours, so the swatch the
    // legend shows and the iron a mark wears are the same two numbers.
    const cool = new THREE.Color(REVERT_RAMP.cool);
    const hot = new THREE.Color(REVERT_RAMP.hot);
    list.forEach((plot, index) => {
      const size = Math.min(9, Math.max(3, Math.min(plot.width, plot.depth) * 0.5));
      matrix.makeScale(size, size, size);
      matrix.setPosition(plot.x - plot.width * 0.2, (plot.base || 0) + plot.height, plot.z - plot.depth * 0.2);
      mesh.setMatrixAt(index, matrix);
      mesh.setColorAt(index, colour.copy(cool).lerp(hot, Math.min(1, Math.max(0, plot.ratio) * 2.4)));
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * A survey mast per graded district, standing at the plate's own corner.
   *
   * The grade was a letter on a DOM label: a good place to read it and no
   * place to see it. Height is the score against the district's own tallest
   * building, so a quarter of bad code in a small folder does not put up a
   * tower over a neighbourhood of sheds, and the shaft is 7.5% of that height
   * wide, so a mast at its full 1.35x reads over the district from anywhere
   * without ever standing in front of the buildings it stands among. The cap
   * plate is the part meant to be read, and it is the part that carries the
   * colour.
   */
  _addGradeMasts(districts) {
    const list = districts.filter((d) => d.grade && d.score >= 0 && d.skyline && d.skyline.maxHeight > 0);
    if (!list.length) return;
    const THREE = this.THREE;
    const material = new THREE.MeshStandardMaterial({
      vertexColors: true,
      color: 0xffffff,
      roughness: 0.5,
      metalness: 0.25,
    });
    const mesh = new THREE.InstancedMesh(gradeMastGeometry(THREE), material, list.length);
    mesh.name = 'grade-masts';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    const colour = new THREE.Color();
    list.forEach((district, index) => {
      const [x, z, w, h] = district.rect;
      const height = (district.score / 100) * district.skyline.maxHeight * 1.35;
      // In the plate's north-west corner, a fixed fraction in from each edge,
      // so the mast is always on its own district and never on a neighbour.
      const inset = Math.min(w, h) * 0.12;
      const shaft = Math.max(2, height * 0.075);
      matrix.makeScale(shaft, Math.max(4, height), shaft);
      matrix.setPosition(x + inset, plinthTop(district.level) + LIFT.plate, z + inset);
      mesh.setMatrixAt(index, matrix);
      mesh.setColorAt(index, colour.set(gradeColour(district.grade)));
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * The quay: one crate per third-party package, on the edge the analyzer
   * named, at the height it computed.
   *
   * The analyzer owns this geometry on purpose -- `manifest.harbour` already
   * carries the edge, the slot centres, the heights and the declared flag -- so
   * the viewer draws it and never re-derives where the waterfront is. The two
   * things it does add are the crate's own half-depth (a crate centred on the
   * quay line would hang half over the edge of the plan) and the ground it
   * stands on, which is the region plinth the slot falls inside rather than a
   * fixed zero: the slots sit on the frame band, outside every district
   * plate, and the region plinth is what that ground is at.
   */
  _addHarbour(harbour, regions) {
    if (!harbour || !harbour.slots || !harbour.slots.length) return;
    const THREE = this.THREE;
    const slots = harbour.slots;
    const inset = harbour.edge === 'north' ? 1 : -1;
    // HARBOUR_SLOT_WIDTH is 6 m in analyzer/emit.py; the crate is a little
    // narrower than its slot so neighbouring stacks keep a gap of ground.
    const width = 5.2;
    const depth = 5.8;
    const quay = [];
    const gantries = [];
    for (const [name, x, z, height, files, declared] of slots) {
      const base = plinthTop(regionLevelAt(regions, x, z));
      const spot = { name, x, z: z + (inset * depth) / 2, height, files, declared, base };
      quay.push(spot);
      if (!declared) gantries.push(spot);
    }

    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.85, metalness: 0.1 });
    const mesh = new THREE.InstancedMesh(harbourCrateGeometry(THREE), material, quay.length);
    mesh.name = 'harbour-crates';
    mesh.raycast = () => {};
    mesh.castShadow = true;
    const matrix = new THREE.Matrix4();
    const colour = new THREE.Color();
    const wharf = new THREE.Color(0x8d8577);
    for (const [index, spot] of quay.entries()) {
      matrix.makeScale(width, Math.max(3, spot.height), depth);
      matrix.setPosition(spot.x, spot.base, spot.z);
      mesh.setMatrixAt(index, matrix);
      // Declared in requirements / pyproject / package.json, or not: the
      // violations colour is the same one the no-entry sign uses, because it
      // is the same question -- an import that contradicts a declared rule.
      mesh.setColorAt(index, colour.set(spot.declared ? wharf : HEALTH_COLOURS.violation));
    }
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    this.group.add(mesh);

    if (!gantries.length) return;
    // A gantry over every undeclared crate, straddling at the analyzer's own
    // slot pitch (HARBOUR_SLOT_WIDTH + HARBOUR_SLOT_GAP, emit.py:1107) and
    // scaled tall enough to clear the stack, so the frame always meets the crate
    // it is inspecting.
    const pitch = 8;
    const frame = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.5, metalness: 0.5 });
    const frames = new THREE.InstancedMesh(harbourGantryGeometry(THREE), frame, gantries.length);
    frames.name = 'harbour-gantries';
    frames.raycast = () => {};
    frames.castShadow = true;
    for (const [index, spot] of gantries.entries()) {
      matrix.makeScale(pitch, Math.max(6, spot.height * 1.35), pitch);
      matrix.setPosition(spot.x, spot.base, spot.z);
      frames.setMatrixAt(index, matrix);
    }
    frames.instanceMatrix.needsUpdate = true;
    this.group.add(frames);
  }

  /**
   * The plaza's two instruments: the census as a colonnade of columns, and the
   * main sequence as a raised A/I plane you can stand on.
   *
   * Both go on the paved plaza around City Hall rather than on a district
   * plate, because a chart of the whole repository is not one folder's chart,
   * and because the plaza is the one piece of ground the analyzer reserved for
   * exactly this. The hall's own ground height comes from `createCityHall`:
   * the plaza disc sits at y = 0.09 in the hall's own local units, so in world
   * terms that is `0.09 * scale` -- anything laid here has to sit on that
   * number and not on the plinth datum the districts use.
   */
  _addCivicGrounds(manifest) {
    const THREE = this.THREE;
    const hall = manifest.cityHall;
    if (!hall || !hall.centre) return;
    const scale = hall.scale || 1;
    const radius = hall.plazaRadius || 26 * scale;
    // The hall's own ground height, from the one place that knows it: the
    // landmark draws the plaza disc at `HALL_PLAZA_Y` in its local units and
    // scales the group, and `plazaTopY` is the same number read once (Z-275).
    const plazaY = plazaTopY(hall);
    // The reserved footprint is the hall's real extent, so the strips beside it
    // are the ground the analyzer actually left clear.
    const hw = (hall.footprint && hall.footprint[2]) || 30 * scale;
    const half = hw / 2;
    const strip = radius - half - 2.5;
    if (strip < 6) return;
    this._addCensusColonnade(manifest, hall.centre, plazaY, strip, half, radius);
    this._addMainSequencePlane(manifest, hall.centre, plazaY, strip, half, radius);
  }

  /**
   * The census, as a bar chart you can walk down: one row per build (oldest at
   * the back), one column per signal, height by that build's total.
   *
   * Thirty builds by fifteen signals is four hundred and fifty columns in one
   * instanced mesh, which is the point of doing it as geometry rather than as
   * a sparkline -- the question the census answers is "when did this get
   * worse", and a sparkline in a panel can only be read one row at a time.
   *
   * The column names are `analyzer/history.py::SIGNALS` -- schema, so they are
   * the same whether the city is locked or not. The mapping from a signal to
   * the census key that carries its total is the one place the two lists meet,
   * and it is written out rather than derived because a rename on either side
   * has to be a visible edit here and not a silent zero.
   */
  _addCensusColonnade(manifest, centre, plazaY, strip, half, radius) {
    const THREE = this.THREE;
    const builds = manifest.census || [];
    if (builds.length < 2) return;
    const columns = CENSUS_SIGNALS.filter((signal) =>
      builds.some((build) => signal.key in (build.totals || {})));
    if (!columns.length) return;

    // Fifteen columns across the strip, thirty rows away from the reader: a
    // room with a roof off, sized off the ground that is free rather than off
    // a number that happens to fit.
    const row = Math.min(1.6, (radius * 0.62) / builds.length);
    const depth = row * Math.max(1, builds.length - 1);
    // The furthest corner of the colonnade has to stay inside the paved disc,
    // not merely inside the reserved square, or the last row stands off the
    // kerb on bare ground.
    const reach = Math.sqrt(Math.max(1, (radius - 2) ** 2 - (depth / 2) ** 2));
    const width = Math.min(strip * 0.92, reach - half - 2.5);
    if (width < columns.length * 0.5) return;
    const pitch = width / columns.length;
    let tallest = 1;
    for (const build of builds) {
      for (const signal of columns) {
        tallest = Math.max(tallest, (build.totals || {})[signal.key] || 0);
      }
    }
    const scale = (radius * 0.42) / tallest;

    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.9, metalness: 0.05 });
    const mesh = new THREE.InstancedMesh(censusColumnGeometry(THREE), material, columns.length * builds.length);
    mesh.name = 'census-colonnade';
    mesh.raycast = () => {};
    mesh.castShadow = true;
    const matrix = new THREE.Matrix4();
    const colour = new THREE.Color();
    const mid = new THREE.Color(0x8d8577);
    const hot = new THREE.Color(0xff5a36);
    const x0 = centre[0] + half + 2.5 + pitch / 2;
    const z0 = centre[1] - (row * (builds.length - 1)) / 2;
    let index = 0;
    builds.forEach((build, rowIndex) => {
      for (const [signalIndex, signal] of columns.entries()) {
        const total = (build.totals || {})[signal.key] || 0;
        const height = 0.6 + total * scale;
        matrix.makeScale(pitch * 0.78, height, pitch * 0.78);
        matrix.setPosition(x0 + signalIndex * pitch, plazaY, z0 + rowIndex * row);
        mesh.setMatrixAt(index, matrix);
        // Oldest at the back and darkest, newest at the front and hottest: the
        // gradient is the reading, and it costs one lerp.
        mesh.setColorAt(index, colour.copy(mid).lerp(hot, rowIndex / Math.max(1, builds.length - 1)));
        index += 1;
      }
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    this.group.add(mesh);

    // The legend plate, at the front row, one name per column. Deep enough for
    // a name set along the row direction to be read from a standing height.
    const legendWidth = width;
    const legendDepth = Math.max(row * 0.9, 2.4);
    const legend = new THREE.Mesh(
      new THREE.PlaneGeometry(legendWidth, legendDepth),
      new THREE.MeshStandardMaterial({
        ...DECAL,
        map: makeCensusLegendTexture(columns, legendWidth / legendDepth),
      })
    );
    legend.rotation.x = -Math.PI / 2;
    legend.position.set(centre[0] + half + 2.5 + legendWidth / 2, plazaY + LIFT.decal, z0 - row * 0.85);
    legend.name = 'census-legend';
    legend.raycast = () => {};
    this.group.add(legend);
  }

  /**
   * The main sequence, as ground: one raised plane, the two zones shaded, the
   * A + I = 1 diagonal drawn, and one dot per folder at (I, A), sized by how
   * many files it holds.
   *
   * This is a folder-level diagram and nothing else, which is what makes it
   * allowed to exist: the rule is that relationships are drawn for the
   * selection only, and this draws no relationship. It plots the two numbers
   * `architecture.py` already computed per folder, one point per point, and it
   * is a fixed landmark rather than a per-file view.
   */
  _addMainSequencePlane(manifest, centre, plazaY, strip, half, radius) {
    const THREE = this.THREE;
    const rows = manifest.mainSequence || [];
    if (!rows.length) return;
    const side = Math.min(strip * 0.9, radius * 0.38);
    if (side < 6) return;
    const cx = centre[0] - half - 2.5 - side / 2;
    const cz = centre[1];

    const plane = new THREE.Mesh(
      new THREE.PlaneGeometry(side, side),
      new THREE.MeshStandardMaterial({ ...DECAL, map: makeMainSequenceTexture(THREE) })
    );
    plane.rotation.x = -Math.PI / 2;
    plane.position.set(cx, plazaY + LIFT.decal, cz);
    plane.name = 'main-sequence-plane';
    plane.receiveShadow = true;
    this.group.add(plane);

    const districts = manifest.districts || [];
    const biggest = Math.max(1, ...rows.map(([id]) => (districts[id] && districts[id].buildings) || 0));
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.6, metalness: 0.1 });
    const mesh = new THREE.InstancedMesh(mainSequenceDotGeometry(THREE), material, rows.length);
    mesh.name = 'main-sequence-dots';
    mesh.raycast = () => {};
    mesh.castShadow = true;
    const matrix = new THREE.Matrix4();
    const colour = new THREE.Color();
    rows.forEach(([id, abstractness, instability], index) => {
      const buildings = (districts[id] && districts[id].buildings) || 0;
      const size = side * (0.035 + 0.075 * Math.sqrt(buildings / biggest));
      matrix.makeScale(size, 1, size);
      // I across, A up the plane: the axis the plane's texture already draws.
      matrix.setPosition(
        cx - side / 2 + instability * side,
        plazaY + LIFT.decal,
        cz + side / 2 - abstractness * side
      );
      mesh.setMatrixAt(index, matrix);
      const district = districts[id];
      mesh.setColorAt(index, colour.set(mainSequenceBand(district).colour));
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * A pin at each of a selected building's first few debt markers, on the line
   * in the file the marker is on.
   *
   * `debtMarkers` is `[line, marker, textIdx]`: the line is a real offset into
   * the source, and the pin is placed at that line's share of the building's
   * height, so the last TODO in a file really is near the top of it. Two
   * invariants ride on the placement: the pins go on the *real* footprint, not
   * the landmark-scaled one (a town hall's drawn massing is fifteen percent
   * larger, and a pin on that is not on the file), and they stand on the
   * district's plinth like every other ground prop. A pin on a landmark can
   * therefore sit just inside the drawn wall, which is the price of pinning the
   * file rather than the drawing.
   *
   * The text behind each marker is a string-table index and is resolved
   * through the same accessor every other name in the viewer uses -- a locked
   * city draws the pins, the marker words and the line numbers it can afford
   * to, and the text behind them stays in the table, exactly as the inspector's
   * debt list resolves the same three fields.
   */
  showDebtPins(building) {
    this.clearDebtPins();
    if (!building || !building.debtMarkers || !building.debtMarkers.length) return;
    const THREE = this.THREE;
    const districts = this.source.manifest.districts || [];
    const district = districts[building.district];
    const base = plinthTop(district ? district.level : 0);
    const width = building.width || 4;
    const depth = building.depth || 4;
    const height = building.height || 3;
    const lines = building.debtMarkers.slice(0, MAX_DEBT_PINS);
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.6, metalness: 0.2 });
    const mesh = new THREE.InstancedMesh(debtPinGeometry(THREE), material, lines.length);
    mesh.name = 'debt-pins';
    mesh.raycast = () => {};
    // What each pin is: the marker's own word, the source line it is on, and
    // that marker's text resolved through the string table. This is the
    // selection's debt list, in the order the pins stand.
    mesh.userData.pins = lines.map(([line, marker, textIdx]) => ({
      line,
      marker,
      text: this.source.locked || textIdx < 0 ? '' : this.source.s(textIdx),
    }));
    const matrix = new THREE.Matrix4();
    const colour = new THREE.Color();
    lines.forEach(([line], index) => {
      const total = building.loc || building.height || 1;
      const size = Math.max(1.6, Math.min(4, Math.min(width, depth) * 0.34));
      const along = (index / Math.max(1, lines.length - 1) - 0.5) * width * 0.6;
      const y = Math.min(height, (line / Math.max(1, total)) * height);
      matrix.makeScale(size, size, size);
      // Just clear of the plot's own front face, where the pins are spread
      // along the width, so a file's markers read as a row down its facade.
      matrix.setPosition(
        (building.x || 0) + width / 2 + along,
        Math.max(base + 0.6, y),
        (building.y || 0) + depth / 2 + 0.5
      );
      mesh.setMatrixAt(index, matrix);
      mesh.setColorAt(index, colour.set(HEALTH_COLOURS.debt));
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    this.group.add(mesh);
    this._debtPins = mesh;
  }

  /** Take the selected building's debt pins away again. */
  clearDebtPins() {
    const mesh = this._debtPins;
    if (!mesh) return;
    this._debtPins = null;
    this.group.remove(mesh);
    mesh.geometry.dispose();
    mesh.material.dispose();
    // Same stranded pair as `disposeGroup` (main.js) frees: the pins are an
    // InstancedMesh, so `instanceMatrix`/`instanceColor` hang off the mesh, not
    // off its geometry. Without this they would outlive every selection change.
    if (mesh.isInstancedMesh) mesh.dispose();
  }

  /**
   * District-plate treatments: a hatched kerb for a zone-of-pain folder, and a
   * kerb whose dashes break up as the folder's own import traffic falls.
   *
   * Both are drawn as many short kerb segments rather than as one frame scaled
   * by the district rect, because a rect can be five to one and a frame scaled
   * by it comes out five times as thick on its long edges. Real thickness, one
   * draw call, and a dash length that means something.
   *
    * Both sit on the plate with real clearance above it. The plate lies
    * `LIFT.plate` (3 cm) over the plinth and the selection overlay uses
    * `LIFT.decal` (0.3 m) plus a polygon offset, because with a 0.5 m near
    * plane a few centimetres z-fights at range; the kerb is 20 cm tall and
    * starts at that same lift.
    */
  _addDistrictTreatments(districts, cohesionEligible) {
    const pain = [];
    const wired = [];
    const strangers = [];
    for (const district of districts) {
      const [x, z, w, h] = district.rect;
      if (w < 4 || h < 4) continue;
      const plot = { x, z, w, h, base: plinthTop(district.level) + LIFT.decal };
      if (district.zone === 'pain') pain.push(plot);
      // -1.0 is an island, not a stranger: the folder imports nothing at all, so
      // there is no traffic to be a share of. Drawing a "stranger" kerb there
      // would be inventing the number the analyzer deliberately refused.
      if (cohesionEligible && district.cohesion >= 0) {
        plot.cohesion = district.cohesion;
        (district.cohesion >= 0.5 ? wired : strangers).push(plot);
      }
    }
    // Two geometries, not one cluster each: the hazard kerb is a different
    // object, and a district can be in the zone of pain and wired to itself at
    // the same time. Inside the cohesion kerb the number decides both the gap
    // and the colour, so it stays one instanced mesh.
    this._addKerb(pain, { geometryFor: hazardKerbGeometry, name: 'district-zone-rings', fill: 0.62 });
    this._addKerb([...wired, ...strangers], {
      geometryFor: kerbSegmentGeometry,
      name: 'district-cohesion-edges',
      fillOf: (plot) => (plot.cohesion >= 0.5 ? 0.58 + plot.cohesion * 0.4 : 0.12 + plot.cohesion * 0.9),
      tintOf: (plot) => (plot.cohesion >= 0.5 ? 0x4f9e6e : 0xd9622e),
    });
  }

  /**
   * A dashed kerb round a set of district plates, in one instanced mesh.
   *
   * `fill` is the share of each piece that is kerb and the rest is gap, so a
   * folder wired to itself gets an almost continuous kerb and a folder of
   * strangers gets a broken one -- the same geometry, the honest number, and no
   * second cluster. A piece is only ever stretched along its own length, so the
   * kerb's profile and its gap ratio are the same on every district however
   * big that district is.
   *
   * The number of pieces per district follows the perimeter rather than a fixed
   * pitch: a fixed pitch spends 220 pieces on one 600 m district and starves a
   * 10 m one, and the layer has to stay readable on both. So the pitch is
   * derived from the edge, and the whole city is then capped -- districts come
   * largest first, so what a very large repository loses is the kerb on its
   * smallest folders, not on its biggest.
   */
  _addKerb(list, { geometryFor, name, fill, fillOf, tintOf }) {
    if (!list.length) return;
    const THREE = this.THREE;
    const pieces = [];
    for (const plot of list) {
      const inset = Math.min(1.2, Math.min(plot.w, plot.h) * 0.05);
      const w = plot.w - inset * 2;
      const h = plot.h - inset * 2;
      if (w < 2 || h < 2) continue;
      // Four edges, each split into a share of the whole border, so the kerb
      // reads as laid kerbstone and not as a painted line.
      const edges = [
        { across: 'x', from: [plot.x + inset, plot.z + inset], length: w },
        { across: 'x', from: [plot.x + inset, plot.z + inset + h], length: w },
        { across: 'z', from: [plot.x + inset, plot.z + inset], length: h },
        { across: 'z', from: [plot.x + inset + w, plot.z + inset], length: h },
      ];
      const share = fillOf ? fillOf(plot) : fill;
      // One piece about this long, floor and ceiling applied: the kerb's rhythm
      // is the same on a 600 m district and on a 10 m one.
      const pitch = Math.max(KERB_MIN_PITCH, Math.min(KERB_MAX_PITCH, (2 * (w + h)) / KERB_PIECES_PER_EDGE));
      for (const edge of edges) {
        const count = Math.max(2, Math.round(edge.length / pitch));
        const step = edge.length / count;
        for (let i = 0; i < count; i += 1) {
          const length = step * share;
          const at = (i + (1 - share) / 2) * step;
          pieces.push({
            x: edge.from[0] + (edge.across === 'x' ? at + length / 2 : 0),
            z: edge.from[1] + (edge.across === 'z' ? at + length / 2 : 0),
            length,
            across: edge.across,
            base: plot.base,
            plot,
            // The rank a kerb piece spends its share of the budget on: the
            // perimeter of the folder it rings. A big borough's kerb is the one
            // worth having when there is only room for some of them.
            perimeter: 2 * (w + h),
          });
        }
      }
    }
    // Largest district first, so what a very large repository loses is the kerb
    // on its smallest folders and not on its biggest -- the ranking the comment
    // above promised, which `pieces.slice(0, MAX_KERB_PIECES)` in build order
    // did not actually do. A per-cluster budget, spent on this cluster's own
    // signal, and the cost of the cap recorded like every other (Z-271).
    const capped = spendPropBudget(this, name, pieces, () => 1);
    if (!capped.length) return;
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.9, metalness: 0.02 });
    const mesh = new THREE.InstancedMesh(geometryFor(THREE), material, capped.length);
    mesh.name = name;
    mesh.raycast = () => {};
    mesh.receiveShadow = true;
    const matrix = new THREE.Matrix4();
    const rotation = new THREE.Matrix4().makeRotationY(Math.PI / 2);
    const colour = new THREE.Color();
    capped.forEach((piece, index) => {
      matrix.makeScale(piece.length, 1, 1);
      // The kerb's length runs along X, so an edge that runs along Z is turned
      // rather than squashed and keeps the same kerb profile.
      if (piece.across === 'z') matrix.premultiply(rotation);
      matrix.setPosition(piece.x, piece.base, piece.z);
      mesh.setMatrixAt(index, matrix);
      if (tintOf) mesh.setColorAt(index, colour.set(tintOf(piece.plot)));
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * Steel cross-bracing up every face of a building with a branch-heavy
   * function (S10). Scaled by the building's drawn dimensions, so it meets the
   * facade from the ground to the roofline.
   */
  _addBracing(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const list = spendPropBudget(this, 'cross-bracing', candidates);
    const material = new THREE.MeshStandardMaterial({ color: 0xb8c2cc, roughness: 0.45, metalness: 0.7 });
    const mesh = new THREE.InstancedMesh(crossBracingGeometry(THREE), material, list.length);
    mesh.name = 'cross-bracing';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    list.forEach((plot, index) => {
      // Bracing stops below the crown: it braces the shaft, not the ornament.
      matrix.makeScale(plot.width, plot.height * 0.72, plot.depth);
      matrix.setPosition(plot.x, plot.base || 0, plot.z);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * Smoke rising off the roof of a bug-prone building, sized by its plot so a
   * burning tower and a burning kiosk both read: 7 to 22 m of smoke.
   */
  _addSmoke(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const list = spendPropBudget(this, 'smoke-plumes', candidates);
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1, metalness: 0, flatShading: true });
    const mesh = new THREE.InstancedMesh(smokePlumeGeometry(THREE), material, list.length);
    mesh.name = 'smoke-plumes';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    list.forEach((plot, index) => {
      const size = Math.min(22, Math.max(7, Math.sqrt(plot.width * plot.depth) * 1.1));
      matrix.makeScale(size, size, size);
      matrix.setPosition(plot.x, (plot.base || 0) + plot.height * 0.97, plot.z);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /** A survey stake at the plot corner, flagged by how the file changed. */
  _addSurveyStakes(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const list = spendPropBudget(this, 'survey-stakes', candidates);
    const material = new THREE.MeshStandardMaterial({
      color: 0xffffff,
      roughness: 0.6,
      side: THREE.DoubleSide,
      emissive: new THREE.Color(0x111111),
    });
    const mesh = new THREE.InstancedMesh(surveyStakeGeometry(THREE), material, list.length);
    mesh.name = 'survey-stakes';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    const colour = new THREE.Color();
    list.forEach((plot, index) => {
      const size = Math.min(6, Math.max(2.4, Math.min(plot.width, plot.depth) * 0.5));
      matrix.makeScale(size, size, size);
      matrix.setPosition(plot.x + plot.width / 2 + 0.4, plot.base || 0, plot.z - plot.depth / 2 - 0.4);
      mesh.setMatrixAt(index, matrix);
      mesh.setColorAt(index, colour.set(DELTA_COLOURS[plot.delta] || DELTA_COLOURS.unchanged));
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    this.group.add(mesh);
  }

  /** The reader's own notes: a pin above each annotated roof. */
  _addNotePins(candidates) {
    if (!candidates.length) return;
    const THREE = this.THREE;
    const material = new THREE.MeshStandardMaterial({
      color: 0xff5fa2,
      roughness: 0.35,
      emissive: new THREE.Color(0xff5fa2),
      emissiveIntensity: 0.45,
    });
    const mesh = new THREE.InstancedMesh(notePinGeometry(THREE), material, candidates.length);
    mesh.name = 'note-pins';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    candidates.forEach((roof, index) => {
      const size = Math.min(14, Math.max(5, Math.min(roof.width, roof.depth) * 0.9));
      matrix.makeScale(size, size, size);
      matrix.setPosition(roof.x, (roof.base || 0) + roof.height + 1, roof.z);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * A soft dark halo just outside every plinth, on the ground it stands on:
   * the contact shadow a raised slab casts. Shadow maps are too coarse at
   * city scale to show a 14 cm step, and without it the nesting reads only
   * where the camera is low enough to see the curb. One draw call.
   */
  _addPlinthShadows(regions) {
    if (!regions.length) return;
    const THREE = this.THREE;
    const geometry = new THREE.PlaneGeometry(1, 1);
    geometry.rotateX(-Math.PI / 2);
    const material = new THREE.MeshBasicMaterial({
      color: 0x000000,
      transparent: true,
      opacity: 0.32,
      depthWrite: false,
      polygonOffset: true,
      polygonOffsetFactor: -2,
      polygonOffsetUnits: -2,
    });
    const mesh = new THREE.InstancedMesh(geometry, material, regions.length);
    mesh.name = 'plinth-shadows';
    mesh.raycast = () => {};
    const matrix = new THREE.Matrix4();
    regions.forEach((region, index) => {
      const [x, z, w, h] = region.rect;
      const spread = Math.min(3.5, Math.max(1.2, Math.min(w, h) * 0.02));
      matrix.makeScale(w + spread * 2, 1, h + spread * 2);
      matrix.setPosition(x + w / 2, plinthTop((region.level || 1) - 1) + LIFT.shadow, z + h / 2);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    this.group.add(mesh);
  }

  /**
   * The History slider (S7): show the city as it stood `daysBefore` days
   * before the newest commit. A file appears once its first commit is older
   * than that; its colour burns with the commits it received that month.
   * `null` restores the present exactly -- matrices and colours both come back
   * from the copies taken on the first call, so nothing is recomputed.
   */
  setTimeline(daysBefore, { burn = true } = {}) {
    const THREE = this.THREE;
    const flags = (this.source.manifest && this.source.manifest.flags) || {};
    const active = daysBefore !== null && daysBefore !== undefined;
    const matrix = new THREE.Matrix4();
    const hidden = new THREE.Matrix4().makeScale(0, 0, 0);
    const colour = new THREE.Color();
    const burnColour = new THREE.Color(0xff5a2a);
    const month = active && burn ? Math.floor(daysBefore / 30) : -1;
    // Burn is relative to the busiest file that month, so a quiet month still
    // shows where its few commits went and a busy one does not paint it all.
    let busiest = 0;
    if (month >= 0) {
      for (const members of this.records.values()) {
        for (const building of members) {
          busiest = Math.max(busiest, (building.activity && building.activity[month]) || 0);
        }
      }
    }
    let born = 0;
    for (const [uuid, members] of this.records) {
      const mesh = this.meshes.get(uuid);
      if (!mesh || !mesh.name.startsWith('buildings-')) continue;
      if (!mesh.userData.baseMatrices) mesh.userData.baseMatrices = Float32Array.from(mesh.instanceMatrix.array);
      const baseMatrices = mesh.userData.baseMatrices;
      const baseColors = mesh.userData.baseColors;
      members.forEach((building, index) => {
        matrix.fromArray(baseMatrices, index * 16);
        const exists = !active || !flags.age || (building.ageDays || 0) >= daysBefore;
        mesh.setMatrixAt(index, exists ? matrix : hidden);
        if (exists) born++;
        if (!baseColors || !mesh.instanceColor) return;
        colour.setRGB(baseColors[index * 3], baseColors[index * 3 + 1], baseColors[index * 3 + 2]);
        if (active && exists && busiest > 0 && building.activity && month < building.activity.length) {
          colour.lerp(burnColour, 0.75 * ((building.activity[month] || 0) / busiest));
        }
        mesh.setColorAt(index, colour);
      });
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    }
    // Props go dark while the past is on screen; the caller restores them
    // through its own layer switches afterwards (main.js::applyHiddenLayers),
    // so a switch flipped in the meantime is honoured.
    if (active) this.hideProps();
    this.timeline = active ? daysBefore : null;
    return born;
  }

  hideProps() {
    this._setPropsVisible(false);
  }

  showProps() {
    this._setPropsVisible(true);
  }

  _setPropsVisible(visible) {
    this._propsHidden = !visible;
    for (const child of this.group.children) {
      if (PROP_PREFIXES.some((prefix) => child.name.startsWith(prefix))) child.visible = visible;
    }
    if (visible) this.applyGlow();
  }

  /**
   * Roads by class: highways between top-level folders, then avenues, streets
   * and alleys ever deeper in the folder tree. One instanced surface per class,
   * plus painted markings -- a dashed centre line on highways and avenues and
   * solid edge lines on highways -- so the hierarchy reads from the air even in
   * monochrome. A road without a class (an older manifest) is a street.
   */
  _addStreets(streets) {
    if (!streets.length) return;
    const THREE = this.THREE;
    const regions = this.source.manifest.regions || [];
    const plane = new THREE.PlaneGeometry(1, 1);
    plane.rotateX(-Math.PI / 2);
    const byClass = ROAD_STYLE.map(() => []);
    for (const street of streets) {
      const cls = Math.max(0, Math.min(ROAD_STYLE.length - 1, street.length > 4 ? street[4] : 2));
      byClass[cls].push(street);
    }
    const widths = (this.source.manifest.roads && this.source.manifest.roads.widths) || [14, 9, 5.5, 3];
    const matrix = new THREE.Matrix4();
    const dashes = [];
    const edges = [];

    byClass.forEach((list, cls) => {
      if (!list.length) return;
      const style = ROAD_STYLE[cls];
      const material = new THREE.MeshStandardMaterial({
        color: style.colour,
        roughness: cls === 3 ? 1 : 0.9,
        metalness: 0.02,
        polygonOffset: true,
        polygonOffsetFactor: -1 - cls,
        polygonOffsetUnits: -1 - cls,
      });
      const mesh = new THREE.InstancedMesh(plane.clone(), material, list.length);
      mesh.name = `streets-${ROAD_STYLE[cls].name.toLowerCase()}`;
      mesh.receiveShadow = true;
      mesh.raycast = () => {};
      list.forEach(([x, z, w, h], index) => {
        const y = roadLevel(regions, cls, x + w / 2, z + h / 2) + 0.05 + cls * 0.004;
        matrix.makeScale(w, 1, h);
        matrix.setPosition(x + w / 2, y, z + h / 2);
        mesh.setMatrixAt(index, matrix);
        // Markings only on a full-width carriageway, not on the shoulder
        // strips that fill the gap between the ring road and the bands.
        const across = Math.min(w, h);
        const along = Math.max(w, h);
        const full = across >= widths[cls] * 0.8;
        if (!full || !style.marking || along < 12) return;
        const horizontal = w >= h;
        const period = cls === 0 ? 9 : 7;
        const dash = period * 0.55;
        const count = Math.floor(along / period);
        const start = (horizontal ? x : z) + (along - count * period) / 2 + (period - dash) / 2;
        for (let i = 0; i < count; i++) {
          const c = start + i * period + dash / 2;
          dashes.push(horizontal
            ? { x: c, z: z + h / 2, w: dash, h: 0.28, y, colour: style.marking }
            : { x: x + w / 2, z: c, w: 0.28, h: dash, y, colour: style.marking });
        }
        if (style.edge) {
          const inset = across * 0.12;
          for (const side of [-1, 1]) {
            edges.push(horizontal
              ? { x: x + w / 2, z: z + h / 2 + side * (h / 2 - inset), w, h: 0.22, y, colour: style.edge }
              : { x: x + w / 2 + side * (w / 2 - inset), z: z + h / 2, w: 0.22, h, y, colour: style.edge });
          }
        }
      });
      mesh.instanceMatrix.needsUpdate = true;
      this.group.add(mesh);
    });

    const marks = [...dashes, ...edges].slice(0, 60000);
    if (marks.length) {
      const material = new THREE.MeshBasicMaterial({
        color: 0xffffff,
        polygonOffset: true,
        polygonOffsetFactor: -8,
        polygonOffsetUnits: -8,
      });
      const mesh = new THREE.InstancedMesh(plane.clone(), material, marks.length);
      mesh.name = 'streets-markings';
      mesh.raycast = () => {};
      const colour = new THREE.Color();
      marks.forEach((mark, index) => {
        matrix.makeScale(mark.w, 1, mark.h);
        matrix.setPosition(mark.x, mark.y + 0.01, mark.z);
        mesh.setMatrixAt(index, matrix);
        mesh.setColorAt(index, colour.set(mark.colour));
      });
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
      this.group.add(mesh);
    }
    plane.dispose();
  }

  /**
   * A raised plinth under every folder that splits into several
   * neighbourhoods, one step higher per nesting level, each a shade lighter:
   * boroughs contain neighbourhoods contain blocks. The curb is the box's own
   * side, so the edge of a folder is a visible step from street level.
   */
  _addRegions(regions) {
    if (!regions.length) return;
    const THREE = this.THREE;
    const geometry = new THREE.BoxGeometry(1, 1, 1);
    geometry.translate(0, 0.5, 0);
    const material = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.95, metalness: 0 });
    const mesh = new THREE.InstancedMesh(geometry, material, regions.length);
    mesh.name = 'region-plinths';
    mesh.receiveShadow = true;
    const matrix = new THREE.Matrix4();
    const colour = new THREE.Color();
    const base = new THREE.Color(0x222938);
    const light = new THREE.Color(0x4a5670);
    regions.forEach((region, index) => {
      const [x, z, w, h] = region.rect;
      const top = plinthTop(region.level);
      matrix.makeScale(w, Math.max(0.02, top), h);
      matrix.setPosition(x + w / 2, 0, z + h / 2);
      mesh.setMatrixAt(index, matrix);
      colour.copy(base).lerp(light, Math.min(1, (region.level - 1) / 3 + 0.2));
      mesh.setColorAt(index, colour);
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    mesh.userData.baseColors = Float32Array.from(mesh.instanceColor.array);
    // instanceId -> region, so a plinth under the cursor is a folder to inspect.
    mesh.userData.regions = regions;
    this.group.add(mesh);
  }

  /** A thin plate under each district so blocks read as blocks. */
  _addDistricts(districts) {
    if (!districts.length) return;
    const THREE = this.THREE;
    const geometry = new THREE.PlaneGeometry(1, 1);
    geometry.rotateX(-Math.PI / 2);
    const material = new THREE.MeshStandardMaterial({
      color: 0x1d2330,
      roughness: 1,
      metalness: 0,
      polygonOffset: true,
      polygonOffsetFactor: -1,
      polygonOffsetUnits: -1,
    });
    const mesh = new THREE.InstancedMesh(geometry, material, districts.length);
    mesh.name = 'district-plates';
    mesh.receiveShadow = true;
    const matrix = new THREE.Matrix4();
    const white = new THREE.Color(0xffffff);
    // Ground heat (S5): a district's pavement warms in proportion to its own
    // share of recent activity, only when churn itself means anything --
    // "this neighbourhood is under active development", relative to its own
    // buildings, not the whole city. The instance colour multiplies the
    // plate's base tint, so heat 0 stays exactly today's plain grey plate.
    const churnEligible = Boolean(this.source.manifest.flags && this.source.manifest.flags.churn);
    const heatColour = new THREE.Color(0xff9046);
    const colour = new THREE.Color();
    districts.forEach((district, index) => {
      const [x, z, w, h] = district.rect;
      matrix.makeScale(w, 1, h);
      // On top of the plinth of the region it stands in.
      matrix.setPosition(x + w / 2, plinthTop(district.level) + LIFT.plate, z + h / 2);
      mesh.setMatrixAt(index, matrix);
      colour.copy(white);
      if (churnEligible && district.heat) {
        colour.lerp(heatColour, Math.min(1, district.heat) * 0.7);
      }
      mesh.setColorAt(index, colour);
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    mesh.userData.baseColors = Float32Array.from(mesh.instanceColor.array);
    // instanceId -> district, so a plate under the cursor is a folder you can
    // inspect like any other repository entity.
    mesh.userData.districts = districts;
    this.group.add(mesh);
  }

  /**
   * Highlight one instance, and only one.
   *
   * Two channels change together: the instance colour brightens toward the
   * accent, and its lit-window scalar jumps, so the hovered building reads as
   * interactive by day and glows brighter at dusk -- without touching any other
   * building, and without a second draw call.
   */
  setHighlight(mesh, instanceId, strength = 0.62) {
    if (this._hover && (this._hover.mesh !== mesh || this._hover.instanceId !== instanceId)) {
      this.clearHighlight();
    }
    if (!mesh || instanceId === undefined || instanceId === null) return;
    if (!mesh.userData.baseColors) return;

    const THREE = this.THREE;
    const base = mesh.userData.baseColors;
    const accent = new THREE.Color(0xffc978);
    const colour = new THREE.Color(
      base[instanceId * 3],
      base[instanceId * 3 + 1],
      base[instanceId * 3 + 2]
    );
    colour.lerp(accent, strength);
    mesh.setColorAt(instanceId, colour);
    mesh.instanceColor.needsUpdate = true;

    // Buildings carry a hover channel; plates and impostors do not.
    const traits = mesh.geometry.getAttribute('aTraits');
    if (traits) {
      traits.setW(instanceId, 1);
      traits.needsUpdate = true;
    }

    this._hover = { mesh, instanceId };
  }

  clearHighlight() {
    const hover = this._hover;
    if (!hover) return;
    this._hover = null;
    const { mesh, instanceId } = hover;
    const base = mesh.userData.baseColors;
    if (base && mesh.instanceColor) {
      mesh.setColorAt(
        instanceId,
        new this.THREE.Color(
          base[instanceId * 3],
          base[instanceId * 3 + 1],
          base[instanceId * 3 + 2]
        )
      );
      mesh.instanceColor.needsUpdate = true;
    }
    const traits = mesh.geometry.getAttribute('aTraits');
    if (traits) {
      traits.setW(instanceId, 0);
      traits.needsUpdate = true;
    }
  }

  /**
   * Light up every building that belongs to one district.
   *
   * A district is a folder, so "look at this" means "look at all of these", and
   * one instance colour write per building says it far more clearly than an
   * outline around a hundred metres of ground.
   */
  highlightDistrict(districtId, strength = 0.38) {
    this.clearDistrictHighlight();
    const THREE = this.THREE;
    const accent = new THREE.Color(0xffc978);
    const touched = [];

    for (const [uuid, members] of this.records) {
      const mesh = this.meshes.get(uuid);
      if (!mesh || !mesh.userData.baseColors) continue;
      const base = mesh.userData.baseColors;
      // Same honest channel as the single-building highlight: a folder being
      // pointed out must not make every file in it look documented.
      const hoverAttribute = mesh.geometry.getAttribute('aTraits');
      let any = false;
      members.forEach((building, index) => {
        if (building.districtId !== districtId) return;
        mesh.setColorAt(
          index,
          new THREE.Color(base[index * 3], base[index * 3 + 1], base[index * 3 + 2]).lerp(
            accent,
            strength
          )
        );
        if (hoverAttribute) {
          touched.push({ hoverAttribute, index });
          hoverAttribute.setW(index, 0.55);
        }
        any = true;
      });
      if (any) {
        mesh.instanceColor.needsUpdate = true;
        if (hoverAttribute) hoverAttribute.needsUpdate = true;
      }
    }
    this._districtHighlight = { districtId, meshCount: this.records.size, marked: touched };
  }

  clearDistrictHighlight() {
    const previous = this._districtHighlight;
    if (!previous) return;
    this._districtHighlight = null;
    for (const entry of previous.marked || []) {
      entry.hoverAttribute.setW(entry.index, 0);
      entry.hoverAttribute.needsUpdate = true;
    }
    for (const [uuid, members] of this.records) {
      const mesh = this.meshes.get(uuid);
      if (!mesh || !mesh.userData.baseColors) continue;
      const base = mesh.userData.baseColors;
      let any = false;
      members.forEach((building, index) => {
        if (building.districtId !== previous.districtId) return;
        mesh.setColorAt(
          index,
          new this.THREE.Color(base[index * 3], base[index * 3 + 1], base[index * 3 + 2])
        );
        any = true;
      });
      if (any) mesh.instanceColor.needsUpdate = true;
    }
  }

  /**
   * Set the emissive strength for every building at once, and take the props'
   * own lamps down with the sun.
   *
   * Per-building differences are baked into the `aTraits` instanced attribute;
   * this is the single global multiplier the "lit windows" slider drives, and
   * it is the only time-of-day signal the city has -- `sky.setTime` returns the
   * night factor and hands it here. So it is also where the props have to be
   * dimmed: an obstruction lamp, a defect lamp and a hub collar were all at
   * full emissive at noon, which is why a city set to midday still looked lit.
   * `PROP_EMISSIVE` is the floor each keeps in daylight, because a real fixture
   * never goes entirely out, and `1` at night.
   *
   * Props the History slider has hidden are left alone: they are not drawn, and
   * the slider is showing the city as it stood on a day when those lamps were
   * not there at all.
   */
  setGlow(value) {
    this.glow = value;
    this.applyGlow();
  }

  /**
   * Put the last `setGlow` onto the meshes, again.
   *
   * The History slider hides the props, and a hidden prop's emissive is not
   * written -- a lamp that the timeline says was not there should not be lit
   * either. But skipping the write means a prop shown again afterwards would
   * come back at whatever the sun was doing when it was last visible, so the
   * write is replayed from here the moment the props come back.
   */
  applyGlow() {
    const value = this.glow || 0;
    this.group.children.forEach((child) => {
      if (!child.isInstancedMesh && !child.isPoints) return;
      if (child.name.startsWith('buildings-')) {
        child.material.emissiveIntensity = value;
        return;
      }
      if (this._propsHidden) return;
      const lamp = PROP_EMISSIVE[child.name];
      if (lamp !== undefined) child.material.emissiveIntensity = lamp + (1 - lamp) * value;
    });
    if (this._propsHidden) return;
    // The beacon glows are additive points, so their time of day is opacity
    // rather than emissive: `setBeaconPulse` reads `base * dim` and never
    // compounds, however many times this runs.
    const dim = 0.22 + 0.78 * value;
    if (this._beaconGlow) for (const entry of this._beaconGlow) entry.dim = dim;
  }

  /**
   * Show or hide one named prop cluster -- `cranes`, `heat-beacons`,
   * `scaffolding`, `sole-tenant-markers`.
   *
   * Each of those is its own InstancedMesh, so switching one off by hand is a
   * visibility change rather than a rebuild: only the encodings baked into the
   * building instances (tint, weathering, lit windows, downtown glass) need the
   * city rebuilt. Matching is by name prefix because the beacons are split into
   * one mesh per tier.
   */
  setLayerVisible(target, visible) {
    this.group.traverse((node) => {
      const drawable = node.isMesh || node.isPoints;
      if (drawable && typeof node.name === 'string' && node.name.startsWith(target)) {
        node.visible = visible;
      }
    });
  }
}

/**
 * The nesting level of the innermost region whose rect contains a point, or 0
 * for ground that is not inside any region at all.
 *
 * One function for every question of the form "how high is the ground here",
 * because the frame band the harbour stands on is a region plinth and not the
 * zero the ground plane is drawn at, and re-deriving that per call site is how
 * a crate ends up floating or half-buried.
 */
function regionLevelAt(regions, cx, cz) {
  if (!regions || !regions.length) return 0;
  let level = 0;
  for (const region of regions) {
    if (region.level <= level) continue;
    const [x, z, w, h] = region.rect;
    if (cx >= x && cx <= x + w && cz >= z && cz <= z + h) level = region.level;
  }
  return level;
}

/**
 * The ground height a road runs at: the plinth of the innermost region whose
 * rect contains the road's centre. A highway runs between top-level regions,
 * so it is always at street level.
 */
function roadLevel(regions, cls, cx, cz) {
  if (cls === 0) return 0;
  return plinthTop(regionLevelAt(regions, cx, cz));
}

/**
 * The City Hall landmark.
 *
 * This is the one building in the city that is not a file: it is the repo's own
 * report card, standing at the centre of the plan. Walk up to it and press E,
 * or press C from anywhere.
 */
/**
 * A wireframe outline that snaps onto whatever is under the cursor.
 *
 * One reusable object rather than per-building geometry, so hovering stays
 * O(1) no matter how many buildings the city has.
 */
export function createHoverOutline(THREE) {
  const geometry = new THREE.EdgesGeometry(new THREE.BoxGeometry(1, 1, 1));
  geometry.translate(0, 0.5, 0);
  const material = new THREE.LineBasicMaterial({
    color: 0xffc978,
    transparent: true,
    opacity: 0.95,
    depthTest: false,
  });
  const outline = new THREE.LineSegments(geometry, material);
  outline.name = 'hover-outline';
  outline.renderOrder = 999;
  outline.visible = false;
  outline.frustumCulled = false;
  return outline;
}

/**
 * One InstancedMesh from a placement list.
 *
 * The landmark is a few hundred small solids -- pilasters, capitals, acroteria
 * -- and batching them by material keeps the whole hall at a handful of draw
 * calls instead of a few hundred. A placement is
 * `[x, y, z, sx, sy, sz, rx, ry, rz]`; rotation is optional and defaults to none.
 */
function instancePlacements(THREE, geometry, material, placements) {
  const mesh = new THREE.InstancedMesh(geometry, material, placements.length);
  const position = new THREE.Vector3();
  const scale = new THREE.Vector3();
  const quaternion = new THREE.Quaternion();
  const euler = new THREE.Euler();
  const matrix = new THREE.Matrix4();
  placements.forEach((place, index) => {
    position.set(place[0], place[1], place[2]);
    scale.set(place[3], place[4], place[5]);
    euler.set(place[6] || 0, place[7] || 0, place[8] || 0);
    quaternion.setFromEuler(euler);
    matrix.compose(position, quaternion, scale);
    mesh.setMatrixAt(index, matrix);
  });
  mesh.instanceMatrix.needsUpdate = true;
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

/** Concentric paving and an avenue cross, so the plaza is ground, not a disc. */
function makePlazaTexture(THREE) {
  const size = 512;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext('2d');
  const c = size / 2;
  ctx.fillStyle = '#2f3542';
  ctx.fillRect(0, 0, size, size);
  ctx.save();
  ctx.translate(c, c);
  ctx.strokeStyle = 'rgba(216,201,164,0.20)';
  for (let r = 40; r < c; r += 34) {
    ctx.lineWidth = r % 68 === 40 ? 3 : 1.4;
    ctx.beginPath();
    ctx.arc(0, 0, r, 0, Math.PI * 2);
    ctx.stroke();
  }
  ctx.strokeStyle = 'rgba(216,201,164,0.11)';
  ctx.lineWidth = 1.2;
  for (let i = 0; i < 24; i += 1) {
    const a = (i / 24) * Math.PI * 2;
    ctx.beginPath();
    ctx.moveTo(Math.cos(a) * 40, Math.sin(a) * 40);
    ctx.lineTo(Math.cos(a) * c, Math.sin(a) * c);
    ctx.stroke();
  }
  ctx.strokeStyle = 'rgba(216,201,164,0.16)';
  ctx.lineWidth = 7;
  ctx.beginPath();
  ctx.moveTo(-c, 0);
  ctx.lineTo(c, 0);
  ctx.moveTo(0, -c);
  ctx.lineTo(0, c);
  ctx.stroke();
  ctx.restore();
  const texture = new THREE.CanvasTexture(canvas);
  texture.anisotropy = 4;
  return texture;
}

/** A painted clock face for the tower, so the landmark tells the hour twice a day. */
function makeClockTexture(THREE) {
  const size = 256;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext('2d');
  const c = size / 2;
  ctx.fillStyle = '#f2ead6';
  ctx.beginPath();
  ctx.arc(c, c, c, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = '#8c6f3f';
  ctx.lineWidth = size * 0.055;
  ctx.beginPath();
  ctx.arc(c, c, c * 0.94, 0, Math.PI * 2);
  ctx.stroke();
  ctx.strokeStyle = '#2b2b2b';
  ctx.lineCap = 'round';
  for (let i = 0; i < 12; i += 1) {
    const a = (i / 12) * Math.PI * 2;
    const inner = c * (i % 3 === 0 ? 0.68 : 0.76);
    const outer = c * 0.86;
    ctx.lineWidth = i % 3 === 0 ? size * 0.03 : size * 0.014;
    ctx.beginPath();
    ctx.moveTo(c + Math.sin(a) * inner, c - Math.cos(a) * inner);
    ctx.lineTo(c + Math.sin(a) * outer, c - Math.cos(a) * outer);
    ctx.stroke();
  }
  ctx.fillStyle = '#2b2b2b';
  const hand = (turns, length, width) => {
    ctx.save();
    ctx.translate(c, c);
    ctx.rotate(turns * Math.PI * 2);
    ctx.fillRect(-width / 2, -length, width, length);
    ctx.restore();
  };
  hand(10.17 / 12, c * 0.44, size * 0.036);
  hand(10 / 60, c * 0.66, size * 0.022);
  ctx.beginPath();
  ctx.arc(c, c, size * 0.03, 0, Math.PI * 2);
  ctx.fill();
  return new THREE.CanvasTexture(canvas);
}

export function createCityHall(THREE, bounds, maxHeight, hall = null) {
  const group = new THREE.Group();
  group.name = 'city-hall';
  const [bx, bz, bw, bh] = bounds;
  // The analyzer reserves a plaza and emits exactly where the landmark stands and
  // how big it is, so the massing here and the reserved ground there cannot drift
  // apart. The old centre-of-the-plan derivation stays as a fallback for
  // manifests built before the reserve existed -- those may still have buildings
  // standing on the spot.
  const centre = hall && hall.centre ? hall.centre : [bx + bw / 2, bz + bh / 2];
  const cx = centre[0];
  const cz = centre[1];
    const scale = hall && hall.scale
      ? hall.scale
      : Math.max(1.6, Math.min(4.5, maxHeight / 34));
  const plazaY = plazaTopY(hall && hall.centre ? hall : null);

  const stone = new THREE.MeshStandardMaterial({ color: 0xd8c9a4, roughness: 0.75, metalness: 0.05 });
  const trim = new THREE.MeshStandardMaterial({ color: 0xb99f6b, roughness: 0.6, metalness: 0.15 });
  const roof = new THREE.MeshStandardMaterial({ color: 0x8c6f3f, roughness: 0.5, metalness: 0.3 });
  const glass = new THREE.MeshStandardMaterial({
    color: 0x1d2a42,
    roughness: 0.25,
    metalness: 0.15,
    emissive: 0xffc978,
    emissiveIntensity: 0.3,
  });
  const glow = new THREE.MeshStandardMaterial({
    color: 0xffc978,
    emissive: 0xffb347,
    emissiveIntensity: 1.1,
  });

  // The hall is laid out in its own frame, front facing -Z, and then the whole
  // group is dropped onto the reserved centre and scaled to the plaza. Working
  // in local units keeps the dimensions readable against each other.
  const unitBox = new THREE.BoxGeometry(1, 1, 1);
  const unitColumn = new THREE.CylinderGeometry(1, 1, 1, 16);
  const unitCone = new THREE.ConeGeometry(1, 1, 12);
  const unitSphere = new THREE.SphereGeometry(1, 12, 10);
  const unitPlane = new THREE.PlaneGeometry(1, 1);

  const stoneBoxes = [];
  const trimBoxes = [];
  const roofBoxes = [];
  const glassBoxes = [];
  const columns = [];
  const colonnade = [];
  const trimColumns = [];
  const roofCones = [];
  const trimCones = [];
  const glows = [];
  const clockFaces = [];

  // Podium: two tiers, the lower one exactly the footprint the analyzer reserved.
  stoneBoxes.push([0, 0.7, 0, 30, 1.4, 20]);
  stoneBoxes.push([0, 2.0, 0, 27, 1.2, 18]);

  // A grand flight down the front; each step shallower as it rises.
  for (let i = 0; i < 6; i += 1) {
    const top = (2.6 * (i + 1)) / 6;
    const far = -11.4 + i * 0.55;
    stoneBoxes.push([0, top / 2, (far - 8.6) / 2, 17 - i * 0.4, top, -8.6 - far]);
  }

  // The body: a windowed block, pilastered, with a hooded entrance.
  stoneBoxes.push([0, 6.1, 1.8, 20, 7.0, 14]);
  for (const sx of [-1, 1]) {
    for (const z of [-4.8, 8.4]) {
      trimBoxes.push([sx * 10.05, 6.1, z, 0.5, 7.2, 1.0]);
    }
    for (const z of [-3.8, -1.2, 1.4, 4.0, 6.6]) {
      trimBoxes.push([sx * 10.05, 6.1, z, 0.5, 7.2, 0.9]);
    }
    for (const z of [-2.5, 0.1, 2.7, 5.3]) {
      glassBoxes.push([sx * 10.12, 6.2, z, 0.18, 3.9, 1.3]);
    }
  }
  for (const x of [-8.2, -4.1, 0, 4.1, 8.2]) {
    trimBoxes.push([x, 6.1, 8.85, 0.9, 7.2, 0.5]);
  }
  for (const x of [-6.1, -2.0, 2.0, 6.1]) {
    glassBoxes.push([x, 6.2, 8.85, 1.3, 3.9, 0.18]);
  }
  roofBoxes.push([0, 4.6, -5.3, 3.6, 4.0, 0.25]);
  trimBoxes.push([-1.95, 4.7, -5.32, 0.4, 4.2, 0.3]);
  trimBoxes.push([1.95, 4.7, -5.32, 0.4, 4.2, 0.3]);
  trimBoxes.push([0, 6.95, -5.35, 4.8, 0.5, 0.4]);
  glassBoxes.push([-4.2, 6.2, -5.25, 1.3, 3.9, 0.18]);
  glassBoxes.push([4.2, 6.2, -5.25, 1.3, 3.9, 0.18]);

  // Colonnade of eight, standing proud of the wall and carrying the entablature.
  // The shafts are the darker trim tone, so the colonnade separates from the
  // wall behind it instead of reading as one flat facade.
  const columnCount = 8;
  const columnSpread = 19;
  for (let i = 0; i < columnCount; i += 1) {
    const x = (i - (columnCount - 1) / 2) * (columnSpread / (columnCount - 1));
    colonnade.push([x, 6.1, -7.2, 0.62, 7.0, 0.62]);
    stoneBoxes.push([x, 2.8, -7.2, 1.5, 0.4, 1.5]);
    trimBoxes.push([x, 9.35, -7.2, 1.6, 0.5, 1.6]);
  }

  // Entablature: architrave, frieze and a cornice wide enough to roof the colonnade.
  stoneBoxes.push([0, 10.0, 1.2, 21, 0.8, 17.8]);
  trimBoxes.push([0, 10.9, 1.2, 21, 1.0, 17.8]);
  stoneBoxes.push([0, 11.75, 1.2, 22.4, 0.7, 18.6]);

  // A real gable over the colonnade: a triangular prism with a raking cornice,
  // a medallion in the tympanum, and acroteria on its three points.
  const pedimentShape = new THREE.Shape();
  pedimentShape.moveTo(-11.2, 0);
  pedimentShape.lineTo(11.2, 0);
  pedimentShape.lineTo(0, 3.4);
  pedimentShape.closePath();
  const pediment = new THREE.Mesh(
    new THREE.ExtrudeGeometry(pedimentShape, { depth: 6.0, bevelEnabled: false }),
    roof
  );
  pediment.position.set(0, 12.1, -8.3);
  pediment.castShadow = true;
  pediment.receiveShadow = true;
  group.add(pediment);

  // The doorway gets its own small gable, so the entrance reads as the entrance.
  const doorShape = new THREE.Shape();
  doorShape.moveTo(-2.4, 0);
  doorShape.lineTo(2.4, 0);
  doorShape.lineTo(0, 1.0);
  doorShape.closePath();
  const doorPediment = new THREE.Mesh(
    new THREE.ExtrudeGeometry(doorShape, { depth: 0.7, bevelEnabled: false }),
    trim
  );
  doorPediment.position.set(0, 6.95, -5.5);
  doorPediment.castShadow = true;
  group.add(doorPediment);

  const raking = Math.atan2(3.4, 11.2);
  trimBoxes.push([-5.6, 13.8, -8.55, 11.7, 0.5, 0.5, 0, 0, raking]);
  trimBoxes.push([5.6, 13.8, -8.55, 11.7, 0.5, 0.5, 0, 0, -raking]);
  trimBoxes.push([0, 12.25, -8.55, 23, 0.35, 0.6]);
  trimColumns.push([0, 13.3, -8.6, 1.0, 0.4, 1.0, Math.PI / 2, 0, 0]);
  trimCones.push([0, 16.0, -7.1, 0.5, 1.0, 0.5]);
  trimCones.push([-11.2, 12.6, -7.1, 0.45, 0.9, 0.45]);
  trimCones.push([11.2, 12.6, -7.1, 0.45, 0.9, 0.45]);

  // The tower: clock stage, open belfry, drum and dome -- the silhouette the
  // rest of the city navigates by.
  const towerZ = 3.5;
  stoneBoxes.push([0, 12.35, towerZ, 21, 0.5, 9.6]);
  stoneBoxes.push([0, 13.1, towerZ, 10, 1.2, 10]);
  stoneBoxes.push([0, 18.7, towerZ, 8, 10, 8]);
  for (const sx of [-1, 1]) {
    for (const dz of [-1, 1]) {
      trimBoxes.push([sx * 3.7, 18.7, towerZ + dz * 3.7, 0.7, 10, 0.7]);
    }
  }
  trimBoxes.push([0, 16.0, towerZ, 8.4, 0.4, 8.4]);

  for (const [nx, nz, ry] of [[0, -1, Math.PI], [0, 1, 0], [-1, 0, -Math.PI / 2], [1, 0, Math.PI / 2]]) {
    const wide = nz !== 0;
    trimBoxes.push([
      nx * 4.03, 21.0, towerZ + nz * 4.03,
      wide ? 4.0 : 0.2, 4.0, wide ? 0.2 : 4.0,
    ]);
    clockFaces.push([nx * 4.16, 21.0, towerZ + nz * 4.16, 3.2, 3.2, 1, 0, ry, 0]);
  }

  stoneBoxes.push([0, 24.1, towerZ, 9.6, 0.8, 9.6]);
  trimBoxes.push([0, 24.6, towerZ, 9.9, 0.3, 9.9]);
  for (const sx of [-1, 1]) {
    for (const dz of [-1, 1]) {
      stoneBoxes.push([sx * 2.95, 26.15, towerZ + dz * 2.95, 1.1, 2.8, 1.1]);
    }
  }
  stoneBoxes.push([0, 27.9, towerZ, 8.6, 0.7, 8.6]);
  trimBoxes.push([0, 28.35, towerZ, 8.9, 0.2, 8.9]);

  columns.push([0, 29.35, towerZ, 3.1, 2.2, 3.1]);
  for (let i = 0; i < 8; i += 1) {
    const a = (i / 8) * Math.PI * 2;
    columns.push([Math.cos(a) * 3.0, 29.3, towerZ + Math.sin(a) * 3.0, 0.22, 2.0, 0.22]);
  }
  trimColumns.push([0, 30.6, towerZ, 3.5, 0.3, 3.5]);

  const dome = new THREE.Mesh(
    new THREE.SphereGeometry(3.0, 24, 16, 0, Math.PI * 2, 0, Math.PI / 2),
    roof
  );
  dome.position.set(0, 30.75, towerZ);
  dome.castShadow = true;
  group.add(dome);

  trimColumns.push([0, 34.5, towerZ, 0.9, 1.5, 0.9]);
  roofCones.push([0, 35.65, towerZ, 1.15, 0.8, 1.15]);
  trimColumns.push([0, 36.5, towerZ, 0.12, 0.9, 0.12]);
  glows.push([0, 37.2, towerZ, 0.5, 0.5, 0.5]);

  // Plaza: reserved ground, paved, and not a raycast target. A wide disc left
  // raycastable swallowed every hover and click near the centre of the plan.
  const plaza = new THREE.Mesh(
    new THREE.CircleGeometry(26, 64),
    new THREE.MeshStandardMaterial({ map: makePlazaTexture(THREE), roughness: 0.95 })
  );
  plaza.rotation.x = -Math.PI / 2;
  // In the hall's own local units, scaled to the world by `group.scale` below;
  // `plazaTopY` reads the same number for anything the city lays on the plaza.
  plaza.position.set(0, plazaY / scale, 0);
  plaza.raycast = () => {};
  group.add(plaza);

  const curb = new THREE.Mesh(new THREE.RingGeometry(25.2, 26, 64), trim);
  curb.rotation.x = -Math.PI / 2;
  curb.position.set(0, 0.14, 0);
  curb.raycast = () => {};
  group.add(curb);

  for (let i = 0; i < 4; i += 1) {
    const a = Math.PI / 4 + i * (Math.PI / 2);
    const x = Math.cos(a) * 21;
    const z = Math.sin(a) * 21;
    trimColumns.push([x, 2.0, z, 0.16, 4.0, 0.16]);
    glows.push([x, 4.2, z, 0.4, 0.4, 0.4]);
  }

  group.add(instancePlacements(THREE, unitBox, stone, stoneBoxes));
  group.add(instancePlacements(THREE, unitBox, trim, trimBoxes));
  group.add(instancePlacements(THREE, unitBox, roof, roofBoxes));
  group.add(instancePlacements(THREE, unitBox, glass, glassBoxes));
  group.add(instancePlacements(THREE, unitColumn, stone, columns));
  group.add(instancePlacements(THREE, unitColumn, trim, colonnade));
  group.add(instancePlacements(THREE, unitColumn, trim, trimColumns));
  group.add(instancePlacements(THREE, unitCone, roof, roofCones));
  group.add(instancePlacements(THREE, unitCone, trim, trimCones));
  group.add(instancePlacements(THREE, unitSphere, glow, glows));
  group.add(instancePlacements(
    THREE,
    unitPlane,
    new THREE.MeshStandardMaterial({ map: makeClockTexture(THREE), roughness: 0.5, metalness: 0.05 }),
    clockFaces
  ));

  group.position.set(cx, 0, cz);
  group.scale.setScalar(scale);

  // The same rectangle the analyzer kept clear, so what walk mode collides with
  // is exactly the ground no building was put on.
  const footprint = hall && hall.footprint
    ? {
        x0: hall.footprint[0],
        z0: hall.footprint[1],
        x1: hall.footprint[0] + hall.footprint[2],
        z1: hall.footprint[1] + hall.footprint[3],
      }
    : { x0: cx - 15 * scale, z0: cz - 10 * scale, x1: cx + 15 * scale, z1: cz + 10 * scale };

  group.userData = {
    centre: new THREE.Vector3(cx, 0, cz),
    // The plaza's height in WORLD metres, so a check can read the drawn surface
    // rather than re-deriving it from `scale` (Z-275: one number, not two).
    plazaY,
    scale,
    radius: hall && hall.plazaRadius ? hall.plazaRadius : 30 * scale,
    // Occupies the plan so walk mode cannot stand inside it.
    box: {
      id: -1,
      rel: '__city_hall__',
      ...footprint,
      height: 38 * scale,
      isCityHall: true,
    },
  };
  return group;
}

/**
 * L3 impostors: one box per district that is not currently resident.
 *
 * Chunk streaming keeps a bounded working set, which would otherwise leave a
 * hard edge where the loaded city stops. A single impostor box per unloaded
 * district -- sized from the manifest's own skyline envelope and maximum
 * height -- fills the horizon for one extra draw call, no matter how many
 * districts are missing.
 */
export function createImpostors(THREE, manifest, residentIds) {
  const missing = manifest.districts.filter((d) => !residentIds.has(d.id));
  if (!missing.length) return null;

  const geometry = new THREE.BoxGeometry(1, 1, 1);
  geometry.translate(0, 0.5, 0);
  const material = new THREE.MeshStandardMaterial({
    color: 0x59637a,
    roughness: 0.95,
    metalness: 0.05,
    emissive: new THREE.Color(0x2a2f3d),
    emissiveIntensity: 1,
  });
  const mesh = new THREE.InstancedMesh(geometry, material, missing.length);
  mesh.name = 'district-impostors';
  const matrix = new THREE.Matrix4();
  const white = new THREE.Color(0xffffff);

  missing.forEach((district, index) => {
    const [x, z, w, h] = district.rect;
    const skyline = district.skyline || {};
    const envelope = skyline.envelope || [10, 10];
    // One massing block standing in for the district's skyline: wide enough to
    // read as a block, tall enough to read as its tallest building.
    const width = Math.max(8, Math.min(w * 0.7, envelope[0] * 3));
    const depth = Math.max(8, Math.min(h * 0.7, envelope[1] * 3));
    const height = Math.max(6, (Number.isFinite(skyline.maxHeight) ? skyline.maxHeight : 0) * 0.85);
    matrix.makeScale(width, height, depth);
    // On the district's own plinth, like the buildings it stands in for: an
    // impostor at `y = 0` was up to 0.42 m inside the plate of a nested folder,
    // which is exactly the step the reader was meant to be able to see from the
    // moment the chunk stream had not caught up.
    matrix.setPosition(x + w / 2, plinthTop(district.level), z + h / 2);
    mesh.setMatrixAt(index, matrix);
    mesh.setColorAt(index, white);
  });
  mesh.instanceMatrix.needsUpdate = true;
  if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  mesh.userData.baseColors = Float32Array.from(mesh.instanceColor.array);
  mesh.userData.districts = missing;
  return mesh;
}

/**
 * A marker for a whole district, used to show what is being talked about.
 *
 * A district is not one object -- it is a folder -- so it gets a ground outline
 * and a translucent slab rather than a highlight on a single mesh.
 */
export function createDistrictMarker(THREE) {
  const group = new THREE.Group();
  group.name = 'district-marker';
  group.visible = false;
  group.renderOrder = 998;

  const fill = new THREE.Mesh(
    new THREE.PlaneGeometry(1, 1),
    new THREE.MeshBasicMaterial({
      color: 0xffc978,
      transparent: true,
      opacity: 0.12,
      depthWrite: false,
      side: THREE.DoubleSide,
    })
  );
  fill.rotation.x = -Math.PI / 2;
  fill.renderOrder = 998;
  group.add(fill);

  const loop = new THREE.LineLoop(
    new THREE.BufferGeometry().setFromPoints([
      new THREE.Vector3(0, 0, 0),
      new THREE.Vector3(1, 0, 0),
      new THREE.Vector3(1, 0, 1),
      new THREE.Vector3(0, 0, 1),
    ]),
    // Drawn through buildings on purpose: a district boundary should read even
    // when towers stand on it. The fill stays depth-tested so it never paints
    // over the city.
    new THREE.LineBasicMaterial({
      color: 0xffc978,
      transparent: true,
      opacity: 0.95,
      depthTest: false,
    })
  );
  loop.renderOrder = 1000;
  group.add(loop);

  group.userData.outline = loop;
  group.userData.fill = fill;
  return group;
}

/**
 * Place a district marker over a district rect, raised just above the plate.
 *
 * `level` is the region's nesting level, so a marker drawn round a level-3
 * folder's plate lands on that plate rather than on the world datum: the plate
 * is `plinthTop(level) + 0.03`, and an outline 16 cm over the datum would be
 * inside it. Callers that pass a region rect must pass its level for the same
 * reason -- the marker is a ground mark and the ground is the plinth.
 */
export function placeDistrictMarker(marker, rect, y = 0.16, level = 0) {
  const [x, z, w, h] = rect;
  marker.position.set(x, plinthTop(level) + y, z);
  marker.userData.outline.scale.set(w, 1, h);
  marker.userData.fill.scale.set(w, 1, h);
  marker.userData.fill.position.set(w / 2, 0, h / 2);
  marker.userData.outline.position.set(0, 0, 0);
  marker.visible = true;
}
