"""Grades: the A-F letter per folder, the weights behind it, and the baseline.

`grades.py` measures nothing new -- it summarises the signals `history.SIGNALS`
already records in `summary.json`.  What is worth pinning here is therefore not
"what letter does this repository get" but the three promises the module makes
about itself:

- the same analysis grades the same way twice, and the points listed in `why`
  add up to exactly what the score lost;
- *every* signal a summary can record has a weight, because a signal with no
  weight is dropped silently rather than complained about;
- a grade recomputed from a baseline summary is the same computation over the
  same numbers -- never a second opinion, and never an exception on a
  `summary.json` that someone truncated or hand-edited.

Each test builds a repository small enough to reason about by hand, with pinned
commit dates, so a failure names a number rather than a range.
"""

from __future__ import annotations

import json
import os
import subprocess
import unittest

from support import TempRepoCase, git_commit, read_json, read_string_table, resolve

from analyzer import grades, history

SIGNAL_NAMES = [name for name, _ in history.SIGNALS]

# The two weights `grades.WEIGHTS` reserves ahead of `history.SIGNALS`: nothing
# can put them in a file's signal set today, because a summary does not name
# them.  They are allowed to be there; anything else that is not a signal is a
# typo, and a typo is a signal that would be silently dropped.
RESERVED = {"debt", "unowned"}


class _File:
    """The smallest thing `grades.at_baseline` will read off a record.

    It needs a path, the four exclusions in `health._is_code` and the test
    flag -- nothing else.  Malformed-baseline cases must not need a repository.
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


def _body(name: str, lines: int = 12) -> str:
    out = [f"def {name}(value):"]
    for i in range(lines):
        out.append(f"    value = value + {i}  # step {i}")
    out.append("    return value")
    return "\n".join(out) + "\n"


def _silent(result: dict) -> bool:
    """A grade that lost nothing: no signal charged, no file carrying one."""
    return result["why"] == [] and result["flagDensity"] == 0.0


def _small_repo(case: TempRepoCase) -> str:
    """Two folders of code, one folder with nothing gradable in it."""
    repo = case.scratch()
    _init(repo)
    _write(repo, "main.py", _body("main"))
    for name in ("alpha", "beta", "gamma"):
        _write(repo, f"src/{name}.py", _body(name))
    _write(repo, "src/README.md", "# src\n")
    # A district of data and tests only: nothing in it is code, so nothing in
    # it can be graded.  (A markdown file would *not* do -- only a README is a
    # doc, so every other .md is ordinary code.)
    _write(repo, "assets/counts.csv", "city,buildings\nnorth,12\nsouth,7\n")
    _write(repo, "assets/tests/test_counts.py", "def test_counts():\n    assert True\n")
    git_commit(repo, "initial import", date="2024-01-01T10:00:00+00:00")
    with open(os.path.join(repo, "src", "alpha.py"), "a", encoding="utf-8") as fh:
        fh.write("\n# revision 1\n")
    git_commit(repo, "extend alpha", author="Grace Hopper", email="grace@example.com",
               date="2024-02-01T10:00:00+00:00")
    with open(os.path.join(repo, "src", "beta.py"), "a", encoding="utf-8") as fh:
        fh.write("\n# revision 2\n")
    git_commit(repo, "extend beta", author="Ada Lovelace", email="ada@example.com",
               date="2024-03-01T10:00:00+00:00")
    return repo


class GradeWeightsTests(unittest.TestCase):
    def test_every_summary_signal_has_a_weight(self):
        """The invariant: a signal with no weight is *silently* dropped by
        `grades.grade`, so a folder of files that keep breaking -- every one of
        them defect-prone -- would grade A.  Nothing anywhere would say so, and
        the one number a reader trusts would be wrong in the safe direction.
        """
        unwritten = set(SIGNAL_NAMES) - set(grades.WEIGHTS)
        self.assertEqual(unwritten, set(), f"signals with no weight: {sorted(unwritten)}")

    def test_no_weight_names_a_signal_the_summary_cannot_record(self):
        """The other direction: a weight keyed by a name no summary emits is a
        typo, and a typo is the same silent drop read the other way round.
        Only the documented reserved pair may sit outside `history.SIGNALS`.
        """
        self.assertTrue(set(grades.WEIGHTS) - set(SIGNAL_NAMES) <= RESERVED,
                        sorted(set(grades.WEIGHTS) - set(SIGNAL_NAMES) - RESERVED))

    def test_each_signal_is_actually_charged(self):
        """The behavioural half of the invariant: a signal with a weight in the
        table is a signal that costs points.  Half the folder flagged -> half
        the folder's weight lost.
        """
        for name in SIGNAL_NAMES:
            weight = grades.WEIGHTS[name]
            result = grades.grade([("loud.py", 100, {name}), ("quiet.py", 100, set())])
            self.assertEqual(result["why"], [[name, round(50.0 * weight, 1)]], name)
            self.assertEqual(result["score"], round(100.0 * (1 - 0.5 * weight), 1), name)

    def test_weights_are_ordered_by_how_serious_they_are(self):
        """Fixed cuts on purpose, so the weights have to mean something: the
        serious signals cost more than the incidental ones, and the two
        signals that stand on top of another one (`rising` rides on `hotspot`)
        may not cost more than the signal they sit on.
        """
        weights = grades.WEIGHTS
        self.assertGreater(weights["hotspot"], weights["orphan"])
        self.assertGreater(weights["defect"], weights["clone"])
        self.assertLessEqual(weights["rising"], weights["hotspot"])
        self.assertLessEqual(weights["hiddencoupling"], weights["orphan"])
        self.assertLess(weights["debt"], weights["hotspot"])
        self.assertTrue(all(0.0 < w <= grades.FILE_CAP for w in weights.values()), weights)


class GradeCapTests(unittest.TestCase):
    SEVEN = {"hotspot", "defect", "bugprone", "cycle", "violation", "untested", "knowledge"}

    def test_seven_flags_cost_the_folder_no_more_than_one(self):
        """`FILE_CAP`: one file with every flag may not count for more than all
        of itself.  Both rows below lose exactly half the folder.
        """
        loud = grades.grade([("loud.py", 100, self.SEVEN), ("quiet.py", 100, set())])
        one = grades.grade([("loud.py", 100, {"hotspot"}), ("quiet.py", 100, set())])
        self.assertEqual(loud["score"], 50.0)
        self.assertEqual(loud["score"], one["score"])
        self.assertEqual(loud["grade"], one["grade"])

    def test_a_capped_file_does_not_list_every_signal_at_full_price(self):
        """The cap hides something, so the result has to say so.  `why` may not
        read as though each of the seven signals cost what it costs unwcapped:
        the points it lists must add up to what the score actually lost.
        """
        loud = grades.grade([("loud.py", 100, self.SEVEN), ("quiet.py", 100, set())])
        self.assertTrue(loud["why"], "a capped folder still has to explain itself")
        self.assertLess(len(loud["why"]), len(self.SEVEN),
                        "the signals the cap could not charge must be left out")
        self.assertAlmostEqual(sum(points for _, points in loud["why"]),
                               100.0 - loud["score"], places=1)
        # The heaviest signal first, and only what fits under the cap.
        charged = dict(loud["why"])
        self.assertLessEqual(max(charged.values()), 100.0 * grades.FILE_CAP / 2)
        self.assertEqual(list(charged), sorted(charged, key=lambda s: (-charged[s], s)))

    def test_a_cap_that_runs_out_mid_list_charges_the_last_signal_in_part(self):
        result = grades.grade([("mixed.py", 100, {"oversized", "hub", "orphan"}),
                               ("other.py", 100, set())])
        # 0.5 + 0.5 + 0.2 = 1.2 of weight, capped at a whole file: the two 0.5s
        # fit and the 0.2 costs nothing, so it is not listed at all.
        self.assertEqual(result["score"], 50.0)
        self.assertEqual(result["why"], [["hub", 25.0], ["oversized", 25.0]])

    def test_a_file_under_the_cap_is_charged_at_full_price(self):
        result = grades.grade([("mild.py", 100, {"orphan", "drift"}), ("other.py", 100, set())])
        self.assertEqual(result["why"], [["drift", 10.0], ["orphan", 10.0]])
        self.assertEqual(result["score"], 80.0)

    def test_seven_flags_and_one_flag_stay_tellable_apart(self):
        """The cap makes the two *scores* identical, so the cap has to be
        reported somewhere else: the density is the mean number of signals per
        flagged file, and the worst file is named.
        """
        loud = grades.grade([("loud.py", 100, self.SEVEN), ("quiet.py", 100, set())])
        one = grades.grade([("loud.py", 100, {"hotspot"}), ("quiet.py", 100, set())])
        self.assertEqual(loud["flagDensity"], 7.0)
        self.assertEqual(one["flagDensity"], 1.0)
        self.assertNotEqual(loud["flagDensity"], one["flagDensity"])
        self.assertEqual(loud["worstFile"], "loud.py")
        self.assertEqual(one["worstFile"], "loud.py")

    def test_the_share_is_by_the_square_root_of_lines_not_by_lines_or_by_files(self):
        """A hotspot is large by definition, so weighting by raw lines let one
        big file decide every folder's letter, and counting files alone let a
        folder of one-liners hide its one troubled module.  Neither is what
        happens: the small troubled file below is a quarter of the folder, not
        a tenth (raw lines) and not a half (one file each).
        """
        result = grades.grade([("big.py", 900, set()), ("small.py", 100, {"hotspot"})])
        self.assertEqual(result["score"], 75.0)
        self.assertEqual(result["why"], [["hotspot", 25.0]])
        self.assertEqual(result["worstFile"], "small.py")
        # ... and the big file is the worst when it is the one carrying it.
        loud = grades.grade([("big.py", 900, {"hotspot"}), ("small.py", 100, set())])
        self.assertEqual(loud["worstFile"], "big.py")
        self.assertEqual(loud["flagDensity"], 1.0)


class GradeDeterminismTests(unittest.TestCase):
    ROWS = [("a.py", 100, {"hotspot"}), ("b.py", 100, set()), ("c.py", 400, {"orphan"})]

    def test_the_same_input_grades_the_same_way_twice(self):
        self.assertEqual(grades.grade(self.ROWS), grades.grade(self.ROWS))

    def test_the_order_the_files_arrive_in_does_not_change_the_grade(self):
        forward = grades.grade(self.ROWS)
        backward = grades.grade(list(reversed(self.ROWS)))
        for field in ("score", "grade", "why", "flagDensity"):
            self.assertEqual(forward[field], backward[field], field)

    def test_the_points_listed_add_up_to_what_the_score_lost(self):
        result = grades.grade(self.ROWS)
        self.assertAlmostEqual(sum(points for _, points in result["why"]),
                               100.0 - result["score"], places=1)
        self.assertEqual(result["why"], sorted(result["why"], key=lambda r: (-r[1], r[0])))

    def test_a_folder_with_no_code_has_no_grade(self):
        self.assertIsNone(grades.grade([]))
        self.assertIsNone(grades.grade([("empty.py", 0, {"hotspot"})]), "an empty file is not code to grade")

    def test_clean_code_grades_a(self):
        self.assertEqual(grades.grade([("a.py", 100, set()), ("b.py", 400, set())])["grade"], "A")

    def test_letter_cuts_are_fixed_not_percentile(self):
        self.assertEqual([grades.letter(v) for v in (90.0, 89.9, 80.0, 70.0, 60.0, 59.9, 0.0)],
                         ["A", "B", "B", "C", "D", "F", "F"])


class GradeBaselineTests(TempRepoCase):
    def _summary(self):
        analysis, _layout, result = self.build_city(_small_repo(self), district_depth=1)
        return analysis, result

    def test_the_baseline_recomputes_the_same_grade_from_the_summary_bits(self):
        """The promise that makes an arrow in the viewer mean anything: a
        folder's baseline grade is graded by the same rule, over the same
        numbers, that `history.summarize` just wrote down.  Same letter, same
        score, same explanation, same worst file.
        """
        analysis, _result = self._summary()
        summary = history.summarize(analysis)
        now = grades.current(analysis.files)
        then = grades.at_baseline(analysis.files, summary)
        self.assertIsNotNone(now)
        self.assertIsNotNone(then, "a summary of this analysis must grade it")
        self.assertEqual(then["score"], now["score"])
        self.assertEqual(then["grade"], now["grade"])
        self.assertEqual(then["why"], now["why"])
        self.assertEqual(then["worstFile"], now["worstFile"])
        self.assertEqual(then["flagDensity"], now["flagDensity"])

    def test_a_file_added_since_the_baseline_is_left_out_not_counted_healthy(self):
        analysis, _result = self._summary()
        summary = history.summarize(analysis)
        before = grades.at_baseline(analysis.files, summary)
        added = grades.at_baseline(analysis.files + [_File("src/brand_new.py")], summary)
        self.assertEqual(added["score"], before["score"])
        # A folder of nothing but new code has nothing to grade against.
        self.assertIsNone(grades.at_baseline([_File("src/brand_new.py")], summary))

    def test_no_baseline_is_no_baseline_grade(self):
        records = [_File("a.py")]
        for baseline in (None, {}, 0, "", [], {"signals": SIGNAL_NAMES}):
            self.assertIsNone(grades.at_baseline(records, baseline), repr(baseline))

    def test_a_signal_the_baseline_never_recorded_is_never_charged_to_it(self):
        """`history.SIGNALS` is append-only, so an older summary does not name
        the signals added since.  A signal it never recorded cannot have been
        present then, and may not be charged against the folder as if it were:
        every file would otherwise look newly broken against a summary written
        before the signal existed.  (The mirror-image rule -- a signal never
        reported as *newly gained* -- is history.apply_delta's, asserted on
        real records in `test_an_older_summary_reports_no_signal_as_gained`.)
        """
        records = [_File("a.py"), _File("b.py")]
        appended = SIGNAL_NAMES[-1]  # the newest addition to the append-only table
        index = SIGNAL_NAMES.index(appended)
        full = {"signals": SIGNAL_NAMES,
                "files": {"a.py": [100, 1 << index], "b.py": [100, 0]}}
        # An older format: the table stops before that signal, and the bits it
        # did record are the low ones only.
        older_names = SIGNAL_NAMES[:index]
        older = {"signals": older_names,
                 "files": {"a.py": [100, (1 << index) & 0xFF], "b.py": [100, 0]}}

        charged = grades.at_baseline(records, full)
        self.assertEqual(charged["why"], [[appended, round(50.0 * grades.WEIGHTS[appended], 1)]])
        uncharged = grades.at_baseline(records, older)
        self.assertEqual(uncharged["score"], 100.0)
        self.assertTrue(_silent(uncharged))
        self.assertEqual(uncharged["grade"], "A")

    def test_an_older_summary_reports_no_signal_as_gained(self):
        analysis, _result = self._summary()
        summary = history.summarize(analysis)
        older_names = summary["signals"][:8]
        self.assertLess(len(older_names), len(summary["signals"]))
        summary["signals"] = older_names
        summary["files"] = {
            k: [loc, bits & 0xFF, unit] for k, (loc, bits, unit) in summary["files"].items()
        }
        dropped = [name for name in SIGNAL_NAMES if name not in older_names]
        self.assertTrue(dropped, "the truncated table must actually drop something")
        delta = history.apply_delta(analysis, summary)
        for name in dropped:
            self.assertEqual(delta["became"][name], [], name)
            self.assertEqual(delta["resolved"][name], 0, name)
        for record in analysis.files:
            self.assertFalse([name for name in record.became if name in dropped], record.rel)

    def test_a_hand_edited_summary_never_raises(self):
        """A `summary.json` is a file on disk: it can be truncated, half
        written, or written by an older version.  Every per-file entry is taken
        apart defensively, so a broken row is a row that is simply not in the
        grade -- never an exception out of a report or a manifest.
        """
        records = [_File("a.py")]
        skipped = ([100], None, "hotspot", {}, 7, [100, "x"], [None, None], ())
        for row in skipped:
            baseline = {"signals": SIGNAL_NAMES, "files": {"a.py": row}}
            self.assertIsNone(grades.at_baseline(records, baseline), repr(row))

        # A 3-element row is not malformed: the extra element is ignored and the
        # row is read the way a 2-element one is.
        expected = grades.at_baseline(records, {"signals": SIGNAL_NAMES,
                                                "files": {"a.py": [100, 1]}})
        self.assertEqual(expected["grade"], "F")
        self.assertEqual(
            grades.at_baseline(records, {"signals": SIGNAL_NAMES,
                                         "files": {"a.py": [100, 1, 99]}}),
            expected,
        )
        # A file the baseline never had is left out, not invented.
        self.assertIsNone(grades.at_baseline(records, {"signals": SIGNAL_NAMES,
                                                       "files": {"other.py": [100, 1]}}))

    def test_the_baseline_is_keyed_by_path_or_by_hmac(self):
        """Under `--encrypt` a summary keys files by HMAC, so the same code has
        to grade a folder through a key function instead of the path.
        """
        records = [_File("a.py"), _File("b.py")]
        baseline = {"signals": SIGNAL_NAMES,
                    "files": {"k1": [100, 1], "k2": [100, 0]}}
        keys = {"a.py": "k1", "b.py": "k2"}
        keyed = grades.at_baseline(records, baseline, key=keys.get)
        plain = grades.at_baseline(records, {"signals": SIGNAL_NAMES,
                                             "files": {"a.py": [100, 1], "b.py": [100, 0]}})
        self.assertEqual(keyed, plain)

    def test_a_summary_whose_files_map_is_not_a_mapping_is_skipped_not_raised(self):
        """Only the *per-file entries* of a baseline are taken apart
        defensively, so the container is checked too.  A `summary.json` whose
        "files" is a string, a list or a number -- which `history.load_summary`
        accepts, because it only checks the "format" tag -- must be treated as
        no baseline at all rather than raising AttributeError straight out of
        `emit._grade_fields` and taking the whole build down.
        """
        path = os.path.join(self._tmp, "summary.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"format": history.SUMMARY_FORMAT, "version": 1, "keying": "path",
                       "signals": SIGNAL_NAMES, "files": "a.py"}, fh)
        baseline = history.load_summary(path)
        self.assertIsNotNone(baseline, "load_summary accepts it, so grades has to")
        self.assertIsNone(grades.at_baseline([_File("a.py")], baseline))


class GradeManifestTests(TempRepoCase):
    def _city(self):
        return self.build_city(_small_repo(self), district_depth=1)

    def test_emitted_district_grades_are_the_direct_grade_call(self):
        analysis, _layout, result = self._city()
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        members = {}
        for record in analysis.files:
            members.setdefault(record.district, []).append(record)

        graded, ungraded = 0, 0
        for district in manifest["districts"]:
            key = resolve(strings, district["key"])
            direct = grades.current(members.get(key, []))
            if direct is None:
                # A district of documentation and tests: nothing to grade, and
                # it says so rather than reporting a perfect score.
                self.assertEqual(district["grade"], "", key)
                self.assertEqual(district["score"], -1, key)
                ungraded += 1
                continue
            self.assertEqual(district["grade"], direct["grade"], key)
            self.assertEqual(district["score"], direct["score"], key)
            self.assertEqual(district["gradeWhy"], direct["why"], key)
            graded += 1
        self.assertGreaterEqual(graded, 2, "two districts of code, both graded")
        self.assertEqual(ungraded, 1, "assets holds data and a test, and neither is code")

    def test_the_city_grade_is_the_grade_of_every_gradable_file(self):
        analysis, _layout, result = self._city()
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        city = manifest["grade"]
        direct = grades.current(analysis.files)
        self.assertEqual(city["grade"], direct["grade"])
        self.assertEqual(city["score"], direct["score"])
        self.assertEqual(city["gradeWhy"], direct["why"])
        self.assertEqual(city["baselineGrade"], "", "first build: there is no baseline")
        self.assertEqual(city["baselineScore"], -1)

    def test_regions_and_the_legend_carry_the_same_grade_fields(self):
        _analysis, _layout, result = self._city()
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        for region in manifest["regions"]:
            for field in ("grade", "score", "gradeWhy", "baselineGrade", "baselineScore"):
                self.assertIn(field, region)
        legend = {entry["id"]: entry for entry in manifest["legend"]}
        self.assertIn("grades", legend)

    def test_the_emitted_baseline_grade_is_the_direct_baseline_call(self):
        """The arrow in the viewer is only worth anything if both of its ends
        come from the same rule, so the second build of a directory is checked
        against the summary the first one left behind.  The baseline is written
        by hand here to stand in for a build that found the folder in worse
        shape: a file the current analysis sees as clean is a hotspot *then*.
        """
        repo = _small_repo(self)
        out = os.path.join(self._tmp, "city")
        self.build_city(repo, district_depth=1, out_dir=out)

        summary = history.load_summary(os.path.join(out, history.SUMMARY_FILE))
        self.assertIsNotNone(summary)
        target = "src/alpha.py"
        bit = 1 << SIGNAL_NAMES.index("hotspot")
        summary["files"][target][1] |= bit
        with open(os.path.join(out, history.SUMMARY_FILE), "w", encoding="utf-8") as fh:
            json.dump(summary, fh)

        # The head has to move, or the build looks for the summary before last.
        with open(os.path.join(repo, "src", "alpha.py"), "a", encoding="utf-8") as fh:
            fh.write("\n# revision 3\n")
        git_commit(repo, "extend alpha again", author="Ada Lovelace", email="ada@example.com",
                   date="2024-04-01T10:00:00+00:00")
        analysis, _layout, second = self.build_city(repo, district_depth=1, out_dir=out)

        rotated = history.load_summary(os.path.join(out, history.PREVIOUS_FILE))
        self.assertTrue(rotated["files"][target][1] & bit, "the hand-written summary is the baseline")

        manifest = read_json(os.path.join(second.out_dir, "city.json"))
        strings = read_string_table(os.path.join(second.out_dir, "strings.bin"))
        members = {}
        for record in analysis.files:
            members.setdefault(record.district, []).append(record)

        order = list("ABCDF")
        flagged = {r.rel: r for r in analysis.files}[target].district
        seen = 0
        for district in manifest["districts"]:
            key = resolve(strings, district["key"])
            expected = grades.at_baseline(members.get(key, []), summary)
            if expected is None:
                self.assertEqual(district["baselineGrade"], "", key)
                continue
            self.assertEqual(district["baselineGrade"], expected["grade"], key)
            self.assertEqual(district["baselineScore"], expected["score"], key)
            if key == flagged:
                self.assertGreater(order.index(expected["grade"]), order.index(district["grade"]),
                                   "a folder that carried a hotspot then cannot be graded the same")
            seen += 1
        self.assertEqual(seen, 2, "the two districts of code")
        city = grades.at_baseline(analysis.files, summary)
        self.assertEqual(manifest["grade"]["baselineGrade"], city["grade"])
        self.assertEqual(manifest["grade"]["baselineScore"], city["score"])


class GradeDirectionTests(TempRepoCase):
    def test_adding_a_hotspot_lowers_the_folder_grade_and_removing_it_restores_it(self):
        analysis, _layout, _result = self.build_city(_small_repo(self), district_depth=1)
        gradable = [record for record in analysis.files if grades.gradable(record)]
        self.assertTrue(gradable)
        before = grades.current(gradable)
        rows = [(r.rel, r.logical_loc, grades.signals_of(r)) for r in gradable]
        self.assertEqual(grades.grade(rows), before, "current() is grade() over signals_of()")

        target = max(gradable, key=lambda r: r.logical_loc)
        flagged = [
            (r.rel, r.logical_loc, grades.signals_of(r) | {"hotspot"}) if r is target
            else (r.rel, r.logical_loc, grades.signals_of(r))
            for r in gradable
        ]
        worse = grades.grade(flagged)
        self.assertLess(worse["score"], before["score"])
        order = list("ABCDF")
        self.assertGreater(order.index(worse["grade"]), order.index(before["grade"]),
                           f"{before['grade']} -> {worse['grade']}: A is the best letter, F the worst")
        self.assertEqual(worse["worstFile"], target.rel)

        # Take it back off and the grade is exactly the one before.
        self.assertEqual(grades.grade(rows), before)


if __name__ == "__main__":
    unittest.main()
