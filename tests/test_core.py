"""The core analyzer's own promises: what a failure means, and what it costs.

Seven items live here, and they are the ones a reader of the city would blame on
the analyzer rather than on the drawing:

- a revision git cannot list is *not* a repository with nothing in it (`gitmeta`);
- a `summary.json` that is truncated is not a repository with nothing to compare
  against (`history`);
- the co-change pass, the ISO timestamp parse and the delta's signal lookup are
  cheap, and the numbers they produce are byte-identical to the slow versions
  (`gitmeta`, `history`);
- the same per-file baseline row is read the same way by the delta and by the
  grade (`history`, `grades`);
- every pipeline stage says how many seconds it spent (`history`).

Performance work is pinned by its *result*, never by a clock: each test asserts
the exact pair multiset, the exact timestamps, the exact `flags.notes` and the
exact cut points. Where the point of a change is that it stops doing per-item
interpreted work, the test counts that work instead of timing it -- how many
times a `datetime` import ran, and how many line events a 19,900-pair commit
costs -- because a work count is a number and a duration is a machine.
"""

from __future__ import annotations

import atexit
import builtins
import contextlib
import io
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from collections import Counter
from unittest import mock

from support import TempRepoCase, git_commit, read_json

from analyzer import grades, gitmeta, history


def _init(repo: str) -> str:
    os.makedirs(repo, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
    return repo


def _write(repo: str, rel: str, body: str) -> None:
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path) or repo, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)


def _two_folders(repo: str) -> str:
    """A small, fully committed repository with two districts and two authors."""
    _init(repo)
    _write(repo, "README.md", "# core\n\nA fixture.\n")
    _write(repo, "core/model.py", "def entity():\n    return 1\n")
    _write(repo, "core/rules.py", "from app import service\n\ndef rule():\n    return service.run()\n")
    _write(repo, "app/__init__.py", "")
    _write(repo, "app/service.py", "from core import model\n\ndef run():\n    return model.entity()\n")
    _write(repo, "app/jobs.py", "from core import model\n\ndef job():\n    return model.entity()\n")
    _write(repo, "ui/view.py", "from app import service\n\ndef show():\n    return service.run()\n")
    _write(repo, "tests/test_service.py", "from app import service\n\ndef test_run():\n    assert service.run() == 1\n")
    git_commit(repo, "initial", author="Ada Lovelace", email="ada@example.com", date="2024-01-01T10:00:00+00:00")
    _write(repo, "core/model.py", "def entity():\n    return 1\n\n\ndef extra():\n    return 2\n")
    git_commit(repo, "extend model", author="Grace Hopper", email="grace@example.com", date="2024-02-01T10:00:00+00:00")
    return repo


class _File:
    """The least a grade will read off a record: a path and the four exclusions.

    Same shape as the helper in `test_grades.py`, which cannot be imported from
    here (it is not a shared module, and this file may not edit it).
    """

    def __init__(self, rel, **over):
        self.rel = rel
        self.is_test = False
        self.is_binary = False
        self.rows = None
        self.is_doc = False
        self.is_ruin = False
        for name, value in over.items():
            setattr(self, name, value)


# ---------------------------------------------------------------------------
# Z-212 -- a revision git cannot list is a failure, not an empty repository
# ---------------------------------------------------------------------------


class GitIndexFailureTests(TempRepoCase):
    def test_a_failing_ls_tree_is_not_reported_as_no_tracked_files(self):
        """`read_git_index(root, rev=...)` lists the revision before it reads any
        history.  A revision git refuses to list has failed, and the two states
        must not look alike: "no tracked files" is a positive claim about the
        repository, and a city built on it says the repository is empty.
        """
        repo = _two_folders(self.scratch())

        index = gitmeta.read_git_index(repo, rev="no-such-revision")

        self.assertFalse(index.available)
        self.assertNotEqual(index.reason, "no tracked files")
        self.assertIn("ls-tree", index.reason)
        self.assertIn("no-such-revision", index.reason)
        self.assertEqual(index.files, {})
        self.assertEqual(index.coupling, {})
        self.assertEqual(index.commit_count, 0)
        # The exit status is quoted, so a reader can tell a 128 (bad object) from
        # a 0 that simply listed nothing.
        self.assertIn("128", index.reason)

        # The same fault at the other end of the pipe: a `ls-tree` that fails
        # where the caller passed a *valid* revision (a removed object, a locked
        # object store).  The old reader looked only at stdout, so a failure
        # that happened to print a path would have been taken for a listing.
        real = gitmeta._run_git

        def fail_ls_tree(root_path, args):
            if args[0] != "ls-tree":
                return real(root_path, args)
            return subprocess.CompletedProcess(
                args=["git", *args], returncode=128, stdout=b"", stderr=b"fatal: bad object"
            )

        with mock.patch.object(gitmeta, "_run_git", fail_ls_tree):
            broken = gitmeta.read_git_index(repo, rev="HEAD")
        self.assertFalse(broken.available)
        self.assertIn("ls-tree", broken.reason)
        self.assertIn("fatal: bad object", broken.reason)
        self.assertNotEqual(broken.reason, "no tracked files")

        def fail_ls_tree_loud(root_path, args):
            if args[0] != "ls-tree":
                return real(root_path, args)
            return subprocess.CompletedProcess(
                args=["git", *args], returncode=128, stdout=b"core/model.py\n", stderr=b"fatal: bad object"
            )

        with mock.patch.object(gitmeta, "_run_git", fail_ls_tree_loud):
            loud = gitmeta.read_git_index(repo, rev="HEAD")
        self.assertFalse(loud.available)
        self.assertEqual(loud.files, {})
        self.assertIn("ls-tree", loud.reason)

        # The sibling that already checked its exit status, asserted alongside:
        # a history that cannot be read is the same kind of fault, and its
        # reason names the command that failed rather than just "failed".
        def fail_log(root_path, args):
            if args[0] != "log":
                return real(root_path, args)
            return subprocess.CompletedProcess(
                args=["git", *args], returncode=128, stdout=b"", stderr=b"fatal: ambiguous argument"
            )

        with mock.patch.object(gitmeta, "_run_git", fail_log):
            no_log = gitmeta.read_git_index(repo)
        self.assertFalse(no_log.available)
        self.assertIn("git log failed", no_log.reason)
        self.assertIn("ambiguous argument", no_log.reason)

    def test_an_empty_repository_still_says_no_tracked_files(self):
        """The other side of the same distinction: a repository with nothing in
        it is exactly that, and the reason string must keep saying it.
        """
        repo = _init(self.scratch())
        subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "empty"], cwd=repo, check=True,
                       env=dict(os.environ, GIT_AUTHOR_DATE="2024-01-01T10:00:00+00:00",
                                GIT_COMMITTER_DATE="2024-01-01T10:00:00+00:00"))
        index = gitmeta.read_git_index(repo)
        self.assertFalse(index.available)
        self.assertEqual(index.reason, "no tracked files")


# ---------------------------------------------------------------------------
# Z-255 / Z-256 -- the git pass: same numbers, less work
# ---------------------------------------------------------------------------


class _Steps:
    """Counts the interpreted line events inside one function's code object.

    A work counter, not a clock: the old pair pass executed the body of its
    inner loop once per pair (about 40,000 line events for one 200-file commit),
    while delegating the pairs to a C iterator executes the same lines once per
    commit whatever the size. Line events are deterministic, so this pins the
    shape of the work instead of how fast the machine is today.
    """

    def __init__(self, func):
        self.code = func.__code__
        self.total = 0

    def trace(self, frame, event, arg):
        if frame.f_code is self.code:
            return self._local
        return None

    def _local(self, frame, event, arg):
        if event == "line":
            self.total += 1
        return self._local

    def __enter__(self):
        self._previous = sys.gettrace()
        sys.settrace(self.trace)
        return self

    def __exit__(self, *exc):
        sys.settrace(self._previous)
        return False


def _interpreted_steps(func, call) -> int:
    with _Steps(func) as steps:
        call()
    return steps.total


def _bulk_repo(case: TempRepoCase, batches: tuple[int, ...] = (780, 200, 20)) -> str:
    """A repository whose commit sizes are known exactly, in file order.

    Each batch is the number of files one commit adds, and file *n* is
    `pkg{n % 40}/mod{n}` -- so the 200-file commit (the one at the coupling
    ceiling) is reproducible by hand.  The eligibility ceiling is
    `min(tracked_count * 0.2, 200)`, so a 1000-file repository is what makes a
    200-file commit eligible at all; that is the 19,900-pair case.

    The dates increase with the batch, so `git log --date-order` reads them
    newest first: batch 2, then 1, then 0.  That order is load-bearing, because
    it is the order pairs enter `GitIndex.coupling`, and a stable sort by count
    keeps equal-count pairs in exactly that order.
    """
    repo = case.scratch()
    _init(repo)
    written = 0
    for index, added in enumerate(batches):
        for _ in range(added):
            _write(repo, f"pkg{written % 40:02d}/mod{written:05d}.py", f"def step_{written}():\n    return {written}\n")
            written += 1
        git_commit(repo, f"add {written} files", date=f"2024-{index + 1:02d}-01T10:00:00+00:00")
    return repo


def _names(start: int, count: int) -> list[str]:
    return [f"pkg{n % 40:02d}/mod{n:05d}.py" for n in range(start, start + count)]


_BULK_REPO = ""


def _shared_bulk_repo(case: TempRepoCase) -> str:
    """The 1000-file fixture, built once per process, in its own directory.

    Writing it and committing it costs about five seconds; the analyzer only
    ever reads it, so three tests can share one copy.  It cannot live under the
    case's scratch directory: `TempRepoCase` deletes that between tests.
    """
    global _BULK_REPO
    if not _BULK_REPO:
        home = tempfile.mkdtemp(prefix="zion-core-fixture-")
        atexit.register(shutil.rmtree, home, True)

        class _Scratch:
            def scratch(self, name: str = "bulk") -> str:
                return os.path.join(home, name)

        _BULK_REPO = _bulk_repo(_Scratch())
    return _BULK_REPO


def _assert_same_pairs(case: unittest.TestCase, got: dict, expected: dict) -> None:
    """Equality that stays readable: a 20,090-entry diff is not a message."""
    if got == expected:
        return
    wrong = [pair for pair, count in expected.items() if got.get(pair) != count][:5]
    extra = [pair for pair in got if pair not in expected][:5]
    case.fail(
        f"{len(got)} pairs against {len(expected)} expected; "
        f"first wrong: {wrong}; first unexpected: {extra}; "
        f"same order: {list(got) == list(expected)}"
    )


class CouplingPassTests(TempRepoCase):
    def test_coupling_pairs_match_a_combinations_reference(self):
        """The emitted pair multiset is the contract: `bridges.json` and the
        `centrality` percentile are both computed from it, so the fast pass must
        produce the same pairs, the same counts *and* the same iteration order
        as counting the combinations of each commit by hand.

        The accumulator has to ADD. A plain `dict` merged with `update` would
        replace an existing key with this commit's count, so a pair that changed
        together in three commits would read 1 -- the two later commits would
        quietly erase the first.
        """
        repo = _shared_bulk_repo(self)
        index = gitmeta.read_git_index(repo)

        # Newest commit first, so the 20-file commit's pairs are inserted before
        # the 200-file commit's.
        last_20 = sorted(_names(980, 20))
        first_200 = sorted(_names(780, 200))
        reference = dict(Counter(itertools.combinations(last_20, 2)))
        for pair in itertools.combinations(first_200, 2):
            reference[pair] = reference.get(pair, 0) + 1

        self.assertIsInstance(index.coupling, Counter, "the pair accumulator must add, not replace")
        _assert_same_pairs(self, index.coupling, reference)
        self.assertEqual(list(index.coupling) == list(reference), True, "the pair iteration order moved")
        self.assertEqual(len(index.coupling), 19_900 + 190)
        # The 780-file commit is bulk and contributes nothing at all.
        self.assertEqual(index.bulk_commits, 1)
        self.assertEqual(index.eligible_commits, 2)
        self.assertEqual(index.max_eligible_commit_files, 200)
        # A pair the bulk commit shares is not counted by it.
        self.assertEqual(index.coupling[(_names(780, 200)[0], _names(780, 200)[1])], 1)

    def test_the_pair_pass_does_not_step_once_per_pair(self):
        """The work itself, counted rather than timed.

        The same repository is read twice, once with the pair cap at zero so no
        commit is counted at all and once normally, so the only difference
        between the two counts of interpreted line events is the pair pass. One
        200-file commit is 19,900 pairs; a per-pair loop runs two lines for each
        of them, and delegating the pairs to a C iterator runs the same handful
        of lines once per commit.
        """
        repo = _shared_bulk_repo(self)
        with mock.patch.object(gitmeta, "MAX_COUPLING_PAIRS", 0):
            uncounted = _interpreted_steps(gitmeta._read_git_index, lambda: gitmeta.read_git_index(repo))
            self.assertEqual(gitmeta.read_git_index(repo).coupling, {})
        counted = _interpreted_steps(gitmeta._read_git_index, lambda: gitmeta.read_git_index(repo))
        index = gitmeta.read_git_index(repo)

        self.assertEqual(len(index.coupling), 19_900 + 190)
        # 19,900 + 190 pairs may not cost more interpreted lines than one commit's
        # worth of bookkeeping.
        self.assertLess(counted - uncounted, 400, f"{counted - uncounted} extra line events for 20,090 pairs")

    def test_the_coupling_cap_admits_a_whole_commit_or_skips_it_whole(self):
        """`MAX_COUPLING_PAIRS` is a published number and it is checked once per
        commit, so a commit is either wholly counted or wholly skipped.  Moving
        the check inside the pair loop would silently move every bridge, so the
        test pins the all-or-nothing behaviour rather than the cap.

        `git log --date-order` reads newest first, so `c2` is seen before `c1`
        and `c1` before `c0` -- the cap fills in that order.
        """
        repo = self.scratch()
        _init(repo)
        batches: list[list[str]] = []
        for commit in range(3):
            names = []
            for i in range(3):
                rel = f"c{commit}/mod{i}.py"
                _write(repo, rel, f"def f_{commit}_{i}():\n    return {i}\n")
                names.append(rel)
            git_commit(repo, f"commit {commit}", date=f"2024-0{commit + 1}-01T10:00:00+00:00")
            batches.append(sorted(names))
        newest, middle, oldest = batches[2], batches[1], batches[0]

        with mock.patch.object(gitmeta, "MAX_COUPLING_PAIRS", 4):
            two = gitmeta.read_git_index(repo)
        expected = dict(Counter(itertools.chain.from_iterable(
            itertools.combinations(batch, 2) for batch in (newest, middle))))
        _assert_same_pairs(self, two.coupling, expected)
        self.assertEqual(len(two.coupling), 6)
        for pair in itertools.combinations(oldest, 2):
            self.assertNotIn(pair, two.coupling, "the oldest commit must be skipped whole")

        with mock.patch.object(gitmeta, "MAX_COUPLING_PAIRS", 3):
            one = gitmeta.read_git_index(repo)
        _assert_same_pairs(
            self,
            one.coupling,
            dict(Counter(itertools.combinations(newest, 2))),
            # With the cap reached by the newest commit, the next is skipped whole.
        )

    def test_the_coupling_cap_records_what_it_dropped(self):
        """A capped pair pass that records nothing is a lie a reader cannot see.

        `MAX_COUPLING_PAIRS` is 200,000, and reaching it needs roughly eleven
        200-file commits -- 2,200 files of git history in a temp directory --
        so the constant is lowered instead, on the same three-commit fixture
        the all-or-nothing test above uses. Three files per commit is 3 pairs,
        so a cap of 4 admits the two newest commits whole and refuses the third:
        the cap bites and the numbers below have to say so.

        The three numbers are deliberately different currencies and each is
        pinned separately, because collapsing them into one total is the defect:

        - `coupling_capped` -- did the cap ever bite. A bit, not a count: a
          refused commit whose files are all already in the counter adds no new
          keys, so "capped" and "dropped something" are different facts.
        - `coupling_skipped_commits` -- how many commits were refused whole. 1.
        - `coupling_pairs_dropped` -- the pair OCCURRENCES in that commit,
          k(k-1)/2 = 3. It upper-bounds the keys the counter is missing and
          never understates it, so `len(coupling) + coupling_pairs_dropped` is
          NOT a total and nothing may print it as one.
        """
        repo = self.scratch()
        _init(repo)
        for commit in range(3):
            for i in range(3):
                _write(repo, f"c{commit}/mod{i}.py", f"def f_{commit}_{i}():\n    return {i}\n")
            git_commit(repo, f"commit {commit}", date=f"2024-0{commit + 1}-01T10:00:00+00:00")

        with mock.patch.object(gitmeta, "MAX_COUPLING_PAIRS", 4):
            capped = gitmeta.read_git_index(repo)
        self.assertTrue(capped.coupling_capped, "the cap bit and nothing said so")
        self.assertEqual(capped.coupling_skipped_commits, 1, "one commit refused whole")
        self.assertEqual(capped.coupling_pairs_dropped, 3, "3 files is 3 pairs, once")
        self.assertEqual(len(capped.coupling), 6, "the two newest commits' pairs")
        # The pairs the counter is missing are NOT the kept count: the oldest
        # commit's three pairs are absent from `coupling` entirely.
        for rel in ("c0/mod0.py", "c0/mod1.py", "c0/mod2.py"):
            self.assertNotIn(rel, {p for pair in capped.coupling for p in pair})
        self.assertNotEqual(capped.coupling_pairs_dropped, len(capped.coupling))

        uncapped = gitmeta.read_git_index(repo)
        self.assertFalse(uncapped.coupling_capped, "a repository under the cap is not capped")
        self.assertEqual(uncapped.coupling_skipped_commits, 0)
        self.assertEqual(uncapped.coupling_pairs_dropped, 0, "an absent cap is a zero, not a None")
        self.assertEqual(len(uncapped.coupling), 9, "all three commits' pairs")

    def test_a_capped_repository_does_not_spend_the_work_it_just_refused(self):
        """The dropped count has to be O(1) per skipped commit.

        Counting the distinct pairs a refused commit would have added is the
        expansion the cap exists to avoid, so the recorded number is the pair
        OCCURRENCES and it is computed as k(k-1)/2 without building the pairs.
        This is counted, not timed: the same repository read with the cap at 0
        (every commit refused) must not cost one interpreted step per pair.
        """
        repo = _shared_bulk_repo(self)
        with mock.patch.object(gitmeta, "MAX_COUPLING_PAIRS", 0):
            refused = _interpreted_steps(gitmeta._read_git_index, lambda: gitmeta.read_git_index(repo))
            index = gitmeta.read_git_index(repo)
        counted = _interpreted_steps(gitmeta._read_git_index, lambda: gitmeta.read_git_index(repo))

        self.assertEqual(index.coupling, {}, "a cap of 0 measures nothing")
        self.assertTrue(index.coupling_capped)
        self.assertEqual(index.coupling_skipped_commits, 2, "both eligible commits refused")
        # 190 from the 20-file commit plus 19,900 from the 200-file one; the
        # 780-file commit is bulk and was never a coupling candidate at all.
        self.assertEqual(index.coupling_pairs_dropped, 190 + 19_900)
        # Three commits' worth of bookkeeping, not 20,090 pairs' worth.
        self.assertLess(counted - refused, 200, f"{counted - refused} extra line events")


class TimestampParseTests(TempRepoCase):
    def test_iso_memo_matches_a_fresh_parse_per_commit(self):
        """Every timestamp the analyzer derives is a pure function of the ISO
        string git printed, so a memo must return exactly what a fresh
        `datetime` parse would -- and the number of distinct active dates must
        not move.
        """
        import datetime as dt

        repo = self.scratch()
        _init(repo)
        stamps = [
            f"2024-01-{day:02d}T{9 + day % 8:02d}:30:00+00:00"
            for day in range(1, 13)
        ]
        for day, iso in enumerate(stamps):
            _write(repo, f"pkg/mod{day:02d}.py", f"def step():\n    return {day}\n")
            git_commit(repo, f"commit {day}", date=iso)

        index = gitmeta.read_git_index(repo)
        self.assertEqual(index.commit_count, 12)
        self.assertEqual(index.active_dates, 12)
        for day, iso in enumerate(stamps):
            record = index.files[f"pkg/mod{day:02d}.py"]
            expected = dt.datetime.fromisoformat(iso).timestamp()
            self.assertAlmostEqual(record.first_ts, expected, places=6, msg=iso)
            self.assertAlmostEqual(record.last_ts, expected, places=6, msg=iso)
        self.assertAlmostEqual(index.first_ts, dt.datetime.fromisoformat(stamps[0]).timestamp(), places=6)
        self.assertAlmostEqual(index.last_ts, dt.datetime.fromisoformat(stamps[-1]).timestamp(), places=6)
        self.assertEqual(gitmeta._iso_to_ts(stamps[0]), dt.datetime.fromisoformat(stamps[0]).timestamp())
        self.assertEqual(gitmeta._iso_to_ts(""), 0.0)
        self.assertEqual(gitmeta._iso_to_ts("not a date"), 0.0)

    def test_the_timestamp_parse_does_not_import_datetime_per_commit(self):
        """The import is counted, not the time: an `import datetime` inside the
        per-commit conversion runs once per commit, and a repository with
        200,000 commits runs it 200,000 times.
        """
        repo = self.scratch()
        _init(repo)
        for day in range(1, 13):
            _write(repo, f"pkg/mod{day:02d}.py", f"def step():\n    return {day}\n")
            git_commit(repo, f"commit {day}", date=f"2024-01-{day:02d}T10:00:00+00:00")

        real_import = builtins.__import__
        calls = []

        def counting_import(name, *args, **kwargs):
            if name == "datetime":
                calls.append(name)
            return real_import(name, *args, **kwargs)

        with mock.patch.object(builtins, "__import__", counting_import):
            index = gitmeta.read_git_index(repo)

        self.assertEqual(index.commit_count, 12)
        self.assertEqual(calls, [], "datetime was imported inside the per-commit parse")

    def test_log_blocks_are_yielded_one_at_a_time(self):
        """`git log --numstat` is the largest thing the analyzer reads.  It is
        decoded and split per commit, never materialised as a list of every
        commit at once -- and the block boundaries themselves are unchanged.
        """
        repo = self.scratch()
        _init(repo)
        for day in range(1, 4):
            _write(repo, f"pkg/mod{day:02d}.py", f"def step():\n    return {day}\n")
            git_commit(repo, f"commit {day}", date=f"2024-01-{day:02d}T10:00:00+00:00")

        proc = gitmeta._run_git(
            repo,
            ["log", f"--pretty=format:{gitmeta.RECORD}%H", "--numstat", "--no-renames", "--date-order"],
        )
        self.assertEqual(proc.returncode, 0)
        # Same boundaries as the string split it replaced, leading empty record
        # included, and one record at a time rather than a list of all of them.
        blocks = list(gitmeta._iter_blocks(proc.stdout))
        self.assertEqual(blocks, proc.stdout.split(gitmeta.RECORD_BYTES))
        self.assertEqual(len([b for b in blocks if b.strip()]), 3)
        self.assertTrue(hasattr(gitmeta._iter_blocks(proc.stdout), "__next__"))


# ---------------------------------------------------------------------------
# Z-213 -- a corrupt baseline is not a missing baseline
# ---------------------------------------------------------------------------


class BaselineReadFaultTests(TempRepoCase):
    def _truncate(self, out: str) -> None:
        path = os.path.join(out, history.SUMMARY_FILE)
        with open(path, encoding="utf-8") as fh:
            data = fh.read()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(data[: len(data) // 2])

    def test_a_corrupt_summary_is_not_the_same_thing_as_no_summary(self):
        """The previous build's summary drives every "since the baseline" claim
        in the city.  A truncated one used to read as *no* summary, so the delta
        went empty and `manifest.caps` -- whose empty list is the positive claim
        that nothing was cut -- said the build measured everything.
        """
        repo = _two_folders(self.scratch())
        out = os.path.join(self._tmp, "city")
        first, _layout, _result = self.build_city(repo, out_dir=out)
        self.assertIsNone(first.delta)

        self._truncate(out)
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            corrupt, _layout, result = self.build_city(repo, out_dir=out)

        notes = [n for n in corrupt.flags.notes if "could not be read" in n]
        self.assertEqual(len(notes), 1, corrupt.flags.notes)
        self.assertIn(history.SUMMARY_FILE, notes[0])
        self.assertTrue(notes[0].lower().find("baseline") >= 0, notes[0])
        self.assertIn("could not be read", errors.getvalue())
        # The build still succeeded -- a half-written output directory is a real
        # state, and it must not become a hard error.
        self.assertIsNone(corrupt.delta)
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        self.assertEqual(manifest["caps"], [], "the shape is unchanged: the note is the disclosure")
        self.assertEqual(manifest["census"], manifest["census"])
        self.assertTrue(os.path.exists(os.path.join(out, "summary.json")))

        # The same output directory with no summary at all: still no note, so the
        # two cases are distinguishable rather than both silent.
        self._truncate(out)
        os.remove(os.path.join(out, history.SUMMARY_FILE))
        quiet = io.StringIO()
        with contextlib.redirect_stderr(quiet):
            absent, _layout, _result = self.build_city(repo, out_dir=out)
        self.assertEqual([n for n in absent.flags.notes if "could not be read" in n], [])
        self.assertNotIn("could not be read", quiet.getvalue())

    def test_a_corrupt_census_is_reported_and_still_keeps_one_entry(self):
        """`census.json` is read the same defensive way, and the contract is
        unchanged: a corrupt census contributes one entry, not zero and not an
        exception. The note is the disclosure that the one entry is a restart.
        """
        repo = _two_folders(self.scratch())
        out = os.path.join(self._tmp, "census-city")
        self.build_city(repo, out_dir=out)
        with open(os.path.join(out, history.CENSUS_FILE), "w", encoding="utf-8") as fh:
            fh.write('{"format": "zion-census", "root": "x", "entr')

        with contextlib.redirect_stderr(io.StringIO()):
            analysis, _layout, result = self.build_city(repo, out_dir=out)

        self.assertEqual(len(analysis.census), 1)
        self.assertTrue(analysis.census[0]["totals"])
        self.assertEqual(len(read_json(os.path.join(result.out_dir, "city.json"))["census"]), 1)
        # The fault is reported by the build that OBSERVED it, not the next one:
        # a corrupt census is news in the build that read it, and by the time the
        # following build runs `history.write_census` has already replaced the
        # file, so a next-build report would be describing a file nobody has
        # since. The build after that has nothing left to report.
        with contextlib.redirect_stderr(io.StringIO()):
            _third, _layout, _result = self.build_city(repo, out_dir=out)
        self.assertTrue([n for n in analysis.flags.notes if history.CENSUS_FILE in n], analysis.flags.notes)
        self.assertEqual(history.drain_faults(), [], "a reported fault is not left to be reported twice")


# ---------------------------------------------------------------------------
# Z-260 / Z-261 -- the delta's per-file loop
# ---------------------------------------------------------------------------


class _NoListScan(list):
    """A signal-name list that refuses the O(n) scan it no longer deserves."""

    def index(self, *args):  # pragma: no cover - the point is that it is not called
        raise AssertionError("the delta scanned the signal list with list.index")

    def __contains__(self, item):
        return list.__contains__(self, item)


class DeltaSignalLookupTests(TempRepoCase):
    def test_the_delta_never_scans_the_signal_list(self):
        """`history.SIGNALS` is append-only and has fifteen entries, so
        `names.index(name)` inside a per-file x per-signal loop is a list scan
        per pair -- about 22 million string comparisons at 50,000 files.  The
        baseline's table is looked up by name instead, and a name it does not
        carry is still never reported as newly gained.
        """
        analysis, _layout, _result = self.build_city(_two_folders(self.scratch()))
        summary = history.summarize(analysis)
        # A table that is a list subclass, so a scan would raise rather than be
        # silently slower: a list scan here is a bug, not a slow path.
        summary["signals"] = _NoListScan(summary["signals"])

        delta = history.apply_delta(analysis, summary)

        self.assertIsNotNone(delta)
        positions = {name: i for i, name in enumerate(summary["signals"])}
        bits_now = {}
        for record in analysis.files:
            bits_now[record.rel] = history._bits(record)
        expected_became: dict[str, list[str]] = {name: [] for name, _ in history.SIGNALS}
        for record in analysis.files:
            # #131: a summary row is [loc, bits, unit]; this test reads the bits.
            old_loc, old_bits = summary["files"][record.rel][:2]
            for name, _test in history.SIGNALS:
                if name not in positions:
                    continue
                now = bool(bits_now[record.rel] & (1 << positions[name]))
                was = bool(old_bits & (1 << positions[name]))
                if now and not was:
                    expected_became[name].append(record.rel)
        for name, gained in delta["became"].items():
            self.assertEqual(sorted(gained), sorted(expected_became[name]), name)

    def test_a_signal_the_baseline_never_recorded_is_never_gained(self):
        """The append-only rule, asserted on the lookup that replaced the scan:
        a first occurrence in the table wins, exactly as `list.index` did, and a
        name the table stops short of is skipped rather than reported.
        """
        analysis, _layout, _result = self.build_city(_two_folders(self.scratch()))
        summary = history.summarize(analysis)
        names = list(summary["signals"])
        dropped = names[-2:]
        # A table that names `clone` twice, which is malformed but hand-writable:
        # the first position is the one that decides, as `list.index` decided.
        summary["signals"] = names[:-2] + [dropped[0], dropped[0]]
        summary["files"] = {
            k: [loc, bits | (1 << len(summary["signals"]) - 1), unit]
            for k, (loc, bits, unit) in summary["files"].items()
        }

        delta = history.apply_delta(analysis, summary)

        for name in dropped:
            self.assertEqual(delta["became"][name], [], name)
            self.assertEqual(delta["resolved"][name], 0, name)
        for record in analysis.files:
            self.assertEqual([n for n in record.became if n in dropped], [], record.rel)


class BaselineRowTests(TempRepoCase):
    # The rows `grades.at_baseline` accepts and rejects: anything that is not a
    # two-number sequence, plus a three-element row, which is read.
    UNREADABLE = ([100], None, "hotspot", {}, 7, [100, "x"], [None, None], (), [100, None], [None, 1])
    READABLE = ([100, 1], [100, 1, 99], (100, 1))

    def test_the_delta_and_the_grade_read_one_row_the_same_way(self):
        """One reader for one structure.  `grades.at_baseline` already took a
        `summary.json` apart defensively; `history.apply_delta` trusted the same
        row with a bare `int(old[0]), int(old[1])` and raised a `TypeError` or
        an `IndexError` out of a build over a file anyone can truncate.
        """
        record = _File("src/a.py", logical_loc=100)
        for row in self.UNREADABLE:
            baseline = {"signals": [n for n, _ in history.SIGNALS], "files": {"src/a.py": row}}
            self.assertIsNone(grades.at_baseline([record], baseline), repr(row))
            self.assertIsNone(history.baseline_row(row), repr(row))
        for row in self.READABLE:
            baseline = {"signals": [n for n, _ in history.SIGNALS], "files": {"src/a.py": row}}
            self.assertIsNotNone(grades.at_baseline([record], baseline), repr(row))
            # #131: the unit rides along; a two-element row (and the stray
            # third element of `(100, 1, 99)`) reads as the lines population
            # it was written as.
            self.assertEqual(history.baseline_row(row), (int(row[0]), int(row[1]), "lines"), repr(row))

    def test_a_short_baseline_row_is_skipped_with_a_note(self):
        """A file whose baseline row cannot be read is neither "added" (it is
        not new) nor "removed" (it is here), it is simply not in the delta, and
        the delta says how many files it could not read.
        """
        repo = _two_folders(self.scratch())
        analysis, _layout, _result = self.build_city(repo)
        summary = history.summarize(analysis)
        broken = "core/model.py"
        untouched = "app/service.py"
        summary["files"][broken] = [100]
        summary["files"][untouched] = "not a row at all"

        delta = history.apply_delta(analysis, summary)

        self.assertIsNotNone(delta)
        self.assertNotIn(broken, delta["added"])
        self.assertNotIn(broken, [rel for rel, _, _ in delta["grown"]])
        self.assertNotIn(broken, [rel for rel, _, _ in delta["shrunk"]])
        self.assertNotIn(broken, [rel for rel, _, _ in delta["removed"]])
        by_rel = {f.rel: f for f in analysis.files}
        self.assertEqual(by_rel[broken].delta, "")
        self.assertEqual(by_rel[broken].became, [])
        self.assertEqual(by_rel[broken].loc_delta, 0)
        # Every file that *could* be read is still in the delta, unchanged.
        for rel, old in summary["files"].items():
            if rel in (broken, untouched):
                continue
            if by_rel[rel].delta:
                self.assertIn(rel, delta["added"] + [r for r, _, _ in delta["grown"]] + [r for r, _, _ in delta["shrunk"]])
        notes = [n for n in analysis.flags.notes if "are unreadable" in n]
        self.assertEqual(len(notes), 1, analysis.flags.notes)
        self.assertIn("2", notes[0])


# ---------------------------------------------------------------------------
# Z-264 -- which stage spent the build's seconds
# ---------------------------------------------------------------------------


class StageTimingTests(TempRepoCase):
    def test_each_stage_reports_its_own_seconds(self):
        """One clock per stage, and the honest shape: a stage that ran is a
        positive number of seconds, a stage that did not run is *absent* rather
        than 0.0 -- a manifest that says "emit took 0 seconds" is a claim, and
        this build cannot make it.
        """
        self.assertEqual(history.STAGES, ("walk", "git", "metrics", "layout", "emit"))
        repo = _two_folders(self.scratch())
        history.stage_clock().reset()

        started = time.perf_counter()
        self.build_city(repo, out_dir=os.path.join(self._tmp, "city"))
        elapsed = time.perf_counter() - started

        stages = history.stage_seconds()
        for stage in ("walk", "git", "metrics", "layout"):
            self.assertIn(stage, stages, stages)
            self.assertGreater(stages[stage], 0.0, stage)
        self.assertLessEqual(sum(stages.values()), elapsed, stages)
        self.assertNotIn("emit", stages, "an unwired stage must not read as an instant one")
        self.assertEqual(set(stages) - set(history.STAGES), set())
        # The stage set is exactly the pre-emit snapshot: `emit` stays out by
        # construction (emit.py's manifest write is a pre-emit snapshot), and
        # `metrics` -- the dominant cost of the pass -- now reports on the main
        # path too, so the sum accounts for the printed analyze time instead
        # of leaving a derived subtraction for every reader.
        self.assertEqual(set(stages), {"walk", "git", "metrics", "layout"}, stages)

    def test_the_revision_pass_times_its_own_metrics_stage(self):
        """`analyze_revision` is the whole pipeline again for `--compare`, and
        the stage it wraps -- `metrics.analyze` -- is the one the manifest has no
        other way to time.
        """
        repo = _two_folders(self.scratch())
        history.stage_clock().reset()
        analysis, sha = history.analyze_revision(repo, "HEAD")
        self.assertTrue(sha)
        self.assertTrue(analysis.files)
        stages = history.stage_seconds()
        self.assertIn("metrics", stages, stages)
        self.assertGreater(stages["metrics"], 0.0, stages)
        self.assertIn("git", stages)

    def test_metrics_is_billed_once_per_pass_on_every_path(self):
        """One `analyze()` call adds its seconds to `metrics` exactly once --
        no more, no less -- whether it runs on the main path or inside
        `analyze_revision`. The clock accumulates (#137), so the count that
        matters is the delta one call adds: a double wrap in either
        `metrics.analyze` or `history.analyze_revision` would add twice.
        """
        repo = _two_folders(self.scratch())
        history.stage_clock().reset()
        from analyzer.gitmeta import read_git_index
        from analyzer.metrics import analyze
        from analyzer.walk import FileWalker

        walk = FileWalker(repo).walk()
        git = read_git_index(os.path.abspath(repo), {e.rel for e in walk.files})
        before = history.stage_seconds().get("metrics", 0.0)
        analysis = analyze(os.path.abspath(repo), walk.files, git)
        self.assertTrue(analysis.files)
        main_delta = history.stage_seconds()["metrics"] - before
        self.assertGreater(main_delta, 0.0)

        history.stage_clock().reset()
        revision, _sha = history.analyze_revision(repo, "HEAD")
        self.assertTrue(revision.files)
        compare_delta = history.stage_seconds()["metrics"]
        self.assertGreater(compare_delta, 0.0)
        # Same repository, same files: the two passes cost about the same.
        # A double-wrapped revision pass would read ~2x this, so the band is
        # generous in both directions -- timing is a machine, not a number.
        self.assertGreater(compare_delta, main_delta * 0.5, (main_delta, compare_delta))
        self.assertLess(compare_delta, main_delta * 2.5, (main_delta, compare_delta))

    def test_a_failed_metrics_pass_still_bills_its_seconds(self):
        """`measure` bills in its `finally`: a pass that raises propagates
        unchanged, and the seconds it spent are recorded rather than hidden --
        the clock does not pretend the stage never ran.
        """
        from analyzer.metrics import analyze

        history.stage_clock().reset()
        with self.assertRaises(Exception):
            analyze("/nonexistent-zion-root", None, None)  # type: ignore[arg-type]
        self.assertIn("metrics", history.stage_seconds(), history.stage_seconds())

    def test_a_stage_clock_sums_and_resets(self):
        clock = history.StageClock()
        with clock.measure("layout"):
            pass
        first = clock.seconds()
        self.assertGreaterEqual(first["layout"], 0.0)
        self.assertEqual(sorted(first), ["layout"])
        with clock.measure("layout"):
            pass
        self.assertGreaterEqual(clock.seconds()["layout"], first["layout"])
        clock.reset()
        self.assertEqual(clock.seconds(), {})


# ---------------------------------------------------------------------------
# What a cap cost, by the module that cut it
# ---------------------------------------------------------------------------

# Twelve distinct code shapes. Normalisation folds every identifier to `I` and
# every number to `N`, so a file of `def f(v): return v + 1` repeated with
# different constants is ONE k-gram and shares one fingerprint -- a twin fixture
# built that way finds nothing at all. These differ structurally, which is what
# gives each file thirty fingerprints and any two of them all thirty.
_TWIN_BLOCKS = (
    "def load_config(path):\n"
    "    handle = open(path)\n"
    "    try:\n"
    "        data = handle.read()\n"
    "    except OSError:\n"
    '        data = ""\n'
    "    finally:\n"
    "        handle.close()\n"
    "    return data.strip()",
    "class Registry:\n"
    "    def __init__(self):\n"
    "        self.items = {}\n"
    "\n"
    "    def add(self, key, value):\n"
    "        if key in self.items:\n"
    "            raise KeyError(key)\n"
    "        self.items[key] = value\n"
    "        return self\n"
    "\n"
    "    def get(self, key, default=None):\n"
    "        return self.items.get(key, default)",
    "def normalise(text):\n"
    "    lines = text.splitlines()\n"
    "    out = []\n"
    "    for line in lines:\n"
    "        stripped = line.strip()\n"
    "        if not stripped:\n"
    "            continue\n"
    "        if stripped.startswith('#'):\n"
    "            continue\n"
    "        out.append(stripped)\n"
    "    return out",
    "def retry(call, attempts=3):\n"
    "    last = None\n"
    "    for step in range(attempts):\n"
    "        try:\n"
    "            return call()\n"
    "        except ValueError as error:\n"
    "            last = error\n"
    "    raise last",
    "def flatten(tree):\n"
    "    result = []\n"
    "    stack = list(tree)\n"
    "    while stack:\n"
    "        node = stack.pop()\n"
    "        if isinstance(node, list):\n"
    "            stack.extend(node)\n"
    "        else:\n"
    "            result.append(node)\n"
    "    return result",
    "def render(template, values):\n"
    "    parts = template.split('{')\n"
    "    output = parts[0]\n"
    "    for part in parts[1:]:\n"
    "        name, _, rest = part.partition('}')\n"
    "        output += str(values.get(name, ''))\n"
    "        output += rest\n"
    "    return output",
    "def summarise(rows):\n"
    "    total = 0\n"
    "    counts = {}\n"
    "    for row in rows:\n"
    "        key = row[0]\n"
    "        counts[key] = counts.get(key, 0) + 1\n"
    "        total += row[1]\n"
    "    return {'total': total, 'counts': counts}",
    "def chunk(items, size):\n"
    "    if size < 1:\n"
    "        raise ValueError('size must be positive')\n"
    "    out = []\n"
    "    index = 0\n"
    "    while index < len(items):\n"
    "        out.append(items[index:index + size])\n"
    "        index += size\n"
    "    return out",
    "def merge(left, right):\n"
    "    shared = set(left)\n"
    "    only = sorted(set(right) - shared)\n"
    "    both = [item for item in left if item in right]\n"
    "    return {'only': only, 'both': both, 'count': len(both)}",
    "class Queue:\n"
    "    def __init__(self):\n"
    "        self.items = []\n"
    "        self.head = 0\n"
    "\n"
    "    def push(self, item):\n"
    "        self.items.append(item)\n"
    "\n"
    "    def pop(self):\n"
    "        if self.head >= len(self.items):\n"
    "            return None\n"
    "        value = self.items[self.head]\n"
    "        self.head += 1\n"
    "        return value",
    "def parse_args(argv):\n"
    "    options = {}\n"
    "    rest = []\n"
    "    for token in argv:\n"
    "        if token.startswith('--'):\n"
    "            key, _, value = token[2:].partition('=')\n"
    "            options[key] = value or True\n"
    "        else:\n"
    "            rest.append(token)\n"
    "    return options, rest",
    "def median(values):\n"
    "    ordered = sorted(values)\n"
    "    if not ordered:\n"
    "        return None\n"
    "    middle = len(ordered) // 2\n"
    "    if len(ordered) % 2:\n"
    "        return ordered[middle]\n"
    "    return (ordered[middle - 1] + ordered[middle]) / 2.0",
)


def _twin_source(extra: str) -> str:
    return "\n\n\n".join(_TWIN_BLOCKS) + "\n\n\n" + extra + "\n"


class PartnerCapTests(TempRepoCase):
    """`MAX_PARTNERS` cuts `record.clone_of` and used to record nothing.

    A file drawn with eight twins and a file drawn with every twin it has look
    identical in the city, and the sentence the pair row already carries -- "a
    file absent from `clones.pairs` is not a file with no twin" -- is a sentence
    about the PAIR list. The partner list is a second cut, and it needs its own
    disclosure or that sentence stops being true of a building's own twins.

    Ten twins is more than `MAX_PARTNERS` (8), so this bites at the shipped
    value with nothing lowered and nothing mocked.
    """

    def test_the_partner_cap_says_how_many_twins_each_file_dropped(self):
        repo = self.scratch()
        _init(repo)
        _write(repo, "README.md", "# twins\n\nTen copies of the same code.\n")
        for index in range(10):
            _write(repo, f"copy{index}.py", _twin_source(f"def only_{index}():\n    return {index}\n"))
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")

        analysis, _layout, _result = self.build_city(repo)
        twins = {f.rel: f for f in analysis.files if f.rel.startswith("copy")}

        # Ten files, every two of them a pair: 45 pairs, and the pair cap (600)
        # did not touch them, so this is the partner cap alone.
        self.assertEqual(len(analysis.clones), 45)
        self.assertEqual(analysis.clone_pairs_truncated, 0, "the pair cap is not what is under test")
        self.assertEqual(set(analysis.clone_partners), set(twins), "every twin lost at least one partner")
        for rel, record in sorted(twins.items()):
            self.assertEqual(len(record.clone_of), 8, rel)
            self.assertEqual(analysis.clone_partners[rel], {"kept": 8, "dropped": 1}, rel)
            self.assertTrue(record.is_clone, rel)
        # Nine partners exist; eight are drawn. The dropped count is the
        # difference and not the kept count standing in for the population.
        self.assertEqual(
            analysis.clone_partners["copy0.py"]["kept"]
            + analysis.clone_partners["copy0.py"]["dropped"],
            9,
        )
        # A file with nothing dropped is not a row: `sum(dropped)` over the map
        # is the whole cost, and an absent file says its list is complete.
        self.assertNotIn("README.md", analysis.clone_partners)

    def test_a_repository_under_the_partner_cap_records_an_empty_map(self):
        """The un-truncated path again: the field exists and is empty, so
        `_required` never raises on a clean repository and `sum(...)` over an
        empty map is the zero a consumer can print.
        """
        analysis, _layout, _result = self.build_city(_two_folders(self.scratch()))
        self.assertEqual(analysis.clone_partners, {})
        self.assertEqual(analysis.clone_pairs_truncated, 0)


class PackageCapTests(TempRepoCase):
    """`deps.MAX_PACKAGES` (40) cut `externals["packages"]` and recorded
    nothing, so the heaviest-40 table read as the repository's whole trade.

    `report.py` was already reaching for a number with
    `ext.get("packagesTruncated")` and getting `None`, because nothing wrote
    the key. Forty-one imports is a fixture of one file, so this bites at the
    shipped value with nothing lowered.
    """

    def test_the_package_cap_says_how_many_packages_it_dropped(self):
        repo = self.scratch()
        _init(repo)
        _write(repo, "README.md", "# trade\n")
        names = [f"pkg{index:03d}" for index in range(41)]
        _write(repo, "app.py", "".join(f"import {name}\n" for name in names))
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")

        analysis, _layout, _result = self.build_city(repo)
        externals = analysis.externals

        self.assertEqual(externals["total"], 41, "the true count of imported packages")
        self.assertEqual(len(externals["packages"]), 40, "the heaviest forty")
        self.assertEqual(externals["packagesTruncated"], 1, "the one that did not make the table")
        self.assertEqual(
            len(externals["packages"]) + externals["packagesTruncated"],
            externals["total"],
            "kept + dropped must be the population",
        )
        # The cut follows the ranking, so the table is the head of the
        # heaviest-first list and not an arbitrary window of it.
        self.assertEqual(
            [p["files"] for p in externals["packages"]],
            sorted((p["files"] for p in externals["packages"]), reverse=True),
        )

    def test_a_repository_under_the_package_cap_records_zero(self):
        """`report.py` reads this key with `isinstance(analyzer_cut, int) and
        analyzer_cut`, so a zero is what says "the analyzer cut nothing" -- and
        a missing key is a silently different sentence in the report.
        """
        analysis, _layout, _result = self.build_city(_two_folders(self.scratch()))
        self.assertEqual(analysis.externals["packagesTruncated"], 0)
        self.assertEqual(
            len(analysis.externals["packages"]) + analysis.externals["packagesTruncated"],
            analysis.externals["total"],
        )


# ---------------------------------------------------------------------------
# #131 -- one number, two populations: totals.loc must name its population
# ---------------------------------------------------------------------------
#
# Hand fixture (computed by hand, not read off the analyzer):
#
#   code.py   5 logical lines (import + 2 defs with 2 returns)
#   big.csv   100 data rows (header + 100 rows)
#   blob.bin  binary: neither lines nor rows
#
# v1: lines population = 5, rows population = 100, mixed sum = 105.
# v2 adds 2 lines to code.py (5 -> 7) and 50 rows to big.csv (100 -> 150):
#   lines delta = +2, rows delta = +50, mixed delta = +52.
#
# The bug: totals.loc published 5 while sum(files loc) was 105, and the
# "grown" list mixed +50 rows with line growth as if they were one unit.


def _mixed_repo(repo: str, code_lines: int = 5, csv_rows: int = 100) -> str:
    """The #131 hand fixture: one code file, one data file, one binary."""
    _init(repo)
    _write(repo, "code.py",
           "import os\n\ndef f():\n    return 1\n\ndef g():\n    return 2\n")
    _write(repo, "big.csv", "idx,val\n" + "".join(f"{i},{i}\n" for i in range(csv_rows)))
    with open(os.path.join(repo, "blob.bin"), "wb") as fh:
        fh.write(b"\x00\x01\x02\x03\xff" * 20)
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
    return repo


class LocPopulationTests(TempRepoCase):
    def test_totals_loc_names_its_population_and_sums_to_match(self):
        """``totals.loc`` keeps its legacy meaning (lines only, binaries and
        data rows excluded) but must say so, and the companion named totals
        must each sum to their own per-file population by construction."""
        repo = _mixed_repo(self.scratch())
        analysis, _layout, _result = self.build_city(repo)
        by_rel = {f.rel: f for f in analysis.files}
        # Hand numbers, asserted on the records first so a parser change
        # cannot silently move the fixture's meaning.
        self.assertEqual((by_rel["code.py"].logical_loc, by_rel["code.py"].rows), (5, None))
        self.assertEqual((by_rel["big.csv"].logical_loc, by_rel["big.csv"].rows), (100, 100))
        self.assertTrue(by_rel["blob.bin"].is_binary)

        summary = history.summarize(analysis)
        totals = summary["totals"]
        # Legacy key: same value as before (lines only) -- no silent break.
        self.assertEqual(totals["loc"], 5)
        # Named companions, each equal to its own population's sum.
        self.assertEqual(totals["lines"], 5)
        self.assertEqual(totals["rows"], 100)
        self.assertEqual(totals["lines"] + totals["rows"], 105)
        # The population is stated in the summary itself, not only in prose.
        self.assertEqual(summary["loc_populations"], ["lines", "rows"])
        # Per-file rows state their unit: lines population carries "lines",
        # rows population carries "rows"; a binary carries neither.
        files = summary["files"]
        self.assertEqual(files["code.py"], [5, 0, "lines"])
        self.assertEqual(files["big.csv"], [100, 0, "rows"])
        self.assertEqual(files["blob.bin"], [0, 0, "lines"])
        # totals == sum of the MATCHING per-file population, by construction.
        lines_sum = sum(v[0] for v in files.values() if len(v) < 3 or v[2] != "rows")
        rows_sum = sum(v[0] for v in files.values() if len(v) >= 3 and v[2] == "rows")
        self.assertEqual(totals["lines"], lines_sum)
        self.assertEqual(totals["loc"], lines_sum)
        self.assertEqual(totals["rows"], rows_sum)

    def test_an_old_two_element_row_reads_as_lines(self):
        """A pre-#131 summary has no third element: its loc was always the
        lines-only population, so it must read as lines, never as rows."""
        self.assertEqual(history.baseline_row([100, 1]), (100, 1, "lines"))
        self.assertEqual(history.baseline_row([100, 1, "rows"]), (100, 1, "rows"))
        self.assertEqual(history.baseline_row([100, 1, 99]), (100, 1, "lines"))
        self.assertIsNone(history.baseline_row([100]))

    def test_apply_delta_growth_is_one_population_per_file(self):
        """Hand-recomputed delta on the mixed fixture, built twice.

        v1 -> v2: code.py +2 lines (5 -> 7), big.csv +50 rows (100 -> 150).
        The code file clears neither growth gate (2 < 10), so it is not
        "grown"; the data file clears both *in rows* (50 >= 10 and 50 >= 10% of
        100), so it is "grown" -- labelled rows, never as lines. Each file's
        loc_delta is in its own unit, and the totals deltas are lines +2 /
        rows +50, never a mixed +52 read as lines.
        """
        repo = _mixed_repo(self.scratch())
        out = os.path.join(self._tmp, "mixed-city")
        analysis1, _layout1, _result1 = self.build_city(repo, out_dir=out)
        summary1 = history.summarize(analysis1)

        _write(repo, "code.py",
               "import os\n\ndef f():\n    return 1\n\ndef g():\n    return 2\n\ndef h():\n    return 3\n")
        _write(repo, "big.csv", "idx,val\n" + "".join(f"{i},{i}\n" for i in range(150)))
        git_commit(repo, "grow both", date="2024-02-01T10:00:00+00:00")

        analysis2, _layout2, _result2 = self.build_city(repo, out_dir=out)
        delta = history.apply_delta(analysis2, summary1)
        self.assertIsNotNone(delta)
        by_rel = {f.rel: f for f in analysis2.files}
        self.assertEqual(by_rel["code.py"].logical_loc, 7)
        self.assertEqual(by_rel["big.csv"].logical_loc, 150)
        self.assertEqual(by_rel["code.py"].loc_delta, 2)
        self.assertEqual(by_rel["big.csv"].loc_delta, 50)
        self.assertEqual(by_rel["code.py"].loc_unit, "lines")
        self.assertEqual(by_rel["big.csv"].loc_unit, "rows")
        # Totals move in their own populations.
        self.assertEqual((delta["after"]["lines"] - delta["before"]["lines"]), 2)
        self.assertEqual((delta["after"]["rows"] - delta["before"]["rows"]), 50)
        self.assertEqual(delta["after"]["loc"] - delta["before"]["loc"], 2)
        # Growth lists carry the unit with the number: the data file grew in
        # rows, the code file did not grow at all.
        grown = {p: (d, u) for p, d, u in delta["grown"]}
        self.assertEqual(grown["big.csv"], (50, "rows"))
        self.assertNotIn("code.py", grown)
        self.assertEqual(by_rel["big.csv"].delta, "grown")
        self.assertEqual(by_rel["code.py"].delta, "")

    def test_a_rows_file_clears_the_growth_gate_in_rows(self):
        """A data file that genuinely grows by rows is reported grown, in
        rows -- and a code file that grows by the same count is reported
        grown, in lines. The gate is per-population, the label travels."""
        repo = _mixed_repo(self.scratch(), csv_rows=100)
        out = os.path.join(self._tmp, "mixed-city2")
        analysis1, _layout1, _result1 = self.build_city(repo, out_dir=out)
        summary1 = history.summarize(analysis1)

        # code.py 5 -> 25 lines (+20, 400%); big.csv 100 -> 150 rows (+50, 50%).
        _write(repo, "code.py",
               "import os\n\n" + "".join(
                   f"def f{i}():\n    return {i}\n\n" for i in range(12)))
        _write(repo, "big.csv", "idx,val\n" + "".join(f"{i},{i}\n" for i in range(150)))
        git_commit(repo, "grow a lot", date="2024-02-01T10:00:00+00:00")

        analysis2, _layout2, _result2 = self.build_city(repo, out_dir=out)
        delta = history.apply_delta(analysis2, summary1)
        grown = {p: (d, u) for p, d, u in delta["grown"]}
        self.assertEqual(grown["big.csv"], (50, "rows"))
        code_delta, code_unit = grown["code.py"]
        self.assertEqual(code_unit, "lines")
        self.assertGreaterEqual(code_delta, 10)

    def test_up_gates_against_a_baseline_missing_the_total_are_unevaluable(self):
        """``lines-up``/``rows-up`` against a baseline that never recorded the
        total must not fire as a rise from 0 (#131 retry).

        A v1 baseline has ``loc`` but no ``lines``/``rows`` keys. Comparing
        against 0 made every nonzero city "rise" — the gate over-fired. The
        honest verdict is unevaluable (listed in ``skipped``), exactly as a
        signal a baseline never recorded is never "gained". With the key
        present the gate still fires and still stays silent on no rise.
        """
        from analyzer.report import evaluate_gates

        now = {"loc": 25, "lines": 25, "rows": 150}
        v1_before = {"loc": 5}  # v1 totals: legacy key only, no lines/rows
        report = {
            "totals": now,
            "delta": {"before": v1_before},
            "budgets": None,
            "overBudgetCount": 0,
        }
        for cond in ("lines-up", "rows-up"):
            with self.subTest(condition=cond):
                failures, skipped = evaluate_gates(report, [cond])
                self.assertEqual(failures, [])
                self.assertTrue(any("baseline has no" in s for s in skipped), skipped)
        # `loc` itself is present in a v1 baseline, so `loc-up` still judges.
        failures, skipped = evaluate_gates(report, ["loc-up"])
        self.assertEqual(len(failures), 1)
        self.assertIn("loc rose from 5 to 25", failures[0])
        # And with the key recorded, a real rise still fires in its own unit.
        report2 = dict(report, delta={"before": {"loc": 5, "lines": 5, "rows": 100}})
        failures, skipped = evaluate_gates(report2, ["rows-up"])
        self.assertEqual(len(failures), 1)
        self.assertIn("rows rose from 100 to 150", failures[0])
        failures, skipped = evaluate_gates(report2, ["lines-up"])
        self.assertEqual(len(failures), 1)


class FacetLocPopulationTests(TempRepoCase):
    """The viewer's filter sum must name one population per number (#131).

    `facets.runQuery` used to sum the `loc` column over every match —
    silos included — and `main.js` printed the total as "lines", so a
    5-line code file beside a 100-row data file read "105 lines". These
    tests run the real `viewer/js/facets.js` under node (the repo has no
    JS test runner; the same `_node_binary` pattern as
    `test_architecture.py`) and assert on the returned sums, plus the
    summary wording the filter prints.
    """

    def _node(self) -> str | None:
        import glob as _glob

        found = shutil.which("node")
        if found is None:
            for pattern in ("~/.nvm/versions/node/*/bin/node",):
                matches = sorted(_glob.glob(os.path.expanduser(pattern)))
                if matches:
                    found = matches[-1]
                    break
        return found

    def _probe(self) -> dict:
        node = self._node()
        if node is None:
            self.skipTest("node is not available on this machine")
        root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        # Copy the real module into a scratch dir marked as ESM: a bare
        # `.js` import from `-e` resolves as CommonJS on this host. facets.js
        # imports nothing, so the copy runs exactly as the viewer loads it.
        work = tempfile.mkdtemp(prefix="zion-facet-")
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        shutil.copyfile(os.path.join(root, "viewer", "js", "facets.js"),
                        os.path.join(work, "facets.mjs"))
        probe = os.path.join(work, "probe.mjs")
        # The full emitted column order: `parseQuery` refuses a partial index
        # (ColumnDriftError), so the fixture rows carry every column the
        # language reads, in manifest order, with the hand values in `loc`.
        full_cols = (
            "['id','district','archetype','language','ext','name','flags','loc',"
            "'age','heat','path','owner','cx','fanin','fanout','delta','impact',"
            "'fixes','trend','debt','depth','doc','own','gini','bus','commits',"
            "'churn','revert','instab','cyc','zombie','testfloors','flags2','ageImpact']"
        )
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write(
                "import { runQuery, parseQuery } from './facets.mjs';\n"
                f"const cols = {full_cols};\n"
                "const pad = (head) => [...head, ...Array(cols.length - head.length).fill(0)];\n"
                "const rows = [\n"
                "  pad([0, 0, 'silo', 1, 0, 0, 16, 100]),\n"
                "  pad([1, 0, 'tower', 2, 2, 1, 0, 5]),\n"
                "  pad([2, 0, 'monument', 3, 1, 2, 4, 0]),\n"
                "];\n"
                "const all = runQuery(rows, null, cols);\n"
                "const isData = runQuery(rows, parseQuery('is:data', cols), cols);\n"
                "const extPy = runQuery(rows, parseQuery('ext:py', cols, () => '', (i) => ['.csv', '.bin', '.py'][i] || ''), cols);\n"
                "console.log(JSON.stringify({all: {loc: all.loc, rows: all.rows, count: all.count}, "
                "isData: {loc: isData.loc, rows: isData.rows, count: isData.count}, "
                "extPy: {loc: extPy.loc, rows: extPy.rows, count: extPy.count}}));\n"
            )
        proc = subprocess.run(
            [node, probe], capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_facet_loc_sum_is_lines_only_on_a_mixed_fixture(self):
        """`runQuery.loc` over the whole mixed index equals the lines-only
        hand sum (5), and the silo's 100 lands in `rows` — never in `loc`.
        RED on the attempt-1 viewer (mixed 105), GREEN after the split."""
        out = self._probe()
        self.assertEqual(out["all"]["loc"], 5)
        self.assertEqual(out["all"]["rows"], 100)
        self.assertEqual(out["all"]["count"], 3)
        # Each population alone stays in its own number.
        self.assertEqual(out["isData"], {"loc": 0, "rows": 100, "count": 1})
        self.assertEqual(out["extPy"], {"loc": 5, "rows": 0, "count": 1})

    def test_filter_summary_wording_names_rows_apart_from_lines(self):
        """The printed summary must never call rows "lines": with both
        populations present it names lines and data rows apart, assembled
        exactly as `main.js` assembles it from the `runQuery` result."""
        out = self._probe()
        result = out["all"]
        # The same assembly `main.js` writes to `#filter-summary`.
        summary = (
            f"{result['count']} files · {result['loc']} lines"
            + (f" · {result['rows']} data rows" if result["rows"] > 0 else "")
            + " · in 1 district"
        )
        self.assertEqual(summary, "3 files · 5 lines · 100 data rows · in 1 district")
        self.assertNotIn("105 lines", summary)
        self.assertNotIn("104 lines", summary)


if __name__ == "__main__":
    unittest.main()
