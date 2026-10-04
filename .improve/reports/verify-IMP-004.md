# verify-IMP-004 — an unrecognised `--fail-on` condition is refused with exit 2

Independent verification. Diff base `3a5d1c8`. Verifier did not write the change.

**Verdict: PASS with three disclosures.** The defect is fixed, the accepted set is
correctly derived rather than typed, all 79 accepted conditions were run
individually and none regressed, and five mutations were each caught by a test.
The residual findings are documentation gaps and one undisclosed newly-rejected
roadmap spelling, not defects in the implementation.

---

## 1. Criteria audit against the original spec

Spec: `git show 3a5d1c8:.improve/FEATURES.md` → `### IMP-004`.

### AC1 — `--fail-on nonsense` exits 2 with `error: unknown --fail-on condition: nonsense` and prints the accepted names

**MET.** `zion.py:353-358` (refusal), `analyzer/report.py:719-728` (the offender
list), `analyzer/report.py:731-752` (the accepted list).

Measured:

```
$ python3 zion.py report . --fail-on nonsense
exit=2   stdout=0 bytes   stderr=1045 bytes
error: unknown --fail-on condition: nonsense
error: accepted --fail-on conditions:
budget, budgets, bugprone, bugprone-up, clone, clone-up, clones,
clones-up, codes, codes-up, cycles, cycles-up, debt, debt-up, defect,
…  (79 names over 15 wrapped lines, last: zone-of-pain-up)
```

No traceback. Both `print` calls use `file=sys.stderr`, so stdout is exactly
0 bytes. Every wrapped line keeps its trailing comma (`report.py:741`), so the
block parses back to the full set — verified by splitting it on `,` and `\n`.

### AC2 — a new `tests/test_cli.py::FailOnUnknownConditionTests` asserting every accepted condition still exits 0 or 1 and never 2, and that each of `TOTAL_KEYS`, `SIGNAL_ALIASES`, `-up` and `new-` is accepted

**MET.** `tests/test_cli.py:493-629`, six tests. Three layers:

| Layer | Lines | What it pins |
|---|---|---|
| derived ⊆ accepted | `:608-613` | every `TOTAL_KEYS` / `SIGNAL_ALIASES` / budget name is accepted |
| tables ↔ `evaluate_gates` | `:619-622` | nothing the tables call a condition is skipped as unknown |
| one process per name | `:626-629` | the CLI's own path, 79 subprocesses, exit ∈ {0,1} |

Independently reproduced outside the test — see §3.

### AC3 — README.md and CLAUDE.md each gain one line stating an unknown condition now exits 2

**MET.** `README.md:536-538` (in the gate paragraph) and `CLAUDE.md:37-44`.

### The spec's "24 conditions" figure

IMP-004's own text states no count. The count lives in two other places and
**both are wrong**:

| Location | Says | Actually |
|---|---|---|
| `.improve/FEATURES.md` IMP-010 intent (line 719) | "the 24 conditions `evaluate_gates` accepts" | **79** |
| `.improve/REPO_PROFILE.md:207` (§9 finding table) | "Accepts 24 `--fail-on` conditions; `--help` documents 13" | **79 accepted, 13 documented** |

IMP-010's own *Notes* line already says "26 keys" for `TOTAL_KEYS`, and its own
Intent sentence says "names 13 of the 24", which is internally inconsistent with
the 13 it enumerates. **The spec text needs amending** — not the implementation.
`REPO_PROFILE.md:207` is the more urgent edit, because the rulebook says "If a
rule here conflicts with a backlog item's acceptance criteria, the rule wins and
the item is wrong": as written it invites the next implementer to validate
against 13 or 24 names, which is precisely the regression the implementer avoided.

Also stale, but not about `--fail-on`: `docs/FEATURE_IMPROVEMENTS.md:85` says
`stats` "prints 4 of 24 flags" — that is the `stats` flag count, a different
number, out of scope.

### Where the vocabulary lives, and whether that placement is right

**Confirmed and judged correct.** The set is derived at
`analyzer/report.py:712-715` from `TOTAL_KEYS` (26 keys), `SIGNAL_ALIASES`
(25 keys) and the two budget spellings; the call is at `zion.py:346-358`.

The reasoning in `impl-IMP-004.md` §2 holds. `TOTAL_KEYS`, `SIGNAL_ALIASES` and
`evaluate_gates`'s budget arm are the three tables that decide what a condition
*is*; a fourth copy typed into `build_parser()` would drift, and drift is the
bug. Putting the call in `cmd_report` rather than an argparse `type=` hook is also
right: `--fail-on` is a comma-separated list, and argparse would report
`error: argument --fail-on: …` about the flag instead of about the offending
condition, which AC1 names exactly. `cmd_report` already owns two sibling exit-2
refusals with that message shape (`zion.py:367`, `zion.py:372`).

One caveat, not a defect: the two budget spellings are a **literal** duplicated
between `report.py:715` and `evaluate_gates`' first arm (`report.py:762`). That is
a fifth copy of two names rather than of the 79-name vocabulary, and
`tests/test_cli.py:619-622` pins the two together, so the drift is caught. Worth
folding into IMP-007.

---

## 2. Before and after, measured at the base commit

A detached worktree at `3a5d1c8` and the working tree, same fixture repository,
same command:

| | exit | stdout | stderr | `-o FILE` |
|---|---|---|---|---|
| **before** (`3a5d1c8`) `--fail-on nonsense` | **0** | 0 bytes | **0 bytes** | **written, 5666 bytes** |
| **after** (working tree) `--fail-on nonsense` | **2** | 0 bytes | 1045 bytes | **not created** |
| **before** `--fail-on ""` | **0** | 0 bytes | **0 bytes** | written |
| **after** `--fail-on ""` | **2** | 0 bytes | 1087 bytes | not created |

The base build wrote this into the file it published:

```
## Gate

- ✅ every condition passed
- ⚠️ not evaluated: nonsense: unknown condition
```

Two lies on adjacent lines. Confirmed as claimed.

---

## 3. The 79 — enumerated, counted, and every one run in its own process

### 3a. Independent enumeration

Rebuilt from `analyzer/report.py` without using `accepted_conditions()`:

```
TOTAL_KEYS      26 keys
SIGNAL_ALIASES  25 keys
bare            26
<signal>-up     26
new-<signal>    25
budget spellings  2   (budgets, budget)
-------------------
distinct total  79      ← matches accepted_conditions() exactly
```

**The backlog's 24 is wrong. 79 is right.**

### 3b. Exhaustive cross-check against `evaluate_gates`

277 candidates — every `TOTAL_KEYS` key, every `SIGNAL_ALIASES` key and every
key the renderer prints as a total, each in bare / `-up` / `new-` / uppercase /
space-padded form — were run through `evaluate_gates` and compared against the
derived set:

```
candidates checked: 277
MISMATCHES (accepted but unknown, or not accepted but runnable): 0
runnable-but-refused: []
```

The derived set is exactly the gate's vocabulary over that whole space. No name
is refused that the gate could have run.

### 3c. Every one of the 79 run through the CLI, one process each, against this repository

```
COUNT 79
SUMMARY Counter({0: 64, 1: 15})
ANY_UNKNOWN_ERR False
EXIT1 ['bugprone','cycles','debt','defect','defects','hidden-coupling',
       'hiddencoupling','hotspots','hub','hubs','oversized','pain',
       'untested','violations','zone-of-pain']
```

- **79 conditions ran. 64 exited 0, 15 exited 1, 0 exited 2.**
- No run produced `error: unknown --fail-on condition`.
- No run produced an empty stdout.
- The 15 exit-1 names are real signal on this repository, not artefacts of the
  change. `cycles` is the one `REPO_PROFILE.md` §8.7 already records as red; the
  others (`bugprone`, `defects`, `hotspots`, `oversized`, `violations`,
  `zone-of-pain`, `untested`, …) are this repo's own health signals, and the
  three edited files were already over `OVERSIZED_MIN_LOC = 400`
  (`analyzer/health.py:75`) at base (`analyzer/report.py` 977 → 1034,
  `tests/test_cli.py` 670 → 810).
- `orphans` exits 0: the three new functions are not flagged as dead code.
- `gate_unknown=True` in the raw sweep output is the *legitimate* `not evaluated`
  skip for `-up` / `new-` (needs a baseline) and `budgets` (no rules file) — not
  an unknown-signal skip. The test's own stricter `"unknown" in s` check
  (`tests/test_cli.py:622`) is the one that matters and it is green.

**This is the check that matters and it passes.** No working condition was
rejected.

---

## 4. Conditions that should exist but now do not — the regression hunt

Every token documented with `--fail-on` anywhere in the repository (all `.md`
outside `.improve/` and `.git/`) was extracted mechanically and tested against the
accepted set:

| Token | Where | Status |
|---|---|---|
| `bugprone` | `docs/VISUALIZATION_ROADMAP.md:60` | accepted |
| `new-bugprone` | `docs/VISUALIZATION_ROADMAP.md:60` | accepted |
| `debt-up` | `docs/VISUALIZATION_ROADMAP.md:61` | accepted |
| `zone-of-pain` | `docs/VISUALIZATION_ROADMAP.md:62` | accepted |
| `codes`, `codes-up`, `new-codes` | `docs/VISUALIZATION_ROADMAP.md:63` | accepted |
| `undeclared-dep` | `docs/VISUALIZATION_ROADMAP.md:64` | accepted |
| `new-cycle`, `new-violation` | `README.md:55` | accepted |
| **`impact-up`** | `docs/VISUALIZATION_ROADMAP.md:118`, `docs/FEATURE_IMPROVEMENTS.md:678` | **now exit 2** |
| **`new-zone-of-pain`** | `docs/FEATURES.md:1512` (Z-321) | **now exit 2** |

Prose lists in `README.md:532-536` and `README.md:622` (`cycles`,
`violations-up`, `new-hotspot`, `bugprone`, `codes`, `zone-of-pain`,
`undeclared-dep`, `debt-up`, `codes-up`, `new-bugprone`, `new-codes`, `defects`,
`rising-hotspots`, `hubs`, `clones`, `hidden-coupling`, `debt`, `budgets`) are
all accepted.

### The complete list of newly-rejected-but-previously-silent inputs

1. **`new-zone-of-pain`** — roadmap Z-321 (`docs/FEATURES.md:1511-1512`).
   Confirmed: `report . --fail-on new-zone-of-pain` now exits 2. The
   implementer disclosed this (`impl-IMP-004.md` §9.3). Measured: README does
   **not** actually tell anyone to use it — README's `new-` spellings are
   `new-hotspot`, `new-cycle`, `new-violation`, `new-bugprone`, `new-codes`,
   all accepted. Z-321's "the README tells me to use it" is a quoted complaint,
   not a current instruction.
2. **The five siblings of the same defect**: `new-debt`, `new-pain`,
   `new-rising-hotspots`, `new-undeclared`, `new-undeclared-dep` are
   `TOTAL_KEYS` keys with no `SIGNAL_ALIASES` entry, so `new-` on them has
   always been "unknown signal". Previously exit 0, now exit 2. Not disclosed in
   the implementer's report by name, though it is the same Z-321 class.
3. **`impact-up`** — a *planned* gate for the unimplemented `delta.reach` /
   blast-radius signal (`docs/VISUALIZATION_ROADMAP.md:118`,
   `docs/FEATURE_IMPROVEMENTS.md:678`). Previously exit 0 with
   `not evaluated: impact-up: unknown total`; now exit 2. **Not disclosed in
   `impl-IMP-004.md` at all** (`grep -c impact` on that file returns 0). This is
   the one disclosure gap.
4. **`--fail-on ""` / `"   "` / `","`** — §5.
5. Every genuinely unknown name — which is the point of the item.

### Should the set be widened, or the docs corrected?

**Neither, for these two.** `new-zone-of-pain` and `impact-up` name gates that do
not exist. Widening the accepted set to include a name `evaluate_gates` cannot run
would re-create IMP-004 exactly: a gate that cannot evaluate what it was asked to
check, passing anyway. The right fix is Z-321 (add the `zone-of-pain` alias to
`SIGNAL_ALIASES`) and the I-series item (add `impact`), after which the derived
set picks them up automatically — which is the whole argument for deriving it.

What *is* owed, and is not yet done: the two roadmap spellings should be recorded
as now-refusing so nobody reads `exit 2` as a regression. `new-zone-of-pain` is in
`impl-IMP-004.md` §9.3; **`impact-up` is nowhere**. One line in
`docs/FEATURES.md` Z-321 or the roadmap row would close it.

**No shipped, user-facing instruction now exits 2.** That is the finding that
matters, and it holds.

---

## 5. The empty-string rejection

**Judgement: correct and defensible. Keep it.**

`zion.py:347-352`, with `zion.py:778`'s `default=""` → `default=None`.

The case for:

- An empty gate cannot fire. `--fail-on ""` before this change was exit 0, empty
  stderr, and a report whose `## Gate` section said nothing at all — the *same*
  silent pass, one step further from the flag's name than the unknown name is.
  Rejecting only the unknown spelling while letting the empty one through would
  leave the defect half-fixed.
- The distinction is real and cheap. `--fail-on` absent is `None` → no gate →
  exit 0, unchanged. `--fail-on ""` is somebody who typed the flag and got
  nothing. Those are different requests and the code now says so.
- The tolerance boundary is drawn in the right place: `--fail-on "cycles,"` and
  `--fail-on "cycles,,debt"` still gate (`zion.py:347` drops empty tokens), so the
  shell idiom of appending to a list is not broken. Only "flag given, every token
  blank" is refused.

The cost, measured:

```
$ unset COND; python3 zion.py report . --fail-on "$COND"
exit=2
error: --fail-on: no condition given, so the gate would pass without checking anything
```

That is a real break for a script that made the gate optional. But the script it
breaks was *silently not gating*, which is the bug the item exists to kill, and
the fix is one shell line (`[ -n "$COND" ] && zion report --fail-on "$COND"`) —
verified to work.

Two reservations, neither of which I think should block:

1. **README does not carry the migration note for this half.** AC3 asked for one
   line per document about the *unknown-condition* exit, which both documents
   have. The empty-value change is a second, different behaviour change and only
   `CLAUDE.md:40-41` mentions it. A CI user reads README.
2. It is outside AC1 as literally written. The implementer flagged it and named
   the two-line reversal rather than burying it (`impl-IMP-004.md` §9.1), and the
   reversal is exactly two lines — verified by mutation in §7.

---

## 6. Ordering, side effects, and the exit code

### 6a. The refusal precedes any work

`zion.py:346-358` sits above `prepare_analysis` at `zion.py:359`. Measured:

| Command | Wall clock |
|---|---|
| `report . --fail-on nonsense` | **0.12 s** |
| `report . --fail-on ""` | **0.12 s** |
| `report . --fail-on cycles` | 5.83 s |
| `report .` (no gate) | 5.63 s |

A bad condition costs 0.12 s instead of 5.8 s: 49× cheaper, and the cost is
interpreter startup, not analysis.

### 6b. Nothing is written

- No `-o` file: `report . --fail-on nonsense -o /tmp/fo_test.md` → exit 2 and
  `out file exists? NO`. Asserted by `tests/test_cli.py:522`.
- Nothing rendered: stdout is 0 bytes; `tests/test_cli.py:520-521` asserts
  neither `# Architect's report` nor `## Gate` appears.
- `git status --porcelain` after `python3 zion.py build . -o
  .improve/artifacts/verify-imp004` is byte-identical to before it: the analyzed
  repository was not written to. (`.improve/artifacts/` is excluded by
  `.git/info/exclude:49`, so a city there cannot dirty the tree.)

### 6c. Exit 2 is consistent and collides with nothing

Every `return` in `zion.py`, classified:

| Line | Meaning | Code |
|---|---|---|
| 181, 234, 322, 393, 481, 496, 674 | success | 0 |
| 283 | `--encrypt` with no passphrase (refused) | 2 |
| 289 | `build --compare` unusable | 2 |
| **352** | **`--fail-on` given with no condition** | **2** |
| **358** | **`--fail-on` names an unknown condition** | **2** |
| 367 | `report --compare` unusable | 2 |
| 372 | `--baseline` is not a Zion summary | 2 |
| 412 | `serve` passphrase refused | 2 |
| 417 | `--no-rebuild` with no city | 2 |
| 438 | the build `serve` needed failed | 2 (propagated) |
| 462 | the build wrote no `city.json` | 2 |
| 466 | port below 1024 without root | 2 |
| 473 | port already bound | 2 |
| 498 | `bench` sub-action not implemented | 2 |
| **392** | **a gate fired** | **1** |
| 699 | selftest documentation counts are stale | 1 |

Every 2 means "cannot start / impossible request", which is IMP-003's convention
(`zion.py:466-473`, `analyzer` untouched). The only pre-existing 1 that is not a
gate firing is `selftest --check`'s stale-count report at `zion.py:699` — a
documentation-drift report, not a request failure, and out of scope here. No
collision is introduced. `argparse` usage errors already exit 2, so
`--fail-on` with no value at all is still 2 by a different route.

`tests/test_cli.py:589-590` pins the important half of this: a condition that
fires must still be **1**, because 2 would say "unusable" about a condition that
worked.

---

## 7. Tests — six new, and mutation coverage

`tests/test_cli.py:493-629`, class `FailOnUnknownConditionTests(TempRepoCase)`:

| # | Test | Line |
|---|---|---|
| 1 | `test_an_unknown_condition_is_refused_by_name_and_lists_what_is_accepted` | `:510` |
| 2 | `test_every_refused_condition_is_named_not_just_the_first` | `:542` |
| 3 | `test_a_condition_that_differs_only_in_case_is_the_same_condition` | `:550` |
| 4 | `test_an_empty_condition_list_is_refused_but_an_empty_token_is_not` | `:560` |
| 5 | `test_a_known_condition_still_gates_and_still_exits_one` | `:579` |
| 6 | `test_every_accepted_condition_is_still_accepted` | `:592` |

### Would they fail if the validation were removed?

**Yes.** Mutation M1 below: 2 failures (tests 1 and 2).

### Is there an assertion on full membership, so that dropping a condition fails?

**Yes, and it is membership rather than a count**, which is stronger:

- `tests/test_cli.py:613` — `assertLessEqual(derived, accepted)` where `derived`
  is rebuilt from `TOTAL_KEYS` / `SIGNAL_ALIASES` / the budget spellings. Any
  table-derived name that stops being accepted fails, in-process, before any
  subprocess (measured: 3.1 s).
- `tests/test_cli.py:539-540` — the printed list must parse back to *exactly*
  `accepted_conditions()`. This is what forces `format_conditions` to keep a
  comma at every wrapped break; without one it renders fine and silently loses
  names to a parser.
- `tests/test_cli.py:622` — no advertised name may be skipped as `unknown` by
  `evaluate_gates`. This catches a *wrong* addition, not just a missing one.
- `tests/test_cli.py:629` — one process per name, exit ∈ {0,1}.

There is no assertion of the literal number 79, and none is needed: a count
assertion would fail on a legitimate addition, while the membership assertions
hold under both widening and narrowing.

### Mutations — five, each run against `FailOnUnknownConditionTests`

| # | Mutation | Result |
|---|---|---|
| **M1** | `if unknown:` → `if False and unknown:` in `cmd_report` (the original bug restored) | `FAILED (failures=2)` — tests 1, 2; exit 0, `- ⚠️ not evaluated: nonsense` |
| **M2** | `accepted_conditions()` returns `names - {"undeclared-dep"}` — drop **one** legitimate name | `FAILED (failures=1)` in 3.1 s, `test_every_accepted_condition_is_still_accepted`, caught by the derived⊆accepted layer |
| **M3** | `accepted_conditions()` narrowed to the 13 documented names (returns a `set`) | `FAILED (failures=6)` — case test, `bugprone` / `undeclared-dep` / `new-cycle` / `cycles-up` absent from the printed list, and the membership test |
| **M4** | set left whole, `unknown_conditions()` additionally poisons `undeclared`, `new-orphans`, `pain-up` | `FAILED (failures=3)` — **caught only by the per-process sweep layer**; invisible to layers 1 and 2 |
| **M5** | the two-line reversal: drop the empty guard and put `default=""` back | `FAILED (failures=3)` |

M4 is the load-bearing one: it is drift that the table check and the
`evaluate_gates` check both cannot see, and only the 79-subprocess sweep finds
it. That layer earns its ~18 s.

**Known gap, explicitly out of scope:** a narrowing of `TOTAL_KEYS` or
`SIGNAL_ALIASES` *themselves* would shrink `derived` and `accepted` together and
every test here would still pass. That is IMP-007's job, already in the backlog.

---

## 8. Docs

`git diff 3a5d1c8 -- README.md CLAUDE.md`:

- `README.md:536-538` — "a condition the gate does not recognise is not a pass
  either — the command refuses it and exits 2, naming the condition and listing
  the ones it accepts." Accurate: both halves were measured.
- `CLAUDE.md:37-44` — where the set lives, that the set is derived and must never
  be validated against a typed list, that an empty `--fail-on ""` exits 2, and
  that 1 still means a gate fired. Accurate on all four points.
- Style: the new `CLAUDE.md` sentence uses `—`, matching the 75 em-dashes already
  in that file and zero ` -- `. Correct.

### Suite count

| Location | Says |
|---|---|
| `README.md:1263` | 547 tests across 21 modules |
| `README.md:1581` | 547 stdlib tests |
| `CLAUDE.md:44` | 547 tests in 21 modules |

No occurrence of `541` remains in any tracked document. This is gated, not
hopeful: `tests/test_docs.py:1037-1065` (`DocumentedNumbersTests`) parses every
`SUITE_SIZE` and `SUITE_SIZE_BARE` claim in every `DOC_FILES` document and
compares it with the discovered tree. Measured: **547 tests, 21 modules, OK**.
`grep -c "^    def test_"` over `tests/test_*.py` also gives 547 (README's stated
cross-check), and `tests/test_cli.py` went 18 → 24, i.e. +6.

### Quickstart (IMP-093 / IMP-094)

Intact. `README.md:35-70` still reads as a numbered 1-2-3 quickstart; step 2 is
`serve --open` and states "`--open` is what opens the browser; nothing opens one
without it" (IMP-093). The heavy commands — including the `--fail-on` line —
stay demoted below the steps in the "Later, or when you need one of these
specifically" block, which `tests/test_docs.py:942` enforces. Both quickstart
tests are in the green `test_docs` run.

### Documentation gaps (neither a code defect)

1. **`zion.py:779-781`, `--help`, still names 13 conditions and says nothing
   about exit 2.** AC3 only required README + CLAUDE, and IMP-010 owns the help
   text (and explicitly says the exit-2 half is IMP-004's). But the flag's own
   help is the one place a user is guaranteed to read, and it now under-documents
   the refusal. Logged as IMP-010 input, not as a failure.
2. **README carries no note for the `--fail-on ""` change** (§5).

---

## 9. Discipline

| File | Lines | Verdict |
|---|---|---|
| `analyzer/report.py` | `+59/-1` | required — the vocabulary lives here |
| `zion.py` | `+31/-2` | required — the refusal |
| `tests/test_cli.py` | `+139/-0` | required — AC2 |
| `README.md` | `+5/-3` | required — AC3 |
| `CLAUDE.md` | `+8/-1` | required — AC3 |
| `.improve/reports/impl-IMP-004.md` | new | required output |

238 insertions, 8 deletions, 5 files. No creep: nothing outside the item's file
list, no other backlog item touched.

- **Debug leftovers:** none. No `breakpoint`, no `pdb`, no scratch `print`, no
  `console.log`. The one `TODO` in the diff is the *string literal*
  `"# TODO: finish this\n"` at `tests/test_cli.py:586`, which is the fixture that
  makes the `debt` gate fire in test 5. It is not a comment, so `parse.scan_debt`
  does not count it — confirmed by `orphans`/`debt` behaviour and by
  `analyzer/metrics.py:710-725`, which counts comment text only.
- **Writes into `vendor/`, `out/`, `.improve/artifacts/`:** none in the diff.
- **Secrets:** none. No credential, token or path written anywhere.
- **Mass reformatting:** none. Every hunk is behavioural; the two `-` lines in
  `zion.py` are the removed duplicate `conditions = [...]` and the `default=""`.
- **`analyzer/report.py`'s other behaviour is unchanged.** Verified
  mechanically: the extracted bodies of all 18 pre-existing `def`/`class` blocks
  are byte-identical to `3a5d1c8`; `evaluate_gates` is byte-identical over its 46
  lines; `ADDED: ['accepted_conditions','format_conditions','unknown_conditions']`,
  `REMOVED: []`. The only edit to existing content is three lines of module
  docstring at `report.py:30-33`.

---

## 10. Hard rules

| Rule | Result | Evidence |
|---|---|---|
| Stdlib only | **PASS** | the diff adds no `import` at all, in any file |
| Python 3.9 keeps working | **PASS** | `report.py:701/719/731/755` use `set[str]` / `list[str]`, PEP 585 generics valid at runtime in 3.9; every run in this review was on **3.9.6**. No `match`, no `X \| Y`, no `tomllib` |
| Height is logical source lines, never bytes | **PASS** | no `emit` / `metrics` / `parse` / `walk` file touched, so nothing on that path moved; `test_emit.py` 97 tests OK |
| The analyzer never writes into the repo it analyzes | **PASS** | the refusal returns at `zion.py:358`, above `prepare_analysis` (`:359`) and far above `open(args.output,"w")` (`:385`); `-o` file absent; `git status` unchanged after the artifact build |
| No public CLI removal | **PASS** | `--fail-on` still accepted on `report`; no flag or subcommand removed; the three new `analyzer.report` functions are additive. Two input *classes* change exit 0 → 2, each documented (§5, §8) |
| `city.json` plaintext-safe under `--encrypt` | **PASS** | `ZION_PASSPHRASE=… zion.py build . -o /tmp/enc004 --encrypt` → `encrypted yes`, and `/tmp/enc004/city.json` parses as plaintext JSON (65,901 bytes, keys `bounds, bridges, camera, caps, census, cityHall, …`). Unaffected by this change — no `emit` code touched |

---

## 11. Everything run

| Command | Expected | Measured |
|---|---|---|
| `python3 zion.py report --help` | exit 0 | exit 0; `--fail-on` still names 13, still says "exit 1 when any condition holds" — see §8 gap 1 |
| `python3 -m unittest discover -s tests -p 'test_cli.py' -q` ×3 | 24 tests OK | **24 / OK / 32.1 s · 24 / OK / 31.8 s · 24 / OK / 31.5 s** |
| `python3 -m unittest discover -s tests -p 'test_*.py'` (working tree) | 547 OK | **`Ran 547 tests in 157.5s … OK`** |
| same at base `3a5d1c8` (detached worktree) | 541 OK | **`Ran 541 tests in 139.4s … OK`** — baseline confirmed, delta is exactly +6 |
| `test_docs.py` | green | 26 tests, 1.2 s, OK |
| `test_emit.py` (IMP-031/063) | green | 97 tests, 27.8 s, OK |
| `test_parsers.py` (IMP-002/033) | green | 69 tests, 2.0 s, OK |
| `test_architecture.py` | green | 45 tests, 8.4 s, OK |
| `test_walk.py` (IMP-001) | green | 19 tests, 3.9 s, OK |
| `test_insights.py` (existing `--fail-on` consumer) | green | 21 tests, 6.5 s, OK |
| `python3 zion.py selftest --check` | exit 0 | exit 0; 157 distinct / 200 call sites / 153 plain / 161 encrypted; 8 documentation rows `ok`, **0 MISMATCH** |
| `python3 zion.py build . -o .improve/artifacts/verify-imp004` | exit 0 | exit 0; **149 buildings in 21 districts**, 9.6 MB, 6.12 s |
| `git status --porcelain` after the build | unchanged | identical before and after |

Pre-existing, not attributable (`.improve/REPO_PROFILE.md` §8): the ~67
`ResourceWarning: unclosed file` lines in the suite output; `test_cli.py` serve
tests' hardcoded ports (none held here — three consecutive clean runs).

---

## 12. Findings

**Blocking: none.**

Non-blocking, in priority order:

1. **`.improve/REPO_PROFILE.md:207` is wrong and is a trap.** "Accepts 24
   `--fail-on` conditions" — the real number is **79**. The rulebook says a rule
   wins over a backlog item, so as written this line authorises the next
   implementer to validate against 24 names and refuse 55 working gates. Amend to
   79. `.improve/FEATURES.md` IMP-010's intent line ("13 of the 24") needs the
   same correction for internal consistency.
2. **`impact-up` is a newly-refusing documented spelling and the implementer's
   report does not mention it.** `impl-IMP-004.md` §9 discloses
   `new-zone-of-pain` but not `impact-up`, nor its five siblings (`new-debt`,
   `new-pain`, `new-rising-hotspots`, `new-undeclared`, `new-undeclared-dep`).
   One line in `docs/FEATURES.md` Z-321 and/or the I-series row would close it.
   Neither name should be *widened into* the accepted set — both name gates that
   do not exist, and accepting them would re-create IMP-004.
3. **`zion.py:779-781`, `--help`, still names 13 conditions and does not mention
   exit 2.** Not required by AC3 and owned by IMP-010, but it is where a user is
   guaranteed to look. Recommend IMP-010's AC1 add "and states that an
   unrecognised or empty value exits 2".
4. **README does not carry the `--fail-on ""` migration note**; only
   `CLAUDE.md:40-41` does. One clause in `README.md:536-538` would cover the
   second behaviour change for the readers who actually run CI.
5. **Cosmetic:** `--fail-on nonsense,nonsense` prints the offending line twice.
   Harmless and arguably correct (it names every offender in order), left as-is.

---

## 13. Recommendation

Accept. The item does what it says, the vocabulary is derived rather than typed
(which is why 79 works instead of 13 or 24), the 79-condition regression risk was
eliminated by the right mechanism — three independent layers, one of which runs a
subprocess per name — and five mutations confirm each layer is load-bearing. The
fixes owed are to the *documents*, not to the code, and none of them is in the
diff's scope.