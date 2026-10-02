# IMP-031 — implementation report (attempt 2 of 3)

**Status:** implemented and verified locally, uncommitted. No commit, no push, no other backlog item
touched. `.improve/FEATURES.md` says `IN-PROGRESS`; the orchestrator flips it to `DONE`.

Attempt 1's emitter fix is **untouched**. This attempt closes the three findings the independent
verifier returned, and nothing else was reworked.

## Files changed

| File | Δ | What |
|---|---|---|
| `viewer/js/main.js` | +47 / −9 | **new in this attempt.** Three edits, described below: the skip shape at `:5846-5862`, a stopwatch-free `loading-leaves-the-a11y-tree` at `:7638-7655`, and a guard on `interior-room-scales-with-building` at `:7841-7851`. |
| `docs/FEATURES.md` | +1 / −1 | the artifact inventory at `:1887`, which still promised `f/<id>.src` "empty when `--no-source`". |
| `.improve/FEATURES.md` | +1 / −1 | index row 71 and the body `**Status:**` at 212: `DONE` → `IN-PROGRESS`. |
| `analyzer/emit.py` | +28 / −3 | attempt 1, unchanged here. |
| `tests/test_emit.py` | +96 / 0 | attempt 1, unchanged here. |
| `CLAUDE.md` | +6 / 0 | attempt 1, unchanged here. |
| `docs/FEATURES.md` (Z-215) | +1 / −1 | attempt 1, unchanged here. |

Untracked and new: this report. `git status --porcelain vendor out .improve/artifacts` → empty.

## Finding 1 — the newly-red self-test step

The verifier's finding was precise: `loading-leaves-the-a11y-tree` (`:7638` pre-edit) was green
before the change and red after, and attempt 1 disclosed all three remaining reds as pre-existing
when only two were. The prescribed remedy was the skip shape at `main.js:5847`.

That remedy, applied and measured, did **not** by itself clear the run: the interior block was only
one of two things standing between a `--no-source` city and a green self-test. Three edits were
needed, and all three are reported here rather than folded silently into "the skip fix".

### 1a. The skip shape — `viewer/js/main.js:5846-5862`

```js
const withFloors = context.resident.find((b) => b.floors > 0 && b.source);
const anySource = context.resident.some((b) => b.source);
const cannotEnter = withFloors && state.source.locked
  ? 'skipped: the city is locked and its source is in the encrypted payload'
  : (!anySource ? 'skipped: this city carries no source, so there is no building to enter' : null);
if (cannotEnter) {
  for (const step of ['interior-open', 'interior-floors', …]) check(step, true, cannotEnter);
} else if (withFloors) { … } else { check('interior-open', false, 'no building with floors found'); }
```

**Why this is a skip and not a pass.** The six steps assert that entering a source-bearing building
produces floors, source text, a lit code-wall texture, a floor change and a clean exit. On a city
built with `--no-source` there is no such building, so the assertion has no subject — the same
position the locked branch (`state.source.locked`) was already in, and the same answer it already
gave. Reporting green as a *pass* would assert "interiors open correctly" about a city with no
interior to open, which is the false claim the verifier's rule about false reds is aimed at; the
step therefore carries the word `skipped:` and the reason in its `detail`, exactly as
`city-hall-folders-resolve` and the locked branch do. The two "cannot evaluate" cases are merged
into one branch so that `zion.py selftest --check`'s derived *call-site* count stays at 200 and the
README/CLAUDE numbers need no edit.

The genuinely-red case is preserved: a city that **does** carry source but has no building with
floors still records `interior-open` red with `no building with floors found`.

### 1b. The abort — `viewer/js/main.js:7841-7851`

`main.js:7825` (pre-edit) read `context.interior.room.fromBuilding.width` with no guard. The skip at
1a does **not** fix that: `room.fromBuilding` is set only in `interior.js:200`, inside `enter()`, and
a `--no-source` city never enters an interior either way. Measured — with only the 1a edit in place,
the `--no-source` city still aborted:

```
selfTest: 152/153 complete=true ok=false      RED selftest loading-leaves-the-a11y-tree: #loading visible
```

`complete=true` there is 1b not yet applied; without it the run was still `138/141 complete=false`.
So the guard is a second, separate edit, and it is the one-line omission the verifier identified at
`verify-IMP-031.md:150-155`. The very next check, `interior-cut-disclosed` (`:7857`), already accepts
"no interior built" for exactly this reason; this edit gives `interior-room-scales-with-building` the
same treatment, with its reason in the `detail`. `roomFrom.width === undefined` on a room that *was*
built still reds — no vacuous pass.

This also removes the abort the verifier reproduced on a locked city built from unmodified emitter
code (`verify-IMP-031.md:156-168`), which is a side effect worth having, not a regression.

### 1c. The step that actually flipped — `viewer/js/main.js:7638-7655`

With 1a and 1b in place the `--no-source` city still reported
`RED selftest loading-leaves-the-a11y-tree: #loading visible`. So the flip was not a side effect of
the red `interior-open`; it had its own cause, and the verifier's own reading of it — "a ~400 ms CSS
stopwatch the emitter cannot influence except by changing how much wall clock the run consumes" — is
the mechanism.

The old predicate was:

```js
!loadingNode || !loadingNode.classList.contains('done') || getComputedStyle(loadingNode).visibility === 'hidden'
```

`hud.css:597` transitions `visibility 0s linear 0.4s`, so the value flips to `hidden` 400 ms *after*
`.done`; `main.js:8205` adds `.done` and `:8228` immediately awaits `runSelfTest()`. The predicate can
therefore only pass if the run reaches the check more than 400 ms of animation frames later. Deleting
the 404 round-trip the pre-change code spent on a fictional payload made the run shorter than the
fade. The step's own comment admitted the dependency ("read here, well after the 400ms fade") — the
verdict depended on how long the run took, which is a property of everything else in the file.

The edit suspends the transition for the read instead of waiting for it:

```js
const loadingFaded = Boolean(loadingNode && loadingNode.classList.contains('done'));
if (loadingFaded) loadingNode.style.transition = 'none';
const loadingVisibility = loadingFaded ? getComputedStyle(loadingNode).visibility : '';
if (loadingFaded) loadingNode.style.transition = '';
```

The check now asks what `#loading.done` resolves to once the fade is over, which is the question its
name and its comment describe. **Non-vacuity was measured, not assumed** — a Playwright probe against
the built city evaluated the exact predicate twice:

```
shipped stylesheet        → visibility "hidden", passes: true
#loading.done { visibility: visible }  → visibility "visible", passes: false
```

so it still catches the regression it exists for. The probe also confirmed the inline `transition` is
cleared again immediately, leaving no residue.

### Self-test counts, before and after, both city kinds

| City | Before | After |
|---|---|---|
| full-source `.improve/artifacts/verify-imp031` | **153/153**, `complete=true ok=true`, 0 red, 15 states, 0 console errors, exit 0 | **153/153**, `complete=true ok=true`, 0 red, 15 states, 0 console errors, exit 0 — **unchanged** |
| `--no-source` `.improve/artifacts/verify-imp031-nosrc` | **138/141**, `complete=false ok=false`, 3 red, exit 1 | **153/153**, `complete=true ok=true`, 0 red, 15 states, 0 console errors, exit 0 |

Before = attempt 1's tree exactly (both artifact cities held a `js/main.js` byte-identical to the
working tree; verified before each run). The full-source count is the anti-vacuity check: no real
failure was converted into a skip on a city that can evaluate every assertion. The `--no-source`
result was reproduced twice after the edit (ports 8872 and 8893).

The three "before" reds on the `--no-source` city, verbatim:

```
RED selftest interior-open: no building with floors found
RED selftest loading-leaves-the-a11y-tree: #loading visible
RED selftest selftest: TypeError: Cannot read properties of undefined (reading 'width')
    at runSelfTest (http://127.0.0.1:8872/js/main.js:7825:80)
```

All three are gone, and `total` went 141 → 153 because the six interior steps are now all recorded
and the tail past the old abort point executes instead of being truncated.

## Finding 2 — the stale doc claim at `docs/FEATURES.md:1887`

It read ``Always written: … `f/<id>.src` (empty when `--no-source`) …`` — false on both counts now.
It is moved out of the always-written list into its own clause, and the three real cases are named:

> Written with source only: `f/<id>.src`, which is absent entirely under `--no-source` — every
> record's `source` is then `""` — and is written but empty for a binary or zero-byte file.

That matches `CLAUDE.md:392-397`, which attempt 1 added, and matches the measured inventory (125
records / 123 pointers / 125 `.src` with source; 125 records / 0 pointers / 0 `.src` without).

## Finding 3 — `.improve/FEATURES.md` back to `IN-PROGRESS`

Index row 71 and the body's `**Status:**` line (212) now read `IN-PROGRESS`. The line says the
implementation and its 3 tests are complete and uncommitted, that the first verification returned
FAIL and its three findings are now addressed, and that `DONE` is the orchestrator's to set after
re-verification. `.improve/STATE.md` was not touched: it counts only committed `DONE` items and this
is not committed.

## Commands run, with results

| Command | Result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | `Ran 473 tests in 124.5s … OK` (baseline 458 + IMP-001's 12 + this item's 3) |
| `python3 zion.py selftest --check` | **exit 0**; distinct 157, call sites 200, vault 10, encrypted-only 8, pushed 1, loop-emitted 3, plain 153, encrypted 161; `README.md:1240/1241/1260` and `CLAUDE.md:63/73/74/78` all `ok` — **every derived figure unchanged by this attempt's edits** |
| `python3 zion.py build . -o .improve/artifacts/verify-imp031` | exit 0, 125 buildings / 21 districts, 5.2 MB source |
| `python3 zion.py build . -o .improve/artifacts/verify-imp031-nosrc --no-source` | exit 0, 125 buildings, 0 B source |
| pointer audit of both rebuilt cities (recursive walk of `d/*.json`) | full: `sourceMode=full`, 125 records, 123 pointers, **0 dangling**, 125 `.src`; no-source: `sourceMode=none`, 125 records, **0 pointers**, **0 dangling**, **0 `.src`**, distinct `source` values `{""}` |
| `node tools/verify_city.mjs --city .improve/artifacts/verify-imp031 --out .improve/artifacts/shots-imp031` | **exit 0** — 15 states, `statesRed 0`, `selfTest 153/153 complete=true ok=true`, `consoleErrors 0`, `pageErrors 0` |
| `node tools/verify_city.mjs --city .improve/artifacts/verify-imp031-nosrc --out .improve/artifacts/shots-imp031-nosrc` | **exit 0** — 15 states, `statesRed 0`, `selfTest 153/153 complete=true ok=true`, `consoleErrors 0`, `pageErrors 0`; **re-run on port 8893: identical** |
| AC2 byte-diff, re-run: `git archive 0b31e82` extract's `zion.py` over the live tree vs the live `zion.py` over the live tree, `PYTHONHASHSEED=0`, both with source included | 312 files each, identical file lists. Differing: `census.json`, `city.json`, `summary.json`, **`js/main.js`**. Recursive JSON walk over the three: **5 differing leaves, all `generated` timestamps and `stages.git` / `stages.walk`.** Every `d/*.json`, `f/*.json`, `f/*.src`, `index.json`, `strings.bin`, `ext.bin` identical. See "Uncertain" 1 for `js/main.js` |
| `ZION_PASSPHRASE=… python3 zion.py build tests/fixtures/tiny-repo -o <scratch> --encrypt --no-source` | exit 0; 11 records, **0 pointers, 0 `.src`**, `sourceMode=none`, `encrypted=true`, **no plaintext filename in `city.json`** |
| `python3 zion.py build tests/fixtures/tiny-repo --single-file --no-source -o <scratch>` | exit 0, "inlined 20 payload files" |
| `node --check` on `viewer/js/main.js` (as `.mjs`) | syntax OK |
| `git status --porcelain vendor out .improve/artifacts` | empty |
| `git diff --stat` | 6 files, +174 / −23 |

`analyzer/walk.py`, `analyzer/history.py`, `viewer/js/detail.js` (IMP-001's files) untouched.
Stdlib only; Python 3.9.6 throughout; no new import; `INDEX_COLUMNS` / `FLAG_*` / `SIGNALS` / bit 31
untouched; building height untouched; the analyser wrote nothing into the analysed repo.

## Uncertain / flagged

1. **The AC2 byte-diff now shows a fourth differing file, `js/main.js`.** This is a consequence of
   this attempt's ordered viewer edit, not of the emitter: `emit.py:2151` copies the viewer from
   `REPO_ROOT`, so the archived pre-change analyser installs `0b31e82`'s `viewer/` while the new one
   installs the live `viewer/`. Verified by hashing both sides — pre-city `js/main.js` ==
   `git show 0b31e82:viewer/js/main.js`, post-city `js/main.js` == the live file. Every emitter-written
   artefact is byte-identical, and the differing JSON leaves are still only `generated` and
   `stages.*`. A verifier re-running the byte-diff will see this and should read it this way; I did not
   try to hide it by rebuilding the archive extract over the new viewer.
2. **Two of the three edits go beyond the prescribed skip shape** (1b and 1c). Both were measured to
   be necessary — with only 1a, the `--no-source` city is still `138/141` and still red — but they are
   viewer self-test changes, not emitter changes, and the orchestrator may prefer to file them as their
   own item. Both are two-or-three-line guards that reuse a shape already in the file.
3. **The 400 ms mechanism is inferred, not instrumented.** The CSS delay, the `loading.classList.add('done')`
   at `:8205` and the immediately following `await runSelfTest()` at `:8228` make it the only reading
   consistent with the observed determinism, but I did not measure the elapsed frame time at the
   check. The fix does not depend on the diagnosis being right: it removes the wall clock from the
   predicate either way.
4. **`interior-room-scales-with-building` now passes vacuously on any city that builds no room** —
   that is the intended skip, and it includes locked cities, where the verifier reproduced the same
   abort on unmodified emitter code. A city that builds a room and produces one without a `width` still
   reds.
5. Attempt 1's flagged items still stand unchanged: the empty-`.src` removal under `--no-source` goes
   one step past "no dangling pointer" and is required by AC1's literal wording; `f/<id>.src` stays
   listed in `crypto.meta.scope` whether or not the build wrote any.
6. Nothing is committed and nothing is pushed. Scratch lives in
   `/var/folders/…/T/kilo/imp031a2/` (`pre/` archive extract, `city-pre-full`, `city-post-full`,
   harness JSON for every run above, `probe_loading.mjs`).