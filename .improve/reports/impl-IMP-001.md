# IMP-001 — Never inline the contents of a symlink target into the published city

**Status:** implemented, uncommitted (no commit, no push — as instructed).
**Branch:** `improve/auto-20261002` · **Base:** `9f6895d`
**Date:** 2026-10-02 · **Attempt:** 2 of a maximum 3 (attempt 1 did most of the work; this
attempt closes the verifier's I2–I5)

---

## 1. The rule, stated once

> **A path that crosses a symlink is enumerated and drawn as a building, and never
> read.** "Crosses a symlink" means *any* component between the repository root and the
> file is a symlink — the file itself, or a directory above it. Such a path is
> non-source with **no size at all**: not its text, not its line count, not its floors,
> not an `f/<id>.src` payload, and not even the byte count of the link, which is the
> length of a path that may sit anywhere on the machine that built the city.

Three properties, and why each one:

1. **Drawn, not dropped.** A tracked link has a path, a plot and a history. A repository
   that tracks one and loses its building is the silent gap this codebase argues against
   everywhere else.
2. **Any depth, not the final component.** Reading `sub/leak.py` reads it *through*
   `sub`. A check of the file's own name cannot see that; it is not a stronger check, it
   is a different and weaker one. See §3 for the defect this leaves open.
3. **Zero size, not `lstat`.** `lstat(root/sub/leak.py)` still resolves every directory
   above it, so `lstat` on the final component reports the *target's* byte length
   whenever the link is a parent. Zero is the only number that discloses nothing, and it
   removes the argument that "height is never bytes-on-disk" has been read as violated
   for these records.

Enforcement is structural and centralised: `walk._link_in_path` asks the question of
**every** component, in one place, and every other reader of a classified path either
inherits the answer (`FileEntry.is_symlink` → `FileMetrics.is_symlink`) or asks the same
helper (`walk.crosses_symlink`). Nothing anywhere re-asks the filesystem about a
component of a path the walker has already classified.

| Question | Asked by | Answer |
|---|---|---|
| Does this path cross a link? | `walk._classify` → `walk._link_in_path` (`walk.py:170-197`) | sets `FileEntry.is_symlink`, `size = 0`, `is_binary = True` |
| Same question, for a fixed path | `walk.crosses_symlink(root, rel)` (`walk.py:200-210`) | used by `emit._readme_purpose`, `architecture.load_rules`, `owners.load_codeowners` |
| Same question, for a walked record | `FileMetrics.is_symlink` (`metrics.py:460-465`) | `deps._manifests`, `architecture._read`, `emit._floor_payload`, `metrics._note_symlinks`, `report.build_report` |

## 2. Files changed

| File | What |
|---|---|
| `analyzer/walk.py` | Module docstring states the rule at any depth. `_link_in_path` (new, memoised per absolute path) + `crosses_symlink` (the exported form). `_classify` asks it instead of `os.path.islink`, and reports **0** bytes for a path that crosses a link. `FileEntry.is_symlink` documents the wider meaning. `_walk` passes one shared `link_cache`. |
| `analyzer/history.py` | `analyze_revision` passes one shared `link_cache` to its `_classify` calls (`--compare` path; it extracts a `git archive` tree, which preserves links). |
| `analyzer/metrics.py` | `FileMetrics.is_symlink` (append-only dataclass field, default `False`); copied from the entry; `_note_symlinks` writes the single note. |
| `analyzer/emit.py` | `_readme_purpose` asks `crosses_symlink`; `_floor_payload` emits `"symlink": true` for such a record only. |
| `analyzer/architecture.py` | `load_rules` and `_read` treat a path behind a link as absent / empty. |
| `analyzer/deps.py` | `_manifests` skips a manifest reached through a link. |
| `analyzer/owners.py` | `load_codeowners` asks `crosses_symlink` — `.github/CODEOWNERS` is one directory deep, so the final-component test was the wrong question there too. |
| `analyzer/report.py` | `"symlinks"` key and a `## Symlinks` section naming each path, in the one artifact that writes repository paths in the clear. |
| `viewer/js/detail.js` | **New (I4).** `renderBuilding` reads the `symlink` key it is handed and renders a `Behind a symlink` section, so the flag is no longer write-only. |
| `tests/test_walk.py` | `SymlinkSourceTests`, 5 → 12 tests (§5). |
| `README.md`, `CLAUDE.md` | The rule, including the any-depth part and the zero-size part. |

`.improve/STATE.md` is modified in `git status`; that edit is the coordinator's.

## 3. I2 — the parent-directory case (BLOCKING, closed)

### What was wrong

Attempt 1 asked `os.path.islink(root/rel)`, which is False when a **parent** of `rel` is
the link. The verifier reproduced it: a repo tracking `a/b.py`, whose working tree has
`a -> /outside/dir`, produced an `f/2.src` containing the outside file's text. Git's
tree model cannot *store* that shape (`a` and `a/b.py` are mutually exclusive in the
index), so it needs a tampered or half-restored checkout — a weaker threat model than
"build any repo you are pointed at". That is no defence: the item's promise is
"never inline the contents of a symlink target", and a case-by-case argument is not a
guarantee.

### What replaced it

`_link_in_path` walks every component of `rel` from the root down and returns True at
the first one that is a link — so the answer does not depend on *where* in the path the
link sits. A component that is not a plain name (`.`, `..`) fails closed for the same
reason: a path this walker cannot account for inside the root is not content it is
willing to publish. That last clause is what makes the guarantee total rather than
best-effort — `a/../../etc/passwd` is refused for the same reason a link is, without a
`realpath` call per file.

Cost: one `islink` per component, memoised by absolute path across the whole walk
(a repository has far fewer directories than paths). Measured on this repository,
122 files: **0.407 s → 0.496 s**. The walk is a small part of a ~5 s build.

### Proof

The verifier's own scratch repo, `$W/repo-parent` (`a -> $W/outside3`, `a/b.py`
tracked), built three ways. Marker `AKIA-PARENTLINK-5B7F-OUTSIDE`:

```
$ grep -rlF -e "$MARK" -e "$TGT"   plain  single-file  encrypt
HITS=[]                           HITS=[]  HITS=[]      HITS=[]
$ grep -c "module.py" out-enc/city.json
0
```

`f/3.json` for `a/b.py` is `{"binary": true, "bytes": 0, "srcBytes": 0, "symlink":
true}` and `f/3.src` is 0 bytes; before the fix the same file was
`{"loc": 2, "srcBytes": 27, ...}` and `f/3.src` held the outside text. `grep -rlF "$W"`
over all three outputs — the target's absolute path — is empty everywhere.

## 4. I3 — the `lstat` size (closed: zeroed)

Attempt 1 shipped `os.lstat(abspath).st_size`, which is the length of the target text
(~84 bytes for an absolute path) and reached plaintext `city.json`, `f/<id>.json`'s
`bytes`, and the monument height via `log2(size)`. Worse than the verifier recorded:
`lstat` on the *final* component still resolves every directory above it, so with the
parent case open the number was the **outside file's** size.

**Resolved by zeroing.** A path that crosses a link now reports `size = 0` and no
filesystem question is asked of it at all — `getsize`, `lstat` and `open` are all
skipped, which is also why a *dangling* link no longer needs the `lstat` trick to
survive the walk (§6). Consequences checked rather than assumed:

- `math.log2(max(2, entry.size))` in the monument branch: safe at 0.
- `footprint_for`: `max(0, size)` and a `physical_lines > 0` guard; safe at 0.
- `total_bytes` no longer counts a handful of bytes that were never the repository's.
- The **height invariant is now unambiguous**: no record's height is derived from a byte
  count obtained through a link, because there is no such byte count.

`walk.total_bytes`, `manifest.stats.bytes` and the "heaviest file is N% of this
repository's bytes" note therefore change for a repository that tracks links. That is
the intended direction — the city's byte story stays this repository's — and it is 0 for
every other path, which §7 measures.

## 5. I4 — the write-only `symlink` key (closed: consumed)

`grep -rn symlink viewer/` returned nothing: Python emitted a field no JS read. It is
now read. `viewer/js/detail.js::renderBuilding` already fetched `f/<id>.json` for the
floor list, so the consumer is five lines inside that existing `try`, and it renders a
heading and a paragraph rather than a bare flag. No schema, index column or flag bit
changes (`INDEX_COLUMNS`/`FLAG_*` are append-only and bit 31 is reserved).

Rendered, in chromium against the parent-link city, over `viewer/detail.html?b=<id>`:

```
building 1 (the link itself):          behind-a-symlink = True  | floor rows = 0
building 3 (the path behind the link): behind-a-symlink = True  | floor rows = 0
building 2 (an ordinary file):         behind-a-symlink = False | floor rows = 1
console errors: []   page errors: []
```

`node tools/verify_city.mjs` on the full city: **15 states, 0 red, 153/153 self-test,
0 console errors, 0 page errors.** `tests/test_walk.py` asserts `detail.symlink` and the
heading are present in `viewer/js/detail.js`, so the flag cannot quietly become
write-only again.

## 6. I5 — the three untested behaviour changes (all covered)

Identified from `git diff` and the verifier's §I5. Each now has a test that fails if a
future edit to `_classify` reintroduces it silently.

| # | Behaviour | Test |
|---|---|---|
| 1 | A **dangling** symlink is now a building. `getsize` used to raise on a link with no target and `_classify` returned `None`, so the walk dropped a path the repository tracks. | `test_a_dangling_link_is_still_drawn` — a link to a never-created target is enumerated, `is_symlink`, `is_binary`, `size == 0`, and `os.path.exists(entry.abs)` is False. |
| 2 | A link is excluded from the **code-health population**, because `is_binary` is the existing vocabulary for "a building with no source to read" and `health._is_code` excludes those. | `test_a_link_is_outside_the_code_population` — `_is_code` is True for `alpha/main.py` and False for the link, and the link appears in none of `health.review`'s ranked lists. |
| 3 | The `--include-noise` **disk walk still drops links** while the git walk draws them. `_disk_walk` has always skipped them and this change did not touch it, but the two enumerations now visibly disagree. | `test_the_raw_disk_walk_still_drops_links_where_git_draws_them` — pinned as the current answer, deliberately, so a future fix to either side has to come here first. |

Two more behaviour changes the diff introduces are covered by the parent-case tests
rather than separately: a path behind a link is non-source with no size (§3), and the
note's population is "paths that cross a link", not "tracked symlinks".

## 7. Commands run, with results

| Command | Result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_walk.py' -v` | **`Ran 19 tests … OK`** (3.8 s) — 7 pre-existing `WalkerTests` + 12 `SymlinkSourceTests` |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **`Ran 470 tests … OK`** (125 s). Grew from 463 by exactly the 7 tests added here. The ~67 pre-existing `ResourceWarning: unclosed file` lines are unchanged |
| `python3 zion.py selftest --check` | **exit 0** — 157 distinct / 200 call sites, 153/153 plain, 161/161 encrypted, 8 documentation claims `ok`, no stale number |
| `python3 zion.py build . -o .improve/artifacts/verify-imp001` | **exit 0** — 122 buildings, 21 districts, 5.1 MB source, 8.6 MB city, 4.97 s |
| `node tools/verify_city.mjs --city .improve/artifacts/verify-imp001 --budget 20000` | **15 states, 0 red, 153/153 self-test, 0 console errors, 0 page errors** |
| `node tools/verify_city.mjs --city <parent-link city>` | 1 red state, 7 self-test reds, **0 console, 0 page** errors — byte-for-byte the same reds the **pre-change** analyzer produces on the same toy repo (verified), i.e. the repo's own, not this change's |
| `python3 zion.py report . --format md` | exit 0, renders. (The REPO_PROFILE line `report . -f markdown` is not a valid flag; the flag is `--format md`.) |

### 7.1 The new tests against the pre-change code

```
$ W=/tmp/kilo/imp001-old; git archive HEAD | tar -x -C $W
$ cp tests/test_walk.py $W/tests/ && (cd $W && python3 -m unittest discover -s tests -p 'test_walk.py')
Ran 19 tests — FAILED (failures=5, errors=5)
```

**10 of the 12 do not pass against `HEAD`**, and the headline is the leak this attempt
was for:

```
FAIL: test_the_text_behind_a_linked_directory_is_in_no_emitted_payload
  AssertionError: b'SECRET_TOKEN=AKIA-ZION-LINKED-DIRECTORY' unexpectedly found in
  b"def hijacked():\n    return 'SECRET_TOKEN=AKIA-ZION-LINKED-DIRECTORY'\n"
  : a linked parent directory: 11.src leaks b'SECRET_TOKEN=AKIA-ZION-LINKED-DIRECTORY'

FAIL: test_the_targets_text_is_in_no_emitted_payload
  AssertionError: ... : a tracked link: 1.src leaks b'SECRET_TOKEN=AKIA-ZION-LINKED-TARGET'
```

`crosses_symlink` is imported inside the one test that needs it, not at module scope, so
this file still *loads* against a tree without the rule — otherwise every test in it
would error on an `ImportError` and prove nothing.

Two of the 12 pass on `HEAD`, both deliberately:
`test_a_locked_city_keeps_the_link_name_out_of_plaintext` (under `--encrypt` the leaked
`.src` is inside `f/*`, so the sentinel was never plaintext to begin with — it is a
plaintext-invariant guard with a non-vacuity probe, not a regression test) and
`test_the_raw_disk_walk_still_drops_links_where_git_draws_them` (the disk walk always
dropped links; this pins the current answer rather than fixing it).

### 7.2 A repository with no symlinks is byte-identical before and after

A symlink-free repo, built by the `git archive HEAD` tree and by the working tree into
the **same repo path**:

```
FILE SETS IDENTICAL
Files .../city.json differ
Files .../js/detail.js differ          <- the I4 consumer, and nothing else
city.json equal after dropping generated/stages: True
```

Every `f/*.src`, `f/*.json`, `d/*.json`, `index.json`, `strings.bin`, `ext.bin`,
`census.json`, `summary.json`, `index.html`, every `js/`, `css/` and `vendor/` asset is
byte-identical. `city.json`'s only differences are `meta.generated` and the stage
timings. This repository tracks 0 symlinks, so no `symlink` key appears anywhere in
`.improve/artifacts/verify-imp001`.

### 7.3 Both leaks, three ways

| Case | marker in any emitted `.src` / `.json` / `.bin` | target's absolute path anywhere |
|---|---|---|
| tracked link → file outside | `HITS=[]` (plain, `--single-file`, `--encrypt`) | `HITS=[]` |
| tracked path behind a linked directory | `HITS=[]` (plain, `--single-file`, `--encrypt`) | `HITS=[]` |

`grep -rlF` was run over the whole output tree in each case, `city.json` included. Under
`--encrypt`, `grep -c module.py out-enc/city.json` is `0`: the plaintext half of a locked
city still names nothing behind a link.

## 8. Preserved

- **Stdlib only** — no new runtime import anywhere; the only new import is
  `from .walk import crosses_symlink` between existing analyzer modules.
- **Python 3.9** — the local interpreter *is* 3.9.6 and the full suite runs on it. No
  `match`, no `X | Y` in a runtime-evaluated position, no `tomllib`.
- **`from __future__ import annotations`** — kept in every file touched; no new module.
- **`city.json` stays plaintext-safe under `--encrypt`** — the note names no path (see
  §9), `LockedNoteTests` walks every emitted file of an encrypted city and is green, and
  §7.3's `grep -c module.py out-enc/city.json → 0` confirms it end to end.
- **Height is logical source lines, never bytes-on-disk** — no height formula was touched,
  and after I3 no record behind a link has a byte count to derive one from (§4).
- **The analyzer never writes into the analyzed repo** — unchanged; all output went to
  `-o` under `.improve/artifacts/` and to `/tmp`.
- **`INDEX_COLUMNS` / `FLAG_*` / `SIGNALS` append-only** — none of the three tables is
  touched. `FileMetrics.is_symlink` is a dataclass field with a default, added at the end
  of the "own facts" block before the defaulted time-signal block; both construction sites
  use keywords and nothing calls `dataclasses.asdict`.

## 9. The one acceptance criterion that is not met in its letter

AC3 asks for "a `flags.notes` line **names** the skipped symlink". That is not done,
because it cannot be done without breaking a rule that outranks the item
(`CLAUDE.md:359-362`, `analyzer/architecture.py:122-128`, and the standing
`tests/test_architecture.py::LockedNoteTests`): `manifest.flags.notes` is a plaintext
list of strings in `city.json` in **every** build, encrypted or not, and
`viewer/js/main.js::disabledReason` reads it as strings, so it cannot be interned
without a viewer change and a format break. A repository filename published from a locked
city is this item's defect one field over.

This deviation is unchanged from attempt 1 and the verifier accepted it (§2 of
`verify-IMP-001.md`). What it resolved to, restated:

- one note naming the **count**, the **reason** and **where the names are**, with no path
  of its own (asserted by the test, including that it names neither the link nor its
  target);
- the names in `zion report`, which already writes repository paths in the clear
  (`report["symlinks"]` + a `## Symlinks` section);
- the identification in `f/<id>.json`'s `"symlink": true`, beside the interned path and
  inside `--encrypt`'s scope — **now actually read** by `viewer/js/detail.js` (§5).

The word "names" in AC3 still wants a code change rather than a text change, and that
change belongs in `manifest.flags.notes` (intern the note, teach `disabledReason` to
resolve it), not in this item. Recommended follow-up: amend AC3's wording and flip the
status — verifier §8-I1. **I did not edit `.improve/FEATURES.md`**; the backlog is not
mine to amend.

## 10. Still uncertain

1. **The `--include-noise` asymmetry is left in place.** The git walk draws links, the
   disk walk drops them, so `--include-noise` on a repo with links yields a different
   building set than the default. Both answers are safe (dropping leaks nothing; drawing
   reads nothing). Making them agree is a behaviour change to the ruins population and
   outside this item, so it is pinned as the current answer instead.
2. **`is_binary` for a path behind a link** keeps it out of every code-health
   population, so a repository whose code is mostly links reports fewer code files and
   fewer rankings. That is what "non-source" costs and it is the pre-existing vocabulary
   rather than a new flag, but it is a real trade, now with a test naming it.
3. **The parent-directory case still needs a tampered checkout** to arise, because git's
   tree model cannot store it. The rule does not depend on that being true — that is the
   point of §1 — but the *test* cannot produce the shape through `git` alone, so it
   reproduces it the way a half-restored checkout would.
4. **`report["symlinks"]` keeps its name** although the population is now "paths that
   cross a link", which for the parent case is not itself a tracked symlink. Renaming it
   would churn a key added by the same uncommitted change; the section's prose is
   accurate instead.
5. **Nothing in this item touches the other paths into `read_text`.** The reader inventory
   was re-derived and every `open(`/`read_text(`/`.abspath` in `analyzer/` is now behind
   an `is_binary`/`is_symlink` guard or is not a repository read, but that is an
   enumeration done by reading, not a machine check. A test that greps the analyzer for
   unguarded repository reads would keep it honest; that is a new item, not this one.

## 11. Interaction with other backlog items (not implemented here)

- **IMP-024 (secret-shaped filenames excluded from `.src`)** is partly redundant for the
  symlink case and still needed for the direct one: a real tracked `id_rsa` is not behind
  a link and this change does nothing for it. It should read `record.is_symlink` as a
  *sibling* condition; note that a link is already `is_binary`, so `_includes_source` is
  False for it either way and a filename-keyed implementation must not re-include
  non-source records.
- **IMP-025 (exclude the output directory from the walk)** is orthogonal and composes.
- Neither item was touched, and nothing outside IMP-001's scope changed behaviour — the
  A/B in §7.2 is the evidence.

## 12. Artifacts

Written by this attempt, all outside the repository except the two reports and the
sanctioned city: `/tmp/kilo/imp001-old` (`git archive HEAD`), `/tmp/kilo/imp001-ab`
(clean-repo A/B), `/tmp/kilo/repro-parent`, `/tmp/kilo/repro-link`, `/tmp/kilo/shots-*`,
and `.improve/artifacts/verify-imp001`. Nothing was written into the analyzed repository,
and nothing was committed or pushed.
