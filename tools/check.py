#!/usr/bin/env python3
"""Check everything, in one command: ``python3 tools/check.py``.

This is the local mirror of ``.github/workflows/test.yml``. It runs, in
order, stopping at the first failure:

1. ``suite`` -- the full unittest suite (``tools/run_tests.py``,
   parallel by TestCase class, unless ``--jobs 1`` keeps the
   single-process discovery form), with the test count and wall time
   read back out of its own output.
2. ``selftest-check`` -- ``python3 zion.py selftest --check``.
3. ``builds`` -- a plain and an ``--encrypt`` build of this repository
   into a scratch directory (never inside the tree being analysed),
   then geometry byte-identity between them (``d/*.json``,
   ``index.json``, ``imports.json``, ``bridges.json``) and summary
   keying/totals parity, exactly as the workflow asserts.
4. ``leak`` -- the encrypted build's plaintext outputs are scanned for
   repository paths. The probe set is real tracked paths, and the plain
   build is the control: if the markers are not in the *plain* build
   either, the probe proves nothing and the leg fails rather than
   passing vacuously.
5. ``headless`` -- ``?selftest=1`` over HTTP via Playwright, derived
   total compared against ``zion.py selftest``; only
   ``complete and ok and total == derived`` counts as a pass.
6. ``verify`` -- ``tools/verify_city.mjs`` against the plain city.

Legs 5 and 6 need Node and Playwright, which are development-only
dependencies this repository otherwise does not have. When they are not
discoverable the leg prints ``SKIP`` with the reason -- never a silent
pass -- and the run still exits 0 (offline gates are the contract). Pass
``--require-browser`` to make a skipped browser leg a failure instead.

Discovery is environment first, ``PATH`` second, and nothing else:
``ZION_NODE`` overrides the ``node`` lookup, ``ZION_PLAYWRIGHT`` names
the Playwright entry point (a path to its ``index.js`` or a module
specifier) exactly as ``tools/verify_city.mjs`` already honours it. No
machine-specific absolute path is hardcoded anywhere in this file --
that was #105's defect in the harness, and a check tool that only works
on one laptop is the same bug wearing a different hat.

Only Python 3.9+ standard library is used, and ``git`` is the one
external command the offline legs need beyond ``python3`` itself.
Exit codes: 0 = every gate passed (browser legs may have skipped),
1 = a gate failed (the run stopped there), 2 = usage error.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The legs, in the order they run. `--legs` may select a subset; the
# dependency rule (builds before everything that reads a built city) is
# applied by plan_legs(), not remembered by the caller.
LEG_ORDER = ("suite", "selftest-check", "builds", "leak", "headless", "verify")
BROWSER_LEGS = ("headless", "verify")
CITY_LEGS = ("leak", "headless", "verify")

# Per-subprocess timeouts in seconds. The suite and the browser legs are
# the slow ones by minutes, not by a little; a timeout is a FAIL with the
# leg named, never a hang and never a pass.
TIMEOUTS = {
    "suite": 1200,
    "selftest-check": 180,
    "build-plain": 600,
    "build-enc": 600,
    "leak": 300,
    "headless": 360,
    "verify": 1200,
}

# The leak probe mirrors the workflow's: tracked paths with a slash and
# at least this length are distinctive enough that finding one in an
# encrypted build's plaintext means a name escaped. Both thresholds are
# floors, not targets -- below them the probe would be near-vacuous and
# the leg says so instead of reporting a clean scan.
PROBE_MIN_LEN = 20
PROBE_MIN_SET = 20
PROBE_MIN_CONTROL = 10

# Files in an encrypted build that are plaintext by design (geometry,
# ids, counts, HMAC-keyed paths). `strings.bin` is ciphertext in the
# encrypted build and plaintext in the control. Per-building payloads
# (`f/*.json`, `f/*.src`) ride along via glob.
PLAINTEXT_TARGETS = (
    "city.json",
    "index.json",
    "imports.json",
    "bridges.json",
    "summary.json",
    "census.json",
    "strings.bin",
)
PARITY_FILES = ("index.json", "imports.json", "bridges.json")

DEFAULT_PASSPHRASE = "zion-check-passphrase-not-a-secret"


class LegResult(object):
    """One leg's verdict. ``status`` is pass, fail or skip."""

    def __init__(self, name, status, seconds, detail):
        self.name = name
        self.status = status
        self.seconds = seconds
        self.detail = detail

    def line(self):
        return "[%-14s] %-4s %6.1fs  %s" % (self.name, self.status.upper(), self.seconds, self.detail)


def _env(overrides=None):
    env = dict(os.environ)
    if overrides:
        env.update(overrides)
    return env


def run_cmd(argv, cwd, env, timeout):
    """Run *argv*, returning ``(returncode, output, seconds)``.

    ``returncode`` is ``None`` on timeout. Output merges stderr into
    stdout: every gate here speaks on one or both, and the caller wants
    the whole story in one place when a leg fails.
    """
    started = time.time()
    try:
        proc = subprocess.run(
            argv,
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
        )
        return proc.returncode, proc.stdout.decode("utf-8", "replace"), time.time() - started
    except subprocess.TimeoutExpired as exc:
        out = (exc.output or b"").decode("utf-8", "replace")
        return None, out, time.time() - started
    except OSError as exc:
        return None, "%s: %s" % (argv[0], exc), time.time() - started


def parse_ran_tests(output):
    """The ``Ran N tests`` count a suite run prints, or ``None``."""
    match = re.search(r"^Ran (\d+) tests", output, re.MULTILINE)
    return int(match.group(1)) if match else None


# --- discovery: environment first, PATH second, no hardcoded paths ---


def find_node(env):
    """The node executable, or ``None``. ``ZION_NODE`` wins over PATH."""
    named = env.get("ZION_NODE")
    if named:
        if os.path.isfile(named) or shutil.which(named):
            return named
    return shutil.which("node")


def playwright_specifier(env):
    """What to import for Playwright: ``$ZION_PLAYWRIGHT`` or the bare name."""
    return env.get("ZION_PLAYWRIGHT") or "playwright"


def playwright_available(node, specifier, cwd):
    """(available, reason). Asked of node itself, not guessed from paths.

    A bare ``playwright`` specifier only resolves where a ``node_modules``
    (or ``NODE_PATH``) provides it, so the honest probe is to import it:
    the same question ``tools/verify_city.mjs`` answers by trying.
    """
    if node is None:
        return False, "no node found (set ZION_NODE or put node on PATH)"
    probe = "import(%s).then(() => process.exit(0), () => process.exit(1))" % json.dumps(specifier)
    rc, out, _seconds = run_cmd(
        [node, "--input-type=module", "-e", probe], cwd, _env(), 60
    )
    if rc == 0:
        return True, "playwright via %s" % specifier
    tail = out.strip().split("\n")[-1][:160] if out.strip() else ""
    return (
        False,
        "playwright %r does not import under %s%s"
        % (specifier, node, (": " + tail) if tail else ""),
    )


def free_port():
    """An ephemeral loopback port, for the headless leg's throwaway server."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]
    finally:
        sock.close()


# --- pure helpers the tests exercise directly ---


def plan_legs(requested):
    """The legs to run, in order, with build dependencies prepended.

    ``leak``, ``headless`` and ``verify`` read a built city, so selecting
    any of them without ``builds`` runs ``builds`` first -- selecting
    ``--legs leak`` alone still proves something.
    """
    wanted = [name for name in LEG_ORDER if name in requested]
    if "builds" not in wanted and any(name in wanted for name in CITY_LEGS):
        wanted.insert(wanted.index(next(n for n in wanted if n in CITY_LEGS)), "builds")
    return wanted


def select_probe_paths(tracked):
    """Distinctive tracked paths: the leak probe's needles."""
    return [p for p in tracked if "/" in p and len(p) >= PROBE_MIN_LEN]


def scan_targets(enc_dir):
    """Every plaintext-by-design output of an encrypted build, relative paths."""
    targets = [name for name in PLAINTEXT_TARGETS if os.path.isfile(os.path.join(enc_dir, name))]
    for pattern in ("d/*.json", "f/*.json", "f/*.src"):
        for path in sorted(glob.glob(os.path.join(enc_dir, pattern))):
            targets.append(os.path.relpath(path, enc_dir))
    return targets


def scan_for_hits(enc_dir, targets, needles):
    """``[(relative path, needle)]`` for every needle found in any target."""
    hits = []
    encoded = [(needle, needle.encode("utf-8")) for needle in needles]
    for rel in targets:
        with open(os.path.join(enc_dir, rel), "rb") as fh:
            data = fh.read()
        for needle, raw in encoded:
            if raw in data:
                hits.append((rel, needle))
    return hits


def _same_bytes(left, right):
    with open(left, "rb") as fh:
        left_data = fh.read()
    with open(right, "rb") as fh:
        right_data = fh.read()
    return left_data == right_data


def geometry_parity(plain_dir, enc_dir):
    """Problems with plain-vs-encrypted geometry; empty list means parity.

    Geometry must be byte-identical between the two builds -- only
    labels and text change under ``--encrypt``. ``d/*.json`` carries the
    districts, and ``index.json``/``imports.json``/``bridges.json`` are
    geometry-and-ids files the workflow compares with ``cmp``; the
    summary is compared semantically (keying differs by design, totals
    must not).
    """
    problems = []

    def relative_files(base):
        found = []
        for dirpath, _dirs, files in os.walk(base):
            found += [os.path.relpath(os.path.join(dirpath, name), base) for name in files]
        return sorted(found)

    plain_d = [p for p in relative_files(os.path.join(plain_dir, "d")) if p.endswith(".json")]
    enc_d = [p for p in relative_files(os.path.join(enc_dir, "d")) if p.endswith(".json")]
    if plain_d != enc_d:
        problems.append(
            "d/*.json file sets differ: plain %d files, encrypted %d files" % (len(plain_d), len(enc_d))
        )
    else:
        # Every file, not just a sample: byte-identity is a claim about
        # the whole tree, and comparing all of it is cheap.
        for rel in plain_d:
            if not _same_bytes(os.path.join(plain_dir, "d", rel), os.path.join(enc_dir, "d", rel)):
                problems.append("d/%s differs between plain and encrypted builds" % rel)
                break
    for name in PARITY_FILES:
        if not _same_bytes(os.path.join(plain_dir, name), os.path.join(enc_dir, name)):
            problems.append("%s differs between plain and encrypted builds" % name)
    try:
        with open(os.path.join(plain_dir, "summary.json"), encoding="utf-8") as fh:
            plain_summary = json.load(fh)
        with open(os.path.join(enc_dir, "summary.json"), encoding="utf-8") as fh:
            enc_summary = json.load(fh)
    except (OSError, ValueError) as exc:
        problems.append("summary.json unreadable in one of the builds: %s" % exc)
        return problems
    if plain_summary.get("keying") != "path" or enc_summary.get("keying") != "hmac":
        problems.append(
            "summary keying is %r (plain) / %r (encrypted), expected 'path' / 'hmac'"
            % (plain_summary.get("keying"), enc_summary.get("keying"))
        )
    if plain_summary.get("totals") != enc_summary.get("totals"):
        problems.append("summary totals differ between plain and encrypted builds")
    return problems


def leak_probe(repo, plain_dir, enc_dir):
    """Run the workflow's leak probe. Returns a dict of counts and hits.

    ``error`` is set (and the counts left at zero) when the probe itself
    cannot run -- no ``git``, a probe set too small to mean anything, or
    a control that fails. All three are failures of the leg, in the
    caller's hands, never passes.
    """
    result = {"probe": 0, "control": 0, "scanned": 0, "hits": [], "error": ""}
    if shutil.which("git") is None:
        result["error"] = "git is required for the leak probe (git ls-files) and was not found"
        return result
    rc, out, _seconds = run_cmd(["git", "ls-files"], repo, _env(), 60)
    if rc != 0:
        result["error"] = "git ls-files failed in %s: %s" % (repo, out.strip().split("\n")[-1][:160])
        return result
    needles = select_probe_paths(out.splitlines())
    result["probe"] = len(needles)
    if len(needles) < PROBE_MIN_SET:
        result["error"] = (
            "probe set too small (%d paths, need >= %d) -- this check would be vacuous"
            % (len(needles), PROBE_MIN_SET)
        )
        return result
    try:
        with open(os.path.join(plain_dir, "strings.bin"), "rb") as fh:
            plain_strings = fh.read()
    except OSError as exc:
        result["error"] = "cannot read the plain build's strings.bin control: %s" % exc
        return result
    result["control"] = sum(1 for needle in needles if needle.encode("utf-8") in plain_strings)
    if result["control"] < PROBE_MIN_CONTROL:
        result["error"] = (
            "control failed: only %d of %d probe paths are in the PLAIN build's "
            "strings.bin (need >= %d) -- the probe proves nothing"
            % (result["control"], len(needles), PROBE_MIN_CONTROL)
        )
        return result
    targets = scan_targets(enc_dir)
    result["scanned"] = len(targets)
    result["hits"] = scan_for_hits(enc_dir, targets, needles)
    return result


# --- the headless leg's harness, the workflow's, pointed at a free port ---

HEADLESS_MJS = r"""
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
const CITY = path.resolve(process.argv[2]);
const PORT = Number(process.env.ZION_CHECK_PORT || 8799);
const PAGE_BUDGET_MS = Number(process.env.SELFTEST_BUDGET_MS || 240000);
const derived = execFileSync('python3', ['zion.py', 'selftest'], { encoding: 'utf-8' });
const m = derived.match(/plain city\s+(\d+)/);
if (!m) { console.error('could not derive plain-city total:\n' + derived); process.exit(1); }
const expected = Number(m[1]);
console.log('derived plain-city self-test total: ' + expected);
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8', '.bin': 'application/octet-stream',
  '.src': 'text/plain; charset=utf-8' };
const server = http.createServer((req, res) => {
  const url = decodeURIComponent((req.url || '/').split('?')[0]);
  const file = path.join(CITY, url === '/' ? 'index.html' : url);
  if (!file.startsWith(CITY)) return void res.writeHead(403).end('forbidden');
  fs.readFile(file, (err, buf) => {
    if (err) return void res.writeHead(404, { 'content-type': 'text/plain' }).end('not found');
    res.writeHead(200, { 'content-type': MIME[path.extname(file)] || 'application/octet-stream' });
    res.end(buf);
  });
});
await new Promise((resolve, reject) => { server.on('error', reject); server.listen(PORT, '127.0.0.1', resolve); });
const pwPath = process.env.ZION_PLAYWRIGHT || 'playwright';
let mod;
try { mod = await import(pwPath); } catch { mod = await import('playwright'); }
const chromium = (mod.default || mod).chromium;
const browser = await chromium.launch({ args: ['--no-sandbox', '--enable-unsafe-swiftshader', '--use-gl=angle', '--use-angle=swiftshader'] });
let exitCode = 1;
try {
  const page = await browser.newPage();
  await page.goto('http://127.0.0.1:' + PORT + '/?selftest=1', { waitUntil: 'load', timeout: 60000 });
  await page.waitForFunction(
    () => (document.getElementById('selftest')?.textContent || '').includes('ZION_SELFTEST'),
    undefined, { timeout: PAGE_BUDGET_MS });
  const read = () => page.evaluate(() => {
    const t = document.getElementById('selftest')?.textContent || '';
    const i = t.indexOf('ZION_SELFTEST ');
    if (i === -1) return null;
    try { return JSON.parse(t.slice(i + 'ZION_SELFTEST '.length)); } catch { return null; }
  });
  let data = await read();
  const deadline = Date.now() + PAGE_BUDGET_MS;
  while (data && !data.complete && Date.now() < deadline) { await page.waitForTimeout(2000); data = await read(); }
  console.log(JSON.stringify({ passed: data?.passed, total: data?.total, ok: data?.ok, complete: data?.complete, stoppedAt: data?.stoppedAt ?? null }));
  const reds = (data?.results || []).filter((r) => !r.ok);
  for (const r of reds) console.log('RED ' + r.step + ': ' + r.detail);
  const pass = Boolean(data) && data.complete === true && data.ok === true && data.total === expected;
  console.log(pass ? 'PASS total==derived (' + expected + ') complete ok' : 'FAIL expected total=' + expected + ' complete=true ok=true');
  exitCode = pass ? 0 : 1;
} finally {
  await browser.close();
  server.close();
}
process.exit(exitCode);
"""


# --- legs ---


def _print_output(output, limit=60):
    """A leg's tail / full output, so a failure explains itself in place."""
    lines = output.rstrip("\n").split("\n") if output.strip() else []
    if len(lines) > limit:
        lines = ["... (%d earlier lines omitted) ..." % (len(lines) - limit)] + lines[-limit:]
    for line in lines:
        print("    | %s" % line)


def leg_suite(ctx):
    jobs = ctx.get("jobs") or min(8, os.cpu_count() or 1)
    if jobs <= 1:
        argv = [ctx["python"], "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"]
    else:
        argv = [
            ctx["python"], os.path.join("tools", "run_tests.py"),
            "-j", str(jobs),
        ]
    print("[suite] $ %s" % shlex.join(argv))
    rc, out, seconds = run_cmd(argv, ROOT, ctx["suite_env"], TIMEOUTS["suite"])
    _print_output(out)
    if rc is None:
        return LegResult("suite", "fail", seconds, "timed out after %ds" % TIMEOUTS["suite"])
    count = parse_ran_tests(out)
    detail = "%d tests (jobs=%d)" % (count, jobs) if count else "no Ran-N line in output"
    if rc != 0:
        return LegResult("suite", "fail", seconds, detail + "; unittest exited %d" % rc)
    if count is None:
        return LegResult("suite", "fail", seconds, "exit 0 but no test count -- cannot claim green")
    return LegResult("suite", "pass", seconds, detail)


def leg_selftest_check(ctx):
    argv = [ctx["python"], "zion.py", "selftest", "--check"]
    print("[selftest-check] $ %s" % shlex.join(argv))
    rc, out, seconds = run_cmd(argv, ROOT, _env(), TIMEOUTS["selftest-check"])
    _print_output(out)
    if rc is None:
        return LegResult("selftest-check", "fail", seconds, "timed out after %ds" % TIMEOUTS["selftest-check"])
    if rc != 0:
        return LegResult("selftest-check", "fail", seconds, "zion.py selftest --check exited %d" % rc)
    return LegResult("selftest-check", "pass", seconds, "documented figures match the tree")


def leg_builds(ctx):
    plain_dir = os.path.join(ctx["workdir"], "city-plain")
    enc_dir = os.path.join(ctx["workdir"], "city-enc")
    ctx["plain_dir"] = plain_dir
    ctx["enc_dir"] = enc_dir
    total = 0.0
    for label, extra, timeout_key in (
        ("plain", [], "build-plain"),
        ("encrypted", ["--encrypt"], "build-enc"),
    ):
        out_dir = plain_dir if label == "plain" else enc_dir
        argv = [ctx["python"], "zion.py", "build", ROOT, "-o", out_dir] + extra
        print("[builds] $ %s" % shlex.join(argv))
        rc, out, seconds = run_cmd(argv, ROOT, ctx["build_env"], TIMEOUTS[timeout_key])
        total += seconds
        _print_output(out, limit=20)
        if rc is None:
            return LegResult("builds", "fail", total, "%s build timed out after %ds" % (label, TIMEOUTS[timeout_key]))
        if rc != 0:
            return LegResult("builds", "fail", total, "%s build exited %d" % (label, rc))
    problems = geometry_parity(plain_dir, enc_dir)
    if problems:
        return LegResult("builds", "fail", total, "geometry parity broken: " + "; ".join(problems))
    districts = len(glob.glob(os.path.join(plain_dir, "d", "*.json")))
    return LegResult(
        "builds", "pass", total,
        "plain + encrypted built; geometry byte-identical (%d districts)" % districts,
    )


def leg_leak(ctx):
    started = time.time()
    result = leak_probe(ROOT, ctx["plain_dir"], ctx["enc_dir"])
    seconds = time.time() - started
    if result["error"]:
        return LegResult("leak", "fail", seconds, result["error"])
    detail = "%d probe paths, %d in plain control, %d encrypted outputs scanned, 0 hits" % (
        result["probe"], result["control"], result["scanned"],
    )
    if result["hits"]:
        shown = "; ".join("%s leaks %s" % (rel, needle) for rel, needle in result["hits"][:5])
        return LegResult("leak", "fail", seconds, detail.replace("0 hits", "%d hits" % len(result["hits"])) + ": " + shown)
    return LegResult("leak", "pass", seconds, detail)


def _browser_skip(ctx, name):
    """SKIP loudly, or FAIL when --require-browser makes skipping fatal."""
    reason = ctx["browser_reason"]
    if ctx["require_browser"]:
        return LegResult(name, "fail", 0.0, "required but unavailable: " + reason)
    return LegResult(name, "skip", 0.0, "unavailable: " + reason)


def leg_headless(ctx):
    if not ctx["browser_ok"]:
        return _browser_skip(ctx, "headless")
    script = os.path.join(ctx["workdir"], "headless-selftest.mjs")
    with open(script, "w", encoding="utf-8") as fh:
        fh.write(HEADLESS_MJS)
    env = _env({"ZION_CHECK_PORT": str(free_port())})
    argv = [ctx["node"], script, ctx["plain_dir"]]
    print("[headless] $ %s (port %s)" % (shlex.join(argv), env["ZION_CHECK_PORT"]))
    rc, out, seconds = run_cmd(argv, ROOT, env, TIMEOUTS["headless"])
    _print_output(out)
    if rc is None:
        return LegResult("headless", "fail", seconds, "timed out after %ds" % TIMEOUTS["headless"])
    if rc != 0:
        return LegResult("headless", "fail", seconds, "headless self-test exited %d" % rc)
    return LegResult("headless", "pass", seconds, "complete, ok, total == derived")


def leg_verify(ctx):
    if not ctx["browser_ok"]:
        return _browser_skip(ctx, "verify")
    shots = os.path.join(ctx["workdir"], "verify-shots")
    argv = [
        ctx["node"], os.path.join(ROOT, "tools", "verify_city.mjs"),
        "--city", ctx["plain_dir"], "--out", shots, "--budget", "240000",
    ]
    print("[verify] $ %s" % shlex.join(argv))
    rc, out, seconds = run_cmd(argv, ROOT, _env(), TIMEOUTS["verify"])
    _print_output(out)
    if rc is None:
        return LegResult("verify", "fail", seconds, "timed out after %ds" % TIMEOUTS["verify"])
    if rc != 0:
        return LegResult("verify", "fail", seconds, "verify_city.mjs exited %d" % rc)
    return LegResult("verify", "pass", seconds, "all states green (see verify-report.json)")


LEGS = {
    "suite": leg_suite,
    "selftest-check": leg_selftest_check,
    "builds": leg_builds,
    "leak": leg_leak,
    "headless": leg_headless,
    "verify": leg_verify,
}


def run_legs(legs, ctx, runner=None):
    """Run *legs* in order, stopping at the first failure.

    ``runner`` is a ``name -> LegResult`` callable, injectable so the
    stop-on-first-failure rule can be tested without running a suite
    inside the suite. Returns ``(results, failed)`` where ``failed`` is
    the first failing LegResult or ``None``.
    """
    if runner is None:
        runner = lambda name: LEGS[name](ctx)  # noqa: E731 - the default is the real legs
    results = []
    for name in legs:
        if name in ctx.get("stub_fail", set()):
            result = LegResult(name, "fail", 0.0, "stubbed failure (--stub-fail %s)" % name)
        else:
            result = runner(name)
        results.append(result)
        print(result.line())
        if result.status == "fail":
            return results, result
    return results, None


def make_workdir(env):
    """Scratch space for built cities: under ``$ZION_CACHE`` when set.

    The value goes through the same validation `zion.py` applies to its own
    builds (#33/#168): a blank, relative or file-valued `ZION_CACHE` is a
    usage error (``SystemExit`` 2, nothing created), never a cwd-relative
    scratch directory; unset or ``""`` keeps the system temp dir.
    """
    base = _zion_cache_base_for_scratch(env)
    os.makedirs(base, exist_ok=True)
    return tempfile.mkdtemp(prefix="zion-check-", dir=base)


def _zion_cache_base_for_scratch(env):
    """The scratch base: `zion.py`'s `ZION_CACHE` contract, temp-dir default.

    Delegates to `zion.py::_validated_zion_cache` -- the one implementation
    of the #33 semantics -- rather than copying it.  `zion.py` stays
    importable without running its CLI (its ``main`` is guarded), and the
    repo root goes on ``sys.path`` here because this file is run as
    ``python3 tools/check.py``, where ``sys.path[0]`` is ``tools/``.
    """
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    import zion

    return zion._validated_zion_cache(
        env.get("ZION_CACHE"),
        tempfile.gettempdir(),
        unset_hint="the system temp directory",
    )


def build_parser():
    parser = argparse.ArgumentParser(
        description="Run every gate (suite, selftest --check, plain/encrypt "
        "build parity, leak probe, and the browser legs when Node/Playwright "
        "are available) and exit non-zero at the first failure. Mirrors "
        ".github/workflows/test.yml."
    )
    parser.add_argument(
        "--legs",
        default=",".join(LEG_ORDER),
        help="comma-separated subset of: %s (builds is prepended automatically "
        "when a city-reading leg is selected)" % ", ".join(LEG_ORDER),
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=None,
        help="suite-leg parallelism via tools/run_tests.py (default: 8, "
        "or os.cpu_count() when smaller); --jobs 1 keeps the "
        "single-process discovery form",
    )
    parser.add_argument(
        "--require-browser",
        action="store_true",
        help="fail (instead of SKIP) when Node/Playwright are unavailable",
    )
    parser.add_argument(
        "--keep-workdir",
        action="store_true",
        help="keep the scratch directory with the built cities (default: removed)",
    )
    parser.add_argument(
        "--stub-fail",
        default="",
        help="testing aid: comma-separated legs to fail immediately, without "
        "running them, to prove the runner stops and exits non-zero",
    )
    return parser


def validate_legs(raw, flag):
    names = [name.strip() for name in raw.split(",") if name.strip()]
    unknown = [name for name in names if name not in LEG_ORDER]
    if unknown:
        raise ValueError(
            "%s names unknown leg(s) %s; known legs: %s"
            % (flag, ", ".join(unknown), ", ".join(LEG_ORDER))
        )
    return names


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        requested = validate_legs(args.legs, "--legs")
        stub_fail = set(validate_legs(args.stub_fail, "--stub-fail")) if args.stub_fail else set()
    except ValueError as exc:
        parser.error(str(exc))
        return 2  # unreachable; parser.error exits
    legs = plan_legs(requested)

    env = _env()
    node = find_node(env)
    specifier = playwright_specifier(env)
    browser_ok, browser_reason = playwright_available(node, specifier, ROOT)

    # Validated before anything is created: a refused ZION_CACHE exits 2
    # here, before the browser probe's subprocesses have written anything
    # either (make_workdir is also the first writer in this function).
    workdir = make_workdir(env)
    ctx = {
        "python": sys.executable,
        "jobs": args.jobs,
        "workdir": workdir,
        "node": node,
        "browser_ok": browser_ok,
        "browser_reason": browser_reason,
        "require_browser": args.require_browser,
        "stub_fail": stub_fail,
        "suite_env": _env({"ZION_CHECK_RUNNING": "1"}),
        "build_env": _env({"ZION_PASSPHRASE": env.get("ZION_PASSPHRASE") or DEFAULT_PASSPHRASE}),
        "plain_dir": "",
        "enc_dir": "",
    }
    print("zion check -- legs: %s" % ", ".join(legs))
    print("workdir: %s" % workdir)
    print("browser gates: %s" % ("available (%s)" % browser_reason if browser_ok else "SKIP -- " + browser_reason))
    started = time.time()
    try:
        results, failed = run_legs(legs, ctx)
    finally:
        if not args.keep_workdir:
            shutil.rmtree(workdir, ignore_errors=True)
    ran = {result.name: result for result in results}
    print("--- summary ---")
    for name in legs:
        result = ran.get(name)
        if result is None:
            print("[%-14s] NOT RUN (stopped earlier)" % name)
        else:
            print(result.line())
    elapsed = time.time() - started
    if failed is not None:
        print("FAIL leg %r (%s) -- %.1fs total. Workdir %s." % (
            failed.name, failed.detail, elapsed, "removed" if not args.keep_workdir else workdir))
        return 1
    skipped = [r.name for r in results if r.status == "skip"]
    suffix = " (skipped: %s)" % ", ".join(skipped) if skipped else ""
    print("PASS all %d legs%s -- %.1fs total." % (len(results), suffix, elapsed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
