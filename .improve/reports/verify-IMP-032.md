# VERIFY — IMP-032 "Make `finalize_clones` idempotent"

**VERDICT: PASS** (with three non-blocking report-accuracy findings, listed in §8)

Independent reviewer. The implementer's description was not trusted; the bug was
reproduced on the pre-change tree and the fix re-measured on the post-change tree
with fixtures written from scratch (`/var/folders/.../kilo/repro032*.py`).

- **Diff base:** `cce3187` (uncommitted change, 5 files, +136/−6)
- **Pre-change tree:** `git archive cce3187 | tar -x -C …/kilo/imp032`
- **Isolated input pair:** `…/kilo/pre` vs `…/kilo/post` (each `git init` + one
  fixed-author/date commit, so the two sides share a history and the treemap,
  churn and age numbers are comparable)

---

## 1. Criteria audit (spec: `git show cce3187:.improve/FEATURES.md` → `### IMP-032`)

| # | criterion | verdict | evidence |
|---|---|---|---|
| 1 | `finalize_clones` twice over one analysis → equal `analysis.clones`, equal per-record `clone_of`, unchanged `flags.clones` | **met** | `analyzer/clones.py:236-238` resets `clone_of`/`is_clone`; `:243` still reads the fingerprints it was given (no longer destroys them at `:297`). Measured identical on both passes — §2. `tests/test_trade_and_clones.py:334-355` asserts all five named fields. |
| 2 | no record keeps a `clone_of` for a pair absent from the second result | **met** | the reset loop at `analyzer/clones.py:236-238` runs before the pair cap. Measured: third pass with `MAX_PAIRS=1` leaves `stale links vs pair set: []`, and `unit2.py`/`unit3.py` come back `clone_of: []`, `is_clone: False` — §2. Pinned by `tests/test_trade_and_clones.py:357-404`. |
| 3 | `docs/FEATURES.md` Z-204's `done` label is correct only after this (IMP-044 depends on it) | **met** | see §5. Z-204's own named acceptance exists verbatim and fails without the fix (§4). IMP-044 criterion 1 asks for "the status the tree supports" — after this change that is `done`, so IMP-044 must **not** revert it, as the implementer states. |
| — | verification method: full suite | **met** | 475 tests OK (§6); `Ran 473` on `cce3187` (§6). |
| — | named test | **partial (informational)** | `.improve/FEATURES.md:230` names `test_finalize_clones_twice_reports_the_same_pairs`; `docs/FEATURES.md:313` and the wave table `:1780` name `test_finalize_clones_is_idempotent`. The implementer used the roadmap's name and class, so the doc it flipped to `done` cites a test that exists verbatim. Correct call; only one of the two spellings exists. |

**Criteria: 3/3 met** (the one partial is a name mismatch between two spec files,
not an unmet requirement).

---

## 2. Reproduction — independently built, before and after

Fixture: a scratch git repo, 4 files each holding the same ~55-line shape under a
renamed function head, run through the **real** pipeline
(`FileWalker` → `read_git_index` → `metrics.analyze` → `build_layout`).

### 2a. The spec's headline reproduction — plain second call

`…/kilo/repro032b.py`, pre-change tree (`cce3187`):

```
after analyze()  clones : [('core/unit0.py','core/unit1.py',1.0,5), ('core/unit0.py','core/unit2.py',1.0,5),
                           ('core/unit0.py','core/unit3.py',1.0,5), ('core/unit1.py','core/unit2.py',1.0,5),
                           ('core/unit1.py','core/unit3.py',1.0,5), ('core/unit2.py','core/unit3.py',1.0,5)]
after analyze()  flag   : True
SECOND pass      clones : []                      <- the pairs are gone
SECOND pass      flag   : False                   <- the city says "no twins"
SECOND pass      clone_of: {'core/unit0.py': [('core/unit1.py',1.0),('core/unit2.py',1.0),('core/unit3.py',1.0)], …}
SECOND pass      is_clone: {'core/unit0.py': True, 'core/unit1.py': True, 'core/unit2.py': True, 'core/unit3.py': True}
SECOND pass      partners: {}
IDEMPOTENT?            : False
```

`analysis.clones == []` and `flags.clones == False` while six twin arcs stay drawn —
the spec's "a city that says 'no twins' and shows twins", reproduced.

Post-change tree, same script, same fixture:

```
SECOND pass      clones : []
SECOND pass      flag   : False
SECOND pass      clone_of: {'core/unit0.py': [], 'core/unit1.py': [], 'core/unit2.py': [], 'core/unit3.py': []}
SECOND pass      is_clone: {'core/unit0.py': False, … all False}
```

The residual `clones == []` is *correct and consistent*: `analyze` owns the scratch
pad and drops it, so a later call has no input and reports no twins **and draws no
twins**. The contradiction is gone. `finalize_clones` is now a pure function of the
records it was handed.

### 2b. Criterion 1 and 2 with the scratch pad present

`…/kilo/repro032.py` re-hands the pad through `parse.parse_text` (the producer
`metrics.analyze` reads it from, `metrics.py:728` ← `parse/__init__.py:306`) so a
second pass has real input, then runs a third pass with `MAX_PAIRS = 1`.

**Pre-change (`cce3187`):**

| | pass 1 | pass 2 (pad restored) | pass 3 (`MAX_PAIRS=1`) |
|---|---|---|---|
| `analysis.clones` | 6 pairs | 6 pairs | **`[]`** |
| `flags.clones` | `True` | `True` | **`False`** |
| `clone_of[unit0]` | 3 links | **6 links — each appended twice** | **6 links** |
| `drawn links not in clones` | `[]` | `[]` | **12 dangling** |
| stale links vs 3rd pair set | — | — | **12** |

**Post-change:**

| | pass 1 | pass 2 | pass 3 (`MAX_PAIRS=1`) |
|---|---|---|---|
| `analysis.clones` | 6 pairs | **6 pairs (equal)** | 1 pair |
| `flags.clones` | `True` | **`True`** | `True` |
| `clone_pairs_truncated` | 0 | **0** | 5 |
| `clone_of[unit0]` | 3 links | **3 links (equal)** | 1 link |
| `clone_of[unit2]` | 3 links | **3 links (equal)** | **`[]`** |
| `is_clone[unit2]` | `True` | **`True`** | **`False`** |
| drawn links not in clones | `[]` | `[]` | **`[]`** |
| stale links vs 3rd pair set | — | — | **`[]`** |

Both halves of the defect are confirmed present before and absent after: the pass
no longer consumes its input, and it no longer accumulates its output.

---

## 3. Caller safety — the `drop_fingerprints` move (implementer flag #1)

**Every caller, mapped.** `grep -rn "finalize_clones\|drop_fingerprints"`, whole
tree, at both revisions:

| site | before | after | behaviour change |
|---|---|---|---|
| `analyzer/metrics.py:787` `finalize_clones(analysis)` | last line emptied the pad | same call, unchanged | none |
| `analyzer/metrics.py:792` `drop_fingerprints(analysis)` | — (code was inline at `clones.py:280-281`) | new call, immediately after | none |
| `tests/test_deeper.py:317-318` `all(not f.fingerprints …)` | pinned "the scratch fingerprints do not survive into the analysis" | still holds; `analyze` drops them one line later | none — **still green** |
| `tests/test_emit.py:2363-2366` (`_required(..., "clones.finalize_clones", ...)`) | message names the producer | unchanged | none |
| new `tests/test_trade_and_clones.py:318-332` `_refingerprint` | — | re-supplies the pad | test-only |
| `analyzer/clones.py:243`, `:258`, `:186` (reads) | read `record.fingerprints` | read the same field | none |

**Producers of `metrics.analyze`** — the only function that runs the ordered
finalizer sequence — are exactly two:

- `zion.py:53` (`cmd_build` / `stats` / `report` / `serve`)
- `analyzer/history.py:574` (`analyze_revision`, the `--compare` path)

Both call `analyze`, which calls `finalize_clones` then `drop_fingerprints`. There
is **no** other caller of `finalize_clones` in production code.

**Proof that no caller's behaviour changed**, in order:

1. **Ordering is identical.** Pre-change the pad was emptied by the last statement
   of `finalize_clones`; post-change by the first statement after it returns.
   Nothing runs in between — `_finalize_zombies`, `reconcile_decision_points`,
   `IMPORT_GRAPH_NOTE`, `folder_rollup` all come *after* both, and none reads
   `record.fingerprints` (`grep` confirms the only readers are `clones.py:186/243/258`).
2. **Exception behaviour is unchanged.** If `finalize_clones` raises, neither the
   old nor the new code has dropped the pad.
3. **End-to-end output is unchanged.** The city diff (§7) shows every clone-bearing
   key in `city.json` byte-identical: `clones` (all 5 sub-keys), `flags.clones`,
   `review.clones`, `review.totals.clones`, `census[].totals.clones`,
   `districts[].clones` — all `identical: True`. `indexColumns` identical, 34
   entries, no key added or removed anywhere in `city.json`.
4. **The documented contract survives.** `metrics.py:455` still says "scratch for
   clones.py, emptied after" and `test_deeper.py:318` still passes — a real build
   carries no fingerprints into emit, so the heaviest non-emitted field is still
   freed at the same point.

**Caller safety verdict: safe.** No caller relied on the old location. Moving the
drop one level up is a pure relabel of *who owns the scratch pad's lifetime*, and
the one observable contract (`analyze` returns an analysis with no fingerprints)
is preserved and still pinned by a test.

---

## 4. Non-vacuity of the new tests (implementer flag: not flagged, but load-bearing)

`tests/test_trade_and_clones.py:334-355` `test_finalize_clones_is_idempotent` and
`:357-404` `test_a_second_pass_leaves_no_link_the_pass_did_not_find`.

The pre-change tree at `…/kilo/imp032` had only its **tests** replaced by the
working-tree version (old `analyzer/clones.py` + old `analyzer/metrics.py` kept):

```
test_a_second_pass_leaves_no_link_the_pass_did_not_find ... FAIL
test_finalize_clones_is_idempotent ... FAIL

FAIL: test_finalize_clones_is_idempotent
  line 350: self.assertEqual(second, first)
  AssertionError: Lists differ: [] != [('core/unit0.py','core/unit1.py',1.0,14),
    ('core/unit0.py','core/unit2.py',1.0,14), ('core/unit0.py','core/unit3.py',1.0,14),
    ('core/unit1.py','core/unit2.py',1.0,14), ('core/unit1.py','core/unit3.py',1.0,14),
    ('core/unit2.py','core/unit3.py',1.0,14)]
  Second list contains 6 additional elements.

FAIL: test_a_second_pass_leaves_no_link_the_pass_did_not_find
  line 382: self.assertEqual(len(second), 1, "the cap stopped biting")
  AssertionError: 0 != 1 : the cap stopped biting

Ran 2 tests in 0.437s
FAILED (failures=2)
```

**Both new tests fail on `cce3187` and pass on the working tree.** Neither is
vacuous. The assertions that could have made them vacuous are themselves guarded:
`assertEqual(len(first), 6, "the fixture stopped duplicating")`,
`assertTrue(analysis.flags.clones)`,
`assertTrue(all(marks …), "no twin links drawn")`,
`assertEqual(len(second), 1, "the cap stopped biting")`, and
`assertEqual(analysis.clone_pairs_truncated, len(every) - 1)` — so a fixture that
stopped duplicating, or a cap that stopped biting, fails the test loudly.
`test_a_second_pass_leaves_no_link…` also asserts its own premise (every link the
first pass drew really is inside that pass's pair set) before testing the
contradiction, so the negative assertion cannot pass vacuously.

One weakness worth naming, non-blocking: `test_finalize_clones_is_idempotent`
asserts `analysis.clone_pairs_truncated == 0` rather than
`before_truncated == after_truncated`. With the 4-copy fixture nothing is
truncated, so both are the same assertion — but the criterion's wording ("all
equal after the second call") is honoured only by coincidence of the fixture, not
by construction.

---

## 5. Docs — is the new `done` true? (implementer flag #2)

**Verified against the code, not against the implementer's reasoning.**

1. **The premise in the spec/profile was wrong, and the implementer is right about
   that.** `git show cce3187:docs/FEATURES.md` at each of the seven names §8 lists:
   Z-204 `todo`, Z-206 `todo`, Z-232 `todo`, Z-215 `done` (already flipped by
   IMP-031, with its artefact named), Z-224 / Z-271 / Z-218 `done`. So at the diff
   base Z-204 was **never** mislabelled `done`; the profile §8 claim
   ("seven `done` labels are wrong") was wrong for Z-204, Z-206 and Z-232. That is
   an inherited recon error, not this change's business — and it does not matter:
   IMP-044's criterion 1 asks each item to carry "the status the tree supports",
   so it converges on `done` either way. The implementer's instruction to IMP-044
   ("must **not** revert Z-204") is correct.
2. **Is `done` true now?** Yes. Z-204's own acceptance
   (`docs/FEATURES.md:313`) names
   `test_finalize_clones_is_idempotent` in `tests/test_trade_and_clones.py::CloneCapTests`
   asserting `analysis.clones`, `analysis.clone_pairs_truncated`,
   `analysis.flags.clones`, every `record.clone_of` and every `record.is_clone` are
   equal after the second call. That test exists verbatim, is in `CloneCapTests`,
   asserts all five, and **fails without the fix** (§4). The defect the item names —
   "the second call reports no twins and leaves every twin link drawn" — no longer
   occurs in either form (§2).
3. **The doc's two substantive claims also hold.** "leaves `record.fingerprints` in
   place" — true, `clones.py:297` returns without touching them. "an emitted city is
   byte-for-byte what it was before" — §7 confirms every clone-bearing key and
   `indexColumns` identical; the city differences that do exist are all downstream
   of the 5 edited files (§7), which is the same thing the implementer says.
4. **Does the profile §8 error matter?** Only as bookkeeping. The `done` count on
   `docs/FEATURES.md:36` reads **40** while the file now carries **42** `done`
   labels — already stale by one before this change (IMP-031 flipped Z-215 without
   touching `:36`). IMP-044 criterion 2 exists to reconcile exactly that count, and
   IMP-031 set the precedent of flipping the label only. Not a regression here.
5. **Pre-existing staleness left in the same item, correctly left.**
   `docs/FEATURES.md:309` (Z-204's own `Where:` line) cites
   `analyzer/clones.py:258-259`, `:253`, `:256`, `:250-252`, `:220-223` and
   `analyzer/emit.py:1028-1030`, `emit.py:841-847`. **None of those matched
   `cce3187` either** (the real pre-change lines were 281, 272, 278, 267, 222 and
   1096), so this staleness pre-dates the change; the change merely moves the
   target further. `docs/FEATURES.md:231`'s clones row still cites Z-204 in its
   "known gap" column while describing Z-250's keyword defect — the implementer
   flagged it and left it, which is the right call (it belongs to IMP-044/IMP-103).
   `analyzer/metrics.py:455`'s inline comment "scratch for clones.py, emptied after"
   is now slightly imprecise about *which* function empties it; `CLAUDE.md:131-136`
   is corrected and is the authoritative statement.

**Docs verdict: `done` is true.** Not a false claim.

---

## 6. Sibling `flags.notes` duplication (implementer flag #3)

Confirmed **real** and confirmed **genuinely left unfixed**. Independent probe
(`…/kilo/notes032.py`): snapshot `analysis.flags.notes` after `analyze()`, then
re-run each ordered finalizer once.

```
notes after analyze(): 17
  health.finalize_health                 +6 notes, 6 of them already in the first pass
  owners.finalize_owners                 +0
  testmap.finalize_tests                 +1 notes,  1 already in the first pass
  deps.finalize_deps                     +1 notes,  1 already in the first pass
  architecture.finalize_architecture     +0
notes after re-running every ordered finalizer once: 25
sample duplicated note: "Too little fix history to judge defect-prone files (0 fix
  commit(s) in 1) - bug-prone smoke disabled."
```

Same defect class as IMP-032 (accumulate instead of write) on the one list every
finalizer shares. My fixture trips fewer branches than the implementer's, so
`owners` and `architecture` did not fire here; that is a fixture difference, not a
contradiction — the accumulation is real in the three that did fire, and the
reported sites (`health.py:291,337,338,356,379,416,469,479,486,542,558,691,696`,
`owners.py:406`, `testmap.py:262,264,269`, `deps.py:471`,
`architecture.py:321-324,520`) all exist in the tree. Correctly reported rather
than fixed: it is out of IMP-032's stated scope, and in a single-pass build no note
count or text changes, so nothing observable regressed today.

---

## 7. Discipline — five files, required or creep?

`git diff --stat`: `CLAUDE.md` +7/−1, `analyzer/clones.py` +32/−2,
`analyzer/metrics.py` +7/−2, `docs/FEATURES.md` +1/−1,
`tests/test_trade_and_clones.py` +94/−0. Nothing else.

| file | verdict | why |
|---|---|---|
| `analyzer/clones.py` | **required** | criterion 1 (reset at `:236-238`) and criterion 2; the extraction at `:300-310` is the enabler. No unrelated edit, no reformat, no dead code — `drop_fingerprints` is called by `metrics.py:792`. |
| `analyzer/metrics.py` | **required** | the caller's half of the move. `:781` import + `:788-792` call. Six of the seven added lines are the explanatory comment; the rest is the call. |
| `tests/test_trade_and_clones.py` | **required** | two tests named by the acceptance + two private helpers (`:306-317`, `:318-332`) and one new import (`:24`). 32 → 34 methods. |
| `CLAUDE.md` | **required** | `:131-136`: the bullet said `finalize_clones` "empties the fingerprints", which this change makes false. Corrected, not expanded; one bullet, no neighbouring text touched. |
| `docs/FEATURES.md` | **required** | `:314`, one line, Z-204's status. Criterion 3 names this file. |

**Nothing else touched.** `git diff cce3187 --stat -- viewer vendor tools zion.py
analyzer/emit.py` is **empty**. No write into `vendor/`, `out/`,
`.improve/artifacts/` or the analysed repo; no new `TODO`/`FIXME`/`XXX`/`HACK`;
no `print`, `console.log`, `debugger`, `breakpoint()`; no new third-party import
(the only added imports are `from .clones import drop_fingerprints,
finalize_clones` and the test's `from analyzer.parse import parse_text`); no
secret, passphrase or token literal in the diff (the impl report redacts its
`ZION_PASSPHRASE`). The five comments added are explanatory prose in house style,
not debug output. `git status --ignored` shows only the pre-existing gitignored
`out/` (dated Sep 25/29, not this change), `.pytest_cache/`, `.kilo/` and
`.improve/artifacts/`.

**Dead code check:** `drop_fingerprints` has exactly one caller. `grep` finds no
other definition or shadow.

**IMP-031 not disturbed.** `analyzer/emit.py` untouched (0 lines in
`git diff cce3187`), `viewer/js/main.js` untouched, `tests/test_emit.py` untouched.
Its documented output contract still holds: `meta.sourceMode` still has one writer
and one reader, `indexColumns` identical at 34 entries, `city.json` gains and loses
no key. IMP-031 added 3 tests at `cce3187`; those are all still present and green
in the 475.

**IMP-001 not disturbed.** `analyzer/walk.py` untouched; its 12 tests live in
`tests/test_walk.py`, re-run explicitly:

```
$ python3 -m unittest discover -s tests -p 'test_walk.py' -q
Ran 19 tests in 3.670s
OK
```

**Hard rules — all pass.**

| rule | evidence |
|---|---|
| stdlib only | no new third-party import; `sys.path`/`random`/`subprocess` already used |
| Python 3.9 | interpreter is **3.9.6**; no `match`, no runtime `X \| Y`, no `tomllib` added (diff grep for those returns nothing) |
| `from __future__ import annotations` | present in all three changed Python files (count 1 each) |
| `city.json` plaintext-safe under `--encrypt` | built `--encrypt` on both sides of the change; `b"tiny-repo"` absent, `b"fixture"` absent, AES-GCM `crypto` block present. Isolated pair (`…/post` vs `…/post-rev`, which reverts only `analyzer/clones.py` + `analyzer/metrics.py`, same git context) differs **only** in `crypto.salt` and three `stages.*` timings |
| `INDEX_COLUMNS` / `FLAG_*` / `SIGNALS` append-only, bit 31 reserved | `analyzer/emit.py` and `analyzer/history.py` untouched; `indexColumns` identical, 34 entries, no bit added, reordered or reused |
| height is logical lines, never bytes-on-disk | `metrics.height_for` untouched; `loc` is what moved (+3/+2/+1/+0/+61), and the geometry deltas in §8 follow `logicalLoc`, not `srcBytes` |
| analyzer never writes into the analysed repo | the only `open()` added is a *read* in a test of the fixture's own scratch dir (`tests/test_trade_and_clones.py:331`) |
| no public output-format breakage without a documented migration | `finalize_clones`' signature, return value and the `analysis` attributes it writes are unchanged; `drop_fingerprints` is purely additive; no CLI flag, no output key. `city.json` gains/loses no key. Nothing to migrate |

---

## 8. Commands run

| command | result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_trade_and_clones.py' -q` | **OK — Ran 34 tests** (32 at `cce3187` + 2 new) |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **OK — Ran 475 tests**, 126.4 s |
| same suite on the `cce3187` tree | **OK — Ran 473 tests**, 126.2 s → baseline confirmed, +2 |
| `python3 -m unittest discover -s tests -p 'test_walk.py' -q` | **OK — Ran 19 tests** (IMP-001 intact) |
| new tests against `git archive cce3187` | **FAILED (failures=2)** — non-vacuous (§4) |
| `python3 zion.py selftest --check` | **exit 0** — plain city 153, 8 documentation anchors ok |
| `python3 zion.py build . -o .improve/artifacts/verify-imp032` | **exit 0** — 126 buildings, 21 districts, 8.8 MB, 4.84 s |
| `node tools/verify_city.mjs --city … --out .improve/artifacts/shots-imp032` (nvm v24.21.0 on PATH) | **15 states, 0 red, self-test 153/153 complete=true ok=true, 0 console errors, 0 page errors, 0 screenshots missing** |
| `ZION_PASSPHRASE=<placeholder> python3 zion.py build tests/fixtures/tiny-repo -o … --encrypt` | **exit 0**, encrypted yes; no plaintext path in `city.json` (§7) |

---

## 9. Output stability — the implementer's "byte-equal apart from the two edited files"

**The claim is not accurate as written. It under-counts the file set and it
over-claims on index columns.** Every difference is nevertheless fully explained,
and none is caused by the fix.

Method: `…/kilo/pre` (`git archive cce3187`) and `…/kilo/post` (working tree,
minus gitignored `out/`, `.pytest_cache`, `.kilo`, `.improve/artifacts`, minus the
new untracked impl report), each `git init` + one commit with a fixed author and
date; both built with their own `zion.py build .`. `diff -rq` finds **121** differing
files. Then decoded field-by-field through each city's own `strings.bin`.

**Differing input files: 5, not 2.** `diff -rq pre post --exclude .git` lists
exactly `CLAUDE.md`, `analyzer/clones.py`, `analyzer/metrics.py`,
`docs/FEATURES.md`, `tests/test_trade_and_clones.py`.

**Per-file account of every difference:**

| difference | count | accounted for |
|---|---|---|
| `strings.bin` | +8 entries (4308 → 4316) | the 8 new strings are exactly `drop_fingerprints`, `_twin_repo`, `_refingerprint`, the two new test names, and three new docstring/first-line texts — i.e. strings the 5 edited files introduce. The implementer said "+2 (4308 → 4310)", counting only the Python edits |
| every `f/N.json` | 118 | floor `name`/`doc`/`path` are string-table **indices**; decoding each against its own table leaves the text identical |
| `f/47.src`, `f/51.src`, `f/60.src`, `f/66.src`, `f/84.src` | 5 | the 5 edited files, which are the city's own source payloads (zion analyses its own analyzer). The implementer listed only `f/51.src`, `f/60.src` |
| `docs/FEATURES.md` floors' `srcOffset` | 129 | byte offsets below the one edited line (`+507` bytes at `:314`); logical `loc` unchanged |
| `analyzer/clones.py` | `loc` 172→174, `srcBytes` 14128→15601, floors 6→7, `floorRisksTruncated` 1→2 | +2 logical lines and the new `drop_fingerprints` |
| `analyzer/metrics.py` | `loc` 692→693 | +1 logical line |
| `CLAUDE.md` | `loc` 377→380, `srcBytes` 36953→37306, floor 4 shifted | +3 logical lines |
| `tests/test_trade_and_clones.py` | `loc` 387→448, floors 49→53, `floorRisksTruncated` 44→48 | +61 logical lines (the two tests and two helpers) |
| `summary.json.files.*` | 4 | the same four `loc` values |
| `city.json totals.loc` | 84803 → 84870 (+67) | +3 CLAUDE.md, +2 clones.py, +1 metrics.py, +0 FEATURES.md, +61 tests |
| `imports.json` | **+1 edge** | `(47, 99)` = `tests/test_trade_and_clones.py → analyzer/parse/__init__.py`, from the new `from analyzer.parse import parse_text`. **Not anticipated in the report** |
| `INDEX_COLUMNS` values | **7 columns move**: `loc` (4 rows), `cx` (1), `fanin` (2), `fanout` (1), `doc` (4), `churn` (4), `instab` (2) | all downstream of the 5 edited files: `loc` from the four grown files; `cx` 4→10 on the test file (the new multi-branch test methods); `fanout` 4→5 and `fanin` 23→24 on `analyzer/parse/__init__.py` from the new import edge; `fanin` 20→21 on `analyzer/clones.py` because `from .clones import drop_fingerprints, finalize_clones` yields **two** raw import specs (`analyzer/parse/python_ast.py:126-130` records one spec per imported name) and in-degree counts specs (`metrics.py:1458`), while `imports_resolved` dedupes (`metrics.py:1460-1461`) — hence the emitted `imports.json` gained only the one edge; `doc`/`churn`/`instab` are ratios that move with `loc`/`fanin`/`fanout`. **The report's claim "no … index column moved" is false as written** |
| `districts[].rect`, `skyline`, `regions[].logicalLoc`, `weight`, `gradeWhy`, `bounds`, `streets`, `cityHall`, `camera`, `harbour` | ~130 numeric fields | the treemap weights districts by logical lines, so the `analyzer/` +3 and `tests/` +61 re-derive rectangles, skyline averages and the camera framing from the city bounds. Geometry, not clone data — the report describes this correctly |
| `flags.notes[17]` | 1 | `"The heaviest file is 44% of this repository's bytes (6,612,339 of 14,957,962)"` → `(6,612,339 of 14,965,318)`; the note quotes the byte totals the 5 edited files moved. Note **count** 21 → 21, order preserved |
| `census.json`, `meta.generated`, `stages.*` | — | build-time and snapshot noise (the two synthetic HEADs differ by construction) |

**The substantive conclusion the report draws is nevertheless correct, and I
verified it directly:** every clone-bearing key in `city.json` is byte-identical —
`clones` (all 5 sub-keys), `flags.clones`, `review.clones`,
`review.totals.clones`, `census[].totals.clones`, `districts[].clones`, all
`identical: True`; `indexColumns` identical (34, same order); `city.json` adds and
loses no key; no `cloneOf` arc anywhere changed. A real build calls
`finalize_clones` exactly once, and for that call the fix is a no-op.

**Findings on the report's accuracy (non-blocking — no code defect):**

1. **R1.** §7 says the non-JSON `f/` diffs are "exactly the two edited files"
   (`f/51.src`, `f/60.src`). Five `.src` payloads differ (`f/47`, `f/51`, `f/60`,
   `f/66`, `f/84`) because five files were edited, three of them Markdown/test
   files that ship as city source too.
2. **R2.** §7 says "the only two records that differ are `analyzer/clones.py` and
   `analyzer/metrics.py`". Five records differ; `CLAUDE.md` and
   `tests/test_trade_and_clones.py` differ in `loc`/`floors`, and
   `docs/FEATURES.md` differs in 129 `srcOffset` values.
3. **R3.** §7 says "No clone pair, `cloneOf` arc, flag or index column moved". The
   clone and flag halves are true (verified); the **index-column half is false** —
   7 of 34 columns move, and one import edge is added. All are explained by the 5
   edited files, and the report does describe the string-table shift, the byte
   totals and the geometry re-derivation, so this is an incomplete account rather
   than an unanticipated change of kind. **No finding here is a change the fix
   caused in clone behaviour.**

Minor nits, not defects: `analyzer/metrics.py:455`'s "scratch for clones.py,
emptied after" no longer says *which* function empties it (CLAUDE.md is corrected
and authoritative); `docs/FEATURES.md:314` ends with the doubled clause
"Acceptance present: test test_finalize_clones_is_idempotent — its named acceptance
is present: test test_finalize_clones_is_idempotent", which is the loop's existing
status-flip template (`docs/FEATURES.md:510`, `:995`, `:450` for Z-224, Z-271 and
Z-218 read identically), not a defect introduced here.

---

## 10. Summary

Criteria **3/3 met**. The bug is real, reproduced independently in both of its
forms on `cce3187` and gone after the change. Both new tests **fail on the old
code** and pass on the new. Moving the scratch-pad drop from `finalize_clones` to
`analyze` changed **no caller's behaviour** — proven by a complete caller map, by
identical execution ordering, and by every clone-bearing key in the emitted city
being byte-identical. `docs/FEATURES.md` Z-204's new `done` label is **true** and is
verified against the code and against the test that fails without the fix. The
sibling `flags.notes` accumulation is **real and genuinely left unfixed**, correctly
reported and correctly out of scope. IMP-001 (19/19 `test_walk.py`) and IMP-031
(`emit.py` byte-untouched, contract intact) are undisturbed. No hard rule broken, no
creep, no debug leftovers, no writes into the repo, no secrets. Three report
accuracy findings (R1–R3) are recorded; none blocks.

**VERDICT: PASS**