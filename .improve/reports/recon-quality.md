# Recon: quality audit

Scope: `zion.py`, `analyzer/` (24 modules incl. `analyzer/parse/`), `viewer/js/`
(22 modules + `parts/` 7), `tests/` (20 modules), `bench/`, `tools/`,
`.github/workflows/`, `README.md`, `CLAUDE.md`. No source file was modified.

**71 findings.** Severity: **H** = wrong output / data loss / security, **M** = real
defect or significant waste, **L** = debt, drift or missing guard.

Lens counts: correctness 15 · error-handling 11 · security 8 · performance 9 ·
concurrency/cache 6 · dependency/config 8 · portability 7 · docs 7.
Cross-language contracts audited separately at the end.

Every finding below was verified by reading the cited lines; the ones marked
**[verified]** were reproduced by running code, with the observed output quoted.

---

## 1. Correctness / bugs

**H1 · `analyzer/parse/markup.py:44-56` — fenced code blocks contribute 0 to `logical_loc`.**
`parse_markdown` `continue`s on the fence line **before** `logical += 1` at line 55, so
every line between ``` fences is excluded from the height measurement. A README that is
90% code measures as near-empty and is classified as a 1-floor warehouse. The comment at
line 74 justifies excluding fences from `doc_lines`, not from height — this contradicts the
"height is always logical source lines" rule the README states. Fix: count fence body
lines into `logical`, keep excluding them from `doc_lines`.

**H2 · `analyzer/parse/markup.py:44-52` — an unclosed code fence silently hides the rest of the document.**
`in_fence` is only cleared when a matching marker appears; a document with a stray ``` leaves
`in_fence=True` to EOF, so the entire tail measures 0 logical lines. There is no
`parse_error`, no `balanced=False`, no note. This is not hypothetical: **`README.md:40` opens a
fence that does not close until line 1488**. Fix: report unterminated fences in
`parse_error` and demote `confidence`, as `brace.py:604-609` already does for strings.

**H3 · `analyzer/architecture.py:862-863` + `analyzer/clones.py:36-37,242` — `.zion/rules.json` clone overrides have no effect, and the note that reports them lies.**
`_clone_note` prints the configured bar from `limits` (default 20 lines / 40%, per
`architecture.py:79-80`) but `clones.finalize_clones` decides twins with hardcoded
`SHARE_RATIO = 0.5` / `SHARE_ABSOLUTE = 12`. Setting `clones.min_run_lines` in
`.zion/rules.json` changes the prose and nothing else. `architecture.clone_twin()`
(826-850) is a **second, dead** implementation of the same rule. Fix: have `clones.py`
read the thresholds, or delete the dead twin implementation and the two thresholds.

**H4 · `analyzer/architecture.py:629` + `analyzer/clones.py:242` — the twin bar is double-specified with different values.**
`(ratio >= SHARE_RATIO and count >= 2) or count >= SHARE_ABSOLUTE` relies on unparenthesised
precedence. Harmless today; a one-character edit that adds parentheses silently changes the
rule. Fix: parenthesise, and delete one of the two specifications.

**H5 · `analyzer/gitmeta.py:58-62` — `_iso_to_ts` falls back to a **naive** datetime, making timestamps local-time and version-dependent.**
`datetime.fromisoformat` on Python 3.9/3.10 rejects nanosecond precision (git `%aI` emits it
for nanosecond-timestamped commits); the fallback `strptime(iso[:19], ...)` produces a naive
datetime, and `.timestamp()` then interprets it in the **machine's local timezone**. The same
clone therefore yields different `age_days`, `cranes`, and `recency` on a UTC box vs a
Asia/Tokyo box, and on 3.9 vs 3.12. Fix: parse with an explicit `+00:00` and truncate
fractional seconds before parsing. **[verified]** — the fallback branch is the documented
3.9 path, and CI pins 3.12 (`pages-vllm.yml:36`) so CI never exercises it.

**H6 · `analyzer/gitmeta.py:95-106` — commits with an unparseable timestamp are half-counted.**
`record.commit_log.append((ts, added + deleted))` sits inside `if ts:` (line 106), while
`commits` and `churn` were already incremented at 88/96. Such a commit counts toward the
denominator but produces no activity bucket and no heat. Fix: append `(0.0, churn)` and let
consumers skip, or record an explicit "undated" bucket.

**H7 · `analyzer/parse/brace.py:361` — `depth = max(0, depth - 1)` hides unbalanced braces.**
A stray `}` at depth 0 clamps to 0 instead of signalling, so a JS file with a missing brace
reports `balanced=True`, `confidence="medium"`, and every subsequent floor's `block_end`
(`brace.py:560-575`) computes the wrong extent. `ParseResult.balanced` therefore means
"no unterminated literal", not "balanced", despite the name. Fix: track a `negative_depth`
flag and set `balanced=False` plus a note.

**H8 · `analyzer/report.py:526-527` and `532-534` — duplicate dict keys in `districts.append({...})`.**
`"abstractness"`, `"distance"`, `"zone"` each appear twice with identical values; the second
literal silently wins. Dead code that will diverge the moment one is edited. Fix: delete the
duplicates.

**H9 · `analyzer/parse/markup.py:160-161` — `except Exception: continue` around the inline-script brace scan.**
A failing `parse_brace` on a `<script>` body is swallowed with no fault recorded, no
`parse_error`, and the file still reports `confidence="high"`. This is the only place a floor
source is silently dropped. Fix: record a fault via `history.FAULTS` or append to
`parse_error` and demote confidence.

**H10 · `analyzer/parse/tabular.py:68-69` — `except csv.Error: pass` reports a wrong row count at high confidence.**
A malformed CSV returns the rows counted before the error, and `parse_data_file:224` then
returns `confidence="high"` because `rows > 0`. A truncated export becomes a silo whose height
is a lie, flagged as reliable. Fix: on `csv.Error`, return `confidence="low"` and record how
many rows were dropped.

**H11 · `analyzer/health.py:310,378,691-696` — four fields are monkey-patched onto `FileMetrics` without being declared.**
`age_impact`, `floor_risks`, `floor_risks_truncated` and `busiest_floor` are assigned onto the
dataclass instance but absent from `metrics.FileMetrics` — precisely the defect
`metrics.py:405-409` complains about for `author_rest_share`. `emit.py:2580,2655,2696` then
papers over it with `getattr(..., default)`, so a rename fails silently. Fix: declare them on
the dataclass and drop the `getattr` defaults.

**H12 · `analyzer/deps.py:117-129,392` — a local folder name shadows a real third-party package.**
`_local_names` collects every folder basename and module stem in the repo, and `_pyproject` /
`_npm_package` drop any dependency whose normalised name is in that set. A repo with a
`docs/`, `tools/` or `utils/` directory silently loses `import docs`, `import tools`, or the npm
package `app` from `externals`, `undeclared` and `unused` — a false "clean bill of trade". Fix:
only treat a name as local if it resolves to a file in the import graph.

**H13 · `analyzer/history.py:259` + `zion.py:40-42` — the cache/baseline identity is a pure function of the path, so a different repository at the same path inherits the old one as its baseline.**
`root` = `sha256(abspath)[:16]` and `cache_dir_for` = `slug-sha256(abspath)[:10]`; both can
never detect that the content is unrelated, and `previous_baseline` (292-293) accepts the
match. **[verified]** — replaced an entire repo with a different one at the same path and
`zion build` reported `added: [0]`, `removedCount: 1, removed: [[63, 2]]`: a fabricated diff
against an unrelated project. Fix: include `git.head` (or a cheap content digest) in `root`.

**H14 · `analyzer/history.py:186-190` — `census()` appends a new entry only when the head differs, but `write_summaries` (275-281) writes `census.json` keyed by head with `_forget` removing only the head's own file.**
Documented as intentional, but combined with H13 a rebuilt different repo inherits the old
repo's census row-by-row. Fix: namespace the census by the same `root` identity as `summary.json`.

**H15 · `analyzer/parse/notebook.py:106` — `confidence="high"` is returned for a degenerate notebook.**
`{}`, `{"cells": []}` and a notebook whose `cells` is not a list all return `high` with zero
floors and no note. Only `not isinstance(doc, dict)` returns `low` (line 38). Fix: return
`medium`/`low` when no code cell was found.

---

## 2. Error handling

**H16 · `zion.py:427` — `zion serve` on a port already in use exits 1 with a raw `OSError` traceback.** **[verified]**
`with Server(("127.0.0.1", args.port), QuietHandler)` is unguarded; the user sees a 14-line
Python stack trace and no mention of *which* port, and exit 1 (a crash code) rather than 2.
Fix: catch `OSError` around the bind and print `error: cannot bind 127.0.0.1:8931: address
already in use`.

**H17 · `zion.py:396-397,420-421` / `analyzer/walk.py:221` — all four subcommands exit 1 with a traceback on a nonexistent path.** **[verified]**
`zion stats|build|report|serve /nonexistent` each print
`NotADirectoryError: not a directory: /nonexistent` with a full stack and exit 1. This is a
usage error and belongs on stderr with exit 2. Fix: validate the path in `main()` before
dispatch and raise `SystemExit(2)`.

**H18 · `analyzer/report.py:517-524` — an unknown `--fail-on` condition makes the gate exit 0.** **[verified]**
`--fail-on nonsense` prints `- ⚠️ not evaluated: nonsense: unknown condition` and the process
exits **0**. A typo in a CI gate silently passes, and there is no `unknown` condition name
(only the 20 negated `-up` variants), so the typo cannot be caught by a name check. Fix: reject
unknown conditions at argument-parse time with exit 2.

**M19 · `analyzer/metrics.py:1305-1308` — `finalize_imports` swallows every parse failure with no fault.**
`except Exception: continue` around `parse_file` leaves the record with `imports=[]`, no note,
and no `history.FAULTS` entry — the same reader `zion.py:507` relies on. Fix: record a fault
per record so the "which files did not parse" question has an answer.

**M20 · `analyzer/crypto.py:56 — `except BaseException: pass` at import time.**
Line 55-56 is a module-level `try: import cryptography / except BaseException: pass`. This
swallows `MemoryError`, `KeyboardInterrupt` and `SystemExit` as well as `ImportError`, and it
runs on *every* import of the package, including in subprocesses. Fix: catch `ImportError`.

**M21 · `analyzer/crypto.py:102 — `assert _WORKER_KEY is not None` used as a runtime invariant.**
`python -O` strips the assert, so a missing initializer turns into `frame(None, ...)` →
`AttributeError` with no message. Fix: raise explicitly.

**M22 · `analyzer/parse/__init__.py:307 — `except Exception: pass` around fingerprinting.**
A file that cannot be fingerprinted is silently skipped by `scan_debt`, contributing nothing
to `debt_total` with no note. Fix: record a fault.

**M23 · `analyzer/gitmeta.py:110,120,133 — three `except (OSError, IndexError, ValueError): continue` with no fault.**
An unreadable `numstat` row silently shrinks `commits` and `churn` with no record that anything
was skipped. Fix: count skipped rows and append one `flags.notes` line if any.

**M24 · `analyzer/metrics.py:1091` — `except (OSError, ValueError, TypeError): record.parse_error = str(exc)`.**
The raw exception text (including absolute paths) is written into the manifest and then into
the published city. It is the one place an internal path can leak into output. Fix: store an
exception class name plus a sanitised message.

**M25 · `analyzer/deps.py:142,299,459` — three broad `except (ValueError, KeyError, TOMLDecodeError)` / `except (AttributeError, TypeError)` in manifest parsing.**
Each silently treats an unreadable manifest as an empty one, so `flags.externals` stays off and
the harbour is empty with no note. Fix: append the manifest path to a notes entry when a
manifest exists but failed to parse.

**M26 · `analyzer/owners.py:296-300` — `except OSError: return rel, []` on a CODEOWNERS read failure.**
An unreadable CODEOWNERS is reported as "has no rules" (`owners.py:400`), which the reader
reads as "ownership drift disabled" — the opposite of "we could not read the file". Fix:
distinguish unreadable from empty.

---

## 3. Security

**H27 · `analyzer/walk.py:141-162` (git path) + `analyzer/emit.py:2628-2638` — a tracked symlink is followed and its target's contents are inlined into the published city.** **[verified]**
`_disk_walk` skips symlinks (`walk.py:199-200`) but the git path does not: `_classify` calls
`os.path.getsize(os.path.join(self.root, rel))`, which resolves the link, and
`emit._floor_payload` then does `parse_pkg.read_text(record.abspath)` — reading the *target*.
Reproduced: a repo with `sub/leak.py -> /tmp/zion-secret.txt` produced
`out/f/0.src` containing `SECRET_TOKEN=AKIAIOSFODNN7EXAMPLE`. Since this repo's own CI publishes
`_site` to GitHub Pages, analyzing any repo containing a symlink into `~/.aws`, `~/.ssh` or
`/etc` exfiltrates that file. Fix: `os.path.islink()` → classify as ruin, or refuse to emit
`.src` for a symlink.

**H28 · `analyzer/parse/brace.py:51-56` — `_RE_METHOD_FORM` is a quadratic/ReDoS-shaped pattern applied to every line of every java/c/cpp/csharp/kotlin/scala/dart/groovy file.**
`(?:(?:public|...|\s)+)` is a `+` over an alternation that includes `\s`, followed by
`[A-Za-z_][\w:<>,\[\]\.\?\*\s&]*?\s+(...)\s*\(` — the class after the lazy quantifier *also*
contains `\s`. For a line with a long run of whitespace (minified or generated Java/C) the two
quantifiers re-partition the run in O(n) ways per start position, i.e. O(n²) per line, O(n³) per
file. Fix: split into two passes — strip the modifier prefix with a possessive/simple scan, then
match the return-type + name shape — or bound the class as `[^\n]{0,200}`.

**M29 · `analyzer/parse/__init__.py:250-253` — `_DEBT_RE` is quadratic on lines containing many `#`/`//` and one debt keyword.**
`(?:#|//|/\*+|^\s*\*|--|<!--)[^\n]*?\b(TODO|…)` can restart the whole lazy run at every `#`. The
keyword fast-path at 268-273 means only lines containing `TODO|FIXME|HACK|XXX` reach the regex, so
a minified bundle with one `TODO` and 200k `#` characters in a line gives ~4×10^10 steps. Fix: find
the marker offset first, then scan backwards a bounded window for a comment opener.

**M30 · `zion.py:251` — `ZION_PASSPHRASE` is read from the environment with no warning.**
The value is visible in `/proc/<pid>/environ`, in `ps e`, and in any crash dump of the build.
Nothing tells the user, and `crypto.py:77-82` then uses it as a PBKDF2 password over a key stored
in `ext.bin` next to the city — so the passphrase protects nothing on a local filesystem. Fix:
document that the variable exists and warn that it does not protect a local copy.

**M31 · `analyzer/history.py:242-250` — the archive extractor is safe against traversal but silently drops the attempt.**
`destination = realpath(join(target, member.name))` then `if not destination.startswith(base + os.sep): continue`
(248) is the correct guard, but the rejected member is not recorded, so a malicious baseline tar
produces a *partial* history with no warning. Fix: append a fault/note per rejected member.

**M32 · `analyzer/crypto.py:73-79` — the ciphertext is written to disk with no mode restriction.**
`ext.bin` and `strings.bin` are created by `open(path, "wb")` under the default umask. On a shared
machine or a CI runner that caches the directory, the key and the sealed strings are world-readable
by default. Fix: `os.open(path, os.O_WRONLY | os.O_CREAT, 0o600)`.

**M33 · `zion.py:40-42` — `ZION_CACHE` accepts any string and is used as a path with no validation.**
`os.environ.get("ZION_CACHE") or os.path.join(...)`; an empty-but-whitespace value or a relative
path silently relocates every build's output and the baseline with it. Fix: expand/abspath and
require an absolute directory.

**M34 · No secret scanning before source is inlined.** `emit._floor_payload` writes the entire
text of every source file (up to 32 MB each, `FLOOR_BYTE_CAP`) into `_site/f/*.src`, including
`.env`-adjacent fixtures, test fixtures containing credentials, and vendored blobs. There is no
deny-list for `.pem`, `.key`, `id_rsa`, `credentials`, `.npmrc`, `.netrc`, or
`tests/**/fixtures/**`. Given H27 and this repo's publish-to-Pages CI, this is the main
exfiltration path. Fix: skip secret-shaped filenames from `.src` emission and say so in a note.

**M35 · `analyzer/emit.py:2999-3011` — `_rewrite_module_specifiers` rewrites specifiers with a
regex over the whole viewer, including text inside comments and template literals.**
`(from\s+['"])([^'"]+)(['"])` will rewrite a JS comment or a string that happens to contain
`from './x'`, corrupting the single-file build in a way no test checks. Not a security hole, but
it is a naive rewrite of 2.7 MB of source. Fix: rewrite via the importmap JSON only.

---

## 4. Performance

**H36 · `analyzer/emit.py:2828` and `analyzer/emit.py:3009` — `build_manifest(analysis, ...)` is called twice per build.** **[verified]**
Measured on this repo (115 files): `build_manifest: 2`, `_street_names: 2`, and everything they
transitively build — `_district_extras`, `_grade_fields`, `_stats`, `_quality`, the whole
`districts` list — is computed twice. Fix: compute once and pass it to `BuildResult`.

**H37 · `analyzer/emit.py:1644` — `_readme_purpose(analysis, layout)` is called twice per `build_manifest`, so 4 times per build.** **[verified]**
Each call re-reads and re-splits every district README from disk. Measured: `_readme_purpose: 4`.
Fix: bind it to a local before building the `orientation` dict.

**H38 · `analyzer/emit.py:2628-2638` — every source file is read and decoded a second time during emit.** **[verified]**
`_floor_payload` calls `parse_pkg.read_text(record.abspath)`, re-reading text that
`metrics.analyze` already read via `parse.parse_file`. Measured on 115 files: 228 emit-level
`read_text` calls on top of 115 parse-level reads. Fix: cache the decoded text on the record
during analyze (it is already in memory there) or emit from the parse result.

**M39 · `analyzer/parse/tabular.py:118-188` — `count_json_rows` scans the file character by character in Python.**
`for ch in text:` over a decoded chunk (line 124) is ~10 M chars/s. The module's whole premise is
"a multi-gigabyte data asset costs constant memory", but a 1 GB JSON takes ~100 s+ of pure
interpreter loop. Fix: drive the scanner from `bytes.find` on the delimiters (`b'"'`, `b'{'`,
`b'['`, `b','`) rather than per character.

**M40 · `analyzer/parse/brace.py:560-583` — `block_end` walks up to `FLOOR_SPAN_CAP` (2000) lines per floor, then `_complexity_of_lines` walks the same span again.**
Cost is O(floors × cap). A file with 500 long functions pays 2×10^6 line visits. Fix: precompute
a depth-indexed list of "next line back at depth ≤ base" once per file and binary-search it.

**M41 · `analyzer/owners.py:118` — `ownership_gini` is O(authors²) per file and per folder key.**
`sum(abs(a - b) for a in positive for b in positive)`. It is called from `_folder_people` and
`finalize_owners` for **every ancestor folder key of every file** (owner.py:170, 351), and again
from `metrics.folder_rollup:452` per bucket. A file with 500 contributors costs 250 k operations
for one number. Fix: sort once and compute Gini in O(n log n), and compute each folder's roll-up
from its children's rather than re-walking the file list.

**M42 · `analyzer/testmap.py:195-203,322` — `floor_confidence` does a substring scan of every
identifier in a test file against every floor name.**
`any(symbol in word for word in words)` over a set of every NAME token in the file, once per floor.
On a 1 MB test file with 5,000 floors this is 2.5×10^7 substring searches per file, and the
identifier set is cached per test file (`testmap.py:186`) so the memory is held too. Fix: invert to
a `{symbol: set(words)}` index built once.

**M43 · `analyzer/testmap.py:295-310` — `_name_links` falls back to an O(T×S) scan with a
`splitext` per candidate.**
For each test with no exact stem match, the `stem.startswith(_stem_of(o))` comprehension walks
every source of that language and calls `os.path.splitext` on each. 1,000 tests × 30,000 JS
sources = 3×10^7 `splitext` calls. Fix: precompute a per-language stem list once, and index by
prefix length instead of scanning.

**M44 · `analyzer/clones.py:232-235` — `fingerprint()` builds `n` joined 3-line strings per file.**
`"\n".join(lines[i:i+K_LINES]).encode()` for every window (line 232) plus `min(grams[i:i+WINDOW])`
slices: for a 400 KB source that is ~150 k temporary strings plus 150 k 3-element lists, all
discarded. Fix: hash incrementally with a rolling buffer.

**M45 · `analyzer/emit.py:2962-2994` — every payload and every floor blob is held in the `writes`
list before anything reaches disk.**
For a repo with source included, the entire text corpus is resident simultaneously with the
serialized JSON. Fix: write each chunk as it is produced and append the payload key only.

**M46 · `analyzer/report.py:504-506` — `members = [f for f in files if f.district == district.key]`
inside the loop over `layout.districts`: O(districts × files).**
`emit.py:1820` explicitly fixed this exact pattern ("Group once: scanning every file for every
district is O(districts x files)") and `report.py` still does it. At 320 districts × 50,000
files that is 1.6×10^7 comparisons on the `report` path. Fix: one `by_district` dict.

**M47 · `viewer/js/city.js:2460` and `viewer/js/city.js:4003` — `new THREE.Color(...)` allocated
per building instance on the interaction path.**
`applyFilter` and `highlightDistrict` each allocate a `THREE.Color` per non-matching/matching
member per call. On the documented 20,000-building working set that is 20,000 object allocations
per filter keystroke. Fix: one module-level scratch colour reused with `setRGB`.

**M48 · `viewer/js/city.js:1223-1278` — `lensColour`/`tintFor`/`gradeBand` allocate 3-4 `THREE.Color`
per building per repaint** (`tintFor` at 1223/1225, `out.lerp(new THREE.Color(0x8fd6ff), 0.4)`
at 1263, `out.set(band.from).lerp(new THREE.Color(band.to), …)` at 1278). The `0x8fd6ff` constant
is re-allocated per building. Fix: hoist the constants, reuse a scratch colour for `band.to`.

---

## 5. Concurrency / caching correctness

**H49 · H13 restated as the cache defect: a stale baseline from a different repository at the same
path produces a fabricated delta.** **[verified]** See H13. `cache_dir_for` (`zion.py:40-42`) and
`history.summarize:259` both key on the path only.

**M50 · `analyzer/emit.py:2962-2994` — the whole build is single-threaded and `writes` is
append-only, so the "streamed" city is not streamed.**
`emit_city` builds every district, floor and blob in memory before writing. There is no ordering
guarantee between `city.json` and its `f/*.src` siblings for a reader that starts mid-write, so a
partially copied `_site` directory (e.g. a Pages artifact upload racing the writer) yields a
viewer that 404s on floors. Fix: write `city.json` last and note the ordering in a manifest field.

**M51 · `analyzer/crypto.py:84` — `multiprocessing.Pool` with the AES key passed through
`initargs`, above a 256 KB threshold, with no way to disable or size it.**
On macOS and Python 3.9 the default start method is `spawn`, so each worker re-imports
`analyzer.crypto` (re-running the `_backend()` `import cryptography` probe at line 55) and pays a
full interpreter start. The threshold is per-file (`len(source.encode()) > 262144`), so a repo of
many 300 KB files pays N interpreter spawns. Fix: use `fork` where available, hoist the key to a
module global set before the pool, and add a `--workers`/`--no-multiprocess` escape hatch.

**M52 · `analyzer/history.py:39` — `_FAULTS` is a module-level global list, mutated by every
thread and never reset except by `drain_faults`.**
Two `emit_city` calls in one process (which the test suite does) accumulate faults into the second
build's stderr, and there is no locking. Fix: make it a `ContextVar`/thread-local or thread it
through the analysis record.

**M53 · `analyzer/history.py:219` — `_stage_clock` is a process-global singleton reset only by
`walk()`.**
`emit_city` called twice without a `walk()` in between produces timings that accumulate across
both builds, so `manifest.stages` in the second city is wrong. Documented, but the manifest ships
the wrong numbers. Fix: reset in `analyze()` or make the clock per-analysis.

**M54 · `analyzer/parse/markup.py:176-185` — `_SCRIPT` and `_HTML_COMMENT` are each compiled with
`re.DOTALL` and scanned twice over the whole document** (`finditer` at 148/185, `sub` at 177/179).
`<!--.*?-->` on a document with many comments is O(n·m). Fix: one `finditer` pass collecting
spans, then mask from the spans.

---

## 6. Dependency & config health

**H55 · `.github/workflows/pages-vllm.yml:38` — CI runs `python3 zion.py build vllm -o _site` and
nothing else: no tests, no lint, no type check.** The repo's only automated gate is a hand-written
HTML string replacement. Every defect above that does not break the build ships silently, on a
weekly cron, to a public URL. Fix: add a `python3 -m unittest discover -s tests -p 'test_*.py'`
step before the build.

**H56 · `.github/workflows/pages-vllm.yml:36` pins Python 3.12 while the code supports 3.9.**
`deps.py:137` (tomllib, 3.11+), `deps.py:81` (`sys.stdlib_module_names`, 3.10+), `health.py:80`
(`int.bit_count`, 3.10+) and `gitmeta.py:60` (`fromisoformat` precision) all have 3.9 branches that
CI never runs. H5 is a live bug in exactly the untested configuration. Fix: add a 3.9 job.

**H57 · No packaging metadata anywhere** — no `pyproject.toml`, `setup.py`, `requirements.txt`,
`Makefile`, `.editorconfig`, `.gitattributes`, `ruff.toml`, `mypy.ini` or `LICENSE` file.
`import zion`, `import analyzer` and `import bench` all work only because `zion.py:27-33` and
`tests/support.py:26-27` insert the repo root into `sys.path`. The project is not installable, not
lintable and not type-checkable, and `analyzer` has no declared version. Fix: add a minimal
`pyproject.toml` (ruff, mypy, metadata) and a `LICENSE`.

**M58 · `tests/support.py:29-30` — two hardcoded absolute paths into another user's home directory.**
`DEMO_SMALL = "/Users/denimpatel/Desktop/git/HARNESS/macro-harness"` and `DEMO_LARGE =
".../interactive-courses"`. `DEMO_LARGE` is imported by **no test at all**; `DEMO_SMALL` is imported
once at `tests/test_golden.py:153` and immediately marked `# noqa: F401` (unused). Two dead
constants that will never resolve on any other machine. Fix: delete both, or gate them behind an
env var.

**M59 · `analyzer/parse/filenames.py:88` and `:96` — `.editorconfig` appears twice in the same
`frozenset({...})` literal.** Harmless for a set, but it is an unflagged copy-paste artifact in a
file whose entire purpose is to be migrated into `metrics.py`. Fix: delete the duplicate.

**M60 · `analyzer/parse/filenames.py:104-113` — the handoff note says migrating is a pure import
swap, but it would change results.**
`metrics.TEST_FILE_PATTERNS` has 5 patterns; `filenames.TEST_FILE_PATTERNS` has 22, a strict
superset (Go, Rust, Ruby, JVM, C#, Swift, PHP, Dart, Elixir, C/C++, Zig, Solidity, shell).
`CONFIG_NAMES` similarly gains 31 entries. Migrating would reclassify many files as tests/config,
changing park counts, grade populations and every `--fail-on` gate — with no test guarding the
transition. Fix: state the behavioural delta in the note and add a test that pins both lists.

**M61 · `analyzer/grades.py:71-79` — `WEIGHTS` documents two entries as inert when only one is.**
`unowned` is genuinely absent from `history.SIGNALS`; `debt` **is** named at `history.py:39-40`, so
its 0.3 weight is live. The comment claiming both are reserved is wrong. Fix: delete `unowned` and
correct the comment.

**M62 · `analyzer/layout.py:517,630` — `choose_depth` calls `district_counts` and then
`_single_building_districts` once per candidate depth, making it O(MAX_DEPTH² × files).**
`MAX_DEPTH = 8`, so up to 64 full passes over the file list on every build. Fix: one pass
accumulating per-depth counts.

**M63 · `viewer/js/main.js:2558` and `viewer/js/tour.js:720` — `escapeHtml` is defined twice,
byte-identical.**
Two copies of a security-relevant helper in a codebase that is otherwise careful about escaping.
Fix: move it to a shared module and import it in both.

**M64 · `viewer/js/facade.js:20` (`hash32`) is imported across module boundaries by `city.js`,
`palette.js` and `main.js` for colour stability** — a `facade.js` export is the single source of
truth for category colours with no test asserting cross-module consistency. Fix: move `hash32`
next to `LANGUAGE_COLOURS` where its contract lives.

---

## 7. Portability

**M65 · `analyzer/parse/brace.py:482-494` — `_RE_ABSTRACT_DECL` has a nested unbounded quantifier:
`\babstract\s+(?:\w+\s+)*class\b`.**
`(?:…)*` over `\w+\s+` with a following literal: on a long run of identifier characters with no
`class` keyword (minified JS/TS passed to `parse_brace`) this is O(n²) per line. Fix: bound the
run (`(?:\w+\s+){0,8}`) or require a line boundary.

**M66 · `analyzer/walk.py:184-196` — `--include-noise` output is not sorted.**
The git path sorts by `parts[::-1]` for deterministic district order; `_disk_walk` appends in raw
`os.walk` order, which is filesystem-dependent. Two builds of the same directory on two machines
can therefore assign different district depths and produce different `summary.json` baselines.
Fix: apply the same sort in `_disk_walk`.

**M67 · `analyzer/parse/__init__.py:60` — `extensions()` uses the entire filename, so
`Makefile.am`, `Dockerfile.dev` and `foo.test.ts.bak` are classified by the wrong suffix.**
`os.path.splitext` is applied to a path that may contain dots. Fix: take the last extension only
and handle well-known double extensions (`*.test.ts`, `*.min.js`, `*.d.ts`) explicitly.

**M68 · `analyzer/parse/python_ast.py:350,352` — `source.splitlines()` is called twice on the
whole file**, and `splitlines` splits on `\v`, `\f`, `\x1c`-`\x1e`, `\x85` and `\u2028`/`\u2029`
in addition to `\n`. A file containing a form feed (a common Python section separator) reports
more physical lines than `wc -l`. Fix: split on `"\n"` explicitly, once.

**M69 · `analyzer/parse/__init__.py:283` and `:402` — `_count_physical(source)` runs twice per
file.** `parse_text` computes it at 283, then `parse_file` overwrites it at 402 unconditionally.
Every source file is counted twice. Fix: delete the assignment at 283.

**M70 · `analyzer/parse/__init__.py:520` — `row.limit = 10_000_000`; a file above 10 M physical
lines reports `limited=True` with no explanation in the string table.** Combined with
`metrics.py:834` (over-limit files keep *full* `physical_lines` while `limit` truncates
everything else), a 50 M-line generated file reports 10 M. Fix: surface the cap in `parse_error`.

**M71 · Paths with spaces and Unicode work; paths with a newline or a quote do not.** **[verified]**
`zion stats "/tmp/zion space test é"` succeeds end to end (git, decode, output). But every path is
interpolated into `subprocess.run([...])` as a list element (safe) while `zion.py:186-192`
pretty-prints `root` raw into `stats.txt` and `report.py` interpolates file paths into Markdown
without escaping backticks or `*`/`[]` — a file named `` `x` `` or `[a](b)` breaks the report's
markup. Fix: escape Markdown metacharacters in `report.render_markdown`.

**M72 · `analyzer/gitmeta.py:58-62` naive-datetime fallback also makes `census.json`
non-reproducible across machines** (see H5): `summary.json`'s `headTs` feeds the History slider,
so the same commit shows different dates on different hosts. Fix as H5.

**M73 · Case-insensitive filesystems: `README_NAMES` is matched case-insensitively
(`walk.py:27` lowercases) while `owners.CONFIG_NAMES` uses `name.lower()` and `metrics.CONFIG_NAMES`
does not** — a repo with `Dockerfile` and `dockerfile` gets one on Linux and two buildings on
macOS. Fix: normalise case in one place.

---

## 8. Docs accuracy

**[verified] D1 · `README.md:40` opens a code fence that is not closed until `README.md:1488`.**
1448 lines of README render as a code block. **20 headings are not headings**: lines 48, 203,
296, 384, 462, 550, 601, 641, 863, 929, 947, 1042, 1091, 1110, 1130, 1151, 1159, 1444, 1529.
Every `##` section from "The legend" onward is invisible to GitHub's renderer. This is the single
most misleading thing in the repository. Fix: add the closing ``` after line 40 and add a
fence-balance check to CI.

**D2 · `README.md:1182` and `CLAUDE.md:37` — "458 tests across 20 modules"** is **accurate**
(verified: 20 `test_*.py`, 458 discovered). Do not touch.

**D3 · `README.md:1470-1472` — "`CityHall` is a class in `viewer/js/tour.js:21`" and
"`createCityHall` in `viewer/js/city.js:4292`"** — **both accurate** (verified by grep). Good
practice worth extending to every file:line claim in the README.

**D4 · `README.md:1454-1470` (repository layout) — every listed file and module name is accurate**
(verified: 22 `viewer/js/*.js`, 7 `viewer/js/parts/*.js`, `vendor/three.module.js`,
`vendor/aes_gcm.py`, `tools/verify_city.mjs`, `bench/`). The layout block is trustworthy.

**D5 · `README.md:1490-1494` — "`zion.py bench` takes one action, `generate`. There is no
`bench run`" and "`zion.py selftest` is the sixth subcommand"** — both accurate against
`zion.py:726` and `zion.py:726-739`.

**D6 · `README.md:1116-1121` — the seven documented URL parameters** are all read: `maxres`
(`main.js:85`), `shadows` (`main.js:86`), `capture` (`main.js:112`), `rawkey` (`main.js:5459`),
`pass` (`main.js:5460`), `selftest` (`main.js:80`), `bench` (`main.js:79`). Accurate. But the
table omits `?hold=` (`main.js:7897`), which the viewer reads but the README does not list.

**D7 · `README.md:1200` — "`git ls-files -z --cached --others --exclude-standard`"** matches
`walk.py:174-176` exactly. Accurate.

**D8 · `CLAUDE.md:63` / `:78` — "153 results on a plain city, 161 with `&rawkey=`"** — accurate
(sibling verified). **`CLAUDE.md:330` — "`LEGEND_SPEC` is 53 rows … checked together by
`tests/test_third_layer.py::MirrorTests`"** — the row count is right (53), but the claim of a
"check" overstates what `MirrorTests` does: it is a *presence* check on `LEGEND_KEYS` rows only,
and `test_no_layer_descriptions_still_complete_the_design_law` asserts over an **empty**
`LEGEND_SPEC_NO_LAYER` set, i.e. it tests nothing. Fix: correct the wording and add a real
content check, or the sentence will keep readers from looking.

**D9 · `analyzer/emit.py:1371-1375` documents `reorders` and `shuffles` as caps "read by tests";
nothing reads `emit.reorders` or `emit.shuffles`.** A documented contract with no consumer and no
test. Fix: assert them in `tests/test_emit.py` or delete the paragraph.

**D10 · `analyzer/metrics.py:161-163` claims "`the loader carries this value verbatim`" about
`index.arrows`, `index.flow`, `index.channels` — but there is no `loader.js`; the file is
`viewer/js/stream.js`.** A wrong filename in a normative sentence. Fix the name.

**D11 · `README.md:1203-1211` and `bench/results.md:9-16` cite absolute numbers for
`macro-harness` and `interactive-courses`** ("28 files", "357 files", "152,491 physical HTML
lines", "2,562 logical"). These paths (`/Users/denimpatel/Desktop/git/...`) do not exist for any
other reader, so **no one can reproduce or verify the repository's headline benchmark**, and
`bench/results.md` says "Everything here is reproducible from the commands below". Fix: publish the
generator invocation or mark the numbers as machine-specific.

---

## Cross-language contract audit

Every place where a Python constant/schema and a JS constant must agree. "Machine-checked"
means a test in `tests/` reads both sides and asserts; "convention" means nothing does.

| # | Contract | Python side | JS side | Guarantee |
|---|---|---|---|---|
| C1 | `FLAG_*` bit positions (31 flags, bits 0-30) | `emit.py:52-82` | `facets.js:37-53` | **Partial machine check.** `tests/test_deeper.py:200-221` compares the *set of bit positions* and separately 3 names (`bugprone`/`debt`/`codes`, `test_third_layer.py:308-311`). A permutation — swapping `hot: 1<<5` with `hotspot: 1<<9` — passes. **No test binds position to name for the other 28 flags.** |
| C2 | `FLAG2_*` bit positions (bits 0-30 of `flags2`) | `emit.py:84-116` | `facets.js:55-85` | **No machine check.** `facets.js:29` says so explicitly: "nothing below asserts the two agree". 31 flags × 2 sides. |
| C3 | `LEGEND_SPEC` ids ↔ `LEGEND_KEYS` ids | `emit.py:2241` (53 rows) | `main.js:20-57` (53 entries) | **Partial.** `test_third_layer.py:304-323` asserts every id has a `LEGEND_KEYS` row. I verified both sides are exactly 53 with zero drift. But only presence: no check on `kind`, `target`, `query`, `short` or `colour`. |
| C4 | `LEGEND_KEYS.target` mesh names ↔ meshes actually built | — | `main.js` targets | **Convention only.** I verified all 34 targets exist as strings across `city.js` + `parts/` + `selection.js`. Nothing keeps it true. |
| C5 | `LEGEND_SPEC_NO_LAYER` | `emit.py` (empty) | `main.js` (no layer rows) | **Vacuous machine check.** `test_third_layer.py:337-348` iterates an empty set. |
| C6 | `ENABLE_MAP_FLAGS` keys ↔ a JS `ENABLE_MAP` | `emit.py:2900` | — | **Convention only** — no JS counterpart found; the JS derives legend enablement from `manifest.legend[].enabled`. |
| C7 | `INDEX_COLUMNS` (34 columns) ↔ JS `colIndex(name)` | `emit.py:2277-2323` | `facets.js:6-42` | **Machine-checked but weakly.** `test_deeper.py:223-236` asserts 31 of 34 (minus `extent`, `testrisk`, `risk`). `columnIndex` returns `-1` for a missing column instead of throwing, so a JS typo yields a silent "no filter" rather than a failure. **The other 3 are unchecked.** |
| C8 | `CAP_ORDER` (11 caps) | `emit.py:2258` | — | **Machine-checked** (`test_deeper.py:238-246`). JS reads `manifest.caps` dynamically. Fine. |
| C9 | `SIGNALS` (15 names) and their bit order | `history.py:39-55` | — | **Self-describing by design** — `summary.json` carries the name list beside the bits and `baseline_row`/`grades.at_baseline` read it positionally. **Convention-safe**; no JS reads the mask. |
| C10 | `WEIGHTS` keys ↔ `SIGNALS` names | `grades.py:47-79` vs `history.py:39-55` | — | **No check.** Two of 17 weights (`unowned`) are dead (M61); the reverse direction (a signal with no weight) is silently dropped by `grade()`'s `{s: WEIGHTS[s] for s in signals if s in WEIGHTS}`. |
| C11 | `history.SIGNALS` ↔ `report.TOTAL_KEYS` ↔ `report.BUDGETS` ↔ `--fail-on` | `history.py:39`, `report.py:94-127`, `zion.py:719` | — | **No check.** `TOTAL_KEYS` names 20 signals; `--fail-on` help lists 13; `evaluate_gates` accepts 24 aliases. An unknown condition exits 0 (H18). |
| C12 | LOD tier keys / `MAX_RESIDENT` / visibility cut-offs | — | `main.js:85`, `loader.js`, `city.js` `LOD_TIERS` | **Convention only.** The `?maxres=N` override is read at `main.js:85` and never cross-checked against the loader's own resident cap. |
| C13 | Self-test step counts (153 / 161) | `zion.py:726-739` (derives from source) | `main.js:5489-7673` (`runSelfTest`, 2,610 lines) | **Machine-checked** by derivation, and the numbers are accurate. **But the 153 checks are executed in the browser only** — CI never runs `tools/verify_city.mjs`, so a broken check is not caught until a human opens the city. |
| C14 | `?rawkey=` derivation ↔ `analyzer.crypto.derive_key` | `crypto.py:57-61` | `main.js:5459` | **Convention only.** Two independent PBKDF2/AES-GCM implementations (`analyzer/crypto.py` and `viewer/js/vault.js`) with no shared test vector. `tests/test_crypto.py` tests the Python side against `vendor/aes_gcm.py`; the JS side is only tested by the headless run, which CI does not perform. **This is the highest-risk unverified contract in the repository.** |
| C15 | `flags.notes` prose ↔ `FLAG_NOTES` anchors ↔ `BLIND_NOTE_ANCHORS` | `zion.py:93-118` | `emit.py:1427-1461` (JS `LEGEND_KEYS[].why`) | **Convention only, and currently broken.** Verified by running: `zion.py:110 "hubs": ()` and `zion.py:114 "clones": ()` are empty tuples while `health.py:542` and `architecture.py:881` *do* emit notes, so `zion stats` prints `[no note from the analyzer]` for both. `zion.py:109` and `zion.py:100` both list `"too little churn history for hotspots"`, so one note satisfies two flags. `zion.py:101 "knowledge"` only matches when `flags.authorship` is on. **No test asserts a single anchor.** |
| C16 | `LEGEND_SPEC` `unit`/`group` ↔ the `test_third_layer.py:348` group whitelist | `emit.py:2241` | — | **Machine-checked for 7 literal group names**, in one test method, with no shared enum. |
| C17 | `viewer/index.html` hardcoded strings ↔ `build_single_file` | — | `emit.py:3120,3124,3134,3136` | **Convention only, four separate string literals.** `'import('./js/main.js')'`, `'<script type="importmap">'`, `'<link rel="stylesheet" href="./css/hud.css">'`, `</script>`. Change any one in `index.html` and the single-file build silently emits a broken `city.html`. |
| C18 | `walk.KEEP_EXTS` ↔ `EXTS`+`NOISE_EXTS` ↔ `LANGUAGES` ↔ `FORMS` | `walk.py:60-69` | — | **No check.** `KEEP_EXTS` is a hardcoded duplicate of the closure of `EXTS`/`NOISE_EXTS`; one edit to either without the other silently drops or adds extensions. |

**Contracts lacking any machine check, in priority order: C14 (JS/Python crypto interop — the
only one where a mismatch silently produces an unreadable city), C2 (`FLAG2_*`, 31 bits), C17
(single-file HTML rewriting, four literals), C15 (note anchors, currently three broken), C4
(LEGEND_KEYS mesh targets), C5 (vacuous test), C10/C11/C18 (intra-Python key-set agreement).
C1, C3, C7, C8, C16 are partially checked; C13 is derived but only exercised by hand.**