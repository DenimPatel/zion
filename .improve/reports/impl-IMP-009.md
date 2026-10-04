# IMP-009 — report unbalanced braces without un-clamping depth

**Status:** implemented, uncommitted, unverified by anyone but me.
**Category:** correctness · **Type:** bug-fix · **Scope:** `analyzer/parse/brace.py` and its tests.
**Baseline:** `563` tests green → **`571`** (`563` + 8 methods: 6 from attempt 1, 2 added here).
**Attempt 2** was driven by `verify-IMP-009.md`, which upheld the reporting, the kept clamp and
the fixture correction, and rejected four things in attempt 1: a new Rust false positive, a
false docstring, two wrong numbers, and an unpinned decision. All four are fixed below.

---

## 1. The correct claim — what this item actually was

The item is titled *"Stop clamping brace depth at zero so unbalanced source is reported"* and
its Intent says a stray `}` made *"every subsequent floor's `block_end` measure the wrong
extent"*. **Both are wrong, and the shipped behaviour contradicts the title on purpose.**

1. **The clamp was never the bug, and no floor extent ever moves.** Every use of depth in this
   module is a comparison against `base` (`brace.py:610`), the shallowest depth any declaration
   was found at: `offer()` records `depth_of(line_no)` per candidate and the floor loop keeps
   only `depth == base` (`brace.py:666-667`); `block_end()` walks forward for the first line
   with `depth_of(line_no) <= base` (`brace.py:612-626`). A constant offset cancels in both. §4
   measures that on 1307 inputs: un-clamping moves **no** floor's `end_line`, `loc`,
   `complexity`, `depth` or `truncated`, on balanced or unbalanced files. The Intent sentence
   is disproved.
2. **Un-clamping deletes real floors.** A `}` sitting *between* two declarations drags `base`
   to -1, and the declaration above the dip is then not at `base` and is dropped — silently,
   with no note. Measured: `['Store', 'run']` → `['run']`. That trades a **reported** fault for
   a **silent** deletion of correct floors, which is strictly worse.
3. **The real defect was that the imbalance was invisible.** `ParseResult.balanced` meant only
   "no unterminated literal", so a file with a stray `}` read as `balanced=True` at
   `confidence="medium"` — the same verdict a correct file gets. Nothing anywhere recorded it.

**So: the clamp is retained, and that is the correct outcome, not a deviation.** AC1, the only
operative acceptance criterion, names the `negative_depth` flag and the `balanced=False` /
`parse_error` verdict — field name included — and does not ask for the clamp's removal. The
fault is read off the walk instead of by removing the clamp, which costs the clamp nothing:
`negative_depth` counts each `}` seen at depth 0 (exactly the decrements the old
`max(0, depth - 1)` discarded) and `final` is the depth at end of file. Either non-zero means
the masked brace counts do not balance.

`FEATURES.md`'s `### IMP-009` title and Intent should be amended to match; the orchestrator owns
that file and I have not touched it.

## 2. Files changed

| file | change |
|---|---|
| `analyzer/parse/brace.py` | attempt 1: `_strip` records `negative_depth`/`final`; `parse_brace` turns either into `balanced=False`, `confidence="low"` and a `parse_error` sentence. Attempt 2: `_is_rust_lifetime` (`:277-306`) keeps a Rust lifetime from being read as a string opener, applied at `:429`. |
| `tests/test_parsers.py` | attempt 1: `UnbalancedBraceTests` (6 methods), one existing fixture made balanced, two assertions added to another. Attempt 2: one false docstring corrected (`:648-663`), two methods added (`:665-692` clamp pin, `:694-748` Rust lifetime). |
| `README.md:1263`, `README.md:1581`, `CLAUDE.md:44` | suite size `569` → `571`, required by `tests/test_docs.py::DocumentedNumbersTests` and gated by `selftest --check`. |
| `.improve/reports/impl-IMP-009.md` | this file (overwrites attempt 1). |

Nothing else: no `INDEX_COLUMNS`/`FLAG_*`/`SIGNALS` edit, no schema or CLI change, no
reformatting (10 hunks in `brace.py`, all in the module docstring, the new helper, the quote
guard, the clamp and the verdict), no edit inside `vendor/`, `out/` or `.improve/artifacts/`
(`verify-imp009/` is the build I ran). Nothing committed, nothing pushed.

## 3. Correction 1 — the Rust false positive (attempt 1 misdiagnosed this)

**Attempt 1's §8.2 blamed Rust raw strings at `brace.py:196,391`. That was wrong.** The raw
string masks correctly: `let s = r#"a { b } c"#;` on a line with no apostrophe leaves
`(negative_depth, final) == (0, 0)` and reports `balanced=True`, because the `"` after `r#`
opens a normal string and the closing `"` masks the braces.

**The real cause is the lifetime apostrophe.** `STRING_QUOTES` (`brace.py:33`) includes `'`, and
a `'`-string cannot span lines, so `_scan_quoted` (`:191`) runs to end of line. In
`fn f() -> &'static str {` that consumes `'static str {` — the `{` included — so the matching
`}` arrives with nothing open:

```
fn f() -> &'static str {      <- `'static str {` consumed as a string; depth stays 0
    "x".to_string()
}                             <- nothing open -> negative_depth = 1 -> balanced=False, low
```

`-> &'static str` and `struct S<'a>` are among the commonest signatures in Rust, so this
condemned a large share of correct Rust files. `struct S<'a> { x: &'a str }` does it twice.
The mechanism is pre-existing; **making it a false positive is new** — before the unbalanced
verdict existed the same bad depths went unreported.

### The fix

`_is_rust_lifetime(source, i, n)` (`:277-306`) decides whether a `'` opens a literal or a
lifetime, and the guard at `:429` skips the string branch when it is a lifetime, so the line is
read as ordinary code and the `{` is counted. Rust has no multi-character `'` string: the only
literals are `'a'`, `'\n'`, `'\''` and `'\u{1F600}'`, so the test is "does this `'` close as one
of those". The brace-bearing forms `'{'` and `'}'` close at `i + 2` and are masked as before, so
the fix cannot make the test pass by accident on a file that really is unbalanced.

Measured after the fix:

| source | before | after |
|---|---|---|
| `fn f() -> &'static str {` + `}` + `fn g() {}` | `False`/low | **`True`/medium**, floors `f(1-3)`, `g(4-4)` |
| `struct S<'a> { x: &'a str, }` + `fn f() {}` | `False`/low | **`True`/medium** |
| `fn f() -> &'static str { let s = r#"a { b } c"#; s }` | `False`/low | **`True`/medium** |
| `fn f<'a, 'b>(…) -> &'static str { … }` | `False`/low | **`True`/medium** |
| `impl<'a> fmt::Display for S<'a> { … }` | `False`/low | **`True`/medium** |
| `fn f() -> char { let c = '}'; c }` | `True`/medium | `True`/medium |
| `fn f() -> char { let c = '\u{7FFF}'; c }` | `True`/medium | `True`/medium |
| `fn f() { // don't count this { … }` | `True`/medium | `True`/medium |
| `fn f() { 1 } }` (a **real** extra `}`) | `True`/medium | `False`/low — still reported |
| `fn f() -> &'static str { "x" } fn g() {}` (a **real** missing `}`) | `True`/medium | `False`/low — still reported |

### The same mechanism in other languages — checked, and it is Rust-only

`BRACE_EXTS` (`analyzer/parse/__init__.py:149-153`) is what reaches this scanner, so the
question is which of its languages spell anything with `'`.

* **VB/Pascal, shell, SQL, Elixir** are not in `BRACE_EXTS` at all and never reach
  `parse_brace`, so their quoting conventions cannot cause this. (`.py`/`.sh` can be passed to
  `parse_brace` directly, which the corpus does, and neither has an identifier-spelled-with-`'`
  construct.)
* **`'` in every other brace language opens a real string or character literal** — js/ts, c,
  cpp, csharp, java, kotlin, scala, swift, php, dart, go, groovy, solidity, zig, objectivec —
  so no rule may be applied to them. The C++14 digit separator `1'000'000` is the one
  non-literal `'` among them; it pairs with the next `'` on the line and masks digits, which
  carry no braces, so it is harmless (measured: `int f() { return 1'000'000; }` → balanced).
* Measured across all 17 languages with an apostrophe-shaped construct in each (a `don't`
  string, a `// don't` comment, a `'}'` char literal, a `'static` lifetime for Rust) and an
  extra brace of the opposite direction in a comment or a literal: **zero false positives**,
  `(negative_depth, final) == (0, 0)` on every one.

## 4. Correction 2 — the clamp decision is now pinned by a test

Attempt 1 claimed `test_an_extra_closing_brace_before_any_declaration_is_reported` pinned the
clamp. It did not, and neither did anything else: with the clamp removed outright, all 75
parser tests still passed. The fixture was `"}" + BALANCED` — the dip is at the very top, so the
declarations that follow still land at depth 0, `base` stays 0, and both floors survive either
way. **The verifier was right; measured independently.**

`test_an_extra_closing_brace_between_floors_does_not_delete_the_earlier_one`
(`tests/test_parsers.py:665-692`) uses the shape that does lose a floor: `BALANCED` with the
stray `}` inserted **after** `Store`'s closing brace, so `run` sits below the dip.

```
clamped      floors [Store(3-14), run(17-19)]   note: 1 closing brace(s) with no partner
un-clamped   floors [run(17-19)]                Store deleted, silently
             note: "-1 opening brace(s) never closed"  (negative_depth is 0, so the
                                                            extra-brace note is gone too)
```

The floor list is asserted first, so when the clamp is removed the failure message *is* the
silent deletion. Load-bearing proof, measured:

* clamp removed (`if depth:` → `if True:`) → `Ran 77 tests … FAILED (failures=4)`;
* the new method is one of the four, and its first assertion is the missing `Store`;
* lifetime guard removed → `FAILED (failures=1)`, the Rust test;
* both restored → `Ran 77 tests … OK`.

## 5. Correction 3 — the false docstring, corrected

`tests/test_parsers.py:648-660` (attempt 1) claimed *"With depth unclamped this stray `}` would
make `base` -1 and drop `Store` and `run` from the floor plan altogether"* and *"Pins the
decision to keep the clamp, so a future 'simplification' of §2 has to break this test on
purpose."* Both false. The docstring now says what the test actually pins — that a `}` with no
partner is **reported**, and that this particular shape is harmless to the floor plan either
way because the dip is above every declaration — and explicitly disclaims the pinning claim
with the measurement that falsified it. A `negative_depth == 1` assertion was added, since that
counter is what this shape is really about. The pinning claim now lives where it is true (§4).

## 6. Blast radius, re-measured (and attempt 1's truncated row was wrong)

Harness outside the repo (`…/T/kilo/imp009_corpus.py`): every input is snapshotted key by key
— `logical_loc`, `physical` line count, per floor `[name, kind, line, end_line, loc, depth,
complexity, is_entrypoint, truncated]`, `comment_lines`, `doc_lines`, `confidence`,
`parse_error`, `balanced`, `imports`, `packages`, `class_count`, `abstract_count`,
`debt_markers`, `language` — and the whole snapshot is compared between a detached worktree at
`050e627` and the working tree (`…/T/kilo/imp009_cmp.py`).

**1307 inputs, 49 changed:**

| group | n | changed |
|---|---|---|
| every brace-language file in this repository, incl. `vendor/three.module.js` and the `.improve/artifacts` cities | 1212 | **0** |
| generated **balanced** samples — all 17 brace languages, plus Rust lifetimes, a C++ raw string, a Java text block, a Go backtick raw string, a C# verbatim string, Kotlin/Swift triple-quoted, a PHP heredoc, deep nesting, regex literals, `${…}`, an IIFE wrapper, `1'000'000` | 37 | **3** — all three `.rs`, **floors only**, verdict `True`/`medium` in both (see below) |
| inline `<script>` bodies lifted from `viewer/*.html` (the `markup.py:265-290` path) | 4 | **0** |
| raw-string / literal shapes (Rust `r#"…"#`, C++ `R"tag(…)tag"`, C, js regex) | 4 | **1** — the `.rs`, floors only |
| **the two largest files truncated to half a file** | 2 | **2** |
| generated **unbalanced** samples (extra `}` at EOF / mid-file / line 1 / after a nested block; missing `}` at EOF / mid-file; two Rust shapes), each parsed as js, rs, cpp, java, go and py | 48 | **43** |

```
inputs                                          1307
changed                                           49
changed on a field other than
  balanced / confidence / parse_error             6   (all .rs, all `floors` — below)
logical_loc differs                               0
comment_lines / doc_lines differ                 0
class_count / abstract_count / debt_markers       0
imports / packages differ                         0
language differs                                  0
```

**Attempt 1's §4 said the two truncated files "changed 0". They change 2 — both of them.** A
half-truncated file has an unclosed `{` by definition; both move `True`/`medium` →
`False`/`low` with the note `unbalanced braces: 2 opening brace(s) never closed`. The verifier
measured this independently; I reproduce it. Attempt 1 also under-counted the corpus as 56
inputs; this is 1307, of which 1212 are real files.

**The only non-verdict movement in the whole run is 6 Rust floor lists, and every one of them
moves toward the truth.** Because the lifetime was eating the `{`, the depths were wrong before:

| input | base floors | now | verdict |
|---|---|---|---|
| `fn f() -> &'static str {` + `}` + `fn g() {}` | `f(1-1)`, `g(4-4)` | `f(1-3)`, `g(4-4)` | `True`/medium → `True`/medium |
| `struct S<'a> { x: &'a str, }` | `S(1-1)` | `S(1-3)` | unchanged |
| `fn f<'a,'b>(a: &'a str, b: &'b str) -> &'a str { a }` | `f(1-1)` | `f(1-7)` | unchanged |
| `r#"a { b } c"#` in a `&'static str` body | `f(1-1)` | `f(1-4)` | unchanged |
| the same with `fn f() {`'s `}` deleted | `f(1-1)`, `g(3-3)` | `f(1-3)` only | `True`/medium → **`False`/low** |
| the same with an extra `}` | `f(1-1)`, `g(5-5)` | `f(1-3)`, `g(5-5)` | `True`/medium → **`False`/low** |

A floor's `end_line` now reaches the line its real closing brace is on, and in the
missing-brace case `g` correctly stops being a top-level floor because it is inside `f`, which
never closes. That is the defect being fixed, not a regression: no `.rs` file exists in this
repository, so this movement is invisible to `zion build .` here and only shows up on Rust input
from another repository.

## 7. How "reported" is expressed — and the limitation that stops short of the reader

Through the three fields this parser already has (`analyzer/parse/__init__.py:72-82`), in the
same place and style as the unterminated-literal demotion:

| field | extra `}` | missing `}` |
|---|---|---|
| `balanced` | `False` | `False` |
| `confidence` | `"low"` | `"low"` |
| `parse_error` | `unbalanced braces: N closing brace(s) with no partner; depth is clamped, so every depth after it is approximate` | `unbalanced braces: N opening brace(s) never closed; the file ends N level(s) deep` |

Notes are appended in order, joined with `"; "` and truncated at 200 characters
(`brace.py:733`), the contract every other note here obeys. `balanced` is `False` *and*
`confidence` is `low` because they are two claims: `balanced` documents whether the file was
read whole, and `confidence` is the demotion that reaches a published city.

### Limitation, stated rather than left implicit

Measured on the build I ran (`.improve/artifacts/verify-imp009`, 159 buildings):

* `confidence` **is** emitted and **is** shown — `parseConfidence` on all 159 building records
  (119 high / 34 medium / 6 low), rendered at `viewer/js/inspector.js:827-828` and
  `viewer/js/interior.js:459-460`.
* `parse_error` reaches **0 of 159**. It is carried to `analyzer/metrics.py:704` and dropped at
  `analyzer/emit.py:2336-2337`, which exports `conf`/`parseConfidence` only; `"parseError"`
  appears nowhere in `d/*.json`, `f/*.json` or `city.json`, and no module or `.js` file reads it.
* `balanced` is read by **nothing** — `grep -rn "\.balanced"` over `analyzer/`, `zion.py` and
  `viewer/js/` has no hit outside `analyzer/parse/`.
* `zion report` reads neither `parse_confidence` nor `parse_error`.

**So the fault is not communicated to a reader, only ranked.** An unbalanced file reaches
someone as a badge reading *"low confidence — floors come from a heuristic parser for this
language: treat names and counts as approximate"* (`inspector.js:828`), which is **byte-identical**
to what a capped-floor file, an unterminated-literal file and a python-AST-error file already
show. The reader learns the plan is a guess; the reader never learns the file is malformed, and
never learns *which way*. The item's framing — "unbalanced source is reported" — is delivered
to the metrics record and to the tests, not to the product. The fix (emit `parseError` into
`d/<id>.json`, render it beside the badge, and give `report` a section) is a schema addition
plus a viewer change and belongs in its own item. **Tracked as a follow-up, not claimed as done.**

## 8. The tests, and what each one pins

`tests/test_parsers.py::UnbalancedBraceTests`, 8 methods over an 18-line balanced JS fixture
whose floors, extents, `loc`, `complexity` and `logical_loc` are pinned.

1. **`test_a_balanced_file_is_unchanged`** — the yardstick: `[("Store","class",3,14,12,1),
   ("run","function",16,18,3,0)]`, `confidence="medium"`, `parse_error == ""`, and
   `(negative_depth, final) == (0, 0)`. Acceptance criterion 3 as an executable statement.
2. **`test_an_extra_closing_brace_is_reported`** — the fixture plus one `}`: `balanced is False`,
   `confidence == "low"`, the note names a closing brace with no partner,
   `negative_depth == 1`, and both floors still come back with identical extents.
3. **`test_an_extra_closing_brace_before_any_declaration_is_reported`** — a stray `}` on line 1.
   Report is asserted; the **clamp-pinning claim has been removed from the docstring** (§5) and
   `negative_depth == 1` asserted in its place.
4. **`test_an_extra_closing_brace_between_floors_does_not_delete_the_earlier_one`** — new.
   The pin: floor list asserted first, so un-clamping fails on the deletion (§4).
5. **`test_a_missing_closing_brace_is_reported`** — `run`'s `}` deleted: the note names an
   opening brace that never closed, `final == 1`, and `run`'s span reaches the last line. The
   opposite direction never touched the clamp, so this is the half of the defect that was silent
   for a different reason.
6. **`test_an_unbalanced_brace_in_a_literal_or_comment_is_not_counted`** — `'}'`, `"{"`, `` `}` ``,
   `` `${1}` ``, `// }`, `/* { */` and `/[{}]/g` in one balanced file must leave
   `balanced is True`, `parse_error == ""`, `confidence == "medium"`, one floor at 8-10 and
   `(negative_depth, final) == (0, 0)`. Both directions asserted.
7. **`test_a_balanced_file_in_every_brace_language_is_not_condemned`** — seven languages, each
   balanced, each carrying an unbalanced brace of the *other* direction in a comment or literal.
8. **`test_a_rust_lifetime_is_not_a_string_opener`** — new. The exact shape
   `fn f() -> &'static str {`, then `struct S<'a>`, `fn longest<'a, 'b>`, `impl<'a>`, a `'}'`
   char literal, a `'\n'` literal, a `'\u{7FFF}'` literal and an apostrophe inside a `//` comment
   — all must stay `balanced` with an empty note — then the two *real* imbalance directions must
   still be reported. One test, both directions.

### Two existing tests touched (attempt 1), and they were honest

* `BraceScannerTests::test_one_capped_floor_does_not_demote_the_others` (`:535`) built its
  fixture with `function unclosed() {` and a 2010-line tail and **no closing brace** — a
  genuinely malformed file, which now correctly reports `low`/`balanced=False`. The test is about
  `FLOOR_SPAN_CAP`, so the fixture gained the brace that closes `unclosed()`. Because the
  closing line is past the cap, every existing assertion is unchanged (`unclosed` is still
  `truncated` with the same `end_line` and `loc`) and the floor data is byte-identical to what
  it was — independently confirmed by the verifier. `confidence == "medium"` is again the truth
  the test means. One assertion added: `assertTrue(result.balanced)`.
* `BraceScannerTests::test_unbalanced_braces_bound_the_floor_scan_and_drop_confidence` (`:387`)
  uses a source with no closing brace at all. It already asserted `low`; two assertions added
  (`assertFalse(result.balanced)`, `assertIn("never closed", …)`).

No existing test was weakened or removed.

## 9. Runs (all ≤ 10 min)

| command | result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_parsers.py' -q` | **Ran 77 tests … OK** (base 69) |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **Ran 571 tests in 149.4 s … OK** (baseline 569 for this item, 563 at `050e627`) |
| `python3 zion.py selftest --check` | exit 0 · 8 documentation checks `ok` |
| `python3 zion.py build . -o .improve/artifacts/verify-imp009` | exit 0 · 159 buildings / 22 districts · 10.0 MB · 6.1 s |
| clamp removed | `Ran 77 … FAILED (failures=4)` — the new pin is one of them |
| lifetime guard removed | `Ran 77 … FAILED (failures=1)` |
| `fn f() -> &'static str {` … | `balanced=True`, `confidence=medium`, `parse_error=""`, floors `f(1-3)`, `g(4-4)` |

## 10. Other findings — reported, not fixed

1. **`parse_error` never reaches the published city.** §7. Follow-up item.
2. **`_strip`'s docstring overstates the masking.** `:325-327` says strings are "replaced by
   spaces"; the `STRING_QUOTES` branch appends nothing at all for a quoted literal, so column
   offsets after a string on the same line no longer line up with the source. Harmless today
   (declaration patterns are `^\s*`-anchored and matched per line; complexity is per line), and
   the new lifetime path is on the *other* side of that — it appends the characters, so offsets
   do line up — but the comment is still wrong.
3. **Dead `hash_comments` branch.** `:352` lists `"python"` and `"r"`, but `BRACE_EXTS` never
   dispatches `.py`/`.r` to `parse_brace`. Reachable only from a direct call, as this corpus
   does. Not removed: harmless, and `markup.py`'s callers may grow.
4. **`markup.py:273-278` still swallows a `parse_brace` failure** with `except Exception:
   continue` and records no fault — recon `H9`, out of scope, untouched.
5. `_RE_ABSTRACT_DECL`, `_RE_PURE_VIRTUAL` (IMP-021/IMP-147) and the `_RE_METHOD_FORM`
   modifier chain are **untouched**, as instructed.
6. **A Rust lifetime rule is a narrow rule.** `_is_rust_lifetime` decides literal-vs-lifetime
   from the shape of the closing quote alone, because a byte scanner has no Rust grammar. It
   cannot be wrong for well-formed Rust `'a'`, `'\n'`, `'\''` or `'\u{…}'`; on a *malformed*
   literal it may prefer the lifetime reading, which leaves a stray `'` in the masked output
   rather than swallowing the line. That is the same kind of guess the rest of this module makes
   and it is `confidence="medium"`-grade by construction.

## 11. Uncertain / not done

* **The clamp stays, and the item's title says otherwise.** If the coordinator nonetheless wants
  it removed, the cost is now measured and pinned: `['Store', 'run']` → `['run']` on a stray
  `}` between two declarations, plus the note degenerating to `-1 opening brace(s) never
  closed`, and `test_an_extra_closing_brace_between_floors_does_not_delete_the_earlier_one` must
  be deleted for the suite to go green. That is a deliberate act, not a simplification.
* **The reader still cannot tell *why*.** §7. This is the item's largest remaining shortfall and
  it is not fixable inside this item's blast radius.
* **Clamped depths mean the note cannot say how far the file is *out*, only which way.** One
  extra `}` *and* one missing `{` collapses to the closing brace alone (`final` returns to 0).
  Incomplete, not wrong, and the note says which way the *first* fault lies. A raw delta counter
  would be three lines of state and still one global number.
* **`confidence="low"` is a real behaviour change for malformed files in someone else's repo.** A
  stray `}` in a `.js` file now shows that building as `low` confidence in the inspector and
  interior. That is the intended outcome, but it will be visible on repositories with imperfect
  sources and I have not measured how common that is beyond this corpus.
* **The corpus is this repository plus synthetic samples.** 1212 real brace files with zero
  false positives, but no minified JavaScript beyond `vendor/three.module.js`, and no Rust at
  all — the Rust coverage here is synthetic, and the lifetime rule has not been run over a real
  Rust tree.
* **Not committed, not pushed**, per instruction. `README.md`/`CLAUDE.md` carry the new suite
  size in the working tree only; nothing in `.improve/FEATURES.md` was edited, so its stale
  IMP-009 title and Intent will need amending before the next implementer reads them.