# IMP-004 — An unrecognised `--fail-on` condition is refused with exit 2

Uncommitted. Nothing pushed. No other backlog item touched.

## 1. The defect, reproduced before anything was changed

```
$ python3 zion.py report . --fail-on nonsense      # exit 0, stderr EMPTY
...
## Gate

- ✅ every condition passed
- ⚠️ not evaluated: nonsense: unknown condition
```

Two lies in four lines. `every condition passed` is printed **alongside** the
admission that nothing was evaluated, because `analyzer/report.py:794` (was
`:737`) pushes an unrecognised name onto `skipped` and `zion.py` (was `:367`)
returns 0 for an empty `failures`. A typo in a pipeline turned a gate off and
left one `- ⚠️` line in a CI log as the only signal.

## 2. Where the validation lives, and why not the parser

**The vocabulary lives in `analyzer/report.py`; the call site is `zion.py::cmd_report`.**

Two separate decisions, so both are named.

**Why `report.py` and not the parser.** `report.py` already owns the three
tables that decide what a condition *is* — `TOTAL_KEYS` (`:70-90`; the 26 keys the
recon cites as `:67-87` at HEAD), `SIGNAL_ALIASES` (`:98-106`, 25 keys) and the
`budgets`/`budget` pair handled at `evaluate_gates`' first arm.
`accepted_conditions()` derives the set from those tables and writes no name
of its own. A list typed into `build_parser()` would be the **fourth** copy of
this vocabulary, and it would be wrong the day a signal is added — which is
exactly the failure already recorded: `--help` names 13, `TOTAL_KEYS` holds 26,
and the two disagree by 13 today. IMP-010 (derive the help text from the tables)
and IMP-116 (a table-driven test per key) both want this same derived set; one
function serves all three, and a second copy serves none.

**Why `cmd_report` and not an argparse `type=` hook.** IMP-003 chose argparse
because a port is a scalar with no vocabulary to share, and its message shape is
fine there. `--fail-on` is a comma-separated *list*, so a `type=` callable would
have to receive and re-split the whole string, and argparse would report
`error: argument --fail-on: …` — about the flag, not about the offending
condition, which AC1 names exactly. `cmd_report` already owns the other two
exit-2 rejections with that shape (`error: --compare: …` at `:366`,
`error: --baseline: …` at `:371`), so the new one matches its own subcommand's
convention rather than importing a second one. Both placements fire before
`evaluate_gates` runs; IMP-003's note anticipated exactly that ("an unknown name
is rejected before `evaluate_gates` runs"). This one also fires before
`prepare_analysis`, so a typo costs no analysis at all.

`evaluate_gates` keeps its three `unknown …` skip branches. They are now
unreachable from the CLI but still reachable for a library caller, so the
function stays total; `tests/test_cli.py` pins the two definitions to each other
so the unreachable branches cannot become wrong quietly.

## 3. The real accepted set: 79 names, not 13, and not 24

**The brief's "24" is stale.** Measured, not quoted:

```
TOTAL_KEYS      26 keys
SIGNAL_ALIASES  25 keys
```

| Family | Count | Source |
|---|---|---|
| bare signal | 26 | `TOTAL_KEYS` |
| `<signal>-up` | 26 | one per `TOTAL_KEYS` key |
| `new-<signal>` | 25 | one per `SIGNAL_ALIASES` key |
| budgets | 2 | `budgets`, `budget` |
| **total distinct accepted names** | **79** | |

`.improve/FEATURES.md` IMP-010's own note already corrected this to 26 keys; the
recon line "accepts 24" (`recon-cli-docs.md:124`, `REPO_PROFILE.md:207`) is wrong
by two and its own enumeration lists 26.

Verified against `evaluate_gates` itself, not just against the tables: every one
of the 79 is dispatched (no `unknown condition` / `unknown total` / `unknown
signal` skip), and no name outside the 79 is.

**Documented today — 13, in `zion.py:779-781`, unchanged by this item:**

`cycles, violations, hotspots, untested, drift, defects, rising-hotspots, hubs,
clones, hidden-coupling, debt, zone-of-pain, budgets`

**The gap is 15 accepted names the help never mentions** — 14 keys in
`TOTAL_KEYS` (`bugprone`, `codes`, `defect`, `hub`, `clone`, `hiddencoupling`,
`knowledge`, `orphans`, `oversized`, `pain`, `rising`, `rising-hotspot`,
`undeclared`, `undeclared-dep`) plus the singular `budget`. Had validation been
written against the documented 13, it would have refused **14** conditions the
gate has always run — a far worse regression than the bug. The new error message
lists all 79, so the help's 13 are a floor, not a ceiling, from a user's point of
view.

Left to IMP-010 as instructed: the help text still names 13, and this item did
not touch `zion.py:779-781`.

## 4. Before and after, exact

Same command, same tree:

| | exit | stderr | stdout | `-o FILE` |
|---|---|---|---|---|
| before | **0** | *(empty)* | full report + `## Gate` + `- ✅ every condition passed` + `- ⚠️ not evaluated: nonsense: unknown condition` | written |
| after | **2** | `error: unknown --fail-on condition: nonsense` then `error: accepted --fail-on conditions:` then the 79 names over 15 wrapped lines | **0 bytes** | **not created** |

Verbatim after-state stderr (first two lines and the last):

```
error: unknown --fail-on condition: nonsense
error: accepted --fail-on conditions:
budget, budgets, bugprone, bugprone-up, clone, clone-up, clones,
...
untested, untested-up, violations, violations-up, zone-of-pain,
zone-of-pain-up
```

Exit **2**, matching IMP-003's table (`zion.py:341/346/473/630` and argparse all
already refuse an impossible request with 2). Exit **1** still means only that a
gate fired. Every rejected offender gets its own line, so a list with two typos
names both.

Two behaviour changes, both previously-accepted-with-silence, both documented:

1. `--fail-on nonsense` (and any unknown name) → **2**.
2. `--fail-on ""` / `"   "` / `","` → **2**, `error: --fail-on: no condition
   given, so the gate would pass without checking anything`. This is the same
   defect class: a gate asked for and given nothing exits 0. Detecting it needs
   `--fail-on`'s default changed from `""` to `None` (`zion.py:778`), because
   `""` is the only value that means both "not given" and "given, empty".

`--fail-on` absent → `None` → no gate, unchanged, exit 0.
`--fail-on "cycles,"` → still one condition, unchanged. An empty *token* inside a
list stays tolerated, because `"$GATES"` expanding to a trailing comma is how a
shell builds a list, and the gate does run.

## 5. Files changed

| File | Lines | Change |
|---|---|---|
| `analyzer/report.py` | `:30-33` | module docstring: an unrecognised name is not a condition and the gate is never run with one |
| `analyzer/report.py` | **`:701-717`** | `accepted_conditions()` — the whole set, derived from `TOTAL_KEYS` / `SIGNAL_ALIASES` / the budget spellings |
| `analyzer/report.py` | **`:719-729`** | `unknown_conditions()` — the offenders, in order, stripping and lowercasing exactly as `evaluate_gates` does |
| `analyzer/report.py` | **`:731-753`** | `format_conditions()` — sorted, wrapped at 72, each wrapped line keeping its trailing comma |
| `zion.py` | **`:330-358`** | `cmd_report` refuses an empty `--fail-on` and then any unknown condition, both before `prepare_analysis`; `:341-347` the widened function-local import |
| `zion.py` | `:375` | `conditions` is computed once, up front (was computed at `:349` after the analysis) |
| `zion.py` | `:778` | `--fail-on` `default=""` → `default=None` |
| `zion.py` | `:779-781` | help text — **untouched** (IMP-010's) |
| `tests/test_cli.py` | **`:493-629`** | new `FailOnUnknownConditionTests`, 6 tests, `TempRepoCase`, `make_repo` fixture, `run_zion` for every end-to-end assertion |
| `README.md` | `:535-538` | one line in the gate paragraph: an unrecognised condition is not a pass, it exits 2 |
| `README.md` | `:1263`, `:1581` | suite size 541 → 547 (gated by `test_docs.py::DocumentedNumbersTests`) |
| `CLAUDE.md` | `:37-43` | one paragraph: where the set lives, that an empty `--fail-on` exits 2, and that validating against a typed list would refuse names the gate supports |
| `CLAUDE.md` | `:44` | suite size 541 → 547 |

Untouched: `vendor/`, `out/`, `.improve/artifacts/` (read only), `viewer/`, every
`emit`/`metrics` path, so the height invariant (logical source lines, never bytes)
is not in scope and not touched. No reformatting: the diff is 238 insertions and
8 deletions across five files, all behavioural.

## 6. The tests, and how the supported set is kept from narrowing

`tests/test_cli.py::FailOnUnknownConditionTests` — 6 tests, ~21 s, all through
the real CLI on a `make_repo` fixture:

1. **`test_an_unknown_condition_is_refused_by_name_and_lists_what_is_accepted`**
   (`:510`) — exit 2, the offending value named, no traceback, **no report on
   stdout and no `-o` file created** (so the refusal provably precedes the
   render), and the printed list must contain undocumented names (`bugprone`,
   `undeclared-dep`) as well as documented ones, must not contain `nonsense`, and
   must parse back to exactly `accepted_conditions()` — which is why
   `format_conditions` keeps a comma at every wrapped break: without it the list
   renders fine and silently loses 14 names to a parser.
2. **`test_every_refused_condition_is_named_not_just_the_first`** (`:542`) —
   `"cycles,nonsense,worse"` names both offenders and does not accuse `cycles`.
3. **`test_a_condition_that_differs_only_in_case_is_the_same_condition`** (`:550`)
   — `CYCLES`, `Zone-Of-Pain`, `New-Cycle`, `HotSpots-Up`, `BUDGETS`, `" Defects "`
   are not offenders in-process and exit 0 or 1 through the CLI. Case folding is
   pinned because it is the one thing that could make a *valid* value invalid.
4. **`test_an_empty_condition_list_is_refused_but_an_empty_token_is_not`**
   (`:560`) — `""`, `"   "`, `","` all exit 2 naming `--fail-on` and listing the
   accepted names with no report printed; `"cycles,"` still gates and still
   echoes `gate.conditions == ["cycles"]`.
5. **`test_a_known_condition_still_gates_and_still_exits_one`** (`:579`) — a
   clean gate exits 0/1 with a `## Gate` section; adding a `# TODO` makes `debt`
   fire and asserts **exit 1 with `gate failed: debt`**, because 2 there would
   mean "unusable condition" for a condition that worked exactly as asked.
6. **`test_every_accepted_condition_is_still_accepted`** (`:592`) — the
   narrowing guard, three layers:
   - `derived ⊆ accepted` where `derived` is rebuilt from `TOTAL_KEYS`,
     `SIGNAL_ALIASES` and the budget spellings. A table's own name can never stop
     being accepted. This trips in 0.15 s, before any subprocess.
   - for every name in `accepted_conditions()`, `evaluate_gates` must not skip it
     as unknown — pinning the advertised set to the function that runs conditions.
   - **one subprocess per name, all 79**, asserting the exit code is 0 or 1 and
     never 2. This is the layer the brief asked for: it cannot narrow silently.

### Load-bearing, measured

| Mutation | Result |
|---|---|
| remove the `unknown_conditions` guard from `cmd_report` (i.e. the original bug) | `FAILED (failures=2)` — tests 1 and 2, exit 0, `- ⚠️ not evaluated: nonsense` |
| narrow `accepted_conditions()` to the 13 documented names | `FAILED` in 0.147 s, naming the 66 names that would be refused — the exact regression the brief warned about |
| keep `accepted_conditions()` whole but make `unknown_conditions()` reject `undeclared`, `new-orphans`, `pain-up` | `FAILED` with 3 subTest failures, each `exit 2`, found **only** by the CLI sweep layer |
| drop the trailing commas from `format_conditions`' wrapped lines | `FAILED` — the printed list no longer parses back to the 79 |

The third row is why layer three is not redundant with the other two: the drift
there is invisible to the table check and to `evaluate_gates`, and only a
per-condition process run sees it.

## 7. All 79 still accepted — measured twice

- **In-process**: every one of the 79 dispatches through `evaluate_gates` with no
  `unknown …` skip.
- **Through the CLI, one process each, against this repository** (not the
  fixture): **79 conditions, 64 exit 0, 15 exit 1, 0 exit 2.** The 15 firings are
  real signal on this repo — `cycles` among them, which
  `REPO_PROFILE.md` §8.7 already records as red before anyone changes anything.
- **Through the CLI, one process each, against a fixture**, inside
  `test_every_accepted_condition_is_still_accepted`: 79 runs, no 2.

## 8. Gates

| Gate | Result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_cli.py' -q` ×3 | `Ran 24 tests … OK` (29.7 s / 29.1 s / 32.5 s), then `OK` ×3 after the `format_conditions` change (32.3 / 32.1 / 31.4 s) |
| `python3 -m unittest discover -s tests -p 'test_*.py'` | **`Ran 547 tests … OK`** in 151 s — baseline 541 green, +6, nothing red |
| `python3 zion.py selftest --check` | exit 0; 157 distinct / 200 call sites / 153 plain / 161 encrypted, all documentation rows `ok` |
| `python3 zion.py report --help` | unchanged; `--fail-on` still names 13 (see §3) |
| `python3 zion.py build . -o .improve/artifacts/verify-imp004` | exit 0, 148 buildings in 21 districts, 9.6 MB, 7.05 s |
| `git status --porcelain` after the build | only the 5 edited files — the analyzed repo was not written to |

## 9. Uncertain / flagged

1. **Rejecting `--fail-on ""` is a judgement call, and it is the one behaviour
   change not literally named in AC1.** An empty gate cannot fire, so it exits 0
   today — the same silent pass as an unknown name. I rejected it because the
   brief lists "an empty value" among the cases to cover and the defect is
   specifically "a gate given something it does not recognise passes". The cost is
   the `default=""` → `default=None` change at `zion.py:778`. If the reviewer
   prefers, dropping the first guard and reverting the default is a two-line
   reversal; nothing else depends on it. No in-repo caller and no test passed
   `--fail-on ""`.
2. **`--fail-on "cycles,,debt"` is still accepted** (the empty token is ignored,
   as today). I did not make a stray comma an error: the list still gates, and
   refusing it would break the shell-variable idiom for no safety gain.
3. **`-up` is checked before the bare name**, so `hotspots-up` resolves through
   `TOTAL_KEYS` and not through any literal. `zone-of-pain-up`,
   `undeclared-dep-up`, `rising-hotspot-up` and the other multi-word keys all
   work; `new-zone-of-pain` does **not**, because `zone-of-pain` is not a
   `SIGNAL_ALIASES` key. That is pre-existing and correct — `evaluate_gates` has
   always reported `new-zone-of-pain` as an unknown signal, and
   `docs/FEATURES.md` Z-321 already tracks it. My change turns that skip into an
   exit 2 for the CLI, which is the intended consequence, but it is a **new
   refusal** for a spelling that previously exited 0 (with a skip line). Listed
   here because it is the one accepted-set edge a user could notice. Fixing the
   vocabulary itself is Z-321's, not this item's.
4. **`evaluate_gates`'s three `unknown …` branches are now dead from the CLI.**
   Kept for library callers; `tests/test_cli.py:592` fails if they ever stop
   agreeing with `accepted_conditions()`. A future cleanup could delete them
   behind that test.
5. The error message prints **79 names**, which is long. It is also the honest
   answer: printing only the 13 documented would be the same under-reporting that
   caused this item. If 79 proves too long in practice, grouping it (bare /
   `-up` / `new-` / budgets) is a presentation change with no behavioural effect.
6. **Height invariant**: no file on the `emit`/`metrics`/`parse` path was read for
   anything but context, and none was edited, so logical-lines-not-bytes cannot
   have moved. No viewer file touched, so no browser verification was needed;
   `selftest --check` and the full suite are green.
7. `.improve/FEATURES.md` status left at `TODO` as instructed, and nothing in
   `.improve/` other than this report was written.
