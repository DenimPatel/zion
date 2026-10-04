# IMP-008 — a machine check for `build_single_file`'s HTML literals

**Status:** implemented (attempt 2), uncommitted, uncommitted and unverified by anyone but me.
**Category:** testing · **Type:** test · **Scope:** contract C17 only.
**Baseline:** `561` tests green → **`563`** tests green (`561` + 2 methods, unchanged by this pass).
**Attempt 2 closes:** the required fix (a truncated literal passed both rules and emitted a
`SyntaxError` city), and two overstatements — the element-count invariant claimed more than it
checked, and §7's "unchanged" list was wrong about `summary.json` and `index.json`.

---

## 1. What `build_single_file` actually does

`analyzer/emit.py:3125-3224`. `--single-file` does not parse the viewer document.
`install_viewer` (`emit.py:2142-2182`) copies `viewer/index.html` into the city directory byte
for byte, and `build_single_file` then edits that copy with **string surgery**. Every splice
point is a bare literal:

| what it does | line | literal it matches on | source of truth |
|---|---|---|---|
| builds the replacement import map | `emit.py:3190` | `'</script>'` (construction) | builder-internal |
| marks the existing import map | `emit.py:3193` | `'<script type="importmap">'` | `viewer/index.html` |
| finds the import map's close | `emit.py:3199` | `'</script>'` (terminator) | `viewer/index.html` |
| repoints the entry point | `emit.py:3203` | `"import('./js/main.js')"` | `viewer/index.html` |
| injects the payload anchor | `emit.py:3204` | `'<script type="module">'` | `viewer/index.html` |
| inlines the stylesheet | `emit.py:3214` | `'<link rel="stylesheet" href="./css/hud.css">'` | `viewer/index.html` |
| internal marker (shell) | `emit.py:3194` | `'<!--ZION_IMPORTMAP-->'` | **none** — invented here |

So there are **five literals that mirror a real viewer file** — four `str.replace` needles plus
one `str.find` terminator — plus one string of pure shell and one construction-only literal.
`viewer/detail.html` is **not** in the contract: `install_viewer` copies it byte for byte
(`emit.py:2158-2161`) and `build_single_file` opens only `out_dir/index.html` (`emit.py:3187`),
so no needle can mirror `detail.html` and none does.

**The sharpest of the five is the terminator.** `'</script>'` occurs **three** times in
`viewer/index.html` — it closes the import map, the boot-error script and the module script.
`html.find("</script>", start)` takes the first one at or after the import-map opening tag and
trusts that it is the right one. Nothing enforces that except that the import map is currently
the document's first `<script>` element and contains no nested one.

## 2. The rules the test states

1. **The mirror** (`test_every_splice_literal_still_occurs_in_the_viewer_html`). Every literal
   the builder splices on, plus the terminator it splices *at*, must occur verbatim in
   `viewer/index.html`, exactly once for a needle, **and be a delimiter-balanced whole unit**.
   The literals are read out of the builder with `ast`, not listed in the test, so a rename on
   either side moves the contract and a hand-written second copy cannot agree with a drifted
   builder.
2. **The effect** (`test_the_real_single_file_build_consumes_every_splice_literal`). Call the
   real `build_single_file` and check the emitted `city.html`: no needle survives, the import
   map parses and names the inlined modules, the skeleton survives, the element boundaries are
   the viewer's own, and what each splice emitted is itself a whole unit at an exact seam.
3. **The seams** — the second half of rule 2, split out here because it is the rule a literal
   cannot satisfy by merely existing: what came out is delimiter-balanced, the byte after a
   substitution is the byte that followed the literal in the viewer, and the element that
   replaced the stylesheet link is closed.

### Why the literals are derived, not listed

The obvious test — write the literals into the test file and `assertIn` them against
`viewer/index.html` — proves nothing: it is a second copy of the contract, and a second copy
agrees with a broken original. `tests/test_emit.py::_splice_points` parses `analyzer/emit.py` with
`ast`, collects the first argument of every `html.replace(...)` and `html.find(...)` inside
`build_single_file`, and subtracts the markers the builder itself substituted in. Attempt 2
extends each needle to a `(lineno, needle, replacement)` triple, where `replacement` is the
plain string the builder writes in the needle's place, or `None` when that string is not a claim
about the output — internal shell the builder searches for again (`<!--ZION_IMPORTMAP-->`), or
a computed one (`"<style>\n" + css + "</style>"`). A splice site that stops being a plain string
makes the helper raise rather than silently leaving the contract. Only one literal is written
out, `IMPORTMAP_TAG`, used by assertions about the *output* of a build.

## 3. Attempt 2's required fix — a truncated literal is no longer invisible

**The hole, exactly as the review found it.** Change `emit.py:3203` to
`html.replace("import('./js/main.js'", "import('zion/main')")`. The literal is a proper prefix of
the real one, so it still occurs verbatim, exactly once, in `viewer/index.html`; the mirror rule
is satisfied to the letter. The effect rule's `assertIn("import('zion/main')", html)` is
satisfied by a *substring* of the broken output, and the emitted `city.html` contains no
`import('./js/main.js')`, so `assertNotIn` is satisfied too. The emitted module script reads

```
try {
  await import('zion/main'));
} catch (error) {
```

— a `SyntaxError`, a dead single-file city, and both tests green. The same shape on the other
three needles and on the terminator was equally invisible (`</style>>` and a stray `>` were
called cosmetic; they were unchecked, not benign).

**The mechanism: delimiter balance, `_is_whole_unit`.** For each literal the builder matches on
*and* each literal it emits, the delimiters it contains must nest properly
(`_SPLICE_PAIRS = {"<": ">", "(": ")", "[": "]", "{": "}"}`, checked with a stack, so an
unmatched opener and an unmatched closer both fail). Quotes are deliberately excluded: inside a
tag a `'` can be a character of an attribute value rather than a delimiter.

**Why this mechanism and not the reviewer's `assertNotRegex`.** Four reasons, in order of weight:

1. **It is the language's own rule, not a second copy of the contract.** A regex
   `import\('zion/main'\S` is a hand-written spelling of one fact about one needle — the same
   second-copy problem the whole design exists to avoid, and it would have to be written again
   for `<style>`, `</script` and every future literal. Delimiter nesting is a property of the
   literal and of the document, so it covers all five literals, the terminator, and anything a
   future `build_single_file` adds, without a list.
2. **It catches the required case for the right reason.** The truncated needle ends in `'`, not
   in `)`, so a "does the next character repeat my delimiter" heuristic misses it — I wrote that
   first and it passed M7 (evidence in §5). An unclosed `(` does not.
3. **It also catches a truncated *replacement*,** which the anchored-output regex would not:
   `html.replace("import('./js/main.js')", "import('zion/main'")` fails the balance check on the
   emitted literal.
4. **There is no JavaScript parser in the standard library.** `ast.parse` cannot read JS at all
   (`import('x')` is a Python `SyntaxError`, since `import` is a keyword), so "the emitted
   replacement is parseable" cannot be a real parse under the stdlib-only rule. Delimiter balance
   plus an exact-seam check is the strongest honest statement available, and it is stated as
   such in the helper's docstring and in the test's comment.

**Its limit, stated in the code rather than glossed:** balance cannot see a literal truncated
*inside* an already-balanced run of characters — the tail of a bare URL needle, say. No literal
today has that shape (the URL lives inside a `<link>` tag, whose `<` catches it), and closing it
would need an HTML attribute-value parse.

**What each side now contributes.** The balance check is the only check that can see the
truncation, because it is the only one whose premise is the syntax of the document rather than
the builder's own literal. The seam check in the effect test (the byte after the substitution is
the byte that followed the literal) is deliberately *not* claimed to catch it, and the code says
so: both sides of that comparison come from the builder's literal, so under M7 the viewer's
"byte after the literal" is `)` and the output's is `)` and they agree. That is why the two rules
are separate and both are needed.

## 4. The element-count invariant — kept, weakened, premise documented

The six structural tag counts (`<html`, `<head>`, `</head>`, `<body>`, `</body>`, `</html>`,
equal in `city.html` and in `viewer/index.html`) are **kept, and their claim weakened to what
they actually check**, with the premise written into the comment and the failure message.

**What was wrong.** The old comment said a moved count "has been spliced at the wrong offset" and
the report called it the invariant that "catches every bad offset". Both overstate. Counting tag
strings says nothing about what lies *between* them, so a splice that cuts an element in half
leaves all six counts untouched — which is exactly the M7 class this pass had to close. And the
premise it rested on ("the builder only ever swaps content inside `<head>`") was never written
down anywhere, so the next reader could not tell whether a tripwire meant the builder moved or
the expectation was stale.

**What it says now.** That no structural tag was added, dropped or duplicated, that it is
deliberately the weaker of the two document checks, that the "builder substitutes whole spans
between structural tags" premise is a property of the builder rather than something six counts
can establish, and that a tripwire means asking which side moved. The message ends: *"If
`build_single_file` did not change, the expectation above is what is stale."*

**Why kept rather than dropped — measured, not assumed.** I reduced the loop to `("<html",)` and
re-ran every mutation in §5 against that reduced suite: **all of them still fail**, including
M9 (`terminator -> "</head>"`) and M4, which the six counts used to catch and which are now
caught by the new import-map boundary assertion (`AssertionError: 'b' != '\n'`) — the byte after
the emitted `</script>` is no longer the viewer's byte after the original one. M16 (a spurious
extra `<style>`, which slipped through *both* rules in attempt 1) is caught by the new
`</style>` count. So the loop's unique value in 14 mutations is **zero**.

That is an argument for deleting it, and I am not deleting it, for two reasons worth recording.
It costs six comparisons and guards one class — whole-document duplication — that nothing else
in the test targets: a builder that emitted `index.html` twice would satisfy every other
assertion here. And deleting an assertion is a worse default than keeping one that no longer
over-claims; the honest description of the trade is in this report and in the code, so a
maintainer who disagrees can delete five lines with the evidence in front of them. **The claim is
fixed; the invariant is not load-bearing, and this report does not pretend otherwise.**

## 5. Non-vacuity — 14 mutations, 14 caught

All applied to a scratch tree copy (`rsync` of the working tree minus `.git`, `out`,
`.improve`, `.kilo`; `emit.py` `a79ac44b…`, `viewer/index.html` `b7c5e685…`, `tests/test_emit.py`
verified identical before and after every mutation). Each test run on its own; files restored
from a `sha1`-verified pristine copy (`restored: True` in every run).

| # | mutation | mirror | effect | caught by |
|---|---|---|---|---|
| **M7** | **entry needle loses its `)` — the required fix** | **FAIL** | ok | balance (`:3203`) |
| **M7b** | entry *replacement* loses its `)` | ok | **FAIL** | balance on the emitted literal (`:3203`) |
| M8 | css needle loses its `>` | **FAIL** | ok | balance (`:3214`) |
| M8b | module anchor loses its `>` | **FAIL** | ok | balance (`:3204`) |
| M8c | import-map needle loses its `>` | **FAIL** | ok | balance (`:3193`) |
| M10 | terminator -> `</script` | **FAIL** | ok | balance (`:3199`) |
| M9 | terminator -> `</head>` (plausible) | ok | **FAIL** | `</head>` count; and with the counts reduced, the import-map boundary |
| M4 | terminator -> `</script >` | **FAIL** | **FAIL** | absent literal; `<html` count |
| M5 | import-map needle unquoted | **FAIL** | **FAIL** | absent literal; `count(IMPORTMAP_TAG) == 1` |
| M3 | replacement emits `import('zion/main.js')`, literals untouched | ok | **FAIL** | `assertIn("import('zion/main')")` |
| M13 | entry needle deleted | **FAIL** | **FAIL** | needle floor; `assertNotIn` |
| M1 | viewer: `href="./css/hud.css"` -> `./css/theme.css` | **FAIL** | **FAIL** | absent literal; `href=` survives |
| M17 | viewer duplicates the css needle | **FAIL** | **FAIL** | exactly-once rule |
| M15 | replacement: `<style>` -> HTML comment | ok | **FAIL** | `assertIn("<style>")` |
| **M16** | **replacement: spurious extra `<style>`** | ok | **FAIL** | **`</style>` count — slipped through both rules in attempt 1** |

Attempt 1's own six (M1–M6) reproduce, including M3's claim that the mirror rule passes while the
effect rule fails. The five that the review reported missed (M7 material; M8, M10, M16 cosmetic)
are now all caught, and M16 was the only one that needed a new assertion rather than the
balance rule.

**One probe I expected to work and did not, kept in the record.** The first version of the
completeness rule asked whether the character after a literal repeats the literal's own final
character. M7 passed it: the truncated needle ends in `'`, and the character after it is `)`, so
the "repeat" test is false. That is why the rule is delimiter nesting rather than a
next-character heuristic, and why `_is_whole_unit` replaces it rather than joining it.

## 6. Files changed

| file | change |
|---|---|
| `tests/test_emit.py` | **+415 lines total** for the item (attempt 1 + 2), 0 deletions: `IMPORTMAP_TAG`, `_SPLICE_PAIRS`, `_is_whole_unit`, `_splice_points` (now returning `(lineno, needle, replacement)` triples), `class SingleFileLiteralTests` (2 tests); `ROOT` added to the existing `support` import |
| `README.md:1263,1581`, `CLAUDE.md:44` | suite size `561` -> `563`. Unchanged by attempt 2: no test was added or removed, so the count is still 563 |
| `.improve/reports/impl-IMP-008.md` | this report |

No analyzer, viewer, CLI or schema file touched. No file under `vendor/`, `out/` or
`.improve/artifacts/` edited. `.improve/FEATURES.md` status not edited. No existing test
weakened or removed — attempt 2's diff against attempt 1 is 170 added lines and **0 deletions**,
so every assertion attempt 1 made is still there.

## 7. City comparison — the non-single-file city is not byte-identical

**Correcting attempt 1's §7.** It listed `summary.json` and "every `index.json`" as unchanged.
**Both change.** Measured by building the tree twice — as shipped, then with the three changed
files reverted to `HEAD` — and restoring them from a `sha1`-verified copy
(`19f8ea87…`, `e560262b…`, `40cf5c5a…`, all three confirmed restored). The real deltas:

| file | before -> after | what differs |
|---|---|---|
| `census.json` | 442 -> 442 bytes (**+0**) | `entries["0"].totals.loc` 96,004 -> **96,217** |
| `city.json` | 66,801 -> 66,815 (**+14**) | `bounds` 460.377 -> 460.381, `camera.eye`/`target`/`far`, `cityHall.centre`/`plazaRadius`/`plaza`/`footprint`, and all 22 district records (`rect`, `skyline`) |
| `index.json` | 18,577 -> 18,578 (**+1**) | 157 rows; the interned string indices shift (`name` on 152 rows, `path` on 143, `testfloors` on 157, all -1) and **row 78 alone** carries the real change: `loc` 1831 -> 2044, `cx` 11 -> 15, `doc` 0.266 -> 0.3214 |
| `strings.bin` | 271,627 -> 272,383 (**+756**) | new interned strings from the added class, helpers and their docstrings |
| `summary.json` | 6,381 -> 6,381 (**+0**) | `files["tests/test_emit.py"]` `[1831, 3]` -> `[2044, 3]`; `totals.loc` 96,004 -> 96,217 |

`summary.json` is the sharpest correction: **its size does not move at all and its content does**,
because `1831 -> 2044` and `96004 -> 96217` are the same number of characters. A byte count could
never have caught this claim; only a content diff can, which is why the reviewer's finding and
this measurement agree.

**File census.** 377 files in both cities, **185 differ**: the 5 top-level files above, 22
district chunks (`d/0000.json` … `d/0021.json`) and 158 under `f/`. Exactly **3 `.src` blobs**
differ: `f/78.src` (`tests/test_emit.py`) 130,416 -> 152,245 (**+21,829**), and `f/110.src`
(`CLAUDE.md`) and `f/111.src` (`README.md`) at **+0 bytes** each — only the `561`/`563` digits
changed. The interning remap (documented in attempt 1: new strings renumber `strings.bin` and
rewrite nearly every payload) is the reason 155 of 157 `f/*.json` differ.

**Height stayed logical lines.** `totals.loc` 96,004 -> 96,217 = **+213 logical lines for +415
physical**, so docstrings and comments are excluded from height exactly as the contract requires.
No bytes-on-disk regression.

**The single-file city changes, and for the predicted reason.** `city.html` 13,780,601 ->
**13,812,817 bytes (+32,216)** with 157 buildings. The delta is *entirely* inside the payload
assignment — `window.__ZION_PAYLOAD__ = {…}` is +32,216 bytes on its own, which is the whole
difference — and with that one assignment removed the two documents are **byte-identical at
3,399,638 bytes**. That is direct evidence that the spliced markup, which is the whole of C17's
surface, is untouched; it is a stronger statement than attempt 1's base64-masking, because it
removes the payload by construction instead of by pattern. The installed viewer is identical too:
`index.html`, `detail.html`, `js/main.js`, `css/hud.css` and `vendor/three.module.js` all
sha-equal. The import map carries **30 keys, 29 of them `zion/*`** for the city's **29** `js/`
files.

**Why the city moves at all:** `tests/` and the repository's own Markdown are tracked sources the
analyzer walks, so a test-plus-docs change necessarily moves the city. Nothing about the emitter
changed — `analyzer/emit.py` is byte-identical (`a79ac44b…`) in both halves of this comparison.

## 8. Verification

| gate | result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_emit.py' -q` | **Ran 99, OK** (27.5 s). Base `test_emit.py` = 97, so +2 |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **Ran 563, OK** (159.4 s). Baseline 561 + 2 = 563 |
| `python3 zion.py selftest --check` | **exit 0** — 157 distinct / 200 call sites / 153 plain / 161 encrypted, 8 documentation checks `ok` |
| `python3 zion.py build . -o .improve/artifacts/verify-imp008` | **exit 0** — 157 buildings / 22 districts, 9.9 MB, 19.5 s |
| `--single-file` city still builds, skeleton unchanged | built twice (as shipped, and with the three files at `HEAD`); the document minus the payload assignment is byte-identical at 3,399,638 bytes |
| Python 3.9 | interpreter is 3.9.6; `tests/test_emit.py` re-parsed with `ast.parse(..., feature_version=(3,9))` — clean. No `match`, no `X \| Y` at runtime (`from __future__ import annotations` is already at the top of the file, so the `str \| None` and `list[str]` annotations are never evaluated) |
| stdlib only | `import ast` inside the helper, nothing else added |

**Environment note, not a defect.** The walker includes untracked files and `.kilo/` is not
gitignored, so the building count is environment-dependent: 155 when attempt 1 ran, 156 for the
reviewer, **157** here. Every delta in §7 scales with it. Any city comparison in this repo needs
a fixed file set.

## 9. Recorded, not acted on

1. **The backlog undercounts the literals.** `FEATURES.md` IMP-008 and `recon-quality.md:550`
   (C17) both say **four**. There are **five** literals against the viewer: four `replace` needles
   plus the `</script>` `find` terminator, and the list above also carries the
   `<script type="module">` payload anchor the spec's "Intent" never mentions. The test derives
   all five and asserts `>= 4` needles and `>= 1` terminator, so it does not depend on the
   number. **The orchestrator should amend the spec text**; the line numbers it cites
   (`emit.py:3153-3180`) are stale by ~35 lines.
2. **AC2 is partial, and in my judgement the sampling is not adequate.** The criterion asks that
   the import map "lists every `zion/*` key"; the test checks `zion/main`, `zion/detail`,
   `zion/parts/beacons` and then that every *value* is a data URL — **3 of 29**. A dropped
   module key is invisible: if `_rewrite_module_specifiers` or the `os.walk` of `out/js` dropped
   `zion/parts/lighting`, nothing in the test would notice, and the resulting city would fail at
   runtime on a module graph edge with a catchable import error rather than a broken document.
   I measured the builder on a real build: **29 `zion/*` keys for 29 `js/` files**, so the builder
   is complete today and this is a coverage gap, not a live bug. It is also a one-line fix —
   `{"zion/" + rel for each .js under out_dir/js} == set(inlined) | {"three"}` — but it is AC2's
   acceptance criterion, not this corrective pass's brief, so I have not added it. **Sampling a
   fixed handful proves the map was built, not that it is complete; for a criterion whose whole
   word is "every", that is not adequate.**
3. **AC3 (one named constant in `emit.py`) remains unmet and is not superseded by the `ast`
   derivation.** The brief's reason for skipping it — editing `emit.py` changes its own `.src`,
   its logical height and every city's geometry — is correct. But the derivation makes a rename
   *detectable*, not *single-site*, and `</script>` is still written in three independent places
   (`emit.py:3190` construction, `:3199` terminator, `len("</script>")` in the slice arithmetic)
   with nothing tying them together. **The item cannot be marked done while AC3 is outstanding**;
   re-queue it, or amend the spec to say the constant is dropped deliberately.
4. **A drifted `city.html` sits next to a working city, unnoticed.**
   `build_single_file` writes `city.html` *inside* the output directory (`emit.py:3219`) alongside
   a complete multi-file site; CI/Pages serves `index.html`. The single breakage this item guards
   would fail no build, no deploy and no viewer run — which is why it needed this test.
5. **`test_every_splice_literal_still_occurs_in_the_viewer_html` inherits `TempRepoCase`** and
   allocates a scratch directory it never uses. Harmless; a `unittest.TestCase` would be tidier.
6. **Out of scope, noticed only.** C5's existing test still iterates an empty set
   (`REPO_PROFILE.md:218`). The recon's other unchecked contracts are separate items.

## 10. Uncertain

- **The seam check is blind to truncation by construction** (§3), and the balance check cannot see
  a literal truncated inside an already-balanced run (§3's stated limit). Between them the class
  the review named is closed; a shape neither can see — a bare URL literal with its tail missing
  — would need an HTML attribute-value parse to catch, and no literal has that shape today.
- **Delimiter balance is a rule about the literal, not about the document's grammar.** A future
  splice that legitimately matched an unbalanced fragment (an opening tag alone, say) would fail
  this check and have to argue for itself. That is the intended direction of failure: a splice
  literal should be a self-contained unit, and the comment says so.
- **The element-count loop is not load-bearing** (§4). It is kept on cost-and-class grounds, and
  that is a judgement call, not a measurement.
- **The mirror test locates the import-map span with `IMPORTMAP_TAG`** rather than with a derived
  needle. A future `build_single_file` that supported more than one import map would have the
  span check cover only the first; the exactly-once rule and the derived-literal checks would
  still hold, and only `assertNotIn("<script", …)` would need widening.
- **`_splice_points` keys on the receiver being the bare name `html`.** A refactor that spliced
  through `doc.replace(...)` would return an empty list; `assertGreaterEqual(len(needles), 4)`
  turns that into a loud failure rather than a vacuous pass, but it would be a false alarm to
  investigate.
- **The byte deltas in §7 are environment-dependent** (157 buildings here) and were measured on
  this working tree; the *shape* of the result — three `.src` blobs, one semantically different
  building, an interning remap — is what generalises.