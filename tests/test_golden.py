"""End-to-end golden tests against the tiny fixture repository.

Every expectation here is derivable by hand from the committed template, so the
test fails loudly if a metric silently changes meaning.
"""

from __future__ import annotations

import json
import os
import unittest

from support import (
    TempRepoCase,
    load_manifest,
    make_repo,
    read_bytes,
    read_json,
    read_string_table,
    resolve,
)

from analyzer.walk import FileWalker

# The frozen prefix of `emit.INDEX_COLUMNS`, copied here rather than imported so
# that a change to the live table has to be a change to this line too.
INDEX_COLUMNS_FROZEN = (
    "id", "district", "archetype", "language", "ext", "name", "flags", "loc", "age", "heat", "path",
    "owner", "cx", "fanin", "fanout", "delta", "impact", "fixes", "trend", "debt", "depth",
)


class GoldenCityTests(TempRepoCase):
    def _city(self, **kwargs):
        repo = make_repo(
            self.scratch(),
            authors=kwargs.pop("authors", ("Ada Lovelace", "Grace Hopper")),
            dates=kwargs.pop(
                "dates",
                (
                    "2024-01-01T10:00:00+00:00",
                    "2024-02-01T10:00:00+00:00",
                    "2024-03-01T10:00:00+00:00",
                ),
            ),
        )
        analysis, layout, result = self.build_city(repo, **kwargs)
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        manifest = load_manifest(result.out_dir)
        return repo, analysis, layout, result, manifest, strings

    def test_shape_is_known(self):
        _repo, analysis, layout, _result, manifest, strings = self._city()

        names = sorted(resolve(strings, d["key"]) for d in manifest["districts"])
        self.assertEqual(names, ["(root)", "alpha", "beta", "delta gamma"])
        self.assertEqual(manifest["meta"]["districtDepth"], 1,
                         "depth 2 would split beta into single-building districts")
        self.assertEqual(manifest["meta"]["buildingCount"], len(analysis.files))

    def test_gitignored_files_are_not_buildings(self):
        _repo, _analysis, _layout, _result, manifest, strings = self._city()
        paths = set()
        for district in manifest["districts"]:
            with open(
                os.path.join(self._tmp, "city", district["chunk"]), encoding="utf-8"
            ) as fh:
                for building in json.load(fh)["buildings"]:
                    paths.add(resolve(strings, building["path"]))
        self.assertNotIn("debug.log", paths)
        self.assertNotIn(".DS_Store", paths)
        self.assertFalse(any(p.startswith("build/") for p in paths))
        self.assertGreaterEqual(manifest["meta"]["noiseExcluded"], 4)

    def test_town_hall_only_where_a_readme_lives(self):
        _repo, _analysis, _layout, _result, manifest, strings = self._city()
        by_name = {resolve(strings, d["key"]): d for d in manifest["districts"]}
        self.assertTrue(by_name["alpha"]["hasReadme"])
        self.assertTrue(by_name["(root)"]["hasReadme"])
        self.assertFalse(by_name["beta"]["hasReadme"])
        self.assertFalse(by_name["delta gamma"]["hasReadme"])
        self.assertEqual(manifest["stats"]["districtsWithReadme"], 2)

    def test_archetypes_follow_the_legend(self):
        _repo, _analysis, layout, result, _manifest, strings = self._city()
        archetypes = {}
        for district in _manifest["districts"]:
            with open(
                os.path.join(result.out_dir, district["chunk"]), encoding="utf-8"
            ) as fh:
                for building in json.load(fh)["buildings"]:
                    archetypes[resolve(strings, building["path"])] = building["archetype"]

        self.assertEqual(archetypes["beta/tests/test_pipeline.py"], "park")
        self.assertEqual(archetypes["beta/data/counts.csv"], "silo")
        self.assertEqual(archetypes["huge.json"], "silo")
        self.assertEqual(archetypes["alpha/README.md"], "town_hall")
        self.assertIn(archetypes["beta/pipeline.py"], {"tower", "slab", "warehouse"})

    def test_data_silo_height_comes_from_rows_not_bytes(self):
        _repo, _analysis, _layout, result, manifest, strings = self._city()
        for district in manifest["districts"]:
            with open(
                os.path.join(result.out_dir, district["chunk"]), encoding="utf-8"
            ) as fh:
                for building in json.load(fh)["buildings"]:
                    path = resolve(strings, building["path"])
                    if path == "huge.json":
                        self.assertEqual(building["rows"], 50)
                        # 494 bytes, 50 rows, and at most one physical line.
                        self.assertLessEqual(building["physicalLines"], 1)
                    if path == "beta/data/counts.csv":
                        self.assertEqual(building["rows"], 4)

    def test_notebook_interior_is_cell_source_not_the_wrapper(self):
        _repo, _analysis, _layout, result, manifest, strings = self._city()
        building = self._find(result.out_dir, manifest, strings, "beta/notebook.ipynb")
        detail = read_json(os.path.join(result.out_dir, building["detail"]))
        source = read_bytes(os.path.join(result.out_dir, building["source"]))

        self.assertGreater(detail["srcBytes"], 0)
        self.assertIn(b"math.pi", source)
        # The base64 PNG output must not be anywhere in the interior.
        self.assertNotIn(b"iVBORw0KGgo", source)
        self.assertGreater(len(detail["floors"]), 0)

    def test_floor_slices_are_exact_source(self):
        _repo, _analysis, _layout, result, manifest, strings = self._city()
        building = self._find(result.out_dir, manifest, strings, "alpha/main.py")
        detail = read_json(os.path.join(result.out_dir, building["detail"]))
        source = read_bytes(os.path.join(result.out_dir, building["source"]))

        slices = {}
        for floor in detail["floors"]:
            name = resolve(strings, floor["name"])
            slices[name] = source[floor["srcOffset"] : floor["srcOffset"] + floor["srcLength"]]

        self.assertTrue(slices["documented"].startswith(b"def documented("))
        self.assertTrue(slices["Alpha"].startswith(b"class Alpha:"))
        self.assertTrue(slices["bare"].startswith(b"    def bare("))
        self.assertIn(b"return a + b", slices["documented"])

    def test_flags_are_computed_from_the_legend_rules(self):
        _repo, _analysis, _layout, _result, manifest, _strings = self._city()
        flags = manifest["flags"]
        self.assertTrue(flags["authorship"], "two authors should enable mayors")
        self.assertTrue(flags["recency"], "three commit dates should enable weathering")
        self.assertTrue(flags["coupling"], "two small overlapping commits should enable bridges")
        self.assertFalse(flags["churn"], "three commits is below the churn threshold")

    def test_configuration_disables_degenerate_legend_entries(self):
        repo = make_repo(self.scratch("single"), authors=("Ada Lovelace",))
        from support import DEMO_SMALL  # noqa: F401  (path constants live in support)

        analysis, layout, result = self.build_city(repo)
        manifest = load_manifest(result.out_dir)
        flags = manifest["flags"]
        self.assertFalse(flags["authorship"])
        self.assertFalse(flags["recency"])
        self.assertTrue(any("Single author" in n for n in self._notes(result.out_dir)))

        legend = {entry["id"]: entry["enabled"] for entry in manifest["legend"]}
        self.assertFalse(legend["author_tint"])
        self.assertFalse(legend["weathering"])
        # The drop-out is announced rather than silently drawn.
        self.assertTrue(legend["height"])

    def test_age_disabled_when_every_file_is_born_in_the_same_commit(self):
        # _city()'s later commits only edit alpha/main.py and README.md; every
        # file (including the ones never touched again) is born in commit 1.
        _repo, _analysis, _layout, result, manifest, _strings = self._city()
        self.assertFalse(manifest["flags"]["age"])
        self.assertTrue(any("birth date" in n for n in self._notes(result.out_dir)))
        legend = {entry["id"]: entry["enabled"] for entry in manifest["legend"]}
        self.assertFalse(legend["new_construction"])

    def test_age_enabled_and_new_file_flagged_when_born_later(self):
        import support

        repo = self.scratch()
        support.make_repo(repo, commit=False)
        support.git_commit(repo, "initial", date="2023-01-01T10:00:00+00:00")
        with open(os.path.join(repo, "alpha", "fresh.py"), "w", encoding="utf-8") as fh:
            fh.write("def fresh():\n    return 1\n")
        support.git_commit(repo, "add a new file", date="2023-12-20T10:00:00+00:00")

        analysis, layout, result = self.build_city(repo)
        manifest = load_manifest(result.out_dir)
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        self.assertTrue(manifest["flags"]["age"])

        by_path = {}
        for district in manifest["districts"]:
            chunk = read_json(os.path.join(result.out_dir, district["chunk"]))
            for building in chunk["buildings"]:
                by_path[resolve(strings, building["path"])] = building

        self.assertTrue(by_path["alpha/fresh.py"]["isNew"])
        self.assertEqual(by_path["alpha/fresh.py"]["era"], "new")
        self.assertFalse(by_path["alpha/main.py"]["isNew"])
        # main.py is tied for oldest with every other file from the initial
        # commit, so ties may land it in either of the two older tertiles --
        # but never in "new", the strictly-younger file's own bucket.
        self.assertNotEqual(by_path["alpha/main.py"]["era"], "new")

    def test_downtown_marks_the_most_imported_file(self):
        import support

        repo = self.scratch()
        os.makedirs(os.path.join(repo, "pkg"))
        with open(os.path.join(repo, "pkg", "__init__.py"), "w", encoding="utf-8") as fh:
            fh.write("")
        with open(os.path.join(repo, "pkg", "utils.py"), "w", encoding="utf-8") as fh:
            fh.write("def helper():\n    return 1\n")
        with open(os.path.join(repo, "pkg", "a.py"), "w", encoding="utf-8") as fh:
            fh.write("from pkg import utils\n\n\ndef use_a():\n    return utils.helper()\n")
        with open(os.path.join(repo, "pkg", "b.py"), "w", encoding="utf-8") as fh:
            fh.write("from pkg.utils import helper\n\n\ndef use_b():\n    return helper()\n")
        for name in "cdef":
            with open(os.path.join(repo, "pkg", f"{name}.py"), "w", encoding="utf-8") as fh:
                fh.write(f"def {name}_fn():\n    return '{name}'\n")

        support._run(["init", "-q"], repo)
        support._run(["config", "user.email", "test@example.com"], repo)
        support._run(["config", "user.name", "Test"], repo)
        support.git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")

        analysis, layout, result = self.build_city(repo)
        manifest = load_manifest(result.out_dir)
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        self.assertTrue(manifest["flags"]["centrality"])

        by_path = {}
        for district in manifest["districts"]:
            chunk = read_json(os.path.join(result.out_dir, district["chunk"]))
            for building in chunk["buildings"]:
                by_path[resolve(strings, building["path"])] = building

        self.assertEqual(by_path["pkg/utils.py"]["importInDegree"], 2)
        self.assertTrue(by_path["pkg/utils.py"]["downtown"])
        self.assertFalse(by_path["pkg/c.py"]["downtown"])
        self.assertFalse(by_path["pkg/a.py"]["downtown"])

    def test_sole_tenant_flags_a_single_owner_with_enough_commits(self):
        import support

        repo = self.scratch()
        support.make_repo(repo, commit=False)
        support.git_commit(repo, "initial", author="Ada Lovelace", date="2024-01-01T10:00:00+00:00")
        for i in range(2):
            with open(os.path.join(repo, "alpha", "main.py"), "a", encoding="utf-8") as fh:
                fh.write(f"\n# revision {i}\n")
            support.git_commit(repo, f"solo revision {i}", author="Ada Lovelace", date=f"2024-0{i + 2}-01T10:00:00+00:00")
        for i in range(2):
            with open(os.path.join(repo, "README.md"), "a", encoding="utf-8") as fh:
                fh.write(f"\nshared revision {i}\n")
            support.git_commit(
                repo, f"shared revision {i}",
                author="Ada Lovelace" if i % 2 else "Grace Hopper",
                date=f"2024-0{i + 4}-01T10:00:00+00:00",
            )

        analysis, layout, result = self.build_city(repo)
        manifest = load_manifest(result.out_dir)
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        self.assertTrue(manifest["flags"]["authorship"])

        by_path = {}
        for district in manifest["districts"]:
            chunk = read_json(os.path.join(result.out_dir, district["chunk"]))
            for building in chunk["buildings"]:
                by_path[resolve(strings, building["path"])] = building

        self.assertTrue(by_path["alpha/main.py"]["soleTenant"])

    def test_include_noise_adds_ruins(self):
        repo = make_repo(self.scratch())
        _analysis, _layout, clean = self.build_city(repo, out_dir=os.path.join(self._tmp, "clean"))
        _a2, _l2, noisy = self.build_city(
            repo, out_dir=os.path.join(self._tmp, "noisy"), include_noise=True
        )
        clean_manifest = load_manifest(clean.out_dir)
        noisy_manifest = load_manifest(noisy.out_dir)
        self.assertGreater(
            noisy_manifest["meta"]["buildingCount"], clean_manifest["meta"]["buildingCount"]
        )
        strings = read_string_table(os.path.join(noisy.out_dir, "strings.bin"))
        ruins = 0
        for district in noisy_manifest["districts"]:
            with open(
                os.path.join(noisy.out_dir, district["chunk"]), encoding="utf-8"
            ) as fh:
                for building in json.load(fh)["buildings"]:
                    if building["isRuin"]:
                        ruins += 1
        self.assertGreater(ruins, 0)

    # -- helpers -------------------------------------------------------
    def _find(self, out_dir, manifest, strings, path):
        for district in manifest["districts"]:
            with open(os.path.join(out_dir, district["chunk"]), encoding="utf-8") as fh:
                for building in json.load(fh)["buildings"]:
                    if resolve(strings, building["path"]) == path:
                        return building
        raise AssertionError(f"{path} not found in city")

    def _notes(self, out_dir):
        manifest = load_manifest(out_dir)
        strings = read_string_table(os.path.join(out_dir, "strings.bin"))
        return [resolve(strings, i) for i in manifest["stats"]["notes"]]


class ParserSignalTests(TempRepoCase):
    """Z-207: debt is one field, one vendored filter and one sort key."""

    def _debt_repo(self) -> str:
        import support

        repo = self.scratch()
        support.make_repo(repo, commit=False)
        # A vendored file carrying three comment-scoped markers. Its debt is
        # its upstream's, not this repository's.
        vendored = os.path.join(repo, "vendor", "lib.py")
        os.makedirs(os.path.dirname(vendored))
        with open(vendored, "w", encoding="utf-8") as fh:
            fh.write(
                "# TODO: upstream one\n"
                "def vendored_one():\n"
                "    return 1  # FIXME: upstream two\n"
                "\n"
                "\n"
                "# HACK: upstream three\n"
                "def vendored_two():\n"
                "    return 2\n"
            )
        # Two files of the repository's own, with different marker counts so
        # the order below is a real ranking and not an artefact of a tie.
        with open(os.path.join(repo, "alpha", "many.py"), "w", encoding="utf-8") as fh:
            fh.write(
                "# TODO: one\n"
                "# FIXME: two\n"
                "# HACK: three\n"
                "def many():\n"
                "    return 0\n"
            )
        with open(os.path.join(repo, "alpha", "one.py"), "w", encoding="utf-8") as fh:
            fh.write("# TODO: four\ndef one():\n    return 0\n")
        support.git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        return repo

    def test_debt_is_one_field_one_filter_and_one_sort_key(self):
        from analyzer import health
        from analyzer import report as report_mod
        from analyzer.metrics import debt_lines, debt_total, has_debt

        repo = self._debt_repo()
        analysis, layout, result = self.build_city(repo)
        by_rel = {f.rel: f for f in analysis.files}

        # The vendored exclusion is applied where the field is written, so the
        # two fields cannot disagree: a vendored file carries neither a count
        # nor a list, and a file of the repository's own carries both.
        vendored = by_rel["vendor/lib.py"]
        self.assertEqual(vendored.debt_markers, 0)
        self.assertEqual(vendored.debt, [])
        self.assertEqual(debt_total(vendored), 0)
        self.assertEqual(debt_lines(vendored), [])
        self.assertFalse(has_debt(vendored))

        many = by_rel["alpha/many.py"]
        self.assertEqual(many.debt_markers, 3)
        self.assertEqual(len(many.debt), 3)
        self.assertEqual([marker for _line, marker, _text in many.debt], ["TODO", "FIXME", "HACK"])

        # The invariant every file, not just the two the fixture names.
        self.assertEqual(
            [(f.rel, f.debt_markers, len(f.debt)) for f in analysis.files
             if f.debt_markers != len(f.debt)],
            [],
            "debt_markers and len(debt) must be the same number for every file",
        )

        # One sort key: the report's `len(debt) or debt_markers` and health's
        # `-debt_markers` are the same number, so the two lists are the same
        # list, in the same order -- and neither carries the vendored path.
        rep = report_mod.build_report(analysis, layout)
        review = health.review(analysis)
        report_paths = [row["path"] for row in rep["debt"]]
        self.assertEqual(report_paths, review["debt"])
        self.assertEqual(report_paths, ["alpha/many.py", "alpha/one.py"])
        self.assertNotIn("vendor/lib.py", report_paths)
        self.assertNotIn("vendor/lib.py", review["debt"])
        # ... and the count the report prints beside the list is the count the
        # list is sorted by, which is the only way "markers: 12, first: ''" can
        # no longer be printed.
        self.assertEqual([row["markers"] for row in rep["debt"]], [3, 1])
        self.assertTrue(all(row["first"] for row in rep["debt"]))

        # The manifest total counts the same files the list does.
        self.assertEqual(result.manifest["review"]["totals"]["debt"], 4)
        self.assertEqual(result.manifest["review"]["totals"]["debtFiles"], 2)


class BuildingCodeTests(TempRepoCase):
    """Z-208: "decision points in one definition" has one definition."""

    def _classy_repo(self) -> str:
        import support

        repo = self.scratch()
        support.make_repo(repo, commit=False)
        # One class whose own body is 39 decisions because thirteen of its
        # methods carry three each -- the shape the four definitions disagreed
        # on: the class total is a sum, and only a method is a definition.
        methods = "".join(
            f"    def m{i}(self, x):\n"
            + "".join(f"        if x == {j}:\n            x = x + {j}\n" for j in range(3))
            + "\n"
            for i in range(13)
        )
        with open(os.path.join(repo, "alpha", "classy.py"), "w", encoding="utf-8") as fh:
            fh.write("class Wide:\n" + methods)
        # A plain function, so the file has a definition the class cannot
        # out-sum either.
        with open(os.path.join(repo, "alpha", "flat.py"), "w", encoding="utf-8") as fh:
            fh.write("def busy(x):\n" + "".join(f"    if x == {i}:\n        x += {i}\n" for i in range(18)))
        support.git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        return repo

    def test_one_measure_of_decision_points_in_one_definition(self):
        from analyzer.architecture import CODE_LIMITS
        from analyzer.metrics import (
            DECISION_POINT_MEASURES,
            decision_points_in_one_definition,
        )
        from analyzer.report import BUDGETS

        analysis, _layout, result = self.build_city(self._classy_repo())
        by_rel = {f.rel: f for f in analysis.files}
        classy = by_rel["alpha/classy.py"]
        flat = by_rel["alpha/flat.py"]

        # The class total is a sum over its methods; the canonical answer is the
        # method figure, because `is_braced` is a per-definition claim and the
        # cross-bracing is drawn on a method.
        class_total = max(int(fl.complexity) for fl in classy.floors)
        method_figure = max(
            int(fl.complexity) for fl in classy.floors if fl.kind == "method"
        )
        self.assertEqual(class_total, 3 * 13)
        self.assertEqual(method_figure, 3)
        self.assertEqual(decision_points_in_one_definition(classy), method_figure)
        self.assertEqual(classy.max_complexity, method_figure)
        self.assertEqual(classy.brace_complexity, method_figure)

        # The two former definitions -- read from the *shipped* tables, both fed
        # by the same .zion/rules.json -- now return the canonical number, and
        # it is the method figure rather than the class sum.
        self.assertEqual(CODE_LIMITS["max_cx"][0](classy), method_figure)
        self.assertEqual(BUDGETS["max_function_cx"][1](classy), method_figure)
        self.assertNotEqual(CODE_LIMITS["max_cx"][0](classy), class_total)
        self.assertNotEqual(BUDGETS["max_function_cx"][1](classy), class_total)

        # Every file, and every one of the four former answers, agrees.
        for record in analysis.files:
            canonical = decision_points_in_one_definition(record)
            self.assertEqual(
                [
                    record.max_complexity,
                    CODE_LIMITS["max_cx"][0](record),
                    BUDGETS["max_function_cx"][1](record),
                ],
                [canonical] * 3,
                f"{record.rel}: the four measures disagree",
            )
            self.assertGreaterEqual(record.brace_complexity, 0)
            self.assertLessEqual(record.brace_complexity, canonical)

        # ... and the `cx` index cell is that number. The column is frozen, so
        # this is a statement about the value, not a new column.
        self.assertEqual(flat.max_complexity, 18)
        self.assertEqual(CODE_LIMITS["max_cx"][0](flat), 18)
        columns = result.manifest["indexColumns"]
        self.assertEqual(columns[columns.index("cx")], "cx")
        self.assertEqual(tuple(columns[:21]), INDEX_COLUMNS_FROZEN, "the first 21 columns are frozen")
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        rows = read_json(os.path.join(result.out_dir, "index.json"))
        cx = columns.index("cx")
        path_col = columns.index("path")
        cells = {resolve(strings, row[path_col]): row[cx] for row in rows}
        self.assertEqual(cells["alpha/classy.py"], method_figure)
        self.assertEqual(cells["alpha/flat.py"], 18)

        # The three other former sites are named here so a reader who finds one
        # knows what it is looking at.
        self.assertEqual(
            sorted(DECISION_POINT_MEASURES),
            ["analyzer/architecture.py", "analyzer/health.py",
             "analyzer/report.py", "analyzer/testmap.py"],
        )


class PureFunctionTests(unittest.TestCase):
    """Z-210: "top 5%" is one fraction with a stated denominator."""

    def test_every_module_level_constant_resolves(self):
        """A forward reference must fail in the module that owns it.

        Two of this programme's breakages were a module-level constant used
        above its definition (`_COMPLEXITY_NODES` in `parse/python_ast.py`,
        `DOWNTOWN_MIN_FILES` here), and neither was visible at the site: the
        first surfaced as "no imports resolved" several modules away, because
        `analyze` swallows a per-file parse error, and the second surfaced as
        somebody else's build crash. A module-level `NameError` raises at
        *import*, so a test that imports this module is the cheapest possible
        detector -- but only if that test lives in the file which owns the
        module, which is why it is here and not in a peer's suite. The walk
        below then touches every module-level constant, so a value that binds
        but does not resolve fails here too.
        """
        from analyzer import metrics

        missing = []
        for name in sorted(dir(metrics)):
            if name.startswith("__"):
                continue
            value = getattr(metrics, name)
            if isinstance(value, type) or callable(value):
                continue  # a function or a class: its body is not a constant
            # repr() forces a lazy proxy, a descriptor or a broken __str__ to
            # resolve, which is where a forward reference actually shows up.
            try:
                repr(value)
            except Exception as error:  # noqa: BLE001 - the point is to name it
                missing.append(f"{name}: {error!r}")
        self.assertEqual(missing, [], f"analyzer/metrics.py constants do not resolve: {missing}")

        # And the three that are referenced inside module-level literals, which
        # a `dir()` walk cannot reach because they are never bound to a name of
        # their own at the point of use.
        for name in (
            "TOP_FRACTION", "TOP_FRACTION_MINIMUM", "OVERSIZED_MIN_LOC",
            "DOWNTOWN_FRACTION", "DOWNTOWN_MIN_FILES", "CBD_DENSITY_MULTIPLE",
            "DEFINITION_FLOOR_KINDS", "FOLDER_ROLLUP_KEYS",
        ):
            self.assertTrue(hasattr(metrics, name), f"metrics.{name} is gone")
        self.assertEqual(metrics.DOWNTOWN_FRACTION, metrics.TOP_FRACTION)
        self.assertEqual(sorted(metrics.DECISION_POINT_MEASURES), [
            "analyzer/architecture.py", "analyzer/health.py",
            "analyzer/report.py", "analyzer/testmap.py",
        ])
        self.assertEqual(sorted(metrics.TOP_FRACTION_POLICIES), [
            "bugprone", "downtown", "hotspots", "oversized",
        ])
        self.assertEqual(sorted(metrics.IMPORT_GRAPH_VIEWS), [
            "blast radius", "cycles", "folder Ca/Ce and the matrix", "hidden coupling",
        ])

    def test_top_five_percent_names_its_population(self):
        from analyzer import health
        from analyzer.metrics import (
            DOWNTOWN_FRACTION,
            OVERSIZED_MIN_LOC,
            TOP_FRACTION,
            TOP_FRACTION_POLICIES,
            top_fraction,
        )

        # The one fraction, in every place it is written.
        self.assertEqual(TOP_FRACTION, 0.05)
        self.assertEqual(health.HOTSPOT_FRACTION, TOP_FRACTION)
        self.assertEqual(health.BUGPRONE_FRACTION, TOP_FRACTION)
        self.assertEqual(health.OVERSIZED_PERCENTILE, 1 - TOP_FRACTION)
        self.assertEqual(OVERSIZED_MIN_LOC, health.OVERSIZED_MIN_LOC)
        self.assertEqual(DOWNTOWN_FRACTION, TOP_FRACTION)

        # Every cut names the population its fraction is taken over. Four cuts,
        # four denominators, four sentences -- and none of them repeats
        # another's, which is the defect: the legend promises one number.
        self.assertEqual(
            sorted(TOP_FRACTION_POLICIES),
            ["bugprone", "downtown", "hotspots", "oversized"],
        )
        denominators = set()
        for name, policy in TOP_FRACTION_POLICIES.items():
            self.assertTrue(policy["site"], f"{name} does not say where it is computed")
            self.assertTrue(policy["denominator"], f"{name} does not name its population")
            self.assertTrue(policy["note"], f"{name} does not say what its fraction is worth")
            self.assertEqual(policy["fraction"], TOP_FRACTION)
            denominators.add(policy["denominator"])
        self.assertEqual(
            len(denominators), len(TOP_FRACTION_POLICIES),
            "two cuts claim the same denominator, so the table is not naming anything",
        )

        # -- one repository where 60% of the code files score zero ------------
        # 10 code files, 4 of them with any commit history at all. The
        # fraction is 5% of 10, which rounds to 0, so the floor of 1 answers --
        # and the floor *is* a tenth of the repository, not a fiftieth.
        code_files = [f"m{i}" for i in range(10)]
        scored = code_files[:4]
        self.assertEqual(len(scored) / len(code_files), 0.4, "60% of the files score zero")
        count, share, denominator = top_fraction(scored, TOP_FRACTION, 1)
        self.assertEqual((count, denominator), (1, 4))
        self.assertEqual(share, 0.25, "the realised share of the files that were ranked")
        self.assertEqual(count / len(code_files), 0.1, "a tenth of the repository, not a fiftieth")
        # The same cut taken over the whole repository instead: a different
        # denominator is a different answer, which is the whole point.
        self.assertEqual(top_fraction(code_files, TOP_FRACTION, 1), (1, 0.1, 10))

        # -- one repository of 400 equal-sized files --------------------------
        equal = [f"m{i}" for i in range(400)]
        self.assertEqual(top_fraction(equal, TOP_FRACTION, 1), (20, 0.05, 400))
        # A percentile *rank* with ties sharing the higher rank is the other
        # mechanism, and it is not a fraction of anything: at a 0.95 rank all
        # 400 identical files qualify, so the share is 1.0.
        from analyzer.health import _rank

        ranks = _rank([(rel, 100.0) for rel in equal])
        percentile_cut = [rel for rel, rank in ranks.items() if rank >= 1 - TOP_FRACTION]
        self.assertEqual(len(percentile_cut), 400)
        self.assertNotEqual(
            len(percentile_cut) / len(equal),
            TOP_FRACTION,
            "this is the mechanism the table warns about, stated as a number",
        )

        # -- a two-file repository -------------------------------------------
        self.assertEqual(top_fraction(["a", "b"], TOP_FRACTION, 1), (1, 0.5, 2))
        self.assertEqual(top_fraction([], TOP_FRACTION, 1), (1, 0.0, 0))

        # The floor, not the fraction, is the answer in two of the three, and
        # `top_fraction` hands the caller the share so it can be said out loud.
        for population, floor in ((scored, 1), (["a", "b"], 1), (["a", "b", "c", "d", "e"], 1)):
            _count, realised, _denominator = top_fraction(population, TOP_FRACTION, floor)
            self.assertGreater(realised, TOP_FRACTION, "the floor, not the fraction, decided it")
        # ... and where nothing overrode it, the realised share *is* the
        # fraction, which is the only case in which "the top 5%" is a true
        # sentence about the repository.
        _count, realised, _denominator = top_fraction(equal, TOP_FRACTION, 1)
        self.assertEqual(realised, TOP_FRACTION)


class RepoSignalTests(TempRepoCase):
    """Z-209: four import graphs, one edge set, three named filters."""

    def _graph_repo(self) -> str:
        import support

        repo = self.scratch()
        support.make_repo(repo, commit=False)
        files = {
            # The package's __init__ re-exports api, and api reaches back
            # through the package: a re-export hop, which is a real edge and
            # not a cycle.
            "app/__init__.py": "from app import api\n",
            "app/api.py": "from app import util\nfrom other import shared\n",
            "app/util.py": "from app import api\n",
            # A design folder app/ imports: the one cross-district edge, so
            # Ca/Ce has a number to be.
            "other/shared.py": "def shared_helper():\n    return 1\n",
            # A cycle made entirely of spec code: found by the cycle lens, and
            # invisible to every design view below.
            "tests/__init__.py": "from tests import helper\n",
            "tests/helper.py": "from tests import test_api\n",
            "tests/test_api.py": "from tests import helper\nfrom app import api\nfrom app import util\n",
            # Vendored: a real edge in the measurement, no edge in the design.
            "vendor/blob.py": "from app import api\n",
        }
        for rel, body in files.items():
            path = os.path.join(repo, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(body)
        support.git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        # Three further commits that change two design files together and
        # neither import: the co-change hidden coupling is made of, in two
        # different folders, so it has to pass the same eligibility filter.
        for n in range(3):
            for rel in ("other/shared.py", "alpha/main.py"):
                with open(os.path.join(repo, rel), "a", encoding="utf-8") as fh:
                    fh.write(f"\n# revision {n}\n")
            support.git_commit(repo, f"co-change {n}", date=f"2024-02-{n + 1:02d}T10:00:00+00:00")
        return repo

    def test_one_import_graph_feeds_cycles_impact_and_ca_ce(self):
        from analyzer.health import strongly_connected
        from analyzer.metrics import (
            IMPORT_GRAPH_NOTE,
            IMPORT_GRAPH_VIEWS,
            cycle_graph,
            dependent_graph,
            design_edges,
            import_edges,
        )

        analysis, _layout, _result = self.build_city(self._graph_repo())
        by_rel = {f.rel: f for f in analysis.files}
        files = analysis.files

        # The one edge set: everything the resolver found, with no filter. The
        # re-export hop, the spec edges and the vendored edge are all in it,
        # because all three happened.
        edges = import_edges(files)
        self.assertIn("app/api.py", edges.get("app/__init__.py", set()))
        self.assertIn("app/util.py", edges.get("app/api.py", set()))
        self.assertIn("app/api.py", edges.get("app/util.py", set()))
        self.assertEqual(
            edges.get("tests/test_api.py", set()),
            {"app/api.py", "app/util.py", "tests/helper.py"},
        )
        self.assertIn("app/api.py", edges.get("vendor/blob.py", set()))
        self.assertTrue(analysis.flags.imports)

        # Every shipped graph is a view of that set, so the test can print the
        # membership it is comparing rather than a bare disagreement.
        everything = {(a, b) for a, targets in edges.items() for b in targets}
        for view, predicate in (
            ("cycle lens", cycle_graph),
            ("blast radius", dependent_graph),
        ):
            shipped = {(a, b) for a, targets in predicate(files).items() for b in targets}
            self.assertTrue(
                shipped <= everything,
                f"the {view} view has an edge the one graph does not: {sorted(shipped - everything)}",
            )
        matrix = set(design_edges(files))
        self.assertTrue(
            matrix <= everything,
            f"the folder matrix has an edge the one graph does not: {sorted(matrix - everything)}",
        )

        # The cycle lens: the design cycle is found, the spec cycle is found,
        # and the re-export hop is not mistaken for one.
        self.assertEqual(analysis.cycles, strongly_connected(cycle_graph(files)))
        self.assertEqual(
            sorted(analysis.cycles),
            [["app/api.py", "app/util.py"], ["tests/helper.py", "tests/test_api.py"]],
        )
        self.assertNotIn("app/__init__.py", {m for cycle in analysis.cycles for m in cycle})

        # The blast radius: the same edge set, design files only. app/api.py is
        # imported by the package's __init__ (kept: a re-export is an importer)
        # and by the vendored blob and the spec file (dropped: neither is a
        # dependent this repository has), and by its cycle partner, so both
        # files of the design cycle reach two files each.
        self.assertEqual(by_rel["app/api.py"].impact, 2)
        self.assertEqual(by_rel["app/util.py"].impact, 2)
        self.assertEqual(by_rel["other/shared.py"].impact, 3)
        self.assertEqual(by_rel["app/__init__.py"].impact, 0)
        self.assertEqual(by_rel["tests/helper.py"].impact, 0)
        self.assertEqual(by_rel["tests/test_api.py"].impact, 0)
        self.assertEqual(by_rel["vendor/blob.py"].impact, 0)
        self.assertEqual(
            set(dependent_graph(files)),
            {"app/__init__.py", "app/api.py", "app/util.py"},
            "the spec file and the vendored blob are not design sources",
        )

        # The folder view: the same edge set, both ends design, no re-export
        # *target*. The spec file's and the vendored blob's edges are gone, and
        # so is every edge pointing at a package's __init__ -- the re-export
        # hop is a real importer and no design dependency.
        self.assertEqual(
            sorted(design_edges(files)),
            [
                ("app/__init__.py", "app/api.py"),
                ("app/api.py", "app/util.py"),
                ("app/api.py", "other/shared.py"),
                ("app/util.py", "app/api.py"),
            ],
        )
        # Ca/Ce is that list cut at the district boundary: one file of app/
        # reaches out to other/, and nothing reaches in from outside -- the
        # spec file and the vendored blob point at app/ and contribute no
        # matrix cell at all.
        arch = analysis.architecture
        self.assertEqual(arch.matrix, {("app", "other"): 1})
        self.assertEqual((arch.districts["app"].ca, arch.districts["app"].ce), (0, 1))
        self.assertEqual(arch.districts["app"].instability, 1.0)
        self.assertEqual((arch.districts["other"].ca, arch.districts["other"].ce), (1, 0))
        self.assertEqual(arch.districts["other"].instability, 0.0)
        self.assertEqual((arch.districts["tests"].ca, arch.districts["tests"].ce), (0, 0))
        self.assertEqual((arch.districts["vendor"].ca, arch.districts["vendor"].ce), (0, 0))

        # Hidden coupling: "no import either way" has to mean no import in the
        # one graph, or the same pair is a matrix edge and a hidden dependency.
        # Two design files in two folders that changed together three times and
        # never import each other is exactly that pair, and it is found.
        self.assertEqual(analysis.hidden_couplings, [("alpha/main.py", "other/shared.py", 3)])
        for path_a, path_b, _count in analysis.hidden_couplings:
            self.assertNotIn((path_a, path_b), everything)
            self.assertNotIn((path_b, path_a), everything)
        # ... while the pair that does import each other is not on that list,
        # even though it co-changes in the same commits.
        self.assertNotIn(("app/api.py", "app/util.py"),
                         [(a, b) for a, b, _c in analysis.hidden_couplings])

        # The rule is disclosed, and the four views are named with the predicate
        # each of them applies.
        self.assertIn(IMPORT_GRAPH_NOTE, analysis.flags.notes)
        self.assertEqual(
            sorted(IMPORT_GRAPH_VIEWS),
            ["blast radius", "cycles", "folder Ca/Ce and the matrix", "hidden coupling"],
        )


class OwnershipGiniRepoTests(TempRepoCase):
    """Z-205: the two folder roll-ups reach the district record's own key."""

    def _rollup_repo(self) -> str:
        import support

        repo = self.scratch()
        support.make_repo(repo, commit=False)
        for rel, body in {
            "solo/mod.py": "def solo_one():\n    return 1\n",
            "solo/other.py": "def solo_other():\n    return 1\n",
            "shared/mod.py": "def shared_one():\n    return 1\n",
        }.items():
            path = os.path.join(repo, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(body)
        support.git_commit(repo, "initial", author="Ada Lovelace", email="ada@example.com",
                           date="2024-01-01T10:00:00+00:00")
        with open(os.path.join(repo, "shared", "mod.py"), "a", encoding="utf-8") as fh:
            fh.write("\ndef shared_two():\n    return 2\n")
        support.git_commit(repo, "second author joins", author="Grace Hopper", email="grace@example.com",
                           date="2024-02-01T10:00:00+00:00")
        # Four more commits on the *other* solo file, so the folder's two files
        # have very different commit counts. That is what makes the folder ratio
        # and the average of the per-file ratios different numbers: one heavily
        # reverted file among a busy untouched one is a folder whose work is
        # 1/7 taken back, not a folder where half the files are.
        for n in range(4):
            with open(os.path.join(repo, "solo", "other.py"), "a", encoding="utf-8") as fh:
                fh.write(f"\ndef solo_other_{n}():\n    return {n}\n")
            support.git_commit(repo, f"keep going {n}", author="Ada Lovelace", email="ada@example.com",
                               date=f"2024-02-{n + 2:02d}T10:00:00+00:00")
        # A commit whose subject says the work was taken back, touching only the
        # other solo file: the folder's revert ratio is then a number and not zero.
        with open(os.path.join(repo, "solo", "mod.py"), "a", encoding="utf-8") as fh:
            fh.write("\ndef solo_two():\n    return 2\n")
        support.git_commit(repo, "revert: back out the solo change", author="Ada Lovelace",
                           email="ada@example.com", date="2024-03-01T10:00:00+00:00")
        return repo

    def test_a_folder_gini_reaches_the_district_record(self):
        from analyzer.metrics import FOLDER_ROLLUP_KEYS, district_rollup, folder_rollup

        analysis, layout, _result = self.build_city(self._rollup_repo())
        by_rel = {f.rel: f for f in analysis.files}
        self.assertTrue(analysis.flags.authorship, "two authors, so ownership means something")

        # The number owners.py already computed, one person holding the folder.
        self.assertEqual(analysis.folder_ownership_gini["solo"], 1.0)
        self.assertLess(analysis.folder_ownership_gini["shared"], 1.0)

        # ... and the same number in the roll-up, under the same key the
        # district record is drawn with. This is the half that used to stop one
        # step short: measured on every build, delivered to nothing.
        self.assertEqual(analysis.folder_rollup["solo"], {"revertRatio": 0.1429, "ownershipGini": 1.0})
        self.assertEqual(analysis.folder_ownership_gini["solo"],
                         analysis.folder_rollup["solo"]["ownershipGini"])
        # The repository's own top level is a district too, under "(root)".
        self.assertIn("(root)", analysis.folder_rollup)
        self.assertEqual(sorted(analysis.folder_rollup["shared"]), sorted(FOLDER_ROLLUP_KEYS))

        # The emit-side entry point agrees with the analysis-side one for every
        # district whose key is one of the folder keys -- which is the pairing
        # `emit._district_extras` needs, since it holds the members, not the
        # roll-up.
        for district in layout.districts:
            members = [f for f in analysis.files if f.district == district.key]
            rollup = district_rollup(members)
            self.assertEqual(sorted(rollup), sorted(FOLDER_ROLLUP_KEYS))
            if district.key in analysis.folder_rollup:
                self.assertEqual(rollup, analysis.folder_rollup[district.key],
                                 f"{district.key}: the district roll-up and the folder roll-up disagree")

        # The two numbers are what the per-file record already spells, and the
        # folder ratio is commit-weighted rather than an average of the files':
        # solo/mod.py is the only file with a revert, and the folder's ratio is
        # that one revert over the folder's seven commits -- not "half the
        # files are half-reverted".
        solo = by_rel["solo/mod.py"]
        other = by_rel["solo/other.py"]
        self.assertEqual((solo.commits, solo.revert_commits), (2, 1))
        self.assertEqual((other.commits, other.revert_commits), (5, 0))
        self.assertEqual((solo.revert_ratio, other.revert_ratio), (0.5, 0.0))
        average_of_files = round((solo.revert_ratio + other.revert_ratio) / 2, 4)
        self.assertEqual(average_of_files, 0.25)
        self.assertEqual(analysis.folder_rollup["solo"]["revertRatio"], 0.1429)
        self.assertNotEqual(
            analysis.folder_rollup["solo"]["revertRatio"], average_of_files,
            "an average of the per-file ratios is not the folder's ratio",
        )

        # Recomputing over the same analysis is the same dict: the roll-up is a
        # function of the records, not a scratch pad.
        self.assertEqual(folder_rollup(analysis), analysis.folder_rollup)


if __name__ == "__main__":
    unittest.main()
