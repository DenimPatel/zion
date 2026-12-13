# Zion — the feature backlog (generation two)

**Date:** 2026-09-30 · **Supersedes:** `docs/FEATURE_IMPROVEMENTS.md` for everything that is not already shipped · **Baseline** (before the improvement programme, and still the right description of generation one): `python3 -m unittest discover -s tests -p 'test_*.py'` = **307 tests, all green, ~89 s**; the in-page self-test = **117/117, `complete=true`, `ok=true`** on a plain build of this repository; `LEGEND_SPEC` = 52 rows, `FLAG_*` = 31 bits, `FLAG2_*` = 3 bits, `INDEX_COLUMNS` = 33 of which the first 21 are frozen. *(historical snapshot, 2026-09-30, generation one)*

**As of this revision** (the programme's own outcome, re-derived from the tree):
**902 tests in 28 modules**, all green; the in-page self-test = **159 steps on a
plain city and 168 with `&rawkey=`**, `complete=true`, `ok=true`; `LEGEND_SPEC` =
**53** rows (the `import_depth` row landed), `FLAG_*` = 31 bits, `FLAG2_*` =
3 bits, `INDEX_COLUMNS` = **34** of which the first 21 are frozen (`zombie` and
`ageImpact` were appended). The self-test figures are gated by
`python3 zion.py selftest --check`; the contract figures are not gated by
anything, so read them from `analyzer/emit.py` rather than from this line.

This is **generation two** of the backlog. Generation one is `docs/FEATURE_IMPROVEMENTS.md`: its 80 `done (wave N)` items are the shipped history and are not re-listed here, and its 82 `todo`, 5 `blocked` and 8 `partial` items are **not** re-listed here either — except where a `Z-2xx`/`Z-3xx` item below supersedes one, in which case the new item carries a **Supersedes** line naming the generation-one id it replaces. A generation-one item with no successor here is still open work; this file does not close it. **This file holds 133 items**, grouped into seven tracks:

| track | title | items | ids |
|---|---|---|---|
| T1 | Correctness & honesty | 18 | Z-200 … Z-217 |
| T2 | Analysis signals & depth | 21 | Z-218 … Z-238 |
| T3 | Parsers & language coverage | 16 | Z-239 … Z-254 |
| T4 | Performance, memory & scale | 16 | Z-255 … Z-270 |
| T5 | City form, 3D storytelling & ground plan | 22 | Z-271 … Z-292 |
| T6 | Finding, comparing, teaching, HUD & accessibility | 20 | Z-293 … Z-312 |
| T7 | Emit contract, CLI, docs, tests & CI | 20 | Z-313 … Z-332 |
| | **total** | **133** | |

## Where this stands

These 133 items are a **specification**, not a claim of delivery. Each one names, in its
**Acceptance** field, the exact test method or `check()` a reader can go and run. Status here was
**derived from that evidence**, not remembered: an item is marked `done` only when the test or check
its own Acceptance names is present in the tree, and the item says which one.

| | items | |
|---|---|---|
| `done` — its named acceptance is present in the tree | **41** | Z-201, Z-205, Z-207–Z-210, Z-212–Z-213, Z-218–Z-221, Z-223–Z-225, Z-227, Z-233, Z-235, Z-236, Z-240, Z-246–Z-247, Z-250, Z-254–Z-256, Z-271, Z-273, Z-290, Z-295, Z-297, Z-313–Z-316, Z-318–Z-320, Z-324–Z-326 |
| `todo` | **92** | the rest |

**That table is a floor, not a total, and the direction of the error is known.** An item is credited only
when the test or `check()` *its own Acceptance names* exists. Several owners wrote better tests under
different names — the `architecture` wave, for instance, landed Z-222, Z-226, Z-228, Z-229, Z-237 and
Z-238 with 25 tests in a new `tests/test_architecture.py`, none of which is the name those items'
Acceptance fields predicted. So the real number of items that have been worked on is higher than 40, and
I have left the rest at `todo` rather than claim work I cannot point at by name. **A `todo` here means
"this item's stated acceptance is not in the tree", which is not the same as "not attempted".**

Two measured numbers behind it. The suite went from **307 tests to 902**, and the in-page self-test
from **117 to 159** steps, both green — 557 and 40 more than the baseline, which is the honest
measure of how much of this landed. And of the self-test checks and Python tests this file names as
acceptance across all 133 items, a large majority **do not exist yet**.

Two items were landed *against* their stated Acceptance, on purpose, and both deviations are the right
call:

- **Z-228** asked for the districts it names to appear in `flags.notes`. `flags.notes` is a **plaintext**
  list in `city.json`, so a note naming a path leaks that path out of a locked city. The names went on
  the data for `emit` to intern instead, with a test that builds an encrypted city and reads every file
  in it. The encryption invariant is a `CLAUDE.md` key invariant with a hard test; a prose acceptance
  does not outrank it.
- **Z-230** has no fix available from the module that owns the defect: `import_depth` has a lens, a
  query word, a column and an inspector line, and no legend row, and both files that could add one were
  owned elsewhere. The item's deliverable is the check that pins the gap so it cannot be forgotten, and
  the exact row text is written out in the owner's report. That test is green before *and* after, by
  construction, and is marked as such rather than dressed up as a fail-then-pass.

Nothing here was committed. Every change is in the working tree.

### The programme's outcome, and the six findings worth keeping

| | before | after |
|---|---|---|
| Python tests | 307 in 16 modules | **902 in 28 modules**, all green |
| in-page self-test steps (plain city) | 117 | **159** (`complete=true`, `ok=true`) |
| `LEGEND_SPEC` rows | 52 | **53** (`import_depth`) |
| `INDEX_COLUMNS` | 33 | **34** (`zombie`, `ageImpact` appended; the first 21 still frozen) |
| files changed | — | **48**, +13,606 / −1,032 |
| `viewer/css/hud.css` | 1,361 lines, one `@media` | **1,666 lines**, two — a `max-width: 900px` breakpoint beside reduced-motion |

Six findings, each with where it lives, because they are the ones a reader
cannot get from the diff and would otherwise have to rediscover:

1. **A bare brace count is not a function boundary, and a wrong derived number is
   worse than no number.** `zion.py::_brace_span` has to skip strings, comments,
   template literals and their `${…}` interpolations, and has to treat a `/`
   after a character that cannot end an expression as a regex — because
   `runSelfTest` contains detail strings with braces in them and one focus-ring
   check matching `/[^;}]/i`. Counting naively closed the span hundreds of lines
   early and dropped the last checks from the total, which is how the tree ended
   up with the same figure stated four times in three incompatible ways.
   `analyzer`-side: `zion.py:477`; the documented rule: `CLAUDE.md:80`.
2. **`metrics.py` swallows per-file parse errors, so a broken parser looks like a
   thin repository.** A `NameError` raised inside `analyzer/parse/python_ast.py`
   produced no error anywhere; it surfaced as `flags.imports` False and empty
   `raw_imports` for every `.py` file, and a peer's test then failed with a
   message about import cycles. The same class of failure happened twice in the
   same programme with a module-scope constant referenced before it was defined.
   A population that is wrong because a *parse failed* is a different bug from
   one that is wrong because a filter differs, and only the second is visible.
3. **`city.json` is plaintext in both builds, so "it's just a note" is a leak.**
   `flags.notes` is a clear-text list, which is why **Z-228** went on the data
   for `emit` to intern rather than straight into the note list; the encryption
   invariant outranks a prose acceptance. The same rule now applies to any
   legend row, flag or note that would name repository text. See
   `analyzer/emit.py` on the string table and `CLAUDE.md` on `ext.bin` being the
   one deliberate exception with a reason attached.
4. **A silent truncation is a measurement, so `dropped: null` is a value.**
   `analyzer/emit.py` documents that `dropped === null` means the cap was
   applied and the size of the tail is *not known*, and
   `viewer/js/main.js::renderCapsAudit` is forbidden from printing it as `0 cut`.
   The audit also always renders its "What was cut" group, because an empty audit
   ("nothing was cut") is a fact and a group that only appears when it has
   something in it cannot be told apart from one that failed to load. That closed
   the analyzer half of Z-200 and Z-201 and the viewer half of Z-271; what is
   still open is Z-200's named `check('caps-disclosure-rendered')`, because the
   group landed in the guide list without a check under that name.
5. **A red state and a slow machine are different findings, and a screenshot is
   not a verdict.** `tools/verify_city.mjs` runs every state under a deadline so
   a hang becomes a red with a reason, treats `window.zion` never appearing
   within `--boot-budget` as *machine load, not a broken city*, and reports a
   missing screenshot in `summary.screenshotsMissing` instead of folding it into
   `ok`. A green run that silently did not take a picture is the failure this
   prevents.
6. **Two views of one city drift unless the shared values have one owner.** The
   minimap used to carry its own copy of the selection amber, the five grade
   hexes, the camera blue, the panel background and the plan arrow's bend;
   `viewer/js/selection.js::MAP_STYLE` now owns them, and the two the stylesheet
   owns (`gradeClass`, `panelProperty`) are named there and read from the sheet
   at paint time rather than copied into JavaScript. The lens colour is the other
   half of the same rule and is still `city.js::lensColour` alone, reached through
   the minimap's `colourOf`. Z-307's own acceptance names
   `check('minimap-shares-the-overlay-colours')`, which is **not** in the tree —
   the map is checked from five other angles (`minimap-drawn`,
   `minimap-lens-follows`, `minimap-projection-complete`, `minimap-click-flies`,
   `minimap-click-plan`), so the rule leaves Z-307 at `todo` even though the
   table exists. That is the floor working as intended, in the uncomfortable
   direction.

### Three honest caveats about the `done` column

- **Seven items' acceptance names a module the test is not in any more.** The
  tests moved during the programme (`test_insights.py` absorbed most of the
  signal assertions; `test_core.py` took two of `test_gitmeta.py`'s; one clone
  test moved from `test_trade_and_clones.py` to `test_parsers.py`), so the
  derivation below matches on the **test method name**, not on the
  `tests/<module>.py::` prefix the item's Acceptance text still carries. Z-218,
  Z-221, Z-224, Z-225, Z-227, Z-236, Z-250, Z-255 and Z-256 are affected. The
  Acceptance lines are left as written rather than silently repointed; the
  `tests/test_*.py::` prefix in an item is a claim about where the evidence was
  expected to land, not a permanent address.
- **Three `done` items landed only part of what they name.** Z-218's
  `test_district_coupling_reports_its_own_tail`, Z-271's
  `test_a_truncated_layer_says_what_it_cut_and_in_what_order` and Z-315's
  `check('caps-card')` are not in the tree; each of those three items has its
  *other* named artefact present and passing. The rule credits an item on the
  evidence it can point at, so they stay `done` — and the missing halves are
  named here rather than left for the next reader to discover.
- **Z-211 was delivered by a mechanism, not by the test it names.** Its
  acceptance asks for `test_the_documented_self_test_total_is_the_tree_s_total` in
  `tests/test_golden.py`; what shipped is `python3 zion.py selftest --check`,
  which does the same job more usefully (it exits 1 and names the file and line
  to edit, and it runs without a browser). It therefore stays `todo` under this
  file's rule, and the honest reading is that the *problem* is closed and the
  *named evidence* is not.

---

## §0 How to use this file

### The design law

> A visualization only belongs here if it completes the sentence "X looks like Y because Z" with a real Z drawn from repository data. Nothing is decoration. Degenerate data must not look broken: a signal whose data is too degenerate is removed from the legend with a human-readable reason, never drawn as a one-entry scale.

Every item below is judged against that sentence.

### Status legend

| Status | Meaning |
|---|---|
| `todo` | specified, not started. The default for every item in this file. |
| `doing` | in flight. §3 assumes at most one `doing` per single-owner file. |
| `done` | shipped **and** covered by a test or a self-test check. |
| `blocked` | specified but waiting on a named predecessor (`blocked on Z-NNN`). |
| `declined` | rejected; the reason is recorded with the item, not here. |

`done` means both halves: the change is in the tree **and** something fails if it regresses. A change with no named test method and no named `check('…')` is not `done`, whatever the diff looks like.

### The fields

| field | what it tells you |
|---|---|
| **Deepens** | the reader's question — the thing a colleague would ask you about this repository. |
| **Analogy** | the city form that answers it, or `HUD-only` / `CLI-only` / `Tests-only` / `Docs-only`. |
| **Where** | the load-bearing `file:line`, verified against this tree. **An item whose *Where* cannot be verified is not finished** — re-verify it before picking it up. |
| **Contract** | `none`, or the exact emit-contract surface the item touches (§5): a `LEGEND_SPEC` row id, a flag bit, an `INDEX_COLUMNS` entry, a manifest key, a query word. |
| **Size** | S ≤ 1 h · M ≤ 1 d · L > 1 d. |
| **Risk** | `none`, or the `CLAUDE.md` invariant at risk, quoted in the item's own words. |
| **Supersedes** | a `Z-NNN` id from generation one that this item replaces (comma-separated where one item closes several), or `—`. |
| **Acceptance** | the exact named test method in a named `tests/test_*.py` module, or the exact named `check('…')` in `viewer/js/main.js::runSelfTest`. |
| **Status** | `todo`. |

**Merged items.** Seven defects were filed more than once — nine ids in all, because two of them (`manifest.caps` has no reader, and `DERIVED` shadows the flag bits) were each filed three times. No item was deleted: both ids are kept, the later one carries a `> Merged with Z-NNN` line naming the canonical id, and the merged id executes inside its canonical item's wave (§3.3). The canonical ids are Z-200, Z-211, Z-214, Z-216, Z-217, Z-271 and Z-288.

---

## §1 Where the project stands

> **This table is the pre-programme snapshot**, written to show which item
> attacks which subsystem, and it is left as written on purpose — a table whose
> job is "what is weak here" reads wrong the moment half of it is fixed. The
> contract numbers in it have moved and the current ones are: `LEGEND_SPEC`
> **53** rows, `FLAG_*` **31** bits, `FLAG2_*` **3** bits, `INDEX_COLUMNS`
> **34**, `RepoFlags` **24 bool gates (25 fields incl. `notes: list`)**. Read them from `analyzer/emit.py` and
> `analyzer/metrics.py`; only the self-test totals are gated, by
> `python3 zion.py selftest --check`.

**Depth rubric.** **1** = one number on a surface · **2** = solid geometry or UI · **3** = deep, derived, or contract-enforced.

| subsystem | depth | what it is today | the one weakness a `Z-2xx`/`Z-3xx` item fixes |
|---|---|---|---|
| analyzer pipeline (`zion.py` → `analyzer/`) | 3 | `walk.py` → `gitmeta.py` → `metrics.py` (→ `health`, `owners`, `testmap`, `deps`, `clones`) → `layout.py` (→ `architecture`) → `history.py` + `crypto.py` → `emit.py`, with `report.py` as the text twin | the build spends its seconds on six stages it cannot name, and builds its manifest twice — Z-264, Z-262 |
| walk | 2 | one `git ls-files -z --cached --others --exclude-standard` subprocess, `.gitignore` delegated, `--include-noise` → ruins | `--max-buildings` cuts to the first N paths by sort order and never says which rule — Z-317 |
| gitmeta | 3 | one `git log --numstat` pass → authorship, churn, recency, co-change coupling, fix/revert subjects | an `ls-tree` that fails is reported as "no tracked files", and seven caps cut with no count — Z-212, Z-201 |
| parse (`analyzer/parse/`) | 2 | real Python AST, notebook cells, brace-depth heuristic, markup headings, streamed tabular rows | ten registered code languages and eleven tree-shaped formats reach no parser at all; the brace scanner loses every floor after one unmasked brace — Z-241, Z-242, Z-246 |
| metrics | 2 | per-file metrics, parse confidence, content weight (`log2(bytes)`) | two debt counters with two sort keys and one vendored filter — Z-207 |
| degeneration rules | 3 | 24 bool gates (25 fields) `RepoFlags` + human-readable notes; legend entries removed with a reason, never faked | six of the thirty-eight "why is this row blind" keywords can never match any note the analyzer writes — Z-216, Z-316 |
| health signals | 3 | bus factor, knowledge risk, hotspots, oversized, orphans, cycles (iterative Tarjan), exact blast radius (SCC + int bitsets), bug-prone, defect-prone, trend, hubs, import depth | "top 5 %" is computed three ways against three populations; the red `sole_tenant` flag can fire with nothing beneath it — Z-210, Z-225, Z-229 |
| architecture (Ca/Ce/I, A/D, zones, coupling, codes) | 3 | per-folder fan-in/out, instability, abstractness, distance, zone of pain, folder matrix, layering violations, `.zion/rules.json` codes, hidden coupling, coordination cost | four import graphs, four eligibility filters, one word "imports" — Z-209 |
| owners / CODEOWNERS | 3 | recency-weighted experts (180-day half-life), gitignore-semantics rules, drift = named people who did not write the file | the folder-level Gini is computed and read by nobody, and the author-share list is capped at five with no remainder — Z-205, Z-232, Z-223 |
| testmap | 2 | links by resolved import and same-language name stem; `is_braced` per definition | a floor counts as tested when any three-letter word in the test's text contains its name — Z-231 |
| deps / harbour | 3 | unresolved imports minus stdlib, bare JS/TS specifiers, declared vs undeclared vs unused | forty crates on the quay beside a manifest that says `total: 60` — Z-224 |
| clones | 3 | winnowed k-gram fingerprints, inverted-index pairing, ranked then cut at `MAX_PAIRS` | one keyword table fingerprints every language, so a copied block can differ from itself across a language boundary — Z-250, Z-204 |
| history / delta | 3 | `summary.json` per build (HMAC-keyed under `--encrypt`), delta against the last build, `--compare REV` via `git archive` | a corrupt baseline is indistinguishable from an absent one, and the delta reads `SIGNALS` with a `list.index` scan — Z-213, Z-260 |
| crypto | 3 | AES-256-GCM + PBKDF2 310k, `ZIONENC1` framing, hand-written cipher pinned to NIST vectors | the reader is told "every name, path and source body is ciphertext", which the always-plaintext `ext.bin` makes false — Z-312 |
| layout | 3 | district depth by in-band count; nested treemap over the folder tree; City Hall plaza reserved before placement | `region.level` is a `plinthTop` contract, so a district's risk cannot be expressed on the ground — Z-292 |
| emit contract | 3 | 53 `LEGEND_SPEC` rows, 31 `FLAG_*` bits + 3 `FLAG2_*`, 34 `INDEX_COLUMNS`, 35 manifest keys | `manifest.caps` is written on every build and read by nobody; eight further lists cut with no word at all — Z-200, Z-201 |
| viewer instancing | 3 | one `InstancedMesh` per archetype per LOD tier; draw calls bounded by the feature set, not the building count | any one switch rebuilds the whole city — 390 lines, 32 prop clusters, both tiers — Z-265 |
| LOD | 3 | near tier painted massing, far tier a plain box, `refreshResident` re-ranks on camera travel | one global `MAX_DETAILED = 6000` and one global radius, with no on-screen sign that a neighbourhood was demoted — Z-290, Z-272, Z-291 |
| facades | 3 | windows per fragment from the building's own parsed floor count; grime, weathering, lit windows documented | one `storeys` float per building, so a row cannot say tested or branchy — Z-281 |
| interiors | 3 | built on enter, destroyed on leave, max 2 cached, source sliced by byte offset | a fixed 34 × 26 × 6.4 room for every building, and a 300-floor file silently shows fourteen — Z-286 |
| props | 3 | 32 instanced clusters (cranes, beacons, barriers, kerbs, masts, plates, pins, tags, notices) | fifteen separate 2 000-instance budgets and an anonymous `60000` road-marking literal — Z-202, Z-271 |
| lenses | 3 | 19 lenses in 5 optgroups, banded in `LENS_BANDS`, one lens across guide and filter | four lenses hand-write their gradient in a CSS string beside the lerp it describes — Z-273, Z-284 |
| selection overlays | 3 | import lines, co-change rings, blast-radius flood map, hidden-coupling and clone arcs, district/region arcs — for the selection only | `impact`/`impactFolders` ship on every record and are read only as prose — Z-278, Z-279 |
| inspector | 3 | 9 building sections, 6 district sections, 2 region sections; "explains rather than lists" | the same number printed three times in three words; a hook read but never wired; an uncapped marker list — Z-301, Z-303, Z-304 |
| tour | 3 | closed spline, dwell = leg time, district highlight, pause/skip/progress | captions are a ladder of auto-derived counts and can never name a file — Z-305 |
| minimap | 3 | manifest-drawn, lens-tinted through `city.js::lensColour`, click/drag/zoom, grades, notes, view cone | its own copy of the selection colour, and a `_size()` that reallocates the canvas from inside a read — Z-307, Z-308 |
| palette (Ctrl+K) | 2 | fuzzy go-to over every district and every `index.json` row | every `open()` rebuilds and re-lowercases the whole candidate list, and scores it per keystroke — Z-270, Z-309 |
| query language | 3 | 14 colon keys, 28 numeric words, six derived words, 31 `FLAG_BITS` + 3 `FLAG_BITS2` words, one resolved alias, `OR`/`|`, quoting, negation; help generated from `HELP` | `DERIVED` is consulted before `flagBit`, so `is:debt` and `is:zombie` reach a column and not their bit — Z-217, Z-293, Z-297 |
| notes / views | 3 | localStorage notes with 3D pins and JSON export; URL-hash saved views | notes are per-file only, and an imported key of `__proto__` sets the prototype instead of writing a note — Z-310 |
| HUD / accessibility | 2 | tablist, four modal surfaces, `aria-live`, `prefers-reduced-motion`, focus-visible, minimap keyboard | the whole report lives in one `<canvas>` with no role, no accessible name and no text digest, so assistive technology reaches the guide, the inspector and the palette but never the city — Z-311. **Since fixed:** the canvas has `role="img"`, an `aria-label` and a visually-hidden description, the focus ring is blanket, there is a `max-width: 900px` breakpoint, and six checks pin it |
| self-test harness | 3 | `check()` steps, `ZION_SELFTEST {…}` in `<pre id="selftest">`, `bounded()`, `selfTestProgress.complete`, `stoppedAt` | the harness's own failure modes are untested, and the documented total is stated four times in three incompatible ways — Z-327, Z-211, Z-331 |
| CLI | 2 | `stats`, `build`, `serve`, `report`, `bench generate`; `--fail-on` | `bench run` is advertised and does not exist; `build` and `serve` default to two different directories; `serve` ignores the build's exit code — Z-325, Z-319, Z-318, Z-321. **Since fixed:** `bench` takes `generate` only, `build` and `serve` share `cache_dir_for`, and `selftest` is a sixth subcommand |
| tests | 3 | 307 stdlib tests in 16 modules, ~89 s, all green | `stats`, `serve`, `bench`, `--baseline FILE` and the `--encrypt` branches have no test at all — Z-324, Z-325, Z-326. **Since fixed:** 902 tests in 28 modules |
| docs | 2 | README, CLAUDE.md, `docs/FEATURE_IMPROVEMENTS.md`, `docs/VISUALIZATION_ROADMAP.md`, `bench/results.md`, `vendor/PROVENANCE.md` | the published counts and line references do not match the tree, and nothing checks them — Z-211, Z-331, Z-332. **Partly fixed:** the self-test figures are now gated by `zion.py selftest --check`; the rest of the counts are not |
| CI | 1 | one workflow, `pages-vllm.yml`, which builds a demo city and deploys it | no test job, no self-test job, no mirror job, no lint, no matrix — Z-330 |

---

## §2 The 133 items

### T1 — Correctness & honesty

Two sources of truth disagree, five caps fire silently, four fields are written and read by nobody, and eleven documentation claims contradict the tree. Nothing in this track adds a feature; everything in it stops the tool from asserting something it does not know.

### Z-200 — `manifest.caps` is written, tested, and read by nobody
- **Deepens:** The analyzer measured 3,400 co-change pairs and drew 1,200 — where does the city tell me it threw the other 2,200 away?
- **Analogy:** The surveyor's book records every plot that was cut from the plan, and the plan is pinned up anyway. Half a transparency apparatus, correctly built, aimed at a reader who never opens it.
- **Where:** `analyzer/emit.py:1559` `"caps": _caps(analysis, measured_caps)` — the manifest key, built every build · `analyzer/emit.py:785` `CAP_ORDER = ("bridges", "imports", "removed", "pairs", "oversized")` with a 23-line comment at `emit.py:763-784` promising the reader "1,200 of 3,400" · `analyzer/emit.py:816` `_caps` — the producer, reading five fields through `_required` · `viewer/js/main.js:913` `const blind = (brief && brief.blind) || []` — `renderBlindCard` reads `orientation.blind` and nothing reads `manifest.caps` · `viewer/js/detail.js:103` `const blind = (orientation && orientation.blind) || []` — `blindSpots`, the other reader, same key · `tests/test_emit.py:1086` `return {row["id"]: row for row in result.manifest["caps"]}` — the only consumer in the tree, and it is a test.
- **Contract:** `none` — the key already exists and its shape is fixed; this adds a reader, not a key.
- **Size:** M (≤1d)
- **Risk:** none — a new card in the same panel as `#blind-card`; `orientation.blind` must keep its own meaning ("a signal this history cannot support") and `manifest.caps` its own ("a list that was cut"), and the two must not be merged into one sentence.
- **Acceptance:** a named new `check('caps-disclosure-rendered', …)` in `viewer/js/main.js::runSelfTest` that builds a city whose caps bit, asserts `#caps-card` is visible, and asserts its text carries the `kept` and `dropped` numbers from `manifest.caps[0]` and not a hard-coded total.
- **Status:** `todo`

### Z-201 — Eight capped lists are not in `CAP_ORDER`, so they cut with no word at all
- **Deepens:** Which of the numbers in this city are complete, and which are the top of a longer list I cannot see?
- **Analogy:** Eight district survey stakes pulled before the plan was drawn, with nothing on the drawing to say the ground beyond them was never measured.
- **Where:** `analyzer/emit.py:785` `CAP_ORDER` — five ids, the complete disclosure vocabulary · `analyzer/gitmeta.py:279` `if len(index.coupling) < MAX_COUPLING_PAIRS:` — past 200,000 co-change pairs the pairs are simply not recorded and the number dropped is never counted, so `hidden_coupling`, `arch.coupling` and every co-change ring are computed from a silently partial dict · `analyzer/gitmeta.py:33` `MAX_COUPLING_PAIRS = 200_000` — the constant, with no `RepoAnalysis` field to record what it dropped · `analyzer/architecture.py:391` `ranked[:MAX_DISTRICT_COUPLING]` (12 folder pairs) and `analyzer/architecture.py:425` `found[:MAX_HIDDEN_PAIRS]` (200) and `analyzer/architecture.py:430` `len(record.hidden_coupling) < MAX_HIDDEN_PER_FILE` (8 per file) — three more cuts with no count · `analyzer/clones.py:250` `if len(record.clone_of) < MAX_PARTNERS:` — a file with 30 twins is drawn with 8 arcs and `clone_pairs_truncated` (`clones.py:254`) counts only the *pair* cap, not this one · `analyzer/deps.py:447` `for p in ranked[:MAX_PACKAGES]` — 40 of however many packages were imported · `analyzer/testmap.py:216` `record.tested_floors = [fl.name for fl in tested[:FLOOR_LIMIT]]` — 20 floors, dropped with no count.
- **Contract:** `new ids in manifest.caps` (additive, appended to `CAP_ORDER`) + one new `RepoAnalysis` integer per dropped count, read through `emit._required` (`emit.py:788`) rather than `getattr(..., default)`.
- **Size:** L (>1d)
- **Risk:** `manifest.caps` is additive and an absent id must keep meaning "this list is complete" (`emit.py:772-777`) — a cap that never bit must contribute no row, or the one positive statement the schema makes becomes a lie. `gitmeta` currently has no `RepoAnalysis` to write to, so `MAX_COUPLING_PAIRS` needs a counter threaded through `read_git_index` into `metrics.analyze`.
- **Acceptance:** a named new `test_every_capped_list_is_named` in `tests/test_emit.py::CapDisclosureTests` that walks a table of `{constant, module, producer}` and asserts each one's id is either in `emit.CAP_ORDER` or in a new `NEVER_BITTES` set, and that a fixture with a co-change dict over the cap emits a `coupling` row whose `dropped` equals the measured shortfall.
- **Status:** `done` — acceptance present: test test_every_capped_list_is_named — its named acceptance is present: test test_every_capped_list_is_named
- **Supersedes:** Z-062

### Z-202 — The viewer's prop budget is fifteen budgets, and the road markings have an anonymous 60,000
> **Merged with Z-271** — Z-271 is canonical: the same defect (fifteen independent 2 000-instance budgets, no disclosure) filed once as a viewer-honesty item and once as a city-form item. Z-202's road-marking half — naming the anonymous `60000` literal — is the only part Z-271 does not already carry.
- **Deepens:** Why is that one street the only one without a centre line, and why are there only two thousand pothole rings?
- **Analogy:** A city where the paving crew's budget is written on fifteen separate slips stapled to fifteen different buildings, and the road-marking truck simply ran out halfway down the avenue.
- **Where:** `viewer/js/city.js:129` `const MAX_HEALTH_PROPS = 2000;` — one number, applied independently at **fifteen** sites (`city.js:1585, 1610, 1628, 1652, 1689, 1721, 1751, 1776, 1802, 1837, 1872, 1899, 2428, 2451, 2471`), so the true prop ceiling is ~30,000 instances and no single number states it · `viewer/js/city.js:1686` `_addPlotProps(candidates, name, geometryFor, corner, scaleOf = null)` — the shared helper that *looks* like one budget and is not, since each caller slices before it is called · `viewer/js/city.js:1721` `candidates.slice(0, MAX_HEALTH_PROPS * 2)` — one caller quietly spends double, so the constant is not even the unit it is named for · `viewer/js/city.js:2699` `const marks = [...dashes, ...edges].slice(0, 60000);` — a bare literal, not a named constant, with no note of what it drops · `viewer/js/city.js:2707` `new THREE.InstancedMesh(plane.clone(), material, marks.length)` — the mesh is built from the *sliced* list, so the markings a wide city lost are simply absent geometry.
- **Contract:** `none` — no manifest key and no legend row; the fix is one `PROP_BUDGET` table with a stated per-cluster share, a named `MAX_ROAD_MARKS`, and a `stats`-level line in the HUD's own overlay text (not `manifest.caps`, which is the analyzer's).
- **Size:** M (≤1d)
- **Risk:** `A prop cluster that nothing qualifies for is not built` and `The draw-calls gate protects a property, not a number` — consolidating fifteen 2,000s into one budget is exactly the edit that would start creating empty clusters to prove a layer exists, or that would push the aggregate draw-call ceiling red for a legitimate storytelling layer.
- **Acceptance:** a named new `check('viewer-caps-are-disclosed', …)` in `viewer/js/main.js::runSelfTest` that flies to a synthetic city large enough for both caps to bite, reads the disclosed cap text out of the DOM, and asserts it names the kept count and the cluster the cut came from rather than a hard-coded 2000.
- **Status:** `todo`

### Z-203 — The inspector states a cap as a measurement: "20 definitions are complex enough to be worth a test"
- **Deepens:** How many of this file's complicated definitions has no test? — and why does the inspector say 20 when the file has forty-five?
- **Analogy:** A lift with a 20-car capacity that signs itself "45 floors served", because the panel it prints was cut at 20 by a clerk who never told anyone.
- **Where:** `analyzer/testmap.py:216` `record.tested_floors = [fl.name for fl in tested[:FLOOR_LIMIT]]` and `analyzer/testmap.py:222` `record.untested_risky_floors = [fl.name for fl in risky[:FLOOR_LIMIT]]` — both lists are cut at 20 with no count kept · `analyzer/testmap.py:40` `FLOOR_LIMIT = 20` — the constant, whose comment says only "How many floors a building's list of tested (or untested risky) floors carries" · `viewer/js/inspector.js:1075` `` `${plural(riskyNames.size, 'definition is', 'definitions are')} complex enough to be worth a test and no linked test names them.` `` — `riskyNames` is the *capped* set (`inspector.js:1071`), so this sentence is a cap restated as a finding · `viewer/js/inspector.js:1078` `for (const floor of floors)` — the row loop iterates **every** floor, so a 45th untested floor is drawn with no `untested` mark, contradicting the sentence directly above it · `analyzer/emit.py:2024` `strings.add("|".join(fl.name for fl in record.floors[:INDEX_FLOOR_LIMIT] ...))` — a *second*, smaller cap (12) on a different list in the same record, so `symbol:` search sees fewer floors than the inspector marks.
- **Contract:** two additive integer keys in the per-building record `f/<id>.json` — `testedFloorsTruncated` and `untestedRiskyFloorsTruncated` — carrying the count the list dropped.
- **Size:** S (≤1h)
- **Risk:** none — no bit, no column, no geometry; `INDEX_COLUMNS` is untouched.
- **Acceptance:** a named new `test_the_inspectors_floor_count_is_not_a_cap` in `tests/test_trade_and_clones.py::FloorAttributionTests` that builds a source file with 45 braced floors and one test naming none of them, then asserts `len(record.untested_risky_floors) == 20` **and** `record.untested_risky_floors_truncated == 25`, so the number the inspector prints can be derived from the record rather than guessed.
- **Status:** `todo`

### Z-204 — `finalize_clones` is not idempotent: the second call reports no twins and leaves every twin link drawn
- **Deepens:** The city shows clone arcs between these buildings — where did that analysis go?
- **Analogy:** Every plot still wears its twin's name plate, but the surveyor has since declared that no two plots are alike.
- **Where:** `analyzer/clones.py:258-259` `for record in analysis.files: record.fingerprints = []` — the scratch pad is emptied on the way out · `analyzer/clones.py:253` `analysis.clones = pairs` and `analyzer/clones.py:256` `analysis.flags.clones = bool(pairs)` — on a second call `pairs` is empty, because the index at `clones.py:220-223` is built from fingerprints that no longer exist · `analyzer/clones.py:250-252` `record.clone_of.append(...)` / `record.is_clone = True` — the *links and the flag survive* the second call untouched, so the geometry and the count now disagree · `analyzer/emit.py:1028-1030` `_required(analysis, "clone_pairs_truncated", ...)` — the emitter reads the zero the second call wrote, and `manifest.caps` (per `emit.py:841-847`) then says nothing was truncated · `tests/test_trade_and_clones.py:291` `self.assertEqual(first.clone_pairs_truncated, second.clone_pairs_truncated)` — the existing determinism test builds a *fresh* city twice, so it never runs the finalizer twice over one analysis and cannot catch this.
- **Contract:** `none` — either guard the second call or make the function a pure function of its inputs and have the caller clear the marks; no key changes either way.
- **Size:** S (≤1h)
- **Risk:** none — but it must be fixed before Z-201 adds a `partners` cap row, because a cap's `kept`/`dropped` is meaningless if a second pass can zero it.
- **Acceptance:** a named new `test_finalize_clones_is_idempotent` in `tests/test_trade_and_clones.py::CloneCapTests` that calls `clones.finalize_clones(analysis)` twice on one analysis and asserts `analysis.clones`, `analysis.clone_pairs_truncated`, `analysis.flags.clones`, every `record.clone_of` and every `record.is_clone` are all equal after the second call.
- **Status:** `done` — landed as IMP-032: `finalize_clones` now clears the twin marks it owns before writing them and leaves `record.fingerprints` in place, so a second pass measures the same records and answers the same; the scratch pad is emptied by `clones.drop_fingerprints`, which `metrics.analyze` calls once the pass is over, so an emitted city is byte-for-byte what it was before. Acceptance present: test test_finalize_clones_is_idempotent — its named acceptance is present: test test_finalize_clones_is_idempotent

### Z-205 — Two folder roll-ups are computed on every build and never reach the district record
- **Deepens:** Is this folder's authorship concentrated or spread, and how much of its work gets taken back — per folder, not per file?
- **Analogy:** Two survey sheets, one for "how many cooks", one for "how often the roof comes off", both filled in at the district office and both left in the drawer under the counter.
- **Where:** `analyzer/owners.py:213-215` `analysis.folder_ownership_gini = {folder: ownership_gini(...)}` — a per-folder Gini over the same author lines, read only by `tests/test_people.py:210-215` · `analyzer/owners.py:228` `record.ownership_gini = ownership_gini([v for v in record.authors.values() if v > 0])` — the per-file half, which *does* ship as the `gini` index column (`analyzer/emit.py:1710`), so Z-026 landed the file and left the folder behind · `analyzer/metrics.py:817-828` `def district_revert_ratio(members) -> float:` — a folder revert ratio with a four-line docstring explaining why it is commit-weighted, called from nowhere (the live per-file ratio is `metrics.py:641`, rounded to 3 places against this function's 4) · `analyzer/emit.py:665` `"debt": sum(f.debt_markers for f in members if is_code_file(f))` — the `_district_extras` block where `revertRatio` belongs, and which already carries `fixCommits` beside it · `analyzer/emit.py:1865` `"revertRatio": record.revert_ratio` — the per-file value the `reverts` legend row (`emit.py:210`, `unit: "ratio"`) is drawn from, with no folder-level counterpart anywhere in `city.json`.
- **Contract:** two additive `districts[]` keys in `city.json` — `revertRatio` and `ownershipGini` — matching the per-file names already at `emit.py:1865` and the `gini` column at `emit.py:1710`.
- **Size:** M (≤1d)
- **Risk:** `INDEX_COLUMNS` and `FLAG_*` are append-only and the first 21 columns are frozen — neither new value may become a column or a bit; both are district-level, which is where `manyCooks` and `topShare` already live.
- **Acceptance:** a named new `test_a_folder_gini_reaches_the_district_record` in `tests/test_people.py::OwnershipGiniRepoTests` asserting `analysis.folder_ownership_gini["solo"] == 1.0` **and** that the same folder's emitted `districts[]` entry carries `ownershipGini == 1.0`.
- **Status:** `done` — acceptance present: test test_a_folder_gini_reaches_the_district_record — its named acceptance is present: test test_a_folder_gini_reaches_the_district_record

### Z-206 — Four fields are written on every build and read by nothing
- **Deepens:** Where does the analyzer keep the numbers it computes but never shows?
- **Analogy:** Four load-bearing services run daily into a log nobody has ever opened — the meter is still billed for the electricity.
- **Where:** `analyzer/parse/__init__.py:76` `debt_markers: int = 0` — the raw word count, assigned by `analyzer/parse/python_ast.py:252` and `analyzer/parse/brace.py:436` and then overwritten unconditionally by `analyzer/metrics.py:614` `record.debt_markers = len(result.debt)`, so no code path can ever read the parsers' value · `analyzer/parse/__init__.py:67` `import_alts: dict[str, str]`, populated at `analyzer/parse/python_ast.py:251` and read only by `tests/test_parsers.py:94` — a resolver it describes but the tree does not have · `analyzer/walk.py:121` `total_bytes: int = 0` set at `analyzer/walk.py:256` and read nowhere, because `analysis.total_bytes` (`analyzer/metrics.py:465`, accumulated at `metrics.py:647`) is a *different* field with the same name that `zion.py:106` and `emit.py:1489` do read · `viewer/js/tour.js:848` `this.flight = flight` — the fourth constructor argument (`tour.js:844`) stored on every `Tour` and never read again; `context.flight` in `main.js` is a different object entirely.
- **Contract:** `none` — four deletions and one signature change. If `import_alts` is kept instead, it must be named in `Contract` and reach a consumer.
- **Size:** S (≤1h)
- **Risk:** none — the invariant is that nothing is renamed, and `Z-001`'s decision to keep one debt field is honoured by deleting the parsers' copy rather than by adding an alias.
- **Acceptance:** a named new `test_no_field_is_written_and_never_read` in `tests/test_deeper.py::ContractTests` that walks `dataclasses.fields` of `analyzer.parse.ParseResult` and `analyzer.walk.WalkResult`, and for each field greps `analyzer/` and `viewer/js/` for a read (`.field` outside its own declaration) and fails listing any field that is only ever assigned.
- **Status:** `todo`

### Z-207 — Debt has two fields, two sort keys, and a vendored exclusion applied to only one of them
- **Deepens:** How many debt markers does this file carry, and does the report agree with the pothole ring?
- **Analogy:** The potholes are counted after the rain and the pothole *tag* is counted before it, and the contractor's note says the two are the same number — which is why a vendor's lane still has its tag on.
- **Where:** `analyzer/metrics.py:614` `record.debt_markers = len(result.debt)` and `analyzer/metrics.py:617` `record.debt = list(result.debt)` — two fields, by construction the same integer, yet four call sites still write them as if they could differ: `analyzer/health.py:281` `flags.debt = any(f.debt_markers or f.debt for f in code)` (an int `or` a list) · `analyzer/health.py:279-280` `if record.debt and is_vendored(record.rel): record.debt = []` — the vendored exclusion clears the **list** and leaves the **count**, so a vendored file is now a file with `debt_markers == 12` and `debt == []` · `analyzer/health.py:583` `"debt": top(lambda f: bool(f.debt_markers or f.debt), lambda f: (-f.debt_markers, f.rel))` — no vendored filter, sorted by the count that was never cleared · `analyzer/report.py:221-223` `{"path": f.rel, "markers": len(f.debt) or f.debt_markers, ...}` sorted by `-(len(f.debt) or f.debt_markers)` — a **third** precedence order for the same list, and the only one that can print `markers: 12` beside `first: ""` · `analyzer/emit.py:461` `sum(f.debt_markers for f in analysis.files if is_code_file(f))` — the manifest total, which *is* vendored-filtered, so `stats.totals.debt` and `review.debt` count different files.
- **Contract:** `none` — one canonical accessor and one vendored filter; `f.debt_markers` and `stats.totals.debt` keep their names and their values.
- **Risk:** `The analyzer's thresholds below are constants with a reason` is not touched, but the `debt` legend row's count changes for any repository with vendored TODOs, so `manifest.review.totals.debt` and the self-test's `query-third-layer` totals must move in the same PR.
- **Acceptance:** a named new `test_debt_is_one_field_one_filter_and_one_sort_key` in `tests/test_deeper.py::ParserSignalTests` that builds a repo with a vendored file carrying three comment-scoped markers and asserts the file's `debt_markers == 0`, that `report.build_report(...)["debt"]` and `health.review(...)["debt"]` contain the same paths in the same order, and that neither contains the vendored path.
- **Status:** `done` — acceptance present: test test_debt_is_one_field_one_filter_and_one_sort_key — its named acceptance is present: test test_debt_is_one_field_one_filter_and_one_sort_key

### Z-208 — "Decision points in one definition" has four definitions
- **Deepens:** Which of my files have one function that is too complicated — and why does `cx>15` match a file the cross-bracing never reaches?
- **Analogy:** Four surveyors with four different tapes, all measuring the same wall, and the number on the deed is the one the tape happened to be nearest.
- **Where:** `analyzer/architecture.py:90` `"max_cx": (lambda f: f.brace_complexity or f.max_complexity, "decision points in one definition")` — a building code under exactly that wording, reading `brace_complexity or max_complexity` · `analyzer/report.py:65` `"max_function_cx": ("decision points in one definition", lambda f: max(f.max_complexity, f.brace_complexity))` — the same wording, the same file's rules file, a *different* measure (and a genuinely different number whenever `brace_complexity` is non-zero and below `max_complexity`) · `analyzer/testmap.py:161-163` `record.brace_complexity = max((int(fl.complexity) for fl in record.floors if fl.kind in ("function", "method")), default=0)` — what `is_braced` and the cross-bracing use: functions and methods only · `analyzer/health.py:256` `record.max_complexity = max((int(fl.complexity) for fl in record.floors), default=0)` — over **every** floor, classes and headings included, and this is the value `analyzer/emit.py:2001` writes into the `cx` index column, so `facets.js`'s `cx>` / `complexity>` query (`viewer/js/facets.js:90`) measures the fourth thing while the geometry it selects measures the third.
- **Contract:** `none` — a ranking/measure change. `INDEX_COLUMNS` keeps `cx`, and `emit.py:1823` `maxComplexity` and `emit.py:1849` `braceComplexity` keep both keys, so the one definition has to be named in the emit contract rather than merged into one field.
- **Risk:** the design law's "X looks like Y because Z" — `architecture.CODE_LIMITS["max_cx"]` and `report.BUDGETS["max_function_cx"]` are read from the *same* `.zion/rules.json`, so picking one changes what a repository's own declared rule means; `LEGEND_SPEC`'s `complexity` description (`emit.py`, "top 5% … in the top 5% by logical lines") must be re-worded to whichever measure survives.
- **Acceptance:** a named new `test_one_measure_of_decision_points_in_one_definition` in `tests/test_third_layer.py::BuildingCodeTests` that builds a repo with one 40-decision-point class containing 3-decision-point methods, and asserts `CODE_LIMITS["max_cx"]` and `BUDGETS["max_function_cx"]` return the same value for it, that the value is the method figure (`is_braced` is a per-definition claim), and that the `cx` index cell for that row equals it.
- **Status:** `done` — acceptance present: test test_one_measure_of_decision_points_in_one_definition — its named acceptance is present: test test_one_measure_of_decision_points_in_one_definition

### Z-209 — Four import graphs, four different filters, one word "imports"
- **Deepens:** What does this file break when I change it — and why is a pair the cycle detector calls a cycle invisible to the blast-radius map?
- **Analogy:** Four maps of the same city, each drawn with a different ruler and each omitting a different quarter, all titled "the city".
- **Where:** `analyzer/health.py:290-294` `targets = {t for t in record.imports_resolved if not t.endswith("/__init__.py")}` — the graph behind `analysis.cycles` (`health.py:316`), `_finalize_depth`, and every import line in the viewer; no eligibility filter, so tests and vendored files are in it, and `__init__.py` targets are out · `analyzer/health.py:488-493` `targets = {t for t in record.imports_resolved if t != record.rel and t in by_rel}` — the graph behind `record.impact` and `impact_folders`; `_is_dependent`-filtered (so tests and vendored are out) and it **keeps** the `__init__.py` edges the cycle graph drops · `analyzer/architecture.py:311-319` `if not _eligible(record): continue` … `if other is None or not _eligible(other) or target.endswith("/__init__.py")` — the graph behind `arch.matrix`, `deps.ca`/`ce`, `instability`, the layering `violations` and the internal/cohesion count, with `_eligible` = no tests, no vendored · `analyzer/architecture.py:406-418` the hidden-coupling pass, which compares `path_b in a.imports_resolved` against the **raw** list — no `__init__.py` drop, no self-edge drop, no eligibility filter — so a pair can be called "hidden coupling" while the matrix at `architecture.py:328` records a real import edge between the same two districts.
- **Contract:** `none` — one graph builder, four filtered views of it. `deps.ca`/`ce`/`instability` and `manifest.dependencies` must not move.
- **Risk:** `districts[].edgesIn/edgesOut` and `ca`/`ce` are emitted adjacently and disagree by design with no note; consolidating the graphs must pick one eligibility rule and record which in a `flags.notes` line, or the plan view's arrows and the inspector's fan-in numbers will start contradicting each other visibly.
- **Acceptance:** a named new `test_one_import_graph_feeds_cycles_impact_and_ca_ce` in `tests/test_health.py::RepoSignalTests` that builds a repo with a `__init__.py` re-export cycle involving a test file, and asserts the cycle list, `record.impact`, `deps.ca` and `analysis.hidden_couplings` are all derived from one edge set whose membership the test prints on failure.
- **Status:** `done` — acceptance present: test test_one_import_graph_feeds_cycles_impact_and_ca_ce — its named acceptance is present: test test_one_import_graph_feeds_cycles_impact_and_ca_ce

### Z-210 — "Top 5%" is computed three ways against three different denominators
- **Deepens:** Is this file in the top 5% of the repository — and of *what*, exactly?
- **Analogy:** Three gates marked "top 5%", measuring three different populations, so the same street is inside one of them and outside the other two.
- **Where:** `analyzer/health.py:58` `HOTSPOT_FRACTION = 0.05` applied at `analyzer/health.py:268` `cutoff = max(1, round(len(code) * HOTSPOT_FRACTION))` — the denominator is `len(code)` but the ranking population is `scored` (`health.py:265-266`), which excludes every file whose hotspot score is exactly 0, so on a repository where 60% of code files score zero the "top 5%" is 5/40 = 12.5% of the files that were ranked · `analyzer/health.py:59` `OVERSIZED_PERCENTILE = 0.95` applied at `analyzer/health.py:248` `record.size_pct >= OVERSIZED_PERCENTILE` — a *percentile rank* from `health._rank` (`health.py:244`), where ties share the higher rank (`health.py:135-138`), so a repository of 400 identical files marks **all 400** oversized · `analyzer/health.py:66` `BUGPRONE_FRACTION = 0.05` applied at `analyzer/health.py:369` `cutoff = max(1, round(len(code) * BUGPRONE_FRACTION))` — a count cut again, over `ranked` rather than `code`, and with `max(1, …)` so a two-file repository still gets one bug-prone file · `analyzer/emit.py:110` "Striped barriers ring a hotspot: a file in the top 5% by commit frequency times size." and `analyzer/emit.py:113` "Buttresses brace a building too heavy for its frame: in the top 5% of the repository by logical lines" — the legend promises one number for three mechanisms.
- **Contract:** `LEGEND_SPEC.description` text for the `hotspots`, `oversized` and `bugprone` rows, to name which population each cut is a fraction of.
- **Size:** M (≤1d)
- **Risk:** `Degeneration rules in metrics.py must stay in sync with what layout.py/the viewer actually disable` — `flags.hotspots` and `FLAG_HOTSPOT` (bit 9) both move if the denominator changes, and `manifest.review.totals` is asserted by `main.js::runSelfTest`'s `query-third-layer` count and by `tests/test_emit.py`; change all three together, or do not change the cut at all and only say which population it is.
- **Acceptance:** a named new `test_top_five_percent_names_its_population` in `tests/test_health.py::PureFunctionTests` that builds three repos — one where 60% of code files score zero, one of 400 equal-sized files, and a two-file one — and asserts each legend row's `description` names the population its cut is a fraction of, and that the realised share on the first repo is reported rather than assumed.
- **Status:** `done` — acceptance present: test test_top_five_percent_names_its_population — its named acceptance is present: test test_top_five_percent_names_its_population

### Z-211 — The self-test total is stated four times in the tree in three incompatible ways, and the command meant to re-derive it does not
- **Deepens:** How many self-test steps does this repository actually run — and which of the four numbers in my own documentation should I believe?
- **Analogy:** Four plaques on the same gate giving four different years, and the plaque-setter's own tally sheet that adds up to something else.
- **Where:** `CLAUDE.md:41` "112 = 116 distinct `check()` names in `viewer/js/main.js::runSelfTest`, less the 8 `vault-*` names inside `if (encrypted)`, plus the raw `dom-probe` push, plus 3 `legend-<id>` steps" — all three inputs are stale: the tree has **121** distinct literal names, **9** of them `vault-*`, and the same formula then yields 116, not the 112 the line asserts · `CLAUDE.md:33` "117 results on a plain city" and `README.md:1051` "**117 results on a plain city**" — the two numbers that are right, and which `CLAUDE.md:41` contradicts on the same page · `README.md:1063-1064` "the harness declares **121 distinct `check()` names** across 126 call sites" — the names are right, the *call sites* are not: there are 162 `check(` occurrences, of which 33 have a newline between `(` and the quoted name · `README.md:1075-1077` the three commands offered "to count them without running a browser" — run as written they print **95**, **126** and **7**, because `grep -o "check('"` cannot match a quote that is not on the same line as the `(`; the prose's own 121 and 9 are therefore un-reproducible from the commands printed beneath them · `README.md:1221` "`createCityHall` in `viewer/js/city.js:3173`" — the function is at `viewer/js/city.js:3183` (the class reference on the line above, `viewer/js/tour.js:20`, is correct).
- **Contract:** `Docs-only` — README.md and CLAUDE.md prose; no key, no column, no bit.
- **Size:** S (≤1h)
- **Risk:** none — but the fix must be *derived*, not retyped: the acceptance test below is the deliverable, and it is the thing that stops the numbers rotting again.
- **Acceptance:** a named new `test_the_documented_self_test_total_is_the_tree_s_total` in `tests/test_golden.py::GoldenCityTests` that computes distinct `check('…')` names, the `vault-*` subset, and the `dom-probe` / `legend-*` pushes from `viewer/js/main.js` by the rule `README.md` states, then asserts every count quoted in `README.md` and `CLAUDE.md` equals the computed one, with a failure message that names the line to edit.
- **Status:** `todo`
- **Supersedes:** Z-158

### Z-212 — `gitmeta` never checks `ls-tree`'s exit status, so a revision that cannot be listed is reported as a repository with no tracked files
- **Deepens:** I asked for a delta against a revision — why does the report say this repository has no files in git?
- **Analogy:** The clerk's filing cabinet is on fire; the form he fills in says "this firm has never filed a document".
- **Where:** `analyzer/gitmeta.py:196-199` `tracked = (_run_git(root, ["ls-tree", "-r", "--name-only", rev]) if rev else _run_git(root, ["ls-files"]))` then `tracked_count = len([p for p in tracked.stdout.decode("utf-8", "replace").split("\n") if p])` — the `CompletedProcess` is used without ever reading `.returncode` or `.stderr`, and a failed call's `stdout` is empty · `analyzer/gitmeta.py:200-202` `if tracked_count == 0: index.reason = "no tracked files"; return index` — the empty stdout of a *failed* `ls-tree` is therefore reported as the positive claim "no tracked files" · `analyzer/gitmeta.py:217-219` `if proc.returncode != 0: index.reason = "git log failed"` — the sibling `git log` call two lines below *does* check, which is what makes the omission a bug rather than a house style · `analyzer/history.py:288-292` `resolve_revision` raises `ValueError(f"not a commit in this repository: {rev}")` for a bad rev — so the rev has already been proven to exist by the time `read_git_index` is called, which means an `ls-tree` failure is a *different* fault being reported as a repository fact · `zion.py:63` `old, sha = history.analyze_revision(args.repo, rev, args.include_noise, args.max_buildings)` and `zion.py:202-204` / `zion.py:254-256` the two `except ValueError` handlers that turn it into `return 2` — nothing between them can distinguish "the revision exists but could not be listed" from "this is not a git working tree".
- **Contract:** `none` — a new `GitIndex.reason` string is a diagnostic, not a manifest key; `meta.walker` and the `no git history` degeneration note are unchanged.
- **Size:** S (≤1h)
- **Risk:** `Degeneration rules in metrics.py must stay in sync` — the reason string is what `metrics.compute_flags` (`analyzer/metrics.py:499-501`) turns into the "No git history available" note, so the new reason must still route to the same note while naming the actual fault on stderr.
- **Acceptance:** a named new `test_a_failing_ls_tree_is_not_reported_as_no_tracked_files` in `tests/test_gitmeta.py::GitIndexTests` that calls `read_git_index(root, rev="HEAD")` in a repository whose `.git` is made unreadable to `ls-tree` (a stub `_run_git` returning `CompletedProcess(returncode=128, stdout=b"")`) and asserts `index.reason` is not `"no tracked files"` and names the failed command.
- **Status:** `done` — acceptance present: test test_a_failing_ls_tree_is_not_reported_as_no_tracked_files — its named acceptance is present: test test_a_failing_ls_tree_is_not_reported_as_no_tracked_files

### Z-213 — A corrupt `summary.json` is indistinguishable from no summary, and the manifest then claims nothing was cut
- **Deepens:** Why has my delta card gone empty, and why does the city now insist it measured everything?
- **Analogy:** The archive room is flooded; the front desk records "no records held" and stamps the plan "nothing omitted".
- **Where:** `analyzer/history.py:130-138` `load_summary` `except (OSError, ValueError): return None` — a truncated, half-written or hand-edited `summary.json` returns exactly what an absent one returns · `analyzer/history.py:148-150` `last = load_summary(os.path.join(out_dir, SUMMARY_FILE))` … `if last is None or last.get("root") != … : return None` — so `previous_baseline` cannot tell the reader "your baseline is unreadable", and `build_report`'s delta silently becomes `None` · `analyzer/history.py:161-172` `census` `except (OSError, ValueError): entries = []` — the same collapse, and `manifest.census` (`analyzer/emit.py:1552-1554`) then carries one entry, which the Health tab's sparklines read as a history that has only ever had one build · `analyzer/emit.py:1556-1559` `"caps": _caps(analysis, measured_caps)` whose comment states "an empty list is the positive claim that nothing was truncated" — so a corrupt summary produces a manifest that positively asserts completeness, the one claim the schema reserves for a list it knows is whole · `analyzer/emit.py:788-803` `_required` — the contrast that makes the omission sharp: a missing *dataclass field* raises loudly, a corrupt *file on disk* does not.
- **Contract:** `none` — a `flags.notes` line and a stderr warning. `manifest.census` and `manifest.caps` keep their shapes; a corrupt census keeps contributing one entry.
- **Size:** S (≤1h)
- **Risk:** `history.SIGNALS` is append-only and untouched; the fix must not turn a corrupt baseline into a *hard error*, because `serve` rebuilding into a half-written directory is a real state and the build should still succeed.
- **Acceptance:** a named new `test_a_corrupt_summary_is_not_the_same_thing_as_no_summary` in `tests/test_insights.py::HistoryTests` that writes a truncated `summary.json` into the output dir, rebuilds, and asserts (a) a note naming the unreadable baseline reaches `flags.notes` and stderr, (b) `manifest.caps` is still `[]` but the *note* says the baseline was unreadable, and (c) the same test with the file deleted produces no such note — so the two cases are distinguishable.
- **Status:** `done` — acceptance present: test test_a_corrupt_summary_is_not_the_same_thing_as_no_summary — its named acceptance is present: test test_a_corrupt_summary_is_not_the_same_thing_as_no_summary

### Z-214 — `build` with no `-o` writes to `$CWD/out` while `serve` reads the cache dir, and `serve` ignores the build's exit code
- **Deepens:** I ran `zion.py build` and then `zion.py serve` and got a blank page — which of the two directories did each of them use?
- **Analogy:** Two crews, one plan: the first tarmac the road outside the gate, the second open the gate and find the road is not there. Neither writes down where it worked.
- **Where:** `zion.py:188` `out_dir = args.output or os.path.join(os.getcwd(), "out")` — the default, which is the *current working directory*, not `cache_dir_for` · `zion.py:298` `out_dir = args.output or cache_dir_for(args.repo)` — `serve`'s default, a different directory computed from the repo path, so the two commands never meet unless the reader passes `-o` to both · `zion.py:35-42` `def cache_dir_for(root)` — the function `CLAUDE.md:281` names as the one output path, and the only one that keeps `zion.py build` from writing `out/` into the repository being analysed when it is run from inside it · `zion.py:313` `cmd_build(build_args)` — the return code is discarded, so `zion.py serve --compare BADREV` prints `error: --compare: …` (`zion.py:203`), returns 2 from `cmd_build`, and then serves a directory with no `city.json` and opens a browser on a 404 · `zion.py:300` `if args.no_rebuild or not os.path.exists(index):` — the existence test that only guards the *file*, never the *build*.
- **Contract:** `none` — no manifest key. The printed `output` line is the disclosure, and it must name the same directory `serve` will use.
- **Size:** S (≤1h)
- **Risk:** `analyzer/ must never write into the analyzed repo; output goes to -o DIR or the cache dir computed in zion.py::cache_dir_for` — this item is the change that makes `zion.py build` obey that invariant; `tests/test_insights.py:273-275` already asserts it, but only for a build that passed `-o`.
- **Acceptance:** a named new `test_build_without_o_writes_where_serve_reads` in `tests/test_insights.py::HistoryTests` that runs `zion.py build <repo>` with `ZION_CACHE` set and `cwd` set to a *third* directory, then asserts the build printed and wrote `cache_dir_for(repo)`, that `git status --porcelain` in the analysed repo is still empty, and that `serve --no-rebuild` on the same repo finds `city.json` there.
- **Status:** `todo`

### Z-215 — `--no-source` leaves every building pointing at an `f/<id>.src` that was never written
- **Deepens:** I built without source — why does every building still claim to have a source file, and why does walking into one fetch a 404?
- **Analogy:** Every plot's plaque names a deed, and the deed office closed for the day. The deeds were never filed; the plaques were still engraved.
- **Where:** `analyzer/emit.py:2386-2391` `if blob and options.include_source: writes.append((f"f/{index}.src", blob, …))` / `elif not blob: writes.append((f"f/{index}.src", b"", …))` — with `include_source` false and `blob` truthy **neither branch runs**, so the file is simply absent (the empty-file branch is for genuinely sourceless files, not for a withheld build) · `analyzer/emit.py:1890` `"source": f"f/{index}.src" if _includes_source(record) else ""` — the building record's pointer, and `analyzer/emit.py:2047-2048` `def _includes_source(record) -> bool: return not record.is_binary and record.size > 0` never consults `options.include_source`, so the pointer is written for every text file in a `--no-source` city · `analyzer/emit.py:1511` `"sourceMode": "full" if options.include_source else "none"` — the manifest already knows, and `grep -rn sourceMode viewer/ analyzer/ tests/` returns this one line: nothing reads it · `viewer/js/interior.js:118` `const blob = building.source ? await this.source.source(building) : ''` — the viewer believes the pointer and fetches, once per interior entered.
- **Contract:** `none` — the `f/<id>.json` `source` key becomes `""` under `--no-source`, which is the value it already uses for binary and zero-byte files, and `meta.sourceMode` is read to make that decision instead of being written for nobody.
- **Size:** S (≤1h)
- **Risk:** `Geometry must stay byte-identical between plain and encrypted builds` — untouched, since `source` is a path pointer in a JSON record and not geometry; `f/*.src` stays inside the encrypted scope (`analyzer/crypto.py:155`).
- **Acceptance:** a named new `test_no_source_leaves_no_dangling_src_pointer` in `tests/test_emit.py::EmitTests` that builds with `include_source=False` and asserts (a) every `f/*.json` record's `source` is `""`, (b) no `f/*.src` file exists in the output, and (c) a plain `include_source=True` build is byte-identical to today's output for the same repo.
- **Status:** `done` — landed as IMP-031: a `--no-source` city now writes no `f/<id>.src` at all and every `d/<id>.json` record carries `"source": ""`, so entering an interior no longer fetches a file that was never written. **`source` changes value for `--no-source` builds only** — a consumer that fetched `record.source` unconditionally must check it for a non-empty string first, which is what `viewer/js/interior.js` and `loader.js::source` already do; a full-source city is byte-identical to before. Acceptance present: test test_no_source_leaves_no_dangling_src_pointer
- **Supersedes:** Z-093

### Z-216 — Six of the thirty-eight "why this row is blind" keywords can never match any note the analyzer writes
- **Deepens:** This legend entry is greyed out and says nothing about why — what did the analyzer actually find?
- **Analogy:** The "unavailable" board at the station lists the closed line and no reason, because the reason it looks up is filed under a heading the notices are never filed under.
- **Where:** `analyzer/emit.py:1119-1158` `BLIND_REASON_KEYWORDS` — the 38-entry substring table, and the reader at `analyzer/emit.py:1201-1205` `note = next((n for n in flags.notes if keyword in n.lower()), "")` takes the **first** match and, finding none, writes the bare legend id: `complexity` → `"cross-bracing"`, `hubs` → `"hub"`, `hidden_coupling` → `"hidden"`, `clones` → `"clone"`, `abstractness` → `"abstract"`, `teams` → `"coordination"` are substrings of **no** string any of the twenty `flags.notes.append` sites in `analyzer/` can produce (`metrics.py:500,513,515,517,519,522,526,890,894`; `health.py:240,283,296,348,394`; `testmap.py:183,185`; `owners.py:248`; `deps.py:456`; `architecture.py:256`) · `analyzer/health.py:391-392` `if not flags.trend: return` / `analyzer/health.py:394-396` `flags.notes.append("Too little churn history for hotspots - the trend lens is live, …")` — the `trend` row's keyword `"trend lens"` lives in a note that is only ever appended when `flags.trend` is **True**, and `_enable_map` (`analyzer/emit.py:1000`) marks the row blind exactly when it is False, so that one is *conditionally* dead · `analyzer/architecture.py:250-256` the "No building codes declared" note — the one entry that works, and the shape the other thirty-seven should have: every `RepoFlags` field that can turn a legend row off owes `flags.notes` a sentence containing the keyword its `BLIND_REASON_KEYWORDS` entry names.
- **Contract:** `none` — `flags.notes` gains sentences; `manifest.orientation.blind` keeps its shape and its first-match-wins rule.
- **Size:** M (≤1d)
- **Risk:** `Degeneration rules in metrics.py must stay in sync with what layout.py/the viewer actually disable` — the fix is to make the *notes* match the table, not to relax the table, and `tests/test_emit.py::EnableMapTests` already pins the flag side of the correspondence.
- **Acceptance:** a named new `test_every_blind_reason_keyword_matches_a_real_note` in `tests/test_emit.py::EnableMapTests` that builds one repository per `RepoFlags` field, drives it off, and asserts that for every legend id `_enable_map` marks false, the `blind` string `emit._orientation` writes is longer than the bare id — i.e. a real reason was found — with the failing id and the unmatched keyword in the message.
- **Status:** `todo`

### Z-217 — `facets.js` tests a path prefix against the basename column, and its derived `is:` words shadow the flag bits
- **Deepens:** Why does no CI workflow ever appear in the special-files chip row, and does `is:debt` mean the bit or the column?
- **Analogy:** The lost-property desk matches each item against a list of first names, so nothing with a slash in it is ever found — and the same desk has a second, shadowing list that quietly answers first.
- **Where:** `viewer/js/facets.js:443-444` `const name = resolveString(row[col.name]).toLowerCase();` `if (SPECIAL_NAMES.has(name) || name.startsWith('.github/workflows/'))` — `col.name` is the `name` column, which `analyzer/emit.py:1994` fills with `record.name`, the **basename**, so a value can never contain a `/`; the sibling `path` column (`analyzer/emit.py:1999`, `record.rel`) is the one the prefix belongs on, and `SPECIAL_NAMES` (`viewer/js/facets.js:428-431`, ten basenames) is tested against the right column, which is why the bug is invisible · `viewer/js/facets.js:260-263` `if (key === 'is' && DERIVED[value]) { const { column, test } = DERIVED[value]; … }` — `DERIVED` is consulted **before** `flagBit(value)` at `viewer/js/facets.js:265`, so `viewer/js/facets.js:39` `debt: 1 << 24` (`FLAG_DEBT`) and `viewer/js/facets.js:59` `zombie: 1 << 0` (`FLAG2_ZOMBIE`) are unreachable through the query language: `is:debt` reads the numeric `debt` column and `is:zombie` the numeric `zombie` column · `viewer/js/facets.js:77-82` the six `DERIVED` entries, two of which (`debt`, `todo`) shadow a real bit and one of which (`zombie`) shadows a real `FLAG2` bit · `analyzer/emit.py:1668` `FLAG_DEBT = 1 << 24` and `analyzer/emit.py:1683` `FLAG2_ZOMBIE = 1 << 0` — the two bits that exist, are mirrored, and cannot be reached by the word a reader types.
- **Contract:** `none` — no new key, bit or column. `FLAG_BITS`/`FLAG_BITS2` are authoritative and keep their names; either `DERIVED` stops shadowing them or it is deleted and the numeric words are given their own prefix.
- **Size:** M (≤1d)
- **Risk:** `INDEX_COLUMNS` and `FLAG_*` are append-only and `is:codeviolation` is a resolved alias in `FLAG_ALIASES` — removing a `DERIVED` key changes what a saved query string means, so the shadowed spellings must keep matching the *same* set of rows; a `check()` that pins `is:debt` on a repo with and without the bit set is the guard.
- **Acceptance:** a named new `check('every-is-word-reaches-a-bit-or-a-column', …)` in `viewer/js/main.js::runSelfTest` that, for each key in `facets.js::DERIVED` and `facets.js::FLAG_BITS2`, asserts `context.col[DERIVED[k].column]` is defined for the shipped `index.json` and that the word's result set equals the bit's result set where both exist — failing loudly for `debt` and `zombie` until one of the two is retired.
- **Status:** `todo`

### T2 — Analysis signals & depth

Numbers the analyzer already has enough of to compute but does not, computes and never ranks, or cuts to length without saying so. Every item here is a disagreement between a legend sentence and the number behind it.

### Z-218 — A list that was cut to length should say how much it lost
- **Deepens:** The Health tab says there are 15 hotspots, 12 coupled folder pairs and 20 tested floors — how many are there really, and what did the cap throw away?
- **Analogy:** A shortlist with a brass rail across it at the fifteenth entry, and no sign saying the rail is there.
- **Where:** `analyzer/health.py:63` `REVIEW_LIMIT = 15`, applied by `top()` at `analyzer/health.py:561` to seventeen lists in `review()` and never reported back · `analyzer/architecture.py:79` `MAX_DISTRICT_COUPLING = 12`, cut at `analyzer/architecture.py:391` with no count — this repository has 735 raw co-change pairs and the manifest presents 12 as the answer · `analyzer/testmap.py:40` `FLOOR_LIMIT = 20`, slicing both floor lists at `analyzer/testmap.py:216` and `analyzer/testmap.py:222` with no "and N more" · `analyzer/clones.py:250` the `MAX_PARTNERS` cut that drops the partner while `analyzer/clones.py:252` still sets `is_clone` for the file · `analyzer/emit.py:1028` the existing `pairsTruncated` disclosure, the one cap that already tells the truth, and the pattern the other four should copy
- **Contract:** `manifest.review` gains `truncated` (a `{list: droppedCount}` map) beside the existing id-lists, and `manifest.clones` gains `partnersTruncated`; both keys mirror the shape `pairsTruncated` already uses.
- **Size:** M
- **Risk:** *A legend entry that overstates its encoding is decoration by another name* — a list that reads as complete while a cap silently cut it is the same lie. Paired with the self-test rule: every viewer check added here goes through `bounded()`, and the new Health-tab row needs a check in both directions (a cap that fired is labelled, a cap that did not is not).
- **Acceptance:** `tests/test_health.py::RepoSignalTests::test_review_reports_what_each_limit_dropped` builds a 40-hotspot fixture and asserts `review()["truncated"]["hotspots"] == 25`, plus `tests/test_third_layer.py::ImpactTests::test_district_coupling_reports_its_own_tail`.
- **Status:** `done` — acceptance present: test test_review_reports_what_each_limit_dropped — its named acceptance is present: test test_review_reports_what_each_limit_dropped

### Z-219 — The trend gate should match the window the trend reads
- **Deepens:** The trend lens is on and every building reads "steady" — is that because nothing is changing, or because the gate let it on before there was enough history to tell?
- **Analogy:** A tide gauge switched on two weeks before the spring tide, reporting "no change" with a straight line and a straight face.
- **Where:** `analyzer/health.py:76` `TREND_MIN_SPAN_DAYS = 150.0` · `analyzer/health.py:399` the `before` bucket `activity[TREND_MONTHS : TREND_MONTHS * 2]`, which is days 90–180 back from the repo's own head commit · `analyzer/gitmeta.py:39` `ACTIVITY_BUCKETS = 24` at `BUCKET_DAYS = 30.0` (`analyzer/gitmeta.py:40`), so the "before" half needs 180 days of history and the gate only asks for 150
- **Contract:** none — the constant and the two notes change, and the `trend` legend row keeps its id; the `enable_map["trend"]` value can move because the flag it reads moves with it.
- **Size:** S
- **Risk:** *The analyzer's thresholds below are constants with a reason. Do not tidy them* — this one has the wrong reason, so the change is the reason, not the shape of the rule: a repository with 160 days of history and 200 commits must keep a working trend lens, and the fix is to declare which of the two buckets was thin rather than to switch the lens off.
- **Acceptance:** `tests/test_health.py::RepoSignalTests::test_trend_gate_covers_the_window_it_reads` builds a repo with `commit_count >= MIN_HISTORY_COMMITS`, a span of exactly 160 days and commits only in the last 60, asserts `flags.trend` is on, and asserts a `flags.notes` line naming the thin bucket.
- **Status:** `done` — acceptance present: test test_trend_gate_covers_the_window_it_reads — its named acceptance is present: test test_trend_gate_covers_the_window_it_reads

### Z-220 — A decile over three files is not a decile
- **Deepens:** Three of my files are hubs — top tenth of the repository, both ways? On what population?
- **Analogy:** A three-house street where the survey calls all three the top tenth of the county.
- **Where:** `analyzer/health.py:78` `HUB_MIN_DEGREE = 3` · `analyzer/health.py:138` `_rank` gives every tied value the higher rank `(j + 1) / total`, so a subpopulation where every file reads 3-in and 3-out returns rank 1.0 for all of them · `analyzer/health.py:410` the `eligible` population — non-test, non-vendored files with at least one import in *either* direction, which on a small repository is three or four files · `analyzer/emit.py:221` the `hubs` legend row, which says "top tenth of the repository" and is quiet about the population and the floor
- **Contract:** `LEGEND_SPEC` `hubs` row description text, plus a new `flags.notes` line carrying the population the decile was taken over and the absolute degree cut that actually did the work.
- **Size:** M
- **Risk:** *Degeneration rules in `metrics.py` must stay in sync with what `layout.py`/the viewer actually disable* — a hub collar must not appear on a city whose `flags.hubs` the analyzer would have called degenerate, so the new minimum population has to reach `enable_map["hubs"]` on the same PR.
- **Acceptance:** `tests/test_health.py::RepoSignalTests::test_hub_percentile_needs_a_population` builds a three-file import triangle and asserts `flags.hubs` is off with a note naming the population, and a nine-file version asserts it is on.
- **Status:** `done` — acceptance present: test test_hub_percentile_needs_a_population — its named acceptance is present: test test_hub_percentile_needs_a_population

### Z-221 — The fix-word list the legend prints is not the one the analyzer uses
- **Deepens:** You say a commit counts as a fix when its subject says "revert" — but gitmeta explicitly refuses to count a revert as a fix. Which words are we actually counting?
- **Analogy:** The notice board quotes a bylaw that the clerk has had amended and never reprinted.
- **Where:** `analyzer/emit.py:208` the `defects` legend row prints `("fix", "bug", "hotfix", "revert", "closes #12")` as the words that make a fix commit · `analyzer/gitmeta.py:260` `fixed = is_fix(message) and not reverted`, which subtracts every commit `REVERT_RE` at `analyzer/gitmeta.py:64` matched, so the word on the notice board is exactly the one the code removes · `analyzer/gitmeta.py:50` `FIX_RE` itself, twelve alternatives no reader has ever seen written down
- **Contract:** `LEGEND_SPEC` `defects` and `bugprone` row description text, plus a `flags.notes` line interned through the string table that names the exact pattern source (`gitmeta.FIX_RE`) rather than paraphrasing it.
- **Size:** S
- **Risk:** none — a description that disagrees with the code is a *correctness* defect in the guide, and the note is interned so it stays inside the encryption scope.
- **Acceptance:** `tests/test_emit.py::LegendDescriptionTests::test_fix_words_in_the_legend_come_from_FIX_RE` asserts every word in the `defects` description is present in `gitmeta.FIX_RE.pattern` and that `revert` is qualified as excluded.
- **Status:** `done` — acceptance present: test test_fix_words_in_the_legend_come_from_FIX_RE — its named acceptance is present: test test_fix_words_in_the_legend_come_from_FIX_RE

### Z-222 — The clone ratio is measured over the whole of the smaller file, so 50% is out of reach at this repository's sizes
- **Deepens:** The city says there is no duplicated code here — but two of my files share a real run of four identical blocks. Why did that not count?
- **Analogy:** Two houses with nine matching bricks, told they are not twins because a twin must share half the bricks in the *smaller* house, and the smaller house has ninety.
- **Where:** `analyzer/clones.py:238` `ratio = count / smaller`, where `smaller` at `analyzer/clones.py:237` is the whole fingerprint count of the *smaller* file, not the shared run · `analyzer/clones.py:239` `if ratio >= SHARE_RATIO and count >= 2 or count >= SHARE_ABSOLUTE:` — a bare `2` sitting beside three named constants · `analyzer/clones.py:36` `SHARE_RATIO = 0.5` and `analyzer/clones.py:37` `SHARE_ABSOLUTE = 12`, neither reachable-and-explained · measured here: the best pair in this tree is `viewer/js/interior.js` ↔ `viewer/js/city.js` at 4 shared fingerprints, ratio 0.042, and only 2 of 7 candidate pairs clear the bare `2`, so `finalize_clones` returns zero pairs over 65,735 logical lines
- **Contract:** `LEGEND_SPEC` `clones` row description text (the exact rule, in numbers) and a `flags.notes` line naming the best ratio the pass actually achieved, so "no twins" and "no pair came near the bar" are different sentences.
- **Size:** M
- **Risk:** *The analyzer's thresholds below are constants with a reason* — this family is the one place where a constant has no reason at all, so the item is to give each of `MIN_LINE_CHARS` (`analyzer/clones.py:34`), `BOILERPLATE_FILES` (`analyzer/clones.py:35`) and `SHARE_ABSOLUTE` a sentence and a probe, not to move them silently. A new bar changes the golden fixture's clone layer, so it must ship with the fixture re-derived.
- **Acceptance:** `tests/test_trade_and_clones.py::CloneCapTests::test_clone_row_states_the_rule_and_the_best_miss` asserts the legend description contains `SHARE_RATIO` and `SHARE_ABSOLUTE` as numbers, and that a repository with a known 0.30-ratio pair gets a `flags.notes` line naming the best ratio it reached.
- **Status:** `todo`

### Z-223 — The author-share list is capped at five and never says what share of the file is left over
- **Deepens:** This file has nine people on it — why does its bar only show five, and how much of it do the other four hold?
- **Analogy:** A pie chart with a slice labelled "everyone else" that is drawn at whatever size the leftover happens to be, including zero.
- **Where:** `analyzer/owners.py:54` `MAX_AUTHOR_SHARES = 5` · `analyzer/owners.py:225` the `[:MAX_AUTHOR_SHARES]` slice, whose own module docstring at `analyzer/owners.py:33` admits "the list itself need not sum to 1.0" · `analyzer/emit.py:1802` `"ownershipGini"` — the shape-aware companion ships as a number, so the residual is derivable and simply is not stated next to the bar the inspector draws
- **Contract:** `new index column (append-only) `restShare` and a `LEGEND_SPEC` `author_tint` row description sentence saying the list is truncated and what the remainder is.
- **Size:** S
- **Risk:** *`INDEX_COLUMNS` and `FLAG_*` are append-only, and there is now a second bitmask* — the two `columns[-N:]` suffix assertions in `tests/test_deeper.py` and `tests/test_third_layer.py` must be widened in the same commit, and the two ownership denominators documented in CLAUDE.md must not be collapsed into each other while doing it.
- **Acceptance:** `tests/test_people.py::OwnershipShareTests::test_author_shares_report_the_remainder` writes a nine-author file and asserts the emitted residual equals 1.0 minus the five listed shares, to four decimals.
- **Status:** `done` — acceptance present: test test_author_shares_report_the_remainder — its named acceptance is present: test test_author_shares_report_the_remainder

### Z-224 — Forty crates on the quay, and a manifest that says `total` without saying the list is forty of it
- **Deepens:** You have sixty declared dependencies — which forty am I looking at, and are the missing twenty the ones I actually care about?
- **Analogy:** A harbour with forty stacks on the quay and a sign saying "cargo: 60".
- **Where:** `analyzer/deps.py:38` `MAX_PACKAGES = 40` applied at `analyzer/deps.py:447` · `analyzer/deps.py:429` `unused` and `analyzer/deps.py:450` `undeclared` are both emitted **uncapped**, so the list is 40 and the two findings that matter are not · `analyzer/deps.py:449` `"total": len(packages)` — the honest count, sitting in the same dict as the forty-row `packages` list with nothing saying which is which · `analyzer/emit.py:1028` the one cap in this repository that already discloses itself (`pairsTruncated`), the pattern `packagesTruncated` copies
- **Contract:** `manifest.externals` gains `packagesTruncated` (an int) beside the existing `total`, and `analyzer/deps.py`'s `flags.notes` line states it, mirroring `clones.pairsTruncated`.
- **Size:** S
- **Risk:** *A legend entry that overstates its encoding is decoration by another name* — a crate count that is not the trade count is the same defect, and it must not be fixed by raising `MAX_PACKAGES` to hide it.
- **Acceptance:** `tests/test_third_layer.py::ExternalTests::test_externals_reports_the_crate_cut` builds 45 imported packages and asserts `manifest["externals"]["packagesTruncated"] == 5` and a `flags.notes` line naming the cap.
- **Status:** `done` — acceptance present: test test_externals_reports_the_crate_cut — its named acceptance is present: test test_externals_reports_the_crate_cut

### Z-225 — One file in five is "the top 5% of the repository"
- **Deepens:** This repository has five source files and two of them are hotspots — is that a hotspot finding or an arithmetic artefact?
- **Analogy:** A village of five houses where the survey crowns two of them as the county's worst offenders.
- **Where:** `analyzer/health.py:268` `cutoff = max(1, round(len(code) * HOTSPOT_FRACTION))` — the `max(1, …)` guarantees at least one flag on any population, and on five code files `round(0.25)` is 0, so the floor *is* the answer: 20% of the repository · `analyzer/health.py:369` the identical `max(1, round(len(code) * BUGPRONE_FRACTION))` for bug-prone, and `analyzer/metrics.py:904` the same shape with `DOWNTOWN_MIN_FILES = 3`, which crowns three towers in a five-file repository · `analyzer/emit.py:111` the `hotspots` legend row, which states "top 5%" as a fact about the repository rather than a floor
- **Contract:** `LEGEND_SPEC` `hotspots`, `bugprone` and `downtown` row description text, plus a `flags.notes` line whenever the population was too small for the fraction to mean anything.
- **Size:** M
- **Risk:** *Degeneration rules in `metrics.py` must stay in sync with what `layout.py`/the viewer actually disable* — raising the minimum population changes which cities get hazard barriers at all, so `enable_map["hotspots"]`/`["bugprone"]`/`["downtown"]` and the self-test's `third-lenses-recolour` band counts move together. *The analyzer's thresholds below are constants with a reason* — `HOTSPOT_FRACTION` is not one of the documented ones, so the change is a documented minimum population, added beside the fraction, not a change to the fraction.
- **Acceptance:** `tests/test_health.py::RepoSignalTests::test_hotspot_fraction_declines_to_flag_a_tiny_population` builds a 5-file code repo and asserts no hotspot is flagged with a note naming the population and the floor, and a 60-file one asserts the top 3 are.
- **Status:** `done` — acceptance present: test test_hotspot_fraction_declines_to_flag_a_tiny_population — its named acceptance is present: test test_hotspot_fraction_declines_to_flag_a_tiny_population

### Z-226 — "Many cooks" means more than five, measured in recency-weighted lines, over 90-day buckets
- **Deepens:** This folder has five people on it this quarter and no single owner — is that "many cooks" or not?
- **Analogy:** A kitchen roster with five names and no head cook, signed off as "chaos".
- **Where:** `analyzer/architecture.py:103` `MANY_COOKS_AUTHORS = 5` used with `>` at `analyzer/architecture.py:472`, so five recent authors is *not* many cooks and six is · `analyzer/architecture.py:471` `deps.top_share` is the top author's share of recency-weighted *lines* (`record.expert_scores`, a per-file line count times a decay), so two people at 50/50 and nine at 11% produce the same number · `analyzer/architecture.py:458` `recent_authors` counts anyone with a bucket index below `RECENT_MONTHS` (`analyzer/architecture.py:102`) — three 30-day buckets, and `analyzer/gitmeta.py:337` drops every author older than 24 buckets · `analyzer/emit.py:242` the `teams` legend row, which says "Many recent authors and nobody above 40%" — a rule the code does not apply
- **Contract:** `LEGEND_SPEC` `teams` row description text stating the strict `>` and that `top_share` is a share of decayed lines, not of people.
- **Size:** S
- **Risk:** *The analyzer's thresholds below are constants with a reason. Do not tidy them* — `MANY_COOKS_AUTHORS` has a name and no sentence; the item writes the sentence and states the three-month window, and does not move the number without a data-derived reason.
- **Acceptance:** `tests/test_insights.py::ArchitectureTests::test_many_cooks_is_strictly_more_than_five` builds a folder with exactly five recent authors and no leader, asserts `many_cooks` is false, and asserts the `teams` legend description contains the `>` form.
- **Status:** `todo`

### Z-227 — Which files is this count actually over?
- **Deepens:** City Hall says twelve debt markers, and the debt list's top entry is a file I did not write. Which population is each number over?
- **Analogy:** Four different survey crews counting the same street and reporting four different totals, all with a clipboard.
- **Where:** `analyzer/health.py:583` the `review()["debt"]` list filters nothing — in this repository its first entry is `vendor/three.module.js` · `analyzer/emit.py:461` and `analyzer/emit.py:462` the same two counts filter by `is_code_file`, which excludes vendored paths, so the count is 12 and the list's first entry is not in it · `analyzer/health.py:576` the City Hall impact list filters by `_is_code` while `analyzer/report.py:197` filters the same list by `not f.is_test` — two lists, one signal, two populations · `analyzer/architecture.py:445` `_teams` builds its membership from every file including tests, docs and vendored code, while `analyzer/architecture.py:281` `_eligible` (which builds `ca`/`ce`) excludes exactly those: `tests` and `viewer/css` come out `ca=0, ce=0` here and `cross_share=1.0`
- **Contract:** none — every list and count keeps its number; what changes is a `flags.notes` line naming the population, and one of the two impact lists adopts the other's predicate.
- **Size:** M
- **Risk:** *The two ownership denominators in `owners.py` differ **by design*** — the neighbouring deliberate difference must survive; the item is to make the *populations* explicit, not to unify them, and `tests/test_people.py` must still pass unchanged.
- **Acceptance:** `tests/test_insights.py::ReportTests::test_each_list_names_its_population` asserts the debt list and the debt count agree on a fixture with a vendored file carrying markers, and that `report()["impact"]` and `review()["impact"]` name the same set.
- **Status:** `done` — acceptance present: test test_each_list_names_its_population — its named acceptance is present: test test_each_list_names_its_population

### Z-228 — The zone of pain is unreachable for a folder whose only neighbours are tests, CSS or vendored code
- **Deepens:** `viewer/css` is a real dependency of the viewer and nothing in the main sequence diagram shows it at all — is it off the chart, or is it fine?
- **Analogy:** A district on the map that is only reachable by footbridge, and the map only draws roads.
- **Where:** `analyzer/architecture.py:274` the zone gate needs `deps.ca + deps.ce >= ZONE_MIN_COUPLING` (`analyzer/architecture.py:84`) *and* a non-`None` `instability` from `analyzer/architecture.py:336` · `analyzer/architecture.py:317` `_eligible(other)` drops any import whose target is a test, a vendored blob or a `__init__.py`, so a folder imported only by tests has `ca = 0` and `instability = None` — thirteen districts in this repository, including `tests`, `viewer/css`, `docs`, `vendor` and `.github/workflows` · `analyzer/emit.py:986` `"main_sequence"` requires `any(d.distance is not None …)`, so those districts are silently absent from the diagram with no note
- **Contract:** `LEGEND_SPEC` `main_sequence` and `abstractness` row description text naming the eligible population, plus a `flags.notes` line listing the districts that are coupling-invisible rather than healthy.
- **Size:** M
- **Risk:** *The City Guide's `#guide-lens` and the Filter tab's `#lens-select` are one lens* — a district that joins the diagram must appear in both, and the self-test `query-zone` check must not change its expected count for the golden fixture.
- **Acceptance:** `tests/test_third_layer.py::MainSequenceTests::test_a_test_only_neighbour_is_named_not_dropped` builds a folder imported only by a test, asserts `distance is None` *and* that the district is named in `flags.notes`.
- **Status:** `todo`

### Z-229 — The red flag is reachable with no flag beneath it
- **Deepens:** This file has a red owner-gone flag and no corner flag — but the corner flag is the one whose legend says it "turns red" when the owner leaves. Why is nothing underneath?
- **Analogy:** A red warning light wired directly to the mains, with the dimmer it is supposed to pass through left unbuilt.
- **Where:** `analyzer/metrics.py:664` `sole_tenant` needs `ownership_share >= 0.9` **and** `commits >= SOLE_TENANT_MIN_COMMITS` (3) at `analyzer/metrics.py:683` · `analyzer/health.py:235` `knowledge_risk` needs only `ownership_share >= 0.5` and `commits >= 1`, so a two-commit file with one author at 95% and that author gone is red with nothing under it · `viewer/js/city.js:997` the `else if` at `viewer/js/city.js:999` makes the two flags mutually exclusive *on screen* while the analyzer's two gates are not nested · `analyzer/emit.py:88` the `sole_tenant` legend row: "The flag turns red when that author has not committed anywhere in six months" — a promise the flag under that switch does not keep
- **Contract:** `LEGEND_SPEC` `sole_tenant` row description text corrected to name the two gates and to say the red is a separate signal on the `knowledge` switch.
- **Size:** S
- **Risk:** *A legend entry with no geometry layer of its own is declared in `emit.py::LEGEND_SPEC_NO_LAYER`* — this item changes description text only, and must not move `sole_tenant` between `LEGEND_KEYS` and that set, which `tests/test_third_layer.py::MirrorTests` asserts is one or the other and never both.
- **Acceptance:** `tests/test_people.py::SoleTenantTests::test_a_red_flag_can_have_no_flag_under_it` builds a two-commit single-author file whose author is inactive, asserts `knowledge_risk` is true and `sole_tenant` is false, and asserts the `sole_tenant` legend description no longer claims the red.
- **Status:** `todo`

### Z-230 — Import depth has a lens, a query word, an inspector line and a column, and no legend row
- **Deepens:** There is a colour-by-import-depth lens in the selector and nothing about it in the City Guide — what is the city claiming, and which flag says the data is good enough?
- **Analogy:** A working street light on a road that is not on the map, and no council notice saying who maintains it.
- **Where:** `viewer/index.html:111` `<option value="depth">colour: import depth and hubs</option>` — a reader-visible lens · `viewer/js/city.js:268` the first band of that lens is the hub test `b.isHub`, drawn whatever `flags.hubs` says, and `viewer/js/city.js:269` the import-chain band beside it · `viewer/js/facets.js:81` `deep: { column: 'depth', test: (v) => v >= 5 }` and `viewer/js/facets.js:133` its help line, so a query word exists too · `viewer/js/inspector.js:729` the inspector's own "Import depth" fact · `analyzer/emit.py:1704` the `depth` index column and `analyzer/emit.py:2009` its value — and `analyzer/health.py:423` `_finalize_depth` is the only producer, gated on nothing at all
- **Contract:** new `LEGEND_SPEC` row id `import_depth` (group Structure), a `LEGEND_KEYS` row in `viewer/js/main.js`, and an `enable_map` entry keyed on `flags.imports`; the `hubs` band inside the `depth` lens must read the same gate.
- **Size:** M
- **Risk:** *The City Guide's `#guide-lens` and the Filter tab's `#lens-select` are one lens* — a new legend id needs all four of the `LEGEND_SPEC` row, the `enable_map` entry, the `LEGEND_KEYS` row and geometry that respects the gate, and `#filter-help` is generated from `facets.js::HELP`, so the new row's words land in the generated list on the same PR.
- **Acceptance:** `check('import-depth-legend-row')` in `viewer/js/main.js::runSelfTest` asserts the `depth` lens resolves to a legend row that is enabled exactly when `flags.imports` is, and that the lens's hub band disappears when `flags.hubs` is false.
- **Status:** `todo`

### Z-231 — A floor counts as tested when any three-letter word in the test's text contains its name
- **Deepens:** The inspector says my `parse_debt` function is covered — which test covers it, and how sure is that?
- **Analogy:** A roll of call marked "attended" because the name appeared somewhere in the minutes.
- **Where:** `analyzer/testmap.py:128` `any(candidate.lower() in words for candidate in candidates if len(candidate) >= 3)` — a *substring* test over every identifier in the test file, so `debt` is covered by any test mentioning `debts`, `debt_markers` or `readme_debt` · `analyzer/testmap.py:127` `candidates` splits `Widget::render` on `.:/` and accepts *any* part, so a class and its method share a verdict · `analyzer/testmap.py:122` the docstring claims the test must "name it", which is a stronger claim than a substring over the whole file; `analyzer/emit.py:135` repeats it to the reader as a fact about linking
- **Contract:** `f/<id>.json` gains `floorTestConfidence` on the per-floor test attribution, carrying `none` / `stem` / `text-substring`; no index column, no new flag bit.
- **Size:** M
- **Risk:** *stem matching is already a heuristic and the docs say so* (Z-038's own risk) — the new field must not upgrade the **file**-level `is_tested` confidence, and the `untested` legend row's "best-effort" sentence stays.
- **Acceptance:** `tests/test_trade_and_clones.py::FloorAttributionTests::test_floor_test_confidence_separates_a_stem_from_a_substring` writes a test whose only mention of `render` is inside `render_markdown`, asserts the floor is not credited as tested by stem, and asserts the field says `text-substring`.
- **Status:** `todo`

### Z-232 — The folder concentration number the analyzer computes is read by nothing
- **Deepens:** Is this folder's work spread across nine people or held by one? The folder's own number cannot tell me.
- **Analogy:** A department survey that records the loudest voice and files the headcount in a drawer nobody opens.
- **Where:** `analyzer/owners.py:213` `analysis.folder_ownership_gini` — computed over per-folder added lines, stored on the analysis, and read by no emitter, no report and no viewer module · `analyzer/architecture.py:471` the folder concentration number that *does* ship, `top_share`, which is one author's share and so cannot separate two people from nine · `analyzer/emit.py:1802` `"ownershipGini"` and `analyzer/emit.py:2014` the `gini` index column: the per-file shape ships, the per-folder shape does not · `analyzer/emit.py:242` the `teams` legend row promises "whether anyone leads it", which is the top share, not the shape
- **Contract:** `districts[].ownershipGini` (additive, on the `_grade_fields`/`_district_extras` pair) plus a `LEGEND_SPEC` `teams` row description sentence distinguishing "who leads" from "how evenly shared".
- **Size:** S
- **Risk:** *`history.SIGNALS` is append-only too, and a signal a baseline never recorded is never reported as newly gained* — a new district field is safe, but if it is also added to `WEIGHTS` the whole letter table moves, which is `tests/test_golden.py`'s business and out of scope here.
- **Acceptance:** `tests/test_people.py::OwnershipGiniRepoTests::test_folder_gini_reaches_the_manifest` asserts `manifest["districts"][i]["ownershipGini"]` equals `analysis.folder_ownership_gini` for every district key that has one.
- **Status:** `todo`

### Z-233 — Which floor is on fire?
- **Deepens:** This 900-line module has a defect lamp on it — which of its forty functions keeps breaking, and which one is holding all the TODOs?
- **Analogy:** A building with a red beacon on the roof and nothing to say which flat is burning.
- **Where:** `analyzer/health.py:256` `max_complexity` is a per-file maximum over `fl.complexity`, so the branchiest definition in the file is invisible · `analyzer/health.py:250` the `longest_floor` block names the *longest* definition, and `analyzer/emit.py:114` the `oversized` legend row sells that as "the first thing to split out" — length, not risk · `analyzer/parse/__init__.py:223` `scan_debt` already returns `(line, marker, text)`, so a marker knows which floor it is inside and nothing asks · `analyzer/gitmeta.py:301` `commit_log` keeps only `(ts, added + deleted)` per file, so per-definition *churn* cannot come from the existing pass and the item must say so rather than imply it can
- **Contract:** `f/<id>.json` floor payload gains `debtMarkers` (a count) and `churn` (a count, `-1` when `gitmeta` cannot supply it), and the `oversized` legend row's sentence is joined by the busiest definition, not replaced.
- **Size:** L
- **Risk:** *`f/<id>.json` is inside the encryption scope and the chunk is the streaming unit* — the new per-floor fields are inside `f/*.json` so they encrypt for free, but they grow a file fetched on every building entry. The honest-churn limit must be stated in the payload, not papered over: `gitmeta` records no per-line ranges, so `churn: -1` is a real answer and must not read as zero.
- **Acceptance:** `tests/test_health.py::RepoSignalTests::test_floor_payload_names_the_busiest_definition_not_only_the_longest` builds a file with one long trivial function and one short heavily-marked one, asserts the floor payload names the marked one first and that `churn == -1`.
- **Status:** `done` — acceptance present: test test_floor_payload_names_the_busiest_definition_not_only_the_longest — its named acceptance is present: test test_floor_payload_names_the_busiest_definition_not_only_the_longest

### Z-234 — Which folders does nothing reach?
- **Deepens:** Thirteen of my districts import nothing and are imported by nothing — are they islands, or are they just quiet?
- **Analogy:** A suburb with no road out and no sign saying so.
- **Where:** `analyzer/architecture.py:333` `deps.ca` and `analyzer/architecture.py:334` `deps.ce` are the only per-folder reach numbers, and they are built from `_eligible` files (`analyzer/architecture.py:281`) — tests, vendored code and `__init__.py` edges never count, so `tests`, `viewer/css`, `docs`, `vendor` and every `tests/fixtures/tiny-repo/*` district reads `ca=0, ce=0` here · `analyzer/metrics.py:868` `import_in_degree` counts *all* importers including tests, so the file-level orphan at `analyzer/health.py:305` is blind to the same population the folder numbers use — a folder whose only importer is a test is invisible to both · `analyzer/architecture.py:281` `_eligible` again, as the place the two populations disagree
- **Contract:** `districts[].reachedBy` (a count of distinct design files importing anything in the district) plus a new `FLAG2_*` bit at bit 3 for a district with no design importer, mirrored in `facets.js::FLAG_BITS2` as `is:island`.
- **Size:** M
- **Risk:** *`INDEX_COLUMNS` and `FLAG_*` are append-only, and there is now a second bitmask* — bit 3 of `flags2` is the next free one and must never be bit 31; Python is authoritative, so `facets.js::FLAG_BITS2` may lag one commit but a word with no bit matches nothing. *A prop cluster that nothing qualifies for is not built* — if the island kerb is added it needs a check in both directions.
- **Acceptance:** `tests/test_insights.py::ArchitectureTests::test_a_folder_only_tests_import_is_named` builds a source folder whose sole importer is a test, asserts `reachedBy == 0` and the `island` bit is set, and asserts a folder with one design importer is not.
- **Status:** `todo`

### Z-235 — Is this district tested at all?
- **Deepens:** Seventy per cent of this repository is JavaScript and not one of its files has a linked test — is that a coverage finding or a resolver finding?
- **Analogy:** A quarter of the city with no fire station on its map, and no note saying the brigade was never sent.
- **Where:** `analyzer/testmap.py:181` `flags.tests` is one repository-wide boolean, so a district with no tests and a district with no tests *resolvable* are the same flag · `analyzer/report.py:140` the per-district `"tested": "20/53"` string already computes exactly the ratio that reaches no legend, no index column and no filter word · `analyzer/testmap.py:189` `untested_risk` is a three-way conjunction (hotspot, oversized or downtown), so a district of ordinary untested files never appears on any surface · measured here: 30 JavaScript sources across `viewer/js` and `viewer/js/parts`, **0** with a linked test, holding 47,972 of the repository's 65,735 logical lines
- **Contract:** `districts[].testCoverage` — the `testmap.district_test_coverage` row for the district, shipped as `{source, tested, untested, ratio, untestedShare, linkable, measured, verdict}` with `ratio`/`untestedShare` at `-1.0` wherever the verdict is not `linked`/`unlinked` — plus a `LEGEND_SPEC` `untested` row description sentence that distinguishes "no test links here" from "no test could be linked here". No index column: coverage is a per-district measurement, and `INDEX_COLUMNS` is the per-building query table.
- **Size:** M
- **Risk:** *Degeneration rules in `metrics.py` must stay in sync with what `layout.py`/the viewer actually disable* — the `untested` row rides `enable_map["tests"]`, so the new field ships on the same side of that gate as the rest of the tests layer: a district the `flags.tests` gate left unmeasured ships `verdict: "not-measured"` at `ratio -1.0`, never a column of unmeasured zeroes, so the field is present on every district while its measurement still refuses. A measured `0.0` is a finding; `-1.0` is never-measured, the same sentinel discipline as `cohesion` and `ageImpact`.
- **Acceptance:** `tests/test_emit.py::ManifestExtensionTests::test_district_test_coverage_distinguishes_no_test_could_link` builds a district with tests that link and one with tests that cannot, asserts the ratios differ and the legend names both.
- **Status:** `done` — acceptance present: test test_district_test_coverage_distinguishes_no_test_could_link — its named acceptance is present: test test_district_test_coverage_distinguishes_no_test_could_link

### Z-236 — Old *and* central is a different finding from old, or from central
- **Deepens:** This file is nine years old, everything imports it, and nobody has touched it since — why is it neither in the zombie list nor a hotspot?
- **Analogy:** A listed building in the oldest part of town that every road goes through, with the demolition notice in a drawer.
- **Where:** `analyzer/metrics.py:718` `record.era` — an age tertile, one lens · `analyzer/metrics.py:906` `record.downtown` — a centrality slice, a different lens, and the two are never joined in any lens, filter word or flag · `analyzer/metrics.py:950` `_finalize_zombies` explicitly *excludes* a file with `impact` — which is precisely the old-and-central file, and then nothing else claims it · `analyzer/health.py:546` `record.impact` and `analyzer/health.py:256` `max_complexity` are the two halves of the risk and are stored on different records in different passes
- **Contract:** `new index column (append-only) `ageImpact` (age_days × impact, `-1` when either is unknown) and a fourth band on `viewer/js/city.js` `LENS_BANDS.era`; no new flag bit, so nothing is *asserted*, only made visible.
- **Size:** S
- **Risk:** *`INDEX_COLUMNS` and `FLAG_*` are append-only* — the two `columns[-N:]` suffix assertions widen in the same commit; adding a band to the `era` lens must not change the legend id `age`'s meaning, which is `new_construction`/`timeline` under `flags.age`.
- **Acceptance:** `tests/test_deeper.py::DeeperSignalTests::test_old_and_central_is_its_own_number` builds an old, high-impact, unimported-by-tests file, asserts `ageImpact` sorts it above both an old-unused and a new-central file, and asserts it is not a zombie.
- **Status:** `done` — acceptance present: test test_old_and_central_is_its_own_number — its named acceptance is present: test test_old_and_central_is_its_own_number

### Z-237 — Does the README still describe this tree?
- **Deepens:** The README has a table of example files with their sizes — two of those files do not exist. Which other paths in our documentation point at nothing?
- **Analogy:** A street map with four street names on it that no longer have a street.
- **Where:** `README.md:479` and `README.md:480` name `assets/data/llm-bpe-vocab.json` and `assets/data/llm-word-vectors.json` with byte counts and floor counts, and this repository has no `assets/` directory at all — leftovers from the tabular-parser example · `README.md:30` calls the vendored file `three.js` while the tree holds `vendor/three.module.js` · `analyzer/emit.py:1060` `_readme_purpose` reads a README's first heading and stops there: the one reader of documentation in the whole analyzer, and it checks for a title, not for truth · `analyzer/emit.py:1043` `README_NAMES` is the set a drift check would resolve against
- **Contract:** `manifest.orientation` gains `docDrift` (an array of `{doc, path, base}`), interned paths only; plus a `flags.notes` line. No new legend row — a stale path is a finding in the brief, not a form.
- **Size:** L
- **Risk:** *`manifest.orientation` is ids and string-table indices only, never paths, so a locked city can render its structure with the names withheld* — every `path` in `docDrift` must go through `StringTable`. *Nothing about the repository may reach `summary.json`, `imports.json` or `city.json` in plaintext under `--encrypt`* — `docDrift` lives in the manifest, which is plaintext, so it carries indices and nothing else.
- **Acceptance:** `tests/test_emit.py::ManifestExtensionTests::test_orientation_reports_a_readme_path_that_does_not_exist` writes a README naming `assets/data/llm-bpe-vocab.json` in a repository with no `assets/`, asserts it appears in `docDrift`, and asserts a path under an allowlisted set (`.zion/rules.json`, `package.json`, a build artifact) does not.
- **Status:** `todo`

### Z-238 — What is making this repository big?
- **Deepens:** Nine megabytes of this repository is two screenshots — and they are in none of the tables, because the tables rank by lines.
- **Analogy:** A city whose two heaviest buildings are invisible on the "largest buildings" board because they have no floors to count.
- **Where:** `analyzer/emit.py:1448` `largest = sorted(analysis.files, key=lambda f: -f.logical_loc)[:12]` — a binary has zero logical lines, so `sample-zion.gif` (6,612,339 B) and `sample-zion.png` (2,911,399 B) sort below every code file and appear on no list · `analyzer/emit.py:1453` the row *does* carry `"bytes"`, and `viewer/js/tour.js:168` the City Hall "Largest files" table draws `loc` and `floors` and drops it · `analyzer/emit.py:1489` `stats.totalBytes` is the only number in the manifest that carries the answer and no viewer module reads it · `analyzer/metrics.py:388` a binary's district weight is `log2(bytes) * 1.5`, so its *area* deliberately understates its size — a choice that is right for a treemap and wrong for a question about disk
- **Contract:** `manifest.stats` gains `blobs` (top files by byte share, path interned) and a new `flags.notes` line when one file is more than a tenth of the repository's bytes; `new index column (append-only) `byteshare`.
- **Size:** M
- **Risk:** *Building height is always logical source lines (or logical rows for data files), never bytes on disk — don't reintroduce byte-size-based height* — this item adds a byte *share* to a table and a column and must touch no `height_for`, no `footprint_for` and no weight, which is what `tests/test_golden.py` pins.
- **Acceptance:** `tests/test_emit.py::ManifestExtensionTests::test_blob_concentration_is_stated_in_bytes_and_moves_no_geometry` builds a repo that is 60% one binary, asserts `stats["blobs"][0]` is it with its share, and asserts every `districts[].skyline` value is unchanged from the same build without the new field.
- **Status:** `todo`

### T3 — Parsers & language coverage

The analyzer knows a language is code and then has no parser for it. Everything in this track is either a language the registry calls code that reaches `generic_parse`, or a parser that silently loses floors it should have found.

### Z-239 — A `.vue` or `.svelte` file is labelled, fingerprinted and floored at nothing
- **Deepens:** Where are the components in this repository — the templates, the reactive methods, the scoped rules — or is the whole frontend district a field of featureless slabs?
- **Analogy:** A tower with a name plaque, a foundation survey, and no storeys: the plot is measured, the building is drawn from its logical lines, and there is nothing to go inside.
- **Where:** `analyzer/parse/__init__.py:161` `.vue` and `.svelte` are named languages in `EXT_LANGS` · `analyzer/parse/__init__.py:209` both are members of `CODE_LANGUAGES`, so `parse_text` debt-scans and clones-fingerprints them · `analyzer/parse/__init__.py:290` `_parse_text_inner` matches neither extension in any of its six sets (`PYTHON_EXTS`/`NOTEBOOK_EXTS`/`MARKDOWN_EXTS`/`HTML_EXTS`/`BRACE_EXTS`/`DATA_EXTS`) and falls through to `generic_parse` · `analyzer/parse/__init__.py:200` which stamps `confidence="low"` on the result. Verified on a 68-logical-line single-file component with twelve `export function` handlers: `language="vue"`, **0 floors**, `confidence="low"`, and **1 clone fingerprint** — it is treated as code for detection and as a brick for structure.
- **Contract:** `none` — a new parser route, not a new surface; floor counts change, so geometry is recomputed identically in plain and encrypted modes.
- **Size:** M
- **Risk:** `none`; the height rule is untouched because `generic_parse` already counts logical lines. The golden fixture and `tests/test_parsers.py` will need re-derivation because floor counts change.
- **Acceptance:** `tests/test_parsers.py::ComponentParserTests::test_vue_script_block_becomes_floors` — a `<script>` block with three named handlers yields three `kind="function"` floors whose `line`/`end_line` are page-relative, and `confidence` is not `"low"`; plus `test_svelte_reactive_declaration_becomes_a_floor` for a `let x = $state(0)` plus a `function inc()`.
- **Status:** `todo`

### Z-240 — A stylesheet counts its id selectors as documentation and its comments as code
- **Deepens:** How much of this design system is actually written down, and where are the components and tokens defined?
- **Analogy:** A warehouse whose inventory list is a list of street addresses and whose packing notes are filed as freight.
- **Where:** `analyzer/parse/__init__.py:154` `.css/.scss/.sass/.less` all resolve to the language name `css`, which no parser handles · `analyzer/parse/__init__.py:184` `generic_parse` falls back to the default `"#"` prefix · `analyzer/parse/__init__.py:192` `if stripped.startswith(prefix)` — and in CSS `#` opens an **id selector**, not a comment, so every `#panel { … }` rule is counted as a comment line. Verified against this repository's own `viewer/css/hud.css`: 1,309 non-blank lines, of which **145 are `#id` selectors reported as `comment_lines` and `doc_lines`**, while its 52 real `/* … */` blocks are counted as code, and the file has **0 floors** and `confidence="low"`.
- **Contract:** `none`; `docRatio` and `litWindows` (both already emitted) change value, and the weathering/lit-window reading of every stylesheet flips.
- **Size:** M
- **Risk:** **Building height is always logical source lines** — the fix changes which lines are *documentation*, never what the building's height is measured from; a stylesheet's height must stay its logical (non-blank, non-comment) line count, so a new comment stripper must subtract `/* … */` before `logical_loc` is computed, not after.
- **Acceptance:** `tests/test_parsers.py::StylesheetTests::test_block_comments_are_comments_and_id_selectors_are_not` — a fixture with one `/* note */` block and three `#id` rules reports `comment_lines == <block lines>`, `doc_lines == comment_lines`, and `logical_loc == non-blank − block lines`; plus `test_top_level_rules_become_floors` asserting one floor per top-level selector block.
- **Status:** `done` — acceptance present: test test_block_comments_are_comments_and_id_selectors_are_not, test test_top_level_rules_become_floors — its named acceptance is present: test test_block_comments_are_comments_and_id_selectors_are_not, test test_top_level_rules_become_floors

### Z-241 — Ten languages the registry calls code, and whose declaration keywords the brace scanner already lists, have no parser at all
- **Deepens:** Where are the functions in this repository's shell scripts, Ruby classes, Lua modules and SQL views — or is the operations half of the city an undifferentiated slab field?
- **Analogy:** Ten streets that are on the city plan, named in the street register, lit at night, and with no house on any of them.
- **Where:** `analyzer/parse/__init__.py:209` `CODE_LANGUAGES` lists `shell`, `ruby`, `lua`, `perl`, `r`, `julia` and `sql` — so all of them are debt-scanned and clone-fingerprinted as code · `analyzer/parse/__init__.py:277` only `BRACE_EXTS` reaches a parser, and `analyzer/parse/brace.py:21` `_FUNC_KEYWORDS = ("function", "func", "fn", "def", "fun", "sub", "proc", "constructor")` already names the declaration keyword of six of these languages, yet nothing routes `.rb`, `.sh`, `.lua`, `.pl`, `.r`, `.jl` or `.sql` to it · `analyzer/parse/__init__.py:290` the `generic_parse` fall-through. Verified: a 50-logical-line `deploy.sh` with twelve shell functions and an `app.rb` with a class and two methods both return **0 floors, `confidence="low"`, and 1 clone fingerprint each**; a two-statement `schema.sql` returns 0 floors.
- **Contract:** `none`; the eight ext→language pairs in `EXT_LANGS` are unchanged, only the parser they reach.
- **Size:** L
- **Risk:** `none`; `logical_loc` for these languages is already the honest count and must stay it. Floor counts change, so the golden fixture and `tests/test_parsers.py` are re-derived in the same commit.
- **Acceptance:** `tests/test_parsers.py::ScriptFamilyTests::test_every_registered_script_language_yields_a_floor` — a table of one small fixture per extension (`.sh`, `.bash`, `.zsh`, `.fish`, `.rb`, `.lua`, `.pl`, `.r`, `.jl`, `.sql`) each asserting at least one floor whose `line`/`end_line` bracket the declaration and `confidence != "low"`; plus `test_sql_begins_and_creates_become_floors` for `BEGIN`/`CREATE TABLE`/`CREATE VIEW` blocks.
- **Status:** `todo`

### Z-242 — Eleven tree-shaped formats get no floor plan, and four of them do not even have a language
- **Deepens:** What are the top-level sections of this deployment, this schema, this stylesheet and this protobuf service — which are the things a reader navigates by?
- **Analogy:** A district of plots whose survey stakes are numbered but never set: the addresses are on the register, the ground is drawn, and no one has measured a building on it.
- **Where:** `analyzer/parse/__init__.py:155`–`:160` `.yml/.yaml/.toml/.ini/.cfg/.xml/.svg` are named languages that reach no parser and fall to `generic_parse` · `analyzer/parse/__init__.py:173` `return "unknown"` — `.tf`, `.hcl`, `.proto` and `.graphql` are named by nothing at all, so a Terraform module, a Vault policy, a service definition and a GraphQL schema are all `language="unknown"`, outside `CODE_LANGUAGES`, so not even fingerprinted · `analyzer/parse/__init__.py:290`. Verified: a 6-line `values.yaml` with three nested keys returns 0 floors at `confidence="low"`; a `{"data":{"rows":[…]}}`-shaped document shows the same class of blindness on the data side.
- **Contract:** `none`; adding `.tf/.hcl/.proto/.graphql` to `EXT_LANGS` changes the `language` string in `index.json` and `d/<id>.json` from `"unknown"` to a real name, which is additive for the `language` lens and the `lang:` query.
- **Size:** L
- **Risk:** **Building height is always logical source lines** — a key hierarchy must add *floors*, never change what a YAML file's height is measured from; a nested key is a floor, not a line.
- **Acceptance:** `tests/test_parsers.py::TreeFormatTests::test_top_level_keys_become_floors_for_config_formats` — a table over `.yaml/.yml/.toml/.ini/.cfg` asserting one `kind="section"` floor per top-level key, at `depth` 0, with `end_line` reaching the next top-level key; plus `test_unknown_dsls_get_a_named_language_and_a_floor` asserting `.tf`, `.hcl`, `.proto` and `.graphql` return a language other than `"unknown"` and at least one floor.
- **Status:** `todo`

### Z-243 — A `Dockerfile`, a `Makefile` or a `Rakefile` is a list of named steps, and it is drawn as one unbroken slab
- **Deepens:** What are the build's named stages and targets, and which of them has not been touched in a year?
- **Analogy:** A manufacturing shed with a painted sign for each bay and no walls between them: the inventory is real, the bays are named, the plan shows one undivided floor.
- **Where:** `analyzer/parse/__init__.py:128` `BASENAME_LANGS` names exactly five extensionless files — `dockerfile`, `makefile`, `gemfile`, `rakefile`, `procfile` — and no `BUILD`, `WORKSPACE`, `Justfile` or `Containerfile` · `analyzer/parse/__init__.py:167` a bare name has no extension at all, so `ext` is `""` and none of the six ext sets in `_parse_text_inner` can match · `analyzer/parse/__init__.py:290` the `generic_parse` fall-through. Verified: a two-stage `Dockerfile` with a `RUN` per layer returns 0 floors at `confidence="low"`, and a three-target `Makefile` returns 0 floors.
- **Contract:** `none`; `BASENAME_LANGS` is the only registry, and its existing five entries keep their language names.
- **Size:** M
- **Risk:** `none`; a build file's height stays its logical line count, and the stages are additional floors over it, not a replacement for it.
- **Acceptance:** `tests/test_parsers.py::BuildFileTests::test_dockerfile_stages_become_floors` — a two-`FROM` Dockerfile yields one floor per stage, named from the base image, with the `RUN` span attached; plus `test_makefile_targets_become_floors` for `build:`/`test:`/`lint:` and `test_building_a_gemfile_and_a_rakefile_yields_tasks`.
- **Status:** `todo`

### Z-244 — Prose dialects get either a floor plan or the word "high", and `.rst` and `.mdx` get neither
- **Deepens:** What are the sections of this document, and where are the components it defines?
- **Analogy:** A town hall with the sections numbered on the door but no floors behind the door, and a building whose foundations are drawn from the base64 in its own walls.
- **Where:** `analyzer/parse/markup.py:21` `_ATX = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")` is the *only* heading rule, so a reStructuredText setext heading (`Title` over `=====`) is prose · `analyzer/parse/markup.py:74` the result is nevertheless stamped `confidence="high"` — verified: a nine-line `readme.rst` with three setext headings returns **0 floors at `confidence="high"`** · `analyzer/parse/markup.py:48` `if in_fence: continue` — a fenced ```jsx``` block's `export function` is counted as a logical line and never becomes a floor, so an `.mdx` page's components are invisible (verified: an `.mdx` with one exported React component yields one floor, the `# Title`) · `analyzer/parse/markup.py:181` a plain `.txt` falls through to a single synthetic `kind="section"` floor named `page`, and `analyzer/metrics.py:188` only a *markdown* doc is a Town Hall, so a `README.txt` — which `analyzer/metrics.py:46` `DOC_NAMES` counts as the folder's README — is drawn as ordinary code.
- **Contract:** `none`; `parse_markdown` keeps its current output shape and only stops under-reporting.
- **Size:** M
- **Risk:** **Height is always logical source lines** — adding a floor to a document must not change its height; a document's floors are a reading of lines that were already counted.
- **Acceptance:** `tests/test_parsers.py::MarkupTests::test_setext_headings_become_floors` — a setext document yields one floor per underline-delimited heading with the underline's level mapped to `depth`, and the same text must not also count as prose; plus `test_fenced_code_blocks_are_scanned_by_the_brace_parser` (a ```jsx fence contributes function floors) and `test_a_readme_txt_is_a_town_hall_not_a_warehouse`.
- **Status:** `todo`

### Z-245 — `package.json` and `tsconfig.json` are grain silos, not buildings
- **Deepens:** Which files in this project declare what we depend on, and how big is each manifest really?
- **Analogy:** The project charter and the survey drawings stored in the grain elevator: two important documents, measured in bushels, and drawn at the height of their key count.
- **Where:** `analyzer/parse/__init__.py:125` `DATA_EXTS` contains `.json`, so `parse_file` sends every JSON file to the streamed row counter at `analyzer/parse/__init__.py:331` · `analyzer/metrics.py:186` `if rows is not None: return ARCH_SILO` and `analyzer/metrics.py:96` `if rows is not None: return 4.0 + 1.10 * math.sqrt(rows)` — a project manifest's height is its key count, never its logical lines. Verified: a 5-key `package.json` is a 6.2 m silo at `rows=4`; a 3-key `tsconfig.json` is a 5.1 m silo at `rows=1` · `analyzer/deps.py:341` the same `package.json` is read as an **npm manifest** for the harbour, so the analyzer already knows it is configuration while the shape gives it a grain elevator.
- **Contract:** `none`; `rows` stays `None` for a manifest, so the silo archetype and the row-based height no longer apply to it. `analyzer/parse/filenames.py:72` `CONFIG_NAMES` is the list to key the routing on, which is the same list Z-035 wants wired into `metrics.py`.
- **Size:** S
- **Risk:** **Building height is always logical source lines (or logical rows for data files)** — a project manifest is not a data file, so routing it to a building *must* switch its height to logical source lines. `package-lock.json`/`composer.lock`/`yarn.lock` are data and must stay silos.
- **Acceptance:** `tests/test_parsers.py::DataParserTests::test_a_project_manifest_is_a_building_not_a_silo` — a `package.json` and a `tsconfig.json` both return `rows is None`, `archetype_for(...) != "silo"`, and a height derived from `logical_loc`; plus `test_a_lockfile_is_still_a_silo` so `package-lock.json` keeps `rows` and `ARCH_SILO`.
- **Status:** `todo`
- **Supersedes:** Z-035

### Z-246 — One unmasked brace in a JavaScript file deletes every floor after it, and the city still says `medium`
- **Deepens:** This JavaScript file looks like it has three functions and the city drew one — what did the parser miss, and why does the report not say so?
- **Analogy:** A surveyor's theodolite knocked out of true at one traverse point: every measurement after it is wrong, the report is confident, and nothing on the drawing shows the error.
- **Where:** `analyzer/parse/brace.py:181` the block-comment scan has no end-of-file guard, so an unterminated `/*` masks the rest of the file and `analyzer/parse/brace.py:369` `if not raw.strip(): continue` drops every declaration in it — verified: an unterminated `/*` after the first function leaves that one floor, at `confidence="medium"`, with no note · `analyzer/parse/brace.py:207` `if cur == quote: break` closes a template literal on the backtick nested inside `${…}`, so the code between the two backticks is unmasked and the tail after is masked as a new literal — verified: `` `a ${`b{`} c` `` leaves the brace depth permanently off and two of three functions vanish · `analyzer/parse/brace.py:83` `_ends_expression` decides regex-vs-division from one last non-space character, and `)`/`]`/`}`/an identifier all read as "division", so a regex literal is left unmasked and its quantifier brace moves the depth — verified: `if (x) /\{/.test(s);` inside a function body leaves depth at 1 after the function closes, which puts every later function off `base` and deletes it · `analyzer/parse/brace.py:414` `if depth != base: continue` is what turns a lost brace into a lost floor.
- **Contract:** `none`; `ParseResult` gains one boolean (`balanced`) and the existing `confidence` field is what carries the demotion.
- **Size:** M
- **Risk:** `none` for geometry parity (plain and encrypted builds recompute identically); the risk is **honesty** — the demotion must be visible in `parseConfidence` and not silently overwrite a genuinely-parsed file's rating.
- **Acceptance:** `tests/test_parsers.py::BraceScannerTests::test_an_unterminated_block_comment_does_not_silently_delete_floors` — asserts the later functions survive **or** `confidence == "low"` with `parse_error` naming the unterminated comment; plus `test_a_nested_backtick_does_not_move_the_depth` and `test_an_escaped_brace_in_a_regex_after_a_paren_is_masked`.
- **Status:** `done` — acceptance present: test test_a_nested_backtick_does_not_move_the_depth, test test_an_escaped_brace_in_a_regex_after_a_paren_is_masked — its named acceptance is present: test test_a_nested_backtick_does_not_move_the_depth, test test_an_escaped_brace_in_a_regex_after_a_paren_is_masked, test test_an_unterminated_block_comment_does_not_silently_delete_floors

### Z-247 — One floor that runs past the span cap downgrades every other floor in the file
- **Deepens:** Why is this whole file marked unreliable when only one of its two hundred functions is the one I cannot parse?
- **Analogy:** One condemned balcony condemns the building, and the notice is pinned to the lobby rather than to the balcony.
- **Where:** `analyzer/parse/brace.py:421` `if capped: confidence = "low"` sits **inside** the per-candidate loop, so a single candidate whose extent scan hit `FLOOR_SPAN_CAP` sets the rating for the whole `ParseResult` · `analyzer/parse/brace.py:412` `return limit, limit < last_line` hands back `start_line + FLOOR_SPAN_CAP` as the floor's `end_line`, so that one floor's `end_line` is a number the parser did not read and its interior slice is 2,000 lines of whatever follows · `analyzer/parse/brace.py:419` the complexity pass is then computed over that fabricated span, so the invented extent also invents a decision-point count.
- **Contract:** `none`; `confidence` stays one string per file, and the per-floor truth is carried by a new `truncated` flag on the `Floor` payload.
- **Size:** S
- **Risk:** `none`; `FLOOR_SPAN_CAP` is a documented constant with a reason (CLAUDE.md), and the fix changes who is blamed for hitting it, never the cap.
- **Acceptance:** `tests/test_parsers.py::BraceScannerTests::test_one_capped_floor_does_not_demote_the_others` — a fixture with one bounded function and one that never closes asserts the bounded floors keep `confidence == "medium"`, the capped floor carries `truncated`/`confidence == "low"`, and the file-level rating names the fraction of floors that were truncated.
- **Status:** `done` — acceptance present: test test_one_capped_floor_does_not_demote_the_others — its named acceptance is present: test test_one_capped_floor_does_not_demote_the_others

### Z-248 — An HTML page's inline functions lose their complexity and its district loses its debt and its clone twins
- **Deepens:** How tangled is the JavaScript inside this page, and which of these pages are copy-pasted from each other?
- **Analogy:** A warehouse district with no health inspection on record, no potholes counted, and no two buildings ever reported as twins — not because the district is healthy, but because it was never surveyed.
- **Where:** `analyzer/parse/markup.py:156` the inline `<script>` floor copy sets seven of the nine `Floor` fields — `name`, `kind`, `doc`, `line`, `end_line`, `loc`, `depth` — and drops `complexity` and `is_entrypoint` from the `parse_brace` result at `analyzer/parse/markup.py:151`. Verified: a page whose inline `compute()` has 20 `if`s and a `for` reports that floor's `complexity` as **0**, so `analyzer/testmap.py:161` `brace_complexity` is 0, `analyzer/testmap.py:164` `is_braced` is False and `analyzer/health.py:256` `max_complexity` reaches `analyzer/emit.py:1823` as `0` for the whole district · `analyzer/parse/__init__.py:206` `CODE_LANGUAGES` does not contain `html`, so `analyzer/parse/__init__.py:246` never debt-scans and never fingerprints a page — verified: an HTML comment `<!-- TODO: trim the widget -->` yields `debt == []` and `fingerprints == []`, while `markup.py`'s own module docstring records 284 pages / 152,362 lines in the reference repository.
- **Contract:** `none`; the two dropped fields are already in the `f/<id>.json` floor payload (see `analyzer/emit.py:2108`), and `b.debtMarkers` and the clone-twin list simply start carrying HTML entries.
- **Size:** M
- **Risk:** `none`; adding `html` to `CODE_LANGUAGES` populates existing fields, it does not add any, and `testmap.is_braced` keeps its "a function or method with ≥ 15 decision points, class totals are sums" definition.
- **Acceptance:** `tests/test_parsers.py::MarkupTests::test_inline_script_floors_keep_complexity_and_entrypoint` — a page with a 20-branch inline function reports that floor's `complexity >= 20` and an `is_entrypoint` for a function named `main`; plus `test_html_pages_carry_debt_and_fingerprints` asserting a `<!-- TODO -->` comment produces one debt marker and a repeated page produces a non-empty fingerprint list.
- **Status:** `done` — acceptance present: test test_inline_script_floors_keep_complexity_and_entrypoint — its named acceptance is present: test test_inline_script_floors_keep_complexity_and_entrypoint; test_html_pages_carry_debt_and_fingerprints also present (debt/fingerprints combined in `parse_html`, not by adding `html` to `CODE_LANGUAGES` — see #42 report)

### Z-249 — A notebook cell has no line number, so the notebook's plan is measured from its own base64
- **Deepens:** How big is this analysis, and what shape is it — or is the plot telling me about a PNG?
- **Analogy:** A building surveyed by its own scaffolding: add a photograph of the site to the folder and the floor plan changes, because the surveyor measured the wrapper.
- **Where:** `analyzer/parse/notebook.py:76` `line=0` and `analyzer/parse/notebook.py:77` `end_line=0` for every code cell, and `analyzer/parse/notebook.py:89`–`:90` the same for every markdown cell — there is no line in an `.ipynb` that corresponds to a cell, and `analyzer/metrics.py:138` `lines = sorted(n for n in (floor_lines or []) if n > 0)` therefore filters a notebook's entire floor list away · `analyzer/metrics.py:150` the fallback computes `mean_line = size / physical_lines` and the aspect from it, while `analyzer/parse/__init__.py:343` sets `physical_lines` by counting newlines in the **whole JSON wrapper**, base64 outputs included. Verified: a notebook with 3 logical lines of code and a 5.4 KB embedded PNG measures **11.89 × 5.59** m; the same cells with the output stripped measure **3.64 × 6.66** m — the same code, the same height, an inverted plot. `analyzer/emit.py:2165`–`:2166` ship that `"line": 0, "endLine": 0` onward, and `analyzer/parse/notebook.py:102` claims `confidence="high"` with no imports, no `class_count`, no `abstract_count` and no debt (verified on a notebook whose cells do `import os`, `from a.b import c`, define `class K` and carry `# TODO: tidy` — all four come back empty).
- **Contract:** `f/<id>.json` — a notebook floor's `line`/`endLine` stop being `0` and become offsets into the concatenated cell blob, matching every other floor; `Floor.loc` stops doubling as the slice length. Additive.
- **Size:** M
- **Risk:** **Building height is always logical source lines** — the notebook's height already is (cell source only, `analyzer/parse/notebook.py:24`), and this fix must change the *plan*, never the height; `physical_lines` may be reported but must never reach `height_for`.
- **Acceptance:** `tests/test_parsers.py::NotebookTests::test_a_cells_footprint_does_not_change_with_its_output` — the same cells with and without a 5 KB `image/png` output produce footprints within 2 % of each other, and both report `physical_lines` as the count of the cell blob; plus `test_notebook_cells_carry_imports_classes_and_debt`.
- **Status:** `todo`
- **Supersedes:** Z-092

### Z-250 — Clone detection fingerprints every language with the same keyword table
- **Deepens:** Are these two files really the same code, or do they merely use different words for it?
- **Analogy:** A witness sketch drawn with one alphabet compared against another by shape alone: `range` and `for` are the same stroke, and `record` and `let` are the same letter.
- **Where:** `analyzer/parse/__init__.py:251` `result.fingerprints = fingerprint(source)` — the call site names no language, so `analyzer/clones.py:168` `words = _KEYWORDS if keywords is None else keywords` always takes the shared table · `analyzer/clones.py:130` `LANGUAGE_KEYWORDS` holds nine real per-language tables and `analyzer/clones.py:140` `keywords_for` is the accessor, and **nothing in production calls it** — the table's own comment at `analyzer/clones.py:61` admits "no caller names a language yet" · the consequence is that a Go `range` loop, a Java `record` and a C# `var` are all folded to the placeholder `I` in one file and kept in another, so a genuinely copied block fingerprints differently from itself across a language boundary while a *non*-copy between two brace languages with no shared keyword can fingerprint as one.
- **Contract:** `none`; `ParseResult.fingerprints` and the `manifest.clones` pair set are data, not shape. `analyzer/clones.py:166` `MAX_SOURCE_BYTES` is unaffected.
- **Size:** S
- **Risk:** the pair set changes, so `tests/test_trade_and_clones.py` and any clone asserted in the golden fixture must be re-derived deliberately; the risk named in `fingerprint`'s own docstring is real — a language-blind fingerprint is what every stored city was built with.
- **Acceptance:** `tests/test_trade_and_clones.py::FingerprintKeywordTests::test_a_block_fingerprints_the_same_in_two_languages` — the same 20-line block in Go and in TypeScript produces at least one shared fingerprint when `keywords_for` is threaded through, and a genuinely different block produces none.
- **Status:** `done` — acceptance present: test test_a_block_fingerprints_the_same_in_two_languages — its named acceptance is present: test test_a_block_fingerprints_the_same_in_two_languages

### Z-251 — The JSON row counter walks the file one character at a time in Python
- **Deepens:** Why does one 2 GB lockfile dominate the whole build?
- **Analogy:** Counting the grain in an elevator one grain at a time, when the whole bin is already in the hopper.
- **Where:** `analyzer/parse/tabular.py:124` `for ch in text:` — a pure-Python per-character loop over the whole decoded stream, inside the single pass that is supposed to make a data file cost constant memory and constant time · `analyzer/parse/tabular.py:116` the incremental decoder hands it one 64 KiB chunk at a time, so the loop is the whole cost. Measured on a 9.9 MB JSON document: **1.11 s, ≈ 8.9 MB/s**; a 2 GB `composer.lock` is therefore ~225 s of pure Python before any other stage runs.
- **Contract:** `none`; `(largest, keys, depth)` is the exact return contract and must not change, including the "a key split across two chunks still counts" behaviour `analyzer/parse/tabular.py:116` exists to protect.
- **Size:** M
- **Risk:** the "a multi-gigabyte data asset must cost constant memory **and one pass**" promise at `analyzer/parse/__init__.py:325` is load-bearing; a `bytes.find`/`count` fast path must keep the single pass and the chunk-boundary correctness, and a rejected fast path must fall back to the character loop rather than guess.
- **Acceptance:** `tests/test_parsers.py::DataParserTests::test_large_json_row_count_is_not_quadratic_in_python` — a 4 MB synthetic document counts its rows under a wall-clock ceiling and matches the exact `(largest, keys, depth)` triple the character loop returns on the same bytes.
- **Status:** `todo`

### Z-252 — A data file's row count is trusted, not measured, and two implementations of it disagree
- **Deepens:** How many rows does this file actually have — and what happens if the middle of it is malformed?
- **Analogy:** A grain elevator whose scale is read once at the gate, rounded down, and stamped as the manifest; a ledger and a spreadsheet of the same shipment disagree by half.
- **Where:** `analyzer/parse/tabular.py:156` `elif depth == 2 and root_is_object and ch == "["` — only an array **directly** under a top-level key is tracked, so a `{"data":{"rows":[…]}}` wrapper falls through to the `keys` fallback and the silo measures 1 row. Verified: `{"data":{"rows":[5 objects]}}` returns `(0, 1, 0)` where `{"rows":[…]}` returns `(5, 1, 0)` · `analyzer/parse/tabular.py:68` `except csv.Error: pass` swallows a mid-file parse failure and returns a silently truncated count, which `analyzer/parse/tabular.py:224` then stamps `confidence="high"` on. Verified: a 4-data-row CSV with one NUL byte returns `rows=2, confidence="high"` · `analyzer/parse/tabular.py:228` `parse_data` is a second, divergent implementation of the same question: it re-reads the bytes with `json.loads` and inspects only top-level list values (`analyzer/parse/tabular.py:249`), and the same NUL byte makes it raise `_csv.Error`, which `analyzer/parse/__init__.py:286` turns into `generic_parse` at `confidence="low"` — the same file, two answers, one of them a confident lie.
- **Contract:** `none`; `rows` and `confidence` are the existing surface. A truncated count belongs in the `flags.notes` prose, not in a new key.
- **Size:** M
- **Risk:** **Building height is always logical source lines (or logical rows for data files)** — a wrapper-nested array must still count *rows*, never keys or bytes, and the fix must not let `parse_data`'s whole-document `json.loads` into the production path (that is the constant-memory promise).
- **Acceptance:** `tests/test_parsers.py::DataParserTests::test_a_nested_table_counts_rows_not_keys` (a `{"data":{"rows":[…]}}` document of 5 records measures 5, not 1) and `test_a_mid_file_csv_error_is_reported_not_truncated` (a NUL byte yields `confidence != "high"` **or** a `flags.notes` line saying the count stopped at row N — never a silent 2) plus `test_the_two_row_counters_agree` asserting `parse_data` and `parse_data_file` return the same `rows` for one fixture.
- **Status:** `todo`

### Z-253 — A floor is a name, a line and a kind, and three of those are decided by an accident of syntax
- **Deepens:** Which *definition* is the hard one — the method, or the closure nested three levels inside it?
- **Analogy:** A tower whose survey lists only its ground-floor tenancies: the mezzanines exist, they are the ones people work on, and the plan shows one lobby with everything stacked behind it.
- **Where:** `analyzer/parse/brace.py:414` `if depth != base: continue` emits a floor only at the shallowest declaration depth in the file, so a Java, C#, C++, Swift or Kotlin class contributes exactly one floor and **none of its methods** — verified: a `public class Widget` with six `public int sizeN()` methods yields one floor · `analyzer/testmap.py:162` `brace_complexity` is `max` over `fl.kind in ("function", "method")`, so a JVM file's complexity is 0 and `analyzer/testmap.py:164` `is_braced` is False for it file-wide · `analyzer/parse/python_ast.py:226` the same restriction on the other side: the floor loop walks `tree.body` and then, at `analyzer/parse/python_ast.py:236`, one level of class body only, so a closure or a nested function is not a floor at all and its decision points are folded into the enclosing function's count (verified: a module with `def outer` containing a 40-line `def inner` reports one floor) · `analyzer/parse/python_ast.py:65` `start = node.lineno` is the `def` line, so a decorated function's `@decorator` lines sit outside `[line, end_line)` and outside the interior slice (verified: `@decorator` + `@other(1, 2)` + `def target()` reports `line=3`) · `analyzer/parse/__init__.py:37` `depth` is documented as "0 = top level, 1 = nested", which is why no floor is ever `depth 2`.
- **Contract:** `f/<id>.json` — the floor payload's `depth` begins to carry real nesting (additive, and *not* to be confused with the frozen `depth` index column, which is import depth per Z-019), and `d/<id>.json`'s `braced`/`braceComplexity` become non-zero for JVM files. No new key, no new bit.
- **Size:** M
- **Risk:** floor counts change for every brace and Python file, so `tests/test_parsers.py`, the golden fixture and the facade's window-row count all move together; the depth field must not be renumbered, and `testmap.is_braced`'s documented "a function or method with ≥ 15 decision points — class totals are sums, not one definition" must survive the change.
- **Acceptance:** `tests/test_parsers.py::BraceScannerTests::test_class_methods_become_floors_at_depth_one` — a Java class with three methods yields one `kind="class"` floor at `depth=0` and three `kind="method"` floors at `depth=1`, and the file's `brace_complexity` is the max over the methods, not 0; plus `tests/test_parsers.py::PythonParserTests::test_a_closure_is_its_own_floor` and `test_a_decorator_is_inside_the_floor_span`.
- **Status:** `todo`

### Z-254 — A 3.10 `match` statement costs the file its whole floor plan, and scores 0 where it is understood
- **Deepens:** This module has forty floors in my editor and none in the city — what did the parser give up on, and did it tell me?
- **Analogy:** A surveyor who puts down the instrument at one unfamiliar symbol and returns a blank sheet with no note attached.
- **Where:** `analyzer/parse/python_ast.py:213` `tree = ast.parse(source)` — on the Python this project runs (**3.9**), a `match` statement is a `SyntaxError`, and `analyzer/parse/__init__.py:286` catches it and returns `generic_parse` with `parse_error="SyntaxError: invalid syntax"` and `confidence="low"`. Verified: a module with a top-level `def dispatch(cmd)` containing a three-case `match` returns **0 floors, 0 imports, `confidence="low"`** — and because the fallback carries no `imports`, the module becomes an import-graph leaf, which is what makes it read as an orphan candidate, a zombie and a pass-through module at once · `analyzer/parse/python_ast.py:125` `_COMPLEXITY_NODES` has no `ast.Match`, so even where the interpreter can parse one (3.10+), a 400-case `match` contributes 0 decision points and the function is never braced — the docstring at `analyzer/parse/python_ast.py:133` already says "no match-case yet".
- **Contract:** `none`; `ParseResult.parse_error` and `confidence` are the existing surface, and the fix is a *detection* rule (`match`/`case` at the head of a logical line → a named degraded parse) plus `ast.Match` added to `_COMPLEXITY_NODES` behind a `hasattr(ast, "Match")` guard so 3.9 stays importable.
- **Size:** M
- **Risk:** the analyzer must run on 3.9 with no third-party package, so any `ast.Match` reference has to be guarded; and a degraded parse must **lower** the stated confidence and name the construct rather than quietly reporting `high` with no floors.
- **Acceptance:** `tests/test_parsers.py::PythonParserTests::test_a_match_statement_is_reported_not_silently_flattened` — a module using `match` either returns floors with the case count reflected in `complexity`, or returns `confidence == "low"` with a `parse_error` naming `match`; and it must never return `confidence == "high"` with zero floors.
- **Status:** `done` — acceptance present: test test_a_match_statement_is_reported_not_silently_flattened — its named acceptance is present: test test_a_match_statement_is_reported_not_silently_flattened

### T4 — Performance, memory & scale

The work is quadratic in places it does not need to be, and the build cannot say where its seconds went. Nothing here changes a number the reader sees — every item asserts byte-identical or value-identical output.

### Z-255 — Count the co-change pairs without hashing a two-string tuple 19 900 times a commit
- **Deepens:** Why is the co-change pass the longest thing in the build, when no single commit in this repository touches more than 200 files?
- **Analogy:** A surveyor measuring every possible distance between two survey stakes on a 200-stake line — 19 900 tape measures for one plot.
- **Where:** `analyzer/gitmeta.py:281-284` the `for i in range(len(paths))` / `for j in range(i + 1, ...)` double loop — `k(k-1)/2` iterations and one `(str, str)` tuple allocation plus two dict probes each, for `k` up to `BULK_ABSOLUTE_CAP` · `analyzer/gitmeta.py:279` the `if len(index.coupling) < MAX_COUPLING_PAIRS` gate, read once per commit and therefore never able to stop a single commit mid-loop · `analyzer/gitmeta.py:33` `MAX_COUPLING_PAIRS = 200_000`, the only disclosure of the cap.
- **Contract:** `none` — `GitIndex.coupling`'s key type is internal, and every reader (`analyzer/metrics.py:872`, `analyzer/architecture.py:418`, `analyzer/emit.py:2298`) already unpacks `(path_a, path_b)`.
- **Size:** M
- **Risk:** `bridges.json` and the `centrality` percentile both read this dict, so the pair multiset, its counts and its iteration order must be bit-identical.
- **Acceptance:** `tests/test_gitmeta.py::GitIndexTests.test_coupling_pairs_match_a_combinations_reference` — a fixture with one 200-file commit and one 20-file commit, asserting the rebuilt dict equals `dict(Counter(combinations(paths, 2)))` and that the cap still admits a whole commit or skips it whole.
- **Status:** `done` — acceptance present: test test_coupling_pairs_match_a_combinations_reference — its named acceptance is present: test test_coupling_pairs_match_a_combinations_reference

### Z-256 — Hoist `datetime` out of the per-commit ISO parse and memoise the date string
- **Deepens:** How many distinct dates does this repository's history actually have, and why do we re-parse one per commit?
- **Analogy:** A clerk opening the same ordinance book at the same page for every one of 200 000 entries in the register.
- **Where:** `analyzer/gitmeta.py:351` `import datetime as _dt` inside `_iso_to_ts` (inside the `try`, after `iso.replace` has already run) · `analyzer/gitmeta.py:356` the same import repeated in the `except ValueError` fallback — both execute per commit, via `analyzer/gitmeta.py:264` `ts = _iso_to_ts(iso_date)`, once for every commit in the log · `analyzer/gitmeta.py:268` `dates_seen.add(iso_date[:10])`, a second per-commit string slice of the same value.
- **Contract:** `none`.
- **Size:** S
- **Risk:** `none` — `datetime.fromisoformat` is a pure function of its argument, so a module-level import plus a `{iso: ts}` memo returns the identical float; no path, id or timestamp in the output can move.
- **Acceptance:** `tests/test_gitmeta.py::GitIndexTests.test_iso_memo_matches_a_fresh_parse_per_commit` — a 12-commit fixture asserts every `FileGit.first_ts`/`last_ts` equals the value from a per-call `datetime` parse, and that `index.active_dates` is unchanged.
- **Status:** `done` — acceptance present: test test_iso_memo_matches_a_fresh_parse_per_commit — its named acceptance is present: test test_iso_memo_matches_a_fresh_parse_per_commit

### Z-257 — Make `imports_resolved` a set at the writer and the two readers
- **Deepens:** A file that a thousand modules import — how many times is each of those thousand edges checked against what we already recorded?
- **Analogy:** Checking a city's address book one entry at a time to discover you already have it.
- **Where:** `analyzer/metrics.py:865-866` `if target not in record.imports_resolved: record.imports_resolved.append(target)` — a list membership test inside the per-edge loop, so a hub with 1 000 importers pays Θ(deg²) string comparisons, and this is the **only** thing standing behind the claim at `analyzer/emit.py:2355` ("The list is deduplicated and complete per source up to the cut") · `analyzer/architecture.py:418` `if path_b in a.imports_resolved or path_a in b.imports_resolved` — two more list scans, once per candidate co-change pair · `analyzer/metrics.py:314` the `imports_resolved: list[str]` declaration that made all three sites lists.
- **Contract:** `none` as long as the field stays a sequence: keep `imports_resolved` a `list` in first-seen order and add a companion `imports_resolved_set: set[str]` written at the same moment, so `emit.py:2335`'s emitted edge order and `architecture.py:297`'s `len()` are untouched.
- **Size:** S
- **Risk:** `imports.json` is byte-compared under `--encrypt`, so insertion order is load-bearing — the set must be a *membership index*, never the emitted sequence.
- **Acceptance:** `tests/test_emit.py::IndexColumnTests.test_imports_edges_are_byte_identical_with_the_membership_set` — a fixture with a 12-module fan-in, asserting `imports.json` bytes and `importsOut` per building are unchanged and that no duplicate edge appears.
- **Status:** `todo`
- **Supersedes:** Z-048

### Z-258 — Replace the per-cycle Θ(k²) big-integer OR with one union and one mask
- **Deepens:** This file sits in a 400-file import cycle — how many 6 kB integer ORs does the blast radius cost, and is that still "near-linear"?
- **Analogy:** Shuffling a 50 000-card deck once for every card in it, when shuffling the deck once and setting one card aside is the same answer.
- **Where:** `analyzer/health.py:539-543` `for other in members:` nested inside `for rel in members:` — `k(k-1)/2` full-width N-bit ORs per cycle, on ints up to `N` bits wide · `analyzer/health.py:530-532` `outside_files |= files_of[source]` — one more N-bit OR per condensation edge, on a graph where a 50 000-file chain has 50 000 such edges · `analyzer/health.py:28` the module docstring's own claim, "Exact, and near-linear", which describes a *residency* property and says nothing about the OR count.
- **Contract:** `none` — `impact` and `impact_folders` are unchanged integers, and `index.json`'s `impact` column is already emitted.
- **Size:** M
- **Risk:** `impact` is an exactness claim (CLAUDE.md's blast-radius invariant). The invariant-safe form: compute `cycle_files = OR of file_bit[m] for m in members` **once**, then `reach_files = outside_files | (cycle_files & ~file_bit[rel])`; because `file_bit` is injective and `folder_bit` is a function of `rel`, masking by one's own bit is provably identical to OR-ing every other member. Assert equality against the current implementation on a synthetic 5-node cycle, not only on the golden repo.
- **Acceptance:** `tests/test_health.py::PureFunctionTests.test_cycle_reach_equals_the_masked_union` — builds cycles of size 1, 2, 5 and 12 sharing folders and asserts every `impact`/`impact_folders` equals the current double loop's value.
- **Status:** `todo`

### Z-259 — Closed form for the ownership Gini instead of a k × k pair scan
- **Deepens:** How concentrated is authorship in this folder, and why does answering it cost one comparison per pair of authors?
- **Analogy:** Weighing every author against every other author to find the one number that only needs each author weighed once.
- **Where:** `analyzer/owners.py:82` `spread = sum(abs(a - b) for a in positive for b in positive)` — a full k × k double loop (and the pair sum is symmetric, so half of it is redundant) · `analyzer/owners.py:228` `record.ownership_gini = ownership_gini([...])` — once per file · `analyzer/owners.py:213-214` `analysis.folder_ownership_gini = {folder: ownership_gini(...)}` — again per folder, over the folder's whole author set.
- **Contract:** `none`.
- **Size:** S
- **Risk:** `ownershipGini` is an `index.json` column and a district-bar value, both rounded to 4 places. Both call sites pass **integers** (`record.authors` values are added-line counts), so `Σ|a−b|` is an exact integer and the closed form `2·Σᵢ(2i − k + 1)·xᵢ` over the ascending sort is the same integer, not an approximation of it; keep the explicit loop as a fallback for a non-integer input rather than silently changing a float.
- **Acceptance:** `tests/test_people.py::OwnershipGiniTests.test_closed_form_matches_the_pairwise_sum_on_random_shares` — 300 seeded integer share vectors of every size 0…12, asserting `round(..., 4)` equality with the current implementation.
- **Status:** `todo`

### Z-260 — One signal-position table for the delta, and a validated baseline row
- **Deepens:** Since the last build, which signals did this file gain — and how many string comparisons did the answer cost?
- **Analogy:** Re-reading the index of a book from the front for every entry, then hitting a page that is torn out.
- **Where:** `analyzer/history.py:249` `was = bool(old_bits & (1 << names.index(name)))` — a `list.index` scan of `names` for every (file, signal) pair, on top of the `if name not in names` scan at `analyzer/history.py:247`; with 15 signals that is Θ(files × signals²), about 22 M string comparisons per delta pass at 50 000 files · `analyzer/history.py:237` `old_loc, old_bits = int(old[0]), int(old[1])` — the one place the baseline's per-file tuple is unpacked without the shape check `analyzer/grades.py:186` (`if not isinstance(old, (list, tuple)) or len(old) < 2`) that `at_baseline` already applies to the identical structure · `analyzer/history.py:45-62` the 15-name `SIGNALS` tuple, whose order is the append-only bit order.
- **Contract:** `none` — a signal a baseline never recorded must still report "not evaluated", never "gained", so the table maps name → position and a name absent from it is skipped exactly as `names.index` skips it today.
- **Size:** S
- **Risk:** `history.SIGNALS` is append-only (CLAUDE.md) — build the position dict from `SIGNALS`, never from a literal, and a malformed `old` row must skip that file with a note rather than raise mid-build.
- **Acceptance:** `tests/test_insights.py::HistoryTests.test_delta_matches_a_baseline_dict_lookup_and_survives_a_short_row` — a baseline whose `files` entry has three elements and a second with one, asserting the file is skipped with a note and that every surviving file's `delta`/`became` match a `{name: position}` reference.
- **Status:** `todo`

### Z-261 — One grouping pass and one reusable sort in `report.py`
- **Deepens:** Which folders are the ones over budget, and why does the text report rescan the whole city once per folder and re-sort it once per question?
- **Analogy:** A census taker walking every street of the city to fill in one district's return, then doing it again for the next district.
- **Where:** `analyzer/report.py:120` `members = [f for f in files if f.district == district.key]` inside `for district in layout.districts:` at `analyzer/report.py:118` — Θ(districts × files), 320 × 50 000 = 16 M comparisons per pass, and `analyzer/emit.py:1335-1339` already fixed exactly this in the manifest and says so in a comment ("scanning every file for every district is O(districts x files)") · `analyzer/report.py:114-115` the `top(pred, key, limit)` closure — a fresh full `sorted` over the filtered population per signal, for roughly twenty signals · `analyzer/report.py:212` one of those call sites.
- **Contract:** `none` — `zion.py report` renders a dict, not a manifest.
- **Size:** S
- **Risk:** the twenty lists are ranked independently with different keys, so each `sorted` is irreducible; the one free win is the district grouping, which must produce the same `members` order (`analysis.files` order) so `_experts`' author ordering and the top-three slice do not move.
- **Acceptance:** `tests/test_insights.py::ReportTests.test_grouped_district_members_match_the_rescanned_list` — a 40-file, 9-district fixture asserting every district's `experts`, `tested` and `files` are identical before and after, and that `members` order equals `analysis.files` order.
- **Status:** `todo`

### Z-262 — Build the manifest once, and read the README once
- **Deepens:** How much of the build is computing the same manifest twice, and how many times does a build open the same README to name the city?
- **Analogy:** Drafting the whole city report, binning it, and drafting it again an hour later because the second one has to be dated.
- **Where:** `analyzer/emit.py:2248` `manifest = build_manifest(...)` — the first call, whose return value is discarded, whose only surviving effect is the string-table ids the chunk records already reference · `analyzer/emit.py:2417` the second call with `measured_caps`, which re-derives the whole city: `_street_names` (two full `layout.districts` scans per street, `analyzer/emit.py:1279` and `analyzer/emit.py:1285`) and `_orientation` (`analyzer/emit.py:1214` `_experts(analysis.files, …)`, an expert roll-up over every file) · `analyzer/emit.py:1211` `strings.add(_readme_purpose(analysis, layout)) if _readme_purpose(analysis, layout) else -1` — the function is called twice on one line and each call re-reads and re-parses candidate READMEs from disk at `analyzer/emit.py:1075`, so a build reads the root README four times.
- **Contract:** `none` — `manifest.caps` (`analyzer/emit.py:1559`) and `manifest.stringTable` (`analyzer/emit.py:2418`) are the only two keys that legitimately differ between the two calls.
- **Size:** M
- **Risk:** the first call is not redundant: it is what allocates the string-table indices the `d/*.json` records point at, so **removing** it would renumber every id in the city. The invariant-safe form is to keep the first call and reuse its result, patching only `caps` and `stringTable` on the second — output is then identical by construction.
- **Acceptance:** `tests/test_emit.py::EmitTests.test_manifest_is_byte_identical_when_built_once` — byte-compares `city.json` and every `d/*.json` against a pre-change build of the same fixture, and asserts `read_text` on the root README is called at most once.
- **Status:** `todo`

### Z-263 — Prune the artifacts a build stopped writing
- **Deepens:** I turned co-change off and the single-file city still carries yesterday's bridges — which number is the city actually asserting?
- **Analogy:** A gate closed in last night's reorganisation, still standing on this morning's plan with yesterday's crowd behind it.
- **Where:** `analyzer/emit.py:2297` `if analysis.flags.coupling and analysis.git is not None:` — `bridges.json` is written only when the flag is on, and `analyzer/emit.py` contains no `os.unlink`, `os.remove` or `shutil.rmtree` at all, so the previous build's file survives in the output directory · `analyzer/emit.py:1569` `"bridges": "bridges.json" if flags.coupling else None` — the manifest already says the city has no bridges, while the file is still on disk · `analyzer/emit.py:2506` `for extra in ("index.json", "ext.bin", "bridges.json", "imports.json"):` — `build_single_file` globs whatever is on disk and inlines it, so the stale table reaches the standalone document too.
- **Contract:** `none` — `manifest.bridges` is already `None`; this removes a file the manifest no longer points at. Do **not** reuse `manifest.caps` (added by Z-062) for the notice — a pruned file is not a cap that fired.
- **Size:** S
- **Risk:** a reader with a cached `city.html` and a freshly rebuilt `out/` would find the artifact gone; that is the point, and the viewer already tolerates a missing optional payload (it is fetched by name from `manifest`).
- **Acceptance:** `tests/test_emit.py::EmitTests.test_stale_bridges_is_removed_when_coupling_is_off` — build with coupling, rebuild the same output dir with it off, and assert `bridges.json` is absent and the single-file payload's keys do not include it.
- **Status:** `todo`

### Z-264 — Say which stage spent the build's seconds
- **Deepens:** This build took 41 seconds — which stage spent them, and can the next one be compared to this one?
- **Analogy:** A delivery docket that records the total weight and nothing about which pallet was heaviest.
- **Where:** `zion.py:183-186` the only two clocks in the pipeline, `elapsed_analysis` and `total`, both wall-clock around a call that hides six stages · `analyzer/emit.py:2398` `started = _time.time()` and `analyzer/emit.py:2406` `crypto_seconds` — the single stage timer in the tree, and it measures only AES-GCM · `zion.py:220-221` the two lines that print those totals, so a slow build cannot be attributed to walk, git, metrics, layout or emit.
- **Contract:** new additive manifest key `manifest.stages` — `{walk, git, metrics, layout, emit}` in seconds, filled from the analysis object's own stage clocks; `zion.py` prints the same table. Every existing key is untouched.
- **Size:** M
- **Risk:** the `manifest.stages` map must be additive and excluded from the byte-identical geometry comparison CLAUDE.md requires between plain and encrypted builds — a `dict` of floats is a manifest-only key, like `caps`, and must not perturb any coordinate or id.
- **Acceptance:** `tests/test_emit.py::ManifestExtensionTests.test_stages_is_present_and_additive` — asserts the six stage clocks sum to within the total, that `stages` is absent from `d/*.json` and `f/*.src`, and that a plain and an encrypted build differ in `stages` only by their values.
- **Status:** `todo`

### Z-265 — Rebuild only the part of the city a switch actually changed
- **Deepens:** I switched off lit windows — why did every archetype, both detail tiers and all thirty-two rooftop clusters have to be re-placed?
- **Analogy:** Closing one shop in a shopping centre and rebuilding the whole precinct around it.
- **Where:** `viewer/js/main.js:2416-2421` `rebuildCity` opens with `new CityMesh(THREE, state.source)` and the comment that the Keys panel "filters at build time" · `viewer/js/main.js:2450-2453` `scene.remove(previous.group); disposeGroup(previous.group); context.city = mesh;` — the previous `CityMesh` is discarded whole, and `viewer/js/city.js:754-1143` `build()` is a 390-line single function with 36 `_add*` call sites over 30 distinct helpers and ~24 candidate arrays, so no cluster is independently refreshable · `viewer/js/city.js:386-392` the 32 prefixes in `PROP_PREFIXES`, each an `InstancedMesh` the rebuild re-derives, alongside `viewer/js/city.js:870` one instanced mesh per archetype per LOD tier · `viewer/js/main.js:2466` `context.grid = new CollisionGrid(shown)`, a fresh grid over every building on the same path.
- **Contract:** `none` — the draw-calls gate is a property, and this must not raise or lower it: one `InstancedMesh` per (archetype × tier × cluster) before and after.
- **Size:** L
- **Risk:** **LOD is a function of the camera** and `refreshResident` must still rebuild on travel (`lod-follows-camera`) — a partial rebuild must be chosen by *which option changed*, never by whether the camera moved, or the near/far ranking freezes. `rebuildCity` is the one funnel for streaming, LOD, the Keys panel, the History slider and lens changes; all five callers must keep reaching it.
- **Acceptance:** a new `check('partial-rebuild-draw-calls', …)` in `viewer/js/main.js::runSelfTest` that switches `lit_windows` off, asserts the roof-prop cluster's `instanceMatrix` array is the *same object* as before (proving it was not re-derived) and that `draw-calls` is unchanged.
- **Status:** `todo`

### Z-266 — Ask the resident set a question when it changes, not sixty times a second
- **Deepens:** I'm standing in the city looking at one building — why does the frame budget go to re-finding the building I'm already facing?
- **Analogy:** A doorman who checks the same guest list against the same name badge on every one of the sixty frames a second.
- **Where:** `viewer/js/main.js:4857` `refreshResident();` — entered unconditionally on every frame of `frame()` (`viewer/js/main.js:4810`), and the function is `async` (`viewer/js/main.js:3647`) so each call allocates a promise and awaits a round trip whose only real guard is `viewer/js/main.js:3648` `if (rebuilding || !context.streamer) return;` · `viewer/js/stream.js:58-66` `update()`'s early-out, which already knows whether the camera moved and throws that answer away on a promise · `viewer/js/main.js:4894` `const building = context.resident.find((b) => b.rel === context.walk.target.rel);` inside `updateWalkPrompt()`, called from `viewer/js/main.js:4849` on every walk-mode frame — a linear scan of the whole resident set, up to `MAX_RESIDENT_BUILDINGS = 20 000` (`viewer/js/stream.js:11`) comparisons per frame, exactly the population `bench/results.md:40` reports.
- **Contract:** `none`.
- **Size:** M
- **Risk:** the LOD rebuild itself is rate-limited by `viewer/js/main.js:3675` (`moved && !state.tourFrozen && now - lodRebuiltAt > 600`) and that limiter is load-bearing for `lod-follows-camera`; the fix must keep the rebuild path and the limiter byte-for-byte and only stop the *poll* from running unconditionally.
- **Acceptance:** a new `check('resident-lookup-is-a-map', …)` in `viewer/js/main.js::runSelfTest` that walks to a building, asserts the lookup is O(1) by construction (a `Map` keyed by `rel`, rebuilt only where `viewer/js/main.js:3670` replaces `context.resident`) and that `lod-follows-camera` is still green.
- **Status:** `todo`

### Z-267 — Dispose the depth material with the mesh it belongs to
- **Deepens:** Every time the city rebuilds, does the GPU lose a few more materials, and who is counting?
- **Analogy:** Replacing the scaffolding on a building and leaving the old timbers stacked behind it, one stack per renovation.
- **Where:** `viewer/js/main.js:2400-2408` `disposeGroup` — traverses and disposes `node.geometry` and `node.material` (and `node.material.map`) but never `node.customDepthMaterial`, which is exactly the field set on the next line of evidence · `viewer/js/facade.js:428-438` `makeMassingDepthMaterial` returns a **new** `THREE.MeshDepthMaterial` on every call (only the compiled shader is shared, via `customProgramCacheKey`), and it is called per mesh at `viewer/js/city.js:898` (every near-tier archetype with `castShadow`), `viewer/js/city.js:1174` (roof props) and `viewer/js/city.js:1225` (cranes) · `viewer/js/main.js:2452` `disposeGroup(previous.group)`, the one call site, on every `rebuildCity`.
- **Contract:** `none` — the shadow pass is unchanged, so no rendered pixel and no draw call moves.
- **Size:** S
- **Risk:** **Level of detail is a function of the camera**, so `refreshResident` rebuilds on travel; a leak bounded by a handful of materials per rebuild becomes unbounded over a long tour. Disposing must not touch `customDepthMaterial` on anything still in the scene — only the group being torn down.
- **Acceptance:** a new `check('no-leaked-depth-materials', …)` in `viewer/js/main.js::runSelfTest` that forces several `rebuildCity` cycles, counts `MeshDepthMaterial`s in `THREE`'s dispose registry before and after, and asserts the count returns to its baseline.
- **Status:** `todo`

### Z-268 — Index the region rects once instead of per street segment
- **Deepens:** How many streets does this city have, and why does naming each one scan every region in the plan?
- **Analogy:** Finding the postbox for a street by walking the entire district, once for every house on that street.
- **Where:** `viewer/js/city.js:3018-3026` `regionLevelAt` — a linear scan of `regions` per point, and it is the **one** function every "how high is the ground here" question routes through (`viewer/js/city.js:3010-3016` says so) · `viewer/js/city.js:2665` `const y = roadLevel(regions, cls, x + w / 2, z + h / 2) + …` inside `_addStreets`' per-segment loop, so the cost is Θ(streets × regions) · `viewer/js/city.js:1996` `const base = plinthTop(regionLevelAt(regions, x, z));` — once per harbour slot, and `analyzer/emit.py:1224` `HARBOUR_SLOT_LIMIT = 24` bounds only that one.
- **Contract:** `none` — `manifest.regions` carries `level` and `parent` (CLAUDE.md's plinth contract), and the viewer resolves rather than re-derives. The **innermost**-level rule (`city.js:3022` `if (region.level <= level) continue;`) is the semantics to preserve exactly.
- **Size:** M
- **Risk:** the three call sites are inside `_addStreets`, `_addRegions` and `_addHarbour`, which run once per `build()` — so a spatial index has to be built once per mesh and handed to all three, and the tolerance-free `>=`/`<=` containment test must stay as it is or a road changes plinth.
- **Acceptance:** a new `check('road-level-matches-a-linear-scan', …)` in `viewer/js/main.js::runSelfTest` that compares the indexed level against a brute-force `regionLevelAt` for every street segment and every harbour slot, on a city with at least three nesting levels.
- **Status:** `todo`

### Z-269 — Compile a query once behind `countFor` instead of walking `index.json` per call
- **Deepens:** How many buildings does this repository have that are both hotspots and tested — and what did answering that cost?
- **Analogy:** Re-reading the whole city directory, one page at a time, for each question the report asks.
- **Where:** `viewer/js/main.js:311-315` `countFor(query)` — `compileQuery(query)` then `runQuery(context.facetIndex, …)`, i.e. a parse plus a full walk of every `index.json` row, with no memo of any kind · `viewer/js/main.js:6418` `const qualifying = spec && spec.query ? (countFor(spec.query) || 0) : null;` — inside the `for (const id of ['zombie', 'reverts', 'cohesion'])` legend check, so three more full walks · `viewer/js/main.js:5923` `countFor(\`district:${state.source.s(district.key)}\`)` — a fresh full walk per district, on top of the fixed set at `viewer/js/main.js:5917-5920` and `viewer/js/main.js:6579-6580`; note that the *production* guide already does this correctly in one pass at `viewer/js/main.js:327-341` `syncGuideCounts`, which is the shape to copy.
- **Contract:** `none` — a memo over `(query)` returning the same integer.
- **Size:** S
- **Risk:** `countFor` is called from the self-test, so a stale cache across a rebuild or a History-slider change would make a check read a number from the wrong city; key the memo on the query **and** invalidate it wherever `context.facetIndex` is replaced.
- **Acceptance:** a new `check('count-for-is-memoised', …)` in `viewer/js/main.js::runSelfTest` that wraps the index iterator, calls `countFor('is:hotspot')` twice, and asserts exactly one full traversal and two identical counts.
- **Status:** `todo`

### Z-270 — Cache the go-to candidate list and score it off the keystroke path
- **Deepens:** I typed four characters into the finder — why did it rebuild the candidate list and score fifty thousand files on every one of them?
- **Analogy:** Re-printing the whole address directory, then re-reading all of it aloud, for each letter of the name.
- **Where:** `viewer/js/palette.js:74` `this.items = this.host.candidates().map((item) => ({ ...item, hay: item.text.toLowerCase() }));` — a spread copy plus a lowercased copy of every candidate, re-materialised on **every** `open()` even though `host.candidates()` cannot change while the palette is closed · `viewer/js/palette.js:58` `this.input.addEventListener('input', () => this.search());` — the synchronous handler, with no debounce and no incremental narrowing · `viewer/js/palette.js:96-104` `search()` — `fuzzyScore` against all of `this.items`, then a full `sort` of every survivor, then `slice(0, MAX_RESULTS)`; over the 50 000-file city (`bench/results.md:40`, 19 880 resident) that is a full pass and a full sort per character typed.
- **Contract:** `none` — the result list and its order must be identical, including the "folders first on an empty query" tiebreak at `palette.js:101` and the `MAX_RESULTS` cut.
- **Size:** M
- **Risk:** a memo of `candidates()` goes stale when a chunk streams in or a History-slider move changes the city; the cache must be dropped on the same events that already invalidate `state.source.buildings` (`viewer/js/main.js:3671`), and an emptied cache must be observably identical to a cold one.
- **Acceptance:** a new `check('palette-candidates-are-cached', …)` in `viewer/js/main.js::runSelfTest` that counts `host.candidates()` calls across one `open()`/`close()`/`open()` cycle and asserts one, then types two characters and asserts the result order equals the uncached reference.
- **Status:** `todo`

### T5 — City form, 3D storytelling & ground plan

Numbers that ship on every record and reach no form. This is the track that turns measurements the analyzer already emits into something that completes "X looks like Y because Z" — on the plot, on the roofline, or on the ground plane.

### Z-271 — One budget per prop cluster, ranked by that cluster's own signal
- **Deepens:** There are two thousand hazard barriers on screen and not one warning lamp — what did the cap actually cut, and in what order?
- **Analogy:** Nineteen prop clusters share one 2 000-instance allowance today, and every one of them spends it in the order the buildings happened to arrive; a per-cluster budget ranked by that cluster's own number means a repository with 2 000 zombies can no longer use up the city's health-prop allowance before the first defect lamp is drawn.
- **Where:** `viewer/js/city.js:129` `const MAX_HEALTH_PROPS = 2000;` — the single number nineteen clusters share · `viewer/js/city.js:1585` `_addBarriers` slices candidates in push order (district order, then path order), so severity is never consulted · `viewer/js/city.js:2396` `_addKerb`'s `pieces.slice(0, MAX_KERB_PIECES)` is a different ordering again · `viewer/js/city.js:1802` `_addDebtTags` budgets by summed marker count rather than by building · `viewer/js/city.js:1159` roof props, `:1211` cranes and `:1268` beacons each sort by a *third* rule (tallest, tallest, hottest)
- **Contract:** `manifest.caps` gains one row per truncated cluster (ids `props:<cluster>`, appended to `emit.py:785 CAP_ORDER`), each carrying `kept`, `dropped` and the ordering that decided it; no new `LEGEND_SPEC` id — the disclosure rides the existing `hotspots`, `oversized`, `orphans`, `cycles`, `knowledge`, `untested`, `complexity`, `violations`, `codeowners`, `bugprone`, `debt`, `codes`, `defects`, `hubs`, `zombie` and `reverts` rows, whose `viewer/js/main.js::LEGEND_KEYS` entries gain a `+N not drawn` suffix.
- **Size:** M
- **Risk:** the `draw-calls` gate (`viewer/js/main.js:6809`) — nineteen per-cluster budgets must still be one instanced mesh each, so draw calls stay a function of the feature set and never of building count.
- **Acceptance:** `check('prop-caps-ranked', …)` in `viewer/js/main.js::runSelfTest`, asserting for every truncated cluster that each drawn instance outranks every dropped candidate under that cluster's own ordering, plus `tests/test_emit.py::CapRowTests::test_a_truncated_layer_says_what_it_cut_and_in_what_order`.
- **Status:** `done` — acceptance present: check prop-caps-ranked — its named acceptance is present: check prop-caps-ranked

### Z-272 — Say out loud when a layer was demoted to the far tier
- **Deepens:** Why has this neighbourhood lost every crane, lamp and hazard barrier when I am standing directly over it?
- **Analogy:** A demotion marker — a small chevron at the kerb of every building on the far tier — so a repository that lost its storytelling to `MAX_DETAILED` says so on the ground instead of looking merely quiet.
- **Where:** `viewer/js/city.js:806` `const detailed = rank < MAX_DETAILED && (!cameraXZ || entry.distance <= lodNear);` — the only gate, and it is per building · `viewer/js/city.js:968` the first `if (detailed && …)` candidate push, with eighteen more of the same shape; only `city.js:1032` (baseline ghosts) and `city.js:1073` (note pins) are tier-free · `viewer/js/city.js:124` `const MAX_DETAILED = 6000;` is the global that decides it
- **Contract:** `manifest.caps` gains a `demoted` row (`emit.py::_caps`) counting how many of this build's buildings fell to the far tier, and the City Guide's existing note line for the affected rows reads it; no new `LEGEND_SPEC` id and no new `LEGEND_KEYS` row.
- **Size:** M
- **Risk:** the prop-cluster implication in **both** directions (CLAUDE.md:205) — a marker standing where a cluster qualified for nothing would be a layer built for no repository, so the self-test must assert absence as well as presence.
- **Acceptance:** `check('far-tier-says-so', …)` in `viewer/js/main.js::runSelfTest`, asserting that with a resident set above `MAX_DETAILED` at least one far-tier building carries the marker and that a repository under the cap carries none.
- **Status:** `todo`

### Z-273 — `LENS_BANDS` for every lens, and a key that stops hand-writing its gradient
- **Deepens:** The filter key says "stable → hottest" in a gradient the city never paints with — is the swatch the same ramp the buildings carry?
- **Analogy:** One table of bands, so every lens is counted by the key the way `instability` is, and no chip is a CSS string typed by hand beside the lerp it describes.
- **Where:** `viewer/js/city.js:711` the `heat` lens hand-rolls `out.set(0x4b5563).lerp(new THREE.Color(0xff4d2e), value)` · `viewer/js/city.js:720` `territory` lerps `0x26282d`→`0xffc24a` on `sqrt(share)`, `city.js:728` `downtown` lerps `0x2a2c31`→`0x8fd6ff`, `city.js:705` `era` picks one of three literals · `viewer/js/main.js:2063` writes `'linear-gradient(90deg,#4b5563,#ff4d2e)'` as a string, `main.js:2065` the downtown one, `main.js:2072` the territory one — three typed copies of three lerps · `viewer/js/city.js:1920` `_addRevertMarks` runs a fourth unrelated `cool`→`hot` lerp, and `HEALTH_COLOURS.hotspot` (`city.js:199`) is literally the `heat` ramp's hot end
- **Contract:** `viewer/js/city.js::LENS_BANDS` (`city.js:223`) gains `heat`, `era`, `territory` and `downtown` rows, and `viewer/js/main.js::renderLensKey` (`main.js:1996`) loses its four hand-written branches; no `LEGEND_SPEC` id changes, and `LEGEND_KEYS.heat` / `.downtown` / `.reverts` gain the band swatch list instead of one flat colour.
- **Size:** M
- **Risk:** the `deeper-lenses-keyed` check (`viewer/js/main.js:6661`) asserts the lens key sums to `context.resident.length` — four newly banded lenses must be counted there, not silently skipped.
- **Acceptance:** `check('every-lens-has-bands', …)` in `viewer/js/main.js::runSelfTest`, asserting every `#lens-select` value has a `LENS_BANDS` entry, that `deeper-lenses-keyed` still passes with four more lenses counted, and that no `renderLensKey` branch writes a `linear-gradient` string.
- **Status:** `done` — acceptance present: check every-lens-has-bands — its named acceptance is present: check every-lens-has-bands

### Z-274 — One stable hash, four call sites
- **Deepens:** Two languages landed a shade apart again — is that the palette or the hash?
- **Analogy:** One exported FNV-1a, so the author hue and the spare-palette pick for the same string can never disagree, and a facade seed stays the same number however the name behind it changes.
- **Where:** `viewer/js/city.js:661` `categoryColour`'s FNV-1a (`2166136261`, `Math.imul(hash, 16777619)`) · `viewer/js/city.js:669` `hueFor` repeats those five lines verbatim to get a hue instead of a palette index · `viewer/js/facade.js:42` `seedFor` is a third FNV-1a over `(id, language, loc, floors)`, so a facade seed and a category colour can collide by construction · `viewer/js/city.js:191` `cycleColour` is a fourth, unrelated stable hash (`cycleId * 0.618…`) that the next contributor will copy again
- **Contract:** `none` — one `hash32(text)` / `stableHue(text)` exported from `viewer/js/facade.js` (where `seedFor` already lives) and imported by `city.js`; no `LEGEND_SPEC` or `LEGEND_KEYS` row changes and the per-name colours must stay byte-identical, or `draw-calls` and every saved view move.
- **Size:** S
- **Risk:** none — the emitted bytes are untouched; the risk is only that a "tidy" re-hash changes two names' colours and the change is invisible in a screenshot, so the test must pin the values.
- **Acceptance:** `tests/test_deeper.py::ContractTests::test_the_fnv_hash_is_declared_in_exactly_one_module`, asserting `2166136261` and `16777619` each appear in exactly one viewer module, and that `categoryColour('python')` and `hueFor('python')` still agree with their pre-change palette index and hue.
- **Status:** `todo`

### Z-275 — One `GROUND_LIFT`, and one table of what sits on what
- **Deepens:** Thirty centimetres of clearance is written down twice and four different lifts are used anyway — which surface is "the ground" here?
- **Analogy:** One exported constant plus a named table of lifts, so "the plaza sits 9 cm up in the hall's own units" is a number the reserved ground owns rather than a literal re-derived by its consumer.
- **Where:** `viewer/js/selection.js:85` `const GROUND_LIFT = 0.3;`, with a comment pointing at `city.js` · `viewer/js/city.js:175` `const GROUND_LIFT = 0.3;` — the same number, two declarations · `viewer/js/city.js:1962` grade masts stand on `plinthTop(district.level) + 0.03`, `city.js:2547` plinth shadows on `plinthTop(level - 1) + 0.035`, `city.js:2318` district kerbs on `plinthTop(district.level) + GROUND_LIFT` — three offsets and one constant · `viewer/js/city.js:2061` `const plazaY = 0.09 * scale;` re-derives `createCityHall`'s plaza height from the literal `0.09` written at `city.js:3388`
- **Contract:** `manifest.cityHall` gains an additive `plazaY` (the reserved plaza's own height in world metres, computed in `analyzer/layout.py::CityLayout.city_hall` beside the massing it must agree with), so `city.js` reads the number rather than re-deriving it; no `LEGEND_SPEC` or `LEGEND_KEYS` row changes.
- **Size:** S
- **Risk:** the plinth-top rule (CLAUDE.md:274) — the four offsets are four genuinely different *surfaces*, so the table must keep them distinct and remove only the duplicated declaration of the shared constant.
- **Acceptance:** `check('one-ground-lift', …)` in `viewer/js/main.js::runSelfTest`, asserting the census legend plate, the main-sequence plane and the district kerbs all sit at `plinthTop(level) + LIFT.decal`, and that `manifest.cityHall.plazaY` matches the hall's drawn plaza height to 1e-6.
- **Status:** `todo`

### Z-276 — Buildings stand on their district's plinth, not through it
- **Deepens:** Every building in a nested folder is sunk into the ground — is that the layout or the draw call?
- **Analogy:** The instance matrix takes the base the code already computed, so a level-3 district's buildings rest on its 0.42 m plate instead of starting 0.42 m inside it.
- **Where:** `viewer/js/city.js:912` `const base = plinthTop(districtRecord ? districtRecord.level : 0);` — computed under a comment that says "Ground props stand on the district's plinth, not inside it", then used only by the prop candidates pushed from `city.js:998` onward · `viewer/js/city.js:931` `matrix.setPosition(x, 0, z)` discards it, so every building's foot is at world y = 0 while its district plate is at `plinthTop(level) + 0.03` · `viewer/js/city.js:2791` the plate height the building has to clear
- **Contract:** `none` — one argument in one `setPosition`; it changes no emitted byte and no `LEGEND_SPEC` or `LEGEND_KEYS` row.
- **Size:** S
- **Risk:** the plinth-top rule; walk-mode collision, hover and `placeDistrictMarker` (`city.js:3551`) all assume a building's base is the datum, so the walk floor height and the L3 impostor box (`city.js:3488`, itself at `y = 0`) must move with it.
- **Acceptance:** `check('buildings-stand-on-the-plinth', …)` in `viewer/js/main.js::runSelfTest`, asserting that for every resident building in a district with `level > 0` the instance matrix's translation Y equals `plinthTop(district.level)`, and equals 0 where the level is 0.
- **Status:** `todo`

### Z-277 — The road names, as plates standing on the road
- **Deepens:** Which two folders does this road divide?
- **Analogy:** The name the analyzer already paired with every street, painted on a low plate laid along the carriageway, so four thousand anonymous grey strips become a map you can read from street level rather than from a DOM overlay.
- **Where:** `analyzer/emit.py:1535` `"streetNames": _street_names(layout, strings)` — a `[[streetIndex, nameIdx]]` list built at `emit.py:1263` from the districts on either side of each street · `viewer/js/labels.js:61` `streetLabelItems` resolves it and produces nothing but DOM items (`labels.js:79` pushes them into `MapLabels`) · `viewer/js/city.js:2633` `_addStreets` builds every road surface, marking and class from `streets[i]`'s five numbers and reads no name · `analyzer/emit.py:48 LEGEND_SPEC` is 53 rows and none of them is `street_names`, and `viewer/js/main.js:182 LEGEND_KEYS` has no such key either
- **Contract:** new `LEGEND_SPEC` row `street_names` (group Ground, `unit: 'streets'`) **and** the matching `viewer/js/main.js::LEGEND_KEYS.street_names` row with `kind: 'mesh'`, `target: 'street-plates'` — the pair Z-066 promised and never landed. `manifest.streetNames` is unchanged; the id is always on, so it goes in `emit.py:945 ALWAYS_ON_LEGEND` and needs no `ENABLE_MAP_FLAGS` entry.
- **Size:** M
- **Risk:** the plinth-top rule and `GROUND_LIFT` — a plate laid on a road must sit on `roadLevel(regions, cls, …)` (`city.js:3034`), not on `plinthTop(0)`, or it floats over a nested folder; and the names are interned, so a locked city must show an unnamed plate rather than invent "Street 4".
- **Acceptance:** `check('street-plates-drawn', …)` in `viewer/js/main.js::runSelfTest`, asserting in **both** directions — a named street inside the plate budget has a plate, an unnamed street does not — with `tests/test_third_layer.py::MirrorTests` still passing over the new row pair.
- **Status:** `todo`

### Z-278 — The blast radius as a lane across the ground
- **Deepens:** A change here reaches forty files in three folders — which way does the flood leave this block?
- **Analogy:** A channel from the plot to the edge of the plan whose width is `impact` and whose number of steps is `impactFolders`, so a change that stays inside one folder reads as a cul-de-sac and one that crosses four districts reads as an arterial.
- **Where:** `analyzer/emit.py:1860` `"impactFolders": record.impact_folders` — emitted on every record and read only as prose in `viewer/js/inspector.js:700` and `viewer/js/inspector.js:940` · `viewer/js/selection.js:310` the flood map exists but is capped at `MAX_FLOOD = 160` (`selection.js:81`) and `IMPACT_HOPS = 4` (`selection.js:88`), so it is a selected building's halo and not a ground plan · `viewer/js/selection.js:517` `planFlowList` draws only folder-to-folder arrows, capped at `MAX_FLOWS = 15` (`selection.js:515`)
- **Contract:** new `LEGEND_SPEC` row `impact_lanes` (group Structure, `unit: 'files'`) and a `viewer/js/main.js::LEGEND_KEYS.impact_lanes` row with `kind: 'mesh'`, `target: 'impact-lanes'`, gated on `flags.imports` through `ENABLE_MAP_FLAGS`; no new manifest key, because `impact` and `impactFolders` already ship on every record.
- **Size:** L
- **Risk:** relationships are drawn for the selection only (CLAUDE.md:262) — a lane must encode a *number about one building*, never an edge between two, or the plan view becomes the tangle the skybridges were removed for; draw calls must not scale with building count, so every lane is one instanced mesh.
- **Acceptance:** `check('impact-lanes-instanced', …)` in `viewer/js/main.js::runSelfTest`, asserting the cluster exists exactly when `flags.imports && resident.some(b => b.impact > 0)`, that it is a single `InstancedMesh`, and that drawn lane width is monotone in `impact`.
- **Status:** `todo`

### Z-279 — Fan-in and fan-out as service alleys on the plot
- **Deepens:** Which files are hubs and which are corridors?
- **Analogy:** A paved service lane along the back edge of every plot, its width ∝ `importInDegree`, with a second on the opposite edge for `importsOut` — so the blocks everything imports from read from the air as the blocks with a loading yard.
- **Where:** `analyzer/emit.py:1795` `"importInDegree"` and `analyzer/emit.py:1829` `"importsOut"` are emitted on every record and read only in panels (`viewer/js/detail.js:224`, `viewer/js/inspector.js:683`) · `viewer/js/city.js:1649` `_addCyclePennants` is the only roof-edge cluster today and the ground beside the plot is empty for every file in the repository · `viewer/js/city.js:224` the `instability` lens is already a per-building fan-in/fan-out *colour*, so the numbers exist on both sides of the contract and neither is geometry
- **Contract:** no new `LEGEND_SPEC` id — the rows that already name these numbers are `imports` (`unit: 'edges'`) and `instability` (`unit: 'ratio'`); `viewer/js/main.js::LEGEND_KEYS.imports` gains `meshes: ['import-lanes']` and `LEGEND_KEYS.instability` moves from `kind: null` to `kind: 'mesh'`, both already gated on `flags.imports` in `ENABLE_MAP_FLAGS`.
- **Size:** M
- **Risk:** the plinth-top rule — a lane laid on the plot must sit on `plinthTop(district.level) + GROUND_LIFT`; and the cluster must be capped the way Z-271 caps, so a lane is never silently deleted by the cap.
- **Acceptance:** `check('import-lanes-instanced', …)` in `viewer/js/main.js::runSelfTest`, asserting presence exactly when `flags.imports` and at least one resident building has `importInDegree + importsOut > 0`, that the mesh is a single `InstancedMesh`, and that the widest lane belongs to the largest `importInDegree`.
- **Status:** `todo`

### Z-280 — The floors that appeared since the baseline
- **Deepens:** Which signals did this file gain since the last build, and which floors came with them?
- **Analogy:** A row of small name-plates along the plot's roofline, one per signal the file did not carry at the baseline, so a building that has *become* a hotspot reads as newly badged rather than merely bad.
- **Where:** `analyzer/emit.py:1857` `"became": list(record.became)` and `analyzer/emit.py:888` `"became": {name: ids(paths) …}` in the delta — the per-signal list of files that gained it, emitted for every building · `viewer/js/inspector.js:533` and `viewer/js/detail.js:238` read it only as `b.became.join(', ')`, one comma-joined string in a panel · `viewer/js/city.js:1024` the delta prop layer tests `building.delta` (added / grown / shrunk) and nothing else, so a gained *signal* has no form at all
- **Contract:** `LEGEND_SPEC` gains a row `newly_flagged` (group Construction & time, `unit: 'signals'`) and `viewer/js/main.js::LEGEND_KEYS.newly_flagged` a row with `kind: 'mesh'`, `target: 'new-flag-plates'`, gated on `flags.delta` in `ENABLE_MAP_FLAGS`; `b.became` itself is unchanged — the list already ships.
- **Size:** M
- **Risk:** degeneration — with no baseline there is no `became` at all, so the cluster must not be built (CLAUDE.md:205's both-directions rule); the plates stand on the roofline, so they must be positioned from the *scaled* drawn height (`LANDMARK_SCALE`, `city.js:75`) or a town hall's plates float.
- **Acceptance:** `check('newly-flagged-plates', …)` in `viewer/js/main.js::runSelfTest`, asserting presence exactly when `legendEnabled(manifest, 'delta')` and a resident building has a non-empty `became`, that the instance count equals the summed `became.length`, and that a build with `manifest.delta === null` has no cluster at all.
- **Status:** `todo`

### Z-281 — A per-floor attribute, so the window rows the facade already draws can say tested and branchy
- **Deepens:** Which *function* has a test, and which one is the branch monster?
- **Analogy:** The window rows the shader already derives from `aFloorH` become addressable: a row with a linked test keeps its glass cool and lit, a risky untested row goes dark, and the branchiest definition gets a band at its own share of the lines instead of the whole shaft being braced identically.
- **Where:** `viewer/js/city.js:906` `const storeys = new Float32Array(members.length);` — one float per building, written at `city.js:956` and read in the shader as `vFloorH` (`viewer/js/facade.js:216`) · `analyzer/emit.py:1844` `"testedFloors"` and `analyzer/emit.py:1845` `"untestedRiskyFloors"` ship per building and are read only by `viewer/js/detail.js:283` and `viewer/js/inspector.js:1070` · `analyzer/emit.py:1819` `"longestFloor"` and `analyzer/emit.py:1823` `"maxComplexity"` name *which* definition is worst, yet `viewer/js/city.js:1021` reduces that to the boolean `building.braced`, so `_addBracing` (`city.js:2425`) wraps `height * 0.72` of every braced building the same way
- **Contract:** a packed instanced attribute `aFloorFlags` (one float per floor, to a disclosed cap) plus the chunk record field `floorFlagCount` and `f/<id>.json` field `floorFlags: [tested, risky, complex]` per floor; `LEGEND_SPEC` gains `floor_coverage` (group Health, `unit: 'floors'`) and `viewer/js/main.js::LEGEND_KEYS.floor_coverage` a `kind: 'mesh'` row with `target: 'floor-bands'`, gated on `flags.tests`. Reuses the same second pass Z-099 needs and may land with it.
- **Size:** L
- **Risk:** the per-instance vertex-attribute budget (`viewer/js/primitives.js:150`) — a building already spends eleven of the sixteen slots WebGL guarantees, so this must be packed into the existing `aMassing`-style vec rather than added as a `vec4`; and `f/*.json` is inside the encryption scope (`analyzer/crypto.py:155`), so floor names stay in the string table.
- **Acceptance:** `check('floor-flags-packed', …)` in `viewer/js/main.js::runSelfTest`, asserting the compiled program's attribute count is ≤ 16, that `aFloorFlags` exists with length `floorFlagCount * members.length`, that a row whose floor is in `testedFloors` resolves to the tested band for that building, and that a building with no floor list produces no rows and no error.
- **Status:** `todo`
- **Supersedes:** Z-099

### Z-282 — The people layer has no ground form at all
- **Deepens:** Who owns this file, is it one person or nine, and are they still here?
- **Analogy:** A standing deed column on the plot corner, cut into one course per contributor with each course's height that contributor's share of the lines, its base course lettered with the first author and its overall height the days the current owner has been away — so a bus factor of one is a single tall shaft and a shared file is a stack of short ones.
- **Where:** `analyzer/emit.py:1802` `"ownershipGini"`, `:1833` `"authorShares"`, `:1834` `"experts"`, `:1807` `"firstAuthor"`, `:1803` `"lastMessage"`, `:1809` `"authorCount"`, `:1811` `"ownerAwayDays"` — seven fields emitted on every record · `viewer/js/city.js:999` `else if (authorTint && building.soleTenant)` is the *only* people prop and it is binary: one red flag (`city.js:1103`) or one gold pennant, with no third state for "eight people, evenly" · `viewer/js/city.js:1530` `_addSoleTenantMarkers` scales one flat plane, so the cluster has no shape to grade
- **Contract:** `LEGEND_SPEC` gains a row `ownership_shape` (group People, `unit: 'gini'`); `viewer/js/main.js::LEGEND_KEYS.ownership_shape` gains a row with `kind: 'mesh'`, `target: 'ownership-columns'`, `query: 'own>0.6'`, gated on `flags.authorship` through `ENABLE_MAP_FLAGS`; `LEGEND_KEYS.sole_tenant` (`main.js:195`) and `LEGEND_KEYS.experts` (`main.js:221`) change so one switch owns both the column and the old pennant.
- **Size:** L
- **Risk:** `flags.authorship` — a single-author repository must lose the layer with a reason rather than draw a one-entry scale; every contributor name is interned, so a locked city draws the column with no names on it and says so rather than inventing them.
- **Acceptance:** `check('ownership-columns-instanced', …)` in `viewer/js/main.js::runSelfTest`, asserting presence exactly when `flags.authorship` and a resident building has `authorShares.length > 1`, that a one-author building draws a single-course column, and that a repository with `flags.authorship === false` has no cluster at all.
- **Status:** `todo`

### Z-283 — The list behind the boolean: which building code, and which marker word
- **Deepens:** Which building code does this file break, and is that marker a TODO or a FIXME?
- **Analogy:** One notice board per broken rule rather than one per building, the plate's face carrying the rule's own name, and the debt tags keyed by the marker word so a `HACK` is not the same yellow rectangle as a `FIXME`.
- **Where:** `analyzer/emit.py:1871` `"codeViolations": [strings.add(v) for v in record.code_violations]` is a list of rule names, and `viewer/js/city.js:1044` tests only `.length` before pushing one candidate, so `city.js:1117` draws a single undifferentiated `codeNoticeGeometry` · `analyzer/emit.py:1882` `"debtMarkers": [[line, marker, textIdx]]` carries the marker word in field 1 and `viewer/js/city.js:1054` throws it away (`count: Math.min(5, …)`), so `viewer/js/parts/structure.js:274` `debtTagGeometry` is one yellow plate in one ink for all four marker words · `viewer/js/city.js:333` `MAX_DEBT_PINS = 8` with the slice at `city.js:2250` gives a selected file eight pins and no `+N more`
- **Contract:** no new `LEGEND_SPEC` id; the rows that own both signals are `codes` (`unit: 'rules'`) and `debt` (`unit: 'markers'`), and `viewer/js/main.js::LEGEND_KEYS.codes` (`main.js:226`) and `.debt` (`main.js:225`) change to name one instance per rule and per marker word. `manifest.caps` gains a `debt-pins` row naming `MAX_DEBT_PINS` when a selected file carries more than eight markers.
- **Size:** M
- **Risk:** Z-017 settled which of the two debt forms is canonical (the pothole on the ground, the tag on the facade) — this must change *what the tags say*, never add a third form; and the marker word is a literal while the marker's text is interned, so a locked city may show the word and not the text.
- **Acceptance:** `check('code-notices-name-the-rule', …)` in `viewer/js/main.js::runSelfTest`, asserting the `code-notices` instance count equals the summed `codeViolations.length` over qualifying resident buildings, that `debt-tags` instance colours differ between a `TODO` and a `HACK` when the city carries both, and the absence direction for a repository with no code violations at all.
- **Status:** `todo`

### Z-284 — A lens for size share, the percentile the analyzer already ranks by
- **Deepens:** How big is this file relative to the whole repository, rather than relative to its folder?
- **Analogy:** A `size` lens painting each building by its own percentile of logical lines city-wide, so the handful of files that dominate the codebase are the same colour in every district — which `oversized` cannot do, because it fires only above one global threshold.
- **Where:** `analyzer/emit.py:1817` `"sizePct": round(record.size_pct, 4)` — the percentile rank, emitted on every record and read only inside prose (`viewer/js/inspector.js:861`, `viewer/js/detail.js:189`) · `viewer/js/city.js:697` `lensColour` is the single place a lens colour is decided and has no `size` branch · `viewer/index.html:90` `#lens-select` lists eighteen lenses and none of them is size
- **Contract:** new `LEGEND_SPEC` row `size` (group Size & shape, `unit: 'percentile'`) **and** a new `viewer/js/main.js::LEGEND_KEYS.size` row with `kind: 'option'`; the id is a pure rank that never degenerates, so it goes in `emit.py:945 ALWAYS_ON_LEGEND` with no `ENABLE_MAP_FLAGS` entry, and `viewer/js/city.js::LENS_BANDS` gains its four bands so the key counts them like any other lens.
- **Size:** S
- **Risk:** `deeper-lenses-keyed` (`viewer/js/main.js:6661`) asserts the lens key sums to `context.resident.length` — a nineteenth lens must be counted there, and the `oversized` band must not double-count the same building under a second lens.
- **Acceptance:** `check('size-lens-banded', …)` in `viewer/js/main.js::runSelfTest`, asserting `#lens-select` carries a `size` option, that `LENS_BANDS.size` exists, that every resident building falls in exactly one band, and that the minimap's drawn colours equal `city.js::lensColour`'s (the one-source rule).
- **Status:** `todo`

### Z-285 — Draw what this build cut short
- **Deepens:** Is this repository smaller than it looks, or did the build leave something out?
- **Analogy:** A board on the City Hall plaza listing every cap that bit — what was kept, what was dropped, and in what order — so a truncated layer and a genuinely small one are never the same picture.
- **Where:** `analyzer/emit.py:1559` `"caps": _caps(analysis, measured_caps)`, built by `emit.py:816 _caps` from the rows ordered by `emit.py:785 CAP_ORDER` · `manifest.caps` is read by **no** file in `viewer/js/` — `grep -rn "manifest.caps" viewer/` returns nothing, so the disclosure exists only inside `city.json` · `viewer/js/city.js:2055` `_addCivicGrounds` already owns the plaza strips the analyzer reserved, and `city.js:2087` and `city.js:2173` already stand two of the manifest's own numbers on it
- **Contract:** `LEGEND_SPEC` gains a row `build_caps` (group Civic, `unit: 'caps'`) and `viewer/js/main.js::LEGEND_KEYS.build_caps` a row with `kind: 'mesh'`, `target: 'caps-board'`, always on with no `ENABLE_MAP_FLAGS` entry — and **absent** when `manifest.caps` is empty, which is the same "a prop cluster nothing qualifies for is not built" rule applied to a disclosure.
- **Size:** M
- **Risk:** the plinth-top rule and `GROUND_LIFT` — the board sits on the plaza, so it must use `manifest.cityHall.plazaY` (the key Z-275 adds) rather than re-deriving `0.09 * scale`; cap labels are schema, not repository content, so they must be literals and must not enter the string table (CLAUDE.md:262).
- **Acceptance:** `check('caps-board-present-only-when-truncated', …)` in `viewer/js/main.js::runSelfTest`, asserting the board exists exactly when `manifest.caps.length > 0`, that every row id on it is a member of `emit.py::CAP_ORDER`, and the absence direction on a build whose caps list is empty.
- **Status:** `todo`

### Z-286 — A room the size of its building, and a statement of what it did not build
- **Deepens:** I entered a 300-definition module and it showed me fourteen floors in a box the size of a bungalow — where did the other 286 go?
- **Analogy:** The room scales with the file — floor area from the real footprint, ceiling from the drawn height — and a plate on the wall states the honest count (`312 floors · 14 built · 298 not`), so the truncation is on the wall rather than in the reader's memory.
- **Where:** `viewer/js/interior.js:109` `this.room = { width: 34, depth: 26, height: 6.4 };` — one fixed room for every building in the repository · `viewer/js/interior.js:230` `const plateCount = Math.max(1, Math.min(this.floors.length, 14));` so a 300-floor tower gets fourteen plates and no statement about the rest · `viewer/js/interior.js:294` `this.floors.slice(0, 18)` with the count only in prose at `interior.js:298`, and `viewer/js/interior.js:258` `this.sourceText.slice(0, 12000)` for a file with no floor list at all
- **Contract:** `none` — every field the room needs is already on the record (`width`, `depth`, `height`, `floors`, `loc`, `physicalLines`); no `LEGEND_SPEC` or `LEGEND_KEYS` row changes, because an interior is not a switchable layer.
- **Size:** M
- **Risk:** drawn size is not measured size (CLAUDE.md:162) — the room must be built from the *real* footprint and height, never the `LANDMARK_SCALE`-drawn ones, and must stay inside the walk camera's planes (`interior.js:251` builds one with `near: 0.1`).
- **Acceptance:** `check('interior-scales-and-counts', …)` in `viewer/js/main.js::runSelfTest`, sitting beside the existing `interior-open` / `interior-floors` block at `viewer/js/main.js:5428`, asserting that for a building with `floors > 18` the plate count is the disclosed fraction of `floors`, that the wall states both numbers, and that a one-floor file still builds a room and one plate.
- **Status:** `todo`

### Z-287 — Every district's own A/I point, on its own plate
- **Deepens:** Where does *this folder* sit between abstract and stable, without walking to the plaza?
- **Analogy:** A marker on each district plate at that folder's own `(I, A)` position against the same 0–1 square the plaza's plane draws, sized by how many files it holds — so the zone-of-pain kerb ring gets a reason printed on the block it rings.
- **Where:** `viewer/js/city.js:2055` `_addCivicGrounds` is the only place the main sequence is drawn at all, and `city.js:2067` `if (strip < 6) return;` drops the plane *and* the census colonnade together whenever `radius - half - 2.5 < 6`, with no cue that either was lost · `viewer/js/city.js:2173` `_addMainSequencePlane` plots `manifest.mainSequence` rows `[districtId, A, I, D, zone]` onto one fixed-size plane, and `city.js:2178` `if (side < 6) return;` is a second silent drop · `viewer/js/main.js:211` `LEGEND_KEYS.main_sequence` is declared `kind: null` with the reason "folder inspector and City Hall" while `city.js:2188` and `city.js:2196` draw `main-sequence-plane` and `main-sequence-dots` in the city
- **Contract:** no new `LEGEND_SPEC` id; the rows that name it are `main_sequence` (`unit: 'distance'`) and `abstractness` (`unit: 'ratio'`), and both `viewer/js/main.js::LEGEND_KEYS` rows change from `kind: null` to `kind: 'mesh'` with `target: 'district-ai-marks'` — which retires the two `kind: null` rows that answer one question twice (the Z-020 merge, achieved by retargeting rather than by renaming a legend id). Nothing new is emitted: `manifest.mainSequence` already carries a row per district.
- **Size:** M
- **Risk:** the plinth-top rule and `GROUND_LIFT` — the mark sits on a district plate, so `plinthTop(district.level) + GROUND_LIFT`, and it must be scaled to the plate's own smaller dimension or a 6 m district gets a 40 m marker.
- **Acceptance:** `check('district-ai-marks', …)` in `viewer/js/main.js::runSelfTest`, asserting in **both** directions — a district present in `manifest.mainSequence` whose plate is at least 4 m carries a mark, and a district absent from it does not — plus that `LEGEND_KEYS.main_sequence.kind` is no longer `null`.
- **Status:** `todo`

### Z-288 — `districtForId` is read and never initialised
- **Deepens:** Two files that always change together are both in my own folder — why is nothing marked as crossing?
- **Analogy:** Nothing changes on screen; what changes is that a missing wire stops silently degrading the inspector's cross-folder coupling sentence instead of failing loudly.
- **Where:** `viewer/js/inspector.js:978` `const otherDistrict = this.districtForId && this.districtForId(other);` — the truthiness guard means a missing function reads as "every partner is in my own district" · `viewer/js/inspector.js:264` the constructor initialises `this.pathForId = null` and its comment enumerates what `main.js` will set, but `districtForId` appears in neither the comment nor the constructor · `viewer/js/main.js:7043` the only assignment, sitting eight lines below the `pathForId` wire it belongs beside
- **Contract:** `none` — one `this.districtForId = null;` in the constructor plus a loud failure when the coupling list says a partner crossed a folder and the wire is missing; no `LEGEND_SPEC` or `LEGEND_KEYS` row changes.
- **Size:** S
- **Risk:** none structurally, but this is a *behaviour* change — an explicit error in place of a quietly wrong sentence — so the self-test must exercise the crossing path on a repository that actually has one.
- **Acceptance:** `check('district-for-id-wired', …)` in `viewer/js/main.js::runSelfTest`, asserting `typeof context.inspector.districtForId === 'function'` and that on a selection whose co-change partner is in another district the inspector text contains "hidden coupling across a folder boundary"; plus `tests/test_deeper.py::ContractTests::test_the_inspector_declares_every_hook_main_js_assigns`.
- **Status:** `todo`

### Z-289 — A scale bar, a north mark and the live lens key, printed on the ground
- **Deepens:** How big is a hundred metres in this city, and which way is north?
- **Analogy:** Three pieces of survey furniture beside City Hall: a graduated bar labelled in the plan's own metres, a north mark aligned with the frame the analyzer laid out, and a board of swatches naming the bands of whichever lens is active — the legend in the city rather than in a panel the reader has to keep open.
- **Where:** `viewer/js/city.js:2633` `_addStreets` is the only code that knows the plan is in metres (`manifest.roads.widths`, a 14 m highway) and draws no scale bar · `viewer/js/cameras.js:396` "Plan view: the city read as a map, straight down, north up" is the only statement of orientation anywhere in the viewer, and it is a comment · `viewer/js/city.js:3183` `createCityHall` composes the whole landmark from placement lists with no north mark and no legend, and `city.js:3392` the plaza curb is the only ground furniture it owns · `viewer/js/city.js:517` `makeCensusLegendTexture` is already the pattern for printing text onto a plate
- **Contract:** `LEGEND_SPEC` gains a row `survey_marks` (group Civic, `unit: 'metres'`) and `viewer/js/main.js::LEGEND_KEYS.survey_marks` a row with `kind: 'mesh'`, `target: 'survey-marks'`, always on and therefore in `emit.py::ALWAYS_ON_LEGEND`; no new manifest key, because the bar's length follows from `manifest.bounds` and `manifest.roads.widths`, which already ship.
- **Size:** M
- **Risk:** the plinth-top rule — the bar and the north mark stand on the frame band, so they must use `plinthTop(regionLevelAt(…))` (`city.js:3018`) and not `y = 0`, or they sink into the quay the harbour crates already stand on (`city.js:1996`).
- **Acceptance:** `check('survey-marks-on-the-ground', …)` in `viewer/js/main.js::runSelfTest`, asserting all three marks exist, that each sits at `plinthTop(level) + GROUND_LIFT` for the level its world point falls in, and that the lens board's swatches equal `LENS_BANDS[lens]` for the currently active lens.
- **Status:** `todo`

### Z-290 — LOD budgeted per district, against centroids the analyzer already had
- **Deepens:** Why is this whole neighbourhood boxes when the district beside it has full massing?
- **Analogy:** The 6 000-instance allowance is spent per district against that district's own centroid distance rather than as one global radius plus one global count, so a dense neighbourhood is never starved by a sparse one on the far side of the plan.
- **Where:** `viewer/js/city.js:124` `const MAX_DETAILED = 6000;` is a single global · `viewer/js/city.js:780` `const lodNear = options.lodNear !== undefined ? options.lodNear : Math.min(1800, Math.max(240, Math.max(bw, bh) * 0.75));` — a viewer guess at one radius for the whole plan · `viewer/js/city.js:800` `if (cameraXZ && ranked.length > MAX_DETAILED) ranked.sort((a, b) => a.distance - b.distance);` ranks by distance from a single camera point, so the nearest 6 000 win and the rest become boxes with no cue · `analyzer/emit.py:1376` and `analyzer/emit.py:1392` — the analyzer already ships every district's rect and level, which is the centroid data this budget would rank on
- **Contract:** no new `LEGEND_SPEC` id; the row that owns tiering is `regions` (`unit: 'level'`), and `viewer/js/main.js::LEGEND_KEYS.regions` changes from `kind: null` to `kind: 'option'` with a "Detailed near tier" switch, so demotion is the reader's choice as well as a budget. Nothing new is emitted — `manifest.districts[].rect` carries every centroid the viewer needs.
- **Size:** L
- **Risk:** LOD is a function of the camera (CLAUDE.md:150) — the per-district budget must still be re-ranked by `refreshResident` (`viewer/js/main.js:3647`) when the camera travels 0.6 × `city.lodRadius`, or a fly-through freezes the near/far split around the opening camera, which is exactly what `lod-follows-camera` guards.
- **Acceptance:** `check('lod-budgeted-per-district', …)` in `viewer/js/main.js::runSelfTest`, asserting that after moving the camera over a second district, buildings inside that district's plate are re-detailed (their mesh names lose `-far`) while the first district's do not re-detail, and that `lod-follows-camera` still passes.
- **Status:** `done` — acceptance present: check lod-budgeted-per-district — its named acceptance is present: check lod-budgeted-per-district

### Z-291 — A third LOD tier, so a mid-field tower is neither painted mass nor a box
- **Deepens:** At this distance the roofline is gone — why does a building change shape entirely instead of losing detail?
- **Analogy:** A mid tier between the detailed massing and the far box: the same archetype silhouette at roughly fifteen triangles with its painted part tags but no facade pass, so a mid-field skyline still reads as towers and slabs rather than as a field of identical boxes.
- **Where:** `viewer/js/city.js:870` `for (const tier of ['near', 'far'])` — two tiers and no third, each getting its own material at `city.js:886` and its own geometry at `city.js:890` · `viewer/js/shapes.js:60` `farGeometry` is `mergeParts` of a single box: twelve triangles with no `color` attribute, which is exactly why `PAINTED` (`city.js:85`) is gated on `detailed` · `viewer/js/facade.js:149` `uniform float uDetail;` is a 1/0 switch that already exists to drop the fine passes at range and has a natural third value
- **Contract:** no new `LEGEND_SPEC` id; `viewer/js/main.js::LEGEND_KEYS.regions` (the row Z-290 changes) gains a second entry for the tier switch, and `viewer/js/city.js::PAINTED` gains the mid tier explicitly — the mid tier is exactly where the "every near form is painted" rule is easiest to break.
- **Size:** L
- **Risk:** vertex colours are only valid on the detailed tier (CLAUDE.md:155) — the mid tier must either carry a `color` attribute via `paintByPart` or keep `vertexColors: false`, and the self-test must assert the flag *per tier* rather than per city; draw calls must not scale with building count, so three tiers × eight archetypes stays bounded, and the `draw-calls` ceiling (`viewer/js/main.js:6809`, currently 80) must be raised deliberately with the new number written down.
- **Acceptance:** `check('three-lod-tiers', …)` in `viewer/js/main.js::runSelfTest`, asserting meshes exist whose names end in `-mid`, that every `-mid` material's `vertexColors` equals `Boolean(geometry.attributes.color)`, and that the draw-call difference between the small and the large city is still ≤ 4.
- **Status:** `todo`

### Z-292 — `region.level` is a plinth contract, so risk needs its own number
- **Deepens:** Which folders are the riskiest, and why can the answer not simply be a taller plinth?
- **Analogy:** A risk terrace on each district plate, raised by that district's own graded risk rather than its folder depth, with `level` left exactly what it is — because `level` *is* the height of the plinth, and overloading it would move every kerb, road and prop that reads it.
- **Where:** `analyzer/layout.py:818` `district_level[node.id] = (level - 1, parent)` is the one assignment, and `viewer/js/city.js:165` `plinthTop(level)` is what every ground mark derives from (`city.js:1962`, `city.js:2318`, `city.js:2547`, `city.js:2791`) · `analyzer/emit.py:1392` `"level": district.level` ships it with no schema key distinguishing it from a risk number, in the same dict `_district_extras` and `_grade_fields` both add to · `viewer/js/city.js:2311` `_addDistrictTreatments` is the only place a district gets a bespoke ground mark, and its two marks (`district-zone-rings`, `district-cohesion-edges`) each encode exactly one scalar, so a third has nowhere to go
- **Contract:** additive `districts[].riskLift` in metres (0 when the flag that feeds it is off), computed in `analyzer/emit.py::_district_extras` and clamped so the largest district rises at most `PLINTH_STEP * PLINTH_LEVELS`; no new `LEGEND_SPEC` id — the row that owns it is `grades` (`unit: 'grade'`), and `viewer/js/main.js::LEGEND_KEYS.grades` changes from `meshes: ['grade-masts']` to `meshes: ['grade-masts', 'risk-terraces']` so one switch owns both. `level` is never reused.
- **Size:** M
- **Risk:** the plinth-top rule — a risk terrace is a *second* surface above the district plate, so everything on the plate (the kerbs at `city.js:2318`, the grade masts at `city.js:1962`) must be lifted by the same amount or it will sit inside the terrace; `plinthTop`, `roadLevel` (`city.js:3034`) and `regionLevelAt` (`city.js:3018`) must keep reading `level` and nothing else.
- **Acceptance:** `check('risk-terrace-lifts-the-plate', …)` in `viewer/js/main.js::runSelfTest`, asserting that a district with `riskLift > 0` has its plate at `plinthTop(level) + 0.03 + riskLift`, that its kerbs and mast sit above that height, and that `plinthTop(level)` read back for the district's own level is unchanged.
- **Status:** `todo`

### T6 — Finding, comparing, teaching, HUD & accessibility

The reader-facing surface: the query language, the guide, the inspector, the tour, the map, the finder, the notes, and the canvas a screen reader can never reach. Most of this track is honesty about which number a word or a badge is reading.

### Z-293 — Decide what `is:debt` and `is:zombie` mean before adding another word
> **Merged with Z-217** — Z-217 is canonical: the same shadowing defect (`DERIVED` consulted before `flagBit`) filed once as a contract defect and once as a query-language decision. Both fixes are the same one-line reordering; Z-293's test (`is-words-match-their-bit`) is the stricter half and lands with Z-217.
- **Deepens:** When the guide's highlight button says 12 and the Health card says 9, which `is:` word did each of them read?
- **Analogy:** Two nameplates on one door: the roof sign says "dead weight", the Structure fact says "dead weight", and the query that counts them reads a different plate.
- **Where:** `viewer/js/facets.js:260` `if (key === 'is' && DERIVED[value])` — `DERIVED` is consulted *before* `flagBit`, so a word in both tables can only ever reach the column · `viewer/js/facets.js:77` `DERIVED.debt` reads the `debt` column (`test: v => v > 0`) and `viewer/js/facets.js:82` `DERIVED.zombie` reads the `zombie` column, while `viewer/js/facets.js:39` `FLAG_BITS.debt = 1 << 24` and `viewer/js/facets.js:59` `FLAG_BITS2.zombie = 1 << 0` sit unreachable behind them · `viewer/js/main.js:200` the `LEGEND_KEYS` rows carry `query` strings that go through `flagBit` via `viewer/js/main.js:311` `countFor`, so a guide row and the query language can disagree about the same word · `analyzer/emit.py:1668` sets `FLAG_DEBT` only for a code file (`if record.debt_markers and is_code_file(record)`) while `analyzer/emit.py:2019` writes the `debt` column as `record.debt_markers if is_code_file(record) else 0`, so today they coincide — and `analyzer/metrics.py:936` gates zombies on `flags.age and flags.imports and flags.tests`, exactly what `emit.py:997` uses for the legend row
- **Contract:** `none` — resolve `flagBit` before `DERIVED`, and keep the numeric reading under its own word (`todo>0`, `zombie=1`) rather than as an `is:` alias.
- **Size:** S
- **Risk:** the guide's Highlight buttons and `countFor` all read `LEGEND_KEYS[].query`, so whichever way the precedence goes, `guide-highlight` and `filter-deeper-words` must still count the same thing the legend row advertises.
- **Acceptance:** `check('is-words-match-their-bit', …)` in `viewer/js/main.js::runSelfTest` — for every word in `facets.js::DERIVED`, assert `countFor('is:' + word)` equals the count of index rows whose own bit is set; a word kept as a column read must appear in the check's detail string naming that column.
- **Status:** `todo`

### Z-294 — A `similar:` word for the building in hand
- **Deepens:** Which other files in here are shaped like this one?
- **Analogy:** There is a map of the whole city, 28 numeric query words, and no way to ask "what is next to this building in every way except its name".
- **Where:** `viewer/js/facets.js:230` `compileTerm` — the token table carries 14 colon keys (`viewer/js/facets.js:257-318`) and no word that reads the current selection · `viewer/js/facets.js:312` `edgePredicate` is the shape a word needing `context.edges` and `context.rows` already takes, which is what `similar:` needs on top · `viewer/js/main.js:2530` `FilterResults.show` already ranks by shape (`impact`, then `loc`), so the ranking exists — it is just not a word · `viewer/js/facets.js:105` `HELP` is where its one line of help has to go
- **Contract:** a new token in `viewer/js/main.js::EXTRA_TERMS` (it reads `state.selected`, not an index column, so it is the same shape as `grade:`/`under:` at `viewer/js/main.js:2632`) **and** a line in `viewer/js/facets.js::HELP` — never a hand-written row in `viewer/index.html`, which deliberately holds an empty `<div id="filter-help-body">` at `viewer/index.html:82`.
- **Size:** M
- **Risk:** `filter-help-complete` (`viewer/js/main.js:6404`) reads the rendered list back out of the DOM and fails on drift, so a word added without a `HELP` line turns the whole help list red.
- **Acceptance:** `check('query-similar', …)` in `viewer/js/main.js::runSelfTest` — select a resident building, run `similar:`, assert the top result is the most structurally similar index row and that `similar:` is present in `#filter-help-body`.
- **Status:** `todo`

### Z-295 — A `sort:` word, so the query can answer in the reader's order
- **Deepens:** Of the 412 files that matched, which ten should I look at first?
- **Analogy:** The result list already invents an order — most reached, then biggest — and throws it away the moment the reader types a different word.
- **Where:** `viewer/js/main.js:2530` `rows.sort(...)` hardcodes `impact` then `loc` as the ranking for every query · `viewer/js/facets.js:403` `runQuery` already reads every `INDEX_COLUMNS` cell and is where an ordering belongs · `viewer/js/facets.js:416` returns `{ids, count, districts, loc}` — three aggregates and no rank · `viewer/js/main.js:2556` prints "N more match" with no way to see the other 362, and `viewer/js/main.js:2478` `FILTER_RESULTS_LIMIT = 50` is the cut
- **Contract:** a `sort:<word>` prefix in `viewer/js/facets.js::compileTerm` plus a `HELP` line; the ordering is computed in `runQuery` against the existing 28 `NUMERIC` columns, so no new column and no new bit.
- **Size:** M
- **Risk:** `state.filterMatches` is a `Set` (`viewer/js/main.js:2714`) that `city.applyFilter`, the minimap and the scoped cards all read; an ordered `ids` array must not change membership, and `scopedTotals` (`viewer/js/main.js:1359`) iterates the index rather than the set, so it must keep doing so.
- **Acceptance:** `check('query-sort', …)` in `viewer/js/main.js::runSelfTest` — run one broad query with `sort:loc` and one with `sort:impact`, assert the two orders differ and both result sets have the same size.
- **Status:** `done` — acceptance present: check query-sort — its named acceptance is present: check query-sort

### Z-296 — Fix the unreachable `.github/workflows/` special
> **Merged with Z-217** — Z-217 is canonical: the unreachable `.github/workflows/` special is the first half of the same defect (a path prefix tested against the `name` column instead of `path`). Z-217's Where names `facets.js:443-444`; Z-296's is the same line with a smaller fix.
- **Deepens:** Which files in here are this repository's own automation?
- **Analogy:** The chip row has a slot reserved for CI workflows, and the slot can never be filled, because the test looks in the wrong column.
- **Where:** `viewer/js/facets.js:444` `if (SPECIAL_NAMES.has(name) || name.startsWith('.github/workflows/'))` — `name` here was bound at `viewer/js/facets.js:443` to `resolveString(row[col.name]).toLowerCase()`, the bare filename, so no value can ever start with a directory prefix · `analyzer/emit.py:1699` `INDEX_COLUMNS` carries `path` at position 10 and `name` at position 5, so the column that *would* match is right there · `viewer/js/facets.js:285` `path:` already carries the exact fallback pattern this line skips (`context.col.path !== undefined ? context.col.path : context.col.name`)
- **Contract:** `none` — read `col.path` when the index carries it and fall back to `col.name`, exactly as `path:` does.
- **Size:** XS
- **Risk:** none; `SPECIAL_NAMES` at `viewer/js/facets.js:428` keeps matching on the bare filename, which is correct for `readme.md` and `dockerfile`.
- **Acceptance:** `check('facet-workflow-special', …)` in `viewer/js/main.js::runSelfTest` — on a repository with a file under `.github/workflows/`, assert `buildFacets` returns a chip whose label starts `.github/workflows/` and whose count equals the number of such index rows.
- **Status:** `todo`

### Z-297 — A totality test over `NUMERIC`, `HELP` and the columns they read
- **Deepens:** Which query words does *this* build actually understand?
- **Analogy:** Two hand-kept lists — 28 numeric words and 79 help lines — with nothing that says either one covers what the parser does.
- **Where:** `viewer/js/facets.js:89` `NUMERIC` maps 28 query words onto 24 index columns · `viewer/js/facets.js:105` `HELP` is one hand-written line per word, and `viewer/js/main.js:2772` `renderFilterHelp` builds `#filter-help-body` from it plus every key of `FLAG_BITS`/`FLAG_BITS2`/`FLAG_ALIASES` · `viewer/js/main.js:6396` the self-test's `wanted2` list unions `QUERY_HELP`, the two flag maps, the aliases and `EXTRA_TERMS`, but never checks that a `NUMERIC` word's column exists in `manifest.indexColumns` · `viewer/js/facets.js:247` `if (idx === undefined) return false` is why a renamed column reads as "no value" and an empty result rather than an error
- **Contract:** `INDEX_COLUMNS` (`analyzer/emit.py:1698`) is append-only; the test asserts `set(NUMERIC.values()) ⊆ set(manifest.indexColumns)` and that `filter-help-complete` also fails when a `NUMERIC` word has no `HELP` line.
- **Size:** S
- **Risk:** `tests/test_deeper.py::ContractTests::test_viewer_flag_bits_mirror_emit` (line 89) already reads `viewer/js/facets.js` and regexes it; extend that shape rather than adding a second parser of the same file.
- **Acceptance:** `check('numeric-words-have-a-column', …)` in `viewer/js/main.js::runSelfTest` — for every distinct column in `facets.js::NUMERIC`, assert `columnIndex(manifest.indexColumns)[column] !== undefined`, and that every `NUMERIC` key appears as a `<code>` row inside `#filter-help-body`.
- **Status:** `done` — acceptance present: check numeric-words-have-a-column — its named acceptance is present: check numeric-words-have-a-column

### Z-298 — Let each Health card say how many of its files the filter kept
- **Deepens:** Of the 31 hotspots in this repository, how many are in the folder I am looking at?
- **Analogy:** Eighteen shortlist cards, two of which answer the question, and sixteen that quietly do not.
- **Where:** `viewer/js/main.js:1167` `for (const section of HEALTH_SECTIONS)` builds all 18 cards from `review.totals` and `review[section.id]` — both whole-repository · `viewer/js/main.js:1177` `const total = (review.totals && review.totals[section.id]) || 0` is the number in the badge · `viewer/js/main.js:1238` says so in the source: "the rest of the Health tab does not read the query" · `viewer/js/main.js:1346` `scopedTotals` already recounts 15 of the 18 signals from `state.filterMatches`, and `viewer/js/main.js:1381` `scopedTable` already prints them · `viewer/js/main.js:1182` `text.textContent = off ? disabledReason(section.id) : section.text` is where a per-card "why is this here" line belongs, and `disabledReason` at `viewer/js/main.js:479` names an analyzer *concept* but never the function that computed it
- **Contract:** `none` — `scopedTotals` reads `index.json` bits that already ship; the per-card query is `LEGEND_KEYS[section.id].query`, which every one of the 18 already has.
- **Size:** M
- **Risk:** `renderHealth` is re-run by `renderGuide`, and `refreshScopedCards` (`viewer/js/main.js:1242`) deliberately re-renders only the delta and census cards on every keystroke; adding a per-card count to all 18 puts that back on the keystroke path unless the counts are written in place rather than by re-rendering.
- **Acceptance:** `check('health-cards-scope-to-the-filter', …)` in `viewer/js/main.js::runSelfTest` — set a filter that matches a strict subset, then assert each card's badge shows both the repository total and the scoped count, and that the scoped count is ≤ the total.
- **Status:** `todo`

### Z-299 — Render `manifest.caps`, which the emitter writes and nobody reads
> **Merged with Z-200** — Z-200 is canonical: "render `manifest.caps`" is one defect. Z-200 puts the disclosure on its own card in the same panel as `#blind-card`; Z-299 put it in `#cityhall-body`. Pick one surface — Z-200's — and keep Z-299's requirement that an empty caps list render an explicit "nothing was truncated" line.
- **Deepens:** This list says 1,200 — how many were measured and thrown away?
- **Analogy:** The build discloses five truncation caps in the manifest; the reader sees exactly one of them, through a different key.
- **Where:** `analyzer/emit.py:1559` writes `"caps": _caps(analysis, measured_caps)` into the manifest, and `analyzer/emit.py:816` `_caps` builds `{id, label, kept, dropped, note}` rows over `analyzer/emit.py:785` `CAP_ORDER = ("bridges", "imports", "removed", "pairs", "oversized")` · no module under `viewer/js/` reads `manifest.caps` — the only cap a reader can see is `viewer/js/tour.js:368` `const dropped = meta.pairsTruncated || 0`, a per-cap key written separately at `analyzer/emit.py:1028` · `analyzer/emit.py:773` states the contract in the source: "an absent id is the positive statement *this list is complete*" — which nothing can currently act on
- **Contract:** read the existing additive `manifest.caps` key; add no key, no `INDEX_COLUMNS` entry and no legend row. City Hall keeps `_cloneCoverage` as the one place that explains a cap in prose, and gains the other four.
- **Size:** S
- **Risk:** Z-062 ("record every silent cap") owns the emitter half; this is the reader half, and `dropped: null` (`analyzer/emit.py:809`) must render as "the tail was not measured", never as 0.
- **Acceptance:** `check('caps-are-rendered', …)` in `viewer/js/main.js::runSelfTest` — assert every id in `manifest.caps` appears in `#cityhall-body` with its `kept` and, where `dropped` is a number, its `dropped`; and that a city with an empty `caps` list renders an explicit "nothing was truncated" line rather than nothing.
- **Status:** `todo`

### Z-300 — Give the second bitmask a home on every surface
- **Deepens:** How many files here are dead weight, get their changes taken back, or are a single definition — and can I gate a build on any of them?
- **Analogy:** Three prop clusters stand in the city and the analyzer measures all three; the architect's shortlist, the "why is this off" table and the CI gate have never heard of them.
- **Where:** `analyzer/emit.py:1683` `FLAG2_ZOMBIE`, `analyzer/emit.py:1688` `FLAG2_REVERT_HEAVY`, `analyzer/emit.py:1693` `FLAG2_SOLE_FLOOR` · `viewer/js/main.js:991` `HEALTH_SECTIONS` is 18 rows and names none of the three · `viewer/js/main.js:479` `disabledReason` has 24 hand-written legend ids and no `zombie`, `reverts` or `solefloor`, so an off row falls through to its generic "history is too thin" line · `analyzer/history.py:82` `totals` publishes no total for any `flags2` bit, so `viewer/js/main.js:1798` `renderWorklistCard`'s populations cannot name them · `analyzer/report.py:41` `TOTAL_KEYS` and `analyzer/report.py:69` `SIGNAL_ALIASES` give `--fail-on` no word for any of them either · `analyzer/emit.py:1986` sets `FLAG2_SOLE_FLOOR` and `viewer/js/main.js:2925` builds chips for the other two from `FLAG_BITS2` — so the signal with no home at all is the one that is emitted and drawn nowhere
- **Contract:** three `HEALTH_SECTIONS` rows + three `history.totals` keys (`zombie`, `revertHeavy`, `soleFloor`) + three `report.py::TOTAL_KEYS` / `SIGNAL_ALIASES` names; **no new bit** — `FLAG2_*` is append-only and `is:zombie`/`is:revertheavy`/`is:solefloor` already exist in `viewer/js/facets.js:58`.
- **Size:** M
- **Risk:** `history.SIGNALS` is append-only, so `totals` must stay a plain count and must not start feeding `SIGNALS` (a new grade weight); `tests/test_deeper.py::ContractTests::test_viewer_flag_bits_mirror_emit` deliberately excludes `FLAG2_*` by prefix and must keep doing so.
- **Acceptance:** `test_flag2_signals_have_a_card_a_total_and_a_gate` in `tests/test_deeper.py::ContractTests` — assert each of the three `FLAG2_*` names appears in `emit.HEALTH`-equivalent manifest legend ids, in `history.totals`, and in `report.TOTAL_KEYS` and `report.SIGNAL_ALIASES`.
- **Status:** `todo`

### Z-301 — Say each number once in the inspector
- **Deepens:** Why does the inspector tell me the same thing three times in three different words?
- **Analogy:** One building, one panel: a Gini coefficient as a roof sign, as a Structure fact, and again in the detail report — three sentences, one number, and no pointer between any of them.
- **Where:** `viewer/js/inspector.js:204` `signsFor` renders "One name on the deed · Gini 0.71 across 3 authors" and `viewer/js/inspector.js:811` `_structure` renders "Ownership spread · Gini 0.71" with a different gloss, while `viewer/js/detail.js:202` renders it a third time · the same triple exists for zombie (`viewer/js/inspector.js:198` sign, `viewer/js/inspector.js:789` Structure fact, `viewer/js/detail.js:212` detail row), reverts (`viewer/js/inspector.js:201`, `viewer/js/inspector.js:661`, `viewer/js/inspector.js:799`, `viewer/js/detail.js:216`), clones (`viewer/js/inspector.js:189`, `viewer/js/inspector.js:751`), codes (`viewer/js/inspector.js:191`, `viewer/js/inspector.js:775`, `viewer/js/inspector.js:949`, `viewer/js/detail.js:225`) and debt (`viewer/js/inspector.js:187` Potholes, `viewer/js/inspector.js:511` the marker list, `viewer/js/inspector.js:947` "Written-down debt") · `viewer/js/inspector.js:665-667` is the precedent: the history section already says "repeating them here would be the second time one reader meets them"
- **Contract:** `none`.
- **Size:** M
- **Risk:** the signs list *is* the legend answered for one building (`viewer/js/inspector.js:161-164`), so each deletion must leave the claim reachable by an explicit "see above" pointer rather than by silence.
- **Acceptance:** `check('no-label-twice-in-one-panel', …)` in `viewer/js/main.js::runSelfTest` — select a building, a district and a region in turn and assert no `.insp-label` text occurs twice within any one panel's `textContent`.
- **Status:** `todo`

### Z-302 — Point the region's folder facts back at the districts under it
- **Deepens:** Does the plinth tell me anything the blocks standing on it do not?
- **Analogy:** A region re-asks the district's questions over a *set* — cohesion, folder cycles, "depends on", "changes with" — and prints each one twice in different words with nothing connecting them.
- **Where:** `viewer/js/inspector.js:1227` `_districtStructure` renders Cohesion and `viewer/js/inspector.js:1519` `_regionStructure` renders the same quantity recovered over the plinth from `d.edgesIn + d.edgesOut` at `viewer/js/inspector.js:1512` · `viewer/js/inspector.js:1247` "Folder cycle" against `viewer/js/inspector.js:1537` "Folder cycles" · `viewer/js/inspector.js:1301` `folderLinks` against `viewer/js/main.js`'s `viewer/js/inspector.js:1555` `_neighbourFolders`, which is the same three rows by another name · `viewer/js/inspector.js:1481-1491` spells out why the region's number is recovered rather than averaged, and that reason has to survive the edit
- **Contract:** `none`.
- **Size:** S
- **Risk:** none, provided the region's number stays labelled as recovered and never as the district's own; a mean of ratios is not a ratio and the existing comment is the whole argument.
- **Acceptance:** `check('region-points-at-its-districts', …)` in `viewer/js/main.js::runSelfTest` — select a region holding at least two districts and assert each duplicated Structure label carries a gloss naming the district rows it was summed from.
- **Status:** `todo`

### Z-303 — Wire up `districtForId`, or stop reading it
> **Merged with Z-288** — Z-288 is canonical: `districtForId` read at `inspector.js:978` and never initialised is one defect with one fix. Z-288 states the constructor guard and the loud failure as well, which Z-303's one-liner would not have added.
- **Deepens:** Does this co-change pair cross a folder boundary, or is the other file simply far away?
- **Analogy:** The "Changes together with" list marks a cross-folder link with a "↔ other district" tag, and on most cities the tag never appears, because the lookup it depends on was never installed.
- **Where:** `viewer/js/inspector.js:978` `const otherDistrict = this.districtForId && this.districtForId(other)` — read on every one of the four co-change rows · the constructor at `viewer/js/inspector.js:251-287` initialises `this.pathForId` at `viewer/js/inspector.js:264` and never declares `districtForId`, so the guard is permanently falsy and the `crossing` class at `viewer/js/inspector.js:980` is never added · `viewer/css/hud.css:467` already styles `.insp-link.crossing::after { content: "  ↔ other district"; color: #ff9a2e }`, so the marker is drawn by CSS and never switched on by JS · `viewer/js/main.js:3164` `positionOf` is the existing precedent for resolving an id to its district
- **Contract:** none — `main.js` already holds `columnIndex(...)` and `manifest.districts`, so `districtForId = (id) => (indexRowById().get(id) || [])[col.district]` is one line.
- **Size:** S
- **Risk:** none — the existing `otherDistrict !== undefined && otherDistrict !== null` guard at `viewer/js/inspector.js:979` must stay, so a non-resident partner still reads as "same district" rather than throwing.
- **Acceptance:** `check('inspector-crossing-marks', …)` in `viewer/js/main.js::runSelfTest` — select a resident building that has a co-change partner in another district and assert at least one `.insp-link.crossing` exists in `#inspector-metrics`.
- **Status:** `todo`

### Z-304 — Cap the debt-marker list, and settle the note editor's container
- **Deepens:** A file with 300 TODOs — do I have to read 300 rows, and where did the note I just saved go?
- **Analogy:** One panel grows without bound, and the note section is appended *after* an async write has already been aimed at the section above it.
- **Where:** `viewer/js/inspector.js:511` `if (b.debtMarkers && b.debtMarkers.length)` then `b.debtMarkers.map(...)` at `viewer/js/inspector.js:512`, resolving `source.s(text)` for each at `viewer/js/inspector.js:513` with no `.slice()` and no "+N more", against a section title that reads "Debt markers (312)" · `viewer/js/inspector.js:544` `this._loadCoupling(b, notesSection)` starts the async write and `viewer/js/inspector.js:545` `this._noteEditor(b)` then appends a second `<details>` to the same `this.metrics` at `viewer/js/inspector.js:848` · the resolve lands at `viewer/js/inspector.js:992-999`, mutating `container` after both appends · `viewer/js/inspector.js:327` sets `this.selected` *before* `viewer/js/inspector.js:335` clears `this.metrics.innerHTML`, so the guard at `viewer/js/inspector.js:968` only covers a *different* building
- **Contract:** `none`.
- **Size:** S
- **Risk:** the guard's ordering at `viewer/js/inspector.js:327`/`:335` is what keeps a stale resolve from re-parenting a live list; moving `_noteEditor` above the kick-off must not reorder those two lines.
- **Acceptance:** `check('inspector-debt-capped', …)` in `viewer/js/main.js::runSelfTest` — select a building whose `debtMarkers` exceeds the cap and assert the section renders the cap plus one explicit "+N more" line rather than N rows.
- **Status:** `todo`

### Z-305 — Make the tour say something specific, and stop writing inside its getter
- **Deepens:** Which module broke three times, and where is the money?
- **Analogy:** The tour visits one block per district in index order and recites a ladder of up to eight auto-derived counts; it can never name a file, so it can never say "this is the one that keeps breaking".
- **Where:** `viewer/js/tour.js:873` `get stops` samples one district per entry up to `MAX_TOUR_STOPS = 32` (`viewer/js/tour.js:835`) and writes `this.sampledFrom = all.length` at `viewer/js/tour.js:885` from inside the getter, which `viewer/js/tour.js:1097` then reads to build the disclosure · `viewer/js/tour.js:732` `districtCaption` is a ladder of `if`s over `zone`, `grade`, `knowledgeRisks`, `hotspots`, `cohesion`, `untestedRisk`, `cycles`, `hasReadme` and never opens a single per-file row · `viewer/js/main.js:1661` `WORKLIST_TERMS` already ranks seven per-file terms and carries a `phrase()` for each, so the sentence the tour cannot say is already written · `viewer/js/tour.js:1232` `d.distance.toFixed(2)` inside an SVG `<title>` throws when `d.distance` is undefined, while `viewer/js/tour.js:601` guards the same field with `district.distance >= 0 ? … : '—'`
- **Contract:** `none` — the extra captions read `district.gradeWhy` and one `index.json` row, both already present; a stop must be able to name its `history.SIGNALS` id.
- **Size:** L
- **Risk:** `tour-start` (`viewer/js/main.js:5512`) asserts `stops.length > 0` and `tour-no-jumps` reads the same route; a stop list that can be shorter than the district count must keep the `sampledFrom` disclosure at `viewer/js/tour.js:1097-1099`, and moving that assignment out of the getter must not change the memo key at `viewer/js/tour.js:875`.
- **Acceptance:** `check('tour-captions-name-a-signal', …)` in `viewer/js/main.js::runSelfTest` — assert every stop caption is distinct from every other, at least one names a specific `history.SIGNALS` id rather than only a district count, and `#tour-caption` survives a stop whose `distance` is undefined.
- **Status:** `todo`

### Z-306 — One signal-name table, and two `innerHTML` interpolations that skip the escape
- **Deepens:** Which named signals does this analyzer publish, and what is each one called in English?
- **Analogy:** The grade breakdown and the orientation brief are two lists of signals for one repository, their names are kept by hand in two viewer files, and two lines of City Hall interpolate a grade into markup without escaping it.
- **Where:** `analyzer/history.py:45` `SIGNALS` is 15 names and is what `gradeWhy` keys are · `viewer/js/inspector.js:212` `SIGNAL_NAMES` is 15 entries, one per `SIGNALS` name, and `viewer/js/inspector.js:245` prints `SIGNAL_NAMES[signal] || signal` so a gap degrades silently · `analyzer/emit.py:1087` `_risk_reasons` returns 11 *different* ids (`zombie`, `hotspots`, `defects`, `cycles`, …), which is the vocabulary `viewer/js/tour.js:224` `RISK_SIGNALS` translates · `viewer/js/main.js:1687` `GRADE_BITS` is a third hand-kept map from those same `SIGNALS` names to bitmasks · `viewer/js/tour.js:88` interpolates `cityGrade.baselineGrade` into a template and `viewer/js/tour.js:92` assigns it through `innerHTML`, while `viewer/js/tour.js:91` `escapeHtml(sig))` for the adjacent field proves the pattern is known; `viewer/js/tour.js:136-140` repeats it for `district.grade` and `district.baselineGrade` before `viewer/js/tour.js:143` `escapeHtml(s(row.name))` on the same `tr.innerHTML`
- **Contract:** `none` — `history.SIGNALS` is append-only and `_risk_reasons` ids are legend ids, so the two vocabularies stay separate; only the *English names* become one exported table.
- **Size:** M
- **Risk:** the `|| signal` fallback at `viewer/js/inspector.js:245` is why the drift was invisible, and removing it would turn a cosmetic gap into a blank row; keep the fallback and assert completeness instead.
- **Acceptance:** `test_viewer_signal_names_cover_the_analyzer` in `tests/test_deeper.py::ContractTests` — regex `viewer/js/inspector.js` and `viewer/js/tour.js` and assert `SIGNAL_NAMES`' keys are a superset of `{name for name, _ in history.SIGNALS}` and that `RISK_SIGNALS`' keys equal the ids `_risk_reasons` can return.
- **Status:** `todo`

### Z-307 — One colour and geometry table for the map, and fix its two coordinate conventions
- **Deepens:** Why is the map's amber not the selection's amber, and why is the same building in two places?
- **Analogy:** The minimap already imports `LINK_CSS` and still declares its own copy of the selection colour; and it paints a building from its corner while the selection ring on the same canvas paints it from its centre.
- **Where:** `viewer/js/minimap.js:26` `import { LINK_CSS } from './selection.js'` and `viewer/js/minimap.js:32` `const SELECTION = '#ffb347'` — byte-identical to `LINK_CSS.in`, which `viewer/js/selection.js:42` derives from `LINK_COLOURS.in` · `viewer/js/minimap.js:436` `GRADE` duplicates `viewer/css/hud.css:1072-1076` · `viewer/js/minimap.js:538` `'#8fd6ff'` duplicates `viewer/js/city.js:730`, `viewer/js/city.js:868`, `viewer/js/main.js:200` and `viewer/css/hud.css:931` · `viewer/js/minimap.js:412` `this.toCanvas(building.x || 0, building.y || 0, t)` uses the footprint's corner, while `viewer/js/minimap.js:473` and `viewer/js/main.js:3169` `positionOf` both use `(x + width/2, y + depth/2)` — so a building, its note pin and its filter dot sit half a footprint from each other · `viewer/js/minimap.js:501` the flow bend and `viewer/js/minimap.js:511-517` the arrowhead re-derive `viewer/js/selection.js:570` and `viewer/js/selection.js:584-588`
- **Contract:** `none` — one exported table for grades, the cone and the selection colour, plus a `host.buildingRect(id)`; `viewer/js/city.js:697` `lensColour` stays the only place a lens tint is computed.
- **Size:** M
- **Risk:** the "one source per colour" law — the new table must hold palette constants only and must not become a second copy of `lensColour`; `minimap-lens-follows` (`viewer/js/main.js:6737`) samples drawn pixels to prove it.
- **Acceptance:** `check('minimap-shares-the-overlay-colours', …)` in `viewer/js/main.js::runSelfTest` — assert the minimap's selection hex equals `LINK_CSS.in`, that its grade palette equals the five `.grade-*` backgrounds, and that a resident building's rectangle and its selection ring share a centre.
- **Status:** `todo`

### Z-308 — Stop `_size()` reallocating the canvas from inside a read
- **Deepens:** Why does dragging the map stutter, and why does the whole plan flash when I fold the map away?
- **Analogy:** Every pointer move asks the canvas how big it is, and the answer sometimes reallocates both canvases and throws away the background it had just drawn.
- **Where:** `viewer/js/minimap.js:164` `_size()` assigns `this.canvas.width`/`height` and `this.background.width`/`height` at `viewer/js/minimap.js:169-175` from inside what reads as a getter · `viewer/js/minimap.js:191` `_transform()` calls it and `viewer/js/minimap.js:205` `toWorld(event)` calls `_transform()`, so `viewer/js/minimap.js:241` `_move` reallocates on the first pointer move after any resize · `viewer/js/minimap.js:140` `_applyCollapsed` toggles the class that changes the canvas's CSS box, so the mutation is reachable from the `M` key and the toggle button · `viewer/js/minimap.js:129` already uses a `ResizeObserver` for `--footer-h`, so the pattern is in the file
- **Contract:** `none`.
- **Size:** S
- **Risk:** the cached `this.background` and `this.dirty` are coupled to the same size; an observer must resize both or the cached plan silently stretches, and `minimap-drawn` (`viewer/js/main.js:6730`) samples pixels off that background.
- **Acceptance:** `check('minimap-size-read-is-pure', …)` in `viewer/js/main.js::runSelfTest` — read `_transform()` twice at one size and assert `canvas.width` is unchanged by the second read, then change the canvas's CSS box and assert the width changes only after the resize notification.
- **Status:** `todo`

### Z-309 — Rank the palette by kind, and say what each result is
- **Deepens:** Which of these twelve results do I want, and why is a folder above the file I typed?
- **Analogy:** The go-to finder scores every candidate with one greedy number and then breaks ties by path length, so `main.js` can lose to `domain/main_test.js`.
- **Where:** `viewer/js/palette.js:38` `return score - hay.length * 0.02` — the only tiebreak in the scorer, and it is length, not kind · `viewer/js/palette.js:103` `scored.sort((a, b) => b.score - a.score || a.item.text.length - b.item.text.length)` reads `item.kind` nowhere except on an empty query at `viewer/js/palette.js:101` · `viewer/js/palette.js:13` `MAX_RESULTS = 12` · `viewer/js/palette.js:116-127` renders `kind`, `text` and `hint` only — no highlight of the matched characters and no grade, recency or floor count, though `viewer/js/facets.js:89` `NUMERIC` already has every column a hint would need and `viewer/js/main.js::setupPalette` builds the candidates
- **Contract:** `none` — the hint is assembled in `viewer/js/main.js::setupPalette` from the same index row the candidate came from; no new column.
- **Size:** M
- **Risk:** `palette-go-to` (`viewer/js/main.js:6629`) asserts the first result is the target by name, so a kind-first ranking must still put an exact name match at rank 0 and a locked city (no paths, `viewer/js/palette.js:76`) must degrade to folder-only ranking rather than re-sorting.
- **Acceptance:** `check('palette-ranks-by-kind-and-explains', …)` in `viewer/js/main.js::runSelfTest` — assert a file result outranks an equally-scoring folder result, that the matched characters are marked in the row, and that every row carries a hint naming its grade or its recency.
- **Status:** `todo`

### Z-310 — Folder-level notes, and a store a hostile key cannot poison
- **Deepens:** What did *I* conclude about this neighbourhood, and why is one of my imports now a note about nothing?
- **Analogy:** A note is keyed by file path, so a folder can carry none; and the export is merged into a plain object, so an entry keyed `__proto__` sets the prototype instead of writing a note.
- **Where:** `viewer/js/notes.js:33` `this.items = {}` and `viewer/js/notes.js:100` `this.items[path] = { text: item.text.trim(), at: … }` on an imported key, with `viewer/js/notes.js:47` `this.items = parsed && typeof parsed === 'object' ? parsed : {}` accepting whatever `JSON.parse` returned · `viewer/js/notes.js:76` `set(path, text)` writes the same way from the inspector · `viewer/js/inspector.js:1117` `showDistrict` renders no note editor at all; only `viewer/js/inspector.js:829` `_noteEditor` does, so a folder can carry none (Z-148 asks for the feature; this item is the keying and the import safety) · `viewer/js/main.js:1916` `renderNotesCard` resolves each note back to a building id by looking its path up in `index.json`
- **Contract:** `none` — notes are localStorage only and must never enter the manifest, or a locked city leaks them.
- **Size:** M
- **Risk:** `notes-pin` (`viewer/js/main.js:6022`) resolves a note's path through `index.json`, so file notes must keep exactly the path keying they have; a folder note needs its own namespace, not a new meaning for `path`.
- **Acceptance:** `check('notes-import-is-safe', …)` in `viewer/js/main.js::runSelfTest` — import a payload whose key is `__proto__` and assert `Object.getPrototypeOf(context.notes.items)` is still `Object.prototype` and that no `text` property appeared on it.
- **Status:** `todo`

### Z-311 — Name the canvas, and give the city a text digest
- **Deepens:** What is in this city, if I cannot see it?
- **Analogy:** The entire report lives in one `<canvas>` with no role, no name and no alternative, so a screen reader reaches the guide, the inspector and the palette and never the city itself.
- **Where:** `viewer/index.html:17` `<canvas id="scene"></canvas>` — no `role`, no `aria-label`, no `tabindex`, against a minimap canvas at `viewer/index.html:185` that sets all three in `viewer/js/minimap.js:96-104` · `viewer/index.html:201` `#map-labels` is `aria-hidden="true"`, so the projected district and street names are invisible to assistive technology too · `viewer/js/labels.js:283` is where those names are positioned, and `viewer/js/labels.js:301` `shown()` already returns them as strings · `viewer/js/main.js:2096` `renderLensKey` and `viewer/js/main.js:327` `syncGuideCounts` already compute the band counts and the per-legend totals a digest needs
- **Contract:** `none`.
- **Size:** L
- **Risk:** the digest must read the same numbers the guide reads, or it becomes a fourth denominator; `deeper-lenses-keyed` (`viewer/js/main.js:6661`) asserts the lens key sums to `context.resident.length`, and the digest must say which set it is counting rather than quietly agreeing.
- **Acceptance:** `check('city-has-a-text-digest', …)` in `viewer/js/main.js::runSelfTest` — assert `#scene` carries a non-empty accessible name and that a digest element states the city totals, the top three districts by lines, and the match count of the active filter with its denominator named.
- **Status:** `todo`

### Z-312 — Tell a locked reader which artefacts stay readable, and what a wrong passphrase means
- **Deepens:** This city is locked — what can I still read, and did I type the wrong passphrase or is the file damaged?
- **Analogy:** The manifest states in plaintext exactly which three artefact families are encrypted, and the reader is told instead that "every name, path and source body" is ciphertext — which the always-plaintext extension table makes false.
- **Where:** `analyzer/crypto.py:155` `"scope": ["strings.bin", "f/*.json", "f/*.src"]` is the honest enumeration, written into the unencrypted `city.json` beside `"backend": BACKEND_NAME` at `analyzer/crypto.py:156` · `viewer/js/vault.js:61` `constructor(manifest)` reads only `manifest.crypto.salt`, `.iterations` and `.keyBits` and never `scope`, so no surface can render it · `viewer/index.html:212` tells the reader "every name, path and source body is AES-256-GCM ciphertext", while `CLAUDE.md` and `analyzer/emit.py` keep `out/ext.bin` as a deliberate always-plaintext table so `ext:` filters work locked · `viewer/js/main.js:4705` the catch in `attemptUnlock` produces one sentence and `viewer/js/vault.js:128` `decryptFrame` throws a bare `Error` for a bad tag, so "wrong passphrase" and "this chunk is corrupt" are indistinguishable · there is no attempt counter anywhere, so a wrong passphrase can be retried without limit
- **Contract:** read the existing `manifest.crypto.scope` array; add no key and no artifact. `city.json`, `d/*.json`, `index.json`, `imports.json`, `bridges.json`, `summary.json` and `census.json` stay readable by design and must be listed as such.
- **Size:** M
- **Risk:** naming what stays readable must not become a claim the build cannot keep — the list is exactly what `crypto.py` encrypts, so a new plaintext table needs its own reason, the way `ext.bin` has one.
- **Acceptance:** `check('vault-states-its-scope', …)` in `viewer/js/main.js::runSelfTest` — assert the vault panel lists every family in `manifest.crypto.scope` as encrypted and names the plaintext artefacts, that its copy does not claim `ext:` is encrypted, and that a failed unlock distinguishes a wrong passphrase from an undecryptable record.
- **Status:** `todo`

### T7 — Emit contract, CLI, docs, tests & CI

The shape of the contract and the machinery around it: the manifest's own key set, the CLI's five subcommands, the tests that do not exist, the CI that does not run them, and the published counts that no longer match the tree.

### Z-313 — Make `build_manifest` return the manifest `emit_city` writes
- **Deepens:** "Why does the manifest a caller gets from `build_manifest` differ from the one on disk?"
- **Analogy:** the surveyor signs two plans of the same city; only one has the surveyor's stamp on it.
- **Where:** `analyzer/emit.py:1298` `build_manifest` is declared a pure function over `(analysis, layout, strings, options, crypto_meta, measured_caps)` · `analyzer/emit.py:1577` it `return manifest` with 35 top-level keys · `analyzer/emit.py:2248` the first, discarded call during `emit_city` · `analyzer/emit.py:2417` the second call after the string table is complete · `analyzer/emit.py:2418` `manifest["stringTable"] = {...}` is bolted on afterwards, so `city.json` has 35 keys and the function has 35 · `tests/test_emit.py:792` is the only test-module mention of `build_manifest`, and it is a comment.
- **Contract:** manifest key `stringTable{count, bytes, encrypted}` — it moves from a post-hoc assignment into the function's own return (or a named `finalize_manifest` the emitter calls).
- **Size:** S
- **Risk:** `none`
- **Acceptance:** `tests/test_emit.py::ManifestShapeTests::test_build_manifest_returns_the_key_set_emit_city_writes` — call `build_manifest` and `emit_city` on the same analysis and assert `set(build_manifest(...)) == set(load_manifest(out) )`.
- **Status:** `done` — acceptance present: test test_build_manifest_returns_the_key_set_emit_city_writes — its named acceptance is present: test test_build_manifest_returns_the_key_set_emit_city_writes

### Z-314 — Stop mapping an unknown district to id 0, which deletes a district silently
- **Deepens:** "Which neighbourhood just vanished from the city, and why is there no error?"
- **Analogy:** two districts both addressed to the same post office; the second parcel overwrites the first and the ledger shows one delivery.
- **Where:** `analyzer/emit.py:359` `district_order = {d.key: i for i, d in enumerate(layout.districts)}` is the only id authority · `analyzer/emit.py:364` `_building_order` sorts by `district_order.get(k, 0)`, so an unknown key is stable-sorted as district 0 · `analyzer/emit.py:2269` `district_id = district_order.get(key, 0)` in the chunk loop · `analyzer/emit.py:2277` `_write(os.path.join(out_dir, f"d/{district_id:04d}.json"), payload)` — the second key at 0 overwrites the first file with no error and no `caps` row · `analyzer/emit.py:1990` `district_order.get(record.district, 0)` writes the same 0 into `index.json`, so the index and the surviving chunk disagree.
- **Contract:** no new key; `district_order` becomes total over `analysis.files`, or a lookup miss raises with the offending key named.
- **Size:** S
- **Risk:** `none`
- **Acceptance:** `tests/test_emit.py::DistrictIdTests::test_a_file_in_an_unlaid_district_raises_instead_of_writing_d0000_twice`.
- **Status:** `done` — acceptance present: test test_a_file_in_an_unlaid_district_raises_instead_of_writing_d0000_twice — its named acceptance is present: test test_a_file_in_an_unlaid_district_raises_instead_of_writing_d0000_twice

### Z-315 — Give `manifest.caps` a reader, and guard its closed id set
> **Merged with Z-200** — Z-200 is canonical for the reader half (a `manifest.caps` surface). One half of Z-315 is not in Z-200 and is kept here: `_caps` raising its own `ValueError` naming an unknown cap id instead of a bare `KeyError` at `emit.py:860`, plus the closed-set guard test.
- **Deepens:** "The manifest admits in writing that a list was cut short — where in the city do I read that?"
- **Analogy:** the deed says the plot was surveyed at 200 m² but the surveyor's report is in a locked drawer, and the drawer has no key.
- **Where:** `analyzer/emit.py:1559` `"caps": _caps(analysis, measured_caps)` writes the disclosure on every city · `analyzer/emit.py:785` `CAP_ORDER` is a closed 5-tuple with no guard, and `analyzer/emit.py:860` `sorted(rows, key=lambda row: order[row["id"]])` raises `KeyError` on any id outside it · `tests/test_emit.py:1075` `CapDisclosureTests` covers the numbers thoroughly · `viewer/js/main.js:910` `renderBlindCard` reads `manifest.orientation.blind` into `#blind-card` and never touches `manifest.caps`, so nothing in the city shows any of it.
- **Contract:** no new manifest key; `manifest.caps` gains a row group in the existing `#blind-card` (`viewer/index.html:51`), and `_caps` raises its own `ValueError` naming the unknown id instead of a bare `KeyError`.
- **Size:** M
- **Risk:** `none`
- **Acceptance:** `check('caps-card')` in `viewer/js/main.js::runSelfTest`, plus `tests/test_emit.py::CapDisclosureTests::test_an_unknown_cap_id_is_reported_not_keyerrored`.
- **Status:** `done` — acceptance present: test test_an_unknown_cap_id_is_reported_not_keyerrored — its named acceptance is present: test test_an_unknown_cap_id_is_reported_not_keyerrored

### Z-316 — Replace the `flags.notes` substring contract with something that cannot match the wrong note
> **Merged with Z-216** — Z-216 is canonical: the substring contract in `BLIND_REASON_KEYWORDS` is one defect, whether it is fixed by making the notes match the table (Z-216) or by replacing the sweep with a keyed `flags.reasons[flag]` lookup (Z-316). Z-216's acceptance test is the stricter guard; the keyed lookup is an acceptable implementation of it, not a second item.
- **Deepens:** "The card that lists what this city cannot tell you attributes the harbour's reason to the hubs row — why?"
- **Analogy:** the sign on a closed bridge reads "No traffic — the harbour is empty", because it matched the wrong word in the wrong notice.
- **Where:** `analyzer/emit.py:1119` `BLIND_REASON_KEYWORDS` matches free prose by `keyword in note.lower()` · `analyzer/emit.py:1152` `"hubs": ("hub",)` — the only note in the analyzer containing `hub` as a substring is `analyzer/deps.py:456` "No third-party package imports found - the harbour is empty." · `analyzer/emit.py:1201-1204` the first match wins, so that harbour note is offered as the reason `hubs` is off · five further keywords (`cross-bracing`, `hidden`, `clone`, `abstract`, `coordination`) appear in no note the analyzer ever produces, so those rows read as a bare id with no reason.
- **Contract:** `manifest.orientation.blind` entries keep their `{id: reason}` shape; the reason becomes a keyed lookup (`analysis.flags.reasons[flag]`) rather than a substring sweep.
- **Size:** M
- **Risk:** `none`
- **Acceptance:** `tests/test_emit.py::ManifestExtensionTests::test_every_blind_reason_names_its_own_flag_and_matches_no_other_rows_note`.
- **Status:** `done**Status:** `

### Z-317 — Disclose the `--max-buildings` selection rule, not just that it bit
- **Deepens:** "The build says `truncated: true`. Which thousand files did it keep, and on what basis?"
- **Analogy:** a fire inspector stamps "survey incomplete" on the plan and never says which wing he actually walked.
- **Where:** `analyzer/emit.py:1508` `"truncated": analysis.truncated` is a bare boolean with no rule, no count and no order · `analyzer/walk.py:250-253` the selection rule is `entries.sort(key=lambda e: e.rel)` then `entries[:max_buildings]` — the first N by sorted path, so the kept set is alphabetical, not the heaviest or the hottest · `zion.py:130-131` `stats` prints `(truncated)` and nothing more · `zion.py:214-221` `cmd_build`'s whole output block never mentions truncation at all, so a city built with `--max-buildings` announces nothing.
- **Contract:** `meta` gains a sibling disclosure beside `truncated` — the cap, the kept count and the selection rule — additive and always present like `caps`.
- **Size:** S
- **Risk:** `none`
- **Acceptance:** `tests/test_walk.py::WalkerTests::test_truncation_is_reported_by_build_with_the_selection_rule` — shell out to `zion.py build --max-buildings`, assert the stdout line names the rule and that the manifest carries it.
- **Status:** `todo`
- **Supersedes:** Z-063

### Z-318 — Do not serve a city whose build failed
- **Deepens:** "`serve` printed a URL and the page is empty. What went wrong?"
- **Analogy:** the gatehouse opens the gate to a road that was never finished and prints the address on a banner.
- **Where:** `zion.py:313` `cmd_build(build_args)` is called and its return code is discarded, so an exit 2 (empty passphrase, bad `--compare`) is indistinguishable from success · `zion.py:300` the build only runs when `city.json` is absent or `--no-rebuild` · `zion.py:328-331` the server binds, prints `Zion serving <dir>` and the URL regardless of whether anything was written.
- **Contract:** none
- **Size:** S
- **Risk:** `none`
- **Acceptance:** `tests/test_cli.py::ServeTests::test_a_failed_build_stops_before_the_server_binds`.
- **Status:** `done` — acceptance present: test test_a_failed_build_stops_before_the_server_binds — its named acceptance is present: test test_a_failed_build_stops_before_the_server_binds

### Z-319 — Make a default `build` write to the cache dir, like `serve` does
> **Merged with Z-214** — Z-214 is canonical: `zion.py:188` defaulting `build` to `$CWD/out` while `serve` reads the cache dir is one defect. Z-319 also carries the CLAUDE.md invariant verbatim as its risk line; it adds no work Z-214 does not.
- **Deepens:** "The docs promise output never lands in the repository. Why did `build` write `./out`?"
- **Analogy:** the rule says all deliveries go to the depot; the driver with no address drops the parcel on the doorstep.
- **Where:** `zion.py:188` `out_dir = args.output or os.path.join(os.getcwd(), "out")` — `$CWD/out` · `zion.py:298` `cmd_serve` uses `args.output or cache_dir_for(args.repo)` · `zion.py:35` `cache_dir_for` is the helper that computes the out-of-repo location · `CLAUDE.md:280-281` states the invariant verbatim: "`analyzer/` must never write into the analyzed repo; output goes to `-o DIR` or the cache dir computed in `zion.py::cache_dir_for`" — which `zion.py:188` contradicts.
- **Contract:** none
- **Size:** S
- **Risk:** the CLAUDE.md invariant that `analyzer/` never writes into the analyzed repo
- **Acceptance:** `tests/test_cli.py::BuildTests::test_a_build_without_dash_o_writes_outside_the_repository`.
- **Status:** `done` — acceptance present: test test_a_build_without_dash_o_writes_outside_the_repository — its named acceptance is present: test test_a_build_without_dash_o_writes_outside_the_repository

### Z-320 — Let `serve` build what `build` can build
- **Deepens:** "`serve` cannot serve an encrypted or single-file city. Why does its build call hard-code three flags off?"
- **Analogy:** the front desk can only let you in through the one door it was told to keep unlocked.
- **Where:** `zion.py:302-311` `cmd_serve` synthesises an `argparse.Namespace` with `encrypt=False`, `single_file=False` and `no_source=False` hard-coded · `zion.py:394-401` the `serve` subparser has no `--encrypt`, `--single-file` or `--no-source` at all, so the namespace is the only way those could ever be set · `zion.py:55` `compare_baseline(args, analysis, passphrase=None)` is never given a key from `serve`, so `serve --compare` computes an HMAC baseline against a plaintext-keyed summary and every path reads as removed-and-added.
- **Contract:** none (the `serve` parser gains the same three flags `build` has, and threads `ZION_PASSPHRASE` into `compare_baseline`).
- **Size:** M
- **Risk:** `history.SIGNALS` keying — an encrypted `serve --compare` must use the HMAC key or every file reads as changed
- **Acceptance:** `tests/test_cli.py::ServeTests::test_serve_can_build_an_encrypted_city_and_compares_with_the_same_key`.
- **Status:** `done` — acceptance present: test test_serve_can_build_an_encrypted_city_and_compares_with_the_same_key — its named acceptance is present: test test_serve_can_build_an_encrypted_city_and_compares_with_the_same_key

### Z-321 — Make the `--fail-on` vocabulary one vocabulary
- **Deepens:** "`--fail-on new-zone-of-pain` reports 'unknown signal'. The README tells me to use it."
- **Analogy:** three clerks maintain three ledgers of the same street names and none of them has the other two's book.
- **Where:** `zion.py:410-413` the help text names 13 conditions; `analyzer/report.py:41-61` `TOTAL_KEYS` accepts 20 spellings (`oversized`, `orphans`, `knowledge`, `bugprone`, `codes`, `undeclared-dep`, `pain`, `defect`, `rising`, `hub`, `clone`, `hiddencoupling`, `undeclared` are all undocumented) · `analyzer/report.py:69-77` `SIGNAL_ALIASES` has no `rising-hotspots`, so `new-rising-hotspots` — a spelling both `zion.py:412` and `README.md:457` advertise — is unreachable · `analyzer/report.py:281` `SIGNAL_ALIASES.get(cond[4:])` is what rejects it · `debt`, `zone-of-pain` and `undeclared-dep` are unreachable for a deeper reason: `analyzer/history.py:45-62` `SIGNALS` records no such per-file signal, so `delta["became"]` can never carry them.
- **Contract:** no new keys; the three lists become one generated table, and a condition whose signal is not per-file says so instead of "unknown signal".
- **Size:** M
- **Risk:** `none`
- **Acceptance:** `tests/test_cli.py::FailOnVocabularyTests::test_every_documented_condition_resolves_and_every_resolvable_condition_is_documented`.
- **Status:** `todo`

### Z-322 — Stop the gate and the report prose from disagreeing with `history`
- **Deepens:** "The report says 4 files 'shrank by 10% or more' and `<signal>-up` failed on a signal that was falling. Which is lying?"
- **Analogy:** the clerk counts the crates that fitted on the cart and calls it the whole delivery, and the other clerk compares against a ledger column the last clerk never wrote.
- **Where:** `analyzer/report.py:339` prints "`len(d['grown'])` grown and `len(d['shrunk'])` shrunk by 10% or more", but `analyzer/report.py:250-252` already truncated `grown`, `shrunk` and `became` to `LIST_LIMIT`, so the printed count is a count of the printed list, not of the change · `analyzer/report.py:339`'s rule is also wrong: `analyzer/history.py:63-64` `GROWTH_MIN_LINES = 10` **and** `GROWTH_MIN_FRACTION = 0.1` are both required at `analyzer/history.py:240`, so no file under 20 lines can ever qualify · `analyzer/report.py:294` `now.get(key, 0) > delta["before"].get(key, 0)` defaults a key the baseline never recorded to 0, and `analyzer/history.py:274` sources `before` from `baseline.get("totals") or {}`, so any summary written before that total existed reports a rise from zero.
- **Contract:** none
- **Size:** S
- **Risk:** none
- **Acceptance:** `tests/test_cli.py::ReportGateTests::test_grew_and_shrunk_counts_are_the_totals_not_the_capped_list` and `test_a_signal_the_baseline_never_recorded_is_skipped_not_reported_as_a_rise`.
- **Status:** `todo`

### Z-323 — Settle which files each of the three filters counts
- **Deepens:** "The gate, the grade and the delta disagree about whether the same file is in scope. Which one is right?"
- **Analogy:** three surveyors of one building each exclude a different set of rooms and never publish which.
- **Where:** `analyzer/report.py:93` `over_budget` skips binary, data and vendored files — but not tests, so a 3,000-line fixture can fail a budget · `analyzer/grades.py:151-154` `gradable` is `_is_code(record) and not record.is_test`, which skips tests and keeps vendored · `analyzer/history.py:100` `totals` counts debt as `sum(f.debt_markers for f in files if _is_code(f))` with no test exclusion and no vendored exclusion, and every other total in that function uses a third filter again · `analyzer/report.py:78/173/239` three different caps (15 for most lists, 30 for `violations`, 30 for `overBudget`) apply to three adjacent sections with nothing saying why.
- **Contract:** none
- **Size:** M
- **Risk:** none
- **Acceptance:** `tests/test_deeper.py::DeeperSignalTests::test_budgets_grade_and_delta_agree_on_which_files_count`.
- **Status:** `todo`

### Z-324 — Test `zion.py stats`, and print more than four of the twenty-four flags
- **Deepens:** "Which command tells me what this repository's history is too thin to support? `stats` computes all twenty-four and prints four."
- **Analogy:** the porter knows every room in the hotel and tells you the temperature.
- **Where:** `zion.py:86` `cmd_stats` has no test anywhere; the suite never shells out to it · `zion.py:121-123` the `--json` branch that returns the full `payload` — including all 24 `RepoFlags` at `zion.py:117` — has no test either · `zion.py:151-152` prints `authorship`, `churn`, `weathering`, `skybridges` and nothing else, while `analyzer/metrics.py`'s `RepoFlags` declares 24 and `zion.py:153-154` then prints `flags.notes`, so the text output names four of the twenty-four the JSON it can emit carries.
- **Contract:** none
- **Size:** M
- **Risk:** none
- **Acceptance:** `tests/test_cli.py::StatsTests::test_json_carries_every_repo_flag_and_the_text_output_names_the_ones_that_are_off`.
- **Status:** `done` — acceptance present: test test_json_carries_every_repo_flag_and_the_text_output_names_the_ones_that_are_off — its named acceptance is present: test test_json_carries_every_repo_flag_and_the_text_output_names_the_ones_that_are_off
- **Supersedes:** Z-024, Z-159

### Z-325 — Test `serve` and `bench`, and stop advertising `bench run`
- **Deepens:** "Two of the five subcommands have never been run by anything. What do they actually do?"
- **Analogy:** the sign on the door of the one office that is never opened still lists opening hours.
- **Where:** `zion.py:291` `cmd_serve` is invoked by no test in the 16-module suite · `zion.py:346` `cmd_bench` likewise · `zion.py:417` advertises `choices=["generate", "run"]`, so `--help` promises `bench run` · `zion.py:354` every action other than `generate` prints "is not implemented yet" and returns 2 · `bench/results.md:30-41` publishes a 50,013-file benchmark that no code path in the repository can produce without a browser.
- **Contract:** none
- **Size:** M
- **Risk:** none
- **Acceptance:** `tests/test_cli.py::BenchTests::test_bench_generate_writes_a_repository_and_bench_run_is_either_implemented_or_not_advertised` and `tests/test_cli.py::ServeTests::test_serve_returns_a_url_and_serves_city_json`.
- **Status:** `done` — acceptance present: test test_bench_generate_writes_a_repository_and_bench_run_is_either_implemented_or_not_advertised, test test_serve_returns_a_url_and_serves_city_json — its named acceptance is present: test test_bench_generate_writes_a_repository_and_bench_run_is_either_implemented_or_not_advertised, test test_serve_returns_a_url_and_serves_city_json
- **Supersedes:** Z-012, Z-159

### Z-326 — Test `report --baseline FILE` and the `--encrypt` passphrase branches
- **Deepens:** "The two code paths a CI pipeline would actually use — a committed baseline file and a secret from the environment — are the two with no test at all."
- **Analogy:** the two doors the after-hours shift is let through have never been tried, and the safe combination comes from a box nobody has opened.
- **Where:** `zion.py:257-261` the `--baseline FILE` branch: `history.load_summary`, the "not a Zion summary" exit 2, and the path a workflow is meant to use — `tests/test_insights.py:254` exercises only `--compare REV`, so this branch is unreferenced · `zion.py:189-198` `ZION_PASSPHRASE` → `getpass` → "error: empty passphrase" exit 2, three branches, none tested · `analyzer/report.py:28-30` the module docstring promises "the report says so rather than passing silently" for a missing baseline — a promise about the code path at `analyzer/report.py:284-285` and `:292-293`.
- **Contract:** none
- **Size:** M
- **Risk:** none
- **Acceptance:** `tests/test_cli.py::ReportBaselineTests::test_a_baseline_file_produces_a_delta_and_a_foreign_file_exits_two` and `tests/test_cli.py::EncryptFlagTests::test_an_empty_passphrase_env_exits_two_and_a_set_one_builds_a_locked_city`.
- **Status:** `done` — acceptance present: test test_a_baseline_file_produces_a_delta_and_a_foreign_file_exits_two, test test_an_empty_passphrase_env_exits_two_and_a_set_one_builds_a_locked_city — its named acceptance is present: test test_a_baseline_file_produces_a_delta_and_a_foreign_file_exits_two, test test_an_empty_passphrase_env_exits_two_and_a_set_one_builds_a_locked_city
- **Supersedes:** Z-159

### Z-327 — Test the self-test harness's own failure modes
- **Deepens:** "The rule is that a self-test which stops early is itself a failure. Who is checking the thing that enforces it?"
- **Analogy:** the fire alarm has a test button nobody presses, and its memory is not cleared between drills.
- **Where:** `viewer/js/main.js:4936` `bounded(step, promise, ms = 8000)` turns a timeout **and** a rejection into a red check — the invariant `CLAUDE.md:200-204` rests on, with no test · `viewer/js/main.js:4923` `selfTestProgress = { step, complete: false }` and `viewer/js/main.js:4970-4972` `ok: passed === results.length && complete` with `stoppedAt` naming the death step are never asserted against a truncated run · `viewer/js/main.js:4986` `let selfTestResults = []` is module-global and `viewer/js/main.js:4997` does `const results = selfTestResults`, so a second `runSelfTest()` appends to the first run's verdicts and `total` grows · nothing in the 307-test suite references `bounded`, `complete` or `stoppedAt`.
- **Contract:** none
- **Size:** M
- **Risk:** the CLAUDE.md invariant that the viewer's self-test must be able to fail loudly and completely
- **Acceptance:** `check('harness-truncation-is-red')` and `check('harness-rerun-does-not-accumulate')` in `viewer/js/main.js::runSelfTest`.
- **Status:** `todo`

### Z-328 — Mirror the second bitmask, the alias table, `EXTRA_TERMS` and the two "always" sets
- **Deepens:** "We mirrored `FLAG_BITS` by position. What keeps `FLAG_BITS2`, `is:codeviolation`, `grade:` and the two sets of "always" rows honest?"
- **Analogy:** one gate has a turnstile and a lock; the second door, the side entrance and the staff-only list have no one checking them.
- **Where:** `viewer/js/facets.js:58-62` `FLAG_BITS2` mirrors `analyzer/emit.py:1683-1693`'s three `FLAG2_*` bits and **nothing** checks it — `tests/test_deeper.py:89` reads only the `FLAG_BITS` block · `viewer/js/facets.js:73` `FLAG_ALIASES = { codeviolation: 'codes' }` resolved at `viewer/js/facets.js:217` is never exercised by any test, so a typo is an accepted spelling that matches nothing · `viewer/js/main.js:2632` `EXTRA_TERMS` (`grade:`, `under:`) and `viewer/js/main.js:2638` `extraClauses` live outside `facets.js` by design and are covered only by the browser · `analyzer/emit.py:945` `ALWAYS_ON_LEGEND` (13 ids) and the 14 `kind: null` rows at `viewer/js/main.js:183` onward are **different sets** — `lit_windows`, `town_hall`, `parks`, `silos`, `monuments`, `oversized`, `grades` are always-on but have switches; `main_sequence`, `instability`, `experts`, `timeline`, `trend`, `abstractness`, `teams` have no switch but are gated by flags — and `CLAUDE.md:176-179` warns not to conflate them while nothing reconciles them.
- **Contract:** `FLAG2_*` bit names and the `is:` alias table; no new bits, no new columns.
- **Size:** M
- **Risk:** the CLAUDE.md invariant that `INDEX_COLUMNS` and `FLAG_*` are append-only with two bitmasks
- **Acceptance:** `tests/test_deeper.py::ContractTests::test_viewer_flag_bits2_names_mirror_emit` and `tests/test_deeper.py::ContractTests::test_flag_aliases_and_extra_terms_resolve_to_a_real_column`, plus `tests/test_third_layer.py::MirrorTests::test_the_always_on_legend_set_and_the_no_switch_rows_are_both_accounted_for`.
- **Status:** `todo`
- **Supersedes:** Z-151

### Z-329 — Test the two hand-written readers of previous state
- **Deepens:** "Who checks the tar extractor that unpacks an old revision, and who checks that the census actually forgets after thirty builds?"
- **Analogy:** the only door with a lock on it and the only ledger with a page limit are both maintained by someone who has left.
- **Where:** `analyzer/history.py:295` `_extract` is the single hand-written tar reader in the pipeline, and `analyzer/history.py:308` `if not destination.startswith(base + os.sep): continue` is the **only** path-traversal guard anywhere in the repository — no test names `_extract`, `analyze_revision` or `history.py` at all; `tests/test_insights.py:254` reaches it only indirectly through `zion.py report --compare` on a repository the fixture owns, where no member name can be hostile · `analyzer/history.py:41` `CENSUS_LIMIT = 30` and `analyzer/history.py:184` `entries[-CENSUS_LIMIT:]` are the retention rule, and `tests/test_third_layer.py:287` `test_census_keeps_one_entry_per_commit` only ever reaches two entries, so the cutoff has never executed.
- **Contract:** `census.json{format, root, keying, entries[]}` — unchanged; this pins what is already emitted.
- **Size:** M
- **Risk:** none
- **Acceptance:** `tests/test_history.py::ExtractionTests::test_a_traversing_member_is_skipped_and_the_analyzed_repo_is_untouched` and `tests/test_history.py::CensusRetentionTests::test_the_thirty_first_build_drops_the_oldest_entry`.
- **Status:** `todo`

### Z-330 — Give CI the jobs it is missing
- **Deepens:** "The repository has 307 tests, a 120-check browser harness and a documented gate. Which of them does CI run?"
- **Analogy:** a city with an inspector, a survey office and a health department that has one employee, whose only job is repainting the waterfront.
- **Where:** `.github/workflows/pages-vllm.yml:1` the repository's **only** workflow, named "Deploy vLLM city to GitHub Pages" · `.github/workflows/pages-vllm.yml:38` its one build step is `python3 zion.py build vllm -o _site` — no tests, no `?selftest=1`, no `--fail-on`, no lint, no matrix, no coverage · `.github/workflows/pages-vllm.yml:24/27/33/40/52` every action is tag-pinned (`checkout@v4`, `setup-python@v5`, `upload-pages-artifact@v3`, `deploy-pages@v4`), so a moved tag changes the build · `.github/workflows/pages-vllm.yml:31` the `fetch-depth: 0` vLLM clone is uncached and re-downloads full history on every scheduled run · `.github/workflows/pages-vllm.yml:38` the artifact it publishes is a plaintext index of vLLM's paths, authors and docstrings, and neither this workflow nor `README.md` says so.
- **Contract:** none — six jobs: `unittest` on a 3.9/3.11 matrix, a headless self-test job driven on a wall clock (not `--virtual-time-budget`, which is what makes `tour-no-jumps` read red), a legend/flag/facet mirror job, a docs-accuracy job, a `bench` regression job, and a Pages job that also builds `--single-file` and installs `404.html`.
- **Size:** L
- **Risk:** none
- **Acceptance:** `tests/test_cli.py::WorkflowTests::test_every_workflow_pins_actions_by_sha_and_runs_the_suite`.
- **Status:** `todo`
- **Supersedes:** Z-149, Z-150

### Z-331 — Correct the published counts and line references that are now wrong
> **Merged with Z-211** — Z-211 is canonical: the published counts and line references that no longer match the tree are one defect with one deliverable — a test that *derives* the numbers rather than a hand-edited list. Z-331's wider sweep stays under Z-331 and lands inside Z-211's wave: `README.md:147`/`150`, `README.md:1220-1221`, and the `docs/FEATURE_IMPROVEMENTS.md:1630`/`:1722`/`:1757` figures.
- **Deepens:** "Which sentence in the documentation should I believe, and which one did the tree leave behind?"
- **Analogy:** the guidebook lists fourteen landmarks and there are thirteen; the map legend says 152 streets and the city has 307.
- **Where:** `README.md:147` "Fourteen rows are like that today" and `README.md:150` names `externals` among them — but `viewer/js/main.js:216` gives `externals` a real `kind: 'mesh'` switch over `harbour-crates`/`harbour-gantries`, so it is 13, exactly as `CLAUDE.md:177-178` already says · `README.md:1063` "121 distinct `check()` names across 126 call sites" and `README.md:1064` "Nine of them are `vault-*`" — the recipe it prints at `README.md:1075-1077` yields **95** distinct names (33 of the 159 call sites are multi-line and the grep cannot see them) and **7** `vault-*` names, so the arithmetic at `README.md:1071` and the totals at `README.md:1051` and `CLAUDE.md:33` do not add up · `CLAUDE.md:41` says "116 distinct `check()` names" where the tree has 121 · `README.md:1220` points at `viewer/js/tour.js:20` for `CityHall` (it is line 21) and `README.md:1221` at `viewer/js/city.js:3173` for `createCityHall` (it is line 3183) · `docs/FEATURE_IMPROVEMENTS.md:1630` "Baseline today: **152 tests, OK, ~37 s**" and its §4.3/§4.4 expect `total: 100` / `total: 108` · `docs/FEATURE_IMPROVEMENTS.md:1722` "`LEGEND_SPEC` — 49 rows" (52) and `docs/FEATURE_IMPROVEMENTS.md:1757` "Current 21" `INDEX_COLUMNS` (33), with `emit.py:608`/`emit.py:967`/`emit.py:1002` cited where the code now sits at 1298/1644/1698.
- **Contract:** none
- **Size:** M
- **Risk:** none
- **Acceptance:** `tests/test_cli.py::DocsAccuracyTests::test_every_count_and_line_reference_in_readme_and_claude_md_matches_the_tree`.
- **Status:** `todo`

### Z-332 — Make the committed measurements and the vendor pin reproducible or drop them
- **Deepens:** "The benchmark table and the provenance hash are both claims about this tree. What would notice if either stopped being true?"
- **Analogy:** the plaque by the harbour records the tonnage of a ship that was broken up years ago, and nobody checks the plaque.
- **Where:** `bench/results.md:71` publishes the gate as "Draw calls ≤ 60: … asserted by the in-browser self-test", but `viewer/js/main.js:6809` asserts `payload.drawCalls <= 80 && growsWithPopulation <= 4` — the published ceiling and the enforced one disagree · `bench/results.md:12-13` and `:32-41` publish the 28-file, 357-file and 50,013-file figures, the build times, the city size and the resident counts, and no script in `bench/generate_repo.py` or the test suite regenerates or regression-checks any of them · `vendor/PROVENANCE.md:7` records `SHA-256 (first 16): 76dea8151bc9352a` for `vendor/three.module.js` and no test recomputes it, so a re-vendored file with a different version would ship silently while the provenance file kept the old claim · `analyzer/crypto.py:61` `from vendor.aes_gcm import gcm_encrypt` resolves only because `zion.py:21` puts the repo root on `sys.path` — `vendor/` has no `__init__.py`, so importing the analyzer from any other working directory raises `ModuleNotFoundError`.
- **Contract:** none — a claims check plus a hash check; the `vendor/` namespace package gets an explicit `__init__.py` so the import is not cwd-dependent.
- **Size:** M
- **Risk:** none
- **Acceptance:** `tests/test_cli.py::CommittedClaimsTests::test_vendor_hash_matches_provenance_and_bench_gate_matches_the_self_test`.
- **Status:** `todo`

---

## §3 Waves and file ownership

This section answers one question: can 133 items be built by parallel agents without two of them editing the same file at the same time? Yes — with a single-owner rule and one serial contract lane. The rule is:

> **Every implementation file in this repository has exactly one owner track for the whole programme.** Any item whose *Where* names a file it does not own is filed against that file's owner, and the owner makes the edit in the same commit.

### §3.1 The files each track touches

Derived from the **Where** field of every item in that track. Paths are repository-relative.

**T1 — Correctness & honesty** (18 items)
`CLAUDE.md`, `README.md`, `analyzer/architecture.py`, `analyzer/clones.py`, `analyzer/deps.py`, `analyzer/emit.py`, `analyzer/gitmeta.py`, `analyzer/health.py`, `analyzer/history.py`, `analyzer/metrics.py`, `analyzer/owners.py`, `analyzer/parse/__init__.py`, `analyzer/parse/brace.py`, `analyzer/parse/python_ast.py`, `analyzer/report.py`, `analyzer/testmap.py`, `analyzer/walk.py`, `viewer/js/city.js`, `viewer/js/facets.js`, `viewer/js/inspector.js`, `viewer/js/main.js`, `viewer/js/tour.js`, `zion.py`

**T2 — Analysis signals & depth** (21 items)
`analyzer/architecture.py`, `analyzer/clones.py`, `analyzer/deps.py`, `analyzer/emit.py`, `analyzer/gitmeta.py`, `analyzer/health.py`, `analyzer/metrics.py`, `analyzer/owners.py`, `analyzer/parse/__init__.py`, `analyzer/report.py`, `analyzer/testmap.py`, `viewer/js/city.js`, `viewer/js/facets.js`, `viewer/js/main.js`, `viewer/js/tour.js`

**T3 — Parsers & language coverage** (16 items)
`analyzer/clones.py`, `analyzer/emit.py`, `analyzer/metrics.py`, `analyzer/parse/__init__.py`, `analyzer/parse/brace.py`, `analyzer/parse/filenames.py`, `analyzer/parse/markup.py`, `analyzer/parse/notebook.py`, `analyzer/parse/python_ast.py`, `analyzer/parse/tabular.py`, `analyzer/testmap.py`

**T4 — Performance, memory & scale** (16 items)
`analyzer/architecture.py`, `analyzer/emit.py`, `analyzer/gitmeta.py`, `analyzer/health.py`, `analyzer/history.py`, `analyzer/metrics.py`, `analyzer/owners.py`, `analyzer/report.py`, `viewer/js/city.js`, `viewer/js/facade.js`, `viewer/js/main.js`, `viewer/js/palette.js`, `viewer/js/stream.js`, `zion.py`

**T5 — City form, 3D storytelling & ground plan** (22 items)
`analyzer/emit.py`, `analyzer/layout.py`, `viewer/index.html`, `viewer/js/cameras.js`, `viewer/js/city.js`, `viewer/js/facade.js`, `viewer/js/inspector.js`, `viewer/js/interior.js`, `viewer/js/labels.js`, `viewer/js/main.js`, `viewer/js/parts/structure.js`, `viewer/js/selection.js`, `viewer/js/shapes.js`

**T6 — Finding, comparing, teaching, HUD & accessibility** (20 items)
`analyzer/emit.py`, `analyzer/history.py`, `analyzer/report.py`, `viewer/index.html`, `viewer/js/city.js`, `viewer/js/detail.js`, `viewer/js/facets.js`, `viewer/js/inspector.js`, `viewer/js/labels.js`, `viewer/js/main.js`, `viewer/js/minimap.js`, `viewer/js/notes.js`, `viewer/js/palette.js`, `viewer/js/selection.js`, `viewer/js/tour.js`, `viewer/js/vault.js`

**T7 — Emit contract, CLI, docs, tests & CI** (20 items)
`.github/workflows/pages-vllm.yml`, `CLAUDE.md`, `README.md`, `analyzer/emit.py`, `analyzer/grades.py`, `analyzer/history.py`, `analyzer/metrics.py`, `analyzer/report.py`, `analyzer/walk.py`, `bench/results.md`, `vendor/PROVENANCE.md`, `vendor/__init__.py`, `viewer/js/facets.js`, `viewer/js/main.js`, `zion.py`

### §3.2 The ownership matrix

One owner per file. "Routes through" is every *other* track whose items name the file and must file the change against the owner. The tie-break, where two tracks claim a file equally, is the track whose item does more work in it; failing that, the lower track number.

| file | owner | routes through |
|---|---|---|
| `analyzer/emit.py` | **T7** | T1, T2, T3, T4, T5, T6 |
| `viewer/js/main.js` | **T7** | T1, T2, T4, T5, T6 |
| `viewer/js/facets.js` | **T7** | T1, T2, T6 |
| `analyzer/metrics.py` | T2 | T1, T3, T4, T7 |
| `analyzer/health.py` | T2 | T1, T4 |
| `analyzer/architecture.py` | T2 | T1, T4 |
| `analyzer/owners.py` | T2 | T1, T4 |
| `analyzer/testmap.py` | T2 | T1, T3 |
| `analyzer/deps.py` | T2 | T1 |
| `analyzer/gitmeta.py` | T1 | T2, T4 |
| `analyzer/clones.py` | T1 | T2, T3 |
| `analyzer/walk.py` | T1 | T7 |
| `analyzer/history.py` | T7 | T1, T4, T6 |
| `analyzer/report.py` | T7 | T1, T2, T4, T6 |
| `analyzer/grades.py` | T7 | — |
| `analyzer/crypto.py` | T7 | — |
| `analyzer/layout.py` | T5 | — |
| `analyzer/parse/__init__.py` | T3 | T1, T2 |
| `analyzer/parse/brace.py` | T3 | T1 |
| `analyzer/parse/python_ast.py` | T3 | T1 |
| `analyzer/parse/markup.py` | T3 | — |
| `analyzer/parse/notebook.py` | T3 | — |
| `analyzer/parse/tabular.py` | T3 | — |
| `analyzer/parse/filenames.py` | T3 | — |
| `viewer/js/city.js` | T5 | T1, T2, T4, T6 |
| `viewer/js/facade.js` | T5 | T4 |
| `viewer/js/labels.js` | T5 | T6 |
| `viewer/js/selection.js` | T5 | T6 |
| `viewer/js/cameras.js` | T5 | — |
| `viewer/js/shapes.js` | T5 | — |
| `viewer/js/parts/structure.js` | T5 | — |
| `viewer/js/interior.js` | T5 | — |
| `viewer/js/inspector.js` | T6 | T1, T5 |
| `viewer/js/detail.js` | T6 | — |
| `viewer/js/minimap.js` | T6 | — |
| `viewer/js/notes.js` | T6 | — |
| `viewer/js/tour.js` | T6 | T1, T2 |
| `viewer/js/vault.js` | T6 | — |
| `viewer/js/palette.js` | T6 | T4 |
| `viewer/index.html` | T6 | T5 |
| `viewer/css/hud.css` | T6 | T3 |
| `viewer/js/stream.js` | T4 | — |
| `zion.py` | T7 | T1, T4 |
| `README.md` | T7 | T1 |
| `CLAUDE.md` | T7 | T1 |
| `bench/results.md` | T7 | — |
| `vendor/PROVENANCE.md` | T7 | — |
| `vendor/__init__.py` | T7 | — |
| `.github/workflows/pages-vllm.yml` | T7 | — |

**Why the three contract files have one owner each, and why that owner is T7.** `analyzer/emit.py` is named by 57 of the 133 items, `viewer/js/main.js` by 43 and `viewer/js/facets.js` by 8. Splitting them by track would mean six agents in `emit.py` at once, and would put a `LEGEND_SPEC` row (T2) in a different commit from its `LEGEND_KEYS` row (T6) — which is exactly the drift Z-313, Z-315, Z-316, Z-297, Z-300 and Z-328 exist to stop. One owner for all three means a legend row, its guide switch and its query word land in one commit by construction. The cost is stated plainly in §3.3: this is the programme's critical path.

**Test modules are owned the same way.** A test module has one owner; an item whose *Acceptance* names a module it does not own files the test against that module's owner.

| test module | owner | notes |
|---|---|---|
| `tests/test_emit.py` | T7 | the manifest's own contract |
| `tests/test_cli.py` | T7 | `zion.py`'s five subcommands |
| `tests/test_insights.py` | T7 | history, delta, report |
| `tests/test_third_layer.py` | T7 | `MirrorTests` — legend/flag/facet totality |
| `tests/test_deeper.py` | T7 | `ContractTests` — the emit↔viewer mirrors |
| `tests/test_history.py` | T7 | **new module** (Z-329) |
| `tests/test_golden.py` | T7 | golden fixture; re-derived by any parser change |
| `tests/test_health.py` | T2 | `health.py`'s signals |
| `tests/test_people.py` | T2 | owners, Gini, CODEOWNERS, sole-tenant |
| `tests/test_trade_and_clones.py` | T1 | clones, fingerprinting, floor attribution |
| `tests/test_gitmeta.py` | T1 | `gitmeta.py` |
| `tests/test_walk.py` | T1 | `walk.py` |
| `tests/test_parsers.py` | T3 | the whole `analyzer/parse/` tree |

`tests/test_layout.py`, `tests/test_grades.py`, `tests/test_crypto.py`, `tests/test_nesting.py` and `tests/test_scale.py` are named by no item in this file and keep their existing owners from generation one.

Two files in the matrix above are named by items only as **evidence**, not as an edit target, and are listed so the owner is already decided if that changes: `analyzer/crypto.py` (Z-312 reads its `scope` so the vault copy can state what stays readable) and `viewer/css/hud.css` (Z-303 reads the rule that styles `.insp-link.crossing::after`, Z-307 reads the grade palette it wants to import, Z-240 measures the stylesheet it just parsed). No gen-two item edits either file.

### §3.3 Waves

**21 waves. Wave 1 is a serial contract lane; Waves 2–21 are parallel sets whose items touch pairwise-disjoint files.**

Ordering rule: a wave depends only on the *contract decisions* of Wave 1 — never on the geometry or data changes of another wave. Six dependencies are stated by the items themselves or follow directly from their **Where** fields, and each is placed after its predecessor: **Z-204** before **Z-201** (Z-204's own risk line: a cap's `kept`/`dropped` is meaningless if a second pass can zero it), **Z-209** before **Z-234** (one import graph before the reachability number built on it), **Z-207** before **Z-227** (one debt field before the populations are named), **Z-275** before **Z-285** (the caps board needs the `plazaY` key Z-275 adds), **Z-290** before **Z-291** (the mid tier changes the `LEGEND_KEYS.regions` row Z-290 changes), **Z-217** before **Z-234** (a new `flags2` word cannot be declared before `DERIVED` stops shadowing `FLAG_BITS2`).

#### Wave 1 — the contract lane (91 ids: 84 items + 7 merged; serial within itself, two agents in parallel)

Every item that touches `analyzer/emit.py`, `viewer/js/main.js` or `viewer/js/facets.js`. It is split into two **disjoint sub-lanes** that can run concurrently:

- **Sub-lane E — 57 items.** Every item that touches `analyzer/emit.py`. Serial among themselves.
- **Sub-lane M — 27 items.** Every item that touches `viewer/js/main.js` and *not* `analyzer/emit.py`. Serial among themselves.
- **The join set — 16 items.** `Z-200`, `Z-230`, `Z-238`, `Z-271`, `Z-277`, `Z-278`, `Z-280`, `Z-281`, `Z-282`, `Z-283`, `Z-284`, `Z-285`, `Z-289`, `Z-292`, `Z-300`, `Z-306` need `emit.py` and `main.js` in the same commit. They close the gap between the two sub-lanes and are executed by the contract owner, in the order below.
- **`facets.js` has no lane of its own.** All eight items that touch it also touch one of the other two: five with `main.js` alone (`Z-217`, `Z-294`, `Z-295`, `Z-297`, `Z-309`) and three with `emit.py` (`Z-230`, `Z-234`, `Z-328`).

Sub-lane order inside Wave 1, because nothing that *adds* a legend row, a flag bit or an index column may start before the rules for declaring one:

1. **Decisions and mirrors first** — `Z-217` (+`Z-293`, `Z-296`), `Z-294`, `Z-295`, `Z-297`, `Z-313`, `Z-314`, `Z-327`, `Z-328`. These decide how an `is:` word resolves, how `build_manifest` relates to `city.json`, how the harness fails, and what mirrors `FLAG_BITS2`/`FLAG_ALIASES`/`EXTRA_TERMS`.
2. **Then the additions**, in id order: `Z-201`, `Z-203`, `Z-205`, `Z-207`, `Z-208`, `Z-210`, `Z-213`, `Z-215`, `Z-216` (+`Z-316`), `Z-218`, `Z-219`, `Z-220`, `Z-221`, `Z-222`, `Z-223`, `Z-224`, `Z-225`, `Z-226`, `Z-227`, `Z-228`, `Z-229`, `Z-230`, `Z-231`, `Z-232`, `Z-233`, `Z-234`, `Z-235`, `Z-236`, `Z-237`, `Z-238`, `Z-249`, `Z-253`, `Z-257`, `Z-262`, `Z-263`, `Z-264`, `Z-265`, `Z-266`, `Z-267`, `Z-269`, `Z-270`, `Z-271` (+`Z-202`), `Z-272`, `Z-273`, `Z-275`, `Z-277`, `Z-278`, `Z-279`, `Z-280`, `Z-281`, `Z-282`, `Z-283`, `Z-284`, `Z-285`, `Z-286`, `Z-287`, `Z-288` (+`Z-303`), `Z-289`, `Z-290`, `Z-291`, `Z-292`, `Z-298`, `Z-300`, `Z-302`, `Z-304`, `Z-305`, `Z-306`, `Z-307`, `Z-308`, `Z-309`, `Z-310`, `Z-311`, `Z-312`, `Z-317`, `Z-321`.
3. **Then the readers** — `Z-200` (+`Z-299`, `Z-315`).

Wave 1 raises the self-test total from 117 by the **42 named `check('…')`** its items add (`caps-disclosure-rendered`, `every-is-word-reaches-a-bit-or-a-column`, `numeric-words-have-a-column`, `harness-truncation-is-red`, `harness-rerun-does-not-accumulate`, `query-similar`, `query-sort`, `prop-caps-ranked`, `far-tier-says-so`, `every-lens-has-bands`, `street-plates-drawn`, `impact-lanes-instanced`, `import-lanes-instanced`, `newly-flagged-plates`, `floor-flags-packed`, `ownership-columns-instanced`, `code-notices-name-the-rule`, `size-lens-banded`, `caps-board-present-only-when-truncated`, `interior-scales-and-counts`, `district-ai-marks`, `district-for-id-wired`, `survey-marks-on-the-ground`, `lod-budgeted-per-district`, `three-lod-tiers`, `risk-terrace-lifts-the-plate`, `health-cards-scope-to-the-filter`, `no-label-twice-in-one-panel`, `region-points-at-its-districts`, `inspector-debt-capped`, `tour-captions-name-a-signal`, `minimap-shares-the-overlay-colours`, `minimap-size-read-is-pure`, `palette-ranks-by-kind-and-explains`, `notes-import-is-safe`, `city-has-a-text-digest`, `vault-states-its-scope`, `partial-rebuild-draw-calls`, `resident-lookup-is-a-map`, `no-leaked-depth-materials`, `count-for-is-memoised`, `palette-candidates-are-cached`, `import-depth-legend-row`, `one-ground-lift`). Per CLAUDE.md, that number must be **derived** by Z-211's test, never retyped.

Wave 1 tests that must be green: `tests/test_emit.py`, `tests/test_third_layer.py::MirrorTests`, `tests/test_deeper.py::ContractTests`, `tests/test_health.py`, `tests/test_people.py`, `tests/test_insights.py`, `tests/test_parsers.py`, `tests/test_walk.py`, `tests/test_cli.py` — and the in-page self-test must report `total` matching the derived count, `complete=true`, `ok=true`.
Verification: `python3 -m unittest discover -s tests -p 'test_*.py'` then `node tools/verify_city.mjs --city <dir> --out <shotdir> --port <port>`.

#### Waves 2–21 — 40 items, 42 ids, pairwise-disjoint files

| wave | items (ids) | files | tests that must be green | verification |
|---|---|---|---|---|
| 2 | Z-204, Z-206, Z-209, Z-211 (+Z-331) | `analyzer/clones.py`, `analyzer/parse/__init__.py`, `analyzer/parse/python_ast.py`, `analyzer/parse/brace.py`, `analyzer/walk.py`, `analyzer/metrics.py`, `analyzer/health.py`, `analyzer/architecture.py`, `viewer/js/tour.js`, `README.md`, `CLAUDE.md` | `test_trade_and_clones::test_finalize_clones_is_idempotent`, `test_deeper::test_no_field_is_written_and_never_read`, `test_health::test_one_import_graph_feeds_cycles_impact_and_ca_ce`, `test_golden::test_the_documented_self_test_total_is_the_tree_s_total`, `test_cli::DocsAccuracyTests` | `python3 -m unittest tests.test_trade_and_clones tests.test_deeper tests.test_health tests.test_golden tests.test_cli` |
| 3 | Z-212, Z-214 (+Z-319), Z-239 | `analyzer/gitmeta.py`, `zion.py`, `analyzer/parse/__init__.py` | `test_gitmeta::test_a_failing_ls_tree_is_not_reported_as_no_tracked_files`, `test_insights::test_build_without_o_writes_where_serve_reads`, `test_cli::BuildTests::test_a_build_without_dash_o_writes_outside_the_repository`, `test_parsers::ComponentParserTests` | `python3 -m unittest tests.test_gitmeta tests.test_insights tests.test_cli tests.test_parsers` |
| 4 | Z-240 | `analyzer/parse/__init__.py` | `test_parsers::StylesheetTests::test_block_comments_are_comments_and_id_selectors_are_not`, `…::test_top_level_rules_become_floors` | `python3 -m unittest tests.test_parsers` |
| 5 | Z-241 | `analyzer/parse/__init__.py`, `analyzer/parse/brace.py` | `test_parsers::ScriptFamilyTests::test_every_registered_script_language_yields_a_floor`, `…::test_sql_begins_and_creates_become_floors` | `python3 -m unittest tests.test_parsers` |
| 6 | Z-242 | `analyzer/parse/__init__.py`, `analyzer/parse/brace.py` | `test_parsers::TreeFormatTests::test_top_level_keys_become_floors_for_config_formats`, `…::test_unknown_dsls_get_a_named_language_and_a_floor` | `python3 -m unittest tests.test_parsers` |
| 7 | Z-243, Z-244 | `analyzer/parse/__init__.py`, `analyzer/parse/markup.py`, `analyzer/parse/brace.py`, `analyzer/metrics.py` | `test_parsers::BuildFileTests`, `test_parsers::MarkupTests::test_setext_headings_become_floors`, `…::test_fenced_code_blocks_are_scanned_by_the_brace_parser`, `…::test_a_readme_txt_is_a_town_hall_not_a_warehouse` | `python3 -m unittest tests.test_parsers` |
| 8 | Z-245, Z-246 | `analyzer/parse/__init__.py`, `analyzer/parse/filenames.py`, `analyzer/metrics.py`, `analyzer/parse/brace.py` | `test_parsers::DataParserTests::test_a_project_manifest_is_a_building_not_a_silo`, `…::test_a_lockfile_is_still_a_silo`, `test_parsers::BraceScannerTests::test_an_unterminated_block_comment_does_not_silently_delete_floors`, `…::test_a_nested_backtick_does_not_move_the_depth`, `…::test_an_escaped_brace_in_a_regex_after_a_paren_is_masked` | `python3 -m unittest tests.test_parsers` |
| 9 | Z-247, Z-248 | `analyzer/parse/brace.py`, `analyzer/parse/markup.py`, `analyzer/parse/__init__.py`, `analyzer/testmap.py` | `test_parsers::BraceScannerTests::test_one_capped_floor_does_not_demote_the_others`, `test_parsers::MarkupTests::test_inline_script_floors_keep_complexity_and_entrypoint`, `…::test_html_pages_carry_debt_and_fingerprints` | `python3 -m unittest tests.test_parsers tests.test_trade_and_clones` |
| 10 | Z-250, Z-251 | `analyzer/parse/__init__.py`, `analyzer/clones.py`, `analyzer/parse/tabular.py` | `test_trade_and_clones::FingerprintKeywordTests::test_a_block_fingerprints_the_same_in_two_languages`, `test_parsers::DataParserTests::test_large_json_row_count_is_not_quadratic_in_python` | `python3 -m unittest tests.test_trade_and_clones tests.test_parsers` |
| 11 | Z-252, Z-254, Z-255 | `analyzer/parse/tabular.py`, `analyzer/parse/python_ast.py`, `analyzer/gitmeta.py` | `test_parsers::DataParserTests::test_a_nested_table_counts_rows_not_keys`, `…::test_a_mid_file_csv_error_is_reported_not_truncated`, `…::test_the_two_row_counters_agree`, `test_parsers::PythonParserTests::test_a_match_statement_is_reported_not_silently_flattened`, `test_gitmeta::test_coupling_pairs_match_a_combinations_reference` | `python3 -m unittest tests.test_parsers tests.test_gitmeta` |
| 12 | Z-256, Z-258, Z-259, Z-260 | `analyzer/gitmeta.py`, `analyzer/health.py`, `analyzer/owners.py`, `analyzer/history.py` | `test_gitmeta::test_iso_memo_matches_a_fresh_parse_per_commit`, `test_health::PureFunctionTests::test_cycle_reach_equals_the_masked_union`, `test_people::OwnershipGiniTests::test_closed_form_matches_the_pairwise_sum_on_random_shares`, `test_insights::HistoryTests::test_delta_matches_a_baseline_dict_lookup_and_survives_a_short_row` | `python3 -m unittest tests.test_gitmeta tests.test_health tests.test_people tests.test_insights` |
| 13 | Z-261, Z-268 | `analyzer/report.py`, `viewer/js/city.js` | `test_insights::ReportTests::test_grouped_district_members_match_the_rescanned_list`, self-test `check('road-level-matches-a-linear-scan', …)` | `python3 -m unittest tests.test_insights` + `?selftest=1` |
| 14 | Z-274 | `viewer/js/facade.js`, `viewer/js/city.js` | `test_deeper::ContractTests::test_the_fnv_hash_is_declared_in_exactly_one_module` | `python3 -m unittest tests.test_deeper` |
| 15 | Z-276, Z-301, Z-318 | `viewer/js/city.js`, `viewer/js/inspector.js`, `viewer/js/detail.js`, `zion.py` | self-test `check('buildings-stand-on-the-plinth', …)`, `check('no-label-twice-in-one-panel', …)`; `test_cli::ServeTests::test_a_failed_build_stops_before_the_server_binds` | `python3 -m unittest tests.test_cli` + `?selftest=1` |
| 16 | Z-320, Z-322 | `zion.py`, `analyzer/report.py`, `analyzer/history.py` | `test_cli::ServeTests::test_serve_can_build_an_encrypted_city_and_compares_with_the_same_key`, `test_cli::ReportGateTests::test_grew_and_shrunk_counts_are_the_totals_not_the_capped_list`, `…::test_a_signal_the_baseline_never_recorded_is_skipped_not_reported_as_a_rise` | `python3 -m unittest tests.test_cli` |
| 17 | Z-323, Z-324 | `analyzer/report.py`, `analyzer/grades.py`, `analyzer/history.py`, `zion.py`, `analyzer/metrics.py` | `test_deeper::DeeperSignalTests::test_budgets_grade_and_delta_agree_on_which_files_count`, `test_cli::StatsTests::test_json_carries_every_repo_flag_and_the_text_output_names_the_ones_that_are_off` | `python3 -m unittest tests.test_deeper tests.test_cli` |
| 18 | Z-325 | `zion.py`, `bench/results.md` | `test_cli::BenchTests::test_bench_generate_writes_a_repository_and_bench_run_is_either_implemented_or_not_advertised`, `test_cli::ServeTests::test_serve_returns_a_url_and_serves_city_json` | `python3 -m unittest tests.test_cli` |
| 19 | Z-326 | `zion.py`, `analyzer/report.py` | `test_cli::ReportBaselineTests::test_a_baseline_file_produces_a_delta_and_a_foreign_file_exits_two`, `test_cli::EncryptFlagTests::test_an_empty_passphrase_env_exits_two_and_a_set_one_builds_a_locked_city` | `python3 -m unittest tests.test_cli` |
| 20 | Z-329, Z-330 | `analyzer/history.py`, `zion.py`, `.github/workflows/pages-vllm.yml`, `README.md` | `test_history::ExtractionTests::test_a_traversing_member_is_skipped_and_the_analyzed_repo_is_untouched`, `…::CensusRetentionTests::test_the_thirty_first_build_drops_the_oldest_entry`, `test_cli::WorkflowTests::test_every_workflow_pins_actions_by_sha_and_runs_the_suite` | `python3 -m unittest tests.test_history tests.test_cli` |
| 21 | Z-332 | `bench/results.md`, `bench/generate_repo.py`, `vendor/PROVENANCE.md`, `vendor/__init__.py`, `zion.py` | `test_cli::CommittedClaimsTests::test_vendor_hash_matches_provenance_and_bench_gate_matches_the_self_test` | `python3 -m unittest tests.test_cli` |

**Waves 3–13 are the parser track.** Any of them changes floor counts, so the golden fixture in `tests/test_golden.py` is re-derived in the same commit — that is the one cross-wave coupling in the parallel set, and it is why `tests/test_golden.py` is owned by T7 and not by the track that changed the parser.

**The honest shape of this programme.** 91 of the 133 ids queue behind three files. Waves 2–21 give 40 items genuine parallelism and are safe to run four or five at a time; the contract lane is the critical path, and the single biggest lever on throughput is not to rewrite anything but to make the `emit.py` lane cheap — a contract-owner-owned template for "add a legend row / a `FLAG2` bit / an index column", applied once and reused, is worth more than any of the 133 items.

---

## §4 Verification playbook

Three gates, in this order. A wave is not done until all three are green.

### 4.1 The Python suite — 902 tests, currently all green

```sh
python3 -m unittest discover -s tests -p 'test_*.py'
```

That is the whole suite: **902 tests across 28 modules, all green on the unmodified tree at the date in the header.**

Single module:

```sh
python3 -m unittest tests.test_emit
python3 -m unittest tests.test_parsers -v
```

Single test:

```sh
python3 -m unittest tests.test_parsers.DataParserTests.test_large_json_row_count_is_not_quadratic_in_python
python3 -m unittest tests.test_deeper.ContractTests.test_viewer_flag_bits_mirror_emit
```

`python3 -m unittest` exits non-zero on the first failure it reports, so it is the gate a wave must pass before the browser gates are attempted. Do not run it in parallel against a shared `out/` directory: several tests build cities into the same path.

### 4.2 The in-page self-test — 159/159, `complete=true`, `ok=true`

```sh
python3 zion.py build <repo> -o <dir>
python3 -m http.server --directory <dir> 8799
```

Then open `http://127.0.0.1:8799/?selftest=1` in Chrome and read the JSON out of `<pre id="selftest">`, which begins `ZION_SELFTEST `.

- Currently **159 results, `complete=true`, `ok=true`** on a plain build of this repository.
- **Read `total`.** `ok: true` alone is not a verdict on coverage: `ok` is `passed === results.length && complete`, so a harness that ran three checks and stopped is *red*, but a harness that ran three checks out of a suite that should have had thirty is *green*. `total` is the number to read, and per CLAUDE.md every bare `await` added to `runSelfTest` is a check deleted after it — every new promise goes through `bounded()` or it is not a check.
- **`--enable-unsafe-swiftshader` is required.** Without it Chrome reports `NO_WEBGL` on a headless machine, the self-test cannot open a canvas, and every check that draws anything fails for one reason that has nothing to do with the city.
- **An encrypted city needs `&rawkey=<base64url key>`.** `&pass=` will not settle: the passphrase flow uses WebCrypto's PBKDF2 and under `--virtual-time-budget` the clock never advances far enough for the key derivation to resolve, so the page hangs at the vault rather than opening.
- `tour-no-jumps` fails only under `--virtual-time-budget` (CLAUDE.md:43), and `tools/verify_city.mjs` does not use a virtual clock — it launches Chrome with `--no-sandbox --enable-unsafe-swiftshader --use-gl=angle --use-angle=swiftshader`, so it does not need that flag and does not need the check filtered.

### 4.3 The committed Playwright harness — 15 states, one screenshot each

```sh
export PATH="/Users/pvrun/.nvm/versions/node/v24.21.0/bin:$PATH"
node tools/verify_city.mjs --city <dir> --out <shotdir> --port <port>
```

Useful flags: `--only 03,07` (run two states), `--skip-selftest` (skip the `?selftest=1` pass), `--budget <ms>`.

What it does: serves the built city over loopback, drives **15 states** — `01-city-stands`, `02-legend-rows`, `03-legend-switch-drives-geometry`, `04-lens-switch`, `05-query-language`, `06-inspector-building`, `07-interior`, `08-plan-view`, `09-minimap`, `10-city-hall`, `11-tour`, `12-palette`, `13-history-slider`, `14-walk-mode`, `15-narrow-viewport` — writes one screenshot per state plus `00-selftest.png` and a `verify-report.json`, and prints a JSON summary on stdout.

What makes it a verdict rather than a smoke test: **each state carries its own `expect`**, evaluated on a value it read back from the live page — `booted && buildings > 0 && cityMeshes > 0` for the city standing, `rows > 30 && switches > 20 && counted > 20` for the legend, `candidates > 0 && togglesThatDidNotMoveGeometry === 0` for a legend switch driving geometry, `!overflowX` at 420 px for the narrow viewport. **A city that rendered nothing cannot pass.** It exits non-zero when any state assertion fails, when the self-test is not complete-and-ok, or when there is any console or page error; a console error inside a state's window fails that state even if its assertion passed.

Playwright resolves from the global `@playwright/mcp` install, so the `export PATH` above is needed first, and `ZION_PLAYWRIGHT` can point at another `playwright/index.js`. The harness never writes into `node_modules`.

**This harness is a development tool.** It needs node and a browser. The *product* needs neither: `zion.py build`, `zion.py serve` and the built city directory are pure Python plus a browser, and the in-page self-test at §4.2 is the only gate a contributor without node can run. Never make the Playwright harness a build or release dependency.

---

## §5 The emit contract as it stands

### The verified snapshot

| surface | value |
|---|---|
| `analyzer/emit.py::LEGEND_SPEC` | **53 rows** |
| `analyzer/emit.py::LEGEND_SPEC_NO_LAYER` | an **empty frozenset** — every legend id has a real layer or a `LEGEND_KEYS` row |
| `FLAG_*` | **31 bits, 0–30** |
| `FLAG2_*` | **3 bits, 0–2** (`FLAG2_ZOMBIE` 0, `FLAG2_REVERT_HEAVY` 1, `FLAG2_SOLE_FLOOR` 2) — because `1 << 31` is `-2147483648` in JavaScript |
| `INDEX_COLUMNS` | **34 entries**, of which the **first 21 are frozen** (`id district archetype language ext name flags loc age heat path owner cx fanin fanout delta impact fixes trend debt depth`) |
| top-level manifest keys | **35** in `city.json`: 35 returned by `build_manifest` (incl. `stringTable`). Z-313 states 34/35 against the same two lines; the tree measures 35 and 35, and reconciling that number is Z-313's own work |
| `viewer/js/main.js::LEGEND_KEYS` | 53 rows, of which **14 carry `kind: null`** and none is in `LEGEND_SPEC_NO_LAYER` |
| `viewer/js/facets.js::FLAG_BITS` / `FLAG_BITS2` | 31 names / 3 names |
| `history.SIGNALS` | 15 named signals |

### The artifact list

Always written: `city.json`, `d/<districtId>.json`, `f/<id>.json`, `index.json`, `ext.bin`, `strings.bin`, and — when there are cross-folder bridges or import edges — `bridges.json` and `imports.json`. Written with source only: `f/<id>.src`, which is absent entirely under `--no-source` — every record's `source` is then `""` — and is written but empty for a binary or zero-byte file. With `--track-history` (the default): `summary.json`, `census.json`. With `--single-file`: `city.html`, which inlines the viewer and all of the above.

### The rules a new item must follow

1. **Columns and bits are append-only.** Add to the end of `INDEX_COLUMNS`; never reorder or renumber. The first 21 entries are frozen and `tests/test_emit.py` pins them. `history.SIGNALS` is append-only for the same reason — a stored `summary.json` is re-read by name — and a signal a baseline never recorded is reported as *not evaluated*, never as *gained*.
2. **A new flag goes in the `FLAG2_*` block**, starting again at **bit 0**, with a matching entry in `viewer/js/facets.js::FLAG_BITS2`. **Never into bit 31**: JavaScript reads `1 << 31` as `-2147483648`, and a `&` against it sign-extends and every other bit in the column reads wrong. Python is authoritative — a bit the analyzer adds is legal in the browser before `facets.js` catches up, and a word with no bit matches nothing.
3. **A new legend id needs exactly one of two things**: an `analyzer/emit.py::LEGEND_SPEC` row *and* a `viewer/js/main.js::LEGEND_KEYS` row, **or** a `LEGEND_SPEC_NO_LAYER` declaration — never both, never neither. `tests/test_third_layer.py::MirrorTests` asserts the closure. A `LEGEND_KEYS` row with `kind: null` is a *third* thing and must not be confused with either: it is a row that exists and offers no switch (14 of them today).
4. **A new query word is registered in `viewer/js/facets.js`**, and its help text comes from `facets.js::HELP` — `#filter-help` is generated from `HELP` plus every key in `FLAG_BITS`, `FLAG_BITS2` and `FLAG_ALIASES` (`main.js::renderFilterHelp`), and the `filter-help-complete` self-test reads the rendered list back out of the DOM and fails on drift. The one exception is `grade:` and `under:`, which resolve against the manifest rather than an index column and are intercepted by `main.js::EXTRA_TERMS`; they must be added to `HELP` by hand.
5. **`history.SIGNALS` is append-only**, as in (1). Insert, never reorder.
6. **Names go through the string table.** A new name, label or caption is a string-table index, never a path or a literal, or it leaks under `--encrypt`. `out/ext.bin` is the one deliberate plaintext exception.
7. **Every bit and column that ships is tested in both directions.** A test that asserts only "the layer is present" passes on a city where the layer was dropped entirely.

---

## §6 Invariants

The list from `CLAUDE.md` — "Key invariants to preserve" — in its own order, one line each. Full wording lives in that file; this is the working copy, and a change to any line is a change to the contract.

1. Building height is always logical source lines (or logical rows for data files), never bytes on disk.
2. Degeneration rules in `metrics.py` must stay in sync with what `layout.py` and the viewer actually disable — a legend entry that is turned off must also stop rendering its geometry.
3. Level of detail is a function of the camera, not only of the resident working set: `refreshResident` must rebuild when the camera travels a fraction of `city.lodRadius`, or the near/far ranking stays frozen around the opening camera.
4. Vertex colours are only valid on the detailed tier; `farGeometry` is a plain box with no colour attribute, so enable `vertexColors` as `detailed && …`, and paint every near form.
5. Drawn size is not measured size: `LANDMARK_SCALE` enlarges a civic form's massing, so props on it are positioned from the scaled dimensions while collision, hover and the detail report keep the real footprint.
6. The City Guide (`#guide`) is the legend made switchable: `viewer/js/main.js::LEGEND_KEYS` maps each manifest legend id to its layer, colour and filter query. A new legend entry needs a row there and a `(id, label, unit, group, description)` entry in `emit.py::LEGEND_SPEC`; an entry with no separate layer is shown with an "always" badge, never as a dead switch.
7. A legend entry with no geometry layer of its own is declared in `emit.py::LEGEND_SPEC_NO_LAYER` and given an "always" badge; `tests/test_third_layer.py::MirrorTests` asserts exactly one of the two, on purpose. The set is currently empty. A `LEGEND_KEYS` row with `kind: null` is a different thing — a row that exists and offers no switch (14 today) — and the two must not be conflated.
8. A new query word is registered in `viewer/js/facets.js` and its help text comes from `facets.js::HELP`, because `#filter-help` is generated from it; `grade:` and `under:` are the deliberate exception.
9. `manifest.orientation`, `manifest.harbour` and `manifest.streetNames` are additive manifest keys and the analyzer owns their geometry; the viewer draws `manifest.harbour` and resolves `manifest.streetNames` and must never re-derive placement from bounds or the district list. `manifest.orientation` is ids and string-table indices only, never paths.
10. The viewer's self-test must fail loudly and completely: `reportSelfTest` sets `ok: passed === results.length && complete`, with `stoppedAt` naming the step a truncated run died on, and every promise goes through `bounded()`. `total` is the number to read; `ok` alone is not a verdict on coverage.
11. A prop cluster that nothing qualifies for is not built. A self-test must assert the implication in both directions, and the near tier is the honest qualifier for per-building props (lodRadius is a function of the camera); ground, plaza and quay furniture is qualified by the manifest alone. A layer the reader has switched off draws nothing and is not a missing layer.
12. The draw-calls gate protects a property, not a number: draw calls must not scale with building count. New storytelling layers legitimately raise the count; do not fix a rising count by lowering the ceiling until it is green.
13. `INDEX_COLUMNS` and `FLAG_*` are append-only, and there is now a second bitmask. A new flag goes in `emit.py`'s `FLAG2_*` block starting again at bit 0 with a matching `facets.js::FLAG_BITS2` entry — never into bit 31. The first 21 columns are frozen and `test_emit` pins them.
14. `is:codeviolation` is an accepted spelling of `is:codes`, resolved through `facets.js::FLAG_ALIASES` before the bit is looked up — not a second bit, and deliberately kept out of `FLAG_BITS`. If the two ever disagree, the Python name wins.
15. The analyzer's thresholds are constants with a reason. Do not tidy them: `health.REPO_DEFECT_MIN_COMMITS` / `REPO_DEFECT_MIN_FIXES` / `REPO_DEFECT_MIN_RATIO`, `clones.MAX_PAIRS`, `clones.MAX_SOURCE_BYTES`, `parse/brace.py::FLOOR_SPAN_CAP`, `grades.FILE_CAP`. The two ownership denominators in `owners.py` differ by design — `ownership_share` over `sum(authors.values())` unfiltered, `author_shares` over the entries with `v > 0` — they are the same number whenever every entry is positive, and `tests/test_people.py` pins the relationship. Do not "fix" one to match the other.
16. `history.SIGNALS` is append-only too, and a signal a baseline never recorded is never reported as newly gained.
17. `LEGEND_SPEC` is 53 rows, and the legend-to-layer description is `viewer/js/main.js::LEGEND_KEYS` — that table, not any prose, is the map.
18. The City Guide's `#guide-lens` and the Filter tab's `#lens-select` are one lens; `main.js::applyLens` keeps them, the key and the city in step. A fresh page opens on the reader's saved lens or language; `?selftest=1` always opens on `archetype`.
19. The city and the minimap colour through one function, `city.js::lensColour`. A new lens is added there, never copied into `minimap.js`.
20. Relationships are drawn for the selection only (`viewer/js/selection.js`). Never draw every import or co-change edge at once — that is the tangle the original skybridges were removed for.
21. Relationship partners (hidden coupling, clone twins, tested-by) are emitted as building ids, never paths, and debt-marker text goes through the string table. `out/ext.bin` is the one deliberate plaintext exception: it is written outside the encryption branch so `ext:` filters keep working in a locked city. Everything else encrypted is `strings.bin`, `f/*.json` and `f/*.src`; everything else not encrypted is `city.json`, `d/*.json`, `index.json`, `imports.json`, `bridges.json`, `summary.json` and `census.json`, which carry geometry, ids, counts and HMAC-keyed paths rather than names. Don't add a new plaintext name table and call it a consequence.
22. Nothing about the repository may reach `summary.json`, `imports.json` or `city.json` in plaintext under `--encrypt`: edges are building ids, summaries are HMAC-keyed, names go through the string table.
23. Streets are `[x, y, w, h, class]` and regions carry `level`; anything drawn on the ground must sit on `plinthTop(level)` from `viewer/js/city.js`, or it is buried in the plinth. Anything flat on a district plate needs real clearance — the selection overlay uses `GROUND_LIFT = 0.3 m` plus polygon offset.
24. Geometry must stay byte-identical between plain and encrypted builds; only labels and text change under `--encrypt`. Don't let `crypto.py` changes touch coordinates, sizes or ids.
25. `analyzer/` must never write into the analyzed repo; output goes to `-o DIR` or the cache dir computed in `zion.py::cache_dir_for`.
26. Nothing is committed as a generated demo city — don't add example `out/` city artifacts to the repository.

---

---

## §7 Index

Every item, in id order. This is the table the programme is run from: `size` is the item's own estimate, `risk` is the invariant named in its **Risk** field, and `supersedes` names the generation-one id it closes. Nine items are merged into a canonical id (seven defects, two of them filed three times) and are marked *merged into*; both ids stay in the table and both execute in §3.3. Three T1 items (Z-207, Z-208, Z-209) carry no **Size** line in the source fragment; assign one when they are picked up rather than guessing here.

| id | title | track | size | risk | supersedes |
|---|---|---|---|---|---|
| Z-200 | `manifest.caps` is written, tested, and read by nobody | T1 | M | none | — |
| Z-201 | Eight capped lists are not in `CAP_ORDER`, so they cut with no word at all | T1 | L | `manifest.caps` additive | Z-062 |
| Z-202 | The viewer's prop budget is fifteen budgets, and the road markings have an anonymous 60,000 — *merged into Z-271* | T1 | M | prop-cluster implication; draw-calls property | — |
| Z-203 | The inspector states a cap as a measurement: "20 definitions are complex enough to be worth a test" | T1 | S | none | — |
| Z-204 | `finalize_clones` is not idempotent: the second call reports no twins and leaves every twin link drawn | T1 | S | none | — |
| Z-205 | Two folder roll-ups are computed on every build and never reach the district record | T1 | M | append-only columns and bits | — |
| Z-206 | Four fields are written on every build and read by nothing | T1 | S | none | — |
| Z-207 | Debt has two fields, two sort keys, and a vendored exclusion applied to only one of them | T1 | — | `manifest.review.totals` and the `query-third-layer` totals move together | — |
| Z-208 | "Decision points in one definition" has four definitions | T1 | — | the design law | — |
| Z-209 | Four import graphs, four different filters, one word "imports" | T1 | — | `ca/ce` and `edgesIn/edgesOut` disagree by design | — |
| Z-210 | "Top 5%" is computed three ways against three different denominators | T1 | M | degeneration sync | — |
| Z-211 | The self-test total is stated four times in the tree in three incompatible ways, and the command meant to re-derive it does not | T1 | S | none | Z-158 |
| Z-212 | `gitmeta` never checks `ls-tree`'s exit status, so a revision that cannot be listed is reported as a repository with no tracked files | T1 | S | degeneration sync | — |
| Z-213 | A corrupt `summary.json` is indistinguishable from no summary, and the manifest then claims nothing was cut | T1 | S | append-only `SIGNALS` | — |
| Z-214 | `build` with no `-o` writes to `$CWD/out` while `serve` reads the cache dir, and `serve` ignores the build's exit code | T1 | S | `analyzer/` never writes into the analyzed repo | — |
| Z-215 | `--no-source` leaves every building pointing at an `f/<id>.src` that was never written | T1 | S | byte-identical geometry | Z-093 |
| Z-216 | Six of the thirty-eight "why this row is blind" keywords can never match any note the analyzer writes | T1 | M | degeneration sync | — |
| Z-217 | `facets.js` tests a path prefix against the basename column, and its derived `is:` words shadow the flag bits | T1 | M | append-only bits; `is:codeviolation` is a resolved alias | — |
| Z-218 | A list that was cut to length should say how much it lost | T2 | M | the design law | — |
| Z-219 | The trend gate should match the window the trend reads | T2 | S | thresholds have a reason | — |
| Z-220 | A decile over three files is not a decile | T2 | M | degeneration sync | — |
| Z-221 | The fix-word list the legend prints is not the one the analyzer uses | T2 | S | none | — |
| Z-222 | The clone ratio is measured over the whole of the smaller file, so 50% is out of reach at this repository's sizes | T2 | M | thresholds have a reason | — |
| Z-223 | The author-share list is capped at five and never says what share of the file is left over | T2 | S | append-only columns and bits | — |
| Z-224 | Forty crates on the quay, and a manifest that says `total` without saying the list is forty of it | T2 | S | the design law | — |
| Z-225 | One file in five is "the top 5% of the repository" | T2 | M | degeneration sync | — |
| Z-226 | "Many cooks" means more than five, measured in recency-weighted lines, over 90-day buckets | T2 | S | thresholds have a reason | — |
| Z-227 | Which files is this count actually over? | T2 | M | the two ownership denominators differ by design | — |
| Z-228 | The zone of pain is unreachable for a folder whose only neighbours are tests, CSS or vendored code | T2 | M | one lens | — |
| Z-229 | The red flag is reachable with no flag beneath it | T2 | S | `LEGEND_SPEC_NO_LAYER` closure | — |
| Z-230 | Import depth has a lens, a query word, an inspector line and a column, and no legend row | T2 | M | one lens | — |
| Z-231 | A floor counts as tested when any three-letter word in the test's text contains its name | T2 | M | stem matching is a documented heuristic | — |
| Z-232 | The folder concentration number the analyzer computes is read by nothing | T2 | S | append-only `SIGNALS` | — |
| Z-233 | Which floor is on fire? | T2 | L | `f/<id>.json` is inside the encryption scope | — |
| Z-234 | Which folders does nothing reach? | T2 | M | append-only columns and bits | — |
| Z-235 | Is this district tested at all? | T2 | M | degeneration sync | — |
| Z-236 | Old *and* central is a different finding from old, or from central | T2 | S | append-only columns and bits | — |
| Z-237 | Does the README still describe this tree? | T2 | L | `orientation` carries ids, never paths | — |
| Z-238 | What is making this repository big? | T2 | M | height = logical lines | — |
| Z-239 | A `.vue` or `.svelte` file is labelled, fingerprinted and floored at nothing | T3 | M | none | — |
| Z-240 | A stylesheet counts its id selectors as documentation and its comments as code | T3 | M | height = logical lines | — |
| Z-241 | Ten languages the registry calls code, and whose declaration keywords the brace scanner already lists, have no parser at all | T3 | L | none | — |
| Z-242 | Eleven tree-shaped formats get no floor plan, and four of them do not even have a language | T3 | L | height = logical lines | — |
| Z-243 | A `Dockerfile`, a `Makefile` or a `Rakefile` is a list of named steps, and it is drawn as one unbroken slab | T3 | M | none | — |
| Z-244 | Prose dialects get either a floor plan or the word "high", and `.rst` and `.mdx` get neither | T3 | M | height = logical lines | — |
| Z-245 | `package.json` and `tsconfig.json` are grain silos, not buildings | T3 | S | height = logical lines | Z-035 |
| Z-246 | One unmasked brace in a JavaScript file deletes every floor after it, and the city still says `medium` | T3 | M | none | — |
| Z-247 | One floor that runs past the span cap downgrades every other floor in the file | T3 | S | none | — |
| Z-248 | An HTML page's inline functions lose their complexity and its district loses its debt and its clone twins | T3 | M | none | — |
| Z-249 | A notebook cell has no line number, so the notebook's plan is measured from its own base64 | T3 | M | height = logical lines | Z-092 |
| Z-250 | Clone detection fingerprints every language with the same keyword table | T3 | S | the clone pair set changes | — |
| Z-251 | The JSON row counter walks the file one character at a time in Python | T3 | M | one pass, constant memory | — |
| Z-252 | A data file's row count is trusted, not measured, and two implementations of it disagree | T3 | M | height = logical lines | — |
| Z-253 | A floor is a name, a line and a kind, and three of those are decided by an accident of syntax | T3 | M | floor counts move parsers, golden and facade together | — |
| Z-254 | A 3.10 `match` statement costs the file its whole floor plan, and scores 0 where it is understood | T3 | M | 3.9, no third-party package | — |
| Z-255 | Count the co-change pairs without hashing a two-string tuple 19 900 times a commit | T4 | M | `bridges.json` bit-identical | — |
| Z-256 | Hoist `datetime` out of the per-commit ISO parse and memoise the date string | T4 | S | none | — |
| Z-257 | Make `imports_resolved` a set at the writer and the two readers | T4 | S | `imports.json` is byte-compared under `--encrypt` | Z-048 |
| Z-258 | Replace the per-cycle Θ(k²) big-integer OR with one union and one mask | T4 | M | blast radius is an exactness claim | — |
| Z-259 | Closed form for the ownership Gini instead of a k × k pair scan | T4 | S | integer-exact Gini | — |
| Z-260 | One signal-position table for the delta, and a validated baseline row | T4 | S | append-only `SIGNALS` | — |
| Z-261 | One grouping pass and one reusable sort in `report.py` | T4 | S | the twenty lists rank independently | — |
| Z-262 | Build the manifest once, and read the README once | T4 | M | the first `build_manifest` call is not redundant | — |
| Z-263 | Prune the artifacts a build stopped writing | T4 | S | stale artifacts | — |
| Z-264 | Say which stage spent the build's seconds | T4 | M | `manifest.stages` additive, excluded from the geometry comparison | — |
| Z-265 | Rebuild only the part of the city a switch actually changed | T4 | L | LOD is a function of the camera | — |
| Z-266 | Ask the resident set a question when it changes, not sixty times a second | T4 | M | the `lod-follows-camera` rate limiter | — |
| Z-267 | Dispose the depth material with the mesh it belongs to | T4 | S | LOD is a function of the camera | — |
| Z-268 | Index the region rects once instead of per street segment | T4 | M | none | — |
| Z-269 | Compile a query once behind `countFor` instead of walking `index.json` per call | T4 | S | `countFor` is read by the self-test | — |
| Z-270 | Cache the go-to candidate list and score it off the keystroke path | T4 | M | the `candidates()` memo goes stale | — |
| Z-271 | One budget per prop cluster, ranked by that cluster's own signal | T5 | M | draw-calls property | — |
| Z-272 | Say out loud when a layer was demoted to the far tier | T5 | M | prop-cluster implication, both directions | — |
| Z-273 | `LENS_BANDS` for every lens, and a key that stops hand-writing its gradient | T5 | M | `deeper-lenses-keyed` sums to the resident count | — |
| Z-274 | One stable hash, four call sites | T5 | S | none | — |
| Z-275 | One `GROUND_LIFT`, and one table of what sits on what | T5 | S | plinth-top | — |
| Z-276 | Buildings stand on their district's plinth, not through it | T5 | S | plinth-top | — |
| Z-277 | The road names, as plates standing on the road | T5 | M | plinth-top and `GROUND_LIFT` | — |
| Z-278 | The blast radius as a lane across the ground | T5 | L | relationships are drawn for the selection only | — |
| Z-279 | Fan-in and fan-out as service alleys on the plot | T5 | M | plinth-top | — |
| Z-280 | The floors that appeared since the baseline | T5 | M | degeneration | — |
| Z-281 | A per-floor attribute, so the window rows the facade already draws can say tested and branchy | T5 | L | per-instance vertex-attribute budget | Z-099 |
| Z-282 | The people layer has no ground form at all | T5 | L | `flags.authorship` | — |
| Z-283 | The list behind the boolean: which building code, and which marker word | T5 | M | one canonical debt form (Z-017) | — |
| Z-284 | A lens for size share, the percentile the analyzer already ranks by | T5 | S | `deeper-lenses-keyed` | — |
| Z-285 | Draw what this build cut short | T5 | M | plinth-top and `GROUND_LIFT` | — |
| Z-286 | A room the size of its building, and a statement of what it did not build | T5 | M | drawn size is not measured size | — |
| Z-287 | Every district's own A/I point, on its own plate | T5 | M | plinth-top and `GROUND_LIFT` | — |
| Z-288 | `districtForId` is read and never initialised | T5 | S | a behaviour change, nothing structural | — |
| Z-289 | A scale bar, a north mark and the live lens key, printed on the ground | T5 | M | plinth-top | — |
| Z-290 | LOD budgeted per district, against centroids the analyzer already had | T5 | L | LOD is a function of the camera | — |
| Z-291 | A third LOD tier, so a mid-field tower is neither painted mass nor a box | T5 | L | vertex colours are only valid on the detailed tier | — |
| Z-292 | `region.level` is a plinth contract, so risk needs its own number | T5 | M | plinth-top | — |
| Z-293 | Decide what `is:debt` and `is:zombie` mean before adding another word — *merged into Z-217* | T6 | S | guide Highlight and `countFor` read `LEGEND_KEYS[].query` | — |
| Z-294 | A `similar:` word for the building in hand | T6 | M | `filter-help-complete` fails on drift | — |
| Z-295 | A `sort:` word, so the query can answer in the reader's order | T6 | M | `state.filterMatches` is a `Set` | — |
| Z-296 | Fix the unreachable `.github/workflows/` special — *merged into Z-217* | T6 | XS | none | — |
| Z-297 | A totality test over `NUMERIC`, `HELP` and the columns they read | T6 | S | `test_viewer_flag_bits_mirror_emit` already parses `facets.js` | — |
| Z-298 | Let each Health card say how many of its files the filter kept | T6 | M | `refreshScopedCards` re-renders only two cards | — |
| Z-299 | Render `manifest.caps`, which the emitter writes and nobody reads — *merged into Z-200* | T6 | S | Z-062 owns the emitter half | — |
| Z-300 | Give the second bitmask a home on every surface | T6 | M | append-only `SIGNALS` | — |
| Z-301 | Say each number once in the inspector | T6 | M | the signs list is the legend answered for one building | — |
| Z-302 | Point the region's folder facts back at the districts under it | T6 | S | none | — |
| Z-303 | Wire up `districtForId`, or stop reading it — *merged into Z-288* | T6 | S | none | — |
| Z-304 | Cap the debt-marker list, and settle the note editor's container | T6 | S | the guard ordering in the note editor | — |
| Z-305 | Make the tour say something specific, and stop writing inside its getter | T6 | L | `tour-start` and `tour-no-jumps` read the route | — |
| Z-306 | One signal-name table, and two `innerHTML` interpolations that skip the escape | T6 | M | the `|| signal` fallback is why the drift was invisible | — |
| Z-307 | One colour and geometry table for the map, and fix its two coordinate conventions | T6 | M | one colour source | — |
| Z-308 | Stop `_size()` reallocating the canvas from inside a read | T6 | S | `this.background` and `this.dirty` are coupled to the size | — |
| Z-309 | Rank the palette by kind, and say what each result is | T6 | M | `palette-go-to` puts an exact name match at rank 0 | — |
| Z-310 | Folder-level notes, and a store a hostile key cannot poison | T6 | M | `notes-pin` resolves paths through `index.json` | — |
| Z-311 | Name the canvas, and give the city a text digest | T6 | L | the digest must not become a fourth denominator | — |
| Z-312 | Tell a locked reader which artefacts stay readable, and what a wrong passphrase means | T6 | M | naming what stays readable must stay true | — |
| Z-313 | Make `build_manifest` return the manifest `emit_city` writes | T7 | S | none | — |
| Z-314 | Stop mapping an unknown district to id 0, which deletes a district silently | T7 | S | none | — |
| Z-315 | Give `manifest.caps` a reader, and guard its closed id set — *merged into Z-200* | T7 | M | none | — |
| Z-316 | Replace the `flags.notes` substring contract with something that cannot match the wrong note — *merged into Z-216* | T7 | M | none | — |
| Z-317 | Disclose the `--max-buildings` selection rule, not just that it bit | T7 | S | none | Z-063 |
| Z-318 | Do not serve a city whose build failed | T7 | S | none | — |
| Z-319 | Make a default `build` write to the cache dir, like `serve` does — *merged into Z-214* | T7 | S | `analyzer/` never writes into the analyzed repo | — |
| Z-320 | Let `serve` build what `build` can build | T7 | M | `history.SIGNALS` keying | — |
| Z-321 | Make the `--fail-on` vocabulary one vocabulary | T7 | M | none | — |
| Z-322 | Stop the gate and the report prose from disagreeing with `history` | T7 | S | none | — |
| Z-323 | Settle which files each of the three filters counts | T7 | M | none | — |
| Z-324 | Test `zion.py stats`, and print more than four of the twenty-four flags | T7 | M | none | Z-024, Z-159 |
| Z-325 | Test `serve` and `bench`, and stop advertising `bench run` | T7 | M | none | Z-012, Z-159 |
| Z-326 | Test `report --baseline FILE` and the `--encrypt` passphrase branches | T7 | M | none | Z-159 |
| Z-327 | Test the self-test harness's own failure modes | T7 | M | the self-test must fail loudly and completely | — |
| Z-328 | Mirror the second bitmask, the alias table, `EXTRA_TERMS` and the two "always" sets | T7 | M | append-only columns and bits, two bitmasks | Z-151 |
| Z-329 | Test the two hand-written readers of previous state | T7 | M | none | — |
| Z-330 | Give CI the jobs it is missing | T7 | L | none | Z-149, Z-150 |
| Z-331 | Correct the published counts and line references that are now wrong — *merged into Z-211* | T7 | M | none | — |
| Z-332 | Make the committed measurements and the vendor pin reproducible or drop them | T7 | M | none | — |
