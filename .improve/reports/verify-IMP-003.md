# Verify IMP-003 — `serve` port clash → one line, exit 2 (narrow corrective pass)

Verifier: independent re-review. Diff base `f30cbbe` (working tree, uncommitted).
Spec: `git show f30cbbe:.improve/FEATURES.md` → `### IMP-003` (lines 356-366).
Prior PASS whose finding is under review: this same file, §4 and findings 1-2.
Machine: macOS (darwin), **Python 3.9.6**, uid 501 (**not root** — so the
`EACCES` arm is genuinely reachable here, §1).

**VERDICT: PASS.** All three bad-port paths now exit 2 with no traceback, exit 1
no longer lies on any port value, the argparse mechanism is sound and
Python-3.9/stdlib-only, the two new tests are load-bearing and the root path
`skipTest`s with a reason, docs cover all three cases without over-claiming,
541 = 537 baseline + 4, every gate green, no creep. The one caveat is not this
item's: four *non-port* paths still exit 1 with a `NotADirectoryError`
traceback, pre-existing at `f30cbbe` and disclosed in the report — see §3.

---

## 1. The three bad-port paths, reproduced by me

All against the built city `.improve/artifacts/verify-imp003` with
`--no-rebuild` (bind reached in ms), so nothing else could differ.

### Path 1 — an occupied port (`61533`, held by a throwaway listener; `lsof` confirmed `LISTEN`)

```
$ python3 zion.py serve . -o .improve/artifacts/verify-imp003 --no-rebuild --port 61533
exit=2
stderr: 59 bytes, 0 "Traceback"
error: cannot bind 127.0.0.1:61533: address already in use
stdout: 0 bytes (no "Zion serving", no "http://")
```

### Path 2 — `--port 99999`

```
$ python3 zion.py serve . -o .improve/artifacts/verify-imp003 --no-rebuild --port 99999
exit=2
stderr: 358 bytes, 6 lines, 0 "Traceback"
usage: zion serve [-h] [--include-noise] [--district-depth DISTRICT_DEPTH]
                  [--max-buildings MAX_BUILDINGS] [-o OUTPUT] [--compare REV]
                  [--encrypt] [--single-file] [--no-source] [--port PORT]
                  [--open] [--no-rebuild]
                  repo
zion serve: error: argument --port: port 99999 is outside 0-65535
stdout: 0 bytes
```

Byte-for-byte the message the brief specifies, and byte-for-byte the one the
impl report claims (358 bytes / 6 lines). `--port=99999` (the `=` form) behaves
identically.

### Path 3 — `--port 80`

```
$ python3 zion.py serve . -o .improve/artifacts/verify-imp003 --no-rebuild --port 80
exit=2
stderr: 110 bytes, 1 line, 0 "Traceback"
error: cannot bind 127.0.0.1:80: permission denied (ports below 1024 need root; --port 0 takes any free port)
stdout: 0 bytes
```

**I am uid 501, so this path reaches `EACCES` for real** — no substitution was
needed and none was made. Measured `PermissionError` at `f30cbbe` (below) and
the new `EPERM`-adjacent arm here.

**None of the three contains "Traceback"; none exits 1.** That is the whole of
the item: the inconsistency attempt 1 introduced is closed.

### Reference — the same three commands at the diff base `f30cbbe`

Measured on a `git clone --local --no-hardlinks` at `f30cbbe` (a clone, not
`git archive`), not assumed:

| command | `f30cbbe` | now |
|---|---|---|
| `--port <occupied>` | **1**, `OSError: [Errno 48] Address already in use` | 2, one line |
| `--port 99999` | **1**, `OverflowError: bind(): port must be 0-65535.` | 2, argparse usage |
| `--port 80` | **1**, `PermissionError: [Errno 13] Permission denied` | 2, one line |

## 2. Criteria audit

| # | Criterion (verbatim from the `f30cbbe` spec) | Verdict | Evidence |
|---|---|---|---|
| **1** | "Binding an already-bound loopback port prints exactly `error: cannot bind 127.0.0.1:<port>: address already in use` on stderr and exits 2." | **MET** | `zion.py:435-437`. Reproduced byte-for-byte, 59 bytes, exit 2 (§1). Unchanged by this pass. |
| **2** | "No Python traceback appears on stderr in that case." | **MET** | `grep -c Traceback` → 0 on all three paths (§1). Asserted at `tests/test_cli.py:363`, and for the other two paths at `:387` and `:397`. |
| **3** | "A new `tests/test_cli.py::ServePortClashTests` binds a socket on an ephemeral port, runs `zion.py serve` against it, and asserts exit status 2 plus the message, and asserts a free port still exits 0 under the existing serve tests." | **MET** (same tail caveat as the prior review, now with a stronger measurement) | `tests/test_cli.py:316-437`, class present, 4 tests. `test_a_bound_port_says_one_line_and_exits_two` (`:347`) binds `("127.0.0.1", 0)`, holds it, `assertEqual(2)` + `assertEqual` on the whole stripped line. |

**Note on AC3's tail ("a free port still exits 0").** Still literally
unassertable end-to-end — `serve` runs `serve_forever()` until killed, so its
process returncode is a signal, not 0 — and I am not re-litigating that; the
prior review's judgement stands. What I add is a direct measurement of the
substance: `--port 0` prints `http://127.0.0.1:61321/` and answers **HTTP 200**;
`--port 65535` prints `http://127.0.0.1:65535/` and answers **HTTP 200**. Both
served after the fix, so the parser did not narrow the usable range.

## 3. Exit codes coherent — and where exit 1 still lies (outside this item)

Every `return`/exit path in `zion.py`, all **17** located and the 16 the report
cites checked line-for-line (all exact):

| Line | Case | Code |
|---|---|---|
| `zion.py:283`, `:289` | `build` — encrypt with no passphrase; `--compare` rejected | 2 |
| `zion.py:341`, `:346` | `report` — bad `--compare` / `--baseline` | 2 |
| `zion.py:367` | `report` — a `--fail-on` gate fired | **1** |
| `zion.py:387` | `serve` — `--no-rebuild` and no `city.json` | 2 |
| `zion.py:392` | `serve` — passphrase refused | 2 |
| `zion.py:410` | `serve` — build failed, code passed straight through | 0/2 |
| `zion.py:413` | `serve` — build wrote no `city.json` | 2 |
| `zion.py:437` | **`serve` — port already bound** | **2** |
| `zion.py:441` | **`serve` — port refused for privilege (new)** | **2** |
| `zion.py:740` → argparse | **`serve` — `--port` out of range or not a number (new)** | **2** |
| `zion.py:473` | `bench` — action not implemented | 2 |
| `zion.py:630` | `selftest` — cannot derive counts | 2 |
| `zion.py:674` | `selftest --check` — a documented number is stale | **1** |
| `zion.py:776` → argparse | usage error on **every** subcommand | 2 |
| `zion.py:780` | `raise SystemExit(main())` | — |

**`:410` cannot smuggle a 1.** I read `cmd_build` in full: its only returns are
`2` (`:283`, `:289`) and `0` (`:322`); any fault raises and propagates instead of
returning. So the pass-through is 0-or-2, never 1. Measured independently by
running each path (§ table above and the probes in §11).

**Every path measured, not just read:**

| command | exit | traceback | last stderr line |
|---|---|---|---|
| `report . --fail-on cycles --format json` | **1** | 0 | `zion: gate failed: cycles: 1 found` |
| `report . --format json` | 0 | 0 | — |
| `selftest --check` | 0 | 0 | — |
| `build . --encrypt` (no passphrase) | 2 | 0 | `Zion passphrase: error: empty passphrase` |
| `report . --compare nosuchrev` | 2 | 0 | `error: --compare: not a commit in this repository: nosuchrev` |
| `build . --compare nosuchrev` | 2 | 0 | same |
| `bench bogusaction` | 2 | 0 | `zion bench: error: argument action: invalid choice: …` |
| `serve . --nope` | 2 | 0 | `zion: error: unrecognized arguments: --nope` |
| `nosuchsubcommand .` | 2 | 0 | `zion: error: argument command: invalid choice: …` |
| `serve . --no-rebuild --port <each bad case>` | 2 | 0 | §1 |

**The answer to "does exit 1 mean only *the gate failed*?" — inside this item's
scope, yes; globally, not yet, and the implementer says so.** The only
intentional 1s are `zion.py:367` (a gate fired) and `zion.py:674` (a documented
number is stale) — the same "Zion ran, the answer is negative" family. But
Python exits **1** for any uncaught exception, and four paths still do:

| command | exit | stderr |
|---|---|---|
| `stats /nonexistent` | 1 | `NotADirectoryError: not a directory: /nonexistent` |
| `build /nonexistent` | 1 | same |
| `report /nonexistent` | 1 | same |
| `serve /nonexistent` | 1 | same |

I checked these at `f30cbbe` in the clone: **all four already exited 1 with the
same traceback.** Pre-existing, outside this item, and disclosed honestly at
`impl-IMP-003.md:201-206` as the backlog items they were filed as. **No port
value can reach any of them** — the parser rejects bad ports before any
filesystem work, and the two bind arms cover the errno classes a 127.0.0.1 bind
actually produces. So the lie this item was about is closed; the wider "exit 1
means only the gate" cleanup remains filed work, and the report does not pretend
otherwise.

**IMP-004 still has room.** A valid `--fail-on` can only produce `failures` → 1
or none → 0 (`zion.py:364-368`); an unknown *name* is a different path, and 2
there would be "impossible request", not a gate answer. No collision introduced.

## 4. The argparse mechanism

`zion.py:682-696`, under the existing `# Parser` section header — the right
home for it, and `argparse` is imported at module scope (`zion.py:19`), so the
`ArgumentTypeError` reference is not a new dependency.

```python
def port_number(text: str) -> int:
    try:
        port = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a port number")
    if not 0 <= port <= 65535:
        raise argparse.ArgumentTypeError(f"port {port} is outside 0-65535")
    return port
```

Wired at `zion.py:740`: `type=port_number, default=8765, metavar="PORT"`,
`help="port to bind on 127.0.0.1, 0-65535 (0 takes any free port)"`.

Probed in-process across 23 inputs. **Rejects:** `0`-adjacent negatives (`-1`,
`-0`→0 is accepted as 0, correctly), `65536`, `99999`, `abc`, `1.5`, `0x10`,
`0b101`, `1e3`, `8e3`, `80.0`, `""`, `" "`, `nan`, `inf`, `None`, `(80)`,
`０８`… all either `ArgumentTypeError: port N is outside 0-65535` or
`'X' is not a port number`. **Accepts:** `0` (the documented "any free port") and
`65535` (measured serving HTTP 200), plus `80`, `+80`, `" 80 "`, `1_0`→10,
`０８`→8 — every one of those is exactly what bare `int()` already accepted
before this change, so there is **no tightening and no widening** of what a user
may type, only a range check and a friendlier message.

- **Rejects `0`?** No — and correctly not; `0` is the documented opt-in and
  still binds (verified end-to-end, §2).
- **Negatives / floats / hex / strings?** All rejected, as above.
- **stderr, no traceback?** Yes, measured: stderr is argparse's usage block plus
  one line, `Traceback` count 0, exit 2. The `raise … from` chain inside
  `except ValueError:` is invisible because argparse catches
  `ArgumentTypeError` and prints only its message — confirmed empirically, not
  assumed.
- **default not passed through `type`?** Confirmed: `args.port` is `8765` of
  type `int`, because argparse only coerces *string* defaults.
- **Portable?** `int()` and `argparse.ArgumentTypeError` are stdlib and
  3.0-era. `errno.EACCES`/`errno.EPERM` both exist on Windows (13 and 1 in the
  CRT list), and `winerror_to_errno` translates `WSAEACCES` → 13, so the arm
  fires there too. Residual, unchanged from attempt 1 and untestable here (CI is
  ubuntu-only): `WSAEPERM` is *not* translated, so a Windows security-software
  refusal arriving as 10001 would fall through to `raise`.
- **Cheaper than a `try`?** Yes, as claimed: the range error fires before the
  build and before any filesystem work. Measured — `--port 65536` against a
  nonexistent output directory returns 2 instantly with nothing written.

**`--help` is still accurate**, and is now *more* accurate:
`zion serve --help` prints

```
  --port PORT           port to bind on 127.0.0.1, 0-65535 (0 takes any free
                        port)
```

exit 0. The `metavar="PORT"` is visually a no-op (argparse already derived
`PORT` from the dest), which is fine. The range is asserted by
`test_cli.py:400`, so it cannot silently rot.

## 5. Tests

`tests/test_cli.py::ServePortClashTests` (`:316`), 4 tests, +126 lines.

1. **`test_a_bound_port_says_one_line_and_exits_two`** (`:347`, unchanged) —
   `_hold_port()` binds `("127.0.0.1", 0)`, the kernel picks the number, and it
   is interpolated into both the invocation and the expected line.
2. **`test_a_privileged_port_says_one_line_and_exits_two`** (`:367`, new) —
   `_refused_privileged_port()` (`:333`) probes 1-1023 and returns the first port
   whose `bind()` raises `PermissionError`.
3. **`test_a_port_no_socket_can_carry_is_a_usage_error_and_exits_two`** (`:390`,
   new) — real CLI, `--port str(2 ** 16)`, asserts 2 / the message / no
   `Traceback` / no URL / `0-65535` in `--help`.
4. **`test_only_the_two_bind_refusals_are_caught`** (`:402`, renamed + rewritten,
   necessarily — it used to assert `PermissionError` propagates) — drives
   `EADDRINUSE` **and** `EACCES` through `cmd_serve` in-process with a *real*
   replacement class (a `MagicMock` cannot be a base class; the comment at `:412-413`
   is necessary), then asserts `EINVAL` and `OverflowError` still propagate.

**No hardcoded port is ever bound.** Precise statement, since the brief asks:
two port literals appear in the class, and neither is a socket a test opens.
`_hold_port` and `_refused_privileged_port` both discover the port from the OS;
`2 ** 16` is a number no socket can carry; `4242` (`:410`) is only the value
`cmd_serve` interpolates into an expected message while
`socketserver.ThreadingTCPServer` is patched to raise, so no bind happens. The
only literal ports any `serve` test actually binds remain the pre-existing
`8931` at `:242`. The new class binds an ephemeral port that it holds, so the
kernel cannot hand the same number to a `--port 0` request elsewhere.

**The skip is a real `skipTest`, not a vacuous pass.** Verified two ways.

- *Here* (uid 501): the privileged test **ran** — `Ran 4 tests … OK`, 0 skipped.
- *Simulated root*: with `socket.bind` stubbed to always succeed, calling
  `_refused_privileged_port()` raises
  `SkipTest: this process can bind privileged ports, so there is nothing to refuse`.
  It does not return a value, so no assertion can pass against a fabricated port.
- A second reason exists for the case where every 1-1023 is held by someone
  else: `skipTest("no privileged port refused a bind on this machine")`. Both
  reasons are reachable and both name the cause.

**Both new mechanisms are independently load-bearing**, measured in a throwaway
`git clone --local --no-hardlinks` (deleted afterwards; the live tree was never
mutated), pairing this item's tests against reverted `zion.py`:

| code under test | result |
|---|---|
| full `f30cbbe` `zion.py` + these tests | `FAILED (failures=3, errors=1)` — bound-port, privileged, out-of-range all fail; the in-process pin errors |
| this `zion.py` **minus only the `EACCES`/`EPERM` arm** | `FAILED (failures=1, errors=1)` — exactly the privileged end-to-end test and the in-process pin |

So dropping the `EACCES` arm breaks tests, and dropping `port_number` (the
`f30cbbe` row) breaks three. Neither half is decorative.

**Stability, `test_cli.py` run three times:** `Ran 18 tests … OK` in **12.591 s /
12.471 s / 12.512 s** (wall 12.72 / 12.60 / 12.63). No retry, no sleep, no
port skipping, no tolerance. The class alone: `Ran 4 tests in 0.741 s … OK`.

Cleanup discipline is intact: `self.addCleanup(holder.close)` / `probe.close`,
`TempRepoCase.setUp` registers `shutil.rmtree(..., ignore_errors=True)`
(`tests/support.py:110`), and `ServeProcess` registers `case.addCleanup(self.stop)`.

## 6. Docs

`README.md:59-68`, the *Never serve a city that is not there* paragraph:

> … `exits 2 instead of printing a URL. A port the machine will not give it is
> the same case, and gets the same answer: one line on stderr naming the port and
> exit 2, whether it is already bound or below 1024 without root (both used to be
> a traceback and exit 1). A `--port` outside 0-65535 never reaches the bind at
> all — `argparse` rejects it as a usage error, which also exits 2, and `--help`
> states the range. `--port 0` stays the way to ask for any free port. …

**All three bad-port cases are covered**: bound, privileged, out-of-range. Each
states the code it produces; the two that changed record the old value
(`traceback and exit 1`), which is the migration note the rulebook requires — and
I verified both old values at `f30cbbe` (§1), so the historical claim is true.

**It does not over-claim.** It is narrowed to the two errno classes it fixed
("whether it is already bound or below 1024 without root") rather than saying any
bad port is handled, it does not promise a global exit-code table, it does not
claim anything about exit 1's meaning, and it does not touch the codes it did not
change. The out-of-range sentence is precise — "never reaches the bind at all" is
exactly what I measured (no output directory, no build, instant exit 2).

**Quickstart survives (IMP-093/094).** `README.md:22` and `:39` still carry
`python3 zion.py serve /path/to/repo --open` with "**this is the one**" and
"`--open` is what opens the browser; nothing opens one without it";
`CLAUDE.md:16` too. Untouched by this diff, and `test_docs.py` (which gates
documented `serve` invocations at `:398`) passes.

**Suite count 539 → 541 propagated consistently, nothing stale in the gated
files.** 541 at `README.md:1261`, `README.md:1579`, `CLAUDE.md:37` — the three
places that state it, and the only files `test_docs.py` gates
(`DOC_FILES = ("README.md", "CLAUDE.md")`, `zion.py:482`). `docs/FEATURES.md:6`,
`:47`, `:72`, `:252` and `docs/VISUALIZATION_ROADMAP.md:40` still say **458 in 20
modules** — I confirmed with `git show f30cbbe:` that they said exactly that at
the diff base too. Pre-existing debt outside the gate, not this change's.

The prior review's cosmetic finding (a 31-char orphan at the old `README.md:63`)
is fixed: the re-wrapped paragraph now runs 91-100 chars per line and ends
naturally at 47.

## 7. Discipline

| File | Verdict |
|---|---|
| `zion.py` | **Required.** +41/−10: `import errno` at `:377` (function-local, matching the five existing locals in `cmd_serve`), the two bind arms at `:428-442`, `port_number` at `:682-696`, the `--port` declaration at `:740`. |
| `tests/test_cli.py` | **Required.** +126 lines, one class grown from 2 to 4 tests. Only names already imported at the top (`argparse`, `io`, `os`, `socket`, `subprocess`, `mock`) plus `write_file` (defined locally at `:48`) and two deliberate in-test imports (`errno`, `zion`). |
| `README.md` | **Required.** 3 hunks: the exit-code paragraph + 2 counts. |
| `CLAUDE.md` | **Required.** 1 hunk: the count. |
| `.improve/reports/impl-IMP-003.md` | **Required** (the loop's report). |

- **No creep.** `git diff --stat f30cbbe` → **4 files, +175 / −10**.
  `analyzer/`, `viewer/`, `vendor/`, `bench/`, `docs/`, `.github/`,
  `tests/support.py` and `tests/test_docs.py` are all **untouched** (verified by
  path-filtered `--name-only`, empty).
- **No debug leftovers.** Scanning the diff for
  `TODO|FIXME|XXX|HACK|console.log|breakpoint|pdb.` → zero hits; for `print(` →
  exactly the two intended `file=sys.stderr` error lines. Three comment lines and
  a docstring, all proportionate.
- **No writes into `vendor/`, `out/` or `.improve/artifacts/` by the analyzer.**
  No changed file is under any of them, no test references them
  (`grep -n "artifacts|vendor/|out/" tests/test_cli.py` → empty), and
  `.git/info/exclude:49` keeps `.improve/artifacts/` out of the tree. My
  verification build went where the brief said.
- **No secrets.** Scanning the diff for
  `password|secret|token|api[_-]?key|BEGIN … PRIVATE KEY` → zero hits.
- **No mass reformatting.** The only reflow is the one README paragraph, whose
  width now matches its neighbours.
- **No other behaviour changed silently.** The diff touches `cmd_serve`'s bind
  region and `build_parser` only; `main()`, `cmd_stats`, `cmd_build`,
  `cmd_report`, `cmd_bench`, `cmd_selftest` and argparse's own exit 2 are
  byte-identical. Two subtleties I checked rather than skimmed:
  `url` is now `f"http://{host}:…"` where `host = "127.0.0.1"` — the same string
  as before, and the variable is shared with both error messages, so bind and
  message cannot drift apart; and the `try` wraps only the *constructor*, so
  `serve_forever`'s `KeyboardInterrupt`/`BrokenPipeError` handling at `:452-455`
  is outside it and the serving loop is not inside the new `except`.
  `TCPServer.__init__` closes its own socket when `server_bind` raises, so
  splitting the constructor out of the `with` leaks no fd (four full suite runs
  show no fd pressure).
- `git status --porcelain` after everything: exactly `M CLAUDE.md`,
  `M README.md`, `M tests/test_cli.py`, `M zion.py`, plus the two untracked loop
  reports. Every temporary clone and probe directory I made was deleted.

## 8. Hard rules

- **stdlib only** — `argparse` (already imported at `zion.py:19`), `errno`,
  `socket` in tests. No new dependency, no `requirements.txt` change. ✅
- **Python 3.9** — `port_number(text: str) -> int` is ordinary annotation
  syntax; `zion.py:17` has `from __future__ import annotations` anyway. No
  `match`, no runtime `X | Y`, no `int.bit_count`-style 3.10+ call. Everything
  measured on **3.9.6**. ✅
- **height = logical source lines, never bytes-on-disk** — no `analyzer/`
  change at all, so nothing about how height is computed moved. `zion.py` gained
  31 lines, which changes `zion.py`'s own *value* in a city, not the rule. ✅
- **analyzer never writes into the analyzed repo** — `cmd_build`'s
  `-o`/cache-dir logic (`zion.py:275-278`) is untouched; my build wrote only to
  `.improve/artifacts/verify-imp003` and `git status` shows no new file in the
  tree. ✅
- **no public CLI removal** — nothing removed, no flag renamed, no output format
  changed. `--port` keeps its name, its `0`-means-free-port meaning, and its
  `8765` default. The two exit-code changes (1 → 2 on the two newly-covered bad
  ports) are real behaviour changes and are documented in the migration
  sentence at `README.md:63`. Nothing in-repo depends on the old values: CI never
  invokes `serve`, `tools/verify_city.mjs:63` serves with node's own
  `http.createServer`, and the only `serve` returncode assertions in the suite
  are the pre-existing `== 2` ones. ✅

## 9. Everything, run

| Command | Result |
|---|---|
| three bad-port reproductions (§1) | exit 2 / 2 / 2, 0 `Traceback`, empty stdout |
| `unittest discover -s tests -p 'test_cli.py' -q` × 3 | `Ran 18 tests … OK` — 12.591 s / 12.471 s / 12.512 s |
| `unittest … -k ServePortClash -v` | 4 tests, all ok, 0.741 s, **0 skipped** (non-root, so the privileged case really ran) |
| `unittest discover -s tests -p 'test_*.py' -q` (working tree) | **`Ran 541 tests … OK`**, 133.18 s |
| same, on a `git clone` of `f30cbbe` (**baseline**) | **`Ran 537 tests … OK`**, 133.92 s — measured, not assumed. 541 − 537 = **+4** (attempt 1's 2 + this pass's 2), no regressions |
| `test_docs.py` | `Ran 26 … OK` |
| `test_parsers.py` (IMP-002/033) | `Ran 69 … OK` |
| `test_architecture.py` | `Ran 45 … OK` |
| `test_walk.py` (IMP-001) | `Ran 19 … OK` |
| `python3 zion.py selftest --check` | exit 0 — 157 distinct / 200 call sites / 153 plain / 161 encrypted, 9 doc anchors ok |
| `python3 zion.py build . -o .improve/artifacts/verify-imp003` | exit 0, 5.96 s, **148 buildings** / 21 districts, 9.6 MB |
| `node tools/verify_city.mjs --city … --out .improve/artifacts/shots-imp003` | exit 0 — 15 states, statesRed 0, **selfTest 153/153 complete=true ok=true**, selfTestRed 0, consoleErrors 0, pageErrors 0 |

148 buildings where the prior review measured 146: `zion build .` walks
`.improve/` too, and each loop report written there becomes a building, so the
count moves with the loop's own output. Not this pass's doing — `git status`
shows no file added to the analyzed tree.

The ~67 `ResourceWarning: unclosed file` and the literal `8931` at
`test_cli.py:242` are pre-existing REPO_PROFILE §8 items, unchanged in count.

---

## Findings

1. **The item's defect is closed.** All three bad-port paths exit 2 with no
   traceback and nothing on stdout; `--port 99999` and `--port 80` no longer
   exit 1, so exit 1 no longer lies on any port value. Reproduced by me, not
   read (§1).
2. **Both new mechanisms are load-bearing and independently so** (§5), and the
   root path is a real `skipTest` with a reason, proven by simulation (§5).
3. **Not this item's, and honestly disclosed: exit 1 still means "uncaught
   exception" on `stats|build|report|serve <nonexistent>`** — four paths,
   pre-existing at `f30cbbe`, filed as backlog items (`impl-IMP-003.md:201-206`).
   Until those are closed, exit 1 does not mean *only* "the gate failed"
   repository-wide. No port value can reach them. Observation, not a defect here.
4. **Windows wording.** The `EACCES` arm says "ports below 1024 need root"; on
   Windows the same errno can come from security software, so the parenthetical
   explains the usual cause rather than the actual one. Still one line and exit 2.
   Untested — CI is ubuntu-only. Correctly listed as an uncertainty.
5. **Windows `WSAEPERM` is not translated** by `winerror_to_errno`, so a refusal
   arriving as 10001 falls through to `raise`; `WSAEACCES` → 13 does fire. Low,
   untestable here, and identical in kind to attempt 1's accepted residual.
6. **`--help` range text is now API surface** — `port 99999 is outside 0-65535`
   and `0-65535` in `--help` are each asserted exactly by a test, so changing
   either is a deliberate edit to test and docs together. Worth knowing before
   anyone tidies the wording.
7. **Cosmetic:** a double space in `port_number`'s docstring
   (`zion.py:687`, after `failed".`).
8. **`docs/FEATURES.md` and `docs/VISUALIZATION_ROADMAP.md` still say 458 tests
   in 20 modules** — pre-existing at `f30cbbe`, outside the `test_docs.py` gate,
   unchanged by this pass. Pre-existing debt.

**Report accuracy:** all 16 `zion.py` line citations in `impl-IMP-003.md` §4 are
exact, the three byte/line figures in §1 match my measurements exactly (59/358/110
bytes), the `+2` suite delta and the "541" claim are correct, and every load-bearing
claim I spot-checked (default not passed through `type`, `errno` still a local
import, the rename of `test_only_the_clash_is_caught`) holds. Unlike attempt 1,
this report contains no wrong figure.