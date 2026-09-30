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
 * at bit 0. The emitter is authoritative: a bit it adds is legal here before
 * this map has caught up, so nothing below asserts the two agree -- a word
 * missing here simply matches nothing, as an unknown `is:` word always has.
 * If the two ever disagree, the Python name wins.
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
 */
export const FLAG_ALIASES = { codeviolation: 'codes' };

// `is:` words that read a numeric column rather than a flag bit.
const DERIVED = {
  debt: { column: 'debt', test: (v) => v > 0 },
  todo: { column: 'debt', test: (v) => v > 0 },
  warming: { column: 'trend', test: (v) => v > 0 },
  cooling: { column: 'trend', test: (v) => v < 0 },
  deep: { column: 'depth', test: (v) => v >= 5 },
  zombie: { column: 'zombie', test: (v) => v > 0 },
};

// Numeric comparisons: `loc>500`, `cx>=15`, `fanin>10`. The key is the query
// word, the value the index.json column it reads. A column an older index.json
// does not carry reads as "no value": the clause is false for every row, so
// the query returns an empty result instead of throwing.
const NUMERIC = {
  loc: 'loc', age: 'age', heat: 'heat', cx: 'cx', complexity: 'cx', fanin: 'fanin', fanout: 'fanout', delta: 'delta',
  impact: 'impact', fixes: 'fixes', trend: 'trend', debt: 'debt', todo: 'debt', depth: 'depth',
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
  imports: 'files that import this path, e.g. imports:analyzer/health.py',
  importedby: 'files that this path imports, e.g. importedby:zion.py',
  'testfloors~': 'a top-level definition in the file, e.g. testfloors~:parse_query',
  symbol: 'the same as testfloors~:, the shorter spelling',
  loc: 'logical lines: loc>500',
  age: 'days since the file was created: age<30',
  heat: 'recency-weighted activity score, 0-1: heat>0.8',
  cx: 'cyclomatic complexity of the busiest definition: cx>=15',
  complexity: 'the same as cx',
  fanin: 'files that import this one: fanin>10',
  fanout: 'files this one imports: fanout>5',
  delta: 'logical lines changed since the last build: delta>50',
  impact: 'transitive importers, the blast radius: impact>0',
  fixes: 'commits whose subject says this was a fix: fixes>3',
  trend: 'activity this quarter against the one before: trend>0',
  debt: 'debt markers (TODO/FIXME/HACK/XXX) counted in comments: todo>2',
  todo: 'the same as debt',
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
  'is:downtown': 'one of the most central 5% of files',
  'is:soletenant': 'one author wrote 90% or more of it',
  'is:hotspot': 'in the top 5% by commit frequency times size',
  'is:oversized': 'in the top 5% by lines, and 400+ of them',
  'is:orphan': 'nothing imports it, and it has not changed in six months',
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
  'is:debt': 'a file with at least one debt marker',
  'is:todo': 'the same as is:debt',
  'is:codes': 'breaks a limit in the layering rules (.zion/rules.json)',
  'is:codeviolation': 'the same as is:codes -- an accepted spelling, not a second bit',
  'is:defect': 'its fix commits match the repository\'s own defect pattern',
  'is:rising': 'a hotspot that is getting busier',
  'is:hub': 'top decile for both imports in and imports out',
  'is:clone': 'shares a copied block of code with another file',
  'is:hiddencoupling': 'changes in the same commits as a file it does not import',
  'is:warming': 'more active this quarter than the one before',
  'is:cooling': 'less active this quarter than the one before',
  'is:deep': 'five or more import hops from the entry points',
  'is:zombie': 'old, reached by nothing, and untested',
  'is:revertheavy': 'a quarter of this file\'s commits took the change back',
  'is:solefloor': 'the whole file is one top-level function, class, heading or cell',
  OR: 'OR joins alternatives; every other term is ANDed',
  '-': 'a leading - negates the term before it',
};

/** Column-index lookup built once from the manifest's declared column order. */
export function columnIndex(indexColumns) {
  const lookup = {};
  (indexColumns || []).forEach((name, i) => {
    lookup[name] = i;
  });
  return lookup;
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
    const idx = context.col[NUMERIC[field.toLowerCase()]];
    predicate = (row) => {
      if (idx === undefined) return false;
      const cell = Number(row[idx]) || 0;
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
    if (key === 'is' && DERIVED[value]) {
      const { column, test } = DERIVED[value];
      const idx = context.col[column];
      predicate = (row) => idx !== undefined && test(Number(row[idx]) || 0);
    } else if (key === 'is') {
      const found = flagBit(value);
      predicate = (row) => {
        if (!found) return false;
        const idx = context.col[found.column];
        return idx !== undefined && (row[idx] & found.bit) !== 0;
      };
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
    } else {
      predicate = () => false;
    }
  } else if (body) {
    // A bare word matches the test/doc/binary/etc. shorthand, or falls back to
    // a case-insensitive substring match on the (resolved) file name.
    const found = flagBit(body.toLowerCase());
    const nameIdx = context.col.name;
    predicate = (row) => {
      if (found) {
        const idx = context.col[found.column];
        if (idx !== undefined && (row[idx] & found.bit) !== 0) return true;
      }
      if (nameIdx === undefined) return false;
      return context.resolveString(row[nameIdx]).toLowerCase().includes(body.toLowerCase());
    };
  } else {
    predicate = () => true;
  }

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
  const context = { col: columnIndex(indexColumns), resolveString, resolveExt, ...extra };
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
  return (row) => live.some((clauses) => clauses.every((clause) => clause(row)));
}

/** Run a compiled predicate over the whole index, returning matching ids and a summary. */
export function runQuery(rows, predicate, indexColumns) {
  const col = columnIndex(indexColumns);
  const idIdx = col.id ?? 0;
  const districtIdx = col.district ?? 1;
  const locIdx = col.loc;
  const matches = predicate ? rows.filter(predicate) : rows;
  const ids = new Set(matches.map((row) => row[idIdx]));
  const districts = new Set();
  let loc = 0;
  for (const row of matches) {
    districts.add(row[districtIdx]);
    if (locIdx !== undefined) loc += Number(row[locIdx]) || 0;
  }
  return { ids, count: matches.length, districts: districts.size, loc };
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
      if (SPECIAL_NAMES.has(name) || name.startsWith('.github/workflows/')) {
        specials.set(name, (specials.get(name) || 0) + 1);
      }
    }
  }

  const toChips = (map, queryFor) =>
    [...map.entries()]
      .sort((a, b) => b[1] - a[1])
      .map(([key, count]) => ({ label: key, count, query: queryFor(key) }));

  return {
    languages: toChips(languages, (key) => `lang:${key}`),
    archetypes: toChips(archetypes, (key) => `archetype:${key}`),
    specials: toChips(specials, (key) => `name:${key}`),
  };
}
