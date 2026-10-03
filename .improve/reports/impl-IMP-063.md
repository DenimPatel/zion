# IMP-063 — Give the legend exactly one heading per group

**Status:** IMPLEMENTED. Renderer layer. Exactly 7 group headings, 53 legend
entries, nothing dropped, duplicated or reordered inside a group. `LEGEND_SPEC`
untouched. No commit, no push.

---

## 1. The partial edit: revised, not kept and not reverted

The brief's premise was that the aborted edit "introduced `disabledReason`
usage, a `spec.unit || entry.unit` fallback ... and `entry.enabled === false`
handling". **That is not what happened, and it is worth being exact about it
because it changes the review.**

```
$ git diff --stat viewer/js/main.js
 viewer/js/main.js | 96 +++++++++++++++++++++++++++++-------------
 1 file changed, 62 insertions(+), 34 deletions(-)

$ git diff -w --ignore-blank-lines --stat viewer/js/main.js
 viewer/js/main.js | 42 +++++++++++++++++++++++++++++++++------
 1 file changed, 35 insertions(+), 7 deletions(-)
```

Whitespace-insensitive, the edit is **35 added and 7 removed lines**, all of it
the heading logic and one new helper. `git show HEAD:viewer/js/main.js`
(lines 618-649) confirms `disabled = entry.enabled === false`,
`disabledReason(entry.id)` and `unit: spec.unit || entry.unit` are **committed
HEAD code**; the edit only re-indented them one level when it wrapped the body in
the group loop. `git log -S` puts them in generation-one commits, all of them
predating this improvement programme (`6943287`, `chore(improve): initial
improvement backlog`):

```
$ git log --oneline --reverse -S"disabledReason" -- viewer/js/main.js
8e3164e City Guide, explaining inspector, road hierarchy and health props   (2026-09-23)
$ git log --oneline --reverse -S"unit: spec.unit || entry.unit" -- viewer/js/main.js
8dd0ffa bulk visual improvements                                          (2026-09-30)
$ git log --oneline --reverse -S"entry.enabled === false" -- viewer/js/main.js
696f5a4 improved visualization
8e3164e City Guide, explaining inspector, road hierarchy and health props
ca6db55 continued improvements
```

So there is nothing to revert there, and no scope creep to adjudicate: those
three behaviours are pre-existing, user-visible, already covered by the viewer's
own `legend-and-degenerations-agree` self-test check (`main.js:7219-7269`), and
untouched by this item. **A `unit` precedence change is a real, separate change
to what the legend displays — it needs its own item, its own justification and
its own tests, and it is not this one.**

**What I kept.** The approach and the helper body. `groupLegendRows`
(`main.js:612-639`) is a correct, stable bucketing pass: groups in first-sighting
order, rows appended in arrival order, and the pre-existing
`entry.group || 'Signals'` fallback preserved. It cannot drop, duplicate or
reorder a row inside a group. I re-derived that from scratch before deciding.

**What I replaced.** The docstring, and only the docstring — it made a claim I
had to check and overstated what I found (§3), and it quoted three counts
("53 rows fall into 18 runs over 7 groups") that nothing in the suite pinned, so
they would rot on the next legend row. Two of the three (`53`, `7`) are pinned by
tests now; the third is a diagnostic, not an invariant, so it is gone from the
comment rather than pinned. It also called `LEGEND_SPEC` a "reading-flow order
the emitter also uses to decide which row owns a blind reason", which asserts
an intent ("reading-flow") I cannot evidence and a consequence that does not
currently bite.

---

## 2. The layer: renderer, proved

Four independent reasons, three of them from the repo itself.

1. **The binding spec says so.** `FEATURES.md:285` — "*`analyzer/emit.py` is not
   re-sorted — the viewer's loop must not depend on the order of an array it does
   not own*", and in the same bullet: "*the heading is emitted on a first
   sighting (a `Set`, or one grouping pass over `manifest.legend`)*".

2. **`LEGEND_SPEC` order is published, and pinned as a contract.**
   `analyzer/emit.py:1808` walks it to write `manifest.legend`, so re-sorting
   changes the row order of **every** `city.json`. Worse, the order is *deliberately
   pinned by an existing test*: `tests/test_emit.py:1217`
   `test_legend_ids_are_unchanged` asserts the exact 53-id list **in declared
   order**. A group sort moves 21 of those ids and fails that test — i.e. the
   repo already treats display order as a contract, not an accident.

3. **The array is not actually group-sorted, and looks append-built.** Rows 0-31
   are the 7 groups in a clean order (Size & shape 4, Ground 3, Construction &
   time 4, People 2, Civic 6, Health 8, Structure 5). Rows 32-52 — `codeowners`,
   `experts`, `delta`, `impact`, `bugprone`, `debt`, `codes`, `defects`,
   `reverts`, `hubs`, `import_depth`, `trend`, `hidden_coupling`, `clones`,
   `abstractness`, `teams`, `grades`, `plan_flows`, `timeline` — each carry their
   own group and sit after that clean block, which is what an append-only spec
   looks like once 19 signals have landed. A "group-contiguous" invariant on
   `LEGEND_SPEC` would mean inserting into the middle forever, against
   `docs/FEATURE_IMPROVEMENTS.md:1728`'s four-step append recipe and
   `CLAUDE.md:368`.

4. **The emitter does have an order-dependent decision** (§3), so the renderer
   reading the array without changing it is the conservative choice.

---

## 3. The blind-reason claim: mechanism TRUE, consequence REFUTED

The partial edit's docstring said the emitter "also uses `LEGEND_SPEC` order to
decide which row owns a blind reason". Two separate claims; they come out
differently.

**Mechanism — verified true.** `analyzer/emit.py:1584-1605`:

```python
def _blind_notes(enable_map, reasons):
    rows, spent = [], set()
    for entry_id, _label, _unit, _group, _description in LEGEND_SPEC:   # :1594
        if enable_map.get(entry_id, True):
            continue
        note = ""
        for flag in BLIND_REASON_FLAGS.get(entry_id, ()):
            reason = reasons.get(flag)
            if reason and reason not in spent:      # :1600  first row wins
                note = reason; spent.add(reason); break
        rows.append(f"{entry_id}: {note}" if note else entry_id)
```

`spent` is the whole mechanism: the **first** row in `LEGEND_SPEC` order that
owns a flag's reason states it, and later rows read as a bare id. Order is
load-bearing in the code.

**Consequence — not true today.** Six flags gate more than one row. I computed
the owning row under `LEGEND_SPEC` order and under a first-sighting group sort
for each, with one reason per flag:

| flag | rows (declared position) | owner as declared | owner under a group sort |
|---|---|---|---|
| `age` | `new_construction` 7, `timeline` 52 | `new_construction` | `new_construction` |
| `authorship` | `author_tint` 11, `sole_tenant` 12, `experts` 33 | `author_tint` | `author_tint` |
| `churn` | `churn` 8, `heat` 9 | `churn` | `churn` |
| `coupling` | `skybridges` 18, `district_coupling` 31 | `skybridges` | `skybridges` |
| `defects` | `bugprone` 38, `defects` 41, `reverts` 42 | `bugprone` | `bugprone` |
| `imports` | `orphans` 21, `cycles` 23, `imports` 27, `instability` 28, `cohesion` 29, `violations` 30, `impact` 35, `main_sequence` 36, `import_depth` 44, `plan_flows` 51 | `orphans` | `orphans` |

**0 of 6 would move.** Because each multi-row flag's rows are either all in one
group (order preserved by any group sort) or already ordered Health-before-
Structure, which is the same relative order the group sort produces. So the
coupling is real in the code and currently inert for this particular sort. The
docstring implied a live constraint; that was the one thing in the edit worth
correcting, and it is why the replacement docstring no longer leans on it.

---

## 4. Consumer audit

Every reader of `LEGEND_SPEC`, `LEGEND_KEYS` and `LEGEND_SPEC_NO_LAYER` in the
tree (docs excluded).

### `analyzer/emit.py::LEGEND_SPEC` (`emit.py:52`)

| site | what it does | order-sensitive? |
|---|---|---|
| `emit.py:1594` `_blind_notes` | walks the spec in order; `spent` (:1600) gives a reason to the first row that owns it | **yes** |
| `emit.py:1808` `build_manifest` | writes `manifest.legend` in this order into every `city.json` | **yes — published** |

No other module imports it. `viewer/js/main.js` never sees `LEGEND_SPEC` — it
reads `manifest.legend` (`main.js:646`) and looks ids up in `LEGEND_KEYS`
(`main.js:651`). `tools/verify_city.mjs` never reads it.

### `viewer/js/main.js::LEGEND_KEYS` (`main.js:187`)

`main.js:281` (`specFor`), `:309` (counted rows), `:651` (renderGuide),
`:6696` (`cohesion.query`), `:7017`/`:7041` (self-test probes), `:7148`,
`:7219-7269` (`legend-and-degenerations-agree`),
`:7273` ("always" badge count). Every one of these is keyed by **id**, so
grouping the rows in the DOM changes nothing for them.
`viewer/js/facets.js:87` names it in a comment only.

### `LEGEND_SPEC_NO_LAYER` (`emit.py:307`, empty `frozenset()`)

`tests/test_third_layer.py:316`, `:330`, `:334`, `:343`;
`tests/test_emit.py` does not read it; `viewer/js/city.js:154-156` names it in a
comment. **Unchanged and still disjoint** — this item adds, removes and renames
no legend id, so the design law in `CLAUDE.md:290-298` is untouched.

### Test readers

`tests/test_emit.py:23,1152,1186,1221,1261,1278,1290`;
`tests/test_architecture.py:695,707,752`;
`tests/test_third_layer.py:314,328,341`. All id-keyed except
`test_emit.py:1221` (the ordered 53-id list) and `test_emit.py:1290`
(manifest order == spec order), both of which this item leaves satisfied.

**Verdict: reordering `LEGEND_SPEC` would have been a data change with a
published-output blast radius, an order-pinning contract test, and an
order-dependent emitter decision downstream. Grouping in the renderer touches
none of that.**

---

## 5. Before / after

Measured two ways: in the emitted data, and in the rendered DOM of a real city
served over loopback and driven with headless Chromium at **1280x900** and
**390x844**.

| | before (`HEAD`'s `main.js`) | after |
|---|---|---|
| group headings rendered | **18** | **7** |
| distinct headings rendered | 9 (7 groups + `Forms` + `What was cut`) | 8 (7 + `Forms` + `What was cut`) |
| legend entries rendered | **53** | **53** |
| same rows as `manifest.legend` | yes | yes |
| every row under its own group's heading | yes | yes |
| each group's rows in the manifest's own order | yes | yes |
| console errors / page errors | 0 / 0 | 0 / 0 |

Rendered heading sequence, before:
`Size & shape, Ground, Construction & time, People, Civic, Health, Structure,
People, Construction & time, Structure, Health, Structure, Construction & time,
Structure, People, Health, Structure, Construction & time` — 18.

After: `Size & shape, Ground, Construction & time, People, Civic, Health,
Structure` — 7, in the order the manifest first names them.

Rows per heading, after (sums to 53): Size & shape 4, Ground 3,
Construction & time 7, People 5, Civic 6, Health 14, Structure 14. Before, the
same 53 rows were split 4/3/7/5/6/14/14/5/7/14/14/7/14/7/5/14/14/7 — the same
per-group totals, re-emitted 11 extra times as headings.

`Health` went from four separate places to one block of 14, which is the jump the
brief asked for.

---

## 6. Tests

Four tests in `tests/test_emit.py::LegendGroupHeadingTests`, the file the spec
names, on `TempRepoCase` and `support.py` helpers, stdlib only, Python 3.9.

1. `test_the_emitted_legend_carries_seven_groups_and_every_row_once` — builds a
   city, reads `manifest.legend`: 53 rows, no duplicates, no invented or dropped
   rows, every row names a group, and the seven-group fact is pinned as a literal
   (`FEATURES.md:286` asks for exactly this).
2. `test_the_viewer_prints_one_heading_per_group_and_none_per_run` — reads
   `renderGuide` and `groupLegendRows` out of `main.js`: exactly two
   `groupHeading(` call sites in `renderGuide` (the per-group one and the
   pre-existing `'Forms'`), the legend heading comes from the bucketing pass, no
   `let group`, no `!== group`, and the helper appends by heading in arrival order.
3. `test_the_rendered_legend_has_seven_headings_each_once_and_the_same_rows` —
   derives the rendered heading sequence from the built manifest's data: 7
   headings, each once, in first-sighting order, the same 53 ids (no drop, no
   duplicate), and each group's rows in the manifest's own order.
4. `test_a_bucketed_heading_holds_when_the_rows_are_not_group_contiguous` — the
   two ends `LEGEND_SPEC` happens not to reach: already-contiguous input (2
   headings, bucketing is a no-op) and maximally interleaved `A B A B A` (5 runs,
   2 headings, order preserved within each), plus a row with no group falling
   under `Signals` and not merging with a real one.

Tests 1, 3 and 4 assert **invariants**, so they hold whichever layer owns the
grouping — if someone later sorts `LEGEND_SPEC` instead, they stay green.
Test 2 is the one that is red on the defect: reverting `main.js` to `HEAD` and
re-running fails it with `AssertionError: 'groupLegendRows(' not found`, and the
other three pass (by design — they cannot render JS, so they are green before
and after and guard the fix from being done *wrong*).

---

## 7. Commands and results

| command | result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` (baseline, before my edits) | **OK**. `TestLoader().discover("tests", "test_*.py")` counts **503** collected on the unedited tree; no failures |
| `python3 -m unittest discover -s tests -p 'test_*.py'` (after) | **OK**, `Ran 507 tests in 130.2s` — 503 + 4, no pre-existing failure disturbed |
| `node --check viewer/js/main.js` | exit 0 |
| `python3 zion.py selftest --check` | exit 0; 157 distinct / 200 call sites / 153 plain city / 161 encrypted city; 9/9 documentation anchors ok |
| `python3 zion.py build . -o .improve/artifacts/verify-imp063` | exit 0; 133 buildings in 21 districts, 5.5 MB source, 9.1 MB city, 5.79 s analyse / 5.94 s total. `cmp viewer/js/main.js .improve/artifacts/verify-imp063/js/main.js` → **byte-identical** |
| `node tools/verify_city.mjs --city .improve/artifacts/verify-imp063 --out .improve/artifacts/shots-imp063` | exit 0 — **15 states, `statesRed` 0, `screenshotsMissing` 0, `selfTest` `153/153 complete=true ok=true`, `selfTestRed` 0, `consoleErrors` 0, `pageErrors` 0** |
| `git status --porcelain` | `M tests/test_emit.py`, `M viewer/js/main.js` only. No commit, no push. No writes into `vendor/`, `out/`, or any existing `.improve/artifacts/` file |

### Browser measurement

Driver (outside the repo, in the temp dir): `legend_headings.mjs` and
`anchored.mjs`, same Chromium install and launch flags
(`--no-sandbox --enable-unsafe-swiftshader --use-gl=angle --use-angle=swiftshader`)
that `tools/verify_city.mjs` uses, via
`@playwright/mcp`'s bundled `playwright`. No `node_modules` in this repo.

The "before" city is a **copy** of the built city with `HEAD`'s `main.js`
substituted; `.improve/artifacts/verify-imp063` was never modified.

Two of the anchored pairs are **byte-identical before and after** — `cmp`
returns 0, no pixel differs:

```
cmp shots-before/imp063-before-legend-size-and-shape-open-1280x900.png \
    shots-imp063/imp063-after-legend-size-and-shape-open-1280x900.png   # identical
cmp shots-before/imp063-before-legend-forms-1280x900.png \
    shots-imp063/imp063-after-legend-forms-1280x900.png                 # identical
```

The third pair — the `Structure` anchor, which is where the defect lives — is
the only one that differs, and only by the headings between the rows.

Screenshots — `.improve/artifacts/shots-imp063/`:

| file | what it shows |
|---|---|
| `imp063-after-legend-structure-1280x900.png` | **the fix**: STRUCTURE, 14 contiguous rows, no intervening heading |
| `imp063-after-legend-forms-1280x900.png` | the foot of the legend: Structure ends, then FORMS |
| `imp063-after-legend-size-and-shape-open-1280x900.png` | top of the legend with `height` expanded — the state baseline `32-legend-row-open.png` captures |
| `imp063-legend-390x844.png`, `imp063-legend-scrolled-390x844.png` | mobile: People → Civic → Health, one heading each |
| `imp063-legend-{1280x900,390x844}.png` | the panel as it opens |
| `imp063-legend-expanded-*.png`, `imp063-legend-foot-*.png` | extra states |

Before shots, in the temp dir: `imp063-before-legend-structure-1280x900.png`
shows the defect directly — STRUCTURE, then **PEOPLE**, then **CONSTRUCTION &
TIME**, then **STRUCTURE** again, all within one group. The
`*-legend-size-and-shape-open-*` pair brackets the region above the change and
the `*-legend-forms-*` pair the region below it; both are byte-identical before
and after, so the difference is confined to the middle of the list.

### Baseline PNG comparison

`27-legend-row-expanded.png`, `32-legend-row-open.png`, `02-guide-read-tab.png`,
`06-guide-health-tab.png` in `.improve/artifacts/baseline/` are from a much
older tree (109 buildings / 20 districts / 77,979 logical lines vs today's
133 / 21 / 88,031), so a pixel diff is meaningless. Compared structurally:

- **`32-legend-row-open.png`** — baseline top of the Read tab: orientation, then
  `COLOUR BUILDINGS BY`, then `SIZE & SHAPE` with `height` expanded, then `GROUND`.
  After: orientation, then `SIZE & SHAPE` with `height` expanded, then `GROUND`.
  **Identical structure** — the first 32 rows were never affected, because they
  were already group-contiguous. The `height` row's expanded description, the
  `ALWAYS` badges and the counts (`1 of 1`, `34 of 34`, `0`, `2 of 2`) are
  unchanged.
- **`27-legend-row-expanded.png`** — same panel, same conclusion.
- **`02-guide-read-tab.png`** — Read tab at rest; only the mid-list repetitions
  differ, and the Health tab (`06`) does not read `manifest.legend` at all, so it
  is untouched by construction. The harness's own states cover both.
- The single visible difference, everywhere below the first group boundary, is
  the repetitions being gone.

---

## 8. Related item, not fixed here

**IMP-016** exists for this and is untouched:
`tests/test_third_layer.py:337-348`
`test_no_layer_descriptions_still_complete_the_design_law` guards "every legend
entry states a reason" — but it `continue`s on every entry because
`emit.LEGEND_SPEC_NO_LAYER` is an empty `frozenset()` (`emit.py:307`), so the
loop body never runs. It asserts nothing over the 53 rows that do exist. Reported,
not fixed: it is another item's scope.

The single visible difference, everywhere below the first group boundary, is
the repetitions being gone.

`FEATURES.md:285` also names the heading's class `.g-group`; the real class is
`.guide-group` (`main.js:490`, styled at `viewer/css/hud.css:211`). The tests use
the real name. Harmless, but the spec's selector would have matched nothing.

---

## 9. Uncertain

- **3 of the 4 new tests are green before and after the fix.** A Python test
  cannot execute JavaScript, so the rendered count is pinned two ways that are
  each one link short of the DOM: source shape (test 2, red on the defect) and
  the grouping algorithm applied to the emitted data (tests 1/3/4). The real
  rendered count is what §5's Chromium run measured, and it is not in the
  automated suite. Closing that gap would mean a `check()` in `runSelfTest`,
  which would move the 153/153 total that `selftest --check` and
  `README.md`/`CLAUDE.md` gate — out of scope here.
- **`.improve/artifacts/shots-imp063/` already contained two files from the
  aborted run** (`legend-count-pre.json`, `pre-desktop-1280x900-guide-bottom.png`,
  2 Oct) when I started. I left them alone and wrote only `imp063-*` and the
  harness's own `NN-*.png` beside them. I read `legend-count-pre.json`: it
  independently records 20 headings / 9 distinct / 53 rows for the pre-fix state,
  which matches my own before-measurement.
- **The seven-group order is first-sighting, not alphabetical.** `Ground` before
  `Construction & time` reads as odd, but it is the order `LEGEND_SPEC` names
  them and the order the first 32 rows already use; changing it would be a
  design decision this item does not make.
- **`Health` and `Structure` now head 14 rows each**, which is a long block under
  one heading. No rule in the repo caps a group's row count, and the rows are
  individually switchable and expandable, so I left it — but it is the one
  reader-visible consequence of contiguity worth a second opinion.