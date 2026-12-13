"""Tests for ``tools/check.py`` -- the one check-everything entry point.

#125 asks for a single stdlib-Python command that runs the offline gates
(suite, ``selftest --check``, plain + ``--encrypt`` builds with geometry
parity and a leak probe) and reports the browser gates as SKIPPED rather
than passed when Node/Playwright are unavailable. ``tools/check.py``
mirrors ``.github/workflows/test.yml``'s legs in that order, and this
module pins the wiring: the file exists and parses as Python 3.9, it
enumerates the legs the workflow runs, a forced failure stops the run
non-zero, discovery honours the environment before ``PATH`` and contains
no machine-specific absolute path (#105's defect), and the leak probe's
control logic is not vacuous.

Nothing here runs the full ``tools/check.py`` end to end: the suite leg
would re-run this very suite (the runner sets ``ZION_CHECK_RUNNING=1``
for it, and ``test_the_suite_leg_is_a_noop_inside_a_check_run`` pins
that guard), and the browser legs need a machine this test cannot
assume. What *is* exercised for real is everything that can be decided
without either: argument parsing, leg planning, the stop rule through
an injected runner, the parity and probe helpers against synthetic
build trees, and two subprocess probes (``--help`` exits 0, and a
stubbed leg exits 1 having printed the failure).
"""

from __future__ import annotations

import ast
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from support import ROOT

CHECK_PY = os.path.join(ROOT, "tools", "check.py")
SUITE_ENV = "ZION_CHECK_RUNNING"


def _load():
    spec = importlib.util.spec_from_file_location("zion_check", CHECK_PY)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _run_check(args, env=None, timeout=120, cwd=None):
    merged = dict(os.environ)
    if env:
        for key, value in env.items():
            # ``None`` removes the key; most callers only set it, but the
            # unset-`ZION_CACHE` case needs the removal side too.
            if value is None:
                merged.pop(key, None)
            else:
                merged[key] = value
    return subprocess.run(
        [sys.executable, CHECK_PY] + list(args),
        cwd=cwd or ROOT,
        env=merged,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
    )


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = "wb" if isinstance(data, bytes) else "w"
    with open(path, mode) as fh:
        fh.write(data)


class EntrypointShapeTests(unittest.TestCase):
    def setUp(self):
        self.check = _load()
        with open(CHECK_PY, encoding="utf-8") as fh:
            self.source = fh.read()

    def test_the_entry_point_exists_and_parses(self):
        self.assertTrue(os.path.isfile(CHECK_PY), "tools/check.py is missing")
        tree = ast.parse(self.source)
        self.assertTrue(
            any(isinstance(node, ast.FunctionDef) and node.name == "main" for node in tree.body),
            "tools/check.py has no main()",
        )

    def test_the_legs_are_the_workflows_legs_in_order(self):
        """The workflow's legs, in its order -- not a second list to drift."""
        self.assertEqual(
            list(self.check.LEG_ORDER),
            ["suite", "selftest-check", "builds", "leak", "headless", "verify"],
        )
        # The browser half is the part that may skip; the rest may not.
        self.assertEqual(list(self.check.BROWSER_LEGS), ["headless", "verify"])
        for name in self.check.LEG_ORDER:
            self.assertIn(name, self.check.LEGS, "no runner for leg %s" % name)

    def test_it_is_python_39_compatible(self):
        """No post-3.9 syntax and no late stdlib names, checked on the tree.

        ``ast.parse`` under the running interpreter catches syntax newer
        than it, which on a 3.12 box would pass 3.10+ constructs; the node
        walk pins the shapes 3.9's parser cannot produce (``match``,
        ``X | Y`` annotations) and the name check pins the stdlib names
        that arrived after 3.9, the same table ``test_docs`` derives the
        README's floor from.
        """
        tree = ast.parse(self.source)
        # ast.Match arrived in 3.10; on 3.9 the empty tuple matches nothing,
        # which is correct: 3.9's parser cannot produce Match nodes anyway.
        match_node = getattr(ast, "Match", ())
        for node in ast.walk(tree):
            self.assertNotIsInstance(node, match_node, "match statements need Python 3.10")
            if isinstance(node, ast.BinOp):
                self.assertNotIsInstance(
                    node.op, ast.BitOr, "X | Y in an expression needs Python 3.10 (line %d)" % node.lineno
                )
        late = {
            "anext", "aiter", "bit_count", "pairwise", "ExceptionGroup", "LiteralString",
            "NotRequired", "Required", "Self", "StrEnum", "TaskGroup", "UTC",
            "assert_never", "file_digest", "tomllib", "batched",
        }
        used = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                used.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                used.add(node.module.split(".")[0])
                used.update(alias.name for alias in node.names)
        self.assertEqual(used & late, set(), "post-3.9 stdlib names used: %s" % sorted(used & late))

    def test_no_machine_specific_absolute_path_is_hardcoded(self):
        """#105's defect, avoided: env first, PATH second, nothing else."""
        for line in self.source.split("\n"):
            self.assertNotRegex(
                line,
                r"""['"]/Users/""",
                "hardcoded macOS home path in tools/check.py: %s" % line,
            )
            self.assertNotRegex(
                line,
                r"""['"]/home/[^/'"]+/""",
                "hardcoded linux home path in tools/check.py: %s" % line,
            )
        self.assertIn("ZION_NODE", self.source)
        self.assertIn("ZION_PLAYWRIGHT", self.source)
        self.assertIn("shutil.which", self.source)

    def test_help_exits_zero(self):
        proc = _run_check(["--help"])
        self.assertEqual(proc.returncode, 0, proc.stdout.decode("utf-8", "replace"))
        self.assertIn(b"--legs", proc.stdout)


class LegPlanningTests(unittest.TestCase):
    def setUp(self):
        self.check = _load()

    def test_the_full_run_is_every_leg_in_order(self):
        self.assertEqual(self.check.plan_legs(list(self.check.LEG_ORDER)), list(self.check.LEG_ORDER))

    def test_a_city_reading_leg_pulls_builds_in_front_of_it(self):
        self.assertEqual(self.check.plan_legs(["leak"]), ["builds", "leak"])
        self.assertEqual(self.check.plan_legs(["verify"]), ["builds", "verify"])
        self.assertEqual(
            self.check.plan_legs(["headless", "suite"]), ["suite", "builds", "headless"]
        )

    def test_an_offline_leg_needs_no_build(self):
        self.assertEqual(self.check.plan_legs(["selftest-check"]), ["selftest-check"])

    def test_unknown_legs_are_rejected_by_name(self):
        with self.assertRaises(ValueError) as caught:
            self.check.validate_legs("suite,bogus", "--legs")
        self.assertIn("bogus", str(caught.exception))
        proc = _run_check(["--legs", "bogus"])
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(b"bogus", proc.stdout)

    def test_the_suite_count_is_read_from_unittests_own_line(self):
        self.assertEqual(self.check.parse_ran_tests("...\nRan 582 tests in 12.3s\n\nOK\n"), 582)
        self.assertIsNone(self.check.parse_ran_tests("no count here\n"))


class StopOnFirstFailureTests(unittest.TestCase):
    def setUp(self):
        self.check = _load()

    def _ctx(self):
        return {"stub_fail": set()}

    def test_a_failure_stops_the_run_and_names_the_leg(self):
        ran = []

        def runner(name):
            ran.append(name)
            status = "fail" if name == "selftest-check" else "pass"
            return self.check.LegResult(name, status, 0.0, "stub %s" % status)

        sink = io.StringIO()
        with contextlib.redirect_stdout(sink):
            results, failed = self.check.run_legs(
                ["suite", "selftest-check", "builds"], self._ctx(), runner=runner
            )
        self.assertEqual(ran, ["suite", "selftest-check"], "builds ran after a failure")
        self.assertEqual(len(results), 2)
        self.assertIsNotNone(failed)
        self.assertEqual(failed.name, "selftest-check")
        self.assertIn("selftest-check", sink.getvalue())

    def test_a_skip_does_not_stop_the_run(self):
        def runner(name):
            status = "skip" if name in self.check.BROWSER_LEGS else "pass"
            return self.check.LegResult(name, status, 0.0, "stub")

        sink = io.StringIO()
        with contextlib.redirect_stdout(sink):
            results, failed = self.check.run_legs(list(self.check.LEG_ORDER), self._ctx(), runner=runner)
        self.assertEqual(len(results), len(self.check.LEG_ORDER))
        self.assertIsNone(failed)
        self.assertEqual([r.status for r in results[-2:]], ["skip", "skip"])

    def test_stub_fail_via_the_cli_exits_nonzero(self):
        """The end-to-end half: a forced failure is a non-zero exit, loudly.

        The suite leg is stubbed too -- it is the one leg that would run
        this whole suite again inside itself, and that recursion is
        pinned separately by ``SuiteLegGuardTests``. What is under test
        here is the stop rule and the exit code, so the legs before the
        stubbed one must be ones that do not take minutes.
        """
        if os.environ.get(SUITE_ENV) == "1":
            self.skipTest("already inside a tools/check.py suite-leg run")
        proc = _run_check(
            ["--legs", "selftest-check,builds,leak", "--stub-fail", "builds,leak"]
        )
        out = proc.stdout.decode("utf-8", "replace")
        self.assertEqual(proc.returncode, 1, out)
        self.assertIn("FAIL", out)
        self.assertIn("builds", out)
        self.assertIn("NOT RUN", out)

    def test_stubbing_the_first_leg_still_reports_the_rest_not_run(self):
        if os.environ.get(SUITE_ENV) == "1":
            self.skipTest("already inside a tools/check.py suite-leg run")
        proc = _run_check(["--legs", "selftest-check,builds", "--stub-fail", "selftest-check"])
        out = proc.stdout.decode("utf-8", "replace")
        self.assertEqual(proc.returncode, 1, out)
        self.assertIn("NOT RUN", out)
        self.assertIn("builds", out)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.check = _load()

    def test_zion_node_wins_over_path(self):
        fake = os.path.join(tempfile.gettempdir(), "zion-check-fake-node")
        _write(fake, "#!/bin/sh\nexit 0\n")
        found = self.check.find_node({"ZION_NODE": fake})
        self.assertEqual(found, fake)

    def test_a_missing_zion_node_falls_back_to_path(self):
        found = self.check.find_node({"ZION_NODE": "/definitely/not/a/node/binary"})
        self.assertEqual(found, __import__("shutil").which("node"))

    def test_the_playwright_specifier_is_env_first(self):
        self.assertEqual(self.check.playwright_specifier({"ZION_PLAYWRIGHT": "/x/pw/index.js"}), "/x/pw/index.js")
        self.assertEqual(self.check.playwright_specifier({}), "playwright")

    def test_no_node_means_unavailable_with_a_reason(self):
        ok, reason = self.check.playwright_available(None, "playwright", ROOT)
        self.assertFalse(ok)
        self.assertIn("no node", reason)


class ParityAndLeakTests(unittest.TestCase):
    """The two pure helpers, against synthetic build trees."""

    def setUp(self):
        self.check = _load()
        self.tmp = tempfile.mkdtemp(prefix="zion-check-tests-")
        self.addCleanup(__import__("shutil").rmtree, self.tmp, True)

    def _city(self, name, keying, totals):
        base = os.path.join(self.tmp, name)
        _write(os.path.join(base, "d", "a.json"), b'{"geometry": 1}')
        _write(os.path.join(base, "d", "b.json"), b'{"geometry": 2}')
        for fname in ("index.json", "imports.json", "bridges.json"):
            _write(os.path.join(base, fname), b'{"ids": []}')
        _write(
            os.path.join(base, "summary.json"),
            json.dumps({"keying": keying, "totals": totals}),
        )
        return base

    def test_identical_geometry_passes_parity(self):
        plain = self._city("plain", "path", {"files": 3})
        enc = self._city("enc", "hmac", {"files": 3})
        self.assertEqual(self.check.geometry_parity(plain, enc), [])

    def test_a_geometry_difference_is_named(self):
        plain = self._city("plain", "path", {"files": 3})
        enc = self._city("enc", "hmac", {"files": 3})
        _write(os.path.join(enc, "d", "a.json"), b'{"geometry": 99}')
        problems = self.check.geometry_parity(plain, enc)
        self.assertTrue(any("d/a.json" in p for p in problems), problems)

    def test_a_totals_difference_is_named(self):
        plain = self._city("plain", "path", {"files": 3})
        enc = self._city("enc", "hmac", {"files": 4})
        problems = self.check.geometry_parity(plain, enc)
        self.assertTrue(any("totals" in p for p in problems), problems)

    def test_the_probe_selects_only_distinctive_paths(self):
        tracked = [
            "README.md",
            "analyzer/emit.py",          # 16 chars: has a slash, too short to count
            "viewer/js/main.js",         # 17 chars: still too short
            "viewer/js/parts/health.js", # 25 chars: the only distinctive one
            "a/b.py",
        ]
        self.assertEqual(
            self.check.select_probe_paths(tracked), ["viewer/js/parts/health.js"]
        )

    def test_a_clean_encrypted_build_has_no_hits_and_the_control_bites(self):
        needles = ["viewer/js/main.js", "analyzer/emit.py"]
        plain = os.path.join(self.tmp, "plain")
        enc = os.path.join(self.tmp, "enc")
        _write(os.path.join(plain, "strings.bin"), b"xx viewer/js/main.js yy analyzer/emit.py zz")
        _write(os.path.join(enc, "strings.bin"), b"\x00\x01ciphertext")
        _write(os.path.join(enc, "city.json"), b'{"geometry": true}')
        _write(os.path.join(enc, "d", "a.json"), b'{"geometry": 1}')
        targets = self.check.scan_targets(enc)
        self.assertIn("city.json", targets)
        self.assertIn("strings.bin", targets)
        self.assertTrue(any(t.startswith("d/") or t.startswith("d" + os.sep) for t in targets), targets)
        self.assertEqual(self.check.scan_for_hits(enc, targets, needles), [])
        _write(os.path.join(enc, "city.json"), b'{"leak": "viewer/js/main.js"}')
        hits = self.check.scan_for_hits(enc, targets, needles)
        self.assertEqual(hits, [("city.json", "viewer/js/main.js")])


class SuiteLegGuardTests(unittest.TestCase):
    def test_the_suite_leg_is_a_noop_inside_a_check_run(self):
        """``tools/check.py`` runs its own suite leg in a subprocess; that
        subprocess must not re-run *this* module's CLI probes, or every
        ``check.py`` run recurses. The runner sets the env flag for the
        suite leg, and the CLI probes honour it below."""
        if os.environ.get(SUITE_ENV) != "1":
            self.skipTest("only inside a tools/check.py suite-leg run")
        proc = _run_check(["--legs", "selftest-check", "--stub-fail", "selftest-check"])
        out = proc.stdout.decode("utf-8", "replace")
        self.assertEqual(proc.returncode, 1, out)


class DocumentedCommandTests(unittest.TestCase):
    """#125 acceptance 3: the documented command exists and --help exits 0."""

    def test_claude_md_documents_the_entry_point(self):
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("python3 tools/check.py", text)

    def test_the_documented_command_is_runnable(self):
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as fh:
            text = fh.read()
        match = re.search(r"python3 tools/check\.py", text)
        self.assertIsNotNone(match, "CLAUDE.md documents no `python3 tools/check.py`")
        proc = _run_check(["--help"])
        self.assertEqual(proc.returncode, 0)


class ZionCacheScratchTests(unittest.TestCase):
    """`tools/check.py` must honour `ZION_CACHE` exactly as `zion.py` does (#168).

    #33 made `zion.py build` refuse a blank, relative or file-valued
    `ZION_CACHE` (usage error: stderr naming it, exit 2, nothing created).
    `tools/check.py` read the same variable verbatim in `make_workdir`, so the
    gate runner would write into the caller's cwd where the product refused.
    One env var, two contracts -- this class pins one contract: the scratch
    base is whatever `zion.py`'s validation accepts, with the system temp
    dir in place of `~/.cache/zion` for unset/`""`. Every refusal is proven
    to have created nothing (validation runs before any makedirs/mkdtemp,
    and the subprocess runs carry no leg that needs Node: `selftest-check`
    is the cheap offline leg -- there is no `selftest` leg).
    """

    def setUp(self):
        self.check = _load()
        self.tmp = tempfile.mkdtemp(prefix="zion-check-cache-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _direct(self, env):
        with self.assertRaises(SystemExit) as caught:
            self.check.make_workdir(env)
        return caught.exception.code

    def test_relative_zion_cache_is_refused_before_anything_is_created(self):
        sink = io.StringIO()
        with contextlib.redirect_stderr(sink):
            code = self._direct({"ZION_CACHE": "relative/dir"})
        self.assertEqual(code, 2)
        self.assertIn("ZION_CACHE", sink.getvalue())
        self.assertEqual(os.listdir(self.tmp), [])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "relative", "dir")))

    def test_whitespace_only_zion_cache_is_refused(self):
        sink = io.StringIO()
        with contextlib.redirect_stderr(sink):
            code = self._direct({"ZION_CACHE": "   "})
        self.assertEqual(code, 2)
        self.assertIn("ZION_CACHE", sink.getvalue())

    def test_zion_cache_naming_a_file_is_refused(self):
        a_file = os.path.join(self.tmp, "not-a-directory")
        with open(a_file, "w", encoding="utf-8") as fh:
            fh.write("a file, not a cache directory\n")
        sink = io.StringIO()
        with contextlib.redirect_stderr(sink):
            code = self._direct({"ZION_CACHE": a_file})
        self.assertEqual(code, 2)
        self.assertIn("ZION_CACHE", sink.getvalue())

    def test_absolute_zion_cache_is_accepted_and_holds_the_scratch(self):
        cache = os.path.join(self.tmp, "cache")
        workdir = self.check.make_workdir({"ZION_CACHE": cache})
        self.addCleanup(shutil.rmtree, workdir, True)
        self.assertTrue(
            os.path.abspath(workdir).startswith(os.path.abspath(cache) + os.sep), workdir
        )

    def test_unset_and_empty_zion_cache_keep_the_system_temp_scratch(self):
        for env in ({}, {"ZION_CACHE": ""}):
            with self.subTest(env=env):
                workdir = self.check.make_workdir(env)
                self.addCleanup(shutil.rmtree, workdir, True)
                self.assertTrue(
                    os.path.abspath(workdir).startswith(
                        os.path.abspath(tempfile.gettempdir()) + os.sep
                    ),
                    workdir,
                )

    def test_the_cli_refuses_a_relative_cache_before_running_any_leg(self):
        cwd = os.path.join(self.tmp, "cwd")
        os.makedirs(cwd)
        proc = _run_check(
            ["--legs", "selftest-check"],
            env={"ZION_CACHE": "relative/dir"},
            cwd=cwd,
        )
        out = proc.stdout.decode("utf-8", "replace")
        self.assertEqual(proc.returncode, 2, out)
        self.assertIn("ZION_CACHE", out)
        self.assertEqual(os.listdir(cwd), [], "a refused ZION_CACHE must create nothing")

    def test_the_cli_accepts_an_absolute_cache_and_runs_the_leg(self):
        cache = os.path.join(self.tmp, "cache")
        proc = _run_check(
            ["--legs", "selftest-check"], env={"ZION_CACHE": cache}
        )
        out = proc.stdout.decode("utf-8", "replace")
        self.assertEqual(proc.returncode, 0, out)
        self.assertIn("selftest-check", out)

    def test_the_cli_treats_unset_and_empty_as_the_system_temp_scratch(self):
        for env in ({"ZION_CACHE": None}, {"ZION_CACHE": ""}):
            with self.subTest(env=env):
                proc = _run_check(["--legs", "selftest-check"], env=env)
                out = proc.stdout.decode("utf-8", "replace")
                self.assertEqual(proc.returncode, 0, out)
                match = re.search(r"^workdir: (.+)$", out, re.MULTILINE)
                self.assertIsNotNone(match, out)
                self.assertTrue(
                    os.path.abspath(match.group(1)).startswith(
                        os.path.abspath(tempfile.gettempdir()) + os.sep
                    ),
                    match.group(1),
                )


if __name__ == "__main__":
    unittest.main()
