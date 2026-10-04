# verify-IMP-009 — "Stop clamping brace depth at zero so unbalanced source is reported"

**Verdict: PASS, conditional on three corrections.** The defect is genuinely fixed and the
retained clamp is correct — better evidenced than the item that asked for its removal. The
blast radius is zero. But the change introduces a **new false positive on Rust**, one new test
makes a factually false claim and does not pin what it says it pins, and the implementation
report's own numbers are wrong in two places.

* **Base:** `050e627` (HEAD; the change is uncommitted working-tree state).
* **Method:** independent harness in `/var/folders/.../T/kilo/imp009_corpus.py`, run against a
  `git worktree add --detach` of `050e627` and against the working tree. 66 inputs, whole
  `ParseResult` snapshotted key by key.

---

## 1. Criteria audit

| # | Acceptance criterion (verbatim from `git show 050e627:.improve/FEATURES.md`) | Verdict | Evidence |
|---|---|---|---|
| AC1 | "`brace.py` tracks a `negative_depth` flag and returns `balanced=False` plus a `parse_error` sentence naming the extra closing brace, following the pattern at :604-609" | **met** | field `brace.py:285`, init `:324`, count `:410-412`, verdict `:671-676`; the missing-`}` direction `:677-682` |
| AC2 | "A new `tests/test_parsers.py::UnbalancedBraceTests` parses a fixture with one deleted `}` and asserts `balanced is False` and a non-empty `parse_error`, while the balanced fixture still reports `balanced is True`" | **met** | class `tests/test_parsers.py:570`; deleted-`}` case `:662-677`; balanced case `:611-629` |
| AC3 | "Floor `end_line` values for the balanced fixture are byte-identical before and after the change (asserted against a pinned expectation in the test)" | **met** | pinned `[("Store","class",3,14,12,1),("run","function",16,18,3,0)]` at `:616-620`; independently reproduced identical on all 66 inputs (§3) |
| — | **Title:** "Stop clamping brace depth at zero" | **not met, and the premise is wrong** | §2 below |
| — | **Intent:** "every subsequent floor's `block_end` measures the wrong extent" | **disproved** | §2 — no extent moves on any input |

### The title is wrong and the spec should be amended

The spec's stated mechanism is factually incorrect, and its stated remedy is destructive.

1. **`block_end` is not corrupted by the clamp.** `brace.py:611-626` walks forward for the first
   line with `depth_of(line_no) <= base`, and `base` (`brace.py:588`) is the shallowest depth any
   declaration was found at. A constant offset cancels in that comparison. Measured on all 66
   inputs: un-clamping changes **no floor's `end_line`, `loc`, `complexity` or `truncated`** —
   on balanced or unbalanced files. The intent sentence is wrong.
2. **The clamp is load-bearing.** Un-clamping makes `base` negative and silently *deletes real
   floors*. Measured (`extra-mid`: `function a(){…}\n}\nfunction b(){…}\n`):

   ```
   clamped    floors ['a', 'b']        unclamped floors ['b']
   ```
   and on `class A {…}\n}\nclass B {…}\n` → `['B']`. This reproduces the implementer's
   measurement independently.

So the clamp was never the bug, and the item's premise was wrong. Keeping it is a **legitimate
fulfilment, not a change of goal**: AC1 — the only operative requirement — names the
`negative_depth` flag, not the clamp's removal, and AC1 is met literally, field name included.
**`FEATURES.md` `### IMP-009` should be retitled** to something like "Report unbalanced braces
without letting an unclamped depth delete correct floors", and its Intent sentence about
`block_end` extents should be corrected, since a future implementer reading the current text
would delete the clamp and lose floors with a test suite that will not stop them (§8).

## 2. Clamp-kept justification — verified

Confirmed by direct construction (`braces.py:410-412` is behaviourally identical to the old
`max(0, depth-1)` plus a counter, so the clamp genuinely is kept):

| source | clamped floors | un-clamped floors |
|---|---|---|
| `function first(){…}\n}\nfunction second(){…}` | `first(1-3), second(5-7)` | **`second(5-7)` — `first` deleted** |
| `class A { void m(){} }\n}\nclass B { void n(){} }` | `A(1-3), B(5-7)` | **`B(5-7)` — `A` deleted** |
| `function a(){…}\n}\nfunction b(){…}` (corpus) | `a(1-3), b(5-7)` | **`b(5-7)` — `a` deleted** |

**The kept clamp is justified.** Removing it is a net regression: it trades a *reported* fault
for a *silent deletion of correct floors*, which is strictly worse.

## 3. Blast radius — the important check — **PASS**

66 inputs: 31 brace-language files from this repo (including all of `viewer/js/` and
`vendor/three.module.js`), 4 inline `<script>` bodies, 2 half-truncated files, 20 generated
balanced samples (14 languages, nested classes, regex literals, `${…}`, braces in strings,
comment-only lines, deep nesting, minified), 6 generated unbalanced samples, 3 raw-string shapes.

Comparing the **entire** `ParseResult` between the pristine `050e627` worktree and the working tree:

```
inputs                                     66
changed                                     9
changed on any field other than
  balanced / confidence / parse_error        0
floors differ (name/kind/line/end_line/
  loc/complexity/depth/entry/truncated)     0
logical_loc differ                           0
comment_lines / doc_lines differ            0
class_count / abstract_count differ          0
imports / packages differ                    0
exceptions                                   0
```

All 9 changed inputs are genuinely unbalanced (6 generated + the 2 half-truncated files, which
are unbalanced by construction, + the Rust lifetime case in §4). **Zero false positives** across
the 31 real repo files and 20 generated balanced samples. **The blast-radius claim holds.**

**Discrepancy with the report.** `impl-IMP-009.md` §4 claims "6 changed" of 56 and specifically
that the two truncated files "changed 0". Measured: the truncated files **do** change (a
half-truncated file has unclosed `{` by definition). The direction of the error is conservative —
no balanced file was found changing — but the table understates the change's reach and the
`0` in the truncated row is wrong.

## 4. False positives — **one new class, on Rust**

29 constructed shapes per language, base vs. working tree. **New false positives (balanced file
reported unbalanced), all Rust:**

| source (balanced, correct Rust) | base | now |
|---|---|---|
| `fn f() -> &'static str {\n "x".to_string()\n}\nfn g() {}` | `True`/medium | **`False`/low** |
| `struct S<'a> {\n x: &'a str,\n}\nfn f() {}` | `True`/medium | **`False`/low** |
| `fn f() -> &'static str {\n let s = r#"a { b } c"#;\n s\n}` | `True`/medium | **`False`/low** |

**No false positive** for: js (strings, templates, `${…}`, `//`, `/* */`, regex `/[{}]/g`,
`/[/{}]/g`, minified, `1/2/3` division), tsx/JSX (`<div>{'}'}</div>`), java (text block, char
literal), go (backtick raw string), c (`'{'`), csharp (verbatim `"""…"""`, `$"…"`, char), php
(heredoc), kotlin (triple-quoted), scala (triple-quoted), swift (multi-line `"""`), python under
`hash_comments`, objc (`NSLog(@"a { b }")`), solidity, zig.

### New or pre-existing? **The regression is NEW; the cause is pre-existing — and the report's
diagnosis is wrong.**

`impl-IMP-009.md` §8.2 attributes it to **Rust raw strings** at `brace.py:196,391`. Measured, the
raw string is masked *correctly*: `let s = r#"a { b"#;` on a line with no apostrophe leaves
`(negative_depth, final) == (0, 0)` and reports `balanced=True`, because the `"` after `r#`
opens a normal string and the closing `"` masks the braces.

The real trigger is the **Rust lifetime apostrophe**. `_scan_quoted` (`brace.py:191`) treats `'`
as a string opener (`STRING_QUOTES` at `:33`), and a `'`-string cannot span lines, so it runs to
end of line — **masking the `{` on that line**:

```
fn f() -> &'static str {      <- `'static str {` is consumed as a string
    1
}                              <- this `}` now has nothing open -> negative_depth = 1
```

`-> &'static str {` is one of the most common signatures in Rust. Every such building in any
Rust repository will now be labelled `low` confidence with a "closing brace(s) with no partner"
note. `struct S<'a> { x: &'a str, }` does the same via two lifetimes.

**Does it need a fix here?** No — a per-language lifetime rule is out of scope and this repo has
no `.rs` file, so no test corpus here would have caught it. **But it must be raised as a new,
high-priority item** ("treat `'ident` as a Rust lifetime, not a string opener"), and the IMP-009
report's §8.2 should be corrected, because the diagnosis it records would send the next
implementer after raw strings and find nothing.

Note the change also makes a pre-existing mask gap *louder*: pre-change this file measured
`balanced=True`/medium while its depths were wrong; now it is correctly-labelled-wrong. The
label is wrong, but it is no longer silent.

## 5. The corrected fixture — **genuinely malformed**

`BraceScannerTests::test_one_capped_floor_does_not_demote_the_others` built
`function unclosed() {` + a 2010-line tail with **no closing brace**. Measured both fixtures:

| | floors | `balanced` | `confidence` |
|---|---|---|---|
| old fixture | `ok(1-3), firstOk(4-6), unclosed(7-2007, loc 2001, truncated)` | `False` | `low` |
| new fixture (one `}` appended) | **identical** | `True` | `medium` |

Every floor name, line, `end_line`, `loc` and `truncated` flag is byte-identical; the
`"1 of 3 floors hit FLOOR_SPAN_CAP (2000 lines)"` note is preserved (172 chars, under the
`:200` cap at `brace.py:695`); and `confidence` returns to `medium`, which is what the test is
*about* (a partial cap must not condemn). The old fixture was truly unbalanced, and fixing it by
adding the missing brace — rather than by relaxing `confidence == "medium"` to accept `low` —
preserves the test's original intent. **This is an honest correction, not a fixture bent to fit.**

The second existing test touched (`test_unbalanced_braces_bound_the_floor_scan_and_drop_confidence`,
`:402-408`) only gains two assertions on a fixture that already used 2501 unclosed `{`. Honest.

## 6. Is the signal visible to a reader? — **Half**

* `confidence` **is** visible. Built `.improve/artifacts/verify-imp009`: 158 buildings, all carry
  `parseConfidence` in `d/*.json` (118 high / 34 medium / 6 low — the 6 are `.gitignore`,
  `PROGRESS.log`, `START_SHA`, a workflow yml, a fixture `.gitignore`, `three.LICENSE.txt`).
  Rendered at `viewer/js/inspector.js:827-828` and `viewer/js/interior.js:459-460`.
* `parse_error` **is not visible anywhere.** Carried to `metrics.py:704`, dropped at
  `emit.py:2336-2337`. Measured: **0 of 158** emitted buildings carry any `parse_error` key, and
  `grep -rn parse_error analyzer/ viewer/js/` finds no reader. Confirmed the implementer's finding.
* `balanced` is read by **nothing** in `analyzer/` or `zion.py` (`grep -rn "\.balanced"` → no hits).
* `zion report` (markdown/JSON) ignores both `parse_confidence` and `parse_error`.

**Consequence.** An unbalanced file reaches a reader as a badge reading *"low confidence — floors
come from a heuristic parser for this language: treat names and counts as approximate"* — which is
**byte-identical** to what a capped-floor file or an unterminated-literal file already shows. The
reader learns the plan is a guess; the reader never learns the file is malformed, and never learns
*which way*. So the item's intent — "unbalanced source is reported" — is delivered to the metrics
record and to tests, **not to the product**. That is a real shortfall against the item's own
framing, though the correct fix (emit `parseError` into `d/*.json` and render it) is a schema
addition and properly a separate item. I agree with the implementer that it should be one.

## 7. "How far out" — **acceptable**

The note reports direction and the count of the fault found (`1 closing brace(s) with no partner` /
`3 opening brace(s) never closed`). With a clamped walk the walk cannot attribute a deficit to a
line, and the verdict is boolean, so "1 extra `}` *and* 1 missing `{`" collapses to the extra
brace alone — incomplete, not wrong, and the note says which way the *first* fault lies. A raw
delta counter would be three lines of state and would still be a single global number. Acceptable
as a stated limitation; cheap to improve later if a reader ever needs it.

## 8. Tests — non-vacuous, but one of them lies about what it pins

`tests/test_parsers.py::UnbalancedBraceTests`, `:570-733`, 6 methods.

**Non-vacuity confirmed.** Reverting `analyzer/parse/brace.py` to `050e627` and running
`test_parsers.py`:

```
Ran 75 tests ... FAILED (failures=4, errors=2)
ERROR: test_a_balanced_file_is_unchanged                        (AttributeError: negative_depth)
ERROR: test_an_unbalanced_brace_in_a_literal_or_comment_is_not_counted
FAIL:  test_a_missing_closing_brace_is_reported
FAIL:  test_an_extra_closing_brace_before_any_declaration_is_reported
FAIL:  test_an_extra_closing_brace_is_reported
FAIL:  test_unbalanced_braces_bound_the_floor_scan_and_drop_confidence
```
Exactly as claimed. Removing **only** the new verdict block (keeping the counters) gives 4
failures — the four negative-direction tests — also as claimed.

**False-positive guards cover both directions.** `test_…_in_a_literal_or_comment_…` (`:679-709`)
puts `'}'`, `"{"`, `` `}` ``, `` `${1}` ``, `// }`, `/* { */` and `/[{}]/g` in one balanced file
and asserts `balanced is True`, `parse_error == ""`, `confidence == "medium"`, **and
`(negative_depth, final) == (0, 0)`** — both directions explicitly. `test_…_every_brace_language…`
(`:710-733`) adds seven languages with an extra `}` in a comment. Good.

### Defect: `test_an_extra_closing_brace_before_any_declaration_is_reported` does not pin the clamp

`tests/test_parsers.py:648-660` claims *"With depth unclamped this stray `}` would make `base` -1
and drop `Store` and `run` from the floor plan altogether"* and *"Pins the decision to keep the
clamp, so a future 'simplification' of §2 has to break this test on purpose."*

**Both claims are false, measured.** Its fixture is `"}" + BALANCED`, i.e. the stray brace is on
line 1, *before* any declaration. With the clamp removed, `depth` goes to `-1`, but the following
`class Store`/`function run` still land at depth `0`, so `base` stays `0`:

```
clamped    [('Store', 4, 15), ('run', 17, 19)]
unclamped  [('Store', 4, 15), ('run', 17, 19)]     identical
```

Worse, I **removed the clamp outright and the whole `test_parsers.py` suite still passed —
75 tests, OK.** So nothing in the suite prevents the deletion the report says is pinned. (The
report's own §2 example — one stray `}` *after* `class Store` — is the shape that does lose a
floor; the test uses a different, harmless shape.)

A test that actually pins the decision must put the stray `}` **after a closed floor**:
`BALANCED + "}\n"` on the `extra-mid` shape, where floor `a` is lost without the clamp.

**Stability:** `test_parsers.py` → `Ran 75 tests … OK` (base 69), twice, plus a third run under
the un-clamped variant. Stable.

## 9. Discipline — **PASS**

| file | required? |
|---|---|
| `analyzer/parse/brace.py` | yes — the fix |
| `tests/test_parsers.py` | yes — AC2, AC3, plus the fixture correction |
| `README.md:1263`, `README.md:1581`, `CLAUDE.md:44` | yes — `563`→`569`, required by `tests/test_docs.py::DocumentedNumbersTests` and gated by `selftest --check`; verified the old number no longer passes |
| `.improve/reports/impl-IMP-009.md` | yes — the report |

No creep. No `TODO`/`FIXME`/`print(`/`console.log`/debug leftovers in the added lines. No secrets.
No mass reformatting (7 hunks in `brace.py`, all in the strip/verdict regions). Nothing written into
`vendor/`, `out/` or `.improve/artifacts/` by the change (`verify-imp009/` is the build I ran).
**IMP-021 and IMP-147 untouched:** the diff does not touch `_RE_METHOD_FORM` (`brace.py:82`),
`_RE_ABSTRACT_DECL` (`:533`) or `_RE_PURE_VIRTUAL` (`:537`).

## 10. Hard rules — **PASS**

* **stdlib only** — no new import; `re`, `typing` only. PASS.
* **Python 3.9** — `from __future__ import annotations` already present (`:29`); the change adds two
  annotated `NamedTuple` fields and f-strings. No `match`, no runtime `X | Y`. PASS.
* **height is logical source lines** — `logical_loc` identical on all 66 inputs; nothing touches
  height derivation. PASS.
* **analyzer never writes into the analyzed repo** — unchanged; my build wrote only to
  `.improve/artifacts/verify-imp009`. PASS.
* **`city.json` plaintext-safe under `--encrypt`** — no schema change, no `INDEX_COLUMNS` /
  `FLAG_*` / `SIGNALS` occurrence anywhere in the diff (grep count 0), so the encrypt path and the
  reserved bit 31 are structurally unaffected. PASS.
* **`INDEX_COLUMNS` / `FLAG_*` / `SIGNALS` append-only** — untouched. PASS.

## 11. Runs (all ≤ 10 min)

| command | result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_parsers.py' -q` | **Ran 75 … OK** (base 69) |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` (base worktree, `050e627`) | **Ran 563 … OK**, 155.0 s |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` (working tree) | **Ran 569 … OK**, 177.4 s |
| `test_emit.py` / `test_walk.py` / `test_third_layer.py` / `test_gitmeta.py` / `test_docs.py` | **OK** each |
| `python3 zion.py selftest --check` | 7 documentation checks **ok** |
| `python3 zion.py build . -o .improve/artifacts/verify-imp009` | exit 0 · 158 buildings · 9.9 MB · 6.6 s |

Baseline 563 → 569 reproduced independently.

## 12. Required before this item is closed

1. **Amend `.improve/FEATURES.md` `### IMP-009`** — retitle (the clamp stays) and correct the
   Intent sentence claiming `block_end` extents are corrupted; that is disproved and will mislead
   the next implementer.
2. **Fix `tests/test_parsers.py:648-660`** — the docstring is false and the test does not pin the
   clamp. Move the stray `}` to *after* a closed floor so removing the clamp actually fails, or
   delete the pinning claim.
3. **Open a follow-up item for the Rust lifetime gap** (`'static` / `'a` treated as a string
   opener at `brace.py:33,191,392`) — a **new** false positive introduced by this change, common in
   real Rust. Correct `impl-IMP-009.md` §8.2, which misattributes it to raw strings.
4. Correct `impl-IMP-009.md` §4: the truncated-file row should read `2 changed`, not `0`.

Agreed and correctly deferred: exporting `parse_error` into `city.json` / the viewer is a schema
addition and belongs in its own item.