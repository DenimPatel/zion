# verify-IMP-006 — independent review

- **Item:** IMP-006 — "Add a test that fails if `FLAG2_*` and `FLAG_BITS2` drift apart" (contract C2)
- **Base:** `b5c5e36` · **Reviewer:** independent (did not write the change)
- **Verdict: PASS with 6 issues** — none of them blocking; flag data provably unchanged.

Commands run (all within budget), Python 3.9.6 `/usr/bin/python3`, git 2.50.1:

```
$ python3 -m unittest discover -s tests -p 'test_third_layer.py' -q
Ran 21 tests in 2.66s — OK
$ python3 -m unittest discover -s tests -p 'test_*.py' -q
Ran 561 tests in 153.06s — OK          (baseline 555 → 561, +6) ✔ claimed count confirmed
$ python3 zion.py selftest --check
exit 0, no `not ok` line                ✔
$ python3 zion.py build . -o .improve/artifacts/verify-imp006
154 buildings / 22 districts, 9.8 MB, 6.07 s   ✔
```

---

## 1. Criteria audit

Spec = `git show b5c5e36:.improve/FEATURES.md` §IMP-006, acceptance criteria 1–3.

| # | criterion | verdict | evidence |
|---|---|---|---|
| 1 | new `Flag2MirrorTests` reads every `FLAG2_*` bit from `analyzer/emit.py`, asserts a same-named key at the identical bit in `facets.js` `FLAG_BITS2`, and no index is used twice on either side | **MET** | `tests/test_third_layer.py:444-543` (class), helper `_flag2_from_emit` `:338`, `_flag2_from_facets` `:350`, `_assert_flag2_agree` `:366`; index-reuse loops at `:378-381` cover **both** sides |
| 2 | same helper run over an in-memory sample table with a renamed key, asserting it raises | **MET, exceeded** | `tests/test_third_layer.py:486-508` — a 3-entry table and **12** drift samples, including `"a name spelled differently in the viewer"`; plus an undrifted positive control at `:488` so an always-raising helper cannot pass |
| 3 | the `facets.js:48-56` comment claiming nothing asserts agreement is updated to name this test | **UNMET** | `viewer/js/facets.js:53-56` still reads "a bit it adds is legal here before this map has caught up, so nothing below asserts the two agree". No follow-up item filed — `git diff b5c5e36 -- .improve/` is empty |
| — | verification method `python3 -m unittest discover -s tests -p 'test_*.py'` | **MET** | 561 OK, reproduced independently |

**One deviation from the literal spec, in the implementer's favour.** Criterion 1 says "parses
every `FLAG2_* = 1 << N` constant out of `analyzer/emit.py`". The implementer used `vars(emit)`
(`:340`) — module introspection, not source text. This is *better* (it reads evaluated values, so
`FLAG2_X = 1 << (1+2)` is seen correctly), with one consequence noted in §4.

**Criterion 2's "one-entry" table would have been weaker than what was built.** With a single
entry, "no index used twice" and "ascending order" are vacuously true. The 3-entry table plus
distinct-index samples is the correct reading of the criterion's intent.

**Extras beyond the spec, all sound:** single-bit (`value & (value-1)`), index ≤ 30, ascending
order on both sides, an ≥3 floor (`:465-469`), and list-order equality (`:390`).

---

## 2. Is the rule the right one?

I read `analyzer/emit.py:2224-2240` (`FLAG2_*`) and `viewer/js/facets.js:14-65` (`FLAG_BITS`,
`FLAG_BITS2`, `FLAG_ALIASES`, `DERIVED`, `flagBit`). The tested invariants are the ones the code
actually leans on. Each clause is load-bearing, not decorative:

| clause | what depends on it | verified |
|---|---|---|
| same name as `suffix.lower()` minus `_` | `facets.js:496` does `flagBit(body.toLowerCase())` and `facets.js:345-346` looks the key up verbatim — the key must already be lowercase and underscore-free, or the word matches nothing | derivation is exactly right, not merely conservative |
| same index | the bit **is** the label; `flags2` is on the wire in `city.json` | ✔ |
| one bit per constant | `flags2` is OR-ed into one mask | ✔ |
| no index twice, either side | first index wins; the other word is unmatchable | ✔ |
| index ≤ 30 | `1 << 31` is `-2147483648` in JS and sign-extends through the `&` that reads the column (`emit.py:2225-2228`) | ✔ |
| ascending both sides | the append-only rule made checkable | ✔ |
| ≥ 3 floor | keeps the check from passing on an emptied or truncated table | ✔ |

### Answering the three drift hypotheses in the brief directly

- **"a bit assigned to two different names"** — **CAUGHT.** Viewer-side reuse
  (`zombie: 1 << 0` duplicated) and emitter-side reuse (`FLAG2_DUP = 1 << 0`) both fail with
  `the emitter/viewer uses one bit twice`.
- **"a name mapped to a bit the viewer also uses for something else"** — **MISSED.** See §3,
  cases 30–33. This is the one real gap.
- **"a suffix whose `lower()`-minus-underscore form collides"** — **CAUGHT.** Injecting
  `FLAG2_SOLEFLOOR = 1 << 2` beside the existing `FLAG2_SOLE_FLOOR` derives key `solefloor` for
  both, and the test fails with `the emitter names a flag twice`. (Message names the emitter even
  when the duplicate is on the viewer side — a wording nit, not a hole: the viewer-side duplicate
  is still caught, by the duplicate-index or the list-equality clause.)

### The drift the test would miss, constructed

`facets.js:343-347`:

```js
function flagBit(word) {
  const name = FLAG_ALIASES[word] !== undefined ? FLAG_ALIASES[word] : word;
  if (FLAG_BITS[name]  !== undefined) return { bit: FLAG_BITS[name],  column: 'flags'  };
  if (FLAG_BITS2[name] !== undefined) return { bit: FLAG_BITS2[name], column: 'flags2' };
```

`FLAG_BITS` is consulted **first**. So a new `FLAG2_*` whose viewer key collides with an existing
`FLAG_BITS` key is **silently unreachable** — and `facets.js:340-342` asserts the opposite in a
comment: *"a word added to one map can never shadow a bit in the other."* That claim is false for a
colliding **name** (it is only true for distinct names). The same shape of bug is what the `DERIVED`
docstring at `facets.js:82-89` recounts as having already happened once to this repository:
*"before it, `debt` and `zombie` sat here **and** in the two bit masks … the bit was unreachable."*
The new test compares `FLAG2_*` against `FLAG_BITS2` only, so it cannot see any of this.

No such collision exists **today** — `FLAG_BITS` (`facets.js:14-46`) has no `zombie`, no
`revertheavy`, no `solefloor`, and `FLAG_ALIASES`/`DERIVED` targets do not collide either. So the
shipped data is sound; the gap is prospective, on the exact append path this test exists to police.

---

## 3. Non-vacuity — independently verified

I did not take the report's word. I `rsync`'d the working tree (no `.git`, no `__pycache__`) to
`/var/folders/…/T/kilo/v006/base`, then made **29** scratch copies, applied **one** mutation per
copy, and ran
`python3 -m unittest discover -s tests -p 'test_third_layer.py' -k Flag2Mirror -q` in each.

**Control (no mutation): `Ran 6 tests … OK`.**

### Caught — 24 injections, every one red, each naming its own drift

| # | injection | failure message |
|---|---|---|
| 01 | `emit.py` gains `FLAG2_DEEP = 1 << 3` | `the two sides name different flags: emitter only ['deep'], viewer only []` |
| 02 | `facets.js` gains `deep: 1 << 3` | `emitter only [], viewer only ['deep']` |
| 03 | `facets.js` `solefloor:` → `sole_floor:` | `emitter only ['solefloor'], viewer only ['sole_floor']` |
| 04 | viewer swaps zombie/revertheavy bits | `the two sides give a flag different bits: {'zombie': (0, 1), 'revertheavy': (1, 0)}` |
| 05 | emitter swaps zombie/revertheavy bits | `… {'zombie': (1, 0), 'revertheavy': (0, 1)}` |
| 06 | emitter reuses bit 0 (`FLAG2_DUP`) | `the emitter uses one bit twice: [0, 0, 1, 2]` |
| 07 | viewer reuses bit 0 (`dupe: 1 << 0`) | `the viewer uses one bit twice` |
| 08 | **both sides** renumber `solefloor` 1<<2 → 1<<5 | `32 != 4 : FLAG2_SOLE_FLOOR` (the freeze) |
| 09 | **both sides** renumber to 1<<31 | `FLAG2_* hands out bit 31 for solefloor` |
| 10 | `FLAG2_ZOMBIE` → `FLAG2_DEAD` (both sides) | `FLAG2_ZOMBIE was renamed; flags2 is a wire format` |
| 11 | `FLAG2_ZOMBIE = (1 << 0) \| (1 << 4)` | `FLAG2_ZOMBIE is not a single bit: 17` |
| 12 | emitter `FLAG2_ZOMBIE = -8` | `FLAG2_ZOMBIE is not a single bit: -8` |
| 13 | all three `FLAG2_*` lines deleted | `a side is empty: 0 from the emitter, 3 from the viewer` |
| 14 | viewer entries reordered | `the viewer is not in ascending bit order, so a bit was renumbered` |
| 15 | emitter `FLAG2_*` reordered | `emitter only ['zombietmpx']` |
| 16 | **coordinated** zombie↔revertheavy swap + append at 3 | `the emitter is not in ascending bit order` |
| 17 | viewer key in camelCase `soleFloor` | `viewer only ['soleFloor']` |
| 18 | `FLAG2_SOLEFLOOR` collides with `FLAG2_SOLE_FLOOR` | `the emitter names a flag twice` |
| 19 | viewer gains a duplicate key | `the emitter names a flag twice` / name-set diff |

No injection produced a pass for the wrong reason, and no FAIL was an incidental error (each is an
`AssertionError` from the helper with the drift named). **The test is not vacuous.**

### Missed — 5 injections, all green on a genuinely broken tree

| # | injection (emitter **and** viewer, consistently) | why it is broken | result |
|---|---|---|---|
| 30 | `FLAG2_DEBT = 1 << 3` + `debt: 1 << 3` | `flagBit('debt')` hits `FLAG_BITS.debt` first (`facets.js:345`) → the new `flags2` bit 3 is **unreachable**; the viewer key is dead | **PASS** |
| 31 | `FLAG2_TODO = 1 << 3` + `todo: 1 << 3` | `FLAG_ALIASES.todo = 'debt'` is resolved at `facets.js:344`, before either table → unreachable | **PASS** |
| 32 | `FLAG2_DEEP = 1 << 3` + `deep: 1 << 3` | `is:deep` silently repoints from the derived `depth` column to `flags2` — a documented query changes meaning | **PASS** |
| 33 | `FLAG2_TEST = 1 << 3` + `test: 1 << 3` | same as 30 via `FLAG_BITS.test` (bit 0) | **PASS** |
| 18′ | `FLAG2_TODO_SENTINEL = 'oops'` in `emit.py` | `_flag2_from_emit` skips non-`int` values (`:341`), so a `FLAG2_`-prefixed name that is not an int is invisible. "Every `FLAG2_*` is one bit" has a hole. Low severity — the emitter could not OR a `str` anyway. | **PASS** |

Cases 30–33 are the same defect the `DERIVED` docstring says this repository already shipped once.
A one-line extension would close them: assert
`set(FLAG2 keys) & (set(FLAG_BITS keys) | set(FLAG_ALIASES) | set(DERIVED)) == set()`. Out of scope
for IMP-006's spec, but it belongs in the backlog as its own item.

---

## 4. The `vars()` order reliance

**Sound.** `vars(module)` returns `module.__dict__`, a real `dict`. Insertion order for dicts is
language-guaranteed from CPython 3.7, so this is module-evaluation order (= source definition order
for top-level assignments) on both 3.9.6 and the CI pin 3.12. It is not alphabetical, so the
ascending check is genuinely about bit order, not a coincidence. `vars()` also bypasses PEP-562
module `__getattr__`, so nothing can perturb it.

**And the test does not depend on anything weaker.** Order is used in exactly two places:
`_assert_flag2_agree`'s ascending check (`:383`) and the freeze's `_flag2_from_emit(emit)[:3]`
slice (`:525`). Both are legitimate uses of order — ascending *is* the append-only rule, and
"the first three `FLAG2_*` in file order are zombie/revertheavy/solefloor" is precisely the
append-only invariant a wire format needs.

Two caveats that do not break it, both worth knowing:

1. `vars()` reads the **evaluated** namespace, so a `FLAG2_*` under a false `if`, a
   `TYPE_CHECKING` guard, or a late `emit.FLAG2_X = …` elsewhere would be invisible — where the
   spec's literal "parses out of `emit.py`" would have seen it. The trade buys correctness on
   non-literal values; the loss is coverage of unreachable definitions. Both are hypotheticals.
2. The freeze couples to file order. If someone legitimately reordered the three shipped
   constants without renumbering, the freeze would fail. That is intended — reordering shipped
   `flags2` constants is itself a wire-format smell — but the failure message says "a flags2 bit
   was renumbered", which would be slightly off.

---

## 5. The byte-identity claim

The brief expects byte-identity; the implementer says it is unattainable. **I judge the reasoning
sound and reproduce every part of it**, with one correction of framing.

Method (REPO_PROFILE §5, worktree recipe): `git worktree add --detach … b5c5e36`, copy the
untracked report in, build the pre city, build the post city. 153 shared buildings (post has one
extra, `.kilo/agents/data.md`, from this session's tooling — not the implementer's).

**Determinism control first**, so attribution is airtight: building the *same* post tree twice
gives exactly **3** differing files — `census.json`, `city.json`, `summary.json` (build stamp and
stage timings). Nothing else. So every difference below is caused by the change.

**I had to redo the implementer's comparison method.** A naive `index.json` diff keyed on the raw
`path` column shows 24 buildings with changed `flags` and 6 with changed `flags2` — which looks
like exactly the FAIL the brief warns about. It is an artefact: `path`, `name`, `language`, `ext`,
`district` and `archetype` are **interned string indices**, and `strings.bin` grew 5104 → 5129
entries, so the indices renumber. Keying on raw indices compares unrelated buildings. REPO_PROFILE
§5 requires resolving them; once resolved:

```
strings: pre=5104 post=5129  (25 new: 20 are the new test file's floor names,
                               3 are .kilo/agents/data.md, 2 are recomputed prose notes)

pre 153 buildings, post 154, shared 153
flags/flags2 diffs across 153 shared buildings: 0
post buildings with non-zero flags2: 5  -> all == 4  (FLAG2_SOLE_FLOOR, bit 2)
language (resolved) diffs: 0
name (resolved) diffs: 0
```

### Flag data unchanged? **YES.** Not one bit moved, on any of the 153 shared buildings.

### Every difference is attributable to the new file and its index

Exactly seven numeric columns moved, all on correctly paired rows:

| column | #buildings | cause |
|---|---|---|
| `testfloors` | **153** | the suite grew 555 → 561, so the aggregate moved 689 → 695 (= +6) |
| `id` | 3 | the one extra building renumbers ids ≥ 151 |
| `fanin` / `instab` on `analyzer/emit.py` | 1 | `metrics.py:1451-1458` counts in-degree once per **raw import spec**; the new tests add three local `from analyzer import emit` → 48 → 51 |
| `loc` / `cx` / `doc` on `tests/test_third_layer.py` | 1 | 282 → 399 logical lines (+117; the diff is +191 physical), `cx` 5 → 12, `doc` 0.0957 → 0.1905 |

I verified the `metrics.py` citation is exact: `:1451` is `for spec in record.raw_imports:` and
`:1458` is `in_degree[target] = in_degree.get(target, 0) + 1`. The report's claim is right.

**Completeness gap in the report, not an error:** §5a's table does not list `testfloors`, which is
the single largest mover (all 153 rows). It belongs in the list.

### The emitter- and viewer-owned bytes did not move

```
js/         IDENTICAL
css/        IDENTICAL
vendor/     IDENTICAL
index.html  IDENTICAL (17,889 bytes)
detail.html IDENTICAL (848 bytes)
```

`viewer/js/facets.js` — the other side of contract C2 — is byte-for-byte the same file in both
cities. And `git diff --stat b5c5e36` is 3 files, all tests or prose, so no byte of the city *could*
have changed for a reason inside the emitter.

### One correction to the implementer's framing

Their claim is "no **test-only** change in this repository can make it byte-identical". True, but
understated: the cause is not that the change is test-only, it is that **the analyzer analyses the
repository it lives in**, so *any* edit to *any* tracked file moves the city — a one-character
comment tweak in `README.md` would do it too. Their own closing formulation is the correct one and
should be the version that lands: *no byte the emitter or the viewer decides may move.* That holds
here, and it is the property C2 is about. The brief's "byte-identical" expectation is what needs
restating, in REPO_PROFILE §5 — not the implementer's conclusion.

---

## 6. Findings reported without fixing

### 6a. `viewer/js/facets.js:53-56` now says something false — **should not be left, and the stated reason does not hold**

The comment reads: *"The emitter is authoritative: a bit it adds is legal here before this map has
caught up, so nothing below asserts the two agree."* After this change that first clause is false —
the emitter running ahead is now exactly what fails the test. Worse, it is false as a statement of
**policy**: it tells the next maintainer they may add an emitter flag and let the viewer catch up
later, which is the one move the new test forbids.

The implementer declined on the grounds that "the task is scoped test-only and a `viewer/` edit is
not test-only, however inert the edit's behaviour." **REPO_PROFILE imposes no such rule.** §6 lists
hard rules and "test-only" is not among them; §5 step 2 requires a viewer reload for
`analyzer/emit.py` or schema changes, which a comment is not. The implementer correctly identified
and then correctly *rejected* the `shutil.copyfile` argument as non-deciding. So the remaining
reason is a self-imposed constraint, and the deliverable is short one comment line with zero
behavioural risk. The report's own §7 conclusion — "belongs with a change that is *allowed* to
touch `viewer/`, or as its own one-line item" — is right, but **no such item was filed**
(`git diff b5c5e36 -- .improve/` is empty). As it stands the falsified comment is neither fixed nor
tracked. My call: fix it in a follow-up commit, and file the item so it cannot be lost.

### 6b. "31 flags" is really **3** — confirmed, backlog text needs correcting

```
$ grep -c '^FLAG2_[A-Z_]* = 1 <<' analyzer/emit.py   →  3
$ viewer/js/facets.js:58-62                          →  3 entries (zombie 0, revertheavy 1, solefloor 2)
```

Stale "31" appears at `REPO_PROFILE.md:216` (*"C2 (`FLAG2_*`, 31 bits)"*) and twice in
`recon-quality.md` (`:535` *"31 flags × 2 sides"*, `:554`). 31 is the **first** mask's bit count
(bits 0–30, 31 flags) carried into the second row. `recon-quality.md:535`'s line references are
also wrong: it cites `emit.py:84-116` and `facets.js:55-85` (real: `emit.py:2229-2240`,
`facets.js:58-62`), and it credits C1's check to `test_deeper.py:200-221` (real:
`test_deeper.py:88-104`). Reporting-not-fixing is the right call for a test-only item — but the
loop owner should correct `REPO_PROFILE.md:216` and `recon-quality.md:535,554` now, because that
figure is being used to size work.

### 6c. `analyzer/emit.py` mispoints to `ContractTests` — confirmed (line numbers off by one)

The comment at **`emit.py:2229-2230`** (the report says 2230-2231) reads *"needs a `FLAG_BITS2`
mirror beside its `FLAG_BITS` (test_deeper.ContractTests checks the first, and this block is what
the second has to agree with)."* Confirmed misleading: `tests/test_deeper.py:88-104`
(`test_viewer_flag_bits_mirror_emit`) filters on `name.startswith("FLAG_")`, and
`"FLAG2_ZOMBIE".startswith("FLAG_")` is `False` (`"FLAG2_"` ≠ `"FLAG_"`), so `FLAG2_*` is excluded
outright; and it compares **sets of bit indices**, not names. The pointer is wrong on its own terms
and is why the older sample-based mirror (`test_third_layer.py:396`) was allowed to be a sample.
Correcting it is a one-line comment edit in `analyzer/` — same "not test-only" argument as 6a, same
answer: file it as a follow-up.

### 6d. `ResourceWarning` leaks at `test_third_layer.py:400` and `:425` — pre-existing, correctly left

The report says `:307` and `:425`; **`:307` is stale** (it is now a comment line; the real one is
`:400`). Confirmed by my own run — the only `test_third_layer.py` warnings are `:400` (`facets.js`)
and `:425` (`main.js`). Both pre-date this item and are covered by REPO_PROFILE §8.1. Correct call
to leave. Worth crediting: the **new** tests read `facets.js` with `with open(...)` (`:456`), so
this change adds **zero** new warnings.

### 6e. `metrics.py:1451-1458` counts fan-in per raw import spec — real, reproduced

`analyzer/emit.py`'s `fanin` went 48 → 51 because the new tests contain three separate
`from analyzer import emit` statements. I reproduced this from the city data. Not a defect — the
column is honestly named `importInDegree` — but it does mean **test imports mutate production
metrics**, which is worth knowing before the next item adds a test that imports the analyzer. The
report flagged it unprompted; good catch.

---

## 7. Tests placement and conventions

`tests/test_third_layer.py` + `unittest.TestCase` ✔ · module already carries
`from __future__ import annotations` ✔ · `ROOT` from `tests/support.py` ✔ · **no new imports at
all** (`os` and `re` were already there) ✔ · no pytest-only feature; `subTest` for the drift table
✔ · helper functions module-level and private, matching the file's existing style ✔ · new class
appended, nothing existing modified ✔.

**Python 3.9 safety:** no `match`, no `tomllib`, no `X | Y` in a runtime-evaluated position. The
`"list[tuple[str, int]]"` annotations are quoted, so they are strings under
`from __future__ import annotations` and never evaluated. Suite green on 3.9.6 ✔.

**Nit:** those annotations are quoted where the rest of the suite writes them bare
(`tests/test_people.py:287` → `list[tuple[str, str]]`, `tests/test_emit.py:144` → `list[tuple]`).
Harmless; inconsistent.

### Is 6 tests proportionate?

They map to 6 distinct behaviours, and **none is worthless**:

1. `:461` `test_every_flag2_bit_is_the_bit_the_viewer_reads` — the core contract. Load-bearing.
2. `:471` `test_bit_31_is_reserved_in_the_flags2_pair` — see below.
3. `:486` `test_every_drift_the_two_sides_could_develop_is_caught` — the non-vacuity harness, with
   the undrifted positive control that makes the other 11 meaningful. Load-bearing.
4. `:510` `test_the_flags2_bits_already_shipped_keep_their_numbers` — catches the coordinated edit
   the mirror cannot. Load-bearing, and I confirmed it is the *only* thing that catches case 08.
5. `:531` `test_a_flag2_constant_that_is_not_one_bit_is_rejected` — a unit test of
   `_flag2_from_emit`'s parser, not covered by any drift sample.
6. `:536` `test_a_flag_bits2_entry_that_is_not_one_bit_is_rejected` — a unit test of
   `_flag2_from_facets`'s regex, likewise uncovered.

**Test 2 is ~2/3 redundant.** Its two `flags2` loops (`:476-479`) re-assert exactly what
`_assert_flag2_agree` already checked inside test 1 (`max(indices) > FLAG2_MAX_BIT`, `:382`).
Its third loop (first mask, `:483`) is genuinely additive. So the test is one loop, not two
independent guards — and the report's justification for it is **wrong**: it says the first-mask
half is "deliberately redundant with `tests/test_deeper.py::ContractTests`", but `ContractTests`
compares **sets** of bit indices, so a *coordinated* `1 << 31` on both sides passes it. The new
loop is not redundant; the report's reasoning for it is.

That third loop also has a gap worth one line of fix: it tests `value != 1 << 31`, so
`FLAG_X = (1 << 30) | (1 << 31)` would pass it. `value >> 31` would be the right test.

**Net:** 6 is defensible for a contract with a wire-format freeze, a reserved bit and two parsers.
I would merge test 2's first-mask loop into a small dedicated test and drop the duplicated
`flags2` loops, landing at 6 tests with no duplication — but as written, nothing here is dead
weight and nothing is unsound.

---

## 8. Suite counts

| location | value | correct |
|---|---|---|
| `README.md:1263` | 561 tests across 21 modules | ✔ |
| `README.md:1581` | 561 stdlib tests | ✔ |
| `CLAUDE.md:44` | 561 tests in 21 modules | ✔ |
| `docs/FEATURES.md:6` | 458 tests in 20 modules | pre-existing stale |
| `docs/FEATURES.md:252` | "Since fixed: 458 tests in 20 modules" | pre-existing stale |
| `docs/VISUALIZATION_ROADMAP.md:40` | 458 tests in 20 modules | pre-existing stale |

Verified at the base commit: `git show b5c5e36:docs/FEATURES.md | grep -c "458 tests"` → 2, and
`docs/VISUALIZATION_ROADMAP.md` → 1. All three were already stale against the 555 baseline, so
**this change introduces no new staleness**. The three it did touch are gated by
`tests/test_docs.py::DocumentedNumbersTests` (which derives the count from the syntax tree), so
555 → 561 was mandatory, not optional. `python3 zion.py selftest --check` exits 0.

---

## 9. Discipline

`git diff --stat b5c5e36`: 3 files. `git status`: those 3 modified + 2 untracked.

| file | verdict |
|---|---|
| `tests/test_third_layer.py` (+191, 0 deletions) | **required** — the item |
| `README.md` (+1 −1 ×2) | **required** — gated by `test_docs.py` |
| `CLAUDE.md` (+1 −1) | **required** — same |
| `.improve/reports/impl-IMP-006.md` (new) | **required** — the report |
| `.kilo/` (untracked) | **not the implementer's** — this review session's board state |

No creep. No `TODO`/`FIXME`/`XXX`/`print(`/`console.log`/`breakpoint` anywhere in the diff
(grepped). No writes into `vendor/`, `out/`, or `.improve/artifacts/` — I confirmed
`.improve/artifacts/` is in `.git/info/exclude`, so the builds did not self-amplify. No secrets.
No mass reformatting: the test-file diff is 191 pure insertions with zero deletions and zero
touched context lines.

**Confirmed: no file under `analyzer/` or `viewer/` was modified.** `git diff --stat b5c5e36` and
`git status --porcelain` agree, and `viewer/js/facets.js` is byte-identical in both cities (§5).

---

## 10. Hard rules

| rule | verdict |
|---|---|
| stdlib only | ✔ **zero new imports** — stricter than required |
| Python 3.9 keeps working | ✔ no `match`, no `tomllib`, no runtime `X \| Y`; suite green on 3.9.6 |
| `INDEX_COLUMNS` / `FLAG_*` / `SIGNALS` append-only, bit 31 reserved | ✔ nothing under `analyzer/` changed, so nothing renamed, reordered or revalued; the reservation is now machine-checked (and I could not find a way to violate it that the test misses) |
| height is logical source lines, never bytes-on-disk | ✔ untouched. The `loc` change in the city is a *consequence* of the test file growing in logical lines, not a rule change |
| tests via `unittest discover`, `unittest.TestCase` in `tests/test_*.py` | ✔ |
| no new public API / CLI flag / format breakage | ✔ none |

---

## 11. Issues

1. **Acceptance criterion 3 is unmet and no follow-up was filed.** `viewer/js/facets.js:53-56`
   still tells the next maintainer that a bit the emitter adds ahead of the viewer map is legal —
   now false, and false as policy. The implementer's stated reason (a `viewer/` edit is not
   test-only) is not a rule in REPO_PROFILE. One comment line, no behavioural risk. Fix here or
   file it; currently it is neither.
2. **A drift class the test cannot see, on the very path it polices.** Appending a `FLAG2_*` whose
   viewer key collides with a `FLAG_BITS` key, a `FLAG_ALIASES` key, or a `DERIVED` word makes the
   new bit unreachable — `facets.js:345` checks `FLAG_BITS` first — and all 6 tests pass. I proved
   it four ways (cases 30–33). `facets.js:340-342` asserts the opposite in a comment, and
   `facets.js:82-89` records this exact bug having already shipped once. A disjointness assertion
   against those three tables would close it; belongs in the backlog as its own item.
3. **`test_bit_31_is_reserved_in_the_flags2_pair` is ~2/3 redundant** and its justification is
   wrong. The two `flags2` loops duplicate `_assert_flag2_agree`'s `max(indices) > FLAG2_MAX_BIT`;
   and the report calls the first-mask loop "redundant with `test_deeper.ContractTests`", but
   `ContractTests` compares **sets** of indices, so a coordinated `1 << 31` on both sides passes
   it. The loop is worth keeping — the reasoning is not. It also misses
   `FLAG_X = (1 << 30) | (1 << 31)`; `value >> 31` is the right test.
4. **The "31 flags" figure is wrong in three places** (`REPO_PROFILE.md:216`,
   `recon-quality.md:535`, `:554`) — the real number is 3. `recon-quality.md:535`'s line
   references are wrong too. Pre-existing, correctly not fixed by a test-only item, but the loop
   owner should correct them because the figure is used to size work.
5. **`analyzer/emit.py:2229-2230` mispoints to `test_deeper.ContractTests`**, which excludes
   `FLAG2_*` and compares index *sets*. Confirmed. One-line comment fix, same deferral as issue 1.
6. **Report line-reference drift** (the report is otherwise accurate and unusually well evidenced):
   §6.3 says `emit.py:2230-2231`, actual `2229-2230`; §6.4 says `test_third_layer.py:307`, actual
   `:400`; §5a's attribution table omits `testfloors`, the largest mover (153 rows, 689→695). Also
   the byte-identity framing should be "the analyzer measures the repository it lives in, so *any*
   edit moves the city", not "no *test-only* change can" — same conclusion, correct generality.

**Not issues** (checked, clean): flag data unchanged on all 153 shared buildings; `js/`, `css/`,
`vendor/`, `index.html`, `detail.html` byte-identical; `analyzer/` and `viewer/` untouched; the
`vars()` ordering reliance is sound and depends on nothing weaker; suite 555 → 561 confirmed
independently with all green; `selftest --check` exit 0; no new stale counts; no debug leftovers;
no mass reformatting; no secrets; no writes into `vendor/`, `out/` or `.improve/artifacts/`.
