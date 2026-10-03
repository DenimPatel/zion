"""Documentation tests: the repository's own Markdown must survive a renderer.

The reader that matters here is not the analyzer but GitHub: a fence that is
never closed turns every heading and table below it into monospace text, and
nothing in the tree notices. ``README.md`` shipped one such fence at line 40 for
long enough to hide three of its own headings and its 52-row legend table
(IMP-091), so the shape is pinned here rather than re-checked by eye.

The fence rule is ``parse/markup.py``'s, not CommonMark's: a closing run must
be the same character as the opener, at least as long, and carry nothing after
it, so a ``json`` info string on a run cannot close the fence above it and a
three-backtick run inside a four-backtick block is content.
"""

from __future__ import annotations

import os
import re
import unittest

from support import ROOT

DOC_FILES = ("README.md", "CLAUDE.md")

FENCE = re.compile(r"^(\s{0,3})(`{3,}|~{3,})(.*)$")
ATX = re.compile(r"^(#{1,6})\s")


def _fence_spans(lines):
    """``(open, close)`` 1-based line pairs, plus the opener left unclosed."""
    spans = []
    char = ""
    length = 0
    start = 0
    for number, raw in enumerate(lines, 1):
        match = FENCE.match(raw)
        if not match:
            continue
        run, rest = match.group(2), match.group(3).strip()
        if not start:
            start, char, length = number, run[0], len(run)
        elif run[0] == char and len(run) >= length and not rest:
            spans.append((start, number))
            start = 0
    return spans, start


def _headings_inside(lines):
    """Headings a renderer would paint as code, at ``##`` and deeper."""
    spans, _ = _fence_spans(lines)
    inside = []
    for open_line, close_line in spans:
        for number in range(open_line + 1, close_line):
            if ATX.match(lines[number - 1]) and len(ATX.match(lines[number - 1]).group(1)) >= 2:
                inside.append((number, lines[number - 1].strip()))
    return inside


class MarkdownFenceTests(unittest.TestCase):
    def test_every_root_document_balances_its_fences(self):
        for name in DOC_FILES:
            with self.subTest(document=name):
                path = os.path.join(ROOT, name)
                with open(path, encoding="utf-8") as fh:
                    lines = fh.read().split("\n")
                markers = [n for n, raw in enumerate(lines, 1) if FENCE.match(raw)]
                self.assertEqual(
                    len(markers) % 2, 0, "%s has an odd number of fence lines: %s" % (name, markers)
                )
                _, unclosed = _fence_spans(lines)
                self.assertEqual(unclosed, 0, "%s never closes the fence opened at line %d" % (name, unclosed))

    def test_no_section_heading_sits_inside_a_code_block(self):
        for name in DOC_FILES:
            with self.subTest(document=name):
                path = os.path.join(ROOT, name)
                with open(path, encoding="utf-8") as fh:
                    lines = fh.read().split("\n")
                self.assertEqual(_headings_inside(lines), [], "%s hides headings in a code block" % name)

    def test_the_readme_legend_table_renders_as_a_table(self):
        """The regression itself: the 52-row table was inside the stray fence."""
        path = os.path.join(ROOT, "README.md")
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().split("\n")
        spans, _ = _fence_spans(lines)
        legend = next(n for n, raw in enumerate(lines, 1) if raw.startswith("## The legend"))
        for open_line, close_line in spans:
            self.assertFalse(
                open_line < legend < close_line,
                "## The legend (line %d) is inside the code block opened at line %d"
                % (legend, open_line),
            )
        header = legend + 4
        self.assertTrue(lines[header - 1].startswith("| Repo signal"), lines[header - 1])
        self.assertTrue(lines[header].startswith("|---"), lines[header])


if __name__ == "__main__":
    unittest.main()