"""Architect's signals: people, hotspots, oversized files, orphans, cycles."""

from __future__ import annotations

import datetime
import os
import subprocess
import unittest
from types import SimpleNamespace

from support import TempRepoCase, git_commit, read_json

from analyzer.health import (
    TREND_WINDOW_DAYS, _finalize_age_impact, _is_code, _unfilled_trend_bucket, bus_factor, is_vendored,
    review, strongly_connected,
)
from analyzer.report import build_report

_EPOCH = datetime.datetime(2024, 1, 1, 10, 0, 0, tzinfo=datetime.timezone.utc)


def _day(offset: int) -> str:
    """An ISO date exactly ``offset`` days after the fixture epoch."""
    return (_EPOCH + datetime.timedelta(days=offset)).isoformat()


class PureFunctionTests(unittest.TestCase):
    def test_bus_factor_counts_authors_to_half_the_lines(self):
        self.assertEqual(bus_factor({"a": 90, "b": 10}), 1)
        self.assertEqual(bus_factor({"a": 40, "b": 35, "c": 25}), 2)
        self.assertEqual(bus_factor({"a": 25, "b": 25, "c": 25, "d": 25}), 2)
        self.assertEqual(bus_factor({}), 0)

    def test_vendored_code_is_recognised(self):
        self.assertTrue(is_vendored("vendor/three.module.js"))
        self.assertTrue(is_vendored("web/third_party/lib/x.js"))
        self.assertTrue(is_vendored("static/app.min.js"))
        self.assertFalse(is_vendored("src/vendor.py"))
        self.assertFalse(is_vendored("analyzer/emit.py"))

    def test_strongly_connected_finds_only_real_cycles(self):
        edges = {"a": {"b"}, "b": {"c"}, "c": {"a"}, "d": {"a"}, "e": {"f"}}
        self.assertEqual(strongly_connected(edges), [["a", "b", "c"]])
        self.assertEqual(strongly_connected({"x": {"y"}}), [])

    def test_strongly_connected_survives_a_long_chain(self):
        # Iterative, so a 5,000-deep import chain does not hit the recursion limit.
        edges = {f"n{i}": {f"n{i + 1}"} for i in range(5000)}
        edges["n5000"] = {"n0"}
        cycles = strongly_connected(edges)
        self.assertEqual(len(cycles), 1)
        self.assertEqual(len(cycles[0]), 5001)


def _write(repo: str, rel: str, body: str) -> None:
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path) or repo, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)


class RepoSignalTests(TempRepoCase):
    """A small history where every signal has exactly one right answer."""

    def _repo(self) -> str:
        repo = self.scratch()
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        # 2023: Old Owner writes the whole package, including a cycle and a
        # module nothing imports; then leaves.
        _write(repo, "pkg/__init__.py", "")
        _write(repo, "pkg/a.py", "from pkg import b\n\ndef fa():\n    return b.fb()\n")
        _write(repo, "pkg/b.py", "from pkg import a\n\ndef fb():\n    return 1\n")
        _write(repo, "pkg/unused.py", "def lonely():\n    return 0\n")
        big = "".join(f"def f{i}(x):\n    if x:\n        return {i}\n    return x\n\n" for i in range(160))
        _write(repo, "pkg/big.py", big)
        for i in range(20):
            _write(repo, f"pkg/small{i}.py", f"from pkg import big\n\ndef s{i}():\n    return {i}\n")
        _write(repo, "app.py", "import pkg.a\n\ndef main():\n    return pkg.a.fa()\n\nif __name__ == '__main__':\n    main()\n")
        git_commit(repo, "initial", author="Old Owner", email="old@example.com", date="2023-01-01T10:00:00+00:00")
        # 2024: New Dev edits big.py repeatedly; Old Owner never returns.
        for n in range(6):
            with open(os.path.join(repo, "pkg/big.py"), "a", encoding="utf-8") as fh:
                fh.write(f"\ndef extra{n}():\n    return {n}\n")
            _write(repo, "pkg/small0.py", f"from pkg import big\n\ndef s0():\n    return {n}\n")
            git_commit(
                repo, f"edit {n}", author="New Dev", email="new@example.com",
                date=f"2024-06-0{n + 1}T10:00:00+00:00",
            )
        return repo

    def test_people_fields(self):
        analysis, _layout, _result = self.build_city(self._repo())
        by_rel = {f.rel: f for f in analysis.files}
        big = by_rel["pkg/big.py"]
        self.assertEqual(big.first_author, "Old Owner")
        self.assertEqual(big.last_author, "New Dev")
        self.assertEqual(big.author_count, 2)
        b = by_rel["pkg/b.py"]
        self.assertEqual(b.bus_factor, 1)
        self.assertTrue(b.owner_inactive)
        self.assertTrue(b.knowledge_risk)
        self.assertTrue(analysis.flags.knowledge)

    def test_cycle_orphan_and_oversized(self):
        analysis, _layout, _result = self.build_city(self._repo())
        by_rel = {f.rel: f for f in analysis.files}
        self.assertTrue(analysis.flags.imports)
        self.assertEqual(by_rel["pkg/a.py"].cycle_id, by_rel["pkg/b.py"].cycle_id)
        self.assertEqual(by_rel["pkg/a.py"].cycle_size, 2)
        self.assertEqual(by_rel["pkg/big.py"].cycle_id, 0)
        # Nothing imports unused.py and it has sat still for over a year.
        self.assertTrue(by_rel["pkg/unused.py"].is_orphan)
        # A module that only imports, and that nothing imports, is a candidate too.
        self.assertTrue(by_rel["pkg/small3.py"].is_orphan)
        # Entry points, recently edited files and imported modules are not orphans.
        self.assertFalse(by_rel["pkg/small0.py"].is_orphan)
        self.assertFalse(by_rel["app.py"].is_orphan)
        self.assertFalse(by_rel["pkg/big.py"].is_orphan)
        self.assertFalse(by_rel["pkg/__init__.py"].is_orphan)
        # big.py is the only file in the top 5% and past 400 lines.
        oversized = [f.rel for f in analysis.files if f.is_oversized]
        self.assertEqual(oversized, ["pkg/big.py"])
        self.assertIsNotNone(by_rel["pkg/big.py"].longest_floor)
        self.assertGreaterEqual(by_rel["pkg/big.py"].max_complexity, 1)

    def test_hotspot_is_big_and_busy(self):
        analysis, _layout, _result = self.build_city(self._repo())
        hot = [f for f in analysis.files if f.is_hotspot]
        self.assertTrue(analysis.flags.hotspots)
        self.assertEqual(hot[0].rel, "pkg/big.py")
        self.assertEqual(hot[0].hotspot_rank, 1)

    def test_manifest_carries_signals_and_review(self):
        _analysis, _layout, result = self.build_city(self._repo())
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        legend = {e["id"]: e for e in manifest["legend"]}
        for key in ("hotspots", "oversized", "orphans", "cycles", "knowledge", "roads", "regions"):
            self.assertIn(key, legend)
            self.assertTrue(legend[key]["description"])
            self.assertTrue(legend[key]["group"])
        self.assertTrue(legend["cycles"]["enabled"])
        review = manifest["review"]
        self.assertEqual(len(review["cycles"]), 1)
        self.assertEqual(len(review["cycles"][0]), 2)
        self.assertEqual(review["totals"]["oversized"], 1)
        for street in manifest["streets"]:
            self.assertEqual(len(street), 5)
            self.assertIn(street[4], (0, 1, 2, 3))

        chunk_buildings = []
        for district in manifest["districts"]:
            chunk = read_json(os.path.join(result.out_dir, district["chunk"]))
            chunk_buildings.extend(chunk["buildings"])
        ids = {b["id"] for b in chunk_buildings}
        self.assertTrue(set(review["oversized"]) <= ids)
        sample = chunk_buildings[0]
        for field in ("firstAuthor", "lastAuthor", "authorCount", "busFactor", "isHotspot", "sizePct",
                      "oversized", "longestFloor", "maxComplexity", "orphan", "cycle", "knowledgeRisk"):
            self.assertIn(field, sample)


def _hub_repo(case: TempRepoCase, name: str, sources: dict[str, str]) -> str:
    """A repository whose only signal is its import graph."""
    repo = case.scratch(name)
    os.makedirs(repo)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    for rel, body in sources.items():
        _write(repo, rel, body)
    git_commit(repo, "initial")
    return repo


class HubPopulationTests(TempRepoCase):
    """A decile over three files is not a decile (Z-220)."""

    @staticmethod
    def _triangle() -> dict[str, str]:
        # Three files, each importing the other two: every file reads 2-in and
        # 2-out, so all three tie for the top rank of both distributions.
        return {
            "a.py": "import b\nimport c\n\ndef fa():\n    return 1\n",
            "b.py": "import a\nimport c\n\ndef fb():\n    return 2\n",
            "c.py": "import a\nimport b\n\ndef fc():\n    return 3\n",
        }

    @staticmethod
    def _degrees_met() -> dict[str, str]:
        # hub.py clears the absolute cut in both directions (3 in, 3 out) on a
        # five-file population, which is exactly the case the decile must not be
        # able to crown on.
        return {
            "hub.py": "import a\nimport b\nimport c\n\ndef fh():\n    return 0\n",
            "a.py": "import hub\n\ndef fa():\n    return 1\n",
            "b.py": "import hub\n\ndef fb():\n    return 2\n",
            "c.py": "import hub\n\ndef fc():\n    return 3\n",
            "d.py": "def fd():\n    return 4\n",
        }

    @staticmethod
    def _nine() -> dict[str, str]:
        leaves = "bcdefghi"
        sources = {"hub.py": "".join(f"import {n}\n" for n in leaves) + "\ndef fh():\n    return 0\n"}
        for n in leaves:
            sources[f"{n}.py"] = "import hub\n\ndef f():\n    return 1\n"
        return sources

    def test_hub_percentile_needs_a_population(self):
        # Three files: no hub, and the note says which population was too small.
        triangle = _hub_repo(self, "triangle", self._triangle())
        analysis, _layout, _result = self.build_city(triangle, out_dir=self.scratch("city-triangle"))
        self.assertEqual(len([f for f in analysis.files if _is_code(f)]), 3)
        self.assertFalse(analysis.flags.hubs)
        self.assertEqual([f.rel for f in analysis.files if f.is_hub], [])
        self.assertTrue(
            any("3 importable file(s)" in note and "decile needs 8" in note for note in analysis.flags.notes),
            analysis.flags.notes,
        )
        # The legend row and the collar follow the flag, on the same gate.
        manifest = read_json(os.path.join(self.scratch("city-triangle"), "city.json"))
        self.assertFalse({e["id"]: e["enabled"] for e in manifest["legend"]}["hubs"])

        # Five files with the degrees met: the absolute cut is satisfied, and
        # the population is not, so nothing is crowned.
        small = _hub_repo(self, "degrees", self._degrees_met())
        analysis, _layout, result = self.build_city(small, out_dir=self.scratch("city-degrees"))
        hub = {f.rel: f for f in analysis.files}["hub.py"]
        self.assertEqual(hub.import_in_degree, 3)
        self.assertEqual(len(hub.imports_resolved), 3)
        self.assertFalse(hub.is_hub)
        self.assertFalse(analysis.flags.hubs)
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        self.assertFalse({e["id"]: e["enabled"] for e in manifest["legend"]}["hubs"])

        # Nine files: the decile has a population, and exactly one file is named.
        nine = _hub_repo(self, "nine", self._nine())
        analysis, _layout, result = self.build_city(nine, out_dir=self.scratch("city-nine"))
        self.assertTrue(analysis.flags.hubs)
        self.assertEqual([f.rel for f in analysis.files if f.is_hub], ["hub.py"])
        self.assertTrue(
            any("9 importable, non-test, non-vendored files" in note
                and "3 importers and 3 imports" in note
                for note in analysis.flags.notes),
            analysis.flags.notes,
        )
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        self.assertTrue({e["id"]: e["enabled"] for e in manifest["legend"]}["hubs"])


class TrendWindowTests(TempRepoCase):
    """The trend gate must cover the window the trend reads (Z-219)."""

    def _repo(self) -> str:
        repo = self.scratch()
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        for index in range(4):
            _write(repo, f"mod{index}.py", f"def f{index}():\n    return {index}\n")
        git_commit(repo, "initial", date=_day(0))
        # 11 more commits, all inside the last 60 days, so the "before" half
        # (days 90-180) holds only the single initial commit's worth.
        for n, offset in enumerate((100, 105, 110, 115, 120, 125, 130, 135, 140, 150, 160)):
            with open(os.path.join(repo, f"mod{n % 4}.py"), "a", encoding="utf-8") as fh:
                fh.write(f"\ndef extra{n}():\n    return {n}\n")
            git_commit(repo, f"edit {n}", date=_day(offset))
        return repo

    def test_trend_gate_covers_the_window_it_reads(self):
        analysis, _layout, result = self.build_city(self._repo(), out_dir=self.scratch("city"))
        span_days = (analysis.git.last_ts - analysis.git.first_ts) / 86400.0
        self.assertEqual(round(span_days), 160)
        self.assertEqual(analysis.git.commit_count, 12)
        # The lens is on: 160 days of history is more than the floor, and a
        # repository this size must not lose its trend lens over one bucket.
        self.assertTrue(analysis.flags.trend)
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        self.assertTrue({e["id"]: e["enabled"] for e in manifest["legend"]}["trend"])
        # ... and it is told that the third "before" bucket (days 150-180) is
        # empty, which is the difference between "steady" and "not measured".
        self.assertTrue(
            any("days 0-90 against days 90-180" in note and "150-180 day bucket cannot be filled" in note
                for note in analysis.flags.notes),
            analysis.flags.notes,
        )
        # The bucket arithmetic itself, in days.
        self.assertEqual(_unfilled_trend_bucket(160.0), (150.0, 180.0))
        self.assertEqual(_unfilled_trend_bucket(150.0), (150.0, 180.0))
        self.assertEqual(_unfilled_trend_bucket(95.0), (90.0, 120.0))
        self.assertIsNone(_unfilled_trend_bucket(TREND_WINDOW_DAYS))
        self.assertIsNone(_unfilled_trend_bucket(400.0))


class PopulationTests(TempRepoCase):
    """Which files is a count actually over? (Z-227)"""

    def _repo(self) -> str:
        repo = self.scratch()
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        # A vendored Python module this repository's own code imports: its TODOs
        # are its upstream's, and who imports it is still a real blast radius.
        _write(repo, "app.py",
               "import lib\nimport vendor.thing\n\ndef main():\n    # TODO: split this module\n"
               "    return lib.run() + vendor.thing.extra()\n")
        _write(repo, "lib.py", "def run():\n    # FIXME: give it a real name\n    return 1\n")
        _write(repo, "vendor/thing.py", "def extra():\n    # TODO: upstream owns this marker\n    return 2\n")
        git_commit(repo, "initial")
        return repo

    def test_each_list_names_its_population(self):
        analysis, layout, result = self.build_city(self._repo(), out_dir=self.scratch("city"))
        by_rel = {f.rel: f for f in analysis.files}
        # The vendored module really is reachable (that is the impact finding),
        # and it is really outside the code-file population both debt lists and
        # the debt total are counted over.
        self.assertEqual(by_rel["vendor/thing.py"].impact, 1)
        self.assertFalse(_is_code(by_rel["vendor/thing.py"]))
        self.assertEqual(by_rel["vendor/thing.py"].debt_markers, 0)

        listed = review(analysis)
        self.assertEqual(listed["debt"], ["app.py", "lib.py"])
        self.assertEqual(listed["populations"]["debt"], "code files only: vendored, binary, documentation "
                                                        "and data paths are excluded")
        self.assertTrue(any("Debt markers are counted and listed over this repository's 2 code file(s)"
                            in note for note in analysis.flags.notes), analysis.flags.notes)

        # The manifest's total is counted over the same population, by the same
        # predicate emit.py imports from here, so list and total cannot differ.
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        self.assertEqual(manifest["review"]["totals"]["debtFiles"], 2)
        self.assertEqual(manifest["review"]["totals"]["debtFiles"], len(listed["debt"]))
        self.assertEqual(manifest["review"]["totals"]["debt"], 2)

        # One signal, one population: report.py's impact list and this one.
        self.assertEqual(listed["impact"], ["lib.py", "vendor/thing.py"])
        rep = build_report(analysis, layout)
        self.assertEqual(sorted(row["path"] for row in rep["impact"]), sorted(listed["impact"]))
        self.assertTrue(listed["populations"]["impact"].endswith("(vendored included)"))


class FloorRiskTests(TempRepoCase):
    """Which floor is on fire, not just which building (Z-233)."""

    def _repo(self) -> str:
        repo = self.scratch()
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        # One long, decision-free function and one short definition holding all
        # the TODOs: length and risk disagree, which is the whole point.
        body = "def long_trivial():\n" + "".join(f"    x{i} = {i}\n" for i in range(40)) + "    return 0\n\n\n"
        marked = (
            "def marked_short():\n"
            "    # TODO: one\n    # TODO: two\n    # FIXME: three\n    # HACK: four\n    return 1\n\n\n"
        )
        # Four more marked definitions take the file past the five a building
        # names, so the cap has to disclose itself.
        padding = "".join(
            f"def pad{i}():\n    # TODO: pad {i}\n    return {i}\n\n\n" for i in range(4)
        )
        _write(repo, "wide.py", body + marked + padding)
        git_commit(repo, "initial")
        return repo

    def test_floor_payload_names_the_busiest_definition_not_only_the_longest(self):
        analysis, _layout, result = self.build_city(self._repo(), out_dir=self.scratch("city"))
        record = {f.rel: f for f in analysis.files}["wide.py"]
        # The longest definition is named, and it is not the one on fire.
        self.assertEqual(record.longest_floor[0], "long_trivial")
        self.assertEqual(record.max_complexity, 0)
        # The hottest definition is the marked one: four markers beat forty
        # lines of arithmetic.
        self.assertEqual(record.floor_risks[0]["name"], "marked_short")
        self.assertEqual(record.floor_risks[0]["debtMarkers"], 4)
        self.assertEqual(record.floor_risks[0]["loc"], 6)
        self.assertEqual(record.busiest_floor["name"], "marked_short")
        # The whole file is 46 lines across six definitions; `long_trivial` is
        # 41 of them and is last.
        self.assertEqual(sum(entry["debtMarkers"] for entry in record.floor_risks), 8)
        self.assertEqual([e["name"] for e in record.floor_risks],
                         ["marked_short", "pad0", "pad1", "pad2", "pad3"])
        # The cap is disclosed rather than silent: six definitions, five shown.
        self.assertEqual(len(record.floor_risks), 5)
        self.assertEqual(record.floor_risks_truncated, 1)
        self.assertTrue(any("more definitions than the 5 floors one building names" in note
                            for note in analysis.flags.notes), analysis.flags.notes)
        # Per-definition churn is honestly -1 on every floor: gitmeta keeps no
        # line ranges. It must not read as zero.
        self.assertEqual([entry["churn"] for entry in record.floor_risks], [-1] * 5)
        self.assertTrue(any("Per-definition churn is not available" in note and "never 0" in note
                            for note in analysis.flags.notes), analysis.flags.notes)


class AgeImpactTests(TempRepoCase):
    """Old AND central is its own number (Z-236)."""

    def _repo(self) -> str:
        repo = self.scratch()
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        # Born on day 0: the central old file, and the old file nobody reaches.
        _write(repo, "core.py", "def run():\n    return 1\n")
        _write(repo, "orphan.py", "def lonely():\n    return 2\n")
        for n in range(3):
            _write(repo, f"u{n}.py", "import core\n\ndef use():\n    return core.run()\n")
        _write(repo, "tests/test_fresh.py", "")
        git_commit(repo, "old cohort", date=_day(0))
        # Born later: the central new file, with the same blast radius.
        _write(repo, "fresh.py", "def run():\n    return 3\n")
        git_commit(repo, "fresh arrives", date=_day(250))
        for n in range(3):
            _write(repo, f"v{n}.py", "import fresh\n\ndef use():\n    return fresh.run()\n")
        _write(repo, "tests/test_fresh.py", "import fresh\n\ndef test_fresh():\n    assert fresh.run() == 3\n")
        git_commit(repo, "new cohort", date=_day(255))
        with open(os.path.join(repo, "orphan.py"), "a", encoding="utf-8") as fh:
            fh.write("\n# touched recently, born long ago\n")
        git_commit(repo, "orphan touched", date=_day(300))
        return repo

    def test_old_and_central_is_its_own_number(self):
        analysis, _layout, _result = self.build_city(self._repo(), out_dir=self.scratch("city"))
        by_rel = {f.rel: f for f in analysis.files}
        self.assertTrue(analysis.flags.age)
        # 300 days old and reached by three files; 50 days old and also reached
        # by three; 300 days old and reached by nobody.
        self.assertEqual((by_rel["core.py"].age_days, by_rel["core.py"].impact), (300.0, 3))
        self.assertEqual(by_rel["core.py"].age_impact, 900.0)
        self.assertEqual((by_rel["fresh.py"].age_days, by_rel["fresh.py"].impact), (50.0, 3))
        self.assertEqual(by_rel["fresh.py"].age_impact, 150.0)
        self.assertEqual(by_rel["orphan.py"].age_impact, 0.0)
        # Old and central outranks both neighbours of the same signal.
        self.assertEqual(
            [f.rel for f in sorted(analysis.files, key=lambda f: (-f.age_impact, f.rel))][:3],
            ["core.py", "fresh.py", "orphan.py"],
        )
        # `metrics._finalize_zombies` drops any file with an impact, so the
        # old-and-central file is in neither the zombie list nor a hotspot --
        # this is the number that says so.
        self.assertFalse(by_rel["core.py"].zombie)
        self.assertTrue(by_rel["orphan.py"].zombie)

        # -1 when the age half was never measured, not 0: silence is not a
        # claim that nothing imports the file.
        probe = [SimpleNamespace(age_days=300.0, impact=3), SimpleNamespace(age_days=10.0, impact=2)]
        _finalize_age_impact(probe, True)
        self.assertEqual([r.age_impact for r in probe], [900.0, 20.0])
        _finalize_age_impact(probe, False)
        self.assertEqual([r.age_impact for r in probe], [-1.0, -1.0])


class DegenerateRepoTests(TempRepoCase):
    def test_single_commit_repo_raises_no_history_signals(self):
        repo = self.scratch()
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        _write(repo, "a.py", "def a():\n    return 1\n")
        _write(repo, "b.py", "def b():\n    return 1\n")
        git_commit(repo, "only")
        analysis, _layout, result = self.build_city(repo)
        self.assertFalse(analysis.flags.hotspots)
        self.assertFalse(analysis.flags.knowledge)
        self.assertFalse(any(f.is_hotspot or f.knowledge_risk or f.is_orphan for f in analysis.files))
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        legend = {e["id"]: e["enabled"] for e in manifest["legend"]}
        self.assertFalse(legend["hotspots"])
        self.assertFalse(legend["knowledge"])


if __name__ == "__main__":
    unittest.main()
