# REPO_PROFILE — zion

> Single source of truth for every implementer/verifier sub-agent in this improvement loop.
> Written from the 9 recon reports in `.improve/reports/`. If a rule here conflicts with a
> backlog item's acceptance criteria, the rule wins and the item is wrong.

---

## 1. Purpose

`zion` turns any git repository into an explorable 3D "code city". A stdlib-only Python
analyzer walks the repo and `git` history, computes structural / health / ownership / churn /
architecture / clone signals, and emits a static city (JSON chunks + source files + vendored
three.js viewer). The viewer renders folders as districts and files as buildings whose height is
the file's *logical* source lines. It also produces an architect's Markdown/JSON report and a
`--fail-on` CI gate.

## 2. Repo type

- **Primary:** CLI tool (`zion.py`, subcommands `stats|build|serve|report|bench|selftest`).
- **Secondary:** visualization / interactive web app (`viewer/`) and an importable but
  **unpackaged** Python library (`analyzer/`).

Implications: verification must exercise the CLI **and** the browser-rendered viewer. A change
to `analyzer/emit.py` can break the viewer even if Python tests pass, and vice versa.

## 3. Audience

Developers and engineering leads exploring an unfamiliar repository; tech leads wiring `zion
report --fail-on` into CI.

## 4. Verified commands

All generated output goes under `.improve/artifacts/`. **Never** write to the repo root,
`out/`, or `*.city.html` at the top level.

| Purpose | Exact command | Expected | Timeout |
|---|---|---|---|
| Fast smoke (< 10 s) | `python3 zion.py selftest --check && python3 zion.py build . -o .improve/artifacts/demo-city` | `ok`; city built, ~7.9 s, ~7.8 MB, ~109 buildings / 20 districts | 60 s |
| Fast test subset | `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_layout.py -q` | green | 120 s |
| **Full suite (canonical)** | `python3 -m unittest discover -s tests -p 'test_*.py'` | `Ran 458 tests … OK`, ~186 s | 600 s |
| Full suite (pytest, shows warnings) | `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests -q` | `461 passed` (+67 ResourceWarnings), ~165 s | 600 s |
| Test inventory | `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests --collect-only -q` | 461 | 120 s |
| Slowest tests | `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests -q --durations=15` | max ~8 s | 600 s |
| Build demo city | `python3 zion.py build . -o .improve/artifacts/demo-city` | exit 0 | 300 s |
| Single-file city | `python3 zion.py build . -o .improve/artifacts/demo-city.html --single-file` | exit 0 | 300 s |
| Text report | `python3 zion.py report . -f markdown` | exit 0 | 120 s |
| Serve viewer | `python3 zion.py serve . -o .improve/artifacts/demo-city --port 8842` | loopback only | 300 s |
| Serve static (alt) | `(cd .improve/artifacts/demo-city && python3 -m http.server 8899 --bind 127.0.0.1)` | loopback only | 300 s |
| Viewer harness (node) | `export PATH="/Users/pvrun/.nvm/versions/node/v24.21.0/bin:$PATH"` then `node tools/verify_city.mjs --city .improve/artifacts/demo-city --out .improve/artifacts/shots` | 15 states, 0 red, 153/153 self-test | 600 s |
| Viewer CLI help | `python3 zion.py --help` / `python3 zion.py build --help` | six subcommands | 30 s |

There is **no** lint, formatter, type-checker or Makefile in this repo. Absence is a finding,
not something to invent silently.

## 5. How to verify a change in this repo

three.js is **vendored** (`vendor/three@0.160.0`, importmap) — fully offline, no CDN, no npm.
Network is never required to view a city.

1. Python-only change → smoke check, then the full suite.
2. `analyzer/emit.py` or schema change → smoke check **and** reload the viewer; a schema field
   that Python emits and JS does not read (or vice versa) is silent breakage.
3. Anything visual/interactive → **Playwright** (see below), screenshots at **1280x900** and
   **390x844**, compare against `.improve/artifacts/baseline/`, require zero new console errors.
4. `docs/*.md` roadmap item → status must be updated in the same commit that implements it.

### Pre-change city comparison — use a worktree or a clone, never `git archive`

`git archive REV | tar -x -C DIR` **cannot** produce a pre-change city here. An archive carries
no `.git`, and the walker enumerates **git-tracked** files
(`analyzer/walk.py:171-182`, `git ls-files --cached --others --exclude-standard`), so what gets
built depends on where the extract lands. Both outcomes measured:

| where the extract sits | what `git ls-files` returns | what `zion` builds |
|---|---|---|
| inside this repo's gitignored `.improve/artifacts/` | 0 bytes — the enclosing repo's exclude covers it | **0 buildings in 0 districts** |
| `/tmp`-style scratch, no enclosing repo | fails, so the walker falls back to a disk walk | a city of 139 files with **no history** (`summary.json` `head: ""`, `headTs: 0.0`) |

Neither is the pre-change city of this repository, so a `diff -rq` against one is comparing a real
city with a wrong one. IMP-061 and IMP-002 both hit this; `verify-IMP-002.md` §8 has the
measurements.

```bash
S=<scratch dir outside the repo>
git worktree add --detach "$S/pre" <base-sha>          # 0.35 s, shares the object store
#   or: git clone -q --local --no-hardlinks . "$S/pre" # self-contained, same result
cp <untracked files the walk will pick up> "$S/pre/<same relative paths>"
python3 "$S/pre/zion.py" build "$S/pre" -o "$S/pre-city"
git worktree remove "$S/pre"
```

Verified: both recipes build 146 buildings / 21 districts, and both are byte-identical to each
other except `summary.json`, `census.json`, `city.json` and `strings.bin`. Two things still make a
naive comparison wrong:

- `--others` picks up untracked, non-ignored files, so a freshly written report changes the
  building count (144 → 146) and renumbers every `f/<id>.json`. Copy those files into the pre tree
  so both sides hold the same file set.
- `f/<id>.json` stores **interned string indices**, so one new name in `strings.bin` rewrites
  nearly every payload. Resolve the interned fields — building `path`/`language` and each floor's
  `name`/`doc` (`analyzer/emit.py:2644-2645`, `2700`, `2702`) — before comparing. Ignore
  `generated`, the salted `root` path hash and stage timings in `summary.json`/`census.json`, and
  `city.json`'s camera/bounds, which recompute from the city's extent when any building's logical
  height moves.

### Playwright works here

`pip3 install --user playwright` succeeded; chromium is cached at
`~/Library/Caches/ms-playwright/chromium-1223`. Run driver scripts as:

```bash
PATH="$HOME/Library/Python/3.9/bin:$PATH" python3 .improve/artifacts/capture_pass4.py
```

Working driver scripts already exist — read and adapt them, do not start from scratch:
`.improve/artifacts/capture_baseline.py`, `capture_pass2.py`, `capture_pass3.py`,
`capture_pass4.py`, `check_anchors.py`. They serve `.improve/artifacts/demo-city` over loopback
and write PNGs plus a machine-readable `capture-log*.json` (console errors, page errors, failed
requests, overflow measurements).

Known trap: **four baseline PNGs are byte-identical** — `?city=`/`?max=` states were never
actually varied during capture. Do not read an unchanged PNG as "the fix did nothing" or "the
state is fine".

## 6. Conventions and hard rules

Violating any of these is an automatic verification FAIL.

- **Stdlib only.** No new third-party runtime dependency. `playwright`/`pytest` are local
  dev-only tools, never imported by `zion.py` or `analyzer/`.
- **Python 3.9 must keep working** (local is 3.9.6; CI pins 3.12). No `match`, no `X | Y` in
  runtime-evaluated positions, no `tomllib` requirement (tests must degrade gracefully when no
  TOML parser resolves).
- Use `from __future__ import annotations` at the top of new modules, matching the codebase.
- Tests are run by `unittest discover`; write `unittest.TestCase` classes in
  `tests/test_*.py`. Do not introduce a pytest-only feature.
- Never commit generated cities (`out/`, `*.city.html` are gitignored; keep them that way).
- **The analyzer must never write into the repository it is analyzing.**
- Building height is **never** bytes-on-disk — it is logical source lines. Never regress this.
- `INDEX_COLUMNS`, `FLAG_*`, `SIGNALS` are **append-only**; bit 31 is reserved. Never reorder,
  remove, or reuse a flag bit — `city.json` format compatibility depends on it.
- Every legend entry needs exactly one of `LEGEND_KEYS` or `LEGEND_SPEC_NO_LAYER`.
- Self-test counts must be **derived** (`zion.py selftest`), never hardcoded or grepped.
  `python3 zion.py selftest --check` gates README/CLAUDE numbers against `viewer/js/main.js`.
- No npm, no CDN, no bundler. three.js stays vendored under `vendor/`.
- No mass reformatting. Never reformat or reflow a file you are not behaviourally changing.
- No public API / CLI flag / output-format breakage without a documented migration path.
- Do not add TODO/FIXME comments; do not leave debug logging, `console.log`, or scratch files.
- Do not edit `vendor/`, `out/`, or anything under `.improve/artifacts/` (read artifacts only).

## 7. Areas to avoid

`vendor/` · `out/` · `*.city.html` at top level · `.improve/artifacts/` (read-only) ·
`_site/` (GitHub Pages output) · `.git/` · the pre-push hook installed by this loop.

## 8. Known pre-existing failures and warnings

**A verifier must not attribute these to a new change.**

1. ~67 `ResourceWarning: unclosed file` from `open()` calls in the test suite.
2. `test_cli.py` serve tests hardcode ports (8931 and others). If anything holds the port, the
   test fails with a connection error. Kill stray servers, or report it as pre-existing.
3. All four subcommands exit 1 **with a traceback** on a bad path instead of a friendly error.
4. `python3 zion.py bench` with no args takes ~148 s and ~316 MB.
5. `pytest` collects 3 tests from a fixture file because there is no `conftest.py`
   (`unittest discover` sees 458, pytest sees 461).
6. `README.md:40` has an unclosed code fence that hides 20 subsequent headings.
7. `report --fail-on cycles` exits 1 on this repo as-is (1 real import cycle) — any cycles gate is
   red before anyone changes anything.
8. `python3 zion.py stats .` prints many informational `note:` lines about unmeasurable signals on
   a shallow repo. Expected, not a failure.
9. `node` is **not on the default PATH**; nvm is at
   `/Users/pvrun/.nvm/versions/node/v24.21.0/bin`.
10. `viewer/detail.html?b=does-not-exist` prints "Building NaN was not found in this city." and
    wedges the heading on `loading…`; `?d=<name>` silently does nothing.
11. The legend renders 18 group headings for 7 groups.
12. `sample-zion.png` in the README shows a UI that no longer exists.

**Roadmap status (do not re-propose as new):** 51 roadmap items across
`docs/VISUALIZATION_ROADMAP.md` (27) and `docs/FEATURES.md` (24) are **NOT DONE** — these are
excellent, pre-vetted backlog candidates. A further 18 items still labelled `todo` in
`docs/FEATURES.md` have actually landed and must NOT be rebuilt. Seven `done` labels in
`docs/FEATURES.md` are wrong (Z-204, Z-206, Z-215, Z-224, Z-232, Z-271, Z-218). Ground every
roadmap-derived item against `recon-viewer.md` section B, `recon-analyzer.md` and
`recon-cli-docs.md` before writing it.

## 9. Grounded finding hotspots

| file:line | Finding |
|---|---|
| `analyzer/walk.py:141-162` + `analyzer/emit.py:2628` | Tracked symlinks are followed and the **target's file contents are inlined into the city**. Reproduced: `out/f/0.src` contained `SECRET_TOKEN=AKIA…`. CI publishes `_site`. Highest-severity finding in the repo. |
| `analyzer/history.py:259` + `zion.py:40` | History baseline is keyed on path only. Reproduced: repo replaced at the same path → fabricated `added:[0] removed:[[63,2]]`. |
| `zion.py:40` | No guard: `-o` inside the analyzed repo self-amplifies — 142→334→718 files over 3 builds, 14 MB. |
| `analyzer/parse/markup.py:44-56` | Fenced code excluded from `logical_loc`; an unclosed fence hides the whole tail (this repo's own README). |
| `analyzer/architecture.py:862` vs `analyzer/clones.py:36,242` | Clone thresholds in `.zion/rules.json` are inert; the note prints a bar the detector never uses. `clone_twin()` is dead. |
| `analyzer/parse/brace.py:51-56` | `_RE_METHOD_FORM` is quadratic on whitespace runs (ReDoS-prone). |
| `analyzer/parse/tabular.py:124` | Per-character JSON scan. |
| `analyzer/emit.py:2828,3009` + `:1644` + `:2628` | Manifest built twice, README purpose computed 4×, every file read twice (measured). |
| `viewer/js/main.js:2568` | `disposeGroup` never disposes `customDepthMaterial`; `viewer/js/facade.js:462` mints one per mesh and the tour rebuilds the city (measured at ~0.08-0.11 Hz in IMP-061's verification, not the ~1.7 Hz originally claimed) → unbounded leak. |
| `viewer/js/loader.js:62` | File-supplied `count` → `new Array(count)` with no bound. |
| `viewer/js/main.js:114` | `setPixelRatio` set once; DPR changes never picked up. |
| `viewer/js/collision.js:30` | `building.x` unguarded → `NaN` cell key, silently non-solid. |
| `viewer/js/main.js:8175` | `camera.far` / `fov` unguarded. |
| `zion.py:279` | `getattr(args,"passphrase")` is always `None` on the real build path. |
| `zion.py:427` | `serve` port clash produces a traceback, exit 1. `--fail-on nonsense` exits 0. |
| `analyzer/report.py:712-715` | The gate accepts **79** `--fail-on` conditions (26 bare + 26 `<signal>-up` + 25 `new-<signal>` + 2 budget), derived from `TOTAL_KEYS`/`SIGNAL_ALIASES`/budget spellings; `--help` still documents only 13 (that is IMP-010). An earlier recon said 24 — that figure was wrong. |
| `zion.py` / `viewer/js` | `build_single_file` holds 4 hardcoded HTML literals. |
| `viewer/js` | 3 note anchors are broken. |
| `viewer/js/main.js:617-624` | Legend group heading logic emits a heading whenever the group differs from the previous entry; `city.json`'s legend is not group-contiguous → 18 headings for 7 groups. |
| `viewer/js/main.js:5256` | Interior aim is overwritten every frame (self-documented in code). |
| `viewer/js/tour.js:864` | Tour captions never name a file. |

### Cross-language contracts with no machine check

**C14** (JS/Python PBKDF2 + AES-GCM interop — highest risk), **C2** (`FLAG2_*`; **3** entries at bits 0-2 — the recon's "31" was the *first* mask's count, now covered by `tests/test_third_layer.py::Flag2MirrorTests`),
**C17** (4 hardcoded HTML literals in `build_single_file`), **C15** (note anchors; 3 broken),
**C4**, **C10**, **C11**, **C18**. **C5**'s test iterates an empty set, so it asserts nothing.

### Dead code (confirmed)

`analyzer/parse/filenames.py` (test-only, duplicates `analyzer/metrics.py:33-53`) ·
`architecture.clone_twin` · `testmap.district_test_coverage` ·
`owners.folder_authors` / `folder_recent_authors` · `analysis.folder_ownership_gini` ·
`main.js` `layerOff` / `startTour` · `state.tourFrozen` · `globalThis.zion` back door in
`labels.js:169` · plus 7 uncalled exports, 3 unreachable blocks and 8 duplicated JS helpers
(see `recon-viewer.md` section D and `recon-analyzer.md`).
`viewer/detail.html` is effectively unreachable as a standalone document:
`main.js:3229` always short-circuits to the in-page overlay.

## 10. Test-suite map

22 test files, 461 tests under pytest (458 under `unittest discover`). **No tests exist for**
`analyzer/history.py` (its traversal guard and `CENSUS_LIMIT=30` have never executed),
`analyzer/metrics.py`, or `analyzer/report.py`. The 23 `viewer/js/` modules have **no executable
test**; `tools/verify_city.mjs` is green but not wired into CI and requires node.

Helpers: `tests/support.py`, `tests/capture.py`, `tests/capture_hall.py`, `tests/fixtures/`.