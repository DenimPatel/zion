# verify-IMP-005 — Parse git timestamps as UTC so age, heat and census are machine-independent

- **Item:** IMP-005 · spec `300676a:.improve/FEATURES.md` §IMP-005
- **Diff base:** `300676a` · working tree, 4 modified files, **no commit**
- **Reviewer:** independent (did not write the change)
- **Machine:** macOS, Python **3.9.6** (`/usr/bin/python3`), git 2.50.1, node v24.21.0
- **Verdict:** **PASS** — 5 minor issues, none blocking

---

## 1. Criteria audit (against the spec, one by one)

| # | Acceptance criterion | Result | Evidence |
|---|---|---|---|
| 1 | `_iso_to_ts` truncates fractional seconds and parses with an **explicit UTC offset**, so no naive datetime ever reaches `.timestamp()` | **PASS** | truncation `analyzer/gitmeta.py:514`; aware construction `:516-525`; `.timestamp()` `:526`; guarded fallback attaches `_UTC` `:555`. **Proved**, not read: a `datetime` shim counting naive calls returned **0 naive `.timestamp()` calls over 15 probe shapes**, including the fallback path. |
| 2 | A new `tests/test_gitmeta.py::IsoTimestampIsUtcTests` runs **two subprocesses** with `TZ=UTC` and `TZ=Asia/Tokyo` and asserts `_iso_to_ts("2024-01-01T10:00:00.123456789+09:00")` returns the identical float in both | **PASS**, with a naming deviation | the class is `TimestampIsUtcTests` (`tests/test_gitmeta.py:145`), not `IsoTimestampIsUtcTests`. Subprocess `:185`; zones `:171`; distinct-`time.timezone` guard `:180` + `:196-200`. Identical float asserted `:205`; true instant asserted `:206`. |
| 3 | The same test asserts a nanosecond ISO string **parses rather than returning 0.0** | **PASS** | `tests/test_gitmeta.py:210-220`: `assertNotEqual(parsed, 0.0)` and `assertAlmostEqual(parsed, UTC_INSTANT, places=6)` |
| — | **Verification method** `python3 -m unittest discover -s tests -p 'test_*.py'` | **PASS** | `Ran 555 tests in 150.680s` — **OK** (baseline 547, +8) |

Hop line numbers in the report are accurate against the tree: `_offset_zone` `gitmeta.py:485-497`,
`_iso_to_epoch` `:500-528` (fraction truncation at `:511-514`), `_iso_to_ts` `:531-557`,
new constants `:74` (`_UTC`) and `:84-89` (`_ISO_RE`).

Spec-named areas that correctly did **not** change: `analyzer/history.py:259-262` (`headTs` stored as
epoch seconds) and `analyzer/gitmeta.py:406-412`/`:439-448` (consumers) — every consumer is
epoch-difference arithmetic, confirmed per site in §3.

---

## 2. TZ proof — mine, before and after

Fixture: the test's own — two commits printed `2024-03-04T02:00:00Z` and `2024-03-04T22:00:00Z`
(twenty hours apart, **one printed UTC day**), nanosecond `%aI` injected by the test's `_SIGNAL_DRIVER`.
Whole time-derived signal set extracted and compared leaf by leaf.

### 2a. End-to-end, `TZ=UTC` vs `TZ=Pacific/Kiritimati` (UTC+14)

| analyzer | differing leaves | detail |
|---|---|---|
| **current** (post-fix) | **0 of 593** | byte-identical serialisation |
| **pre-fix** (`git worktree --detach` at `300676a`) | **72** (71 shared-value mismatches + 1 note present only under UTC) | see below |

Pre-fix differences, sampled from my own run:

```
/analysis/flags/age                       False        != True
/analysis/files/*/1  (age_days)           0.0          != 0.8333333333333334      x11
/analysis/files/*/4  (era)                'mid'        != 'new'/'old'             x9
/analysis/files/*/5  (is_new)             False        != True                     x13
/analysis/flags/notes/*                                                 x10 + 1 only-UTC
/index/firstTs                            1709517600.0 != 1709467200.0
/index/lastTs                             1709589600.0 != 1709539200.0
/summary/headTs                           1709589600.0 != 1709539200.0
/census/0/headTs                          1709589600.0 != 1709539200.0
/index/authorLastTs/Ada Lovelace          1709589600.0 != 1709539200.0
/gitFiles/*/firstTs, /gitFiles/*/lastTs                                13 + 13
```

Every timestamp difference is exactly **50400 s = 14 h**. `flags.age` flipping is the visible
consequence: the whole new/old construction scaffolding appears in one zone and not the other.

**Two notes on the report's numbers.** Its "46 differing values" is a *grouped* count — its own
listing prints `x12`, `x7`, `(24 files)` — while a leaf-level count is **72**. Its "14-hour spread"
across four zones is the UTC↔Kiritimati gap; max−min across all four is **19 h**. Both claims point
the right way; the numbers should name their unit of counting (issue 2).

### 2b. Pre-fix **without** injection: 0 differences

On this machine (3.9, whole-second `%aI` with `+HH:MM`) `fromisoformat` succeeds, so the naive
`strptime` branch is never reached and the pre-fix analyzer is *already* correct for whole-second
dates. That confirms the implementer's §10.1: the defect needs a nanosecond fraction or a `+HHMM`
offset, i.e. it is a 3.9/3.10-only live path.

### 2c. Unit level, `_iso_to_ts("2024-01-01T10:00:00.123456789+09:00")`

| `TZ` | pre-fix | post-fix |
|---|---|---|
| `UTC` | `1704103200.0` | `1704070800.123456` |
| `Asia/Tokyo` | `1704070800.0` | `1704070800.123456` |
| `Pacific/Kiritimati` | `1704052800.0` | `1704070800.123456` |
| `America/New_York` | `1704121200.0` | `1704070800.123456` |

True instant (`calendar.timegm((2024,1,1,1,0,0,0,0,0)) + 0.123456`) = `1704070800.123456`.
Pre-fix: **wrong in all four**, four distinct values, 19 h spread (the Tokyo value agrees only by
accident). Report's table reproduced exactly.

### 2d. This repository, built twice

`TZ=UTC` vs `TZ=Pacific/Kiritimati`, `python3 zion.py build .`:

`diff -rq` → only `summary.json`, `census.json`, `city.json` differ, and only in `generated`
(`2026-10-04T01:52:29+00:00` vs `…T15:52:48+14:00`) and per-stage wall-clock in `stages`.
`headTs 1791076371.0 == 1791076371.0`, `historyDays 15.4 == 15.4`, flags identical, census identical
modulo `generated`. Every `f/<id>.json`, `strings.bin`, `js/`, `css/` byte-identical.

Pre-fix and post-fix analyzers on this repo give the **same** `headTs`/`historyDays`/`flags.age`
— so no documented figure in `README.md`/`CLAUDE.md` moved (§7).

---

## 3. Missed hops — every datetime/time site in `analyzer/` and `zion.py`

Exhaustive grep for `datetime(`, `strptime`, `utcfromtimestamp`, `fromtimestamp`, `mktime`,
`localtime`, `time.time()`, `now(`, `utcnow`, `astimezone`, `timezone`, `tzinfo`, `.timestamp()`.

| site | zone implicitness | verdict |
|---|---|---|
| `analyzer/gitmeta.py:485-497` `_offset_zone` | none — explicit `timezone(±delta)`, missing offset → `_UTC` | **correct** |
| `analyzer/gitmeta.py:500-528` `_iso_to_epoch` | none — `tzinfo=` on the constructor `:524` | **correct** |
| `analyzer/gitmeta.py:531-557` `_iso_to_ts` | none — fallback attaches `_UTC` when naive `:555` | **correct** |
| `analyzer/gitmeta.py:560-564` `days_since` | `time.time()` is **UTC epoch seconds**, so TZ-independent either way | **correct**, and **untouched** (IMP-035) |
| `analyzer/gitmeta.py:469-479` `_finalize_activity` | none — `now = index.last_ts`, differences | **correct** |
| `analyzer/metrics.py:609` `flags.age` | none — `int(f.first_ts // 86400)`, UTC day, guarded by `if f.first_ts` | **correct** (this is the gate that flipped) |
| `analyzer/metrics.py:646`, `:764` | none — `now = git.last_ts`; `days_since` guarded | **correct** |
| `analyzer/metrics.py:863-892` | none — `max(0.0, …)` over `git.last_ts`/`first_ts` | **correct** |
| `analyzer/owners.py:216`, `:345` | none — `head - last`; guarded `if not head` / `bool(last)` | **correct** |
| `analyzer/health.py:276-290`, `:371`, `:463` | none — differences, `if owner_last` / `max(0.0, …)` | **correct** |
| `analyzer/history.py:260` `"generated"` | **offset-aware** — `datetime.now().astimezone().isoformat()` carries `±HH:MM` | **correct**; build stamp, not a signal |
| `analyzer/emit.py:2129-2132` `_now_iso` | **offset-aware**, same | **correct** |
| `analyzer/emit.py:3020`, `:3028` | none — a *duration* | **correct** |
| `zion.py:270`, `:273`, `:299` | none — durations | **correct** |
| `analyzer/history.py:334` `entries.sort(key=(headTs, generated))` | primary key TZ-safe; the **secondary** key is a machine-formatted string | ⚠ see issue 5 |

**`analyzer/report.py` — dates for a human.** There is **no** `strftime`, no `datetime` import and no
epoch→string rendering anywhere in `report.py`. The one human date is
**`analyzer/report.py:832`**: `label = d["baseline"].get("label") or (d["baseline"].get("head") or "")[:12] or d["baseline"].get("generated", "")` — it falls back to the census entry's `generated`, a build stamp with an explicit offset. The instant is unambiguous, but the **rendered text differs by machine** (`+00:00` vs `+14:00`), so `zion report` output is not byte-identical across zones. `zion.py:309` does the same for the CLI. Out of IMP-005's scope (build stamp, not a git timestamp), but "machine-independent" must not be extended to the report prose.

**Viewer.** `viewer/js/main.js:3839-3840` `historyDate` → `new Date(...).toISOString().slice(0,10)`,
UTC by definition — claim confirmed. `viewer/js/inspector.js:1058-1065` subtracts two `headTs` and
renders **days**, a number. Every `toLocaleString()` in `viewer/js/` (24 sites) formats a **number**
(counts, bytes, lines) — no `toLocaleDateString` / `Intl.DateTimeFormat` / `getFullYear` anywhere.
`viewer/js/notes.js:152`, `:196` use `new Date().toISOString()` (UTC, `Z`). `viewer/js/city.js:3186`
`_addCensusColonnade` renders `totals`, never a date.

**No missed hop found.**

---

## 4. The fraction truncation

`gitmeta.py:514` truncates (never rounds) to 6 digits. Verified against an independent oracle.

| input | result | check |
|---|---|---|
| `2024-01-01T10:00:00.123456789+09:00` | `1704070800.123456` | ✓ true instant |
| `…1234567890123+09:00` (13 digits) | `1704070800.123456` | ✓ >9 digits fine |
| `…123456789012345678Z` (27 digits) | `1704103200.123456` | ✓ |
| `2024-01-01T10:00:00,123456+00:00` | `1704103200.123456` | ✓ comma separator |
| `2024-01-01T10:00:00.1+00:00` | `1704103200.1` | ✓ `ljust` pad correct |
| `2024-01-01T10:00:00+0900` | `1704070800.0` | ✓ **improvement** — 3.9's `fromisoformat` rejects `+HHMM`, which used to reach the naive branch |

**Negative (pre-1970) epochs — correct.** Aware `datetime.timestamp()` is
`(self - _EPOCH).total_seconds()`, a pure timedelta with no C-library local-time call, so there is no
pre-epoch discontinuity and no zone leak:

| input | result | oracle |
|---|---|---|
| `1969-12-31T23:59:59.999999999Z` | `-1e-06` | `timegm(1969-12-31 23:59:59) = -1`, + 0.999999 ✓ |
| `1900-01-01T00:00:00.5Z` | `-2208988799.5` | `timegm = -2208988800`, + 0.5 ✓ |
| `1960-06-15T12:00:00.123456789+05:30` | `-301253399.876544` | ✓ |

Truncation toward zero on a negative instant shifts the value by **less than one microsecond**
toward the epoch — the documented trade for version-independence, and monotone either way.

**Nanosecond git date parses correctly.** A nanosecond ISO string takes the regex fast path, never
`fromisoformat`, so 3.9 and 3.12 take the identical branch — the version-dependence that *caused*
the defect is removed from the hot path. Residual, correctly disclosed in report §10.2: the guarded
fallback at `:551` still calls `fromisoformat`, so a **non-git** shape 3.9 rejects and 3.11 accepts
(`20240101T100000`) is still version-dependent (`0.0` here). Unreachable from `%aI`/`%cI`, which
always carry `±HH:MM` or `Z`.

---

## 5. `+99:00` now reads as undated

`gitmeta.py:497` → `timezone(timedelta(hours=99))` raises *"offset must be a timedelta strictly
between −24 h and +24 h"* → `_iso_to_epoch` returns `None` (`:527-528`) → `fromisoformat` raises the
same → **`0.0`**. Measured: `+99:00`, month 13, day 32, 30 February, basic format, trailing dot,
`"not a date"`, `""` all → `0.0`.

**Right failure mode.** `0.0` is the pre-existing, already-documented "no date" contract, and
`0.0` was already what the old code returned for an unparseable string — so a malformed offset moves
from "a wrong number" to "the same signal as no date at all". Every consumer already guards it:

- `gitmeta.py:561` `if not ts: return 0.0` (`days_since`)
- `metrics.py:609` `if f.first_ts` in the birth-day set
- `metrics.py:866` `dated = [f for f in analysis.files if f.first_ts]`
- `health.py:284` `if owner_last` · `owners.py:220` `if not head`, `:226` `bool(last)`
- `metrics.py:868`, `health.py:371`, `emit.py:2042` all `max(0.0, …)`

**No `NaN` and no negative age** are reachable — verified by reading every guard, and consistent
with the pre-fix behaviour for any unparseable date. `flags.age` would go **False** (a gate turning
off, not a wrong number) and `historyDate` would print `"N days before the newest commit"`
(`main.js:3839`, the `!meta.headTs` branch) rather than a false date. Losing a signal beats inventing
one.

---

## 6. The end-to-end test is non-vacuous

**One subprocess per zone — confirmed.** `tests/test_gitmeta.py:411-425` `_signals` runs
`subprocess.run([sys.executable, "-c", _SIGNAL_DRIVER, repo, "1"/"0"], env=env)` with `env["TZ"]`
set **before** the process starts, and it is called once per zone at `:437` and `:478`. A fresh
interpreter per measurement, so the `_ISO_TS` memo (`gitmeta.py:58`, keyed per process) cannot make
the second run read the first one's cache. An in-process `time.tzset()` test would have been
vacuous; this is not.

**Mutation test — confirmed.** I copied the new `tests/test_gitmeta.py` into
`git worktree add --detach .improve/artifacts/pre005 300676a` (old `analyzer/gitmeta.py`) and ran it:

```
Ran 17 tests in 3.424s
FAILED (failures=4)
  MachineIndependenceTests.test_a_nanosecond_commit_analyses_identically_in_every_timezone
  TimestampIsUtcTests.test_a_commit_date_is_the_same_instant_in_every_timezone
  TimestampIsUtcTests.test_a_nanosecond_commit_date_parses_rather_than_reading_as_undated
  TimestampIsUtcTests.test_the_offset_in_the_text_is_honoured_and_a_missing_one_reads_as_utc (tz='Asia/Tokyo')
```

**4 of 8 new tests fail on the pre-fix analyzer**, as claimed, including the essential one. Worktree
removed afterwards. Current tree: `Ran 17 tests` **OK**.

**One gap (issue 1).** The report claims the zones are *proven* to differ as a property of the
essential test. They are not: the `time.timezone` distinctness assertion exists only in
`TimestampIsUtcTests._under` (`:180`, `:196-200`), and `MachineIndependenceTests._signals` never
checks it — and that class is the one using `Pacific/Kiritimati`. On a box without tzdata both `TZ`
values would be silently ignored, the two runs would be identical, and the essential test would pass
vacuously. Its `assertEqual(activeDates, 1)` (`:442`) guards the *fixture*, not the zone.

---

## 7. Stale docs

`README.md:1263` (`555 tests across 21 modules`), `README.md:1581` (`555 stdlib tests`),
`CLAUDE.md:44` (`555 tests in 21 modules`). Gate: `tests/test_docs.py:319 _suite_size` derives
`(555, 21)` from the AST; `DOC_FILES = ("README.md", "CLAUDE.md")` at `test_docs.py:59`. No `547`
remains in either document.

Nothing else was invalidated, and I checked for each class:

- **Counts** — no other suite-size claim outside `DOC_FILES`.
- **Ages / "days ago" / dates** — `README.md` and `CLAUDE.md` contain **no** occurrence of
  `_iso_to_ts`, "epoch", "timestamp", `headTs`, or "days ago", and no `analyzer/gitmeta.py:NNN`
  line citation. Pre-fix and post-fix analyzers on this repo agree on `headTs`, `historyDays` and
  `flags`, so no documented age or date figure moved.
- **Timezone claims** — none exist in either document, so nothing there became false.

`docs/FEATURES.md:3`, `:6`, `:47`, `:252`, `:1817` (307/458) and `docs/VISUALIZATION_ROADMAP.md:40`
(458) were **already stale before this change** and sit outside the `test_docs` gate
(`DOC_FILES` is README+CLAUDE only). Pre-existing per REPO_PROFILE §8 — not this change's debt.

---

## 8. Discipline and hard rules

| Check | Result |
|---|---|
| Files touched | `analyzer/gitmeta.py` (+89/−15), `tests/test_gitmeta.py` (+362/−10), `README.md`, `CLAUDE.md`. **All four required; no creep.** `docs/`, `vendor/`, `out/`, `viewer/`, `zion.py`, `emit.py`, `metrics.py`, `history.py`, `report.py` untouched. |
| Required vs creep | required. `+89/−15` in `gitmeta.py` is all inside the new constants block (`:60-88`) and the three rewritten functions. |
| Debug leftovers | none — no `TODO`, `FIXME`, `XXX`, `print(`, `breakpoint`, `pdb`, `console.log` in `analyzer/gitmeta.py`. |
| Writes into `vendor/` / `out/` / `.improve/artifacts/` | none in the diff (`.improve/artifacts/` is gitignored; the report names its own `verify-imp005` output). |
| Secrets | none — diff scanned for keys/tokens/passphrases/`AKIA`/PEM. Clean. |
| Mass reformatting | none — every changed line is behaviourally in scope. |
| **IMP-035 untouched** | ✅ `days_since` (`gitmeta.py:560-564`) is **byte-identical** to base. The only diff hit mentioning `time.time` is a comment at `:72`. |
| **Python 3.9** | ✅ `from __future__ import annotations` at `gitmeta.py:16`, so `str \| None` at `:485`/`:500` is annotation-only. Uses `datetime.timezone.utc` (`:74`), **never** `datetime.UTC` (3.11+) — the comment at `:72-74` says so explicitly. The regex replaces `fromisoformat` for every git shape, so 3.11's widened `Z`/9-digit behaviour is off the hot path. No `zoneinfo`, no `match`, no `tomllib`. Ran on 3.9.6. |
| **`INDEX_COLUMNS` / `FLAG_*` / `SIGNALS`** | ✅ no diff anywhere in `analyzer/` — no field added, removed or reordered. |
| **bit 31 reserved** | ✅ `emit.py:2223 FLAG_HIDDEN_COUPLING = 1 << 30` and the `1 << 31` reservation comment at `emit.py:2227` are untouched (`emit.py` has no diff at all). |
| Stdlib only | ✅ `re` already imported at `gitmeta.py:20`; test-only additions `ast`, `calendar`, `json`, `os`, `re`, `subprocess`, `sys` are all stdlib. |
| Commit / push | none made. `.improve/FEATURES.md` IMP-005 still `Status: TODO`, consistent with "no commit". |

---

## 9. Verification runs

| Command | Result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_gitmeta.py' -q` | `Ran 17 tests` **OK** |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **`Ran 555 tests in 150.680s` OK** (baseline 547, +8) |
| `… -p 'test_walk.py'` | `Ran 19` **OK** |
| `… -p 'test_emit.py'` | `Ran 97` **OK** |
| `… -p 'test_parsers.py'` | `Ran 69` **OK** |
| `… -p 'test_docs.py'` | `Ran 26` **OK** |
| `… -p 'test_architecture.py'` | `Ran 45` **OK** |
| `… -p 'test_cli.py'` | `Ran 24` **OK** |
| `python3 zion.py selftest --check` | exit **0** — 157 distinct / 200 call sites / 153 plain / 161 encrypted, all documentation checks ok |
| `python3 zion.py build . -o .improve/artifacts/verify-imp005` | exit **0** — 152 buildings / 22 districts, 6.0 MB source, 9.7 MB city, 5.86 s |
| `node tools/verify_city.mjs --city … --out .improve/artifacts/shots-imp005` | 15 states, **0 red**, self-test **153/153** `complete=true ok=true`, **0 console errors, 0 page errors**, 0 screenshots missing |

(The report said 151 buildings / 21 districts; my build sees 152/22 because the harness created the
untracked `.kilo/` directory, which the walk enumerates. Environmental, not a code issue.)

---

## 10. Issues

All minor. **None blocking.**

1. **The essential test does not prove its zones differ.** `tests/test_gitmeta.py:411-425`
   (`MachineIndependenceTests._signals`) never checks that `TZ` took effect; the `time.timezone`
   distinctness guard lives only in `TimestampIsUtcTests._under` (`:180`, `:196-200`), and that class
   uses `Asia/Tokyo`, not `Pacific/Kiritimati`. On a box without tzdata the essential test would
   compare two identical runs and pass vacuously. Report §7 overstates this as a property of the
   essential test. Fix: print `int(time.timezone)` from `_SIGNAL_DRIVER` and `assertNotEqual` the two.
2. **Two report figures need their unit of counting.** §5a "the spread was 14 hours" across four
   zones is the UTC↔Kiritimati gap; max−min is **19 h**. §5b "46 differing values" is grouped (its own
   listing prints `x12`, `x7`, `(24 files)`); a leaf-level count is **72**. Both conclusions hold.
3. **Stale docstring.** `gitmeta.py:534` still says "Memoised on the exact string", but `:540`
   strips before the lookup, so the key is the **stripped** string. This incidentally fixes a latent
   pre-existing miss (a padded date used to store under the stripped key but look up under the padded
   one). Say "stripped string".
4. **Residual version dependence, disclosed.** `gitmeta.py:551`'s guarded fallback still calls
   `fromisoformat`, so a non-git shape 3.9 rejects and 3.11 accepts (`20240101T100000`) differs by
   version. Unreachable from git output; report §10.2 discloses it correctly.
5. **Adjacent, out of scope.** `analyzer/report.py:832` and `zion.py:309` render
   `baseline.generated` as a human label, so `zion report` **text** is not byte-identical across
   zones (`+00:00` vs `+14:00`). The instant is unambiguous and this is a build stamp, not a git
   timestamp — IMP-005 need not fix it, but the machine-independence claim should not be extended to
   the report prose. Also `history.py:334`'s secondary sort key is a machine-formatted string; two
   census entries sharing a `headTs` but built in different zones could tie-break differently.

---

## 11. Verdict

**PASS.**

Every acceptance criterion is met and independently reproduced. The central claim holds under my
own measurement: this repository's entire time-derived signal set is **0 differences of 593 leaves**
between `TZ=UTC` and `TZ=Pacific/Kiritimati`, against **72** on the pre-fix analyzer — with
`flags.age` flipping, `headTs` 14 h apart, and `age_days`, `era` and `is_new` moving on every
building. The parse is provably never naive (0 naive `.timestamp()` calls across 15 shapes),
pre-1970 epochs and 13-/27-digit fractions are correct, `+99:00` degrades safely into the existing
"undated" contract with no reachable `NaN` or negative age, the new tests are one-subprocess-per-zone
and 4 of 8 fail on the pre-fix analyzer, and the suite is **555 OK** with `selftest --check` green and
the viewer harness at 0 red / 153/153 / 0 console errors. Discipline is clean: four required files,
no creep, IMP-035 byte-identical, Python 3.9-safe, no `INDEX_COLUMNS`/`FLAG_*`/`SIGNALS` change, bit
31 still reserved. The five issues are a missing tz guard in the essential test and four reporting
or out-of-scope observations.