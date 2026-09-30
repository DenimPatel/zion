"""Parser tests: the numbers that decide building shape."""

from __future__ import annotations

import inspect
import json
import os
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
        for every floor, and a floor it could not close is not reported at
        medium confidence."""
        tail = "  doWork();\n" * (FLOOR_SPAN_CAP + 500)
        source = "function huge() {\n" + tail  # no closing brace at all
        started = time.time()
        result = parse_brace(source, "javascript")
        elapsed = time.time() - started

        self.assertEqual([f.name for f in result.floors], ["huge"])
        self.assertEqual(result.confidence, "low")
        # The walk stopped at the cap instead of at the end of the file.
        self.assertEqual(result.floors[0].end_line, 1 + FLOOR_SPAN_CAP)
        self.assertLess(elapsed, 5.0)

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
        self.assertEqual([(f.name, f.line, f.end_line) for f in result.floors],
                         [("small", 1, 6), ("after", 6, 9)])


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
        cases = {
            '{"a": 1, "b": 2}': 2,
            '{"t": [1, 2, 3], "big": [{"x": 1}, {"x": 2}, {"x": 3}, {"x": 4}]}': 4,
            "[1, 2, 3, 4, 5]": 5,
            '{"empty": []}': 1,
        }
        for body, expected in cases.items():
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
                fh.write(body)
                path = fh.name
            self.addCleanup(os.unlink, path)
            largest, keys, _ = count_json_rows(path)
            self.assertEqual(max(largest, keys), expected, body)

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
        self.assertEqual(max(largest, keys), 2)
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


class FilenameTests(unittest.TestCase):
    """The wider name lists, staged for metrics.py to adopt."""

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


class GenericFallbackTests(unittest.TestCase):
    def test_unknown_language_degrades_gracefully(self):
        result = parse_text("data.weird", "# comment\nvalue\nvalue2\n")
        self.assertEqual(result.confidence, "low")
        self.assertEqual(result.logical_loc, 3)
        self.assertEqual(result.comment_lines, 1)


if __name__ == "__main__":
    unittest.main()
