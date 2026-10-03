# Verify IMP-091 — "Close the unclosed code fence at `README.md:40`"

**Reviewer:** independent reviewer (did not write the change)
**Diff base:** `f0ed198` · **Working tree:** `M README.md`, `M CLAUDE.md`,
`?? tests/test_docs.py`, `?? .improve/reports/impl-IMP-091.md`
**Verdict: PASS** — the deletion is the right call, every structural claim in the report
reproduced, and all gates are green. One real stale documented count survives (the suite's
module count, invalidated by the item's own mandated test file); four further observations
are informational. None is a blocker.

---

## 0. Headline, measured independently

| | base `f0ed198` | now |
|---|---|---|
| `README.md` lines | 1,553 | 1,552 |
| fence lines (`^````) | **33 (odd)** | **32 (even)** |
| paired blocks under the analyzer's closer rule | 16 + 1 stray ````json` | **16, none unclosed** |
| `^#{1,6} ` lines / real headings | 22 / **21** | 22 / **21** |
| headings a renderer emits | **18** | **21** |
| `logical_loc` / `doc_lines` / floors | 1290 / 938 / 18 | **1289 / 1180 / 21** |
| rendered `<pre>` / `<table>` / `<h1>/<h2>/<h3>` | 16 / 10 / 1-13-4 | **16 / 12 / 1-14-6** |
| `selftest --check` | exit 0, 8 doc gates ok | exit 0, 8 doc gates ok |
| suite (`unittest discover`) | **507 OK** | **510 OK** |
| build / node harness | — | exit 0, 137 buildings / 21 districts · 15 states, 0 red, 153/153 |

---

## 1. Criteria audit, one by one

Spec read from `git show f0ed198:.improve/FEATURES.md` → `### IMP-091`.

| # | criterion (as written) | verdict | evidence |
|---|---|---|---|
| AC1 | `grep -c '^```' README.md` returns an even number (it is 33 today) | **met** | 32 now. The parenthetical is self-contradictory (33 is odd); the normative half holds. `grep -n '^```' README.md` → 32 lines |
| AC2 | `## The legend` (:48), `### The five new cards` (:203), `### Structure, ownership, tests and change` (:296) are headings again, and the table at :52-103 renders as a table | **met** | now at `README.md:47`, `:202`, `:295`; a Python-Markdown render emits all three as `<h2>`/`<h3>×2` (18 → 21 headings) and the legend table as a real `<table>` (10 → 12 `<table>`; the second is the "Layer / Drawn when / What the reader sees instead" table at `:125`) |
| AC3 | "No prose between lines 40 and 327 is deleted or moved — **only the missing fence is added**" | **partial — met in substance, unmet in letter** | `git diff f0ed198 -- README.md` = one removed line, content exactly ` ``` `; zero prose words, table rows or headings changed anywhere in the file. But no fence was *added*. Both shapes satisfy AC1+AC2 (a closer inserted at `:41` yields an empty `<pre>`); the deletion was chosen because it leaves no empty code block — argued in report §2 and, in my view, correct. The letter of AC3 was not met; the deviation is disclosed and is the better document |
| AC4 | new `tests/test_docs.py::MarkdownFenceTests` toggling state on every `^``` ` line of **every `*.md` at the repo root**, fence count even, no `## ` heading inside an open fence | **met, with one narrowing** | class name matches; parity asserted for both root documents, plus "no fence left open at EOF", plus no `##`+-or-deeper heading inside a block, plus a third test pinning the legend table. **Narrowing:** `DOC_FILES` is a hardcoded tuple (`tests/test_docs.py:23`), not a root glob — verified: creating a third root `ZZTMP.md` with an unclosed fence leaves all three tests green. Harmless today (`ls -1 *.md` = `CLAUDE.md README.md`) but the guard will not cover a document added later |
| — | verification method: `pytest tests/test_docs.py -q` under 3.9 | **met** | `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_docs.py -q` → `3 passed` |

**Intent vs. reality:** the item's premise ("the span 40–327 was meant to be one code block,
close it") is wrong, and the implementer's judgement call is right — see §2.

---

## 2. Is deleting `:40` right? (the one visible risk in a 95 KB front page)

**Yes.** Reasons, each checked in the file rather than reasoned about:

1. **`:40` cannot be a needed opener.** Its next line (`:41`) is blank and `:42` is prose
   ("Pure standard library. No `npm`, …"). A code block is never one blank line long, and no
   content anywhere in `:41`–`:326` is code: prose, `---`, `## The legend`, a 51-row table,
   two `###` headings, and — at the end — a complete, well-formed ` ```json ` block at
   `:321`–`:326` (the `.zion/rules.json` shape). `:327` is that block's legitimate closer.
2. **The block it looks like it opens already exists and is already closed** at `:20`–`:28`
   (the six-subcommand list). `:40` is a leftover of an earlier arrangement, not a second
   block.
3. **Nothing was fused.** Enumerating every fence line before and after:

   | | base | now |
   |---|---|---|
   | pairs | `(20,28) (40,327) (419,426) (546,548) (865,867) (1161,1163) (1167,1170) (1198,1206) (1234,1238) (1244,1250) (1254,1257) (1317,1320) (1371,1374) (1380,1383) (1412,1416) (1461,1503)` + stray `322` | `(20,28) (321,326) (418,425) (545,547) (864,866) (1160,1162) (1166,1169) (1197,1205) (1233,1237) (1243,1249) (1253,1256) (1316,1319) (1370,1373) (1379,1382) (1411,1415) (1460,1502)` |
   | unclosed at EOF | none | none |

   Every base pair except `(40,327)` survives identically modulo the −1 shift, and `(321,326)`
   is the `rules.json` block that the old mis-pairing had absorbed. **Rendered proof that no
   block was fused or split:** all 15 non-mega `<pre>` elements of the base render are
   **byte-identical** in the current render (compared element by element), plus one new block
   (`rules.json`), minus the 22,569-character mega-block that used to swallow `:41`–`:326`.
4. **The author's intent is restored, not invented.** 21 real headings before, 21 real headings
   after, and now a renderer emits all 21. Nothing was added to the document; a structural
   accident was removed.

No other fence in the 95 KB file was touched — `git diff f0ed198 -- README.md` is one line.

---

## 3. Rendered output (reproduced, not taken on trust)

`markdown` 3.9 is installed (I confirmed: `python3 -c "import markdown"` → 3.9), so I rendered
`f0ed198:README.md` and the working `README.md` with `extensions=["fenced_code","tables"]` and
diffed the HTML myself.

```
bytes: base 109,405 -> cur 113,180
h1 1 -> 1     h2 13 -> 14     h3 4 -> 6     h4 0 -> 0
pre 16 -> 16  table 10 -> 12  p 132 -> 158  li 24 -> 35  a 5 -> 5
headings emitted: 18 -> 21
unified diff: 672 lines (+395 / -222)
```

- **Recovered headings confirmed.** Base emits 18 headings and none of them is `The legend`;
  the current render emits 21, in document order: `Zion`, `The legend`, `The five new cards`,
  `Structure, ownership, tests and change`, … (the three recovered ones appear immediately
  after `Zion`, exactly where the document puts them).
  *Caveat the report also makes:* a plain `want in html` check is **not** evidence here — the
  strings `The legend`, `The five new cards` and `Structure, ownership…` are present in the
  base HTML too, as escaped text inside the mega `<pre>`. Only the `<h2>`/`<h3>` extraction
  distinguishes them, and that is what I compared.
- **No `<pre>` swallowed prose any more, and none lost its prose.** The base's `<pre>` #2 was
  22,569 characters of table/heading/prose; the current #2 is the 306-character `rules.json`
  block. `pre` is 16 both ways.
- **Nothing else was removed from the render.** Of the 222 removed HTML lines, 221 are
  verbatim content of the old mega `<pre>` and the 222nd is its `<pre><code>` opening tag. No
  other element was deleted anywhere in the document.

---

## 4. Metrics — and `doc_lines` **+242** verified, not accepted

Measured through the analyzer's own entry point (`analyzer.parse.parse_file(path,"README.md",False)`),
base file extracted to a temp path so both readings run through the *same* reader:

| field | base | now |
|---|---|---|
| `logical_loc` | 1290 | **1289** (−1) |
| `physical_lines` | 1553 | **1552** |
| `doc_lines` | 938 | **1180** (+242) |
| floors | 18 | **21** |
| `confidence` / `balanced` / `parse_error` | high / True / `''` | high / True / `''` |

`summary.json` of the city I built agrees: `README.md -> [1289, 0]`, `CLAUDE.md -> [412, 0]`.

**Why +242, derived independently.** I re-implemented `parse/markdown.py`'s `scan()` (fence
rule + prose rule) and compared the two readings line by line, mapping base line *b* to
current line *b* (`b<40`) or *b−1* (`b≥40`):

```
prose lines that are new: 242      prose lines lost: 0
floors new: cur 47, 202, 295      delta logical: -1
every newly-prose line lies inside base 41..326
```

Of the 286 lines in the swallowed span: 36 blank, 1 fence marker (`:322`), 3 headings, 246
prose candidates — and the 4 JSON body lines (`:323`–`:326`) are inside the `rules.json` block
both before and after, so **246 − 4 = 242**. `doc_lines` going *up* is correct: the tail is no
longer discarded, so documentation the README always had became visible to the city. `logical_loc`
−1 is also exact: `markup.py:123-127` charges a "looks like a fence, cannot be one" marker to
`logical`, so base's ` ```json ` at `:322` was one logical line; after the fix it opens a block
and is structure instead.

---

## 5. Documented counts — full sweep of the repo

Grepped every tracked file (`git grep`) plus an unfiltered sweep of `README.md`, `CLAUDE.md`,
`docs/`, `viewer/`, `analyzer/`, `tests/`, `tools/`, `zion.py`, `.github/`, `.improve/` for
`1553`, `1552`, `938`, `1180`, `1290`, `1289`, `101`, `18/21/22/24 headings`, `33 fences`,
`floors`, `modules`, `tests`.

### Stale — and one of them is caused by this change

| file:line | text | status |
|---|---|---|
| `README.md:1181` | "The suite is **458 tests across 20 modules** as of this revision" | **newly invalid**: base had exactly 20 `tests/test_*.py`; there are now **21**. The reproduction command two lines above it (`README.md:1168`, `ls tests/test_*.py \| wc -l`) now prints `21`, contradicting `:1181`. The "458" half was *already* stale at base (507) — pre-existing, not this change |
| `CLAUDE.md:37` | "Tests (458 tests in 20 modules, stdlib only…)" | same: the **20 modules** is newly invalid; 458 was already stale |
| `analyzer/parse/markup.py:64` | "this reader once measured its own **1,553-line** README at 2 floors and 101 documentation lines" | stale length (the file is 1,552 lines). Defensible as a past-tense record of what the *pre-recovery* reader measured, and it is the justification IMP-033's recovery exists for — but it is the same number the change treated as *live* in `CLAUDE.md:125`, so the two parallel texts now differ in currency. Disclosed in report §5/§8; I would accept it, and note that `CLAUDE.md:125-127` and this docstring now describe the same event differently |
| `.improve/REPO_PROFILE.md:156` | "an unclosed fence hides the whole tail (**this repo's own README**)" | now false of this repo. Orchestrator-owned rulebook; §9 is the "grounded findings" table and this row should be retired or re-pointed at the pre-fix state |

### Pre-existing staleness this change makes worse by one, but which was already noise

- `README.md:1181`, `README.md:1499` (`458 stdlib tests`), `CLAUDE.md:37`, `.improve/REPO_PROFILE.md:41-43` (`Ran 458 tests`, `461 passed`, `22 test files`) — all describe the suite, which is 510 (`unittest`) / 513 (`pytest`) / 21–23 modules. Every one was stale before this change.
- **README line-number pointers ≥ 40 are now off by one**: 18 in `docs/FEATURES.md`, 10 in `docs/FEATURE_IMPROVEMENTS.md`, 1 in `.improve/REPO_PROFILE.md` (28 total). Spot-checked: `docs/FEATURE_IMPROVEMENTS.md:195` cites `README.md:938` as *"139 stdlib tests"*; `README.md:938` today is cipher prose (FIPS-197 / NIST GCM). These pointers are already stale by hundreds of lines, so a −1 is inside existing noise. Declined deliberately (report §5) — correct call, and IMP-033's own notes already concede the same pointers are "stale by ~50 lines and untracked".
- `.improve/FEATURES.md:296-302` (IMP-091's own body/index) still cites `:40`, `:327`, `:48`, `:203`, `:296`, "it is 33 today" and "the file has 21 headings". **I checked that this is not an implementer edit**: `git log -S` shows every one of those strings entered at `6943287` (the initial backlog) and no later commit changed them — the implementer did not touch `.improve/FEATURES.md`, and IMP-033 likewise did not. It is the coordinator's file and is rewritten when the item closes.

**What the implementer's own audit got right:** `CLAUDE.md:125` really was the only *live*
README-metric count, and the rewrite (`CLAUDE.md:125-127`) is correct, keeps the historical
2 floors / 101 doc lines claim, and states the measured 21 floors / 1,180 doc lines. What it
missed is the module count — its §5 sweep looked for README *metrics*, not for counts the
item's own new test file moves.

---

## 6. `tests/test_docs.py` — is it load-bearing? (verified by re-breaking the file)

I copied `README.md` aside (sha1 `81daf08c…`), re-inserted the exact orphan ` ``` ` at `:40`
with nothing else changed (fence count back to 33, marker list back to base's
`[20,28,40,322,327,…,1503]`), and ran the test:

```
FAIL test_every_root_document_balances_its_fences
     1 != 0 : README.md has an odd number of fence lines: [20, 28, 40, 322, 327, …]
FAIL test_no_section_heading_sits_inside_a_code_block
     [(48, '## The legend'), (203, '### The five new cards'),
      (296, '### Structure, ownership, tests and change')] != []
FAIL test_the_readme_legend_table_renders_as_a_table
     True is not false : ## The legend (line 48) is inside the code block opened at line 40
Ran 3 tests … FAILED (failures=3)
```

**3 of 3 fail on the broken document and pass on the fixed one — the guard is not vacuous.**
`README.md` was then restored from the byte copy and re-hashed to `81daf08c…`; the final diff
is the single deleted line.

Quality notes: stdlib only (`os`, `re`, `unittest`, `support.ROOT`); `from __future__ import
annotations` (`:15`); `unittest.TestCase` in `tests/test_*.py` — all four rulebook bullets in
§6. Its closer rule is deliberately `markup.py`'s rather than CommonMark's and says so in the
docstring (`:9-12`), so the test and the parser cannot disagree. It scopes the heading assertion
to `##`+ (`:54`) and says why (`:181-183`) — `README.md:1414` is a genuine `#` shell comment
inside the *legitimate* bench block; asserting on `#` would force a lie. Two nits: the
hardcoded `DOC_FILES` tuple (§1, AC4) and the fact that the parity assertion is blunt — it fires
on any *added* fence line, balanced or not.

---

## 7. `selftest --check` — the claim "the gate compares by value" is true

Read the gate (`zion.py:637-657`): for each line of `README.md`/`CLAUDE.md`, for each
`(key, anchor)` in `DOC_CLAIMS` (`zion.py:469-474`), if the **anchor regex** matches the line it
collects *every* integer on that line and requires `counts[key]` to be among them. Line numbers
only affect the printed `file:line`; they are never compared. So deleting a line cannot silently
break the gate — it can only move the reported position.

Verified end to end:

```
$ python3 zion.py selftest --check        # exit 0, 8/8 documentation gates ok
      ok  README.md:1239   ok  README.md:1240   ok  README.md:1259
      ok  CLAUDE.md:63 (×2)  ok  CLAUDE.md:73  ok  CLAUDE.md:74  ok  CLAUDE.md:78
```

The README lines did shift `1240/1241/1260 → 1239/1240/1259` exactly as claimed, and every one
of them still carries the derived value **as a claim, not coincidentally**:

```
README.md:1239  key=plain      value=153  numbers-on-line=['153']
README.md:1240  key=encrypted  value=161  numbers-on-line=['161','153']
README.md:1259  key=sites      value=200  numbers-on-line=['200','157']
```

(no line-number references on those lines, so the shift could not have created a spurious
match). Derived totals unchanged: 157 distinct / 200 sites / 153 plain / 161 encrypted.
Pre-existing fragility, unchanged by this diff and not a finding: the gate accepts *any*
integer on an anchor line, so a coincidental match would pass silently.

---

## 8. Discipline

- **Files touched:** `README.md` (1 line deleted, content ` ``` `), `CLAUDE.md`
  (4 lines: −1/+3, one sentence rewritten), `tests/test_docs.py` (new, 99 lines),
  `.improve/reports/impl-IMP-091.md` (new). `git status` confirms exactly these.
- **New test file footprint — justified.** AC4 names
  `tests/test_docs.py::MarkdownFenceTests` explicitly, and the file did not exist. The extra
  third test (legend table, `:81-96`) is ~15 lines and is disclosed. No scope creep into
  anything else.
- **No debug leftovers:** grep for `TODO|FIXME|XXX|print(|pdb|breakpoint|console.log` in
  `tests/test_docs.py` → none. No scratch files in the tree.
- **No writes into `vendor/`, `out/`, `.improve/artifacts/`'s committed surface:**
  `out/` is `.gitignore:2` and its mtime is Sep 25 (pre-existing city from an earlier session);
  `vendor/` Sep 22; `.improve/artifacts/` is excluded via `.git/info/exclude:49`, and the city I
  built for verification went there, not into a tracked path. `git status --short` shows no
  generated files.
- **No secrets, no mass reformatting** — a one-line deletion cannot reflow anything.
- **Report accuracy:** every measured number in `impl-IMP-091.md` that I checked reproduced
  (fence inventory, 21/22 headings, pre 16→16, table 10→12, h1/h2/h3 1-13-4→1-14-6, 109,405 →
  113,180 bytes, 1290/938/18 → 1289/1180/21, `summary.json` `[1289, 0]`, gate shift, 507 → 510,
  3/3 non-vacuity). Two inaccuracies, both trivial: the §7 build line says **136** buildings
  where I measure **137** (their 135 baseline was taken before `.improve/reports/impl-IMP-091.md`
  itself existed — 135 + `tests/test_docs.py` + the report = 137; `.improve/reports/*.md` are
  walked as buildings), and §5's "searched and found clean" is true as worded but misses the
  module count in §5 above.

---

## 9. Hard rules

- **Docs-only:** yes — `README.md`, `CLAUDE.md` (documentation) plus one test file and two
  report files. No `analyzer/`, `viewer/`, `zion.py`, schema or emitter change.
- **Stdlib only:** yes (`os`, `re`, `unittest`).
- **Python 3.9:** the whole suite ran on the local `Python 3.9.6`; the item's pytest method
  also passes (`pytest tests/test_docs.py -q` → 3 passed).
- **No generated files committed:** yes (§8).
- **Gated documented counts:** `selftest --check` exit 0.

---

## 10. Commands run (each ≤ 10 min, all green)

| command | result |
|---|---|
| `python3 zion.py selftest --check` | **exit 0**, 8/8 documentation gates ok, derived totals unchanged |
| `python3 -m unittest discover -s tests -p 'test_docs.py' -q` | `Ran 3 tests … OK` (and **3 failures** with the stray fence re-inserted) |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | `Ran 510 tests … OK` (154.7 s) |
| same, with `tests/test_docs.py` moved out | `Ran 507 tests … OK` (177.8 s) — **baseline confirmed** |
| `pytest tests/test_docs.py -q` (3.9) | `3 passed` |
| `python3 -m unittest discover -s tests -p 'test_parsers.py' -q` | `Ran 65 tests … OK` (IMP-033) |
| `… -p 'test_emit.py' -q` | `Ran 97 tests … OK` (IMP-063) |
| `… -p 'test_architecture.py' -q` | `Ran 45 tests … OK` |
| `python3 zion.py build . -o .improve/artifacts/verify-imp091` | **exit 0** — 137 buildings / 21 districts, 5.5 MB source, 9.2 MB |
| `node tools/verify_city.mjs --city .improve/artifacts/verify-imp091 --out .improve/artifacts/shots-imp091` | **exit 0** — 15 states, `statesRed 0`, `selfTest 153/153 complete=true ok=true`, 0 console errors, 0 page errors |
| my own render / fence / metric scripts | `/tmp/render_diff_091.py` and throwaway audits; nothing written into the repo |

---

## 11. Findings summary

1. **Stale documented count, minor, one-line fix.** `README.md:1181` and `CLAUDE.md:37` say the
   suite is "458 tests across **20 modules**". Base had exactly 20 `tests/test_*.py`; the item's
   own AC4 added the 21st, and `README.md:1168`'s `ls tests/test_*.py | wc -l` now prints 21.
   Fix: "21 modules" in both places (the "458" was already stale before this change and is not
   this item's debt). If the coordinator prefers to batch the suite-count refresh with the other
   items that added tests, say so and it is not a blocker.
2. **AC3 unmet in letter, disclosed.** The spec said "only the missing fence is added"; a fence
   was deleted. No prose was deleted or moved, AC1/AC2/AC4 are met, and the alternative shape
   (insert a closer at `:41`) would satisfy AC3's letter at the cost of an empty `<pre>` on the
   project's front page. Judgment: the deletion is right; the spec's AC3 phrasing is the defect.
3. **AC4 narrower than written.** `tests/test_docs.py:23` hardcodes `DOC_FILES =
   ("README.md", "CLAUDE.md")` instead of globbing every root `*.md`. Verified: a third root
   markdown file with an unclosed fence passes all three tests. Today the tuple is complete.
4. **Informational.** `analyzer/parse/markup.py:64` still says "1,553-line README" (now 1,552);
   defensible as a historical record, disclosed by the implementer, but inconsistent with the
   currency `CLAUDE.md:125-127` was rewritten to.
5. **Informational.** `.improve/REPO_PROFILE.md:156` still points at "this repo's own README" as
   the unclosed-fence example; that example is now fixed. 28 `README.md:NNN` pointers in
   `docs/` are off by one, inside pre-existing staleness of hundreds of lines (spot-checked).
6. **Informational.** `.improve/FEATURES.md`'s IMP-091 body still cites the pre-fix positions
   (`:40`, `:327`, `:48`, `:203`, `:296`, "33 today"). Verified untouched by this implementer
   (all those strings date to `6943287`); it is the coordinator's file.
7. **Informational.** `impl-IMP-091.md:205` reports 136 buildings; I measure 137 (the report file
   itself is a walked building). No defect.

Nothing here blocks the commit. My recommendation: apply finding 1 (two words) and, if the
coordinator wants the rulebook honest, findings 4 and 5.