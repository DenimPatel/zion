/**
 * Interiors: walking the floors of a building and reading its source.
 *
 * Floor detail is fetched on entry and destroyed on exit; at most two interiors
 * are cached. Nothing about interiors is precomputed, which is what keeps a
 * 50,000-file city from carrying 50,000 rooms.
 *
 * A floor's text comes from byte offsets into `f/<id>.src`, so what is rendered
 * is exactly what the parser measured -- no re-parsing, no JSON escaping.
 */

const CACHE_LIMIT = 2;

/** A floor plate's tint: what kind of definition it is, orange when branch-heavy. */
function plateColour(floor) {
  if (!floor) return 0x46516a;
  if ((floor.complexity || 0) >= 15) return 0xff8a2e;
  return {
    class: 0x8a6ad6,
    function: 0x4d86c9,
    method: 0x3aa6a0,
    heading: 0x7c8a7a,
    section: 0x7c8a7a,
    cell: 0x3aa6a0,
  }[floor.kind] || 0x46516a;
}

/**
 * Draw text onto a canvas sized to the wall it will cover.
 *
 * `columns` is chosen from the canvas width so the text is not stretched, and
 * long lines are wrapped rather than clipped.
 */
function makeTextTexture(THREE, text, options = {}) {
  const {
    width = 2048,
    height = 512,
    font = '17px ui-monospace, SFMono-Regular, Menlo, monospace',
    colour = '#dbe4f4',
    background = '#080b12',
    lineHeight = 22,
    padding = 22,
    columns = Math.floor((width - padding * 2) / 9.6),
  } = options;

  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = background;
  ctx.fillRect(0, 0, width, height);
  ctx.font = font;
  ctx.textBaseline = 'top';

  const lines = [];
  for (const raw of text.split('\n')) {
    const expanded = raw.replace(/\t/g, '    ');
    if (expanded.length <= columns) {
      lines.push(expanded);
    } else {
      for (let i = 0; i < expanded.length; i += columns) {
        lines.push(expanded.slice(i, i + columns));
      }
    }
  }

  const rows = Math.max(1, Math.floor((height - padding * 2) / lineHeight));
  const shown = lines.slice(0, rows - (lines.length > rows ? 1 : 0));

  shown.forEach((line, index) => {
    // Comments and docstrings read dimmer, so the code shape shows through.
    const trimmed = line.trimStart();
    if (trimmed.startsWith('//') || trimmed.startsWith('#') || trimmed.startsWith('*')) {
      ctx.fillStyle = '#7f8ea8';
    } else {
      ctx.fillStyle = colour;
    }
    ctx.fillText(line, padding, padding + index * lineHeight);
  });

  if (lines.length > rows) {
    ctx.fillStyle = '#ffb347';
    ctx.fillText(
      `\u2026 ${lines.length - rows} more lines`,
      padding,
      padding + (rows - 1) * lineHeight
    );
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.anisotropy = 4;
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

/**
 * How many characters of a file the cut takes, and the shortest first.
 *
 * The four caps below used to be a chain of literal numbers -- 14 plates, 18
 * floors, 12000 characters -- with no order between them, so lowering one could
 * change what the other two did and nothing said which bound bit. One named
 * limit per bound, in the order they are applied, with the honest consequence
 * of each written down beside it (Z-286).
 */
export const ROOM_LIMITS = {
  /** Source characters laid out as walls. The consequence is stated on the wall. */
  source: 12000,
  /** Floor plates in the corner model. Each is one rectangle. */
  floors: 18,
  /** Floors named on the metadata wall. Over this the list is cut and says so. */
  plates: 14,
};

/**
 * What the interior did not build, as a sentence a reader can check.
 *
 * A room that quietly dropped half a file's characters was a room that looked
 * like the whole file, which is the failure mode this is for: you cannot tell a
 * faithful interior from a truncated one by looking at it. So the cut is not
 * silent. The bound that bit is named, the number it was cut to and the number
 * it was cut from are both in the sentence, and the sentence is on the wall as
 * its own plate -- not a line on the metadata wall, which is the one place a
 * reader is already looking at something else.
 *
 * `null` when nothing was cut, which is the common case, and `null` prints no
 * plate: an empty disclosure is noise.
 */
export function cutReport(counts) {
  const parts = [];
  if (counts.sourceWanted > counts.source) {
    parts.push(`source stops at ${counts.source} of ${counts.sourceWanted} characters`);
  }
  if (counts.platesWanted > ROOM_LIMITS.plates) {
    parts.push(`${ROOM_LIMITS.plates} of ${counts.platesWanted} floors in the corner model`);
  }
  if (counts.namesWanted > ROOM_LIMITS.floors) {
    parts.push(`${ROOM_LIMITS.floors} of ${counts.namesWanted} floors named`);
  }
  if (counts.floorsWanted > counts.floors) {
    parts.push(`${counts.floors} storeys of ${counts.floorsWanted}`);
  }
  // Which sizing clamp bound, when one did. A room whose ceiling is the clamp
  // rather than the building's own storey height is not a scaled room, and the
  // sentence has to say which of the two it is.
  const bound = [];
  if (counts.clamped) {
    if (counts.clamped.half) bound.push('plan widened to the walkable minimum');
    if (counts.clamped.deep) bound.push('room deepened to the walkable minimum');
    if (counts.clamped.storey) {
      bound.push(`ceiling at the storey clamp, not ${counts.rawStoreyHeight.toFixed(1)} m`);
    }
  }
  if (bound.length) parts.push(bound.join('; '));
  return parts.length ? parts.join('  ·  ') : null;
}

export class Interior {
  constructor(THREE, source, renderer) {
    this.THREE = THREE;
    this.source = source;
    this.renderer = renderer;
    this.scene = null;
    this.camera = null;
    this.building = null;
    this.floorIndex = 0;
    this.floors = [];
    this.sourceText = '';
    this.cache = new Map();
    this.walk = null;
    // Replaced per building by `_sizeRoom` -- the room is the building's own
    // footprint and storey height (Z-286). These are the clamp values, kept so
    // `this.room` is a real object before the first room is built and so a
    // reader of the class can see what the floor of it is.
    this.room = { width: 14, depth: 20, height: 3.2, floors: 2 };
    // The four bounds and what they cost on the last build. `null` when nothing
    // was cut, which is the honest answer for a small file.
    this.notBuilt = null;
    this.cut = null;
  }

  get active() {
    return this.scene !== null;
  }

  async enter(building, walkCamera) {
    const detail = await this.source.detail(building);
    const blob = building.source ? await this.source.source(building) : '';
    this.building = building;
    this.floors = detail.floors || [];
    this.sourceText = blob;
    this.floorIndex = 0;
    this.walk = walkCamera;
    // Sized FIRST, so `_buildRoom` can hang the disclosure plate on a wall it is
    // about to build, and so `this.notBuilt` describes the room being built
    // rather than the previous one. Getting this order wrong is exactly how the
    // tallest file's room ended up carrying the shortest file's disclosure.
    const [bx, bz, bw, bh] = this.source.manifest.bounds;
    this._sizeRoom(building, Math.max(bw, bh) || 1000);
    this.notBuilt = cutReport(this.cut);
    this.room.fromBuilding = {
      width: building.width,
      depth: building.depth,
      height: building.height,
      floors: building.floors,
    };
    this._buildRoom(building);
    this.cache.set(building.id, { detail, blob });
    while (this.cache.size > CACHE_LIMIT) {
      const oldest = this.cache.keys().next().value;
      this.cache.delete(oldest);
    }
    return detail;
  }

  /**
   * Size the room from the BUILDING (Z-286).
   *
   * One fixed room -- 34 x 26 x 6.4 m -- was drawn whatever the file, so a
   * nine-storey 190 m tower and a single-storey warehouse got the same shed and
   * the interior of a tower showed a room one storey tall with a third of its
   * walls blank. The room is now the building's own footprint, its own storey
   * height, and as many storeys as the building has up to the limit.
   *
   * The clamps are the honest ones and they are SCALED, not fixed: a room has
   * to be big enough to walk into, and "big enough" is a function of the city,
   * not the number 14. `minHalf`/`minDeep`/`minStorey` are therefore fractions
   * of the city's own span, so a 3,200 m city does not get a room the size of a
   * suburban terrace and every building above the floor scales with its own
   * dimensions.
   *
   * `span` is the city's, which the room has to know about; `this.building`
   * carries the record the disclosure is written from.
   */
  _sizeRoom(building, span) {
    const storeys = Math.max(2, building.floors || 2);
    const minHalf = Math.max(6, span * 0.02);
    const minDeep = Math.max(9, span * 0.03);
    // A storey is 3.2 m to 6 m. Below 3.2 there is no room; above 6 there is no
    // storey, and a layout that says so has drawn a monolith, not a building.
    const minStorey = 3.2;
    const maxStorey = 6;
    this.storeyCount = Math.min(ROOM_LIMITS.floors, storeys);
    this.roomWidth = Math.max(minHalf, (building.width || 8) * 0.9);
    this.roomDepth = Math.max(minDeep, (building.depth || 8) * 0.9);
    // The storey height the BUILDING is drawn at, so the room and the massing
    // outside it are in the same metres -- bounded, and the bound recorded.
    const raw = (building.height || 12) / Math.max(1, storeys);
    this.storeyHeight = Math.min(maxStorey, Math.max(minStorey, raw));
    this.roomHeight = this.storeyHeight;
    // The counts behind the disclosure: what each bound was asked for, what it
    // was given, and which of the sizing clamps bound. A room that hit every
    // clamp is a room that is the clamp, not the building, and it says so.
    this.cut = {
      source: Math.min(ROOM_LIMITS.source, this.sourceText.length),
      sourceWanted: this.sourceText.length,
      platesWanted: this.floors.length,
      namesWanted: this.floors.length,
      floorsWanted: storeys,
      floors: this.storeyCount,
      rawStoreyHeight: raw,
      clamped: {
        half: (building.width || 8) * 0.9 < minHalf,
        deep: (building.depth || 8) * 0.9 < minDeep,
        storey: raw < minStorey || raw > maxStorey,
      },
    };
  }

  _buildRoom(building) {
    const THREE = this.THREE;
    // The sized values, published onto `this.room` before anything is built, so
    // every mesh AND `_placeCamera` read the same numbers. Reading `this.room`
    // before it was assigned is how every wall in the room ended up a
    // NaN-sized plane, and how the camera ended up in the previous building.
    const width = this.roomWidth;
    const depth = this.roomDepth;
    const height = this.roomHeight;
    this.room.width = width;
    this.room.depth = depth;
    this.room.height = height;
    this.room.floors = this.storeyCount;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x05070c);
    scene.add(new THREE.AmbientLight(0xffffff, 0.9));

    const lamp = new THREE.PointLight(0xfff2dc, 55, 60, 2);
    lamp.position.set(0, height - 0.8, 2);
    scene.add(lamp);
    const fill = new THREE.DirectionalLight(0xbcd4ff, 0.35);
    fill.position.set(-6, 8, 6);
    scene.add(fill);

    // Floor with a faint grid, so walking has a sense of speed.
    const floorCanvas = document.createElement('canvas');
    floorCanvas.width = floorCanvas.height = 128;
    const fctx = floorCanvas.getContext('2d');
    fctx.fillStyle = '#20242e';
    fctx.fillRect(0, 0, 128, 128);
    fctx.strokeStyle = 'rgba(148,163,184,0.18)';
    for (let i = 0; i <= 128; i += 32) {
      fctx.beginPath();
      fctx.moveTo(i, 0);
      fctx.lineTo(i, 128);
      fctx.stroke();
      fctx.beginPath();
      fctx.moveTo(0, i);
      fctx.lineTo(128, i);
      fctx.stroke();
    }
    const floorTexture = new THREE.CanvasTexture(floorCanvas);
    floorTexture.wrapS = floorTexture.wrapT = THREE.RepeatWrapping;
    floorTexture.repeat.set(width / 4, depth / 4);

    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(width, depth),
      new THREE.MeshStandardMaterial({ map: floorTexture, roughness: 0.95 })
    );
    floor.rotation.x = -Math.PI / 2;
    scene.add(floor);

    const ceiling = new THREE.Mesh(
      new THREE.PlaneGeometry(width, depth),
      new THREE.MeshStandardMaterial({ color: 0x0d1017, roughness: 1 })
    );
    ceiling.rotation.x = Math.PI / 2;
    ceiling.position.y = height;
    scene.add(ceiling);

    // Back wall: the source for the current floor.
    this.codeWall = new THREE.Mesh(
      new THREE.PlaneGeometry(width, height),
      new THREE.MeshBasicMaterial({ map: makeTextTexture(THREE, this._floorText(), { height: 400 }) })
    );
    this.codeWall.position.set(0, height / 2, -depth / 2 + 0.02);
    scene.add(this.codeWall);

    // Left wall: the building's metrics and floor list.
    this.metaWall = new THREE.Mesh(
      new THREE.PlaneGeometry(depth, height),
      new THREE.MeshBasicMaterial({
        map: makeTextTexture(THREE, this._metaText(building), {
          width: 1536,
          height: 384,
          colour: '#a9bad4',
        }),
      })
    );
    this.metaWall.rotation.y = Math.PI / 2;
    this.metaWall.position.set(-width / 2 + 0.02, height / 2, 0);
    scene.add(this.metaWall);

    // Right wall: a quiet accent so the room reads as enclosed.
    const right = new THREE.Mesh(
      new THREE.PlaneGeometry(depth, height),
      new THREE.MeshStandardMaterial({ color: 0x1b2130, roughness: 1 })
    );
    right.rotation.y = -Math.PI / 2;
    right.position.set(width / 2 - 0.02, height / 2, 0);
    scene.add(right);

    const back = new THREE.Mesh(
      new THREE.PlaneGeometry(width, height),
      new THREE.MeshStandardMaterial({ color: 0x141a26, roughness: 1 })
    );
    back.position.set(0, height / 2, depth / 2 - 0.02);
    back.rotation.y = Math.PI;
    scene.add(back);

    // A small floor stack in the far corner: a model of the building, not a rug
    // across the room. The highlighted plate is the floor you are standing on.
    // Floors that mean something (S9): each plate is tinted by what the floor
    // is -- class, function, method, heading, cell -- turns orange when that
    // definition is branch-heavy, and is as wide as its share of the lines, so
    // the model says which floors carry the building before any is read.
    this.plates = [];
    const plateCount = Math.max(1, Math.min(this.floors.length, ROOM_LIMITS.plates));
    const maxLoc = Math.max(1, ...this.floors.slice(0, plateCount).map((f) => f.loc || 0));
    for (let i = 0; i < plateCount; i++) {
      const floor = this.floors[i];
      const share = floor ? 0.35 + 0.65 * Math.sqrt((floor.loc || 0) / maxLoc) : 1;
      const plate = new THREE.Mesh(
        new THREE.BoxGeometry(5.4 * share, 0.16, 3.6),
        new THREE.MeshStandardMaterial({
          color: i === this.floorIndex ? 0xffb347 : plateColour(floor),
          emissive: i === this.floorIndex ? 0xffb347 : 0x000000,
          emissiveIntensity: i === this.floorIndex ? 0.35 : 0,
          transparent: true,
          opacity: i === this.floorIndex ? 1 : 0.7,
        })
      );
      plate.position.set(-width / 2 + 6.5, 1.0 + i * 0.42, -depth / 2 + 4.5);
      scene.add(plate);
      this.plates.push(plate);
    }

    // ---- What this room did not build, as a plate on the wall (Z-286).
    //
    // Its own plate, and not a line on the metadata wall, because the metadata
    // wall is the one place the reader is looking at something else. Amber, the
    // same amber as the floor you are standing on, so it is unmistakably part of
    // the room's own reading rather than part of its furniture.
    if (this.notBuilt) {
      this.cutWall = new THREE.Mesh(
        new THREE.PlaneGeometry(depth * 0.62, 1.5),
        new THREE.MeshBasicMaterial({
          map: makeTextTexture(THREE, `this room does not show everything\n${this.notBuilt}`, {
            width: 1024,
            height: 220,
            colour: '#ffb347',
          }),
          transparent: true,
        })
      );
      this.cutWall.rotation.y = -Math.PI / 2;
      this.cutWall.position.set(width / 2 - 0.04, Math.min(height - 1.2, 2.4), 0);
      scene.add(this.cutWall);
    }

    this.scene = scene;
    this.camera = new THREE.PerspectiveCamera(68, 16 / 9, 0.1, 300);
    this._placeCamera();
  }

  _floorText() {
    const floor = this.floors[this.floorIndex];
    if (!floor) {
      return this.sourceText.slice(0, ROOM_LIMITS.source) || 'No source available for this building.';
    }
    const slice = this.sourceText.slice(floor.srcOffset, floor.srcOffset + floor.srcLength);
    const header = [
      `${this.source.s(this.building?.path || '')}`,
      `floor ${this.floorIndex + 1} / ${this.floors.length}   ${this.source.s(floor.name)}   (${floor.kind}` +
        `${floor.loc ? `, ${floor.loc} lines` : ''}${floor.complexity ? `, ${floor.complexity} decision points` : ''})`,
      floor.doc >= 0 ? `${this.source.s(floor.doc)}` : '',
      '\u2500'.repeat(96),
    ]
      .filter((line) => line !== '')
      .join('\n');
    return `${header}\n${slice || '(no source slice recorded for this floor)'}`;
  }

  _metaText(building) {
    const source = this.source;
    const flags = source.manifest.flags || {};
    const lines = [
      source.s(building.path),
      '',
      `form        ${building.archetype}`,
      `language    ${source.s(building.language)}`,
      `height      ${building.rows !== null && building.rows !== undefined ? `${building.rows.toLocaleString()} data rows` : `${building.loc.toLocaleString()} logical lines`}`,
      `floors      ${building.floors}`,
      `documented  ${Math.round((building.docRatio || 0) * 100)}%`,
      `bytes       ${building.bytes.toLocaleString()}`,
      `commits     ${building.commits}`,
    ];
    if (flags.authorship && building.author >= 0) {
      lines.push(`author      ${source.s(building.author)}`);
    }
    if (building.parseConfidence !== 'high') {
      lines.push('', `parsed with ${building.parseConfidence} confidence`);
    }
    lines.push('', 'floors      plates: purple class · blue function · teal method · grey heading · orange 15+ branches');
    this.floors.slice(0, ROOM_LIMITS.floors).forEach((floor, index) => {
      const marker = index === this.floorIndex ? '>' : ' ';
      lines.push(`${marker} ${source.s(floor.name)}`);
    });
    if (this.floors.length > ROOM_LIMITS.floors) {
      lines.push(`  … ${this.floors.length - ROOM_LIMITS.floors} more`);
    }
    lines.push('', '[ ] change floor    E or Esc leave');
    return lines.join('\n');
  }

  nextFloor(delta) {
    if (!this.floors.length) return;
    this.floorIndex = Math.max(0, Math.min(this.floors.length - 1, this.floorIndex + delta));
    this._refreshTextures();
  }

  _refreshTextures() {
    const THREE = this.THREE;
    this.codeWall.material.map.dispose();
    this.codeWall.material.map = makeTextTexture(THREE, this._floorText(), { height: 400 });
    this.codeWall.material.needsUpdate = true;

    this.metaWall.material.map.dispose();
    this.metaWall.material.map = makeTextTexture(
      THREE,
      this._metaText(this.building),
      { width: 1536, height: 384, colour: '#a9bad4' }
    );
    this.metaWall.material.needsUpdate = true;

    this.plates.forEach((plate, index) => {
      const active = index === this.floorIndex;
      plate.material.color.set(active ? 0xffb347 : plateColour(this.floors[index]));
      plate.material.emissive.set(active ? 0xffb347 : 0x000000);
      plate.material.emissiveIntensity = active ? 0.35 : 0;
      plate.material.opacity = active ? 1 : 0.7;
    });
  }

  _placeCamera() {
    if (!this.camera) return;
    // Stand back from the code wall far enough that the WHOLE wall is in view
    // and no further -- a room sized from its building can be 27 m deep, and a
    // fixed 8.5 m put the camera in the middle of a room facing a wall two
    // rooms away. The distance is derived from the wall's own width, so the
    // framing is the same for every room and the wall always fills the view.
    const { width, depth, height } = this.room;
    const half = Math.tan((this.camera.fov * Math.PI) / 360) * (depth * 0.5 + 2);
    const back = Math.max(4, Math.min(depth / 2 - 1.5, (width / 2) / half + 1.2));
    const eye = Math.min(1.75, height * 0.3);
    this.camera.position.set(width * 0.06, eye, back);
    this.camera.lookAt(0, Math.min(height * 0.55, 2.2), -depth / 2);
  }

  movePlayer(dx, dz) {
    if (!this.camera) return;
    const halfW = this.room.width / 2 - 1.2;
    const halfD = this.room.depth / 2 - 1.2;
    this.camera.position.x = Math.max(-halfW, Math.min(halfW, this.camera.position.x + dx));
    this.camera.position.z = Math.max(-halfD, Math.min(halfD, this.camera.position.z + dz));
  }

  look(yaw, pitch) {
    if (!this.camera) return;
    const distance = 20;
    const target = new this.THREE.Vector3(
      this.camera.position.x - Math.sin(yaw) * Math.cos(pitch) * distance,
      this.camera.position.y + Math.sin(pitch) * distance,
      this.camera.position.z - Math.cos(yaw) * Math.cos(pitch) * distance
    );
    this.camera.lookAt(target);
  }

  resize(aspect) {
    if (this.camera) {
      this.camera.aspect = aspect;
      this.camera.updateProjectionMatrix();
    }
  }

  exit() {
    if (this.scene) {
      this.scene.traverse((node) => {
        if (node.geometry) node.geometry.dispose();
        if (node.material) {
          if (node.material.map) node.material.map.dispose();
          node.material.dispose();
        }
      });
    }
    this.scene = null;
    this.camera = null;
    this.building = null;
  }
}
