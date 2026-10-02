/**
 * Loading city data and resolving the string table.
 *
 * The viewer never parses source and never sees a path until it resolves an
 * integer index through `strings.bin`. That indirection is what lets the same
 * geometry render with real labels or, when the city was built with --encrypt,
 * with nothing but ciphertext until a passphrase unlocks it.
 */

import { isEncryptedFrame } from './vault.js';

const STRING_MAGIC = 'ZIONSTR1';

// The absolute ceiling on a declared string count, in force on top of the
// payload-derived bound in `decodeStrings`. The number is measured, not guessed:
// this repository interns 34.3 strings per file (4560 strings for 133 buildings,
// 49.6 bytes per record) and a synthetic sweep from 150 to 1200 files measures
// 3.00 strings per added file. One million tracked files is the largest
// repository worth refusing to draw, so that is 34.3 million strings at this
// repository's own density and 3.0 million at the synthetic one; 50 million
// clears both. The 2 million this replaced refused a repository of about 58000
// files at this repository's density -- a loud, safe failure, but an ordinary
// large repository is not a corrupt one. It remains a bound and not a data
// limit: the smallest payload it admits is the 4-byte-record floor of 200 MB,
// and what it stops is a four-billion-slot `new Array` and a
// four-billion-step walk. tests/test_architecture.py::StringCountGuardTests pins
// both this boundary and the 34.3-million product it is derived from.
const MAX_STRINGS = 50000000;

/**
 * The single-file build inlines every payload as base64, because a
 * `file://` document has no origin and therefore cannot fetch anything.
 */
function embeddedBuffer(rel) {
  const payload = globalThis.__ZION_PAYLOAD__;
  if (!payload) return null;
  const key = rel.replace(/^\.\//, '');
  if (!(key in payload)) return null;
  const binary = atob(payload[key]);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes.buffer;
}

async function getJSON(base, rel) {
  const buffer = embeddedBuffer(rel);
  if (buffer) return JSON.parse(new TextDecoder().decode(buffer));
  const url = `${base}/${rel}`;
  const response = await fetch(url, { cache: 'no-cache' });
  if (!response.ok) throw new Error(`${response.status} ${response.statusText} for ${url}`);
  return response.json();
}

async function getBuffer(base, rel) {
  const buffer = embeddedBuffer(rel);
  if (buffer) return buffer;
  const url = `${base}/${rel}`;
  const response = await fetch(url, { cache: 'no-cache' });
  if (!response.ok) throw new Error(`${response.status} ${response.statusText} for ${url}`);
  return response.arrayBuffer();
}

/**
 * Decode the plain string table container: magic, count, then length-prefixed
 * UTF-8. `label` names the file in an error, because the same container is read
 * for `strings.bin` and for the always-plaintext `ext.bin`.
 */
export function decodeStrings(buffer, label = 'strings.bin') {
  const bytes = new Uint8Array(buffer);
  if (bytes.byteLength < 12) {
    throw new Error(
      `${label} is ${bytes.byteLength} bytes, too short to be a string table: it needs ` +
        'an 8-byte magic and a 4-byte count.'
    );
  }
  const magic = new TextDecoder().decode(bytes.subarray(0, 8));
  if (magic !== STRING_MAGIC) {
    throw new Error(
      `string table is not plaintext (found "${magic}"). This city was built with --encrypt; ` +
        'unlock it with the passphrase to read real names.'
    );
  }
  const view = new DataView(buffer);
  const count = view.getUint32(8, true);
  // Four untrusted bytes decide how big an array to allocate and how many times
  // to walk it, so they are checked against what the file can actually hold
  // before either happens. A record is a 4-byte little-endian length prefix
  // plus zero or more payload bytes: an empty string is a legal record, and
  // this repository's own strings.bin holds one (index 628 in the build
  // IMP-062 was verified against; the index moves with the tree). The smallest
  // record is therefore 4 bytes, which caps the count at
  // floor((bytes - 12) / 4) -- the divisor is 4 and not 5, so the bound is
  // exact rather than loose and this very table attains it. MAX_STRINGS is the
  // absolute ceiling above it. `Number.isInteger` and `count < 0` cannot fire on
  // a value out of `getUint32` -- they make the guard total for any caller, and
  // cost nothing. A count that fails is a truncated or corrupt file, so it is
  // refused here by name, rather than stalling the tab on a four-billion-step
  // loop or dying in `getUint32` with a bare RangeError.
  const capacity = Math.floor((bytes.byteLength - 12) / 4);
  if (!Number.isInteger(count) || count < 0 || count > MAX_STRINGS || count > capacity) {
    throw new Error(
      `${label} declares ${count} strings, but its ${bytes.byteLength} bytes hold at most ` +
        `${capacity} (ceiling ${MAX_STRINGS}). The file is truncated or corrupt.`
    );
  }
  const decoder = new TextDecoder();
  const strings = new Array(count);
  let offset = 12;
  for (let i = 0; i < count; i++) {
    if (offset + 4 > bytes.byteLength) {
      throw new Error(
        `${label} ends inside string ${i}: its length prefix starts at byte ${offset} of ` +
          `${bytes.byteLength}.`
      );
    }
    const length = view.getUint32(offset, true);
    offset += 4;
    if (offset + length > bytes.byteLength) {
      throw new Error(
        `${label} string ${i} claims ${length} bytes at offset ${offset}, past the end of ` +
          `the ${bytes.byteLength}-byte file.`
      );
    }
    strings[i] = decoder.decode(bytes.subarray(offset, offset + length));
    offset += length;
  }
  return strings;
}

export class CitySource {
  constructor(base = '.') {
    this.base = base.replace(/\/$/, '');
    this.manifest = null;
    this.strings = null;
    this.districts = [];
    this.buildings = [];
    this.vault = null;
    this.locked = false;
    this._chunks = new Map();
    this._addresses = new Map();
  }

  /** Resolve a string index. Returns '' while the city is still locked. */
  s(index) {
    if (index === null || index === undefined || index < 0) return '';
    if (!this.strings || index >= this.strings.length) return '';
    return this.strings[index] ?? '';
  }

  /** A building's label: its real name, or a procedural address when locked. */
  label(building) {
    if (!this.locked) return this.s(building.name);
    return this._addresses.get(building.id) || `${building.archetype} ${building.id}`;
  }

  districtLabel(district) {
    if (!this.locked) return this.districtName(district);
    return `District ${district.id}`;
  }

  /** A nested-folder region's label; boroughs are numbered while locked. */
  regionLabel(region) {
    if (!this.locked) return this.s(region.name) || `Region ${region.id}`;
    return `Borough ${region.id}`;
  }

  async assignLockedAddresses(buildings) {
    if (!this.locked || !this.vault) return;
    for (const building of buildings) {
      if (this._addresses.has(building.id)) continue;
      this._addresses.set(building.id, await this.vault.addressFor(building.id));
    }
  }

  async load(progress = () => {}) {
    progress('reading manifest');
    this.manifest = await getJSON(this.base, 'city.json');
    this.districts = this.manifest.districts || [];
    return this.manifest;
  }

  /** Co-change pairs, `[[buildingIdA, buildingIdB, count], ...]`. Geometry, not
   *  text, so it is fetched the same whether the city is locked or not -- only
   *  present at all when the manifest's `bridges` pointer is set. */
  async bridges() {
    if (this._bridges) return this._bridges;
    if (!this.manifest || !this.manifest.bridges) return [];
    this._bridges = await getJSON(this.base, this.manifest.bridges);
    return this._bridges;
  }

  /** Import edges, `[[fromId, toId, violates], ...]`; ids only, so locked or not. */
  async imports() {
    if (this._imports) return this._imports;
    if (!this.manifest || !this.manifest.imports) return [];
    this._imports = await getJSON(this.base, this.manifest.imports);
    return this._imports;
  }

  /**
   * The whole-repo facet index: one row per building, columns named by
   * `manifest.indexColumns`. Loaded once, up front -- unlike district chunks,
   * which only cover the camera-resident working set (see stream.js) -- so a
   * filter can answer "how many .py files?" without walking every chunk.
   */
  async index() {
    if (this._index) return this._index;
    if (!this.manifest || !this.manifest.index) return [];
    this._index = await getJSON(this.base, this.manifest.index);
    return this._index;
  }

  /** The always-plaintext extension table: `ext:py` must work even locked. */
  async extTable() {
    if (this._extTable) return this._extTable;
    if (!this.manifest || !this.manifest.extTable) return [];
    const buffer = await getBuffer(this.base, this.manifest.extTable);
    this._extTable = decodeStrings(buffer, 'ext.bin');
    return this._extTable;
  }

  async loadStrings() {
    const buffer = await getBuffer(this.base, 'strings.bin');
    if (this.manifest && this.manifest.meta && this.manifest.meta.encrypted) {
      // Leave the labels unread until a passphrase arrives; the geometry in the
      // chunks is plaintext and does not depend on this.
      this.locked = true;
      this.strings = null;
      this._rawStrings = buffer;
      return null;
    }
    this.strings = decodeStrings(buffer);
    this.locked = false;
    return this.strings;
  }

  /** Decrypt and install the real string table after a successful unlock. */
  async unlockStrings() {
    if (!this.vault || !this._rawStrings) throw new Error('nothing to unlock');
    const plain = await this.vault.decryptFrame(this._rawStrings, 'strings.bin');
    this.strings = decodeStrings(plain);
    this.locked = false;
    return this.strings;
  }

  /**
   * Fetch one district chunk. The memo holds the promise, not the parsed
   * chunk, so two callers that want the same district at the same moment
   * share one request; a failure is not memoised.
   */
  async chunk(districtId) {
    const held = this._chunks.get(districtId);
    if (held) return held;
    const district = this.districts.find((d) => d.id === districtId);
    if (!district) return null;
    const pending = getJSON(this.base, district.chunk);
    this._chunks.set(districtId, pending);
    try {
      const chunk = await pending;
      this._chunks.set(districtId, chunk);
      return chunk;
    } catch (error) {
      this._chunks.delete(districtId);
      throw error;
    }
  }

  /**
   * Forget one district chunk. The streamer calls this as a district leaves
   * the camera-resident working set: holding every chunk for the life of the
   * page is what made a streaming city a loaded one.
   */
  release(districtId) {
    this._chunks.delete(districtId);
  }

  /** Districts whose chunk is currently held. */
  chunked() {
    return [...this._chunks.keys()];
  }

  districtName(district) {
    const key = this.s(district.key);
    return key === '(root)' ? 'root files' : key;
  }

  /** Every building in a district, with its district attached. */
  async buildingsFor(districtId) {
    const chunk = await this.chunk(districtId);
    if (!chunk) return [];
    return (chunk.buildings || []).map((b) => ({ ...b, districtId }));
  }

  async loadAll(progress = () => {}) {
    await this.load(progress);
    progress('unlocking labels');
    await this.loadStrings();
    const out = [];
    for (const district of this.districts) {
      out.push(...(await this.buildingsFor(district.id)));
    }
    this.buildings = out;
    progress('placing buildings');
    return out;
  }

  async detail(building) {
    const buffer = await getBuffer(this.base, building.detail);
    if (!isEncryptedFrame(buffer)) return JSON.parse(new TextDecoder().decode(buffer));
    if (!this.vault || this.vault.locked) throw new Error('city is locked');
    const plain = await this.vault.decryptFrame(buffer, building.detail);
    return JSON.parse(new TextDecoder().decode(plain));
  }

  async source(building) {
    if (!building.source) return '';
    const buffer = await getBuffer(this.base, building.source);
    if (!isEncryptedFrame(buffer)) return new TextDecoder().decode(buffer);
    if (!this.vault || this.vault.locked) throw new Error('city is locked');
    const plain = await this.vault.decryptFrame(buffer, building.source);
    return new TextDecoder().decode(plain);
  }
}
