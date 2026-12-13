"""The command line itself: `stats`, `build`, `serve`, `report`, `bench`.

Every other module in this suite goes through the analyzer directly, so nothing
had ever run `zion.py`.  `serve` and `bench` had no test at all, `stats` had none
either, and `report --baseline FILE` -- the two doors a CI pipeline actually
walks through -- were untested.  These tests shell out to the real script on
real temporary repositories and assert what a reader would see: how many gates
`stats` names, which directory a default `build` writes to, whether a failed
build still opens the gate, and what the passphrase branches do.
"""

from __future__ import annotations

import argparse
import contextlib
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import unittest
import urllib.request
from unittest import mock
from urllib.parse import urlparse

from support import ROOT, TempRepoCase, git_commit, make_repo, read_bytes, read_json

ZION = os.path.join(ROOT, "zion.py")
VIEWER_MAIN = os.path.join(ROOT, "viewer", "js", "main.js")


def run_zion(*args, cwd=None, env=None, timeout=600, **popen):
    return subprocess.run(
        [sys.executable, ZION, *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
        timeout=timeout,
        **popen,
    )


def write_file(repo: str, rel: str, body: str) -> str:
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path) or repo, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    return path


def count_files(root: str) -> int:
    total = 0
    for base, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d != ".git"]
        total += len(names)
    return total


class ServeProcess:
    """`zion.py serve` as a child process whose output lands on disk.

    The parent polls the files instead of a pipe so a build that takes a few
    seconds cannot deadlock on a full pipe buffer, and `stop()` is registered as
    a cleanup on the owning test case, so a failed assertion can never leave a
    server bound to a port for the rest of the suite (or for another agent's
    Playwright run).
    """

    def __init__(self, case: TempRepoCase, args, env=None, cwd=None) -> None:
        self.out_log = os.path.join(case._tmp, "serve-stdout.log")
        self.err_log = os.path.join(case._tmp, "serve-stderr.log")
        self._out = open(self.out_log, "w+", encoding="utf-8")
        self._err = open(self.err_log, "w+", encoding="utf-8")
        self.proc = subprocess.Popen(
            [sys.executable, ZION, "serve", *args],
            cwd=cwd,
            stdout=self._out,
            stderr=self._err,
            env=env,
        )
        case.addCleanup(self.stop)

    def stdout(self) -> str:
        if self._out.closed:  # pragma: no cover - only after stop()
            with open(self.out_log, encoding="utf-8") as fh:
                return fh.read()
        self._out.flush()
        with open(self.out_log, encoding="utf-8") as fh:
            return fh.read()

    def stderr(self) -> str:
        if self._err.closed:  # pragma: no cover - only after stop()
            with open(self.err_log, encoding="utf-8") as fh:
                return fh.read()
        self._err.flush()
        with open(self.err_log, encoding="utf-8") as fh:
            return fh.read()

    def wait_for_url(self, timeout: float = 120.0) -> str:
        end = time.time() + timeout
        while time.time() < end:
            match = re.search(r"^\s+(http://\S+)", self.stdout(), re.M)
            if match:
                return match.group(1)
            if self.proc.poll() is not None:
                break
            time.sleep(0.1)
        out, err, code = self.stdout(), self.stderr(), self.proc.poll()
        self.stop()
        raise AssertionError(
            f"serve never printed a URL (exit {code})\n--- stdout ---\n{out}\n--- stderr ---\n{err}"
        )

    def stop(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=20)
            except subprocess.TimeoutExpired:  # pragma: no cover - only on a wedged child
                self.proc.kill()
                self.proc.wait(timeout=20)
        for handle in (self._out, self._err):
            try:
                handle.close()
            except OSError:  # pragma: no cover - already closed by an error path
                pass


class StatsTests(TempRepoCase):
    def test_json_carries_every_repo_flag_and_the_text_output_names_the_ones_that_are_off(self):
        from analyzer.metrics import RepoFlags

        repo = make_repo(self.scratch("tiny"))
        text = run_zion("stats", repo)
        self.assertEqual(text.returncode, 0, text.stderr)
        payload = json.loads(run_zion("stats", repo, "--json").stdout)
        declared = {k: v for k, v in payload["flags"].items() if k != "notes"}
        expected = set(RepoFlags().to_dict()) - {"notes"}
        # The JSON payload is the gate in full.
        self.assertEqual(set(declared), expected)
        self.assertEqual(len(declared), 24)
        # The text output names all of them, so a gate that is off is never absent.
        self.assertIn(f"{len(declared)} flags measured", text.stdout)
        off = 0
        for name, value in sorted(declared.items()):
            row = re.search(rf"^\s+{re.escape(name)}\s+(on|off)\b", text.stdout, re.M)
            self.assertIsNotNone(row, f"stats never names the {name} flag")
            self.assertEqual(row.group(1), "on" if value else "off", f"{name} disagrees with --json")
            if value:
                continue
            off += 1
            line = text.stdout[row.start() : text.stdout.find("\n", row.start())]
            reason = line[line.index("off") + 3 :].strip()
            self.assertTrue(
                reason,
                f"the {name} flag is off and says nothing about why: {line!r}",
            )
        self.assertGreaterEqual(off, 8, "the fixture must exercise the disabled-gate path")

    def test_every_gate_knows_which_note_explains_it(self):
        import zion
        from analyzer.metrics import RepoFlags

        table = zion.FLAG_NOTES
        self.assertEqual(set(table), set(RepoFlags().to_dict()) - {"notes"})
        for name, hints in table.items():
            self.assertIsInstance(hints, tuple, name)
            for hint in hints:
                self.assertIsInstance(hint, str, name)
                self.assertEqual(hint, hint.lower(), f"{name}: hints are matched against a lowercased note")


class BuildTests(TempRepoCase):
    def test_a_build_without_dash_o_writes_outside_the_repository(self):
        import zion

        repo = make_repo(self.scratch("tiny"))
        elsewhere = self.scratch("elsewhere")
        os.makedirs(elsewhere)
        cache = os.path.join(self._tmp, "cache")
        env = dict(os.environ, ZION_CACHE=cache)
        with mock.patch.dict(os.environ, {"ZION_CACHE": cache}):
            expected = zion.cache_dir_for(repo)
        self.assertTrue(expected.startswith(cache), expected)

        proc = run_zion("build", repo, cwd=elsewhere, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        printed = re.search(r"^\s+output\s+(\S+)", proc.stdout, re.M)
        self.assertIsNotNone(printed, proc.stdout)
        self.assertEqual(printed.group(1), expected)
        self.assertTrue(os.path.exists(os.path.join(expected, "city.json")))
        # Not the working directory either: the old default was $CWD/out.
        self.assertFalse(os.path.exists(os.path.join(elsewhere, "out")))

        # And running from inside the analyzed repo writes nothing into it.
        before = sorted(os.listdir(repo))
        inside = run_zion("build", repo, cwd=repo, env=env)
        self.assertEqual(inside.returncode, 0, inside.stderr)
        self.assertEqual(sorted(os.listdir(repo)), before)
        status = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True)
        self.assertEqual(status.stdout.strip(), "")

    def test_dash_o_still_wins_and_is_the_only_thing_that_writes_into_it(self):
        repo = make_repo(self.scratch("tiny"))
        out = self.scratch("explicit")
        proc = run_zion("build", repo, "-o", out)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        printed = re.search(r"^\s+output\s+(\S+)", proc.stdout, re.M)
        self.assertIsNotNone(printed, proc.stdout)
        self.assertEqual(printed.group(1), out)
        self.assertTrue(os.path.exists(os.path.join(out, "city.json")))

    def test_build_stdout_names_the_truncation_rule(self):
        # #44 (IMP-043): a `--max-buildings` city is partial, and the terminal
        # the operator is looking at must say so -- with the cap, the kept
        # count and the selection rule, read from the same `meta.truncation`
        # the manifest carries, so the two can never disagree. The tiny
        # fixture walks 11 files, so a cap of 5 truncates; `dropped` is the
        # honest null (the walker discards the tail uncounted) and the line
        # must say "tail not counted", never render it as 0.
        repo = make_repo(self.scratch("tiny"))
        capped_out = self.scratch("capped")
        proc = run_zion("build", repo, "-o", capped_out, "--max-buildings", "5")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        meta = read_json(os.path.join(capped_out, "city.json"))["meta"]
        self.assertTrue(meta["truncated"])
        truncation = meta["truncation"]
        self.assertEqual(truncation["cap"], 5)
        self.assertIsNone(truncation["dropped"])

        lines = [line for line in proc.stdout.splitlines() if "truncation" in line.lower()]
        self.assertEqual(len(lines), 1, proc.stdout)
        line = lines[0]
        self.assertIn("--max-buildings", line)
        self.assertIn(f"cap {truncation['cap']}", line)
        self.assertIn(f"kept {truncation['kept']}", line)
        # The selection rule, in the gist the manifest states: first N by
        # repository-relative path, alphabetically -- not largest/hottest.
        self.assertIn("repository-relative path", line)
        self.assertIn("alphabetically first", line)
        self.assertIn("first N", line)
        # `dropped: null` is "tail not counted", never a measured 0.
        self.assertIn("tail not counted", line)
        self.assertNotIn("0 dropped", line)
        self.assertNotIn("0 cut", line)

        # Uncapped, the line is absent: silence is the claim nothing was cut.
        whole_out = self.scratch("whole")
        whole = run_zion("build", repo, "-o", whole_out)
        self.assertEqual(whole.returncode, 0, whole.stderr)
        self.assertNotIn("truncation", whole.stdout.lower())
        self.assertFalse(read_json(os.path.join(whole_out, "city.json"))["meta"]["truncated"])


class ServeTests(TempRepoCase):
    def test_serve_returns_a_url_and_serves_city_json(self):
        repo = make_repo(self.scratch("tiny"))
        out = self.scratch("city")
        # --port 0 lets the OS pick a free port, so this test cannot collide with
        # another agent's Playwright run or with a stale server.
        server = ServeProcess(self, [repo, "-o", out, "--port", "0"])
        url = server.wait_for_url()
        self.assertIn(f"Zion serving {out}", server.stdout())
        with urllib.request.urlopen(url + "city.json", timeout=60) as response:
            self.assertEqual(response.status, 200)
            served = response.read()
        self.assertEqual(served, read_bytes(os.path.join(out, "city.json")))
        self.assertTrue(json.loads(served)["districts"])

        host, port = urlparse(url).netloc.rsplit(":", 1)
        server.stop()
        with self.assertRaises(OSError):
            socket.create_connection((host, int(port)), timeout=2).close()

    def test_a_failed_build_stops_before_the_server_binds(self):
        repo = make_repo(self.scratch("tiny"))
        out = self.scratch("city")
        # --port 0 lets the OS pick a free port, so this test cannot collide with
        # anything holding a literal port.  The build fails before the bind, so
        # serve prints no URL to parse; the absent URL (with the exit code
        # below) is the no-bind proof, as in the --no-rebuild test below.
        server = ServeProcess(self, [repo, "-o", out, "--compare", "no-such-revision", "--port", "0"])
        try:
            server.proc.wait(timeout=120)
        except subprocess.TimeoutExpired:  # pragma: no cover - only on the old code
            server.stop()
            raise AssertionError(
                "serve kept running after the build failed\n"
                f"--- stdout ---\n{server.stdout()}\n--- stderr ---\n{server.stderr()}"
            )
        self.assertEqual(server.proc.returncode, 2)
        self.assertNotIn("Zion serving", server.stdout())
        self.assertNotIn("http://", server.stdout())
        self.assertIn("build failed", server.stderr())
        self.assertIn("no-such-revision", server.stderr())
        self.assertFalse(os.path.exists(os.path.join(out, "city.json")))

    def test_no_rebuild_without_a_city_says_so_instead_of_printing_a_url(self):
        repo = make_repo(self.scratch("tiny"))
        out = self.scratch("empty")
        os.makedirs(out)
        server = ServeProcess(self, [repo, "-o", out, "--no-rebuild", "--port", "0"])
        try:
            server.proc.wait(timeout=60)
        except subprocess.TimeoutExpired:  # pragma: no cover - only on the old code
            server.stop()
            raise AssertionError(
                "serve printed a URL for a directory with no city.json in it\n"
                f"--- stdout ---\n{server.stdout()}"
            )
        self.assertEqual(server.proc.returncode, 2)
        self.assertNotIn("http://", server.stdout())
        self.assertIn("--no-rebuild", server.stderr())

    def test_serve_can_build_an_encrypted_city_and_compares_with_the_same_key(self):
        repo = make_repo(
            self.scratch("tiny"),
            authors=("Ada Lovelace", "Grace Hopper"),
            dates=("2024-01-01T10:00:00+00:00",),
        )
        write_file(repo, "alpha/extra.py", "def extra():\n    return 1\n")
        git_commit(repo, "add a file", author="Ada Lovelace", date="2024-02-01T10:00:00+00:00")
        out = self.scratch("locked")
        env = dict(os.environ, ZION_CACHE=os.path.join(self._tmp, "cache"), ZION_PASSPHRASE="correct horse")

        server = ServeProcess(self, [repo, "-o", out, "--port", "0", "--encrypt", "--compare", "HEAD~1"], env=env)
        url = server.wait_for_url()
        with urllib.request.urlopen(url + "city.json", timeout=60) as response:
            manifest = json.load(response)
        self.assertTrue(manifest["meta"]["encrypted"])
        self.assertTrue(manifest["stringTable"]["encrypted"])
        # The baseline was keyed with the passphrase `build` uses.  An unkeyed
        # baseline against an HMAC-keyed summary reads as every file removed and
        # every file added.
        self.assertEqual(json.loads(read_bytes(os.path.join(out, "summary.json")))["keying"], "hmac")
        self.assertEqual(manifest["delta"]["removedCount"], 0)
        self.assertEqual(len(manifest["delta"]["added"]), 1)

        # Control: the same repository compared against a baseline keyed with a
        # *different* passphrase does read every file as changed, so the
        # assertion above is about the key and not about an empty delta.
        stale = self.scratch("stale-key")
        os.makedirs(stale)
        shutil.copyfile(os.path.join(out, "summary.json"), os.path.join(stale, "summary.json"))
        mismatched = run_zion(
            "build", repo, "-o", stale, "--encrypt",
            env=dict(os.environ, ZION_PASSPHRASE="a different passphrase"), timeout=600,
        )
        self.assertEqual(mismatched.returncode, 0, mismatched.stderr)
        self.assertGreater(read_json(os.path.join(stale, "city.json"))["delta"]["removedCount"], 0)


class ServePortClashTests(TempRepoCase):
    """A port the machine will not give us is a one-line error, not a traceback.

    The ports are never written down: a clash test binds an ephemeral one and
    holds it, a privileged test asks the OS which port it refuses, and an
    out-of-range test asks for a number no socket can carry.  So none of them
    can collide with the literal ports the older serve tests use, or with any
    port another agent is using.
    """

    def _hold_port(self) -> int:
        holder = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(holder.close)
        holder.bind(("127.0.0.1", 0))
        holder.listen(1)
        return holder.getsockname()[1]

    def _refused_privileged_port(self) -> int:
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(probe.close)
        for candidate in range(1, 1024):
            try:
                probe.bind(("127.0.0.1", candidate))
            except PermissionError:
                return candidate  # refused for privilege, which is the case under test
            except OSError:
                continue  # someone else has it; try the next one
            probe.close()
            self.skipTest("this process can bind privileged ports, so there is nothing to refuse")
        self.skipTest("no privileged port refused a bind on this machine")

    def test_a_bound_port_says_one_line_and_exits_two(self):
        port = self._hold_port()
        repo = make_repo(self.scratch("tiny"))
        out = self.scratch("city")
        server = ServeProcess(self, [repo, "-o", out, "--port", str(port)])
        try:
            server.proc.wait(timeout=300)
        except subprocess.TimeoutExpired:  # pragma: no cover - only on the old code
            server.stop()
            raise AssertionError("serve kept running on a port that was already bound")
        out_text, err_text = server.stdout(), server.stderr()
        self.assertEqual(server.proc.returncode, 2, err_text)
        self.assertEqual(
            err_text.strip(),
            f"error: cannot bind 127.0.0.1:{port}: address already in use",
        )
        self.assertNotIn("Traceback", err_text)
        self.assertNotIn("Zion serving", out_text)
        self.assertNotIn("http://", out_text)

    def test_a_privileged_port_says_one_line_and_exits_two(self):
        port = self._refused_privileged_port()
        # No build: the bind is the only thing under test, and `--no-rebuild`
        # on a directory holding a stub city.json gets there in milliseconds.
        out = self.scratch("city")
        os.makedirs(out)
        write_file(out, "city.json", "{}\n")
        server = ServeProcess(self, [out, "-o", out, "--no-rebuild", "--port", str(port)])
        try:
            server.proc.wait(timeout=120)
        except subprocess.TimeoutExpired:  # pragma: no cover - only on the old code
            server.stop()
            raise AssertionError(f"serve kept running on the privileged port {port}")
        out_text, err_text = server.stdout(), server.stderr()
        self.assertEqual(server.proc.returncode, 2, err_text)
        self.assertEqual(
            err_text.strip(),
            f"error: cannot bind 127.0.0.1:{port}: permission denied "
            f"(ports below 1024 need root; --port 0 takes any free port)",
        )
        self.assertNotIn("Traceback", err_text)
        self.assertNotIn("http://", out_text)

    def test_a_port_no_socket_can_carry_is_a_usage_error_and_exits_two(self):
        repo = self.scratch("repo")
        os.makedirs(repo)
        proc = run_zion("serve", repo, "--port", str(2 ** 16))
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("zion serve: error: argument --port", proc.stderr)
        self.assertIn(f"port {2 ** 16} is outside 0-65535", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("http://", proc.stdout)
        # The range the parser accepts is written down where a user looks.
        self.assertIn("0-65535", run_zion("serve", "--help").stdout)

    def test_only_the_two_bind_refusals_are_caught(self):
        import errno

        import zion

        out = self.scratch("city")
        os.makedirs(out)
        write_file(out, "city.json", "{}\n")
        args = argparse.Namespace(output=out, no_rebuild=True, port=4242, open=False)

        def raises(error):
            # A real class, because `cmd_serve` builds its Server subclass from
            # whatever this name resolves to at call time.
            class Server:
                def __init__(self, *a, **kw):
                    raise error

            return Server

        refused = (
            (OSError(errno.EADDRINUSE, "Address already in use"),
             f"error: cannot bind 127.0.0.1:4242: address already in use"),
            (PermissionError(errno.EACCES, "Permission denied"),
             "error: cannot bind 127.0.0.1:4242: permission denied "
             "(ports below 1024 need root; --port 0 takes any free port)"),
        )
        for error, expected in refused:
            with mock.patch("socketserver.ThreadingTCPServer", raises(error)):
                with mock.patch("sys.stderr", new=io.StringIO()) as err:
                    self.assertEqual(zion.cmd_serve(args), 2)
            self.assertEqual(err.getvalue().strip(), expected)

        # A bind that fails for any other reason is still a fault to see, and so
        # is anything that is not an OSError at all.
        for other in (OSError(errno.EINVAL, "Invalid argument"), OverflowError("port must be 0-65535.")):
            with mock.patch("socketserver.ThreadingTCPServer", raises(other)):
                with self.assertRaises(type(other)):
                    zion.cmd_serve(args)


class BenchTests(TempRepoCase):
    def test_bench_generate_writes_a_repository_and_bench_run_is_either_implemented_or_not_advertised(self):
        target = self.scratch("bench-repo")
        proc = run_zion("bench", "generate", "--files", "12", "--dir", target, timeout=900)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("generated 12 files", proc.stdout)
        self.assertTrue(os.path.isdir(os.path.join(target, ".git")))
        self.assertGreaterEqual(count_files(target), 12)

        # Nothing the parser advertises may be a command that only says "not
        # implemented yet" and exits 2.
        help_text = run_zion("bench", "--help").stdout
        self.assertRegex(help_text, r"\{generate\}")
        self.assertNotRegex(help_text, r"\{generate,run\}")
        self.assertNotIn("not implemented yet", run_zion("bench", "run").stderr)
        ran = run_zion("bench", "run")
        self.assertEqual(ran.returncode, 2)
        self.assertIn("invalid choice", ran.stderr)


class BenchDefaultTests(TempRepoCase):
    def test_bare_bench_prints_the_plan_and_writes_nothing(self):
        cwd = self.scratch("bare-bench-cwd")
        os.makedirs(cwd, exist_ok=True)
        proc = run_zion("bench", cwd=cwd, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(os.listdir(cwd), [])
        self.assertIn("50000 files", proc.stdout)
        self.assertIn("40 commits", proc.stdout)
        self.assertIn(os.path.join(cwd, "bench", "tmp", "repo-50000"), proc.stdout)

    def test_bench_generate_with_explicit_files_still_generates(self):
        target = self.scratch("bench-200")
        proc = run_zion("bench", "generate", "--files", "200", "--dir", target, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("generated 200 files", proc.stdout)
        self.assertTrue(os.path.isdir(target))
        self.assertGreaterEqual(count_files(target), 200)

    def test_bench_help_states_files_and_dir_defaults(self):
        help_text = run_zion("bench", "--help").stdout
        self.assertIn("--files", help_text)
        self.assertIn("number of files to generate", help_text)
        self.assertIn("50000", help_text)
        self.assertIn("--dir", help_text)
        self.assertIn("target directory", help_text)
        self.assertIn("repo-<files>", help_text)


class ReportBaselineTests(TempRepoCase):
    def test_a_baseline_file_produces_a_delta_and_a_foreign_file_exits_two(self):
        repo = make_repo(self.scratch("tiny"))
        out = self.scratch("city")
        built = run_zion("build", repo, "-o", out)
        self.assertEqual(built.returncode, 0, built.stderr)
        baseline = self.scratch("baseline.json")
        shutil.copyfile(os.path.join(out, "summary.json"), baseline)

        os.remove(os.path.join(repo, "alpha", "main.py"))
        write_file(repo, "alpha/extra.py", "def extra():\n    return 1\n")
        git_commit(repo, "one file gone, one file new")

        report = run_zion("report", repo, "--baseline", baseline)
        self.assertEqual(report.returncode, 0, report.stderr)
        self.assertIn("## Since", report.stdout)
        self.assertIn("1 file(s) added, 1 removed", report.stdout)
        payload = json.loads(run_zion("report", repo, "--baseline", baseline, "--format", "json").stdout)
        self.assertEqual(payload["delta"]["added"], 1)
        self.assertEqual(payload["delta"]["removed"], 1)
        self.assertEqual(payload["delta"]["baseline"]["keying"], "path")

        foreign = self.scratch("foreign.json")
        with open(foreign, "w", encoding="utf-8") as fh:
            json.dump({"format": "something-else", "files": {}}, fh)
        bad = run_zion("report", repo, "--baseline", foreign)
        self.assertEqual(bad.returncode, 2)
        self.assertIn("not a Zion summary", bad.stderr)
        self.assertNotIn("# Architect's report", bad.stdout)


class FailOnUnknownConditionTests(TempRepoCase):
    """A `--fail-on` the gate does not recognise is refused, not skipped.

    It used to print `not evaluated: nonsense: unknown condition` next to
    `every condition passed` and exit 0, so a typo in a pipeline turned a gate
    off and said so only in a line nobody reads.  A condition that names nothing
    is not a condition that passed, and the one code for "cannot do what you
    asked" here is 2 (IMP-003), never the 1 that means the gate fired.
    """

    def setUp(self) -> None:
        super().setUp()
        self.repo = make_repo(self.scratch("tiny"))

    def gate(self, *conditions, **kwargs):
        return run_zion("report", self.repo, "--fail-on", ",".join(conditions), **kwargs)

    def test_an_unknown_condition_is_refused_by_name_and_lists_what_is_accepted(self):
        out = self.scratch("refused.md")
        proc = self.gate("nonsense", "-o", out)

        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("error: unknown --fail-on condition: nonsense", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        # The refusal comes before the report, so nothing was rendered and the
        # file a reader would have published does not exist: a gate that cannot
        # be evaluated must not leave a report that looks evaluated.
        self.assertNotIn("# Architect's report", proc.stdout)
        self.assertNotIn("## Gate", proc.stdout)
        self.assertFalse(os.path.exists(out))

        # The list has to be the real one.  `zone-of-pain` is documented today;
        # `bugprone` and `undeclared-dep` are not, and an error that named only
        # the documented 13 would send a reader looking for a gate that works.
        from analyzer.report import accepted_conditions

        listed = proc.stderr.split("accepted --fail-on conditions:", 1)[1]
        for name in ("zone-of-pain", "budgets", "cycles", "bugprone", "undeclared-dep",
                     "new-cycle", "cycles-up", "pain"):
            with self.subTest(condition=name):
                self.assertIn(name, listed)
        # ... and it must not name the one that was refused as if it worked.
        self.assertNotIn("nonsense", listed)
        # Every name, once, and no name lost to a wrapped line: an error whose
        # list is the accepted set is worth parsing, so it has to survive being
        # parsed.
        printed = {n.strip() for n in listed.replace("\n", " ").split(",") if n.strip()}
        self.assertEqual(printed, accepted_conditions())

    def test_every_refused_condition_is_named_not_just_the_first(self):
        proc = self.gate("cycles", "nonsense", "worse")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("error: unknown --fail-on condition: nonsense", proc.stderr)
        self.assertIn("error: unknown --fail-on condition: worse", proc.stderr)
        # The recognised condition in the same list is not accused.
        self.assertNotIn("condition: cycles", proc.stderr)

    def test_a_condition_that_differs_only_in_case_is_the_same_condition(self):
        from analyzer.report import unknown_conditions

        names = ["CYCLES", "Zone-Of-Pain", "New-Cycle", "HotSpots-Up", "BUDGETS", " Defects "]
        self.assertEqual(unknown_conditions(names), [])
        # One CLI process per name, as before, but the processes are independent
        # read-only reports of the same fixture, so they run concurrently and
        # are asserted in the original order.
        with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 1)) as pool:
            procs = dict(zip(names, pool.map(self.gate, names)))
        for name in names:
            with self.subTest(condition=name):
                proc = procs[name]
                self.assertIn(proc.returncode, (0, 1), proc.stdout + proc.stderr)

    def test_an_empty_condition_list_is_refused_but_an_empty_token_is_not(self):
        for value in ("", "   ", ","):
            with self.subTest(value=value):
                proc = self.gate(value)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                self.assertIn("error: --fail-on:", proc.stderr)
                self.assertIn("no condition given", proc.stderr)
                self.assertIn("accepted --fail-on conditions:", proc.stderr)
                self.assertNotIn("## Gate", proc.stdout)

        # A trailing comma is how a shell builds a list from a variable, and it
        # names a condition as surely as `cycles,` does.
        trailing = self.gate("cycles,")
        self.assertIn(trailing.returncode, (0, 1), trailing.stdout + trailing.stderr)
        payload = json.loads(run_zion(
            "report", self.repo, "--format", "json", "--fail-on", "cycles,"
        ).stdout)
        self.assertEqual(payload["gate"]["conditions"], ["cycles"])

    def test_a_known_condition_still_gates_and_still_exits_one(self):
        clean = self.gate("cycles")
        self.assertIn(clean.returncode, (0, 1), clean.stdout + clean.stderr)
        self.assertIn("## Gate", clean.stdout)

        # A gate that fires must still be 1, not 2: 2 would say the condition
        # was unusable when it worked exactly as asked.
        write_file(self.repo, "alpha/main.py", "def main():\n    return 0\n\n# TODO: finish this\n")
        git_commit(self.repo, "a debt marker")
        fired = self.gate("debt")
        self.assertEqual(fired.returncode, 1, fired.stdout + fired.stderr)
        self.assertIn("gate failed: debt", fired.stderr)

    def test_every_accepted_condition_is_still_accepted(self):
        """The supported set must not narrow, and the two halves of this fix
        must not disagree about what it is.

        `accepted_conditions()` is what the CLI rejects against; `evaluate_gates`
        is what actually runs a condition.  If either drifts from the other, or
        from the tables they are both derived from, a name that works today
        starts exiting 2 -- a worse regression than the silent pass it replaced.
        """
        from analyzer.report import (
            SIGNAL_ALIASES,
            TOTAL_KEYS,
            accepted_conditions,
            evaluate_gates,
        )

        accepted = accepted_conditions()
        derived = set(TOTAL_KEYS)
        derived.update(f"{name}-up" for name in TOTAL_KEYS)
        derived.update(f"new-{signal}" for signal in SIGNAL_ALIASES)
        derived.update(("budgets", "budget"))
        self.assertLessEqual(derived, accepted, "a table's own name is no longer accepted")

        # Nothing `evaluate_gates` would merely skip may be advertised as a
        # condition: the tables say these run, so the gate may not call them
        # unknown.
        stub = {"totals": {}, "budgets": None, "overBudgetCount": 0, "delta": None}
        for name in sorted(accepted):
            with self.subTest(condition=name):
                _failures, skipped = evaluate_gates(dict(stub), [name])
                self.assertEqual([s for s in skipped if "unknown" in s], [])

        # And end to end, one process per condition, so the CLI's own path is
        # what is measured rather than the function behind it. The processes
        # are independent read-only reports of the same fixture, so they run
        # concurrently; results are collected by name and asserted in sorted
        # order, one subTest per condition, exactly as before.
        names = sorted(accepted)
        with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 1)) as pool:
            procs = dict(zip(names, pool.map(self.gate, names)))
        for name in names:
            with self.subTest(condition=name):
                proc = procs[name]
                self.assertIn(proc.returncode, (0, 1), proc.stdout + proc.stderr)


class FailOnHelpCompletenessTests(unittest.TestCase):
    """`report --help` must name every condition the gate accepts (IMP-010).

    The help used to list 13 hand-typed names while `accepted_conditions()`
    held far more, so a reader could not discover `oversized`, `orphans`,
    `knowledge`, `bugprone`, `codes`, `undeclared-dep`, the `<signal>-up` forms
    or the `new-<signal>` forms without reading the source. The help text is
    now built from `accepted_conditions()` itself; this test renders the real
    CLI help (subprocess, as `test_cli` does elsewhere — the rendered text,
    wraps and all, is what a reader sees) and proves both directions:

    * every accepted name appears, sorted, in the comma-separated segment
      between `holds (comma-separated):` and the literal prefixes; and
    * every token split out of that segment is accepted by `evaluate_gates`
      — never merely skipped as "unknown" — against the same empty stub the
      `test_every_accepted_condition_is_still_accepted` lane above uses.

    The literal prefixes `<signal>-up` and `new-<signal>` are asserted present
    as literals beside the segment. They are patterns, not conditions, so they
    are deliberately outside the segment and never fed to `evaluate_gates`.
    """

    @classmethod
    def _help_segment(cls):
        proc = run_zion("report", "--help")
        if proc.returncode != 0:
            raise AssertionError(
                "report --help exited %d\n%s" % (proc.returncode, proc.stdout + proc.stderr)
            )
        # argparse wraps mid-name (`clone-\nup`): rejoin a hyphen-newline
        # before splitting, or a wrapped name reads as two tokens. The comma
        # before the literal prefixes may itself sit at a wrap (`...up,\n
        # <signal>-up`), so the anchor allows the flattened indent there too.
        flat = re.sub(r"-\s*\n\s*", "-", proc.stdout).replace("\n", " ")
        match = re.search(
            r"holds \(comma-separated\):\s*(.*?),\s*<signal>-up, new-<signal>\.", flat
        )
        if match is None:
            raise AssertionError(
                "the --fail-on help has no `holds (comma-separated): <names>, "
                "<signal>-up, new-<signal>.` segment; got:\n%s" % proc.stdout
            )
        return [token.strip() for token in match.group(1).split(",") if token.strip()]

    def test_help_lists_every_accepted_condition_sorted_and_nothing_else(self):
        from analyzer.report import accepted_conditions, evaluate_gates

        tokens = self._help_segment()
        accepted = sorted(accepted_conditions())

        # Every accepted name, once, sorted — and no extra token. Equality of
        # the ordered lists proves the segment is exactly the accepted set in
        # sorted order, which is both directions at once: nothing accepted is
        # missing, and nothing listed is unaccepted (a header, a stray word or
        # a phantom name would all break the equality).
        self.assertEqual(
            tokens, accepted,
            "help segment != sorted(accepted_conditions())\n"
            "missing: %r\nextra: %r" % (
                [n for n in accepted if n not in tokens],
                [n for n in tokens if n not in accepted],
            ),
        )
        self.assertEqual(len(tokens), len(set(tokens)), "a condition is listed twice")

        # Every listed token runs in the gate: none may come back "unknown".
        # Same empty-baseline stub as the still-accepted lane above: totals
        # empty, no budgets, no delta — a real condition is skipped for
        # needing a baseline or budgets, never for being unknown.
        stub = {"totals": {}, "budgets": None, "overBudgetCount": 0, "delta": None}
        for name in tokens:
            with self.subTest(condition=name):
                _failures, skipped = evaluate_gates(dict(stub), [name])
                self.assertEqual([s for s in skipped if "unknown" in s], [])

    def test_help_documents_the_exit_codes_and_the_literal_prefixes(self):
        from analyzer.report import SIGNAL_ALIASES, TOTAL_KEYS, evaluate_gates

        proc = run_zion("report", "--help")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        flat = re.sub(r"-\s*\n\s*", "-", proc.stdout).replace("\n", " ")

        # The literal prefixes the acceptance asks for, as literals.
        self.assertIn("<signal>-up, new-<signal>.", flat)

        # IMP-004's semantics, documented where a reader looks: exit 2 is
        # "cannot start" (refused before analysis — unknown name, or an empty
        # --fail-on '' as distinct from absent), exit 1 alone means the gate
        # fired. Verified against `cmd_report`'s current behaviour, which this
        # issue changes nothing about.
        self.assertIn("Exit 2", flat)
        self.assertIn("refused before", flat)
        self.assertIn("cannot start", flat)
        self.assertIn("an empty --fail-on ''", flat)
        self.assertIn("not absent", flat)
        self.assertIn("exit 1 above alone", flat)
        self.assertIn("the gate fired", flat)

        # The prefixes are patterns over the real tables, not decoration: at
        # least one expanded form of each is accepted, so the literal cannot
        # outlive the table it stands for.
        stub = {"totals": {}, "budgets": None, "overBudgetCount": 0, "delta": None}
        expanded_up = f"{sorted(TOTAL_KEYS)[0]}-up"
        expanded_new = f"new-{sorted(SIGNAL_ALIASES)[0]}"
        for name in (expanded_up, expanded_new):
            with self.subTest(condition=name):
                _failures, skipped = evaluate_gates(dict(stub), [name])
                self.assertEqual([s for s in skipped if "unknown" in s], [])


class EncryptFlagTests(TempRepoCase):
    def test_an_empty_passphrase_env_exits_two_and_a_set_one_builds_a_locked_city(self):
        repo = make_repo(self.scratch("tiny"))

        # 1. An empty ZION_PASSPHRASE is not a passphrase.  `start_new_session`
        #    detaches the child from any controlling terminal so getpass falls
        #    back to the closed stdin instead of blocking on a tty.
        empty = dict(os.environ, ZION_PASSPHRASE="", ZION_CACHE=os.path.join(self._tmp, "cache"))
        proc = run_zion(
            "build", repo, "-o", self.scratch("empty"), "--encrypt",
            env=empty, stdin=subprocess.DEVNULL, start_new_session=True, timeout=120,
        )
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("error: empty passphrase", proc.stderr)
        self.assertNotIn("Zion built", proc.stdout)

        # 2. A passphrase in the environment builds a locked city, and the
        #    summary it writes is keyed rather than a table of paths.
        locked = self.scratch("locked")
        ok = run_zion(
            "build", repo, "-o", locked, "--encrypt",
            env=dict(os.environ, ZION_PASSPHRASE="from the environment"), timeout=600,
        )
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("encrypted     yes", ok.stdout)
        manifest = read_json(os.path.join(locked, "city.json"))
        self.assertTrue(manifest["meta"]["encrypted"])
        self.assertTrue(manifest["stringTable"]["encrypted"])
        summary = json.loads(read_bytes(os.path.join(locked, "summary.json")))
        self.assertEqual(summary["keying"], "hmac")
        for probe in (b"main.py", b"pipeline.py"):
            self.assertNotIn(probe, read_bytes(os.path.join(locked, "summary.json")))

        # 3. With no passphrase in the environment the CLI asks for one, and
        #    builds with the answer rather than with an empty string.  In-process
        #    because a subprocess cannot be made to answer a getpass prompt
        #    without a pty, and this is the CLI's handling of the answer.
        import zion

        asked = self.scratch("asked")
        without = {k: v for k, v in os.environ.items() if k != "ZION_PASSPHRASE"}
        with mock.patch.dict(os.environ, without, clear=True):
            with mock.patch("getpass.getpass", return_value="typed at the prompt") as asked_for:
                spoken = io.StringIO()
                with contextlib.redirect_stdout(spoken), contextlib.redirect_stderr(spoken):
                    code = zion.cmd_build(argparse.Namespace(
                        repo=repo, output=asked, encrypt=True, single_file=False, no_source=False,
                        include_noise=False, district_depth=None, max_buildings=None, compare=None,
                    ))
        self.assertEqual(code, 0, spoken.getvalue())
        asked_for.assert_called_once()
        self.assertTrue(read_json(os.path.join(asked, "city.json"))["meta"]["encrypted"])
        self.assertEqual(json.loads(read_bytes(os.path.join(asked, "summary.json")))["keying"], "hmac")


class PassphraseResolutionTests(TempRepoCase):
    """#50: the passphrase is an explicit `cmd_build` parameter, resolved once.

    Pre-#50 `cmd_build` read `getattr(args, "passphrase", None)` -- an attribute
    argparse never sets and only `cmd_serve`'s synthetic Namespace carried --
    so the key's only real resolution point was hidden behind an attribute
    nobody's CLI produced.  The pins below hold the shape (no getattr, the
    parameter exists with a `None` default) and the behaviour (one resolution
    per entry point: env, prompt, refusal, and serve threading).
    """

    def _build_namespace(self, repo, out):
        return argparse.Namespace(
            repo=repo, output=out, encrypt=True, single_file=False, no_source=False,
            include_noise=False, district_depth=None, max_buildings=None, compare=None,
        )

    def test_no_getattr_passphrase_lookup_and_explicit_parameter(self):
        import inspect

        import zion

        with open(ZION, encoding="utf-8") as fh:
            source = fh.read()
        self.assertEqual(source.count('getattr(args, "passphrase"'), 0)
        signature = inspect.signature(zion.cmd_build)
        self.assertIn("passphrase", signature.parameters)
        self.assertIsNone(signature.parameters["passphrase"].default)

    def test_cmd_build_encrypt_without_passphrase_resolves_once(self):
        """No parameter and no env: the prompt is asked once; an env key is
        used as-is with no prompt at all (#50's guard, now live by parameter)."""
        import zion

        repo = make_repo(self.scratch("tiny"))
        without = {k: v for k, v in os.environ.items() if k != "ZION_PASSPHRASE"}

        # Prompt half: exactly one getpass call builds the locked city.
        with mock.patch.dict(os.environ, without, clear=True):
            with mock.patch("getpass.getpass", return_value="typed at the prompt") as asked_for:
                spoken = io.StringIO()
                with contextlib.redirect_stdout(spoken), contextlib.redirect_stderr(spoken):
                    code = zion.cmd_build(self._build_namespace(repo, self.scratch("asked")))
        self.assertEqual(code, 0, spoken.getvalue())
        self.assertEqual(asked_for.call_count, 1)
        self.assertTrue(read_json(os.path.join(self.scratch("asked"), "city.json"))["meta"]["encrypted"])

        # Env half: the environment's key builds with no prompt at all.
        with mock.patch.dict(os.environ, dict(without, ZION_PASSPHRASE="from the environment")):
            with mock.patch("getpass.getpass", side_effect=AssertionError("must not prompt")):
                spoken = io.StringIO()
                with contextlib.redirect_stdout(spoken), contextlib.redirect_stderr(spoken):
                    code = zion.cmd_build(self._build_namespace(repo, self.scratch("envkey")))
        self.assertEqual(code, 0, spoken.getvalue())
        self.assertTrue(read_json(os.path.join(self.scratch("envkey"), "city.json"))["meta"]["encrypted"])

        # Explicit half: a caller-supplied passphrase wins over both, no prompt.
        with mock.patch.dict(os.environ, without, clear=True):
            with mock.patch("getpass.getpass", side_effect=AssertionError("must not prompt")):
                spoken = io.StringIO()
                with contextlib.redirect_stdout(spoken), contextlib.redirect_stderr(spoken):
                    code = zion.cmd_build(
                        self._build_namespace(repo, self.scratch("explicit")),
                        passphrase="supplied by the caller",
                    )
        self.assertEqual(code, 0, spoken.getvalue())
        self.assertTrue(read_json(os.path.join(self.scratch("explicit"), "city.json"))["meta"]["encrypted"])

    def test_cmd_build_encrypt_without_passphrase_or_prompt_refuses_two(self):
        """Nothing anywhere: exit 2, `error: empty passphrase`, no city."""
        import zion

        repo = make_repo(self.scratch("tiny"))
        out = self.scratch("refused")
        without = {k: v for k, v in os.environ.items() if k != "ZION_PASSPHRASE"}
        with mock.patch.dict(os.environ, without, clear=True):
            with mock.patch("getpass.getpass", side_effect=EOFError):
                spoken = io.StringIO()
                with contextlib.redirect_stdout(spoken), contextlib.redirect_stderr(spoken):
                    code = zion.cmd_build(self._build_namespace(repo, out))
        self.assertEqual(code, 2)
        self.assertIn("error: empty passphrase", spoken.getvalue())
        self.assertFalse(os.path.exists(os.path.join(out, "city.json")))

    def test_serve_threads_its_resolved_passphrase_into_the_build(self):
        """`serve --encrypt` builds with the key it resolved, and serves.

        The regression #50 guards: the build path must use the passphrase
        `serve` already resolved (now an explicit parameter), not resolve a
        second key of its own -- and a `--no-rebuild` serve of the encrypted
        city needs no resolution at all.
        """
        repo = make_repo(self.scratch("tiny"))
        out = self.scratch("served")
        env = dict(os.environ, ZION_CACHE=os.path.join(self._tmp, "cache"),
                   ZION_PASSPHRASE="correct horse")

        server = ServeProcess(self, [repo, "-o", out, "--port", "0", "--encrypt"], env=env)
        try:
            url = server.wait_for_url()
            with urllib.request.urlopen(url + "city.json", timeout=60) as response:
                self.assertEqual(response.status, 200)
                manifest = json.load(response)
        finally:
            server.stop()
        self.assertTrue(manifest["meta"]["encrypted"])
        self.assertEqual(json.loads(read_bytes(os.path.join(out, "summary.json")))["keying"], "hmac")

        # `--no-rebuild --encrypt` against the built city serves it as-is,
        # with no passphrase in the environment and no prompt.
        bare = {k: v for k, v in os.environ.items() if k != "ZION_PASSPHRASE"}
        server = ServeProcess(
            self, [repo, "-o", out, "--encrypt", "--no-rebuild", "--port", "0"], env=bare,
        )
        try:
            url = server.wait_for_url()
            with urllib.request.urlopen(url, timeout=30) as response:
                self.assertEqual(response.status, 200)
        finally:
            server.stop()


class SelfTestCountTests(unittest.TestCase):
    """Z-211: the viewer's self-test total is derived from the tree, not retyped."""

    SYNTHETIC = """
async function runSelfTest() {
  const results = [];
  const check = (step, ok) => results.push({ step, ok });
  check('vault-detected', true);
  check('plain-one', true);
  check(
    'plain-two',
    true
  );
  if (encrypted) {
    check('vault-locked-initial', true);
  }
  results.push({ step: 'dom-probe', ok: true, detail: '' });
  for (const id of ['zombie', 'reverts']) {
    check(`legend-${id}`, true);
  }
}
"""

    def test_the_total_is_derived_from_the_tree_not_asserted(self):
        import zion

        synthetic = zion.derive_self_test(self.SYNTHETIC)
        self.assertEqual(synthetic["distinct"], 4)  # vault-detected, plain-one, plain-two, vault-locked-initial
        self.assertEqual(synthetic["sites"], 5)
        self.assertEqual(synthetic["vault"], 2)
        self.assertEqual(synthetic["encryptedOnly"], 1)
        self.assertEqual(synthetic["pushed"], ["dom-probe"])
        self.assertEqual(synthetic["looped"], ["legend-zombie", "legend-reverts"])
        self.assertEqual(synthetic["plain"], 6)
        self.assertEqual(synthetic["encrypted"], 7)

        with open(VIEWER_MAIN, encoding="utf-8") as fh:
            real = zion.derive_self_test(fh.read())
        # The two totals are the two identities, not two remembered numbers.
        self.assertEqual(real["plain"], real["distinct"] - real["encryptedOnly"] + len(real["pushed"]) + len(real["looped"]))
        self.assertEqual(real["encrypted"], real["plain"] + real["encryptedOnly"])
        # At least one `vault-*` runs on every city -- `vault-detected`, which
        # asserts the viewer noticed whether it is locked at all, true in both
        # directions. The exact count is data, not an invariant: checks guarded
        # on a condition other than `if (encrypted)` are vault-named without
        # being encrypted-only, and the count moves as those are added.
        self.assertGreaterEqual(real["vault"], real["encryptedOnly"] + 1)
        self.assertLessEqual(real["distinct"], real["sites"])

    def test_a_brace_that_is_not_code_does_not_truncate_the_scan(self):
        """A `}` inside a string, a comment, an interpolation or a regex is not
        the end of the function.

        This is the bug that made this document wrong once already. A bare brace
        count closed `runSelfTest`'s span early, silently dropped the last two
        checks from the derived total, and `zion.py selftest --check` then
        passed against a number no run produced. Every construct below appears
        in the real file, including `/[^;}]/i` in the focus-ring check.
        """
        import zion

        hostile = """
async function runSelfTest() {
  const check = (step, ok) => {};
  check('has-a-brace-in-a-string', /a } b/.test('x'));
  // a lone closing brace in a comment }
  /* and another } in a block comment */
  const detail = `restored: ${obj.back}, open: ${obj.open }`;
  const ring = getComputedStyle(node).outlineStyle !== 'none' && /[^;}]/i.test(css);
  if (encrypted) {
    check('vault-closed-brace', true);
  }
  check('last-in-the-function', true);
}
"""
        derived = zion.derive_self_test(hostile)
        # Three literal names, one of them encrypted-only. The point is that
        # `last-in-the-function` is counted at all: a bare brace count closes
        # the span at the `}` in the regex two lines earlier and this is 2.
        self.assertEqual(derived["distinct"], 3, derived)
        self.assertEqual(derived["encryptedOnly"], 1, derived)
        self.assertEqual(derived["plain"], 2, derived)
        self.assertEqual(derived["encrypted"], 3, derived)

        with open(VIEWER_MAIN, encoding="utf-8") as fh:
            source = fh.read()
        start = source.index("async function runSelfTest()")
        end = zion._brace_span(source, source.index("{", start))[1]
        # The span must close AFTER the last `check(` in the file. Truncation is
        # exactly this: the scanner stops early, so calls that live inside the
        # function are left in the tail and never counted.
        last_check = source.rindex("check('")
        self.assertGreater(end, last_check, "the span closed before the last check")
        # And nothing after the span may look like a step of the self-test.
        self.assertNotIn("check('", source[end:].split("async function")[0])

    def test_the_command_prints_the_derived_numbers_and_checks_the_documentation(self):
        proc = run_zion("selftest")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        counts_text = proc.stdout.split("  documentation")[0]
        numbers = {k: int(v) for k, v in re.findall(r"^\s+(\w[\w ]*?)\s+(\d+)$", counts_text, re.M)}
        self.assertEqual(
            set(numbers),
            {"distinct", "call sites", "vault names", "encrypted only", "pushed directly",
             "loop emitted", "plain city", "encrypted city"},
        )
        self.assertEqual(
            numbers["plain city"],
            numbers["distinct"] - numbers["encrypted only"] + numbers["pushed directly"] + numbers["loop emitted"],
        )
        self.assertEqual(numbers["encrypted city"], numbers["plain city"] + numbers["encrypted only"])

        checked = run_zion("selftest", "--check")
        flagged = re.findall(r"^\s*MISMATCH\s+(\S+:\d+)", checked.stdout, re.M)
        for path in flagged:
            self.assertTrue(os.path.exists(os.path.join(ROOT, path.split(":")[0])), path)
        # The gate is 1 exactly when a documented number disagrees with the tree.
        self.assertEqual(checked.returncode, 1 if flagged else 0, checked.stdout)
        for name in ("README.md", "CLAUDE.md"):
            self.assertIn(name, checked.stdout)


class ZionCacheValidationTests(TempRepoCase):
    """`ZION_CACHE` is a path the build writes through (#33, IMP-012).

    A relative or whitespace-only value silently relocated every build to a
    cwd-dependent directory: invisible in the output, fatal to reproducibility.
    It is now a usage error (exit 2, naming `ZION_CACHE`), raised before any
    analysis or write.  An absolute value -- existing directory, symlink to
    one, or a path that does not exist yet and will be created by the emit --
    keeps working exactly as before, and an unset or empty value keeps the
    `~/.cache/zion/...` default.
    """

    def _build(self, zion_cache, repo=None):
        repo = repo or make_repo(self.scratch("tiny"))
        env = dict(os.environ)
        if zion_cache is None:
            env.pop("ZION_CACHE", None)
        else:
            env["ZION_CACHE"] = zion_cache
        return run_zion("build", repo, env=env), repo

    def test_whitespace_only_zion_cache_is_refused_before_building(self):
        proc, _repo = self._build("   ")
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("ZION_CACHE", proc.stderr)
        self.assertEqual(proc.stdout.strip(), "")

    def test_relative_zion_cache_is_refused_before_building(self):
        for value in ("relative/dir", "./relative", "../relative"):
            with self.subTest(value=value):
                proc, _repo = self._build(value)
                self.assertEqual(proc.returncode, 2, proc.stderr)
                self.assertIn("ZION_CACHE", proc.stderr)
                self.assertEqual(proc.stdout.strip(), "")

    def test_zion_cache_naming_a_file_is_refused_before_building(self):
        a_file = self.scratch("not-a-directory")
        with open(a_file, "w", encoding="utf-8") as fh:
            fh.write("i am a file, not a cache directory\n")
        proc, _repo = self._build(a_file)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("ZION_CACHE", proc.stderr)
        self.assertEqual(proc.stdout.strip(), "")

    def test_absolute_zion_cache_builds_under_it(self):
        cache = os.path.join(self._tmp, "cache")
        proc, repo = self._build(cache)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        printed = re.search(r"^\s+output\s+(\S+)", proc.stdout, re.M)
        self.assertIsNotNone(printed, proc.stdout)
        out = printed.group(1)
        self.assertTrue(out.startswith(cache + os.sep), out)
        self.assertTrue(os.path.exists(os.path.join(out, "city.json")))
        with mock.patch.dict(os.environ, {"ZION_CACHE": cache}):
            import zion

            self.assertEqual(zion.cache_dir_for(repo), out)

    def test_tilde_zion_cache_expands_to_a_home_based_absolute_path(self):
        cache = os.path.join("~", "zion-cache-test")
        proc, _repo = self._build(cache)
        # If the home expansion is accepted, the build writes under HOME; if
        # the environment cannot be written, that is an OS error, not this.
        if proc.returncode == 0:
            printed = re.search(r"^\s+output\s+(\S+)", proc.stdout, re.M)
            self.assertIsNotNone(printed, proc.stdout)
            self.assertTrue(
                printed.group(1).startswith(os.path.expanduser(cache) + os.sep), printed.group(1)
            )
        else:
            self.assertEqual(proc.returncode, 2, proc.stderr)

    def test_unset_zion_cache_keeps_the_home_default(self):
        import zion

        repo = make_repo(self.scratch("tiny"))
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ZION_CACHE", None)
            default = zion.cache_dir_for(repo)
        self.assertEqual(os.path.dirname(default), os.path.join(os.path.expanduser("~"), ".cache", "zion"))
        self.assertTrue(os.path.basename(default).startswith("tiny-"), default)

    def test_empty_zion_cache_is_unset_not_an_error(self):
        import zion

        repo = make_repo(self.scratch("tiny"))
        with mock.patch.dict(os.environ, {"ZION_CACHE": ""}):
            empty = zion.cache_dir_for(repo)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ZION_CACHE", None)
            unset = zion.cache_dir_for(repo)
        self.assertEqual(empty, unset)


if __name__ == "__main__":
    unittest.main()
