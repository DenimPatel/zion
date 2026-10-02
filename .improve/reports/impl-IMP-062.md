# IMP-062 — Bound the file-supplied `count` in `decodeStrings`

**Status:** implemented, uncommitted. Attempt 2 — a corrective pass on the two
findings the verifier raised against attempt 1 (`verify-IMP-062.md`: PASS with 2
required fixes). The guard itself was **not** redesigned; the two things changed
are a false premise in its comment and the calibration of its ceiling.

Nothing outside the two files below was touched. No commit, no push, no
`.improve/FEATURES.md` status edit, no `CLAUDE.md` edit (it says nothing about
the guard, so there was no stale rationale there to correct).

---

## 1. Files changed

| File | Lines | What |
|---|---|---|
| `viewer/js/loader.js` | **14-28** | `MAX_STRINGS` 2 000 000 → **50 000 000**, with a rationale built from measurements taken in §4 instead of the refuted "one string per building / 1.5 M per million files" claim |
| `viewer/js/loader.js` | **85-98** | the guard's comment: the record premise is now "a 4-byte prefix plus **zero or more** payload bytes", with the divisor stated as 4 and the reason (`/5` would refuse real cities), and the bound named as exact |
| `tests/test_architecture.py` | **1164-1172** | module constant `MILLION_FILES_AT_THIS_REPOS_DENSITY = 34_300_000`, with the measurements it comes from |
| `tests/test_architecture.py` | **1222-1231** | `_capacity_comment()` — the `//` block written immediately above `const capacity =` |
| `tests/test_architecture.py` | **1264-1272** | new `test_the_ceiling_admits_a_million_files_at_this_repositorys_density` |
| `tests/test_architecture.py` | **1273-1306** | `test_the_capacity_bound_is_the_payload_it_came_from` — the false premise replaced, and the comment above the bound now pinned |
| `tests/test_architecture.py` | **1119-1161** | `_NODE_PREAMBLE` reads the real table lazily, so a probe about the guard alone needs no build |
| `tests/test_architecture.py` | **1460-1526** | new `_payload_probe` helper + `test_the_ceiling_boundary_is_exactly_the_constant` |
| `tests/test_architecture.py` | **1527-1561** | new `test_an_empty_record_is_a_record_so_the_divisor_is_four` |

`git diff --stat` vs `9603d75`: `tests/test_architecture.py | 497 +++`,
`viewer/js/loader.js | 65 ++-` — 559 insertions, 3 deletions. The 3 deletions
are attempt 1's (the old `decodeStrings` signature + docstring line, and the one
`extTable` call). No file was reformatted. Attempt 2's own edits, for scale: two
comment blocks and one constant in `loader.js`; in the tests one measurement
constant, one comment-reading helper, the probe-construction helper, a lazy read
of the real table in the preamble, three new tests, and the false premise
replaced inside an existing test's failure message (which is what the next
maintainer reads when the derivation goes wrong).

`StringCountGuardTests` is now **12 tests** (was 9): 8 source-level that always
run, 4 node-backed. Verified by forcing `_node_binary()` to return `None`:
`Ran 12 … OK (skipped=4)`.

---

## 2. Fix 1 — the false premise, and the trap it set

### What was wrong

Attempt 1 wrote, at `loader.js:78-79` and again inside the failure message of
`test_the_capacity_bound_is_the_payload_it_came_from`, that a record is

> a 4-byte length prefix plus **at least one byte**

That is false. `analyzer/emit.py:344-356` (`StringTable.to_bytes`) writes
`out += len(raw).to_bytes(4, "little")` then `out += raw` for **every** interned
value, and `raw` is zero bytes for the empty string. The smallest record is
therefore **4 bytes**, not 5 — and the number `/4` was right *only because the
sentence was wrong*. A maintainer who reads the sentence concludes the divisor is
5 and "corrects" it, which then refuses every city that holds an empty record.

### What the code says now (`loader.js:85-98`)

> Four untrusted bytes decide how big an array to allocate and how many times to
> walk it, so they are checked against what the file can actually hold before
> either happens. **A record is a 4-byte little-endian length prefix plus zero or
> more payload bytes: an empty string is a legal record, and this repository's
> own strings.bin holds one (index 628 in the build IMP-062 was verified
> against; the index moves with the tree). The smallest record is therefore 4
> bytes, which caps the count at floor((bytes - 12) / 4) — the divisor is 4 and
> not 5, so the bound is exact rather than loose and this very table attains
> it.**

Re-measured on the city built from this tree (`.improve/artifacts/verify-imp062`):

```
strings.bin  magic=b'ZIONSTR1' count=4560 byteLength=226125 buildings=133
             layout_exact=True min_record_bytes=0 (index 631) bytes/record=49.59
             capacity=floor((226125-12)/4)=56528   strings/building=34.29
```

So the empty record is real, not hypothetical, and `floor((byteLength - 12) / 4)`
is **attained** by the repository's own table. I moved the hard index out of the
assertive position because it is not stable: the verifier measured index 628 on
a 132-building city, and the tree has since gained one file (its own verify
report is walked as source), so today it is 631. The comment says both, and the
*premise* — the thing the divisor rests on — is pinned by a test instead of by an
index.

### Why a comment assertion, and why also a behavioural one

`test_the_capacity_bound_is_the_payload_it_came_from` now checks three things
about the divisor:

1. the expression is still exactly `Math.floor((bytes.byteLength - 12) / 4)`;
2. the comment above it contains **"zero or more"**;
3. the comment above it does **not** contain **"at least one byte"**.

(2) and (3) are prose assertions, and that is normally a smell, so the load is
carried by a behavioural test as well:
`test_an_empty_record_is_a_record_so_the_divisor_is_four` builds a real table of
1 000 zero-length records (`header(1000, 12 + 4 * 1000)` — a zero-filled buffer
whose only records are 4-byte prefixes of length 0), feeds it to **this repo's
`decodeStrings` in node**, and requires it to decode to 1 000 empty strings.
Under a divisor of 5 that file is refused. The same test pins the capacity
boundary on both sides: exactly-at-capacity accepted, capacity + 1 refused by
name.

Both were mutation-tested (§5): reintroducing "at least one byte" fails the
comment test, and changing `/4` to `/5` fails four tests.

---

## 3. Fix 2 — the ceiling: raised to 50 000 000, and why not derived from the payload

### The choice

The brief offers (a) raise it with a stated derivation, or (b) keep it and
derive it from the payload it just measured — "but only if that does not weaken
the protection". **I took (a).** (b) is the same check twice: the payload-derived
bound already *is* `Math.floor((byteLength - 12) / 4)`, so a ceiling derived
from the same `byteLength` adds no clause and deletes the only absolute stop. A
400 MB hostile file that really holds 100 M empty records would then be waved
through, which is the case the ceiling exists for and the one attempt 1 measured
(803 MB of Chromium heap, 14-20 s before the guard). Deriving the ceiling from
the payload removes exactly the protection the item is about, so (b) fails its
own precondition and (a) is the honest resolution.

### The derivation (all of it measured in §4)

| Measurement | Value |
|---|---|
| this repo's density (city built from this tree) | 4 560 strings / 133 buildings = **34.29 strings per file** |
| this repo's mean record | **49.59 bytes** |
| marginal density, synthetic 150 → 1 200 files | (3 690 − 542) / 1 050 = **2.998 strings per added file** |
| anchor: largest repository worth refusing to draw | **1 000 000 tracked files** (a judgement, not a measurement) |
| that repository at this repo's density | 34.3 M strings |
| that repository at the synthetic density | 3.0 M strings |
| **chosen ceiling** | **50 000 000** = 1.46× the worst of those, 16.7× the other |

The old value's failure mode, at the same density: 2 000 000 / 34.29 = **58 325
files**. That is an ordinary large repository, and the brief's own note that the
test's documented limit (`assertLessEqual(ceiling, 100_000_000)`) was 50× looser
is exactly right — the constant was 50× tighter than the limit its own test
states, for a reason measurement does not support.

### What the raise costs, measured

| At the new ceiling | Measured |
|---|---|
| smallest payload it admits (4-byte records) | 12 + 4 × 50 000 000 = **200 000 012 bytes** |
| decode at exactly the ceiling, end to end, node | accepted, 50 000 000 strings, **10.0 s**, 663 MB RSS (`--max-old-space-size=4096`) |
| one string past it | refused in **0 ms**: `strings.bin declares 50000001 strings, but its 200000012 bytes hold at most 50000000 (ceiling 50000000). The file is truncated or corrupt.` |
| for comparison, pre-IMP-062 worst case | 100 M empty records in 400 MB decoded with 803 MB of Chromium heap in 14-20 s |

So the extreme case is worse than before this pass and **still better than the
unguarded viewer already was**: 200 MB / 10 s / ~460 MB of array against 400 MB /
14-20 s / 803 MB. The ceiling keeps doing the job it was added for — it refuses a
four-billion-slot `new Array` and a four-billion-step walk — while no longer
refusing a repository of tens of thousands of files.

### Stated as a checkable rule, in code and in the test

- `loader.js:14-27` states the derivation, the measurements it rests on, what the
  number costs, and why 2 M was wrong.
- `MILLION_FILES_AT_THIS_REPOS_DENSITY = 34_300_000` (`tests:1172`) carries the
  same measurements in a comment, and
  `test_the_ceiling_admits_a_million_files_at_this_repositorys_density` fails
  loudly if the constant drops under it. Mutation M3 (back to 2 000 000) fails
  only that test — which is the point of having it.
- `test_the_ceiling_boundary_is_exactly_the_constant` pins the boundary itself:
  `MAX_STRINGS` is admitted and `MAX_STRINGS + 1` is refused, both on a payload
  roomy enough (`capacity` = ceiling + 64) that only the ceiling can decide. It
  evaluates the **real** capacity expression and the **real** guard condition
  extracted from the source, not a copy, and it echoes `capacityOf({byteLength})`
  back so a capacity expression that ever wanted more than `byteLength` fails
  loudly instead of comparing against `undefined`. Decoding 50 M records is not a
  thing a unit test should do; the end-to-end refusal one string past the
  boundary is
  `test_a_hostile_count_is_named_and_fast_rather_than_allocated`, which builds
  the real 200 MB buffer and reads the ceiling out of the file.

---

## 4. Measurements behind both fixes

Every number above, and how it was taken.

**The real writer** (`analyzer/emit.py:344-356`, `STRING_MAGIC = 'ZIONSTR1'`):
8-byte magic + 4-byte little-endian count, then per string a 4-byte
little-endian length prefix and the UTF-8 bytes, **zero or more**. Walking both
payloads of a built city consumes exactly `byteLength` bytes and reproduces the
declared count, so the container is what the guard assumes.

**This repo's own table** (`build . -o .improve/artifacts/verify-imp062`):

```
strings.bin  count=4560  byteLength=226125  layout_exact=True
             min_record=0 bytes at index 631   max=818
             bytes/record=49.59   capacity=(226125-12)//4=56528
city.json    buildingCount=133   districts=21   stringTable={count 4560, bytes 226125}
density      4560/133 = 34.29 strings per building
```

**Marginal density** (four synthetic repos, 3 packages × N modules each, real
`zion.py build`, `.improve`-external temp dirs):

| files | buildings | strings | bytes | strings/file | bytes/record |
|---|---|---|---|---|---|
| 150 | 150 | 542 | 11 394 | 3.61 | 21.00 |
| 300 | 300 | 992 | 18 894 | 3.31 | 19.03 |
| 600 | 600 | 1 892 | 33 894 | 3.15 | 17.91 |
| 1 200 | 1 200 | 3 690 | 64 046 | 3.08 | 17.35 |

Marginal rate between the smallest and largest: (3 690 − 542) / (1 200 − 150) =
**2.998 strings per added file**, fixed term ≈ 92. This reproduces the verifier's
3.00 from its own file shapes, so the "3.00" in the code comment is measured
twice on two different synthetic shapes.

**Boundary re-confirmation**, node against this repo's real `loader.js`
(sha256 `6043fa2a…`, copied into the probe directory after the last edit):

| Input | Result |
|---|---|
| the built city, untouched (count 4 560) | accepted, 4 560 strings, 5 ms |
| 223 784 B holding 55 943 empty records, `count`=55 943 | **accepted**, 55 943 strings, 15 ms |
| the same 223 784 B file, `count`=55 944 | **refused in 0 ms**: `declares 55944 strings, but its 223784 bytes hold at most 55943 (ceiling 50000000). The file is truncated or corrupt.` |
| 200 000 012 B holding 50 000 000 empty records, `count`=50 000 000 (**== ceiling**) | **accepted**, 50 000 000 strings, 10.0 s, 663 MB RSS |
| the same 200 000 012 B file, `count`=50 000 001 | **refused in 0 ms**, naming the ceiling |

Byte length is held fixed in both boundary pairs, so the count alone decides —
otherwise a larger count simply makes a larger file and the capacity check agrees
with it (my first run made exactly that mistake and reported "capacity 55 944
accepted"; the corrected harness is the table above).

---

## 5. The new tests, and that each one is load-bearing

`tests/test_architecture.py::StringCountGuardTests`, 12 tests, 8 always-on and
4 node-backed (skip cleanly without node). Helpers: `support.TempRepoCase`,
`make_repo`, `build_city`, `read_bytes`, `read_string_table`, `read_text` — stdlib
only, no network, Python 3.9 syntax.

Attempt 1's 9 tests are unchanged except that the preamble now reads the real
table lazily (`realTable()`) — which let the two new guard-only probes run
without building a city, and cost the hostile-count test nothing.

New in this pass:

| Test | Pins |
|---|---|
| `test_the_ceiling_admits_a_million_files_at_this_repositorys_density` | the derivation's product: `ceiling >= 34 300 000`, i.e. one million files at this repo's measured 34.34 strings/file |
| `test_the_capacity_bound_is_the_payload_it_came_from` (extended) | the divisor is `/4` **and** the comment above it says "zero or more" and does not say "at least one byte" |
| `test_the_ceiling_boundary_is_exactly_the_constant` | `MAX_STRINGS` admitted, `MAX_STRINGS + 1` and `+ 2` refused, on a payload where only the ceiling decides |
| `test_an_empty_record_is_a_record_so_the_divisor_is_four` | a table of 1 000 zero-length records decodes to 1 000 empty strings in the real module; capacity + 1 refused by name |

**Mutation battery** (`viewer/js/loader.js` backed up, mutated, the class
re-run, restored and re-hashed after **every** mutation; final restore verified
byte-identical):

| Mutation | Tests failing | Caught |
|---|---|---|
| M1 `Math.floor((bytes.byteLength - 12) / 4)` → `/ 5` — the "correction" the false premise invited | 4 (`…capacity_bound_is_the_payload_it_came_from`, `…empty_record_is_a_record_so_the_divisor_is_four`, `…ceiling_boundary_is_exactly_the_constant`, `…guard_refuses_a_non_integer…`) | ✅ |
| M2 drop ` \|\| count > MAX_STRINGS` | 5 | ✅ |
| M3 `MAX_STRINGS` back to `2000000` | 1 (`…admits_a_million_files_at_this_repositorys_density`) | ✅ |
| M4 reinstate "plus at least one byte" in the guard's comment | 1 (`…capacity_bound_is_the_payload_it_came_from`) | ✅ |
| M5 `const capacity = 4` (no longer derived from the payload) | 5 | ✅ |
| M6 guard moved after `new Array(count)` | 5 | ✅ |

M4 is the one that matters most for this pass: the false premise is now a test
failure, not just a comment nobody reads.

---

## 6. Commands run, with results

| Command | Result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_architecture.py' -q` | **Ran 45 tests … OK** (33 before IMP-062 + 12) |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **Ran 503 tests … OK** (500 baseline + 3), 240 s — slower than attempt 1's 126 s only because the viewer harness was running concurrently in the same window |
| `python3 zion.py selftest --check` | **exit 0**; 157 distinct / 200 call sites / 153 plain city / 161 encrypted city; all 8 documentation gates `ok`; nothing derived moved |
| `python3 zion.py build . -o .improve/artifacts/verify-imp062` | **exit 0**; 133 buildings in 21 districts, 5.4 MB of source, 9.1 MB city, 5.8 s. `cmp viewer/js/loader.js .improve/artifacts/verify-imp062/js/loader.js` → **byte-identical** |
| `export PATH="/Users/pvrun/.nvm/versions/node/v24.21.0/bin:$PATH" && node tools/verify_city.mjs --city .improve/artifacts/verify-imp062 --out .improve/artifacts/shots-imp062` | **exit 0** — 15 states, `statesRed 0`, `screenshotsMissing 0`, `selfTest 153/153 complete=true ok=true`, `selfTestRed 0`, `consoleErrors 0`, `pageErrors 0` (run twice, before and after the last comment edits) |
| `PYTHONPATH=tests python3 -m unittest test_architecture.StringCountGuardTests -v` | Ran 12 … OK |
| the class with `_node_binary()` forced to `None` | Ran 12 … OK (skipped=4) |
| mutation battery (6 mutations, hash re-checked after each) | all caught; restore byte-identical |
| density sweep (4 synthetic repos, real builds) | 542 / 992 / 1 892 / 3 690 strings at 150 / 300 / 600 / 1 200 files |
| node boundary harness against the real `loader.js` | both boundaries confirmed on both sides (§4) |
| headless Chromium harness (4 loads, below) | `#loading.done` in all four, 0 console errors, 0 page errors |
| `git status --porcelain` | only `M tests/test_architecture.py`, `M viewer/js/loader.js` and the two untracked `.improve/reports/*.md`. No writes into `vendor/`, `out/`; the two build/`--out` paths named above and `.improve/artifacts/shots-imp062` are the artifact directories the brief itself asks for |

---

## 7. Browser evidence — the ceiling raised, so a large valid city must still load

The raise is the one change here that could plausibly break a real city, so it
got the most evidence. Method: serve a built city over loopback, drive headless
Chromium through the same Playwright install `tools/verify_city.mjs` uses
(`--no-sandbox --enable-unsafe-swiftshader --use-gl=angle --use-angle=swiftshader`,
viewport 1600×1000), wait for `#loading.done` / `#loading.error`, and record the
class, the `#loading-text` string, the viewer's own state, console errors and
page errors. All cities are served from **copies** outside the repo; the built
artifact in `.improve/artifacts/verify-imp062` was never modified.

| City | Table | Result |
|---|---|---|
| this repo, plain, untouched | 4 560 strings / 226 KB | `#loading.done`, "placing buildings", boot **5.4 s**, 133 buildings, 21 districts, 4 560 strings, **0 console / 0 page** |
| **valid large city** | **6 000 000 strings / 84.2 MB** | `#loading.done`, boot **9.7 s**, 133 buildings, 21 districts, all 6 000 000 strings decoded, first string still `vendor`, 50 city meshes, **0 console / 0 page** |
| synthetic repo, plain | 75 strings | `#loading.done`, 4 buildings, 2 districts, **0 / 0** |
| synthetic repo, `--single-file` | 75 strings, inlined base64 | `#loading.done`, 4 buildings, **0 / 0** — the inlined payload goes through `embeddedBuffer` → the same bytes → the same guard |
| synthetic repo, `--encrypt`, unlocked | 75 strings | locked boot `#loading.done`; `Unlocked — 75 labels restored. Geometry unchanged.` in 1.7 s; 4/4 buildings then carry real labels instead of procedural addresses; **0 / 0** |

How the large city was built, precisely: the city built from this tree was
copied, and 5 995 440 records of a 10-byte payload (`mod_000000`) were appended
to `strings.bin` with the count raised to 6 000 000 and the manifest's advisory
`stringTable` block updated to match. **The original 4 560 records are byte-for-
byte intact**, so every index the geometry asks for still resolves to the same
label — the city renders exactly as before, with a 6-million-record table.
Verified before loading: `count=6000000`, walk consumes exactly 84 162 285 bytes,
the one zero-length record is still at index 631, capacity 21 040 568.
`MAX_STRINGS = 2000000` refused this file by name; `50000000` loads it in 9.7 s.
That is the fix demonstrated end to end: a plausible large city, previously
refused, now loads.

---

## 8. Uncertain / honest notes

1. **This changes behaviour for one band of inputs, deliberately.** A file that
   declares between 2 000 001 and 50 000 000 strings *and* really holds them used
   to be refused and now loads. That band is exactly what the verifier said was
   refusing legitimate cities, so it is the fix — but it is a behaviour change,
   not a no-op, and the worst case inside it is now 200 MB / 10 s / ~460 MB
   (§3) instead of "refused at once".
2. **The anchor is a judgement, the densities are measurements.** "One million
   tracked files" is my judgement of the largest repository worth refusing to
   draw; 34.29 and 2.998 strings per file are measured. If the next person
   disagrees with the anchor, they change one number and one test — the test
   fails with the sentence that explains why.
3. **The zero-length record's index moves with the tree** (628 when verified,
   631 today). The code comment says so and names 628 explicitly rather than
   pretending a moving index is a constant; the pinned claim is the *premise*,
   which the behavioural test proves in the running module.
4. **The city built from this tree is 133 buildings, not the verifier's 132**, and
   will keep moving, because `.improve/reports/*.md` are walked as source. The
   34.29 strings/file figure moves with it (34.34 last pass). The 1.46× headroom
   in the derivation is nowhere near sensitive to that.
5. **The `Content-Length` ceiling in `getBuffer` (`loader.js:54-61`) is still the
   missing half of this item** and is not in the acceptance criteria. A hostile
   payload is still fully transferred before the count is read, and the raise
   widens that band from 8 MB to 200 MB of minimum payload. I did not touch it —
   it is a separate item, and it belongs to every payload path, not to
   `decodeStrings`.
6. **The 4 node-backed tests are environment-dependent** (node on `PATH`, then
   nvm/`homebrew`/`/usr/local`); without node they skip and the 8 source-level
   tests carry the item. The comment assertions and the million-files test are
   among the 8.
7. `CLAUDE.md` was **not** edited: it describes the string table's role but never
   states the ceiling or the record layout, so there was no stale rationale there.