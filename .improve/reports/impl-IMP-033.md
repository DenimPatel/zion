# IMP-033 — implementation report (attempt 2)

**Status:** implemented, uncommitted, back to `IN-PROGRESS` pending re-verification.

Attempt 1 was returned FAIL with four substantive findings. This attempt keeps attempt 1's *direction*
(abandon an unterminated fence, re-read the tail as markdown, disclose the fault) and its CommonMark closer
rule — both upheld by the verifier — and closes the four findings. The parser change in attempt 1 was
replaced rather than patched: the recovery is now **one abandoned opener and at most two passes**.

---

## 1. Files changed

| File | What changed in this attempt |
|---|---|
| `analyzer/parse/markup.py` | The recovery is bounded (one opener, ≤ 2 passes, size guard `MAX_RECOVERY_BYTES`), `parse_error` reports one true fault, and the docstring states the real cost of the recovery instead of an invariant that measurement contradicts. The `_FENCE` closer rule and the `scan()` walk are attempt 1's, unchanged. |
| `tests/test_parsers.py` | `FenceAccountingTests`: 9 tests → 12. Three added (the height counterexample, the exact-`parse_error` count, the two-pass + size-guard regressions), two renamed/reframed, the class docstring's false claim replaced. |
| `CLAUDE.md:119-132` | The fence rule, with the bounded recovery and the real cost. The false "Height is *not* part of that recovery" sentence is gone. |
| `CLAUDE.md:239-248` | The height invariant, narrowed to what is measured: `brace.py`'s unterminated `/*` (9 either way) and `FLOOR_SPAN_CAP` (line count computed at `brace.py:509`, before the floor walk), with the markdown fence named as the exception and its size and measurement stated. |
| `.improve/FEATURES.md` | `Status: DONE` → `IN-PROGRESS` (index row too). AC2 amended; AC4 and AC5 added. `Notes` rewritten: the false invariant is retracted with the measurement that retracts it, and the unreproducible "126 of 127" is replaced by a reproducible measurement. |
| `.improve/reports/impl-IMP-033.md` | This file (overwrites attempt 1's). |

Not touched: `README.md` (its stray fence at `:40` is IMP-091's), `docs/FEATURES.md`, `viewer/`, `vendor/`,
`out/`, tracked `.improve/artifacts/`, any other backlog item.

---

## 2. The semantic, and its true cost

**An unterminated fence is abandoned, not obeyed.** A closing fence must be the same character as the opener,
at least as long, and carry nothing after its run (CommonMark). A fence still open at EOF is *not* run to
end-of-file: the file is read a second time with that opener entering no fence, so its tail is read as
markdown and the headings after it survive. The fault is disclosed — `parse_error` names the opening line,
`confidence` drops to `"low"`, `balanced` goes false — the demotion `brace.py:601-609` already makes for an
unterminated `/*`.

**Exactly one opener is abandoned.** That is the whole change in this attempt, and it is what makes the rest
of it true:

- the fault count in `parse_error` becomes countable (one abandoned opener = one fault, always);
- the recovery is at most two passes over the file, whatever the file contains;
- the claim about `logical_loc` can be replaced by a claim that is true.

### What it costs — measured, not asserted

| | obeyed (the old reading) | abandoned (this one) |
|---|---|---|
| tail with no fence-looking line (`# T` / ` ```python ` / `x = 1` / `## Later`) | `logical_loc` 3, floors `['T']` | `logical_loc` 3, floors `['T', 'Later']` |
| tail that carries its own ``` lines (`MARKER_IN_TAIL_*` fixtures) | `logical_loc` 6, floors `['T', 'Later']` | `logical_loc` **4**, floors `['T', 'Later']` |
| tail that carries a *second stray opener* (`TWO_STRAY_OPENERS`) | `logical_loc` 6, floors `['T']` | `logical_loc` 5, floors `['T']`, note names line 6 |

So the true statement is: **the recovery leaves `logical_loc` alone when the abandoned tail carries no
fence-looking line, and lowers it by one per marker it reclassifies as structure.** It is not a blanket
invariant and nothing claims it is.

**The residual loss, stated rather than hidden.** A file whose abandoned tail carries a *second* stray opener
still loses everything below that second opener — the same failure the item exists to fix, one level down. The
note says so (`"the reading still ends inside a fence at line 6, read as code"`), and
`test_one_unterminated_fence_is_one_fault_named_by_its_line` pins it. A bounded peel (several openers, still
linear) would recover more of those files but would again report a fault count of its own invention, which is
finding 2. One opener was the fix the verifier prescribed for findings 2 and 3 together, and it is the honest
shape: the file's fault is counted once, and our own reading's residue is named.

### Size guard

`MAX_RECOVERY_BYTES = 400_000` (`markup.py:52`). Above it the second pass is not spent at all: the fence is
obeyed, the pre-existing reading stands, and `parse_error` says
`"…: source over MAX_RECOVERY_BYTES (400000), so the recovery was skipped and its tail was read as code"`. A
cut the reader cannot see is a measurement that found nothing, so the cut is declared. The constant is
`markup.py`'s own rather than `clones.MAX_SOURCE_BYTES`: that one bounds a measurement (fingerprinting), this
one bounds a reading, and the two are allowed to move apart. With the loop bounded at two passes the guard is
no longer a complexity fix — it is a statement that an inferred reading is not worth making at that scale.

---

## 3. The four findings

### Finding 1 — the safety invariant was false, in three places

**Determined which was wrong: the invariant.** Making `logical_loc` identical under both readings is not
possible for this parser without changing well-formed behaviour: a marker inside a real fenced block is
content (counted) and a marker that opens a fence is structure (not counted), so a tail containing both kinds
*must* produce different totals. The alternative — not counting in-fence fence-looking lines — would have
moved `README.md`'s `logical_loc` from 1290 to 1289 and changed a well-formed document's height, which is a
worse lie.

So the claim was deleted everywhere and replaced with the narrow true statement:

| Where | Now |
|---|---|
| `markup.py:82-89` | "**What the recovery costs.** … unchanged whenever the abandoned tail carries no further fence-looking line … moves by one per reclassified marker. That movement is real and is not claimed away." |
| `CLAUDE.md:131-135` | same, in the fence-rule bullet, with the `MAX_RECOVERY_BYTES` cut |
| `CLAUDE.md:239-248` | invariant restated as "must not move a building's height **silently**", `brace.py` measured as the reference case (`logical_loc` 9 either way for an unterminated `/*`; `FLOOR_SPAN_CAP` cannot touch the count, which `brace.py:509` computes before the floor walk), and the markdown fence named as the exception with its size and measurement |

Two tests now pin both halves, so the documented behaviour cannot drift back:

- `test_height_is_unchanged_when_the_tail_carries_no_fence` — the common shape, unchanged (attempt 1's test,
  renamed and no longer titled "the invariant that makes the recovery safe");
- `test_the_recovery_moves_height_when_the_tail_carries_a_fence` — **the counterexample**: the same document
  reads 6 obeyed and 4 recovered while both readings find the same two headings, so the assertion is about
  height and nothing else.

### Finding 2 — `parse_error` reported false counts

Cause: the loop peeled until nothing was open, so ordinary openers in the tail became "faults". Both of the
verifier's examples were reproduced on attempt 1 (`~~~~`/`~~~` → "2 unterminated code fences"; case B → "3
unterminated code fences (opened at lines 3, 6, 8)"), and markdown-it confirms one unclosed fence in each.

Fixed by construction: one abandoned opener, one fault, named by line. The residual is reported as what it is
— *our* reading's fence — and never counted as a second fault in the file:

```
$ parse_text("notes.md", "# T\n\n```python\nx = 1\n\n```bash\ny = 2\n```bash\n\n## Later\n")
unterminated code fence opened at line 3: its tail is read as markdown, not code,
so the floors below it are inferred; the reading still ends inside a fence at line 6, read as code
```

`test_one_unterminated_fence_is_one_fault_named_by_its_line` asserts that string **exactly**, on a known
input, plus `assertNotIn("2 unterminated"/"3 unterminated")`, the floors, `confidence`, `balanced`, and that a
clean file says nothing at all. Against attempt 1's parser that test fails with
`'3 unterminated code fences (opened at lines 3, 6, 8)' != 'unterminated code fence opened at line 3: …'`.

Both notes were also shortened so the full sentence fits the 200-char `parse_error` cap for any line number
(measured: 180 chars for the two-note case; the truncated-mid-word version of attempt 1 is gone).

### Finding 3 — quadratic recovery (the serious one)

Restructured from "peel until stable" to **"abandon the first unterminated opener, take what that pass
yields"**: two passes maximum, each line examined at most twice, no loop, no unbounded work. `scan()` now takes
an `int` rather than a `frozenset`, which puts the "exactly one" rule in the type rather than in a comment.

Timing, `parse_markdown` on a file with one stray opener per three lines (fence / body / blank), same machine,
same process, best of the runs quoted; 19,200 lines ≈ 250 KB, under the 400 KB guard, so the recovery runs:

| lines | strays | 98c95ff (pre-change, single pass) | attempt 1 (peel loop) | **this tree (one opener)** | growth |
|---:|---:|---:|---:|---:|---:|
| 1,200 | 400 | 0.0005 s | 0.1866 s | **0.0009 s** | 2.00× |
| 2,400 | 800 | 0.0007 s | 0.6201 s | **0.0017 s** | 1.95× |
| 4,800 | 1,600 | 0.0014 s | 2.4149 s | **0.0034 s** | 2.04× |
| 9,600 | 3,200 | 0.0040 s | 9.6106 s | **0.0069 s** | 1.93× |
| 19,200 | 6,400 | 0.0064 s | 38.4651 s | **0.0132 s** | 1.92× |

Attempt 1's column reproduces the verifier's finding independently (it measured 40.15 s; 38.5 s here). The
growth column is the complexity proof, not the wall clock: **~2× per doubling is linear, and attempt 1's
column is a clean 4×**. 19,200 lines went from 38.5 s to 0.013 s, and the curve no longer steepens.

Regression test: `test_the_recovery_is_two_passes_however_many_strays`. The primary assertion is
**structural, not temporal** — the test counts `_FENCE.match` calls through a counting wrapper swapped over
the module global for the duration, and requires `≤ 2 × lines + 4 = 19,204`. That cannot be flaked by a busy
machine, and it is the assertion that does the work: against attempt 1's parser the same test reports
**30,729,600 calls against the 19,204 allowed** (3,201 passes). The wall-clock assertion is secondary and
deliberately generous: `< 5 s` where this tree measures 0.007 s and attempt 1 measured 9.83 s, so the machine
would have to run ~700× slower than this one to fail it; it is there to catch a future change that is linear
in fence matches but not in time.

### Finding 4 — backlog honesty

- **AC2 amended.** It read "A file with balanced fences produces byte-identical output to before", which
  contradicts the item's own Intent and Area/files: `README.md` *is* fence-balanced (16 openers / 16 closers /
  0 unterminated, independently confirmed by the verifier) and its numbers must move. It now reads: a
  well-formed file whose fences this reader pairs exactly as the old reader paired them is byte-identical; a
  well-formed file whose fences the *old* reader mis-paired may legitimately change, and `README.md` is the
  named instance, with the mechanism (the old three-character-marker equality closed the `:40` opener on the
  ` ```json ` *opener* at `:322`) and the numbers. The requirement is about **pairing**, not balance — which
  is what makes it satisfiable.
- **AC4 and AC5 added** (the review turned two non-criteria into requirements: bounded recovery with accurate
  counts; the documented cost of the recovery pinned by tests rather than by one fixture).
- **`Status:` set back to `IN-PROGRESS`** in the body *and* the index row. Attempt 1 set it to `DONE` on an
  uncommitted change, which contradicts the legend at `:7` (DONE = implemented, verified **and committed**).
- **"126 of 127 byte-identical" dropped and replaced** with a reproducible measurement (below).

---

## 4. Measurements

### Blast radius — both readers over the *same* repository

Both parsers run over the live working tree (the earlier claim compared two *trees*, which is why `CLAUDE.md`
and `.improve/FEATURES.md` appeared in it — this change edits them). 118 files the walker finds that parse as
code or markup; nine fields compared each (`logical_loc`, `physical_lines`, `doc_lines`, `comment_lines`,
`confidence`, `balanced`, `parse_error`, `rows`, and every floor's `name/kind/line/end_line/loc/depth/truncated`):

```
files compared: 118
  byte-identical across all 9 fields: 117
  logical_loc / doc_lines / floors  differ in 1: ['README.md']
  physical_lines / comment_lines / confidence / balanced / parse_error  differ in 0
README.md: logical_loc 1289 -> 1290, floors 2 -> 18, doc_lines 101 -> 938
```

`README.md` moves because the **old reader mis-paired it**, not because the recovery fired: its fences all
pair under the corrected closer rule, so `confidence` stays `"high"` and `balanced` stays true. Reproduce with
the two `measure.py` runs over `pre/` (a `git archive 98c95ff` extract) and the live tree.

### Well-formed corpus (amended AC2)

300 generated fence-balanced documents (100 with a run longer than three backticks, 75 with an indented
fence, 0 unbalanced), both readers, seven fields:

```
the 200 documents without a longer-than-3-backtick run: identical on all 7 fields
the 100 with a nested 3-backtick run inside a 4-backtick block:
                                                         floors identical on all 300;
                                                         logical_loc +2, doc_lines -1
```

So "well-formed" splits cleanly in two, exactly as the amended AC2 says: unchanged where the old reader paired
the fences the same way, changed by two lines where it did not.

### Test counts

| | count |
|---|---|
| baseline (`98c95ff`) | 475 |
| attempt 1 | 484 (+9) |
| this tree | **487** (+12), all green |
| `FenceAccountingTests` failing or erroring on `98c95ff` | **10 of 12** |
| `FenceAccountingTests` failing on attempt 1's quadratic parser | **3 of 12** |

The 2 that pass on `98c95ff` are the unchanged-behaviour pins (`test_a_balanced_fence_is_read_as_code`,
`test_an_indented_fence_is_still_a_fence`) — which is what AC2 wants them to say. The 3 that fail on attempt 1
are the exact `parse_error` assertion, the size guard, and the two-pass bound.

---

## 5. Commands run (all ≤ 10 min)

| Command | Result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_parsers.py' -q` | **Ran 65 tests … OK** (53 + 12) |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **Ran 487 tests … OK** in 127.7 s — baseline 475, +12, all green |
| `python3 zion.py selftest --check` | exit **0** — 157 distinct / 200 call sites / 153 plain / 161 encrypted; 8/8 documentation gates `ok` |
| `python3 zion.py build . -o .improve/artifacts/verify-imp033` | exit **0** — 129 buildings, 21 districts, 8.9 MB, 5.06 s |
| `node tools/verify_city.mjs --city .improve/artifacts/verify-imp033 --out .improve/artifacts/shots-imp033` | exit **0** — 15 states, `statesRed` 0, `selfTest 153/153 complete=true ok=true`, `consoleErrors` 0, `pageErrors` 0 |
| `ZION_PASSPHRASE=… zion.py build <scratch> --encrypt` | exit **0**; `city.json` and every file under the city contain none of `Later heading`, `unterminated`, `MAX_RECOVERY`, `read as markdown`, or the repo path |
| `git status --porcelain` | only `.improve/FEATURES.md`, `CLAUDE.md`, `analyzer/parse/markup.py`, `tests/test_parsers.py` modified, plus the two untracked reports — the analyzer wrote nothing into the repo |

Hard rules checked, not assumed: stdlib only (`markup.py` imports `bisect`, `re`, `typing`; the new constant
is a plain int); Python 3.9.6 (no `frozenset[int]` annotation remains — `scan()` takes an `int`);
`emit.py`/`history.py`/`metrics.py` untouched, so `INDEX_COLUMNS`/`FLAG_*`/`SIGNALS` are untouched with bit 31
reserved; height still `logical_loc` → `height_for`; `README.md` byte-identical to `HEAD`
(`git status --porcelain README.md` is empty), so IMP-091 is untouched.

---

## 6. Still uncertain / for the verifier

1. **A file with a second stray opener still loses its tail** below that opener. Disclosed and pinned, but it
   is a smaller repair than attempt 1's peel loop achieved, and it is a deliberate choice: the alternative
   re-creates finding 2. If the reviewer prefers a bounded peel (say four openers — still linear at five
   passes), the fault count has to be reworded again, because the peel's "N unterminated fences" was the lie.
2. **The size cut is a judgement call.** `MAX_RECOVERY_BYTES` is this module's own constant at 400,000 bytes,
   the same order as `clones.MAX_SOURCE_BYTES`, deliberately not shared. Above it the old reading stands, which
   is a worse reading — and a reviewer may reasonably argue the cut is unnecessary now that the loop is
   bounded. It is bounded, disclosed and tested; if it is considered needless complexity it can be dropped in
   one edit plus one test.
3. **`docs/FEATURES.md` Z-244 quotes `markup.py:48/74/181`.** Those pointers moved again (the `if in_fence:
   continue` they describe is now at `:130`). Not rewritten — it is a different item and its status is
   unchanged — but its `Where:` pointers are now ~50 lines stale. Same disclosure as attempt 1, smaller.
4. **The disclosure gap attempt 1's report named still stands**: `parse_error` reaches `FileMetrics` and then
   nothing. A city viewer sees `parseConfidence: "low"` (a badge) and never the reason or the line. AC1 is
   about the `ParseResult`, so this is not an AC1 failure, but "disclosed, never silent" in `CLAUDE.md` means
   disclosed *to a Python caller*. Surfacing the note in the viewer or the report is its own item.
5. **The wall-clock assertion in the two-pass test is secondary and could in principle flake** on a machine
   ~700× slower than this one. The structural assertion (fence-match count) is the one that carries the test;
   if a reviewer wants no timing in the suite at all, deleting the `< 5 s` line leaves the test stronger.
6. Pre-existing and unrelated (`REPO_PROFILE §8`): ~67 `ResourceWarning: unclosed file`; `test_cli.py`
   hardcoded ports; `report --fail-on cycles` red on this repo. None appeared in the 487-test run.
7. **The author trap is real and it caught this report.** Its first draft contained two lines that *began* with
   a backtick run — the ` ```json ` quoted inside the AC2 discussion and a bare ` ``` ` inside the corpus
   output block — so the new reader did the new thing and reported the file as unbalanced from line 164
   (`confidence "low"`, floors 10 → 13, the tail recovered as markdown). Both lines were rewrapped; the report
   now reads `balanced=True, confidence "high"`. Worth knowing before quoting fences in this repository's own
   prose: a wrapped line that starts with a fence run is a fence, and the *old* reader's `^\s*(```|~~~)`
   behaved the same way, so nothing about the rule is new — only the disclosure is.