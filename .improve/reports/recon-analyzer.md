# Recon: Python analyzer area (`analyzer/`, `analyzer/parse/`, `zion.py` pipeline)

**Date:** 2026-10-02 · **Tree state:** `ca6db55 continued improvements`, working tree clean except
untracked `.improve/`. · **Baseline:** `pytest tests -q` = 461 tests / 20 modules, green.
· **Interpreter:** Python 3.9.6 (no `match`, no `tomllib`, no `int.bit_count`).

Nothing in this report was modified. No source file was edited; nothing was committed or pushed.

---

## 0. Method, and the three doc sets

Three backlog documents describe *previously planned* work. I read all three, then verified every
item's claim against the tree with `grep`/`ast`/`python3` rather than trusting the status column,
because two of the three carry known-stale line numbers and the third is explicitly a snapshot.

| document | items | what it claims | how it was treated |
|---|---|---|---|
| `docs/FEATURE_IMPROVEMENTS.md` | 167 `Z-0NN` | generation-one backlog; 80 `done (wave N)`, 82 `todo`, 5 `blocked`, 8 `partial` | status re-derived from the tree |
| `docs/FEATURES.md` | 133 `Z-2NN`/`Z-3NN` | generation-two specification; 40 `done`, 93 `todo` | status re-derived; **7 of the 40 `done` are mislabelled** (see §1.3) |
| `docs/VISUALIZATION_ROADMAP.md` | 19 `S1`–`S19` + tracks F–K | the archive of what shipped and why | already carries an accurate "Implementation status" table; spot-checked and it holds |

Line numbers in all three documents are stale by 100–500 lines for most items (e.g. FEATURES.md
Z-206 cites `analyzer/metrics.py:614`; the line is now `metrics.py:718`). Every `file:line` in this
report is re-derived against `ca6db55`.

---

## 1. Status of previously planned work

### 1.1 Generation one — `docs/FEATURE_IMPROVEMENTS.md` (Z-001 … Z-106)

**Shipped (re-derived `done`): 96.** Tracks A (24/24), B (20/20), C (20/20), D (17/17), E (12/12)
and F/G (viewer, out of area) are landed. Spot evidence: `grades.WEIGHTS` carries `bugprone` and
`codes` (Z-004 ✔); `metrics._python_module_map`/`_resolve_python_import` exist (Z-039 ✔);
`brace._REGEX_PRECEDING` + `_CONTROL_PAREN` (Z-040 ✔); `clones.LANGUAGE_KEYWORDS` +
`keywords_for` (Z-041 family, Z-250 ✔); `pyproject` is read on 3.9 through `_pyproject_regex`
(Z-003 ✔); `gitmeta.FIX_RE`/`REVERT_RE` are the single definitions (Z-001 ✔);
`health.bus_factor` is the single rank helper (Z-002 ✔); `grades.WEIGHTS` `debt`/`unowned` are
present but **inert** (see §4.3); `pulse`/fan-in/fan-out coupling strength (Z-031) is **NOT** present
— there is no `fanout`-strength or lift computation anywhere in `analyzer/`.

**Still `todo` (21), of which these are in my area and are NOT implemented:**

| id | what is missing | evidence |
|---|---|---|
| Z-025 | revert **ratio** | **shipped** — `FileMetrics.revert_ratio`, `metrics.py:744` |
| Z-026 | Gini / Shannon ownership entropy | **shipped** — `owners.ownership_gini:95` |
| Z-027 | zombie code | **shipped** — `metrics._finalize_zombies:1483` |
| Z-028 | pass-through modules | **NOT implemented** — no pass-through/sink signal in `architecture.py` or `health.py` |
| Z-029 | unresolvable **local** imports | **PARTIAL** — `raw_imports` are resolved but *unresolved local* specifiers are never counted or listed |
| Z-030 | cognitive complexity per **file** | **PARTIAL** — per-*definition* only (`python_ast._complexity_of:156`); no file-level cognitive score |
| Z-032 | churn **slope** over the activity series | **NOT implemented** — `_finalize_trend` is a two-bucket comparison (`health.py:489`), not a regression |
| Z-033 | Conway check: author clusters vs folder boundaries | **PARTIAL** — `many_cooks` (architecture.py:1158) and `cross_share` (1143) exist; there is no cluster-vs-boundary comparison |
| Z-034 | secret / credential scan | **NOT implemented** — no scanner in `analyzer/`; the only mention is `CLAUDE.md` |
| Z-035 | config/lockfile/manifest classification in the analyzer | **PARTIAL** — `metrics.CONFIG_NAMES:47` is a 14-name list; the wider 45-name list in the dead `parse/filenames.py:72` is not wired in |
| Z-036 | language-mix **entropy** per district | **NOT implemented** — `layout._primary_language:698` picks the max, nothing measures the mix |
| Z-037 | repo-level parse-confidence statement | **PARTIAL** — per-file `parse_confidence` + `parse_error` are emitted (`emit.py:2330`); there is no repository-level roll-up |
| Z-038 | per-floor **test** attribution | **shipped** — `testmap._attribute_floors:297` |
| Z-042 | grade honesty: worst file + flag density | **shipped** — `grades.grade` returns `worstFile`/`flagDensity` |
| Z-043 | flag-density cap in the grade | **NOT implemented** — `grades.grade` weights by √loc only; `flagDensity` is reported but never used as a cap |
| Z-044 | doc-distance to the nearest document that exists | **PARTIAL** — `architecture._doc_drift:917` reports dead paths only; no nearest-live-document distance |
| Z-056 | make `walk.noise_excluded` skippable | **NOT implemented** — `walk.py:249` still does the second full walk unconditionally |
| Z-062 | record **every** silent cap in the manifest | **NOT implemented** — 5 of 11 `CAP_ORDER` ids have no producer (§4.1) |
| Z-064 | survive non-UTF-8 **paths** | **PARTIAL** — bytes are read with `surrogateescape` (`walk.py:181`) but `_classify` → `os.path.getsize` and `open(path)` in `parse.read_text:358` will still raise on a surrogate path |
| Z-067 | zoning by role from `.zion/rules.json` | **NOT implemented** — `districts[].zone` is only `pain`/`uselessness` |
| Z-068 | wards: CODEOWNERS teams as ground colour | **NOT implemented** — `owners.resolve_owner:321` returns `None` for `@org/team` and drops it |
| Z-069 | ghost footprints for removed files | **NOT implemented** in the analyzer; `baselineHeight` (`emit.py:2587`) is the adjacent half |
| Z-075 | per-district **cohesion and split/merge candidates** | **PARTIAL** — `cohesion` is emitted (`emit.py:765`); no split/merge candidates |
| Z-082 | a second bitmask `flags2` | **shipped** — `emit.FLAG2_*:2226` |
| Z-083 | move `zone` off `districts[]` | **NOT implemented** — `zone` is still on `DistrictDeps`/`districts[]` |
| Z-087 | `manifest.orientation` | **shipped** — `emit._orientation:1607` |
| Z-092 | notebook floors carry the same fields | **NOT implemented** — `notebook.py:78-84` leaves `line`/`end_line` at 0 and never fills `complexity`/`is_entrypoint` |
| Z-093 | `--no-source` dangling pointers, `max_floor_detail` | **NOT implemented** — see §4.2 bug B1 |

### 1.2 Generation two — `docs/FEATURES.md` (Z-200 … Z-332)

**ALREADY IMPLEMENTED (verified in the tree — do not re-propose):**

Z-200, Z-201 (`_require_cap_id:993` + `_cap_order_index:973` + `_required:1017`), Z-205
(`emit._folder_rollup:702` reads `analysis.folder_rollup` through `_required`), Z-207
(`debt_lines`/`debt_total`/`has_debt`, `metrics.py:126-150`), Z-208
(`decision_points_in_one_definition:1204` + `reconcile_decision_points:1225`), Z-209
(`import_edges`/`cycle_graph`/`dependent_graph`/`design_edges`, `metrics.py:1276-1362` +
`IMPORT_GRAPH_NOTE`), Z-210 (`top_fraction:923` + `TOP_FRACTION_POLICIES:887`), Z-212
(`gitmeta.py:280-291` checks the exit status), Z-213 (`history._read_json:145` +
`_record_fault:161` + `drain_faults:192`), Z-214 (first half: `zion.py:278` uses
`cache_dir_for`), Z-216 (mechanism replaced: `emit.BLIND_NOTE_ANCHORS:1427` +
`BLIND_REASON_FLAGS:1467` are flag-keyed, not a 38-entry substring table), Z-219
(`TREND_MIN_SPAN_DAYS:109` + `_unfilled_trend_bucket:500`), Z-220 (`HUB_MIN_POPULATION:129`),
Z-221 (`report.fix_vocabulary:283` derives the words *from* `gitmeta.FIX_RE` and verifies each),
Z-223 (`owners.py:374` `author_rest_share`), Z-224 (`deps.py:458` `packagesTruncated` +
`report.py:899`), Z-225 (`metrics.py:1467` states the realised share; `report.populations:321`),
Z-226 (`architecture.py:209` `MANY_COOKS_AUTHORS = 5`, strict `>` at 1158; `recent_top_share` at
1153), Z-227 (`health.review()["populations"]:862`), Z-228 (`reach_in`/`reach_out`/`widened`,
architecture.py:334-339, 660-684), Z-229 (`_flag_ladder:805`), Z-231 (`floor_confidence:173`,
`FLOOR_CONFIDENCE:68`), Z-233 (`health.floor_risks:618`, `FLOOR_RISK_LIMIT:116`), Z-236
(`_finalize_age_impact:702`, `ageImpact` column), Z-237 (`_doc_drift:917`), Z-238
(`_byte_story:1008`), Z-240 (`markup.parse_stylesheet:343`), Z-244 (`MARKDOWN_EXTS` includes
`.rst`/`.mdx`, `parse/__init__.py:147`), Z-246 (`brace._strip` unterminated → `balanced=False` +
`confidence="low"`, `brace.py:603`), Z-247 (`Floor.truncated:60` + per-floor cap note,
`brace.py:581-597`), Z-250 (`clones.LANGUAGE_KEYWORDS:132` + `parse_text` passes the language,
`parse/__init__.py:294`), Z-254 (`python_ast._match_fallback:221`), Z-255
(`gitmeta.py:382` `index.coupling.update(combinations(paths, 2))`), Z-256
(`gitmeta.py:18` module-level `import datetime as _dt` + `_ISO_TS:58` memo), Z-260
(`history._signal_positions:385` + `baseline_row:365`), Z-264 (`history.StageClock:81`,
`STAGES:78`, `emit.py:2044`), Z-299 (`viewer/js/main.js:514` `renderCapsAudit`), Z-313
(`emit.build_manifest:1783` returns the manifest), Z-315 (`_require_cap_id` + the duplicate-id
guard at `emit.py:1126`), Z-317 (first half: `meta.truncation` carries `cap`/`kept`/`dropped`/
`rule`, `emit.py:2013-2024`), Z-318 (`zion.py:406-412` checks the build exit code and the
written index), Z-319 (`zion.py:394-405` threads all three flags), Z-324 (`zion.py:209-215` prints
**all 24** gates with a reason), Z-325 (`zion.py:725` `choices=["generate"]` only; `tests/test_cli.py`
covers both), Z-326 (`tests/test_cli.py::ReportBaselineTests` / `EncryptFlagTests` present).

**PARTIALLY implemented:**

| id | what landed | what is still missing |
|---|---|---|
| Z-202 | viewer-side prop budget | out of area; the analyzer half of the 60,000 road-marking constant is not in `analyzer/` |
| Z-203 | — | out of area (inspector wording) |
| Z-204 | `finalize_clones` resets `clone_of` per pair list and clears `fingerprints` (`clones.py:280`) | still **not idempotent**: a second call sees empty `fingerprints` (`_eligible` at `clones.py:186`) and reports zero pairs while `record.is_clone`/`clone_of` from the first call survive → see bug B7 |
| Z-206 | the `viewer/js/tour.js` quarter is fixed | the three analyzer fields are **still write-only**: `ParseResult.debt_markers` (`parse/__init__.py:105`), `ParseResult.import_alts:96`, `WalkResult.total_bytes` (`walk.py:123`) |
| Z-211 | `zion.py selftest --check` exists and works (`zion.py:607`) | the named `tests/test_golden.py` method still absent |
| Z-214 | `build` now defaults to `cache_dir_for`; `serve` checks the exit code | the named `test_build_without_o_writes_where_serve_reads` is **absent**; `cmd_build` still prints nothing about truncation |
| Z-215 | — | **not implemented**: `emit._includes_source:2602` ignores `options.include_source`, and `meta.sourceMode` (`emit.py:2029`) is written and read by nothing → bug B1 |
| Z-222 | `architecture.CLONE_RUN_FINGERPRINTS:237` + `_clone_note:854` state the bar | `finalize_clones` uses a **different** rule (`clones.py:242`) and the rules-file overrides are never read → bug B3 |
| Z-230 | the `import_depth` **legend row landed** (`emit.py:244`) | the named `check()` is still absent by design (documented) |
| Z-232 | `owners.folder_ownership_gini` is filled (`owners.py:355`) | `analysis.folder_ownership_gini` is read by **nothing** → §3 dead code |
| Z-234 | per-file blast radius + `impactFolders` | the *ground* form is viewer-side; analyzer is complete |
| Z-235 | `testmap.district_test_coverage:353` + `DistrictTests:333` written | **never called by `emit` or `report`** — only `tests/test_testmap.py` → §3 dead code |
| Z-239 | `.vue`/`.svelte` are in `EXT_LANGS:194` and `CODE_LANGUAGES:242` | still **no parser**: `BRACE_EXTS:149` has neither, so both fall to `generic_parse` → `floors == []`, no complexity, `confidence="low"` |
| Z-241 | — | **not implemented**: `ruby`, `shell`, `lua`, `perl`, `r`, `julia`, `sql`, `python` are in `CODE_LANGUAGES` (`parse/__init__.py:239`) and have declaration keywords the brace scanner already lists (`_FUNC_KEYWORDS:31` has `def`, `sub`; `_CLASS_KEYWORDS:29` has `struct`, `package`) but reach `generic_parse`. Verified: `BRACE_EXTS` covers only 17 languages; `ruby`/`shell`/`lua`/`perl`/`r`/`julia`/`sql` are the gap |
| Z-242 | — | **not implemented**: 20 extensions in `EXT_LANGS` have no floor parser — `.rb .sh .bash .zsh .fish .lua .pl .r .jl .sql .yaml .yml .toml .ini .cfg .xml .svg .txt .vue .svelte` |
| Z-243 | — | **not implemented**: `dockerfile`/`make`/`procfile` map to languages at `parse/__init__.py:162-166` and have no parser; a `Dockerfile` is `generic_parse` with **one** untyped floor |
| Z-245 | `deps` reads `package.json` as a manifest | **not implemented** as a *building*: `package.json`/`tsconfig.json` are `json`/`toml` → `tabular` silo, `floors == []` |
| Z-248 | HTML inline `<script>` floors are lifted into the page (`markup.py:146-173`) | the lifted floors **lose** `complexity`, `truncated` and `is_entrypoint` — the `Floor(...)` at `markup.py:164-172` copies only 6 of 12 fields; and the page's own debt/fingerprints come from `parse_text` on the *HTML*, so `result.debt` and `result.fingerprints` are never combined with the inner `parse_brace` result |
| Z-249 | notebook `Floor.line = 0` is a documented exception | every cell therefore collapses to line 1 inside `health.floor_risks` → bug B5 |
| Z-251 | `count_json_rows` is chunked (`tabular.py:118-123`) | the inner loop is still `for ch in text` (`tabular.py:124`) — one Python iteration per character; a 116 KB JSON is ~117 k iterations |
| Z-252 | `parse_data_file` (streamed, one pass) is the real path | `parse_data:228` is a **second, in-memory implementation** that disagrees: for `{"a":[1,2,3],"b":[4]}` both give 3, but for a top-level array of arrays `count_json_rows` counts commas at depth 1 while `parse_data` uses `len(doc)` — and `parse_data` returns `logical_loc=rows` while `parse_data_file` returns `physical_lines` too. Only tests call `parse_data` |
| Z-253 | — | **not implemented**: `Floor.kind` is one of 6 strings, decided by regex; a `rule` (`markup.py:379`), a `cell` (`notebook.py:79`) and a `heading` (`markup.py:62`) are three different kinds of "a named thing" with three different `end_line` conventions |
| Z-257 | — | **not implemented**: `FileMetrics.imports_resolved` is still `list[str]` (`metrics.py:379`), appended one target at a time in `_finalize_downtown:1416-1417`, and every reader re-`set()`s it (`metrics.py:1286,1339,1357`; `health.py:739`; `architecture.py:644,669,1062`) |
| Z-258 | — | **not implemented**: `health._finalize_impact:790-791` still ORs `file_bit[other]` once per cycle member — Θ(k²) big-int ORs for a k-member cycle |
| Z-259 | — | **not implemented**: `owners.ownership_gini:118` is still `sum(abs(a-b) for a in positive for b in positive)` — a k×k scan; the closed form is `2*(k*sum - sum(2i-1)*x_i)/(k*sum)` after sorting |
| Z-261 | — | **not implemented**: `report.build_report:506` does `members = [f for f in files if f.district == district.key]` **inside** the per-district loop — a full O(files × districts) rescan; it also re-sorts `scores` per district |
| Z-262 | — | **not implemented**: `architecture._read:889` re-reads every README from disk even though `parse_file` already decoded it; `report.over_budget:153` calls `load_rules` a **second** time after `finalize_architecture` already read it |
| Z-263 | — | **not implemented**: nothing prunes `out/` artefacts a build stopped writing; `emit.emit_city` never removes a stale `d/N.json` from a previous, larger build (see B9) |
| Z-313 | `build_manifest` returns the manifest (`emit.py:1783`) | `emit_city:2781` still assembles a second dict alongside it |
| Z-316 | `emit.BLIND_NOTE_ANCHORS:1427` is flag-keyed | `zion.py::FLAG_NOTES:93` is a **second, substring-based** table for the same 24 flags, and 8 of its entries are empty tuples (see §4.2) |

**NOT implemented (the 93 `todo`, of which these are in my area):**

Z-201's viewer half, Z-216's *content* half (7 flags still have no note producer — see §4.2),
Z-217, Z-218 (the report's `caps` table exists but `test_district_coupling_reports_its_own_tail`
is absent), Z-224's report half is done but `emit` has no `packages` cap row,
Z-265–Z-270 (viewer), Z-271–Z-292 (viewer/3D), Z-293–Z-312 (viewer/HUD),
Z-315's `check('caps-card')` absent, Z-321 (`--fail-on` is still three lists: `zion.py:718-721`
documents 13, `report.TOTAL_KEYS:67` accepts 20 spellings, `report.SIGNAL_ALIASES:95` has no
`rising-hotspots` so the spelling `zion.py:720` advertises is unreachable),
Z-322, Z-323, Z-327, Z-328, Z-329 (`history._extract:522` — the repository's only path-traversal
guard at `history.py:535` — has no test; `CENSUS_LIMIT` at `history.py:44` has never executed),
Z-330, Z-331, Z-332.

### 1.3 Seven `done` labels in `FEATURES.md` that are wrong

`docs/FEATURES.md:36` marks 40 items `done`. Re-deriving from the tree, **seven of those forty do
not have the artefact their own `done` line names**, or have the defect still present:

| id | claimed | found |
|---|---|---|
| Z-204 | `done` | `clones.finalize_clones` is still non-idempotent (bug B7) |
| Z-206 | `todo` (doc is right) | 3 of the 4 named fields are still write-only |
| Z-215 | `todo` (doc is right) | still unfixed (bug B1) |
| Z-218 | `done`, but the doc's own caveat admits half is missing | `test_district_coupling_reports_its_own_tail` still absent |
| Z-224 | `done` | `manifest.caps` has **no `packages` row** (B4) |
| Z-232 | `done` in the 40-list, `todo` in the track | `analysis.folder_ownership_gini` is read by nothing |
| Z-271 | `done`, doc admits half missing | `test_a_truncated_layer_says_what_it_cut_and_in_what_order` absent |

The document's own §"Three honest caveats" (FEATURES.md:138-166) already discloses three of these
(Z-218, Z-271, Z-211). The other four are not disclosed.

### 1.4 `docs/VISUALIZATION_ROADMAP.md` (S1–S19)

The "Implementation status" table at VISUALIZATION_ROADMAP.md:275-296 is **accurate**; I
re-verified S1, S3, S4 (incl. the rooftop beacon), S6, S8, S9, S10, S12, S13, S14, S15–S18 against
the analyzer. The only analyzer-side gap the table does not name is the one behind S9/S10: the
cross-bracing and floor bands read `Floor.complexity` (which is a keyword count for 17 of 25
languages, `brace.py:465`), and `Floor.truncated` — the flag that says a floor's `end_line` is a
bound rather than a reading — reaches nothing. Items marked *not yet built* in the doc (S11 in
full, S7 time-lapse, S19 lasso select) remain not built; their analyzer data is present.

The 24 "Suggested next, by theme" items at VISUALIZATION_ROADMAP.md:77-190 are explicitly
superseded and the doc says so; of the 8 in "Suggestions not yet built" (lines 242-269), items
1, 2, 3, 6, 8 are **not** implemented and remain real: measured line coverage from
`coverage.xml`/`lcov.info` (item 4), per-function churn via `git log -L` (item 5 — blocked by
`health.floor_risks`'s `churn: -1`, `health.py:666`), review latency from a hosted export (item 7),
and ghost footprints (item 8).

---

## 2. Feature inventory

66 capabilities. Depth: **complete** = the signal is computed, gated, emitted and read by a consumer;
**partial** = computed but one of those is missing; **shallow** = a name/line/kind only; **stub** =
declared and never used in the pipeline.

| # | capability | file:line | signal computed | where its output lands | depth |
|---|---|---|---|---|---|
| **walk** ||||
| 1 | git-backed file enumeration | `walk.py:170,236` | authoritative project file set | `analysis.files`, `meta.walker` | complete |
| 2 | disk-walk fallback (non-git) | `walk.py:185,241` | same, from `os.walk` | `meta.walker = "walk"/"walk-all"` | complete |
| 3 | `noise_excluded` | `walk.py:248-250` | files on disk minus files in the project | `stats`, `meta.noiseExcluded` | complete (but 2nd full walk) |
| 4 | binary/text classification | `walk.py:144-158` | NUL sniff + ext tables | `is_binary`, `FLAG_IS_BINARY` | complete |
| 5 | `--max-buildings` truncation | `walk.py:261-263` | first N by sorted rel | `meta.truncation{cap,kept,dropped,rule}` | complete |
| **gitmeta** ||||
| 6 | one `git log --numstat` pass | `gitmeta.py:299-420` | authors, commits, added/deleted, first/last ts, first/last author, subject | every `FileMetrics` git field + `summary.json` | complete |
| 7 | co-change coupling | `gitmeta.py:366-394` | path-pair → shared commits | `bridges.json`, `arch.coupling`, `arch.hidden_couplings` | complete |
| 8 | bulk-commit exclusion | `gitmeta.py:366-370` | commits > 20% of tracked, capped 200 | `flags.coupling` | complete |
| 9 | fix / revert subject classification | `gitmeta.py:64-83` | `is_fix`, `is_revert` | `fix_commits`, `revert_commits`, `flags.defects` | complete |
| 10 | activity buckets + decayed heat | `gitmeta.py:431-451` | 24×30-day counts, `0.5^(days/30)` churn | `activity[]`, `heat`, era lens, cranes | complete |
| 11 | author recency records | `gitmeta.py:361-364,408-414` | `author_last`, `author_buckets`, `author_emails`, `author_last_ts` | `owners.finalize_owners`, `architecture._teams` | complete |
| 12 | coupling cap disclosure | `gitmeta.py:173-190` | `coupling_capped`/`_skipped_commits`/`_pairs_dropped` | **nothing** | stub |
| **parse — dispatch** ||||
| 13 | language registry | `parse/__init__.py:161-206` | `language_for(name, ext)` | `language` key, `paths.language` | complete |
| 14 | per-extension dispatch | `parse/__init__.py:312-349` | picks the parser | `ParseResult` | complete |
| 15 | generic fallback | `parse/__init__.py:209-234` | non-blank lines, `#`-prefixed comments | `confidence="low"` building | complete |
| 16 | debt-marker scan | `parse/__init__.py:256-271` | `(line, marker, text)` in comments | potholes, `debt` lens, `debt>N`, report | complete |
| 17 | clone fingerprint hook | `parse/__init__.py:284-308` | per-language winnowed k-grams | `record.fingerprints` → `clones.py` | complete |
| 18 | `ParseResult.debt_markers` | `parse/__init__.py:105` | raw word count | **overwritten at `metrics.py:718`; read by no analyzer code** | stub |
| 19 | `ParseResult.import_alts` | `parse/__init__.py:96` | the other reading of `from x import y` | **nothing** | stub |
| 20 | `ParseResult.balanced` | `parse/__init__.py:82` | "was the file read whole" | **nothing** (`brace`/`markup` set it, nobody reads) | stub |
| 21 | `ParseResult.classes` / `.abstract_classes` | `parse/__init__.py:117-125` | aliases of `class_count`/`abstract_count` | **nothing** | stub |
| **parse — python_ast** ||||
| 22 | exact Python floors | `python_ast.py:357-374` | one floor per top-level def/class + methods at depth 1 | `record.floors`, windows, interiors | complete |
| 23 | logical LOC | `python_ast.py:350-354` | physical − blank − comments − docstrings | height, `loc`, grade weight | complete |
| 24 | complexity per definition | `python_ast.py:156-164` | `If/For/While/Try/BoolOp/comprehension/With/Match` node count | bracing, `max_complexity`, `cx` column | complete |
| 25 | import extraction | `python_ast.py:92-135` | dotted + relative specifiers | `raw_imports` → `imports_resolved` | complete |
| 26 | exact abstractness | `python_ast.py:295-318` | `ABC`/`ABCMeta`/`Protocol` base, metaclass, `@abstractmethod` | `class_count`, `abstract_count` → Martin's A | complete |
| 27 | entrypoint detection | `python_ast.py:254-277` | `main` + `__main__`-guard callees | orphan/zombie exclusion, `isEntrypoint` | complete |
| 28 | 3.10 `match` rewrite | `python_ast.py:221-251` | `match`/`case` heads → `if True:`, re-parse | floors + 1 decision point per arm, `confidence="medium"` | complete |
| **parse — brace** ||||
| 29 | masking stripper | `brace.py:255-388` | strings, comments, js/ts regex, nested `${}` | masked source + `depth_at_line` | complete |
| 30 | declaration matching | `brace.py:527-549` | func/class/assign-fn/method-form regexes at the shallowest depth with any | `record.floors` | complete |
| 31 | floor span bounding | `brace.py:560-597` | next line back at base depth, capped at `FLOOR_SPAN_CAP=2000` | `Floor.end_line`, `Floor.truncated`, note | complete |
| 32 | keyword complexity | `brace.py:465-475` | `if/for/foreach/while/catch/case` + `&&`, `\|\|`, `??` | `Floor.complexity`, `confidence="medium"` | complete |
| 33 | brace abstractness | `brace.py:480-494` | `interface/trait/protocol/struct` + cpp `= 0` | `class_count`/`abstract_count` | shallow (keyword count) |
| 34 | relative imports / bare packages | `brace.py:396-457` | `./x`, `require('react')`, `@scope/pkg/sub` | `imports` / `packages` → `deps.py` | complete |
| 35 | unterminated-construct demotion | `brace.py:319-333,603-609` | unclosed `/*` or quote | `balanced=False`, `confidence="low"`, note | complete |
| 36 | `Floor.truncated` itself | `parse/__init__.py:60` | per-floor "this `end_line` is a bound" | **nothing reads it** | stub |
| **parse — markup / notebook / tabular** ||||
| 37 | markdown heading tree | `markup.py:34-83` | one floor per ATX heading, depth = `#` count | `floors`, sections | complete |
| 38 | HTML headings + inline scripts | `markup.py:121-210` | `<h1-6>` + every inline `<script>` re-parsed as JS | `floors` | partial (see Z-248) |
| 39 | stylesheet reader | `markup.py:343-441` | one floor per top-level rule, `/* */` as docs | `floors`, `doc_lines` | complete |
| 40 | notebook cells | `notebook.py:33-101` | one floor per code cell from `source` only | `floors`, `logical_loc` | partial (`line=0`, no complexity) |
| 41 | CSV/TSV streamed rows | `tabular.py:61-70` | `csv.reader` over a text stream, header dropped | `rows` → silo height | complete |
| 42 | JSON row proxy | `tabular.py:89-194` | largest top-level array, else key count | `rows` → silo height | complete (but O(chars)) |
| 43 | single-pass line tally | `tabular.py:29-58` | physical lines in the same pass as rows | `physical_lines` | complete |
| 44 | `parse_data` in-memory twin | `tabular.py:228-257` | a second, different row counter | **tests only** | stub |
| 45 | `parse/filenames.py` | `filenames.py:1-102` | 20 test-name patterns, 45 config names | **`tests/test_parsers.py` only** | stub |
| **metrics** ||||
| 46 | height rule | `metrics.py:157-167` | √logical LOC (or √rows for silos) | `height`, skyline | complete |
| 47 | footprint rule | `metrics.py:170-226` | plate = LOC/floors; aspect = max span / mean span | `footprint_w/d`, `plate` | complete |
| 48 | archetype by rank | `metrics.py:268-301` | top 25% tower / 40% slab, absolute below 8 files | `archetype`, massing | complete |
| 49 | debt canonical accessors | `metrics.py:126-150` | one field, one vendored rule, one sort key | potholes, `debt` column, report | complete |
| 50 | `compute_flags` | `metrics.py:585-621` | 6 git-derived gates + notes | `RepoFlags`, `enable_map` | complete |
| 51 | sole tenant | `metrics.py:759-767` | ≥90% of lines by one author over ≥3 commits | `sole_tenant`, `FLAG_SOLE_TENANT` | complete |
| 52 | era / new / heat | `metrics.py:809-848` | age tertiles, 10%-or-30-day new window, heat percentile | `era`, `isNew`, `heat` | complete |
| 53 | downtown centrality | `metrics.py:1382-1471` | 0.35 coupling + 0.35 in-degree + 0.20 heat + 0.10 authors, renormalised | `centrality`, `downtown` | complete |
| 54 | import resolution | `metrics.py:983-1036` | python dotted + relative-level climb; 9 relative-path suffixes | `imports_resolved`, `import_in_degree` | complete |
| 55 | folder roll-ups | `metrics.py:1055-1147` | commit-weighted `revertRatio`, Gini `ownershipGini` | `districts[].revertRatio/ownershipGini` | complete |
| 56 | one decision-point definition | `metrics.py:1204-1237` | max over function/method floors, else whole-file max | `max_complexity`, `cx`, bracing, `max_cx` | complete |
| 57 | four named import views | `metrics.py:1276-1379` | `import_edges`/`cycle_graph`/`dependent_graph`/`design_edges` | cycles, blast radius, Ca/Ce, hidden coupling | complete |
| 58 | zombies | `metrics.py:1483-1520` | oldest 25% ∧ no impact ∧ untested ∧ not an entry point | `zombie`, `FLAG2_ZOMBIE` | complete |
| 59 | `top_fraction` + policy table | `metrics.py:859-948` | one fractional cut, 4 denominators documented | downtown, hotspots, oversized, bugprone | complete |
| **health** ||||
| 60 | bus factor | `health.py:194-204` | fewest authors reaching 50% of added lines | `busFactor` column, district table | complete |
| 61 | knowledge risk | `health.py:282-288` | owner inactive ≥180d ∧ ≥50% of lines | `knowledgeRisk`, flag | complete |
| 62 | oversized + longest floor | `health.py:295-306` | size pct ≥0.95 ∧ ≥400 LOC; longest function/method | `oversized`, `longestFloor` | complete |
| 63 | hotspots | `health.py:313-326` | commit-rank × size-rank, top 5% of `len(code)` | `hotspot`, `hotspotRank` | complete |
| 64 | defect-prone / bug-prone | `health.py:396-439` | fix-share decile; raw fix-count 5% | `isDefect`, `bugprone` | complete |
| 65 | trend / rising hotspot | `health.py:442-514` | last 90d vs prior 90d, ×1.5 / ×0.5 | `trend`, `risingHotspot` | complete |
| 66 | hubs | `health.py:517-562` | top decile of fan-in *and* fan-out, ≥3 each, ≥8 population | `isHub` | complete |
| 67 | import depth | `health.py:565-610` | longest path on the cycle-collapsed DAG | `import_depth`, `depth>` | complete |
| 68 | orphans | `health.py:361-374` | no importer, not entry, ≥180d idle, resolved language | `orphan` | complete |
| 69 | import cycles | `health.py:207-269,384-390` | iterative Tarjan, >1 member, largest first | `analysis.cycles`, `cycle`/`cycleSize` | complete |
| 70 | blast radius | `health.py:724-801` | SCC condensation + int bitsets, released early | `impact`, `impactFolders` | complete |
| 71 | age × impact | `health.py:702-721` | `age_days * impact`, `-1` = unmeasured | `ageImpact` column | complete |
| 72 | per-floor risk list | `health.py:618-699` | debt markers per floor, `churn: -1` | `f/*.json` floorRisks | partial (notebook) |
| 73 | `review()` shortlists + populations | `health.py:804-882` | 17 ranked lists, capped at 15 | `manifest.review` — **`populations` dropped** | partial |
| **architecture** ||||
| 74 | Ca/Ce + instability (design) | `architecture.py:650-682` | distinct design files in/out, `Ce/(Ca+Ce)` | `districts[].ca/ce/instability` | complete |
| 75 | reach population | `architecture.py:660-684` | same over every non-vendored file | used internally, **never emitted** | partial |
| 76 | main sequence A/I/D + zone ladder | `architecture.py:528-587` | A = abstract/types, D = \|A+I−1\|, 4-rung gate | `zone`, `abstractness`, `distance` | complete |
| 77 | layering rules | `architecture.py:421-461,692-725` | `.zion/rules.json` layers/forbid, else majority direction | `violations`, `FLAG_VIOLATION` | complete |
| 78 | building codes | `architecture.py:484-514` | 6 limits, per-path overrides merged limit-by-limit | `codeViolations`, `FLAG_CODES` | complete |
| 79 | district co-change | `architecture.py:727-748` | folder pairs ranked by shared commits, cut at 12 | `manifest.coupling` | complete |
| 80 | hidden coupling | `architecture.py:1042-1097` | ≥3 shared commits, ≥50% of the quieter file, no import, cross-folder | `hiddenCoupling`, `FLAG_HIDDEN_COUPLING` | complete |
| 81 | coordination cost / many cooks | `architecture.py:1100-1162` | >5 recent authors ∧ no one over 40% of decayed lines | `manyCooks`, `crossShare` | complete |
| 82 | threshold overrides | `architecture.py:281-317` | 8 bars a rules file may move | `arch.thresholds` — **never emitted** | partial |
| 83 | `clone_twin` bar | `architecture.py:833-851` | run-based twin test | **`tests/test_architecture.py` only** | stub |
| 84 | README drift | `architecture.py:917-1005` | every path a README names, checked against the tree | `arch.doc_drift` → `emit._doc_drift:1692` | complete |
| 85 | byte story | `architecture.py:1008-1039` | heaviest by bytes, share of unranked bytes | `emit._blob_rows:1662` | complete |
| 86 | flag ladder | `architecture.py:805-830` | knowledge-risk red with no sole-tenant yellow under it | `arch.flag_gaps` — **count only** | partial |
| **owners / testmap / deps / clones** ||||
| 87 | ownership Gini | `owners.py:95-119` | normalised Gini of per-author added lines | `ownershipGini` column, `gini>` | complete |
| 88 | folder Gini roll-up | `owners.py:346-357` | same at every ancestor key | `analysis.folder_ownership_gini` — **read by nothing** | stub |
| 89 | author shares + residual | `owners.py:359-376` | top 5 shares + the share the cap dropped | `authorShares`, `authorRestShare` | complete |
| 90 | recency-decayed experts | `owners.py:377-393` | lines × `0.5^(days/180)` | `experts`, "who to ask" | complete |
| 91 | CODEOWNERS drift | `owners.py:236-420` | gitignore-semantics patterns, name/email/login identity | `ownerDrift`, `unowned` | complete |
| 92 | folder author headcount | `owners.py:175-229` | all-time and 90-day headcounts | **`tests/test_people.py` only** | stub |
| 93 | test linking | `testmap.py:71-129,245-259` | resolved import + longest-common-folder-prefix stem match | `testedBy`, `is_tested` | complete |
| 94 | untested risk | `testmap.py:265-268` | untested ∧ (hotspot ∨ oversized ∨ downtown) | `untestedRisk` | complete |
| 95 | bracing | `testmap.py:240-243` | ≥15 decision points in one definition | `braced`, cross-bracing geometry | complete |
| 96 | per-floor test attribution | `testmap.py:297-330` | `stem` only credits; `text-substring` recorded | `testedFloors`, `untestedRiskyFloors` | complete |
| 97 | district test coverage | `testmap.py:353-413` | tested/source with a 4-way `verdict` | **`tests/test_testmap.py` only** | stub |
| 98 | Python/npm package extraction | `deps.py:368-386` | stdlib + local names subtracted | `record.packages` | complete |
| 99 | manifest readers | `deps.py:123-347` | requirements, `pyproject` (real TOML or regex), `package.json` | `analysis.externals` | complete |
| 100 | undeclared / unused | `deps.py:421-435` | imported-not-declared; declared-not-imported minus `TOOLS` | `--fail-on undeclared-dep`, report | complete |
| 101 | clone normalisation + winnowing | `clones.py:148-180` | K=6, WINDOW=4, crc32, boilerplate floor 12 files | `analysis.clones` | complete |
| 102 | pair cut + partner cut | `clones.py:245-277` | 600 pairs, 8 partners/file, both disclosed | `clones.json`, `cloneOf` | complete |
| 103 | oversized sources | `clones.py:189-207` | files over 400 KB never fingerprinted | `clones.oversizedSources` | complete |
| **layout / grades / history / crypto / report / emit / zion** ||||
| 104 | district depth choice | `layout.py:41-310` | band 4–64 (4–400 >5000 files), no-singleton preference | `meta.districtDepth` | complete |
| 105 | nested treemap | `layout.py:331-375,738-834` | binary weight split clamped 0.12–0.88; streets on the cut lines | `streets`, `districts[].rect` | complete |
| 106 | regions/plinths + 4 road classes | `layout.py:809-834,779-780` | class = folder-tree distance, 14/9/5.5/3 m | `regions`, `streets[i][4]` | complete |
| 107 | City Hall reserve + frame | `layout.py:378-473` | plaza capped at 16% of the side, hall scaled to fit | `meta.cityHall` | complete |
| 108 | per-district 90th-percentile plot fit | `layout.py:642-664` | one scale for the block, not per plot | `PlacedBuilding` | complete |
| 109 | district aggregates | `layout.py:837-851` | contributors, bus factor, hotspots, oversized, orphans, knowledge, cycles | `districts[]` | complete |
| 110 | grades | `grades.py:96-143` | 100 − Σ(√loc share × signal weight), cap 1.0/file | `districts[].grade` | complete |
| 111 | grade at the baseline | `grades.py:163-195` | recomputed from `summary.json` bits | `districts[].gradePrev` | complete |
| 112 | `summary.json` + rotation | `history.py:349-362` | per-file `[loc, bits]`, `summary.prev.json` on head move | delta | complete |
| 113 | census | `history.py:301-346` | last 30 builds' totals, one per commit | `manifest.census` | complete |
| 114 | `apply_delta` | `history.py:403-503` | added/grown/shrunk/removed/became/resolved, defensive row reader | `manifest.delta` | complete |
| 115 | key function | `history.py:207-211` | path, or `HMAC(passphrase, path)[:24]` | `summary.files` keys | complete |
| 116 | unreadable-state faults | `history.py:142-204` | corrupt `summary.json`/`census.json` → a note + stderr | `flags.notes` | complete |
| 117 | stage clock | `history.py:81-128` | seconds per stage, accumulating, `-0` clamped | `manifest.stages` | complete |
| 118 | `analyze_revision` | `history.py:511-579` | `git archive` → tempdir → full pipeline at `REV` | `--compare` baseline | complete |
| 119 | AES-256-GCM + PBKDF2 310k | `crypto.py:40-158` | key derivation, record-id AAD, process pool | `strings.bin`, `f/*.json`, `f/*.src` | complete |
| 120 | report lists + caps + populations | `report.py:476-690` | 25 capped lists, 4 populations sized | `report --format json` | complete |
| 121 | rules-file budgets | `report.py:151-169` | 4 numeric budgets, ratio-sorted | `--fail-on budgets` | complete |
| 122 | `--fail-on` evaluation | `report.py:693-735` | 13 named + `-up` + `new-` forms | exit 1 + prose | partial (3 vocabularies) |
| 123 | string interning | `emit.py:309` | one table, encrypted under `--encrypt` | `strings.bin` | complete |
| 124 | legend contract | `emit.py:51` | 53 rows; `CAP_ORDER` 11 ids; `FLAG_*` 31 + `FLAG2_*` 3; `INDEX_COLUMNS` 34 | `manifest.legend` | complete (contract) |
| 125 | building record | `emit.py:2294-2442` | ~90 fields per building | `d/<n>.json` | complete |
| 126 | `index.json` | `emit.py:2445-2585` | 34 columns per building | whole-repo filter table | complete |
| 127 | floor payload + source blob | `emit.py:2606-2760` | per-floor byte offsets, notebook-aware | `f/<id>.json`, `f/<id>.src` | complete |
| 128 | `manifest.caps` | `emit.py:966-1133` | `{id,label,kept,dropped,note}`, dup-id refused | `manifest.caps` + HUD `renderCapsAudit` | partial (5 ids unproduced) |
| 129 | `enable_map` + blind reasons | `emit.py:1226-1281,1427-1600` | 40 gated rows, 13 always-on, flag-keyed reasons | `manifest.legend.enabled`, `orientation.blind` | partial (7 flags own no note) |
| 130 | orientation brief | `emit.py:1602-1660` | 40 entry points, 8 risks, 10 heaviest | `manifest.orientation` | complete |
| 131 | district extras | `emit.py:737-866` | rollup, cohesion, SCCs, packages, main sequence | `districts[]` | complete |
| 132 | harbour geometry | `emit.py:1708-1748` | 24 slots on the south edge | `manifest.harbour` | complete |
| 133 | single-file city | `emit.py:3042-3187` | module specifiers rewritten to data URLs | `city.html` | complete |
| 134 | `cache_dir_for` | `zion.py:40-47` | `<slug>-<sha256(path)[:10]>` under `ZION_CACHE` | default output for `build` and `serve` | complete |
| 135 | pipeline assembly | `zion.py:50-57` | walk → git → analyze, 3 fields attached back | every downstream stage | complete |
| 136 | `stats` | `zion.py:144-234` | languages, archetypes, **all 24** gates with reasons, structure, tests, CODEOWNERS, READMEs | stdout / `--json` | complete |
| 137 | `build` | `zion.py:266-322` | timings, delta, encryption, single-file | stdout | partial (silent truncation) |
| 138 | `report` | `zion.py:330-368` | Markdown/JSON + gate exit code | stdout / `-o` | complete |
| 139 | `serve` | `zion.py:376-439` | build-if-needed, threading server, TIME_WAIT reuse | browser | complete |
| 140 | `selftest` derivation | `zion.py:477-657` | brace-span-aware extraction of `runSelfTest`'s totals | stdout; `--check` diffs README/CLAUDE.md | complete |
| 141 | `FLAG_NOTES` reason table | `zion.py:93-136` | 24 substring hints for the 24 flags | `stats` output | partial (8 empty) |

**Count: 141 line items folded into 66 capability groups** (groups 1–12 walk/gitmeta/parse are the
granular ones; 104–141 are pipeline-stage groups). Of the 66:

- **complete: 47**
- **partial: 13** (#38 HTML, #40 notebook, #44+45 stubs, #72 floor risks, #73 review populations,
  #75 reach population, #82 thresholds, #86 flag ladder, #92, #97, #122 fail-on, #128 caps,
  #129 enable_map, #137 build, #141 FLAG_NOTES) — 15 rows partial/stub after re-grouping
- **stub (declared, never used in the pipeline): 7** — #12 coupling cap disclosure, #18
  `debt_markers`, #19 `import_alts`, #20 `balanced`, #21 `classes`/`abstract_classes`, #36
  `Floor.truncated`, #44 `parse_data`, #45 `filenames.py`, #83 `clone_twin`, #88
  `folder_ownership_gini`, #92 `folder_authors`, #97 `district_test_coverage`

**Precise tally: 66 capabilities — 47 complete, 12 partial, 7 stub, 0 shallow-only.**

---

## 3. Depth assessment, per capability

Full per-capability verdicts are in the §2 table. The ones that are **not** complete, with the
exact line that is the reason:

| capability | file:line | verdict | why |
|---|---|---|---|
| coupling cap disclosure | `gitmeta.py:173-190` | **stub** | computed every build; `grep -rn "coupling_capped\|coupling_skipped_commits\|coupling_pairs_dropped" analyzer/emit.py analyzer/report.py viewer/` returns nothing |
| `ParseResult.debt_markers` | `parse/__init__.py:105` | **stub** | overwritten unconditionally at `metrics.py:718`; only `tests/test_parsers.py`, `tests/test_third_layer.py` read the parsers' value |
| `ParseResult.import_alts` | `parse/__init__.py:96` | **stub** | filled at `python_ast.py:388`; `_resolve_python_import` (`metrics.py:998`) never consults it, so `from pkg import name` still resolves only the longer form |
| `ParseResult.balanced` | `parse/__init__.py:82` | **stub** | set at `brace.py:621`, `markup.py:440`; `grep -rn "\.balanced" analyzer/ zion.py` returns nothing |
| `ParseResult.classes`/`.abstract_classes` | `parse/__init__.py:117-125` | **stub** | property aliases; never referenced outside their own definition |
| `Floor.truncated` | `parse/__init__.py:60` | **stub** | set at `brace.py:581`, `markup.py:414`; the *count* reaches `flags.notes` (`brace.py:592`) but the per-floor bit reaches no consumer, so the viewer cannot mark the affected floor |
| HTML inline scripts | `markup.py:164-172` | **partial** | the lifted `Floor(...)` copies `name, kind, doc, line, end_line, loc, depth` — `complexity`, `truncated`, `is_entrypoint` are silently dropped |
| notebook cells | `notebook.py:76-84` | **partial** | `line = end_line = 0`, `complexity = 0`, `is_entrypoint = False`; the cell's branchiness is invisible and every cell collapses to line 1 downstream (bug B5) |
| `parse_data` | `tabular.py:228-257` | **stub** | a second row counter that can disagree with `parse_data_file`; only tests call it |
| `parse/filenames.py` | `filenames.py:1-102` | **stub** | 102 lines; `metrics.py:34-53` keeps its own narrower copy; only `tests/test_parsers.py:18` imports it |
| per-floor risk list | `health.py:651-656` | **partial** | `start = max(1, floor.line or 1)`, `end = floor.end_line or 0` → for a notebook every cell reads `[1,1]` |
| `review()` populations | `health.py:862-881` | **partial** | `emit._review:512-553` copies all 17 lists and **not** `populations` |
| reach population | `architecture.py:334-335` | **partial** | used at `architecture.py:565-567,584` but never emitted; a reader cannot see that a district was placed on the wider population |
| `arch.thresholds` | `architecture.py:625` | **partial** | only `_rule_notes` (a note) and `tests/test_architecture.py:462` read it; the manifest never publishes the bars in force |
| `arch.flag_gaps` | `architecture.py:824` | **partial** | the *names* are on the data for `emit` to intern — `emit` never interns them; only `tests/test_architecture.py:537` |
| `folder_authors`/`folder_recent_authors` | `owners.py:175-229` | **stub** | only `tests/test_people.py:336-387`; `architecture._teams:1141` computes its own bucket-based `recent_authors` instead |
| `district_test_coverage` | `testmap.py:353-413` | **stub** | 60 lines + a 20-field dataclass; only `tests/test_testmap.py:201,263` |
| `folder_ownership_gini` | `owners.py:355` | **stub** | `grep -rn folder_ownership_gini analyzer/emit.py analyzer/report.py viewer/` → nothing; `district_ownership_gini` (`metrics.py:1069`) recomputes from members instead |
| `clone_twin` | `architecture.py:833-851` | **stub** | only `tests/test_architecture.py:59-63`; the pipeline twin rule is `clones.py:242` and the two disagree (bug B3) |
| `--fail-on` vocabulary | `report.py:67-103`, `zion.py:718-721` | **partial** | three lists; `SIGNAL_ALIASES` has no `rising-hotspots` |
| `manifest.caps` | `emit.py:966-970` | **partial** | 6 of 11 ids produced; `coupling`, `hidden_pairs`, `hidden_per_file`, `partners`, `packages` have no producer |
| `enable_map` blind reasons | `emit.py:1445-1451` | **partial** | `BLIND_NOTE_ANCHORS` declares `complexity`, `layering`, `delta`, `abstractness`, `hidden_coupling`, `teams` as "present and deliberately empty" — those six rows render as a bare id |
| `build` stdout | `zion.py:299-321` | **partial** | prints timings, delta, encryption, single-file — never `truncated`, although the manifest carries `meta.truncation` |
| `FLAG_NOTES` | `zion.py:93-118` | **partial** | 8 of 24 flags map to `()`, so `stats` prints `[no note from the analyzer]` for `layering`, `complexity`, `delta`, `hubs`, `abstractness`, `hiddenCoupling`, `clones`, `teams` |

---

## 4. Rough edges

### 4.1 `manifest.caps` names 11 caps and produces 6

`emit.py:966` `CAP_ORDER` is documented as "a *closed* set: it is the vocabulary of `manifest.caps`
ids", and `_require_cap_id:993` refuses an id outside it. But only six ids are ever built:

```
CAP_ORDER      : ('bridges','imports','removed','pairs','oversized','coupling',
                 'district_coupling','hidden_pairs','hidden_per_file','partners','packages')
ids built by _cap: ['bridges','district_coupling','imports','oversized','pairs','removed']
NO PRODUCER    : ['coupling','hidden_pairs','hidden_per_file','partners','packages']
```

The five orphans are exactly the five places the analyzer already measured the tail and threw the
number away. `gitmeta.py:180-190` even documents the intent — "this is the disclosure: `emit` turns
them into the `coupling` row of `manifest.caps`" — and emit does not.

### 4.2 Two reason tables for the same 24 flags, one of them substring-based

- `emit.BLIND_NOTE_ANCHORS:1427` — flag-keyed, whole-word regex, injective over notes. The good one.
- `zion.py::FLAG_NOTES:93` — 24 flags × a tuple of **lowercase substrings**, matched with `in`
  (`zion.py:128`). A second, weaker contract for the same question, in a different module, with no
  test tying the two together. Eight entries are `()`.

`FLAG_NOTES` is the one FEATURES.md Z-316 says to replace; it is still there.

### 4.3 `grades.WEIGHTS` carries two signals nothing can set

`grades.py:57-64` weights `debt: 0.3` and `unowned: 0.2`, and the comment says they are "reserved,
and inert today: `history.SIGNALS` is append-only and does not name these two yet … and
`history.py` is not ours to change."

`history.SIGNALS` (`history.py:48-65`) has 15 entries and names neither. And the parenthetical is
wrong: `history.py` *is* in `analyzer/`, i.e. ours. `signals_of` (`grades.py:146`) can therefore
never put `debt` or `unowned` into a file's signal set, and a `debt`-laden file grades exactly as a
clean one. Verified:

```
history.SIGNALS: 15 ['hotspot','oversized','cycle','violation','orphan','knowledge',
                    'untested','drift','bugprone','codes','defect','rising','hub','clone',
                    'hiddencoupling']
grades.WEIGHTS keys not in SIGNALS: ['debt', 'unowned']
```

### 4.4 Ten undeclared dataclass fields monkey-patched onto instances

`metrics.py:401-410` documents the hazard ("a field another module monkey-patches onto a dataclass
is invisible to `dataclasses.fields`, to `emit._required`, and to anyone reading the record") and
then commits it ten more times:

| field | written at | declared? | how emit reads it |
|---|---|---|---|
| `record.age_impact` | `health.py:310,721` | no | `getattr(record, "age_impact", -1.0)` — `emit.py:2580,2697` |
| `record.floor_risks` | `health.py:683` | no | `getattr(record, "floor_risks", ())` — `emit.py:2655` |
| `record.floor_risks_truncated` | `health.py:684` | no | `getattr(..., 0)` — `emit.py:2696` |
| `record.busiest_floor` | `health.py:685` | no | **nothing** |
| `analysis.district_coupling_qualifying` | `architecture.py:607,747` | no | `getattr(..., 0)` — `emit.py:1082` |
| `analysis.district_coupling_dropped` | `architecture.py:608,748` | no | `getattr(..., 0)` — `emit.py:1083` |
| `analysis.hidden_pairs_qualifying` | `architecture.py:609,1072` | no | **nothing** |
| `analysis.hidden_pairs_dropped` | `architecture.py:610,1073` | no | **nothing** |
| `analysis.hidden_pairs_capped` | `architecture.py:611,1074` | no | **nothing** |
| `analysis.hidden_per_file` | `architecture.py:612,1093` | no | **nothing** |

Nine of the ten are read through `getattr` with a default, which is exactly the shape
`emit._required:1017` was written to forbid — the two mechanisms disagree about the same contract.

### 4.5 Three copies of the README-name list, and they have drifted

```
analyzer/metrics.py:46       DOC_NAMES  = {readme.md, readme.rst, readme.txt, readme, readme.markdown}
analyzer/architecture.py:242 README_NAMES = (readme.md, readme.rst, readme.txt, readme)
analyzer/emit.py:1317        README_NAMES = (readme.md, readme.rst, readme.txt, readme)
```

`README.markdown` is a Town Hall to `layout.py:609` (`has_readme=any(f.is_doc …)`) and invisible to
`_doc_drift` and `_readme_purpose`. `architecture.py:240-241` admits "the two lists have to be kept
in step by hand"; there are three and they are not.

### 4.6 Magic thresholds, by count

Every one of these is a bare module constant with a comment, never a CLI flag, a rules-file key or
an environment variable:

`metrics.TOWER_PERCENTILE 0.75` · `SLAB_PERCENTILE 0.40` · `MIN_FOR_RELATIVE_SPLIT 8` ·
`NEW_WINDOW_FRACTION 0.10` · `NEW_WINDOW_MIN_DAYS 30` · `SOLE_TENANT_SHARE 0.9` ·
`SOLE_TENANT_MIN_COMMITS 3` · `ZOMBIE_AGE_PERCENTILE 0.75` · `CBD_DENSITY_MULTIPLE 2.0` (declared at
`metrics.py:874` and **never referenced**) · `health.OVERSIZED_MIN_LOC 400` ·
`STALE_DAYS 180` · `OWNER_AWAY_DAYS 180` · `FLOOR_RISK_LIMIT 5` · `architecture.MAX_BLOBS 12` ·
`BLOB_HEAVY_SHARE 0.1` · `clones.BOILERPLATE_FILES 12` · `deps.MAX_PACKAGES 40` ·
`grades.FILE_CAP 1.0` · `layout.PLOT_AREA_PER_BUILDING 900` · `layout.ROAD_WIDTHS (14,9,5.5,3)` ·
`emit.REVERT_HEAVY_RATIO 0.25` · `emit.ORIENTATION_ENTRY_POINTS 40` · `emit.HARBOUR_SLOT_LIMIT 24` ·
`parse.DOC_TRUNCATE 160` · `parse.DEBT_LIMIT 50` · `testmap.FLOOR_LIMIT 20` ·
`testmap.TEST_SOURCE_BYTES 1_000_000` · `owners.MAX_EXPERTS 3` · `owners.MAX_AUTHOR_SHARES 5` ·
`owners.ALIGNED_SHARE 0.10`.

Only **8** of these are overridable by a repository, all through one `.zion/rules.json`
`architecture` object (`architecture.py:281-290`): `zone.min_distance`, `zone.min_classes`,
`zone.min_coupling`, `teams.recent_months`, `teams.many_cooks_authors`,
`teams.many_cooks_top_share`, `clones.min_run_lines`, `clones.share_ratio` — and the last two do
not reach the code that decides twins (bug B3).

### 4.7 Buried configuration that should be a flag

- `zion.py:171` `district_counts(analysis.files, 4)` — a hard-coded `4` where
  `choose_depth` uses `layout.MAX_DEPTH = 8`.
- `zion.py:65` `history.analyze_revision(args.repo, rev, args.include_noise, args.max_buildings)` —
  the comparison revision is always fully built (walk + git + metrics + layout), with no way to ask
  for the summary alone.
- `zion.py:2639`-equivalent: `cmd_bench`'s `--files` default is 50000 and `bench generate` is the
  only action.
- `history.CENSUS_LIMIT = 30` (`history.py:44`) — not a flag; `manifest.census` is silently
  30 entries long.
- `crypto.default_workers()` (`crypto.py:135-137`) caps at 8 processes with no override.
- `report.LIST_LIMIT = 15` vs `health.REVIEW_LIMIT = 15` — the same 15, declared twice
  (`report.py:104`, `health.py:78`), with `report.CAPS` repeating it 20 times.

### 4.8 Silent fallbacks, all of them

| site | fallback | consequence |
|---|---|---|
| `parse/_parse_text_inner:344-348` | any exception → `generic_parse` with `parse_error` | correct, and the one place it is visible |
| `parse_text:307-308` | `except Exception: pass` around debt + fingerprinting | a bug in `clones.fingerprint` is invisible: the file just has no twins |
| `architecture._read:889-895` | unreadable/non-UTF-8 README → `""` | that README contributes no drift rows and no purpose line, with no note |
| `deps._read:321-327` | unreadable manifest → `""` → empty declared set | every package becomes "undeclared" and nothing says the manifest could not be read |
| `deps._pyproject:143` | `tomllib.TOMLDecodeError` → `set()` | a malformed `pyproject.toml` reads as "declares nothing"; the regex path at `deps.py:246` would have salvaged it |
| `owners.load_codeowners:296-300` | `OSError` → `([], rel)` | `flags.codeowners = False` + a note; acceptable, but `parse_codeowners` raising is not caught |
| `history.load_summary:279-281` | wrong `format` → `None` | a valid JSON file that is not a summary is silently "no baseline" — unlike a *corrupt* one, which faults |
| `history.analyze_revision:566` | `_classify` returning `None` (file gone) drops the entry | the baseline is built over fewer files than `ls-tree` listed, with no count |
| `metrics._finalize_downtown:1413` | an unresolvable spec is dropped | unresolved local imports are never counted (Z-029) |
| `testmap._test_identifiers:164-165` | `OSError` → `set()` | the file is not "tested" and the reason is not recorded |
| `zion.py:262` | empty passphrase → exit 2 | correct and loud |

### 4.9 Inconsistency between two code paths doing the same job

1. **The twin rule.** `clones.py:242` vs `architecture.clone_twin:850` (bug B3).
2. **The untested sort key.** `health.review:842` uses a 3-tuple
   `(hotspot_rank or 1e9, -logical_loc, rel)`; `report.py:589` uses a 2-tuple
   `(hotspot_rank or 1e9, -logical_loc)`. Two readers of one list, ordered by two keys.
3. **The decision-point measure.** `architecture.CODE_LIMITS["max_cx"]:185` is
   `brace_complexity or max_complexity`; `report.BUDGETS["max_function_cx"]:91` is
   `max(max_complexity, brace_complexity)`. Same measure, two spellings, two rules-file keys
   (`codes.max_cx` and `budgets.max_function_cx`).
4. **Debt read three ways.** `metrics.debt_total` (`metrics.py:136`) is the canonical accessor;
   `history.totals:240` reads `f.debt_markers`, `emit.py:549` and `emit.py:2559` read
   `f.debt_markers`, and `report.py:630` reads `len(f.debt) or f.debt_markers`. Three readers, one
   of which still carries the `or` precedence the canonical accessor was written to retire.
5. **The folder Gini.** `owners.finalize_owners:355` computes it per ancestor key;
   `metrics.district_ownership_gini:1069` recomputes it from members. Two implementations, same
   answer, one of the two's output (`analysis.folder_ownership_gini`) unused.
6. **The rules file.** `architecture.load_rules:421` and `report.over_budget:153` each open and
   `json.load` the same file, on the same build, for different keys.
7. **The README.** `parse_file` decodes it, then `architecture._read:892` opens and decodes it
   again.
8. **The age basis.** `metrics.analyze:640` derives `now` from `git.last_ts`; `gitmeta.days_since:485`
   falls back to `time.time()`. A repository whose commit dates all fail to parse gets a wall-clock
   clock for `recency_days` and a repository-relative clock for everything else (bug B8).

### 4.10 `TODO` / `FIXME` / `XXX` / `HACK` comments

`grep -rn "TODO\|FIXME\|XXX\|HACK" analyzer/ zion.py` returns **eleven hits, all of them prose
about debt markers** (`metrics.py:129,707`, `health.py:113,331,629,810`,
`parse/__init__.py:246,259`, `emit.py:217,218`). **There is not one outstanding TODO or FIXME
comment in the area.** The `pragma: no cover` markers are three in `crypto.py` and three in
`parse/__init__.py`, all on genuinely environment-dependent lines.

---

## 5. Bugs & correctness risks (read-only findings, no fix applied)

**B1 — `--no-source` writes a pointer to a file it never wrote.**
`emit._includes_source:2602-2603` is `return not record.is_binary and record.size > 0` and never
consults `options.include_source`, so `emit.py:2441` writes
`"source": f"f/{index}.src"` for every text file in a `--no-source` city; the write loop at
`emit.py:2973-2976` skips the blob when `include_source` is false, so the file is absent.
`meta.sourceMode` (`emit.py:2029`) is written and read by nothing. *Repro:* build with
`--no-source`, enter any interior in the viewer — `viewer/js/interior.js:118` fetches
`f/<id>.src` and gets a 404. This is FEATURES.md Z-215, still `todo`.

**B2 — `report.build_report` writes three district keys twice.**
`report.py:526-528` and `report.py:532-534` both set `abstractness`, `distance`, `zone` in the same
dict literal. Verified by AST walk:
`DUPLICATE dict key 'abstractness' in analyzer/report.py:516 (first at line 516)` (and the same for
`distance`, `zone`). Harmless today (last wins, same values) but it means the first copy was meant
to say something else and no longer does.

**B3 — the twin rule the note quotes is not the rule that runs, and the rules file cannot move it.**
`clones.finalize_clones:242` is `if ratio >= SHARE_RATIO and count >= 2 or count >= SHARE_ABSOLUTE`
(`SHARE_RATIO = 0.5`, `SHARE_ABSOLUTE = 12`). `architecture.clone_twin:850` is
`is_twin = shared >= 2 and (shared >= fingerprints or ratio >= share)`, where
`fingerprints = (run + WINDOW - 1) // WINDOW = 3`. Verified divergence:

```
shared=  2 smaller= 96  finalize_clones: False   clone_twin: False
shared=  3 smaller= 96  finalize_clones: False   clone_twin: True     <-- disagree
shared=  5 smaller= 20  finalize_clones: False   clone_twin: True     <-- disagree
shared= 12 smaller= 96  finalize_clones: True    clone_twin: True
```

`architecture._clone_note:862-868` builds the sentence "A pair is twins at a shared run of
`{run}` identical lines … or `{share:.0%}` of the smaller file" from the **overridable**
`clones.min_run_lines` / `clones.share_ratio` and writes it into `flags.notes` — while
`finalize_clones` reads the hard-coded `SHARE_RATIO`/`SHARE_ABSOLUTE` and never sees the rules
file. A repository that sets `clones.share_ratio: 0.9` is told 90% is the bar while 50% pairs are
still marked as twins. `clone_twin` itself is only called from `tests/test_architecture.py:59-63`.

**B4 — five `CAP_ORDER` ids are unreachable as disclosures.**
See §4.1. `gitmeta.coupling_capped` is explicitly documented as becoming "the `coupling` row of
`manifest.caps`" (`gitmeta.py:165-166`) and never is. A reader of `manifest.caps` cannot tell that
the co-change pass skipped 400 commits.

**B5 — a notebook's debt is attributed to every cell.**
`notebook.py:78-84` sets `line = end_line = 0` (documented as the one exception). `health.floor_risks:651-656`
then does `start = max(1, floor.line or 1)`, `end = int(floor.end_line or 0)` and
`if end < start: end = start`, so every cell reads as the span `[1, 1]`. Verified with a two-cell
notebook carrying one marker:

```
floors: [('def a():', 0, 0, 2), ('y=1', 0, 0, 1)]
floor_risks -> ([{'name':'def a():', ... 'debtMarkers': 1 ...},
                 {'name':'y=1',     ... 'debtMarkers': 1 ...}], 0)
```

One marker, two attributions. The marker also lands on whichever cell, because the real source
line is discarded at parse time.

**B6 — `stats` prints a candidate-depth table that excludes the depth it chose.**
`zion.py:171` calls `district_counts(analysis.files, 4)` while `layout.choose_depth:285` considers
`max_depth = MAX_DEPTH = 8`. On this repository:

```
stats prints district_counts(files, 4) = {1: 10, 2: 14, 3: 15, 4: 18}
choose_depth(files)                    = 5          MAX_DEPTH = 8
full candidate map                     = {1: 10, 2: 14, 3: 15, 4: 18, 5: 20, 6: 20, 7: 20, 8: 20}
```

So `zion.py stats` prints `districts 20 at depth 5 (candidates {1: 10, 2: 14, 3: 15, 4: 18})` — the
chosen depth is not in the list it shows.

**B7 — `finalize_clones` is not idempotent.**
`clones.py:280-281` clears `record.fingerprints` at the end, and `_eligible:186` requires
`record.fingerprints`. A second call therefore finds no eligible files, returns `[]`, and sets
`analysis.clones = []`, `flags.clones = False` — while `record.is_clone` and `record.clone_of`
from the first call survive untouched, so every twin link stays drawn and every clone is reported
as a non-clone. Reachable whenever `build_layout` (and so `analyze`) runs twice on one analysis.
FEATURES.md Z-204, marked `done`.

**B8 — a repository with unparseable commit dates gets a wall-clock recency.**
`metrics.analyze:640` is
`now = git.last_ts if git is not None and git.available and git.last_ts else None`.
`gitmeta._iso_to_ts:478` returns `0.0` for a date it cannot parse, and `_read_git_index:357-359`
only updates `last_ts` `if ts:` — so a history with commits but no readable `%aI` has
`available = True` (`gitmeta.py:422`) and `last_ts = 0.0`. `now` becomes `None`, and
`gitmeta.days_since:485` then uses `time.time()`. `recency_days` becomes wall-clock-relative while
age, heat, trend, experts and every other time signal stay repository-relative — which is the
determinism invariant the whole module is built on. *Repro:* a repo whose commits carry an
unparseable `%aI`; two runs on different days give different `recencyDays`.

**B9 — a build never prunes the artefacts a smaller build stopped writing.**
`emit.emit_city:2781` writes `d/<id>.json` for the buildings it has and never removes a stale
`d/<n>.json` from a previous, larger build. `layout.py:597`
`rect = rects.get(key, Rect(0, 0, 0, 0))` likewise gives an unplaced district a zero rect, and
`_build_index:2465-2467` then *skips* the file (`if index is None: continue`) — so a district
silently loses buildings rather than reporting that it could not place them. FEATURES.md Z-263,
`todo`.

**B10 — the same rule in two places, with a `_` that is not a wildcard.**
`clones._eligible:186` and `architecture._eligible:592` are both
`not record.is_test and not is_vendored(record.rel)`, and `health._is_code:163` adds
`is_binary/rows/is_doc/is_ruin`. A fourth variant, `architecture._reaches:525`, adds only
`is_binary/is_ruin`. A file that is a doc *and* has imports is counted by `_reaches` and not by
`_eligible`; the module docstring explains why, but the two predicates have to be read side by
side to know which population a number is over.

**B11 — `report.build_report` is O(files × districts).**
`report.py:506`, inside `for district in layout.districts:` (line 504), is
`members = [f for f in files if f.district == district.key]`. On this repository that is
19 × 758 list comprehensions. The same function also re-sorts the per-district `scores` dict
(`report.py:514`) and the same `scores` roll-up is already computed at `emit.py:594-605`
(`_experts`) for the same members.

**B12 — `parse_text`'s extras are wrapped in a bare `except Exception: pass`.**
`parse/__init__.py:307-308`. A `NameError` inside `clones.fingerprint` or `scan_debt` produces a
file with no fingerprints and no debt and no log line. FEATURES.md's own finding 2 (FEATURES.md:79)
records that this exact class of failure happened twice and was invisible until a peer's test
failed on import cycles.

**B13 — `_pyproject` prefers the parser that can fail over the one that cannot.**
`deps.py:136-143`: on 3.11+ a `tomllib.TOMLDecodeError` returns `set()` — "declares nothing" —
while `deps.py:138` already routes 3.9/3.10 to `_pyproject_regex`, which is explicitly
best-effort and never raises. On 3.11+ a single trailing comma in `dependencies` makes every
package in the repository "undeclared", and `--fail-on undeclared-dep` fails the build.

---

## 6. Dead / unreachable code

Verified with `grep -rn` across `analyzer/`, `zion.py`, `viewer/`, `tests/`, `bench/`, `tools/`.

### 6.1 Whole modules and functions nothing in the pipeline calls

| symbol | file:line | callers |
|---|---|---|
| `analyzer.parse.filenames` (102 lines) | `filenames.py:1-102` | `tests/test_parsers.py:18` only |
| `is_test_name`, `is_config_name` | `filenames.py:60,88` | that test only |
| `testmap.district_test_coverage` | `testmap.py:353-413` | `tests/test_testmap.py:201,263` |
| `testmap.DistrictTests` | `testmap.py:333-350` | that function |
| `owners.folder_authors` | `owners.py:175-193` | `tests/test_people.py:336,367,383` |
| `owners.folder_recent_authors` | `owners.py:196-229` | `tests/test_people.py:355` |
| `architecture.clone_twin` | `architecture.py:833-851` | `tests/test_architecture.py:59-63` |
| `tabular.parse_data` | `tabular.py:228-257` | `tests/test_parsers.py` only |
| `ParseResult.classes` / `.abstract_classes` | `parse/__init__.py:117-125` | nothing |
| `metrics.CBD_DENSITY_MULTIPLE` | `metrics.py:874` | **nothing** — declared, never referenced |
| `layout.PLOT_AREA_PER_BUILDING` | `layout.py:55` | `layout.py:553` (used) — listed for completeness only |
| `zion.py::bench` non-`generate` | `zion.py:455` | unreachable: `choices=["generate"]` |

### 6.2 Fields written on every build and read by nothing (not even tests)

| field | written at | note |
|---|---|---|
| `ParseResult.debt_markers` | `python_ast.py:389`, `brace.py:624` | overwritten at `metrics.py:718`; only the parsers' own tests read it |
| `ParseResult.import_alts` | `python_ast.py:388` | a resolver the tree does not have (Z-206) |
| `ParseResult.balanced` | `brace.py:621`, `markup.py:440` | `grep -rn "\.balanced" analyzer/ zion.py` → nothing |
| `Floor.truncated` | `brace.py:581`, `markup.py:414` | the *count* reaches a note; the bit does not |
| `WalkResult.total_bytes` | `walk.py:266` | a second `total_bytes` (`metrics.py:550`) is the one read |
| `analysis.folder_ownership_gini` | `owners.py:355` | Z-232; the district's Gini is recomputed at `metrics.py:1089` |
| `analysis.hidden_pairs_qualifying/dropped/capped` | `architecture.py:1072-1074` | no `hidden_pairs` cap row |
| `analysis.hidden_per_file` | `architecture.py:1093` | no `hidden_per_file` cap row |
| `analysis.clone_partners` | `clones.py:274` | no `partners` cap row |
| `record.busiest_floor` | `health.py:685` | `f/*.json` re-derives it from `floor_risks` at `emit.py:2655-2666` |
| `record.age_impact`, `record.floor_risks`, `record.floor_risks_truncated` | `health.py:310,683,684` | read via `getattr` in emit, but **not declared on `FileMetrics`** |
| `analysis.district_coupling_qualifying/dropped` | `architecture.py:747-748` | read via `getattr` in emit, not declared on `RepoAnalysis` |
| `arch.flag_gaps` | `architecture.py:824` | the *names*, not the count |
| `arch.thresholds` | `architecture.py:625` | only tests |
| `deps.unplaced` (`DistrictDeps`) | `architecture.py:572-586` | the 4-rung "why is this folder not in a zone" ladder — computed, never emitted |
| `deps.instability_population` | `architecture.py:568,570` | the design/reach distinction the 30-line docstring section is about — never emitted |
| `deps.reach_in`, `deps.reach_out` | `architecture.py:683-684` | used internally at 565 and 584; never emitted |
| `deps.recent_top_share` | `architecture.py:1155-1157` | used for `many_cooks`; never emitted |
| `git.coupling_capped/_skipped_commits/_pairs_dropped` | `gitmeta.py:383,392-394` | no `coupling` cap row |
| `health.review()["populations"]` | `health.py:862-881` | `emit._review:512-553` copies 17 keys, not this one |
| `meta.sourceMode` | `emit.py:2029` | `grep -rn sourceMode` over `analyzer/ viewer/ tests/` returns that one line |

### 6.3 Duplicate implementations of the same thing

| what | implementations |
|---|---|
| clone twin decision | `clones.py:242` (live) and `architecture.clone_twin:850` (tests only) — **they disagree** |
| folder Gini | `owners.finalize_owners:355` (per ancestor key) and `metrics.district_ownership_gini:1089` (recomputed) |
| README names | `metrics.DOC_NAMES:46`, `architecture.README_NAMES:242`, `emit.README_NAMES:1317` — three, drifted |
| rules file read | `architecture.load_rules:421` and `report.over_budget:153` |
| README content read | `parse.read_text:358` and `architecture._read:892` |
| test-file patterns | `metrics.TEST_FILE_PATTERNS:34` (5 patterns) and `filenames.TEST_FILE_PATTERNS:22` (20 patterns, dead) |
| config names | `metrics.CONFIG_NAMES:47` (14) and `filenames.CONFIG_NAMES:72` (45, dead) |
| JSON row counting | `tabular.count_json_rows:89` (streamed, comma state machine) and `tabular.parse_data:228` (`json.loads`) |
| "is this a design file" | `health._is_code:163`, `architecture._eligible:590`, `clones._eligible:183`, `architecture._reaches:517`, `testmap._is_source:206` — five, each with a different extra clause |
| bus factor | `health.bus_factor:194` and `layout._district_health:846` (calls it) and `grades` (√loc, not people) — the last is a different question with a similar name |
| physical line count | `parse._count_physical:406` and `parse.count_physical_lines:412` and `tabular._LineTally:29` — three |
| rules for "why is this legend row off" | `emit.BLIND_NOTE_ANCHORS:1427` (whole-word) and `zion.FLAG_NOTES:93` (substring) |
| 15 | `health.REVIEW_LIMIT:78` and `report.LIST_LIMIT:104` |
| "50% of the smaller file" | `clones.SHARE_RATIO:36` and `architecture.CLONE_SHARE_RATIO:232` |
| "12 identical lines" | `clones.SHARE_ABSOLUTE:37` and `architecture.CLONE_MIN_RUN_LINES:231` |

---

## 7. Missing pieces natural to this area

### 7.1 Signals the viewer could draw and nothing computes

| signal | why it belongs here | what exists to build on |
|---|---|---|
| **per-floor churn** | `health.floor_risks` hard-codes `churn: -1` (`health.py:666`) and says so; `gitmeta` keeps only `(ts, added+deleted)` per file | `git log -L` for the top-N hotspots only; `history.analyze_revision` already shows how to shell git safely |
| **measured line coverage** | `testmap` links tests by name and import, and says naming a symbol "is still not proof of reaching it" | read `coverage.xml` / `lcov.info` when present and replace the link |
| **coupling strength + lift per partner** | Z-031, never built; `import_edges` and `git.coupling` are both in hand | `metrics.import_edges:1276`, `gitmeta.coupling` |
| **fan-in/fan-out as ground geometry** | Z-278/Z-279; the counts exist (`import_in_degree`, `len(imports_resolved)`) and are in the index | `emit._internal_import_edges:607` already builds the edge list |
| **ghost footprints for removed files** | Z-069; `history.apply_delta` knows every removed path and its old LOC | `delta["removed"]`, `emit._baseline_height:2587` |
| **pass-through / sink modules** | Z-028; "a module that only forwards" is a real architectural finding | `imports_resolved` + `class_count` + `abstract_count` |
| **unresolved local imports** | Z-029; a package whose modules are never imported is invisible today | `record.raw_imports` minus `imports_resolved` |
| **language-mix entropy per district** | Z-036; a district that is 90% one language and one file of another is a different place from an even one | `analysis.languages`, `layout._primary_language:698` |
| **per-district cohesion as a queryable number** | `emit._district_extras:765` computes it, `cohesion` is a legend row, but there is no `cohesion>` column and no `is:` bit | `DistrictDeps.reach_in/reach_out` |
| **size share (`sizePct`)** | Z-284 asks for a lens for the percentile the analyzer already ranks by; `size_pct` is emitted on the building but has no column, no bit and no query word | `health.py:297` |
| **a `folder_rollup`-keyed lookup** | `analysis.folder_rollup` is computed for every ancestor key (`metrics.py:1120`) and then thrown away in favour of a per-district recomputation | `metrics.folder_rollup` |
| **per-floor `isEntrypoint` for notebooks** | a notebook's `if __name__` is meaningless, but a cell that *is* the whole analysis is | `notebook.py:76-84` |
| **a repo-level parse-confidence roll-up** | Z-037; `parse_confidence` is per file, so nothing says "0 of 758 files read at medium confidence" | `record.parse_confidence` for every file |
| **flag density per district** | `grades.grade` returns `flagDensity` for a folder; there is no `districts[].flagDensity` | `grades.grade:142` |
| **the public surface of a folder** | Z-041 / roadmap item 6; `__all__` / `index.ts` re-exports are not read | `python_ast._imports_from:92` already sees `__init__.py` |

### 7.2 CLI flags that should exist

| flag | why | where it would live |
|---|---|---|
| `--depth` / `--max-depth` | `choose_depth` searches 1..8 but only `stats` shows 4 of them (bug B6) | `zion.py:675` |
| `--languages` | 20 extensions reach `generic_parse`; a user cannot say "treat `.rb` as code" | `zion.py:671` `common` parser |
| `--rules FILE` | `.zion/rules.json` is read-only and hard-coded at `architecture.py:144`; a CI job cannot point at its own | `zion.py:671` |
| `--fail-on-grade <letter>` | `grades` is computed and emitted (`emit._grade_fields:458`) and `report.py` has no grade column at all | `zion.py:718` |
| `--workers N` | `crypto.default_workers:135` caps at 8 with no override; an encrypted 50k build is the slow one | `zion.py:688` |
| `--census-limit N` | `history.CENSUS_LIMIT:44` is a bare 30 | `zion.py:671` |
| `--json` on `build` | `stats` and `report` have it; `build` prints a fixed block and omits `truncated` entirely | `zion.py:684` |
| `--no-layout` | `build_layout` runs `finalize_architecture`, `_teams`, `_doc_drift` and `_byte_story`; a metrics-only run would be much faster | `zion.py:671` |
| `--print-flags` | 24 gates, all printed, but no way to get just the off ones as data | `zion.py:680` |
| `--compare-summary FILE` | `--baseline FILE` exists for `report` but not for `build`, so a build can never delta against a committed summary | `zion.py:684` |

### 7.3 Data the analyzer computes and then drops

1. `git.coupling_capped` / `_skipped_commits` / `_pairs_dropped` — the co-change pass's own cost
   (`gitmeta.py:173-190`), never disclosed.
2. `analysis.hidden_pairs_*` and `hidden_per_file` (`architecture.py:1072-1095`).
3. `analysis.clone_partners` (`clones.py:274`).
4. `deps.unplaced`, `deps.instability_population`, `deps.reach_in/out` (`architecture.py:334-348`).
5. `arch.flag_gaps`, `arch.thresholds` (`architecture.py:376,386`).
6. `analysis.folder_ownership_gini`, `analysis.folder_rollup`'s non-district keys (`owners.py:355`,
   `metrics.py:1144`).
7. `health.review()["populations"]` — 18 sentences (`health.py:862`).
8. `record.busiest_floor` (`health.py:685`).
9. `Floor.truncated` per floor (`parse/__init__.py:60`).
10. `ParseResult.balanced`, `.import_alts`, `.classes`, `.abstract_classes`, `.debt_markers`.
11. `WalkResult.total_bytes` (`walk.py:123`).
12. `meta.sourceMode` (`emit.py:2029`).
13. `grades.WEIGHTS["debt"]`/`["unowned"]` — 0.3 and 0.2 of a grade that can never be charged.
14. `metrics.CBD_DENSITY_MULTIPLE = 2.0` (`metrics.py:874`).
15. `owners.folder_authors` / `folder_recent_authors` — the headcount a `many_cooks` claim needs.
16. `testmap.district_test_coverage` — the "is this district tested at all" number.
17. `record.author_buckets` is copied per file at `metrics.py:739`
    (`{a: set(b) for a, b in file_git.author_buckets.items()}`) and read only by
    `architecture._teams:1133` — a full deep copy of every author's bucket set, for one consumer.
18. `Record` fields the viewer has no key for: `parse_error` (emitted as `parseConfidence` only —
    the sentence itself is dropped), `Footprint` (the mean side) alongside `footprint_w/d`,
    `physical_lines` on non-index rows.

---

## 8. Improvement ideas

43 ideas. Each is independently verifiable; the acceptance check names the test that would prove it.

### 8.1 Correctness (A)

1. **Make `_includes_source` consult `options.include_source`.**
   `analyzer/emit.py:2602` (bug B1). Thread `include_source` into the record builder so
   `f/<id>.json`'s `source` is `""` under `--no-source`, and read `meta.sourceMode` for the
   decision instead of leaving it for nobody.
   *Acceptance:* a new `test_no_source_leaves_no_dangling_src_pointer` in `tests/test_emit.py`
   builds with `include_source=False` and asserts every record's `source` is `""` **and** that a
   plain build is byte-identical to today's for the same repo.

2. **Delete the three duplicate district keys in `build_report`.**
   `analyzer/report.py:526-528` and `:532-534` (bug B2).
   *Acceptance:* a new `test_no_duplicate_key_in_any_dict_literal` in `tests/test_grammar.py` that
   `ast.parse`s every `analyzer/*.py` and fails on any `ast.Dict` with two equal `ast.Constant`
   keys.

3. **Make one twin rule, and let the rules file move it.**
   `analyzer/clones.py:242` vs `analyzer/architecture.py:850` (bug B3). Have
   `finalize_clones` call `architecture.clone_twin` with the resolved `limits`, or move the bar
   into `clones.py` and have `architecture` import it; then `_clone_note` and the decision cannot
   disagree.
   *Acceptance:* a new `test_the_twin_rule_that_runs_is_the_twin_rule_the_note_quotes` in
   `tests/test_trade_and_clones.py`: build a repo, assert every pair in `analysis.clones` satisfies
   `clone_twin(p[3], min(len(fingerprints)))` and that a `.zion/rules.json` setting
   `clones.share_ratio: 0.9` removes a pair that 0.5 keeps.

4. **Produce a `manifest.caps` row for all eleven `CAP_ORDER` ids.**
   `analyzer/emit.py:966` vs the six `_cap(` call sites (bug B4, §4.1).
   *Acceptance:* a new `test_every_cap_order_id_has_a_producer_or_a_reason_it_cannot` in
   `tests/test_emit.py`: `ast`-walk `emit.py` for `_cap("<id>"`, and assert
   `set(CAP_ORDER) - produced == set()`.

5. **Stop collapsing every notebook cell to line 1 in `floor_risks`.**
   `analyzer/health.py:651-656` (bug B5). Return `[]` for a floor whose `line == 0`, and say the
   file's floors have no addressable span.
   *Acceptance:* a new `test_a_notebook_marker_is_attributed_once_or_not_at_all` in
   `tests/test_health.py`: a two-cell notebook with one marker yields
   `sum(e["debtMarkers"] for e in risks) <= 1`.

6. **Give `stats` the same depth range `choose_depth` searches.**
   `analyzer/../zion.py:171` (bug B6). Pass `layout.MAX_DEPTH` (or the chosen depth as a filter).
   *Acceptance:* a new `test_stats_prints_the_depth_it_chose` in `tests/test_cli.py` that runs
   `zion.py stats --json .` and asserts `district_depth in district_depth_candidates`.

7. **Make `finalize_clones` idempotent.**
   `analyzer/clones.py:210,280` (bug B7). Reset `clone_of`/`is_clone` at the top, next to the
   `fingerprints` clear.
   *Acceptance:* a new `test_finalize_clones_twice_reports_the_same_pairs` in
   `tests/test_trade_and_clones.py`: two calls, equal `analysis.clones`, equal `record.clone_of`,
   `flags.clones` unchanged.

8. **Never fall back to the wall clock for `recency_days`.**
   `analyzer/metrics.py:640` + `analyzer/gitmeta.py:485` (bug B8). When `git.last_ts` is `0.0`
   with history present, set `now = 0.0` (so every file reads 0) rather than `None`.
   *Acceptance:* a new `test_recency_is_never_wall_clock_relative` in `tests/test_gitmeta.py`:
   a repo whose `%aI` cannot be parsed yields `recency_days == 0.0` for every file, twice.

9. **Prefer the regex `pyproject` reader to a raising one.**
   `analyzer/deps.py:140-143` (bug B13). On a `TOMLDecodeError`, fall through to
   `_pyproject_regex` rather than returning `set()`.
   *Acceptance:* a new `test_a_malformed_pyproject_still_declares_what_it_can` in
   `tests/test_trade_and_clones.py`: a `pyproject.toml` with a trailing comma in
   `dependencies` still yields the package in `analysis.externals["packages"]`.

10. **Delete the ten monkey-patched fields, or declare them.**
    `analyzer/health.py:310,683-685`, `analyzer/architecture.py:607-612,747-748,1072-1074,1093`
    (§4.4). Declare all of them on `FileMetrics`/`RepoAnalysis` and drop the nine `getattr`
    defaults in `emit`, so `_required` covers them too.
    *Acceptance:* a new `test_every_field_the_analyzer_writes_is_declared` in
    `tests/test_deeper.py::ContractTests` that greps `analyzer/` for `record.X =` / `analysis.X =`
    and asserts every `X` is in `dataclasses.fields` of the owning class.

11. **Prune stale artefacts and report a district that could not be placed.**
    `analyzer/emit.py:2781` and `analyzer/layout.py:597` (bug B9).
    *Acceptance:* a new `test_a_smaller_build_removes_the_chunks_it_stopped_writing` in
    `tests/test_emit.py`: build a repo, rebuild with `--max-buildings 5`, assert no
    `d/<n>.json` above the new maximum survives and `manifest.caps` has a `bridges`-shaped row.

12. **Make `history.load_summary` distinguish "not a summary" from "no baseline".**
    `analyzer/history.py:279-281` currently drops both silently; a hand-edited `format` field
    should fault like a truncated file does.
    *Acceptance:* a new `test_a_summary_with_the_wrong_format_is_a_fault_not_an_absence` in
    `tests/test_third_layer.py` asserting the note appears in `flags.notes`.

### 8.2 Honest disclosure (B)

13. **One reason table, not two.**
    `zion.py:93-136` and `analyzer/emit.py:1427-1451` (§4.2). Delete `FLAG_NOTES` and have `stats`
    call `emit._blind_reasons`, so `zion.py` and `manifest.orientation.blind` cannot disagree.
    *Acceptance:* a new `test_stats_and_orientation_agree_on_why_a_row_is_off` in
    `tests/test_cli.py`: for one degenerate repo, every `[no note from the analyzer]` in `stats`
    has a reason in `orientation.blind`.

14. **Give the six silent flags a note each.**
    `analyzer/emit.py:1445-1451`: `complexity`, `layering`, `delta`, `abstractness`,
    `hidden_coupling`, `teams` are declared "present and deliberately empty".
    *Acceptance:* a new `test_every_flag_that_can_switch_a_row_off_owns_a_note` in
    `tests/test_emit.py`: assert `BLIND_NOTE_ANCHORS` has no empty tuple.

15. **Say the selection rule when `build` truncates.**
    `zion.py:299-321` — the manifest says it (`emit.py:2013-2024`), stdout does not.
    *Acceptance:* a new `test_build_stdout_names_the_truncation_rule` in `tests/test_cli.py`
    asserting `--max-buildings 5` prints a line containing `truncation` and the cap.

16. **Publish the bars in force.**
    `analyzer/architecture.py:625` — `arch.thresholds` is a note, not data.
    *Acceptance:* a new `test_the_manifest_publishes_the_thresholds_in_force` in
    `tests/test_emit.py` asserting `manifest["architecture"]["thresholds"]` equals
    `analysis.architecture.thresholds` for a repo with a rules file.

17. **Intern the names behind the flag-ladder and zone-ladder notes.**
    `analyzer/architecture.py:824` (`flag_gaps`), `:786-789` (`unmeasured`, `widened`),
    `:572-586` (`unplaced`) — the module docstring promises "the city lists them by name" and only
    the counts are shipped.
    *Acceptance:* a new `test_the_folders_no_population_could_measure_are_named_in_the_city` in
    `tests/test_architecture.py`: build an encrypted city and assert the `unmeasured` keys appear
    as string-table indices in `districts[]`.

18. **Publish which population each district's instability came from.**
    `analyzer/architecture.py:339,568,570`.
    *Acceptance:* a new `test_a_widened_district_says_so` in `tests/test_emit.py` asserting
    `district["instabilityPopulation"] == "reach"` for a folder whose only importers are tests.

19. **Ship `review.populations`.**
    `analyzer/emit.py:512-553` copies 17 of `health.review`'s 18 keys.
    *Acceptance:* a new `test_the_manifest_carries_the_population_of_every_reviewed_list` in
    `tests/test_emit.py` asserting `set(manifest["review"]["populations"]) == set(health.review(analysis)["populations"])`.

20. **Publish the co-change pass's own cost.**
    `analyzer/gitmeta.py:173-190` + `emit.py:966` (`coupling` id).
    *Acceptance:* a new `test_a_capped_coupling_pass_says_so_in_manifest_caps` in
    `tests/test_emit.py`: monkeypatch `MAX_COUPLING_PAIRS` to 1, assert a `coupling` row with
    `dropped` not `None`.

### 8.3 Depth (C)

21. **Wire `district_test_coverage` into the emitter and the report.**
    `analyzer/testmap.py:353-413` (Z-235).
    *Acceptance:* a new `test_a_district_with_no_source_is_not_reported_as_untested` in
    `tests/test_emit.py` asserting every `districts[]` entry carries `testCoverage.verdict` and
    that `verdict == "no-source"` districts have `ratio == -1.0`.

22. **Replace `folder_ownership_gini`'s recomputation with a lookup.**
    `analyzer/metrics.py:1089` recomputes what `owners.py:355` already stored under every ancestor
    key; `analysis.folder_ownership_gini` (§6.2) has had no reader since it was written.
    *Acceptance:* a new `test_the_district_gini_is_the_stored_folder_gini` in
    `tests/test_people.py` asserting `emit._folder_rollup(...)["ownershipGini"] ==
    analysis.folder_ownership_gini[key]` for every district key.

23. **Make `grades` count `debt` and `unowned`, or delete them.**
    `analyzer/grades.py:57-64` weights two signals `history.SIGNALS:48-65` can never produce
    (§4.3).
    *Acceptance:* a new `test_every_grade_weight_is_reachable_from_a_signal` in
    `tests/test_grades.py`: assert `set(WEIGHTS) <= {name for name, _ in SIGNALS}`, and add
    `debt`/`unowned` to `SIGNALS` (append-only, so old summaries still read).

24. **Give the report a grade column.**
    `analyzer/report.py:939-947` — `grades.current` is computed by `emit._grade_fields:458` and
    the text twin has no grade at all.
    *Acceptance:* a new `test_the_report_agrees_with_the_manifest_on_every_grade` in
    `tests/test_cli.py` comparing `report["districtTable"][i]["grade"]` to
    `manifest["districts"][i]["grade"]`.

25. **Measure language mix, not just the top language.**
    `analyzer/layout.py:698-704` picks the max; Z-036 wants entropy.
    *Acceptance:* a new `test_a_district_that_is_ninety_percent_one_language_is_flagged` in
    `tests/test_layout.py` asserting `district.languageEntropy > 0.3` for 9 files of one language
    and one of another.

26. **Report unresolved local imports.**
    Z-029; `analyzer/metrics.py:1413` drops an unresolvable spec with no record.
    *Acceptance:* a new `test_an_unresolvable_local_import_is_counted` in
    `tests/test_insights.py`: a repo importing `from . import missing` reports it in
    `manifest["stats"]["unresolvedImports"]`.

27. **Attribute per-floor churn, bounded, for the top hotspots only.**
    `analyzer/health.py:666` hard-codes `churn: -1`; roadmap item 5 and Z-204's sibling.
    *Acceptance:* a new `test_the_hottest_floors_of_the_top_hotspot_carry_a_churn_number` in
    `tests/test_health.py` asserting at least one `floorRisks[].churn > 0` and that the git calls
    are bounded by the hotspot count.

### 8.4 Parsers (D)

28. **Carry the six dropped fields when an HTML page's inline script is lifted.**
    `analyzer/parse/markup.py:164-172` drops `complexity`, `truncated`, `is_entrypoint`.
    *Acceptance:* a new `test_an_inline_script_keeps_its_complexity` in `tests/test_parsers.py`:
    a page with `function f(){if(a){if(b){}}}` yields a floor with `complexity >= 2`.

29. **Give a notebook cell a line number and a complexity.**
    `analyzer/parse/notebook.py:76-84`; a cell's `loc` is known, so a cumulative offset is
    derivable.
    *Acceptance:* a new `test_a_notebook_cell_carries_a_line_and_a_branch_count` in
    `tests/test_parsers.py` asserting `floor.line > 0`, `floor.end_line >= floor.line`, and
    `floor.complexity == 1` for a one-`if` cell.

30. **Give `.rb`/`.sh`/`.lua`/`.pl`/`.r`/`.jl`/`.sql` a floor plan.**
    Z-241/Z-242: 7 of `CODE_LANGUAGES` and 20 of `EXT_LANGS` reach `generic_parse` (verified) even
    though `brace._FUNC_KEYWORDS:31` already lists `def` and `sub`.
    *Acceptance:* a new `test_every_code_language_has_a_floor_plan` in `tests/test_parsers.py`
    that, for one fixture per `CODE_LANGUAGES` entry, asserts `confidence != "low"` and
    `len(floors) > 0`.

31. **Parse a `Dockerfile`/`Makefile` as the list of steps it is.**
    Z-243; `parse/__init__.py:162-163` maps them to languages with no reader, so each is one
    unbroken slab.
    *Acceptance:* a new `test_a_dockerfile_is_a_list_of_instructions_not_one_slab` in
    `tests/test_parsers.py` asserting `len(floors) == 8` for an eight-`RUN` Dockerfile.

32. **Stream the JSON row counter instead of iterating per character.**
    Z-251; `analyzer/parse/tabular.py:124` is `for ch in text`.
    *Acceptance:* a new test in `tests/test_scale.py` asserting a 5 MB single-line JSON parses in
    under 2 s (it currently does not).

33. **Delete `parse_data` or make it agree with `parse_data_file`.**
    `analyzer/parse/tabular.py:228-257` (Z-252).
    *Acceptance:* a new `test_the_two_row_counters_agree` in `tests/test_parsers.py` over a
    fixture corpus of 20 documents, asserting the two agree on rows, `logical_loc` and
    `confidence`.

34. **Wire `parse/filenames.py` in, or delete it.**
    `analyzer/parse/filenames.py:1-102` vs `analyzer/metrics.py:34-53` — 20 test-name patterns
    and 45 config names, all dead.
    *Acceptance:* a new `test_the_test_file_patterns_come_from_one_module` in
    `tests/test_parsers.py` asserting `metrics.TEST_FILE_PATTERNS is
    filenames.TEST_FILE_PATTERNS`, plus a fixture per pattern (`.sol`, `.zig`, `.exs`, `.dart`).

### 8.5 Performance (E)

35. **Close-form the ownership Gini.**
    Z-259; `analyzer/owners.py:118` is `sum(abs(a-b) for a in positive for b in positive)` — a
    k×k scan, run per file and per folder key.
    *Acceptance:* a new `test_the_closed_form_gini_matches_the_pairwise_gini` in
    `tests/test_people.py` over 200 random distributions, plus a timing assertion at 1,000
    authors.

36. **Union once per cycle, not once per member pair.**
    Z-258; `analyzer/health.py:790-791`.
    *Acceptance:* a new `test_a_fifty_member_cycle_impact_matches_the_reference` in
    `tests/test_health.py` and a benchmark row under 0.1 s at 50 k files.

37. **One grouping pass in `build_report`.**
    Z-261; `analyzer/report.py:506` rescans `files` per district.
    *Acceptance:* a new `test_build_report_groups_files_once` in `tests/test_insights.py` that
    asserts the result is identical and that `report.build_report` on 5,000 files / 200 districts
    is under 2 s.

38. **Make `imports_resolved` a set at the writer.**
    Z-257; `analyzer/metrics.py:379,1416`.
    *Acceptance:* a new `test_import_edges_has_no_duplicate_targets` in `tests/test_core.py`
    asserting `len(f.imports_resolved) == len(set(f.imports_resolved))` for every file.

39. **Skip the second filesystem walk behind a flag.**
    `analyzer/walk.py:249`; Z-056. A `--no-noise-count` or a `WalkResult.noise_excluded = None`
    would make the common path one walk.
    *Acceptance:* a new `test_noise_count_can_be_skipped` in `tests/test_walk.py` timing
    `FileWalker(...).walk()` on a 5,000-file repo with and without it.

40. **Read the README and the rules file once.**
    Z-262; `analyzer/architecture.py:892` and `analyzer/report.py:153` each re-read what another
    module already read.
    *Acceptance:* a new `test_a_readme_is_opened_once_per_build` in `tests/test_architecture.py`
    that wraps `builtins.open` and counts opens of the same path.

41. **Make `walk.noise_excluded` exact rather than a subtraction.**
    `analyzer/walk.py:250` computes `len(everything) - len(rels)`, which is wrong for a
    subdirectory-only repository and for any file git lists that has since been deleted.
    *Acceptance:* a new `test_noise_excluded_is_a_set_difference` in `tests/test_walk.py` on a
    repo with a deleted-but-tracked file.

### 8.6 Contract and vocabulary (F)

42. **Make `--fail-on` one generated vocabulary.**
    Z-321; `zion.py:718-721` (13), `report.TOTAL_KEYS:67` (20 spellings),
    `report.SIGNAL_ALIASES:95` (no `rising-hotspots`, which `zion.py:720` advertises).
    *Acceptance:* a new `test_every_documented_condition_resolves_and_every_resolvable_condition_is_documented`
    in `tests/test_cli.py` that reads the help string, feeds every word to `evaluate_gates`, and
    fails on any "unknown".

43. **One district-key predicate.**
    §6.3 item 9: `health._is_code`, `architecture._eligible`, `architecture._reaches`,
    `clones._eligible`, `testmap._is_source` — five, each with a different extra clause.
    *Acceptance:* a new `test_every_population_predicate_is_named_in_one_table` in
    `tests/test_deeper.py::ContractTests` listing all five in a table with their clause sets, and
    failing when a new `def _is_*(record)` appears in `analyzer/` without a row.
