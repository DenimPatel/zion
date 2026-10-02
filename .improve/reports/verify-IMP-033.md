# Verify IMP-033 — "Close an unclosed markdown fence instead of hiding the file's tail"

**Attempt 2 of 3. VERDICT: PASS** — with two minor findings and one process
recommendation. All six of the prior FAIL verdict's findings are closed, and each closure is
reproduced independently below rather than taken on report.

Independent reviewer; I did not write either attempt. Diff base `98c95ff`. Change uncommitted
(`git status --porcelain`: `.improve/FEATURES.md`, `CLAUDE.md`, `analyzer/parse/markup.py`,
`tests/test_parsers.py` modified; `impl-IMP-033.md`, this report, untracked). Python **3.9.6**.

Scratch work: `/var/folders/.../kilo/imp033a/` — `pre/` (`git archive 98c95ff`),
`attempt1.py` + `a1/` (attempt 1's peel algorithm reconstructed and spliced into an otherwise
identical copy of the live tree), `timing.py`, `adversarial.py`, `accuracy.py`, `claims.py`,
`blast.py` + `dump.py`, `corpus.py`, `readme.py`, `encoding` scratch under `enc/`.

---

## 0. Attempt 1 reconstruction — fidelity check first

Attempt 1's source is gone (it was uncommitted and overwritten), so before using it as a
yardstick I checked my reconstruction against the two strings the prior verdict quoted verbatim:

| Prior verdict §5.1 quote | My reconstruction |
|---|---|
| `~~~~python / x / ~~~ / ## Later` → `"**2** unterminated code fences (opened at lines 1, 3)"` | `'2 unterminated code fences (opened at lines 1, 3)'` ✅ |
| case B → `"**3** unterminated code fences (opened at lines 3, 6, 8)"` | `'3 unterminated code fences (opened at lines 3, 6, 8)'` ✅ |

and against the behaviour it claims on well-formed files (identical to attempt 2 on the balanced
and indented pins). It is therefore a fair yardstick for the three questions that use it.

---

## 1. Criteria audit — one by one, against the pre-edit spec

Spec: `git show 98c95ff:.improve/FEATURES.md` → `### IMP-033` (line 234).

### AC1 — "A fixture with an unclosed ```python fence still yields a `Floor` for the `## Later`
### heading that follows it, and `parse_error` names the unterminated fence while `confidence`
### drops below `high`, following `brace.py:604-609`" — **MET on the named fixture, PARTIAL in
### general**

| Requirement | Where | Verified |
|---|---|---|
| `## Later` yields a `Floor` after an unclosed fence | `analyzer/parse/markup.py:152-161` (one-abandoned-opener recovery), `:134-146` (floor) | yes — floors `['Title','Later']` |
| `parse_error` names the unterminated fence | `markup.py:174-177` | yes — `"unterminated code fence opened at line 3: …"` |
| `confidence` drops below `high` | `markup.py:165-166` → `:197` | yes, `"low"` |
| `balanced` goes false (the `brace.py:604-609` demotion shape) | `markup.py:199`; `brace.py:604-609` read and matches | yes |
| pinned | `tests/test_parsers.py:1104-1120` | yes |
| **generalisation** | — | **partial — see §3.** A fixture whose abandoned tail carries a *second* stray opener still loses its `## Later`, which is AC1's own shape plus one stray opener. |

AC1 names "a fixture", and that fixture is satisfied exactly. The generalisation gap is real,
disclosed in four places, and pinned by a test — but **no backlog item is filed for it** (§7,
finding 1).

### AC2 — amended — **MET as amended; the amendment is honest and narrow**

Attempt 2 amended AC2 from "A file with balanced fences produces byte-identical output to before"
to a two-part clause: byte-identical for a well-formed file *whose fences this reader pairs exactly
as the old reader paired them*, plus a named exception (`README.md`) with the mechanism and the
numbers, followed by a parenthetical that **quotes the original wording verbatim** and says why it
contradicted the item's own Intent.

I judge the amendment legitimate, not a weakening:

- it narrows the *class* from "balanced" to "paired the same way", which is the property the code
  actually has;
- it does **not** exempt anything the old reader got right — anything it mis-paired is named;
- the original text is retained inside the amendment, so the change is auditable rather than
  silent;
- it **raises** the bar elsewhere: AC4 (≤ 2 passes, no second pass above the guard, one true fault)
  and AC5 (the height cost documented and pinned, not one fixture standing in for a published
  invariant) are new requirements invented from the prior review.

Both numbers in the amendment are reproduced exactly:

**Blast radius — both readers over the *same* live tree** (34 markdown files the walker sees;
six fields + every floor's `name/kind/line/end_line/loc/depth/truncated`):

```
identical: 33 / 34
differs  : 1 — README.md
   logical_loc 1289 -> 1290
   doc_lines   101  -> 938
   floors        2 -> 18
```

`README.md`'s floors under the new reader, in order: `Zion`, `Impact, defects, conformance and
trade`, `The deeper layer: …`, `Why height is never bytes on disk`, `Degenerate data must not look
broken`, `Using the city`, `Encryption (opt-in)`, `Why the cipher is written out by hand`, `Scale`,
`Adaptive layout`, `What is deliberately not done`, `URL parameters`, `Opening a city without a
server`, `Encryption + single file together`, `How it is verified`, `Accessibility, and what it is
not`, `Repository layout`, `Assumptions and limits`.

The recovery never fires on `README.md` — its fences all pair, so `confidence` stays `"high"` and
`balanced` stays true, and the whole delta is the corrected closer rule. Confirmed by a strict
CommonMark scan sharing no code with zion:

```
16 openers, 16 closers, 16 regions, 0 unterminated
first regions: [20,28] [40,327] [419,426] [546,548] [865,867] [1161,1163] …
line 322 = '```json'   line 327 = '```'
```

i.e. region 2 is exactly `[40,327]` as the spec's Notes assert, and line 322 is an *opener* the old
three-character-marker equality mis-read as a closer — the mechanism the amendment names.

**Well-formed corpus (amended AC2's second half), reproduced.** 300 generated fence-balanced
documents (200 with no run longer than three backticks, 100 with a nested ``` inside a ```` block),
both readers, seven fields:

```
plain (no longer-than-3 run)   n=200  identical on all 7 fields: 200/200   floors identical 200/200
nested 3-in-4                  n=100  identical on all 7 fields:   0/100   floors identical 100/100
   e.g. nested-0: logical_loc 5 -> 7, doc_lines 2 -> 1
```

Exactly the impl report's claim, including the direction and size of the movement.

### AC3 — "A new `tests/test_parsers.py::FenceAccountingTests` covers balanced, unclosed and
### nested-marker fixtures and pins `logical_loc`, `doc_lines`, `parse_error` and `confidence` for
### each" — **PARTIAL (small)**

`tests/test_parsers.py:983-1303`, 12 tests, 10 fixture constants. Coverage of the three named
classes is complete, and every pinned value I checked is correct:

| Fixture | `logical_loc` | `doc_lines` | `parse_error` | `confidence` |
|---|---|---|---|---|
| `BALANCED` | 6 ✔ `:1094` | 1 ✔ `:1097` | `""` ✔ `:1099` | `"high"` ✔ `:1098` |
| `UNCLOSED_AT_END` | 3 ✔ `:1114` | 1 ✔ `:1115` | line 3 ✔ `:1116-1117` | ≠ high ✔ `:1118` |
| `UNCLOSED_AT_START` | 3 ✔ `:1127` | 2 ✔ `:1128` | line 1 ✔ `:1129` | ≠ high ✔ `:1130` |
| `LONG_MARKER` | 6 ✔ `:1135` | **unpinned** | **unpinned** (only `balanced`, `:1137`) | `"high"` ✔ `:1136` |
| `INDENTED` | 3 ✔ `:1143` | **unpinned** | `""` ✔ `:1145` | `"high"` ✔ `:1144` |
| `SHORTER_RUN` | 5 ✔ `:1155` | **unpinned** | **unpinned** | `"high"` ✔ `:1156` |
| `MARKER_IN_TAIL_CLOSED` / `_OPEN` | 6 / **4** ✔ `:1183-1184` | — | line 3 ✔ `:1188` | high / low ✔ `:1185-1186` |
| `TWO_STRAY_OPENERS` | — | — | exact string ✔ `:1216-1221` | `"low"` ✔ `:1225` |

Three of the six fixtures the AC names do not pin all four fields: `doc_lines` is unpinned for
`LONG_MARKER`, `INDENTED` and `SHORTER_RUN`, and `parse_error` is unpinned for `LONG_MARKER` and
`SHORTER_RUN` (their `assertTrue(result.balanced)` covers emptiness only *through the
implementation*, which is not the same assertion). Small, but it is the AC's own wording.

### Score: **2 met (AC1 canonical, AC2 as amended), 1 partial (AC3)** — plus AC4 and AC5 (attempt 2's
### own additions) both **MET**; see §5 and §6.

---

## 2. The prior verdict's six findings — all closed

| # | Prior finding | Closed? | Evidence |
|---|---|---|---|
| 1 | `logical_loc`-identity invariant false, written into `markup.py`, `CLAUDE.md` ×2 and `FEATURES.md`, with a one-fixture test titled as its proof | **yes** | §4 below: retracted everywhere, replaced by a statement that survives 18 adversarial fixtures + a 4,000-document fuzz with 0 violations; the counterexample is now pinned as a *test* (`tests/test_parsers.py:1160-1188`) |
| 2 | `parse_error` states a false fault count ("2"/"3 unterminated code fences" for one-typo files) | **yes** | §5 below: 20,000-document fuzz against an independent CommonMark scanner — **0 false positives, 0 wrong lines**; **0** count-claiming messages in 4,000 documents |
| 3 | Quadratic recovery, 40.1 s at 19,200 lines, 4× per doubling, undisclosed | **yes** | §6 below: my own timings, attempt 2 linear at 2.02×/doubling, attempt 1 quadratic at 4.01× |
| 4 | `CLAUDE.md:233-239` shipped a false project invariant and named this change's own recovery as its reference implementation | **yes** | §7 below: the invariant is now "must not move a building's height **silently**"; every supporting measurement in it is one I reproduced |
| 5 | AC2 literally violated by `README.md` | **yes** | §1 AC2: narrow, auditable amendment; README's new numbers independently confirmed correct |
| 6 | `Status: DONE` on uncommitted work; "126 of 127 byte-identical" unreproducible | **yes** | `IN-PROGRESS` in body *and* index row (`:73`, `:238`), matching the legend at `:7` (DONE = implemented, verified **and committed**); the number is replaced by a measurement I reproduced (§1) |

---

## 3. The two-stray-opener case: constructed and measured

Attempt 2 disclosed this; I built the files and measured what is actually lost.

```
# T

```python
x = 1

```bash
y = 2
```bash

## Later

Tail prose.
```

| Reader | floors | `logical_loc` | `doc_lines` | note |
|---|---|---|---|---|
| obeyed (pre-change reading) | `['T']` | 6 | 1 | *(nothing — the original silent loss)* |
| **attempt 2** | `['T']` | 6 | 1 | `"unterminated code fence opened at line 3: …; the reading still ends inside a fence at line 6, read as code"` |
| attempt 1 (peel) | `['T','Later']` | 5 | 3 | `"3 unterminated code fences (opened at lines 3, 6, 8)"` ← the lie |

Scaling the loss up:

| File | floors | `doc_lines` | notes |
|---|---|---|---|
| one stray opener | `['T','Later']` | 2 | 1 |
| two strays | `['T']` | 1 | 2 |
| **three** strays | `['T']` | 1 | 2 |
| two strays + `## Later` / `### Deep` / `#### Deeper` + three prose paras | `['T']` | 1 | 2 |

**What is lost: for a file with two or more stray openers, every heading, every prose line and the
entire documentation count below the *second* opener.** The note names that second fence (correctly
— under the recovered reading the parse really does still end inside it, which I verified on 8,000
random documents: 0 residual claims that were not a real fence line), but it names only one level
down: with three strays, line 6 is named and the third is not.

### Judgment

**This is a partial fix of the item's own defect class, and it should be filed as a follow-up at
minimum — which it is not.** My reasoning:

- *It does satisfy AC1 as written.* AC1 says "**a** fixture", and that fixture passes exactly. The
  acceptance test is the criterion, and it is met.
- *It is materially better than attempt 1 on the same files.* Attempt 1 recovered `## Later` and
  then told the reader the file had three faults; attempt 2 recovers nothing there and tells the
  reader exactly where it stopped reading and why. A disclosed partial beats a silent wrong answer,
  and a wrong count is the thing that made attempt 1's output unsafe to trust.
- *But the disclosure lives only in this change's own `Notes`.* Nothing in
  `.improve/FEATURES.md`'s index, and no `### IMP-0xx` item, records "a bounded peel (or any other
  repair) for a second stray opener". Grep for `second stray|second opener|two stray|still ends
  inside` across both backlogs returns exactly one hit — the sentence in IMP-033's `Notes`. Once
  this item is marked `DONE` and its Notes are read once, that residual has no owner.

So: not a code defect, not a reason to fail the change, and **a required one-line backlog addition
before this item can honestly be called DONE**. See finding 1.

---

## 4. The corrected invariant — is the new statement actually true?

### What is now claimed

`analyzer/parse/markup.py:82-89` ("**What the recovery costs.** … `logical_loc` is unchanged
whenever the abandoned tail carries no further fence-looking line.  When it does carry one, those
markers become structure under the recovery and stop counting as logical source lines, so
`logical_loc` moves by one per reclassified marker.  That movement is real and is not claimed
away."), `CLAUDE.md:130-135`, `CLAUDE.md:239-251`, and `.improve/FEATURES.md` `Notes`.

### Structure of the claim

Pass 1 and pass 2 differ at exactly one line: the abandoned opener. A structural argument says the
only way `logical` can differ is for a tail line that *is* fence-looking to be counted in pass 1
(it is inside a fence and cannot close) and not counted in pass 2 (it opens a fence → structure).
If the tail carries no fence-looking line at all, the two passes cannot differ.

That argument is sound, and I tried hard to break it.

### Adversarial fixtures (18, all pass)

`obeyed` = the same reader with the recovery suppressed (`MAX_RECOVERY_BYTES = -1`, so the fence is
obeyed to EOF); `d = recovered − obeyed`.

| Fixture | obeyed | recovered | d | fence-line in tail | verdict |
|---|---:|---:|---:|---|---|
| prose mentions ``` mid-line | 3 | 3 | 0 | recovery never fires | ✅ |
| prose mentions a run at end of line | 3 | 3 | 0 | never fires | ✅ |
| inline code `` `code` `` | 3 | 3 | 0 | never fires | ✅ |
| inline code with a 3-run | 3 | 3 | 0 | never fires | ✅ |
| `~~del~~` (two tildes) | 3 | 3 | 0 | never fires | ✅ |
| `~~~~js … ~~~~` | 3 | 3 | 0 | never fires | ✅ |
| fence in a list, 2-space indent | 3 | 3 | 0 | never fires | ✅ |
| fence in a list, 4-space indent | 3 | 3 | 0 | never fires | ✅ |
| fence in a blockquote | 4 | 4 | 0 | never fires | ✅ |
| opener with an info string | 3 | 3 | 0 | never fires | ✅ |
| closer with trailing spaces | 3 | 3 | 0 | never fires | ✅ |
| opener with trailing spaces | 3 | 3 | 0 | never fires | ✅ |
| **stray opener then a well-formed block** | 6 | 6 | 0 | never fires | ✅ (CommonMark agrees: `\`\`\`py` at the tail opens a block whose closer legitimately closes the first fence — the tail is genuinely code) |
| nested 4-run with an inner 3-run | 5 | 5 | 0 | never fires | ✅ |
| well-formed block then stray opener | 5 | 5 | 0 | False | ✅ claim (a) |
| stray opener, tail has a heading only | 4 | 4 | 0 | False | ✅ claim (a) |
| tilde stray opener with a shorter tilde run | 3 | 2 | −1 | True | ✅ claim (b) |
| two stray openers | 6 | 5 | −1 | True | ✅ claim (b) |

### Fuzz — 4,000 random documents, 0 violations

Alphabet drawn from headings, prose, ` ``` `, ` ```py `, ` ```` `, ` ````md `, `~~~`, `~~~~`,
` ```json `, body lines, `  ``` `, `    ``` `, `> ``` `, inline-code lines, and whitespace-padded
runs. Checked: if the abandoned tail carries no fence-looking line then `d == 0`; and `d` is never
positive.

```
violations: 0 / 4000 trials
```

### The "one per reclassified marker" half is exact, not approximate

| Document | obeyed | recovered | d | reclassified markers |
|---|---:|---:|---:|---:|
| `MARKER_IN_TAIL_CLOSED` vs `_OPEN` | 6 | 4 | −2 | 2 |
| four stray-marker lines in the tail | 9 | 8 | −1 | 1 |

The second row is the case that matters for the wording: the tail carries **four** fence-looking
lines but only one becomes structure, so the movement is −1, not −4. `markup.py:86`'s wording —
"moves by one per reclassified marker" — is the correct one. (`CLAUDE.md:133-135` says "when it
carries one, that line becomes structure … the height moves down by that line", which is loose for
N > 1 but is not a false statement about anything.)

### Verdict on the invariant: **TRUE.**

I could not break it with 18 targeted fixtures, a 4,000-document fuzz, or the structural argument.
This is the opposite of the prior attempt's outcome, where the claim was false on an 8-line case and
the falsifying fixture was the test's own title.

---

## 5. `parse_error` accuracy

Reference: a strict CommonMark fence scanner written from the spec, importing nothing from zion —
opener = ≤ 3 spaces + a ≥ 3-run, and a backtick fence's info string may not contain a backtick;
closer = same character, ≥ the opener's length, nothing else.

| File | reference openers | reference still-open | reported | residual | verdict |
|---|---|---:|---:|---|---|
| 1 unterminated (backtick) | `[3]` | 3 | 3 | — | TRUE |
| 1 unterminated (tilde) | `[3]` | 3 | 3 | — | TRUE |
| 2 unterminated (nested) | `[3]` | 3 | 3 | 6 | TRUE |
| 2 unterminated (distinct chars) | `[3]` | 3 | 3 | 6 | TRUE |
| 3 unterminated | `[3]` | 3 | 3 | 6 | TRUE |
| 0 unterminated (balanced) | `[3]` | — | none | — | TRUE (silence, not a message) |
| README shape, all paired | `[3]` | — | none | — | TRUE |

Both of the prior verdict's counterexamples now produce one true fault. Fuzz over 20,000 random
documents:

```
with the reader's own declared leniency (any indent; backtick in an info string allowed):
    checked 20000: 0 false positives, 0 wrong lines
against strict CommonMark:
    checked 20000: 1316 false positives, 3591 wrong lines
count-claiming messages in 4000 random documents: 0
residual claims that were not a real fence line (8000 docs): 0
```

Every strict-CommonMark divergence is one of the **two pre-existing leniencies**, both written down
in `CLAUDE.md:121-122` and `CLAUDE.md:30-39` (any indentation is a fence; a backtick in an info
string is allowed) — neither is a regression, and neither is new. Under the reader's own declared
contract the reported fault is exactly right in 20,000 documents.

**Finding 2 of the prior verdict is genuinely closed, and closed by construction rather than by
wording** — one abandoned opener, so one fault, always.

---

## 6. Complexity claim — my own table, both readers

`parse_markdown` on a file with one stray opener per three lines (fence / body / blank), same
machine, same process, best of 5 runs (attempt 1: best of 2 — it is slow). 19,200 lines ≈ 250 KB,
under the guard, so the recovery runs.

| lines | strays | `98c95ff` (pre-change, single pass) | attempt 1 (peel loop) | **attempt 2 (one opener)** | attempt 2 growth | attempt 1 growth |
|---:|---:|---:|---:|---:|---:|---:|
| 1,200 | 400 | 0.00034 s | 0.15419 s | **0.00079 s** | — | — |
| 2,400 | 800 | 0.00067 s | 0.58930 s | **0.00155 s** | **1.97×** | 3.82× |
| 4,800 | 1,600 | 0.00134 s | 2.37835 s | **0.00306 s** | **1.97×** | 4.04× |
| 9,600 | 3,200 | 0.00262 s | 9.52900 s | **0.00626 s** | **2.04×** | 4.01× |
| 19,200 | 6,400 | 0.00534 s | 38.16713 s | **0.01266 s** | **2.02×** | 4.01× |
| 38,400 | 12,800 | 0.01132 s | (not run) | **0.02553 s** | **2.02×** | — |

**Confirmed:**

- attempt 2 is **~2× per doubling across four doublings** — linear. Attempt 2's published column
  (0.0009 / 0.0017 / 0.0034 / 0.0069 / 0.0132) matches mine to within timing noise, and my extra
  38,400-line point keeps the slope at 2.02×.
- attempt 1 is a clean **4× per doubling** — quadratic. My 19,200-line figure (38.17 s) reproduces
  both the prior verdict's 40.15 s and the impl report's 38.465 s.
- **the pre-change code was O(n)**: 0.00034 → 0.00067 → 0.00134 → 0.00262 → 0.00534 → 0.01132, i.e.
  2.00×/2.00×/1.96×/2.04×/2.12× per doubling. So the prior verdict's characterisation is correct
  and the regression was real.
- The honest price of the fix: attempt 2 costs **~2.3× the pre-change single pass** (0.01266 vs
  0.00534 at 19,200 lines) — two passes over the file plus the heavier `_FENCE`. That is what
  buying the recovered tail costs, and it is 3,000× less than attempt 1 at the same size.

### Structural measurement (not timing)

Counting `_FENCE.match` calls through a wrapper swapped over the module global, 9,600-line file:

| Reader | fence matches | the test's bound |
|---|---:|---:|
| attempt 2 | **19,200** | 19,204 |
| attempt 1 | **30,729,600** | 19,204 |

Attempt 2 sits at *exactly* two passes (the +4 slack is the four `_FENCE` uses outside the loop
path). Attempt 1 misses by 1,600×. Attempt 2's published "30,729,600 against the 19,204 allowed"
reproduces to the call.

---

## 7. Structural regression test — verified structural, and non-vacuous

`tests/test_parsers.py:1236-1281` (`test_the_recovery_is_two_passes_however_many_strays`).

**Is it structural?** Yes. It builds a 9,600-line file, swaps a counting wrapper over
`analyzer.parse.markup._FENCE` — the same module global `parse_markdown` reads at `:110` — and
asserts `counter.calls <= 2 * lines + 4`, i.e. **at most two fence examinations per line**. That is
a bound on the shape of the work, not on its duration, so it cannot be flaked by a busy machine.
The wrapper is restored in a `finally` (`:1266-1269`).

**Is it non-vacuous?** Yes, on both sides:

| Tree | result | fence matches |
|---|---|---|
| `98c95ff` + the new test file | `Ran 65 … FAILED (failures=9, errors=1)` | — |
| attempt 1's parser + the same test file | `Ran 65 … FAILED (failures=3)` | **30,729,600** vs 19,204 |
| live tree | `Ran 65 … OK` | **19,200** |

The three that fail on attempt 1 are exactly the ones the impl report names: the exact-`parse_error`
assertion, the size guard, and the two-pass bound.

**One secondary, disclosed.** The test also asserts `took < 5.0 s` (`:1274`) where this tree measures
0.007 s — a ~700× margin, so it cannot flake on any plausible machine, and the structural assertion
is the one that carries. The impl report's own suggestion (drop the clock line) is reasonable; I
would leave it, because it catches a future change that is linear in fence matches but not in time.
Acceptable as shipped.

---

## 8. Non-vacuity of the whole new class

| Tree | `FenceAccountingTests` outcome |
|---|---|
| `98c95ff` | **10 of 12 fail or error** — `FAILED (failures=9, errors=1)`, 1.45 s |
| attempt 1 (reconstructed) | **3 of 12 fail** — `FAILED (failures=3)`, 17.0 s |
| live tree | 12 of 12 pass |

The 10 that fail on `98c95ff`: `test_a_longer_fence_marker_is_a_fence_of_its_own`,
`test_a_shorter_run_does_not_close_a_longer_fence`, `test_an_info_string_cannot_close_a_fence`,
`test_an_unterminated_fence_at_the_end_still_yields_its_headings`,
`test_an_unterminated_fence_at_the_start_does_not_hide_the_tail`,
`test_height_is_unchanged_when_the_tail_carries_no_fence`,
`test_one_unterminated_fence_is_one_fault_named_by_its_line`,
`test_the_recovery_is_two_passes_however_many_strays`,
`test_the_recovery_moves_height_when_the_tail_carries_a_fence`,
`test_the_recovery_is_skipped_past_its_cap_and_says_so` (error).

The 2 that pass on both are `test_a_balanced_fence_is_read_as_code` and
`test_an_indented_fence_is_still_a_fence` — exactly the unchanged-behaviour pins AC2 wants. Correct
split, no filler.

---

## 9. Documentation honesty — every claim in the three touched documents

| Location | Claim | Verdict |
|---|---|---|
| `markup.py:30-40` | the closer rule (same char, ≥ length, nothing after the run) | **true**; CommonMark-exact |
| `markup.py:43-52` | `MAX_RECOVERY_BYTES`, why it is this module's own | **true in substance**; the unit is wrong (finding 2) |
| `markup.py:58-70` | abandoning, not obeying; the alternative failure is bounded and *said* | **true** |
| `markup.py:72-80` | "Exactly one opener is abandoned"; quadratic at 4× per doubling, 38.5 s at 19,200 lines | **true**; 38.17 s measured |
| `markup.py:82-89` | the real cost of the recovery | **true** — §4, 0 violations in 4,000 documents |
| `markup.py:64` | "its own 1,553-line README at 2 floors and 101 documentation lines" | **true**; `wc -l README.md` = 1553, and 2/101 is the pre-change measurement |
| `CLAUDE.md:119-135` | the fence rule, "exactly one opener", "what the recovery costs" | **true** (unit nit at "400,000 bytes") |
| `CLAUDE.md:126-128` | "disclosed, never silent: `parse_error` names the opening line, `confidence` drops, `balanced` goes false" | **true** as written — it describes the `ParseResult`, which is what attempt 1 overstated. The note still reaches no artifact (§11), but the doc no longer claims it does. |
| `CLAUDE.md:239-245` | `brace.py`'s unterminated `/*`: "`logical_loc` 9 either way, `confidence` `medium` → `low`" | **true and reproducible.** I searched for the fixture and built one: 10-line C file, balanced 9/`medium`, unterminated 9/`low`. |
| `CLAUDE.md:246-247` | `FLOOR_SPAN_CAP` "cannot touch the line count, which is computed from the file's own lines at `brace.py:509` before the floor walk runs" | **true** — `brace.py:509` is exactly `logical = max(0, len(lines) - blank - comment_lines)`; `FLOOR_SPAN_CAP` is only consulted at `:569` |
| `CLAUDE.md:248-250` | "the tail-with-one case where it reads 6 against 4 on a document both readings find the same two headings in" | **true** — measured 6 / 4, floors `['T','Later']` both ways |
| `CLAUDE.md:251` | "A rule published here that measurement contradicts is worse than no rule." | the right rule, and this time it is obeyed |
| `FEATURES.md` AC2 amendment | pairing-not-balance, README named with mechanism + numbers, original wording retained | **honest and narrow** — §1 |
| `FEATURES.md` Notes | "10 of the 12 … fail or error on `98c95ff`", "3 of them fail on … 30,729,600 against the 19,204 allowed" | **exact** |
| `FEATURES.md` Notes | "117 byte-identical, `README.md` the only file that moves — 1289 → 1290, 2 → 18, 101 → 938" | **exact** (§1, over markdown; the other 84 walked files are not markup and are untouched) |
| `FEATURES.md` Notes | "0.013 s at 19,200 lines, ~2x per doubling" | **exact** (0.01266) |
| `FEATURES.md` Notes | "300-document well-formed corpus … +2 / −1 for the 100" | **exact** (§1) |
| `FEATURES.md` Notes | "a file whose abandoned tail carries a *second* stray opener still loses everything below that one" | **true**, measured in §3 |
| `FEATURES.md` Status | `IN-PROGRESS` in body and index, matching the legend at `:7` | **correct** |
| `impl-IMP-033.md` §2 table | `TWO_STRAY_OPENERS` obeyed 6 / abandoned **5** | **exact** (5) |
| `impl-IMP-033.md` §6.7 | "the author trap … caught this report … the report now reads `balanced=True, confidence \"high\"`" | plausible and a fair disclosure; a real hazard of this change and worth writing down |
| `docs/FEATURES.md` Z-244 (`:716`) | cites `markup.py:21` / `:48` / `:74` / `:181` | **three of four are now pointers to lines that say something else** — finding 3 |

**No documented number in this change is falsified.** Every count, timing, percentage and line
number I could check reproduced exactly, including the two the previous attempt got wrong.

---

## 10. Discipline

| File | Verdict |
|---|---|
| `analyzer/parse/markup.py` | **required.** `_FENCE` (`:40`), `MAX_RECOVERY_BYTES` (`:52`), `scan()` (`:93-150`), the one-abandoned-opener recovery (`:152-161`), the notes and demotion (`:163-187`). No dead code — `still_open` and `skipped` are both consumed; no debug leftovers. |
| `tests/test_parsers.py` | **required.** 12 tests, 10 fixtures; all substantive; §8 shows 10/12 fail on `98c95ff` and 3/12 on attempt 1. |
| `CLAUDE.md` | **required** — a parser contract belongs in the contract document. Two additions, both verified true (§9). |
| `.improve/FEATURES.md` | **required** — status, amended AC2, new AC4/AC5, `Notes`. `IN-PROGRESS` is correct for uncommitted work. |

- `git diff --stat 98c95ff` is exactly **4 files, +513 / −41**. No unrelated hunks.
- No `TODO` / `FIXME` / `XXX` / `HACK` / `print(` / `pdb` / `breakpoint` / `console.log` in any added
  line (grepped the `+` side of `git diff 98c95ff -U0`): none.
- No secrets in any added line (grepped `password|secret|token|api_key|passphrase`): none.
- No new dependencies: `markup.py` imports `bisect`, `re`, `typing` and the local `.` — unchanged.
- No writes into `vendor/`, `out/` or `.improve/artifacts/`: `git status --porcelain` on those paths
  is empty. The analyzer wrote only into `.improve/artifacts/`, which is gitignored.
- **`README.md` was NOT edited** — `git status --porcelain README.md` and
  `git diff --stat 98c95ff -- README.md` are both empty. **IMP-091 is untouched**, which is correct:
  the stray fence at `README.md:40` is a separate item, and closing it will move these numbers again.
- `docs/FEATURES.md`, `viewer/`, `tools/` untouched.

---

## 11. Hard rules — all pass

| Rule | Result |
|---|---|
| **stdlib only** | `markup.py` imports `bisect`, `re`, `typing`, `.`. No new dependency anywhere in the diff. |
| **Python 3.9** | everything below ran on **3.9.6**. `tuple[list[Floor], int, int, int]` at `:93` is a bare annotation, unevaluated under `from __future__ import annotations` (`:17`) — confirmed by import and by execution. Attempt 1's `frozenset[int]` is gone; `scan()` takes an `int`. |
| **`from __future__ import annotations`** | present at `markup.py:17`; `tests/test_parsers.py:3` already had it. |
| **`city.json` plaintext-safe under `--encrypt`** | built a scratch repo whose README carries a stray fence with `ZION_PASSPHRASE=… --encrypt` → exit 0. Grepping every file under the city for `Later heading`, `later heading`, `unterminated`, `MAX_RECOVERY_BYTES`, `read as markdown`, `still ends inside a fence` and the repo path: **no leaks**. The note carries a line number and no path, so `IMP-022`'s concern holds. |
| **`INDEX_COLUMNS` / `FLAG_*` / `SIGNALS` append-only, bit 31 reserved** | `emit.py`, `history.py` and `metrics.py` are not in the diff at all — 0 lines. Untouched. |
| **height is logical source lines, never bytes-on-disk** | still `logical_loc` → `height_for`; `markup.py` only changes *how* `logical` is counted, and the movement is bounded by the number of reclassified markers and disclosed. |
| **the analyzer never writes into the analyzed repo** | `git status --porcelain` shows the 4 modified files and the 2 untracked reports and nothing else. |

**Disclosure gap, unchanged and correctly disclosed.** `parse_error` reaches `FileMetrics` and then
nothing: grepping the built city for `unterminated code fence` / `still ends inside` / `read as
markdown` finds only `.improve/` source text copied in as `f/*.src`. `parseConfidence` over `d/*.json`
is 89 high / 34 medium / 6 low — the 6 lows are `brace.py` files, unrelated to this change, and the
count matches the prior verdict's 88/34/6 (+1 high, because this change added one file to the repo).
A viewer sees a badge, not a reason. Pre-existing, surfaced by the prior verdict, and disclosed by
attempt 2 (`impl §6.4`); `CLAUDE.md` was reworded so it no longer overstates it. **Not a finding
against this change**, but it is still the reason "disclosed, never silent" is only half true from a
user's point of view.

---

## 12. Findings

**PASS.** The parser change is correct, disclosed, linear, and tested non-vacuously; the six
substantive findings of the previous verdict are all closed and reproduced; the retracted invariant
has been replaced by one that is actually true. The remaining items are documentation and process,
and none of them requires touching the parser.

### Minor 1 — the two-stray-opener residual is disclosed but untracked

`analyzer/parse/markup.py:178-187` names the fence the reading still ends inside; `CLAUDE.md:126-128`
and the `FEATURES.md` `Notes` state the price; `tests/test_parsers.py:1210-1230` pins it. What is
missing is a backlog item: grep for the residual across both backlogs returns exactly one hit, the
sentence in this item's own `Notes`, and once this item is `DONE` that residual has no owner.
Measured cost (§3): for a file with two or more stray openers, every heading, every prose line and
the whole documentation count below the *second* opener. **Recommend adding a `NEEDS-HUMAN` or TODO
item ("abandon a bounded number of openers, and reword the fault so it is not a count of the
reading's own making") before marking IMP-033 DONE.**

### Minor 2 — `MAX_RECOVERY_BYTES` measures characters, and says bytes

`markup.py:158` tests `len(source) > MAX_RECOVERY_BYTES`, and `len()` of a `str` is characters.
Measured:

| source | characters | UTF-8 bytes | recovery skipped? |
|---|---:|---:|---|
| ASCII prose + a stray fence | 320,151 | 320,151 | no |
| accented prose + a stray fence | 400,104 | **763,814** | **yes** |

So the constant's name (`:52`, `:46`), `CLAUDE.md:122-123` ("`MAX_RECOVERY_BYTES` (400,000 bytes)")
and the user-visible message (`:169-171`, "source over MAX_RECOVERY_BYTES (400000)") all describe
bytes while the measurement is characters. The direction is conservative — a non-ASCII document is
cut *earlier* than the nominal budget, so it is not a safety hole — but a ~133 k-character markdown
file in any non-English language takes the old, defective reading. This is the same class of error
as the retracted invariant (a published statement that measurement contradicts), at 1/1000 the
scale and with a safe direction. **Fix: rename to `MAX_RECOVERY_CHARS`, or compare
`len(source.encode())`.**

### Minor 3 — `docs/FEATURES.md` Z-244's pointers are now false pointers

`docs/FEATURES.md:716` cites `analyzer/parse/markup.py:21` (`_ATX`, now `:29`), `:48`
(`if in_fence: continue`, now `:132`), `:74` (the unconditional `confidence="high"` stamp, which no
longer exists for markdown — it is now conditional on `balanced`) and `:181` (the `.txt` synthetic
floor, moved). Not editing it is **correct scope discipline**: it is a different backlog, its status
is pending (`:1986`, `—`), and implementing Z-244 re-derives the pointers from the tree. But three
of four are now pointers to lines that say something else, which is the same failure class the
previous verdict flagged, and **no item covers refreshing a `Where:` pointer** — `IMP-044` covers
wrong `done` labels only. **Recommend a one-line follow-up.**

### Noted, not a finding

- The residual `< 5.0 s` wall-clock assertion in the two-pass test (`:1274`). ~700× margin,
  secondary to the structural bound that carries the test.
- `MAX_RECOVERY_BYTES` as a concept is arguably needless complexity now that the loop is bounded —
  what it buys is that large files keep the old defective reading. It is declared, tested, and
  attempt 2 flags the judgement call itself (`impl §6.2`). I would keep it.
- The `parse_error` → artifact disclosure gap (§11). Pre-existing, disclosed, out of scope.

---

## 13. Commands run (all ≤ 10 min)

| Command | Result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_parsers.py' -q` | **`Ran 65 tests … OK`**, 1.45 s (53 + 12) |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **`Ran 487 tests … OK`**, 127.95 s — baseline 475, **+12**, nothing pre-existing broke |
| new test file vs `98c95ff` (`git archive` + copy, same command) | **`Ran 65 … FAILED (failures=9, errors=1)`** → 10 of 12 fail ✅ |
| new test file vs attempt 1's reconstructed parser | **`Ran 65 … FAILED (failures=3)`** → 3 of 12 fail; **30,729,600** fence matches vs 19,204 allowed ✅ |
| `python3 -m unittest discover -s tests -p 'test_walk.py' -q` | **`Ran 19 … OK`**, 3.8 s (IMP-001, shared walker) |
| `python3 -m unittest discover -s tests -p 'test_trade_and_clones.py' -q` | **`Ran 34 … OK`**, 7.8 s (IMP-032, shared metrics) |
| `python3 zion.py selftest --check` | exit **0** — 157 distinct / 200 call sites / 153 plain / 161 encrypted; 8/8 documentation gates `ok` |
| `python3 zion.py build . -o .improve/artifacts/verify-imp033` | exit **0** — 129 buildings, 21 districts, 8.9 MB, 5.05 s |
| `node tools/verify_city.mjs --city .improve/artifacts/verify-imp033 --out .improve/artifacts/shots-imp033` | exit **0** — 15 states, `statesRed` 0, `selfTest 153/153 complete=true ok=true`, `consoleErrors` 0, `pageErrors` 0 |
| `ZION_PASSPHRASE=… zion.py build <scratch> --encrypt` | exit **0**; no note, heading or path anywhere under the city |
| timing: 1.2k / 2.4k / 4.8k / 9.6k / 19.2k / 38.4k lines × three readers | §6 table |
| adversarial: 18 fixtures + 4,000-document fuzz on the invariant | 0 violations |
| accuracy: 7 hand-built + 20,000-document fuzz + 4,000-doc count scan + 8,000-doc residual scan | 0 errors within the reader's declared contract |
| corpus: 300 well-formed documents × both readers | §1 AC2 |
| blast radius: 34 markdown files × both readers over the same tree | 33 identical, `README.md` the only mover |

Pre-existing and unrelated (`REPO_PROFILE §8`): ~67 `ResourceWarning: unclosed file`; `test_cli.py`
hardcoded ports; `report --fail-on cycles` red on this repo. None appeared in the 487-test run.

---

## 14. What is genuinely good here, and should survive

- The recovery is **bounded by construction, not by a cap on a loop**: one abandoned opener, two
  passes, and the "exactly one" rule lives in the *type* of `scan`'s parameter rather than in a
  comment. That is what made findings 2 and 3 close together.
- The retracted invariant was not quietly deleted — it was replaced with the measurement that
  retracts it, in all three places, plus a test whose **name is the counterexample**
  (`test_the_recovery_moves_height_when_the_tail_carries_a_fence`, 6 against 4). Having done that
  once, this author has a demonstrated practice of not publishing an unmeasured rule, which is the
  thing the last attempt got wrong.
- The size cut is **declared in the user-visible note** rather than applied silently. A cut the
  reader cannot see is a measurement that found nothing; this one says so.
- The residual is stated in the note, in the docstring, in `CLAUDE.md`, in the backlog `Notes`, in
  the report's "still uncertain" section, **and pinned by a test that asserts the loss** — which is
  the opposite of attempt 1's habit. Only the backlog entry is missing.
- The `impl-IMP-033.md` §6 list of uncertainties is genuinely useful, and §6.7 — "the author trap
  is real and it caught this report" — is the kind of note a future maintainer needs, because this
  change makes a repository's own prose a fence-bearing surface.
- AC2's amendment quotes the wording it replaces and names the mechanism and the numbers, so the
  change of standard is auditable instead of convenient.
- `README.md` correctly left alone for IMP-091, with the note that closing it will move the numbers
  again.
