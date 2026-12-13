/**
 * Go to anything: Ctrl+K (or /) opens a search over every file and folder in
 * the repository -- not just the resident ones, because it reads `index.json`
 * -- and Enter flies there.
 *
 * Matching is a subsequence match scored like an editor's file finder: letters
 * in order, with points for runs of consecutive letters, for starting a path
 * segment, and for landing in the file name rather than its folders. A locked
 * city has no paths to search, so it offers folders by their labels only and
 * says so.
 *
 * Three things changed when this stopped being a linear scan over a list:
 *
 *   - a folder outranks a file at an equal score. `src/main` is what a reader
 *     means before `src/main.js` is, and the old tie-break was on the length of
 *     the path, which is a worse proxy for intent than the kind of the thing.
 *   - the matched characters are marked, so a row says *why* it is on screen.
 *   - every row says what the thing IS: its size, how recently it changed, its
 *     folder's health grade and the signals that cost that grade its points. The
 *     choice is made before Enter is pressed instead of after arriving.
 *
 * There are two ranks rather than one. A cheap rank -- path starts with the
 * query, then path contains it -- answers every keystroke, and a debounced full
 * fuzzy walk replaces it a fifth of a second later. Scoring every candidate on
 * every keypress is a walk of every path in the repository per character, which
 * is a dropped frame per character in a city of a few thousand files, and the
 * thing a reader notices is that the list stutters.
 */

import { SIGNAL_NAMES } from './tour.js';
import { FLAG_BITS, FLAG_BITS2, columnIndex } from './facets.js';

/**
 * 12 results on a 2,000-file repository means the best answer to a one-letter
 * query is usually scrolled off the bottom of a list nobody scrolls. 20 fits
 * the panel without a scrollbar on the widths this ships at.
 */
const MAX_RESULTS = 20;

/** How long the cheap rank stands before the full one replaces it. */
const RANK_DELAY_MS = 240;

/** District chunks fetched per rank, for the visible rows' floor counts. */
const FLOOR_DISTRICTS = 4;

/**
 * Characters of meta line a result row may spend.
 *
 * `hud.css` gives `.palette-hint` `white-space: nowrap` and `margin-left: auto`
 * and gives `.palette-text` `text-overflow: ellipsis`, so a long hint does not
 * wrap -- it takes the width from the path. Measured in the built viewer, a
 * 60-character hint left the path about 38 characters and an 80-character one
 * left it nothing at all: the row read as a sentence with no subject. So the
 * line is budgeted here rather than by CSS, and the facts that give way are the
 * ones at the end.
 */
const META_BUDGET = 56;

/** Keep the head of the line; drop from the end when it will not fit. */
function metaText(parts) {
  const kept = [];
  let used = 0;
  for (const part of parts) {
    if (!part) continue;
    const cost = part.length + (kept.length ? 3 : 0);
    if (used + cost > META_BUDGET) break;
    kept.push(part);
    used += cost;
  }
  return kept.join(' · ');
}

/**
 * Flag bit -> the words a result row spends on it, worst-reading first.
 *
 * The words come from `SIGNAL_NAMES`, the one table the whole viewer uses for
 * `analyzer/history.py::SIGNALS` ids, so a palette row and a grade breakdown
 * cannot drift apart. `zombie` is the exception: it is a legend risk
 * (`analyzer/emit.py::_risk_reasons`) with no grade signal of its own, and it
 * lives in the second flag column.
 */
const ROW_SIGNALS = [
  { bit: FLAG_BITS.codes, second: false, word: SIGNAL_NAMES.codes },
  { bit: FLAG_BITS.untestedrisk, second: false, word: SIGNAL_NAMES.untested },
  { bit: FLAG_BITS.defect, second: false, word: SIGNAL_NAMES.defect },
  { bit: FLAG_BITS.bugprone, second: false, word: SIGNAL_NAMES.bugprone },
  { bit: FLAG_BITS.knowledge, second: false, word: SIGNAL_NAMES.knowledge },
  { bit: FLAG_BITS.orphan, second: false, word: SIGNAL_NAMES.orphan },
  { bit: FLAG_BITS.cycle, second: false, word: SIGNAL_NAMES.cycle },
  { bit: FLAG_BITS.drift, second: false, word: SIGNAL_NAMES.drift },
  { bit: FLAG_BITS.hiddencoupling, second: false, word: SIGNAL_NAMES.hiddencoupling },
  { bit: FLAG_BITS.rising, second: false, word: SIGNAL_NAMES.rising },
  { bit: FLAG_BITS.hotspot, second: false, word: SIGNAL_NAMES.hotspot },
  { bit: FLAG_BITS.oversized, second: false, word: SIGNAL_NAMES.oversized },
  { bit: FLAG_BITS.hub, second: false, word: SIGNAL_NAMES.hub },
  { bit: FLAG_BITS.clone, second: false, word: SIGNAL_NAMES.clone },
  { bit: FLAG_BITS2.zombie, second: true, word: 'a zombie' },
];

/** 0 for a folder, 1 for a file: the tie-break that makes `src/main` win. */
const kindRank = (item) => (item.kind === 'district' ? 0 : 1);

/**
 * The subsequence match of `needle` in `hay` (both lower case).
 *
 * Returns the score and the indices it consumed, because a score alone cannot
 * mark anything. `-1` for no match, as `fuzzyScore` always has: a row that
 * cannot be spelled in order is not a match, however much of it lines up.
 */
export function fuzzyMatch(needle, hay) {
  if (!needle) return { score: 0, at: [] };
  let score = 0;
  let from = 0;
  let run = 0;
  const at = [];
  const nameStart = hay.lastIndexOf('/') + 1;
  for (let i = 0; i < needle.length; i++) {
    const hit = hay.indexOf(needle[i], from);
    if (hit < 0) return { score: -1, at: [] };
    if (hit === from && i > 0) {
      run += 1;
      score += 4 + run;
    } else {
      run = 0;
      score += 1;
    }
    const prev = hit > 0 ? hay[hit - 1] : '/';
    if (prev === '/' || prev === '_' || prev === '-' || prev === '.') score += 3;
    if (hit >= nameStart) score += 2;
    at.push(hit);
    from = hit + 1;
  }
  // Shorter candidates win ties: `main.js` before `domain/main_test.js`.
  return { score: score - hay.length * 0.02, at };
}

/** Subsequence score of `needle` in `hay` (both lower case), or -1. */
export function fuzzyScore(needle, hay) {
  return fuzzyMatch(needle, hay).score;
}

/** "1 file" / "52 files": the counts a result row reads out. */
const count = (n, one, many) => `${Number(n || 0).toLocaleString()} ${n === 1 ? one : many || `${one}s`}`;

/** "3 days ago" / "today": a day count, never a bare number. */
function ago(days) {
  const d = Math.max(0, Math.round(Number(days) || 0));
  if (d === 0) return 'today';
  if (d === 1) return 'yesterday';
  if (d < 14) return `${d} days ago`;
  if (d < 60) return `${Math.round(d / 7)} weeks ago`;
  return `${Math.round(d / 30.4)} months ago`;
}

export class GoToPalette {
  /**
   * `host`:
   *   candidates()   [{kind: 'building'|'district', id, text, hint}]
   *   pick(item)     fly there
   *   locked()       true while the city is locked
   *   manifest()     the manifest, for the numbers a candidate does not carry
   *                  (optional, but every row's meta line needs it)
   *   index()        `index.json`'s rows, for a file's signals and age
   *                  (optional; without it a file's row is its folder's news)
   *   source()       the `CitySource`, for a file's floor count (optional)
   */
  constructor(root, host) {
    this.root = root;
    this.host = host;
    this.input = root.querySelector('input');
    this.list = root.querySelector('ol');
    this.note = root.querySelector('.palette-note');
    this.items = [];
    this.results = [];
    this.index = 0;
    this.invoker = null; // focused element to hand focus back to on close
    this._query = '';
    this._shown = ''; // the query the visible list was ranked for
    this._timer = null;
    this._districtFacts = new Map();
    this._rowById = new Map();
    this._askedChunks = new Set();
    this._loadingChunks = new Set();
    this.input.addEventListener('input', () => this._typed());
    // One keydown site for the whole palette (#140): document-level and
    // gated on `isOpen` in `_key`, so Tab and Esc work from ANY focus
    // position while open -- not only from the input, which is where this
    // used to be bound and what stranded Esc once Tab leaked focus behind
    // the dialog. #84 owns the shared dialog-trap helpers in main.js (this
    // palette is handed `dialog` callbacks from setupPalette and registers
    // itself on the same stack; inert removes the background from the tab
    // order and the trap cycles what is left), so do not add a second
    // keydown site for the palette.
    document.addEventListener('keydown', (event) => this._key(event));
    root.addEventListener('mousedown', (event) => {
      if (event.target === root) this.close();
    });
  }

  get isOpen() {
    return !this.root.hidden;
  }

  open() {
    // Whatever had focus when the palette was summoned gets it back on close.
    // Focusing the input and blurring it again otherwise drops focus onto the
    // body, and the next Tab starts again from the top of the page.
    this.invoker = document.activeElement;
    // #84: register on the shared dialog stack (main.js) so that while the
    // palette is open the background goes inert and Tab cannot escape into
    // it. The palette keeps its own document-level _key (#140) -- on Tab it
    // may defer to main.js's trap through its `dialog` callback instead of
    // cycling itself twice. The callbacks are optional: setupPalette hands
    // them (`dialog: { push, pop }`), and a palette without a host stack keeps
    // today's behaviour untouched.
    if (this.host && this.host.dialog && typeof this.host.dialog.push === 'function') {
      this._dialogRegistered = true;
      this.host.dialog.push(this.root);
    }
    this._cancelPending();
    this.items = this.host.candidates().map((item) => ({ ...item, hay: item.text.toLowerCase() }));
    this._indexFacts();
    this.note.textContent = this.host.locked()
      ? 'Locked city: only folders can be found, by their labels. Press U to unlock.'
      : `${this.items.length.toLocaleString()} files and folders · ↑↓ to choose · Enter to fly · Esc to close`;
    this.root.hidden = false;
    this.input.value = '';
    this.search();
    this.input.focus();
  }

  close() {
    this._cancelPending();
    this.root.hidden = true;
    if (this._dialogRegistered) {
      this._dialogRegistered = false;
      if (this.host && this.host.dialog && typeof this.host.dialog.pop === 'function') {
        this.host.dialog.pop(this.root);
      }
    }
    this.input.blur();
    const invoker = this.invoker;
    this.invoker = null;
    if (invoker && invoker !== document.body && invoker.isConnected && typeof invoker.focus === 'function') {
      invoker.focus();
    }
  }

  _cancelPending() {
    if (this._timer === null) return;
    clearTimeout(this._timer);
    this._timer = null;
  }

  /**
   * One keystroke.
   *
   * The cheap rank runs now, so the list moves with the typing, and the full
   * one is scheduled. Narrowing an existing query re-ranks at once: a reader who
   * is deleting characters to widen a search would otherwise watch the list sit
   * still for a fifth of a second per character, which is exactly the stutter
   * the debounce exists to remove.
   */
  _typed() {
    const needle = this._needle();
    this.index = 0;
    if (this._shown && needle.length < this._shown.length) {
      this._shown = needle;
      this._rank(needle, true);
      return;
    }
    this._shown = needle;
    this._rank(needle, false);
    this._cancelPending();
    this._timer = setTimeout(() => {
      this._timer = null;
      this._shown = needle;
      this._rank(needle, true);
    }, RANK_DELAY_MS);
  }

  _needle() {
    return this.input.value.trim().toLowerCase().replace(/\s+/g, '');
  }

  /** The full rank, on demand: `open()`, and anything that wants a settled list. */
  search() {
    this._shown = this._needle();
    this.index = 0;
    this._rank(this._shown, true);
  }

  /**
   * Rank and draw.
   *
   * `full` is the fuzzy walk; without it the rank is the cheap one, which sorts
   * on two native string tests and never touches a per-character loop.
   */
  _rank(needle, full) {
    const scored = [];
    if (full) {
      for (const item of this.items) {
        const { score, at } = fuzzyMatch(needle, item.hay);
        if (score < 0) continue;
        scored.push({ item, score, at });
      }
    } else {
      for (const item of this.items) {
        // Prefix first, then anywhere in the path. Both are `String` searches,
        // so this stays a few microseconds per thousand rows.
        const at = needle ? (item.hay.startsWith(needle) ? 0 : item.hay.indexOf(needle)) : 0;
        if (at < 0) continue;
        scored.push({ item, score: item.hay.startsWith(needle) ? 1 : 0, at: matchRun(item.hay, at, needle) });
      }
    }
    scored.sort(
      (a, b) =>
        b.score - a.score ||
        // The kind, not the length: at an equal score a folder is what was
        // meant, and a path-length tie-break ranks a deep file above a shallow
        // folder for no reason a reader could reconstruct.
        kindRank(a.item) - kindRank(b.item) ||
        a.item.text.length - b.item.text.length ||
        a.item.text.localeCompare(b.item.text)
    );
    this.results = scored.slice(0, MAX_RESULTS).map((entry) => {
      entry.item.at = entry.at;
      return entry.item;
    });
    this.index = Math.min(this.index, Math.max(0, this.results.length - 1));
    this.render();
  }

  render() {
    this.list.innerHTML = '';
    this.results.forEach((item, i) => {
      const li = document.createElement('li');
      li.className = i === this.index ? 'active' : '';
      li.setAttribute('role', 'option');
      li.setAttribute('aria-selected', String(i === this.index));
      const kind = document.createElement('span');
      kind.className = `palette-kind ${item.kind}`;
      kind.textContent = item.kind === 'district' ? 'folder' : 'file';
      const text = document.createElement('span');
      text.className = 'palette-text';
      // The path, with the matched characters marked. `textContent` on every
      // piece, so a path is still never markup.
      if (item.at && item.at.length) text.append(this._marked(item.text, item.at));
      else text.textContent = item.text;
      li.append(kind, text);
      const meta = this._meta(item);
      if (meta) {
        const hint = document.createElement('span');
        hint.className = 'palette-hint';
        hint.textContent = meta;
        li.append(hint);
      }
      li.addEventListener('mousedown', (event) => {
        event.preventDefault();
        this.choose(i);
      });
      this.list.append(li);
    });
    if (!this.results.length) {
      const li = document.createElement('li');
      li.className = 'empty';
      li.textContent = 'Nothing matches.';
      this.list.append(li);
    }
    this._fillFloors();
  }

  /** The path with the matched characters in the accent colour. */
  _marked(text, at) {
    const frag = document.createDocumentFragment();
    let last = 0;
    for (const index of at) {
      if (index > last) frag.append(text.slice(last, index));
      const hit = document.createElement('span');
      hit.className = 'palette-hit';
      // `hud.css` owns the palette's classes and this is not its file, so the
      // colour is inline and reads the same custom property the rest of the
      // panel does.
      hit.style.color = 'var(--accent)';
      hit.style.fontWeight = '700';
      hit.textContent = text[index];
      frag.append(hit);
      last = index + 1;
    }
    if (last < text.length) frag.append(text.slice(last));
    return frag;
  }

  // -------------------------------------------------------------------------
  // What each result is
  // -------------------------------------------------------------------------

  /**
   * The row's meta line, assembled from what the manifest and `index.json`
   * already carry.
   *
   * A reader choosing between `viewer/js/main.js` and `viewer/js/city.js`
   * needs more than two paths: what is in it, how recently it moved, and
   * whether the folder it lives in is losing grade points. Every number here
   * is one the analyzer emitted; nothing is inferred.
   */
  _meta(item) {
    const facts = item.kind === 'district' ? this._districtFacts.get(item.id) : this._rowById.get(item.id);
    if (!facts) return item.hint || '';
    return metaText(facts.parts());
  }

  /**
   * One pass over the manifest and `index.json`, into two lookups.
   *
   * `host.manifest()` has always been on the host object. `host.index()` is
   * requested but not required: without it a file's row carries its folder's
   * grade and nothing else, which is strictly more than the row used to say and
   * strictly less than it should.
   */
  _indexFacts() {
    this._districtFacts = new Map();
    this._rowById = new Map();
    this._askedChunks = new Set();
    this._loadingChunks = new Set();
    const source = this._source();
    const manifest = (typeof this.host.manifest === 'function' ? this.host.manifest() : null)
      || (source && source.manifest);
    if (!manifest) return;
    const col = columnIndex(manifest.indexColumns || []);
    const rows = (typeof this.host.index === 'function' ? this.host.index() : null)
      || (source && Array.isArray(source._index) ? source._index : null);
    const byId = new Map((manifest.districts || []).map((d) => [d.id, d]));

    const rowsByDistrict = new Map();
    if (rows) {
      for (const row of rows) {
        const district = row[col.district];
        if (!rowsByDistrict.has(district)) rowsByDistrict.set(district, []);
        rowsByDistrict.get(district).push(row);
        this._rowById.set(row[col.id], this._rowFacts(row, col, byId.get(district)));
      }
    }
    for (const district of manifest.districts || []) {
      const members = rowsByDistrict.get(district.id) || [];
      this._districtFacts.set(district.id, this._folderFacts(district, members, col));
    }
  }

  /** A folder: its size, its grade, and what that grade was lost to. */
  _folderFacts(district, members, col) {
    const files = Number(district.buildings) || 0;
    const lines = Number(district.logicalLoc) || 0;
    // The freshest file in the folder, which is the only recency a folder
    // record has of its own.
    const freshest = members.length ? Math.max(...members.map((row) => Number(row[col.age]) || 0)) : null;
    const lost = (district.gradeWhy || []).slice(0, 2)
      .map(([signal, points]) => `${SIGNAL_NAMES[signal] || signal} −${Number(points).toFixed(1)}`);
    const facts = { grade: district.grade || '', lines, age: freshest };
    facts.parts = () => [
      count(files, 'file'),
      lines ? `${lines.toLocaleString()} lines` : '',
      district.grade ? `grade ${district.grade}` : '',
      ...lost,
    ];
    return facts;
  }

  /** A file: its size, its floors, its folder's grade, and its own signals. */
  _rowFacts(row, col, district) {
    const flags = Number(row[col.flags]) || 0;
    const flags2 = col.flags2 === undefined ? 0 : Number(row[col.flags2]) || 0;
    const words = [];
    for (const signal of ROW_SIGNALS) {
      if (words.length >= 2) break;
      if (signal.second ? flags2 & signal.bit : flags & signal.bit) words.push(signal.word);
    }
    const fixes = Number(row[col.fixes]) || 0;
    if (fixes > 1 && words.length < 2) words.push(`${fixes} fix commits`);
    const age = col.age === undefined ? null : Number(row[col.age]) || 0;
    const facts = {
      grade: district ? district.grade || '' : '',
      lines: Number(row[col.loc]) || 0,
      // #131: a silo's `loc` is its row count; the hint names the population.
      unit: row[col.archetype] === 'silo' ? 'rows' : 'lines',
      floors: undefined, // filled in by `_fillFloors`, once the chunk lands
      age,
      districtId: row[col.district],
    };
    facts.parts = () => [
      facts.lines ? `${facts.lines.toLocaleString()} ${facts.unit}` : '',
      // `floors…` while the chunk is in flight and nothing once it has failed:
      // a row must not sit on "floors…" for ever, which is a claim about a
      // number nobody can get.
      facts.floors !== undefined
        ? count(facts.floors, 'floor')
        : this._loadingChunks.has(facts.districtId) ? 'floors…' : '',
      district && district.grade ? `grade ${district.grade}` : '',
      ...words,
      // "changed today" on all twenty rows is not information; "changed 400 days
      // ago" is. So the freshest case says nothing and a stale one says exactly
      // how stale.
      age !== null && age >= 1 ? `changed ${ago(age)}` : '',
    ];
    return facts;
  }

  /**
   * A file's floor count, for the rows that are actually on screen.
   *
   * `index.json` has no floor column -- `district chunk` does -- so this asks
   * for the chunk of each visible file's folder, which the streamer usually
   * holds already, and redraws once they land. It is deliberately not done for
   * every candidate: 2,000 rows x a chunk fetch is a way to make the palette
   * slower than the thing it replaced.
   */
  _fillFloors() {
    const source = this._source();
    if (!source || typeof source.chunk !== 'function') return;
    let asked = 0;
    for (const item of this.results) {
      if (item.kind !== 'building' || asked >= FLOOR_DISTRICTS) continue;
      const facts = this._rowById.get(item.id);
      if (!facts || facts.floors !== undefined) continue;
      const districtId = facts.districtId;
      // `asked` is permanent, not "in flight". A chunk that fails, or a district
      // whose buildings are not in `index.json`, leaves `facts.floors`
      // undefined for good -- and an in-flight set alone re-requests on every
      // redraw and redraws on every response, which is an unbounded microtask
      // loop and hangs the page. That is not a theoretical concern: the first
      // version of this read `floors` as the array it is not, so *every* chunk
      // resolved to "no floor count" and the palette looped 61 redraws in
      // fifteen seconds.
      if (districtId === undefined || this._askedChunks.has(districtId)) continue;
      this._askedChunks.add(districtId);
      this._loadingChunks.add(districtId);
      asked += 1;
      source
        .chunk(districtId)
        .then((chunk) => {
          for (const row of (chunk && chunk.buildings) || []) {
            const other = this._rowById.get(row.id);
            // `floors` is a COUNT here. The array of floors is in the file's
            // `detail` record, which this does not fetch.
            if (other) other.floors = Number(row.floors) || 0;
          }
          this._loadingChunks.delete(districtId);
          if (this.isOpen) this.render();
        })
        .catch(() => {
          // A chunk that will not load leaves the row without a floor count,
          // which is what it said before.
          this._loadingChunks.delete(districtId);
          if (this.isOpen) this.render();
        });
    }
  }

  /**
   * The `CitySource` behind the host, however the host offers it.
   *
   * `host.manifest()`, `host.index()` and `host.source()` are the contract, and
   * wiring all three into `setupPalette` is the right thing (see the report).
   * Until then this falls back to `window.zion.state.source`, which is the same
   * object the host is already wrapping and is a public surface of the viewer --
   * `tools/verify_city.mjs` and the self-test both read it. Without a source at
   * all a result row degrades to the candidate's own hint, which is a line
   * count and nothing else.
   *
   * `source._index` is the resolved value of `CitySource::index()`'s own memo,
   * read rather than awaited: `index()` is async and returns a promise, so a
   * synchronous rank cannot get the rows out of it, and re-fetching a file the
   * viewer has already read in order to get them synchronously would be absurd.
   */
  _source() {
    if (typeof this.host.source === 'function') return this.host.source();
    const z = typeof window !== 'undefined' ? window.zion : null;
    return z && z.state ? z.state.source || null : null;
  }

  choose(i) {
    const item = this.results[i];
    if (!item) return;
    this.close();
    this.host.pick(item);
  }

  /**
   * Focusables inside the palette, in tab order: the input, then anything
   * focusable the rows grow later (rows are mouse targets today, so the
   * input is usually the whole cycle). Recomputed per keystroke -- the
   * list is small and the palette is open for moments, so caching a stale
   * set across a re-render would only trap the wrong elements.
   */
  _focusables() {
    const selector = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
    return [...this.root.querySelectorAll(selector)].filter(
      (el) => el.offsetParent !== null || el === document.activeElement
    );
  }

  /**
   * One keydown site, gated on open (#140).
   *
   * While open, Tab/Shift+Tab cycle within the palette and Esc closes
   * (restoring the invoker) from ANY focus position, so a stray click or
   * a future focusable cannot strand an open palette with a dead Esc.
   * The choice keys (arrows/Enter) still act only from inside the
   * palette: the ranking did not move, and a keydown aimed at a footer
   * control behind the dialog must not fly the camera from here.
   */
  _key(event) {
    if (!this.isOpen) return;
    if (event.key === 'Tab') {
      // #84: if the host's shared trap claims this Tab (main.js's
      // `trapTabKeydown` against the topmost dialog), let it cycle and do
      // not cycle here too. The stack check below is the composition point:
      // the palette's own cycle remains the fallback when no host trap has
      // registered this root -- see `dialogTrapHandled` in main.js.
      if (this.host && this.host.dialog && typeof this.host.dialog.trapTab === 'function'
        && this.host.dialog.trapTab(this.root, event)) {
        return;
      }
      event.preventDefault();
      event.stopPropagation();
      const focusables = this._focusables();
      if (!focusables.length) return;
      const at = focusables.indexOf(document.activeElement);
      const next = event.shiftKey
        ? focusables[(at <= 0 ? focusables.length : at) - 1]
        : focusables[(at + 1) % focusables.length];
      next.focus();
      return;
    }
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      this.close();
      return;
    }
    if (!this.root.contains(event.target)) return;
    event.stopPropagation();
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      this.index = Math.min(this.results.length - 1, this.index + 1);
      this.render();
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      this.index = Math.max(0, this.index - 1);
      this.render();
    } else if (event.key === 'Enter') {
      event.preventDefault();
      // Enter takes what is on screen, ranked or not: a reader who pressed it
      // before the debounce landed wanted the row they could see.
      this.choose(this.index);
    }
  }
}

/** The indices of one contiguous run of `needle` at `at`: the cheap rank's mark. */
function matchRun(hay, at, needle) {
  if (!needle) return [];
  if (hay.slice(at, at + needle.length) === needle) {
    return Array.from({ length: needle.length }, (_, i) => at + i);
  }
  return [];
}
