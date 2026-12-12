/**
 * What the current selection is connected to, drawn only for the selection.
 *
 * Skybridges between every co-changed pair were removed because at any real
 * building count they read as a tangle (docs/VISUALIZATION_ROADMAP.md, S6).
 * The relationships did not stop mattering, only drawing *all* of them did.
 * So this overlay draws the relationships of one thing at a time -- the
 * building or district the reader has selected -- where every line has a
 * visible start and a visible end:
 *
 *   import-lines     arcs from a building to the files it imports (blue), from
 *                    the files that import it (amber), and red for an import
 *                    that breaks the layering (analyzer/architecture.py).
 *   cochange-rings   a teal ring on the ground around every file that keeps
 *                    changing in the same commits (the co-change pairs).
 *   impact-rings     the blast radius: a flood-map disc under every file that
 *                    transitively imports the selection, deepest violet one
 *                    hop away and paler for each further hop (to IMPACT_HOPS).
 *   hidden-arcs      dashed violet arcs to the files it keeps changing with
 *                    although neither imports the other (hidden coupling).
 *   clone-links      high cyan arcs to the files that share a copied block of
 *                    code with it (analyzer/clones.py).
 *   district-links   for a district: arcs to the folders it imports and is
 *                    imported by, and teal arcs to the folders it changes with,
 *                    each as thick as the relationship is strong. A region
 *                    draws the same arcs from its plinth, over the union of
 *                    its member districts' links.
 *
 * Every type has its own draw budget (`LINK_BUDGET`) and `linkSummary()`
 * reports what was drawn against what existed, so a cap never shows up as a
 * relationship that is silently missing.
 *
 * The overlay is its own scene group, not part of `CityMesh`, so a streaming
 * rebuild does not drop it; it is at most a handful of draw calls and only
 * while something is selected.
 */

import { mergeParts, tag, PART_FIXED } from './primitives.js';
// `GROUND_LIFT` is how far off a surface a flat mark has to sit to survive
// depth precision at range, and `city.js` owns that number -- it used to be
// restated here as a second 0.3. The two colours below are read out of
// `city.js` for the same reason: the 3D city and the flat map are one city.
import { ARCHETYPE_COLORS, GROUND_LIFT, LENS_BANDS } from './city.js';

export const LINK_COLOURS = {
  out: 0x4da3ff,
  in: 0xffb347,
  violation: 0xff3b30,
  cochange: 0x2ee6c9,
  hidden: 0xb07cff,
  clone: 0x2fd4e0,
};

/** A packed 0xRRGGBB as a CSS colour, for the 2D canvas and the on-screen key. */
function cssColour(hex) {
  return `#${hex.toString(16).padStart(6, '0')}`;
}

/** The same packed colour at a given alpha, so a tint is never re-typed. */
function cssAlpha(hex, alpha) {
  return `rgba(${(hex >> 16) & 255},${(hex >> 8) & 255},${hex & 255},${alpha})`;
}

/** The same colours as CSS, keyed by the same ids. */
export const LINK_CSS = {
  out: cssColour(LINK_COLOURS.out),
  in: cssColour(LINK_COLOURS.in),
  violation: cssColour(LINK_COLOURS.violation),
  cochange: cssColour(LINK_COLOURS.cochange),
  hidden: cssColour(LINK_COLOURS.hidden),
  clone: cssColour(LINK_COLOURS.clone),
};

/**
 * How many lines of each relationship a selection may draw, per type rather
 * than one cap shared by all of them: a file with 80 importers used to spend
 * the whole budget before the clone arcs were reached, and lost them silently.
 * `linkSummary()` reports what was drawn and what was not, so the cap is
 * visible instead of merely felt.
 */
export const LINK_BUDGET = {
  out: 48,
  in: 48,
  violation: 24,
  cochange: 32,
  hidden: 24,
  clone: 24,
};

const MAX_RINGS = 60;
const MAX_FLOOD = 160;
// Flood colours by hop: 1 (imports it directly) is the deepest.
export const IMPACT_COLOURS = [0x7b3fe4, 0x9a6cf0, 0xb89af5, 0xd6c6fa];
export const IMPACT_HOPS = IMPACT_COLOURS.length;
export const IMPACT_CSS = IMPACT_COLOURS.map(cssColour);

/**
 * The map's palette and the map's geometry, in one table, for the 3D overlay
 * above and the 2D minimap that draws a view of the same city.
 *
 * The minimap used to declare its own copy of the selection amber, its own copy
 * of the five grade hexes that `hud.css` paints `.grade-A`..`.grade-F` with, its
 * own copy of the camera mark's blue, its own copy of the panel background, and
 * its own derivation of the plan arrows' bend and arrowhead. Five values, five
 * owners, and nothing to stop one of them being edited without the others. It
 * even imported `LINK_CSS` from here and then typed out the same amber again
 * one line later, which is the shape of the whole problem.
 *
 * Two rules keep this table from becoming the next place that drifts:
 *
 *   1. A value lives HERE only when one place in the viewer owns it. The
 *      camera blue is read out of `city.js` rather than re-typed, because
 *      `city.js` already owns it as the top of the downtown lens ramp.
 *   2. A value the STYLESHEET owns is named here by its class or custom
 *      property and read from the sheet at paint time -- `gradeClass` and
 *      `panelProperty` are names, not colours. Copying a hex out of a
 *      stylesheet into JavaScript is how the two stop agreeing, and there is no
 *      test that notices a colour that simply stopped being drawn.
 */
export const MAP_STYLE = {
  /** The selection's own amber: the same one every arc into the selection is. */
  selection: LINK_CSS.in,
  /** The camera mark and its cone, in the blue the downtown lens grades to. */
  camera: cssColour(LENS_BANDS.downtown[0].to),
  cameraFill: cssAlpha(LENS_BANDS.downtown[0].to, 0.18),
  /** A filter match: the brightest thing on the plan, so a few hits are findable. */
  match: '#f8fafc',
  /**
   * City Hall's plaza disc, the landmark's own colour from `city.js` at the two
   * alphas the flat map needs. The 3D plaza and the 2D disc are one landmark.
   */
  hallFill: cssAlpha(ARCHETYPE_COLORS.town_hall, 0.28),
  hallStroke: cssAlpha(ARCHETYPE_COLORS.town_hall, 0.8),
  /**
   * A note pin, the same pink as the pin `city.js` stands on the roof. It is
   * read from here rather than from `city.js` because the pin's colour there is
   * a literal inside a method rather than an exported constant; that is a
   * one-line export in `city.js` and this is the place it should be read from.
   */
  note: '#ff5fa2',
  /** The five grade letters, by the class `hud.css` paints them with. */
  gradeClass: { A: 'grade-A', B: 'grade-B', C: 'grade-C', D: 'grade-D', F: 'grade-F' },
  /** The panel background, by the custom property `hud.css` declares it in. */
  panelProperty: '--panel-solid',
  /** What the grade letter's outline is painted in, as a fraction of the panel. */
  gradeOutlineAlpha: 0.85,
  /**
   * The plan arrow's shape. The 2D map and the 3D plan view draw the same
   * relationship twice, in two different renderers, from two sets of numbers
   * that were kept in step by hand.
   */
  flow: {
    bend: 0.18, // fraction of the span, to the RIGHT of the direction of travel
    arrowSpread: 0.45, // half-angle of the 2D head, in radians
    arrowSize: 5, // head length in CSS pixels, before the pixel ratio
  },
};

/**
 * The plan arrow's shape, derived once for both of the places that draw it.
 *
 * `PlanFlows` sweeps a tube and a cone; the minimap strokes a quadratic and
 * fills a triangle. Both bend to the right of the direction of travel, so A->B
 * and B->A separate on screen rather than lying on top of each other, and both
 * take the head from the curve's own end tangent rather than from the chord.
 */
export function flowGeometry(from, to) {
  const dx = to.x - from.x;
  const dz = to.z - from.z;
  const length = Math.hypot(dx, dz);
  return {
    dx,
    dz,
    length,
    bend: length * MAP_STYLE.flow.bend,
    // The right-hand normal of travel. Zero for a zero-length flow rather than
    // NaN, so a caller that forgets the length guard still draws nothing.
    nx: length ? -dz / length : 0,
    nz: length ? dx / length : 0,
  };
}

/**
 * The three points of a 2D arrowhead, from the angle its curve arrives at.
 * `angle` is the end tangent: for a quadratic that is exactly `end - control`.
 */
export function arrowHeadPoints(x, z, angle, size, spread = MAP_STYLE.flow.arrowSpread) {
  return [
    [x, z],
    [x - Math.cos(angle - spread) * size, z - Math.sin(angle - spread) * size],
    [x - Math.cos(angle + spread) * size, z - Math.sin(angle + spread) * size],
  ];
}

/** The largest weight in a list, without spreading a long array into Math.max. */
function heaviest(entries, of) {
  let best = 1;
  for (const entry of entries) {
    const value = of(entry);
    if (value > best) best = value;
  }
  return best;
}

/** One row of `linkSummary()`: what a relationship type had, and what it drew. */
function linkRow(id, total, drawn, extra) {
  return {
    id,
    colour: LINK_CSS[id],
    total,
    drawn,
    cap: LINK_BUDGET[id] !== undefined ? LINK_BUDGET[id] : 0,
    more: Math.max(0, total - drawn),
    truncated: drawn < total,
    ...extra,
  };
}

/**
 * Every overlay that has been constructed and not disposed, in order.
 *
 * This replaces a module-level `let lastSummary` that every overlay wrote to.
 * Two overlays alive at once -- a selection and something else drawn into the
 * same scene -- meant the second one's `_commit` overwrote the first one's, and
 * the first one's `clear()` set it to `null` while the second was still on
 * screen. The key then rendered a summary that belonged to an overlay nobody
 * was looking at, or no summary at all for one that was: a state bug, and it
 * produced wrong output rather than slow output. The summary belongs to the
 * overlay that drew it, and this registry only says which overlays are alive.
 */
const overlays = [];

/**
 * What the current selection is connected to, as plain data for the key: one
 * row per relationship type, with the colour it was drawn in, how many it had,
 * how many were drawn, and whether the cap bit -- plus the blast radius the
 * record itself reports, which is exact and is never the same number as the
 * flood map, because the flood is drawn to `IMPACT_HOPS` hops and `MAX_FLOOD`
 * discs. `null` when nothing is selected.
 *
 * `linkSummary(overlay)` is that overlay's own summary and is the only
 * unambiguous answer. With no argument this reports the newest live summary,
 * which is the one the reader can see, and is what the viewer has always
 * called: there is one overlay, so there is nothing to choose between. A caller
 * that knows which overlay it means should say so rather than take the newest.
 */
export function linkSummary(overlay) {
  if (overlay) return overlay.summary || null;
  for (let i = overlays.length - 1; i >= 0; i--) {
    if (overlays[i].summary) return overlays[i].summary;
  }
  return null;
}

/**
 * Every file that transitively imports `id`, with its hop count, nearest
 * first. `importers` is edgeMaps(...).importers; the walk is breadth-first so
 * each file keeps its shortest distance, and stops at `maxHops`.
 */
export function blastRadius(importers, id, maxHops = IMPACT_HOPS) {
  const hops = new Map([[id, 0]]);
  let frontier = [id];
  for (let hop = 1; hop <= maxHops && frontier.length; hop++) {
    const next = [];
    for (const node of frontier) {
      for (const from of importers.get(node) || []) {
        if (hops.has(from)) continue;
        hops.set(from, hop);
        next.push(from);
      }
    }
    frontier = next;
  }
  hops.delete(id);
  return [...hops.entries()];
}

/** A tube along a shallow arc from `a` to `b`, apex proportional to the span. */
function arc(THREE, a, b, radius, lift = 0.22) {
  const span = Math.hypot(b.x - a.x, b.z - a.z);
  const apex = Math.max(a.y, b.y) + Math.max(8, span * lift);
  const mid = new THREE.Vector3((a.x + b.x) / 2, apex, (a.z + b.z) / 2);
  const curve = new THREE.QuadraticBezierCurve3(
    new THREE.Vector3(a.x, a.y, a.z),
    mid,
    new THREE.Vector3(b.x, b.y, b.z)
  );
  const segments = Math.max(12, Math.min(48, Math.round(span / 8)));
  const geometry = new THREE.TubeGeometry(curve, segments, radius, 6, false);
  return tag(geometry, PART_FIXED, 0, 1);
}

/**
 * The same arc as `arc`, cut into dashes: a relationship the code does not
 * declare is drawn as a line that is not quite there.
 */
function dashedArc(THREE, a, b, radius, lift = 0.3) {
  const span = Math.hypot(b.x - a.x, b.z - a.z);
  const apex = Math.max(a.y, b.y) + Math.max(8, span * lift);
  const curve = new THREE.QuadraticBezierCurve3(
    new THREE.Vector3(a.x, a.y, a.z),
    new THREE.Vector3((a.x + b.x) / 2, apex, (a.z + b.z) / 2),
    new THREE.Vector3(b.x, b.y, b.z)
  );
  const dashes = Math.max(6, Math.min(30, Math.round(span / 10)));
  const parts = [];
  for (let i = 0; i < dashes; i++) {
    const t0 = i / dashes;
    const t1 = t0 + 0.6 / dashes;
    const points = [0, 0.5, 1].map((f) => curve.getPoint(t0 + (t1 - t0) * f));
    const piece = new THREE.CatmullRomCurve3(points);
    parts.push(tag(new THREE.TubeGeometry(piece, 3, radius, 5, false), PART_FIXED, 0, 1));
  }
  return parts;
}

/** A small upright cylinder where a line lands, so the end reads from the air. */
function landing(THREE, p, radius) {
  const geometry = new THREE.CylinderGeometry(radius * 2.2, radius * 2.2, 0.6, 10);
  geometry.translate(p.x, p.y + 0.3, p.z);
  return tag(geometry, PART_FIXED, 0, 1);
}

export class SelectionOverlay {
  constructor(THREE, scene) {
    this.THREE = THREE;
    this.group = new THREE.Group();
    this.group.name = 'selection-overlay';
    scene.add(this.group);
    this.hidden = new Set(); // layer names switched off in the City Guide
    this.summary = null;
    overlays.push(this);
  }

  /** Take this overlay out of the scene and out of `linkSummary`'s registry. */
  dispose() {
    this.clear();
    const at = overlays.indexOf(this);
    if (at >= 0) overlays.splice(at, 1);
    if (this.group.parent) this.group.parent.remove(this.group);
  }

  clear() {
    for (const child of [...this.group.children]) {
      this.group.remove(child);
      if (child.geometry) child.geometry.dispose();
      // A material's texture is not freed by disposing the material (the same
      // gap `disposeGroup` closes for the city); free it first, matching the
      // interior exit path. Guarded: most overlay materials have no map.
      if (child.material && child.material.map) child.material.map.dispose();
      if (child.material) child.material.dispose();
    }
    this.summary = null;
  }

  /** The summary belongs to this overlay; `linkSummary()` reads it off us. */
  _commit(summary) {
    this.summary = summary;
  }

  setLayerVisible(name, visible) {
    if (visible) this.hidden.delete(name);
    else this.hidden.add(name);
    for (const child of this.group.children) {
      if (child.name.startsWith(name)) child.visible = visible;
    }
  }

  _mesh(name, parts, colour, opacity = 0.9) {
    if (!parts.length) return null;
    const THREE = this.THREE;
    const material = new THREE.MeshBasicMaterial({
      color: colour,
      transparent: opacity < 1,
      opacity,
      depthWrite: opacity >= 1,
      // Win depth ties with whatever lies flat beneath it.
      polygonOffset: true,
      polygonOffsetFactor: -2,
      polygonOffsetUnits: -4,
    });
    const mesh = new THREE.Mesh(mergeParts(THREE, parts), material);
    mesh.name = name;
    mesh.raycast = () => {};
    mesh.renderOrder = 3;
    mesh.visible = ![...this.hidden].some((layer) => name.startsWith(layer));
    this.group.add(mesh);
    return mesh;
  }

  /**
   * A building's imports and co-change partners.
   *
   * `positionOf(id)` returns the ground point `{x, y, z, width, depth}` of a
   * building, or of its district's centre when that building is not resident
   * (then `approximate: true`), or null when it is unknown.
   */
  showBuilding(building, { outgoing = [], incoming = [], partners = [], impact = [], hidden = [], clones = [], positionOf }) {
    this.clear();
    const THREE = this.THREE;
    const from = positionOf(building.id);
    if (!from) return;
    const radius = Math.max(0.25, Math.min(1.1, Math.max(from.width || 4, from.depth || 4) * 0.035));
    const start = { x: from.x, y: from.y + Math.max(2, (building.height || 4) * 0.5), z: from.z };
    const groups = { out: [], in: [], violation: [] };
    const drawn = { out: 0, in: 0, violation: 0 };
    const add = (kind, id) => {
      if (drawn[kind] >= LINK_BUDGET[kind]) return;
      const to = positionOf(id);
      if (!to || (Math.abs(to.x - from.x) < 0.01 && Math.abs(to.z - from.z) < 0.01)) return;
      const end = { x: to.x, y: to.y + (to.approximate ? 0.5 : Math.max(1, (to.height || 4) * 0.5)), z: to.z };
      const [a, b] = kind === 'in' ? [end, start] : [start, end];
      groups[kind].push(arc(THREE, a, b, radius));
      groups[kind].push(landing(THREE, kind === 'in' ? a : b, radius));
      drawn[kind]++;
    };
    const violatingOut = outgoing.filter(([, v]) => v).length;
    const violatingIn = incoming.filter(([, v]) => v).length;
    for (const [id, violates] of outgoing) add(violates ? 'violation' : 'out', id);
    for (const [id, violates] of incoming) add(violates ? 'violation' : 'in', id);
    this._mesh('import-lines-out', groups.out, LINK_COLOURS.out);
    this._mesh('import-lines-in', groups.in, LINK_COLOURS.in);
    this._mesh('import-lines-violation', groups.violation, LINK_COLOURS.violation);

    // Co-change strength: a partner that changes with this file in forty
    // commits is a different fact from one that did so once, so the ring is
    // graded from a hairline up to the width a lone ring used to have.
    const rings = [];
    const busiest = heaviest(partners, (pair) => Number(pair[1]) || 0);
    for (const [id, shared] of partners.slice(0, MAX_RINGS)) {
      const at = positionOf(id);
      if (!at || at.approximate) continue;
      const outer = Math.max(at.width || 4, at.depth || 4) * 0.72 + 1.2;
      const grade = Math.sqrt((Number(shared) || 0) / busiest);
      const width = outer * (0.05 + 0.07 * grade);
      const geometry = new THREE.RingGeometry(outer - width, outer, 32);
      geometry.rotateX(-Math.PI / 2);
      geometry.translate(at.x, at.y + GROUND_LIFT + 0.04, at.z);
      rings.push(tag(geometry, PART_FIXED, 0, 1));
    }
    this._mesh('cochange-rings', rings, LINK_COLOURS.cochange, 0.85);

    // The flood map: a flat disc under each downstream file. Drawn below the
    // co-change rings, which stay legible on top of it when a file is both.
    const floods = IMPACT_COLOURS.map(() => []);
    let flooded = 0;
    for (const [id, hop] of impact) {
      if (flooded >= MAX_FLOOD) break;
      const at = positionOf(id);
      if (!at || at.approximate || hop < 1) continue;
      // Wider than the plot's half-diagonal, so the flood shows as a halo
      // around the building rather than a disc hidden underneath it.
      const radius = Math.hypot(at.width || 4, at.depth || 4) * 0.5 + 2.4;
      const geometry = new THREE.CircleGeometry(radius, 28);
      geometry.rotateX(-Math.PI / 2);
      geometry.translate(at.x, at.y + GROUND_LIFT, at.z);
      floods[Math.min(hop, IMPACT_HOPS) - 1].push(tag(geometry, PART_FIXED, 0, 1));
      flooded++;
    }
    floods.forEach((parts, i) => this._mesh(`impact-rings-${i + 1}`, parts, IMPACT_COLOURS[i], 0.55 - i * 0.07));
    // Relationships the imports do not show: hidden coupling and copied code.
    const endOf = (id) => {
      const to = positionOf(id);
      if (!to || (Math.abs(to.x - from.x) < 0.01 && Math.abs(to.z - from.z) < 0.01)) return null;
      return { x: to.x, y: to.y + (to.approximate ? 0.5 : Math.max(1, (to.height || 4) * 0.5)), z: to.z };
    };
    const hiddenParts = [];
    let hiddenDrawn = 0;
    for (const [id] of hidden.slice(0, LINK_BUDGET.hidden)) {
      const end = endOf(id);
      if (!end) continue;
      hiddenParts.push(...dashedArc(THREE, start, end, radius * 0.9));
      hiddenParts.push(landing(THREE, end, radius));
      hiddenDrawn++;
    }
    this._mesh('hidden-arcs', hiddenParts, LINK_COLOURS.hidden);
    // Clone arcs are graded by the share of the smaller file that is copied:
    // a near-identical twin flies a full-thickness arc, a 10% echo a hairline.
    const cloneParts = [];
    let clonesDrawn = 0;
    for (const [id, ratio] of clones.slice(0, LINK_BUDGET.clone)) {
      const end = endOf(id);
      if (!end) continue;
      const share = Math.max(0, Math.min(1, Number(ratio) || 0));
      cloneParts.push(arc(THREE, start, end, radius * (0.45 + 0.75 * share), 0.3 + 0.15 * share));
      cloneParts.push(landing(THREE, end, radius * (0.8 + 0.5 * share)));
      clonesDrawn++;
    }
    this._mesh('clone-links', cloneParts, LINK_COLOURS.clone);
    this._commit({
      kind: 'building',
      // The record's own count, exact and to every hop: the flood map below
      // shows a capped window onto it, never the whole thing.
      impact: building.impact || 0,
      impactHops: IMPACT_HOPS,
      districts: 0,
      types: [
        linkRow('out', outgoing.length - violatingOut, drawn.out),
        linkRow('in', incoming.length - violatingIn, drawn.in),
        linkRow('violation', violatingOut + violatingIn, drawn.violation),
        linkRow('cochange', partners.length, rings.length, { cap: MAX_RINGS }),
        {
          id: 'impact',
          colour: IMPACT_CSS[0],
          total: impact.length,
          drawn: flooded,
          cap: MAX_FLOOD,
          more: Math.max(0, impact.length - flooded),
          truncated: flooded < impact.length,
          hops: IMPACT_HOPS,
        },
        linkRow('hidden', hidden.length, hiddenDrawn),
        linkRow('clone', clones.length, clonesDrawn),
      ],
      // The pre-existing flat summary, unchanged: the self-test reads
      // `impact` and `flooded` off it.
      outgoing: outgoing.length,
      incoming: incoming.length,
      partners: partners.length,
      flooded,
      hidden: hidden.length,
      clones: clones.length,
    });
  }

  /**
   * The arcs between two folders, whichever is the source: one district, or a
   * region's plinth to the districts outside it. Same geometry, same weights,
   * one budget per type.
   */
  _folderArcs(links, from, centreOf) {
    const THREE = this.THREE;
    const strongest = heaviest(links, (l) => l.weight || 1);
    const groups = { out: [], in: [], violation: [], cochange: [] };
    const drawn = { out: 0, in: 0, violation: 0, cochange: 0 };
    for (const link of links) {
      const kind = link.violates ? 'violation' : link.kind;
      if (drawn[kind] >= LINK_BUDGET[kind]) continue;
      const to = centreOf(link.district);
      if (!to) continue;
      // Thickness says how strong the relationship is, within a band that
      // stays a line rather than a pipe at any city size.
      const radius = 0.35 + 1.5 * Math.sqrt((link.weight || 1) / strongest);
      const [a, b] = link.kind === 'in' ? [to, from] : [from, to];
      // Co-change arcs fly higher, so they separate from the import arcs
      // between the same two folders.
      groups[kind].push(arc(THREE, a, b, radius, link.kind === 'cochange' ? 0.34 : 0.2));
      groups[kind].push(landing(THREE, link.kind === 'in' ? a : b, radius));
      drawn[kind]++;
    }
    const counts = { out: 0, in: 0, violation: 0, cochange: 0 };
    for (const link of links) counts[link.violates ? 'violation' : link.kind]++;
    return {
      groups,
      types: [
        linkRow('out', counts.out, drawn.out),
        linkRow('in', counts.in, drawn.in),
        linkRow('violation', counts.violation, drawn.violation),
        linkRow('cochange', counts.cochange, drawn.cochange),
      ],
    };
  }

  _drawFolderLinks(links, from, centreOf) {
    const { groups, types } = this._folderArcs(links, from, centreOf);
    // Named for the legend's "Folder links" switch whichever of the two
    // sources is selected, so the City Guide switch still finds them.
    this._mesh('district-links-out', groups.out, LINK_COLOURS.out);
    this._mesh('district-links-in', groups.in, LINK_COLOURS.in);
    this._mesh('district-links-violation', groups.violation, LINK_COLOURS.violation);
    this._mesh('district-links-cochange', groups.cochange, LINK_COLOURS.cochange, 0.6);
    return types;
  }

  /**
   * A district's folder-level relationships. `links` is
   * `[{district, kind: 'out'|'in'|'cochange', weight, violates}]`, weight in
   * edges or shared commits; `centreOf(district)` gives its ground centre.
   */
  showDistrict(district, { links = [], centreOf }) {
    this.clear();
    const from = centreOf(district);
    if (!from) return;
    const types = this._drawFolderLinks(links, from, centreOf);
    this._commit({ kind: 'district', impact: 0, impactHops: IMPACT_HOPS, districts: 1, types, links: links.length });
  }

  /**
   * A region's relationships: the union of its member districts' folder links,
   * drawn from the plinth itself. `memberDistricts` are the districts inside
   * the region, `deps` is `manifest.dependencies` and `centreOf` is the same
   * ground-centre callback as `showDistrict`, called with the region for the
   * source end. Traffic between two members is internal and is not drawn; a
   * relationship is with the rest of the city, which is the thing being asked.
   */
  showRegion(region, memberDistricts = [], { deps = null, districtOf, centreOf } = {}) {
    this.clear();
    if (!region || !centreOf) return;
    const members = new Map();
    for (const district of memberDistricts) {
      if (district && district.id !== undefined) members.set(district.id, district);
    }
    const inside = new Set(members.keys());
    const resolve = districtOf || ((id) => members.get(id));
    const links = [];
    const seen = new Set();
    const add = (kind, other, weight, violates) => {
      const district = resolve(other);
      if (!district) return;
      const key = `${kind}:${other}`;
      if (seen.has(key)) return;
      seen.add(key);
      links.push({ district, kind, weight, violates: Boolean(violates) });
    };
    if (deps) {
      const violating = new Set((deps.violatingPairs || []).map(([a, b]) => `${a}>${b}`));
      for (const [fromId, toId, count] of deps.matrix || []) {
        if (inside.has(fromId) === inside.has(toId)) continue;
        add(inside.has(fromId) ? 'out' : 'in', inside.has(fromId) ? toId : fromId, count, violating.has(`${fromId}>${toId}`));
      }
      const coupling = (deps.coupling || []).filter(([a, b]) => inside.has(a) !== inside.has(b));
      const commits = heaviest(coupling, (row) => row[3] || 0);
      // Scaled onto the import weights, so the thickest co-change arc and the
      // thickest import arc are comparable on screen.
      const scale = heaviest(links, (l) => l.weight || 1);
      for (const [a, b, , shared] of coupling) {
        add('cochange', inside.has(a) ? b : a, (shared / commits) * scale, false);
      }
    }
    const from = centreOf(region);
    if (!from) return;
    const types = this._drawFolderLinks(links, from, centreOf);
    this._commit({
      kind: 'region',
      impact: 0,
      impactHops: IMPACT_HOPS,
      districts: inside.size,
      types,
      links: links.length,
    });
  }
}

/**
 * The plan view's folder arrows: the heaviest folder-to-folder imports, and
 * every folder pair with an import against the layering, drawn flat over the
 * map. Folder level and capped at `MAX_FLOWS`, so the plan shows the shape of
 * the architecture rather than every file edge (the tangle skybridges were
 * removed for). Shown only while the plan view is up; the viewer toggles
 * `group.visible`.
 */
export const MAX_FLOWS = 15;

export function planFlowList(manifest, centreOf) {
  const deps = manifest.dependencies;
  if (!deps || !deps.matrix) return [];
  const violating = new Map((deps.violatingPairs || []).map(([a, b, n]) => [`${a}>${b}`, n]));
  const rows = [...deps.matrix].sort((a, b) => b[2] - a[2]);
  const chosen = rows.slice(0, MAX_FLOWS);
  for (const row of rows.slice(MAX_FLOWS)) if (violating.has(`${row[0]}>${row[1]}`)) chosen.push(row);
  const flows = [];
  for (const [a, b, count] of chosen) {
    const from = centreOf(manifest.districts[a]);
    const to = centreOf(manifest.districts[b]);
    if (!from || !to) continue;
    flows.push({ from, to, weight: count, violates: violating.has(`${a}>${b}`), a, b });
  }
  return flows;
}

export class PlanFlows {
  constructor(THREE, scene) {
    this.THREE = THREE;
    this.group = new THREE.Group();
    this.group.name = 'plan-flows';
    this.group.visible = false;
    this.layerOn = true;
    this.flows = [];
    scene.add(this.group);
  }

  setLayerVisible(name, visible) {
    if (name === 'plan-flows') this.layerOn = visible;
  }

  build(manifest, centreOf, height = 0.6) {
    const THREE = this.THREE;
    for (const child of [...this.group.children]) {
      this.group.remove(child);
      if (child.geometry) child.geometry.dispose();
      // Same texture gap as `SelectionOverlay.clear`: free `map` before the
      // material, guarded for the (normal) mapless case.
      if (child.material && child.material.map) child.material.map.dispose();
      if (child.material) child.material.dispose();
    }
    this.flows = planFlowList(manifest, centreOf);
    if (!this.flows.length) return;
    const heaviest = Math.max(1, ...this.flows.map((f) => f.weight));
    const span = Math.max(manifest.bounds[2], manifest.bounds[3]);
    const parts = { out: [], violation: [] };
    for (const flow of this.flows) {
      const { from, to } = flow;
      // The bend, the normal and the length come from `flowGeometry`, the same
      // derivation the 2D minimap arrow uses, so the arrow on the plan and the
      // arrow in the corner cannot disagree about which way round the curve is.
      const { dx, dz, length, bend, nx, nz } = flowGeometry(from, to);
      if (length < 1) continue;
      // On the ground, drawn over everything (depthTest off): lifted above
      // the skyline instead, perspective would shift each arrow away from
      // the folders it joins, the further from the plan's centre the more.
      // The floor is `plinthTop(level) + 1` because `centreOf` returns a
      // district's centre, and the plinth is what a district stands on.
      const y = Math.max(from.y || 0, to.y || 0) + height;
      const radius = Math.max(0.6, span * 0.0025) * (0.6 + 1.6 * Math.sqrt(flow.weight / heaviest));
      // Stop short of the centres so the arrowhead lands beside the label.
      const trim = Math.min(length * 0.15, span * 0.03);
      const start = new THREE.Vector3(from.x + (dx / length) * trim, y, from.z + (dz / length) * trim);
      const end = new THREE.Vector3(to.x - (dx / length) * trim, y, to.z - (dz / length) * trim);
      const mid = new THREE.Vector3((start.x + end.x) / 2 + nx * bend, y, (start.z + end.z) / 2 + nz * bend);
      const curve = new THREE.QuadraticBezierCurve3(start, mid, end);
      const bucket = flow.violates ? parts.violation : parts.out;
      bucket.push(tag(new THREE.TubeGeometry(curve, 24, radius, 6, false), PART_FIXED, 0, 1));
      const tangent = curve.getTangent(1).normalize();
      const head = new THREE.ConeGeometry(radius * 3.2, radius * 8, 10);
      head.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), tangent));
      head.translate(end.x, end.y, end.z);
      bucket.push(tag(head, PART_FIXED, 0, 1));
    }
    for (const [kind, colour] of [['out', LINK_COLOURS.out], ['violation', LINK_COLOURS.violation]]) {
      if (!parts[kind].length) continue;
      const material = new THREE.MeshBasicMaterial({ color: colour, transparent: true, opacity: 0.85, depthTest: false });
      const mesh = new THREE.Mesh(mergeParts(THREE, parts[kind]), material);
      mesh.name = `plan-flows-${kind}`;
      mesh.raycast = () => {};
      mesh.renderOrder = 5;
      this.group.add(mesh);
    }
  }

  /** Called every frame: only in the plan view, and only while switched on. */
  sync(inPlan) {
    this.group.visible = Boolean(inPlan && this.layerOn && this.group.children.length);
  }
}
