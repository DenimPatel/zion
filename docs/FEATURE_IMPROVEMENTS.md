# Zion — feature depth roadmap

**Date:** 2026-09-28 · **Baseline:** `python3 -m unittest discover -s tests -p 'test_*.py'` = 152 tests, OK, ~37 s · **Authoritative for:** every proposed change to this repository, from here on.

## Purpose

This file is the single backlog for taking Zion forward. It supersedes `docs/VISUALIZATION_ROADMAP.md` as the list of things to build (that document remains the archive of what was shipped and why). Every item is numbered `Z-NNN`, carries the question it makes answerable, the city form or surface it produces, the exact files and lines it touches, the emit-contract change it requires (or the fact that it requires none), a size, and the invariant at risk. An item with no verifiable `file:line` in its **Where** line is not finished; an item with no real `Z` from repository data belongs in §7, not in a track.

## Thesis

A repository is a directory tree and a git log. Every question that matters — which folders have no README, which files are huge and undocumented, who owns this part, what a change here will break — is answered today by reading a linear report, and a linear report cannot hold a whole repository in view at once: you cannot see a *shape*. Zion renders the repository as a city because the skyline carries the answers pre-attentively — the tall fragile towers downtown are the files everything depends on, the boarded-up blocks are the code nobody imports, the smoke is where the bugs actually land, the cranes are where the work is happening now. The legend makes the metaphor legible; the honesty rules make it trustworthy. A reader who has never seen the repository should leave knowing its purpose, its riskiest file, its owner, and — critically — what the city *cannot* tell them.

## The design law

> A visualization only belongs here if it completes the sentence "X looks like Y because Z" with a real Z drawn from repository data. Nothing is decoration. Degenerate data must not look broken: a signal whose data is too degenerate is removed from the legend with a human-readable reason, never drawn as a one-entry scale.

Every item below is judged against that sentence. If a proposed form has no real `Z`, it is in §7 with the reason it was declined.

## Status legend

| Status | Meaning |
|---|---|
| `todo` | specified, not started. The default for every item here. |
| `doing` | in flight. Wave assignment in §3 assumes at most one `doing` per single-owner file. |
| `done` | shipped **and** covered by a test or a self-test check. |
| `blocked` | specified but waiting on a named predecessor (`blocked on Z-0NN`). |
| `declined` | rejected; the reason is recorded in §7, not here. |

## How to read an item

**Deepens** is the repository question, phrased as a question a reader would actually type into a colleague. **Analogy** is the city form that answers it, or `HUD-only` / `CLI-only` / `Tests-only`. **Where** is the load-bearing `file:line`, verified against this tree at the date above — if it has moved, the item is stale and must be re-verified before it is picked up. **Contract** names the exact emit-contract surface it touches (§5). **Size** is S (≤ 1 h), M (≤ 1 d), L (> 1 d). **Risk** names the CLAUDE.md invariant at risk, or `none`.

---

## 1. What exists today

Depth: **1** = one number on a surface · **2** = solid geometry or UI · **3** = deep, derived, or contract-enforced.

| # | feature area | depth | what it is today | the one weakness |
|---|---|---|---|---|
| 1 | pipeline (`zion.py` → `analyzer/`) | 3 | walk → gitmeta → metrics(→health, owners, testmap, deps, clones) → layout(→architecture) → history/crypto → emit, with `report.py` as a text twin | no single-pass budget and no stage timings in the manifest, so a slow build cannot be attributed |
| 2 | walk | 2 | one `git ls-files -z` subprocess, `.gitignore` delegated, `--include-noise` → ruins | `noise_excluded` costs a **second full filesystem walk** on every git build (`walk.py:240`) |
| 3 | gitmeta | 3 | one `git log --numstat` pass → authorship, churn, recency, co-change, fix/revert subjects, `author_buckets` | `author_buckets` is collected (`gitmeta.py:338`) and never read by anything |
| 4 | parse | 2 | per-language floor extraction: real Python AST, notebook cells, brace-depth heuristic, markup headings, streamed tabular rows | the brace stripper is O(floors × N) on unbalanced input and blind to regex literals |
| 5 | metrics | 2 | per-file metrics, parse confidence, content weight (`log2(bytes)`, `metrics.py:388`) | two disagreeing debt counters and two independent rank helpers coexist |
| 6 | degeneration rules | 3 | 24 `RepoFlags` + human-readable notes; legend entries removed, not faked | the gate for `flags.defects` is satisfied by a single fix commit |
| 7 | health signals | 3 | bus factor, knowledge risk, hotspots, oversized, orphans, cycles (iterative Tarjan), exact blast radius via SCC + int bitsets, bug-prone, defect-prone, trend, hubs, import depth | `MIN_HISTORY_COMMITS` is applied to the trend flag but not to `is_rising_hotspot` |
| 8 | Ca / Ce / I | 3 | per-folder distinct-file fan-in/out and `I = Ce/(Ca+Ce)` (`architecture.py:333`) | `ca/ce` and `edgesIn/edgesOut` are emitted adjacently and disagree by design with no note |
| 9 | abstractness A and distance D | 3 | A from abstract-type count, `D = |A+I−1|`, zone of pain / uselessness behind three constants | the gates (`architecture.py:82-84`) have no data-derived rationale and no README sentence |
| 10 | main sequence | 3 | `[districtId, A, I, D, zone]` rows, drawn as an A/I scatter and a colour lens | implemented **twice** in the viewer at two different sizes with two different zone arcs |
| 11 | zoning | 1 | `districts[].zone` is only ever `pain` / `uselessness` | there is no role zoning (domain/adapter/ui/infra) and no ground treatment for it |
| 12 | layering rules | 3 | `.zion/rules.json` `layers`+`forbid`, else majority direction of a two-way folder pair | a malformed rules file silently disables layering *and* codes with one note |
| 13 | building codes | 3 | six limits with per-path overrides merged limit-by-limit; tests and vendored exempt | violations are per-file only; a folder's over-budget count is not emitted |
| 14 | hidden coupling | 3 | cross-folder co-change with no import either way, behind three thresholds and two caps | `resolved` is a global language set, so a mostly-unresolvable repo silently loses pairs |
| 15 | coordination cost | 3 | recent authors, cross-folder commit share, top-expert share, `many_cooks` | never compared against the **folder boundary** it is supposed to contradict |
| 16 | grades | 3 | A–F per folder, region and city from named `history.SIGNALS` bits, recomputed at the baseline | never drawn in 3D, and `WEIGHTS` omits `bugprone` and `codes` |
| 17 | owners / CODEOWNERS | 3 | recency-weighted experts (180-day half-life), gitignore-semantics rules, drift = named people who did not write the file | teams are correctly never called drifted, but a team is also never used as ground colour |
| 18 | testmap | 2 | links by resolved import and same-language name stem; `is_braced` per definition | attribution is per *file*; nothing says which *floor* a test covers |
| 19 | deps / harbour | 3 | unresolved imports minus stdlib, bare JS/TS specifiers, declared vs undeclared vs unused | `pyproject.toml` is read through `tomllib`, which 3.9/3.10 do not have |
| 20 | clones | 3 | winnowed k-gram fingerprints, inverted-index pairing, ≥ 50 % of the smaller file | the pair set is bounded only by memory and by `MAX_PARTNERS` on one side only |
| 21 | history / delta | 3 | `summary.json` per build (HMAC-keyed under `--encrypt`), delta vs last build, `--compare REV` via `git archive` | a rejected baseline is silent; `root` is an unsalted path hash even in encrypted builds |
| 22 | census | 2 | last 30 builds' `headTs` + totals, sparklined in the Health tab | held by the viewer and drawn nowhere else — not City Hall, not `report.py` |
| 23 | crypto | 3 | AES-256-GCM + PBKDF2 310k, `ZIONENC1` framing, record id as AAD, hand-written cipher pinned to NIST vectors | `city.json`, `d/*.json` and `index.json` are **unauthenticated** in a locked city |
| 24 | layout — district depth | 3 | deepest in-band count, preferring no single-building district, ties to shallower | regroups every file for every candidate depth |
| 25 | layout — treemap | 3 | binary weight-balanced nested treemap; streets fall out of the cut lines | the split fraction is clamped to `[0.12, 0.88]`, so area is *not* proportional to weight — the legend row says it is |
| 26 | layout — regions | 3 | every splitting folder becomes a raised plinth with `level`/`parent` | `level` is a `plinthTop` contract, so it can never be reused for risk elevation |
| 27 | layout — roads | 3 | four classes by folder-tree distance, widths 14/9/5.5/3, scaling with plan size | a fifth depth silently clamps to alley (`layout.py:774`) with no legend note |
| 28 | layout — City Hall | 3 | plaza reserved before placement, massing emitted so the viewer never re-derives it | a single-district repo is dealt into **one of four** frame bands (`layout.py:455`) |
| 29 | emit contract | 3 | 49 `LEGEND_SPEC` rows, 31 `FLAG_*` bits, 21 `INDEX_COLUMNS`, manifest + chunks + index + string table | bit 31 is unusable in JS (`1 << 31 === -2147483648`), so append-only is exhausted |
| 30 | viewer instancing | 3 | one `InstancedMesh` per archetype per LOD tier; ~18 draw calls at 50 k files | the rebuild is monolithic: any archetype switch re-places the whole city |
| 31 | viewer LOD | 3 | near tier painted 8-archetype massing, far tier a plain box, `refreshResident` rebuilds at 0.6 × radius | `MAX_DETAILED = 6000` is global, so a dense near field demotes with no on-screen cue |
| 32 | viewer facades | 3 | windows per fragment from the building's own parsed floor count; grime, weathering, lit = documented | one `storeyHeight` float per building (`city.js:324`); per-floor bands are not emitted |
| 33 | viewer interiors | 3 | built on enter, destroyed on leave, max 2 cached, source sliced by byte offset | the room is a fixed 34×26×6.4 box whatever the building; the 15th floor vanishes silently |
| 34 | viewer props | 3 | 23 clusters — cranes, beacons, scaffolding, smoke, potholes, braces, stakes, notices, pins | the beacon cap is applied *per tier* (`city.js:974`), so 9 000 beacons are legal |
| 35 | lenses | 3 | 18 lenses in 5 optgroups, banded in `LENS_BANDS`, counted repo-wide vs on screen | `territory`, `downtown` and `heat` have no bands, so their keys hand-write a CSS gradient |
| 36 | selection overlays | 3 | import lines, co-change rings, flood map, hidden-coupling and clone arcs, district arcs — selection only | one `MAX_LINES = 80` is spent across four relation types, so clones are lost silently |
| 37 | inspector | 3 | 9 building sections, 6 district sections, 2 region sections; "explains rather than lists" | `_districtStructure` renders "Main sequence" twice with different wording |
| 38 | tour | 3 | closed spline, dwell = leg time, district highlight, pause/skip/progress | `get stops` rebuilds every stop on each access; captions are pure counts |
| 39 | minimap | 3 | manifest-drawn, lens-tinted, click/drag/zoom, grades, notes, view cone | hard-codes `LINK_COLOURS` at `minimap.js:448` instead of importing them |
| 40 | palette (Ctrl+K) | 2 | fuzzy go-to over every district and every `index.json` row | no floor names, no recency, no grade shown next to a result |
| 41 | notes / views | 3 | localStorage notes with 3D pins and JSON export; URL-hash view links capturing 9 state fields | one-shot copy, no named views; notes are per-file only, never per-folder |
| 42 | Health tab | 3 | 18 shortlist cards + delta, dependency, main-sequence, harbour, census and notes cards | `csv-export` has no word for 6 of 31 flag bits; cards ignore the active filter |
| 43 | filter query language | 3 | 14 token keys, 14 numeric columns, 5 derived words, 31 `is:` bits, `OR`/`|`, quoting, negation | `zone:` and `grade:` are undocumented or absent; `#filter-help` is hand-written HTML |
| 44 | self-test harness | 3 | 139 `check()` sites, `ZION_SELFTEST {json}` in `<pre id="selftest">` and `<title>` | `tour-no-jumps` fails headless on the unmodified tree; expected totals are not asserted |
| 45 | CLI | 2 | `stats`, `build`, `serve`, `report`, `bench generate`; `--fail-on` with 13 conditions | `bench run` is advertised by the parser and does not exist; `stats` prints 4 of 24 flags |
| 46 | docs | 1 | README (957 lines), CLAUDE.md (186), VISUALIZATION_ROADMAP.md (755) | two wrong test counts in one file, two debt forms in one legend, a `cityhall/` module that does not exist |

---

## 2. The backlog

### Track A — Correctness & honesty

Two sources of truth disagree, four caps fire silently, six code paths are dead, and eleven documentation claims contradict the tree. Nothing here adds a feature; everything here stops the tool from asserting something it does not know.

### Z-001 — One debt counter, not two
- **Deepens:** How many debt markers does this file actually carry — and which number am I looking at?
- **Analogy:** The pothole ring shows the raw parser count; the legend chip shows the comment-scoped count; the two have never agreed.
- **Where:** `analyzer/parse/__init__.py:223` `scan_debt` · `analyzer/metrics.py:361` `debt_markers` · `analyzer/metrics.py:614` `record.debt_markers = len(result.debt)` · `analyzer/health.py:281` `flags.debt`
- **Contract:** no contract change.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** `metrics.analyze` line 576 assigns the *raw* `result.debt_markers` while line 241 already assigned the comment-scoped `result.debt`; pick one field, keep the other as an alias, and assert equality in a test.

### Z-002 — One rank helper, not two
- **Deepens:** Is this percentile computed the same way as the other percentile on the same file?
- **Analogy:** Heat crane cut and defect-lamp cut sit next to each other and use different scales for the same word "top decile".
- **Where:** `analyzer/metrics.py:801` `_percentile_ranks` · `analyzer/health.py:118` `_rank`
- **Contract:** no contract change.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** `grades.WEIGHTS` ordering and the self-test's `third-lenses-recolour` band counts both assume today's exact cut.

### Z-003 — Read `pyproject.toml` on 3.9 and 3.10
- **Deepens:** Which of my imports are undeclared, if the project declares them in a `pyproject.toml`?
- **Analogy:** An undeclared import is a crate on the wharf with no manifest; today, on Python 3.9, the manifest reader silently returns nothing.
- **Where:** `analyzer/deps.py:135` `_pyproject` (the `import tomllib` is inside the function at `deps.py:137`)
- **Contract:** no contract change.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** none — a fallback regex reader for `[project] dependencies` only; note in `flags.notes` when the fallback was used.

### Z-004 — Add `bugprone` and `codes` to `grades.WEIGHTS`
- **Deepens:** Which files cost this folder its letter?
- **Analogy:** A smoking building and a building with a broken building-code notice are the two loudest faults in the city and neither costs the district a single point.
- **Where:** `analyzer/grades.py:36` `WEIGHTS` · `analyzer/history.py:45` `SIGNALS`
- **Contract:** `new named signal in history.SIGNALS` (append-only) + `history.SIGNALS` is append-only.
- **Size:** M · **Status:** `done (wave 1)`
- **Risk:** append-only `SIGNALS` — insert, never reorder, or every stored summary re-reads wrongly; a baseline without the new bit must report "not evaluated", never "gained".

### Z-005 — Rank downtown over code files, vendored excluded
- **Deepens:** Which files are genuinely central, and is that centrality real or an artefact of vendored code?
- **Analogy:** The downtown towers are the CBD; today a vendored blob can be the CBD.
- **Where:** `analyzer/metrics.py:831` `_finalize_downtown` · `analyzer/health.py:98` `is_vendored` (two different definitions of vendored exist — `walk.NOISE_DIRS` and this)
- **Contract:** `new index column (append-only)` not needed; a ranking change only.
- **Size:** M · **Status:** `done (wave 1)`
- **Risk:** the `downtown` flag is `FLAG_IS_DOWNTOWN` bit 7 and the self-test's `query-third-layer` counts are asserted against `manifest.review.totals` — change both together.

### Z-006 — Fix the contradictory Tarjan docstrings
- **Deepens:** Is the blast radius exact or approximate?
- **Analogy:** The flood map is the one thing in the city that claims exactness; two docstrings currently claim two different things about it.
- **Where:** `analyzer/health.py:156` `strongly_connected` ("Returns only components with more than one member") vs `analyzer/health.py:476` `_finalize_impact` ("Tarjan finishes a component after everything it")
- **Contract:** no contract change.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** none — documentation only, but it is load-bearing documentation for the `impact` legend row.

### Z-007 — Guard `grades.at_baseline`'s 2-tuple unpack
- **Deepens:** What did this folder's grade look like at the baseline?
- **Analogy:** The ▲/▼ badge on a district label; today it can crash on a summary written by a future field count.
- **Where:** `analyzer/grades.py:161` `at_baseline` → `loc, bits = int(old[0]), int(old[1])`
- **Contract:** no contract change.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** none; add a test with a 3-element `files` entry and a short entry.

### Z-008 — `metrics.analyze` needs a `git is None` guard
- **Deepens:** What does this repository look like with no history at all?
- **Analogy:** A city with no weather, no night, no mayor — it must still be a city.
- **Where:** `analyzer/metrics.py:530` `analyze` → the flag block it inlines (one guard present, the rest of the function assumes `git`); `analyzer/metrics.py:491` `compute_flags` already accepts `git: GitIndex | None`
- **Contract:** no contract change.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** every degeneration flag must come out `False` with a note, not a crash; add a no-git fixture test.

### Z-009 — Make `enable_map` total over `RepoFlags`
- **Deepens:** Which legend entries are live for *this* repository, and which were forgotten?
- **Analogy:** A legend row with a switch that does nothing is a dead light; default-True makes a forgotten row look alive.
- **Where:** `analyzer/emit.py:625` `enable_map` · `analyzer/emit.py:665` `enabled = enable_map.get(entry_id, True)` · `analyzer/metrics.py:393` `RepoFlags`
- **Contract:** `no contract change` (a test is the deliverable).
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** add an explicit `ALWAYS_ON` set for the pure encodings and assert every `RepoFlags` field is named in either `enable_map` or `ALWAYS_ON`.

### Z-010 — Delete the dead layout serializers
- **Deepens:** none directly; this is the trap that makes "my signal didn't appear" bugs invisible.
- **Analogy:** A demolished lot still on the cadastral map.
- **Where:** `analyzer/layout.py:168` `DistrictLayout.to_dict` · `analyzer/layout.py:234` `CityLayout.to_dict` (nothing calls either; `emit.py:608` `build_manifest` builds the manifest by hand)
- **Contract:** no contract change.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** the objects are missing `grade`, `chunk`, `skyline`, `heat`, `isCbd` and all of `_district_extras`, so a contributor adding a field there gets silence.

### Z-011 — Delete the duplicated parser tables and the unused knob
- **Deepens:** none; three copies of one idea.
- **Analogy:** Three survey stakes marking the same plot.
- **Where:** `analyzer/parse/python_ast.py:45` and `analyzer/parse/python_ast.py:190` (both `_ABSTRACT_BASES`) · `analyzer/parse/brace.py:302` `_RE_ABSTRACT_DECL` (it had a second, unused definition near the top of the file) · `analyzer/parse/brace.py:15` (its import line) · `analyzer/metrics.py:164` `archetype_for` (takes `logical_loc`, `floors` and `height` and never reads them) · `analyzer/emit.py:245` `EmitOptions.max_floor_detail` (never read) · `viewer/js/city.js:1892` `setNightFactor` (never called; `setGlow` at `city.js:2038` is the live path) · `analyzer/parse/notebook.py:45` `kernel` (parsed, never surfaced)
- **Contract:** `new flag bit 31 → blocked on Z-082` is *not* needed; removing `max_floor_detail` from `EmitOptions` changes no key. **Wiring `max_floor_detail` up instead of deleting it is Z-107.**
- **Size:** S · **Status:** `todo`
- **Risk:** the abstract-class counts feed `districts[].abstractClasses` and the `abstractness` flag; keep one definition each, in the module that owns the language.

### Z-012 — `bench run`: implement it or stop advertising it
- **Deepens:** Does the tool still scale, and which cap bit?
- **Analogy:** A city gate with no door.
- **Where:** `zion.py:354` `print(f"bench action '{args.action}' is not implemented yet")` · `zion.py:417` `choices=["generate", "run"]`
- **Contract:** no contract change.
- **Size:** M · **Status:** `todo`
- **Risk:** none; it should report which of the silent caps fired (see Z-062).

### Z-013 — Fix the README's three wrong counts
- **Deepens:** none; three numbers a contributor uses to decide whether to trust the suite.
- **Analogy:** A milestone plaque reading the wrong year.
- **Where:** `README.md:792` ("74 tests") · `README.md:938` ("139 stdlib tests") · `README.md:833` and `README.md:855` ("73 checks"; the tree has 139 `check()` sites, CLAUDE.md:33 says "100+")
- **Contract:** `Tests-only`.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** none; derive the counts from the tree in the same PR that changes them, and prefer a generated number over a typed one.

### Z-014 — Delete the `cityhall/` module that does not exist
- **Deepens:** Where does the city report actually live?
- **Analogy:** A directory sign pointing at a demolished building.
- **Where:** `README.md:934` (`js/ main · loader · city · stream · interior · cityhall/tour · cameras`) · `CLAUDE.md:132` (`cityhall/, tour.js, cameras.js … are self-explanatory`) — `CityHall` is a class in `viewer/js/tour.js:13` and `createCityHall` is in `viewer/js/city.js`
- **Contract:** `Tests-only` (documentation).
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** none; the same edit should add the five omitted analyzer modules and `viewer/js/parts/structure.js`, which carries eight legend rows' geometry.

### Z-015 — Document the deliberate `ext.bin` plaintext leak
- **Deepens:** What does a locked city still tell me without the passphrase?
- **Analogy:** The only uncurbstoned ground in a walled city; it is on purpose and must be labelled.
- **Where:** `analyzer/emit.py:1592` `_write(..., "ext.bin", ...)` · `analyzer/emit.py:898` `"extTable": "ext.bin"` · `analyzer/crypto.py:155` `scope` (the three encrypted globs)
- **Contract:** documents an existing contract, no change.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** the rule "everything human-readable is interned" is absolute today; stating the one exception in README and CLAUDE.md is what keeps it an exception rather than an accident.

### Z-016 — Reconcile the self-contradicting roadmap rows
- **Deepens:** which features actually shipped?
- **Analogy:** Two survey stakes for one event, one of them in the wrong decade.
- **Where:** `docs/VISUALIZATION_ROADMAP.md:197` (S14 "a fade-outside-the-region effect is not built") vs `docs/VISUALIZATION_ROADMAP.md:133` ("R focus fade for a selected folder (S14) | **Shipped**") — the self-test's `district-focus-fade` check settles it; plus §"Current state & gaps" G1–G11, which is a pre-implementation snapshot
- **Contract:** `Tests-only`.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** none; archive the stale sections rather than deleting them so the history of the design survives.

### Z-017 — One canonical form for debt markers
- **Deepens:** What is a debt marker, physically, in this city?
- **Analogy:** The same pothole is both a hole in the road and a tag on the facade.
- **Where:** `README.md:79` + `README.md:239` ("potholes ringed in hazard yellow behind the plot") vs `README.md:328` ("hang as **yellow tags** on the facade, one per marker up to five") — both exist: `viewer/js/parts/structure.js:209` `potholeGeometry` and `:257` `debtTagGeometry`
- **Contract:** `new legend id Z → no`; the debt-tags cluster is currently in `viewer/js/city.js:254` `PROP_PREFIXES` with **no** `LEGEND_KEYS` row, i.e. an always-on layer with no switch
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** the design law forbids an unlabelled second form for one signal; pick one canonical form, document the other as off by default with a reason.

### Z-018 — Key the delta correctly in `report --baseline`
- **Deepens:** What changed since this baseline, really?
- **Analogy:** A delta card that says "everything is new" because it looked the new city up in an old city's dictionary.
- **Where:** `zion.py:262` `history.apply_delta(analysis, baseline)` — called with the identity key, so an encrypted summary matches nothing
- **Contract:** no contract change; `summary.keying` is already emitted.
- **Size:** S · **Status:** `todo`
- **Risk:** require `baseline["keying"] == expected` and emit a gate error rather than an all-green result.

### Z-019 — Rename or disambiguate the `depth` column
- **Deepens:** `depth>5` — five levels of what?
- **Analogy:** Two different survey units sharing one ruler; `meta.districtDepth` is folder depth, the index column is import depth.
- **Where:** `analyzer/emit.py:1002` `INDEX_COLUMNS` (`"depth"` last) · `analyzer/emit.py:1280` `record.import_depth` · `analyzer/layout.py:511` `build_layout` (folder depth) · `viewer/js/facets.js:60` `NUMERIC` (`depth`)
- **Contract:** `new index column (append-only)` — add `idepth`; keep `depth` as a frozen alias for one major version.
- **Size:** M · **Status:** `todo`
- **Risk:** `tests/test_third_layer.py` and `tests/test_deeper.py` pin `columns[-5:]` and `columns[-4:]` suffixes, so an append breaks both until they are edited.

### Z-020 — Merge the duplicated `main_sequence` / `abstractness` legend rows
- **Deepens:** Why are there two switches for one idea?
- **Analogy:** Two nameplates on the same door; toggling one changes nothing.
- **Where:** `analyzer/emit.py` `LEGEND_SPEC` rows 35 (`main_sequence`) and 45 (`abstractness`) · `viewer/js/main.js:173` `LEGEND_KEYS` (both `kind: null`)
- **Contract:** `no contract change` (removing a legend id is a breaking manifest change — see Z-049).
- **Size:** S · **Status:** `todo`
- **Risk:** `keys-covers-legend` asserts one guide row per `manifest.legend` entry; merge on the analyzer side and let the viewer fall back.

### Z-021 — Make `_top_decile_churn`'s fallback explicit
- **Deepens:** Are the cranes ranked by decay-weighted change, or by lifetime churn?
- **Analogy:** The same cranes mean two different things in two builds of the same repo.
- **Where:** `analyzer/emit.py:1017` `_top_decile_churn` (falls back to lifetime churn when no file has heat)
- **Contract:** no contract change; a `flags.notes` line instead.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** the `churn` legend row's description text must say which ranking is in force; `FLAG_TOP_CHURN` (bit 5) is unchanged.

### Z-022 — Say that district area is proportional *approximately*
- **Deepens:** Is a district twice as big because it has twice the content?
- **Analogy:** The legend promises a scale; the treemap clamps it to 12–88 %.
- **Where:** `analyzer/layout.py:330` `_treemap` (clamped split fraction) · `analyzer/layout.py:455` `_spread_over_bands` (approximate room) · `analyzer/emit.py` `LEGEND_SPEC` row 5 `district_area`
- **Contract:** `LEGEND_SPEC.description` text change only.
- **Size:** S · **Status:** `todo`
- **Risk:** the design law — a legend row that overstates its encoding is decoration by another name; add a test that asserts realised area / weight stays within the clamp bounds.

### Z-023 — Deal a single-district repo across the whole frame
- **Deepens:** What does a repo with one district look like?
- **Analogy:** One building on one quarter of the plan, three quarters of tarmac.
- **Where:** `analyzer/layout.py:455` `_spread_over_bands` ← `_frame_around` at `layout.py:400`, fed from the `top.leaf` shortcut in `build_layout`
- **Contract:** no contract change (geometry only, and identical for every repo with > 1 district).
- **Size:** S · **Status:** `todo`
- **Risk:** `tests/test_layout.py` asserts the 4-band frame survives for plans 60 m → 3200 m; keep that, add a single-district case.

### Z-024 — `zion.py stats` prints 4 of 24 flags
- **Deepens:** Which layers are live for this repository?
- **Analogy:** The site office board with 4 of 24 lamps working and no labels.
- **Where:** `zion.py:151` `print(f"  legend enabled     authorship={...} churn={...} weathering={...} skybridges={...}")` — stale by twenty signals, and it is the first thing a new contributor reads
- **Contract:** no contract change; `RepoFlags.to_dict()` already emits all 24.
- **Size:** S · **Status:** `todo`
- **Risk:** `skybridges` is a legend row that was deliberately removed; print the row ids, not four legacy names.

**Track A notes.** Track A is the track that makes the other tracks trustworthy; nothing in B–I should start before Z-001, Z-008 and Z-009 land, because they are the two sources of disagreement everything else reads. Ordering inside the track: the cheap truth items first (Z-006, Z-007, Z-010, Z-011, Z-021, Z-022 — all S, no contract, no risk), then the ones with a data-shape consequence (Z-001, Z-002, Z-004, Z-005, Z-019 — each needs a test and touches `review.totals` or the index suffix), then the honesty items (Z-018, Z-024) and the documentation sweep (Z-013–Z-017), which is one afternoon of reading the README against the tree. A single agent can ship Z-006 + Z-007 + Z-010 + Z-011 + Z-021 in one sitting: five deletions and doc edits, no emit change, no viewer change, and the suite still green.

### Track B — New analysis signals

Numbers the analyzer already has enough of to compute but does not, or computes and never ranks. Every item here must add a degeneration rule in the same PR — a signal with no gate is the failure mode this track exists to avoid.

### Z-025 — Revert ratio
- **Deepens:** Which files get written and then taken back?
- **Analogy:** A building whose scaffolding was struck and rebuilt; the churn crane shows change, this shows *wasted* change.
- **Where:** `analyzer/gitmeta.py:67` `is_revert` → `analyzer/health.py:328` `_finalize_defects` (fix ratio is computed; revert ratio is not) · `analyzer/grades.py:36` `WEIGHTS`
- **Contract:** `new named signal in history.SIGNALS` + `new index column (append-only)` `revert` + `LEGEND_SPEC` row.
- **Size:** M · **Status:** `done (wave 1)`
- **Risk:** `FLAG_*` exhaustion — if it also needs a bit, it is blocked on Z-082; a *column* needs no bit.

### Z-026 — Ownership entropy (Gini / Shannon)
- **Deepens:** Is this folder's authorship concentrated or spread — and is "spread" a healthy plural or nine people each editing one line?
- **Analogy:** `many_cooks` is a binary flag; entropy is the dial under it.
- **Where:** `analyzer/architecture.py:466` the coordination-cost pass (`recent_authors`, `cross_share`, `top_share`, `many_cooks`) · `analyzer/owners.py:189` `finalize_owners` (author shares already computed)
- **Contract:** `new index column (append-only)` `ownEntropy` + `LEGEND_SPEC` row (group People).
- **Size:** M · **Status:** `done (wave 1)`
- **Risk:** the `teams` legend row is gated on `flags.teams`; the new row rides the same gate, and must be removed with a reason on a single-author repository.

### Z-027 — Zombie code
- **Deepens:** Which files are old, reach nothing, are untested, and are not entry points?
- **Analogy:** A demolished lot with the foundations still standing and a fence around it.
- **Where:** `analyzer/health.py:221` `finalize_health` (orphan candidates) + `analyzer/testmap.py:139` `finalize_tests` + `analyzer/metrics.py` `age`
- **Contract:** `new legend id zombie (group Health) + LEGEND_KEYS row + enable_map → flags.imports and flags.tests`.
- **Size:** M · **Status:** `done (wave 1)`
- **Risk:** a four-way conjunction degenerates hard — on a repo with no tests the whole layer must disappear with a reason, not shrink to a one-entry scale.

### Z-028 — Pass-through modules
- **Deepens:** Which files only re-export, and which folder is really a corridor?
- **Analogy:** A covered walkway between two buildings with no rooms of its own.
- **Where:** `analyzer/health.py:369` `_finalize_depth` (import edges) · `analyzer/architecture.py:333` (Ca/Ce per folder)
- **Contract:** `new legend id corridor (group Structure) + LEGEND_KEYS row + enable_map → flags.imports`.
- **Size:** M · **Status:** `todo`
- **Risk:** the design law — a corridor drawn as a corridor needs a real `Z` (zero own definitions, high fan-in *and* fan-out), not "a file that imports things".

### Z-029 — Unresolvable local imports
- **Deepens:** Which of my local imports do not resolve, and are they typos or dynamic imports?
- **Analogy:** A service road that goes nowhere; invisible today because the edge simply does not exist.
- **Where:** `analyzer/health.py:294` (`edges[record.rel] = targets`) · `analyzer/deps.py:389` `finalize_deps` (imports that failed to resolve today become package names)
- **Contract:** `new legend id dangling (group Structure) + LEGEND_KEYS row + enable_map → flags.imports`.
- **Size:** M · **Status:** `todo`
- **Risk:** `deps.py` deliberately treats an unresolved relative import as a possible external package; the new signal must exclude any name that became a package before claiming a typo.

### Z-030 — Cognitive complexity per file, not just per function
- **Deepens:** How hard is this file to hold in your head, independent of its length?
- **Analogy:** Cross-bracing wraps one braced *function*; today a 20-file directory of small braced functions shows one brace per building, not per file.
- **Where:** `analyzer/metrics.py` `max_complexity` / `brace_complexity` · `analyzer/testmap.py:139` `finalize_tests` (`is_braced` is already per-definition by design) · `analyzer/emit.py:1002` `INDEX_COLUMNS` (`cx` is the max, not the sum)
- **Contract:** `new index column (append-only)` `cxtotal`.
- **Size:** M · **Status:** `todo`
- **Risk:** `testmap.is_braced`'s docstring in CLAUDE.md:92 says class totals are sums, not one definition — do not blur the two.

### Z-031 — Coupling strength and lift per partner
- **Deepens:** Which of the files that always change with this one do so *more* than chance would predict?
- **Analogy:** Co-change rings graded "always changes with" against "once did" — today every ring is the same ring.
- **Where:** `analyzer/gitmeta.py:279` `index.coupling` (raw counts) → `analyzer/architecture.py:398` (hidden coupling uses the same counts)
- **Contract:** `new index column (append-only)` `lift` + the existing `bridges.json` third element carries the count.
- **Size:** M · **Status:** `todo`
- **Risk:** lift needs a denominator; on a repository where every commit is bulk, the denominator is invalid — gate it on the existing bulk-commit rule.

### Z-032 — Churn slope over the activity series
- **Deepens:** Is this file's change rate rising, flat, or falling — over months, not quarters?
- **Analogy:** The crane shows how much work; this shows whether the work is accelerating.
- **Where:** `analyzer/health.py:374` `_finalize_trend` (quarter-over-quarter) over `analyzer/gitmeta.py:321` `_finalize_activity`
- **Contract:** `new index column (append-only)` `slope`.
- **Size:** M · **Status:** `todo`
- **Risk:** `MIN_HISTORY_COMMITS = 10` (`health.py:70`) currently gates the trend *flag*; the slope needs its own minimum window or it is noise on a three-month repo.

### Z-033 — Conway check: author clusters vs folder boundaries
- **Deepens:** Do the folders line up with how the work is actually divided?
- **Analogy:** Ward lines that cut through the middle of a neighbourhood that never talks to itself.
- **Where:** `analyzer/architecture.py:466` (coordination cost, never compared to the boundary) · `analyzer/gitmeta.py:338` `author_buckets` — **already collected, never read**
- **Contract:** `districts[].conway` (the share of a folder's commits whose dominant author also dominates no other folder) + `LEGEND_SPEC` row (group People).
- **Size:** L · **Status:** `todo`
- **Risk:** `RECENT_MONTHS = 3` is measured backwards from the repo head in `author_buckets`, not in calendar months; state that in the legend description or the number lies on any repo with a quiet tail.

### Z-034 — Secret / credential scan
- **Deepens:** Is there a committed credential in this repository?
- **Analogy:** An unbarricaded strongroom; today the city has no concept of one at all.
- **Where:** new pass beside `analyzer/clones.py`; matcher text through `analyzer/emit.py:212` `StringTable` so the marker never leaks in a locked city
- **Contract:** `new legend id secrets (group Health) + LEGEND_KEYS row + enable_map → new RepoFlags field`.
- **Size:** M · **Status:** `todo`
- **Risk:** the highest-risk item in the document. Findings must be file + line + *marker category* only — never the matched text, never the value — and the pattern set must ship as a small allowlisted list with a documented false-positive rate.

### Z-035 — Config / lockfile / manifest classification, in the analyzer
- **Deepens:** Which files are configuration, which pin versions, and which declare what the repo depends on?
- **Analogy:** Today only "special" filenames become chips, from a hand-kept set in the viewer; the city itself does not know.
- **Where:** `viewer/js/facets.js:280` `SPECIAL_NAMES` (10 hand-kept names) · `analyzer/metrics.py:48` (the analyser's own filename table)
- **Contract:** `new index column (append-only)` `kind` — and it is what makes Z-086's civic-infrastructure form reachable.
- **Size:** M · **Status:** `partial — `analyzer/parse/filenames.py` wired into `metrics.py` (#40: `TEST_FILE_PATTERNS`/`CONFIG_NAMES`/`TEST_DIR_SEGMENTS` single-homed there, widened to 22 patterns / 44 names); the `kind` column and Z-086's civic form remain `todo``
- **Risk:** adding a *column* is safe; adding a `FLAG_IS_CONFIG` bit is `blocked on Z-082`.

### Z-036 — Language-mix entropy per district
- **Deepens:** Is this folder one language, or three languages and a hope?
- **Analogy:** A district where every building is a different material.
- **Where:** `analyzer/layout.py:831` `_district_health` (district aggregation point) · `analyzer/emit.py:459` `_district_extras`
- **Contract:** `districts[].langEntropy` + `LEGEND_SPEC` row (group Ground).
- **Size:** S · **Status:** `todo`
- **Risk:** remove the row with a reason when a district has < 2 languages — a one-language repo is not a finding.

### Z-037 — A repo-level parse-confidence statement
- **Deepens:** How much of what I am looking at was actually understood?
- **Analogy:** A survey with a confidence legend; the city has per-file `conf` but never states its own reliability.
- **Where:** `analyzer/emit.py` `stats.notes` (already carries degeneration prose) · `analyzer/metrics.py` parse confidence per file
- **Contract:** `stats` gains one field + one note; no new legend row needed (it is prose, and prose is not a layer).
- **Size:** S · **Status:** `todo`
- **Risk:** the design law's honest-degeneration half; must name the fraction of buildings on the brace heuristic, not just "some".

### Z-038 — Per-floor test attribution
- **Deepens:** Which *function* has a test, not just which file?
- **Analogy:** One building with a fire brigade, and twenty identical neighbours with none — the file-level link cannot tell them apart.
- **Where:** `analyzer/testmap.py:105` (the link is `test.rel` ↔ `source.rel` by import and by stem) · `analyzer/parse/python_ast.py` floor names
- **Contract:** `f/<id>.json` floor payload gains `testedBy` (a count, not an id list, to keep the file small).
- **Size:** L · **Status:** `done (wave 1)`
- **Risk:** stem matching is already a heuristic and the docs say so; this must not upgrade the *file*-level number's confidence, only add a floor-level hint.

### Z-039 — `from x import y` dual-candidate resolution
- **Deepens:** Is this import resolved to the module or to the name inside it?
- **Analogy:** Two doors to the same room; today the city picks one silently.
- **Where:** `analyzer/parse/python_ast.py` (relative-import resolution) · `analyzer/health.py:187` `finalize_health` (edge construction)
- **Contract:** no contract change (edges only).
- **Size:** M · **Status:** `partial — the parser emits the alternate specifier (`parse/__init__.py:67`, `python_ast.py:251`); no resolver reads it yet`
- **Risk:** `tests/test_parsers.py` asserts exact resolved-import sets on the committed fixture; a resolution change is a fixture-visible change and must update those literals deliberately.

### Z-040 — Regex-literal awareness in the brace stripper
- **Deepens:** How much of this JavaScript is code, and how much is a giant string?
- **Analogy:** A warehouse whose braces are painted on.
- **Where:** `analyzer/parse/brace.py:119` `_strip` (strings and comments masked; regex literals are not, so a `/}/` closes every brace scope)
- **Contract:** no contract change — it changes parsed floors, which changes geometry.
- **Size:** M · **Status:** `done (wave 1)`
- **Risk:** **byte-identical geometry between plain and encrypted builds** is unaffected, but floor counts change, so `test_parsers.py` and the golden fixture need re-derivation; the parser is already marked `confidence: "medium"`.

### Z-041 — Per-file export surface
- **Deepens:** What does this module actually offer the rest of the repository?
- **Analogy:** A building's street frontage: which doors face out and which are service entrances.
- **Where:** `analyzer/parse/python_ast.py` (`__all__` detection) · `analyzer/parse/brace.py` (`export` statements)
- **Contract:** `new index column (append-only)` `exports` (a count) + a per-file list of exported names in the chunk.
- **Size:** M · **Status:** `todo`
- **Risk:** the chunk is the streaming unit, so growth is paid by every district fetch; cap the list and say "+N more".

### Z-042 — Grade honesty: worst file and flag density
- **Deepens:** *Which* file cost this folder its letter, and how many flags per line is too many?
- **Analogy:** The letter on the district gateboard says F; today nothing on the gate says why beyond a points table.
- **Where:** `analyzer/grades.py:94` `grade` → `analyzer/emit.py:310` `_grade_fields`
- **Contract:** `districts[].worstFile` (id) + `districts[].flagDensity` + two fields on `_grade_fields`.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** `worstFile` must be emitted as a **building id**, never a path (CLAUDE.md:174).

### Z-043 — Flag-density cap in the grade
- **Deepens:** Is a file with six flags worse than two files with three each?
- **Analogy:** One condemned building versus a street of them.
- **Where:** `analyzer/grades.py:36` `WEIGHTS` + `FILE_CAP` at `grades.py:64` (one file is already capped at 1.0, so six flags cannot out-score three files three times over)
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `todo`
- **Risk:** the cap is a deliberate design decision documented in the module docstring; changing it changes every letter in the golden fixture.

### Z-044 — Doc-distance: the nearest document that *does* exist
- **Deepens:** This folder has no README — where is the nearest thing that explains anything?
- **Analogy:** A block with no town hall, measured in blocks from the one that has one.
- **Where:** `analyzer/layout.py:603` (README discovery per district) · `analyzer/emit.py` `districts[].hasReadme`
- **Contract:** `districts[].nearestDoc` (id or -1) + `districts[].docDistance`.
- **Size:** S · **Status:** `todo`
- **Risk:** if the answer is "there is no document anywhere", the signal must vanish with a reason — not read as distance ∞.

**Track B notes.** Track B is the "the number exists but nothing says it" track, and its ordering constraint is real: Z-035 (config classification) gates Z-086 (civic infrastructure forms) and Z-096 (the wharf's manifest-side placement); Z-031 gates Z-118 (graded co-change rings) and Z-122 (graded clone links); Z-042/Z-043 are the cheap ones that make Track F's grade spines meaningful. Z-034 (secrets) is deliberately last despite being the highest user value — it is the only item here that can leak, and it needs Z-001's single debt/secret text path and the string table to be right first. A single agent can ship Z-036 + Z-042 + Z-044 in one sitting: all three add a district field, one legend row, one note, no flag bits, no index columns.

### Track C — Analyzer performance & robustness

The pipeline is correct and has no scale ceiling in the code, but it has several hot loops that are quadratic in the wrong place, several silent caps, and three security-shaped gaps. None of these add a feature; all of them change what the tool can honestly promise.

### Z-045 — Bound the brace parser's unbalanced-input cost
- **Deepens:** Why does this one file take so long to analyse?
- **Analogy:** A building whose scaffolding never comes down; one unbalanced brace makes the whole parse walk every candidate repeatedly.
- **Where:** `analyzer/parse/brace.py:383` (inside `block_end`, defined at `brace.py:375`) — the extent scan runs per candidate up to `FLOOR_SPAN_CAP` (2000) lines, and `_complexity_of_lines` at `brace.py:291` re-slices the masked lines for each floor, so a file that never closes its braces is O(candidates × span)
- **Contract:** no contract change.
- **Size:** M · **Status:** `done (wave 1)`
- **Risk:** changing the scan changes parsed floors on pathological input only; assert on a synthetic unbalanced fixture, not on the golden repo.

### Z-046 — Fix `markup.parse_html`'s quadratic newline counting
- **Deepens:** Why is this one enormous HTML file slow?
- **Analogy:** A boulevard measured with a tape that restarts at every kerb.
- **Where:** `analyzer/parse/markup.py:147` `script_lines += body.count("\n") + 1` inside the `<script>` loop — the heading path already uses `_line_starts` + bisect (`markup.py:98`), so the remaining quadratic is the per-body recount
- **Contract:** no contract change.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** one `bisect` over precomputed newline offsets; line numbers must stay byte-identical (`tests/test_parsers.py` asserts them).

### Z-047 — Bound the clone pair set
- **Deepens:** How much of this repository is copy-paste, and is the answer truncated?
- **Analogy:** A wall of identical stamps, and no plaque saying the wall stops here.
- **Where:** `analyzer/clones.py:207` `finalize_clones` — the inverted index is bounded only by memory; only the per-file partner list is capped (`clones.py:38` `MAX_PARTNERS = 8`)
- **Contract:** no contract change; a `flags.notes` line when the cap fires.
- **Size:** M · **Status:** `done (wave 1)`
- **Risk:** `test_deeper` asserts clone twins appear on a small fixture; a cap must not change that result.

### Z-048 — Replace list membership with a set in the import-edge loop
- **Deepens:** none directly; a linear scan inside a quadratic loop.
- **Analogy:** Checking a city's buildings one at a time to find one address.
- **Where:** `analyzer/health.py:292` (`targets = {t for t in record.imports_resolved …}`, where `imports_resolved` is a `list` at `analyzer/metrics.py:314`)
- **Contract:** no contract change.
- **Size:** S · **Status:** `todo`
- **Risk:** none; keep the emitted edge order byte-identical, since `imports.json` is byte-compared under `--encrypt`.

### Z-049 — Make CODEOWNERS resolution O(files + rules)
- **Deepens:** Who owns this file, on a repository with a 600-rule CODEOWNERS?
- **Analogy:** Six hundred boundary stones checked one by one against every plot.
- **Where:** `analyzer/owners.py:130` `parse_codeowners` → `analyzer/owners.py:145` `owners_for` (last match wins, called per file)
- **Contract:** no contract change.
- **Size:** M · **Status:** `todo`
- **Risk:** gitignore semantics (negation, anchoring, `**`) and "last match wins" are load-bearing and asserted in `tests/test_insights.py`; an index must preserve both exactly.

### Z-050 — Bound blast-radius bitset residency
- **Deepens:** What is the memory cost of an exact blast radius on a 50 k-file repository?
- **Analogy:** A flood map that needs the whole reservoir held in memory to draw one contour.
- **Where:** `analyzer/health.py:476` `_finalize_impact` — one int bitset per SCC, released only after every component that needs it is done
- **Contract:** no contract change.
- **Size:** L · **Status:** `todo`
- **Risk:** `impact` is an exactness claim; any spilling scheme must be provably identical, and `tests/test_insights.py` byte-compares `imports.json` under `--encrypt`.

### Z-051 — Stop `parse_file` reading data files twice
- **Deepens:** none directly; a multi-gigabyte asset is opened twice.
- **Analogy:** Counting the rows of a ledger, then reading the ledger again to be sure.
- **Where:** `analyzer/parse/__init__.py:318` `parse_file` — `parse_data_file` (`analyzer/parse/tabular.py:197`) streams it, then `count_physical_lines` (`analyzer/parse/__init__.py:353`) streams it again
- **Contract:** no contract change.
- **Size:** M · **Status:** `done (wave 1)`
- **Risk:** the "a multi-gigabyte data asset must cost constant memory" comment at `parse_file` is a documented promise; the fix must preserve it.

### Z-052 — Decode the numstat stream incrementally as UTF-8
- **Deepens:** none directly; a latin-1 author name in one commit breaks the whole pass.
- **Analogy:** One mis-encoded letter in a 50 000-line manifest and the clerk retypes the file.
- **Where:** `analyzer/gitmeta.py` the `--numstat` parse loop (one `str` decode of the entire log) · `analyzer/walk.py:179` (the walk already decodes with `errors="surrogateescape"`; the log does not)
- **Contract:** no contract change.
- **Size:** M · **Status:** `todo`
- **Risk:** author names go through the string table; a decode change can alter `_normalize_path` output and therefore every building id.

### Z-053 — Stop allocating a `Package` per import in `deps.py`
- **Deepens:** none directly; `Package` is constructed then immediately discarded per import statement.
- **Analogy:** Minting a full deed to record one word on it.
- **Where:** `analyzer/deps.py:389` `finalize_deps` — a `Package(name=…, ecosystem=…)` per import statement
- **Contract:** no contract change.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** none; `setdefault` evaluates its argument eagerly — build the value only on miss.

### Z-054 — Hoist `grades.signals_of`'s per-file re-import
- **Deepens:** none directly; a module import per file in a hot loop.
- **Analogy:** Re-reading the same ordinance for every house on the street.
- **Where:** `analyzer/grades.py:144` `signals_of` · `analyzer/history.py:45` `SIGNALS` (the import of the names happens per call)
- **Contract:** no contract change.
- **Size:** S · **Status:** `todo`
- **Risk:** none; must not change the *order* of `SIGNALS` iteration, which is the append-only bit order.

### Z-055 — Compute `_common_prefix` once in `testmap`
- **Deepens:** none directly; the same comparison runs twice per candidate pair.
- **Analogy:** Measuring the same two plots twice to decide which is nearer.
- **Where:** `analyzer/testmap.py:96` — `scored = [(_common_prefix(test.rel, o.rel), o) for o in exact]` then a second pass re-comparing
- **Contract:** no contract change.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** none; one pass, same tie-breaking, same `linked` set.

### Z-056 — Make `walk.noise_excluded` skippable and cheap
- **Deepens:** How many files are the project's own ignore rules hiding — and is that number worth a second full walk?
- **Analogy:** The boundary survey that walks every lot twice to count the ones outside the fence.
- **Where:** `analyzer/walk.py:240` `_disk_walk(self.root, include_noise=True)` on every git build
- **Contract:** `meta.noiseExcluded` already exists (`analyzer/emit.py` `meta`); it may be omitted with a note rather than computed.
- **Size:** M · **Status:** `todo`
- **Risk:** `tests/test_golden.py` asserts `noiseExcluded >= 4`; `--include-noise` must keep computing it (it is the point of that mode).

### Z-057 — Narrow the over-permissive `flags.defects` gate
- **Deepens:** Do we have a fire record, or did one commit say "fix"?
- **Analogy:** One lit match turning on a lamp labelled "defect-prone building".
- **Where:** `analyzer/health.py:328` `_finalize_defects` (sets `flags.defects` at `health.py:342`) · `analyzer/health.py:583` (the `top` shortlist it gates)
- **Contract:** no contract change; the gate is `enable_map`'s input.
- **Size:** S · **Status:** `done (wave 1)`
- **Risk:** raising the gate turns the `defects` and `bugprone` legend rows off on marginal repositories — that is the intended behaviour, and it must come with the reason string.

### Z-058 — Gate `is_rising_hotspot` on the same history minimum as `flags.trend`
- **Deepens:** Is this hotspot actually getting worse, or did one quiet quarter fool us?
- **Analogy:** A rising tide chart drawn from two readings.
- **Where:** `analyzer/health.py:374` `_finalize_trend` · `analyzer/health.py:390` (`MIN_HISTORY_COMMITS = 10` gates the flag, `health.py:70`) · `analyzer/emit.py:994` `FLAG_RISING` bit 27
- **Contract:** no contract change; the bit stops being set.
- **Size:** S · **Status:** `todo`
- **Risk:** the self-test's `query-third-layer` counts `is:rising` against `manifest.review.totals`; both move together.

### Z-059 — Authenticate `city.json` and the chunks under `--encrypt`
- **Deepens:** Has this locked city been tampered with?
- **Analogy:** A walled city whose walls can be moved without the lock noticing.
- **Where:** `analyzer/crypto.py:140` `prepare` (the `scope` list at `crypto.py:155` names only three globs) · `analyzer/emit.py:1461` `emit_city` (the chunk write)
- **Contract:** new manifest key `crypto.seal` (a digest over canonical `d/*` bytes folded into the `strings.bin` AAD).
- **Size:** M · **Status:** `todo`
- **Risk:** **geometry must stay byte-identical between plain and encrypted builds** — the seal must be additive and must not perturb any coordinate.

### Z-060 — Derive the summary HMAC key through a KDF
- **Deepens:** Can a `summary.json` be dictionary-attacked to recover the passphrase?
- **Analogy:** A door whose key is the password written on the wall next to it.
- **Where:** `analyzer/history.py:67` `key_function` (the raw passphrase is the HMAC key)
- **Contract:** `summary.json` header gains an unencrypted `kdfSalt` (additive).
- **Size:** M · **Status:** `todo`
- **Risk:** the salt must be **stable across builds of the same output dir** or the delta silently stops working; old summaries are rejected once, and that rejection must be announced (Z-066).

### Z-061 — Stop hashing the absolute path into `summary.json`
- **Deepens:** Is an encrypted build still leaking the machine it was built on?
- **Analogy:** A sealed envelope with the return address written on the outside.
- **Where:** `analyzer/history.py:119` `root = hashlib.sha256(os.path.abspath(analysis.root)...)` — in **both** modes
- **Contract:** `summary.json` `root` semantics change (additive only if a new field is added).
- **Size:** S · **Status:** `todo`
- **Risk:** `root` is also the mismatch check in `previous_baseline` (`history.py:141`); the replacement must still detect "a different repository".

### Z-062 — Record every silent cap in the manifest
- **Deepens:** Which of these numbers is the top of the pile, and how deep is the pile?
- **Analogy:** Every reservoir in the city with a hidden spillway.
- **Where:** `analyzer/emit.py:1551` `MAX_BRIDGES = 2000` · `analyzer/emit.py:1569` `MAX_IMPORT_EDGES = 300_000` (truncates **after** sorting, so it keeps alphabetically-first source ids) · `analyzer/emit.py` `delta.removed[:200]` · `analyzer/architecture.py:98` `MAX_HIDDEN_PAIRS = 200` / `:99` `MAX_HIDDEN_PER_FILE = 8` · `analyzer/architecture.py:79` `MAX_DISTRICT_COUPLING = 12` · `analyzer/gitmeta.py:33` `MAX_COUPLING_PAIRS = 200_000`
- **Contract:** new manifest key `caps: {name: n}` — additive.
- **Size:** M · **Status:** `partial — `manifest.clones` records `pairCap`, `pairsTruncated`, `oversizedLimit`; there is still no general `caps` key for `MAX_BRIDGES`, `MAX_IMPORT_EDGES`, `delta.removed[:200]` or the architecture caps`
- **Risk:** the truncation order of `imports.json` is the worst of the six: it is alphabetical, not structural, and must be fixed before the cap is merely reported.

### Z-063 — Announce `max_buildings` truncation in the build
- **Deepens:** Am I looking at this repository, or at the first 20 000 of 90 000 paths?
- **Analogy:** A city wall that simply stops, with no gate.
- **Where:** `analyzer/walk.py:251` `result.truncated = True` → `analyzer/emit.py` `meta.truncated` (set, never surfaced) · `zion.py:179` `cmd_build`
- **Contract:** `stats.notes` gains one line; `meta` is unchanged.
- **Size:** S · **Status:** `todo`
- **Risk:** none; this is the design law's honest-degeneration clause applied to a cap rather than to a metric.

### Z-064 — Survive non-UTF-8 paths instead of crashing
- **Deepens:** What happens when a repository contains a latin-1 filename?
- **Analogy:** The surveyor's tape cannot represent the name on the deed.
- **Where:** `analyzer/walk.py:179` (decodes with `surrogateescape`) → `analyzer/emit.py:233` `StringTable.to_bytes` (`.encode("utf-8")` raises) → `zion.py:425` `main` (no exception handler)
- **Contract:** the string table's encoding rule changes; everything read through it changes with it.
- **Size:** S · **Status:** `todo`
- **Risk:** re-encode with `surrogateescape`→`?` and mark the record `conf: "low"`, or reject with a note — either is fine, an unhandled `UnicodeEncodeError` traceback is not.

**Track C notes.** Track C is bounded work: no new signals, no new legend rows, and the only contract change is additive (`crypto.seal`, `caps`, `kdfSalt`). Order it by blast radius, not by severity — Z-045, Z-046, Z-048, Z-051, Z-053, Z-054, Z-055 are all one-function rewrites with a test each and can land as a single batch; Z-056 and Z-057/Z-058 change what a repository can *see* and should come with the note text written first; Z-049, Z-050 and Z-052 are the multi-day ones. Z-059/Z-060/Z-061 form the security cluster and must not be split across PRs, because a half-migrated summary keying scheme is worse than either end state. One agent, one sitting: Z-046 + Z-048 + Z-053 + Z-054 + Z-055 — all micro-optimisations, all covered by the existing suite, zero contract change.

### Track D — Ground plan & urban form

The city is currently organised by exactly one thing: the folder tree. Everything below adds a second, independent dimension to the ground plan, and each one is a rectangle, a colour or a road the reader can point at.

### Z-065 — Traffic volume on the road surface
- **Deepens:** Which roads in this repository carry the work, and how much crosses each one?
- **Analogy:** A road whose width already encodes folder-tree distance now also carries traffic — the second, independent reading of the same strip.
- **Where:** `analyzer/layout.py:426` `_streets_around` → `analyzer/emit.py` `_build_manifest` (the `streets` array) fed by `analyzer/architecture.py:378` cross-folder co-change
- **Contract:** new manifest key `streetFlow: [[streetIndex, pairs, files]]`; `new legend id traffic (group Structure) + LEGEND_KEYS row + enable_map → flags.coupling`. `streets[i]` itself stays `[x,y,w,h,class]`.
- **Size:** M · **Status:** `todo`
- **Risk:** anything drawn on the ground must sit on `plinthTop(level)` (`viewer/js/city.js:128`) with `GROUND_LIFT` clearance or it z-fights at range.

### Z-066 — Street names from the districts they separate
- **Deepens:** Which two folders does this road divide?
- **Analogy:** Four thousand anonymous grey strips become a map the moment each one is named after the neighbourhood on either side of it.
- **Where:** `analyzer/layout.py:426` `_streets_around` → `analyzer/emit.py` manifest build (`streets` alongside `roads.names`/`roads.widths`)
- **Contract:** new manifest key `streetNames: [[streetIndex, nameIdx]]`; `new legend id street_names (group Ground)` with `kind: null` (an "always" encoding, no switch).
- **Size:** S · **Status:** `done (wave 2)`
- **Risk:** the name is interned, so a locked city shows nothing until unlock — which is correct, and must not be worked around.

### Z-067 — Zoning by role from `.zion/rules.json`
- **Deepens:** Is this folder domain, adapter, UI or infrastructure — and is that declaration true of its imports?
- **Analogy:** A domain district that imports a web framework should read as a factory in a residential street, not an office block.
- **Where:** `analyzer/architecture.py:163` `load_rules` → `analyzer/architecture.py:180` `_RuleSet` (which today only has `layer_of`)
- **Contract:** `new legend id zoning (group Ground) + LEGEND_KEYS row + enable_map → flags.layering`; `districts[].zone` becomes `role` and the pain/uselessness zone moves to `districts[].msZone` — see Z-083.
- **Size:** M · **Status:** `todo`
- **Risk:** `districts[].zone` is already read by `viewer/js/facets.js:92` `compileTerm` for `zone:pain`; renaming it breaks the documented query word.

### Z-068 — Wards: CODEOWNERS teams as ground colour
- **Deepens:** Which team is responsible for this block, and does the code agree?
- **Analogy:** Conway's law drawn as municipal wards — and a zone boundary no ward respects becomes visible as a seam.
- **Where:** `analyzer/owners.py:189` `finalize_owners` (teams resolved, never called drifted) → `analyzer/emit.py:459` `_district_extras`
- **Contract:** `districts[].ward` + `.wardShare` + `.wardDrift`; `new legend id wards (group People) + LEGEND_KEYS row + enable_map → flags.teams`.
- **Size:** M · **Status:** `todo`
- **Risk:** the city and the minimap must both paint it through `viewer/js/city.js:435` `lensColour` — never a second copy in `viewer/js/minimap.js`.

### Z-069 — Ghost footprints for removed files
- **Deepens:** What was deleted since the last build, and where did it stand?
- **Analogy:** An empty lot where a building stood — the most legible "this was removed" possible, where today a deletion is a count and a name.
- **Where:** `analyzer/history.py:213` `apply_delta` (already knows every removed key) → `analyzer/emit.py:577` `_delta`
- **Contract:** `delta.ghosts: [[nameIdx, districtId, loc]]` under `keying == "path"`; the location only (`[[-1, districtId, loc]]`) under HMAC, which requires a new additive summary key `folders`.
- **Size:** M · **Status:** `todo`
- **Risk:** a removed file has **no building id**, so ghosts cannot participate in any partner list — they are ground marks only.

### Z-070 — The harbour / waterfront geometry
- **Deepens:** What does this repository lean on from outside, and what does it declare?
- **Analogy:** `manifest.externals` is the only exported list with no city form at all; the crates are stacked on the quay and the undeclared ones have a crane.
- **Where:** `analyzer/emit.py:516` `_externals` → `viewer/js/city.js` (no existing builder) with `b.packages` already in the chunk
- **Contract:** new manifest key `harbour: {edge, slots: [[packageIdx, x, z, h, files, declaredFlag]]}`; `new legend id waterfront (group Structure) + LEGEND_KEYS row + enable_map → flags.externals`. `LEGEND_KEYS.externals` is currently `kind: null` with the reason "listed in the inspector and City Hall, not drawn".
- **Size:** M · **Status:** `done (wave 2)`
- **Risk:** placement must be computed by the analyzer (one rect test), never by the viewer re-deriving it, or the geometry stops matching the manifest's numbers.

### Z-071 — Change-set blast radius as a ground overlay
- **Deepens:** This change touches four files — how many does it reach?
- **Analogy:** The delta card reports it; the ground should show the flood from every added and grown building at once.
- **Where:** `analyzer/emit.py:577` `_delta` (the per-file `impact` numbers already exist) → `analyzer/report.py:260` `evaluate_gates`
- **Contract:** `delta.reach: [ids]` + `delta.reachFolders: n`; `new legend id change_impact (group Construction & time) + LEGEND_KEYS row + enable_map → flags.delta and flags.imports`; one new `--fail-on impact-up` gate.
- **Size:** S · **Status:** `todo`
- **Risk:** `impact` is an exactness claim (Z-006); the union must be a union of already-exact sets.

### Z-072 — Ghost wireframes on the plinth, not at y=0
- **Deepens:** How tall was this building at the baseline?
- **Analogy:** The outline is there, but in nested folders it is buried up to 0.42 m inside the raised plate.
- **Where:** `viewer/js/city.js:1399` `_addBaselineGhosts` → `viewer/js/city.js:1421` `matrix.setPosition(plot.x, 0, plot.z)` (every other ground prop uses `plinthTop(district.level)`, `city.js:128`)
- **Contract:** no contract change.
- **Size:** S · **Status:** `todo`
- **Risk:** the **plinth-top rule**; the self-test's `timeline-replays` counts standing instances and will not notice, which is exactly why this needed finding.

### Z-073 — A fifth road class for deeper trees
- **Deepens:** How deep in the folder tree does this road run?
- **Analogy:** Four classes stop at alley; a fifth depth silently clamps to alley with nothing on the map saying so.
- **Where:** `analyzer/layout.py:64` `ROAD_HIGHWAY, ROAD_AVENUE, ROAD_STREET, ROAD_ALLEY` and `ROAD_NAMES` at `layout.py:66`, applied at `layout.py` `_place_node`
- **Contract:** `new legend id` **no**; extend the existing `roads` row's class set and widen `ROAD_NAMES`/`ROAD_WIDTHS`. A 5-tuple street stays a 5-tuple.
- **Size:** M · **Status:** `todo`
- **Risk:** `tests/test_nesting.py` asserts `s.cls == 2` literally and `tests/test_health.py` asserts `street[4] in (0,1,2,3)` — both must widen with it.

### Z-074 — Zone-of-pain ground treatment
- **Deepens:** Which folders are in the zone of pain, and what does that look like on the ground?
- **Analogy:** The colour lens and the SVG scatter exist; the plate itself is untouched.
- **Where:** `viewer/js/city.js:1844` `_addDistricts` (the district plate currently tints by `heat` alone) fed by `districts[].zone` from `analyzer/emit.py:459` `_district_extras`
- **Contract:** `no contract change` — `districts[].zone` is already emitted.
- **Size:** S · **Status:** `done (wave 2)`
- **Risk:** the ground ring goes **on** the plate, not under it — sinking a plate is the one place `plinthTop` is deliberately violated and it must stay that way only if Z-067 requires it.

### Z-075 — Per-district cohesion and split/merge candidates
- **Deepens:** Is this folder one thing, or a room strangers share?
- **Analogy:** A district of strangers is the strongest *layout* argument the tool can make: it says this folder should not exist.
- **Where:** `analyzer/architecture.py:333` (Ca/Ce from the import graph) → `analyzer/architecture.py:328` (`arch.matrix`, the same edges summed)
- **Contract:** `districts[].cohesion` + `.sccs` + `.mergeCandidates`; `new legend id cohesion (group Structure) + LEGEND_KEYS row + enable_map → flags.imports`.
- **Size:** S · **Status:** `done (wave 2)`
- **Risk:** `ca/ce` count distinct files while `matrix` counts edges — the two must not be mixed; state which one `cohesion` uses in its description.

### Z-076 — Civic infrastructure forms
- **Deepens:** What actually runs this repository, and how is it deployed?
- **Analogy:** Dockerfiles, CI workflows, IaC and build configs as utilities along the district edge; entry points as stations.
- **Where:** `analyzer/metrics.py:48` (the analyser's own filename table) → `viewer/js/shapes.js:37` `BUILDERS` (the only registry) and `viewer/js/parts/civic.js:45`
- **Contract:** `new legend id infrastructure (group Civic) + LEGEND_SPEC row + LEGEND_KEYS row + enable_map` — and it needs Z-035's `kind` column to be reachable.
- **Size:** L · **Status:** `blocked on Z-035`
- **Risk:** every new form must be painted (`viewer/js/city.js:69` `PAINTED`) and must respect `LANDMARK_SCALE` (`city.js:59`) for anything placed on it.

### Z-077 — The unstable-dependency principle as a violation class
- **Deepens:** Is a stable part of the system importing an unstable one?
- **Analogy:** A foundation resting on scaffolding — a different fault from a layering violation, with a different remedy (invert, do not forbid).
- **Where:** `analyzer/architecture.py:346` (the layering-violation pass that currently emits one class) fed by per-folder `I`
- **Contract:** `new legend id unstable_dep (group Structure) + LEGEND_KEYS row + enable_map → flags.imports`; per-district `unstableDeps`, per-file a **new flag bit — blocked on Z-082**.
- **Size:** M · **Status:** `blocked on Z-082`
- **Risk:** the thresholds (`I(A) < 0.3`, `I(B) > 0.7`) are constants with no data-derived rationale; ship them as named constants with a comment, not as magic numbers.

### Z-078 — Coupling-aware sibling placement in the folder tree
- **Deepens:** Which folders keep changing together, and are they neighbours?
- **Analogy:** The treemap throws away the order of the folder tree; two folders that always change together should sit on either side of a short road.
- **Where:** `analyzer/layout.py:732` `_folder_tree` (children ordered by `(-weight, id)`) fed by `analyzer/gitmeta.py` `coupling`
- **Contract:** `districts[].adjacentCoupling` so the viewer can grade the seam.
- **Size:** S · **Status:** `todo`
- **Risk:** **this changes every district rectangle**, so any golden rect assertion moves; `tests/test_nesting.py` only asserts containment and disjointness, which still hold — verify that before landing.

### Z-079 — Measure the road allowance instead of estimating it
- **Deepens:** Did the road budget fit, or did the buildings get silently clipped?
- **Analogy:** A budgeted road that was never spent, so the plots paid for it in lost footprint.
- **Where:** `analyzer/layout.py:777` `_road_allowance` (an estimate from pre-layout weights) vs the realised road+plinth area, which is never compared; clipping shows up only in `analyzer/layout.py` `_place_node`'s `over` factor
- **Contract:** no contract change; a test is the deliverable.
- **Size:** S · **Status:** `todo`
- **Risk:** none; assert that realised road area ≤ allowance × 1.2 for a range of plan sizes.

### Z-080 — Districts that say their own name and grade on the ground
- **Deepens:** Which block am I looking at, and is it any good?
- **Analogy:** Street plates exist for districts but carry no identity; the map labels are DOM and `aria-hidden`.
- **Where:** `viewer/js/labels.js:20` `MapLabels` (`#map-labels`, `aria-hidden="true"` at `viewer/index.html:187`) fed by `districts[].grade`/`score`
- **Contract:** no contract change — both fields already ship.
- **Size:** S · **Status:** `done (wave 2)`
- **Risk:** DOM labels are the only folder names in 3D; making them assistive-tech visible is Z-135's job, not this one's.

### Z-081 — A civic plaza that shows the census
- **Deepens:** Which way is this repository going, measured over the last thirty builds?
- **Analogy:** The Health tab has the sparklines; the City Hall plaza has nothing but stone.
- **Where:** `viewer/js/city.js:2226` `createCityHall` fed by `manifest.census` (verified present at `analyzer/emit.py` `census`)
- **Contract:** no contract change.
- **Size:** S · **Status:** `done (wave 2)`
- **Risk:** paired with Z-095 (the colonnade); do both or neither, or the plaza has two competing 3D data displays.

**Track D notes.** Track D is ground geometry, so it is almost entirely gated on the `plinthTop`/`GROUND_LIFT` invariant and on the emit contract, not on analysis. The internal order is: Z-067 and Z-068 first (they give `districts[]` two new dimensions and both need a legend row), then Z-069 and Z-070 (the two pieces of ground that need new *summary* or manifest keys), then Z-065/Z-066/Z-071 (cheap overlays once the ground has identities), then Z-075/Z-078/Z-079 (layout quality), and only then Z-076 and Z-077, which are blocked on Track B and Track E respectively. Z-073 is the one item that will break two tests in a visible way — do it on its own, with the test updates in the same commit. One agent, one sitting: Z-066 + Z-072 + Z-074 — three additive changes, no new keys, one of them a one-line fix.

### Track E — Emit contract extensions

The append-only surfaces a new signal has to land on. Every item here is a change to a shape other code reads by name, so each one ships with a round-trip test.

### Z-082 — A second bitmask: `flags2`
- **Deepens:** none directly; this is the thing that makes every *later* item possible.
- **Analogy:** The city has 31 numbered beacons on one pole and the next number is negative.
- **Where:** `analyzer/emit.py:967` `FLAG_IS_TEST` … `analyzer/emit.py:997` `FLAG_HIDDEN_COUPLING` (bit 30 is the last) · `viewer/js/facets.js:14` `FLAG_BITS`
- **Contract:** `new index column (append-only) "flags2"` starting at bit 0, plus `FLAG2_*` constants in `emit.py` and a `FLAG2_BITS` mirror in `facets.js`.
- **Size:** S · **Status:** `done (wave 2)`
- **Risk:** **bit 31 is unusable in JS** (`1 << 31 === -2147483648`), so without this column the next flag silently breaks every `&` in `facets.js`; `tests/test_deeper.py:89` compares only *bit positions* and would pass for a bad 31.

### Z-083 — Move `zone` off `districts[]` and name both things
- **Deepens:** Is this folder in the zone of pain, and in which role zone?
- **Analogy:** One field answering two questions; `zone:pain` and the role zoning of Z-067 both want the name.
- **Where:** `analyzer/architecture.py:273` (abstractness → `distance` → `zone`) → `analyzer/emit.py:459` `_district_extras` → `viewer/js/facets.js:92` `compileTerm`
- **Contract:** additive `districts[].msZone`, `districts[].zone` kept for one major version, then removed with a note.
- **Size:** S · **Status:** `todo`
- **Risk:** `zone:pain` and `zone:useless` are documented query words; the alias must keep them working and the self-test's `query-zone` check must cover both spellings.

### Z-084 — Append the headline encodings as index columns
- **Deepens:** Which files are undocumented *and* fragile *and* untested? (`doc<0.5 is:hotspot is:untestedrisk` is impossible today.)
- **Analogy:** Every headline the legend shows is a colour in the city and a gap in the query language.
- **Where:** `analyzer/emit.py:1002` `INDEX_COLUMNS` (currently 21, ending `…impact, fixes, trend, debt, depth`) fed by `_building_record` at `analyzer/emit.py:1039`; `viewer/js/facets.js:60` `NUMERIC`
- **Contract:** `new index column (append-only)` for `doc, own, bus, rows, size, commits, churn, instab, cyc, classes, abstract`; `NUMERIC` gains the names; `#filter-help` gains the lines.
- **Size:** M · **Status:** `done (wave 2)`
- **Risk:** append-only means the two column-suffix assertions in `tests/test_deeper.py` and `tests/test_third_layer.py` must be widened in the same commit; `index.json` grows by ~11 numbers per row at 50 k files.

### Z-085 — Per-file top-level floor names in the index
- **Deepens:** Where is the function I am looking for?
- **Analogy:** Ctrl+K reaches every file and every folder and **not one function**, which is the only target most readers arrive with.
- **Where:** `analyzer/emit.py:1172` `_build_index` (already interns `path` and `name`) fed by the floor list in `analyzer/emit.py:1306` `_floor_payload`
- **Contract:** `new index column (append-only) floorNames` — a capped, joined, interned string; `viewer/js/palette.js` gains floor candidates that fly then enter.
- **Size:** M · **Status:** `done (wave 2)`
- **Risk:** the string table is encrypted, so floor names in a locked city must go through it — **not** a new plaintext table like `ext.bin`.

### Z-086 — Districts carry ward, cohesion, SCCs and zone as first-class fields
- **Deepens:** Which folder is cohesive, which is a merge candidate, who owns it?
- **Analogy:** Four more numbers per district, all of which the inspector and City Hall already half-display from ad-hoc places.
- **Where:** `analyzer/emit.py:459` `_district_extras` (which mixes enabled-gated and always-on fields with no schema key)
- **Contract:** `districts[].ward / .wardShare / .wardDrift / .cohesion / .sccs / .msZone / .role` — all additive.
- **Size:** S · **Status:** `partial — `districts[].cohesion` and `districts[].scc` are first-class; `ward` is not emitted and `zone` is not renamed`
- **Risk:** `_district_extras` currently mixes flag-gated fields (`activity`, `experts`, `changed`) with always-on ones and has no schema key; this item should add one.

### Z-087 — `manifest.orientation`: a generated orientation brief
- **Deepens:** What is this repository for, where do I start, and who do I ask?
- **Analogy:** The plaque at the city gate that no city has.
- **Where:** `analyzer/emit.py:608` `build_manifest` (the `stats.notes` / `review` surface) built from `analyzer/report.py:108` `build_report`
- **Contract:** new manifest key `orientation` — a fixed set of fields (purpose from READMEs, entry points, top 3 risks, who to ask, doc coverage, **and what this city cannot tell you**).
- **Size:** L · **Status:** `done (wave 2)`
- **Risk:** the last clause is the design law applied to the tool itself; the brief must be able to say "this repository has one author, so no mayor is shown" and mean it.

### Z-088 — Census in City Hall and in `report.py`
- **Deepens:** Which way has this repository moved over the last thirty builds?
- **Analogy:** The sparklines exist in exactly one of the five places a reader might look.
- **Where:** `analyzer/emit.py` `census` (built by `analyzer/history.py:41` `CENSUS_LIMIT`) → `viewer/js/tour.js:13` `CityHall` and `analyzer/report.py:305` `render_markdown`
- **Contract:** `manifest.census` is unchanged; two consumers are added.
- **Size:** M · **Status:** `partial — the census colonnade and `manifest.census` reach City Hall; `report.py` still carries no census section`
- **Risk:** `census` carries only `headTs` + `totals`, so `generated` and `head` are dropped and two builds of the same commit are indistinguishable — note that in the caption.

### Z-089 — An integrity tag over `city.json` and the geometry
- **Deepens:** Has this city been edited since it was built?
- **Analogy:** A city whose ground plan can be moved without the seal noticing.
- **Where:** `analyzer/emit.py:1461` `emit_city` · `analyzer/crypto.py:140` `prepare`
- **Contract:** new manifest key `crypto.seal` (see Z-059; this is the manifest-side half, that is the implementation half).
- **Size:** M · **Status:** `todo`
- **Risk:** **geometry must stay byte-identical between plain and encrypted builds**; a plain build gets the digest too, or the manifest itself is the unsealed surface.

### Z-090 — Per-district baseline: the neighbourhood as it stood
- **Deepens:** Did this block double, or was it always this big?
- **Analogy:** Per-file baseline ghosts exist; the district's old skyline does not.
- **Where:** `analyzer/history.py:112` `summarize` (add an additive `folders` key) → `analyzer/emit.py:310` `_grade_fields` (which already emits `baselineGrade`)
- **Contract:** additive `summary.folders` + `districts[].baselineLoc / .baselineFiles / .baselineGrade`; a `baseline_city` option lens renders the old skyline as a wireframe.
- **Size:** M · **Status:** `todo`
- **Risk:** an old summary simply has no `folders` key; that must read as "no folder baseline", never as "no change".

### Z-091 — Per-district over-budget count
- **Deepens:** Is this folder over its own declared building budget?
- **Analogy:** `report.py:81` `over_budget` is report-only; a broken code limit is a notice on a building but not a number on the district.
- **Where:** `analyzer/architecture.py:226` `_apply_codes` (per-file violations) → `analyzer/emit.py:459` `_district_extras`
- **Contract:** `districts[].overBudget` + `districts[].budgetLimits`; `new legend id budgets (group Health) + LEGEND_KEYS row + enable_map → flags.codes`.
- **Size:** S · **Status:** `todo`
- **Risk:** the rules-error note at `analyzer/architecture.py:251` names `.zion/rules.json` even when `zion.rules.json` was the file read.

### Z-092 — Notebook floors carry the same fields as every other floor
- **Deepens:** How complex is this notebook cell, and is it an entry point?
- **Analogy:** The interior renders notebooks correctly because the source slices are right, but `floor.complexity` reads `undefined` for every one of them.
- **Where:** `analyzer/emit.py:1382` `_notebook_payload` (omits `complexity` and `isEntrypoint`) vs `analyzer/emit.py:1354` the normal payload
- **Contract:** `f/<id>.json` floor shape converges; five floor kinds (`function, class, heading, cell, section`) get an enum in the manifest rather than an implicit convention.
- **Size:** S · **Status:** `todo`
- **Risk:** the viewer's kind→appearance mapping is the de facto contract; adding the two fields is additive, renaming a kind is not.

### Z-093 — Fix `--no-source` dangling pointers, and wire up `max_floor_detail`
- **Deepens:** Why does entering this building fetch a file that does not exist?
- **Analogy:** A gate marked on the plan for a door that was never built.
- **Where:** `analyzer/emit.py:1169` `"source": f"f/{index}.src" if _includes_source(record) else ""` (the pointer) vs the write in `emit_city` that skips the file when `include_source` is false; `analyzer/emit.py:245` `EmitOptions.max_floor_detail` (never read)
- **Contract:** `meta.sourceMode` is honoured; `max_floor_detail` either caps the emitted floor payload or is deleted (Z-011).
- **Size:** S · **Status:** `todo`
- **Risk:** `""` is the documented absent-path sentinel, so plain-build consumers that check for the key still work.

### Z-094 — One manifest pass, or an explicit two-pass contract
- **Deepens:** none directly; today half the manifest is built twice and the first result is thrown away.
- **Analogy:** Surveying the city twice and using only the second sheet, while the first sheet's string indices are load-bearing.
- **Where:** `analyzer/emit.py:608` `build_manifest`, called from `emit_city` at `analyzer/emit.py:1461` for a first pass and again at the end for `stringTable`
- **Contract:** `manifest.stringTable` is emitted on the second pass only, today; the split must be documented or eliminated.
- **Size:** S · **Status:** `partial — the two-pass structure is explicit in the code (`emit.py:2240-2246`, `stringTable` is second-pass only); no test pins it`
- **Risk:** a signal added to the wrong pass silently never appears in the city while still consuming a string index — assert that the two passes produce equal output modulo `stringTable`.

**Track E notes.** Track E is the contract layer and it has exactly one hard ordering constraint: **Z-082 (`flags2`) lands first**, because Z-077 and any future boolean-per-file signal needs a bit. Z-083 must land before Z-067 so `zone` is free for the role; Z-084 and Z-085 are pure appends that each need the two column-suffix tests widened in the same commit; Z-094 is a refactor that should be last in this track, once the manifest has stopped changing shape every week. Z-087 is the largest single item here and the one most likely to be judged a success by a reader rather than by a test — budget it accordingly. One agent, one sitting: Z-082 + Z-091 + Z-093 — one new column, two additive district fields, and a dangling-pointer fix, all with the test updates in the same commit.

### Track F — Viewer: new 3D storytelling

The numbers below already reach the browser and are shown in a table, a card or an SVG. Each item moves one of them into the city, where it can be read without opening anything.

### Z-095 — Grade spines on districts
- **Deepens:** Which neighbourhoods are in trouble, and how bad?
- **Analogy:** `districts[].grade`, `score` and `gradeWhy` are emitted and never drawn — a mast on each district whose height is the score and whose colour is the letter.
- **Where:** `viewer/js/city.js:492` `build` (where the prop clusters are added, after the instance loop) · `viewer/js/main.js:173` `LEGEND_KEYS` `grades` (currently `overlay: 'grade-badges'`, a DOM badge)
- **Contract:** `no contract change` — the fields already ship; one `LEGEND_KEYS` retarget from `overlay` to `mesh`.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** the new form must be painted (`viewer/js/city.js:69` `PAINTED`) or carry `vertexColors: false`, and must stand on `plinthTop(level)` (`city.js:128`); the self-test's `draw-calls ≤ 60` budget (`viewer/js/main.js:4705`) will need raising.

### Z-096 — A census colonnade on the City Hall plaza
- **Deepens:** What has this repository gained and lost over thirty builds?
- **Analogy:** One slab per signal per build, height ∝ the total, standing on the plaza the analyzer already reserved.
- **Where:** `viewer/js/city.js:2226` `createCityHall` fed by `manifest.census` · `analyzer/history.py:45` `SIGNALS`
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** the plaza sits at y≈0.09 in world units; `GROUND_LIFT` clearance applies; pair with Z-081.

### Z-097 — The main sequence as a ground diagram
- **Deepens:** Where does each folder sit between abstract and stable?
- **Analogy:** Two SVGs (`viewer/js/main.js:967` `renderZonesCard` and `viewer/js/tour.js:746` `mainSequenceChart`) implement the same chart at two sizes with two different zone arcs; the ground should have one.
- **Where:** `analyzer/emit.py:532` `_main_sequence` → `manifest.mainSequence` rows `[districtId, A, I, D, zone]`
- **Contract:** `no contract change`.
- **Size:** M · **Status:** `done (wave 3)`
- **Risk:** this is a *folder* diagram and must not live in `viewer/js/selection.js` — relationships are drawn for the selection only; a fixed landmark diagram is fine, a "draw every edge" view is not.

### Z-098 — The externals wharf
- **Deepens:** Which third-party packages does this repository lean on, and which are undeclared?
- **Analogy:** Crates stacked along the plan edge, one per package, height = importing files, a crane on the undeclared ones.
- **Where:** `manifest.externals` (from `analyzer/emit.py:516` `_externals`) and `b.packages` in the chunk, read today only by `viewer/js/inspector.js:631`
- **Contract:** needs Z-070's `harbour` placement key; `LEGEND_KEYS.externals` flips from `kind: null` to `kind: 'mesh'`.
- **Size:** M · **Status:** `done (wave 3)`
- **Risk:** none structural; a locked city's harbour is procedural until unlock, which is the correct behaviour for a lock.

### Z-099 — Per-floor storey-height bands
- **Deepens:** Is this building one long definition or fifty short ones?
- **Analogy:** `storeyHeight` collapses the whole floor list to one float, so a file whose definitions vary 5× in length gets uniform storey bands.
- **Where:** `viewer/js/city.js:324` `storeyHeight` fed by `f/<id>.json` `floors[]` — **not available at city build time**, so this needs a second pass or a pre-baked attribute
- **Contract:** a new instanced attribute on the facade path; no manifest change if the floor list is inlined at build, otherwise `blocked on Z-085`.
- **Size:** M · **Status:** `todo`
- **Risk:** the per-instance vertex-attribute budget is the binding constraint on all facade work (11 of 16 guaranteed slots used); measure before starting.

### Z-100 — Debt-marker fog and per-marker pins
- **Deepens:** Where exactly are the TODOs, and how many are there?
- **Analogy:** `debt > 0` is the only test today, so one marker and forty look identical; the count is only in the inspector.
- **Where:** `viewer/js/city.js` (the `_addPlotProps` pothole cluster) fed by `b.debtMarkers: [[line, marker, textIdx]]` from `analyzer/emit.py:1039` `_building_record`
- **Contract:** `no contract change`; depends on Z-017 settling which of the two forms is canonical.
- **Size:** S · **Status:** `partial — the haze is drawn (`city.js::_addDebtHaze`) and the tags with it; `showDebtPins` / `clearDebtPins` exist and have no call site, so the per-marker pins are never placed`
- **Risk:** markers live on the **real** footprint, not the drawn one — put the pins on the plot edge and keep the `LANDMARK_SCALE` rule (`city.js:59`).

### Z-101 — Zone-of-pain ringing, on the plate
- **Deepens:** Which blocks are furthest from the main sequence?
- **Analogy:** A ring on the district plate in the same health colour `_addDistricts` already uses for ground heat.
- **Where:** `viewer/js/city.js:1844` `_addDistricts` · `viewer/js/city.js:232` `MAIN_SEQUENCE_BANDS`
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** `GROUND_LIFT` + polygon offset (`viewer/js/selection.js:49` `GROUND_LIFT = 0.3`) — a few centimetres z-fight away at range with a 0.5 m near plane.

### Z-102 — In-world "why is this a tower?" labels
- **Deepens:** Why is *this* building a tower, and why is that one a slab?
- **Analogy:** `mainSequenceBand` and `lensBand` are the two lens predicates that are not per-building; both fall back to a grey with no numbers.
- **Where:** `viewer/js/city.js:240` `mainSequenceBand` · `viewer/js/city.js:245` `lensBand` · `viewer/js/labels.js:20` `MapLabels`
- **Contract:** `no contract change` — `gradeWhy`, `buildings`, `floors`, `longestFloor` and `plate` all already ship.
- **Size:** S · **Status:** `todo`
- **Risk:** `#map-labels` is `aria-hidden`; the accessible half of this belongs to Track H.

### Z-103 — Prop emissives coupled to time of day
- **Deepens:** Is the city telling the time, or only the buildings?
- **Analogy:** `applyTime` drives the sky and the lit windows but the antennas, defect lamps and hub collars stay at full brightness at noon.
- **Where:** `viewer/js/main.js:2994` `applyTime` → `viewer/js/city.js:2038` `setGlow` (which only reaches the facade) vs the prop clusters in `_addScaffolding` (`city.js:1164`) and the health prop builders
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** props hidden by the History slider must not light up; `viewer/js/city.js:254` `PROP_PREFIXES` is the visibility contract.

### Z-104 — One beacon budget across tiers, not three
- **Deepens:** Why are there nine thousand obstruction lights?
- **Analogy:** `MAX_ROOF_PROPS = 3000` is applied inside the per-tier loop at `viewer/js/city.js:974`, so each of the three heat tiers gets its own budget.
- **Where:** `viewer/js/city.js:952` `_addHeatBeacons` · `viewer/js/city.js:854` `_addRoofProps` (which shares the same constant)
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** cap the **total**, keep the three tiers — the tier split is what makes the three colours mean three different heat levels.

### Z-105 — A wired-up `maxFloorDetail`
- **Deepens:** Does this city need 100 000 floor details, or 10 000?
- **Analogy:** An option in `EmitOptions` that reads nothing is a dead switch; the viewer has no way to ask for less.
- **Where:** `analyzer/emit.py:245` `EmitOptions.max_floor_detail` (never read) · `zion.py:179` `cmd_build` (no `--max-floor-detail`)
- **Contract:** `no contract change` — but the manifest should record the cap it was built with.
- **Size:** S · **Status:** `todo`
- **Risk:** if it is deleted instead (Z-011), `meta.sourceMode`-style honesty still requires that the build states what it skipped.

### Z-106 — Scaffold and crew staging on new construction
- **Deepens:** What is being built right now, and who is building it?
- **Analogy:** scaffolding is drawn for the newest 10 % of the repository's lifetime, but there is no staging, no hoist, no material — and it is **off by default** (`viewer/js/main.js:58` `DEFAULT_HIDDEN_LAYERS`).
- **Where:** `viewer/js/city.js:1164` `_addScaffolding` · `viewer/js/parts/construction.js:259` `scaffoldingGeometry`
- **Contract:** `no contract change`; the crew needs `author_buckets` (Z-033) or the recent authors already on the record.
- **Size:** M · **Status:** `todo`
- **Risk:** the matrices are cloned from the building matrix **including** `LANDMARK_SCALE` (`city.js:59`) — correct today only because no civic form is `isNew`, and Z-076 breaks that assumption.

### Z-107 — Census and grades as tour stops
- **Deepens:** Show me the worst quarter of this repository.
- **Analogy:** `Tour.stops` is one stop per district with a caption that is pure counts.
- **Where:** `viewer/js/tour.js:418` `get stops` (rebuilt on **every** access) · `viewer/js/main.js:1559` `setTourPrompt`
- **Contract:** `no contract change`.
- **Size:** M · **Status:** `todo`
- **Risk:** tour legs must respect the speed ceiling (`viewer/js/tour.js:383`); `tour-no-jumps` is the check that is already known-failing headless.

### Z-108 — De-duplicate the main-sequence chart
- **Deepens:** none; two implementations of one chart at two sizes with two zone-arc geometries.
- **Analogy:** One idea, two survey drawings, neither marked as the original.
- **Where:** `viewer/js/main.js:967` `renderZonesCard` / `mainSequencePlot` vs `viewer/js/tour.js:746` `mainSequenceChart`
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** the self-test greps `/Imports|Instability/` and `/Hidden coupling/` in the inspector text; neither name changes.

**Track F notes.** Track F is where the "X looks like Y because Z" test is applied most sharply, because every item here is a form for a number that already exists — which means a form with no real `Z` fails immediately and belongs in §7. The dependency picture is shallow and mostly on Track E: Z-095, Z-096, Z-097 and Z-102 need nothing at all (the fields already ship) and can be done by one agent in a single sitting, four forms, one test-run each; Z-098 waits on Z-070's placement key; Z-100 waits on Z-017's decision; Z-099 is budget-gated rather than dependency-gated. The cross-cutting risk for the whole track is the `draw-calls ≤ 60` self-test budget at `viewer/js/main.js:4705` — each new always-on cluster spends from it, so raise it **deliberately**, with the new number written down, never silently.

### Track G — Viewer: finding, comparing, teaching

Everything here is about the reader's *path* through the city rather than the city's appearance. The current path has a large hole in the middle: a query tells you how many things matched and never which.

### Z-109 — A result list for the filter query
- **Deepens:** Which files matched, and where are they?
- **Analogy:** Today a query answers *how many*, never *which* — the reader must then re-use the palette one name at a time.
- **Where:** `viewer/index.html:79` `#filter-summary` → `viewer/js/facets.js:255` `runQuery` (which already returns `ids`) → `viewer/js/main.js:1212` `flyToBuilding`
- **Contract:** `no contract change` — `index.json` rows only.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** none; keyboard ↑↓/Enter reusing `viewer/js/palette.js:99`'s item/render pattern keeps it consistent.

### Z-110 — Live `N of M` counts in the City Guide
- **Deepens:** What fraction of the repository does my filter cover, and what does the legend row cover?
- **Analogy:** `countFor` runs once at render over the whole index, so the guide does not respond to the very query the guide's own Highlight buttons set.
- **Where:** `viewer/js/main.js:247` `countFor` → `viewer/js/main.js:1683` `applyActiveFilter` (which owns `state.filterMatches`)
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** the self-test's `deeper-lenses-keyed` asserts the lens key sums to `context.resident.length`; keep the screen count, add the repo-wide line beside it (Z-140).

### Z-111 — Histogram facet chips for numeric dimensions
- **Deepens:** How big is the tail, and what is in it?
- **Analogy:** the query language is something you must already know; the chips should make it something you read off the panel.
- **Where:** `viewer/js/facets.js:275` `buildFacets` → `viewer/js/main.js:1711` `renderChips` (which renders into `#filter-chips`)
- **Contract:** `no contract change` — existing `INDEX_COLUMNS` only; the new columns of Z-084 become filterable the moment they exist.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** chips are currently capped at 4 archetypes + 4 languages; histogram buckets must not crowd them out.

### Z-112 — `zone:` / `grade:` / `under:` query words
- **Deepens:** Every file in a failing folder; every file under this path.
- **Analogy:** `zone:pain` is implemented and undocumented; `grade:` does not exist at all.
- **Where:** `viewer/js/facets.js:92` `compileTerm` (the token table) · `viewer/js/facets.js:50` `DERIVED` (where `zone:` reads `extra.districtZone`) · `viewer/index.html:64` `#filter-help`
- **Contract:** `grade:` reads `manifest.districts[row[district]].grade`, which already ships.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** `#filter-help` is hand-written HTML, so every new word needs an edit in two places until Z-141 lands.

### Z-113 — Delta and census cards scoped to the active filter
- **Deepens:** What became a hotspot *since the last build, in the folder I care about*?
- **Analogy:** both cards are repo-wide today.
- **Where:** `viewer/js/main.js:841` `renderDeltaCard` · `viewer/js/main.js:1077` `renderCensusCard`
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** keep the "a signal the baseline never recorded is never 'gained'" guard (`renderDeltaCard`'s `key in delta.before` check) — scoping must not weaken it.

### Z-114 — A relationship key for the selection overlay
- **Deepens:** What do these six colours mean?
- **Analogy:** `SelectionOverlay.summary` is computed and never displayed; six coloured relationship types with no key is the weakest link in the selection layer.
- **Where:** `viewer/js/selection.js:34` `LINK_COLOURS` → `viewer/js/main.js:1946` `updateSelection`
- **Contract:** `no contract change`; the swatches must be the overlay's own colours.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** the "one source per colour" law (`viewer/js/city.js:435` `lensColour`); the key must import `LINK_COLOURS`, not restate them.

### Z-115 — Grade the co-change rings and the clone links
- **Deepens:** Does this file *always* change with that one, or did it once?
- **Analogy:** `partners` carries `[id, count]` and `clones` carries `[id, ratio]`; both are drawn with a single uniform radius.
- **Where:** `viewer/js/selection.js:179` `showBuilding` (the ring and clone builders) fed by `bridges.json` counts and `cloneOf` ratios
- **Contract:** `no contract change`; the counts and ratios already ship.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** needs Z-031's lift if "always" is to mean "more than chance"; without it, scale by the raw count and say so.

### Z-116 — Print the true blast-radius number
- **Deepens:** How many files does a change here actually reach?
- **Analogy:** the flood map draws at `MAX_FLOOD = 160` and the true count is nowhere.
- **Where:** `viewer/js/selection.js:45` `MAX_FLOOD` / `viewer/js/selection.js:52` `IMPACT_HOPS` → the `impact` column in `analyzer/emit.py:1002` `INDEX_COLUMNS`
- **Contract:** `no contract change` — `impact` and `impactFolders` are both emitted per building.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** `IMPACT_HOPS` caps the *drawn* rings at 4 hops while `impact` is exact; the printed number and the drawn rings must say which they are.

### Z-117 — Per-cap budgets per relationship type
- **Deepens:** Why does my file have no clone arcs?
- **Analogy:** `MAX_LINES = 80` is spent in order (out, in, hidden, clone), so a hub with 80 importers loses every clone link silently.
- **Where:** `viewer/js/selection.js:43` `MAX_LINES` · `:44` `MAX_RINGS` · `:45` `MAX_FLOOD` · `:34` `LINK_COLOURS`
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** with Z-114's key, each type gets its own budget, its own colour and a "+N more" line — this is the item that makes truncation honest rather than invisible.

### Z-118 — Region-level relationship arcs
- **Deepens:** What does this whole plinth import, and who imports it?
- **Analogy:** selecting a region sets `state.focus` and draws nothing at all.
- **Where:** `viewer/js/main.js:1946` `updateSelection` (the region branch) → `viewer/js/selection.js:267` `showDistrict`
- **Contract:** `no contract change` — `dependencies.matrix` and `coupling` already ship.
- **Size:** S · **Status:** `done (wave 3)`
- **Risk:** relationships are drawn for the selection only; a region selection is still a selection.

### Z-119 — Floor-aware symbol search in Ctrl+K
- **Deepens:** Where is the function I am looking for?
- **Analogy:** the finder reaches every file and every folder and not one definition.
- **Where:** `viewer/js/main.js:1349` `setupPalette` → `viewer/js/palette.js` (`candidates()` rebuilt on every call) · `analyzer/emit.py:1172` `_build_index`
- **Contract:** `blocked on Z-085` (the `floorNames` index column).
- **Size:** M · **Status:** `blocked on Z-085`
- **Risk:** a locked city must not leak floor names in plaintext; the column goes through the string table.

### Z-120 — A prioritised "fix this first" worklist
- **Deepens:** What is the single riskiest thing here, and what would I fix first?
- **Analogy:** eleven risk numbers exist and no cross-repo ordered list; the ranking *is* the work the tool was built to remove.
- **Where:** `viewer/js/main.js:562` `HEALTH_SECTIONS` (18 independent lists) → `analyzer/report.py:108` `build_report`
- **Contract:** `no contract change`; derived from `review.totals` and the per-file columns.
- **Size:** M · **Status:** `done (wave 3)`
- **Risk:** the ranking is an opinion; it must state its weights in the UI, exactly as `grades.WEIGHTS` does.

### Z-121 — The orientation-brief card
- **Deepens:** What did I not know about this repository before I opened the city?
- **Analogy:** City Hall's tables require the reader to already know what to look for.
- **Where:** `viewer/js/main.js:1035` (the Harbour card's neighbourhood in `renderHealth`) fed by `manifest.orientation`
- **Contract:** `blocked on Z-087`.
- **Size:** M · **Status:** `done (wave 3)`
- **Risk:** none; the card is prose over an existing manifest key.

### Z-122 — A "what this city cannot tell you" card
- **Deepens:** What is this build blind to, and what data would fix it?
- **Analogy:** the 17 degeneration rules are scattered across a README section and each disappears individually.
- **Where:** `viewer/js/main.js:344` `disabledReason` (24 hard-coded regexes + 14 hard-coded sentences) · `viewer/js/main.js:424` (`#guide-notes`)
- **Contract:** `no contract change` — the reasons already exist, they are just not collected in one place.
- **Size:** M · **Status:** `done (wave 3)`
- **Risk:** this is the design law's most direct expression; every disabled legend row must appear with its remedy ("needs ≥2 authors; this repository has 1"), and none may be silently absent.

### Z-123 — A per-building "why does this look like this" event list
- **Deepens:** Which commit made this file what it is?
- **Analogy:** `viewer/js/inspector.js:165` `signsFor` knows exactly which 24 props a building carries and why; nothing connects a prop to the number behind it.
- **Where:** `viewer/js/inspector.js:165` `signsFor` → `viewer/js/city.js` (a `highlightSign(name, buildingId)` that pulses the named cluster)
- **Contract:** no contract change if the events are derived from shipped fields; `blocked on Z-042` for `worstFile`-style attribution.
- **Size:** M · **Status:** `todo`
- **Risk:** a commit-level event list needs `gitmeta`'s per-commit data in the manifest, which is a **new** contract — see Z-123's `Contract` line: keep it field-derived until it proves worth a `commits` column.

### Z-124 — Named and bookmarked views
- **Deepens:** Can I come back to exactly this view next week?
- **Analogy:** `#view-link` is a one-shot copy with no list and no undo.
- **Where:** `viewer/index.html:26` `#view-link` → `viewer/js/views.js:35` `captureView` → `viewer/js/main.js:2138` `applyView`
- **Contract:** `no contract change`; add an optional `n` (name) to the hash and a `zion.views:<repo>` localStorage list.
- **Size:** S · **Status:** `todo`
- **Risk:** `views.js` decode must stay tolerant of unknown keys so old links keep working; add the name as optional, never positional.

### Z-125 — Recent destinations in the palette
- **Deepens:** Where was I ten minutes ago?
- **Analogy:** `candidates()` is rebuilt on every call (2 373 strings for this repository) and every result is the same weight.
- **Where:** `viewer/js/main.js:1349` `setupPalette` · `viewer/js/palette.js` (`search` and item render)
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `todo`
- **Risk:** a localStorage list keyed by repo, following the guarded-storage pattern in `viewer/js/notes.js:17`.

### Z-126 — A newcomer's path
- **Deepens:** What would a newcomer be confused by, and where do they start?
- **Analogy:** the tour is a fixed circuit of every district; a newcomer's path is entry points → downtown → foundations → the top three hotspots.
- **Where:** `viewer/js/tour.js:397` `Tour` · `viewer/js/tour.js:418` `get stops` · `viewer/js/main.js:3070` (the `T` key)
- **Contract:** entry-point targeting needs a per-file flag — `blocked on Z-082`.
- **Size:** M · **Status:** `blocked on Z-082`
- **Risk:** README-derived captions are degenerate in both reference repositories (no district has its own README); the captions must degrade to counts with a reason, not to nothing.

### Z-127 — A before/after compare mode
- **Deepens:** What did this repository look like when I last built it?
- **Analogy:** the delta card, the census card and the baseline ghosts tell three versions of one story in three panels.
- **Where:** `viewer/js/main.js:2138` `applyView` + `viewer/js/city.js:1399` `_addBaselineGhosts` (which can also dim the present) fed by `manifest.delta` and `b.baselineHeight`
- **Contract:** `no contract change`.
- **Size:** M · **Status:** `todo`
- **Risk:** a second full-instance pass like `setTimeline` (`city.js:1646`); the LOD-follows-camera rebuild (`main.js:2193`) must survive it, and Z-072 must land first so the ghosts are not underground.

### Z-128 — Folder trajectory sparklines
- **Deepens:** Did this block double in a quarter, or was it always this big?
- **Analogy:** the census has 30 builds of totals but no folder has ever been plotted over time.
- **Where:** `analyzer/history.py:112` `summarize` (an additive `folders` key) → `viewer/js/inspector.js:903` `showDistrict` · `viewer/js/inspector.js:85` `sparkline`
- **Contract:** `blocked on Z-090` (`summary.folders`).
- **Size:** M · **Status:** `blocked on Z-090`
- **Risk:** `showRegion` currently renders two sections against `showDistrict`'s six; both need the trajectory before either is complete.

**Track G notes.** Track G is the largest in the file because the reader's path is where the tool is weakest: a query that cannot list its own results, a palette that cannot find a symbol, and no worklist. The internal ordering is by dependency on the manifest, not by value: Z-109, Z-110, Z-112, Z-114, Z-116 and Z-117 need nothing and can be one sitting by one agent (six HUD changes, no contract, no emit, no 3D); Z-111 needs Z-084's columns to be worth anything; Z-119/Z-121/Z-126/Z-128 are all `blocked on` a Track E item and must not be started early; Z-120 and Z-123 are the two that turn the tool from a browser into a teacher, and both need a stated weighting to be defensible. The cross-cutting risk for this track is silently truncating: Z-117 exists because every cap in the selection overlay is invisible, and Z-122 exists because the same is true of the degeneration rules — both are honesty work, not polish.

### Track H — HUD, accessibility, ergonomics

`viewer/css/hud.css` has zero `@media` rules, five `:focus-visible` rules for roughly sixty controls, and no `prefers-reduced-motion` anywhere. None of this is a city feature, and all of it decides whether the city's features are reachable.

### Z-129 — Generate `#filter-help` from the token tables
- **Deepens:** what can this filter actually say?
- **Analogy:** the help list is hand-written HTML that has already drifted — it is missing `zone:pain`, `zone:useless`, `trend>`, `impact>`, `name~`, and `is:soletenant`.
- **Where:** `viewer/index.html:64` `#filter-help` fed by `viewer/js/facets.js:14` `FLAG_BITS`, `:50` `DERIVED`, `:60` `NUMERIC` and the token table in `compileTerm`
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 4)`
- **Risk:** fail the self-test loudly if a token word is documented nowhere — documentation drift is how the `FLAG_BITS` mirror dies.

### Z-130 — A self-test check that every lens has an `<option>`
- **Deepens:** why is this lens painting with no key?
- **Analogy:** a lens added to `LENS_BANDS` but not to `#lens-select` paints with an empty key and no error.
- **Where:** `viewer/js/city.js:165` `LENS_BANDS` → `viewer/index.html:81` `#lens-select` · `viewer/js/main.js:1231` `renderLensKey`
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `todo`
- **Risk:** also covers `ARCHETYPE_COLORS` keys; `?selftest=1` must always open on `archetype` (`viewer/js/main.js:1853` `initialLens`) or the check has no lenses to compare.

### Z-131 — A real tablist: roving tabindex and arrow keys
- **Deepens:** none; three tabs that only respond to a mouse.
- **Analogy:** a door strip where only the middle door opens.
- **Where:** `viewer/index.html:39` `role="tablist"` → `viewer/js/main.js:1468` `selectGuideTab`
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 4)`
- **Risk:** `role="tabpanel"` needs `tabindex="0"` or Tab never reaches the panel content; `viewer/css/hud.css:157` already has a focus rule for the tab buttons.

### Z-132 — Focus management for the four modal surfaces
- **Deepens:** where am I, and how do I get back?
- **Analogy:** the palette focuses its input on open and only **blurs** on close, so focus lands on `<body>` and is never returned to the invoker.
- **Where:** `viewer/js/palette.js` `open()`/`close()` → `viewer/index.html:178` `#palette` (`role="dialog"`, no `aria-modal`) · `#cityhall` at `:128` · `#detail-overlay` at `:138` · `#inspector` at `:118`
- **Contract:** `no contract change`.
- **Size:** M · **Status:** `done (wave 4)`
- **Risk:** `body.hall-open` only sets `opacity: 0.25` on the guide and inspector, so a keyboard user tabs into an invisible panel — the fix is the `inert` attribute (note the word `inert` is already used as a *class* in `main.js`, which is a trap).

### Z-133 — `#lens-select` must stop the global key handler
- **Deepens:** none; typing `c` in a `<select>` opens City Hall, `t` starts the tour, `m` toggles the map.
- **Analogy:** every letter key on the keyboard is also a camera control.
- **Where:** `viewer/js/main.js:3017` the global `keydown` (the "am I typing?" guard covers `INPUT`/`TEXTAREA`, not `SELECT`) → `viewer/js/main.js:1770` `setupFilterAndLens`
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 4)`
- **Risk:** `#guide-lens` and both author pickers already stop propagation; the Filter tab's own control is the gap. Buttons need excluding too (`#guide-reset`, `#plan-toggle`, `#view-link`, the minimap controls, `#history-play`, `#tour-pause`).

### Z-134 — `aria-live` on the three status regions
- **Deepens:** what just changed, and how much of it is there?
- **Analogy:** `#filter-summary` changes on every keystroke, `#time-out` on every slider tick, `#history-out` on every scrub — none announced.
- **Where:** `viewer/index.html:79` `#filter-summary` · `:188` `#prompt` · `:155` `#tour-caption`
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 4)`
- **Risk:** `setPrompt` and `setTourPrompt` (`viewer/js/main.js:1546`, `:1559`) write `innerHTML`; a live region must be `aria-live="polite"` with a text-only update or a screen reader reads markup.

### Z-135 — `prefers-reduced-motion`
- **Deepens:** none; a reader who gets motion-sickness cannot use the tour.
- **Analogy:** `viewer/css/hud.css` has zero `@media` rules, so the spinner spins, the beacons blink, the History slider animates for 12 seconds and the tour flies.
- **Where:** `viewer/css/hud.css` (whole file) · `viewer/js/main.js:2065` `toggleHistoryPlayback` · `viewer/js/parts/beacons.js` (`beaconTiers`, the only pulsing geometry)
- **Contract:** `no contract change`.
- **Size:** M · **Status:** `done (wave 4)`
- **Risk:** the tour must **cut** rather than fly, which interacts with `tour-no-jumps` (Z-158).

### Z-136 — A colour-vision-safe mode behind one switch
- **Deepens:** which of these two coloured things is the one I am looking for?
- **Analogy:** six relationship hues, twelve health hues and a four-step flood ramp are all hue-only distinctions.
- **Where:** `viewer/js/selection.js:34` `LINK_COLOURS` · `viewer/js/city.js:140` `HEALTH_COLOURS` · `viewer/js/city.js:435` `lensColour`
- **Contract:** `no contract change`.
- **Size:** M · **Status:** `todo`
- **Risk:** the single switch must live inside one function so the city and the minimap stay in step, and hidden-coupling arcs must differ by **shape** as well as hue; `GROUND_LIFT` still applies to the flood discs.

### Z-137 — Export the link colours instead of duplicating them
- **Deepens:** why is the minimap's blue not the selection's blue?
- **Analogy:** `viewer/js/minimap.js:448` hard-codes `#4da3ff` / `#ff3b30` and carries its own selection/match/note hexes.
- **Where:** `viewer/js/minimap.js:448` → `viewer/js/selection.js:34` `LINK_COLOURS`
- **Contract:** `no contract change`.
- **Size:** XS · **Status:** `done (wave 4)`
- **Risk:** the `lensColour` single-source law in spirit; `viewer/js/minimap.js:25` carries its own literals too.

### Z-138 — Add the missing `.g-highlight.active` rule
- **Deepens:** did my highlight actually do anything?
- **Analogy:** the class is toggled in JS and has **no** CSS rule anywhere in `hud.css` — the only feedback is the label text.
- **Where:** `viewer/js/main.js:515` `button.classList.toggle('active', active)` · `viewer/js/main.js:324` (the same toggle in `keyRow`) · `viewer/css/hud.css` (zero occurrences of `g-highlight`)
- **Contract:** `no contract change`.
- **Size:** XS · **Status:** `done (wave 4)`
- **Risk:** none; also add `aria-pressed` to that button, which currently has none.

### Z-139 — Label the guide's two count denominators
- **Deepens:** 412 — out of what, and out of which set?
- **Analogy:** `countFor` counts the whole repository; `renderLensKey` counts what is on screen; both appear in one panel as bare numbers.
- **Where:** `viewer/js/main.js:247` `countFor` · `viewer/js/main.js:1231` `renderLensKey` (band counts come from `context.resident`)
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 4)`
- **Risk:** `deeper-lenses-keyed` asserts the lens key sums to `context.resident.length` — keep the screen count, add the repository-wide line beside it.

### Z-140 — Fix the stale `.keys` help strip
- **Deepens:** which keys exist?
- **Analogy:** the strip omits `L` (panels), `R` (re-frame), `[`/`]` (floors) and `/` (go-to alias), and lists `E` twice with two meanings.
- **Where:** `viewer/index.html:224` `.keys` vs `viewer/js/main.js:3041-3114` the real handler
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `todo`
- **Risk:** generate it from the same table the handler uses, or it drifts again the moment a key is added.

### Z-141 — Give the minimap keyboard and ARIA
- **Deepens:** can I get to that folder without a mouse?
- **Analogy:** the canvas has no `tabindex`, no `role`, no `aria-label` and no text alternative; pan, zoom and frame-folder are all mouse-only.
- **Where:** `viewer/index.html:171` `#minimap-canvas` → `viewer/js/minimap.js:211-250` (the pointer handlers)
- **Contract:** `no contract change`.
- **Size:** M · **Status:** `done (wave 4)`
- **Risk:** the map is also the only place folder names appear next to geometry; a text alternative should be the district list, which already exists in City Hall.

### Z-142 — `aria-controls` on `#inspector-open-detail`
- **Deepens:** none; the button opens the overlay and says nothing about it.
- **Analogy:** one of five close buttons with a `title` and no accessible name.
- **Where:** `viewer/index.html:125` `#inspector-open-detail` → `viewer/js/main.js:1743` `setupDetailOverlay` · `viewer/index.html:119` `#inspector-close`
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 4)`
- **Risk:** `#inspector-close`, `#cityhall-close` and `#detail-overlay-close` are all `&times;` with `title="Close"` only; `title` is not a reliable accessible name.

### Z-143 — Remove the invalid `aria-pressed`
- **Deepens:** none; it is on a non-interactive `div`.
- **Analogy:** `row.setAttribute('aria-pressed', 'true')` on a row that is not a button is invalid ARIA and confuses the switch state of the row's actual `role="switch"` child.
- **Where:** `viewer/js/main.js:276` (in `keyRow`) · `viewer/js/main.js:453` (in `toggleRow`)
- **Contract:** `no contract change`.
- **Size:** XS · **Status:** `done (wave 4)`
- **Risk:** the self-test's `keys-inert-encodings` check asserts inert rows carry **no** `aria-pressed`; this is the same rule applied to enabled rows.

### Z-144 — A label for `#filter-input`
- **Deepens:** none; the query box has a placeholder and nothing else.
- **Analogy:** `#lens-select`, `#lens-author` and `#vault-passphrase` have `title` or placeholder only; `#guide-lens`, `#time`, `#lit` and `#history` are correctly labelled.
- **Where:** `viewer/index.html:63` `#filter-input` · `:81` `#lens-select` · `:112` `#lens-author`
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 4)`
- **Risk:** a visible `<label>` must not move the layout; the grid is `260 + 290 + 24 + 28` px minimum in `viewer/css/hud.css:37-46`.

### Z-145 — Focus-visible and contrast for every control
- **Deepens:** none; five controls have a focus ring out of roughly sixty.
- **Analogy:** `--ink-dim` on `--panel` and `.g-badge #7c8799` at 7.5 px both fall below 4.5:1.
- **Where:** `viewer/css/hud.css:100,157,196,265,645` (the five existing rules) and `:1-21` (the `:root` tokens)
- **Contract:** `no contract change`.
- **Size:** M · **Status:** `done (wave 4)`
- **Risk:** the `.chip` hairline is a documented, deliberate exception (`hud.css:490-498`); it must stay the exception and be documented as one.

### Z-146 — Narrow viewports
- **Deepens:** none; there is no responsive layout and no touch gesture.
- **Analogy:** on a phone the guide, inspector and minimap overlap and the whole fly/walk/orbit loop is keyboard+mouse only.
- **Where:** `viewer/css/hud.css:37-46` (the grid) · `:1000-1056` (the fixed 232 px minimap) · `viewer/js/minimap.js:37` (the one narrow-viewport adaptation)
- **Contract:** `no contract change`.
- **Size:** L · **Status:** `todo`
- **Risk:** the tool is keyboard-first by design and `README.md:851` documents a desktop workflow; this is a "should we" item, not a "clearly yes" one — see §7 for the part of it that is declined.

### Z-147 — One authoritative author picker
- **Deepens:** none; two territory pickers that must be kept in step by hand.
- **Analogy:** `#lens-author` and `#guide-lens-author` are populated separately and both offer `stats.authors.slice(0,60)` — author 61 is unreachable.
- **Where:** `viewer/js/main.js:1798` `authorSelects` / `syncAuthorSelects` · `viewer/index.html:53` `#guide-lens-author` · `:112` `#lens-author`
- **Contract:** `no contract change`.
- **Size:** S · **Status:** `done (wave 4)`
- **Risk:** the two lens selects are already one lens (`applyLens` keeps them, the key and the city in step); the author pickers have no such guarantee today.

### Z-148 — Region and folder notes
- **Deepens:** what did *I* conclude about this neighbourhood?
- **Analogy:** notes are keyed by file path only; a folder can carry none.
- **Where:** `viewer/js/notes.js:31` `Notes` (items keyed by file path at `notes.js:36`) → `viewer/js/inspector.js:903` `showDistrict`
- **Contract:** `no contract change` — notes are localStorage only and must never enter the manifest, or a locked city leaks them.
- **Size:** M · **Status:** `todo`
- **Risk:** keys currently leak the repo folder name and file count into localStorage (`notes.js`); key the new district notes by the string index, not by the path.

**Track H notes.** Track H is the smallest code track and the largest quality-of-life track; it is also the one with the least internal dependency, which makes it the natural place for a new contributor to start. The order is: the mechanical one-liners first (Z-137, Z-138, Z-143, Z-144, Z-142 — under an hour together), then the keyboard reachability work (Z-130, Z-131, Z-133, Z-140), then the modal and live-region discipline (Z-132, Z-134, Z-141), then the expensive perceptual work (Z-135, Z-136, Z-145, Z-146). Z-129 is in this track but is really a contract item — generating the help from the token tables is what stops the `FLAG_BITS` mirror from drifting, so it should land close to Z-157. One agent, one sitting: Z-137 + Z-138 + Z-143 + Z-144 + Z-147 — five small edits, no 3D, no emit, no contract.

### Track I — Verification, tests, CI, documentation

`.github/workflows/` contains one deploy-only workflow that runs no tests. Nothing mechanically enforces the emitter↔viewer contract, the 152 tests, the headless self-test, or the 60-draw-call gate.

### Z-149 — A CI test job
- **Deepens:** none; is the suite green?
- **Analogy:** a city with a building inspector who never visits.
- **Where:** `.github/workflows/pages-vllm.yml` (deploy-only) → new `.github/workflows/test.yml`
- **Contract:** `Tests-only`.
- **Size:** S · **Status:** `todo`
- **Risk:** the existing workflow builds on Python 3.12 while the local interpreter is 3.9 and the docs target 3.9 — the version actually exercised is untested; run both.

### Z-150 — A CI self-test job that filters the known-bad check
- **Deepens:** none; does the viewer still boot and still pass 100 checks?
- **Analogy:** the harness exists and is not run.
- **Where:** `.github/workflows/test.yml` → `python3 zion.py build . -o _city` → `python3 -m http.server` → `Chrome --headless=new --dump-dom "…/?selftest=1"` → parse `ZION_SELFTEST`
- **Contract:** `Tests-only`.
- **Size:** M · **Status:** `todo`
- **Risk:** `tour-no-jumps` fails headless on the **unmodified** tree (`CLAUDE.md:43`, virtual-time frame pacing); the job must filter exactly that check and nothing else, or a real regression hides behind a growing allowlist.

### Z-151 — A name-level `FLAG_BITS` ↔ `emit.py` mirror test
- **Deepens:** none; today only bit **positions** are compared, so swapping `clone`↔`hub` passes.
- **Analogy:** a legend whose swatches were reshuffled and whose names still match the drawing.
- **Where:** `tests/test_deeper.py:89` `test_viewer_flag_bits_mirror_emit` · `viewer/js/facets.js:14` `FLAG_BITS` · `analyzer/emit.py:967` `FLAG_*`
- **Contract:** `Tests-only`.
- **Size:** S · **Status:** `partial — `MirrorTests` names `bugprone`, `debt` and `codes` explicitly; `test_viewer_flag_bits_mirror_emit` still compares bit *positions* only, and nothing checks `FLAG_BITS2``
- **Risk:** `facets.js:40-41` has `codes` **and** `codeviolation` on the same bit 25; the name-level test must treat the second as an alias, not a missing name.

### Z-152 — A `LEGEND_KEYS` ↔ `LEGEND_SPEC` totality test
- **Deepens:** none; a legend entry with no guide row renders as `kind: null` with no count and the existing check still passes.
- **Analogy:** a switch on the guide that controls nothing, which the code already avoids by convention and not by construction.
- **Where:** `tests/test_third_layer.py:303` `test_viewer_flag_bits_and_legend_rows_match_the_emitter` · `viewer/js/main.js:173` `LEGEND_KEYS` · `analyzer/emit.py:34` `LEGEND_SPEC`
- **Contract:** `Tests-only`.
- **Size:** S · **Status:** `done (wave 5)`
- **Risk:** also assert that every `LEGEND_KEYS.query` compiles through `viewer/js/facets.js:92` `compileTerm` — a dead query word is the same bug as a dead switch.

### Z-153 — A manifest round-trip test
- **Deepens:** none; every manifest field the viewer reads is accessed by bare property and none of them is checked.
- **Analogy:** the viewer's whole vocabulary is undeclared; a rename 404s nothing and breaks everything.
- **Where:** `analyzer/emit.py:608` `build_manifest` vs every `manifest.*` / `source.manifest.*` access in `viewer/js/*.js` → `tests/test_emit.py`
- **Contract:** `Tests-only`.
- **Size:** M · **Status:** `todo`
- **Risk:** `viewer/js/minimap.js` and `viewer/js/detail.js` share ids with `viewer/index.html` — the test must distinguish the manifest contract from the DOM contract.

### Z-154 — `tests/test_grades.py`
- **Deepens:** none; grades are the one headline number with no dedicated test module.
- **Analogy:** the letter on the district gateboard is asserted only through other tests.
- **Where:** `analyzer/grades.py:94` `grade` · `:68` `letter` · `:144` `signals_of` · `:161` `at_baseline` → new `tests/test_grades.py`
- **Contract:** `Tests-only`.
- **Size:** M · **Status:** `done (wave 5)`
- **Risk:** `FILE_CAP`, the sqrt-of-lines weighting and the fixed cuts are all deliberate and documented in the module docstring; the tests must pin the *behaviour*, not re-derive the intent.

### Z-155 — A snapshot workflow with `ZION_UPDATE_GOLDEN=1`
- **Deepens:** none; today every expectation is an inline literal, so "a metric changed meaning" is a hunt.
- **Analogy:** a photographic record of the city at a known commit, reviewed as a diff.
- **Where:** new `tests/test_snapshot.py` + `tests/fixtures/golden/`, normalising floats, driven by `analyzer/emit.py:608` `build_manifest`
- **Contract:** `Tests-only`.
- **Size:** L · **Status:** `todo`
- **Risk:** `tests/test_emit.py::test_geometry_is_byte_identical_and_payloads_are_not` compares two builds of the same commit — a differential, not a snapshot; the two must not be confused.

### Z-156 — A stdlib JavaScript syntax validator
- **Deepens:** none; there is no `node` on this machine and no lint of any kind for ~490 KB of viewer JS.
- **Analogy:** a typo in a module name is a 404 at boot, found only when the page goes blank.
- **Where:** `viewer/js/**/*.js` (23 modules) → new `tests/test_viewer_modules.py`
- **Contract:** `Tests-only`.
- **Size:** M · **Status:** `todo`
- **Risk:** pure stdlib means this cannot be a real parser; the achievable version is (a) resolve every relative `import … from './x.js'` and assert the target file exists and exports the named symbols, and (b) run `node --check` when node *is* on PATH (CI has it).

### Z-157 — An accessibility smoke test in the harness
- **Deepens:** none; contrast is the one property none of the 100 checks measures.
- **Analogy:** the city is navigable and unlabelled.
- **Where:** `viewer/js/main.js:3422` `runSelfTest` (~8 new checks) plus a pure-stdlib `html.parser` pass over `viewer/index.html` + `viewer/detail.html`
- **Contract:** `Tests-only`.
- **Size:** M · **Status:** `todo`
- **Risk:** the two halves must agree — the browser checks can see computed styles, the `html.parser` checks can see structure; neither can see contrast reliably alone.

### Z-158 — Pin the self-test's expected check set and total
- **Deepens:** none; a deleted check is a smaller green number, not a failure.
- **Analogy:** `reportSelfTest` writes `ZION_SELFTEST {…}` after every check so a hang still leaves partial verdicts — but nothing says how many there should be.
- **Where:** `viewer/js/main.js:3401` `reportSelfTest` → new `tests/fixtures/selftest-checks.json` and an `expected: <n>` field in the payload
- **Contract:** `Tests-only`.
- **Size:** S · **Status:** `todo`
- **Risk:** **expect `total: 100` on a plain city**; the count must be derived from the encrypted/plain split (the 8 vault checks only run when `meta.encrypted`), and `tour-no-jumps` must be recorded as a known failure rather than excluded.

### Z-159 — CLI tests for `stats`, `bench run`, `serve` and the untested flags
- **Deepens:** none; `cmd_stats` has no test at all and `serve` is never invoked by any test.
- **Analogy:** the gatehouse door is the one nobody ever locks.
- **Where:** `zion.py:86` `cmd_stats` · `zion.py:346` `cmd_bench` · `zion.py:291` `cmd_serve` · `zion.py:369-376` the common flags → new `tests/test_cli.py`
- **Contract:** `Tests-only`.
- **Size:** M · **Status:** `todo`
- **Risk:** `tests/test_insights.py` already shells out to `zion.py report` and asserts exact stdout fragments, so this module must follow the same convention rather than invent one.

### Z-160 — The single-fixture blind spots
- **Deepens:** what happens on a repository that is not like the fixture?
- **Analogy:** every test in the suite runs against one 11-file repository plus hand-written micro-repos.
- **Where:** `tests/fixtures/tiny-repo/` → new cases in `tests/test_walk.py` and a new `tests/test_history.py`
- **Contract:** `Tests-only`.
- **Size:** M · **Status:** `todo`
- **Risk:** the specific holes are: no-git through the **full** `build`/`serve` path (not just the walker), an empty repository, CRLF, non-UTF-8 filenames (see Z-064), unicode/emoji paths, a file > 100 MB, a submodule, a symlink and a symlink loop, `.gitignore` **negation**, and files with no extension.

### Z-161 — A data-format specification
- **Deepens:** what exactly is in `city.json`?
- **Analogy:** eight artefacts with hand-maintained formats and no schema.
- **Where:** `analyzer/emit.py` — `city.json`, `index.json`, `imports.json`, `bridges.json`, `summary.json`, `census.json`, `strings.bin`, `ext.bin`, `f/<id>.json`
- **Contract:** documents the contract; does not change it.
- **Size:** L · **Status:** `todo`
- **Risk:** the append-only invariants for index columns and `FLAG_*` bits — the ones that break silently — currently live only in `CLAUDE.md`, which is written for agents, not users.

### Z-162 — A `.zion/rules.json` reference page
- **Deepens:** what rules must this code obey, and who set them?
- **Analogy:** a zoning map with no legend.
- **Where:** `analyzer/architecture.py:163` `load_rules` / `:180` `_RuleSet` (the `layers`/`forbid` parser) and `:206` `_apply_codes` (`max_loc`, `max_fanout`, `max_fanin`, `max_cx`, `max_floors`, `max_debt`)
- **Contract:** `Tests-only` (documentation).
- **Size:** M · **Status:** `todo`
- **Risk:** must state override precedence (later entry wins, limit by limit), what "a file" means for matching, and that tests and vendored code are exempt; also document the **new** `zones` key from Z-067 in the same page.

### Z-163 — A glossary
- **Deepens:** what are districts, boroughs, regions, plinths, mayors, silos, ruins and pennants?
- **Analogy:** the word "city" alone means at least five different things in this project.
- **Where:** `README.md` §"The legend" (which defines each form in passing) → new `docs/GLOSSARY.md`
- **Contract:** `Tests-only`.
- **Size:** S · **Status:** `todo`
- **Risk:** the terms must be the ones the code uses: city / build / locked city / single-file city / deployed demo city are five different nouns today.

### Z-164 — Document the URL-parameter surface
- **Deepens:** how do I reproduce exactly what you are looking at?
- **Analogy:** the parameters are split across three files with no single list.
- **Where:** `?selftest=1`, `&rawkey=`, `?bench=1`, `?maxres=`, `?shadows=0`, `?capture`, `?hold=…`, the `#<hash>` saved view, `?hold=tour-no-jumps` (a *check* name, not a parameter) — spread across `CLAUDE.md:36`, `README.md`, `bench/results.md`, and `viewer/js/main.js:60-99`
- **Contract:** `Tests-only`.
- **Size:** S · **Status:** `done (wave 5)`
- **Risk:** the saved-view hash is **ignored** when `?selftest=1` is set (`viewer/js/main.js:5017`) and the lens is forced to `archetype` — both are documented behaviour and must be documented.

### Z-165 — A LICENSE file
- **Deepens:** may I use this?
- **Analogy:** a repository whose own legend treats licences as first-class signal has none.
- **Where:** repo root; `CODEOWNERS_PATHS` already looks for one, and the filter chips list `LICENSE` as a special name
- **Contract:** `Tests-only`.
- **Size:** S · **Status:** `todo`
- **Risk:** the choice is the author's, not this document's — this item exists so it is not forgotten.

### Z-166 — A "limits of this build" section
- **Deepens:** what should I not expect?
- **Analogy:** every city has a wall; the wall should be labelled, not discovered.
- **Where:** `README.md` §"Assumptions and limits" (four items today) — it omits the ~41 s build at 50 k files, the `--single-file` refusal above 5000 buildings, that the output city is roughly the size of the repository it describes, that the History slider is hidden for short histories, and that the monthly burn colour is skipped below ~45 days
- **Contract:** `Tests-only`.
- **Size:** S · **Status:** `done (wave 5)`
- **Risk:** none; the omitted items are all observable and all already true.

### Z-167 — Screenshot coverage for the newer features
- **Deepens:** none; for a tool whose entire argument is visual legibility, the documentation is almost entirely non-visual.
- **Analogy:** two images of one old city, and none of the City Guide, Health tab, Filter tab, plan view, minimap, encrypted city, A/I chart, flood map, clone arcs, census sparklines, grades, detail window or tour.
- **Where:** `sample-zion.png`, `sample-zion.gif` → `tests/capture.py` / `tests/capture_hall.py` (`?hold=` states already exist for interior, hall, tour, district, hover, walk)
- **Contract:** `Tests-only`.
- **Size:** M · **Status:** `todo`
- **Risk:** the capture tools are developer scripts that assert nothing and are not collected by `test_*.py` discovery; the images are documentation, not tests — do not add them to the suite as gates.

### Z-168 — A contrast audit, scripted
- **Deepens:** none; `README.md:855` names contrast as the one property nothing measures.
- **Analogy:** the whole token set in `viewer/css/hud.css:1-21` measured against its declared background.
- **Where:** `viewer/css/hud.css` → new `tests/test_css_contrast.py` (pure stdlib, ~80 lines)
- **Contract:** `Tests-only`.
- **Size:** M · **Status:** `todo`
- **Risk:** the `.chip` hairline is a documented exception; the test must encode the exception rather than delete it.

### Z-169 — Structural a11y on the static HUD, without a browser
- **Deepens:** none; no axe, no Lighthouse, no focus-order test anywhere in the suite.
- **Analogy:** parsing `index.html` with `html.parser` and asserting that every button has a name, every control has a label, no id is duplicated and `lang` is set.
- **Where:** `viewer/index.html` + `viewer/detail.html` → new `tests/test_html_a11y.py`
- **Contract:** `Tests-only`.
- **Size:** M · **Status:** `todo`
- **Risk:** `detail.html` shares ids with the in-page overlay (`#detail-title`, `#detail-body`, `#detail-vault`) — a hard constraint the test must encode, not trip over.

### Z-170 — A performance baseline instead of a single constant
- **Deepens:** has the city got slower?
- **Analogy:** `drawCalls <= 60` is the only automated perf gate; the 50 000-file numbers in `bench/results.md` are hand-committed prose.
- **Where:** `viewer/js/main.js:4705` `draw-calls` · `viewer/js/main.js:3232` `runBench` → `bench/baseline.json`
- **Contract:** `Tests-only`.
- **Size:** M · **Status:** `todo`
- **Risk:** `runBench` deliberately returns `null` for every timing under `--virtual-time-budget`; a real-clock mode needs `tests/capture.py`'s CDP session, which waits on wall-clock time, and that is a separate item (L).

### Z-171 — Subprocess timeouts and a `git` preflight
- **Deepens:** none; a hung `git` hangs the suite indefinitely.
- **Analogy:** a surveyor's field call with no timeout and no map check.
- **Where:** `tests/support.py::_run` (every `subprocess.run`) and the two `zion.py` invocations in `tests/test_insights.py` → `setUpModule` guard
- **Contract:** `Tests-only`.
- **Size:** S · **Status:** `todo`
- **Risk:** `tests/support.py:29-30` `DEMO_SMALL`/`DEMO_LARGE` are dead absolute paths to another machine's disk and one test imports one for a `# noqa` side effect; remove them in the same commit.

### Z-172 — Share the expensive fixture repositories
- **Deepens:** none; `test_deeper._history_repo()` builds 40 commits (80 git spawns) three separate times.
- **Analogy:** rebuilding the same reference city for every inspection.
- **Where:** `tests/test_deeper.py` (`_history_repo` used by three tests) · `tests/test_health.py` (`_repo`, seven commits, used by four) → `setUpClass` caching into a class-level temp dir
- **Contract:** `Tests-only`.
- **Size:** S · **Status:** `todo`
- **Risk:** the suite is git-subprocess-bound (~500–700 commits, ~1 000–1 400 process spawns); this is the single biggest wall-clock win available and it changes no assertion.

### Z-173 — A `--fail-on` table-driven test for every documented gate
- **Deepens:** none; 13 conditions plus `<signal>-up` and `new-<signal>` are documented and about half are exercised.
- **Analogy:** a gate with no test is a gate that has never been opened.
- **Where:** `analyzer/report.py:260` `evaluate_gates` · `zion.py:411-413` the documented condition list → table-driven test in `tests/test_cli.py`
- **Contract:** `Tests-only`.
- **Size:** M · **Status:** `todo`
- **Risk:** a condition needing a baseline with no baseline must report "not evaluated", never "passed"; the test must assert `gate.unevaluated` as well as `gate.failures`.

### Z-174 — Reconcile the two line-count conventions in the docs
- **Deepens:** none; `bench/results.md` reports logical lines and the README reports physical lines in the same context, with no labels.
- **Analogy:** two rulers, both correct, both unlabelled.
- **Where:** `bench/results.md` (2 562 / 155 157 logical) vs `README.md` §"How it is verified" (3 066 / 152 491 physical)
- **Contract:** `Tests-only`.
- **Size:** S · **Status:** `done (wave 5)`
- **Risk:** building height is logical lines by invariant (`CLAUDE.md:138`); the docs must never imply the physical number drives anything.

### Z-175 — Retire the duplicate numbering in the roadmap
- **Deepens:** none; two live backlog lists contain the same items under different numbers.
- **Analogy:** the same block numbered twice on two survey sheets.
- **Where:** `docs/VISUALIZATION_ROADMAP.md` §"Suggestions not yet built" (items 1–8 map onto F–K items) vs §"Suggested next, by theme" (the F–K list)
- **Contract:** `Tests-only`.
- **Size:** S · **Status:** `todo`
- **Risk:** this file becomes the answer; the roadmap should point at it and stop carrying a second list.

**Track I notes.** Track I has the highest leverage per line of any track here, because the contract tests it contains are the things that stop every other item from silently breaking something. Order it in three bands: the free correctness band (Z-151, Z-152, Z-158, Z-171, Z-172, Z-174 — six small edits that tighten the suite and cost nothing), the contract band (Z-149, Z-150, Z-153, Z-159, Z-173 — these need CI to exist first, so Z-149 is genuinely first), and the expensive band (Z-155, Z-156, Z-161, Z-162 — multi-day, and Z-156's pure-stdlib JS validator is a scoping decision that should be made explicitly rather than discovered). Z-149 and Z-150 together are what make every other track's "**Size:** M" claim checkable. One agent, one sitting: Z-151 + Z-152 + Z-158 + Z-172 — four test-only changes, no production code touched.

---

## 3. Waves

Five waves, ordered so that each one's tests exist before the next one's code lands, and so that no two items in the same wave touch the same single-owner file.

**Single-owner files — never edit two of these concurrently within a wave:**

| file | why it is single-owner |
|---|---|
| `analyzer/emit.py` | the whole contract surface: `LEGEND_SPEC`, `enable_map`, `FLAG_*`, `INDEX_COLUMNS`, `_building_record`, the manifest, the chunks |
| `analyzer/layout.py` | the ground plan; every change moves district rectangles |
| `analyzer/architecture.py` | rules, codes, zones, coupling; reads the rules file |
| `viewer/js/main.js` | the orchestrator: the HUD, the lens, the filter, the self-test, the key handler |
| `viewer/js/city.js` | the instancing, LOD and prop layer; every new form lands here |
| `viewer/index.html` | the DOM ids every other viewer file queries |
| `viewer/css/hud.css` | the token set and every layout rule |
| `viewer/js/facets.js` | `FLAG_BITS`, `NUMERIC`, `DERIVED`, `compileTerm`, `runQuery` |
| `viewer/js/inspector.js` | the explaining report; every new field surfaces here |
| `tests/test_emit.py` | the emitter contract tests; any `INDEX_COLUMNS` or `LEGEND_SPEC` change rewrites its suffix assertions |

**Free files** (no listed owner): `analyzer/metrics.py`, `health.py`, `grades.py`, `history.py`, `crypto.py`, `walk.py`, `gitmeta.py`, `deps.py`, `owners.py`, `testmap.py`, `clones.py`, `report.py`, `analyzer/parse/*.py`, `viewer/js/selection.js`, `minimap.js`, `palette.js`, `labels.js`, `notes.js`, `views.js`, `facade.js`, `interior.js`, `tour.js`, `cameras.js`, `loader.js`, `stream.js`, `shapes.js`, `primitives.js`, `viewer/js/parts/*.js`, `zion.py`, `tests/test_*.py` other than `test_emit.py`, `docs/*`.

### W1 — Analyzer-only correctness and new signals

*Z-001 … Z-058, Z-063, Z-064.* No emit-contract change, no viewer change, no layout change. Ships as analyzer patches plus tests. Sequenced so the honesty items land before the signals that would otherwise be built on a lying counter.

- Owner-exclusive in W1: `analyzer/emit.py` is **free** (no item in W1 changes the contract); `analyzer/layout.py`, `analyzer/architecture.py`, `viewer/**`, `tests/test_emit.py` are all free.
- Waves inside W1: **W1a** the deletions and truth fixes (Z-006, Z-007, Z-010, Z-011, Z-021, Z-022, Z-024, Z-046, Z-048, Z-051, Z-053, Z-054, Z-055, Z-063) · **W1b** the signal work (Z-025, Z-026, Z-027, Z-028, Z-029, Z-030, Z-031, Z-032, Z-036, Z-037, Z-039, Z-040, Z-041, Z-042, Z-043, Z-044) · **W1c** the multi-day work (Z-033, Z-034, Z-045, Z-047, Z-049, Z-050, Z-052, Z-056, Z-057, Z-058, Z-064).
- Gates: W1c cannot start until W1a is merged, because Z-034 (secrets) and Z-050 (bitsets) both read the counter that Z-001 settles.

### W2 — Ground plan and contract

*Z-008, Z-059 … Z-098.* The first wave that touches `emit.py`, `layout.py` and `architecture.py`. **Z-082 lands first**, before any item in Tracks D, E, F or G that needs a bit.

- Owner-exclusive in W2: `analyzer/emit.py`, `analyzer/layout.py`, `analyzer/architecture.py` and `tests/test_emit.py` are each touched by several items — these four files are serialised within the wave, and no two of those items may be in flight together.
- Free within W2: every viewer file listed above, plus the whole analyzer except the three named.
- Order: Z-082 → Z-059/Z-060/Z-061 (the security cluster, one PR) → Z-083, Z-084, Z-085, Z-086, Z-089, Z-090, Z-091, Z-092, Z-093, Z-094 → Z-065 … Z-081 → Z-095, Z-096, Z-097, Z-102 (which need nothing and can run in parallel with each other).

### W3 — Viewer storytelling and finding

*Z-099 … Z-132.* `viewer/js/main.js` and `viewer/js/city.js` are each edited by many items and are serialised within the wave; `viewer/js/facets.js`, `viewer/js/selection.js` and `viewer/js/inspector.js` can run in parallel with them.

- W3a needs nothing and is entirely parallel: Z-109, Z-110, Z-112, Z-114, Z-115, Z-116, Z-117, Z-118, Z-124, Z-125, Z-137, Z-138, Z-143, Z-144, Z-147 (`main.js` items serialised among themselves, everything else parallel).
- W3b is the 3D track: Z-095 … Z-108, all serialised through `city.js`.
- W3c is the reader's path: Z-099, Z-111, Z-113, Z-120, Z-122, Z-123, Z-127, Z-128.
- Gate: every `blocked on Z-0NN` item resolves in W2.

### W4 — HUD, accessibility, ergonomics

*Z-129 … Z-136, Z-139 … Z-142, Z-145, Z-146, Z-148.* Touches `viewer/index.html`, `viewer/css/hud.css` and `viewer/js/main.js`. The three are serialised within the wave; `viewer/js/palette.js`, `minimap.js`, `notes.js` are free.

- W4a (mechanical, one sitting): Z-137, Z-138, Z-143, Z-144, Z-147, Z-140, Z-142.
- W4b (keyboard reachability): Z-130, Z-131, Z-133, Z-141.
- W4c (modal and live regions): Z-132, Z-134, Z-148.
- W4d (perceptual): Z-129, Z-135, Z-136, Z-139, Z-145, Z-146.
- Note: W4 depends on W3 only for `main.js` merge order, not for content — it can start in parallel with W3 if `main.js` is reserved by one of them.

### W5 — Verification, CI, documentation

*Z-149 … Z-175.* Runs in parallel with everything above; `tests/test_emit.py` is the only listed owner it touches, and only via Z-153, Z-154-adjacent additions.

- W5a: Z-149, then Z-150, Z-153, Z-159, Z-173.
- W5b: Z-151, Z-152, Z-158, Z-171, Z-172, Z-174.
- W5c: Z-155, Z-156, Z-157, Z-168, Z-169, Z-170.
- W5d (documentation, no code): Z-012, Z-013, Z-014, Z-015, Z-016, Z-017, Z-161, Z-162, Z-163, Z-164, Z-165, Z-166, Z-167, Z-175.
- Gate: Z-149 must land before any of the rest is worth having.

---

## 4. Verification playbook

Copy-pasteable. `TMP=/var/folders/l0/gn7dj92d4qxggm9b2x9cgn440000gn/T/kilo`. `CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"`. Port **8815** for a plain city; `8816` for the locked one. Never build into the repo — `out/` is gitignored, but a default `build` writes there.

### 4.1 The suite

```bash
cd /Users/pvrun/Desktop/Denim/git/zion
time python3 -m unittest discover -s tests -p 'test_*.py' -v 2>&1 | tail -n 40
python3 -m unittest tests.test_layout                                   # one module
python3 -m unittest tests.test_golden.GoldenCityTests.test_shape_is_known  # one test
git status --porcelain          # MUST be empty afterwards: analyzer/ never writes into the analyzed repo
```

Baseline today: **152 tests, OK, ~37 s.** `tests/capture.py` and `tests/capture_hall.py` are developer tools and are **not** collected by `test_*.py` discovery.

### 4.2 Build and serve a plain city

```bash
cd /Users/pvrun/Desktop/Denim/git/zion
OUT=$TMP/zion-city
python3 zion.py build . -o "$OUT"
python3 -m http.server 8815 --directory "$OUT" &
curl -s http://127.0.0.1:8815/city.json | head -c 300
```

`file://` will not work — the viewer needs `fetch()` and ES modules over http. `python3 zion.py serve . -o "$OUT" --port 8810` is the repo's own server; it rebuilds **only if** `city.json` is absent and defaults `-o` to `~/.cache/zion/<slug>-<sha10>`, so always pass `-o "$OUT"`.

### 4.3 The headless self-test

```bash
"$CHROME" --headless=new --no-sandbox --enable-unsafe-swiftshader \
  --virtual-time-budget=60000 --dump-dom "http://127.0.0.1:8815/?selftest=1" \
  > "$TMP/selftest.html" 2>"$TMP/selftest.err"

grep -o 'ZION_SELFTEST .*' "$TMP/selftest.html" | head -1 \
  | cut -c14- | python3 -m json.tool | head -n 200
grep -o '"ok":[a-z]*' "$TMP/selftest.html" | head -1
```

- `--enable-unsafe-swiftshader` is **mandatory**. Without it Chrome reports `NO_WEBGL` and renders nothing.
- `--virtual-time-budget` is what makes the process terminate: `main.js` ends in a top-level `await boot()`, so the `load` event waits for `runSelfTest()`.
- **Expect `total: 100` on a plain city**, and expect **`tour-no-jumps` to be the single failure**. That check fails headless on the **unmodified** tree — virtual-time frame pacing — and `CLAUDE.md:43` documents it. It is **not** a regression; do not "fix" it and do not add it to an allowlist that grows.
- The JSON appears twice: in `<pre id="selftest">` and in `document.title`.
- Other parameters: `?bench=1` → `<pre id="bench">ZION_BENCH {…}`; `?shadows=0`; `?maxres=N`; `?capture`; `?hold=interior|hall|tour|district|hover|walk` for screenshots; `#<hash>` saved views (ignored when `?selftest=1`, which always opens on the `archetype` lens).

### 4.4 Encrypted city

```bash
ZION_PASSPHRASE='correct horse battery staple' python3 zion.py build . -o "$TMP/zion-locked" --encrypt
RAWKEY=$(python3 - "$TMP/zion-locked" <<'PY'
import base64, json, sys
from analyzer.crypto import derive_key
meta = json.load(open(sys.argv[1] + "/city.json"))["crypto"]
k = derive_key("correct horse battery staple", base64.b64decode(meta["salt"]), meta["iterations"])
print(base64.urlsafe_b64encode(k).decode().rstrip("="))
PY
)
python3 -m http.server 8816 --directory "$TMP/zion-locked" &
"$CHROME" --headless=new --no-sandbox --enable-unsafe-swiftshader \
  --virtual-time-budget=90000 --dump-dom \
  "http://127.0.0.1:8816/?selftest=1&rawkey=$RAWKEY" | grep -o 'ZION_SELFTEST .*' | head -1
```

Expect `total: 108` and the eight `vault-*` checks green. `&pass=` is the user path but is **not** headless-safe: the 310 000-iteration PBKDF2 never settles under the virtual clock.

### 4.5 Playwright MCP (preferred for interactive checks)

```bash
# with 8815 already serving
```

- `browser_navigate` → `http://127.0.0.1:8815/?selftest=1`
- `browser_evaluate` → `document.getElementById('selftest').textContent`
- `browser_take_screenshot` → a path under `$TMP`

Chromium is available; **firefox and webkit are not.** The MCP launches chromium **without** `--enable-unsafe-swiftshader`, so if the `webgl` check comes back false or the canvas is blank, that is the cause — fall back to §4.3 for the WebGL-dependent checks. `.gitignore` already reserves `.playwright-mcp/` for its output.

### 4.6 Screenshots via the repo's own CDP tools

`websocket-client` is installed for `/usr/bin/python3`; both scripts already pass `--enable-unsafe-swiftshader` and clean up their temp profile in a `finally`.

```bash
cd /Users/pvrun/Desktop/Denim/git/zion
python3 tests/capture.py --url http://127.0.0.1:8815/ --out "$TMP/hud.png" --js
python3 tests/capture.py --url http://127.0.0.1:8815/ --out "$TMP/district.png" --js --district
python3 tests/capture.py --url http://127.0.0.1:8815/ --out "$TMP/night.png" --night --rotate -0.9
python3 tests/capture_hall.py --url http://127.0.0.1:8815/ --out "$TMP/hall.png"
```

Flags: `--width/--height/--scale/--settle/--timeout`; `capture.py` also takes `--rotate <rad>`, `--night`, `--js`. Chrome's own `--screenshot` **cannot** work here because the perpetual `requestAnimationFrame` loop never lets `--virtual-time-budget` expire — which is why these drive CDP and wait on wall-clock time instead.

### 4.7 Cleanup

```bash
kill %1 %2 %3 2>/dev/null
for p in 8810 8815 8816 8817; do lsof -ti:$p | xargs kill 2>/dev/null; done
rm -rf "$TMP"/zion-city "$TMP"/zion-locked "$TMP"/zion50k "$TMP"/*.png "$TMP"/*.html
```

---

## 5. The emit contract

Everything a new signal must extend. This section is the normative copy; `CLAUDE.md` is the short version and `docs/FEATURE_IMPROVEMENTS.md` wins where they disagree.

### 5.1 `LEGEND_SPEC` — 49 rows, display order

`analyzer/emit.py:34`. Format `(id, label, unit, group, description)`. Emitted as `{id, label, unit, group, description, enabled}`. **Labels and descriptions are literal strings, never interned** — a locked city's guide must stay readable.

Groups: Size & shape (height, footprint, floors, lit_windows) · Ground (district_area, roads, regions) · Construction & time (new_construction, churn, heat, weathering, delta, timeline) · People (author_tint, sole_tenant, codeowners, experts, teams) · Civic (town_hall, parks, silos, monuments, downtown, skybridges) · Health (hotspots, oversized, orphans, cycles, knowledge, untested, complexity, debt, codes, bugprone, defects, grades) · Structure (imports, instability, violations, district_coupling, impact, main_sequence, externals, hubs, hidden_coupling, clones, abstractness, plan_flows).

**Adding a legend entry requires all four of:** (1) the `LEGEND_SPEC` row; (2) an `enable_map` entry at `analyzer/emit.py:625`, or an entry in the explicit `ALWAYS_ON` set Z-009 introduces; (3) a `LEGEND_KEYS` row at `viewer/js/main.js:173`, regex-checked by `tests/test_third_layer.py:303`; (4) geometry that respects the gate. An entry with no separate layer is shown with an "always" badge, **never** as a dead switch.

### 5.2 `FLAG_*` bits — `index.json` `flags` column

`analyzer/emit.py:967`–`997`. **Append-only.** Mirrored by hand in `viewer/js/facets.js:14` `FLAG_BITS`.

| bit | constant | bit | constant |
|---|---|---|---|
| 0 | `FLAG_IS_TEST` | 16 | `FLAG_UNTESTED_RISK` |
| 1 | `FLAG_IS_DOC` | 17 | `FLAG_DRIFT` |
| 2 | `FLAG_IS_BINARY` | 18 | `FLAG_ADDED` |
| 3 | `FLAG_IS_RUIN` | 19 | `FLAG_GROWN` |
| 4 | `FLAG_IS_DATA` | 20 | `FLAG_SHRUNK` |
| 5 | `FLAG_TOP_CHURN` | 21 | `FLAG_BRACED` |
| 6 | `FLAG_IS_NEW` | 22 | `FLAG_UNOWNED` |
| 7 | `FLAG_IS_DOWNTOWN` | 23 | `FLAG_BUGPRONE` |
| 8 | `FLAG_SOLE_TENANT` | 24 | `FLAG_DEBT` |
| 9 | `FLAG_HOTSPOT` | 25 | `FLAG_CODES` (viewer also exposes the alias `codeviolation`) |
| 10 | `FLAG_OVERSIZED` | 26 | `FLAG_DEFECT` |
| 11 | `FLAG_ORPHAN` | 27 | `FLAG_RISING` |
| 12 | `FLAG_CYCLE` | 28 | `FLAG_HUB` |
| 13 | `FLAG_KNOWLEDGE` | 29 | `FLAG_CLONE` |
| 14 | `FLAG_VIOLATION` | 30 | `FLAG_HIDDEN_COUPLING` |
| 15 | `FLAG_UNTESTED` | **31** | **unusable in JS — `1 << 31 === -2147483648`** |

**The next flag needs `flags2` (Z-082).** `tests/test_deeper.py:89` compares only *bit positions*, so it would pass for a bad 31.

### 5.3 `INDEX_COLUMNS` — append-only

`analyzer/emit.py:1002`. Current 21, in this exact order:

```
id  district  archetype  language  ext  name  flags  loc  age  heat  path
owner  cx  fanin  fanout  delta  impact  fixes  trend  debt  depth
```

- `archetype` is a **string** per row, not an ordinal — 50 k rows carry 50 k copies of `"tower"`.
- `depth` means **import depth**; `meta.districtDepth` means **folder depth** (Z-019).
- Order is pinned by `tests/test_third_layer.py` (`columns[-5:]`) and `tests/test_deeper.py` (`columns[-4:]`); appending widens both assertions in the same commit.
- `viewer/js/facets.js:60` `NUMERIC` reads by name; `viewer/js/facets.js:50` `DERIVED` maps the `is:` words.

### 5.4 Manifest top-level keys

`analyzer/emit.py:608` `build_manifest`:

```
format "zion-city"    version 1    crypto null|{…}    meta{generated, walker,
noiseExcluded, truncated, districtDepth, buildingCount, sourceMode, encrypted,
name(idx), historyDays, headTs}    flags{24 RepoFlags + notes(idx[])}
legend[{id,label,unit,group,description,enabled}]     bounds [x,y,w,h]
streets [[x,y,w,h,class]]           roads{names[4], widths[4]}
regions[{grade,score,gradeWhy,baselineGrade,baselineScore,id,key(idx),name(idx),
         level,parent(idx|-1),rect,districts,buildings,logicalLoc}]
review{17 id-lists + totals{22}}    dependencies|null{rules,rulesError,matrix,
         violatingPairs,coupling,violations}
mainSequence [[districtId,A,I,D,zone]]                externals|null{packages,total,
         undeclared,unused,manifests}
codesDeclared bool                  census [{headTs, totals}]
delta|null{baseline{generated,head[:12],headTs,label}, added, grown, shrunk,
         removed, removedCount, became{}, resolved{}, before{}, after{}}
codeowners idx|-1                  cityHall{centre,scale,plazaRadius,plaza,footprint}|null
camera{eye,target,fov,near,far}    districts[…]          stats{…}
grade{grade,score,gradeWhy,baselineGrade,baselineScore}
bridges "bridges.json"|null         imports "imports.json"|null
index "index.json"                  indexColumns [...]      extTable "ext.bin"
stringTable{count,bytes,encrypted}   ← second pass only
```

`districts[]` carries identity (`id, key, name, pathSegments, subfolders, rect`), counts (`buildings, weight, hasReadme, readmeRel, mayor, primaryLanguage, logicalLoc, documented, testFiles, dataFiles`), placement (`level, region`), seven health counters, `heat`, `isCbd`, `skyline{maxHeight,avgHeight,envelope}`, `chunk`, and everything `_district_extras` and `_grade_fields` produce. There is currently **no schema key** — Z-086 adds one.

### 5.5 Chunk — `d/<districtId:04d>.json`

**Two keys only:** `{"district": <int>, "buildings": [<_building_record>, …]}`, records sorted by path. One request per district; the viewer keeps only camera-resident ones.

### 5.6 The building record

`analyzer/emit.py:1039`. Roughly one hundred fields in these groups:

| group | fields |
|---|---|
| geometry | `id, x, y, width, depth, district, height, footprint, plate` |
| identity | `name, path, language, archetype` (interned except `archetype`) |
| size | `loc, physicalLines, bytes, floors, docRatio, lit, rows` |
| parse | `conf, parseConfidence` |
| flags | `isTest, isDoc, isBinary, isRuin, isNew, era` |
| time | `commits, churn, topChurn, recencyDays, ageDays, activity[24], heat` |
| centrality | `centrality, downtown, importInDegree` |
| people | `soleTenant, author, ownership, lastMessage, firstAuthor, lastAuthor, authorCount, busFactor, ownerAwayDays, ownerInactive, authorShares, experts, declaredOwners, ownerDrift, unowned` |
| health | `hotspot, hotspotRank, isHotspot, sizePct, oversized, longestFloor, orphan, knowledgeRisk, cycle, cycleSize` |
| structure | `importsOut, instability, violations, impact, impactFolders, importDepth` |
| tests | `testedBy[≤8 id], untested, untestedRisk, braced, braceComplexity` |
| delta | `delta, locDelta, baselineHeight, became[]` |
| defects | `fixCommits, revertCommits, fixRatio, bugprone` |
| debt | `debt, debtMarkers[[line, marker, textIdx|-1]]` |
| abstraction | `classes, abstractClasses` |
| trade | `packages[idx], codeViolations[idx]` |
| deeper | `isDefect, trend, risingHotspot, isHub, cloneOf[[id,ratio]], hiddenCoupling[[id,count]]` |
| files | `detail "f/<id>.json"`, `source "f/<id>.src"` or `""` |

Sentinels: `-1` = absent string index; `-1.0` / `-1` = unknown numeric; `""` = absent path.

### 5.7 The string table and the encryption scope

- `strings.bin` = `ZIONSTR1` | u32le count | repeat(u32le byteLength | utf-8) — `analyzer/emit.py:233`.
- **Everything human-readable is interned**: paths, names, languages, authors, mayor, the codeowners path, floor names and docs, debt-marker text, package names, removed-file names, `meta.name`, `stats.notes`. The two exceptions are **`LEGEND_SPEC` labels/descriptions** (schema, must be readable while locked) and **`flags.notes`** — which *are* interned, because they describe the repository.
- **`ext.bin` is a second, always-plaintext `ZIONSTR1` table of extensions only** (`analyzer/emit.py:1592`), so `ext:` filters work while locked. This is a deliberate, tested leak (Z-015).
- **Encrypted scope is exactly three globs:** `strings.bin`, `f/*.json`, `f/*.src` (`analyzer/crypto.py:155`). Everything else is plaintext: `city.json`, `d/*.json`, `index.json`, `imports.json`, `bridges.json`, `ext.bin`, `summary.json`, `summary.prev.json`, `census.json`. That list is a **declaration**, not an enforcement — Z-062 makes the caps visible, Z-089 makes the geometry tamper-evident.
- Frame: `ZIONENC1`(8) | iv(12) | ciphertext | tag(16); **AAD is the record id as written** (`f/12.json`, `strings.bin`).
- Key: `PBKDF2-HMAC-SHA256(passphrase, manifest.crypto.salt, crypto.iterations, 32)`, 310 000 iterations.
- **`summary.json` under `--encrypt` HMAC-keys the paths**, not the identity: `root` is an unsalted SHA-256 of the absolute path in **both** modes (Z-061).

### 5.8 The geometry-invariance rule

**Geometry must stay byte-identical between plain and encrypted builds.** Only labels and text change. `city.json` legitimately differs (`salt`, `meta.encrypted`, `stringTable`); `d/*.json` must not differ by a byte. No change to `crypto.py` may touch a coordinate, a size, or an id.

---

## 6. Invariants every item must respect

The `CLAUDE.md` rules, as a checklist. Every item's **Risk** line names the one it puts at risk; this is the full list.

1. **Height is logical source lines** (or logical rows for data files), never bytes on disk. Never reintroduce byte-size height.
2. **Degeneration rules stay in sync with what is disabled.** A legend entry turned off must also stop rendering its geometry — no cranes without churn eligibility.
3. **LOD is a function of the camera.** `refreshResident` (`viewer/js/main.js:2193`) must rebuild when the camera travels a fraction of `city.lodRadius`.
4. **Vertex colours are valid only on the detailed tier.** `farGeometry` has no colour attribute; a `vertexColors: true` material renders it black. Every near form is painted, and the paint shows only under the `archetype` lens.
5. **Drawn size is not measured size.** `LANDMARK_SCALE` enlarges a civic form; anything placed on it must be positioned from the scaled dimensions, while collision, hover and the detail report keep the real footprint.
6. **A new legend entry needs both a `LEGEND_SPEC` row and a `LEGEND_KEYS` row.** An entry with no separate layer shows an "always" badge, never a dead switch.
7. **`#guide-lens` and `#lens-select` are one lens**, kept in step with the key and the city; a fresh page opens on the saved lens or `language`; `?selftest=1` always opens on `archetype`.
8. **The city and the minimap colour through one function**, `viewer/js/city.js:435` `lensColour`. A new lens is added there, never copied into `minimap.js`.
9. **Relationships are drawn for the selection only.** Never draw every import or co-change edge at once.
10. **`index.json` columns and `FLAG_*` bits are append-only**; `viewer/js/facets.js::FLAG_BITS` mirrors `emit.py`; `history.SIGNALS` is append-only, and a signal a baseline never recorded is never reported as newly gained.
11. **Relationship partners are building ids, never paths**; debt-marker text goes through the string table.
12. **Nothing about the repository reaches `summary.json`, `imports.json` or `city.json` in plaintext under `--encrypt`.**
13. **Streets are `[x, y, w, h, class]` and regions carry `level`**; anything drawn on the ground sits on `plinthTop(level)`, or needs real `GROUND_LIFT` clearance above a flat plate.
14. **Geometry is byte-identical between plain and encrypted builds.**
15. **`analyzer/` must never write into the analyzed repo.** Output goes to `-o DIR` or the cache dir.
16. **Nothing is committed as a generated demo city.**
17. **A legend row that a reader cannot switch off is decoration.** The design law, applied to the HUD.
18. **A signal whose data is too degenerate is removed with a reason**, never drawn as a one-entry scale.

---

## 7. Declined, with reasons

Ideas the reviews surfaced that this backlog rejects. Recorded so they are not re-proposed without a new argument.

| Idea | Why not |
|---|---|
| Draw **every** import edge, co-change pair or clone twin as an arc | The original skybridges were removed for exactly this reason: an unlabelled tangle. Relationships are drawn for the selection only (invariant 9). |
| Draw a legend row as a **single entry scale** when the data is degenerate | The design law forbids it outright. The correct behaviour is to remove the row and say why. |
| A **3D force-directed import graph** floating above the city | No real `Z` from repository data beyond what the selection arcs and the plan flows already encode; it would be the tangle again, with a camera. |
| **Sun rays / volumetric light / atmospheric fog as atmosphere** | Decoration. Nothing in the repository corresponds to a shaft of light. |
| Random **"citizen" pedestrians** scaled to file size | Decoration, and dishonest: a 4 000-line file is not four thousand people. The people layer is tint, mayor, territory and flags, all measured. |
| A **neon / cyberpunk** palette as an option | Decoration. Z-136 adds a colour-vision-safe palette on an accessibility argument, not a mood argument. |
| **Weather** driven by the repository's age | Would be a claim the data cannot support: a 4000-day-old repo does not have worse weather than a 400-day-old one, it has the same `recencyDays` per file. Weathering already encodes that, correctly. |
| **Shadow length** as a proxy for commit recency | Drawn size is not measured size (invariant 5), and the shadow depends on the time-of-day slider, which the reader controls. |
| **Touch controls** for the fly/walk/orbit loop (virtual stick, pinch) | Z-146 covers the layout; the navigation model is keyboard-and-mouse by design and the README documents it as such. Adding a second navigation model doubles the input surface and the self-test burden for a device class the tool does not target. The *responsive layout* half survives as Z-146; the *touch navigation* half is declined. |
| A **coverage importer** (`coverage.xml`, `lcov.info`) | Real and valuable, but it reads a file the repository may not contain, needs its own parsers, and produces a *different kind* of claim ("this line executed") than every other signal ("this line exists"). It would need a second degeneration story and a second honesty story. Raise it again when someone wants to own that. |
| **Network lookups** for package age and EOL | Requires a network call inside an analysis tool that is otherwise offline and deterministic, and pins a build to a moment in time. Lockfile *content* is already read; registry *state* is a different product. |
| **Multi-repository** comparison in one city | Two repos have two folder trees, two authors and two heads. Overlaying them needs a merge identity the analyzer does not have and that is not derivable from either repository's data. A `zion report --baseline` across two builds is the honest version. |
| **Auto-generating** `.zion/rules.json` for the analyzed repo | The analyzer must never write into the analyzed repository (invariant 15), and this is the clearest case where it would be tempting. Emitting a *candidate* rules file into the output directory, clearly labelled as inferred, is the permissible form. |
| **Commit-level timeline scrubbing** frame by frame | The History slider already rebuilds the whole city for a day; a commit-level scrub is a quadratic cost for a difference of a few files, and the per-file `became[]` lists are the precise answer. |
| Making the **`--single-file` output** the default | It refuses above 5000 buildings and roughly doubles the payload in base64. It is a sharing mode, not the default. |
| A **`--fast` / `--no-geometry` mode** | The city *is* the geometry. A mode that removes it produces a report, and `zion.py report` already is one. |
| **Sorting the city by a signal** (tallest-first, most-recent-first) | The treemap already encodes weight as area; a sorted city would throw that away to gain a list the filter and the Health tab already produce, better, with counts. |
| **Auto-running the self-test** on every `zion.py build` | The self-test needs a browser and an HTTP server. CI is where it belongs (Z-150); making `build` depend on Chrome would break the "runs on a stranger's machine with one command" promise. |

---

## 8. What shipped

For a reader who does not want to diff 175 status lines: these are the things that did not exist in the
original tree and are in it now. Every line is one feature and the `file:line` that carries it; the item
ids in brackets are the backlog entries, all of which now say `done` or `partial` above.

**Analyzer — new signals**

- Revert ratio per file, and the top-decile `FLAG2_REVERT_HEAVY` cut behind it (`metrics.py:359,641`, `emit.py:1547`).
- Authorship Gini per file and per folder (`owners.py:59`).
- Zombie code: old, imported by nothing, covered by no test, not a way in (`metrics.py::_finalize_zombies:919`).
- Per-floor test attribution — which top-level definitions a test covers (`testmap.py:157,216`).
- The second reading of a `from pkg import name` specifier, carried beside the first (`parse/__init__.py:67`).

**Analyzer — correctness and honesty**

- One debt counter. `FileMetrics.debt_markers` is the comment-scoped count, and the raw word count is no longer a second number the legend and the report can disagree about (`metrics.py:609-614`).
- One percentile implementation. `health._rank` is it; `metrics._percentile_ranks` delegates, so a tie no longer resolves by sort order (`health.py:118-128`).
- `pyproject.toml` is read on Python 3.9 and 3.10, where there is no `tomllib` (`deps.py::_pyproject_regex`).
- `grades.WEIGHTS` counts `bugprone` and `codes`; a district of files that keep breaking, or that break a rule the repository itself declared, no longer grades as if those signals did not exist.
- Downtown ranks over code files only, vendored excluded — a bundled library can no longer own the skyline.
- `grades.at_baseline` takes the baseline's *container* apart defensively as well as its rows, so a hand-edited `summary.json` is treated as no baseline instead of taking a build down (`grades.py:178-180`).
- The brace parser is linear on adversarial input rather than quadratic, masks regex literals, and drops a floor it cannot bound to `confidence: "low"` instead of claiming a span it did not read (`parse/brace.py:56,267,408`).
- `parse_file` streams a data file once (`parse/__init__.py:326-331`).
- `finalize_deps` mints a `Package` only on a miss; `testmap` measures each candidate pair once.
- The `flags.defects` gate needs a fire record, not one commit that happened to say "fix" (`health.py:71-90,342-347`).
- The emit contract is now **total**: `ENABLE_MAP_FLAGS` + `ALWAYS_ON_LEGEND` means a legend id cannot be silently advertised without a flag behind it (`emit.py:775-825`).

**Ground plan**

- The harbour is drawn: one crate per external package on the edge the analyzer named, height by importing files, with a gantry over every undeclared one (`city.js::_addHarbour:1984`, `emit.py::_harbour:1095`).
- Street names, resolved from `manifest.streetNames` and drawn on the map (`labels.js:41,61`).
- A survey mast per graded district, height ∝ its score against its own tallest building (`city.js::_addGradeMasts:1939`).
- The census as a colonnade you can walk down: one column per signal per build, oldest at the back (`city.js::_addCensusColonnade:2087`).
- The main sequence as ground: the A/I plane beside City Hall, one dot per folder (`city.js::_addMainSequencePlane:2173`).
- Zone-of-pain kerb rings and cohesion kerbs on the district plates, both real-thickness segments in one instanced mesh each (`city.js::_addDistrictTreatments:2301`).

**Emit contract**

- A second bitmask, `flags2`, with `FLAG2_*` bits and a `FLAG_BITS2` mirror, because bit 31 is negative in JavaScript (`emit.py:1535-1552`, `facets.js:48-62`).
- Twelve new `INDEX_COLUMNS` (`doc, own, gini, bus, commits, churn, revert, instab, cyc, zombie, testfloors, flags2`).
- `manifest.orientation` — the brief, and `blind`, the list of signals this repository's history could not support with the analyzer's own reason for each (`emit.py::_orientation:1029`).
- `districts[].cohesion` and `districts[].scc`.
- `manifest.clones` records its own caps rather than truncating silently.

**Viewer**

- `zombie`, `reverts` and `cohesion` are drawn, so `LEGEND_SPEC_NO_LAYER` is empty and all 52 legend rows have a switch (`city.js:150`, `main.js:229-233`).
- Debt haze, and the per-marker tags beside it.
- The orientation brief, the "what this city cannot tell you" card, and the "fix this first" worklist.
- A result list for the filter query, keyboard-navigable, that flies on click.
- Live `N of M` counts on every guide row, with both denominators named.
- Histogram facet chips computed from this repository's own values.
- A relationship key: what each colour of arc means, drawn of total, and `+N more` where a cap bit.
- `#filter-help` is generated from `facets.js::HELP`, so a word the parser understands and the help does not cannot happen.
- Per-type arc budgets and graded co-change rings and clone links, with the true blast-radius count printed beside the flood map.
- A real tablist, `aria-live` on the three status regions, `aria-controls` on *Open details*, focus management on the modal surfaces, and `prefers-reduced-motion`.

**Tests**

- `tests/test_grades.py`, `tests/test_people.py`, `tests/test_trade_and_clones.py` — 136 new tests, 152 to 288.
- `MirrorTests` asserts every `LEGEND_SPEC` id has a `LEGEND_KEYS` row **or** is in `LEGEND_SPEC_NO_LAYER`, and never both, and that a no-layer description still completes the design law.

**Documentation**

- The counts in the README, the `cityhall/` module that never existed, the `ext.bin` leak surface, the duplicated top-decile and debt rows, the six shipped items the README still called planned, and the self-contradicting rows in `docs/VISUALIZATION_ROADMAP.md`.

