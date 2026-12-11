"""External trade and clone twins: the two passes with a cap each.

`test_third_layer.py` covers what a repository *declares* and imports in the
happy path.  This file covers the boundaries: a `pyproject.toml` read without
`tomllib` (3.9 and 3.10 have none), a standard-library name that arrived after
the fallback was written, a vendored bundle that is not this repository's trade,
a generated module big enough to make the bare-import scan run away, a clone set
too large to draw, a source too large to fingerprint, and the per-floor half of
"is this file tested".
"""

from __future__ import annotations

import os
import random
import subprocess
import sys
import time
import unittest

from support import TempRepoCase, git_commit

from analyzer import clones, deps, testmap
from analyzer.parse import parse_text
from analyzer.parse.brace import _bare_packages, parse_brace


def _write(repo: str, rel: str, body: str) -> None:
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path) or repo, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)


def _init(repo: str) -> None:
    os.makedirs(repo)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)


def _toml_parser():
    """A real TOML parser, whichever one this interpreter has, or None."""
    for name in ("tomllib", "tomli"):
        try:
            return __import__(name)
        except ImportError:
            continue
    return None


WELL_FORMED = """\
[build-system]
requires = ["setuptools>=61"]

[project]
name = "zion"
version = "1.0"
requires-python = ">=3.9"
dependencies = [
  "requests[socks]>=2.31",          # extras and markers name one distribution
  "PyYAML>=6",
  "tomli; python_version < '3.11'",
]

[project.optional-dependencies]
dev = ["pytest>=7", "mypy"]
lint = ["ruff"]

[dependency-groups]
tools = ["black"]

[tool.poetry]
name = "zion"

[tool.poetry.dependencies]
python = "^3.9"
httpx = "^0.27"
celery = ["^5.3", "^5.4"]

[tool.poetry.group.dev.dependencies]
coverage = "^7.4"
"""

WELL_FORMED_NAMES = {
    "black", "celery", "coverage", "httpx", "mypy", "pytest", "pyyaml", "requests", "ruff", "tomli",
}


class PyprojectReaderTests(unittest.TestCase):
    """`_pyproject_regex` is the path every 3.9/3.10 build takes, and the only
    one this interpreter can be asked to take directly, so the tests call it."""

    def test_regex_reader_reads_every_dependency_table(self):
        read = deps._pyproject_regex(WELL_FORMED)
        self.assertEqual(read["names"], WELL_FORMED_NAMES)
        self.assertEqual(read["requires_python"], ">=3.9")

    def test_markers_extras_and_case_do_not_change_the_name(self):
        read = deps._pyproject_regex(
            "[project]\n"
            'dependencies = ["requests[socks]>=2.31", "Zope.Interface", "jinja2 ; extra == \'docs\'"]\n'
        )
        self.assertEqual(read["names"], {"requests", "zope-interface", "jinja2"})

    def test_poetry_keys_are_names_and_python_is_not(self):
        read = deps._pyproject_regex(
            "[tool.poetry.dependencies]\npython = \"^3.9\"\n"
            'requests = {version = "^2.31", optional = true}\nblack = ["^24.0"]\n'
        )
        self.assertEqual(read["names"], {"requests", "black"})

    def test_inline_optional_dependencies_group(self):
        read = deps._pyproject_regex(
            '[project]\noptional-dependencies = { dev = ["pytest>=7", "mypy"] }\n'
        )
        self.assertEqual(read["names"], {"pytest", "mypy"})

    def test_a_malformed_file_returns_what_it_can_and_never_raises(self):
        for text in (
            "",
            "not toml at all \x00\x01",
            "[project\ndependencies = [",
            "[project]\ndependencies = [\n  'requests',\n",  # never closed
            "[project]\ndependencies = ['requests']\nthis is not toml\n",
            "]]][[[\n",
        ):
            read = deps._pyproject_regex(text)  # must not raise
            self.assertIsInstance(read["names"], set)
            self.assertIsInstance(read["requires_python"], str)
        # The last one is salvageable even though a real parser rejects it.
        self.assertEqual(
            deps._pyproject_regex("[project]\ndependencies = ['requests']\nthis is not toml\n")["names"],
            {"requests"},
        )

    def test_both_paths_agree_on_a_well_formed_file(self):
        parser = _toml_parser()
        if parser is None:  # pragma: no cover - 3.9 with no tomli installed
            self.skipTest("no real TOML parser on this interpreter")
        # `_pyproject` imports `tomllib` inside the function, so the real
        # parser can be handed to it on an interpreter that has none.
        previous = sys.modules.get("tomllib")
        sys.modules["tomllib"] = parser
        try:
            self.assertEqual(deps._pyproject(WELL_FORMED), WELL_FORMED_NAMES)
        finally:
            if previous is None:
                sys.modules.pop("tomllib", None)
            else:
                sys.modules["tomllib"] = previous

    def test_pyproject_never_raises_whatever_the_file_says(self):
        for text in ("", "\x00", "[project]", "[[dependency-groups]]\ndependencies = ['pytest']\n"):
            self.assertIsInstance(deps._pyproject(text), set)

    def test_a_malformed_pyproject_still_declares_what_it_can(self):
        # Hand-computed sets (rule 11). The missing comma is what a real
        # parser rejects; the regex reader still extracts both names.
        # Trailing comma is valid TOML and succeeds on both paths (control).
        parser = _toml_parser()
        if parser is None:  # pragma: no cover - 3.9 with no tomli installed
            self.skipTest("no real TOML parser on this interpreter")
        malformed = (
            '[project]\nname = "impl-12"\ndependencies = [\n'
            '  "requests"\n  "flask"\n]\n'
        )
        with self.assertRaises(Exception):
            parser.loads(malformed)
        self.assertEqual(deps._pyproject(malformed), {"requests", "flask"})
        self.assertEqual(deps._pyproject_regex(malformed)["names"], {"requests", "flask"})
        # One-line missing comma, single-quoted literals, extras+markers.
        self.assertEqual(deps._pyproject('[project]\ndependencies = ["requests" "flask"]\n'), {"requests", "flask"})
        self.assertEqual(deps._pyproject("[project]\ndependencies = ['requests' 'flask']\n"), {"requests", "flask"})
        self.assertEqual(
            deps._pyproject(
                '[project]\ndependencies = [\n'
                '  "requests[socks]>=2; python_version < \\"3.12\\""\n  "flask"\n]\n'
            ),
            {"requests", "flask"},
        )
        # Malformed in another table still salvages project deps.
        self.assertEqual(
            deps._pyproject(
                '[build-system]\nrequires = ["setuptools>=61" "wheel"]\n\n'
                '[project]\ndependencies = ["requests"]\n'
            ),
            {"requests"},
        )
        # Truncated array: salvages nothing, never raises.
        self.assertEqual(deps._pyproject('[project]\ndependencies = [\n  "requests",\n'), set())
        # Empty file is valid TOML: empty via the success path, not the fallback.
        self.assertEqual(parser.loads(""), {})
        self.assertEqual(deps._pyproject(""), set())
        self.assertEqual(deps._pyproject('[project]\nname = "x"\n'), set())
        # Trailing-comma control (valid TOML) and well-formed identity.
        trailing = '[project]\nname = "impl-12"\ndependencies = [\n  "requests",\n  "flask",\n]\n'
        self.assertEqual(deps._pyproject(trailing), {"requests", "flask"})
        self.assertEqual(deps._pyproject(trailing), deps._pyproject_regex(trailing)["names"])
        self.assertEqual(deps._pyproject(WELL_FORMED), WELL_FORMED_NAMES)
        self.assertEqual(deps._pyproject(WELL_FORMED), deps._pyproject_regex(WELL_FORMED)["names"])


class StdlibTests(unittest.TestCase):
    def test_late_standard_library_names_are_never_trade(self):
        # These arrive in 3.9/3.10/3.11 and the hard-coded 3.9 fallback did not
        # have them, so `import tomllib` read as an undeclared dependency.
        for name in ("tomllib", "graphlib", "zoneinfo", "_asyncio"):
            self.assertIn(name, deps.PY_STDLIB, name)
            self.assertEqual(deps._python_package(name, set()), "", name)
            self.assertEqual(deps._python_package(name + ".sub", set()), "", name)

    def test_the_fallback_is_the_union_the_task_asks_for(self):
        fallback = deps._FALLBACK_STDLIB | deps._LATER_STDLIB | set(sys.builtin_module_names) | {"__future__"}
        self.assertTrue(deps._FALLBACK_STDLIB <= deps.PY_STDLIB)
        self.assertTrue(deps._LATER_STDLIB <= deps.PY_STDLIB)
        self.assertTrue(set(sys.builtin_module_names) <= deps.PY_STDLIB)
        for name in ("tomllib", "graphlib", "zoneinfo", "_asyncio"):
            self.assertIn(name, fallback, name)

    def test_a_third_party_import_is_still_trade(self):
        self.assertEqual(deps._python_package("requests", set()), "requests")
        self.assertEqual(deps._python_package("yaml", set()), "pyyaml")


class TradeRepoCase(TempRepoCase):
    def _trade_repo(self) -> str:
        """One file per question: late stdlib, real trade, a vendored bundle."""
        repo = self.scratch()
        _init(repo)
        _write(repo, "requirements.txt", "requests>=2.31\n")
        _write(repo, "svc/__init__.py", "")
        _write(repo, "svc/client.py", "import os\nimport sqlite3\nimport tomllib\nimport graphlib\n"
                                      "import zoneinfo\nimport _asyncio\nimport requests\n\n"
                                      "def get():\n    return requests.get\n")
        # A webpack bundle: the phantom import is in vendored code, not trade.
        _write(repo, "static/app.min.js", "import { x } from 'phantom-bundler';\nexport default x;\n")
        _write(repo, "static/app.js", "import React from 'react';\nexport default React;\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        return repo

    def test_late_stdlib_names_do_not_misfire_the_undeclared_gate(self):
        analysis, _layout, _result = self.build_city(self._trade_repo())
        ext = analysis.externals
        names = {p["name"] for p in ext["packages"]}
        for probe in ("tomllib", "graphlib", "zoneinfo", "_asyncio", "sqlite3", "os"):
            self.assertNotIn(probe, names, probe)
        # Every package the repo really imports is declared, so the gate is quiet.
        self.assertIn("requests", names)
        self.assertEqual(ext["undeclared"], [])

    def test_a_vendored_bundle_is_not_this_repository_s_trade(self):
        analysis, _layout, _result = self.build_city(self._trade_repo())
        ext = analysis.externals
        self.assertNotIn("phantom-bundler", {p["name"] for p in ext["packages"]})
        self.assertNotIn("phantom-bundler", ext["undeclared"])
        by_rel = {f.rel: f for f in analysis.files}
        self.assertEqual(by_rel["static/app.min.js"].packages, [])
        # The real front-end file next to it is still trade.
        self.assertEqual(by_rel["static/app.js"].packages, ["react"])


_PATTERNS = (
    "    if a_{i} > {j}:\n        b_{i} = c_{i}\n",
    "    for d_{i} in e_{i}:\n        f_{i} += 1\n",
    "    try:\n        g_{i}()\n    except ValueError:\n        pass\n",
    "    while h_{i} < 3:\n        h_{i} += 1\n",
    "    return [x_{i} for x in y_{i} if x]\n",
)


def _shape_body(shape: int, length: int = 40) -> str:
    """A body whose *structure* differs from every other shape.

    Identifiers and numbers are normalised away, so two bodies only differ if
    their lines differ in shape: this is what keeps each fingerprint inside
    `BOILERPLATE_FILES` instead of making it an idiom shared by the whole repo.
    """
    rng = random.Random(1000 + shape)
    head = "def run_%d(value):\n" % shape
    body = "".join(
        _PATTERNS[rng.randrange(len(_PATTERNS))].format(i=i, j=i % 5) for i in range(length)
    )
    return head + body + "    return value\n"


class CloneCapTests(TempRepoCase):
    """The clone pair set is bounded, deterministic, ranked, and says what it cut.

    A repository of copies can make every file a twin of every other, and the
    viewer cannot draw that: the intent is that the set that survives is the
    strongest `MAX_PAIRS` pairs in a stable order, that the same repository
    always gives the same set, and that the number dropped is on the analysis
    for `emit` to put in the city rather than silently swallowed.  The fixture
    below therefore has to produce *more* pairs than the cap allows, or the
    whole question is untested.
    """

    SHAPES = 16
    # 16 shapes x 11 files, 55 pairs a shape: 880 pairs against a cap of 600.
    # 11 is also under `BOILERPLATE_FILES`, so a shape's fingerprints stay
    # inside it instead of being written off as an idiom.
    COPIES = 11

    def _dup_repo(self, copies: int = None) -> str:
        repo = self.scratch()
        _init(repo)
        for shape in range(self.SHAPES):
            for copy in range(copies if copies is not None else self.COPIES):
                _write(repo, f"core/unit{shape:02d}/mod{shape:02d}_{copy}.py", _shape_body(shape))
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        return repo

    def test_the_pair_set_is_capped_and_reports_what_it_dropped(self):
        repo = self._dup_repo()
        # First, with no cap at all, so the truncated count has a right answer.
        previous = clones.MAX_PAIRS
        clones.MAX_PAIRS = 10 ** 6
        try:
            full, _layout, _result = self.build_city(repo, district_depth=1)
        finally:
            clones.MAX_PAIRS = previous
        every = list(full.clones)
        self.assertGreater(len(every), clones.MAX_PAIRS, "the fixture stopped duplicating")

        analysis, _layout, _result = self.build_city(repo, district_depth=1)
        self.assertEqual(len(analysis.clones), clones.MAX_PAIRS)
        self.assertEqual(analysis.clone_pairs_truncated, len(every) - clones.MAX_PAIRS)
        # Ranked strongest first, so what survives is what is worth drawing.
        self.assertEqual(analysis.clones, every[: clones.MAX_PAIRS])
        self.assertEqual(analysis.clones, sorted(
            analysis.clones, key=lambda p: (-p[3], -p[2], p[0], p[1])
        ))

    def test_the_capped_result_is_deterministic(self):
        repo = self._dup_repo()
        first, _layout, _result = self.build_city(repo, district_depth=1)
        second, _layout, _result = self.build_city(repo, district_depth=1)
        self.assertEqual(first.clones, second.clones)
        self.assertEqual(first.clone_pairs_truncated, second.clone_pairs_truncated)

    def test_a_small_repo_truncates_nothing(self):
        repo = self.scratch()
        _init(repo)
        body = _shape_body(0)
        _write(repo, "a/one.py", body)
        _write(repo, "b/two.py", body.replace("run_0", "run_1"))
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo, district_depth=1)
        self.assertEqual([p[:2] for p in analysis.clones], [("a/one.py", "b/two.py")])
        self.assertEqual(analysis.clone_pairs_truncated, 0)
        self.assertEqual(analysis.clone_oversized_sources, [])

    def _twin_repo(self, copies: int = 4) -> str:
        """One shape written `copies` times, so every pair of them is a twin.

        Four files is six pairs: enough that the pair cap has something to cut
        and a file has more than one partner, and few enough that the test is
        about the pass rather than about the fixture.
        """
        repo = self.scratch()
        _init(repo)
        for copy in range(copies):
            _write(repo, f"core/unit{copy}.py", _shape_body(0).replace("run_0", f"run_{copy}"))
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        return repo

    def _refingerprint(self, analysis) -> None:
        """Hand the records back the scratch pad the clone pass reads.

        `analyze` drops the fingerprints once the pass is over -- that is the
        documented contract, and it is why the scratch pad cannot be dropped
        from inside the pass itself.  A test that asks what a *second* run of
        the pass answers therefore has to put the pad back, and the honest
        producer to ask is `parse.parse_text`, the one `metrics.analyze` read
        them from, rather than a second copy of that call here.
        """
        for record in analysis.files:
            with open(record.abspath, encoding="utf-8", errors="replace") as fh:
                record.fingerprints = list(parse_text(record.rel, fh.read()).fingerprints)

    def test_finalize_clones_is_idempotent(self):
        repo = self._twin_repo()
        analysis, _layout, _result = self.build_city(repo, district_depth=1)
        self._refingerprint(analysis)

        first = clones.finalize_clones(analysis)
        # The fixture has to have twins, or "the same pairs twice" is the same
        # empty list twice and the test says nothing about the pass.
        self.assertEqual(len(first), 6, "the fixture stopped duplicating")
        self.assertTrue(analysis.flags.clones)
        self.assertEqual(sorted(first), list(analysis.clones))
        before = {f.rel: (list(f.clone_of), f.is_clone) for f in analysis.files}
        self.assertTrue(all(marks for _rel, marks in before.values()), "no twin links drawn")

        second = clones.finalize_clones(analysis)

        self.assertEqual(second, first)
        self.assertEqual(analysis.clones, first)
        self.assertEqual(analysis.clone_pairs_truncated, 0)
        self.assertEqual(analysis.flags.clones, True, "the second run reported no twins")
        self.assertEqual(analysis.clone_oversized_sources, [])
        self.assertEqual({f.rel: (list(f.clone_of), f.is_clone) for f in analysis.files}, before)

    def test_a_second_pass_leaves_no_link_the_pass_did_not_find(self):
        repo = self._twin_repo()
        analysis, _layout, _result = self.build_city(repo, district_depth=1)
        self._refingerprint(analysis)

        every = clones.finalize_clones(analysis)
        drawn = {(a, b) for a, b, _ratio, _count in analysis.clones}
        for record in analysis.files:
            for other, _ratio in record.clone_of:
                self.assertIn(
                    (record.rel, other) if record.rel < other else (other, record.rel),
                    drawn,
                    "the first pass drew a link outside its own pair set",
                )

        # The same records, the same fingerprints, a pair cap that now cuts:
        # every link the first pass drew that this pair set does not contain has
        # to go, or the arcs in the city name twins the count says are not there.
        previous = clones.MAX_PAIRS
        clones.MAX_PAIRS = 1
        try:
            second = clones.finalize_clones(analysis)
        finally:
            clones.MAX_PAIRS = previous

        self.assertEqual(len(second), 1, "the cap stopped biting")
        self.assertEqual(analysis.clones, second)
        self.assertEqual(analysis.clone_pairs_truncated, len(every) - 1)
        kept = {(a, b) for a, b, _ratio, _count in second}
        for record in analysis.files:
            for other, _ratio in record.clone_of:
                self.assertIn(
                    (record.rel, other) if record.rel < other else (other, record.rel),
                    kept,
                    f"{record.rel} kept its link to {other}, a pair the second pass did not find",
                )
        # A record with no partner in the surviving pair is no clone at all.
        for record in analysis.files:
            if not any(record.rel in pair for pair in kept):
                self.assertFalse(record.is_clone, record.rel)
                self.assertEqual(record.clone_of, [], record.rel)


class BareSpecifierTests(unittest.TestCase):
    """The js/ts half of external trade, and the scan that finds it.

    A generated module is long, quote-free and full of `export`, which is the
    worst input the bare-import pattern can be handed: the lazy run between
    `export` and `from` has nowhere to stop, so an unbounded quantifier walks
    the rest of the file at every line and the scan goes quadratic.  These pin
    that such a file is read -- and read fast -- and that the real forms still
    read the same afterwards.
    """

    QUOTE_FREE = "".join(f"export const value{i} = compute({i});\n" for i in range(20_000))

    def test_a_quote_free_generated_module_is_empty_and_immediate(self):
        started = time.time()
        self.assertEqual(_bare_packages(self.QUOTE_FREE), [])
        self.assertEqual(parse_brace(self.QUOTE_FREE, "javascript").packages, [])
        self.assertLess(time.time() - started, 5.0)

    def test_one_string_is_enough_to_defeat_the_shortcut(self):
        # The guards can rule a file out only when it has no quote or no
        # import/export/require at all, so the bound in the pattern is what has
        # to carry a file that has both and still no bare import.
        source = "const version = '1.0';\n" + self.QUOTE_FREE
        started = time.time()
        self.assertEqual(_bare_packages(source), [])
        self.assertLess(time.time() - started, 5.0)

    def test_every_bare_form_still_reads(self):
        source = (
            "import React from 'react';\n"
            "import { x } from \"@scope/pkg/deep\";\n"
            "export * from 'side-effect';\n"
            "export { y } from \"other-pkg/sub\";\n"
            "const fs = require('node:fs');\n"
            "const lazy = await import('dyn/pkg');\n"
            "import './local';\n"          # relative: the other pass's business
            "const s = 'import fake from ghost';\n"  # inside a string
        )
        self.assertEqual(
            _bare_packages(source),
            ["react", "@scope/pkg", "side-effect", "other-pkg", "node:fs", "dyn"],
        )

    def test_a_braced_import_broken_over_lines_is_still_one_package(self):
        source = "import {\n  alpha,\n  beta,\n  gamma,\n} from 'lodash';\n"
        self.assertEqual(_bare_packages(source), ["lodash"])


class OversizedSourceTests(TempRepoCase):
    def test_a_file_too_large_to_fingerprint_is_reported(self):
        repo = self.scratch()
        _init(repo)
        blob = "".join(f"export const value{i} = compute({i});\n" for i in range(24_000))
        self.assertGreater(len(blob), clones.MAX_SOURCE_BYTES)
        _write(repo, "generated/blob.js", blob)
        _write(repo, "src/hand.js", "export const small = 1;\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo, district_depth=1)
        self.assertEqual(analysis.clone_oversized_sources, ["generated/blob.js"])
        by_rel = {f.rel: f for f in analysis.files}
        self.assertFalse(by_rel["generated/blob.js"].is_clone)


class KeywordTableTests(unittest.TestCase):
    def test_the_table_covers_the_brace_languages_it_names(self):
        self.assertEqual(
            set(clones.LANGUAGE_KEYWORDS),
            {"go", "rust", "java", "c", "cpp", "csharp", "php", "swift", "kotlin", "scala"},
        )
        for language, words in clones.LANGUAGE_KEYWORDS.items():
            self.assertTrue(words, language)
            self.assertTrue(clones._KEYWORDS <= words, language)  # nothing lost

    def test_a_language_keeps_its_own_keywords(self):
        # A normalised line keeps its punctuation and loses its whitespace, so
        # `handle.Close()` is `I.I()` rather than `I(I)` and a call still reads
        # differently from a subscript.  The keyword table changes nothing about
        # that; it only decides which identifiers survive as words, which is the
        # whole point: `defer` and `range` are Go keywords the shared set has
        # never heard of, so a copied Go block folds them to `I` and stops
        # matching the block it was copied from.
        line = "defer handle.Close()"
        self.assertEqual(clones._normalise(line), "II.I()")
        self.assertEqual(clones._normalise(line, clones.keywords_for("go")), "deferI.I()")
        # Stated with no punctuation in the way: `for` is a keyword everywhere,
        # `range` only in Go.
        self.assertEqual(clones._normalise("for i := range items"), "forI:=II")
        self.assertEqual(
            clones._normalise("for i := range items", clones.keywords_for("go")), "forI:=rangeI"
        )

    def test_a_copied_go_block_still_matches_its_rename(self):
        original = _shape_body(1, length=20).replace("run_1", "collect")
        renamed = original.replace("collect", "gather")
        go = clones.keywords_for("go")
        self.assertTrue(clones.fingerprint(original, go))
        self.assertEqual(set(clones.fingerprint(original, go)), set(clones.fingerprint(renamed, go)))

    def test_the_default_is_unchanged_until_a_caller_names_a_language(self):
        # The fingerprints already in a ParseResult were computed without one,
        # so the default must stay the shared set or every drawn pair changes.
        source = _shape_body(2, length=20)
        self.assertEqual(clones.fingerprint(source), clones.fingerprint(source, None))
        self.assertEqual(clones.fingerprint(source), clones.fingerprint(source, clones._KEYWORDS))
        self.assertEqual(clones.keywords_for("go"), clones.LANGUAGE_KEYWORDS["go"])
        self.assertEqual(clones.keywords_for("brainfuck"), clones._KEYWORDS)


class StemLinkTests(TempRepoCase):
    def test_a_stem_many_folders_share_links_nothing(self):
        repo = self.scratch()
        _init(repo)
        for folder in ("alpha", "beta", "gamma"):
            _write(repo, f"pkg/{folder}/utils.py", f"def helper():\n    return '{folder}'\n")
        _write(repo, "tests/test_utils.py", "def test_helper():\n    assert True\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        by_rel = {f.rel: f for f in analysis.files}
        # Every `utils` is equally near the test, so the stem names none of them.
        self.assertFalse(analysis.flags.tests)
        for folder in ("alpha", "beta", "gamma"):
            self.assertEqual(by_rel[f"pkg/{folder}/utils.py"].tested_by, [])

    def test_the_nearest_of_several_sharing_a_stem_wins(self):
        repo = self.scratch()
        _init(repo)
        _write(repo, "pkg/alpha/utils.py", "def helper():\n    return 1\n")
        _write(repo, "pkg/beta/utils.py", "def helper():\n    return 2\n")
        _write(repo, "pkg/alpha/test_utils.py", "from pkg.alpha import utils\n\ndef test_helper():\n    assert utils.helper()\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        by_rel = {f.rel: f for f in analysis.files}
        self.assertEqual(by_rel["pkg/alpha/utils.py"].tested_by, ["pkg/alpha/test_utils.py"])
        self.assertEqual(by_rel["pkg/beta/utils.py"].tested_by, [])

    def test_a_prefix_stem_is_the_fallback_and_only_when_it_is_unique(self):
        repo = self.scratch()
        _init(repo)
        _write(repo, "lib/user.py", "def load():\n    return 1\n")
        _write(repo, "lib/session.py", "def load():\n    return 2\n")
        _write(repo, "tests/test_user_profile.py", "def test_load():\n    assert True\n")
        _write(repo, "tests/test_session_token.py", "def test_load():\n    assert True\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        by_rel = {f.rel: f for f in analysis.files}
        self.assertEqual(by_rel["lib/user.py"].tested_by, ["tests/test_user_profile.py"])
        self.assertEqual(by_rel["lib/session.py"].tested_by, ["tests/test_session_token.py"])


class FloorAttributionTests(TempRepoCase):
    def _repo(self) -> str:
        repo = self.scratch()
        _init(repo)
        branchy = "def untested_machine(value):\n" + "".join(
            f"    if value == {i} and value > {i - 1}:\n        value += 1\n" for i in range(9)
        ) + "    return value\n"
        _write(repo, "lib/__init__.py", "")
        _write(
            repo, "lib/engine.py",
            "def checked_in(value):\n    return value * 2\n\n"
            "def also_checked(value):\n    return value + 1\n\n" + branchy,
        )
        _write(
            repo, "tests/test_engine.py",
            "from lib import engine\n\n\n"
            "def test_checked_in():\n    assert engine.checked_in(2) == 4\n\n\n"
            "def test_also_checked():\n    assert engine.also_checked(2) == 3\n",
        )
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        return repo

    def test_a_linked_test_names_the_floors_it_reaches(self):
        analysis, _layout, _result = self.build_city(self._repo())
        by_rel = {f.rel: f for f in analysis.files}
        engine = by_rel["lib/engine.py"]
        self.assertEqual(engine.tested_floors, ["checked_in", "also_checked"])
        self.assertEqual(engine.untested_risky_floors, ["untested_machine"])
        self.assertGreaterEqual(engine.brace_complexity, 15)
        # A test that is not linked names nothing.
        self.assertEqual(by_rel["tests/test_engine.py"].tested_floors, [])

    def test_a_whole_floor_list_is_bounded(self):
        # The link here is by name only -- `test_wide.py` names `wide.py` -- so
        # the test does not have to import it, and what reaches `tested_floors`
        # is exactly the floor names the test's own text mentions.  40 floors,
        # 25 of them named: the list is the first `FLOOR_LIMIT` in floor order,
        # not all 25, and none of the floors is branchy enough to be called
        # risky-and-untested.
        repo = self.scratch()
        _init(repo)
        _write(repo, "lib/wide.py", "".join(f"def step_{i}(value):\n    return value + {i}\n\n\n" for i in range(40)))
        _write(
            repo, "tests/test_wide.py",
            "def test_steps():\n" + "".join(f"    assert step_{i}(0) == {i}\n" for i in range(25)),
        )
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        wide = {f.rel: f for f in analysis.files}["lib/wide.py"]
        self.assertEqual(wide.tested_by, ["tests/test_wide.py"])
        self.assertEqual(wide.tested_floors, [f"step_{i}" for i in range(testmap.FLOOR_LIMIT)])
        self.assertEqual(wide.untested_risky_floors, [])

    def test_no_linkable_test_leaves_the_floor_lists_empty(self):
        repo = self.scratch()
        _init(repo)
        _write(repo, "lib/alone.py", "def go():\n    return 1\n")
        _write(repo, "tests/test_nothing.py", "def test_x():\n    assert True\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        self.assertFalse(analysis.flags.tests)
        alone = {f.rel: f for f in analysis.files}["lib/alone.py"]
        self.assertEqual((alone.tested_floors, alone.untested_risky_floors), ([], []))


class NotSourceTests(TempRepoCase):
    def test_deployment_files_are_not_source_with_no_test_story(self):
        repo = self.scratch()
        _init(repo)
        _write(repo, "db/schema.sql", "CREATE TABLE users (id INTEGER PRIMARY KEY);\n" * 20)
        _write(repo, "scripts/install.sh", "#!/bin/sh\nset -eu\necho installing\n")
        _write(repo, "ui/Widget.vue", "<template><div/></template>\n<script>export default {}</script>\n")
        _write(repo, "ui/Panel.svelte", "<script>export let title;</script>\n<h1>{title}</h1>\n")
        _write(repo, "lib/thing.py", "def go():\n    return 1\n")
        _write(repo, "tests/test_thing.py", "from lib import thing\n\ndef test_go():\n    assert thing.go()\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        self.assertTrue(analysis.flags.tests)
        by_rel = {f.rel: f for f in analysis.files}
        # A real source with no test is still called untested, so this contrast
        # is the whole point: the four deployment files are simply not source.
        self.assertTrue(by_rel["lib/thing.py"].is_tested)
        for rel in ("db/schema.sql", "scripts/install.sh", "ui/Widget.vue", "ui/Panel.svelte"):
            self.assertFalse(by_rel[rel].is_untested, rel)
            self.assertEqual(by_rel[rel].tested_by, [], rel)

    def test_the_exclusion_list_covers_the_deployment_languages(self):
        from analyzer.testmap import NOT_SOURCE

        for language in ("sql", "shell", "vue", "svelte", "markdown", "json", "unknown"):
            self.assertIn(language, NOT_SOURCE, language)


if __name__ == "__main__":
    unittest.main()
