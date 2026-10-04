# impl-IMP-005 — Parse git timestamps as UTC so age, heat and census are machine-independent

- **Item:** IMP-005 (`.improve/FEATURES.md` §IMP-005)
- **Status:** DONE (attempt 2 — corrective pass; the fix itself is unchanged)
- **Base:** `300676a` working tree; **no commit, no push**
- **Python:** 3.9.6 (`/usr/bin/python3`) · **git:** 2.50.1 (Apple Git-155)
- **Attempt 1 verdict:** PASS with 5 findings. Attempt 2 corrects three wrong claims and one test.

---

## 1. The item, in one paragraph

`_iso_to_ts` built a **naive** datetime on its fallback path and called `.timestamp()` on
it, which Python defines in the machine's local timezone. Every signal that is a
*difference* between commit timestamps therefore carried the build machine's timezone:
`age_days`, `heat`, the activity buckets, `recency_days`, `summary.json`'s `headTs`,
`census.json`'s `headTs`, and the `flags.age` birth-day gate that turns the new/old
construction scaffolding on. The chain is now UTC end to end: the parse attaches an
explicit offset on **every** path, the memo key is the stripped string, and the two
human-facing date renderings no longer show a machine-chosen offset. Measured on the
unfixed analyzer, the same commit analysed under `TZ=UTC` and `TZ=Pacific/Kiritimati`
differed in **72 of 593** signal leaves, including `flags.age` (`False` vs `True`). After
the fix: **0 of 593**.

**This attempt changed no parsing logic.** `analyzer/gitmeta.py`'s only edit is one
docstring word (§4 below). The other edits are a test guard and two display
normalisations.

---

## 2. Correction 1 — the essential test now proves `TZ` took effect

**The gap.** `MachineIndependenceTests._signals` set `TZ` in the child's environment and
compared the two runs, but never checked that the child *had* one. The only
`time.timezone` distinctness assertion lived in `TimestampIsUtcTests._under`, and that
class uses `Asia/Tokyo`, not `Pacific/Kiritimati`. So on a box without tzdata, or with an
environment that did not carry the variable through, the two runs would be the same run,
`assertEqual` would pass, and the one test that could have caught this defect would have
been testing `TZ`.

**The fix.** The child reports the zone it is actually in, from inside, before anything is
compared.

| Where | What |
|---|---|
| `tests/test_gitmeta.py:275-282` | `PROBE_INSTANT = 1704067200` — one fixed instant (`2024-01-01T00:00:00Z`) no zone renders near a boundary, and the `{"standardOffset": int(time.timezone), "rendered": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(PROBE_INSTANT))}` probe built beside it |
| `tests/test_gitmeta.py:396` | the probe is written as the **first line** of stdout, ahead of the signals, so it cannot pollute the compared object |
| `tests/test_gitmeta.py:433-447` | `_signals` now returns `(probe, signals)`; the signal payload is untouched |
| `tests/test_gitmeta.py:449-475` | new `_in_every_zone(repo, inject)` runs both zones, **refuses to compare** unless the two `rendered` strings differ *and* the two standard offsets differ, then returns the pair |
| `tests/test_gitmeta.py:488`, `:530` | both tests call it — the essential one **and** its no-injection twin |

Both witnesses are kept because they fail differently. `standardOffset` is the C library's
fixed offset; `rendered` is the **date-dependent** one, and it is the one that carries the
argument, because the defect itself — `.timestamp()` on a naive datetime — reads its offset
from exactly the state `time.localtime` reads it from. A zone with DST would pass the
render check while its standard offset matched another's.

The failure message names the cause and shows both children's answers, so a tzdata-less CI
box fails loudly instead of quietly agreeing with itself.

**It bites — measured, twice.** Two mutations, each reverted immediately:

```
# 1. both children under the SAME zone:  ZONES = ("UTC", "UTC")
FAIL: test_a_nanosecond_commit_analyses_identically_in_every_timezone
FAIL: test_a_repository_read_from_git_analyses_identically_in_every_timezone
AssertionError: 1 != 2 : TZ did not take: both children reported the same zone
  {'UTC': {'rendered': '2024-01-01T00:00:00+0000', 'standardOffset': 0}}, so the
  comparison below would have proved nothing about the timezone.

# 2. tzdata absent, second TZ silently ignored:  ZONES = ("UTC", "Not/AZone")
FAIL: test_a_nanosecond_commit_analyses_identically_in_every_timezone
FAIL: test_a_repository_read_from_git_analyses_identically_in_every_timezone
AssertionError: 1 != 2 : TZ did not take: both children reported the same zone
  {'UTC': {'rendered': '2024-01-01T00:00:00+0000', 'standardOffset': 0},
   'Not/AZone': {'rendered': '2024-01-01T00:00:00+0000', 'standardOffset': 0}}, ...

Ran 4 tests ... FAILED (failures=2)
```

Mutation 2 is the exact failure mode the finding described, and it is the one that mattered:
without the guard, that run would have been **2 passed**. With it, **2 failed**.

**Non-vacuity against the real defect, re-confirmed.** The new file copied into
`git worktree add --detach <scratch> 300676a` (old `analyzer/gitmeta.py`) still gives
`Ran 17 tests … FAILED (failures=4)`:

```
MachineIndependenceTests.test_a_nanosecond_commit_analyses_identically_in_every_timezone
TimestampIsUtcTests.test_a_commit_date_is_the_same_instant_in_every_timezone
TimestampIsUtcTests.test_a_nanosecond_commit_date_parses_rather_than_reading_as_undated
TimestampIsUtcTests.test_the_offset_in_the_text_is_honoured_and_a_missing_one_reads_as_utc (tz='Asia/Tokyo')
```

The essential test still fails for the reason it names. Test count is unchanged at **17**.

---

## 3. Correction 2 — the spread is 19 h, not 14 h

Attempt 1 §5a said the four-zone pre-fix spread was "14 hours". Re-measured against
`300676a`'s `analyzer/gitmeta.py`, `_iso_to_ts("2024-01-01T10:00:00.123456789+09:00")`,
oracle `calendar.timegm((2024,1,1,1,0,0,0,0,0)) + 0.123456` = `1704070800.123456`:

| `TZ` | pre-fix | error vs the true instant | post-fix |
|---|---|---|---|
| `UTC` | `1704103200.0` | **+32400 s** (+9 h) | `1704070800.123456` |
| `Asia/Tokyo` | `1704070800.0` | 0 (agreement by accident) | `1704070800.123456` |
| `Pacific/Kiritimati` | `1704052800.0` | **−18000 s** (−5 h) | `1704070800.123456` |
| `America/New_York` | `1704121200.0` | **+50400 s** (+14 h) | `1704070800.123456` |

- **max − min = 68400 s = 19.00 h.** Four distinct wrong values.
- **14 h is a different quantity and is correct where attempt 1 used it:** the
  UTC↔Kiritimati gap (`1704103200 − 1704052800` = 50400 s), and the largest single error
  from the true instant (`America/New_York`, +50400 s). Attempt 1 quoted the pair's gap
  under a heading that described all four, and did not say which it meant.

Corrected: attempt 1's §5a claim is now "**19 h** (max−min across the four zones); the
UTC↔Kiritimati gap alone is 14 h." Every *other* 14 h figure in the item is right and is
kept — `headTs` 50400 s apart in the UTC-vs-Kiritimati end-to-end run, and "shifted by up
to 14 h" as a bound on the error.

**No code comment repeated the wrong number.** Checked rather than assumed: the only `14`s
in `analyzer/` are `emit.py:2207` (`FLAG_VIOLATION = 1 << 14`) and `layout.py:66`
(`ROAD_WIDTHS`), and the `14`s in `tests/test_gitmeta.py` (`:252`, `:399`, `:412`) are all
statements that *Kiritimati is UTC+14*, which is true. Nothing in a docstring or comment
asserted the spread, so no comment needed the correction — only this report did.

---

## 4. Correction 3 — the memo docstring

`analyzer/gitmeta.py:534` said *"Memoised on the exact string"*. It is now false, and
**the rewrite is what made it false** — which is why it is worth stating rather than just
patching. At the base the two halves genuinely disagreed:

```python
# 300676a — the lookup is on the raw string, the store is on the stripped one
cached = _ISO_TS.get(iso)
if cached is not None:
    return cached
iso = iso.strip()
...
_ISO_TS[iso] = value
```

So "exact string" was **true** there, and there was a latent miss underneath it: a padded
date looked itself up under the padded key, missed, and was parsed again on every commit —
stored under the stripped key it could never find. The rewrite hoisted `iso = iso.strip()`
above the lookup (`:540`, `:541`, store `:556`), which repaired the miss and, in doing so,
invalidated the sentence. Attempt 1 updated the *other* half — "`fromisoformat` is a pure
function" had to become "the parse is a pure function", since `fromisoformat` is no longer
the path — and left this half behind. Now:

> Memoised on the *stripped* string: the parse is a pure function of its argument, so a
> repository with 200,000 commits and 40 distinct dates parses 40 times rather than
> 200,000.

Behaviour is unchanged either way (git never pads a `%aI` field), but a docstring that names
the wrong key is worse than none: it is the one line a future reader checks before changing
the memo.

---

## 5. Correction 4 — `analyzer/report.py:832`, and a correction to the finding

### What a reader sees

`## Since <label>` where `<label>` is the first of `baseline.label` → `baseline.head[:12]`
→ `baseline.generated`. `generated` is a **build stamp** written by
`history.summarize` (`history.py:260`) as `datetime.now().astimezone().isoformat(
timespec="seconds")`, so it carries the writing machine's offset. The third fallback fires
only for a `--baseline FILE` summary that has neither a label nor a head hash — narrow, but
reachable, and reproduced here.

### The finding's characterisation was wrong, and the difference matters

The finding said this makes "`zion report` output … not byte-identical across zones". It
does not. `report.py:832` **echoes a stored string and computes nothing**, so report-time
zone dependence is zero. Measured, one baseline, three report machines:

```
## Since 2026-10-04T02:04:16+00:00     TZ=UTC
## Since 2026-10-04T02:04:16+00:00     TZ=Pacific/Kiritimati
## Since 2026-10-04T02:04:16+00:00     TZ=America/New_York
```

The zone dependence is real but sits one step **earlier**, at build time: whichever machine
wrote the baseline stamped its own offset into `generated`. Three builds of the same
repository, one report machine:

```
baseline built in TZ=UTC                 ## Since 2026-10-04T02:04:16+00:00
baseline built in TZ=Pacific/Kiritimati  ## Since 2026-10-04T16:04:22+14:00
baseline built in TZ=America/New_York    ## Since 2026-10-03T22:04:30-04:00
```

Same defect, correct location. Two developers comparing reports get different labels for
what may be the same build, and the *calendar day* on the page moves with the writer's zone
(`2026-10-03T22:04:30-04:00` and `2026-10-04T16:04:22+14:00` are the same ten minutes, read
as two different days).

### Is it ambiguous? The instant is not; the label is misleading

The string carries an explicit `±HH:MM`, so the instant is unambiguous and nothing was ever
wrong. What is wrong is showing a reader **somebody else's wall clock** under a heading that
reads "Since", in a report where every other number is UTC — and the reader has no way to
know that time of day was chosen by a machine rather than meaning anything.

### The call: **normalise the label to UTC. Not localised.**

Yes — it should be normalised, for consistency with the rest of this change: `gitmeta`
parses commit dates to UTC epoch seconds precisely so two machines agree, and the only
date the viewer renders, `historyDate` (`viewer/js/main.js`), is `toISOString()`, UTC by
definition. One lone machine-chosen offset in the report's prose is the single place a
reader could conclude this project cares about local time. It does not.

**Normalised in the label, not in the artifact.** `summary.json`, `census.json` and
`city.json` keep the stamp exactly as written: they are data, their format is a published
contract, and a reader of the artifacts may legitimately want the builder's local time. Only
prose changes, and only the reader is looking at prose. This also leaves `history.py:334`'s
secondary sort key and every artifact consumer untouched.

```python
# analyzer/report.py:801
def utc_stamp(stamp: str) -> str:
    ...
    return moment.astimezone(_dt.timezone.utc).isoformat(timespec="seconds")

# analyzer/report.py:869-880  (zion report)
label = (d["baseline"].get("label") or (d["baseline"].get("head") or "")[:12]
         or utc_stamp(d["baseline"].get("generated", "")))

# zion.py:310-321  (zion build, the same label, same reason)
label = (delta["baseline"].get("label")
         or utc_stamp(delta["baseline"].get("generated", "")) or "the last build")
```

Both renderings were fixed. A grep of `viewer/js/` confirms neither `meta.generated` nor
`delta.baseline.generated` is rendered there, so these two were the complete set of
human-facing sites — the call leaves nothing ambiguous behind it.

Verified on the real CLI, one baseline stamped `+14:00`, three report machines, before and
after:

```
BEFORE  report.py as at 300676a:  "## Since 2026-10-04T16:04:22+14:00"  x3 zones, one md5
AFTER   the new report.py:        "## Since 2026-10-04T02:04:22+00:00"  x3 zones, one md5
```

Same instant, one frame. Round-trip and edge cases, checked as properties:

| input | output | |
|---|---|---|
| `2026-10-04T16:04:22+14:00` | `2026-10-04T02:04:22+00:00` | instant preserved |
| `2026-10-03T22:04:30-04:00` | `2026-10-04T02:04:30+00:00` | instant preserved, **day** corrected |
| `2024-01-01T10:00:00+05:30` | `2024-01-01T04:30:00+00:00` | half-hour offset |
| `1969-12-31T23:59:59+00:00` | `1969-12-31T23:59:59+00:00` | pre-epoch |
| `2026-10-04T02:04:16` (no offset) | unchanged | no offset stated, none invented |
| `""` | `""` | |
| `not a date` | `not a date` | unparseable returned, not mangled |

**Date localisation is still only a recommendation, and is still not implemented.** Nothing
here reads the reader's timezone. `utc_stamp` moves a stamp *into* UTC; it never moves one
*out* of it. Attempt 1's §4 argument against localising the History readout stands
untouched: it is safe only while storage stays epoch seconds, and the History readout is
the one field users compare across machines.

### Still open, and not mine to close

`history.py:334` sorts census entries on `(headTs, generated)`. The primary key is UTC
epoch seconds and safe; the **secondary** key is a machine-formatted string, so two entries
sharing a `headTs` but written in different zones tie-break differently. That is inside
`history.py`, not inside the two label renderings, and it is left as the finding left it.

---

## 6. Files changed, this attempt

| File | Lines | What |
|---|---|---|
| `tests/test_gitmeta.py` | `275-282`, `396`, `433-447`, `449-475`, `488`, `530`, class docstring | the child reports its zone; both tests refuse to compare two identical zones |
| `analyzer/gitmeta.py` | `534` | docstring: "exact string" → "*stripped* string" |
| `analyzer/report.py` | `52`, `801-837`, `869-880` | `utc_stamp`; the `## Since` label normalised to UTC |
| `zion.py` | `307-321` | the CLI's `changed since` label, same normalisation |
| `.improve/reports/impl-IMP-005.md` | whole file | this report |

Untouched: `vendor/`, `out/`, `.improve/artifacts/` (apart from the requested
`verify-imp005` output), `.improve/FEATURES.md` status. No new module, no
`INDEX_COLUMNS` column, no `FLAG_*` bit, no `SIGNALS` entry, no viewer JS. **No commit, no
push.**

---

## 7. Verification run

| Command | Result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_gitmeta.py'` | **`Ran 17 tests`** — OK (unchanged count; the guard strengthens, it does not add) |
| `python3 -m unittest discover -s tests -p 'test_*.py'` | **`Ran 555 tests in 177.989s`** — **OK** (unchanged) |
| `python3 zion.py selftest --check` | exit **0** |
| `python3 zion.py build . -o .improve/artifacts/verify-imp005` | exit **0** — 153 buildings / 22 districts, 6.0 MB source, 9.8 MB city, 5.98 s |
| new tests vs `analyzer/gitmeta.py` at `300676a` | **`failures=4`**, essential test among them |
| `ZONES = ("UTC", "UTC")` mutation | **`failures=2`** — the guard bites |
| `ZONES = ("UTC", "Not/AZone")` mutation | **`failures=2`** — the guard bites |
| four-zone spread, re-measured | **19.00 h** pre-fix, **0.00 h** post-fix |
| `zion report` in 3 zones, before vs after | one md5 each; `+14:00` → `+00:00` |

Hard rules checked: stdlib only (`datetime` is the one added import, and `report.py` already
depended on `os`/`re`); Python 3.9 safe — `datetime.timezone.utc`, **never** `datetime.UTC`,
and `fromisoformat` is called only on the exact shape `isoformat(timespec="seconds")` emits
(`±HH:MM`, never a `Z` suffix), so the disclosed `fromisoformat` residual is not extended
here; `tuple[dict, dict]` annotations sit behind `from __future__ import annotations`; no
mass reformatting (every changed line is in scope); IMP-035's `days_since` byte-identical.

Doc counts still accurate: `README.md:1263` `555 tests across 21 modules`, `README.md:1581`
`555 stdlib tests`, `CLAUDE.md:44` `555 tests in 21 modules`. The gate
`tests/test_docs.py::_suite_size` derives `(555, 21)` from the AST and passes.

---

## 8. Uncertain / left open

1. **`utc_stamp` has no test of its own, deliberately.** Adding one would move the suite
   off 555 and require touching `README.md`/`CLAUDE.md` again for a display helper. It is
   covered end to end instead: the `zion report` run above is the assertion, and
   `tests/test_cli.py::ReportBaselineTests` exercises the same line with a real `head` hash
   as the label. A future change to the fallback chain is unguarded at unit level.
2. **The `generated` fallback is narrow** — a baseline summary with neither `label` nor
   `head`. `--compare REV` always sets a label (`zion.py:69`), and a real `summary.json`
   carries `head`, so the date only appears for a hand-supplied or older summary file. I
   reproduced it by blanking both fields; I did not find a natural path that produces it,
   which means the practical exposure is smaller than the code shape suggests.
3. **`history.py:334`'s secondary sort key** is still a machine-formatted string. Untouched,
   as in §5.
4. **Whether upstream git ever emits a nine-digit `%aI`** — carried over from attempt 1 and
   still unresolved on this machine. The sibling `+HHMM` shape keeps the old fallback live
   regardless.
5. **`--encrypt` was not exercised.** No field added or retyped in the artifact by this
   attempt; `utc_stamp` is a render-time function and never sees the manifest.
6. **153 buildings / 22 districts, not 151/21.** The harness's untracked `.kilo/`
   directory is enumerated by the walk. Environmental, and the same figure the verifier
   reported.