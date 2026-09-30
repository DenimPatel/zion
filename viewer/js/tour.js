/**
 * City Hall and the guided tour.
 *
 * City Hall is a synthetic landmark at the centre of the city -- it is not a
 * file, it is the repo's own report card. Its table is the search affordance:
 * clicking a row flies you to that building.
 *
 * It also opens with the orientation brief (analyzer/emit.py::_orientation):
 * what the repository appears to be, where to start reading it, who to ask, the
 * files to worry about, and -- the half that matters most -- what the analyzer
 * was unable to tell the reader about this particular history.
 *
 * The tour is the 30-second "show me this repo" answer: one cinematic stop per
 * district, with a caption built from the same numbers the skyline is built
 * from.
 */

import { columnIndex } from './facets.js';
import { CENSUS_SIGNALS } from './city.js';

export class CityHall {
  constructor(source, dom) {
    this.source = source;
    this.panel = dom.panel;
    this.body = dom.body;
    this.title = dom.title;
    this.onTeleport = null;
    dom.close.addEventListener('click', () => this.hide());
  }

  get open() {
    return !this.panel.hidden;
  }

  hide() {
    this.panel.hidden = true;
  }

  show() {
    const source = this.source;
    const manifest = source.manifest;
    if (source.locked) {
      this.title.textContent = 'City Hall — locked';
      this.body.innerHTML = '';
      const locked = document.createElement('p');
      locked.className = 'hall-summary';
      locked.textContent =
        'This city was built with --encrypt. The report is encrypted along with every ' +
        'path, name and author. Press U, enter the passphrase, and the report appears ' +
        'here without changing a single building.';
      this.body.append(locked);
      this.panel.hidden = false;
      return;
    }
    const stats = manifest.stats;
    const flags = manifest.flags || {};
    const s = (i) => source.s(i);

    this.title.textContent = 'City Hall';
    this.body.innerHTML = '';

    const summary = document.createElement('p');
    summary.className = 'hall-summary';
    // Documentation is not repeated here: the orientation block below answers
    // it with a count and something to do about it, and a number that appears
    // twice in one report reads as emphasis rather than as a second answer.
    summary.textContent =
      `${stats.fileCount.toLocaleString()} buildings in ${stats.districtCount} districts · ` +
      `${stats.logicalLoc.toLocaleString()} logical lines · ` +
      `${stats.districtsWithReadme} of ${stats.districtsTotal} districts have a README.`;
    this.body.append(summary);

    // The brief, before the grade and the tables: it is the question a reader
    // walked into this building to ask.
    const orientation = manifest.orientation;
    if (orientation) {
      this._orientation(orientation, s);
      this._cloneCoverage(manifest, s);
    }

    // The whole city's grade, by the same rule as every folder's.
    const cityGrade = manifest.grade;
    if (cityGrade && cityGrade.grade) {
      const p = document.createElement('p');
      p.className = 'hall-grade';
      const moved = cityGrade.baselineGrade ? cityGrade.score - cityGrade.baselineScore : 0;
      const trend = cityGrade.baselineGrade
        ? ` <span class="grade-trend ${moved > 0.5 ? 'better' : moved < -0.5 ? 'worse' : ''}">` +
          `${moved > 0.5 ? '▲' : moved < -0.5 ? '▼' : '='} ${cityGrade.baselineGrade} at the baseline</span>`
        : '';
      const why = (cityGrade.gradeWhy || []).slice(0, 3).map(([sig, pts]) => `${escapeHtml(sig)} −${pts}`).join(', ');
      p.innerHTML = `Health grade <span class="grade-badge grade-${cityGrade.grade}">${cityGrade.grade}</span> ` +
        `${Math.round(cityGrade.score)} / 100${trend}${why ? ` · most points lost to ${why}` : ''}`;
      this.body.append(p);
    }

    for (const note of stats.notes || []) {
      const p = document.createElement('p');
      p.className = 'hall-note';
      p.textContent = s(note);
      this.body.append(p);
    }

    const section = (heading) => {
      const h = document.createElement('h3');
      h.textContent = heading;
      this.body.append(h);
      const table = document.createElement('table');
      table.className = 'hall-table';
      this.body.append(table);
      return table;
    };

    // Languages
    const langTable = section('Languages');
    for (const row of stats.languages) {
      const tr = document.createElement('tr');
      tr.innerHTML = `<td>${escapeHtml(s(row.name))}</td>` +
        `<td class="num">${row.files}</td>` +
        `<td class="num">${row.loc.toLocaleString()}</td>`;
      langTable.append(tr);
    }

    // Folders -> teleport
    const folderTable = section('Districts (click to fly there)');
    for (const row of stats.folders) {
      // Rows carry the district's key (its full folder path), not its short
      // name: matching on the name missed every nested folder, so those rows
      // neither flew anywhere nor showed a grade.
      const district = manifest.districts.find((d) => d.key === row.name) ||
        manifest.districts.find((d) => d.name === row.name);
      const tr = document.createElement('tr');
      tr.className = 'clickable';
      tr.dataset.folderRow = district ? String(district.id) : '';
      const g = district && district.grade
        ? `<span class="grade-badge grade-${district.grade}">${district.grade}</span>` +
          (district.baselineGrade && district.baselineGrade !== district.grade
            ? `<span class="grade-trend ${district.score > district.baselineScore ? 'better' : 'worse'}">` +
              `${district.score > district.baselineScore ? '▲' : '▼'}${district.baselineGrade}</span>`
            : '')
        : '—';
      tr.innerHTML =
        `<td>${escapeHtml(s(row.name))}</td>` +
        `<td>${g}</td>` +
        `<td class="num">${row.buildings}</td>` +
        `<td class="num">${row.loc.toLocaleString()}</td>` +
        `<td>${row.hasReadme ? 'README' : '—'}</td>`;
      tr.addEventListener('click', () => {
        if (district && this.onTeleport) this.onTeleport({ kind: 'district', district });
      });
      folderTable.append(tr);
    }

    // The main sequence: every folder with enough types to place, by its
    // instability (x) and abstractness (y). Click a dot to fly there.
    const placed = manifest.districts.filter((d) => d.abstractness >= 0 && d.instability >= 0);
    if (placed.length) {
      const h = document.createElement('h3');
      h.textContent = 'The main sequence (click a folder to fly there)';
      this.body.append(h);
      this.body.append(mainSequenceChart(placed, (d) => source.districtLabel(d), (district) => {
        if (this.onTeleport) this.onTeleport({ kind: 'district', district });
      }));
    }

    // Largest files -> teleport
    const fileTable = section('Largest files (click to fly there)');
    for (const row of stats.largestFiles) {
      const tr = document.createElement('tr');
      tr.className = 'clickable';
      tr.innerHTML =
        `<td class="path">${escapeHtml(s(row.path))}</td>` +
        `<td class="num">${row.loc.toLocaleString()}</td>` +
        `<td class="num">${row.floors}</td>`;
      tr.addEventListener('click', () => {
        const building = this.source.buildings.find((b) => b.path === row.path);
        if (building && this.onTeleport) this.onTeleport({ kind: 'building', building });
      });
      fileTable.append(tr);
    }

    if (flags.authorship && stats.authors.length) {
      const authorTable = section('Authors');
      for (const row of stats.authors) {
        const tr = document.createElement('tr');
        tr.innerHTML = `<td>${escapeHtml(s(row.name))}</td>` +
          `<td class="num">${row.lines.toLocaleString()}</td>` +
          `<td class="num">${row.files}</td>`;
        authorTable.append(tr);
      }
    }

    this._dependencyMatrix(manifest, s);
    this._folderHealth(manifest);
    this._harbour(manifest, s);
    this._census(manifest);

    this.panel.hidden = false;
  }
}

/**
 * The orientation brief (analyzer/emit.py::_orientation): what this city is,
 * where to start, who to ask, what to fear, and -- the half that matters most --
 * what the analyzer could not tell the reader about this repository's history.
 *
 * Every name passes through the string table, and every row that names a file
 * holds that file's building id rather than its path, so this block reads the
 * same way a locked city's every other panel does: names withheld, numbers and
 * structure intact. The name behind an id lives in `index.json`
 * (`analyzer/emit.py::INDEX_COLUMNS`), which main.js fetches before City Hall
 * can be opened, so the tables fill on a resolved promise rather than a load.
 *
 * `heaviest` is deliberately not rendered: the "Largest files" table below is
 * the same ten files by the same rule, and a report that lists them twice reads
 * as two findings rather than as one restated.
 */
CityHall.prototype._orientation = function _orientation(o, s) {
  // The analyzer's own words for a risk are legend ids ("hotspots oversized",
  // `_risk_reasons`), so the reader is told which signals fired and can look
  // each one up in the City Guide instead of being told "risky" and nothing
  // else. `LEGEND_SPEC`'s labels are whole sentences and would fill the table,
  // so these are the short names -- one per id the analyzer can put there.
  const RISK_SIGNALS = {
    zombie: 'a zombie', hotspots: 'a hotspot', oversized: 'oversized',
    defects: 'defect-prone', untested: 'risky and untested', hubs: 'a hub',
    cycles: 'in an import cycle', orphans: 'possibly dead code',
    knowledge: 'its owner has left', codes: 'breaks a declared building code',
    debt: 'written-down debt',
  };
  const why = (reasonIdx) =>
    s(reasonIdx)
      .split(' ')
      .map((id) => RISK_SIGNALS[id] || id)
      .join(' · ');

  const heading = document.createElement('h3');
  heading.textContent = 'What this city is';
  this.body.append(heading);
  const purpose = o.purpose >= 0 ? s(o.purpose) : '';
  const lede = document.createElement('p');
  lede.className = 'hall-summary';
  lede.textContent = purpose
    ? `Its own README opens with “${purpose}”. Everything below is measured from the code, not taken from that sentence.`
    : 'No top-level README, so nobody has written down what this repository is for. What follows is measured from the code.';
  this.body.append(lede);

  const glance = document.createElement('table');
  glance.className = 'hall-table';
  for (const [label, value] of [
    ['Documented', `${Math.round((o.docCoverage || 0) * 100)}%`],
    ['Where to start', `${(o.entryPoints || []).length} files`],
    ['Top risks', `${(o.topRisks || []).length} files`],
  ]) {
    const tr = document.createElement('tr');
    tr.innerHTML = `<td>${escapeHtml(label)}</td><td class="num">${escapeHtml(value)}</td>`;
    glance.append(tr);
  }
  this.body.append(glance);

  const entries = (o.entryPoints || []).filter((id) => id >= 0);
  if (entries.length) {
    const h = document.createElement('h3');
    h.textContent = 'Where to start (click a file to fly there)';
    this.body.append(h);
    const note = document.createElement('p');
    note.className = 'hall-note';
    note.textContent =
      'The files that declare an entry point, most depended-on first. Everything else in the city hangs off these; ' +
      'they are the shortest route from a newcomer to the shape of the thing.';
    this.body.append(note);
    this._buildingTable(entries, [
      { label: 'file', path: true },
      { label: 'lines', value: (row, col) => (row[col.loc] || 0).toLocaleString() },
      { label: 'imported by', value: (row, col) => String(row[col.fanin] || 0) },
      { label: 'documented', value: (row, col) => `${Math.round((row[col.doc] || 0) * 100)}%` },
    ]);
  }

  const risks = (o.topRisks || []).filter(([id]) => id >= 0);
  if (risks.length) {
    const h = document.createElement('h3');
    h.textContent = 'Top risks (click a file to fly there)';
    this.body.append(h);
    const note = document.createElement('p');
    note.className = 'hall-note';
    note.textContent =
      'The files carrying the most architect’s signals at once. Each row names the signals, not a verdict: ' +
      'the City Guide explains what every one of them means.';
    this.body.append(note);
    this._buildingTable(
      risks.map(([id]) => id),
      [
        { label: 'file', path: true },
        { label: 'lines', value: (row, col) => (row[col.loc] || 0).toLocaleString() },
        { label: 'why', text: (row, col, id) => why((o.topRisks.find((r) => r[0] === id) || [])[1]) },
      ]
    );
  }

  const ask = (o.whoToAsk || []).filter(([name]) => name >= 0);
  if (ask.length) {
    const h = document.createElement('h3');
    h.textContent = 'Who to ask';
    this.body.append(h);
    const note = document.createElement('p');
    note.className = 'hall-note';
    note.textContent =
      'Recency-weighted authorship across the whole repository: what each person wrote, halved for every six ' +
      'months since they last committed. The first name is the one to interrupt.';
    this.body.append(note);
    const table = document.createElement('table');
    table.className = 'hall-table';
    for (const [name, share] of ask) {
      const tr = document.createElement('tr');
      tr.innerHTML = `<td>${escapeHtml(s(name))}</td><td class="num">${Math.round((share || 0) * 100)}%</td>`;
      table.append(tr);
    }
    this.body.append(table);
  }

  // The half no other surface says out loud: every legend entry the degeneration
  // rules switched off, and where the analyzer gave a reason, the reason. An
  // empty row in a city is otherwise indistinguishable from a quiet one.
  const blind = (o.blind || []).map((idx) => s(idx)).filter(Boolean);
  if (blind.length) {
    const h = document.createElement('h3');
    h.textContent = 'What this city cannot tell you';
    this.body.append(h);
    // The analyzer's reason for a disabled entry is one of its own `flags.notes`,
    // and those notes are printed in full a few lines below. Repeating the
    // sentence here would print the same paragraph twice on one screen, so a
    // reason already on the page is left to the note and the line keeps the id.
    const alreadySaid = new Set((this.source.manifest.stats.notes || []).map((idx) => s(idx)));
    const said = blind.map((entry) => {
      const cut = entry.indexOf(': ');
      return cut >= 0 && alreadySaid.has(entry.slice(cut + 2)) ? entry.slice(0, cut) : entry;
    });
    const note = document.createElement('p');
    note.className = 'hall-note';
    note.textContent =
      'This repository’s history is too degenerate for the following measurements, so the city draws nothing for ' +
      'them and every table above is silent on them. Each line is a legend id; where the analyzer gave a reason, ' +
      'the sentence itself is one of the notes printed below:';
    this.body.append(note);
    for (const entry of said) {
      const p = document.createElement('p');
      p.className = 'hall-summary';
      p.textContent = entry;
      this.body.append(p);
    }
  }
};

/**
 * The clone pass's blind spots, stated where the twin links are read
 * (`manifest.clones`, analyzer/emit.py::_clones_meta).
 *
 * A twin list that silently dropped pairs or skipped the biggest files is the one
 * thing this project promises never to show, so the two limits are printed here
 * rather than left for the reader to assume away. Neither threshold is quoted:
 * the byte cap the analyzer used is not in the manifest, so the copy says "too
 * large" instead of inventing a number.
 */
CityHall.prototype._cloneCoverage = function _cloneCoverage(manifest, s) {
  const meta = manifest.clones;
  if (!meta) return;
  const dropped = meta.pairsTruncated || 0;
  const skipped = (meta.oversizedSources || []).map((idx) => s(idx)).filter(Boolean);
  if (!dropped && !skipped.length) return;
  const h = document.createElement('h3');
  h.textContent = 'Copied code: what was never compared';
  this.body.append(h);
  const note = document.createElement('p');
  note.className = 'hall-summary';
  const parts = [`${meta.pairs || 0} twin pairs found.`];
  if (dropped) {
    parts.push(
      `Pairs are ranked and the strongest ${meta.pairCap} kept, so ${dropped} further ` +
        `${dropped === 1 ? 'pair was' : 'pairs were'} dropped: the twin links in this city are the clearest ones, not all of them.`
    );
  }
  if (skipped.length) {
    parts.push(
      `${skipped.length} source ${skipped.length === 1 ? 'file was' : 'files were'} too large to fingerprint at all, ` +
        `so no twin could ever be found for ${skipped.length === 1 ? 'it' : 'them'}: ${skipped.join(', ')}.` +
        (skipped.length >= meta.oversizedLimit ? ` That list is itself capped at ${meta.oversizedLimit}, so there may be more.` : '')
    );
  }
  note.textContent = parts.join(' ');
  this.body.append(note);
};

/**
 * A table with one clickable row per building id.
 *
 * `columns` is `[{label, path?, text | value}]`: a `path` column takes the
 * file's own path, a `text` column returns a string, and a `value` column is
 * right-aligned as a number. Each column reads the index by name, never by
 * position (`analyzer/emit.py::INDEX_COLUMNS`).
 */
CityHall.prototype._buildingTable = function _buildingTable(ids, columns) {
  const source = this.source;
  const table = document.createElement('table');
  table.className = 'hall-table';
  const head = document.createElement('tr');
  for (const column of columns) {
    // A right-aligned column's heading is right-aligned with it, the way the
    // tables below this one do it.
    const th = document.createElement('td');
    if (column.value) th.className = 'num';
    th.textContent = column.label;
    head.append(th);
  }
  table.append(head);
  this.body.append(table);
  // A row that cannot be resolved is left out rather than filled with a zero:
  // an unresolvable id is an emitter's problem, and printing "0 lines" for it
  // would be a number the analyzer never produced.
  source.index().then(
    (rows) => {
      const col = columnIndex(source.manifest.indexColumns);
      const byId = new Map(rows.map((row) => [row[col.id], row]));
      let missing = 0;
      for (const id of ids) {
        const row = byId.get(id);
        if (!row) {
          missing++;
          continue;
        }
        const tr = document.createElement('tr');
        tr.className = 'clickable';
        tr.dataset.buildingRow = String(id);
        const cell = (text, cls) => {
          const td = document.createElement('td');
          if (cls) td.className = cls;
          td.textContent = text;
          tr.append(td);
        };
        for (const column of columns) {
          if (column.path) cell(source.s(row[col.path]) || source.s(row[col.name]) || `building ${id}`, 'path');
          else if (column.text) cell(column.text(row, col, id), null);
          else cell(column.value(row, col, id), 'num');
        }
        tr.addEventListener('click', () => this._flyToBuilding(id));
        table.append(tr);
      }
      if (missing) {
        const p = document.createElement('p');
        p.className = 'hall-note';
        p.textContent = `${missing} of ${ids.length} entries could not be resolved to a building and are not listed.`;
        this.body.append(p);
      }
    },
    () => {
      // index.json is geometry, not text, and is present in every build; if it
      // genuinely did not load there is nothing honest to put in these rows.
    }
  );
  return table;
};

/**
 * Fly to a building named by id.
 *
 * A building's record lives in its district's chunk, so a file the streamer has
 * not made resident yet is reached through its own folder instead: the row
 * still gets the reader to the right block, and the building opens itself as
 * that block streams in.
 */
CityHall.prototype._flyToBuilding = function _flyToBuilding(id) {
  if (!this.onTeleport) return;
  const source = this.source;
  const building = source.buildings.find((b) => b.id === id);
  if (building) {
    this.onTeleport({ kind: 'building', building });
    return;
  }
  source.index().then((rows) => {
    const col = columnIndex(source.manifest.indexColumns);
    const row = rows.find((r) => r[col.id] === id);
    const district = row && source.manifest.districts[row[col.district]];
    if (district) this.onTeleport({ kind: 'district', district });
  }, () => {});
};

/**
 * The dependency structure matrix: rows import columns. Only the folders with
 * the most cross-folder imports, so it stays a readable square; a cell with a
 * red outline holds an import against the layering. Click a row to fly there.
 */
CityHall.prototype._dependencyMatrix = function _dependencyMatrix(manifest, s) {
  const deps = manifest.dependencies;
  if (!deps || !deps.matrix || !deps.matrix.length) return;
  const involvement = new Map();
  for (const [a, b, n] of deps.matrix) {
    involvement.set(a, (involvement.get(a) || 0) + n);
    involvement.set(b, (involvement.get(b) || 0) + n);
  }
  // The busiest folders, ordered from least to most stable: leaves first,
  // foundations last. In that order a clean layering has every import above
  // the diagonal, so anything below it points the wrong way.
  const inst = (id) => {
    const d = manifest.districts[id];
    return d && d.instability >= 0 ? d.instability : 0.5;
  };
  const ids = [...involvement.entries()].sort((x, y) => y[1] - x[1]).slice(0, 12).map(([id]) => id)
    .sort((a, b) => inst(b) - inst(a) || a - b);
  const cells = new Map(deps.matrix.map(([a, b, n]) => [`${a}>${b}`, n]));
  const violating = new Set((deps.violatingPairs || []).map(([a, b]) => `${a}>${b}`));
  const max = Math.max(1, ...deps.matrix.map((r) => r[2]));
  const name = (id) => {
    const district = manifest.districts[id];
    return district ? this.source.districtLabel(district) : String(id);
  };
  const h = document.createElement('h3');
  h.textContent = 'Dependencies between folders (row imports column)';
  this.body.append(h);
  const note = document.createElement('p');
  note.className = 'hall-note';
  const rules = deps.rules >= 0 ? s(deps.rules) : '';
  note.textContent = `${deps.violations} import(s) against the layering` +
    (rules && rules !== 'majority' ? ` (rules: ${rules}).` : ' (without a .zion/rules.json: folder pairs that import both ways).') +
    ' Folders run from leaves (unstable) to foundations (stable): in a clean layering every import sits above the diagonal.';
  this.body.append(note);
  const table = document.createElement('table');
  table.className = 'hall-matrix';
  const head = document.createElement('tr');
  head.append(document.createElement('th'));
  ids.forEach((id, index) => {
    const th = document.createElement('th');
    th.className = 'col';
    th.textContent = `${index + 1}`;
    th.title = name(id);
    head.append(th);
  });
  table.append(head);
  ids.forEach((row, index) => {
    const tr = document.createElement('tr');
    tr.className = 'clickable';
    const th = document.createElement('th');
    th.textContent = `${index + 1}. ${name(row)}`;
    tr.append(th);
    for (const col of ids) {
      const td = document.createElement('td');
      const n = cells.get(`${row}>${col}`) || 0;
      if (row === col) td.className = 'self';
      else if (n) {
        td.textContent = String(n);
        td.style.background = `rgba(77, 163, 255, ${(0.15 + 0.75 * (n / max)).toFixed(2)})`;
        td.title = `${name(row)} imports ${name(col)}: ${n}`;
        if (violating.has(`${row}>${col}`)) td.classList.add('violating');
      }
      tr.append(td);
    }
    tr.addEventListener('click', () => {
      const district = manifest.districts[row];
      if (district && this.onTeleport) this.onTeleport({ kind: 'district', district });
    });
    table.append(tr);
  });
  this.body.append(table);

  if (deps.coupling && deps.coupling.length) {
    const h2 = document.createElement('h3');
    h2.textContent = 'Folders that change together';
    this.body.append(h2);
    const coupling = document.createElement('table');
    coupling.className = 'hall-table';
    for (const [a, b, pairs, commits] of deps.coupling) {
      const tr = document.createElement('tr');
      tr.innerHTML = `<td>${escapeHtml(name(a))} ↔ ${escapeHtml(name(b))}</td><td class="num">${pairs} pairs</td><td class="num">${commits} commits</td>`;
      coupling.append(tr);
    }
    this.body.append(coupling);
  }
};

/** One row per folder: instability, tests, who to ask. The architect's table. */
CityHall.prototype._folderHealth = function _folderHealth(manifest) {
  const flags = manifest.flags || {};
  if (!flags.imports && !flags.tests && !flags.authorship) return;
  const h = document.createElement('h3');
  h.textContent = 'Folders: coupling, tests and who to ask';
  this.body.append(h);
  const table = document.createElement('table');
  table.className = 'hall-table';
  const head = document.createElement('tr');
  head.innerHTML = '<td>folder</td><td class="num">Ca</td><td class="num">Ce</td><td class="num">I</td>' +
    '<td class="num" title="abstractness: share of abstract classes">A</td>' +
    '<td class="num" title="distance from the main sequence |A + I - 1|">D</td><td class="num">tested</td><td>ask</td>';
  table.append(head);
  const rows = [...manifest.districts].sort((a, b) => (b.ca + b.ce) - (a.ca + a.ce) || b.logicalLoc - a.logicalLoc).slice(0, 24);
  for (const district of rows) {
    const tr = document.createElement('tr');
    tr.className = 'clickable';
    const inst = district.instability >= 0 ? district.instability.toFixed(2) : '—';
    const tested = district.sourceFiles ? `${district.testedFiles}/${district.sourceFiles}` : '—';
    const ask = (district.experts || []).map((e) => this.source.s(e.name)).filter(Boolean).slice(0, 2).join(', ') || '—';
    const abst = district.abstractness >= 0 ? district.abstractness.toFixed(2) : '—';
    const dist = district.distance >= 0 ? district.distance.toFixed(2) : '—';
    const zone = district.zone ? ` title="zone of ${district.zone}" class="num zone-${district.zone}"` : ' class="num"';
    tr.innerHTML = `<td>${escapeHtml(this.source.districtLabel(district))}</td><td class="num">${district.ca || 0}</td>` +
      `<td class="num">${district.ce || 0}</td><td class="num">${inst}</td><td class="num">${abst}</td>` +
      `<td${zone}>${dist}</td><td class="num">${tested}</td><td>${escapeHtml(ask)}</td>`;
    tr.addEventListener('click', () => {
      if (this.onTeleport) this.onTeleport({ kind: 'district', district });
    });
    table.append(tr);
  }
  this.body.append(table);
};

/** The harbour: third-party packages by how many files import them. */
CityHall.prototype._harbour = function _harbour(manifest, s) {
  const ext = manifest.externals;
  if (!ext || !ext.packages || !ext.packages.length) return;
  const h = document.createElement('h3');
  h.textContent = `Harbour: ${ext.total} external package${ext.total === 1 ? '' : 's'}`;
  this.body.append(h);
  const manifests = (ext.manifests || []).map(s).filter(Boolean);
  const note = document.createElement('p');
  note.className = 'hall-note';
  note.textContent = manifests.length
    ? `Checked against ${manifests.join(', ')}. ` +
      `${ext.undeclared.length} imported but not declared, ${ext.unused.length} declared but never imported.`
    : 'No requirements / pyproject / package.json found, so nothing can be called undeclared.';
  this.body.append(note);
  const table = document.createElement('table');
  table.className = 'hall-table';
  for (const [name, ecosystem, files, folders, declared] of ext.packages.slice(0, 20)) {
    const tr = document.createElement('tr');
    const flag = manifests.length ? (declared ? 'declared' : 'NOT declared') : '';
    tr.innerHTML = `<td>${escapeHtml(s(name))}</td><td>${escapeHtml(ecosystem)}</td>` +
      `<td class="num">${files}</td><td class="num">${folders}</td><td${declared ? '' : ' class="zone-pain"'}>${flag}</td>`;
    table.append(tr);
  }
  this.body.append(table);
};

/**
 * The census: this repository's own history, build over build.
 *
 * `census.json` keeps the totals of the last thirty builds into the *output
 * directory*, one per commit, counts only. A first build therefore has exactly
 * one entry, and the honest thing to print for one entry is a sentence saying
 * so -- a one-row table of the current totals reads as a trend that does not
 * exist yet, and a heading with nothing under it reads as a bug. The road map
 * item was "census in City Hall and the report"; this is the City Hall half,
 * and the empty case is stated rather than drawn.
 *
 * The signal names are `CENSUS_SIGNALS` from city.js, which is the one list
 * that maps `analyzer/history.py::SIGNALS` to the key `history.py::totals`
 * files it under -- schema, so it reads the same while the city is locked. A
 * signal absent from this build's history is left out rather than drawn as
 * zero, for the same reason the colonnade leaves it out.
 */
CityHall.prototype._census = function _census(manifest) {
  const builds = manifest.census || [];
  const h = document.createElement('h3');
  h.textContent = 'Census: how this repository has been getting';
  this.body.append(h);
  if (builds.length < 2) {
    const note = document.createElement('p');
    note.className = 'hall-note';
    note.textContent = builds.length
      ? 'This is the first build in this output directory. Rebuild to start a census: every later build ' +
        'into the same directory adds one row, and the columns below are what they will be compared on.'
      : 'No census yet. Build this repository again into the same output directory and every build from ' +
        'then on is counted here.';
    this.body.append(note);
    return;
  }
  const first = builds[0].totals || {};
  const last = builds[builds.length - 1].totals || {};
  // A census is a change, so a column that has never moved is not news; a
  // signal the history does not carry at all is a different thing again and is
  // left out entirely, rather than drawn as a column of zeroes.
  const carried = CENSUS_SIGNALS.filter((signal) => builds.some((build) => signal.key in (build.totals || {})));
  const columns = carried.filter((signal) => Number(last[signal.key] || 0) !== Number(first[signal.key] || 0));
  const note = document.createElement('p');
  note.className = 'hall-note';
  note.textContent = `The last ${builds.length} builds into this output directory, oldest first. ` +
    (columns.length
      ? `${columns.length} of ${carried.length} tracked signals have moved since the first of them.`
      : `None of the ${carried.length} tracked signals has moved since the first of them.`);
  this.body.append(note);
  if (!columns.length) return;
  const table = document.createElement('table');
  table.className = 'hall-table';
  const head = document.createElement('tr');
  head.innerHTML = '<td>signal</td><td class="num">first</td><td class="num">now</td><td class="num">change</td>';
  table.append(head);
  for (const signal of columns) {
    const from = Number(first[signal.key] || 0);
    const to = Number(last[signal.key] || 0);
    const change = to - from;
    const tr = document.createElement('tr');
    // Rising is worse for every signal here; `files` and `loc` are in the table
    // too and rising is not worse for them, so they are marked apart.
    const neutral = signal.key === 'files' || signal.key === 'loc';
    tr.className = change === 0 ? 'same' : neutral ? 'info' : change > 0 ? 'worse' : 'better';
    tr.innerHTML = `<td>${escapeHtml(signal.name)}</td><td class="num">${from.toLocaleString()}</td>` +
      `<td class="num">${to.toLocaleString()}</td>` +
      `<td class="num">${change > 0 ? '+' : ''}${change.toLocaleString()}</td>`;
    table.append(tr);
  }
  this.body.append(table);
};

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (c) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])
  );
}

/** "3 hotspots" / "1 hotspot": the caption's inline counts. */
const files = (n, one, many) => `${n} ${n === 1 ? one : many || `${one}s`}`;

/**
 * One sentence about a district, carrying the most interesting true thing about
 * it.
 *
 * The caption used to be six counts in a row, which described a district the
 * way a spreadsheet does. A tour is read once, in motion, so each stop gets the
 * one thing a newcomer would want told about it, and the shape of the block
 * only when nothing is wrong with it. Every claim below is a field on the
 * district record (`analyzer/emit.py::_district_extras` and `_grade_fields`);
 * where the record cannot support a claim the clause is not written, which is
 * why the list is a ladder of `if`s rather than a template with holes in it.
 */
function districtCaption(district, s) {
  const name = s(district.key) || `District ${district.id}`;
  const claims = [];

  if (district.zone === 'pain') {
    claims.push('everything leans on it and almost none of it is abstract — the zone of pain, a listed building nobody can renovate without a flood map');
  }
  if (district.grade) {
    // A grade is recomputed at the baseline the same way, so the pair says
    // which way the folder is going rather than only where it is.
    const score = district.score - district.baselineScore;
    const moved = district.baselineGrade && district.baselineGrade !== district.grade
      ? `, ${score > 0.5 ? 'up' : score < -0.5 ? 'down' : 'unchanged'} from ${district.baselineGrade} at the baseline`
      : '';
    claims.push(`health grade ${district.grade}${moved}`);
  }
  if (district.knowledgeRisks) {
    claims.push(`${files(district.knowledgeRisks, 'file')} written by someone who has not committed here in six months, so the next change to ${district.knowledgeRisks === 1 ? 'it' : 'them'} is unguided`);
  }
  if (district.hotspots) {
    claims.push(`${files(district.hotspots, 'hotspot')} — big, and changing faster than anything else around ${district.hotspots === 1 ? 'it' : 'them'}`);
  }
  if (district.cohesion === -1) {
    claims.push('an island: nothing imports it and it imports nothing');
  } else if (district.cohesion >= 0 && district.cohesion < 0.3) {
    const share = Math.round(district.cohesion * 100);
    claims.push(
      `barely wired to itself — ${share < 1 ? 'almost none' : `only ${share}%`} of the imports touching this folder stay inside it, which is what a folder that wants splitting looks like`
    );
  }
  if (district.untestedRisk) {
    claims.push(`${files(district.untestedRisk, 'risky file')} in ${district.untestedRisk === 1 ? 'it' : 'them'} with no test at all`);
  }
  if (district.cycles) {
    claims.push(`${files(district.cycles, 'import cycle')} running through it`);
  }
  if (!district.hasReadme && district.buildings) {
    claims.push(
      district.documented < district.buildings
        ? `no README, and only ${district.documented} of ${district.buildings} files documented — nothing in here explains itself to a newcomer`
        : 'no README — nothing in this folder explains itself to a newcomer'
    );
  }

  if (!claims.length) {
    return (
      `${name} — ${files(district.buildings, 'building')} and ` +
      `${district.logicalLoc.toLocaleString()} logical lines, ${district.documented} of them documented. ` +
      'An ordinary block: no hotspot, no absent owner, no cycle and no untested-risk file among them.'
    );
  }
  // One claim is the headline; a second is its own sentence, so a stop reads as
  // two thoughts rather than as a list with commas in it.
  const second = claims[1] ? ` ${claims[1][0].toUpperCase()}${claims[1].slice(1)}.` : '';
  return `${name} — ${claims[0]}.${second}`;
}

/**
 * The guided tour: one continuous route, not a sequence of jumps.
 *
 * The first version flew to a district, stopped, and flew again. That looked
 * broken for two compounding reasons, and the fix is shaped by both:
 *
 *  1. `CameraFlight` writes straight to the camera and never touches the fly
 *     camera's own position. The moment a leg ended, the render loop fell
 *     through to `fly.update()`, which re-applied the fly camera's stored state
 *     and snapped the view back home. Hence "it comes to home after each tour".
 *  2. Restarting a flight per stop meant re-deciding the camera every couple of
 *     seconds, which reads as a series of lurches rather than a route.
 *
 * So the tour now owns the camera for its whole duration and follows a single
 * closed spline through every stop, slowing into each one and accelerating out,
 * returning to where it began and carrying on. The fly camera is kept in step
 * every frame, so handing control back moves the camera not at all.
 */

const MIN_LEG_SECONDS = 1.8;
const MAX_LEG_SECONDS = 5.5;
const CRUISE_SPEED = 60; // metres per second, before normalising

// A whole circuit is paced to roughly this long, so a 4-district village and a
// 30-district city both read as a tour rather than a sprint or a crawl.
// Each stop gets a dwell as long as its travel leg, so the camera actually
// stops and holds on what the caption is describing -- twice the time per stop
// compared with travelling straight through.
const DWELL_FACTOR = 1.0;
// How far toward its target the camera drifts while holding on a stop.
const DWELL_PUSH = 0.06;
const SECONDS_PER_STOP = 6.8;
const MIN_CIRCUIT_SECONDS = 20;
const MAX_CIRCUIT_SECONDS = 150;

// Hard ceiling on camera speed. The circuit target above fits a normal repo,
// but on a wide city (vLLM: 16 stops over ~25 km) squeezing every leg into it
// crossed 2.6 km in 3.4 s. A leg too long for its share of the circuit is
// stretched until it peaks at this speed, so a big city gets a longer tour
// rather than a sprint. smootherStep peaks at 15/8 of its average velocity.
const MAX_PEAK_SPEED = 350; // metres per second
const SMOOTHERSTEP_PEAK = 15 / 8;
const DWELL_FLOOR = 0.6;

// A tour of 320 districts is not a tour. Beyond this, stops are sampled evenly
// so the circuit stays an overview, and the label says so.
const MAX_TOUR_STOPS = 32;

/** Zero velocity at both ends, so the camera eases into each stop. */
function smootherStep(t) {
  const x = Math.max(0, Math.min(1, t));
  return x * x * x * (x * (x * 6 - 15) + 10);
}

export class Tour {
  constructor(THREE, source, camera, flight, dom) {
    this.THREE = THREE;
    this.source = source;
    this.camera = camera;
    this.flight = flight;
    this.dom = dom; // { container, caption, label, fly }
    this.running = false;
    this.paused = false;
    this.stopIndex = -1;
    this.route = null;
    this.phase = 'lead';
    this.elapsed = 0;
    // The memo behind `stops`, and the `source.locked` value it was built at.
    this._stops = null;
    this._stopsLocked = null;
  }

  /**
   * One stop per district, carrying a sentence about it as the caption.
   *
   * Capped at `MAX_TOUR_STOPS`, sampled evenly, because a 320-district city
   * should still produce a watchable tour.
   *
   * Memoised, because this rebuilt every stop, eye point, target and caption on
   * every read -- and the self-test reads it three times. The memo is keyed on
   * `source.locked` as well, because the captions carry district names: without
   * that, a reader who unlocked the city mid-session would be left touring a
   * set of captions that still said "(locked)" forever.
   */
  get stops() {
    const source = this.source;
    if (this._stops && this._stopsLocked === source.locked) return this._stops;
    const manifest = source.manifest;
    const s = (i) => source.s(i);
    const all = manifest.districts;
    const districts =
      all.length <= MAX_TOUR_STOPS
        ? all
        : Array.from({ length: MAX_TOUR_STOPS }, (_, i) =>
            all[Math.floor((i * all.length) / MAX_TOUR_STOPS)]
          );
    this.sampledFrom = all.length;
    const stops = districts.map((district) => {
      const [x, z, w, h] = district.rect;
      const span = Math.max(w, h);
      const height = Math.max(24, district.skyline.maxHeight);
      return {
        district,
        eye: [x + w / 2 - span * 0.42, height * 1.35 + 18, z + h / 2 + span * 0.5],
        target: [x + w / 2, height * 0.35, z + h / 2],
        caption: districtCaption(district, s),
      };
    });
    this._stops = stops;
    this._stopsLocked = source.locked;
    return stops;
  }

  start() {
    if (this.running) {
      this.stopTour();
      return;
    }
    const stops = this.stops;
    if (!stops.length) return;
    const THREE = this.THREE;

    const eyePoints = stops.map((stop) => new THREE.Vector3(...stop.eye));
    const lookPoints = stops.map((stop) => new THREE.Vector3(...stop.target));

    // Where the camera is now, and the point it is currently looking toward.
    const from = this.camera.position.clone();
    const forward = new THREE.Vector3(0, 0, -1).applyQuaternion(this.camera.quaternion);
    const lookFrom = from.clone().addScaledVector(forward, 60);

    // Phase 1: one arcing approach from wherever the camera happens to be to the
    // first stop, so the tour never begins by teleporting.
    const approach = from.distanceTo(eyePoints[0]);
    this.lead = {
      from,
      to: eyePoints[0].clone(),
      lookFrom,
      lookTo: lookPoints[0].clone(),
      // A vertical arc, so the approach lifts over the skyline rather than
      // ploughing through it.
      lift: Math.min(140, Math.max(18, approach * 0.22)),
      duration: Math.max(
        Math.min(MAX_LEG_SECONDS * 1.4, Math.max(MIN_LEG_SECONDS, approach / CRUISE_SPEED)),
        // The arc's lift adds to the chord, so allow for it.
        (SMOOTHERSTEP_PEAK * (approach + 2 * Math.min(140, Math.max(18, approach * 0.22)))) / MAX_PEAK_SPEED
      ),
    };

    // Phase 2: a closed loop through every stop, so the last leg genuinely
    // returns to the starting point and continues from there.
    this.route = {
      eye: new THREE.CatmullRomCurve3(eyePoints, true, 'catmullrom', 0.5),
      look: new THREE.CatmullRomCurve3(lookPoints, true, 'catmullrom', 0.5),
      stops,
      legTimes: [],
      legStarts: [],
      total: 0,
    };
    // Raw leg times from distance, then scaled together so the circuit lands
    // near its target length. Scaling keeps the relative pacing -- long legs
    // still take longer -- while stopping a wide city from being crossed at
    // several hundred metres per second.
    const raw = [];
    for (let i = 0; i < stops.length; i++) {
      const next = (i + 1) % stops.length;
      const distance = eyePoints[i].distanceTo(eyePoints[next]);
      raw.push(Math.min(MAX_LEG_SECONDS, Math.max(MIN_LEG_SECONDS, distance / CRUISE_SPEED)));
    }
    const rawTotal = raw.reduce((sum, value) => sum + value, 0);
    const target = Math.min(
      MAX_CIRCUIT_SECONDS,
      Math.max(MIN_CIRCUIT_SECONDS, stops.length * SECONDS_PER_STOP)
    );
    const factor = 1 + DWELL_FACTOR;
    const scale = rawTotal > 0 ? target / (rawTotal * factor) : 1;

    // The spline does not move evenly with its parameter, so a leg's peak
    // speed depends on its fastest stretch, not its length: sample the metres
    // covered per unit of leg parameter and keep the largest.
    const legStretch = (i) => {
      const samples = 48;
      let most = 0;
      let last = this.route.eye.getPoint(i / stops.length);
      for (let k = 1; k <= samples; k++) {
        const point = this.route.eye.getPoint((i + k / samples) / stops.length);
        most = Math.max(most, point.distanceTo(last) * samples);
        last = point;
      }
      return most;
    };

    // Travel stretches for speed; dwells stretch less (DWELL_FLOOR of the leg),
    // so a long leg still ends in a real hold without a 12-second pause.
    this.route.dwellTimes = [];
    let accumulated = 0;
    for (let i = 0; i < raw.length; i++) {
      const scaled = raw[i] * scale;
      const travel = Math.max(scaled, (SMOOTHERSTEP_PEAK * legStretch(i)) / MAX_PEAK_SPEED);
      this.route.dwellTimes.push(Math.max(scaled * DWELL_FACTOR, travel * DWELL_FLOOR));
      this.route.legTimes.push(travel);
      this.route.legStarts.push(accumulated);
      accumulated += travel;
    }
    this.route.total = accumulated;

    // Interleave a dwell at every stop with the travel between stops. Building
    // the schedule explicitly keeps "hold here" and "move there" as separate,
    // readable states instead of hiding the pause inside an easing curve.
    this.route.segments = [];
    let clock = 0;
    for (let i = 0; i < stops.length; i++) {
      const dwell = this.route.dwellTimes[i];
      this.route.segments.push({ type: 'dwell', stop: i, start: clock, duration: dwell });
      clock += dwell;
      this.route.segments.push({
        type: 'travel',
        from: i,
        to: (i + 1) % stops.length,
        start: clock,
        duration: this.route.legTimes[i],
      });
      clock += this.route.legTimes[i];
    }
    this.route.total = clock;

    this.phase = 'lead';
    this.elapsed = 0;
    this.stopIndex = -1;
    this.running = true;
    this._setPaused(false);
    this.dom.container.hidden = false;
    this._announce(0);
    this.update(0);
  }

  stopTour() {
    this.running = false;
    this._setPaused(false);
    this.dom.container.hidden = true;
    // Leave the fly camera exactly where the tour left the view, so releasing
    // control does not move the camera at all.
    this._syncFly();
  }

  /**
   * Hold the tour where it is. The camera stays put, the caption and the
   * district highlight stay on, and `resume()` carries on from this moment.
   */
  pause() {
    if (!this.running || this.paused) return false;
    this._setPaused(true);
    return true;
  }

  resume() {
    if (!this.running || !this.paused) return false;
    this._setPaused(false);
    return true;
  }

  togglePause() {
    return this.paused ? this.resume() : this.pause();
  }

  _setPaused(paused) {
    this.paused = paused;
    const button = this.dom.pause;
    if (!button) return;
    button.textContent = paused ? 'Resume' : 'Pause';
    button.setAttribute('aria-pressed', String(paused));
    button.title = paused ? 'Resume the tour (K)' : 'Pause the tour (K)';
    this.dom.container.classList.toggle('paused', paused);
  }

  get progress() {
    if (!this.running || !this.route) return 0;
    if (this.phase === 'lead') return 0;
    return Math.max(0, Math.min(1, this.elapsed / this.route.total));
  }

  /** Jump straight to the next stop, for when the tour is taking too long. */
  skipToNext() {
    if (!this.running || !this.route || this.phase !== 'loop') return false;
    const index = this._segmentAt(this.elapsed);
    for (let i = index + 1; i < this.route.segments.length; i++) {
      if (this.route.segments[i].type === 'dwell') {
        this.elapsed = this.route.segments[i].start;
        return true;
      }
    }
    // Past the last dwell: wrap to the first.
    this.elapsed = 0;
    return true;
  }

  _segmentAt(elapsed) {
    const segments = this.route.segments;
    for (let i = segments.length - 1; i >= 0; i--) {
      if (elapsed >= segments[i].start) return i;
    }
    return 0;
  }

  _announce(index) {
    if (index === this.stopIndex) return;
    this.stopIndex = index;
    const stop = this.route.stops[index];
    const total = this.route.stops.length;
    const sampled =
      this.sampledFrom && this.sampledFrom > total ? ` of ${this.sampledFrom} districts` : '';
    this.dom.label.textContent = `Tour ${index + 1} / ${total}${sampled}`;
    this.dom.caption.textContent = stop.caption;
    // Tell the viewer which block is being described, so there is something to
    // look at while the camera holds.
    if (this.dom.onStop) this.dom.onStop(stop.district, index);
  }

  /** Advance the tour. Returns true when it drove the camera this frame. */
  update(dt) {
    if (!this.running || !this.route) return false;
    // Paused: keep placing the camera at the frozen moment (so N can still
    // jump to the next stop and hold there) but let no time pass.
    if (this.paused) dt = 0;
    this.elapsed += dt;

    if (this.phase === 'lead') {
      const t = Math.min(1, this.elapsed / this.lead.duration);
      const eased = smootherStep(t);
      const position = this.lead.from.clone().lerp(this.lead.to, eased);
      position.y += Math.sin(Math.PI * eased) * this.lead.lift;
      const target = this.lead.lookFrom.clone().lerp(this.lead.lookTo, eased);
      this._place(position, target);
      if (t >= 1) {
        this.phase = 'loop';
        this.elapsed = 0;
        this.stopIndex = -1;
        this._announce(0);
      }
      this._syncFly();
      return true;
    }

    // Phase 2: continuous loop of dwells and travels. Wrap rather than stop, so
    // the route never doubles back on itself.
    if (this.elapsed >= this.route.total) {
      this.elapsed -= this.route.total;
      this.stopIndex = -1;
    }

    const segment = this.route.segments[this._segmentAt(this.elapsed)];
    const legs = this.route.stops.length;

    if (segment.type === 'dwell') {
      // Hold on the stop. A slow drift inward keeps it from looking frozen
      // while still not moving away from what is being described.
      const local = Math.max(0, Math.min(1, (this.elapsed - segment.start) / segment.duration));
      const u = segment.stop / legs;
      const position = this.route.eye.getPoint(u);
      const target = this.route.look.getPoint(u);
      const push = DWELL_PUSH * local;
      position.lerp(target, push);
      this._announce(segment.stop);
      this._place(position, target);
    } else {
      const local = Math.max(0, Math.min(1, (this.elapsed - segment.start) / segment.duration));
      const eased = smootherStep(local);
      // `getPoint`, not `getPointAt`: parameterising by segment is what makes one
      // leg correspond to exactly one stop, which is what the easing assumes.
      const u = (segment.from + eased) / legs;
      // Announce the destination, so the highlight is already on the block the
      // camera is approaching.
      this._announce(segment.to);
      // Unwind the dwell's inward drift over the leg rather than dropping it:
      // starting back at the bare spline point snapped the camera by 6% of the
      // stop's viewing distance (~90m on a wide city) every time it moved off.
      const position = this.route.eye.getPoint(u);
      const target = this.route.look.getPoint(u);
      position.lerp(target, DWELL_PUSH * (1 - eased));
      this._place(position, target);
    }
    this._syncFly();
    return true;
  }

  _place(position, target) {
    this.camera.position.copy(position);
    this.camera.lookAt(target);
  }

  /**
   * Keep the fly camera in step with the tour camera.
   *
   * Without this, the render loop hands control back to a fly camera still
   * sitting wherever the tour began, and the view snaps.
   */
  _syncFly() {
    const fly = this.dom.fly;
    if (!fly) return;
    fly.position.copy(this.camera.position);
    const THREE = this.THREE;
    const forward = new THREE.Vector3(0, 0, -1).applyQuaternion(this.camera.quaternion);
    fly.yaw = Math.atan2(-forward.x, -forward.z);
    fly.pitch = Math.asin(Math.max(-1, Math.min(1, forward.y)));
  }
}

/**
 * Martin's main-sequence chart as inline SVG: instability on x, abstractness
 * on y, the ideal line A + I = 1 from top-left to bottom-right, and the two
 * zones it warns about shaded in the corners it avoids.
 */
function mainSequenceChart(districts, labelOf, onPick) {
  const NS = 'http://www.w3.org/2000/svg';
  const size = 260;
  const pad = 30;
  const inner = size - pad * 2;
  const x = (i) => pad + i * inner;
  const y = (a) => pad + (1 - a) * inner;
  const make = (tag, attrs, text) => {
    const node = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
    if (text) node.textContent = text;
    return node;
  };
  const svg = make('svg', { viewBox: `0 0 ${size} ${size}`, class: 'main-sequence', role: 'img', 'aria-label': 'abstractness against instability per folder' });
  svg.append(make('rect', { x: pad, y: pad, width: inner, height: inner, class: 'ms-frame' }));
  // Zone of pain: bottom-left (stable, concrete). Zone of uselessness: top-right.
  svg.append(make('path', { d: `M${x(0)},${y(0)} L${x(0.35)},${y(0)} A${inner * 0.35},${inner * 0.35} 0 0 0 ${x(0)},${y(0.35)} Z`, class: 'ms-zone-pain' }));
  svg.append(make('path', { d: `M${x(1)},${y(1)} L${x(0.65)},${y(1)} A${inner * 0.35},${inner * 0.35} 0 0 0 ${x(1)},${y(0.65)} Z`, class: 'ms-zone-useless' }));
  svg.append(make('line', { x1: x(0), y1: y(1), x2: x(1), y2: y(0), class: 'ms-line' }));
  svg.append(make('text', { x: x(0) + 4, y: y(0) - 6, class: 'ms-zone' }, 'zone of pain'));
  svg.append(make('text', { x: x(1) - 4, y: y(1) + 14, class: 'ms-zone', 'text-anchor': 'end' }, 'zone of uselessness'));
  svg.append(make('text', { x: size / 2, y: size - 6, class: 'ms-axis', 'text-anchor': 'middle' }, 'instability I →'));
  const yLabel = make('text', { x: 10, y: size / 2, class: 'ms-axis', 'text-anchor': 'middle', transform: `rotate(-90 10 ${size / 2})` }, 'abstractness A →');
  svg.append(yLabel);
  const biggest = Math.max(1, ...districts.map((d) => d.logicalLoc || 1));
  for (const d of districts) {
    const r = 3 + 7 * Math.sqrt((d.logicalLoc || 1) / biggest);
    const dot = make('circle', {
      cx: x(d.instability), cy: y(d.abstractness), r,
      class: `ms-dot ${d.zone ? `ms-${d.zone}` : d.distance > 0.5 ? 'ms-far' : 'ms-near'}`,
      tabindex: 0,
    });
    dot.append(make('title', {}, `${labelOf(d)} · A ${d.abstractness.toFixed(2)} · I ${d.instability.toFixed(2)} · D ${d.distance.toFixed(2)}`));
    dot.addEventListener('click', () => onPick(d));
    dot.addEventListener('keydown', (event) => { if (event.key === 'Enter') onPick(d); });
    svg.append(dot);
  }
  return svg;
}
