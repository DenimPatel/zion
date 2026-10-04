# IMP-003 — A port the machine will not give `serve` is a one-line error with exit 2

Attempt 2, uncommitted. Attempt 1 fixed the `EADDRINUSE` case; this pass closes the
inconsistency attempt 1 introduced — two other bad-port paths still exited **1**, which
now means "the gate failed", so they were lying. Nothing about attempt 1's accepted
behaviour changed.

---

## 1. What was wrong, and what is now

`verify-IMP-003.md` findings 1 and 2 were upheld: out of the same
`socketserver.py:466 server_bind` frame, `--port 99999` and `--port 80` still produced
a 12-line traceback and **exit 1**. Attempt 1 established 2 = "cannot start / asked for
something impossible", so exit 1 on a bind failure contradicted the convention attempt 1
had just documented.

Reproduced by me before the fix, against a real built city
(`.improve/artifacts/verify-imp003`, `--no-rebuild`), one command per case:

| `--port` | exit | stderr | last line |
|---|---|---|---|
| an occupied ephemeral port (61014) | **2** | 1 line, 59 bytes | `error: cannot bind 127.0.0.1:61014: address already in use` |
| `99999` | **1** | 12 lines, 777 bytes | `OverflowError: bind(): port must be 0-65535.` |
| `80` | **1** | 12 lines, 778 bytes | `PermissionError: [Errno 13] Permission denied` |

All three now exit **2** with no `Traceback` and nothing on stdout promising a URL:

| `--port` | exit | stderr |
|---|---|---|
| an occupied ephemeral port (61165) | **2** | 1 line, 59 bytes: `error: cannot bind 127.0.0.1:61165: address already in use` |
| `99999` | **2** | 6 lines, 358 bytes: argparse's usage block, ending `zion serve: error: argument --port: port 99999 is outside 0-65535` |
| `80` | **2** | 1 line, 110 bytes: `error: cannot bind 127.0.0.1:80: permission denied (ports below 1024 need root; --port 0 takes any free port)` |

The 99999 case's 6 lines are argparse's own — the same usage block `zion serve --nope`
prints on every subcommand. One line of ours, plus the usage a user needs to see.

## 2. Mechanism: the parser, not a `try` block

The brief asked for the mechanism that also makes the value appear in `--help`. That is
argparse's, for both halves of the fix, because argparse already exits 2 for an unusable
argument — the exact code `serve` refuses with.

- **Out of range (`99999`, `65536`, `-1`) — `zion.py:682` `port_number(text)`, wired at
  `zion.py:740`.** A `type=` callable replaces `type=int`: it raises
  `argparse.ArgumentTypeError` for a non-number and for anything outside 0-65535, so the
  bind is never reached. The declaration now carries `metavar="PORT"` and
  `help="port to bind on 127.0.0.1, 0-65535 (0 takes any free port)"`, so
  `zion.py serve --help` states the range — verified in the output below, and asserted
  by a test so the help text cannot silently rot:

  ```
  --port PORT           port to bind on 127.0.0.1, 0-65535 (0 takes any free
                        port)
  ```

  Range-checking in argparse is strictly cheaper than catching `OverflowError` at the
  bind: it fires before the build, before any filesystem work, and it needs no handler.
  `--port 0` still parses (`0` is in range and still means "any free port"), and
  `default=8765` is never passed through `type`, so it stays an `int`.

- **Privileged (`80`) — `zion.py:437-443`.** This one cannot be known before the bind, so
  it stays a bind-time decision: the `EADDRINUSE` arm from attempt 1 gained a second arm
  for `errno.EACCES` / `errno.EPERM`, both of which print one line and `return 2`. The
  `raise` is still there for every other `OSError`, and the `except` is still
  `OSError`-only, so a non-`OSError` fault still propagates.

  The message names the cause and the way out ("ports below 1024 need root; `--port 0`
  takes any free port"), which is the sentence the verifier said was three lines of code
  away. It points at the existing opt-in; it does not add one.

Probed after the change, all exit 2 and no traceback: `-1`, `65536`, `abc`, `0x10`,
`" "`. `--port 65535` binds and serves, as before.

## 3. Files changed (whole item, this pass included)

| File | Change |
|---|---|
| `zion.py` | `:682` `port_number`, `:740` the `--port` declaration, `:437-443` the second bind arm. `errno` still a function-local import in `cmd_serve` (`:377`), matching the other four locals there. |
| `tests/test_cli.py` | `ServePortClashTests` (`:316`) grows from 2 tests to 4: a privileged-port end-to-end test (`:367`), an out-of-range usage-error test (`:390`), a `_refused_privileged_port` helper (`:333`), and `test_only_the_clash_is_caught` renamed and rewritten as `test_only_the_two_bind_refusals_are_caught` (`:402`) — it must change, because it asserted that `PermissionError` propagates, which is exactly what this pass stops. |
| `README.md` | The *Never serve a city that is not there* paragraph now covers all three port refusals and records the old behaviour (traceback + exit 1) for the two that changed; suite count 539 → **541** at `README.md:1261` and `README.md:1579`. The paragraph was re-wrapped, which also cleared the 31-character orphan at `:63` that the verifier noted (finding 7). |
| `CLAUDE.md` | Suite count 539 → **541** at `:37`. |
| `.improve/reports/impl-IMP-003.md` | This file. |

`git diff --stat`: **4 files, +175 / −10.** No reformatting outside the one paragraph,
no `analyzer/`, `viewer/`, `vendor/`, `out/`, `docs/`, CI, or `.improve/FEATURES.md`
change. `git status --porcelain` after everything: `M CLAUDE.md`, `M README.md`,
`M tests/test_cli.py`, `M zion.py`, and the two untracked loop reports.

## 4. Exit codes: 2 still means exactly one thing

**Yes, still consistent — and the set of paths that can produce 2 is now closed for
`serve`.** Current line numbers, from the file as it stands:

| Line | Case | Code |
|---|---|---|
| `zion.py:387` | `serve` — `--no-rebuild` and no `city.json` | 2 |
| `zion.py:392` | `serve` — passphrase refused | 2 |
| `zion.py:410` | `serve` — build failed, code passed straight through | 0/1/2 |
| `zion.py:413` | `serve` — build wrote no `city.json` | 2 |
| `zion.py:437` | `serve` — port already bound (attempt 1) | 2 |
| `zion.py:441` | `serve` — port refused for privilege (**this pass**) | 2 |
| `zion.py:740` → argparse | `serve` — `--port` outside 0-65535, or not a number (**this pass**) | 2 |
| `zion.py:283`, `:289` | `build` — encrypt with no passphrase; `--compare` rejected | 2 |
| `zion.py:341`, `:346` | `report` — bad `--compare` / `--baseline` | 2 |
| `zion.py:473` | `bench` — action not implemented | 2 |
| `zion.py:630` | `selftest` — cannot derive counts | 2 |
| `zion.py:776` → argparse | usage error on **every** subcommand | 2 |
| `zion.py:367` | `report` — a `--fail-on` gate fired | **1** |
| `zion.py:674` | `selftest --check` — a documented number is stale | **1** |

The two new paths are both "you asked for something I cannot do": one is rejected by the
parser before anything runs, the other is a refusal from the machine at bind time. 2 is
already the code for that class four different ways (`serve`'s refusals, `build`/`report`
argument rejections, `bench`'s stub, argparse itself). **1 remains reachable only from a
negative answer** — a fired gate, or a stale documented number — and neither is reachable
from any port value, so nothing that used to mean "a gate failed" now means anything else.
IMP-004 still has room: a valid `--fail-on` condition can only give `failures` → 1 or
none → 0, because an unknown name is rejected before `evaluate_gates` runs.

## 5. Tests: four, and none of them writes down a port

`tests/test_cli.py::ServePortClashTests` (`:316`), +126 lines in the class:

1. **`test_a_bound_port_says_one_line_and_exits_two`** (`:347`, unchanged) — binds
   `("127.0.0.1", 0)` and holds it; the kernel picks the number and it is interpolated
   into both the invocation and the expected line, so it cannot collide with the literal
   8931 at `test_cli.py:242` or with anything else on the machine.
2. **`test_a_privileged_port_says_one_line_and_exits_two`** (`:367`) — **new.** No port is
   named: `_refused_privileged_port` (`:333`) asks the OS, probing 1-1023 and returning the
   first port whose `bind()` raises `PermissionError`, which is the refusal under test. It
   `skipTest`s if the process can bind privileged ports at all (root, or a platform that
   does not reserve them) or if no privileged port is refused. It runs `--no-rebuild`
   against a stub `city.json`, so the bind is reached in milliseconds with no build; the
   asserted line is built from the discovered port, exactly like test 1.
3. **`test_a_port_no_socket_can_carry_is_a_usage_error_and_exits_two`** (`:390`) — **new.**
   Runs the real CLI with `--port 65536` (`2 ** 16`, no literal port anywhere) and asserts
   exit 2, `zion serve: error: argument --port`, `port 65536 is outside 0-65535`, no
   `Traceback`, no URL on stdout — plus `0-65535` in `zion.py serve --help`, which makes
   the "the range is documented where a user looks" claim falsifiable.
4. **`test_only_the_two_bind_refusals_are_caught`** (`:402`) — the in-process pin, renamed
   because its subject changed. It now drives `EADDRINUSE` *and* `EACCES` through
   `cmd_serve` and asserts 2 plus the exact line for each, then asserts that an unrelated
   `OSError` (`EINVAL`) and a non-`OSError` (`OverflowError`) still propagate. That is the
   guard against a later "just catch `OSError`" edit, and against `OverflowError` being
   swallowed.

**Load-bearing, measured.** With the correction reverted in a sibling copy of `zion.py`
(`--port type=int`, attempt 1's single-arm handler), `serve --port 80` and `--port 65536`
go back to a traceback and exit 1, so tests 2 and 3 fail. The temporary copy was deleted;
`git status` shows no stray file.

**Stability, measured.** `python3 -m unittest discover -s tests -p 'test_cli.py' -q` run
**three times**: `Ran 18 tests … OK` in 12.734 s / 12.669 s / 12.547 s (16 before this
pass, +2). No retry, no sleep, no port skipping, no tolerance. The class itself is 4 tests
in 0.83 s.

## 6. Deliberately not done

- **No automatic port fallback.** Attempt 1's reasoning stands and was not challenged:
  `--port 0` is the opt-in, it prints the port it took, and a silent retry would blunt
  exactly the signal this fix adds. The privileged-port message *points at* `--port 0`
  and changes no default.
- **No `--port 80` pre-check at the parser.** Rejecting privileged ports before the bind
  would deny a root user a port that would bind fine. `zion` does not know who is running
  it; the kernel does, and it says so with `EACCES`.
- No `.improve/FEATURES.md` status edit, no commit, no push, nothing written into
  `vendor/`, `out/` or `.improve/artifacts/` (the one build there is the verification
  build the brief asked for; `.git/info/exclude:49` keeps it out of the tree).

## 7. Verification

| Command | Result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_cli.py' -q` × 3 | `Ran 18 tests … OK` — 12.734 s / 12.669 s / 12.547 s |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **`Ran 541 tests … OK`**, 130.318 s — 539 for attempt 1's tree, **+2** |
| `python3 -m unittest discover -s tests -p 'test_docs.py' -q` | `Ran 26 … OK` (after the derived count 539 → 541; `test_docs.py:1053` is the gate that told me 541) |
| `python3 zion.py selftest --check` | exit 0 — 157 distinct / 200 call sites / 153 plain / 161 encrypted, 9 doc anchors ok |
| three bad-port reproductions | §1: exits 2/2/2, no `Traceback`, nothing on stdout |
| `python3 zion.py build . -o .improve/artifacts/verify-imp003` | exit 0, 6.01 s, **148 buildings** / 21 districts, 9.6 MB |

The building count is 148 where the verifier measured 146, and this pass is not the
reason: `zion build .` walks `.improve/` too (the built `summary.json` lists
`.improve/reports/…`), and the loop writes one report per item into it, so the count moves
as reports appear. This pass added no file to the analyzed tree — `git status` shows only
the four modified files, and `find -mmin` shows no other tree file touched.

## 8. Uncertainties

- **Windows wording.** The `EACCES` arm prints "ports below 1024 need root". On Windows
  the same errno can come from security software rather than privilege (Winsock
  `WSAEACCES` → `errno.EACCES`), where that parenthetical explains the usual cause rather
  than the actual one. It is still one line and exit 2, which is what the defect was; only
  the second clause is a guess there. Not exercised — CI is ubuntu-only.
- **The privileged test skips under root.** That is the honest outcome (there is no
  privileged port to refuse), but it means the end-to-end arm is unexercised in a root
  container. Test 4 pins the same branch in-process and always runs.
- **`--port` range and message wording are now API surface.** `port 99999 is outside
  0-65535` is asserted exactly by a test and shown in `--help`; changing either is a
  deliberate edit to test and docs together, not a drive-by.
- **Still tracebacks, still exit 1, still not mine:** the four `NotADirectoryError`
  bad-path cases from attempt 1's §6 (`zion stats|build|report|serve /nope`, re-measured
  here for `stats`: still a `NotADirectoryError` traceback, still exit 1) and
  `report --fail-on cycles` on this repo. Both are the backlog items they were filed as;
  closing them is what would let exit 1 mean "the gate failed" *everywhere* rather than
  just on every path this item touched.
- **Exit 1's meaning is still documented nowhere** (verifier finding 6). This item makes
  2's boundary sharper without a central exit-code table; writing one is its own item.
