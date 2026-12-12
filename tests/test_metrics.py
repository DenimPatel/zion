"""Direct pins for the sizing and degeneration rules in `metrics.py` (#139).

These are the function-level gaps acceptance 1 names: `compute_flags`' five
thresholds decide which legend entries a degenerate repository gets, and
`height_for`/`footprint_for`/`archetype_for`/`assign_code_archetypes` decide
every building's dimensions and silhouette -- all previously covered only
indirectly through whole-city builds, where a threshold off by one moved a
legend entry without naming the line.

Every expected value below is computed by hand from the formulas in
`analyzer/metrics.py` *before* the assertion is written, and the hand
arithmetic is quoted in the comment beside it.  A value that cannot be
derived by hand does not belong in this file.

Where the issue asked for "binary artefact height `12 + min(28, ...)`": that
formula is not in `height_for` -- `height_for` returns 0.0 for a binary
(`metrics.py:179-180`) and the monument height is assigned in `_analyze`
(`metrics.py:728-729`).  Both halves are pinned: the direct 0.0 here, and the
monument formula through a real build in `BinaryMonumentHeightTests`.
"""

from __future__ import annotations

import math
import os
import unittest

from support import TempRepoCase, git_commit

from analyzer import metrics
from analyzer.gitmeta import FileGit, GitIndex


def _git_index(authors=(), active_dates=0, commit_count=0, max_eligible=0,
               eligible_commits=0, coupling=None, bulk_commits=0, birth_days=()):
    """A `GitIndex` with exactly the counters a gate reads, and no other state.

    `compute_flags` reads five numbers off the index (`author_count`,
    `active_dates`, `commit_count`, `max_eligible_commit_files`,
    `eligible_commits`, `coupling`) plus per-file `first_ts` for birth days;
    setting those fields directly is the minimal honest fixture -- the same
    counters `read_git_index` would fill, with the git subprocess left out
    because the thresholds, not the log parser, are under test.  The log
    parser's own counters are pinned end-to-end in `test_gitmeta.py`.
    """
    index = GitIndex(available=True)
    index.authors = {name: 1 for name in authors}
    index.active_dates = active_dates
    index.commit_count = commit_count
    index._max_eligible = max_eligible
    index.eligible_commits = eligible_commits
    index.coupling = dict(coupling or {})
    index.bulk_commits = bulk_commits
    index.files = {
        f"f{i}.py": FileGit(first_ts=float(day * 86400))
        for i, day in enumerate(birth_days)
    }
    return index


class ComputeFlagsTests(unittest.TestCase):
    """Each degeneration gate flips exactly at its threshold (#139 acc. 1)."""

    def test_authorship_flips_at_two_authors(self):
        # Gate: `git.author_count >= 2` (metrics.py:641). One author -> the
        # mayor system is disabled; two distinct authors -> it means something.
        one = metrics.compute_flags(_git_index(authors=["Ada"]))
        self.assertFalse(one.authorship)
        self.assertIn("Single author - mayor system disabled.", one.notes)
        two = metrics.compute_flags(_git_index(authors=["Ada", "Ben"]))
        self.assertTrue(two.authorship)
        self.assertNotIn("Single author - mayor system disabled.", two.notes)

    def test_recency_flips_at_three_active_dates(self):
        # Gate: `git.active_dates >= 3` (metrics.py:642).
        two = metrics.compute_flags(_git_index(active_dates=2))
        self.assertFalse(two.recency)
        self.assertIn("Fewer than three active commit dates - weathering is uniform.", two.notes)
        three = metrics.compute_flags(_git_index(active_dates=3))
        self.assertTrue(three.recency)

    def test_churn_needs_five_commits_and_a_two_file_commit(self):
        # Gate: `commit_count >= 5 and max_eligible_commit_files >= 2`
        # (metrics.py:643) -- both halves flip it independently.
        cases = [
            # (commits, max_eligible, expected) -- hand truth table
            (4, 2, False),   # one commit short, however wide the commits are
            (5, 1, False),   # enough commits, but every one touched one file
            (5, 2, True),    # both bars met exactly
            (6, 2, True),    # past both bars stays on
        ]
        for commits, widest, expected in cases:
            with self.subTest(commits=commits, widest=widest):
                flags = metrics.compute_flags(
                    _git_index(commit_count=commits, max_eligible=widest))
                self.assertEqual(flags.churn, expected)
                if expected:
                    self.assertNotIn("Too little churn history - cranes disabled.", flags.notes)
                else:
                    self.assertIn("Too little churn history - cranes disabled.", flags.notes)

    def test_coupling_needs_two_eligible_commits_and_a_pair(self):
        # Gate: `eligible_commits >= 2 and len(coupling) > 0` (metrics.py:644).
        pair = {("a.py", "b.py"): 3}
        cases = [
            (1, pair, False),   # a pair seen, but only one eligible commit carried it
            (2, {}, False),     # two eligible commits, no pair survived the bulk rule
            (2, pair, True),    # both bars met exactly
        ]
        for eligible, coupling, expected in cases:
            with self.subTest(eligible=eligible, pairs=len(coupling)):
                flags = metrics.compute_flags(
                    _git_index(eligible_commits=eligible, coupling=coupling))
                self.assertEqual(flags.coupling, expected)

    def test_coupling_note_names_the_bulk_commits_that_disabled_it(self):
        # metrics.py:658-664: with bulk commits present the note carries their
        # count; without them it says "too few commits".  Hand: 7 bulk commits
        # -> the formatted count is "7".
        bulk = metrics.compute_flags(_git_index(eligible_commits=1, bulk_commits=7))
        self.assertIn(
            "Co-change coupling disabled: 7 bulk commit(s) touched too many "
            "files to imply a relationship.", bulk.notes)
        plain = metrics.compute_flags(_git_index(eligible_commits=1))
        self.assertIn("Co-change coupling disabled - too few commits.", plain.notes)

    def test_age_flips_at_two_birth_days(self):
        # Gate: at least two distinct `int(first_ts // 86400)` days among
        # tracked files (metrics.py:647-648).  Two files born on day 1 are
        # one birth day however many there are; day 1 and day 2 are two.
        # (Day 0 cannot be used: `if f.first_ts` filters a 0.0 first_ts out
        # entirely, which is itself worth pinning -- a file with no recorded
        # birth does not count as born on the epoch.)
        same_day = metrics.compute_flags(_git_index(birth_days=(1, 1, 1)))
        self.assertFalse(same_day.age)
        self.assertIn(
            "All tracked files share one birth date - new-construction "
            "scaffolding disabled.", same_day.notes)
        two_days = metrics.compute_flags(_git_index(birth_days=(1, 2)))
        self.assertTrue(two_days.age)
        epoch_only = metrics.compute_flags(_git_index(birth_days=(0, 1)))
        self.assertFalse(epoch_only.age)

    def test_no_git_history_disables_everything_with_one_note(self):
        # metrics.py:637-639: None and an unavailable index take the same early
        # return -- every history gate off, one note, no per-gate notes.
        for git in (None, GitIndex(available=False)):
            with self.subTest(git=git):
                flags = metrics.compute_flags(git)
                self.assertEqual(
                    flags.notes,
                    ["No git history available - authorship, churn, recency "
                     "and bridges are all disabled."])
                for gate in ("authorship", "recency", "churn", "coupling", "age"):
                    self.assertFalse(getattr(flags, gate), gate)


class HeightForTests(unittest.TestCase):
    """`height_for` at zero, small, and its own neighbours (metrics.py:177-187)."""

    def test_code_height_is_six_plus_sqrt(self):
        # Code: 6.0 + 3.20*sqrt(loc). Hand: loc 0 -> 6.0; loc 1 -> 9.2;
        # loc 100 -> 6 + 32 = 38.0 exactly (sqrt(100) = 10).
        self.assertEqual(metrics.height_for("python", 0, None, False), 6.0)
        self.assertAlmostEqual(metrics.height_for("python", 1, None, False), 9.2)
        self.assertEqual(metrics.height_for("python", 100, None, False), 38.0)

    def test_markdown_height_is_three_plus_sqrt(self):
        # Markdown: 3.0 + 1.30*sqrt(loc). Hand: loc 0 -> 3.0; loc 100 -> 16.0.
        self.assertEqual(metrics.height_for("markdown", 0, None, False), 3.0)
        self.assertEqual(metrics.height_for("markdown", 100, None, False), 16.0)

    def test_rows_height_wins_over_lines(self):
        # Rows are tested before language and before logical_loc
        # (metrics.py:181-183): 4.0 + 1.10*sqrt(rows).
        # Hand: rows 0 -> 4.0 whatever the line count says; rows 100 -> 15.0.
        self.assertEqual(metrics.height_for("python", 9999, 0, False), 4.0)
        self.assertEqual(metrics.height_for("markdown", 9999, 100, False), 15.0)

    def test_a_binary_has_no_measured_height(self):
        # metrics.py:179-180: is_binary short-circuits to 0.0 -- the monument
        # height is a category assigned later in _analyze, not a measurement.
        self.assertEqual(metrics.height_for("python", 10 ** 6, 10 ** 6, True), 0.0)

    def test_negative_sizes_clamp_to_the_floor(self):
        # `max(0, ...)` guards every branch: a negative line or row count reads
        # as zero, i.e. the branch's own intercept.
        self.assertEqual(metrics.height_for("python", -25, None, False), 6.0)
        self.assertEqual(metrics.height_for("python", 0, -4, False), 4.0)

    def test_height_crosses_the_small_repo_archetype_cuts_by_hand(self):
        # The legacy absolute cuts in assign_code_archetypes (70 m tower,
        # 34 m slab, metrics.py:303-308) are metres, and height_for's sqrt
        # scale puts them at hand-checkable line counts:
        #   70 m: 6 + 3.2*sqrt(loc) = 70  ->  sqrt(loc) = 20  ->  loc = 400.
        #   34 m: 6 + 3.2*sqrt(loc) = 34  ->  sqrt(loc) = 8.75 -> loc = 76.5625.
        # So loc 400 is exactly 70.0 m (a tower by `>=`), loc 399 is below;
        # loc 76 is below 34 m and loc 77 is above it.
        self.assertEqual(metrics.height_for("python", 400, None, False), 70.0)
        self.assertLess(metrics.height_for("python", 399, None, False), 70.0)
        self.assertGreater(metrics.height_for("python", 401, None, False), 70.0)
        self.assertLess(metrics.height_for("python", 76, None, False), 34.0)
        self.assertGreater(metrics.height_for("python", 77, None, False), 34.0)


class FootprintForTests(unittest.TestCase):
    """`footprint_for`'s two branches and its clamps (metrics.py:190-246)."""

    def test_evenly_divided_code_is_square(self):
        # Floor branch: 10 floors starting every 100 lines, 1000 logical lines.
        # plate = 1000/10 = 100; side = 3.5 + 1.45*10 = 18.0; spans are all
        # 100, so spread = 1 and ratio = 1: (18.0, 18.0) exactly.
        floors = [1 + 100 * i for i in range(10)]
        self.assertEqual(metrics.footprint_for(0, 1000, floors, 1000), (18.0, 18.0))

    def test_one_enormous_floor_makes_a_slab(self):
        # Floor branch, lopsided: starts [1, 2] in a 1000-line file.
        # plate = 1000/2 = 500; side = 3.5 + 1.45*sqrt(500) = 35.9209...;
        # spans are start-to-start with the last running to physical+1:
        # [2-1, (1000+1)-2] = [1, 999], mean 500, spread = 999/500 = 1.998;
        # ratio = sqrt(sqrt(sqrt(min(2.6, max(0.5, ...)))) = spread ** (1/8);
        # width = side*ratio, depth = side/ratio -- area preserved.
        width, depth = metrics.footprint_for(0, 1000, [1, 2], 1000)
        spread = 999 / 500.0
        side = 3.5 + 1.45 * math.sqrt(500)
        ratio = math.sqrt(min(2.6, max(0.5, math.sqrt(math.sqrt(spread)))))
        self.assertAlmostEqual(width, side * ratio, places=9)
        self.assertAlmostEqual(depth, side / ratio, places=9)

    def test_no_floor_plan_falls_back_to_bytes_and_line_length(self):
        # Fallback branch (metrics.py:232-236): size 10000, 100 physical lines.
        # side = 4 + 0.055*sqrt(10000) = 4 + 5.5 = 9.5;
        # mean_line = 10000/100 = 100; spread = (100/45)**2 = 4.93827...;
        # ratio = spread ** (1/8).
        width, depth = metrics.footprint_for(10000, 0, [], 100)
        side = 9.5
        spread = ((10000 / 100) / 45.0) ** 2
        ratio = math.sqrt(min(2.6, max(0.5, math.sqrt(math.sqrt(spread)))))
        self.assertAlmostEqual(width, side * ratio, places=9)
        self.assertAlmostEqual(depth, side / ratio, places=9)

    def test_fallback_with_no_physical_lines_is_square_at_the_bytes_side(self):
        # physical_lines 0 -> mean_line defaults to 45.0 -> spread 1 -> ratio 1.
        # Hand: size 10000 -> side 9.5 -> (9.5, 9.5).
        self.assertEqual(metrics.footprint_for(10000, 0, None, 0), (9.5, 9.5))

    def test_dimensions_are_clamped(self):
        # side is capped at 40 (metrics.py:238) and each dimension at 46
        # (metrics.py:245). Hand cases:
        # - one floor, a million lines: plate 1e6, side 3.5+1450 -> capped 40;
        #   one span -> spread 1 -> (40.0, 40.0).
        # - fallback, enormous size, 10 physical lines: side capped at 40;
        #   mean_line 1e7, spread enormous -> ratio capped at sqrt(2.6);
        #   width 40*sqrt(2.6) = 64.49... -> clamped to 46.0.
        self.assertEqual(metrics.footprint_for(0, 10 ** 6, [1], 10 ** 6), (40.0, 40.0))
        width, _depth = metrics.footprint_for(10 ** 8, 0, [], 10)
        self.assertEqual(width, 46.0)

    def test_empty_input_is_the_minimum_square(self):
        # No floors, no bytes, no lines: side = 4 + 0 = 4.0, ratio 1.
        self.assertEqual(metrics.footprint_for(0, 0, None, 0), (4.0, 4.0))


class ArchetypeForTests(unittest.TestCase):
    """`archetype_for` picks each non-size silhouette once (metrics.py:249-277).

    Order matters and is pinned by the cases below: ruin, then test, then
    binary, then rows, then doc-markdown, then other markdown, then pending.
    """

    def _pick(self, **over):
        base = dict(language="python", logical_loc=10, floors=1, rows=None,
                    is_binary=False, is_test=False, is_doc=False, is_ruin=False,
                    height=10.0)
        base.update(over)
        return metrics.archetype_for(**base)

    def test_every_branch(self):
        self.assertEqual(self._pick(is_ruin=True), metrics.ARCH_RUIN)
        self.assertEqual(self._pick(is_test=True), metrics.ARCH_PARK)
        self.assertEqual(self._pick(is_binary=True), metrics.ARCH_MONUMENT)
        self.assertEqual(self._pick(rows=12), metrics.ARCH_SILO)
        self.assertEqual(
            self._pick(language="markdown", is_doc=True), metrics.ARCH_TOWN_HALL)
        self.assertEqual(self._pick(language="markdown"), metrics.ARCH_WAREHOUSE)
        self.assertEqual(self._pick(), metrics.ARCH_PENDING)

    def test_ruin_beats_test_and_rows_beat_doc(self):
        # Precedence, hand-read off the if-chain: a ruinous test file is a
        # ruin; a data file is a silo even when it is also documentation.
        self.assertEqual(self._pick(is_ruin=True, is_test=True), metrics.ARCH_RUIN)
        self.assertEqual(
            self._pick(language="markdown", is_doc=True, rows=3), metrics.ARCH_SILO)


def _pending_record(height, n_floors=0, logical_loc=0):
    """The smallest `FileMetrics` assign_code_archetypes will rank.

    The fallback reads `len(record.floors)` (metrics.py:303-308), so the
    floor-count clauses need that many real `Floor` objects.
    """
    from analyzer.parse import Floor

    floors = [
        Floor(f"f{i}", 1 + i, 2 + i, "", 1) for i in range(n_floors)
    ]
    return metrics.FileMetrics(
        rel=f"r{height}.py", name=f"r{height}.py", abspath="", district="",
        language="python", size=0, logical_loc=logical_loc, physical_lines=0,
        floors=floors, rows=None, is_binary=False, is_test=False, is_doc=False,
        is_config=False, is_ruin=False, archetype=metrics.ARCH_PENDING,
        height=float(height), footprint=0.0, doc_ratio=0.0, lit_windows=None,
    )


class AssignCodeArchetypesTests(unittest.TestCase):
    """The percentile split and its small-repo fallback (metrics.py:288-321)."""

    def test_percentile_boundary_with_eight_files(self):
        # MIN_FOR_RELATIVE_SPLIT is 8, so 8 pending files take the percentile
        # path. Heights 10..80 step 10 (sorted already):
        #   tower_cut = ordered[int(8*0.75)-1] = ordered[5] -> 60 m
        #   slab_cut  = ordered[int(8*0.40)-1] = ordered[2] -> 30 m
        # `>=` on both cuts: 60/70/80 tower, 30/40/50 slab, 10/20 warehouse.
        # A file exactly at a cut is the higher archetype -- the boundary pin.
        records = [_pending_record(h) for h in (10, 20, 30, 40, 50, 60, 70, 80)]
        metrics.assign_code_archetypes(records)
        by_height = {r.height: r.archetype for r in records}
        for height in (60, 70, 80):
            self.assertEqual(by_height[height], metrics.ARCH_TOWER, height)
        for height in (30, 40, 50):
            self.assertEqual(by_height[height], metrics.ARCH_SLAB, height)
        for height in (10, 20):
            self.assertEqual(by_height[height], metrics.ARCH_WAREHOUSE, height)

    def test_below_eight_files_uses_the_absolute_cuts(self):
        # 7 pending files -> the fallback (metrics.py:301-309): height >= 70
        # or >= 25 floors is a tower; >= 34 m or >= 6 floors a slab.
        # Hand cases, one per clause:
        tower_h = _pending_record(70)             # exactly 70 m, no floors
        tower_f = _pending_record(10, n_floors=25)  # exactly 25 floors
        slab_h = _pending_record(34)              # exactly 34 m
        slab_f = _pending_record(10, n_floors=6)  # exactly 6 floors
        plain = _pending_record(33)              # one metre short of slab
        records = [tower_h, tower_f, slab_h, slab_f, plain,
                   _pending_record(9), _pending_record(8)]
        metrics.assign_code_archetypes(records)
        self.assertEqual(tower_h.archetype, metrics.ARCH_TOWER)
        self.assertEqual(tower_f.archetype, metrics.ARCH_TOWER)
        self.assertEqual(slab_h.archetype, metrics.ARCH_SLAB)
        self.assertEqual(slab_f.archetype, metrics.ARCH_SLAB)
        self.assertEqual(plain.archetype, metrics.ARCH_WAREHOUSE)


class BinaryMonumentHeightTests(TempRepoCase):
    """The monument formula through a real build (metrics.py:728-729).

    `height_for` returns 0.0 for a binary; `_analyze` then assigns
    `12 + min(28, log2(max(2, size)) * 1.6)`.  A `.png` is a BINARY_EXT, so
    the walker classifies it binary by extension and the size is the real
    byte count.  Hand values (log2 by hand):
      size 2      -> max(2,2)=2, log2=1        -> 12 + 1.6   = 13.6
      size 1024   -> log2 = 10                 -> 12 + 16    = 28.0
      size 2**18  -> log2 = 18, 18*1.6 = 28.8  -> capped: 12 + 28 = 40.0
    """

    def _repo_with_png(self, size, label):
        repo = self.scratch(f"repo-{label}")
        os.makedirs(repo)
        with open(os.path.join(repo, "blob.png"), "wb") as fh:
            fh.write(b"\x00" * size)
        with open(os.path.join(repo, "code.py"), "w", encoding="utf-8") as fh:
            fh.write("def f():\n    return 1\n")
        import subprocess
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        return repo

    def test_monument_heights_by_hand(self):
        for size, expected in ((2, 13.6), (1024, 28.0), (2 ** 18, 40.0)):
            with self.subTest(size=size):
                repo = self._repo_with_png(size, str(size))
                analysis, _layout, _result = self.build_city(repo)
                by_rel = {f.rel: f for f in analysis.files}
                blob = by_rel["blob.png"]
                self.assertEqual(blob.archetype, metrics.ARCH_MONUMENT)
                self.assertAlmostEqual(blob.height, expected, places=9)
