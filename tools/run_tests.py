#!/usr/bin/env python3
"""Run the unittest suite in parallel: one subprocess per TestCase class.

The single-process form (``python3 -m unittest discover -s tests
-p 'test_*.py'``) is canonical and stays the reference. This runner
discovers exactly the same tests, then shards them by TestCase class and
runs each shard as ``python -m unittest <class-id>`` in a subprocess,
``jobs`` at a time (``-j``, default ``min(8, os.cpu_count())`` -- the loop
shares the host, so eight workers, not the core count).

The reporting contract is the point of the tool, and it is stricter than
the measurement prototype that motivated it:

- The ``Ran N`` lines summed across shards must equal the discovery
  count. A mismatch is a failure (exit non-zero, message says so): a
  shard that silently ran fewer -- or more -- tests than discovery found
  has not produced the suite's verdict.
- The full unittest output (stdout and stderr) of every failing or
  erroring shard is printed, so a failure reads exactly as it would
  under discovery.
- A shard that crashes without a ``Ran`` line (``os._exit``, a segfault,
  an import error) counts as an error shard, never as zero tests.
- A shard that runs past ``--timeout`` seconds is an error naming its
  class; the subprocess is killed.
- The exit code is non-zero exactly when sequential discovery's would
  be: any failure, error, crash, timeout or count mismatch.

``-k PATTERN`` filters by substring (or ``fnmatch`` glob, when the
pattern contains ``*``, ``?`` or ``[``) on the full test ID, before
sharding. ``MODULE_GLOB`` positionals restrict discovery to the matching
``test_*.py`` files in ``tests/`` (matched against the file name).

This tool must be run from the repository root: discovery is relative to
it (``tests/`` under the working directory), and shards run with that
directory as their working directory and with the repository root and
``tests/`` on ``PYTHONPATH``, which is what makes
``python -m unittest <class-id>`` import the same modules discovery does.

Stdlib only, Python 3.9 compatible.
"""

import argparse
import fnmatch
import os
import re
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

DEFAULT_TIMEOUT = 300

_RAN_RE = re.compile(r"^Ran (\d+) tests?\b", re.MULTILINE)
_COUNT_RE = {
    "failures": re.compile(r"failures=(\d+)"),
    "errors": re.compile(r"errors=(\d+)"),
    "skipped": re.compile(r"skipped=(\d+)"),
    "expected failures": re.compile(r"expected failures=(\d+)"),
    "unexpected successes": re.compile(r"unexpected successes=(\d+)"),
}


def default_jobs():
    """Worker count when ``-j`` is not given: eight, or the core count."""
    return min(8, os.cpu_count() or 1)


def flatten_suite(suite):
    """Every test in *suite*, in discovery order (suites nest arbitrarily)."""
    tests = []
    stack = [suite]
    while stack:
        current = stack.pop()
        if isinstance(current, unittest.TestSuite):
            stack.extend(reversed(list(current)))
        else:
            tests.append(current)
    return tests


def _failed_module(test_id):
    """The module an import failure belongs to, or ``None``.

    A module that fails to import is collected by discovery as a single
    ``unittest.loader._FailedTest.<module>`` placeholder counting as one
    error. Its ID's class half is meaningless, so it gets its own shard
    shape: run the module, which re-raises the same import error.
    """
    prefix = "unittest.loader._FailedTest."
    if test_id.startswith(prefix):
        return test_id[len(prefix):]
    return None


def group_shards(tests, full_ids=False):
    """Group discovered tests into shards, one shard per TestCase class.

    Returns ``[(shard_name, run_names, expected_count)]`` in discovery
    order. ``run_names`` is what ``python -m unittest`` is given.

    Two shapes, and the choice between them is load-bearing:

    - A shard whose class is fully selected runs by class ID
      (``module.ClassName``): fewest names on the command line. The
      module is still imported (so import errors surface exactly as
      discovery saw them), but ``load_tests`` is *not* re-applied --
      it already applied during this runner's own discovery, and
      re-applying it to an already-discovered selection would drop
      tests twice. The count check is what makes that safe: the shard
      totals must equal the discovery count, however the names are
      spelled, so a hook that reshapes the class between the two
      loadings is caught rather than silently green.
    - A shard ``-k`` narrowed runs by test ID (``module.Class.method``):
      running the class instead would execute tests the user excluded,
      and the count check would (correctly) call that a mismatch.
      ``load_tests`` does not re-apply here -- it already applied during
      the runner's own discovery, and re-applying it to an already
      filtered selection would drop tests twice. A hook that adds tests
      discovery never saw is caught by the count check either way: the
      totals must equal the discovery count, however the names are
      spelled.

    A ``_FailedTest`` placeholder's run name is its module, so the
    import error re-raises exactly as discovery saw it.
    """
    shards = {}
    order = []
    for test in tests:
        test_id = test.id()
        module = _failed_module(test_id)
        if module is not None:
            name = module
            run_name = module
            expected_key = ("failed", module)
        else:
            name = test_id.rsplit(".", 1)[0]
            run_name = test_id if full_ids else name
            expected_key = ("class", name)
        if expected_key not in shards:
            shards[expected_key] = [name, [run_name], 0]
            order.append(expected_key)
        elif full_ids and module is None:
            shards[expected_key][1].append(run_name)
        shards[expected_key][2] += 1
    return [(name, tuple(names), count) for name, names, count in (shards[k] for k in order)]


def matches_pattern(test_id, pattern):
    """Does *pattern* select *test_id*? Substring, or glob when it globs."""
    if any(char in pattern for char in "*?["):
        return fnmatch.fnmatchcase(test_id, pattern)
    return pattern in test_id


def parse_shard_output(output):
    """The counts a shard's unittest output reports.

    ``ran`` is ``None`` when there is no ``Ran`` line -- the shard died
    before unittest could summarise itself, which the caller counts as
    an error, never as zero tests.
    """
    parsed = {"ran": None}
    match = _RAN_RE.search(output)
    if match:
        parsed["ran"] = int(match.group(1))
    for key, regex in _COUNT_RE.items():
        found = regex.search(output)
        parsed[key] = int(found.group(1)) if found else 0
    return parsed


def check_counts(expected, ran):
    """``(ok, message)``: shard totals must equal the discovery count."""
    if expected == ran:
        return True, ""
    return False, (
        "test-count mismatch: discovery found %d tests but the shards "
        "ran %d" % (expected, ran)
    )


def run_shard(shard, root, tests_dir, timeout):
    """Run one shard subprocess and summarise it. Never raises."""
    name, run_names, expected = shard
    env = dict(os.environ)
    existing = env.get("PYTHONPATH", "")
    entries = [root, tests_dir] + ([existing] if existing else [])
    env["PYTHONPATH"] = os.pathsep.join(entries)
    # Marks this process as a runner shard. A test that behaves
    # differently standalone than under discovery can key off it; the
    # runner's own discovery never sets it.
    env["ZION_RUN_TESTS_SHARD"] = "1"
    argv = [sys.executable, "-m", "unittest"] + list(run_names)
    started = time.time()
    result = {
        "name": name,
        "run_names": run_names,
        "expected": expected,
        "ran": None,
        "failures": 0,
        "errors": 0,
        "skipped": 0,
        "expected failures": 0,
        "unexpected successes": 0,
        "returncode": None,
        "timed_out": False,
        "crashed": False,
        "output": "",
        "seconds": 0.0,
    }
    try:
        proc = subprocess.run(
            argv,
            cwd=root,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
        )
        result["returncode"] = proc.returncode
        result["output"] = proc.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired as exc:
        # subprocess.run has already killed the child.
        result["timed_out"] = True
        result["output"] = (exc.output or b"").decode("utf-8", "replace")
    except OSError as exc:
        result["output"] = "cannot start shard subprocess: %s" % exc
    result["seconds"] = time.time() - started
    parsed = parse_shard_output(result["output"])
    result.update(parsed)
    result["crashed"] = result["ran"] is None
    if result["crashed"]:
        # Died before summarising itself: an error shard, and the error
        # count is how the summary says so -- never a silent zero.
        result["errors"] += 1
    elif result["timed_out"] and not result["failures"]:
        # Killed mid-run but the partial output somehow summarised
        # itself: a timeout is an error whatever the summary claims.
        result["errors"] += 1
    elif result["returncode"] not in (0, None) and not (
        result["failures"] or result["errors"] or result["unexpected successes"]
    ):
        # unittest exited non-zero but its summary claims nothing failed;
        # believe the exit code over the parse.
        result["errors"] += 1
    return result


def _failed_line(totals):
    """unittest's own ``FAILED (...)`` summary shape, from shard totals."""
    parts = []
    for key, label in (
        ("failures", "failures"),
        ("errors", "errors"),
        ("skipped", "skipped"),
        ("expected failures", "expected failures"),
        ("unexpected successes", "unexpected successes"),
    ):
        if totals[key]:
            parts.append("%s=%d" % (label, totals[key]))
    return "FAILED (%s)" % ", ".join(parts)


def build_parser():
    parser = argparse.ArgumentParser(
        description="Run the unittest suite in parallel, one subprocess "
        "per TestCase class, with the same verdict as "
        "``python3 -m unittest discover -s tests -p 'test_*.py'``. "
        "Must be run from the repository root."
    )
    parser.add_argument(
        "-j",
        "--jobs",
        type=int,
        default=None,
        help="parallel workers (default: min(8, os.cpu_count()))",
    )
    parser.add_argument(
        "-k",
        dest="pattern",
        default=None,
        help="only run tests whose full ID contains PATTERN "
        "(or matches it as a glob, if it contains *, ? or [)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help="per-shard timeout in seconds (default: %(default)s)",
    )
    parser.add_argument(
        "module_globs",
        nargs="*",
        metavar="MODULE_GLOB",
        help="restrict discovery to tests/ files matching these globs "
        "(matched against the file name, e.g. test_layout.py)",
    )
    return parser


def discover_tests(root, module_globs, pattern):
    """The tests discovery collects, after MODULE_GLOB and -k filtering.

    Discovery itself is ``unittest.defaultTestLoader.discover`` over
    ``tests/`` with pattern ``test_*.py`` and ``tests/`` as top level --
    the same call ``unittest discover -s tests -p 'test_*.py'`` makes,
    so import-failure placeholders and ``load_tests`` hooks land exactly
    as they do there. The filters only select from what it found.
    """
    tests_dir = os.path.join(root, "tests")
    loader = unittest.defaultTestLoader
    suite = loader.discover(tests_dir, pattern="test_*.py", top_level_dir=tests_dir)
    tests = flatten_suite(suite)
    if module_globs:
        wanted = [os.path.basename(g.rstrip("/")) for g in module_globs]
        present = [
            name
            for name in sorted(os.listdir(tests_dir))
            if name.startswith("test_") and name.endswith(".py")
        ]
        matched = [
            name for name in present if any(fnmatch.fnmatchcase(name, g) for g in wanted)
        ]
        if not matched:
            return None  # the caller reports the bad glob as a usage error
        allowed = set()
        for name in matched:
            allowed.add(name[: -len(".py")])
        kept = []
        for test in tests:
            test_id = test.id()
            module = _failed_module(test_id) or test_id.split(".", 1)[0]
            if module in allowed:
                kept.append(test)
        tests = kept
    if pattern:
        tests = [test for test in tests if matches_pattern(test.id(), pattern)]
    return tests


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    jobs = args.jobs if args.jobs is not None else default_jobs()
    if jobs < 1:
        parser.error("-j/--jobs must be at least 1")
    if args.timeout <= 0:
        parser.error("--timeout must be positive")

    root = os.getcwd()
    tests_dir = os.path.join(root, "tests")
    if not os.path.isdir(tests_dir):
        print(
            "run_tests: no tests/ directory under %s -- run from the "
            "repository root" % root,
            file=sys.stderr,
        )
        return 2
    tests = discover_tests(root, args.module_globs, args.pattern)
    if tests is None:
        print(
            "run_tests: no test file in tests/ matches MODULE_GLOB(s): %s"
            % ", ".join(args.module_globs),
            file=sys.stderr,
        )
        return 2
    shards = group_shards(tests, full_ids=bool(args.pattern))
    expected = len(tests)
    print(
        "[run_tests] %d tests in %d shards (jobs=%d, timeout=%ss)"
        % (expected, len(shards), jobs, args.timeout)
    )
    if not shards:
        print("\nRan 0 tests in 0.000s\n\nOK")
        return 0

    started = time.time()
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        results = list(
            pool.map(lambda shard: run_shard(shard, root, tests_dir, args.timeout), shards)
        )
    seconds = time.time() - started

    totals = {
        "failures": 0,
        "errors": 0,
        "skipped": 0,
        "expected failures": 0,
        "unexpected successes": 0,
    }
    ran_total = 0
    accounted_total = 0
    bad = []
    for result in results:
        for key in totals:
            totals[key] += result[key]
        ran_total += result["ran"] or 0
        # A crashed or timed-out shard produced no Ran line to sum.
        # Counting its discovered remainder as accounted keeps the
        # count check about what it is for -- catching shards that
        # silently ran the wrong number of tests -- while the crash
        # itself is already an error shard above, so the exit code is
        # non-zero either way. Never read a crashed shard as zero.
        accounted_total += (
            result["ran"] if result["ran"] is not None else result["expected"]
        )
        if (
            result["timed_out"]
            or result["crashed"]
            or result["failures"]
            or result["errors"]
            or result["unexpected successes"]
        ):
            bad.append(result)
        elif result["expected"] != (result["ran"] or 0):
            # Ran cleanly but not the promised number of tests (a
            # ``load_tests`` that drops tests when run standalone does
            # exactly this): surface the shard, don't fold it silently
            # into the totals and let the mismatch line be the only word.
            bad.append(result)
    counts_ok, counts_message = check_counts(expected, accounted_total)

    for result in bad:
        if result["timed_out"]:
            reason = "timed out after %ss" % args.timeout
        elif result["crashed"]:
            reason = "crashed without a Ran line (exit %s)" % result["returncode"]
        elif result["expected"] != (result["ran"] or 0):
            reason = "ran %d of %d discovered tests" % (
                result["ran"] or 0,
                result["expected"],
            )
        else:
            reason = (
                "failures=%d errors=%d"
                % (result["failures"], result["errors"])
            )
        print("\n=== %s shard %s (%s) ===" % ("FAIL/ERROR", result["name"], reason))
        sys.stdout.write(result["output"])
        if result["output"] and not result["output"].endswith("\n"):
            sys.stdout.write("\n")
    if not counts_ok:
        print("\n[run_tests] ERROR: %s" % counts_message)

    noun = "test" if accounted_total == 1 else "tests"
    print("\nRan %d %s in %.3fs" % (accounted_total, noun, seconds))
    print()
    if bad or not counts_ok:
        line = _failed_line(totals)
        if line == "FAILED ()":
            line = "FAILED (no failures or errors parsed; count mismatch or crash)"
        print(line)
        return 1
    if totals["skipped"]:
        print("OK (skipped=%d)" % totals["skipped"])
    else:
        print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
