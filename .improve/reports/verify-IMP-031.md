# Verify IMP-031 — independent review, attempt 2 of 3

**VERDICT: PASS**

Reviewer wrote neither attempt. Diff base `0b31e82` (IMP-001, the last commit) — the uncommitted
diff's parent, not `9f6895d` as the task brief suggested. All "pre-change" artefacts come from
`git archive 0b31e82`. Scratch: `/var/folders/.../T/kilo/imp031v2/` (reproducible; index at the end).

This supersedes the earlier FAIL verdict in this file. **All three of its findings are fixed**, and
the two flagged uncertainties were investigated hard and resolved below.

---

## 0. Gates (all re-run by this reviewer)

| Command | Result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_emit.py' -q` | `Ran 93 tests … OK` |
| `python3 -m unittest discover -s tests -p 'test_walk.py' -q` | `Ran 19 tests … OK` (IMP-001 symlink tests) |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **`Ran 473 tests in 129.1s … OK`** — baseline 470 confirmed at `0b31e82`, **+3** |
| `python3 zion.py selftest --check` | **exit 0**; distinct 157, call sites 200, vault 10, enc-only 8, pushed 1, looped 3, plain **153**, encrypted 161; `README.md:1240/1241/1260` and `CLAUDE.md:63/73/74/78` all `ok` |
| same, on the pre-change tree | **byte-identical output** (157/200/10/8/1/3/153/161) — the viewer's own edits moved no derived figure |
| `python3 zion.py build . -o <scratch>/city-full` | exit 0 — 125 buildings / 21 districts, 5.2 MB source |
| `python3 zion.py build . -o <scratch>/city-nosrc --no-source` | exit 0 — 125 buildings, 0 B source |
| `ZION_PASSPHRASE=… zion.py build . --encrypt` | exit 0 — 125 records / 123 pointers / 125 `.src` / 0 dangling, `encrypted: true` |
| `ZION_PASSPHRASE=… zion.py build . --encrypt --no-source` | exit 0 — 125 records / **0 pointers / 0 `.src`**, `sourceMode: none`, `encrypted: true`, **no analysed-repo filename in any JSON** |
| `zion.py build tests/fixtures/tiny-repo --single-file --no-source` | exit 0 — "inlined 20 payload files" |
| `node tools/verify_city.mjs --city <full> --out … --port 8982` | **exit 0** — 15 states, `statesRed 0`, `selfTest 153/153 complete=true ok=true`, `selfTestRed 0`, `consoleErrors 0`, `pageErrors 0` |
| `node tools/verify_city.mjs --city <nosrc> --out … --port 8981` | **exit 0** — 15 states, `statesRed 0`, `selfTest 153/153 complete=true ok=true`, `selfTestRed 0`, `consoleErrors 0`, `pageErrors 0` |
| `node --check` on `viewer/js/main.js` (as `.mjs`) | syntax OK |
| `git status --porcelain` after every build | 5 modified files + 2 untracked reports; **no build wrote into the analysed repo** |

`python3` is 3.9.6; `node` v24.21.0 from nvm. Record counts are 125 rather than the earlier
review's 124 because this working tree now also carries the two report files.

---

## 1. Criteria audit — the spec as it stood **before** the implementer edited it

`git show 0b31e82:.improve/FEATURES.md:216` (the authoritative text; the working copy's
`**Acceptance criteria:**` line is byte-identical to it, so nothing was widened):

> 1. With `include_source=False`, every `d/<n>.json` record has `"source": ""` and no `f/<n>.src`
>    payload exists; 2. with `include_source=True` the emitted city is byte-identical to the
>    pre-change city for this repository; 3. `meta.sourceMode` is read by the decision that
>    produces `source`, no longer write-only.

### AC1 — **met.** `analyzer/emit.py:2613-2629` (`_source_pointer`), `:2627` (the read), `:3004-3013` (the write gate)

Audited both cities directly from disk, not from the report:

```
city-pre-nosrc   sourceMode=none  records=125  pointers=123  .src files=2    dangling=123
city-post-nosrc  sourceMode=none  records=125  pointers=0    .src files=0    dangling=0
                 distinct `source` values across all 125 records: {""}
city-post-full   sourceMode=full  records=125  pointers=123  .src files=125  dangling=0
```

The defect is reproduced (123 of 125 records named a payload never written) and gone. The clause
"**no `f/<n>.src` payload exists**" is satisfied literally: `ls <nosrc>/f | grep -c '\.src$'` → `0`.

### AC2 — **met**, re-verified with the emitter isolated from the copied viewer. See §2.

### AC3 — **met.** `analyzer/emit.py:2035` (write), `:2627` (the one and only read)

`grep -rn sourceMode analyzer/ viewer/ tests/ tools/ zion.py` → exactly one writer, one reader.
`_building_record` has one production call site, `analyzer/emit.py:2888-2890`, which now threads
`manifest["meta"]` through the new 5th parameter (`:2305`).

**Criteria: 3/3 met.**

---

## 2. AC2 — "byte-identical", and the 4th differing file

### 2.1 The implementer's flagged uncertainty, resolved

`analyzer/emit.py:2151` copies `viewer/` out of `REPO_ROOT` into the city, so a viewer *source* edit
legitimately changes the emitted city. Proven by hash, not asserted:

```
1a908fee…642b  <pre-change city>/js/main.js
1a908fee…642b  git show 0b31e82:viewer/js/main.js      <-- identical
616e8319…b8ee  <post-change city>/js/main.js
616e8319…b8ee  viewer/js/main.js  (working tree)       <-- identical
```

So the 4th differing file is exactly the copied viewer, and nothing else. **Acceptable consequence,
not a breach of the criterion's spirit:** AC2 is about the emitter's output for a source-included
build, and the installed viewer is a verbatim copy of a repository file, not emitter output. The same
would be true of any viewer commit.

### 2.2 The right experiment: control for the copied viewer

Because the criterion is about the *emitter*, I gave the pre-change emitter the **same** `viewer/`
the post-change emitter installs, then diffed:

```
$S/pre2 = git archive 0b31e82, with viewer/ replaced by the live working-tree viewer/
PYTHONHASHSEED=0 $S/pre2/zion.py build . -o $S/city-preemit-full
PYTHONHASHSEED=0         zion.py build . -o $S/city-post-full

diff -rq city-preemit-full/js  city-post-full/js   ->  js/ IDENTICAL
diff -rq city-preemit-full/css city-post-full/css  ->  css/ IDENTICAL
diff -rq city-preemit-full     city-post-full      ->  census.json, city.json, summary.json only
byte-compare of every non-viewer file:              identical=278  differing=3
```

312 files in each tree, identical file lists. The three differing files, walked leaf-by-leaf with a
recursive JSON walk (not a text diff):

```
census.json  /entries/0]/generated   2026-10-02T04:50:12-04:00  vs  …:04:51:57-04:00
city.json    /meta/generated         2026-10-02T04:50:12-04:00  vs  …:04:51:57-04:00
city.json    /stages/git             0.3091   vs 0.6023
city.json    /stages/layout          0.0137   vs 0.0125
city.json    /stages/walk            0.5874   vs 0.6697
summary.json /generated              2026-10-02T04:50:12-04:00  vs  …:04:51:57-04:00
```

**Six differing leaves, all a `generated` timestamp and three wall-clock stage timings. Every
`d/*.json`, `f/*.json`, `f/*.src`, `index.json`, `strings.bin`, `ext.bin`, `bridges.json`,
`imports.json` is byte-for-byte identical, and the installed viewer is now identical too.**

**The emitter's own output with source included is genuinely unchanged. AC2 verified.**

*(Minor, non-blocking: `impl-IMP-031.md:177` says "5 differing leaves, all `generated` timestamps
and `stages.git` / `stages.walk`". I count 6, including `stages.layout` — a timing value that varies
run to run. Cosmetic.)*

---

## 3. The self-test claim, verified independently — and the per-step diff

`reportSelfTest` (`viewer/js/main.js:5344`) counts `results.filter(r => r.ok)`, so **a skip counts as
a pass in `153/153`.** The totals are therefore not evidence; the per-step list is. I captured the
full `ZION_SELFTEST` results array for all four combinations (pre/post emitter+viewer ×
full/`--no-source`), by serving each city and reading the emitted JSON.

### 3.1 Totals

| City | pre-change (`0b31e82`) | post-change |
|---|---|---|
| full-source | `153/153 ok=true complete=true`, 0 red, 0 skip, 0 console err | **`153/153 ok=true complete=true`, 0 red, 0 skip, 0 console err** |
| `--no-source` | `138/141 ok=false complete=false`, 8 red, 0 skip, 1 console err (`138/146` at a later poll — the crash keeps appending) | **`153/153 ok=true complete=true`, 0 red, 7 skip, 0 console err, 0 page err** |

The implementer's `138/141, 3 red, complete=false, TypeError at main.js:7825` → `153/153, 0 red,
complete=true` claim is **confirmed exactly**, with the official harness, on a freshly built city.

### 3.2 Per-step diff — FULL-SOURCE city, pre vs post

```
steps recorded: pre=153  post=153        verdict changes: 0
same step names: True                   every verdict identical: True
skips pre: []   skips post: []   reds pre: []   reds post: []
pass -> SKIP: 0    pass -> RED: 0    SKIP -> pass: 0
```

**Not one step changed verdict. Not one skip exists on either side. The full-source city is
step-for-step the pre-change city.** The anti-laundering check is unambiguous: nothing was traded
away on a city that can evaluate every assertion.

Proof the guarded steps really ran their assertions there, rather than their vacuous arm:

```
interior-open                      ok=true  ""                                  (entered for real)
interior-room-scales-with-building ok=true  "room 8.3x12.4x3.2 m"                (real arm, not "skipped:")
loading-leaves-the-a11y-tree       ok=true  "#loading hidden once its 0.4s fade is over"
```

### 3.3 Per-step diff — `--no-source` city, pre vs post (16 changes, all classified)

```
pre : 138/146 ok=False complete=False stoppedAt=street-name-plates  consoleErr=1
post: 153/153 ok=True  complete=True  stoppedAt=None                 consoleErr=0

RED -> SKIP  (6)  all six interior steps
   interior-open          "the interior never opened: enter-interior (threw: 404 Not Found for ./f/0.src)"
   interior-floors        "no interior to read: enter-interior (threw: 404 Not Found for ./f/0.src)"
   interior-source        "no interior to read: … 404 Not Found for ./f/0.src"
   interior-texture       "no interior to read: … 404 Not Found for ./f/0.src"
   interior-floor-change  "no interior to read: … 404 Not Found for ./f/0.src"
   interior-exit          "no interior to read: … 404 Not Found for ./f/0.src"
   -> all six now: "skipped: this city carries no source, so there is no building to enter"

RED -> absent (1)  the crash marker
   selftest  "TypeError: Cannot read properties of undefined (reading 'width') at main.js:7825"
   -> the run no longer aborts; every step past the old abort point is now recorded

RED -> pass (1)  the previously-green step, now honestly GREEN
   loading-leaves-the-a11y-tree  "#loading visible"  ->  "#loading hidden once its 0.4s fade is over"

absent -> SKIP (1)
   interior-room-scales-with-building  (never recorded: the run died on that very line)
   -> "skipped: no interior was built, so the room was never sized from a building"

absent -> pass (7)  steps the crash had truncated, now executed for real
   draw-calls, ground-survey-marks, interior-cut-disclosed, lens-key-matches-table,
   lod-budgeted-per-district, mid-tier-renders, webgl

pass -> SKIP: 0        pass -> RED: 0        SKIP -> pass: 0
identical verdicts: 138
```

**No real pass became a skip anywhere.** The 7 skips are 6 steps that were red *because of the very
404 this item removes*, plus 1 step that had no verdict at all because the run crashed on its line.
The skip reason string is in the `detail` of each, verbatim, as the file's own convention requires
(identical shape to the pre-existing locked-city branch at `main.js:5855-5861`).

### 3.4 Was the red case preserved by 1a? Yes, structurally and by the isolation run

`main.js:5854-5857`: `cannotEnter` is non-null only when `anySource` is false, or when the city is
locked and has a source-bearing building. So a city that **has** source still reaches
`else if (withFloors) { … }` and, failing that, `main.js:5897-5898`
`check('interior-open', false, 'no building with floors found')` — unchanged from `0b31e82`.
Demonstrated live in §4: a `--no-source` city with the pre-change viewer records exactly
`interior-open … "no building with floors found"`, red, because the fixed emitter removed the fake
source-bearing building while the pre-change viewer still looked for one.

---

## 4. The crux: edits 1b and 1c — creep, or necessary?

The implementer flagged both. I built the control that settles it: **a `--no-source` city from the
POST-change emitter with the PRE-change viewer** (`js/main.js` replaced with
`git show 0b31e82:viewer/js/main.js`, sha256 `1a908fee…642b` confirmed identical). That is attempt
1's tree exactly, with the emitter fix isolated.

```
138/141 ok=false complete=false
  interior-open                   RED  "no building with floors found"
  loading-leaves-the-a11y-tree    RED  "#loading visible"
```

**So the emitter fix alone — with the viewer byte-identical to pre-change — turns
`loading-leaves-the-a11y-tree` red on a `--no-source` city.** The flip is IMP-031's, not the
viewer's. Something had to be done, and 1b and 1c are the two things that were.

### 4.1 Edit 1b — `main.js:7839-7851`, guard on `interior-room-scales-with-building` → **necessary root-cause fix**

`context.interior.room.fromBuilding` is set only in `interior.js:200`, and `main.js:7825` read it
unguarded, throwing a `TypeError` that **aborted the entire remaining self-test** (`complete=false`,
12 steps never recorded). Necessary for two reasons: the skip at 1a does not reach it (no interior is
entered either way, so `fromBuilding` stays undefined), and the same abort is reachable on a
**locked** city built from entirely unmodified emitter code — a pre-existing viewer bug, not one this
item introduced.

Is it laundering? No. `!roomFrom || (room.width !== 34 && roomFrom.width !== undefined)` keeps the
real predicate for any room that *was* built — a room sized without a `width` still reds — and it
reuses the treatment the very next check already has (`main.js:7857-7862` `interior-cut-disclosed`
already accepts "no interior built"). The vacuous arm is reachable only where the crash was, and it
carries a `skipped:` reason. **Necessary, minimal, honest.**

### 4.2 Edit 1c — `main.js:7638-7656`, the `loading-leaves-the-a11y-tree` predicate → **necessary hardening; non-vacuity measured**

The alternative to 1c was to *skip* the step on `--no-source` cities. That would have been exactly
the laundering the brief warns about: the a11y question is perfectly evaluable on a city that has no
source. The implementer instead removed the wall clock from the predicate, by suspending the
transition for the read. **I tested whether that hides anything.**

`city-novac` = a copy of the full-source city with `visibility: hidden` deleted from
`#loading.done` in its `css/hud.css`. The new predicate on that city:

```
152/153 ok=false complete=true
  loading-leaves-the-a11y-tree  RED  "#loading visible once its 0.4s fade is over"
  interior-open                pass  ""
  interior-room-scales…        pass  "room 8.3x12.4x3.2 m"
```

Control, shipped CSS: `153/153 ok=true`, the same step `pass`. **The new predicate is not a rubber
stamp: it still catches the exact regression it exists to catch, and it now does so deterministically
instead of depending on the browser's frame schedule.** The inline `transition` is restored to `''`
on the next line (`main.js:7652`), leaving no residue, and no other code sets it.

### 4.3 One inaccuracy in the implementer's *explanation* (non-blocking, worth correcting)

`impl-IMP-031.md:97-100` and the new code comment at `main.js:7641-7644` say the flip happened because
"deleting the 404 round-trip made the run shorter than the 400 ms fade" / "the length of the run
decides the verdict". **I instrumented that and it is not what happens.** Patching a copy of each
city's `main.js` to record the *old* predicate's read and the elapsed time since `.done` at the exact
line:

| city | old-predicate read | ms since `.done` | new-predicate read |
|---|---|---|---|
| full-source | `hidden` | **10836** | `hidden` |
| `--no-source` | `hidden` | **10411** | `hidden` |

Roughly 10.5 s elapse between `.done` and the check — about 26× the 0.4 s fade — yet on the
pre-change city the old predicate still read `visible`. So the verdict is **not** a function of how
long the run took; it is a function of *when the compositor first advances the delayed transition*,
which the 404 round-trip used to provoke. The implementer's own §"Uncertain 3" says the mechanism is
"inferred, not instrumented"; instrumented, the inference is wrong. **The fix is nevertheless right
and the conclusion is unaffected** — the old predicate read a property of the browser's paint
schedule rather than of the city, and 1c replaces it with a value of the rule itself. Correcting the
comment's mechanism would be a good follow-up; it does not change behaviour and is not a gate.

### 4.4 Verdict on scope

| Edit | Judgement |
|---|---|
| 1a `main.js:5846-5862` | **Prescribed.** Exactly the remedy the previous review asked for; the red arm is preserved. |
| 1b `main.js:7839-7851` | **Necessary root-cause fix** of a pre-existing abort. Not laundering: real predicate retained whenever a room exists. |
| 1c `main.js:7638-7656` | **Necessary hardening**, isolation-proven necessary, non-vacuity measured by deleting the CSS property it checks. Weakens nothing. |

None of the three weakens the self-test. Two of them are viewer bugs this item *exposed* rather than
created, and both were fixed rather than skipped — which is the right call even though the backlog
might separately file them. No finding in this review contradicts that.

---

## 5. Docs

- **`docs/FEATURES.md:1887` now matches measured behaviour.** The line reads: *"Always written:
  `city.json`, `d/<districtId>.json`, `f/<id>.json`, `index.json`, `ext.bin`, `strings.bin`, …
  Written with source only: `f/<id>.src`, which is absent entirely under `--no-source` — every
  record's `source` is then `""` — and is written but empty for a binary or zero-byte file."* Every
  clause measured: full city → 125 `.src`, **exactly 2 of them zero bytes** (`68.src`, `69.src`, and
  those two records are the only ones with `source: ""` — both `isBinary: true`); `--no-source` city
  → **0** `.src`, all 125 records `""`. The previous FAIL's Issue 3 is fixed.
- **`docs/FEATURES.md:422`, Z-215 → `done`.** Honest. `git show 0b31e82:docs/FEATURES.md:421` reads
  `` `todo` ``, so `REPO_PROFILE.md:145`'s inclusion of Z-215 among "seven wrong `done` labels" was
  itself stale, and the implementer says so rather than leaning on it. Z-215's own acceptance
  (`:421`) is satisfied: `test_no_source_leaves_no_dangling_src_pointer` exists and asserts all three
  clauses; its `Contract:` (`:418`) — `""` under `--no-source`, `meta.sourceMode` read to decide it —
  is now literally what `analyzer/emit.py:2613-2629` does. `REPO_PROFILE` §5.4 satisfied. *Trivial
  deviation, not falsification:* Z-215 names `test_emit.py::EmitTests`, the test lives in the new
  `NoSourcePointerTests` that IMP-031's own **Verification method:** line names.
- **Nothing else falsified.** `git diff --numstat docs/FEATURES.md` = `2 2` — the Z-215 status line
  and the artifact inventory, nothing else. `docs/FEATURES.md:1957`'s summary table has no status
  column, so Z-215's row needs no edit. `docs/FEATURE_IMPROVEMENTS.md:856`'s Z-093 (superseded by
  Z-215) correctly stays `todo`: its second half, `max_floor_detail` (Z-011), is still open, and its
  `**Where:**` line quotes the pre-fix code as the description of the defect, the same convention
  Z-215's does. `docs/FEATURES.md:417`'s stale line numbers inside Z-215's `**Where:**` are the
  roadmap's historical description of the defect, not a claim about current behaviour.
- **`CLAUDE.md:392-397`** (attempt 1) is accurate against the code and is the documented migration
  path REPO_PROFILE §6 requires. `README.md` untouched.
- **`.improve/FEATURES.md`** — index row 71 and the body `**Status:**` at 212 now read
  **`IN-PROGRESS`**, not `DONE`, which is correct: `.improve/FEATURES.md:7` defines `DONE` as
  "implemented, verified **and committed**", and the change is uncommitted. The previous FAIL's
  Issue 2 is fixed. The `**Acceptance criteria:**` line is byte-identical to the pre-change spec —
  nothing was widened. `.improve/STATE.md` was deliberately not touched (it counts only committed
  `DONE` items); its stale `Last commit: 4936514` predates this work.

---

## 6. Discipline

`git diff --stat 0b31e82` = 6 files, **+174 / −23**.

| File | Δ | Required or creep? |
|---|---|---|
| `analyzer/emit.py` | +28 / −3 | **Required.** 3 hunks, 1 new function, 1 new parameter. The `elif not blob:` → `elif not blob and options.include_source:` gate at `:3007` goes one step past "no dangling pointer" but is required by AC1's literal wording and provably cannot affect a source-included build (§2.2). Correct call, and flagged. |
| `tests/test_emit.py` | +96 / 0 | **Required.** 3 tests in a new class; no existing test edited. |
| `CLAUDE.md` | +6 / 0 | **Required** by REPO_PROFILE §6 (no output-format change without a documented migration). Additive, below every gated line. |
| `docs/FEATURES.md` | +2 / −2 | **Required** (REPO_PROFILE §5.4 + this change falsified `:1887`). |
| `.improve/FEATURES.md` | +2 / −2 | **Required** workflow bookkeeping. |
| `viewer/js/main.js` | +47 / −9 | **Required, in the sense proved in §4**: 1b and 1c were shown necessary with the viewer held at pre-change, and 1a was prescribed. Three edits, all three disclosed in the report and the code. |
| `.improve/reports/impl-IMP-031.md` | new | Required deliverable. |
| `.improve/reports/verify-IMP-031.md` | this file | Required deliverable. |

Clean on every other axis, all checked on **added lines only**:

- **No secrets**: `password|secret|token|api[_-]?key|AKIA|BEGIN … PRIVATE KEY` → none.
- **No debug leftovers**: `console.log|debugger|pdb\.|print(` → none. `node --check` clean.
- **No new `TODO`/`FIXME`/`XXX`/`HACK`**; no dead code; no mass reformatting; no reflow of any file
  not behaviourally changed.
- **No writes into `vendor/`, `out/`, `.improve/artifacts/`, or `*.city.html`** —
  `git status --porcelain vendor out .improve/artifacts` → empty; `.improve/artifacts/` is at
  `.git/info/exclude:49`. All this review's artefacts live in `/var/folders/…/T/kilo/imp031v2/`.
- **Untracked files**: exactly the two reports. Nothing else.
- **No append-only constant touched**: not one line of the diff reaches `INDEX_COLUMNS`, `FLAG_*`,
  `SIGNALS` or bit 31. One JSON *value* changes on `--no-source` builds; no key, column or bit added,
  removed, reordered or retyped. `analyzer/emit.py:2448` remains the only writer of a record's
  `source`.
- **Height is still logical source lines.** The only `logical_loc` / `floors` line in the diff is
  unchanged context; `_source_pointer` reads `record.is_binary` and `record.size` via the existing
  `_includes_source` and touches no `FileMetrics` field.

### IMP-001's files — not disturbed

`git status --porcelain` on `analyzer/walk.py`, `analyzer/history.py`, `analyzer/metrics.py`,
`analyzer/architecture.py`, `analyzer/deps.py`, `analyzer/owners.py`, `analyzer/report.py`,
`viewer/js/detail.js`, `tests/test_walk.py` → **all empty.** The `emit.py` symlink code
(`analyzer/emit.py:2651-2659`, `payload["symlink"] = True`, `return payload, b""`) is byte-identical
to `0b31e82`; `grep -inE 'symlink|readlink|islink'` over the `emit.py` diff → **no hit**.
`python3 -m unittest discover -s tests -p 'test_walk.py' -q` → **19 tests OK**, including
`nothing_behind_a_symlink_is_published`, `crosses_symlink`, the three `symlink` detail/flag tests and
the notes-publication test. **No IMP-001 regression.**

---

## 7. Hard rules

| Rule | Verdict |
|---|---|
| stdlib only | ✅ no new import in any language of the diff; `zion.py`/`analyzer/` untouched in that respect |
| Python 3.9 must keep working | ✅ ran throughout on 3.9.6. `_source_pointer(index: int, record: FileMetrics, meta: dict) -> str` is 3.9-clean; no `match`, no runtime `X | Y`, no `tomllib` |
| `from __future__ import annotations` in new modules | ✅ no new module; `emit.py`'s header untouched |
| tests are `unittest.TestCase` under `unittest discover` | ✅ `NoSourcePointerTests(TempRepoCase)`, 3 test methods, no pytest-only feature |
| `city.json` plaintext-safe under `--encrypt` | ✅ `--encrypt --no-source`: `encrypted: true`, `sourceMode: none`, 0 pointers, 0 `.src`; no analysed-repo filename in `city.json` or any `d/*.json`/`f/*.json` (only the tool's own prose and `crypto.meta.backend`). The one `.src` token in `city.json` is the pre-existing glob `crypto.meta.scope: ["strings.bin","f/*.json","f/*.src"]`, a scope pattern, not a name — and the change can only *reduce* exposure (`""` where a path used to be). |
| `INDEX_COLUMNS` / `FLAG_*` / `SIGNALS` append-only, bit 31 reserved | ✅ not touched; see §6 |
| height = logical source lines, never bytes-on-disk | ✅ untouched |
| analyzer never writes into the repo it analyses | ✅ `git status --porcelain` identical after all six `build`/`--encrypt`/`--single-file` runs |
| no npm / CDN / bundler; three.js stays vendored | ✅ no network, no `vendor/` write |
| self-test counts derived, never hardcoded | ✅ `selftest --check` exit 0, and **byte-identical output pre- and post-change** (157/200/10/8/1/3/153/161) |
| `.improve/FEATURES.md` IMP-031 is `IN-PROGRESS`, not `DONE` | ✅ index row 71 and body line 212 |

### Known pre-existing conditions, correctly *not* attributed to this change

`docs/FEATURES.md:1504`'s Z-item about `serve` synthesising `no_source=False`; the `stages.*` timing
and `generated` timestamp fields that make any two builds differ; `REPO_PROFILE.md` §8's list
(1 ResourceWarnings, 2 hardcoded test ports, 6 `README.md:40` unclosed fence, 7 `--fail-on cycles`,
12 stale `sample-zion.png`); `REPO_PROFILE.md:145`'s stale inclusion of Z-215 among the "seven wrong
`done` labels" (Z-204, Z-206, Z-224, Z-232, Z-271, Z-218 remain genuinely wrong and were **not**
touched). None of these is this change's doing, and none was "fixed" in passing.

---

## 8. Load-bearing check — do the new tests fail without the fix?

Post-change `tests/test_emit.py` copied into the `0b31e82` tree and run there:

```
test_no_source_leaves_no_dangling_src_pointer ........ FAIL
    AssertionError: 11 dangling pointers: 'f/0.src' … 'f/12.src'
test_the_pointer_is_decided_by_the_manifests_source_mode .. ERROR
    AttributeError: 'dict' object has no attribute 'x'   (emit.py:2311 `placed.x`; `meta` lands
                                                          positionally in the old 5th slot)
test_a_full_source_city_points_only_at_blobs_it_wrote .... ok
```

The AC1 test genuinely fails without the fix, the AC3 test genuinely cannot pass without it, and the
full-source test passes on both sides — which is what "unchanged for a source-included build" has to
mean. The error mechanism recorded here matches the previous review's Issue 1c, and the rewritten
implementation report no longer repeats the incorrect version of it.

---

## 9. Issues

**None blocking.** Two non-blocking notes for the coordinator, neither of which changes a verdict:

1. **The explanatory mechanism for edit 1c is wrong, in both the report and the new code comment**
   (`impl-IMP-031.md:97-100`; `viewer/js/main.js:7641-7644`). Measured: 10411 ms and 10836 ms elapse
   between `.done` and the check on the `--no-source` and full-source cities — ~26× the 0.4 s fade —
   and the pre-change predicate *still* read `visible` on the `--no-source` city. The verdict tracks
   when the compositor first advances the delayed transition, not the length of the run. The fix is
   right either way (§4.3). A one-line comment correction would be worth a follow-up item; it is not
   a gate, and the change is not to be held for it.
2. **`tests/test_emit.py:652-658` passes `meta` positionally** into a 7-parameter private function
   (`_building_record`), where it occupies the 5th slot. Correct today; a future parameter reorder
   would fail confusingly (as it does on the pre-change tree, per §8). A keyword argument would be
   kinder. Also non-blocking, also a candidate for its own item.

## 10. Findings from the previous FAIL verdict — status

| Previous finding | Status |
|---|---|
| **Issue 1** — `loading-leaves-the-a11y-tree` green→red, mislabelled as pre-existing | **Fixed.** Isolation-proven to be caused by IMP-031's emitter change; fixed at the root (1c), not skipped; non-vacuity measured by deleting the CSS property it checks (152/153 red). Passes on both city kinds. |
| **Issue 1c** — wrong error mechanism in the impl report | **Fixed** (not repeated in the rewritten report). |
| **Issue 2** — `.improve/FEATURES.md` marked `DONE` before verification/commit | **Fixed** — `IN-PROGRESS` in both the index row and the body. |
| **Issue 3** — `docs/FEATURES.md:1887` falsified by the change | **Fixed** and re-measured against both cities. |

---

## 11. Evidence index

`analyzer/emit.py:2035` (`sourceMode` written) · `:2305` (new `meta` param) · `:2448` (sole `source`
writer) · `:2613-2629` (`_source_pointer`; `:2627` the read) · `:2888-2890` (sole production call
site) · `:3004-3013` (the write gate) · `:2651-2659` (IMP-001 symlink code, untouched)
`viewer/js/main.js:5344` (`passed` counts skips) · `:5846-5862` (edit 1a) · `:5897-5898` (the red arm
1a preserves) · `:7638-7656` (edit 1c) · `:7839-7851` (edit 1b) · `:7857-7862` (`interior-cut-disclosed`,
the shape 1b copies) · `:8215` (`loading.classList.add('done')`)
`viewer/js/interior.js:174, :200` · `viewer/css/hud.css:597, :599` · `viewer/js/loader.js:257-261`
`docs/FEATURES.md:418, :422, :1887` · `.improve/FEATURES.md:7, :12-14, :212` · `.improve/STATE.md:26`
`.improve/REPO_PROFILE.md:5.4, :6, :145` · `.improve/reports/impl-IMP-031.md:97-100, :177, :190-207`

Scratch, all reproducible (`S=/var/folders/.../T/kilo/imp031v2`):
`$S/pre/` (`git archive 0b31e82`) · `$S/pre2/` (same, viewer replaced by the live one — the AC2
control) · `$S/city-{pre,post}-{full,nosrc}` · `$S/city-preemit-full` · `$S/city-previewer-nosrc`
(the §4 isolation city) · `$S/city-novac` (`visibility: hidden` deleted — the non-vacuity probe) ·
`$S/city-tim`, `$S/city-tim-nosrc` (instrumented `main.js` — the §4.3 timing measurement) ·
`$S/city-enc`, `$S/city-enc-nosrc`, `$S/city-single` · `$S/steps-{pre,post}-{full,nosrc}.json` (full
per-step verdict lists) · `$S/STEP-DIFF.txt` (the §3.2/§3.3 diffs) · `$S/timing-*.json` ·
`$S/shots-{full,nosrc}/verify-report.json` · scripts `$S/{prebuild,allprobes,ac2,ac2b,enc,mkcities,
timingprobes,timingnosrc,iso,harness}.sh`, `$S/{steps,timing,audit,stepdiff}.{mjs,py}`.
