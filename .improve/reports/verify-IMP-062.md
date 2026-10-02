# Verify IMP-062 attempt 2 — the two corrective fixes

**VERDICT: PASS.** Both required fixes from attempt 1's review are real, measured
and load-bearing. Nothing re-litigated below that that review already settled.

Independent confirmation. Diff base `9603d75`. `viewer/js/loader.js` and
`tests/test_architecture.py` uncommitted; `loader.js` was backed up before every
mutation and restored and re-hashed after each — final sha256
`6043fa2a5246e4737689a1058bc909a8f957588e7bd23a868cddeb884c8e4a69`, identical to
the pre-mutation baseline and to the hash the implementer published. Node
v24.21.0 (nvm), Python 3.9.6, macOS 15.6, 16 GB.

| # | Criterion | Result |
|---|---|---|
| 1 | Fix 1 — the false premise is gone and the corrected rationale is true | **MET** |
| 2 | The two new pins fail if the false wording returns | **MET** — mutation-caught |
| 3 | The empty-record test runs the real module, not a reimplementation | **MET** — proved by breaking the real file |
| 4 | Fix 2 — the ceiling's derivation is arithmetically correct | **MET** |
| 5 | 50 M admits a plausible real repository | **MET** — measured, not argued |
| 6 | The stated worst case 200 MB / 10 s, measured | **MET** — 6.9 s, conservative |
| 7 | Genuinely better than the unguarded 400 MB / 803 MB | **MET** — measured both sides |
| 8 | No false positive on a valid city (6 payloads, 3 build modes) | **MET** |
| 9 | No false negative on a malformed count, after a 25x raise | **MET** — 16 forced values |
| 10 | Mutation-check the 12 tests | **MET** — 9/9 caught |
| 11 | Suite, harness, `selftest`, build, viewer | **MET** — 503 OK / 153-153 / 0 red |
| 12 | Discipline, and the `CLAUDE.md` claim | **MET** — the claim is true |
| 13 | Hard rules | **MET** |

---

## 1. Fix 1 — the false premise, and whether the corrected rationale is true

### The premise, in the writer

`analyzer/emit.py:344-356` (`StringTable.to_bytes`), read directly:

```python
out += STRING_MAGIC
out += len(self._strings).to_bytes(4, "little")
for value in self._strings:
    raw = value.encode("utf-8")
    out += len(raw).to_bytes(4, "little")   # 4-byte LE prefix
    out += raw                              # payload: ZERO or more bytes
```

`StringTable.add` (`emit.py:315-324`) maps `None` to `""`, so the empty string is
a legal interned value and a 4-byte record is legal. **The corrected rationale is
true.** `/4` is the exact, attained bound; the old sentence was the only thing
wrong, exactly as the first review said.

### Measured on a fresh build of this tree

```
strings.bin  magic=b'ZIONSTR1' count=4567 byteLength=226649
             records_walked=4567 layout_exact=True
             min_record=0  max=818  the one zero-length record at index 631
             capacity=floor((226649-12)/4)=56659   count<=capacity=True
             bytes/record=49.63   density=4567/133=34.34 strings per building
ext.bin      magic=b'ZIONSTR1' count=15  byteLength=135  layout_exact=True  min_record=3
             capacity=floor((135-12)/4)=30
```

The walk consumed **exactly** `byteLength` bytes for both payloads, so the header
is 12 and every record is a 4-byte prefix plus a possibly-empty payload. The
empty record is real, not hypothetical. The comment's hard index (628, "the build
IMP-062 was verified against; the index moves with the tree") is 631 today — the
caveat the implementer wrote is doing its job, and the *premise*, which is what the
divisor rests on, is what the test pins.

### Nothing anywhere still carries the false version

Searched the whole tree (excluding `.git`, `vendor/`, the build artifact and the
two reports, which legitimately quote the old sentence to correct it):

| Pattern | Hits outside the two reports | Where |
|---|---|---|
| `at least one byte` | 3 | `tests/test_architecture.py:1289, 1301, 1303` |
| `at least 1 byte` / `plus one byte` / `at least one payload` | 0 | — |
| `plus at least` | 2 | `tests:1289, 1303` |
| `divisor 5` | 2 | `tests:1304, 1533` |
| `byteLength - 12) / 5` | **0** | — |
| `floor((bytes - 12) / 5)` / `minimum record is 5` | **0** | — |

Every surviving occurrence is a *negative* assertion or an explanation that the
old sentence is false, and I read all five in context:

- `tests:1301` — the needle of `assertNotIn("at least one byte", comment)`.
- `tests:1303-1304` — that assertion's failure message: *"'a 4-byte length prefix
  plus at least one byte' is false -- it implies the divisor 5, which refuses a
  real city that holds empty records"*. Correct, and the right thing for the next
  maintainer to read.
- `tests:1289-1290` — a comment explaining the trap.
- `tests:1533` — a docstring's counterfactual: *"Were the divisor 5 this file
  would be refused, which is why the premise is worth a test of its own."*

**No comment, docstring or test message asserts the false premise, and no
expression anywhere implies a divisor of 5.** The corrected statement is in
`loader.js:87-93` and `tests:1278-1281, 1530-1534`.

### The two new pins fail if the false wording returns

| Mutation | Caught by |
|---|---|
| reinstate "plus at least one payload byte" in the guard's comment | `test_the_capacity_bound_is_the_payload_it_came_from` (1 failure) |
| `Math.floor((bytes.byteLength - 12) / 4)` → `/ 5` | 4 failures, including `test_an_empty_record_is_a_record_so_the_divisor_is_four` |

The prose assertion is backed by a behavioural one, exactly as the implementer
says it is, and the behavioural one is the load-bearing half.

### The empty-record test exercises the real code path

Read: `_probe` (`tests:1383-1390`) copies **`viewer/js/loader.js`** and
`vault.js` into a temp dir and `_NODE_PREAMBLE` does
`await import(pathToFileURL(`${work}/loader.js`))`. The class never re-implements
the decoder. I proved it rather than trusting it: I patched the *real* file's
decode loop to `strings[i] = "X" + decoder.decode(...)` and re-ran the class.

```
test_an_empty_record_is_a_record_so_the_divisor_is_four ... FAIL
  AssertionError: Lists differ: ['X', 'X', 'X'] != ['', '', '']
  AssertionError: Lists differ: ['Xbeta', 'Xtests', 'Xdata'] != ['beta', 'tests', 'data']
FAILED (failures=2)
```

The test executes the repository's own module. Independently, I fed the real
module the same table by hand: `header(1000, 4012)` → **accepted, 1 000 strings,
head `["",""]`**; `header(1001, 4012)` → refused,
`declares 1001 strings, but its 4012 bytes hold at most 1000`. The premise holds
in the running code.

## 2. Fix 2 — the ceiling

### The arithmetic, checked myself

`loader.js:14-28` states the derivation. Recomputed from the comment's own inputs:

| Claim | My computation | Verdict |
|---|---|---|
| 1 M files × 34.3 strings/file = 34.3 M | 34 300 000 | ✅ |
| 50 M is **1.46×** that | 50 000 000 / 34 290 000 = **1.4582** → 1.46 at 2 d.p. | ✅ |
| 50 M is **16.7×** the synthetic 3.0 M | 16.6667 | ✅ |
| the old 2 M refused ~**58 000** files | 2 000 000 / 34.29 = **58 326** | ✅ |
| smallest payload at the ceiling = 200 MB | 12 + 4 × 50 000 000 = **200 000 012 B** = 200.0 MB | ✅ |
| old ceiling's floor | 12 + 4 × 2 000 000 = 8 000 012 B = 8.0 MB | ✅ |

The derivation is arithmetically correct. Two last-digit prose slips, neither
material: the impl report says "58 325 files" where it is 58 326, and the test's
failure message says "34.34 strings per file" where the constant and the code
comment say 34.3 / 34.29.

**Defensible?** Yes, on its own terms. It clears one million files at *every*
density measured (3.00/file → 3.0 M; 34.34/file → 34.34 M) with 1.46× headroom,
stays inside the limit its own test documents (`assertLessEqual(ceiling,
100000000)`), and the anchor — "one million tracked files is the largest
repository worth refusing to draw" — is labelled a judgement, not a measurement.
That is the right kind of honesty for the one number in it that is not measured.

### Does it accept a plausible real repository? Measured, not argued

I fed the **real** guard a legal table of **34 340 000** zero-length records in
137 360 012 B — one million files at this repository's own measured density of
34.34 strings/file:

```
{"declared":34340000,"bytes":137360012,"result":"ACCEPTED","decoded":34340000,"ms":5022}
```

`MAX_STRINGS = 2000000` refuses that same file by name. The fix demonstrated:
50 M admits 1 M files at this density (**1 456 028** files) and 16.7 M files at
the synthetic density. `test_the_ceiling_admits_a_million_files_at_this_repositorys_density`
pins the product, and mutation M5 (`MAX_STRINGS` back to 2 000 000) fails exactly
that test and nothing else.

End to end in a real browser: a copy of this repo's city with 5 995 440 extra
records appended (`count` 6 000 000, 84 162 711 B, the original 4 567 records
byte-intact so every index still resolves) reached **`#loading.done` in 11.8 s with
0 console and 0 page errors**. The old ceiling refused that file by name.

### The worst case, measured rather than claimed

Clean node process, real module, real buffers:

| | Payload | Result | Wall clock | Peak RSS |
|---|---|---|---|---|
| **guarded, at the ceiling** | 50 000 000 records / **200 000 012 B** | accepted, 50 000 000 strings | **6 910 ms** | **656 MB** |
| guarded, one past the ceiling | 50 000 001 in 200 000 268 B (capacity 50 000 064) | refused | **0.1 ms** | 0 |
| **unguarded (`9603d75`, no guard)** | 50 000 000 / 200 000 012 B | accepted | 6 971 ms | 656 MB |
| **unguarded (`9603d75`, no guard)** | 100 000 000 records / **400 000 012 B** | accepted, 100 000 000 strings | **13 427 ms** | **1 256 MB** |

The unguarded rows come from `git show 9603d75:viewer/js/loader.js` — 0
references to `MAX_STRINGS`, no capacity clause, `new Array(count)` straight on
`getUint32`. It was the one baseline attempt 2 did not measure.

**So: 200 MB / 6.9 s / 656 MB against 400 MB / 13.4 s / 1 256 MB.** Half the
payload, half the wall clock, half the memory. The impl report's "10.0 s /
663 MB" for the guarded case is **conservative** (I measured faster); its
"14-20 s" matches my 13.4 s; its "803 MB" is array-only, and 1 256 MB − 400 MB of
payload = 856 MB, the same figure. The claim is genuinely better than the
unguarded viewer, not merely better-sounding.

And the stop is still doing its job. A 20-byte file declaring `0xffffffff`:

```
guarded:    Error in 1 ms — "strings.bin declares 4294967295 strings, but its 20
                      bytes hold at most 2 (ceiling 50000000). The file is
                      truncated or corrupt."
unguarded:  RangeError: Offset is outside the bounds of the DataView   (0 ms)
```

Named, fast, and the whole user-facing report (`boot()`'s catch renders
`error.message` into `#loading`) — against a bare `DataView` error that says
nothing.

## 3. No regression for valid input

### Accepted — every valid city, through the real module

| City | `count` | capacity | Result |
|---|---|---|---|
| this repo `strings.bin` | 4 567 | 56 659 | **accepted** 3 ms, head `["vendor","Denim Patel"]` |
| this repo `ext.bin` (the `label` path) | 15 | 30 | **accepted**, head `[".yml","(none)"]` |
| synthetic 3-file repo | 79 | 969 | **accepted** |
| synthetic 1 200-file repo, 3 districts | 6 066 | 30 080 | **accepted** 2 ms |
| `--single-file`, inlined base64 | 79 | 969 | **accepted**, head `["pkg0","python","pkg0/mod_000000.py"]` |
| `--encrypt` + unlock (real `Vault.unlock` → real `CitySource.unlockStrings`) | 79 | — | **accepted**, `locked=false`, first3 = real labels, count matches `city.json` |
| **boundary 1** — 55 943 empty records in 223 784 B (== capacity) | 55 943 | 55 943 | **accepted** 7 ms |
| **boundary 2** — 50 000 000 empty records in 200 000 012 B (== `MAX_STRINGS`) | 50 000 000 | 50 000 000 | **accepted** |
| 55 942 in 223 784 B (one under capacity) | 55 942 | 55 943 | **accepted** |
| 12-byte header, `count`=0 | 0 | 0 | **accepted** → `[]` |

The two paths the brief names that node alone cannot show were confirmed in
**headless Chromium**, driving the viewer's own modules:

- `--single-file` — the payload comes out of the inlined base64 through the real
  `embeddedBuffer` → `getBuffer` → `decodeStrings`: 79 real strings, `#loading.done`,
  **0 console / 0 page errors**.
- `--encrypt` + unlock — the real encrypted frame, the real `Vault.useRawKey`, the
  real `CitySource.unlockStrings`: 79 strings, `locked` false, `districtName`
  `"pkg0"`, building labels `mod_000000.py` / `mod_000001.py` / `mod_000002.py` —
  real labels, not procedural addresses, **0 console / 0 page errors**.
- Before unlocking, the same frame is refused by name
  (`string table is not plaintext (found "ZIONENC1")`).

Five cities booted to `#loading.done` with **0 console and 0 page errors** in
total: plain, `--single-file`, `--encrypt` locked, `--encrypt` unlocked, and the
6 M-string large city.

### Refused — a 25× raise let nothing malformed through

`decodeStrings` reads `count` only from `getUint32`, so I patched the `DataView`
the module itself constructs to force each value past the real guard, against a
268-byte buffer holding 64 legal records. **Every refusal took ≤ 0.1 ms and named
the file, the declared count and the actual byte length:**

`1e12` · `−5` · `NaN` · `Infinity` · `−Infinity` · `"5"` · `"1000000000000"` ·
`undefined` · `null` · `5.7` · `−0.5` · `true` · `{}` · `[5]` · `0xffffffff`

plus both bounds:

| Boundary | Declared | Capacity | Result |
|---|---|---|---|
| **capacity + 1** | 65 in 268 B | 64 | refused, `hold at most 64` |
| **capacity + 1** | 55 944 in 223 784 B | 55 943 | refused, `hold at most 55943` |
| **ceiling + 1** | 50 000 001 in 200 000 268 B | 50 000 064 | refused, names `(ceiling 50000000)`, **0.1 ms** |

And honest counts are still honoured: `0`, `1` and `64` on the same 268-byte
buffer are all **accepted**. The ceiling is a bound, not a data limit, in both
directions.

Also: 8-byte and 11-byte files produce the short-header message; exactly 12 bytes
with `count`=0 returns `[]` where the pre-change code threw a bare `RangeError`.

## 4. Mutation-check the 12 tests

`viewer/js/loader.js` backed up, mutated one clause at a time,
`StringCountGuardTests` re-run, file restored and **re-hashed after every
mutation**. Control: 12 tests, OK.

| Mutation | Failing | Caught by |
|---|---|---|
| M1 drop `!Number.isInteger(count) \|\|` | 2 | `…count_is_bounded_by_the_ceiling_and_by_the_payload`, `…guard_refuses_a_non_integer…` |
| M2 drop `count < 0` | 2 | the same two |
| M3 drop `\|\| count > capacity` (the byteLength bound) | 6 | adds `…ceiling_is_a_number_in_force_not_a_name`, `…guard_runs_before_the_array_is_allocated`, `…empty_record_is_a_record…` |
| M4 drop `\|\| count > MAX_STRINGS` (the hard ceiling) | 5 | adds `…hostile_count_is_named_and_fast…` |
| M5 `MAX_STRINGS` back to `2000000` | 1 | `…ceiling_admits_a_million_files…` |
| M6 `/ 4` → `/ 5` (the "correction" the old premise invited) | 4 | `…capacity_bound_is_the_payload…`, `…empty_record_is_a_record…`, `…ceiling_boundary_is_exactly_the_constant`, `…guard_refuses_a_non_integer…` |
| M7 reinstate "plus at least one payload byte" | 1 | `…capacity_bound_is_the_payload_it_came_from` |
| M8 `const capacity = 4` (no longer payload-derived) | 5 | incl. `…hostile_count_is_named_and_fast…` |
| M9 the whole guard moved after `new Array(count)` | 1 | `…guard_runs_before_the_array_is_allocated` |

**9 of 9 caught, 0 missed.** Final sha256 `6043fa2a…` = baseline. I re-ran the
whole `test_architecture.py` file after the battery: **45 OK**. M7 is the one that
matters for this pass — the false premise is now a test failure, not a comment
nobody reads. M5 failing exactly one test is the right shape: the derivation's
product is pinned by its own test and nothing else gets dragged along.

## 5. Suite and harness

| Command | Result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_architecture.py' -q` | **Ran 45, OK** (56 s) |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **Ran 503, OK** (413 s) — baseline 500 + 3, as claimed |
| `… -p 'test_walk.py'` (IMP-001) | Ran 19, OK |
| `… -p 'test_emit.py'` (IMP-031) | Ran 93, OK |
| `… -p 'test_trade_and_clones.py'` (IMP-032) | Ran 34, OK |
| `… -p 'test_parsers.py'` (IMP-033) | Ran 65, OK |
| `python3 -m unittest tests.test_architecture.DepthMaterialDisposalTests -v` | Ran 4, OK (IMP-061 intact) |
| `python3 zion.py selftest --check` | **exit 0** — 157 distinct / 200 call sites / 153 plain / 161 encrypted; all 8 documentation gates `ok`; nothing derived moved |
| `python3 zion.py build . -o .improve/artifacts/verify-imp062` | **exit 0** — 133 buildings / 21 districts, 5.4 MB source, 9.1 MB city, 5.6 s. `cmp viewer/js/loader.js <city>/js/loader.js` → **byte-identical** |
| `export PATH="…/node/v24.21.0/bin:$PATH" && node tools/verify_city.mjs --city .improve/artifacts/verify-imp062 --out .improve/artifacts/shots-imp062` | **exit 0** — `states 15`, `statesRed 0`, `screenshotsMissing 0`, `selfTest "153/153 complete=true ok=true"`, `selfTestRed 0`, `consoleErrors 0`, `pageErrors 0` |

Every command under the 10-minute budget. The ~67 `ResourceWarning`s are
pre-existing (`REPO_PROFILE.md` §8.1).

## 6. Discipline

| Check | Result |
|---|---|
| Files touched | `viewer/js/loader.js`, `tests/test_architecture.py`, plus the untracked `impl-IMP-062.md` / this report. **Nothing else** — `git status --porcelain` confirms. |
| Required or creep? | Both source edits **required**: the guard's rationale and its ceiling are the two findings; the tests are the pins that make them load-bearing. No creep. |
| Diff size | 559 insertions / **3 deletions** — no mass reformatting. The 3 deletions are attempt 1's: the old `decodeStrings` signature, its one-line docstring, and the one `extTable` call. |
| New TODO / FIXME / HACK / `debugger` | **none** |
| Debug leftovers | none. The only `console.log` in the diff is inside the JS string written to a temp `probe.mjs` — the harness's output channel, not shipped code. |
| Writes into `vendor/`, `out/`, `.improve/artifacts/` | **none**, except the two artifact directories the brief itself names (`verify-imp062`, `shots-imp062`), both under `.git/info/exclude`. `vendor/` and `out/` clean. |
| Secrets | none. The `--encrypt` city's `city.json`: **0 hits** for the passphrase, 0 for `"staple"`, 0 for `/Users/`, 0 for a repository filename. The diff contains no key, token or absolute path. |
| New imports | `glob`, `json`, `shutil`, `tempfile` (and `node:url` inside the JS string). An AST walk of the whole test file finds only `__future__`, `analyzer`, `glob`, `json`, `os`, `re`, `shutil`, `subprocess`, `support`, `tempfile`, `unittest` — no third-party, no dead import. |
| `getBuffer` / transfer amplification | untouched, as scoped. Still open and still belongs in its own item (§7 of the prior review). |

### The `CLAUDE.md` claim: true

Attempt 2 says `CLAUDE.md` "describes the string table's role but never states the
ceiling or the record layout". I checked, and it is accurate:

- `git diff --stat 9603d75 -- CLAUDE.md` is **empty** — untouched.
- `MAX_STRINGS` appears **nowhere** in `CLAUDE.md`.
- The single occurrence of "ceiling" (`CLAUDE.md:339-341`) is about the
  self-test's **draw-calls** gate, not the string count — it is
  `payload.drawCalls <= 90` at `main.js:7921`. A different subject; the sentence
  "Do not 'fix' a rising count by lowering the ceiling until it is green" is
  about draw calls.
- `CLAUDE.md:392` and `:418-423` do describe the string table's *role* (the only
  channel a repository name may travel under `--encrypt`, with `ext.bin` the one
  always-plaintext exception) but state **no layout and no bound**. There was
  genuinely no stale rationale there to correct, so leaving it alone was right.

## 7. Hard rules

| Rule | Result |
|---|---|
| three.js stays vendored | `vendor/three.module.js` present (1 272 972 B) and untouched; no `cdn` / `unpkg` / `jsdelivr` / `skypack` in `viewer/index.html`; `loader.js`'s only `import` is `'./vault.js'`; no npm, no bundler. |
| Stdlib-only Python in tests | met — see §6. |
| Python 3.9 keeps working | the local `python3` **is 3.9.6** and every suite above ran on it; `py_compile` clean; `from __future__ import annotations` is present, so the file's `str \| None` / `list` annotations are deferred, not evaluated. |
| `city.json` plaintext-safe under `--encrypt` | measured: 0 hits for the passphrase, 0 for a filename, 0 for `/Users/`. `meta.encrypted=true`, `stringTable.encrypted=true`. |
| Height is logical source lines, never bytes-on-disk | **no analyzer file is in the diff at all**, so the rule cannot have regressed. `metrics.height_for(language, logical_loc, rows, is_binary)` is untouched. |

---

## Issues

**None.** No required fix remains.

Two non-blocking prose nits, recorded so they are not rediscovered as
"something is wrong": the test's failure message says "34.34 strings per file"
where the constant and the code comment say 34.3 / 34.29, and the impl report's
"58 325 files" is 58 326 by my arithmetic. Neither affects a decision, a test or
a number the code uses.

One follow-up already identified and correctly left out of scope, restated so it
is not lost: a `Content-Length` ceiling in `getBuffer` (`loader.js:54-61`), so a
hostile multi-GB payload is refused before it is transferred rather than after.
The raise widens that pre-transfer window from 8 MB to 200 MB of minimum payload.
It belongs to every payload path, not to `decodeStrings`, and should be filed as
its own item.

## Commands run

| Command | Result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_architecture.py' -q` | Ran 45, OK |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | Ran 503, OK (413 s) |
| `… test_walk.py` / `test_emit.py` / `test_trade_and_clones.py` / `test_parsers.py` | 19 / 93 / 34 / 65, all OK |
| `python3 -m unittest tests.test_architecture.DepthMaterialDisposalTests -v` | Ran 4, OK |
| `python3 zion.py selftest --check` | exit 0, all 8 doc gates ok |
| `python3 zion.py build . -o .improve/artifacts/verify-imp062` | exit 0, 133 buildings / 21 districts |
| `node tools/verify_city.mjs --city .improve/artifacts/verify-imp062 --out .improve/artifacts/shots-imp062` | exit 0 — 15 states / 0 red / 153-153 / 0 errors |
| `python3 -m unittest -v test_architecture.StringCountGuardTests` | Ran 12, OK (control) |
| mutation battery — 9 mutations, `loader.js` restored + re-hashed after each | 9/9 caught; final sha256 `6043fa2a…` = baseline |
| "break the real decode loop" probe (`strings[i] = "X" + decode(...)`) | empty-record test FAILS `['X','X','X'] != ['','','']` — proves the real module runs |
| node harness, real `loader.js` + real `vault.js`, 4 real cities / inlined base64 / real unlock / 2 boundaries / 16 forced counts / 3 edges | as tabulated in §1, §2, §3 |
| unguarded baseline from `git show 9603d75:viewer/js/loader.js` | 100 M records / 400 MB → 13 427 ms, 1 256 MB peak RSS |
| guarded at the ceiling, clean process | 50 M records / 200 000 012 B → 6 910 ms, 656 MB peak RSS |
| headless Chromium, 5 cities + a focused single-file / unlock probe | all `#loading.done`, 0 console, 0 page errors |
| `git status --porcelain`, `git diff --stat 9603d75`, `shasum -a 256 viewer/js/loader.js` | 2 modified files, 2 untracked reports; 559+/3−; hash restored |
