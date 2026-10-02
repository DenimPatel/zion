# Recon — CLI, tests and documentation

**Area:** `zion.py`, `tests/`, `docs/`, `README.md`, `CLAUDE.md`, `tools/verify_city.mjs`, `.github/workflows/`
**Tree:** `/Users/pvrun/Desktop/Denim/git/zion` @ `1f2a4d0`-era working copy (dirty: only `.improve/` untracked)
**Environment:** Python 3.9.6, `pytest` via `$HOME/Library/Python/3.9/bin`. I was briefed that node/npm were unavailable, so `tools/verify_city.mjs` was read statically; a peer session established afterwards that node **is** present at `/Users/pvrun/.nvm/versions/node/v24.21.0/bin` and that the harness runs green there (15 states, 0 red, 153/153 self-test). §5.2.17 records that.
**No source file was modified. No commit, no push. Scratch only under `.improve/artifacts/`.**

Commands run for this report:

```
PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests -q --collect-only -q      -> .improve/artifacts/collect.txt
PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests --durations=30 -q         -> .improve/artifacts/durations.txt
python3 zion.py selftest --check
```

---

## 0. Headline findings

| # | Finding | Evidence |
|---|---|---|
| 1 | **README.md has an unclosed code fence at line 40.** It swallows lines 40–327 as a code block, which hides 7 of the document's 24 headings (`## The legend` at line 48, `### The five new cards` at 203, …) and turns a 52-row table (52–103) into monospace text. | `README.md:40`; fence inventory in §3.6 |
| 2 | **Every subcommand crashes with a Python traceback on a bad path.** `stats`, `build`, `report` and `serve` all exit **1** with `NotADirectoryError` propagating out of `prepare_analysis`. | `zion.py:51`; `analyzer/walk.py:221`; measured exit 1 |
| 3 | **One test is environment-dependent and I reproduced the failure.** `test_a_failed_build_stops_before_the_server_binds` hardcodes port **8931** while every other serve test uses `--port 0`; an unrelated listener on 8931 made it fail. `.pytest_cache/v/cache/lastfailed` already recorded it. | `tests/test_cli.py:242`, `:259`; `durations.txt` FAILED line; PID 59893 |
| 4 | **pytest collects 3 tests from inside a fixture.** `tests/fixtures/tiny-repo/beta/tests/test_pipeline.py` is a *fixture file* and is collected as a test module by pytest. `unittest discover` — the runner the docs document — does not collect it, which is why "458 tests / 20 modules" (`README.md:1182`, `CLAUDE.md:37`) and pytest's "461 collected" both look right. | `.improve/artifacts/collect.txt:1`; `README.md:1182` |
| 5 | **No packaging, no licence, no `conftest.py`, no `pytest.ini`.** A user installs by `git clone`. | §6 |
| 6 | **CI runs no tests, no lint, and publishes a plaintext index of vLLM's paths/authors/docstrings.** | §5 |
| 7 | **Two live backlogs disagree about authority and about status.** `FEATURE_IMPROVEMENTS.md:7` calls itself "the single backlog… authoritative from here on"; `docs/FEATURES.md:1` calls itself "generation two". 8 items are `todo` in gen-1 and `done` in gen-2. | §4.3 |
| 8 | **`vendor/` has no `__init__.py`, so `analyzer` is not importable outside `zion.py`.** `cd /tmp && python3 -c "import analyzer.crypto"` → `ModuleNotFoundError: No module named 'vendor'`. | `analyzer/crypto.py:61`; `zion.py:26` |

---

## 1. CLI inventory (`zion.py`, 745 lines)

### 1.1 Subcommands and exit codes

Six subcommands, `zion.py:669` `sub = parser.add_subparsers(dest="command", required=True)`.

| Command | Entry point | Parsed at | Args | Returns |
|---|---|---|---|---|
| `stats` | `cmd_stats` `zion.py:144` | `:680-682` | 5 | `0` always (`:181`, `:234`) |
| `build` | `cmd_build` `zion.py:266` | `:684-694` | 10 | `0` `:322`; `2` `:283`, `:289` |
| `serve` | `cmd_serve` `zion.py:376` | `:696-709` | 13 | `0` `:439`; `2` `:386`, `:391`, `:409`, `:412` |
| `report` | `cmd_report` `zion.py:330` | `:711-722` | 9 | `0` `:368`; `1` gate `:367`; `2` `:341`, `:346` |
| `bench` | `cmd_bench` `zion.py:447` | `:724-728` | 3 | `0` `:454`; `2` `:456` |
| `selftest` | `cmd_selftest` `zion.py:607` | `:730-733` | 1 | `0` `:632`; `2` `:613`; `1` on doc mismatch `:657` |

**Exit code map (complete):**

| Code | Meaning | Sites |
|---|---|---|
| 0 | success | `:181 :234 :322 :368 :439 :454 :632` |
| 1 | `report` gate failed (each failure on stderr, `:366`) | `:367` |
| 1 | `selftest --check` found a stale documented number | `:657` |
| 1 | **uncaught traceback** — bad repo path, or any unexpected analyzer exception | `zion.py:745` → `NotADirectoryError` from `analyzer/walk.py:221` |
| 2 | argparse usage error | argparse |
| 2 | empty passphrase refused | `:261-263` → `:283`, `:391` |
| 2 | `--compare` revision unresolvable | `:288` → `:289`, `:341` |
| 2 | `--baseline` not a Zion summary | `:345-346` |
| 2 | `serve --no-rebuild` with no `city.json` | `:385-386` |
| 2 | build inside `serve` failed | `:408-409` |
| 2 | build inside `serve` wrote no `city.json` | `:411-412` |
| 2 | `bench` unknown action | `:455-456` |
| 2 | self-test count underivable | `:612-613` |

**No code distinguishes "gate passed" from "gate not evaluated"** — a `--fail-on unknown-thing` run exits 0 with the skip only in the report text (`zion.py:357`), which is a silent green for a typo'd condition.

### 1.2 Every flag

Shared parent `common` (`zion.py:671-678`), inherited by `stats`, `build`, `serve`, `report` (not `bench`, not `selftest`).

| Flag | Default | Declared | What it actually does | Notes |
|---|---|---|---|---|
| `repo` (positional) | — | `:672` | `os.path.abspath`'d in `prepare_analysis` `:51-53` | Shared by 4 subcommands |
| `--include-noise` | `False` | `:673` | `FileWalker(include_noise=…)` `:51`; renders ignored files as ruins | |
| `--district-depth` | `None` | `:675` | `build_layout(analysis, args.district_depth)` `:146`, `:272`, `:335`, `:400`; `None` ⇒ `choose_depth` | `type=int`, no lower-bound check; `0` or negative is accepted and passed straight through |
| `--max-buildings` | `None` | `:677` | `FileWalker(max_buildings=…)` `:51` | **Truncation is silent** in `build` output (see §1.5) |
| `-h`, `--help` | — | argparse ×7 | standard | |
| **stats** | | | | |
| `--json` | `False` | `:681` | `json.dumps(payload, indent=2, sort_keys=True)` `:179-181` | Payload has 17 keys; no `--compact`/`--no-indent` |
| **build** | | | | |
| `-o`, `--output` | `None` | `:685` | `out_dir = args.output or cache_dir_for(root)` `:278` | `None` ⇒ `$ZION_CACHE` or `~/.cache/zion/<slug>-<sha10>` (`:40-47`) |
| `--compare REV` | `None` | `:686` | `history.analyze_revision` via `compare_baseline` `:60-70`; `ValueError` → exit 2 | `analysis` arg at `:60` is **unused** |
| `--encrypt` | `False` | `:688` | `EmitOptions(encrypt=…)` `:291`; key from `ZION_PASSPHRASE` or `getpass` `:242-263` | |
| `--single-file` | `False` | `:690` | `EmitOptions(single_file=…)` `:293`; refusal reported at `:320-321` | |
| `--no-source` | `False` | `:692` | `include_source=not args.no_source` `:295` | Negative-only: no `--source` spelling |
| **serve** | | | | |
| `-o`, `--output` | `None` | `:697` | same as build `:382` | |
| `--compare` | `None` | `:698` | threaded into the synthetic `build_args` `:403` | |
| `--encrypt` | `False` | `:700` | `:388`, `resolve_passphrase` `:389` | |
| `--single-file` | `False` | `:702` | `:398` | |
| `--no-source` | `False` | `:704` | `:402` | |
| `--port` | **`8765`** | `:706` | `Server(("127.0.0.1", args.port), …)` `:427` | **No help text at all.** Hardcoded host `127.0.0.1`; no `--host`. `allow_reuse_address=True` `:424` |
| `--open` | `False` | `:707` | `threading.Timer(0.4, lambda: webbrowser.open(url))` `:434` | Magic 0.4 s; no `BROWSER=` escape for CI |
| `--no-rebuild` | `False` | `:708` | `:384`, `:387` | Help says "serve the existing build" but not that a missing city is exit 2 |
| **report** | | | | |
| `--format` | `"md"` | `:712` | `json.dumps` vs `render_markdown` `:353` | **No help text at all** |
| `-o`, `--output` | `None` | `:713` | `open(args.output, "w")` `:359-361` | Never creates parent dirs |
| `--compare` | `None` | `:714` | `compare_baseline(args, analysis)` `:338` — **called with no passphrase** | See §1.4 defect D1 |
| `--baseline FILE` | `None` | `:716` | `history.load_summary` `:343` | No `keying` validation. See D1 |
| `--fail-on LIST` | `""` | `:718` | split on `,` `:349` → `evaluate_gates` `analyzer/report.py:693` | **Help lists 13 names; `TOTAL_KEYS` accepts 24.** See D2 |
| **bench** | | | | |
| `action` (positional) | `"generate"` | `:725` | `if args.action == "generate"` `:450` | `choices=["generate"]` **and** `default="generate"` **and** `nargs="?"` — three redundant mechanisms. `default` is dead code |
| `--files` | **`50000`** | `:726` | `generate_repo.generate(target, args.files)` `:452` | **No help text.** Bare `zion.py bench` writes 50,013 files + 40 commits (measured: 148 s, 316 MB) |
| `--dir` | `None` | `:727` | default `bench/tmp/repo-<files>` relative to CWD `:451` | **No help text.** Writes inside the working directory |
| **selftest** | | | | |
| `--check` | `False` | `:731` | scans `README.md`, `CLAUDE.md` for 4 anchored numbers `:644-654` | Only 4 anchors in `DOC_CLAIMS` `:469-474` |

**Totals: 6 subcommands, 20 distinct flag names, 27 declared argument instances, 7 `--help` surfaces.**

### 1.3 Parsed-but-ignored flags

**None.** Every declared flag is read on its own subcommand's path. I checked each of the 27 declarations against its `cmd_*`.

Two near-misses worth naming:

- **`zion.py:279` `passphrase = getattr(args, "passphrase", None)`** — reads an attribute that is *never* a CLI argument. It is `None` for every real `zion.py build …` invocation, and non-`None` only on the `argparse.Namespace` that `cmd_serve` synthesises at `zion.py:394-405`. So `if args.encrypt and not passphrase:` `:280` is always true on the build path. Dead lookup, no user-visible effect.
- **`zion.py:725`** — `bench.action`'s `choices` constraint is unreachable *and* redundant, and `zion.py:456`'s "bench action '…' is not implemented yet" branch is **unreachable** (argparse rejects anything else first). `tests/test_cli.py:327-333` asserts exactly this, correctly.

### 1.4 Real defects found in the CLI

**D1 — `report` cannot key an encrypted baseline.** `zion.py:338` calls `compare_baseline(args, analysis)` with `passphrase=None` (the parameter default at `:60`), and `report` has no `--encrypt` flag at all. The `--baseline` branch at `:342-346` loads the summary with no `keying` check. Consequence: `zion.py report <encrypted repo> --baseline <hmac summary.json>` reads as *every file added and every file removed* — the exact failure `tests/test_cli.py:296-304` documents for the `build --compare` path and that the same test proves the CLI gets right when a passphrase *is* available. `report` never has one. (`docs/FEATURE_IMPROVEMENTS.md` Z-018, `todo`.)

**D2 — `--fail-on` documents 13 conditions, accepts 24.** `zion.py:719-721` names: `cycles, violations, hotspots, untested, drift, defects, rising-hotspots, hubs, clones, hidden-coupling, debt, zone-of-pain, budgets`. `analyzer/report.py:67-87` `TOTAL_KEYS` also resolves `oversized`, `orphans`, `knowledge`, `bugprone`, `codes`, `undeclared`, `undeclared-dep`, plus the alias spellings `defect`, `rising`, `rising-hotspot`, `hub`, `clone`, `hiddencoupling`, `pain`, `budget`. An undocumented name works and a documented one is untested (Z-173).

**D3 — every subcommand tracebacks on a bad path.** Measured: `zion.py stats /nonexistent/repo` → exit **1**, stderr is a 9-line `NotADirectoryError` traceback through `zion.py:745 → :741 → :145 → :51 → analyzer/walk.py:221`. Same for `build` (`:271`) and `report` (`:334`). `zion.py stats /etc/hosts` (a file, not a directory) also exits 1 with a traceback. This is the single most likely first thing a new user hits.

**D4 — no `git` preflight.** If the target is a directory but not a git repository, `FileWalker` falls back (per `CLAUDE.md:106-107`) and the user gets a city of ruins with no explanation of why. No command checks `shutil.which("git")` or `git rev-parse`.

**D5 — `zion.py bench` is a 148-second, 316 MB footgun.** `:725` gives `action` a default, so `zion.py bench` with no arguments runs the full 50k generation. Measured: "wrote 50013 files in 21.8s", "40 commits in 126.4s", into `bench/tmp/repo-50000` (316 MB, gitignored). I removed it after measuring.

**D6 — `--max-buildings` truncation is invisible in `build`'s output.** `zion.py:300-321` prints buildings/districts/size/timings but never mentions truncation, while `stats` does (`zion.py:189` prints `(truncated)`) and `manifest.caps` records it. (`docs/FEATURE_IMPROVEMENTS.md` Z-063, `todo`.)

**D7 — `--district-depth` is unvalidated.** `0` and negative values are accepted by `type=int` and handed to `build_layout`.

**D8 — `report -o` does not create parent directories.** `zion.py:360` `open(args.output, "w")` → `FileNotFoundError` traceback for `report -o out/sub/report.md`.

### 1.5 What the CLI does well (do not regress)

- **Output never lands in the analyzed repository.** `cache_dir_for` `zion.py:40-47` and the `-o` override at `:278`, asserted end-to-end by `tests/test_cli.py:179-206` including a `git status --porcelain` emptiness check.
- **`serve` refuses to bind on a failed build.** `:407-412` returns before `Server(...)` at `:427`; `tests/test_cli.py:239-259` proves it.
- **`--no-rebuild` with no city is an error, not a URL.** `:384-386`.
- **`stats` names all 24 legend gates and says why each off one is off.** `:209-215` with the `FLAG_NOTES` prose-matching table `:93-118`; `tests/test_cli.py:135-176` asserts the gate set equals `RepoFlags().to_dict()` and that no off-gate is silent. (`docs/FEATURE_IMPROVEMENTS.md` Z-024/Z-159 still say `todo` — see §4.3.)
- **Passphrase handling never tracebacks out of `getpass`.** `:256-259` catches `EOFError`/`KeyboardInterrupt`.
- **`selftest` derives the viewer totals instead of trusting a typed number.** `:565-604`, and `selftest --check` currently reports **8 `ok`, 0 `MISMATCH`** across `README.md:1225,1226,1245` and `CLAUDE.md:63,73,74,78`. Derived: 157 distinct, 200 call sites, 10 `vault-*`, 8 encrypted-only, 1 pushed, 3 looped, **153 plain / 161 encrypted** — every documented figure is correct.

### 1.6 `--help` quality

- **Wrong program name.** `zion.py:667` `prog="zion"`. Users type `python3 zion.py`. Every error reads `zion: error: …` and every usage block reads `usage: zion …`, which is not a command that exists.
- **No examples anywhere.** No subparser has an `epilog`; no `RawDescriptionHelpFormatter`. The four `README.md:21-27` example lines are the only worked examples in the project and they are not in `--help`.
- **Three options have no help text:** `--format` (`:712`), `--files` (`:726`), `--dir` (`:727`). They render as bare `  --files FILES` / `  --dir DIR`.
- **`--port` has no help text** either (`:706`) and its `8765` default is invisible.
- **`--fail-on` is the only place with real prose** (`:719-721`) — good, and the model for the rest; but it is also the one that is incomplete (D2).
- **The top-level list has no `epilog` pointing at `README.md` or the subcommand help.**

### 1.7 Missing flags that would be natural

`--version`; `-q/--quiet`; `--cache-dir DIR` (flag form of `ZION_CACHE`); `--host` for `serve`; `--fail-on` on `build` (only `report` gates); a `zion.py rules <repo>` that prints the effective `.zion/rules.json`; `--dry-run` for `bench generate`; `--passphrase-file` (only `ZION_PASSPHRASE` or an interactive prompt exist); `--report-format` on `build`; `--no-color`/`--color` (the CLI emits no ANSI today, so this is a lock, not a feature); a `--fail-on`-compatible `stats` gate for CI.

---

## 2. Test suite assessment

### 2.1 Measured facts

| Metric | Value | How |
|---|---|---|
| Tests collected | **461** | `pytest tests -q --collect-only -q` |
| Of which real | **458** in 20 modules under `unittest discover`; **461 collected** in 21 `test_*.py` files under pytest (the 3 extra come from a fixture file — §2.4) | two runs, `.improve/artifacts/collect.txt` |
| Pass rate, run 1 | 461 passed / 204–307 s | two full runs |
| Pass rate, run 2 | **460 passed, 1 FAILED** / 204.54 s | the flake in §2.5 |
| Modules | 21 | `ls tests/test_*.py` |
| Assertion mix | `assertEqual` 1123, `assertTrue` 260, `assertIn` 247, `assertFalse` 140, `assertNotIn` 86, `assertGreater` 69, `assertGreaterEqual` 46, `assertIsNone` 33, `assertAlmostEqual` 33, `assertLess` 28, `assertNotEqual` 19, `assertLessEqual` 19, `assertIsNotNone` 19, `assertIsInstance` 19, `assertRaises` 18, `assertRegex` 4, `assertNotRegex` 3, … | `grep -oh 'self\.assert[A-Za-z]*' tests/*.py \| sort \| uniq -c` |
| Exit-code assertions | **23**, in 3 files only (`test_cli.py`, `test_core.py`, `test_insights.py`) | `grep -c returncode` |
| `--help` assertions | **1**, for `bench` only | `grep -rn '\-\-help' tests/*.py` |
| `skip` / `skipIf` / `skipUnless` decorators | **0** anywhere | `grep -rn 'skipUnless\|skipIf\|@skip' tests/` → no hits |
| `time.sleep` in tests | 0 (only in `tests/capture*.py`, uncollected) | |
| `time.time()` in tests | `test_cli.py:105-106` (poll loop, correct), `test_parsers.py:306,308,393,395` (**wall-clock bounds**) | |
| `random` | 2 sites, both seeded: `test_emit.py:1691` `Random(1000)`, `test_trade_and_clones.py:230` `Random(1000+shape)` | deterministic ✅ |

### 2.2 What each of the 21 test files covers (one line each)

| File | Tests | Covers |
|---|---|---|
| `test_cli.py` | 14 | The only end-to-end CLI module: `stats` gate/JSON parity, `build` output-location contract, `serve` over a real socket (4 tests), `bench generate`, `report --baseline`, `--encrypt` passphrase branches, and `selftest`/`--check` + the brace-span scanner. |
| `test_core.py` | 23 | Seven "honest failure" promises: git-ls failure ≠ empty repo, truncated `summary.json` ≠ no baseline, co-change pass / ISO-parse / delta-signal-lookup cost pinned by counting work not by a clock, one baseline row read identically by delta and grade, `StageClock` per-stage seconds. |
| `test_gitmeta.py` | 9 | One `git log --numstat` pass, `BULK_ABSOLUTE_CAP` behaviour, index/author resolution. |
| `test_walk.py` | 7 | `FileWalker`: git-first enumeration, `NOISE_FILES` exclusion, `--include-noise` → ruins, truncation. |
| `test_parsers.py` | 53 | Every parser: Python AST, notebooks, markup, brace scanner (regex/`${}`/string/comment traps, `FLOOR_SPAN_CAP`), stylesheets, tabular, filename classification, generic fallback, clone fingerprints; two wall-clock perf bounds. |
| `test_layout.py` | 8 | `district_key`, `choose_depth` band rule, treemap properties. |
| `test_nesting.py` | 5 | Nested treemap: leaf identity, region nesting, road-class narrowing, nothing on a road. |
| `test_emit.py` | 90 | The emit contract: `MANIFEST_SHAPE`, district ids, `INDEX_COLUMNS`, `FLAG_*`, legend rows and their descriptions, single-file, caps/truncation disclosure, `enable_map` totality, encrypted extension fields, byte-identical geometry. |
| `test_crypto.py` | 16 | NIST GCM vectors, PBKDF2 key derivation, Python-round-trips-what-the-browser-decrypts, byte-identical geometry under `--encrypt`. |
| `test_history.py` | **missing** | See §2.3. |
| `test_architecture.py` | 29 | Ca/Ce/I, zone reachability, flag ladder, cap disclosure, clone rules, `many_cooks`, threshold overrides, legend rows, locked notes. |
| `test_grades.py` | 29 | A–F per folder/region/city: `WEIGHTS`, `FILE_CAP`, determinism, `at_baseline`, manifest rows, direction. |
| `test_people.py` | 36 | Ownership: `ownership_share` vs `author_shares` (the deliberate divergence), Gini, recency headcount, sole tenant, expert ranking, CODEOWNERS parsing/drift/teams, identity resolution. |
| `test_testmap.py` | 14 | Floor-level test attribution confidence, `is_braced`, unlinked risky files, per-district tested ratio. |
| `test_trade_and_clones.py` | 32 | `deps` (`pyproject` on 3.9, stdlib exclusion, bare JS specifiers, undeclared/unused) and `clones` (`MAX_PAIRS` cap + determinism, `MAX_SOURCE_BYTES`, keyword table, stem links, floor attribution). |
| `test_health.py` | 14 | Direct `analyzer.health` units: `TREND_WINDOW_DAYS`, `_finalize_age_impact`, `is_vendored`, `strongly_connected`, bus factor, hub population, trend window, floor risk, degenerate repos. |
| `test_insights.py` | 21 | Folder coupling, CODEOWNERS drift, test linking, delta across two builds and a `--compare`, encrypted summary has no path, the report and its gate, and that the analyzed repo is never written. |
| `test_deeper.py` | 18 | Defects/trend/hubs, `ContractTests` (the `FLAG_BITS` mirror), grade emission, a stale baseline not reporting new signals, `--fail-on` conditions. |
| `test_third_layer.py` | 15 | Blast radius, fix/revert, both main-sequence zones, per-path building codes, externals, census rotation, and `MirrorTests` (the `LEGEND_SPEC` ↔ `LEGEND_KEYS` totality test). |
| `test_golden.py` | 20 | End-to-end golden over `tests/fixtures/tiny-repo`: district/Town-Hall placement, park for `tests/`, silo for the CSV, notebook interior, floor slices equal to source, flags from degeneration rules, `isNew`/`era`. |
| `test_scale.py` | 5 | The synthetic generator's determinism and legend families; the adaptive district band. |

### 2.3 Which modules have **no** corresponding test

| Module | LOC | Coverage | Gap |
|---|---|---|---|
| `analyzer/history.py` | 23 631 | indirect only | **No dedicated module.** `history._extract` (the single hand-written tar reader and the *only* path-traversal guard in the tree, `history.py:295-308`) is named by **zero** tests. `CENSUS_LIMIT = 30` (`history.py:41`) has never executed — `test_third_layer.py` reaches two entries. `StageClock` is covered by `test_core.py` only. |
| `analyzer/metrics.py` | 71 881 | indirect only | No `test_metrics.py`. `RepoFlags`, `district_rollup`, `folder_rollup`, `debt_*` are reached through other modules' tests. |
| `analyzer/report.py` | 46 408 | indirect only | No `test_report.py`. `render_markdown`, `evaluate_gates`, `BUDGETS`, `CAPS` are all exercised through `test_insights`/`test_third_layer`/`test_deeper`. |
| `analyzer/parse/__init__.py` (dispatch) | 18 477 | indirect | The language→parser dispatch table has no table-driven test of its own. |
| `analyzer/parse/notebook.py` | 3 811 | 1 indirect | `test_golden.py:115` and `test_parsers.py:197-231` cover it, but nothing covers malformed-JSON, a notebook with no `cells`, or a non-UTF-8 cell. |
| `viewer/js/*.js` (23 modules, ~490 KB) | — | **0 Python tests** | `MirrorTests` reads `main.js` and `facets.js` **as text** (regex/JSON), which catches contract drift but cannot execute a line. `bounded()`, `complete`, `stoppedAt` are named by nothing (`docs/FEATURES.md` Z-327). |
| `tools/verify_city.mjs` | 628 | 0 (by the Python suite) | Not referenced by any test. **Verified working by a peer session** (node v24.21.0, 15 states, 153/153, exit 0) — so this is a *wiring* gap, not a capability gap: the harness is green and nothing runs it. |
| `bench/generate_repo.py` | 8 006 | 5 tests | Only `--files` determinism and legend families; `--directories`, `--seed`, `--commits` are untested. |
| `zion.py` | 745 | 14 tests | 6 subcommands × 27 args. `cmd_stats --json` schema is unpinned; no test of any exit-code-2 path except two; no test of any subcommand's `--help`. |

### 2.4 Fixtures and collection

- **`tests/fixtures/tiny-repo/`** — 10 files: `README.md`, `.gitignore`, `huge.json`, `alpha/{main.py,README.md}`, `beta/{pipeline.py,notebook.ipynb,data/counts.csv,tests/test_pipeline.py}`, `delta gamma/{thing.js,styles.css}`. Note the deliberate space in `delta gamma` — good. `huge.json` exists for the row-count path.
- **`tests/fixtures/tiny-repo/beta/tests/test_pipeline.py` is collected by pytest as a test module** — 3 extra nodes (`.improve/artifacts/collect.txt:1`). It is a *fixture file* (input data for the analyzer). `unittest discover -s tests -p 'test_*.py'` does **not** reach it, because that directory is not an importable package, so the documented count of 458/20 is unaffected. `pytest tests` does reach it, so 461 collected. Any future `assert` added to that fixture file becomes a suite failure under pytest, and any fixture renamed `test_*.py` is now live test code. **This is the whole explanation for the 458-vs-461 gap** and it is a `conftest.py`/collection-config omission, not a stale number.
- **There is no `tests/conftest.py` and no `pytest.ini`/`[tool.pytest]`** — so `pytest tests` relies on the default `rootdir`/`sys.path` behaviour and on `tests/support.py:25-26` doing `sys.path.insert(0, ROOT)` itself. The suite is invoked by `pytest` in practice but documented only as `python3 -m unittest discover`, which is a second, untested entry point.
- **Missing fixtures** (from `docs/FEATURE_IMPROVEMENTS.md` Z-160, confirmed still absent): a repository with **no `.git` at all** through the full `build`/`serve` path, an **empty** repository, **CRLF** line endings, **non-UTF-8** filenames, **unicode/emoji** paths, a **submodule**, a **symlink** and a **symlink loop**, a **`.gitignore` negation** (`!keep-me`), a file with **no extension**, a **>100 MB** file, and a tar with a **traversing member**.

### 2.5 `tests/support.py` (181 lines) — what it makes easy and hard

**Easy:**
- `TempRepoCase` (`:105-139`) gives every test an isolated `tempfile.mkdtemp` with `addCleanup(rmtree)`. Correct.
- `build_city()` (`:115-139`) runs walk→gitmeta→metrics→layout→emit in one call and returns `(analysis, layout, result)`. This is why 21 modules can test the pipeline without a subprocess. Very good.
- `make_repo()` (`:68-102`) copies a committed template, injects the four `NOISE_FILES` (`:32-37`) *without committing them*, and builds real git history with pinned authors and dates. The comment at `:94-96` (later commits must change files or coupling/authorship silently weaken) shows real care.
- `git_commit()` (`:46-65`) pins `GIT_AUTHOR_*` **and** `GIT_COMMITTER_*` plus dates — so tests are wall-clock independent. Verified: no `datetime.now()` anywhere in the suite; `test_health.py:23` uses a fixed `_EPOCH`.
- `read_string_table()` (`:142-156`) decodes `ZIONSTR1` framing and *raises* on an encrypted table rather than returning garbage.

**Hard / rough edges:**
- **`DEMO_SMALL` / `DEMO_LARGE` at `support.py:29-30` are another machine's absolute paths**: `/Users/denimpatel/Desktop/git/HARNESS/macro-harness` and `/Users/denimpatel/Desktop/git/interactive-courses`. Nothing skips on them; they are dead. `tests/test_golden.py:153` imports one purely for a `# noqa: F401` side effect. `README.md:1199-1205` publishes both paths as the project's reference numbers, so a newcomer's `python3 zion.py stats …` fails with a traceback (D3).
- **`_run()` at `support.py:40-43` has no `timeout=`.** Every `git init`/`git add`/`git commit` in the suite can hang forever. (Z-171, `todo`.)
- **No `git` preflight.** If `git` is missing, the suite produces ~500 confusing `CalledProcessError`s instead of one skip.
- **`resolve()` at `:178-181` silently returns `""` for an out-of-range index.** A contract violation in the emitter is therefore indistinguishable from an empty string in ~hundreds of assertions. A `raise` variant (or a `strict=True` default) would have caught emit-contract drift.
- **No cached fixture repositories.** `test_deeper.py:139` `_history_repo` builds 40 commits (≈80 git spawns) and is called from three sites (`:176`, `:340`, `:379`); `test_health.py` builds a 7-commit repo for four sites. The suite is git-subprocess-bound (est. 500–700 commits, 1 000–1 400 spawns). This is the largest available wall-clock win and it changes no assertion. (Z-172, `todo`.)
- **`TempRepoCase` is `unittest.TestCase` only** — no pytest fixtures, so there is no way to share a session-scoped repo without a class-level cache.

### 2.6 Slow tests (`--durations=30`, from `.improve/artifacts/durations.txt`)

Nothing exceeds 10 s. Full list over 2 s:

| Time | Test |
|---|---|
| 8.18 s | `test_cli.py::BenchTests::test_bench_generate_…` (spawns `bench generate` + `git init`) |
| 7.45 s | `test_deeper.py::DeeperSignalTests::test_old_baseline_does_not_report_new_signals_as_gained` |
| 3.56 s | `test_trade_and_clones.py::CloneCapTests::test_the_pair_set_is_capped_and_reports_what_it_dropped` |
| 3.42 s | `test_trade_and_clones.py::CloneCapTests::test_the_capped_result_is_deterministic` |
| 3.40 s | `test_deeper.py::DeeperSignalTests::test_grades_are_emitted_for_city_folders_and_regions` |
| 3.22 s | `test_deeper.py::DeeperSignalTests::test_defects_and_trend` |
| 2.65 s | `test_architecture.py::CapDisclosureTests::test_the_district_cap_says_how_many_folder_pairs_it_dropped` |
| 2.63 s | `test_cli.py::ServeTests::test_serve_can_build_an_encrypted_city_and_compares_with_the_same_key` |
| 2.44 s | `test_emit.py::ManifestShapeTests::test_an_encrypted_city_reports_a_locked_string_table` |
| 2.41 s | `test_scale.py::GeneratorTests::test_is_deterministic` |
| 2.25 s | `test_emit.py::EncryptedExtensionTests::test_a_locked_city_leaks_no_new_field_text` |
| 1.98 s | `test_parsers.py::CloneFingerprintTests::test_an_oversized_source_says_it_was_not_fingerprinted` |
| 1.90 s | `test_emit.py::CarriedFieldTests::test_the_author_list_publishes_what_the_five_author_cut_left_off` |
| 1.84 s | `test_scale.py::GeneratorTests::test_all_legend_families_are_enabled` |
| 1.81 s | `test_people.py::HeadcountTests::test_the_recent_headcount_is_measured_over_the_quarter_it_names` |
| 1.71 s | `test_people.py::HeadcountTests::test_only_a_headcount_separates_two_people_from_nine` |
| 1.68 s | `test_third_layer.py::DefectTests::test_fix_commits_mark_the_bug_prone_file` |
| 1.66 s | `test_scale.py::GeneratorTests::test_generates_files_and_history` |
| 1.65 s | `test_people.py::CodeownersTests::test_teams_are_never_drifted` |
| 1.64 s | `test_core.py::CouplingPassTests::test_a_capped_repository_does_not_spend_the_work_it_just_refused` |
| 1.63 s | `test_emit.py::EncryptedExtensionTests::test_the_new_chunk_fields_do_not_move_the_geometry` |
| 1.62 s | `test_architecture.py::CapDisclosureTests::test_the_hidden_pair_cap_says_how_many_pairs_it_dropped` |
| 1.59 s | `test_emit.py::TruncationDisclosureTests::test_truncation_discloses_the_cap_the_kept_count_and_the_selection_rule` |
| 1.58 s | `test_deeper.py::DeeperSignalTests::test_many_cooks` |
| 1.54 s | `test_deeper.py::DeeperSignalTests::test_hidden_coupling_excludes_import_pairs` |
| 1.51 s | `test_crypto.py::EncryptedBuildTests::test_python_can_decrypt_what_it_wrote` |
| 1.49 s | `test_trade_and_clones.py::OversizedSourceTests::test_a_file_too_large_to_fingerprint_is_reported` |
| 1.48 s | `test_people.py::HeadcountTests::test_five_people_this_quarter_is_not_many_cooks` |
| 1.38 s | `test_insights.py::ReportTests::test_hotspot_fraction_declines_to_flag_a_tiny_population` |
| 1.38 s | `test_crypto.py::EncryptedBuildTests::test_geometry_is_byte_identical_and_payloads_are_not` |

**Notes:** the two `test_deeper.py` outliers (7.45 s, 3.40 s, 3.22 s) are all `_history_repo` rebuilds — the same fixture built three times (Z-172). `test_cli.py:36` `run_zion` has a default `timeout=600` (10 minutes) for a subprocess the suite otherwise runs in ~2.5 s, so a wedged `zion.py` costs ten minutes before it fails.

### 2.7 Flakiness and environment dependence

| Risk | Site | Severity | Evidence |
|---|---|---|---|
| **Hardcoded port 8931** | `test_cli.py:242` `port = 8931`, asserted closed at `:258-259` | **HIGH — reproduced** | Run 2: `AssertionError: OSError not raised` at `tests/test_cli.py:259`. I traced the cause to PID 59893, an unrelated `python3 -m http.server 8931 --bind 127.0.0.1` started in this shared workspace by a peer session; that session confirmed ownership and stopped the server, after which `unittest discover -p 'test_cli.py'` → **Ran 14 tests, OK**. So the *immediate* cause was environmental, **but the code-level fragility is real and is the point**: this is the only serve test that names a literal port, and every other one (`:225`, `:265`, `:289`) uses `--port 0` and parses the printed URL. It will fail again for anyone with a process on 8931, which in a multi-agent workspace is a matter of time. `.pytest_cache/v/cache/lastfailed` had already recorded the node id. |
| **Wall-clock perf bounds** | `test_parsers.py:315` `assertLess(elapsed, 5.0)`, `test_parsers.py:404` `assertLess(elapsed, 5.0)` | MEDIUM | Both measure real elapsed time with no `ZION_SKIP_TIMING` escape. The comment at `:313-314` says the bound "is loose on purpose" — but 5 s is a *huge* multiple of the real cost and a loaded shared machine (as here) can still blow it. |
| **Dead absolute paths** | `support.py:29-30` | LOW (no test reads them) but a trap | `tests/test_golden.py:153` imports one. |
| **Phantom collection** | `tests/fixtures/tiny-repo/beta/tests/test_pipeline.py` | MEDIUM | 3 tests collected from a data file. Any `assert` added to a fixture becomes a suite failure; any fixture named `test_*.py` is now live test code. |
| **Ordering dependence** | none found | — | No shared mutable module state; every test owns a `tempfile` dir via `TempRepoCase`; `random` is seeded at both sites. `test_cli.py` registers `ServeProcess.stop` as an `addCleanup` (`:86`) specifically so a failed assertion cannot leave a port bound — good, and it is why only the *hardcoded* port collides. |
| **`ZION_CACHE` / `ZION_PASSPHRASE` leakage** | `test_cli.py:186-187`, `:407-408` | LOW | Both use `mock.patch.dict` correctly. |
| **Git-identity dependence** | `support.py:87-88` sets `user.email`/`user.name` per repo | LOW | Correct; `git_commit` overrides all four date/name env vars. |
| **No `git` preflight** | `support.py:40` | MEDIUM in a node-only container | 500+ `CalledProcessError`s instead of one skip. |

### 2.8 Weak or missing assertions

- **`support.py:178-181` `resolve()` returns `""` on any out-of-range or non-int index.** Used by ~200 assertions across `test_golden.py`, `test_emit.py`, `test_cli.py`. A broken string-table index silently becomes an empty expected value, and `assertIn` against `""` is trivially true. This is the largest single class of weak assertion in the suite.
- **23 exit-code assertions in 461 tests, concentrated in 3 files.** Every `error:` path in §1.1's table except two is untested. In particular: no test asserts that a bad repo path produces a clean error (because it does not — D3), and no test asserts exit 2 for `bench`'s unknown action except `test_cli.py:330-333`.
- **One `--help` assertion in the whole suite** (`test_cli.py:327-333`), and it only checks the `choices` rendering. Nothing pins the help *text*, so deleting a `help=` is invisible — and three already have none.
- **No test pins the `stats --json` payload shape** beyond the `flags` sub-dict (`test_cli.py:141-146`). The other 16 keys (`walker`, `truncated`, `district_depth_candidates`, `auto_depth`, `documented_files`, …) are unasserted, so a rename is a silent breaking change for anyone scripting against `stats --json`.
- **No test for `human_bytes` / `human_int`** (`zion.py:73-83`). `human_bytes` has a branch at `:77` (`unit != "B"`) and a loop exit at `:79` that is only reachable for >TB input.
- **No test for `flag_reason`/`flag_gate` beyond the table shape.** `tests/test_cli.py:165-176` checks `FLAG_NOTES` keys and case, but not that each hint string is still *present* in some `RepoFlags` note the analyzer can actually write — a hint that no note can ever match passes.

---

## 3. Docs assessment

### 3.1 README.md — structure (1 538 lines, 15 605 words, 24 headings)

```
1    # Zion                          (hero, 2 images, 7 CLI lines, 2 paragraphs)
48   ## The legend                  [INSIDE THE BROKEN FENCE — see §3.6]
203  ### The five new cards          [inside]
296  ### Structure, ownership, tests and change   [inside]
384  ### Impact, defects, conformance and trade   [inside]
462  ### The deeper layer …          [inside]
550  ### Why height is never bytes on disk        [inside]
601  ## Degenerate data must not look broken      [inside]
641  ## Using the city               (3 tables + 19 prose paragraphs)
863  ## Encryption (opt-in)
929  ### Why the cipher is written out by hand
947  ## Scale
1042 ## Adaptive layout
1091 ## What is deliberately not done
1110 ## URL parameters
1130 ## Opening a city without a server
1151 ## Encryption + single file together
1159 ## How it is verified
1405 ## Accessibility, and what it is not
1444 ## Repository layout
1529 ## Assumptions and limits
```

**A newcomer must read, in order:** 1–45 (what it is, the 7 commands, where output goes), 48–639 (the legend — the whole design contract), 641–662 (the key table), 863–880 (encryption), 947–963 (scale), 1159–1185 (how to run the tests). That is **~700 of 1 538 lines** before they can act. There is no table of contents and no "if you only read one thing" pointer.

### 3.2 CLAUDE.md — structure (397 lines, 5 284 words, 5 headings)

```
1   # CLAUDE.md
5   ## What this is                (4 lines)
11  ## Commands                    (1 code block, 6 subcommands, prose on cache_dir_for)
97  ## Architecture                (107 lines: pipeline bullet list, analyzer modules, viewer modules)
207 ## Key invariants to preserve  (189 lines, ~30 bullets, NO subheadings)
```

A newcomer reading this is an *agent*, not a user: it is written as invariants to preserve, not as a tour. Its density is appropriate to its purpose. Its problem is **structure** (§3.5) and **duplication** (§3.4).

### 3.3 Duplication between README.md and CLAUDE.md

| Content | README | CLAUDE | Verdict |
|---|---|---|---|
| Where a city is written (`-o` vs cache dir) | `:30-34` | `:30-35` | Near-verbatim, both ~5 sentences. One should link. |
| "Never serve a city that is not there" | `:36-39` | `:34-35` | Same claim, twice. |
| No `bench run`, `selftest` is the 6th subcommand | `:1490-1495` | `:23-28`, `:1493` | Three statements of the same rule. |
| The self-test derivation and the greps that lie | `:1237-1256` | `:71-89` | 20 lines each, same argument, same three numbers. CLAUDE.md's version is the better one. |
| Why `unittest discover` is the only entry point | `:1172-1177` | `:58-61` | Verbatim, including the same `ModuleNotFoundError` sentence. |
| The 7 worked self-test counts | `:1225-1226`, `:1245` | `:63`, `:73-78` | Both anchored by `DOC_CLAIMS` so both are gated — good, but the *prose* is duplicated for no reason. |
| Legend-degeneration rationale | `:601-639` | `:214-216` | Different depth; acceptable. |
| `vendor/aes_gcm.py` rationale | — | `:163-166` | Only in CLAUDE.md; README never says why. |

Roughly **90 lines are duplicated verbatim or near-verbatim** across the two files.

### 3.4 Stale claims — 10+ spot-checks against the tree

| # | Claim | Site | Truth | Verdict |
|---|---|---|---|---|
| 1 | "The suite is **458 tests across 20 modules**" | `README.md:1182` | `unittest discover -s tests -p 'test_*.py'` → 458 in 20 ✅. `pytest tests` → **461 collected** across 21 `test_*.py` files | **CORRECT for the documented runner**, but the project's de-facto runner is pytest and it disagrees — see §2.4. The *real* defect is collection, not the number |
| 2 | "tests/ 458 stdlib tests + committed fixture repositories" | `README.md:1485` | same as row 1 | **consistent with the documented runner** |
| 3 | "Tests (**458 tests in 20 modules**, stdlib only…)" | `CLAUDE.md:37` | same as row 1 | **consistent with the documented runner** |
| 4 | `**Baseline:** … = 152 tests, OK, ~37 s` | `FEATURE_IMPROVEMENTS.md:3` | 461 tests, ~204–307 s | **STALE** |
| 5 | "`zion.py stats` prints 4 of 24 flags" | `FEATURE_IMPROVEMENTS.md:85`, `:280-286`; `FEATURES.md:1541-1544` | `zion.py:209-215` prints **all 24**, each with a reason; `tests/test_cli.py:135-163` proves it | **STALE** (twice) — gen-2 correctly marks it `done`, gen-1 does not |
| 6 | "`bench run` is advertised by the parser and does not exist" | `FEATURE_IMPROVEMENTS.md:85`, `:184-190` | `zion.py:725` `choices=["generate"]`; `tests/test_cli.py:327-333` asserts it | **STALE** |
| 7 | "`cmd_stats` has no test at all and `serve` is never invoked by any test" | `FEATURE_IMPROVEMENTS.md:1408-1414` | `tests/test_cli.py` has `StatsTests` (2), `ServeTests` (4) | **STALE** |
| 8 | "139 `check()` sites" / "139 distinct `check()` names" | `FEATURE_IMPROVEMENTS.md:84` | **200 call sites, 157 distinct** | **STALE** |
| 9 | "`LEGEND_SPEC` — **49 rows**" | `FEATURE_IMPROVEMENTS.md:1722`; `:69` says 49; `:1944` says **52** | `len(emit.LEGEND_SPEC) == 53` | **STALE**, and self-contradictory (49 vs 52) |
| 10 | "31 `FLAG_*` bits", "**21** `INDEX_COLUMNS`" | `FEATURE_IMPROVEMENTS.md:69`, `:1757` | **34** `FLAG_*`/`FLAG2_*` bits; **34** `INDEX_COLUMNS` | **STALE** |
| 11 | "README (957 lines), CLAUDE.md (186), VISUALIZATION_ROADMAP.md (755)" | `FEATURE_IMPROVEMENTS.md:86` | 1 538 / 397 / 901 | **STALE** |
| 12 | "136 new tests, 152 to 288" | `FEATURE_IMPROVEMENTS.md:1957` | 458 | **STALE** |
| 13 | "The self-test harness | 3 | 139 `check()` sites" | `FEATURE_IMPROVEMENTS.md:84` | 200 | **STALE** |
| 14 | "Draw calls ≤ 60: reported by `?bench=1`, asserted by the in-browser self-test" | `bench/results.md:71` | `viewer/js/main.js:7883` asserts `payload.drawCalls <= 90 && growsWithPopulation <= 4` | **STALE** — three numbers in play (60 published, 90 enforced, 80 cited by `FEATURES.md:1630`) |
| 15 | "…exits 1 if any state's own assertion failed, **any console error appeared**, or the self-test did not complete" | `CLAUDE.md:50` | `report.ok` (`verify_city.mjs:617-618`) = `!fatal && selfTestOk && pageErrors.length===0 && redStates.length===0`. A console error *inside* a state window reds that state (`:580-584`), but one outside any window only reaches `report.consoleErrors`/the summary and **does not fail the run** | **IMPRECISE** |
| 16 | "Everything below is read once at load in `viewer/js/main.js`; **nothing else in the address bar is interpreted**" + the 7-row table | `README.md:1110-1126` | `?hold=` is read at `viewer/js/main.js:7897` and is **absent from the table**. `detail.html`'s `?b=` / `?d=` are only in prose at `:854`. `Z-164` is marked `done (wave 5)` | **STALE** — the claim "nothing else is interpreted" is false |
| 17 | "…`js/ main · loader · city · stream · interior · tour · cameras … · facets · vault`" | `README.md:1478-1483` | All 23 modules are listed, including `parts/structure.js`. ✅ | **correct** |
| 18 | "`LEGEND_SPEC` is 53 rows" | `CLAUDE.md:330` | 53 ✅ | **correct** |
| 19 | "**157 distinct `check()` names** across 200 call sites… ten are `vault-*`, of which eight live inside `if (encrypted)`… 149 literal steps… 153 … 161" | `CLAUDE.md:73-78` | `selftest --check`: 157 / 200 / 10 / 8 / 1 pushed / 3 looped / 153 / 161 — **all 8 anchored lines `ok`, 0 MISMATCH** | **correct** |
| 20 | "a Playwright harness that serves a built city over loopback, drives it through **15 named states**" | `CLAUDE.md:49` | `tools/verify_city.mjs:121` `STATES` has exactly 15 entries, `01-…`–`15-…` | **correct** |
| 21 | "vendor PROVENANCE SHA-256 (first 16): `76dea8151bc9352a`" | `vendor/PROVENANCE.md:7` | `shasum -a 256 vendor/three.module.js` → `76dea8151bc9352aef35…` | **correct** |
| 22 | "**Baseline:** `python3 -m unittest discover …` = 152 tests" | `FEATURE_IMPROVEMENTS.md:3` | 461 | **STALE** |
| 23 | J2 "2D minimap of the treemap with the active lens as a choropleth, click to fly" listed as an open suggestion | `VISUALIZATION_ROADMAP.md:179` | `viewer/js/minimap.js` is **758 lines** and does exactly this; `README.md:704-715` documents it as shipped | **STALE** |
| 24 | "Reference repositories: `python3 zion.py stats /Users/denimpatel/Desktop/git/…`" | `README.md:1199-1205` | Paths do not exist for any reader; running them tracebacks (D3) | **MISLEADING** |

**Tally: 16 stale/imprecise claims out of 24 spot-checks (8 correct).** The self-test numbers — the ones the project built a command to protect — are all correct, and so are the two test-count claims *for the runner the docs name*; everything a human typed by hand about the analyzer, the legend, the backlogs or the harness has rotted.

### 3.5 Missing sections

| Section | Present? | Note |
|---|---|---|
| **Install / prerequisites** | **NO** | No heading, no `git clone`, no Python version floor. A reader learns "pure standard library" at `README.md:42-44` but never that Python 3.9 is the floor. `analyzer/parse/python_ast.py:344` shows a 3.10 guard, CI runs **3.12** (`pages-vllm.yml:35`), and the local interpreter is 3.9 — the *only* version anyone actually exercises is the one CI does not. |
| **Troubleshooting** | **NO** | No entry for: `git` missing; target not a git repo (silent ruins); `NO_WEBGL` / `--enable-unsafe-swiftshader` (buried at `README.md:1221` inside a verification snippet); port 8765 in use; `bench/tmp` filling the disk (316 MB measured); a crashed build's exit codes. |
| **Architecture overview** | Partial | `README.md:1444-1488` is a *file tree*, not a pipeline. The pipeline only exists in `CLAUDE.md:99-104`, which is agent-facing. A user has no data-flow diagram. |
| **Contributing** | **NO** | No `CONTRIBUTING.md`. The practical knowledge (how to run one test, how to add a legend row, the `selftest --check` rule, "don't touch `INDEX_COLUMNS`") lives only in `CLAUDE.md:207-397`, addressed to an agent. |
| **Licence** | **NO** | No `LICENSE` file, no licence section. `README.md:8-10` publishes a live demo of a third party's repository and `vendor/three.LICENSE.txt` covers three.js, not the code. `owners.py`'s `CODEOWNERS_PATHS` already looks for a `LICENSE` and the filter chips list it as a special name — the project treats licences as first-class signal and has none itself. (Z-165, `todo`.) |
| **Changelog** | NO | No `CHANGELOG.md`; three backlogs substitute for one, unreliably. |
| **Exit codes** | **NO** | Nowhere is the §1.1 exit-code table written down. A CI author must read `zion.py` to learn that gate failure is 1 and a usage error is 2. |
| **Data-format spec** | NO | `city.json` / `index.json` / `imports.json` / `bridges.json` / `summary.json` / `census.json` / `strings.bin` / `ext.bin` / `f/<id>.json` are documented only as an agent-facing invariant list in `CLAUDE.md:304-310`, `:353-386`. (Z-161, `todo`.) |
| **Glossary** | NO | "city", "build", "locked city", "single-file city", "deployed demo city" are five different nouns; "district", "borough", "region", "plinth", "mayor", "silo", "ruin", "pennant" are only defined in passing. (Z-163, `todo`.) |
| **`.zion/rules.json` reference** | Partial | Prose at `README.md:319-332` shows a JSON example and explains `layers`/`forbid`; the `codes` block (`max_loc`, `max_fanout`, `max_fanin`, `max_cx`, `max_floors`, `max_debt`, per-glob overrides) and override precedence are **not documented anywhere**. (Z-162, `todo`.) |
| **Tools / dev scripts** | Partial | `README.md:1179-1180` says `capture.py`/`capture_hall.py` are "developer tools, not tests". `tools/verify_city.mjs`'s 7 flags are documented in **zero** files. |

### 3.6 Markdown issues

| # | Issue | Where | Severity |
|---|---|---|---|
| **M1** | **Unclosed code fence.** Line 40 opens a fence that closes only at line 327. Everything between renders as monospace: `## The legend` (48) and its five `###` subsections (203, 296, 384, 462, 550) and `## Degenerate data must not look broken` (601) are **not headings**, and the 52-row table at 52–103 is not a table. 7 of 24 headings are destroyed and every `#…` anchor into them is dead. | `README.md:40` | **CRITICAL** |
| M2 | **Broken relative links: 0.** All 5 relative links in `README.md` and 2 in `VISUALIZATION_ROADMAP.md` resolve. But there are only 7 relative links in 5 000+ lines of documentation — every file reference (`analyzer/emit.py`, `viewer/js/city.js`, `bench/results.md`) is inline code, not a link. | all docs | MEDIUM |
| M3 | **Broken anchors: ≥ 8** — every anchor into the swallowed region (`#the-legend`, `#the-five-new-cards`, …) plus the false "nothing else in the address bar is interpreted". | `README.md:40` | HIGH |
| M4 | **Giant table: 52 rows** at `README.md:52-103` (the legend's form table) — and it is inside the broken fence, so it is currently *worse* than giant. | `README.md:52` | HIGH |
| M5 | **Giant tables in the backlogs.** `docs/FEATURES.md:1940-2074` is a **135-row** table; `:1674-1724` is 51 rows; `docs/FEATURE_IMPROVEMENTS.md:39-86` is 48 rows; `:1874-1893` and `:1806-1825` are 20 rows each. | as noted | MEDIUM |
| M6 | **187 lines over 400 characters in `docs/FEATURES.md`** (2 074 lines, 48 800 words, **23.5 words/line**), e.g. `:267` at 800 chars, `:277` at 1 225. The file is machine-dense and unreadable as prose. | `docs/FEATURES.md` | HIGH |
| M7 | **20 lines over 400 chars in `FEATURE_IMPROVEMENTS.md`**, 12 in `VISUALIZATION_ROADMAP.md`, 2 in `README.md` (`:97` at 473 chars, `:1125` at 422). | as noted | MEDIUM |
| M8 | **189-line wall of bullets with no subheadings.** `CLAUDE.md:207-397` "Key invariants to preserve" is ~30 bullets in one flat list covering heights, LOD, vertex colours, prop budgets, legend keys, query words, the self-test harness, `INDEX_COLUMNS`, threshold constants, manifest keys, the colour tables, the City Guide, streets, encryption scope and repo-write policy. A reader cannot find "the LOD rule" without reading all 189 lines. | `CLAUDE.md:207` | HIGH |
| M9 | **No table of contents** in a 1 538-line README or a 397-line CLAUDE.md. | both | MEDIUM |
| M10 | **Prose-as-documentation for line references that rot.** `README.md:1500` `createCityHall` in `viewer/js/city.js:4292`; `README.md:1499` `CityHall` in `viewer/js/tour.js:21`; `VISUALIZATION_ROADMAP.md:147` `emit.py::_harbour`, line 1622; `:148` `city.js::_addHarbour`, line 3080. I checked none of these; the backlog itself records them as already moved twice. | various | MEDIUM |
| M11 | **Two code fences with a redundant leading backslash**: `README.md:1220` `"/Applications/Google Chrome.app/…" \\` inside a fenced block — the `\\` renders literally. | `README.md:1220` | LOW |
| M12 | **`docs/FEATURES.md` and `docs/FEATURE_IMPROVEMENTS.md` both claim to be the authoritative backlog** (see §4.3), and both carry a "What shipped"/"Waves" section. | both | HIGH |

### 3.7 Accessibility of the docs themselves

`README.md:1405-1441` "Accessibility, and what it is not" is a genuine, well-scoped section. But: the whole documentation is **two images of one old city** (`README.md:3-5`) for a tool whose entire argument is visual legibility. No screenshot of the City Guide, Health tab, Filter tab, plan view, minimap, encrypted city, A/I chart, flood map, clone arcs, census colonnade, grades, detail window or tour. (Z-167, `todo`.) `docs/FEATURES.md` and the two other backlogs have **no images at all**.

---

## 4. Roadmap status

### 4.1 `docs/VISUALIZATION_ROADMAP.md` (901 lines) — the archive

Explicitly superseded by the two later backlogs (`VISUALIZATION_ROADMAP.md:79-87` blockquote, `:305-307`). Its value is the S1–S19 status table (`:279-294`) and the G1–G11 "current state & gaps" (`:323-393`), both of which are annotated as historical. **Status: ARCHIVE — keep, but it must not be presented as a backlog.**

| Item | Roadmap's own claim | Verified against the tree | Verdict |
|---|---|---|---|
| S1 age, S2 scaffolding, S3 era, S4 heat, S5 district heat | Shipped (`:281`) | `main.js` draws all five; `README.md:832-846` documents them | **IMPLEMENTED** |
| S6 co-change pairs | Shipped, revised (`:282`) | `bridges.json`; arcs are selection-only (`CLAUDE.md:377-378`) | **IMPLEMENTED (revised)** |
| rooftop beacon (part of S4) | Shipped (`:283`) | `city.js` 3-tier beacon | **IMPLEMENTED** |
| S8 downtown/centrality | Shipped (`:284`) | `README.md:841-846` | **IMPLEMENTED** |
| S9 floors that mean something | Shipped (`:285`) | `parts/structure.js`, `interior.js::plateColour` | **IMPLEMENTED** |
| S10 complexity bracing | Shipped (`:286`) | `parts/structure.js` cross-bracing | **IMPLEMENTED** |
| **S11 underground utilities** | Shipped, revised as selection-only (`:287`) | `selection.js` utility lines | **IMPLEMENTED (revised)** — the row's "real remaining work" clause is now itself stale |
| S12 bus-factor-1 | Shipped (`:288`) | `README.md:789-793` `bus<2` | **IMPLEMENTED** |
| S13 nested districts | Shipped (`:289`) | `layout.py` nested treemap; `test_nesting.py` pins it | **IMPLEMENTED** |
| S14 drill-down/breadcrumb | Shipped (`:290`) | breadcrumb, `Inspector.showRegion`, focus fade | **IMPLEMENTED** |
| S15–S18 facet index, filter bar, lens, chips | Shipped (`:292`) | `index.json` + `facets.js` | **IMPLEMENTED** |
| S19 detail window | Shipped as a report (`:293`) | `detail.html` + in-page overlay (`README.md:848-859`); lasso-select not built | **IMPLEMENTED (partial)** |
| **S7 time-lapse** | Shipped as the History slider (`:294`) | `city.js::setTimeline`, `main.js::setupHistory` | **IMPLEMENTED (revised)** |
| A1–A5, B6–B9, C10–C12, D13–D15, E16–E18 (`:205-227`) | all Shipped | all present in the tree | **IMPLEMENTED** |
| R focus fade | Shipped (`:225`) | `main.js::applyActiveFilter` | **IMPLEMENTED** |
| R lens key with per-band counts | Shipped (`:226`) | `main.js::renderLensKey` | **IMPLEMENTED** |
| R contact shadows | Shipped (`:227`) | `city.js::_addPlinthShadows` | **IMPLEMENTED** |
| R inspector charts | Shipped (`:228`) | `inspector.js` | **IMPLEMENTED** |
| R map labels | Shipped (`:229`) | `labels.js` | **IMPLEMENTED** |
| **R hover dims unrelated districts** | **Not built** (`:230`) | no hover-dim code in `city.js` | **NOT DONE** (correctly marked) |
| **F4 prefab clones** | open (`:111-113`) | `clones.py` finds clones; the *selection beacon for twins* is drawn as clone arcs (`CLAUDE.md:190`) | **PARTIAL** — detection shipped, the "matching roof beacon" form did not |
| **F5 which floor is on fire** | open (`:114-115`) | mapped to Z-233; `test_health.py::FloorRiskTests` exists | **PARTIAL** — see `:96` of the file |
| **F6 change-set blast radius** | open (`:116-118`) | per-file impact only; no union over a change set | **NOT DONE** |
| **F7 temporal coupling strength** | **Still open** (`:119-123`) | rings graded by `sqrt(shared/busiest)` — a thickness, not support/confidence | **NOT DONE** (correctly marked) |
| G3 front doors / export surface | open (`:127-128`) | Z-041, `todo` | **NOT DONE** |
| G4 zoning by role | open (`:129-131`) | Z-067, `todo` | **NOT DONE** |
| G5 stable-dependency principle | open (`:132-133`) | no such flag in `metrics.RepoFlags` | **NOT DONE** |
| G6 package cohesion | **Shipped** (draw half) (`:134-140`) | `districts[].cohesion` → `district-cohesion-edges` | **PARTIAL** — the **merge** half did not (stated) |
| H2 the waterfront | **Shipped** (`:144-151`) | `manifest.harbour` → `city.js::_addHarbour` | **IMPLEMENTED** |
| H3 more manifests (`go.mod`, `Cargo.toml`, `pom.xml`, `Gemfile`) | open (`:152-153`) | `deps.py:337-341` reads only `requirements*.txt`, `pyproject.toml`, `package.json` | **NOT DONE** |
| H4 civic infrastructure | open (`:154-155`) | not in the tree | **NOT DONE** |
| H5 lockfile age | open (`:156`) | not in the tree | **NOT DONE** |
| I2 census in City Hall + report | **Half shipped** (`:160-166`) | colonnade shipped; `report.py` has no census section; no slope-based `--fail-on` | **PARTIAL** (correctly marked) |
| **I3 ghost footprints (removed files)** | **Still open** (`:167-171`) | the *grown/shrunk* wireframe shipped; nothing reserves a plot for a removed file | **NOT DONE** (correctly marked) |
| I4 before/after split view | open (`:172`) | not in the tree | **NOT DONE** |
| I5 growth rings | open (`:173-174`) | not in the tree | **NOT DONE** |
| J1 symbol search over **floor** names | open (`:178`) | `palette.js:443-481` shows a file's floor *count*; there is no fly-to-floor | **PARTIAL** |
| **J2 2D minimap** | open (`:179`) | `viewer/js/minimap.js`, **758 lines**, does exactly this | **STALE — it shipped** |
| J3 per-floor facade bands | open (`:180-181`) | not in the tree | **NOT DONE** |
| J4 colour-blind-safe lens palettes | open (`:182`) | `grep -rni 'colourblind\|colorblind\|deuteran' viewer/` → **0 hits** | **NOT DONE** |
| J5 newcomer's tour | open (`:183-184`) | `tour.js` is the existing guided tour; no entry-points→downtown route | **NOT DONE** |
| K1 Conway check | open (`:188`) | `architecture.py:29,349` computes coordination cost; the *cluster-vs-boundary comparison* is Z-033, `todo` | **PARTIAL** |
| K2 review latency / PR size | open (`:189`) | needs hosted-git export; not in the tree | **NOT DONE** |
| K3 coverage import (`coverage.xml`, `lcov.info`) | open (`:190`) | not in the tree | **NOT DONE** |
| Shipped F1, F2, F3, G1, G2, H1, I1, R (`:59-66`) | Shipped | present; `test_third_layer.py` (15 tests) pins them | **IMPLEMENTED** |
| mid LOD tier + per-district budget | Z-290/Z-291 (`:101`) | `CLAUDE.md:222-231`; `check('lod-budgeted-per-district')`, `check('mid-tier-renders')` | **IMPLEMENTED** |
| "what was cut" caps audit | Z-200/201/271 (`:102`) | `manifest.caps` + `city.propCaps` → `main.js::renderCapsAudit`; the named `check('caps-disclosure-rendered')` is **still missing** | **PARTIAL** |
| survey marks (scale bar, north, lens key) | Z-289 (`:103`) | `check('ground-survey-marks')`; the `survey_marks` legend row was **not** added | **PARTIAL** (stated) |
| street-name plates | Z-277 (`:104`) | `check('street-name-plates')`; no `street_names` legend row | **PARTIAL** (stated) |

**VISUALIZATION_ROADMAP: 30 IMPLEMENTED, 6 PARTIAL, 17 NOT DONE, 1 STALE-but-shipped (J2).**

### 4.2 `docs/FEATURE_IMPROVEMENTS.md` (1 963 lines) — generation one

175 items `Z-001`…`Z-175`, tracks A–I.

| Status | Count |
|---|---|
| `done (wave 1)` | 29 |
| `done (wave 2)` | 10 |
| `done (wave 3)` | 21 |
| `done (wave 4)` | 15 |
| `done (wave 5)` | 5 |
| **`partial`** | **8** |
| **`todo`** | **82** |
| **`blocked on Z-0NN`** | **4** |

### 4.3 `docs/FEATURES.md` (2 074 lines) — generation two

133 items `Z-200`…`Z-332`, tracks T1–T7.

| Status | Count |
|---|---|
| `done` (with a named acceptance test) | 39 |
| **`todo`** | **93** |
| (one item with a non-standard status line) | 1 |

### 4.4 The status-desynchronisation problem (this is the finding)

The two backlogs describe the **same work** and **disagree on both authority and status**:

| Item | `FEATURE_IMPROVEMENTS.md` (gen 1) | `docs/FEATURES.md` (gen 2) | Tree |
|---|---|---|---|
| Z-012 / Z-025 `bench run` | `todo` `:184-190` (`Where:` cites `zion.py:417 choices=["generate","run"]`) | `done` — Z-325 `:1552-1561` | `zion.py:725` `choices=["generate"]`; `test_cli.py:327-333` |
| Z-024 `stats` prints 4 of 24 flags | `todo` `:280-286` (`Where:` cites `zion.py:151`, a line that no longer exists) | `done` — Z-324 `:1541-1550`, `Supersedes: Z-024, Z-159` | `zion.py:209-215` prints all 24 |
| Z-159 CLI tests | `todo` `:1408-1414` ("`cmd_stats` has no test at all and `serve` is never invoked by any test") | `done` — Z-324/325/326, `Supersedes: Z-159` | `tests/test_cli.py`, 14 tests |
| Z-214 `build` writes `$CWD/out` | `todo` | not present (folded into T1) | `zion.py:40-47,278` → cache dir |
| Z-018 `report --baseline` keying | `todo` `:232-238` | — | **gen 1 is right** — see D1 |
| Z-172 share expensive fixtures | `todo` `:1512-1518` | — | gen 1 right (`_history_repo` ×3) |
| Z-171 subprocess timeouts | `todo` `:1504-1510` | — | gen 1 right (`support.py:40` no timeout) |
| Z-149/150 CI jobs | `todo` `:1328-1342` | `todo` — Z-330 `:1605-1614`, `Supersedes: Z-149, Z-150` | neither done |
| Z-151 `FLAG_BITS` name mirror | `partial` `:1344-1350` | `todo` — Z-328 `:1584-1593` | still position-only |
| Z-165 `LICENSE` | `todo` `:1456-1462` | — | absent |
| Z-166 "limits of this build" | `done (wave 5)` `:1464-1470` | — | `README.md:1529-1538` — 4 items, the promised extras are **not** there. **Status is wrong: `partial`.** |
| Z-164 URL parameters | `done (wave 5)` `:1448-1454` | — | `?hold=` missing from the table → **Status is wrong: `partial`.** |
| Z-175 retire duplicate numbering | `todo` `:1536-1542` | — | still two live backlogs |

**Two items marked `done (wave 5)` are not done** (Z-164, Z-166), and **at least three items marked `todo` in gen 1 shipped** and are marked `done` in gen 2. Meanwhile `FEATURE_IMPROVEMENTS.md:3` still advertises a 152-test baseline, `:7` still calls itself "the single backlog … authoritative for every proposed change to this repository, from here on", and `:1722` still says `LEGEND_SPEC` has 49 rows.

**Still genuinely NOT DONE in my area (CLI / tests / docs / CI), consolidated from both backlogs:**
`Z-011` (dead code: `max_floor_detail`, `archetype_for` unused params, `notebook.kernel`), `Z-018` (baseline keying), `Z-019` (`depth` column ambiguity), `Z-020` (duplicate `main_sequence`/`abstractness` legend rows), `Z-022` (district area is only *approximately* proportional), `Z-023` (single-district repo), `Z-062`/`Z-063` (silent caps, `--max-buildings` announcement), `Z-149`/`Z-150`/`Z-330` (all CI jobs), `Z-151`/`Z-328` (name-level bit mirror, `FLAG_BITS2`/`FLAG_ALIASES`/`EXTRA_TERAMS` mirror), `Z-153` (manifest round-trip), `Z-155` (snapshot workflow), `Z-156` (stdlib JS validator), `Z-157` (a11y smoke test), `Z-158` (pin the self-test check set), `Z-160` (single-fixture blind spots), `Z-161` (data-format spec), `Z-162` (rules.json reference), `Z-163` (glossary), `Z-165` (`LICENSE`), `Z-167` (screenshots), `Z-168` (contrast audit), `Z-169` (structural a11y), `Z-170` (perf baseline), `Z-171` (timeouts + git preflight), `Z-172` (shared fixtures), `Z-173` (`--fail-on` table test), `Z-175` (retire duplicate numbering), `Z-204` (`finalize_clones` not idempotent), `Z-211`/`Z-331` (derive the published counts), `Z-296` (the unreachable `.github/workflows/` special), `Z-297` (totality test over `NUMERIC`/`HELP`), `Z-318` (don't serve a failed build — *now done*, `zion.py:407-412`), `Z-324`-`Z-327` (Z-327 harness failure modes), `Z-329` (test `history._extract` + census retention), `Z-332` (vendor hash + bench gate reproducible).

**Count of roadmap items still not done in my area: 39 of 64 relevant items (61%).** Track I alone has 26 items of which 19 are `todo`.

---

## 5. CI & automation

`.github/workflows/` contains exactly one file: `pages-vllm.yml` (52 lines). `.github/` has no other directory.

### 5.1 What `pages-vllm.yml` does, step by step

| Lines | What |
|---|---|
| `1` | `name: Deploy vLLM city to GitHub Pages` |
| `3-8` | Triggers: `workflow_dispatch`; `push` to `main`; `schedule` `cron: "0 6 * * 1"` (weekly, "so the city tracks upstream vLLM") |
| `10-13` | `permissions: contents: read`, `pages: write`, `id-token: write` — correctly least-privilege |
| `15-17` | `concurrency: {group: pages, cancel-in-progress: true}` — good |
| `23-24` | `actions/checkout@v4` — **Zion itself**, no ref pinned to a SHA |
| `26-31` | `actions/checkout@v4` of **`vllm-project/vllm`** into `vllm/` with `fetch-depth: 0` (full history, needed for authorship/churn/coupling) — **no `ref:`**, so it always tracks `main`; **not cached**, so every weekly run re-downloads the whole vLLM history |
| `33-35` | `actions/setup-python@v5`, `python-version: "3.12"` — **the only version CI ever exercises; the docs target 3.9 and the local interpreter is 3.9** |
| `37-38` | `python3 zion.py build vllm -o _site` — the one build step |
| `40-42` | `actions/upload-pages-artifact@v3`, `path: _site` |
| `44-52` | `deploy` job, `needs: build`, `environment: github-pages`, `actions/deploy-pages@v4` |

### 5.2 What is missing

1. **No test job.** Not one of the 461 tests runs in CI. Z-149, Z-150, Z-330 all `todo`.
2. **No lint of any kind.** No `ruff`, no `flake8`, no `mypy`, no `bandit`, not even `python3 -m compileall`. Nothing checks 300 KB of Python.
3. **No JS syntax check.** ~490 KB across 23 `viewer/js` modules, no `node --check` step. (Z-156.)
4. **No `?selftest=1` job.** The 153/161 self-test is never run. (Z-150.)
5. **No `verify_city.mjs` job.** The 15-state Playwright harness is never run.
6. **No `--fail-on` gate anywhere.** The tool's own CI gate is documented (`README.md:27`, `zion.py:718`) and never used on itself or on anything.
7. **No version matrix.** 3.12 only. The interpreter anyone actually develops on (3.9) is untested in CI; `analyzer/parse/python_ast.py:344` even has a 3.10-specific code path with no coverage.
8. **No coverage measurement**, no `--fail-under`.
9. **Every action is tag-pinned, not SHA-pinned** — `checkout@v4`, `setup-python@v5`, `upload-pages-artifact@v3`, `deploy-pages@v4`. A moved tag changes the build. (Z-330.)
10. **`fetch-depth: 0` on a large third-party repo with no cache** — the weekly job pays the full clone cost every Monday.
11. **The published artifact is a plaintext index of vLLM's paths, authors and docstrings, and neither the workflow nor the README says so.** `_site` is uploaded to GitHub Pages unencrypted. This is a deliberate-looking choice that is documented nowhere — the exact defect class Z-015 was created to prevent for `ext.bin`.
12. **No `404.html`**, so the Pages site 404s on any deep link; and no `--single-file` build, so the single-file path is never exercised.
13. **No `pull_request` trigger** — CI cannot gate a change before it merges.
14. **No `bench` regression job** and no check that `bench/results.md`'s numbers still hold. (Z-332.)
15. **No docs-accuracy job**, which is why 18 stale claims survived. (Z-211/Z-331.)
16. **The weekly rebuild is unpinned to a vLLM ref** — the demo silently changes content every Monday with no diff surfaced.
17. **`tools/verify_city.mjs` is not run in CI even though it works.** I was briefed node was unavailable, so I read the harness statically; a peer session established that node v24.21.0 is present at `/Users/pvrun/.nvm/versions/node/v24.21.0/bin` and that `node tools/verify_city.mjs --city <fresh>` runs **green** against a freshly built city: 15 states, 0 red, 0 console errors, 0 page errors, self-test **153/153 complete=true ok=true**, exit 0. So a 15-state, self-test-gated, exit-code-1 harness exists, works, and has no workflow. It should be a required job on `pull_request`. (Its `playwright` resolution at `verify_city.mjs:46-61` also hardcodes that nvm path as candidate 2, which is why it is not portable — see I55.)

---

## 6. Packaging & installation

**Confirmed: there is no `pyproject.toml`, no `setup.py`, no `setup.cfg`, no `requirements.txt`, no `requirements-dev.txt`, no `tox.ini`, no `Makefile`, no `MANIFEST.in`, no `.python-version`, no `conftest.py`, no `pytest.ini`, no `LICENSE`, no `CONTRIBUTING.md`, no `CHANGELOG.md`, no `CODEOWNERS`.** `git ls-files` top level is exactly: `.github .gitignore CLAUDE.md README.md analyzer bench docs sample-zion.gif sample-zion.png tests tools vendor viewer zion.py`.

**How a user installs this today:**

```
git clone <this repo>
python3 zion.py stats  /path/to/repo
python3 zion.py build  /path/to/repo
python3 zion.py serve  /path/to/repo
```

That is the whole installation. `zion.py:11` states "Pure standard library. No npm, no Node, no third-party packages, no install step." and `README.md:42-44` repeats it. It is **honest and it works** — `zion.py:26` does `sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))`, so the script is location-independent, and the only third-party code is the vendored `vendor/three.module.js` (pinned, MIT, with `vendor/PROVENANCE.md`) and the hand-written `vendor/aes_gcm.py`.

**Three consequences of having no packaging:**

- **The analyzer is not importable as a library.** `analyzer/crypto.py:61` does `from vendor.aes_gcm import gcm_encrypt`, and `vendor/` has **no `__init__.py`**. The import resolves only because `zion.py:26` puts the repo root on `sys.path`. Measured: `cd /tmp && python3 -c "import sys; sys.path.insert(0,'<repo>'); import analyzer"` succeeds, but `sys.path.insert(0,'<repo>/analyzer'); import crypto` → `ModuleNotFoundError: No module named 'vendor'`. Any third-party consumer, or any test that chdirs, hits this.
- **There is no version.** `zion.py` has no `__version__`; no `zion.py --version` exists. The Pages artifact gives no indication which Zion built it.
- **There is no declared Python floor.** `zion.py` uses PEP 604 unions (`str | None` at `:47`, `:60`, `:73`) under `from __future__ import annotations` (`:17`) so 3.7+ parses it, but `analyzer/parse/python_ast.py:344` reports a 3.10 `match` statement as a parse limitation, and `analyzer/deps.py:139` branches on `tomllib` availability. 3.8 is untested and undocumented. CI tests only 3.12.

**Minimum viable packaging fix** (all four, no dependencies): `pyproject.toml` with `[project] name="zion" requires-python=">=3.9"` and a `[project.scripts] zion = "zion:main"`; `vendor/__init__.py`; `__version__` in `zion.py` plus a `--version` flag; `LICENSE`.

---

## 7. Improvement ideas — 45 concrete, independently verifiable items

Format: **file:line** · change · acceptance criterion (something a command or a test can check).

### CLI — error handling and exit codes (D3, D7, D8)

| # | Site | Change | Acceptance |
|---|---|---|---|
| **I1** | `zion.py:51` `prepare_analysis` | Wrap the `FileWalker` construction in `try/except (NotADirectoryError, NotAFileError, OSError)` and return a clean error from each `cmd_*`. | `python3 zion.py stats /nonexistent` → exit **2**, stderr contains `error:` and **not** `Traceback`. Asserted by a new table-driven test over `stats`/`build`/`report`/`serve`. |
| **I2** | `zion.py:359-361` (`report -o`) | `os.makedirs(os.path.dirname(args.output), exist_ok=True)` before the `open`. | `python3 zion.py report . -o /tmp/zz/sub/r.md` exits 0 and the file exists; today it tracebacks with `FileNotFoundError`. |
| **I3** | `zion.py:675` (`--district-depth`) | Validate `>= 1` in a `_positive_int` type; reject `0`/negative with `error: --district-depth must be >= 1`. | `python3 zion.py stats . --district-depth 0` exits 2 with that message; `--district-depth 2` still works. |
| **I4** | `zion.py:677` (`--max-buildings`) help | Add "…; the build records the cut in `manifest.caps` and `stats` prints `(truncated)`". | `python3 zion.py build --help \| grep -q truncated` succeeds. |
| **I5** | `zion.py:279` | Delete the dead `getattr(args, "passphrase", None)` lookup, or add a real `--passphrase-file` flag. | `grep -c "getattr(args, \"passphrase\"" zion.py` → `0`, and `serve --encrypt` still builds (its `Namespace` field is renamed to an explicit parameter). |
| **I6** | `zion.py:1-15` + `zion.py:665` | Add a `__version__ = "…"` constant and a `--version` action. | `python3 zion.py --version` exits 0 printing a `^\d+\.\d+` version; a test asserts the regex. |
| **I7** | `zion.py:669` | Add `setUpModule`-style `git` preflight in `main()`: `shutil.which("git")`, and `git rev-parse` inside `args.repo`, printing `warning: <repo> is not a git repository; analysing as noise` and continuing. | With `PATH` stripped of `git`, `zion.py stats <repo>` prints the warning and exits 0; without git, exits 2 with `error: git is required`. |
| **I8** | `zion.py:434` | Name the magic `0.4` as `OPEN_BROWSER_DELAY = 0.4` and honour `BROWSER=echo` so `--open` is testable. | With `BROWSER=echo`, `zion.py serve --open` spawns `echo` and exits; today it opens a real browser. |
| **I9** | `zion.py:725` | Drop the redundant `default="generate"` and the `nargs="?"`, or document why all three coexist. | `zion.py bench --help` still shows `[{generate}]`; `tests/test_cli.py:327-329` still passes. |
| **I10** | `zion.py:451` | Change the default `bench` target to `os.path.join(tempfile.gettempdir(), …)` or require `--dir` when `--files` is the default. | Bare `python3 zion.py bench` no longer writes into `$CWD`. |

### CLI — missing flags (natural gaps)

| # | Site | Change | Acceptance |
|---|---|---|---|
| **I11** | `zion.py:679` | Add `--cache-dir DIR` as the flag form of `ZION_CACHE`. | `python3 zion.py build <repo> --cache-dir /tmp/z` writes to `/tmp/z/<slug>-<sha10>` and the printed `output` line names it; `tests/test_cli.py:179-206` still passes. |
| **I12** | `zion.py:696-709` | Add `--host` to `serve` (default `127.0.0.1`) and use it at `:427`/`:428`. | `python3 zion.py serve <repo> --host 127.0.0.1 --port 0` prints that host; `--host 0.0.0.0` binds and the printed URL reflects it. |
| **I13** | `zion.py:330-368` | Add `--encrypt` to `report`, read `ZION_PASSPHRASE`, and pass it into `compare_baseline` (fixes D1). | With `ZION_PASSPHRASE` set, `zion.py report <enc repo> --encrypt --compare HEAD~1` produces a keyed delta whose `delta.baseline.keying == "hmac"` and whose `added`/`removed` match `zion.py build --encrypt --compare HEAD~1`. |
| **I14** | `zion.py:343-346` | Validate `baseline["keying"]` and exit 2 with `error: --baseline: needs a passphrase (summary is hmac-keyed)` when the report cannot supply a key. | `zion.py report <repo> --baseline <hmac summary>` exits 2 with that message; a plaintext summary still exits 0. |
| **I15** | `zion.py:724-728` | Add `zion.py rules <repo>` printing the effective `.zion/rules.json` (layers, forbid, codes, budgets) as JSON. | `python3 zion.py rules <repo>` exits 0 and its JSON's key set equals `architecture.load_rules(<repo>)`'s; a repo with no rules file prints `{}` and exits 0. |
| **I16** | `zion.py:724-728` | Add `--dry-run` to `bench generate` (print the plan, write nothing). | `python3 zion.py bench generate --files 100000 --dry-run` exits 0 in < 2 s and creates no directory. |

### CLI — `--help` quality

| # | Site | Change | Acceptance |
|---|---|---|---|
| **I17** | `zion.py:667` `prog="zion"` | Use `os.path.basename(sys.argv[0])` so usage lines match the command a user types. | `python3 zion.py badcommand` prints `zion.py: error: …` and `usage: zion.py …`, not `zion:`. |
| **I18** | `zion.py:665-668` | Add `formatter_class=argparse.RawDescriptionHelpFormatter` and an `epilog` with three worked examples to the top-level parser. | `python3 zion.py --help` output contains a literal `examples:` section and the line `python3 zion.py report /path/to/repo --fail-on new-cycle`. |
| **I19** | `zion.py:712`, `:726`, `:727` | Add `help=` to `--format`, `--files`, `--dir`. | A new test asserts every option in every subparser's `--help` has non-empty help text. Today three fail. |
| **I20** | `zion.py:706` | Add `help="port to bind (0 picks a free one); default 8765"` to `--port` and document that `0` is safe in CI. | `python3 zion.py serve --help` mentions `8765` and `0`. |
| **I21** | `zion.py:718-721` | Generate the `--fail-on` condition list from `analyzer.report.TOTAL_KEYS` + `SIGNAL_ALIASES` instead of typing 13 names. | Every key in `TOTAL_KEYS` appears in `python3 zion.py report --help`. Today 11 do not (`oversized`, `orphans`, `knowledge`, `bugprone`, `codes`, `undeclared`, `undeclared-dep`, `rising`, `rising-hotspot`, `hiddencoupling`, `bugprone`). |

### Tests — collection, ports, environment (the measured flake)

| # | Site | Change | Acceptance |
|---|---|---|---|
| **I22** | new `tests/conftest.py` | Add `collect_ignore_glob = ["fixtures/*"]` (and `norecursedirs`) so pytest and `unittest discover` agree. | `pytest tests -q --collect-only -q` reports **458**, matching `README.md:1182` and `CLAUDE.md:37`, with zero node ids under `tests/fixtures/`. Today it reports 461 with 3 nodes from a fixture file. |
| **I23** | `tests/test_cli.py:242` and `:258-259` | Delete the literal `port = 8931`; use `--port 0` and parse the printed URL, exactly as `:225`/`:265`/`:289` do. | `grep -c "8931" tests/test_cli.py` → `0`. The test then passes with an unrelated `http.server` on 8931 (which I reproduced: PID 59893 made it fail). |
| **I24** | `tests/support.py:29-30`; `tests/test_golden.py:153` | Delete `DEMO_SMALL`/`DEMO_LARGE` and the `# noqa: F401` import. | `grep -rn "/Users/" tests/ tools/ *.py` matches nothing. |
| **I25** | `tests/support.py:40-43` | Add `timeout=60` to `_run`, and a `setUpModule` in every test module that `skipUnless(shutil.which("git"))`. | With `git` removed from `PATH`, `pytest tests -q` skips in one message instead of 500 errors. With a `git` that hangs, the suite fails in 60 s per call. |
| **I26** | `tests/test_cli.py:36` | Lower `run_zion`'s default `timeout=600` to 180 and add a per-call override for the `bench` case. | No test can wait more than 180 s on a `zion.py` subprocess. |
| **I27** | `tests/test_deeper.py:139`, `:176`, `:340`, `:379`; `tests/test_health.py` `_repo` | Cache the 40-commit and 7-commit repos in `setUpClass` at class scope. | The three `_history_repo` call sites share one directory (assert `os.stat(...).st_ino` is equal); `test_deeper`'s three tests drop from 14.1 s combined to ≈ 7.5 s. |
| **I28** | `tests/test_parsers.py:315`, `:404` | Wrap both `assertLess(elapsed, 5.0)` in `skipUnless(not os.environ.get("ZION_SKIP_TIMING"))`, and print the measured time in the failure message. | `ZION_SKIP_TIMING=1 pytest tests/test_parsers.py -q` reports 2 skipped; the default run still bounds them. |
| **I29** | new `tests/test_viewer_modules.py` (Z-156) | With `html.parser`/regex, resolve every relative `import … from './x.js'` in `viewer/js/**/*.js` and assert the target exists and exports the named symbols; run `node --check` when `node` is on `PATH`. | Renaming `viewer/js/labels.js` fails the suite with `labels.js not found`; today a typo is a 404 at boot. |
| **I30** | new `tests/test_capture_importable.py` | `import tests/capture.py` and `tests/capture_hall.py` (or `runpy` them with `--help`) so a syntax error in a never-collected dev tool is still caught. | Introducing a syntax error in `tests/capture.py` fails `pytest tests -q`. |
| **I31** | new `tests/test_vendor.py` (Z-332) | Recompute `sha256(vendor/three.module.js)[:16]` and assert it equals `vendor/PROVENANCE.md`'s recorded value; also assert `vendor/__init__.py` exists. | A one-byte change to the vendored file fails the suite. The hash is currently correct (`76dea8151bc9352a`). |
| **I32** | new `tests/test_importable.py` | Run `python3 -c "import analyzer.crypto"` in a subprocess with `cwd=` a temp dir and `PYTHONPATH` = repo root; assert exit 0. | The test fails today with `ModuleNotFoundError: No module named 'vendor'`; it passes once `vendor/__init__.py` exists. |
| **I33** | new `tests/test_docs.py` (Z-211/Z-331) | Derive the counts `README.md`/`CLAUDE.md` quote (test count, module count, `LEGEND_SPEC` rows, `INDEX_COLUMNS` length, flag-bit count, self-test totals) from the tree and assert they match the text. | Changing `461` to `460` in `README.md:1182` fails the test. It fails today on three of those six. |
| **I34** | new `tests/test_workflow.py` (Z-330 acceptance) | Parse `.github/workflows/*.yml` and assert (a) every `uses:` is SHA-pinned and (b) a job named `test` exists that runs the suite. | The test fails today: `pages-vllm.yml:24` uses `checkout@v4` and no `test` job exists. |
| **I35** | new `tests/test_history.py` (Z-329) | Cover `history._extract`'s traversal guard (`history.py:295-308`) with a tar containing `../escape`, and `CENSUS_LIMIT = 30` (`history.py:41`) retention with 31 builds. | A 31-build test asserts `len(census["entries"]) == 30` and that the oldest is the one dropped; the traversing member never lands outside `base`. Both have **never** executed. |
| **I36** | new `tests/test_bench_gate.py` (Z-332) | Parse the ceiling out of `bench/results.md:71` and assert it equals the literal in `viewer/js/main.js:7883`. | Fails today: 60 published vs 90 enforced. Passing is the deliverable. |
| **I37** | `tests/support.py:178-181` | Add `resolve(strict=False)` and a `resolve_strict()` that raises; migrate the emit-contract assertions in `test_emit.py`/`test_golden.py` to the strict form. | An out-of-range index in a `test_emit.py` assertion raises `AssertionError` naming the index, instead of comparing against `""`. |
| **I38** | `tests/test_cli.py` | Add a `--help` shape test: for all 6 subparsers, every option has non-empty help and every `default` is visible. | Fails today on `--format`, `--files`, `--dir`, `--port` (see I19/I20). |
| **I39** | `tests/test_cli.py` | Add the `Z-173` table-driven `--fail-on` test over every key in `TOTAL_KEYS`, asserting `gate.failures` **and** `gate.unevaluated`. | Every documented condition has a case; `report --fail-on nonexistent-thing` asserts `unevaluated` is non-empty and the exit code is 0 with a visible skip line. |
| **I40** | `tests/test_cli.py` | Add a `stats --json` schema test pinning all 17 payload keys. | Renaming a key in `zion.py:160-177` fails the suite. |

### Docs — README

| # | Site | Change | Acceptance |
|---|---|---|---|
| **I41** | `README.md:40` | **Delete the stray ``` that opens a fence never closed before line 327.** | The document's fence count becomes even; `## The legend` (48) and the five `###` under it render as headings; the 52-row table at 52–103 renders as a table; a `grep -c '^```' README.md` returns an even number (currently 33). |
| **I42** | `README.md:1182`, `README.md:1485`, `CLAUDE.md:37` | The counts are correct for `unittest discover` but wrong for `pytest`, which is the runner actually in use. Add one sentence naming both figures and the reason they differ, and add the missing 21st module (`tests/fixtures/…` is collected by pytest only). | `python3 -m unittest discover -s tests -p 'test_*.py' \| tail -3` prints 458 and `pytest tests -q` prints 458 too, after I22. **Today the two runners disagree** and the docs only describe one. |
| **I43** | `README.md:1118-1126` | Add `?hold=<check-name>` to the URL-parameters table and correct "nothing else in the address bar is interpreted". | `grep -q 'hold' README.md` in the table region succeeds; `viewer/js/main.js:7897` is the cited source. |
| **I44** | new `## Install and requirements` after `README.md:45` | State: `git clone`, Python ≥ 3.9, no dependencies, `git` on `PATH` required; and name the one caveat (3.12 in CI, 3.9 local, 3.8 untested). | A reader can install from that section alone; a test asserts the heading exists and that the string `3.9` appears in it. |
| **I45** | new `## Troubleshooting` after `## Assumptions and limits` | Six entries: `git` missing; target is not a git repository; `NO_WEBGL` / `--enable-unsafe-swiftshader`; port 8765 in use; `bench/tmp` disk usage (316 MB measured); the exit-code table. | The exit-code table in §1.1 of this report is present verbatim; each entry names the exact error string the tool emits. |
| **I46** | new `## Contributing` | How to run one test, how to add a legend row, the `selftest --check` rule, the append-only `INDEX_COLUMNS`/`FLAG_*` rule, and the "no generated cities in git" rule — currently only in agent-facing `CLAUDE.md`. | A newcomer can add a legend row following the document alone; cross-reference `CLAUDE.md:207-397` for the full invariant list. |
| **I47** | new `LICENSE` (repo root) | Add a licence; the project's own `owners.py` `CODEOWNERS_PATHS` already looks for one. | `LICENSE` exists and `python3 zion.py stats .` lists it among the detected special files. (Z-165.) |
| **I48** | `README.md:1196-1206` | Mark the two `/Users/denimpatel/…` reference repositories explicitly as the author's machine, and say what a reader should substitute. | The block's header names it as non-reproducible, and no `python3 zion.py stats` invocation in the README points at a path that does not exist. |
| **I49** | `README.md:1444-1488` | Add a pipeline diagram (one line: `walk → gitmeta → metrics(→health, owners, testmap, deps, clones) → layout(→architecture) → history/crypto → emit`, plus `report` as a text twin) with a link to `CLAUDE.md:99`. | The section states the data flow without reading `CLAUDE.md`; a test asserts the arrow chain appears. |
| **I50** | `README.md:956` | Either source the `interactive-courses` draw-call figure of **9** or drop the cell — `bench/results.md:12-13` publishes no draw-call number for that repo. | Every number in the Scale table has a `bench/results.md` row to point at. |

### Docs — CLAUDE.md, backlogs, bench, CI

| # | Site | Change | Acceptance |
|---|---|---|---|
| **I51** | `CLAUDE.md:207-397` | Split the 189-line flat bullet list into `### ` subsections: *Geometry & LOD*, *The legend & the guide*, *The emit contract*, *The viewer self-test*, *Analyzer thresholds*, *Repo hygiene*. | Six `###` headings exist; the longest `##` section is under 60 lines. |
| **I52** | `CLAUDE.md:30-35` / `README.md:30-34`; `CLAUDE.md:71-89` / `README.md:1237-1256` | Delete one copy of each duplicated block and leave a pointer (`see README.md §…`). | The two files share at most one sentence on the cache-dir rule and at most the 4 numbers on the self-test rule. |
| **I53** | `CLAUDE.md:50` | Correct the verify_city.mjs exit-condition claim: a console error **inside a state window** reds that state; one outside any window only reaches `summary.consoleErrors` and does not fail the run (`verify_city.mjs:617-618`). | The sentence matches `report.ok`'s four terms exactly. |
| **I54** | `CLAUDE.md:48-56` | Document `tools/verify_city.mjs`'s seven flags: `--city`, `--out`, `--port`, `--budget`, `--only`, `--state-budget` (`:545`), `--skip-selftest` (`:596`). | All seven appear in either `CLAUDE.md` or `README.md`; `grep -o "arg('[a-z-]*'" tools/verify_city.mjs` yields no undocumented name. |
| **I55** | `tools/verify_city.mjs:49` | Delete the hardcoded `/Users/pvrun/.nvm/versions/node/v24.21.0/...` playwright path (or move it to a comment). | `grep -c "/Users/" tools/verify_city.mjs` → `0`; the harness still resolves playwright via `ZION_PLAYWRIGHT` or a bare `playwright`. |
| **I56** | `docs/FEATURE_IMPROVEMENTS.md:3` | Update or retire the `152 tests, ~37 s` baseline, and add a header line naming `docs/FEATURES.md` as the successor (as `FEATURES.md:1` already claims). | The baseline line's test count equals the collected count, or the line is removed. |
| **I57** | `docs/FEATURE_IMPROVEMENTS.md:184`, `:280`, `:1408` | Flip Z-012, Z-024, Z-159 to `done (superseded by Z-325/Z-324/Z-326 in docs/FEATURES.md)`, matching gen 2's own `Supersedes:` lines. | The two backlogs report the same status for all three ids. |
| **I58** | `docs/FEATURE_IMPROVEMENTS.md:1448`, `:1464` | Downgrade Z-164 and Z-166 from `done (wave 5)` to `partial`: `?hold=` is missing from the README table, and "Assumptions and limits" still has only its original 4 items. | Both statuses read `partial` and each names the specific missing piece. |
| **I59** | `docs/FEATURE_IMPROVEMENTS.md:1722`, `:1757`, `:69`, `:1944` | Reconcile the three legend-row counts (49 / 52 / 49) and the index-column count to the real 53 and 34. | `len(emit.LEGEND_SPEC) == 53` and `len(emit.INDEX_COLUMNS) == 34` are the numbers the document states in all four places. |
| **I60** | `docs/VISUALIZATION_ROADMAP.md:179` | Mark J2 (2D minimap) **Shipped**, with `viewer/js/minimap.js` (758 lines) as evidence. | The J2 row carries a status; the file's shipped/open tally matches §4.1 of this report. |
| **I61** | `docs/FEATURES.md:1940-2074` and the 187 lines > 400 chars | Split `docs/FEATURES.md` (2 074 lines, 23.5 words/line) — move the 135-row §7 table into `docs/FEATURES-declined.md` and break T7 into its own file. | No file in `docs/` has a table over 60 rows or a line over 400 characters. |
| **I62** | `bench/results.md:71` | Reconcile the published `Draw calls ≤ 60` with the enforced `payload.drawCalls <= 90` at `viewer/js/main.js:7883`. | One number appears in both places; `tests/test_bench_gate.py` (I36) enforces it. |
| **I63** | `.github/workflows/pages-vllm.yml:37-38` | Add a `test` job before `build`: `python3 -m unittest discover -s tests -p 'test_*.py'` on a `["3.9","3.12"]` matrix, plus a `python3 zion.py selftest --check` step. | A red test blocks the Pages deploy: `gh workflow run` on a branch with a failing test leaves the `deploy` job skipped. |
| **I64** | `.github/workflows/pages-vllm.yml:24,27,33,40,52` | SHA-pin all five actions. | A test asserts no `uses:` in any workflow matches `@v[0-9]` — today all five do. |
| **I65** | `.github/workflows/pages-vllm.yml:3-8` | Add `pull_request:` to the triggers and a `ref:` to the vLLM checkout so the weekly rebuild is diffable. | A PR that changes `viewer/` runs the workflow; the vLLM ref is a variable, not an implicit `main`. |
| **I66** | `.github/workflows/pages-vllm.yml:37-38` | State in a workflow comment, and in `README.md:8-10`, that the published Pages city is a **plaintext** index of vLLM's paths, authors and docstrings. | The string `plaintext` (or `unencrypted`) appears in both files next to the demo link. |
| **I67** | repo root | Add `pyproject.toml` (`name = "zion"`, `requires-python = ">=3.9"`, `[project.scripts] zion = "zion:main"`) and `vendor/__init__.py`. | `pip install -e .` succeeds; `cd /tmp && python3 -c "import analyzer.crypto"` no longer raises `ModuleNotFoundError`. |
| **I68** | `zion.py:31` | Make `analyzer/crypto.py:61`'s `from vendor.aes_gcm import …` work without `zion.py:26` by adding `vendor/__init__.py` (same as I67) — kept separate because it is a one-file fix that unblocks I32. | I32's subprocess test passes. |

**Count: 68 ideas (I1–I68), all with a `file:line`, a one-line change and a command- or test-checkable acceptance criterion.** I1–I40 are code (CLI + tests), I41–I68 are docs / CI / packaging.

---

## Appendix — what I did *not* verify

- `tools/verify_city.mjs` was read statically. I was briefed node was unavailable; a peer session subsequently established that node v24.21.0 is present and the harness runs green (15 states, 0 red, self-test 153/153, exit 0). Every claim I make about the harness is from reading `verify_city.mjs:1-628`, cross-checked against that run.
- `viewer/js/*` was checked only by text search (module inventory, `draw-calls` literal, `hold` param, colour-blind, Conway). I did not execute or lint it.
- `docs/FEATURES.md` item statuses: I read the T7 track in full and spot-checked the §1 table; I did not verify all 133 items' `Status` lines against the tree.
- I did not run the suite under `python3 -m unittest discover` to confirm the 458-vs-461 discrepancy's cause first-hand; a peer session confirmed `unittest discover -p 'test_cli.py'` → 14 tests OK, and the 3-node difference is accounted for by pytest collecting `tests/fixtures/tiny-repo/beta/tests/test_pipeline.py`.
- `bench/tmp/repo-50000` (316 MB) was created by my `zion.py bench` probe and has been removed; `git status` is clean apart from `.improve/`.
