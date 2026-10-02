# Recon: Runbook — how zion is installed, built, run, tested, linted, served

Date: 2026-10-02. Repo: `/Users/pvrun/Desktop/Denim/git/zion` @ `ca6db55`.
Environment: macOS (darwin), Python 3.9.6 at `/usr/bin/python3`, no install step, no virtualenv, no dependencies.

## Headline

There is nothing to install. Analysis side is pure Python standard library; the viewer is vanilla
ES-module JS with a vendored `three.js`. No `package.json`, `pyproject.toml`, `setup.cfg`,
`requirements.txt`, `Makefile`, `tox.ini`, `.flake8`, `mypy.ini`, or `.pre-commit-config.yaml`
exists anywhere in the tree. The only "build" is `python3 zion.py build <repo>`, which analyzes a
repository and emits a static city directory.

## Command table

| purpose | exact command | timeout | exit code | notes |
| --- | --- | --- | --- | --- |
| help | `python3 zion.py --help` | 60s | 0 | lists 6 subcommands: `stats build serve report bench selftest` |
| no args | `python3 zion.py` | 60s | 2 | `error: the following arguments are required: command` |
| derive viewer self-test totals | `python3 zion.py selftest --check` | 120s | 0 | 157 distinct check names, 200 call sites, plain 153 / encrypted 161; holds README.md:1225,1226,1245 and CLAUDE.md:63,73,74,78 |
| text report on self | `python3 zion.py stats .` | 300s | 0 | ~7.7s; output saved to `.improve/artifacts/stats-self.txt` |
| build a city | `python3 zion.py build . -o .improve/artifacts/demo-city` | 600s | 0 | 7.9s; 109 buildings in 20 districts; 7.8 MB city; 4.4 MB source |
| build single file | `python3 zion.py build . -o /tmp/zion-single --single-file` | 300s | 0 | 5.0s; `city.html` 11.3 MB with 255 payload files inlined |
| build encrypted | `ZION_PASSPHRASE='x' python3 zion.py build . -o /tmp/zion-enc --encrypt` | 300s | 0 | 13.5s, of which 8.3s is AES-GCM; emits `index.html` + `detail.html` only |
| architect report | `python3 zion.py report . --format json -o .improve/artifacts/report-self.json` | 300s | 0 | ~9s |
| CI gate (fires) | `python3 zion.py report . --fail-on cycles` | 300s | **1** | this repo has 1 import cycle; gate is functional |
| CI gate (quiet) | `python3 zion.py report . --fail-on hub-size` | 300s | 0 | unknown gate name is ignored, not an error |
| serve existing build | `python3 zion.py serve . -o .improve/artifacts/demo-city --no-rebuild --port 8842` | 120s | n/a (server) | prints `Zion serving …` + `http://127.0.0.1:8842/`; HTTP 200 |
| serve refuses empty dir | `python3 zion.py serve . -o /tmp/nope-city --no-rebuild --port 8843` | 60s | 2 | `error: … there is no /tmp/nope-city/city.json …; not serving` |
| raw static serve | `python3 zion.py build . -o .improve/artifacts/demo-city && (cd .improve/artifacts/demo-city && python3 -m http.server 8899 --bind 127.0.0.1)` | 600s | 0 | `/` -> 200, `/vendor/three.module.js` -> 200 |
| bench repo (script) | `python3 bench/generate_repo.py /tmp/zion-bench-repo --files 300 --commits 5` | 300s | 0 | 312 files + 5 commits, ~1.0s |
| bench repo (CLI) | `python3 zion.py bench generate --dir /tmp/r --files 200` | 300s | 0 | 208 files + 40 commits, ~6.6s. Note: `bench generate` takes `--dir`, not a positional path |
| full suite (stdlib) | `python3 -m unittest discover -s tests -p 'test_*.py'` | 600s | **1** | `Ran 458 tests in 186s`; 1 failure (port 8931, environmental — see below) |
| full suite (pytest) | `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests -q` | 600s | **1** | `1 failed, 460 passed, 67 warnings in 163s`; same single failure |
| single module | `python3 -m unittest discover -s tests -p 'test_golden.py'` | 300s | 0 | `Ran 20 tests in 9.2s` |
| single test by name | `python3 -m unittest discover -s tests -p 'test_golden.py' -k town_hall` | 300s | 0 | documented form works |
| fast pair | `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_cli.py tests/test_layout.py -q` | 600s | **1** | 27.5s; 21 passed + the port-8931 failure |
| collect only | `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests -q --collect-only` | 300s | 0 | 461 collected in 0.45s |
| viewer harness | `export PATH="/Users/pvrun/.nvm/versions/node/v24.21.0/bin:$PATH" && node tools/verify_city.mjs --city .improve/artifacts/demo-city --out .improve/artifacts/shots` | 600s | 0 | 15 states, `statesRed 0`, `consoleErrors 0`, `pageErrors 0`, `selfTest 153/153 complete=true ok=true`; 16 PNGs + `verify-report.json`, 9.7 MB |

## Verified working

- `python3 zion.py {stats,build,serve,report,bench,selftest}` — all six subcommands run clean on
  Python 3.9.6 stdlib. No install step, no network, no `node`.
- `python3 zion.py selftest --check` exits 0: README.md and CLAUDE.md self-test totals currently
  agree with the derived values from `viewer/js/main.js`. This is the cheapest real gate in the repo.
- `python3 zion.py build . -o DIR` — 7.9s on this repo, produces a self-contained city.
- `python3 zion.py serve` — binds loopback, serves the build, HTTP 200, and exits 2 rather than
  printing a URL when there is no `city.json`.
- `python3 -m unittest discover -s tests -p 'test_*.py'` — the documented canonical test command
  (CLAUDE.md:40). 458 tests.
- `pytest tests -q` — 461 tests collected (3 more than unittest; pytest also collects test-shaped
  methods unittest's loader does not, e.g. fixtures/parametrised cases).
- `tools/verify_city.mjs` — **runs green**. This corrects the earlier claim that node is unavailable.

## Broken / missing

- **`tests/test_cli.py::ServeTests::test_a_failed_build_stops_before_the_server_binds` fails.**
  Not a code regression. The test builds with `--compare no-such-revision`, asserts `serve` exits 2,
  then asserts nothing is listening on `127.0.0.1:8931`. A stray `python3 -m http.server 8931 --bind
  127.0.0.1` (PID 59893, started 22:55 by an earlier session) already holds that port, so
  `socket.create_connection` succeeds and the `assertRaises(OSError)` fails. Evidence:
  `lsof -nP -iTCP:8931 -sTCP:LISTEN` shows the listener; the test's own `server.proc.wait()` returns
  the expected code 2 and stderr contains `build failed` / `no-such-revision`. Kill the stray server
  or the test passes.
- **No lint, format, or type-check tooling exists.** No `ruff`/`mypy`/`black`/`flake8`/`eslint`
  config, no `pyproject.toml`, `setup.cfg`, `requirements.txt`, `package.json`. Nothing to run.
  This is a finding, not a gap in my search: the tree is stdlib-only by design and CI does not lint.
- **`python3 -m unittest tests.test_layout` fails** with `ModuleNotFoundError: No module named
  'support'` — documented at CLAUDE.md:59. `tests/support.py` puts the repo root on `sys.path` but
  not `tests/` itself. Use discovery, never module paths.
- **`zion.py bench generate` accepts no positional path.** `python3 zion.py bench generate /tmp/x`
  exits 2 with `unrecognized arguments`. Use `--dir /tmp/x`.

## Entry points

`zion.py` is the single CLI (32 KB, `argparse`, six subparsers). It wires the `analyzer/` pipeline
into the `viewer/` static bundle. No other executable entry points exist except `bench/generate_repo.py`
and the two dev capture scripts. There is no daemon, no config file, no plugin loader.

- `stats <repo> [--json]` — analyze, print, write nothing.
- `build <repo> [-o DIR] [--district-depth N] [--include-noise] [--encrypt] [--single-file] [--compare REV]`
  Without `-o` it writes to `cache_dir_for(repo)`: `$ZION_CACHE`, else `~/.cache/zion/<slug>-<sha10>`.
  **Not** `$CWD/out`. With `-o DIR` the city lands in `DIR`.
- `serve <repo> [-o DIR] [--port N] [--no-rebuild] [--open] [--encrypt] [--single-file] [--no-source]`
  Builds first, then serves on `127.0.0.1` (default port 8765).
- `report <repo> [--format md|json] [-o FILE] [--compare REV] [--baseline FILE] [--fail-on LIST]`
  The CI gate. Exits 1 when a named condition holds.
- `bench generate [--dir DIR] [--files N]` — synthetic repo generator only.
- `selftest [--check]` — parses `viewer/js/main.js::runSelfTest`, needs no browser and no city.

## Demo flow

`build` emits a **directory**, not a single `.city.html`:

```
city.json          manifest
summary.json       metrics the report and the viewer both read
index.html         viewer entry (17.9 KB, already carries the importmap)
detail.html        building detail page
index.json census.json imports.json bridges.json ext.bin strings.bin
css/hud.css  js/*.js  js/parts/*.js  vendor/three.module.js   # copies of viewer/
d/…  f/…             per-district / per-file payload JSON (one dir each, 219 and 230 entries here)
```

`--single-file` additionally inlines all 255 payloads into `city.html` (11.3 MB). `.gitignore`
excludes `out/` and `*.city.html`, so neither plain nor single-file builds dirty the tree by default.

Measured: this repo, 7.9s wall, **7.8 MB city + 4.4 MB source, 109 buildings, 20 districts**.

## Serving the viewer

Static site, fully offline. `index.html` declares an importmap pointing `"three"` at
`./vendor/three.module.js` — a local file. Grepping `viewer/` for `http(s)://` finds only the SVG
XML namespace URI (`http://www.w3.org/2000/svg`), which is an identifier, never fetched. **No CDN,
no network dependency.** `python3 -m http.server` is sufficient and is enough for module imports,
which `file://` would block.

```bash
python3 zion.py build . -o .improve/artifacts/demo-city
(cd .improve/artifacts/demo-city && python3 -m http.server 8899 --bind 127.0.0.1)
# -> http://127.0.0.1:8899/
```

Equivalent one-liner through the CLI: `python3 zion.py serve . -o .improve/artifacts/demo-city --port 8842`.

## Lint / format / type-check

**Nothing exists.** No config file for any of ruff, mypy, black, flake8, pylint, eslint, or
prettier; no `package.json`; no `Makefile`; no `tox.ini`. The only automated gates that exist are
`zion.py selftest --check` (docs-vs-derived numbers) and `zion.py report --fail-on` (analysis
conditions). Treat "lint passes" as not applicable in this repo.

## CI

One workflow, `.github/workflows/pages-vllm.yml`. It **does not run the test suite**.

- triggers: `workflow_dispatch`, push to `main`, weekly cron
- ubuntu-latest, `actions/setup-python@v5` with **Python 3.12**
- checks out `vllm-project/vllm` into `vllm/` with `fetch-depth: 0`
- builds: `python3 zion.py build vllm -o _site`
- uploads `_site` and deploys to GitHub Pages

So CI exercises exactly one of the six subcommands, on a different interpreter than the one available
locally (3.12 vs 3.9.6), against a repository that is not in this tree. **No local command from
README/CLAUDE.md is run by CI**, and conversely nothing CI does is reproducible offline. There is no
lint job, no test job, no `pytest`/`unittest` invocation.

## Pre-existing failures & warnings

1. `tests/test_cli.py::ServeTests::test_a_failed_build_stops_before_the_server_binds` — fails
   because port 8931 is occupied by a stray `python3 -m http.server 8931` (PID 59893). Environmental.
2. `67 ResourceWarning: unclosed file` under pytest `-W default`. All of the same shape: tests read
   viewer sources with `open(...).read()` and never close, e.g. `tests/test_third_layer.py:307`
   (`viewer/js/facets.js`) and `:312` (`viewer/js/main.js`). 14 such unclosed `open()` calls across
   `tests/`. Pre-existing; do not attribute to new work. `unittest` hides them because it does not
   surface `ResourceWarning` by default.
3. One conditional skip exists and does **not** fire here:
   `tests/test_trade_and_clones.py::PyprojectReaderTests::test_both_paths_agree_on_a_well_formed_file`
   skips when `_toml_parser()` returns `None` (3.9 with no `tomli` installed). In the verbose log it
   reports `ok`, so a TOML parser is resolvable and all 458 tests actually execute. Zero skips in the
   baseline run.
4. Slow tests, for timeout budgeting: `test_cli.py::BenchTests::test_bench_generate_…` 7.5s,
   `test_deeper.py` three tests 2.6–2.8s each, `test_scale.py::test_is_deterministic` 2.1s,
   `test_trade_and_clones.py` clone-cap tests ~2.0s. Nothing pathological; the suite is simply
   subprocess- and git-heavy.
5. `report --fail-on cycles` exits 1 **on this repository as-is** (1 import cycle). Any CI-style gate
   using `--fail-on cycles` is red before anyone changes anything.
6. `stats .` prints many `note:` lines about unmeasurable signals (trend lens off, per-definition
   churn unavailable, 69 files with more definitions than 5 floors). These are informational and
   expected on a shallow repo (47 commits over 13 days).

## Canonical sequences

**(a) Fast smoke check, under 60s**

```bash
python3 zion.py selftest --check && python3 zion.py build . -o .improve/artifacts/demo-city
```

`selftest --check` is ~0.2s and gates README/CLAUDE against `viewer/js/main.js`. The build is 7.9s
and touches the whole analyzer pipeline. Total ~9s. To stay strictly under 60s while still running
real tests, add `python3 -m unittest discover -s tests -p 'test_golden.py'` (~9s) or
`PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_layout.py -q`.

**(b) Full test suite** (canonical, documented at CLAUDE.md:40)

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
```

186s, 458 tests. Or the pytest equivalent, which reports warnings:

```bash
PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests -q
```

163s, 461 tests, 67 ResourceWarnings. Expect exit 1 from the port-8931 test until that stray server
is killed.

**(c) Generate a demo city**

```bash
python3 zion.py build . -o .improve/artifacts/demo-city
```

8s, 7.8 MB, 109 buildings / 20 districts. Add `--single-file` for one self-contained `city.html`,
or `--encrypt` with `ZION_PASSPHRASE` set for a locked city (13s).

**(d) Serve the viewer locally**

```bash
python3 zion.py serve . -o .improve/artifacts/demo-city --port 8842
# or, raw static:
(cd .improve/artifacts/demo-city && python3 -m http.server 8899 --bind 127.0.0.1)
```

Either binds loopback only. No internet required.

**Viewer verification harness** (optional, node):

```bash
export PATH="/Users/pvrun/.nvm/versions/node/v24.21.0/bin:$PATH"
node tools/verify_city.mjs --city .improve/artifacts/demo-city --out .improve/artifacts/shots
```

Green: 15 states, 0 red, 153/153 self-test steps.

## Cannot run here, and the fallback

- **Playwright / browser-driven tests as CI would run them.** Closest fallback, and it actually
  works: `tools/verify_city.mjs` with node from nvm. `@playwright/mcp` is present in
  `~/.nvm/versions/node/v24.21.0/lib/node_modules`, and `$ZION_PLAYWRIGHT` is unset, so the harness
  falls back to a global resolution path that works.
- **The Chrome `--headless --dump-dom` self-test route** documented at README.md:1231. Not attempted;
  it needs `/Applications/Google Chrome.app` and a virtual-time budget. `tools/verify_city.mjs`
  covers the same ground with a wall clock, which README itself prefers.
- **CI's actual job** (`build vllm -o _site`, Python 3.12). Needs network and a vLLM checkout.
  Fallback: `build` this repo, which exercises the same code path.
- **Python 3.12.** Only 3.9.6 is present. `zion.py` and all 458 tests run on 3.9.6, so this is not
  currently blocking, but a change that only passes on 3.12 would not be caught here.