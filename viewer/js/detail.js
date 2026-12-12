/**
 * The detail window: everything about one building, one district, or one
 * filter/lasso selection, opened from the inspector's "Open details" button
 * (see inspector.js::_openDetailWindow) without leaving the main view behind.
 *
 * This is a standalone page with its own CitySource, not a 3D scene: it reads
 * the same manifest/index/chunk/detail data the main viewer does and lays it
 * out as a report, which is the roadmap's documented "first version" for S19
 * -- a full orbiting re-render of the selected building is future work, noted
 * in docs/VISUALIZATION_ROADMAP.md, and would need a browser to verify
 * visually, which this sandbox does not have.
 *
 * Coordination back to the main window is a BroadcastChannel: clicking a
 * co-changed file or a district's top file posts `{fly: buildingId}`, which
 * main.js listens for and hands to its existing `teleportTo`.
 */

import { CitySource } from './loader.js';
import { Vault } from './vault.js';
import { buildFacets, columnIndex } from './facets.js';

const channel = 'BroadcastChannel' in window ? new BroadcastChannel('zion') : null;

// Element ids shared by detail.html and index.html's single-file overlay
// (see the `#detail` section main.js toggles) -- one module serves both.
const root = document.getElementById('detail-body');
const title = document.getElementById('detail-title');
const vaultForm = document.getElementById('detail-vault');

function flyTo(buildingId) {
  if (channel) channel.postMessage({ fly: buildingId });
}

/** Clear the panel before rendering a new selection into it. */
export function resetDetailPanel() {
  if (root) root.innerHTML = '';
  if (title) title.textContent = 'loading…';
}

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  Object.assign(node, props);
  for (const child of [].concat(children)) {
    if (child === null || child === undefined) continue;
    node.append(typeof child === 'string' ? document.createTextNode(child) : child);
  }
  return node;
}

function metricList(rows) {
  const dl = el('dl', { className: 'detail-metrics' });
  for (const [key, value] of rows) {
    dl.append(el('dt', { textContent: key }), el('dd', { textContent: value }));
  }
  return dl;
}

// The data a measurement needs before it means anything about one file. A
// legend entry is switched off for the whole repository, so the honest question
// per building is not "was it disabled" but "would it have had anything to say
// about *this* file".
const hasHistory = (b) => b.commits > 0;
const hasAuthors = (b) => b.authorCount > 0;
const hasDates = (b) => b.ageDays > 0 || b.recencyDays > 0;
const hasSource = (b) => b.loc > 0;
const hasFloors = (b) => b.floors > 0;
const hasImports = (b) => (b.importsOut || 0) + (b.importInDegree || 0) > 0;
const hasOwner = (b) => b.author >= 0;
const hasTrade = (b) => Boolean(b.packages && b.packages.length);

// Which of a disabled legend entry's data this building actually carries. The
// keys are `analyzer/emit.py::LEGEND_SPEC` ids -- the same ids the analyzer
// prints in front of its own reason. Entries that describe a form or a piece of
// ground rather than a measurement (town_hall, parks, silos, monuments, roads,
// regions, districts, district_area) are deliberately absent: they are never
// switched off by a degeneration rule, and a file does not have a version of
// them anyway.
const BLIND_NEEDS = {
  author_tint: hasAuthors, sole_tenant: hasAuthors, experts: hasAuthors,
  churn: hasHistory, heat: hasHistory, hotspots: hasHistory, bugprone: hasHistory,
  defects: hasHistory, reverts: hasHistory, trend: hasHistory, hidden_coupling: hasHistory,
  district_coupling: hasHistory, delta: hasHistory, timeline: hasDates,
  new_construction: hasDates, weathering: hasDates,
  oversized: hasSource, orphans: hasSource, zombie: hasSource, codes: hasSource,
  debt: hasSource, hubs: hasSource, clones: hasSource, codeowners: hasSource,
  downtown: hasSource, complexity: hasFloors, untested: hasFloors,
  imports: hasImports, cycles: hasImports, violations: hasImports,
  instability: hasImports, impact: hasImports, knowledge: hasOwner, externals: hasTrade,
};

/**
 * What this city cannot tell the reader about this one subject
 * (`manifest.orientation.blind`, analyzer/emit.py::_orientation).
 *
 * Every legend entry the degeneration rules switched off, with the analyzer's
 * own reason where it gave one, so an empty row is never read as "nothing to
 * see" when in fact nothing was measured. `subject` is a building record, or
 * null for a folder: a folder has no per-file data, so the honest scope for one
 * is the whole city.
 */
function blindSpots(source, subject) {
  const orientation = source.manifest.orientation;
  const blind = (orientation && orientation.blind) || [];
  const ids = subject
    ? blind.filter((idx) => {
        const text = source.s(idx);
        const id = text.split(':')[0].trim();
        return BLIND_NEEDS[id] ? BLIND_NEEDS[id](subject) : false;
      })
    : blind;
  if (!ids.length) return;
  root.append(el('h2', { textContent: 'What this report cannot tell you' }));
  if (source.locked) {
    root.append(el('p', { className: 'hint', textContent:
      `${ids.length} measurement${ids.length === 1 ? ' is' : 's are'} switched off for this repository because its history is too degenerate to support ${ids.length === 1 ? 'it' : 'them'}. ` +
      'Unlock the city to read which, and why.' }));
    return;
  }
  root.append(el('p', { className: 'hint', textContent:
    `${ids.length} measurement${ids.length === 1 ? '' : 's'} ${ids.length === 1 ? 'is' : 'are'} switched off for this repository, ` +
    `so the city draws nothing for ${ids.length === 1 ? 'it' : 'them'} and this report is silent about ${ids.length === 1 ? 'it' : 'them'}. ` +
    'Each line is a legend id and, where the analyzer gave one, why it gave up:' }));
  const list = el('div', { className: 'floor-list' });
  for (const idx of ids) list.append(el('span', { className: 'chip-btn', textContent: source.s(idx) }));
  root.append(list);
}

function sparkline(activity) {
  if (!activity || !activity.length || !activity.some((v) => v > 0)) return null;
  const max = Math.max(1, ...activity);
  // activity[0] is the most recent month; lay the bars oldest-to-newest,
  // left to right, the way a calendar reads.
  const bars = activity
    .slice()
    .reverse()
    .map((value) => el('span', { className: 'spark-bar', style: `height:${Math.max(2, Math.round((value / max) * 28))}px` }));
  return el('div', { className: 'sparkline' }, bars);
}

export async function renderBuilding(source, id) {
  const index = await source.index();
  const cols = columnIndex(source.manifest.indexColumns);
  const row = index.find((r) => r[cols.id] === id);
  if (!row) {
    title.textContent = 'Not found';
    root.append(el('p', { textContent: `Building ${id} was not found in this city.` }));
    return;
  }
  const districtId = row[cols.district];
  const buildings = await source.buildingsFor(districtId);
  const building = buildings.find((b) => b.id === id) || {};
  const district = source.districts.find((d) => d.id === districtId);

  title.textContent = source.label(building) || `building ${id}`;
  const flags = source.manifest.flags || {};

  const rows = [
    ['path', source.locked ? '(locked)' : source.s(building.path)],
    ['district', district ? source.districtLabel(district) : String(districtId)],
    ['language', source.s(building.language)],
    ['archetype', building.archetype],
    // #131: a silo's `loc` is its row count; the label says which population.
    building.rows !== null && building.rows !== undefined
      ? ['data rows', (building.rows || 0).toLocaleString()]
      : ['logical lines', (building.loc || 0).toLocaleString()],
    ['floors', String(building.floors || 0)],
    ['documented', `${Math.round((building.docRatio || 0) * 100)}%`],
  ];
  if (flags.churn) {
    rows.push(['commits', String(building.commits || 0)]);
    rows.push(['churn', `${building.churn || 0} lines added + deleted`]);
    rows.push(['under active construction', building.topChurn ? 'yes (top decile of churn)' : 'no']);
  }
  if (flags.recency) rows.push(['recency', `${Math.round(building.recencyDays || 0)} days since last commit`]);
  if (flags.age) {
    rows.push(['age', `${Math.round(building.ageDays || 0)} days old (${building.era})`]);
    rows.push(['new construction', building.isNew ? 'yes' : 'no']);
  }
  if (flags.churn) rows.push(['heat (recent activity)', `${Math.round((building.heat || 0) * 100)}th percentile`]);
  if (flags.centrality) {
    rows.push(['centrality', `${Math.round((building.centrality || 0) * 100)}th percentile`]);
    rows.push(['downtown', building.downtown ? 'yes' : 'no']);
    rows.push(['imported by', `${building.importInDegree || 0} other file(s) (including tests and vendored, best-effort)`]);
  }
  if (flags.authorship) {
    rows.push(['bus factor', building.busFactor
      ? `${building.busFactor}${building.soleTenant ? ' (one author owns almost all of it)' : ''}`
      : building.soleTenant ? '1 (one author owns almost all of it)' : 'shared']);
  }
  if (building.firstAuthor >= 0) rows.push(['built by', source.s(building.firstAuthor)]);
  if (building.lastAuthor >= 0) rows.push(['last edited by', source.s(building.lastAuthor)]);
  if (flags.hotspots && building.isHotspot) rows.push(['hotspot', `#${building.hotspotRank} (frequent change × size)`]);
  if (building.oversized) rows.push(['oversized', `top ${Math.max(1, Math.round((1 - (building.sizePct || 0)) * 100))}% by lines`]);
  if (flags.imports && building.cycle) rows.push(['import cycle', `${building.cycleSize} files`]);
  if (flags.imports && building.orphan) rows.push(['possible dead code', 'not imported (including tests and vendored), untouched 6+ months']);
  if (flags.authorship && building.author >= 0) {
    rows.push(['author', source.s(building.author)]);
    rows.push(['ownership', `${Math.round((building.ownership || 0) * 100)}% of lines`]);
  }
  if (flags.authorship && building.authorShares && building.authorShares.length) {
    rows.push(['authors', building.authorShares.map(([n, share]) => `${source.s(n)} ${Math.round(share * 100)}%`).join(', ')]);
  }
  if (flags.authorship && building.experts && building.experts.length) {
    rows.push(['who to ask', building.experts.map(([n]) => source.s(n)).join(', ')]);
  }
  if (flags.authorship && building.authorCount > 1 && building.ownershipGini != null) {
    const gini = building.ownershipGini;
    rows.push(['ownership spread', `Gini ${gini.toFixed(2)} — ${
      gini >= 0.8
        ? 'effectively one person’s file'
        : gini >= 0.5
          ? 'one person leads, the rest contributed around them'
          : 'roughly an even split between everyone who touched it'
    } (0.00 would be perfectly even; 1.00 is one author)`]);
  }
  if (flags.age && flags.imports && flags.tests && building.zombie) {
    rows.push(['zombie', 'yes — in the oldest quarter of this repository’s life, nothing imports it (excluding tests and vendored), no test covers it and nothing starts there. All four together is a file kept out of habit']);
  }
  // More than one commit, or the ratio is structurally zero rather than measured.
  if (flags.defects && building.commits > 1) {
    rows.push(['reverted', `${Math.round((building.revertRatio || 0) * 100)}% — ${building.revertCommits || 0} of ${building.commits} commits took the change back`]);
  }
  if (flags.codeowners) {
    const declared = (building.declaredOwners || []).map((i) => source.s(i)).join(' ') || 'no rule';
    rows.push(['CODEOWNERS', `${declared}${building.ownerDrift ? ' (drifted: they did not write it)' : ''}`]);
  }
  if (flags.imports) {
    rows.push(['imports', `${building.importsOut || 0} file(s) out, ${building.importInDegree || 0} in (including tests and vendored)`]);
    if (building.instability >= 0) rows.push(['instability', building.instability.toFixed(2)]);
    if (flags.layering && building.violations) rows.push(['layering violations', String(building.violations)]);
  }
  if (flags.tests && (building.untested || (building.testedBy && building.testedBy.length))) {
    rows.push(['tests', building.testedBy && building.testedBy.length
      ? `${building.testedBy.length} linked`
      : building.untestedRisk ? 'none linked (risky)' : 'none linked']);
  }
  if (building.braceComplexity) rows.push(['busiest function', `${building.braceComplexity} decision points`]);
  if (flags.delta && source.manifest.delta) {
    const deltaUnit = building.locUnit === 'rows' ? 'rows' : 'lines';
    rows.push(['since baseline', building.delta
      ? `${building.delta}${building.locDelta ? ` (${building.locDelta > 0 ? '+' : ''}${building.locDelta} ${deltaUnit})` : ''}`
      : building.locDelta ? `${building.locDelta > 0 ? '+' : ''}${building.locDelta} ${deltaUnit}` : 'unchanged']);
    if (building.became && building.became.length) rows.push(['newly flagged', building.became.join(', ')]);
  }
  root.append(metricList(rows));

  // Imports and tests as flyable lists: the edges the overlay draws, by name.
  if (flags.imports || flags.tests) {
    const edges = await source.imports();
    const byId = new Map(index.map((r) => [r[cols.id], r]));
    const label = (otherId) => (source.locked ? `building ${otherId}` : source.s((byId.get(otherId) || [])[cols.path]) || `building ${otherId}`);
    const list = (heading, ids, marks = new Set()) => {
      if (!ids.length) return;
      root.append(el('h2', { textContent: heading }));
      const box = el('div', { className: 'floor-list' });
      for (const otherId of ids.slice(0, 40)) {
        const button = el('button', { className: 'chip-btn', textContent: `${label(otherId)}${marks.has(otherId) ? '  ⛔ against the layering' : ''}` });
        button.addEventListener('click', () => flyTo(otherId));
        box.append(button);
      }
      root.append(box);
    };
    const out = edges.filter(([a]) => a === id);
    list('Imports', out.map(([, b]) => b), new Set(out.filter(([, , v]) => v).map(([, b]) => b)));
    const inbound = edges.filter(([, b]) => b === id);
    list('Imported by', inbound.map(([a]) => a), new Set(inbound.filter(([, , v]) => v).map(([a]) => a)));
    list('Tested by', building.testedBy || []);
  }

  if (flags.churn && building.activity) {
    const spark = sparkline(building.activity);
    if (spark) root.append(el('h2', { textContent: 'Commits per month (last 24 months)' }), spark);
  }

  const flyButton = el('button', { className: 'chip-btn', textContent: 'Fly here in the main window →' });
  flyButton.addEventListener('click', () => flyTo(id));
  root.append(flyButton);

  try {
    const detail = await source.detail(building);
    // A path that crosses a symlink is drawn and never read (analyzer/walk.py's
    // rule), so it has no floors and no source by design rather than because
    // the file is empty. The payload says so; say it to the reader too.
    if (detail.symlink) {
      root.append(el('h2', { textContent: 'Behind a symlink' }));
      root.append(el('p', { className: 'hint', textContent:
        'Nothing was read for this path: it is a symlink, or it sits inside one. A link can point ' +
        'at any file the machine that built this city could read — ~/.ssh/id_rsa, ~/.aws/credentials, ' +
        '/etc/passwd — so zion draws the building and never opens what is behind it. The empty floors ' +
        'and empty source above are that decision, not a broken read. `git ls-files -s` is where the ' +
        'link itself is recorded.' }));
    }
    if (detail.floors && detail.floors.length) {
      // Which of the file's own definitions its linked tests name, and which of
      // the rest are complex enough to be worth naming
      // (analyzer/testmap.py::_attribute_floors). Both are string-table
      // indices like every other name, so a locked city resolves neither and
      // the markers correctly disappear rather than landing on "".
      const names = (indices) => new Set((indices || []).map((i) => source.s(i)).filter(Boolean));
      const tested = names(building.testedFloors);
      const risky = names(building.untestedRiskyFloors);
      if (risky.size) {
        root.append(el('h2', { textContent: 'Covered floor by floor' }));
        root.append(el('p', { className: 'hint', textContent:
          `${risky.size} of this file's definitions ${risky.size === 1 ? 'is' : 'are'} complex enough to be worth a test and no linked test names ${risky.size === 1 ? 'it' : 'them'}. ` +
          'A file is tested by having a test at all; coverage is the finer question, and it is the one that decides whether the next change to a 200-line function is checked.' }));
      }
      root.append(el('h2', { textContent: 'Floors' }));
      const list = el('div', { className: 'floor-list' });
      for (const floor of detail.floors) {
        const resolved = source.s(floor.name);
        const name = (resolved || '(anonymous)') + (floor.isEntrypoint ? ' ⭐' : '');
        const mark = resolved && risky.has(resolved) ? ' · untested'
          : resolved && tested.has(resolved) ? ' · tested' : '';
        list.append(
          el('div', { className: 'floor-row' }, [
            el('span', { className: 'floor-name', textContent: name }),
            el('span', { className: 'floor-kind', textContent: floor.kind }),
            el('span', { className: 'floor-loc', textContent: `${floor.loc} lines` }),
            el('span', {
              className: 'floor-kind',
              textContent: floor.complexity ? `complexity ${floor.complexity}${mark}` : mark.trim(),
            }),
          ])
        );
      }
      root.append(list);
    }
  } catch (error) {
    root.append(el('p', { className: 'hint', textContent: `Floors unavailable: ${error.message}` }));
  }

  if (flags.coupling) {
    const bridges = await source.bridges();
    const related = bridges.filter(([a, b]) => a === id || b === id);
    if (related.length) {
      root.append(el('h2', { textContent: 'Changes together with' }));
      const list = el('div', { className: 'floor-list' });
      const byId = new Map(index.map((r) => [r[cols.id], r]));
      for (const [a, b, count] of related.slice(0, 30)) {
        const otherId = a === id ? b : a;
        const otherRow = byId.get(otherId);
        const name = otherRow ? source.s(otherRow[cols.name]) : `building ${otherId}`;
        const button = el('button', {
          className: 'chip-btn',
          textContent: `${source.locked ? `building ${otherId}` : name} (${count}×)`,
        });
        button.addEventListener('click', () => flyTo(otherId));
        list.append(button);
      }
      root.append(list);
    }
  }
  blindSpots(source, building);
}

export async function renderDistrict(source, id) {
  const district = source.districts.find((d) => d.id === id);
  if (!district) {
    title.textContent = 'Not found';
    root.append(el('p', { textContent: `District ${id} was not found in this city.` }));
    return;
  }
  title.textContent = source.districtLabel(district);
  const breadcrumb = (district.pathSegments || []).map((i) => source.s(i)).join(' / ');
  if (breadcrumb && !source.locked) root.append(el('p', { className: 'hint', textContent: breadcrumb }));
  const flags = source.manifest.flags || {};

  const rows = [
    ['buildings', String(district.buildings)],
    ['logical lines', (district.logicalLoc || 0).toLocaleString()],
    ...(district.rowsLoc ? [['data rows', district.rowsLoc.toLocaleString()]] : []),
    ['documented', `${district.documented} of ${district.buildings}`],
    ['language', source.s(district.primaryLanguage)],
    ['test files', String(district.testFiles)],
    ['data files', String(district.dataFiles)],
    ['tallest', `${Math.round(((district.skyline || {}).maxHeight) || 0)} m`],
    ['README', district.hasReadme ? (source.locked ? '(locked)' : source.s(district.readmeRel)) : 'none'],
  ];
  if (flags.authorship) rows.push(['mayor', source.locked ? '(locked)' : source.s(district.mayor) || 'unknown']);
  if (flags.churn) rows.push(['heat (recent activity)', `${Math.round((district.heat || 0) * 100)}% of scale`]);
  if (flags.age) rows.push(['new files', `${district.newFiles || 0} of ${district.buildings}`]);
  if (flags.centrality) rows.push(['central business district', district.isCbd ? 'yes' : 'no']);
  if (flags.imports) {
    rows.push(['afferent coupling (Ca)', `${district.ca || 0} file(s) elsewhere import something here (design imports)`]);
    rows.push(['efferent coupling (Ce)', `${district.ce || 0} file(s) here import something elsewhere (design imports)`]);
    if (district.instability >= 0) rows.push(['instability Ce/(Ca+Ce)', district.instability.toFixed(2)]);
    // Cohesion answers a different question from coupling, and the difference is
    // the useful part: coupling says how busy the boundary is, cohesion says how
    // much of that traffic stays inside. A folder with high coupling and low
    // cohesion is a namespace, not a module, and that is a split candidate.
    if (district.cohesion === -1) {
      rows.push(['cohesion', 'an island — nothing imports this folder and it imports nothing (design imports, excluding tests and vendored)']);
    } else if (district.cohesion >= 0) {
      rows.push(['cohesion', `${Math.round(district.cohesion * 100)}% of the design imports touching this folder stay inside it (excluding tests and vendored)` +
        (district.cohesion < 0.3 ? ' — a split candidate: the folder name promises a cohesion the code does not have' : '')]);
    }
    const sccs = (source.manifest.dependencies || {}).sccs || [];
    const component = district.scc >= 0 ? sccs[district.scc] : null;
    if (component && component.length) {
      rows.push(['folder cycle', `${component.length} folders import each other in a loop — none of them can be understood, tested or released on its own, whatever their size`]);
    }
    if (flags.layering) rows.push(['layering violations', String(district.violations || 0)]);
  }
  if (flags.tests && district.sourceFiles) {
    rows.push(['tested', `${district.testedFiles} of ${district.sourceFiles} source files (${district.untestedRisk || 0} risky untested)`]);
  }
  if (flags.authorship && district.experts && district.experts.length) {
    rows.push(['who to ask', district.experts.map((e) => `${source.s(e.name)} ${Math.round(e.share * 100)}%`).join(', ')]);
  }
  if (flags.codeowners) rows.push(['CODEOWNERS', `${district.ownerDrift || 0} drifted, ${district.unowned || 0} unowned`]);
  if (flags.delta) rows.push(['changed since baseline', `${district.changed || 0} file(s)`]);
  root.append(metricList(rows));

  if (flags.churn && district.activity) {
    const spark = sparkline(district.activity);
    if (spark) root.append(el('h2', { textContent: 'Commits per month in this folder (last 24 months)' }), spark);
    if (district.activeAuthors && district.activeAuthors.some((v) => v > 0)) {
      root.append(el('h2', { textContent: 'People active per month' }), sparkline(district.activeAuthors));
    }
  }

  const deps = source.manifest.dependencies;
  if (deps && deps.matrix) {
    const name = (otherId) => {
      const other = source.districts.find((d) => d.id === otherId);
      return other ? source.districtLabel(other) : `district ${otherId}`;
    };
    const violating = new Set((deps.violatingPairs || []).map(([a, b]) => `${a}>${b}`));
    const folderList = (heading, rows2) => {
      if (!rows2.length) return;
      root.append(el('h2', { textContent: heading }));
      const box = el('div', { className: 'floor-list' });
      for (const [otherId, count, bad] of rows2) {
        const button = el('button', { className: 'chip-btn', textContent: `${name(otherId)} — ${count}${bad ? '  ⛔ against the layering' : ''}` });
        button.addEventListener('click', () => {
          resetDetailPanel();
          renderDistrict(source, otherId);
        });
        box.append(button);
      }
      root.append(box);
    };
    folderList('Depends on (imports)', deps.matrix.filter((r) => r[0] === id).map((r) => [r[1], r[2], violating.has(`${r[0]}>${r[1]}`)]));
    folderList('Depended on by (imports)', deps.matrix.filter((r) => r[1] === id).map((r) => [r[0], r[2], violating.has(`${r[0]}>${r[1]}`)]));
    folderList('Changes together with (shared commits)', (deps.coupling || [])
      .filter((r) => r[0] === id || r[1] === id)
      .map((r) => [r[0] === id ? r[1] : r[0], r[3], false]));
  }

  const index = await source.index();
  const cols = columnIndex(source.manifest.indexColumns);
  const members = index.filter((r) => r[cols.district] === id).sort((a, b) => b[cols.loc] - a[cols.loc]);

  root.append(el('h2', { textContent: 'Facets' }));
  const facets = buildFacets(members, source.manifest.indexColumns, (i) => source.s(i), () => '');
  const chipRow = el('div', { className: 'floor-list' });
  for (const chip of [...facets.archetypes, ...facets.languages].slice(0, 12)) {
    chipRow.append(el('span', { className: 'chip-btn', textContent: `${chip.label} (${chip.count})` }));
  }
  root.append(chipRow);

  const fileButton = (row) => {
    const buildingId = row[cols.id];
    const button = el('button', {
      className: 'chip-btn',
      textContent: `${source.locked ? `building ${buildingId}` : source.s(row[cols.name])} — ${row[cols.loc]} ${row[cols.archetype] === 'silo' ? 'rows' : 'lines'}`,
    });
    button.addEventListener('click', () => {
      resetDetailPanel();
      if (document.body.classList.contains('detail-page')) {
        // Keep the URL shareable when this is the standalone page; the
        // in-page overlay has no query string of its own to update.
        const params = new URLSearchParams(location.search);
        params.set('b', String(buildingId));
        params.delete('d');
        history.replaceState(null, '', `${location.pathname}?${params}`);
      }
      renderBuilding(source, buildingId);
    });
    return button;
  };

  const filesHeading = el('h2', { textContent: 'Largest files in this district' });
  const filesList = el('div', { className: 'floor-list' });
  const renderFiles = (prefix) => {
    filesHeading.textContent = prefix ? `Files under ${prefix}/` : 'Largest files in this district';
    filesList.innerHTML = '';
    const scoped = prefix ? members.filter((row) => source.s(row[cols.path]).startsWith(`${prefix}/`)) : members;
    for (const row of scoped.slice(0, 20)) filesList.append(fileButton(row));
  };

  // Sub-folders (S13's "first version": a breakdown one level deeper than
  // this district's own block, not a re-layout of the treemap itself -- see
  // analyzer/emit.py::_subfolders_of). Clicking one narrows the file list
  // below by path prefix, without touching the district's geometry at all.
  if (district.subfolders && district.subfolders.length && !source.locked) {
    root.append(el('h2', { textContent: 'Sub-folders' }));
    const subRow = el('div', { className: 'floor-list' });
    let activePrefix = null;
    for (const sub of district.subfolders) {
      const name = source.s(sub.name);
      const chip = el('button', {
        className: 'chip-btn',
        textContent: `${name}/ (${sub.files} files, ${sub.loc} lines${sub.rows ? `, ${sub.rows} rows` : ''})`,
      });
      chip.addEventListener('click', () => {
        activePrefix = activePrefix === name ? null : name;
        renderFiles(activePrefix);
      });
      subRow.append(chip);
    }
    root.append(subRow);
  }

  root.append(filesHeading, filesList);
  renderFiles(null);
  // Last, because it is the frame around everything above rather than another
  // fact about this folder: a reader who stops here should finish knowing what
  // the report did not measure.
  blindSpots(source, null);
}

async function unlockFlow(source) {
  return new Promise((resolve) => {
    vaultForm.hidden = false;
    vaultForm.addEventListener(
      'submit',
      async (event) => {
        event.preventDefault();
        const passphrase = new FormData(vaultForm).get('passphrase');
        const vault = new Vault(source.manifest);
        source.vault = vault;
        try {
          await vault.unlock(String(passphrase || ''));
          await source.unlockStrings();
          vaultForm.hidden = true;
          resolve();
        } catch (error) {
          vault.lock();
          vaultForm.querySelector('.hint').textContent = `Could not unlock: ${error.message}`;
        }
      },
      { once: true }
    );
  });
}

async function boot() {
  const params = new URLSearchParams(location.search);
  const source = new CitySource('.');
  await source.load();
  const locked = (await source.loadStrings()) === null;
  if (locked) await unlockFlow(source);

  const buildingId = params.has('b') ? Number(params.get('b')) : null;
  const districtId = params.has('d') ? Number(params.get('d')) : null;

  const badBuilding = buildingId !== null && !Number.isInteger(buildingId);
  const badDistrict = districtId !== null && !Number.isInteger(districtId);

  if (badBuilding) {
    title.textContent = 'Not found';
    root.append(el('p', { textContent: 'That link does not name a building in this city' }));
  } else if (badDistrict) {
    title.textContent = 'Not found';
    root.append(el('p', { textContent: 'That link does not name a district in this city' }));
  } else if (buildingId !== null) {
    await renderBuilding(source, buildingId);
  } else if (districtId !== null) {
    await renderDistrict(source, districtId);
  } else {
    title.textContent = 'Nothing selected';
    root.append(el('p', { textContent: 'Open this page from a building or district in the main city view.' }));
  }
}

// Only auto-run when loaded as the standalone page (detail.html sets this
// class on <body>). The single-file build imports renderBuilding/
// renderDistrict/resetDetailPanel directly into its own overlay instead,
// reusing the *already loaded* main-window CitySource rather than fetching
// everything a second time.
if (document.body.classList.contains('detail-page')) {
  boot().catch((error) => {
    title.textContent = 'Could not load';
    root.append(el('p', { textContent: error.message }));
  });
}
