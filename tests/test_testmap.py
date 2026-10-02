"""How sure a floor's attribution is, and whether a district is tested at all.

`test_trade_and_clones.py` holds the boundaries of the test map -- the name
stems, the `FLOOR_LIMIT` cap, the deployment languages that are not source.  This
file holds the two claims that can be *wrong* rather than merely bounded:

- a floor is credited to a test when the test's text happens to contain the name
  inside a longer word, or inside a comment, so a function nobody calls reads as
  covered (`FLOOR_CONFIDENCE` says which kind of match it was);
- one linked file out of three hundred makes a whole district read as tested, so
  the district's ratio carries its own population and says whether a test could
  have linked there at all.
"""

from __future__ import annotations

import os
import subprocess
import unittest

from support import TempRepoCase, git_commit

from analyzer import testmap


def _write(repo: str, rel: str, body: str) -> None:
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path) or repo, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)


def _init(repo: str) -> None:
    os.makedirs(repo)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)


BRANCHY = "".join(
    f"    if value == {i} and value > {i - 1}:\n        value += 1\n" for i in range(9)
)


class FloorConfidenceTests(TempRepoCase):
    def _build(self, source: str, test_body: str) -> tuple:
        repo = self.scratch()
        _init(repo)
        _write(repo, "lib/widget.py", source)
        _write(repo, "tests/test_widget.py", test_body)
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        return analysis, {f.rel: f for f in analysis.files}["lib/widget.py"]

    def test_a_name_inside_a_longer_identifier_is_not_coverage(self):
        # `render` appears only inside `render_markdown`, so the old substring
        # rule credited it.  It is a mention, not a call.
        analysis, widget = self._build(
            "def render(parts):\n    return parts\n\n\n"
            "def render_markdown(text):\n    return text\n\n\n"
            f"def quiet(value):\n{BRANCHY}    return value\n",
            "from lib.widget import render_markdown\n\n\n"
            "def test_render_markdown():\n    assert render_markdown('') == ''\n",
        )
        self.assertEqual(widget.tested_floors, ["render_markdown"])
        self.assertNotIn("render", widget.tested_floors)
        self.assertEqual(widget.floor_test_confidence["render"], "text-substring")
        self.assertEqual(widget.floor_test_confidence["render_markdown"], "stem")
        self.assertEqual(widget.floor_test_confidence["quiet"], "none")
        # A mention is not a call, so the branchy floor is back in the risky list.
        self.assertEqual(widget.untested_risky_floors, ["quiet"])
        # The file-level link is untouched: a test is still linked to this file,
        # and the stricter floor rule may not demote that to "untested".
        self.assertTrue(analysis.flags.tests)
        self.assertTrue(widget.is_tested)
        self.assertEqual(widget.tested_by, ["tests/test_widget.py"])

    def test_a_mention_in_a_comment_is_not_coverage(self):
        # The only `log` in this test is inside a comment.  A comment is not a
        # token, so the function is not credited -- Python test files are read as
        # tokens precisely so this can be told from a call.
        analysis, widget = self._build(
            "def log(line):\n    return line\n",
            "from lib import widget\n\n\n"
            "# log is covered by the integration suite, not from here\n"
            "def test_something():\n    assert widget is not None\n",
        )
        self.assertEqual(widget.tested_floors, [])
        self.assertEqual(widget.floor_test_confidence["log"], "none")
        # The file-level link is untouched: a test is still linked to this file,
        # and a stricter floor rule may not demote that to "untested".
        self.assertTrue(analysis.flags.tests)
        self.assertTrue(widget.is_tested)

    def test_a_string_literal_is_not_coverage_either(self):
        _analysis, widget = self._build(
            "def log(line):\n    return line\n",
            "from lib import widget\n\n\nMARKERS = ['log', 'other']\n\n\n"
            "def test_markers():\n    assert len(MARKERS) == 2\n",
        )
        self.assertEqual(widget.tested_floors, [])
        self.assertEqual(widget.floor_test_confidence["log"], "none")

    def test_a_call_is_still_credited_with_its_own_name(self):
        # The other direction: the rule has to keep crediting what really is
        # called, or it is not a stricter rule but a broken one.
        _analysis, widget = self._build(
            "def log(line):\n    return line\n",
            "from lib import widget\n\n\n"
            "def test_log():\n    assert widget.log('x') == 'x'\n",
        )
        self.assertEqual(widget.tested_floors, ["log"])
        self.assertEqual(widget.floor_test_confidence["log"], "stem")


class FloorConfidenceRuleTests(unittest.TestCase):
    """`floor_confidence` on names the parsers here do not emit, so the rule is
    pinned directly rather than through a fixture that cannot produce them."""

    def test_only_the_defining_symbol_counts(self):
        # `Widget::render` is the brace-parser shape: a class and its method no
        # longer share one verdict, because only `render` is the definition.
        self.assertEqual(testmap.floor_confidence("Widget::render", {"render"}), "stem")
        self.assertEqual(testmap.floor_confidence("Widget::render", {"widget"}), "none")
        self.assertEqual(
            testmap.floor_confidence("Widget::render", {"render_markdown"}), "text-substring"
        )
        self.assertEqual(testmap.floor_confidence("mod.render", {"mod"}), "none")

    def test_a_name_under_three_characters_is_never_credited(self):
        # `id`, `ok` and `el` name a test's own locals more often than a function.
        self.assertEqual(testmap.floor_confidence("go", {"go"}), "none")
        self.assertEqual(testmap.floor_confidence("Widget::go", {"go"}), "none")

    def test_the_three_levels_are_the_ones_the_payload_carries(self):
        self.assertEqual(testmap.FLOOR_CONFIDENCE, ("none", "stem", "text-substring"))
        # The backlog's own example: `debt` was credited by `debts`,
        # `debt_markers` or `readme_debt`.
        for name, words, expected in (
            ("render", {"render"}, "stem"),
            ("render", {"render_markdown"}, "text-substring"),
            ("debt", {"readme_debt", "debts"}, "text-substring"),
            ("debt", {"sprocket"}, "none"),
            ("render", set(), "none"),
        ):
            self.assertEqual(testmap.floor_confidence(name, words), expected, (name, words))


class NoLinkedTestTests(TempRepoCase):
    def test_a_file_with_no_linked_test_attributed_no_floor_at_all(self):
        # `{}` means "no linked test, so no floor was searched for", which is a
        # different statement from a searched-for floor that missed -- so the map
        # is total for a file that has a test and absent for one that has none.
        repo = self.scratch()
        _init(repo)
        _write(repo, "lib/linked.py", "def serve():\n    return 1\n")
        _write(repo, "lib/lonely.py", "def quiet():\n    return 2\n")
        _write(repo, "tests/test_linked.py", "from lib.linked import serve\n\ndef test_serve():\n    assert serve()\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        by_rel = {f.rel: f for f in analysis.files}
        linked = by_rel["lib/linked.py"]
        self.assertTrue(linked.is_tested)
        self.assertEqual(sorted(linked.floor_test_confidence), ["serve"])
        self.assertEqual(by_rel["lib/lonely.py"].floor_test_confidence, {})
        self.assertEqual(by_rel["lib/lonely.py"].tested_floors, [])


JS = """\
export function drawFrame(root) {
  const parts = root.children;
  return parts.length;
}

export function hideFrame(root) {
  return drawFrame(root) - 1;
}
"""


class DistrictTestRatioTests(TempRepoCase):
    """`testRatio` is a ratio over a population, and the population is the
    point: `tested` out of `source`, never a bare share."""

    def _city(self):
        repo = self.scratch()
        _init(repo)
        # Three Python sources, one of which a test names.
        _write(repo, "app/service.py", "def serve():\n    return 1\n")
        _write(repo, "app/billing.py", "def charge():\n    return 2\n")
        _write(repo, "app/cart.py", "def total():\n    return 3\n")
        # Four JavaScript sources and no JavaScript test file anywhere.
        _write(repo, "ui/view.js", JS)
        _write(repo, "ui/panel.js", JS)
        _write(repo, "ui/grid.js", JS)
        _write(repo, "ui/table.js", JS)
        _write(
            repo, "tests/test_service.py",
            "from app.service import serve\n\n\ndef test_serve():\n    assert serve() == 1\n",
        )
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        return analysis, testmap.district_test_coverage(analysis)

    def test_one_linked_file_of_three_is_not_a_tested_district(self):
        analysis, coverage = self._city()
        app = coverage["app"]
        self.assertEqual((app.tested, app.source), (1, 3))
        self.assertEqual(app.ratio, 0.3333)
        self.assertEqual(app.untested, 2)
        self.assertEqual(app.untested_share, 0.6667)
        self.assertTrue(app.measured)
        self.assertEqual(app.verdict, "linked")
        self.assertTrue(analysis.flags.tests)

    def test_a_district_no_test_could_link_is_not_measured(self):
        _analysis, coverage = self._city()
        ui = coverage["ui"]
        # The population is stated even though the ratio is refused: 4 source
        # files, no test file in JavaScript anywhere, so nothing could link.
        self.assertEqual((ui.tested, ui.source, ui.untested), (0, 4, 4))
        self.assertFalse(ui.linkable)
        self.assertFalse(ui.measured)
        self.assertEqual(ui.ratio, -1.0)
        self.assertEqual(ui.untested_share, -1.0)
        self.assertEqual(ui.verdict, "no-test-could-link")

    def test_the_tests_folder_is_no_source_rather_than_all_untested(self):
        _analysis, coverage = self._city()
        tests = coverage["tests"]
        self.assertEqual((tests.source, tests.tested, tests.untested), (0, 0, 0))
        self.assertFalse(tests.measured)
        self.assertEqual(tests.ratio, -1.0)
        self.assertEqual(tests.verdict, "no-source")

    def test_every_source_file_appears_in_exactly_one_district(self):
        analysis, coverage = self._city()
        counted = sum(stat.source for stat in coverage.values())
        sources = [f for f in analysis.files if testmap._is_source(f)]
        self.assertEqual(counted, len(sources))
        self.assertEqual(counted, 7)

    def test_a_language_with_no_test_file_is_named_as_a_resolver_limit(self):
        analysis, _coverage = self._city()
        notes = [n for n in analysis.flags.notes if "javascript" in n]
        self.assertEqual(len(notes), 1)
        self.assertIn("No test file is written in javascript", notes[0])
        self.assertIn("4 source files", notes[0])
        self.assertIn("not a coverage finding", notes[0])
        # Python has test files here, so it is not named, and the note does not
        # read as a finding against the untested Python sources either.
        self.assertEqual([n for n in analysis.flags.notes if "python" in n], [])
        ui = {f.rel: f for f in analysis.files}["ui/view.js"]
        self.assertTrue(ui.is_untested)  # the file-level marker is unchanged
        self.assertEqual(ui.tested_floors, [])

    def test_no_linkable_test_leaves_every_district_unmeasured(self):
        repo = self.scratch()
        _init(repo)
        _write(repo, "lib/thing.py", "def go():\n    return 1\n")
        _write(repo, "lib/other.py", "def stop():\n    return 2\n")
        _write(repo, "tests/test_nothing.py", "def test_x():\n    assert True\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        coverage = testmap.district_test_coverage(analysis)
        self.assertFalse(analysis.flags.tests)
        self.assertEqual(sorted(coverage), ["lib", "tests"])
        for key, stat in coverage.items():
            self.assertEqual(stat.ratio, -1.0, key)
            self.assertEqual(stat.untested_share, -1.0, key)
            self.assertFalse(stat.measured, key)
        self.assertEqual(coverage["lib"].source, 2)
        self.assertEqual(coverage["lib"].verdict, "not-measured")
        self.assertEqual(coverage["tests"].verdict, "no-source")
        # The degenerate whole-repository case says itself, once, and does not
        # add a second line blaming each language in turn.
        notes = [n for n in analysis.flags.notes if "resolver had nothing" in n]
        self.assertEqual(notes, [])
        self.assertIn(
            "No test could be linked to a source file by import or name - untested markers disabled.",
            analysis.flags.notes,
        )


if __name__ == "__main__":
    unittest.main()
