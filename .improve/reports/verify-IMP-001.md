# verify-IMP-001 — independent review (attempt 2 of 3)

**Reviewer:** independent verifier — did not write the change, did not write attempt 1, did not
reuse attempt 2's fixtures or its numbers.
**Date:** 2026-10-02 · **Base / HEAD:** `9f6895d` (change uncommitted in the working tree)
**Scratch root:** `/var/folders/l0/gn7dj92d4qxggm9b2x9cgn440000gn/T/kilo/v2-imp001/`
**Verdict:** **PASS** — 2 of 3 criteria met outright, AC3 met in substance and **unmet in its
letter**; the spec text for AC3 is defective and needs amending. I2, I3, I4 and I5 are genuinely
resolved, proved by independent reproduction and by mutation testing. Five non-blocking issues,
none of which discloses a byte obtained by traversing a symlink.

---

## 1. Criteria audit

Spec: `.improve/FEATURES.md:194-206`.

### AC1 — `_classify` treats a symlinked path as non-source so `_floor_payload` emits an empty
`f/*.src`, and the symlink still appears as a building → **MET** (and closed by a *total* rule,
not a case list)

| Part | Proof (file:line) |
|---|---|
| the question is asked of **every** component below the root | `analyzer/walk.py:165-190` `_link_in_path` walks `rel.split("/")` down from `root` and returns `True` at the first link; memoised per absolute path |
| non-name components fail closed | `walk.py:181-182` — `""`, `"."`, `".."` all return `True` |
| classification short-circuits before any filesystem read | `walk.py:209-217` — `crosses` is computed first; `size = 0`, `is_binary = True`; the `getsize` / `_looks_binary` ladder at `walk.py:219-228` is never reached |
| the target is never opened anywhere | `metrics.py:649` `parse_pkg.parse_file(entry.abs, …, entry.is_binary)` returns at `parse/__init__.py:380-381` before `read_text`; `metrics.py:674` `footprint_for(entry.size, …)` takes a number, not a path |
| empty `f/*.src` | measured: for all 63 symlink payloads across 8 of my own cities, `f/<id>.json` = `{"binary": true, "bytes": 0, "srcBytes": 0, "symlink": true}` and `f/<id>.src` is **0 bytes** |
| the link is still a building | `out-repA`: 5 flagged buildings; `out-repE`: **51** flagged buildings (one symlinked directory + 50 tracked paths behind it) |
| the fact reaches every stage without a second filesystem question | `walk.py:136` `FileEntry.is_symlink` → `metrics.py:465` → `metrics.py:702`; readers at `deps.py:340`, `architecture.py:902`, `emit.py:2638`, `report.py:569`, `metrics.py:830` |

**I independently re-derived the reader inventory** (did not take the report's table on faith).
Every `open(` / `read_text(` / `read_bytes(` in `analyzer/` and `analyzer/parse/`:

| Site | Guarded? |
|---|---|
| `architecture.py:434` (`load_rules`) | ✅ `crosses_symlink(root, rel)` at `:431` |
| `architecture.py:905` (`_read`) | ✅ `record.is_symlink → ""` at `:902` |
| `owners.py:303` | ✅ `crosses_symlink(root, rel)` at `:301` |
| `deps.py:323` (`_read`) via `_manifests` | ✅ `record.is_symlink` skip at `:340` |
| `emit.py:1355` (`_readme_purpose`) | ✅ `crosses_symlink` at `:1352` |
| `emit.py:2642` (`_floor_payload`) | ✅ unreachable for `is_binary` records |
| `parse/__init__.py:396` (`parse_file`) | ✅ short-circuits at `:380` on `is_binary` |
| `parse/tabular.py:62,81,118` (`parse_data_file`) | ✅ only reached when `is_binary` is False |
| `testmap.py:162` (`_test_identifiers`) | ✅ caller filters `not f.is_binary` (`testmap.py:245`, `:382`) |
| `history.py:153` (`_read_json`) | n/a — reads the analyzer's own census file |
| `emit.py:386,3148,3155,3158,3162,3188,3196`, `history.py:344,358,544` | n/a — read/write `out_dir` or the git tarball |

`metrics.py` is the only other `.abs` consumer and it is numeric. **No path remains that opens a
symlink target and publishes anything derived from it.**

### AC2 — a new `SymlinkSourceTests` builds a scratch git repo with a symlink to a sentinel file
and asserts the sentinel appears in no `f/*.src` and in no `city.json` / chunk payload → **MET**

- Class at `tests/test_walk.py:92`; twelve tests at `:177, :198, :213, :225, :246, :272, :305,
  :312, :318, :338, :357, :373`.
- The target is genuinely outside the analyzed repo (`_outside_file`, `tests/test_walk.py:98-104`,
  writes beside `<tmp>/repo`), and the link is a real `os.symlink` committed with `git_commit`, so
  `git ls-files` lists it.
- `_payloads` (`tests/test_walk.py:113-118`) walks the **whole output tree** for `.json`, `.src`
  and `.bin` — `city.json`, `d/*.json`, `f/*.json`, `f/*.src`, `strings.bin`, `ext.bin`,
  `index.json`, `summary.json`, `census.json` — so the assertion covers exactly the payloads AC2
  names, and `test_the_targets_text_is_in_no_emitted_payload:225` carries a non-vacuity probe.
- `test_the_text_behind_a_linked_directory_is_in_no_emitted_payload:246` repeats the whole thing
  for the **parent-directory** shape, so AC2's assertion is not confined to the final component.

### AC3 — "the same test asserts `logical_loc` for the symlinked building is 0 **and** a
`flags.notes` line **names** the skipped symlink" → **PARTIAL: first conjunct MET, second
conjunct UNMET IN ITS LETTER. The spec text is defective and must be amended.**

`logical_loc == 0` is met and asserted (`tests/test_walk.py:238, :262, :283, :311`) and I
confirmed it independently: `parse_file` returns `ParseResult(language="binary", logical_loc=0)`
at `parse/__init__.py:380-381` for every symlink record, and `metrics.py:659` uses
`result.rows or result.logical_loc`, both `None`/`0`.

**The "names" conjunct is not met, and I re-checked that the prior round's reasoning still holds.
It does.** `manifest.flags.notes` is still verbatim plaintext in every build:

- `CLAUDE.md:359-362` is unchanged by this diff and still says "`city.json` is plaintext even
  under `--encrypt`, so a row, a flag or a note that would name repository text has to go through
  the string table. A note added straight into the manifest is a leak that ships in every
  encrypted build."
- `analyzer/architecture.py:122-128` is unchanged: "**A note carries no path and no name.**"
- `tests/test_architecture.py::LockedNoteTests` is in the 470-test green run.
- I confirmed the note's text directly: for `out-repA` the only symlink note in `city.json` is
  `"5 path(s) in this repository cross a symlink -- the path itself, or a directory above it --
  and are drawn as buildings that are never read. …"` — a count, a reason and a pointer. No path.

A link's own path is repository text. Putting it in `flags.notes` would publish a repository
filename out of a locked city: the same defect this item exists to stop, one field over.
REPO_PROFILE §6 makes the resolution explicit — "If a rule here conflicts with a backlog item's
acceptance criteria, the rule wins and the item is wrong." So the letter is unsatisfiable and the
substance is what counts.

**The names genuinely ship, and I verified each channel end to end myself** (not from the report):

1. `f/<id>.json` carries `"symlink": true` beside the interned path (`emit.py:2638`), inside
   `--encrypt`'s scope. Verified on disk in 5 of my own cities: 63 flagged payloads total
   (`repA` 5, `repB` 2, `repC` 2, `repD` 2, `repE` 51), every one `{"binary": true, "bytes": 0,
   "srcBytes": 0, "symlink": true}`.
2. **The viewer now consumes it** — `viewer/js/detail.js:279-286`. Rendered in chromium against
   `out-repA` via `detail.html?b=1`: DOM outline `H2 :: "Behind a symlink"` immediately followed by
   `p.hint :: "Nothing was read for this path: it is a symlink, or it sits inside one. …"`;
   **0 console errors, 0 page errors**. Uses the module's own `el()` helper (`detail.js:40`) and the
   existing `.hint` class (`viewer/css/hud.css:531`).
3. `report.build_report()["symlinks"]` (`report.py:569`) and a `## Symlinks` section
   (`report.py:959-968`). Verified on my own repo: `zion report <repo> --format md` prints
   `- \`t_direct.py\``, `- \`t_many\``, … ; `--format json` yields 5 names; for `repE`, **51**.

**Plainly, then: AC3 is not satisfied as written. The implementation delivers its intent through
two channels that do not break a higher rule, and `.improve/FEATURES.md` must be amended** to
"a `flags.notes` line states the count and the reason, and each skipped path is identified by
`"symlink": true` in `f/<id>.json` and named in `zion report`". The status should then flip from
`TODO`. Until that happens the backlog carries a standing contradiction. (Same finding as the prior
verifier's §8-I1; unchanged, and the implementer correctly declined to edit the backlog.)

---

## 2. Independent reproduction of I2 — and attempts to break it again

I built every fixture from scratch, in my own scratch root, with my own markers. I did **not** reuse
`tests/test_walk.py` or attempt 2's `$W/repo-parent`.

Outside-the-repo secret pools at `$V/outside`, `$V/outsideB`, `$V/outsideB2`, `$V/many2`,
`$V/outsideG`. Probe: `probe.py` greps **every file in every output tree** (not just `.src`) for
11 marker strings and 10 outside absolute-path substrings.

### 2.1 The eight shapes, built, and their results

| Fixture | Shape | Pre-change (`git archive HEAD`) | Post-change (plain / `--single-file` / `--encrypt`) |
|---|---|---|---|
| `repA` | tracked link → file outside; link → link; dangling link; link → `.` (back into the repo); link → dir of 40 files | **2 leaked `.src`** (`f/1.src` `AKIA-V2CHAIN-3333`, `f/2.src` `AKIA-V2FILE-2222`) | **0** in all three modes |
| `repB` | tracked `zeta/module.py`, working tree `zeta -> $V/outsideB` (parent-directory) | **1 leaked `.src`** (`f/4.src` `AKIA-V2B-5555`) | **0** |
| `repC` | symlinked directory **two levels up**: tracked `p/q/r.py`, `p -> $V/outsideB` | **1 leaked `.src`** (`AKIA-V2C-6666`) | **0** |
| `repD` | symlink **in the middle of a path**: tracked `a/link/b.py`, `a/link -> $V/outsideB2` | **1 leaked `.src`** (`AKIA-V2D-7777`) | **0** |
| `repE` | **symlinked directory containing 50 files**, tracked individually, working tree `big -> $V/many2` | **50 leaked `.src`** (`f/0.src` … `f/49.src`, one per file) | **0**; 51 buildings drawn, all 0-byte |
| `repF` | **untracked** link and untracked link-to-directory (a repo you are merely pointed at) | — | **0** |
| `repG` | symlinked **parent dir** for the three fixed-path readers: `.github -> $V/outsideG` (holds `CODEOWNERS`), `.zion/rules.json` symlink, `package.json` symlink | `outside-team-6666` in `strings.bin`; `leaked-package-7777` in `f/1.src` | **0** |
| `repH` | the **nested** forms of the same three: real `.github/` dir with `CODEOWNERS -> outside` (link at the **last** component), `.zion -> $V/outsideG` (link at the **first** component), `nested/manifest.json -> outside` | `outside-team-6666` in `3.src` + `strings.bin`; `leaked-package-7777` in `2.src` | **0** |

**Non-vacuity is proved, not asserted:** the same seven fixtures built with
`git archive HEAD` produce **55 leaked `.src` payloads**. The probes bite.

### 2.2 Every output shape, grepped

`TOTAL_HITS=0` across all of: `out-rep{A,B,C,D,E,F,G,H}`, `sf-rep{A,B,C,D,E}.html/`,
`enc-rep{A,B,C,D,E}/`, `noise-rep{A..F}/` (`--include-noise`), `cmp-rep{A,B,D,E}/` (`--compare
HEAD`), `ns-repB/`, `nsn-repB/` (`--include-noise --no-source`), `stats-rep*.txt`,
`report-rep*.md`, `report-rep*.json`, and this repository's own `city-old` / `city-new`.

### 2.3 The pathological shapes behave

- **A symlink pointing back into the repo** (`t_self -> .`): drawn as an ordinary 0-byte
  non-source building. No recursion, no cycle, no crash, exit 0.
- **A link whose target is itself a link** (`t_chain.py -> $V/outside/hop.py -> $V/outside/final.py`):
  `_link_in_path` returns at the first component and never asks about anything beneath, so the
  chain length is not even resolved. Drawn, 0 bytes.
- **A dangling link**: drawn, 0 bytes, `is_binary`, `is_symlink`; no `lstat` trick is needed any
  more because no filesystem question is asked. Exit 0.
- **A symlinked directory with 50 tracked files behind it**: 51 buildings, 51 flagged payloads, all
  0 bytes, all non-source. Not one byte published.
- **No NaN/Infinity** appears in any of the 12 fixture cities' `city.json` at `size = 0`:
  `metrics.py:668` `log2(max(2, 0))` = 1.6 → height 13.6 (constant); `footprint_for` at
  `metrics.py:213-216` uses `max(0, size)` and the pre-existing `physical_lines > 0` guard.

### 2.4 A residual I did not find a way to exploit, but is worth recording

There is a **time-of-check/time-of-use window**: `_classify` decides at walk time, and
`emit._floor_payload` opens `record.abspath` much later for records that were *not* links at walk
time. A symlink swapped into `alpha/main.py` between the walk and the emit would be followed.
Closing it needs an `openat`/`O_NOFOLLOW` discipline, which is out of scope for this item and
would change the emitter's I/O shape. Recorded as issue **I4**, not as a failure.

**Conclusion on I2: genuinely resolved.** I found no case in which bytes obtained by traversing a
symlink reach an emitted `.src`.

---

## 3. I2–I5, re-tested individually

### I2 — per-final-component check → **RESOLVED**

`os.path.islink(abspath)` is gone from `_classify`. `_link_in_path` (`walk.py:165-190`) asks the
question of every component, and `crosses_symlink` (`walk.py:193-201`) is the same helper exported
for the fixed-path readers. §2.1 is the independent reproduction; attempt 2's `HITS=[]` claim holds
but I re-derived it rather than repeated it.

**Mutation proof that the coverage bites.** I reverted `_link_in_path` to the attempt-1 shape (only
the final component asked) in a copy of the tree:

```
FAIL: test_a_path_behind_a_linked_directory_is_never_read_either
FAIL: test_the_rule_is_asked_of_every_component_not_just_the_file
FAIL: test_the_text_behind_a_linked_directory_is_in_no_emitted_payload
FAILED (failures=3)   Ran 19 tests
```

### I3 — `lstat` size leaked the target's byte length → **RESOLVED, and it was worse than recorded**

`_classify` now reports `size = 0` (`walk.py:216`) and asks the filesystem nothing at all
(`walk.py:209-217`). I grepped for the disclosure everywhere, not just `.src`:

| Channel | Old | New |
|---|---|---|
| `f/<id>.json` `bytes` | 81 / 78 / 80 / 76 / 1 for `repA`'s five links | **0** for all 63 flagged payloads across 8 cities |
| `city.json` `manifest.stats.bytes` | included the links | excluded (`stats.bytes` is absent/unchanged) |
| the plaintext "heaviest file" note | `zion report`: `73% of this repository's bytes (1,344 of 1,843)` — **1,344 is the outside directory's size** | `45% of this repository's bytes (37 of 82)` |
| monument height `metrics.py:668` | `12 + log2(81)·1.6` | `12 + log2(max(2,0))·1.6` = constant 13.6 |
| `report --format md`, `--format json`, `stats`, stdout | — | `TOTAL_HITS=0` on all |

`README.md:1216-1230`'s "Nothing behind a link is ever opened, measured or published" is now
accurate as written; last round I had to call it slightly overstated, and that objection is gone.

### I4 — `"symlink": true` emitted and read by nothing → **RESOLVED**

`grep -rn symlink viewer/` now returns 4 hits, all in `viewer/js/detail.js` (`:276` comment, `:279`
the read, `:280` the heading, `:282` the prose). Rendered in chromium against a real symlink city:

```
h2 headings : ['Behind a symlink', 'Changes together with', 'What this report cannot tell you']
DOM outline : H2 :: "Behind a symlink"
              hint :: "Nothing was read for this path: it is a symlink, or it sits inside one. …"
console errors: []
page errors:  []
```

It uses the module's own `el()` helper and the existing `.hint` class, so no new CSS and no new
convention. No schema, index column or flag-bit change. Nits in §7 (**I1**).

### I5 — three behaviour changes shipped untested → **RESOLVED, proved by mutation, not by reading
the test names**

I wrote three targeted mutations and checked which tests each one kills:

| Mutation | Tests that fail |
|---|---|
| **M1** only the final component is asked (the attempt-1 bug) | `…path_behind_a_linked_directory_is_never_read_either`, `…rule_is_asked_of_every_component…`, `…text_behind_a_linked_directory_is_in_no_emitted_payload` |
| **M2** a link is sized 0 but the extension ladder decides `is_binary` | 7 failures, incl. `test_a_link_is_outside_the_code_population` ✅ and `test_a_dangling_link_is_still_drawn` ✅ |
| **M3** the disk walk stops skipping links (`--include-noise` agrees) | `test_the_raw_disk_walk_still_drops_links_where_git_draws_them` ✅ (exactly 1) |
| **M4** a link is sized with `lstat` and kept `is_binary` (attempt-1 shape, no zeroing) | 5 failures, incl. `test_a_dangling_link_is_still_drawn` |

All three I5 behaviours — dangling link now a building, a link outside the code population, and the
`--include-noise` asymmetry — are killed by a specific named test. Genuinely covered.

---

## 4. Discipline — 13 files touched across two attempts

| File | Required by the ACs? | Verdict |
|---|---|---|
| `analyzer/walk.py` (+102/-…) | **Yes** (AC1) | The fix: docstring rule, `_link_in_path`, `crosses_symlink`, `_classify`, `FileEntry.is_symlink`, one shared `link_cache` (`walk.py:332,336`). |
| `analyzer/metrics.py` (+39) | **Yes** (AC3's note; the fact must reach emit) | Field `is_symlink` (`:465`, defaulted, appended at the end of the "own facts" block), copy at `:702`, `_note_symlinks` at `:810`. |
| `analyzer/emit.py` (+40/-…) | **Yes** (AC1's empty payload; AC3's identification) | `_readme_purpose` guard (`:1352`) + `"symlink": true` (`:2638`), added **only** for symlink records — §5 proves no other payload's shape moves. |
| `tests/test_walk.py` (+330) | **Yes** (AC2, AC3, I5) | The class the ACs name, 5 → 12 tests. |
| `analyzer/report.py` (+16) | **Yes, given the AC3 compromise** | `report["symlinks"]` + `## Symlinks`. This is the channel that publishes the names; not creep. |
| `analyzer/architecture.py` (+19/-…) | Beyond AC1, **genuine** | `load_rules` (`:431`) and `_read` (`:902`). Proven necessary by `repG`/`repH` in §2.1: a symlinked `rules.json` otherwise sets this repo's thresholds. |
| `analyzer/deps.py` (+10/-…) | Beyond AC1, **genuine** | `_manifests` (`:340`). Proven: a symlinked `package.json` put `leaked-package-7777` into `f/1.src`. |
| `analyzer/owners.py` (+8/-…) | Beyond AC1, **genuine** | `load_codeowners` (`:301`). Proven: a symlinked `CODEOWNERS` put `outside-team-6666` into `strings.bin`. `.github/CODEOWNERS` is one deep, so the final-component test was the wrong question. |
| `analyzer/history.py` (+5/-…) | **Not required — see issue I3** | The `link_cache` threading (`:566-568`) is inert; the comment at `:533` it sits beside is wrong. Harmless, 4 lines. |
| `README.md` (+15), `CLAUDE.md` (+7) | Documentation of a behaviour change | Accurate; see the I3 note above. |
| `viewer/js/detail.js` (+12) | **Yes** (I4) | The consumer, using existing helpers. |
| `.improve/STATE.md` (+1/-1) | **Not the implementer's** | Coordinator's `IN-PROGRESS` loop bookkeeping. |

**Cleanliness, grepped over `git diff -U0`:** no new `TODO`/`FIXME`/`XXX`/`HACK`; no `print(`,
`console.log`, `pdb`, `breakpoint`, `debugger`; no reflow-only hunks; no reformatting of a file not
behaviourally changed.

- `vendor/`, `out/`, `.improve/artifacts/`: **untouched by the change.** `git diff --stat HEAD --
  vendor out .improve/artifacts` is empty. (My own build wrote only to `.improve/artifacts/`,
  the sanctioned gitignored location.)
- **Secrets:** none. The only secret-shaped strings are the test's own sentinels
  (`AKIA-ZION-LINKED-TARGET`, `AKIA-ZION-LINKED-DIRECTORY`, `AWS_SECRET_ACCESS_KEY=also-not-the-…`)
  and a test passphrase `"correct horse battery staple"`, all inside `tests/test_walk.py`, all
  confined to temp dirs.
- **New imports:** `json`, `shutil` (stdlib) and intra-project only — `from .walk import
  crosses_symlink` in `architecture`/`emit`/`owners`, `from analyzer.health/_is_code`,
  `from analyzer.report` in tests. No third-party dependency.

---

## 5. Hard rules

| Rule | Result |
|---|---|
| **Stdlib only** | **PASS** — see above. |
| **Python 3.9 keeps working** | **PASS** — the local interpreter **is 3.9.6** and the whole 470-test run executes on it. No `match`, no runtime `X \| Y`, no `tomllib`. |
| **`from __future__ import annotations`** | **PASS (n/a)** — no new module; `walk.py:44`, `metrics.py` keep theirs. |
| **Height is logical source lines, never bytes-on-disk** | **PASS, now unambiguous.** `git diff -U0 -- analyzer` shows **no height formula line changed**. At `size = 0` the monument branch (`metrics.py:668`) yields a constant 13.6 and `footprint_for` a constant plan, so no record's geometry is derived from a byte count obtained through a link. `MAX_MONUMENT`/log2 clamped; no NaN in 12 cities. |
| **`city.json` plaintext-safe under `--encrypt`** | **PASS.** For all five `--encrypt` fixture cities `TOTAL_HITS=0` over every file including `city.json`; `'t_direct.py'` and `'module.py'` appear literally in **no** `city.json`; the note in plaintext carries a count and a reason only; `LockedNoteTests` is in the green run. |
| **Analyzer never writes into the analyzed repo** | **PASS** — unchanged. Every output went to `-o` outside the target or to `.improve/artifacts/`. All my scratch repos: `git status --porcelain` clean after each build. |
| **`INDEX_COLUMNS` / `FLAG_*` / `SIGNALS` append-only, bit 31 reserved** | **PASS** — none of the three tables is touched by the diff. `FileMetrics.is_symlink` is a dataclass field with a default; both construction sites use keywords; nothing calls `dataclasses.asdict`. |
| **Every legend entry has exactly one of `LEGEND_KEYS`/`LEGEND_SPEC_NO_LAYER`** | **PASS** — no legend row added or removed. |
| **Self-test counts derived, never hardcoded** | **PASS** — `zion.py selftest --check` exit 0; the new `flags.notes` line contains no `_blind_reasons` anchor word, so it cannot steal a legend row's reason (verified by reading `emit.py:1432-1460`'s anchor list against the note text). |
| **No public CLI / flag / output-format breakage without a documented migration** | **PASS, additive.** `f/<id>.json` gains one key, for symlink records only; `report` gains one key and one heading, only when a link exists; no flag or column changed. |

**Cross-talk re-check:** the new note is inserted at `metrics.py:760`, immediately after
`compute_flags(git)` and **before** `assign_code_archetypes`, so it is the first note in the list
rather than the middle. `flags.notes` is anchor-matched into `manifest.orientation.blind` by
whole-word matching (`emit.py:1432-1460`); the note's text contains no anchor, and it is counted
(not ranked) — no legend row's reason changes. `selftest --check`'s 8 documentation claims are all
`ok`.

---

## 6. Commands run — every one re-run by me

```
python3 -m unittest discover -s tests -p 'test_walk.py' -v     Ran 19 tests in 3.764s   OK
                                                              (7 WalkerTests + 12 SymlinkSourceTests)
python3 -m unittest discover -s tests -p 'test_*.py' -q      Ran 470 tests in 123.356s  OK
python3 zion.py selftest --check                              exit 0; 157 distinct / 200 call sites;
                                                              153/153 plain, 161/161 encrypted; 8 documentation claims ok
python3 zion.py build . -o .improve/artifacts/verify-imp001   exit 0; 122 buildings, 21 districts,
                                                              5.1 MB source, 8.6 MB city, 4.93s
node tools/verify_city.mjs --city .improve/artifacts/verify-imp001 \
        --out .improve/artifacts/shots-imp001                 15 states, 0 red, 153/153 self-test,
                                                              0 console errors, 0 page errors
```

**The test count is real: 470 = baseline 458 + 12, and nothing pre-existing broke.** The run is
`OK`, not a delta, so all 458 baseline tests passed; the `ResourceWarning: unclosed file` lines
are the pre-existing ~67 documented at REPO_PROFILE §8.1. Attempt 1 claimed 463 (458 + 5) and
attempt 2 claims 470 — 470 is correct, and the growth is exactly the 7 tests attempt 2 added.

The viewer harness is green and it is the only thing that reaches the 23 viewer modules; the
Python suite cannot.

---

## 7. Regression check on a symlink-free repository

This repository tracks **0** symlinks (`git ls-files -s | awk '$1==120000'` → 0). Scratch worktree,
not the working tree: `git archive HEAD | tar -x -C $V/clean-zion`, then `git init` + one commit
(120 files) so the **git** walk path is exercised, not the disk-walk fallback. Both analyzers were
pointed at **the same repo path**:

```
A: python3 $V/zion-old/zion.py build $V/clean-zion -o $V/city-old     # git archive HEAD
B: python3 zion.py             build $V/clean-zion -o $V/city-new     # working tree

FILE SETS IDENTICAL
DIFFERS: ./census.json   ./city.json   ./js/detail.js   ./summary.json
identical=297  differ=4
```

- `city.json` **equal** after dropping `meta.generated` and `stages` (recursive key-by-key
  comparison found no other difference). Same for `summary.json` and `census.json` after dropping
  the wall-clock `generated` field.
- `js/detail.js` differs because the city vendors the analyzed repo's own viewer — that file *is*
  the I4 consumer, so its difference is the change itself, and it is the only source asset that
  moves.
- Every `f/*.src`, `f/*.json`, `d/*.json`, `index.json`, `strings.bin`, `ext.bin`, `imports.json`,
  `bridges.json`, `index.html`, `detail.html`, every other `js/`, `css/` and `vendor/` asset is
  **byte-identical**.

**No behavioural regression on a normal repository.** Attempt 2's §7.2 claim holds; unlike the
prior round I am reporting that `summary.json` and `census.json` also differ (in `generated`
only), which their report did not mention.

---

## 8. Issues (all non-blocking; none is a criterion failure)

**I1 — AC3's text is defective and the backlog must be amended (process; carried forward from the
prior round and still open).** `.improve/FEATURES.md` still reads `**Status:** TODO`, and AC3 still
demands a note that "names the skipped symlink" — a demand that contradicts `CLAUDE.md:359-362`,
`architecture.py:122-128` and `LockedNoteTests`. Re-checked this round: all three are unchanged,
so the reasoning for accepting the deviation still holds. Amend AC3's wording and flip the status.
The implementer correctly declined to edit the backlog itself.

**I2 — the `--include-noise` asymmetry is real and pinned, not fixed.** The git walk draws links,
the disk walk drops them (`walk.py:278`), so `--include-noise` on a repo with links yields a
different building set from the default. I verified it leaks nothing in either mode. Making them
agree is a behaviour change to the ruins population and outside this item; it is pinned as the
current answer by `tests/test_walk.py:357`, which M3 kills.

**I3 — `analyzer/history.py:566-568` is inert, and the comment it sits beside is wrong.** `_extract`
(`history.py:522-546`) skips every non-regular tar member at `:533` with the comment
`# no links, devices or fifos from an archive`. That comment is false for `git archive` — I proved
it: `git archive --format=tar HEAD` emits all five of `repA`'s links as `SYMLINK` members. So the
scratch tree never contains a link, `_link_in_path` can never return `True` there, and the
`link_cache` this change threads into that call site does nothing. Consequence: on the `--compare`
path a tracked symlink is **silently dropped** — `analyze_revision(repA, "HEAD")` returns 3 files
and an empty `symlinks` note, against 8 files in the plain build. That is pre-existing and safe (it
under-discloses), but it means the change's own documentation ("A symlink is enumerated and drawn
but never read", `walk.py:20-31`; `CLAUDE.md:107`) is **not true of the revision path**, and this
change edited the very next function without noticing. Actionable: correct the `:533` comment and
either extract link members or state in the docstring that the revision path drops them.

**I4 — a TOCTOU residual of the same class, out of scope but should be filed.** `_classify`
decides at walk time; `emit._floor_payload` opens `record.abspath` at emit time for records that
were *not* links when they were classified. A symlink swapped in between would be followed.
Closing it needs `O_NOFOLLOW`/`openat`, which would change the emitter's I/O shape. I could not
construct it without concurrent write access to the analyzed repo. File as its own item.

**I5 — viewer prose nit (I4's consumer).** `detail.js:283-285` says "The empty floors and empty
source **above** are that decision". In `detail.html` there is no source pane at all, and the
symlink block is inserted *before* the (empty) floors block, so nothing is above it. Separately,
`viewer/js/interior.js:186` fetches the very same `f/<id>.json` and could show the same notice, so
entering a symlink building's interior currently yields an empty room with no explanation. Both are
cosmetic; AC1 does not ask for either. Cheap fix: reword, and add the same two lines to
`interior.js`.

**Checked and cleared, not issues:** the `f/<id>.json` key is added for symlink records only, so no
other payload's shape moves (§7); `report["symlinks"]` keeps its name although the population is
now "paths that *cross* a link" — renaming a key added by the same uncommitted change would be
churn, and the section's prose is accurate; `FileMetrics` field placement is inert (keywords at
both construction sites, no `asdict`); `metrics.py:213-216`'s `max(0, size)` and
`physical_lines > 0` guard are pre-existing, which is why `size = 0` is safe.

---

## 9. Verdict

**PASS.** The blocking defect of the prior round is closed by construction rather than by case
analysis: one helper asks the question of every path component, and no reader in `analyzer/` opens
a classified path without inheriting or re-asking it. I built eight independent fixtures — including
a symlinked directory two levels up, a link in the middle of a path, a link whose target is a link,
a link pointing back into the repo, a dangling link, a link to a directory of 50 files, untracked
links, and the nested first/last-component forms for all three fixed-path readers — and **no byte
obtained by traversing a symlink reached any emitted file in any of seven output shapes**. The same
fixtures leak 55 `.src` payloads under the pre-change code, so the probes are not vacuous.
470 = 458 + 12 tests, all green; the viewer harness is green; a symlink-free repository produces a
byte-identical city.

AC3 is **not satisfied as written** and `.improve/FEATURES.md` needs amending (issue I1). Four
non-blocking issues are recorded, the most substantive being I3: the revision path silently drops
symlinks, and the change walked past a comment that says `git archive` never emits one.

**Artifacts written by this review,** all outside the repository except this report and the
sanctioned city: `$V/rep{A,B,C,D,E,F,G,H}` · `$V/out-*` · `$V/sf-*.html` · `$V/enc-*` ·
`$V/noise-*` · `$V/cmp-*` · `$V/ns-*` · `$V/old-*` · `$V/stats-*.txt` · `$V/report-*.{md,json}` ·
`$V/clean-zion` · `$V/city-old` · `$V/city-new` · `$V/zion-old` (`git archive HEAD`) ·
`$V/probe.py` · `$V/render_check.py` · `$V/outline.py` · `$V/detail-symlink.png`, and
`.improve/artifacts/verify-imp001` + `.improve/artifacts/shots-imp001`.