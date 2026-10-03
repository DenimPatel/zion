# impl-IMP-091 — close the unclosed code fence at `README.md:40`

**Status:** implemented, uncommitted, unpushed. Nothing outside `README.md`, `CLAUDE.md` and the new
`tests/test_docs.py` was touched. `vendor/`, `out/`, `.improve/artifacts/` untouched (a city was built
*into* `.improve/artifacts/verify-imp091/`, which is gitignored).

---

## 1. The numbers, verified before touching anything

All four claims re-measured on `HEAD` (`f0ed198`):

| Claim | Measured | Verdict |
|---|---|---|
| fence opens at `README.md:40` | line 40 is exactly ` ``` `, preceded by the prose paragraph at :36-39 | true |
| fence closes at `README.md:327` | with `markup.py`'s closer rule (same char, >= length, nothing after the run), the opener at :40 closes on :327 — the ` ```json ` at :322 carries an info string and therefore cannot close it | true |
| `README.md` has 22 `^#{1,6\} ` headings | `grep -c '^#\{1,6\} ' README.md` = **22** | true, with a caveat below |
| exactly 3 headings (`:48`, `:203`, `:296`) inside the fence | yes | true |

**The caveat, and it matters for the acceptance criterion.** Of the 22 matching lines, **21 are
headings**; the 22nd, `README.md:1415`, is a shell comment *inside a balanced code block*
(`# then serve it and read ?bench=1, or ?selftest=1`, inside the 50,000-file bench block opened at
:1412). So:

- real headings in the file: **21**
- `^# ` lines matching the naive pattern: 22 (this reconciles `FEATURES.md`'s corrected "21 headings"
  with the task's and `recon-cli-docs.md`'s "24"/"22")
- headings a renderer emitted **before** the fix: **18**
- headings a renderer emits **after** the fix: **21** — i.e. the true intended count, every real
  heading, and not 22.

`CLAUDE.md` is clean already: 6 fence markers, 3 balanced blocks, 5 headings, 0 swallowed.

## 2. Judgement of intent: the opener was malformed, not a missing closer

The item's own wording ("only the missing fence is added") assumes the span `:40`-`:327` was meant to
be one long code block. It was not. The evidence:

1. The fence at `:40` has **no info string and no body**. The next line, `:41`, is blank, and `:42`
   is prose ("Pure standard library. No `npm`, no `node_modules`, …"). A code block is never one
   blank line long.
2. The command block the reader expects at `:40` **already exists and is already closed** at
   `:20`-`:28` (the six-subcommand list). `:40` is a leftover from an earlier arrangement of the
   same material — a duplicate closer's twin, not a new block.
3. The content the span would have to swallow is not code: `:42`-`:44` prose, `---`, `## The legend`
   at `:48`, a **52-row table** at `:52`-`:103`, then `:203` and `:296` headings, then `:321`-`:326`
   a ` ```json ` block that is *itself* a complete, well-formed block (the `.zion/rules.json` shape).
   Nothing in 287 lines reads as one code block; a renderer that honoured it would emit one `<pre>`
   containing a table and three headings.
4. Therefore the block that "belongs" at the end is not `:327` either — `:327` is the legitimate
   closer of the `rules.json` block that opens at `:321`, and treating it as the closer of a
   zero-length block at `:40` is precisely the mis-pairing `parse/markup.py` documents.

**The fix: delete the one orphan opener line.** One line, one character-class, no prose touched, no
line moved, nothing reformatted. The alternative shape (insert a closer at `:41`, keeping the
opener) would also balance the fence count but would leave a visible **empty code block** between
the `serve` paragraph and "Pure standard library", and would keep a fence that opens nothing. I
deleted rather than closed. `recon-cli-docs.md` I41 independently reached the same conclusion
("Delete the stray ``` that opens a fence never closed before line 327").

### Lines changed

| File | Line | Change |
|---|---|---|
| `README.md` | old `:40` | deleted the orphan ` ``` ` (was the sole content of its line) |
| `CLAUDE.md` | `:125` (now `:125`-`:127`) | documented count refreshed — see §5 |
| `tests/test_docs.py` | new file | `MarkdownFenceTests`, the item's AC4 regression guard — see §6 |

`git diff --stat` = `README.md | 1 -` and `CLAUDE.md | 4 +-`; nothing else. The file is 1,552 lines
(was 1,553), so every README line below `:40` shifts **up by one**.

## 3. Headings and code blocks, before and after

Structural audit (throwaway script over `^(\s{0,3})(`{3,}|~{3,})(.*)$`, the same rule
`parse/markup.py` uses, plus a Python-Markdown render of both revisions — `markdown` 3.9 turned out to
be installed, so the HTML diff was real, not structural inference):

| | before | after |
|---|---|---|
| lines | 1,553 | 1,552 |
| fence lines (`^``` `) | 33 (**odd**) | 32 (**even**) |
| balanced code blocks | 16 | **16** (none merged, none lost, none empty-bodied) |
| `^#\{1,6\} ` lines | 22 | 22 |
| headings a renderer emits | 18 | **21** |
| headings hidden in a code block | `:48`, `:203`, `:296` (+ `:1415`, a shell comment inside the *legitimate* bench block at `:1412`-`:1416`, which is correct as code) | `:1415` only |
| unterminated fence at EOF | none (`:40`/`:327` paired) | none |
| `<pre>` in rendered HTML | 16 | **16** (the giant block is gone, the `rules.json` block became one: −1 +1) |
| `<table>` in rendered HTML | 10 | **12** (the legend table at `:52` and a second table at `:127` are back) |
| `<h1>/<h2>/<h3>` in rendered HTML | 1 / 13 / 4 | 1 / 14 / 6 |

Headings that appear in the HTML only after the fix, verbatim from the diff:

```
+ The legend
+ The five new cards
+ Structure, ownership, tests and change
```

Nothing else changed in the rendered document: `pre` is 16 both ways, so **no code block anywhere in
the file was broken or merged by the edit**, and the `:20`-`:28` command block, the bench block and
the `rules.json` block are all intact. Rendered HTML went 109,405 -> 113,180 bytes.

## 4. `README.md`'s own measured metrics, before and after

Measured through the analyzer's own entry point (`analyzer.parse.parse_file`, which is what
`metrics.py:649` uses for every building), plus cross-checked against the built city's
`summary.json`, which records `README.md -> [1289, 0]`:

| field | before | after | delta |
|---|---|---|---|
| `logical_loc` | 1,290 | **1,289** | −1 |
| `physical_lines` | 1,553 | **1,552** | −1 (the deleted line) |
| `doc_lines` | 938 | **1,180** | **+242** |
| floors | 18 | **21** | +3 (`:48`, `:203`, `:296`) |
| `confidence` | `high` | `high` | unchanged |
| `balanced` | `True` | `True` | unchanged |
| `parse_error` | empty | empty | unchanged |

Why each moved, from `markup.py`'s own state machine:

- **`logical_loc` −1.** Before, the ` ```json ` *opener* at `:322` sat inside the `:40`-`:327` block,
  where a run that cannot be a fence "is a line of the document, so it counts as one" — so it was
  charged to `logical`. After the fix it opens a block and is structure instead, while its closer
  (`:326`, previously the `:40` block's closer) is charged nothing. One line, one unit.
- **`doc_lines` +242.** Prose inside the old `:40`-`:327` span was fence body: counted as `logical`,
  never as prose. Read as markdown it is prose again (the three headings become floors, the rest 242
  lines become documentation). This is the number the fix is really about — **the documentation
  lines the README always had were invisible to the city.**
- **floors +3**, exactly the three hidden headings. No `parse_error` either way: before, the stray
  opener *did* pair (at `:327`), so IMP-033's recovery never fired and nothing was disclosed as a
  fault — the defect was silent to the analyzer while being fatal to every Markdown renderer.

This is the "opposite direction" the item predicted, and it lands one line below the pre-IMP-033
reading: `logical_loc` 1,289 is the number the *old* mis-pairing reader also produced (with 2 floors
/ 101 doc lines), so height returns to its pre-recovery value while floors and documentation go up.
**No invariant regressed:** height is still `logical_loc`, and the file is still balanced.

## 5. Documented counts that had to move

Exactly one, and it is a `CLAUDE.md` count, not a README one.

- **`CLAUDE.md:125`** quoted README's own metrics as a live figure: "…cost this repository its own
  1,553-line README (2 floors, 101 documentation lines; now 18 floors, 938)." The clause sits inside
  the paragraph explaining IMP-033's recovery, so the historical claim (2 floors / 101 doc lines,
  measured by the pre-recovery reader) has to stay — but "now 18 floors, 938" and "1,553-line" were
  live numbers that this change invalidates. Rewritten to keep the history and state the current
  derived figures: the recovery read the file back at 18 floors / 938, the stray opener has since
  been deleted, and the fence-balanced file measures **21 floors, 1,180 documentation lines**.
  Both new numbers are `README.md`'s measured values, not estimates.

Searched and found clean: `README.md`, `docs/FEATURES.md`, `docs/FEATURE_IMPROVEMENTS.md`,
`docs/VISUALIZATION_ROADMAP.md` and `tests/*.py` quote none of `1290 / 1289 / 938 / 101 / 18 / 21 /
1,553` as README metrics.

Deliberately **not** changed, and why:

- **`analyzer/parse/markup.py`'s docstring** says "this reader once measured its own 1,553-line
  README at 2 floors and 101 documentation lines". That is a past-tense record of what the
  *pre-recovery* reader measured — it is the justification for the recovery existing, it is already
  hedged with "once", and rewriting it would falsify the claim it is making. Its "1,553-line"
  descriptor now reads as the file's length *at the time of that measurement*. Left alone on
  purpose; flagged here so nobody calls it an oversight.
- **README line-number pointers in `docs/FEATURES.md` (19) and `docs/FEATURE_IMPROVEMENTS.md` (10)**
  are `Where:` pointers inside *other backlog items*, and every one below `:40` is now off by one.
  Re-pointing them is editing other items' text (out of scope) and most are already stale by tens of
  lines by their own admission. Noted, not touched.
- **`.improve/FEATURES.md`** — the orchestrator owns it; its `:40`/`:327`/`:48`/`:203`/`:296`
  references all remain correct after the deletion *except* that lines below `:40` moved up one
  (`## The legend` is now `:47`). Its acceptance criterion 4 wanted the test, which landed in
  `tests/test_docs.py` (§6); the item body and index are untouched.

## 6. The regression guard (item AC4)

`tests/test_docs.py` did not exist (the item allows for this: "may not exist yet — check"); nothing
in the suite covered Markdown structure. New `MarkdownFenceTests`, three tests, stdlib only,
`from __future__ import annotations`, `unittest.TestCase`, `python3 -m unittest discover` compatible:

1. `test_every_root_document_balances_its_fences` — over every `*.md` at the repo root (there are two:
   `README.md`, `CLAUDE.md`), asserts the fence-line count is even *and* that no fence is left open
   at EOF under the corrected closer rule.
2. `test_no_section_heading_sits_inside_a_code_block` — asserts no `##`-or-deeper heading falls inside
   a block. Scoped to `##`+ deliberately: `README.md:1414` is a genuine `#` shell comment inside the
   bench block, and asserting on `#` too would force a lie about it.
3. `test_the_readme_legend_table_renders_as_a_table` — the regression itself: `## The legend` is not
   inside any code block, and the separator row four lines below it is a real `|---|` table rule.

**Proven load-bearing, not decorative:** with the orphan ` ``` ` re-inserted at `:40` and nothing
else changed, all three fail — parity, the hidden-heading list
(`[(48, '## The legend'), (203, '### The five new cards'), (296, '### Structure, ownership, tests and change')]`)
and "## The legend (line 48) is inside the code block opened at line 40". `README.md` was then
restored from a byte copy; the final diff is the one line.

## 7. Every command, with its result

| Command | Result |
|---|---|
| `grep -c '^#\{1,6\} ' README.md` | `22` (21 real + 1 shell comment in code) |
| `grep -c '^```' README.md` | `33` before -> `32` after (**even**) |
| throwaway fence/heading audit, `README.md` + `CLAUDE.md` | see §1, §3 |
| `analyzer.parse.parse_file("README.md")` | before `logical_loc 1290 / doc_lines 938 / 18 floors / high / balanced`; after `1289 / 1180 / 21 floors / high / balanced` |
| `python3 -m markdown` render of `HEAD:README.md` vs working `README.md` (`extensions=["fenced_code","tables"]`) | `h1/h2/h3` 1/13/4 -> 1/14/6; `pre` 16 -> 16; `table` 10 -> 12; three new headings |
| `python3 zion.py selftest --check` | **exit 0**, before and after. 157 distinct / 200 call sites / 153 plain / 161 encrypted; 8/8 documentation gates `ok`. The three README gate line numbers moved `1240/1241/1260 -> 1239/1240/1259`, which is the gate doing what `zion.py:467` promises — "a line that matches an anchor is compared by value, never by position" |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | baseline **Ran 507 … OK** (134 s) -> after **Ran 510 … OK** (161 s). +3, all mine; no test hardcoded a README number that this change invalidates |
| `python3 -m unittest discover -s tests -p 'test_docs.py' -v` | `Ran 3 tests … OK` |
| `python3 zion.py build . -o .improve/artifacts/verify-imp091` | exit 0 before and after. 135 -> **136** buildings / 21 districts, 5.5 MB source, 9.1 -> 9.2 MB, ~5.4 s. The +1 building is the new `tests/test_docs.py` |
| `summary.json` in the new city | `README.md -> [1289, 0]`, `CLAUDE.md -> [412, 0]` — the emitted city agrees with the direct measurement |
| `tools/verify_city.mjs` (node harness) | **not run** — no `analyzer/emit.py`, schema or `viewer/` change; only the input document changed, and the city builds and loads from the same emitter as every baseline run. Node is also off the default PATH (needs `/Users/pvrun/.nvm/versions/node/v24.21.0/bin`) |

## 8. Uncertain / disclosed

- **"22 headings" is a pattern count, not a document count.** The document has **21** headings. I
  report 21 as the intended count; anyone asserting 22 is counting a shell comment inside a code
  block. My structural script deliberately reports both numbers rather than hiding the discrepancy.
- **`recon-cli-docs.md`'s "24 headings"** was wrong (it counted the shell comment *and* `:384`,
  `:462`, `:550`, `:601` twice over); `FEATURES.md`'s corrected "21" is right. Nothing here depends
  on which recon number is used.
- **Nothing was deleted but the fence line.** Verified by `git diff`: one removed line, whose entire
  content was three backticks. Not one prose word, table row or heading changed anywhere in the
  1,552-line file, and no other fence in it was touched (block spans before/after are identical
  apart from the shift).
- **`doc_lines` +242** is a much larger movement than the one deleted line explains, and it is not a
  regression: the prose those lines always were simply stopped being fence body. It is the metric
  most sensitive to this fix, and the number now published in `CLAUDE.md` is the measured one.
- **The `analyzer/parse/markup.py` docstring's "1,553-line README"** is now a historical descriptor
  rather than the file's current length (§5). Left deliberately; if a reviewer wants it, the fix is
  one word ("its own 1,552-line README", with the old figures re-labelled as the pre-recovery
  reading), not a re-derivation.
- **A future edit that adds a ` ``` ` line to `README.md` will fail all three new tests**, which is
  the point; the parity assertion is a blunt instrument that will also fire on an intentionally
  balanced-but-indented fence only if that fence is malformed. It implements the closer rule the
  analyzer itself uses, so the test and the parser cannot disagree about what a fence is.