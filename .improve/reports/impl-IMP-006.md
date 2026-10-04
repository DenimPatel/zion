# impl-IMP-006 — a machine check that `FLAG2_*` and `FLAG_BITS2` agree

- **Item:** IMP-006 (`.improve/FEATURES.md` §IMP-006) — contract **C2**
- **Attempt:** 2 — corrective pass. The test from attempt 1 is **unchanged**; this pass fixes
  the two stale comments it left behind.
- **Status:** DONE. No flag value, name, or order was changed.
- **Base:** `b5c5e36` working tree; **no commit, no push**
- **Python:** 3.9.6 (`/usr/bin/python3`)
- **Review:** `.improve/reports/verify-IMP-006.md` — PASS, 6 non-blocking issues. Issues 1
  and 5 (the two comments) are closed here. Issues 2, 3, 4 and 6 are addressed in §6.

---

## 0. Summary of this attempt

| | |
|---|---|
| files edited | `viewer/js/facets.js` (6 comment lines), `analyzer/emit.py` (2 comment lines), `tests/test_third_layer.py` (1 docstring line, §5.3) |
| behaviour changed | **none** |
| acceptance criterion 3 | **met** — the comment now names the test that does the checking |
| real flag count | **3**, not 31 (§7) |

Both edits were made **comment-only and line-count-neutral**, so no line number anywhere in
the repository moved. That is deliberate: `facets.js:48-56` and `:58-62` are cited by
`.improve/FEATURES.md` §IMP-006, by `tests/test_third_layer.py:445` and by the verify report;
`analyzer/emit.py:2226-2239` is cited by §IMP-006's *Area / files* line. A comment rewrite
that added or removed a line would have made every one of those references stale — trading
one stale comment for six.

---

## 1. Fix 1 — `viewer/js/facets.js:48-57`, the comment that reality falsified

### What it claimed, and why it became false

```js
 * at bit 0. The emitter is authoritative: a bit it adds is legal here before
 * this map has caught up, so nothing below asserts the two agree -- a word
 * missing here simply matches nothing, as an unknown `is:` word always has.
 * If the two ever disagree, the Python name wins.
```

Two claims, both now false:

1. **"a bit it adds is legal here before this map has caught up"** — the exact move
   `Flag2MirrorTests` exists to forbid. `_assert_flag2_agree` fails on a name set
   difference (`tests/test_third_layer.py:371-375`), so an emitter that runs ahead is now a
   red suite, not a legal intermediate state. The comment was permitting the drift.
2. **"nothing below asserts the two agree"** — false as of attempt 1. The claim had been true
   when written and is the reason IMP-006 exists; `facets.js:340-342` makes the same promise
   from the other side.

The second half of clause 2 ("a word missing here simply matches nothing, as an unknown `is:`
word always has") is still true **at runtime** — `flagBit` (`facets.js:343-347`) returns
nothing and the word matches no column. It is true and useless as a *safety* argument, which
is how it was being read. Dropped, because a true statement in a false argument is still
misleading.

### What it says now

```js
 * at bit 0. The emitter is authoritative, and this map has to catch up in the
 * same change -- `tests/test_third_layer.py::Flag2MirrorTests` reads both whole
 * and fails if they name different flags, give one flag different bits, use an
 * index twice or reach bit 31. If the two ever disagree, the Python name wins.
```

Every clause in the replacement is a check that exists **today** and is load-bearing:

| clause in the comment | asserted at |
|---|---|
| name different flags | `tests/test_third_layer.py:371-375` (name-set diff), plus duplicate-name `:376-377` |
| give one flag different bits | `:378-380` |
| use an index twice | `:381-384` (both sides) |
| reach bit 31 | `:385-386` against `FLAG2_MAX_BIT`, and `test_bit_31_is_reserved_in_the_flags2_pair` `:471-484` |
| append-only / renumber | `:387-391` (ascending order on both sides) + the shipped-bit freeze `:510-529` |
| the Python name wins | `test_the_flags2_bits_already_shipped_keep_their_numbers` — a renumber is a wire-format break regardless of what the viewer says |

The surviving clause "If the two ever disagree, the Python name wins" was kept verbatim in
substance: the emitter defines the wire format, so when the two disagree the viewer's key is
what is wrong. It is now a statement about **who is wrong**, not permission for the emitter to
run ahead.

### Proof that no behaviour moved — the emitted city's `js/facets.js`

`analyzer/emit.py` `shutil.copyfile`s every `viewer/js/*.js` into the output, and separately
stores each source file verbatim as that building's `f/<id>.src`. Both had to be checked.

**Method, and one confound worth naming.** The analyzer analyses the repository it lives in,
so anything that changes between the two builds shows up in the diff. This report is a
building, and so is `.kilo/` (this session's untracked board state). A first pair of builds
spaced minutes apart showed 185 differing files — that was *not* the comment edit: the board
had written new `.kilo/agents/*.md` files between the builds, `strings.bin` grew, every interned
index renumbered, and `index.json` with it. So both builds of the pair below were run
**back-to-back in one shell invocation**, with the report text and the board state held
constant and the *only* difference between the two analysed trees being the two comment edits
(`git checkout --` on the two files, build, restore, build):

```
$ cp viewer/js/facets.js analyzer/emit.py $T/            # keep the fixed versions
$ git checkout -- viewer/js/facets.js analyzer/emit.py   # the tree is now pre-fix
$ python3 zion.py build . -o $T/pre3
$ cp $T/facets.js $T/emit.py . ; python3 zion.py build . -o $T/post3   # and now post-fix

$ diff $T/pre3/js/facets.js $T/post3/js/facets.js
53,56c53,56
<  * at bit 0. The emitter is authoritative: a bit it adds is legal here before
<  * this map has caught up, so nothing below asserts the two agree -- a word
<  * missing here simply matches nothing, as an unknown `is:` word always has.
<  * If the two ever disagree, the Python name wins.
---
>  * at bit 0. The emitter is authoritative, and this map has to catch up in the
>  * same change -- `tests/test_third_layer.py::Flag2MirrorTests` reads both whole
>  * and fails if they name different flags, give one flag different bits, use an
>  * index twice or reach bit 31. If the two ever disagree, the Python name wins.
```

**The only difference in the file is the hunk `53,56c53,56` — four lines, all inside the
comment block that starts at `:48` and closes at `:57`.** Every byte of `FLAG_BITS`
(`:14-46`), `FLAG_BITS2` (`:58-62`), `FLAG_ALIASES` (`:77`), `DERIVED` (`:92-96`) and
`flagBit` (`:343-347`) is identical, and `f/9.src` — the same file stored as that building's
verbatim source — carries the identical `53,56c53,56` hunk. `f/96.src` likewise carries
`2230,2231c2230,2231`, inside `emit.py`'s comment.

Whole-city diff of that pair, 155 buildings each — **11 files differ, and each is
attributable**:

| city file | what moved | why |
|---|---|---|
| `js/facets.js` | the 4 comment lines at `53-56` | the copied viewer file |
| `f/9.src` | the same 4 comment lines (`viewer/js/facets.js` stored verbatim) | the building's own source |
| `f/9.json` | `srcBytes` 40312 → **40350** (+38) and all 17 floor `srcOffset`s (+38 each; the file is 674 logical lines in 17 floors and the edit sits above every one) | the file's own byte count and its own offsets; `loc` stays **674**, `doc` unmoved |
| `f/96.json` | `srcBytes` 158318 → **158315** (−3) and the 15 of 65 floor `srcOffset`s below the edit (−3 each) | same, for `analyzer/emit.py`; `loc` stays **2106**, `doc` unmoved |
| `f/96.src` | the 2 comment lines at `2230-2231` | `analyzer/emit.py` stored verbatim |
| `d/0001.json`, `d/0004.json` | one `bytes` field each | the districts those two files are in |
| `strings.bin` | **3 bytes**, inside one interned prose note that quotes the repo's total (`15,847,094` → `15,847,129`, i.e. +38 −3) | its length is unchanged, so **no index renumbered** and no payload moved |
| `summary.json`, `census.json` | the build stamp only | `meta.generated` |
| `city.json` | build stamp, 3 stage timings, `stats.totalBytes`, two `folders[].bytes`, two per-file `bytes`, one `flags.notes` sentence | the repo measuring itself |

And the decisive one:

```
$ cmp -s $T/pre3/index.json $T/post3/index.json  →  BYTE-IDENTICAL
$ diff -rq $T/pre3/js $T/post3/js                →  only js/facets.js
$ diff -rq css ; cmp index.html ; cmp detail.html  →  css, vendor, index.html, detail.html IDENTICAL
```

**`index.json` is byte-for-byte identical**, so no `flags` and no `flags2` value moved on any
of the 155 buildings — a stronger statement than the resolved-column comparison in attempt 1's
§5b, and it needs no index resolution. The 5 buildings carrying a non-zero `flags2` (all
`4`, `FLAG2_SOLE_FLOOR`) are still all `4`.

No flag data moved, no viewer's other file moved, and every byte that moved is either the
comment itself or the repository's measurement of a file that grew or shrank by a comment.

## 2. Fix 2 — `analyzer/emit.py:2230-2231`, the pointer to the wrong test

### What it claimed

```python
# needs a `FLAG_BITS2` mirror beside its `FLAG_BITS` (test_deeper.ContractTests
# checks the first, and this block is what the second has to agree with).
```

### Why the pointer was wrong on its own terms

`tests/test_deeper.py:88-104` `ContractTests.test_viewer_flag_bits_mirror_emit`:

```python
viewer = {int(bit) for bit in re.findall(r"1 << (\d+)", block)}
python = {value.bit_length() - 1 for name, value in vars(emit).items()
          if name.startswith("FLAG_") and isinstance(value, int)}
```

- `"FLAG2_ZOMBIE".startswith("FLAG_")` is **`False`** (the fifth character is `2`, not `_`), so
  `FLAG2_*` is excluded outright — `ContractTests` has never seen the second mask.
- It compares **sets of bit indices**, not names, so a coordinated renumber of both files, or
  a flag swapped with its neighbour, passes it.

That is also why the older `MirrorTests.test_viewer_flag_bits_and_legend_rows_match_the_emitter`
(`tests/test_third_layer.py:396-404`) was allowed to stay a **three-name sample** — it looked
like the contract was already covered. It is not.

### What it says now

```python
# needs a `FLAG_BITS2` mirror beside its `FLAG_BITS`, name for name; this
# block is the authority: test_third_layer.Flag2MirrorTests checks the pair.
```

Same two lines, so `FLAG2_ZOMBIE` is still `:2232` and §IMP-006's `Area / files` citation of
`emit.py:2226-2239` stays correct. The false pointer is gone and the true one is named in the
file's own convention (`test_deeper.ContractTests` → `test_third_layer.Flag2MirrorTests`). The
`name for name` phrase is load-bearing: it is what distinguishes this check from
`ContractTests`, which compares indices only. The full explanation of *why* `ContractTests`
cannot cover this stays where it belongs — in the `Flag2MirrorTests` docstring at
`tests/test_third_layer.py:447-451`, which already says it.

### Does this move the emitted city beyond that line?

**Yes, in exactly two measurable ways, both the repository measuring itself, and both
quantified in §1:**

1. **`f/96.src`** — the city stores `analyzer/emit.py` verbatim, so those two comment lines
   appear there. The diff is confined to them (shown in §1).
2. **`f/96.json`'s `srcBytes` (158318 → 158315) and the 15 of 65 floor `srcOffset`s below
   the edit**, plus `d/0004.json`'s `bytes`, `city.json`'s `stats.totalBytes`, two `folders[]`
   entries, one `flags.notes` sentence and **3 bytes** of `strings.bin` (the changed digits in
   that same interned note) — all of them a consequence of the −3 character delta.

`loc` (logical source lines) **did not move**: comments are not logical lines, which is the
height invariant REPO_PROFILE §6 protects. No column of `index.json` moved at all.

## 3. Criterion 3 — now met

`.improve/FEATURES.md` §IMP-006 acceptance criterion 3: *"The comment at `facets.js:48-56`
claiming nothing asserts agreement is updated to name this test."* It now names
`tests/test_third_layer.py::Flag2MirrorTests` in the first sentence that used to make the false
claim. Attempt 1 declined this on the grounds that the task was scoped test-only and a
`viewer/` edit is not; `.improve/REPO_PROFILE.md` §6 imposes no such rule — none of its 15
bullets mentions a test-only scope, and none is breached by a comment (they cover stdlib-only,
3.9, `from __future__ import annotations`, `unittest`, no committed cities, the analyzer never
writing into the analysed repo, height ≠ bytes-on-disk, append-only flags with bit 31 reserved,
one form per legend entry, derived self-test counts, no npm/CDN/bundler, no mass reformatting,
no API breakage, no TODO/debug leftovers, and no writes to `vendor/`/`out/`/artifacts).

## 4. The rest of the item — unchanged from attempt 1

The rule the test asserts, and why each clause is load-bearing, are in attempt 1's §1–§4 and
are not restated here. What this attempt does **not** change:

- `tests/test_third_layer.py`'s three helpers (`_flag2_from_emit` `:338`, `_flag2_from_facets`
  `:350`, `_assert_flag2_agree` `:366`) and `Flag2MirrorTests`' **6** tests
  (`:461, :471, :486, :510, :531, :536`) — byte-for-byte as attempt 1 left them, except one
  docstring line (§5.3). No test was weakened, relaxed or removed.
- No `FLAG2_*` constant, no `FLAG_BITS2` key, no index, no name.
- No `INDEX_COLUMNS`, `SIGNALS` or `TOTAL_KEYS` entry.
- `README.md` / `CLAUDE.md` suite counts (555 → 561), already correct.

Attempt 1's non-vacuity evidence stands and was re-confirmed by the reviewer independently: 29
drift injections, 24 red with the drift named in each message, the control green, including the
`FLAG2_SOLEFLOOR` / `SOLE_FLOOR` key collision (`the emitter names a flag twice`).

## 5. What this attempt touched, and one collateral fix

### 5.1 `viewer/js/facets.js` — 6 lines replaced by 6 lines (`:51-56`)

### 5.2 `analyzer/emit.py` — 2 lines replaced by 2 lines (`:2230-2231`)

### 5.3 `tests/test_third_layer.py:445` — 1 docstring line, because the fix falsified it

The new test class opened with:

```python
"""The `flags2` contract (IMP-006): the check `facets.js:48-56` says is missing.
```

After Fix 1 that line is false in the same way the comment was: `facets.js:48-56` now says the
check **exists** and names this class. Left alone it would have re-created the exact defect
this pass exists to remove. One line, docstring only, no test logic touched:

```python
"""The `flags2` contract (IMP-006); `facets.js:48-56` points here for the check.
```

Disclosed rather than silent: it is an edit to a file in `tests/`, it is a docstring, and it
changes no assertion.

## 6. The reviewer's other four issues

| # | issue | status here |
|---|---|---|
| 2 | a `FLAG2_*` whose viewer key collides with a `FLAG_BITS`, `FLAG_ALIASES` or `DERIVED` key is unreachable (`flagBit` consults `FLAG_BITS` first) and all 6 tests pass | **open, not mine to fix.** Real, reproduced four ways by the reviewer, and it is a *new test* on both tables, not a fix to the ones shipped. Its own backlog item — a disjointness assertion `set(FLAG2 keys) & (set(FLAG_BITS) | set(FLAG_ALIASES) | set(DERIVED)) == set()`. Nothing here can see it: the same class is `facets.js:82-89`'s own post-mortem, and `facets.js:340-342` still asserts the opposite. |
| 3 | `test_bit_31_is_reserved_in_the_flags2_pair` is ~2/3 redundant and its justification is wrong; it misses `FLAG_X = (1<<30)\|(1<<31)` | **open, deliberately.** Two of its three loops duplicate `_assert_flag2_agree` `:385-386`. Deleting them would remove test assertions, and this pass is a corrective comment pass, not a test rewrite. The *reasoning* error is now recorded here rather than in the source: `ContractTests` compares index **sets**, so it cannot catch a coordinated `1 << 31` — the loop is additive, not redundant, and `value >> 31` rather than `value != 1 << 31` is the correct test. |
| 4 | "31 flags" is wrong in `REPO_PROFILE.md:216` and `recon-quality.md:535,:554` | **the real number is 3** (§7). Those three lines are another item's files and are not touched by this item; the loop owner should correct them. `recon-quality.md:535`'s line citations are also wrong (`emit.py:84-116` → `emit.py:2229-2242`; `facets.js:55-85` → `facets.js:58-62`). |
| 6 | report line-reference drift, and the byte-identity framing | this report: §2 uses the real `emit.py:2230-2231`, §7 the real flag locations, and "the analyzer analyses the repository it lives in" is used throughout instead of "no *test-only* change can". |

Also confirmed and left alone, both pre-existing and covered by REPO_PROFILE §8.1: the
`ResourceWarning`s from bare `open()` calls at `tests/test_third_layer.py:400` and `:405` (the
attempt-1 report said `:307` and `:425`; measured here as 400 and 405). The new tests read
`facets.js` with `with` (`:457`), so the change adds no new warning.

## 7. The true flag count: **3**

Measured on the final tree, not quoted:

```
FLAG2_* in analyzer/emit.py    3   FLAG2_ZOMBIE=1<<0 :2232  FLAG2_REVERT_HEAVY=1<<1 :2237  FLAG2_SOLE_FLOOR=1<<2 :2242
FLAG_BITS2 in facets.js       3   zombie 0 :59   revertheavy 1 :60   solefloor 2 :61
FLAG_*  in analyzer/emit.py   31   bits 0-30, :2193-2223 (FLAG_HIDDEN_COUPLING=1<<30 is :2223)
FLAG_BITS in facets.js       31   :14-46
```

**31 is the first mask's bit count carried into the second row.** C2 — the row that says
"`FLAG2_*`, 31 bits" — describes a 3-flag contract. Two consequences worth stating plainly:

- Effort estimates or risk rankings taken from "31 flags × 2 sides" overstate this contract by
  more than 10×.
- The append-only freeze (`test_the_flags2_bits_already_shipped_keep_their_numbers`) pins 3
  numbers, not 31, and the mirror reads 3 keys, not 31.

The number is unchanged by this pass: nothing was added, renamed, renumbered or removed, and
`index.json` is byte-identical to the pre-fix build.

## 8. Verification

```
$ python3 -m unittest discover -s tests -p 'test_third_layer.py' -q
Ran 21 tests in 2.66s — OK            (2 pre-existing ResourceWarnings, §6)

$ python3 -m unittest discover -s tests -p 'test_*.py'
Ran 561 tests in 203.67s — OK         (baseline 561, +0 this attempt; an earlier run on the
                                        same tree took 148.79s — the suite is not timed)

$ python3 zion.py selftest --check
exit 0 — no `not ok` line; 157 distinct / 200 call sites / 153 plain / 161 encrypted,
all 9 documentation figures ok

$ python3 zion.py build . -o .improve/artifacts/verify-imp006
155 buildings in 22 districts, 9.8 MB, 8.35s
```

Plus the cross-checks in §1: the emitted city's `js/facets.js` is a byte-for-byte copy of the
edited `viewer/js/facets.js` and differs from the pre-fix city's **only** at `53,56c53,56`,
inside the comment; `f/9.src` likewise; `index.json` is byte-identical between the isolated
pair; `css/`, `vendor/`, `index.html`, `detail.html`, the other 21 files in `js/` and all 7
files in `js/parts/` are byte-identical.

`README.md` and `CLAUDE.md` need no edit: `test_docs.py::DocumentedNumbersTests` derives the
suite size from the syntax tree, and the count did not move in this attempt.

## 9. Uncertain, and known gaps left open

- **The unreachable-key drift (reviewer issue 2) is the real hole and it is still open.** Six
  green tests on a tree where a `flags2` bit can never be read. It needs a new assertion, not a
  comment, so it belongs in its own item; this pass does not touch it.
- **`facets.js:340-342` still asserts something false** — *"a word added to one map can never
  shadow a bit in the other"* is true for distinct names and false for a colliding one, which
  is issue 2. I did not edit it: it is not one of the two comments in scope, and fixing it in
  words while the underlying test gap stays open would document a promise the repository still
  cannot keep. Flagged here so the next item does not rediscover it.
- **Why `vars(emit)` and not a source parse** (unchanged from attempt 1, re-confirmed by the
  reviewer as sound): module namespaces are insertion-ordered dicts, so it reads definition
  order, and it reads *evaluated* values. It would miss a `FLAG2_*` defined under a false `if`.
- **The city is not byte-identical and cannot be.** The analyzer analyses the repository it
  lives in, so any edit to any tracked file moves it — a one-character comment tweak in
  `README.md` would do it too. The property this item protects, and the one that holds here, is
  **no byte the emitter or the viewer decides may move**: no flag value, no `index.json` byte,
  no viewer file other than the comment. REPO_PROFILE §5's "byte-identical" expectation should
  be restated that way; that is not this item's file to edit.
- **Not checked:** whether every `FLAG2_*` is used on a live code path (`emit.py:2540-2544`
  sets all three today), and whether every `FLAG_BITS2` key has a legend row.