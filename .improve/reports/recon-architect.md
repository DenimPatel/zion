# Recon — Architect

Repo: `/Users/pvrun/Desktop/Denim/git/zion` · branch `improve/auto-20261002` · base `ca6db55`
Scope read: `zion.py`, `analyzer/**`, `viewer/**`, `tests/**`, `tools/`, `docs/`, `vendor/`, `.github/workflows/`.
Measured, not estimated: line counts from `wc -l`, references from repo-wide `grep -r` excluding `.kilo/worktrees/` and `out/`.

---

## 1. Architecture in one paragraph

Zion is a single-shot, pure-stdlib Python compiler from "a git repository" to "a static 3D website", plus an ES-module/three.js viewer that renders it. `zion.py` is the only executable; it does no analysis itself and instead composes six stages, each owned by a module and each timed on a shared stage clock: **`analyzer/walk.py`** enumerates files (git-first via `git ls-files`, falling back to a disk walk); **`analyzer/gitmeta.py`** makes one `git log --numstat` pass into authorship/churn/coupling/fix/revert facts; **`analyzer/parse/`** turns each file into a `ParseResult` of language, floors, imports, doc ratio, debt markers and clone fingerprints; **`analyzer/metrics.py::analyze()`** assembles one `FileMetrics` dataclass per file (~90 fields) and then calls a fixed, ordered set of "finalizer" modules — `health`, `owners`, `testmap`, `deps`, `clones`, `_finalize_zombies`, `reconcile_decision_points` — which mutate the same records in place; **`analyzer/layout.py::build_layout()`** turns the records into nested rectangular districts and places every building on a plot (`archetype`, `height`, `footprint` are computed earlier in `metrics.py`); and **`analyzer/emit.py::emit_city()`** serialises everything into an interned-string JSON contract — `city.json` (the manifest), `d/NNNN.json` district chunks, `f/NNNN.json` floor detail, `f/NNNN.src` source blobs, `index.json` (34-column filter table), `strings.bin`, `ext.bin`, `bridges.json`, `imports.json`, `summary.json`/`census.json` — and then copies `viewer/` and `vendor/three.module.js` into the same directory so the output *is* the website. The viewer's only entry point is `viewer/js/main.js`, which loads the manifest, streams district chunks around the camera (`stream.js`), and builds one giant `CityMesh` (`city.js`, 2 790 lines) out of geometry assembled in `viewer/js/parts/*`; every other viewer module is a single-purpose collaborator imported by `main.js`. Two parallel read-only views of the same analysis exist for non-3D consumers: `analyzer/report.py` (`zion.py report`, Markdown/JSON + a CI gate) and `zion.py stats`.

---

## 2. Entry points

| File | Invoked how | What it does |
|---|---|---|
| `zion.py` | `python3 zion.py <subcommand>`; also imported by `tests/*.py` (`tests/test_cli.py::run_zion` shells out; `tests/test_cli.py`, `test_golden.py` import `zion.main`/`zion.derive_self_test`) | argparse CLI, 6 subcommands, `main(argv) -> int` at `zion.py:738` |
| `zion.py stats` | CLI | `prepare_analysis()` → text report, or `--json` payload (`zion.py:144`) |
| `zion.py build` | CLI | `prepare_analysis()` → `build_layout()` → `emit_city()` (`zion.py:266`) |
| `zion.py serve` | CLI | builds if `city.json` missing, then `http.server` on `127.0.0.1:8765`, optional `--open` (`zion.py:376`) |
| `zion.py report` | CLI | `build_report()` + `evaluate_gates()` + `render_markdown()`; exit 1 on gate failure (`zion.py:330`) |
| `zion.py bench generate` | CLI | `bench/generate_repo.py::generate()` — synthetic repo for scale testing (`zion.py:447`) |
| `zion.py selftest [--check]` | CLI | `derive_self_test(main.js)` derives the viewer's check counts; `--check` diffs them against README.md/CLAUDE.md (`zion.py:565`, `:607`) |
| `viewer/index.html` | URL `http://127.0.0.1:<port>/` or `file://…/city.html` | the city; boots `js/main.js` via `await import('./js/main.js')` (`viewer/index.html:334`) |
| `viewer/detail.html` | URL `detail.html?building=<id>` or `?district=<id>` | standalone per-building/district report, boots `js/detail.js` (`viewer/detail.html:30`) |
| `tools/verify_city.mjs` | `node tools/verify_city.mjs --city out --out .verify-shots` | Playwright visual/behavioural harness; prints one JSON report. Only Node file in the repo |
| `analyzer/emit.py::emit_city()` / `build_manifest()` / `build_single_file()` | Python import | the emit contract; `build_manifest` is explicitly documented as a public entry point (`emit.py:2102`) |
| `analyzer/parse/__init__.py::parse_file/parse_text` | Python import | single-file parse API used by `metrics.analyze` |
| `.github/workflows/pages-vllm.yml` | `push` to `main`, weekly cron, manual | checks out vLLM, runs `python3 zion.py build vllm -o _site`, deploys to GitHub Pages |
| `bench/generate_repo.py` | import from `cmd_bench` | the only consumer of the generator |

---

## 3. Data pipeline, step by step

### Hop 0 — CLI dispatch
`zion.py:665 build_parser()` → `zion.py:738 main()` → `args.func(args)`.
Every subcommand starts at **`zion.py:50 prepare_analysis(root, include_noise, max_buildings)`**:

```python
walk    = FileWalker(root, include_noise=..., max_buildings=...).walk()   # zion.py:51
git     = read_git_index(os.path.abspath(root), {e.rel for e in walk.files})  # zion.py:52
analysis= analyze(os.path.abspath(root), walk.files, git, include_noise=...)   # zion.py:53
```

### Hop 1 — Enumeration (`analyzer/walk.py`, 267 lines)
* `FileWalker.walk()` (`walk.py:225`) resets and starts the stage clock (`analyzer/history.py::StageClock`).
* `_is_git_worktree` (`:161`) → `_git_files` (`:170`, `git ls-files -z`) else `_disk_walk` (`:185`, `os.walk` filtered by `NOISE_DIRS`/`NOISE_FILES`/`NOISE_SUFFIXES`, `:31`–`:74`).
* `_classify` (`:144`) → `FileEntry` (`:106`): `rel, abs, name, size, is_binary`.
* `WalkResult` (`:119`) carries `source` (`git` | `walk` | `walk-all`), `noise_excluded`, `truncated`.
* Entries are sorted by `rel` and truncated to `entries[:max_buildings]` (`walk.py:260-263`) — the cut is **alphabetical**, which `emit.py:2014-2026` documents at length in `meta.truncation.rule`.

### Hop 2 — Git facts (`analyzer/gitmeta.py`, 486 lines)
* `read_git_index(root, candidates, rev=None)` (`gitmeta.py:256`) → `_read_git_index` (`:268`): one `git log --numstat` subprocess, parsed by `_iter_blocks` (`:237`) with `RECORD`/`FIELD` separators.
* Produces `FileGit` (`:86`, per file: `commits, churn, first_ts, last_ts, authors, ownership_share, activity[24], recent_churn, heat, fix_commits, revert_commits, author_buckets`) and `GitIndex` (`:139`, repo level: `available, head, first_ts, last_ts, author_count, active_dates, commit_count, coupling, bulk_commits`).
* `_finalize_activity` (`:431`) fills the 30-day `ACTIVITY_BUCKETS` heat decay; `is_fix` (`:72`, `FIX_RE`) and `is_revert` (`:81`, `REVERT_RE`) are the two fix vocabularies.
* `history.py:548 analyze_revision()` re-enters this module against a temp `git archive` for `--compare REV`.

### Hop 3 — Parsing (`analyzer/parse/`, 2 153 lines)
* Dispatch: `parse/__init__.py:377 parse_file(path, name, is_binary)` → binary short-circuit → `DATA_EXTS` streamed by `tabular.parse_data_file` (`:386`) → else `parse_text` (`:279`).
* `parse_text` (`:279`) = `_parse_text_inner` (`:312`, extension dispatch, never raises — any exception degrades to `generic_parse` with `confidence="low"` and a `parse_error` string) **plus** `scan_debt` (`:256`) **plus** `clones.fingerprint` (`:287`).
* Per-language parsers, each returning `ParseResult` (`:64`):
  * `python_ast.py:329 parse_python` — `ast`, with `match`/`case` fallback heuristics (`_match_fallback:221`).
  * `brace.py:497 parse_brace` — hand-written scanner for C-family/JS/TS/Go/Rust (`_strip:255`, `_scan_quoted:159`, `_scan_substitution:214`, `_regex_end:117`).
  * `markup.py` — `parse_markdown:34`, `parse_html:121`, `parse_stylesheet:343`.
  * `notebook.py:35 parse_notebook` — cell-aware floors.
  * `tabular.py` — `count_json_rows:89`, `parse_data_file:197`, `parse_data:228`; streams in 64 KiB chunks, constant memory.
  * `filenames.py` — `is_test_name:60`, `is_config_name:88`. **Dead in production** (see §4).
* Output type: `Floor` (`:28`: `name, kind, line, end_line, loc, depth, doc, complexity, abstract`) and `ParseResult` (`:64`: `language, logical_loc, physical_lines, floors, imports, packages, rows, doc_lines, class_count, abstract_count, debt, debt_markers, fingerprints, confidence, parse_error`).

### Hop 4 — Metrics (`analyzer/metrics.py`, 1 520 lines)
* `compute_flags(git)` (`:585`) → `RepoFlags` (`:472`): the 24 named gates that decide which legend rows are meaningful at all. Every gate carries a prose reason in `flags.notes`.
* `analyze()` (`:624`) is the hub:
  1. per file: `parse_file` → `height_for` (`:157`) → `archetype_for` (`:229`) → `footprint_for` (`:170`) → construct `FileMetrics` (`:310`, **162-line dataclass, ~90 fields**) → copy `FileGit` fields onto it → `debt`/`debt_markers` written together (`:717-718`).
  2. `assign_code_archetypes` (`:268`) — relative tower/slab split once 8+ code files exist.
  3. `_finalize_time_signals` (`:809`) — age tertiles, `is_new`, `heat` percentile.
  4. `_finalize_downtown` (`:1382`) — import resolution, in-degree, `centrality`, `downtown`.
  5. **The fixed finalizer order** (`:768-795`), imports made lazily to break the import cycle:
     `finalize_health(analysis, git)` → `finalize_owners` → `finalize_tests` → `finalize_deps` → `finalize_clones` → `_finalize_zombies` → `reconcile_decision_points` → `IMPORT_GRAPH_NOTE` appended last → `analysis.folder_rollup = folder_rollup(analysis)`.
* The finalizers, in order of size: `health.py:272 finalize_health` (hotspots, knowledge risk, oversized, orphans, `strongly_connected:207` cycles, `_finalize_defects:396`, `_finalize_trend:442`, `_finalize_hubs:517`, `_finalize_depth:565`, `_finalize_impact:724`, `_finalize_floor_risks:676`); `owners.py:327 finalize_owners` (experts, `ownership_gini:95`, CODEOWNERS via `parse_codeowners:268`/`load_codeowners:292`, drift); `testmap.py:216 finalize_tests` (test→source links by import and by stem `test_stem:71`, per-floor attribution `_attribute_floors:297`, risk `floor_confidence:173`); `deps.py:389 finalize_deps` (manifest parsing `_pyproject:135`/`_package_json:306`, undeclared/unused); `clones.py:210 finalize_clones` (winnowed fingerprints, `fingerprint:158`); `grades.py:96 grade` (A–F, `WEIGHTS:38`, `CUTS:67`).

### Hop 5 — Layout (`analyzer/layout.py`, 864 lines)
* `build_layout(analysis, depth=None)` (`:512`) → `_build_layout` (`:517`, **172 lines**).
* `choose_depth` (`:285`) picks the district depth from `district_band` (`:41`, `MIN_DISTRICTS=4` … `MAX_DISTRICTS_LARGE=400`) unless `--district-depth`.
* `_build_layout` calls `_treemap` (`:331`) → `_folder_tree` (`:738`)/`_collapse` (`:768`) → `_road_allowance` (`:783`) → `_place_node` (`:809`) → `_streets_around` (`:427`) → `_city_hall_scale` (`:378`) → `_spread_over_bands` (`:456`) → `_grid_for` (`:493`), then `_district_health` (`:837`) and `_region_totals` (`:854`).
* Layout calls back into analysis at `:683`: `from .architecture import finalize_architecture` — **this is where districts exist, so this is where layering/main-sequence/zones/clones-notes/teams/doc-drift/byte-story are computed** (`architecture.py:595 finalize_architecture`, 160 lines).
* Output: `CityLayout` (`:191`) → `bounds, districts[], streets[], road_widths, regions[], city_hall()`; `DistrictLayout` (`:141`) → `key, rect, buildings[], PlacedBuilding[] (x,y,width,depth)`, counts, `mayor`, `grade`.

### Hop 6 — Emit (`analyzer/emit.py`, 3 187 lines) — the contract
`emit_city()` (`:2781`):
1. optional `crypto.prepare(passphrase)` (`:2801`) → AES-256-GCM + PBKDF2 framing (`crypto.py:40 derive_key`, `:73 frame`, `:107 Encryptor`, multiprocess above 256 KiB).
2. `history.summarize` (`:2811`) → `history.previous_baseline` (`:2814`) → `history.apply_delta` (`:2815`) → `history.census` (`:2818`) → `history.drain_faults` (`:2822`).
3. `build_manifest()` (`:2828`, then **again** at `:3009` after the string table is complete — the first call's dict is discarded but its interning side effects are not; `emit.py:2996-3009` explains why).
4. Per-district chunks `d/{id:04d}.json` (`:2862`) from `_building_record` (`:2294`, **151 lines, ~120 keys per building**).
5. `bridges.json` (`:2907`, capped at `MAX_BRIDGES=2000`, ranked) and `imports.json` (`:2943`, `MAX_IMPORT_EDGES=300_000`, **not** ranked — sorted by source id, so the cut is alphabetical-by-district; documented in the cap note at `:2927-2942`).
6. `index.json` + `ext.bin` (`:2948`, `:2952`) from `_build_index` (`:2445`) over `INDEX_COLUMNS` (`:2241`, 34 columns).
7. Floor detail queued as `(path, bytes, needs_encryption, record_id)` (`:2962`), encrypted **in one batch** (`:2982-2991`), then written (`:2993`).
8. `city.json` written (`:3010`), then `history.write_summaries`/`write_census` (`:3012-3013`).
9. `install_viewer(out_dir)` (`:3015` → `:2136`) copies `index.html`, `detail.html`, `css/hud.css`, the whole `viewer/js/**` tree **as a tree** (`:2160`, so `js/parts/` survives) and `vendor/three.module.js`.
10. `build_single_file` (`:3017` → `:3088`) optionally inlines everything as base64 into `city.html` with an import-map rewrite (`_rewrite_module_specifiers:3046`); refused above `SINGLE_FILE_MAX_BYTES = 32 MiB` or `SINGLE_FILE_MAX_BUILDINGS = 5000`.

### Hop 7 — Viewer render (`viewer/`)
* `viewer/index.html:8-14` importmap `three` → `./vendor/three.module.js`; `:334` `await import('./js/main.js')` inside try/catch with a visible boot-error panel (`:296-326`).
* `main.js:8012 boot()`:
  `CitySource.load` → `loadStrings` (`loader.js:116`/`:163`) → `new Vault` (`vault.js:222`) → `new SkyRig` (`sky.js:9`) → `createCityHall` (`city.js:4292`) → `new DistrictStreamer` (`stream.js:13`) → `loadAll()` if ≤600 buildings else `update()` around the camera centre (`main.js:8080-8086`) → `source.index()` / `extTable()` / `imports()` → `rebuildCity(resident)` (`main.js:2584` → `city.js:1360 CityMesh.build`) → cameras (`cameras.js` Fly/Orbit/Top/CameraFlight, `collision.js` Grid/Walk) → `Interior` (`interior.js:157`), `Inspector` (`inspector.js:633`), `CityHall` (`tour.js:21`), `Tour` (`tour.js:995`), `SelectionOverlay` (`selection.js:324`), `MiniMap` (`minimap.js:65`), `MapLabels` (`labels.js`), `GoToPalette` (`palette.js:155`), `Notes` (`notes.js:49`) → `renderGuide()` → `requestAnimationFrame(frame)` (`main.js:5165`).
* The **only** path by which viewer modules are loaded: `main.js` imports 20 modules; `city.js` and `shapes.js` import `parts/*`; `parts/*` import `primitives.js`. No dynamic imports, no bundler, no npm.
* Each frame: `stream.update()` → `rebuildCity()` when the LOD centre moves → `city.recolour(lens)` / `applyFilter` / `setTimeline` / `setLayerVisible` → `renderer.render`.

---

## 4. Module inventory

### `analyzer/` (17 files, 12 630 lines)

| File | Lines | Responsibility | Used? |
|---|---:|---|---|
| `analyzer/__init__.py` | 1 | package marker | n/a |
| `analyzer/walk.py` | 267 | git-first enumeration, noise rules, binary sniffing | live — `zion.py:51` |
| `analyzer/gitmeta.py` | 486 | one `git log --numstat` pass → `GitIndex`/`FileGit` | live — `zion.py:52`, `health.py` |
| `analyzer/parse/__init__.py` | 428 | `Floor`/`ParseResult`, extension dispatch, `parse_file`, debt scan | live — `metrics.py:643` |
| `analyzer/parse/python_ast.py` | 392 | Python AST floors/imports/complexity/abstractness | live |
| `analyzer/parse/brace.py` | 627 | hand-written scanner for ~20 C-family languages | live — largest parser |
| `analyzer/parse/markup.py` | 441 | Markdown, HTML, CSS/SCSS/LESS | live |
| `analyzer/parse/tabular.py` | 257 | streamed CSV/TSV/JSON/JSONL/parquet row counting | live |
| `analyzer/parse/notebook.py` | 112 | `.ipynb` cell floors | live |
| `analyzer/parse/filenames.py` | 102 | `is_test_name`, `is_config_name`, `CONFIG_NAMES` | **DEAD in production** — only `tests/test_parsers.py:18,888` imports it. Its `TEST_DIR_SEGMENTS`/`TEST_FILE_PATTERNS`/`CONFIG_NAMES` duplicate `analyzer/metrics.py:33-53` with **different contents** (13 config names vs 40+) |
| `analyzer/metrics.py` | 1 520 | `FileMetrics`/`RepoFlags`/`RepoAnalysis`, `analyze()` hub, rank/percentile helpers | live — the hub |
| `analyzer/health.py` | 882 | hotspots, orphans, cycles, defects, trend, hubs, depth, impact, floor risk | live — finalizer 1 |
| `analyzer/owners.py` | 420 | experts, ownership Gini, CODEOWNERS + drift | live — finalizer 2. `folder_authors:175` / `folder_recent_authors:196` are **test-only** (the shared body `_folder_people:151` is live) |
| `analyzer/testmap.py` | 414 | test→source links, per-floor attribution | live — finalizer 3. `DistrictTests:334` + `district_test_coverage:353` + `_coverage:390` are **test-only** |
| `analyzer/deps.py` | 465 | third-party package manifests, undeclared/unused | live — finalizer 4 |
| `analyzer/clones.py` | 282 | winnowed fingerprints, twin detection | live — finalizer 5 |
| `analyzer/grades.py` | 195 | A–F grade per folder + at-baseline grade | live (called from `emit.py:460`) |
| `analyzer/architecture.py` | 1 162 | layering rules, folder matrix, main sequence, zones, hidden coupling, teams, doc drift, byte story | live — `layout.py:683`. `clone_twin:833` is **dead**: never called in `analyzer/`, only `tests/test_architecture.py`; the live twin rule is `clones.py:210` (`SHARE_RATIO`/`SHARE_ABSOLUTE`) — **two implementations of the same bar** |
| `analyzer/layout.py` | 864 | depth choice, nested treemap, roads, regions, plots, City Hall | live — `zion.py:146,272,335` |
| `analyzer/history.py` | 579 | `summary.json`, delta baseline, census, stage clock, fault list, `--compare` checkout | live — `zion.py:65`, `emit.py:24` |
| `analyzer/crypto.py` | 158 | AES-256-GCM framing, PBKDF2-HMAC-SHA256 (310 k iters), process pool | live — `emit.py:2801`, `?rawkey=` |
| `analyzer/emit.py` | 3 187 | `LEGEND_SPEC` (53 entries), `INDEX_COLUMNS` (34), `FLAG_*`/`FLAG2_*` bitmasks, manifest, chunks, index, string table, viewer install, single-file | live — `zion.py:28,297` |
| `analyzer/report.py` | 961 | `build_report:476`, `evaluate_gates:693`, `render_markdown:738` | live — `zion.py:332` |
| `bench/generate_repo.py` | 257 | synthetic 50k repo generator | live — `zion.py:448` |

Also note: `analyzer/parse/__init__.py:412 count_physical_lines` is **test-only** (production counts newlines from the already-decoded source via `_count_physical:406`); `analyzer/metrics.py:1345 design_edges` is **not called by `architecture.py`** even though `metrics.py:1371` names it as the folder-matrix source — `architecture.py:641-651` rolls its own edge loop. That is real, documented, live duplication.

### `viewer/js/` (30 files, ~27 400 lines) + `viewer/js/parts/` (7 files, 3 041 lines)

| File | Lines | Responsibility | Used? |
|---|---:|---|---|
| `js/main.js` | **8 237** | the app: state, HUD/legend/filter/health-panel render, pointer+keyboard, timeline, view links, `boot()`, and `runSelfTest()` (lines 5 377–7 987, **2 610 lines / 200 `check(` calls**) | live; 0 exports, imported only by `index.html` |
| `js/city.js` | **4 687** | `CityMesh` class (`:1336`–`:4126`, **59 methods, 2 790 lines**) + `createCityHall:4292`, `createImpostors:4577`, lens/colour maths, prop budgets, textures | live — `main.js`, `inspector.js`, `tour.js`, `selection.js` |
| `js/inspector.js` | 2 206 | the selected-building panel, text digest, `gradeFact:605`, `Inspector:633` | live — `main.js` |
| `js/tour.js` | 1 459 | `CityHall:21` (the panel + content), `Tour:995` (scripted camera), `SIGNAL_NAMES:742` | live — `main.js` |
| `js/facade.js` | 472 | deterministic per-building facade variation, `hash32:55`/`stableHue:70`, `patchFacade:380` | live — `city.js`, `main.js` |
| `js/facets.js` | 818 | query language (`parseQuery:666`, `runQuery:726`, `HELP:119`), `FLAG_BITS:14`/`FLAG_BITS2:58` **hand-maintained mirror of `emit.py:2187-2236`**, `buildFacets:766`, `similarity:571` | live — `main.js`, `detail.js`, `palette.js`, `tour.js` |
| `js/minimap.js` | 758 | 2D plan minimap, click-to-fly, scrub, zoom | live — `main.js` |
| `js/selection.js` | 737 | `SelectionOverlay:324` (flow arcs, blast radius), `blastRadius:260`, `linkSummary:247`, `PlanFlows:667` | live — `main.js` |
| `js/cameras.js` | 625 | `FlyCamera:14`, `OrbitCamera:188`, `TopCamera:405`, `CameraFlight:584` | live — `main.js` |
| `js/palette.js` | 589 | Ctrl+K fuzzy go-to (`fuzzyMatch:110`, `GoToPalette:155`) | live — `main.js` |
| `js/detail.js` | 559 | `renderBuilding:140`, `renderDistrict:340`, `resetDetailPanel:35` — used by **both** `detail.html` and the in-page overlay | live — `main.js`, `detail.html` |
| `js/interior.js` | 558 | walking inside a building, room-by-room source (`Interior:157`, `ROOM_LIMITS:105`) | live — `main.js` |
| `js/vault.js` | 342 | `Vault:222` unlock, `isEncryptedFrame:55`, `proceduralAddress:38`, disclosure text | live — `loader.js`, `detail.js`, `main.js` |
| `js/labels.js` | 320 | DOM map labels for regions/districts/streets with distance budgets | live — `main.js`. **File is detected as `data` by `file(1)`** because of a non-UTF-8 byte; worth a look |
| `js/collision.js` | 290 | `CollisionGrid:19`, `WalkCamera:161` | live — `main.js` |
| `js/loader.js` | 264 | `CitySource:71` — the **only** data-access layer; `embeddedBuffer:18` serves the single-file build | live — `main.js`, `detail.js` |
| `js/primitives.js` | 267 | `tag:32`, `box:39`, `mergeParts:143`, `paintByPart:255` — the shared geometry kit | live — `parts/*`, `shapes.js`, `selection.js` |
| `js/shapes.js` | 119 | LOD tier dispatch (`farGeometry:90`, `nearGeometry:95`, `midGeometry:112`) + re-exports of `civic`/`construction` geometry | live — `city.js` |
| `js/notes.js` | 215 | per-repo reader notes keyed on `meta.name` | live — `main.js` |
| `js/sky.js` | 135 | `SkyRig:9` — sun/moon/stars/lighting rig | live — `main.js` |
| `js/stream.js` | 127 | `DistrictStreamer:13` — camera-centred chunk residency with hysteresis | live — `main.js` |
| `js/views.js` | 91 | `#view=` fragment codec (`captureView:35`, `viewToHash:47`, `viewFromHash:52`), `copyText:80` | live — `main.js` |
| `parts/civic.js` | 835 | 12 landmarks: town hall, silo, monument, antenna, harbour crate, grade mast, census column, main-sequence dot, scale bar, north arrow, street plate | live — `shapes.js`, `city.js` |
| `parts/massing.js` | 491 | tower/slab/warehouse/ruin massing | live — `shapes.js` |
| `parts/construction.js` | 481 | crane, scaffolding, roof prop, harbour gantry | live — `shapes.js`, `city.js` |
| `parts/structure.js` | 457 | 20 sign/prop geometries (survey pegs, cones, bracing, potholes, code notice, debt tags, kerbs, …) | live — `city.js` |
| `parts/parks.js` | 323 | park/test-code ground plane | live — `shapes.js` |
| `parts/health.js` | 288 | hazard barriers, zombie marks, revert marks, raking shore, vacant board, cycle pennant | live — `city.js` |
| `parts/beacons.js` | 166 | heat beacon tiers | live — `city.js` |

**Dead inside the viewer:** exactly two unreferenced top-level functions in `main.js` — `layerOff` (`main.js:280`) and `startTour` (`main.js:4745`); the tour is actually started elsewhere and `layerOn`-style checks use `legendOn:295` + `state.hiddenLayers` directly. Every other export in every viewer module has at least one external referrer (verified by script across all 30 modules).

### Other
`tests/` — 22 files, 14 651 lines, **461 collected tests** (`python3 -m pytest --collect-only -q`). `tests/support.py` (181) holds `TempRepoCase` + `make_repo`/`git_commit` + string-table readers; `tests/capture.py` (266) and `tests/capture_hall.py` (150) are standalone CDP screenshot scripts, not pytest. `tools/verify_city.mjs` (~600) is the only Node file; it hardcodes one developer's absolute nvm Playwright path (`tools/verify_city.mjs:53`) with `ZION_PLAYWRIGHT` as the override. `vendor/three.module.js` is 53 044 pinned lines; `vendor/aes_gcm.py` (270) is a standalone reference implementation of the same cipher as `analyzer/crypto.py`. `docs/` is three large planning documents (FEATURES 2 074, FEATURE_IMPROVEMENTS 1 963, VISUALIZATION_ROADMAP 901) that document the backlog, not the current behaviour. `README.md` (1 538) and `CLAUDE.md` (397) are the real specifications.

---

## 5. Public surfaces

### CLI flags and defaults (`zion.py:665-735`)

Common to every repo-taking subcommand (`common` parent parser, `:671`):
`repo` (positional) · `--include-noise` (store_true, off) · `--district-depth` (int, `None` → `choose_depth`) · `--max-buildings` (int, `None` → no cap).

| Subcommand | Flags (defaults) |
|---|---|
| `stats` | `--json` (off) |
| `build` | `-o/--output` (`None` → `cache_dir_for`) · `--compare REV` (`None`) · `--encrypt` (off) · `--single-file` (off) · `--no-source` (off) |
| `serve` | all of `build`'s, plus `--port` (8765) · `--open` (off) · `--no-rebuild` (off) |
| `report` | `--format {md,json}` (md) · `-o/--output` (`None` → stdout) · `--compare REV` · `--baseline FILE` · `--fail-on LIST` (`""`) |
| `bench` | positional `action` ∈ {`generate`} · `--files` (50 000) · `--dir` (`None`) |
| `selftest` | `--check` (off) |

Environment: `ZION_CACHE` (default `~/.cache/zion`) sets the out-dir for `-o`-less builds; `ZION_PASSPHRASE` supplies the `--encrypt` key, else a `getpass` prompt (empty ⇒ exit 2, `zion.py:242`). `zion.py rules` file is looked up at `.zion/rules.json` or `zion.rules.json` (`architecture.py:144 RULES_FILES`).

`--fail-on` vocabulary (`zion.py:718-721` + `report.py:67-103 TOTAL_KEYS`): `cycles, violations, hotspots, untested, drift, defects, rising-hotspots, hubs, clones, hidden-coupling, debt, zone-of-pain, undeclared`; `budgets` (against `zion.rules.json` budgets `max_file_loc, max_function_cx, max_fanout, max_import_depth`, `report.py:89`); plus per-file `<signal>-up` and `new-<signal>`. Exit code 1 on any failure, 2 on bad arguments.

### Output files written into the out-dir

| File | Written at | Schema |
|---|---|---|
| `city.json` | `emit.py:3010` | `emit.py:1993-2119`. Top level: `format:"zion-city"`, `version:1`, `meta{generated,walker,noiseExcluded,truncated,truncation{cap,kept,dropped,rule},districtDepth,buildingCount,sourceMode,encrypted,name,historyDays,headTs}`, `crypto`, `stages`, `flags` (24 booleans + `notes[]`), `legend` (53 × `{id,label,unit,group,description,enabled}`), `bounds[x,y,w,h]`, `streets[[x,y,w,h,cls]]`, `streetNames[[i,nameIdx]]`, `roads{names,widths}`, `regions[]`, `review`, `dependencies`, `mainSequence`, `externals`, `harbour`, `clones`, `orientation`, `codesDeclared`, `census[]`, `delta`, `caps[]`, `codeowners`, `cityHall`, `camera`, `districts[]`, `stats`, `grade`, `bridges`, `imports`, `index`, `indexColumns`, `extTable`, `stringTable{count,bytes,encrypted}` |
| `d/{id:04d}.json` | `emit.py:2862` | `{district, buildings[]}`; each building ≈120 keys from `_building_record:2294` (`id,x,y,width,depth,district,name*,path*,language*,archetype,loc,physicalLines,bytes,floors,docRatio,lit,isTest,isDoc,isBinary,isRuin,rows,conf,parseConfidence,commits,churn,topChurn,recencyDays,ageDays,isNew,era,activity[],heat,centrality,downtown,importInDegree,soleTenant,author*,ownership,ownershipGini,lastMessage*,firstAuthor*,lastAuthor*,authorCount,busFactor,ownerAwayDays,ownerInactive,hotspot,hotspotRank,isHotspot,sizePct,oversized,longestFloor, maxComplexity,orphan,knowledgeRisk,cycle,cycleSize,importsOut,instability,violations,authorShares,authorRestShare,experts,declaredOwners,ownerDrift,unowned,testedBy,testedFloors,untestedRiskyFloors,untested,untestedRisk,braced,braceComplexity,delta,locDelta,baselineHeight,became,impact,impactFolders,fixCommits,revertCommits,fixRatio,revertRatio,bugprone,debt,classes,abstractClasses,packages,codeViolations,isDefect,zombie,trend,risingHotspot,isHub,importDepth,debtMarkers,cloneOf,hiddenCoupling,height,footprint,plate,detail,source`). `*` = string-table index |
| `index.json` | `emit.py:2948` | array of arrays, positional over `INDEX_COLUMNS` (`emit.py:2241`, **34 columns**): `id,district,archetype,language,ext,name,flags,loc,age,heat,path,owner,cx,fanin,fanout,delta,impact,fixes,trend,debt,depth,doc,own,gini,bus,commits,churn,revert,instab,cyc,zombie,testfloors,flags2,ageImpact` |
| `f/{id}.json` | `emit.py:2969` | `_floor_payload:2606`: `{id,path,language,floors[{name,kind,doc,line,endLine,loc,depth,complexity,...}],srcBytes, risks, …}`; floors carry **byte offsets into the `.src` blob**, not escaped text |
| `f/{id}.src` | `emit.py:2973` | raw source bytes (always emitted, empty when omitted, so the fetch path is uniform) |
| `strings.bin` | `emit.py:2979` | `ZIONSTR1` magic + u32 count + u32-length-prefixed UTF-8 (`loader.js:48 decodeStrings`) |
| `ext.bin` | `emit.py:2952` | same container, **always plaintext even under `--encrypt`** so `ext:` filters work locked |
| `bridges.json` | `emit.py:2907` | `[[idA, idB, sharedCommits], …]`, ≤2 000, only when `flags.coupling` |
| `imports.json` | `emit.py:2943` | `[[fromId, toId, violates], …]`, ≤300 000, only when `flags.imports` |
| `summary.json` / `summary.prev.json` | `history.py:349` | `{format:"zion-summary",version,keying,root,generated,head,headTs,label,signals[],files{key:[loc,bits]},totals{…21 keys…}}` (`history.py:252`); `keying` is `"path"` or an HMAC keying under `--encrypt` |
| `census.json` | `history.py:338` | ≤30 entries × `{headTs, totals}` |
| `city.html` | `emit.py:3184` | `--single-file` only, ≤32 MiB / ≤5 000 buildings |
| `index.html`, `detail.html`, `css/hud.css`, `js/**`, `vendor/three.module.js` | `emit.py:2136 install_viewer` | byte copies of `viewer/` and `vendor/` |

`zion.py report --format json` writes `build_report`'s dict (`report.py:476`) with `report["gate"] = {conditions, failures, unevaluated}` (`zion.py:351`). The CSV is **client-side only**: `viewer/js/main.js:1366 csvText()` emits a header of `path,folder,language,archetype,loc,age_days,heat,owner,max_complexity,fan_in,fan_out,fix_commits,trend,debt_markers,import_depth,loc_since_baseline,grade_of_folder,signals` where `signals` is a space-joined subset of 22 flag words, downloaded as `<name>-zion-files.csv` (`main.js:1406`).

### Viewer URL / hash parameters

Query, read once at `main.js:59` (README §"URL parameters", README.md:1110):
`?selftest=1` · `?bench=1` · `?maxres=N` · `?shadows=0` · `?capture=1` · `?rawkey=<base64url>` (dev/CI; bypasses PBKDF2) · `?pass=<passphrase>`. Unknown params are inert. `detail.html` takes `?building=<id>` / `?district=<id>`.
Fragment: `#view=<base64url JSON>` — `{p:[x,y,z], yw, pt, m:'t', f:<filter>, l:<lens>, a:<author>, s:'b12'|'d12', t:<days>}` (`views.js:35-77`). Unknown/broken hashes are ignored, never half-applied.

### Documented API surfaces
No published library API or HTTP API — the documented consumers are (a) the CLI, (b) the emitted `city.json`/`index.json` contract, and (c) the `window.zion` debug handle exposed at `main.js:8192` (`state, scene, camera, renderer, context, runBench, setMode, enterInterior, teleportTo, attemptUnlock`) used by `tools/verify_city.mjs` and `tests/capture.py`.

---

## 6. Natural area boundaries for feature analysts

| # | Area | Files | What improvements land here |
|---|---|---|---|
| **A** | **Python parsers** | `analyzer/parse/{__init__,python_ast,brace,markup,notebook,tabular}.py`, `bench/generate_repo.py` | Language coverage, floor/complexity accuracy, streaming and memory behaviour, confidence and `parse_error` honesty. Self-contained behind `parse_file`. |
| **B** | **Metrics + signal finalizers** | `analyzer/metrics.py`, `health.py`, `owners.py`, `testmap.py`, `deps.py`, `clones.py`, `grades.py` | New architect signals, percentile/ranking rules, degeneration gates, `FileMetrics` field growth. Largest coherent unit; everything downstream reads these fields. |
| **C** | **Architecture, layout & history** | `analyzer/architecture.py`, `layout.py`, `history.py` | Layering rules / zones, district-depth heuristics, treemap & road classes, delta/census baselines, `--compare`. Contains the one duplication (`design_edges` vs `architecture`'s own edge loop). |
| **D** | **Emit contract** | `analyzer/emit.py` (+ `crypto.py`) | Manifest/caps/legend/index-column changes, byte budget, string-table and encryption framing. Highest blast radius: `viewer/facets.js` mirrors its bitmasks. |
| **E** | **CLI & reporting** | `zion.py`, `analyzer/report.py` | New subcommands/flags, `--fail-on` vocabulary, Markdown/JSON report layout, gate semantics, `selftest`'s derivation of documented counts from `main.js`. |
| **F** | **JS viewer core** | `viewer/js/main.js`, `city.js`, `inspector.js`, `tour.js`, `facets.js` | HUD/legend/filter UX, LOD and prop budgets, query language, City Hall content, the 2 610-line `runSelfTest`. Where a change is most likely to be *felt*. |
| **G** | **JS viewer supporting** | `viewer/js/{loader,stream,cameras,collision,interior,selection,minimap,palette,labels,notes,views,vault,shapes,primitives,facade,sky}.js`, `viewer/js/parts/*`, `viewer/css/hud.css`, `viewer/*.html` | Streaming/LOD thresholds, geometry libraries, interaction surfaces, styling and accessibility. Well-modularised; the cheapest area for contained feature work. |
| **H** | **Tests, tooling & docs** | `tests/**`, `tools/verify_city.mjs`, `.github/workflows/*`, `README.md`, `CLAUDE.md`, `docs/*.md` | Coverage gaps (there is **no CI test workflow**), golden-fixture maintenance, the hardcoded Playwright path, and the 4 900-line backlog docs that have drifted from the tree. |

---

## 7. Coupling & risk notes

**Biggest and most fragile code (measured spans):**

| Location | Size | Why it is fragile |
|---|---:|---|
| `viewer/js/main.js` | 8 237 | 253 top-level declarations, zero modules split out, and one **2 610-line function** `runSelfTest()` (`:5377`–`:7987`, 200 `check(` calls). `zion.py:565 derive_self_test()` regex-parses that exact function to derive the counts quoted in README.md and CLAUDE.md, so *any* edit to `check('…')` naming or the `if (encrypted) {` shape silently moves four documented numbers. |
| `viewer/js/city.js` | 4 687 | `CityMesh` alone is 2 790 lines / 59 methods (`:1336`–`:4126`), mixing LOD tiering, prop budgets (`PROP_BUDGETS:242`, `spendPropBudget:355`), ~30 `_add*` prop layers, timeline scrubbing, and lens recolouring. |
| `analyzer/emit.py` | 3 187 | `build_manifest` (340 lines) constructs the entire public schema in one dict literal; `emit_city` (265 lines) is the only writer. |
| `analyzer/parse/brace.py` | 627 | Hand-written lexer with regex-vs-division heuristics (`_ends_expression:103`, `_regex_end:117`) — correctness is heuristic by construction. |
| `viewer/js/inspector.js` | 2 206 | 6 exports, one 2 000-line class; renders the whole per-building report. |
| `analyzer/metrics.py` | 1 520 | `FileMetrics` is a **162-line dataclass with ~90 fields** (`:310`), and the comment at `:404-410` explicitly says fields must be *declared here* or they are invisible to `dataclasses.fields` and to `emit._required`. Adding a field means touching metrics + emit + a flag bit + the viewer. |
| `viewer/js/tour.js` | 1 459 | Holds both `CityHall` (`:21`) and `Tour` (`:995`) — two unrelated concerns in one module, and the README (`README.md:1490`) already has to explain where City Hall actually lives. |
| `analyzer/report.py` | 961 | `build_report` (217) + `render_markdown` (225) duplicate every heading/limit in two renderers. |

**Mirrored contracts that break silently in pairs:**
* `analyzer/emit.py:2187-2236` (`FLAG_*` bits 0-30, `FLAG2_*` bits 0-2) ↔ `viewer/js/facets.js:14,58` (`FLAG_BITS`, `FLAG_BITS2`). The only guard is `tests/test_deeper.py:88 ContractTests`.
* `analyzer/emit.py:2241 INDEX_COLUMNS` (34) ↔ `viewer/js/facets.js:210 columnIndex` and every `get(row,'cx')`-style lookup in `main.js`. `facets.js:303 missingQueryColumns` / `:317 assertQueryColumns` exist precisely because a mismatch is otherwise invisible.
* `analyzer/emit.py:51 LEGEND_SPEC` (53 entries, `emit.py:1802` loop) ↔ `viewer/js/main.js:187 LEGEND_KEYS` (53 entries). **I verified these two id sets are currently identical** — but nothing enforces it; a new legend id silently draws nothing.
* `analyzer/metrics.py:472 RepoFlags` (24 gates) ↔ `zion.py:93 FLAG_NOTES` (a hand-written prose-phrase table) and `emit.py:1180 ENABLE_MAP_FLAGS` / `:1427 BLIND_NOTE_ANCHORS` / `:1467 BLIND_REASON_FLAGS`. `zion.py:121 flag_reason` matches analyzer prose by **substring search over free text** — reword any note in `metrics.py`/`health.py` and `stats` loses the explanation (it degrades to `[no note from the analyzer]`, which the code anticipates).
* `analyzer/layout.py:81 CITY_HALL_PLAZA_RADIUS` — comment says "mirrored by the viewer", and `city.js:4292 createCityHall` re-derives it.
* `analyzer/emit.py:2828`/`:3009` — `build_manifest` is **called twice on purpose**; the first call's return value is discarded and only its string-interning side effects survive (`emit.py:2996-3009`). Any refactor that memoises or caches it will produce a manifest with an empty string table.

**Duplication worth flagging:**
1. **Test/config filename classification is defined twice** — `analyzer/parse/filenames.py` (102 lines, 40+ `CONFIG_NAMES`) vs `analyzer/metrics.py:33-53` (13 names). Production uses the metrics copy; `filenames.py` is only exercised by tests. Highest-confidence dead-code deletion in the repo.
2. **Clone-twin threshold is implemented twice** — `analyzer/architecture.py:833 clone_twin(shared, smaller, limits)` (unused, test-only) vs the live `analyzer/clones.py` rules (`SHARE_RATIO=0.5`, `SHARE_ABSOLUTE=12`). `architecture.py:141` imports `clones.WINDOW` for its note text but never the bar itself.
3. **The import-edge predicate set is described as shared but isn't** — `metrics.py:1368 IMPORT_GRAPH_VIEWS` names `design_edges` as the folder-matrix source; `architecture.py:641-651` rebuilds the edge list inline.
4. **Two flag-test-name tables** (`metrics.TEST_FILE_PATTERNS`, `testmap`/`filenames` equivalents) and two `CONFIG_NAMES`.
5. `analyzer/crypto.py` and `vendor/aes_gcm.py` are two implementations of the same AES-GCM framing; `zion.py:618-629` documents why (the vendor copy is a reference for the JS side).
6. `render_markdown` and `csvText`/viewer panels each restate the same numbers independently.
7. `analyzer/parse/__init__.py:412 count_physical_lines` (chunked newline count from disk) vs `:406 _count_physical` (newlines in the decoded source) — two implementations, only the second live.

**Import-cycle fragility:** `metrics` → `health` → `gitmeta` → `history` at module level; `layout` → `metrics`; `owners` → `layout`; `report` → `architecture/health/history`. The cycle `metrics ↔ {deps,health,owners,testmap,clones}` is broken by importing all five **lazily inside `analyze()`** (`metrics.py:768-773`) and by `emit.py` importing `metrics.CBD_DENSITY_MULTIPLE`, `metrics.ARCH_MONUMENT/height_for` and `grades` inside functions (`:1828`, `:2590`, `:460`). Adding a module-level import between any of these five and `metrics` will produce an import cycle that only shows up on a cold interpreter.

**Non-obvious coupling / blast-radius facts:**
* `RepoFlags` gates do not just dim a legend row — they remove data. `flags.coupling` off ⇒ `bridges.json` is not written *and* `manifest.bridges` is `null` (`emit.py:2092`); `flags.imports` off ⇒ no `imports.json`. Anything that fetches those files must read the manifest pointer, never hardcode the filename (only `loader.js` does this correctly).
* `--include-noise` does not only add files: it switches the walk source from `git ls-files` to a raw `os.walk` (`walk.py:236-243`), which changes `WalkResult.source` and `noise_excluded`, and marks files `is_ruin` → `archetype == "ruin"` (`metrics.py:649`). Two unrelated things ride one flag.
* `--max-buildings` cuts **alphabetically** and *before* any measurement (`walk.py:261`), so every derived number silently covers only the alphabetically-first N. `emit.py:2014-2026` is the longest comment in the repo explaining a cap.
* Analysis never writes into the analyzed repo: `-o` or `cache_dir_for` (`zion.py:40`, keyed by `ZION_CACHE` + sha256 of the abs path). `install_viewer` copies out of `REPO_ROOT` (`emit.py:2133`), so a build is only correct when `zion.py`, `viewer/` and `vendor/` are siblings.
* `viewer/js/detail.js` is the only module loaded by **two** documents (`detail.html` and, via `setupDetailOverlay`, the in-page `#detail-overlay`) — a `--single-file` city has no second document, which is why `main.js:3224` reimplements the page in place.
* The viewer never hardcodes manifest keys or column positions (by design, `emit.py:2238`); the risk is the four mirrors above, not the viewer itself.
* There is **no CI test workflow**. `.github/workflows/pages-vllm.yml` builds and deploys but never runs `pytest`; the only enforced check in-repo is `zion.py selftest --check`, which must be run manually.
* `tools/verify_city.mjs:53` hardcodes `/Users/pvrun/.nvm/versions/node/v24.21.0/...` as a Playwright fallback path — unusable on CI or another machine (`ZION_PLAYWRIGHT` overrides it).
* `.gitignore` excludes `out/`, so the checked-in `out/` tree in the working directory is untracked scratch; `.kilo/worktrees/mysterious-fragment/` is a full stale copy of the repo (~1 800 files) that should not be read as source of truth.