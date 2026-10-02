"""People: who wrote it, who to ask about it, and whether CODEOWNERS is still true.

`owners.py` answers three questions with the numbers `gitmeta` already has, and
each of them is a place where two reasonable definitions meet:

- **how shared is this file** -- the primary author's share (`ownership_share`,
  over every entry gitmeta holds) and the shape of the whole distribution
  (`ownership_gini`) are the same question asked two ways, and they are not
  computed over the same denominator;
- **who to ask** -- not whoever wrote most: recency wins, at a 180-day half-life;
- **who owns it** -- what CODEOWNERS declares against what git recorded, where a
  team is not a person and a departed individual is a drift.

Every repository here is built with pinned commit dates and pinned author
identities, so an expert ranking is arithmetic, not a race with the wall clock.
"""

from __future__ import annotations

import os
import subprocess
import unittest

from support import TempRepoCase, git_commit

from analyzer import owners
from analyzer.gitmeta import FileGit
from analyzer.layout import ROOT_DISTRICT
from analyzer.owners import (
    ALIGNED_SHARE,
    EXPERT_HALF_LIFE_DAYS,
    ownership_gini,
    owners_for,
    parse_codeowners,
    resolve_owner,
)

ADA = ("Ada Lovelace", "ada@example.com")
GRACE = ("Grace Hopper", "grace@example.com")


def _write(repo: str, rel: str, body: str) -> None:
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path) or repo, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)


def _init(repo: str) -> None:
    os.makedirs(repo, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)


def _lines(n: int, prefix: str = "line") -> str:
    """`n` distinct logical lines, so added-line counts are exact."""
    return "".join(f"{prefix} {i} = {i}\n" for i in range(n))


def _touch(repo: str, rel: str, extra: str, message: str, who, date: str) -> None:
    """Append to a file and commit, so the commit really has a numstat row."""
    with open(os.path.join(repo, rel), "a", encoding="utf-8") as fh:
        fh.write(extra)
    git_commit(repo, message, author=who[0], email=who[1], date=date)


class OwnershipShareTests(TempRepoCase):
    """The two denominators, and why they are not the same number.

    `FileMetrics.ownership_share` is `gitmeta.FileGit.ownership_share`: the
    primary author over `sum(authors.values())`, *every* entry, unfiltered.
    `owners.author_shares` is each author over the entries with `lines > 0`.
    So the denominators differ only when some author entry is not positive --
    and git's numstat added-line counts are never negative, so on real history
    the two are the same number.  They are both emitted, and neither is changed
    to match the other, so this pins the relationship rather than the equality.

    `author_rest_share` is the third number here and it is deliberately on the
    *filtered* side: it says what the five-entry cap left off the bar, over the
    same denominator the listed shares use, so a cap that fired and a bar that
    is complete are not the same five rows.
    """

    def _shared(self):
        repo = self.scratch()
        _init(repo)
        _write(repo, "src/shared.py", _lines(10, "ada"))
        git_commit(repo, "ada writes it", author=ADA[0], email=ADA[1], date="2024-01-01T10:00:00+00:00")
        _touch(repo, "src/shared.py", _lines(6, "grace"), "grace extends it",
               GRACE, "2024-02-01T10:00:00+00:00")
        _write(repo, "src/other.py", _lines(4, "ada2"))
        git_commit(repo, "ada writes other", author=ADA[0], email=ADA[1], date="2024-03-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        return analysis, {f.rel: f for f in analysis.files}["src/shared.py"]

    def test_on_real_history_the_two_denominators_are_the_same_number(self):
        analysis, record = self._shared()
        self.assertTrue(all(v > 0 for v in record.authors.values()), record.authors)
        unfiltered = FileGit(authors=record.authors).ownership_share()
        filtered = dict(record.author_shares)[record.primary_author]
        self.assertAlmostEqual(unfiltered, filtered, places=3)
        self.assertEqual(record.ownership_share, unfiltered, "metrics.py reads the same denominator")
        # Sanity: the two authors really do hold different shares, so this is
        # not two zeros agreeing.
        self.assertAlmostEqual(unfiltered, 10 / 16, places=3)

    def test_a_zero_line_author_is_filtered_by_one_denominator_and_not_the_other(self):
        """The visible half of the difference: an author entry of zero stays in
        `record.authors` (so `author_count`, `bus_factor` and
        `ownership_share` all see it) but is left out of `author_shares` and of
        the gini, which are each a share of the lines that exist.  The shares
        themselves are unchanged, because adding zero to a denominator changes
        nothing -- which is why the docstring can say the two agree whenever
        every entry is positive, and quietly mean whenever every entry is
        non-negative.
        """
        analysis, record = self._shared()
        before = record.ownership_share
        record.authors["Never Committed"] = 0
        owners.finalize_owners(analysis, analysis.git)
        self.assertIn("Never Committed", record.authors, "authorship is not rewritten")
        self.assertNotIn("Never Committed", [name for name, _ in record.author_shares])
        self.assertEqual(FileGit(authors=record.authors).ownership_share(), before)
        self.assertEqual(ownership_gini([v for v in record.authors.values() if v > 0]),
                         ownership_gini([10, 6]))

    def test_a_negative_entry_is_where_they_really_part_company(self):
        """The only input that makes the denominators disagree -- and the
        unfiltered one is the *larger* share, because a negative entry shrinks
        its denominator rather than inflating it.  (The `owners` module
        docstring has this backwards: it says a zero or negative entry
        "inflates its denominator and lowers the share", and that the
        unfiltered share is "the smaller of the two otherwise".  A zero entry
        changes neither, and a negative one moves the share the other way --
        which is also why no share above 1.0 is ever emitted in practice, since
        git cannot produce a negative added-line count in the first place.)
        """
        analysis, record = self._shared()
        record.authors["Departed Ghost"] = -8  # half the positive total
        owners.finalize_owners(analysis, analysis.git)
        unfiltered = FileGit(authors=record.authors).ownership_share()
        filtered = dict(record.author_shares)[record.primary_author]
        self.assertNotAlmostEqual(unfiltered, filtered, places=3)
        self.assertGreater(unfiltered, filtered)
        # 10 over a denominator of 8: above 1.0, which is itself the proof
        # that the unfiltered denominator is the wrong one -- and the reason no
        # share above 1.0 is ever emitted in practice, since git cannot produce
        # a negative added-line count in the first place.
        self.assertAlmostEqual(unfiltered, 1.25, places=6)
        self.assertAlmostEqual(filtered, 10 / 16, places=3)

    def test_author_shares_report_the_remainder(self):
        """A bar cut to five is not a bar of the whole file.

        Nine authors, 540 lines, and a cap at five: the four the cap dropped
        hold 140 of those 540 lines between them, and until now the bar drew
        five slices and let the rest of the pie go unsaid.  The residual is
        that share, over the *same* positive-lines denominator the listed
        shares use, so `1.0 - sum(author_shares)` is exactly it here.
        """
        repo = self.scratch()
        _init(repo)
        # Line counts chosen so every share -- listed and residual -- is exact
        # at four places: 400 of 540 listed, 140 of 540 not.
        people = [("Dev %d" % i, "dev%d@example.com" % i, n) for i, n in
                  enumerate((100, 90, 80, 70, 60, 50, 40, 30, 20))]
        _write(repo, "src/nine.py", _lines(people[0][2], "d0"))
        git_commit(repo, "dev 0 writes it", author=people[0][0], email=people[0][1],
                   date="2024-01-01T10:00:00+00:00")
        for i, (name, email, lines) in enumerate(people[1:], start=1):
            _touch(repo, "src/nine.py", _lines(lines, "d%d" % i), "dev %d adds lines" % i,
                   (name, email), "2024-01-%02dT10:00:00+00:00" % (i + 1))
        analysis, _layout, _result = self.build_city(repo, district_depth=1)
        record = {f.rel: f for f in analysis.files}["src/nine.py"]
        self.assertEqual(len(record.authors), 9, "nine real authors on one file")
        self.assertEqual(sum(record.authors.values()), 540)
        self.assertEqual(len(record.author_shares), owners.MAX_AUTHOR_SHARES,
                         "the cap fired, so the bar is a cut list")
        self.assertEqual(dict(record.author_shares)["Dev 0"], round(100 / 540, 4))
        self.assertEqual(dict(record.author_shares)["Dev 4"], round(60 / 540, 4))
        self.assertNotIn("Dev 8", dict(record.author_shares), "the cap dropped the last four")
        # The point of the field: the omitted share is stated, not implied.
        self.assertAlmostEqual(
            record.author_rest_share, 1.0 - sum(share for _, share in record.author_shares),
            places=4,
        )
        self.assertAlmostEqual(record.author_rest_share, round(140 / 540, 4), places=4)
        self.assertAlmostEqual(record.author_rest_share, 140 / 540, places=4)
        # And it is a share of the file, not of the listed rows: it is the real
        # 140 lines rather than the complement of five rounded ones.
        self.assertAlmostEqual(
            sum(round(n / 540, 4) for n in (100, 90, 80, 70, 60))
            + record.author_rest_share, 1.0, places=4,
        )

    def test_a_file_inside_the_cap_reports_no_remainder_at_all(self):
        """The other half of the field: 0.0 means *the cap did not fire*, not
        "the rest of the file is nobody's".  A two-author file has no omitted
        authors, and a residual drawn at zero beside a complete bar would be a
        pie chart with an empty slice labelled "everyone else"."""
        analysis, record = self._shared()
        self.assertEqual(len(record.authors), 2)
        self.assertLess(len(record.author_shares), owners.MAX_AUTHOR_SHARES)
        self.assertEqual(record.author_rest_share, 0.0)
        self.assertAlmostEqual(
            record.author_rest_share, 1.0 - sum(s for _, s in record.author_shares), places=4
        )

    def test_the_residual_reads_the_filtered_denominator_and_leaves_the_other_alone(self):
        """The residual belongs to the `author_shares` denominator, so adding a
        negative entry -- the one input on which the two deliberate
        denominators part company -- must move neither `author_shares` nor
        `author_rest_share`, while `ownership_share` moves to 1.25.  A residual
        computed over the unfiltered denominator would have made the two agree
        again, which is the collapse this module is written to prevent."""
        analysis, record = self._shared()
        before_shares = list(record.author_shares)
        before_rest = record.author_rest_share
        record.authors["Departed Ghost"] = -8
        owners.finalize_owners(analysis, analysis.git)
        unfiltered = FileGit(authors=record.authors).ownership_share()
        self.assertAlmostEqual(unfiltered, 1.25, places=6, msg="the unfiltered share moved")
        self.assertEqual(record.author_shares, before_shares, "the bar is unchanged")
        self.assertEqual(record.author_rest_share, before_rest, "the residual is unchanged")
        self.assertNotAlmostEqual(unfiltered, dict(record.author_shares)["Ada Lovelace"], places=3)


class OwnershipGiniTests(unittest.TestCase):
    """`ownership_gini` is a Gini coefficient, so it is a *concentration*, not
    an entropy: one author who wrote all of it is 1.0 (as concentrated as
    authorship gets) and an even split is 0.0.  Anything named "entropy" reads
    the ends the other way round, so the ends are pinned here.
    """

    def test_the_ends(self):
        self.assertEqual(ownership_gini([]), 0.0, "no authorship: no distribution to spread")
        self.assertEqual(ownership_gini([0.0, 0.0]), 0.0, "nothing anyone actually wrote")
        self.assertEqual(ownership_gini([10.0]), 1.0, "one author: as concentrated as it gets")
        self.assertEqual(ownership_gini([5.0, 5.0]), 0.0, "an even split: not concentrated at all")
        self.assertEqual(ownership_gini([1, 1, 1, 1]), 0.0)

    def test_a_ninety_ten_split_is_between_the_two(self):
        skewed = ownership_gini([9.0, 1.0])
        self.assertTrue(0.0 < skewed < 1.0, skewed)
        # And it is the same number whichever author holds the 90%.
        self.assertEqual(ownership_gini([1.0, 9.0]), skewed)

    def test_more_concentrated_is_a_higher_number(self):
        ladder = [ownership_gini(shares)
                  for shares in ([1, 1, 1], [2, 1], [3, 1], [9, 1], [19, 1], [99, 1])]
        for lower, higher in zip(ladder, ladder[1:]):
            self.assertLess(lower, higher, f"{lower} should be below {higher}")

    def test_it_is_scale_free(self):
        self.assertEqual(ownership_gini([9, 1]), ownership_gini([900, 100]))

    def test_a_zero_entry_does_not_change_it(self):
        self.assertEqual(ownership_gini([9, 1, 0]), ownership_gini([9, 1]))


def _last_commit(git, rel: str) -> float:
    """When a file was last touched, which is the repository's head here."""
    return git.files[rel].last_ts


class HeadcountTests(TempRepoCase):
    """"Many cooks" is a claim about *people*, so it needs a number of people.

    Neither of the two numbers the city already ships can answer it, and the
    two failure modes are different:

    - `architecture.top_share` is one author's share of **decayed lines**, so
      nine people at 11% each and two at 50% each are both "no leader";
    - `owners.folder_ownership_gini` is the *shape* of the distribution, so two
      people at 50/50 and nine at 11% are both perfectly even and both read
      0.0 -- a gini cannot see a headcount at all.

    `owners.folder_authors` is the headcount, and `folder_recent_authors` is the
    same count over the quarter the signal names, measured from git's own
    last-touch stamps rather than out of 30-day buckets. The threshold itself
    and the legend row that promises it are `architecture.py`'s and
    `emit.py`'s; this pins the measurement those two have to be written against,
    and pins the strict `>` they already use, on real history.
    """

    def _people(self, prefix: str, count: int) -> list[tuple[str, str]]:
        return [("%s %d" % (prefix, i), "%s%d@example.com" % (prefix.lower(), i))
                for i in range(count)]

    def _city(self):
        repo = self.scratch()
        _init(repo)
        # Head is the last commit below: 2024-03-25, so "recent" is anything
        # within RECENT_AUTHOR_DAYS of that date, measured from the repository's
        # own newest commit and never from the wall clock.
        head = "2024-03-25T10:00:00+00:00"

        def first(rel, who, lines, date):
            _write(repo, rel, _lines(lines, "l"))
            git_commit(repo, "%s writes %s" % (who[0], rel), author=who[0],
                       email=who[1], date=date)

        def again(rel, who, lines, date):
            _touch(repo, rel, _lines(lines, "l"), "%s adds to %s" % (who[0], rel), who, date)

        # oven/: two people, evenly, and only one of them still turning up.
        ada, grace = self._people("Ada", 1)[0], self._people("Grace", 1)[0]
        first("oven/pan.py", ada, 10, "2023-12-01T10:00:00+00:00")
        again("oven/pan.py", grace, 10, "2024-03-15T10:00:00+00:00")
        # stove/: nine people, evenly, every one of them long gone.
        for i, who in enumerate(self._people("Cook", 9)):
            if i == 0:
                first("stove/hob.py", who, 1, "2023-12-05T10:00:00+00:00")
            else:
                again("stove/hob.py", who, 1, "2023-12-%02dT10:00:00+00:00" % (i + 5))
        # kitchen/: exactly five recent people and no leader -- which the rule
        # in architecture.py:472 calls *not* many cooks, because it is `>`.
        for i, who in enumerate(self._people("Fresh", 5)):
            if i == 0:
                first("kitchen/knife.py", who, 1, "2024-03-20T10:00:00+00:00")
            else:
                again("kitchen/knife.py", who, 1, "2024-03-%02dT10:00:00+00:00" % (20 + i))
        # galley/: six, and the sixth is the head commit itself.
        for i, who in enumerate(self._people("Chef", 6)):
            if i == 0:
                first("galley/spatula.py", who, 1, "2024-03-22T10:00:00+00:00")
            elif i == 5:
                again("galley/spatula.py", who, 1, head)
            else:
                again("galley/spatula.py", who, 1, "2024-03-%02dT10:00:00+00:00" % (22 + i))
        return self.build_city(repo, district_depth=1)

    def test_only_a_headcount_separates_two_people_from_nine(self):
        analysis, _layout, _result = self._city()
        headcount = owners.folder_authors(analysis)
        gini = analysis.folder_ownership_gini
        self.assertEqual(headcount["oven"], 2)
        self.assertEqual(headcount["stove"], 9)
        # Both folders are *perfectly* even, so the shape is identical: 0.0
        # cannot tell a pair from a committee of nine. This is why "many cooks"
        # cannot be read off the folder gini.
        self.assertEqual(gini["oven"], 0.0)
        self.assertEqual(gini["stove"], 0.0)
        self.assertNotEqual(headcount["oven"], headcount["stove"])
        # And the top share -- a share of decayed lines, architecture's number --
        # reads as "no leader" in both, which is the other half of the point.
        deps = analysis.architecture.districts
        self.assertLess(deps["oven"].top_share, 0.6)
        self.assertLess(deps["stove"].top_share, 0.4)
        self.assertFalse(deps["oven"].many_cooks and deps["stove"].many_cooks)

    def test_the_recent_headcount_is_measured_over_the_quarter_it_names(self):
        analysis, _layout, _result = self._city()
        recent = owners.folder_recent_authors(analysis)
        self.assertEqual(owners.RECENT_AUTHOR_DAYS, 90.0, "three months, stated once")
        self.assertEqual(analysis.git.last_ts, _last_commit(analysis.git, "galley/spatula.py"),
                         "the head is the newest commit, as the decay assumes")
        # Only Grace touched the oven inside the window; all nine of the stove's
        # writers are a quarter of an hour... a season away.
        self.assertEqual(recent["oven"], 1, "grace is the only one still turning up")
        self.assertEqual(recent["stove"], 0, "nine people, none of them recent")

        self.assertEqual(recent["kitchen"], 5)
        self.assertEqual(recent["galley"], 6)
        # The all-time headcount is a different question and says so.
        self.assertEqual(owners.folder_authors(analysis)["stove"], 9)
        # The window is the same one architecture.py:458 counts out of 30-day
        # buckets, so the two agree on dates that are not near a bucket edge.
        deps = analysis.architecture.districts
        for key in ("oven", "stove", "kitchen", "galley"):
            self.assertEqual(recent[key], deps[key].recent_authors, key)

    def test_five_people_this_quarter_is_not_many_cooks(self):
        """The threshold is a strict `>`, so the kitchen's five recent authors
        with no leader is the case the name gets wrong in the reader's head:
        `architecture.py:472` is `recent_authors > MANY_COOKS_AUTHORS`, and the
        sixth author in the galley is what turns the same folder into a finding.
        Pinned here because the rule is not mine to change and a future `>=`
        would quietly re-label every five-person team in the city."""
        analysis, _layout, _result = self._city()
        deps = analysis.architecture.districts
        self.assertEqual(owners.folder_authors(analysis)["kitchen"], 5)
        self.assertEqual(deps["kitchen"].recent_authors, 5)
        self.assertLess(deps["kitchen"].top_share, 0.4, "no leader either")
        self.assertFalse(deps["kitchen"].many_cooks, "five is not more than five")
        self.assertEqual(owners.folder_authors(analysis)["galley"], 6)
        self.assertEqual(deps["galley"].recent_authors, 6)
        self.assertTrue(deps["galley"].many_cooks, "six is")


class OwnershipGiniRepoTests(TempRepoCase):
    def _city(self):
        repo = self.scratch()
        _init(repo)
        # One folder one person wrote all of; one folder two people wrote
        # equally, line for line.
        _write(repo, "solo/house.py", _lines(10, "ada"))
        git_commit(repo, "ada writes it", author=ADA[0], email=ADA[1], date="2024-01-01T10:00:00+00:00")
        _write(repo, "pair/wide.py", _lines(10, "ada"))
        git_commit(repo, "ada writes half", author=ADA[0], email=ADA[1], date="2024-02-01T10:00:00+00:00")
        _touch(repo, "pair/wide.py", _lines(10, "grace"), "grace writes the other half",
               GRACE, "2024-03-01T10:00:00+00:00")
        # The same two people again, but not evenly: the file-level gini and
        # the folder roll-up are then both between the two ends.
        _write(repo, "pair/narrow.py", _lines(9, "ada"))
        git_commit(repo, "ada writes narrow", author=ADA[0], email=ADA[1],
                   date="2024-03-01T10:00:00+00:00")
        _touch(repo, "pair/narrow.py", _lines(1, "grace"), "grace drops in",
               GRACE, "2024-04-01T10:00:00+00:00")
        return self.build_city(repo, district_depth=1)

    def test_the_field_is_filled_per_file_and_per_folder(self):
        analysis, _layout, _result = self._city()
        by = {f.rel: f for f in analysis.files}
        self.assertEqual(by["solo/house.py"].ownership_gini, 1.0)
        self.assertEqual(by["pair/wide.py"].ownership_gini, 0.0)
        self.assertTrue(0.0 < by["pair/narrow.py"].ownership_gini < 1.0)
        # The folder number is a roll-up of the same added lines, keyed by the
        # file's parent path, "" at the root.
        self.assertEqual(analysis.folder_ownership_gini["solo"], 1.0)
        self.assertTrue("pair" in analysis.folder_ownership_gini)
        # `pair` holds 19 of Ada's lines against Grace's 11, so the folder is
        # concentrated even though one of its two files is perfectly shared.
        self.assertGreater(analysis.folder_ownership_gini["pair"], 0.0)
        self.assertLess(analysis.folder_ownership_gini["pair"], 1.0)

    def test_a_file_nobody_committed_to_has_no_gini_to_report(self):
        repo = self.scratch()
        _init(repo)
        _write(repo, "one/committed.py", _lines(5, "ada"))
        git_commit(repo, "one file", author=ADA[0], email=ADA[1], date="2024-01-01T10:00:00+00:00")
        # Written after the commit: a building git has nothing to say about.
        _write(repo, "two/untracked.py", _lines(5, "ada"))
        analysis, _layout, _result = self.build_city(repo, district_depth=1)
        by = {f.rel: f for f in analysis.files}
        self.assertEqual(by["one/committed.py"].ownership_gini, 1.0)
        self.assertEqual(by["two/untracked.py"].ownership_gini, 0.0)
        self.assertEqual(by["two/untracked.py"].authors, {})

    def _deep_repo(self) -> str:
        """A repository whose districts are named one level *above* any file.

        Every file sits in a subfolder, so a roll-up keyed by a file's immediate
        parent has no entry at all for the district the layout names -- and the
        root file is the other half: the roll-up called it "", the layout calls
        it "(root)", and a lookup under the name the city draws would miss.
        """
        repo = self.scratch()
        _init(repo)
        _write(repo, "zion.py", _lines(10, "ada"))
        git_commit(repo, "ada writes the entry point", author=ADA[0], email=ADA[1],
                   date="2024-01-01T10:00:00+00:00")
        _write(repo, "deep/nest/one.py", _lines(10, "ada"))
        git_commit(repo, "ada writes one", author=ADA[0], email=ADA[1],
                   date="2024-02-01T10:00:00+00:00")
        _touch(repo, "deep/nest/two.py", _lines(10, "grace"), "grace writes two",
               GRACE, "2024-03-01T10:00:00+00:00")
        return repo

    def test_folder_gini_reaches_every_district_key(self):
        """The shape of a folder's authorship is computed on every build and
        read by nothing, because the roll-up could not be read by the district
        record even if something tried: it was keyed by a file's *immediate*
        parent, so it had no entry for a district named one level up, and none
        for the root district, which this called "" and the layout calls
        "(root)". This is the property the emitter needs and the one
        `analyzer/emit.py` does not yet read: for every district the city
        actually draws, the roll-up holds that district's own shape over that
        district's own members' added lines, so filling `districts[]` is a
        lookup rather than a second pass over the history.
        """
        analysis, layout, result = self.build_city(self._deep_repo(), district_depth=1)
        roll_up = analysis.folder_ownership_gini
        members_by_key: dict[str, list] = {}
        for record in analysis.files:
            members_by_key.setdefault(record.district, []).append(record)
        drawn = {d.key for d in layout.districts}
        self.assertIn("deep", drawn, "the city draws the folder, not the subfolder")
        self.assertIn(ROOT_DISTRICT, drawn, "and it draws the repository root")
        checked = 0
        for key in sorted(drawn):
            members = members_by_key.get(key, [])
            if not any(record.authors for record in members):
                continue  # a district nothing was committed to has no shape
            self.assertIn(key, roll_up, f"district {key!r} has authorship and no roll-up entry")
            self.assertEqual(
                roll_up[key],
                ownership_gini([lines for record in members
                                for lines in record.authors.values() if lines > 0]),
                f"district {key!r}",
            )
            checked += 1
        self.assertEqual(checked, 2, "the root district and the deep one, both read")
        # The two numbers themselves, spelled out.
        self.assertEqual(roll_up[ROOT_DISTRICT], 1.0, "one file, one author")
        self.assertEqual(roll_up["deep"], 0.0, "two files, two authors, ten lines each")
        # The root is named the way the city names it, so a lookup under the
        # district key is the one that hits.
        self.assertNotIn("", roll_up, 'the old "" root key is gone, not duplicated')

    def test_the_roll_up_holds_every_key_a_district_can_be_drawn_under(self):
        """`layout.district_key` truncates a file's directory to at most
        `depth` segments, and the depth is chosen per repository *after* this
        module has run -- so the roll-up cannot know which one it will be
        asked for, and must carry all of them. Same history, depth 1 and depth
        2, one roll-up, both sets of keys present."""
        repo = self._deep_repo()
        for depth, expected in ((1, {"deep", ROOT_DISTRICT}), (2, {"deep/nest", ROOT_DISTRICT})):
            analysis, layout, _result = self.build_city(repo, district_depth=depth)
            drawn = {d.key for d in layout.districts}
            self.assertTrue(expected <= drawn, f"depth {depth}: {sorted(drawn)}")
            for key in expected:
                self.assertIn(key, analysis.folder_ownership_gini, f"depth {depth}: {key!r}")
            # Every key a district could be drawn under is present, not just
            # the one this depth happened to choose.
            for rel in ("deep/nest/one.py", "zion.py"):
                for key in owners.folder_keys(rel):
                    self.assertIn(key, analysis.folder_ownership_gini, key)
            self.assertEqual(analysis.folder_ownership_gini["deep/nest"], 0.0)
        self.assertEqual(owners.folder_keys("zion.py"), [ROOT_DISTRICT])
        self.assertEqual(owners.folder_keys("a/b/c/d.py"), ["a", "a/b", "a/b/c"])


class SoleTenantTests(TempRepoCase):
    """Pinned behaviour (S12): bus-factor-1, and the two bounds that decide it.

    The share stays the gate -- the legend means exactly ">= 90% of the lines" --
    and the gini is a companion, not a replacement, so neither bound may drift.
    """

    def _city(self):
        repo = self.scratch()
        _init(repo)
        # Three commits, all Ada: >= 0.9 and >= 3 commits.
        _write(repo, "pkg/solo.py", _lines(4, "a1"))
        git_commit(repo, "solo 1", author=ADA[0], email=ADA[1], date="2024-01-01T10:00:00+00:00")
        _touch(repo, "pkg/solo.py", _lines(4, "a2"), "solo 2", ADA, "2024-01-02T10:00:00+00:00")
        _touch(repo, "pkg/solo.py", _lines(4, "a3"), "solo 3", ADA, "2024-01-03T10:00:00+00:00")
        # Three commits, 12 of 17 lines: under the share bound.
        _write(repo, "pkg/mostly.py", _lines(4, "m1"))
        git_commit(repo, "mostly 1", author=ADA[0], email=ADA[1], date="2024-01-04T10:00:00+00:00")
        _touch(repo, "pkg/mostly.py", _lines(4, "m2"), "mostly 2", ADA, "2024-01-05T10:00:00+00:00")
        _touch(repo, "pkg/mostly.py", _lines(4, "m3"), "mostly 3", ADA, "2024-01-06T10:00:00+00:00")
        _touch(repo, "pkg/mostly.py", _lines(5, "g1"), "mostly, grace weighs in",
               GRACE, "2024-01-07T10:00:00+00:00")
        # Two commits, all Ada: over the share bound, under the commit bound.
        _write(repo, "pkg/twice.py", _lines(4, "t1"))
        git_commit(repo, "twice 1", author=ADA[0], email=ADA[1], date="2024-01-08T10:00:00+00:00")
        _touch(repo, "pkg/twice.py", _lines(4, "t2"), "twice 2", ADA, "2024-01-09T10:00:00+00:00")
        return self.build_city(repo, district_depth=1)

    def test_sole_tenant_fires_only_inside_both_bounds(self):
        analysis, _layout, _result = self._city()
        by = {f.rel: f for f in analysis.files}
        self.assertTrue(analysis.flags.authorship, "two authors, or the gate is off")
        self.assertTrue(by["pkg/solo.py"].sole_tenant)
        self.assertEqual(by["pkg/solo.py"].commits, 3)
        self.assertEqual(by["pkg/solo.py"].ownership_share, 1.0)

        self.assertFalse(by["pkg/mostly.py"].sole_tenant, "12 of 17 lines is under 90%")
        self.assertEqual(by["pkg/mostly.py"].commits, 4)
        self.assertAlmostEqual(by["pkg/mostly.py"].ownership_share, 12 / 17, places=3)

        self.assertFalse(by["pkg/twice.py"].sole_tenant, "two commits is under the commit bound")
        self.assertEqual(by["pkg/twice.py"].commits, 2)
        self.assertEqual(by["pkg/twice.py"].ownership_share, 1.0)

    def test_the_bounds_are_the_ones_the_legend_prints(self):
        from analyzer import metrics

        self.assertEqual(metrics.SOLE_TENANT_SHARE, 0.9)
        self.assertEqual(metrics.SOLE_TENANT_MIN_COMMITS, 3)
        self.assertEqual(owners.ALIGNED_SHARE, 0.10)


class ExpertRankingTests(TempRepoCase):
    """`experts` is "who to ask", with a 180-day half-life on the last time each
    author touched *this file*.  It is not `author_shares` re-sorted, and the
    discount is measured from the repository's own newest commit, so the same
    clone ranks the same people on any day.
    """

    def _city(self):
        repo = self.scratch()
        _init(repo)
        # lib/core.py: Ada wrote ten lines three years before the head, Grace
        # wrote ten lines a year before it.  Equal lines, unequal recency.
        _write(repo, "lib/core.py", _lines(10, "ada"))
        git_commit(repo, "ada writes core", author=ADA[0], email=ADA[1], date="2023-01-01T10:00:00+00:00")
        _touch(repo, "lib/core.py", _lines(10, "grace"), "grace takes over core",
               GRACE, "2025-01-01T10:00:00+00:00")
        # lib/legacy.py: nobody has touched it in years, and the two people
        # who wrote it are both long gone -- but one less long than the other.
        _write(repo, "lib/legacy.py", _lines(30, "ada"))
        git_commit(repo, "ada writes legacy", author=ADA[0], email=ADA[1], date="2023-01-02T10:00:00+00:00")
        _touch(repo, "lib/legacy.py", _lines(4, "grace"), "grace patches legacy",
               GRACE, "2025-06-01T10:00:00+00:00")
        # lib/hot.py: Ada wrote it and has just written it again.
        _write(repo, "lib/hot.py", _lines(10, "ada"))
        git_commit(repo, "ada writes hot", author=ADA[0], email=ADA[1], date="2025-01-02T10:00:00+00:00")
        _touch(repo, "lib/hot.py", _lines(2, "ada2"), "ada maintains hot",
               ADA, "2026-01-01T10:00:00+00:00")
        return self.build_city(repo, district_depth=1)

    def test_a_recent_committer_outranks_an_equally_productive_older_one(self):
        analysis, _layout, _result = self._city()
        record = {f.rel: f for f in analysis.files}["lib/core.py"]
        self.assertEqual(dict(record.authors), {"Ada Lovelace": 10, "Grace Hopper": 10})
        self.assertEqual([name for name, _ in record.experts], ["Grace Hopper", "Ada Lovelace"])
        share = dict(record.experts)
        self.assertGreater(share["Grace Hopper"], share["Ada Lovelace"])
        # Three years of being away is about six half-lives, so almost none of
        # Ada's ten lines survive: 10 * 0.5 ** (1096 / 180) / (10 + that).
        away = (analysis.git.last_ts - analysis.git.files["lib/core.py"].author_last["Ada Lovelace"]) / 86400.0
        self.assertGreater(away, 2 * EXPERT_HALF_LIFE_DAYS)
        self.assertLess(share["Ada Lovelace"], 0.1)
        # author_shares does not discount anything, and still ranks Ada first.
        self.assertEqual(dict(record.author_shares)["Ada Lovelace"], 0.5)

    def test_a_file_nobody_has_touched_recently_does_not_name_the_departed_author_first(self):
        analysis, _layout, _result = self._city()
        record = {f.rel: f for f in analysis.files}["lib/legacy.py"]
        # 30 lines from three years ago against 4 lines from seven months ago:
        # whoever wrote the most lines is not the one to ask.
        self.assertEqual(dict(record.authors), {"Ada Lovelace": 30, "Grace Hopper": 4})
        self.assertEqual([name for name, _ in record.experts], ["Grace Hopper", "Ada Lovelace"])
        self.assertEqual([name for name, _ in record.author_shares], ["Ada Lovelace", "Grace Hopper"])
        self.assertNotEqual([name for name, _ in record.experts],
                            [name for name, _ in record.author_shares],
                            "the recency-weighted list must not be the raw one re-sorted")

    def test_a_maintained_file_still_names_its_founder(self):
        analysis, _layout, _result = self._city()
        record = {f.rel: f for f in analysis.files}["lib/hot.py"]
        self.assertEqual([name for name, _ in record.experts], ["Ada Lovelace"])
        self.assertAlmostEqual(dict(record.experts)["Ada Lovelace"], 1.0, places=3)

    def test_a_file_nobody_wrote_names_nobody(self):
        repo = self.scratch()
        _init(repo)
        _write(repo, "one/committed.py", _lines(4, "a"))
        git_commit(repo, "one file", author=ADA[0], email=ADA[1], date="2024-01-01T10:00:00+00:00")
        _write(repo, "two/untracked.py", _lines(4, "a"))
        analysis, _layout, _result = self.build_city(repo, district_depth=1)
        by = {f.rel: f for f in analysis.files}
        self.assertEqual([name for name, _ in by["one/committed.py"].experts], ["Ada Lovelace"])
        self.assertEqual(by["two/untracked.py"].experts, [])
        self.assertEqual(by["two/untracked.py"].expert_scores, {})

    def test_expert_scores_are_measured_from_the_repository_head(self):
        """Not from the wall clock: "now" is the newest commit in the
        repository, so a five-year-old clone still calls its own newest file
        fresh, and the same clone ranks the same people on any day.
        """
        analysis, _layout, _result = self._city()
        by = {f.rel: f for f in analysis.files}
        head = analysis.git.last_ts
        # lib/hot.py was last touched by the commit that *is* the head, so its
        # author is not discounted at all: 12 lines in, 12 points out.
        self.assertEqual(head - analysis.git.files["lib/hot.py"].author_last["Ada Lovelace"], 0.0)
        self.assertAlmostEqual(by["lib/hot.py"].expert_scores["Ada Lovelace"], 12.0, places=6)
        # lib/core.py's Grace made the head too, but Ada is a year behind her.
        away = (head - analysis.git.files["lib/core.py"].author_last["Grace Hopper"]) / 86400.0
        self.assertEqual(away, 365.0)
        self.assertAlmostEqual(by["lib/core.py"].expert_scores["Grace Hopper"],
                               10.0 * 0.5 ** (away / EXPERT_HALF_LIFE_DAYS), places=6)


class CodeownersTests(TempRepoCase):
    def _repo(self, codeowners: str) -> str:
        repo = self.scratch()
        _init(repo)
        _write(repo, "CODEOWNERS", codeowners)
        _write(repo, "src/core.py", _lines(10, "ada"))
        git_commit(repo, "ada writes core", author=ADA[0], email=ADA[1], date="2023-01-01T10:00:00+00:00")
        _write(repo, "web/app.js", _lines(8, "ada"))
        git_commit(repo, "ada writes the web", author=ADA[0], email=ADA[1], date="2023-02-01T10:00:00+00:00")
        _write(repo, "web/legacy/old.js", _lines(6, "ada"))
        _write(repo, "docs/guide.py", _lines(4, "ada"))
        git_commit(repo, "ada writes the rest", author=ADA[0], email=ADA[1], date="2023-03-01T10:00:00+00:00")
        # Grace commits to this repository -- so she resolves to a real author --
        # but never to any of the files CODEOWNERS names her for, and she left
        # two years before the head.
        _write(repo, "notes.txt", "handed over\n")
        git_commit(repo, "ada hands over", author=ADA[0], email=ADA[1], date="2023-04-01T10:00:00+00:00")
        _touch(repo, "notes.txt", "\ngrace was here\n", "grace tidies the notes",
               GRACE, "2023-05-01T10:00:00+00:00")
        _touch(repo, "notes.txt", "\ngrace signs off\n", "grace signs off",
               GRACE, "2024-05-01T10:00:00+00:00")
        # Ada carries on without her, so the head is well past Grace's last day.
        _touch(repo, "notes.txt", "\nada takes it from here\n", "ada takes over",
               ADA, "2025-01-01T10:00:00+00:00")
        return repo

    def _city(self, codeowners: str):
        return self.build_city(self._repo(codeowners), district_depth=1)

    def test_patterns_follow_gitignore_semantics(self):
        rules = parse_codeowners(
            "# a comment\n"
            "*.js @ada\n"
            "/docs/ @docs-team\n"
            "web/ @grace\n"
            "web/legacy/ @ada\n"
            "secrets/          # a rule with no owners: explicitly unowned\n"
        )
        self.assertEqual(owners_for("src/anything.js", rules), ["@ada"], "unanchored glob anywhere")
        self.assertEqual(owners_for("web/app.js", rules), ["@grace"], "last match wins")
        self.assertEqual(owners_for("web/legacy/old.js", rules), ["@ada"], "last match wins again")
        self.assertEqual(owners_for("docs/guide.py", rules), ["@docs-team"], "anchored to the root")
        self.assertEqual(owners_for("src/docs/guide.py", rules), None, "anchored means the root only")
        self.assertEqual(owners_for("secrets/keys.py", rules), [], "a rule with no owners")
        self.assertIsNone(owners_for("src/core.py", rules), "no rule covers it")
        # Comments, blank lines and `[section]` markers are not rules.
        self.assertEqual(len(parse_codeowners("[Team]\n\n# nothing\n")), 0)
        self.assertEqual(len(parse_codeowners("*.py @ada  # trailing comment\n")), 1)
        self.assertEqual(owners_for("x.py", parse_codeowners("*.py @ada # trailing comment\n")), ["@ada"])

    def test_the_file_is_named_by_the_last_matching_rule(self):
        analysis, _layout, _result = self._city(
            "*.js @ada\nweb/ @grace\nweb/legacy/ @ada\n"
        )
        by = {f.rel: f for f in analysis.files}
        self.assertTrue(analysis.flags.codeowners)
        self.assertEqual(analysis.codeowners_path, "CODEOWNERS")
        self.assertEqual(by["web/app.js"].declared_owners, ["@grace"])
        self.assertEqual(by["web/legacy/old.js"].declared_owners, ["@ada"])

    def test_a_departed_individual_whose_commits_are_elsewhere_is_drift(self):
        analysis, _layout, _result = self._city("web/ @grace\n")
        by = {f.rel: f for f in analysis.files}
        record = by["web/app.js"]
        self.assertEqual(record.declared_owners, ["@grace"])
        self.assertTrue(record.owner_drift,
                        "grace commits to the repository but wrote none of this file")
        # She really is a real author, and she really is gone: both facts are
        # what separate "drift" from "we cannot tell who this is".
        self.assertIn("Grace Hopper", analysis.git.authors)
        away = (analysis.git.last_ts - analysis.git.author_last_ts["Grace Hopper"]) / 86400.0
        self.assertGreater(away, 180.0)
        # A file she is not named for is not drifted.
        self.assertFalse(by["src/core.py"].owner_drift)

    def test_teams_are_never_drifted(self):
        analysis, _layout, _result = self._city("web/ @web-team\ndocs/ @acme/docs-team\n")
        by = {f.rel: f for f in analysis.files}
        # Team membership is not in git history, so there is no way to say the
        # team is wrong about a file -- it must not be called drifted.
        for rel in ("web/app.js", "docs/guide.py"):
            self.assertTrue(by[rel].declared_owners, rel)
            self.assertFalse(by[rel].owner_drift, rel)
        # One real writer among the named owners is enough: the rule holds when
        # *anyone* it names wrote some of the file, whoever the real owner is.
        analysis, _layout, _result = self._city("web/ @grace @ada\n")
        self.assertFalse({f.rel: f for f in analysis.files}["web/app.js"].owner_drift)

    def test_a_path_no_rule_covers_is_unowned(self):
        analysis, _layout, _result = self._city("web/ @grace\n")
        by = {f.rel: f for f in analysis.files}
        self.assertEqual(by["src/core.py"].declared_owners, [])
        self.assertTrue(by["src/core.py"].is_unowned)
        self.assertFalse(by["src/core.py"].owner_drift, "unowned is not drifted")

    def test_no_codeowners_means_no_ownership_questions(self):
        repo = self.scratch()
        _init(repo)
        _write(repo, "src/core.py", _lines(10, "ada"))
        git_commit(repo, "initial", author=ADA[0], email=ADA[1], date="2024-01-01T10:00:00+00:00")
        analysis, _layout, result = self.build_city(repo, district_depth=1)
        self.assertFalse(analysis.flags.codeowners)
        self.assertEqual(analysis.codeowners_path, "")
        self.assertFalse(any(f.owner_drift or f.is_unowned for f in analysis.files))
        legend = {entry["id"]: entry for entry in result.manifest["legend"]}
        self.assertFalse(legend["codeowners"]["enabled"])

    def test_a_codeowners_with_no_rules_disables_drift_and_says_so(self):
        analysis, _layout, _result = self._city("# everyone is responsible\n")
        self.assertEqual(analysis.codeowners_path, "CODEOWNERS")
        self.assertFalse(analysis.flags.codeowners)
        self.assertTrue(any("CODEOWNERS has no rules" in note for note in analysis.flags.notes),
                        analysis.flags.notes)
        self.assertFalse(any(f.owner_drift for f in analysis.files))

    def test_a_declared_owner_who_wrote_a_little_is_still_aligned(self):
        """Drift is not "the declared owner did not write most of it": it is
        "the declared owner wrote none of it" -- with a floor of
        `ALIGNED_SHARE` of the lines.
        """
        repo = self.scratch()
        _init(repo)
        _write(repo, "CODEOWNERS", "* @grace\n")
        _write(repo, "src/core.py", _lines(10, "ada"))
        git_commit(repo, "ada writes core", author=ADA[0], email=ADA[1], date="2024-01-01T10:00:00+00:00")
        _touch(repo, "src/core.py", _lines(2, "grace"), "grace reviews it",
               GRACE, "2024-02-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo, district_depth=1)
        record = {f.rel: f for f in analysis.files}["src/core.py"]
        grace_share = record.authors["Grace Hopper"] / sum(record.authors.values())
        self.assertAlmostEqual(grace_share, 1 / 6, places=3)
        self.assertGreaterEqual(grace_share, ALIGNED_SHARE,
                                "she wrote more than the alignment floor, so the rule still holds")
        self.assertNotEqual(record.primary_author, "Grace Hopper", "ada wrote most of it")
        self.assertFalse(record.owner_drift, "the declared owner wrote some of it")


class IdentityResolutionTests(TempRepoCase):
    """A handle in a CODEOWNERS file is a GitHub login, a display name or an
    email address, and git records names and whatever address each person
    happened to commit with.  All four spellings of one person have to land on
    the same author, including GitHub's `id+login@users.noreply.github.com`.
    """

    NOREPLY = "12345+ada@users.noreply.github.com"

    def _repo(self) -> str:
        repo = self.scratch()
        _init(repo)
        _write(repo, "CODEOWNERS", "* @ada\n")
        _write(repo, "src/core.py", _lines(10, "ada"))
        # First commit: her ordinary address.  Second: the noreply form, which
        # is what you get when you turn on "keep my email private".
        git_commit(repo, "ada writes core", author=ADA[0], email=ADA[1],
                   date="2024-01-01T10:00:00+00:00")
        _touch(repo, "src/core.py", _lines(4, "ada2"), "ada keeps going",
               (ADA[0], self.NOREPLY), "2024-02-01T10:00:00+00:00")
        return repo

    def test_name_email_and_noreply_all_resolve_to_one_author(self):
        analysis, _layout, _result = self.build_city(self._repo(), district_depth=1)
        keys = owners._identity_keys(analysis.git)
        for handle in ("@ada", "@Ada", "@Ada Lovelace", "@ada-lovelace", "@ada_lovelace",
                       "@ada@example.com", "@" + self.NOREPLY):
            self.assertEqual(resolve_owner(handle, keys), "Ada Lovelace", handle)
        self.assertIsNone(resolve_owner("@acme/team", keys), "a team is not in the history")
        self.assertIsNone(resolve_owner("@nobody", keys), "an unknown handle is not guessed at")

    def test_the_two_addresses_are_one_person_in_the_ownership_numbers(self):
        analysis, _layout, _result = self.build_city(self._repo(), district_depth=1)
        record = {f.rel: f for f in analysis.files}["src/core.py"]
        self.assertEqual(list(record.authors), ["Ada Lovelace"], "one person, one author entry")
        self.assertEqual(record.authors["Ada Lovelace"], 14)
        self.assertEqual(record.ownership_share, 1.0)
        self.assertEqual(analysis.git.author_emails["Ada Lovelace"],
                         {"ada@example.com", self.NOREPLY})

    def test_a_noreply_only_author_still_settles_its_owner(self):
        """The end of the chain: the identity rule is what stops a private
        address from turning every file its author wrote into drift.
        """
        repo = self.scratch()
        _init(repo)
        _write(repo, "CODEOWNERS", "* @ada\n")
        _write(repo, "src/core.py", _lines(10, "ada"))
        _write(repo, "notes.txt", "handed over\n")
        git_commit(repo, "ada writes core", author=ADA[0], email=self.NOREPLY,
                   date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo, district_depth=1)
        by = {f.rel: f for f in analysis.files}
        self.assertTrue(analysis.flags.codeowners)
        self.assertEqual(by["src/core.py"].declared_owners, ["@ada"])
        self.assertFalse(by["src/core.py"].owner_drift)
        self.assertFalse(by["notes.txt"].is_unowned, "a path the rule does cover is owned")


if __name__ == "__main__":
    unittest.main()
