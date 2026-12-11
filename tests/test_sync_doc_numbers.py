"""`tools/sync_doc_numbers.py`: documented suite sizes follow the tree in one step.

A change that adds a test used to leave `README.md` and `CLAUDE.md` naming the
old count, and `DocumentedNumbersTests` failed a correct change on a number.
The tool rewrites exactly the text that gate reads, and these tests hold it to
the gate's own patterns and count.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from support import ROOT

sys.path.insert(0, os.path.join(ROOT, "tools"))
import sync_doc_numbers as tool  # noqa: E402

import test_docs  # noqa: E402

TOOL = os.path.join(ROOT, "tools", "sync_doc_numbers.py")


class SyncDocNumbersTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tempfile.mkdtemp(prefix="zion-sync-")
        self.addCleanup(shutil.rmtree, self.root, True)
        os.makedirs(os.path.join(self.root, "tests"))
        for name in ("test_alpha.py", "test_beta.py"):
            with open(os.path.join(self.root, "tests", name), "w", encoding="utf-8") as fh:
                fh.write(
                    "import unittest\n"
                    "class A(unittest.TestCase):\n"
                    "    def test_one(self): pass\n"
                    "    def test_two(self): pass\n"
                    "    def helper(self): pass\n"
                )

    def _write(self, name: str, text: str) -> None:
        with open(os.path.join(self.root, name), "w", encoding="utf-8") as fh:
            fh.write(text)

    def _read(self, name: str) -> str:
        with open(os.path.join(self.root, name), encoding="utf-8") as fh:
            return fh.read()

    def test_the_count_is_the_gates_count_on_this_repository(self):
        self.assertEqual(tool.suite_size(), test_docs._suite_size())

    def test_stale_figures_are_rewritten_in_both_phrasings(self):
        self._write("README.md", "The suite is **9 tests across 7 modules** today.\ntests/   1,204 stdlib tests\n")
        self._write("CLAUDE.md", "Tests (9 tests in 7 modules, stdlib only):\n")
        changes = tool.sync(self.root, write=True)
        self.assertEqual(len(changes), 3, changes)
        self.assertIn("**4 tests across 2 modules**", self._read("README.md"))
        self.assertIn("tests/   4 stdlib tests", self._read("README.md"))
        self.assertIn("Tests (4 tests in 2 modules,", self._read("CLAUDE.md"))
        # What the tool wrote is what the gate reads back, by the gate's own patterns.
        for name in ("README.md", "CLAUDE.md"):
            for tests, modules in __import__("re").findall(test_docs.SUITE_SIZE, self._read(name)):
                self.assertEqual((int(tests), int(modules)), (4, 2))

    def test_a_second_run_changes_nothing(self):
        self._write("README.md", "**9 tests across 7 modules**\n")
        self._write("CLAUDE.md", "(9 tests in 7 modules)\n")
        tool.sync(self.root, write=True)
        self.assertEqual(tool.sync(self.root, write=True), [])

    def test_check_mode_reports_and_writes_nothing(self):
        self._write("README.md", "**9 tests across 7 modules**\n")
        self._write("CLAUDE.md", "(4 tests in 2 modules)\n")
        proc = subprocess.run(
            [sys.executable, TOOL, "--check", "--root", self.root], capture_output=True, text=True
        )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("README.md:1", proc.stdout)
        self.assertIn("**9 tests across 7 modules**", self._read("README.md"))

    def test_check_mode_passes_when_the_documents_agree(self):
        self._write("README.md", "**4 tests across 2 modules**\n")
        self._write("CLAUDE.md", "(4 tests in 2 modules)\n")
        proc = subprocess.run(
            [sys.executable, TOOL, "--check", "--root", self.root], capture_output=True, text=True
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_text_that_is_not_a_figure_is_left_alone(self):
        prose = "Run the 3 tests you changed, then the suite. 12 modules import it.\n"
        self._write("README.md", prose + "**9 tests across 7 modules**\n")
        self._write("CLAUDE.md", "(9 tests in 7 modules)\n")
        tool.sync(self.root, write=True)
        self.assertTrue(self._read("README.md").startswith(prose))


if __name__ == "__main__":
    unittest.main()
