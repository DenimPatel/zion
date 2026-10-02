# IMP-032 — Make `finalize_clones` idempotent

`finalize_clones` consumed its own input. Two runs over one analysis disagreed: the
second reported zero clone pairs and cleared `flags.clones` while every `clone_of`
link from the first stayed drawn. Fixed by making the pass write its marks instead of
accumulating them, and by moving the scratch-pad drop to the caller that owns the
analysis lifecycle.

## 1. Files changed

| file | lines | change |
|---|---|---|
| `analyzer/clones.py` | 222-238 (docstring + reset) | `finalize_clones` clears `record.clone_of` / `record.is_clone` for every record before it writes them, and the docstring states the write-not-accumulate contract |
| `analyzer/clones.py` | 296-310 | the tail that emptied `record.fingerprints` becomes `drop_fingerprints(analysis)`, a new public function next to the pass that owns it |
| `analyzer/metrics.py` | 781, 788-792 | `analyze` imports and calls `drop_fingerprints(analysis)` immediately after `finalize_clones(analysis)` |
| `tests/test_trade_and_clones.py` | 24, 306-332 (`_twin_repo`, `_refingerprint` helpers), 334-355 (`test_finalize_clones_is_idempotent`), 357-404 (`test_a_second_pass_leaves_no_link_the_pass_did_not_find`) | both new tests in `CloneCapTests` |
| `CLAUDE.md` | 131-137 | the `clones.py` bullet said `finalize_clones` "empties the fingerprints"; it now names `drop_fingerprints`, the caller, and the write-not-accumulate rule |
| `docs/FEATURES.md` | 314 | Z-204 `Status:` `todo` → `done` (see §8) |

Nothing else was touched: no `emit.py`, no `viewer/`, no `vendor/`, no index column, no
flag bit, no CLI flag, no output-format change.

## 2. The reproduction I confirmed

Two files holding the same renamed shape, run through the real pipeline
(`FileWalker` → `read_git_index` → `analyze`), then one more `finalize_clones`:

```
clones after analyze():      [('a/one.py', 'b/two.py', 1.0, 14)]
flags.clones:                True
clone_of:                    {'a/one.py': [('b/two.py', 1.0)], 'b/two.py': [('a/one.py', 1.0)]}
is_clone:                    {'a/one.py': True, 'b/two.py': True}
fingerprints after analyze:  {'a/one.py': [], 'b/two.py': []}

--- after a SECOND finalize_clones(analysis) ---
clones:                      []                       <- the pairs are gone
flags.clones:                False                    <- the city says "no twins"
clone_of:                    {'a/one.py': [('b/two.py', 1.0)], 'b/two.py': [('a/one.py', 1.0)]}
is_clone:                    {'a/one.py': True, 'b/two.py': True}   <- still drawn
clone_partners:              {}                       <- the disclosure is gone too
```

`analysis.clones == []` while `record.clone_of` still names the twin: the manifest says
"no twins", the geometry draws the arc, and `manifest.caps` (`emit._caps`, reading
`clone_pairs_truncated` at `emit.py:1096`) reports that nothing was cut. The same run
shows the second half of the defect directly: with the fingerprints still in place, a
second pass **appends** the same links again, so `clone_of` doubles
(`[('b/two.py', 1.0), ('b/two.py', 1.0)]`) — measured in §6.

## 3. Root cause

Two independent defects in one function, both about ownership of state:

1. **The pass destroyed its input.** `clones.py:279-281` (pre-fix) emptied
   `record.fingerprints` on the way out, and `_eligible` (`clones.py:183-186`) requires
   fingerprints. So the second run had an empty inverted index: `pairs == []`,
   `analysis.clones = []`, `flags.clones = False`. A derivation that consumes its own
   input cannot be re-run.
2. **The pass accumulated its output in place.** `record.clone_of.append(...)` and
   `record.is_clone = True` were never reset, so marks from an earlier pass survived a
   later one — and with the fingerprints intact, the same link was appended twice.

Note that this repository has no clone pairs at all (`architecture.py:217-219`: the best
pair here shares 4 fingerprints, ratio 0.042, under the bar of 12), so the bug is
invisible in zion's own city and only a duplicated fixture exposes it.

## 4. Why the fix is in `clones.py` **and** the caller

- **`clones.py` owns the marks, so it must write them.** `testmap.finalize_tests:227-243`
  already resets every field it owns before writing it; `architecture.finalize_architecture`
  does the same at `:496`, `:620-623`. The reset is that house idiom, and it is what
  acceptance criterion 2 needs: a `clone_of` for a pair absent from the current result is
  exactly the "no twins but twins drawn" city. Rebinding (`record.clone_of = []`) rather
  than `list.clear()` so a list another holder still points at is not mutated underneath
  it.
- **The caller owns the scratch pad's lifetime, not the pass.** `metrics.FileMetrics.fingerprints`
  is documented as "scratch for clones.py, emptied after" (`metrics.py:455`), and
  `tests/test_deeper.py:317-318` pins that an analysed repository carries none. Deleting
  the emptying entirely would break that documented contract and keep the heaviest
  non-emitted field alive for the whole build. Keeping it inside `finalize_clones` is
  what made the pass non-idempotent. `drop_fingerprints` puts it one level up, in the
  function that runs the whole ordered sequence and knows the clone pass is over —
  so the pass becomes a pure function of the records it was given, and `analyze`'s
  observable output is unchanged.
- **Not in `analyze` alone:** resetting there would leave the double-append in place for
  any library caller; fixing only the emptying would leave criterion 2 broken. Both halves
  are needed and both are tested independently (§6).

No public API, CLI flag or output key changed. `finalize_clones`' signature, return value
and `analysis` attributes are identical; `drop_fingerprints` is additive.

## 5. Commands run

| command | result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_trade_and_clones.py' -q` | **OK — 34 tests** (32 before + 2 new) |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **OK — 475 tests**, 124.9 s (baseline 473 + 2) |
| `python3 zion.py selftest --check` | **exit 0**, `plain city 153`, all 8 documentation anchors ok |
| `python3 zion.py build . -o .improve/artifacts/verify-imp032` | **exit 0** — 125 buildings, 21 districts, 8.7 MB, 5.0 s |
| `node tools/verify_city.mjs --city .improve/artifacts/verify-imp032 --out .improve/artifacts/shots-imp032` | **15 states, 0 red, self-test 153/153, 0 console errors, 0 page errors** (2 m 17 s) |
| `ZION_PASSPHRASE=… python3 zion.py build tests/fixtures/tiny-repo -o /tmp/city-enc032 --encrypt` | **exit 0**; `city.json` contains no plaintext path (`'tiny-repo' in json` → `False`), AES-GCM block intact — the plaintext-safety rule is unregressed |

## 6. How the new test is proved non-vacuous

Three measurements, not one.

**(a) It fails on the unfixed code, with the symptom in the message.** With
`git show HEAD:analyzer/clones.py` / `:analyzer/metrics.py` restored (tests kept):

```
FAIL: test_finalize_clones_is_idempotent
  AssertionError: Lists differ: [] != [('core/unit0.py', 'core/unit1.py', 1.0, 14), ... x6]
FAIL: test_a_second_pass_leaves_no_link_the_pass_did_not_find
  AssertionError: 0 != 1 : the cap stopped biting
```

**(b) It pins each half of the fix separately.** I built the half-fix — scratch-pad
moved, reset deleted — and both tests still fail, on the *other* defect:

```
FAIL: test_a_second_pass_leaves_no_link_the_pass_did_not_find
  AssertionError: ('core/unit0.py', 'core/unit2.py') not found in {('core/unit0.py', 'core/unit1.py')}
  : core/unit0.py kept its link to core/unit2.py, a pair the second pass did not find
FAIL: test_finalize_clones_is_idempotent
  AssertionError: {'core/unit0.py': ([…, ('core/unit1.py', 1.0), ('core/unit2.py', 1.0)…  != {…}}
```

i.e. the append-in-place is caught, not just the emptied input.

**(c) The fixture is asserted, not assumed.** `assertEqual(len(first), 6, "the fixture
stopped duplicating")`, `assertTrue(analysis.flags.clones)` and
`assertTrue(all(marks …), "no twin links drawn")` fail the test if the duplicated
fixture ever stops duplicating. `test_a_second_pass_leaves_no_link…` additionally
asserts its own premise — every link the first pass drew really is inside that pass's
pair set, so the second pass has something to contradict — and `assertEqual(len(second),
1, "the cap stopped biting")` proves the cap change took effect.

`_refingerprint` hands the records back the scratch pad through `parse.parse_text`, the
producer `metrics.analyze` reads it from (`metrics.py:728` ← `parse/__init__.py:306`), so
the test cannot drift from the real input if that call site changes.

## 7. Output diff: a repository without the bug

`git archive HEAD | tar -x -C .improve/artifacts/pre032` gives the pre-fix tree — but
`git archive` carries no `.git`, and zion measures a git repository: the first build of
that directory reported `buildings 0 in 0 districts`. So the snapshot was given a
synthetic history (one commit, fixed author and date, so both sides share it), built
twice — once as extracted, once with only `analyzer/clones.py` and `analyzer/metrics.py`
replaced by the fixed versions — and compared:

```
diff -rq city-pre032 city-post032   ->  census.json, city.json, d/*.json, f/*.json, summary.json, strings.bin
diff -rq …/f --exclude='*.json'     ->  f/51.src, f/60.src        (exactly the two edited files)
```

Every difference is accounted for:

| difference | why it is expected |
|---|---|
| `strings.bin` grew by 2 entries (`stringTable.count` 4308 → 4310) | the new `drop_fingerprints` name and its docstring line join the string table; both are strings the edited files introduce |
| every `f/N.json` and `d/N.json` | floor `name` / `doc` / `path` values are *string-table indices*; inserting two strings shifts every later index. Decoded against each city's own table, the text is identical |
| `f/51.src`, `f/60.src` (and only those) | the two source files this change edits — zion analyses its own analyzer, so the fix is necessarily part of the input |
| `f/51.json` (`analyzer/clones.py`): `loc` 172 → 174, `srcBytes` 14128 → 15601, 6 → 7 floors | the file grew by 2 logical lines and a new function |
| `f/60.json` (`analyzer/metrics.py`): `loc` 692 → 693 | +1 logical line |
| `stats.logicalLoc` 84803 → 84806, `stats.languages[1].loc/.bytes` +3 / +1832 | the same +3 logical lines |
| `districts[3]` / `regions[6]` `logicalLoc` +3, `weight` 7023 → 7026, `gradeWhy` 41.7 → 41.8, and the `rect` / `skyline` / `bounds` / `streets` / `cityHall.footprint` / `camera.eye|target|far` / `harbour.slots` numbers that follow from them | the `analyzer/` district gained 3 lines, so the treemap that weights districts by logical lines re-derives its rectangles, skyline averages and the camera framing derived from the city bounds. Geometry, not clone data |
| `stats.blobShare`, `stats.blobs[0].share`, `flags.notes[17]` ("heaviest file … 14,957,962 of …") | byte totals moved by the 1,832 bytes added to the two files; the note quotes them |
| `city.json` `meta.generated` and the `walk`/`git`/`layout` timings | build-time noise: two builds of *identical* code (`city-post032` vs `city-post032b`) differ in exactly `census.json`, `city.json`, `summary.json` and nothing else |

Decoded, path-keyed, field-by-field over all 125 buildings (`id`, `language`, `loc`,
`binary`, `srcBytes`, `ageImpact`, and every floor's `name`/`doc`/`kind`/`line`/
`endLine`/`loc`/`depth`/`complexity`/`isEntrypoint`/`debtMarkers`/`churn`/`srcOffset`/
`srcLength`): **the only two records that differ are `analyzer/clones.py` and
`analyzer/metrics.py`**, the same path set on both sides, no key added or removed. No
clone pair, `cloneOf` arc, flag or index column moved — which is the point: a real build
calls `finalize_clones` exactly once, and for that call the fix is a no-op.

## 8. `docs/FEATURES.md` Z-204 — the label was not wrong, it was `todo`

Checked against the file rather than against the brief:

- `docs/FEATURES.md:314` read `- **Status:** `todo``, not `done`. The premise in
  IMP-032 and in `REPO_PROFILE.md` §8 — that Z-204 is one of the seven *wrongly* labelled
  `done` items — is false for Z-204. Of the seven names in §8, Z-204, Z-206 and Z-232
  are `todo`; only Z-215, Z-224, Z-271 and Z-218 carry `done` (Z-215's is legitimate
  since IMP-031 landed).
- IMP-044 must therefore **not** revert Z-204. After this change the label `done` is
  true: Z-204's named acceptance, `test_finalize_clones_is_idempotent` in
  `CloneCapTests`, exists and fails without the fix. Line 314 now says so and records the
  shape of the change.
- `docs/FEATURES.md:231` still cites Z-204 in the clones row's "known gap" column. That
  cell's sentence describes Z-250's keyword-table defect (itself already landed), so the
  cell is stale for reasons that belong to IMP-044/IMP-103. Left untouched.

`README.md` needs no change: it describes fingerprints being computed once while parsing
and never states when they are dropped. `CLAUDE.md` did state it, and is corrected.

## 9. Sibling finalizers: same class of non-idempotence, NOT fixed here

Measured on a fixture that trips every note branch (`CODEOWNERS` with no rules, a
JavaScript source with no JavaScript test, a package with no manifest), snapshotting
`analysis.flags.notes` after `analyze` and re-running each finalizer once:

```
notes after analyze(): 18
  health.finalize_health          +8 notes   (total 26, 8 duplicated entries)
  owners.finalize_owners          +1
  testmap.finalize_tests          +1
  deps.finalize_deps              +1
  architecture.finalize_architecture +4
```

Every ordered finalizer appends to `flags.notes` with no reset, so a second pass
duplicates the notes it wrote — the same "accumulate instead of write" defect, on the
one list every finalizer shares. Exact sites:

- `analyzer/health.py:291, 337, 338, 356, 379, 416, 469, 479, 486, 542, 558, 691, 696`
- `analyzer/owners.py:406`
- `analyzer/testmap.py:262, 264, 269`
- `analyzer/deps.py:471`
- `analyzer/architecture.py:324` (the `_note` helper, `architecture.py:321-324`) and `:520`

Their per-record fields are fine — `testmap.py:227-243`, `architecture.py:496, 620-623,
1059` and the rebinding in `owners.py:373-399` / `deps.py:425` all reset what they write.
Only the shared `flags.notes` list grows. Worth a follow-up item ("make the ordered
finalizers idempotent in `flags.notes`"); it is out of IMP-032's scope and no note text,
note count or city output changes in a single-pass build, so nothing observable in a
normal build regressed today.

## 10. Uncertain / caveats

- Test name: `docs/FEATURES.md` Z-204 and its wave table (`:1780`) both name
  `test_finalize_clones_is_idempotent`; `.improve/FEATURES.md` names
  `test_finalize_clones_twice_reports_the_same_pairs` in the same class. I used the
  roadmap's name and class, so the doc I flipped to `done` cites a test that exists
  verbatim. One name, both requirements met — rename if the orchestrator prefers the
  other spelling.
- `verify-imp032` was rebuilt from the tree as it stood at that moment; this report file
  was written immediately afterwards, so a fresh build now has one more building
  (`.improve/reports/impl-IMP-032.md`). Nothing in the fix reads it.
- The `file_instability` difference my first sibling probe reported for
  `architecture.finalize_architecture` was an artefact of that probe, not a bug:
  `analyze` never calls `finalize_architecture` (it runs from `build_layout`,
  `layout.py:683-685`), so the probe's "second" run was actually the first. Excluded
  from §9.
- `_refingerprint` re-reads the fixture's sources from `record.abspath`; if a future
  change makes the walker hand out records whose `abspath` is not readable, this helper
  is where it would break (the two new tests only).