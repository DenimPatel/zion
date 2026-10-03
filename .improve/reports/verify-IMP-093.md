# Verify IMP-093 — Correct the `serve` command's "open a browser" claim

**Verdict: PASS.** Docs-only, no executable change, criteria met, default untouched, tests
non-vacuous and mutation-covered, locator robustness demonstrated against the IMP-094
restructure. Two residual nits, neither a false claim, neither a criterion failure.

* **Diff base:** `d2951a8` · **Files changed:** `README.md` (+6/−4), `CLAUDE.md` (+2/−2),
  `zion.py` (+1/−1), `tests/test_docs.py` (+164/−1), new `.improve/reports/impl-IMP-093.md`
* **Interpreter:** everything below ran on the local **Python 3.9.6** (`python3 --version`),
  so the 3.9 floor is directly exercised, not assumed.
* **Working tree after verification:** `M CLAUDE.md`, `M README.md`, `M tests/test_docs.py`,
  `M zion.py`, `?? .improve/reports/impl-IMP-093.md`, `?? .improve/reports/verify-IMP-093.md`
  (this file). Mutated files were restored to byte-identical SHAs after every mutation.

---

## 1. Criteria audit, against the spec as it stood at `d2951a8`

| # | Spec criterion | Status | Evidence |
|---|---|---|---|
| 1 | The README's `serve` line either passes `--open` or states that a browser opens only when `--open` is given | **MET — both** | `README.md:23` `python3 zion.py serve  /path/to/repo --open # build if needed, serve, open a browser`; `README.md:41-43` "A browser opens **only** when `--open` is passed, as the command above does; without it `serve` prints the URL and waits…" |
| 2 | `zion.py:7` says the same | **MET** (at `:6`) | `zion.py:6` `python3 zion.py serve  <repo> --open     # build if needed, serve, open a browser`. The spec's line number is off by one; the `serve` line of the module docstring is unambiguously the intended one. The implementer flagged this (report §8.3). |
| 3 | A new test greps every `zion.py <subcommand>` mention in `README.md:20-28`, asserts each exists in `zion.py --help`, and asserts the serve line agrees with `build_parser().parse_args(["serve","r"]).open is False` | **MET, with two deliberate supersets** | `tests/test_docs.py:625` `test_every_documented_subcommand_is_a_subcommand` sweeps **all three** documents (`README.md`, `CLAUDE.md`, `zion.__doc__`), not just `README.md:20-28`, and derives the subcommand set from `parser.format_usage()` (`:331-340`) rather than scraping `--help` text. `tests/test_docs.py:614` `test_the_browser_is_opt_in` asserts exactly the spec's default. Both deviations are *stronger* and are what make the block survive IMP-094. |

`Area / files` also named "`--open` is declared `action="store_true"` at `zion.py:707` and honoured
only at `zion.py:433-434`". Both still hold: `zion.py:707`
`p_serve.add_argument("--open", action="store_true", help="open a browser")`, and
`zion.py:433-434` is still the only `args.open` site in the tree.

**Intent met.** The defect was "the single documented *just show me* command leaves the reader
staring at a terminal". `README.md:23` is that command, and it now opens a city. Verified
end-to-end in §6.

---

## 2. Is the documentation now true and useful?

The changed passage, `README.md:20-43`, read in full:

```
python3 zion.py stats  /path/to/repo [--json] # text report (or JSON), no 3D at all
python3 zion.py build  /path/to/repo        # write a city into the cache dir
python3 zion.py serve  /path/to/repo --open # build if needed, serve, open a browser
python3 zion.py report /path/to/repo        # the architect's report as Markdown (or --format json)
python3 zion.py selftest                    # derive the viewer's check() totals from the tree
python3 zion.py build  /path/to/repo --compare v1.2   # mark everything that changed since a release
python3 zion.py report /path/to/repo --compare main --fail-on new-cycle,new-violation   # a CI gate
```
…
**Never serve a city that is not there.** `serve` runs the build first and refuses to bind if the
build fails or wrote no `city.json`, and `--no-rebuild` on a directory with no city says so and
exits 2 instead of printing a URL. `serve` also accepts `--encrypt`, `--single-file` and
`--no-source`, so it can build what `build` can build. A browser opens **only** when `--open` is
passed, as the command above does; without it `serve` prints the URL and waits, which is what a
script or an SSH session wants.

**Does a newcomer end up looking at a city?** Yes. Copying line 23 verbatim and running it
produces a city *and* a browser window (§6). Before the change the identical copy produced a city
and a terminal.

**Is `--open` really the flag, and really opt-in?** Yes, checked against the live parser, not the
text:

```
$ python3 zion.py serve --help
usage: zion serve [-h] [--include-noise] [--district-depth DISTRICT_DEPTH]
                  [--max-buildings MAX_BUILDINGS] [-o OUTPUT] [--compare REV]
                  [--encrypt] [--single-file] [--no-source] [--port PORT]
                  [--open] [--no-rebuild]
                  repo
...
  --open                open a browser
$ python3 -c "import zion; p=zion.build_parser(); print(p.parse_args(['serve','x']).open, p.parse_args(['serve','x','--open']).open)"
False True
```

Spelling matches the parser exactly (`--open`, `store_true`, no `--browser` alias). `README.md:41`
is in the *introduction*, above `## Install and requirements` (`:51`), so a reader meets the
opt-in caveat on the same screen as the command — not 1,200 lines later.

**Alignment.** The `#` on line 23 sits at column 45, the same column as the `build`, `report` and
`selftest` lines (line 21's is 47 because `[--json]` overruns). The column was **not** shifted by
the edit; one space after `--open` is exactly what the alignment cost. `zion.py:6`'s `#` is at
column 45 both before and after. Cosmetic, correct.

**Other places making the same false claim — search of the whole tree:**

| location | text | verdict |
|---|---|---|
| `README.md:23`, `CLAUDE.md:16`, `zion.py:6` | the three command lists | **fixed**; all three now identical and all three pass `--open` |
| `README.md:41-43` | the opt-in sentence | new, accurate (§6 reproduces both halves) |
| `README.md:57` | prerequisite table, "a browser \| only to look at a city once it is built" | true, unrelated |
| `README.md:1187` | "**`zion serve <repo>` is the normal path:** full streaming, full scale." | **nit** — see below |
| `README.md:1468` | `# then serve it and read ?bench=1` | dev note, no browser claim |
| `zion.py --help` (`serve` blurb) | "build if needed and serve" | true; never claimed a browser |
| `docs/FEATURES.md:407` | "…and then serves a directory with no `city.json` and opens a browser on a 404" | **nit** — see below |
| `docs/FEATURE_IMPROVEMENTS.md:1642`, `docs/VISUALIZATION_ROADMAP.md:899` | `zion.py serve …` dev instructions | no browser claim |

**Two residual nits, neither a lie, neither blocking:**

1. `README.md:1187` (inside *Opening a city without a server*) recommends `zion serve <repo>`
   without `--open`, next to a bullet whose sibling "opens by double-click". It does not claim a
   browser, so it is not the IMP-093 defect, but a reader comparing the two bullets is nudged to
   run the one that only prints a URL. One word would fix it. Worth folding into **IMP-094**,
   which rewrites exactly this block.
2. `docs/FEATURES.md:407` describes a *historical* symptom ("opens a browser on a 404") in an
   archived roadmap item's `Deepens:` section. It is a record of a bug that has since been fixed
   two ways (refuse-to-bind, and the opt-in default), and `docs/` is outside the item's `Area`.
   Out of scope here; note it for whichever item reconciles `docs/` with the CLI.

**No remaining false claim in `README.md` or `CLAUDE.md`.**

---

## 3. Scope

**`zion.py` is a docstring-only change. Proven, not eyeballed.** `git diff d2951a8 -- zion.py` is
one `@@ -6 +6 @@` hunk, +1/−1. Programmatically:

```python
old, new = <zion.py@d2951a8>, <zion.py working tree>
strip both module docstrings via ast.get_docstring -> assert rest_of_file_identical
# -> rest of file identical: True
# -> docstring differs:    True
# -> only changed docstring line: '    python3 zion.py serve  <repo>            # build if needed, serve, open'
```

Nothing under `import`, `def`, `add_argument` or `if args.open` moved. `zion.py:707`'s
`--open` declaration is byte-identical, so the default is unchanged by construction (§7).

**`CLAUDE.md:16` was not in the item's `Area / files` — and fixing it is welcome, not creep.**
Reasoning:

* The claim there was *verbatim identical* to the false claim at `README.md:23` (confirmed by
  `git show d2951a8:CLAUDE.md` — same words, same `#` comment). Leaving it would have shipped a
  document the loop had just proved to be wrong, in the same commit, for the cost of one line.
* The edit is one line and is *covered by the new tests*, so it is not untested scope creep; it is
  the smallest possible correction of the same defect.
* `CLAUDE.md` is the file an agent reads first. A wrong command list there poisons every
  downstream session — the highest-leverage place for this specific fix.
* The implementer disclosed it in report §8.2 and noted the hunk is separable. Correct posture.

**No other `CLAUDE.md` content moved.** `git diff d2951a8 -U0 -- CLAUDE.md` shows exactly two
one-line hunks: `@@ -16 +16 @@` (the `--open`) and `@@ -37 +37 @@` (the derived suite count).
Nothing else was reflowed, reordered or reworded — no mass reformatting.

---

## 4. The tests

`tests/test_docs.py::ServeClaimTests` — **6 tests, `:614`–`:697`**, derived from
`zion.build_parser()` and the documents' own text. There is no second typed copy of the parser
and no hardcoded line range. Module test count measured by AST: **12 at `d2951a8` → 18 in the
working tree** (+6, none removed).

### 4.1 Locator robustness — the claim is TRUE, demonstrated

The block is located by **what it invokes**, `SERVE_INVOCATION` at
`tests/test_docs.py:375`:

```python
SERVE_INVOCATION = re.compile(r"python3\s+zion\.py\s+serve(?=[\s`]|$)")
```

— indentation, `1.` numbering, a `$` prompt and inline code spans are all tolerated, and a
sentence that merely *mentions* `serve` does not match (the word after `zion.py` has to be an
invocation). It fails *loudly*, not silently, if the prefix is ever dropped: with no `zion.py
serve` invocation found, `test_a_documented_serve_command_asks_for_the_browser` (`:637`) reports
"documents no `zion.py serve` command at all".

I rebuilt `README.md:20-28` as an **IMP-094-shaped quickstart** — a numbered `1.` → `2.` → `3.`
list, `$` prompts, each command in its own indented fence, `serve` moved *last* under "Look at
it. This is the command that reaches a city", and `report`/`selftest`/both `--compare` examples
demoted to a separate "Other commands" fence — then re-ran:

| step | result |
|---|---|
| restructured quickstart, `--open` intact | `Ran 18 tests … OK` |
| same restructure, then `--open` removed from the restructured `serve` line | `FAILED (failures=2)` — `test_a_documented_serve_command_asks_for_the_browser` and `test_no_documented_serve_command_claims_an_unopened_browser`, both `document='README.md'` |
| restored | `Ran 18 tests … OK` |

So the tests bind *and* still bite after the restructure the item was written to survive. The
robustness claim holds.

Current locator output — exactly one invocation per document, no spurious prose matches:

```
README.md            cmd='python3 zion.py serve  /path/to/repo --open'   cmt='build if needed, serve, open a browser'
CLAUDE.md            cmd='python3 zion.py serve  /path/to/repo --open'   cmt='build if needed, serve, open a browser'
zion.py docstring    cmd='python3 zion.py serve  <repo> --open'          cmt='build if needed, serve, open a browser'
```

(`README.md:70`'s "…`stats`, `build`, `serve` and `report` take the path…" and `README.md:1515`'s
`CLI: stats | build | serve | …` have no `python3 zion.py` prefix and correctly do not match.)

### 4.2 Mutation matrix — 8 mutations, 8 catches

Each applied to the real files, `test_docs.py` run, files restored to byte-identical SHA after
each. "Expected" is the test whose assertion targets the mutated fact.

| # | mutation | expected test | observed |
|---|---|---|---|
| M1 | `README.md:23` loses `--open` — **the IMP-093 defect restored** | `:637` + `:651` | `FAILED (failures=2)`, both, `document='README.md'` ✅ |
| M1b | …and the comment stops claiming a browser | `:637` alone | `FAILED (failures=1)`, `:637` only ✅ (confirms the two tests are *not* redundant: `:651` fires only on a false claim) |
| M2 | `README.md:41-43` prose opt-in sentence deleted | `:688` | `FAILED (failures=1)`, `:688` ✅ |
| M3 | `zion.py:6` docstring loses `--open` | `:637` + `:651` | `FAILED (failures=2)`, both, `document='zion.py docstring'` ✅ |
| M4 | `CLAUDE.md:16` loses `--open` | `:637` + `:651` | `FAILED (failures=2)`, both, `document='CLAUDE.md'` ✅ (so the out-of-Area fix is *tested*, not just asserted) |
| M5 | parser default flipped: `default=True` added to `--open` | `:614` | `FAILED (failures=1)`, `:614` ✅ |
| M6 | a documented subcommand renamed to one that does not exist | `:625` | `FAILED (failures=1)`, `:625`, `document='README.md'` ✅ |
| M7 | invented flag `--no-color` added to the documented `serve` line | `:665` | `FAILED (failures=1)`, `:665`, `flag='--no-color'` ✅ |
| M8 | `--open` removed from the parser entirely | `:665` (and `:614` errors) | `FAILED (failures=1, errors=1)` ✅ |

**Every one of the 6 tests is the sole gate for at least one fact** (non-vacuity, two ways):

* Each target mutation above is caught by the expected test — remove the target, the test fails.
* Neutering each test's own assertion body and re-applying its mutation: the invented-flag
  mutation with `:665` neutered → **`Ran 18 tests … OK`**, i.e. nothing else notices an
  invented flag. That test earns its place.
* Overlap exists only where it should: with `:637` neutered, M1 is still caught by `:651`. Both
  are needed — `:651` is the *literal false claim*, `:637` is the *reader outcome*, and M1b
  separates them.

### 4.3 Honest limitations, correctly disclosed

The flag check is **`serve`-scoped** (report §8.1). An invented flag on a `stats`/`build` line is
undetected. The implementer attempted the general form and reports nine false rejections from
value-carrying flags (`--compare v1.2`, `--district-depth N`), and declined to ship a
half-working general check. That is the right call for a docs bug-fix, and it is written down
rather than hidden. **Accepted, not a finding.**

---

## 5. Counts

`_suite_size()` derives the figure from the AST, so `DocumentedNumbersTests` *forced* the
numbers upward. `python3 -m unittest discover -s tests -p 'test_docs.py'` is green, which means
every gated occurrence matches.

| location | before | after | gated? |
|---|---|---|---|
| `README.md:1235` | "The suite is **519 tests across 21 modules**" | **525 / 21** | ✅ `SUITE_SIZE` (`:701`) |
| `README.md:1553` | "tests/  519 stdlib tests + …" | **525 stdlib tests** | ✅ `SUITE_SIZE_BARE` (`:706`) |
| `CLAUDE.md:37` | "Tests (519 tests in 21 modules, …)" | **525 / 21** | ✅ `SUITE_SIZE` |

A regex sweep of both documents for `\d+ tests`, `\d+ modules`, `stdlib tests` returns exactly
`525 tests` ×2, `21 modules` ×2, `525 stdlib tests` ×1 — **no residue of 519, no disagreement
about the module count** (`ls tests/test_*.py | wc -l` = 21, matching).

**Other numbers in both files re-checked, all still true:** `README.md:1293/1294/1313` = 153 /
161 / "200 call sites across 157 distinct names", and `CLAUDE.md:63/73/74/78` = 153 / 161 / 157 /
200 / ten `vault-*` / eight encrypted-only — all re-derived live by `selftest --check` below.

**Numbers in `docs/` that were already stale, and are not this change's doing:**

* `docs/FEATURES.md:6` — "**458 tests in 20 modules**, all green"
* `docs/VISUALIZATION_ROADMAP.md:40` — "The suite is now 458 tests in 20 modules"

Both said 458 while the suite was **already 519** at `d2951a8`, i.e. stale before this change and
stale after it; neither got worse. They are already recorded as ungated rot paths by the IMP-092
verifier (`verify-IMP-092.md:140-142`, and the backlog item at `.improve/FEATURES.md:1903`).
`.improve/REPO_PROFILE.md:41,194` (`Ran 458`, `461 passed`, "22 test files") is the loop's own
rulebook, not project documentation, and is left alone by convention. **No newly-stale number
exists anywhere.**

---

## 6. Behaviour claim reproduced

The `BROWSER` hook is the standard `webbrowser` integration, and I first confirmed this machine
actually honours it (so a negative result would mean something):

```
$ BROWSER=$W/record-browser python3 -c "import webbrowser; print(webbrowser.open('http://example.invalid/probe'))"
True
$ cat $W/browsers.log
http://example.invalid/probe
```

Then the **real CLI**, a throwaway git repo with two commits, real parser, real `webbrowser.open`,
nothing monkeypatched. The command was lifted **verbatim out of `README.md`** — comment stripped,
`/path/to/repo` swapped for the temp repo, `--port` added for isolation:

```
$ python3 zion.py serve /…/repo --open --port 53187
Zion built repo
  output        …/.cache/zion/repo-5154af32fa
  buildings     5 in 3 districts
  …
Zion serving …/.cache/zion/repo-5154af32fa
  http://127.0.0.1:53187/
$ cat $W/browsers.log
http://127.0.0.1:53187/          ← BROWSER fired with the exact URL
```

The same serve against the same city, `--open` the only difference (`--no-rebuild -o <city>`):

```
$ python3 zion.py serve /…/repo -o …/.cache/zion/repo-5154af32fa --no-rebuild --port 53188
Zion serving …/.cache/zion/repo-5154af32fa
  http://127.0.0.1:53188/
$ cat $W/browsers.log
(EMPTY)                          ← nothing launched
```

**With `--open` the URL is launched; without it, nothing is.** The `README.md:41-43` sentence is
therefore true in both halves, including "prints the URL and waits".

**On the missing GUI window.** The implementer observed the launch through the hook and did not
watch a Safari/Chrome window appear; the same limit applies here, and it is the right limit to
state. `webbrowser.open` *is* the whole of `zion.py:434` — there is no post-`open()` code, no
`Popen`, no other browser machinery in the tree (`grep` for `webbrowser` in `zion.py`: `:380`
import, `:434` the single call). Once `webbrowser.open(url)` has been observed returning `True`
and handing the exact URL to the registered handler, the remaining uncertainty is only whether
*macOS's* default handler paints a window, which is not this repository's behaviour and cannot be
tested headlessly. **The code-path evidence is sufficient.**

Teardown: both servers SIGTERMed; the probe repo, the probe city and the
`~/.cache/zion/repo-5154af32fa` cache entry all removed.

---

## 7. Default behaviour, and the `--no-open` recommendation

**Default changed? NO.** `--open` remains `action="store_true"` with default `False`
(`zion.py:707`, byte-identical to base), honoured only at `zion.py:433-434`. No argparse call
changed anywhere in the diff. The opt-in is now **pinned by a test**
(`test_the_browser_is_opt_in`, `tests/test_docs.py:614`), so a future flip has to be deliberate and
land with the documents — which is exactly the guardrail that would have caught the original
defect earlier.

**On the proposed `--open` / `--no-open` pair defaulting to open-on-a-tty: this should be
`NEEDS-HUMAN`, not a backlog TODO.** My reasoning, for the record:

* The proposal is better than flipping the boolean. A third state preserves the scripting
  behaviour *and* the interactive behaviour, and `sys.stdout.isatty()` is the right discriminator
  for exactly this command. That part is sound technical judgement and the implementer is right to
  have formed it.
* But it is a **product decision with a real constituency on each side**, and the deciding facts
  are not in this repository: how often is `serve` run inside a `tmux` pane, a CI job, a container
  or over SSH (where `isatty()` lies in a *useful* direction, but a machine with a real tty and no
  display would now try to launch a browser on every run), and whether a window popping up on
  every invocation is an acceptable surprise for the people who script `serve`.
* It is also a **public CLI change**, which `REPO_PROFILE.md` §6 gates behind "a documented
  migration path" — so it needs its own item, its own argument, and a migration note in both
  documents. Bundling it with a docs fix is how a doc PR becomes a behaviour PR.
* Therefore: record it as a **product question for the maintainer**, phrased as the decision it is
  ("should `serve` open a browser by default on a terminal, and is `--no-open` the escape hatch?"),
  with the measured facts attached — not as a pre-agreed implementation task. If the answer is no,
  the item closes with the current opt-in, now correctly documented and now test-pinned, which is
  a perfectly good outcome.

---

## 8. README hygiene

| check | base `d2951a8` | working tree | claim |
|---|---|---|---|
| `README.md` fence lines (content, in order) | 34 | 34, **byte-identical list** | "34 → 34, identical fence lines" ✅ |
| `README.md` headings (level + text, in order) | 23 | 23, **identical**, none added, none removed | ✅ |
| `README.md` `##`-level headings | 15 | 15, identical | ✅ |
| in-page anchors `](#…)` | 0 | 0, identical | ✅ |
| relative links | 5 | 5, identical set | ✅ |
| `CLAUDE.md` fences / headings / anchors / links | 6 / 5 / 0 / 0 | 6 / 5 / 0 / 0, all identical | ✅ |

**No fence and no heading moved**, so IMP-091's repair is untouched and the rendered GitHub page
is structurally identical. `MarkdownFenceTests` (3 tests: fence balance, no `##`-or-deeper heading
inside a code block, the 52-row legend table renders as a table) passes.

**All 5 relative links resolve** (checked on disk): `docs/FEATURES.md`,
`docs/FEATURE_IMPROVEMENTS.md`, `docs/VISUALIZATION_ROADMAP.md`, and the two asset links
`<sample-zion.gif>` / `<sample-zion.png>`, both tracked and present. (The latter is the
pre-existing `REPO_PROFILE.md` §8.12 problem — the *screenshot* shows a UI that no longer exists —
unchanged by this item.)

**IMP-092's prerequisites section is not disturbed.** The four README hunks are `:23`, `:41-43`
(both in the introduction, above `## Install and requirements` at `:51`), `:1235` and `:1553`.
`PrerequisitesTests` — all 8 — pass, including the path-existence and stdlib checks.

---

## 9. Discipline

* **Files:** exactly `README.md`, `CLAUDE.md`, `zion.py`, `tests/test_docs.py`, plus the new
  report. `git status --short` shows no other tracked change and no unexpected untracked file.
* **No writes into `vendor/`, `out/`, `.improve/artifacts/`.** The implementer's diff touches
  none. My own verification build went to `.improve/artifacts/verify-imp093` as the rulebook
  requires, and `.improve/artifacts/` and `out/` are gitignored — nothing generated is staged or
  committed.
* **No debug leftovers.** `git diff d2951a8` grepped for `TODO|FIXME|XXX|HACK|print(|console.log|breakpoint|pdb` → **no hits**. No scratch files, no stray scripts.
* **No secrets.** Diff grepped for `AKIA…`, `secret`, `passphrase=`, `token`, `password`,
  `api_key`, `BEGIN … PRIVATE` → **no hits**.
* **No mass reformatting.** `+6/−4` README, `+2/−2` CLAUDE, `+1/−1` `zion.py`, `+164/−1`
  `tests/test_docs.py`. Every doc hunk is a single line (or the three-line prose addition). No
  file was reflowed that wasn't behaviourally changed.
* **Stdlib only.** The new test code adds **no imports**: `re`, `os`, `contextlib` and `io` were
  already imported at `tests/test_docs.py:37-45`. Nothing third-party anywhere.
* **Python 3.9.** Verified on the real 3.9.6 interpreter. No `match`, no `X | Y`, no `:=`, no
  PEP 585/604 subscripting in the added code (`%`-formatting throughout). No `f-string` in the
  new helpers, matching the file's existing style.
* **No generated files committed**; **no public CLI change beyond documentation.** `--help`
  output is unchanged and still lists six subcommands; no flag added, renamed, removed or
  re-defaulted; no output format touched.
* `.improve/FEATURES.md` left untouched — the spec is still `TODO`, so the orchestrator still owns
  the status flip.

---

## 10. Hard rules

| rule | status | evidence |
|---|---|---|
| Docs must not lie | ✅ PASS | every `serve` claim in `README.md`/`CLAUDE.md` reproduced (§6); no residual false claim (§2) |
| `python3 zion.py selftest --check` exits 0 | ✅ exit 0 | see below |
| 157 / 200 / 153 / 161 unchanged | ✅ | `distinct 157`, `call sites 200`, `plain city 153`, `encrypted city 161` — all four live-derived, docs anchors all `ok` |
| stdlib only | ✅ | no new imports |
| Python 3.9 | ✅ | ran on 3.9.6 |
| no generated files committed | ✅ | only `.improve/artifacts/verify-imp093` written, gitignored |
| no public CLI change beyond documentation | ✅ | `zion.py` diff = 1 docstring line, byte-identical elsewhere |

```
$ python3 zion.py selftest --check
Zion viewer self-test -- derived from viewer/js/main.js
  distinct          157
  call sites        200
  plain city        153
  encrypted city    161
  documentation
      ok        README.md:1293
      ok        README.md:1294
      ok        README.md:1313
      ok        CLAUDE.md:63
      ok        CLAUDE.md:63
      ok        CLAUDE.md:73
      ok        CLAUDE.md:74
      ok        CLAUDE.md:78
EXIT=0
```

Line numbers shift +2 from base (`1291/1292/1311` → `1293/1294/1313`) because the prose addition
inserted two lines above them. Expected, and the gate resolves the anchors by content, not by
line.

---

## 11. Everything run

| command | expected | result |
|---|---|---|
| `python3 zion.py serve --help` | `[--open]` present, opt-in | ✅ `[--port PORT] [--open] [--no-rebuild]`; `--open  open a browser`; exit 0 |
| `python3 zion.py --help` | six subcommands, unchanged | ✅ `{stats,build,serve,report,bench,selftest}` |
| `python3 zion.py selftest --check` | exit 0, 157/200/153/161 | ✅ exit 0, 8/8 `ok` anchors, 157/200/153/161 |
| `python3 -m unittest discover -s tests -p 'test_docs.py'` | baseline 12, claimed 18 | ✅ **`Ran 18 tests … OK`** (AST-measured: 12 → 18) |
| `python3 -m unittest discover -s tests -p 'test_*.py'` | baseline 519, claimed 525 | ✅ **`Ran 525 tests in 221.703s … OK`** |
| `… -p 'test_parsers.py'` (IMP-033) | green | ✅ `Ran 65 tests … OK` |
| `… -p 'test_emit.py'` (IMP-063) | green | ✅ `Ran 97 tests … OK` |
| `… -p 'test_walk.py'` (IMP-001) | green | ✅ `Ran 19 tests … OK` |
| `python3 zion.py build . -o .improve/artifacts/verify-imp093` | city built | ✅ exit 0, 141 buildings / 21 districts, 9.3 MB, `city.json` present |
| `BROWSER`-hook probe, with / without `--open` | launch / no launch | ✅ both (§6) |
| 8 doc+parser mutations | a test fails for each | ✅ 8/8 (§4.2) |
| IMP-094 restructure + re-break | binds, then fails | ✅ (§4.1) |

No port was held by anything of mine during the runs, so the known-hardcoded-port flake
(`REPO_PROFILE.md` §8.2) did not appear. Interpreter for every run: **Python 3.9.6**.

---

## Findings

**None blocking.** Two nits, for the record only:

1. `README.md:1187` — "**`zion serve <repo>` is the normal path:** full streaming, full scale."
   does not claim a browser (so it is not the IMP-093 defect), but it recommends a bare `serve`
   beside a bullet whose sibling "opens by double-click". One word (`--open`) would close the
   last soft spot. **Fold into IMP-094**, which rewrites that block.
2. `docs/FEATURES.md:407` — "…and then serves a directory with no `city.json` and opens a browser
   on a 404" describes a symptom of the *old* behaviour inside an archived roadmap item's
   `Deepens:` section. Historical record, outside the item's `Area`, already superseded by the
   refuse-to-bind rule and by the opt-in default. Out of scope; note it for the item that
   reconciles `docs/` with the CLI.

Plus one recommendation that must be routed rather than filed: the `--open`/`--no-open`
open-on-tty proposal is a **product decision → `NEEDS-HUMAN`** (§7), with the measured facts
attached, not a pre-agreed backlog TODO.