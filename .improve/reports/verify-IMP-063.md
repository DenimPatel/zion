# Verify IMP-063 — "Render one legend group heading per group"

**Reviewer:** independent reviewer (did not write the change)
**Diff base:** `d8c649d` · **Working tree:** `M viewer/js/main.js`, `M tests/test_emit.py`, `?? .improve/reports/impl-IMP-063.md`
**Verdict: PASS** — the change is correct, minimal, and honestly reported. Four
observations below, none of them a blocker.

---

## 0. Headline numbers (measured independently, not read from the report)

| | before (`d8c649d:viewer/js/main.js`) | after (working tree) |
|---|---|---|
| legend group headings in the DOM | **18** | **7** |
| all `.guide-group` in `#guide-list` | 20 | 9 (7 groups + `Forms` + `What was cut`) |
| legend entries in the DOM | **53** | **53** |
| distinct ids | same 53 | same 53 |
| per-group rows (after) | — | Size & shape 4, Ground 3, Construction & time 7, People 5, Civic 6, Health 14, Structure 14 (= 53) |
| console errors / page errors @1280x900 | 0 / 0 | 0 / 0 |
| console errors / page errors @390x844 | 0 / 0 | 0 / 0 |
| anchored screenshot pairs byte-identical | — | **4 of 6** (only the `Structure` pairs differ, at both viewports) |

Measured with my own Playwright driver (`measure.mjs`, `anchored.mjs`,
`inspect.mjs`, `detail.mjs` in the temp dir) against
`.improve/artifacts/verify-imp063`, plus a second copy of that city with
`d8c649d:viewer/js/main.js` substituted in place.

Suite: **503 at HEAD → 507 with the change**, `OK`, 164 s.

---

## 1. Criteria audit, one by one

Authoritative spec: `git show d8c649d:.improve/FEATURES.md` → `### IMP-063`
(`FEATURES.md:277-286`).

### Intent — "Stop the City Guide from printing 18 group headings for 7 groups"
**MET.** 18 → 7 measured in the live DOM at 1280x900 and 390x844.

*(The Intent also says "the 57-row list it is". The list is 53 rows; the spec
figure is stale. Not the implementer's error and not a criterion. The
implementer's report says 53 throughout, which is right.)*

### Criterion 1 — "The heading is emitted on a *first sighting* (a `Set`, or one
grouping pass over `manifest.legend`), not on a change from the previous row, and
the count of `.g-group` headings equals the number of distinct `group` values in
`manifest.legend`."

**MET** — with one documented spec-typo caveat.

- First sighting, not previous-row: `viewer/js/main.js:629-641`
  `groupLegendRows()` keeps an explicit `headings` array and a `Map` keyed by
  heading; `main.js:648-649` renders one `groupHeading(heading)` per bucket.
  `let group` and `!== group` are **gone** from `renderGuide`
  (`main.js:643-681`).
- Count equality: 7 rendered == 7 distinct `group` values in the emitted
  manifest. Measured.
- **Caveat (spec error, not implementation error):** the criterion names the
  selector `.g-group`, which matches **0 elements** — the real class is
  `.guide-group` (`main.js:490`, styled at `viewer/css/hud.css:211`). A literal
  reading of the criterion is unsatisfiable. The implementer used the real
  class and flagged the spec's misnomer in report §8. Correct call.

**A design note in the implementer's favour:** the spec's *first* suggestion — a
`Set` of seen headings — is the wrong fix. A `Set` alone would print 7 headings
and leave every later row of an earlier group filed under whichever heading
happens to sit above it, i.e. it would still **mislabel** rows. The implementer's
docstring at `main.js:613-628` says exactly this, and picks the spec's
*explicitly permitted alternative* ("one grouping pass over `manifest.legend`").
That is the right reading and it is the only one that satisfies "one heading per
group" without mislabelling. This is better than the letter of the spec, and it
is argued, not assumed.

### Criterion 2 — "`analyzer/emit.py` is not re-sorted … and the row order itself
is unchanged."

**MET, under the only reading that is satisfiable alongside criterion 1.**

- `analyzer/emit.py` is untouched. `git diff --stat analyzer/` is empty.
- `manifest.legend` order is untouched: emitted ids are byte-identical to
  `LEGEND_SPEC` order, and `tests/test_emit.py:1215-1231`
  (`test_legend_ids_are_unchanged`) still passes — it pins all 53 ids *in
  declared order*.
- "the row order itself is unchanged" cannot mean the *rendered* order: with a
  non-contiguous input, one-heading-per-group and unchanged-rendered-order are
  mutually exclusive. The spec offers "one grouping pass" as the mechanism,
  which settles the intent. The implementer resolved it the strongest available
  way — **relative order inside each group is preserved exactly** — and
  documented the reading (report §6 test 3). Correct and honest.

Note the reordering is not merely cosmetic: it *repairs* labels. Before, `delta`
sat at position 34 under a `STRUCTURE` heading although its group is
`Construction & time`; after, it sits under `CONSTRUCTION & TIME`. The old
rendering was wrong, not just repetitive.

### Verification method (spec) — "Python test only — a new test in
`tests/test_emit.py` asserts the `renderGuide` body … uses a `Set` of seen
headings …; and a second test builds a city and asserts
`len({row[3] for row in emit.LEGEND_SPEC}) == 7`"

**MET.** `tests/test_emit.py:1236-1370`, class `LegendGroupHeadingTests`, four
tests, on `TempRepoCase` + `support.py`. The seven-group assertion is literally
present at `tests/test_emit.py:1294`. Stdlib only; `from __future__ import
annotations` at `tests/test_emit.py:3`; runs green on the repo's Python 3.9.6.

**Weakness: see §5.** Only one of the four is red on the defect.

---

## 2. Was the aborted agent's edit sound?

**The implementer's claim is TRUE, and I verified it directly rather than taking
it.**

`git show d8c649d:viewer/js/main.js`, `renderGuide` at `d8c649d:...:612-649`:

```
612:  let group = null;
613:  for (const entry of manifest.legend || []) {
...
622:    // A degeneration flag that is off means the geometry was never drawn, so
623:    // there is nothing for the reader to switch: say so rather than offer a
624:    // dead control.
625:    const disabled = entry.enabled === false;
...
635:        unit: spec.unit || entry.unit,
...
641:        reason: disabled ? disabledReason(entry.id) : spec.reason,
```

All three constructs the brief names — `disabledReason(...)`,
`entry.enabled === false`, `spec.unit || entry.unit` — with their explanatory
comments, are **committed HEAD code**. The working-tree diff only re-indents them
one level to sit inside the new inner loop.

`git diff -w viewer/js/main.js` is the decisive evidence: **35 added, 7 removed
lines**, and every one of them is the new helper plus the loop restructure.
Nothing else is new.

**Conclusion: the implementer's judgement was sound, and not merely convenient.**
The brief's premise (that the aborted agent introduced those three behaviours as
scope creep) is false. There was no scope creep to adjudicate; the implementer
said so explicitly rather than quietly keeping it, and explicitly flagged that a
`unit`-precedence change "needs its own item" (report §1). That is the correct
handling of an inaccurate instruction.

The implementer **did** change one thing from the partial edit: the docstring.
Its reason is stated (the old one asserted an unevidenced "reading-flow" intent
and quoted three unpinned counts) and I agree with the substance — see §7.

---

## 3. Is the fix correct and complete?

`groupLegendRows` (`main.js:629-641`) is a correct stable bucketing pass:
`Map` keyed by heading, `headings[]` records first-sighting order, rows pushed in
arrival order. It cannot drop, duplicate or reorder a row inside a group.

I constructed each required edge case in a real browser by intercepting
`city.json` and rewriting `legend`, then read the live `#guide-list` DOM. Results
(`dom-measure.json`, 0 console/page errors in every case):

| case | input | rendered |
|---|---|---|
| **group appears again later** | `Alpha, Beta, Alpha, <no group>, Beta, <no LEGEND_KEYS id>` | 6 headings: `Alpha: [height, floors]`, `Beta: [footprint, lit_windows]`, `Signals: [roads]`, `Ghost: [no_such_layer_id]`. **No heading duplicated, none lost, both `Alpha` rows and both `Beta` rows merged into one heading each, intra-group order preserved.** |
| **entry with no `group`** | `{"id":"roads", …}` with no `group` key | falls under `Signals` (`main.js:633` `entry.group \|\| 'Signals'`), does **not** merge with a real group, 0 errors |
| **`LEGEND_SPEC_NO_LAYER` shape** | `no_such_layer_id` — not in `LEGEND_KEYS` | renders, own heading, falls back to `{kind: null, short: entry.id, reason: 'no layer to switch'}` and gets the `always` badge (`main.js:419-427`). 0 errors. (Note: `LEGEND_SPEC_NO_LAYER` is an **empty `frozenset()`** at `emit.py:307`, so there are no such ids in a real city today; this synthetic id is the exact shape such a row would have.) |
| **empty `manifest.legend`** | `legend: []` | 0 legend headings, 0 entries, `Forms` + `What was cut` still render, no throw |
| **absent `manifest.legend`** | `legend` key deleted | identical to empty — `main.js:648` `manifest.legend \|\| []`. no throw |
| **duplicate ids** | `height` ×3 in `Alpha, Beta, Alpha` | 3 rows rendered, headings correct (3 legend groups), **but `data-key="legend:height"` is emitted 3×** — `querySelector` would resolve to the first. This is a property of the **input data**, not of the fix: HEAD does the same, the emitter emits unique ids by construction, and the new test `tests/test_emit.py:1286-1298` now asserts that. Not a regression; correctly a non-issue. |
| **maximally interleaved** | `A B A B A C A` (7 rows, 3 groups) | 3 headings `A,B,C`; `A: [x0,x2,x4,x6]`, `B: [x1,x3]`, `C: [x5]`. 5 runs collapsed to 3 headings, intra-group order preserved. |

**No heading is lost, duplicated or mislabelled in any case.**

---

## 4. Did any information get lost by grouping?

Grouping necessarily reorders rows relative to the emitted order: **42 of 53
positions differ** in the flat rendered list (first 11 identical; position 12 is
`author_tint` before, `delta` after). So I checked every order that carries
meaning.

**Blind-reason owner — no loss.** `_blind_notes` (`emit.py:1582-1605`) runs on
the **emitter** side, walking `LEGEND_SPEC` in array order with a `spent` set at
`emit.py:1600` so the first row owning a flag states it. `LEGEND_SPEC` is not
touched, so `_blind_notes` output is byte-identical before and after. The
renderer's regrouping cannot reach it. See §7 for the independent check.

**Primary/default lens — unaffected.** The default lens comes from
`lens.value` and per-building health flags (`renderLensKey`,
`main.js:2144-2170`); it never reads `manifest.legend`. The
`COLOUR BUILDINGS BY` block is rendered before the legend loop and is untouched
— my anchored screenshot pair `a-size-and-shape-open-*` is byte-identical
before/after at both viewports, and that pair contains that whole block plus the
`SIZE & SHAPE` heading with `height` expanded.

**First entry of the legend — unchanged.** `height` is index 0 in both orders.
It is also the row the self-test clicks by id (`main.js:6274`) and the row the
baseline shows expanded (`32-legend-row-open.png`); both still resolve.

**`legend:<id>` key wiring — resolves uniquely after regrouping.** All
`data-key="legend:<id>"` consumers are id-keyed and order-independent:
`main.js:1107` (the "what it would have shown" shortcut, `scrollIntoView`),
`main.js:6221` (`legend:churn`), `:6252` (`legend:downtown`), `:6274`
(`legend:height`), `:6694` (`legend:cohesion`), `:7016`/`:7041`. I confirmed
**53 unique `data-key` values** in the live DOM after regrouping (the duplicate-id
case above is the only way to collide, and only with malformed input).

**Keyboard / focus order — improved, not regressed.** Tab order follows DOM
order, so a reader now walks one group at a time instead of being thrown between
`Health` and `Structure` four times. There is no index-based focus management:
`main.js:2475-2478` arrow-navigates `GUIDE_TABS`, and `main.js:2494-2504`
activates a row by click/Enter on `event.target.closest('.key-row')`. Nothing
caches a row index.

**Every other reader of `manifest.legend` is id-keyed or a count.**
`main.js:296` (`.find` by id), `:1068` (`new Map(... .map(e => [e.id, e]))`),
`:6184`/`:6190` (count equality — satisfied: 53 == 53), `:7272` (count of
`enabled === false`), `viewer/js/city.js:895` (`.find` by id). `emit.py:2052` is
the only writer.

**Nothing a reader depends on is lost.** No behaviour regression.

---

## 5. Test quality — the honest verdict

**The implementer's admission is accurate and I confirmed it by execution:**
I ran the new class against `d8c649d:viewer/js/main.js` as the source.
`test_the_viewer_prints_one_heading_per_group_and_none_per_run` is the **only**
one that goes red (`groupLegendRows` not found in HEAD). The other three pass
before and after.

**Can this suite catch a reintroduction? Partially — one of four, and
lexically.** `test_..._none_per_run` asserts `assertNotRegex(body, r"let group\b")`
and `assertNotIn("!== group", body)`, which is a *source-shape* check. It catches
a verbatim revert; it would **not** catch a reintroduction written as
`if (group !== prevGroup)` or a differently named variable. It is a real
regression guard but a brittle one.

**What a real test needs.** The assertion must run where the DOM exists. Three
options, in descending order of cost:

1. **`tools/verify_city.mjs` (best fit, ~6 lines).** Its `02-legend-rows` state
   (`tools/verify_city.mjs:145-165`) already evaluates in the page; today it
   asserts `rows > 30 && switches > 20 && counted > 20` and says nothing about
   headings. Adding
   `headings === new Set(legend.map((e) => e.group || 'Signals')).size`
   — plus a `before`-shaped fixture, since the real `LEGEND_SPEC` is *not*
   maximally interleaved — would be a genuine DOM-level regression test. It runs
   in the existing node harness, needs no new dependency, and does **not** move
   the 153/153 `runSelfTest` total that `selftest --check`, `README.md:1240` and
   `CLAUDE.md:63` gate.
2. **`viewer/js/main.js` `runSelfTest` `check()`** — works, but moves 153/153 →
   154/154 and so requires updating `README.md` and `CLAUDE.md` in the same
   change. The implementer correctly declined this (`impl` §9).
3. **Nothing in Python can do it.** Python cannot execute JS; there is no honest
   Python-only assertion over a rendered count.

**Does it belong in this item or a follow-up? Follow-up.** `FEATURES.md:284`
states the verification method as *"Python test only"*, so a node test is
explicitly outside what this item asked for. The implementer did what the spec
asked, delivered the one test that goes red on the defect, added three invariant
tests that guard the fix from being done *wrong*, and documented the residual gap
in report §9. That is the right split. **Worth a new backlog item** — the
harness is already there and the gap is the only thing standing between this fix
and a suite that cannot silently lose it.

---

## 6. Browser reproduction

Everything in §0 and §3 was reproduced by me from scratch. Commands and results:

| command | result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_*.py'` | **OK**, `Ran 507 tests in 164.1s` |
| baseline count (HEAD `tests/` collected via `git archive HEAD tests`) | **503** |
| `python3 -m unittest discover -s tests -p 'test_emit.py' -q` | **OK**, 97 tests, 28.3 s |
| `python3 -m unittest discover -s tests -p 'test_architecture.py' -q` (IMP-061/062) | **OK**, 45 tests |
| `python3 -m unittest discover -s tests -p 'test_walk.py' -q` (IMP-001) | **OK**, 19 tests |
| `python3 -m unittest discover -s tests -p 'test_trade_and_clones.py' -q` (IMP-032) | **OK**, 34 tests |
| `python3 -m unittest discover -s tests -p 'test_parsers.py' -q` (IMP-033) | **OK**, 65 tests |
| `node --check viewer/js/main.js` (node v24.21.0) | exit 0 |
| `python3 zion.py selftest --check` | **exit 0** — 157 distinct / 200 call sites / 153 plain / 161 encrypted; 9/9 doc anchors ok |
| `python3 zion.py build . -o .improve/artifacts/verify-imp063` | exit 0 — 134 buildings / 21 districts, 5.5 MB source, 9.1 MB city, 5.29 s total |
| `cmp viewer/js/main.js .improve/artifacts/verify-imp063/js/main.js` | **byte-identical** — the city ships the fixed renderer |
| `node tools/verify_city.mjs --city .improve/artifacts/verify-imp063 --out .improve/artifacts/shots-imp063` | exit 0 — 15 states, `statesRed` 0, `screenshotsMissing` 0, `selfTest` 153/153 `ok=true`, `selfTestRed` 0, `consoleErrors` 0, `pageErrors` 0 |
| my `measure.mjs` @1280x900 / @390x844 | 7 legend headings, 53 entries, 0 errors, both |
| my `measure.mjs` on HEAD-`main.js` copy @1280x900 / @390x844 | 18 legend headings, 53 entries, 0 errors, both |
| my `anchored.mjs` pairs, 6 pairs | 4 byte-identical, 2 differ (the `Structure` anchors only) |

**Baseline PNG comparison.** `REPO_PROFILE.md:83` warns that four baseline PNGs
are byte-identical, and the four I was asked about (`27-legend-row-expanded`,
`32-legend-row-open`, `02-guide-read-tab`, `06-guide-health-tab`) are from an
older tree (109 buildings / 20 districts / 77,979 logical lines vs today's 134 /
21 / 88,331), so a pixel diff would be meaningless. Compared structurally:

- **`32-legend-row-open.png`** — baseline: orientation → `COLOUR BUILDINGS BY` →
  `SIZE & SHAPE` with `height` expanded (`ALWAYS` badge, the "Height grows with
  the square root of logical lines…" description) → `Footprint`, `Floors`,
  `Lit windows` → `GROUND` → `District area`, `Roads`. **After: identical
  structure, and byte-identical in my anchored pair** (`a-size-and-shape-open`).
  The first 11 rows were never affected — they were already group-contiguous.
- **`27-legend-row-expanded.png`** — same conclusion; the panel top is unchanged.
- **`02-guide-read-tab.png`** — Read tab at rest; only the mid-list repetitions
  differ.
- **`06-guide-health-tab.png`** — the Health *tab* does not read
  `manifest.legend` at all (verified: no `manifest.legend` reference in the
  health-tab path), so it is untouched by construction.

**Legibility.** Confirmed by inspection of my own captures at both viewports.
Desktop: `HEALTH` heads one contiguous run of 14 rows; `STRUCTURE` one run of 14;
no intervening heading, no duplicate. Mobile (390x844): the legend renders as a
single column, rows wrap to two lines where needed (`No imports + untouched
6 months → boarded up`, `TODO / FIXME / HACK in comments → potholes`), counts
stay right-aligned, `OFF` rows keep their greyed treatment, and the `ALWAYS` /
`OFF` badges are intact. Nothing is clipped or overlapping.

---

## 7. The `LEGEND_SPEC` blind-reason analysis, independently verified

**Mechanism — confirmed real.** `analyzer/emit.py:1582-1605`, `_blind_notes`:

```python
1594:    for entry_id, _label, _unit, _group, _description in LEGEND_SPEC:
1596:        if enable_map.get(entry_id, True): continue
1598:        for flag in BLIND_REASON_FLAGS.get(entry_id, ()):
1599:            reason = reasons.get(flag)
1600:            if reason and reason not in spent:   # first row wins
1601:                note = reason; spent.add(reason); break
```

Order *is* load-bearing in the code. `analyzer/emit.py:1808`
(`build_manifest`) walks `LEGEND_SPEC` in order to write `manifest.legend`.

**Consequence — I re-derived it and the implementer is right.** I recomputed the
owning row for every flag with more than one row, under `LEGEND_SPEC` order and
under a stable first-sighting group sort:

| flag | rows | owner as declared | owner under a group sort | |
|---|---|---|---|---|
| `age` | `new_construction`, `timeline` | `new_construction` | `new_construction` | same |
| `authorship` | `author_tint`, `sole_tenant`, `experts` | `author_tint` | `author_tint` | same |
| `churn` | `churn`, `heat` | `churn` | `churn` | same |
| `coupling` | `skybridges`, `district_coupling` | `skybridges` | `skybridges` | same |
| `defects` | `bugprone`, `defects`, `reverts` | `bugprone` | `bugprone` | same |
| `imports` | `orphans`, `cycles`, `imports`, `instability`, `cohesion`, `violations`, `impact`, `main_sequence`, `import_depth`, `plan_flows` | `orphans` | `orphans` | same |

**0 of 6 move.** Exactly as claimed. The mechanism is true; the "reading-flow
order" *intent* and the implied live constraint were both overstated in the
partial edit's docstring, and replacing it was the right call.

**Is the renderer-layer choice clearly correct? Yes, on four independent
grounds:**

1. **`FEATURES.md:285` says so** — "the viewer's loop must not depend on the order
   of an array it does not own."
2. **The order is a published contract.** `emit.py:1808` writes it into *every*
   `city.json`. `tests/test_emit.py:1215-1231` pins all 53 ids **in declared
   order** in a test whose docstring says "a viewer working in parallel reads
   these ids, so a rename here is a breaking change, not a fix." A group sort
   moves 21 of those 53 positions and fails that test.
3. **`LEGEND_SPEC` is append-only by design.** Rows 0-31 are the seven groups in
   a clean order; rows 32-52 (`codeowners` … `timeline`) each carry their own
   group and were appended as signals landed. Enforcing contiguity would mean
   inserting into the middle forever.
4. **The renderer change makes the blind-reason question moot entirely**, because
   `_blind_notes` runs before serialization and never sees the DOM.

**Would re-sorting `LEGEND_SPEC` have broken a published contract? Yes** — the
`city.json` row order, the pinned 53-id test, and the `spent`-first-wins decision
at `emit.py:1600`. None of which the renderer-layer fix touches.

---

## 8. Discipline

`git status --porcelain` → exactly three paths: `M tests/test_emit.py`,
`M viewer/js/main.js`, `?? .improve/reports/impl-IMP-063.md`. No commit, no
push, no branch.

| file | verdict |
|---|---|
| `viewer/js/main.js` | **required** — the fix. +62/−34 raw, **+35/−7** whitespace-insensitive. One new helper plus the loop restructure. |
| `tests/test_emit.py` | **required** — the spec names this file. +141 lines, one new class, no edits to existing tests. |
| `.improve/reports/impl-IMP-063.md` | **required** — the report. |

**Clean:** no `console.log`/`debugger`/`TODO`/`FIXME`/`XXX`/bare `print(`/`pdb`
anywhere in the diff. No secrets. No mass reformatting — `git diff -w` collapses
the `main.js` change to 35/7 lines, which proves the rest is indentation the new
nesting required and nothing more. `analyzer/`, `vendor/`, `out/` and
`viewer/index.html` untouched. `vendor/three.module.js` still vendored (no CDN,
no npm, no `node_modules` in the tree). All four baseline PNGs still at their
Oct 1 mtimes — **no pre-existing artifact was modified**.

**`.improve/artifacts/`:** the implementer wrote `verify-imp063/` and
`shots-imp063/`. `REPO_PROFILE.md:34` ("All generated output goes under
`.improve/artifacts/`") and the existing `verify-imp{001,031,032,033,061,062}` /
`shots-imp{…}` convention both sanction this; `:111`'s "read artifacts only" is
in tension with `:34`, and the per-item convention resolves it. Report §7's
wording — "No writes into `vendor/`, `out/`, or any existing `.improve/artifacts/`
file" — is precise and true: new directories, no existing file touched. It also
declares the two pre-existing files it found (`legend-count-pre.json`,
`pre-desktop-*.png`, 2 Oct, from the aborted run) and read rather than overwrote
them. I checked that file: it records **20 headings / 9 distinct / 53 rows**,
which matches my own before-measurement exactly. Good provenance hygiene.

**IMP-016 — confirmed reported, not fixed.** Report §8 names
`tests/test_third_layer.py:337-348`
`test_no_layer_descriptions_still_complete_the_design_law` as vacuous because
`emit.LEGEND_SPEC_NO_LAYER` is an empty `frozenset()` (`emit.py:307`), so the
loop `continue`s on every one of the 53 rows and asserts nothing. I verified
both halves. Correctly scoped out of this item.

---

## 9. Hard rules

| rule | status |
|---|---|
| three.js stays **vendored**, offline | **held** — `vendor/three.module.js` untouched, `git status vendor/` clean, no npm/CDN/bundler, `node_modules` absent from the tree |
| stdlib-only Python in tests | **held** — `tests/test_emit.py` imports only `base64 json os random subprocess unittest`, `support`, `analyzer.emit`, `analyzer.walk`. New code adds no import |
| Python 3.9 | **held** — the interpreter here *is* 3.9.6; suite green |
| `city.json` plaintext-safe under `--encrypt` | **held (unaffected)** — the diff changes no emitter, serializer, crypto or vault path; `selftest --check` exercises the encrypted city (161 checks) and passes |
| `INDEX_COLUMNS` / `FLAG_*` / `SIGNALS` append-only, bit 31 reserved | **held (unaffected)** — `analyzer/` is untouched; no column, flag or signal added, removed, renamed or renumbered |
| height is logical source lines, never bytes-on-disk | **held** — no analyzer change. The `unit: spec.unit \|\| entry.unit` line (`main.js:669`) is HEAD code, merely re-indented, and still renders `height` as `loc` / "Logical source lines -> building height"; confirmed in my 1280x900 capture |
| `.improve/artifacts/baseline/` read-only | **held** — all four named PNGs unchanged |

---

## 10. Observations (none blocking)

1. **`viewer/js/inspector.js:543-549` carries the identical defective idiom.**
   `let group = null; … if (name !== group) { … el('dt', { className:
   'insp-signgroup' … }) }` over the same `manifest.legend`. This is the *only*
   other occurrence in the tree (`grep -n "let group = null" viewer/js/*.js` →
   one hit; `"!== group"` → one hit). It would have been a real, user-visible
   sibling defect… except I traced its only enclosing export,
   `buildTextDigest` (`inspector.js:392`), and **nothing in the tree calls it** —
   no viewer module, no harness, no Python. I confirmed in the browser that
   `detail.html?b=0` builds 26 `<dt>` and **zero** `.insp-signgroup`. So it is
   dead code, correctly out of scope, and no regression. Worth one line in
   `.improve/FEATURE_IMPROVEMENTS.md` when the dead export is next touched, so
   nobody "fixes" one copy and misses the other. The implementer's consumer audit
   (§4) does not mention `inspector.js` at all — that is the one real gap in an
   otherwise thorough audit.
2. **`.g-group` vs `.guide-group`.** `FEATURES.md:285` names a class that does not
   exist. Correctly flagged in report §8. `FEATURES.md` should be corrected.
3. **`FEATURES.md:281` says "57-row list"; it is 53.** Pre-existing spec
   arithmetic error. Not this item's problem, but every future reader of the
   item will be misled.
4. **`Health` and `Structure` now head 14 rows each.** A long block under one
   heading. No rule in the repo caps a group size, the rows are individually
   switchable and expandable, and the alternative (splitting) reintroduces the
   defect. Correct to leave; the implementer flagged it for a second opinion in
   report §9 and I agree with leaving it.
5. **`FEATURES.md` status for IMP-063 is still `TODO`.** Defensible: no commit
   was made, and the immediately preceding item (IMP-062, committed as `d8c649d`)
   also left its own status `TODO`. The commit that lands this should flip it to
   `DONE`, per `REPO_PROFILE.md:66`.

---

## 11. Findings summary

**PASS.** Criteria 1 and 2 met (with the documented `.g-group` spec typo and the
`Set`-would-mislabel design note both handled better than the letter of the
spec). The implementer's re-judgement of the aborted edit was **sound and
correctly evidenced** — the three constructs the brief called scope creep are
committed HEAD code, provable from `d8c649d:viewer/js/main.js` and from
`git diff -w` (35/7). The blind-reason claim is **true as mechanism, 0 of 6 as a
live constraint** — independently reproduced. The browser run reproduces exactly
(18 → 7 headings, 53 → 53 entries, 0 console errors at both viewports, 4 of 6
anchored pairs byte-identical). Discipline is clean. All hard rules hold.

The one substantive gap is **test strength**: 3 of 4 new tests cannot fail on the
defect, and neither can `tools/verify_city.mjs`, whose `02-legend-rows` state says
nothing about headings. The spec itself asked for "Python test only", so this is
correctly a **follow-up item**, not a defect in this change — and the harness to
host it already exists.

No blocking issues.