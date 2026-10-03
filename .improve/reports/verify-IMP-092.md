# verify-IMP-092 — independent review of "add an install-and-prerequisites section naming Python 3.9" (attempt 2 of 3)

**Reviewer:** independent verifier (did not write either attempt)
**Diff base:** `0890919` (also `HEAD`) · **Authoritative spec:** `git show 0890919:.improve/FEATURES.md` → `### IMP-092` — **verified unchanged** by this diff except for two appended backlog items (§7)
**Prior verdict:** this file, attempt 1 → **FAIL** with findings 1–3 (a false sentence at `:66`, the `:34`/`:87` contradiction, a stale count at `:1543`)
**Rulebook:** `.improve/REPO_PROFILE.md`
**Implementer's report:** `.improve/reports/impl-IMP-092.md`
**Machine:** Python 3.9.6, git 2.50.1, Python-Markdown 3.9

## VERDICT: **PASS**

All three FAIL findings are fixed, and fixed the right way: the sentence is now true of
all six subcommands *and* a derivation gate now fails in both directions; the quickstart
no longer recommends the exact mistake the section warns about (measured independently:
`-o ./out` grows **53 → 167 files**, `-o ../out` is steady at **53** across three builds);
the stale count is moved onto the same derivation as the other two and is now gated. The
floor rationale is honest in the document a reader sees, not only in the implementer's
report. 34 mutations run; every derived figure, path, pin and count is caught in both
directions. The remaining misses are all plain-English falsifications — the known
**IMP-146** gap, disclosed in the module docstring — plus two new ones in the same class
(section placement and the clone URL), reported here rather than re-litigated. Nothing
false remains in the shipped text. No hard rule is violated.

---

## 1. The three prior FAIL findings

### Finding 1 — `README.md:66` claimed all six subcommands take a repo path → **FIXED**

New text, `README.md:67-70`:

> `--help` prints every subcommand there is — `stats`, `build`, `serve`, `report`,
> `bench`, `selftest`. `stats`, `build`, `serve` and `report` take the path of a
> repository to read; `bench generate` writes a synthetic one instead, and
> `selftest` takes no path at all.

**Is it now true of all six? Yes — checked against the parser, not the help string.**

| Subcommand | `repo` positional? | Probe `parse_args([name, "/tmp/probe-repo"])` | Text says |
|---|---|---|---|
| `stats` | yes (`zion.py:672`, via `parents=[common]`) | exit 0, `repo='/tmp/probe-repo'` | takes a repository path ✅ |
| `build` | yes | exit 0, `repo=…` | ✅ |
| `serve` | yes | exit 0, `repo=…` | ✅ — and `serve` does read the repo (`zion.py:696-709`, `parents=[common]`, runs the build first) |
| `report` | yes | exit 0, `repo=…` | ✅ |
| `bench` | **no** — positional is `action`, `choices=["generate"]` (`zion.py:725`) | `exit 2: argument action: invalid choice: '/tmp/probe-repo'` | "writes a synthetic one instead" ✅ — verified: `cmd_bench` (`zion.py:447-453`) calls `bench.generate_repo.generate(target, args.files)`; `parse_args(["bench","generate"])` → `Namespace(action='generate', dir=None)` |
| `selftest` | **no** — only `--check` (`zion.py:731`) | `exit 2`; `parse_args(["selftest"])` → `Namespace` with **no `repo` attribute at all** | "takes no path at all" ✅ |

Cross-checked elsewhere in the README for a contradicting claim: the quickstart block
(`:20-28`) shows `python3 zion.py selftest` with no path, and `:1556-1561` describes
`bench generate` / `selftest` correctly. **No contradiction anywhere.**

**Does the new gate fail in both directions? Yes — three mutations, three catches.**

`_subcommands_taking_a_repo()` (`tests/test_docs.py:342-364`) asks argparse itself
(`parse_args([name, "zion-doc-probe"])`, keeping names where `args.repo` comes back equal
to the probe; stdout/stderr redirected). `test_only_the_subcommands_that_take_one_are_described_as_taking_a_repo`
(`:484-504`) then requires the set of subcommands named in a path-claiming sentence to
**equal** the derived set.

| Mutation | Result | Caught by |
|---|---|---|
| **G1** add `bench` and `selftest` to the path-taking sentence (the original defect) | ✅ **CAUGHT** | the new gate |
| **G2** drop `report` from the path-taking sentence (a repo-taking subcommand unnamed) | ✅ **CAUGHT** | the new gate |
| **G3** reword so `bench generate` "takes the path of a repository" | ✅ **CAUGHT** | the new gate |

`_subcommands_taking_a_repo()` returns `{build, report, serve, stats}` — non-vacuous, and
the test also asserts `takes` is non-empty, so a parser change that removed every
`repo` positional fails too.

### Finding 2 — `:34` advised the `-o ./out` mistake `:87-89` warns about → **FIXED**

New text, `README.md:34-36`:

> Pass `-o ../out`, or any other path, for a location of your own — but keep `-o`
> *outside* the repository you are analyzing, because a city written inside it becomes part of that
> repository's next build. See *Install and requirements* below.

**I reproduced the measurement myself.** Fresh `git init` fixture, 6 files, 5.7 s/build,
run from inside the analyzed repo (`zion.py:278` `out_dir = args.output or cache_dir_for(root)`
— no guard, confirming the exception the section names):

| Command | run 1 | run 2 | run 3 |
|---|---|---|---|
| `build . -o ./out` (**old** `:34`) | 53 files / 6 buildings | **167 files / 59 buildings** | — |
| `build . -o ../out` (**new** `:34`) | 53 files / 6 buildings | 53 / 6 | 53 / 6 |

The repo root after the outside-build sequence still held exactly its 6 files — no `out/`.
My fixture is 6 files rather than the implementer's 3, hence 53/167 rather than 47/149;
the shape and the conclusion are identical. **Old form amplifies; new form does not.**

**Do the two places now agree? Yes.** `:30-33` still explains that with no `-o` the cache
directory is used "rather than `./out`", which is a statement about the *default*, not a
recommendation — and `:34` now supplies a safe alternative plus the reason. The
prerequisites section (`:93-97`) says the same thing in the same terms
("joins the next build's input" ↔ "becomes part of that repository's next build").

**Any remaining place that recommends building into the analyzed repo? No.** Every CLI
invocation in `README.md` (`grep -n 'zion.py (build|serve|stats|report|bench|selftest)'`):

| Location | Invocation | verdict |
|---|---|---|
| `README.md:21-27` | `/path/to/repo`, no `-o` | ✅ |
| `README.md:1296` | `build . -o /tmp/zion-city` | ✅ outside |
| `README.md:1465` | `build bench/tmp/repo-50000 -o /tmp/zion50k` | ✅ output outside the analyzed repo |
| `README.md:917` | `build /path/to/repo --encrypt` | ✅ no `-o` |
| `CLAUDE.md:30-32` | "`build` with no `-o` writes to `cache_dir_for(repo)` … It is **not** `$CWD/out`" | ✅ consistent |
| `CLAUDE.md:441-442` | "`analyzer/` must never write into the analyzed repo; output goes to `-o DIR` or the cache dir" | ✅ consistent (states the rule, not the `-o`-inside caveat — not a contradiction) |

### Finding 3 — `README.md:1543` said `458 stdlib tests` while `:1225` said 518 → **FIXED**

`README.md:1551` now reads `tests/  519 stdlib tests + committed fixture repositories`, and
`SUITE_SIZE_BARE = r"(\d[\d,]*)\s+stdlib tests\b"` (`tests/test_docs.py:543`) asserts it in
the same `subTest` loop as `SUITE_SIZE`, off the same `_suite_size()` call.

**Is 519 right? Yes, measured three ways.**

| Source | Figure |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_*.py'` | **`Ran 519 tests in 522.570s … OK`** |
| `_suite_size()` (ast-derived, `test_docs.py:307-327`) | **(519, 21)** |
| brief's baseline arithmetic: 510 at the branch point, attempt 1 = 518, attempt 2 = 519 | ✅ consistent (+1 test: the new repo-path gate) |
| `ls tests/test_*.py \| wc -l` | **21** |

**Does `SUITE_SIZE_BARE` genuinely fail when the number is wrong?** Yes — mutation **C1**
(`519 stdlib tests` → `518 stdlib tests`) is **CAUGHT** by
`test_the_documented_suite_size_is_the_suite`.

**Every count in the blast radius, swept:**

| Location | Claim | Status |
|---|---|---|
| `README.md:1233` | "**519 tests across 21 modules**" | ✅ correct, gated |
| `README.md:1551` | "**519 stdlib tests**" | ✅ correct, gated (new) |
| `CLAUDE.md:37` | "519 tests in 21 modules" | ✅ correct, gated |
| `README.md` / `CLAUDE.md` | `458\|461\|307\|510\|516\|517\|518\|520\|521` | ✅ **zero hits** — every stale figure gone from both documents |
| module counts | `21` in both places | ✅ matches `ls tests/test_*.py` = 21 |

**Stale counts that remain, all outside the blast radius** (dated baseline statements in
planning/recon documents that REPO_PROFILE §8.1 says not to re-propose, and IMP-144's
rot problem): `docs/VISUALIZATION_ROADMAP.md:40` ("458 tests in 20 modules"),
`docs/FEATURES.md:6`, `:72`, `:252`, `:1817` (458 / 307),
`.improve/REPO_PROFILE.md:41`, `:194` (458 / 461 / "22 test files").
`DOC_FILES` is `("README.md", "CLAUDE.md")`, so none of these is gated — correctly,
they are not this item's files and rewriting a dated planning baseline would be mass
reformatting.

---

## 2. Floor wording — **honest**

`README.md:75-84`, verbatim:

> The 3.9 floor is a tested one, not a hopeful one: the suite is run on a 3.9
> interpreter, and nothing under `zion.py` or `analyzer/` uses a standard-library
> feature newer than 3.9 except behind a fallback for its absence. That makes 3.9
> a *supported* floor rather than a proven minimum — nothing in the tree needs 3.9
> either, so an older interpreter is untested here rather than known broken. The
> workflow that publishes the vLLM city (`.github/workflows/pages-vllm.yml`) builds
> on **Python 3.12**; it builds a city but never runs the tests, so what holds 3.9
> in place is running the suite on a 3.9 interpreter. What that run cannot show is
> that anything older fails: a post-3.9 feature used without a fallback is caught
> when the suite reaches it on 3.9, not by reading the sources.

**Does it avoid claiming the check is exhaustive?** Yes, three ways: "a *supported*
floor rather than a proven minimum"; "an older interpreter is **untested here rather
than known broken**"; and the closing sentence explicitly refuses source-reading as
evidence — "**not by reading the sources**". The earlier attempt's vague "a tested one,
not a hopeful one" now stands as the *accurate* hook with its limits attached in the
same paragraph a reader sees.

**Does it imply 3.8 would work, or that 3.8 fails?** Neither, and the 3.8 inference is
closed positively: "nothing in the tree needs 3.9 either". That is the clause the prior
review asked for, in the document rather than only in the report.

**Are the underlying facts true?**

| Claim | Verdict | Evidence |
|---|---|---|
| "3.9 is the oldest interpreter the test suite is run on" | **true** | `python3 --version` = 3.9.6; `Ran 519 tests … OK` on it. `.github/workflows/` holds one file and it has **no test step** — only `python-version: "3.12"` (`:35`) and `run: python3 zion.py build vllm -o _site` (`:38`) — so nothing else runs the suite anywhere |
| "nothing under `zion.py` or `analyzer/` uses a standard-library feature newer than 3.9 except behind a fallback" | **true** | I re-swept independently. The only two late uses in the runtime tree are `tomllib` (`analyzer/deps.py:137`, `try/except ImportError`, regex reader as fallback) and `int.bit_count` (`analyzer/health.py:80`, `hasattr` + `bin().count()`). No `match`/`case`, no `except*`, no `slots=True`, no `kw_only=`, no `strict=`. Every `Self`/`override`/`match`/`override` hit is inside a **regex string literal** (`analyzer/clones.py:72-127`, `analyzer/parse/brace.py:41-52`) |
| "builds on Python 3.12; it builds a city but never runs the tests" | **true, and better than AC2 asked** | see above; AC2 only said "CI exercises 3.12", which would have overstated it |
| "nothing in the tree needs 3.9 either" | **true** | no `dict |`, no `str.removeprefix`, no `functools.cache`, no `graphlib`/`zoneinfo`/`ast.unparse`/`math.lcm` |

### 2a. `_derived_floor`'s docstring states both holes accurately — and both holes are real

`tests/test_docs.py:234-248`:

> It cannot be trusted to *overstate* it, for two reasons a reviewer demonstrated
> against this code. `LATE_STDLIB` is a hand-kept list of post-3.9 names, so a later
> arrival outside it -- `typing.override`, `Path.walk`, `enum.member` -- passes
> unflagged. And `guarded` is per module rather than per use: one guarded import
> exempts every later use of that name in the same file, and the `hasattr` exemption
> is a substring test on the source line, not a dominance check. Keying `guarded` by
> line instead was tried and rejected: it flags `analyzer/deps.py`'s `tomllib.loads`,
> which *is* semantically behind that module's guard, so closing the hole properly
> needs flow analysis.

**Hole 1 — the table goes stale. Verified, not taken on trust.** I injected into
`analyzer/health.py`, each restored and SHA-verified:

| Probe | Expected | Result |
|---|---|---|
| `try: from typing import override / except ImportError` **plus** an unguarded `pathlib.Path('.').walk()` | derivation should miss it | ❌ **MISSED** — `test_the_stated_floor_is_the_one_the_runtime_tree_needs` **passed**. Both `override` (3.12) and `Path.walk` (3.12) are absent from `LATE_STDLIB` |
| unguarded `enum.member` (3.11) | miss | ❌ **MISSED** |
| **control:** unguarded `from itertools import pairwise` (in the table, 3.10) | catch | ✅ **CAUGHT** |
| **control:** `import requests` | catch | ✅ **CAUGHT** (`test_the_runtime_tree_needs_nothing_installed`) |
| **control:** `@dataclass(slots=True)` | catch | ✅ **CAUGHT** — but incidentally, the `TypeError` at import breaks `import zion` on 3.9 |

**Hole 2 — `guarded` is module-wide. Verified.** Appended to `analyzer/health.py` a
function containing `try: import tomllib / except ImportError` and then a genuinely
unguarded `tomllib.loads('a=1')` twenty lines below: ❌ **MISSED** — the derivation test
**passed**, exactly as the prior review demonstrated and as the docstring now says.

Both holes exist, both are described accurately, and the docstring's rejection of the
one-line fix is **correct and measured** — per-line keying would raise the derived floor
to 3.11 on `analyzer/deps.py:141-142`, which is right as written. The README does not
over-claim what the helper proves, so an accurate disclosure of an imprecise helper is
not a docs lie.

---

## 3. Criteria audit — against `git show 0890919:.improve/FEATURES.md`

| # | Criterion (spec text) | Status | Evidence |
|---|---|---|---|
| Intent | "the words *Python 3* appear in none of `README.md`…" | **met** | `grep -c "Python 3" README.md` = 2 (was 0); `grep -c "3\.9" README.md` = 8 |
| Area | "new `## Install and requirements` section after `README.md:45`" | **met** | base `README.md:45` is the `---`; the heading is now `README.md:49`, immediately after the `---` at `:47` and before `## The legend` at `:99`. Body spans `:49-97` |
| AC1a | "the install (`git clone` then `python3 zion.py --help`)" | **met** | `README.md:61-65`; `git remote -v` → `origin https://github.com/DenimPatel/zion.git`, so the URL is not guessed; `python3 zion.py --help` exit 0 |
| AC1b | "the floor (`Python 3.9 or newer`)" | **met** | `README.md:53`; `_derived_floor()` → `((3, 9), [])` |
| AC1c | "`git` must be on `PATH`" | **met, measured** | `README.md:54`. `PATH` reduced to a directory holding only a `python3` symlink, against the git fixture: `stats` / `build` / `report` / `bench generate` → `FileNotFoundError: [Errno 2] No such file or directory: 'git'`, exit 1; `selftest` → exit 0. "every subcommand except `selftest`" is true |
| AC1d | "no third-party packages and no install step" | **met** | `README.md:57-59`. `test_there_is_no_packaging_file_to_install_from` asserts no `requirements.txt`/`pyproject.toml`/`setup.py`/`package.json` (mutation X3 and the attempt-1 M8/M11 reproductions all catch a planted one). The `--encrypt`/`cryptography` disclosure at `:70-73` makes "pure standard library" literally true — `analyzer/crypto.py:45-61` prefers `cryptography…AESGCM` inside `try/except BaseException`, else `vendor.aes_gcm.py`; `import cryptography` → `ModuleNotFoundError` here |
| AC2 | "the one caveat: CI exercises 3.12 (`pages-vllm.yml:35`) while the floor is 3.9" | **met, and deliberately better** | `README.md:80-82`. The workflow pins 3.12 at `:35`, builds at `:38`, and has **no test step**, so "exercises" overstates it; the text says so. Correct call |
| AC3 | "`grep -c \"3\\.9\" README.md` is non-zero" | **met** | 8 |
| Verif. | "new `tests/test_docs.py::PrerequisitesTests` asserts the heading exists and that its text contains `git clone` and `3.9`" | **met, exceeded** | class at `:415`; `_section()` raises if the heading is gone (mutation S1: CAUGHT ×3); `test_the_section_states_the_floor_and_how_to_check_it` (`:427`) asserts `Python \d+\.\d+ or newer`, `python3 --version`, `git --version`, `git clone`. The literal `3.9` is pinned by the derivation test rather than retyped |
| Verif. | "run `PATH=… pytest tests/test_docs.py -q`" | **met (runner substituted, as before)** | REPO_PROFILE §6 mandates `unittest discover` and forbids pytest-only features. Authoritative form: **`Ran 12 tests … OK`** |
| Files | `README.md`, `CLAUDE.md`, `tests/test_docs.py`, report | **met, no creep** | §5 |

**Nothing is partial. Nothing is unmet.**

---

## 4. Mutation battery — 34 mutations, tree SHA-verified before and after

Every mutation ran through `python3 -m unittest discover -s tests -p 'test_docs.py' -q`
against a snapshotted tree; the final `shasum -c` of all seven touched files passes and
`git status` shows only the four tracked modifications plus the two reports.

### CAUGHT — 13

| # | Mutation | Caught by |
|---|---|---|
| **G1** | `bench`/`selftest` added to the path-taking sentence | the new repo-path gate |
| **G2** | `report` dropped from the path-taking sentence | the new repo-path gate |
| **G3** | `bench generate` reworded to take a repo path | the new repo-path gate |
| **F1** | floor `3.9` → `3.8` | floor derivation |
| **F2** | floor made **stricter**, `3.9` → `3.10` | floor derivation — the number is pinned in **both** directions |
| **F3** | floor `3.9` → `3.11` | floor derivation |
| **S1** | the `## Install and requirements` heading deleted | 3 prerequisites tests (`_section()` raises) |
| **M3** | `git clone <url>\ncd zion` → `cd zion` | floor/how-to-check test |
| **M4** | the `python3 --version` / `git --version` how-to-check cells emptied | floor/how-to-check test |
| **C1** | tree-listing count reverted to the stale `458` | `SUITE_SIZE_BARE` — the pattern genuinely fails |
| **C2/C3** | `519 tests across 21 modules` → `518` / → `20 modules` | `SUITE_SIZE` |
| **C4/C5** | `CLAUDE.md` `519 tests in 21 modules` → `518` / → `20 modules` | `SUITE_SIZE` |
| **X1** | `tools/verify_city.mjs` → `tools/verify_viewer.mjs` | path test |
| **X2** | CI `3.12` → `3.11` | CI-pin test |
| **X3** | "nothing to install" → "run `pip install -r requirements.txt`" | path test (the denied path must be absent) |

### MISSED — 21, all of one shape

**The brief's named set:**

| # | Mutation | Result | Note |
|---|---|---|---|
| P1 | install command `python3 zion.py --help` → `--hel` | ❌ MISSED | prose |
| **P2** | **the `-o` caveat sentence deleted** | ❌ MISSED | **known — IMP-146** |
| **P2b** | **the write guarantee inverted** ("Analyzing writes into the repository…") | ❌ MISSED | **known — IMP-146** |
| **P6** | **the `node` requirement inverted** ("required for every subcommand") | ❌ MISSED | **known — IMP-146** |
| P3 | "every subcommand **except `selftest`** fails without git" → "every subcommand fails" | ❌ MISSED | prose |
| P11 | the same row → "`selftest` is the only subcommand that works without it" (the opposite falsehood) | ❌ MISSED | prose |
| P4 | "pure standard library" → "ship their own wheels" | ❌ MISSED | prose |
| P5 | the `a browser` prerequisite row deleted | ❌ MISSED | prose |
| P7 | the `--encrypt` / `cryptography` paragraph deleted | ❌ MISSED | prose |
| P8 | "3.9 is the oldest interpreter the test suite is run on" falsified | ❌ MISSED | prose |
| P9 | the "supported floor / untested rather than known broken" clause deleted **and** replaced with "3.9 is the absolute hard minimum: anything older is known to be broken" | ❌ MISSED | prose — the honest clause is shipped; only the gate is absent |
| **P10** | **`:34` reverted to "Pass `-o ./out` for the old location."** | ❌ MISSED | the text is correct; the gate is IMP-146's |

**Two further misses in the same class, newly found by me:**

| # | Mutation | Result | Note |
|---|---|---|---|
| **M1 / M1b** | **the whole section moved** — to the end of the README, and into the repository-layout prose | ❌ MISSED ×2 | **placement is not asserted by any test.** The brief asks *me* whether a newcomer reads it where it is (§6), which they do; but nothing prevents a future move. IMP-146's shape |
| **M2** | **the clone URL falsified** to `https://github.com/example/not-zion.git` | ❌ MISSED | no test pins the remote; it is not guessable from the tree. Already disclosed by the implementer (attempt-1 report §8) |
| C6 | tree-listing count reworded `519 stdlib tests` → `519 standard-library tests` | ❌ MISSED | `SUITE_SIZE_BARE`'s window is the literal `stdlib tests` phrasing. No such phrasing exists in the tree, so nothing is unchecked today; a reword would silently ungate it. One-line widening if wanted |

**Reading.** Every miss falsifies plain English, a numeric window, or a string that
exists nowhere else in the tree. None of them is a false statement **in the shipped
README** — all of the deleted or inverted sentences are true as written, which is the
brief's actual requirement. The implementer's report §5 states its six misses honestly
rather than presenting the gate as prose coverage, and the module docstring
(`tests/test_docs.py:26-30`) says the same in the file and names IMP-146 as the owner.
Attempt 1's twelve derived-figure mutations are unaffected: no floor constant, no
`LATE_STDLIB` entry and no existing assertion was altered, so they continue to
reproduce as caught (spot-reproduced H3/H4/X1/X2 above).

---

## 5. README hygiene — nothing else disturbed

`git diff -U0 0890919 -- README.md` has exactly **four** hunks:

```
@@ -34 +34,3 @@     the -o quickstart paragraph (the contradiction fix)
@@ -46,0 +49,50 @@  the new section (pure insertion)
@@ -1181 +1233 @@    510 -> 519, "tests across 21 modules"
@@ -1499 +1551 @@    458 -> 519, tree listing
```

Total deletions across the whole diff: **5**, all of them deliberate replacements
(the old `-o` sentence, the two suite figures, `CLAUDE.md`'s one figure, and
`test_docs.py`'s old module-docstring first line).

| marker | base | now | delta | expected |
|---|---|---|---|---|
| lines | 1553 | 1605 | +52 | section +3 lines at `:34` |
| `# ` | 2 | 2 | 0 | ✓ |
| `## ` | 14 | **15** | **+1** | the new section |
| `### ` | 6 | 6 | 0 | ✓ |
| fence lines | 32 | **34** | **+2** | the clone block, both inside the new section |
| table rows | 154 | 159 | +5 | header + separator + 3 rows |
| table separators | 11 | 12 | +1 | the new table |
| markdown links | 7 | 7 | 0 | ✓ |
| relative images | 2 | 2 | 0 | ✓ |
| in-page anchors | **0** | **0** | 0 | ✓ |

`difflib` opcode analysis against base `0890919` finds the same four events and nothing
else. **No heading was moved, renamed or reordered** (base's 14 `##` headings appear in
the same relative order, with the new one inserted first).

**IMP-091's fence work is intact.** The three pre-existing `MarkdownFenceTests`
(`tests/test_docs.py:375-412`) pass, including
`test_every_root_document_balances_its_fences`,
`test_no_section_heading_sits_inside_a_code_block` and
`test_the_readme_legend_table_renders_as_a_table` (still pins the legend table at
`## The legend + 4`). Rendering independently with Python-Markdown 3.9
(`tables` + `fenced_code`): base `<h2>` 14 / `<table>` 12 / `<pre>` 16 → now **15 / 13 /
17**; the section renders as `<h2>Install and requirements</h2>` followed by a real
three-column `<table>` with `<thead>`/`<tbody>`, and the clone block as `<pre>` with the
URL not turned into a link.

**Anchors.** `grep -c '](#' README.md` = **0**, before and after — the repository's
Markdown contains no in-page anchor links at all, so there are none to break and none
introduced. The `:36` cross-reference ("See *Install and requirements* below") is plain
italic text, resolved by heading, and the target is 12 lines further down. **Relative
links:** the 5 pre-existing ones (`sample-zion.gif`, `sample-zion.png`,
`docs/FEATURES.md`, `docs/FEATURE_IMPROVEMENTS.md`, `docs/VISUALIZATION_ROADMAP.md`) all
resolve; the new section introduces none.

**Placement — a newcomer reads it.** The section is the first `##` a reader reaches in a
rendered view, sitting directly under the quickstart command block (`:20-28`) and the
"where a city is written" paragraph (`:30-36`). The block above says *what to run*; the
section says *what must exist first*, and it now also carries the cross-reference that
the quickstart paragraph sends the reader to. That is exactly where the spec's Area
clause put it (base `README.md:45`), and it is the right slot. The only cost is that
`## The legend` is now second rather than first — the acknowledged, correct trade.

---

## 6. Discipline

`git diff --name-only 0890919` → `README.md`, `CLAUDE.md`, `tests/test_docs.py`,
`.improve/FEATURES.md`. `git status --porcelain` → those four plus the two untracked
reports. Nothing else.

| File | Required? | Verdict |
|---|---|---|
| `README.md` | **yes** — the item | +58/−4: the section (pure insert), the `:34` fix, two counts. Nothing else |
| `CLAUDE.md` | **yes, incidental** | **one word**, `510` → `519`. Byte-identical otherwise. It still has no prerequisites section — the spec's AC1 only requires the README one, and the spec's mention of `CLAUDE.md` is the *evidence* of the defect, not an edit list |
| `tests/test_docs.py` | **yes** — the verification method | +480/−2: docstring, imports, 14 helpers, 2 classes, 12 tests. The 3 pre-existing `MarkdownFenceTests` are byte-identical — the single removed line is the old docstring's first sentence |
| `.improve/FEATURES.md` | **process artifact, acceptable** | +24 lines: two new backlog items, **IMP-145** (`posixpath`/`ntpath` misreported on 3.9) and **IMP-146** (prose gating). Not creep: new backlog entries are the loop's own product, and the brief itself refers to IMP-145/146 as filed. **Two nits:** their notes say "Filed by the IMP-092 verifier", but attempt 1's report only *suggested* them — attempt 2 is what wrote them in; and `IMP-092`'s own `Status:` is still `TODO` (see §8) |
| `.improve/reports/impl-IMP-092.md` | **yes** — process artifact | 323 lines, untracked |
| `.improve/reports/verify-IMP-092.md` | **yes** — this file | untracked |

- **`analyzer/deps.py` was NOT touched.** ✅ `git diff 0890919 -- analyzer/ zion.py viewer/ vendor/ tools/ bench/ docs/` is **empty**; `analyzer/deps.py` and `vendor/aes_gcm.py` SHA-1s are unchanged across the whole review. The `posixpath`/`ntpath` misreporting is **IMP-145**, and it stays out of this item's scope, exactly as the brief requires. I re-confirmed the bug is real and still live on 3.9.6 (`sys.stdlib_module_names` absent → `_FALLBACK_STDLIB` omits `posixpath`, and `analyzer/metrics.py:1072` imports it), which is why it deserves its own item.
- **Debug leftovers: none.** No `print(`, `breakpoint`, `pdb`, `TODO`, `FIXME`, `XXX`, `HACK`, `console.log`, `dbg` anywhere in the diff's added lines. The two `Status: TODO` hits are the new backlog items' status *fields*, not comments.
- **Writes into `vendor/`, `out/`, `.improve/artifacts/`: none in the change.** `git diff --name-only` for those paths is empty. My own build went to `.improve/artifacts/verify-imp092`, which is excluded by `.git/info/exclude:49` and is not tracked.
- **Secrets: none.** `git diff 0890919 | grep -iE 'AKIA|secret|token|password|api[_-]?key|BEGIN .*PRIVATE KEY'` → empty.
- **Mass reformatting: none.** `CLAUDE.md` = one word; the README's structural deltas are exactly the new section's own markers (§5).
- **The authoritative spec is intact** apart from the two appended items: `git diff --stat 0890919 -- .improve/FEATURES.md` shows no change to `### IMP-092`'s text, criteria or status.
- **All temporary work outside the repository**, under `/var/folders/…/T/kilo/imp092b/` (fixture repo, snapshots, mutation scripts). Final `shasum -c` of all seven files against the pre-mutation snapshot: **OK**.

---

## 7. Hard rules

| Rule | Verdict |
|---|---|
| **Docs must not lie** | ✅ **every claim in the section is true, measured independently** — the six subcommands (parser probe + `parse_args` table), `git` on `PATH` (no-git matrix), "nothing to install" (no packaging files, vendored `aes_gcm.py`), the `--encrypt`/`cryptography` disclosure, the 3.9 floor and the post-3.9 sweep, the CI 3.12 pin with no test step, node being dev-only, the write guarantee and its `-o` exception, and all three suite counts. **No internal contradiction remains** (`:34` vs `:93-97` reconciled and cross-referenced; all three counts agree at 519). |
| **`python3 zion.py selftest --check` green** | ✅ **exit 0**, 8/8 documentation gates `ok` (`README.md:1291`, `:1292`, `:1311`; `CLAUDE.md:63` ×2, `:73`, `:74`, `:78`). Derived figures unchanged: distinct **157**, call sites **200**, plain **153**, encrypted **161**. |
| **Stdlib only** | ✅ no runtime code changed at all; `test_the_runtime_tree_needs_nothing_installed` enforces it over 24 modules and still catches `import requests`. |
| **Python 3.9 must keep working** | ✅ `Python 3.9.6`; the whole 519-test suite is green on it; no 3.10+ construct introduced anywhere. |
| **three.js vendored, no npm/CDN** | ✅ `vendor/three.module.js` untouched; no `package.json` / `package-lock.json` / `node_modules` / `.npmrc` in the tree. |
| **No generated files committed** | ✅ `.gitignore` still covers `out/`, `*.city.html`, `bench/tmp/`; `git ls-files out/` and `.improve/artifacts/` are both empty; the diff is four text files. |
| **No TODO/debug/mass-reformat/vendor edits** (REPO_PROFILE §6-7) | ✅ §6. |
| **Roadmap status updated with the implementation** (REPO_PROFILE §5.4) | ⚠️ **still open for the orchestrator** — `.improve/FEATURES.md:308` still reads `Status: TODO` for IMP-092. Same as the prior verdict. (IMP-091 also left its own status `TODO` in its commit, so this is consistent loop practice rather than a new omission; IMP-001/031/032/033 *were* flipped.) **Not counted against this attempt** — attempt 2 was never asked to do it. |

---

## 8. Commands run (all ≤ 10 min)

| Command | Expected | Actual |
|---|---|---|
| `python3 zion.py selftest --check` | exit 0, 157/200/153/161 | ✅ **exit 0**, `ok` ×8, distinct **157** / call sites **200** / plain **153** / encrypted **161** |
| `python3 -m unittest discover -s tests -p 'test_docs.py' -q` | green | ✅ **`Ran 12 tests in 1.178s … OK`** (base 3, attempt 1 = 11, +1) |
| `python3 -m unittest discover -s tests -p 'test_*.py'` | 519 (510 at branch point, 518 at attempt 1) | ✅ **`Ran 519 tests in 522.570s … OK`** — matches the claim, matches `_suite_size()` = (519, 21) |
| `python3 -m unittest discover -s tests -p 'test_parsers.py' -q` (IMP-033) | green | ✅ `Ran 65 tests in 1.446s … OK` |
| `python3 -m unittest discover -s tests -p 'test_emit.py' -q` (IMP-063) | green | ✅ `Ran 97 tests in 28.315s … OK` |
| `python3 -m unittest discover -s tests -p 'test_architecture.py' -q` (IMP-061/062) | green | ✅ `Ran 45 tests in 8.465s … OK` |
| `python3 zion.py --help` | six subcommands | ✅ `usage: zion [-h] {stats,build,serve,report,bench,selftest} …`, exit 0 |
| `python3 zion.py build . -o .improve/artifacts/verify-imp092` | exit 0 | ✅ **140 buildings / 21 districts**, 5.6 MB source, 9.3 MB city, 5.80 s, exit 0 |
| 34 mutations + restore | tree restored | ✅ every mutation against a snapshot; final `shasum -c` **OK**; `git status` = 4 files + 2 reports |

Also run: the parser probe for all six subcommands; `-o` amplification ×2 forms ×2–3 builds;
the no-`git`-on-`PATH` matrix for five subcommands; five floor-derivation hole probes plus
three controls; the marker/`difflib`/heading/anchor/relative-link/render audit;
`grep` sweeps for suite sizes, module counts and stale figures across `README.md`,
`CLAUDE.md`, `docs/` and `.improve/`; `git remote -v`; `.gitignore` check for `bench/tmp/`.

The `ResourceWarning: unclosed file` lines in the full-suite output are the ~67 documented
at REPO_PROFILE §8.1 — pre-existing, not attributed to this change.

---

## 9. Open items (none blocking; none newly introduced)

**Left as filed, for the record:**
- **IMP-146** owns the prose gates: P1-P11 above, plus section placement (M1/M1b) and the
  unpinned clone URL (M2) belong there. The implementer disclosed the first group; the
  placement and URL gaps are mine and are the same shape.
- **IMP-145** owns the `posixpath`/`ntpath` misreporting on 3.9. Confirmed still live and
  correctly left out of a docs item.
- **`LATE_STDLIB` going stale and `guarded` being module-wide** — both verified live above
  and both now accurately documented in `_derived_floor`'s docstring with the reason the
  one-line fix was rejected. Closing them needs dominance analysis / a derived table, which
  is a floor-work item, not a docs-accuracy one.
- **`_runtime_sources()` still excludes `bench/`** — 24 of the 25 runtime modules
  (`zion.py:448` imports `bench` lazily). Attempt 1's *docstring* here overclaimed
  ("Every module that runs when a newcomer types `zion.py`"); that is now corrected to name
  the gap (`tests/test_docs.py:116-125`), so the file no longer lies. The gate's scope is
  unchanged and inert today (`bench/generate_repo.py` imports only
  `argparse/os/random/shutil/subprocess/sys/time`, and the README's claims are scoped to
  "`zion.py` or `analyzer/`"). One line to widen, best done with the floor work.
- **`SUITE_SIZE_BARE`'s window** is the literal `stdlib tests` phrasing; a reword to
  "standard-library tests" would ungate that sentence silently (mutation C6).
- **`.improve/FEATURES.md` IMP-092 `Status: TODO`** — REPO_PROFILE §5.4, the orchestrator's
  to flip. The two appended items' "Filed by the IMP-092 verifier" note is a misattribution
  worth a one-word edit at the same time.
- **`README.md:43-45` ("Pure standard library. No `npm`, no `node_modules`, no third-party
  packages, no install step.")** now partly duplicates the new section. Left byte-identical
  on purpose — it is not wrong, and rewriting preamble prose is the mass reformatting
  REPO_PROFILE §6 forbids. A wart, not a defect.

---

### One-line summary

Attempt 2 fixes all three FAIL findings honestly: the false sentence is replaced by a true
one about all six subcommands and a parser-derived gate that I confirmed fails in both
directions; the quickstart now recommends an output path I measured to be stable (53 files
across three builds) where the old one I measured to amplify (53 → 167 files), with the
section and the quickstart cross-referenced and no third place recommending the mistake; the
stale `458` is now `519` on the same derivation and I confirmed `SUITE_SIZE_BARE` fails when
it is wrong, with zero stale counts left in either document; and the floor rationale is now
honest in the reader's document, while `_derived_floor` states — and I re-demonstrate — both
of its holes. 13 mutations caught, 21 missed, every miss a plain-English or string-window gap
that is IMP-146's, plus two new ones in that same class. Nothing false ships, every command
is green at 519/12/65/97/45, the tree is clean outside four files, and `analyzer/deps.py` is
untouched.
