"""Parser tests: the numbers that decide building shape."""

from __future__ import annotations

import inspect
import json
import os
import resource
import sys
import tempfile
import time
import unittest

from support import TINY_TEMPLATE

from analyzer.parse import count_physical_lines, parse_file, parse_text
from analyzer.parse import brace as brace_mod
from analyzer.parse import markup as markup_mod
from analyzer.parse.brace import FLOOR_SPAN_CAP, parse_brace
from analyzer.parse.filenames import is_config_name, is_test_name
from analyzer.parse.tabular import count_json_rows
from support import TempRepoCase


class PythonParserTests(unittest.TestCase):
    def test_floors_and_documentation(self):
        path = os.path.join(TINY_TEMPLATE, "alpha", "main.py")
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        result = parse_text("main.py", source)

        names = [f.name for f in result.floors]
        self.assertEqual(names, ["documented", "Alpha", "described", "bare"])
        kinds = [f.kind for f in result.floors]
        self.assertEqual(kinds, ["function", "class", "method", "method"])
        depths = [f.depth for f in result.floors]
        self.assertEqual(depths, [0, 0, 1, 1])

        self.assertTrue(result.floors[0].doc.startswith("Add two numbers"))
        self.assertEqual(result.floors[3].doc, "")
        # Comments and docstrings are documentation, not code height.
        self.assertGreater(result.doc_lines, 0)
        self.assertLess(result.logical_loc, result.physical_lines)

    def test_complexity_and_entrypoint(self):
        source = (
            "import os\n"
            "from pkg.utils import helper\n\n\n"
            "def plain():\n"
            "    return 1\n\n\n"
            "def branchy(x):\n"
            "    if x:\n"
            "        for i in range(x):\n"
            "            if i and x:\n"
            "                return i\n"
            "    return 0\n\n\n"
            "def main():\n"
            "    return branchy(1)\n\n\n"
            'if __name__ == "__main__":\n'
            "    main()\n"
        )
        result = parse_text("run.py", source)
        by_name = {f.name: f for f in result.floors}
        self.assertEqual(by_name["plain"].complexity, 0)
        # if, for, if, BoolOp (`i and x`) inside branchy -> at least 4.
        self.assertGreaterEqual(by_name["branchy"].complexity, 4)
        self.assertTrue(by_name["main"].is_entrypoint)
        self.assertFalse(by_name["plain"].is_entrypoint)
        self.assertIn("os", result.imports)
        self.assertIn("pkg.utils.helper", result.imports)

    def test_relative_import_specifier_keeps_its_leading_dots(self):
        source = "from . import sibling\nfrom ..pkg import other\n"
        result = parse_text("mod.py", source)
        self.assertIn(".sibling", result.imports)
        self.assertIn("..pkg.other", result.imports)

    def test_from_import_carries_the_shorter_candidate_as_an_alt(self):
        """`from pkg import utils` is two files until something resolves it.

        The longer form stays in `imports` so every existing consumer is
        unchanged; `import_alts` is the package itself, for a resolver that
        would rather link `pkg/__init__.py` than `pkg/utils.py`.
        """
        source = (
            "import a.b.c\n"
            "from pkg import utils\n"
            "from . import sibling\n"
            "from ..pkg import other\n"
            "from star import *\n"
        )
        result = parse_text("mod.py", source)
        self.assertEqual(
            result.imports, ["a.b.c", "pkg.utils", ".sibling", "..pkg.other", "star"]
        )
        self.assertEqual(
            result.import_alts,
            {"pkg.utils": "pkg", ".sibling": ".", "..pkg.other": "..pkg"},
        )
        # Every alt is a key of imports: the map is a lookup, not a second list.
        self.assertTrue(set(result.import_alts) <= set(result.imports))
        # `import a.b.c` names a module, not a name in one, so it has no alt.
        self.assertNotIn("a.b.c", result.import_alts)

    def test_import_alts_default_to_empty_for_other_languages(self):
        self.assertEqual(parse_text("a.js", "function f() {}\n").import_alts, {})

    def test_broken_python_does_not_raise(self):
        result = parse_text("broken.py", "def f(:\n  pass\n")
        self.assertEqual(result.confidence, "low")
        self.assertTrue(result.parse_error)
        self.assertGreater(result.logical_loc, 0)

    def test_hash_inside_a_string_is_not_a_comment(self):
        source = 'x = "# not a comment"\n# real comment\ny = 1\n'
        result = parse_text("s.py", source)
        self.assertEqual(result.comment_lines, 1)

    def test_trailing_comment_lines_still_count_their_code(self):
        """#127 F1: a comment token on a code line must not delete the code."""
        # Hand: 1 code line + trailing comment -> 1. Before: 0.
        result = parse_text("t.py", "x=1  # hi\n")
        self.assertEqual(result.logical_loc, 1)
        self.assertEqual(result.comment_lines, 1)
        # Hand: five code lines, each with a trailing comment -> 5. Before: 0.
        source = "".join(f"x{i}={i}  # note\n" for i in range(5))
        self.assertEqual(parse_text("t.py", source).logical_loc, 5)
        # Hand: code+trailing (1) + comment-only (0) + plain code (1) + blank
        # (0) -> 2. Before: 1 (the trailing line was subtracted too).
        result = parse_text("t.py", "x=1  # hi\n# only\ny=2\n\n")
        self.assertEqual(result.logical_loc, 2)
        self.assertEqual(result.comment_lines, 2)
        # Hand: def (1) + return with trailing comment (1) -> 2. Before: 1.
        result = parse_text("t.py", "def f():\n    return 1  # hi\n")
        self.assertEqual(result.logical_loc, 2)
        self.assertEqual([f.name for f in result.floors], ["f"])

    def test_comment_only_lines_do_not_count(self):
        """#127 F1 converse: a line holding only a comment is not code."""
        # Hand: comment-only (0) + code (1) -> 1, unchanged by the fix.
        result = parse_text("t.py", "# just a comment\nx=1\n")
        self.assertEqual(result.logical_loc, 1)
        self.assertEqual(result.comment_lines, 1)
        # Hand: two code lines and one comment-only line -> 2 (the existing
        # #-in-string fixture: the `#` inside the string is not a comment).
        result = parse_text("s.py", 'x = "# not a comment"\n# real comment\ny = 1\n')
        self.assertEqual(result.logical_loc, 2)
        self.assertEqual(result.comment_lines, 1)

    def test_docstring_blank_is_subtracted_once(self):
        """#127 F2: a blank inside a docstring is one blank, not two."""
        # Hand: def (1) + return (1) = 2; the 3 docstring lines (one of them
        # blank) are documentation. Before: 1 (blank counted, then the whole
        # docstring span subtracted again).
        source = 'def f():\n    """line1\n\n    line3"""\n    return 1\n'
        result = parse_text("t.py", source)
        self.assertEqual(result.logical_loc, 2)
        self.assertEqual(result.doc_lines, 3)
        self.assertEqual([(f.name, f.line, f.end_line) for f in result.floors],
                         [("f", 1, 5)])
        # Hand: module docstring (0) + x=1 (1) -> 1. Before: 0.
        result = parse_text("t.py", '"""mod\n\nmore"""\nx=1\n')
        self.assertEqual(result.logical_loc, 1)
        self.assertEqual(result.doc_lines, 3)
        # Hand: class (1) + pass (1) -> 2. Before: 1.
        result = parse_text("t.py", 'class C:\n    """docs\n\n    more"""\n    pass\n')
        self.assertEqual(result.logical_loc, 2)
        # The committed tiny fixture: code lines are 4, 10, 13, 16, 18, 20, 21
        # -> 7. Before: 6 (line 6, the blank inside `documented`'s docstring,
        # was subtracted twice). Documentation lines are unchanged at 8.
        path = os.path.join(TINY_TEMPLATE, "alpha", "main.py")
        with open(path, encoding="utf-8") as fh:
            result = parse_text("main.py", fh.read())
        self.assertEqual(result.logical_loc, 7)
        self.assertEqual(result.comment_lines, 1)
        self.assertEqual(result.doc_lines, 8)
        self.assertEqual([f.name for f in result.floors],
                         ["documented", "Alpha", "described", "bare"])

    def test_a_shared_def_and_docstring_line_still_counts(self):
        """#127 F2 shared line: the def line is code even when the docstring
        lives on it."""
        # Hand: the single line carries `def f():` plus the docstring -> 1.
        # Before: 0 (the whole line was subtracted as docstring).
        result = parse_text("t.py", 'def f(): """doc"""\n')
        self.assertEqual(result.logical_loc, 1)
        self.assertEqual([(f.name, f.line, f.end_line) for f in result.floors],
                         [("f", 1, 1)])
        # Hand: class line + pass -> 2 is false here; the class line alone -> 1.
        result = parse_text("t.py", 'class C: """d"""\n')
        self.assertEqual(result.logical_loc, 1)
        result = parse_text("t.py", 'async def f(): """d"""\n')
        self.assertEqual(result.logical_loc, 1)
        # Hand: docstring then `; pass` on one line -> the line counts once.
        result = parse_text("t.py", 'def f(): """doc"""; pass\n')
        self.assertEqual(result.logical_loc, 1)
        # Hand: a docstring-only line with a trailing comment is still only
        # documentation (def + return -> 2); the comment does not make the
        # docstring line code.
        result = parse_text("t.py", 'def f():\n    """docs"""  # hi\n    return 1\n')
        self.assertEqual(result.logical_loc, 2)
        self.assertEqual(result.doc_lines, 1)
        # Hand: a multi-line docstring opening on the def line counts that
        # line (def) and not its continuation line -> 1.
        result = parse_text("t.py", 'def f(): """a\n    b"""\n')
        self.assertEqual(result.logical_loc, 1)

    def test_plain_multiline_string_lines_count_as_code(self):
        """#127 scope pin: only docstrings are documentation; an ordinary
        multi-line string is code on every line it spans, blank included."""
        # Hand: assignment spans lines 1-3 (line 2 is blank but inside the
        # string value) plus y=1 -> 4. Before: 3 (the in-string blank was
        # subtracted as a blank line).
        result = parse_text("t.py", 'x = """a\n\nb"""\ny=1\n')
        self.assertEqual(result.logical_loc, 4)
        self.assertEqual(result.doc_lines, 0)
        # Hand: a bare string that is not a docstring (not first in its body)
        # is code -> 3 lines, all code.
        result = parse_text("t.py", 'x=1\n"""not a docstring"""\ny=2\n')
        self.assertEqual(result.logical_loc, 3)
        self.assertEqual(result.doc_lines, 0)

    def test_complexity_nodes_match_the_documented_promise(self):
        """#127 criterion 3: the promise names With/Match too, and the count
        is one node each (a BoolOp chain and a Try are single nodes)."""
        with_src = "def f():\n    with open('x') as fh:\n        return fh.read()\n"
        result = parse_text("t.py", with_src)
        self.assertEqual(result.floors[0].complexity, 1)
        try_src = (
            "def f():\n    try:\n        x()\n    except A:\n        pass\n"
            "    except B:\n        pass\n"
        )
        result = parse_text("t.py", try_src)
        self.assertEqual(result.floors[0].complexity, 1)
        result = parse_text("t.py", "def f():\n    return a and b and c\n")
        self.assertEqual(result.floors[0].complexity, 1)

    # -- Z-254 ------------------------------------------------------------
    def test_a_match_statement_is_reported_not_silently_flattened(self):
        """A 3.10 `match` is a SyntaxError on 3.9, native on 3.10+.

        On pre-3.10 interpreters the rewrite branch must be honest: floors
        whose complexity reflects the case count, or `confidence == "low"`
        with a note naming `match`.  What is not honest there -- and not
        acceptable -- is the generic fallback's answer: `high` confidence,
        no floors, and no imports, which makes the module an import-graph
        leaf, an orphan and a pass-through at once.

        On 3.10+ the statement parses natively, so the floors, complexity
        and imports survive at `high` confidence with no re-reading note.
        """
        source = (
            "import os\n"
            "\n"
            "\n"
            "def dispatch(cmd):\n"
            "    match cmd:\n"
            '        case "go":\n'
            "            return 1\n"
            '        case "stop":\n'
            "            return 0\n"
            "        case _:\n"
            "            raise ValueError(cmd)\n"
        )
        result = parse_text("dispatch.py", source)
        names = [f.name for f in result.floors]
        self.assertIn("dispatch", names, "a match must not delete the floor plan")
        if sys.version_info >= (3, 10):
            self.assertEqual(result.confidence, "high")
            self.assertEqual(result.parse_error, "")
        else:
            self.assertNotEqual(result.confidence, "high")
            self.assertIn("match", result.parse_error)
        by_name = {f.name: f for f in result.floors}
        # Three arms plus the statement itself: at least one decision point
        # per arm, whether they came from ast.match_case or the rewrite.
        self.assertGreaterEqual(by_name["dispatch"].complexity, 3)
        # The re-read keeps the plan real: the import survived.
        self.assertIn("os", result.imports)

    def test_a_match_statement_keeps_the_floor_spans_it_declares(self):
        """The rewrite is line-for-line, so `dispatch` still brackets its own
        `match` -- a re-reading that moved the line numbers would be a lie."""
        source = (
            "def dispatch(cmd):\n"
            "    match cmd:\n"
            '        case "go":\n'
            "            return 1\n"
            "        case _:\n"
            "            return 0\n"
        )
        result = parse_text("dispatch.py", source)
        floor = next(f for f in result.floors if f.name == "dispatch")
        self.assertEqual(floor.line, 1)
        self.assertEqual(floor.end_line, 6)
        self.assertEqual(floor.loc, 6)

    def test_a_broken_file_that_is_not_a_match_still_degrades(self):
        """The fallback must not claim to have read a file it could not."""
        result = parse_text("broken.py", "def f(:\n  pass\n")
        self.assertEqual(result.confidence, "low")
        self.assertTrue(result.parse_error)
        self.assertEqual(result.floors, [])

    def test_a_match_inside_a_docstring_is_left_alone(self):
        """A module that *documents* a match statement is not one."""
        source = (
            '"""\n'
            "match cmd:\n"
            '    case "go":\n'
            "        pass\n"
            '"""\n'
            "\n"
            "\n"
            "def plain():\n"
            "    return 1\n"
        )
        result = parse_text("doc.py", source)
        self.assertEqual([f.name for f in result.floors], ["plain"])
        self.assertEqual(result.confidence, "high")
        self.assertEqual(result.parse_error, "")


class NotebookTests(unittest.TestCase):
    def test_cell_source_sets_height_and_outputs_are_ignored(self):
        path = os.path.join(TINY_TEMPLATE, "beta", "notebook.ipynb")
        result = parse_file(path, "notebook.ipynb", False)

        self.assertEqual(result.language, "notebook")
        # Two code cells: one with a comment and a def, one with a call.
        self.assertGreaterEqual(result.logical_loc, 3)
        # A markdown cell plus a comment are documentation.
        self.assertGreater(result.doc_lines, 0)
        kinds = [f.kind for f in result.floors]
        self.assertIn("cell", kinds)
        self.assertIn("heading", kinds)

    def test_bloated_outputs_do_not_inflate_height(self):
        """The whole point: notebook bytes are a lie."""
        # A notebook with a 400 KB base64 PNG output and three lines of code.
        blob = "A" * 400_000
        doc = {
            "cells": [
                {
                    "cell_type": "code",
                    "metadata": {},
                    "outputs": [{"data": {"image/png": blob}, "output_type": "display_data"}],
                    "source": ["import os\n", "\n", "print(os.getcwd())\n"],
                }
            ],
            "metadata": {},
            "nbformat": 4,
        }
        with tempfile.NamedTemporaryFile("w", suffix=".ipynb", delete=False) as fh:
            json.dump(doc, fh)
            path = fh.name
        self.addCleanup(os.unlink, path)

        size = os.path.getsize(path)
        result = parse_file(path, "bloated.ipynb", False)
        self.assertGreater(size, 400_000)
        self.assertEqual(result.logical_loc, 2)  # `print(...)` and the import
        self.assertLess(result.logical_loc, size / 10_000)


class MarkupTests(unittest.TestCase):
    def test_markdown_heading_tree(self):
        source = "# Title\n\ntext\n\n## Sub\n\n```\ncode not prose\n```\n"
        result = parse_text("a.md", source)
        self.assertEqual([f.name for f in result.floors], ["Title", "Sub"])
        self.assertEqual([f.depth for f in result.floors], [0, 1])
        # Fenced code is not counted as prose documentation.
        self.assertGreater(result.doc_lines, 0)

    def test_html_headings_and_inline_script_functions(self):
        path = os.path.join(TINY_TEMPLATE, "delta gamma", "thing.js")
        with open(path, encoding="utf-8") as fh:
            script = fh.read()

        html = (
            "<html><body>\n<h1>Lesson</h1>\n<h2>Part</h2>\n"
            "<script>\n" + script + "\n</script>\n"
            "<p>Some visible prose.</p>\n</body></html>\n"
        )
        result = parse_text("lesson.html", html)
        self.assertEqual(result.language, "html")
        names = [f.name for f in result.floors]
        self.assertIn("Lesson", names)
        self.assertIn("Part", names)
        # IIFE-wrapped functions must still be found.
        self.assertIn("makeThing", names)
        self.assertIn("describe", names)

    def test_inline_script_floors_keep_complexity_and_entrypoint(self):
        """#42 / Z-248: an inline `<script>` floor keeps every field.

        Hand table.  The script body is ``"\\n" + script`` (the `<script>` tag
        ends in a newline on page line 3, so body line 1 is page line 4 and
        the lift offset is 2, because `parse_html` numbers the body from the
        line the body starts on less one):

        ====================  =====  =====  ====  =====  ============  ======
        floor                 page   end    loc   depth  complexity    entry
        ====================  =====  =====  ====  =====  ============  ======
        ``Title`` heading     2      2      1     0      0 (heading)   False
        ``f``                 4      9      6     0      2: two `if`   False
        ``main``              10     15     6     0      2: `for`+`if` True
        ====================  =====  =====  ====  =====  ============  ======

        Complexity is `brace._complexity_of_lines`: keywords ``if|for|
        foreach|while|catch|case`` plus operators ``&&``/``||``/``??`` over
        the masked span.  ``f`` has exactly two `if`s and no operator;
        ``main`` has one `for` and one `if`.  `is_entrypoint` is the brace
        scanner's rule (name in ``("main", "run")``), so only ``main``
        carries it.  Heading floors keep the defaults (0 / False / False):
        nothing is invented for them.

        Height invariance (rule 11): the page has 17 lines, all non-blank,
        so ``logical_loc`` is 17 and ``height_for("html", 17)`` is
        ``6.0 + 3.20 * sqrt(17)`` = 19.1939...  Carrying the three dropped
        fields must not move it: `height_for` at `metrics.py:177` reads
        only ``(language, logical_loc, rows, is_binary)``.
        """
        import dataclasses
        import math

        from analyzer.metrics import height_for
        from analyzer.parse.brace import parse_brace

        script_lines = [
            "function f(a, b) {",
            "  if (a) {",
            "    if (b) {",
            "    }",
            "  }",
            "}",
            "function main() {",
            "  for (let i = 0; i < 3; i++) {",
            "    if (i > 1) {",
            "    }",
            "  }",
            "}",
        ]
        script = "\n".join(script_lines) + "\n"
        html = (
            "<html><body>\n"
            "<h1>Title</h1>\n"
            "<script>\n"
            + script
            + "</script>\n"
            "</body></html>\n"
        )
        result = parse_text("page.html", html)
        by_name = {f.name: f for f in result.floors}
        self.assertEqual(set(by_name), {"Title", "f", "main"})

        inner = {f.name: f for f in parse_brace("\n" + script, "javascript").floors}
        # Field-by-field: every field of the inner Floor is carried, with
        # only line/end_line re-based by the lift offset (+2, see above).
        for name in ("f", "main"):
            lifted, source = by_name[name], inner[name]
            for fld in dataclasses.fields(lifted):
                expected = getattr(source, fld.name)
                if fld.name in ("line", "end_line"):
                    expected += 2
                self.assertEqual(
                    getattr(lifted, fld.name), expected,
                    "%s.%s: lifted %r != inner %r" % (name, fld.name, getattr(lifted, fld.name), expected),
                )
        # The hand values, not just inner==lifted: the inner reading itself
        # must be the table above.
        self.assertEqual((by_name["f"].line, by_name["f"].end_line, by_name["f"].loc), (4, 9, 6))
        self.assertEqual(by_name["f"].complexity, 2)
        self.assertFalse(by_name["f"].is_entrypoint)
        self.assertFalse(by_name["f"].truncated)
        self.assertEqual((by_name["main"].line, by_name["main"].end_line, by_name["main"].loc), (10, 15, 6))
        self.assertEqual(by_name["main"].complexity, 2)
        self.assertTrue(by_name["main"].is_entrypoint)
        # Heading floors are untouched by the carry.
        self.assertEqual((by_name["Title"].complexity, by_name["Title"].is_entrypoint, by_name["Title"].truncated), (0, False, False))
        # Height invariance: 17 non-blank lines, and height reads only them.
        self.assertEqual(result.logical_loc, 17)
        self.assertEqual(
            height_for(result.language, result.logical_loc, result.rows, False),
            6.0 + 3.20 * math.sqrt(17),
        )

    def test_inline_script_floors_keep_truncated(self):
        """#42: a capped inline floor keeps `truncated` when lifted.

        Hand table: the body is ``"\\n" + src`` where ``src`` is one
        unclosed         ``function huge() {`` plus ``FLOOR_SPAN_CAP + 5`` tail
        lines (2,006 lines).  The brace walk stops at line
        ``1 + FLOOR_SPAN_CAP`` of the body-relative span, so inner ``huge``
        is ``line 2 .. end_line 2002, loc 2001, truncated True`` (the
        leading newline shifts every inner line by one).  The page puts the
        body on line 3 (``<html><body>`` / ``<script>`` / body), so the
        lift offset is 1 and the lifted floor is ``3 .. 2003`` with the
        same ``loc`` and the same flag.  Page lines: 6 wrapper lines, of
        which ``<script>`` shares none, so ``logical_loc`` is 2010 and the
        carried flag does not feed height (see the sibling test).
        """
        huge_src = "function huge() {\n" + "  doWork();\n" * (FLOOR_SPAN_CAP + 5)
        html = "<html><body>\n<script>\n" + huge_src + "</script>\n</body></html>\n"
        result = parse_text("page.html", html)
        self.assertEqual(len(result.floors), 1)
        lifted = result.floors[0]
        self.assertEqual(lifted.name, "huge")
        self.assertEqual((lifted.line, lifted.end_line, lifted.loc), (3, FLOOR_SPAN_CAP + 3, FLOOR_SPAN_CAP + 1))
        self.assertTrue(lifted.truncated)
        self.assertEqual(result.logical_loc, 2010)

    def test_html_pages_carry_debt_and_fingerprints(self):
        """#42 / Z-248 acceptance 3: page debt and fingerprints are combined.

        Hand table.  The page has 8 lines, all non-blank, so
        ``logical_loc`` is 8.  Comments: one HTML comment (page line 2) and
        one ``//`` comment inside the script (page line 5); `_HTML_COMMENT`
        counts 1, so ``comment_lines``/``doc_lines`` keep their existing
        readings (1 and 2: one prose line, `<h1>Title</h1>`, plus the
        comment).  Debt is `scan_debt` over the whole page source: the
        marker must be the first word after the comment opener (or carry a
        colon), so ``<!-- TODO: trim the widget -->`` yields
        ``(2, "TODO", "trim the widget")`` and ``// FIXME: broken`` on
        page line 5 yields ``(5, "FIXME", "broken")``.  The script's
        ``function f`` sits on page line 6 with one `if`, so the lifted
        floor reads complexity 1 (carried per the sibling test).

        Fingerprints: a page repeated enough to normalise -- twelve
        ``<p>section N ...</p>`` lines plus the heading -- fingerprints
        non-empty under the javascript keyword table (the only table an
        HTML file can name; `html` is not in `clones.LANGUAGE_KEYWORDS`,
        so `keywords_for("html")` returns the shared set, which the JS
        table extends -- same hashes either way on this fixture).  A
        three-line page fingerprints to nothing (fewer than `K_LINES`
        normalisable lines).  At base both lists are empty because `html`
        is not in `CODE_LANGUAGES`, so `parse_text` never scans one.
        """
        from analyzer.clones import fingerprint, keywords_for

        html = (
            "<html><body>\n"
            "<!-- TODO: trim the widget -->\n"
            "<h1>Title</h1>\n"
            "<script>\n"
            "// FIXME: broken\n"
            "function f() { if (a) { return 1; } }\n"
            "</script>\n"
            "</body></html>\n"
        )
        result = parse_text("a.html", html)
        self.assertEqual(result.logical_loc, 8)
        self.assertEqual((result.comment_lines, result.doc_lines), (1, 2))
        self.assertEqual(result.debt, [(2, "TODO", "trim the widget"), (5, "FIXME", "broken")])
        self.assertEqual(result.debt_markers, 2)
        by_name = {f.name: f for f in result.floors}
        self.assertEqual(by_name["f"].complexity, 1)
        self.assertEqual(by_name["f"].line, 6)

        page = (
            "<html><body>\n"
            "<h1>Report</h1>\n"
            + "".join(
                "<p>section %d carries enough prose words to normalise well above the minimum length</p>\n" % i
                for i in range(12)
            )
            + "</body></html>\n"
        )
        repeated = parse_text("b.html", page)
        self.assertTrue(repeated.fingerprints)
        self.assertEqual(repeated.fingerprints, fingerprint(page, keywords_for("javascript")))
        tiny = parse_text("c.html", "<html><body>\n<h1>T</h1>\n</body></html>\n")
        self.assertEqual(tiny.fingerprints, [])

    def test_html_floor_lines_are_the_page_lines(self):
        """Every floor, heading or script function, sits where it sits.

        Headings are collected first and script functions after, so the floor
        list is grouped by kind rather than sorted by line.
        """
        html = (
            "<h1>One</h1>\n"
            "<h2>Two</h2>\n"
            "<script>\nfunction a() {\n  return 1;\n}\n</script>\n"
            "<h3>Three</h3><script>function b() { return 2; }</script>\n"
        )
        result = parse_text("page.html", html)
        self.assertEqual(
            [(f.kind, f.name, f.line) for f in result.floors],
            [
                ("heading", "One", 1),
                ("heading", "Two", 2),
                ("heading", "Three", 8),
                ("function", "a", 4),
                ("function", "b", 8),
            ],
        )

    def test_html_does_not_count_newlines_per_match(self):
        """A page with many headings is the quadratic case: counting newlines
        up to each match is O(len) apiece.  One pass up front, then a bisect."""
        self.assertNotIn(
            "source.count(", inspect.getsource(markup_mod),
            "parse_html must not scan the source for newlines once per match",
        )

        def page(sections: int) -> str:
            parts = ["<html><body>\n"]
            for i in range(sections):
                parts.append(f"<h2 id='s{i}'>Section {i}</h2>\n")
                parts.append(f"<p>Prose for section {i}, long enough to matter.</p>\n" * 4)
            parts.append("</body></html>\n")
            return "".join(parts)

        source = page(4000)
        started = time.time()
        result = parse_text("big.html", source)
        elapsed = time.time() - started

        self.assertEqual(len(result.floors), 4000)
        self.assertEqual(result.floors[0].line, 2)
        self.assertEqual(result.floors[-1].name, "Section 3999")
        # Was 12.5s for 8,000 sections before the newline table; the bound is
        # loose on purpose so this cannot flake on a loaded machine.
        self.assertLess(elapsed, 5.0)


class BraceScannerTests(unittest.TestCase):
    def test_iife_functions_are_floors(self):
        path = os.path.join(TINY_TEMPLATE, "delta gamma", "thing.js")
        result = parse_file(path, "thing.js", False)
        names = [f.name for f in result.floors]
        self.assertIn("makeThing", names)
        self.assertIn("describe", names)
        self.assertEqual(result.confidence, "medium")

    def test_declarations_inside_strings_are_not_floors(self):
        source = 'const s = "function notReal() {}";\nfunction real() {}\n'
        result = parse_text("x.js", source)
        names = [f.name for f in result.floors]
        self.assertEqual(names, ["real"])

    def test_comment_only_lines_are_counted(self):
        source = "// one\n// two\nfunction f() {}\n"
        result = parse_text("x.js", source)
        self.assertEqual(result.comment_lines, 2)
        self.assertEqual(result.logical_loc, 1)

    def test_multiline_block_comment_interior_is_not_code(self):
        """#128: every line a ``/* … */`` block covers is a comment line.

        Hand table (lines = ``splitlines()``; logical = lines - blank -
        comment, with a blank *inside* a block counted once as comment):

        ===========================  =====  =======  =======
        fixture                      lines  logical  comment
        ===========================  =====  =======  =======
        ``/*a`` / ``b`` / ``c*/`` / ``function f(){}``
                                   4        1        3   (filed: 3/1)
        ``/*a`` / ``b*/`` / code     3        1        2   (filed: 2/1)
        ``/*a`` / blank / ``c*/`` / code
                                   4        1        3   (blank not double-counted)
        ``/*a`` / blank / blank / ``c*/`` / code
                                   5        1        4
        ===========================  =====  =======  =======

        The carry mirrors ``markup.py``'s stylesheet ``inside_comment``
        semantics; the stylesheet shape is pinned by ``StylesheetTests``
        and re-asserted below so this change cannot move it silently.
        """
        cases = [
            # (source, hand logical, hand comment_lines)
            ("/*a\nb\nc*/\nfunction f(){}", 1, 3),
            ("/*a\nb*/\nfunction f(){}", 1, 2),
            ("/* one */\nfunction f(){}", 1, 1),
            ("/*a\n\nc*/\nfunction f(){}", 1, 3),
            ("/*a\n\n\nc*/\nfunction f(){}", 1, 4),
            ("/*\n\n*/", 0, 3),  # comment-only file: interior blank once
        ]
        for source, logical, comment in cases:
            with self.subTest(source=source):
                result = parse_brace(source, "javascript")
                self.assertEqual(result.logical_loc, logical)
                self.assertEqual(result.comment_lines, comment)
                self.assertEqual(result.doc_lines, comment)
        # The filed counterexample, floors included: the function is on
        # line 4 either way -- only its height accounting moved.
        result = parse_brace("/*a\nb\nc*/\nfunction f(){}", "javascript")
        self.assertEqual([(f.name, f.line, f.end_line) for f in result.floors],
                         [("f", 4, 4)])
        # Stylesheet (shared /* */ shape, separate reader): unchanged.
        sheet = parse_text("s.css", "/*a\nb\nc*/\n.x { color: red; }\n")
        self.assertEqual((sheet.logical_loc, sheet.comment_lines), (1, 3))
        sheet = parse_text("s.css", "/*a\n\nc*/\n.x { color: red; }\n")
        self.assertEqual((sheet.logical_loc, sheet.comment_lines), (1, 3))

    def test_unterminated_block_masks_to_eof_like_terminated(self):
        """CLAUDE invariant: an unterminated ``/*`` masks to EOF exactly as a
        terminated one masks its comment -- same ``logical_loc`` for the
        single-line-tail case, ``confidence`` demoted to ``"low"``.

        Hand: 3 code lines + 1 comment line = logical 3, comment 1, both
        ways; only the verdict differs.  And the comment-only pair with no
        trailing newline: 3 lines, logical 0, comment 3, both ways.
        """
        terminated = "function first() {\n  return 1;\n}\n/* closes */\n"
        unterminated = "function first() {\n  return 1;\n}\n/* never closes\n"
        a = parse_brace(terminated, "javascript")
        b = parse_brace(unterminated, "javascript")
        self.assertEqual((a.logical_loc, a.comment_lines, a.confidence), (3, 1, "medium"))
        self.assertEqual((b.logical_loc, b.comment_lines, b.confidence), (3, 1, "low"))
        self.assertFalse(b.balanced)
        self.assertIn("unterminated block comment", b.parse_error)
        self.assertEqual([(f.name, f.line, f.end_line) for f in a.floors],
                         [(f.name, f.line, f.end_line) for f in b.floors])

        a = parse_brace("/*a\nb\nc*/", "javascript")
        b = parse_brace("/*a\nb\nc", "javascript")
        self.assertEqual((a.logical_loc, a.comment_lines), (0, 3))
        self.assertEqual((b.logical_loc, b.comment_lines), (0, 3))
        self.assertEqual(b.confidence, "low")
        self.assertFalse(b.balanced)

    def test_block_comment_sharing_lines_with_code_keeps_the_code(self):
        """A block that opens or closes on a code line does not eat the code.

        Hand: ``x = 1; /*a`` / ``b`` / ``c*/ y = 2;`` -- lines 1 and 3 carry
        code, line 2 is comment-only: logical 2, comment 1.  And a block
        closing into code on the same line: ``/*a`` / ``b*/ function f(){}``
        -- line 1 comment-only, line 2 code: logical 1, comment 1, floor
        ``f`` on line 2.
        """
        result = parse_brace("x = 1; /*a\nb\nc*/ y = 2;", "javascript")
        self.assertEqual((result.logical_loc, result.comment_lines), (2, 1))
        result = parse_brace("/*a\nb*/ function f(){}", "javascript")
        self.assertEqual((result.logical_loc, result.comment_lines), (1, 1))
        self.assertEqual([(f.name, f.line, f.end_line) for f in result.floors],
                         [("f", 2, 2)])

    def test_final_line_comment_without_newline_is_counted(self):
        """The last line has no ``\\n`` to flush it, but it is still a line.

        Hand: ``// hi`` alone -- logical 0, comment 1.  Code then a trailing
        ``//`` tail with no newline -- logical 1, comment 1.
        """
        result = parse_brace("// hi", "javascript")
        self.assertEqual((result.logical_loc, result.comment_lines), (0, 1))
        result = parse_brace("function f(){}\n// tail", "javascript")
        self.assertEqual((result.logical_loc, result.comment_lines), (1, 1))

    def test_braces_inside_a_regex_literal_do_not_move_the_depth(self):
        """`s.replace(/{/g, "")` used to drop every later declaration.

        A regex is a value, not code: its braces must be masked like a string's,
        or the depth never comes back and the rest of the file reads as nested.
        """
        source = (
            "const OPEN = /[{}]/;\n"
            "const RE = /a{2,3}b/;\n"
            "function first(s) {\n"
            "  return s.replace(/{/g, '');\n"
            "}\n"
            "function second(s) {\n"
            "  return s.replace(/}/g, '');\n"
            "}\n"
            "const half = total / 2;\n"
            "function third(x) {\n"
            "  return /x/.test(half) && x / 2 > 1;\n"
            "}\n"
        )
        result = parse_text("x.js", source)
        self.assertEqual([f.name for f in result.floors], ["first", "second", "third"])
        # Division is still division: a `/` with no closing one on the line
        # cannot be a regex, and the line is left alone.
        self.assertEqual(result.logical_loc, 12)

    def test_regex_literal_is_not_swallowed_when_it_never_closes(self):
        """A `/` that opens nothing is division; masking to the next `/` would
        eat real declarations."""
        source = (
            "function ratio(x, y) {\n"
            "  return x\n"
            "    / y\n"
            "    / z;\n"
            "}\n"
            "function other() {\n"
            "  return 1;\n"
            "}\n"
        )
        result = parse_text("x.js", source)
        self.assertEqual([f.name for f in result.floors], ["ratio", "other"])

    def test_brace_scanner_is_not_regex_aware_outside_js(self):
        # A `/` in a Java comment is a comment, braces and all.
        source = "class A {\n  // a stray { in a comment\n  int f() { return 1; }\n}\n"
        result = parse_text("A.java", source)
        self.assertEqual([f.name for f in result.floors], ["A"])

    def test_unbalanced_braces_bound_the_floor_scan_and_drop_confidence(self):
        """Braces that never balance: the extent search must not run to EOF
        for every floor, and a file where nothing could be bounded is not
        reported at medium confidence."""
        tail = "  doWork();\n" * (FLOOR_SPAN_CAP + 500)
        source = "function huge() {\n" + tail  # no closing brace at all
        started = time.time()
        result = parse_brace(source, "javascript")
        elapsed = time.time() - started

        self.assertEqual([f.name for f in result.floors], ["huge"])
        self.assertEqual(result.confidence, "low")
        # The walk stopped at the cap instead of at the end of the file, so the
        # end_line is the last line read and the floor says it is a bound.
        self.assertTrue(result.floors[0].truncated)
        self.assertEqual(result.floors[0].end_line, 1 + FLOOR_SPAN_CAP)
        self.assertIn("1 of 1 floors", result.parse_error)
        self.assertLess(elapsed, 5.0)
        # A file that ends N levels deep is a fault in the file, and since
        # IMP-009 it is named as one instead of reading as balanced.
        self.assertFalse(result.balanced)
        self.assertIn("never closed", result.parse_error)

    def test_a_bounded_floor_keeps_medium_confidence(self):
        source = (
            "function small() {\n"
            "  if (x) {\n"
            "    return 1;\n"
            "  }\n"
            "}\n"
            "function after() {\n"
            "  return 2;\n"
            "}\n"
        )
        result = parse_text("x.js", source)
        self.assertEqual(result.confidence, "medium")
        # `end_line` is the last line of the floor, inclusive: `small` is lines
        # 1-5 and `after` is lines 6-8, closing brace included in both.
        self.assertEqual([(f.name, f.line, f.end_line) for f in result.floors],
                         [("small", 1, 5), ("after", 6, 8)])
        self.assertEqual([f.loc for f in result.floors], [5, 3])
        self.assertEqual(result.parse_error, "")

    # -- Z-246 ------------------------------------------------------------
    def test_an_unterminated_block_comment_does_not_silently_delete_floors(self):
        """One `/*` with no `*/` masks the rest of the file.

        The declarations after it really are inside a comment, so the parser
        cannot see them -- but the report must not read as though the file has
        one function and a `medium` rating.  The rating drops and the note names
        the construct.
        """
        source = (
            "function first() {\n"
            "  return 1;\n"
            "}\n"
            "/* a comment that never closes\n"
            "function second() {\n"
            "  return 2;\n"
            "}\n"
        )
        result = parse_text("x.js", source)
        self.assertEqual([f.name for f in result.floors], ["first"])
        self.assertFalse(result.balanced)
        self.assertEqual(result.confidence, "low")
        self.assertIn("unterminated block comment", result.parse_error)
        # The file was not read to its end, which is what `balanced` says.
        self.assertNotIn("truncated", result.parse_error)

    def test_a_nested_backtick_does_not_move_the_depth(self):
        """`` `a ${`b{`} c` `` used to close the outer template on the inner
        backtick, read `} c` as code, and leave the depth one too high for the
        rest of the file -- which deleted every declaration after it."""
        source = (
            "const label = `a ${`b{`} c`;\n"
            "function first() {\n"
            "  return label;\n"
            "}\n"
            "function second() {\n"
            "  return 2;\n"
            "}\n"
        )
        result = parse_text("x.js", source)
        self.assertEqual([f.name for f in result.floors], ["first", "second"])
        self.assertTrue(result.balanced)
        self.assertEqual(result.confidence, "medium")

    def test_an_escaped_brace_in_a_regex_after_a_paren_is_masked(self):
        """`if (x) /\\{/.test(s)` is a statement, not a division.

        The `/` after a control header's `)` opens a regex literal, and its
        escaped brace is masked with it.  Read as division, that one `\\{` moved
        the depth, `after` sat one level too deep and every declaration after it
        was dropped from the floor plan.  Only the `\\{` case is used: a `\\}` in
        the next line would have cancelled the depth by accident and the test
        would pass on the bug it is about.
        """
        source = (
            "function checks(x, s) {\n"
            "  if (x) /\\{/.test(s);\n"
            "  return s;\n"
            "}\n"
            "function after(x) {\n"
            "  return x + 1;\n"
            "}\n"
        )
        result = parse_text("x.js", source)
        self.assertEqual([f.name for f in result.floors], ["checks", "after"])
        self.assertEqual(result.confidence, "medium")
        # Seven non-blank, non-comment lines: the regex literal is code.
        self.assertEqual(result.logical_loc, 7)

    def test_every_control_header_may_be_followed_by_a_regex(self):
        """The rule is about the header, not about `if` in particular."""
        for keyword, header in (
            ("if", "if (x)"), ("while", "while (x)"),
            ("for", "for (const v of x)"), ("switch", "switch (x)"),
        ):
            source = (
                f"function {keyword}Case(x, s) {{\n"
                f"  {header} /\\{{/.test(s);\n"
                "  return s;\n"
                "}\n"
                "function after(x) {\n"
                "  return x + 1;\n"
                "}\n"
            )
            with self.subTest(keyword=keyword):
                result = parse_text("x.js", source)
                self.assertEqual(
                    [f.name for f in result.floors], [f"{keyword}Case", "after"]
                )

    def test_a_division_after_a_paren_is_still_division(self):
        """The control-header rule must not turn every `) /` into a regex."""
        source = (
            "function ratio(a, b) {\n"
            "  return (a + b) / 2;\n"
            "}\n"
            "function other() {\n"
            "  return 1;\n"
            "}\n"
        )
        result = parse_text("x.js", source)
        self.assertEqual([f.name for f in result.floors], ["ratio", "other"])
        self.assertEqual(result.logical_loc, 6)

    # -- Z-247 ------------------------------------------------------------
    def test_one_capped_floor_does_not_demote_the_others(self):
        """A condemned balcony is not a condemned building.

        One floor that runs past FLOOR_SPAN_CAP used to set the rating for the
        whole file, so a 200-function file was "low" because of one of them.
        The floor carries `truncated`; the file keeps its rating and names how
        many floors it could not bound.
        """
        bounded = "function ok() {\n  return 1;\n}\n"
        tail = "  doWork();\n" * (FLOOR_SPAN_CAP + 10)
        # The last floor's closing brace sits past the cap, so the walk still
        # cannot find it and the file is balanced -- which is the whole point of
        # this fixture: only the cap may condemn it, not a fault in the source.
        source = (
            bounded
            + "function firstOk() {\n  return 2;\n}\n"
            + "function unclosed() {\n" + tail + "}\n"
        )
        result = parse_brace(source, "javascript")
        by_name = {floor.name: floor for floor in result.floors}

        self.assertEqual(sorted(by_name), ["firstOk", "ok", "unclosed"])
        self.assertFalse(by_name["ok"].truncated)
        self.assertEqual(by_name["ok"].end_line, 3)
        self.assertFalse(by_name["firstOk"].truncated)
        self.assertEqual(by_name["firstOk"].end_line, 6)
        self.assertTrue(by_name["unclosed"].truncated)
        # One of three floors was cut, and two of three were read exactly, so
        # the file is not condemned.
        self.assertEqual(result.confidence, "medium")
        self.assertIn("1 of 3 floors", result.parse_error)
        self.assertIn(str(FLOOR_SPAN_CAP), result.parse_error)
        self.assertTrue(result.balanced)


class UnbalancedBraceTests(unittest.TestCase):
    """IMP-009: braces that do not balance are reported, not absorbed.

    `_strip` clamped brace depth at zero, so a `}` with nothing to close quietly
    became a no-op and the file reported `balanced=True` at `confidence="medium"`
    -- the same verdict a correct file gets.  Every number the clamp feeds (floor
    extents, floor counts, and through them building heights) was therefore
    computed from depths the file does not have, and no reader could tell.

    The clamp stays, because it is load-bearing: `base` is the shallowest depth
    any declaration was found at, so an unclamped dip drags `base` below the
    file's own top level and deletes the floors above it (measured: one stray `}`
    after `class Store` cost the plan the `Store` floor entirely).  What changed
    is the verdict -- the `}` with nothing open is counted, a file that ends deep
    is measured, and both set `balanced=False`, `confidence="low"` and a
    `parse_error` that says which way the file is out.
    """

    # 18 lines, two top-level floors, one nested pair of methods.  `Store` is
    # lines 3-14 and `run` is 16-18, both closing brace included.
    BALANCED = (
        "const label = `a ${1 + 2}`;\n"
        "\n"
        "class Store {\n"
        "  constructor(name) {\n"
        "    this.name = name;\n"
        "  }\n"
        "\n"
        "  get(key) {\n"
        "    if (key === 'missing') {\n"
        "      return 1;\n"
        "    }\n"
        "    return 0;\n"
        "  }\n"
        "}\n"
        "\n"
        "function run() {\n"
        "  return label;\n"
        "}\n"
    )

    def test_a_balanced_file_is_unchanged(self):
        """The pinned expectation the other three tests are measured against.

        Every number here was read off the parser before the change and is
        byte-identical after it: an unbalanced verdict must not move a single
        floor extent, floor count or line of documentation.
        """
        result = parse_brace(self.BALANCED, "javascript")
        self.assertTrue(result.balanced)
        self.assertEqual(result.confidence, "medium")
        self.assertEqual(result.parse_error, "")
        self.assertEqual(
            [(f.name, f.kind, f.line, f.end_line, f.loc, f.complexity) for f in result.floors],
            [("Store", "class", 3, 14, 12, 1), ("run", "function", 16, 18, 3, 0)],
        )
        self.assertEqual(result.logical_loc, 15)
        # The scanner agrees there is nothing to report.
        stripped = brace_mod._strip(self.BALANCED, "javascript")
        self.assertEqual((stripped.negative_depth, stripped.final), (0, 0))

    def test_an_extra_closing_brace_is_reported(self):
        """One `}` too many: `balanced` was True and the note was empty."""
        result = parse_brace(self.BALANCED + "}\n", "javascript")
        self.assertFalse(result.balanced)
        self.assertEqual(result.confidence, "low")
        self.assertIn("closing brace(s) with no partner", result.parse_error)
        self.assertIn("1 closing brace", result.parse_error)
        self.assertEqual(
            brace_mod._strip(self.BALANCED + "}\n", "javascript").negative_depth, 1
        )
        # The plan is still reported whole -- the clamp is kept on purpose -- and
        # only the verdict differs from the balanced fixture above.
        self.assertEqual(
            [(f.name, f.line, f.end_line) for f in result.floors],
            [("Store", 3, 14), ("run", 16, 18)],
        )

    def test_an_extra_closing_brace_before_any_declaration_is_reported(self):
        """A stray `}` on line 1, with nothing above it to lose.

        This shape is harmless to the floor plan either way, and saying so is
        the point: with the depth dip at the very top, the declarations that
        follow still land at depth 0, so `base` stays 0 and `Store` and `run`
        both come back.  It is *not* the shape that pins the clamp -- the
        verifier measured this one deleting nothing -- so no claim is made
        about it here.  What it does pin is the verdict: a `}` with no partner
        is reported instead of being absorbed into a clean-looking file.
        """
        result = parse_brace("}\n" + self.BALANCED, "javascript")
        self.assertFalse(result.balanced)
        self.assertEqual(result.confidence, "low")
        self.assertIn("closing brace(s) with no partner", result.parse_error)
        self.assertEqual(brace_mod._strip("}\n" + self.BALANCED, "javascript").negative_depth, 1)
        self.assertEqual([f.name for f in result.floors], ["Store", "run"])

    def test_an_extra_closing_brace_between_floors_does_not_delete_the_earlier_one(self):
        """THE test that pins the clamp -- removing it fails this one.

        Depth is clamped at zero, and `base` is the shallowest depth any
        declaration was found at, so the clamp and `base` are the same decision:
        unclamp the walk and a `}` sitting *between* two declarations drags
        `base` to -1.  `Store`, declared above the dip, is then not at `base`
        and is dropped from the plan -- silently, with no note, because the
        fault is only ever counted, never reported per floor.  Measured with
        the clamp deleted on this fixture: floors `[('run', 17, 19)]`, `Store`
        gone.

        So the trade IMP-009 made is enforced here rather than only described:
        report the stray `}` (`balanced` False, `confidence` low, the note names
        which way) *and* keep both floors.  Un-clamping would silence a real
        fault, which is strictly worse than a visible one.
        """
        lines = self.BALANCED.splitlines(True)
        source = "".join(lines[:14]) + "}\n" + "".join(lines[14:])
        result = parse_brace(source, "javascript")
        # The load-bearing assertion is the floor list: with the clamp deleted
        # this is `[('run', 17, 19)]` and `Store` is gone with no note.
        self.assertEqual(
            [(f.name, f.kind, f.line, f.end_line, f.loc, f.complexity) for f in result.floors],
            [("Store", "class", 3, 14, 12, 1), ("run", "function", 17, 19, 3, 0)],
        )
        self.assertFalse(result.balanced)
        self.assertEqual(result.confidence, "low")
        self.assertIn("closing brace(s) with no partner", result.parse_error)
        self.assertEqual(brace_mod._strip(source, "javascript").negative_depth, 1)

    def test_a_rust_lifetime_is_not_a_string_opener(self):
        """`-> &'static str {` is the commonest signature in Rust.

        A `'`-string cannot span lines, so reading `&'static str {` as a string
        opener masked everything after the apostrophe -- the `{` included.  The
        `{` was lost, the matching `}` arrived with nothing open, and a correct
        file was reported `balanced=False` at `confidence="low"`: a false
        positive, and a new one, since before the unbalanced verdict existed
        the same bad depths went unreported.  `struct S<'a> {` and
        `fn f<'a>(x: &'a str)` are the same fault by two lifetimes.

        `Store` keeps its 3-14 extent, `run` is 4-4, and `g` at 4 is the second
        floor -- the `{` on line 1 is counted, so the walk is the file's own.
        The braces of a real `char` literal are still masked, or this test would
        pass by accident on a file that is genuinely unbalanced.
        """
        source = (
            "fn f() -> &'static str {\n"
            '    let s = "x".to_string();\n'
            "}\n"
            "fn g() {}\n"
        )
        result = parse_brace(source, "rust")
        self.assertTrue(result.balanced, result.parse_error)
        self.assertEqual(result.confidence, "medium")
        self.assertEqual(result.parse_error, "")
        self.assertEqual([f.name for f in result.floors], ["f", "g"])
        self.assertEqual([(f.line, f.end_line) for f in result.floors], [(1, 3), (4, 4)])
        self.assertEqual(brace_mod._strip(source, "rust").negative_depth, 0)
        for extra in (
            "struct S<'a> {\n    x: &'a str,\n}\nfn f() {}\n",
            "fn longest<'a, 'b>(a: &'a str, b: &'b str) -> &'a str {\n    a\n}\n",
            "impl<'a> fmt::Display for S<'a> {\n    fn show(&self) {}\n}\n",
            "fn f() -> char {\n    let c = '}';\n    c\n}\n",
            "fn f() -> char {\n    let c = '\\n';\n    c\n}\n",
            "fn f() -> char {\n    let c = '\\u{7FFF}';\n    c\n}\n",
            "fn f() {\n    // don't count this {\n    let s = \"}\";\n    s\n}\n",
        ):
            with self.subTest(extra=extra):
                other = parse_brace(extra, "rust")
                self.assertTrue(other.balanced, other.parse_error)
                self.assertEqual(other.parse_error, "")
        # ...and the two directions are still reported when they are real.
        for broken, note in (
            ("fn f() {\n    1\n}\n}\nfn g() {}\n", "closing brace(s) with no partner"),
            ("fn f() {\n    1\nfn g() {}\n", "opening brace(s) never closed"),
        ):
            with self.subTest(broken=broken):
                self.assertFalse(parse_brace(broken, "rust").balanced)
                self.assertIn(note, parse_brace(broken, "rust").parse_error)

    def test_a_missing_closing_brace_is_reported(self):
        """One `}` too few: the file ends one level deep and must say so.

        The opposite direction never drove the depth negative, so no clamp was
        involved -- the file simply read as `balanced=True` at `medium`, with the
        last floor's extent silently running to end of file.
        """
        source = self.BALANCED.replace("  return label;\n}\n", "  return label;\n")
        result = parse_brace(source, "javascript")
        self.assertFalse(result.balanced)
        self.assertEqual(result.confidence, "low")
        self.assertIn("opening brace(s) never closed", result.parse_error)
        self.assertEqual(brace_mod._strip(source, "javascript").final, 1)
        # `run` has no closing brace to find, so its span reaches the last line.
        run = result.floors[-1]
        self.assertEqual((run.name, run.line, run.end_line, run.loc), ("run", 16, 17, 2))

    def test_an_unbalanced_brace_in_a_literal_or_comment_is_not_counted(self):
        """A false positive here would be as bad as the original bug.

        `}` inside a string, a template, a `//` line, a `/* */` block or a js/ts
        regex literal is masked before the depth is read, so none of it may reach
        the verdict -- in either direction, or a correct file would be condemned.
        """
        source = (
            "const a = '}';\n"
            'const b = "{";\n'
            "const c = `}`;\n"
            "const d = `${1}`;\n"
            "// }\n"
            "/* { */\n"
            "const e = /[{}]/g;\n"
            "function run() {\n"
            "  return a + b + c + d + e.source;\n"
            "}\n"
        )
        result = parse_brace(source, "javascript")
        self.assertTrue(result.balanced)
        self.assertEqual(result.confidence, "medium")
        self.assertEqual(result.parse_error, "")
        self.assertEqual([(f.name, f.line, f.end_line) for f in result.floors],
                         [("run", 8, 10)])
        # Two masked strings, three masked comments (the regex is code), and the
        # braces of `run` itself: nothing left over in either direction.
        self.assertEqual(result.comment_lines, 2)
        stripped = brace_mod._strip(source, "javascript")
        self.assertEqual((stripped.negative_depth, stripped.final), (0, 0))

    def test_a_balanced_file_in_every_brace_language_is_not_condemned(self):
        """The verdict is the scanner's, not one language's accident.

        Each source balances, and each has an unbalanced brace of the *other*
        direction in a place its own language treats as a comment or a literal --
        so a per-language difference in what counts as code cannot quietly
        condemn a correct file.
        """
        cases = {
            "javascript": "const s = '}';\nfunction f() {\n  return s;\n}\n",
            "java": "// }\nclass A {\n  void f() { }\n}\n",
            "go": "package m\n// }\nfunc f() {\n\t_ = 1\n}\n",
            "c": "/* } */\nint f(void) {\n  return 0;\n}\n",
            "rust": "/* } */\nfn f() -> i32 {\n    1\n}\n",
            "kotlin": "// }\nclass C {\n  fun f() {\n    println(1)\n  }\n}\n",
            "php": "<?php\n// }\nfunction f() {\n  return 1;\n}\n",
        }
        for language, source in cases.items():
            with self.subTest(language=language):
                result = parse_brace(source, language)
                self.assertTrue(result.balanced, result.parse_error)
                self.assertEqual(result.parse_error, "")
                self.assertIn(result.confidence, ("medium", "high"))


class MethodFormBacktrackingTests(unittest.TestCase):
    r"""IMP-002: the method-form pattern must not re-split a whitespace run.

    `zion` reads repositories it does not control, so a Java/C++/C# file of
    nothing but spaces used to be enough to stall a build: `\s` sat inside both
    the modifier group and the type class, so one whitespace run had one valid
    split per character and the engine walked all of them.
    """

    LINE_WIDTH = 4000
    LINES = 200
    LIMIT = 5.0

    @staticmethod
    def _bracket_bodies(source):
        """The text of each `[...]` in a pattern, nested escapes included."""
        bodies = []
        index = 0
        while index < len(source):
            char = source[index]
            if char == "\\":
                index += 2
                continue
            if char != "[":
                index += 1
                continue
            end = index + 1
            if end < len(source) and source[end] == "^":
                end += 1
            if end < len(source) and source[end] == "]":    # a leading `]` is a literal
                end += 1
            while end < len(source) and source[end] != "]":
                end += 2 if source[end] == "\\" else 1
            bodies.append(source[index:end + 1])
            index = end + 1
        return bodies

    def test_no_character_class_absorbs_whitespace(self):
        """The ambiguous construct is a `[...]` that contains `\\s`.

        Two constructs able to consume the same whitespace character are what
        make a run ambiguous, and the type class was one of them: it listed
        `\\s` beside the modifier group's own `\\s` branch, so every point in a
        run was a place the engine could start over.  Whitespace now appears
        only as a whole separator between two other things.
        """
        classes = self._bracket_bodies(brace_mod._RE_METHOD_FORM.pattern)
        self.assertEqual([body for body in classes if "\\s" in body], [])
        # The shape still has the classes it needs, so this is a property of
        # the rewrite and not of a pattern that stopped matching anything.
        self.assertGreaterEqual(len(classes), 3)

    def test_the_pattern_walks_a_whitespace_run_once(self):
        """A run of spaces has one way to be consumed, so it costs O(n).

        `parse_brace` skips blank lines before the pattern ever sees them, so
        this asks the pattern itself.  The old one needed about ten seconds for
        16,000 spaces; `LIMIT` is five.  This is the test that carries the
        margin -- 0.0014 s measured, so `LIMIT` is some 3,500x its real cost --
        because nothing but the regex is inside the timed region.
        """
        started = time.time()
        brace_mod._RE_METHOD_FORM.match(" " * (self.LINE_WIDTH * 4))
        elapsed = time.time() - started

        self.assertLess(elapsed, self.LIMIT)

    def test_two_hundred_wide_java_lines_stay_fast(self):
        """The file shape FEATURES.md IMP-002 names, end to end.

        200 lines of 4,000 characters each: a deep indent run and the closing
        brace that ends a block, which is what a generated or minified Java
        file looks like.  The old pattern needed a minute and a half for this;
        the limit is generous on purpose -- it is here to catch the ambiguity
        coming back, not to measure a speed.

        Its margin is about 8x, not thousands, and saying so matters: this test
        spends 0.61 s of which only 0.07 s is the regex (the rest is the
        strip/mask pipeline, measured with a pattern that cannot match), so a
        machine ~8x slower fails it whatever the pattern does.  The wide margin
        lives in the test above, which asks the pattern itself.
        """
        line = " " * (self.LINE_WIDTH - 1) + "}"
        source = (line + "\n") * self.LINES
        started = time.time()
        result = parse_text("Wide.java", source)
        elapsed = time.time() - started

        self.assertEqual(result.floors, [])
        self.assertLess(elapsed, self.LIMIT)

    def test_a_wide_line_still_finds_its_floor(self):
        """Bounded is not blind: the shape still matches after the rewrite."""
        source = ("public static int compute(int a) {\n"
                  + " " * self.LINE_WIDTH
                  + "return a;\n}\n")
        started = time.time()
        result = parse_text("Wide.java", source)
        elapsed = time.time() - started

        self.assertEqual([f.name for f in result.floors], ["compute"])
        self.assertLess(elapsed, self.LIMIT)


class PureVirtualBacktrackingTests(unittest.TestCase):
    r"""IMP-147: the pure-virtual test must not rescan to end of file per occurrence.

    `_RE_PURE_VIRTUAL` used to be `\bvirtual\b[^;{]*\)\s*(?:const\s*)?=\s*0\s*;`
    under `.search`: with no `;` or `{` after a `virtual`, the unbounded middle
    rescanned to end of file, so k occurrences cost k-squared. The fix scans
    each `virtual`'s segment once (see `_pure_virtual_span`), so the adversarial
    shape has a single pass and is linear. `_abstractness` uses the scan, and
    the old pattern object is gone -- the structural pin keeps it gone.

    The scan must stay single-pass even when one terminator is absent from
    the file (`test_semi_only_input_runs_linearly`, `test_brace_only_…`):
    re-finding the absent terminator from every `virtual` rescans to EOF and
    is quadratic again -- attempt 1's regression, found on verify.
    """

    ADVERSARIAL_REPS = 4000
    LIMIT = 5.0

    @staticmethod
    def _adversarial():
        """`virtual void f() ` x4000 + `x`: no `;`/`{` anywhere after any `virtual`.

        Base pattern: ~1.6s here, 4.0x per doubling (Selector measured 3.47s on
        nearby shapes). Post-fix this is ~0.05s end to end, so LIMIT is a ~100x
        bound: generous enough not to flake on a slow machine, tight enough
        that a reintroduced rescan fails (it would need ~1.6s at this size and
        grows quadratically, so any larger input reds it harder).
        """
        return "virtual void f() " * PureVirtualBacktrackingTests.ADVERSARIAL_REPS + "x"

    def test_no_quadratic_pattern_module_level(self):
        """Structural pin: the old one-shot search pattern must not return.

        The ambiguity was the unbounded `[^;{]*` middle under a bare `.search`
        -- it rescans to the next `;`/`{` (or end of file) for every `virtual`
        start position. The fix replaces it with a segment-bounded scan, so no
        module-level name may hold that pattern again. The tail pattern that
        survives has no unbounded middle at all.
        """
        self.assertFalse(hasattr(brace_mod, "_RE_PURE_VIRTUAL"))
        tail = brace_mod._RE_PURE_VIRTUAL_TAIL.pattern
        self.assertNotIn("[^;{]*", tail)
        self.assertNotIn("[^;", tail)

    def test_adversarial_input_runs_linearly(self):
        """The scan (and the pattern in isolation) completes in linear time.

        Pattern-level first, because `parse_brace`'s strip/mask pipeline is the
        dominant cost end to end (~0.05s of the 0.049s measured above at 4000
        reps is pipeline, not scan); the pattern-level assertion carries the
        margin. ~0.0000s measured; LIMIT is 5s. The end-to-end assertion pins
        that `_abstractness` really uses the scan (a rescan there would blow
        the same bound through the public path).
        """
        source = self._adversarial()
        started = time.time()
        span = brace_mod._pure_virtual_span(source)
        elapsed = time.time() - started
        self.assertIsNone(span)
        self.assertLess(elapsed, self.LIMIT)

        started = time.time()
        result = parse_text("x.cpp", source)
        elapsed = time.time() - started
        self.assertEqual(result.abstract_classes, 0)
        self.assertLess(elapsed, self.LIMIT)

    def test_the_pure_virtual_form_still_counts(self):
        """Bounded is not blind: the canonical shape still marks abstract."""
        cases = [
            ("class A { virtual void f() = 0; };", 1),
            ("class A { virtual void f() const = 0; };", 1),
            ("class A { virtual void f(); };", 0),
            ("class A { virtual void f() = 00; };", 0),
            ("class A { virtualx void f() = 0; };", 0),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                result = parse_text("x.cpp", source)
                self.assertEqual(result.classes, 1)
                self.assertEqual(result.abstract_classes, expected)

    # --- IMP-147 retry (attempt 2): the attempt-1 scan was still quadratic ---
    # when ONE terminator was absent from the whole file: re-finding the absent
    # `;`/`{` from every `virtual` rescanned to EOF per occurrence.  The fixed
    # scan advances its next-terminator cursors monotonically, so both shapes
    # below are single-pass.  Sizes pin quadratic vs linear at a 2 s bound:
    # attempt 1 needed ~4.4 s at 128k reps on either shape; fixed needs ~0.2 s.
    TERMINATOR_REPS = 128000
    TERMINATOR_LIMIT = 2.0

    def test_semi_only_input_runs_linearly(self):
        """IMP-147 retry shape (b): many `virtual`s, `;`s, but no `{` anywhere.

        Re-finding `{` from every `virtual` rescanned to EOF (attempt 1: ~4.4s
        at 128k reps, 3.3-4.3x per doubling; fixed: ~0.2s, ~2x per doubling).
        The old one-shot pattern was linear here (~0.04s at this size) because
        its middle stopped at the present `;` -- so this also pins that the
        scan did not regress a shape base handled fine.
        """
        source = "virtual void f(); " * self.TERMINATOR_REPS + "x"
        started = time.time()
        span = brace_mod._pure_virtual_span(source)
        elapsed = time.time() - started
        self.assertIsNone(span)
        self.assertLess(elapsed, self.TERMINATOR_LIMIT)

    def test_brace_only_input_runs_linearly(self):
        """IMP-147 retry shape (c): many `virtual`s, `{`s, but no `;` anywhere.

        Mirror of the semi-only case (attempt 1: ~4.4s at 128k reps; fixed:
        ~0.1s). The whole-file scan must not rescan for the absent `;` either.
        """
        source = "virtual void f() { " * self.TERMINATOR_REPS + "x"
        started = time.time()
        span = brace_mod._pure_virtual_span(source)
        elapsed = time.time() - started
        self.assertIsNone(span)
        self.assertLess(elapsed, self.TERMINATOR_LIMIT)


class FloorSpanTests(unittest.TestCase):
    """Z-253: one span convention, every parser, stated in one place.

    `Floor.line` is the first line a floor occupies and `Floor.end_line` is the
    last, both 1-based and both inclusive, so a floor's source is
    ``lines[line - 1 : end_line]`` and `loc` is that span's length.  The field
    used to mean two things -- half-open in the Python and brace readers, and
    "one past the heading" in the markup reader -- so no consumer could compute
    a floor's own source from it without knowing which parser produced it.
    """

    def test_a_floor_end_line_is_the_last_line_of_the_floor(self):
        python = parse_text("m.py", "def a():\n    return 1\n\n\nclass C:\n    pass\n")
        by_name = {f.name: f for f in python.floors}
        self.assertEqual((by_name["a"].line, by_name["a"].end_line, by_name["a"].loc), (1, 2, 2))
        self.assertEqual((by_name["C"].line, by_name["C"].end_line, by_name["C"].loc), (5, 6, 2))

        brace = parse_text("m.js", "function a() {\n  return 1;\n}\n")
        floor = brace.floors[0]
        self.assertEqual((floor.line, floor.end_line, floor.loc), (1, 3, 3))

        # A one-line floor is the case the two conventions disagreed about most.
        one = parse_text("m.js", "function a() { return 1; }\nfunction b() { return 2; }\n")
        self.assertEqual(
            [(f.name, f.line, f.end_line, f.loc) for f in one.floors],
            [("a", 1, 1, 1), ("b", 2, 2, 1)],
        )

        markup = parse_text("m.md", "# Title\n\n## Sub\n")
        self.assertEqual(
            [(f.name, f.line, f.end_line, f.loc) for f in markup.floors],
            [("Title", 1, 1, 1), ("Sub", 3, 3, 1)],
        )

    def test_every_floor_span_agrees_across_the_parsers(self):
        """The invariant over real files: ``loc`` is the span, in every parse."""
        paths = [
            ("main.py", os.path.join(TINY_TEMPLATE, "alpha", "main.py")),
            ("thing.js", os.path.join(TINY_TEMPLATE, "delta gamma", "thing.js")),
        ]
        for name, path in paths:
            with open(path, encoding="utf-8") as fh:
                result = parse_text(name, fh.read())
            self.assertTrue(result.floors, name)
            for floor in result.floors:
                if floor.line <= 0:
                    continue  # a notebook cell has no line in its wrapper
                self.assertEqual(
                    floor.loc, floor.end_line - floor.line + 1,
                    f"{name}:{floor.name}",
                )
                self.assertGreaterEqual(floor.end_line, floor.line, f"{name}:{floor.name}")

    def test_a_floor_span_is_the_lines_between_line_and_end_line(self):
        """The span is pinned by *content*, not by arithmetic.

        Z-253 changed the convention, not the lines a floor occupies, so this
        reads the floor's own source back out of the file and compares it.  A
        half-open span and an inclusive span describe the same lines; if this
        fails, the span really did move.
        """
        source = (
            "def documented(a, b):\n"
            '    """Add two numbers."""\n'
            "    return a + b\n"
            "\n"
            "\n"
            "class Alpha:\n"
            '    """A class."""\n'
            "\n"
            "    def bare(self):\n"
            "        return 1\n"
        )
        lines = source.splitlines()
        result = parse_text("m.py", source)
        for floor in result.floors:
            with self.subTest(floor=floor.name):
                span = lines[floor.line - 1 : floor.end_line]
                self.assertEqual(len(span), floor.loc)
                self.assertIn(floor.name, span[0])
                self.assertTrue(span[0].lstrip().startswith(("def ", "class ")), span[0])
                # The span ends on the floor's own last line, and that line is
                # code rather than the start of whatever comes next.
                self.assertTrue(span[-1].strip().endswith(("a + b", "1")), span[-1])

    def test_a_decorated_function_span_did_not_move(self):
        """`node.lineno` is the `def` line, not the decorator line.

        That is long-standing behaviour and Z-253 did not change it, so it is
        pinned here: a decorated floor starts at its `def`, and the decorator
        line above it is not part of the span.  Stated rather than assumed,
        because changing it would move every decorated floor's source by a line
        and the same line has to be carried into a `match`/decorator mix.
        """
        source = (
            "import functools\n"
            "\n"
            "\n"
            "@functools.cache\n"
            "def cached(a):\n"
            '    """Docstring."""\n'
            "    return a\n"
        )
        lines = source.splitlines()
        result = parse_text("m.py", source)
        floor = next(f for f in result.floors if f.name == "cached")
        self.assertEqual(floor.line, 5)  # the `def` line (5), not the `@` line (4)
        self.assertEqual(floor.end_line, 7)
        self.assertEqual(floor.loc, 3)
        self.assertEqual(lines[floor.line - 1 : floor.end_line],
                         ["def cached(a):", '    """Docstring."""', "    return a"])


class StylesheetTests(unittest.TestCase):
    """Z-240: a stylesheet is read as a stylesheet, not as a text file."""

    def test_block_comments_are_comments_and_id_selectors_are_not(self):
        """`#header` is a rule head and `/* … */` is a comment.

        The generic reader had those two exactly swapped, so a stylesheet's
        documentation ratio was its id selectors and its height was its
        comments -- both of which are back to front.
        """
        source = "/* note */\n#header { color: red; }\n#main { margin: 0; }\n#footer { padding: 1em; }\n"
        result = parse_text("s.css", source)
        self.assertEqual(result.language, "css")
        self.assertEqual(result.comment_lines, 1)
        self.assertEqual(result.doc_lines, 1)
        # Height is logical source lines: four non-blank lines less the one the
        # block comment occupies.
        self.assertEqual(result.logical_loc, 3)
        # The selectors are code, so they are in the height and not in the
        # documentation ratio.
        self.assertGreater(result.logical_loc, result.doc_lines)

    def test_top_level_rules_become_floors(self):
        """One floor per top-level rule: the unit a stylesheet is written in."""
        source = (
            "/* banner */\n"
            "#header { color: red; }\n"
            ".panel {\n"
            "  margin: 0;\n"
            "}\n"
            "@media (min-width: 600px) {\n"
            "  .panel { color: red; }\n"
            "}\n"
        )
        result = parse_text("s.css", source)
        # `line`/`end_line` are the rule's own lines, inclusive of its braces.
        self.assertEqual(
            [(f.name, f.kind, f.line, f.end_line) for f in result.floors],
            [("header", "rule", 2, 2), ("panel", "rule", 3, 5), ("@media (min-width: 600px)", "rule", 6, 8)],
        )
        self.assertEqual([f.loc for f in result.floors], [1, 3, 3])
        # A rule nested inside an @media is part of its parent's plate, not a
        # plate of its own; the brace scan is honest rather than exhaustive.
        self.assertEqual(len(result.floors), 3)
        self.assertEqual(result.confidence, "medium")

    def test_a_broken_stylesheet_does_not_claim_a_whole_reading(self):
        """An unterminated comment and an unclosed rule are both announced."""
        masked = parse_text("a.css", "/* open\n#a { color: red; }\n")
        self.assertEqual(masked.floors, [])
        self.assertFalse(masked.balanced)
        self.assertEqual(masked.confidence, "low")
        self.assertIn("unterminated block comment", masked.parse_error)

        unclosed = parse_text("b.css", "#a {\n  color: red;\n")
        self.assertEqual([f.name for f in unclosed.floors], ["a"])
        self.assertTrue(unclosed.floors[0].truncated)
        self.assertEqual(unclosed.confidence, "low")
        self.assertIn("never closed", unclosed.parse_error)

    def test_the_real_stylesheet_fixture_is_measured_as_code(self):
        """A committed fixture, not a string written for the assertion."""
        path = os.path.join(TINY_TEMPLATE, "delta gamma", "styles.css")
        with open(path, encoding="utf-8") as fh:
            result = parse_text("styles.css", fh.read())
        self.assertEqual([(f.name, f.line, f.end_line) for f in result.floors], [("thing", 3, 5)])
        # Two lines of banner comment, three of rule: height is the three.
        self.assertEqual(result.comment_lines, 2)
        self.assertEqual(result.logical_loc, 3)

    def test_a_sass_line_comment_and_a_url_are_not_the_same_thing(self):
        """`//` opens a comment in sass/scss/less and nowhere else.

        `url(http://…)` is a value: reading its `//` as a comment would mask the
        `}` that closes the rule, and every rule after it would then read as
        nested and disappear from the floor plan.
        """
        source = (
            "// a sass comment\n"
            ".a { background: url(http://x.test/a.png); }\n"
            ".b { color: red; }\n"
        )
        result = parse_text("s.scss", source)
        self.assertEqual(result.language, "css")
        self.assertEqual(result.comment_lines, 1)
        self.assertEqual(result.logical_loc, 2)
        self.assertEqual([(f.name, f.line, f.end_line) for f in result.floors],
                         [("a", 2, 2), ("b", 3, 3)])


class DataParserTests(unittest.TestCase):
    def test_csv_rows_exclude_the_header(self):
        path = os.path.join(TINY_TEMPLATE, "beta", "data", "counts.csv")
        result = parse_file(path, "counts.csv", False)
        self.assertEqual(result.rows, 4)
        self.assertEqual(result.floors, [])

    def test_single_line_json_uses_the_table_length(self):
        """A 494-byte JSON with zero newlines is a 50-row silo, not a 1-row one."""
        path = os.path.join(TINY_TEMPLATE, "huge.json")
        with open(path, "rb") as fh:
            self.assertEqual(fh.read().count(b"\n"), 0)
        result = parse_file(path, "huge.json", False)
        self.assertEqual(result.rows, 50)

    def test_json_row_proxy_prefers_the_largest_array(self):
        # The empty-table case changed with #132: an empty array under a key
        # is a zero-row table, not a fallback to the key count (which would
        # invent a row and a 5.1 m silo for ``{"empty": []}``).  The scanner
        # reports ``keys == -1`` ("a table existed") for every shape with a
        # directly-under-key array, so ``max(largest, keys)`` is no longer
        # the row formula -- parse_data_file applies the fallback-aware rule.
        cases = {
            '{"a": 1, "b": 2}': 2,
            '{"t": [1, 2, 3], "big": [{"x": 1}, {"x": 2}, {"x": 3}, {"x": 4}]}': 4,
            "[1, 2, 3, 4, 5]": 5,
            '{"empty": []}': 0,
        }
        for body, expected in cases.items():
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
                fh.write(body)
                path = fh.name
            self.addCleanup(os.unlink, path)
            largest, keys, _ = count_json_rows(path)
            rows = largest if keys < 0 else max(largest, keys)
            self.assertEqual(rows, expected, body)

    def test_text_and_file_routes_agree_on_every_json_shape(self):
        """One document, one row count: the entry point must not change height.

        Hand-computed under the documented rule (tabular.py): rows is the
        length of the table -- the largest array directly under a top-level
        key, or the top-level array itself -- when such an array exists,
        even an empty one (an empty table has zero rows); only a plain
        object of scalars, which has no table to measure, falls back to its
        key count.  A scalar document has neither table nor keys: zero.
        """
        cases = {
            '{"empty": []}': 0,
            '{}': 0,
            '{"a": []}': 0,
            '[1, 2]': 2,
            '{"a": [1, 2], "b": 4}': 2,
            '[]': 0,
            '[[]]': 1,
            '{"a": 1, "b": 2}': 2,
            '{"a": 1}': 1,
            '{"a": [1, 2]}': 2,
            '{"a": [], "b": []}': 0,
            '{"a": [], "b": [1]}': 1,
            '{"a": [[1, 2]], "b": []}': 1,
            '{"a": {"x": 1}}': 1,
            '[[1, 2], [3]]': 2,
            '[1, [2, 3]]': 2,
            '{"a": [{"x": 1}, {"x": 2}]}': 2,
            '42': 0,
            '"hi"': 0,
            'null': 0,
        }
        for body, expected in cases.items():
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
                fh.write(body)
                path = fh.name
            self.addCleanup(os.unlink, path)
            text = parse_text("a.json", body)
            streamed = parse_file(path, "a.json", False)
            self.assertEqual(text.rows, expected, body)
            self.assertEqual(streamed.rows, expected, body)
            self.assertEqual(text.logical_loc, expected, body)
            self.assertEqual(streamed.logical_loc, expected, body)
            self.assertEqual(text.confidence, streamed.confidence, body)
            self.assertEqual(text.confidence, "high" if expected else "medium", body)

    def test_rows_and_physical_lines_come_from_one_pass(self):
        """A data file is streamed once: the row count and the line count are
        the same pass, and neither loses the trailing line without a newline."""
        cases = {
            "a.csv": ("name,city\nada,london\ngrace,new york\nalan,cambridge\n", 3, 4),
            "b.csv": ("name,city\nada,london", 1, 2),
            "c.tsv": ("name\tcity\nada\tlondon\ngrace\tnew york\n", 2, 3),
            "d.jsonl": ('{"a": 1}\n{"a": 2}\n{"a": 3}\n', 3, 3),
            "e.json": ('{"k1": 1, "k2": [1, 2, 3]}', 3, 1),
            "empty.csv": ("", 0, 0),
        }
        for name, (body, rows, lines) in cases.items():
            with tempfile.NamedTemporaryFile("w", suffix=os.path.splitext(name)[1],
                                             delete=False, newline="") as fh:
                fh.write(body)
                path = fh.name
            self.addCleanup(os.unlink, path)
            result = parse_file(path, name, False)
            self.assertEqual(result.rows, rows, name)
            self.assertEqual(result.logical_loc, rows, name)
            self.assertEqual(result.physical_lines, lines, name)
            # The independent newline counter agrees, so the tally in the
            # streaming pass is counting the same thing it used to.
            self.assertEqual(result.physical_lines, count_physical_lines(path), name)

    def test_json_keys_survive_a_character_split_across_chunks(self):
        """64 KB is a chunk, not a character boundary.

        Decoding each chunk on its own replaced every straddling character with
        one or two U+FFFD; the decoder has to carry its state instead.
        """
        filler = "é" * 20_000  # 40,000 bytes of two-byte characters
        head = '{"ключ": "' + filler + '", '
        # Land a three-byte character (€) on the 65,536-byte boundary.
        pad = "x" * ((1 << 16) - len(head.encode()) - 1)
        body = head + pad + "€" + '": 1, "second": 2}'
        with tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False) as fh:
            fh.write(body.encode())
            path = fh.name
        self.addCleanup(os.unlink, path)
        with open(path, "rb") as fh:
            raw = fh.read()
        euro = "€".encode()
        # The three-byte character really does straddle the 64 KB boundary.
        self.assertEqual(raw[(1 << 16) - 1 : (1 << 16) + 2], euro)
        # ... and decoding either chunk on its own really does mangle it.
        self.assertIn("�", raw[: 1 << 16].decode("utf-8", "replace"))
        self.assertIn("�", raw[1 << 16 :].decode("utf-8", "replace"))

        largest, keys, _depth = count_json_rows(path)
        self.assertEqual(keys, 2)
        self.assertEqual(parse_file(path, "a.json", False).rows, 2)

    def test_parquet_never_reaches_the_text_decoder(self):
        """A columnar file decoded as UTF-8 is a replacement character per
        byte, and its row count is unknowable without a parquet reader."""
        with tempfile.NamedTemporaryFile("wb", suffix=".parquet", delete=False) as fh:
            fh.write(b"PAR1" + b"\x00\xff" * 50_000)
            path = fh.name
        self.addCleanup(os.unlink, path)

        result = parse_file(path, "events.parquet", False)
        self.assertEqual(result.language, "binary")
        self.assertIsNone(result.rows)
        self.assertEqual(result.logical_loc, 0)
        self.assertEqual(result.physical_lines, 0)
        self.assertEqual(result.parse_error, "")


class JsonRowCountParityTests(unittest.TestCase):
    """#79: the ``bytes.find`` JSON scan must reproduce the per-character
    scanner's ``(largest, keys, depth)`` triple, ``physical_lines`` and
    ``confidence`` exactly -- a behaviour-preserving rewrite whose only
    licence is speed.  Every expected triple below was recorded from the
    per-character implementation at ``0c36b10`` (cross-checked against the
    base scanner in a throwaway worktree) and hand-derived from the #132
    cardinality rule where the two could be told apart; the pure-string
    array cases pin the scanner's long-standing marking rule (a string body
    never marks an element), so a future "fix" there is a new issue, not a
    drive-by.
    """

    # (body, (largest, keys, depth), rows, physical_lines, confidence)
    CASES = (
        (b"{}", (0, 0, 0), 0, 1, "medium"),
        (b'{"empty": []}', (0, -1, 0), 0, 1, "medium"),
        (b'{"a": [[1, 2], [3]], "b": [{"x": 1}, {"x": 2}]}', (2, -1, 0), 2, 1, "high"),
        (b'{"a": "he said \\"hi\\"", "b": [1, 2]}', (2, -1, 0), 2, 1, "high"),
        (b'{"a": "C:\\\\path", "t": [1, 2, 3]}', (3, -1, 0), 3, 1, "high"),
        (b'{"a": "trail\\\\", "t": [1]}', (1, -1, 0), 1, 1, "high"),
        (b'{"t": [1, 2, 3', (0, -1, 2), 0, 1, "medium"),
        (b'{"a": "unterminated', (0, 1, 1), 1, 1, "high"),
        (b"[1, 2, [3, 4], {\"x\": 1}]", (4, -1, 0), 4, 1, "high"),
        (b"42", (0, 0, 0), 0, 1, "medium"),
        ('{"ключ": "значение €", "t": [1, 2]}'.encode("utf-8"), (2, -1, 0), 2, 1, "high"),
        (b'{"a": [], "b": 1, "c": 2, "d": 3}', (0, -1, 0), 0, 1, "medium"),
        (b'{\n  "t": [1,\n2,\n3]\n}\n', (3, -1, 0), 3, 5, "high"),
        # The marking rule, pinned on purpose: string elements never marked
        # the per-character scanner's arrays, so a pure string array is a
        # zero-row table through the streamed route (``parse_data`` reads it
        # as its length -- that divergence predates this rewrite and is not
        # this test's to settle).
        (b'["a", "b"]', (0, -1, 0), 0, 1, "medium"),
        (b'["a"]', (0, -1, 0), 0, 1, "medium"),
        (b'["a", 1]', (2, -1, 0), 2, 1, "high"),
        (b'{ "t" : [ "a" , "b" ] }', (0, -1, 0), 0, 1, "medium"),
        (b'[""]', (0, -1, 0), 0, 1, "medium"),
    )

    def _write(self, body: bytes) -> str:
        fh = tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False)
        try:
            fh.write(body)
        finally:
            fh.close()
        self.addCleanup(os.unlink, fh.name)
        return fh.name

    def test_pinned_triples_match_the_per_character_scanner(self):
        for body, triple, rows, lines, confidence in self.CASES:
            with self.subTest(body=body[:40]):
                path = self._write(body)
                self.assertEqual(count_json_rows(path), triple)
                result = parse_file(path, "a.json", False)
                self.assertEqual(result.rows, rows)
                self.assertEqual(result.logical_loc, rows)
                self.assertEqual(result.physical_lines, lines)
                self.assertEqual(result.confidence, confidence)
                self.assertEqual(result.physical_lines, count_physical_lines(path))

    def test_chunk_edge_delimiters_and_escapes(self):
        # 64 KiB is a chunk, not a character boundary: a quote, a backslash,
        # or a multi-byte character landing on the edge must read exactly as
        # it did per-character (hand-derived below, cross-checked at base).
        head = b'{"t": [\n'
        pad = b"x" * (65536 - len(head) - 1)
        cases = (
            # A string element straddling the edge: string bodies never mark,
            # and the ``1`` after it does, so the table reads 2.
            (head + pad + b'"abc", 1]}', (2, -1, 0), 2),
            # An escaped quote at the edge stays inside the string, so the
            # ``1`` after the real close is the only element.
            (head + pad + b'"a\\"b", 1]}', (2, -1, 0), 2),
            # A three-byte character (€) split across the edge inside a
            # string: the string still closes cleanly and the row is 1.
            (b'{"k": "' + b"y" * (65536 - 10) + "€".encode("utf-8") + b'", "t": [1]}',
             (1, -1, 0), 1),
        )
        for body, triple, rows in cases:
            with self.subTest(size=len(body)):
                path = self._write(body)
                self.assertEqual(count_json_rows(path), triple)
                self.assertEqual(parse_file(path, "a.json", False).rows, rows)

    def _write_numbers_array(self, target_bytes: int) -> tuple[str, int]:
        """A single-line ``{"t":[12345,12345,...]}`` of ~``target_bytes``,
        written by repeating one block so generation stays streaming too."""
        path = self._write(b"")
        block = b"12345," * 16384
        with open(path, "wb") as fh:
            fh.write(b'{"t":[')
            written = 6
            while written < target_bytes:
                fh.write(block)
                written += len(block)
            fh.write(b"0]}")
        # Elements: one per comma in the blocks, plus the trailing 0.
        elements = (written - 6) // 6 + 1
        return path, elements

    def test_5mb_single_line_under_two_seconds(self):
        # The acceptance's 5 MB bound: on the development host the
        # per-character scanner already read this file in ~0.7 s
        # (``numbers`` shape, its slowest), so the discriminating pin is the
        # 50 MB case below; this one keeps the stated bound honest.
        path, elements = self._write_numbers_array(5 * 1024 * 1024)
        start = time.perf_counter()
        largest, keys, _depth = count_json_rows(path)
        elapsed = time.perf_counter() - start
        self.assertEqual((largest, keys), (elements, -1))
        self.assertLess(elapsed, 2.0)

    def test_50mb_single_line_under_two_seconds(self):
        # Scaled until the per-character scanner fails it: at 50 MB numbers
        # read ~7.3 s per-character against ~0.06 s through ``bytes.find``
        # (measured at base ``0c36b10``; see the issue report).  The bound is
        # the acceptance's 2 s, kept at a size where it discriminates.
        path, elements = self._write_numbers_array(50 * 1024 * 1024)
        start = time.perf_counter()
        largest, keys, _depth = count_json_rows(path)
        elapsed = time.perf_counter() - start
        self.assertEqual((largest, keys), (elements, -1))
        self.assertLess(elapsed, 2.0)

    def test_200mb_streams_with_flat_peak_rss(self):
        # Peak RSS must not scale with file size: count a 200 MB document and
        # assert the process peak grew by less than a chunk-sized allowance
        # over the pre-count peak.  The file is generated by repeating one
        # block, and removed with the test.
        self.assertGreaterEqual(
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, 1,
            "ru_maxrss unavailable on this platform",
        )
        path, elements = self._write_numbers_array(200 * 1024 * 1024)
        before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        largest, keys, _depth = count_json_rows(path)
        after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        self.assertEqual((largest, keys), (elements, -1))
        # ru_maxrss is KiB on Linux.  A scanner that loaded the file (or a
        # decoded copy of it) would grow the peak by ~200 MB; streaming in
        # 64 KiB chunks grows it by nothing measurable.  The 16 MiB allowance
        # covers allocator noise, not a second copy of the input.
        self.assertLess(after - before, 16 * 1024)


class FilenameTests(unittest.TestCase):
    """The wider name lists, staged for metrics.py to adopt."""

    def test_the_test_file_patterns_come_from_one_module(self):
        """#40: the analyzer uses `filenames.py`'s tables, not its own copy.

        Identity, not equality: two equal-but-separate tables would pass
        equality and still drift the next time one is edited. The production
        callers are the classification paths in `metrics.py` -- `is_test_path`
        (basename half) and the `is_config` assignment in `_analyze` -- so the
        `is_test_name`/`is_config_name` helpers have callers through the
        pipeline that uses their tables.
        """
        from analyzer import metrics
        from analyzer.parse import filenames

        self.assertIs(metrics.TEST_FILE_PATTERNS, filenames.TEST_FILE_PATTERNS)
        self.assertIs(metrics.CONFIG_NAMES, filenames.CONFIG_NAMES)
        self.assertIs(metrics.TEST_DIR_SEGMENTS, filenames.TEST_DIR_SEGMENTS)
        # Spot-check the widened recognition the old metrics copy missed:
        # each of these is a conventional test filename in its ecosystem.
        for name in (
            "Counter.t.sol", "thing_test.zig", "thing_test.exs", "thing_test.dart",
        ):
            self.assertTrue(metrics.is_test_path(name), name)
            self.assertTrue(is_test_name(name), name)
        for name in ("vite.config.js", "yarn.lock", ".env", "pom.xml"):
            self.assertTrue(is_config_name(name), name)

    def test_widened_patterns_classify_end_to_end_in_a_build(self):
        """#40 rule 11: hand-computed expectations for the widened tables.

        A dart/zig/sol/exs test-named file, a swift/php test, and a java
        `*IT` file must come out of a real build flagged as tests (park
        archetype, height x0.25) and excluded from the production signals,
        while a production file of the same language stays a building. The
        config fixture checks the widened `CONFIG_NAMES` end-to-end:
        `is_config` true, and the file not a testmap source.
        """
        from analyzer.metrics import analyze
        from analyzer.parse.filenames import is_config_name
        from analyzer.walk import FileWalker

        cases = TempRepoCase()
        cases.setUp()
        self.addCleanup(cases.tearDown)
        repo = cases.scratch("widened")
        os.makedirs(repo)
        sources = {
            "lib/thing.dart": "void main() {}\n",
            "lib/thing_test.dart": "void main() {}\n",
            "lib/thing.zig": "pub fn main() void {}\n",
            "lib/thing_test.zig": "pub fn main() void {}\n",
            "lib/Counter.sol": "contract Counter {}\n",
            "lib/Counter.t.sol": "contract CounterTest {}\n",
            "lib/thing.exs": "defmodule Thing do\nend\n",
            "lib/thing_test.exs": "defmodule ThingTest do\nend\n",
            "lib/Widget.swift": "class Widget {}\n",
            "lib/WidgetTest.swift": "class WidgetTest {}\n",
            "lib/Widget.php": "<?php class Widget {}\n",
            "lib/WidgetTest.php": "<?php class WidgetTest {}\n",
            "lib/Thing.java": "class Thing {}\n",
            "lib/ThingIT.java": "class ThingIT {}\n",
            "vite.config.js": "module.exports = {};\n",
            "main.js": "function main() {}\n",
        }
        for rel, content in sources.items():
            path = os.path.join(repo, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)
        walk = FileWalker(repo).walk()
        analysis = analyze(os.path.abspath(repo), walk.files, None)
        by_rel = {f.rel: f for f in analysis.files}
        for rel in (
            "lib/thing_test.dart", "lib/thing_test.zig", "lib/Counter.t.sol",
            "lib/thing_test.exs", "lib/WidgetTest.swift", "lib/WidgetTest.php",
            "lib/ThingIT.java",
        ):
            record = by_rel[rel]
            self.assertTrue(record.is_test, rel)
            self.assertEqual(record.archetype, "park", rel)
        for rel in (
            "lib/thing.dart", "lib/thing.zig", "lib/Counter.sol",
            "lib/thing.exs", "lib/Widget.swift", "lib/Widget.php",
            "lib/Thing.java", "main.js",
        ):
            record = by_rel[rel]
            self.assertFalse(record.is_test, rel)
            self.assertNotEqual(record.archetype, "park", rel)
        # Park height is the quarter-height rule: a 1-line test file's height
        # is max(2.0, height_for(...) * 0.25) rather than the full tower the
        # same production file gets.
        self.assertTrue(is_config_name("vite.config.js"))
        self.assertTrue(by_rel["vite.config.js"].is_config)
        self.assertFalse(by_rel["main.js"].is_config)
        self.assertFalse(by_rel["main.js"].is_test)

    def test_test_names_cover_the_conventions_the_old_list_missed(self):
        for name in (
            "thing_spec.rb", "test_mod.rs", "thing_test.rs", "spec_thing.py",
            "thing_test.dart", "thing_test.exs", "ThingTests.php", "thing_test.cc",
            "thing.t.sol", "thing_test.zig", "thingIT.java", "ThingSpec.swift",
        ):
            self.assertTrue(is_test_name(name), name)

    def test_names_that_only_look_like_tests_are_not_tests(self):
        # The reference repo has real content called hypothesis-testing,
        # testing, latest.ts and request.go: parks are worth more than a guess.
        for name in (
            "hypothesis_testing.py", "testing.py", "latest.ts", "request.go",
            "contest.java", "protest.md", "attestation.cs", "manifest.json",
            "profiler.rb", "greatest.rs", "retest.tsx", "mytest.py",
        ):
            self.assertFalse(is_test_name(name), name)

    def test_config_names(self):
        for name in ("pyproject.toml", "Dockerfile", "go.mod", ".gitignore", "vite.config.js"):
            self.assertTrue(is_config_name(name), name)
        for name in ("main.py", "index.html", "notes.md"):
            self.assertFalse(is_config_name(name), name)

    def test_stylesheet_exts_defined_once_in_parse_package(self):
        """#151: `STYLESHEET_EXTS` lives in `analyzer/parse/__init__.py`
        (the dispatch table); `markup` imports it -- one definition,
        so the two copies cannot drift. Identity, not equality: two
        equal-but-separate sets would pass equality and still drift."""
        import analyzer.parse as parse_pkg
        from analyzer.parse import markup as markup_mod

        self.assertIs(markup_mod.STYLESHEET_EXTS, parse_pkg.STYLESHEET_EXTS)
        self.assertEqual(parse_pkg.STYLESHEET_EXTS, {".css", ".scss", ".sass", ".less"})

    def test_test_dir_segments_defined_once_in_filenames(self):
        """#151: `TEST_DIR_SEGMENTS` lives in `analyzer/parse/filenames.py`
        (the naming module); `metrics` imports it -- one definition.
        `filenames.py` is a leaf (imports only `re`), so this direction
        is acyclic: `metrics` already imports the `parse` package,
        while `filenames` importing `metrics` would cycle.
        #40 owns `filenames.py`'s finish/remove decision; this pin
        only requires the single definition, wherever it survives."""
        from analyzer import metrics
        from analyzer.parse import filenames

        self.assertIs(metrics.TEST_DIR_SEGMENTS, filenames.TEST_DIR_SEGMENTS)
        self.assertEqual(
            filenames.TEST_DIR_SEGMENTS,
            frozenset({"tests", "test", "__tests__", "spec", "specs", "testdata"}),
        )


class GenericFallbackTests(unittest.TestCase):
    def test_unknown_language_degrades_gracefully(self):
        result = parse_text("data.weird", "# comment\nvalue\nvalue2\n")
        self.assertEqual(result.confidence, "low")
        self.assertEqual(result.logical_loc, 3)
        self.assertEqual(result.comment_lines, 1)

class CloneFingerprintTests(unittest.TestCase):
    """Z-250: the fingerprint is taken with the language's own keywords."""

    # A block written with only words every keyword table agrees about -- so
    # no table has a reason to fold any of them differently.
    SHARED = (
        "function run(items) {\n"
        "    let total = 0;\n"
        "    for (const x of items) {\n"
        "        total += weight(x);\n"
        "    }\n"
        "    if (total > 0) {\n"
        "        total -= 1;\n"
        "    }\n"
        "    return total;\n"
        "}\n"
    )
    # The same block with Go's own `range` builtin in the loop head, which is
    # a keyword in Go and an ordinary identifier everywhere else.
    GO_RANGE = SHARED.replace("for (const x of items)", "for (range of items)")

    def test_a_block_fingerprints_the_same_in_two_languages(self):
        """One keyword table per language, and only the differences count.

        A block with no language-specific keyword in it normalises the same
        way under every table -- that is the whole basis of pairing two files
        at all.  The moment a word is a keyword in the language that owns it,
        it is *kept* there and folded elsewhere, so the Go `for range items` and
        the plain `for (const x of items)` are no longer the same block.  With
        one shared table for everything they would have been.
        """
        from analyzer.clones import fingerprint, keywords_for

        for language in ("go", "csharp", "javascript", "rust"):
            self.assertEqual(
                fingerprint(self.SHARED, keywords_for(language)),
                fingerprint(self.SHARED, keywords_for("go")),
                f"a shared-word block must agree in {language}",
            )
        # `range` belongs to Go, so the tables genuinely disagree about it.
        self.assertNotEqual(
            fingerprint(self.GO_RANGE, keywords_for("go")),
            fingerprint(self.GO_RANGE, keywords_for("csharp")),
        )
        # A language with no table of its own gets the shared one.
        self.assertEqual(
            fingerprint(self.GO_RANGE, keywords_for("css")),
            fingerprint(self.GO_RANGE, keywords_for("unknown")),
        )

    def test_a_language_keeps_its_own_keywords_in_a_parsed_file(self):
        """`parse_text` names the language, so the table it used is the right one."""
        from analyzer.clones import fingerprint, keywords_for

        result = parse_text("run.go", self.GO_RANGE)
        self.assertEqual(result.language, "go")
        # Exactly the Go table, not the shared one it used to fall back on.
        self.assertEqual(result.fingerprints, fingerprint(self.GO_RANGE, keywords_for("go")))
        self.assertNotEqual(
            result.fingerprints, fingerprint(self.GO_RANGE, keywords_for("javascript"))
        )

    def test_an_oversized_source_says_it_was_not_fingerprinted(self):
        """A building with no twins and a building never measured look the same.

        `MAX_SOURCE_BYTES` is a cut, and a cut the reader cannot see is the same
        as a measurement that found nothing.  The note names the reason.
        """
        from analyzer.clones import MAX_SOURCE_BYTES

        body = "def a():\n    return 1\n\n\n" * 20_000
        self.assertGreater(len(body), MAX_SOURCE_BYTES)
        result = parse_text("big.py", body)
        self.assertEqual(result.fingerprints, [])
        self.assertIn("MAX_SOURCE_BYTES", result.parse_error)
        # The floor plan is unaffected: the cut is about clones, not about
        # measuring the file.
        self.assertGreater(len(result.floors), 100)
        # A small file says nothing, so a clean parse reads clean.
        self.assertEqual(parse_text("s.py", "def a():\n    return 1\n").parse_error, "")


class FenceAccountingTests(unittest.TestCase):
    """What a code fence does to a document: its floors, and its height.

    A fence that is never closed used to run to end-of-file, which threw away
    every heading after it and stopped the building's section list there -- a
    silent, whole-tail loss.  An unterminated fence is now *abandoned*: its tail
    is read as markdown again, and the file says so in `parse_error` (naming the
    line) and in a demoted `confidence`, the way `brace.py` reports an
    unterminated `/*`.

    **Exactly one opener is abandoned.**  That is what makes the disclosure
    countable: a file with one typo has one fault, and the message never claims
    more.  It is also what makes the recovery linear -- two passes over the
    file whatever the file contains -- where re-reading until nothing is open
    was quadratic (4x per doubling, 40 s on a 19,200-line file).

    **Height is not always part of that recovery, and where it is not, the
    test says so.**  Fence bodies already count as logical lines before the
    fence skip, so `logical_loc` is the same number closed or unclosed for a
    tail with no further fence-looking line; when the tail carries one, the
    recovery makes it structure and the height moves down by that line.  Both
    halves are pinned: `test_height_is_unchanged_when_the_tail_carries_no_fence`
    and `test_the_recovery_moves_height_when_the_tail_carries_a_fence`.
    """

    # A well-formed document: prose, two code blocks of two marker shapes, and
    # three headings.  Nothing here is malformed, so nothing is inferred.
    BALANCED = (
        "# Title\n"
        "\n"
        "Prose one.\n"
        "\n"
        "```python\n"
        "x = 1\n"
        "```\n"
        "\n"
        "## Second\n"
        "\n"
        "```\n"
        "plain\n"
        "```\n"
        "\n"
        "### Third\n"
    )
    # The same fence, never closed: the defect, at the end of the document.
    UNCLOSED_AT_END = "# Title\n\n```python\nx = 1\n\n## Later\n"
    # ...and at the very first line, where nothing has been read yet.
    UNCLOSED_AT_START = "```python\nx = 1\n\n## Later\n\nMore prose.\n"
    # A four-tilde block and a four-backtick block whose body carries a
    # three-backtick fence of its own: the longer run is the fence, the shorter
    # ones inside it are content.
    LONG_MARKER = (
        "~~~~python\n"
        "x = 1\n"
        "~~~~\n"
        "\n"
        "## Later\n"
        "\n"
        "````python\n"
        "```json\n"
        "{}\n"
        "```\n"
        "````\n"
        "\n"
        "## Third\n"
    )
    # A fence inside a list item is still a fence: CommonMark allows three
    # spaces of indent and this reader is deliberately more lenient than that.
    INDENTED = "- item one\n\n  ```python\n  x = 1\n  ```\n\n## Later\n"
    # A ```` block wrapping a ``` block: the inner run is three backticks, so it
    # cannot close the outer four, and the heading between them is code.
    SHORTER_RUN = (
        "````md\n"
        "```python\n"
        "x = 1\n"
        "```\n"
        "## Not a heading\n"
        "````\n"
        "\n"
        "## Later\n"
    )
    # A closing fence carries nothing after its run, so the ```json that opens a
    # block of its own cannot close the fence above it.  This is the shape that
    # inverted every fence in this repository's own README.
    INFO_STRING = "# Title\n\n```\n\n## A\n\n```json\n{}\n```\n\n## B\n"
    # The same file with a second stray opener in the abandoned tail.  CommonMark
    # reads both files alike -- one unclosed fence at line 3, because a run
    # carrying an info string cannot close the fence above it, so lines 6 and 8
    # are content -- which is why "how many fences are unterminated" has an
    # exact answer and the message must carry that answer and not an invented
    # count of its own.
    TWO_STRAY_OPENERS = (
        "# T\n\n```python\nx = 1\n\n```bash\ny = 2\n```bash\n\n## Later\n"
    )
    # That pair again, one closing fence between them and not the other: the
    # closed reading and the recovered reading of the same document.  The
    # abandoned tail's ``` lines open and close a block of their own, so the two
    # readings agree on every heading and differ only in the height.
    MARKER_IN_TAIL_CLOSED = (
        "# T\n\n````python\nx = 1\n\n```\ny = 2\n```\n\n````\n\n## Later\n"
    )
    MARKER_IN_TAIL_OPEN = "# T\n\n````python\nx = 1\n\n```\ny = 2\n```\n\n## Later\n"

    def parse(self, source: str):
        return parse_text("notes.md", source)

    def test_a_balanced_fence_is_read_as_code(self):
        """Unchanged behaviour: code is not prose and not a heading."""
        result = self.parse(self.BALANCED)
        self.assertEqual([f.name for f in result.floors], ["Title", "Second", "Third"])
        self.assertEqual([f.depth for f in result.floors], [0, 1, 2])
        # `# Title`, `Prose one.`, `x = 1`, `plain`, `## Second`, `### Third`.
        # The two marker pairs are structure, not source.
        self.assertEqual(result.logical_loc, 6)
        self.assertEqual(result.doc_lines, 1)
        self.assertEqual(result.confidence, "high")
        self.assertTrue(result.balanced)
        self.assertEqual(result.parse_error, "")

    def test_an_unterminated_fence_at_the_end_still_yields_its_headings(self):
        """The criterion: a `## Later` heading after an unclosed fence survives.

        For this shape the height is untouched as well (`logical_loc` counts
        fence bodies either way; the shape where it does not is pinned in
        `test_the_recovery_moves_height_when_the_tail_carries_a_fence`).  What
        was lost was the floor, and with it the building's section list.
        """
        result = self.parse(self.UNCLOSED_AT_END)
        self.assertEqual([f.name for f in result.floors], ["Title", "Later"])
        self.assertEqual(result.logical_loc, 3)
        self.assertEqual(result.doc_lines, 1)
        self.assertIn("unterminated code fence", result.parse_error)
        self.assertIn("line 3", result.parse_error)
        self.assertNotEqual(result.confidence, "high")
        self.assertFalse(result.balanced)

    def test_an_unterminated_fence_at_the_start_does_not_hide_the_tail(self):
        """Worst case: the first line is the opener, so the whole file is code.

        Before this, a fence that opened at line 1 made every heading in the
        document disappear and reported them as prose-free code.
        """
        result = self.parse(self.UNCLOSED_AT_START)
        self.assertEqual([f.name for f in result.floors], ["Later"])
        # The tail is prose again, so the documentation count is back too.
        self.assertEqual(result.logical_loc, 3)
        self.assertEqual(result.doc_lines, 2)
        self.assertIn("line 1", result.parse_error)
        self.assertNotEqual(result.confidence, "high")

    def test_a_longer_fence_marker_is_a_fence_of_its_own(self):
        """Four tildes or four backticks: still a fence, and it closes itself."""
        result = self.parse(self.LONG_MARKER)
        self.assertEqual([f.name for f in result.floors], ["Later", "Third"])
        self.assertEqual(result.logical_loc, 6)
        self.assertEqual(result.confidence, "high")
        self.assertTrue(result.balanced)

    def test_an_indented_fence_is_still_a_fence(self):
        result = self.parse(self.INDENTED)
        self.assertEqual([f.name for f in result.floors], ["Later"])
        self.assertEqual(result.logical_loc, 3)
        self.assertEqual(result.confidence, "high")
        self.assertEqual(result.parse_error, "")

    def test_a_shorter_run_does_not_close_a_longer_fence(self):
        """A ``` inside a ```` block is code, so the heading between them is."""
        result = self.parse(self.SHORTER_RUN)
        self.assertEqual([f.name for f in result.floors], ["Later"])
        self.assertNotIn("Not a heading", [f.name for f in result.floors])
        self.assertEqual(result.logical_loc, 5)
        self.assertEqual(result.confidence, "high")

    def test_an_info_string_cannot_close_a_fence(self):
        """```` ```json ```` opens a block; it does not close the one above it."""
        result = self.parse(self.INFO_STRING)
        self.assertEqual([f.name for f in result.floors], ["Title", "B"])
        self.assertEqual(result.logical_loc, 5)
        self.assertEqual(result.confidence, "high")
        self.assertEqual(result.parse_error, "")

    def test_height_is_unchanged_when_the_tail_carries_no_fence(self):
        """The common shape: the recovery costs floors, not a single line.

        Fence bodies increment `logical` before the fence skip, so for a tail
        with no fence-looking line of its own -- one stray opener, which is what
        the defect looks like -- closing the fence changes a document's floors
        and its documentation count and not one line of its height.  Height is
        logical source lines, never the parser's opinion about which of them are
        code.  The other half of this is the next test, not an omission.
        """
        closed = self.parse(
            "# Title\n\n```python\nx = 1\n```\n\n## Later\n\nMore prose.\n"
        )
        unclosed = self.parse(
            "# Title\n\n```python\nx = 1\n\n## Later\n\nMore prose.\n"
        )
        self.assertEqual(closed.logical_loc, unclosed.logical_loc)
        self.assertEqual([f.name for f in closed.floors], [f.name for f in unclosed.floors])

    def test_the_recovery_moves_height_when_the_tail_carries_a_fence(self):
        """Where that stops holding -- pinned, because it is the truth.

        The abandoned tail here carries fence-looking lines of its own.  Obeyed,
        they are two lines of code inside the block and the document is 6 logical
        lines; under the recovery they open and close a block of their own, which
        is structure, so the same document reads 4.  Neither number is a mistake
        -- they are two readings of one broken file -- and both readings find the
        same two headings, which is what makes this a statement about height and
        nothing else.  The file is told which reading it got, so the movement is
        never silent.
        """
        closed = self.parse(self.MARKER_IN_TAIL_CLOSED)
        recovered = self.parse(self.MARKER_IN_TAIL_OPEN)
        self.assertEqual([f.name for f in closed.floors], ["T", "Later"])
        self.assertEqual([f.name for f in recovered.floors], ["T", "Later"])
        self.assertEqual(closed.logical_loc, 6)
        self.assertEqual(recovered.logical_loc, 4)
        self.assertEqual(closed.confidence, "high")
        self.assertEqual(recovered.confidence, "low")
        self.assertIn("line 3", recovered.parse_error)

    def test_one_unterminated_fence_is_one_fault_named_by_its_line(self):
        """The exact note on a known file, because a count was the lie.

        This document has one unclosed fence, at line 3 -- markdown-it and
        CommonMark both agree -- and the message says one, by line.  Peeling
        until nothing was open instead reported "3 unterminated code fences
        (opened at lines 3, 6, 8)" for it, i.e. invented two faults out of its
        own recovery.

        It also pins the price of abandoning exactly one opener: the recovered
        reading opens a fence at line 6, so `## Later` is below it and is not a
        floor.  The note says so rather than hiding it, and a design that peeled
        past line 6 would change this test, not surprise it.
        """
        result = self.parse(self.TWO_STRAY_OPENERS)
        self.assertEqual(
            result.parse_error,
            "unterminated code fence opened at line 3: its tail is read as "
            "markdown, not code, so the floors below it are inferred; the "
            "reading still ends inside a fence at line 6, read as code",
        )
        self.assertNotIn("2 unterminated", result.parse_error)
        self.assertNotIn("3 unterminated", result.parse_error)
        self.assertEqual([f.name for f in result.floors], ["T"])
        self.assertEqual(result.confidence, "low")
        self.assertFalse(result.balanced)
        # A file with no stray fence has no note at all, so a count of zero is
        # silence rather than a message.
        self.assertEqual(self.parse(self.BALANCED).parse_error, "")

    def test_the_recovery_is_two_passes_however_many_strays(self):
        """A file of stray openers costs two passes, not one per opener.

        Re-reading until nothing was open was quadratic: 4x per doubling, 40 s
        on a 19,200-line file of 19 KB, and nothing in the analyzer bounded the
        input it ran on.  The bound asserted here is *structural* -- two passes
        means at most two fence matches per line -- because that cannot be
        confused by a busy machine, and the peel loop needed 3,201 passes over
        this same 9,600-line file (~30 million matches against the 19,204
        allowed).  The clock after it is the same guard on the shape of the
        work at 5 s: measured 0.007 s for this parse and 9.83 s for the peel
        loop, so a machine would have to run ~700x slower than this one to reach
        the bound.
        """
        lines = 9600
        source = "".join("```py\nbody\n\n" for _ in range(lines // 3))

        class _Counting:
            def __init__(self, pattern):
                self.pattern = pattern
                self.calls = 0

            def match(self, text):
                self.calls += 1
                return self.pattern.match(text)

        counter = _Counting(markup_mod._FENCE)
        original = markup_mod._FENCE
        markup_mod._FENCE = counter
        try:
            start = time.perf_counter()
            result = parse_text("strays.md", source)
            took = time.perf_counter() - start
        finally:
            markup_mod._FENCE = original

        self.assertLessEqual(counter.calls, 2 * lines + 4)
        self.assertLess(took, 5.0)
        # Measured, not vacuous: the file is 9,600 lines and the recovery ran.
        self.assertEqual(result.confidence, "low")
        self.assertIn("unterminated code fence opened at line 1", result.parse_error)
        self.assertLess(result.logical_loc, lines)

    def test_the_recovery_is_skipped_past_its_cap_and_says_so(self):
        """The size guard is a declared cut, not a silent one.

        Past `MAX_RECOVERY_BYTES` the second pass is skipped and the
        pre-existing reading stands: the fence is obeyed, so the tail is code
        and its headings are not floors.  That is a worse reading than the
        recovery gives, which is exactly why the note has to appear.
        """
        from analyzer.parse.markup import MAX_RECOVERY_BYTES

        padding = "a line of prose in a very large document\n"
        filler = padding * (MAX_RECOVERY_BYTES // len(padding) + 8)
        source = "# Title\n\n" + filler + "```py\ncode\n\n## Later\n"
        self.assertGreater(len(source), MAX_RECOVERY_BYTES)
        result = self.parse(source)
        self.assertEqual([f.name for f in result.floors], ["Title"])
        self.assertIn("unterminated code fence opened at line", result.parse_error)
        self.assertIn("MAX_RECOVERY_BYTES", result.parse_error)
        self.assertIn("recovery was skipped", result.parse_error)
        self.assertEqual(result.confidence, "low")
        self.assertFalse(result.balanced)
        # Just under the cap the same shape is recovered, so the guard is the
        # only difference between the two answers.
        small = "# Title\n\n" + padding * 4 + "```py\ncode\n\n## Later\n"
        self.assertEqual([f.name for f in self.parse(small).floors], ["Title", "Later"])


if __name__ == "__main__":
    unittest.main()
