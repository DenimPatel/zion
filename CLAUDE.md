# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.
`AGENTS.md` in this repository points at this file and deliberately copies nothing from it.

## What this is

Zion turns a repository into an explorable 3D city: folders → districts, files → buildings, top-level
functions/classes/headings/cells → floors. Pure Python standard library on the analysis side; the viewer
is vanilla JS + a vendored `three.js`, no build step, no `npm`/`node_modules`.

## Commands

```
python3 zion.py stats  /path/to/repo [--json] # text report (or JSON), no build artifacts
python3 zion.py build  /path/to/repo [-o DIR] [--district-depth N] [--include-noise] [--encrypt] [--single-file]
python3 zion.py serve  /path/to/repo --open  # build if needed, serve, open a browser
python3 zion.py report /path/to/repo [--format md|json] [--compare REV] [--baseline summary.json] [--fail-on LIST]
python3 zion.py build  /path/to/repo --compare REV   # delta against a revision instead of the last build
python3 zion.py selftest [--check]          # derive (and gate) the viewer's check() totals from the tree
python3 tools/check.py                      # everything, in order, one exit code (see below)
python3 tools/sync_doc_numbers.py [--check]  # rewrite (or check) the suite-size figures in README.md/CLAUDE.md from discovery
python3 bench/generate_repo.py bench/tmp/repo-50000 --files 50000 --commits 40   # synthetic repo for scale testing
```

Six subcommands: `stats`, `build`, `serve`, `report`, `bench`, `selftest`. `bench`
takes one action, `generate` — there is no `bench run`, and there must not be one
in `choices` again, because a subcommand that is advertised and can only print
*not implemented yet* is worse than an absent one. `selftest` needs neither a
browser nor a built city: it parses `viewer/js/main.js::runSelfTest` and prints
the derivation.

`build` with no `-o` writes to `cache_dir_for(repo)` — `$ZION_CACHE`, else
`~/.cache/zion/<slug>-<sha10>` — and says so on the printed line. It is **not**
`$CWD/out`, and `serve` reads the same place, so a plain `build` is immediately
servable and a build never drops files into the directory you happened to be
standing in. `serve` runs the build first and refuses to bind if it failed or
wrote no `city.json`.

`--fail-on` is refused before the analysis when it names no condition:
`report.accepted_conditions()` is the whole set, derived from `TOTAL_KEYS`,
`SIGNAL_ALIASES` and the budget spellings, and an unknown name (or an empty
`--fail-on ""`) exits 2 with the accepted names rather than exiting 0 having
evaluated nothing. Never validate `--fail-on` against a list typed anywhere else
— it would refuse names the gate supports. 1 still means a gate fired.

Tests (892 tests in 28 modules, stdlib only, no test runner dependency):

```
python3 -m unittest discover -s tests -p 'test_*.py'
python3 -m unittest discover -s tests -p 'test_layout.py'         # single module
python3 -m unittest discover -s tests -p 'test_golden.py' -k town_hall   # single test by name
python3 tools/run_tests.py -j 8                                   # parallel (one subprocess per TestCase class); same verdict as discovery
```

`tools/run_tests.py` discovers exactly what discovery does, shards by
TestCase class, and sums the shards' `Ran N` lines against the discovery
count (a mismatch fails), prints every failing shard's full unittest
output, and counts a shard that crashes without a `Ran` line as an
error, never as zero. Discovery stays the canonical form; the runner is
faster wall-clock and must agree with it. `tools/check.py --jobs 1`
keeps the single-process discovery form as an escape hatch.

`tests/capture.py` is a developer tool for screenshotting the HUD via the Chrome DevTools Protocol
(needs `websocket-client`); it is **not** collected by `test_*.py` discovery.

`tools/verify_city.mjs` is the other one: a Playwright harness that serves a built city over loopback,
drives it through 15 named states, writes one screenshot per state (`--shots red|none|03,15` narrows that; a capture costs ~6 s under SwiftShader, half a full run) plus `verify-report.json` with a per-phase `timing` block, and exits 1
if any state's own assertion failed, a console error appeared inside that state's window, or the self-test did not complete. Node
is a **development dependency only** — `build`, `serve`, `stats`, `report` and `selftest` need neither node
nor npm, and this harness is not collected by discovery. It resolves Playwright from `$ZION_PLAYWRIGHT` or a bare
`playwright` specifier and never writes into a `node_modules`. Three of
its rules matter when you read a red: a state is green only on its own assertion, every state runs under a
deadline so a hang becomes a red rather than a wedged run, and **a missing screenshot is reported apart
from a red state** because a slow machine and a broken city are different findings.

Its flags (all nine the parser accepts; defaults in `tools/verify_city.mjs`): `--city DIR` (default `out`)
and `--out DIR` (default `.verify-shots`) name the built city and the screenshot/report directory;
`--port N` (8799) is the loopback port; `--budget MS` (180000) bounds self-test collection; `--only 03,09`
runs a subset by two-digit state prefix; `--state-budget MS` (120000) is the per-state deadline;
`--boot-budget MS` (240000) bounds waiting for `window.zion`; `--skip-selftest` skips the `?selftest=1`
leg; `--shots all|red|none|03,15` (default `all`) decides which pictures are taken. Exit condition, exactly
as implemented (`entry.consoleErrors = consoleBuf.slice(before)` per state): a console error inside a
state's window reds that state; a console error outside every state window (e.g. during boot or the
self-test leg) is summarised in `report.consoleErrors` but does not by itself fail the run — the run's
`ok` is `!fatal && selfTestOk && pageErrors.length === 0 && redStates.length === 0`.

Note the invocation: `tests/support.py` puts the repository root on `sys.path`, but not `tests/` itself, so
`python3 -m unittest tests.test_layout` fails with `ModuleNotFoundError: No module named 'support'`. Every
`tests/test_*.py` module does `from support import …`, so **discovery** is the working form. `-k` filters by
substring and is the way to run one test.

Headless viewer self-test (159 results on a plain city, 168 with `&rawkey=` on an encrypted one; dumps
`ZION_SELFTEST {…}` JSON — read `total` and `complete`, not just `ok`):

**The gate is a real Playwright-driven browser, never `--dump-dom` alone.**
`--virtual-time-budget --dump-dom` truncates mid-run by design: the virtual clock
expires (or Chrome quits) before `runSelfTest` reaches its last line, so the run
reports `complete:false` with `stoppedAt` naming the step it died on — on this host
a plain city stops at 73/73 (`stoppedAt:query-owner`, zero reds) — and a truncated
run is **never a green** and never a product defect by itself. Completion is proven
only by a wall-clock driver reading `complete:true` + `ok:true` +
`total` == the derived figure from `python3 zion.py selftest` (159 on a plain
city, 168 with `&rawkey=` on an encrypted one); never judge `ok` alone, since `ok` is false on every
truncated run even with no reds. The one-command form is `python3 tools/check.py
--legs headless` (builds prepended automatically); the underlying harness is
`tools/verify_city.mjs`, which serves the city over HTTP, drives it through 15
states under deadlines, and exits 1 if the self-test did not complete. Both honour
`ZION_PLAYWRIGHT` (path to a Playwright `index.js`, or a module specifier) and need
Node ≥ 20 on `PATH` (`tools/check.py` also honours `ZION_NODE`, which wins there), with Playwright launched as
`--no-sandbox --enable-unsafe-swiftshader --use-gl=angle --use-angle=swiftshader`;
serve over HTTP (`http://127.0.0.1:PORT/`) — never `file://`, whose CORS rules block
the module/fetch loads the viewer needs. Exact invocation:

```
python3 zion.py build /path/to/repo -o /tmp/zion-city
ZION_PLAYWRIGHT=/path/to/playwright/index.js \
  node tools/verify_city.mjs --city /tmp/zion-city --out /tmp/zion-shots
# the gate leg alone (builds prepended):
python3 tools/check.py --legs headless
```

`--dump-dom` remains only a quick smoke — useful to confirm the page boots and the
first checks pass, never sufficient evidence of completion:

```
"/path/to/Chrome" --headless=new --no-sandbox --enable-unsafe-swiftshader \
  --virtual-time-budget=60000 --dump-dom "http://127.0.0.1:PORT/?selftest=1"
```

A truncated smoke (`complete:false`, `stoppedAt` set) is the harness reporting
honestly, not a red city; re-prove completion with Playwright before believing
any verdict from it.

Those numbers are **derived, not asserted**. `python3 zion.py selftest` reads `viewer/js/main.js::runSelfTest`
and reports them; `python3 zion.py selftest --check` holds every self-test figure in this file and in
`README.md` to the derived value and exits 1 on a mismatch. The derivation: **164 distinct `check()` names**
across 210 call sites; **eleven** are `vault-*`, of which nine live inside `if (encrypted)` and are
encrypted-only, and the other two run on every city; that leaves 155 literal steps a plain city reaches; four
more are emitted without a literal call site — `dom-probe` pushed directly, and `legend-zombie`,
`legend-reverts` and `legend-cohesion` from the loop over the rows that gained a real layer. 155 + 4 =
**159**, and a locked city opened with `&rawkey=` runs 159 + 9 = **168**.

`derive_self_test` finds the end of `runSelfTest` by scanning braces while skipping strings, comments,
template literals and their `${…}` interpolations, and by treating a `/` after a character that cannot end
an expression as the start of a regex. All four matter: `runSelfTest` contains detail strings with braces in
them, and one focus-ring check matches `/[^;}]/i`, whose `}` is not a closing brace. A bare brace count
closed the span early, dropped the last two checks from the total, and made this document wrong — which is
the failure mode the whole command exists to prevent.

Do not count these by hand with `grep -o "check('"`, and do not use `grep -c "check('" viewer/js/main.js`
instead. About a third of the invocations have the name on the next line, so both greps see a different
number again — which is exactly how the four wrong totals in the tree survived.

`--enable-unsafe-swiftshader` is required or Chrome reports `NO_WEBGL` and renders nothing. For an encrypted city pass
`&rawkey=<base64url key>` (derive it with `analyzer.crypto.derive_key` and the manifest's salt): `&pass=` runs the
310k-iteration PBKDF2 in the page, which never settles under the virtual clock.

Encrypted build: `ZION_PASSPHRASE='…' python3 zion.py build /path/to/repo --encrypt`.

**One check for everything: `python3 tools/check.py`.** It is the local mirror of
`.github/workflows/test.yml` — the same legs, in the same order, stopping at the first
failure with a non-zero exit: the full suite (parallel via
`tools/run_tests.py`, count and wall time read back; `--jobs 1` keeps
single-process discovery), `zion.py selftest --check`, a plain and an `--encrypt` build of this repo into a
scratch directory with geometry byte-identity (`d/*.json`, `index.json`, `imports.json`,
`bridges.json`) and summary keying/totals parity, then the leak probe (distinctive
tracked paths must appear 0 times in the encrypted build's plaintext outputs, with the
plain build as the control that proves the probe can bite). The browser legs — headless
`?selftest=1` (only `complete` + `ok` + `total == derived` counts) and `verify_city.mjs`
— run when Node and Playwright are discoverable (`ZION_NODE`, then `PATH`; `ZION_PLAYWRIGHT`
as `verify_city.mjs` already honours it) and otherwise print `SKIP` with the reason, never
a silent pass; `--require-browser` makes a skip a failure. Stdlib only, Python 3.9+,
`git` the one external command the offline legs need. Scratch cities go under
`$ZION_CACHE` when set, else the system temp dir — never inside the tree being analysed.

## Architecture

**Pipeline (all Python, all in `analyzer/`):** `walk.py` → `gitmeta.py` → `metrics.py` (→ `health.py`, `owners.py`,
`testmap.py`, `deps.py`, `clones.py`) → `layout.py` (→ `architecture.py`) → `history.py` + `crypto.py` (if `--encrypt`) → `emit.py`; `report.py`
renders the same analysis as Markdown/JSON for `zion.py report`. The viewer never parses source — it only receives numbers
(the manifest + chunk JSON emitted by `emit.py`). `zion.py` is the CLI that wires this pipeline together
for `stats`/`build`/`serve`/`report`/`bench`/`selftest`.

- `walk.py` — file enumeration via `git ls-files -z --cached --others --exclude-standard` (one subprocess
  call); `.gitignore` semantics are never reimplemented. `--include-noise` switches to a filesystem walk
  and marks excluded files as ruins instead of buildings. A path that crosses a
  symlink is enumerated and drawn but never opened and never measured, because
  what a link points at can be any file the machine can read and a published city
  is a public URL; the question is asked of every component between the root and
  the file rather than of the file's own name, and is exported as
  `walk.crosses_symlink` for the readers that open a fixed path (IMP-001).
- `gitmeta.py` — one `git log --numstat` pass produces authorship, churn, recency, and co-change coupling
  for every file in a single pass (not one call per file), plus per-file fix and revert commits from the subject line.
- `analyzer/parse/` — per-language floor/line extraction: `python_ast` (real AST), `notebook` (cell source
  only, ignores base64 outputs), `brace` (heuristic string/comment-stripping + brace-depth tracking for
  js/ts/java/go/c/cpp/cs/rs/kt/swift/php/scala — marked `confidence: "medium"`, not semantically trustworthy),
  `markup` (headings), `tabular` (streamed row counts for data files — never fully loaded into memory).
- **A markdown fence that is never closed is abandoned, not obeyed** (`parse/markup.py`). A closing fence
  must be the same character as the opener, at least as long as it, and carry nothing after its run, so a
  three-backtick run inside a four-backtick block is content and a `json` *info string* on a run cannot
  close the fence above it; leading whitespace is allowed, because a fence inside a list item is still a
  fence. When a fence is left open to EOF the file is read a second time with that opener entering no
  fence, so its tail is read as markdown again instead of being thrown away — an unterminated fence once
  cost this repository its own README (2 floors, 101 documentation lines; the recovery read that file
  back at 18 floors, 938, and the stray opener behind it has since been deleted, so the fence-balanced
  file today measures 23 floors, 1,298 documentation lines (`analyzer/parse/markup.py::parse_markdown`
  on `README.md` — `tests/test_docs.py::FenceExampleFiguresTests` holds that pair to the derivation;
  a heading or fence edit that moves them fails there, and the fix is to re-measure).
  **Exactly one opener is abandoned** and that second pass is skipped above `MAX_RECOVERY_BYTES` (400,000
  bytes), because re-reading until nothing is open is quadratic — 4× per doubling, 38.5 s on a 19,200-line
  file — and every extra pass invents another fence to report as a fault. The fault is disclosed, never
  silent: `parse_error` names the opening line, `confidence` drops to `"low"` and `balanced` goes false, the
  same demotion `brace.py` makes for an unterminated `/*`, and a file the recovery could not finish is
  named as the fence it still ends inside. **What the recovery costs:** when the abandoned tail carries no
  fence-looking line of its own — one stray opener, the common shape — `logical_loc` is unchanged, because
  fence bodies increment `logical` before the fence skip; when it carries one, that line becomes structure
  under the recovery and stops counting, so the height moves down by that line. `FenceAccountingTests` pins
  both halves, and the exact `parse_error`.
- `metrics.py` — turns parsed files into per-file metrics, confidence, and the "degeneration rules" that
  disable a legend entry (authorship/mayor, weathering, churn cranes, co-change skybridges) when the repo's
  history is too degenerate to support it (e.g. single author, single commit date).
- `health.py` — the architect's signals, from numbers `metrics.py` already has: first/last author, bus
  factor, owner-inactive knowledge risk, hotspots (commit frequency × size), oversized files, orphan
  candidates and import cycles (iterative Tarjan), blast radius (`impact`: exact transitive importers via SCC
  condensation + int bitsets, excluding tests and vendored as dependents — never a per-file BFS, which is quadratic on a long chain), bug-prone files (fix
  commits) and debt markers (TODO/FIXME/HACK/XXX, counted by the parsers inside comments only). Also the deeper
  signals: defect-prone files (share of commits whose subject matches `gitmeta.FIX_RE`), trend (last quarter vs
  the one before, rising hotspots), hubs (top decile fan-in *and* fan-out over importable non-test non-vendored files, 3+ each way; fan-in counts including tests and vendored), import depth (longest import chain below the file following imports out — 0 imports nothing — on the
  cycle-collapsed graph, iterative). Each gated on its own flag (`hotspots`, `knowledge`, `imports`, `defects`,
  `trend`, `hubs`, `debt`); vendored paths are excluded.
- `clones.py` — clone twins: `parse_text` fingerprints code (normalised lines, winnowed k-grams) into
  `ParseResult.fingerprints`; `finalize_clones` pairs files through an inverted index and *writes* the result
  (`analysis.clones`, `record.clone_of`, `flags.clones`) rather than accumulating onto whatever was there, so
  it can run again over one analysis and reach the same answer. The fingerprints are the scratch pad and are
  emptied by `drop_fingerprints`, which `metrics.analyze` calls once the pass is over — not by the pass
  itself, which reads them as its input. Tests and vendored code never pair.
- `grades.py` — A–F per folder/region/city from the named `history.SIGNALS` of its files (sqrt-of-lines
  weighted, fixed cuts), and the same grade recomputed from the baseline summary's bits.
- `architecture.py` — dependency structure between leaf districts, run at the end of `build_layout` (it needs districts):
  per-folder Ca/Ce/instability, abstractness and distance from the main sequence (zone of pain / uselessness), the
  folder matrix, layering violations (from a read-only `.zion/rules.json` / `zion.rules.json` with `layers`/`forbid`,
  else "the thinner direction of a folder pair that imports both ways"), building codes (`codes` in the same file:
  per-file limits, checked whether or not imports resolved), cross-folder co-change, file-level hidden coupling
  (co-change across folders with no import either way), and per-folder coordination cost (recent authors,
  cross-folder commit share, "many cooks"). Tests and vendored code are not design dependencies.
- `owners.py` — recency-weighted experts ("who to ask", half-life 180 days), author shares, and CODEOWNERS parsing
  (gitignore semantics, last match wins) with drift = the named individuals commit but did not write the file. Teams
  are never called drifted. Needs `gitmeta`'s author emails.
- `testmap.py` — links tests to sources by resolved import and by same-language name stem; `untested_risk` only for
  hotspot/oversized/downtown files and only when at least one link exists (`flags.tests`). It also answers *which*
  floor: `tested_floors` is the floors a linked test named (at `stem` confidence or better) and
  `untested_risky_floors` is the risky floors nothing named, so "this file is untested" can be followed by "and
  this definition is the one" in the interior's floor list rather than guessed at. Also `is_braced` (a *function or
  method* with ≥ 15 decision points — class totals are sums, not one definition).
- `deps.py` — external trade: unresolved Python imports (minus stdlib and the repo's own folder/module names) and
  bare JS/TS specifiers become package names, checked against `requirements*.txt`, `pyproject.toml`, `package.json`
  (read-only) for undeclared and unused packages. Only ecosystems whose imports the parsers collect are judged.
- `history.py` — `summary.json` per build (paths HMAC-keyed under `--encrypt`), the delta against the last build in
  the same output dir (or the one before it when the head did not move), and `analyze_revision` for `--compare REV`
  (`git archive` into a temp dir; never touches the analyzed working tree). `census.json` keeps the totals of the last 30
  builds (one per commit, counts only) for the Health tab's census sparklines. Size totals name their population (#131):
  `totals.loc` keeps its legacy lines-only meaning (data rows and binaries excluded), `totals.lines`/`totals.rows` are
  the named companions, and each per-file summary row's third element (`"lines"`/`"rows"`, version 2) says which
  population its number belongs to — a v1 two-element row reads as lines. Growth is per-population: a rows file's
  delta is rows, a file that changed population has no size delta at all. It also owns `StageClock`, the timing
  table behind `manifest.stages`, and the **fault list**: a `summary.json` or `census.json` that is present and
  *unreadable* records a fault, which `drain_faults` prints to stderr and turns into a `flags.notes` line. A fault is
  not the same as an absent file — the delta is what the previous build said, so a corrupt one used to make every
  "since the baseline" claim vanish while `manifest.caps` said nothing had been cut.
- `layout.py` — chooses district depth (most structure within a readable district-count band, preferring
  no single-building district, ties toward shallower), then lays the leaf districts out as a *nested*
  treemap over their folder tree: each folder that splits becomes a region (raised plinth) and the roads
  between siblings get a class by depth (0 highway … 3 alley). Single-child folder chains collapse. The
  City Hall plaza, frame and band spreading run once, over the top-level folders only.
- `crypto.py` — AES-256-GCM + PBKDF2 (310k iterations), framed as `ZIONENC1` + IV + ciphertext + tag to
  match what WebCrypto's `decrypt` expects in the browser. Uses `vendor/aes_gcm.py` (hand-written,
  standard-library-only cipher pinned to FIPS-197 and NIST GCM test vectors) rather than `cryptography`
  (not available) or shelling out to Node.
- `emit.py` — writes the manifest (including `manifest.caps`, the ordered disclosure of every list this build
  truncated, and `manifest.stages`, the pre-emit timing snapshot), per-district chunks, floor detail, and (for
  `--single-file`) inlines the viewer + three.js + city data into one `city.html`. `CAP_ORDER` is the closed
  vocabulary of `manifest.caps` ids and is enforced by `_require_cap_id`, which names the offending id, the set and
  the fix rather than letting a `sorted()` raise a bare `KeyError` mid-build.

**Viewer (`viewer/js/`, no framework):** `main.js` is the entry point/orchestrator; `loader.js`/`stream.js`
handle fetching and camera-centred chunk streaming (bounded by radius then building count); `city.js`
builds the instanced meshes (one `InstancedMesh` per archetype per LOD tier — **three** tiers now,
`near`/`mid`/`far` — and draw calls don't scale with building count); `shapes.js` is the registry of unit-normalised geometry, built from the shared
`primitives.js` kit and, for anything elaborate, an assembly under `viewer/js/parts/` (`massing.js`,
`civic.js`, `construction.js`, `parks.js`, `beacons.js`, `health.js`) — every form is a unit-space geometry with
podium/shaft/setback/crown part tags, so layout, collision and picking never learn which file it came
from; `facade.js` renders windows per-fragment from a building's own metrics (not a shared texture) so
window rows equal parsed floor counts; `interior.js` builds/destroys building interiors on enter/leave
(max 2 cached), slicing source by byte offset so displayed text matches exactly what was measured;
`labels.js` projects region/district names as DOM labels, revealed by camera distance per level;
`palette.js` is the Ctrl+K go-to finder over `index.json`; `selection.js::PlanFlows` draws the plan view's capped
folder arrows; `selection.js::MAP_STYLE` is the map's shared palette-and-geometry table, read by
`minimap.js` for every colour and every arrow dimension the flat map draws (see the invariant below);
`minimap.js` is the bottom-right 2D-canvas map (drawn from the manifest, tinted through `city.js::lensColour`,
click-to-fly via `main.js::miniMapNavigate`); `cameras.js::TopCamera` is the plan view (`P`, straight down,
north up, rotation set directly because `lookAt` is degenerate overhead);
`selection.js` draws what the current selection is connected to (import lines, co-change rings, the blast-radius flood map, hidden-coupling and clone arcs, district and region arcs) —
only for the selection, as its own scene group; `linkSummary()` is the plain-data twin the relationship key
renders, so the key cannot drift from the arcs; `notes.js` (localStorage, keyed by repo name + path) and
`views.js` (URL-hash saved views) are the reader's own state; the `viewer/js/parts/` modules are
where geometry lives, split by what the form *is*, and they are first-class modules, not scratch files:
`parts/structure.js` holds the sign-and-prop layer — the no-entry sign, traffic cones, cross-bracing,
survey stake (near and far), survey peg, owner notice (near and far), note pin, smoke plume, potholes,
debt tag, debt haze, debt pin, kerb segment, hazard kerb, hub collar (near and far), code notice and
defect lamp; `parts/civic.js` holds the standing landmarks and the surveyor's furniture — the census
column, the grade mast, the harbour crate, the main-sequence dot, the scale bar, the north arrow and the
street-name plate; `parts/health.js` holds the hazard barrier, raking shore, vacancy board, cycle pennant
and the zombie and revert marks;
`inspector.js` is the explaining building/district/region report; `tour.js` is both the guided tour and
`CityHall` (there is no `cityhall/` module — the landmark's geometry is `createCityHall` in `city.js`),
`cameras.js`, `collision.js`, `sky.js` and `facets.js` (the query language: `FLAG_BITS`/`FLAG_BITS2`/`NUMERIC`/
`DERIVED`/`HELP`) are self-explanatory; `vault.js` handles client-side WebCrypto decryption of encrypted cities.

## Key invariants to preserve

- Building height is always **logical source lines** (or logical rows for data files), never bytes on
  disk — see the README's "Why height is never bytes on disk" section for the reasoning; don't reintroduce
  byte-size-based height. The one exception is a *category*, not a measurement: a binary artefact has
  neither lines nor rows, so a monument is `12 + min(28, log2(bytes) × 1.6)`, capped at 40 m. Everything
  with source in it comes from `metrics.py::height_for(language, logical_loc, rows, is_binary)`.
- A parser's *opinion* about the file must not move a building's height **silently**. `logical_loc` counts
  the lines of a file, not the lines the parser believes are interesting, so recovering from a broken construct
  normally only adds floors and documentation lines and changes `confidence`: `brace.py`'s unterminated `/*`
  masks to EOF exactly as a terminated one masks its comment — measured, the comment-only pair reads
  `logical_loc` 0 either way and the single-line-tail pair reads 3 either way,
  `confidence` `medium` → `low` — and `FLOOR_SPAN_CAP` bounds a floor's `end_line` without touching the line
  count, which is computed from the file's own lines at `brace.py:625` before the floor walk runs. **The markdown
  fence recovery is the reader that can move a height**, and only for a file whose abandoned tail
  carries a fence-looking line of its own: obeyed, that line is a line of code; recovered, it is structure.
  The height moves down by it, and the file says so — `confidence` drops to `"low"` and `parse_error` names the
  line. `tests/test_parsers.py::FenceAccountingTests` pins both halves: the tail-without-a-marker case where
  the same document reads the same `logical_loc` with and without its closing fence, and the tail-with-one
  case where it reads 6 against 4 on a document both readings find the same two headings in. A rule published
  here that measurement contradicts is worse than no rule.
- Degeneration rules in `metrics.py` must stay in sync with what `layout.py`/the viewer actually disable —
  a legend entry that is turned off must also stop rendering the related geometry (e.g. no cranes without
  churn eligibility).
- Level of detail is a function of the camera, not only of the resident working set. `refreshResident`
  in `viewer/js/main.js` must rebuild when the camera travels a fraction of `city.lodRadius`, because a
  repository under the resident cap keeps every district resident and the streamer then never reports a
  change — without that rebuild the near/far ranking would stay frozen around the opening camera and
  everything past it would keep its far-tier box (`lod-follows-camera` guards this).
- **There are three LOD tiers, not two, and they are budgeted per district.** `near` (inside the
  district's own radius) gets the painted detailed massing; `mid` (out to `MID_TIER_FACTOR` = 2× that
  radius) gets a low-part-count real form from `shapes.js`; `far` gets the plain box. Two tiers put the
  cliff at an arbitrary distance, and the cliff is what reads as "this city is boxes". The budget is
  `districtLodRadii` in `viewer/js/city.js`: each district's radius from its own size, clamped into the
  old global formula's `[240, min(1800, span)]` bounds so a repository that satisfied the old formula
  district by district still gets the same city, and the `MAX_DETAILED` count allowance shared out in
  proportion to `districts[].buildings` with a per-district floor. A global budget is what left the dense
  quarter of a city consuming everything and a sparse quarter all boxes (`lod-budgeted-per-district`
  guards the shape).
- Vertex colours are only valid on the detailed tier. `farGeometry` is a plain box with no colour
  attribute, so a material with `vertexColors: true` renders it black — enable vertex colours as
  `detailed && …` (see `PAINTED` in `viewer/js/city.js`). The same applies to the mid tier's own
  geometry, which is painted but cheap. Every near form is painted (massing forms by part tag
  via `primitives.js::paintByPart`, park/monument/town hall piece by piece via `paint` + `mergeColouredParts`),
  and the paint shows only under the `archetype` lens: `CityMesh.recolour` flips `material.vertexColors` off for any
  data lens so each building is one flat colour. Park and monument take a near-white base (`SELF_COLOURED`) under
  the archetype lens so their palette is not multiplied by their legend colour. A new form must be painted too.
- **The far tier is not empty, and what it loses is counted.** About two dozen prop clusters have no
  far-tier form, so a demoted building silently lost all of them. `city.js` now keeps `city.demoted`,
  `city.demotion` (which clusters have no far form) and a bounded field of survey pegs on the west
  margin, cleared unconditionally on a rebuild that demotes nothing (`demotion-disclosed`). Each
  cluster that hits its own instance budget records a `city.propCaps` row — kept, dropped, and the
  ranking that decided — which is the viewer half of the "What was cut" audit.
- Drawn size is not measured size. `LANDMARK_SCALE` enlarges a civic form's massing on screen, so
  anything placed on it (props, cranes, beacons) must be positioned from the scaled dimensions, while
  collision, hover and the detail report keep the real footprint.
- The City Guide (`#guide`) is the legend made switchable: `LEGEND_KEYS` in `viewer/js/main.js` maps each
  manifest legend id to the layer it draws (`archetype`, `mesh`, `overlay` or `option`), its real on-screen
  colour and the filter query that counts/highlights its buildings. A new legend entry needs a row there *and* a
  `(id, label, unit, group, description)` entry in `emit.py::LEGEND_SPEC`; an entry with no separate layer
  is shown with an "always" badge, never as a dead switch (the next bullet says where that is declared).
- A legend entry with no geometry layer of its own is declared in `emit.py::LEGEND_SPEC_NO_LAYER`, and the
  guide gives it an **"always"** badge instead of a switch. `tests/test_third_layer.py::MirrorTests` asserts
  every `LEGEND_SPEC` id has a `LEGEND_KEYS` row **or** is in that set, and never both, and that a
  no-layer row's description still completes "X looks like Y because Z". A new legend id needs exactly one of
  the two, declared on purpose. The set is currently **empty** — `zombie`, `reverts` and `cohesion` were its
  last three members and `city.js` now draws all of them (`zombie-marks`, `revert-marks`,
  `district-cohesion-edges`). Note that a `LEGEND_KEYS` row with `kind: null` is a *different* thing from this
  set: it is a row that exists and offers no switch, and there are **14** of those —
  `height`, `footprint`, `floors`, `district_area`, `roads`, `regions`, `main_sequence`, `instability`,
  `import_depth`, `trend`, `abstractness`, `experts`, `teams` and `timeline`. `externals` used to be one
  of them; it now carries a real switch for `harbour-crates` and `harbour-gantries`, which it had always
  drawn. `import_depth` joined them when the depth lens got its legend row, because the number is a lens
  and an inspector line, not a form. Do not conflate the two things.
- A new query word is registered in `viewer/js/facets.js` and **its help text comes from `facets.js::HELP`**.
  `#filter-help` is generated from `HELP` plus every key in `FLAG_BITS`, `FLAG_BITS2` and `FLAG_ALIASES`
  (`main.js::renderFilterHelp`), and the `filter-help-complete` self-test reads the rendered list back out of
  the DOM and fails on drift — so a hand-written list in `index.html` is a duplicate that will rot, and
  `index.html` deliberately holds an empty `<div id="filter-help-body">`. `grade:` and `under:` are the
  exception and are deliberately *not* in `facets.js`: they resolve against the manifest, not an index
  column, so they are intercepted by `main.js::EXTRA_TERMS`/`extraClauses` and must be added to `HELP` by hand
  or the generated help will not describe them.
- `manifest.orientation`, `manifest.harbour` and `manifest.streetNames` are **additive manifest keys**, and
  the analyzer owns their geometry: the harbour's edge, slot centres, heights and declared flag, and the
  street-name pairing, all arrive computed. The viewer *draws* `manifest.harbour` (`city.js::_addHarbour`) and
  *resolves* `manifest.streetNames` (`labels.js`); it must never re-derive placement from `bounds` or the
  district list, or the plan view and the 3D quay will disagree. `manifest.orientation` is ids and string-table
  indices only, never paths, so a locked city can render its structure with the names withheld. The
  manifest's exact top-level key set is pinned by
  `tests/test_emit.py::ManifestShapeTests::test_build_manifest_key_set_is_pinned` — an additive key
  updates that pin in the same commit.
- The viewer's self-test must be able to fail loudly and completely. **A self-test that stops early with no
  failures is itself a failure**, so re-rendering after every check is not enough on its own: a run that
  reports three green verdicts and stops is indistinguishable from a run that proved three things.
  `selfTestProgress` therefore records whether `runSelfTest` reached its last line, and `reportSelfTest`
  sets `ok: passed === results.length && complete` with `stoppedAt` naming the step a truncated run died on.
  `total` is the number to read; `ok` alone is not a verdict on the run's coverage.
  Every promise the harness awaits goes through **`bounded()`**, which races the wait and turns a timeout
  *or a rejection* into a red check rather than a missing one — the History slider's rAF-coalesced
  `setTimeline` has its own frame budget for the same reason, and a bound the check then ignores is a
  decorative one. Add `await`s to `runSelfTest` and you must add a bound with it; add a bare `await` and you
  have not added a check, you have deleted all the ones after it.
- **A prop cluster that nothing qualifies for is not built.** `city.js` never creates an empty `InstancedMesh`
  to prove a layer exists, so a self-test must assert the implication in **both** directions: a qualifying
  building on the near tier means the cluster exists *and has an instance in it*, and nothing qualifying
  means the cluster is absent. Asserting only "the cluster is present" passes on a city where the layer was
  dropped entirely — which is how six new layers shipped at 112/112 green. The near tier is the honest
  qualifier for per-building props (`lodRadius` is a function of the camera, so which files sit near it is a
  property of the repository, not of the viewer); ground, plaza and quay furniture is qualified by the
  manifest alone. A layer the reader has switched off draws nothing and is not a missing layer —
  `hiddenMeshTargets()` reads that out of the one table.
- The `draw-calls` gate protects a **property, not a number**: draw calls must not scale with building count.
  New storytelling layers legitimately raise the count, so the check compares two city sizes and keeps an
  absolute ceiling as a backstop. Do not "fix" a rising count by lowering the ceiling until it is green.
- `INDEX_COLUMNS` and `FLAG_*` are **append-only, and there is now a second bitmask**. `index.json` carries
  `flags` and `flags2`; `flags2` exists because `1 << 31` is `-2147483648` in JavaScript, so a bit there would
  sign-extend through the `&` that reads the column and every other bit would read wrong. A new flag goes in
  `emit.py`'s `FLAG2_*` block starting again at bit 0, with a matching entry in `facets.js::FLAG_BITS2` —
  **never into bit 31**, and never renumbering an existing bit. Python is authoritative: a bit it adds is legal
  in the browser before `facets.js` catches up, and a word with no bit matches nothing. The first 21 columns
  are frozen and `test_emit` pins them (pinned by
  `tests/test_emit.py::ManifestShapeTests::test_frozen_index_columns_are_pinned_verbatim`, with the
  mutation sub-case `test_frozen_columns_pin_rejects_a_swap`).
- `is:codeviolation` is an **accepted spelling** of `is:codes**, resolved through `facets.js::FLAG_ALIASES`
  before the bit is looked up — not a second bit, and deliberately kept out of `FLAG_BITS` so a mirror test
  counting `1 << N` counts bits rather than aliases. If the two ever disagree, the Python name wins.
- The analyzer's thresholds below are **constants with a reason**. Do not tidy them:
  `health.REPO_DEFECT_MIN_COMMITS` (5) / `REPO_DEFECT_MIN_FIXES` (3) / `REPO_DEFECT_MIN_RATIO` (0.05) — a
  repository needs a fire record, not one commit that happened to say "fix";
  `clones.MAX_PAIRS` (600) — the pair set is ranked then cut, and `manifest.clones.pairsTruncated` says so;
  `clones.MAX_SOURCE_BYTES` (400 000) — a generated blob is not a copy-paste candidate, and an oversized
  source fingerprints to nothing at all rather than to a wrong answer;
  `parse/brace.py::FLOOR_SPAN_CAP` (2000) — a floor whose extent cannot be bounded drops that file's parse
  confidence to `"low"` rather than claiming a span the parser did not read;
  `grades.FILE_CAP` (1.0) — one file with every flag cannot count for more than all of itself.
  And the two ownership denominators in `owners.py` differ **by design**: `FileMetrics.ownership_share` is the
  primary author over `sum(authors.values())` unfiltered (what the knowledge-risk and sole-tenant gates read),
  while `author_shares` is each author over the entries with `v > 0` (what the inspector bar draws). They are
  the same number whenever every entry is positive, which is the normal case. `tests/test_people.py` pins the
  relationship, so do not "fix" one to match the other.
- `history.SIGNALS` is append-only too, and a signal a baseline never recorded is never reported as newly
  gained.
- `LEGEND_SPEC` is 53 rows, and the legend-to-layer description is `viewer/js/main.js::LEGEND_KEYS` — that
  table, not any prose, is the map. `LEGEND_KEYS` has a row for each of them, and the two tables are held
  together by `tests/test_third_layer.py::MirrorTests`. The rows the most recent batch added, and where each draws:
  `zombie` → the `zombie-marks` prop cluster (an empty plot: kerb, bare slab, sign, sized by the file's own
  footprint); `reverts` → the `revert-marks` cluster (a roof hook block and counterweight, cool iron to hot
  red by ratio); `cohesion` → `district-cohesion-edges` (a per-district kerb whose dashes break up as the
  folder's own import traffic falls — `unit: 'districts'`, so its guide count reads in folders, and cohesion
  `-1` draws nothing, because a folder that imports nothing has no traffic to be a share of and inventing one
  would contradict the number the analyzer refused to make). Alongside them `city.js` grew `grade-masts` (one
  survey mast per graded district, height ∝ its score against that district's own tallest building),
  `harbour-crates` / `harbour-gantries`, `census-colonnade`, `main-sequence-plane` / `main-sequence-dots`
  (both on the City Hall plaza, never on a district plate — both come from `_addCivicGrounds`),
  `district-zone-rings` (the zone-of-pain hatched kerb), `street-name-plates` (one instanced mesh for
  the whole network, each plate on the road it names and at that road's own `plinthTop` level), and the
  surveyor's furniture on the frame band: `scale-bar` (a round number of metres chosen from the city's
  own span, in six equal graduations), `north-mark` (along −Z, because the layout has no north) and
  `lens-key` (one chip per band of the active lens, recoloured with the city).
- **A cap that cannot count its tail records `dropped: null`, and must say so.**
  `manifest.caps` rows are `{ id, label, kept, dropped, note }` and a renderer must not print `null` as
  a number — `0 cut` is a measurement nobody made, so the panel prints *"tail not counted"* and the
  row's own `note` carries the reason. `main.js::renderCapsAudit` is the reader, and it always renders
  its "What was cut" group: an empty audit is the positive claim that nothing was cut, and a group that
  only appears when it has something in it cannot be told apart from one that failed to load.
- **`city.json` is plaintext even under `--encrypt`, so a row, a flag or a note that would name
  repository text has to go through the string table.** `manifest.caps`, `manifest.legend`,
  `manifest.orientation` and `manifest.flags.notes` are all in the clear in both builds and carry
  geometry, ids, counts and public prose. A note added straight into the manifest is a leak that ships
  in every encrypted build and reads as a consequence rather than a choice — `ext.bin` needed a reason
  and got one, and anything else needs its own.
- `analyzer/emit.py` reports its timings in **two** places, on purpose. `manifest["stages"]` is the
  pre-emit snapshot written by `history.StageClock`, and it deliberately **omits `emit`**: the clock
  holds the stages that finish before the manifest is written, so an `emit` figure there would be
  "elapsed into emit" dressed up as a measurement of emit. The real emit figure comes back on
  `EmitResult.stages`, which is Python-side only. Read the manifest for the pipeline and the result
  object for the emitter, and never move `emit` into the manifest copy.
- **There are two shared colour/geometry tables for the map, not one.** `city.js::lensColour` colours
  every building and the minimap calls it through the host's `colourOf`, so a lens is added there and
  never copied into `minimap.js`. Separately, `selection.js::MAP_STYLE` owns the map's *chrome* — the
  selection amber, the camera cone blue, the match dot, City Hall's disc, the note pin, the grade
  letter classes, the panel custom property and the plan arrow's bend, spread and head size — and
  `minimap.js` reads every one of them from there, including the two the stylesheet owns by name
  (`gradeClass`, `panelProperty`) read out of the sheet at paint time. Copying a hex out of
  `hud.css` into JavaScript is how two views of one city stop agreeing, and there is no test that
  notices a colour that simply stopped being drawn.
- The City Guide's `#guide-lens` and the Filter tab's `#lens-select` are one lens (`main.js::applyLens` keeps
  them, the key and the city in step; its options are copied from `#lens-select`). A fresh page opens on the
  reader's saved lens or `language`; `?selftest=1` always opens on `archetype`.
- Relationships are drawn for the selection only (`viewer/js/selection.js`). Never draw every import or co-change edge
  at once — that is the tangle the original skybridges were removed for.
- Relationship partners (hidden coupling, clone twins, tested-by) are emitted as building ids, never paths, and
  debt-marker text goes through the string table, so nothing leaks under `--encrypt`. `out/ext.bin` is the one
  deliberate exception and the one to remember: it is an **always-plaintext** extension table, written outside
  the encryption branch, so `ext:` filters keep working in a locked city. Everything else that is encrypted is
  `strings.bin`, `f/*.json` and `f/*.src`; everything else that is *not* is `city.json`, `d/*.json`,
  `index.json`, `imports.json`, `bridges.json`, `summary.json` and `census.json`, which carry geometry, ids,
  counts and HMAC-keyed paths rather than names. Don't add a new plaintext name table and call it a
  consequence — `ext.bin` needed a reason and got one; a second one needs its own.
- A building record's `source` names a payload **only when this build wrote it**, and
  `meta.sourceMode` is what decides that (`analyzer/emit.py::_source_pointer` reads it; it is not a
  field published for nobody). Under `--no-source` there are no `f/<id>.src` files at all and every
  record carries `"source": ""` — the same value a binary or zero-byte file has always carried, so
  a reader must test the string before fetching it, exactly as `loader.js::source` does. A record
  naming a file the emitter withheld is a 404, not a format variation.
- Nothing about the repository may reach `summary.json`, `imports.json` or `city.json` in plaintext under `--encrypt`:
  edges are building ids, summaries are HMAC-keyed, names go through the string table.
- Streets are `[x, y, w, h, class]` and regions carry `level`; anything drawn on the ground (district
  plates, roads, ground props) must sit on `plinthTop(level)` from `viewer/js/city.js`, or it is buried
  inside the plinth. Anything flat laid *on* a district plate needs real clearance above it (the selection overlay
  uses `GROUND_LIFT` = 0.3 m plus polygon offset): with a 0.5 m near plane a few centimetres z-fights away at range.
- Geometry must stay byte-identical between plain and encrypted builds; only labels/text change under
  `--encrypt`. Don't let `crypto.py` changes touch coordinates, sizes, or IDs.
- `analyzer/` must never write into the analyzed repo; output goes to `-o DIR` or the cache dir computed
  in `zion.py::cache_dir_for`.
- Nothing is committed as a generated demo city — don't add example `out/`/city artifacts to the repo.
