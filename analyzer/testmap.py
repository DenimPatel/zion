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

The file-level link is per file, so a district reads as tested when one building
in it is. ``district_test_coverage`` is the number that answers "is this
district tested at all": ``tested`` out of ``source``, with the population in
front of the ratio rather than implied by it, and a ``verdict`` that separates
"no test linked here" from "no test could have linked here" -- the second is a
resolver fact, not a coverage finding, and no district is painted for it.

Coverage is claimed floor by floor, and a floor is only credited when a linked
test's own source names its defining symbol as a whole identifier. A name that
survives only inside a longer word, or only inside a comment, is a mention
rather than a call: `floor_confidence` names which of the two it found, and only
``stem`` credits anything. Naming a symbol is still not proof of reaching it --
there is no call graph here -- which is why the file-level link stays
best-effort for exactly the same reason.

Complexity bracing (S10 in docs/VISUALIZATION_ROADMAP.md) lives here too: a
file with one definition past ``BRACE_COMPLEXITY`` decision points is braced.
"""

from __future__ import annotations

import io
import os
import re
import tokenize
from dataclasses import dataclass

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
# How sure a per-floor attribution is, weakest first. Only ``stem`` credits a
# floor: the linked test's own source names the floor's defining symbol as a
# whole identifier. ``text-substring`` is the substring rule that used to be the
# only rule -- a symbol that appears inside a longer name (``render`` inside
# ``render_markdown``) is a mention, not a call, so it credits nobody and is
# named here instead so a floor list can say which kind of miss it is.
FLOOR_CONFIDENCE = ("none", "stem", "text-substring")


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


def _python_names(source: str) -> set[str] | None:
    """Whole identifiers from a Python file's *tokens*, or None if it will not tokenize.

    A comment and a string literal are not tokens, so a symbol named only inside
    either is not a name the file refers to.  `parse_text` keeps no identifier
    set on a record, so this is the one place that re-reads a file, and this is
    the only reader here able to tell a call from a mention in prose.  A file
    truncated at `TEST_SOURCE_BYTES`, or written in a Python this tokeniser
    rejects, returns None and falls back to reading it as plain text.
    """
    try:
        return {
            token.string.lower()
            for token in tokenize.generate_tokens(io.StringIO(source).readline)
            if token.type == tokenize.NAME
        }
    except (tokenize.TokenError, IndentationError, SyntaxError, ValueError):
        return None


def _test_identifiers(test) -> set[str]:
    """The whole identifiers a test file names, read from its own source.

    Read once per linked test, bounded by `TEST_SOURCE_BYTES`, and cached by the
    caller.  A Python test is read as tokens, so a name that only appears in a
    comment or a string literal is not counted; every other language is read as
    identifiers, which cannot tell those two apart -- which is why `stem` below
    is a symbol match and never a claim that the test reached the floor.
    """
    try:
        with open(test.abspath, "rb") as fh:
            source = fh.read(TEST_SOURCE_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return set()
    if test.language == "python":
        names = _python_names(source)
        if names is not None:
            return names
    return {word.lower() for word in _IDENTIFIER.findall(source)}


def floor_confidence(name: str, words: set) -> str:
    """How sure the attribution of one floor is: one of `FLOOR_CONFIDENCE`.

    ``stem`` -- the linked test's own source names the floor's *defining* symbol
    as a whole identifier, ``render`` in ``engine.render(2)``.  This is the only
    level that credits a floor, and it is still a heuristic: there is no call
    graph here, so naming a symbol is not proof of reaching it, which is why the
    file-level link stays best-effort for exactly the same reason.

    ``text-substring`` -- the symbol appears only inside a longer identifier
    (``render`` inside ``render_markdown`` or ``readme_debt``).  The old rule
    credited this; it is recorded rather than counted, so a floor in
    ``untested_risky_floors`` can say whether it was never named at all or only
    named inside another word.

    ``none`` -- the test does not name it, or the symbol is too short to mean
    anything (``id``, ``ok`` and ``el`` name a test's own locals).

    Only the defining symbol counts, so ``Widget::render`` is credited by a test
    that calls ``render`` and not by one that merely constructs a ``Widget`` --
    a class and its method no longer share a verdict.
    """
    parts = [part for part in re.split(r"[.:/]+", name) if part]
    symbol = (parts[-1] if parts else name).lower()
    if len(symbol) < 3:
        return "none"
    if symbol in words:
        return "stem"
    if any(symbol in word for word in words):
        return "text-substring"
    return "none"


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
        # Empty until a linked test has been read: for a file with no linked test
        # no floor was searched for, which is a different statement from a floor
        # that was searched for and missed, and `is_tested` already says which.
        record.floor_test_confidence = {}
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
        flags.notes.extend(_resolver_notes(sources, tests))
        _attribute_floors(sources, by_rel)
    flags.complexity = any(r.is_braced for r in files)


def _resolver_notes(sources: list, tests: list) -> list[str]:
    """One line per language that has source files but no test file written in it.

    A name only links within one language, so a repository with no JavaScript
    test file has nothing that *could* link its JavaScript: zero linked there is
    a fact about the resolver, not a coverage finding, and it is the one thing a
    reader cannot work out from the untested markers alone.  Said as a reason,
    not as a verdict -- most code is untested and that is the normal case.
    """
    test_languages = {test.language for test in tests}
    notes = []
    for language in sorted({record.language for record in sources} - test_languages):
        members = [record for record in sources if record.language == language]
        if any(record.is_tested for record in members):
            continue
        notes.append(
            f"No test file is written in {language} ({len(members)} source files, "
            "none with a linked test) - the resolver had nothing to link there, "
            "which is not a coverage finding."
        )
    return notes


def _attribute_floors(sources: list, by_rel: dict) -> None:
    """Which of a file's own floors its linked tests actually name, and how sure.

    A file is tested by the fact that a test exists; a file is *covered* floor by
    floor, and the floors worth naming are the ones no test names -- a 400-line
    class with one test on its constructor is not a tested class.  A floor is
    credited only at `stem` confidence, so a name that appears inside a longer
    identifier or inside a comment leaves the floor uncredited and, when it is
    branchy, back in the untested-risky list where it belongs.  `parse_text`
    keeps no identifier set on a record, so the only honest source is the test's
    own text: it is read once per linked test, bounded by `TEST_SOURCE_BYTES`.
    """
    cache: dict[str, set[str]] = {}
    for record in sources:
        if not record.tested_by or not record.floors:
            continue
        words: set[str] = set()
        for rel in record.tested_by:
            if rel not in cache:
                cache[rel] = _test_identifiers(by_rel[rel])
            words |= cache[rel]
        if not words:
            continue
        # Keyed by name, because the confidence is a property of the name: two
        # floors called `render` are one attribution question, asked once.
        confidence = {fl.name: floor_confidence(fl.name, words) for fl in record.floors if fl.name}
        record.floor_test_confidence = confidence
        record.tested_floors = [name for name, level in confidence.items() if level == "stem"][:FLOOR_LIMIT]
        risky = [
            fl for fl in record.floors
            if fl.name and confidence[fl.name] != "stem" and int(fl.complexity) >= BRACE_COMPLEXITY
        ]
        risky.sort(key=lambda fl: (-int(fl.complexity), -fl.loc, fl.name))
        record.untested_risky_floors = [fl.name for fl in risky[:FLOOR_LIMIT]]


@dataclass
class DistrictTests:
    """One district's test story, with the population it was measured over.

    ``ratio`` and ``untested_share`` are ``-1.0``, never ``0.0``, wherever there
    is no ratio to report: a district holding no source at all, and a district
    whose language no test file here is written in, were never measured, and a
    missing measurement must not read as a district with nothing tested in it.
    """

    source: int
    tested: int
    untested: int
    ratio: float
    untested_share: float
    linkable: bool
    measured: bool
    verdict: str


def district_test_coverage(analysis) -> dict[str, DistrictTests]:
    """Tested / source for every district, with the population beside the ratio.

    The link is per file, so a district reads as tested when one building in it
    is, and a manifest that prints `tested: 1` for one file of three hundred says
    nothing about the other two hundred and ninety-nine.  This is the number that
    answers "is this district tested at all", and ``verdict`` says which of the
    things a low ratio can be:

    - ``linked`` / ``unlinked``: test files exist in this district's language and
      did or did not resolve onto these files;
    - ``no-test-could-link``: no test file in the repository is written in this
      district's language, so nothing *could* have linked.  A resolver fact, not a
      coverage finding, and no district is painted for it;
    - ``not-measured``: the repository-wide gate (`flags.tests`) is off, so the
      whole layer is degenerate and says so rather than reporting zeroes;
    - ``no-source``: the district holds no source files to be a ratio of -- the
      ``tests`` folder itself, or vendored code.

    Districts are the ones `layout.build_layout` made, carried on
    ``record.district``, so call this after layout (`emit_city` does) rather than
    from `finalize_tests`, which runs before any district exists.
    """
    groups: dict[str, list] = {}
    for record in analysis.files:
        if record.district:
            groups.setdefault(record.district, []).append(record)
    test_languages = {
        record.language for record in analysis.files
        if record.is_test and not record.is_binary and record.rows is None
    }
    return {
        key: _coverage(members, analysis.flags, test_languages)
        for key, members in sorted(groups.items())
    }


def _coverage(members: list, flags, test_languages: set) -> DistrictTests:
    sources = [record for record in members if _is_source(record)]
    total = len(sources)
    tested = sum(1 for record in sources if record.is_tested)
    linkable = bool({record.language for record in sources} & test_languages)
    if not total:
        verdict = "no-source"
    elif not flags.tests:
        verdict = "not-measured"
    elif not linkable:
        verdict = "no-test-could-link"
    else:
        verdict = "linked" if tested else "unlinked"
    measured = verdict in ("linked", "unlinked")
    return DistrictTests(
        source=total,
        tested=tested,
        untested=total - tested,
        ratio=round(tested / total, 4) if measured else -1.0,
        untested_share=round(1.0 - tested / total, 4) if measured else -1.0,
        linkable=linkable,
        measured=measured,
        verdict=verdict,
    )

