"""Git layer tests: one pass, the bulk-commit rule, and UTC timestamps."""

from __future__ import annotations

import ast
import calendar
import json
import os
import re
import subprocess
import sys
import unittest

from support import ROOT, TempRepoCase, git_commit, make_repo

from analyzer.gitmeta import BULK_ABSOLUTE_CAP, read_git_index


class GitIndexTests(TempRepoCase):
    def test_single_commit_that_touches_everything_is_bulk(self):
        """The large reference repo's exact shape: 1 commit, all files.

        Naive coupling on that commit is a complete graph, so it must be
        excluded rather than drawn.
        """
        repo = make_repo(self.scratch(), authors=("Ada Lovelace",), dates=("2024-01-01T10:00:00+00:00",))
        index = read_git_index(repo)

        self.assertTrue(index.available)
        self.assertEqual(index.commit_count, 1)
        self.assertEqual(index.eligible_commits, 0)
        self.assertEqual(index.bulk_commits, 1)
        self.assertEqual(index.coupling, {})

    def test_small_commits_produce_coupling(self):
        repo = make_repo(self.scratch(), commit=False)
        git_commit(repo, "one", date="2024-01-01T10:00:00+00:00")
        # Two later commits each touching a small, overlapping set.
        with open(f"{repo}/alpha/main.py", "a", encoding="utf-8") as fh:
            fh.write("\n# tweak one\n")
        with open(f"{repo}/README.md", "a", encoding="utf-8") as fh:
            fh.write("\ntweak\n")
        git_commit(repo, "two", date="2024-02-01T10:00:00+00:00")
        with open(f"{repo}/alpha/main.py", "a", encoding="utf-8") as fh:
            fh.write("# tweak two\n")
        with open(f"{repo}/README.md", "a", encoding="utf-8") as fh:
            fh.write("tweak again\n")
        git_commit(repo, "three", date="2024-03-01T10:00:00+00:00")

        index = read_git_index(repo)
        self.assertGreaterEqual(index.eligible_commits, 2)
        key = ("README.md", "alpha/main.py")
        self.assertIn(key, index.coupling)
        self.assertGreaterEqual(index.coupling[key], 2)

    def test_authors_and_dates_are_counted(self):
        repo = make_repo(
            self.scratch(),
            authors=("Ada Lovelace", "Grace Hopper"),
            dates=("2024-01-01T10:00:00+00:00", "2024-02-01T10:00:00+00:00", "2024-03-01T10:00:00+00:00"),
        )
        index = read_git_index(repo)
        self.assertEqual(index.author_count, 2)
        self.assertEqual(index.active_dates, 3)
        self.assertEqual(index.commit_count, 3)

    def test_missing_git_history_is_reported_not_guessed(self):
        repo = make_repo(self.scratch(), init=False, commit=False)
        index = read_git_index(repo)
        self.assertFalse(index.available)
        self.assertTrue(index.reason)

    def test_per_file_metrics(self):
        repo = make_repo(self.scratch())
        index = read_git_index(repo)
        record = index.files["alpha/main.py"]
        self.assertEqual(record.commits, 1)
        self.assertEqual(record.primary_author, "Ada Lovelace")
        self.assertGreater(record.added, 0)

    def test_bulk_cap_bounds_what_can_be_eligible(self):
        # The eligibility ceiling must never exceed the hard cap, or a huge repo
        # would build a complete graph out of a generated commit.
        self.assertEqual(BULK_ABSOLUTE_CAP, 200)

    def test_first_ts_is_the_earliest_commit_touching_a_file(self):
        repo = self.scratch()
        make_repo(repo, commit=False)
        git_commit(repo, "one", date="2024-01-01T10:00:00+00:00")
        with open(f"{repo}/alpha/main.py", "a", encoding="utf-8") as fh:
            fh.write("\n# revision\n")
        git_commit(repo, "two", date="2024-06-01T10:00:00+00:00")

        index = read_git_index(repo)
        record = index.files["alpha/main.py"]
        # Touched by both commits: born at the first one, last touched at the
        # second -- and the two must not collapse into each other.
        self.assertLess(record.first_ts, record.last_ts)
        # README.md was only touched by the first commit in make_repo's default
        # template, so its birth and its last touch are the same commit.
        readme = index.files.get("README.md")
        if readme is not None:
            self.assertLessEqual(readme.first_ts, readme.last_ts)

    def test_activity_buckets_are_relative_to_the_repos_own_newest_commit(self):
        repo = self.scratch()
        make_repo(repo, commit=False)
        git_commit(repo, "one", date="2024-01-01T10:00:00+00:00")
        with open(f"{repo}/alpha/main.py", "a", encoding="utf-8") as fh:
            fh.write("\n# revision\n")
        git_commit(repo, "two", date="2024-06-01T10:00:00+00:00")

        index = read_git_index(repo)
        record = index.files["alpha/main.py"]
        # The commit at index.last_ts itself falls in bucket 0 ("this month").
        self.assertEqual(sum(record.activity), record.commits)
        self.assertGreater(record.activity[0], 0)

    def test_recent_churn_favours_a_burst_near_the_repos_newest_commit(self):
        # One repo, one commit history: a burst on alpha/main.py happens right
        # after the initial commit (270 days before the repo's own newest
        # commit), and an equal-sized burst on beta/pipeline.py happens *at*
        # the repo's newest commit. Equal raw churn, very different recency.
        repo = self.scratch()
        make_repo(repo, commit=False)
        git_commit(repo, "initial", date="2023-01-01T10:00:00+00:00")
        with open(f"{repo}/alpha/main.py", "a", encoding="utf-8") as fh:
            fh.write("\n" + "x = 1\n" * 20)
        git_commit(repo, "old burst on alpha", date="2023-01-31T10:00:00+00:00")
        with open(f"{repo}/beta/pipeline.py", "a", encoding="utf-8") as fh:
            fh.write("\n" + "x = 1\n" * 20)
        git_commit(repo, "recent burst on beta", date="2023-10-28T10:00:00+00:00")

        index = read_git_index(repo)
        old_burst = index.files["alpha/main.py"].recent_churn
        recent_burst = index.files["beta/pipeline.py"].recent_churn
        self.assertGreater(recent_burst, old_burst)


class TimestampIsUtcTests(unittest.TestCase):
    """`_iso_to_ts` reads UTC, and the machine's timezone is not an input.

    The defect this pins: `datetime.fromisoformat` raises on a nine-digit
    fraction below 3.11, the `strptime(iso[:19], ...)` fallback behind it threw
    the offset away and built a **naive** datetime, and `.timestamp()` on a naive
    value is defined by the machine's local timezone. So a commit read in
    Sydney was a different instant from the same commit read in Los Angeles, and
    every signal that is a difference between two commit times -- `age_days`,
    `heat`, the activity buckets, `recency_days`, the History slider's
    `headTs` -- moved with it.

    Each assertion runs in its own interpreter with `TZ` in the environment
    *before* the process starts, for two reasons that are not interchangeable:
    `datetime` reads the zone from the C library at first use, and
    `gitmeta._ISO_TS` memoises parses for the life of the process, so a second
    measurement in the same interpreter would read the first one's cache and
    agree with it whether or not the code under test looks at the timezone at
    all. That memo is why this is not a `time.tzset()` test.
    """

    # The two zones the spec names, and the true answer derived without
    # `datetime`: `calendar.timegm` reads a tuple's fields as UTC fields, so it
    # is an oracle for this module rather than a second copy of it.
    NANOSECONDS = "2024-01-01T10:00:00.123456789+09:00"
    UTC_INSTANT = calendar.timegm((2024, 1, 1, 1, 0, 0, 0, 0, 0)) + 0.123456
    ZONES = ("UTC", "Asia/Tokyo")

    def _under(self, tz: str, expression: str) -> tuple[int, str]:
        """`expression` in a fresh interpreter with `TZ` set to *tz*.

        `(seconds east of UTC the interpreter is running in, the value)`. The
        offset is returned rather than assumed, so a test that forgot to vary
        `TZ` -- or ran on a box without the zone installed -- fails here instead
        of quietly agreeing with itself.
        """
        program = (
            "import sys, time\n"
            "sys.path.insert(0, %r)\n"
            "from analyzer import gitmeta\n"
            "print(int(time.timezone))\n"
            "print(repr(%s))\n" % (ROOT, expression)
        )
        env = dict(os.environ)
        env["TZ"] = tz
        proc = subprocess.run(
            [sys.executable, "-c", program], capture_output=True, text=True, env=env, timeout=120
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.splitlines()
        self.assertEqual(len(lines), 2, proc.stdout)
        return int(lines[0]), lines[1].strip()

    def _in_every_zone(self, expression: str) -> dict:
        """`{tz: value}` for `expression`, after proving the zones really differ."""
        measured = {tz: self._under(tz, expression) for tz in self.ZONES}
        self.assertEqual(
            len({offset for offset, _ in measured.values()}),
            len(self.ZONES),
            "TZ did not take: %r" % {tz: off for tz, (off, _) in measured.items()},
        )
        return {tz: value for tz, (_off, value) in measured.items()}

    def test_a_commit_date_is_the_same_instant_in_every_timezone(self):
        """The property itself: one commit, two machines, one number."""
        under = self._in_every_zone("gitmeta._iso_to_ts(%r)" % self.NANOSECONDS)
        self.assertEqual(under["UTC"], under["Asia/Tokyo"], under)
        self.assertEqual(float(under["UTC"]), self.UTC_INSTANT, under)

    def test_a_nanosecond_commit_date_parses_rather_than_reading_as_undated(self):
        """Below 3.11 `fromisoformat` rejects this outright.

        Rejecting it is not the interesting half; the old fallback then parsed
        `iso[:19]` *naively* and returned a plausible non-zero number that was
        nine hours out. So the assertion is both that it parses and that what it
        returns is the real instant.
        """
        parsed = float(self._in_every_zone("gitmeta._iso_to_ts(%r)" % self.NANOSECONDS)["UTC"])
        self.assertNotEqual(parsed, 0.0)
        self.assertAlmostEqual(parsed, self.UTC_INSTANT, places=6)

    def test_the_offset_in_the_text_is_honoured_and_a_missing_one_reads_as_utc(self):
        """`+09:00` is the instant it names; no offset at all is UTC, not local.

        The second half is the half that moves: a date printed without an offset
        used to be whatever the machine's zone made it, so the same repository
        gave two answers.
        """
        fields = (
            "(gitmeta._iso_to_ts('2024-01-01T10:00:00+09:00'), "
            "gitmeta._iso_to_ts('2024-01-01T10:00:00Z'), "
            "gitmeta._iso_to_ts('2024-01-01T10:00:00'), "
            "gitmeta._iso_to_ts('2024-01-01T10:00:00.123456+09:00'))"
        )
        measured = self._in_every_zone(fields)
        for tz in self.ZONES:
            with self.subTest(tz=tz):
                offset, zulu, bare, fraction = ast.literal_eval(measured[tz])
                # 10:00+09:00 is 01:00Z, so it is nine hours *behind* 10:00Z.
                self.assertAlmostEqual(offset, self.UTC_INSTANT - 0.123456, places=6)
                self.assertEqual(zulu, offset + 9 * 3600)
                self.assertEqual(bare, zulu, "a date with no offset must read as UTC, not as local")
                self.assertAlmostEqual(fraction, self.UTC_INSTANT, places=6)

    def test_an_unparseable_date_is_undated_in_every_timezone(self):
        """0.0 is the one answer that must not move: "no date" has no instant."""
        measured = self._in_every_zone("(gitmeta._iso_to_ts(''), gitmeta._iso_to_ts('not a date'))")
        for tz in self.ZONES:
            with self.subTest(tz=tz):
                self.assertEqual(ast.literal_eval(measured[tz]), (0.0, 0.0))


# Two commits whose *printed* UTC times straddle 14:00, which is the hour a
# UTC+14 machine reads as the previous day. Under the defect these two landed on
# one day in some zones and two in others, so `flags.age` -- and with it the
# whole new/old construction scaffolding -- turned on and off by timezone.
DAY_SPLIT_DATES = ("2024-03-04T02:00:00+00:00", "2024-03-04T22:00:00+00:00")

# Read the analyzer's whole time-derived output and print it as one JSON object.
# Kept out of the test body so it is obvious that nothing in it is asserted
# about *which* values are right -- the only claim is that the two runs under
# two zones are the same object.
_SIGNAL_DRIVER = r'''
import json, os, re, shutil, subprocess, sys, tempfile, time

sys.path.insert(0, os.environ["ZION_ROOT"])

# The zone is *reported*, never assumed.  A child that silently ignored `TZ` --
# a box with no tzdata for `Pacific/Kiritimati`, an environment that did not
# take -- would hand back the same object for both zones, and every comparison
# below would pass while testing nothing.  Two witnesses, printed ahead of the
# signals: the C library's standard offset, and one known instant rendered in
# this zone.  The render is the one that carries the argument, because the
# defect itself -- `.timestamp()` on a *naive* datetime -- reads its offset from
# exactly the state `time.localtime` reads it from.
PROBE_INSTANT = 1704067200  # 2024-01-01T00:00:00Z, which no zone renders oddly
probe = json.dumps(
    {
        "standardOffset": int(time.timezone),
        "rendered": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(PROBE_INSTANT)),
    },
    sort_keys=True,
)

from analyzer import gitmeta, history
from analyzer.metrics import analyze
from analyzer.walk import FileWalker

repo = sys.argv[1]
inject = sys.argv[2] == "1"

if inject:
    # Git stores whole seconds, so `git commit --date` cannot be *asked* for a
    # nanosecond author time and this machine's git drops the fraction anyway
    # (asserted in the test that uses this). A repository that does have one
    # prints it, so the `%aI` field of a real `git log` is rewritten here into
    # the nine-digit form the defect lives in. Nothing else is touched: the
    # hashes, authors and numstat lines are the ones git wrote.
    real_run_git = gitmeta._run_git

    def run_git(root, args):
        proc = real_run_git(root, args)
        if "log" not in args or proc.returncode != 0:
            return proc
        field = gitmeta.FIELD.encode("ascii")
        blocks = []
        for block in proc.stdout.split(gitmeta.RECORD_BYTES):
            if not block:
                blocks.append(block)
                continue
            lines = block.split(b"\n")
            header = lines[0].split(field)
            if len(header) >= 4:
                # The fraction goes where ISO-8601 puts it: before the offset,
                # which git spells either `Z` or `+HH:MM`.
                date = header[2].decode("ascii", "replace")
                trailing = re.search(r"(Z|z|[+-]\d{2}:?\d{2})$", date)
                body = date[: trailing.start()] if trailing else date
                header[2] = (
                    body + ".123456789" + (trailing.group(0) if trailing else "")
                ).encode("ascii")
                lines[0] = field.join(header)
            blocks.append(b"\n".join(lines))
        return subprocess.CompletedProcess(
            proc.args, proc.returncode, gitmeta.RECORD_BYTES.join(blocks), proc.stderr
        )

    gitmeta._run_git = run_git

walk = FileWalker(repo).walk()
root = os.path.abspath(repo)
read = gitmeta.read_git_index(root, {entry.rel for entry in walk.files})
analysis = analyze(root, walk.files, read)
summary = history.summarize(analysis)
census_dir = tempfile.mkdtemp(prefix="zion-census-")
try:
    census = history.census(census_dir, summary)
finally:
    shutil.rmtree(census_dir, ignore_errors=True)

# `summary["generated"]` and the copy of it the census entry carries are when the
# *build* ran -- the one field in these documents that is allowed to differ
# between two runs, and it is dropped here for the same reason `manifest.stages`
# is ignored when two cities are compared.
def without_build_time(entry):
    return {k: v for k, v in entry.items() if k != "generated"}

signals = {
    "index": {
        "head": read.head,
        "firstTs": read.first_ts,
        "lastTs": read.last_ts,
        "activeDates": read.active_dates,
        "authorLastTs": dict(sorted(read.author_last_ts.items())),
    },
    "gitFiles": {
        rel: {
            "firstTs": record.first_ts,
            "lastTs": record.last_ts,
            "firstAuthor": record.first_author,
            "lastAuthor": record.last_author,
            "activity": list(record.activity),
            "recentChurn": record.recent_churn,
            "authorBuckets": {
                name: sorted(buckets) for name, buckets in sorted(record.author_buckets.items())
            },
        }
        for rel, record in sorted(read.files.items())
    },
    "analysis": {
        "flags": analysis.flags.to_dict(),
        "files": [
            [
                record.rel,
                record.age_days,
                record.recency_days,
                record.heat,
                record.era,
                record.is_new,
                record.is_orphan,
                record.owner_away_days,
                record.owner_inactive,
                record.knowledge_risk,
                record.is_rising_hotspot,
                record.is_hotspot,
            ]
            for record in analysis.files
        ],
    },
    "summary": {
        "head": summary["head"],
        "headTs": summary["headTs"],
        "totals": summary["totals"],
    },
    "census": [without_build_time(entry) for entry in census],
}
sys.stdout.write(probe + "\n" + json.dumps(signals, sort_keys=True, default=repr))
'''

ZONES = ("UTC", "Pacific/Kiritimati")  # UTC+14, the widest civil offset there is


class MachineIndependenceTests(TempRepoCase):
    """The same commit, analysed under two `TZ` values, is the same city.

    This is the test the defect had no answer for. Every signal the analyzer
    derives from history is a difference between commit timestamps, and the
    timestamps were being read through the machine's timezone, so the difference
    carried the timezone with it.

    The fixture is built to make the two readings *differ* rather than to look
    plausible: two commits printed twenty hours apart both land on 4 March 2024
    in UTC and on 3 and 4 March in UTC+14, so the `flags.age` birth-day count
    is two in one zone and one in the other. A repository whose commits all sit
    far from midnight would hide that, which is why the fixture does not.

    And the two children report the zone they are running in from inside, before
    anything is compared: otherwise `TZ` failing to apply turns this into a test
    of `TZ` failing to apply.
    """

    def _two_day_repo(self) -> str:
        repo = self.scratch("split")
        make_repo(repo, commit=False)
        git_commit(repo, "first", date=DAY_SPLIT_DATES[0])
        # A *new* file, so its `first_ts` is the second commit's date: one file
        # born at 02:00 and another at 22:00 is what makes the birth-day count a
        # decision rather than an accident.
        with open(os.path.join(repo, "delta gamma", "step_two.py"), "w", encoding="utf-8") as fh:
            fh.write("def step_two():\n    return 'twenty-two hundred'\n")
        git_commit(repo, "second", date=DAY_SPLIT_DATES[1])
        return repo

    def _signals(self, repo: str, tz: str, inject: bool) -> tuple[dict, dict]:
        """`(the child's own account of its zone, its signals)` for one `TZ`."""
        env = dict(os.environ)
        env["TZ"] = tz
        env["ZION_ROOT"] = ROOT
        proc = subprocess.run(
            [sys.executable, "-c", _SIGNAL_DRIVER, repo, "1" if inject else "0"],
            capture_output=True,
            text=True,
            env=env,
            timeout=300,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        probe_line, _, payload = proc.stdout.partition("\n")
        return json.loads(probe_line), json.loads(payload)

    def _in_every_zone(self, repo: str, inject: bool) -> tuple[dict, dict]:
        """Both zones' signals, but only once the two zones are proven distinct.

        Without the guard this is the one assertion in the file that cannot
        fail for the reason it names: if `TZ` did not reach the interpreter --
        a box with no tzdata for `Pacific/Kiritimati`, an environment that did
        not take -- the two runs are the same run, and "identical" is a
        statement about the machine rather than about the code. So the children
        report the zone they are actually in, from inside, and the comparison
        is refused when the answers match.
        """
        probes = {}
        signals = {}
        for tz in ZONES:
            probes[tz], signals[tz] = self._signals(repo, tz, inject)
        self.assertEqual(
            len({probe["rendered"] for probe in probes.values()}),
            len(ZONES),
            "TZ did not take: both children reported the same zone %r, so the "
            "comparison below would have proved nothing about the timezone." % probes,
        )
        self.assertEqual(
            len({probe["standardOffset"] for probe in probes.values()}),
            len(ZONES),
            "TZ did not take: standard offsets collide, %r" % probes,
        )
        return signals[ZONES[0]], signals[ZONES[1]]

    def test_a_nanosecond_commit_analyses_identically_in_every_timezone(self):
        """The essential test, and the one that fails without the fix.

        Nanoseconds are not decoration: they are the only way a repository gets
        its commit date onto the branch where the offset used to be dropped, and
        the zone used to leak in there. Measured on the unfixed analyzer, the
        two runs differ in `index.firstTs`, `index.lastTs`, every file's
        `firstTs`/`lastTs`, `summary.headTs`, the census entry, `flags.age` and
        the notes that explain it.
        """
        repo = self._two_day_repo()
        first, second = self._in_every_zone(repo, inject=True)
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))
        # Non-vacuous: both runs read real history and the fixture is the one
        # that straddles a zone's midnight, so the age gate is a real decision.
        # `_in_every_zone` has already refused to run the comparison at all
        # unless the two children reported two different zones.
        self.assertTrue(first["index"]["head"], "the fixture produced no git history")
        self.assertEqual(first["index"]["activeDates"], 1, "one printed UTC day is what makes this bite")

    def test_this_git_cannot_be_asked_for_a_nanosecond_commit_date(self):
        """Why the driver injects the field instead of committing one.

        Without this the injection above looks arbitrary, and on a git that
        *can* be asked, the injection would be hiding a real path rather than
        standing in for one. Only the fraction is asserted: this git spells UTC
        as `Z` and other offsets as `+HH:MM`, and both are correct.
        """
        repo = self.scratch("plain")
        make_repo(repo, commit=False)
        git_commit(repo, "nanoseconds", date="2024-01-01T10:00:00.123456789+00:00")
        printed = subprocess.run(
            ["git", "log", "-1", "--pretty=format:%aI"],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=60,
        ).stdout.strip()
        self.assertIsNone(
            re.search(r"\.\d+", printed),
            "this git keeps sub-second precision in %%aI (%r), so the driver can commit the "
            "nanosecond date directly instead of rewriting the field" % printed,
        )

    def test_a_repository_read_from_git_analyses_identically_in_every_timezone(self):
        """The same property with no injection at all: real `git log` output.

        Wider than the case above in what it covers -- every date is whatever
        this git prints -- and it is the guard that survives on a git whose
        `%aI` never carries a fraction, where the injected case is the only one
        that can reach the defect.
        """
        repo = self._two_day_repo()
        first, second = self._in_every_zone(repo, inject=False)
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))
        self.assertTrue(first["index"]["head"], "the fixture produced no git history")

    def test_the_history_date_the_viewer_is_given_is_utc(self):
        """The one date a reader sees is built from `headTs` in UTC.

        `city.json`'s `meta.headTs` is epoch seconds, and `historyDate` in
        `viewer/js/main.js` formats it with `toISOString()`, which is UTC by
        definition. So display is already timezone-independent and the storage
        fix is the whole fix; a `toLocaleDateString` here would put the machine
        back into the output and this assertion would catch it.
        """
        with open(os.path.join(ROOT, "viewer", "js", "main.js"), encoding="utf-8") as fh:
            source = fh.read()
        start = source.index("function historyDate(")
        body = source[start : source.index("\n}\n", start)]
        self.assertIn("toISOString()", body, body)
        for localiser in ("toLocaleDateString", "toLocaleString", "getFullYear", "getMonth"):
            self.assertNotIn(localiser, body, body)


if __name__ == "__main__":
    unittest.main()
