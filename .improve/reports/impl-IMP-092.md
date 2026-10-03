# impl-IMP-092 — add an install-and-prerequisites section (attempt 2: accuracy pass)

**Status:** implemented, uncommitted, unpushed. Three files touched: `README.md`, `CLAUDE.md`,
`tests/test_docs.py`. The derivation work from attempt 1 is preserved unchanged in behaviour —
no floor constant, no `LATE_STDLIB` entry, no existing assertion was altered. This pass fixed three
accuracy defects the verifier upheld, addressed two disclosed weaknesses by wording, and added one
derivation test plus one derived-figure pattern. Nothing in `zion.py`, `analyzer/` or `viewer/` was
edited; `vendor/`, `out/` and `.improve/artifacts/` were not written to. `.improve/FEATURES.md`
status left alone for the orchestrator.

---

## 0. What this pass is, in one line

Attempt 1 shipped a correct section with one false sentence, a paragraph 50 lines earlier
recommending the exact mistake the section warns about, and a stale test count in the same file.
All three are now fixed; **no derivation was weakened and no prose gate was faked.**

---

## 1. Defect 1 — the false sentence at the subcommand list

`README.md:66` (old) said every subcommand "takes the path of a repository to read". False:
`zion.py:724-733` attaches the `repo` positional only to `stats`/`build`/`serve`/`report`.

**Fixed text** (`README.md:67-73` now):

```
`--help` prints every subcommand there is — `stats`, `build`, `serve`, `report`,
`bench`, `selftest`. `stats`, `build`, `serve` and `report` take the path of a
repository to read; `bench generate` writes a synthetic one instead, and
`selftest` takes no path at all. Nothing else is required, and nothing else is
asked for. …
```

**Why this wording.** The claim is now true of all six subcommands and says what the other two
do instead, so a newcomer is not left guessing:

| Subcommand | `repo` positional | What the sentence now says |
|---|---|---|
| `stats`, `build`, `serve`, `report` | yes (`zion.py:672`) | takes the path of a repository to read |
| `bench` | no — positional is `action`, `choices=["generate"]` (`zion.py:725`) | `bench generate` writes a synthetic one |
| `selftest` | no — only `--check` (`zion.py:731`) | takes no path at all |

`bench generate` is not a guess: `cmd_bench` (`zion.py:447-453`) calls
`bench/generate_repo.py`'s `generate()`, so it writes a synthetic repository rather than reading
one. `--help`'s help string for `bench` says "synthetic scale benchmark" and for `selftest`
"derive the viewer's self-test total from the tree" — neither reads a repository.

### The gate that goes with it

**`tests/test_docs.py::PrerequisitesTests::test_only_the_subcommands_that_take_one_are_described_as_taking_a_repo`**,
with helper `_subcommands_taking_a_repo()`. The set of subcommands that take a repository path is
**derived from the parser**, by probing `parser.parse_args([name, "zion-doc-probe"])` and keeping the
names where `args.repo` comes back equal to the probe — so it is argparse's own rejection that
discriminates (`bench` rejects the probe because `action` has a fixed choice set; `selftest` has no
positional), not a re-implementation of the grammar. stdout/stderr are redirected into an
`io.StringIO` so the probe does not print usage into the test output.

The test then requires that the set of subcommands the section *describes as taking a path* equals
that derived set. It fails **in both directions**, which I measured (see §5):

- naming a path for a subcommand that has none (the original defect);
- omitting a subcommand that does have one.

---

## 2. Defect 2 — the `:34` / `:87` contradiction (highest value)

**Before.** `README.md:34` read "Pass `-o ./out` for the old location." A newcomer following the
quickstart is standing in the repository they are analyzing, so that recipe is precisely the
self-amplification `README.md:95-97` warns about. Nothing in either place referenced the other.

**Resolution: `:34` is now safe on its own terms and points at the section.** The advice was changed
*and* cross-referenced, rather than only annotated, because a reader who never scrolls to `:95`
must still not be led into the trap.

```
be standing in. Pass `-o ../out`, or any other path, for a location of your own — but keep `-o`
*outside* the repository you are analyzing, because a city written inside it becomes part of that
repository's next build. See *Install and requirements* below.
```

Three changes in one sentence: the example path is now **outside** the repository (`../out` rather
than `./out`), the reason is given in the same words the section uses ("becomes part of that
repository's next build" ↔ "joins the next build's input"), and it names where the full caveat
lives. The cross-reference is plain text, not a link — this repository contains **zero** in-page
anchor links (`grep -rn '](#'` → nothing), so adding one would have been the only such link in the
file and a renderer-dependent risk. Verified after the edit: `href="#` count still 0.

**The new claim was measured, not asserted.** On a fresh `git init`-ed 3-file fixture:

| Command (run from inside the analyzed repo) | run 1 | run 2 | run 3 |
|---|---|---|---|
| `build . -o ./out` (what `:34` used to recommend) | 47 files | **149 files** | — |
| `build . -o ../out` (what `:34` now recommends) | 47 files | 47 files | 47 files |

The analyzed repo itself stayed at 3 files throughout the second sequence, and `build .` with no
`-o` (the cache directory) ran twice cleanly. So the new sentence's two halves — "keep `-o`
outside" and "it becomes part of that repository's next build" — are both literally true, and the
contradiction between `:34` and the section is gone: `:34` no longer recommends anything the section
forbids.

---

## 3. Defect 3 — the stale, ungated count

`README.md:1543` (old `:1543` in attempt 1's numbering) said `tests/   458 stdlib tests`, 318 lines
below the `518` that change had corrected and gated. `SUITE_SIZE` only matched
`N tests across|in N modules`, so the gate could never see it.

**Routed through the same derivation rather than retyped.** A second pattern was added and asserted
in the same test method, so both phrasings are held by the one `_suite_size()` call:

```python
SUITE_SIZE = r"(\d[\d,]*)\s+tests\s+(?:across|in)\s+(\d[\d,]*)\s+modules"
# The repository-tree listing states the same figure with no module count beside
# it ("tests/   N stdlib tests"), hundreds of lines from the sentence above.  It
# sat there in a stale number for the whole life of this test and nothing noticed,
# because the phrasing above is the only one this module looked for.
SUITE_SIZE_BARE = r"(\d[\d,]*)\s+stdlib tests\b"
```

`test_the_documented_suite_size_is_the_suite` now asserts both, in both documents, in one
`subTest` per document. The existing `SUITE_SIZE` behaviour is untouched — the second pattern is an
addition, so no document phrase that was checked before is now unchecked.

**The number moved, and I checked whether that is the only count left.** The suite grew by one test
(the new repo-path gate), so all three documented figures were re-derived:

| Location | Before | Now |
|---|---|---|
| `README.md:1233` | 518 tests across 21 modules | **519 tests across 21 modules** |
| `CLAUDE.md:37` | 518 tests in 21 modules | **519 tests in 21 modules** |
| `README.md:1551` (tree listing) | 458 stdlib tests | **519 stdlib tests** |

**No other documented count in either document contradicts these.** `grep -nE '\b(458|461|307|510|516|517|518|520)\b' README.md CLAUDE.md`
returns **nothing** — every one of those stale numbers is gone from both files. A wider sweep for
`N modules` / `N test files` returns only the two gated sentences above. `docs/FEATURES.md`,
`docs/VISUALIZATION_ROADMAP.md` and `.improve/REPO_PROFILE.md` still carry 458/461/307/307, but
those are a dated planning document, a dated roadmap and a regenerated recon artifact respectively
— all outside this change's blast radius and all explicitly the general rot problem IMP-144 owns.
The one inside the blast radius, `README.md:1551`, is now gated.

---

## 4. The two disclosed weaknesses

### 4a. The floor check is a table, not a proof — now said plainly

The brief asked for the *documented rationale* to state what the check does and does not prove.
Two places now do, because the reader and the contributor are different readers.

**In the README** (`README.md:75-84`), the rationale paragraph gained the two facts a reader was
being invited to over-infer:

```
The 3.9 floor is a tested one, not a hopeful one: the suite is run on a 3.9
interpreter, and nothing under `zion.py` or `analyzer/` uses a standard-library
feature newer than 3.9 except behind a fallback for its absence. That makes 3.9
a *supported* floor rather than a proven minimum — nothing in the tree needs 3.9
either, so an older interpreter is untested here rather than known broken. The
workflow that publishes the vLLM city (`.github/workflows/pages-vllm.yml`) builds
on **Python 3.12**; it builds a city but never runs the tests, so what holds 3.9
in place is running the suite on a 3.9 interpreter. What that run cannot show is
that anything older fails: a post-3.9 feature used without a fallback is caught
when the suite reaches it on 3.9, not by reading the sources.
```

**In `_derived_floor`'s docstring**, where the answer is computed: what it proves (it cannot
*understate* the floor — every unguarded name in `LATE_STDLIB` raises it, and `ast.parse` by the
running interpreter makes a post-3.9 *syntax* form fatal regardless of the table), and what it
cannot (it cannot be trusted to *overstate* it), naming both holes the verifier demonstrated —
`LATE_STDLIB` being a hand-kept list that `typing.override` and `Path.walk` pass unflagged, and
`guarded` being per module rather than per use so one guarded import exempts every later use of
that name in the file.

The module docstring of `tests/test_docs.py` states the same boundary at file level, including the
half that is *not* covered (English), and names IMP-146 as the owner of closing it.

**I did not restructure the guard logic, and here is the measured reason.** Keying `guarded` by line
instead of by name — the verifier's suggested one-line fix — was evaluated and **rejected on
evidence**: `analyzer/deps.py` imports `tomllib` inside `try: … except ImportError` at `:137` and
uses `tomllib.loads` at `:141-142`, which *is* semantically behind that guard. Per-line keying
reports it as an offender, raising the derived floor to 3.11 and failing the test on correct code.
Closing the hole honestly needs dominance/flow analysis, which is a code change to a verification
helper, not a docs-accuracy fix. It is filed below rather than half-done.

`_runtime_sources`' docstring was also corrected: it claimed "Every module that runs when a newcomer
types `zion.py`", which is false — `zion.py:448` imports `bench` lazily for the sixth subcommand.
It now names the gap (`bench/generate_repo.py` is runtime code the floor and stdlib gates do not
read) instead of overclaiming. See §7 for why the scope itself was not widened.

### 4b. "tested one, not a hopeful one" invited a false 3.8 inference

The phrase is kept — it is accurate and it is the honest core of the rationale — but no longer
stands alone. It now reads "the 3.9 floor is a tested one, not a hopeful one: **the suite is run on
a 3.9 interpreter**", immediately followed by "That makes 3.9 a *supported* floor rather than a
proven minimum — nothing in the tree needs 3.9 either, so an older interpreter is **untested here
rather than known broken**". The false inference is closed explicitly, in the document a reader
sees, rather than only in the implementer's report (which is where attempt 1 put it, §4, and which
the verifier correctly noted was the wrong place for the honesty).

The 3.9 floor itself is unchanged and still correct: `python3 --version` → `Python 3.9.6`, the full
519-test suite is green on it, and `_derived_floor()` returns `((3, 9), [])`.

---

## 5. Mutation testing against the fixed text

Twelve mutations, each applied to a snapshotted `README.md`, each run through
`python3 -m unittest discover -s tests -p 'test_docs.py' -q`, each restored afterwards. Tree
integrity verified by SHA-1 after every batch and at the end.

| # | Mutation | Was (verify report) | Now |
|---|---|---|---|
| **N2** | repo claim reverted to "and each one takes the path of a repository to read" | ❌ MISSED | ✅ **CAUGHT** — `test_only_the_subcommands_that_take_one_are_described_as_taking_a_repo` |
| **N3** | the `-o` exception sentence deleted | ❌ MISSED | ❌ MISSED — expected; prose gating is IMP-146 |
| **N14** | the whole "writes nothing into the repository" guarantee deleted | ❌ MISSED | ❌ MISSED — expected; IMP-146 |
| **N12** | `node` requirement inverted to "required for every subcommand" | ❌ MISSED | ❌ MISSED — expected; IMP-146 |
| N15 | "oldest interpreter the test suite is run on" falsified | ❌ MISSED | ❌ MISSED |
| N10 | "pure standard library" → "ship their own wheels" | ❌ MISSED | ❌ MISSED |
| N11 | the `a browser` row deleted | ❌ MISSED | ❌ MISSED |
| **F1** | the new `:34` safety sentence reverted to "Pass `-o ./out` for the old location." | n/a | ❌ MISSED — expected; the text is correct, the gate for it is IMP-146's |
| **F2** | the "supported floor, not a proven minimum" clause deleted | n/a | ❌ MISSED — expected; same |
| **C1** | tree-listing count reverted to the stale `458` | ❌ MISSED (`SUITE_SIZE` cannot see it) | ✅ **CAUGHT** — `test_the_documented_suite_size_is_the_suite`, `document='README.md'` |
| **C2** | the two documented counts made to disagree (listing 519, prose 518) | n/a | ✅ **CAUGHT** — same test |

**Non-vacuity in the other direction.** A twelfth mutation dropped `report` from the four names the
section says take a path: **CAUGHT** ("Items in the second set but not the first"). So the new gate
is not satisfied by the text happening to match; it fails when a repo-taking subcommand goes
unnamed too.

**Reading of the remaining six misses.** All six are the same shape the verifier already identified:
they falsify plain English, and no test can derive English. That is IMP-146's scope and the
module docstring now says so in the file, so the next reader does not mistake this test module for
prose coverage. The brief's requirement — that the *text* be correct — is met independently of the
gate: all six mutations delete or invert sentences that are, in the shipped README, true.

Attempt 1's twelve mutations (M1–M12) are unaffected by this pass: no floor constant, no
`LATE_STDLIB` entry, no existing assertion and no `slots=True` check was changed, so they continue
to reproduce as caught.

---

## 6. Commands run, with results

| Command | Expected | Actual |
|---|---|---|
| `python3 zion.py selftest --check` | exit 0, 8/8 gates, 157/200/153/161 | ✅ **exit 0**; 8 `ok` lines (`README.md:1291`, `:1292`, `:1311`; `CLAUDE.md:63` ×2, `:73`, `:74`, `:78`); **distinct 157, call sites 200, plain city 153, encrypted city 161 — unchanged** |
| `python3 -m unittest discover -s tests -p 'test_docs.py' -q` | green | ✅ `Ran 12 tests in 1.156s … OK` (baseline 11, +1 — the repo-path gate) |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | green; suite grew by the new test | ✅ **`Ran 519 tests in 316.548s … OK`** (baseline 518, +1; `ast`-derived 519, `ls tests/test_*.py \| wc -l` = 21) |
| `python3 zion.py --help` | six subcommands | ✅ `usage: zion [-h] {stats,build,serve,report,bench,selftest} …`, exit 0 |
| `python3 --version` | 3.9 | ✅ `Python 3.9.6` |
| amplification, `-o ./out` inside the analyzed repo | grows | ✅ 47 → **149** files over two builds |
| amplification, `-o ../out` from inside the analyzed repo | stable | ✅ 47 / 47 / 47 over three builds; repo still 3 files |
| `_derived_floor()` | `((3, 9), [])` | ✅ `((3, 9), [])` |
| `_subcommands_taking_a_repo()` | `{build, report, serve, stats}` | ✅ exactly that |
| stale-count sweep | no leftover | ✅ `grep -nE '\b(458\|461\|307\|510\|516\|517\|518\|520)\b' README.md CLAUDE.md` → no matches |
| rendering (Python-Markdown 3.9, `tables` + `fenced_code`) | matches verifier's figures | ✅ `<h2>` 15, `<table>` 13, `<pre>` 17; section renders as `<h2>` + a real table; clone URL not a link; `href="#` count **0** |
| structural marker audit vs base `0890919` | only the new section's markers move | ✅ `# ` 2→2, `## ` 14→15, `### ` 6→6, fences 32→34 (**even, balanced, both inside the new section**), table rows 154→159, table separators 11→12, markdown links 7→7, in-page anchors 0→0 |
| `git diff --stat 0890919` | README / CLAUDE / tests only | ✅ `README.md 58 +-`, `CLAUDE.md 2 +-`, `tests/test_docs.py 479 +-` |
| `git status --porcelain` | the three files + reports | ✅ `M CLAUDE.md`, `M README.md`, `M tests/test_docs.py`, `M .improve/FEATURES.md` (orchestrator's, untouched by me), plus the two untracked reports |
| debug leftovers | none | ✅ no `print(`/`breakpoint`/`pdb`/`TODO`/`FIXME`/`XXX`/`HACK` in `tests/test_docs.py` |

**README hygiene.** `git diff -U0 0890919 -- README.md` has exactly **four** hunks: the `:34`
paragraph (+2/−1), the section insertion (+50, pure), the suite-size sentence at `:1233` (+1/−1),
and the tree-listing count at `:1551` (+1/−1). Total README deletions: 3, all of them sentences this
pass deliberately replaced. No fence added or removed by this pass (34 → 34), no heading moved,
no table row added or removed, no anchor introduced. Nothing was reflowed outside the three
sentences that changed. `vendor/`, `out/` and `.improve/artifacts/` were not written to; the fixture
repository used for the amplification measurement was created under
`/var/folders/…/T/kilo/imp092/`, outside the repository.

---

## 7. Uncertain / left open

- **`guarded` is still module-wide, and `LATE_STDLIB` still goes stale.** Both are now *documented*
  rather than fixed, with the reason measured: per-line keying produces a false positive on
  `analyzer/deps.py`'s correctly-guarded `tomllib.loads` (`:141-142`) and would raise the derived
  floor to 3.11 on code that is right. Closing it needs dominance analysis, and closing the table
  needs deriving from `sys.stdlib_module_names` on 3.10+ while keeping a 3.9-only list. Both belong
  with the floor-check item (the verifier suggested IMP-144); neither is a docs defect.
- **`_runtime_sources()` still does not read `bench/`.** `zion.py:448` imports
  `bench/generate_repo.py` for the sixth subcommand, so the floor and stdlib gates cover 24 of the
  25 runtime modules. Today the gap is inert (`bench/generate_repo.py` imports only
  `argparse/os/random/shutil/subprocess/sys/time`, and the README's claims are about `zion.py` and
  `analyzer/`), and I documented it rather than widening the gate, because widening it is a change
  to what the tests enforce rather than to what they say. Adding `bench/` to the walker is one line
  and should be done with the floor work.
- **The documented suite size moved 518 → 519** because this pass added a test. That is the gate
  working as designed — it rots audibly — but it is a larger footprint than the previous attempt's,
  touching `CLAUDE.md` and three numbers in the README for one test. I judged the standalone gate
  worth it over folding the assertion into `test_the_section_names_every_subcommand_that_exists`:
  it is the one check standing between the README and the exact class of error this item exists to
  prevent, and it fails in both directions (measured both).
- **The new gate keys on three phrases** (`path of a repository`, `repository path`, `repository to
  read`) to decide which sentences describe a repository path. A rewording that expresses the claim
  without one of those phrases would make the test fail on *absence* of claims — a false alarm
  rather than a silent pass, which is the safe direction, but it is a text heuristic and worth
  knowing about before editing that paragraph.
- **`README.md:41-43` remains partly redundant** with the new section ("Pure standard library. No
  `npm` … no install step"), as in attempt 1. Left byte-identical: it is not wrong, and rewriting
  preamble prose is the mass-reformatting the rulebook forbids.
- **`docs/FEATURES.md`, `docs/VISUALIZATION_ROADMAP.md` and `.improve/REPO_PROFILE.md` still state
  458 / 461 / 307.** Dated baseline statements in a planning document, a roadmap and a regenerated
  recon artifact. Deliberately out of scope; IMP-144 is the owner.
- **Not re-verified this pass:** the no-`git`-on-`PATH` subcommand matrix, the Python-Markdown
  render of the *base* document, and the `_suite_size()` probe against live discovery. Attempt 1
  measured all three; nothing this pass touched affects any of them, and the full suite (which
  includes the affected tests) is green on 3.9.6.

---

### One-line summary

The section's engineering is untouched and all its gates hold; this pass removed the one false
sentence by naming the two subcommands that take no path, made the quickstart stop recommending the
`./out` mistake the section warns about (measured: `-o ./out` grows 47 → 149 files, `-o ../out` does
not), moved the stale `458` onto the same derivation as `518` so all three documented figures now
read 519 and are gated in both phrasings, stated plainly what the floor check does and does not
prove, and caught the verifier's N2 mutation that previously passed — at the cost of one new test
and one honest gap left open and documented.