/**
 * The minimap: the whole plan in a corner, and a way to get anywhere on it.
 *
 * A city seen from the street loses its shape -- which district you are in,
 * where the one you are looking for is, how far it is. The minimap keeps the
 * plan on screen at all times: regions, roads and district plates straight
 * from the manifest (so districts that have not streamed in are still there),
 * tinted by the active colour lens, with the filter's matches, the selection
 * and the reader's noted files marked on top, and the camera drawn as a view
 * cone (or, in the plan view, as the rectangle of ground on screen).
 *
 * Click flies there; drag scrubs across the city; the wheel zooms the map, not
 * the camera. It is a 2D canvas rather than a second WebGL pass: the plan is a
 * few hundred rectangles, and a canvas is cheap, sharp at any pixel ratio, and
 * independent of what is resident.
 *
 * The map is reachable without a mouse: it takes focus, the arrow keys pan it
 * the way a drag does, and Enter flies to the middle of the map -- the same two
 * calls a click makes, so a keyboard gesture and a pointer gesture cannot
 * disagree about where the camera went.
 *
 * Nothing here reads a name except through `host.districtLabel`, which already
 * respects a locked city.
 *
 * Nothing here states a colour either. The map is a VIEW over the manifest and
 * over the same overlay the 3D scene draws, so every colour and every piece of
 * arrow geometry on it is read from `selection.js` (`MAP_STYLE`), and the two
 * colours the stylesheet owns are read from the stylesheet at paint time. What
 * is left here is geometry: where a building is, in the one convention
 * `host.positionOf` states, and how the projection maps it onto the canvas.
 */

import { LINK_CSS, MAP_STYLE, flowGeometry, arrowHeadPoints } from './selection.js';

const STORAGE_KEY = 'zion.minimap.collapsed';
const ZOOM_MIN = 1;
const ZOOM_MAX = 8;
const REGION_FILL = ['#141a26', '#18202e', '#1c2536', '#212b3d'];
/**
 * Only reached when the stylesheet that owns the panel's background is not in
 * the document at all, which is a page with no theme rather than a city with
 * one. Black is not a viewer colour; it is the absence of the answer.
 */
const NO_PANEL = '#000';

function readCollapsed() {
  try {
    const value = localStorage.getItem(STORAGE_KEY);
    if (value === '1') return true;
    if (value === '0') return false;
  } catch {
    // Storage can be blocked (private window, file://); the map still works.
  }
  return window.innerWidth < 700;
}

function writeCollapsed(collapsed) {
  try {
    localStorage.setItem(STORAGE_KEY, collapsed ? '1' : '0');
  } catch {
    /* not persisted, which is fine */
  }
}

export class MiniMap {
  /**
   * `host` is the viewer's side of the contract:
   *   manifest, THREE, camera
   *   buildings()            resident buildings
   *   colourOf(building)     a THREE.Color under the current lens
   *   matches()              Set of matching building ids, or null (no filter)
   *   positionOf(id)         {x, z, width, depth, approximate?} for any id --
   *                          the CENTRE of the footprint, and the only
   *                          statement of where a building is
   *   buildingRect(id)       optional, {x, z, width, depth}: the footprint's
   *                          corner. Read if the viewer offers it, and derived
   *                          from `positionOf` if it does not.
   *   selection()            {kind, building|district} or null
   *   notedIds()             Set of building ids with a note, or null
   *   districtLabel(d)       a display name
   *   mode()                 'fly' | 'walk' | 'orbit' | 'top' | 'interior'
   *   visibleRect()          [x, z, w, h] of the plan view, when mode is 'top'
   *   navigate(x, z, how)    how = 'fly' (animated) | 'scrub' (immediate) | {district}
   *   gradesShown()          whether folder grade letters are drawn
   *   flows()                the plan view's folder arrows [{from, to, weight, violates}]
   */
  constructor(root, host) {
    this.root = root;
    this.host = host;
    this.canvas = root.querySelector('canvas');
    this.ctx = this.canvas.getContext('2d');
    this.tip = root.querySelector('.minimap-tip');
    this.zoom = 1;
    this.dirty = true;
    this.lastDraw = 0;
    this.background = document.createElement('canvas');
    this.focus = null; // map centre in world units when zoomed in
    this.drag = null;
    this.collapsed = readCollapsed();
    this._box = null; // the measured backing-store size, owned by `_measure`
    this._resizeObserver = null; // set by `_observeCanvas`, for the map's life
    this._applyCollapsed();

    root.querySelector('.minimap-toggle').addEventListener('click', () => this.toggle());
    root.querySelector('.minimap-pill').addEventListener('click', () => this.toggle(false));
    root.querySelector('.minimap-zoom-in').addEventListener('click', () => this.setZoom(this.zoom * 2));
    root.querySelector('.minimap-zoom-out').addEventListener('click', () => this.setZoom(this.zoom / 2));

    const canvas = this.canvas;
    // The plan has no text alternative of its own, so the label says what the
    // map is and what a keyboard can do with it. The district list in City
    // Hall is the same information in words.
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('tabindex', '0');
    canvas.setAttribute(
      'aria-label',
      'Plan of the city, tinted by the current colour lens, with the filter matches, ' +
        'your notes and the current selection marked. Click to fly there, drag to scrub, ' +
        'Shift-click to frame a folder. With the keyboard: the arrow keys pan the map, ' +
        'Enter or Space flies to the middle of it, Shift-Enter frames the folder there.'
    );
    canvas.addEventListener('pointerdown', (event) => this._down(event));
    canvas.addEventListener('pointermove', (event) => this._move(event));
    canvas.addEventListener('pointerup', (event) => this._up(event));
    canvas.addEventListener('pointercancel', () => { this.drag = null; });
    canvas.addEventListener('pointerleave', () => { this.tip.hidden = true; });
    canvas.addEventListener('keydown', (event) => this._key(event));
    canvas.addEventListener('wheel', (event) => {
      event.preventDefault();
      event.stopPropagation();
      const world = this.toWorld(event);
      this.setZoom(this.zoom * (event.deltaY < 0 ? 1.5 : 1 / 1.5), world);
    }, { passive: false });
    // Keys typed over the map must not also fly the camera.
    root.addEventListener('keydown', (event) => event.stopPropagation());

    this._observeFooter();
    this._measure();
    this._observeCanvas();
  }

  /** Keep the map clear of the footer, whose height changes as it wraps. */
  _observeFooter() {
    const footer = document.getElementById('controls');
    if (!footer) return;
    const set = () => document.documentElement.style.setProperty('--footer-h', `${footer.offsetHeight}px`);
    set();
    if ('ResizeObserver' in window) new ResizeObserver(set).observe(footer);
    window.addEventListener('resize', set);
  }

  toggle(collapsed = !this.collapsed) {
    this.collapsed = collapsed;
    writeCollapsed(collapsed);
    this._applyCollapsed();
    this.invalidate();
  }

  _applyCollapsed() {
    this.root.classList.toggle('collapsed', this.collapsed);
    document.body.classList.toggle('minimap-open', !this.collapsed);
    const button = this.root.querySelector('.minimap-toggle');
    if (button) {
      if (this.root.id && !button.getAttribute('aria-controls')) {
        button.setAttribute('aria-controls', this.root.id);
      }
      button.setAttribute('aria-expanded', String(!this.collapsed));
    }
    // Toggling the class IS the change, so this is a command and not a read:
    // measure now, so the first frame after the map comes back is drawn into a
    // backing store that already matches it.
    this._measure();
  }

  setZoom(zoom, around) {
    const next = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, zoom));
    if (next === this.zoom) return;
    this.zoom = next;
    this.focus = next === 1 ? null : (around || this.focus || this._cameraGround());
    this.invalidate();
  }

  /** Anything the background shows changed: lens, filter, residency, notes, selection. */
  invalidate() {
    this.dirty = true;
  }

  // -------------------------------------------------------------------------
  // Projection
  // -------------------------------------------------------------------------

  _size() {
    if (!this._box) this._measure();
    // Folded away, there is no box: report the placeholder rather than throw,
    // so a pointer event that arrives during the fold is a no-op.
    return this._box || { width: 1, height: 1, ratio: 1, cssWidth: 1, cssHeight: 1 };
  }

  /**
   * The one place the canvases are resized, and the one that says so.
   *
   * Reassigning `canvas.width` allocates a new backing store and blanks it, so
   * the cached plan on `this.background` is gone with it and `dirty` has to be
   * set again. That is why the mutation cannot live inside `_size()`, which
   * every frame, every wheel tick and every pointer move reads: a read that can
   * throw away a drawn plan is a read with a side effect nobody asked for.
   *
   * A zero CSS box is deliberately NOT honoured. Folding the map away is
   * `display: none`, and resizing to 1x1 and back again cost two allocations of
   * both canvases and two full redraws of the plan -- to be discarded, because
   * the map is folded and drawing nothing is correct. The observer below reports
   * the real size the moment it comes back.
   */
  _measure() {
    const rect = this.canvas.getBoundingClientRect();
    if (rect.width < 1 || rect.height < 1) return;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    const width = Math.max(1, Math.round(rect.width * ratio));
    const height = Math.max(1, Math.round(rect.height * ratio));
    // The ratio the map is actually drawn at, which is the only one that can
    // convert a line width in CSS pixels into backing-store pixels.
    this._box = { width, height, ratio: width / rect.width, cssWidth: rect.width, cssHeight: rect.height };
    if (this.canvas.width === width && this.canvas.height === height) return;
    this.canvas.width = width;
    this.canvas.height = height;
    this.background.width = width;
    this.background.height = height;
    this.dirty = true;
  }

  /**
   * The map's box changes from the footer reflowing, the viewport changing and
   * the map being folded, so the size is observed rather than discovered by the
   * next reader. A `ResizeObserver` callback runs before the next paint, so the
   * map is never drawn into a store that no longer matches its CSS box.
   */
  _observeCanvas() {
    const measure = () => this._measure();
    // Kept on the instance: an observer with a live observation is reachable
    // from the node it watches, but holding it is what says this belongs to the
    // map for as long as the map is on the page.
    this._resizeObserver = 'ResizeObserver' in window ? new ResizeObserver(measure) : null;
    if (this._resizeObserver) this._resizeObserver.observe(this.canvas);
    window.addEventListener('resize', measure);
    // A pure ratio change (zoom, display move) changes no CSS box, so the
    // ResizeObserver above never fires and `_measure` -- which does re-read
    // `window.devicePixelRatio` -- is never called again: the backing store
    // would stay at the old ratio. Watch the resolution itself, the same
    // exact-query form `main.js` uses, re-armed for the new ratio (an exact
    // query matches at one ratio only). Page-lifetime like the observers
    // above; `_measure` is a no-op while folded, so re-measuring a hidden
    // map costs a rect read and nothing else.
    if (typeof window.matchMedia === 'function') {
      this._ratioQuery = null;
      const onResolution = () => {
        if (this._ratioQuery) this._ratioQuery.removeEventListener('change', onResolution);
        this._ratioQuery = window.matchMedia(`(resolution: ${window.devicePixelRatio || 1}dppx)`);
        this._ratioQuery.addEventListener('change', onResolution);
        this._measure();
      };
      this._ratioQuery = window.matchMedia(`(resolution: ${window.devicePixelRatio || 1}dppx)`);
      this._ratioQuery.addEventListener('change', onResolution);
    }
  }

  /** World window currently mapped onto the canvas: [x, z, w, h]. */
  _window() {
    const [bx, bz, bw, bh] = this.host.manifest.bounds;
    const pad = Math.max(bw, bh) * 0.03;
    const span = Math.max(bw, bh) + pad * 2;
    const size = span / this.zoom;
    const centre = this.zoom === 1 || !this.focus
      ? { x: bx + bw / 2, z: bz + bh / 2 }
      : this.focus;
    return [centre.x - size / 2, centre.z - size / 2, size, size];
  }

  /**
   * The whole projection, in one object: the world->canvas scale and offset, the
   * backing-store size, and the ratio between them.
   *
   * `ratio` is carried here rather than recomputed at each call site from
   * `getBoundingClientRect()`. Four of the five readers of this object draw CSS
   * pixels -- a line width, a disc radius, an arrowhead -- and all of them need
   * to know how many backing-store pixels a CSS pixel is. When that was derived
   * separately in four places, dropping it from this object was the kind of
   * omission that reads as a NaN three calls away.
   */
  _transform() {
    const { width, height, ratio } = this._size();
    const [wx, wz, ww, wh] = this._window();
    const scale = Math.min(width / ww, height / wh);
    const ox = (width - ww * scale) / 2 - wx * scale;
    const oz = (height - wh * scale) / 2 - wz * scale;
    return { scale, ox, oz, width, height, ratio };
  }

  toCanvas(x, z, t = this._transform()) {
    return [x * t.scale + t.ox, z * t.scale + t.oz];
  }

  /**
   * Canvas event -> world ground point.
   *
   * The rect is read here, not cached: an event carries a viewport coordinate
   * and the only way to know where that is in the box is to ask the box, and
   * asking changes nothing. The ratio is the measured one, so a pointer and a
   * drawn pixel cannot disagree about the scale.
   */
  toWorld(event) {
    const rect = this.canvas.getBoundingClientRect();
    const t = this._transform();
    const cx = (event.clientX - rect.left) * t.ratio;
    const cz = (event.clientY - rect.top) * t.ratio;
    return { x: (cx - t.ox) / t.scale, z: (cz - t.oz) / t.scale };
  }

  _cameraGround() {
    const position = this.host.camera.position;
    return { x: position.x, z: position.z };
  }

  /**
   * A building's ground rectangle AND its centre, from one accessor.
   *
   * This map used to hold two coordinate conventions at once. The rectangle was
   * re-derived from the raw record -- the footprint's corner, `building.x` and
   * `building.y` -- while the note pin, the filter dot and the selection ring
   * all came from `host.positionOf`, which reports the CENTRE. A record whose
   * `y` is the plan's z and whose `width`/`depth` are the footprint's extents
   * makes those two agree arithmetically, so nothing was misplaced today, and
   * that is exactly the problem: the agreement was a coincidence of arithmetic
   * that no check asserted and that any future change to `positionOf` would
   * silently break. Both marks now come out of the one accessor, so the
   * rectangle is the accessor's centre less half its own extents and the ring is
   * the accessor's centre, and the two cannot come apart.
   *
   * `host.buildingRect(id)` is preferred when the viewer offers it, so the
   * footprint's corner can be stated once next to the rest of the geometry.
   * Everything returned here is the same `{x, z, width, depth}` either way.
   */
  buildingRect(id) {
    const point = this.host.buildingRect ? this.host.buildingRect(id) : this.host.positionOf(id);
    if (!point) return null;
    const width = point.width || 4;
    const depth = point.depth || 4;
    return {
      x: point.x - width / 2,
      z: point.z - depth / 2,
      width,
      depth,
      cx: point.x,
      cz: point.z,
      approximate: point.approximate,
    };
  }

  districtAt(point) {
    for (const district of this.host.manifest.districts || []) {
      const [x, z, w, h] = district.rect;
      if (point.x >= x && point.x <= x + w && point.z >= z && point.z <= z + h) return district;
    }
    return null;
  }

  // -------------------------------------------------------------------------
  // Pointer
  // -------------------------------------------------------------------------

  _down(event) {
    if (event.button !== 0) return;
    this.drag = { x: event.clientX, y: event.clientY, moved: 0 };
    try {
      this.canvas.setPointerCapture?.(event.pointerId);
    } catch {
      /* synthetic events have no pointer to capture */
    }
  }

  _move(event) {
    const world = this.toWorld(event);
    const district = this.districtAt(world);
    if (district && !this.drag) {
      this.tip.hidden = false;
      this.tip.textContent = this.host.districtLabel(district);
    } else if (!this.drag) {
      this.tip.hidden = true;
    }
    if (!this.drag) return;
    this.drag.moved += Math.abs(event.clientX - this.drag.x) + Math.abs(event.clientY - this.drag.y);
    this.drag.x = event.clientX;
    this.drag.y = event.clientY;
    if (this.drag.moved > 4) this.host.navigate(world.x, world.z, 'scrub');
  }

  _up(event) {
    const drag = this.drag;
    this.drag = null;
    try {
      this.canvas.releasePointerCapture?.(event.pointerId);
    } catch {
      /* nothing to release */
    }
    if (!drag || drag.moved > 4) return;
    this._activate(this.toWorld(event), event.shiftKey);
  }

  /**
   * A point on the map was chosen: fly there, or frame the folder under it.
   * Shared by the click and the keyboard so both take exactly the same route
   * through the viewer.
   */
  _activate(world, frame) {
    const district = frame ? this.districtAt(world) : null;
    if (district) this.host.navigate(world.x, world.z, { district });
    else this.host.navigate(world.x, world.z, 'fly');
  }

  /**
   * Keyboard: the arrows pan by the same call a drag makes, and Enter flies to
   * the middle of what the map is currently showing. The keydown on the root
   * below stops these from also reaching the camera's own key handler.
   */
  _key(event) {
    const [wx, wz, ww, wh] = this._window();
    const centre = { x: wx + ww / 2, z: wz + wh / 2 };
    const step = Math.max(ww, wh) * 0.12;
    const moves = {
      ArrowUp: { x: 0, z: -step },
      ArrowDown: { x: 0, z: step },
      ArrowLeft: { x: -step, z: 0 },
      ArrowRight: { x: step, z: 0 },
    };
    if (moves[event.key]) {
      event.preventDefault();
      const { x, z } = moves[event.key];
      this.host.navigate(centre.x + x, centre.z + z, 'scrub');
      return;
    }
    if (event.key === 'Enter' || event.key === ' ' || event.key === 'Spacebar') {
      event.preventDefault();
      this._activate(centre, event.shiftKey);
    }
  }

  // -------------------------------------------------------------------------
  // Drawing
  // -------------------------------------------------------------------------

  /**
   * The colour behind the plan, read from the stylesheet that declares it.
   *
   * The map used to carry a fourth copy of the panel's own background. It is
   * read once, lazily, because a computed-style read forces a layout and the
   * plan is redrawn far more often than the theme is.
   */
  _panelColour() {
    if (this._panel === undefined) {
      const value = getComputedStyle(this.root).getPropertyValue(MAP_STYLE.panelProperty);
      const trimmed = value && value.trim() ? value.trim() : '';
      this._panel = trimmed || NO_PANEL;
    }
    return this._panel;
  }

  /**
   * The five grade letters, in the colours `hud.css` paints `.grade-A` ..
   * `.grade-F` with.
   *
   * The map used to keep its own copy of those five hexes, which is how the
   * letter on a plan and the badge on a folder row could end up different
   * colours with nothing anywhere saying so. The class names live in
   * `MAP_STYLE`; the colours are read out of the sheet through a probe, once,
   * when the plan is first painted. A grade the sheet does not answer for is
   * not drawn rather than drawn in a colour this file made up.
   */
  _gradeColours() {
    if (this._grades) return this._grades;
    const probe = document.createElement('span');
    probe.setAttribute('aria-hidden', 'true');
    probe.style.cssText = 'position:absolute;left:0;top:0;width:0;height:0;opacity:0;pointer-events:none';
    const colours = {};
    try {
      this.root.appendChild(probe);
      for (const [letter, className] of Object.entries(MAP_STYLE.gradeClass)) {
        probe.className = className;
        const colour = getComputedStyle(probe).backgroundColor;
        if (colour) colours[letter] = colour;
      }
    } finally {
      // A probe left inside the panel would be a hidden node in the map's own
      // box forever, so it comes out even if a computed style read throws.
      probe.remove();
    }
    this._grades = colours;
    return colours;
  }

  /** Called every frame; redraws at ~20 Hz, the background only when dirty. */
  update(now) {
    if (this.collapsed || this.root.hidden) return;
    if (now - this.lastDraw < 50) return;
    this.lastDraw = now;
    // Zoomed in, the map follows the camera once it nears the edge.
    if (this.zoom > 1 && this.host.mode() !== 'interior') {
      const ground = this._cameraGround();
      const [wx, wz, ww, wh] = this._window();
      const inset = ww * 0.2;
      if (ground.x < wx + inset || ground.x > wx + ww - inset || ground.z < wz + inset || ground.z > wz + wh - inset) {
        this.focus = ground;
        this.dirty = true;
      }
    }
    const t = this._transform();
    if (this.dirty) this._drawBackground(t);
    const ctx = this.ctx;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, t.width, t.height);
    ctx.drawImage(this.background, 0, 0);
    this._drawFlows(ctx, t);
    this._drawCamera(ctx, t);
  }

  _drawBackground(t) {
    this.dirty = false;
    const host = this.host;
    const manifest = host.manifest;
    const ctx = this.background.getContext('2d');
    const ratio = t.ratio;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = this._panelColour();
    ctx.fillRect(0, 0, t.width, t.height);

    const rect = (r, fill) => {
      const [x, z] = this.toCanvas(r[0], r[1], t);
      ctx.fillStyle = fill;
      ctx.fillRect(x, z, r[2] * t.scale, r[3] * t.scale);
    };

    for (const region of manifest.regions || []) {
      rect(region.rect, REGION_FILL[Math.min(REGION_FILL.length - 1, region.level || 0)]);
    }

    // Roads by class: highways wide and bright, alleys thin and dim.
    for (const street of manifest.streets || []) {
      const cls = street.length > 4 ? street[4] : 2;
      const [x, z] = this.toCanvas(street[0], street[1], t);
      ctx.fillStyle = cls === 0 ? '#3a4254' : cls === 1 ? '#2e3545' : '#252b38';
      const w = Math.max(street[2] * t.scale, 0.5 * ratio);
      const h = Math.max(street[3] * t.scale, 0.5 * ratio);
      // Streets are rectangles already; keep hairline ones visible.
      ctx.fillRect(x, z, w, h);
    }

    // City Hall's plaza: the one landmark every city has, as a gold disc.
    const hall = manifest.cityHall;
    if (hall && hall.centre) {
      const [hx, hz] = this.toCanvas(hall.centre[0], hall.centre[1], t);
      ctx.fillStyle = MAP_STYLE.hallFill;
      ctx.strokeStyle = MAP_STYLE.hallStroke;
      ctx.lineWidth = ratio;
      ctx.beginPath();
      ctx.arc(hx, hz, Math.max(3 * ratio, (hall.plazaRadius || 10) * t.scale * 0.8), 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }

    // District plates tinted by the lens: the mean colour of what stands on it.
    const buildings = host.buildings() || [];
    const sums = new Map();
    const colours = new Map();
    for (const building of buildings) {
      const colour = host.colourOf(building);
      if (!colour) continue;
      colours.set(building.id, colour);
      let sum = sums.get(building.district);
      if (!sum) sums.set(building.district, (sum = { r: 0, g: 0, b: 0, n: 0 }));
      sum.r += colour.r;
      sum.g += colour.g;
      sum.b += colour.b;
      sum.n += 1;
    }
    for (const district of manifest.districts || []) {
      const sum = sums.get(district.id);
      const fill = sum
        ? `rgba(${Math.round((sum.r / sum.n) * 255)},${Math.round((sum.g / sum.n) * 255)},${Math.round((sum.b / sum.n) * 255)},0.38)`
        : 'rgba(80,90,110,0.25)';
      rect(district.rect, fill);
    }

    // Buildings, where they are big enough to be more than noise. The rectangle
    // comes from `buildingRect`, so it is the accessor's own centre less half
    // its own extents -- the same point the ring, the pin and the dot use.
    const matches = host.matches();
    for (const building of buildings) {
      const rect = this.buildingRect(building.id);
      if (!rect) continue;
      const w = rect.width * t.scale;
      const d = rect.depth * t.scale;
      if (w < 0.6 && d < 0.6) continue;
      const colour = colours.get(building.id);
      if (!colour) continue;
      const dim = matches && !matches.has(building.id);
      const [x, z] = this.toCanvas(rect.x, rect.z, t);
      ctx.fillStyle = dim ? 'rgba(60,64,72,0.7)' : `#${colour.getHexString()}`;
      ctx.fillRect(x, z, Math.max(w, 0.8), Math.max(d, 0.8));
    }

    // Filter matches: bright dots, so a handful of hits in a large city can
    // still be found. Non-resident matches sit at their district's centre.
    if (matches && matches.size) {
      ctx.fillStyle = MAP_STYLE.match;
      const radius = Math.max(1.4, 1.6 * ratio);
      let drawn = 0;
      for (const id of matches) {
        const point = host.positionOf(id);
        if (!point) continue;
        const [x, z] = this.toCanvas(point.x, point.z, t);
        ctx.beginPath();
        ctx.arc(x, z, point.approximate ? radius * 0.8 : radius, 0, Math.PI * 2);
        ctx.fill();
        if (++drawn > 5000) break;
      }
    }

    // Folder grades, where the plate is big enough to carry a letter, in the
    // colours the stylesheet paints the grade badges with.
    if (host.gradesShown && host.gradesShown()) {
      const GRADE = this._gradeColours();
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      for (const district of manifest.districts || []) {
        if (!district.grade) continue;
        const fill = GRADE[district.grade];
        if (!fill) continue;
        const [x, z, w, h] = district.rect;
        const size = Math.min(w, h) * t.scale;
        if (size < 16 * ratio) continue;
        const [cx, cz] = this.toCanvas(x + w / 2, z + h / 2, t);
        const font = Math.min(18 * ratio, size * 0.45);
        ctx.font = `700 ${font}px system-ui, sans-serif`;
        ctx.lineWidth = 3 * ratio;
        // The outline is the panel's own colour, held back, so the letter reads
        // over a bright plate without a second hex to keep in step.
        ctx.globalAlpha = MAP_STYLE.gradeOutlineAlpha;
        ctx.strokeStyle = this._panelColour();
        ctx.strokeText(district.grade, cx, cz);
        ctx.globalAlpha = 1;
        ctx.fillStyle = fill;
        ctx.fillText(district.grade, cx, cz);
      }
    }

    // The reader's notes, as pins.
    const noted = host.notedIds();
    if (noted && noted.size) {
      for (const id of noted) {
        const point = host.positionOf(id);
        if (!point) continue;
        const [x, z] = this.toCanvas(point.x, point.z, t);
        this._pin(ctx, x, z, MAP_STYLE.note, ratio);
      }
    }

    // The selection: a ring around a building, an outline around a folder. The
    // ring is the building's centre and its rectangle is drawn from that same
    // centre, so the two can never be a half-footprint apart.
    const selection = host.selection();
    if (selection) {
      ctx.strokeStyle = MAP_STYLE.selection;
      ctx.lineWidth = 1.6 * ratio;
      if (selection.kind === 'building' && selection.building) {
        const rect = this.buildingRect(selection.building.id);
        if (rect) {
          const [x, z] = this.toCanvas(rect.cx, rect.cz, t);
          ctx.beginPath();
          ctx.arc(x, z, 5 * ratio, 0, Math.PI * 2);
          ctx.stroke();
        }
      } else {
        const target = selection.district || selection.region;
        if (target && target.rect) {
          const [x, z] = this.toCanvas(target.rect[0], target.rect[1], t);
          ctx.strokeRect(x, z, target.rect[2] * t.scale, target.rect[3] * t.scale);
        }
      }
    }
  }

  _drawFlows(ctx, t) {
    const flows = this.host.flows ? this.host.flows() : [];
    if (!flows.length) return;
    const ratio = t.ratio;
    const heaviest = Math.max(1, ...flows.map((f) => f.weight));
    for (const flow of flows) {
      const [ax, az] = this.toCanvas(flow.from.x, flow.from.z, t);
      const [bx, bz] = this.toCanvas(flow.to.x, flow.to.z, t);
      // The bend and the normal come from `flowGeometry`, shared with the 3D
      // plan view's arrows: the two renderers now say the same thing about
      // which way round a folder-to-folder relationship curves.
      const g = flowGeometry({ x: ax, z: az }, { x: bx, z: bz });
      if (g.length < 4) continue;
      const mx = (ax + bx) / 2 + g.nx * g.bend;
      const mz = (az + bz) / 2 + g.nz * g.bend;
      ctx.strokeStyle = flow.violates ? LINK_CSS.violation : LINK_CSS.out;
      ctx.fillStyle = ctx.strokeStyle;
      ctx.lineWidth = (0.8 + 2 * Math.sqrt(flow.weight / heaviest)) * ratio;
      ctx.beginPath();
      ctx.moveTo(ax, az);
      ctx.quadraticCurveTo(mx, mz, bx, bz);
      ctx.stroke();
      // The head sits on the curve's end tangent, which for a quadratic is
      // exactly `end - control`: the same tangent the 3D cone is aligned to.
      const angle = Math.atan2(bz - mz, bx - mx);
      const head = MAP_STYLE.flow.arrowSize * ratio;
      const [tip, left, right] = arrowHeadPoints(bx, bz, angle, head);
      ctx.beginPath();
      ctx.moveTo(tip[0], tip[1]);
      ctx.lineTo(left[0], left[1]);
      ctx.lineTo(right[0], right[1]);
      ctx.closePath();
      ctx.fill();
    }
  }

  _pin(ctx, x, z, colour, ratio) {
    const r = 2.6 * ratio;
    ctx.fillStyle = colour;
    ctx.beginPath();
    ctx.moveTo(x, z);
    ctx.lineTo(x - r, z - r * 1.8);
    ctx.arc(x, z - r * 2.2, r, Math.PI * 0.8, Math.PI * 0.2);
    ctx.closePath();
    ctx.fill();
  }

  _drawCamera(ctx, t) {
    const host = this.host;
    const mode = host.mode();
    if (mode === 'interior') return;
    const ratio = t.ratio;
    // The camera mark's blue is the downtown accent, read out of `city.js` by
    // the shared table rather than typed here a third time.
    ctx.strokeStyle = MAP_STYLE.camera;
    ctx.fillStyle = MAP_STYLE.cameraFill;
    ctx.lineWidth = 1.4 * ratio;
    if (mode === 'top') {
      const [x, z, w, h] = host.visibleRect();
      const [cx, cz] = this.toCanvas(x, z, t);
      ctx.fillRect(cx, cz, w * t.scale, h * t.scale);
      ctx.strokeRect(cx, cz, w * t.scale, h * t.scale);
      return;
    }
    const camera = host.camera;
    const forward = new host.THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion);
    const heading = Math.atan2(forward.x, forward.z);
    let [px, pz] = this.toCanvas(camera.position.x, camera.position.z, t);
    // Off the map (the opening camera stands well outside the city): pin the
    // marker to the edge, still pointing the way the camera looks.
    const inset = 7 * ratio;
    const offMap = px < inset || pz < inset || px > t.width - inset || pz > t.height - inset;
    if (offMap) {
      px = Math.max(inset, Math.min(t.width - inset, px));
      pz = Math.max(inset, Math.min(t.height - inset, pz));
    }
    // The cone's length is how far the eye reaches on the ground, capped to
    // stay readable: looking down it is short, looking level it is long.
    const reach = Math.min(40 * ratio, Math.max(14 * ratio, (1 - Math.abs(forward.y)) * 40 * ratio));
    const half = ((camera.fov || 60) * Math.PI) / 360 * (camera.aspect || 1);
    ctx.beginPath();
    ctx.moveTo(px, pz);
    ctx.lineTo(px + Math.sin(heading - half) * reach, pz + Math.cos(heading - half) * reach);
    ctx.lineTo(px + Math.sin(heading + half) * reach, pz + Math.cos(heading + half) * reach);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = MAP_STYLE.camera;
    ctx.beginPath();
    ctx.arc(px, pz, 3 * ratio, 0, Math.PI * 2);
    ctx.fill();
  }
}
