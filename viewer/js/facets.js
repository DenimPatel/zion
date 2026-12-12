/**
 * Slicing the whole city by a text query, without fetching every district.
 *
 * `index.json` is a compact row per building (see loader.js::CitySource.index),
 * columns named by `manifest.indexColumns` so this module never hardcodes
 * positions. A query like `ext:py -is:test loc>50` is parsed into a list of
 * clauses ANDed together; each clause reads one column, resolving language and
 * name through the (possibly locked) string table and extension through the
 * always-plaintext extension table.
 */

// Bit positions must match analyzer/emit.py's FLAG_* constants exactly --
// this is the one place that correspondence has to be kept by hand.
export const FLAG_BITS = {
  test: 1 << 0,
  doc: 1 << 1,
  binary: 1 << 2,
  ruin: 1 << 3,
  data: 1 << 4,
  hot: 1 << 5, // topChurn
  new: 1 << 6,
  downtown: 1 << 7,
  soletenant: 1 << 8,
  hotspot: 1 << 9,
  oversized: 1 << 10,
  orphan: 1 << 11,
  cycle: 1 << 12,
  knowledge: 1 << 13,
  violation: 1 << 14,
  untested: 1 << 15,
  untestedrisk: 1 << 16,
  drift: 1 << 17,
  added: 1 << 18,
  grown: 1 << 19,
  shrunk: 1 << 20,
  braced: 1 << 21,
  unowned: 1 << 22,
  bugprone: 1 << 23,
  debt: 1 << 24,
  codes: 1 << 25,
  defect: 1 << 26,
  rising: 1 << 27, // a hotspot that is getting busier
  hub: 1 << 28,
  clone: 1 << 29,
  hiddencoupling: 1 << 30,
};

/**
 * BIT_MAP_VERSION 1 -- the second bitmask, `index.json`'s `flags2` column.
 *
 * `FLAG_BITS` is exhausted: the sign bit (index 31) is not usable in JS, so
 * this map mirrors `analyzer/emit.py`'s `FLAG2_*` constants, which start again
 * at bit 0. The emitter is authoritative, and this map has to catch up in the
 * same change -- `tests/test_third_layer.py::Flag2MirrorTests` reads both whole
 * and fails if they name different flags, give one flag different bits, use an
 * index twice or reach bit 31. If the two ever disagree, the Python name wins.
 */
export const FLAG_BITS2 = {
  zombie: 1 << 0, // FLAG2_ZOMBIE: old, unimported, untested, not a way in
  revertheavy: 1 << 1, // FLAG2_REVERT_HEAVY: a quarter of its commits taken back
  solefloor: 1 << 2, // FLAG2_SOLE_FLOOR: the whole file is one top-level definition
};

// docs/FEATURE_IMPROVEMENTS.md (Z-082) names this map FLAG2_BITS.
export const FLAG2_BITS = FLAG_BITS2;

/**
 * An accepted spelling, not a second bit. `codeviolation` reads the way the
 * legend's own wording does and means exactly what `codes` means, so it is
 * resolved before the bit is looked up -- kept out of `FLAG_BITS` so a mirror
 * test that counts `1 << N` occurrences counts bits, not aliases.
 *
 * `todo` is the same kind of word for the same reason (Z-293): it is the
 * analyzer's other name for the debt markers in `FLAG_BITS.debt`, so it resolves
 * to the *bit*. The count of those markers is `todo>0`, which reads the column.
 */
export const FLAG_ALIASES = { codeviolation: 'codes', todo: 'debt' };

/**
 * `is:` words that read a numeric column because there is NO flag bit for them.
 *
 * A word only lands here once `flagBit` has said no (see `compileTerm`), so a
 * word that exists in both tables can only ever reach the flag. That ordering is
 * the whole point: before it, `debt` and `zombie` sat here *and* in the two bit
 * masks, and because `DERIVED` was consulted first the bit was unreachable --
 * `is:debt` read the numeric `debt` column while the bare word `debt` read
 * `FLAG_BITS.debt`, and the guide's Highlight button (`LEGEND_KEYS[].query`
 * through `countFor`) counted the column while the pothole cluster it names is
 * qualified on the bit. The rule is now one sentence: **an `is:` word is a flag,
 * a bare word is a flag too, and a number is asked for as `word>value`.**
 */
const DERIVED = {
  warming: { column: 'trend', test: (v) => v > 0 },
  cooling: { column: 'trend', test: (v) => v < 0 },
  deep: { column: 'depth', test: (v) => v >= 5 },
};

// Columns whose `-1` means "not measured", not a measurement. The emitter
// publishes `-1` for a signal it never computed -- age on a single-birth-date
// repo (`flags.age` off), instability on a file with no imports either way,
// ageImpact when either half is unmeasured -- and every other consumer already
// treats it that way (`b.instability >= 0`, `b.ageDays >= 0`, cohesion `=== -1`).
// A numeric comparison must do the same: `-1 < 30` is true, so without this
// guard an unmeasured file answers "born within 30 days", the exact claim the
// sentinel exists to stop, and `sort:age:asc` ranks it youngest. A guard on
// the column, not the word, so every spelling (`age`, and any future alias of
// these) inherits it. Columns NOT listed keep comparing exactly as before --
// `trend`'s `-1` is "cooling" and `delta`'s negatives are real shrinkage, so
// they are measurements.
// (`ageImpact` has no NUMERIC word today; it is listed so the discipline is
// complete if one is ever added, and so `sort:` on it -- which reads NUMERIC
// too -- would inherit the same guard.)
const UNMEASURED_COLUMNS = new Set(['age', 'instab', 'ageImpact']);

/** True when this cell carries the "not measured" sentinel, not a number. */
function isUnmeasured(column, cell) {
  return UNMEASURED_COLUMNS.has(column) && cell === -1;
}

// Numeric comparisons: `loc>500`, `cx>=15`, `fanin>10`. The key is the query
// word, the value the index.json column it reads. A word here whose column the
// index does not carry is DRIFT, not an old city: `assertQueryColumns` below
// throws rather than letting the clause read as "no value" and answer "nothing
// matches", which is the one answer a filter must never give by accident.
const NUMERIC = {
  loc: 'loc', age: 'age', heat: 'heat', cx: 'cx', complexity: 'cx', fanin: 'fanin', fanout: 'fanout', delta: 'delta',
  impact: 'impact', fixes: 'fixes', trend: 'trend', debt: 'debt', todo: 'debt', depth: 'depth', zombie: 'zombie',
  // The headline numbers that were columns on the building record and in the
  // inspector long before they were queryable.
  doc: 'doc', docratio: 'doc', own: 'own', ownership: 'own', gini: 'gini',
  bus: 'bus', busfactor: 'bus', commits: 'commits', churn: 'churn', revert: 'revert',
  instab: 'instab', instability: 'instab', cyc: 'cyc', cyclesize: 'cyc',
};

/**
 * Every query word this module understands, one line each, keyed by the token
 * a reader types. `#filter-help` is generated from this (Z-129): the hand-written
 * list has already drifted, and a word with no line here is a word nothing
 * documents.
 */
export const HELP = {
  ext: 'file extension, e.g. ext:py',
  lang: 'language name, e.g. lang:python',
  name: 'exact file name, e.g. name:README.md',
  path: 'path prefix; a trailing ** is a wildcard, e.g. path:analyzer/**',
  archetype: 'building form, e.g. archetype:tower',
  owner: 'main author by name, a substring of the name, e.g. owner:ada',
  author: 'the same as owner:',
  district: 'folder, by path, including its sub-folders, e.g. district:analyzer',
  folder: 'the same as district:',
  zone: 'how far a folder is off the main sequence: zone:pain, zone:useless',
  imports: 'files that import this path (including tests and vendored), e.g. imports:analyzer/health.py',
  importedby: 'files that this path imports, e.g. importedby:zion.py',
  'testfloors~': 'a top-level definition in the file, e.g. testfloors~:parse_query',
  symbol: 'the same as testfloors~:, the shorter spelling',
  loc: 'logical lines (data files by rows): loc>500',
  age: 'days since the file was created: age<30',
  heat: 'recency-weighted activity score, 0-1: heat>0.8',
  cx: 'cyclomatic complexity of the busiest definition: cx>=15',
  complexity: 'the same as cx',
  fanin: 'files that import this one (including tests and vendored): fanin>10',
  fanout: 'files this one imports: fanout>5',
  delta: 'size changed since the last build, in the file’s own unit (lines or rows): delta>50',
  impact: 'transitive importers, the blast radius (excluding tests and vendored): impact>0',
  fixes: 'commits whose subject says this was a fix: fixes>3',
  trend: 'activity this quarter against the one before: trend>0',
  debt: 'debt markers (TODO/FIXME/HACK/XXX) counted in comments: todo>2',
  todo: 'the same as debt',
  zombie: 'the same question as is:zombie (excluding tests and vendored), read from the numeric column: zombie=1',
  depth: 'longest import chain the file sits on: depth>=5',
  doc: 'share of the file that is comment or docstring, 0-1: doc<0.2',
  docratio: 'the same as doc',
  own: 'share of the commits by the main author, 0-1: own>0.9',
  ownership: 'the same as own',
  gini: 'how unevenly the authorship is spread, 0-1: gini>0.6',
  bus: 'bus factor: how many people wrote half the file: bus<2',
  busfactor: 'the same as bus',
  commits: 'commits touching the file: commits>100',
  churn: 'lines added and removed: churn>5000',
  revert: 'share of its commits that took the change back, 0-1: revert>0.25',
  instab: 'share of imports that point out of the module, 0-1: instab>0.7',
  instability: 'the same as instab',
  cyc: 'size of the import cycle the file is in: cyc>3',
  cyclesize: 'the same as cyc',
  'is:test': 'a test file (tests, specs, fixtures)',
  'is:doc': 'documentation: a README, a markdown file',
  'is:binary': 'a binary artefact, with no source to read',
  'is:ruin': 'excluded by .gitignore, or unreadable',
  'is:data': 'a data file, sized by rows rather than lines',
  'is:hot': 'in the top 10% of recent change',
  'is:new': 'first committed inside the newest activity window',
  'is:downtown': 'one of the most central 5% of ranked code files (3-file floor on small repositories)',
  'is:soletenant': 'one author wrote 90% or more of it',
  'is:hotspot': 'in the top 5% by commit frequency times size',
  'is:oversized': 'in the top 5% by lines, and 400+ of them',
  'is:orphan': 'nothing imports it (including tests and vendored), and it has not changed in six months',
  'is:cycle': 'in an import cycle',
  'is:knowledge': 'the main author has not committed in six months',
  'is:violation': 'has an import that breaks the layering',
  'is:untested': 'risky, and no test is linked to it',
  'is:untestedrisk': 'untested, and risky enough that it matters',
  'is:drift': 'CODEOWNERS names someone who did not write it',
  'is:added': 'new since the last build',
  'is:grown': 'larger than at the last build',
  'is:shrunk': 'smaller than at the last build',
  'is:braced': 'one definition with 15+ decision points',
  'is:unowned': 'CODEOWNERS names nobody',
  'is:bugprone': 'fix commits out of proportion to its size',
  'is:debt': 'the analyzer\'s debt flag: a file with at least one debt marker. An is: word is always a flag; the count is todo>0',
  'is:todo': 'an accepted spelling of is:debt, the same bit -- not a second flag and not the numeric column',
  'is:codes': 'breaks a limit in the layering rules (.zion/rules.json)',
  'is:codeviolation': 'the same as is:codes -- an accepted spelling, not a second bit',
  'is:defect': 'its fix commits match the repository\'s own defect pattern',
  'is:rising': 'a hotspot that is getting busier',
  'is:hub': 'top decile for both imports in and imports out, over importable, non-test, non-vendored files (fan-in counts including tests and vendored; needs 3+ each way)',
  'is:clone': 'shares a copied block of code with another file',
  'is:hiddencoupling': 'changes in the same commits as a file it does not import',
  sort: 'the order the answer comes back in: sort:loc is biggest first, sort:loc:asc is smallest first, sort:score is closest first after similar:, and sort:id is index order. The default with no sort: is index order. Nothing is cut before the ordering, so a capped list is the first rows OF this order rather than an arbitrary slice of it, and the count, the districts and the lines are always of every match',
  similar: 'files shaped like this one -- similar: with a building selected, or similar:analyzer/health.py. It means SHAPE, not meaning: the marks are the analyzer\'s own copy finding, the same language and extension, the same building form, the same folder, a comparable size, a comparable branchiest function, and a comparable import profile, and a file has to earn at least 7 of the 13. It cannot say how many fingerprints two files share, because the analyzer discards them. The answer comes back closest first, and the file itself is never in its own answer. Use it alone: negated, it is every file that is NOT a twin, which is nearly all of them',
  'is:warming': 'more active this quarter than the one before',
  'is:cooling': 'less active this quarter than the one before',
  'is:deep': 'five or more import hops from the entry points (no flag exists for this one: it is the depth column)',
  'is:zombie': 'the analyzer\'s zombie flag: old, reached by nothing (excluding tests and vendored), and untested. The column is zombie=1',
  'is:revertheavy': 'a quarter of this file\'s commits took the change back',
  'is:solefloor': 'the whole file is one top-level function, class, heading or cell',
  OR: 'OR joins alternatives; every other term is ANDed',
  '-': 'a leading - negates the term before it',
  'is:': 'every is: word reads the analyzer\'s own flag for that name. A number is not a flag: ask for it as a comparison, todo>0',
};

/** Column-index lookup built once from the manifest's declared column order. */
export function columnIndex(indexColumns) {
  const lookup = {};
  (indexColumns || []).forEach((name, i) => {
    lookup[name] = i;
  });
  return lookup;
}

/**
 * What each colon token reads. `required` is the subset with no fallback: a
 * token that can degrade to another column lists it there instead, which is how
 * `path:` survives an index.json with no `path` column without that survival
 * being mistaken for health.
 */
const TOKEN_COLUMNS = {
  ext: ['ext'],
  lang: ['language'],
  name: ['name'],
  path: { reads: ['path', 'name'], required: ['name'] },
  archetype: ['archetype'],
  'testfloors~': ['testfloors'],
  symbol: ['testfloors'],
  owner: ['owner'],
  author: ['owner'],
  district: ['district'],
  folder: ['district'],
  zone: ['district'],
  imports: { reads: ['id', 'path', 'name'], required: ['id', 'name'] },
  importedby: { reads: ['id', 'path', 'name'], required: ['id', 'name'] },
  // `similar:` reads no column of its own -- it scores two rows against each
  // other, and every column it scores on (loc, cx, fanin, fanout, district,
  // language, ext, archetype, flags, id) is already required by a word above
  // that has no fallback. Listed so this table answers for the whole parser.
  similar: { reads: [], required: [] },
  // `sort:` reads no column either: it orders by one of the `NUMERIC` words,
  // and every column those words read is already required above.
  sort: { reads: [], required: [] },
};

/**
 * The index does not carry a column some word reads. Thrown, not reported as an
 * empty result: a query that answers "nothing matches" is indistinguishable from
 * a real answer, and this is a build-time defect -- `INDEX_COLUMNS` in
 * `analyzer/emit.py` is append-only, so a word in this file pointing at a
 * column the emitter does not write can only mean the two have drifted.
 */
export class ColumnDriftError extends Error {
  constructor(missing) {
    const named = missing.map((m) => `${m.column} (read by ${m.words.slice(0, 4).join(', ')})`);
    super(`this build's index is missing ${missing.length} column(s) the query language reads: ${named.join('; ')}. ` +
      'The words that read them would answer "nothing matches" instead of saying so.');
    this.name = 'ColumnDriftError';
    this.missing = missing;
  }
}

/**
 * Every column the query language reads, and the words that read it, derived
 * from the token tables above rather than kept beside them -- a hand-kept
 * fourth list is the drift this is here to catch.
 */
export function queryColumnUses() {
  const uses = new Map();
  const add = (column, word) => {
    let entry = uses.get(column);
    if (!entry) {
      entry = { column, words: [] };
      uses.set(column, entry);
    }
    if (!entry.words.includes(word)) entry.words.push(word);
  };
  const token = (spec) => (Array.isArray(spec) ? { reads: spec, required: spec } : spec);
  for (const [word, column] of Object.entries(NUMERIC)) add(column, word);
  for (const [word, derived] of Object.entries(DERIVED)) add(derived.column, `is:${word}`);
  for (const word of Object.keys(FLAG_BITS)) add('flags', `is:${word}`);
  for (const word of Object.keys(FLAG_BITS2)) add('flags2', `is:${word}`);
  for (const [word, target] of Object.entries(FLAG_ALIASES)) {
    add(FLAG_BITS2[target] !== undefined ? 'flags2' : 'flags', word);
  }
  for (const [name, spec] of Object.entries(TOKEN_COLUMNS)) {
    const { reads, required } = token(spec);
    reads.forEach((column) => add(column, name));
    // A column every reader can fall back from is not required; drop its words so
    // the message names only a word that would really go dark.
    for (const column of reads) {
      if (required.includes(column) || !uses.has(column)) continue;
      uses.get(column).words = uses.get(column).words.filter((word) => word !== name);
    }
  }
  return [...uses.values()].filter((entry) => entry.words.length);
}

/** The required columns this index does not carry, in the order they are read. */
export function missingQueryColumns(indexColumns) {
  if (!indexColumns || !indexColumns.length) return [];
  const lookup = columnIndex(indexColumns);
  return queryColumnUses().filter((entry) => lookup[entry.column] === undefined);
}

const assertedIndexes = new WeakSet();

/**
 * Fail loudly, once per index, when a word reads a column the index does not
 * carry. Called from `parseQuery`, so it is inside this file rather than waiting
 * for somebody to remember to add a check; an index with no declared columns is
 * one that has not arrived yet, and is left alone.
 */
export function assertQueryColumns(indexColumns) {
  if (!indexColumns || !indexColumns.length) return;
  if (assertedIndexes.has(indexColumns)) return;
  const missing = missingQueryColumns(indexColumns);
  // Only a clean index is remembered. A drifted one throws on every query, so
  // the second keystroke cannot be the one that hides the drift.
  if (missing.length) throw new ColumnDriftError(missing);
  assertedIndexes.add(indexColumns);
}

function splitTerms(text) {
  // Quoted terms keep spaces; everything else splits on whitespace.
  const terms = [];
  const re = /"([^"]*)"|(\S+)/g;
  let match;
  while ((match = re.exec(text))) {
    terms.push(match[1] !== undefined ? match[1] : match[2]);
  }
  return terms;
}

/**
 * The bit a word means and the column it lives in, or null. Aliases resolve
 * first, and the second bitmask is read only from its own column, so a word
 * added to one map can never shadow a bit in the other.
 */
function flagBit(word) {
  const name = FLAG_ALIASES[word] !== undefined ? FLAG_ALIASES[word] : word;
  if (FLAG_BITS[name] !== undefined) return { bit: FLAG_BITS[name], column: 'flags' };
  if (FLAG_BITS2[name] !== undefined) return { bit: FLAG_BITS2[name], column: 'flags2' };
  return null;
}

/**
 * Parse one query term into a predicate over an index row.
 *
 * `context` supplies the lookups a clause needs: `col` (column index by
 * name), `resolveString(idx)` (strings.bin, may return '' while locked),
 * `resolveExt(idx)` (the plaintext extension table).
 */
function compileTerm(term, context) {
  let negate = false;
  let body = term;
  let directive = false;
  if (body.startsWith('-') && body.length > 1) {
    negate = true;
    body = body.slice(1);
  }

  let predicate;
  const colonAt = body.indexOf(':');
  const cmpMatch = body.match(/^([a-z]+)(>=|<=|>|<|=)(-?[\d.]+)$/i);

  if (cmpMatch && NUMERIC[cmpMatch[1].toLowerCase()]) {
    const [, field, op, valueText] = cmpMatch;
    const value = Number(valueText);
    const column = NUMERIC[field.toLowerCase()];
    const idx = context.col[column];
    predicate = (row) => {
      if (idx === undefined) return false;
      const cell = Number(row[idx]) || 0;
      // The sentinel answers no numeric question -- not even `age=-1` or
      // `age<0`, which before this guard matched every unmeasured row as
      // though `-1` were a measured age of minus one day. Negation is the
      // complement (`compileTerm` wraps this predicate), so `-age<30` still
      // means "not (measured and under 30)" and keeps unmeasured rows, as a
      // negation should.
      if (isUnmeasured(column, cell)) return false;
      switch (op) {
        case '>': return cell > value;
        case '<': return cell < value;
        case '>=': return cell >= value;
        case '<=': return cell <= value;
        default: return cell === value;
      }
    };
  } else if (colonAt > 0) {
    const key = body.slice(0, colonAt).toLowerCase();
    const value = body.slice(colonAt + 1).toLowerCase();
    if (key === 'is') {
      // The bit first, then the column (Z-293). One word, one meaning: a word
      // that is in both tables reaches the flag, and a word with no flag falls
      // through to its numeric column. Anything else matches nothing, exactly
      // as an unknown word always has.
      const found = flagBit(value);
      if (found) {
        const bitIdx = context.col[found.column];
        predicate = (row) => bitIdx !== undefined && (row[bitIdx] & found.bit) !== 0;
      } else if (DERIVED[value]) {
        const { column, test } = DERIVED[value];
        const idx = context.col[column];
        predicate = (row) => idx !== undefined && test(Number(row[idx]) || 0);
      } else {
        predicate = () => false;
      }
    } else if (key === 'ext') {
      const idx = context.col.ext;
      const needle = value.startsWith('.') ? value : `.${value}`;
      predicate = (row) => idx !== undefined && context.resolveExt(row[idx]).toLowerCase() === needle;
    } else if (key === 'lang') {
      const idx = context.col.language;
      predicate = (row) => idx !== undefined && context.resolveString(row[idx]).toLowerCase() === value;
    } else if (key === 'name') {
      const idx = context.col.name;
      predicate = (row) => idx !== undefined && context.resolveString(row[idx]).toLowerCase() === value;
    } else if (key === 'path') {
      // path: supports a trailing `**` as a prefix wildcard, matched against
      // the full relative path column (falls back to the name column on an
      // older index.json that predates it).
      const idx = context.col.path !== undefined ? context.col.path : context.col.name;
      const prefix = value.replace(/\*+$/, '');
      predicate = (row) => idx !== undefined && context.resolveString(row[idx]).toLowerCase().startsWith(prefix);
    } else if (key === 'archetype') {
      const idx = context.col.archetype;
      predicate = (row) => idx !== undefined && String(row[idx]).toLowerCase() === value;
    } else if (key === 'testfloors~' || key === 'symbol') {
      // The file's top-level definitions, one interned "|"-joined string per
      // row (Z-085), so a substring is the only honest match against a list.
      const idx = context.col.testfloors;
      predicate = (row) => idx !== undefined && context.resolveString(row[idx]).toLowerCase().includes(value);
    } else if (key === 'owner' || key === 'author') {
      // The main author, by name; a substring so `owner:ada` finds "Ada Lovelace".
      const idx = context.col.owner;
      predicate = (row) => idx !== undefined && row[idx] >= 0 && context.resolveString(row[idx]).toLowerCase().includes(value);
    } else if (key === 'district' || key === 'folder') {
      const idx = context.col.district;
      const prefix = value.replace(/\*+$/, '').replace(/\/$/, '');
      predicate = (row) => {
        if (idx === undefined || !context.resolveDistrict) return false;
        const name = context.resolveDistrict(row[idx]).toLowerCase();
        return name === prefix || name.startsWith(`${prefix}/`);
      };
    } else if (key === 'zone') {
      // `zone:pain` / `zone:useless` -- files in a folder that far off the main sequence.
      const idx = context.col.district;
      predicate = (row) => idx !== undefined && !!context.districtZone && context.districtZone(row[idx]) === value;
    } else if (key === 'imports' || key === 'importedby') {
      // `imports:analyzer/health.py` -- files that import a path (prefix);
      // `importedby:zion.py` -- files that path imports. Needs imports.json.
      predicate = edgePredicate(key, value, context);
    } else if (key === 'similar') {
      // The twins of the building in hand, by shape. `context.selected` is the
      // id the caller hands over; `similar:<path>` names one instead, so the
      // word also answers about a file nobody has selected yet.
      predicate = similarPredicate(value, context);
    } else if (key === 'sort') {
      // A directive, not a clause: it matches every row and says what order the
      // answer comes back in. `sort:<word>` is descending -- the direction every
      // other ranking in this city already uses -- and `sort:<word>:asc` is the
      // other way. `sort:score` orders by what `similar:` measured and `sort:id`
      // is the index order, so both ends of the range are nameable rather than
      // left to be guessed. A word that names nothing this build can order by
      // is ignored and says so; it does not quietly discard a good sort.
      directive = true;
      const parts = value.split(':');
      const field = parts[0];
      const direction = parts.length > 1 && parts[1] === 'asc' ? 'asc' : 'desc';
      const readAs = `sort:${field}:${direction}`;
      if (negate) context.warnings.push(`${term} is not a thing to negate; it was read as ${readAs}`);
      if (parts.length > 2 || (parts.length > 1 && parts[1] !== 'asc' && parts[1] !== 'desc')) {
        context.warnings.push(`${readAs} -- a direction is asc or desc, and nothing else`);
      }
      let next = null;
      if (field === 'score') {
        if (context.score) next = { key: 'score', direction };
        else context.warnings.push('sort:score orders by what similar: measures, and this query has no similar: in it; the answer is in index order');
      } else if (field === 'id') {
        next = { key: 'id', direction };
      } else if (NUMERIC[field]) {
        next = { key: 'column', column: NUMERIC[field], word: field, direction };
      } else {
        context.warnings.push(`sort:${field} is not a word this build can order by -- one of the ${Object.keys(NUMERIC).length} numeric words, score, or id`);
      }
      if (next && context.sort) context.warnings.push(`two sort: words in one query; ${readAs} is the one that counts`);
      if (next) context.sort = next;
      predicate = () => true;
    } else {
      predicate = () => false;
    }
  } else if (body) {
    // A bare word means the same thing its `is:` spelling means (Z-293): the
    // flag bit if it has one -- through FLAG_ALIASES, so `todo` and `debt` are
    // one word -- then the numeric column if the flag table has no entry for it,
    // then a case-insensitive substring of the (resolved) file name. The third
    // fallback is what makes `readme` and `main` work at all; the first two are
    // what stop `todo` and `deep` from answering a different question from
    // `is:todo` and `is:deep`.
    const found = flagBit(body.toLowerCase());
    const derived = found ? undefined : DERIVED[body.toLowerCase()];
    const nameIdx = context.col.name;
    const col = context.col;
    predicate = (row) => {
      if (found) {
        const idx = col[found.column];
        if (idx !== undefined && (row[idx] & found.bit) !== 0) return true;
      }
      if (derived) {
        const idx = col[derived.column];
        if (idx !== undefined && derived.test(Number(row[idx]) || 0)) return true;
      }
      if (nameIdx === undefined) return false;
      return context.resolveString(row[nameIdx]).toLowerCase().includes(body.toLowerCase());
    };
  } else {
    predicate = () => true;
  }

  // A directive is not a clause, so the `-` that negates one has nothing to
  // negate: `sort:` is returned as it stands, with a warning, rather than
  // silently becoming a predicate that matches no row at all.
  if (directive) return predicate;
  return negate ? (row) => !predicate(row) : predicate;
}

/**
 * `imports:` and `importedby:`. The path is a prefix, so `imports:analyzer/`
 * finds everything that reaches into the analyzer. Resolved once per query.
 */
function edgePredicate(key, value, context) {
  const edges = context.edges;
  const col = context.col;
  if (!edges || !context.rows || col.id === undefined) return () => false;
  const pathIdx = col.path !== undefined ? col.path : col.name;
  const prefix = value.replace(/\*+$/, '');
  const targets = new Set();
  for (const row of context.rows) {
    if (context.resolveString(row[pathIdx]).toLowerCase().startsWith(prefix)) targets.add(row[col.id]);
  }
  const matches = new Set();
  const lookup = key === 'imports' ? edges.importers : edges.imports;
  for (const id of targets) {
    for (const other of lookup.get(id) || []) matches.add(other);
  }
  return (row) => matches.has(row[col.id]);
}

/**
 * `similar:` -- the twins of one file, by SHAPE.
 *
 * Not semantic similarity, and the help line says so: nothing in a build can
 * measure what two files *mean*. These are the marks the index can see, and
 * every one of them is listed in the help text so the word cannot overclaim:
 * the analyzer's own copy finding, the same language and extension, the same
 * building form, the same folder, a comparable size, a comparable branchiest
 * function, and a comparable import profile. A file that scores at least
 * `SIMILAR_MIN` out of the `SIMILAR_MARKS` available is in the answer, and the
 * answer comes back closest-first.
 */
export const SIMILAR_MARKS = {
  clone: 3, // shares a copied block with the target: the one bit the index keeps
  language: 2,
  ext: 1,
  archetype: 1,
  district: 2, // the same folder, which is the coupling the index can see
  size: 2, // comparable size: the full marks within twice, half within ten times
  complexity: 1,
  imports: 1,
};

/** The cut a file has to clear to be called a twin, out of the marks available. */
export const SIMILAR_MIN = 7;

export function similarity(a, b, context) {
  const col = context.col;
  const num = (row, name) => (col[name] === undefined ? 0 : Number(row[col[name]]) || 0);
  const str = (row, name) => (col[name] === undefined ? '' : String(context.resolveString(row[col[name]]).toLowerCase()));
  const ext = (row) => (context.resolveExt && col.ext !== undefined ? String(context.resolveExt(row[col.ext])).toLowerCase() : '');
  const bits = (row) => (col.flags === undefined ? 0 : Number(row[col.flags]) || 0);
  const same = (x, y) => x !== undefined && x === y;
  let score = 0;
  // The analyzer's own copy finding, and only as a bit: `analyzer/clones.py`
  // computes winnowed fingerprints per file and then discards them, so this
  // build cannot say how many two files share -- only that the analyzer found
  // them to be twins at all.
  if ((bits(a) & FLAG_BITS.clone) && (bits(b) & FLAG_BITS.clone)) score += SIMILAR_MARKS.clone;
  if (str(a, 'language') && str(a, 'language') === str(b, 'language')) score += SIMILAR_MARKS.language;
  if (ext(a) && ext(a) === ext(b)) score += SIMILAR_MARKS.ext;
  if (same(a[col.archetype], b[col.archetype])) score += SIMILAR_MARKS.archetype;
  if (same(a[col.district], b[col.district])) score += SIMILAR_MARKS.district;
  const big = Math.max(num(a, 'loc'), num(b, 'loc'));
  const small = Math.max(1, Math.min(num(a, 'loc'), num(b, 'loc')));
  const ratio = big / small;
  if (ratio <= 2) score += SIMILAR_MARKS.size;
  else if (ratio <= 10) score += 1;
  if (Math.abs(num(a, 'cx') - num(b, 'cx')) <= 2) score += SIMILAR_MARKS.complexity;
  const sameShape = (name) => (num(a, name) > 0) === (num(b, name) > 0);
  if (sameShape('fanin') && sameShape('fanout')) score += SIMILAR_MARKS.imports;
  return score;
}

/** The row a reader named, or the one they have selected, or null. */
function similarTarget(value, context) {
  const rows = context.rows;
  const col = context.col;
  if (!rows || !rows.length || col.id === undefined) return null;
  if (value) {
    const pathIdx = col.path !== undefined ? col.path : col.name;
    const wanted = String(value).toLowerCase();
    const id = Number(value);
    const exactPath = rows.find((row) => String(context.resolveString(row[pathIdx])).toLowerCase() === wanted);
    if (exactPath) return exactPath;
    const exactName = rows.find((row) => String(context.resolveString(row[col.name])).toLowerCase() === wanted);
    if (exactName) return exactName;
    if (Number.isInteger(id) && rows.some((row) => row[col.id] === id)) return rows.find((row) => row[col.id] === id);
    return rows.find((row) => String(context.resolveString(row[pathIdx])).toLowerCase().includes(wanted)) || null;
  }
  // The selected building, as the caller knows it: an id, `{id}`, or a selection
  // holding `{building}`. The reader holding one file is who this word is for.
  const raw = context.selected;
  if (raw === undefined || raw === null) return null;
  const wanted = typeof raw === 'object'
    ? (raw.id !== undefined ? raw.id : raw.building ? raw.building.id : undefined)
    : raw;
  if (wanted === undefined || wanted === null) return null;
  return rows.find((row) => row[col.id] === wanted) || null;
}

function similarPredicate(value, context) {
  const target = similarTarget(value, context);
  if (!target) {
    context.warnings.push(value
      ? `similar:${value} named no file in this build`
      : 'similar: with nothing selected matched nothing -- select a building, or name one: similar:analyzer/health.py');
    return () => false;
  }
  if (context.score) context.warnings.push('two similar: words in one query; the order is the second one\'s score');
  const score = (row) => similarity(row, target, context);
  context.score = score;
  const targetId = target[context.col.id];
  // The reader asked which OTHER files; the target is never in its own answer.
  return (row) => row[context.col.id] !== targetId && score(row) >= SIMILAR_MIN;
}

/** `[[from, to, violates], ...]` -> both directions, for the edge tokens and the overlay. */
export function edgeMaps(edgeList) {
  const imports = new Map();
  const importers = new Map();
  const violating = new Set(); // `${from}>${to}`
  for (const [from, to, violates] of edgeList || []) {
    if (!imports.has(from)) imports.set(from, []);
    if (!importers.has(to)) importers.set(to, []);
    imports.get(from).push(to);
    importers.get(to).push(from);
    if (violates) violating.add(`${from}>${to}`);
  }
  return { imports, importers, violating };
}

/**
 * Compile a query string into `(row) => boolean`. An empty/whitespace query
 * always matches everything (no filter active).
 *
 * Terms are ANDed; `OR` (or `|`) between groups of terms ORs the groups, so
 * `is:hotspot is:untested OR is:cycle` is "untested hotspots, or anything in a
 * cycle". `extra` supplies what some tokens need beyond the index itself:
 * `edges` (from `edgeMaps`), `rows` (the index) and `resolveDistrict(id)`.
 */
export function parseQuery(text, indexColumns, resolveString, resolveExt, extra = {}) {
  const trimmed = (text || '').trim();
  if (!trimmed) return null;
  assertQueryColumns(indexColumns);
  const context = { col: columnIndex(indexColumns), resolveString, resolveExt, warnings: [], ...extra };
  const groups = [[]];
  for (const term of splitTerms(trimmed)) {
    if (term === 'OR' || term === '|' || term === '||') {
      if (groups[groups.length - 1].length) groups.push([]);
      continue;
    }
    groups[groups.length - 1].push(compileTerm(term, context));
  }
  const live = groups.filter((g) => g.length);
  if (!live.length) return null;
  const query = (row) => live.some((clauses) => clauses.every((clause) => clause(row)));
  // What the terms asked for beyond "which rows": the order, the score that
  // `similar:` produces, and anything a term could not do. `runQuery` reads all
  // three off the predicate, so a caller that wraps the query (a folder focus, a
  // `grade:` clause) has to carry them across -- see the note on `runQuery`.
  query.order = context.sort || null;
  query.score = context.score || null;
  query.warnings = context.warnings;
  return query;
}

/**
 * Put the answer in an order, without touching which rows are in it: a
 * permutation of `matches`, ties broken by index id so the order is the same
 * every time. `null` means index order, which is what a query with no
 * `sort:` and no `similar:` gets.
 */
function orderMatches(matches, order, col, score) {
  if (!order) return matches;
  // `desc` is the default and puts the biggest first, which is the direction
  // every other ranking in this tool already uses; `asc` is the other way.
  const dir = order.direction === 'asc' ? -1 : 1;
  const byId = (a, b) => a[col.id] - b[col.id];
  if (order.key === 'score') {
    if (typeof score !== 'function') return matches;
    return matches.slice().sort((a, b) => (dir * (score(b) - score(a))) || byId(a, b));
  }
  if (order.key === 'id') return matches.slice();
  const idx = col[order.column];
  if (idx === undefined) return matches;
  const value = (row) => Number(row[idx]) || 0;
  // Unmeasured rows sort last in BOTH directions: they have no measured value
  // to rank by, so ranking `-1` as a number puts them first under `asc`
  // (youngest) and indistinguishable from the oldest measured row under
  // `desc`. Measured rows keep byte-identical order -- the guard only fires
  // when a sentinel is present, and ties among sentinels still break by id.
  const unmeasured = (row) => isUnmeasured(order.column, value(row));
  return matches.slice().sort((a, b) => {
    const au = unmeasured(a);
    const bu = unmeasured(b);
    if (au !== bu) return au ? 1 : -1;
    return (dir * (value(b) - value(a))) || byId(a, b);
  });
}

/**
 * Run a compiled predicate over the whole index, returning matching ids and a
 * summary.
 *
 * `options.limit` caps the LIST, never the answer: `count`, `districts`, `loc`,
 * `rows` and `ids` always describe every match, and `order` is the first `limit` of
 * them in the requested order. The cap is applied after the ordering, so the
 * rows a reader can see are the top of the order they asked for rather than a
 * cut of it, and `truncated` says so in as many words. With no `limit`, `order`
 * is every match in order and `truncated` is null.
 */
export function runQuery(rows, predicate, indexColumns, options = {}) {
  const col = columnIndex(indexColumns);
  const idIdx = col.id ?? 0;
  const districtIdx = col.district ?? 1;
  const locIdx = col.loc;
  const archetypeIdx = col.archetype;
  const cap = Number(options.limit) > 0 ? Number(options.limit) : 0;
  const matches = predicate ? rows.filter(predicate) : rows;
  // The order the answer comes back in: `similar:` produces a score, so its
  // answer is closest-first; `sort:` asks for a column instead; neither means
  // index order. Membership is untouched -- `ids` holds the same set whatever
  // the order is, and only the order of `ids` and of `order` changes.
  const sort = (predicate && predicate.order) || (predicate && predicate.score ? { key: 'score', direction: 'desc' } : null);
  const ordered = orderMatches(matches, sort, col, predicate && predicate.score);
  const ids = new Set(ordered.map((row) => row[idIdx]));
  const districts = new Set();
  let loc = 0;
  let rowsCount = 0;
  for (const row of matches) {
    districts.add(row[districtIdx]);
    if (locIdx === undefined) continue;
    // One population per sum (#131): a silo's `loc` cell is its row count, so
    // it goes to `rows`, never into the lines total — the same split
    // `main.js::scopedTotals` already makes. Without an archetype column
    // every row reads as lines, which is what an old index always was.
    if (archetypeIdx !== undefined && row[archetypeIdx] === 'silo') rowsCount += Number(row[locIdx]) || 0;
    else loc += Number(row[locIdx]) || 0;
  }
  // `count: 0` means the query ran and matched nothing. A term that could not
  // run at all -- a word this build does not know, a `sort:` field that is not
  // a column -- says so here instead, so "nothing matched" and "nothing was
  // asked" never look alike.
  return {
    ids,
    order: (cap ? ordered.slice(0, cap) : ordered).map((row) => row[idIdx]),
    sort,
    truncated: cap && ordered.length > cap ? { shown: cap, total: ordered.length, cutAfter: 'sort' } : null,
    count: matches.length,
    districts: districts.size,
    loc,
    rows: rowsCount,
    warnings: (predicate && predicate.warnings) || [],
  };
}

/**
 * Top languages, archetypes and named special files, for the chip row.
 * `resolveString`/`resolveExt` follow the same locked-city rules as queries.
 */
export function buildFacets(rows, indexColumns, resolveString, resolveExt) {
  const col = columnIndex(indexColumns);
  const languages = new Map();
  const archetypes = new Map();
  const specials = new Map();
  const SPECIAL_NAMES = new Set([
    'readme.md', 'readme', 'claude.md', 'license', 'license.md', 'dockerfile',
    'package.json', 'pyproject.toml', 'cargo.toml', 'go.mod',
  ]);
  // A path prefix, not a filename: the repository's own automation. It lives in
  // its own constant because it is the one special that is a PATH, and the chip
  // it produces is named (and queried) by path too -- see WORKFLOW_DIR below.
  const WORKFLOW_DIR = '.github/workflows/';

  for (const row of rows) {
    if (col.language !== undefined) {
      const lang = resolveString(row[col.language]);
      if (lang) languages.set(lang, (languages.get(lang) || 0) + 1);
    }
    if (col.archetype !== undefined) {
      const arch = row[col.archetype];
      if (arch) archetypes.set(arch, (archetypes.get(arch) || 0) + 1);
    }
    if (col.name !== undefined) {
      const name = resolveString(row[col.name]).toLowerCase();
      // `SPECIAL_NAMES` is a list of bare filenames, so matching it against the
      // name column is right. The workflow rule is a PATH prefix and used to be
      // asked of that same `name` cell, where nothing can begin with a directory
      // -- the chip row carried a reserved slot for this repository's own CI that
      // no file could ever fill (Z-296). Read the path column for it, falling
      // back to the name exactly as the `path:` token does on an index.json that
      // predates the column.
      const pathIdx = col.path !== undefined ? col.path : col.name;
      const path = resolveString(row[pathIdx]).toLowerCase();
      if (SPECIAL_NAMES.has(name)) specials.set(name, (specials.get(name) || 0) + 1);
      else if (path.startsWith(WORKFLOW_DIR)) specials.set(path, (specials.get(path) || 0) + 1);
    }
  }

  const toChips = (map, queryFor) =>
    [...map.entries()]
      .sort((a, b) => b[1] - a[1])
      .map(([key, count]) => ({ label: key, count, query: queryFor(key) }));

  return {
    languages: toChips(languages, (key) => `lang:${key}`),
    archetypes: toChips(archetypes, (key) => `archetype:${key}`),
    // A workflow chip is named by its path, so it has to be QUERIED by its path:
    // `name:.github/workflows/pages-vllm.yml` can never match, because a name is
    // a bare filename. Every other special is still a bare filename, still `name:`.
    specials: toChips(specials, (key) => (key.startsWith(WORKFLOW_DIR) ? `path:${key}` : `name:${key}`)),
  };
}
