"""Which source files have a test, and which risky ones do not.

A test is linked to the source files it exercises two ways, both best-effort:

- **imports**: a test file whose resolved imports reach a source file;
- **naming**: ``test_layout.py`` / ``layout_test.go`` / ``layout.test.ts`` /
  ``LayoutTest.java`` / ``layout.spec.js`` all name ``layout``. When several
  source files share the stem, the ones sharing the longest folder prefix with
  the test win.

An *untested* file is ordinary code with no test linked either way. That alone
is common and not alarming; the risk worth drawing is an untested file that is
also a hotspot, oversized or downtown -- the places a regression would cost the
most. The signal is gated on at least one test being linked at all, so a
repository whose tests the heuristics cannot read is not painted as untested.

Complexity bracing (S10 in docs/VISUALIZATION_ROADMAP.md) lives here too: a
file with one definition past ``BRACE_COMPLEXITY`` decision points is braced.
"""

from __future__ import annotations

import os
import re

from .health import _is_code

BRACE_COMPLEXITY = 15
# Languages that are markup, data or configuration rather than code with behaviour to test.
# A `.sql` migration, a `.sh` installer and a `.vue`/`.svelte` component are all
# deployed code, but the parsers have no floors for them and no test in such a
# repository names them, so treating them as source only paints a whole
# infrastructure district as untested. (`.tf`/`.bicep` are not in the parsers'
# extension table at all, so they already read as `unknown` and are below.)
NOT_SOURCE = {
    "markdown", "text", "html", "css", "json", "jsonl", "yaml", "toml", "ini", "conf", "xml",
    "csv", "tsv", "data", "notebook", "docker", "make", "unknown", "sql", "shell", "vue", "svelte",
}
# How many floors a building's list of tested (or untested risky) floors carries.
FLOOR_LIMIT = 20
# A test file is read once, and never past this many bytes.
TEST_SOURCE_BYTES = 1_000_000
_IDENTIFIER = re.compile(r"[A-Za-z_$][\w$]*")


def test_stem(name: str) -> str:
    """The source stem a test file's name points at, or "" if it names none."""
    parts = name.split(".")
    core = parts[0]
    if not core:
        return ""
    if any(p.lower() in ("test", "tests", "spec") for p in parts[1:-1]):
        return core.lower()  # layout.test.ts, layout.spec.js
    for pattern, flags in (
        (r"^tests?_(.+)$", re.IGNORECASE),  # test_layout.py
        (r"^(.+?)_(?:tests?|spec)$", re.IGNORECASE),  # layout_test.go
        (r"^(.+?[a-z0-9])(?:Tests?|Spec)$", 0),  # LayoutTest.java
    ):
        match = re.match(pattern, core, flags)
        if match:
            return match.group(1).lower()
    return ""


def _common_prefix(a: str, b: str) -> int:
    pa, pb = a.split("/")[:-1], b.split("/")[:-1]
    count = 0
    for x, y in zip(pa, pb):
        if x != y:
            break
        count += 1
    return count


def _stem_of(record) -> str:
    return os.path.splitext(record.name)[0].lower()


def _name_links(test, by_stem: dict[str, list], by_language: dict[str, list]) -> list:
    """The source files a test's *name* points at, exact match first.

    An exact stem (`test_layout.py` -> `layout.py`) is what the name means, and
    when several folders hold that stem the ones nearest the test win. When they
    all tie -- the `utils.py` in every package of a monorepo -- the stem names
    nothing in particular, so nothing is linked rather than everything. Only
    then is a prefix match allowed, and only where exactly one source file's
    stem the test's stem starts with, in the test's own language.
    """
    stem = test_stem(test.name)
    if not stem:
        return []
    exact = [o for o in by_stem.get(stem, ()) if o.language == test.language]
    if exact:
        if len(exact) == 1:
            return exact
        scored = [(_common_prefix(test.rel, o.rel), o) for o in exact]
        best = max(score for score, _ in scored)
        winners = [o for score, o in scored if score == best]
        return winners if len(winners) < len(exact) else []
    prefix = [
        o for o in by_language.get(test.language, ())
        if _stem_of(o) != stem and stem.startswith(_stem_of(o))
    ]
    return prefix if len(prefix) == 1 else []


def _test_words(test) -> set[str]:
    """The identifiers a test file mentions, read from its own source.

    There is no identifier set on the record -- `parse_text` does not keep one --
    so this is the one place that re-reads a file, and only for a test that
    actually links somewhere, and never past `TEST_SOURCE_BYTES`.
    """
    try:
        with open(test.abspath, "rb") as fh:
            source = fh.read(TEST_SOURCE_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return set()
    return {word.lower() for word in _IDENTIFIER.findall(source)}


def _floor_tested(floor, words: set[str]) -> bool:
    """A floor is tested when a linked test names it: `render`, `render_markdown`
    and `Widget::render` (brace parsers) all count.  Names under three
    characters are not counted, because `id`, `ok` and `f` name a test's own
    locals more often than a function."""
    candidates = [floor.name] + [part for part in re.split(r"[.:/]+", floor.name) if part]
    return any(candidate.lower() in words for candidate in candidates if len(candidate) >= 3)


def _is_source(record) -> bool:
    return (
        _is_code(record)
        and not record.is_test
        and not record.is_config
        and record.logical_loc > 0
        and record.language not in NOT_SOURCE
    )


def finalize_tests(analysis) -> None:
    files = analysis.files
    flags = analysis.flags
    by_rel = {f.rel: f for f in files}
    sources = [f for f in files if _is_source(f)]
    by_stem: dict[str, list] = {}
    by_language: dict[str, list] = {}
    for record in sources:
        by_stem.setdefault(_stem_of(record), []).append(record)
        by_language.setdefault(record.language, []).append(record)

    for record in files:
        record.tested_by = []
        record.is_tested = False
        record.is_untested = False
        record.untested_risk = False
        record.tested_floors = []
        record.untested_risky_floors = []
        # Functions and methods only: a class's count is the sum of its methods
        # where the parser could not split them, which is not "one definition".
        record.brace_complexity = max(
            (int(fl.complexity) for fl in record.floors if fl.kind in ("function", "method")), default=0
        )
        record.is_braced = _is_code(record) and not record.is_test and record.brace_complexity >= BRACE_COMPLEXITY

    tests = [f for f in files if f.is_test and not f.is_binary and f.rows is None]
    for test in tests:
        linked: set[str] = set()
        for target in test.imports_resolved:
            other = by_rel.get(target)
            if other is not None and _is_source(other) and not target.endswith("__init__.py"):
                linked.add(target)
        # A name only links within one language: test_health.py is not about health.js.
        linked.update(o.rel for o in _name_links(test, by_stem, by_language))
        for rel in sorted(linked):
            by_rel[rel].tested_by.append(test.rel)

    for record in sources:
        record.tested_by.sort()
        record.is_tested = bool(record.tested_by)
    flags.tests = any(r.is_tested for r in sources)
    if not tests:
        flags.notes.append("No test files found - test coverage links disabled.")
    elif not flags.tests:
        flags.notes.append("No test could be linked to a source file by import or name - untested markers disabled.")
    if flags.tests:
        for record in sources:
            record.is_untested = not record.is_tested
            record.untested_risk = record.is_untested and (record.is_hotspot or record.is_oversized or record.downtown)
        _attribute_floors(sources, by_rel)
    flags.complexity = any(r.is_braced for r in files)


def _attribute_floors(sources: list, by_rel: dict) -> None:
    """Which of a file's own floors its tests actually name.

    A file is tested by the fact that a test exists; a file is *covered* floor by
    floor, and the floors worth naming are the ones no test mentions -- a 400-line
    class with one test on its constructor is not a tested class.  The parsers
    keep no identifier set for a test file, so the only honest source is its own
    text: it is read once per linked test, bounded by `TEST_SOURCE_BYTES`.
    """
    cache: dict[str, set[str]] = {}
    for record in sources:
        if not record.tested_by or not record.floors:
            continue
        words: set[str] = set()
        for rel in record.tested_by:
            if rel not in cache:
                cache[rel] = _test_words(by_rel[rel])
            words |= cache[rel]
        if not words:
            continue
        tested = [fl for fl in record.floors if fl.name and _floor_tested(fl, words)]
        seen = {id(fl) for fl in tested}
        record.tested_floors = [fl.name for fl in tested[:FLOOR_LIMIT]]
        risky = [
            fl for fl in record.floors
            if fl.name and id(fl) not in seen and int(fl.complexity) >= BRACE_COMPLEXITY
        ]
        risky.sort(key=lambda fl: (-int(fl.complexity), -fl.loc, fl.name))
        record.untested_risky_floors = [fl.name for fl in risky[:FLOOR_LIMIT]]
