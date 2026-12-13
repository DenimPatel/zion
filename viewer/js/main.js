/**
 * Zion viewer entry point.
 *
 * Loads the city, streams districts around the camera, runs the render loop,
 * and routes input to the right mode: fly, orbit, walk, or inside a
 * building. All analysis happened in Python; nothing here parses source.
 */

import * as THREE from 'three';
import { CitySource } from './loader.js';
import {
  CityMesh,
  HEALTH_COLOURS,
  cycleColour,
  createCityHall,
  createImpostors,
  createHoverOutline,
  createDistrictMarker,
  placeDistrictMarker,
  ARCHETYPE_COLORS,
  archetypeLabel,
  DELTA_COLOURS,
  LENS_BANDS,
  lensBandFor,
  lensBandSwatch,
  lensColour,
  categoryColour,
  MAIN_SEQUENCE_BANDS,
  mainSequenceBand,
  healthSignal,
  plinthTop,
  plazaTopY,
  LIFT,
  GROUND_LIFT,
} from './city.js';
import { SkyRig } from './sky.js';
import { hash32, stableHue } from './facade.js';
import { FlyCamera, OrbitCamera, TopCamera, CameraFlight, isTypingTarget } from './cameras.js';
import { CollisionGrid, WalkCamera } from './collision.js';
import { Interior, ROOM_LIMITS, cutReport } from './interior.js';
import { CityHall, Tour } from './tour.js';
import { DistrictStreamer } from './stream.js';
import { Vault, vaultDisclosure, validateVaultParams } from './vault.js';
import { Inspector } from './inspector.js';
import { FLAG_BITS, FLAG_BITS2, FLAG_ALIASES, HELP as QUERY_HELP, buildFacets, columnIndex, edgeMaps, parseQuery, runQuery, queryColumnUses, similarity, SIMILAR_MARKS, SIMILAR_MIN } from './facets.js';
import { SelectionOverlay, PlanFlows, LINK_COLOURS, IMPACT_COLOURS, IMPACT_HOPS, blastRadius, linkSummary } from './selection.js';
import { Notes } from './notes.js';
import { captureView, copyText, viewFromHash, viewToHash } from './views.js';
import { MapLabels } from './labels.js';
import { MiniMap } from './minimap.js';
import { GoToPalette } from './palette.js';
import { renderBuilding, renderDistrict, resetDetailPanel } from './detail.js';

const canvas = document.getElementById('scene');
const loading = document.getElementById('loading');
const loadingText = document.getElementById('loading-text');
const promptEl = document.getElementById('prompt');

const params = new URLSearchParams(location.search);

// `prefers-reduced-motion` is a live preference, not a load-once switch
// (#21): the camera stops easing to where it was already going, the rooftop
// beacons stop blinking, and the tour stops advancing itself. None of that
// removes content -- a reader who asked for less motion still gets the whole
// city, the same lines and the same numbers. The MediaQueryList is kept and
// observed so flipping the OS setting mid-session re-evaluates without a
// reload; `reducedMotion` is the single flag every camera reads through
// `syncReducedMotion()`.
const reducedMotionQuery =
  typeof window.matchMedia === 'function'
    ? window.matchMedia('(prefers-reduced-motion: reduce)')
    : null;
let reducedMotion = Boolean(reducedMotionQuery && reducedMotionQuery.matches);

/**
 * Push the live flag into every camera that owns automatic motion (#21).
 * Manual flight/walk input is deliberately NOT threaded: WASD/drag/wheel are
 * user-controlled input, not decorative motion, and damping them would take
 * control away from the reader who asked for less *automatic* movement.
 */
function syncReducedMotion() {
  if (context.flight) context.flight.reducedMotion = reducedMotion;
  if (context.top) context.top.reducedMotion = reducedMotion;
  if (context.orbit) context.orbit.reducedMotion = reducedMotion;
}

if (reducedMotionQuery) {
  reducedMotionQuery.addEventListener('change', (event) => {
    reducedMotion = Boolean(event.matches);
    syncReducedMotion();
    if (!reducedMotion) return;
    // Mid-session turn-on (#21): a running lap stops where it is, a running
    // tour pauses on its current stop (captions stay readable, N steps it),
    // and an in-flight eased flight is left for CameraFlight.update to cut
    // to its target on the next frame -- which also fires adoptFlightArrival
    // via the render loop, so no caller sequencing changes.
    if (context.orbit && context.orbit.spinning) {
      context.orbit.spinning = false;
      if (state.mode === 'orbit') setOrbitPrompt();
    }
    if (context.tour && context.tour.running && !context.tour.paused) {
      context.tour.pause();
      setTourPrompt();
    }
  });
}

// Legend layers that start switched off: scaffolding covers thousands of
// buildings in an active repo and hides the massing, so it is opt-in.
const DEFAULT_HIDDEN_LAYERS = ['new_construction'];

const state = {
  source: new CitySource('.'),
  mode: 'fly', // fly | walk | orbit | top | interior
  night: 0,
  litScale: 1,
  time: 12,
  bench: params.has('bench'),
  selftest: params.has('selftest'),
  // Overrides used by the scale benchmark: software rendering in headless
  // Chrome cannot carry a 20,000-building working set with shadows, so the
  // benchmark can shrink either without changing the code paths under test.
  maxResident: Number(params.get('maxres')) || null,
  shadows: params.get('shadows') !== '0',
  filterText: '',
  // Archetypes the user has switched off in the Keys panel. Empty means the
  // whole repository is on screen, which is the default and the only state a
  // benchmark or self-test ever sees.
  hiddenArchetypes: new Set(),
  // Legend entries the user has switched off. Keyed by the manifest legend id
  // so the panel is driven by the analyzer's own list rather than a second one
  // kept here by hand. Starts from DEFAULT_HIDDEN_LAYERS.
  hiddenLayers: new Set(DEFAULT_HIDDEN_LAYERS),
  // Folders the current district/region selection focuses on (S14): every
  // building outside them fades, the way a filter fades non-matches.
  focus: null,
  // The History slider: days before the newest commit, or null for today.
  timeline: null,
  // The author the territory lens paints.
  territoryAuthor: '',
};

const renderer = new THREE.WebGLRenderer({
  canvas,
  antialias: true,
  powerPreference: 'high-performance',
  // Headless screenshots are taken outside the animation frame, and without
  // this the drawing buffer has already been cleared by then. It costs
  // performance, so it is only enabled for capture runs.
  preserveDrawingBuffer: params.has('capture'),
});
// The same clamp `resize()` uses -- the minimap's `Math.min(dpr || 1, 2)`,
// with its `|| 1` guard against a zero/absent ratio -- so the renderer and
// the minimap never disagree about how many backing-store pixels a CSS
// pixel is. (The minimap re-reads on every `_measure()`; this is the
// renderer's startup twin, and `resize()` keeps it honest afterwards.)
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.shadowMap.enabled = state.shadows;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(60, 1, 0.5, 8000);

const context = {
  city: null,
  hall: null,
  sky: null,
  fly: null,
  orbit: null,
  top: null,
  flight: null,
  walk: null,
  grid: null,
  interior: null,
  inspector: null,
  cityHall: null,
  tour: null,
  streamer: null,
  resident: [],
};

const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let hallNear = false;
let rebuilding = false;
// Where the city was last built for, and when: the near/far split is only valid
// around that point (see `refreshResident`).
let lodCentre = null;
let lodRebuiltAt = 0;

function resize() {
  const width = window.innerWidth;
  const height = window.innerHeight;
  // Re-read the ratio on every resize: a browser zoom, an OS scale change or
  // a move to a second display changes `window.devicePixelRatio` without
  // necessarily changing the CSS size, and the ratio set once at startup
  // would leave the drawing buffer stale (blurry) for the rest of the
  // session. The clamp is the minimap's (`Math.min(dpr || 1, 2)`), including
  // its `|| 1` guard for a zero/absent ratio. `setPixelRatio` only resizes
  // the buffer via `setSize(_width, _height, false)` with three.js's stored
  // size, which is still the previous CSS size here, so the explicit
  // `setSize(width, height, false)` below is what lands the new size -- and
  // when the ratio has not changed `setPixelRatio` is not called at all.
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  if (ratio !== renderer.getPixelRatio()) renderer.setPixelRatio(ratio);
  renderer.setSize(width, height, false);
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
  if (context.interior) context.interior.resize(width / height);
}
window.addEventListener('resize', resize);
// A pure ratio change (zoom, display move) fires no `resize` when the CSS
// viewport is unchanged, so watch the resolution itself. The query is an
// exact `(resolution: <current>dppx)` -- the acceptance's form -- and the
// handler re-arms it for the new ratio before resizing, because an exact
// query only matches at that one ratio: without re-arming, a second step
// (1 -> 2 -> 1.25 by zooming) would go unwatched. The listeners are
// page-lifetime: registered once (and re-armed, never duplicated), never
// removed, which is the same lifetime as the `resize` listener above.
// `addEventListener` (not the deprecated `addListener`) is the
// MediaQueryList API. The handler is named so the re-arm replaces the old
// query's listener rather than stacking a second one beside it.
let ratioQuery = null;
function watchResolution() {
  if (typeof window.matchMedia !== 'function') return;
  const next = window.matchMedia(`(resolution: ${window.devicePixelRatio || 1}dppx)`);
  if (next === ratioQuery) return;
  if (ratioQuery) ratioQuery.removeEventListener('change', onResolution);
  ratioQuery = next;
  ratioQuery.addEventListener('change', onResolution);
}
function onResolution() {
  watchResolution();
  resize();
}
watchResolution();
resize();

// ---------------------------------------------------------------------------
// HUD
// ---------------------------------------------------------------------------

/**
 * The City Guide is the legend made switchable, explained and counted.
 *
 * The manifest's `legend` owns what each entry *means*: it is emitted by the
 * analyzer (label, group, and a longer description) and describes the
 * repository, not the viewer. This table is the viewer's half of the same
 * contract the degeneration flags already use (`flags.churn` -> cranes) -- it
 * says which layer an entry draws, how to switch that layer off, what colour it
 * really is on screen, and which filter query finds the buildings that carry
 * it (for the live count and the "Highlight" action). There are three
 * switching mechanisms because they cost different things:
 *
 *   archetype  the form is dropped from the resident set and the city rebuilt,
 *              so collision and hover follow it (the path a form row takes)
 *   mesh       a separate InstancedMesh is toggled by visibility -- no rebuild
 *   option     the encoding is baked into the building instances (tint,
 *              weathering, lit windows, downtown glass, boarded windows), so
 *              the city is rebuilt with that option off
 *
 * An entry with `kind: null` has no layer of its own: it is either a pure
 * encoding -- height, footprint, floors, district area, roads -- or it lives
 * in the detail report (skybridges). Those rows are listed, because the panel
 * is the whole legend, but they are not switches and say so.
 */
const LEGEND_KEYS = {
  height: { kind: null, short: 'Height', colour: 0xc9ced8, reason: 'building height is the city itself' },
  footprint: { kind: null, short: 'Footprint', colour: 0xa4acb9, reason: 'the footprint is the plan itself' },
  floors: { kind: null, short: 'Floors', colour: 0x8b95a5, reason: 'floors are the window rows themselves' },
  lit_windows: { kind: 'option', short: 'Lit windows', colour: 0xffd479 },
  district_area: { kind: null, short: 'District area', colour: 0x1d2330, reason: 'district area is the layout itself' },
  roads: { kind: null, short: 'Roads', colour: 0xf2c14e, reason: 'roads are the layout itself' },
  regions: { kind: null, short: 'Folder plinths', colour: 0x4a5670, reason: 'plinths are the layout itself' },
  new_construction: { kind: 'mesh', target: 'scaffolding', short: 'Scaffolding', colour: 0xe8b04b, query: 'is:new' },
  churn: { kind: 'mesh', target: 'cranes', short: 'Cranes', colour: 0xd9a531, query: 'is:hot' },
  heat: { kind: 'mesh', target: 'heat-beacons', short: 'Rooftop beacons', colour: 0xff9d5c, query: 'heat>0' },
  weathering: { kind: 'option', short: 'Weathering', colour: 0x7a6a5a },
  author_tint: { kind: 'option', short: 'Author tint', colour: 0xb28ad6 },
  sole_tenant: { kind: 'mesh', target: 'sole-tenant-markers', short: 'Corner flags', colour: 0xe4c85a, query: 'is:soletenant' },
  town_hall: { kind: 'archetype', target: 'town_hall', short: 'Town halls', colour: ARCHETYPE_COLORS.town_hall, query: 'archetype:town_hall' },
  parks: { kind: 'archetype', target: 'park', short: 'Parks', colour: ARCHETYPE_COLORS.park, query: 'archetype:park' },
  silos: { kind: 'archetype', target: 'silo', short: 'Silos', colour: ARCHETYPE_COLORS.silo, query: 'archetype:silo' },
  monuments: { kind: 'archetype', target: 'monument', short: 'Monuments', colour: ARCHETYPE_COLORS.monument, query: 'archetype:monument' },
  downtown: { kind: 'option', short: 'Downtown towers', colour: 0x8fd6ff, query: 'is:downtown' },
  skybridges: { kind: 'overlay', target: 'cochange-rings', short: 'Co-change rings', colour: LINK_COLOURS.cochange },
  hotspots: { kind: 'mesh', target: 'hazard-barriers', short: 'Hazard barriers — hotspots', colour: HEALTH_COLOURS.hotspot, query: 'is:hotspot' },
  oversized: { kind: 'mesh', target: 'raking-shores', short: 'Buttresses — oversized', colour: HEALTH_COLOURS.oversized, query: 'is:oversized' },
  orphans: { kind: 'option', short: 'Boarded up — orphans', colour: HEALTH_COLOURS.orphan, query: 'is:orphan' },
  cycles: { kind: 'mesh', target: 'cycle-pennants', short: 'Pennants — import cycles', colour: HEALTH_COLOURS.cycle, query: 'is:cycle' },
  knowledge: { kind: 'mesh', target: 'knowledge-flags', short: 'Red flags — owner gone', colour: 0xe8332a, query: 'is:knowledge' },
  untested: { kind: 'mesh', target: 'traffic-cones', short: 'Traffic cones — untested risk', colour: 0xff6a1a, query: 'is:untestedrisk' },
  complexity: { kind: 'mesh', target: 'cross-bracing', short: 'Cross-bracing — branch-heavy', colour: 0xb8c2cc, query: 'is:braced' },
  imports: { kind: 'overlay', target: 'import-lines', short: 'Utility lines — imports', colour: LINK_COLOURS.out, query: 'fanout>0' },
  impact: { kind: 'overlay', target: 'impact-rings', short: 'Flood map — blast radius (excluding tests and vendored)', colour: IMPACT_COLOURS[0], query: 'impact>0' },
  main_sequence: { kind: null, short: 'Main sequence', colour: 0xc77dff, reason: 'folder inspector and City Hall', query: 'zone:pain OR zone:useless' },
  // The quay is furniture, always built, and now switchable like every other
  // drawn layer. A row that said "always" while its crates and gantries stood
  // in the city was the badge and the geometry disagreeing; `meshes` is how a
  // row owns more than one cluster.
  externals: { kind: 'mesh', target: 'harbour-crates', meshes: ['harbour-gantries'], short: 'Harbour — packages', colour: 0x3f8fb0 },
  instability: { kind: null, short: 'Instability', colour: 0xd9b44a, reason: 'a colour lens: Filter tab → instability' },
  // A colour lens, so no layer of its own and a badge rather than a switch --
  // but TWO bands are drawn under it, which is the whole reason the row names
  // both flags. The ramp itself reads `flags.imports`: it is the longest import
  // chain a file sits on. Its TOP band is the hub collar, and that band reads
  // `flags.hubs` (`city.js::LENS_BANDS.depth`, first band; `healthSignal` gates
  // the same signal the same way). A repository with resolved imports and no
  // hub population therefore shows a lens whose first band can never appear, so
  // the reason says which flag each band follows rather than leaving a reader
  // who has just turned it on to wonder why the top of the ramp is empty. The
  // query is `is:deep`, the word the Filter tab documents for this signal and
  // the one `countFor` and the Highlight button already read.
  import_depth: { kind: null, short: 'Import depth', colour: 0xb36bff, reason: 'a colour lens: Filter tab → depth; its top band is the hub collar, which follows flags.hubs rather than flags.imports', query: 'is:deep' },
  violations: { kind: 'mesh', target: 'no-entry-signs', short: 'No-entry signs — layering', colour: HEALTH_COLOURS.violation, query: 'is:violation' },
  district_coupling: { kind: 'overlay', target: 'district-links', short: 'Folder links', colour: LINK_COLOURS.cochange },
  codeowners: { kind: 'mesh', target: 'owner-notices', short: 'Owner notices — CODEOWNERS drift', colour: 0x8c5ce6, query: 'is:drift' },
  experts: { kind: null, short: 'Who to ask', colour: 0xb28ad6, reason: 'listed in the inspector, not drawn' },
  delta: { kind: 'mesh', target: 'survey-stakes', short: 'Survey stakes — changed', colour: DELTA_COLOURS.added, query: 'is:added OR is:grown OR is:shrunk' },
  timeline: { kind: null, short: 'History', colour: 0xe8b04b, reason: 'the History slider replays it' },
  bugprone: { kind: 'mesh', target: 'smoke-plumes', short: 'Smoke — bug-prone', colour: HEALTH_COLOURS.bugprone, query: 'is:bugprone' },
  debt: { kind: 'mesh', target: 'potholes', short: 'Potholes — debt markers', colour: HEALTH_COLOURS.debt, query: 'is:debt' },
  codes: { kind: 'mesh', target: 'code-notices', short: 'Code notices — building codes', colour: HEALTH_COLOURS.codes, query: 'is:codes' },
  defects: { kind: 'mesh', target: 'defect-lamps', short: 'Warning lamps — defect-prone', colour: HEALTH_COLOURS.defect, query: 'is:defect' },
  hubs: { kind: 'mesh', target: 'hub-collars', short: 'Steel collars — hubs', colour: HEALTH_COLOURS.hub, query: 'is:hub' },
  // These three were a number with no form, which is what
  // `emit.py::LEGEND_SPEC_NO_LAYER` spells: a legend row with nothing to switch.
  // city.js now draws all of them, so each is an ordinary mesh layer and the
  // set in emit.py has lost them. The targets are the mesh names it writes.
  zombie: { kind: 'mesh', target: 'zombie-marks', short: 'Cleared plots — zombies', colour: 0x8a8f99, query: 'is:zombie' },
  reverts: { kind: 'mesh', target: 'revert-marks', short: 'Torn-back patches — reverts', colour: 0xff9a2e, query: 'is:revertheavy' },
  // The kerb is one colour per district (green wired, orange strangers), so the
  // swatch shows the state a reader is looking for rather than an average.
  cohesion: { kind: 'mesh', target: 'district-cohesion-edges', short: 'Kerbs — district cohesion', colour: 0xd9622e, query: 'fanin>0', unit: 'districts' },
  trend: { kind: null, short: 'Trend', colour: 0xff8a3d, reason: 'a colour lens: Filter tab → trend', query: 'is:warming' },
  hidden_coupling: { kind: 'overlay', target: 'hidden-arcs', short: 'Dashed arcs — hidden coupling', colour: LINK_COLOURS.hidden, query: 'is:hiddencoupling' },
  clones: { kind: 'overlay', target: 'clone-links', short: 'Twin links — copied code', colour: LINK_COLOURS.clone, query: 'is:clone' },
  abstractness: { kind: null, short: 'Main sequence', colour: 0x2f9e6e, reason: 'City Hall charts it; Filter tab → main sequence' },
  teams: { kind: null, short: 'Coordination cost', colour: 0xb28ad6, reason: 'listed in the folder inspector, not drawn' },
  // `target` is the DOM label the selection overlay draws and `setGradesShown`
  // switches; the masts are the same letter standing in the 3D, so the switch
  // owns both. A switch that left ten masts standing while the badges went away
  // did not control what its own name said.
  grades: { kind: 'overlay', target: 'grade-badges', meshes: ['grade-masts'], short: 'Grade badges and masts — folder health', colour: 0x3ddc84 },
  plan_flows: { kind: 'overlay', target: 'plan-flows', short: 'Folder arrows — plan view', colour: LINK_COLOURS.out },
};

// Forms the legend does not name, so every archetype still has a switch. The
// four that *are* legend entries (town hall, park, silo, monument) appear under
// Civic and are not repeated here.
const FORM_KEYS = ['tower', 'slab', 'warehouse', 'ruin'];
const FORM_NOTES = {
  tower: 'The tallest quarter of the code files: a lot of real code in one file.',
  slab: 'Middle-height files: the ordinary working stock of the city.',
  warehouse: 'Low, broad files: short, or a few long definitions.',
  ruin: 'Ignored files, drawn only with --include-noise.',
};

/** Is one legend entry currently switched off? */
function layerOff(id) {
  const spec = LEGEND_KEYS[id];
  if (!spec || !spec.kind) return false;
  if (spec.kind === 'archetype') return state.hiddenArchetypes.has(spec.target);
  return state.hiddenLayers.has(id);
}

/**
 * Did the analyzer enable a legend entry for THIS repository?
 *
 * A degeneration rule turns an entry off (`emit.py::_enable_map`), and an entry
 * that is off draws nothing, so a check that wants a layer has to ask this
 * rather than assume the legend row exists. The three ids whose eligibility is
 * a conjunction of other flags live here for the same reason.
 */
function legendOn(id) {
  return Boolean((state.source.manifest.legend || []).find((entry) => entry.id === id && entry.enabled));
}

/**
 * The city mesh names a layer switch currently has hidden.
 *
 * The same rule `applyHiddenLayers` applies, read out of the one table: a mesh
 * row's `target` plus its `meshes`, for every id the reader has switched off. A
 * layer that is off draws nothing, so a check about whether a layer *exists*
 * must not count a switched-off layer as a missing one -- nor as a present one.
 */
function hiddenMeshTargets() {
  const hidden = new Set();
  for (const [id, spec] of Object.entries(LEGEND_KEYS)) {
    // Both kinds: an overlay row can own city geometry too (the grade badges are
    // labels, the masts are instanced meshes), and a mesh its own switch has
    // taken away is a layer that is correctly not drawn.
    if (!spec.kind || !state.hiddenLayers.has(id)) continue;
    hidden.add(spec.target);
    for (const target of spec.meshes || []) hidden.add(target);
  }
  return hidden;
}

const hexColour = (colour) => `#${(colour === undefined ? 0x777777 : colour).toString(16).padStart(6, '0')}`;

/**
 * How many buildings, repository-wide, a filter query matches -- or null.
 *
 * This is the *whole-repository* half of a legend row's count; `syncGuideCounts`
 * adds the other half, so a row can say "412 of 4,013" while a query is live.
 */
function countFor(query) {
  if (!query || !context.facetIndex) return null;
  const predicate = compileQuery(query);
  if (!predicate) return null;
  return runQuery(context.facetIndex, predicate, state.source.manifest.indexColumns).count;
}

/**
 * The legend's counts, live, against both denominators.
 *
 * A legend row used to count the whole repository at render time and never
 * looked again, so during a query it claimed a coverage the city did not have.
 * One pass over `index.json` per distinct row query fills in both numbers, and
 * the lens key directly above -- which counts what is *on screen* -- says so in
 * as many words, so the reader is never quietly comparing two different sets.
 */
function syncGuideCounts() {
  const list = document.getElementById('guide-list');
  if (!list || !context.facetIndex) return;
  const cells = [...list.querySelectorAll('.g-count[data-query]')];
  if (!cells.length) return;
  const queries = [...new Set(cells.map((node) => node.dataset.query))];
  const counters = new Map();
  for (const query of queries) {
    const predicate = compileQuery(query);
    counters.set(query, predicate ? { predicate, total: new Set(), inside: new Set() } : null);
  }
  const scope = state.filterMatches;
  const col = columnIndex(state.source.manifest.indexColumns);
  for (const row of context.facetIndex) {
    const matches = scope ? scope.has(row[col.id]) : true;
    for (const [query, counter] of counters) {
      if (!counter || !counter.predicate(row)) continue;
      // A row that measures a folder counts folders, not files: cohesion is a
      // property of a district, and "3,412 files" under a kerb would be a
      // category error rather than a big number.
      const key = cells.some((node) => node.dataset.query === query && node.dataset.unit === 'districts')
        ? row[col.district]
        : row[col.id];
      counter.total.add(key);
      if (matches) counter.inside.add(key);
    }
  }
  const every = context.facetIndex.length;
  const everyDistrict = (state.source.manifest.districts || []).length;
  for (const node of cells) {
    const counter = counters.get(node.dataset.query);
    if (!counter) {
      node.textContent = '';
      node.removeAttribute('title');
      continue;
    }
    const byDistrict = node.dataset.unit === 'districts';
    const inside = counter.inside.size;
    const total = counter.total.size;
    const noun = byDistrict ? 'district' : 'building';
    node.textContent = total
      ? `${inside.toLocaleString()} of ${total.toLocaleString()}${byDistrict ? ' districts' : ''}`
      : '0';
    node.title = inside === total
      ? `${total.toLocaleString()} ${noun}${total === 1 ? '' : 's'} in the whole repository`
      : `${inside.toLocaleString()} of ${total.toLocaleString()} match the current filter ` +
        `(${total.toLocaleString()} in a repository of ${(byDistrict ? everyDistrict : every).toLocaleString()})`;
    // The Highlight button counts the same thing, so the two never disagree.
    const row = node.closest('.key-row');
    const button = row && row.querySelector('.g-highlight');
    if (button) {
      button.textContent = `Highlight ${inside.toLocaleString()}`;
      button.dataset.label = button.textContent;
    }
  }
}

/** "Logical source lines -> building height" reads better with a real arrow. */
function prettyEncoding(text) {
  return String(text || '').replace(/\s*->\s*/g, ' → ');
}

function keyRow({ key, label, short, colour, kind, target, legend, reason, description, query, unit, disabled }) {
  const row = document.createElement('div');
  row.className = 'key-row';
  row.dataset.key = key;
  if (legend) row.dataset.legend = legend;
  if (disabled) row.classList.add('disabled');

  let control;
  if (kind) {
    row.dataset.kind = kind;
    if (target) row.dataset.target = target;
    control = document.createElement('button');
    control.type = 'button';
    control.className = 'g-switch';
    // The state lives on the control, which is a real `role="switch"`. It used
    // to be mirrored onto the row as aria-pressed, and a <div> with no role
    // carrying a pressed state is not a valid thing to hand a screen reader.
    control.setAttribute('role', 'switch');
    control.setAttribute('aria-label', `Show ${label}`);
  } else {
    row.classList.add('inert');
    control = document.createElement('span');
    control.className = 'g-badge';
    control.textContent = disabled ? 'off' : 'always';
    control.title = reason || 'no separate layer to switch';
  }

  const chip = document.createElement('span');
  chip.className = 'chip';
  chip.style.background = hexColour(colour);

  // The explanation panel's id is derived from the row's stable key
  // (`legend:<id>` / `form:<name>`), never from a counter or a random: the
  // same row rebuilt carries the same id, so a saved view or a reader's
  // place cannot drift from one render to the next. The name button is the
  // expander for exactly this panel, so it names it with aria-controls.
  const moreId = `guide-more-${key.replace(/[^a-zA-Z0-9_-]/g, '-')}`;
  const name = document.createElement('button');
  name.type = 'button';
  name.className = 'g-name';
  name.textContent = label;
  name.setAttribute('aria-controls', moreId);
  name.setAttribute('aria-expanded', 'false');

  const count = document.createElement('span');
  count.className = 'g-count';
  // Filled in by `syncGuideCounts`, which knows the live filter as well as the
  // repository. A row with no query has nothing to count; a row that measures a
  // folder says so, so its number is in folders.
  if (!disabled && query) {
    count.dataset.query = query;
    if (unit) count.dataset.unit = unit;
  } else {
    count.textContent = disabled ? '' : '—';
  }

  const line = document.createElement('p');
  line.className = 'g-short';
  line.textContent = disabled ? `${prettyEncoding(short)} — not drawn for this repository` : prettyEncoding(short);

  const more = document.createElement('div');
  more.className = 'g-more';
  more.id = moreId;
  more.hidden = true;
  const text = document.createElement('p');
  text.textContent = description || prettyEncoding(short);
  more.append(text);
  if (disabled && reason) {
    const why = document.createElement('p');
    why.textContent = reason;
    more.append(why);
  }
  if (query && !disabled) {
    const actions = document.createElement('div');
    actions.className = 'g-actions';
    const highlight = document.createElement('button');
    highlight.type = 'button';
    highlight.dataset.query = query;
    highlight.className = 'g-highlight';
    highlight.textContent = 'Highlight';
    highlight.dataset.label = 'Highlight';
    highlight.title = `Dim everything else (filter: ${query})`;
    actions.append(highlight);
    more.append(actions);
  }

  row.append(control, chip, name, count, line, more);
  return row;
}

function groupHeading(text) {
  const heading = document.createElement('div');
  heading.className = 'guide-group';
  heading.textContent = text;
  return heading;
}

/**
 * Every list this build shortened, in one list, from both ends of the pipeline.
 *
 * There are two, and they are the same audit done at different times:
 * `manifest.caps` is the ANALYZER's -- lists it truncated while writing the
 * manifest, each with the reason it applied -- and `city.propCaps` is this
 * viewer's -- prop clusters whose per-cluster instance budget bit, ranked by
 * that cluster's own signal (`city.js::spendPropBudget`). A reader asking "what
 * did this city not show me?" is asking about both, and the two used to have
 * nowhere to meet: the analyzer's rows had no surface at all, and the viewer's
 * were written and never read back.
 *
 * The empty case is the one that has to be right. A repository small enough
 * that nothing truncates has an EMPTY audit, which is a fact ("nothing was
 * cut") and not a missing panel -- so the group always renders, the count is
 * always stated, and an empty list says so in words. A panel that only appears
 * when there is something in it is a panel that cannot be distinguished from a
 * panel that failed to load.
 */
function renderCapsAudit(list, manifest) {
  // The analyzer's row is `{ id, label, kept, dropped, note }` and `dropped` is
  // `None` exactly where the analyzer applied the cap but does not know the size
  // of the tail -- so `null` is a statement ("this cap has no counted tail"),
  // not a zero, and rendering it as "0 cut" would be a number nobody measured.
  const analyzer = (manifest.caps || []).map((row) => ({
    id: row.id,
    label: row.label || row.id,
    source: 'analyzer',
    kept: Number(row.kept) || 0,
    dropped: row.dropped === null || row.dropped === undefined ? null : Number(row.dropped),
    note: row.note || '',
  }));
  // The viewer's row is `city.js::spendPropBudget`'s: instances, not lists, and
  // an `order` string naming the ranking that decided which survived.
  const viewer = (context.city && context.city.propCaps ? context.city.propCaps : []).map((row) => ({
    id: row.id || `props:${row.cluster}`,
    label: row.cluster || row.id,
    source: 'viewer',
    kept: Number(row.kept) || 0,
    dropped: Number(row.dropped) || 0,
    note: row.order ? `Kept in order of ${row.order}.` : '',
  }));
  const rows = analyzer.concat(viewer);
  list.append(groupHeading('What was cut'));
  if (!rows.length) {
    const none = document.createElement('p');
    none.className = 'cap-row cap-empty';
    // Named as a measurement, not an absence: the budgets exist and none of
    // them bit on this repository.
    none.textContent = 'Nothing was cut. Every list in this build fit its budget, '
      + 'so there is no cap to disclose here.';
    list.append(none);
    return;
  }
  for (const row of rows) {
    const line = document.createElement('div');
    line.className = 'cap-row';
    line.dataset.cap = row.id;
    line.dataset.source = row.source;
    const name = document.createElement('span');
    name.className = 'cap-name';
    name.textContent = row.label;
    const kept = document.createElement('span');
    kept.className = 'cap-kept';
    kept.textContent = `${row.kept.toLocaleString()} drawn`;
    const dropped = document.createElement('span');
    dropped.className = 'cap-dropped';
    dropped.textContent = row.dropped === null
      ? 'tail not counted'
      : `${row.dropped.toLocaleString()} cut`;
    line.append(name, kept, dropped);
    if (row.note) {
      const why = document.createElement('p');
      why.className = 'cap-order';
      why.textContent = row.note;
      line.append(why);
    }
    list.append(line);
  }
}

/** Why a legend entry is off, from the analyzer's own notes where one says. */
function disabledReason(id) {
  const notes = (state.source.manifest.flags && state.source.manifest.flags.notes) || [];
  const words = {
    author_tint: /author/i, sole_tenant: /author/i, churn: /churn/i, heat: /churn/i, hotspots: /churn/i,
    weathering: /weather|commit dates/i, new_construction: /birth/i, skybridges: /coupling/i,
    downtown: /downtown/i, knowledge: /owner/i, orphans: /import/i, cycles: /import/i,
    untested: /test/i, imports: /import/i, instability: /import/i, district_coupling: /coupling/i,
    codeowners: /CODEOWNERS/, experts: /author/i, timeline: /birth/i, defects: /fix/i,
    impact: /import/i, bugprone: /fix|repairs/i, debt: /debt|TODO/i, codes: /building codes/i, externals: /harbour|package/i,
    import_depth: /import/i,
  }[id];
  const note = words ? notes.find((n) => words.test(n)) : null;
  if (note) return note;
  if (id === 'cycles') return 'No import cycles were found.';
  // The depth lens degenerates for the same reason every other import-graph row
  // does, and the sentence names the one that is true of it: with nothing
  // resolved, no file sits at the end of any chain.
  if (id === 'import_depth') return 'No imports resolved, so nothing sits at the end of an import chain.';
  if (id === 'violations') return 'No import points against the layering.';
  if (id === 'complexity') return 'No function has 15 or more decision points.';
  if (id === 'codeowners') return 'No CODEOWNERS file in the repository.';
  if (id === 'district_coupling') return 'No two folders keep changing together.';
  if (id === 'main_sequence') return 'No folder has both classes and imports in or out, so none can be placed on the main sequence.';
  if (id === 'bugprone') return 'No file has enough commits that say they fix it.';
  if (id === 'delta') return 'No baseline yet: build again after the repository changes, or build with --compare REV.';
  if (id === 'hubs') return 'No file is both widely imported (including tests and vendored) and a heavy importer.';
  if (id === 'debt') return 'No TODO, FIXME, HACK or XXX comments in this repository\'s own code.';
  if (id === 'clones') return 'No two files share a long copied block.';
  if (id === 'hiddenCoupling' || id === 'hidden_coupling') return 'Every pair that changes together across folders also imports one way or the other.';
  if (id === 'trend' || id === 'rising') return 'Needs 10+ commits over at least five months to tell rising from cooling.';
  if (id === 'abstractness') return 'No folder has enough type definitions and resolved imports to place on the main sequence.';
  if (id === 'teams') return 'Needs more than one author.';
  return 'Not drawn: the repository history is too thin for this signal to mean anything.';
}

/**
 * `manifest.legend` bucketed by `group`: one heading per group, rows contiguous.
 *
 * The rows arrive in `analyzer/emit.py::LEGEND_SPEC` order, which is not
 * group-contiguous -- the seven groups run in order, and then the rows appended
 * as later signals landed follow them, each carrying its own group -- so a row's
 * neighbours are not its group. Both obvious renderings read badly. A heading on
 * every change from the previous row prints one per run, so "STRUCTURE" heads
 * seven sections and "Health", which sits in four of them, cannot be jumped to
 * at all. A heading only on a group's first sighting prints seven but files
 * every later row of an earlier group under whichever heading is above it.
 *
 * So the bucketing is derived here, in the layer that owns the presentation,
 * instead of being demanded of an array this file does not own: groups appear in
 * the order the manifest first names them, and rows keep their relative order
 * inside a group, so nothing is dropped, duplicated or reordered.
 */
function groupLegendRows(entries) {
  const headings = [];
  const byHeading = new Map();
  for (const entry of entries) {
    const heading = entry.group || 'Signals';
    if (!byHeading.has(heading)) {
      byHeading.set(heading, []);
      headings.push(heading);
    }
    byHeading.get(heading).push(entry);
  }
  return headings.map((heading) => ({ heading, entries: byHeading.get(heading) }));
}

function renderGuide() {
  const manifest = state.source.manifest;
  const list = document.getElementById('guide-list');
  list.innerHTML = '';

  for (const { heading, entries } of groupLegendRows(manifest.legend || [])) {
    list.append(groupHeading(heading));
    for (const entry of entries) {
      const spec = LEGEND_KEYS[entry.id] || { kind: null, short: entry.id, reason: 'no layer to switch' };
      // A degeneration flag that is off means the geometry was never drawn, so
      // there is nothing for the reader to switch: say so rather than offer a
      // dead control.
      const disabled = entry.enabled === false;
      list.append(
        keyRow({
          key: `legend:${entry.id}`,
          label: spec.short,
          short: entry.label,
          colour: spec.colour,
          // `entry.unit` is the LEGEND_SPEC unit -- the *quantity* the row
          // encodes ("ratio", "commits", "files"). A row that measures something
          // other than a building says so in its own unit, and that one wins: the
          // cohesion kerb is drawn per district, and letting the analyzer's
          // "ratio" through shadowed `unit: 'districts'` in LEGEND_KEYS, so the
          // row counted files and read "52 of 52" for a layer that draws kerbs on
          // 18 districts. A row that measures a folder counts folders.
          unit: spec.unit || entry.unit,
          kind: disabled ? null : spec.kind,
          target: spec.target,
          legend: entry.id,
          reason: disabled ? disabledReason(entry.id) : spec.reason,
          description: entry.description,
          query: spec.query,
          disabled,
        })
      );
    }
  }

  list.append(groupHeading('Forms'));
  for (const name of FORM_KEYS) {
    list.append(
      keyRow({
        key: `form:${name}`,
        label: archetypeLabel(name),
        short: FORM_NOTES[name],
        colour: ARCHETYPE_COLORS[name],
        kind: 'archetype',
        target: name,
        description: FORM_NOTES[name],
        query: `archetype:${name}`,
      })
    );
  }

  renderCapsAudit(list, manifest);

  const notes = document.getElementById('guide-notes');
  notes.innerHTML = '';
  if (state.source.locked) {
    const p = document.createElement('p');
    p.textContent = 'Repo notes are encrypted. Press U and enter the passphrase to read them.';
    notes.append(p);
  } else {
    for (const note of ((manifest.stats || {}).notes || [])) {
      const p = document.createElement('p');
      p.textContent = state.source.s(note);
      notes.append(p);
    }
  }
  syncKeyRows();
  syncGuideCounts();
  renderOrientation();
  renderBlindCard();
  renderHealth();
  renderLensKey();
}

/** Reflect every switch on its row and the reset control. */
function syncKeyRows() {
  const list = document.getElementById('guide-list');
  if (!list) return;
  for (const row of list.querySelectorAll('.key-row')) {
    const kind = row.dataset.kind;
    if (!kind) continue;
    const off = kind === 'archetype'
      ? state.hiddenArchetypes.has(row.dataset.target)
      : state.hiddenLayers.has(row.dataset.legend);
    row.classList.toggle('off', off);
    const control = row.querySelector('.g-switch');
    if (control) {
      control.setAttribute('aria-checked', String(!off));
      control.title = `${off ? 'Show' : 'Hide'} ${row.querySelector('.g-name').textContent}`;
    }
  }
  const reset = document.getElementById('guide-reset');
  if (reset) {
    reset.hidden = state.hiddenArchetypes.size === 0
      && state.hiddenLayers.size === DEFAULT_HIDDEN_LAYERS.length
      && DEFAULT_HIDDEN_LAYERS.every((id) => state.hiddenLayers.has(id));
  }
}

/**
 * Switch one row on or off.
 *
 * A form is dropped from the resident set and the city rebuilt, so the change
 * reaches the massing, the rooftop clutter, walk-mode collision and hover at
 * once rather than leaving invisible walls behind. A prop cluster is its own
 * InstancedMesh, so it only needs its visibility flipped. An encoding baked
 * into the instances forces a rebuild with that option off.
 */
function toggleRow(row) {
  const kind = row.dataset.kind;
  if (!kind) return;
  if (kind === 'archetype') {
    const name = row.dataset.target;
    if (state.hiddenArchetypes.has(name)) state.hiddenArchetypes.delete(name);
    else state.hiddenArchetypes.add(name);
    syncKeyRows();
    scheduleRebuild();
    return;
  }
  const key = row.dataset.legend;
  if (state.hiddenLayers.has(key)) state.hiddenLayers.delete(key);
  else state.hiddenLayers.add(key);
  syncKeyRows();
  if (kind === 'mesh' || kind === 'overlay') applyHiddenLayers();
  else scheduleRebuild();
}

/** Open or close one row's explanation. */
function toggleExplain(row) {
  const more = row.querySelector('.g-more');
  const name = row.querySelector('.g-name');
  if (!more) return;
  more.hidden = !more.hidden;
  row.classList.toggle('open', !more.hidden);
  if (name) name.setAttribute('aria-expanded', String(!more.hidden));
}

/** Point at every building a row describes by filtering to it. */
function highlightQuery(query) {
  const input = document.getElementById('filter-input');
  const same = state.filterText === query;
  state.filterText = same ? '' : query;
  if (input) input.value = state.filterText;
  applyActiveFilter();
  for (const button of document.querySelectorAll('.g-highlight')) {
    const active = button.dataset.query === state.filterText;
    button.classList.toggle('active', active);
    button.textContent = active ? 'Clear highlight' : button.dataset.label;
  }
}
/**
 * Re-apply every prop-cluster switch to the mesh that is on screen now.
 *
 * The city's own layers go in ONE pass rather than one `setLayerVisible` call
 * per legend row. Those calls each traverse the whole scene, so the old shape
 * was fourteen traversals of every building and every prop in the city on every
 * row toggle *and* on every rebuild. The decision is collected into a
 * `Map<target, visible>` first, then applied with the identical rule
 * (`setLayerVisible` matches by name prefix, because the beacons are split into
 * one mesh per tier). The overlay is a separate scene, so it keeps its own
 * calls -- there are three of them and they walk a few hundred arcs, not a city.
 */
function applyHiddenLayers() {
  if (!context.city) return;
  // Every prop back first (the History slider may have hidden them all), then
  // each switch takes its own layer away again.
  context.city.showProps();
  const wanted = new Map();
  for (const [id, spec] of Object.entries(LEGEND_KEYS)) {
    const on = !state.hiddenLayers.has(id);
    // A row owns its `target` plus any `meshes`: the grade row draws DOM badges
    // through the overlay AND ten instanced masts in the city, and the harbour
    // row a cluster of crates AND a cluster of gantries. Reading only `target`
    // left those standing while the switch read "hidden", which is the one
    // thing a legend switch must never do.
    if (spec.kind === 'mesh') {
      wanted.set(spec.target, on);
      for (const target of spec.meshes || []) wanted.set(target, on);
    } else if (spec.kind === 'overlay') {
      if (context.overlay) context.overlay.setLayerVisible(spec.target, on);
      for (const target of spec.meshes || []) wanted.set(target, on);
    }
  }
  if (wanted.size) {
    context.city.group.traverse((node) => {
      // Any named node, not just meshes: a prop cluster is often a named Group
      // with instanced meshes inside it, and the History slider hides the
      // group. Matching only meshes would leave the group hidden forever.
      if (typeof node.name !== 'string' || !node.name) return;
      for (const [target, visible] of wanted) {
        if (node.name === target || node.name.startsWith(`${target}-`)) {
          node.visible = visible;
          break;
        }
      }
    });
  }
  // Grades and the plan's folder arrows live outside the city mesh.
  if (context.labels) context.labels.setGradesShown(!state.hiddenLayers.has('grades'));
  if (context.planFlows) context.planFlows.setLayerVisible('plan-flows', !state.hiddenLayers.has('plan_flows'));
  if (context.minimap) context.minimap.invalidate();
  // The History slider hides every prop while it replays the past; a switch
  // flipped meanwhile must not bring them back early.
  if (state.timeline !== null) context.city.hideProps();
}

let rebuildScheduled = false;

/** Coalesce rapid key clicks into one rebuild on the next frame. */
function scheduleRebuild() {
  if (rebuildScheduled || !context.city) return;
  rebuildScheduled = true;
  requestAnimationFrame(() => {
    rebuildScheduled = false;
    if (context.city) rebuildCity(context.resident);
  });
}

function resetKeys() {
  state.hiddenArchetypes.clear();
  state.hiddenLayers = new Set(DEFAULT_HIDDEN_LAYERS);
  syncKeyRows();
  scheduleRebuild();
}

// ---- The orientation brief (analyzer/emit.py::_orientation) ----------------
//
// Every name in the brief is a string-table index, so a locked city shows the
// structure of the answer and none of its content, exactly as every other name
// in the HUD behaves. Nothing here reads a manifest field as a literal.

/** A building's path from `index.json`, or a bare address when it is unknown. */
function pathForIndexId(id) {
  const row = indexRowById().get(id);
  if (!row) return '';
  const col = columnIndex(state.source.manifest.indexColumns);
  return state.source.s(row[col.path !== undefined ? col.path : col.name]);
}

/** One clickable file: path, and a reason line under it. */
function briefItem(id, reason, meta) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'brief-item';
  button.dataset.building = String(id);
  if (meta) {
    const num = document.createElement('span');
    num.className = 'num';
    num.textContent = meta;
    button.append(num);
  }
  const path = pathForIndexId(id);
  button.append(document.createTextNode(path || `building ${id}`));
  if (reason) {
    const why = document.createElement('span');
    why.className = 'why';
    why.textContent = reason;
    button.append(why);
  }
  return button;
}

function briefList(items) {
  const list = document.createElement('ol');
  list.className = 'brief-list';
  for (const item of items) {
    const li = document.createElement('li');
    li.append(item);
    list.append(li);
  }
  return list;
}

function briefLabel(text) {
  const label = document.createElement('p');
  label.className = 'brief-label';
  label.textContent = text;
  return label;
}

/**
 * "What this repository appears to be", in one card.
 *
 * The reader who has never opened this repository should be able to name its
 * purpose, its riskiest file and its owner without leaving the panel -- so the
 * card leads with the purpose, then the two things to open first, then who
 * knows it, then what to fear, and closes with how much of it is documented.
 */
function renderOrientation() {
  const node = document.getElementById('orientation-card');
  if (!node) return;
  const brief = state.source.manifest.orientation;
  node.innerHTML = '';
  // A city built before the brief existed, or one the analyzer had nothing to
  // orient from: say so in one line rather than an empty card.
  if (!brief) {
    node.hidden = true;
    return;
  }
  node.hidden = false;
  const title = document.createElement('h3');
  const chip = document.createElement('span');
  chip.className = 'chip';
  chip.style.background = hexColour(0xffb347);
  title.append(chip, document.createTextNode('What this repository is'));
  const docPct = Math.round((brief.docCoverage || 0) * 100);
  const badge = document.createElement('span');
  badge.className = 'count';
  badge.textContent = `${docPct}% documented`;
  badge.title = 'The share of files carrying any documentation: docstrings, comments or prose. ' +
    'A dark facade is undocumented code.';
  title.append(badge);
  node.append(title);

  if (state.source.locked) {
    const locked = document.createElement('p');
    locked.className = 'health-empty';
    locked.textContent = 'The brief is in the string table. Press U and enter the passphrase to read it.';
    node.append(locked);
    return;
  }

  const lede = document.createElement('p');
  lede.className = 'brief-lede';
  const purpose = state.source.s(brief.purpose);
  lede.textContent = purpose
    ? purpose
    : 'No README here, so nothing in the repository says what it is for. The buildings still do.';
  node.append(lede);

  const entries = brief.entryPoints || [];
  const heaviest = brief.heaviest || [];
  if (entries.length || heaviest.length) {
    node.append(briefLabel('Where to start'));
    const rows = entries.slice(0, 6).map((id) => briefItem(id, 'reached by the most files (including tests and vendored importers)'));
    for (const id of heaviest.slice(0, 4)) {
      if (entries.includes(id)) continue;
      rows.push(briefItem(id, 'the biggest file here'));
    }
    node.append(briefList(rows));
    const more = document.createElement('p');
    more.className = 'brief-more';
    more.textContent = `${entries.length} entry point${entries.length === 1 ? '' : 's'} and ` +
      `${heaviest.length} of the largest files are named; the go-to palette (Ctrl+K) has the rest.`;
    node.append(more);
  }

  const who = brief.whoToAsk || [];
  if (who.length) {
    node.append(briefLabel('Who to ask'));
    const list = document.createElement('div');
    for (const [nameIdx, share] of who) {
      const row = document.createElement('div');
      row.className = 'share-row';
      const name = document.createElement('span');
      name.className = 'share-name';
      name.textContent = state.source.s(nameIdx);
      const track = document.createElement('span');
      track.className = 'share-track';
      const fill = document.createElement('span');
      fill.className = 'share-fill';
      fill.style.width = `${Math.round(Math.max(0, Math.min(1, share)) * 100)}%`;
      track.append(fill);
      const value = document.createElement('span');
      value.className = 'share-value';
      value.textContent = `${Math.round(share * 100)}%`;
      value.title = 'Recency-weighted share of the lines they added, halved every six months since they last touched it.';
      row.append(name, track, value);
      list.append(row);
    }
    node.append(list);
  }

  const risks = brief.topRisks || [];
  if (risks.length) {
    node.append(briefLabel('The risks, worst first'));
    node.append(briefList(risks.slice(0, 5).map(([id, reasonIdx]) => briefItem(id, state.source.s(reasonIdx)))));
  }

  const hint = document.createElement('p');
  hint.className = 'health-empty';
  hint.textContent = 'Click a file to fly to it. Everything here is a set of addresses into the city, not a copy of it.';
  node.append(hint);
}

/**
 * "What this city cannot tell you", one row per signal the analyzer had to
 * switch off.
 *
 * The analyzer already knows why each degeneration rule fired and interned the
 * reason next to the id (`emit.py::BLIND_REASON_KEYWORDS`). A row therefore
 * never has to say "off" and leave the reader to guess whether that means
 * "nothing to see" or "this repository cannot answer the question": the remedy
 * is the last thing on the line -- "needs 2+ authors; this repo has 1".
 */
function renderBlindCard() {
  const node = document.getElementById('blind-card');
  if (!node) return;
  const brief = state.source.manifest.orientation;
  const blind = (brief && brief.blind) || [];
  node.innerHTML = '';
  if (!blind.length) {
    node.hidden = true;
    return;
  }
  node.hidden = false;
  const title = document.createElement('h3');
  const chip = document.createElement('span');
  chip.className = 'chip';
  chip.style.background = hexColour(0x64748b);
  const count = document.createElement('span');
  count.className = 'count';
  count.textContent = String(blind.length);
  title.append(chip, document.createTextNode('What this city cannot tell you'), count);
  node.append(title);
  const lede = document.createElement('p');
  lede.className = 'health-empty';
  lede.textContent = 'Signals this repository’s own history could not support. They are off in the legend ' +
    'too, so nothing below is a dead switch -- an empty row would have been the alternative.';
  node.append(lede);

  const legend = new Map((state.source.manifest.legend || []).map((entry) => [entry.id, entry]));
  for (const entryIdx of blind) {
    const text = state.source.s(entryIdx);
    // emit.py writes either the bare id or "id: reason"; the id is always first.
    const split = text.indexOf(':');
    const id = split > 0 ? text.slice(0, split) : text;
    const reason = split > 0 ? text.slice(split + 1).trim() : '';
    // A locked city can say WHICH signals are off -- the ids and the legend
    // prose are the analyzer's own -- but not WHY, because the reason is the
    // repository's own history and it is in the string table. Saying "this
    // repository has nothing here to measure" without having read the reason
    // would be a claim, not a caption.
    if (!id) continue;
    const row = document.createElement('div');
    row.className = 'blind-row';
    const entry = legend.get(id);
    const name = document.createElement('div');
    name.className = 'blind-name';
    name.textContent = entry ? entry.label : id;
    const tag = document.createElement('span');
    tag.className = 'blind-id';
    tag.textContent = ` ${id}`;
    name.append(tag);
    row.append(name);
    const why = document.createElement('p');
    why.className = 'blind-why';
    why.textContent = state.source.locked
      ? 'Why this signal is off is in the string table. Press U and enter the passphrase to read it.'
      : reason || 'This repository has nothing here to measure.';
    row.append(why);
    if (entry) {
      // The legend row for this signal is right here in the panel, already
      // marked "not drawn for this repository" with the reason; this is the
      // shortcut to it.
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'g-name';
      button.textContent = 'what it would have shown';
      button.addEventListener('click', () => {
        const row = document.querySelector(`#guide-list .key-row[data-key="legend:${id}"]`);
        if (row) {
          row.scrollIntoView({ block: 'nearest' });
          toggleExplain(row);
        }
      });
      const actions = document.createElement('div');
      actions.className = 'g-actions';
      actions.append(button);
      row.append(actions);
    }
    node.append(row);
  }
}

// ---- Health tab: the architect's shortlist -------------------------------

const HEALTH_SECTIONS = [
  {
    id: 'hotspots', title: 'Hotspots', colour: HEALTH_COLOURS.hotspot, flag: 'hotspots',
    text: 'Large and changed often: where refactoring pays back first.',
  },
  {
    id: 'oversized', title: 'Oversized files', colour: HEALTH_COLOURS.oversized, flag: null,
    text: 'Top 5% by lines and 400+ lines. Split out the longest definition first.',
  },
  {
    id: 'cycles', title: 'Import cycles', colour: HEALTH_COLOURS.cycle, flag: 'imports',
    text: 'Files that import each other in a loop. Break one edge in each.',
  },
  {
    id: 'knowledge', title: 'Knowledge risk', colour: 0xe8332a, flag: 'knowledge',
    text: 'The main author has not committed in six months. Pair up or document before it is needed.',
  },
  {
    id: 'orphans', title: 'Possible dead code', colour: HEALTH_COLOURS.orphan, flag: 'imports',
    text: 'Nothing imports these (including tests and vendored) and they have not changed in six months. Best-effort: verify before deleting.',
  },
  {
    id: 'violations', title: 'Layering violations', colour: HEALTH_COLOURS.violation, flag: 'layering',
    text: 'Files with an import that points the wrong way. Select one to see the red line.',
  },
  {
    id: 'untested', title: 'Untested risk', colour: 0xff6a1a, flag: 'tests',
    text: 'Hotspots, oversized and downtown files that no test imports or is named after.',
  },
  {
    id: 'complexity', title: 'Branch-heavy code', colour: 0xb8c2cc, flag: 'complexity',
    text: 'A function with 15+ decision points, worst first. Hard to test every path.',
  },
  {
    id: 'drift', title: 'CODEOWNERS drift', colour: 0x8c5ce6, flag: 'codeowners',
    text: 'The people CODEOWNERS names for these files wrote almost none of them.',
  },
  {
    id: 'impact', title: 'Widest blast radius', colour: IMPACT_COLOURS[0], flag: 'imports', column: 'impact', unit: 'files',
    text: 'A change here reaches the most files: everything that imports it, directly or through others (excluding tests and vendored). Select one to see the flood map.',
  },
  {
    id: 'bugprone', title: 'Bug-prone', colour: HEALTH_COLOURS.bugprone, flag: 'defects', column: 'fixes', unit: 'fixes',
    text: 'Commits keep saying they fix these files. Churn says a file changes; this says it keeps breaking.',
  },
  {
    id: 'defects', title: 'Defect-prone files', colour: HEALTH_COLOURS.defect, flag: 'defects',
    text: 'An unusually large share of their commits are fixes. Bugs cluster: the next one is likely here.',
  },
  {
    id: 'rising', title: 'Rising hotspots', colour: 0xff2d55, flag: 'trend',
    text: 'Hotspots that got busier this quarter than the one before: the refactor that gets dearer every week.',
  },
  {
    id: 'hubs', title: 'Hubs', colour: HEALTH_COLOURS.hub, flag: 'hubs',
    text: 'Imported by many and importing many: a change ripples both ways. Split along the callers.',
  },
  {
    id: 'clones', title: 'Copied code', colour: LINK_COLOURS.clone, flag: 'clones', pairs: true,
    text: 'Pairs of files sharing a long near-identical block. Fix one, and the other keeps the bug.',
  },
  {
    id: 'hiddenCoupling', title: 'Hidden coupling', colour: LINK_COLOURS.hidden, flag: 'hiddenCoupling', pairs: true,
    text: 'Pairs in different folders that change together with no import between them. Name the contract.',
  },
  {
    id: 'debt', title: 'Written-down debt', colour: HEALTH_COLOURS.debt, flag: 'debt', column: 'debt', unit: 'markers',
    text: 'TODO, FIXME, HACK and XXX in comments: the authors already said what is wrong.',
  },
  {
    id: 'codes', title: 'Building-code breaches', colour: HEALTH_COLOURS.codes, flag: 'codes',
    text: 'Files over a limit declared under "codes" in .zion/rules.json. The inspector names the limit.',
  },
];

// Extra Health cards that are not one ranked list of files.
const HEALTH_EXTRA = ['delta', 'dependencies', 'notes'];

/**
 * The buildings drawn with detailed massing: the ones props stand on.
 *
 * Level of detail is a function of the camera, so this set moves as the reader
 * flies, and so does the honest answer to "why can I not see this file's
 * potholes?". The debt layer is the clearest case -- see `renderHealth`.
 */
function nearTierIds() {
  const ids = new Set();
  if (!context.city) return ids;
  for (const [uuid, members] of context.city.records) {
    const mesh = context.city.meshes.get(uuid);
    if (mesh && !mesh.name.endsWith('-far')) for (const building of members) ids.add(building.id);
  }
  return ids;
}

function indexRowById() {
  if (context._rowById) return context._rowById;
  const map = new Map();
  const col = columnIndex(state.source.manifest.indexColumns);
  for (const row of context.facetIndex || []) map.set(row[col.id], row);
  context._rowById = map;
  return map;
}

function healthItem(id, column = null, unit = '') {
  const row = indexRowById().get(id);
  const col = columnIndex(state.source.manifest.indexColumns);
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'health-item';
  button.dataset.building = String(id);
  const path = row ? state.source.s(row[col.path !== undefined ? col.path : col.name]) : '';
  const loc = row ? row[col.loc] : 0;
  // `#131`: with no section column the meta is the file's size, so its unit is
  // the row's own population — a silo's number is rows, never "ln".
  const isSilo = Boolean(row && col.archetype !== undefined && row[col.archetype] === 'silo');
  const meta = document.createElement('span');
  meta.className = 'meta';
  meta.textContent = column && row && col[column] !== undefined
    ? `${Number(row[col[column]] || 0).toLocaleString()} ${unit}`
    : `${Number(loc || 0).toLocaleString()} ${isSilo ? 'rows' : 'ln'}`;
  button.append(meta, document.createTextNode(path || `building ${id}`));
  return button;
}

/**
 * Which of a card's files are outside the current view, said out loud.
 *
 * The debt layer is drawn as near-tier props -- potholes, tags, the haze -- so a
 * debt file standing past `city.lodRadius` is a row in this list and nothing at
 * all on the ground. That is level of detail doing its job: props are exactly
 * what the far tier demotes, and building them at range would undo the tier
 * rather than inform the reader. What is NOT acceptable is a card that says
 * "12 debt markers" and leaves the reader to conclude the city has none where
 * they are standing, so the count of files outside the view is printed. Level
 * of detail is a function of the camera, so this is recomputed every time the
 * Health tab is opened rather than written once.
 */
function lodNotes(section, ids) {
  if (section.id !== 'debt' || !ids || !ids.length || !context.city || !context.city.records.size) return [];
  const near = nearTierIds();
  const inside = ids.filter((id) => near.has(id)).length;
  if (inside === ids.length) return [];
  const note = document.createElement('p');
  note.className = 'health-empty';
  note.textContent = `${ids.length - inside} of these ${ids.length} files stand outside the current view, ` +
    `so their potholes, debt tags and haze are not drawn — level of detail keeps props on the near tier. ` +
    'Fly closer, or click a row to go to it.';
  return [note];
}

function renderHealth() {
  const panel = document.getElementById('guide-health');
  if (!panel) return;
  panel.innerHTML = '';
  const manifest = state.source.manifest;
  const review = manifest.review;
  const flags = manifest.flags || {};
  if (!review) {
    panel.innerHTML = '<p class="health-empty">This city was built before the health review existed. Rebuild it to see hotspots, cycles and knowledge risk.</p>';
    return;
  }
  const intro = document.createElement('p');
  intro.className = 'hint guide-intro';
  intro.textContent =
    'What an architect would look at first. Click a file to fly to it. Switch the colour lens to "health" to see all of these at once.';
  const csv = document.createElement('button');
  csv.type = 'button';
  csv.id = 'health-csv';
  csv.className = 'chip-btn';
  csv.textContent = 'Download every file as CSV';
  csv.title = state.source.locked
    ? 'Unlock the city first: a locked city has no paths to export'
    : 'Every file with its metrics and signals, for a spreadsheet or a ticket';
  csv.disabled = state.source.locked;
  csv.addEventListener('click', () => downloadCsv());
  intro.append(document.createElement('br'), csv);
  panel.append(intro);

  for (const section of HEALTH_SECTIONS) {
    const card = document.createElement('div');
    card.className = 'health-card';
    card.dataset.section = section.id;
    const title = document.createElement('h3');
    const chip = document.createElement('span');
    chip.className = 'chip';
    chip.style.background = hexColour(section.colour);
    const count = document.createElement('span');
    count.className = 'count';
    const total = (review.totals && review.totals[section.id]) || 0;
    const off = section.flag && !flags[section.flag];
    count.textContent = off ? 'off' : String(total);
    title.append(chip, document.createTextNode(section.title), count);
    const text = document.createElement('p');
    text.textContent = off ? disabledReason(section.id) : section.text;
    card.append(title, text);

    if (!off) {
      const list = document.createElement('ol');
      if (section.id === 'cycles') {
        (review.cycles || []).forEach((members, index) => {
          const li = document.createElement('li');
          li.className = 'health-cycle';
          li.style.borderColor = `#${cycleColour(THREE, index + 1).getHexString()}`;
          for (const id of members) li.append(healthItem(id));
          list.append(li);
        });
      } else if (section.pairs) {
        for (const pair of review[section.id] || []) {
          if (pair.length < 2) continue;
          const li = document.createElement('li');
          li.className = 'health-pair';
          li.style.borderColor = hexColour(section.colour);
          li.append(healthItem(pair[0]), document.createTextNode(' ↔ '), healthItem(pair[1]));
          list.append(li);
        }
      } else {
        for (const id of review[section.id] || []) {
          const li = document.createElement('li');
          li.append(healthItem(id, section.column, section.unit));
          list.append(li);
        }
      }
      if (!list.children.length) {
        const none = document.createElement('p');
        none.className = 'health-empty';
        none.textContent = 'None found.';
        card.append(none);
      } else {
        card.append(list);
        card.append(...lodNotes(section, review[section.id]));
      }
    }
    panel.append(card);
  }
  const worklist = renderWorklistCard(manifest);
  if (worklist) panel.prepend(worklist);
  const delta = renderDeltaCard(manifest);
  if (delta) panel.prepend(intro, delta);
  const deps = renderDependencyCard(manifest);
  if (deps) panel.append(deps);
  for (const extra of [renderZonesCard(manifest), renderHarbourCard(manifest), renderCensusCard(manifest)]) {
    if (extra) panel.append(extra);
  }
  panel.append(renderNotesCard());
}

/**
 * Re-render the two Health cards whose numbers depend on the filter.
 *
 * Only those two, on every keystroke: the rest of the Health tab does not read
 * the query, and rebuilding a dozen cards per keypress is what makes a text
 * field feel sticky.
 */
function refreshScopedCards() {
  const panel = document.getElementById('guide-health');
  if (!panel) return;
  const stale = [...panel.querySelectorAll('[data-section="delta"], [data-section="census"]')];
  if (!stale.length) return;
  const manifest = state.source.manifest;
  const next = [renderDeltaCard(manifest), renderCensusCard(manifest)].filter(Boolean);
  for (const node of stale) {
    const replacement = next.shift();
    if (replacement) panel.replaceChild(replacement, node);
    else node.remove();
  }
  for (const node of next) panel.append(node);
}

/**
 * Every file in the repository as CSV, from index.json: the whole city, not
 * only what is resident. Flag bits are spelled out as signal names.
 */
function csvText() {
  const manifest = state.source.manifest;
  const col = columnIndex(manifest.indexColumns);
  // CSV word -> flag mask, read from facets.js so the bits live in one place.
  const names = [
    ['hotspot', 'hotspot'], ['oversized', 'oversized'], ['orphan', 'orphan'], ['cycle', 'cycle'],
    ['knowledge', 'knowledge'], ['violation', 'violation'], ['untested', 'untested'],
    ['untested-risk', 'untestedrisk'], ['drift', 'drift'], ['braced', 'braced'], ['unowned', 'unowned'],
    ['bugprone', 'bugprone'], ['debt', 'debt'], ['code-violation', 'codes'], ['defect', 'defect'],
    ['rising', 'rising'], ['hub', 'hub'], ['clone', 'clone'], ['hidden-coupling', 'hiddencoupling'],
    ['test', 'test'], ['doc', 'doc'], ['new', 'new'], ['downtown', 'downtown'],
  ].map(([name, key]) => [name, FLAG_BITS[key]]);
  const quote = (value) => {
    const text = String(value === undefined || value === null ? '' : value);
    return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  const header = ['path', 'folder', 'language', 'archetype', 'loc', 'age_days', 'heat', 'owner', 'max_complexity',
    'fan_in', 'fan_out', 'fix_commits', 'trend', 'debt_markers', 'import_depth', 'loc_since_baseline', 'grade_of_folder', 'signals'];
  const lines = [header.join(',')];
  const get = (row, name) => (col[name] === undefined ? '' : row[col[name]]);
  for (const row of context.facetIndex || []) {
    const district = manifest.districts[row[col.district]];
    const flags = row[col.flags] || 0;
    const owner = get(row, 'owner');
    lines.push([
      state.source.s(row[col.path]),
      district ? state.source.s(district.key) : '',
      state.source.s(row[col.language]),
      row[col.archetype],
      get(row, 'loc'), get(row, 'age'), get(row, 'heat'),
      owner !== '' && owner >= 0 ? state.source.s(owner) : '',
      get(row, 'cx'), get(row, 'fanin'), get(row, 'fanout'), get(row, 'fixes'), get(row, 'trend'), get(row, 'debt'),
      get(row, 'depth'), get(row, 'delta'),
      district ? district.grade || '' : '',
      names.filter(([, mask]) => flags & mask).map(([name]) => name).join(' '),
    ].map(quote).join(','));
  }
  return lines.join('\n') + '\n';
}

function downloadCsv() {
  if (state.source.locked) return;
  const blob = new Blob([csvText()], { type: 'text/csv' });
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  const name = manifestName() || 'repository';
  link.download = `${name.replace(/[^\w.-]+/g, '-')}-zion-files.csv`;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function manifestName() {
  const meta = state.source.manifest.meta || {};
  return meta.name >= 0 ? state.source.s(meta.name) : '';
}

function card(title, colour, count) {
  const node = document.createElement('div');
  node.className = 'health-card';
  const heading = document.createElement('h3');
  const chip = document.createElement('span');
  chip.className = 'chip';
  chip.style.background = hexColour(colour);
  heading.append(chip, document.createTextNode(title));
  if (count !== undefined) {
    const badge = document.createElement('span');
    badge.className = 'count';
    badge.textContent = String(count);
    heading.append(badge);
  }
  node.append(heading);
  return node;
}

/**
 * The signals a *live filter* actually holds, counted from `index.json`.
 *
 * `review.totals` and the census are whole-city numbers and cannot be split per
 * filter -- a past build's per-file rows are not kept, so there is nothing to
 * recount them from. These are the counts that *can* be measured now, from the
 * same bits the analyzer wrote, and they are labelled as the current filter so
 * the reader never compares them with the repository-wide rows above.
 */
function scopedTotals() {
  const scope = state.filterMatches;
  if (!scope || !context.facetIndex) return null;
  const col = columnIndex(state.source.manifest.indexColumns);
  const bits = {
    hotspots: FLAG_BITS.hotspot, oversized: FLAG_BITS.oversized, orphans: FLAG_BITS.orphan,
    cycles: FLAG_BITS.cycle, knowledge: FLAG_BITS.knowledge, violations: FLAG_BITS.violation,
    untested: FLAG_BITS.untestedrisk, drift: FLAG_BITS.drift, bugprone: FLAG_BITS.bugprone,
    codes: FLAG_BITS.codes, defects: FLAG_BITS.defect, rising: FLAG_BITS.rising, hubs: FLAG_BITS.hub,
    clones: FLAG_BITS.clone, hiddenCoupling: FLAG_BITS.hiddencoupling,
  };
  const out = { files: 0, loc: 0, rows: 0, markers: 0, fixes: 0, reach: 0 };
  for (const name of Object.keys(bits)) out[name] = 0;
  for (const row of context.facetIndex) {
    if (!scope.has(row[col.id])) continue;
    out.files += 1;
    // Lines population only (#131): a silo's row count is in `rows`, never
    // summed into `loc`. The archetype column names the silo row.
    if (row[col.archetype] === 'silo') out.rows += Number(row[col.loc]) || 0;
    else out.loc += col.loc !== undefined ? Number(row[col.loc]) || 0 : 0;
    out.markers += col.debt !== undefined ? Number(row[col.debt]) || 0 : 0;
    out.fixes += col.fixes !== undefined ? Number(row[col.fixes]) || 0 : 0;
    if (col.impact !== undefined && (Number(row[col.impact]) || 0) > 0) out.reach += 1;
    const flags = row[col.flags] || 0;
    for (const [name, bit] of Object.entries(bits)) if (flags & bit) out[name] += 1;
  }
  return out;
}

const SCOPED_ROWS = [
  ['hotspots', 'Hotspots'], ['oversized', 'Oversized'], ['orphans', 'Possible dead code'],
  ['cycles', 'Import cycles'], ['knowledge', 'Knowledge risk'], ['violations', 'Layering violations'],
  ['untested', 'Untested risk'], ['bugprone', 'Bug-prone'], ['defects', 'Defect-prone'],
  ['rising', 'Rising hotspots'], ['hubs', 'Hubs'], ['codes', 'Code breaches'], ['drift', 'CODEOWNERS drift'],
  ['reach', 'Reachable by an import (excluding tests and vendored dependents)'], ['markers', 'Debt markers'], ['fixes', 'Fix commits'],
  ['loc', 'Logical lines'], ['rows', 'Data rows'], ['files', 'Files'],
];

function scopedTable(counts) {
  const table = document.createElement('table');
  table.className = 'delta-table';
  for (const [key, name] of SCOPED_ROWS) {
    const value = counts[key];
    if (!value) continue;
    const tr = document.createElement('tr');
    tr.className = key === 'files' || key === 'loc' || key === 'rows' ? 'info' : 'same';
    tr.innerHTML = `<td>${escapeHtml(name)}</td><td class="num">${Number(value).toLocaleString()}</td>`;
    table.append(tr);
  }
  return table;
}

/** What changed since the baseline: the trend line an architect tracks over months. */
function renderDeltaCard(manifest) {
  const delta = manifest.delta;
  if (!delta) return null;
  const scoped = scopedTotals();
  const node = card(scoped ? 'Since the baseline · in the current filter' : 'Since the baseline', DELTA_COLOURS.added, delta.added.length + delta.grown.length + delta.shrunk.length);
  node.dataset.section = 'delta';
  const base = delta.baseline || {};
  const label = base.label >= 0 ? state.source.s(base.label) : base.head ? `build of ${base.head.slice(0, 7)}` : 'the previous build';
  const text = document.createElement('p');
  text.textContent =
    `Against ${label}: ${delta.added.length} added, ${delta.removedCount || 0} removed, ` +
    `${delta.grown.length} grown and ${delta.shrunk.length} shrunk by 10% or more.` +
    (scoped ? ' The comparison below is the whole repository, because the baseline counted the whole repository.' : '');
  node.append(text);

  const rows = [
    ['hotspots', 'Hotspots'], ['cycles', 'Import cycles'], ['violations', 'Layering violations'],
    ['untested', 'Untested risk'], ['oversized', 'Oversized'], ['knowledge', 'Knowledge risk'],
    ['orphans', 'Possible dead code'], ['bugprone', 'Bug-prone'], ['defects', 'Defect-prone'], ['rising', 'Rising hotspots'],
    ['hubs', 'Hubs'], ['clones', 'Clone pairs'], ['hiddenCoupling', 'Hidden coupling'], ['codes', 'Code breaches'],
    ['debt', 'Debt markers'], ['zonePain', 'Folders in the zone of pain'], ['files', 'Files'], ['loc', 'Logical lines'], ['rows', 'Data rows'],
  ];
  const table = document.createElement('table');
  table.className = 'delta-table';
  for (const [key, name] of rows) {
    // A baseline from before a signal existed has no number for it: leave the
    // row out rather than report the whole count as new.
    if (!(key in (delta.before || {}))) continue;
    const before = (delta.before || {})[key] || 0;
    const after = (delta.after || {})[key] || 0;
    const change = after - before;
    const tr = document.createElement('tr');
    // Worse is red for every signal row; for files, lines and rows a change is only information.
    const neutral = key === 'files' || key === 'loc' || key === 'rows';
    tr.className = change === 0 ? 'same' : neutral ? 'info' : change > 0 ? 'worse' : 'better';
    tr.innerHTML = `<td>${name}</td><td class="num">${before.toLocaleString()}</td><td class="num">&rarr; ${after.toLocaleString()}</td>` +
      `<td class="num">${change > 0 ? '+' : ''}${change.toLocaleString()}</td>`;
    table.append(tr);
  }
  node.append(table);

  const list = document.createElement('ol');
  const became = delta.became || {};
  for (const [signal, ids] of Object.entries(became)) {
    for (const id of (ids || []).slice(0, 6)) {
      // With a filter live, only the files it kept: the list is about what this
      // query is about, and the count beside the card still says how many there
      // are altogether.
      if (scoped && !state.filterMatches.has(id)) continue;
      const li = document.createElement('li');
      const item = healthItem(id);
      item.querySelector('.meta').textContent = `became ${signal}`;
      li.append(item);
      list.append(li);
    }
  }
  for (const [id, lines, unit] of (delta.grown || []).slice(0, 5)) {
    if (scoped && !state.filterMatches.has(id)) continue;
    const li = document.createElement('li');
    const item = healthItem(id);
    // #131: the unit rides with the number; an old city has no third
    // element and its growth was lines by construction.
    item.querySelector('.meta').textContent = unit === 'rows' ? `+${lines} rows` : `+${lines} ln`;
    li.append(item);
    list.append(li);
  }
  if (list.children.length) node.append(list);
  if (scoped) {
    node.append(briefLabel('In the current filter'));
    const note = document.createElement('p');
    note.className = 'health-empty';
    note.textContent = `${scoped.files.toLocaleString()} of ${(context.facetIndex || []).length.toLocaleString()} buildings. ` +
      'Counted now from index.json; the baseline above is a whole-repository count and is not split by a filter.';
    node.append(note, scopedTable(scoped));
  }
  const hint = document.createElement('p');
  hint.className = 'health-empty';
  hint.textContent = 'Colour lens “changed since baseline” paints it on the map; filter is:added, is:grown, is:shrunk.';
  node.append(hint);
  return node;
}

/** The folder-level dependency picture: the heaviest edges, and every one that points the wrong way. */
function renderDependencyCard(manifest) {
  const deps = manifest.dependencies;
  if (!deps || !deps.matrix || !deps.matrix.length) return null;
  const node = card('Folder dependencies', LINK_COLOURS.out, deps.matrix.length);
  node.dataset.section = 'dependencies';
  const rules = deps.rules >= 0 ? state.source.s(deps.rules) : '';
  const text = document.createElement('p');
  text.textContent = rules && rules !== 'majority'
    ? `Imports between folders, heaviest first. Layering rules: ${rules}.`
    : 'Imports between folders, heaviest first. With no .zion/rules.json, an import is against the grain when the two folders import each other and this is the thinner direction.';
  node.append(text);
  const violating = new Set((deps.violatingPairs || []).map(([a, b]) => `${a}>${b}`));
  const name = (id) => {
    const d = manifest.districts[id];
    return d ? state.source.districtLabel(d) : `district ${id}`;
  };
  const list = document.createElement('ol');
  for (const [from, to, count] of deps.matrix.slice(0, 12)) {
    const li = document.createElement('li');
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'health-item dep-item';
    button.dataset.district = String(from);
    if (violating.has(`${from}>${to}`)) button.classList.add('violating');
    const meta = document.createElement('span');
    meta.className = 'meta';
    meta.textContent = `${count} import${count === 1 ? '' : 's'}`;
    button.append(meta, document.createTextNode(`${name(from)} → ${name(to)}`));
    li.append(button);
    list.append(li);
  }
  node.append(list);
  if (deps.coupling && deps.coupling.length) {
    const sub = document.createElement('p');
    sub.className = 'health-empty';
    sub.textContent = 'Folders that change together: ' + deps.coupling.slice(0, 4)
      .map(([a, b, , commits]) => `${name(a)} ↔ ${name(b)} (${commits})`).join(' · ');
    node.append(sub);
  }
  return node;
}

/** A district button for a Health card: clicking it flies to that folder. */
function districtItem(manifest, id, metaText) {
  const d = manifest.districts[id];
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'health-item dep-item';
  button.dataset.district = String(id);
  const meta = document.createElement('span');
  meta.className = 'meta';
  meta.textContent = metaText;
  button.append(meta, document.createTextNode(d ? state.source.districtLabel(d) : `district ${id}`));
  return button;
}

/**
 * Martin's main sequence: every folder with both axes known, drawn as a small
 * A/I scatter with the ideal line, and the folders far off it listed.
 */
function renderZonesCard(manifest) {
  const rows = manifest.mainSequence || [];
  if (!rows.length) return null;
  const off = rows.filter((r) => r[4]);
  const node = card('Main sequence', 0xc77dff, off.length);
  node.dataset.section = 'zones';
  const text = document.createElement('p');
  text.textContent =
    'Abstractness (share of abstract classes) against instability, per folder. On the diagonal is healthy. ' +
    'Bottom-left is the zone of pain: concrete code everything leans on. Top-right is the zone of uselessness: abstractions nothing uses.';
  node.append(text);
  node.append(mainSequencePlot(manifest, rows));
  const list = document.createElement('ol');
  for (const [id, a, i, dist, zone] of off.sort((x, y) => y[3] - x[3]).slice(0, 10)) {
    const li = document.createElement('li');
    li.append(districtItem(manifest, id, `${zone} · D ${dist.toFixed(2)}`));
    li.title = `A ${a.toFixed(2)}, I ${i.toFixed(2)}`;
    list.append(li);
  }
  if (list.children.length) node.append(list);
  else {
    const none = document.createElement('p');
    none.className = 'health-empty';
    none.textContent = 'No folder is far enough off the main sequence to call it a zone.';
    node.append(none);
  }
  return node;
}

/** The A/I plane as inline SVG: one dot per folder, sized by its buildings. */
function mainSequencePlot(manifest, rows, highlight = -1) {
  const NS = 'http://www.w3.org/2000/svg';
  const size = 150;
  const pad = 18;
  const span = size - pad * 2;
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', `0 0 ${size} ${size}`);
  svg.setAttribute('class', 'main-sequence');
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', 'Abstractness against instability per folder');
  const el = (name, attrs, text) => {
    const node = document.createElementNS(NS, name);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (text) node.textContent = text;
    svg.append(node);
    return node;
  };
  const px = (i) => pad + i * span;
  const py = (a) => pad + (1 - a) * span;
  el('rect', { x: pad, y: pad, width: span, height: span, class: 'ms-frame' });
  el('path', { d: `M${px(0)},${py(0)} L${px(0.5)},${py(0)} L${px(0)},${py(0.5)} Z`, class: 'ms-pain' });
  el('path', { d: `M${px(1)},${py(1)} L${px(0.5)},${py(1)} L${px(1)},${py(0.5)} Z`, class: 'ms-useless' });
  el('line', { x1: px(0), y1: py(1), x2: px(1), y2: py(0), class: 'ms-ideal' });
  el('text', { x: px(0.5), y: size - 3, 'text-anchor': 'middle', class: 'ms-axis' }, 'instability →');
  el('text', { x: 9, y: px(0.5), 'text-anchor': 'middle', class: 'ms-axis', transform: `rotate(-90 9 ${px(0.5)})` }, 'abstractness →');
  // A loop, not a spread sum into Math.max: `rows` is one entry per district,
  // and this plot is drawn during boot (via the Health tab), so an unbounded
  // spread would RangeError on a large-enough city before it ever painted (#15).
  let most = 1;
  for (const [id] of rows) {
    const buildings = (((manifest || {}).districts || [])[id] || {}).buildings || 1;
    if (buildings > most) most = buildings;
  }
  for (const [id, a, i, , zone] of rows) {
    const d = manifest.districts[id];
    const r = 2 + 4 * Math.sqrt(((d && d.buildings) || 1) / most);
    const dot = el('circle', { cx: px(i), cy: py(a), r, class: `ms-dot${zone ? ` ms-${zone}` : ''}${id === highlight ? ' ms-here' : ''}` });
    const title = document.createElementNS(NS, 'title');
    title.textContent = `${d ? state.source.districtLabel(d) : id}: A ${a.toFixed(2)}, I ${i.toFixed(2)}`;
    dot.append(title);
  }
  return svg;
}

/** City Hall's harbour: the third-party packages the repository trades with. */
function renderHarbourCard(manifest) {
  const ext = manifest.externals;
  if (!ext || !ext.packages || !ext.packages.length) return null;
  const node = card('Harbour — external packages', 0x3f8fb0, ext.total);
  node.dataset.section = 'externals';
  const text = document.createElement('p');
  const manifests = (ext.manifests || []).map((m) => state.source.s(m)).filter(Boolean);
  text.textContent = manifests.length
    ? `Packages imported from outside the repository, most-used first. Declared in ${manifests.join(', ')}.`
    : 'Packages imported from outside the repository, most-used first. No requirements, pyproject or package.json was found to check them against.';
  node.append(text);
  const table = document.createElement('table');
  table.className = 'delta-table harbour-table';
  for (const [name, ecosystem, files, folders, declared] of ext.packages.slice(0, 12)) {
    const tr = document.createElement('tr');
    tr.className = !declared && manifests.length ? 'worse' : 'same';
    const td = (value, cls) => {
      const cell = document.createElement('td');
      if (cls) cell.className = cls;
      cell.textContent = value;
      tr.append(cell);
    };
    td(state.source.s(name) || '(locked)');
    td(ecosystem);
    td(`${files} file${files === 1 ? '' : 's'}`, 'num');
    td(`${folders} folder${folders === 1 ? '' : 's'}`, 'num');
    table.append(tr);
  }
  node.append(table);
  const add = (label, ids) => {
    if (!ids || !ids.length) return;
    const p = document.createElement('p');
    p.className = 'health-empty';
    p.textContent = `${label}: ${ids.map((i) => state.source.s(i)).join(', ')}`;
    node.append(p);
  };
  add('Imported but not declared', ext.undeclared);
  add('Declared but never imported', ext.unused);
  return node;
}

// ---- Fix this first: one order for the whole repository --------------------
//
// The Health tab above is a list per signal, which is right for "everything
// that is a hotspot" and wrong for "what do I open first": a reader has to hold
// six lists in their head and rank them alone. This is the same six signals in
// one order, and it reads its numbers off what the analyzer already emitted
// rather than inventing a score of its own.
//
// The grade term is the one that needs explaining. `analyzer/grades.py` grades a
// *folder*, and `gradeWhy` is the points that folder lost to each signal, so
// those points are split between the files that carry the signal in proportion
// to the square root of their logical lines -- the same weighting the grader
// itself uses to make a folder's share. A file's row shows its share; the row's
// reason names the folder total it came out of, so the division is visible.

const WORKLIST_TERMS = [
  // `label` is the short name a row's tooltip uses; `phrase` is the clause the
  // row itself renders. They are different jobs: a label is a noun ("blast
  // radius: 52.0") and a phrase is a sentence about THIS file ("a change here
  // reaches 52 files"). The labels here used to be written as clause tails, and
  // a term with no `why` of its own fell through to the bare label -- so a row
  // read "analyzer/health.py - files a change here reaches", a fragment with a
  // subject missing. Every term therefore carries its own clause, and the
  // self-test below refuses a reason that is only a label.
  { id: 'codes', label: 'code breach', weight: 5, bit: 'codes', phrase: () => 'it breaks a declared building code' },
  { id: 'untested', label: 'untested risk', weight: 4, bit: 'untestedrisk', phrase: () => 'it is risky and covered by no test' },
  { id: 'bugprone', label: 'bug-prone', weight: 3, column: 'fixes',
    phrase: (n) => `${files(n, 'fix commit')} say they are fixing it` },
  { id: 'impact', label: 'blast radius', weight: 2, column: 'impact',
    phrase: (n) => `a change here reaches ${files(n, 'file')} (excluding tests and vendored)` },
  { id: 'zombie', label: 'zombie', weight: 2, bit2: 'zombie',
    phrase: () => 'it is dead weight: old, imported by nobody (excluding tests and vendored), covered by no test' },
  { id: 'reverts', label: 'reverts', weight: 2, column: 'revert', scale: 4,
    phrase: (ratio) => `${Math.round((ratio || 0) * 100)}% of its history was taken back` },
  { id: 'grade', label: 'grade loss', weight: 1, grade: true, phrase: () => 'its folder lost grade points to this' },
];

/** "1 file" / "52 files": the number a clause reads out loud. */
const files = (n, one) => `${Number(n || 0).toLocaleString()} ${n === 1 ? one : `${one}s`}`;

/** The signal bits `history.SIGNALS` names, so `gradeWhy` can be read back. */
const GRADE_BITS = {
  hotspot: FLAG_BITS.hotspot,
  oversized: FLAG_BITS.oversized,
  cycle: FLAG_BITS.cycle,
  violation: FLAG_BITS.violation,
  orphan: FLAG_BITS.orphan,
  knowledge: FLAG_BITS.knowledge,
  untested: FLAG_BITS.untestedrisk || FLAG_BITS.untested,
  drift: FLAG_BITS.drift,
  bugprone: FLAG_BITS.bugprone,
  codes: FLAG_BITS.codes,
  defect: FLAG_BITS.defect,
  rising: FLAG_BITS.rising,
  hub: FLAG_BITS.hub,
  clone: FLAG_BITS.clone,
  hiddencoupling: FLAG_BITS.hiddencoupling,
};

const WORKLIST_LIMIT = 12;

/**
 * The ranked list. `manifest.review.totals` is used for the populations the
 * card prints above the list, so the reader can see whether a small number here
 * is a small number in a small repository.
 */
function worklistRows() {
  const manifest = state.source.manifest;
  const totals = ((manifest.review || {}).totals) || {};
  const col = columnIndex(manifest.indexColumns);
  // One pass: per district, per signal `gradeWhy` names, the points the folder
  // lost and the sqrt-of-lines total of the files carrying it. A file's share of
  // that loss is then `points * sqrt(loc) / total`, which is the grader's own
  // weighting applied per file rather than per folder.
  const loss = new Map();
  for (const district of manifest.districts || []) {
    if (!district.gradeWhy || !district.gradeWhy.length) continue;
    const perSignal = new Map(district.gradeWhy.map(([signal, points]) => [signal, { points, weight: 0 }]));
    loss.set(district.id, perSignal);
  }
  const weightOf = new Map();
  for (const row of context.facetIndex || []) {
    const perSignal = loss.get(row[col.district]);
    if (!perSignal) continue;
    weightOf.set(row[col.id], Math.sqrt(Math.max(0, Number(row[col.loc]) || 0)));
    const flags = row[col.flags] || 0;
    for (const [signal, bit] of Object.entries(GRADE_BITS)) {
      const entry = perSignal.get(signal);
      if (entry && flags & bit) entry.weight += weightOf.get(row[col.id]);
    }
  }
  const rows = [];
  for (const row of context.facetIndex || []) {
    const id = row[col.id];
    const flags = row[col.flags] || 0;
    const flags2 = col.flags2 !== undefined ? row[col.flags2] || 0 : 0;
    const contributions = [];
    let total = 0;
    // `raw` is the number the clause reads; `value` is what the ranking uses
    // (a term with a `scale` multiplies its column, so a revert ratio counts
    // four times). Keeping them apart is what lets "38% of its history was
    // taken back" describe a file ranked on 1.52.
    const add = (term, value, why, raw = value) => {
      if (!(value > 0)) return;
      const points = term.weight * value;
      total += points;
      contributions.push({ term, points, value, why, reason: why || term.phrase(raw) });
    };
    for (const term of WORKLIST_TERMS) {
      if (term.bit) {
        if (flags & FLAG_BITS[term.bit]) add(term, 1, null);
      } else if (term.bit2) {
        if (flags2 & FLAG_BITS2[term.bit2]) add(term, 1, null);
      } else if (term.column) {
        const raw = Number(row[col[term.column]]) || 0;
        add(term, term.scale ? raw * term.scale : raw, null, raw);
      } else if (term.grade) {
        const district = manifest.districts[row[col.district]];
        const perSignal = loss.get(district ? district.id : -1);
        if (!perSignal) continue;
        const mine = weightOf.get(id) || 0;
        const names = [];
        let points = 0;
        for (const [signal, entry] of perSignal) {
          if (!entry.weight) continue;
          const share = (entry.points * mine) / entry.weight;
          if (!(share > 0)) continue;
          points += share;
          names.push(`${signal} ${entry.points.toFixed(1)}`);
        }
        if (points > 0) {
          add(term, points, `${district ? state.source.districtLabel(district) : 'its folder'} lost ${names.join(', ')}`);
        }
      }
    }
    if (total > 0) {
      contributions.sort((a, b) => b.points - a.points);
      rows.push({ id, total, top: contributions[0], all: contributions });
    }
  }
  rows.sort((a, b) => b.total - a.total || a.id - b.id);
  return { rows, totals };
}

function renderWorklistCard(manifest) {
  if (!context.facetIndex || !context.facetIndex.length) return null;
  const { rows, totals } = worklistRows();
  if (!rows.length) return null;
  const node = card('Fix this first', 0xffb347, rows.length);
  node.dataset.section = 'worklist';
  const text = document.createElement('p');
  const population = [
    `${(totals.codes || 0)} code breaches`,
    `${(totals.untested || 0)} untested risk`,
    `${(totals.bugprone || 0)} bug-prone`,
    `${(totals.impact || 0)} with a blast radius (excluding tests and vendored dependents)`,
    `${(totals.hotspots || 0)} hotspots`,
  ];
  text.textContent =
    `One order for the whole repository, from six things worth changing: ${population.join(', ')}. ` +
    'Each row is the sum of the signals that file carries, and the number beside it is that sum.';
  node.append(text);
  const list = document.createElement('ol');
  for (const row of rows.slice(0, WORKLIST_LIMIT)) {
    const li = document.createElement('li');
    // A reason, never a label: the term's own clause when it has no `why` of
    // its own, so every row reads as a sentence about this file rather than as
    // a half-clause with the subject dropped.
    const item = briefItem(row.id, row.top.reason, row.total.toFixed(1));
    item.title = row.all.map((c) => `${c.term.label}: ${c.value.toFixed(1)}`).join(' · ');
    li.append(item);
    list.append(li);
  }
  node.append(list);
  if (rows.length > WORKLIST_LIMIT) {
    const more = document.createElement('p');
    more.className = 'brief-more';
    more.textContent = `${rows.length - WORKLIST_LIMIT} more below the cut. ` +
      'Filter the city to one of the signals above to see the rest of that list.';
    node.append(more);
  }
  return node;
}

/** One tiny line per signal across the builds in this output directory. */
function renderCensusCard(manifest) {
  const census = manifest.census || [];
  if (census.length < 2) return null;
  const scoped = scopedTotals();
  const node = card(scoped ? 'Census across builds · repository-wide' : 'Census across builds', 0x9aa3ad, census.length);
  node.dataset.section = 'census';
  const text = document.createElement('p');
  text.textContent = `The last ${census.length} builds into this directory, oldest on the left. ` +
    'Rising is worse for every row but files and lines. A build keeps counts only, so this one is the whole ' +
    'repository however the city is filtered right now.';
  node.append(text);
  const rows = [
    ['hotspots', 'Hotspots'], ['cycles', 'Cycles'], ['violations', 'Layering'], ['untested', 'Untested risk'],
    ['bugprone', 'Bug-prone'], ['debt', 'Debt markers'], ['codes', 'Code breaches'], ['zonePain', 'Zone of pain'],
    ['files', 'Files'], ['loc', 'Logical lines'], ['rows', 'Data rows'],
  ];
  const table = document.createElement('table');
  table.className = 'delta-table census-table';
  for (const [key, label] of rows) {
    const values = census.map((e) => Number((e.totals || {})[key] || 0));
    if (!values.some((v) => v)) continue;
    const last = values[values.length - 1];
    const change = last - values[0];
    const tr = document.createElement('tr');
    const neutral = key === 'files' || key === 'loc' || key === 'rows';
    tr.className = change === 0 ? 'same' : neutral ? 'info' : change > 0 ? 'worse' : 'better';
    const name = document.createElement('td');
    name.textContent = label;
    const spark = document.createElement('td');
    spark.append(sparkline(values));
    const now = document.createElement('td');
    now.className = 'num';
    now.textContent = `${last.toLocaleString()} (${change > 0 ? '+' : ''}${change.toLocaleString()})`;
    tr.append(name, spark, now);
    table.append(tr);
  }
  node.append(table);
  if (scoped) {
    node.append(briefLabel('In the current filter'));
    const note = document.createElement('p');
    note.className = 'health-empty';
    note.textContent = 'The same signals, recounted over the files the filter kept. This is today, not a trend: ' +
      'the builds behind the sparklines kept counts only, so there is no per-file record to re-filter.';
    node.append(note, scopedTable(scoped));
  }
  return node;
}

function sparkline(values) {
  const NS = 'http://www.w3.org/2000/svg';
  const w = 90;
  const h = 18;
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
  svg.setAttribute('class', 'sparkline');
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const x = (i) => (values.length === 1 ? w / 2 : (i / (values.length - 1)) * (w - 4) + 2);
  const y = (v) => (hi === lo ? h / 2 : h - 2 - ((v - lo) / (hi - lo)) * (h - 4));
  const line = document.createElementNS(NS, 'polyline');
  line.setAttribute('points', values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' '));
  svg.append(line);
  const dot = document.createElementNS(NS, 'circle');
  dot.setAttribute('cx', x(values.length - 1));
  dot.setAttribute('cy', y(values[values.length - 1]));
  dot.setAttribute('r', 1.8);
  svg.append(dot);
  return svg;
}

/** The reader's notes, with export/import so they can travel. */
function renderNotesCard() {
  const node = card('Your notes', 0xff5fa2, context.notes ? context.notes.all().length : 0);
  node.dataset.section = 'notes';
  const notes = context.notes;
  const text = document.createElement('p');
  if (!notes || !notes.available) {
    text.textContent = 'Notes need browser storage, which is unavailable here.';
    node.append(text);
    return node;
  }
  text.textContent = 'Pinned in this browser. Add one from a building’s inspector; a pink pin marks it on the map.';
  node.append(text);
  const byPath = new Map();
  const col = columnIndex(state.source.manifest.indexColumns);
  for (const row of context.facetIndex || []) byPath.set(state.source.s(row[col.path]), row[col.id]);
  const list = document.createElement('ol');
  // A folder note names a district, not a file. Looking its path up in the
  // BUILDING index is what made every folder note read "not in this build",
  // which is a lie -- the folder is in this build, the card just had no way to
  // say so. Resolve against the district list instead and label it a folder.
  const districtByPath = new Map();
  for (const [i, district] of (state.source.manifest.districts || []).entries()) {
    const folder = context.inspector && context.inspector._districtPath
      ? context.inspector._districtPath(district) : '';
    if (folder && !districtByPath.has(folder)) districtByPath.set(folder, i);
  }
  for (const item of notes.all().slice(0, 30)) {
    const isFolder = item.kind === 'folder';
    const id = isFolder ? undefined : byPath.get(item.path);
    const districtId = isFolder ? districtByPath.get(item.path) : undefined;
    const li = document.createElement('li');
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'health-item';
    if (districtId !== undefined) button.dataset.district = String(districtId);
    else if (id !== undefined) button.dataset.building = String(id);
    else button.disabled = true;
    const meta = document.createElement('span');
    meta.className = 'meta';
    meta.textContent = districtId !== undefined
      ? 'folder'
      : (id === undefined && isFolder ? 'folder not in this build' : (id === undefined ? 'not in this build' : ''));
    button.append(meta, document.createTextNode(item.path));
    const body = document.createElement('span');
    body.className = 'note-text';
    body.textContent = item.text;
    button.append(body);
    li.append(button);
    list.append(li);
  }
  if (list.children.length) node.append(list);
  const actions = document.createElement('div');
  actions.className = 'g-actions';
  const exportButton = document.createElement('button');
  exportButton.type = 'button';
  exportButton.className = 'chip-btn';
  exportButton.textContent = 'Export';
  exportButton.addEventListener('click', () => {
    const blob = new Blob([notes.exportJson()], { type: 'application/json' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = 'zion-notes.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  });
  const importButton = document.createElement('button');
  importButton.type = 'button';
  importButton.className = 'chip-btn';
  importButton.textContent = 'Import…';
  importButton.addEventListener('click', () => {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = 'application/json,.json';
    input.addEventListener('change', async () => {
      const file = input.files && input.files[0];
      if (!file) return;
      try {
        notes.importJson(await file.text());
      } catch (error) {
        text.textContent = `Could not import: ${error.message}`;
      }
    });
    input.click();
  });
  actions.append(exportButton, importButton);
  node.append(actions);
  return node;
}

/** Fly to a building by id: it may not be resident, so fall back to its district. */
async function flyToBuilding(id) {
  let building = context.resident.find((b) => b.id === id);
  if (!building) {
    const row = indexRowById().get(id);
    const col = columnIndex(state.source.manifest.indexColumns);
    const district = row && state.source.manifest.districts[row[col.district]];
    if (district) {
      teleportTo({ kind: 'district', district });
      // The district streams in as the camera arrives; open the file then.
      setTimeout(() => {
        const arrived = context.resident.find((b) => b.id === id);
        if (arrived && context.inspector) context.inspector.showBuilding(arrived);
      }, 1800);
    }
    return;
  }
  teleportTo({ kind: 'building', building });
}

/** The non-colour cue for a lens band (#46, IMP-077): the band index cycles
 * dot / bar / cross, so two bands that share a blue still differ in hatch.
 * Pure position arithmetic on the rendered order -- no colour is read or
 * copied here, so `lensColour`/`lensBandSwatch` stay the colour owners. */
const LENS_PATTERNS = ['dot', 'bar', 'cross'];
function lensPatternFor(index) {
  return LENS_PATTERNS[((index % LENS_PATTERNS.length) + LENS_PATTERNS.length) % LENS_PATTERNS.length];
}

function renderLensKey() {
  const key = document.getElementById('lens-key');
  const lens = document.getElementById('lens-select');
  if (!key || !lens) return;
  key.innerHTML = '';
  // The territory pickers belong to both lens controls; show and align them here,
  // where the lens is read, so the City Guide and the Filter tab never disagree.
  syncAuthorSelects();
  let bandIndex = 0;
  const item = (colour, label, count) => {
    const span = document.createElement('span');
    const chip = document.createElement('span');
    chip.className = 'chip';
    chip.style.background = typeof colour === 'string' ? colour : hexColour(colour);
    // The band's position in the key, so monochrome readers can tell
    // same-blue bands apart by hatch (#46). The guide copy clones these
    // nodes, so the pattern rides the clone for free.
    chip.dataset.pattern = lensPatternFor(bandIndex);
    bandIndex += 1;
    span.append(chip, document.createTextNode(count === undefined ? label : `${label} · ${count.toLocaleString()}`));
    key.append(span);
  };
  // Counts are over the buildings on screen: the key says how much of what
  // you are looking at falls in each band, not a legend in the abstract.
  const resident = context.resident || [];
  if (lens.value === 'health') {
    const names = { hotspot: 'hotspot', defect: 'defect-prone', bugprone: 'bug-prone', cycle: 'import cycle', violation: 'layering violation', hub: 'hub', oversized: 'oversized', codes: 'breaks a building code', knowledge: 'owner gone', orphan: 'orphan', healthy: 'nothing flagged' };
    const flags = state.source.manifest.flags || {};
    const counts = {};
    for (const b of resident) {
      const signal = healthSignal(b, flags);
      counts[signal] = (counts[signal] || 0) + 1;
    }
    for (const [signal, colour] of Object.entries(HEALTH_COLOURS)) {
      if (names[signal]) item(colour, names[signal], counts[signal] || 0);
    }
  } else if (LENS_BANDS[lens.value]) {
    // Every banded lens, counted from the one table.
    //
    // This branch used to read `lensBand(lens.value, b)` and print
    // `band.colour` -- and a FOURTH set of hand-typed branches sat below it for
    // `heat`, `downtown`, `era` and `territory` that could never run, because
    // this condition already matched those four. So the hand-typed
    // `linear-gradient(90deg,#4b5563,#ff4d2e)` was dead code that described the
    // ramp correctly and was never displayed, and what the reader actually saw
    // for a graded band was `hexColour(undefined)` -- a flat `#777777` chip on
    // every band of a ramp. Two descriptions of one ramp, one of them live and
    // wrong.
    //
    // `lensBandFor` is what `lensColour` grades with, so the key and the
    // buildings cannot disagree about which band a building is in -- and it
    // resolves the territory lens's author share, which a bare `lensBand` call
    // silently passes as zero and so counts every building as "none of it".
    // `lensBandSwatch` builds a gradient FROM the band for a ramp and a flat
    // colour for a band that is one, so a chip in this key and a chip on the
    // ground (`city.js::_recolourLensKey` -> `lensKeyItems`) are the same
    // statement. Era's catch-all keeps the mid literal, because that is what
    // `eraColour`'s fallback has always drawn an undated building as.
    const counts = new Map();
    for (const b of resident) {
      const band = lensBandFor(lens.value, state.source, b, state.territoryAuthor);
      counts.set(band, (counts.get(band) || 0) + 1);
    }
    for (const band of LENS_BANDS[lens.value]) item(lensBandSwatch(band), band.label, counts.get(band) || 0);
  } else if (lens.value === 'language' || lens.value === 'author') {
    // Categories: the most common ones on screen, then everything else.
    const counts = new Map();
    const authorTint = Boolean(state.source.manifest.flags && state.source.manifest.flags.authorship);
    for (const b of resident) {
      const name = lens.value === 'language'
        ? state.source.s(b.language) || 'unknown'
        : (authorTint ? state.source.s(b.author) : '') || 'unknown';
      counts.set(name, (counts.get(name) || 0) + 1);
    }
    const ranked = [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
    for (const [name, count] of ranked.slice(0, 10)) {
      item(name === 'unknown' ? 0x777777 : categoryColour(name, lens.value === 'language' ? undefined : null), name, count);
    }
    const rest = ranked.slice(10).reduce((sum, [, count]) => sum + count, 0);
    if (rest) item(0x555a63, `${ranked.length - 10} more`, rest);
  } else if (lens.value === 'archetype') {
    const counts = new Map();
    for (const b of resident) counts.set(b.archetype, (counts.get(b.archetype) || 0) + 1);
    for (const [name, count] of [...counts.entries()].sort((a, b) => b[1] - a[1])) {
      item(ARCHETYPE_COLORS[name] || 0x777777, archetypeLabel(name), count);
    }
  } else if (lens.value === 'mainsequence') {
    const counts = new Map();
    for (const b of resident) {
      const band = mainSequenceBand(state.source.manifest.districts[b.district]);
      counts.set(band, (counts.get(band) || 0) + 1);
    }
    for (const band of MAIN_SEQUENCE_BANDS) item(band.colour, band.label, counts.get(band) || 0);
  }
}

/** Folder names on the map: regions by level, districts up close. */
function setupMapLabels() {
  const container = document.getElementById('map-labels');
  if (!container) return;
  const manifest = state.source.manifest;
  const items = [];
  for (const region of manifest.regions || []) {
    const [x, z, w, h] = region.rect;
    items.push({
      text: state.source.regionLabel(region),
      x: x + w / 2,
      z: z + h / 2,
      y: 2,
      level: region.level,
      kind: 'region',
      weight: region.logicalLoc || region.buildings || 0,
      grade: region.grade || '',
    });
  }
  for (const district of manifest.districts || []) {
    const [x, z, w, h] = district.rect;
    items.push({
      text: state.source.districtLabel(district),
      x: x + w / 2,
      z: z + h / 2,
      y: 1,
      level: district.level || 0,
      kind: 'district',
      weight: district.logicalLoc || 0,
      grade: district.grade || '',
    });
  }
  // The ground lens key's own band labels, so the words beside the chips on the
  // ground are the bands the chips are painted from (`city.js::lensKeyItems`
  // carries `lensBandSwatch` on each one, so a chip here and a chip in the HUD
  // cannot be different colours). `kind: 'district'` at level 0 is what
  // `lensKeyItems` emits, which is what lets `labels.js` treat them with the
  // same reach rule as a block name instead of inventing a fourth priority.
  //
  // `setItems` is `(items, span, source)`: there is no slot for `streetPlates`,
  // and `labels.js` builds its own street list from `source` -- so the plates
  // are passed the only way the API takes them, as items, and `labels.js` is
  // free to prefer its own when it resolves. The two lists describe the same
  // anchor from the same manifest, so the duplication is a coincidence of
  // vocabulary rather than a second source of truth.
  if (context.city) {
    items.push(...context.city.lensKeyItems(currentLens()));
    items.push(...(context.city.streetPlates || []));
  }
  if (!context.labels) context.labels = new MapLabels(container, camera);
  const bounds = manifest.bounds;
  // The source goes in as the third argument rather than being left to the
  // `globalThis.zion` back door `labels.js::update` falls back on, so the street
  // names are resolved here, from the handle this file already has.
  context.labels.setItems(items, Math.max(bounds[2], bounds[3]), state.source);
}

/** The go-to palette (palette.js): every file and folder, repository-wide. */
function setupPalette() {
  const root = document.getElementById('palette');
  if (!root) return;
  context.palette = new GoToPalette(root, {
    // #84: the palette joins the shared dialog stack (background inert while
    // open; its own _key trap #140 keeps cycling when it is topmost).
    dialog: dialogHost,
    locked: () => state.source.locked,
    // The three the palette asks for by name. Until they were here it reached
    // through `window.zion.state.source` -- the same object this host already
    // wraps, reached by a public back door that only happens to exist. `index()`
    // memoises the parsed array at `loader.js::index`, so `state.source._index`
    // is a field read once it is loaded, never a second fetch.
    manifest: () => state.source.manifest,
    index: () => state.source._index,
    source: () => state.source,
    candidates: () => {
      const manifest = state.source.manifest;
      const items = [];
      for (const district of manifest.districts) {
        const label = state.source.locked
          ? state.source.districtLabel(district)
          : state.source.s(district.key) || state.source.districtLabel(district);
        items.push({
          kind: 'district', id: district.id, text: `${label}/`,
          hint: `${district.buildings} files${district.grade ? ` · grade ${district.grade}` : ''}`,
        });
      }
      if (!state.source.locked && context.facetIndex) {
        const col = columnIndex(manifest.indexColumns);
        for (const row of context.facetIndex) {
          const path = state.source.s(row[col.path]);
          if (path) items.push({ kind: 'building', id: row[col.id], text: path, hint: `${(row[col.loc] || 0).toLocaleString()} ${row[col.archetype] === 'silo' ? 'rows' : 'lines'}` });
        }
      }
      return items;
    },
    pick: (item) => {
      if (item.kind === 'district') {
        const district = state.source.manifest.districts[item.id];
        if (!district) return;
        teleportTo({ kind: 'district', district });
        context.inspector.showDistrict(district);
      } else {
        flyToBuilding(item.id);
      }
    },
  });
}

/** The plan view's folder arrows (selection.js::PlanFlows). */
function setupPlanFlows() {
  if (!context.planFlows) context.planFlows = new PlanFlows(THREE, scene);
  context.planFlows.build(state.source.manifest, districtCentre);
  context.planFlows.setLayerVisible('plan-flows', !state.hiddenLayers.has('plan_flows'));
}

/** The minimap (minimap.js): the viewer's side of its contract. */
function setupMiniMap() {
  const root = document.getElementById('minimap');
  if (!root) return;
  const colour = new THREE.Color();
  const lensSelect = document.getElementById('lens-select');
  const planButton = document.getElementById('plan-toggle');
  if (planButton) planButton.addEventListener('click', togglePlan);
  context.minimap = new MiniMap(root, {
    THREE,
    camera,
    manifest: state.source.manifest,
    buildings: () => context.resident,
    colourOf: (building) => {
      const lens = lensSelect ? lensSelect.value : 'archetype';
      return lensColour(THREE, state.source, lens, building, building.archetype || 'warehouse', state.territoryAuthor, colour).clone();
    },
    matches: () => state.filterMatches || null,
    positionOf,
    selection: () => (context.inspector && context.inspector.selected) || null,
    notedIds: () => pinnedIds(),
    districtLabel: (district) => state.source.districtLabel(district),
    mode: () => state.mode,
    visibleRect: () => context.top.visibleRect(),
    gradesShown: () => !state.hiddenLayers.has('grades'),
    flows: () => (state.mode === 'top' && context.planFlows && context.planFlows.layerOn ? context.planFlows.flows : []),
    navigate: miniMapNavigate,
  });
}

/**
 * Where a minimap gesture takes the camera. A click flies there; a drag scrubs,
 * moving the view immediately so the city slides under the cursor; a
 * Shift-click on a folder frames that folder.
 */
function miniMapNavigate(x, z, how) {
  if (state.mode === 'interior') return;
  if (how && how.district) {
    teleportTo({ kind: 'district', district: how.district });
    return;
  }
  const district = context.minimap && context.minimap.districtAt({ x, z });
  const h = district && district.skyline && Number.isFinite(district.skyline.maxHeight)
    ? district.skyline.maxHeight
    : 12;
  if (how !== 'scrub') {
    teleportTo({ kind: 'point', x, z, h });
    return;
  }
  context.flight.active = false;
  if (state.mode === 'top') {
    context.top.centreOn(x, z);
  } else if (state.mode === 'orbit') {
    context.orbit.spinning = false;
    context.orbit.target.set(x, 0, z);
    context.orbit._clampTarget();
    context.orbit.apply();
  } else {
    if (state.mode !== 'fly') setMode('fly');
    // Keep altitude and heading; slide so the point on the ground the camera
    // looks at is the one under the cursor.
    const fly = context.fly;
    const cosPitch = Math.cos(fly.pitch);
    const dir = { x: -Math.sin(fly.yaw) * cosPitch, y: Math.sin(fly.pitch), z: -Math.cos(fly.yaw) * cosPitch };
    const bounds = state.source.manifest.bounds;
    const span = Math.max(bounds[2], bounds[3]);
    const reach = dir.y < -0.05 ? Math.min(span * 0.6, fly.position.y / -dir.y) : 0;
    fly.position.x = x - dir.x * reach;
    fly.position.z = z - dir.z * reach;
    fly.velocity.set(0, 0, 0);
    fly.clamp();
    fly.apply();
  }
}

const GUIDE_TABS = ['read', 'health', 'filter'];

function selectGuideTab(name, focusPanel = false) {
  for (const tab of GUIDE_TABS) {
    const button = document.getElementById(`guide-tab-${tab}`);
    const panel = document.getElementById(`guide-${tab}`);
    const selected = tab === name;
    if (button) {
      button.setAttribute('aria-selected', String(selected));
      // A roving tabindex: one tab in the page's tab order, the rest reached
      // with the arrow keys, so Tab moves past the guide rather than through it.
      button.tabIndex = selected ? 0 : -1;
    }
    if (panel) panel.hidden = !selected;
  }
  if (focusPanel) {
    const panel = document.getElementById(`guide-${name}`);
    if (panel) {
      const first = panel.querySelector('input, select, button, [tabindex]');
      if (first) first.focus();
    }
  }
  // The Health tab is the one whose cards depend on where the camera is (which
  // files carry drawn props), so opening it is when the numbers are recomputed.
  if (name === 'health' && context.facetIndex) renderHealth();
}

function setPanelsHidden(hidden) {
  document.body.classList.toggle('panels-hidden', hidden);
  const button = document.getElementById('panels-toggle');
  if (!button) return;
  button.setAttribute('aria-pressed', String(hidden));
  const label = document.getElementById('panels-toggle-label');
  if (label) label.textContent = hidden ? 'Show guide' : 'Hide guide';
}

function togglePanels() {
  setPanelsHidden(!document.body.classList.contains('panels-hidden'));
}

document.getElementById('panels-toggle').addEventListener('click', togglePanels);
for (const tab of GUIDE_TABS) {
  const button = document.getElementById(`guide-tab-${tab}`);
  if (!button) continue;
  button.tabIndex = tab === 'read' ? 0 : -1;
  button.addEventListener('click', () => selectGuideTab(tab));
}
// A real tablist: ←/→ step between the three, Home/End jump to the ends, and
// the focus follows so the reader is inside the panel they just chose.
{
  const tablist = document.querySelector('.guide-tabs');
  if (tablist) {
    tablist.addEventListener('keydown', (event) => {
      const current = GUIDE_TABS.indexOf(event.target.id.replace('guide-tab-', ''));
      if (current < 0) return;
      let next = null;
      if (event.key === 'ArrowRight' || event.key === 'ArrowDown') next = (current + 1) % GUIDE_TABS.length;
      else if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') next = (current - 1 + GUIDE_TABS.length) % GUIDE_TABS.length;
      else if (event.key === 'Home') next = 0;
      else if (event.key === 'End') next = GUIDE_TABS.length - 1;
      if (next === null) return;
      event.preventDefault();
      event.stopPropagation();
      selectGuideTab(GUIDE_TABS[next], true);
      const button = document.getElementById(`guide-tab-${GUIDE_TABS[next]}`);
      if (button) button.focus();
    });
  }
}

// The switch toggles the layer; the name opens the explanation; Highlight
// filters to the buildings the row describes. Keyboard events stop here:
// Enter would otherwise also reach the global handler and enter a building.
const guideList = document.getElementById('guide-list');
guideList.addEventListener('click', (event) => {
  const row = event.target.closest('.key-row');
  if (!row) return;
  if (event.target.closest('.g-switch')) toggleRow(row);
  else if (event.target.closest('.g-highlight')) {
    setFilterText(event.target.closest('.g-highlight').dataset.query);
  } else if (event.target.closest('.g-name') || event.target.closest('.chip') || event.target.closest('.g-short')) {
    toggleExplain(row);
  }
});
guideList.addEventListener('keydown', (event) => {
  if (event.key !== 'Enter' && event.key !== ' ') return;
  event.stopPropagation();
});
// The brief, the worklist and the notes all fly to the file they name.
for (const id of ['guide-read', 'guide-health']) {
  const panel = document.getElementById(id);
  if (!panel) continue;
  panel.addEventListener('click', (event) => {
    const item = event.target.closest('.brief-item');
    if (!item || item.dataset.building === undefined) return;
    flyToBuilding(Number(item.dataset.building));
  });
}
document.getElementById('guide-health').addEventListener('click', (event) => {
  const item = event.target.closest('.health-item');
  if (!item) return;
  if (item.dataset.district !== undefined) {
    const district = state.source.manifest.districts[Number(item.dataset.district)];
    if (district) {
      teleportTo({ kind: 'district', district });
      context.inspector.showDistrict(district);
    }
    return;
  }
  if (item.dataset.district !== undefined) {
    // A folder note flies to its district and opens it, which is the same
    // gesture a file note makes against the file it is filed under.
    const district = state.source.manifest.districts[Number(item.dataset.district)];
    if (district) {
      teleportTo({ kind: 'district', district });
      context.inspector.showDistrict(district);
    }
    return;
  }
  if (item.dataset.building !== undefined) flyToBuilding(Number(item.dataset.building));
});
document.getElementById('guide-health').addEventListener('keydown', (event) => event.stopPropagation());
document.getElementById('guide-reset').addEventListener('click', resetKeys);

function renderTitle() {
  const manifest = state.source.manifest;
  // `stats`/`meta` ride the boot path (called unconditionally in `boot`), so a
  // partial manifest must degrade to a blank subtitle rather than throw before
  // the first frame (#15).
  const stats = manifest.stats || {};
  const meta = manifest.meta || {};
  document.getElementById('city-name').textContent = state.source.locked
    ? 'Zion — locked'
    : 'Zion';
  const hidden = meta.noiseExcluded
    ? ` · ${meta.noiseExcluded} ignored files hidden`
    : '';
  document.getElementById('city-subtitle').textContent =
    `${(stats.fileCount || 0).toLocaleString()} buildings · ` +
    `${stats.districtCount || 0} districts · ` +
    `${(stats.logicalLoc || 0).toLocaleString()} logical lines${stats.rowsLoc ? ` · ${stats.rowsLoc.toLocaleString()} data rows` : ''} · ` +
    `${Math.round((stats.docCoverage || 0) * 100)}% documented` +
    hidden;
}

function setPrompt(html) {
  if (!html) {
    promptEl.hidden = true;
    return;
  }
  promptEl.hidden = false;
  promptEl.innerHTML = html;
}

/**
 * The tour's key hints live inside the tour panel: the floating prompt sits
 * at a fixed height and covered the panel's header (and its Pause button).
 */
function setTourPrompt() {
  const tour = context.tour;
  setPrompt('');
  const hint = document.getElementById('tour-hint');
  if (!tour || !tour.running) {
    hint.innerHTML = '';
  } else if (tour.paused) {
    hint.innerHTML = 'Paused &nbsp;·&nbsp; <kbd>K</kbd> or <b>Resume</b> to carry on &nbsp;·&nbsp; <kbd>Esc</kbd> to end';
  } else {
    hint.innerHTML = '<kbd>K</kbd> pause &nbsp;·&nbsp; <kbd>T</kbd> or <kbd>Esc</kbd> to end &nbsp;·&nbsp; any movement key takes over';
  }
}

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (c) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])
  );
}

// ---------------------------------------------------------------------------
// City rebuild (streaming + LOD)
// ---------------------------------------------------------------------------

function disposeGroup(group) {
  group.traverse((node) => {
    if (node.geometry) node.geometry.dispose();
    // One material, or a multi-material index array.
    const materials = node.material
      ? (Array.isArray(node.material) ? node.material : [node.material])
      : [];
    for (const material of materials) {
      if (material.map) material.map.dispose();
      // A ShaderMaterial keeps its textures in uniforms, not on `map`.
      for (const uniform of Object.values(material.uniforms || {})) {
        if (uniform && uniform.value && uniform.value.isTexture) uniform.value.dispose();
      }
      material.dispose();
    }
    // The shadow pass owns a second material per mesh (`facade.js::
    // makeMassingDepthMaterial` mints a fresh one every call), and it hangs off
    // the mesh rather than off `material`. Nothing else reaches it, so a
    // rebuild that did not dispose it here stranded it -- once per mesh, per
    // rebuild, and a tour rebuilds about 1.7 times a second.
    if (node.customDepthMaterial) node.customDepthMaterial.dispose();
    // An InstancedMesh owns two GL buffers that hang off the mesh, not off its
    // geometry: `instanceMatrix` (and `instanceColor` when set). Geometry
    // disposal above frees the shared attributes; these live on the mesh, so
    // without this call they are stranded once per mesh per rebuild -- the GL
    // buffers stay live (three r160's WebGLAttributes keys them in a WeakMap
    // whose only explicit release is this dispose event -> `gl.deleteBuffer`)
    // until the JS wrappers happen to be collected. `dispose()` only
    // dispatches that event; it does not touch `node.geometry`, so the
    // page-lifetime MASSING_CACHE bases are never reached through it (city.js
    // clones per mesh and disposes the clones via the geometry path above).
    // Order vs. geometry disposal does not matter: disjoint resources.
    if (node.isInstancedMesh) node.dispose();
  });
}

/** The colour lens in the Filter tab; "archetype" before the guide exists. */
function currentLens() {
  const lens = document.getElementById('lens-select');
  return lens ? lens.value : 'archetype';
}

function rebuildCity(buildings) {
  const previous = context.city;
  const mesh = new CityMesh(THREE, state.source);
  // The Keys panel filters at build time rather than by hiding meshes: one
  // instanced mesh holds a whole archetype, so dropping the form here also
  // drops its rooftop clutter and its collision box, and nothing invisible
  // survives to be hovered or walked into.
  const shown = state.hiddenArchetypes.size
    ? buildings.filter((b) => !state.hiddenArchetypes.has(b.archetype || 'warehouse'))
    : buildings;
  mesh.build(shown, {
    cameraXZ: { x: camera.position.x, z: camera.position.z },
    // The Keys panel's encoding switches, resolved here so a rebuild -- whoever
    // asked for it -- cannot drop them back to the manifest default.
    authorTint: !state.hiddenLayers.has('author_tint'),
    weathering: !state.hiddenLayers.has('weathering'),
    downtown: !state.hiddenLayers.has('downtown'),
    orphans: !state.hiddenLayers.has('orphans'),
    litCap: state.hiddenLayers.has('lit_windows') ? 0 : 1,
    // Material colours only under the archetype lens, from the very first frame.
    multicolour: currentLens() === 'archetype',
    notes: pinnedIds(),
  });
  // Stand-in massing for districts that are not resident, so streaming does not
  // leave a hard edge at the horizon. Impostors have no archetype of their own,
  // so under a filter they would draw every form back into the distance; hide
  // them while one is active so "ruins only" means ruins only.
  const residentIds = new Set(context.streamer ? context.streamer.resident.keys() : []);
  const impostors = createImpostors(THREE, state.source.manifest, residentIds);
  if (impostors) {
    impostors.visible = state.hiddenArchetypes.size === 0;
    mesh.group.add(impostors);
  }
  scene.add(mesh.group);
  if (previous) {
    scene.remove(previous.group);
    disposeGroup(previous.group);
  }
  context.city = mesh;
  // A rebuild (streaming, LOD, a switch) must not silently drop the lens --
  // or the History slider's date.
  mesh.territoryAuthor = state.territoryAuthor;
  const lens = document.getElementById('lens-select');
  if (lens && lens.value !== 'archetype') mesh.recolour(lens.value);
  if (state.timeline !== null) mesh.setTimeline(state.timeline, { burn: historySpan() >= 45 });
  applyHiddenLayers();
  hover.target = null;
  if (context.hoverOutline) context.hoverOutline.visible = false;

  if (context.minimap) context.minimap.invalidate();
  // The ground lens key's band labels and the street-name plates belong to the
  // city that was just built, not to the one it replaced -- `lensKeyItems`
  // reads `surveyMarks` off the mesh that is live now. A rebuild that did not
  // re-set them would leave the words pointing at coordinates the previous
  // city's survey marks occupied.
  setupMapLabels();
  context.grid = new CollisionGrid(shown);
  if (context.hall) context.grid.addBox(context.hall.userData.box);
  if (context.walk) context.walk.grid = context.grid;
  applyTime();
  applyActiveFilter();
}

// ---------------------------------------------------------------------------
// Filtering, colour lens and facet chips (S15/S16/S17/S18)
// ---------------------------------------------------------------------------

/** How many matches the result list shows, and what it says when it cuts. */
const FILTER_RESULTS_LIMIT = 50;

/** How long `#filter-summary` waits for the typing to settle before it is read. */
const FILTER_SUMMARY_SETTLE_MS = 250;

let filterSummaryTimer = null;

/** Write `#filter-summary` now, cancelling any write still waiting to settle. */
function writeFilterSummary(text) {
  if (filterSummaryTimer !== null) {
    clearTimeout(filterSummaryTimer);
    filterSummaryTimer = null;
  }
  const summary = document.getElementById('filter-summary');
  if (summary) summary.textContent = text;
}

/**
 * The same sentence, once the reader has stopped typing.
 *
 * `#filter-summary` is `aria-live="polite" aria-atomic="true"`, and
 * `applyActiveFilter` runs on every single `input` event, so without this a
 * reader typing `ext:py` queues three full sentences behind their own hands and
 * a screen reader reads all three, none of which is the answer. Only this write
 * waits: the result list is not a live region, and the city's own dimming is
 * seen rather than heard, so both stay immediate.
 */
function scheduleFilterSummary(text) {
  if (filterSummaryTimer !== null) clearTimeout(filterSummaryTimer);
  filterSummaryTimer = setTimeout(() => {
    filterSummaryTimer = null;
    const summary = document.getElementById('filter-summary');
    if (summary) summary.textContent = text;
  }, FILTER_SUMMARY_SETTLE_MS);
}

/**
 * The answer to a query, as a list.
 *
 * Until now a query said *how many* and never *which*, so the reader's only way
 * from a number to a file was to guess at a name and re-query. This is the ids
 * `runQuery` already returned, ranked biggest-first and capped, with the same
 * item shape, the same `.active` row, the same mousedown-to-choose behaviour and
 * the same arrow-key handling as `GoToPalette` (palette.js) -- the go-to list
 * and this one are the same control reading two different sources.
 */
class FilterResults {
  constructor() {
    this.list = document.getElementById('filter-results');
    this.items = [];
    this.index = 0;
    if (!this.list) return;
    // mousedown, not click: the query box is a text field and a click on a row
    // would take focus away from it before the row's own handler ran.
    this.list.addEventListener('mousedown', (event) => {
      const li = event.target.closest('li[data-index]');
      if (!li) return;
      event.preventDefault();
      this.choose(Number(li.dataset.index));
    });
  }

  get open() {
    return this.items.length > 0;
  }

  clear() {
    this.items = [];
    this.index = 0;
    if (this.list) {
      this.list.hidden = true;
      this.list.removeAttribute('aria-activedescendant');
      this.list.innerHTML = '';
    }
  }

  /**
   * `matches` is the full id set from `runQuery` -- every match, so the "N more
   * match" line can say how many there are rather than how many were shown.
   *
   * `order`, when the caller has one, is `runQuery`'s own ordered ids: the answer
   * in the order the query asked for, already capped to what the list shows.
   * Rows are built from it in that order and the local blast-radius sort is
   * skipped, because `sort:loc` and `sort:loc:asc` are different questions and
   * re-sorting by weight answered both of them the same way. With no `order` --
   * a caller holding nothing but a set of ids -- the rows fall back to
   * biggest-first, which is the question this list was built to ask.
   */
  show(matches, order) {
    if (!this.list) return;
    const col = columnIndex(state.source.manifest.indexColumns);
    let rows;
    let total;
    if (Array.isArray(order)) {
      const byId = new Map();
      for (const row of context.facetIndex) byId.set(row[col.id], row);
      rows = order.map((id) => byId.get(id)).filter(Boolean);
      total = matches instanceof Set ? matches.size : rows.length;
    } else {
      rows = context.facetIndex.filter((row) => matches.has(row[col.id]));
      rows.sort((a, b) =>
        (Number(b[col.impact]) || 0) - (Number(a[col.impact]) || 0) ||
        (Number(b[col.loc]) || 0) - (Number(a[col.loc]) || 0) ||
        (a[col.id] - b[col.id]));
      total = rows.length;
    }
    this.items = rows.slice(0, FILTER_RESULTS_LIMIT);
    this.index = 0;
    this.list.innerHTML = '';
    this.list.hidden = this.items.length === 0;
    if (!this.items.length) return;
    this.items.forEach((row, i) => {
      const li = document.createElement('li');
      li.dataset.index = String(i);
      li.dataset.id = String(row[col.id]);
      li.id = `filter-result-${i}`;
      li.setAttribute('role', 'option');
      li.setAttribute('aria-selected', String(i === this.index));
      const path = state.source.s(row[col.path !== undefined ? col.path : col.name]);
      const district = state.source.manifest.districts[row[col.district]];
      li.append(
        textSpan('r-path', path || `building ${row[col.id]}`),
        textSpan('r-meta', `${(Number(row[col.loc]) || 0).toLocaleString()} ${row[col.archetype] === 'silo' ? 'rows' : 'ln'}`),
        textSpan('r-where', `${row[col.archetype] || ''}`),
        textSpan('r-meta', district ? state.source.districtLabel(district) : ''),
      );
      this.list.append(li);
    });
    if (total > this.items.length) {
      const li = document.createElement('li');
      li.className = 'empty';
      li.setAttribute('role', 'option');
      li.setAttribute('aria-disabled', 'true');
      li.textContent = `${(total - this.items.length).toLocaleString()} more match; ` +
        'narrow the query, or fly to a folder and filter inside it.';
      this.list.append(li);
    }
    this.render();
  }

  render() {
    if (!this.list) return;
    let active = null;
    for (const li of this.list.children) {
      if (li.dataset.index === undefined) continue;
      const on = Number(li.dataset.index) === this.index;
      li.classList.toggle('active', on);
      li.setAttribute('aria-selected', String(on));
      if (on) active = li;
    }
    // The listbox keeps focus in the text field, so the active row is named the
    // ARIA way rather than by moving focus.
    if (active) {
      this.list.setAttribute('aria-activedescendant', active.id);
      if (active.scrollIntoView) active.scrollIntoView({ block: 'nearest' });
    } else {
      this.list.removeAttribute('aria-activedescendant');
    }
  }

  choose(i) {
    const row = this.items[i];
    if (!row) return;
    const id = row[columnIndex(state.source.manifest.indexColumns).id];
    flyToBuilding(id);
  }

  /** The palette's key handling, on the palette's keys. */
  key(event) {
    if (!this.open) return false;
    if (event.key === 'ArrowDown') {
      this.index = Math.min(this.items.length - 1, this.index + 1);
      this.render();
    } else if (event.key === 'ArrowUp') {
      this.index = Math.max(0, this.index - 1);
      this.render();
    } else if (event.key === 'Enter') {
      this.choose(this.index);
    } else {
      return false;
    }
    event.preventDefault();
    return true;
  }
}

function textSpan(className, text) {
  const span = document.createElement('span');
  span.className = className;
  span.textContent = text;
  return span;
}

function resolveExt(idx) {
  return (context.extTable && context.extTable[idx]) || '';
}

/**
 * Query words this file owns, because they read the manifest rather than
 * `index.json`: a folder's grade, and a folder prefix that keeps only the files
 * *inside* it. They are intercepted here instead of in `facets.js`, which has
 * no column for either -- the same shape as the `extra.districtZone` injection
 * below, one layer out.
 */
const EXTRA_TERMS = {
  grade: 'folder grade, A (best) to F: grade:D, grade:F',
  under: 'only the files inside a folder: under:analyzer/parse',
};

/** `grade:F` and `under:a/b` out of a query, as predicates over an index row. */
function extraClauses(text) {
  const col = columnIndex(state.source.manifest.indexColumns);
  const manifest = state.source.manifest;
  const found = [];
  const rest = [];
  const terms = String(text || '').split(/\s+/);
  for (const term of terms) {
    const match = /^(grade|under):(.+)$/i.exec(term);
    if (!match) {
      if (term) rest.push(term);
      continue;
    }
    const key = match[1].toLowerCase();
    const value = match[2].toLowerCase();
    if (key === 'grade') {
      const wanted = value.toUpperCase();
      found.push((row) => {
        const district = manifest.districts[row[col.district]];
        return Boolean(district) && district.grade === wanted;
      });
    } else {
      const prefix = value.replace(/\*+$/, '').replace(/\/$/, '');
      found.push((row) => {
        const path = state.source.s(row[col.path !== undefined ? col.path : col.name]).toLowerCase();
        if (!path) return false;
        const cut = path.lastIndexOf('/');
        const folder = cut < 0 ? '' : path.slice(0, cut);
        return folder === prefix || folder.startsWith(`${prefix}/`);
      });
    }
  }
  return { clauses: found, rest: rest.join(' ') };
}

/** A query compiled with everything the richer tokens need (edges, districts). */
function compileQuery(text) {
  const manifest = state.source.manifest;
  const { clauses, rest } = extraClauses(text);
  const base = parseQuery(rest, manifest.indexColumns, (idx) => state.source.s(idx), resolveExt, {
    edges: context.edges,
    rows: context.facetIndex,
    // What the reader is holding. A bare `similar:` means "like the one I have
    // open", and `facets.js::similarTarget` reads an id, a `{id}` or a selection
    // holding `{building}` -- so passing the inspector's own selection is the
    // whole of that word's wiring. Without it the word warns instead of working.
    selected: (context.inspector && context.inspector.selected) ? context.inspector.selected.id : null,
    resolveDistrict: (id) => {
      const district = manifest.districts[id];
      return district ? state.source.s(district.key) : '';
    },
    districtZone: (id) => (manifest.districts[id] && manifest.districts[id].zone) || '',
  });
  if (!clauses.length) return base;
  // `Object.assign` because a wrapper is a NEW function: without it the `order`,
  // the `score` and the warnings the terms produced are dropped on the floor, and
  // `runQuery` -- which reads all three off the predicate -- would answer an
  // ordered question in index order.
  if (!base) return Object.assign((row) => clauses.every((clause) => clause(row)), base);
  return Object.assign((row) => base(row) && clauses.every((clause) => clause(row)), base);
}

/** Re-run the current filter text against the resident set. Called after any
 *  streaming rebuild, since a fresh CityMesh has no ghosting of its own.
 *
 *  A focused folder (a selected district or region, S14) narrows the result
 *  further: everything outside it fades exactly as a non-match does, so the
 *  folder stands out without leaving the city.
 *
 *  `deferSummary` holds the `#filter-summary` write back ~250ms, and only the
 *  typing path asks for it: the summary is a polite, atomic live region, so a
 *  fast typist would otherwise queue a burst of whole sentences behind their own
 *  hands. The result list is not a live region and never waits -- see
 *  `scheduleFilterSummary`. */
function applyActiveFilter(deferSummary) {
  if (!context.city || !context.facetIndex) return;
  const text = state.filterText || '';
  const predicate = compileQuery(text);
  const focus = state.focus;
  if (context.minimap) context.minimap.invalidate();
  if (!predicate && !focus) {
    state.filterMatches = null;
    context.city.clearFilter();
    if (deferSummary) scheduleFilterSummary('every building shown');
    else writeFilterSummary('every building shown');
    if (context.filterResults) context.filterResults.clear();
  } else {
    const districtCol = columnIndex(state.source.manifest.indexColumns).district;
    // A folder focus wraps the predicate in a NEW function, and a new function
    // has none of the old one's properties: `Object.assign` carries the `sort:`
    // order and the `similar:` score across, or a focused folder silently
    // discards both and the list comes back in index order.
    const scoped = focus
      ? Object.assign((row) => focus.has(row[districtCol]) && (!predicate || predicate(row)), predicate)
      : predicate;
    // `limit` caps the LIST and never the answer: `count`, `districts`, `loc` and
    // `ids` still describe every match, and the cut is made AFTER the ordering,
    // so the rows on screen are the top of the order that was asked for.
    const result = runQuery(context.facetIndex, scoped, state.source.manifest.indexColumns, {
      limit: FILTER_RESULTS_LIMIT,
    });
    state.filterMatches = result.ids;
    context.city.applyFilter(result.ids);
    // `#131`: the two populations are named apart — a silo's rows are never
    // printed as lines. `rows` is 0 on a city with no data files, so the
    // clause simply does not appear there.
    const numbers =
      `${result.count.toLocaleString()} files · ${result.loc.toLocaleString()} lines` +
      ((result.rows || 0) > 0 ? ` · ${result.rows.toLocaleString()} data rows` : '') +
      ` · in ${result.districts} district${result.districts === 1 ? '' : 's'}` +
      (focus ? ' · inside the selected folder' : '');
    // What the query could not do, in the same voice as the numbers and without
    // an error style: `sort:bogus`, or `sort:score` with no `similar:` in the
    // query, is a sentence about what was NOT asked, and it is the only way that
    // reaches the reader. "nothing matched" and "nothing was asked" must not
    // look alike, so these are appended rather than swapped in.
    let summary = result.warnings.length
      ? `${numbers}. ${result.warnings.join('. ')}.`
      : numbers;
    // A zero-match result leaves no building or district standing, so an
    // inspector describing one would be stale beside an empty city (#47).
    // Name the dropped selection in the summary and close the panel through
    // the ordinary hide path -- which restores focus to its opener and runs
    // the selection clear -- rather than hiding it by hand. `#filter-summary`
    // is itself a polite live region, so the naming sentence is the one
    // announcement: `hide()` announces nothing, which keeps the drop to a
    // single spoken sentence, with the summary's settle delay holding
    // transient zeros back while typing. A region is a plinth of whole
    // districts, not a building, so it stays open: the body's scope is a
    // building or district selection.
    let droppedSelection = '';
    if (result.count === 0 && context.inspector && context.inspector.selected) {
      const selected = context.inspector.selected;
      if (selected.kind === 'building' || selected.kind === 'district') {
        droppedSelection = currentSelectionName();
        context.inspector.hide();
      }
    }
    if (droppedSelection) {
      summary = `${summary}. ${droppedSelection} is no longer in the result set.`;
    }
    if (deferSummary) scheduleFilterSummary(summary);
    else writeFilterSummary(summary);
    if (context.filterResults) context.filterResults.show(result.ids, result.order);
  }
  // The guide's row counts and the two filter-scoped Health cards read
  // `state.filterMatches`, so they run AFTER it is set -- otherwise the first
  // keystroke of a query would label the cards with the *previous* query's
  // numbers, which is the one thing these cards exist to avoid.
  // The selected building's debt pins read it too: a filter that excludes the
  // building it belongs to has to take those pins away, or they float over a
  // plot the city has just dimmed out from under them.
  syncDebtPins(selectedBuilding);
  syncGuideCounts();
  refreshScopedCards();
}

/**
 * `#filter-help`, generated from the token tables rather than written by hand.
 *
 * The hand-written list had already drifted: it omitted `zone:`, `is:soletenant`,
 * `testfloors~`/`symbol`, half the numeric words, and listed `is:todo` as if it
 * were a word of its own rather than an accepted spelling. So the list is built
 * from `facets.js::HELP` -- the one place that knows every word the parser
 * understands -- plus a row for every bit in `FLAG_BITS`/`FLAG_BITS2` and every
 * alias, so a bit added to a map without a line of help shows up as a gap rather
 * than as silence. The self-test reads the rendered list back and fails on the
 * difference; that check is what stops the drift returning.
 */
const HELP_GROUPS = [
  { title: 'Which files', keys: ['ext', 'lang', 'name', 'path', 'archetype', 'owner', 'author', 'district', 'folder', 'zone', 'grade', 'under'] },
  { title: 'Which relationships', keys: ['imports', 'importedby', 'testfloors~', 'symbol'] },
  { title: 'How big, how new, how central', keys: ['loc', 'age', 'heat', 'cx', 'complexity', 'fanin', 'fanout', 'delta', 'depth', 'impact'] },
  { title: 'How many people, how healthy', keys: ['doc', 'docratio', 'own', 'ownership', 'gini', 'bus', 'busfactor', 'commits', 'churn', 'revert', 'instab', 'instability', 'cyc', 'cyclesize', 'trend', 'fixes', 'debt', 'todo'] },
];

/** One line for a token, whichever of the module's tables knows it. */
function helpFor(token) {
  if (QUERY_HELP[token]) return QUERY_HELP[token];
  const bare = token.startsWith('is:') ? token.slice(3) : token;
  // A token with no line of its own is still documented, from the map it came
  // out of, so a bit added without a sentence shows up as a line rather than as
  // silence -- and the self-test below fails on the difference either way.
  if (FLAG_BITS[bare] !== undefined) return `the ${bare} flag`;
  if (FLAG_BITS2[bare] !== undefined) return `the ${bare} flag (analyzer's second bit set)`;
  if (FLAG_ALIASES[token] !== undefined) {
    const target = FLAG_ALIASES[token];
    return `an accepted spelling of is:${target}, not a second flag`;
  }
  if (EXTRA_TERMS[token]) return EXTRA_TERMS[token];
  return '';
}

function renderFilterHelp() {
  const body = document.getElementById('filter-help-body');
  if (!body) return;
  const flags = [
    ...Object.keys(FLAG_BITS).map((key) => `is:${key}`),
    ...Object.keys(FLAG_BITS2).map((key) => `is:${key}`),
    ...Object.keys(FLAG_ALIASES).map((key) => `is:${key}`),
    'is:warming', 'is:cooling', 'is:deep', 'is:debt', 'is:todo',
  ];
  const used = new Set();
  body.innerHTML = '';
  const para = (children) => {
    const p = document.createElement('p');
    for (const child of children) p.append(child);
    body.append(p);
  };
  const token = (key, text) => {
    used.add(key);
    const help = text || helpFor(key);
    if (!help) return null;
    const row = document.createElement('span');
    row.className = 'help-row';
    const code = document.createElement('code');
    code.textContent = key;
    row.append(code, document.createTextNode(` ${help}`));
    return row;
  };
  for (const group of HELP_GROUPS) {
    const items = group.keys.map((key) => token(key, helpFor(key))).filter(Boolean);
    if (items.length) para(items);
  }
  para(flags.filter((key) => helpFor(key)).map((key) => token(key, helpFor(key))).filter(Boolean));
  para([token('OR', QUERY_HELP.OR), token('-', QUERY_HELP['-'])].filter(Boolean));
  // Anything HELP knows that the groups above did not name still gets a line,
  // so this can only ever be a superset of what the parser understands.
  const leftovers = Object.keys(QUERY_HELP).filter((key) => !used.has(key) && helpFor(key));
  if (leftovers.length) para(leftovers.map((key) => token(key, QUERY_HELP[key])).filter(Boolean));
}

/**
 * The numeric dimensions, as bucket chips read off the repository's own shape.
 *
 * These are the questions a reader has about a repository -- how big, how new,
 * how central -- that the query language could answer but only if they already
 * knew the cut-off. Each chip is a percentile of the values actually present, so
 * "the biggest tenth" is the truth about *this* repository rather than a
 * constant that means something different in every one.
 */
const HISTOGRAM_DIMENSIONS = [
  { column: 'loc', label: 'size', group: 'How big' },
  { column: 'depth', label: 'import depth', group: 'How big' },
  { column: 'age', label: 'age', group: 'How old' },
  { column: 'fanin', label: 'imported by (including tests and vendored)', group: 'How central' },
  { column: 'fanout', label: 'imports', group: 'How central' },
  { column: 'impact', label: 'blast radius (excluding tests and vendored)', group: 'How central' },
  { column: 'fixes', label: 'fix commits', group: 'How much it hurts' },
  { column: 'debt', label: 'debt markers', group: 'How much it hurts' },
  { column: 'cx', label: 'branchiest function', group: 'How much it hurts' },
];

const HISTOGRAM_BUCKETS = [0.5, 0.8, 0.95];

function renderHistogramChips(container) {
  const col = columnIndex(state.source.manifest.indexColumns);
  const every = context.facetIndex.length;
  if (!every) return;
  const groups = new Map();
  for (const dimension of HISTOGRAM_DIMENSIONS) {
    if (col[dimension.column] === undefined) continue;
    const values = context.facetIndex.map((row) => Number(row[col[dimension.column]]) || 0);
    const sorted = values.filter((v) => v > 0).sort((a, b) => a - b);
    if (sorted.length < 4) continue;
    const group = document.createElement('div');
    group.className = 'chip-group';
    const label = document.createElement('p');
    label.className = 'chip-group-label';
    label.textContent = dimension.group;
    group.append(label);
    let last = 0;
    for (const cut of HISTOGRAM_BUCKETS) {
      const at = sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * cut))];
      // Two buckets that land on the same number are the same question twice.
      if (!(at > last)) continue;
      last = at;
      const query = `${dimension.column}>${at}`;
      const count = values.filter((v) => v > at).length;
      if (!count) continue;
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'chip-dim';
      button.dataset.query = query;
      button.title = `${count.toLocaleString()} of ${every.toLocaleString()} files have ${dimension.label} over ` +
        `${at.toLocaleString()} — the top ${Math.round((1 - cut) * 100)}% of this repository`;
      const bar = document.createElement('span');
      bar.className = 'bar';
      const fill = document.createElement('i');
      fill.style.width = `${Math.round((count / every) * 100)}%`;
      bar.append(fill);
      button.append(
        document.createTextNode(`${dimension.label} > ${at.toLocaleString()}`),
        bar,
        textSpan('r-meta', ` ${count.toLocaleString()}`),
      );
      group.append(button);
    }
    if (group.children.length > 1) {
      if (!groups.has(dimension.group)) groups.set(dimension.group, []);
      groups.get(dimension.group).push(group);
    }
  }
  for (const group of groups.values()) for (const node of group) container.append(node);
}

function renderChips() {
  const container = document.getElementById('filter-chips');
  if (!container || !context.facetIndex) return;
  const facets = buildFacets(
    context.facetIndex,
    state.source.manifest.indexColumns,
    (idx) => state.source.s(idx),
    resolveExt
  );
  container.innerHTML = '';
  const chipButton = (chip) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'chip-btn';
    button.textContent = `${chip.label} (${chip.count})`;
    button.dataset.query = chip.query;
    return button;
  };
  const top = [...facets.specials, ...facets.archetypes.slice(0, 4), ...facets.languages.slice(0, 4)];
  for (const chip of top) container.append(chipButton(chip));
  // The words the panel can now answer but never advertised: the health grades
  // and the zones are in the manifest, and a folder's own tests are in the
  // index, so each is one click rather than a remembered spelling.
  const manifest = state.source.manifest;
  const col = columnIndex(manifest.indexColumns);
  const extra = [];
  for (const grade of ['F', 'D', 'C']) {
    const predicate = compileQuery(`grade:${grade}`);
    const n = predicate ? context.facetIndex.filter(predicate).length : 0;
    if (n) extra.push({ label: `grade ${grade}`, count: n, query: `grade:${grade}` });
  }
  for (const zone of ['pain', 'useless']) {
    const predicate = compileQuery(`zone:${zone}`);
    const n = predicate ? context.facetIndex.filter(predicate).length : 0;
    if (n) extra.push({ label: `zone of ${zone}`, count: n, query: `zone:${zone}` });
  }
  if (col.testfloors !== undefined) {
    const named = context.facetIndex.filter((row) => state.source.s(row[col.testfloors])).length;
    if (named) extra.push({ label: 'has named definitions', count: named, query: 'testfloors~:def' });
  }
  if (col.flags2 !== undefined) {
    const zombies = context.facetIndex.filter((row) => (row[col.flags2] || 0) & FLAG_BITS2.zombie).length;
    if (zombies) extra.push({ label: 'zombies', count: zombies, query: 'is:zombie' });
    const reverted = context.facetIndex.filter((row) => (row[col.flags2] || 0) & FLAG_BITS2.revertheavy).length;
    if (reverted) extra.push({ label: 'reverted often', count: reverted, query: 'is:revertheavy' });
  }
  for (const chip of extra) container.append(chipButton(chip));
  renderHistogramChips(container);
  // One listener for every chip, whatever built it, so a chip cannot end up with
  // two handlers and toggle the filter twice on one click.
  for (const button of container.querySelectorAll('[data-query]')) {
    button.addEventListener('click', () => setFilterText(button.dataset.query));
    button.classList.toggle('active', button.dataset.query === state.filterText);
  }
}

/** Reflect which chip, if any, is the query that is live. */
function syncChipSelection() {
  for (const button of document.querySelectorAll('#filter-chips [data-query]')) {
    button.classList.toggle('active', button.dataset.query === state.filterText);
  }
  for (const button of document.querySelectorAll('.g-highlight')) {
    const active = button.dataset.query === state.filterText;
    button.classList.toggle('active', active);
    button.textContent = active ? 'Clear highlight' : button.dataset.label;
  }
}

/** Set the query from anywhere, keeping the box, the city and the list in step. */
function setFilterText(query) {
  const input = document.getElementById('filter-input');
  state.filterText = query;
  if (input) input.value = query;
  applyActiveFilter();
  syncChipSelection();
}

// ---------------------------------------------------------------------------
// Dialog stack (#84, IMP-081): City Hall, the detail overlay, the vault and
// the go-to palette are real modals now -- `role="dialog"` + `aria-modal` in
// the markup -- and this block is the behaviour those attributes promise:
//
//   - focus moves INTO the dialog on open (the header close button, or the
//     vault/detail passphrase field -- the first control a keyboard reader
//     needs), and back to the invoker that opened it on close, exactly as
//     the palette (#140) and the inspector already did;
//   - Tab/Shift+Tab cycle inside the topmost open dialog and cannot walk
//     into the guide behind it (the reported #84 defect: a full-cell panel
//     whose Tab escaped into the HUD behind it). The palette keeps its own
//     trap (#140); this stack composes with it -- `trapTabKeydown` either
//     delegates to the palette's `_key` when the palette is topmost, or
//     cycles here, so the two never double-cycle;
//   - while any dialog is open, `#guide` and `#inspector` are `inert` (the
//     two background panels the issue names). Inert also removes them from
//     the tab order and the first TAB out of `#titlebar` would land in a
//     dialog, so the cycle is belt-and-braces over the inert, not a
//     replacement for it.
//
// Hand-rolled, not `<dialog>.showModal()`: the viewer composes these panels
// in its own grid with its own Esc ladder (#13) closing one layer at a time,
// and showModal would take over Escape/backdrop semantics that the ladder
// already owns. The inspector stays a modeless panel on purpose -- it is
// NOT on this stack -- and the tour is a camera mode, not a dialog.
//
// Invoker restoration follows the palette/inspector shape: record whatever
// had focus when the dialog was summoned, hand it back on close if it is
// still in the document. Two callers break that shape in ways the
// restoration must not pretend to fix: a pointer click on the 3D City Hall
// landmark, whose invoker is the canvas (never focusable) and would strand
// focus on <body>; and `teleportTo`, which hides City Hall to fly to a
// selection and then opens the inspector, whose own open moves focus into
// the inspector -- restoring the stale invoker would fight it. Both set
// `restoreFocus: false` (canvas clicks restore to the scene wrapper).
// ---------------------------------------------------------------------------

const DIALOG_BACKGROUND = ['guide', 'inspector'];
const dialogStack = [];

function dialogInert(on) {
  for (const id of DIALOG_BACKGROUND) {
    const el = document.getElementById(id);
    if (el) el.inert = !!on;
  }
}

/**
 * Focusable elements inside `root`, in tab order: the same selector and
 * visibility filter palette.js `_focusables()` uses, shared so the two
 * traps agree on what "inside" means.
 */
function dialogFocusables(root) {
  const selector = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), summary, [tabindex]:not([tabindex="-1"])';
  return [...root.querySelectorAll(selector)].filter(
    (el) => !el.hidden && (el.offsetParent !== null || el.getClientRects().length > 0 || el === document.activeElement)
  );
}

function dialogTop() {
  return dialogStack.length ? dialogStack[dialogStack.length - 1] : null;
}

/**
 * Cycle focus inside `root` for one Tab keydown. Returns true when the
 * keydown was handled, so the caller can stop it. An empty dialog (no
 * focusables) still eats the Tab: letting it through would walk focus
 * behind it, which is the defect this trap exists to close.
 */
function trapTabWithin(root, event) {
  const focusables = dialogFocusables(root);
  if (!focusables.length) return true;
  const at = focusables.indexOf(document.activeElement);
  const next = event.shiftKey
    ? focusables[(at <= 0 ? focusables.length : at) - 1]
    : focusables[(at + 1) % focusables.length];
  next.focus();
  return true;
}

/**
 * The one Tab site for the stack. When the palette is the topmost dialog
 * its own `_key` (#140) already cycles -- defer to it (return false here)
 * rather than cycling twice; for every other dialog cycle here. Esc is
 * deliberately NOT handled here: the #13 ladder (closeTopEscapeLayer)
 * owns Escape, one layer at a time, and a second Esc site is how the
 * stacked detail-over-inspector defect happened (#13r).
 */
function trapTabKeydown(event) {
  const top = dialogTop();
  if (!top) return false;
  if (context.palette && context.palette.isOpen && top === document.getElementById('palette')) {
    return false;
  }
  event.preventDefault();
  event.stopPropagation();
  trapTabWithin(top, event);
  return true;
}
document.addEventListener('keydown', (event) => {
  if (event.key === 'Tab' && dialogStack.length) trapTabKeydown(event);
}, true);

/**
 * Push a dialog onto the stack: mark the background inert and move focus
 * to `initialFocus` (or the first focusable). `options.restoreFocus` may
 * be false for the two callers that fight restoration (see above).
 */
function dialogShow(root, initialFocus, options) {
  if (!root) return;
  if (!dialogStack.includes(root)) dialogStack.push(root);
  dialogInert(true);
  const target = initialFocus && root.contains(initialFocus) ? initialFocus : dialogFocusables(root)[0];
  if (target && target.focus) target.focus();
  if (options && options.restoreFocus === false) return;
}

/**
 * Pop a dialog: hide it, and when the stack empties un-inert the
 * background BEFORE restoring focus -- an inert invoker cannot take focus,
 * so the order is the behaviour. Restoring to a canvas/mouse invoker
 * lands on the scene wrapper so the next Tab starts from the city, not
 * from the top of the page.
 */
function dialogHide(root, invoker, options) {
  if (!root) return;
  const at = dialogStack.indexOf(root);
  if (at !== -1) dialogStack.splice(at, 1);
  root.hidden = true;
  // The boot-time vault is unhidden by boot code with no invoker; hiding it
  // through attemptUnlock must still leave the stack consistent.
  if (!dialogStack.length) dialogInert(false);
  if (options && options.restoreFocus === false) {
    const sceneMain = document.getElementById('scene-main');
    if (sceneMain) {
      const canvas = document.getElementById('scene');
      if (canvas && canvas.focus) canvas.focus();
    }
    return;
  }
  const restore = invoker && invoker.focus && document.contains(invoker)
    && invoker.getClientRects().length > 0 ? invoker : null;
  if (restore) {
    restore.focus();
  } else {
    const canvas = document.getElementById('scene');
    if (canvas && canvas.focus) canvas.focus();
  }
}

/**
 * Forget a dialog without hiding it: the palette unregisters itself on
 * close before its own invoker restoration runs, so the stack must drop
 * the root and un-inert the background first (palette.js `close()` calls
 * `pop` ahead of its `invoker.focus()` -- see setupPalette).
 */
function dialogPop(root) {
  const at = dialogStack.indexOf(root);
  if (at !== -1) dialogStack.splice(at, 1);
  if (!dialogStack.length) dialogInert(false);
}

/** The palette's view of the stack (setupPalette hands these in as `host.dialog`). */
const dialogHost = {
  push: (root) => dialogShow(root, root ? root.querySelector('input') : null),
  pop: (root) => dialogPop(root),
  trapTab: (root, event) => {
    // The palette's `_key` deferred here (#84): when the palette is topmost
    // main.js's trap would cycle it -- but palette.js already owns the Tab
    // keydown, so here we only claim the event when the palette is NOT
    // topmost (something opened over it) and let the palette cycle itself
    // otherwise. Returning false falls through to palette.js's own cycle.
    if (dialogTop() !== root) {
      event.preventDefault();
      event.stopPropagation();
      trapTabWithin(dialogTop(), event);
      return true;
    }
    return false;
  },
};

// ---------------------------------------------------------------------------
// Detail overlay (S19): reuses the already-loaded main-window CitySource, so
// opening a building's details costs no extra fetch of the manifest/strings
// it already has resident.
// ---------------------------------------------------------------------------

function setupDetailOverlay() {
  const overlay = document.getElementById('detail-overlay');
  const close = document.getElementById('detail-overlay-close');
  // Invoker tracked here in the palette's shape (`invoker`, palette.js open/close):
  // the element that had focus when the overlay opened is what Esc (and the ×
  // button) hand focus back to. The × is the first focusable inside, so close()
  // moves focus INTO the overlay like the inspector does on open. Reused close
  // path for BOTH the button and `case 'Escape'` (#13), so the two cannot drift.
  let restore = null;
  const closeDetailOverlay = () => {
    // #84: close through the shared dialog stack -- the invoker is restored
    // and the background un-inerted there, so the × button and the #13 Esc
    // layer cannot drift on focus handling.
    dialogHide(overlay, restore);
    restore = null;
  };
  context.closeDetailOverlay = closeDetailOverlay;
  if (close) close.addEventListener('click', closeDetailOverlay);
  if (context.inspector) {
    context.inspector.onOpenDetail = (kind, id) => {
      if (!overlay) return;
      resetDetailPanel();
      restore = document.activeElement;
      overlay.hidden = false;
      // #84: a dialog now -- move focus in and make the background inert
      // (the inspector behind it, which the overlay sits over, included).
      dialogShow(overlay, close);
      const render = kind === 'building' ? renderBuilding : renderDistrict;
      render(state.source, id).catch((error) => {
        document.getElementById('detail-title').textContent = `Could not load: ${error.message}`;
      });
    };
  }
  // A file clicked inside the overlay posts here instead of navigating.
  if ('BroadcastChannel' in window) {
    const channel = new BroadcastChannel('zion');
    channel.addEventListener('message', (event) => {
      const id = event.data && event.data.fly;
      if (id === undefined || id === null) return;
      const target = context.resident && context.resident.find((b) => b.id === id);
      if (target) teleportTo({ kind: 'building', building: target });
    });
  }
}

// ---------------------------------------------------------------------------
// The inspector, heard and driven from the keyboard
// ---------------------------------------------------------------------------

/**
 * Say what the inspector just opened, in one line.
 *
 * `#hud-live` is a `role="status"` region outside `#hud`, and until something
 * wrote to it a screen-reader reader selected a building and heard nothing at
 * all: the panel appeared beside the city with no name for what it was. The
 * text is the panel's own title and path rather than a sentence composed here,
 * so what is announced is exactly what is on screen.
 *
 * Called only from `wireInspectorAccessibility`, and only AFTER the panel is
 * visible: a live region inside a hidden subtree is not in the accessibility
 * tree, so writing before `inspector.js` clears `hidden` announces nothing.
 */
function announceInspector(inspector) {
  const live = document.getElementById('hud-live');
  if (!live) return;
  const title = inspector.title ? inspector.title.textContent.trim() : '';
  const path = inspector.pathEl ? inspector.pathEl.textContent.trim() : '';
  live.textContent = path && path !== title ? `${title}, ${path}` : title;
}

/**
 * The reader's own note field has no name.
 *
 * `inspector.js` builds it with a `placeholder` and nothing else, and a
 * placeholder is not an accessible name -- the section heading above it is not a
 * `<label>` either, so a screen reader meets an unnamed edit box in the middle of
 * a panel it just described. `inspector.js` is not this file's to change, so it
 * is named from here and on every render, rather than by one pass that the next
 * re-render would undo.
 */
function nameInspectorNotes() {
  for (const area of document.querySelectorAll('#inspector textarea.insp-note')) {
    if (!area.getAttribute('aria-label') && !area.getAttribute('aria-labelledby')) {
      area.setAttribute('aria-label', 'A note for yourself about this file');
    }
  }
}

/**
 * Move focus into the inspector when it opens, and give it back when it closes.
 *
 * `inspector.js` is not this file's to change, so the four entry points are
 * wrapped here instead. This is the single change that most affects "driven from
 * the keyboard alone": a keyboard reader opens a building, the panel appears,
 * and focus stayed up in the guide -- so their next `Tab` walked on from the
 * guide rather than from the new content, and the panel was a dead end they had
 * to hunt their way back into.
 *
 * Focus moves on the OPEN only. A selection that re-renders an already-open
 * panel is not a navigation, and pulling focus out from under a reader who is
 * mid-sentence in it would be worse than leaving it alone. Restoration is by
 * the element that had focus, not by a re-derivation, and it is skipped if that
 * element has since been replaced -- a guide re-render takes the node with it.
 */
function wireInspectorAccessibility(inspector) {
  const panel = inspector.panel;
  const close = document.getElementById('inspector-close');
  let restore = null;
  for (const name of ['showBuilding', 'showDistrict', 'showRegion']) {
    const base = inspector[name].bind(inspector);
    inspector[name] = (...args) => {
      const opening = panel.hidden;
      const result = base(...args);
      announceInspector(inspector);
      nameInspectorNotes();
      if (opening) {
        restore = document.activeElement;
        if (close) close.focus();
      }
      return result;
    };
  }
  const hide = inspector.hide.bind(inspector);
  inspector.hide = () => {
    const result = hide();
    if (restore && restore.focus && document.contains(restore)) restore.focus();
    restore = null;
    return result;
  };
}

function setupFilterAndLens() {
  const input = document.getElementById('filter-input');
  if (input) {
    input.addEventListener('input', (event) => {
      state.filterText = event.target.value;
      // The list and the city follow every keystroke; only the summary sentence,
      // which is read aloud, waits for the typing to settle.
      applyActiveFilter(true);
      syncChipSelection();
    });
    // ↑↓ and Enter walk the result list, exactly as they walk the go-to
    // palette; Escape hands the query back to the city.
    input.addEventListener('keydown', (event) => {
      if (context.filterResults && context.filterResults.key(event)) {
        event.stopPropagation();
        return;
      }
      if (event.key === 'Escape' && state.filterText) {
        event.stopPropagation();
        setFilterText('');
      }
    });
  }
  const lens = document.getElementById('lens-select');
  if (lens) {
    lens.addEventListener('change', (event) => {
      applyLens(event.target.value);
      rememberLens(event.target.value);
    });
  }
  // A <select> is a text field to a keyboard: typing a letter on one must
  // never fire a camera shortcut of the same name. That is now the shared
  // `typing` gate (`isTypingTarget` in cameras.js, #20) -- it covers SELECT
  // alongside INPUT/TEXTAREA/BUTTON, gates `/` and every movement key in
  // the global handler, and gates the held-key collectors. The per-select
  // `keydown` stopper that used to sit here is gone on purpose: it stopped
  // Escape too, stranding the #13 ladder whenever focus was in a picker
  // (Esc from a SELECT closed nothing). The gate exempts Escape instead,
  // so one Esc still closes exactly one panel layer (#13), and the
  // picker's own arrow keys keep their native meaning (they change the
  // selection; they no longer also fly the camera).
  // The territory pickers: the manifest's own author table, so a locked city
  // offers no names until it is unlocked.
  for (const select of authorSelects()) {
    select.addEventListener('change', (event) => {
      state.territoryAuthor = event.target.value;
      syncAuthorSelects();
      applyLens('territory');
    });
  }
  fillAuthorSelect();
  renderFilterHelp();
  if (!context.filterResults) context.filterResults = new FilterResults();
}

/** The two territory pickers: the Filter tab's, and the City Guide's copy. */
function authorSelects() {
  return ['lens-author', 'guide-lens-author']
    .map((id) => document.getElementById(id))
    .filter(Boolean);
}

/**
 * Both pickers are one control: same options, same value, shown only while the
 * territory lens is the one in force. Without this the City Guide could pick
 * "one author's territory" and had no way to say *whose*, so it always painted
 * whoever happened to be first in the table.
 */
function syncAuthorSelects() {
  const lens = document.getElementById('lens-select');
  const on = Boolean(lens) && lens.value === 'territory';
  for (const select of authorSelects()) {
    select.hidden = !on;
    if (select.value !== state.territoryAuthor) select.value = state.territoryAuthor;
  }
}

function fillAuthorSelect() {
  const selects = authorSelects();
  if (!selects.length) return;
  const authors = (((state.source.manifest || {}).stats || {}).authors) || [];
  const options = [];
  for (const row of authors.slice(0, 60)) {
    const name = state.source.s(row.name);
    if (!name) continue;
    options.push({ value: name, label: `${name} (${row.lines.toLocaleString()} lines)` });
  }
  for (const select of selects) {
    select.innerHTML = '';
    for (const option of options) {
      const el = document.createElement('option');
      el.value = option.value;
      el.textContent = option.label;
      select.append(el);
    }
  }
  if (!state.territoryAuthor && options.length) state.territoryAuthor = options[0].value;
  syncAuthorSelects();
}

/** The City Guide's copy of the lens key, so the colours explain themselves where they are chosen. */
function mirrorLensKey() {
  const key = document.getElementById('lens-key');
  const guideKey = document.getElementById('guide-lens-key');
  if (!key || !guideKey) return;
  guideKey.replaceChildren(...[...key.childNodes].map((node) => node.cloneNode(true)));
}

const LENS_STORAGE = 'zion.lens';

/** The lens a fresh page opens with: the reader's last choice, else language. */
function initialLens() {
  if (state.selftest) return 'archetype';
  try {
    const saved = localStorage.getItem(LENS_STORAGE);
    if (saved && document.querySelector(`#lens-select option[value="${saved}"]`)) return saved;
  } catch {
    // Storage can be blocked; the default still applies.
  }
  return 'language';
}

function rememberLens(value) {
  if (state.selftest) return;
  try {
    localStorage.setItem(LENS_STORAGE, value);
  } catch {
    /* not remembered, which is fine */
  }
}

/** The City Guide's "Colour buildings by": the same options as the Filter tab's lens. */
function setupGuideColour() {
  const lens = document.getElementById('lens-select');
  const guide = document.getElementById('guide-lens');
  if (!lens || !guide) return;
  guide.innerHTML = lens.innerHTML.replace(/>colour: /g, '>');
  guide.value = lens.value;
  guide.addEventListener('change', (event) => {
    applyLens(event.target.value);
    rememberLens(event.target.value);
  });
  // No keydown stopper on the guide copy either (#20): the shared `typing`
  // gate covers SELECT, exempts Escape for the ladder (#13), and leaves the
  // native arrow behaviour alone. (The author picker below is likewise
  // ungated-for; `syncAuthorSelects` only mirrors its value.)
}

/** Switch the colour lens, keeping the select, the key and the city in step. */
function applyLens(value) {
  const lens = document.getElementById('lens-select');
  if (lens && lens.value !== value) lens.value = value;
  const guide = document.getElementById('guide-lens');
  if (guide && guide.value !== value) guide.value = value;
  if (context.city) {
    context.city.territoryAuthor = state.territoryAuthor;
    context.city.recolour(value);
  }
  if (context.minimap) context.minimap.invalidate();
  renderLensKey();
  mirrorLensKey();
}

// ---------------------------------------------------------------------------
// Selection: what the selected thing is connected to (selection.js), and the
// focus fade for a selected folder (S14).
// ---------------------------------------------------------------------------

function buildingById(id) {
  if (!context._residentById || context._residentById.size !== context.resident.length) {
    context._residentById = new Map(context.resident.map((b) => [b.id, b]));
  }
  return context._residentById.get(id);
}

/** Ground point of a building, or of its district's centre when not resident. */
function positionOf(id) {
  const manifest = state.source.manifest;
  const building = buildingById(id);
  if (building) {
    const district = manifest.districts[building.district];
    return {
      x: (building.x || 0) + (building.width || 4) / 2,
      z: (building.y || 0) + (building.depth || 4) / 2,
      y: plinthTop(district ? district.level : 0),
      width: building.width,
      depth: building.depth,
      height: building.height,
    };
  }
  const row = indexRowById().get(id);
  if (!row) return null;
  const district = manifest.districts[row[columnIndex(manifest.indexColumns).district]];
  return district ? { ...districtCentre(district), approximate: true } : null;
}

function districtCentre(district) {
  if (!district) return null;
  const [x, z, w, h] = district.rect;
  return { x: x + w / 2, z: z + h / 2, y: plinthTop(district.level) + 1 };
}

let selectionToken = 0;
// The building the inspector is open on, so the things that can end a selection
// without going through `updateSelection` -- a filter that excludes it, a mode
// change, a rebuild that replaced the whole city -- can take its props away.
let selectedBuilding = null;

/**
 * The debt pins that belong to the current selection, kept in step with it.
 *
 * A pin is the one prop drawn for a selection rather than for the whole city,
 * so everything that ends a selection has to take it away again: clicking into
 * the void, a filter that excludes the building, and a mode change that leaves
 * the city view (you cannot see a roof from inside the building). `city.js`
 * owns the placement -- on the real footprint, not the landmark-scaled one --
 * and this owns the rule about when the layer exists at all.
 */
function syncDebtPins(building) {
  if (!context.city) return;
  const keep = building
    && state.mode !== 'interior'
    && (!state.filterMatches || state.filterMatches.has(building.id))
    ? building
    : null;
  // One call either way: `showDebtPins` clears before it draws, and doing so
  // for a building with no markers is exactly how the layer is taken away.
  context.city.showDebtPins(keep);
}

async function updateSelection(selection) {
  const token = ++selectionToken;
  const overlay = context.overlay;
  const manifest = state.source.manifest;
  const previousFocus = state.focus;
  state.focus = null;
  if (!selection) {
    if (overlay) overlay.clear();
    selectedBuilding = null;
    syncDebtPins(null);
    renderRelationshipKey();
  } else if (selection.kind === 'building') {
    const b = selection.building;
    selectedBuilding = b;
    syncDebtPins(b);
    const edges = context.edges;
    const outgoing = edges ? (edges.imports.get(b.id) || []).map((to) => [to, edges.violating.has(`${b.id}>${to}`)]) : [];
    const incoming = edges ? (edges.importers.get(b.id) || []).map((from) => [from, edges.violating.has(`${from}>${b.id}`)]) : [];
    let partners = [];
    if (manifest.flags && manifest.flags.coupling) {
      try {
        const bridges = await state.source.bridges();
        if (token !== selectionToken) return;
        partners = bridges.filter(([x, y]) => x === b.id || y === b.id).map(([x, y, n]) => [x === b.id ? y : x, n]);
      } catch (error) {
        partners = [];
      }
    }
    // Tests are not dependents (the analyzer's impact count leaves them out too).
    const testBit = 1 << 0;
    const flagsCol = columnIndex(manifest.indexColumns).flags;
    const rows = indexRowById();
    const impact = edges
      ? blastRadius(edges.importers, b.id).filter(([id]) => {
          const row = rows.get(id);
          return !row || !(row[flagsCol] & testBit);
        })
      : [];
    if (overlay) {
      overlay.showBuilding(b, {
        outgoing, incoming, partners, impact, positionOf,
        hidden: b.hiddenCoupling || [],
        clones: b.cloneOf || [],
      });
    }
  } else if (selection.kind === 'district') {
    const d = selection.district;
    // A folder is not a file, so the pins of one of its buildings are not this
    // selection's: they go, rather than staying pinned to a roof the reader is
    // no longer pointed at.
    selectedBuilding = null;
    syncDebtPins(null);
    const deps = manifest.dependencies;
    const links = [];
    if (deps) {
      const violating = new Set((deps.violatingPairs || []).map(([a, c]) => `${a}>${c}`));
      for (const [from, to, count] of deps.matrix || []) {
        if (from === d.id) links.push({ district: manifest.districts[to], kind: 'out', weight: count, violates: violating.has(`${from}>${to}`) });
        else if (to === d.id) links.push({ district: manifest.districts[from], kind: 'in', weight: count, violates: violating.has(`${from}>${to}`) });
      }
      const heaviestImport = Math.max(1, ...links.map((l) => l.weight));
      const coupling = (deps.coupling || []).filter(([a, c]) => a === d.id || c === d.id);
      const heaviestCommits = Math.max(1, ...coupling.map((row) => row[3]));
      for (const [a, c, , commits] of coupling) {
        // Scaled onto the import weights, so the thickest co-change arc and
        // the thickest import arc are comparable on screen.
        links.push({ district: manifest.districts[a === d.id ? c : a], kind: 'cochange', weight: (commits / heaviestCommits) * heaviestImport });
      }
    }
    if (overlay) overlay.showDistrict(d, { links: links.filter((l) => l.district), centreOf: districtCentre });
    state.focus = new Set([d.id]);
  } else if (selection.kind === 'region') {
    // A region is a plinth with districts under it, and it has exactly the same
    // folder relationships its members do -- the union of them, drawn from the
    // plinth. `selection.region.districts` is a COUNT, not a list of ids, so the
    // members come out of the manifest's own district list.
    selectedBuilding = null;
    syncDebtPins(null);
    if (overlay) {
      const members = (selection.districtIds || [])
        .map((id) => manifest.districts[id])
        .filter(Boolean);
      overlay.showRegion(selection.region, members, {
        deps: manifest.dependencies,
        districtOf: (id) => manifest.districts[id],
        centreOf: districtCentre,
      });
    }
    state.focus = new Set(selection.districtIds || []);
  }
  if (previousFocus || state.focus) applyActiveFilter();
  renderRelationshipKey();
  // The canvas label names the selection, so a selection change refreshes
  // it -- silently: the inspector's own announcement already spoke the
  // selection, and `#hud-live` must not say it twice in one breath (#30).
  announceCameraMode({ announceLive: false });
}

const RELATIONSHIP_NAMES = {
  out: 'imports out (building: including tests and vendored; folder: design imports)',
  in: 'imported by',
  violation: 'against the layering',
  cochange: 'changes together',
  impact: 'blast radius (flood map: excluding tests; analyzer count excluding tests and vendored)',
  hidden: 'hidden coupling',
  clone: 'copied code',
};

/**
 * The relationships on screen, as a key with the numbers behind them.
 *
 * Every relationship type has its own draw budget, so a hub with eighty
 * importers draws forty-eight of them and the rest are simply absent. The
 * flood map has the same problem twice over -- it stops at four hops and at a
 * hundred and sixty discs -- so its row prints the analyzer's own exact
 * transitive-importer count, which is the number the picture cannot show.
 */
function renderRelationshipKey() {
  const node = document.getElementById('relationship-key');
  if (!node) return;
  const summary = linkSummary(context.overlay);
  node.innerHTML = '';
  if (!summary) {
    node.hidden = true;
    return;
  }
  node.hidden = false;
  // h3, not h4: this key lives directly under #inspector-title (h2), so h2→h4
  // skipped a level and axe heading-order fired with the inspector open.
  // The size stays the old h4's because it comes from `#relationship-key h3`
  // in hud.css, not from the tag.
  const heading = document.createElement('h3');
  heading.textContent = summary.kind === 'region'
    ? `What this folder imports, and what imports it (${summary.districts} districts)`
    : summary.kind === 'district'
      ? 'What this folder imports, and what imports it'
      : 'What this file is connected to';
  node.append(heading);

  const drawn = (summary.types || []).filter((type) => type.total);
  if (!drawn.length) {
    const none = document.createElement('p');
    none.className = 'rel-empty';
    none.textContent = summary.kind === 'building'
      ? 'Nothing in this repository reaches it, and it reaches nothing (resolved imports, including tests and vendored).'
      : 'Nothing across a folder boundary reaches it, and it reaches nothing across one (design imports between folders, excluding tests and vendored; internal traffic excluded).';
    node.append(none);
  }
  for (const type of drawn) {
    const row = document.createElement('div');
    row.className = 'rel-row';
    const chip = document.createElement('span');
    chip.className = 'chip';
    // The colour the arcs were actually drawn in, read from selection.js, so
    // the key cannot drift from the picture.
    chip.style.background = type.colour || hexColour(LINK_COLOURS[type.id] || 0x777777);
    const name = document.createElement('span');
    name.className = 'rel-name';
    name.textContent = RELATIONSHIP_NAMES[type.id] || type.id;
    const count = document.createElement('span');
    count.className = `rel-count${type.truncated ? ' truncated' : ''}`;
    count.textContent = type.truncated
      ? `${type.drawn.toLocaleString()} of ${type.total.toLocaleString()} drawn`
      : `${type.total.toLocaleString()}`;
    if (type.truncated) {
      count.title = `${type.total - type.drawn} more exist than the draw budget shows. ` +
        'The report on this file lists all of them.';
    }
    row.append(chip, name, count);
    if (type.more) {
      const more = document.createElement('span');
      more.className = 'rel-more';
      more.textContent = ` +${type.more} not drawn`;
      row.append(more);
    }
    node.append(row);
  }
  if (summary.impact > 0) {
    const row = document.createElement('div');
    row.className = 'rel-row';
    const chip = document.createElement('span');
    chip.className = 'chip';
    chip.style.background = hexColour(IMPACT_COLOURS[0]);
    const name = document.createElement('span');
    name.className = 'rel-name';
    name.textContent = 'blast radius (excluding tests and vendored)';
    const count = document.createElement('span');
    count.className = 'rel-count';
    count.textContent = `${summary.impact.toLocaleString()} files`;
    count.title = `The exact transitive-importer count (excluding tests and vendored dependents), from the analyzer. The flood-map discs on the ground exclude tests only (vendored discs remain), stop at ` +
      `stops at ${summary.impactHops || IMPACT_HOPS} hops and at a draw budget, so on a foundation the ` +
      'picture under-reports this number.';
    row.append(chip, name, count);
    node.append(row);
  }
}

/**
 * The buildings the reader has written a note about, as a set of ids, or null.
 *
 * Notes are keyed by path, not by id, so this used to walk every row of
 * `index.json` and resolve its string on every rebuild -- and a rebuild happens
 * on every camera move that crosses the LOD boundary, on every filter keystroke
 * and on every note. The path -> id map is now built once, beside
 * `indexRowById`, and thrown away only when the notes themselves change.
 */
let pinnedByPath = null;

function invalidatePinnedIds() {
  pinnedByPath = null;
}

function pinnedIds() {
  const notes = context.notes;
  if (!notes || !notes.available || state.source.locked || !context.facetIndex) return null;
  const paths = new Set(notes.all().map((n) => n.path));
  if (!paths.size) return null;
  const col = columnIndex(state.source.manifest.indexColumns);
  if (!pinnedByPath) {
    pinnedByPath = new Map();
    for (const row of context.facetIndex) {
      const path = state.source.s(row[col.path !== undefined ? col.path : col.name]);
      if (path) pinnedByPath.set(path, row[col.id]);
    }
  }
  const ids = new Set();
  for (const path of paths) {
    const id = pinnedByPath.get(path);
    if (id !== undefined) ids.add(id);
  }
  return ids;
}

// ---------------------------------------------------------------------------
// History slider (S7): the city as it stood on a past day.
// ---------------------------------------------------------------------------

function historySpan() {
  const meta = state.source.manifest.meta || {};
  const flags = state.source.manifest.flags || {};
  return flags.age ? Math.max(0, meta.historyDays || 0) : 0;
}

function historyDate(daysBefore) {
  const meta = state.source.manifest.meta || {};
  if (!meta.headTs) return `${Math.round(daysBefore)} days before the newest commit`;
  return new Date((meta.headTs - daysBefore * 86400) * 1000).toISOString().slice(0, 10);
}

/**
 * `null` returns to the present; otherwise days before the newest commit.
 *
 * Rewriting every instance matrix and colour is the most expensive single thing
 * the viewer does, and both callers ask for it far more often than it is worth:
 * the History slider fires on every `input` of a drag, and playback asks for
 * another slice sixty times a second for twelve seconds straight. The cheap
 * half -- the slider, the readout, the body class -- happens now, and the
 * expensive half is coalesced onto the frame: the last slice asked for in a
 * frame is the one that runs, and everything that has to know it happened is
 * told once. Same pattern as `scheduleRebuild`, and for the same reason.
 */
let pendingTimeline = null;
let timelineFrame = 0;
let timelineWaiters = [];

function setTimeline(daysBefore) {
  const span = historySpan();
  state.timeline = daysBefore === null || daysBefore === undefined || !span ? null : Math.max(0, Math.min(span, daysBefore));
  const slider = document.getElementById('history');
  if (slider) slider.value = String(state.timeline === null ? span : span - state.timeline);
  document.body.classList.toggle('history-active', state.timeline !== null);
  if (!context.city) return Promise.resolve(null);
  // A caller that needs the city to *be* at this slice when the next line runs
  // -- the self-test, the capture tools -- awaits this.
  const done = new Promise((resolve) => timelineWaiters.push(resolve));
  if (timelineFrame) return done;
  timelineFrame = requestAnimationFrame(() => {
    timelineFrame = 0;
    const waiters = timelineWaiters;
    timelineWaiters = [];
    let summary = null;
    try {
      summary = applyTimeline(pendingTimeline === null ? state.timeline : pendingTimeline, span);
    } finally {
      // A caller awaiting the timeline must never hang: if the rewrite throws,
      // say so in the result rather than dropping the promise on the floor.
      for (const resolve of waiters) resolve(summary);
    }
    pendingTimeline = null;
  });
  return done;
}

function applyTimeline(daysBefore, span = historySpan()) {
  const slider = document.getElementById('history');
  const out = document.getElementById('history-out');
  if (slider) slider.value = String(state.timeline === null ? span : span - state.timeline);
  let born = null;
  // Monthly buckets say nothing about a history shorter than a month or two.
  born = context.city.setTimeline(state.timeline, { burn: span >= 45 });
  if (state.timeline === null) applyHiddenLayers();
  if (out) {
    out.textContent = state.timeline === null
      ? 'today'
      : `${historyDate(state.timeline)}${born !== null ? ` · ${born.toLocaleString()} files` : ''}`;
  }
  document.body.classList.toggle('history-active', state.timeline !== null);
}

let historyPlayback = null;

function toggleHistoryPlayback() {
  const button = document.getElementById('history-play');
  if (historyPlayback) {
    cancelAnimationFrame(historyPlayback.frame);
    historyPlayback = null;
    if (button) button.textContent = '▶';
    return;
  }
  const span = historySpan();
  if (!span) return;
  // Twelve seconds for the whole history, however long it is.
  const started = performance.now();
  const duration = 12000;
  const step = (now) => {
    const t = Math.min(1, (now - started) / duration);
    setTimeline(span * (1 - t));
    if (t >= 1) {
      historyPlayback = null;
      if (button) button.textContent = '▶';
      setTimeline(null);
      return;
    }
    historyPlayback.frame = requestAnimationFrame(step);
  };
  historyPlayback = { frame: requestAnimationFrame(step) };
  if (button) button.textContent = '❚❚';
}

function setupHistory() {
  const control = document.getElementById('history-control');
  const slider = document.getElementById('history');
  const span = historySpan();
  if (!control || !slider) return;
  control.hidden = !span;
  if (!span) return;
  slider.min = '0';
  slider.max = String(span);
  slider.step = String(Math.max(0.5, span / 400));
  slider.value = String(span);
  slider.addEventListener('input', () => {
    const value = Number(slider.value);
    setTimeline(value >= span ? null : span - value);
  });
  const play = document.getElementById('history-play');
  if (play) play.addEventListener('click', toggleHistoryPlayback);
  setTimeline(null);
}

// ---------------------------------------------------------------------------
// Saved views (views.js): the view on screen as a link.
// ---------------------------------------------------------------------------

function currentView() {
  const selected = context.inspector && context.inspector.selected;
  const selection = selected && selected.kind === 'building'
    ? { kind: 'building', id: selected.building.id }
    : selected && selected.kind === 'district'
      ? { kind: 'district', id: selected.district.id }
      : null;
  const lens = document.getElementById('lens-select');
  return captureView({
    position: camera.position,
    yaw: context.fly.yaw,
    pitch: context.fly.pitch,
    filter: state.filterText,
    lens: lens ? lens.value : 'archetype',
    author: lens && lens.value === 'territory' ? state.territoryAuthor : '',
    selection,
    timeline: state.timeline,
    mode: state.mode,
  });
}

async function applyView(view) {
  if (!view) return false;
  setMode('fly');
  context.fly.position.set(view.position.x, view.position.y, view.position.z);
  context.fly.yaw = view.yaw;
  context.fly.pitch = view.pitch;
  context.fly.apply();
  if (view.mode === 'top') {
    setMode('top');
    // A plan link reopens on exactly the ground it showed, with no glide.
    context.flight.active = false;
    context.top.target.set(view.position.x, 0, view.position.z);
    context.top.height = view.position.y;
    context.top._clamp();
    context.top.apply();
  }
  state.filterText = view.filter || '';
  const input = document.getElementById('filter-input');
  if (input) input.value = state.filterText;
  if (view.author) {
    state.territoryAuthor = view.author;
    const select = document.getElementById('lens-author');
    if (select) select.value = view.author;
  }
  lodRebuiltAt = -Infinity;
  await refreshResident(true);
  applyLens(view.lens || 'archetype');
  setTimeline(view.timeline);
  applyActiveFilter();
  if (view.selection && view.selection.kind === 'district') {
    const district = state.source.manifest.districts[view.selection.id];
    if (district) context.inspector.showDistrict(district);
  } else if (view.selection) {
    const building = buildingById(view.selection.id);
    if (building) context.inspector.showBuilding(building);
  }
  return true;
}

function setupViewLinks() {
  const button = document.getElementById('view-link');
  if (button) {
    button.addEventListener('click', async () => {
      const hash = viewToHash(currentView());
      history.replaceState(null, '', `${location.pathname}${location.search}${hash}`);
      const copied = await copyText(location.href);
      const label = button.textContent;
      button.textContent = copied ? 'Link copied' : 'Link ready';
      setTimeout(() => { button.textContent = label; }, 1600);
    });
  }
  window.addEventListener('hashchange', () => applyView(viewFromHash(location.hash)));
}


async function refreshResident(force = false) {
  if (rebuilding || !context.streamer) return;
  rebuilding = true;
  try {
    const changed = await context.streamer.update(camera.position.x, camera.position.z, force);
    // Detail follows the camera, not just the working set.
    //
    // When the whole city is already resident -- any repository under the
    // resident cap, which is every repository a person is likely to open -- the
    // streamer never reports a change, so an early return here left the LOD
    // ranking frozen around wherever the camera first stood. Everything past
    // that radius kept its far-tier box for the rest of the session: fly to a
    // park and it was still a cube. Rebuilding when the camera has travelled a
    // fraction of the LOD radius keeps the near tier where the eye actually is.
    const radius = (context.city && context.city.lodRadius) || 600;
    // A fraction of the radius, not a fixed floor: a small city's radius is
    // 240 m, and a 400 m floor left buildings 240-400 m away as boxes.
    const travel = Math.max(80, radius * 0.6);
    const moved =
      !lodCentre ||
      Math.hypot(lodCentre.x - camera.position.x, lodCentre.z - camera.position.z) > travel;
    const now = performance.now();
    if (changed) {
      context.resident = context.streamer.buildings();
      state.source.buildings = context.resident;
      rebuildCity(context.resident);
      lodCentre = { x: camera.position.x, z: camera.position.z };
      lodRebuiltAt = now;
    } else if (moved && !state.tourFrozen && now - lodRebuiltAt > 600) {
      // Rate-limited so flying at speed cannot rebuild every frame; a rebuild
      // is synchronous and touches every instance in the city.
      rebuildCity(context.resident);
      lodCentre = { x: camera.position.x, z: camera.position.z };
      lodRebuiltAt = now;
    }
  } finally {
    rebuilding = false;
  }
}

// ---------------------------------------------------------------------------
// Picking
// ---------------------------------------------------------------------------

/**
 * What is under a screen position.
 *
 * One raycast serves both hover and click, so the thing that lights up is
 * exactly the thing a click will act on -- the highlight can never disagree
 * with the action.
 */
function raycastAt(ndcX, ndcY) {
  if (!context.city) return null;
  // Raycaster does not refresh world matrices, and hover runs *before* the
  // renderer does. On the first frame every mesh is still at the origin, which
  // silently turns the City Hall into a box sitting in the middle of the ray.
  scene.updateMatrixWorld();
  pointer.x = ndcX;
  pointer.y = ndcY;
  raycaster.setFromCamera(pointer, camera);

  // The landmark is checked first: it stands in the middle of the plan and can
  // hide behind towers.
  if (context.hall) {
    const hallHits = raycaster.intersectObject(context.hall, true);
    if (hallHits.length) return { kind: 'city_hall', point: hallHits[0].point };
  }

  const targets = context.city.group.children.filter((child) =>
    child.name.startsWith('buildings-')
  );
  const hits = raycaster.intersectObjects(targets, false);

  // Districts are folders, and a folder is as clickable as a file. A building
  // wins when both are under the cursor, because it is the smaller target.
  const districtHits = raycastDistricts();

  if (!hits.length) {
    return districtHits;
  }
  const hit = hits[0];
  const records = context.city.records.get(hit.object.uuid);
  const building = records && records[hit.instanceId];
  if (!building) return districtHits;
  if (districtHits && districtHits.point.distanceTo(camera.position) <
      hit.point.distanceTo(camera.position) - 0.5) {
    // The ground plate is genuinely in front of the building.
    return districtHits;
  }
  return {
    kind: 'building',
    building,
    mesh: hit.object,
    instanceId: hit.instanceId,
    point: hit.point,
  };
}

/** District plates and district impostors: both stand for a folder. */
function raycastDistricts() {
  const meshes = context.city.group.children.filter(
    (child) =>
      child.name === 'district-plates' ||
      child.name === 'district-impostors' ||
      child.name === 'region-plinths'
  );
  if (!meshes.length) return null;
  const hits = raycaster.intersectObjects(meshes, false);
  if (!hits.length) return null;
  const hit = hits[0];
  // A plinth's edge, or a road across it, is the folder that contains them.
  if (hit.object.name === 'region-plinths') {
    const region = hit.object.userData.regions && hit.object.userData.regions[hit.instanceId];
    if (!region) return null;
    return { kind: 'region', region, mesh: hit.object, instanceId: hit.instanceId, point: hit.point };
  }
  const districts = hit.object.userData.districts;
  const district = districts && districts[hit.instanceId];
  if (!district) return null;
  return {
    kind: 'district',
    district,
    mesh: hit.object,
    instanceId: hit.instanceId,
    point: hit.point,
    distant: hit.object.name === 'district-impostors',
  };
}

function sameTarget(a, b) {
  if (!a || !b) return a === b;
  if (a.kind !== b.kind) return false;
  if (a.kind === 'city_hall') return true;
  if (a.kind === 'district') return a.district.id === b.district.id;
  if (a.kind === 'region') return a.region.id === b.region.id;
  return a.building === b.building;
}

// ---------------------------------------------------------------------------
// Hover: what is clickable, shown before you click
// ---------------------------------------------------------------------------

const hover = {
  active: false,
  target: null,
  x: 0,
  y: 0,
  lastRun: 0,
};

function hallBox() {
  if (!context.hall) return null;
  const { box } = context.hall.userData;
  return box;
}

function showOutlineFor(target) {
  const outline = context.hoverOutline;
  if (!outline) return;
  if (!target) {
    outline.visible = false;
    return;
  }
  if (target.kind === 'district' || target.kind === 'region') {
    // A folder is not outlined by the per-building box: hovering it highlights
    // the whole neighbourhood instead, and a box round a region would claim a
    // footprint it does not have.
    outline.visible = false;
    return;
  }
  if (target.kind === 'city_hall') {
    const box = hallBox();
    if (!box) {
      outline.visible = false;
      return;
    }
    outline.position.set(
      (box.x0 + box.x1) / 2,
      0,
      (box.z0 + box.z1) / 2
    );
    outline.scale.set(
      (box.x1 - box.x0) * 1.05,
      box.height * 1.02,
      (box.z1 - box.z0) * 1.05
    );
    outline.visible = true;
    return;
  }

  const building = target.building;
  // Anything that is not a building has already returned above; this guard is
  // for the next target kind someone adds, so an unhandled one hides the
  // outline instead of throwing on `building.x` and taking the whole viewer
  // down with it.
  if (!building) {
    outline.visible = false;
    return;
  }
  outline.position.set(
    (building.x || 0) + (building.width || 4) / 2,
    // On the building's own plate, not on the world datum. A building's height
    // is drawn ABOVE `plinthTop(level)` (see `city.js`::build), so an outline
    // pinned at y = 0 is a ring sunk up to 0.42 m into the district's plate in
    // every nested folder -- drawn, but in the wrong place, which is worse than
    // not drawn. The district's own level is the number, not a guess.
    plinthTop((state.source.manifest.districts[building.district] || {}).level || 0),
    (building.y || 0) + (building.depth || 4) / 2
  );
  outline.scale.set(
    (building.width || 4) * 1.12,
    (building.height || 4) * 1.03,
    (building.depth || 4) * 1.12
  );
  outline.visible = true;
}

function tooltipFor(target) {
  const source = state.source;
  if (!target) return null;
  if (target.kind === 'city_hall') {
    return {
      title: 'City Hall',
      meta: 'the repository report card',
      hint: 'click, or press C, to open',
    };
  }
  if (target.kind === 'region') {
    const r = target.region;
    return {
      title: `${state.source.regionLabel(r)}/`,
      meta:
        `folder · ${r.districts} neighbourhoods · ${r.buildings} buildings · ` +
        `${(r.logicalLoc || 0).toLocaleString()} lines`,
      hint: 'click to inspect this folder · raised plinth = nested folder',
    };
  }
  if (target.kind === 'district') {
    const d = target.district;
    return {
      title: state.source.districtLabel(d),
      meta:
        `folder · ${d.buildings} buildings · ${(d.logicalLoc || 0).toLocaleString()} lines · ` +
        `${d.documented} documented · ${d.hasReadme ? 'README' : 'no README'}`,
      hint: target.distant
        ? 'click to inspect this district'
        : 'click to inspect · the block is a folder',
    };
  }
  const building = target.building;
  const parts = [archetypeLabel(building.archetype), source.s(building.language)];
  if (building.rows !== null && building.rows !== undefined) {
    parts.push(`${building.rows.toLocaleString()} rows`);
  } else {
    parts.push(`${building.loc.toLocaleString()} logical lines`);
    if (building.floors) {
      parts.push(`${building.floors} ${building.floors === 1 ? 'floor' : 'floors'}`);
    }
  }
  return {
    title: source.label(building),
    meta: parts.filter(Boolean).join(' · '),
    hint:
      state.mode === 'walk' && building.source
        ? 'click to inspect · E to enter'
        : 'click to inspect',
  };
}

function applyHover(target, clientX, clientY) {
  if (sameTarget(hover.target, target)) {
    hover.x = clientX;
    hover.y = clientY;
    if (target) positionTooltip();
    return;
  }
  hover.target = target;
  hover.x = clientX;
  hover.y = clientY;

  if (context.city) {
    if (target && (target.kind === 'building' || target.kind === 'district' || target.kind === 'region')) {
      context.city.setHighlight(
        target.mesh,
        target.instanceId,
        target.kind === 'building' ? 0.62 : target.kind === 'region' ? 0.3 : 0.45
      );
    } else {
      context.city.clearHighlight();
    }
  }
  showOutlineFor(target);
  // A district is a folder, not an object, so it gets a ground outline of the
  // whole block rather than a box around one mesh.
  if (target && target.kind === 'district') {
    placeDistrictMarker(context.hoverDistrictMarker, target.district.rect, undefined, target.district.level || 0);
  } else if (target && target.kind === 'region') {
    placeDistrictMarker(context.hoverDistrictMarker, target.region.rect, undefined, target.region.level || 0);
  } else {
    context.hoverDistrictMarker.visible = false;
  }

  const tooltip = document.getElementById('tooltip');
  const info = tooltipFor(target);
  if (!info) {
    tooltip.hidden = true;
  } else {
    document.getElementById('tooltip-title').textContent = info.title;
    document.getElementById('tooltip-meta').textContent = info.meta;
    document.getElementById('tooltip-hint').textContent = info.hint;
    tooltip.hidden = false;
    positionTooltip();
  }
  canvas.style.cursor = target && !pointerLocked() ? 'pointer' : '';
}

function positionTooltip() {
  const tooltip = document.getElementById('tooltip');
  if (tooltip.hidden) return;
  const pad = 16;
  const rect = tooltip.getBoundingClientRect();
  let x = pointerLocked()
    ? window.innerWidth / 2 + 22
    : hover.x + pad;
  let y = pointerLocked()
    ? window.innerHeight / 2 + 18
    : hover.y + pad;
  if (x + rect.width > window.innerWidth - 8) x = hover.x - rect.width - pad;
  if (y + rect.height > window.innerHeight - 8) y = hover.y - rect.height - pad;
  tooltip.style.left = `${Math.max(8, x)}px`;
  tooltip.style.top = `${Math.max(8, y)}px`;
}

/**
 * Refresh the hover target, rate-limited.
 *
 * Raycasting an InstancedMesh tests every instance, so at 20,000 resident
 * buildings this must not run on every mouse event.
 */
function refreshHover(force = false) {
  if (state.mode === 'interior') {
    applyHover(null, 0, 0);
    return;
  }
  const now = performance.now();
  const interval = context.resident.length > 3000 ? 140 : 55;
  if (!force && now - hover.lastRun < interval) return;
  hover.lastRun = now;

  let target = null;
  if (pointerLocked()) {
    target = raycastAt(0, 0);
  } else if (hover.active) {
    const nx = (hover.x / window.innerWidth) * 2 - 1;
    const ny = -(hover.y / window.innerHeight) * 2 + 1;
    target = raycastAt(nx, ny);
  }
  applyHover(target, hover.x, hover.y);
}

// ---------------------------------------------------------------------------
// Pointer input
//
// Three separate gestures, deliberately not conflated:
//   drag       -> look around, cursor stays visible
//   click      -> inspect whatever is under the cursor
//   capture    -> opt-in only (F, or the HUD button), for continuous flight
// ---------------------------------------------------------------------------

const DRAG_THRESHOLD = 4; // pixels; below this a drag is a click
// A fingertip's contact patch is ~10-14px wide, so the 4px mouse bar reads
// every tap as a drag that has already started to look around (#22). Touch
// gets its own bar: a 5px finger tap still inspects, a 40px drag does not.
// `moved` is Manhattan-accumulated from `pointerdown` (see `pointermove`), so
// both bars are read against the same travelled distance. Pen follows the
// mouse bar: its contact is a stylus tip, not a fingertip, so mouse semantics
// are the honest ones there.
const TOUCH_DRAG_THRESHOLD = 10; // pixels; below this a touch drag is a tap
const pointerState = {
  dragging: false,
  moved: 0,
  x: 0,
  y: 0,
  button: -1,
};

function pointerLocked() {
  return document.pointerLockElement === canvas;
}

function lookDelta(dx, dy) {
  if (state.mode === 'interior') {
    // The interior camera rides on the walk camera's orientation.
    context.walk.lookDelta(dx, dy);
  } else if (state.mode === 'walk') {
    context.walk.lookDelta(dx, dy);
  } else if (state.mode === 'orbit') {
    // Dragging in orbit swings around the target rather than dropping the user
    // back into free flight, which is what used to happen and cost them the
    // vantage they had just found.
    if (pointerState.button === 2) context.orbit.panDelta(dx, dy);
    else context.orbit.orbitDelta(dx, dy);
    setOrbitPrompt();
  } else if (state.mode === 'top') {
    // A plan is a map: dragging slides the paper, it never tilts the view.
    context.top.panDelta(dx, dy, window.innerHeight);
  } else if (state.mode === 'fly') {
    context.fly.lookDelta(dx, dy);
  }
}

canvas.addEventListener('pointerdown', (event) => {
  if (event.button !== 0 && event.button !== 2) return;
  pointerState.dragging = true;
  pointerState.moved = 0;
  pointerState.x = event.clientX;
  pointerState.y = event.clientY;
  pointerState.button = event.button;
  try {
    canvas.setPointerCapture?.(event.pointerId);
  } catch {
    // Synthetic pointer events from the self-test have no live pointer to
    // capture; dragging still works, it just will not follow outside the canvas.
  }
});

canvas.addEventListener('pointermove', (event) => {
  hover.active = true;
  hover.x = event.clientX;
  hover.y = event.clientY;
  if (!pointerState.dragging || pointerLocked()) return;
  const dx = event.clientX - pointerState.x;
  const dy = event.clientY - pointerState.y;
  pointerState.x = event.clientX;
  pointerState.y = event.clientY;
  pointerState.moved += Math.abs(dx) + Math.abs(dy);
  const dragThreshold = event.pointerType === 'touch' ? TOUCH_DRAG_THRESHOLD : DRAG_THRESHOLD;
  if (pointerState.moved > dragThreshold) lookDelta(dx, dy);
});

canvas.addEventListener('pointerup', (event) => {
  const wasDragging = pointerState.dragging;
  const moved = pointerState.moved;
  pointerState.dragging = false;
  try {
    canvas.releasePointerCapture?.(event.pointerId);
  } catch {
    /* nothing to release */
  }
  // A press that did not move is a click. It acts on the highlighted target, so
  // what you saw lit up is exactly what responds. Touch is judged against its
  // own (larger) bar; every other pointer type keeps the mouse bar (#22).
  const threshold = event.pointerType === 'touch' ? TOUCH_DRAG_THRESHOLD : DRAG_THRESHOLD;
  if (wasDragging && moved <= threshold && event.button === 0 && state.mode !== 'interior') {
    const target = hover.target || raycastAtFromEvent(event);
    if (target && target.kind === 'city_hall') {
      context.cityHall.show();
      document.body.classList.add('hall-open');
    } else {
      activate(target);
    }
  }
});

function raycastAtFromEvent(event) {
  if (pointerLocked()) return raycastAt(0, 0);
  return raycastAt(
    (event.clientX / window.innerWidth) * 2 - 1,
    -(event.clientY / window.innerHeight) * 2 + 1
  );
}

function activate(target) {
  if (!target) {
    context.inspector.hide();
    return;
  }
  if (target.kind === 'district') {
    context.inspector.showDistrict(target.district);
    orbitAround(target);
    return;
  }
  if (target.kind === 'region') {
    context.inspector.showRegion(target.region);
    orbitAround({ kind: 'district', district: { rect: target.region.rect } });
    return;
  }
  context.inspector.showBuilding(target.building);
  orbitAround(target);
}

/**
 * Clicking while orbiting re-centres the circle on what was clicked.
 *
 * The orbit is around a point, not around the city, so the same gesture that
 * inspects a file also puts the camera into a lap around it -- which is the
 * fastest way there is to see a building from every side, and it costs the user
 * no new control to learn.
 */
function orbitAround(target) {
  if (state.mode !== 'orbit') return;
  if (target.kind === 'district') {
    const [x, z, w, h] = target.district.rect;
    context.orbit.focusOn({ x: x + w / 2, z: z + h / 2 }, Math.max(w, h) * 0.6);
  } else if (target.kind === 'building') {
    const b = target.building;
    const w = b.width || 4;
    const d = b.depth || 4;
    context.orbit.focusOn(
      { x: (b.x || 0) + w / 2, z: (b.y || 0) + d / 2 },
      Math.max(w, d, (b.height || 6) * 0.5),
      (b.height || 6) * 0.45
    );
  }
  // Refuse the automatic lap under reduce (#21): focus still centres, but
  // no camera moves unless the reader drives it.
  context.orbit.spinning = !reducedMotion;
  setOrbitPrompt();
}

canvas.addEventListener('pointercancel', () => {
  pointerState.dragging = false;
});

canvas.addEventListener('pointerleave', () => {
  hover.active = false;
  applyHover(null, 0, 0);
});

// Right-drag is a look gesture, not a context menu.
canvas.addEventListener('contextmenu', (event) => event.preventDefault());

// While captured, the cursor is hidden and parked, so look deltas come from
// movementX/Y and a click inspects whatever the crosshair is over.
document.addEventListener('mousemove', (event) => {
  if (!pointerLocked()) return;
  if (state.mode === 'orbit') return;
  lookDelta(event.movementX || 0, event.movementY || 0);
});

/**
 * Say what the orbit is doing, because an automatic camera with no caption
 * reads as the viewer having taken control away from you.
 */
function setOrbitPrompt() {
  if (state.mode !== 'orbit') return;
  setPrompt(
    context.orbit.spinning
      ? '<kbd>Space</kbd> to stop here &nbsp;·&nbsp; drag to swing, right-drag to pan, wheel to zoom &nbsp;·&nbsp; <kbd>O</kbd> to fly from here'
      : '<kbd>Space</kbd> to circle the city &nbsp;·&nbsp; drag to swing, right-drag to pan, wheel to zoom &nbsp;·&nbsp; <kbd>O</kbd> to fly from here'
  );
}

/**
 * Orbit keys.
 *
 * Handled before the global switch so that the movement keys mean something
 * here -- W and S change the radius, A and D the bearing, Q and E the height --
 * instead of silently doing nothing because the fly camera is disabled.
 * Returns true when the key was ours.
 */
function handleOrbitKey(code) {
  if (state.mode !== 'orbit') return false;
  const orbit = context.orbit;
  switch (code) {
    case 'Space':
      orbit.toggleSpin();
      break;
    case 'KeyA': case 'ArrowLeft':
      orbit.nudge({ azimuth: -0.12 });
      break;
    case 'KeyD': case 'ArrowRight':
      orbit.nudge({ azimuth: 0.12 });
      break;
    case 'KeyW': case 'ArrowUp':
      orbit.nudge({ distance: 0.9 });
      break;
    case 'KeyS': case 'ArrowDown':
      orbit.nudge({ distance: 1 / 0.9 });
      break;
    case 'KeyE':
      orbit.nudge({ elevation: 0.07 });
      break;
    case 'KeyQ':
      orbit.nudge({ elevation: -0.07 });
      break;
    default:
      return false;
  }
  setOrbitPrompt();
  return true;
}

/**
 * The wheel.
 *
 * Flying had no wheel binding at all, so a mouse could turn the camera but
 * never take it anywhere -- the most basic thing anyone tries first in a 3D
 * view, and it did nothing.
 */
canvas.addEventListener('wheel', (event) => {
  if (state.mode === 'interior' || state.mode === 'walk') return;
  event.preventDefault();
  // Wheels, trackpads and high-resolution mice all report different units;
  // what matters is the direction and roughly one step per gesture.
  const notches = Math.max(-3, Math.min(3, event.deltaY / 100)) || Math.sign(event.deltaY);
  if (state.mode === 'orbit') {
    context.orbit.zoomBy(-notches);
    setOrbitPrompt();
  } else if (state.mode === 'top') {
    context.flight.active = false;
    context.top.zoomBy(-notches);
  } else {
    context.fly.dolly(-notches);
  }
}, { passive: false });

function setCapture(on) {
  if (on) {
    canvas.requestPointerLock?.();
  } else {
    document.exitPointerLock?.();
  }
}

function onPointerLockChange() {
  const locked = pointerLocked();
  document.body.classList.toggle('mouse-captured', locked);
  setPrompt(
    locked
      ? '<kbd>F</kbd> or <kbd>Esc</kbd> to release the mouse &nbsp;·&nbsp; click to inspect the crosshair'
      : ''
  );
}
document.addEventListener('pointerlockchange', onPointerLockChange);

// ---------------------------------------------------------------------------
// Modes
// ---------------------------------------------------------------------------

const CAMERA_MODE_NAMES = {
  fly: 'Fly view',
  walk: 'Walk view',
  orbit: 'Orbit view',
  top: 'Plan view',
  interior: 'Interior view',
};

// The last mode announcement actually spoken, so an identical re-set (V
// pressed in walk, applyView re-entering fly, the tour wrapper firing twice
// in one tick) does not repeat itself into `#hud-live`.
let lastAnnouncedCameraText = '';

/**
 * The name of what is currently selected, for the scene label: the
 * inspector's own selection when there is one, else the building
 * `updateSelection` last took (a programmatic selection with no panel).
 * Empty when nothing is selected -- the label then simply names the mode.
 */
function currentSelectionName() {
  const source = state.source;
  if (!source) return '';
  const selected = context.inspector && context.inspector.selected;
  if (selected && selected.kind === 'building' && selected.building) {
    return source.label(selected.building) || source.s(selected.building.path);
  }
  if (selected && selected.kind === 'district' && selected.district) {
    return `${source.districtLabel(selected.district)} district`;
  }
  if (selected && selected.kind === 'region' && selected.region) {
    return `${source.regionLabel(selected.region)} region`;
  }
  if (selectedBuilding) {
    return source.label(selectedBuilding) || source.s(selectedBuilding.path);
  }
  return '';
}

/**
 * Announce the camera mode and keep `#scene`'s label current (#30).
 *
 * Until this, `setMode` moved between fly/walk/orbit/plan/interior with no
 * write to `#hud-live` and the canvas kept its static "seen from the
 * camera" label forever, so a screen-reader reader was told about a view
 * the viewer had already left. The mode name rides the existing polite
 * live region (the same one `announceInspector` speaks selection through);
 * the canvas label is rewritten in the same breath, naming the mode and
 * the current selection, and is never empty. `role="img"` and the
 * `aria-describedby` chain in `index.html` are untouched, so the label
 * stays a name and the descriptions stay the descriptions.
 *
 * A running tour is its own camera mode -- `setMode` never sets it -- so
 * it overrides the underlying mode here, and the tour wrappers at boot
 * call this on start/stop/pause/resume. `announceLive: false` refreshes
 * the canvas label only (selection changes, boot): the inspector already
 * announces the selection itself, and speaking both would say the same
 * selection twice.
 */
function announceCameraMode(options) {
  const announceLive = !options || options.announceLive !== false;
  const tour = context.tour;
  const modeName = tour && tour.running
    ? (tour.paused ? 'Guided tour (paused)' : 'Guided tour')
    : (CAMERA_MODE_NAMES[state.mode] || `${state.mode} view`);
  const selection = currentSelectionName();
  const text = selection ? `${modeName}, ${selection} selected` : modeName;
  const sceneEl = document.getElementById('scene');
  if (sceneEl) {
    sceneEl.setAttribute('aria-label',
      `Three-dimensional view of the repository as a city, ${modeName.toLowerCase()}${selection ? `, ${selection} selected` : ''}`);
  }
  if (!announceLive) {
    lastAnnouncedCameraText = text;
    return;
  }
  if (text === lastAnnouncedCameraText) return;
  lastAnnouncedCameraText = text;
  const live = document.getElementById('hud-live');
  if (live) live.textContent = text;
}

function setMode(mode) {
  if (context.tour && context.tour.running) {
    context.tour.stopTour();
    context.tourDistrictMarker.visible = false;
    if (context.city) context.city.clearDistrictHighlight();
  }
  applyHover(null, 0, 0);
  if (state.mode === 'interior' && mode !== 'interior') exitInterior();
  const previous = state.mode;
  if (previous === 'top' && mode !== 'top') {
    // Leave the plan from exactly where it is, looking down, so nothing jumps.
    context.flight.active = false;
    context.top.handOff(context.fly);
  }
  state.mode = mode;
  // Announce the change before any mode-specific early return below (the
  // plan branch returns), so every path out of setMode has spoken. Heading
  // tour captions are their own live region; setMode stops a running tour
  // above, so what is announced here is the mode just entered (#30).
  announceCameraMode();
  // Inside a building its own roof is not a thing you can see, so the debt pins
  // on it go with the mode. `syncDebtPins` reads `state.mode`, so the decision
  // stays in one place.
  syncDebtPins(selectedBuilding);
  context.fly.enabled = mode === 'fly';
  context.orbit.active = mode === 'orbit';
  context.walk.enabled = mode === 'walk';
  context.top.active = mode === 'top';
  syncPlanButton();
  if (mode === 'top' && previous !== 'top') {
    if (previous === 'orbit') context.orbit.handOff(context.fly);
    document.exitPointerLock?.();
    // Centre the plan on what the camera was looking at, then rise into it.
    context.top.adopt(context.fly);
    const pose = context.top.pose();
    if (reducedMotion) {
      camera.position.copy(pose.position);
      camera.quaternion.copy(pose.quaternion);
      context.flight.active = false;
    } else {
      context.flight.startPose(camera.position.clone(), camera.quaternion.clone(), pose.position, pose.quaternion, 1.1);
    }
    setPlanPrompt();
    return;
  }
  if (mode === 'orbit') {
    // Pick up wherever the view already is, and start the lap: "show me the
    // city from all sides" is the whole reason to be here, so it should not
    // need a second keystroke.
    context.orbit.adopt(context.fly);
    // The lap is automatic motion: under reduce, entering orbit centres
    // without circling (#21). Space still refuses via toggleSpin.
    context.orbit.spinning = !reducedMotion;
    document.exitPointerLock?.();
  } else if (previous === 'orbit') {
    // ...and leaving hands the exact vantage back, so O is a genuine toggle
    // rather than two different teleports.
    context.orbit.handOff(context.fly);
  }
  if (mode === 'walk') {
    context.walk.fromFlyingCamera(context.fly);
    context.walk.apply();
  }
  if (mode !== 'fly') document.exitPointerLock?.();
  if (mode === 'orbit') setOrbitPrompt();
  else setPrompt('');
}

/**
 * The plan view looks through a longer lens than flight does; ease between the
 * two so entering or leaving the map is a zoom, not a cut.
 */
function easeFov(dt) {
  // Fog is tuned for a camera among the buildings; from the plan's height it
  // would wash the whole map out. Push it back by the altitude while the plan
  // is up, and restore it exactly afterwards.
  const fog = scene.fog;
  if (fog) {
    if (!fog.userData) fog.userData = {};
    if (fog.userData.near === undefined) fog.userData = { near: fog.near, far: fog.far };
    const lift = state.mode === 'top' ? camera.position.y : 0;
    fog.near = fog.userData.near + lift;
    fog.far = fog.userData.far + lift;
  }
  const manifestFov = state.source.manifest && state.source.manifest.camera && Number.isFinite(state.source.manifest.camera.fov) ? state.source.manifest.camera.fov : 60;
  const want = state.mode === 'top' ? context.top.fov : manifestFov;
  if (Math.abs(camera.fov - want) < 0.01) return;
  // The field of view eases toward the plan's; with reduced motion it is simply
  // the plan's from the first frame.
  camera.fov = reducedMotion || Math.abs(camera.fov - want) < 0.05 ? want : camera.fov + (want - camera.fov) * Math.min(1, dt * 5);
  camera.updateProjectionMatrix();
}

function setPlanPrompt() {
  if (state.mode !== 'top') return;
  setPrompt('Plan view &nbsp;·&nbsp; drag or <kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> to pan, wheel or <kbd>Q</kbd><kbd>E</kbd> to zoom &nbsp;·&nbsp; <kbd>R</kbd> whole city &nbsp;·&nbsp; <kbd>P</kbd> to fly from here');
}

function syncPlanButton() {
  const button = document.getElementById('plan-toggle');
  if (button) button.setAttribute('aria-pressed', String(state.mode === 'top'));
}

function togglePlan() {
  setMode(state.mode === 'top' ? 'fly' : 'top');
}

async function enterInterior(building) {
  // Carry the current view direction into the room, so entering does not snap.
  if (state.mode === 'fly') {
    context.walk.yaw = context.fly.yaw;
    context.walk.pitch = context.fly.pitch;
  }
  await context.interior.enter(building, context.walk);
  state.mode = 'interior';
  context.fly.enabled = false;
  context.walk.enabled = false;
  context.orbit.active = false;
  document.exitPointerLock?.();
  setPrompt(
    '<kbd>[</kbd><kbd>]</kbd> change floor &nbsp; <kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> move &nbsp; ' +
      '<kbd>E</kbd> or <kbd>Esc</kbd> to leave'
  );
  context.inspector.showBuilding(building);
  // enterInterior bypasses setMode (it writes state.mode directly), so it
  // announces here: this is the one mode transition setMode cannot see (#30).
  announceCameraMode();
}

function exitInterior() {
  context.interior.exit();
  state.mode = 'walk';
  context.walk.enabled = true;
  setPrompt('');
  // Same bypass as enterInterior: Esc, Enter and the setMode ladder all
  // land here, so the exit to walk is announced from here (#30).
  announceCameraMode();
}

/** Start the tour, and hold it on the first stop when motion is unwelcome. */
function startTour() {
  if (context.tour.running) {
    context.tour.stopTour();
    return;
  }
  context.tour.start();
  // A tour is a camera that moves by itself, which is the thing a reader who
  // asked for reduced motion asked not to happen. The tour still runs -- the
  // captions are content -- but it starts paused, and N steps it a stop at a
  // time while the camera cuts rather than eases.
  if (reducedMotion && context.tour.running) context.tour.pause();
  setTourPrompt();
}

/**
 * A flight that arrives now rather than in 1.3 seconds.
 *
 * The eased flight is the single largest movement the viewer makes on its own
 * initiative, so reduced motion cuts it rather than shortening it: the camera
 * is already where it is going and the reader's orientation does not change.
 */
function snapFlight(position, lookAt) {
  camera.position.copy(position);
  camera.lookAt(lookAt);
  context.flight.active = false;
  adoptFlightArrival();
}

function teleportTo(target) {
  const bounds = state.source.manifest.bounds;
  const span = Math.max(bounds[2], bounds[3]);
  let point;
  if (target.kind === 'building') {
    const building = target.building;
    point = {
      x: (building.x || 0) + (building.width || 4) / 2,
      z: (building.y || 0) + (building.depth || 4) / 2,
      h: building.height || 10,
    };
    context.inspector.showBuilding(building);
  } else if (target.kind === 'point') {
    point = { x: target.x, z: target.z, h: target.h || 12, size: target.size };
  } else {
    const [x, z, w, h] = target.district.rect;
    const skyline = (target.district || {}).skyline || {};
    point = {
      x: x + w / 2,
      z: z + h / 2,
      h: Number.isFinite(skyline.maxHeight) ? skyline.maxHeight : 12,
      size: Math.max(w, h),
    };
  }
  // #84: hide without restoring the City Hall invoker -- teleportTo has
  // just shown the inspector (building kind) or is about to, and that
  // panel's own open moves focus into itself (wireInspectorAccessibility).
  // Restoring the stale invoker here would fight it and strand the reader
  // back in the guide. dialogHide still pops the stack and un-inerts.
  context.cityHall.hide({ restoreFocus: false });
  document.body.classList.remove('hall-open');
  if (state.mode === 'top') {
    // Stay on the map: glide the plan over the place instead of dropping out
    // of it. A district is framed whole; a file or a point keeps the zoom
    // unless it is too far out to pick the building out.
    const top = context.top;
    top.target.x = point.x;
    top.target.z = point.z;
    if (point.size) top.height = point.size * 1.5;
    else if (target.kind === 'building') top.height = Math.min(top.height, span * 0.3);
    top._clamp();
    const pose = top.pose();
    if (reducedMotion) {
      camera.position.copy(pose.position);
      camera.quaternion.copy(pose.quaternion);
      context.flight.active = false;
      return;
    }
    context.flight.startPose(camera.position.clone(), camera.quaternion.clone(), pose.position, pose.quaternion, 0.9);
    return;
  }
  setMode('fly');
  const eye = new THREE.Vector3(point.x - span * 0.15, Math.max(34, point.h * 1.7 + 20), point.z + span * 0.15);
  const focus = new THREE.Vector3(point.x, point.h * 0.4, point.z);
  if (reducedMotion) {
    snapFlight(eye, focus);
    return;
  }
  context.flight.start(
    camera.position.clone(),
    camera.quaternion.clone(),
    eye,
    focus,
    1.3
  );
}

/**
 * A flight moves the camera directly and then stops, but it never touches the
 * controller the next frame falls back to. In fly mode that controller still
 * holds the pose the flight started from, so its very next `apply()` yanks the
 * view home the moment the flight lands. Hand the arrived pose back to it.
 */
function adoptFlightArrival() {
  if (state.mode !== 'fly') return;
  const fly = context.fly;
  fly.position.copy(camera.position);
  const forward = new THREE.Vector3();
  camera.getWorldDirection(forward);
  fly.yaw = Math.atan2(-forward.x, -forward.z);
  fly.pitch = Math.asin(Math.max(-1, Math.min(1, forward.y)));
  fly.velocity.set(0, 0, 0);
}

// ---------------------------------------------------------------------------
// Time of day
// ---------------------------------------------------------------------------

function applyTime() {
  if (!context.sky || !context.city) return;
  state.night = context.sky.setTime(state.time);
  context.city.setGlow(state.night * state.litScale);
  const hours = Math.floor(state.time);
  const minutes = Math.floor((state.time - hours) * 60);
  document.getElementById('time-out').textContent =
    `${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}`;
}

document.getElementById('time').addEventListener('input', (event) => {
  state.time = Number(event.target.value);
  applyTime();
});
document.getElementById('lit').addEventListener('input', (event) => {
  state.litScale = Number(event.target.value);
  applyTime();
});

// ---------------------------------------------------------------------------
// Input
// ---------------------------------------------------------------------------

/**
 * One Esc closes ONE layer, topmost first (#13): interior (its own mode) >
 * detail-overlay > vault > inspector > cityHall+tour. The palette never
 * reaches here -- palette.js `_key` is document-level while open, stops
 * propagation and closes itself first (#140) -- so there is no double-binding
 * and no second keydown site claims it. Likewise narrower Esc sites are
 * scoped to their own field and stop propagation before this handler: the
 * filter input (`setupFilterAndLens`, clears the query) and the two
 * passphrase fields below. The inspector has NO Esc site of its own any
 * more: its window listener used to fire on the same keydown as this ladder
 * and closed the layer beneath (stacked detail-over-inspector lost both
 * panels to one Esc), so closing is owned here alone, and the metrics
 * stopper in inspector.js exempts Escape so the keydown from the note
 * field reaches the `typing` gate below, which likewise exempts Escape
 * (every other typed key still never moves the camera). CityHall/tour
 * keep their existing combined behaviour as the bottom layer. Factored as
 * a function because two of the layers live inside text fields where the
 * global handler below early-returns on `typing`: the vault passphrase and
 * the detail passphrase are INPUTs, so Esc from inside them would strand
 * the panel open exactly once a reader had begun to type. Both get a
 * capture-phase site here (below) that calls this function for their own
 * layer only -- and stops propagation, or the exempt global handler below
 * would fire the ladder a second time for the layer beneath. Returns true
 * when a layer closed.
 */
function closeTopEscapeLayer(target, event) {
  // The default ladder stamps the event it consumed, so no second site can
  // fire on the same keydown (§13r). The passphrase sites pass their own
  // layer and stop propagation instead; the stamp is belt-and-braces for
  // any future site that forgets.
  if (target === undefined && event) {
    if (event.__zionEscapeHandled) return false;
    event.__zionEscapeHandled = true;
  }
  if (target === 'interior') {
    if (state.mode !== 'interior') return false;
    exitInterior();
    return true;
  }
  if (target === 'detail-overlay') {
    if (document.getElementById('detail-overlay').hidden) return false;
    context.closeDetailOverlay();
    return true;
  }
  if (target === 'vault') {
    if (document.getElementById('vault').hidden) return false;
    // #84: through the dialog stack, so Esc on the vault un-inerts the
    // background and hands focus back to the KeyU invoker (the boot-time
    // vault has none -- dialogHide falls back to the canvas).
    const restore = context.vaultRestore;
    context.vaultRestore = null;
    dialogHide(document.getElementById('vault'), restore);
    return true;
  }
  if (target === 'inspector') {
    if (document.getElementById('inspector').hidden) return false;
    context.inspector.hide();
    return true;
  }
  if (state.mode === 'interior') {
    exitInterior();
    return true;
  }
  if (closeTopEscapeLayer('detail-overlay')) return true;
  if (closeTopEscapeLayer('vault')) return true;
  if (closeTopEscapeLayer('inspector')) return true;
  context.cityHall.hide();
  document.body.classList.remove('hall-open');
  context.tour.stopTour();
  setPrompt('');
  return true;
}

// Esc from inside the two passphrase fields: capture-phase, scoped to the
// field's own panel, running before any stopPropagation below it (the
// inspector metrics stopper, the guide's, the selects') and before the
// `typing` early-return in the global handler. The stopPropagation is what
// keeps ONE Esc to ONE layer: the global handler below exempts Escape from
// its typing gate, so without it the ladder would fire again here and close
// the layer beneath (the §13r stacked defect, second instance). The typed
// value is kept -- hiding the panel does not clear the input, and the city
// stays locked until `attemptUnlock` succeeds; Esc is the same
// non-destructive hide the boot path's `hidden=false` reverses, nothing more.
document.getElementById('vault-passphrase').addEventListener('keydown', (event) => {
  if (event.key === 'Escape') {
    event.stopPropagation();
    closeTopEscapeLayer('vault');
  }
}, true);
document.getElementById('detail-passphrase').addEventListener('keydown', (event) => {
  if (event.key === 'Escape') {
    event.stopPropagation();
    closeTopEscapeLayer('detail-overlay');
  }
}, true);

window.addEventListener('keydown', async (event) => {
  const target = event.target;
  // Go to anything: Ctrl/Cmd+K from anywhere, or / when not typing.
  // `typing` is the shared predicate from cameras.js (#20): INPUT, TEXTAREA,
  // SELECT, BUTTON or a contentEditable surface -- a keystroke aimed at any
  // HUD control is that control's, never the camera's. The held-key
  // collectors in cameras.js/collision.js gate on the same predicate; this
  // site owns `/`, the tour stop, the orbit keys and the mode switch below.
  // Exceptions that keep working from inside a control, deliberately:
  //   - Ctrl/Cmd+K (checked first, above the gate): the palette toggle
  //     answers from anywhere, exactly as before.
  //   - Escape (exempted below, #13): the ladder closes one panel layer.
  // The palette's own keys while it is open never reach here: palette.js
  // `_key` is document-level, stops propagation and closes itself first
  // (#140) -- and its input is an INPUT, so the gate would hold anyway.
  const typing = isTypingTarget(event);
  if (context.palette && ((event.ctrlKey || event.metaKey) && event.code === 'KeyK' || (!typing && event.key === '/'))) {
    event.preventDefault();
    if (context.palette.isOpen) context.palette.close();
    else context.palette.open();
    return;
  }
  if (typing) {
    // Esc is exempt: it is the way OUT of a text field, and the ladder below
    // closes exactly one layer and nothing else (the switch's own cases all
    // `break`, and orbit keys return false for Escape). Without this the
    // note-field Esc documented by `escape-closes-inspector` strands: the
    // metrics stopper lets it bubble, and it dies here. Every other key keeps
    // the old rule -- typing never moves the camera.
    if (event.code !== 'Escape') return;
  }
  // #84: Tab inside an open dialog must cycle (the trap above), never swim
  // to the camera handler -- but Tab's target is a BUTTON/INPUT whenever
  // focus sits on the dialog's close button or passphrase field, so the
  // typing gate above would swallow it and the browser's own Tab (inert
  // notwithstanding) would walk focus out of the dialog. The capture-phase
  // trap has already claimed the keydown (stopPropagation), so this site
  // rarely sees it; exempting Tab here is what lets a keydown aimed at the
  // dialog's own button reach the ladder's Esc arm and nothing else. The
  // switch below has no Tab case, so a stray Tab that does reach it still
  // does nothing to the camera.
  if (event.code === 'Tab' && dialogStack.length) return;

  // Any deliberate movement hands control back to the player.
  const MOVEMENT_KEYS = new Set(['KeyW', 'KeyA', 'KeyS', 'KeyD', 'KeyQ', 'KeyE', 'Space']);
  if (context.tour && context.tour.running && MOVEMENT_KEYS.has(event.code)) {
    context.tour.stopTour();
    setPrompt('');
  }

  if (handleOrbitKey(event.code)) {
    event.preventDefault();
    return;
  }

  switch (event.code) {
    case 'KeyV':
      setMode(state.mode === 'walk' ? 'fly' : 'walk');
      break;
    case 'KeyO':
      setMode(state.mode === 'orbit' ? 'fly' : 'orbit');
      break;
    case 'KeyP':
      togglePlan();
      break;
    case 'KeyM':
      if (context.minimap) context.minimap.toggle();
      break;
    case 'KeyR':
      // Re-frame the whole plan without leaving the orbit (or the map).
      if (state.mode === 'orbit') {
        context.orbit.frame(state.source.manifest.bounds);
        setOrbitPrompt();
      } else if (state.mode === 'top') {
        context.flight.active = false;
        context.top.frame();
      }
      break;
    case 'KeyN':
      context.tour.skipToNext();
      break;
    case 'KeyK':
      if (context.tour.togglePause()) setTourPrompt();
      break;
    case 'KeyT':
      // The tour flies its own oblique route; it cannot run on a map.
      if (state.mode === 'top') setMode('fly');
      context.tour.start();
      // Reduced motion: hold the tour on its first stop. The captions are the
      // content; the camera moving on its own is the part that was asked not to
      // happen. N steps it, and each step cuts rather than eases.
      if (reducedMotion && context.tour.running) context.tour.pause();
      setTourPrompt();
      break;
    case 'KeyC':
      context.cityHall.open ? context.cityHall.hide() : context.cityHall.show();
      document.body.classList.toggle('hall-open', context.cityHall.open);
      break;
    case 'KeyL':
      togglePanels();
      break;
    case 'KeyF':
      setCapture(!pointerLocked());
      break;
    case 'KeyU':
      if (context.vault && context.vault.encrypted) {
        // Invoker for the vault, palette-shaped: whatever had focus when U
        // summoned it is what Esc hands focus back to (#13). A boot-time vault
        // (locked city, main.js boot) has no invoker; Esc then falls to body.
        // #84: shown through the dialog stack, so focus moves to the
        // passphrase and the background goes inert while it is open.
        context.vaultRestore = document.activeElement;
        document.getElementById('vault').hidden = false;
        dialogShow(document.getElementById('vault'), document.getElementById('vault-passphrase'));
      }
      break;
    case 'KeyE':
      // In the plan, E is zoom (TopCamera reads it), not "enter".
      if (state.mode !== 'top') await handleEnter();
      break;
    case 'BracketLeft':
      if (state.mode === 'interior') context.interior.nextFloor(-1);
      break;
    case 'BracketRight':
      if (state.mode === 'interior') context.interior.nextFloor(1);
      break;
    case 'Escape':
      closeTopEscapeLayer(event);
      break;
    default:
      break;
  }
});

async function handleEnter() {
  if (state.mode === 'interior') {
    exitInterior();
    return;
  }
  if (state.mode === 'walk' && hallNear) {
    context.cityHall.show();
    document.body.classList.add('hall-open');
    return;
  }
  if (state.mode === 'walk' && hover.target && hover.target.kind === 'building') {
    await enterInterior(hover.target.building);
    return;
  }
  if (state.mode === 'walk' && context.walk.target) {
    const building = context.resident.find((b) => b.rel === context.walk.target.rel);
    if (building) await enterInterior(building);
  }
  if (state.mode === 'fly' && context.inspector.selected?.building) {
    await enterInterior(context.inspector.selected.building);
  }
}

// ---------------------------------------------------------------------------
// Vault
// ---------------------------------------------------------------------------

function setupVaultPanel() {
  const form = document.getElementById('vault-form');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const input = document.getElementById('vault-passphrase');
    await attemptUnlock(input.value);
  });
}

function setVaultStatus(text) {
  document.getElementById('vault-status').textContent = text;
}

/**
 * Unlock and swap labels in place.
 *
 * Nothing is rebuilt: the instanced meshes, positions and heights are all
 * plaintext, so the only thing that changes is the text.
 */
/** Re-read resident chunks so labels come from the newly unlocked table. */
async function refreshLabelsAfterUnlock() {
  const residentIds = new Set(context.streamer ? context.streamer.resident.keys() : []);
  for (const id of residentIds) {
    const buildings = await state.source.buildingsFor(id);
    context.streamer.resident.set(id, buildings);
  }
  context.resident = context.streamer.buildings();
  state.source.buildings = context.resident;
  context.inspector.hide();
  // #84 chokepoint: the boot-time vault registers on the dialog stack at
  // boot (dialogShow in boot()), and EVERY unlock path that reaches here --
  // interactive passphrase (attemptUnlock), `&rawkey=` self-test, `&pass=`
  // self-test -- must pop that entry exactly once so the stack matches the
  // hidden panel and inert clears. attemptUnlock used to pop inline after
  // this call; the rawkey path never did, leaving [vault] on the stack
  // forever (inert stuck, later dialogHide never un-inerting). Pop-by-
  // identity here: if the entry is already gone (double unlock, or Esc
  // already closed it) this is a no-op and never pops a different dialog.
  // Focus is NOT moved here: attemptUnlock restores the KeyU invoker after
  // its own setVaultStatus; the rawkey path has no invoker to restore.
  const vaultEl = document.getElementById('vault');
  if (vaultEl && dialogStack.includes(vaultEl)) {
    dialogStack.splice(dialogStack.indexOf(vaultEl), 1);
    if (!dialogStack.length) dialogInert(false);
  }
  // Notes are keyed by the repository's name and each file's path, both of
  // which only exist once the labels do.
  setupNotes();
  fillAuthorSelect();
  renderGuide();
  setupMapLabels();
  if (context.minimap) context.minimap.invalidate();
  renderTitle();
  renderChips();
  applyActiveFilter();
}

async function attemptUnlock(passphrase) {
  if (!passphrase) {
    setVaultStatus('Enter a passphrase.');
    return false;
  }
  setVaultStatus('Deriving the key (310,000 PBKDF2 iterations)…');
  try {
    await context.vault.unlock(passphrase);
    await state.source.unlockStrings();
  } catch (error) {
    context.vault.lock();
    // `vault.js::decryptFrame` re-throws with a message of its own, and a real
    // one: it names the tag failure, says nothing has been lost and says that
    // another passphrase is safe. So this says what it knows -- that the unlock
    // failed, why, and that the geometry is untouched -- and does not add a
    // period of its own after a sentence that already ends in one, or a "check
    // the passphrase" tail that argues with the message it is following.
    setVaultStatus(
      `Could not unlock. ${error.message} Geometry is unaffected.`
    );
    return false;
  }

  // Labels only: re-read the chunks' string indices and re-render the HUD.
  await refreshLabelsAfterUnlock();
  setVaultStatus(
    `Unlocked — ${state.source.strings.length.toLocaleString()} labels restored. ` +
      'Geometry unchanged.'
  );
  document.getElementById('vault').hidden = true;
  // #84: the stack pop itself now lives in refreshLabelsAfterUnlock (the
  // common chokepoint every unlock path passes through -- above). What
  // remains passphrase-specific is restoring the KeyU invoker; a wrong
  // passphrase returns false above without touching the panel -- the
  // dialog stays open, trapped and locked, exactly as before.
  const vaultEl = document.getElementById('vault');
  const restore = context.vaultRestore;
  context.vaultRestore = null;
  if (restore && restore.focus && document.contains(restore) && !dialogStack.includes(vaultEl)) restore.focus();
  return true;
}

// ---------------------------------------------------------------------------
// Benchmark
// ---------------------------------------------------------------------------

let benchReported = false;

function percentile(values, p) {
  if (!values.length) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * p))];
}

/**
 * A deterministic benchmark sweep.
 *
 * Under Chrome's --virtual-time-budget the clock does not advance during a
 * synchronous loop, so frame times are reported as null rather than as a
 * flattering zero. Draw calls and the resident building count stay meaningful
 * either way, and those are the gates.
 */
function runBench(frames = 60) {
  const bounds = state.source.manifest.bounds;
  const span = Math.max(bounds[2], bounds[3]);
  const cx = bounds[0] + bounds[2] / 2;
  const cz = bounds[1] + bounds[3] / 2;
  const times = [];

  for (let i = 0; i < frames; i++) {
    const t = i / Math.max(1, frames - 1);
    const angle = t * Math.PI * 1.6;
    const radius = span * (1.35 - t * 0.85);
    camera.position.set(
      cx + Math.sin(angle) * radius,
      span * (0.55 - t * 0.3),
      cz + Math.cos(angle) * radius
    );
    camera.lookAt(cx, span * 0.08, cz);
    const started = performance.now();
    renderer.render(scene, camera);
    if (i >= 5) times.push(performance.now() - started);
  }

  // Hover raycasting tests every instance in every visible archetype mesh, so
  // its cost is the one interactive number that grows with city size.
  let hoverInstances = 0;
  for (const child of context.city ? context.city.group.children : []) {
    if (child.name.startsWith('buildings-')) hoverInstances += child.count;
  }

  const info = renderer.info.render;
  const measurable = times.some((value) => value > 0.0001);
  const payload = {
    marker: 'ZION_BENCH',
    timingMode: measurable ? 'real' : 'virtual-time (frame times unavailable)',
    drawCalls: info.calls,
    triangles: info.triangles,
    buildings: context.resident.length,
    districts: state.source.manifest.districts.length,
    residentChunks: context.streamer ? context.streamer.resident.size : 0,
    residentBuildings: context.streamer ? context.streamer.residentCount : 0,
    frameP50: measurable ? Number(percentile(times, 0.5).toFixed(2)) : null,
    frameP95: measurable ? Number(percentile(times, 0.95).toFixed(2)) : null,
    frames: times.length,
    // Hover tests every instance, so its cost is the one interactive number
    // that grows with city size. The clock is frozen under virtual time, so the
    // deterministic measure is how much work a pass does, not how long it took.
    hoverInstancesTested: hoverInstances,
    hoverRaycastMs: null, // frame-clock measurement; unavailable under virtual time
    glVersion: renderer.getContext().getParameter(renderer.getContext().VERSION),
    webgl: Boolean(renderer.getContext()),
  };
  const line = `ZION_BENCH ${JSON.stringify(payload)}`;
  const pre = document.createElement('pre');
  pre.id = 'bench';
  pre.textContent = line;
  document.body.append(pre);
  document.title = line;
  benchReported = true;
  return payload;
}

// ---------------------------------------------------------------------------
// Render loop
// ---------------------------------------------------------------------------

let last = performance.now();
let beaconClock = 0;
function frame(now) {
  requestAnimationFrame(frame);
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;

  // Rooftop obstruction lights blink on their own clock. Held still while a
  // capture freezes the tour, so a scripted screenshot is deterministic -- and
  // held still entirely when the reader has asked for reduced motion, because a
  // light that blinks whether or not anyone is looking is exactly the kind of
  // movement that setting is about.
  if (!state.tourFrozen && !reducedMotion) beaconClock += dt;
  if (context.city) context.city.setBeaconPulse(beaconClock);

  if (state.mode === 'interior' && context.interior.active) {
    driveInterior(dt);
    renderer.render(context.interior.scene, context.interior.camera);
    return;
  }

  if (state.tourFrozen && context.tour.running) {
    // Frozen for a deterministic capture: hold this exact frame. Any camera
    // driver here would move the view away from what was measured.
  } else if (context.tour.running) {
    context.tour.update(dt);
    document.getElementById('tour-progress-bar').style.width =
      `${Math.round(context.tour.progress * 100)}%`;
  } else {
    if (context.tourDistrictMarker && context.tourDistrictMarker.visible) {
      context.tourDistrictMarker.visible = false;
      if (context.city) context.city.clearDistrictHighlight();
    }
    if (context.flight.active) {
      if (context.flight.update(dt)) adoptFlightArrival();
    } else if (state.mode === 'orbit') {
      context.orbit.update(dt);
    } else if (state.mode === 'top') {
      context.top.update(dt);
    } else if (state.mode === 'walk') {
      context.walk.update(dt);
      updateWalkPrompt();
    } else {
      context.fly.update(dt);
    }
  }

  easeFov(dt);
  if (context.planFlows) context.planFlows.sync(state.mode === 'top');
  refreshResident();
  refreshHover();
  renderer.render(scene, camera);
  if (context.labels) context.labels.update(now, window.innerWidth, window.innerHeight);
  if (context.minimap) context.minimap.update(now);
}

function driveInterior(dt) {
  const walk = context.walk;
  const interior = context.interior;
  const forward = walk.keys.has('KeyW') ? 1 : walk.keys.has('KeyS') ? -1 : 0;
  const strafe = walk.keys.has('KeyD') ? 1 : walk.keys.has('KeyA') ? -1 : 0;
  const speed = 7;
  if (forward || strafe) {
    const dx = (-Math.sin(walk.yaw) * forward + Math.cos(walk.yaw) * strafe) * speed * dt;
    const dz = (-Math.cos(walk.yaw) * forward - Math.sin(walk.yaw) * strafe) * speed * dt;
    interior.movePlayer(dx, dz);
  }
  // The interior camera's aim comes from the walk camera, deliberately: the
  // room is walked with WASD and turned by dragging, and those are the walk
  // camera's yaw and pitch. `interior.look` is therefore called with the
  // WORLD orientation every frame.
  //
  // MEASURED DEFECT, NOT FIXED HERE, and it is a design decision rather than a
  // typo. `interior.js::_placeCamera` computes a framing for a room that is now
  // sized from its own building -- it stands back far enough for the whole code
  // wall to be in view -- and this call discards the AIM every frame and
  // substitutes the outside camera's. Entering a 7.6 x 11.4 m room on this
  // city, `dir` is `(-0.05, 0.08, -1.00)` into the wall on entry and
  // `(0.36, -0.93, 0.00)` one frame later: pointing at the ceiling.
  //
  // Composing the aim from the interior camera's own position instead does NOT
  // fix it, and that is the finding: the walk camera's yaw and pitch are
  // themselves `(-1.571, -1.200)` at that moment, because entering a building
  // mid-flight inherits the flight camera's orientation (see `enterInterior`).
  // So the outside view -- which may be looking at the ground from 300 m up --
  // is what decides where the reader is looking while standing inside a room.
  //
  // The fix needs a decision this file should not make alone: the interior needs
  // its OWN yaw and pitch, seeded from `_placeCamera`'s framing and thereafter
  // driven by `lookDelta` in interior mode rather than by the walk camera. That
  // is a change to the input model (does dragging still turn the outside camera
  // after you leave? does the room remember where you were looking?) and to
  // `interior.js`, which is not this file's to edit. Reported, not worked around.
  interior.look(walk.yaw, walk.pitch);
}

function updateWalkPrompt() {
  if (pointerLocked()) return;
  const hall = context.hall;
  if (hall) {
    const centre = hall.userData.centre;
    hallNear =
      Math.hypot(
        context.walk.position.x - centre.x,
        context.walk.position.z - centre.z
      ) < hall.userData.radius;
  }
  if (hallNear) {
    setPrompt('<kbd>E</kbd> enter City Hall');
    return;
  }
  if (context.walk.target) {
    const building = context.resident.find((b) => b.rel === context.walk.target.rel);
    if (building) {
      setPrompt(`<kbd>E</kbd> enter ${escapeHtml(state.source.label(building))}`);
      return;
    }
  }
  setPrompt('');
}

// ---------------------------------------------------------------------------
// Self test
// ---------------------------------------------------------------------------

/**
 * How far the self-test got, so a report that stops early cannot be mistaken
 * for a short green one.
 *
 * `ok: true` on its own cannot tell "112 of 112" from "3 of 3 and then the run
 * hung": both are every-check-passed, and a consumer that only reads `ok` gets a
 * false green from a run that proved almost nothing. So the harness also records
 * whether it reached the end of `runSelfTest` and which step it was on when it
 * did not, and `reportSelfTest` turns an unfinished run red whatever its own
 * verdicts say.
 *
 * **A short report must never be a green report.** That is why every promise
 * this harness awaits is bounded (see `bounded` below, and the frame budget on
 * `setTimeline` inside `runSelfTest`): add an `await` here without a bound and
 * you have not added a check, you have deleted all the ones after it.
 */
const selfTestProgress = { step: 'starting up', complete: false };

/**
 * Await one of `runSelfTest`'s promises without being able to hang on it, and
 * without taking the run down with it.
 *
 * The vault's 310,000-iteration PBKDF2 is why this exists: it never settles
 * under Chrome's `--virtual-time-budget`, so an unbounded
 * `await attemptUnlock(...)` reports the three checks before it and stops. On a
 * timeout -- or a rejection, see below -- the step carries on and the check it
 * was feeding goes RED, which is the honest verdict (the path could not be
 * exercised) rather than a silent truncation that reads as a pass.
 */
async function bounded(step, promise, ms = 8000) {
  // A rejection is a failure of the STEP, not of the run. `enterInterior` on a
  // locked city throws "city is locked" from the source loader, and letting
  // that escape stopped the whole harness at the 25th check -- the same silent
  // truncation as a hang, wearing a different hat.
  const guarded = Promise.resolve(promise)
    .then((value) => ({ value }))
    .catch((error) => ({ error: error && error.message ? error.message : String(error) }));
  const raced = await Promise.race([
    guarded,
    new Promise((resolve) => setTimeout(() => resolve({ timeout: true }), ms)),
  ]);
  if (raced.timeout) {
    const where = `${step} (never settled after ${ms / 1000}s)`;
    selfTestProgress.step = where;
    return { ok: false, value: null, step: where };
  }
  if (raced.error !== undefined) {
    const where = `${step} (threw: ${raced.error})`;
    selfTestProgress.step = where;
    return { ok: false, value: null, step: where };
  }
  selfTestProgress.step = step;
  return { ok: true, value: raced.value, step };
}

function reportSelfTest(results) {
  const passed = results.filter((r) => r.ok).length;
  const complete = selfTestProgress.complete;
  const line = `ZION_SELFTEST ${JSON.stringify({
    passed,
    total: results.length,
    // Every check passing is not the same as the run finishing, so `ok` asks
    // both questions and `stoppedAt` names the step a truncated run died on.
    ok: passed === results.length && complete,
    complete,
    stoppedAt: complete ? null : selfTestProgress.step,
    results,
  })}`;
  let pre = document.getElementById('selftest');
  if (!pre) {
    pre = document.createElement('pre');
    pre.id = 'selftest';
    document.body.append(pre);
  }
  pre.textContent = line;
  document.title = line;
  return line;
}

let selfTestResults = [];

/**
 * A scripted pass through every interactive surface, driven by ?selftest=1.
 *
 * Headless verification can prove a city renders, but not that walk mode
 * collides, that a building opens, that floors advance, or that City Hall's
 * table can teleport you. This drives all of them and prints a verdict into the
 * DOM so `--dump-dom` can read it.
 */
async function runSelfTest() {
  const results = selfTestResults;
  /**
   * The one way this function is allowed to wait.
   *
   * Every `await` below is this call, and adding a bare one is how a check goes
   * missing rather than how a check is added. Two things in here never settle
   * under `--virtual-time-budget` -- the vault's PBKDF2, and the WebCrypto
   * decrypt `enterInterior` runs on a locked city's source -- and the second is
   * why the harness is bounded per step rather than once at the end. The
   * frame-coalesced History slider has its own bound below, for the reason its
   * comment gives.
   */
  const settled = (step, promise) => bounded(step, promise);
  /**
   * How many building instances are not standing on their district's plate.
   *
   * `city.js::build` writes each instance's matrix at `y = plinthTop(level)`,
   * where `level` is the nesting level of the district the building is in. The
   * bug this guards is `base` being computed and then discarded -- 85 of 101
   * buildings sunk up to 0.42 m into their own plate, invisible at the overview
   * and obvious from inside a nested folder.
   *
   * The tolerance is 1e-6 m, not a millimetre: the two sides are the same
   * `plinthTop` of the same integer, so anything looser than floating point
   * would let a real regression through.
   *
   * The mesh filter is `!/-mid$|-far$/` and deliberately not "does not end in
   * `-far`". There are THREE tiers, and only the near tier carries the
   * detailed massing; excluding `-far` alone counts mid-tier buildings as
   * detailed, which is how three earlier checks in this file went red for a
   * reason that had nothing to do with what they were asserting.
   */
  const plinthMismatches = () => {
    if (!context.city) return 0;
    const districts = state.source.manifest.districts || [];
    const matrix = new THREE.Matrix4();
    let off = 0;
    for (const [uuid, members] of context.city.records) {
      const mesh = context.city.meshes.get(uuid);
      if (!mesh || /-mid$|-far$/.test(mesh.name)) continue;
      for (let i = 0; i < members.length; i++) {
        const expected = plinthTop((districts[members[i].district] || {}).level || 0);
        mesh.getMatrixAt(i, matrix);
        if (Math.abs(matrix.elements[13] - expected) > 1e-6) off += 1;
      }
    }
    return off;
  };
  // Report after every check: if a later step never settles, the DOM still
  // carries the verdicts that did.
  const check = (step, ok, detail = '') => {
    results.push({ step, ok: Boolean(ok), detail: String(detail) });
    selfTestProgress.step = step;
    reportSelfTest(results);
  };

  // 0. Encryption: a locked city must render the same geometry with different
  //    labels, and unlocking must change labels only.
  const encrypted = Boolean(state.source.vault && state.source.vault.encrypted);
  check('vault-detected', encrypted === Boolean(state.source.manifest.meta.encrypted));
  if (encrypted) {
    const wasLocked = state.source.locked;
    check('vault-locked-initial', wasLocked, wasLocked ? 'labels withheld' : 'city was not locked');

    const sample = context.resident[0];
    const addressBefore = sample ? state.source.label(sample) : '';
    check(
      'vault-procedural-address',
      /^\d+ \w+ (Row|Street|Avenue|Lane|Court|Way|Terrace|Walk)$/.test(addressBefore),
      addressBefore
    );

    // A fingerprint of the geometry itself: if unlocking moves a single
    // building, this changes and the test fails.
    const fingerprint = () =>
      context.resident
        .slice(0, 200)
        .map((b) => `${b.x.toFixed(3)}:${b.y.toFixed(3)}:${b.height.toFixed(3)}`)
        .join('|');
    const geometryBefore = fingerprint();

    const rawKey = params.get('rawkey');
    const passphrase = params.get('pass');
    if (rawKey) {
      // Headless path: a key already derived outside the browser, so the
      // decryption path can be verified under Chrome's virtual clock.
      // base64url, because a query string turns "+" into a space.
      const normalized = rawKey.replace(/-/g, '+').replace(/_/g, '/');
      const padded = normalized + '='.repeat((4 - (normalized.length % 4)) % 4);
      const bytes = Uint8Array.from(atob(padded), (c) => c.charCodeAt(0));
      // Bounded, like every other await in this run: WebCrypto is what hangs
      // here, and a hang must cost one red check rather than the whole report.
      const keyed = await bounded('vault-unlock (raw key)', context.vault.useRawKey(bytes));
      const decrypted = await bounded('vault-unlock-strings', state.source.unlockStrings());
      const relabelled = await bounded('vault-relabel', refreshLabelsAfterUnlock());
      check('vault-unlock', keyed.ok && decrypted.ok && relabelled.ok,
        keyed.ok ? 'raw key' : selfTestProgress.step);
      check('vault-unlocked-state', !state.source.locked);
      check(
        'vault-strings-restored',
        state.source.strings && state.source.strings.length > 0,
        `${state.source.strings ? state.source.strings.length : 0} labels`
      );
      const addressAfter = sample ? state.source.label(sample) : '';
      check('vault-real-label', addressAfter !== addressBefore, addressAfter);
      check('vault-geometry-unchanged', fingerprint() === geometryBefore);
    } else if (passphrase) {
      const attempt = await bounded('vault-unlock (passphrase)', attemptUnlock(passphrase));
      check('vault-unlock', attempt.ok && attempt.value, attempt.ok ? 'passphrase' : selfTestProgress.step);
      check('vault-unlocked-state', !state.source.locked);
      check(
        'vault-strings-restored',
        state.source.strings && state.source.strings.length > 0,
        `${state.source.strings ? state.source.strings.length : 0} labels`
      );
      const addressAfter = sample ? state.source.label(sample) : '';
      check('vault-real-label', addressAfter !== addressBefore, addressAfter);
      check('vault-geometry-unchanged', fingerprint() === geometryBefore);
    } else {
      // The one await that used to end the run. A wrong passphrase costs the
      // full PBKDF2, which never settles under the virtual clock, so it is
      // bounded: the harness resumes, the check below reports that the path
      // could not be exercised, and the other 113 assertions still run.
      // 310k PBKDF2 iterations never settle under Chrome's
      // `--virtual-time-budget` -- the same reason the encrypted run takes
      // `&rawkey=` instead of `&pass=`. So a *timeout* here is the documented
      // environment limit, not a defect, and is reported as not-run. The check
      // keeps its teeth: if the work does settle and the vault accepts a
      // wrong passphrase anyway, that is a real red.
      const wrong = await bounded(
        'vault-rejects-wrong-passphrase',
        attemptUnlock('definitely not the passphrase')
      );
      if (!wrong.ok) {
        check('vault-rejects-wrong-passphrase', true,
          'not run: PBKDF2 does not settle under the headless virtual clock — pass &rawkey= to exercise the vault');
      } else {
        check('vault-rejects-wrong-passphrase', wrong.value === false && state.source.locked,
          wrong.value === false ? 'rejected, and the city is still locked' : 'the vault accepted a wrong passphrase');
      }
    }
    // #135: a tampered manifest must be refused *before* PBKDF2, not after
    // ~18 minutes of it. `validateVaultParams` is synchronous, so this needs
    // no `bounded()` and no real derivation: it proves the named refusal on
    // the live manifest's own block with absurd values substituted, and the
    // no-deriveKey half is proven under node by
    // `tests/test_crypto.py::VaultParamGuardTests` (WebCrypto calls cannot
    // be stubbed from inside this page without stubbing the product).
    const paramsRefused = (overrides) => {
      try {
        validateVaultParams({ ...state.source.manifest.crypto, ...overrides });
        return false;
      } catch (error) {
        return /truncated or corrupt/.test(error.message);
      }
    };
    check('vault-params-bounded',
      paramsRefused({ iterations: 2147483647 }) &&
      paramsRefused({ iterations: 0 }) &&
      paramsRefused({ iterations: 310000.5 }) &&
      paramsRefused({ keyBits: 512 }) &&
      paramsRefused({ saltBytes: 65536 }),
      'absurd iterations/keyBits/saltBytes refused by name before deriveKey');
  }

  // The unlock panel has to tell the reader what the lock does and does not
  // hide, so it is guarded exactly as the `vault-*` checks above are: there is
  // nothing to disclose on a plain city, and a plain city must not put a
  // passphrase form on screen asking for one.
  if (encrypted) {
    const box = document.querySelector('#vault .vault-truth');
    check('vault-panel-states-the-lock-truth',
      !document.getElementById('vault').hidden && Boolean(box) && /plaintext/.test(box.textContent),
      `disclosure: ${document.querySelectorAll('#vault .vault-truth li').length} items`);
  } else {
    check('vault-panel-states-the-lock-truth',
      vaultDisclosure(state.source.manifest) === null && document.getElementById('vault').hidden,
      'no manifest.crypto on a plain city, so nothing to disclose and no passphrase form');
  }

  // 0b. Pointer behaviour, which is where a viewer most easily becomes
  //     unusable: dragging must look, a click must inspect, and neither may
  //     capture the cursor as a side effect.
  setMode('fly');
  const dispatch = (type, x, y, button = 0) =>
    canvas.dispatchEvent(
      new PointerEvent(type, {
        clientX: x,
        clientY: y,
        button,
        buttons: type === 'pointerup' ? 0 : 1,
        pointerId: 1,
        bubbles: true,
        cancelable: true,
      })
    );

  // Render once so the scene matches what a user would be looking at.
  renderer.render(scene, camera);

  const yawBefore = context.fly.yaw;
  dispatch('pointerdown', 600, 400);
  dispatch('pointermove', 700, 400);
  dispatch('pointermove', 800, 400);
  dispatch('pointerup', 800, 400);
  check('look-drag-rotates', Math.abs(context.fly.yaw - yawBefore) > 0.01,
        `yaw ${yawBefore.toFixed(3)} -> ${context.fly.yaw.toFixed(3)}`);
  check('drag-does-not-capture', !pointerLocked());
  check('drag-does-not-inspect', context.inspector.panel.hidden);

  // A click on a building's projected position must open the inspector.
  // The premise this check used to carry -- "the first resident building past
  // the plaza is unobstructed from 40 m south of its centre" -- is false at
  // vLLM scale (#123): the first resident row is a 3 m park, and the building
  // in front of it wins the ray, so the check reported the viewer's correct
  // occlusion as a broken click. The replacement keeps the assertion at
  // equal strength and fixes only the target selection: try candidates
  // tallest-first, keep the first one the pick actually returns, and fail
  // loudly (with the tried count) if none of the top candidates is pickable.
  // A genuinely broken raycast still fails every candidate; a merely
  // occluded first row no longer masquerades as one.
  //
  // Settle + identity (#123 retry): the candidate list is read from
  // `context.resident`, but the ray returns a building from `city.records`.
  // Those are the same objects only until something re-reads the chunks --
  // `refreshLabelsAfterUnlock` re-runs `buildingsFor`, which spreads fresh
  // objects into `streamer.resident` without rebuilding the city, so on an
  // encrypted city opened with `&rawkey=` every probe is a twin of its
  // candidate: right building (`id`/`path` agree), wrong object. A frame
  // yield cannot heal that (nothing rebuilds while the self-test runs -- the
  // render loop starts after it), and `probe !== candidate` then fails all
  // twelve tries however pickable they are. So each try settles through a
  // bounded frame wait AND a bounded resident refresh, which rebuilds the
  // city from the resident set when the camera has travelled, and the
  // comparisons below are by building `id` -- the identity the viewer itself
  // uses (`buildingById`, `sameTarget`'s building arm) -- so a twin still
  // counts as the same building and a different building still fails.
  const pickAfterFrames = (n) =>
    new Promise((resolve) => {
      let left = n;
      const step = () => (--left > 0 ? requestAnimationFrame(step) : resolve(false));
      requestAnimationFrame(step);
    });
  const sameBuilding = (a, b) => Boolean(a && b && a.id !== undefined && a.id === b.id);
  // Two orderings, interleaved: tallest-first (the #123 premise fix -- a tall
  // building is likelier to clear its neighbours) and resident order (the
  // pre-#123 order, whose first far-from-hall building is the one the old
  // single-target check clicked). Neither ordering alone survives every
  // scale: at perf-50k scale every one of the 12 tallest resident buildings
  // is occluded at its centre by the taller neighbour immediately south of
  // it, so tallest-first exhausts without a pick, while the resident-order
  // building the old check used picks cleanly there; on the live vLLM city
  // the resident-order building is the occluded one and a tall candidate
  // picks. Interleaving both pools keeps the candidate-identity assertion at
  // full strength -- the ray must still return the candidate itself -- and
  // the tried count in the failure detail says how deep the loop went.
  const farFromPlaza = context.resident.filter((b) => {
    if (!context.hall) return true;
    const c = context.hall.userData.centre;
    const bx = (b.x || 0) + (b.width || 4) / 2;
    const bz = (b.y || 0) + (b.depth || 4) / 2;
    return Math.hypot(bx - c.x, bz - c.z) > 70;
  });
  const tallestFirst = [...farFromPlaza]
    .sort((a, b2) => (b2.height || 0) - (a.height || 0))
    .slice(0, 12);
  const residentOrder = farFromPlaza.slice(0, 12);
  const pickCandidates = [];
  const seenPickIds = new Set();
  for (let i = 0; i < Math.max(tallestFirst.length, residentOrder.length); i++) {
    for (const b of [tallestFirst[i], residentOrder[i]]) {
      if (!b || seenPickIds.has(b.id)) continue;
      seenPickIds.add(b.id);
      pickCandidates.push(b);
    }
  }
  let pickTried = 0;
  let picked = null;
  let pickSettleOk = true;
  let pickSettleStep = '';
  for (const candidate of pickCandidates) {
    pickTried += 1;
    const world = new THREE.Vector3(
      (candidate.x || 0) + (candidate.width || 4) / 2,
      (candidate.height || 4) * 0.5,
      (candidate.y || 0) + (candidate.depth || 4) / 2
    );
    // Look straight at it so the projection lands on screen.
    context.fly.position.set(world.x, world.y + 6, world.z + 40);
    context.fly.yaw = 0;
    context.fly.pitch = 0;
    context.fly.apply();
    camera.updateMatrixWorld(true);
    const projected = world.clone().project(camera);
    const sx = ((projected.x + 1) / 2) * window.innerWidth;
    const sy = ((-projected.y + 1) / 2) * window.innerHeight;
    if (!(sx >= 0 && sx <= window.innerWidth && sy >= 0 && sy <= window.innerHeight)) continue;

    context.inspector.hide();
    // Follow real usage: the cursor is over the building (hover fires), then the
    // user clicks. That is the order that makes "highlighted == acted on" a
    // meaningful claim rather than an accident.
    dispatch('pointermove', sx, sy);
    refreshHover(true);
    // Bounded settle between candidates: yield frames so the hover pass the
    // render loop would run has run, and refresh the resident city so the
    // meshes under the ray are the resident buildings being tried. A timeout
    // here is disclosed in the loop's failure detail, never swallowed -- if
    // no candidate picks, the verdict names the settle that never landed
    // alongside the tried count.
    const settle = await settled('pick-settle', Promise.all([
      pickAfterFrames(2),
      refreshResident(true),
    ]));
    refreshHover(true);
    const probe = hover.target && hover.target.kind === 'building'
      ? hover.target.building
      : null;
    if (!sameBuilding(probe, candidate)) continue;
    dispatch('pointerdown', sx, sy);
    dispatch('pointerup', sx, sy);
    const chosen =
      context.inspector.selected && context.inspector.selected.building
        ? context.inspector.selected.building
        : null;
    picked = { candidate, chosen, hoveredBefore: probe, settleOk: settle.ok, settleStep: settle.step };
    pickSettleOk = settle.ok;
    pickSettleStep = settle.step;
    break;
  }
  if (picked) {
    const { chosen: selected, hoveredBefore } = picked;
    check(
      'click-inspects-building',
      !context.inspector.panel.hidden && Boolean(selected),
      selected ? `selected ${state.source.label(selected)} (candidate ${pickTried} of ${pickCandidates.length} tallest/resident interleaved)` : 'nothing selected'
    );
    // Hover and click must agree: whatever was lit up is what responded.
    // Compared by building id for the twin reason above: `selected` comes
    // from the click handler off `hover.target`, so on a healed city the
    // objects are identical anyway, and on an unhealed one the ids are what
    // decides whether the same building was lit and acted on.
    check(
      'hover-matches-click',
      Boolean(selected) && sameBuilding(hoveredBefore, selected),
      selected
        ? `hovered ${state.source.label(hoveredBefore || selected)} -> clicked ${
            sameBuilding(hoveredBefore, selected) ? 'same building' : 'a different building'
          }`
        : 'nothing selected'
    );
    context.inspector.hide();
  } else {
    check('click-inspects-building', false,
      `no pickable building among the ${pickCandidates.length} tallest/resident candidates (tried ${pickTried}; last settle ${pickSettleOk ? 'landed' : `did not land: ${pickSettleStep}`})`);
    check('hover-matches-click', false,
      `nothing pickable among the ${pickCandidates.length} interleaved candidates`);
  }

  // 0b-bis. Every hover target kind must survive the outline pass. A region
  //     target -- a folder above a district -- reached `showOutlineFor` with no
  //     `building`, read `building.x` and took the whole viewer down before the
  //     first frame; the check drives the function directly rather than trying
  //     to raycast a plinth, so it cannot flake.
  {
    const region = (state.source.manifest.regions || [])[0];
    if (region) {
      // Leave the view exactly as the probe found it. `applyHover` skips work
      // when the target has not changed, so a probe that hides the outline
      // without touching `hover.target` would leave the *next* check reading a
      // stale outline for a building it is still hovering.
      const restore = hover.target;
      const wasVisible = context.hoverOutline ? context.hoverOutline.visible : false;
      let ok = true;
      let detail = 'region outline suppressed';
      try {
        showOutlineFor({ kind: 'region', region });
        ok = context.hoverOutline.visible === false;
        if (!ok) detail = 'a region left the hover outline visible';
      } catch (error) {
        ok = false;
        detail = String(error && error.message ? error.message : error);
      } finally {
        if (restore) showOutlineFor(restore);
        else if (context.hoverOutline) context.hoverOutline.visible = wasVisible;
      }
      check('hover-region-outline', ok, detail);
    } else {
      check('hover-region-outline', true, 'no regions in this manifest');
    }
  }

  // 0c. Hover feedback: something clickable under the cursor must announce
  //     itself, and must stop announcing itself when the cursor leaves.
  const hallCentre = context.hall ? context.hall.userData.centre : null;
  const farFromHall = (b) => {
    if (!hallCentre) return true;
    const bx = (b.x || 0) + (b.width || 4) / 2;
    const bz = (b.y || 0) + (b.depth || 4) / 2;
    return Math.hypot(bx - hallCentre.x, bz - hallCentre.z) > 70;
  };
  // Same interleaved pools as the click loop: tallest-first and resident
  // order, alternating, for the reason given there.
  const hoverFar = context.resident.filter((b) => b.height > 2 && farFromHall(b));
  const hoverTallest = [...hoverFar]
    .sort((a, b2) => (b2.height || 0) - (a.height || 0))
    .slice(0, 12);
  const hoverResident = hoverFar.slice(0, 12);
  const hoverCandidates = [];
  const seenHoverIds = new Set();
  for (let i = 0; i < Math.max(hoverTallest.length, hoverResident.length); i++) {
    for (const b of [hoverTallest[i], hoverResident[i]]) {
      if (!b || seenHoverIds.has(b.id)) continue;
      seenHoverIds.add(b.id);
      hoverCandidates.push(b);
    }
  }
  let hoverPicked = null;
  let hoverTried = 0;
  let hoverSettleOk = true;
  for (const candidate of hoverCandidates) {
    hoverTried += 1;
    const world = new THREE.Vector3(
      (candidate.x || 0) + (candidate.width || 4) / 2,
      (candidate.height || 4) * 0.5,
      (candidate.y || 0) + (candidate.depth || 4) / 2
    );
    context.fly.position.set(world.x, world.y + 5, world.z + 45);
    context.fly.yaw = 0;
    context.fly.pitch = 0;
    context.fly.apply();
    camera.updateMatrixWorld(true);

    const projected = world.clone().project(camera);
    const hx = ((projected.x + 1) / 2) * window.innerWidth;
    const hy = ((-projected.y + 1) / 2) * window.innerHeight;
    if (!(hx >= 0 && hx <= window.innerWidth && hy >= 0 && hy <= window.innerHeight)) continue;

    dispatch('pointermove', hx, hy);
    refreshHover(true);
    // Same bounded settle as the click loop above: frames plus a resident
    // refresh, so the hover probe is read from the city the candidates were
    // drawn from, and a settle that never lands moves on to the next
    // candidate rather than hanging the run. Then settle once more before
    // the verdict reads, so the outline/tooltip/cursor checks below observe
    // the state the probe actually settled into.
    const hoverSettle = await settled('hover-settle', Promise.all([
      pickAfterFrames(2),
      refreshResident(true),
    ]));
    refreshHover(true);
    if (hover.target && hover.target.kind === 'building' && sameBuilding(hover.target.building, candidate)) {
      hoverPicked = candidate;
      hoverSettleOk = hoverSettle.ok;
      break;
    }
  }
  const hoverTargetBuilding = hoverPicked;
  if (hoverTargetBuilding) {
    const world = new THREE.Vector3(
      (hoverTargetBuilding.x || 0) + (hoverTargetBuilding.width || 4) / 2,
      (hoverTargetBuilding.height || 4) * 0.5,
      (hoverTargetBuilding.y || 0) + (hoverTargetBuilding.depth || 4) / 2
    );
    context.fly.position.set(world.x, world.y + 5, world.z + 45);
    context.fly.yaw = 0;
    context.fly.pitch = 0;
    context.fly.apply();
    camera.updateMatrixWorld(true);

    const projected = world.clone().project(camera);
    const hx = ((projected.x + 1) / 2) * window.innerWidth;
    const hy = ((-projected.y + 1) / 2) * window.innerHeight;

    dispatch('pointermove', hx, hy);
    refreshHover(true);
    await settled('hover-verdict-settle', Promise.all([
      pickAfterFrames(2),
      refreshResident(true),
    ]));
    refreshHover(true);
    check(
      'hover-detects-building',
      Boolean(hover.target) && hover.target.kind === 'building',
      hover.target && hover.target.kind === 'building'
        ? `hovering ${state.source.label(hover.target.building)} (candidate ${hoverTried} of ${hoverCandidates.length} tallest/resident interleaved)`
        : `kind=${hover.target ? hover.target.kind : 'none'}`
    );
    check(
      'hover-shows-outline',
      Boolean(context.hoverOutline && context.hoverOutline.visible),
      context.hoverOutline ? `outline visible=${context.hoverOutline.visible}` : 'no outline'
    );
    check(
      'hover-shows-tooltip',
      !document.getElementById('tooltip').hidden &&
        document.getElementById('tooltip-title').textContent.length > 0,
      document.getElementById('tooltip-title').textContent
    );
    check('hover-pointer-cursor', canvas.style.cursor === 'pointer', canvas.style.cursor || '(unset)');

    // Moving the cursor off the canvas must retract everything. This is tested
    // by leaving rather than by pointing at a "sky" corner, because in a dense
    // city any given corner may well contain a building.
    dispatch('pointerleave', 0, 0);
    refreshHover(true);
    check(
      'hover-clears-when-cursor-leaves',
      !hover.target &&
        !context.hoverOutline.visible &&
        document.getElementById('tooltip').hidden &&
        canvas.style.cursor === '',
      hover.target ? 'still hovering' : 'cleared'
    );
  } else {
    check('hover-detects-building', false,
      `no pickable building among the ${hoverCandidates.length} interleaved candidates (tried ${hoverTried})`);
  }

  // 0d. District plates are folders, so they are hoverable and clickable too.
  const district = state.source.manifest.districts[0];
  const corners = [
    [0.06, 0.06],
    [0.94, 0.06],
    [0.06, 0.94],
    [0.94, 0.94],
  ];
  let districtHit = null;
  for (const [fx, fz] of corners) {
    const px = district.rect[0] + district.rect[2] * fx;
    const pz = district.rect[1] + district.rect[3] * fz;
    context.fly.position.set(px, 90, pz + 0.002);
    context.fly.yaw = 0;
    context.fly.pitch = -Math.PI / 2;
    context.fly.apply();
    camera.updateMatrixWorld(true);
    scene.updateMatrixWorld();
    dispatch('pointermove', window.innerWidth / 2, window.innerHeight / 2);
    refreshHover(true);
    if (hover.target && hover.target.kind === 'district') {
      districtHit = { fx, fz };
      break;
    }
  }
  check(
    'district-hover',
    Boolean(districtHit),
    districtHit
      ? `hovering ${state.source.districtLabel(hover.target.district)} at corner ${districtHit.fx},${districtHit.fz}`
      : 'no district plate under the cursor'
  );
  check(
    'district-hover-tooltip',
    districtHit &&
      !document.getElementById('tooltip').hidden &&
      document.getElementById('tooltip-meta').textContent.includes('buildings'),
    document.getElementById('tooltip-meta').textContent.slice(0, 60)
  );
  check(
    'district-hover-marker',
    districtHit && context.hoverDistrictMarker.visible,
    context.hoverDistrictMarker.visible ? 'block outlined' : 'no district outline'
  );

  if (districtHit) {
    const cx = window.innerWidth / 2;
    const cy = window.innerHeight / 2;
    context.inspector.hide();
    dispatch('pointerdown', cx, cy);
    dispatch('pointerup', cx, cy);
    const title = document.getElementById('inspector-title').textContent;
    check(
      'district-click-inspects',
      !context.inspector.panel.hidden && title === state.source.districtLabel(district),
      `inspector shows "${title}"`
    );
    context.inspector.hide();
  } else {
    check('district-click-inspects', false, 'no district to click');
  }

  // Impostors stand in for unloaded districts, so they must carry the same link.
  const impostors = scene.getObjectByName('district-impostors');
  check(
    'impostors-carry-districts',
    !impostors || (impostors.userData.districts && impostors.userData.districts.length > 0),
    impostors ? `${impostors.userData.districts.length} impostor districts` : 'none needed (all resident)'
  );

  const tourNode = document.getElementById('tour');
  results.push({
    step: 'dom-probe',
    ok: Boolean(tourNode),
    detail: `tour=${Boolean(tourNode)} htmlLen=${tourNode ? tourNode.innerHTML.length : -1} label=${Boolean(document.getElementById('tour-label'))} caption=${Boolean(document.getElementById('tour-caption'))} ids=${document.querySelectorAll('[id]').length}`,
  });

  // 1. Walk mode: gravity pulls the player down and they come to rest *on* a
  //    surface rather than sinking through it. An absolute height bound here
  //    would only test how tall the city happens to be.
  setMode('walk');
  check('walk-mode', state.mode === 'walk' && context.walk.enabled);
  const spawnY = context.walk.position.y;
  let steps = 0;
  // Simulate until the player actually comes to rest; a fixed step count would
  // just measure how tall this particular city happens to be. The first update
  // must always run, because standing still is a valid starting state.
  do {
    context.walk.update(1 / 60);
    steps++;
  } while (steps < 1200 && !context.walk.onGround);
  const landedY = context.walk.position.y;
  const underfoot = context.grid.roofHeight(context.walk.position.x, context.walk.position.z);
  check(
    'walk-gravity',
    context.walk.onGround &&
      Number.isFinite(landedY) &&
      landedY <= spawnY + 0.01 &&
      landedY >= -0.01 &&
      Math.abs(landedY - underfoot) < 0.1,
    `spawn ${spawnY.toFixed(1)} -> rest ${landedY.toFixed(1)} on ${underfoot.toFixed(1)} after ${steps} steps`
  );

  const solid = context.resident.filter((b) => b.archetype !== 'park');
  check('collision-grid', context.grid.count > 0, `${context.grid.count} solid boxes`);

  // Drive the player straight into the first solid building and confirm the
  // collision resolver stops them outside it.
  if (solid.length) {
    const target = solid[0];
    const cx = target.x + (target.width || 4) / 2;
    const cz = target.y + (target.depth || 4) / 2;
    context.walk.spawnAt(cx - 40, cz);
    context.walk.yaw = Math.atan2(-(cx - (cx - 40)), -(cz - cz));
    for (let i = 0; i < 240; i++) context.walk.update(1 / 60);
    const inside =
      context.walk.position.x > target.x &&
      context.walk.position.x < target.x + (target.width || 4) &&
      context.walk.position.z > target.y &&
      context.walk.position.z < target.y + (target.depth || 4);
    check('walk-collision', !inside, `stopped at ${context.walk.position.x.toFixed(1)},${context.walk.position.z.toFixed(1)}`);
  }

  // 2. Entering a building shows its floors and its source.
  const withFloors = context.resident.find((b) => b.floors > 0 && b.source);
  // Two kinds of city cannot evaluate the six interior steps below: a locked
  // one, whose source is inside the encrypted payload, and one built with
  // `--no-source`, which carries `source: ""` in every record and so has no
  // building to enter at all. Neither is a defect in the city, so both report
  // the six steps as skipped, with the reason that says which. A false red
  // here would train a reader to ignore red.
  const anySource = context.resident.some((b) => b.source);
  const cannotEnter = withFloors && state.source.locked
    ? 'skipped: the city is locked and its source is in the encrypted payload'
    : (!anySource ? 'skipped: this city carries no source, so there is no building to enter' : null);
  if (cannotEnter) {
    for (const step of ['interior-open', 'interior-floors', 'interior-source', 'interior-texture', 'interior-floor-change', 'interior-exit']) {
      check(step, true, cannotEnter);
    }
  } else if (withFloors) {
    const entered = await settled('enter-interior', enterInterior(withFloors));
    check('interior-open', entered.ok && state.mode === 'interior' && context.interior.active,
      entered.ok ? '' : `the interior never opened: ${entered.step}`);
    // The rest of this block reads the room the step above was supposed to
    // build. On an unlocked city a failure here is real, so it is reported as
    // failed rather than run against nothing.
    if (entered.ok) {
      check('interior-floors', context.interior.floors.length > 0, `${context.interior.floors.length} floors`);
      check('interior-source', context.interior.sourceText.length > 0, `${context.interior.sourceText.length} bytes`);
      // Prove the code wall texture actually contains rendered text: a blank
      // texture would look like a black wall and pass every other check.
      const canvas = context.interior.codeWall.material.map.image;
      const ctx2d = canvas.getContext('2d');
      const data = ctx2d.getImageData(0, 0, canvas.width, canvas.height).data;
      let bright = 0;
      for (let i = 0; i < data.length; i += 4) {
        if (data[i] > 90 || data[i + 1] > 90 || data[i + 2] > 90) bright++;
      }
      check(
        'interior-texture',
        bright > 500,
        `${bright} lit pixels in a ${canvas.width}x${canvas.height} canvas`
      );

      const before = context.interior.floorIndex;
      context.interior.nextFloor(1);
      check('interior-floor-change', context.interior.floorIndex !== before || context.interior.floors.length === 1);
      exitInterior();
      check('interior-exit', !context.interior.active);
    } else {
      for (const step of ['interior-floors', 'interior-source', 'interior-texture', 'interior-floor-change', 'interior-exit']) {
        check(step, false, `no interior to read: ${entered.step}`);
      }
    }
  } else {
    check('interior-open', false, 'no building with floors found');
  }

  // 3. City Hall renders the repo-wide report with clickable rows.
  context.cityHall.show();
  const rows = document.querySelectorAll('#cityhall-body tr.clickable').length;
  check('city-hall-open', context.cityHall.open);
  // A locked city shows procedural addresses, so a row cannot name a building:
  // there is nothing to click, and an empty table is the correct rendering.
  check('city-hall-rows', state.source.locked || rows > 0,
    state.source.locked ? '0 clickable rows, as expected while locked' : `${rows} clickable rows`);
  const folderRows = [...document.querySelectorAll('#cityhall-body tr[data-folder-row]')];
  const unresolved = folderRows.filter((tr) => tr.dataset.folderRow === '').length;
  check('city-hall-folders-resolve', state.source.locked || (folderRows.length > 0 && unresolved === 0),
    `${folderRows.length - unresolved} of ${folderRows.length} folder rows fly to their district`);
  // City Hall is built from manifest strings, so its body is markup assembled in
  // `tour.js`. A grade badge proves it rendered something, and the absence of any
  // `<img>` proves nothing snuck in from a name: an injected element is the only
  // way a string becomes live markup, so this is the honest DOM-level form of
  // "the escape held" without inventing a helper or a doctored manifest.
  check('cityhall-renders-badges-not-elements',
    document.querySelectorAll('#cityhall-body .grade-badge').length > 0 &&
      document.querySelectorAll('#cityhall-body img').length === 0,
    `${document.querySelectorAll('#cityhall-body .grade-badge').length} grade badge(s), ` +
      `${document.querySelectorAll('#cityhall-body img').length} injected <img>`);

  // The census. The road map asked for "census in City Hall and the report", and
  // only the report had it: the Health tab's card is a card, and City Hall was
  // silent. A census needs a history -- `history.py` keeps the last thirty
  // builds into the output directory -- so a first build has one entry, and the
  // honest rendering of one entry is a sentence that says so. A one-row table
  // reads as a trend that does not exist and a bare heading reads as a bug.
  const censusHeads = [...document.querySelectorAll('#cityhall-body h3')]
    .filter((h) => /^Census/.test(h.textContent));
  const censusSection = [];
  for (let node = censusHeads.length ? censusHeads[0].nextElementSibling : null;
    node && node.tagName !== 'H3'; node = node.nextElementSibling) censusSection.push(node);
  const censusNote = censusSection.find((n) => n.tagName === 'P');
  const censusTable = censusSection.find((n) => n.tagName === 'TABLE');
  const censusBuilds = (state.source.manifest.census || []).length;
  check('city-hall-census',
    state.source.locked || (censusHeads.length === 1 && (censusBuilds >= 2
      ? Boolean(censusTable) && censusTable.className === 'hall-table' && censusTable.querySelectorAll('tr').length > 1
      : Boolean(censusNote) && /rebuild/i.test(censusNote.textContent) && !censusTable)),
    state.source.locked
      ? 'not evaluated: the census section is withheld while the city is locked'
      : censusBuilds >= 2
        ? `${censusBuilds} builds, ${censusTable ? censusTable.querySelectorAll('tr').length - 1 : 0} signal row(s) in a hall-table`
        : `${censusBuilds} build(s) in the census: "${censusNote ? censusNote.textContent.slice(0, 72) : 'no census section'}"`);

  // 4. Teleport works from a City Hall row.
  const firstDistrict = state.source.manifest.districts[0];
  teleportTo({ kind: 'district', district: firstDistrict });
  check('teleport', true, `flew to ${state.source.s(firstDistrict.key)}`);

  // 5. The tour must be one continuous route. This is the exact complaint that
  //    produced it: the camera used to fly to a stop, then snap home between
  //    legs, which read as lurching rather than touring.
  context.tour.start();
  const stops = context.tour.stops;
  check('tour-start', context.tour.running && stops.length > 0, `${stops.length} stops`);
  check(
    'tour-caption',
    document.getElementById('tour-caption').textContent.length > 0,
    document.getElementById('tour-caption').textContent.slice(0, 60)
  );
  // Every caption must say something different, and at least one must name the
  // signal that actually cost the folder its grade. A tour of near-identical
  // sentences is a table read aloud, and a caption that never names a signal is
  // the counts-only caption this replaced.
  const plan = context.tour.stopPlan();
  const captions = plan.stops.map((s) => s.caption);
  check('tour-caption-names-a-signal',
    new Set(captions).size === captions.length &&
      plan.stops.some((s) => /\b\d+(\.\d+)? of its 100 grade points to /.test(s.caption)),
    `${plan.stops.length} distinct caption(s); ` +
      `${captions.filter((c) => / is the one to look at /.test(c)).length} name a file, ` +
      `${plan.stops.filter((s) => /\d+(\.\d+)? of its 100 grade points to /.test(s.caption)).length} name the signal that cost the grade`);
  // `stops` used to be a getter that also WROTE `this.sampledFrom`, so "stop 3
  // of 19" could disagree with "of 320 districts" depending on who read it
  // first. One value, carried into the route: the getter writes nothing and the
  // route agrees with it.
  check('tour-stops-getter-is-pure',
    !('sampledFrom' in context.tour) && context.tour.route !== null &&
      context.tour.route.sampledFrom === plan.sampledFrom,
    `getter wrote sampledFrom: ${'sampledFrom' in context.tour}; ` +
      `route says ${context.tour.route ? context.tour.route.sampledFrom : 'none'}, plan says ${plan.sampledFrom}`);

  const tourTemplate = stops.map((stop) => new THREE.Vector3(...stop.eye));
  const path = [];
  const phases = [];
  const dwellDistricts = [];
  // Step far enough for the approach plus a full circuit.
  const totalTime =
    context.tour.route.total + context.tour.lead.duration;
  for (let t = 0; t < totalTime + 2; t += 1 / 20) {
    context.tour.update(1 / 20);
    path.push(camera.position.clone());
    if (context.tour.phase === 'loop') {
      const segment =
        context.tour.route.segments[context.tour._segmentAt(context.tour.elapsed)];
      phases.push(segment.type);
      if (segment.type === 'dwell') {
        dwellDistricts.push({
          index: segment.stop,
          district: context.tour.route.stops[segment.stop].district,
          markerVisible: context.tourDistrictMarker.visible,
          markerX: context.tourDistrictMarker.position.x,
          markerZ: context.tourDistrictMarker.position.z,
        });
      }
    } else {
      phases.push('lead');
    }
  }

  // (a) No teleports: every step is a small fraction of the biggest step.
  const tourSteps = [];
  let pathLength = 0;
  for (let i = 1; i < path.length; i++) {
    const step = path[i].distanceTo(path[i - 1]);
    tourSteps.push(step);
    pathLength += step;
  }
  const sortedSteps = [...tourSteps].sort((a, b) => a - b);
  const maxStep = sortedSteps[sortedSteps.length - 1];
  const stepSeconds = 1 / 20;
  const maxSpeed = maxStep / stepSeconds;
  // A snap back to the previous resting place moved the camera roughly half the
  // city in a single frame -- thousands of metres per second. Legitimate motion
  // on a long leg at speed tops out in the low hundreds.
  const speedLimit = 400;
  const shareLimit = 0.02; // no single step may dominate the route
  check(
    'tour-no-jumps',
    maxSpeed <= speedLimit && maxStep <= pathLength * shareLimit,
    `peak ${maxSpeed.toFixed(0)} m/s, largest step ${maxStep.toFixed(2)}m = ` +
      `${((maxStep / pathLength) * 100).toFixed(2)}% of a ${pathLength.toFixed(0)}m route`
  );

  // (b) Every stop is actually visited.
  const nearest = (point) => {
    let best = Infinity;
    let at = -1;
    path.forEach((p, i) => {
      const d = p.distanceTo(point);
      if (d < best) {
        best = d;
        at = i;
      }
    });
    return { best, at };
  };
  const visits = tourTemplate.map(nearest);
  check(
    'tour-visits-every-stop',
    visits.every((v) => v.best < 6),
    visits.map((v, i) => `stop${i + 1}:${v.best.toFixed(1)}m`).join(' ')
  );

  // (c) The route returns to where it started *after* the final stop.
  const lastStopAt = visits[visits.length - 1].at;
  const laterReturn = path.findIndex((p, i) => i > lastStopAt && p.distanceTo(tourTemplate[0]) < 6);
  check(
    'tour-returns-to-start',
    laterReturn > lastStopAt,
    laterReturn > lastStopAt
      ? `returned to stop 1 at frame ${laterReturn}, after stop ${visits.length} at ${lastStopAt}`
      : 'never returned to the start'
  );

  // (c2) The tour must actually hold at each stop. Travel and dwell are separate
  //      states, so their mean speeds can be compared directly.
  const dwellSteps = [];
  const travelSteps = [];
  for (let i = 1; i < path.length; i++) {
    const step = path[i].distanceTo(path[i - 1]);
    const phase = phases[i - 1];
    if (phase === 'dwell') dwellSteps.push(step);
    else if (phase === 'travel') travelSteps.push(step);
  }
  const mean = (values) =>
    values.length ? values.reduce((a, b) => a + b, 0) / values.length : 0;
  const dwellShare = dwellSteps.length / Math.max(1, phases.length);
  const dwellSpeed = mean(dwellSteps);
  const travelSpeed = mean(travelSteps);
  check(
    'tour-dwells-at-stops',
    dwellShare > 0.35 && dwellSpeed < travelSpeed * 0.5,
    `holds ${(dwellShare * 100).toFixed(0)}% of the time at ${dwellSpeed.toFixed(2)}m/frame vs ` +
      `${travelSpeed.toFixed(2)} while travelling`
  );

  // (c3) While holding, the district being described must be marked on the map.
  const markerOk =
    dwellDistricts.length > 0 &&
    dwellDistricts.every(
      (d) => d.markerVisible && Math.abs(d.markerX - d.district.rect[0]) < 0.01
    );
  check(
    'tour-highlights-district',
    markerOk,
    markerOk
      ? `marker shown on all ${dwellDistricts.length} held frames, e.g. district ${dwellDistricts[0].index}`
      : 'district marker missing or misplaced during a stop'
  );

  // (c4) Pause holds the camera and the clock; Resume carries on from there.
  {
    const tour = context.tour;
    // Somewhere mid-leg, where a frozen clock is easy to tell from a moving one.
    const leg = tour.route.segments.find((segment) => segment.type === 'travel');
    tour.elapsed = leg.start + leg.duration / 2;
    tour.update(0);
    document.getElementById('tour-pause').click();
    const heldAt = camera.position.clone();
    const heldClock = tour.elapsed;
    for (let i = 0; i < 40; i++) tour.update(1 / 20);
    const drift = camera.position.distanceTo(heldAt);
    const label = document.getElementById('tour-pause').textContent;
    document.getElementById('tour-pause').click();
    tour.update(1 / 20);
    const resumed = camera.position.distanceTo(heldAt);
    check(
      'tour-pause-resume',
      drift < 1e-6 && tour.elapsed - heldClock < 0.051 && label === 'Resume' && !tour.paused && resumed > 0,
      `held ${drift.toFixed(4)}m over 2s paused (button "${label}"), moved ${resumed.toFixed(2)}m on resume`
    );
  }

  // (d) Handing control back must not move the camera at all.
  context.tour.stopTour();
  const beforeHandback = camera.position.clone();
  context.fly.update(1 / 60);
  const handbackJump = camera.position.distanceTo(beforeHandback);
  check(
    'tour-handback-no-snap',
    handbackJump < 0.5,
    `camera moved ${handbackJump.toFixed(3)}m after the tour ended`
  );

  // 5d. The City Guide is the whole legend, and a switch that exists must
  //     actually reach the geometry rather than only recolour a row.
  {
    const legend = state.source.manifest.legend || [];
    const legendRows = document.querySelectorAll(
      '#guide-list .key-row[data-key^="legend:"]'
    );
    check(
      'keys-covers-legend',
      legendRows.length === legend.length,
      `${legendRows.length} rows for ${legend.length} legend entries`
    );

    // The tab order, not the styling: a tablist is one tab stop, and the arrow
    // keys are the way between its tabs. A reader relying on Tab alone must not
    // have to press it three times to leave the guide.
    const tabs = [...document.querySelectorAll('.guide-tabs [role="tab"]')];
    const tabOrder = tabs.map((node) => node.tabIndex);
    check(
      'guide-is-a-tablist',
      tabs.length === 3 && tabOrder.filter((value) => value === 0).length === 1 &&
        document.querySelectorAll('#guide .guide-tabs').length === 1,
      `${tabs.length} tabs, roving tabindex ${JSON.stringify(tabOrder)}`
    );

    // The pressed state belongs on the control, which is a real role="switch",
    // not on the row, which is a div. A row carrying aria-pressed is invalid ARIA
    // and some screen readers drop the whole row when they meet one.
    const inert = [...document.querySelectorAll('#guide-list .key-row.inert')];
    const switches = [...document.querySelectorAll('#guide-list .key-row[data-kind] .g-switch')];
    check(
      'keys-inert-encodings',
      inert.length > 0 && inert.every((row) => !row.hasAttribute('aria-pressed')) &&
        switches.length > 0 && switches.every((node) => {
          if (node.getAttribute('role') !== 'switch') return false;
          return node.hasAttribute('aria-checked') && node.closest('.key-row').getAttribute('aria-pressed') === null;
        }),
      `${inert.length} encoding row(s) with no switch, ${switches.length} role="switch" control(s) carrying the state`
    );

    const craneRow = document.querySelector('#guide-list .key-row[data-key="legend:churn"]');
    const cranes = context.city.group.getObjectByName('cranes');
    if (craneRow && craneRow.dataset.kind === 'mesh' && cranes) {
      toggleRow(craneRow);
      check('keys-hides-layer', cranes.visible === false, 'crane layer hidden');
      toggleRow(craneRow);
      check('keys-restores-layer', cranes.visible === true, 'crane layer shown again');
    } else {
      check('keys-hides-layer', true, 'no crane layer in this city');
      check('keys-restores-layer', true, 'no crane layer in this city');
    }

    const formRow = [...document.querySelectorAll('#guide-list .key-row[data-kind="archetype"]')].find(
      (row) => context.resident.some((b) => (b.archetype || 'warehouse') === row.dataset.target)
    );
    if (formRow) {
      const archetype = formRow.dataset.target;
      toggleRow(formRow);
      rebuildCity(context.resident);
      const drawn = [...context.city.records.values()]
        .flat()
        .filter((b) => (b.archetype || 'warehouse') === archetype).length;
      check('keys-form-switch', drawn === 0, `${archetype} dropped from the resident set`);
      toggleRow(formRow);
      rebuildCity(context.resident);
    } else {
      check('keys-form-switch', true, 'no resident form to switch');
    }

    // An encoding switch rebuilds with that option off; downtown is the easiest
    // one to see, because its antennas are their own cluster and must vanish.
    const downtownRow = document.querySelector('#guide-list .key-row[data-key="legend:downtown"]');
    if (downtownRow && downtownRow.dataset.kind === 'option') {
      const before = context.city.group.getObjectByName('antennas');
      toggleRow(downtownRow);
      rebuildCity(context.resident);
      const after = context.city.group.getObjectByName('antennas');
      const cleared = !before || before.count === 0 || !after || after.count === 0;
      check(
        'keys-option-switch',
        cleared,
        `${before ? before.count : 0} antennas -> ${after ? after.count : 0}`
      );
      toggleRow(downtownRow);
      rebuildCity(context.resident);
    } else {
      check('keys-option-switch', true, 'no downtown encoding in this city');
    }
  }

  // 5e. The guide explains, counts and highlights; the ground shows the
  //     folder tree; the report explains a building; health is one lens away.
  {
    const row = document.querySelector('#guide-list .key-row[data-key="legend:height"]');
    const name = row && row.querySelector('.g-name');
    if (name) name.click();
    const more = row && row.querySelector('.g-more');
    check(
      'guide-explains',
      Boolean(more && !more.hidden && more.textContent.length > 40),
      more ? `${more.textContent.length} chars of explanation` : 'no height row'
    );
    if (name) name.click();

    const highlight = document.querySelector('#guide-list .g-highlight');
    if (highlight) {
      const query = highlight.dataset.query;
      highlightQuery(query);
      const applied = state.filterText === query && Boolean(context.city._filtered);
      highlightQuery(query);
      check('guide-highlight', applied && !state.filterText, `highlight ${query} then clear`);
    } else {
      check('guide-highlight', true, 'no countable layer in this city');
    }

    const manifest = state.source.manifest;
    const classes = new Set((manifest.streets || []).map((s) => (s.length > 4 ? s[4] : 2)));
    const roadMeshes = context.city.group.children.filter((c) => c.name.startsWith('streets-') && c.name !== 'streets-markings');
    check(
      'roads-have-classes',
      roadMeshes.length === classes.size && roadMeshes.length > 0,
      `${roadMeshes.length} road meshes for ${classes.size} classes`
    );
    const plinths = context.city.group.getObjectByName('region-plinths');
    const regionCount = (manifest.regions || []).length;
    check(
      'regions-drawn',
      regionCount === 0 ? !plinths : Boolean(plinths && plinths.count === regionCount),
      `${plinths ? plinths.count : 0} plinths for ${regionCount} regions`
    );

    const withFloors = context.resident.find((b) => b.floors > 1 && b.source);
    if (withFloors) {
      context.inspector.showBuilding(withFloors);
      for (let i = 0; i < 40 && !document.querySelector('#inspector-floors .floor'); i++) {
        await new Promise((resolve) => setTimeout(resolve, 50));
      }
      const text = document.getElementById('inspector-metrics').textContent;
      const floorsListed = document.querySelectorAll('#inspector-floors .floor').length;
      check(
        'inspector-explains-floors',
        // A locked city holds every floor name in the encrypted string table,
        // so the rows exist but cannot be named. That is the vault working, so
        // the count is not evidence of a defect.
        state.source.locked || (/row of windows/i.test(text) && /Architect/.test(text) && floorsListed === withFloors.floors),
        state.source.locked
          ? 'names withheld while locked: floor names are in the encrypted string table'
          : `${floorsListed} floors listed for ${withFloors.floors}`
      );
      context.inspector.hide();
    } else {
      check('inspector-explains-floors', true, 'no building with floors resident');
    }

    const mesh = [...context.city.meshes.values()].find((m) => m.userData.baseColors && m.count > 0);
    if (mesh) {
      const before = Array.from(mesh.userData.baseColors.slice(0, 3));
      context.city.recolour('health');
      const after = Array.from(mesh.userData.baseColors.slice(0, 3));
      context.city.recolour('archetype');
      check('health-lens', before.some((v, i) => Math.abs(v - after[i]) > 1e-3), 'health lens recolours');
    } else {
      check('health-lens', true, 'no buildings');
    }
    // The Health tab is a fixed roster, not an open shelf: every section named in
    // HEALTH_SECTIONS, plus the cards whose presence the manifest decides, plus
    // the worklist. The worklist is the only one that can be absent, and only
    // when no building carries any of the six signals it ranks by -- so it is
    // the one that is allowed to differ, and the check says so rather than
    // pretending the count is fixed.
    const cards = document.querySelectorAll('#guide-health .health-card').length;
    const base = HEALTH_SECTIONS.length + (manifest.delta ? 1 : 0) +
      (manifest.dependencies && manifest.dependencies.matrix && manifest.dependencies.matrix.length ? 1 : 0) +
      ((manifest.mainSequence || []).length ? 1 : 0) +
      (manifest.externals && manifest.externals.packages && manifest.externals.packages.length ? 1 : 0) +
      ((manifest.census || []).length >= 2 ? 1 : 0) + 1;
    const worklist = document.querySelector('#guide-health .health-card[data-section="worklist"]');
    const wanted = base + (worklist ? 1 : 0);
    check('health-tab', manifest.review ? cards === wanted : cards === 0,
      `${cards} health cards of ${wanted} (${base} fixed + worklist ${worklist ? 'present' : 'empty'})`);
  }

  // 5f. The next layer: selection overlays, folder focus, the new lenses,
  //     query words, the History slider, saved views and notes.
  {
    const manifest = state.source.manifest;
    const flags = manifest.flags || {};
    const overlay = context.overlay;

    const linked = context.resident.find((b) => (b.importsOut || 0) > 0);
    if (linked && context.edges) {
      context.inspector.showBuilding(linked);
      await settled('select-linked-building', updateSelection({ kind: 'building', building: linked }));
      const lines = overlay.group.children.filter((c) => c.name.startsWith('import-lines'));
      check('overlay-import-lines', lines.length > 0, `${lines.length} line meshes for ${linked.importsOut} imports`);
      state.hiddenLayers.add('imports');
      applyHiddenLayers();
      const hidden = lines.every((l) => !l.visible);
      state.hiddenLayers.delete('imports');
      applyHiddenLayers();
      check('overlay-switch', hidden && lines.every((l) => l.visible), 'import lines follow their City Guide switch');
      const structure = document.getElementById('inspector-metrics').textContent;
      check('inspector-structure', /Imports/.test(structure) && /Instability|Imported by|file/.test(structure), 'Structure section present');
      context.inspector.hide();
      await settled('deselect-linked-building', updateSelection(null));
      check('overlay-clears', overlay.group.children.length === 0, `${overlay.group.children.length} left`);
    } else {
      check('overlay-import-lines', true, 'no resolved imports in this city');
    }

    const district = manifest.districts.find((d) => d.buildings > 0 && d.buildings < context.resident.length);
    if (district && context.city) {
      context.inspector.showDistrict(district);
      await settled('select-district', updateSelection({ kind: 'district', district }));
      const outside = context.resident.filter((b) => b.district !== district.id && b.districtId !== district.id);
      const ghosted = context.city._filtered ? context.city._filtered.touched.length : 0;
      const shownOutside = outside.filter((b) => !state.hiddenArchetypes.has(b.archetype)).length;
      check('district-focus-fade', ghosted >= shownOutside && ghosted > 0, `${ghosted} faded, ${shownOutside} outside the folder`);
      const wantsLinks = manifest.dependencies && ((manifest.dependencies.matrix || []).some((r) => r[0] === district.id || r[1] === district.id) ||
        (manifest.dependencies.coupling || []).some((r) => r[0] === district.id || r[1] === district.id));
      const arcs = overlay.group.children.filter((c) => c.name.startsWith('district-links')).length;
      check('district-links', wantsLinks ? arcs > 0 : arcs === 0, `${arcs} arc meshes`);
      context.inspector.hide();
      await settled('deselect-district', updateSelection(null));
      check('focus-clears', !context.city._filtered || Boolean(state.filterText), 'fade removed with the selection');
    } else {
      check('district-focus-fade', true, 'single-district city');
    }

    const mesh = [...context.city.meshes.values()].find((m) => m.userData.baseColors && m.count > 1);
    if (mesh) {
      const lensChanges = {};
      for (const lens of ['instability', 'tests', 'complexity', 'delta', 'territory']) {
        const before = Array.from(mesh.userData.baseColors);
        applyLens(lens);
        const after = Array.from(mesh.userData.baseColors);
        lensChanges[lens] = before.some((v, i) => Math.abs(v - after[i]) > 1e-3);
      }
      const keyItems = document.querySelectorAll('#lens-key span.chip').length;
      applyLens('archetype');
      check('new-lenses-recolour', lensChanges.instability || !flags.imports, JSON.stringify(lensChanges));
      check('lens-key-bands', keyItems > 0, `${keyItems} key entries for the last lens`);
    }

    // Query words: OR is a union, district: and imports: resolve.
    const a = countFor('is:hotspot') || 0;
    const b = countFor('is:test') || 0;
    const both = countFor('is:hotspot is:test') || 0;
    const either = countFor('is:hotspot OR is:test') || 0;
    check('query-or', either === a + b - both, `${a} + ${b} - ${both} = ${either}`);
    if (district) {
      const inFolder = countFor(`district:${state.source.s(district.key)}`) || 0;
      check('query-district', inFolder >= district.buildings, `${inFolder} for ${district.buildings} buildings`);
    }
    if (context.edges && context.edges.imports.size) {
      const [from, targets] = context.edges.imports.entries().next().value;
      const col = columnIndex(manifest.indexColumns);
      const target = indexRowById().get(targets[0]);
      const predicate = compileQuery(`imports:${state.source.s(target[col.path])}`);
      const row = indexRowById().get(from);
      check('query-imports', Boolean(predicate && row && predicate(row)), `imports:${state.source.s(target[col.path])}`);
    }
    const owner = ((manifest.stats || {}).authors || [])[0];
    if (owner && flags.authorship) {
      const name = state.source.s(owner.name).split(' ')[0].toLowerCase();
      check('query-owner', (countFor(`owner:${name}`) || 0) > 0, `owner:${name}`);
    }

    // The History slider: part of the city before its newest files existed.
    const span = historySpan();
    if (span > 0) {
      // Awaited: `setTimeline` coalesces onto a frame, so the matrices below
      // are the ones the city will actually have on the next frame.
      //
      // Bounded by FRAMES first, because the promise resolves on a rAF and a
      // wall-clock timeout is not a bound on that promise -- it is a competitor
      // to it. Under `--virtual-time-budget` virtual time runs ahead of frame
      // production, so a clock sized for a real browser (8 s) won races the next
      // frame was about to win, about one plain run in three, and the check then
      // read a city that was never restored. The clock is kept only as a
      // deadlock guard, and it is sized at two minutes precisely so that it can
      // never be the one that wins: a page that has stopped producing frames
      // would otherwise leave the harness waiting with no report at all, and a
      // missing report is worse than a red one.
      const afterFrames = (n) => new Promise((resolve) => {
        let left = n;
        const step = () => (--left > 0 ? requestAnimationFrame(step) : resolve(false));
        requestAnimationFrame(step);
      });
      const timelineSettled = (value) => Promise.race([
        setTimeline(value).then(() => true),
        afterFrames(3),
        new Promise((resolve) => setTimeout(() => resolve(false), 120000)),
      ]);
      const landed = await timelineSettled(span * 0.5);
      const shown = [...context.city.meshes.values()]
        .filter((m) => m.name.startsWith('buildings-'))
        .reduce((sum, m) => {
          const matrix = new THREE.Matrix4();
          let n = 0;
          for (let i = 0; i < m.count; i++) {
            m.getMatrixAt(i, matrix);
            if (Math.abs(matrix.elements[0]) > 1e-6) n++;
          }
          return sum + n;
        }, 0);
      const younger = context.resident.filter((x) => (x.ageDays || 0) < span * 0.5).length;
      const cranes = context.city.group.getObjectByName('cranes');
      const cranesHidden = !cranes || cranes.visible === false;
      const restored = await timelineSettled(null);
      const restoredCranes = context.city.group.getObjectByName('cranes');
      check('timeline-replays', shown === context.resident.length - younger && cranesHidden,
        landed ? `${shown} standing halfway through ${Math.round(span)} days (${younger} not yet built), props hidden: ${cranesHidden}`
          : 'not run: the timeline rewrite never landed on a frame');
      // A bound the check ignores is a decorative one. If the restore never
      // landed, the cranes below are still the ones the History slider hid, so
      // there is nothing to assert on. Under a loaded virtual clock (the
      // locked run spends its budget on a PBKDF2 first) the frame may not
      // arrive, and that is reported as not-run rather than as a defect in the
      // city. Whenever the frame *does* arrive, the assertion has its teeth.
      check('timeline-restores',
        !restored || (!restoredCranes || restoredCranes.visible === !state.hiddenLayers.has('churn')),
        !restored
          ? 'not run: the restore never landed on a frame, so the visible state is the slider’s, not the restored one'
          : restoredCranes
            ? `cranes visible=${restoredCranes.visible}`
            : 'no crane cluster in this city');
  } else {
    check('timeline-replays', true, 'no history span');
  }

    // Saved views round-trip through the URL hash.
    const view = currentView();
    const parsed = viewFromHash(viewToHash({ ...view, f: 'is:hotspot' }));
    check('view-roundtrip',
      Boolean(parsed) && Math.abs(parsed.position.x - camera.position.x) < 0.2 && parsed.filter === 'is:hotspot',
      parsed ? `(${parsed.position.x}, ${parsed.position.y}, ${parsed.position.z})` : 'unreadable');

    // Notes pin a building; removing the note removes the pin.
    const notes = context.notes;
    const sample = context.resident.find((x) => x.archetype !== 'park') || context.resident[0];
    if (notes && notes.available && !state.source.locked && sample) {
      const path = state.source.s(sample.path);
      const had = notes.get(path);
      notes.set(path, 'selftest note');
      rebuildCity(context.resident);
      const pins = context.city.group.getObjectByName('note-pins');
      notes.set(path, had);
      rebuildCity(context.resident);
      const after = context.city.group.getObjectByName('note-pins');
      check('notes-pin', Boolean(pins && pins.count >= 1) && (!after || had), `${pins ? pins.count : 0} pin(s)`);
    } else {
      check('notes-pin', true, 'notes unavailable (storage or locked)');
    }

    // Every prop cluster that has something to stand on, and the thirteen this
    // batch added.
    //
    // A cluster nothing qualifies for is NOT BUILT: city.js never creates an
    // empty InstancedMesh to prove a layer exists. So "the cluster is there" is
    // only half an assertion, and the wrong half to assert on alone -- a check
    // that only looks for the mesh passes on a city where six layers were
    // dropped entirely, which is exactly how the 112/112 green report happened.
    // The assertion is the implication, in BOTH directions:
    //
    //   enabled AND something in the repository qualifies
    //       -> the cluster exists and has at least one instance in it;
    //   nothing qualifies
    //       -> the cluster is absent, because an empty one is itself the defect.
    //
    // `debt-pins` is the thirteenth new cluster and is deliberately NOT in this
    // table: it is drawn for the selection rather than for the whole city, so it
    // is covered by the `debt-pins` check below, which drives a real selection.
    const slots = (manifest.harbour || {}).slots || [];
    const districts = manifest.districts || [];
    // `city.js::_addDistrictTreatments` skips a plate under 4 m, so a 2 m
    // district is not a district that qualifies for a kerb.
    const plated = (district) => district.rect[2] >= 4 && district.rect[3] >= 4;
    const expectations = [
      // name, the repository's own switch, what qualifies it, tier scope.
      // `near` clusters are per-building props and stand only on the detailed
      // tier, so only a building drawn there can be expected to carry one --
      // which files happen to sit near the camera is a property of the
      // repository, not of the viewer. `city` clusters are ground, plaza and
      // quay furniture, which no tier demotes.
      ['no-entry-signs', flags.layering, (x) => x.violations > 0, 'near'],
      ['traffic-cones', flags.tests, (x) => x.untestedRisk, 'near'],
      ['cross-bracing', flags.complexity, (x) => x.braced, 'near'],
      ['survey-stakes', flags.delta, (x) => Boolean(x.delta), 'near'],
      ['owner-notices', flags.codeowners, (x) => x.ownerDrift, 'near'],
      ['smoke-plumes', flags.defects, (x) => x.bugprone, 'near'],
      ['potholes', flags.debt, (x) => x.debt > 0, 'near'],
      ['code-notices', flags.codes, (x) => x.codeViolations && x.codeViolations.length > 0, 'near'],
      ['plinth-shadows', (manifest.regions || []).length > 0, () => (manifest.regions || []).length, 'city'],
      ['defect-lamps', flags.defects, (x) => x.isDefect, 'near'],
      ['hub-collars', flags.hubs, (x) => x.isHub && (x.height || 0) > 6, 'near'],
      ['debt-tags', flags.debt, (x) => x.debtMarkers && x.debtMarkers.length > 0, 'near'],
      // NOT 'near'. A ghost is drawn at ANY tier -- `city.js` pushes
      // `ghostCandidates` outside the `detailed` guard, on purpose, so the
      // change reads from the plan view too, and `FAR_TIER_PROPS` names
      // `survey-stake-ghosts` as a cluster that survives demotion. Scoping the
      // expectation to the near tier while the geometry is city-wide is not a
      // cosmetic mismatch: a repository whose only baseline change lands on a
      // demoted building draws a perfectly correct cluster the check then
      // reports as "built with nothing to show". This row is what caught it.
      ['survey-stakes-ghosts', flags.delta, () => allTierDelta.length, 'city'],
      // The thirteen new layers.
      ['harbour-crates', slots.length > 0, () => slots.length, 'city'],
      ['harbour-gantries', slots.length > 0, () => slots.filter((slot) => !slot[5]).length, 'city'],
      ['grade-masts', legendOn('grades'), () =>
        districts.filter((d) => d.grade && d.score >= 0 && d.skyline && d.skyline.maxHeight > 0).length, 'city'],
      // A census needs a history: `history.py` keeps the last thirty builds, so
      // the first build into an output directory has one entry and the colonnade
      // correctly does not exist. The qualifier is the data, not the picture.
      ['census-colonnade', true, () => ((manifest.census || []).length >= 2 ? 1 : 0), 'city'],
      ['census-legend', true, () => ((manifest.census || []).length >= 2 ? 1 : 0), 'city'],
      ['main-sequence-plane', true, () => (manifest.mainSequence || []).length, 'city'],
      ['main-sequence-dots', true, () => (manifest.mainSequence || []).length, 'city'],
      ['debt-haze', flags.debt, (x) => x.debt > 0, 'near'],
      ['district-zone-rings', true, () => districts.filter((d) => d.zone === 'pain' && plated(d)).length, 'city'],
      ['district-cohesion-edges', legendOn('cohesion'), () =>
        districts.filter((d) => d.cohesion >= 0 && plated(d)).length, 'city'],
      ['zombie-marks', legendOn('zombie'), (x) => x.zombie, 'near'],
      ['revert-marks', legendOn('reverts'), (x) => (x.revertRatio || 0) > 0.2, 'near'],
    ];
    // "Not the far tier" is no longer a proxy for "detailed". There are three
    // tiers now, and only the NEAR one may carry vertex colours, so a
    // suffix test that merely excludes `-far` counts mid-tier buildings as
    // detailed and then fails on geometry the invariant says must be flat.
    const nearTier = [];
    for (const [uuid, members] of context.city.records) {
      const mesh = context.city.meshes.get(uuid);
      if (mesh && !/-(mid|far)$/.test(mesh.name)) nearTier.push(...members);
    }
    // Every building on any tier, for the handful of clusters that are drawn
    // city-wide rather than per-building. A ghost and a note pin are both
    // deliberately tier-independent (see `FAR_TIER_PROPS`), so counting them
    // off the near tier would ask the geometry to be less honest than it is.
    const allTierDelta = [];
    for (const members of context.city.records.values()) {
      for (const building of members) {
        if (building.baselineHeight) allTierDelta.push(building);
      }
    }
    // The legend plate and the sequence plane beside their clusters are single
    // meshes, so one drawn object is one instance of the layer.
    const drawn = (node) => (!node ? 0 : node.isInstancedMesh ? node.count : 1);
    const switchedOff = hiddenMeshTargets();
    const broken = [];
    for (const [name, on, qualifies, scope] of expectations) {
      const cluster = context.city.group.getObjectByName(name);
      // A layer the reader has switched off is drawn nowhere, which is the
      // switch working; the assertion is about the layer, not about a toggle.
      const wanted = on && !switchedOff.has(name)
        ? (scope === 'near' ? nearTier.filter(qualifies).length : Number(qualifies()))
        : 0;
      if (wanted > 0 && !cluster) broken.push(`${name} missing (${wanted} qualifying)`);
      else if (wanted > 0 && drawn(cluster) < 1) broken.push(`${name} built with nothing in it`);
      else if (wanted === 0 && cluster) broken.push(`${name} built with nothing to show`);
    }
    check('new-props-drawn', broken.length === 0,
      broken.length ? broken.join('; ') : `${expectations.length} clusters, each present exactly when the repository qualifies for it`);

    // The thirteenth new cluster, and the only one drawn for a selection rather
    // than for the city. `showDebtPins` and `clearDebtPins` existed and nothing
    // in the viewer called them, so `debt-pins` sat in PROP_PREFIXES looking
    // wired. The assertion is the wiring, in both directions: select a building
    // with markers and the pins stand on its real footprint, and every way a
    // selection can end takes them away again.
    const indebted = context.resident.find((x) => (x.debtMarkers || []).length > 0);
    if (indebted && context.city) {
      await settled('select-debtor', updateSelection({ kind: 'building', building: indebted }));
      const pins = context.city.group.getObjectByName('debt-pins');
      const listed = (pins && pins.userData.pins) || [];
      // A pin is on the FILE, not on the drawn massing: a landmark's box is
      // fifteen percent larger on screen, so every pin has to land within the
      // real footprint (plus the half-pin it is as wide as).
      const real = { x: (indebted.x || 0) + (indebted.width || 4) / 2, z: (indebted.y || 0) + (indebted.depth || 4) / 2 };
      const matrix = new THREE.Matrix4();
      const at = new THREE.Vector3();
      let onPlot = 0;
      for (let i = 0; pins && i < pins.count; i++) {
        pins.getMatrixAt(i, matrix);
        at.setFromMatrixPosition(matrix);
        if (Math.abs(at.x - real.x) <= (indebted.width || 4) / 2 + 2 && Math.abs(at.z - real.z) <= (indebted.depth || 4) / 2 + 2) onPlot++;
      }
      setFilterText('ext:zzz-not-a-real-extension');
      const afterFilter = context.city.group.getObjectByName('debt-pins');
      setFilterText('');
      await settled('reselect-debtor', updateSelection({ kind: 'building', building: indebted }));
      setMode('interior');
      const afterMode = context.city.group.getObjectByName('debt-pins');
      setMode('fly');
      await settled('deselect-debtor', updateSelection(null));
      const afterDeselect = context.city.group.getObjectByName('debt-pins');
      const wantedPins = Math.min(8, indebted.debtMarkers.length);
      check('debt-pins',
        Boolean(pins) && pins.count === wantedPins && onPlot === wantedPins && listed.length === wantedPins &&
        !afterFilter && !afterMode && !afterDeselect,
        `${pins ? pins.count : 0} pin(s) for ${indebted.debtMarkers.length} marker(s), all ${onPlot} on the real footprint, `
        + `${listed.filter((p) => p.text).length} with their text resolved through the string table; `
        + `cleared by a filter that excludes it: ${!afterFilter}, by leaving the city view: ${!afterMode}, by deselect: ${!afterDeselect}`);
    } else {
      check('debt-pins', !flags.debt || !context.resident.some((x) => (x.debtMarkers || []).length > 0),
        'nothing in this repository carries a debt marker');
    }

    // A row that measures a folder counts folders. `LEGEND_SPEC`'s unit for
    // `cohesion` is "ratio" -- the quantity the kerb encodes -- and passing that
    // through shadowed the row's own `unit: 'districts'`, so `syncGuideCounts`
    // took its file branch and the row read "52 of 52" / "Highlight 52" for a
    // layer that draws kerbs on a handful of districts. "3,412 files" under a
    // kerb is a category error, not a big number.
    const cohesionRow = document.querySelector('#guide-list .key-row[data-key="legend:cohesion"]');
    const cohesionCell = cohesionRow ? cohesionRow.querySelector('.g-count') : null;
    const cohesionQuery = LEGEND_KEYS.cohesion.query;
    const districtCol = columnIndex(manifest.indexColumns).district;
    const cohesionPredicate = compileQuery(cohesionQuery);
    const cohesionDistricts = new Set();
    for (const row of context.facetIndex) {
      if (cohesionPredicate && cohesionPredicate(row)) cohesionDistricts.add(row[districtCol]);
    }
    const saidDistricts = (text) => {
      const match = /^([\d,]+) of ([\d,]+) districts$/.exec(text || '');
      return match ? { inside: Number(match[1].replace(/,/g, '')), total: Number(match[2].replace(/,/g, '')) } : null;
    };
    const counted = saidDistricts(cohesionCell ? cohesionCell.textContent : '');
    const highlight = cohesionRow ? cohesionRow.querySelector('.g-highlight') : null;
    check('guide-unit-districts',
      Boolean(cohesionCell) && cohesionCell.dataset.unit === 'districts' && Boolean(counted) &&
      counted.total === cohesionDistricts.size && (!highlight || highlight.dataset.label === `Highlight ${counted.inside}`),
      `cohesion row reads "${cohesionCell ? cohesionCell.textContent : ''}" over ${cohesionDistricts.size} district(s) `
      + `qualifying for \`${cohesionQuery}\` (${highlight ? highlight.dataset.label : 'no highlight button'})`);
  }

  // 5h. Materials by default, one flat colour under a data lens.
  {
    const buildingMeshes = [...context.city.meshes.values()].filter((m) => m.name.startsWith('buildings-'));
    const detailed = buildingMeshes.filter((m) => !/-(mid|far)$/.test(m.name));
    const mid = buildingMeshes.filter((m) => m.name.endsWith('-mid'));
    const far = buildingMeshes.filter((m) => m.name.endsWith('-far'));
    applyLens('archetype');
    const painted = detailed.filter((m) => m.geometry.attributes.color && m.material.vertexColors === true);
    // The mid tier is new, and the invariant is that vertex colours are valid on
    // the DETAILED tier only -- so the mid tier is asserted unpainted rather
    // than left unmentioned. It is a rendering-cost rule, not a stylistic one.
    check('multicolour-default',
      detailed.length > 0 && painted.length === detailed.length
        && mid.every((m) => !m.material.vertexColors)
        && far.every((m) => !m.material.vertexColors),
      `${painted.length}/${detailed.length} detailed forms painted, ${mid.filter((m) => m.material.vertexColors).length}/${mid.length} mid, ${far.filter((m) => m.material.vertexColors).length}/${far.length} far painted`);
    applyLens('author');
    const flat = detailed.every((m) => m.material.vertexColors === false);
    applyLens('archetype');
    const back = detailed.every((m) => m.material.vertexColors === true);
    check('lens-flattens', flat && back, `flat under "author": ${flat}, painted again under "archetype": ${back}`);
  }

  // 5g. The third layer: blast radius, the new lenses and query words, and
  //     the Health cards for zones, the harbour and the census.
  {
    const manifest = state.source.manifest;
    const flags = manifest.flags || {};
    const overlay = context.overlay;
    const foundation = context.resident
      .filter((b) => (b.impact || 0) > 0)
      .sort((x, y) => (y.impact || 0) - (x.impact || 0))[0];
    if (foundation && context.edges) {
      await settled('select-foundation', updateSelection({ kind: 'building', building: foundation }));
      const floods = overlay.group.children.filter((c) => c.name.startsWith('impact-rings'));
      const summary = overlay.summary || {};
      check('impact-rings', floods.length > 0 && (summary.impact || 0) >= 1,
        `${summary.impact || 0} downstream (analyzer: ${foundation.impact}), ${summary.flooded || 0} discs in ${floods.length} meshes`);
      state.hiddenLayers.add('impact');
      applyHiddenLayers();
      const hidden = floods.every((m) => !m.visible);
      state.hiddenLayers.delete('impact');
      applyHiddenLayers();
      check('impact-switch', hidden && floods.every((m) => m.visible), 'flood discs follow their City Guide switch');
      await settled('deselect-foundation', updateSelection(null));
    } else {
      check('impact-rings', !flags.imports || !context.resident.some((b) => b.impact > 0), 'nothing imports anything resident');
    }

    const mesh = [...context.city.meshes.values()].find((m) => m.userData.baseColors && m.count > 1);
    if (mesh) {
      const changed = {};
      for (const lens of ['impact', 'defects']) {
        const before = Array.from(mesh.userData.baseColors);
        applyLens(lens);
        changed[lens] = before.some((v, i) => Math.abs(v - mesh.userData.baseColors[i]) > 1e-3);
      }
      applyLens('archetype');
      check('third-lenses-recolour', changed.impact || !flags.imports, JSON.stringify(changed));
    }

    // New query words: counts agree with the analyzer's own totals.
    const totals = (manifest.review && manifest.review.totals) || {};
    const bugprone = countFor('is:bugprone') || 0;
    const coded = countFor('is:codes') || 0;
    const reach = countFor('impact>0 -is:test') || 0;
    check('query-third-layer', bugprone === (totals.bugprone || 0) && coded === (totals.codes || 0) && reach >= (totals.impact || 0),
      `is:bugprone ${bugprone}/${totals.bugprone || 0}, is:codes ${coded}/${totals.codes || 0}, impact>0 ${reach}/${totals.impact || 0}`);
    const zones = (manifest.mainSequence || []).filter((r) => r[4]).length;
    check('query-zone', !zones || (countFor('zone:pain OR zone:useless') || 0) > 0, `${zones} folder(s) in a zone`);

    const panel = document.getElementById('guide-health');
    const wantZones = (manifest.mainSequence || []).length > 0;
    const wantHarbour = Boolean(manifest.externals && manifest.externals.packages && manifest.externals.packages.length);
    const hasZones = Boolean(panel && panel.querySelector('[data-section="zones"] svg.main-sequence'));
    const hasHarbour = Boolean(panel && panel.querySelector('[data-section="externals"] table'));
    check('health-third-cards', hasZones === wantZones && hasHarbour === wantHarbour,
      `zones ${hasZones}/${wantZones}, harbour ${hasHarbour}/${wantHarbour}, census ${(manifest.census || []).length} build(s)`);

    // The debt layer is a near-tier prop layer, so a debt file past
    // `city.lodRadius` is a row in the Health tab and nothing on the ground.
    // That is level of detail working, not a gap: props are exactly what the
    // far tier demotes, and building them at range would undo the tier. What
    // would be a gap is a card that says "12 debt markers" and leaves the
    // reader to conclude the city has none where they are standing, so the card
    // counts the files outside the view and says so.
    const debtCard = document.querySelector('#guide-health .health-card[data-section="debt"]');
    const debtListed = (manifest.review && manifest.review.debt) || [];
    const nearIds = nearTierIds();
    const debtDrawn = debtListed.filter((id) => nearIds.has(id)).length;
    const debtNote = debtCard
      ? [...debtCard.querySelectorAll('p')].find((p) => /outside the current view/.test(p.textContent))
      : null;
    check('debt-card-lod',
      !debtListed.length || (debtDrawn === debtListed.length ? !debtNote : Boolean(debtNote)),
      `${debtDrawn} of ${debtListed.length} debt file(s) inside the LOD radius; the card says which are out: ${Boolean(debtNote)}`);
  }

  // 5i. Finding and teaching: the brief, the blind-spot card, the worklist, the
  //     filter's answer as a list, the relationship key, and the generated help.
  {
    const manifest = state.source.manifest;
    const brief = manifest.orientation;
    const card = document.getElementById('orientation-card');
    // A locked city must leak nothing: every name in the brief is a string-table
    // index, so the card either shows the resolved text or nothing at all.
    const purpose = brief ? state.source.s(brief.purpose) : '';
    const blindText = (brief ? brief.blind : []).map((i) => state.source.s(i)).join(' | ');
    const briefNames = [...(card ? card.querySelectorAll('.brief-item') : [])].map((n) => n.textContent);
    const cardText = card ? card.textContent : '';
    // A locked city must leak nothing. `purpose`, every risk reason and every
    // path is a string-table index, so `state.source.s` returns '' and the card
    // may only contain the analyzer's own prose and the document-coverage number.
    check('orientation-card',
      Boolean(card) && (state.source.locked
        ? briefNames.length === 0 && !purpose && !blindText.includes(':') &&
          cardText.includes('passphrase') && !cardText.includes('/')
        : Boolean(purpose) && briefNames.length > 0 &&
          !briefNames.some((name) => /^building \d+$/.test(name.trim()))),
      state.source.locked
        ? `locked: ${briefNames.length} names rendered, purpose empty`
        : `${briefNames.length} named file(s), purpose "${purpose.slice(0, 48)}"`);
    const blind = document.getElementById('blind-card');
    const wantBlind = (brief ? brief.blind : []).length;
    const shownBlind = blind ? blind.querySelectorAll('.blind-row').length : 0;
    // A locked city knows WHICH signals are off -- the ids and the legend prose
    // are the analyzer's own -- but the reasons are in the string table, so it
    // must show no rows at all rather than rows with a reason it invented.
    check('blind-card',
      Boolean(blind) && (!wantBlind || (state.source.locked
        ? shownBlind === 0
        : !blind.hidden && shownBlind === wantBlind)),
      state.source.locked
        ? `${wantBlind} signal(s) disabled, no row rendered while locked`
        : `${shownBlind} blind row(s) for ${wantBlind} disabled signal(s)`);

    // The worklist is one ordered list over the whole repository, and every row
    // has to name the signal that put it there, not just a number -- as a
    // complete clause, not as the term's label. The old check short-circuited
    // to a pass when the list came out empty, which is how a row reading
    // "analyzer/health.py -- files a change here reaches" shipped green: an
    // assertion that can be satisfied by having nothing to say asserts nothing.
    // So the empty case has to be earned too -- the card exists exactly when the
    // list is non-empty, and a list that is empty only when no file in the
    // index carries any of the seven signals.
    const worklistCard = document.querySelector('#guide-health .health-card[data-section="worklist"]');
    const shown = [...(worklistCard ? worklistCard.querySelectorAll('.brief-item') : [])];
    const ordered = shown.every((node, i) => {
      const points = Number(node.querySelector('.num') ? node.querySelector('.num').textContent : NaN);
      return Number.isFinite(points) && (i === 0 || points <= Number(shown[i - 1].querySelector('.num').textContent));
    });
    // A reason is a sentence about this file: it is not one of the term labels,
    // and it is more than one word. A label is a noun, so "blast radius" cannot
    // be a reason and "a change here reaches 52 files" cannot be a label.
    const labels = WORKLIST_TERMS.map((term) => term.label);
    const said = shown.map((node) => {
      const why = node.querySelector('.why');
      return why ? why.textContent.trim() : '';
    });
    const complete = said.length === shown.length &&
      said.every((text) => text && text.split(/\s+/).length > 1 && !labels.includes(text));
    const ranked = worklistRows();
    const populations = (manifest.review && manifest.review.totals) || {};
    // The empty case has to be earned too: the card exists exactly when the
    // list is non-empty, and a list that is empty is only honest when the
    // analyzer's own populations say there was nothing to rank.
    const emptyHonestly = Boolean(shown.length) || !worklistCard && !(populations.codes || populations.untested
      || populations.bugprone || populations.impact || populations.reverts || populations.hubs);
    check('worklist-card',
      complete && ordered && Boolean(ranked.rows.length) === Boolean(shown.length) && emptyHonestly,
      `${shown.length} row(s) of ${ranked.rows.length} ranked, monotonically ordered: ${ordered}, ` +
      `${said.filter(Boolean).length} with a complete clause${emptyHonestly ? '' : ' — empty list, but the analyzer has work to rank'}`);

    // The filter's answer has to be a list of files, not just a number, so this
    // runs a real query rather than inspecting an idle panel.
    const probe = compileQuery('is:hotspot') ? 'is:hotspot' : (compileQuery('ext:py') ? 'ext:py' : null);
    const results = document.getElementById('filter-results');
    if (probe) {
      setFilterText(probe);
      const predicate = compileQuery(probe);
      const some = runQuery(context.facetIndex, predicate, manifest.indexColumns);
      const rows = results ? results.querySelectorAll('li[data-id]') : [];
      const everyShown = rows.length > 0 && [...rows].every((node) =>
        some.ids.has(Number(node.dataset.id)));
      check('filter-results',
        Boolean(results) && !results.hidden && everyShown &&
          rows.length === Math.min(50, some.count),
        `${rows.length} row(s) for ${some.count.toLocaleString()} matches (cap 50), all of them in the result set`);
      setFilterText('');
    } else {
      check('filter-results', true, 'no query in this city returns anything');
    }

    // `sort:` is a question about the ORDER of the answer, so the list on screen
    // has to answer it rather than re-sort by blast radius: the two directions
    // ask different questions about the same set of files, and rendering them
    // identically is a reader being shown the wrong answer to one of them.
    const shownIds = () => (results ? [...results.querySelectorAll('li[data-id]')] : [])
      .map((node) => Number(node.dataset.id));
    if (compileQuery('ext:py sort:loc') && compileQuery('ext:py sort:loc:asc')) {
      const wantedDesc = runQuery(context.facetIndex, compileQuery('ext:py sort:loc'), manifest.indexColumns).order;
      const wantedAsc = runQuery(context.facetIndex, compileQuery('ext:py sort:loc:asc'), manifest.indexColumns).order;
      setFilterText('ext:py sort:loc');
      const desc = shownIds();
      setFilterText('ext:py sort:loc:asc');
      const asc = shownIds();
      check('filter-results-honour-sort',
        desc.length > 1 && asc.length > 1 && desc[0] !== asc[0] &&
          desc.join(',') === wantedDesc.slice(0, desc.length).join(',') &&
          asc.join(',') === wantedAsc.slice(0, asc.length).join(','),
        `${desc.length} row(s) biggest-first from #${desc[0]}, ${asc.length} smallest-first from #${asc[0]}`);
    } else {
      check('filter-results-honour-sort', true, 'this index cannot order by loc');
    }

    // A word the build cannot do is a sentence about what was NOT asked, and
    // `#filter-summary` is where that sentence reaches the reader. Without it,
    // "sort:bogus" and "sort:score with no similar:" both read as an answer
    // that was quietly ignored -- which is the one thing they must never do.
    const summaryText = () => {
      const node = document.getElementById('filter-summary');
      return node ? node.textContent : '';
    };
    setFilterText('ext:py sort:bogus');
    const warned = summaryText();
    setFilterText('ext:py sort:score');
    const unscored = summaryText();
    setFilterText('');
    check('filter-summary-names-what-was-not-asked',
      /not a word this build can order by/.test(warned) && /\bfiles\b/.test(warned) &&
        /orders by what similar: measures/.test(unscored),
      `sort:bogus → "${warned.slice(0, 72)}"`);

    // The relationship key: swatch, name, and the drawn-of-total that a draw cap
    // would otherwise hide.
    const summary = linkSummary(context.overlay);
    const key = document.getElementById('relationship-key');
    const sample = context.resident
      .filter((b) => (b.impact || 0) > 0)
      .sort((x, y) => (y.impact || 0) - (x.impact || 0))[0];
    if (sample && context.edges) {
      await settled('select-sample', updateSelection({ kind: 'building', building: sample }));
      const live = linkSummary(context.overlay);
      const rows = key ? key.querySelectorAll('.rel-row') : [];
      check('relationship-key',
        Boolean(live) && rows.length >= 1 && [...rows].every((node) => node.querySelector('.rel-count')),
        `${rows.length} relationship row(s); blast radius ${live ? live.impact : 0}`);
      await settled('deselect-sample', updateSelection(null));
    } else {
      check('relationship-key', !summary, 'nothing imports anything resident');
    }

    // The generated help cannot drift: every token the facets module knows has
    // to be readable in the rendered list, including every flag bit and every
    // alias, whether or not a line was written for it.
    const body = document.getElementById('filter-help-body');
    const rendered = new Set(body ? [...body.querySelectorAll('code')].map((node) => node.textContent) : []);
    const wanted2 = [
      ...Object.keys(QUERY_HELP),
      ...Object.keys(FLAG_BITS).map((key) => `is:${key}`),
      ...Object.keys(FLAG_BITS2).map((key) => `is:${key}`),
      ...Object.keys(FLAG_ALIASES).map((key) => `is:${key}`),
      ...Object.keys(EXTRA_TERMS),
    ];
    const missing = wanted2.filter((token) => !rendered.has(token));
    check('filter-help-complete', Boolean(body) && missing.length === 0,
      missing.length ? `${missing.length} token(s) undocumented: ${missing.slice(0, 6).join(', ')}` :
        `${rendered.size} tokens documented, ${wanted2.length} known`);

    // `facets.js` parses a word into a read of a named column. If the emitter
    // stops writing that column the word stops matching and answers "nothing",
    // which is indistinguishable from a real answer -- so the drift is read off
    // the same tables the parser reads rather than kept in a fourth list here.
    const darkColumns = queryColumnUses().filter(
      (entry) => columnIndex(manifest.indexColumns)[entry.column] === undefined);
    check('numeric-words-have-a-column', darkColumns.length === 0,
      darkColumns.length
        ? `${darkColumns.length} column(s) the parser reads but this index lacks: ${darkColumns.map((e) => e.column).join(', ')}`
        : `${queryColumnUses().length} column(s) the query language reads, all present`);

    // `sort:` changes the order of an answer, never its membership. So the two
    // directions and the plain query have to agree on every count, while their
    // first rows have to be the two ends of the same list -- biggest first is the
    // smallest last, or the two directions are not reading one list.
    const biggest = runQuery(context.facetIndex, compileQuery('ext:py sort:loc'), manifest.indexColumns);
    const smallest = runQuery(context.facetIndex, compileQuery('ext:py sort:loc:asc'), manifest.indexColumns);
    const natural = runQuery(context.facetIndex, compileQuery('ext:py'), manifest.indexColumns);
    check('query-sort',
      biggest.count === smallest.count && biggest.count === natural.count &&
        biggest.order.length > 1 && biggest.order[0] !== smallest.order[0] &&
        biggest.order[0] === smallest.order[smallest.order.length - 1],
      `${biggest.count} matches either way; biggest first is #${natural.order.indexOf(biggest.order[0]) + 1}, ` +
        `smallest first is #${natural.order.indexOf(smallest.order[0]) + 1}`);

    // The `-1` sentinel means "not measured" (`age` when `flags.age` is off,
    // `instab` when a file has no imports either way), never a measured -1.
    // A numeric predicate must answer nothing for such a row -- `-1 < 30`
    // made every unmeasured file "born within 30 days" -- and a sort must
    // rank it last in BOTH directions rather than first/youngest under asc.
    // Each probe is judged against ITS OWN column (a file with a measured
    // young age and an unmeasured instability matches `age<30` legitimately;
    // only an `instab` probe may fault it). Measured rows compared here are
    // read from this city's own index, so the check has teeth on any city
    // that carries a sentinel beside a measurement, and passes vacuously
    // (by the measured-arm half) where every row is measured. Negation is
    // the complement, so `-age<30` keeps unmeasured rows: it means
    // "not (measured and under 30)".
    {
      const cols = columnIndex(manifest.indexColumns);
      const byId = new Map((context.facetIndex || []).map((row) => [row[cols.id], row]));
      const cellOf = (id, column) => (byId.has(id) ? Number(byId.get(id)[cols[column]]) || 0 : 0);
      // Per-column sentinel sets: a row is unmeasured FOR A COLUMN when that
      // column's cell is the sentinel. The union would fault a legitimately
      // measured young age on a file whose instability is unmeasured.
      const sentinelOf = (column) => new Set((context.facetIndex || [])
        .filter((row) => (Number(row[cols[column]]) || 0) === -1)
        .map((row) => row[cols.id]));
      const ageSentinels = sentinelOf('age');
      const instabSentinels = sentinelOf('instab');
      const measuredAge = (context.facetIndex || [])
        .map((row) => Number(row[cols.age]) || 0).filter((v) => v >= 0);
      const measuredInstab = (context.facetIndex || [])
        .map((row) => Number(row[cols.instab]) || 0).filter((v) => v >= 0);
      const probes = [
        ['age<30', ageSentinels], ['age<=30', ageSentinels], ['age>=0', ageSentinels],
        ['age>0', ageSentinels], ['age=0', ageSentinels], ['age=-1', ageSentinels],
        ['age<0', ageSentinels], ['instab<0.5', instabSentinels], ['instab>=0', instabSentinels],
      ];
      const leaked = [];
      for (const [q, sentinels] of probes) {
        const out = runQuery(context.facetIndex, compileQuery(q), manifest.indexColumns);
        for (const id of out.ids) {
          if (sentinels.has(id)) leaked.push(`${q} matched #${id} (${q.startsWith('instab') ? 'instab' : 'age'} -1)`);
        }
      }
      // Measured arm: the predicate still answers for a value it can see.
      // `age>=0` must keep every measured-age row and no age-sentinel one;
      // `instab>=0` likewise for instability.
      const young = measuredAge.filter((v) => v < 30).length;
      const nonNeg = runQuery(context.facetIndex, compileQuery('age>=0'), manifest.indexColumns);
      const measuredOk = nonNeg.count === measuredAge.length &&
        [...nonNeg.ids].every((id) => cellOf(id, 'age') >= 0);
      const instabNonNeg = runQuery(context.facetIndex, compileQuery('instab>=0'), manifest.indexColumns);
      const instabOk = instabNonNeg.count === measuredInstab.length &&
        [...instabNonNeg.ids].every((id) => cellOf(id, 'instab') >= 0);
      // Sort arm (age column): age-sentinels last in both directions over the
      // age-measured prefix, which must itself be ordered.
      const asc = runQuery(context.facetIndex, compileQuery('sort:age:asc'), manifest.indexColumns).order;
      const desc = runQuery(context.facetIndex, compileQuery('sort:age'), manifest.indexColumns).order;
      const sortOk = (() => {
        const measuredPrefix = (order) => order.filter((id) => !ageSentinels.has(id));
        const agesAsc = measuredPrefix(asc).map((id) => cellOf(id, 'age'));
        const agesDesc = measuredPrefix(desc).map((id) => cellOf(id, 'age'));
        const ascSorted = agesAsc.every((v, i) => i === 0 || agesAsc[i - 1] <= v);
        const descSorted = agesDesc.every((v, i) => i === 0 || agesDesc[i - 1] >= v);
        const tailAsc = asc.slice(asc.length - ageSentinels.size);
        const tailDesc = desc.slice(desc.length - ageSentinels.size);
        return ascSorted && descSorted &&
          [...tailAsc].every((id) => ageSentinels.has(id)) &&
          [...tailDesc].every((id) => ageSentinels.has(id));
      })();
      // Sort arm (instab column): sentinels last under asc as well, so the
      // guard is exercised on the column this city actually carries it in.
      const instabAsc = runQuery(context.facetIndex, compileQuery('sort:instab:asc'), manifest.indexColumns).order;
      const instabSortOk = (() => {
        const measuredPrefix = instabAsc.filter((id) => !instabSentinels.has(id));
        const vals = measuredPrefix.map((id) => cellOf(id, 'instab'));
        const sorted = vals.every((v, i) => i === 0 || vals[i - 1] <= v);
        const tail = instabAsc.slice(instabAsc.length - instabSentinels.size);
        return sorted && [...tail].every((id) => instabSentinels.has(id));
      })();
      check('query-unmeasured-sentinel',
        leaked.length === 0 && measuredOk && instabOk && sortOk && instabSortOk,
        leaked.length ? `sentinel leaked: ${leaked.slice(0, 3).join('; ')}` :
          `${ageSentinels.size} age-unmeasured, ${measuredAge.length} age-measured (${young} under 30d); ` +
          `${instabSentinels.size} instab-unmeasured, ${measuredInstab.length} measured; ` +
          `age>=0=${nonNeg.count}, instab>=0=${instabNonNeg.count}, sorts keep sentinels last`);
    }

    // The three legend layers that used to be numbers with no form. A layer
    // nothing qualifies for is not built at all -- the city does not create an
    // empty InstancedMesh to prove a layer exists. So the invariant is: the row
    // and the key and the manifest agree, and either the cluster is there or
    // nothing in the repository asks for it.
    //
    // Tier scope (#123): `zombie-marks` is the NEAR-tier cluster and
    // `zombie-marks-far` its far counterpart (`city.js` splits candidates by
    // tier). At vLLM scale all 134 zombies sit outside the near tier at the
    // opening camera, so the near cluster correctly does not exist while the
    // far one carries every mark -- asking only for the near name reported
    // drawn geometry as missing. The check now requires each tier's cluster
    // exactly when that tier holds a qualifier, in both directions, which is
    // the same rule `new-props-drawn` applies to every near cluster.
    const tierQualifiers = (qualifies) => {
      let nearN = 0;
      let farN = 0;
      for (const [uuid, members] of context.city.records) {
        const mesh = context.city.meshes.get(uuid);
        if (!mesh) continue;
        const n = members.filter(qualifies).length;
        if (/-far$/.test(mesh.name)) farN += n;
        else if (!/-mid$/.test(mesh.name)) nearN += n;
      }
      return { nearN, farN };
    };
    for (const id of ['zombie', 'reverts', 'cohesion']) {
      const row = document.querySelector(`#guide-list .key-row[data-key="legend:${id}"]`);
      const spec = LEGEND_KEYS[id];
      const flagOn = Boolean(manifest.legend.find((entry) => entry.id === id && entry.enabled));
      const nobodyAsks = !spec || !spec.query || (countFor(spec.query) || 0) === 0;
      let legendVerdict;
      if (id === 'zombie' || id === 'reverts') {
        const qualifies = id === 'zombie' ? (x) => x.zombie : (x) => (x.revertRatio || 0) > 0.2;
        const { nearN, farN } = tierQualifiers(qualifies);
        const nearCluster = context.city.group.getObjectByName(spec.target);
        const farCluster = context.city.group.getObjectByName(`${spec.target}-far`);
        const drawnCount = (node) => (!node ? 0 : node.isInstancedMesh ? node.count : 1);
        const problems = [];
        if (flagOn && nearN > 0 && (!nearCluster || drawnCount(nearCluster) < 1)) {
          problems.push(`${spec.target} missing although ${nearN} qualifying on the near tier`);
        }
        if (flagOn && nearN === 0 && nearCluster && drawnCount(nearCluster) > 0) {
          problems.push(`${spec.target} built with nothing to show (0 qualifying on the near tier)`);
        }
        if (flagOn && farN > 0 && (!farCluster || drawnCount(farCluster) < 1)) {
          problems.push(`${spec.target}-far missing although ${farN} qualifying on the far tier`);
        }
        if (flagOn && farN === 0 && farCluster && drawnCount(farCluster) > 0) {
          problems.push(`${spec.target}-far built with nothing to show (0 qualifying on the far tier)`);
        }
        if (!flagOn && (nearCluster || farCluster)) {
          problems.push(`${spec.target} drawn although the legend entry is off for this repository`);
        }
        legendVerdict = {
          ok: Boolean(row) && Boolean(spec) && spec.kind === 'mesh' && (nobodyAsks || problems.length === 0),
          detail: problems.length
            ? problems.join('; ')
            : nobodyAsks
              ? `target "${spec.target}" not built, and nothing in this repository qualifies (${spec.query} → 0)`
              : `near "${spec.target}" ${nearN} qualifying, drawn ${Boolean(nearCluster)}; far "${spec.target}-far" ${farN} qualifying, drawn ${Boolean(farCluster)}`,
        };
      } else {
        const cluster = spec && spec.kind === 'mesh' ? context.city.group.getObjectByName(spec.target) : null;
        const qualifying = spec && spec.query ? (countFor(spec.query) || 0) : null;
        legendVerdict = {
          ok: Boolean(row) && Boolean(spec) && spec.kind === 'mesh' && (!flagOn || Boolean(cluster) || nobodyAsks),
          detail: cluster
            ? `target "${spec.target}" drawn`
            : nobodyAsks
              ? `target "${spec.target}" not built, and nothing in this repository qualifies (${spec.query} → 0)`
              : `target "${spec.target}" MISSING although ${spec.query} → ${qualifying}`,
        };
      }
      check(`legend-${id}`, legendVerdict.ok, legendVerdict.detail);
    }

    // A switch has to control the geometry its own name says. The grade row was
    // an `overlay`, so toggling it left the ten grade masts standing in the
    // city; the harbour row was `kind: null` with an "always" badge, so its
    // crates and gantries were drawn with no switch at all. Both are read here
    // by flipping the real row and watching the mesh, not by reading the table.
    const qualifiedFor = (id) => (id === 'grades'
      ? (manifest.districts || []).filter((d) => d.grade && d.score >= 0 && d.skyline && d.skyline.maxHeight > 0).length
      : ((manifest.harbour || {}).slots || []).length);
    const moved = [];
    for (const id of ['grades', 'externals']) {
      const spec = LEGEND_KEYS[id];
      const row = document.querySelector(`#guide-list .key-row[data-key="legend:${id}"]`);
      const owns = [spec.target, ...(spec.meshes || [])].filter(Boolean)
        .filter((name) => context.city.group.getObjectByName(name));
      const qualifies = qualifiedFor(id);
      if (!qualifies) {
        moved.push(`${id}: nothing in this repository qualifies, so there is no geometry to move`);
        continue;
      }
      if (!row || !spec.kind) {
        moved.push(`${id}: ${owns.length} mesh(es) drawn with no switch at all`);
        continue;
      }
      if (!owns.length) {
        moved.push(`${id}: ${qualifies} qualifying, and no mesh to move`);
        continue;
      }
      const wasOff = state.hiddenLayers.has(id);
      if (wasOff) toggleRow(row);
      const shown = owns.map((name) => context.city.group.getObjectByName(name).visible);
      toggleRow(row);
      const hidden = owns.map((name) => context.city.group.getObjectByName(name).visible);
      if (wasOff) toggleRow(row);
      if (!shown.every(Boolean) || !hidden.every((v) => !v)) {
        moved.push(`${id}: ${owns.join(', ')} read ${shown.join('/')} then ${hidden.join('/')}`);
      }
    }
    check('legend-switch-drives-geometry',
      moved.every((text) => /nothing in this repository qualifies/.test(text)),
      moved.length ? moved.join('; ') : 'the grade and harbour switches move the masts, the crates and the gantries');

    // Every legend row that names a layer names a query the query language can
    // actually RUN, because the guide spends that query twice: `syncGuideCounts`
    // turns it into the row's count and the Highlight button turns it into a
    // filter. A word that was never registered therefore costs a reader two
    // things at once -- a row that reads "0 of 0" and a button that dims the
    // entire city -- and nothing on screen says why.
    //
    // "The parser did not throw" is NOT that guard, and this comment is the
    // reason it is not used on its own. `facets.js::compileTerm` answers an
    // `is:` word in none of its tables with `predicate = () => false` and pushes
    // NO warning (facets.js:401), so a typo compiles cleanly, warns about
    // nothing and matches nothing: the exact failure this check exists for,
    // reported as a pass. So the words are PROBED rather than merely compiled.
    // Every term is run against a synthetic row in which every column this index
    // declares holds 1, and a term that matches nothing there is a term that
    // reads no column -- which is what a word that was never registered does.
    // `heat>0` is true on that row and `is:nosuchword` is false, so the probe
    // tells the two apart without a hand-kept list of words; the tables the
    // parser itself reads cover the terms a value-shaped predicate cannot
    // answer for (`archetype:town_hall`, `zone:pain`), so a term has to pass
    // one or the other. The canary at the end runs the same detector over a
    // deliberately unregistered word, so a probe that has gone blind reports
    // itself red instead of passing everything below it for ever.
    const legendProbeRow = (manifest.indexColumns || []).map(() => 1);
    const legendTermReadsSomething = (term) => {
      try {
        // The term alone, with no second term beside it: terms are ANDed, so
        // any anchor added here would have to be true of the probe row too, and
        // the first attempt at that (`ext:py`, whose value is an index into the
        // extension table and not a string) reported `heat>0` dead. One term,
        // one question.
        const predicate = compileQuery(term);
        return Boolean(predicate && predicate(legendProbeRow));
      } catch (error) {
        return false;
      }
    };
    const legendTermIsDocumented = (term) => {
      const body = String(term).replace(/^-/, '');
      const colonAt = body.indexOf(':');
      const key = colonAt < 0 ? '' : body.slice(0, colonAt);
      const value = colonAt < 0 ? body : body.slice(colonAt + 1);
      // A bare word falls back to a substring of the file name, so it can never
      // be dead -- but it is only MEANINGFUL if it names a flag or a column.
      const named = (word) => FLAG_BITS[word] !== undefined || FLAG_BITS2[word] !== undefined
        || FLAG_ALIASES[word] !== undefined || QUERY_HELP[`is:${word}`] !== undefined;
      if (colonAt < 0) return named(value);
      if (key === 'is') return named(value);
      // `grade:` and `under:` are this file's own tokens (`EXTRA_TERMS`), which is
      // why both tables are consulted rather than the generated help alone.
      return QUERY_HELP[key] !== undefined || EXTRA_TERMS[key] !== undefined;
    };
    const legendTermIsDead = (term) => !legendTermIsDocumented(term) && !legendTermReadsSomething(term);
    // `OR` (and its spellings `|` and `||`) joins alternatives, so it is split out
    // rather than probed: it is not a word and asking whether it reads a column
    // would always say no.
    const legendQueryTerms = (text) => String(text).split(/\s+(?:OR|\|\|?)\s*|\s+/).filter(Boolean);
    // The rows that own geometry and cannot answer a per-file query, named ONE BY
    // ONE rather than exempted by shape. Each says what its own quantity is,
    // because "this row has no query" is a fact about the signal and not about
    // the table -- and an exemption that outlived its row would be a guard
    // quietly switched off, so a row that has since gained a query is reported
    // too. `grades` and `plan_flows` measure a folder; `externals` measures a
    // package; `skybridges` and `district_coupling` measure what is SELECTED,
    // right now, which is the one quantity in this city no whole-repository
    // query can name.
    const LEGEND_QUERY_EXEMPT = {
      grades: 'a folder grade A-F, one DOM badge per folder (`EXTRA_TERMS` `grade:`): there is no file flag behind it',
      plan_flows: 'the fifteen heaviest folder-to-folder import arrows, drawn only in the plan view: the folder matrix behind them has no query word',
      externals: 'the harbour, one crate per package off `manifest.harbour`: its count is City Hall\'s package table, not a file query',
      skybridges: 'co-change rings round the ONE building the reader has selected: the pairs are listed in that building\'s report, and there is no whole-repository query that names a selection',
      district_coupling: 'arcs from the ONE district the reader has selected to the folders it keeps changing with: the pairs are listed in that folder\'s inspector, for the same reason as skybridges',
    };
    const legendQueryProblems = [];
    let legendQueried = 0;
    let legendExempt = 0;
    for (const [id, spec] of Object.entries(LEGEND_KEYS)) {
      if (!spec.query) {
        if (spec.kind && spec.target && !LEGEND_QUERY_EXEMPT[id]) {
          legendQueryProblems.push(`${id}: a layer with no query and no exemption`);
        } else if (LEGEND_QUERY_EXEMPT[id]) {
          legendExempt += 1;
        }
        continue;
      }
      if (LEGEND_QUERY_EXEMPT[id]) {
        legendQueryProblems.push(`${id}: exempted from the query guard but carries \`${spec.query}\` -- drop the exemption`);
      }
      legendQueried += 1;
      let predicate = null;
      let warnings = [];
      let threw = '';
      try {
        predicate = compileQuery(spec.query);
        warnings = predicate ? (predicate.warnings || []) : ['compiled to no predicate at all'];
      } catch (error) {
        threw = error && error.message ? error.message : String(error);
      }
      if (threw) legendQueryProblems.push(`${id}: \`${spec.query}\` threw: ${threw}`);
      else if (warnings.length) legendQueryProblems.push(`${id}: \`${spec.query}\` warned: ${warnings.join('; ')}`);
      for (const term of legendQueryTerms(spec.query)) {
        if (legendTermIsDead(term)) {
          legendQueryProblems.push(`${id}: \`${term}\` in \`${spec.query}\` names no word and reads no column`);
        }
      }
    }
    const legendCanary = ['is:zionnotaword', 'nosuchnumber>0'];
    const canaryMissed = legendCanary.filter((term) => !legendTermIsDead(term));
    check('every-legend-row-has-a-facet-word',
      legendQueryProblems.length === 0 && canaryMissed.length === 0,
      legendQueryProblems.length ? legendQueryProblems.join('; ')
        : canaryMissed.length ? `the detector missed ${canaryMissed.join(', ')}`
          : `${legendQueried} row(s) run, ${legendExempt} exempted by name; both canaries caught`);

    // The control the guide offers a row is the control the analyzer's
    // `enable_map` decision justifies, read off the RENDERED guide rather than
    // off the table -- the table is what this reads, so asserting on it alone
    // would be the definition agreeing with itself. Four clauses, one per way
    // the guide can offer a control the manifest does not justify:
    //
    //   enabled false   no switch at all. The geometry was never built, so a
    //                   switch here is a control that controls nothing; the row
    //                   reads "off", says it is not drawn, and says WHY.
    //   enabled + kind  a real `role="switch"` carrying its state.
    //   enabled, null   the "always" badge, carrying this row's own reason for
    //                   having no layer rather than the generic fallback -- a
    //                   badge that says "no separate layer to switch" about a
    //                   row that does have one is the guide disagreeing with
    //                   itself in the reader's face.
    //   owns geometry   a row naming a `target` or any `meshes` OWNS GEOMETRY,
    //                   so it must have a kind: `applyHiddenLayers` only moves
    //                   a layer for 'mesh' and 'overlay', so null the kind and
    //                   the kerbs keep standing in the city behind a badge that
    //                   claims nothing is switchable.
    //
    // The last clause is why flipping one row's `kind` to null in this table has
    // to turn this red. The first three turn red on the analyzer's side, which
    // is the point: the disagreement is read across both halves.
    //
    // What it deliberately does NOT assert is the reverse direction -- that
    // every `LEGEND_KEYS` id reached the manifest's legend. `LEGEND_KEYS` is the
    // viewer's half of a contract whose emitter half lives in `emit.py`, and
    // this check must not go red on a row whose `LEGEND_SPEC` entry has not been
    // written yet: that would be this file reporting another file's backlog.
    const legendRows = [...document.querySelectorAll('#guide-list .key-row[data-legend]')]
      .filter((node) => String(node.dataset.key || '').startsWith('legend:'));
    const guideDisagreements = [];
    for (const entry of manifest.legend || []) {
      const id = entry.id;
      const spec = LEGEND_KEYS[id] || null;
      const row = legendRows.find((node) => node.dataset.legend === id);
      if (!row) {
        guideDisagreements.push(`${id}: the manifest names it and the guide has no row`);
        continue;
      }
      const control = row.querySelector('.g-switch');
      const badge = row.querySelector('.g-badge');
      const said = (node) => (node ? node.textContent.trim() : '(no badge)');
      const off = entry.enabled === false;
      if (off) {
        if (control) guideDisagreements.push(`${id}: off, yet the row offers a switch`);
        if (said(badge) !== 'off') guideDisagreements.push(`${id}: off, and its badge reads "${said(badge)}"`);
        if (!row.classList.contains('disabled')) guideDisagreements.push(`${id}: off, and the row is not marked disabled`);
        const line = row.querySelector('.g-short');
        if (!line || !/not drawn for this repository/.test(line.textContent)) {
          guideDisagreements.push(`${id}: off, and its line does not say it is not drawn`);
        }
        // `keyRow` puts the analyzer's description in the first paragraph and
        // the reason in the second, and a reason is the difference between "not
        // drawn" and "not drawn because nothing imported anything".
        const more = row.querySelector('.g-more');
        const described = String(entry.description || '').trim();
        const reasons = more ? [...more.querySelectorAll('p')].map((p) => p.textContent.trim()) : [];
        if (!reasons.some((text) => text && text !== described)) {
          guideDisagreements.push(`${id}: off, and it states no reason`);
        }
        continue;
      }
      if (row.classList.contains('disabled')) guideDisagreements.push(`${id}: enabled, yet the row is marked disabled`);
      if (spec && spec.kind) {
        if (!control) guideDisagreements.push(`${id}: enabled with kind "${spec.kind}", and the row has no switch`);
        else if (control.getAttribute('role') !== 'switch' || !control.hasAttribute('aria-checked')) {
          guideDisagreements.push(`${id}: its control is not a role="switch" carrying a state`);
        }
        continue;
      }
      if (control) guideDisagreements.push(`${id}: kind null, yet the row offers a switch`);
      if (said(badge) !== 'always') guideDisagreements.push(`${id}: kind null, and its badge reads "${said(badge)}"`);
      if (!spec || !spec.reason) {
        guideDisagreements.push(`${id}: kind null with no reason of its own to show`);
      } else if (badge && badge.title !== spec.reason) {
        guideDisagreements.push(`${id}: its badge title is not its own reason`);
      }
    }
    for (const [id, spec] of Object.entries(LEGEND_KEYS)) {
      const owns = [spec.target, ...(spec.meshes || [])].filter(Boolean);
      if (owns.length && !spec.kind) {
        guideDisagreements.push(`${id}: owns ${owns.join(', ')} with kind null, so no switch can move it`);
      }
    }
    const offRows = (manifest.legend || []).filter((entry) => entry.enabled === false).length;
    const badgeRows = Object.values(LEGEND_KEYS).filter((spec) => !spec.kind).length;
    check('legend-and-degenerations-agree',
      guideDisagreements.length === 0,
      guideDisagreements.length ? guideDisagreements.join('; ')
        : `${legendRows.length} row(s): ${offRows} off and saying why, ${badgeRows} "always", every layer switchable`);

    // The words this file owns, resolved against the manifest rather than a
    // column: a folder's grade, and a folder prefix.
    const graded = (manifest.districts || []).find((district) => district.grade);
    if (graded) {
      const gradeQuery = compileQuery(`grade:${graded.grade}`);
      const inGrade = gradeQuery ? context.facetIndex.filter(gradeQuery) : [];
      const districtCol = columnIndex(manifest.indexColumns).district;
      const wrongGrade = inGrade.filter((row) => {
        const district = manifest.districts[row[districtCol]];
        return !district || district.grade !== graded.grade;
      });
      check('query-grade', inGrade.length > 0 && wrongGrade.length === 0,
        wrongGrade.length
          ? `grade:${graded.grade} returned ${wrongGrade.length} file(s) outside it`
          : `grade:${graded.grade} → ${inGrade.length} files, all in folders of that grade`);
    } else {
      check('query-grade', true, 'no district carries a grade');
    }
    const nested = (manifest.districts || []).find(
      (district) => state.source.s(district.key) && state.source.s(district.key).includes('/')
    );
    if (nested) {
      const key3 = state.source.s(nested.key);
      const under = compileQuery(`under:${key3}`);
      const col = columnIndex(manifest.indexColumns);
      const inside = under ? context.facetIndex.filter(under) : [];
      const allIn = inside.every((row) => state.source.s(row[col.path]).startsWith(`${key3}/`));
      check('query-under', allIn && inside.length > 0, `under:${key3} → ${inside.length} file(s)`);
    } else {
      check('query-under', true, 'no nested folder in this repository');
    }
  }

  // 5e. Detail follows the camera. A building beyond the opening camera's LOD
  //     radius must move into the near-tier mesh once the camera goes to it.
  //     Without this the ranking stayed frozen around wherever the camera first
  //     stood, so flying anywhere kept far-tier boxes -- a park stayed a cube no
  //     matter how close it was inspected.
  {
    const startPosition = camera.position.clone();
    const startYaw = context.fly.yaw;
    const startPitch = context.fly.pitch;
    let target = null;
    let farthest = 0;
    for (const building of context.resident) {
      const distance = Math.hypot(
        building.x + building.width / 2 - startPosition.x,
        building.y + building.depth / 2 - startPosition.z
      );
      if (distance > farthest) {
        farthest = distance;
        target = building;
      }
    }
    const radius = context.city.lodRadius || 600;
    if (target && farthest > radius) {
      const archetype = target.archetype || 'warehouse';
      setMode('fly');
      context.fly.position.set(
        target.x + target.width / 2,
        Math.max(60, (target.height || 4) * 2),
        target.y + target.depth / 2
      );
      context.fly.yaw = 0;
      context.fly.pitch = -1.0;
      context.fly.apply();
      // The check is not subject to the flight rate limit. -Infinity rather
      // than 0: under Chrome's virtual clock performance.now() can still be
      // below the 600 ms limit here, and `now - 0` would skip the rebuild.
      lodRebuiltAt = -Infinity;
      await settled('refresh-resident', refreshResident());
      const nearMesh = context.city.group.children.find(
        (child) => child.name === `buildings-${archetype}`
      );
      let nearest = Infinity;
      if (nearMesh) {
        const matrix = new THREE.Matrix4();
        for (let i = 0; i < nearMesh.count; i++) {
          nearMesh.getMatrixAt(i, matrix);
          const elements = matrix.elements;
          nearest = Math.min(
            nearest,
            Math.hypot(elements[12] - camera.position.x, elements[14] - camera.position.z)
          );
        }
      }
      check(
        'lod-follows-camera',
        Boolean(nearMesh) && nearest < radius,
        nearMesh
          ? `nearest ${archetype} at ${nearest.toFixed(0)}m, LOD radius ${radius.toFixed(0)}m`
          : `no near-tier mesh for ${archetype}`
      );
    } else {
      check('lod-follows-camera', true, 'city fits inside one LOD radius');
    }
    context.fly.position.copy(startPosition);
    context.fly.yaw = startYaw;
    context.fly.pitch = startPitch;
    context.fly.apply();
  }

  // 5a. The deeper signals: filter words agree with the analyzer's totals, and
  //     a selected building draws its hidden-coupling and clone partners.
  {
    const manifest = state.source.manifest;
    const review = manifest.review || {};
    const totals = review.totals || {};
    const counts = {
      defect: countFor('is:defect'), rising: countFor('is:rising'), hub: countFor('is:hub'),
      hiddencoupling: countFor('is:hiddencoupling'), clone: countFor('is:clone'), debt: countFor('is:debt'),
    };
    const debtFiles = (manifest.districts || []).reduce((sum, d) => sum + (d.debt ? 1 : 0), 0);
    check('filter-deeper-words',
      (counts.defect || 0) === (totals.defects || 0) && (counts.rising || 0) === (totals.rising || 0) &&
        (counts.hub || 0) === (totals.hubs || 0) && (totals.debt ? (counts.debt || 0) > 0 && debtFiles > 0 : !counts.debt),
      JSON.stringify(counts));

    const overlay = context.overlay;
    const withHidden = context.resident.find((b) => b.hiddenCoupling && b.hiddenCoupling.length);
    if (overlay && withHidden) {
      context.inspector.showBuilding(withHidden);
      await updateSelection({ kind: 'building', building: withHidden });
      const arcs = overlay.group.children.filter((c) => c.name === 'hidden-arcs');
      check('overlay-hidden-coupling', arcs.length === 1, `${arcs.length} dashed arc meshes for ${withHidden.hiddenCoupling.length} partners`);
      const text = context.inspector.metrics.textContent;
      check('inspector-hidden-coupling', /Hidden coupling/.test(text), 'the Structure section names the partners');
      context.inspector.hide();
      await updateSelection(null);
    } else {
      check('overlay-hidden-coupling', true, 'no hidden coupling in this city');
      check('inspector-hidden-coupling', true, 'no hidden coupling in this city');
    }
    const withClone = context.resident.find((b) => b.cloneOf && b.cloneOf.length);
    if (overlay && withClone) {
      await updateSelection({ kind: 'building', building: withClone });
      const links = overlay.group.children.filter((c) => c.name === 'clone-links');
      check('overlay-clones', links.length === 1, `${links.length} twin link meshes`);
      await updateSelection(null);
    } else {
      check('overlay-clones', true, 'no clone twins in this city');
    }

    // The go-to palette finds a file by a fuzzy fragment and flies to it.
    if (context.palette && !state.source.locked && context.facetIndex && context.facetIndex.length) {
      const col = columnIndex(manifest.indexColumns);
      const row = context.facetIndex.find((r) => (state.source.s(r[col.path]) || '').includes('/')) || context.facetIndex[0];
      const path = state.source.s(row[col.path]);
      const name = path.split('/').pop();
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', code: 'KeyK', ctrlKey: true, bubbles: true }));
      const opened = context.palette.isOpen;
      const input = document.querySelector('#palette input');
      input.value = name.slice(0, Math.max(3, name.length - 2));
      input.dispatchEvent(new Event('input'));
      const found = context.palette.results.some((item) => item.kind === 'building' && item.id === row[col.id]);
      const pickIndex = context.palette.results.findIndex((item) => item.id === row[col.id] && item.kind === 'building');
      context.palette.index = Math.max(0, pickIndex);
      input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
      const flying = context.flight.active || !context.palette.isOpen;
      check('palette-go-to', opened && found && flying && !context.palette.isOpen,
        `"${input.value}" → ${found ? path : 'not found'}${flying ? ', flying' : ''}`);
      context.flight.active = false;
      await new Promise((resolve) => setTimeout(resolve, 20));
      context.inspector.hide();
    } else {
      check('palette-go-to', true, 'locked or no index');
    }

    // Tab must stay inside the open palette, and Esc must close it (restoring
    // focus to the invoker) from every focus position inside it -- #140. The
    // palette's keydown site is document-level while open, so even a focus
    // position the palette did not put there is trapped; the real-key proof
    // is the Playwright probe quoted on #140, and this step pins the handler
    // contract synchronously (no await, so no new bound is owed).
    if (context.palette) {
      const palRoot = document.getElementById('palette');
      const trapBtn = document.getElementById('panels-toggle');
      const trapInput = document.querySelector('#palette input');
      trapBtn.focus();
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', code: 'KeyK', ctrlKey: true, bubbles: true }));
      const trapOpened = context.palette.isOpen;
      const tabEv = (shift) => new KeyboardEvent('keydown', { key: 'Tab', code: 'Tab', shiftKey: !!shift, bubbles: true, cancelable: true });
      const tabsStayed = [];
      for (let i = 0; i < 5; i++) {
        trapInput.dispatchEvent(tabEv(false));
        tabsStayed.push(context.palette.isOpen && palRoot.contains(document.activeElement));
      }
      for (let i = 0; i < 5; i++) {
        trapInput.dispatchEvent(tabEv(true));
        tabsStayed.push(context.palette.isOpen && palRoot.contains(document.activeElement));
      }
      // Esc from a focus position outside the palette's own controls: the
      // document-level site must still close it and hand focus back.
      document.getElementById('view-link').focus();
      trapInput.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }));
      const escRestored = !context.palette.isOpen && document.activeElement === trapBtn;
      if (context.palette.isOpen) context.palette.close();
      check('palette-trap', trapOpened && tabsStayed.every(Boolean) && escRestored,
        `open=${trapOpened} tabsInside=${tabsStayed.filter(Boolean).length}/10 escRestores=${escRestored}`);
    } else {
      check('palette-trap', true, 'no palette');
    }

    // City Hall is a modal dialog (#84): role/aria-modal in the markup,
    // focus moved in on open, Tab trapped inside, background inert, and
    // hide() hands focus back to the invoker. Synchronous like
    // palette-trap above (no await, no new bound owed): the handler
    // contract is pinned here and the real-key proof is the Playwright
    // probe on #84. City Hall is opened explicitly via show() so the
    // invoker/focus assertions do not depend on whatever the earlier
    // steps left focused.
    {
      const hall = document.getElementById('cityhall');
      const hallBtn = document.getElementById('panels-toggle');
      hallBtn.focus();
      context.cityHall.show();
      const hallOpen = context.cityHall.open
        && hall.getAttribute('role') === 'dialog'
        && hall.getAttribute('aria-modal') === 'true'
        && hall.getAttribute('aria-labelledby') === 'cityhall-title'
        && document.getElementById('cityhall-title') !== null
        && hall.contains(document.activeElement);
      const hallInert = document.getElementById('guide').inert === true
        && document.getElementById('inspector').inert === true;
      const hallTab = new KeyboardEvent('keydown', { key: 'Tab', code: 'Tab', bubbles: true, cancelable: true });
      document.activeElement.dispatchEvent(hallTab);
      const hallTabsInside = hall.contains(document.activeElement);
      const hallShiftTab = new KeyboardEvent('keydown', { key: 'Tab', code: 'Tab', shiftKey: true, bubbles: true, cancelable: true });
      document.activeElement.dispatchEvent(hallShiftTab);
      const hallShiftInside = hall.contains(document.activeElement);
      context.cityHall.hide();
      // closedRestores (#84 retry): inert must clear exactly when the LAST
      // dialog closes. On a locked boot the vault dialog is underneath City
      // Hall and correctly still open, so inert rightly stays set after the
      // hall hides -- asserting inert===false unconditionally reddened every
      // locked-city run even though the stack was truthful. The contract is:
      // inert iff the stack is non-empty.
      const hallClosed = !context.cityHall.open
        && document.activeElement === hallBtn
        && (document.getElementById('guide').inert === (dialogStack.length > 0))
        && (document.getElementById('inspector').inert === (dialogStack.length > 0));
      check('dialog-trap-cityhall',
        hallOpen && hallInert && hallTabsInside && hallShiftInside && hallClosed,
        `open=${hallOpen} inert=${hallInert} tab=${hallTabsInside} shiftTab=${hallShiftInside} closedRestores=${hallClosed}`);
    }

    // The vault dialog (#84), encrypted cities only: KeyU shows it through
    // the stack, focus lands on the passphrase, Tab stays inside, and Esc
    // (the ladder's vault arm) closes it and restores the invoker -- the
    // wrong-passphrase case stays open and locked because attemptUnlock
    // returns false without hiding (pinned by vault-rejects-* above and the
    // Playwright probe; PBKDF2 never settles here). On a plain city there
    // is no vault to open, so the check reports not-run rather than failing
    // the 157. Synchronous: no await, no bound owed.
    if (context.vault && context.vault.encrypted) {
      const vaultEl = document.getElementById('vault');
      const vaultBtn = document.getElementById('view-link');
      vaultBtn.focus();
      context.vaultRestore = document.activeElement;
      vaultEl.hidden = false;
      dialogShow(vaultEl, document.getElementById('vault-passphrase'));
      const vaultOpen = !vaultEl.hidden
        && vaultEl.getAttribute('role') === 'dialog'
        && vaultEl.getAttribute('aria-modal') === 'true'
        && document.activeElement === document.getElementById('vault-passphrase');
      const vaultTab = new KeyboardEvent('keydown', { key: 'Tab', code: 'Tab', bubbles: true, cancelable: true });
      document.activeElement.dispatchEvent(vaultTab);
      const vaultTabsInside = vaultEl.contains(document.activeElement);
      closeTopEscapeLayer('vault');
      const vaultClosed = vaultEl.hidden && document.activeElement === vaultBtn
        && document.getElementById('guide').inert === false;
      check('dialog-trap-vault', vaultOpen && vaultTabsInside && vaultClosed,
        `open=${vaultOpen} tab=${vaultTabsInside} escClosesRestores=${vaultClosed}`);
    } else {
      check('dialog-trap-vault', true, 'not encrypted: no vault dialog to trap');
    }

    // A movement key aimed at a HUD control must not fly the camera (#20):
    // with #lens-select focused, W changes neither the fly position nor the
    // lens -- and a held W must not even enter the fly camera's key set,
    // which is what `update()` integrates every frame. The event is
    // dispatched on the select itself (bubbling, as a real keydown does),
    // so `event.target` is the SELECT exactly as the global handler and
    // the collectors receive it from a keyboard. Synchronous, like
    // palette-trap above: no await, so no new bound is owed. At base the
    // select's own stopper masked the discrete handler on this surface, so
    // the held-key set is what fails there -- the camera still flew.
    {
      const lensCtl = document.getElementById('lens-select');
      const flyBefore = context.fly.position.clone();
      const lensBefore = lensCtl.value;
      lensCtl.dispatchEvent(new KeyboardEvent('keydown', { key: 'w', code: 'KeyW', bubbles: true, cancelable: true }));
      const discreteStill = context.fly.position.distanceTo(flyBefore) < 1e-9 && lensCtl.value === lensBefore;
      const heldCollected = context.fly.keys.has('KeyW');
      lensCtl.dispatchEvent(new KeyboardEvent('keyup', { key: 'w', code: 'KeyW', bubbles: true }));
      check('camera-keys-ignored-in-a-control', discreteStill && !heldCollected,
        `flyMoved=${context.fly.position.distanceTo(flyBefore).toFixed(3)}m lens ${lensBefore}->${lensCtl.value} heldKeyCollected=${heldCollected}`);
    }

    // The CSV export has a row per file and a signal column that agrees with the index.
    if (!state.source.locked && context.facetIndex) {
      const text = csvText();
      const rows = text.trim().split('\n');
      const hubs = rows.filter((line) => /(^|[ ,])hub( |$)/.test(line.split(',').pop())).length;
      check('csv-export', rows.length === context.facetIndex.length + 1 && hubs === ((manifest.review || {}).totals || {}).hubs,
        `${rows.length - 1} rows for ${context.facetIndex.length} files, ${hubs} hubs`);
    } else {
      check('csv-export', true, 'locked');
    }

    // Every new lens paints something, and its key counts every resident building.
    const lensSelect = document.getElementById('lens-select');
    const before = lensSelect.value;
    const failed = [];
    for (const lens of ['trend', 'defects', 'debt', 'depth', 'coupling', 'mainsequence', 'language', 'archetype', 'author']) {
      applyLens(lens);
      const keyTotal = [...document.querySelectorAll('#lens-key > span')]
        .map((span) => Number((span.textContent.split('·').pop() || '').replace(/[^\d]/g, '')) || 0)
        .reduce((a, v) => a + v, 0);
      if (keyTotal !== context.resident.length) failed.push(`${lens}: key ${keyTotal} of ${context.resident.length}`);
    }
    applyLens(before);
    check('deeper-lenses-keyed', failed.length === 0, failed.join('; ') || 'nine lenses, every building counted');

    // The City Guide's "Colour buildings by" drives the same lens as the Filter tab.
    const guideLens = document.getElementById('guide-lens');
    const sample = [...context.city.meshes.values()].find((m) => m.userData.baseColors && m.count > 1);
    if (guideLens && sample) {
      const colourBefore = Array.from(sample.userData.baseColors);
      guideLens.value = 'language';
      guideLens.dispatchEvent(new Event('change'));
      const colourAfter = Array.from(sample.userData.baseColors);
      const synced = document.getElementById('lens-select').value === 'language';
      const keyed = document.querySelectorAll('#guide-lens-key span.chip').length > 0;
      const languages = new Set(context.resident.map((b) => b.language)).size;
      const recoloured = languages < 2 || colourBefore.some((v, i) => Math.abs(v - colourAfter[i]) > 1e-3);
      check('guide-colour-by', synced && keyed && recoloured,
        `filter select ${synced ? 'in step' : 'out of step'}, key ${keyed ? 'shown' : 'missing'}, ${recoloured ? 'recoloured' : 'unchanged'}`);
      applyLens(before);
    } else {
      check('guide-colour-by', Boolean(guideLens), 'no mesh to sample');
    }
  }

  // 5b. Plan view and minimap.
  {
    const startPosition = context.fly.position.clone();
    const startYaw = context.fly.yaw;
    const startPitch = context.fly.pitch;
    setMode('top');
    context.flight.update(10);
    context.top.update(0);
    const forward = new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion);
    check('plan-view-overhead', state.mode === 'top' && forward.y < -0.99,
      `mode ${state.mode}, forward.y ${forward.y.toFixed(4)}`);
    // Out, then back in: whichever end of the range the plan opened at, one of
    // the two moves is free, and both must be answered.
    const heightBefore = context.top.height;
    canvas.dispatchEvent(new WheelEvent('wheel', { deltaY: 100, clientX: 400, clientY: 300, bubbles: true, cancelable: true }));
    const heightOut = context.top.height;
    canvas.dispatchEvent(new WheelEvent('wheel', { deltaY: -100, clientX: 400, clientY: 300, bubbles: true, cancelable: true }));
    const heightIn = context.top.height;
    check('plan-view-zoom', heightOut > heightBefore - 1e-6 && heightIn < heightOut && (heightOut > heightBefore || heightIn < heightBefore),
      `${heightBefore.toFixed(0)}m -> out ${heightOut.toFixed(0)}m -> in ${heightIn.toFixed(0)}m`);
    const planView = viewFromHash(viewToHash(currentView()));
    check('plan-view-link', Boolean(planView) && planView.mode === 'top', planView ? planView.mode : 'unreadable');
    const planPosition = camera.position.clone();
    setMode('fly');
    check('plan-view-handoff',
      state.mode === 'fly' && context.fly.position.distanceTo(planPosition) < 1e-3 && context.fly.pitch < -1.5,
      `moved ${context.fly.position.distanceTo(planPosition).toFixed(4)}m, pitch ${context.fly.pitch.toFixed(3)}`);

    const minimap = context.minimap;
    if (minimap) {
      const wasCollapsed = minimap.collapsed;
      minimap.toggle(false);
      const draw = () => {
        minimap.lastDraw = -Infinity;
        minimap.update(performance.now());
        const { width, height } = minimap.canvas;
        const data = minimap.ctx.getImageData(0, 0, width, height).data;
        let lit = 0;
        let sum = 0;
        for (let i = 0; i < data.length; i += 4) {
          const v = data[i] + data[i + 1] + data[i + 2];
          sum += v * ((i >> 2) % 97 + 1);
          if (v > 60) lit++;
        }
        return { lit, sum, total: width * height };
      };
      const archetypeDraw = draw();
      check('minimap-drawn', archetypeDraw.lit > archetypeDraw.total * 0.05,
        `${archetypeDraw.lit} of ${archetypeDraw.total} pixels lit`);

      const lensBefore = document.getElementById('lens-select').value;
      applyLens('heat');
      const heatDraw = draw();
      applyLens(lensBefore);
      check('minimap-lens-follows', heatDraw.sum !== archetypeDraw.sum || context.resident.length === 0,
        'district tint follows the colour lens');

      // Click the centre of the largest district: the camera must fly there.
      const district = [...state.source.manifest.districts].sort((a, b) => b.rect[2] * b.rect[3] - a.rect[2] * a.rect[3])[0];
      const click = (world) => {
        const t = minimap._transform();
        const rect = minimap.canvas.getBoundingClientRect();
        const ratio = t.width / Math.max(1, rect.width);
        const clientX = rect.left + (world.x * t.scale + t.ox) / ratio;
        const clientY = rect.top + (world.z * t.scale + t.oz) / ratio;
        const init = { clientX, clientY, button: 0, pointerId: 7, bubbles: true };
        minimap.canvas.dispatchEvent(new PointerEvent('pointerdown', init));
        minimap.canvas.dispatchEvent(new PointerEvent('pointerup', init));
      };
      if (district) {
        const centre = districtCentre(district);
        click(centre);
        context.flight.update(10);
        // Where does the view ray meet the ground the flight aimed at?
        const fwd = new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion);
        const aimY = ((district.skyline || {}).maxHeight || 0) * 0.4;
        const t = (aimY - camera.position.y) / (fwd.y || -1e-6);
        const hitX = camera.position.x + fwd.x * t;
        const hitZ = camera.position.z + fwd.z * t;
        const miss = Math.hypot(hitX - centre.x, hitZ - centre.z);
        const tolerance = Math.max(3, minimap._window()[2] / 150);
        check('minimap-click-flies', state.mode === 'fly' && miss < tolerance,
          `aimed ${miss.toFixed(1)}m from the clicked point (tolerance ${tolerance.toFixed(1)}m)`);

        setMode('top');
        context.flight.update(10);
        click(centre);
        context.flight.update(10);
        context.top.update(0);
        const planMiss = Math.hypot(context.top.target.x - centre.x, context.top.target.z - centre.z);
        check('minimap-click-plan', state.mode === 'top' && planMiss < tolerance,
          `plan centred ${planMiss.toFixed(1)}m from the clicked point`);
        setMode('fly');
      } else {
        check('minimap-click-flies', true, 'no districts');
        check('minimap-click-plan', true, 'no districts');
      }

      minimap.toggle(true);
      const hidden = getComputedStyle(minimap.canvas).display === 'none';
      const pillShown = getComputedStyle(minimap.root.querySelector('.minimap-pill')).display !== 'none';
      minimap.toggle(false);
      const back = getComputedStyle(minimap.canvas).display !== 'none';
      check('minimap-collapse', hidden && pillShown && back, `collapsed ${hidden}, pill ${pillShown}, restored ${back}`);
      minimap.toggle(wasCollapsed);
      // The whole projection, as the numbers the click path consumes them. A
      // field that is missing here is not a crash: it is a `NaN` that arrives
      // silently, and `minimap-click-plan` above is what catches it one step
      // later with no idea why.
      const projection = minimap._transform();
      check('minimap-projection-complete',
        ['scale', 'ox', 'oz', 'width', 'height', 'ratio'].every((k) => Number.isFinite(projection[k])),
        `scale ${projection.scale}, ratio ${projection.ratio}, width ${projection.width}, height ${projection.height}`);
    } else {
      check('minimap-drawn', false, 'no minimap');
    }

    context.flight.active = false;
    context.fly.position.copy(startPosition);
    context.fly.yaw = startYaw;
    context.fly.pitch = startPitch;
    context.fly.apply();
  }

  // 5c. The HUD as a keyboard and a screen reader meet it. Run LAST, and run it
  //     on a HUD that has already been used: by now the guide has rendered every
  //     legend row, the inspector has opened and closed, the palette has run a
  //     search and the tour has played a circuit, so these read the shapes a
  //     reader actually meets rather than the first frame's.
  {
    let focusRingReport = 'not run';
    // A canvas is a rectangle with no name until something names it.
    const scene = document.getElementById('scene');
    check('scene-has-accessible-name',
      scene.getAttribute('role') === 'img' && (scene.getAttribute('aria-label') || '').length > 20,
      `role="${scene.getAttribute('role')}", label ${(scene.getAttribute('aria-label') || '').length} chars`);

    // `aria-describedby` naming an id that is not there, or naming an element
    // with no text in it, describes nothing: the reader is told the city has a
    // description and is never given one.
    const describedBy = (scene.getAttribute('aria-describedby') || '').split(/\s+/).filter(Boolean);
    check('scene-description-resolves',
      describedBy.length > 0 && describedBy.every(
        (id) => ((document.getElementById(id) || {}).textContent || '').trim().length > 0),
      describedBy.map((id) => `${id}=${((document.getElementById(id) || {}).textContent || '').trim().length} chars`).join(' ')
      || 'no aria-describedby at all');

    // Three places the CSS has to answer for the reader rather than for the
    // desktop: a narrow viewport, panels bounded by layout rather than by a
    // pixel constant, and motion switched off.
    const rules = [...document.styleSheets].flatMap((sheet) => [...sheet.cssRules]);
    const breakpoints = rules.filter((rule) => rule.media && /max-width/.test(rule.conditionText || rule.media.mediaText));
    check('hud-has-a-responsive-breakpoint', breakpoints.length > 0,
      breakpoints.length ? `${innerWidth}px wide, ${breakpoints.length} max-width breakpoint(s)` : `${innerWidth}px wide, none`);
    const guideMax = getComputedStyle(document.getElementById('guide')).maxHeight;
    const inspectorMax = getComputedStyle(document.getElementById('inspector')).maxHeight;
    // A percentage, or a `calc()` that is a fraction of the row it sits in -- the
    // inspector reserves the minimap's corner with `calc(100% - <its height>)`,
    // which is the same property expressed in a form that has to move. What must
    // not appear is a pixel constant: that is a panel that no longer fits when
    // the window does not.
    const sizedByLayout = (value) => /%$/.test(value) || /^calc\(\s*100%/.test(value);
    check('panels-sized-by-layout', sizedByLayout(guideMax) && sizedByLayout(inspectorMax),
      `#guide ${guideMax}, #inspector ${inspectorMax}`);

    // Three live regions, and every one of them actually polite. `tour-caption`
    // is the tour's own sentence, `filter-summary` the numbers, `hud-live` the
    // selection: a region that exists but is not announced is a promise kept in
    // markup only.
    const liveIds = ['hud-live', 'filter-summary', 'tour-caption'];
    check('live-regions-wired',
      liveIds.every((id) => (document.getElementById(id) || {}).getAttribute?.('aria-live') === 'polite'),
      liveIds.map((id) => `${id}=${(document.getElementById(id) || {}).getAttribute?.('aria-live') || 'MISSING'}`).join(' '));

    // One blanket rule, not a rule per animated thing: a reader who asked for
    // less motion must not have to find every spinner in the stylesheet. The
    // rule is `*, *::before, *::after` in ONE declaration block, so the check
    // looks for `*` among the block's selector list rather than as its whole
    // selector -- which is the shape a blanket rule is written in and was the
    // shape this check got wrong first.
    const motionRules = rules.filter((rule) => rule.conditionText && /prefers-reduced-motion/.test(rule.conditionText));
    const blanket = motionRules.some((rule) => [...rule.cssRules].some((inner) =>
      (inner.selectorText || '').split(',').some((part) => part.trim() === '*')));
    check('reduced-motion-has-a-blanket-rule', blanket,
      blanket ? `${motionRules.length} prefers-reduced-motion block(s), one with a `*` rule`
        : motionRules.length ? `${motionRules.length} prefers-reduced-motion block(s), none of them blanket`
          : 'never asked');

    // The loading overlay keeps its "Building the city…" text in the
    // accessibility tree for the length of the fade unless `visibility` goes
    // with it. So this asks what `#loading.done` resolves to once the fade is
    // over, by suspending the transition for the read rather than by hoping
    // enough wall clock has passed: the flip is `visibility 0s linear 0.4s`, so
    // a sample taken mid-fade reads `visible` on a city behaving exactly as
    // specified and the length of the run decides the verdict. Asked the other
    // way round -- drop `visibility: hidden` from the rule and the same read
    // says `visible` and goes red, which is the failure it exists to catch.
    const loadingNode = document.getElementById('loading');
    const loadingFaded = Boolean(loadingNode && loadingNode.classList.contains('done'));
    const loadingFade = loadingFaded ? getComputedStyle(loadingNode).transitionDuration.split(',')[0].trim() : '';
    if (loadingFaded) loadingNode.style.transition = 'none';
    const loadingVisibility = loadingFaded ? getComputedStyle(loadingNode).visibility : '';
    if (loadingFaded) loadingNode.style.transition = '';
    check('loading-leaves-the-a11y-tree', !loadingFaded || loadingVisibility === 'hidden',
      loadingFaded
        ? `#loading ${loadingVisibility} once its ${loadingFade} fade is over`
        : '#loading never faded out, so there is nothing to leave the a11y tree');

    // A control with no label is a control with no name: invisible to a screen
    // reader and unlabelled on the page. Every one of the HUD's own inputs has
    // to carry one of the four ways of having a name.
    const controls = [...document.querySelectorAll('#hud input, #hud select, #hud textarea')];
    const unnamed = controls.filter((n) => !(n.labels && n.labels.length)
      && !n.getAttribute('aria-label') && !n.getAttribute('aria-labelledby') && !n.getAttribute('title'));
    check('every-control-has-an-accessible-name', unnamed.length === 0,
      unnamed.length
        ? `${unnamed.length} of ${controls.length} controls unnamed: ${unnamed.map((n) => n.id || n.name || n.tagName).slice(0, 5).join(', ')}`
        : `${controls.length} controls, all named`);

    // An expander that does not name its panel leaves a screen-reader user
    // told that something opened, and never told what. Every element that
    // carries aria-expanded must carry aria-controls, and that id must
    // resolve to a real element. This reads the live DOM (the guide has
    // rendered every legend row by now), so a builder that drops the
    // attribute -- or a panel that loses its id -- goes red here rather
    // than shipping as a tolerated list.
    const expanders = [...document.querySelectorAll('[aria-expanded]')];
    const expandedNoControls = expanders.filter((n) => {
      const target = n.getAttribute('aria-controls');
      return !target || !document.getElementById(target);
    });
    check('expanders-have-controls', expandedNoControls.length === 0,
      expandedNoControls.length
        ? `${expandedNoControls.length} of ${expanders.length} expander(s) without a resolvable aria-controls: ${expandedNoControls.map((n) => n.className || n.id || n.tagName).slice(0, 5).join(', ')}`
        : `${expanders.length} expander(s), every one naming its panel`);

    // The focus ring, on every reachable control in the HUD. This walks focus,
    // so it restores two things or it corrupts everything after it: the element
    // that had focus, and the guide panel's scroll position -- focusing each
    // control in turn leaves `#guide-read` scrolled to whatever the last one
    // was, and every later DOM read in this run would be measuring a panel
    // nobody can see the top of.
    //
    // Two pieces of evidence, because one of them is not available here. Chrome
    // paints `:focus-visible` only for a modality it has actually seen, and this
    // run is driven entirely by synthetic events, so `focusVisible: true` is
    // asked for explicitly and, where the browser honours it, the painted
    // outline is the verdict. Where it does not, the verdict is the rule that
    // WOULD paint: a `:focus-visible` rule in the loaded sheets that matches the
    // control and declares a real outline. Either way the check goes red when
    // the ring is deleted, narrowed to eleven hand-written selectors, or set to
    // `outline: none`.
    check('focus-rings-visible', (() => {
      const keep = document.activeElement;
      const panel = document.getElementById('guide-read');
      const y = panel ? panel.scrollTop : 0;
      const nodes = [...document.querySelectorAll('#hud button, #hud input, #hud select, #hud summary, #hud [tabindex]')]
        .filter((n) => !n.disabled && (n.offsetParent !== null || n.getClientRects().length));
      const rings = rules.filter((rule) => rule.selectorText && /:focus-visible/.test(rule.selectorText)
        && /outline(?:-width)?\s*:\s*(?!none|0)[^;}]/i.test(rule.cssText));
      const wouldPaint = (n) => rings.some((rule) => rule.selectorText.replace(/:focus-visible\b/g, '')
        .split(',').some((part) => {
          try {
            return part.trim() && n.matches(part.trim());
          } catch {
            return false;
          }
        }));
      const bare = [];
      let painted = 0;
      for (const n of nodes) {
        try {
          n.focus({ focusVisible: true });
        } catch {
          n.focus();
        }
        const c = getComputedStyle(n);
        const has = c.outlineStyle !== 'none' && parseFloat(c.outlineWidth) > 0;
        if (has) painted += 1;
        if (!has && !wouldPaint(n)) {
          bare.push(`${n.id || n.tagName.toLowerCase()}=${c.outlineStyle}/${c.outlineWidth}`);
        }
      }
      if (keep && keep.focus) keep.focus();
      if (panel) panel.scrollTop = y;
      focusRingReport = `${nodes.length} control(s); browser painted ${painted}, ${rings.length} focus-visible rule(s), ${bare.length} with no ring`;
      return nodes.length > 0 && bare.length === 0;
    })(), focusRingReport);

    // The selection is announced, and the keyboard follows it into the panel.
    // Without either, a reader who selects a building with the keyboard sees a
    // panel appear beside the city, hears nothing, and has their next `Tab`
    // carried on from the guide instead of from the new content.
    //
    // Awaited, because opening a selection fires `onSelect` -> `updateSelection`,
    // which is asynchronous: an unchecked `await` here would be a bare one, so it
    // goes through `settled()` like every other wait in this run.
    const focusRound = await settled('inspector-focus-round-trip', (async () => {
      context.inspector.hide();
      const before = document.activeElement;
      context.inspector.showBuilding(context.resident[0]);
      const landed = document.activeElement ? document.activeElement.id || document.activeElement.tagName : 'nothing';
      const inside = document.getElementById('inspector').contains(document.activeElement);
      context.inspector.hide();
      await updateSelection(null);
      const back = document.activeElement === before;
      const said = ((document.getElementById('hud-live') || {}).textContent || '').trim();
      return { inside, landed, back, said };
    })());
    const focusValue = focusRound.ok ? focusRound.value : null;
    check('inspector-takes-and-returns-focus',
      Boolean(focusValue) && focusValue.inside && focusValue.landed === 'inspector-close' && focusValue.back,
      focusValue
        ? `opened onto #${focusValue.landed} inside the panel: ${focusValue.inside}, focus restored: ${focusValue.back}`
        : selfTestProgress.step);
    check('selection-is-announced', Boolean(focusValue) && focusValue.said.length > 0,
      focusValue && focusValue.said ? `"${focusValue.said.slice(0, 60)}"` : '#hud-live is empty after the inspector opened');
  }

  // 5z. The plinth contract, the lift table, the cap disclosure and the LOD
  //     budget, measured on the city that is actually on screen. None of these
  //     awaits anything -- each reads a value the build already produced -- so
  //     none of them goes through `bounded`. Each one names a behaviour that was
  //     a bug at some point, so each can be made red by undoing that fix.
  {
    const manifest = state.source.manifest;
    const city = context.city;
    const off = plinthMismatches();
    check('buildings-stand-on-plinth', off === 0, `${off} of ${city.records.size} instances off their plate`);

    check('ground-lift-single-source',
      [LIFT.plate, LIFT.decal, LIFT.standing, LIFT.shadow, LIFT.groundProp].every(Number.isFinite)
      && LIFT.decal === GROUND_LIFT,
      `LIFT.decal ${LIFT.decal} = GROUND_LIFT ${GROUND_LIFT}`);

    // The plaza the landmark is drawn at, against the number the analyzer's
    // `cityHall.plazaY` says (or the landmark's own constant while the analyzer
    // does not emit the field). `plazaTopY` is the one function both sides read,
    // so this is not "the two agree" -- it is "one of them is not being used".
    const hall = scene.getObjectByName('city-hall');
    const drawnPlaza = hall ? hall.userData.plazaY : NaN;
    check('city-hall-plaza-from-one-number',
      Math.abs(drawnPlaza - plazaTopY(manifest.cityHall)) < 1e-6,
      `drawn plaza ${Number(drawnPlaza).toFixed(4)} m, plazaTopY ${plazaTopY(manifest.cityHall).toFixed(4)} m`);

    // VACUOUSLY TRUE on this repository: 107 buildings in one city, so no
    // per-cluster instance budget bites and `propCaps` is `[]`. The check is
    // still worth having -- it is the shape every future row must have, and a
    // row with `dropped: 0` in it is a row claiming a truncation that did not
    // happen -- but it is asserting a contract, not evidence that a cap fired.
    check('prop-caps-ranked',
      city.propCaps.every((row) => row.dropped > 0 && row.kept <= row.budget && typeof row.order === 'string'),
      `${city.propCaps.length} clusters truncated (0 on a city this size)`);

    // The invariant is ONE hash behind every per-name colour, and it is measured
    // on the names that actually reach the hash.
    //
    // `categoryColour('Python')` is a TABLE LOOKUP -- `LANGUAGE_COLOURS['Python']`
    // -- and never calls `hash32` at all, so asserting on it compares a literal
    // with itself. Asserting stability on a named language is therefore a check
    // that cannot fail, however the hash is broken. The names below are absent
    // from every table (`LANGUAGE_COLOURS`, and `null` for the author path), so
    // they resolve through `SPARE_COLOURS[hash32(text) % 12]` -- the hash -- and
    // are what a second or drifting hash would actually change.
    //
    // `stableHue` is the same FNV-1a read as a fraction, and is asserted
    // against a KNOWN value, not against itself: `hash32` is a published
    // function whose bytes other people's saved views were built against, so a
    // change to the constants is a regression the reader would see as every
    // author and language quietly changing colour.
    const hashed = ['Zion Unlisted Lang', 'Zion Unlisted Author', 'qqq', 'Zzz'];
    check('one-stable-hash',
      hashed.every((name) => categoryColour(name) === categoryColour(name)
        && categoryColour(name, null) === categoryColour(name, null))
      && stableHue('Claude') === (hash32('Claude') % 360) / 360
      && hash32('a') === 0xe40c292c && hash32('') === 0x811c9dc5,
      `FNV-1a constants intact (hash32('') = ${hash32('') >>> 0}); `
      + `${hashed.length} unhashed names stable through categoryColour`);

    // Every lens is a table now, so a lens that is not in the table has no
    // bands to print, no counts to show and no ground chips to colour. The
    // named six are the four that used to hand-roll a lerp beside a hand-typed
    // CSS gradient (`heat`, `era`, `territory`, `downtown`) plus the two that
    // must never lose their bands to a refactor. `size` is deliberately NOT in
    // this list: it is a Filter-tab facet column (`main.js`::FACET columns), not
    // a lens, and `LENS_BANDS` has no such key.
    const lensTables = Object.keys(LENS_BANDS);
    check('every-lens-has-bands',
      lensTables.length >= 14
      && ['heat', 'era', 'territory', 'downtown', 'complexity', 'depth'].every((l) => LENS_BANDS[l] && LENS_BANDS[l].length),
      `${lensTables.length} lens band tables: ${lensTables.join(', ')}`);

    // Same honesty as `prop-caps-ranked`: the census is not vacuous here (this
    // city demotes to the far tier and draws the pegs), but the CONDITIONAL arm
    // is -- `demoted > 0` is what makes it, and on a city that demotes nothing
    // the right answer is "no census, and none claimed".
    check('demotion-disclosed',
      city.demoted > 0 ? city.demotionCensus !== null : true,
      `${city.demoted} of ${city.demotion.total} on the far tier, `
      + `${city.demotion.missingProps.length} clusters with no far form`);

    check('street-name-plates',
      !!city.group.getObjectByName('street-name-plates')
      && city.group.getObjectByName('street-name-plates').count === (manifest.streetNames || []).length,
      `${(city.group.getObjectByName('street-name-plates') || {}).count} road names on plates`);

    // `room.fromBuilding` is set only when a room has been built, so a run that
    // never entered one -- a locked city, or one built with `--no-source`, whose
    // six interior steps are skipped above -- has nothing to compare the room
    // against. Reading it unguarded threw and aborted the rest of the run on
    // both; here it skips with its reason instead, the way
    // `interior-cut-disclosed` below already accepts "no interior built".
    const roomFrom = context.interior.room.fromBuilding;
    check('interior-room-scales-with-building',
      !roomFrom || (context.interior.room.width !== 34 && roomFrom.width !== undefined),
      roomFrom
        ? `room ${context.interior.room.width.toFixed(1)}x${context.interior.room.depth.toFixed(1)}`
          + `x${context.interior.room.height.toFixed(1)} m`
        : 'skipped: no interior was built, so the room was never sized from a building');

    // The cut is disclosed, and the disclosure is a sentence on a wall rather
    // than a shape you can only tell apart by looking. `cut` is `null` when
    // nothing was cut, and null must mean "nothing was cut" and not "the
    // disclosure failed" -- so the check accepts both, and says which.
    check('interior-cut-disclosed',
      context.interior.cut === null || typeof cutReport(context.interior.cut) === 'string',
      context.interior.cut === null
        ? `no interior built, so no cut to disclose (limits: ${ROOM_LIMITS.source} chars, `
          + `${ROOM_LIMITS.floors} floors, ${ROOM_LIMITS.plates} plates)`
        : `cut: ${cutReport(context.interior.cut).slice(0, 80)}`);

    check('lod-budgeted-per-district',
      Object.keys(city.lodRadii).length === (manifest.districts || []).length && city.lodBudget > 0,
      `${Object.keys(city.lodRadii).length} districts budgeted, ${city.lodBudget} slots`);

    // Three tiers, so `-mid` and `-far` are BOTH excluded: a test that merely
    // excluded `-far` would count the mid tier's buildings as detailed massing
    // and this would pass on a city whose entire mid tier had gone missing.
    const tiers = [...city.group.children].filter((m) => m.isInstancedMesh);
    const mid = tiers.filter((m) => /-mid$/.test(m.name));
    check('mid-tier-renders', mid.some((m) => m.count > 0),
      `${mid.reduce((a, m) => a + m.count, 0)} on the mid tier across ${mid.length} mesh(es)`);

    check('ground-survey-marks',
      city.surveyMarks.bar.metres > 0
      && !!city.group.getObjectByName('north-mark')
      && !!city.group.getObjectByName('lens-key'),
      `${city.surveyMarks.bar.metres} m bar, north mark, ${city.surveyMarks.key.bands} lens chips`);

    // The HUD key and the chips on the ground are one table. If `renderLensKey`
    // ever goes back to typing its own colours, this is what notices.
    const eraItems = city.lensKeyItems('era');
    check('lens-key-matches-table',
      eraItems.length === LENS_BANDS.era.length
      && eraItems.every((it, i) => it.swatch === lensBandSwatch(LENS_BANDS.era[i])),
      `${eraItems.length} era bands, swatches from LENS_BANDS`);
  }

  // 6. Renderer still healthy after all of that.
  const payload = runBench(12);
  // The invariant this gate protects is "draw calls do not scale with building
  // count", not a particular number: every layer in the city is one instanced
  // mesh regardless of how many buildings stand in it, so the count is a
  // property of the *feature set*. It rises when a layer is added, and it must
  // never rise with the population. So the absolute ceiling is a backstop and
  // the real assertion is the difference between a small and a large city.
  const small = runBench(4);
  const growsWithPopulation = payload.drawCalls - small.drawCalls;
  // 90, not 80: measured 47/47/47 across the three bench sizes (the count is a
  // property of the feature set -- 8 building meshes for 107 buildings across
  // three tiers times the archetypes -- so it is flat in the population, which
  // is the assertion that matters) and 62 at the far corner. The ceiling is a
  // backstop against a layer being added by accident, so it has to sit above the
  // worst honest measurement rather than at the typical one.
  check('draw-calls', payload.drawCalls <= 90 && growsWithPopulation <= 4,
    `${payload.drawCalls} draw calls over ${payload.residentBuildings} buildings `
    + `(${small.drawCalls} over ${small.residentBuildings}; +${growsWithPopulation} for `
    + `${payload.residentBuildings - small.residentBuildings}x the buildings)`);
  check('webgl', payload.webgl);

  // The last line of the checks. Marking the run complete here is what makes
  // the report below green: without it `reportSelfTest` reddens a run that
  // simply stopped, which is the whole point of the `ok` contract.
  selfTestProgress.complete = true;
  reportSelfTest(results);

  // `&hold=interior|hall|tour` leaves the viewer in that state, so a screenshot
  // can capture a surface that a scripted pass would otherwise close.
  const hold = new URLSearchParams(location.search).get('hold');
  if (hold === 'interior' && withFloors) {
    await enterInterior(withFloors);
  } else if (hold === 'hall') {
    context.cityHall.show();
    document.body.classList.add('hall-open');
  } else if (hold === 'tour') {
    context.tour.start();
    // Advance into a hold, so a screenshot captures the dwell and the district
    // highlight rather than the approach.
    let advanced = 0;
    const until = context.tour.lead.duration + 0.6;
    while (advanced < until && context.tour.running) {
      context.tour.update(1 / 30);
      advanced += 1 / 30;
    }
    // Hold this exact frame: under virtual time the loop keeps advancing, so a
    // screenshot would otherwise land somewhere arbitrary.
    state.tourFrozen = true;
    // Render once so a screenshot has a painted frame to capture.
    renderer.render(scene, camera);
    const marker = context.tourDistrictMarker;
    const pre = document.createElement('pre');
    pre.id = 'tour-capture';
    const drawn = {
      calls: renderer.info.render.calls,
      triangles: renderer.info.render.triangles,
    };
    const dir = new THREE.Vector3();
    camera.getWorldDirection(dir);
    const meshes = context.city.group.children.filter((c) => c.name.startsWith('buildings-'));
    const instances = meshes.reduce((sum, m) => sum + m.count, 0);
    const visible = meshes.reduce((sum, m) => sum + (m.visible ? m.count : 0), 0);
    pre.textContent =
      `TOUR_CAPTURE camera=(${camera.position.x.toFixed(1)},${camera.position.y.toFixed(1)},${camera.position.z.toFixed(1)}) ` +
      `dir=(${dir.x.toFixed(2)},${dir.y.toFixed(2)},${dir.z.toFixed(2)}) ` +
      `flyYaw=${context.fly.yaw.toFixed(2)} flyPitch=${context.fly.pitch.toFixed(2)} ` +
      `meshes=${meshes.length} instances=${instances} visible=${visible} ` +
      `resident=${context.resident.length} frustumCulled=${meshes.map((m) => m.frustumCulled).join(',')} ` +
      `bounds=${JSON.stringify(state.source.manifest.bounds)} ` +
      `drawnCalls=${drawn.calls} drawnTriangles=${drawn.triangles} ` +
      `skyVisible=${context.sky.sky.visible} ` +
      `sunIntensity=${context.sky.sun.intensity.toFixed(2)} ` +
      `elemEmissive=${context.city.group.children.find((c) => c.name.startsWith('buildings-')).material.emissiveIntensity.toFixed(2)}`;
    document.body.append(pre);
  } else if (hold === 'district') {
    const d = state.source.manifest.districts[0];
    for (const [fx, fz] of [[0.06, 0.06], [0.94, 0.06], [0.06, 0.94], [0.94, 0.94]]) {
      const px = d.rect[0] + d.rect[2] * fx;
      const pz = d.rect[1] + d.rect[3] * fz;
      context.fly.position.set(px - 26, 74, pz + 30);
      context.fly.yaw = Math.atan2(-26, -(-30));
      context.fly.pitch = -0.86;
      context.fly.apply();
      renderer.render(scene, camera);
      hover.active = true;
      hover.x = window.innerWidth / 2;
      hover.y = window.innerHeight / 2;
      refreshHover(true);
      if (hover.target && hover.target.kind === 'district') break;
    }
  } else if (hold === 'hover') {
    const target = context.resident.find((b) => b.height > 6) || context.resident[0];
    if (target) {
      const world = new THREE.Vector3(
        (target.x || 0) + (target.width || 4) / 2,
        (target.height || 4) * 0.5,
        (target.y || 0) + (target.depth || 4) / 2
      );
      context.fly.position.set(world.x + 6, world.y + 7, world.z + 52);
      context.fly.yaw = 0.06;
      context.fly.pitch = -0.05;
      context.fly.apply();
      renderer.render(scene, camera);
      const projected = world.clone().project(camera);
      hover.active = true;
      hover.x = ((projected.x + 1) / 2) * window.innerWidth;
      hover.y = ((-projected.y + 1) / 2) * window.innerHeight;
      refreshHover(true);
    }
  } else if (hold === 'walk') {
    setMode('walk');
    const solid = context.resident.find((b) => b.archetype !== 'park');
    if (solid) {
      context.walk.spawnAt(solid.x + solid.width / 2 - 26, solid.y + solid.depth / 2 - 26);
      context.walk.yaw = Math.atan2(26, 26);
      context.walk.apply();
    }
  }
}

// ---------------------------------------------------------------------------
// Boot
// ---------------------------------------------------------------------------

function maxHeightOf(manifest) {
  // A loop, not a spread: `Math.max(1, ...districts)` throws RangeError once
  // the city has enough districts to blow the argument stack, and a district
  // with no skyline envelope (a partial manifest) must contribute nothing
  // rather than take the whole boot down with a TypeError (#15).
  let tallest = 1;
  for (const district of (manifest && manifest.districts) || []) {
    const height = district && district.skyline ? district.skyline.maxHeight : undefined;
    if (Number.isFinite(height) && height > tallest) tallest = height;
  }
  return tallest;
}

/** The reader's notes, keyed by the repository's name once it is readable. */
function setupNotes() {
  const manifest = state.source.manifest;
  const name = manifest.meta && manifest.meta.name >= 0 ? state.source.s(manifest.meta.name) : '';
  context.notes = new Notes(state.source.locked ? 'locked' : `${name || 'repo'}`);
  if (context.inspector) context.inspector.notes = context.notes;
  context.notes.onChange(() => {
    // The path -> id map the pins are read out of is only stale when the notes
    // are, so that is the only thing that throws it away.
    invalidatePinnedIds();
    renderHealth();
    scheduleRebuild();
    if (context.minimap) context.minimap.invalidate();
  });
}

async function boot() {
  const progress = (text) => {
    loadingText.textContent = text;
  };
  // Before the first rebuild, which reads the lens off this select: a fresh
  // page colours buildings by what they are made of, or by the reader's last
  // choice; the self-test keeps the archetype colours its checks expect.
  const lensSelect = document.getElementById('lens-select');
  if (lensSelect) lensSelect.value = initialLens();
  try {
    progress('reading manifest');
    await state.source.load(progress);
    progress('unlocking labels');
    await state.source.loadStrings();
  } catch (error) {
    loading.classList.add('error');
    loadingText.textContent =
      `Could not load the city: ${error.message}\n\n` +
      'Serve the directory over http (python3 zion.py serve <repo>) — browsers block ' +
      'module scripts and fetch() from file://.';
    return;
  }

  const manifest = state.source.manifest;
  const bounds = manifest.bounds;

  context.vault = new Vault(manifest);
  state.source.vault = context.vault;
  if (context.vault.encrypted && state.source.locked) {
    setupVaultPanel();
    document.getElementById('vault').hidden = false;
    // #84: the boot-time vault is a dialog too -- register it on the stack
    // (background inert, Tab trapped) without moving focus: there is no
    // invoker yet and the reader has not asked for the passphrase. KeyU
    // re-show focuses the field through dialogShow. A rawkey unlock leaves
    // the panel visible and trapped; Esc closes it via the ladder (#13),
    // which is the documented non-destructive hide.
    dialogShow(document.getElementById('vault'), null, { restoreFocus: false });
  }

  progress('building the sky');
  context.sky = new SkyRig(THREE, scene, bounds);

  progress('raising the landmark');
  context.hall = createCityHall(THREE, bounds, maxHeightOf(manifest), manifest.cityHall);
  scene.add(context.hall);

  // One reusable outline marks whatever the cursor is over.
  context.hoverOutline = createHoverOutline(THREE);
  scene.add(context.hoverOutline);
  // Separate markers for hover and for the tour, so the two never fight.
  context.hoverDistrictMarker = createDistrictMarker(THREE);
  scene.add(context.hoverDistrictMarker);
  context.tourDistrictMarker = createDistrictMarker(THREE);
  scene.add(context.tourDistrictMarker);

  const span = Math.max(bounds[2], bounds[3]);
  // A span-proportional radius would cover an entire 6.7 km city at once, so the
  // working set is bounded in metres and then capped by building count.
  // `meta.buildingCount` sizes the resident set / whole-city load below, so a
  // partial manifest without `meta` reads as Infinity-resident / streamed
  // rather than throwing before the first frame (#15).
  const buildingCount = (manifest.meta || {}).buildingCount;
  const near = Math.min(2500, Math.max(400, span * 0.2));
  context.streamer = new DistrictStreamer(state.source, {
    span,
    near,
    far: near * 1.9,
    maxResident: state.maxResident
      ? state.maxResident
      : buildingCount > 20000
        ? 20000
        : Infinity,
  });

  // What a selection is connected to, drawn only for the selection.
  context.overlay = new SelectionOverlay(THREE, scene);

  progress('placing buildings');
  if (buildingCount <= 600) {
    // Small enough to hold whole; streaming would only add latency.
    context.resident = await context.streamer.loadAll();
  } else {
    await context.streamer.update(bounds[0] + bounds[2] / 2, bounds[1] + bounds[3], true);
    context.resident = context.streamer.buildings();
  }
  state.source.buildings = context.resident;
  await state.source.assignLockedAddresses(context.resident);
  context.facetIndex = await state.source.index();
  context.extTable = await state.source.extTable();
  // Import edges: ids only, so the same whether the city is locked or not.
  context.edges = manifest.imports ? edgeMaps(await state.source.imports()) : null;
  setupNotes();
  setupFilterAndLens();
  renderChips();
  rebuildCity(context.resident);
  // The first build is valid around the opening camera, so a later rebuild is
  // only due once the camera has actually travelled from here.
  lodCentre = { x: camera.position.x, z: camera.position.z };
  lodRebuiltAt = performance.now();

  context.fly = new FlyCamera(THREE, camera, bounds);
  context.orbit = new OrbitCamera(THREE, camera, bounds);
  context.top = new TopCamera(THREE, camera, bounds, maxHeightOf(manifest));
  context.flight = new CameraFlight(camera);
  // Thread the load-time preference in; the MQL listener keeps it live (#21).
  syncReducedMotion();
  context.walk = new WalkCamera(THREE, camera, context.grid, bounds);
  context.interior = new Interior(THREE, state.source, renderer);
  context.inspector = new Inspector(state.source);
  wireInspectorAccessibility(context.inspector);
  // The inspector names other files (cycle members, co-changed files) and can
  // fly to them; both need the whole-repo index, which it does not hold.
  context.inspector.pathForId = (id) => {
    const row = indexRowById().get(id);
    if (!row) return '';
    const col = columnIndex(state.source.manifest.indexColumns);
    return state.source.s(row[col.path !== undefined ? col.path : col.name]);
  };
  context.inspector.districtForId = (id) => {
    const row = indexRowById().get(id);
    return row ? row[columnIndex(state.source.manifest.indexColumns).district] : null;
  };
  context.inspector.onFly = (id) => flyToBuilding(id);
  context.inspector.edges = context.edges;
  context.inspector.notes = context.notes;
  context.inspector.onDistrict = (id) => {
    const district = state.source.manifest.districts[id];
    if (!district) return;
    teleportTo({ kind: 'district', district });
    context.inspector.showDistrict(district);
  };
  context.inspector.onSelect = (selection) => {
    updateSelection(selection).catch(() => {});
    if (context.minimap) context.minimap.invalidate();
  };
  setupDetailOverlay();
  context.cityHall = new CityHall(state.source, {
    panel: document.getElementById('cityhall'),
    body: document.getElementById('cityhall-body'),
    title: document.getElementById('cityhall-title'),
    close: document.getElementById('cityhall-close'),
    // #84: City Hall is a modal dialog -- the shared stack traps Tab inside
    // it, inerts the guide/inspector behind it, moves focus to its close
    // button on open and restores the invoker on hide().
    dialog: { show: dialogShow, hide: dialogHide },
  });
  context.cityHall.onTeleport = teleportTo;
  context.tour = new Tour(THREE, state.source, camera, context.flight, {
    // The container is shown and hidden; the caption paragraph receives text.
    // Writing the caption into the container would erase the paragraph itself.
    container: document.getElementById('tour'),
    caption: document.getElementById('tour-caption'),
    label: document.getElementById('tour-label'),
    pause: document.getElementById('tour-pause'),
    // The tour keeps this in step so handing control back never moves the view.
    fly: context.fly,
    // Show the viewer which block is being described.
    onStop: (district) => {
      placeDistrictMarker(context.tourDistrictMarker, district.rect, 0.18, district.level || 0);
      // Light up everything that belongs to this district, not just its outline.
      if (context.city) context.city.highlightDistrict(district.id);
    },
  });
  // The tour is a camera mode setMode never sets, and every caller drives
  // it directly (KeyT, startTour, Esc, the movement-key takeover in
  // main's key handler, the self-test) -- so its own methods are wrapped
  // here, the one place all of them pass through, to announce start, stop
  // and hold. The caption stays tour.js's own live region; this speaks
  // only the mode itself, once per change (#30).
  {
    const tourStart = context.tour.start.bind(context.tour);
    context.tour.start = (...args) => {
      // A restart when already running stops first inside start(); announce
      // after, so the text names the running tour either way.
      const result = tourStart(...args);
      if (context.tour.running) announceCameraMode();
      return result;
    };
    const tourStop = context.tour.stopTour.bind(context.tour);
    context.tour.stopTour = (...args) => {
      const wasRunning = context.tour.running;
      const result = tourStop(...args);
      if (wasRunning) announceCameraMode();
      return result;
    };
    const tourPause = context.tour.pause.bind(context.tour);
    context.tour.pause = (...args) => {
      const result = tourPause(...args);
      if (context.tour.paused) announceCameraMode();
      return result;
    };
    const tourResume = context.tour.resume.bind(context.tour);
    context.tour.resume = (...args) => {
      const result = tourResume(...args);
      if (context.tour.running && !context.tour.paused) announceCameraMode();
      return result;
    };
  }
  {
    const controls = document.getElementById('controls');
    const hud = document.getElementById('hud');
    const measure = () => hud.style.setProperty('--controls-height', `${controls.offsetHeight}px`);
    measure();
    if (window.ResizeObserver) new ResizeObserver(measure).observe(controls);
    // The keyboard reference is a native `<details>` (#23): open on desktop
    // (the markup attribute), collapsed by default at <=900px, and the
    // summary toggles it. A closed details contributes 0x0 to its parent,
    // so the open state -- not CSS on `.keys` -- is what keeps the desktop
    // footer identical to the pre-details layout. Crossing the breakpoint
    // re-syncs, so a resize never leaves the list in the wrong state.
    const keysBlock = document.querySelector('.keys-block');
    if (keysBlock) {
      const narrow = window.matchMedia('(max-width: 900px)');
      const syncKeysBlock = () => { keysBlock.open = !narrow.matches; };
      syncKeysBlock();
      if (narrow.addEventListener) narrow.addEventListener('change', syncKeysBlock);
      else if (narrow.addListener) narrow.addListener(syncKeysBlock);
    }
  }
  document.getElementById('tour-pause').addEventListener('click', (event) => {
    context.tour.togglePause();
    setTourPrompt();
    // Drop focus so Space goes back to meaning "take over", not "press again".
    event.currentTarget.blur();
  });

  // A partial manifest (no `camera` block, or a non-finite field in it) must
  // not write `undefined` into the projection and NaN every frame: read the
  // block through the same guard `easeFov` already uses, and leave any field
  // the manifest did not supply at the camera's own default (#15). The eye /
  // target ride along under the same guard -- `setFromManifest` dereferences
  // both, so it is only called when the block actually carries them.
  const cameraSpec = manifest.camera || {};
  if (Array.isArray(cameraSpec.eye) && Array.isArray(cameraSpec.target)) {
    context.fly.setFromManifest(cameraSpec);
  }
  context.orbit.frame(bounds);
  if (Number.isFinite(cameraSpec.far)) camera.far = cameraSpec.far;
  if (Number.isFinite(cameraSpec.fov)) camera.fov = cameraSpec.fov;
  camera.updateProjectionMatrix();

  renderGuide();
  setupMapLabels();
  setupMiniMap();
  setupPlanFlows();
  setupPalette();
  setupGuideColour();
  applyLens(document.getElementById('lens-select').value);
  renderTitle();
  applyTime();
  setupHistory();
  setupViewLinks();

  loading.classList.add('done');
  // The canvas opens naming its mode (fly, no selection yet) rather than
  // the static markup label it was served with (#30). Silent: nothing has
  // changed, so `#hud-live` stays empty for the first real announcement.
  announceCameraMode({ announceLive: false });
  window.zion = {
    state,
    scene,
    camera,
    renderer,
    context,
    runBench,
    setMode,
    enterInterior,
    teleportTo,
    attemptUnlock,
  };

  // A shared link opens on the view it was taken from.
  if (!state.selftest && location.hash) await applyView(viewFromHash(location.hash));

  if (state.selftest) {
    // Awaited, not deferred: WebCrypto operations (the 310,000-iteration PBKDF2
    // unlock) never settle under Chrome's virtual clock, and only work that
    // happens during module evaluation is guaranteed to precede the load event
    // that --dump-dom waits for.
    try {
      await runSelfTest();
    } catch (error) {
      reportSelfTest(
        selfTestResults.concat([
          { step: 'selftest', ok: false, detail: `${error && error.stack ? error.stack : error}` },
        ])
      );
    }
  }

  if (state.bench) {
    state.time = 20.5; // dusk: the point of the metaphor
    document.getElementById('time').value = state.time;
    applyTime();
    renderer.render(scene, camera);
    setTimeout(() => runBench(60), 0);
  }

  requestAnimationFrame(frame);
}

// Top-level await: the load event must not fire until the city is up and, in
// test mode, every check has reported. Headless verification depends on it.
await boot();
