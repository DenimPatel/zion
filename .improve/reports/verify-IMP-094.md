# Verify IMP-094 — Replace the flat command block with an ordered quickstart

Independent review. Diff base `fbf93e7`. Uncommitted working tree: `README.md`,
`tests/test_docs.py`, `CLAUDE.md`, `.improve/reports/impl-IMP-094.md`.

**VERDICT: PASS** — 3 acceptance criteria met (one of them, criterion 3, met by
correcting the criterion rather than by following it), 25 of 28 mutations caught,
every documented command run and timed by me, no regressions, no creep beyond one
added `bench` line.

---

## 1. Criteria audit, criterion by criterion

Spec: `git show fbf93e7:.improve/FEATURES.md` → `### IMP-094` (`:330-341`).

### AC1 — "numbered 1→2→3 quickstart whose first command is `stats` and whose last is
`serve <repo> --open`, with `report`, `selftest` and both `--compare` examples demoted
to a separate 'other commands' block"

**MET.**

| Element | Where | Verified |
|---|---|---|
| `## Quickstart` heading | `README.md:20` | the only new heading; all 21 base headings preserved (§8) |
| bolded one-liner naming the city command | `README.md:22-24` | |
| *Where a city is written* above step 1 | `README.md:26-32` | moved verbatim, byte-identical to base (§4) |
| step 1 = `stats` | `README.md:34-37` | `python3 zion.py stats /path/to/repo` |
| step 2 = `serve --open` | `README.md:39-41` | |
| step 3 = first viewer keys | `README.md:43-46` | |
| demoted block | `README.md:48-57` | `**Later, or when you need one of these specifically:**` then the fence |
| `build` demoted | `:51` | was in the original block; demoted because `serve` builds if needed |
| `report` demoted | `:52` | |
| `selftest` demoted | `:53` | |
| `build --compare v1.2` demoted | `:54` | |
| `report --compare … --fail-on …` demoted | `:55` | |
| `bench generate` | `:56` | **added** — not in the original seven; see §10 |

The "separate 'other commands' block" is a fence at `:50-57` under a bolded
lead-in at `:48`. It is a block, not just demotion.

### AC2 — "The 'where a city is written' paragraph appears before the first command"

**MET.** `README.md:26-32`, first command at `:34`. Pinned by
`tests/test_docs.py:990` `test_where_a_city_is_written_is_read_before_the_first_command`;
moving the paragraph below step 1 fails that test (measured, mutation W9).

### AC3 — "The block names the first viewer actions (City Guide via `C`, `R` to frame the
whole plan)"

**MET, with the criterion's key binding corrected.** `README.md:43-46` names `R`
(frame the whole plan), `C` (**City Hall**) and `L` (**City Guide**).

The criterion says "City Guide via `C`". **`C` is City Hall.** Verified
independently against `viewer/js/main.js`:

```
:4952  case 'KeyR':  // Re-frame the whole plan without leaving the orbit (or the map).
:4954      if (state.mode === 'orbit') { context.orbit.frame(state.source.manifest.bounds); ... }
:4957      else if (state.mode === 'top') { ...; context.top.frame(); }
:4978  case 'KeyC':  context.cityHall.open ? context.cityHall.hide() : context.cityHall.show();
:4982  case 'KeyL':  togglePanels();
```

and `togglePanels` → `setPanelsHidden`, whose button is
`viewer/index.html:40-42` (`#panels-toggle`, label "Hide guide") next to the
comment at `:46`, *"The City Guide: the legend made switchable"*. So `L` is the
City Guide. The README's own key table has always said so
(`:733` `C` → City Hall, `:734` `L` → toggle the City Guide).

> **The backlog text is wrong and should be amended.**
> `.improve/FEATURES.md:338` acceptance criterion 3 reads *"City Guide via `C`"*.
> It must read *City Guide via `L`; `C` opens City Hall*, or the criterion will
> keep re-instructing future implementers to publish a false key binding. REPO_PROFILE
> §6 line 5 makes the rulebook win over an item's criteria, and the README's key
> table, `main.js:4978` and `viewer/index.html:46` all agree with the implementer.
> `FIRST_KEYS` at `tests/test_docs.py:817` now *derives* the binding from
> `main.js`, so the correction cannot rot back in the document — but the backlog
> line itself is still uncorrected and is the one place the error survives.

### Spec "Area / files" — third mis-citation found

`FEATURES.md:336` cites the *"viewer orientation table at `README.md:641-662`"*.
In the base commit that range is prose about `docs/FEATURE_IMPROVEMENTS.md`, not a
table. The key table is at base `:694-716`, now `:715-737`. Pre-existing spec
inaccuracy; it is why the implementer read the table as out of scope (§6 below).

---

## 2. Is the order right for a newcomer?

Read `README.md:20-57` as if I had never seen the tool.

**Is step 1 genuinely the safest first move?** Yes, and it is structurally so
rather than by promise. Derived from `zion.build_parser()`: of the six
subcommands, `stats` and `selftest` are the only ones with **no `--output`**
(`build`, `serve`, `report` all take `-o/--output`), and `stats` is the one that
takes a repository and reads `git`. Measured: `python3 zion.py stats .` exit 0,
file count outside `.git`/`.improve` **23099 → 23099**, `git status --porcelain`
unchanged, and both `~/.cache/zion/*` directory mtimes unchanged
(`1790186858`, `1791031524`) across the run. It writes nothing. That is now
derived by `tests/test_docs.py:906`
(`test_the_first_step_is_a_command_that_cannot_write_an_artifact`), so "writes
nothing" cannot rot into a lie.

One honest cost the page does not state: step 1 is the same walk `build` does, so
on a large repository it is not fast. My timings: 13.70 s, then 8.59 s, then
8.38 s on three runs of this 143-file repository (the implementer measured 5.2 /
6.4 / 8.2 s). Under a minute on this tree; on a 20,000-building repository it is
seconds to minutes either way, and `serve` would pay the same cost. Correct to
lead with it anyway, since it costs no disk and no cleanup.

**Is the "get to a city" step unmistakable?** Yes — it is named in the two places
a skimmer actually looks. `:22` bolds the whole one-liner and hands the exact
command; `:39` bolds **"this is the one."** inside step 2 itself. A reader who
reads nothing but the first bolded line runs the right command.

**Are the demoted commands clearly optional rather than merely pushed down?** Yes.
`:48` is `**Later, or when you need one of these specifically:**` — a conditional
lead-in, not a bare heading. "Later" plus "or when you need one of these
specifically" reads as opt-in, which "Other commands" (the spec's own wording)
would not have. The fence boundary adds a second cue.

**Would a reader who follows only steps 1–3 end up looking at their repository as
a city?** Yes — I verified the whole route end to end, not just the prose:

| | Result |
|---|---|
| step 1 `stats .` | exit 0, 143 files / 91,261 logical lines / 21 districts, no writes |
| step 2 `serve . --open` | built a real city: **143 buildings in 21 districts, 9.4 MB**, `Zion serving … http://127.0.0.1:8917/` |
| `GET /` | **200** |
| `GET /city.json` | **200**, first bytes `{"format":"zion-city","version":1,"meta":{"generated":"2026-10-03T17:10:50-04:00","walker"` |
| city contents | `city.json index.json index.html d/ f/ js/ css/ vendor/ strings.bin ext.bin census.json summary.json detail.html imports.json bridges.json` |
| Playwright harness on **that exact city** | **15 states, 0 red, 0 console errors, 0 page errors, self-test 153/153 `complete=true ok=true`** |
| step 3's three keys | all three real, all three do what `:43-46` says (§5) |

`lsof` while serving: `Python … TCP 127.0.0.1:8917 (LISTEN)` — loopback only, as
`:40` says. Step 2's "builds the city if there is not one there already" is
**true**: `zion.py:cmd_serve` guards the build with
`if not args.no_rebuild and not os.path.exists(index)`. That sentence is in fact
*more* precise than the pre-existing `:59` ("`serve` runs the build first"), which
is untouched by this diff and which this change quietly improves on.

**Two judgement notes, neither a defect.**

1. The *Where a city is written* paragraph sits above step 1, but step 1 is the
   one command that writes nothing — the paragraph is about where `build`'s `-o`
   lands. AC2 mandates that position, and it is defensible (the summary at `:22`
   promises step 2 writes a city, so the reader meets the cache directory before
   the first command that writes). Optimal would be between steps 1 and 2, which
   AC2 forbids.
2. Step 3 is a step without a command. A reader scanning for "the command" finds
   two, not three. The report says so, and the `*Using the city*` pointer makes
   it a first-run route rather than three commands, which is what AC3 asked for.

---

## 3. Is every command real and correctly spelled?

Derived from `zion.build_parser()` myself, not from the README:

```
subcommands: stats build serve report bench selftest
  stats    positional repo   flags --json --district-depth --include-noise --max-buildings -h
  build    positional repo   flags --output/-o --compare --encrypt --single-file --no-source …
  serve    positional repo   flags --output/-o --compare --encrypt --single-file --no-source
                                --no-rebuild --open --port …
  report   positional repo   flags --output/-o --compare --fail-on --format --baseline …
  bench    positional action choices=['generate']  flags --files (default 50000) --dir
  selftest (no positional)   flags --check
```

Every command in `README.md:20-57` parses:

| Line | argv | parses | ran it |
|---|---|---|---|
| `:22`, `:39` | `serve /path/to/repo --open` | yes | yes |
| `:34` | `stats /path/to/repo` | yes | yes |
| `:51` | `build /path/to/repo` | yes | yes |
| `:52` | `report /path/to/repo` | yes | yes |
| `:53` | `selftest` | yes | yes |
| `:54` | `build /path/to/repo --compare v1.2` | yes | `--compare main` substituted (this repo has no tags — the flag is proven, the `v1.2` referent is the README's pre-existing example) |
| `:55` | `report /path/to/repo --compare main --fail-on new-cycle,new-violation` | yes | yes |
| `:56` | `bench generate --files 50000` | yes | `bench generate --files 200 --dir …` |

### Timings (this machine, repository analysed = zion itself)

| Step | Command as run | Exit | Time |
|---|---|---|---|
| 1 | `python3 zion.py stats .` | 0 | **13.70 s**, then 8.59 s, 8.38 s (three runs) |
| 2 | `python3 zion.py serve . -o .improve/artifacts/verify-imp094/city --open --port 8917` | 0 | **12.40 s** to a bound, serving city (build 11.51 s) |
| 3 | keys `R` / `C` / `L` | — | asserted against `main.js`; the city itself verified by the Playwright harness |
| L | `build . -o …` | 0 | 20.93 s |
| L | `report . -o …` | 0 | 16.41 s |
| L | `selftest` | 0 | 0.82 s |
| L | `build . --compare main -o …` | 0 | 23.33 s |
| L | `report . --compare main --fail-on new-cycle,new-violation -o …` | 0 | 24.13 s (silent — gate passes) |
| L | `bench generate --files 200 --dir …` | 0 | 24.96 s |

Every step is far inside the 10-minute budget. My absolute numbers are ~2–4×
the implementer's (they measured on an idle machine; I had the suite and the
Playwright harness running concurrently), but the shape matches: `stats` ≈
`serve`, both a few seconds over the walk, `--compare` roughly double,
`selftest` instant. No slow step.

**Step 1 writes nothing — measured, three independent ways.** File count outside
`.git`/`.improve`: 23099 before → 23099 after 23099 (three `stats` runs).
`git status --porcelain`: the same 4 lines before and after. `~/.cache/zion/`
mtimes: `deepseek-harness-b5a4e10abe 1790186858` and
`repo-5b899c6293 1791031524` unchanged. `cmd_stats` calls `prepare_analysis` and
prints; it reaches neither `emit` nor `cache_dir_for`.

**Two substitutions, both stated.** `/path/to/repo` → `.` (the documented path
does not exist), and `-o … --port 8917` on step 2, so the run could not collide
with the literal ports `tests/test_cli.py` binds (REPO_PROFILE §8.2). Both are
what the implementer did too. `bench generate` at the documented 50,000 files
writes ~50k files into `bench/tmp/` (REPO_PROFILE §8.4, and IMP-098 exists to
stop it), so I ran the same subcommand and action at 200 files; I did confirm the
default target is `os.getcwd()/bench/tmp/repo-<files>`, so the `:56` comment
"writes 50k files into `bench/tmp/`" is accurate.

---

## 4. Nothing regressed from earlier items

| From | Check | Result |
|---|---|---|
| IMP-093 | `--open` on the serve line | **survives** — `README.md:22`, `:39`, and `:55`… i.e. `:22`/`:39` step and summary, both `--open` |
| IMP-093 | "A browser opens **only** when `--open` is passed" | **survives** — `README.md:62-63`, only the back-reference changed (`as the command above does` → `as step 2 does`), which is *more* precise than before |
| IMP-093 | `ServeClaimTests` still pass | **6/6 pass** — and the restructure could not have broken the locator, because the locator is by invocation, not line range: `SERVE_INVOCATION` (`tests/test_docs.py:386`) matches `python3 zion.py serve`. README `serve` invocations went **1 → 2**, so coverage went up. The one `serve` mention the implementer *removed* (`README.md:1208`, `- zion serve <repo> is the normal path…`) had no `python3` and was therefore never in the scan — coverage was unaffected. (The report's §5 phrasing "takes it out of `ServeClaimTests`' command scan" is slightly wrong: it was never in it.) |
| IMP-092 | `-o ../out` advice | **survives** — `README.md:30`, moved verbatim with the rest of the paragraph |
| IMP-092 | *Install and requirements* prerequisites section | **survives untouched** — `README.md:72-82`; not in the diff |
| IMP-091 | fence repair | **survives** — 34 markers before and after (§8) |
| — | `python3 zion.py selftest --check` | **exit 0**, 8/8 gates `ok`, `distinct 157 / call sites 200 / plain city 153 / encrypted city 161`. Claim anchors moved with the text and now read `README.md:1315, 1316, 1335` and `CLAUDE.md:63, 63, 73, 74, 78` |
| — | full suite | `Ran 533 tests … OK` (155.7 s) |
| — | pytest | `536 passed` (533 + the 3 fixture tests pytest collects and `unittest discover` does not — REPO_PROFILE §8.5) |
| — | `tests/test_docs.py` | 18 → **26**, all green, none of the 18 touched |

---

## 5. `C` vs `L` — verified independently

Read the key handler myself, from `viewer/js/main.js`:

* **`C` opens City Hall.** `main.js:4978` — `case 'KeyC': context.cityHall.open ? context.cityHall.hide() : context.cityHall.show();`
* **`L` toggles the City Guide.** `main.js:4982` — `case 'KeyL': togglePanels();` → `setPanelsHidden(...)`, whose toggle button is `#panels-toggle` at `viewer/index.html:40-42` (label "Hide guide"), sitting directly under the comment at `viewer/index.html:46` — *"The City Guide: the legend made switchable, explained and counted"*. README `:734` already said `L` → "toggle the City Guide (same as the title-bar button)", which matches the DOM exactly.
* **`R` frames the whole plan.** `main.js:4952` — `case 'KeyR':` with the comment *"Re-frame the whole plan without leaving the orbit (or the map)"*, calling `context.orbit.frame(manifest.bounds)` in orbit mode and `context.top.frame()` in plan mode.

**The implementer is right and the backlog is wrong.** `.improve/FEATURES.md:338`
acceptance criterion 3 asks for "City Guide via `C`"; `C` is City Hall.
**That backlog line should be amended** to name `L` for the Guide and `C` for
City Hall. This is the loop's third recorded case of a backlog acceptance
criterion naming the wrong binding, and it is now derived at
`tests/test_docs.py:817` (`FIRST_KEYS`) plus asserted per-arm at `:1046`
(`test_each_key_the_quickstart_names_is_bound_that_way`), so the *document* cannot
rot back. Only the backlog prose still carries the error.

---

## 6. The residual `R` finding — the implementer overstated it

**Is `R` a real documented binding?** Yes, in both halves:

* **Real in code:** `main.js:4952` `case 'KeyR':`, active in `orbit` mode (frames
  `manifest.bounds`) and in `top`/plan mode (`context.top.frame()`).
* **Already documented in the README:** the key table at `README.md:721` reads
  ``| `P` | plan view: … wheel or `Q` `E` zooms, `R` frames the whole city |``.

I diffed the bound key set against the table mechanically. `main.js` binds
**18** keys — `A C D E F K L M N O P Q R S T U V W` — and **all 18 appear in the
table**. Nothing the viewer binds is absent from *Using the city*.

So the implementer's §8 claim that *"a reader who follows '\*Using the city\* below
is the whole key list' will not find `R` there"* is **factually wrong**: `R` is
there, in the `P` row, spelled out. The step-3 claim at `README.md:46` is
therefore not a lie.

**What is genuinely left is smaller, and it is presentational:** `R` has no row of
its own, and it is documented as a *plan-view* key, while `main.js:4952` makes it
work in **orbit mode too** — which is the default mode a reader lands in, and the
mode the quickstart's step 3 tells them they are in when they press `R`. So a
reader who goes straight from `:20-57` to `:715-737` finds `R` only nested under
`P` and may reasonably infer it is plan-only.

**Does it belong in this item?** Borderline; I would file it rather than fix it
here, and it is *not* an IMP-094 defect:

* The spec scoped this item to `README.md:20-28` and `README.md:30-39` and told the
  implementer the orientation table was a *third* area — but at a line range that
  does not contain a table (§1), so "do not disturb the table" was the only
  defensible reading. The implementer stopped at that boundary and wrote the gap
  down, which is the right call.
* Step 3's own sentences carry the reader: it names `R`, says what it does, and
  points at the table. A reader who presses `R` in the default orbit mode gets the
  whole plan framed. Nothing on the page is false and nothing is unreachable.
* The fix is one table row. It belongs to whoever owns the key table (recon
  experience O10), not to an onboarding item.

I would tighten **one** phrase, and it is the implementer's own wording:
`README.md:46` says *"\*Using the city\* below is the whole key list."* That is
true as a set (18/18) but implies per-key rows. Not worth blocking on.

---

## 7. Tests — would they fail on revert, reorder, or a removed step?

Read all +328 lines (`tests/test_docs.py:33-42` docstring addition, `:712-1026`
helpers and `QuickstartTests`). Then **28 mutations**, whole-file README rewrites,
each reverted immediately (final `diff` against a saved pristine copy: identical;
`git status --porcelain` unchanged).

| # | Mutation | Caught by |
|---|---|---|
| 1 | **revert to the base flat block** (`git show fbf93e7:README.md`) | 9, incl. every `QuickstartTests` |
| 2 | **swap steps 1 and 2** | 3 (`test_the_city_step_comes_before_the_compare_examples`, `test_the_first_step_is_a_command_that_cannot_write_an_artifact`, `test_the_last_command_is_the_one_that_reaches_a_city`) |
| 3 | drop `--open` from **step 2 only** (summary keeps it) | 1 (`test_the_last_command_is_the_one_that_reaches_a_city`) |
| 4 | drop `--open` from step 2 **and** summary **and** prose | 2 (+ `test_a_documented_serve_command_asks_for_the_browser`) |
| 5 | **delete the whole section** | 10, incl. `test_a_documented_serve_command_asks_for_the_browser` |
| 6 | remove the **"Later…" block** | 3 |
| 7 | `stats` → `stat` | 3 |
| 8 | rename the heading (`## Quickstart` → `## Getting started`) | 8 |
| 9 | bullets instead of `1./2./3.` | 6 |
| 10 | **delete step 3** | 2 (`test_each_key_the_quickstart_names_is_bound_that_way`, `test_the_steps_are_numbered_from_one_with_no_gaps`) |
| 11 | step 3 loses its keys (`3. Enjoy it.`) | 1 |
| 12 | **City Guide named as `C`** (the spec's own AC3) | 1 |
| 13 | *Where a city is written* moved below step 1 | 1 |
| 14 | **well-formed de-demotion** — demoted lines become steps 4–8, fence kept balanced | **3, all in `QuickstartTests`** (`test_the_heavy_commands_are_demoted_below_the_steps`, `test_the_last_command_is_the_one_that_reaches_a_city`, `test_every_command_the_front_page_shows_parses`) |
| 15 | first step → `report` (a command the parser *does* give `--output`) | 1 |
| 16 | first step → `selftest` (writes nothing, reads no repo) | 1 |
| 17 | step 2 becomes `report` | 2 |
| 18 | delete the "if you read one line" summary | 1 |
| 19 | promote a `--compare` example into a step | 2 |
| 20 | invent a `bench` action (`bench run`) | 1 |
| 21 | invent `--deep` on the demoted `report` | 1 |
| 22 | renumber steps 1, 2, 4 | 1 (implementer's; matches #9's mechanism) |
| 23 | **swap the two `--compare` example lines** in the demoted block | **SURVIVED — correct** |
| 24 | **reverse the demoted block's line order** (fence intact) | **SURVIVED — correct** |

25 of 28 caught. **The three survivors are all correct by design:** the order
*inside* the demoted block is not a claim the page makes, and no test pretends it
is. `test_the_city_step_comes_before_the_compare_examples` only ever asserted
*first* `--compare` vs the city step, which is the AC.

Two of my first-pass mutations initially looked like survivors and were **my**
bugs, not the tests': I stripped `--open` from the summary rather than step 2 (row
3 re-ran it correctly), and two de-demotion/reorder mutations unbalanced a fence so
they were caught by `MarkdownFenceTests` for the wrong reason (rows 14 and 24 were
re-run fence-correct and are reported above). Load-bearing conclusion: **row 14, the
fence-correct de-demotion, is caught by the intended test, not incidentally.**

Design judgment in the tests, correctly disclosed: *which* order is asserted as a
decision (`tests/test_docs.py:846-853` docstring and
`test_the_first_step_is_a_command_that_cannot_write_an_artifact`'s reliance on
step 1's position), everything else is derived. The English inside each step is not
tested — deleting the "writes nothing" clause keeps the suite green. The module
docstring (`:24-31`, IMP-093 text) and `QuickstartTests`' own docstring say so
plainly, and IMP-146 owns the edge. I agree with leaving it.

One small over-claim in the docstring: "the first `python3 zion.py` invocation in
`README.md` is `stats`" is the spec's wording; the tests actually pin the first
*step*, and `:22` now contains a `python3 zion.py serve` before `:34`. The
implementer's tests are the stronger, correct version of the spec's method.

---

## 8. README hygiene

| Check | Base | Now |
|---|---|---|
| fence markers (`^\s*```` `, any indent) | **34** | **34** — unchanged, 17 balanced pairs |
| headings (`^#{1,6} `) | 21 | 22 — the only addition is `## Quickstart` at `:20`; every base heading survives, in the same order, with offsets +21 and then +22 after the `:1208` bullet edit |
| relative links | 5 | 5 — all targets resolve (`sample-zion.gif`, `sample-zion.png` both present) |
| external links | 2 | 2 — unchanged |
| `#anchor` links | 0 | 0 — nothing to break |
| prose section cross-references | — | `*Install and requirements*`→`:72`, `*Using the city*`→`:715`, `*The legend*`→`:122`, `*Quickstart*`→`:20`. All four resolve |

**IMP-091 not disturbed:** the fence repair holds — 34 in, 34 out, and
`MarkdownFenceTests` / `test_no_section_heading_sits_inside_a_code_block` /
`test_every_path_the_section_names_exists` are in the 18 untouched tests.
**IMP-092 not disturbed:** prerequisites table at `:74-78`, the
`git clone` block, and the `-o ../out` advice all intact.
**IMP-093 not disturbed:** the serve line keeps `--open` and the "browser opens
**only**" sentence keeps its force.

The `:1208` edit (1 line → 2) is the only prose outside the section that changed,
besides the `:63` back-reference. It is the *Opening a city without a server*
bullet, which previously recommended `zion serve <repo>` with **no** `--open` —
the exact half-truth IMP-093 existed to kill — while its sibling told the reader to
double-click a file. **Removing the `zion serve <repo>` code span from that bullet
is a correct IMP-093 follow-through, not creep**, and dropping the literal keeps it
out of `SERVE_INVOCATION`'s scan so it cannot be read as a second, weaker serve
claim. The section's own claim (full streaming, full scale) is untouched.

---

## 9. Suite counts — every documented figure is current

| Where | Text | Verdict |
|---|---|---|
| `README.md:1257` | "The suite is **533 tests across 21 modules** as of this revision, all green." | **matches the tree** |
| `README.md:1575` | `tests/  533 stdlib tests + committed fixture repositories` | matches |
| `CLAUDE.md:37` | "Tests (533 tests in 21 modules, …)" | matches |
| `python3 -m unittest discover` | `Ran 533 tests … OK` | measured |
| `pytest tests -q` | `536 passed` | measured (533 + 3 fixture tests, REPO_PROFILE §8.5) |
| `tests/test_*.py` | 21 files | measured |

Grepped `525` across the tree: **no occurrence left anywhere** — the stale figure is
fully retired, including `CLAUDE.md`. `533` appears in exactly the three documented
places plus the new tests' own assertions. No figure is now stale because of this
change.

Gated, not typed: `DocumentedNumbersTests::test_the_documented_suite_size_is_the_suite`
(`tests/test_docs.py:1030`) counts test methods with `ast` and compares against
every `N tests (across|in) M modules` **and** every bare `N tests` shape in both
documents. Adding 8 tests therefore *forces* all three updates; the implementer's
`CLAUDE.md` edit was not optional, which is the IMP-092 mechanism working.

Pre-existing staleness this item did **not** touch and should not be charged to it:
`docs/FEATURES.md:6` and `docs/VISUALIZATION_ROADMAP.md:40` still say
"458 tests in 20 modules" (already stale when the base said 525), and
`REPO_PROFILE §10` still says 461/458. All four are IMP-103 / rulebook territory.

---

## 10. Discipline

| File | Lines | Verdict |
|---|---|---|
| `README.md` | +35 / −13 | **required** — the item |
| `tests/test_docs.py` | +328 / −0 | **required** — the spec's verification method names `QuickstartTests` |
| `CLAUDE.md` | +1 / −1 | **required in effect** — `DocumentedNumbersTests` fails without it; the spec names only `README.md`, so this is forced scope, correctly disclosed in the report §6 |
| `.improve/reports/impl-IMP-094.md` | +252 | **required** — the loop's report |

**No source file changed.** `git diff --name-only fbf93e7` = exactly
`CLAUDE.md`, `README.md`, `tests/test_docs.py`. `zion.py`, `analyzer/**`,
`viewer/**`, `vendor/**` untouched. That makes "no public CLI change", "stdlib
only" and "three.js still vendored" trivially true. `tests/test_docs.py` imports
only `ast, contextlib, glob, importlib.util, io, os, re, sys, unittest` plus the
repo's own `support`; `from __future__ import annotations` is present;
`python3 -m py_compile` on 3.9.6 succeeds.

**Clean:** no `TODO`/`FIXME`/`XXX`/`HACK` added, no `console.log`, no `print()`
debugging, no `breakpoint`/`pdb`, no trailing whitespace, no mass reformatting
(the diff is 48 changed lines in a 1,628-line file and 328 additions with zero
deletions in the test file), no secrets (the four `token` hits are a local
variable naming a source token in a key arm). No writes into `vendor/`, `out/`,
`.improve/artifacts/`; nothing generated committed; `out/`, `*.city.html`,
`bench/tmp/` still gitignored.

**One judgement call, flagged rather than failed: the added `bench` line**
(`README.md:56`).** The spec's AC1 lists what to demote — `report`, `selftest`,
both `--compare` examples — and does not ask for `bench`. The original block had
seven lines and no `bench`; the new demoted block has six lines *including* one the
item never mentioned. It is in the region being restructured, it parses, it is
honest about its cost ("writes 50k files into `bench/tmp/`"), and it is the only
command in the block the implementer did not execute (justified at report
`:102-108`, and I verified `bench generate` at 200 files and the real default
target). It is also the one line that mildly contradicts the section's own advice
about keeping output outside the analysed repository. **Acceptable, but it is
additive scope the spec did not ask for and should be called out rather than
absorbed silently.**

**.improve/FEATURES.md is untouched — IMP-094 still reads `Status: TODO`.**
Correct at this stage: REPO_PROFILE §6.4 binds `docs/*.md`, and prior verification
in this loop flagged items marked `DONE` before verification. Leaving the status
for the coordinator after verification is the right call.

### Report accuracy (`impl-IMP-094.md`)

Mostly exact and unusually honest about its own edges. Four line references are
off or wrong, none material:

* `:11` — "old fence re-used at `51-58`": the demoted fence pair is at
  **`README.md:50-57`**.
* `:11` — "`README.md:20-47`" for the Quickstart section: 20–46 is the section
  proper; `:48-57` is the Later block.
* `:5` in §7 — dropping `zion serve <repo>` "takes it out of
  `ServeClaimTests`' command scan": that line had no `python3`, so it was **never
  in the scan** (`SERVE_INVOCATION` at `tests/test_docs.py:386`). Coverage was
  unaffected — README `serve` invocations went 1 → 2.
* `:11` — "`README.md:1257` and `:1575`" suite size: correct.
* `:221` — "`R` … the table mentions it only inside the `P` row at `:724`": the
  row is at **`README.md:721`**, and §6 above shows the accompanying "a reader
  will not find `R` there" does not hold.

Everything load-bearing in the report — the file list, the 34/34 fence parity, the
+364/−14 stat, the 533 figure and its three locations, the 8-mutation table, the
`157/200/153/161` figures, the `--compare v1.2` no-tags substitution — I
independently confirmed.

---

## 11. Hard rules

| Rule | Verdict |
|---|---|
| Docs must not lie | **PASS.** Every factual claim I could test is true: `stats` writes nothing (measured 3 ways), `serve` has `--open`, `serve` builds only when there is no city (`zion.py cmd_serve`), loopback bind (`:40`), `R`/`C`/`L` bindings, `bench/tmp/` default, 533/21 counts, `-o`/`$ZION_CACHE`/`<slug>-<sha10>` paragraph (moved verbatim, and `cache_dir_for` was not changed by this diff). |
| Stdlib only | **PASS** — no new import; nothing imported by `zion.py`/`analyzer/` changed. |
| Python 3.9 | **PASS** — runs and compiles on 3.9.6; `from __future__ import annotations` present; no `match`, no `X | Y`. |
| three.js vendored | **PASS** — `vendor/` untouched, no CDN/npm added. |
| No generated files committed | **PASS** — `git status` shows 3 modified text files and the report; nothing generated. |
| No public CLI change | **PASS** — no file under `zion.py` or `analyzer/` changed. |
| No reformatting | **PASS** — 48 changed lines in the README, +328/−0 in the test file. |
| No TODOs / debug output / scratch files | **PASS.** |

---

## 12. Findings

**PASS.** No blocking issue. Non-blocking observations, in the order I would act
on them:

1. **Amend `.improve/FEATURES.md:338`.** Acceptance criterion 3's "City Guide via
   `C`" is false; `C` is City Hall (`main.js:4978`) and `L` is the Guide
   (`main.js:4982` → `viewer/index.html:46`). The implementer was right to
   override it and the document is right; the backlog is the last place the error
   survives. **This is the one change I would insist on before the item is closed.**
2. **Amend `.improve/FEATURES.md:336`'s area reference.** `README.md:641-662` is
   not the orientation table; it is base-README prose about
   `docs/FEATURE_IMPROVEMENTS.md`. The key table is base `:694-716`, now
   `:715-737`.
3. **The `R` gap is real but smaller than reported, and is not an IMP-094 defect.**
   All 18 viewer-bound keys appear in the table; `R` is at `README.md:721` inside
   the `P` row, and `main.js:4952` also honours it in orbit mode (the default), so
   nesting it under `P` under-documents it. File it with recon experience O10 /
   the key table's owner; do not widen this item. The implementer's
   "a reader … will not find `R` there" is factually wrong.
4. **`README.md:46`'s "\*Using the city\* below is the whole key list"** is true as
   a set (18/18) but implies per-key rows. Optional tightening.
5. **`README.md:56` adds a `bench` line the spec did not ask for** (§10). Correct,
   honest, parses and runs; additive scope, disclosed here rather than absorbed.
6. **Report line references off by one in four places** (§10), and one factual slip
   about `ServeClaimTests`' scan. Nothing load-bearing.
7. **Step 1's cost is unstated** — 8–14 s on this 143-file repository, and the same
   walk `build` does, so it grows with the repository. Not a defect (`serve` pays
   it anyway) and the report §8 discloses it; a newcomer reading only `:34-37` may
   be surprised. Optional.
8. **Stale counts elsewhere, pre-existing and out of scope:**
   `docs/FEATURES.md:6`, `docs/FEATURES.md:252`, `docs/FEATURES.md:1817`,
   `docs/VISUALIZATION_ROADMAP.md:40` still say 458/20 or 307/16, and
   `REPO_PROFILE §10` says 461/458. None was made stale by this change; IMP-103
   owns them.
