# verify-IMP-008 — independent review

**Reviewer:** independent, did not write the change. **Base:** `e84130b`. **Scope:** contract C17.
**Verdict: PASS with one required one-line fix** (Issue 1). Everything else in the report's claims
reproduces; one claim ("a wrong-but-plausible needle is caught") is only partly true, and the
exception produces a genuinely broken `city.html`.

| gate | result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_emit.py' -q` | **Ran 99, OK** (28.5 s). Base `test_emit.py` = 97, so +2 |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **Ran 563, OK** (176.9 s). Baseline 561 + 2 = 563 ✔ |
| `python3 zion.py selftest --check` | **exit 0** — 157 distinct / 200 call sites / 153 plain / 161 encrypted, 8 doc checks `ok` ✔ |
| `python3 zion.py build . -o .improve/artifacts/verify-imp008` | **exit 0**, 5.84 s, plain city. 156 buildings in my tree vs the report's 155 — the walker includes untracked files (`.kilo/` is not gitignored; only `out/` and `.improve/artifacts/` are), so the count is environment-dependent. Not a defect in this item |

---

## 1. Criteria audit, criterion by criterion

| AC | what it asked | verdict | evidence |
|---|---|---|---|
| **AC1** | assert the four literals occur verbatim in `viewer/index.html` **and** are the literals `emit.py` rewrites | **met, and stronger than asked** | `tests/test_emit.py:852-895`. The "and is the literal emit.py rewrites" half is met by *derivation* (`_splice_points`, `:736-798`) rather than by a written copy, which is the correct reading of the AC |
| **AC2** | single-file build: exactly one importmap, no `import('./js/main.js')`, importmap JSON parses, lists **every** `zion/*` key | **partial** | one importmap `:948`; no bare specifier `:965`; JSON parses `:952`; **"every `zion/*` key" is sampled, not exhaustive** — `:953-956` checks `zion/main`, `zion/detail`, `zion/parts/beacons` and then that every *value* is a data URL. A **dropped** module key is invisible. Measured on a real build: 29 `zion/*` keys expected from `out/js`, 29 present, so the builder is complete today — the test just does not say so. One line: `{("zion/"+rel) for each `.js` under `out_dir/js`} == set(imports) - {"three"}` |
| **AC3** | all four literals in one named constant in `emit.py` | **unmet, deliberately** | see §6. The `ast` approach does **not** supersede it |

Two AC1 sub-claims are worth naming as *additions*, not spec requirements, because they are what
actually carries the test: the exactly-once rule (`:872-879`) and the import-map span check
(`:884-895`).

**The spec's "four literals" is wrong — it is five.** Measured directly against
`viewer/index.html` and the builder's own call sites:

| `emit.py` | literal | occurrences in `viewer/index.html` | role |
|---|---|---|---|
| `:3193` | `<script type="importmap">` | **1** @197 | `replace` needle |
| `:3214` | `<link rel="stylesheet" href="./css/hud.css">` | **1** @152 | `replace` needle |
| `:3203` | `import('./js/main.js')` | **1** @17730 | `replace` needle |
| `:3204` | `<script type="module">` | **1** @17316 | `replace` needle (payload anchor) |
| `:3199` | `</script>` | 3 (286 / 17306 / 17855) | `find` **terminator** |

Plus one string of pure shell, `<!--ZION_IMPORTMAP-->` (0 occurrences, invented at `:3194`) and one
construction-only literal (`"</script>"` at `:3190`). The spec's own "Area / files" line names the
`</script>` splice but not the `<script type="module">` anchor, and its "Intent" counts four.
**The spec text needs amending** — `### IMP-008` should say five and list the module-script anchor.
The test does not depend on the number (`assertGreaterEqual(len(needles), 4)` at `:857`, and
`terminators` ≥ 1 at `:858`), which is the right way round.

The spec's line numbers are also stale, as the report says: it cites `emit.py:3153-3180`
(`:3153`, `:3162`, `:3166`, `:3178`); `build_single_file` is `emit.py:3125-3224` and the sites are at
`:3190`, `:3193`, `:3199`, `:3203`, `:3204`, `:3214`. Confirmed by reading the function.

## 2. Is the `ast` derivation circular? Mostly no — with one real hole

**The circularity argument holds for the class of failure the item targets.** Deriving the needles
means a rename on *either* side moves the contract; a hand-written copy in the test would agree with
a builder whose literals had both drifted. Reproduced directly: M1 (rename in the HTML) and M2
(rename in the builder) both fail the mirror test, with the `emit.py` line number in the message.

**The wrong-needle claim is where it gets interesting.** I ran 22 mutations (§4). Wrong needles that
do *not* occur verbatim in `viewer/index.html` are caught, by the mirror test, the effect test, or
both — including the ones the brief named:

| wrong needle | mirror | effect | why it fails |
|---|---|---|---|
| `</head>` as terminator (occurs exactly once, highly plausible) | FAIL | FAIL | span check: a `<script` lies between the import-map open and `</head>` (`:890`); effect: `</head>` count moved (`:923`) |
| `</script` without `>` (occurs 3×) | ok | **ok** | see Issue 1 |
| `import('./js/main.js'` without `)` (occurs exactly once) | ok | **ok** | see Issue 1 |
| `import('zion/main.js')` as the *replacement*, literals untouched (the implementer's M3) | ok | FAIL | `:964` |

M3 is the right experiment and it works: a builder that emits the wrong specifier with every literal
intact is caught, so the effect test is not a puppet show. **M9 is the "different tag" case and it is
caught by both rules.**

**The hole (Issue 1): a needle that is a strict prefix of the true needle is invisible to both
rules.** `viewer/index.html` contains `import('./js/main.js'` exactly once, so the mirror rule is
satisfied by the letter of its own statement ("must occur verbatim"). The effect rule's
`assertIn("import('zion/main')", html)` at `:964` is *satisfied by a substring of the broken output*:
the builder emits

```
DOM after load.
try {
  await import('zion/main'));
} catch (error) {
```

— a `SyntaxError` in the module script, a dead single-file city, and **both tests green**
(`mirror ok / effect ok`, and the emitted `city.html` contains no occurrence of
`import('./js/main.js')`, so `:965` is satisfied too). Verified by building with the mutation applied.
The same shape on the other two needles is benign (`</style>>` and a stray `>`), and a spurious extra
`<style>` (M16) also slips. So the rule's blind spot is *delimiter truncation*, not wrong targets.

Cheapest fix that closes it without a rewrite: make the specifier assertion anchored rather than
prefix-matching, e.g. `self.assertNotRegex(html, r"import\('zion/main'\S")` (or
`assertNotIn("import('zion/main'))", html)`), and the same for `</style>`/`</script` boundaries. This
is a 1–2 line addition to `test_the_real_single_file_build_consumes_every_splice_literal`.

## 3. Are the five literals in sync? Yes — verified independently

Every needle occurs **verbatim, exactly once**, in `viewer/index.html`; nothing is absent, nothing is
ambiguous except the terminator, which is disambiguated by the span rule. The import-map span is
exactly

```
<script type="importmap">
{
  "imports": {
    "three": "./vendor/three.module.js"
  }
}
</script>
```

— no nested `<script>` between open (197) and close (286), so `find` closes the right element. **No
drift existed, so nothing needed realigning and nothing was.** The report's offsets reproduce
(197 / 152 / 17316 / 17730 / 286) except that it quotes `viewer/index.html` as 17,889 bytes where the
string is 17,881 characters — cosmetic.

**`detail.html` correctly plays no part.** `install_viewer` (`analyzer/emit.py:2158-2161`) copies
`index.html`, `detail.html` and `css/hud.css` byte for byte, and `build_single_file` opens only
`out_dir/index.html` (`emit.py:3187`). No needle can mirror `detail.html`, and none does. The test
says this at `tests/test_emit.py:831-833`. Agreed.

## 4. Non-vacuity — 22 mutations, 17 caught, 5 missed, 1 of the 5 is a no-op

All applied to a scratch tree copy, both tests run individually, files restored from a `sha1`-verified
pristine copy (restore verified: `restored: True`).

| # | mutation | mirror | effect |
|---|---|---|---|
| M1 | viewer: `href="./css/hud.css"` → `./css/theme.css` | FAIL | FAIL |
| M2 | builder: css needle → `./css/theme.css` | FAIL | FAIL |
| M3 | replacement emits `import('zion/main.js')`, literals untouched | ok | **FAIL** |
| M4 | terminator → `"</script >"` | FAIL | FAIL |
| M5 | importmap needle unquoted | FAIL | FAIL |
| M6 | viewer tag gains `data-x="1"` | FAIL | FAIL |
| **M7** | **entry needle loses its `)` — occurs once, plausible** | **ok** | **ok** ← Issue 1 |
| M8 | css needle loses its `>` | ok | ok (benign: `</style>>`) |
| **M9** | **terminator → `"</head>"` — occurs once, plausible** | **FAIL** | **FAIL** |
| M10 | terminator → `"</script"` (3 occurrences) | ok | ok (benign: stray `>`) |
| M11 | construction literal `:3190` → `"</script >"` (not derived) | ok | FAIL (ERROR) |
| M12 | slice literal `len("</script>")` → `len("</script >")` | ok | ok — **semantically a no-op**: the dropped character is outside the replaced span either way, so the emitted `city.html` is unchanged. Not a miss. |
| M13 | builder stops rewriting the entry point (needle deleted) | FAIL | FAIL |
| M14 | replacement only: payload marker renamed | ok | FAIL (ERROR) |
| M15 | replacement only: `<style>` → HTML comment | ok | FAIL |
| M16 | replacement only: spurious extra `<style>` | ok | ok (benign) |
| M17 | viewer duplicates the css needle (count → 2) | FAIL | ok |
| M18 | **count check weakened 1→2 + M17** | **FAIL** | ok — the exactly-once rule is load-bearing |
| M19 | element invariant drops `</html>` + M4 | FAIL | FAIL |
| M20 | element invariant reduced to `("<html",)` + M4 | FAIL | FAIL |
| M21 | span check replaced by `assertTrue(cut > 0, …)` + M9 | FAIL | FAIL — the span check is load-bearing |
| M22 | needle floor lowered 4→0 + M13 | ok | **FAIL** — the floor is load-bearing |

The implementer's six (M1–M6) all reproduce, including M3's exact claim: mirror passes, effect fails.
Every "weakened guarantee" probe shows the rule it weakens is genuinely load-bearing. M13 confirms a
deleted needle is caught (via the floor at `:857`, and by the effect assertions too).

**Missed: M7 (material), M8 / M10 / M16 (cosmetic).** See §2.

## 5. The element-count invariant

`tests/test_emit.py:923-931` counts `<html`, `<head>`, `</head>`, `<body>`, `</body>`, `</html>` in
`city.html` and in `viewer/index.html` and requires equality.

**Judged in the direction the brief asked about — can it pass while something real breaks? Yes, and
routinely.** It is a *tag-string count*, so it is blind to every mutation that keeps the tags and
corrupts what is between them: M7 (unterminated script element) and M12 both leave all six counts
unchanged while the document is broken. M16 also passes. So its coverage is strictly narrower than
the report's "catches every bad offset" claim: it catches the `find → -1` class, where the document
is concatenated with itself, and nothing else.

**Can it false-alarm? Yes, on any legitimate future restructuring** — a builder that inlined the
stylesheet into `<head>` as a *new* element, or that moved the payload, would trip it. But that is
the cheap direction: the failure would be loud, at a single named assertion, with a message that says
what moved.

**Its demonstrated unique value in 22 mutations is zero.** M20 reduced the invariant to a single tag
and M4 was still caught by the mirror test; M9 was caught by the span check and the `</head>` count.
So the invariant is currently *redundant* with rules that are better targeted. My judgement: **keep
it** — it is six cheap comparisons and it is the only tripwire for gross duplication — but the
report's framing of it as the invariant that "catches every bad offset" is overstated, and the
premise it encodes ("the builder only ever swaps content inside `<head>`", `tests/test_emit.py:912-917`)
belongs in the assertion's own message so that whoever trips it knows whether the builder or the
expectation moved. The report files this under "Uncertain" (§9); the *test* does not say it, and that
is where the next reader will be.

## 6. AC3 — skipping the named constant

**Skipping it was right for a test-only pass; leaving it unmet is not.**

The brief's stated reason (report §8.5) — editing `emit.py` changes its own `.src`, its logical height
and every city's geometry — is correct and is the same reason this review's byte-identity check has
to be a diff rather than an equality. So the *omission* is right.

But the claim that "the AST derivation supersedes it" does not hold. AC3's purpose was "so the next
rename has a single site to update"; the derivation makes a rename *detectable*, not *single-site*.
And the report's own §8.3 is the counterexample: `</script>` is written **three** times, at `:3190`
(construction), `:3199` (the `find` terminator) and `:3190`/`html[end + len("</script>") :]` (the slice
arithmetic), with nothing tying them together. M11 and M12 above show that renaming only the
construction literal is outside what the test checks, and only the effect test's accidental
`json.loads` failure caught it. A named constant would collapse three agreeing literals into one and
fix the actual defect. **AC3 remains open and should be re-queued (or the spec amended to say the
constant is dropped deliberately); `.improve/FEATURES.md` still reads `TODO` with all three ACs
unretired, so the item cannot be marked done on the spec as written.**

## 7. Byte-identity

The report's *reasoning* is right and its byte counts are not all reproducible.

**Reasoning, confirmed.** `tests/` and the repository's own Markdown are themselves walked sources, so
a test-plus-docs change necessarily moves the city; nothing about the emitter changed. Reproduced by
building the tree twice — as shipped, then with the three files reverted to `HEAD` — restoring by
`sha1`-verified copy (`a1d642bc…`, `e560262b…`, `40cf5c5a…`, `git status` back to the same three
modifications).

- **Exactly three `.src` blobs differ**, confirmed: `f/77.src` 130416 → 142314 B, `f/109.src` and
  `f/110.src` at 41026 B each, and the diffs are *only* `561` → `563` on the same lines.
- **Exactly one building differs semantically.** Resolved field by field in `index.json`: rows are
  `[district, archetype, language, ext, name, flags, loc, …, path, …, doc]` and columns 5/10/31 are
  string-table indices. Every row shifts **+1** on those three columns (ten new interned strings
  inserted early in the table — the interning trap the report describes), and **row 77 alone** also
  differs on `loc` 1831 → 1967, `delta` 14 → 11 and `impact` 0.266 → 0.2888. `summary.json` agrees:
  `/files/tests/test_emit.py` and `/totals/loc`, nothing else.
- **Height stayed logical lines.** `census.json` `totals.loc` 95740 → **95876**, i.e. **+136** logical
  lines for +245 physical lines — exactly the report's number, and exactly the "docstrings and
  comments are excluded" rule. No bytes-on-disk regression.
- **Geometry moves for the stated reason**: `bounds` 459.151 → 459.154, `camera.eye[0]`
  229.5755 → 229.5770, `cityHall.plazaRadius` 70.464 → 70.465. The `tests/` district got taller.
- **The single-file city grows for the predicted reason**: 13,742,486 → **13,760,966** B
  (**+18,480**; report says +18,428 — mine is 156 buildings, not 155, so the delta scales). Stripping
  every base64 run of ≥300 chars leaves **byte-identical 87,561-byte skeletons** (report: 86,826 —
  same delta from the extra untracked building). The spliced markup, which is the whole of C17's
  surface, is untouched.
- **The viewer's js/css/vendor content is unchanged**: `index.html`, `detail.html`, `js/main.js`,
  `css/hud.css` and `vendor/three.module.js` are byte-identical between the two cities.

**Two report claims do not reproduce, both benign.**

1. "**`summary.json`, every `index.json`**" listed as unchanged — **both change**. `summary.json`
   carries `totals.loc` and the per-file entry; `index.json` carries every row's `loc`/`delta`/
   `impact` plus the shifted interning indices. The real unchanged set is `ext.bin`, `bridges.json`,
   `imports.json`, `index.html`, `detail.html` and the installed viewer tree.
2. "79 differing files out of 338" — I get 184 raw (5 top-level + 179 payload blobs), 5 of them
   after masking the `generated` stamp. The count is dominated by the interning remap, which the
   report explains, so the substantive claim ("one building differs") stands; only the tally is off.

## 8. Discipline

| file | verdict |
|---|---|
| `tests/test_emit.py` (+245) | **required.** The item is a test. `ROOT` added to the existing `support` import (`:13`) — `support.py:21` already exports it and the file had no competing path helper, so nothing became redundant |
| `README.md:1263,1581`, `CLAUDE.md:44` | **required, not creep.** The repo's convention is that the suite size is quoted in exactly these three places, and the count genuinely moved. (Minor: the report calls them "pinned by `tests/test_docs.py`"; that file does not contain the literals 561/563, so the requirement is convention, not a test. `selftest --check` does check eight other README/CLAUDE lines and all pass.) |
| `.improve/reports/impl-IMP-008.md` | required for the loop; its §7 and §8 overstate two things (above) |
| **no file under `analyzer/` or `viewer/` modified** | **confirmed.** `git status --porcelain` = `M CLAUDE.md`, `M README.md`, `M tests/test_emit.py` + two untracked. The diff touches 3 files, 248 insertions / 3 deletions, all inside the three named ones |

**Proportionality: yes.** 245 lines for one contract sounds heavy but ~140 of them are the class and
helper docstrings, which is this repository's established style (`SingleFileTests`,
`IndexColumnTests` and the new `SingleFileLiteralTests` all read the same way). Executable logic is
roughly 90 lines for two tests, five needles, two rules and a 60-line helper. I looked for a
redundant test and found none: the mirror test (HTML vs. derived needles), the effect test (real
builder vs. output), the verbatim-copy assertion (`:907-912`, the one that would catch
`install_viewer` munging the file and thereby make the mirror test check the wrong document), the
element counts, the needle-survival loop, the import-map parse, and the specifier/style/payload
assertions each assert a distinct claim. The one real redundancy is inside the effect test: the
per-needle `assertLessEqual(html.count(needle), 1)` loop (`:936`) is subsumed for four of five
needles by the explicit `assertNotIn`/`assertEqual` lines that follow it (`:948,964,965,966`) — it is
not *entirely* subsumed, because it also covers the module-script anchor and the terminator, and its
`subTest` message names the `emit.py` line, which is worth keeping.

**Cleanliness:** no `print(`, `pdb`, `breakpoint`, `sys.path` edit, `TODO`, `FIXME`, `XXX` or `HACK` in
the added lines. No mass reformatting (3 deletions total, all doc-count lines). Longest added line is
107 chars, inside the file's own norms (`tests/test_architecture.py` has a 135-char line). No secrets.
No writes into `vendor/`, `out/` or `.improve/artifacts/` from the tests: `TempRepoCase.setUp`
(`tests/support.py:107-110`) hands out a `tempfile.mkdtemp`, and both new tests build into
`self._tmp`. The only artifact this change causes is the one the review brief asked for
(`.improve/artifacts/verify-imp008`, written by my `zion.py build`, not by the suite).

## 9. Hard rules

| rule | verdict |
|---|---|
| stdlib only | **met.** `import ast` inside the helper; no third-party import anywhere in the diff |
| Python 3.9 | **met.** `python3 -V` = 3.9.6 and the suite runs on it. The one 3.9-sensitive construct is `needles: list[tuple[int, str]] = []` (`:775`), a *local* variable annotation, which is not evaluated at runtime (PEP 526) — and `list[tuple[int, str]]` is legal at runtime in 3.9 anyway (PEP 585). No `match`, no `X \| Y` |
| `INDEX_COLUMNS` / `FLAG_*` / `SIGNALS` append-only, bit 31 reserved | **met trivially** — no analyzer file touched. Confirmed: `INDEX_COLUMNS` in both builds is byte-identical, still the same 32 columns ending `ageImpact` |
| height is logical source lines, never bytes-on-disk | **met** — +136 logical for +245 physical (§7) |
| analyzer never writes into the analyzed repo | **met** — the tests build in `tempfile` dirs; my `zion.py build` wrote only to the requested artifact dir |
| `city.json` plaintext-safe under `--encrypt` | **not engaged.** The new tests build with `single_file=True` and make no claim about `crypto`; the import-map assertion (`:957-961`) requires data-URL values, which is a *file://* requirement, not an encryption one. No regression risk |

## 10. Issues

1. **REQUIRED — a truncated needle passes both tests and emits a broken `city.html`.** Mutating
   `emit.py:3203` to `html.replace("import('./js/main.js'", "import('zion/main')")` — a
   plausible-but-wrong needle that *does* occur verbatim, exactly once, in `viewer/index.html` —
   leaves the mirror test green (its stated rule is satisfied by the letter) and the effect test green
   (`:964` is a prefix match satisfied by `import('zion/main'))`), while the emitted city contains
   `await import('zion/main'));` — a `SyntaxError` and a dead single-file city. Verified by building.
   Fix: anchor the output assertions, e.g. `self.assertNotRegex(html, r"import\('zion/main'\S")` and an
   equivalent boundary check for `</style>` / `</script`, or state the truncation blind spot in the
   class docstring if the fix is deferred.
2. **Spec `### IMP-008` undercounts: four literals, actually five** (the `</script>` terminator and the
   `<script type="module">` anchor). The text needs amending; the test does not depend on it. The
   spec's `emit.py:3153-3180` line numbers are stale by ~35 lines.
3. **AC2 is partial** — "lists every `zion/*` module key" is sampled (3 of 29). A dropped module key
   is invisible; the builder is complete today (29/29 measured) but the test does not prove it.
4. **AC3 unmet and *not* superseded** — `</script>` still lives in three independent literals
   (`:3190` construction, `:3199` terminator, `len("</script>")` slice). AC3 is the fix for that and
   is still open; `FEATURES.md` must not show the item done while it is outstanding.
5. **The element-count invariant is overstated** and its premise is undocumented in the test.
   `:912-917` asserts "nothing may add or remove a structural tag" on the strength of "the builder
   only rewrites inside `<head>`"; M7/M12/M16 all break the document with all six counts unchanged, and
   M20 shows the invariant is not the sole catcher of M4. Keep it, but fix the claim and say in the
   message which side moved.
6. **Report §7 corrections** — `summary.json` and `index.json` *do* change (§7 above); "79 differing
   files" is 184. `viewer/index.html` is 17,881 characters, not 17,889 bytes. The report's own
   §8.3 (three independent `</script>` literals) and §8.4 (`city.html` sits beside a working city) are
   correct and worth keeping.
7. **Minor** — `test_every_splice_literal_still_occurs_in_the_viewer_html` inherits `TempRepoCase` and
   allocates a scratch directory it never uses. Harmless; a `unittest.TestCase` would be tidier.
8. **Environment note, not a defect** — the walker includes untracked files, and `.kilo/` is not
   gitignored, so the building count moved 155 → 156 between the implementer's run and mine. Any
   city comparison in this repo needs a fixed file set.
