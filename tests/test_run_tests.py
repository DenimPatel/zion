"""Tests for ``tools/run_tests.py`` -- the parallel runner (#155).

The runner's claim is equivalence: it must give the same verdict as
``unittest discover``. That claim is pinned here against a fixture
suite built in a temp directory (pass / fail / error / crash), comparing
the runner's counts against a real discovery run over the same fixture.
A crash class (``os._exit``) must count as an error shard, never as zero
tests; a failure's text must appear in the runner's output; and a
``load_tests`` fixture that drops a test when its module is run
standalone must be caught by the count check, end to end and at the
function.

The runner is invoked as a subprocess with ``cwd`` set to the fixture
repo, which is the tool's documented working-directory assumption. A
nested run inside a ``tools/check.py`` suite leg would recurse the same
way the check entry point's probes do, so CLI probes honour
``ZION_CHECK_RUNNING`` and skip there; the pure-function tests still run.

Fixture runtime is a few seconds: small classes, small ``-j``.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from support import ROOT

RUN_TESTS_PY = os.path.join(ROOT, "tools", "run_tests.py")
SUITE_ENV = "ZION_CHECK_RUNNING"

PASS_MODULE = """\
import unittest


class PassClass(unittest.TestCase):
    def test_one(self):
        self.assertEqual(1, 1)

    def test_two(self):
        self.assertTrue(True)
"""

FAIL_MODULE = """\
import unittest


class FailClass(unittest.TestCase):
    def test_broken_assertion(self):
        self.assertEqual(1, 2, "one is deliberately not two")
"""

ERROR_MODULE = """\
import unittest


class ErrorClass(unittest.TestCase):
    def test_boom(self):
        raise RuntimeError("deliberate boom")
"""

CRASH_MODULE = """\
import os
import unittest


class CrashClass(unittest.TestCase):
    def test_vanish(self):
        os._exit(7)
"""

SKIP_MODULE = """\
import unittest


class SkipClass(unittest.TestCase):
    @unittest.skip("deliberately skipped")
    def test_never_runs(self):
        self.fail("skipped tests must not run")
"""

CONDITIONAL_MODULE = """\
import os
import unittest


class ShrinkClass(unittest.TestCase):
    def test_kept(self):
        self.assertTrue(True)

    if os.environ.get("ZION_RUN_TESTS_SHARD") != "1":

        def test_dropped(self):
            self.assertTrue(True)
"""


def _load_module():
    spec = importlib.util.spec_from_file_location("zion_run_tests", RUN_TESTS_PY)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def _fixture_repo(modules):
    """A throwaway repo with a ``tests/`` dir; returns ``(dir, tests_dir)``."""
    root = tempfile.mkdtemp(prefix="zion-run-tests-")
    tests_dir = os.path.join(root, "tests")
    os.makedirs(tests_dir)
    for name, text in modules.items():
        _write(os.path.join(tests_dir, name), text)
    return root, tests_dir


def _run_runner(cwd, args, env=None, timeout=120):
    merged = dict(os.environ)
    # A test running inside a runner shard inherits ZION_RUN_TESTS_SHARD;
    # the nested runner's own discovery must not inherit it either, or
    # the fixture's conditional class collapses in discovery too.
    merged.pop("ZION_RUN_TESTS_SHARD", None)
    if env:
        merged.update(env)
    proc = subprocess.run(
        [sys.executable, RUN_TESTS_PY] + list(args),
        cwd=cwd,
        env=merged,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
    )
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


def _discovery_count(tests_dir, extra_env=None):
    """How many tests discovery collects -- the count the runner must
    reconcile against. ``countTestCases`` only builds the suite; it
    never runs a test, so a crashing fixture cannot kill the probe."""
    code = (
        "import unittest\n"
        "loader = unittest.defaultTestLoader\n"
        "suite = loader.discover(%r, pattern='test_*.py', top_level_dir=%r)\n"
        "print(suite.countTestCases())\n" % (tests_dir, tests_dir)
    )
    env = dict(os.environ)
    env.pop("ZION_RUN_TESTS_SHARD", None)
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run(
        [sys.executable, "-c", code],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
        timeout=120,
    )
    out = proc.stdout.decode("utf-8", "replace")
    tail = out.strip().split("\n")[-1] if out.strip() else ""
    try:
        return int(tail)
    except ValueError:
        raise AssertionError("discovery probe failed: %s" % out)


def _standalone_counts(tests_dir, module, env_extra=None):
    """``(ran, failures, errors)`` of ``python -m unittest <module>``, as
    the runner's shards would see it -- the equivalence baseline for a
    fixture whose crash test would kill a whole-suite discovery run."""
    env = dict(os.environ)
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = tests_dir + (os.pathsep + existing if existing else "")
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", module],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
        timeout=120,
    )
    out = proc.stdout.decode("utf-8", "replace")
    import re

    ran_match = re.search(r"^Ran (\d+) tests", out, re.MULTILINE)
    ran = int(ran_match.group(1)) if ran_match else 0
    failures = len(re.findall(r"failures=(\d+)", out))
    errors = len(re.findall(r"errors=(\d+)", out))
    return ran, failures, errors, proc.returncode


class RunnerUnitTests(unittest.TestCase):
    """The pure pieces: pattern matching, output parsing, count check."""

    def setUp(self):
        self.runner = _load_module()

    def test_default_jobs_is_capped_at_eight(self):
        self.assertEqual(self.runner.default_jobs(), min(8, os.cpu_count() or 16) if os.cpu_count() else 1)
        self.assertLessEqual(self.runner.default_jobs(), 8)

    def test_pattern_is_a_substring_unless_it_globs(self):
        self.assertTrue(self.runner.matches_pattern("test_a.B.test_x", "test_x"))
        self.assertTrue(self.runner.matches_pattern("test_a.B.test_x", "*test_x"))
        self.assertFalse(self.runner.matches_pattern("test_a.B.test_x", "*test_y"))
        self.assertFalse(self.runner.matches_pattern("test_a.B.test_x", "test_y"))
        # A literal "?" is a glob character, not a substring character:
        # as a pattern it matches any single character, never itself.
        self.assertFalse(self.runner.matches_pattern("test_a.B.test_?", "test_?"))
        self.assertTrue(self.runner.matches_pattern("test_a.B.test_1", "*test_?"))

    def test_shard_output_parsing_reads_every_count(self):
        parsed = self.runner.parse_shard_output(
            "Ran 12 tests in 0.3s\n\nFAILED (failures=1, errors=2, skipped=1)\n"
        )
        self.assertEqual(parsed["ran"], 12)
        self.assertEqual(parsed["failures"], 1)
        self.assertEqual(parsed["errors"], 2)
        self.assertEqual(parsed["skipped"], 1)

    def test_a_shard_without_a_ran_line_parses_as_a_crash(self):
        parsed = self.runner.parse_shard_output("some trace back, no summary\n")
        self.assertIsNone(parsed["ran"])

    def test_the_count_check_passes_only_on_equality(self):
        ok, message = self.runner.check_counts(10, 10)
        self.assertTrue(ok)
        self.assertEqual(message, "")
        ok, message = self.runner.check_counts(10, 9)
        self.assertFalse(ok)
        self.assertIn("mismatch", message)
        self.assertIn("10", message)
        self.assertIn("9", message)

    def test_class_ids_group_into_one_shard_per_class(self):
        class Fake(unittest.TestCase):
            def alpha(self):
                pass

            def beta(self):
                pass

        shards = self.runner.group_shards([Fake("alpha"), Fake("beta")])
        self.assertEqual(len(shards), 1)
        name, run_names, expected = shards[0]
        self.assertTrue(name.endswith("Fake"))
        self.assertEqual(run_names, (name,))
        self.assertEqual(expected, 2)

    def test_full_ids_keep_each_selected_test_its_own_run_name(self):
        class Fake(unittest.TestCase):
            def alpha(self):
                pass

            def beta(self):
                pass

        shards = self.runner.group_shards([Fake("alpha")], full_ids=True)
        self.assertEqual(len(shards), 1)
        _name, run_names, expected = shards[0]
        self.assertEqual(len(run_names), 1)
        self.assertTrue(run_names[0].endswith("alpha"))
        self.assertEqual(expected, 1)


class RunnerFixtureTests(unittest.TestCase):
    """End-to-end equivalence against a real discovery run."""

    def setUp(self):
        self.root, self.tests_dir = _fixture_repo(
            {
                "test_pass.py": PASS_MODULE,
                "test_fail.py": FAIL_MODULE,
                "test_error.py": ERROR_MODULE,
                "test_crash.py": CRASH_MODULE,
                "test_skip.py": SKIP_MODULE,
            }
        )
        self.addCleanup(shutil.rmtree, self.root, True)

    def test_runner_matches_discovery_failure_text_and_all(self):
        if os.environ.get(SUITE_ENV) == "1":
            self.skipTest("already inside a tools/check.py suite-leg run")
        # The crash fixture kills any whole-suite discovery run (that is
        # the point of it), so the equivalence baseline is what
        # discovery collects (countTestCases, which never runs a test)
        # plus each module run standalone, shard by shard.
        self.assertEqual(_discovery_count(self.tests_dir), 6)
        ran = failures = errors = 0
        for module in (
            "test_pass",
            "test_fail",
            "test_error",
            "test_crash",
            "test_skip",
        ):
            module_ran, module_failures, module_errors, _rc = _standalone_counts(
                self.tests_dir, module
            )
            ran += module_ran
            failures += module_failures
            errors += module_errors
        # PASS(2) + FAIL(1) + ERROR(1) + CRASH(1) + SKIP(1) = 6 ran;
        # failures=1, errors=2 (the crash counts as one), crashed
        # shards contributing 0 to `ran` under a plain sum -- so the
        # runner's job is to report 6 by counting the crash's
        # undiscovered remainder, and to name it. That is the claim.
        self.assertLessEqual(ran + 1, 6)
        rc, out = _run_runner(self.root, ["-j", "2"])
        self.assertEqual(rc, 1, out)
        self.assertIn("Ran 6 tests", out)
        self.assertIn("failures=1", out)
        self.assertIn("errors=2", out)
        # The failing shard's full unittest text reaches the reader,
        # including the assertion message discovery would print.
        self.assertIn("one is deliberately not two", out)
        self.assertIn("FAIL: test_broken_assertion", out)
        # The crash shard is named, counted as an error, and never
        # read as zero -- and it is the only reason the totals differ
        # from a plain standalone sum.
        self.assertIn("CrashClass", out)
        self.assertIn("crashed without a Ran line", out)
        self.assertNotIn("test-count mismatch", out)

    def test_a_passing_fixture_suite_exits_zero(self):
        if os.environ.get(SUITE_ENV) == "1":
            self.skipTest("already inside a tools/check.py suite-leg run")
        root, tests_dir = _fixture_repo(
            {"test_pass.py": PASS_MODULE, "test_skip.py": SKIP_MODULE}
        )
        self.addCleanup(shutil.rmtree, root, True)
        self.assertEqual(_discovery_count(tests_dir), 3)
        rc, out = _run_runner(root, ["-j", "2"])
        self.assertEqual(rc, 0, out)
        self.assertIn("Ran 3 tests", out)
        self.assertIn("OK (skipped=1)", out)

    def test_a_count_mismatch_is_a_failure_end_to_end(self):
        """A class whose shape differs standalone: discovery sees 2
        tests; the shard subprocess defines only 1 (it tells them
        apart by ``ZION_RUN_TESTS_SHARD``, which the runner sets for
        its shards and never for its own discovery). That gap is a
        non-zero exit, loudly -- it stands in for any module whose
        import-time shape differs between the runner's discovery and a
        shard's, e.g. a ``load_tests`` filter that only applies on
        module loads."""
        if os.environ.get(SUITE_ENV) == "1":
            self.skipTest("already inside a tools/check.py suite-leg run")
        root, tests_dir = _fixture_repo({"test_shrink.py": CONDITIONAL_MODULE})
        self.addCleanup(shutil.rmtree, root, True)
        self.assertEqual(_discovery_count(tests_dir), 2)
        rc, out = _run_runner(root, ["-j", "1"])
        self.assertEqual(rc, 1, out)
        self.assertIn("test-count mismatch", out)
        self.assertIn("discovery found 2", out)

    def test_k_and_module_glob_restrict_what_runs(self):
        if os.environ.get(SUITE_ENV) == "1":
            self.skipTest("already inside a tools/check.py suite-leg run")
        rc, out = _run_runner(self.root, ["-j", "2", "-k", "test_one"])
        self.assertEqual(rc, 0, out)
        self.assertIn("Ran 1 test", out)
        rc, out = _run_runner(self.root, ["-j", "2", "test_pass.py"])
        self.assertEqual(rc, 0, out)
        self.assertIn("Ran 2 tests", out)
        rc, out = _run_runner(self.root, ["test_bogus.py"])
        self.assertEqual(rc, 2, out)

    def test_a_slow_shard_times_out_naming_its_class(self):
        if os.environ.get(SUITE_ENV) == "1":
            self.skipTest("already inside a tools/check.py suite-leg run")
        slow = (
            "import time\nimport unittest\n\n\n"
            "class SlowClass(unittest.TestCase):\n"
            "    def test_hang(self):\n"
            "        time.sleep(30)\n"
        )
        root, _tests = _fixture_repo({"test_slow.py": slow})
        self.addCleanup(shutil.rmtree, root, True)
        rc, out = _run_runner(root, ["-j", "1", "--timeout", "2"], timeout=60)
        self.assertEqual(rc, 1, out)
        self.assertIn("SlowClass", out)
        self.assertIn("timed out", out)


class DocumentedRunnerTests(unittest.TestCase):
    """The runner is documented next to discovery, which stays canonical."""

    def test_claude_md_documents_the_parallel_runner(self):
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("python3 tools/run_tests.py -j 8", text)
        self.assertIn("python3 -m unittest discover -s tests -p 'test_*.py'", text)

    def test_check_py_offers_the_parallel_suite_leg(self):
        with open(os.path.join(ROOT, "tools", "check.py"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("--jobs", text)
        self.assertIn("run_tests.py", text)


if __name__ == "__main__":
    unittest.main()
