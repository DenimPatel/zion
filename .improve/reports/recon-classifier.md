# Recon — Classifier

Repo: `/Users/pvrun/Desktop/Denim/git/zion` · origin `https://github.com/DenimPatel/zion.git`
Branch at scan: `improve/auto-20261002` (branch point `ca6db55` from `main`)
Date: 2026-10-02

---

## 1. Purpose

Zion turns any source repository into an explorable 3D city. A Python analyzer walks the repo
through `git ls-files`, parses each file for logical source lines / floors / comments
(`analyzer/parse/`), pulls authorship, churn, co-change, fix and revert history from one
`git log --numstat` pass, computes architect's signals (hotspots, bus factor, import cycles via
Tarjan, blast radius, clone twins, layering violations, folder grades, main sequence, undeclared
deps), lays folders out as a nested treemap of districts, and emits a JSON manifest + per-district
chunks. A vendored-three.js viewer then renders that data as a walkable/flyable city where a
building's height is its logical source lines, its lit windows are its documented ratio, and
cranes, smoke, pennants, kerbs, harbours and census colonnades encode the health signals. The
same analysis is also available as a text/JSON/Markdown report and as a CI gate
(`--fail-on …`).

## 2. Audience

- **Runners:** developers and architects who want to read a repository's structure, ownership,
  hotspots, debt and dependency shape by flying over it, or who want a `report`/`--fail-on` gate
  in CI. The author is the sole visible committer (`DenimPatel`), with `claude/*` feature branches
  merged via PRs #2–#5.
- **Readers of the README:** a newcomer evaluating the tool — the README is written as an essay
  that argues each encoding ("X looks like Y because Z") and defends the design decisions, so it
  doubles as design rationale.
- **Maintenance audience:** an AI agent working in the tree. `CLAUDE.md` is explicitly "guidance to
  Claude Code", and it is the real style/contract document (397 lines, 30+ "key invariants").
- **Public audience:** anyone via the weekly-published GitHub Pages city of vLLM
  (`.github/workflows/pages-vllm.yml`, python 3.12, weekly cron + push-to-main).

## 3. Repo type

- **Primary: CLI tool.** `zion.py` is the only entry point; six subcommands
  (`stats`, `build`, `serve`, `report`, `bench`, `selftest`).
- **Secondary: visualization / interactive.** `viewer/` is a full 3D web app (26.9k lines of
  vanilla ES modules, three.js, WebGL, 2D-canvas minimap) that is the product's face, even though
  it is only reached by opening a built city over HTTP or as one `--single-file` `city.html`.
- **Secondary: library-shaped analysis package.** `analyzer/` is importable Python
  (`analyzer.metrics.analyze`, `analyzer.layout.build_layout`, `analyzer.emit`, …) and is
  structured as a library, but it is **not packaged**: no `pyproject.toml`, `setup.py`,
  `requirements.txt` or `__main__`, no version constant, no entry-point metadata. Import-by-path
  only.
- Not: web app/backend, static/docs site, ML/data-science, notebooks, course/tutorial, pure
  documentation.

## 4. Maturity: **actively developed** (single-author, pre-1.0, no releases)

Evidence:

- **55 commits total, all within ~2 weeks** (2026-09-18 → 2026-10-01). First commit is
  "Phase 1: analyzer, parsers, metrics, layout, emit, stats CLI" — the project was built in
  numbered phases and is still in them.
- **No version tags, no `--version` flag, no CHANGELOG, no LICENSE file, no CONTRIBUTING, no
  pyproject/package.json.** Nothing is released; `origin/main` is the only published surface plus
  the GitHub Pages demo.
- **Tests are real and green: 458 tests across 20 modules, `OK` in 307 s** (I ran
  `python3 -m unittest discover -s tests -p 'test_*.py'`). Stdlib `unittest` only, with committed
  fixture repos under `tests/fixtures/tiny-repo/`, golden-file city assertions, and
  `test_third_layer.py::MirrorTests` holding the analyzer↔viewer contract tables together.
- **The viewer has its own 153-step in-page self-test** (`?selftest=1`), derived-and-gated by
  `python3 zion.py selftest --check`, which fails CI-style if a number in README.md or CLAUDE.md
  disagrees with the tree. That is a maturity signal in itself: the docs are machine-checked
  against the code.
- **A dev-only Playwright harness** (`tools/verify_city.mjs`, 15 named states) plus
  `tests/capture.py` / `capture_hall.py` CDP screenshot tools.
- **Measured benchmarks** committed in `bench/results.md` (28-file, 357-file and synthetic 50k
  repos; build times, draw calls, resident counts).
- **A live, substantial backlog**: `docs/FEATURES.md` is a 133-item spec (40 done / 93 todo, each
  naming the exact test that would close it); `docs/FEATURE_IMPROVEMENTS.md` is the 175-item
  generation-one history; `docs/VISUALIZATION_ROADMAP.md` is an explicitly-archived plan.
- Code size: `analyzer/` 14.2k lines Python, `viewer/js/` 26.9k lines JS, `tests/` 12.3k lines
  Python, `zion.py` 745 lines. Single huge files: `viewer/js/main.js` (378 KB), `analyzer/emit.py`
  (156 KB), `viewer/js/city.js` (209 KB).

Not experimental (458 green tests + machine-checked docs), not stable (no release, no version, no
compat promise, 93 open spec items, 2-week-old history).

## 5. Languages & frameworks

- **Python, standard library only.** No third-party packages anywhere in the analysis path; the
  suite is `unittest` discovery, not pytest. Every module uses `from __future__ import annotations`,
  so the `int | None` style annotations work on the interpreter present here. **Local
  `/usr/bin/python3` is 3.9.6 and the whole suite passes on it; CI pins 3.12.** No
  `requires-python` is declared anywhere, so 3.9+ is de facto the floor.
- **JavaScript, ES modules, no framework, no bundler, no build step.** `viewer/js/main.js` is the
  orchestrator; `city.js` builds one `InstancedMesh` per archetype per LOD tier across **three**
  tiers (`near`/`mid`/`far`), budgeted per district. `facade.js` shades walls per-fragment from
  each building's own metrics. `facets.js` implements the filter/query language.
  **three.js is the only third-party JS, and it is vendored**: `vendor/three.module.js` is
  `three@0.160.0` (`npm pack three@0.160.0`, SHA-256 prefix `76dea8151bc9352a`, MIT), wired in via
  an `<script type="importmap">` mapping the bare specifier `"three"` to the local file. **No CDN,
  no `package.json`, no `node_modules`, by deliberate offline-first policy** (documented in
  `vendor/PROVENANCE.md`).
- **Browser APIs used:** WebGL (three), WebCrypto `decrypt`/`deriveKey` for `--encrypt` cities,
  `fetch` for chunk streaming, `localStorage` for notes (`notes.js`), URL hash for saved views
  (`views.js`), 2D canvas for the minimap.
- **HTML:** `viewer/index.html` (the city: `<canvas id="scene">` + title bar + City Guide with
  Read-the-city / Health / Filter tabpanels + inspector) and `viewer/detail.html` (the per-file
  detail report page). `index.html` deliberately holds an **empty** `#filter-help-body`; help is
  generated from `facets.js::HELP` so it cannot drift.
- **CSS:** one stylesheet, `viewer/css/hud.css` (1,666 lines, 57 KB), two media queries
  (`max-width: 900px` and `prefers-reduced-motion`).
- **Node, dev-only:** `tools/verify_city.mjs` (Playwright resolved from a global `@playwright/mcp`,
  `$ZION_PLAYWRIGHT` override, never writes into `node_modules`). Node/npm are deliberately
  **unused at build time** even though they are installed.

## 6. Public surfaces

**CLI** (`zion.py`, `prog="zion"`). Common to every subcommand: positional `repo`,
`--include-noise`, `--district-depth N`, `--max-buildings N`.

| subcommand | flags |
|---|---|
| `stats` | `--json` |
| `build` | `-o/--output`, `--compare REV`, `--encrypt`, `--single-file`, `--no-source` |
| `serve` | `-o`, `--compare`, `--encrypt`, `--single-file`, `--no-source`, `--port` (default 8765), `--open`, `--no-rebuild` |
| `report` | `--format md\|json`, `-o/--output`, `--compare REV`, `--baseline FILE`, `--fail-on LIST` |
| `bench` | `action` (`choices=["generate"]`), `--files` (50000), `--dir` |
| `selftest` | `--check` |

**Environment variables:** `ZION_CACHE` (city output dir; default `~/.cache/zion/<slug>-<sha10>`),
`ZION_PASSPHRASE` (encryption), `ZION_PLAYWRIGHT`.

**Viewer entry points:** `viewer/index.html` (served at `/`), `viewer/detail.html` (per-file
report). The served artifact is a directory of `index.html` + `city.json` + `index.json` +
`d/NNNN.json` district chunks + `f/NNNN.json` / `f/NNNN.src` floor detail + `summary.json`,
`census.json`, `imports.json`, `bridges.json`, `strings.bin`, `ext.bin`, `css/`, `js/`,
`vendor/three.module.js`; or a single inlined `city.html` with `--single-file`.

**URL query parameters** (read once in `main.js`; unknown ones are inert):
`?selftest=1`, `?bench=1`, `?maxres=N`, `?shadows=0`, `?capture=1`, `?rawkey=<base64url>`
(dev/CI only), `?pass=<passphrase>`. **Reader state travels in the fragment**, not the query, and
round-trips through *Copy view link*.

**Keyboard:** `W A S D`, `Q/E`, `V` fly⇄walk, `O` orbit, `P` plan view, `R` frame, `M` minimap,
`Ctrl+K` / `/` go-to, `E` enter building, `U` unlock, `[` `]` floor change, `T` tour, `N` next
stop, `C` City Hall, `L` guide, `F` capture mouse, `Esc` release. Mouse: drag-look, click-inspect,
minimap click-to-fly.

**Programmatic contract** (what a downstream consumer would parse, not a packaged API):
`analyzer.metrics.analyze`, `analyzer.layout.build_layout/choose_depth/district_counts`,
`analyzer.emit` (`LEGEND_SPEC`, `FLAG_BITS`/`FLAG2_*`, `INDEX_COLUMNS`, `manifest.caps`,
`manifest.stages`), `analyzer.history` (`StageClock`, census), `analyzer.crypto.derive_key`,
`analyzer.report`. Plus the `report` subcommand's Markdown/JSON and the `--fail-on` CI gate.

## 7. Conventions & guardrails

**No CONTRIBUTING, no commit template, no editorconfig.** Commit style is free-form and
inconsistent: `Phase 7: real AES-256-GCM…`, `Add: HQ city hall`, `Doc: visualization roadmap`,
`Make zion serve restartable and concurrent`, plus GitHub merge commits and `claude/*` branches.
No conventional-commit or signed-off requirement is documented.

The real conventions live in `CLAUDE.md` § *Key invariants to preserve* (30 bullets) plus
`README.md`. The hard rules, quoted short:

- "Building height is always **logical source lines** … never bytes on disk — don't reintroduce
  byte-size-based height." (only exception: a binary monument formula, which is "a *category*, not
  a measurement")
- "`analyzer/` must never write into the analyzed repo; output goes to `-o DIR` or the cache dir."
- "Nothing is committed as a generated demo city — don't add example `out/`/city artifacts to the
  repo." (`out/` is gitignored)
- "Pure standard library. No `npm`, no `node_modules`, no third-party packages, no install step."
  Node is a **development dependency only**.
- "**There are three LOD tiers, not two**" and the LOD budget is **per district**, not global.
- "`INDEX_COLUMNS` and `FLAG_*` are **append-only** … a new flag goes in `FLAG2_*` starting again
  at bit 0 … **never into bit 31**, and never renumbering an existing bit. The first 21 columns
  are frozen and `test_emit` pins them." `history.SIGNALS` is append-only too.
- "Do not count these by hand with `grep -o "check("`" — self-test totals are **derived** by
  `zion.py selftest` and gated by `--check`.
- A new legend entry needs **exactly one** of a `viewer/js/main.js::LEGEND_KEYS` row **or** an
  `emit.py::LEGEND_SPEC_NO_LAYER` entry, "never both"; a new query word's help text "comes from
  `facets.js::HELP`", never a hand-written list in `index.html`.
- "Relationships are drawn for the selection only … Never draw every import or co-change edge at
  once."
- "**A cap that cannot count its tail records `dropped: null`"** and must render as *"tail not
  counted"*, never `0 cut`.
- "**`city.json` is plaintext even under `--encrypt`**" — anything naming repository text goes
  through the string table; "Don't add a new plaintext name table and call it a consequence."
  `out/ext.bin` is "the one deliberate exception … the one to remember".
- "Geometry must stay byte-identical between plain and encrypted builds; only labels/text change."
- "**A self-test that stops early with no failures is itself a failure**"; every awaited promise
  goes through `bounded()`.
- "**A prop cluster that nothing qualifies for is not built**" — assert implications in both
  directions; "the city never creates an empty `InstancedMesh` to prove a layer exists."
- "The `draw-calls` gate protects a **property, not a number** … Do not 'fix' a rising count by
  lowering the ceiling until it is green."
- Analyzer thresholds are "**constants with a reason**. Do not tidy them" (each is enumerated with
  its justification).
- Tests run by **discovery**: `python3 -m unittest discover -s tests -p 'test_*.py'`.
  `python3 -m unittest tests.test_layout` "does **not** work and never has" (`tests/support.py`
  puts the repo root on `sys.path`, not `tests/`). `-k` filters.
- There must be no `bench run` in `choices`: "a subcommand that is advertised and can only print
  *not implemented yet* is worse than an absent one."

## 8. What this repo is NOT (out of scope to change)

- **Not a web application or service.** There is no server framework, no backend, no database, no
  API routes. `zion serve` is a static `http.server`-style file host for a built city, bound to
  loopback, and it refuses to bind if the build failed. No auth, no user accounts, no persistence
  beyond the reader's own `localStorage`/URL hash.
- **Not a distributed library or SDK.** No packaging metadata, no version, no install path, no
  public API stability promise. `analyzer/` is internal; importing it is possible but not a
  supported surface.
- **Not a dependency-manifest change.** `requirements.txt` / `pyproject.toml` / `package.json`
  must stay absent: adding one contradicts the documented core promise.
- **Not an ML/data-science or notebook project.** No models, no training, no datasets, no
  notebooks-as-content (the `.ipynb` parser is a fixture-tested *input* format, not a repo
  convention here).
- **Not a docs or course site.** `docs/*.md` are internal backlog archives (133/175 items), not
  user documentation; the user documentation is the 1,538-line README. `docs/VISUALIZATION_ROADMAP.md`
  is explicitly "**the archive, not the plan**".
- **Not a multi-package/monorepo.** Single Python package, single static site, one vendored
  third-party file.
- **Not CI-tested.** The only workflow deploys the vLLM city to GitHub Pages (push, weekly cron,
  `workflow_dispatch`). **There is no workflow that runs the 458 tests** — the suite is a local
  convention, not an enforced gate. Adding one would be a new feature, not a repair.
- **Not a licensed/open-source project.** No `LICENSE` file; only `vendor/three.LICENSE.txt`
  (MIT, for the vendored three.js). Treat redistribution terms as unspecified.
- **Generated artifacts are not source.** `out/`, `*.city.html`, `bench/tmp/`, `.playwright-mcp/`,
  `.pytest_cache/`, `.improve/artifacts/` are all gitignored working output. `sample-zion.gif` /
  `sample-zion.png` are the committed README media.
- **`.kilo/` is agent scaffolding**, not part of the project (gitignored worktree metadata for
  Kilo/Claude worktrees).
- **Not a place to "modernize" the stack.** Swapping vendored three.js for a CDN, the pure-Python
  AES-GCM for `cryptography`, vanilla JS for a framework, or `unittest` for pytest would each
  break a documented invariant, not improve the project.
