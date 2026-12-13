/**
 * The inspector: pick a building, a folder or a district and read what it is.
 *
 * Every number comes from the analysis, never guessed in the browser, and every
 * number is *explained*: the panel says what the thing you clicked is made of
 * ("2 floors = 2 top-level definitions: parse, Walker"), who built it and who
 * last worked on it, how busy it is, and -- in "Architect's notes" -- the one
 * or two things an architect would change about it, each with the rule that
 * raised it. Fields whose metric family was switched off by the confidence
 * rules say so instead of rendering a meaningless zero.
 */

import { archetypeLabel } from './city.js';

export function formatBytes(value) {
  if (value === null || value === undefined) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  let size = value;
  let unit = 0;
  while (size >= 1024 && unit < units.length - 1) {
    size /= 1024;
    unit++;
  }
  return unit === 0 ? `${size} B` : `${size.toFixed(1)} ${units[unit]}`;
}

const plural = (n, one, many = /(s|sh|ch|x)$/.test(one) ? `${one}es` : `${one}s`) => `${Number(n || 0).toLocaleString()} ${n === 1 ? one : many}`;
const pct = (value) => `${Math.round((value || 0) * 100)}%`;

/** "about 3 months" for a day count, never "93.4 days". */
export function humanDays(days) {
  const d = Math.max(0, Math.round(days || 0));
  if (d < 1) return 'the same day';
  if (d < 14) return plural(d, 'day');
  if (d < 60) return `${Math.round(d / 7)} weeks`;
  if (d < 730) return `${Math.round(d / 30.4)} months`;
  return `${(d / 365).toFixed(1)} years`;
}

/** "3 months before the latest commit", or "on the day of the latest commit". */
function beforeHead(days) {
  return Math.round(days || 0) < 1
    ? 'on the day of the repository’s latest commit'
    : `${humanDays(days)} before the repository’s latest commit`;
}

/** What each form is, in a sentence, for the "What you're looking at" line. */
const FORM_MEANING = {
  tower: 'a tower: taller than three quarters of the code files',
  slab: 'a slab: mid-height, the working stock of the city',
  warehouse: 'a warehouse: a low, broad file',
  park: 'a park: test code is green space, not towers',
  silo: 'a silo: a data file, height counts rows',
  monument: 'a monument: a binary artefact with no source to read',
  town_hall: 'a town hall: this folder’s README, its public notice board',
  ruin: 'a ruin: a file the repository ignores (--include-noise)',
};

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  Object.assign(node, props);
  for (const child of [].concat(children)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(typeof child === 'string' ? document.createTextNode(child) : child);
  }
  return node;
}

/** A labelled value with an optional plain-language gloss beneath it. */
function fact(label, value, gloss) {
  return el('div', { className: 'insp-fact' }, [
    el('span', { className: 'insp-label', textContent: label }),
    el('span', { className: 'insp-value', textContent: value }),
    gloss ? el('span', { className: 'insp-gloss', textContent: gloss }) : null,
  ]);
}

function section(title, children, open = true) {
  const details = el('details', { className: 'insp-section', open });
  details.append(el('summary', { textContent: title }));
  for (const child of children) if (child) details.append(child);
  return details;
}

function sparkline(activity) {
  if (!activity || !activity.length || !activity.some((v) => v > 0)) return null;
  const max = Math.max(1, ...activity);
  const bars = activity
    .slice()
    .reverse()
    .map((value) =>
      el('span', {
        className: 'spark-bar',
        title: `${value} commit${value === 1 ? '' : 's'}`,
        style: `height:${Math.max(2, Math.round((value / max) * 24))}px`,
      })
    );
  return el('div', { className: 'insp-spark' }, [
    el('div', { className: 'sparkline' }, bars),
    el('span', { className: 'insp-gloss', textContent: 'commits per month, oldest → newest (24 months)' }),
  ]);
}

/** A horizontal stacked bar: `[{label, value, colour}]`, with a legend under it. */
function shareBar(parts, caption) {
  const total = parts.reduce((sum, p) => sum + (p.value || 0), 0);
  if (!total) return null;
  const bar = el('div', { className: 'insp-bar' });
  const legend = el('div', { className: 'insp-bar-legend' });
  for (const part of parts) {
    if (!part.value) continue;
    const width = (part.value / total) * 100;
    bar.append(el('span', { style: `width:${width.toFixed(2)}%;background:${part.colour}`, title: `${part.label}: ${Math.round(width)}%` }));
    legend.append(el('span', {}, [el('i', { style: `background:${part.colour}` }), `${part.label} ${Math.round(width)}%`]));
  }
  return el('div', { className: 'insp-share' }, [bar, legend, caption ? el('span', { className: 'insp-gloss', textContent: caption }) : null]);
}

const SHARE_COLOURS = ['#b28ad6', '#56b4e9', '#e69f00', '#3ddc84', '#f0e442', '#8a8f99'];

/** Two aligned monthly series, oldest to newest: bars for commits, dots for people. */
function trendChart(commits, people) {
  if (!commits || !commits.some((v) => v > 0)) return null;
  const max = Math.max(1, ...commits);
  const maxPeople = Math.max(1, ...(people || [0]));
  const bars = commits.slice().reverse().map((value, i) => {
    const month = commits.length - 1 - i;
    const who = people && people.length ? people[month] : null;
    const bar = el('span', {
      className: 'spark-bar',
      title: `${value} commit${value === 1 ? '' : 's'}${who !== null ? ` by ${who} ${who === 1 ? 'person' : 'people'}` : ''}, ${month} month${month === 1 ? '' : 's'} ago`,
      style: `height:${Math.max(2, Math.round((value / max) * 24))}px`,
    });
    if (who) bar.append(el('i', { className: 'spark-dot', style: `bottom:${Math.round((who / maxPeople) * 24) + 2}px` }));
    return bar;
  });
  return el('div', { className: 'insp-spark' }, [
    el('div', { className: 'sparkline trend' }, bars),
    el('span', {
      className: 'insp-gloss',
      textContent: people && people.length
        ? 'bars: commits per month; dots: distinct people active that month (oldest → newest)'
        : 'commits per month, oldest → newest (24 months)',
    }),
  ]);
}

/** A row of flyable file links. */
function fileLinks(ids, pathForId, limit = 8) {
  if (!ids || !ids.length) return null;
  const list = el('div', { className: 'insp-links' });
  for (const id of ids.slice(0, limit)) {
    const link = el('button', { type: 'button', className: 'insp-link', textContent: (pathForId && pathForId(id)) || `building ${id}`, title: 'fly there' });
    link.dataset.fly = String(id);
    list.append(link);
  }
  if (ids.length > limit) list.append(el('span', { className: 'insp-gloss', textContent: `+ ${ids.length - limit} more` }));
  return list;
}

/**
 * The badges for every prop standing on or around a building, each with why
 * it is there -- the legend, answered for this one building.
 *
 * Every badge also carries the CLAIM it states, as a fourth field: a key
 * shared with any later section that would say the same thing. The signs are
 * rendered first and are the canonical statement for a badge-level claim, so
 * a lower section that registers the same key prints a named pointer to the
 * sign instead of the number a second time. That is the whole of the
 * duplicate-proofing: a repeat has to be declared as a repeat, here, to exist
 * -- there is no second place where a claim can be stated by accident.
 */
function signsFor(b, flags, source) {
  const signs = [];
  if (flags.churn && b.topChurn) signs.push(['Crane', 'in the top 10% of recent change: under active construction', 'crane']);
  else if (flags.churn && b.heat > 0) {
    const tier = b.heat > 0.85 ? 'red' : b.heat > 0.65 ? 'amber' : 'grey';
    signs.push([`${tier[0].toUpperCase()}${tier.slice(1)} beacon`, `recent activity above ${pct(b.heat - 0.01)} of changed files`, 'beacon']);
  }
  if (flags.age && b.isNew) signs.push(['Scaffolding', 'first committed in the newest slice of the repository’s life', 'new']);
  if (flags.centrality && b.downtown) signs.push(['Antenna & glass', 'downtown: among the most central 5% of ranked code files (3-file floor on small repositories)', 'downtown']);
  if (flags.knowledge && b.knowledgeRisk) signs.push(['Red flag', 'its main author has not committed in six months', 'risk']);
  else if (flags.authorship && b.soleTenant) signs.push(['Corner flag', `bus factor 1: ${mainAuthorName(b, source)} wrote ≥ 90% of it`, 'flag', 'bus-factor-1']);
  if (flags.hotspots && b.isHotspot) signs.push(['Hazard barriers', `hotspot #${b.hotspotRank}: big and constantly changing`, 'hot']);
  if (b.oversized) signs.push(['Buttresses', 'oversized: top 5% by lines and 400+ lines', 'heavy']);
  if (flags.imports && b.orphan) signs.push(['Boarded up', 'nothing imports it (including tests and vendored) and it has sat still for 6+ months', 'vacant']);
  if (flags.imports && b.cycle) signs.push(['Pennant', `part of an import cycle of ${b.cycleSize} files`, 'cycle']);
  if (flags.layering && b.violations) signs.push(['No-entry sign', `${plural(b.violations, 'import')} against the layering`, 'risk']);
  if (flags.tests && b.untestedRisk) signs.push(['Traffic cones', 'risky and no test is linked to it', 'hot']);
  if (flags.complexity && b.braced) signs.push(['Cross-bracing', `one function has ${b.braceComplexity} decision points`, 'heavy']);
  if (flags.codeowners && b.ownerDrift) signs.push(['Owner notice', 'CODEOWNERS names people who do not write it', 'flag']);
  if (flags.defects && b.bugprone) signs.push(['Smoke', `bug-prone: ${b.fixCommits} of its ${b.commits} commits say they fix it`, 'hot']);
  if (flags.defects && b.isDefect) signs.push(['Warning lamp', `defect-prone: ${pct(b.fixRatio)} of its ${plural(b.commits, 'commit')} are fixes`, 'risk']);
  if (flags.hubs && b.isHub) signs.push(['Steel collar', 'a hub: widely imported (including tests and vendored) and importing widely', 'heavy']);
  if (flags.debt && b.debt) signs.push(['Potholes', `${plural(b.debt, 'debt marker')} (TODO / FIXME / HACK / XXX) in its comments`, 'heavy', 'debt']);
  if (flags.trend && b.risingHotspot) signs.push(['Rising hotspot', 'a hotspot that got busier this quarter', 'hot']);
  if (flags.clones && b.cloneOf && b.cloneOf.length) signs.push(['Twin', `shares copied code with ${plural(b.cloneOf.length, 'other file')}`, 'cycle', 'clones']);
  if (flags.hiddenCoupling && b.hiddenCoupling && b.hiddenCoupling.length) signs.push(['Hidden coupling', `changes with ${plural(b.hiddenCoupling.length, 'file')} in other folders that it never imports`, 'cycle', 'hidden-coupling']);
  if (flags.codes && b.codeViolations && b.codeViolations.length) signs.push(['Code notice', `breaks ${plural(b.codeViolations.length, 'declared building code')}`, 'risk', 'codes']);
  if (flags.delta && b.delta) signs.push(['Survey stake', `${b.delta} since the baseline${b.locDelta ? ` (${b.locDelta > 0 ? '+' : ''}${b.locDelta.toLocaleString()} ${b.locUnit === 'rows' ? 'rows' : 'lines'})` : ''}`, 'new']);
  // The three signals the analyzer computes last. Each one is phrased as a
  // count off this building's own record rather than as a pass/fail against a
  // threshold the browser does not carry, so a building just under the
  // analyzer's cut still reads as what it is.
  if (flags.age && flags.imports && flags.tests && b.zombie) {
    signs.push(['Zombie', 'old, nothing imports it (excluding tests and vendored), no test covers it and nothing starts there: kept out of habit', 'vacant', 'zombie']);
  }
  // One claim, one sign. `Reverse gear` counts the commits and `Hoarding` rates
  // them, so when both fire they were the same fact with two sentences; the
  // counted one wins and the ratio-only threshold still stands on its own for
  // the buildings with no reverted commit at all.
  if (flags.defects && b.revertCommits) {
    signs.push(['Reverse gear', `${plural(b.revertCommits, 'commit')} took the change back: ${pct(b.revertRatio || 0)} of its ${plural(b.commits, 'commit')}`, 'risk', 'reverts']);
  } else if (flags.defects && b.revertRatio >= 0.33) {
    signs.push(['Hoarding', `${pct(b.revertRatio)} of its ${plural(b.commits, 'commit')} took the change back`, 'risk', 'reverts']);
  }
  if (flags.authorship && b.authorCount > 1 && b.ownershipGini >= 0.6) {
    // The holder's name moves up here from the Structure row this sign
    // replaces. The share does not: "Main owner" in People already states it,
    // and a number stated in two places is the defect this sign exists to fix.
    signs.push(['One name on the deed', `ownership is concentrated: Gini ${(b.ownershipGini || 0).toFixed(2)} across ${plural(b.authorCount, 'author')} (0 would be an even split); ${mainAuthorName(b, source)} holds the deed`, 'flag', 'ownership-spread']);
  }
  return signs;
}

/** A building's main author by name, or the neutral form while the city is locked. */
function mainAuthorName(b, source) {
  const name = b.author >= 0 && source ? source.s(b.author) : '';
  return name || 'one author';
}

/**
 * How many debt markers a building's report will name. Each one costs a
 * `source.s()` string-table lookup, and a file with four hundred of them
 * resolved every one of them and pushed the rest of the panel out of sight, so
 * the list is capped and the surplus is counted in a line the reader sees.
 * Exported so the self-test can assert the cap rather than a literal.
 */
export const DEBT_MARKER_CAP = 12;

/**
 * Z-301: a row that keeps its topic but names the sign already holding its
 * number, instead of printing the same number a second time. `claim` is what
 * the row was going to measure and `rest` what only this row still knows (which
 * files, which rules, what to do about it), so a pointer never costs the reader
 * something the row had. The two are joined with a semicolon rather than a full
 * stop because `rest` is a clause, not a new sentence.
 */
function pointsAt(label, sign, claim, rest) {
  return fact(
    label,
    'see above',
    `the “${sign}” sign above already states this ${claim}, so it is not printed twice here; ${rest}`
  );
}

// Every signal name `analyzer/history.py::SIGNALS` can put in a grade's "why"
// list. It is append-only, and a name missing here is printed raw in the grade
// breakdown, so this table has to stay a superset of it.

// ---------------------------------------------------------------------------
// Z-311: the text digest -- the city's own claims, as a document.
//
// A canvas is a picture of numbers. Anyone who cannot see it, or who is reading
// this page with a screen reader and no visual sense of a skyline, is left with
// whatever the panel happens to have open. This builds the same claims as a
// linear document: what the repository is, where to start in it, what is worst,
// which folders it stands on, and what every legend entry means and how many
// files it counted.
//
// It is built entirely from what is already in `source`: the manifest, the
// string table, and the index main.js has already fetched. Nothing here awaits
// a load that has not happened, so mounting the digest cannot add a request, and
// it adds no dependency: plain elements, a real table with a caption, and
// headings in the order a reader would meet them.
// ---------------------------------------------------------------------------

/**
 * Which key `manifest.review.totals` counts a legend entry under. Ids that are
 * absent are not counted here and say so, rather than showing a zero the
 * analyzer never measured -- a fabricated 0 is a one-entry scale drawn from
 * nothing.
 */
const LEGEND_COUNT_KEY = {
  hotspots: 'hotspots', oversized: 'oversized', orphans: 'orphans', cycles: 'cycles',
  knowledge: 'knowledge', untested: 'untested', complexity: 'complexity',
  violations: 'violations', codeowners: 'drift', impact: 'impact', bugprone: 'bugprone',
  debt: 'debt', codes: 'codes', defects: 'defects', hubs: 'hubs',
  hidden_coupling: 'hiddenCoupling', clones: 'clones', rising: 'rising',
};

/** The shortlist in `manifest.review`, worst first, with a human name each. */
const REVIEW_SIGNALS = [
  ['hotspots', 'hotspots', 'large and constantly changing'],
  ['oversized', 'oversized', 'in the top 5% by lines'],
  ['untested', 'untested', 'risky, with no linked test'],
  ['violations', 'violations', 'importing against the layering'],
  ['bugprone', 'bugprone', 'most of whose commits are fixes'],
  ['hiddenCoupling', 'hiddenCoupling', 'changing with another folder, no import either way'],
  ['debt', 'debt', 'with TODO / FIXME / HACK comments'],
  ['complexity', 'complexity', 'with a definition of 15+ decision points'],
  ['impact', 'impact', 'reached by many other files (excluding tests and vendored)'],
  ['hubs', 'hubs', 'widely imported (including tests and vendored) and importing widely'],
  ['knowledge', 'knowledge', 'whose main author has left'],
  ['orphans', 'orphans', 'not imported (including tests and vendored) and long untouched'],
  ['codes', 'codes', 'over a limit in .zion/rules.json'],
  ['clones', 'clones', 'sharing a long copied block'],
  ['drift', 'drift', 'whose CODEOWNERS names people who do not write it'],
  ['defects', 'defects', 'unusually often fixed'],
  ['cycles', 'cycles', 'inside an import cycle'],
];

/** One blind line the analyzer printed, verbatim, with no id to match it by. */
function blindLines(source) {
  const blind = (source.manifest.orientation && source.manifest.orientation.blind) || [];
  return blind.map((idx) => source.s(idx) || (source.locked ? '(locked)' : '')).filter(Boolean);
}

/**
 * Counts for the legend entries the analyzer's own shortlist does not publish,
 * read off the building records the main window already holds. `null` means
 * there is no honest count to give from what is in memory, and the entry says so
 * instead of showing a zero nobody measured. Passed in rather than fetched: see
 * `buildTextDigest`.
 */
const LEGEND_BUILDING_TEST = {
  zombie: (b) => b.zombie,
  reverts: (b) => (b.revertCommits || 0) > 0,
  sole_tenant: (b) => Boolean(b.soleTenant),
  author_tint: (b) => b.author >= 0,
  new_construction: (b) => Boolean(b.isNew),
  weathering: (b) => (b.recencyDays || 0) > 0,
  timeline: (b) => b.firstAuthor >= 0,
  delta: (b) => Boolean(b.delta),
  untested: (b) => Boolean(b.untestedRisk),
  orphans: (b) => Boolean(b.orphan),
  cycles: (b) => Boolean(b.cycle),
  complexity: (b) => Boolean(b.braced),
  violations: (b) => (b.violations || 0) > 0,
  codeowners: (b) => Boolean(b.ownerDrift),
  impact: (b) => (b.impact || 0) > 0,
  bugprone: (b) => Boolean(b.bugprone),
  defects: (b) => Boolean(b.isDefect),
  debt: (b) => (b.debt || 0) > 0,
  codes: (b) => (b.codeViolations || []).length > 0,
  clones: (b) => (b.cloneOf || []).length > 0,
  hidden_coupling: (b) => (b.hiddenCoupling || []).length > 0,
  hubs: (b) => Boolean(b.isHub),
  externals: (b) => (b.packages || []).length > 0,
  imports: (b) => (b.importsOut || 0) > 0,
  instability: (b) => b.instability >= 0,
  downtown: (b) => Boolean(b.downtown),
  churn: (b) => Boolean(b.topChurn),
  heat: (b) => (b.heat || 0) > 0,
  trend: (b) => Boolean(b.trend),
  grades: () => null,
  teams: () => null,
  plan_flows: () => null,
  district_coupling: () => null,
  district_area: () => null,
  cohesion: () => null,
  abstractness: () => null,
  main_sequence: () => null,
  height: () => null,
  footprint: () => null,
  floors: () => null,
  lit_windows: () => null,
  roads: () => null,
  regions: () => null,
  town_hall: () => null,
  parks: () => null,
  silos: () => null,
  monuments: () => null,
  skybridges: () => null,
  experts: (b) => (b.experts || []).length > 0,
};

const int = (value) => (value || 0).toLocaleString();

/**
 * The whole digest, as a detached element ready to be appended. Synchronous and
 * dependency-free: every field it needs is in the manifest and the string table,
 * and file names come from the index main.js has already loaded -- read through
 * the cache on purpose, because awaiting `source.index()` here would be a second
 * request for a file that is already in memory, and a digest that costs a fetch
 * is not a text equivalent of anything.
 *
 * Mount it anywhere in the document. The canvas should point at it: an
 * `aria-describedby` naming this element's id, or a link to it, so the digest is
 * reachable from the thing it describes.
 */
export function buildTextDigest(source, options) {
  const manifest = source.manifest || {};
  const stats = manifest.stats || {};
  const docPct = Math.round(((manifest.orientation && manifest.orientation.docCoverage) || stats.docCoverage || 0) * 100);
  // Heading levels are h3/h4, not h2/h3: the digest is mounted inside a host
  // document that already supplies the h1/h2 (index.html's h1 city name and
  // h2 panel titles), so h2 here would duplicate a sibling panel's level
  // and h3 sections under it keep the outline skip-free wherever it mounts.
  // Sizes come from hud.css classes, never the tag, so nothing moves.
  const root = el('section', { id: 'city-digest', className: 'city-digest', tabIndex: -1 });
  root.setAttribute('aria-labelledby', 'city-digest-title');
  root.append(el('h3', { id: 'city-digest-title', textContent: 'This repository as text' }));

  // The one paragraph that says what the city is, so the document is not a bare
  // list of tables. The repository's own words come first, in their own
  // paragraph: what the README claims and what the measurement says are two
  // different kinds of statement and running them together would blur them.
  const purpose = source.s((manifest.orientation && manifest.orientation.purpose) ?? -1);
  const cities = `${int(stats.fileCount)} files, ${int(stats.logicalLoc)} logical lines${stats.rowsLoc ? ` and ${int(stats.rowsLoc)} data rows` : ''}, ` +
    `${int(stats.districtCount)} folders`;
  if (purpose) root.append(el('p', { className: 'insp-lede', textContent: purpose }));
  root.append(el('p', { textContent:
    `This city holds ${cities}, and ${docPct}% of its files carry documentation. ` +
    'Everything below is the same number the three-dimensional view draws, read out of the same manifest as text.' }));

  // The index as it is already cached, for naming files. Absent is fine: the
  // counts are the claim, and the names are a convenience.
  const index = source._index || null;
  const cols = manifest.indexColumns || [];
  const at = (name) => (Array.isArray(cols) ? cols.indexOf(name) : (cols[name] ?? -1));
  const colId = at('id');
  const colPath = at('path') >= 0 ? at('path') : at('name');
  const byId = new Map();
  if (index && colId >= 0) for (const row of index) byId.set(row[colId], row);
  const nameOf = (id) => {
    const row = byId.get(id);
    if (!row || colPath < 0) return source.locked ? `building ${id}` : `building ${id}`;
    return source.locked ? `building ${id}` : (source.s(row[colPath]) || `building ${id}`);
  };

  // -- Where to start -------------------------------------------------------
  const brief = manifest.orientation || {};
  const start = el('h4', { textContent: 'Where to start' });
  root.append(start);
  const entryPoints = brief.entryPoints || [];
  const heaviest = brief.heaviest || [];
  if (entryPoints.length || heaviest.length) {
    const list = el('ol');
    const seen = new Set();
    for (const id of entryPoints.slice(0, 6)) { seen.add(id); list.append(el('li', { textContent: `${nameOf(id)} — reached by the most files (including tests and vendored importers)` })); }
    for (const id of heaviest.slice(0, 4)) {
      if (seen.has(id)) continue;
      list.append(el('li', { textContent: `${nameOf(id)} — one of the largest files here` }));
    }
    root.append(list);
    root.append(el('p', { className: 'insp-gloss', textContent:
      `${plural(entryPoints.length, 'entry point')} and ${plural(heaviest.length, 'largest file')} are named here; ` +
      'the go-to palette (Control and K) has the rest.' }));
  } else {
    root.append(el('p', { className: 'insp-gloss', textContent: 'The analyzer found no entry point and no largest-file list to name.' }));
  }

  // -- The risks, worst first ------------------------------------------------
  root.append(el('h4', { textContent: 'The risks, worst first' }));
  const risks = brief.topRisks || [];
  if (risks.length) {
    const list = el('ol');
    for (const [file, reason] of risks) {
      const why = source.s(reason) || (source.locked ? '(locked)' : 'flagged');
      list.append(el('li', { textContent: `${nameOf(file)} — ${why}` }));
    }
    root.append(list);
  } else {
    root.append(el('p', { className: 'insp-gloss', textContent: 'Nothing is ranked as a risk in this build.' }));
  }
  const who = brief.whoToAsk || [];
  if (who.length) {
    root.append(el('h4', { textContent: 'Who to ask' }));
    const list = el('ul');
    for (const [person, share] of who) {
      list.append(el('li', { textContent: `${source.s(person) || (source.locked ? '(locked)' : 'unknown')} — ${pct(share)} of the authorship` }));
    }
    root.append(list);
  }

  // -- The health shortlist --------------------------------------------------
  const review = manifest.review || {};
  const totals = review.totals || {};
  root.append(el('h4', { textContent: 'The health shortlist' }));
  const shortlist = el('dl', { className: 'detail-metrics' });
  let anySignal = false;
  for (const [key, label, why] of REVIEW_SIGNALS) {
    const listed = review[key];
    if (!Array.isArray(listed) || !listed.length) continue;
    anySignal = true;
    const total = totals[key];
    const count = typeof total === 'number' ? plural(total, 'file') : plural(listed.length, 'file');
    const names = listed.slice(0, 5).map((id) => (Array.isArray(id) ? nameOf(id[0]) : nameOf(id)));
    shortlist.append(
      el('dt', { textContent: `${label} — ${count}` }),
      el('dd', { textContent: `${why}. ${names.join('; ')}${listed.length > names.length ? `; and ${listed.length - names.length} more` : ''}.` })
    );
  }
  root.append(anySignal ? shortlist : el('p', { className: 'insp-gloss', textContent: 'No file in this build is on any health shortlist.' }));
  const blind = (manifest.orientation && manifest.orientation.blind) || [];
  if (blind.length) {
    root.append(el('p', { className: 'insp-gloss', textContent:
      `${plural(blind.length, 'measurement')} ${blind.length === 1 ? 'is' : 'are'} switched off for this repository` +
      (source.locked ? '; unlock to read which, and why.' : ':') }));
  }

  // -- The districts, as a table ---------------------------------------------
  const districts = (manifest.districts || []).slice();
  districts.sort((a, b) => (b.logicalLoc || 0) - (a.logicalLoc || 0));
  root.append(el('h4', { textContent: 'Folders' }));
  const table = el('table', { className: 'detail-table' });
  table.append(el('caption', { textContent:
    `${plural(districts.length, 'folder')}, largest first. Logical lines are code, not blank lines or comments; data rows are counted apart.` }));
  const head = el('tr');
  for (const heading of ['Folder', 'Files', 'Logical lines', 'Documented', 'Grade', 'Imports in (design, excluding tests and vendored)', 'Imports out (design, excluding tests and vendored)', 'Cohesion', 'Tests', 'Debt markers']) {
    head.append(el('th', { scope: 'col', textContent: heading }));
  }
  table.append(el('thead', {}, [head]));
  const body = el('tbody');
  for (const d of districts) {
    const row = el('tr');
    // The depth is part of the name a reader is looking up, so it goes in the
    // name cell rather than in a column of its own: a row header that reads
    // "viewer/js/parts (level 2)" is one thing to hear.
    row.append(el('th', { scope: 'row', textContent: `${source.districtLabel(d)} (level ${d.level || 0})` }));
    row.append(el('td', { textContent: int(d.buildings) }));
    row.append(el('td', { textContent: int(d.logicalLoc) }));
    row.append(el('td', { textContent: d.documented === undefined ? '—' : `${int(d.documented)} of ${int(d.buildings)}` }));
    row.append(el('td', { textContent: d.grade || '—' }));
    row.append(el('td', { textContent: d.ca === undefined ? '—' : String(d.ca) }));
    row.append(el('td', { textContent: d.ce === undefined ? '—' : String(d.ce) }));
    row.append(el('td', { textContent: d.cohesion === -1 ? 'island' : d.cohesion === undefined ? '—' : pct(d.cohesion) }));
    row.append(el('td', { textContent: d.sourceFiles ? `${int(d.testedFiles)} of ${int(d.sourceFiles)}` : '—' }));
    row.append(el('td', { textContent: d.debt === undefined ? '—' : String(d.debt) }));
    body.append(row);
  }
  table.append(body);
  root.append(table);

  // -- The legend, with its counts -------------------------------------------
  root.append(el('h4', { textContent: 'Legend' }));
  const off = blindLines(source);
  root.append(el('p', { className: 'insp-gloss', textContent:
    'Every shape and colour the city draws, what it measures, and how many files it counted here. ' +
    (off.length
      ? 'An entry marked off is off with the analyzer’s own reason, listed at the end.'
      : 'Every entry is switched on for this repository.') }));
  // Counts the analyzer's shortlist does not publish, counted here off the
  // building records the main window already holds -- no fetch, and a real
  // number rather than a zero the analyzer never measured.
  const buildings = (options && options.buildings) || null;
  const legend = el('dl', { className: 'detail-metrics' });
  let group = null;
  for (const entry of manifest.legend || []) {
    const name = entry.group || 'Other';
    if (name !== group) {
      group = name;
      legend.append(el('dt', { className: 'insp-signgroup', textContent: group }));
      legend.append(el('dd', { textContent: '' }));
    }
    let said;
    if (entry.enabled === false) {
      said = 'off — the reason is at the end of this list';
    } else {
      const key = LEGEND_COUNT_KEY[entry.id];
      const total = key ? totals[key] : undefined;
      const test = buildings ? LEGEND_BUILDING_TEST[entry.id] : null;
      if (typeof total === 'number') {
        said = plural(total, 'file');
      } else if (test) {
        // A test that answers `null` for any building has no honest count to
        // give -- a "0 files" line here would be a number nobody measured, so
        // the entry says it is not counted instead.
        let n = 0;
        let honest = true;
        for (const b of buildings) {
          const v = test(b);
          if (v === null) { honest = false; break; }
          if (v) n++;
        }
        said = honest ? plural(n, 'file') : 'not counted in this build';
      } else {
        said = 'not counted in this build';
      }
    }
    legend.append(
      el('dt', { textContent: entry.label || entry.id }),
      el('dd', { textContent: `${said}. ${entry.description || ''}`.trim() })
    );
  }
  root.append(legend);
  if (off.length) {
    root.append(el('h4', { textContent: 'What this repository cannot measure' }));
    root.append(el('p', { className: 'insp-gloss', textContent:
      `${plural(off.length, 'measurement')} ${off.length === 1 ? 'is' : 'are'} switched off for this repository, so the city draws nothing for ${off.length === 1 ? 'it' : 'them'}. Each line below is the analyzer's own reason.` }));
    const list = el('ul');
    for (const line of off) list.append(el('li', { textContent: line }));
    root.append(list);
  }
  return root;
}

const SIGNAL_NAMES = {
  hotspot: 'hotspots', defect: 'defect-prone', cycle: 'import cycles', violation: 'layering violations',
  untested: 'untested risk', knowledge: 'owner gone', rising: 'rising hotspots', oversized: 'oversized',
  hub: 'hubs', clone: 'copied code', hiddencoupling: 'hidden coupling', orphan: 'possible dead code',
  drift: 'CODEOWNERS drift', bugprone: 'bug-prone', codes: 'building codes',
};

/**
 * A folder's health grade (analyzer/grades.py): the letter, the score, which
 * way it moved since the baseline, and which signals cost the points.
 */
export function gradeFact(target) {
  if (!target || !target.grade) return null;
  const badge = el('span', { className: `grade-badge grade-${target.grade}`, textContent: target.grade });
  const moved = target.baselineGrade && target.baselineScore >= 0 ? target.score - target.baselineScore : 0;
  const trend = target.baselineGrade
    ? el('span', {
      className: `grade-trend ${moved > 0.5 ? 'better' : moved < -0.5 ? 'worse' : ''}`,
      textContent: moved > 0.5 ? `▲ from ${target.baselineGrade}` : moved < -0.5 ? `▼ from ${target.baselineGrade}` : `= ${target.baselineGrade} at the baseline`,
    })
    : null;
  const item = el('div', { className: 'insp-fact' }, [
    el('span', { className: 'insp-label', textContent: 'Health grade' }),
    el('span', { className: 'insp-value' }, [badge, ` ${Math.round(target.score)} / 100`, trend]),
    el('span', {
      className: 'insp-gloss',
      textContent: target.gradeWhy && target.gradeWhy.length
        ? 'points lost to each signal, weighted by the square root of each file\'s lines:'
        : 'none of its code carries a health signal',
    }),
  ]);
  if (target.gradeWhy && target.gradeWhy.length) {
    item.append(el('ul', { className: 'grade-why' }, target.gradeWhy.slice(0, 6).map(([signal, points]) =>
      el('li', {}, [el('span', { textContent: SIGNAL_NAMES[signal] || signal }), el('span', { textContent: `−${points}` })])
    )));
  }
  return item;
}

export class Inspector {
  constructor(source) {
    this.source = source;
    this.panel = document.getElementById('inspector');
    this.title = document.getElementById('inspector-title');
    this.pathEl = document.getElementById('inspector-path');
    this.metrics = document.getElementById('inspector-metrics');
    this.floorsEl = document.getElementById('inspector-floors');
    this.hint = document.getElementById('inspector-source-hint');
    this.openDetail = document.getElementById('inspector-open-detail');
    this.selected = null;
    // Set by main.js: building id -> repository path (for cycle members and
    // co-changed files), building id -> the id of the district it stands in,
    // and a way to fly to a building by id. Both resolvers are declared here
    // rather than read opportunistically further down: an undeclared property
    // read three sections later is a wire nothing can see, and a wire nothing
    // can see is a feature that is off with no error and no reason on screen.
    // main.js holds the only index that can answer either question, so the
    // resolvers are set, not recomputed here -- a second copy of
    // `columnIndex(...)` + `indexRowById()` would be a second place to drift.
    this.pathForId = null;
    this.districtForId = null;
    this.onFly = null;
    // Also set by main.js: import edges (facets.js::edgeMaps), the reader's
    // notes (notes.js), a way to open another district, and a hook that hears
    // every selection change so the overlay and the focus fade can follow it.
    this.edges = null;
    this.notes = null;
    this.onDistrict = null;
    this.onSelect = null;
    document.getElementById('inspector-close').addEventListener('click', () => this.hide());
    if (this.openDetail) {
      this.openDetail.addEventListener('click', () => this._openDetailWindow());
    }
    this.metrics.addEventListener('click', (event) => {
      const link = event.target.closest('[data-fly]');
      if (link && this.onFly) this.onFly(Number(link.dataset.fly));
      const folder = event.target.closest('[data-district]');
      if (folder && this.onDistrict) this.onDistrict(Number(folder.dataset.district));
    });
    // The metrics stopper keeps keystrokes inside the notes from reaching the
    // global shortcuts -- and lets Esc through (#13). Esc from the note field
    // bubbles to the one Escape ladder in main.js (`closeTopEscapeLayer`),
    // which owns closing: with the detail overlay stacked over this panel, one
    // Esc must close the overlay only and leave the inspector open beneath it
    // (and the reverse for the other stacks). A second, inspector-local Esc
    // site on the same keydown closed both layers at once -- the window
    // listener that used to sit here, plus the ladder, both fired -- so this
    // stopper now exempts Escape and this file has NO window listener of its
    // own. The ladder reaches the inspector exactly as `hide()` does; its
    // wrapper (`wireInspectorAccessibility`) restores the opener's focus.
    this.metrics.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') return;
      event.stopPropagation();
    });
  }

  /**
   * Has a sign higher up this panel already stated `claim`? The signs list is
   * the legend answered for one subject, so it is the canonical statement for
   * anything it badges; a lower section that would repeat it asks here first.
   * An unregistered claim is stated, which keeps the guard from ever costing the
   * reader a measurement -- a duplicate has to be declared to be prevented.
   */
  _saidBy(claim) {
    if (!claim) return false;
    const stated = this._stated || (this._stated = new Set());
    if (stated.has(claim)) return true;
    stated.add(claim);
    return false;
  }

  /** Has `claim` been stated on this panel already? Asks without claiming it. */
  _alreadyStated(claim) {
    return Boolean(claim && this._stated && this._stated.has(claim));
  }

  hide() {
    const was = this.selected;
    this.panel.hidden = true;
    this.selected = null;
    this._floorToken = null;
    if (was && this.onSelect) this.onSelect(null);
  }

  _announce() {
    if (this.onSelect) this.onSelect(this.selected);
  }

  /**
   * Open the detail window for whatever is currently selected.
   *
   * `onOpenDetail`, when set by main.js, takes precedence: a single-file
   * build has no second HTML document to link to (`file://` cannot navigate
   * between two local documents reliably either), so main.js wires this to
   * the same in-page overlay `detail.js` renders for the multi-file case.
   * Otherwise this falls back to a real new-tab navigation to detail.html.
   */
  _openDetailWindow() {
    if (!this.selected || this.selected.kind === 'region') return;
    const id = this.selected.kind === 'building' ? this.selected.building.id : this.selected.district.id;
    if (typeof this.onOpenDetail === 'function') {
      this.onOpenDetail(this.selected.kind, id);
      return;
    }
    const query = this.selected.kind === 'building' ? `?b=${id}` : `?d=${id}`;
    window.open(`detail.html${query}`, '_blank');
  }

  _name(index) {
    const name = index >= 0 ? this.source.s(index) : '';
    return name || (this.source.locked ? '(locked)' : 'unknown');
  }

  showBuilding(building) {
    this.selected = { kind: 'building', building };
    const source = this.source;
    const b = building;
    const flags = source.manifest.flags || {};
    this.panel.hidden = false;
    this.title.textContent = source.label(b) || source.s(b.path);
    this.pathEl.textContent = source.locked ? '(locked)' : source.s(b.path);
    if (this.openDetail) this.openDetail.hidden = false;
    this.metrics.innerHTML = '';
    this.floorsEl.innerHTML = '';
    // A fresh panel owns the document now. Anything still awaiting data from a
    // previous render compares this token before it writes, which is the only
    // thing that stops a late row landing in a container the next render has
    // already detached. Re-selecting the same building object is a new panel,
    // so the token changes there too -- the building is the same, the DOM is not.
    this._panelToken = {};

    const isData = b.rows !== null && b.rows !== undefined;
    const language = source.s(b.language);

    // -- What you're looking at ------------------------------------------------
    const signs = signsFor(b, flags, source);
    const overview = [
      el('p', {
        className: 'insp-lede',
        textContent:
          `${language ? `${language[0].toUpperCase()}${language.slice(1)} file` : 'A file'}, drawn as ` +
          `${FORM_MEANING[b.archetype] || archetypeLabel(b.archetype)}.`,
      }),
    ];
    if (signs.length) {
      overview.push(
        el('ul', { className: 'insp-signs' },
          signs.map(([name, why, kind]) =>
            el('li', { className: `sign-${kind}` }, [el('strong', { textContent: name }), ` — ${why}`])
          ))
      );
    } else {
      overview.push(el('p', { className: 'insp-gloss', textContent: 'No construction or health markers: a quiet, ordinary building.' }));
    }
    this.metrics.append(section('What you’re looking at', overview));

    // The signs are rendered first, so they own every claim they state: the
    // registry below is the set of claims already on screen, and the rest of the
    // panel asks it before printing a number. See `pointsAt`.
    this._stated = new Set(signs.map((sign) => sign[3]).filter(Boolean));

    // -- Reading the structure ----------------------------------------------
    const w = b.width || 0;
    const d = b.depth || 0;
    const floorsFact = fact(
      'Floors',
      isData ? '—' : plural(b.floors, 'floor'),
      isData
        ? 'data files have no floors: a silo holds rows, not definitions'
        : b.floors
          ? `one floor per function, class, heading or cell -- one row of windows each`
          : 'no definitions were found: a single open hall'
    );
    const structure = [
      isData
        ? fact('Height', `${Math.round(b.height || 0)} m`, `${(b.rows || 0).toLocaleString()} rows of data — a silo’s height is its row count`)
        : fact(
            'Height',
            `${Math.round(b.height || 0)} m`,
            `${(b.loc || 0).toLocaleString()} logical lines. Height grows with √lines; blank lines and comments do not count, bytes on disk never do`
          ),
      floorsFact,
      fact(
        'Footprint',
        w && d ? `${w.toFixed(1)} × ${d.toFixed(1)} m · ${Math.round(w * d).toLocaleString()} m²` : formatBytes(b.bytes),
        b.plate !== null && b.plate !== undefined
          ? `≈ ${b.plate} lines per floor. A wide plan means long definitions on average; a slender tower, many short ones`
          : 'no floors to divide, so the plot follows the file’s size'
      ),
      b.lit === null || b.lit === undefined
        ? fact('Windows', 'none', 'data and binary files have no windows to light')
        : fact(
            'Windows',
            `${pct(b.lit)} lit`,
            b.orphan && flags.imports
              ? 'boarded up: the windows are dark because nothing uses this building'
              : `${pct(b.docRatio)} of its lines are documentation. Dark windows = undocumented code`
          ),
    ];
    if (flags.recency) {
      const r = b.recencyDays || 0;
      const state = r < 60 ? 'clean facade' : r < 365 ? 'lightly weathered' : r < 730 ? 'weathered' : 'grimy';
      structure.push(fact('Weathering', state, `last touched ${beforeHead(r)}`));
    }
    if (b.parseConfidence && b.parseConfidence !== 'high') {
      structure.push(fact('Parser', `${b.parseConfidence} confidence`, 'floors come from a heuristic parser for this language: treat names and counts as approximate'));
    }
    this.metrics.append(section('Reading the structure', structure));
    // Floors load asynchronously; the gloss above is upgraded with the names.
    if (b.floors > 0) this._loadFloors(b, floorsFact);

    // -- People -----------------------------------------------------------------
    const people = [];
    if (b.firstAuthor !== undefined && b.firstAuthor >= 0) {
      people.push(fact('Built by', this._name(b.firstAuthor), (flags.age && b.ageDays >= 0) ? `first commit ${beforeHead(b.ageDays)}` : 'author of its first commit'));
    }
    if (b.lastAuthor !== undefined && b.lastAuthor >= 0) {
      const message = b.lastMessage >= 0 ? source.s(b.lastMessage) : '';
      people.push(fact('Last edited by', this._name(b.lastAuthor), `${beforeHead(b.recencyDays)}${message ? ` — “${message}”` : ''}`));
    } else if (b.lastMessage >= 0) {
      people.push(fact('Last commit', source.s(b.lastMessage)));
    }
    if (b.author >= 0) {
      people.push(fact('Main owner', this._name(b.author), `wrote ${pct(b.ownership)} of the lines ever added${flags.authorship ? '' : ' (single-author repository)'}`));
    }
    if (b.authorCount) {
      people.push(fact('Contributors', String(b.authorCount), b.busFactor ? `bus factor ${b.busFactor}: ${plural(b.busFactor, 'person', 'people')} wrote half of it` : ''));
    }
    if (flags.authorship && b.ownerInactive) {
      people.push(fact('Owner status', `away ${humanDays(b.ownerAwayDays)}`, 'the main owner has not committed anywhere in the repository since'));
    }
    if (flags.authorship && b.authorShares && b.authorShares.length > 1) {
      const shares = b.authorShares.map(([name, share], i) => ({ label: this._name(name), value: share, colour: SHARE_COLOURS[i % SHARE_COLOURS.length] }));
      const rest = 1 - b.authorShares.reduce((sum, [, share]) => sum + share, 0);
      if (rest > 0.005) shares.push({ label: 'others', value: rest, colour: SHARE_COLOURS[5] });
      people.push(shareBar(shares, 'share of the lines ever added, by author'));
    }
    if (flags.authorship && b.experts && b.experts.length) {
      people.push(fact(
        'Who to ask',
        b.experts.map(([name]) => this._name(name)).join(', '),
        'ranked by lines written, halved for every six months since they last touched this file'
      ));
    }
    if (flags.codeowners && b.declaredOwners) {
      people.push(fact(
        'CODEOWNERS',
        b.declaredOwners.length ? b.declaredOwners.map((i) => this._name(i)).join(' ') : 'no owner',
        b.ownerDrift
          ? 'drifted: the people named here commit to the repository, but wrote almost none of this file'
          : b.unowned ? 'no CODEOWNERS rule covers this file' : 'declared reviewers for this path'
      ));
    }
    if (people.length) this.metrics.append(section('People', people));

    // -- Activity ---------------------------------------------------------------
    const activity = [fact('Commits', String(b.commits || 0), 'commits that touched this file')];
    if (flags.churn) {
      activity.push(fact('Churn', `${(b.churn || 0).toLocaleString()} lines`, 'added + deleted over its whole history'));
      activity.push(fact('Heat', b.heat ? `${Math.round(b.heat * 100)}th pct` : 'quiet', 'recent, decay-weighted change: a month ago counts half as much as today'));
    }
    if (flags.age) {
      activity.push(fact('Age', humanDays(b.ageDays), `${b.era === 'old' ? 'old town' : b.era === 'new' ? 'new build' : 'middle era'} — ${b.isNew ? 'still under scaffolding' : 'finished'}`));
    }
    // "Imported by" used to be here as well as in Structure, and the two rows
    // carried different numbers -- the whole-repo count against the count
    // Structure could name files for -- so the same label described two
    // quantities. Structure owns the import graph; this section is about time.
    if (b.commits && (b.fixCommits || flags.defects)) {
      const item = fact(
        'Fix commits',
        `${b.fixCommits || 0} of ${b.commits} (${pct(b.fixRatio)})`,
        b.isDefect
          ? 'defect-prone: among the top tenth of the repository by share of fixes'
          : 'commits whose subject reads as a fix: fix, bug, hotfix, revert, closes #n'
      );
      const bar = shareBar([
        { label: 'fixes', value: b.fixCommits || 0, colour: '#ff2d55' },
        { label: 'other', value: Math.max(0, b.commits - (b.fixCommits || 0)), colour: '#56657a' },
      ]);
      if (bar) item.append(bar);
      activity.push(item);
    }
    if (flags.trend) {
      const recent = (b.activity || []).slice(0, 3).reduce((a, v) => a + v, 0);
      const before = (b.activity || []).slice(3, 6).reduce((a, v) => a + v, 0);
      activity.push(fact(
        'Trend',
        b.trend > 0 ? 'rising' : b.trend < 0 ? 'cooling' : 'steady',
        `${plural(recent, 'commit')} in the last three months, ${before} in the three before` +
          (b.risingHotspot ? ' — a rising hotspot: refactor before it gets dearer' : '')
      ));
    }
    const spark = flags.churn || flags.trend ? sparkline(b.activity) : null;
    this.metrics.append(section('Activity', [...activity, spark], false));

    // -- How it came to be -------------------------------------------------------
    const history = this._history(b, flags);
    if (history.length) {
      const list = el('ol', { className: 'insp-notes' }, history.map((line) => el('li', {}, [line])));
      this.metrics.append(section(
        'How this building came to be',
        [list, el('p', { className: 'insp-gloss', textContent: 'Oldest first. The undated lines are standing facts, not events: the record carries no date for when a file joined a cycle or lost its owner, so none is invented here.' })],
        false
      ));
    }

    // -- Structure: imports, layering, tests ---------------------------------------
    const structureFacts = this._structure(b, flags);
    if (structureFacts.length) this.metrics.append(section('Structure', structureFacts, false));

    // -- Written-down debt ------------------------------------------------------------
    if (b.debtMarkers && b.debtMarkers.length) {
      // Capped, and the cap is stated. One file with four hundred markers would
      // resolve four hundred string-table entries and push every other section
      // of the report off the panel; the "+N more" line is what makes the cap
      // honest rather than a silent truncation.
      const shown = b.debtMarkers.slice(0, DEBT_MARKER_CAP);
      const rows = shown.map(([line, marker, text]) => {
        const said = source.locked || text < 0 ? '' : source.s(text);
        return el('li', {}, [
          el('code', { textContent: `${marker}` }),
          ` line ${line}`,
          said ? el('span', { className: 'insp-gloss', textContent: ` — ${said}` }) : null,
        ]);
      });
      if (b.debtMarkers.length > shown.length) {
        rows.push(el('li', {}, [
          el('span', { className: 'insp-gloss', textContent:
            `+ ${(b.debtMarkers.length - shown.length).toLocaleString()} more, in line order from line ${shown[shown.length - 1][0]}. ` +
            'Open the file (E outside, in walk mode) to read them all.' }),
        ]));
      }
      this.metrics.append(section(
        b.debtMarkers.length > shown.length
          ? `Debt markers (${shown.length} of ${b.debtMarkers.length})`
          : `Debt markers (${b.debtMarkers.length})`,
        [el('ul', { className: 'insp-notes' }, rows)],
        false
      ));
    }

    // -- Since the baseline ---------------------------------------------------------
    const delta = source.manifest.delta;
    if (flags.delta && delta) {
      const since = this._baselineLabel(delta);
      // #131: the delta is in this file's own population; `locUnit` names it
      // (an old city carries no unit and its deltas were lines by construction).
      const deltaUnit = b.locUnit === 'rows' ? 'rows' : 'logical lines';
      const change = b.delta === 'added'
        ? 'new since then'
        : b.locDelta
          ? `${b.locDelta > 0 ? '+' : ''}${b.locDelta.toLocaleString()} ${deltaUnit}${b.delta ? ` (${b.delta})` : ''}`
          : 'unchanged in size';
      const items = [fact('Change', change, `against ${since}`)];
      if (b.became && b.became.length) items.push(fact('Newly flagged', b.became.join(', '), 'signals this file did not carry at the baseline'));
      this.metrics.append(section('Since the baseline', items, Boolean(b.delta || (b.became && b.became.length))));
    }

    // -- Architect's notes --------------------------------------------------------
    const notes = this._notes(b, flags);
    const notesSection = section('Architect’s notes', notes.length
      ? [el('ul', { className: 'insp-notes' }, notes)]
      : [el('p', { className: 'insp-gloss', textContent: 'Nothing flagged. Its size, change rate, ownership and imports are unremarkable for this repository.' })]);
    notesSection.classList.add('insp-architect');
    this.metrics.append(notesSection);
    // The note editor is appended before the coupling load starts, so the panel
    // is fully settled by the time anything asynchronous can look for a
    // container to write into. The load below appends to `notesSection`, which
    // is already in the document; the reverse order left a window in which a
    // save on the new panel could race the row into a container that the next
    // render was about to detach.
    this._noteEditor({ path: b.path, kind: 'file' });
    if (flags.coupling) this._loadCoupling(b, notesSection, this._panelToken);

    this.hint.textContent = b.source
      ? 'Press E (in walk mode, standing outside) to read its source on the walls.'
      : b.isBinary
        ? 'Binary artefact — no source to show.'
        : '';
    this._announce();
  }

  _baselineLabel(delta) {
    const base = delta.baseline || {};
    const label = base.label >= 0 ? this.source.s(base.label) : '';
    if (label) return label;
    if (base.head) return `the build of ${base.head.slice(0, 7)}`;
    return 'the previous build';
  }

  /**
   * The events that made this building what it is, oldest first: the answer to
   * "why does this file look like this?", which no other section asks.
   *
   * Every line is a claim the record supports, and the ordering is computed
   * rather than asserted: each dated event carries how many days before the
   * repository's latest commit it happened, and the list is sorted by that.
   * Where the record carries no date -- a file's cycle membership, when it lost
   * its declared owner, when a fix landed -- the line says so as a standing fact
   * and sits at the end, because a plausible invented date is worse than no
   * date at all.
   */
  _history(b, flags) {
    const source = this.source;
    const manifest = source.manifest;
    const dated = [];
    const standing = [];
    const push = (days, node) => dated.push({ days, node });

    if (b.ageDays > 0) {
      const who = b.firstAuthor >= 0 ? `${this._name(b.firstAuthor)} ` : '';
      push(b.ageDays, el('span', {}, [
        el('strong', { textContent: who ? `${who.trim()} started it` : 'It was started' }),
        ` ${beforeHead(b.ageDays)}`,
        b.isNew ? ', in the newest slice of the repository’s life' : '',
        '.',
      ]));
    }

    const activity = b.activity || [];
    let peak = 0;
    let peakMonth = 0;
    activity.forEach((v, i) => {
      if (v > peak) {
        peak = v;
        peakMonth = i;
      }
    });
    if (peak > 0 && b.commits) {
      push(peakMonth * 30.44, el('span', {}, [
        el('strong', { textContent: 'Its busiest month' }),
        ` was ${peakMonth === 0 ? 'the current one' : beforeHead(peakMonth * 30.44)}: `,
        `${plural(peak, 'commit')} of the ${b.commits} that ever touched it landed in that single month.`,
      ]));
    }

    const delta = manifest.delta;
    const headTs = (manifest.meta || {}).headTs || 0;
    const baseTs = (delta && delta.baseline && delta.baseline.headTs) || 0;
    if (b.locDelta && baseTs && headTs > baseTs) {
      const before = b.loc - b.locDelta;
      const doubled = before > 0 && b.loc >= before * 2;
      const halved = b.loc > 0 && before >= b.loc * 2;
      if (doubled || halved) {
        push((headTs - baseTs) / 86400, el('span', {}, [
          el('strong', { textContent: doubled ? 'It doubled' : 'It halved' }),
          ` ${doubled ? 'from' : 'to'} ${(doubled ? before : b.loc).toLocaleString()} to ${(doubled ? b.loc : before).toLocaleString()} ${b.locUnit === 'rows' ? 'rows' : 'lines'}, `,
          `since ${this._baselineLabel(delta)}.`,
        ]));
      }
    }

    if (flags.trend && b.risingHotspot) {
      push(0, el('span', {}, [
        el('strong', { textContent: 'It is climbing' }),
        ': a hotspot that got busier this quarter than the one before it, so its cost per change is still rising.',
      ]));
    }

    if (b.recencyDays > 0 || b.lastAuthor >= 0) {
      const who = b.lastAuthor >= 0 ? `${this._name(b.lastAuthor)} ` : '';
      const message = b.lastMessage >= 0 ? source.s(b.lastMessage) : '';
      push(b.recencyDays || 0, el('span', {}, [
        el('strong', { textContent: who ? `${who.trim()} last touched it` : 'It was last touched' }),
        b.recencyDays > 0 ? ` ${beforeHead(b.recencyDays)}` : ' on the day of the latest commit',
        message ? ` — “${message}”` : '',
        '.',
      ]));
    }

    if (flags.imports && b.cycle) {
      standing.push(el('span', {}, [
        el('strong', { textContent: 'It is in a cycle' }),
        `: one of ${plural(b.cycleSize, 'file')} that import each other in a loop. The record says which, not when — `,
        'so this is standing, not a moment in its life.',
      ]));
    }
    if (flags.codeowners && b.ownerDrift) {
      standing.push(el('span', {}, [
        el('strong', { textContent: 'It has lost its owner' }),
        `: CODEOWNERS names ${(b.declaredOwners || []).map((i) => this._name(i)).join(' ')}, `,
        'and the review still goes to the names in the file rather than to whoever wrote it.',
      ]));
    }
    if (flags.defects && b.fixCommits) {
      // "It has been repaired" was the third place the reverts were counted:
      // the reverse-gear sign and the Structure row. The clause goes when the
      // sign is up; this line keeps the part about the record's limits, which
      // neither of the other two says.
      standing.push(el('span', {}, [
        el('strong', { textContent: 'It has been repaired' }),
        `: ${plural(b.fixCommits, 'commit')} of its ${b.commits} say they fix something`,
        b.revertCommits && !this._alreadyStated('reverts') ? `, and ${plural(b.revertCommits, 'commit')} took a change back again` : '',
        '. The record counts them; it does not date them.',
      ]));
    }
    // A zombie's four conditions get their own row in Structure, which says the
    // same thing with more room; repeating them here would be the second time
    // one reader meets them.

    dated.sort((later, older) => older.days - later.days);
    return [...dated.map((entry) => entry.node), ...standing];
  }

  /** Imports, importers, instability, layering and tests: the building's place in the design. */
  _structure(b, flags) {
    const items = [];
    const edges = this.edges;
    if (flags.imports) {
      const out = edges ? edges.imports.get(b.id) || [] : [];
      const inbound = edges ? edges.importers.get(b.id) || [] : [];
      const inst = b.instability;
      items.push(fact(
        'Imports',
        `${plural(b.importsOut || out.length, 'file')} out · ${plural(b.importInDegree || inbound.length, 'file')} in`,
        'including tests and vendored importers; select to see them as utility lines: blue out, amber in'
      ));
      if (inst !== undefined && inst >= 0) {
        items.push(fact(
          'Instability',
          inst.toFixed(2),
          inst < 0.25
            ? 'a foundation: many files lean on it and it leans on few. Change it rarely and carefully'
            : inst > 0.75
              ? 'a leaf: it depends on others and little depends on it. Free to change'
              : 'balanced between depending and being depended on'
        ));
      }
      if (b.impact) {
        items.push(fact(
          'Blast radius',
          `${plural(b.impact, 'file')} in ${plural(b.impactFolders || 1, 'folder')}`,
          'everything that imports it, directly or through others (excluding tests and vendored). Select to see the flood map: deepest violet one hop away'
        ));
      }
      if (flags.layering && b.violations && edges) {
        const bad = out.filter((to) => edges.violating.has(`${b.id}>${to}`));
        const item = fact('Layering', `${plural(b.violations, 'import')} against the grain`, 'red lines: imports that break the layering rule');
        const links = fileLinks(bad, this.pathForId);
        if (links) item.append(links);
        items.push(item);
      }
      if (inbound.length) {
        const item = fact('Imported by', plural(inbound.length, 'file'), 'including tests and vendored');
        const links = fileLinks(inbound, this.pathForId, 6);
        if (links) item.append(links);
        items.push(item);
      }
    }
    if (flags.tests && (b.untested || (b.testedBy && b.testedBy.length))) {
      const tested = b.testedBy && b.testedBy.length;
      const item = fact(
        'Tests',
        tested ? plural(b.testedBy.length, 'linked test') : 'none linked',
        tested ? 'tests that import it or are named after it' : b.untestedRisk ? 'risky and untested: the traffic cones' : 'no test imports it or is named after it'
      );
      const links = tested ? fileLinks(b.testedBy, this.pathForId, 5) : null;
      if (links) item.append(links);
      items.push(item);
    }
    if (flags.imports && b.importDepth) {
      items.push(fact(
        'Import depth',
        plural(b.importDepth, 'level'),
        b.importDepth >= 5
          ? 'a long chain below it: a change at the bottom travels a long way up to here'
          : 'the longest chain of imports below it, cycles counted once'
      ));
    }
    if (b.isHub) {
      items.push(fact('Hub', 'yes', 'top tenth both for importers and for imports (over importable, non-test, non-vendored files; fan-in counts including tests and vendored, needing 3+ importers and 3+ imports): split it along its callers'));
    }
    if (b.hiddenCoupling && b.hiddenCoupling.length) {
      // The sign above already counted these; this row keeps what only it can
      // show -- which files, and the reason they are not joined by an import.
      const item = this._saidBy('hidden-coupling')
        ? pointsAt(
            'Hidden coupling',
            'Hidden coupling',
            'coupling count',
            'the links below are the files, joined in the sky by dashed violet arcs even though no import explains why they change together'
          )
        : fact(
            'Hidden coupling',
            plural(b.hiddenCoupling.length, 'file'),
            'changes in the same commits, in another folder, with no import either way: dashed violet arcs'
          );
      const links = fileLinks(b.hiddenCoupling.map(([id]) => id), this.pathForId, 6);
      if (links) item.append(links);
      items.push(item);
    }
    if (b.cloneOf && b.cloneOf.length) {
      // The twin sign counted the twins; the row keeps the overlap ratios and
      // the links, which is the part of the claim the sign cannot carry.
      const item = this._saidBy('clones')
        ? pointsAt(
            'Copied code',
            'Twin',
            'clone count',
            `the overlap the sign does not carry: ${b.cloneOf.map(([, ratio]) => pct(ratio)).join(', ')}, and a fix in one twin is easily missed in the other`
          )
        : fact(
            'Copied code',
            b.cloneOf.map(([, ratio]) => pct(ratio)).join(', ') + ' shared',
            'files with a long near-identical block: a fix in one is easily missed in the other'
          );
      const links = fileLinks(b.cloneOf.map(([id]) => id), this.pathForId, 6);
      if (links) item.append(links);
      items.push(item);
    }
    if (b.classes) {
      items.push(fact(
        'Classes',
        `${b.classes} · ${b.abstractClasses || 0} abstract`,
        'classes, interfaces, traits and protocols; the folder’s share places it on the main sequence'
      ));
    }
    if (b.packages && b.packages.length) {
      items.push(fact(
        'Leans on',
        b.packages.map((p) => this.source.s(p) || '(locked)').join(', '),
        'third-party packages it imports: its trade with the outside world'
      ));
    }
    if (b.codeViolations && b.codeViolations.length) {
      const rules = b.codeViolations.map((v) => this.source.s(v)).join('; ');
      items.push(this._saidBy('codes')
        ? pointsAt('Building codes', 'Code notice', 'breach count', `the limits it breaks, by name: ${rules}`)
        : fact('Building codes', plural(b.codeViolations.length, 'breach', 'breaches'), rules));
    }
    if (b.braceComplexity) {
      items.push(fact('Most branches', `${b.braceComplexity} decision points`, b.braced ? 'in one function: braced, 15 or more' : 'in its busiest function'));
    }
    // The three fields the analyzer computes last, each with the sentence that
    // makes the number mean something. A bare "0.42" for any of them would be
    // worse than nothing, so the gloss carries the claim and the value carries
    // only the measurement.
    if (flags.age && flags.imports && flags.tests && b.zombie) {
      // The zombie sign is on the same condition, so this row is the sign's
      // long form or it is nothing: it keeps the consequence, which the sign
      // has no room for, and points at the sign for the count.
      items.push(this._saidBy('zombie')
        ? pointsAt(
            'Zombie',
            'Zombie',
            'zombie condition',
            'all four halves of the rule are true at once -- oldest quarter of the repository’s life, nothing imports it (excluding tests and vendored), no test covers it, nothing starts there -- and any one alone is ordinary. Deleting it breaks nothing the analyzer can see'
          )
        : fact(
            'Zombie',
            'dead weight',
            'all four halves of the rule are true at once: it is in the oldest quarter of this repository’s life, ' +
            'nothing imports it (excluding tests and vendored), no test covers it, and nothing starts there. Any one alone is ordinary; all four ' +
            'together is a file the project is keeping out of habit. Deleting it breaks nothing the analyzer can see'
          ));
    }
    // More than one commit, or the ratio is structurally zero rather than measured.
    if (flags.defects && b.commits > 1) {
      const ratio = b.revertRatio || 0;
      const reading = ratio >= 0.4
        ? `${pct(ratio)} of its commits were taken back — a habit rather than a correction. The changes that get reverted are the ones nobody agreed on, so the cost lands on whoever is holding the branch next`
        : ratio > 0
          ? 'commits whose subject says they took a change back. Watch it climb: a rising share means the work is being agreed on badly'
          : 'no commit of its own was taken back, so its history is a record of changes that stuck';
      // A building with reverted commits also carries the reverse-gear sign,
      // which states the same share; the hoarding sign covers the ratio-only
      // case. Either way the reading below is the part only this row has.
      items.push(this._saidBy('reverts')
        ? pointsAt('Reverted', ratio > 0 ? 'Reverse gear' : 'Hoarding', 'reverted share', `what that share means: ${reading}`)
        : fact('Reverted', `${pct(ratio)} · ${plural(b.revertCommits || 0, 'commit')} of ${b.commits}`, reading));
    }
    if (flags.authorship && b.authorCount > 1) {
      const gini = b.ownershipGini;
      if (gini !== undefined && gini !== null) {
        // The deed sign fires at Gini 0.6 and names the holder; below that there
        // is no sign, so this row is the only statement of the spread and keeps
        // the number. One threshold, one owner for each side of it.
        items.push(this._saidBy('ownership-spread')
          ? pointsAt(
              'Ownership spread',
              'One name on the deed',
              'Gini',
              '“Main owner” in People says how much of the file that author holds'
            )
          : fact(
              'Ownership spread',
              `Gini ${gini.toFixed(2)}`,
              gini >= 0.5
                ? `one person leads and ${plural(b.authorCount - 1, 'other')} contributed around ${this._name(b.author)}, who wrote ${pct(b.ownership)} of the lines. 0.00 would be an even split`
                : `${plural(b.authorCount, 'author')} wrote it roughly between them: the largest share is ${pct(b.ownership)}`
            ));
      }
    }
    return items;
  }

  /**
   * The reader's own note, on a building or on a folder (localStorage; see
   * notes.js). `target` is `{path, kind}`: a file note is keyed by the file's
   * path, a folder note by the folder's, and the two never share a key -- a
   * note about `viewer/js` is not a note about the first building inside it,
   * and it must survive the next file landing in that folder.
   */
  _noteEditor(target) {
    const notes = this.notes;
    if (!notes) return;
    const folder = target.kind === 'folder';
    const path = folder ? target.path : (this.source.locked ? '' : this.source.s(target.path));
    const read = folder ? (p) => notes.getFolder(p) : (p) => notes.get(p);
    const write = folder ? (p, v) => notes.setFolder(p, v) : (p, v) => notes.set(p, v);
    if (folder && this.source.locked) {
      this.metrics.append(section('Your folder note', [
        el('p', { className: 'insp-gloss', textContent: 'Unlock the city to read and write notes.' }),
      ]));
      return;
    }
    const body = [];
    const what = folder ? 'folder' : 'file';
    if (!notes.available) {
      body.push(el('p', { className: 'insp-gloss', textContent: 'Notes need browser storage, which is unavailable here.' }));
    } else if (!path) {
      body.push(el('p', { className: 'insp-gloss', textContent: 'Unlock the city to read and write notes.' }));
    } else {
      const area = el('textarea', { className: 'insp-note', rows: 3, placeholder: `A note for yourself about this ${what}: kept in this browser.`, value: read(path) });
      const save = el('button', { type: 'button', className: 'chip-btn', textContent: 'Save note' });
      const status = el('span', { className: 'insp-gloss' });
      save.addEventListener('click', () => {
        // The note is written whatever happens next -- the reader asked for it
        // and losing it because the panel moved would be worse than a stale
        // button. What cannot be trusted is the node to report into: if this
        // panel was replaced while the button was on screen, `status` is
        // detached and writing to it says nothing to anyone. The hint line is
        // the one container in this panel that every render leaves attached.
        const ok = write(path, area.value);
        const said = ok ? (area.value.trim() ? 'saved' : 'removed') : 'could not save';
        if (status.isConnected) status.textContent = said;
        else this.hint.textContent = `Note ${said}. The panel was replaced while the button was on screen, so the confirmation could not go where it was typed.`;
      });
      body.push(area, el('div', { className: 'insp-note-actions' }, [save, status]));
      // Say which folder this file will be read under, so a reader who wants
      // the folder to carry the note knows it is a different key.
      if (!folder) {
        const parent = notes.folderOf ? notes.folderOf(path) : '';
        if (parent) {
          body.push(el('p', { className: 'insp-gloss', textContent:
            `Filed under the file, not the folder. Select “${this.source.s(parent) || parent}” to note the folder itself.` }));
        }
      }
    }
    this.metrics.append(section(folder ? 'Your folder note' : 'Your note', body, Boolean(path && read(path))));
  }

  /** Rule-based, self-explaining suggestions: each says what fired and why. */
  _notes(b, flags) {
    const notes = [];
    const note = (level, title, body) =>
      notes.push(el('li', { className: `note-${level}` }, [el('strong', { textContent: title }), ` ${body}`]));
    const longest = b.longestFloor && b.longestFloor.name >= 0
      ? { name: this.source.s(b.longestFloor.name) || '(locked)', loc: b.longestFloor.loc }
      : null;

    if (flags.hotspots && b.isHotspot) {
      const sizePct = b.sizePct || 0;
      const commitPct = sizePct ? Math.min(1, (b.hotspot || 0) / sizePct) : 0;
      note('high', `Hotspot #${b.hotspotRank}.`,
        `Changed more often than ${pct(commitPct)} of files and larger than ${pct(sizePct)}. ` +
        'Every change here costs the most: the first place a refactor pays back.');
    }
    if (b.oversized) {
      note('high', 'Oversized.',
        `${(b.loc || 0).toLocaleString()} logical lines, larger than ${pct(b.sizePct)} of the code files.` +
        (longest ? ` Start by splitting out \`${longest.name}\` (${longest.loc} lines).` : ' Split it along its floors.'));
    } else if (longest && longest.loc >= 80) {
      note('mid', 'Long definition.', `\`${longest.name}\` is ${longest.loc} lines. Extracting parts of it would make it easier to read and test.`);
    }
    if ((b.maxComplexity || 0) >= 15) {
      note('mid', 'Branch-heavy.', `One definition has ${b.maxComplexity} decision points (if/for/while/try…). Hard to test exhaustively.`);
    }
    if (flags.imports && b.cycle) {
      const members = this._cycleMembers(b);
      const item = el('li', { className: 'note-high' }, [
        el('strong', { textContent: 'Import cycle.' }),
        ` One of ${b.cycleSize} files that import each other in a loop. None of them can be understood, tested or reused alone. Break one edge:`,
      ]);
      if (members.length) {
        const list = el('div', { className: 'insp-links' });
        for (const id of members) {
          if (id === b.id) continue;
          list.append(el('button', {
            type: 'button',
            className: 'insp-link',
            textContent: (this.pathForId && this.pathForId(id)) || `building ${id}`,
            title: 'fly there',
          }));
          list.lastChild.dataset.fly = String(id);
        }
        item.append(list);
      }
      notes.push(item);
    }
    if (flags.knowledge && b.knowledgeRisk) {
      // "Main owner" in People already states the share, so this note is about
      // the absence and the advice rather than a third copy of the percentage.
      note('high', 'Knowledge risk.',
        `${this._name(b.author)} is its main author and has been away ${humanDays(b.ownerAwayDays)}. ` +
        'Whoever changes it next is on their own. Document it or pair on the next change.');
    } else if (flags.authorship && b.soleTenant) {
      // The corner-flag sign above already said "bus factor 1", and "Main
      // owner" in People already said the share, so this note carries the one
      // thing neither of them does: what to do about it.
      note('mid', 'Bus factor 1.',
        'The “Corner flag” sign above states the condition and “Main owner” says how much of the file that one author holds. ' +
        'Have someone else review the next change so the knowledge spreads.');
    }
    if (flags.imports && b.orphan) {
      note('mid', 'Possibly dead code.',
        `Nothing in the repository imports it (including tests and vendored), it is not an entry point, and it has not changed in ${humanDays(b.recencyDays)}. ` +
        'Import resolution is best-effort, so check for dynamic loading before deleting.');
    }
    if (b.lit !== null && b.lit !== undefined && (b.docRatio || 0) < 0.05 && (b.loc || 0) >= 150 && !b.isTest) {
      note('low', 'Undocumented.', `Only ${pct(b.docRatio)} of ${(b.loc || 0).toLocaleString()} lines are comments or docstrings: the facade is dark.`);
    }
    if (flags.layering && b.violations) {
      const rules = this.source.manifest.dependencies;
      const byFile = rules && rules.rules >= 0 && this.source.s(rules.rules) !== 'majority';
      note('high', 'Layering violation.',
        byFile
          ? `${plural(b.violations, 'import')} break the rules in ${this.source.s(rules.rules)}. Invert the dependency or move the shared code down a layer.`
          : `${plural(b.violations, 'import')} run against the main direction between two folders, closing a folder-level cycle. Cutting these edges untangles the folders.`);
    }
    if (flags.tests && b.untestedRisk) {
      const why = [b.isHotspot && 'a hotspot', b.oversized && 'oversized', b.downtown && 'downtown'].filter(Boolean).join(', ');
      note('high', 'Untested and risky.', `It is ${why}, and no test imports it or is named after it. A characterisation test before the next change is cheap insurance.`);
    }
    if (flags.codeowners && b.ownerDrift) {
      note('mid', 'CODEOWNERS has drifted.', `Reviews go to ${(b.declaredOwners || []).map((i) => this._name(i)).join(' ')}, but the main author wrote almost none of it. Update CODEOWNERS or pair the two.`);
    }
    if (flags.delta && b.became && b.became.length) {
      note('mid', 'New since the baseline.', `It became ${b.became.join(', ')} since ${this._baselineLabel(this.source.manifest.delta || {})}.`);
    }
    if (flags.defects && b.bugprone) {
      // The smoke sign already states the fix count, and the reverse-gear sign
      // the reverts, so this note only adds the one clause they cannot: what
      // keeps happening to the file.
      note('high', 'Bug-prone.',
        'The “Smoke” sign above counts its repair commits' +
        (b.revertCommits && !this._alreadyStated('reverts') ? `, and ${plural(b.revertCommits, 'commit')} reverted a change to it` : '') +
        '. It keeps breaking, not just changing: look for a missing invariant or an interface that is easy to misuse, and pin it with a test.');
    }
    if (b.impact >= 10 && ((b.instability !== undefined && b.instability >= 0 && b.instability > 0.5) || b.isHotspot)) {
      note('high', 'Wide blast radius on moving ground.',
        `A change here reaches ${plural(b.impact, 'file')} in ${plural(b.impactFolders || 1, 'folder')} (excluding tests and vendored dependents), yet it ` +
        (b.isHotspot ? 'is a hotspot' : 'depends on more than depends on it') +
        '. Stabilise its interface, or split the part everyone imports from the part that keeps changing.');
    } else if (b.impact >= 25) {
      note('mid', 'Foundation.', `${plural(b.impact, 'file')} depend on it, directly or not (excluding tests and vendored dependents). Change its interface rarely and behind tests.`);
    }
    if (flags.debt && b.debt >= 5) {
      // The potholes sign counts the markers and the Debt markers section
      // lists them; repeating the count here was the third telling.
      note('low', 'Written-down debt.',
        'The “Potholes” sign above counts the TODO / FIXME / HACK markers and the “Debt markers” section lists where they are. ' +
        'The authors already said what is wrong; a clean-up pass is cheap to scope.');
    }
    if (b.codeViolations && b.codeViolations.length) {
      // The Structure row already names the rules when the code-notice sign is
      // up; here the note is the consequence, which no other line carries.
      note('mid', 'Breaks a building code.', this._alreadyStated('codes')
        ? 'The “Code notice” sign above counts the breaches and Structure names the rules they break. The limits are declared in .zion/rules.json.'
        : `${b.codeViolations.map((v) => this.source.s(v)).join('; ')}. The limits are declared in .zion/rules.json.`);
    }
    if (flags.centrality && b.downtown && (b.loc || 0) > 300) {
      note('low', 'Central and large.', 'Many files depend on or change with this one. Keep its interface small and stable.');
    }
    return notes;
  }

  _cycleMembers(b) {
    const review = this.source.manifest.review;
    if (!review || !review.cycles) return [];
    const cycle = review.cycles.find((members) => members.includes(b.id));
    return cycle || [];
  }

  async _loadCoupling(b, container, token) {
    try {
      const bridges = await this.source.bridges();
      if (this.selected === null || this.selected.building !== b) return;
      if (token && this._panelToken !== token) return;
      // A container that is no longer in the document cannot be written into
      // safely: the reader would see nothing and the row would vanish on the
      // next paint. Bail rather than append into a detached subtree.
      if (!container.isConnected) return;
      const related = bridges.filter(([x, y]) => x === b.id || y === b.id).slice(0, 4);
      if (!related.length) return;
      // Without the resolver main.js installs, the folder boundary these links
      // cross cannot be named. The claim is then dropped rather than drawn as a
      // one-entry scale that says "all in its own district" and means nothing:
      // the row says which of the two it is.
      const resolved = typeof this.districtForId === 'function';
      const list = el('div', { className: 'insp-links' });
      let crossing = 0;
      for (const [x, y, count] of related) {
        const other = x === b.id ? y : x;
        const path = (this.pathForId && this.pathForId(other)) || `building ${other}`;
        const link = el('button', { type: 'button', className: 'insp-link', textContent: `${path} · ${count}×`, title: 'fly there' });
        link.dataset.fly = String(other);
        const otherDistrict = resolved ? this.districtForId(other) : undefined;
        if (otherDistrict !== undefined && otherDistrict !== null && otherDistrict !== b.district) {
          link.classList.add('crossing');
          crossing++;
        }
        list.append(link);
      }
      const item = el('li', { className: crossing ? 'note-mid' : 'note-low' }, [
        el('strong', { textContent: 'Changes together with' }),
        !resolved
          ? ' these files. Whether they cross a folder boundary is not shown: this panel has no district index to compare them against.'
          : crossing
            ? ` these files, ${crossing} of them in another district: hidden coupling across a folder boundary.`
            : ' these files, all in its own district.',
        list,
      ]);
      let ul = container.querySelector('.insp-notes');
      if (!ul) {
        const empty = container.querySelector('.insp-gloss');
        if (empty) empty.remove();
        ul = el('ul', { className: 'insp-notes' });
        container.append(ul);
      }
      ul.append(item);
    } catch (error) {
      // Coupling is a nice-to-have in the inspector; the detail report has it.
    }
  }

  async _loadFloors(building, floorsFact) {
    const heading = el('h2', { textContent: 'Floors, ground to roof' });
    this.floorsEl.append(heading);
    // A newer selection -- even of the same building -- owns the list now.
    const token = (this._floorToken = {});
    try {
      const detail = await this.source.detail(building);
      if (this._floorToken !== token) return;
      const source = this.source;
      const floors = detail.floors || [];
      const top = floors.filter((f) => !f.depth);
      // Upgrade the floors gloss with the actual names.
      if (floorsFact && top.length) {
        const kinds = {};
        for (const f of top) kinds[f.kind] = (kinds[f.kind] || 0) + 1;
        const breakdown = Object.entries(kinds).map(([k, n]) => plural(n, k)).join(', ');
        const names = top.slice(0, 3).map((f) => source.s(f.name) || '(anonymous)');
        const nested = floors.length - top.length;
        const gloss = floorsFact.querySelector('.insp-gloss');
        if (gloss) {
          gloss.textContent =
            `${plural(floors.length, 'floor')} = ${breakdown} at the top level` +
            `${nested ? ` + ${plural(nested, 'nested definition')} inside them` : ''} ` +
            `(${names.join(', ')}${top.length > 3 ? ', …' : ''}). One row of windows per floor.`;
        }
      }
      // Floor sizes at a glance: one bar per top-level floor, ground to roof,
      // so one enormous definition among small ones is visible before reading.
      if (top.length > 1) {
        const max = Math.max(1, ...top.map((f) => f.loc || 0));
        const chart = el('div', { className: 'floor-chart', title: 'logical lines per top-level floor, ground floor first' });
        for (const f of top.slice(0, 80)) {
          chart.append(el('span', {
            className: (f.complexity || 0) >= 15 ? 'hot' : '',
            title: `${source.s(f.name) || '(anonymous)'}: ${f.loc} lines${f.complexity ? `, ${f.complexity} decision points` : ''}`,
            style: `height:${Math.max(2, Math.round(((f.loc || 0) / max) * 30))}px`,
          }));
        }
        this.floorsEl.append(chart);
      }
      // Say what the orange bars mean, in words and with a name attached. A
      // colour code that is only explained in a legend four panels away is the
      // part of a report nobody reads.
      const branched = top
        .filter((f) => (f.complexity || 0) > 0)
        .sort((a, b) => b.complexity - a.complexity);
      const hot = branched.filter((f) => f.complexity >= 15);
      if (branched.length) {
        const busiest = branched[0];
        this.floorsEl.append(el('p', { className: 'hint' }, [
          hot.length
            ? `${plural(hot.length, 'bar is', 'bars are')} orange: ${plural(hot.length, 'definition')} with 15 or more decision points. `
            : 'No definition reaches 15 decision points, so no bar is orange. ',
          `The branchiest is `,
          el('strong', { textContent: source.s(busiest.name) || '(anonymous)' }),
          ` at ${plural(busiest.complexity, 'decision point')}`,
          branched.length > 1 ? `; ${branched.length - 1} other${branched.length > 2 ? 's' : ''} branch at all.` : '.',
        ]));
      }
      // Which of the file's own floors its linked tests actually name, and which
      // of the rest are complex enough to be worth naming
      // (analyzer/testmap.py::_attribute_floors). Both lists are string-table
      // indices like every other name, so a locked city resolves neither and
      // the markers below correctly disappear rather than landing on "".
      const floorNames = (indices) => new Set((indices || []).map((i) => source.s(i)).filter(Boolean));
      const testedNames = floorNames(building.testedFloors);
      const riskyNames = floorNames(building.untestedRiskyFloors);
      if (riskyNames.size) {
        const one = riskyNames.size === 1;
        this.floorsEl.append(el('p', { className: 'hint', textContent:
          `${plural(riskyNames.size, 'definition is', 'definitions are')} complex enough to be worth a test and no linked test names ${one ? 'it' : 'them'}. ` +
          `${one ? 'It is' : 'They are'} marked “untested” below: a file is tested by having a test at all, and covered floor by floor.` }));
      }
      for (const floor of floors) {
        const row = el('div', { className: 'floor' });
        const resolved = source.s(floor.name);
        const name = el('span', {
          className: 'name',
          textContent: '  '.repeat(Math.min(floor.depth || 0, 4)) + (resolved || '(anonymous)') + (floor.isEntrypoint ? ' ★' : ''),
        });
        const meta = [floor.kind, floor.loc ? `${floor.loc} ln` : '', floor.complexity >= 10 ? `cx ${floor.complexity}` : '']
          .filter(Boolean)
          .join(' · ');
        const mark = [];
        if (resolved && riskyNames.has(resolved)) mark.push('untested');
        else if (resolved && testedNames.has(resolved)) mark.push('tested');
        row.append(name, el('span', { className: 'kind', textContent: mark.length ? `${meta}${meta ? ' · ' : ''}${mark[0]}` : meta }));
        this.floorsEl.append(row);
      }
      if (!floors.length) {
        this.floorsEl.append(el('p', { className: 'hint', textContent: 'No top-level symbols were found in this file.' }));
      }
    } catch (error) {
      if (this._floorToken !== token) return;
      this.floorsEl.append(el('p', { className: 'hint', textContent: `Could not load floors: ${error.message}` }));
    }
  }

  /**
   * Folder health, summed over whichever districts are passed in.
   *
   * With one district this is that district's own Health section and the glosses
   * stay as they are. With several -- a region -- every number here is a total
   * over folders that each publish their own, so `summed` is passed the list and
   * every row says which rows it was added from. A total with no pointer back is
   * a second number for a folder that already has one.
   */
  _healthFacts(districts, flags, summed) {
    const sum = (key) => districts.reduce((total, d) => total + (d[key] || 0), 0);
    const facts = [];
    // `row` is the same label the district's own Health section uses, so the
    // pointer names a row that exists rather than a place to go looking.
    const row = (label) => (summed ? `. ${this._summedFrom(summed, 'each of which states its own count', label)}` : '');
    if (flags.hotspots) facts.push(fact('Hotspots', String(sum('hotspots')), 'files that are both large and constantly changing' + row('Hotspots')));
    facts.push(fact('Oversized', String(sum('oversized')), 'files in the top 5% by lines' + row('Oversized')));
    if (flags.imports) {
      facts.push(fact('In import cycles', String(sum('cycles')), 'distinct cycles with a member here' + row('In import cycles')));
      facts.push(fact('Possible dead code', String(sum('orphans')), 'not imported (including tests and vendored), untouched 6+ months' + row('Possible dead code')));
    }
    if (flags.knowledge) facts.push(fact('Owner gone', String(sum('knowledgeRisks')), 'files whose main author left 6+ months ago' + row('Owner gone')));
    return facts;
  }

  showDistrict(district) {
    this.selected = { kind: 'district', district };
    this._floorToken = null;
    const source = this.source;
    const flags = source.manifest.flags || {};
    this.panel.hidden = false;
    this.title.textContent = source.districtLabel(district);
    // A breadcrumb of ancestor folder names: the plinths this block stands on.
    this.pathEl.textContent = source.locked
      ? '(locked)'
      : (district.pathSegments || []).map((i) => source.s(i)).join(' / ') || source.s(district.key);
    if (this.openDetail) this.openDetail.hidden = false;
    this.metrics.innerHTML = '';
    this.floorsEl.innerHTML = '';
    // A folder report signs nothing, so nothing is claimed on it yet: the
    // registry starts empty rather than carrying the last building's claims.
    this._stated = new Set();
    this._panelToken = {}; // invalidates any coupling load still in flight

    const level = district.level || 0;
    const overview = [
      el('p', {
        className: 'insp-lede',
        textContent:
          `A district: one folder’s own files${level ? `, on a plinth ${level} level${level === 1 ? '' : 's'} up (nested ${level} folder${level === 1 ? '' : 's'} deep)` : ', at street level'}. ` +
          'Its ground is sized by how much code it holds.',
      }),
      fact('Buildings', String(district.buildings), `${district.testFiles} tests (parks) · ${district.dataFiles} data files (silos)`),
      fact('Logical lines', (district.logicalLoc || 0).toLocaleString(), district.rowsLoc ? `${district.rowsLoc.toLocaleString()} data rows besides (silos)` : undefined),
      fact('Documented', `${district.documented} of ${district.buildings}`, 'files where at least 10% of lines are documentation'),
      fact('Language', source.s(district.primaryLanguage)),
      fact('Tallest', `${Math.round(((district.skyline || {}).maxHeight) || 0)} m`),
      fact('Town hall', district.hasReadme ? source.s(district.readmeRel) : 'none', district.hasReadme ? 'the README that explains this folder' : 'no README: nothing explains this folder to a newcomer'),
    ];
    this.metrics.append(section('What you’re looking at', overview));

    const people = [];
    if (flags.authorship) people.push(fact('Mayor', source.s(district.mayor) || 'unknown', 'the author with the most lines in this district'));
    if (district.contributors !== undefined) {
      people.push(fact('Contributors', String(district.contributors), district.busFactor ? `bus factor ${district.busFactor}: ${plural(district.busFactor, 'person', 'people')} wrote half of it` : ''));
    }
    if (flags.authorship && district.experts && district.experts.length) {
      people.push(fact('Who to ask', district.experts.map((e) => this._name(e.name)).join(', '), 'recency-weighted authorship across its files'));
    }
    if (flags.codeowners) {
      people.push(fact('CODEOWNERS', `${district.ownerDrift || 0} drifted · ${district.unowned || 0} unowned`, 'files whose declared owners do not write them / that no rule covers'));
    }
    if (flags.teams && district.recentAuthors !== undefined) {
      people.push(fact(
        'Coordination',
        `${plural(district.recentAuthors, 'person', 'people')} in 3 months · ${pct(district.crossShare)} of commits cross folders`,
        district.manyCooks
          ? `many cooks: nobody leads it (top expert ${pct(district.topShare)}). Name an owner`
          : `leading expert holds ${pct(district.topShare)} of its recency-weighted authorship`
      ));
    }
    if (people.length) this.metrics.append(section('People', people));
    const health = this._healthFacts([district], flags);
    const graded = gradeFact(district);
    if (graded) health.unshift(graded);
    if (flags.churn) health.unshift(fact('Heat', district.heat ? `${Math.round(district.heat * 100)}%` : 'quiet', 'mean recent activity of its files; the pavement warms with it'));
    if (flags.tests && district.sourceFiles) {
      health.push(fact('Tested', `${district.testedFiles} of ${district.sourceFiles}`, `source files with a linked test${district.untestedRisk ? ` · ${district.untestedRisk} risky ones without` : ''}`));
    }
    if (flags.complexity) health.push(fact('Braced', String(district.braced || 0), 'files with a function of 15+ decision points'));
    if (flags.defects && (district.fixCommits || district.bugprone)) {
      health.push(fact('Fire record', `${plural(district.fixCommits || 0, 'fix')} · ${district.bugprone || 0} bug-prone`,
        'commits to its files whose subject names a repair; bug-prone files have smoke rising off the roof'));
    }
    if (flags.defects) health.push(fact('Defect-prone', String(district.defects || 0), 'files whose commits are unusually often fixes'));
    if (flags.trend && district.rising) health.push(fact('Rising hotspots', String(district.rising), 'hotspots that got busier this quarter'));
    if (flags.hubs && district.hubs) health.push(fact('Hubs', String(district.hubs), 'widely imported (including tests and vendored) and importing widely'));
    if (flags.clones && district.clones) health.push(fact('Copied code', String(district.clones), 'files with a clone twin somewhere'));
    if (flags.debt && district.debt) health.push(fact('Potholes', plural(district.debt, 'debt marker'), 'TODO / FIXME / HACK / XXX in its code comments'));
    if (flags.codes && district.codeViolations) health.push(fact('Code breaches', plural(district.codeViolations, 'file'), 'files over a limit in .zion/rules.json'));
    this.metrics.append(section('Health', health));
    const structure = this._districtStructure(district, flags);
    if (structure.length) this.metrics.append(section('Structure', structure));
    const trend = flags.churn ? trendChart(district.activity, district.activeAuthors) : null;
    if (trend) this.metrics.append(section('Activity', [trend], false));
    if (flags.delta && source.manifest.delta) {
      this.metrics.append(section('Since the baseline', [fact('Changed files', String(district.changed || 0), `added, grown or shrunk since ${this._baselineLabel(source.manifest.delta)}`)], false));
    }
    // A folder is a thing the reader has an opinion about, not just a bag of
    // the buildings inside it, so it gets its own note. The key is the folder's
    // path, so the note survives the next file landing in it -- which is exactly
    // what a note keyed on a file inside it could not do.
    if (this.notes && !source.locked) {
      const folderPath = this._districtPath(district);
      if (folderPath) this._noteEditor({ path: folderPath, kind: 'folder' });
    }
    this.hint.textContent = 'Click a building to inspect it individually. Arcs show which folders this one depends on and changes with.';
    this._announce();
  }

  /**
   * A district's path, the same string the breadcrumb above its title is built
   * from and therefore the same string a file inside it is keyed by in the note
   * store. A district deeper than one level is named by its trailing segments,
   * which is what `pathSegments` carries.
   */
  _districtPath(district) {
    const segments = (district.pathSegments || []).map((i) => this.source.s(i)).filter(Boolean);
    if (segments.length) return segments.join('/');
    if (district.level) return '';
    return this.source.s(district.key) || '';
  }

  /** A folder's afferent/efferent coupling and the folders on either side of it. */
  _districtStructure(district, flags) {
    const manifest = this.source.manifest;
    const deps = manifest.dependencies;
    const items = [];
    if (district.packages && district.packages.length) {
      items.push(fact(
        'Leans on',
        district.packages.map(([name, n]) => `${this.source.s(name) || '(locked)'} ×${n}`).join(', '),
        'third-party packages, by how many of its files import them'
      ));
    }
    if (!flags.imports || !deps) return items;
    const inst = district.instability;
    items.push(fact(
      'Coupling',
      `Ca ${district.ca} · Ce ${district.ce}`,
      'Ca: files elsewhere that import something here. Ce: files here that import something elsewhere (design imports only: tests and vendored excluded)'
    ));
    if (inst !== undefined && inst >= 0) {
      items.push(fact('Instability', inst.toFixed(2), inst < 0.25 ? 'a foundation the rest of the code stands on' : inst > 0.75 ? 'a leaf: free to change, nothing leans on it' : 'both depends and is depended on'));
    }
    // Two numbers that answer different questions, so they must not be folded
    // into the coupling row above. Cohesion is the share of the imports
    // *touching* this folder that never leave it: a folder whose files all point
    // elsewhere is not a folder, it is a shelf, and low cohesion is what makes
    // it a split candidate.
    if (district.cohesion === -1) {
      items.push(fact(
        'Cohesion',
        'an island',
        'nothing imports this folder and it imports nothing (design imports, excluding tests and vendored): there is no internal traffic to be cohesive about'
      ));
    } else if (district.cohesion >= 0) {
      items.push(fact(
        'Cohesion',
        pct(district.cohesion),
        district.cohesion < 0.3
          ? 'a split candidate: its files mostly wire themselves to other folders, so the folder name promises a cohesion it does not have'
          : district.cohesion < 0.6
            ? 'its imports cross the boundary more often than they stay inside — part of this folder belongs next to what it talks to'
            : 'a folder that mostly talks to itself: the name and the code agree'
      ));
    }
    // A folder inside a cycle is a different problem from a folder that is
    // merely big: nothing in the cycle can be understood, tested or replaced on
    // its own, whatever its size.
    const scc = district.scc;
    const component = scc !== undefined && scc >= 0 && deps.sccs ? deps.sccs[scc] : null;
    if (component && component.length) {
      const item = fact(
        'Folder cycle',
        `${plural(component.length, 'folder')} import each other`,
        'none of them can be understood, tested or released on its own. Cut one edge — usually the lowest-stability pair'
      );
      const list = el('div', { className: 'insp-links' });
      for (const id of component.slice(0, 8)) {
        const other = manifest.districts[id];
        if (!other) continue;
        const link = el('button', { type: 'button', className: 'insp-link', textContent: this.source.districtLabel(other), title: 'inspect that folder' });
        link.dataset.district = String(id);
        list.append(link);
      }
      item.append(list);
      items.push(item);
    }
    if (flags.layering && district.violations) {
      items.push(fact('Layering', `${plural(district.violations, 'import')} against the grain`, 'red arcs'));
    }
    // The one main-sequence fact: the second of the two that used to sit here
    // is gone, and with it a chart the reader saw twice under two labels.
    if (district.abstractness !== undefined && district.abstractness >= 0) {
      const zone = district.zone === 'pain'
        ? 'zone of pain: stable and concrete. Everything leans on it and nothing in it bends; add interfaces before it hardens further'
        : district.zone === 'uselessness'
          ? 'zone of uselessness: abstract, and nothing depends on it. Is it still needed?'
          : district.distance >= 0 && district.distance > 0.5
            ? 'far from the main sequence: either more abstract than its dependants need, or more concrete'
            : 'close to the main sequence: its abstraction matches how much is built on it';
      items.push(fact(
        'Main sequence',
        `A ${district.abstractness.toFixed(2)}${district.distance >= 0 ? ` · D ${district.distance.toFixed(2)}` : ''}`,
        `${district.abstractClasses} of ${district.classes} types abstract. ${zone}`
      ));
    }
    const name = (id) => {
      const d = manifest.districts[id];
      return d ? this.source.districtLabel(d) : `district ${id}`;
    };
    const folderLinks = (rows, label, gloss) => {
      if (!rows.length) return;
      const item = fact(label, plural(rows.length, 'folder'), gloss);
      const list = el('div', { className: 'insp-links' });
      for (const [id, count] of rows.slice(0, 8)) {
        const link = el('button', { type: 'button', className: 'insp-link', textContent: `${name(id)} · ${count}`, title: 'inspect that folder' });
        link.dataset.district = String(id);
        list.append(link);
      }
      item.append(list);
      items.push(item);
    };
    folderLinks(deps.matrix.filter((r) => r[0] === district.id).map((r) => [r[1], r[2]]), 'Depends on', 'imports from these folders (blue arcs)');
    folderLinks(deps.matrix.filter((r) => r[1] === district.id).map((r) => [r[0], r[2]]), 'Depended on by', 'these folders import from it (amber arcs)');
    folderLinks(
      (deps.coupling || []).filter((r) => r[0] === district.id || r[1] === district.id).map((r) => [r[0] === district.id ? r[1] : r[0], r[3]]),
      'Changes with',
      'shared commits with these folders, with no import to explain it (teal arcs)'
    );
    return items;
  }

  /**
   * A "these folders" fact whose rows fly to another district, built from the
   * dependency matrix over a *set* of districts. A region holds whole
   * districts, so it needs the same rows as one of them, taken over all of them
   * at once; the counting is done by the caller so the numbers stay the
   * analyzer's. The rows themselves are the districts' own -- a district's
   * Structure section states the same three -- so `districts` lets the gloss
   * say which ones were added together.
   */
  _neighbourFolders(inside, rows, label, gloss, districts) {
    const neighbours = new Map();
    for (const [from, to, count] of rows) {
      if (inside.has(from) && !inside.has(to)) neighbours.set(to, (neighbours.get(to) || 0) + count);
      else if (inside.has(to) && !inside.has(from)) neighbours.set(from, (neighbours.get(from) || 0) + count);
    }
    const sorted = [...neighbours.entries()].sort((a, b) => b[1] - a[1]);
    if (!sorted.length) return null;
    const manifest = this.source.manifest;
    const item = fact(
      label,
      plural(sorted.length, 'folder'),
      districts ? `${gloss}. ${this._summedFrom(districts, 'each of which lists its own', label)}` : gloss
    );
    const list = el('div', { className: 'insp-links' });
    for (const [id, count] of sorted.slice(0, 8)) {
      const other = manifest.districts[id];
      const link = el('button', {
        type: 'button',
        className: 'insp-link',
        textContent: other ? `${this.source.districtLabel(other)} · ${count}` : `district ${id} · ${count}`,
        title: 'inspect that folder',
      });
      link.dataset.district = String(id);
      list.append(link);
    }
    item.append(list);
    return item;
  }

  /** A folder that splits into several neighbourhoods: its plinth. */
  showRegion(region) {
    this.selected = { kind: 'region', region };
    this._floorToken = null;
    const source = this.source;
    const manifest = source.manifest;
    const flags = manifest.flags || {};
    const regions = manifest.regions || [];
    this.panel.hidden = false;
    this.title.textContent = `${source.regionLabel(region)}/`;
    this.pathEl.textContent = source.locked ? '(locked)' : source.s(region.key);
    if (this.openDetail) this.openDetail.hidden = true;
    this.metrics.innerHTML = '';
    this.floorsEl.innerHTML = '';
    this._stated = new Set();
    this._panelToken = {}; // invalidates any coupling load still in flight

    // Districts under this region: walk each district's region chain upward.
    const byKey = new Map(regions.map((r) => [r.key, r]));
    const inside = (districtRegionKey) => {
      let current = byKey.get(districtRegionKey);
      while (current) {
        if (current.id === region.id) return true;
        current = current.parent >= 0 ? regions[current.parent] : null;
      }
      return false;
    };
    const districts = (manifest.districts || []).filter((d) => d.region >= 0 && inside(d.region));
    const children = regions.filter((r) => r.parent === region.id);

    const overview = [
      el('p', {
        className: 'insp-lede',
        textContent:
          `A folder that splits into ${plural(children.length + districts.filter((d) => d.region === region.key).length, 'neighbourhood')}, ` +
          `raised on a level-${region.level} plinth. The roads inside it are ${['highways', 'avenues', 'streets', 'alleys'][Math.min(3, region.level)]}: ` +
          'the deeper the folder, the narrower its roads.',
      }),
      fact('Buildings', (region.buildings || 0).toLocaleString(), `in ${plural(region.districts, 'district')}`),
      fact('Logical lines', (region.logicalLoc || 0).toLocaleString(), region.rowsLoc ? `${region.rowsLoc.toLocaleString()} data rows besides (silos)` : undefined),
    ];
    if (children.length) {
      overview.push(fact('Sub-folders', children.map((c) => source.regionLabel(c)).join(', '), 'each on its own, higher plinth'));
    }
    this.metrics.append(section('What you’re looking at', overview));
    this.metrics.append(section('Health', [gradeFact(region), ...this._healthFacts(districts, flags, districts)]));

    // A region is a raised plinth holding whole districts, so everything past
    // "what is it" is summed over the districts standing on it. The region record
    // itself carries only its own grade and totals (analyzer/emit.py::_regions);
    // every number below is one of its districts' own fields, added up, so
    // nothing here is derived from data the analyzer did not emit.
    const people = [];
    if (flags.authorship) {
      const mayors = districts
        .filter((d) => d.mayor >= 0)
        .sort((a, b) => (b.logicalLoc || 0) - (a.logicalLoc || 0));
      if (mayors.length) {
        const item = fact(
          'Mayors',
          plural(mayors.length, 'folder'),
          'the author with the most lines in each district under this plinth — a region has no single one'
        );
        const list = el('div', { className: 'insp-links' });
        for (const d of mayors.slice(0, 6)) {
          const link = el('button', { type: 'button', className: 'insp-link', textContent: `${this.source.districtLabel(d)}: ${this._name(d.mayor)}`, title: 'inspect that folder' });
          link.dataset.district = String(d.id);
          list.append(link);
        }
        item.append(list);
        people.push(item);
      }
    }
    const contributors = districts.reduce((total, d) => total + (d.contributors || 0), 0);
    if (contributors) {
      people.push(fact('Contributors', String(contributors), 'distinct people who have written something in these folders'));
    }
    if (flags.authorship) {
      const ranked = new Map();
      for (const d of districts) {
        for (const e of d.experts || []) ranked.set(e.name, Math.max(ranked.get(e.name) || 0, e.share));
      }
      const top = [...ranked.entries()].sort((a, b) => b[1] - a[1]).slice(0, 4);
      if (top.length) {
        people.push(fact(
          'Who to ask',
          top.map(([name]) => this._name(name)).join(', '),
          `the recency-weighted lead of at least one folder on this plinth (${top.map(([name, share]) => `${this._name(name)} at ${pct(share)} of their own folder`).join(', ')}). ` +
          'Those are shares inside one folder each, not shares of the plinth, and they do not add up to a hundred'
        ));
      }
    }
    if (flags.teams && districts.some((d) => d.recentAuthors !== undefined)) {
      const recent = districts.reduce((total, d) => total + (d.recentAuthors || 0), 0);
      const many = districts.filter((d) => d.manyCooks).length;
      people.push(fact(
        'Coordination',
        `${plural(recent, 'person', 'people')} in 3 months · ${many} of ${districts.length} folders have no leader`,
        many ? 'many cooks: in those folders nobody leads, and the top expert holds too little of the authorship to count as an owner' : 'every folder here has one person who leads it'
      ));
    }
    if (people.length) this.metrics.append(section('People', people));

    const activity = [];
    if (flags.churn) {
      // Both series are 24 monthly values, newest first, summed over the
      // districts: the region's own history is the sum of what is on its plinth.
      const months = Math.max(0, ...districts.map((d) => (d.activity || []).length));
      const commits = new Array(months).fill(0);
      const authors = flags.authorship ? new Array(months).fill(0) : null;
      for (const d of districts) {
        (d.activity || []).forEach((v, i) => { if (i < months) commits[i] += v; });
        if (authors) (d.activeAuthors || []).forEach((v, i) => { if (i < months) authors[i] += v; });
      }
      const heat = districts.length
        ? districts.reduce((total, d) => total + (d.heat || 0), 0) / districts.length
        : 0;
      activity.push(fact('Heat', heat ? `${Math.round(heat * 100)}%` : 'quiet', 'mean recent activity of the files on this plinth; the pavement warms with them'));
      const trend = trendChart(commits, authors);
      if (trend) activity.push(trend);
    }
    if (activity.length) this.metrics.append(section('Activity', activity, Boolean(flags.churn && activity.length > 1)));

    const structure = this._regionStructure(region, districts, flags);
    if (structure.length) this.metrics.append(section('Structure', structure));

    if (flags.delta && source.manifest.delta) {
      const changed = districts.reduce((total, d) => total + (d.changed || 0), 0);
      this.metrics.append(section('Since the baseline', [fact(
        'Changed files',
        changed.toLocaleString(),
        `in these ${plural(districts.length, 'district')}, since ${this._baselineLabel(source.manifest.delta)}`
      )], changed > 0));
    }
    this.hint.textContent = 'Click a block inside it to inspect one district. Everything outside this folder is dimmed.';
    this.selected.districtIds = districts.map((d) => d.id);
    this._announce();
  }

  /**
   * A region's structure, over every district standing on it: the same
   * questions a district's own Structure section asks, asked of the plinth.
   *
   * Cohesion is recovered rather than averaged, because a mean of ratios is not
   * a ratio: `emit.py::_district_extras` publishes cohesion as
   * `inner / (inner + edgesIn + edgesOut)`, so the edge counts invert back to
   * the whole and the region's is the sum of insides over the sum of totals.
   * Districts with no import traffic carry -1 and are counted as no traffic
   * rather than as zero cohesion, which is a different claim.
   */
  /**
   * Z-301/Z-302: name the district rows a plinth figure was summed from.
   *
   * A region answers the same questions a district's own report answers, so
   * every row in a region's Structure is a second telling for folders that also
   * have a report of their own. Without this the same folder can carry two
   * numbers on two screens and the reader has no way back to the one the folder
   * itself published. `rows` is the fact each district states under that name,
   * so the pointer is to a row that exists.
   */
  _summedFrom(districts, tail, rows) {
    if (!districts.length) return '';
    const names = districts.slice(0, 3).map((d) => this.source.districtLabel(d));
    const more = districts.length - names.length;
    const list = `${names.join(', ')}${more > 0 ? ` and ${plural(more, 'other folder')}` : ''}`;
    return `Summed from the ${rows} row of ${list}, ${tail}. Open a folder for its own figure.`;
  }

  _regionStructure(region, districts, flags) {
    const manifest = this.source.manifest;
    const deps = manifest.dependencies;
    const items = [];
    const ids = new Set(districts.map((d) => d.id));
    // The count itself is already in "What you're looking at" (the region record
    // carries it); what the plinth's own record does not is how much of that code
    // is explained, so this row is about the documentation and not the total.
    const buildings = districts.reduce((total, d) => total + (d.buildings || 0), 0);
    const documented = districts.reduce((total, d) => total + (d.documented || 0), 0);
    items.push(fact(
      'Documented',
      `${documented} of ${buildings}`,
      'files with at least 10% documentation, summed over the districts on this plinth: the rest have dark facades. ' +
        this._summedFrom(districts, 'each of which states its own share', 'Documented')
    ));
    const islands = districts.filter((d) => d.cohesion === -1);
    if (!deps || !flags.imports) return items;
    let inner = 0;
    let traffic = 0;
    for (const d of districts) {
      const crossing = (d.edgesIn || 0) + (d.edgesOut || 0);
      if (d.cohesion < 0 || !crossing) continue;
      const total = crossing / (1 - d.cohesion);
      inner += d.cohesion * total;
      traffic += total;
    }
    if (!traffic) {
      items.push(fact(
        'Cohesion',
        islands.length === districts.length ? 'an island' : 'no import traffic',
        'no design import crosses or stays inside these folders, so there is nothing to be cohesive about. ' +
          this._summedFrom(districts, 'each of which states its own share', 'Cohesion')
      ));
    } else {
      const cohesion = Math.min(1, inner / traffic);
      items.push(fact(
        'Cohesion',
        pct(cohesion),
        (cohesion < 0.3
          ? `a split candidate: only ${pct(cohesion)} of the design imports touching these folders stay inside them (excluding tests and vendored), so the plinth is a shelf rather than a neighbourhood`
          : `about ${pct(cohesion)} of the design imports touching these folders stay inside them (excluding tests and vendored)${islands.length ? `, with ${plural(islands.length, 'folder')} wired to nothing at all (design imports)` : ''}`) +
          '. Recovered from the districts’ own edge counts rather than averaged, because a mean of ratios is not a ratio. ' +
          this._summedFrom(districts, 'each of which states its own share', 'Cohesion')
      ));
    }
    // Which of the plinth's own districts are inside a folder-level cycle: a
    // different problem from a district that is merely big, because nothing in
    // the cycle can be released on its own.
    const inCycle = districts.filter((d) => d.scc >= 0);
    if (inCycle.length) {
      const components = new Map();
      for (const d of inCycle) components.set(d.scc, [...(components.get(d.scc) || []), d]);
      const item = fact(
        'Folder cycles',
        `${plural(inCycle.length, 'district')} in ${plural(components.size, 'cycle')}`,
        'folders that import each other in a loop, counted once each. Nothing in a cycle can be understood, tested or released on its own, whatever its size. ' +
          this._summedFrom(inCycle, 'each of which names the same cycle in its own Folder cycle row', 'Folder cycle')
      );
      const list = el('div', { className: 'insp-links' });
      for (const d of inCycle.slice(0, 8)) {
        const link = el('button', { type: 'button', className: 'insp-link', textContent: this.source.districtLabel(d), title: 'inspect that folder' });
        link.dataset.district = String(d.id);
        list.append(link);
      }
      item.append(list);
      items.push(item);
    }
    const into = this._neighbourFolders(ids, deps.matrix || [], 'Depends on', 'folders outside this plinth that these districts import from (blue arcs)', districts);
    if (into) items.push(into);
    const outOf = this._neighbourFolders(ids, deps.matrix || [], 'Depended on by', 'folders outside this plinth that import from these districts (amber arcs)', districts);
    if (outOf) items.push(outOf);
    const coupled = this._neighbourFolders(ids, deps.coupling || [], 'Changes with', 'folders outside this plinth that change in the same commits, with no import to explain it (teal arcs)', districts);
    if (coupled) items.push(coupled);
    const heavy = districts.filter((d) => d.ce + d.ca > 0).sort((a, b) => (b.ca + b.ce) - (a.ca + a.ce)).slice(0, 8);
    if (heavy.length) {
      // Each link carries the district's own Ca and Ce, which is the same pair
      // its Structure section states, so this row ranks and points rather than
      // publishes a second set of them.
      const item = fact(
        'Most coupled',
        heavy.map((d) => this.source.districtLabel(d)).join(', '),
        'the districts here with the most imports in or out, which is where a boundary change would cost the most; the Ca and Ce below are each folder’s own, as its Coupling row states them. ' +
          this._summedFrom(heavy, 'each of which states its own coupling', 'Coupling')
      );
      const list = el('div', { className: 'insp-links' });
      for (const d of heavy) {
        const link = el('button', { type: 'button', className: 'insp-link', textContent: `${this.source.districtLabel(d)} · Ca ${d.ca} Ce ${d.ce}`, title: 'inspect that folder' });
        link.dataset.district = String(d.id);
        list.append(link);
      }
      item.append(list);
      items.push(item);
    }
    const outside = deps.matrix ? deps.matrix.filter(([a, b]) => !ids.has(a) && !ids.has(b)).length : 0;
    if (outside) {
      items.push(fact('Rest of the city', plural(outside, 'import'), 'between districts that are not on this plinth — the plinth is not the whole dependency story'));
    }
    return items;
  }
}
