# IMP-094 — Replace the flat command block with an ordered quickstart

Uncommitted. Docs plus documentation tests; no product code, no viewer, no CLI change.

---

## 1. Files and lines changed

| File | Change |
|---|---|
| `README.md` | `20-28` (old flat fence) replaced by a `## Quickstart` section at `20-47`; old `30-36` *Where a city is written* paragraph moved **above** the first command, verbatim; old fence re-used at `51-58` for the demoted block; `:63` `as the command above does` → `as step 2 does`; `:1208` the `zion serve <repo>` bullet now points at the quickstart; `:1257` and `:1575` suite size 525 → 533 |
| `tests/test_docs.py` | `+328` lines: the module docstring's closing paragraph, seven module-level helpers/constants (`712-827`) and `QuickstartTests` (`829-1026`), 8 new tests |
| `CLAUDE.md` | `:37` suite size 525 → 533 (held by `DocumentedNumbersTests`, so it had to move with the tests) |

Net `git diff --stat`: **3 files, +364 / −14.** No fence added or removed — the
README has 34 fence markers before and after, 17 balanced pairs. No other
heading, table, anchor or link touched; the only new heading is `## Quickstart`.

## 2. The order, and why that order

**1. `stats` → 2. `serve --open` → 3. the first keys in the viewer.**

The defect was not that the commands were wrong. It was that seven commands sat
at equal weight, so a newcomer had to decide for themselves which one to run
first, and the decision is not recoverable from the page. The order puts the
decision in the page:

- **Step 1 is the one that cannot cost anything.** `stats` prints and returns.
  A newcomer who has just cloned has no reason to believe the tool works yet, and
  a first command that wrote a 10 MB city into a directory they did not choose
  would be the wrong thing to ask of them. The README says "writes nothing", and
  that is now checked against the parser rather than trusted (below).
- **Step 2 is the one that gets them to a city**, and it is marked twice: the
  one-line summary at the top names it, and the step itself says **"this is the
  one."** Those are the two places a skimmer actually looks. It builds if needed,
  so step 1 is not a prerequisite of it — the reader who ignores step 1 entirely
  still ends up at a city.
- **Step 3 is not a command**, it is what to do once the city is on screen,
  because the CLI path and the viewer path are one first-run route and stopping
  at the browser leaves the reader with no first move.

`report`, `selftest`, `bench` and both `--compare` examples are demoted below a
bolded **"Later, or when you need one of these specifically:"** line. `build`
goes there too: `serve` builds if needed, so a bare `build` is the "write a city
and stop" case rather than part of the getting-there path.

`*Where a city is written*` now sits **before** the first command, as AC2 asks.
Its text is unchanged. The reason to read it first is that step 2 is the first
command that writes anything, and the reader should meet `-o` and the cache
directory before they run it, not after.

## 3. What I ran, and what it printed

The repository analysed is zion itself (142 files, 21 districts, 5.7 MB of
source). The documented path `/path/to/repo` was substituted with `.` in every
run; step 2 additionally got `-o .improve/artifacts/quickstart-demo --port 8893`
so it could not collide with the ports `tests/test_cli.py` binds (REPO_PROFILE
§8.2). No run wrote into the repo root: the file count outside `.git`/`.improve`
was **23099 before and after**, and `git status --short` shows only my three
files.

### The quickstart, in order

| Step | Command as run | Result | Duration |
|---|---|---|---|
| 1 | `python3 zion.py stats .` | exit 0; `files 142 / bytes 14.8 MB / logical source 90,855 / 21 districts`, then a language table and ~20 `note:` lines | **5.2 s**, then 6.4 s and 8.2 s on two repeat runs (machine load); first-ever run 11.4 s |
| 2 | `python3 zion.py serve . -o .improve/artifacts/quickstart-demo --open --port 8893` | exit 0. `buildings 142 in 21 districts / city size 9.4 MB / analyze 5.06s / total 5.21s`, then `Zion serving …` + `http://127.0.0.1:8893/` | **5.2 s to a served city**, then it blocks |
| 3 | keys `R` / `C` / `L` | verified in `viewer/js/main.js` `case 'KeyR'` (`:4952`, `context.orbit.frame(...)` / `context.top.frame()`), `case 'KeyC'` (`:4978`, `cityHall.show()`), `case 'KeyL'` (`:4982`, `togglePanels()`), and pinned by `QuickstartTests` | — |

**Step 1 produces no artifacts.** Measured, not assumed: file count outside
`.git`/`.improve` 23099 → 23099, `git status --short` → 0 lines, and both
`~/.cache/zion/*` mtimes unchanged (`1790186858`, `1791031524`) across a full
`stats` run. `cmd_stats` (`zion.py:144`) calls `prepare_analysis` and prints; no
`emit`, no `cache_dir_for`.

**Step 2 really does serve a city.** `curl http://127.0.0.1:8893/city.json` →
`200`, first bytes `{"format":"zion-city","version":1,"meta":{"generated":…`,
and `/` → `200`. The directory holds `city.json index.json index.html d/ f/
js/ css/ strings.bin ext.bin …`, 10 MB. `--open` handed the URL to the running
Chrome (PID 594, already open on this machine) — `zion.py:433-434` fires
`webbrowser.open` 0.4 s after the URL is printed, and `ServeClaimTests::
test_the_browser_is_opt_in` pins that the flag is opt-in.

### The demoted block, for completeness

| Command as run | Result | Duration |
|---|---|---|
| `python3 zion.py build . -o …` | exit 0; 142 buildings, 9.4 MB | **5.6 s** |
| `python3 zion.py report . -o …` | exit 0; report written, `# Architect's report: zion`, `142 files, 90,855 logical lines in 21 districts at fbf93e70721b` | **4.9 s** |
| `python3 zion.py selftest` | exit 0; `distinct 157 / call sites 200 / plain city 153 / encrypted city 161` | **0.13 s** |
| `python3 zion.py build . --compare main -o …` | exit 0; `changed since main (ca6db55): 35 added, 0 removed, 8 grown, 0 shrunk` | **9.1 s** |
| `python3 zion.py report . --compare main --fail-on new-cycle,new-violation` | exit 0, silent — the gate passes | **9.0 s** |
| `python3 zion.py bench generate --files 200 --dir …` | exit 0; `wrote 208 files … 40 commits in 4.7s` | **4.8 s** |

**Two substitutions, stated rather than hidden.**

- `--compare v1.2` has no referent here: this repository has **no tags**
  (`git tag` is empty, `git describe --tags` → `fatal: No names found`). I ran
  the same flag against `main` to prove the command works. The README keeps
  `v1.2`, because a release tag is what a reader comparing against a release has
  and it is the README's existing example.
- Bare `python3 zion.py bench` was **not run**. It writes 50,003 files into
  `bench/tmp/` inside the checkout — REPO_PROFILE §8.4 records ~148 s and 316 MB,
  and IMP-098 exists to stop exactly that. Running it would have dirtied the
  working tree for no new information. `bench generate --files 200 --dir …` is
  the same subcommand and the same `generate` action, so the command in the block
  is verified to exist and to run; its documented comment says plainly that it
  writes 50k files into `bench/tmp/`.

## 4. How the quickstart is kept derived

`tests/test_docs.py::QuickstartTests`, 8 tests. Same convention as the rest of
the module: the prose is checked against a derivation, never against a second
typed copy of it.

| Test | What it derives from |
|---|---|
| `test_the_steps_are_numbered_from_one_with_no_gaps` | the section's own top-level `N.` items; asserts 1…n ascending |
| `test_the_first_step_is_a_command_that_cannot_write_an_artifact` | `zion.build_parser()`: the first step must parse, must take a `repo` positional, and the parser must give it **no `--output`** — which is what "writes nothing" means at the level a reader can check |
| `test_the_last_command_is_the_one_that_reaches_a_city` | `build_parser()` accepts the command and the parser really has `--open` |
| `test_every_command_the_front_page_shows_parses` | every command in the section — steps, summary and demoted block — is handed to `build_parser().parse_args()`; a renamed subcommand, a renamed flag and an invented flag all fail here, which a name list would not catch |
| `test_the_heavy_commands_are_demoted_below_the_steps` | line ownership derived from the step structure: `--compare`, `--fail-on` and `bench` may not appear on a line a step owns, and must appear on one it does not |
| `test_the_city_step_comes_before_the_compare_examples` | line order inside the section |
| `test_where_a_city_is_written_is_read_before_the_first_command` | line order inside the section |
| `test_each_key_the_quickstart_names_is_bound_that_way` | `viewer/js/main.js`: the letters the quickstart names must be `case 'KeyX':` arms, and `R`/`C`/`L` must contain `.frame(`, `cityHall`, `togglePanels` respectively |

The documented path `/path/to/repo` is swapped for the probe `zion-doc-probe`,
so no check is ever pointed at a directory that exists, and the trailing `#`
comment of a bare line is dropped rather than parsed as argv.

**Load-bearing, measured.** Eight mutations of the README, each reverted
immediately, each caught:

| Mutation | Result |
|---|---|
| `stats` → `stat` (invented subcommand) | FAILED, 3 tests |
| drop `--open` from step 2 | FAILED, 1 |
| swap steps 1 and 2 so `serve` is first | FAILED, 3 |
| promote a `--compare` example into a step | FAILED, 2 |
| `R` → `Z`, a key the viewer does not bind | FAILED, 1 |
| move *Where a city is written* below step 1 | FAILED, 1 |
| invent `--deep` on a demoted `report` | FAILED, 2 |
| renumber the steps 1, 2, 4 | FAILED, 1 |

The README was restored byte-identically afterwards (`diff` against a copy: no
output), and re-verified green.

**What these tests do not cover, stated rather than implied.** *Which* order is
asserted as a design decision — that `stats` is first and `serve --open` last is
a choice being sold to a reader, not a fact derivable from the tree, and it is
hardcoded here on purpose. And the reasoning inside each step is English: delete
the clause explaining *why* `stats` writes nothing, or replace the whole
quickstart with three bare commands, and the suite stays green apart from the
three commands that must survive. That is the same edge `QuickstartTests`' own
docstring records, and it is IMP-146's to close.

## 5. The `:1208` residue

`README.md:1208`, in *Opening a city without a server*, read:

```
- `zion serve <repo>` is the normal path: full streaming, full scale.
```

Its sibling opens by double-click, so the bullet recommended a command with no
`--open` — the exact half-truth IMP-093 was about — and it now duplicated what
the quickstart says. It cost one line, so it is folded in:

```
- `serve` is the normal path: full streaming, full scale. Step 2 of the
  *Quickstart* above is the command; this section is the way round it.
```

Dropping the `zion serve <repo>` code span also takes it out of
`ServeClaimTests`' command scan (which requires `python3 zion.py serve`), so the
bullet can no longer be read as a second, weaker documented `serve` invocation.
The section's own claim — full streaming, full scale — is untouched. No
unrelated prose in that section was restructured.

## 6. Every gate

| Command | Result |
|---|---|
| `python3 zion.py selftest --check` | **exit 0**, 8/8 gates `ok`, `distinct 157 / call sites 200 / plain 153 / encrypted 161` — unchanged. Claim anchors moved with the text (`README.md:1315, 1316, 1335`) |
| `python3 -m unittest discover -s tests -p 'test_docs.py' -q` | baseline **18**, now **26**, OK. +8, all green, none of the 18 touched |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | baseline **525**, now **533**, OK (132.9 s) |
| README fence parity | 34 markers before, 34 after |
| `git status --short` | `M README.md`, `M tests/test_docs.py`, `M CLAUDE.md`, and nothing else |

The suite-size figure is itself gated: `DocumentedNumbersTests` counts test
methods by `ast` and compares against the three places the documents state it, so
adding 8 tests broke `README.md:1257`, `README.md:1575` and `CLAUDE.md:37` until
they were updated to 533. That is the IMP-092 mechanism working, and it is why
`CLAUDE.md` is in this diff despite the item naming only `README.md`.

## 7. One place the binding spec is wrong, and what I did

`.improve/FEATURES.md` IMP-094 acceptance criterion 3 asks the quickstart to name
**"City Guide via `C`"**. In this viewer `C` is City Hall, not the City Guide:

```
viewer/js/main.js:4978    case 'KeyC':  context.cityHall.open ? … : context.cityHall.show();
viewer/js/main.js:4982    case 'KeyL':  togglePanels();
```

and the README's own key table at `:732-733` has always said the same
(`C` → City Hall, `L` → toggle the City Guide). `R` → frame the whole plan is
correct (`main.js:4952`, `context.orbit.frame(...)` / `context.top.frame()`) —
though the table mentions it only inside the `P` row at `:724`.

REPO_PROFILE §1 makes the rulebook win over an item's criteria, and writing
"City Guide via `C`" would have put a fresh false claim on the front page in the
very commit meant to remove two. Step 3 therefore documents `R` = frame the whole
plan, `C` = **City Hall** (the repository report card), `L` = **City Guide** — and
`FIRST_KEYS` in the new tests now *derives* that binding from `main.js`, so the
correction cannot rot back.

## 8. Uncertain

- **The key table under *Using the city* (`README.md:717-736`) still omits `R` as
  its own row** (it is mentioned only inside the `P` row at `:724`). That is
  recon-experience O10, a separate
  finding, and it is the table a step-3 reader is sent to — so a reader who
  follows "*Using the city* below is the whole key list" will not find `R` there.
  Fixing it means editing a table this item was told not to disturb; I left it.
- **`--compare v1.2` is not runnable in this repository** (no tags). I verified
  the flag with `main` instead. If a reader copies it into a repository that has
  a `v1.2` tag it works; the README's existing example was already this.
- **A quickstart that also explains `--output` could drift from the parser's
  default.** I kept the port number out of step 2 for that reason ("serves it on
  `127.0.0.1`", the URL is printed) rather than adding a figure the tests would
  then have to police.
- **Step 1 takes 5–8 s on this 142-file repository** and says nothing about its
  cost. For a much larger repository `stats` is the same walk `build` does, so
  step 1 is not free. It is still the right first command: it costs no disk and
  no cleanup, which is the property that matters when nothing is known about the
  repository yet.
- **No Playwright/canvas verification** was done for step 3, because this change
  moves no viewer code and every key claim is asserted against `main.js`'s own
  source by `QuickstartTests`. The keys themselves are unchanged viewer
  behaviour.
- **The browser was already running** on this machine (Chrome PID 594) so
  `--open` handed the URL to it rather than launching a new process; the flag's
  effect is confirmed by `zion.py:433-434` and
  `ServeClaimTests::test_the_browser_is_opt_in`, not by a screenshot of a
  freshly-spawned browser.
- **`.improve/artifacts/quickstart-demo` (10 MB) and
  `.improve/artifacts/quickstart-step1.txt` were left in place** as the evidence
  for the run above. Both are outside `git` via `.git/info/exclude`, and the
  other scratch directories I created (`quickstart-demo-build`,
  `-compare`, `-bench`, `-report.md`, `-gate.md`) were removed.
- Nothing was committed or pushed. `.improve/FEATURES.md` was not edited.