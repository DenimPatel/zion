# IMP-093 — Correct the `serve` command's "open a browser" claim

**Status:** implemented (docs-only). Not committed; `.improve/FEATURES.md` left untouched.

---

## 1. The defect, confirmed

`--open` is `action="store_true"` (`zion.py:707`, default `False`) and is honoured at exactly one
place, `zion.py:433-434`:

```python
if args.open:
    threading.Timer(0.4, lambda: webbrowser.open(url)).start()
```

Three command lists claimed `serve` would open a browser, and **none** of the three passed the
flag:

| location | line | before |
|---|---|---|
| `README.md` | 23 | `python3 zion.py serve  /path/to/repo        # build if needed, serve, open a browser` |
| `CLAUDE.md` | 16 | `python3 zion.py serve  /path/to/repo        # build if needed, serve, open a browser` |
| `zion.py` module docstring | 6 | `python3 zion.py serve  <repo>            # build if needed, serve, open` |

The backlog item names only `README.md:23` and the docstring. `CLAUDE.md:16` repeats the same
false claim verbatim, so leaving it would have shipped a document known to be wrong; it was fixed
identically and is covered by the same derived tests. `--open` appeared **nowhere** in either
Markdown file before this change (`grep -n -- "--open" README.md` → 0 hits).

## 2. Resolution: both, and the flag on the command line

**Both** of the offered options, because they answer two different questions:

1. **The command line now passes `--open`.** This is the part that serves the reader. The single
   documented "just show me the city" command was `serve /path/to/repo`, whose only terminal
   output is `Zion serving <dir>` and a URL. Correcting the comment instead ("…serve; pass
   `--open` for a browser") would have made the sentence true and the reader *still stuck*: the
   fix would have been to the documentation, not to the outcome. With `--open` on the line, a
   reader who copies it gets a browser, which is the entire point of the command. Verified
   end-to-end in §4.
2. **The prose now states the opt-in.** The trailing `#` comment cannot say "open a browser"
   *and* warn that it only happens with the flag, and someone who wants the server-not-the-window
   behaviour (a script, an SSH session, a container) needs to know the flag exists at all. One
   sentence was appended to the existing `serve` paragraph — the one that already documents
   `serve`'s other behaviours — not to a new heading.

`README.md`, the `CLAUDE.md` command list and the module docstring now read identically.

## 3. Lines changed

`git diff --numstat` — **4 files, 173 insertions, 8 deletions**:

| file | +/- | what |
|---|---|---|
| `README.md` | +6/−4 | `:23` command line gains `--open` (comment re-padded so `#` stays in the block's column 44); `:41-43` the existing *Never serve a city that is not there.* paragraph gains the opt-in sentence; `:1235` and `:1553` the derived suite figures 519 → **525** |
| `CLAUDE.md` | +2/−2 | `:16` same `--open`; `:37` derived suite figure 519 → **525** |
| `zion.py` | +1/−1 | `:6` module docstring only — `serve <repo> --open`, comment re-aligned to column 45. **No executable line touched.** |
| `tests/test_docs.py` | +164/−1 | module docstring sentence; 3 helpers + `_fenced_lines`; new `ServeClaimTests` (6 tests) |

The two 519 → 525 edits are not bookkeeping: `DocumentedNumbersTests` derives the count from the
tree and failed until they were updated, which is the convention working.

**Nothing structural was disturbed.** Measured against `HEAD`: fence count 34 → 34 (identical fence
lines), headings 23 → 23 (identical), in-page anchors 0 → 0, local links 5 → 5. No fence added or
removed. `vendor/`, `out/`, `.improve/artifacts/` untouched.

## 4. Behaviour verified, not assumed

`serve`'s `--open` path was exercised through the **real CLI** — real parser, real
`webbrowser.open`, nothing monkeypatched — with `BROWSER` pointed at a script that records the URL
it is handed (the standard `webbrowser` hook), against a throwaway git repo and a real city build
in a temp directory.

The README line **copied verbatim out of the file** (comment stripped, `/path/to/repo` swapped for
the temp repo, `--port` added for isolation):

```
$ python3 zion.py serve /tmp/…/repo --open --port 52685
     Zion built repo
       output        /Users/pvrun/.cache/zion/repo-75e3867b85
       buildings     3 in 2 districts
     Zion serving /Users/pvrun/.cache/zion/repo-75e3867b85
       http://127.0.0.1:52685/
   → BROWSER launched with: http://127.0.0.1:52685/        ← browser opened
```

The same command with `--open` dropped (`--no-rebuild -o <city>`, so only the flag differs):

```
$ python3 zion.py serve /tmp/…/repo -o /tmp/…/city --no-rebuild --port 52686
     Zion serving /tmp/…/city
       http://127.0.0.1:52686/
   → nothing; the recording BROWSER was never invoked       ← no browser
```

So: **without `--open`, no browser; with `--open`, a browser.** Both servers were SIGTERMed by the
probe afterwards (`exit=-15` in both transcripts is that signal, not a failure). I observed the
`webbrowser` launch itself via the `BROWSER` hook — I did not watch a real Safari/Chrome window
appear, and on a headless machine that is the honest limit of what this proves.

## 5. Default behaviour: unchanged

**No.** `--open` remains `action="store_true"` with default `False`; `zion.py`'s executable code
is byte-identical apart from one docstring line, and `git diff zion.py` is 1 line. The opt-in
default is now *pinned by a test* (`test_the_browser_is_opt_in`), so a later change has to be
deliberate and land with the documents.

**Recommendation (not implemented).** Flipping the default to open is defensible on its own terms —
`serve` is interactive by nature, it binds loopback only, and the opt-in default is what produced
this defect. But it is a behaviour change: `serve` is the subcommand most likely to be run in a
script, a `tmux` pane or CI, and a window popping up on every run is its own surprise. If the
project wants it, the shape I would propose is a third state rather than a flipped boolean — e.g.
keep `--open` opt-in, add `--no-open` (or `--open/--no-open` as a pair defaulting to open-on-tty)
so the choice is explicit and overridable — and the flag pair plus the three command lists and the
six new tests would change in one commit. That belongs to a separate backlog item with its own
argument, not to a documentation fix.

## 6. Coverage added (`tests/test_docs.py::ServeClaimTests`, 6 tests, 18 in the module)

Everything is derived from `zion.build_parser()` and the documents' own text — no second typed
copy of the parser, no hardcoded line ranges (a line range would not survive IMP-094 turning the
block into a numbered quickstart, so the block is located by *what it invokes*: a `python3 zion.py
<sub>` token, tolerant of indentation, `1.` numbering, a `$` prompt and inline code spans).

| test | derives | fails if |
|---|---|---|
| `test_the_browser_is_opt_in` | `parse_args(["serve","zion-doc-probe"]).open is False` | the default ever stops being opt-in |
| `test_every_documented_subcommand_is_a_subcommand` | the `{…}` set from `format_usage()` | a document names a subcommand the parser does not have |
| `test_a_documented_serve_command_asks_for_the_browser` | the documented `serve` lines | no documented `serve` command passes `--open` |
| `test_no_documented_serve_command_claims_an_unopened_browser` | the trailing `#` comment of each `serve` line | a line claims a browser and does not pass `--open` |
| `test_every_flag_a_documented_serve_command_uses_is_real` | `parse_args(["serve", probe, flag])` | a documented `serve` flag is rejected, or `--open` stops existing |
| `test_the_readme_states_the_opt_in_outside_the_command_block` | fence spans → non-fenced lines | `--open` is mentioned only inside a code block |

All three documents (`README.md`, `CLAUDE.md`, `zion.__doc__`) are swept by the first five.

**Non-vacuity, by mutation** (each applied to a throwaway copy of the tree, then reverted):

| mutation | caught by |
|---|---|
| README `serve` line loses `--open` (the IMP-093 defect restored) | `test_a_documented_serve_command_asks_for_the_browser`, `test_no_documented_serve_command_claims_an_unopened_browser` — 2 failures |
| prose opt-in sentence deleted | `test_the_readme_states_the_opt_in_outside_the_command_block` |
| `serve` renamed to a subcommand that does not exist | `test_every_documented_subcommand_is_a_subcommand` |
| `--open` default flipped to `True` in the parser | `test_the_browser_is_opt_in` |
| **not** caught: an invented flag on a *non-`serve`* line (`stats … --no-color`) | nothing — see §8 |

## 7. Commands run

| command | result |
|---|---|
| `python3 zion.py selftest --check` (before) | exit 0, 8/8 gates ok, 157 / 200 / 153 / 161 |
| `python3 zion.py selftest --check` (after) | **exit 0, 8/8 gates ok, 157 / 200 / 153 / 161** (lines shift +2: README 1291/1292/1311 → 1293/1294/1313) |
| `python3 zion.py serve --help` | `[--port PORT] [--open] [--no-rebuild]`, `--open  open a browser`; opt-in, no `--browser` |
| `python3 -m unittest discover -s tests -p 'test_docs.py' -q` (before) | `Ran 12 tests … OK` |
| `python3 -m unittest discover -s tests -p 'test_docs.py' -q` (after) | **`Ran 18 tests … OK`** (6 added, none removed) |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` (before) | `Ran 519 tests … OK` |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` (after) | **`Ran 525 tests … OK`**, 244 s |
| `probe.py` (real CLI, `BROWSER` hook) | default → no browser; `--open` → browser, URL recorded |
| `probe_readme.py` (README line verbatim) | documented line → browser opened; same line without `--open` → no browser |
| mutation runs (4 scenarios) | 2, 1, 1, 1 expected failures respectively; all reached |
| structural diff vs `HEAD` | fences 34→34, headings 23→23, anchors 0→0, links 5→5 |
| `git status --short` | `M CLAUDE.md`, `M README.md`, `M tests/test_docs.py`, `M zion.py` — nothing else |

The ~67 `ResourceWarning: unclosed file` in the full run are pre-existing (§8.1 of
`REPO_PROFILE.md`) and unchanged. Nothing held port 8931 during these runs.

## 8. Uncertain / out of scope

1. **The flag check is `serve`-scoped, and that is a real gap.** Extending it to every documented
   command was attempted and rejected: a flag's *value* sits on the same line, so probing
   `--compare v1.2` or `--district-depth N` fails on the value (a revision the tree lacks, `N` not
   an integer) and says nothing about the spelling. Nine such false rejections came back. Fixing
   it properly needs value-type-aware probing per subcommand — a separate item, not this one.
2. **`CLAUDE.md` was not in the item's "Area / files".** I fixed it because it carried the same
   false claim; if the orchestrator would rather keep the item to `README.md` + `zion.py`, that
   hunk (`CLAUDE.md:16`, 1 line) is separable and one test still covers it.
3. **`FEATURES.md` cites `zion.py:7` for the docstring; the line is `zion.py:6`** in this
   revision. I edited the `serve` line of the docstring, which is unambiguously the intended one.
4. **Not verified:** that a *real* GUI browser window appears (observation was via the standard
   `BROWSER` hook, which is what `webbrowser.open` calls); behaviour on Windows/Linux, where the
   hook resolves differently; and the rendered GitHub page (no fence, heading or anchor moved, so
   the rendering is structurally unchanged).
5. Temp artifacts (throwaway repo, city, cache entry, repo copies for mutation testing) were
   removed. `~/.cache/zion/repo-75e3867b85` — created by the verbatim-README run — was deleted too.