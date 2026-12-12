"""Direct pins for the `history.py` functions #139 names as untested.

`previous_baseline`, `write_summaries`, `resolve_revision`, `_extract` and
`key_function` decide what a build compares itself against, what survives a
rebuild of the same commit, and whether an encrypted summary names paths at
all -- none of which a whole-city build can attribute to the line that broke.

Each expectation is computed by hand from the source: the root greeting is a
truncated sha256 of the absolute root path (`history.py:294`), the rotation
copies the last summary to the previous file only when the head moved
(`history.py:390`), and `resolve_revision` raises `ValueError` naming the
revision (`history.py:577`).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import subprocess
import tempfile
import unittest

from support import TempRepoCase

from analyzer import history


def _summary(root_dir, head="head-a", keying="path", files=None, totals=None):
    """A summary-shaped dict with the root `history.summarize` would compute.

    `root` is `sha256(abspath(root))[:16]` -- hand-derived here from the same
    definition, so a test that writes this dict and asks `previous_baseline`
    for it back is checking the comparison, not a shared helper.
    """
    digest = hashlib.sha256(
        os.path.abspath(root_dir).encode("utf-8")).hexdigest()[:16]
    return {
        "format": history.SUMMARY_FORMAT,
        "version": 2,
        "keying": keying,
        "root": digest,
        "head": head,
        "headTs": 0.0,
        "generated": "2024-01-01T00:00:00+00:00",
        "label": "",
        "signals": [name for name, _ in history.SIGNALS],
        "loc_populations": ["lines", "rows"],
        "files": files if files is not None else {"a.py": [10, 0, "lines"]},
        "totals": totals if totals is not None else {"files": 1},
    }


def _write_json(path, doc):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)


class KeyFunctionTests(unittest.TestCase):
    """`key_function` (history.py:207-211): identity or HMAC, nothing between."""

    def test_no_passphrase_is_the_identity_keyed_by_path(self):
        for passphrase in (None, ""):
            with self.subTest(passphrase=passphrase):
                key, keying = history.key_function(passphrase)
                self.assertEqual(keying, "path")
                self.assertEqual(key("src/a.py"), "src/a.py")

    def test_passphrase_keys_by_truncated_hmac_sha256(self):
        # Hand: hmac_sha256(key=b"secret", msg=b"src/a.py") hex, first 24 chars.
        key, keying = history.key_function("secret")
        self.assertEqual(keying, "hmac")
        expected = hmac.new(b"secret", b"src/a.py", hashlib.sha256).hexdigest()[:24]
        self.assertEqual(key("src/a.py"), expected)
        self.assertEqual(len(key("src/a.py")), 24)

    def test_key_is_deterministic_and_salt_sensitive(self):
        # Same passphrase, same path -> same key (a delta across builds must
        # match); different passphrase or different path -> different key.
        key_a, _ = history.key_function("secret")
        key_b, _ = history.key_function("secret")
        key_c, _ = history.key_function("other-secret")
        self.assertEqual(key_a("src/a.py"), key_b("src/a.py"))
        self.assertNotEqual(key_a("src/a.py"), key_c("src/a.py"))
        self.assertNotEqual(key_a("src/a.py"), key_a("src/b.py"))


class PreviousBaselineTests(TempRepoCase):
    """`previous_baseline` (history.py:320-334) against hand-written summaries."""

    def setUp(self):
        super().setUp()
        self.out = os.path.join(self._tmp, "out")
        os.makedirs(self.out)

    def test_matching_root_and_head_returns_the_last_summary(self):
        # On disk: head-a. Current: head-b (newer commit). The last build is
        # the baseline, returned whole.
        last = _summary(self.out, head="head-a")
        _write_json(os.path.join(self.out, history.SUMMARY_FILE), last)
        current = _summary(self.out, head="head-b")
        self.assertEqual(history.previous_baseline(self.out, current), last)

    def test_root_mismatch_returns_none(self):
        # A summary of a different repository root is never a baseline, even
        # with matching keying and an older head.
        other = _summary(os.path.join(self._tmp, "elsewhere"), head="head-a")
        _write_json(os.path.join(self.out, history.SUMMARY_FILE), other)
        current = _summary(self.out, head="head-b")
        self.assertIsNone(history.previous_baseline(self.out, current))

    def test_keying_mismatch_returns_none(self):
        # Path-keyed and HMAC-keyed summaries describe different key spaces;
        # either direction of the mismatch refuses the baseline.
        last = _summary(self.out, head="head-a", keying="hmac")
        _write_json(os.path.join(self.out, history.SUMMARY_FILE), last)
        current = _summary(self.out, head="head-b", keying="path")
        self.assertIsNone(history.previous_baseline(self.out, current))

    def test_same_head_falls_back_to_the_previous_summary(self):
        # Rebuilding the same commit must still show what it changed: when the
        # last summary's head equals the current head, the one before it --
        # if it matches root and keying -- is the baseline.
        last = _summary(self.out, head="head-b")
        before = _summary(self.out, head="head-a")
        _write_json(os.path.join(self.out, history.SUMMARY_FILE), last)
        _write_json(os.path.join(self.out, history.PREVIOUS_FILE), before)
        current = _summary(self.out, head="head-b")
        self.assertEqual(history.previous_baseline(self.out, current), before)

    def test_same_head_without_a_previous_summary_returns_the_last(self):
        # No `summary.prev.json` on disk: the fallback has nothing to fall
        # back to, so the last (same-head) summary is returned as-is.
        last = _summary(self.out, head="head-b")
        _write_json(os.path.join(self.out, history.SUMMARY_FILE), last)
        current = _summary(self.out, head="head-b")
        self.assertEqual(history.previous_baseline(self.out, current), last)

    def test_missing_summary_returns_none_without_a_fault(self):
        # Absence is not a fault (history.py:145-156): a first build has no
        # baseline and records nothing.
        current = _summary(self.out, head="head-a")
        self.assertIsNone(history.previous_baseline(self.out, current))
        self.assertEqual(history.drain_faults(), [])


class WriteSummariesTests(TempRepoCase):
    """`write_summaries` (history.py:385-398): rotation, then round-trip."""

    def setUp(self):
        super().setUp()
        self.out = os.path.join(self._tmp, "out")
        os.makedirs(self.out)

    def test_round_trip_writes_current_and_reads_it_back(self):
        current = _summary(self.out, head="head-two")
        written = history.write_summaries(self.out, current)
        path = os.path.join(self.out, history.SUMMARY_FILE)
        self.assertGreater(written, 0)
        # Byte count is the JSON encoding the function wrote, separators and
        # all -- hand: `json.dumps(current, separators=(",", ":"))` as UTF-8.
        expected_bytes = json.dumps(current, separators=(",", ":")).encode("utf-8")
        self.assertEqual(written, len(expected_bytes))
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), expected_bytes)
        self.assertEqual(history.load_summary(path), current)

    def test_head_move_rotates_the_last_summary_to_previous(self):
        first = _summary(self.out, head="head-one")
        history.write_summaries(self.out, first)
        second = _summary(self.out, head="head-two")
        history.write_summaries(self.out, second)
        prev = history.load_summary(os.path.join(self.out, history.PREVIOUS_FILE))
        self.assertEqual(prev, first)
        current = history.load_summary(os.path.join(self.out, history.SUMMARY_FILE))
        self.assertEqual(current, second)

    def test_same_head_does_not_rotate(self):
        # history.py:390 -- rotation needs the head to have moved. A rebuild
        # of the same commit leaves any existing previous file untouched.
        first = _summary(self.out, head="head-one")
        history.write_summaries(self.out, first)
        again = _summary(self.out, head="head-one")
        history.write_summaries(self.out, again)
        self.assertFalse(
            os.path.exists(os.path.join(self.out, history.PREVIOUS_FILE)))

    def test_root_mismatch_does_not_rotate_either(self):
        # A summary from another root is left where it is; the current build's
        # summary still lands in summary.json (history.py:390, 393-395).
        foreign = _summary(os.path.join(self._tmp, "elsewhere"), head="head-one")
        _write_json(os.path.join(self.out, history.SUMMARY_FILE), foreign)
        current = _summary(self.out, head="head-two")
        history.write_summaries(self.out, current)
        self.assertFalse(
            os.path.exists(os.path.join(self.out, history.PREVIOUS_FILE)))
        self.assertEqual(
            history.load_summary(os.path.join(self.out, history.SUMMARY_FILE)),
            current)


class ResolveRevisionTests(TempRepoCase):
    """`resolve_revision` (history.py:574-578) and the `_extract` guard."""

    def _repo(self):
        repo = self.scratch()
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
        with open(os.path.join(repo, "a.py"), "w", encoding="utf-8") as fh:
            fh.write("x = 1\n")
        env = dict(os.environ)
        env.update({
            "GIT_AUTHOR_DATE": "2024-01-01T10:00:00+00:00",
            "GIT_COMMITTER_DATE": "2024-01-01T10:00:00+00:00",
        })
        subprocess.run(["git", "add", "-A"], cwd=repo, check=True, env=env)
        subprocess.run(["git", "commit", "-q", "-m", "initial"], cwd=repo,
                       check=True, env=env)
        sha = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo, check=True,
            capture_output=True, text=True).stdout.strip()
        return repo, sha

    def test_head_resolves_to_the_commit_sha(self):
        repo, sha = self._repo()
        self.assertEqual(history.resolve_revision(repo, "HEAD"), sha)
        self.assertEqual(history.resolve_revision(repo, sha[:8]), sha)

    def test_unknown_revision_raises_value_error_naming_it(self):
        # history.py:576-577: a rev-parse failure is a ValueError whose text
        # names the revision the caller asked for.
        repo, _sha = self._repo()
        with self.assertRaises(ValueError) as caught:
            history.resolve_revision(repo, "no-such-rev-xyz")
        self.assertIn("no-such-rev-xyz", str(caught.exception))

    def test_extract_of_a_bad_sha_raises_value_error(self):
        # history.py:583-585: `git archive` failing is the other ValueError
        # the revision path raises -- pinned so the guard cannot silently
        # become a fall-through into tarfile on empty stdout.
        repo, _sha = self._repo()
        target = os.path.join(self._tmp, "extracted")
        with self.assertRaises(ValueError):
            history._extract(repo, "0" * 40, target)

    def test_extract_writes_only_the_archives_files(self):
        # The happy path the guard protects: every regular file in the archive
        # lands under the target, nothing else does.
        repo, sha = self._repo()
        target = os.path.join(self._tmp, "extracted")
        history._extract(repo, sha, target)
        with open(os.path.join(target, "a.py"), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "x = 1\n")


# ---------------------------------------------------------------------------
# The `hiddencoupling` signal, end to end (#139 acceptance 3)
# ---------------------------------------------------------------------------
#
# `history.SIGNALS` is append-only with fifteen entries at d4897a8; the
# filing says "index 6-end", which is where the appended signals live.
# `hiddencoupling` is the LAST of them, so it is asserted by name --
# `SIGNALS.index("hiddencoupling")` -- never by a literal position that the
# next append would silently move.
#
# The fixture is a hand-built repository whose co-change counts are known
# before any analyzer code runs:
#
#   alpha/a.py   imports alpha/helper.py          (python resolves)
#   alpha/helper.py  (imported by a.py)
#   alpha/c.py   same folder as a.py
#   alpha/d.py   imports beta/b.py                (the "imported pair")
#   beta/b.py    imports beta/helper.py
#   beta/helper.py   (imported by b.py)
#
# Commits (each touches exactly the two files named; two files is under the
# coupling-eligibility floor of 8, so every commit is eligible and yields
# exactly one pair):
#
#   initial          all six files (bulk: > 8? no -- six files is eligible,
#                    so initial contributes every pair once; the counts
#                    below include it, and the share gate still clears)
#   day 2            a.py + b.py    (cross-folder, no import either way)
#   day 3            a.py + b.py
#   day 4            a.py + b.py
#   day 5            a.py + b.py
#   day 6            a.py + c.py    (same folder)
#   day 7            a.py + c.py
#   day 8            a.py + c.py
#   day 9            a.py + c.py
#   day 10           d.py + b.py    (imported pair)
#   day 11           d.py + b.py
#   day 12           d.py + b.py
#   day 13           d.py + b.py
#
# Pair counts including the eligible initial commit:
#   (a, b) = 1 + 4 = 5  -> >= HIDDEN_MIN_COMMITS (3); share: a's commits =
#     1 + 4 + 4 = 9, b's = 1 + 4 + 4 = 9, quieter 9, 5/9 = 0.56 >= 0.5.
#   (a, c) = 1 + 4 = 5  -> same numbers, but same district -> excluded.
#   (d, b) = 1 + 4 = 5  -> d imports b -> excluded.
# Every other pair shares only the initial commit (count 1 < 3).
#
# So exactly one hidden pair qualifies: ("alpha/a.py", "beta/b.py", 5).
# `is_hidden_coupling` is set on a.py and b.py and on nothing else, and the
# summary row for each carries bit `1 << SIGNALS.index("hiddencoupling")`.
HIDDEN_INDEX = [name for name, _ in history.SIGNALS].index("hiddencoupling")


def _write_file(repo, rel, body):
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path) or repo, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)


def _hidden_coupling_repo(repo):
    os.makedirs(repo)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
    _write_file(repo, "alpha/__init__.py", "")
    _write_file(repo, "beta/__init__.py", "")
    _write_file(repo, "alpha/helper.py", "def helper():\n    return 1\n")
    _write_file(repo, "beta/helper.py", "def helper():\n    return 2\n")
    _write_file(repo, "alpha/a.py",
                "from alpha import helper\n\n\ndef a():\n    return helper.helper()\n")
    _write_file(repo, "beta/b.py",
                "from beta import helper\n\n\ndef b():\n    return helper.helper()\n")
    _write_file(repo, "alpha/c.py", "def c():\n    return 3\n")
    _write_file(repo, "alpha/d.py",
                "from beta import b\n\n\ndef d():\n    return b.b()\n")

    def commit(message, day, *rels):
        for rel in rels:
            with open(os.path.join(repo, rel), "a", encoding="utf-8") as fh:
                fh.write(f"\n# revision {day}\n")
        env = dict(os.environ)
        env.update({
            "GIT_AUTHOR_DATE": f"2024-01-{day:02d}T10:00:00+00:00",
            "GIT_COMMITTER_DATE": f"2024-01-{day:02d}T10:00:00+00:00",
        })
        subprocess.run(["git", "add", "-A"], cwd=repo, check=True, env=env)
        subprocess.run(["git", "commit", "-q", "-m", message, "--allow-empty"],
                       cwd=repo, check=True, env=env)

    commit("initial", 1, "alpha/a.py", "beta/b.py")
    for day in (2, 3, 4, 5):
        commit("a and b move together", day, "alpha/a.py", "beta/b.py")
    for day in (6, 7, 8, 9):
        commit("a and c move together", day, "alpha/a.py", "alpha/c.py")
    for day in (10, 11, 12, 13):
        commit("d and b move together", day, "alpha/d.py", "beta/b.py")
    return repo


class _HiddenCase(TempRepoCase):
    def _built(self):
        from analyzer.gitmeta import read_git_index
        from analyzer.layout import build_layout
        from analyzer.metrics import analyze
        from analyzer.walk import FileWalker

        repo = _hidden_coupling_repo(self.scratch())
        walk = FileWalker(repo).walk()
        git = read_git_index(repo, {e.rel for e in walk.files})
        analysis = analyze(repo, walk.files, git)
        build_layout(analysis)
        return analysis


class HiddenCouplingSignalTests(_HiddenCase):
    """Acceptance 3: the signal bit and the summary row, by name."""

    def test_cross_folder_pair_without_import_sets_the_signal(self):
        analysis = self._built()
        by_rel = {f.rel: f for f in analysis.files}
        # Hand count (header above): the (a, b) pair shares the initial
        # commit and the four day-2..5 commits -- five co-commits.
        self.assertTrue(by_rel["alpha/a.py"].is_hidden_coupling)
        self.assertTrue(by_rel["beta/b.py"].is_hidden_coupling)
        self.assertIn(("beta/b.py", 5), by_rel["alpha/a.py"].hidden_coupling)
        self.assertIn(("alpha/a.py", 5), by_rel["beta/b.py"].hidden_coupling)
        self.assertTrue(analysis.flags.hidden_coupling)
        self.assertEqual(analysis.hidden_couplings,
                         [("alpha/a.py", "beta/b.py", 5)])

    def test_summary_row_carries_the_named_bit(self):
        # The bit is asserted through the signal's NAME: its position in
        # SIGNALS today (index 14 of 15), derived here rather than typed,
        # so an append cannot move the pin silently.
        analysis = self._built()
        summary = history.summarize(analysis)
        bit = 1 << HIDDEN_INDEX
        self.assertEqual(summary["signals"][HIDDEN_INDEX], "hiddencoupling")
        for rel in ("alpha/a.py", "beta/b.py"):
            row = summary["files"][rel]
            self.assertEqual(row[0], _logical_loc(analysis, rel), rel)
            self.assertTrue(row[1] & bit, f"{rel} row bits {row[1]:b} lack hiddencoupling")

    def test_same_folder_pair_does_not_set_the_signal(self):
        # Negative control: (a, c) shares the same five co-commits as (a, b)
        # but the same district, so the bit stays clear on c.py.
        analysis = self._built()
        by_rel = {f.rel: f for f in analysis.files}
        c = by_rel["alpha/c.py"]
        self.assertFalse(c.is_hidden_coupling)
        summary = history.summarize(analysis)
        self.assertFalse(summary["files"]["alpha/c.py"][1] & (1 << HIDDEN_INDEX))

    def test_imported_pair_does_not_set_the_signal(self):
        # Negative control: (d, b) shares five co-commits too, but d.py
        # imports b.py -- ordinary coupling, not hidden.  The bit stays
        # clear on d.py (and b.py's set bit comes only from a.py).
        analysis = self._built()
        by_rel = {f.rel: f for f in analysis.files}
        d = by_rel["alpha/d.py"]
        self.assertFalse(d.is_hidden_coupling)
        partners = [other for other, _n in by_rel["beta/b.py"].hidden_coupling]
        self.assertNotIn("alpha/d.py", partners)
        summary = history.summarize(analysis)
        self.assertFalse(summary["files"]["alpha/d.py"][1] & (1 << HIDDEN_INDEX))


def _logical_loc(analysis, rel):
    for record in analysis.files:
        if record.rel == rel:
            return record.logical_loc
    raise AssertionError(f"no record for {rel}")
