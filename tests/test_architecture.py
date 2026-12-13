"""Folder-level architecture: the two coupling populations, the zone ladder,
the twin bar, and "many cooks".

Every fixture here is a real repository with real git history, built the way
`test_third_layer.py` builds its zone fixtures, and every expectation is a
number a reader could check by hand from the files that were written.

The five items under test are Z-228 (a folder whose only neighbours are tests
can be zoned, and a folder nobody can measure says so), Z-229 (a red flag with
nothing beneath it is named), Z-230 (every signal this module produces has a
legend row), Z-222 (the twin bar is the run, not the whole of the smaller
file) and Z-226 ("many cooks" is one definition, measured in recency-weighted
lines over one window).
"""

from __future__ import annotations

import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from support import (
    ROOT,
    TempRepoCase,
    git_commit,
    read_bytes,
    read_json,
    read_string_table,
    read_text,
    resolve,
)

import analyzer.architecture as arch_mod


def _bar(name: str, fallback):
    """A bar this module declares, read through a fallback.

    The fallback keeps this test module loadable against the analyzer as it was
    before the two-population change, so each test below fails on its own
    assertion instead of on the import; `BarDeclarationTests` is what checks
    that the names are the module's own.
    """
    return getattr(arch_mod, name, fallback)


UNPLACED_NO_TYPES = _bar("UNPLACED_NO_TYPES", "no types to abstract")
UNPLACED_FEW_TYPES = _bar("UNPLACED_FEW_TYPES", "too few types to judge abstractness")
UNPLACED_NO_COUPLING = _bar("UNPLACED_NO_COUPLING", "no import in either direction")
UNPLACED_FEW_COUPLED = _bar(
    "UNPLACED_FEW_COUPLED", "far from the sequence, too little coupled to call it a zone"
)
UNPLACED_ON_SEQUENCE = _bar("UNPLACED_ON_SEQUENCE", "near the main sequence")
CLONE_MIN_RUN_LINES = _bar("CLONE_MIN_RUN_LINES", 12)
CLONE_RUN_FINGERPRINTS = _bar("CLONE_RUN_FINGERPRINTS", 3)
MANY_COOKS_AUTHORS = _bar("MANY_COOKS_AUTHORS", 5)


def clone_twin(shared: int, smaller: int):
    """The twin rule, which has to have an owner somewhere in the analyzer."""
    if not hasattr(arch_mod, "clone_twin"):
        raise AssertionError("architecture.clone_twin is missing: the twin bar has no owner")
    return arch_mod.clone_twin(shared, smaller)


class BarDeclarationTests(unittest.TestCase):
    """The bars this test module reads are the analyzer's own, not literals."""

    def test_every_bar_this_module_declares_is_its_own(self):
        for name in ("UNPLACED_NO_TYPES", "UNPLACED_FEW_TYPES", "UNPLACED_NO_COUPLING",
                     "UNPLACED_FEW_COUPLED", "UNPLACED_ON_SEQUENCE", "CLONE_MIN_RUN_LINES",
                     "CLONE_RUN_FINGERPRINTS", "MANY_COOKS_AUTHORS", "CLONE_SHARE_RATIO",
                     "ZONE_DISTANCE", "ZONE_MIN_CLASSES", "ZONE_MIN_COUPLING", "RECENT_MONTHS"):
            self.assertTrue(hasattr(arch_mod, name), name)
        # And every overridable bar is declared in the one table a rules file
        # can name, so there is no second list to forget to document.
        for key in ("zone.min_distance", "zone.min_classes", "zone.min_coupling",
                    "teams.recent_months", "teams.many_cooks_authors",
                    "teams.many_cooks_top_share", "clones.min_run_lines", "clones.share_ratio"):
            self.assertIn(key, arch_mod.THRESHOLD_DEFAULTS, key)


def _write(repo: str, rel: str, body: str) -> None:
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path) or repo, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)


def _init(repo: str) -> None:
    os.makedirs(repo)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)


def _unit(rel: str, name: str) -> str:
    """A file with enough real code to be fingerprinted and not read as blank.

    `clones.fingerprint` drops normalised lines under six characters and files
    with fewer than six such lines, so a two-line stub would be eligible for
    nothing and would make every hidden-coupling count here vacuous.
    """
    body = [f"# {rel} -- a unit of work with enough lines to be measured.", ""]
    for index in range(8):
        body.append(f"def {name}_{index}(value):")
        body.append(f"    total = value + {index}")
        body.append("    return total * 2 - 1")
        body.append("")
    return "\n".join(body) + "\n"


def _coupled_folders(repo: str, folders: int = 6) -> str:
    """`folders` sibling folders, every two of them changing together once.

    Six folders give C(6,2) = 15 qualifying folder pairs, which is more than
    `MAX_DISTRICT_COUPLING` (12) -- so this fixture bites the district cap at
    its shipped value, with no constant lowered and nothing mocked. One commit
    per folder pair is enough: the district cap has no minimum shared-commit
    bar (`HIDDEN_MIN_COMMITS` is the hidden-coupling pass's, and this fixture
    deliberately produces no hidden coupling at all -- each pair shares one
    commit, so nothing reaches three).
    """
    _init(repo)
    for index in range(folders):
        _write(repo, f"f{index}/__init__.py", "")
        # `mod.py` imports its own folder's `base.py`: `finalize_architecture`
        # returns before the co-change block when no import resolved at all, so
        # a fixture with no imports would exercise nothing below this line.
        _write(repo, f"f{index}/mod.py",
               f"from f{index} import base\n\n\n" + _unit(f"f{index}/mod.py", f"unit{index}"))
        _write(repo, f"f{index}/base.py", _unit(f"f{index}/base.py", f"base{index}"))
    # The initial commit touches 3 * folders files and is therefore bulk: it
    # contributes no coupling at all, which is the point of the bulk rule and
    # is asserted below rather than assumed.
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")

    day = 2
    for left in range(folders):
        for right in range(left + 1, folders):
            for index in (left, right):
                path = os.path.join(repo, f"f{index}/mod.py")
                with open(path, "a", encoding="utf-8") as fh:
                    fh.write(f"\n# revision with f{1 - index}\n")
            git_commit(repo, f"f{left} and f{right} move together",
                       date=f"2024-01-{day:02d}T10:00:00+00:00")
            day += 1
    return repo


def _hidden_coupling_repo(repo: str, partners: int = 10, filler: int = 45) -> str:
    """One hub and `partners` files that keep changing together without imports.

    Three commits each touch the hub and every partner, so every pair shares
    three commits and each partner is in all three of the hub's commits: the
    share gate (`HIDDEN_MIN_SHARE`) is 1.0 for all of them. `hub/hub.py` and
    `far/p*.py` never import each other -- `far/p*.py` imports `far/base.py`,
    a sibling of its own -- and `far/base.py` is imported, which is what puts
    "python" in the set of languages whose imports resolved at all.

    `partners` is 10 rather than 9 so the hub's ten partners exceed
    `MAX_HIDDEN_PER_FILE` (8) at the shipped value: this fixture bites that cap
    with nothing lowered. `filler` is what makes the same three commits
    coupling-*eligible*: a commit touching more than
    `max(8, tracked * 0.2)` files is bulk and contributes no pairs at all, so
    eleven files per commit needs 55 tracked files, and 45 of them are filler.
    """
    _init(repo)
    for index in range(filler):
        _write(repo, f"fill/n{index:02d}.py", _unit(f"fill/n{index:02d}.py", f"fill{index}"))
    _write(repo, "hub/__init__.py", "")
    _write(repo, "hub/base.py", _unit("hub/base.py", "hubbase"))
    _write(repo, "hub/hub.py", "from hub import base\n\n\n" + _unit("hub/hub.py", "hubunit"))
    _write(repo, "far/__init__.py", "")
    _write(repo, "far/base.py", _unit("far/base.py", "farbase"))
    for index in range(partners):
        _write(repo, f"far/p{index}.py", "from far import base\n\n\n" + _unit(f"far/p{index}.py", f"far{index}"))
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
    for revision in range(3):
        for rel in ["hub/hub.py"] + [f"far/p{index}.py" for index in range(partners)]:
            with open(os.path.join(repo, rel), "a", encoding="utf-8") as fh:
                fh.write(f"\n# revision {revision}\n")
        git_commit(repo, f"revision {revision}", date=f"2024-01-{revision + 2:02d}T10:00:00+00:00")
    return repo


def _test_only_repo(repo: str) -> str:
    """One folder per rung of the zone ladder, so every branch is reachable.

    `core` is concrete and only its own tests import it -- the folder the zone
    rule used to be unable to reach. `api` is abstract and off the sequence but
    too thinly coupled to call a zone. `mix` sits on the sequence. `lib` has
    types and no import in either direction, so nothing could measure it.
    `docs` and `tests` have no types to abstract.
    """
    _init(repo)
    _write(repo, "core/__init__.py", "")
    _write(repo, "core/model.py", "class Order:\n    pass\n\n\nclass Line:\n    pass\n")
    for name in ("orders", "refunds", "shipping"):
        _write(
            repo,
            f"tests/test_{name}.py",
            "from core import model\n\n\ndef test_it():\n    assert model.Order()\n",
        )
    _write(repo, "api/__init__.py", "")
    _write(
        repo,
        "api/ports.py",
        "from typing import Protocol\nfrom std import base\n\n\nclass Repo(Protocol):\n    pass\n\n\n"
        "class Bus(Protocol):\n    pass\n",
    )
    _write(repo, "std/__init__.py", "")
    _write(repo, "std/base.py", "class Base:\n    pass\n")
    _write(repo, "mix/__init__.py", "")
    _write(
        repo,
        "mix/thing.py",
        "from typing import Protocol\nfrom std import base\n\n\nclass Store(Protocol):\n    pass\n\n\n"
        "class Cache:\n    pass\n",
    )
    _write(repo, "web/__init__.py", "")
    _write(
        repo,
        "web/main.py",
        "from api import ports\nfrom mix import thing\n\n\ndef run():\n    return thing.Cache()\n",
    )
    _write(repo, "lib/orphan.py", "class Alpha:\n    pass\n\n\nclass Beta:\n    pass\n")
    _write(repo, "docs/notes.md", "# Notes\n\nNothing here imports anything.\n")
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
    return repo


class CapDisclosureTests(TempRepoCase):
    """What each cap in this module cost, recorded by the module that cut it.

    `finalize_architecture` slices two ranked lists and used to record nothing,
    so a reader of `arch.coupling` or `record.hidden_coupling` had no way to
    know a list had been cut -- and a cut list reads exactly like a whole one.
    Three fields per cap: the size of the population it was cut from, the size
    of the tail, and the per-file map. All three are `int`, because all three
    populations are materialised in full before the slice: a prefix of a list
    that was built is a list whose length is known, and its length costs
    nothing, so there is no reason to report `None` where the answer is free.

    The fixtures bite at the SHIPPED constants -- `_coupled_folders` has 15
    qualifying folder pairs against `MAX_DISTRICT_COUPLING` = 12, and
    `_hidden_coupling_repo` gives one file ten partners against
    `MAX_HIDDEN_PER_FILE` = 8. Only `MAX_HIDDEN_PAIRS` (200) is lowered, in the
    one test that needs it: 201 qualifying hidden pairs is a fixture of
    hundreds of files and commits, and what is under test is arithmetic on a
    length, not the threshold's value.
    """

    def test_the_district_cap_says_how_many_folder_pairs_it_dropped(self):
        """`MAX_DISTRICT_COUPLING` is the one cap that bites on a small fixture.

        Six folders give 15 qualifying pairs and the list keeps 12, so this is
        measured rather than provoked: 3 of 15 measured folder pairs were
        dropped, and the three that were are the weakest, because the cut is
        applied after the ranking. `district_coupling_qualifying` is the whole
        population and `district_coupling_dropped` is what it cost -- and
        `kept + dropped == qualifying`, which is the arithmetic a consumer needs
        and could not do before.
        """
        repo = _coupled_folders(self.scratch())
        analysis, _layout, _result = self.build_city(repo)

        arch = analysis.architecture
        self.assertEqual(analysis.district_coupling_qualifying, 15)
        self.assertEqual(analysis.district_coupling_dropped, 3)
        self.assertEqual(len(arch.coupling), arch_mod.MAX_DISTRICT_COUPLING)
        self.assertEqual(
            len(arch.coupling) + analysis.district_coupling_dropped,
            analysis.district_coupling_qualifying,
            "kept + dropped must be the population, or the row is a fraction of nothing",
        )
        # The cut follows the ranking, so the kept list is a ranking's head and
        # not an arbitrary window.
        self.assertEqual(arch.coupling, sorted(arch.coupling, key=lambda p: -p[3]))

    def test_a_repository_under_the_district_cap_records_zero_not_nothing(self):
        """The un-truncated path is the one that has to be pinned too: an absent
        cap is `dropped: 0`, the positive statement that the list is whole --
        not `None`, which would mean the size is unknown, and not a missing
        attribute, which would raise inside `_required`.
        """
        repo = _test_only_repo(self.scratch())
        analysis, _layout, _result = self.build_city(repo)

        for name, expected in (
            ("district_coupling_qualifying", len(analysis.architecture.coupling)),
            ("district_coupling_dropped", 0),
            ("hidden_pairs_qualifying", 0),
            ("hidden_pairs_dropped", 0),
        ):
            self.assertEqual(getattr(analysis, name), expected, name)
        self.assertFalse(analysis.hidden_pairs_capped)
        self.assertEqual(analysis.hidden_per_file, {}, "a file with nothing dropped is not a row")

    def test_the_hidden_pair_cap_says_how_many_pairs_it_dropped(self):
        """`MAX_HIDDEN_PAIRS` is lowered here; everything else is measured.

        The fixture produces ten qualifying hidden pairs. At the shipped value
        of 200 that is a complete list and nothing is dropped. At 4 the tail is
        exactly 6, and it is 6 because `found` is sorted in full before the
        slice -- the count is `len(found)`, not an estimate of it.

        This is the cap the brief called unmeasurable. It is not: the list is
        materialised and then sliced, so the population length is on hand for
        free. What IS unknowable here is one level down -- `found` is drawn from
        `git.coupling`, so if `gitmeta.coupling_capped` is set the population
        was already short of pairs and this count is the tail of a tail. That
        is the honest caveat, and it is a declared boolean on the git index
        rather than something this module reconstructs for itself.
        """
        repo = _hidden_coupling_repo(self.scratch())
        whole, _layout, _result = self.build_city(repo)
        self.assertEqual(whole.hidden_pairs_qualifying, 10)
        self.assertEqual(whole.hidden_pairs_dropped, 0)
        self.assertFalse(whole.hidden_pairs_capped)

        with mock.patch.object(arch_mod, "MAX_HIDDEN_PAIRS", 4):
            cut, _layout, _result = self.build_city(repo, out_dir=self.scratch("city-cut"))
        self.assertEqual(cut.hidden_pairs_qualifying, 10, "the population is not the cut")
        self.assertEqual(cut.hidden_pairs_dropped, 6)
        self.assertTrue(cut.hidden_pairs_capped)
        self.assertEqual(len(cut.hidden_couplings), 4)
        self.assertEqual(
            cut.hidden_pairs_qualifying - cut.hidden_pairs_dropped,
            len(cut.hidden_couplings),
        )
        self.assertFalse(whole.git.coupling_capped, "a repo under the pair cap is not capped")

    def test_the_per_file_hidden_cap_says_how_many_partners_it_dropped(self):
        """`MAX_HIDDEN_PER_FILE` is the cap that decides which arcs a building
        draws, and it bit on the fixture at its shipped value of 8: the hub has
        ten partners, keeps eight, and loses two.

        The map holds only the files that lost something, so `sum(dropped)` over
        it is the whole cost and an absent file is the statement that its list
        is complete. `sum(kept)` is the links drawn. Both are the same shape as
        a `manifest.caps` row so the emitter adds them up without a pass.
        """
        analysis, _layout, _result = self.build_city(_hidden_coupling_repo(self.scratch()))
        hub = next(f for f in analysis.files if f.rel == "hub/hub.py")

        self.assertEqual(analysis.hidden_per_file, {"hub/hub.py": {"kept": 8, "dropped": 2}})
        self.assertEqual(len(hub.hidden_coupling), arch_mod.MAX_HIDDEN_PER_FILE)
        self.assertTrue(hub.is_hidden_coupling, "a file at the bar is still a hidden-coupling file")
        # A leaf partner is under the bar and is not a row: `kept + dropped`
        # over the map is the hub's ten partners, which is every qualifying
        # pair in this fixture.
        leaf = next(f for f in analysis.files if f.rel == "far/p0.py")
        self.assertEqual(len(leaf.hidden_coupling), 1)
        self.assertNotIn("far/p0.py", analysis.hidden_per_file)
        row = analysis.hidden_per_file["hub/hub.py"]
        self.assertEqual(row["kept"] + row["dropped"], analysis.hidden_pairs_qualifying)


class ZoneReachTests(TempRepoCase):
    """Z-228: the zone gate used to be unreachable for a folder whose only
    dependants are tests, and an unreachable gate is a silent one."""

    def test_reach_counts_every_importer_the_design_gate_drops(self):
        analysis, _layout, _result = self.build_city(_test_only_repo(self.scratch()), district_depth=1)
        districts = analysis.architecture.districts
        core = districts["core"]
        # The design population: three test files are not design dependencies,
        # so this is the number the layering rules and the folder table read.
        self.assertEqual((core.ca, core.ce), (0, 0))
        # The reach population: three files really do depend on this folder.
        self.assertEqual((core.reach_in, core.reach_out), (3, 0))
        self.assertEqual(core.instability_population, "reach")
        # The district key of both ends of the edge, so a typo in the field name
        # that carries them fails here rather than in somebody else's build.
        for record in analysis.files:
            self.assertIsInstance(record.district, str)
            self.assertIn(record.district, districts)

    def test_a_folder_only_its_tests_import_is_still_zoned(self):
        analysis, _layout, result = self.build_city(_test_only_repo(self.scratch()), district_depth=1)
        core = analysis.architecture.districts["core"]
        self.assertEqual(core.instability, 0.0)
        self.assertEqual(core.abstractness, 0.0)
        self.assertEqual(core.distance, 1.0)
        self.assertEqual(core.zone, "pain")
        # It reaches the diagram, not just the analysis object: the main
        # sequence carries a row per placed folder, keyed by district id.
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        keys = [resolve(strings, d["key"]) for d in manifest["districts"]]
        rows = {keys[row[0]]: row for row in manifest["mainSequence"]}
        self.assertIn("core", rows)
        self.assertEqual(rows["core"][2:], [0.0, 1.0, "pain"])

    def test_a_folder_nobody_can_measure_is_named_not_assumed_healthy(self):
        analysis, _layout, _result = self.build_city(_test_only_repo(self.scratch()), district_depth=1)
        lib = analysis.architecture.districts["lib"]
        # Two types and not one import in either population: there is no
        # instability to place, so this is a measurement the city cannot make,
        # not a folder that was measured and found fine.
        self.assertEqual((lib.reach_in, lib.reach_out, lib.ca, lib.ce), (0, 0, 0, 0))
        self.assertEqual(lib.classes, 2)
        self.assertIsNone(lib.instability)
        self.assertIsNone(lib.distance)
        self.assertEqual(lib.zone, "")
        self.assertEqual(lib.unplaced, UNPLACED_NO_COUPLING)
        self.assertEqual(analysis.architecture.unmeasured, ["docs", "lib"])
        notes = " ".join(analysis.flags.notes)
        self.assertIn("2 folder(s) have no import in either direction", notes)
        # And the folders that had to be placed over the wider population are
        # listed, because their I is not a statement about the design.
        self.assertEqual(analysis.architecture.widened, ["core", "tests"])
        self.assertIn("2 folder(s) are placed on the main sequence over every importer", notes)

    def test_the_design_population_is_unchanged_by_the_reach_pass(self):
        analysis, _layout, _result = self.build_city(_test_only_repo(self.scratch()), district_depth=1)
        arch = analysis.architecture
        # The matrix is still the design's: no test edge, in either direction,
        # and the design edges that do exist are the ones a folder imports.
        self.assertNotIn(("tests", "core"), arch.matrix)
        self.assertNotIn(("core", "tests"), arch.matrix)
        self.assertEqual(arch.matrix[("web", "api")], 1)
        self.assertEqual(arch.matrix[("web", "mix")], 1)
        self.assertEqual(arch.matrix[("api", "std")], 1)
        self.assertEqual(arch.matrix[("mix", "std")], 1)
        api = arch.districts["api"]
        self.assertEqual((api.ca, api.ce, api.instability_population), (1, 1, "design"))
        self.assertEqual(api.instability, 0.5)
        # `tests` is every file the design gate drops, so it is invisible there
        # and a leaf over the wider population: three dependants inward.
        tests = arch.districts["tests"]
        self.assertEqual((tests.ca, tests.ce), (0, 0))
        self.assertEqual((tests.reach_in, tests.reach_out), (0, 3))
        self.assertEqual(tests.instability, 1.0)
        self.assertEqual(tests.instability_population, "reach")

    def test_the_coupling_floor_counts_the_dependants_the_design_gate_drops(self):
        """`analyzer` in this repository: the design counts 2 dependants and the
        repository counts 19, and 17 of them are its own tests. A floor set
        over the design's 2 puts the most-depended-on folder in the tree outside
        the rule that exists to name it."""
        _init(repo := self.scratch())
        _write(repo, "lib/model.py", "class Order:\n    pass\n\n\nclass Line:\n    pass\n")
        _write(repo, "app/main.py", "from lib import model\n\n\ndef main():\n    return model.Order()\n")
        for name in ("one", "two", "three"):
            _write(repo, f"tests/test_{name}.py", "from lib import model\n\n\ndef test_it():\n    pass\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo, district_depth=1)
        lib = analysis.architecture.districts["lib"]
        self.assertEqual((lib.ca, lib.ce), (1, 0))
        self.assertEqual((lib.reach_in, lib.reach_out), (4, 0))
        # Design instability 0.0, and the floor over the design's 1 would leave
        # the folder unzoned: A + I = 0, D = 1.0, the furthest from the
        # sequence there is, with three files leaning on it.
        self.assertEqual(lib.distance, 1.0)
        self.assertEqual(lib.zone, "pain")
        self.assertEqual(lib.unplaced, "")

    def test_the_zone_ladder_is_ordered(self):
        """A district in a zone has been through every rung; one that is not
        says which rung it stopped at, and all four rungs are reachable."""
        analysis, _layout, _result = self.build_city(_test_only_repo(self.scratch()), district_depth=1)
        limits = analysis.architecture.thresholds
        for key, deps in analysis.architecture.districts.items():
            if not deps.zone:
                self.assertTrue(deps.unplaced, f"{key} is unzoned with no stated reason")
                continue
            self.assertIsNotNone(deps.distance, key)
            self.assertEqual(deps.unplaced, "", key)
            self.assertGreaterEqual(deps.classes, limits["zone.min_classes"], key)
            self.assertGreaterEqual(deps.distance, limits["zone.min_distance"], key)
            self.assertGreaterEqual(
                deps.reach_in + deps.reach_out, limits["zone.min_coupling"], key
            )
        districts = analysis.architecture.districts
        self.assertEqual(districts["core"].zone, "pain")
        self.assertEqual(districts["api"].abstractness, 1.0)
        self.assertEqual(districts["api"].distance, 0.5)
        self.assertEqual(districts["api"].unplaced, UNPLACED_FEW_COUPLED)
        self.assertEqual(districts["mix"].abstractness, 0.5)
        self.assertEqual(districts["mix"].distance, 0.0)
        self.assertEqual(districts["mix"].unplaced, UNPLACED_ON_SEQUENCE)
        # "Not in a zone" is five different answers in one small repository.
        self.assertEqual(
            {d.unplaced for d in districts.values() if d.unplaced},
            {
                UNPLACED_NO_TYPES,
                UNPLACED_FEW_TYPES,
                UNPLACED_NO_COUPLING,
                UNPLACED_ON_SEQUENCE,
                UNPLACED_FEW_COUPLED,
            },
        )


class FlagLadderTests(TempRepoCase):
    """Z-229: a red flag a reader cannot act on progressively is named."""

    def _inactive_owner_repo(self, repo: str, revisions: int) -> str:
        """One file, one author, `revisions` commits, and a head commit by
        somebody else long enough later that the owner is gone."""
        _init(repo)
        for index in range(revisions):
            _write(repo, "src/lonely.py", "def work(step=%d):\n    return step + %d\n" % (index, index))
            git_commit(
                repo,
                f"work {index}",
                author="Ada Lovelace",
                email="ada@example.com",
                date="2020-01-%02dT10:00:00+00:00" % (index + 1),
            )
        _write(repo, "src/other.py", "def other():\n    return 2\n")
        git_commit(
            repo,
            "someone else moves the head",
            author="Grace Hopper",
            email="grace@example.com",
            date="2024-06-01T10:00:00+00:00",
        )
        return repo

    def test_a_red_owner_gone_flag_names_the_files_with_nothing_beneath_it(self):
        analysis, _layout, _result = self.build_city(self._inactive_owner_repo(self.scratch(), 2))
        by_rel = {f.rel: f for f in analysis.files}
        lonely = by_rel["src/lonely.py"]
        # The premise, measured: the red's gate is the weaker one, so this file
        # is red with no corner flag under it.
        self.assertTrue(lonely.knowledge_risk)
        self.assertFalse(lonely.sole_tenant)
        self.assertEqual(lonely.commits, 2)
        self.assertGreaterEqual(lonely.ownership_share, 0.9)
        note = next(n for n in analysis.flags.notes if "no corner flag under it" in n)
        self.assertIn("1 file(s) show the owner-gone red flag", note)
        self.assertIn("50% of the lines over one commit", note)
        self.assertIn("90% over three", note)
        # The file is listed beside the note, not inside it: a note is
        # plaintext in city.json and a locked city withholds names.
        self.assertEqual(analysis.architecture.flag_gaps, ["src/lonely.py"])

    def test_a_corner_flag_with_an_owner_under_it_is_not_named(self):
        analysis, _layout, _result = self.build_city(self._inactive_owner_repo(self.scratch(), 3))
        by_rel = {f.rel: f for f in analysis.files}
        lonely = by_rel["src/lonely.py"]
        self.assertTrue(lonely.knowledge_risk)
        self.assertTrue(lonely.sole_tenant, "three commits by one author is bus factor 1")
        self.assertFalse([n for n in analysis.flags.notes if "no corner flag under it" in n])

    def test_a_repository_whose_owners_are_all_present_is_silent_about_the_ladder(self):
        _init(self.scratch())
        _write(repo := self.scratch(), "src/quiet.py", "def quiet():\n    return 1\n")
        for index, author in enumerate(("Ada Lovelace", "Grace Hopper", "Alan Turing")):
            _write(repo, "src/quiet.py", "def quiet():\n    return %d\n" % (index + 2))
            git_commit(repo, "work", author=author, email=f"{index}@example.com",
                       date=f"2024-05-0{index + 1}T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        self.assertFalse(any(f.knowledge_risk for f in analysis.files))
        self.assertFalse([n for n in analysis.flags.notes if "no corner flag under it" in n])


class CloneRuleTests(TempRepoCase):
    """Z-222: the twin bar is a run of identical lines, and the note says which
    run the pass actually reached."""

    def test_the_twin_bar_is_the_run_not_the_whole_of_the_smaller_file(self):
        # The pair measured on this repository: 4 shared fingerprints of 96.
        # Under a whole-file denominator that is 0.042 and the 0.5 bar is out
        # of reach, which is why a real run of four blocks counted for nothing.
        is_twin, ratio = clone_twin(4, 96)
        self.assertTrue(is_twin)
        self.assertEqual(ratio, 0.0417)
        # One fingerprint is an accident of a common idiom, not a twin.
        self.assertEqual(clone_twin(1, 96), (False, 0.0104))
        self.assertEqual(clone_twin(2, 96), (False, 0.0208))
        # Half the smaller file is a copy whoever made it, and stays a twin.
        self.assertTrue(clone_twin(48, 96)[0])
        # And the run bar is in lines, so it says what it needs in the units a
        # reader counts.
        self.assertEqual(CLONE_RUN_FINGERPRINTS, 3)
        self.assertEqual(CLONE_MIN_RUN_LINES, 12)

    def test_a_twin_pair_is_announced_with_the_run_it_reached(self):
        repo = self.scratch()
        _init(repo)
        block = _shared_block()
        for name in ("alpha", "beta"):
            _write(repo, f"app/{name}.py", f'"""{name} helpers."""\n{block}\n\ndef only_{name}():\n    return 1\n')
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        self.assertTrue(analysis.clones, "the fixture must contain a real twin pair")
        path_a, path_b, ratio, count = analysis.clones[0]
        self.assertEqual({path_a, path_b}, {"app/alpha.py", "app/beta.py"})
        note = next(n for n in analysis.flags.notes if "Best twin pair" in n)
        # The rule is stated in the note and the two paths are not: the note is
        # plaintext in city.json and a locked city withholds names.
        self.assertIn(f"{count} shared fingerprint", note)
        self.assertIn(f"{ratio:.1%} of the smaller file", note)
        self.assertNotIn("app/", note)
        # The bar is quoted in the same note, in both of the units it has.
        self.assertIn(f"shared run of {CLONE_MIN_RUN_LINES} identical lines", note)
        self.assertIn("of the smaller file", note)

    def test_no_twins_says_so_apart_from_nothing_coming_near(self):
        _init(repo := self.scratch())
        _write(repo, "app/one.py", "def one():\n    return 1\n")
        _write(repo, "app/two.py", "def two():\n    return 2\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        self.assertEqual(analysis.clones, [])
        note = next(n for n in analysis.flags.notes if "No twin pairs" in n)
        self.assertIn("does not record the pairs it rejected", note)
        self.assertIn("cannot be said", note)


class ManyCooksTests(TempRepoCase):
    """Z-226: one definition, in recency-weighted lines, over one window."""

    def _cook_repo(self, repo: str, cooks: int) -> str:
        """A folder whose owner wrote most of it and then left, then `cooks`
        people work on it this quarter."""
        _init(repo)
        _write(repo, "lib/core.py", "".join(f"VALUE_{i} = {i}\n" for i in range(200)))
        git_commit(repo, "the original owner", author="Ada Lovelace",
                   email="ada@example.com", date="2023-01-01T10:00:00+00:00")
        for index in range(cooks):
            _write(repo, "lib/core.py", "".join(f"VALUE_{i} = {i}\n" for i in range(200))
                   + f"TOUCHED_{index} = {index}\n")
            git_commit(repo, f"cook {index}", author=f"Cook {index}",
                       email=f"cook{index}@example.com", date="2024-06-01T10:00:00+00:00")
        return repo

    def test_the_crowd_and_the_leader_are_measured_over_one_window(self):
        analysis, _layout, _result = self.build_city(self._cook_repo(self.scratch(), 6))
        core = analysis.architecture.districts["lib"]
        self.assertEqual(core.recent_authors, 6)
        # The owner left in 2023 and still holds a third of the decayed mass,
        # which is how a folder with six people on it this quarter reads as
        # somebody else's.
        self.assertGreaterEqual(core.top_share, 0.4)
        self.assertEqual(core.recent_top_share, 0.1667)
        self.assertTrue(core.many_cooks)

    def test_five_recent_authors_is_a_roster_not_a_crowd(self):
        analysis, _layout, _result = self.build_city(self._cook_repo(self.scratch(), 5))
        core = analysis.architecture.districts["lib"]
        self.assertEqual(core.recent_authors, MANY_COOKS_AUTHORS)
        self.assertEqual(core.recent_top_share, 0.2)
        self.assertFalse(core.many_cooks, "the rule is strictly more than five")
        self.assertLess(core.recent_top_share, 0.4)


class ThresholdOverrideTests(TempRepoCase):
    """A bar this module invented is a default the repository may replace."""

    def test_a_rules_file_moves_the_folder_bars_and_says_so(self):
        repo = _test_only_repo(self.scratch())
        _write(repo, ".zion/rules.json", '{"architecture": {"zone.min_coupling": 20, '
                                         '"teams.many_cooks_authors": 1}}')
        git_commit(repo, "rules", date="2024-01-02T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo, district_depth=1)
        arch = analysis.architecture
        self.assertEqual(arch.thresholds["zone.min_coupling"], 20)
        self.assertEqual(arch.thresholds["teams.many_cooks_authors"], 1)
        # The same three dependants, and now the folder is not a zone: the
        # repository said the bar was wrong.
        self.assertEqual(arch.districts["core"].reach_in, 3)
        self.assertEqual(arch.districts["core"].zone, "")
        self.assertEqual(arch.districts["core"].unplaced, UNPLACED_FEW_COUPLED)
        note = next(n for n in analysis.flags.notes if "Folder rules from" in n)
        self.assertIn("zone.min_coupling = 20", note)
        self.assertIn("teams.many_cooks_authors = 1", note)

    def test_a_nonsense_override_is_ignored_rather_than_half_applied(self):
        repo = _test_only_repo(self.scratch())
        _write(repo, ".zion/rules.json", '{"architecture": {"zone.min_coupling": "wide", '
                                         '"nonsense": 4, "teams.recent_months": true}}')
        git_commit(repo, "rules", date="2024-01-02T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo, district_depth=1)
        self.assertEqual(analysis.architecture.thresholds["zone.min_coupling"],
                         arch_mod.THRESHOLD_DEFAULTS["zone.min_coupling"])
        self.assertNotIn("nonsense", analysis.architecture.thresholds)
        self.assertFalse([n for n in analysis.flags.notes if "Folder rules from" in n])


class LegendRowTests(unittest.TestCase):
    """Z-230: a signal a reader can filter by must be findable in the legend."""

    def test_every_flag_this_module_sets_has_a_legend_row(self):
        from analyzer import emit

        rows = {entry[0] for entry in emit.LEGEND_SPEC}
        # Every RepoFlags field this module assigns, and nothing else: a flag
        # with no row is a finding the reader cannot look up in the guide.
        for flag in ("codes", "teams", "layering", "abstractness", "hidden_coupling"):
            mapped = emit.ENABLE_MAP_FLAGS.get(flag, ())
            self.assertTrue(mapped, f"{flag} sets no legend row")
            for entry_id in mapped:
                self.assertIn(entry_id, rows, entry_id)

    def test_every_signal_this_module_produces_is_named_in_its_row(self):
        from analyzer import emit

        rows = {entry[0]: entry[4].lower() for entry in emit.LEGEND_SPEC}
        # signal -> (the legend row that has to carry it, the words it must use).
        expected = {
            "folder Ca / Ce": ("instability", "ca / ce"),
            "zone of pain": ("main_sequence", "zone of pain"),
            "zone of uselessness": ("main_sequence", "zone of uselessness"),
            "abstractness": ("abstractness", "abc"),
            "layering violation": ("violations", "no-entry sign"),
            "co-change between folders": ("district_coupling", "shared commits"),
            # The row exists, but its text never says the words "hidden
            # coupling" -- a reader who turns the row on has to work out which
            # finding the row is for. Routed to the emit contract owner, and
            # the word asserted here is the one the row does use.
            "co-change with no import": ("hidden_coupling", "change in the same commits"),
            "building codes": ("codes", "declared under"),
            "many cooks": ("teams", "many cooks"),
            "clone twins": ("clones", "near-identical"),
        }
        for signal, (row_id, words) in expected.items():
            self.assertIn(row_id, rows, f"{signal} has no row")
            self.assertIn(words, rows[row_id], f"{signal} is not described in {row_id}")
        # `reach_in` / `reach_out`, `instability_population` and `unplaced` are
        # deliberately absent: they are new with the two-population change and
        # the `main_sequence` and `abstractness` row text still names only the
        # design population. That gap is a routed contract change, not a test to
        # green-wash -- see the Z-228 report.

    def test_import_depth_has_a_lens_a_column_and_a_row(self):
        """The gap this item was about, closed: `import_depth` now has a row.

        It used to have a lens, a query word and an index column and NO legend
        row, so a reader could filter by it and never find it. This test pinned
        the gap and said in its own docstring that it "passes when the row is
        added" — so when the row landed, this flipped from pinning the absence
        to pinning the presence. A gap-pin that is never revisited is a test
        that outlives its own reason to exist.
        """
        from analyzer import emit

        facets = open(os.path.join(ROOT, "viewer", "js", "facets.js"), encoding="utf-8").read()
        selector = open(os.path.join(ROOT, "viewer", "index.html"), encoding="utf-8").read()
        self.assertIn("deep:", facets, "the query word exists")
        self.assertIn('value="depth"', selector, "the lens exists")
        self.assertIn("depth", emit.INDEX_COLUMNS, "the column exists")

        row = next((entry for entry in emit.LEGEND_SPEC if entry[0] == "import_depth"), None)
        self.assertIsNotNone(row, "the legend row is still missing")
        _id, _label, unit, group, description = row
        # The unit is what the lens counts in and the group is where the row is
        # filed; both are read back by the viewer, so a wrong one is a row that
        # renders in the wrong place claiming the wrong thing.
        self.assertEqual(unit, "hops", "depth is counted in hops")
        self.assertEqual(group, "Structure", "the row is filed with the other structure rows")
        # And the row must state the population its number is taken over, which
        # is the whole reason it was worth adding: a depth of 0 in a repository
        # that resolves no imports is not the same fact as a leaf module.
        self.assertIn("resolved graph", description, "the row must name the population")


class LockedNoteTests(TempRepoCase):
    """Every note this module writes is a plaintext list in `city.json`, and
    CLAUDE.md's invariant is that nothing about the repository reaches the
    manifest in plaintext under `--encrypt`. A note that named a file would
    leak it out of a locked city, and the string table exists so names can be
    withheld. This builds an encrypted city and reads every file in it."""

    def test_no_note_this_module_writes_names_a_path(self):
        _init(repo := self.scratch())
        _write(repo, "src/one.py", "def one():\n    return 1\n")
        _write(repo, "src/two.py", "def two():\n    return 2\n")
        _write(repo, "assets/huge.bin", "")
        with open(os.path.join(repo, "assets", "huge.bin"), "wb") as fh:
            fh.write(bytes(40_000))
        _write(repo, "README.md", "# Secret project\n\nThe table lists `assets/data/secret.json`.\n")
        _write(repo, ".zion/rules.json", '{"architecture": {"zone.min_coupling": 9}}')
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, result = self.build_city(
            repo, encrypt=True, passphrase="correct horse battery staple"
        )
        # The findings are real, and they are in the data.
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        self.assertEqual(analysis.architecture.doc_drift, [("README.md", "assets/data/secret.json")])
        self.assertEqual(analysis.architecture.thresholds["zone.min_coupling"], 9.0)
        self.assertTrue(analysis.flags.notes)
        probes = (b"assets/data/secret.json", b"assets/huge.bin", b"huge.bin", b"src/one.py",
                  b"README.md", b"assets", b"one.py")
        for base, _dirs, names in os.walk(result.out_dir):
            for name in names:
                if not name.endswith((".json", ".bin", ".src")):
                    continue
                blob = read_bytes(os.path.join(base, name))
                for probe in probes:
                    self.assertNotIn(probe, blob, f"{probe!r} leaked into {name}")
        self.assertEqual(manifest["stats"]["totalBytes"], 40_000 + len(b"def one():\n    return 1\n")
                         + len(b"def two():\n    return 2\n") + len("# Secret project\n\nThe table lists `assets/data/secret.json`.\n")
                         + len('{"architecture": {"zone.min_coupling": 9}}'))


class DocDriftTests(TempRepoCase):
    """Z-237: a README that names a path which is not there has drifted."""

    def test_a_readme_path_that_does_not_exist_is_found_and_the_others_are_not(self):
        _init(repo := self.scratch())
        _write(repo, "src/one.py", "def one():\n    return 1\n")
        _write(repo, "viewer/js/city.js", "export const city = 1;\n")
        _write(repo, "assets/keep.txt", "kept\n")
        _write(repo, "vendor/three.module.js", "export const three = 1;\n")
        _write(
            repo,
            "README.md",
            "# Project\n\n"
            "The example table lists `assets/data/llm-bpe-vocab.json` at 116,769 bytes.\n\n"
            "It reads `viewer/js/city.js`, `assets/keep.txt` and `vendor/three.module.js`.\n\n"
            "Write a `.zion/rules.json` before building, and the build writes `out/city/index.html`.\n\n"
            "Vendored code under `vendor/` and `*.min.js` is left out.\n\n"
            "There is no `assets/data/` directory, and there never was: it was the example's.\n\n"
            "The old `assets/data/llm-word-vectors.json` is not in the tree any more.\n",
        )
        _write(repo, "fixture/README.md", "Alpha lives in `alpha/` and beta in `beta/`.\n")
        _write(repo, "fixture/alpha/mod.py", "ALPHA = 1\n")
        _write(repo, "fixture/beta/mod.py", "BETA = 1\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        arch = analysis.architecture
        # The one dead path, and nothing else: an existing file, an allowlisted
        # contract, a build artifact, a glob, a folder that exists, and two
        # paths a sentence says are not there.
        self.assertEqual(arch.doc_drift, [("README.md", "assets/data/llm-bpe-vocab.json")])
        note = next(n for n in analysis.flags.notes if "not found in the tree" in n)
        self.assertIn("1 path(s) named in the repository's own README", note)
        self.assertNotIn("llm-bpe", note)
        # And a repository whose documentation is true says nothing.
        _write(repo, "README.md", "# Project\n\nEverything is in `src/one.py`.\n")
        git_commit(repo, "fix the readme", date="2024-01-02T10:00:00+00:00")
        clean, _layout, _result = self.build_city(repo)
        self.assertEqual(clean.architecture.doc_drift, [])
        self.assertFalse([n for n in clean.flags.notes if "not found in the tree" in n])

    def test_a_bare_name_or_a_url_is_not_a_path(self):
        """The three.js case: a nickname and somebody else's URL are not
        repository-relative paths, and a check that reported them would be
        reporting English."""
        _init(repo := self.scratch())
        _write(repo, "vendor/three.module.js", "export const three = 1;\n")
        _write(
            repo,
            "README.md",
            "# Project\n\n"
            "Vendored [three](https://github.com/mrdoob/three.js) is `three.js`.\n"
            "The runner is `CHANGELOG.md` and the data is `.ipynb`.\n",
        )
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        self.assertEqual(analysis.architecture.doc_drift, [])


class ByteStoryTests(TempRepoCase):
    """Z-238: the two heaviest files here are a screenshot pair with no lines,
    and no lines-ranked list can hold them."""

    def _repo(self, repo: str) -> str:
        _init(repo)
        body = "".join(f"VALUE_{i} = {i}\n" for i in range(800))
        _write(repo, "src/big.py", body)
        os.makedirs(os.path.join(repo, "assets"), exist_ok=True)
        with open(os.path.join(repo, "assets", "shot.png"), "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n" + bytes(120_000))
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        return repo

    def test_a_screenshot_with_no_lines_is_the_heaviest_file_and_says_so(self):
        analysis, layout, _result = self.build_city(self._repo(self.scratch()))
        arch = analysis.architecture
        total = analysis.total_bytes
        top, size, share = arch.blobs[0]
        self.assertEqual(top, "assets/shot.png")
        self.assertEqual(size, 120_008)
        self.assertAlmostEqual(share, 120_008 / total, places=3)
        self.assertGreater(share, 0.55)
        # The lines-ranked list it is invisible in: 800 lines of source and a
        # screenshot with none.
        by_rel = {f.rel: f for f in analysis.files}
        self.assertEqual(by_rel["assets/shot.png"].logical_loc, 0)
        self.assertGreater(by_rel["src/big.py"].logical_loc, 700)
        self.assertEqual(arch.blob_share, round(120_008 / total, 4))
        note = next(n for n in analysis.flags.notes if "The heaviest file is" in n)
        self.assertIn(f"{share:.0%} of this repository's bytes", note)
        self.assertIn("0 lines", note)
        self.assertNotIn("shot.png", note)
        self.assertTrue([n for n in analysis.flags.notes if "no lines and no rows" in n])

    def test_the_byte_story_moves_no_geometry(self):
        """Height is logical lines and always will be: this shares the data and
        touches no size, no weight and no dimension."""
        analysis, layout, _result = self.build_city(self._repo(self.scratch()))
        binary = next(f for f in analysis.files if f.rel == "assets/shot.png")
        self.assertTrue(binary.is_binary)
        self.assertEqual(list(binary.floors), [])
        self.assertEqual(analysis.total_logical_loc,
                         sum(f.logical_loc for f in analysis.files if f.logical_loc))
        district = next(d for d in layout.districts if d.key == "assets")
        self.assertEqual([b.rel for b in district.buildings], ["assets/shot.png"])


def _shared_block() -> str:
    """A block of varied, real code: identifiers and literals normalise away,
    so a repeated shape would fingerprint to one window instead of many."""
    return '''
def load_table(cursor, table_name, columns, limit=None):
    query = "select " + ", ".join(columns) + " from " + table_name
    if limit is not None:
        query = query + " limit " + str(limit)
    cursor.execute(query)
    rows = cursor.fetchall()
    return [dict(zip(columns, row)) for row in rows]


def merge_records(left, right, weights=None):
    merged = {}
    for key, value in left.items():
        merged[key] = value
    for key, value in right.items():
        if key not in merged or (weights and weights.get(key, 0) > 0.5):
            merged[key] = value
    return merged


def retry(callable_, attempts=3, delay=0.0):
    last = None
    while attempts > 0:
        try:
            return callable_()
        except (ValueError, KeyError) as error:
            last = error
            attempts -= 1
            if delay:
                time.sleep(delay)
    raise last


def normalise_tags(tags, allowed, default="none"):
    seen = set()
    out = []
    for tag in tags:
        key = tag.strip().lower()
        if not key or key in seen:
            continue
        if allowed is not None and key not in allowed:
            key = default
        seen.add(key)
        out.append(key)
    return out


def summarise(records, by=None, limit=0):
    buckets = {}
    for record in records:
        key = record.get(by) if by else "all"
        buckets.setdefault(key, 0)
        buckets[key] += 1
    ranked = sorted(buckets.items(), key=lambda pair: (-pair[1], pair[0]))
    if limit and len(ranked) > limit:
        ranked = ranked[:limit]
    return ranked
'''


def _js_function(source: str, name: str) -> str:
    """The body of a top-level ``function name(...) { ... }`` in a viewer module.

    Brace-balanced from the declaration, so the test reads the function the
    viewer actually runs rather than the next 20 lines of the file.
    """
    head = re.search(r"^(?:export\s+)?function\s+%s\s*\(" % re.escape(name), source, re.MULTILINE)
    if head is None:
        raise AssertionError("no `function %s(` in the module" % name)
    start = source.index("{", head.end() - 1)
    depth = 0
    for index in range(start, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start + 1 : index]
    raise AssertionError("`function %s(` is never closed" % name)



def _js_method(source: str, name: str) -> str:
    """The body of a ``name(...) { ... }`` method in a viewer class.

    Same brace-balanced scan as `_js_function`, for the class-method shape
    (`clearDebtPins()`, `clear()`, `build()`) that a `function name(` search
    cannot see. Anchored on a line-leading name so a call site cannot match.
    """
    head = re.search(r"^\s+%s\s*\([^)]*\)\s*\{" % re.escape(name), source, re.MULTILINE)
    if head is None:
        raise AssertionError("no `%s(` method in the module" % name)
    start = source.index("{", head.start())
    depth = 0
    for index in range(start, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start + 1 : index]
    raise AssertionError("`%s(` is never closed" % name)

def _js_conditions(body: str) -> list:
    """Every ``if (...)`` condition in a function body, as ``(position, text)``.

    Scanned with a bracket counter, so a guard written over several lines comes
    back whole instead of stopping at its first closing bracket.
    """
    out = []
    for match in re.finditer(r"\bif\s*\(", body):
        start = match.end() - 1
        depth = 0
        for index in range(start, len(body)):
            if body[index] == "(":
                depth += 1
            elif body[index] == ")":
                depth -= 1
                if depth == 0:
                    out.append(
                        (match.start(), re.sub(r"\s+", " ", body[start + 1 : index]).strip())
                    )
                    break
    return out


class DepthMaterialDisposalTests(unittest.TestCase):
    """IMP-061: the shadow pass's own material must die with its owner.

    `facade.js::makeMassingDepthMaterial` mints a *new* `MeshDepthMaterial` on
    every call and `city.js` hangs it on `mesh.customDepthMaterial`, a slot
    `disposeGroup` never looked at. `rebuildCity` disposes the previous city on
    every streaming/LOD rebuild -- rate-limited to about 1.7 a second, which is
    what a guided tour drives it at -- so the depth material of every mesh of
    every previous city was stranded.

    The 23 viewer modules have no executable JavaScript suite in this repo
    (`tools/verify_city.mjs` is the only one, and it needs an emitted city), so
    this is the check: a source-level pairing of the two facts that have to
    hold together, or the leak comes straight back.
    """

    # `X.customDepthMaterial ... .dispose()` on one line -- deleting the dispose
    # call, or replacing it with a bare reference, fails this.
    _DISPOSES_DEPTH = re.compile(r"customDepthMaterial[^\n;]*\.dispose\(\s*\)")

    def setUp(self) -> None:
        self.main = read_text(os.path.join(ROOT, "viewer", "js", "main.js"))
        self.facade = read_text(os.path.join(ROOT, "viewer", "js", "facade.js"))
        self.city = read_text(os.path.join(ROOT, "viewer", "js", "city.js"))
        self.body = _js_function(self.main, "disposeGroup")

    def test_dispose_group_disposes_the_custom_depth_material(self):
        self.assertIn(
            "customDepthMaterial",
            self.body,
            "disposeGroup never mentions customDepthMaterial",
        )
        self.assertRegex(
            self.body,
            self._DISPOSES_DEPTH,
            "disposeGroup reads customDepthMaterial but does not dispose it",
        )

    def test_dispose_group_handles_a_material_array_and_uniform_textures(self):
        # The other half of the same traversal: a multi-material mesh, and a
        # ShaderMaterial whose textures sit in uniforms rather than on `map`.
        self.assertIn("Array.isArray", self.body, "a material array is not unwrapped")
        self.assertIn("uniforms", self.body, "a ShaderMaterial's uniforms are not walked")
        self.assertIn("isTexture", self.body, "a uniform value is not checked for being a texture")

    def test_facade_still_mints_one_depth_material_per_call(self):
        mint = _js_function(self.facade, "makeMassingDepthMaterial")
        self.assertIn(
            "new THREE.MeshDepthMaterial(",
            mint,
            "the depth material is no longer allocated per call",
        )
        # ...and it is not hoisted into a module-level cache, which would make
        # "one per mesh" false and make disposing it per mesh wrong.
        self.assertIsNone(
            re.search(r"^(let|const|var)\s+\w*DepthMaterial", self.facade, re.MULTILINE),
            "the depth material is cached at module scope, so it is not one per mesh",
        )

    def test_every_depth_material_is_owed_to_the_disposal_group(self):
        """Each assignment site in `city.js` is a per-mesh one this test knows."""
        sites = re.findall(r"^\s*(\w+)\.customDepthMaterial = (\w+)\(.*$", self.city, re.MULTILINE)
        self.assertTrue(sites, "no customDepthMaterial assignment left in city.js")
        for mesh, factory in sites:
            self.assertEqual(
                factory,
                "makeMassingDepthMaterial",
                "%s gets its depth material from %s, which disposeGroup does not know about"
                % (mesh, factory),
            )


class InstancedDisposalTests(unittest.TestCase):
    """#138: an InstancedMesh's own buffers must die with the mesh.

    `instanceMatrix`/`instanceColor` are GL buffers owned by the mesh, not by
    its (possibly shared) geometry, and three r160 frees them only when the
    mesh dispatches `dispose` (WebGLObjects -> WebGLAttributes.remove ->
    gl.deleteBuffer). `disposeGroup` disposed geometry/material/depth but
    never the mesh, so every streaming/tour rebuild stranded ~2 buffers per
    instanced mesh (measured pre-fix: 12 rebuilds, +675 live GL buffers under
    SwiftShader; renderer.info.memory.geometries is blind to these buffers --
    it counts geometry registrations, not instance attributes).

    The pairing this pins: city.js mints InstancedMeshes with per-mesh
    clones of the page-lifetime MASSING_CACHE bases (bases never disposed),
    and every teardown that drops an InstancedMesh must dispose the mesh --
    `disposeGroup` on the rebuild path, and `clearDebtPins` off it (the one
    other site that removes an InstancedMesh by hand).
    """

    def setUp(self) -> None:
        self.main = read_text(os.path.join(ROOT, "viewer", "js", "main.js"))
        self.city = read_text(os.path.join(ROOT, "viewer", "js", "city.js"))
        self.selection = read_text(os.path.join(ROOT, "viewer", "js", "selection.js"))
        self.body = _js_function(self.main, "disposeGroup")

    def test_dispose_group_disposes_instanced_meshes_behind_a_guard(self):
        self.assertIn(
            "isInstancedMesh",
            self.body,
            "disposeGroup never distinguishes an InstancedMesh",
        )
        self.assertRegex(
            self.body,
            r"isInstancedMesh[^\n;]*\.dispose\(\s*\)",
            "disposeGroup guards on isInstancedMesh but does not dispose the mesh",
        )

    def test_massing_cache_bases_are_cloned_never_handed_to_a_mesh(self):
        # The safety half: disposing a mesh frees only its instance buffers,
        # and the geometry path frees only the per-mesh clone -- the base in
        # MASSING_CACHE is never the geometry of a live mesh, so neither
        # disposal can reach it. Pin the clone sites that keep that true.
        self.assertIn(
            "MASSING_CACHE",
            self.city,
            "the MASSING_CACHE table itself is gone",
        )
        for needle in (".clone()",):
            self.assertIn(
                needle,
                self.city,
                "city.js no longer clones geometries per mesh",
            )
        self.assertRegex(
            self.city,
            r"nearGeometry\(THREE, archetype, MASSING_CACHE\)\.clone\(\)",
            "near tier no longer clones its MASSING_CACHE base",
        )

    def test_clear_debt_pins_disposes_the_instanced_mesh_it_drops(self):
        body = _js_method(self.city, "clearDebtPins")
        self.assertRegex(
            body,
            r"isInstancedMesh[^\n;]*\.dispose\(\s*\)",
            "clearDebtPins drops an InstancedMesh without disposing it",
        )

    def test_selection_clears_dispose_the_material_map(self):
        # Acceptance 3: selection clears disposed geometry/material but not
        # material.map, while the interior exit does. Both clear sites in
        # selection.js must free the texture before the material.
        sites = re.findall(r"material\.map", self.selection)
        self.assertGreaterEqual(
            len(sites),
            2,
            "the selection clears no longer free material.map",
        )
        for name in ("clear", "build"):
            body = _js_method(self.selection, name)
            if "material.dispose" not in body:
                continue
            self.assertRegex(
                body,
                r"material\.map[^\n;]*\.dispose\(\s*\)",
                "%s() disposes the material but not its map" % name,
            )


_NODE: list = []


def _node_binary() -> str | None:
    """The `node` binary, when this machine has one a test may use.

    `tools/verify_city.mjs` needs node and the repo has no JavaScript test
    runner, so running the real module is the only way to assert how
    `decodeStrings` *behaves*; the source-level tests next to it are the floor
    that always runs. nvm keeps node off the default `PATH`, hence the glob.
    """
    if not _NODE:
        found = shutil.which("node")
        if found is None:
            for pattern in (
                "~/.nvm/versions/node/*/bin/node",
                "/opt/homebrew/bin/node",
                "/usr/local/bin/node",
            ):
                matches = sorted(glob.glob(os.path.expanduser(pattern)))
                if matches:
                    found = matches[-1]
                    break
        _NODE.append(found or "")
    return _NODE[0] or None


# Runs *this repository's* loader.js, copied next to the vault it imports, and
# hands the case results back as JSON on stdout.
_NODE_PREAMBLE = """import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
const [work, tablePath] = process.argv.slice(2);
const { decodeStrings } = await import(pathToFileURL(`${work}/loader.js`).href);
// The real emitted table is read only when a probe asks for it, so a probe that
// is about the guard alone needs no build.
let real = null;
const realTable = () => {
  if (real === null) {
    const raw = readFileSync(tablePath);
    real = raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.byteLength);
  }
  return real;
};
const results = {};
const attempt = (name, buffer) => {
  const started = Date.now();
  try {
    const value = decodeStrings(buffer);
    results[name] = { threw: false, length: value.length, head: value.slice(0, 3) };
  } catch (error) {
    results[name] = {
      threw: true,
      kind: error.constructor.name,
      message: error.message,
      ms: Date.now() - started,
    };
  }
};
function header(count, size) {
  const bytes = new Uint8Array(size);
  bytes.set(new TextEncoder().encode('ZIONSTR1'), 0);
  new DataView(bytes.buffer).setUint32(8, count >>> 0, true);
  return bytes.buffer;
}
function withCount(count) {
  const source = realTable();
  const copy = new Uint8Array(source.byteLength);
  copy.set(new Uint8Array(source));
  new DataView(copy.buffer).setUint32(8, count >>> 0, true);
  return copy.buffer;
}
"""


# Measured, not assumed: the city built from this tree interns 4560 strings for
# its 133 buildings (34.29 per file, 49.6 bytes per record), and a synthetic
# sweep from 150 to 1200 files measures 2.998 strings per added file -- see
# `.improve/reports/impl-IMP-062.md`. One million tracked files is the largest
# repository worth refusing to draw, so a ceiling has to clear 34.3 million
# strings to admit one at this repository's own density. `MAX_STRINGS = 2000000`
# was 58.3 thousand files: a loud and safe refusal, but an ordinary large
# repository is not a corrupt one.
MILLION_FILES_AT_THIS_REPOS_DENSITY = 34_300_000


class StringCountGuardTests(TempRepoCase):
    """IMP-062: the file-supplied `count` must be bounded before it allocates.

    `strings.bin` opens with `ZIONSTR1` and a `uint32` count, and that count used
    to go straight into `new Array(count)` and a `count`-long loop. Four
    untrusted bytes could so ask the tab for a four-billion-slot array and a
    four-billion-step walk -- or die inside `getUint32` with a bare `RangeError`
    -- and in both cases the viewer rendered nothing and said nothing useful.

    The 29 viewer modules have no JavaScript test suite (`tools/verify_city.mjs`
    is the only one, and it needs a built city), so the guard is pinned twice
    over: source-level, always, and by *running* the real module in node where
    there is one, which is what proves it fails fast instead of hanging.
    """

    _CEILING = re.compile(r"^const MAX_STRINGS = ([\d_]+);", re.MULTILINE)
    _CAPACITY = re.compile(r"const capacity = ([^;]+);")

    def setUp(self) -> None:
        super().setUp()
        self.loader = read_text(os.path.join(ROOT, "viewer", "js", "loader.js"))
        self.body = _js_function(self.loader, "decodeStrings")
        self.conditions = _js_conditions(self.body)

    # -- the bound itself ---------------------------------------------------

    def _declared_ceiling(self) -> int | None:
        """The ceiling `loader.js` declares, or None when it declares none."""
        match = self._CEILING.search(self.loader)
        return int(match.group(1).replace("_", "")) if match else None

    def _ceiling(self) -> int:
        ceiling = self._declared_ceiling()
        self.assertIsNotNone(
            ceiling,
            "loader.js declares no `const MAX_STRINGS = <integer>;` ceiling",
        )
        return ceiling

    def _capacity_expression(self) -> str:
        match = self._CAPACITY.search(self.body)
        self.assertIsNotNone(
            match,
            "decodeStrings derives no `const capacity = ...` from the bytes it fetched",
        )
        return re.sub(r"\s+", " ", match.group(1)).strip()

    def _capacity_comment(self) -> str:
        """The `//` block written immediately above `const capacity =`."""
        lines = self.loader[: self.loader.index("const capacity =")].rstrip().splitlines()
        block = []
        for line in reversed(lines):
            if not line.strip().startswith("//"):
                break
            block.append(line)
        return "\n".join(reversed(block))

    def _count_guard(self) -> str:
        guards = [text for _, text in self.conditions if "count" in text and "capacity" in text]
        self.assertTrue(
            guards,
            "no condition in decodeStrings checks the count against both bounds",
        )
        return guards[0]

    def test_the_count_is_bounded_by_the_ceiling_and_by_the_payload(self):
        guard = self._count_guard()
        for clause, why in (
            (r"!Number\.isInteger\(count\)", "a NaN, a float or a non-number count is not refused"),
            (r"count\s*<\s*0", "a negative count is not refused"),
            (r"count\s*>\s*MAX_STRINGS", "the hard ceiling is not applied"),
            (r"count\s*>\s*capacity", "the count is not bounded by the bytes actually fetched"),
        ):
            self.assertRegex(guard, clause, why)

    def test_the_ceiling_is_a_number_in_force_not_a_name(self):
        ceiling = self._ceiling()
        self.assertGreaterEqual(
            ceiling,
            100000,
            "a ceiling under 100k strings would reject a real large repository",
        )
        self.assertLessEqual(
            ceiling,
            100000000,
            "a ceiling of %d is not a bound: the capacity check is the real one" % ceiling,
        )
        self.assertIn("MAX_STRINGS", self._count_guard(), "the ceiling is never read")

    def test_the_ceiling_admits_a_million_files_at_this_repositorys_density(self):
        self.assertGreaterEqual(
            self._ceiling(),
            MILLION_FILES_AT_THIS_REPOS_DENSITY,
            "a million tracked files intern 34.3 million strings at this repository's own "
            "measured density of 34.34 strings per file, so a ceiling under that refuses a "
            "plausible real city: 2000000 was 58300 files",
        )

    def test_the_capacity_bound_is_the_payload_it_came_from(self):
        self.assertEqual(
            self._capacity_expression(),
            "Math.floor((bytes.byteLength - 12) / 4)",
            "the count must be bounded by floor((payload bytes - 12) / 4): a record is a "
            "4-byte length prefix plus zero or more payload bytes -- an empty string is a "
            "legal record, and the city built from this tree holds one (a zero-length "
            "record, its index moving as the tree grows) -- so 4 is the smallest record, "
            "the divisor is 4 and not 5, and the bound is exact rather than loose",
        )
        self.assertRegex(
            self.body,
            r"const bytes = new Uint8Array\(buffer\);",
            "the capacity must be measured on the fetched payload",
        )
        # The divisor is only defensible while the sentence above it is true. A
        # reader who believes "a 4-byte prefix plus at least one byte" concludes
        # the divisor is 5 and "corrects" it, which refuses every city that holds
        # an empty record -- the city built from this tree holds one.
        comment = self._capacity_comment()
        self.assertIn(
            "zero or more",
            comment,
            "the comment above the capacity bound must say a record's payload may be empty: "
            "an empty string is a legal record, so the smallest record is 4 bytes, the "
            "divisor is 4 rather than 5, and the bound is exact rather than loose",
        )
        self.assertNotIn(
            "at least one byte",
            comment,
            "'a 4-byte length prefix plus at least one byte' is false -- it implies the "
            "divisor 5, which refuses a real city that holds empty records",
        )

    def test_the_guard_runs_before_the_array_is_allocated(self):
        position = next(
            pos for pos, text in self.conditions if text == self._count_guard()
        )
        self.assertLess(
            position,
            self.body.index("new Array(count)"),
            "the count is allocated before it is checked",
        )

    # -- the records -------------------------------------------------------

    def test_every_length_read_is_bounds_checked(self):
        read = self.body.index("view.getUint32(offset, true)")
        decode = self.body.index("decoder.decode(")
        earlier = [text for pos, text in self.conditions if pos < read]
        later = [text for pos, text in self.conditions if read < pos < decode]
        self.assertTrue(
            any("offset + 4" in text and "byteLength" in text for text in earlier),
            "the 4-byte length prefix is read without checking the buffer is that long",
        )
        self.assertTrue(
            any("offset + length" in text and "byteLength" in text for text in later),
            "a declared string length is not checked against the bytes left in the file",
        )

    def test_the_error_names_the_file_and_its_byte_length(self):
        # boot()'s catch (viewer/js/main.js:8064-8071) renders error.message in
        # #loading, so this string is the whole user-facing report.
        self.assertIn(
            "${label} declares ${count} strings",
            re.sub(r"\s+", " ", self.body),
            "the refusal message must name the file and the count it declared",
        )
        self.assertRegex(
            re.sub(r"\s+", " ", self.body),
            r"declares \$\{count\} strings, but its \$\{bytes\.byteLength\} bytes",
            "the refusal message must state how many bytes actually arrived",
        )
        self.assertIn(
            "throw new Error",
            self.body,
            "a bad file must raise a named Error, not a RangeError from a DataView",
        )

    # -- a real city, on both sides of the bound ---------------------------

    def test_a_real_city_satisfies_both_bounds(self):
        from support import make_repo

        repo = make_repo(self.scratch("repo"))
        _, _, result = self.build_city(repo)
        data = read_bytes(os.path.join(result.out_dir, "strings.bin"))
        count = int.from_bytes(data[8:12], "little")
        capacity = (len(data) - 12) // 4
        self.assertGreater(count, 0, "the fixture city interned no strings at all")
        self.assertLessEqual(
            count,
            capacity,
            "the emitter wrote a table that fails the bound decodeStrings enforces",
        )
        self.assertLessEqual(
            count,
            self._ceiling(),
            "the ceiling is too low for a real city (%d strings)" % count,
        )
        # The same bytes still decode, in the same order, on this side.
        table = os.path.join(result.out_dir, "strings.bin")
        self.assertEqual(len(read_string_table(table)), count)

    # -- the real module, run (node) ---------------------------------------

    def _probe(self, program: str) -> dict:
        node = _node_binary()
        self.assertIsNotNone(node, "node is not available on this machine")
        work = tempfile.mkdtemp(prefix="zion-node-")
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        for name in ("loader.js", "vault.js"):
            shutil.copyfile(os.path.join(ROOT, "viewer", "js", name), os.path.join(work, name))
        with open(os.path.join(work, "package.json"), "w", encoding="utf-8") as fh:
            fh.write('{"type":"module"}')
        with open(os.path.join(work, "probe.mjs"), "w", encoding="utf-8") as fh:
            fh.write(_NODE_PREAMBLE + program + "\nconsole.log(JSON.stringify(results));\n")
        table = os.path.join(self.scratch("city"), "strings.bin")
        try:
            proc = subprocess.run(
                [node, os.path.join(work, "probe.mjs"), work, table],
                capture_output=True,
                text=True,
                timeout=120,
            )
        except subprocess.TimeoutExpired:
            self.fail("decodeStrings did not return within 120s: the count is not bounded")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def _built_city(self) -> str:
        from support import make_repo

        repo = make_repo(self.scratch("repo"))
        _, _, result = self.build_city(repo, out_dir=self.scratch("city"))
        return os.path.join(result.out_dir, "strings.bin")

    def test_a_hostile_count_is_named_and_fast_rather_than_allocated(self):
        if _node_binary() is None:
            self.skipTest("node is not available on this machine")
        table = self._built_city()
        real = read_bytes(table)
        real_count = int.from_bytes(real[8:12], "little")
        # Three cases the payload alone refutes, so they hold whatever ceiling
        # the file declares, and one that only the ceiling can catch.
        cases = {
            # count as it lands in a uint32 field: 1e12 mod 2**32 is 3567587328.
            "one-trillion": ("header(1000000000000, 20)", 20),
            "uint32-max": ("header(0xffffffff, 20)", 20),
            "one-past-the-end": ("withCount(%d)" % (real_count + 1), len(real)),
        }
        ceiling = self._declared_ceiling()
        if ceiling is not None:
            cases["ceiling-plus-one"] = (
                "header(%d, %d)" % (ceiling + 1, 4 * (ceiling + 64) + 12),
                4 * (ceiling + 64) + 12,
            )
        program = "".join(
            "attempt(%s, %s);\n" % (json.dumps(name), expression)
            for name, (expression, _) in cases.items()
        )
        program += "attempt('a-real-table', realTable());\n"
        results = self._probe(program)
        for name, (_, size) in cases.items():
            outcome = results[name]
            self.assertTrue(outcome["threw"], "%s decoded without complaint" % name)
            self.assertEqual(
                outcome["kind"],
                "Error",
                "%s raised %s, not a named Error: %s"
                % (name, outcome["kind"], outcome["message"]),
            )
            self.assertIn("strings.bin", outcome["message"])
            self.assertIn(
                str(size), outcome["message"], "%s: the message omits the byte length" % name
            )
            self.assertLess(
                outcome["ms"],
                1000,
                "%s took %dms: it allocated instead of refusing" % (name, outcome["ms"]),
            )
        self.assertIn("ends inside string %d" % real_count, results["one-past-the-end"]["message"])
        # The positive control: a real emitted table still decodes, unchanged.
        self.assertFalse(results["a-real-table"]["threw"])
        self.assertEqual(results["a-real-table"]["length"], real_count)
        self.assertEqual(results["a-real-table"]["head"], read_string_table(table)[:3])

    def _payload_probe(self, ceiling: int) -> str:
        """JS that rebuilds the real guard and the real capacity, and a stand-in payload.

        `bytes.byteLength` is all the capacity expression reads, so the payload
        is an object rather than the 200 MB buffer a roomy real one would cost;
        `results.roomyCapacity` echoes the number back so a capacity expression
        that wanted more than `byteLength` fails here instead of quietly
        comparing against `undefined`.
        """
        roomy = 4 * (ceiling + 64) + 12
        return (
            "const CAPACITY = %s;\nconst CONDITION = %s;\n"
            "const probe = new Function('count', 'bytes', 'MAX_STRINGS',\n"
            "  'const capacity = ' + CAPACITY + '; return (' + CONDITION + ');');\n"
            "const capacityOf = new Function('bytes',\n"
            "  'return ' + CAPACITY + ';');\n"
            "const roomy = { byteLength: %d };\n"
            "results.roomyCapacity = capacityOf(roomy);\n"
            "const tight = { byteLength: 16 };\n"
        ) % (json.dumps(self._capacity_expression()), json.dumps(self._count_guard()), roomy)

    def test_the_guard_refuses_a_non_integer_a_negative_and_the_ceiling(self):
        if _node_binary() is None:
            self.skipTest("node is not available on this machine")
        self._built_city()
        ceiling = self._ceiling()
        program = self._payload_probe(ceiling) + (
            "results.oversized = probe(%d, roomy, %d);\n"
            "results.nonInteger = probe(1.5, tight, %d);\n"
            "results.notANumber = probe(NaN, tight, %d);\n"
            "results.negative = probe(-5, roomy, %d);\n"
            "results.huge = probe(1e12, tight, %d);\n"
            "results.acceptsZero = probe(0, tight, %d);\n"
            "results.acceptsOne = probe(1, tight, %d);\n"
        ) % (ceiling + 1, ceiling, ceiling, ceiling, ceiling, ceiling, ceiling, ceiling)
        results = self._probe(program)
        self.assertEqual(results["roomyCapacity"], ceiling + 64, "the stand-in payload is not roomy")
        for name in ("oversized", "nonInteger", "notANumber", "negative", "huge"):
            self.assertTrue(results[name], "the guard accepts %s" % name)
        for name in ("acceptsZero", "acceptsOne"):
            self.assertFalse(results[name], "the guard refuses an honest count (%s)" % name)

    def test_the_ceiling_boundary_is_exactly_the_constant(self):
        """`MAX_STRINGS` is admitted and one string more is not, on a roomy payload.

        Decoding 50 million records is not a thing a unit test should do, so the
        two sides of the boundary are pinned on the guard itself rather than on a
        200 MB walk; `test_a_hostile_count_is_named_and_fast_rather_than_allocated`
        is the same boundary end to end, one string past it, on real bytes.
        """
        if _node_binary() is None:
            self.skipTest("node is not available on this machine")
        ceiling = self._ceiling()
        program = self._payload_probe(ceiling) + (
            "results.atTheCeiling = probe(%d, roomy, %d);\n"
            "results.onePast = probe(%d, roomy, %d);\n"
            "results.twoPast = probe(%d, roomy, %d);\n"
        ) % (ceiling, ceiling, ceiling + 1, ceiling, ceiling + 2, ceiling)
        results = self._probe(program)
        self.assertEqual(results["roomyCapacity"], ceiling + 64, "the stand-in payload is not roomy")
        self.assertFalse(
            results["atTheCeiling"],
            "the ceiling of %d refuses a count of exactly %d" % (ceiling, ceiling),
        )
        for name in ("onePast", "twoPast"):
            self.assertTrue(results[name], "the ceiling admits %s" % name)

    def test_an_empty_record_is_a_record_so_the_divisor_is_four(self):
        """The premise the capacity bound rests on, proved in the module that enforces it.

        A record is a 4-byte length prefix plus zero or more payload bytes, so a
        table of empty strings is legal and its count sits exactly on the bound.
        `header(n, 12 + 4 * n)` is that table: a zero-filled buffer whose only
        records are four-byte prefixes of length 0. Were the divisor 5 this file
        would be refused, which is why the premise is worth a test of its own --
        an empty string is legal (the city built from this tree holds one), so
        `/4` is exact rather than generous.
        """
        if _node_binary() is None:
            self.skipTest("node is not available on this machine")
        empty = 1000
        program = (
            "const EMPTY = %d;\n"
            "attempt('empty-records-at-capacity', header(EMPTY, 12 + 4 * EMPTY));\n"
            "attempt('empty-records-one-past', header(EMPTY + 1, 12 + 4 * EMPTY));\n"
        ) % empty
        results = self._probe(program)
        at_capacity = results["empty-records-at-capacity"]
        self.assertFalse(
            at_capacity["threw"],
            "a table of %d empty records is refused, so an empty string is being "
            "treated as illegal: %s" % (empty, at_capacity.get("message", "")),
        )
        self.assertEqual(at_capacity["length"], empty)
        self.assertEqual(at_capacity["head"], ["", "", ""], "the records did not decode as empty")
        one_past = results["empty-records-one-past"]
        self.assertTrue(one_past["threw"], "a count one past the capacity was accepted")
        self.assertIn("hold at most %d" % empty, one_past["message"])


class PaletteTrapTests(unittest.TestCase):
    """#140: Tab must cycle inside the open palette; Esc must work from anywhere.

    The behaviour proof is a real-key Playwright probe (quoted on #140);
    this pin holds the binding shape it relies on, so a revert to an
    input-only keydown -- the Esc-dead root cause -- fails here without a
    browser. #84 owns `aria-modal`/`inert`; nothing here asserts those.
    """

    def setUp(self) -> None:
        self.palette = read_text(os.path.join(ROOT, "viewer", "js", "palette.js"))
        self.main = read_text(os.path.join(ROOT, "viewer", "js", "main.js"))

    def test_the_palette_keydown_is_not_bound_to_the_input_alone(self):
        self.assertNotIn(
            "this.input.addEventListener('keydown'",
            self.palette,
            "the palette keydown is bound to the input alone again: Esc dies "
            "the moment Tab (or a click) moves focus off it (#140)",
        )
        self.assertIn(
            "document.addEventListener('keydown'",
            self.palette,
            "the palette keydown must be document-level (gated on isOpen in "
            "_key) so Tab/Esc work from any focus position while open (#140)",
        )

    def test_tab_and_escape_are_trapped_while_open(self):
        # `_key` is a class method, not a top-level function, so scope to the
        # whole module rather than _js_function (which matches `function name(`).
        self.assertRegex(
            self.palette,
            r"_key\(event\)\s*\{[^}]*this\.isOpen",
            "_key must no-op while the palette is closed (#140)",
        )
        self.assertIn("event.key === 'Tab'", self.palette, "_key must handle Tab (the trap) (#140)")
        self.assertIn("event.key === 'Escape'", self.palette, "_key must handle Escape from any position (#140)")

    def test_the_trap_step_exists_in_run_self_test(self):
        self.assertIn(
            "check('palette-trap'",
            self.main,
            "runSelfTest must pin the trap (Tab stays inside, Esc restores "
            "the invoker) as the 'palette-trap' step (#140)",
        )
        self.assertIn(
            "'palette-trap'",
            self.main,
            "the palette-trap step name must be present in the self-test",
        )


class DialogTrapTests(unittest.TestCase):
    """#84 (IMP-081): City Hall, the detail overlay and the vault are real
    modals -- `role="dialog"` + `aria-modal` + a labelledby name, focus moved
    in on open and trapped while open, background inert, Esc closing one
    layer at a time through the #13 ladder and restoring the invoker.

    The behavioural proof is the real-key Playwright probe on #84 (open each
    dialog, Tab xN wraps inside, Shift+Tab wraps, Esc + focus return, vault
    wrong-passphrase stays trapped); this pin holds the binding shape so a
    revert to the aria-label-only panels -- Tab walking into the guide behind
    City Hall -- fails without a browser. The palette keeps its own trap
    (#140, pinned above); here the pin asserts only that the palette gained
    `aria-modal` and registers on the shared stack, so the two traps compose
    instead of double-cycling.

    Hand-rolled, not `<dialog>.showModal()`: the viewer composes these panels
    in its own grid with its own Esc ladder (#13) closing one layer at a time,
    and showModal would take over Escape/backdrop semantics the ladder
    already owns. The pin therefore also asserts no `showModal` call exists.
    """

    def setUp(self) -> None:
        self.main = read_text(os.path.join(ROOT, "viewer", "js", "main.js"))
        self.palette = read_text(os.path.join(ROOT, "viewer", "js", "palette.js"))
        self.tour = read_text(os.path.join(ROOT, "viewer", "js", "tour.js"))
        self.index = read_text(os.path.join(ROOT, "viewer", "index.html"))

    def test_panels_carry_dialog_semantics_in_markup(self):
        # City Hall: labelled by its own heading.
        self.assertIn(
            'id="cityhall" hidden role="dialog" aria-modal="true" aria-labelledby="cityhall-title"',
            self.index,
            "City Hall must be a labelled modal dialog (#84)",
        )
        # Detail overlay: labelled by the building/district title it swaps in.
        self.assertIn(
            'id="detail-overlay" hidden role="dialog" aria-modal="true" aria-labelledby="detail-title"',
            self.index,
            "the detail overlay must be a labelled modal dialog (#84)",
        )
        # Vault: labelled by its heading (the id is added for this).
        self.assertIn(
            'id="vault" hidden role="dialog" aria-modal="true" aria-labelledby="vault-title"',
            self.index,
            "the vault must be a labelled modal dialog (#84)",
        )
        self.assertIn('id="vault-title"', self.index,
                      "the vault heading id the labelledby names must exist (#84)")
        # Palette: gains aria-modal over its #140 role=dialog.
        self.assertIn(
            'id="palette" hidden role="dialog" aria-modal="true"',
            self.index,
            "the palette must carry aria-modal now that it joins the stack (#84)",
        )
        # No native showModal CALL in code (comment lines mentioning it are
        # the explanation of why not, so they are excluded from the scan).
        code_lines = [ln for ln in self.main.splitlines() if not ln.strip().startswith("//")]
        self.assertFalse(
            any(".showModal(" in ln for ln in code_lines),
            "dialog behaviour is hand-rolled around the #13 ladder; "
            "native showModal would take over Escape/backdrop semantics (#84)",
        )

    def test_focus_moves_in_traps_and_restores(self):
        # The shared stack: one Tab site, capture-phase, inert background.
        self.assertIn("function dialogShow(", self.main,
                      "the shared dialog-push helper must exist (#84)")
        self.assertIn("function dialogHide(", self.main,
                      "the shared dialog-pop helper must exist (#84)")
        self.assertIn("function trapTabKeydown(", self.main,
                      "the trap must live in one place (#84)")
        self.assertIn("dialogStack", self.main,
                      "open dialogs must be tracked as a stack (#84)")
        # Background inert: the two panels the issue names.
        self.assertIn("DIALOG_BACKGROUND = ['guide', 'inspector']", self.main,
                      "#guide and #inspector go inert behind a dialog (#84)")
        self.assertIn("el.inert = !!on", self.main,
                      "inert must be set on the background panels (#84)")
        # Capture-phase Tab interception, claimed before the typing gate.
        self.assertIn("event.key === 'Tab' && dialogStack.length", self.main,
                      "Tab must be trapped while any dialog is open (#84)")
        # City Hall: invoker recorded on show, restore on hide (options pass through).
        self.assertIn("this.invoker = document.activeElement", self.tour,
                      "City Hall must record its invoker (#84)")
        self.assertIn("this.dialog.show(this.panel, this.closeButton)", self.tour,
                      "City Hall show must move focus in through the stack (#84)")
        self.assertIn("this.dialog.hide(this.panel, this.invoker, options)", self.tour,
                      "City Hall hide must restore the invoker through the stack (#84)")
        # Detail overlay: close goes through the stack, open moves focus in.
        self.assertIn("dialogHide(overlay, restore)", self.main,
                      "the detail close must restore through the stack (#84)")
        self.assertIn("dialogShow(overlay, close)", self.main,
                      "the detail open must move focus in through the stack (#84)")
        # Vault: KeyU shows through the stack onto the passphrase.
        self.assertIn("dialogShow(document.getElementById('vault'), document.getElementById('vault-passphrase'))",
                      self.main,
                      "the vault must open through the stack onto its passphrase (#84)")

    def test_teleport_does_not_fight_inspector_focus(self):
        # teleportTo hides City Hall to open the inspector, whose own open
        # moves focus in; restoring the stale invoker would fight it (#84).
        self.assertIn("context.cityHall.hide({ restoreFocus: false })", self.main,
                      "teleport must hide City Hall without restoring focus (#84)")

    def test_palette_joins_the_stack_without_a_second_trap(self):
        # The palette registers on the shared stack (inert while open) and
        # defers a Tab it cannot claim to main.js's trap -- one cycle, not two.
        self.assertIn("dialog: dialogHost", self.main,
                      "setupPalette must hand the palette the shared stack (#84)")
        self.assertIn("this.host.dialog.push(this.root)", self.palette,
                      "the palette must push itself onto the stack (#84)")
        self.assertIn("dialog.trapTab(this.root, event)", self.palette,
                      "the palette must defer its Tab to the shared trap (#84)")

    def test_self_test_pins_the_traps(self):
        self.assertIn("check('dialog-trap-cityhall'", self.main,
                      "runSelfTest must pin City Hall's dialog trap (#84)")
        self.assertIn("check('dialog-trap-vault'", self.main,
                      "runSelfTest must pin the vault dialog trap (#84)")


class EscapeClosesPanelsTests(unittest.TestCase):
    """#13 (IMP-064): Esc must close every open full-cell panel, one layer at
    a time, restoring focus to the opener.

    The issue prescribes extracting the `case 'Escape':` block and asserting
    it holds `detail-overlay`, `vault` and `inspector`. The handler factored
    out to `closeTopEscapeLayer` (one function, three call sites: the global
    case, the vault-passphrase capture site, the detail-passphrase capture
    site), so the pin extracts that function's body -- the block the case
    now delegates to -- and asserts the same three ids in it, plus the
    focus-restore tokens the acceptance requires. The palette is NOT in the
    ladder: palette.js `_key` is document-level, stops propagation and
    closes itself first (#140), and is pinned by `PaletteTrapTests` above.
    Closing is owned by the ladder alone (#13r): the inspector's old
    window listener fired on the same keydown and took the layer beneath,
    so stacked detail-over-inspector lost both panels to one Esc and focus
    landed on `panels-toggle` instead of the detail invoker. The pin
    therefore also holds the single-owner shape: no Escape listener in
    inspector.js, the metrics exemption lets Esc bubble, the global
    handler exempts Escape from its typing gate, and the passphrase
    capture sites stop propagation (so the exempt global handler cannot
    fire the ladder a second time for the layer beneath). The ladder
    stamps the event it consumed as a final guard.

    The behavioural proof is the Playwright keyboard probe quoted on #13
    and #13r (open each panel -- and the stacked pair -- Esc closes one
    layer, focus restored to that layer's invoker); this pin holds the
    binding shape so a revert to the interior/CityHall/tour-only case, or
    to a second independent Esc site, fails without a browser. The
    stranded-Esc sites are pinned too: the inspector metrics stopper must
    exempt Escape, and both passphrase fields must have a capture-phase
    site (the global handler early-returns on `typing`, so without them
    Esc dies inside the very fields it must close).
    """

    def setUp(self) -> None:
        self.main = read_text(os.path.join(ROOT, "viewer", "js", "main.js"))
        self.inspector = read_text(os.path.join(ROOT, "viewer", "js", "inspector.js"))
        # Extract the Escape ladder the global case delegates to. At base
        # (pre-#13) there is no such function; the empty ladder then fails
        # every assertion below on its own terms rather than on the import.
        i = self.main.find("function closeTopEscapeLayer")
        if i == -1:
            self.ladder = ""
            return
        j = self.main.index("{", i)
        depth = 0
        k = j
        # Brace-balanced, string/comment-blind like derive_self_test's scan is
        # NOT needed here: the function body holds no braces inside strings
        # before its end. Stop at the matching close.
        while k < len(self.main):
            c = self.main[k]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        self.ladder = self.main[i:k + 1]

    def test_escape_ladder_handles_detail_vault_inspector(self):
        for token in ("detail-overlay", "vault", "inspector"):
            self.assertIn(token, self.ladder,
                          f"closeTopEscapeLayer must handle {token} (#13)")
        self.assertIn("case 'Escape':", self.main, "the global Escape case is gone (#13)")
        self.assertIn("closeTopEscapeLayer(event)", self.main,
                      "case 'Escape' must delegate to the ladder (#13r)")
        self.assertIn("__zionEscapeHandled", self.ladder,
                      "the ladder must stamp the event it consumed (#13r)")

    def test_each_layer_restores_focus_to_its_invoker(self):
        # detail-overlay: closeDetailOverlay restores the tracked invoker, and
        # opening moves focus in (the × button), palette/inspector-shaped.
        # #84 routed the restore through the shared dialog stack
        # (`dialogHide(overlay, restore)`), so the literal `restore.focus`
        # now lives in `dialogHide` itself -- asserted below -- rather than
        # in the close body. The contract is unchanged: track the invoker on
        # open, hand focus back on close.
        self.assertIn("context.closeDetailOverlay", self.main,
                      "detail overlay must expose its close path (#13)")
        oi = self.main.index("const closeDetailOverlay")
        self.assertIn("dialogHide(overlay, restore)", self.main[oi:oi + 900],
                      "closeDetailOverlay must restore through the dialog stack (#84)")
        self.assertIn("restore = document.activeElement", self.main[oi:oi + 2000],
                      "detail overlay must track its invoker (#13)")
        self.assertIn("restore.focus", self.main[self.main.index("function dialogHide("):][:1800],
                      "dialogHide must restore focus to the invoker (#84)")
        # vault: KeyU records the invoker; the ladder restores it on close
        # (through dialogHide since #84 -- same helper, same contract).
        self.assertIn("context.vaultRestore = document.activeElement", self.main,
                      "KeyU must record the vault invoker (#13)")
        self.assertIn("dialogHide(document.getElementById('vault'), restore)", self.main,
                      "the vault close must restore focus (#84)")
        # inspector: its hide() wrapper in wireInspectorAccessibility restores.
        self.assertIn("restore.focus", self.main[self.main.index("function wireInspectorAccessibility"):][:1800],
                      "inspector hide must restore focus (#13)")

    def test_stacked_escape_closes_one_layer_at_a_time(self):
        # The §13r defect: inspector.js owned a second, independent window
        # Esc site that fired on the same keydown as the ladder, so a stacked
        # detail-over-inspector lost BOTH panels to one Esc and focus went to
        # `panels-toggle` instead of the detail invoker. The single-owner
        # shape below is what makes one Esc close the topmost layer only:
        # detail Esc restores `#inspector-open-detail`, a second Esc closes
        # the inspector and restores its own invoker.
        self.assertNotIn("window.addEventListener('keydown'",
                         self.inspector,
                         "inspector.js must not own a window Esc listener (#13r)")
        self.assertNotIn("window.addEventListener(\"keydown\"",
                         self.inspector,
                         "inspector.js must not own a window Esc listener (#13r)")
        # The metrics stopper exempts Escape by letting it BUBBLE to the
        # ladder -- it must not stop it and must not hide from here either,
        # or the note field closes the inspector beneath an open overlay.
        mi = self.inspector.index("this.metrics.addEventListener('keydown'")
        handler = self.inspector[mi:mi + 900]
        self.assertIn("event.key === 'Escape'", handler,
                      "metrics keydown must exempt Escape (#13r)")
        self.assertNotIn("this.hide()", handler,
                         "the metrics exemption must bubble to the ladder, not hide here (#13r)")
        # The global handler exempts Escape from its typing gate, or the
        # bubbled note-field Esc dies there (the flipped capture-log check).
        # Window widened #20: the shared-predicate comment above the gate
        # documents the exception table, which pushed the exemption past
        # the old 1200-char slice; the assertion is unchanged.
        gi = self.main.index("window.addEventListener('keydown'")
        gate = self.main[gi:gi + 2500]
        self.assertIn("event.code !== 'Escape'", gate,
                      "the typing gate must exempt Escape (#13r)")
        # The passphrase capture sites stop propagation, or the exempt
        # global handler fires the ladder again for the layer beneath.
        for field in ("vault-passphrase", "detail-passphrase"):
            fi = self.main.index(f"getElementById('{field}').addEventListener('keydown'")
            site = self.main[fi:fi + 500]
            self.assertIn("stopPropagation", site,
                          f"{field} Esc site must stop propagation (#13r)")

    def test_no_stranded_escape_sites(self):
        # The inspector metrics stopper must exempt Escape, or Esc dies inside
        # the note field (the capture-log non-closure this issue flips).
        mi = self.inspector.index("this.metrics.addEventListener('keydown'")
        handler = self.inspector[mi:mi + 900]
        self.assertIn("event.key === 'Escape'", handler,
                      "metrics keydown must exempt Escape (#13)")
        self.assertNotIn("this.hide()", handler,
                         "the metrics exemption no longer hides locally: the ladder owns it (#13r)")
        # Both passphrase fields (INPUTs the global handler early-returns on)
        # must have a capture-phase Escape site that stops propagation.
        for field in ("vault-passphrase", "detail-passphrase"):
            fi = self.main.index(f"getElementById('{field}').addEventListener('keydown'")
            site = self.main[fi:fi + 500]
            self.assertIn("Escape", site, f"{field} must handle Escape (#13)")
            self.assertIn("true", site, f"{field} Escape site must be capture-phase (#13)")
            self.assertIn("stopPropagation", site,
                          f"{field} Escape site must stop propagation (#13r)")


class TouchDragThresholdTests(unittest.TestCase):
    """#22 (IMP-073): a finger drag must look around, not scroll the page, and a
    finger tap must inspect. The pin holds the mechanism the behaviour probe
    relies on: `touch-action: none` in the BASE `#scene` rule (not only under a
    `(pointer: coarse)` media query, which would leave a touch-capable laptop's
    primary pointer unguarded) and a touch-specific drag threshold consulted in
    `pointerup` via `pointerType`. Lives here because the issue prescribes
    `test_architecture.py` and its sibling viewer-source pins
    (`DepthMaterialDisposalTests`, `PaletteTrapTests`) already read `main.js` the
    same way; the behavioural proof is the Playwright probe quoted on #22.
    """

    def setUp(self) -> None:
        self.css = read_text(os.path.join(ROOT, "viewer", "css", "hud.css"))
        self.main = read_text(os.path.join(ROOT, "viewer", "js", "main.js"))

    def _scene_rule_bodies(self):
        """Every `#scene { ... }` block body, with its enclosing `@media` context."""
        bodies = []
        for m in re.finditer(r"#scene\s*\{", self.css):
            start = m.end()
            depth = 1
            i = start
            while i < len(self.css) and depth:
                if self.css[i] == "{":
                    depth += 1
                elif self.css[i] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                i += 1
            bodies.append((self.css[start:i], m.start()))
        return bodies

    def _inside_media(self, pos: int) -> bool:
        """Whether `pos` sits inside an `@media` block (brace-balanced scan)."""
        depth = 0
        i = 0
        while i < pos:
            if self.css.startswith("@media", i):
                brace = self.css.find("{", i)
                if brace == -1 or brace > pos:
                    return False
                depth += 1
                i = brace + 1
                continue
            if self.css[i] == "{":
                depth += 1
            elif self.css[i] == "}":
                depth -= 1
            i += 1
        return depth > 0

    def test_scene_declares_touch_action_none_in_the_base_rule(self):
        bodies = self._scene_rule_bodies()
        self.assertTrue(bodies, "no #scene rule in hud.css")
        base = [(b, p) for b, p in bodies if not self._inside_media(p)
                and re.search(r"touch-action\s*:\s*none", b)]
        self.assertTrue(
            base,
            "#scene must declare `touch-action: none` in the base rule, not only "
            "inside a media query (#22)",
        )

    def test_touch_drag_threshold_is_declared_and_consulted_in_pointerup(self):
        m = re.search(r"const\s+TOUCH_DRAG_THRESHOLD\s*=\s*(\d+)", self.main)
        self.assertIsNotNone(m, "TOUCH_DRAG_THRESHOLD is not declared in main.js (#22)")
        self.assertGreaterEqual(
            int(m.group(1)), 10,
            "TOUCH_DRAG_THRESHOLD must be >= 10px: a fingertip contact patch is "
            "~10-14px, so the 4px mouse bar reads every tap as a drag (#22)",
        )
        up = self.main.index("canvas.addEventListener('pointerup'")
        handler = self.main[up:up + 2500]
        self.assertIn("TOUCH_DRAG_THRESHOLD", handler,
                      "pointerup does not consult TOUCH_DRAG_THRESHOLD (#22)")
        self.assertIn("pointerType", handler,
                      "pointerup does not branch on pointerType (#22)")
        # The mouse path stays the mouse path: DRAG_THRESHOLD is still the
        # non-touch threshold there, so nothing about mouse semantics moved.
        self.assertIn("moved <= DRAG_THRESHOLD", handler.replace(
            "moved <= threshold", "moved <= DRAG_THRESHOLD").replace(
            "moved <= (event.pointerType === 'touch' ? TOUCH_DRAG_THRESHOLD : DRAG_THRESHOLD)",
            "moved <= DRAG_THRESHOLD") if "TOUCH_DRAG_THRESHOLD" in handler else handler,
            "pointerup lost its mouse DRAG_THRESHOLD comparison (#22)")


class CameraKeysIgnoredInControlTests(unittest.TestCase):
    """#20 (IMP-071): a movement key aimed at a HUD control must not fly.

    The issue prescribes this pin shape: the `typing` expression includes
    `'SELECT'` and `'BUTTON'`, and `camera-keys-ignored-in-a-control`
    appears inside `runSelfTest`. The predicate now lives in
    `cameras.js::isTypingTarget` (shared by the global handler in main.js
    and the held-key collectors in cameras.js/collision.js, so the gate
    cannot drift between them), so the pin reads that expression where it
    lives and follows the import in main.js -- a main.js-local copy that
    dropped a tag would fail here exactly as the old inline expression
    did. Escape stays exempt in the global handler (#13) and the palette
    keeps its own document-level handler (#140); both are pinned by their
    own classes above. The behavioural proof is the Playwright real-key
    probe quoted on #20 (SELECT/BUTTON/range + W/arrows, Esc ladder).
    """

    def setUp(self) -> None:
        self.main = read_text(os.path.join(ROOT, "viewer", "js", "main.js"))
        self.cameras = read_text(os.path.join(ROOT, "viewer", "js", "cameras.js"))
        self.collision = read_text(os.path.join(ROOT, "viewer", "js", "collision.js"))

    def _typing_expression(self) -> str:
        # The predicate body: from its declaration to the closing brace of
        # the return. `isTypingTarget` holds no braces inside strings, so a
        # brace-balanced scan from the first `{` is exact here.
        i = self.cameras.find("function isTypingTarget")
        if i == -1:
            return ""
        j = self.cameras.index("{", i)
        depth = 0
        k = j
        while k < len(self.cameras):
            c = self.cameras[k]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        return self.cameras[i:k + 1]

    def test_typing_covers_select_and_button(self):
        expr = self._typing_expression()
        for tag in ("INPUT", "TEXTAREA", "SELECT", "BUTTON"):
            self.assertIn(f"'{tag}'", expr,
                          f"the typing predicate must include '{tag}' (#20)")

    def test_global_handler_and_collectors_gate_on_the_predicate(self):
        self.assertIn("isTypingTarget", self.main,
                      "the global keydown handler must gate on isTypingTarget (#20)")
        gi = self.main.index("window.addEventListener('keydown'")
        gate = self.main[gi:gi + 2500]
        self.assertIn("isTypingTarget(event)", gate,
                      "the global handler must call isTypingTarget(event) (#20)")
        self.assertIn("if (typing)", gate,
                      "the handler must early-return while typing (#20)")
        self.assertIn("event.code !== 'Escape'", gate,
                      "the typing gate must still exempt Escape (#13/#20)")
        # Every held-key collector gates on the same predicate: these sets
        # are what update() integrates, so gating only the discrete handler
        # would still fly the camera from a focused control.
        self.assertIn("isTypingTarget(event)", self.cameras,
                      "the Fly/Top camera collectors must gate on isTypingTarget (#20)")
        self.assertIn("isTypingTarget(event)", self.collision,
                      "the WalkCamera collector must gate on isTypingTarget (#20)")

    def test_camera_keys_step_exists_in_run_self_test(self):
        i = self.main.find("async function runSelfTest")
        body = self.main[i:] if i != -1 else ""
        self.assertIn("camera-keys-ignored-in-a-control", body,
                      "runSelfTest must pin SELECT+W leaves fly/lens unchanged "
                      "as 'camera-keys-ignored-in-a-control' (#20)")

    def test_select_stoppers_do_not_strand_escape(self):
        # The per-select stoppers are subsumed by the gate and stranded
        # Escape (#13-class): no blanket stopPropagation may remain on a
        # SELECT keydown in main.js, or Esc from a picker dies there.
        self.assertNotIn(
            "querySelectorAll('#hud select')",
            self.main,
            "the #hud select stopper must not return: the typing gate "
            "subsumes it and it stranded Escape (#20, cf. #13)",
        )
        # Scoped to SELECT sites, not every blanket stopper in the file:
        # `#guide-health` keeps its own (it is a DIV panel, not a control,
        # and its keys are the panel's own). The guide copy of the lens
        # picker must likewise carry no keydown stopper.
        self.assertNotIn(
            "guide.addEventListener('keydown'",
            self.main,
            "the guide lens SELECT must not regain a keydown stopper: the "
            "typing gate covers it and a stopper strands Escape (#20)",
        )


class ExpanderControlsAndFocusRingsTests(unittest.TestCase):
    """#18 (IMP-069): every expander names its panel; the four named
    controls carry a visible `:focus-visible` ring.

    The issue's line-range prescription (main.js 400-460) is stale at HEAD --
    the builder is `keyRow()` -- so extraction is by function, the same
    brace-balanced scan the class above uses. The minimap toggle must set
    `aria-controls` before `aria-expanded` (its `_applyCollapsed` runs in the
    constructor before `index.html` has been parsed by the reader). The CSS
    pin requires a rule that names each of the four classes with
    `:focus-visible` -- the generic `button:focus-visible` ring alone does
    not satisfy it, because `.chip-dim.active`'s accent fill would swallow
    that ring (the sheet already special-cases that one control).
    """

    def setUp(self) -> None:
        self.main = read_text(os.path.join(ROOT, "viewer", "js", "main.js"))
        self.minimap = read_text(os.path.join(ROOT, "viewer", "js", "minimap.js"))
        self.hud = read_text(os.path.join(ROOT, "viewer", "css", "hud.css"))

    def _builder(self, needle: str) -> str:
        # Brace-balanced, skipping template literals and strings: keyRow's
        # body holds `${...}` interpolations whose braces are not block
        # braces, and a naive count closes the span at the first one.
        i = self.main.find(needle)
        if i == -1:
            return ""
        # The body's opening brace follows the parameter list's closing
        # paren; keyRow destructures its argument, so the first `{` after
        # the needle is the pattern, not the body.
        j = self.main.index("{", self.main.index(")", i))
        src = self.main
        depth = 0
        k = j
        while k < len(src):
            c = src[k]
            if c in ("'", '"'):
                k += 1
                while k < len(src) and src[k] != c:
                    k += 2 if src[k] == "\\" else 1
            elif c == "`":
                k += 1
                while k < len(src) and src[k] != "`":
                    if src[k] == "\\":
                        k += 1
                    elif src[k] == "$" and k + 1 < len(src) and src[k + 1] == "{":
                        inner_depth = 0
                        k += 1
                        while k < len(src):
                            if src[k] == "{":
                                inner_depth += 1
                            elif src[k] == "}":
                                inner_depth -= 1
                                if inner_depth == 0:
                                    break
                            k += 1
                    k += 1
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        return self.main[i:k + 1]

    def test_key_row_sets_controls_alongside_expanded(self):
        body = self._builder("function keyRow(")
        self.assertTrue(body, "keyRow builder not found in main.js (#18)")
        self.assertIn("aria-expanded", body,
                      "the g-name expander must carry aria-expanded (#18)")
        self.assertIn("aria-controls", body,
                      "the g-name expander must set aria-controls alongside "
                      "aria-expanded (#18)")
        # The panel must carry the real id the control points at.
        self.assertRegex(body, r"\.id\s*=",
                         "the .g-more panel must be given a real id (#18)")

    def test_toggle_explain_keeps_controls_in_step(self):
        body = self._builder("function toggleExplain(")
        self.assertTrue(body, "toggleExplain not found in main.js (#18)")
        self.assertIn("aria-expanded", body,
                      "toggleExplain must keep aria-expanded in step (#18)")

    def test_minimap_toggle_sets_controls_before_expanded(self):
        i = self.minimap.find("_applyCollapsed")
        region = self.minimap[i:i + 4000] if i != -1 else ""
        c = region.find("aria-controls")
        e = region.find("aria-expanded")
        self.assertNotEqual(c, -1,
                            "the minimap toggle must set aria-controls (#18)")
        self.assertNotEqual(e, -1,
                            "the minimap toggle must set aria-expanded (#18)")
        self.assertLess(c, e,
                        "aria-controls must be assigned before aria-expanded "
                        "in _applyCollapsed (#18)")

    def test_focus_visible_rules_name_the_four_classes(self):
        for cls in (".minimap-pill", ".chip-dim", ".chip-btn", ".brief-item"):
            self.assertRegex(
                self.hud,
                re.escape(cls) + r"[^{]*:focus-visible\s*\{[^}]*outline",
                f"hud.css must carry a :focus-visible outline rule naming "
                f"{cls} (#18)",
            )

    def test_self_test_pins_expanders(self):
        i = self.main.find("async function runSelfTest")
        body = self.main[i:] if i != -1 else ""
        self.assertIn("expanders-have-controls", body,
                      "runSelfTest must pin that every [aria-expanded] "
                      "controls a real id (#18)")


class ReducedMotionFlightTests(unittest.TestCase):
    """#21 (IMP-072): `prefers-reduced-motion` honoured in every flight, live.

    Extraction follows the #18/#20 pattern: brace-balanced class/method spans
    (skipping strings, comments and template literals) rather than the v1
    issue's line ranges, which drifted -- `CameraFlight` now sits at the end
    of `cameras.js` and `reducedMotion` there was nonexistent at base: at
    f096ffb the camera module held no `reducedMotion` at all, the `main.js`
    reader was a load-once `const`, and `toggleSpin()` flipped blindly.
    """

    def setUp(self) -> None:
        self.cameras = read_text(os.path.join(ROOT, "viewer", "js", "cameras.js"))
        self.main = read_text(os.path.join(ROOT, "viewer", "js", "main.js"))
        self.hud = read_text(os.path.join(ROOT, "viewer", "css", "hud.css"))

    @staticmethod
    def _span(src: str, start: int) -> str:
        # Brace-balanced span from the first `{` at/after `start`.
        j = src.index("{", start)
        depth = 0
        k = j
        while k < len(src):
            c = src[k]
            if c in ("'", '"'):
                k += 1
                while k < len(src) and src[k] != c:
                    k += 2 if src[k] == "\\" else 1
            elif c == "`":
                k += 1
                while k < len(src) and src[k] != "`":
                    if src[k] == "\\":
                        k += 1
                    elif src[k] == "$" and src[k + 1] == "{":
                        inner = 0
                        k += 1
                        while k < len(src):
                            if src[k] == "{":
                                inner += 1
                            elif src[k] == "}":
                                inner -= 1
                                if inner == 0:
                                    break
                            k += 1
                    k += 1
            elif c == "/" and k + 1 < len(src) and src[k + 1] == "*":
                end = src.find("*/", k + 2)
                k = len(src) if end == -1 else end + 2
                continue
            elif c == "/" and k + 1 < len(src) and src[k + 1] == "/":
                end = src.find("\n", k)
                k = len(src) if end == -1 else end
                continue
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        return src[start:k + 1]

    def _class_body(self, name: str) -> str:
        i = self.cameras.find("class %s" % name)
        self.assertNotEqual(i, -1, "%s not found in cameras.js (#21)" % name)
        return self._span(self.cameras, i)

    def _method(self, class_body: str, name: str) -> str:
        i = class_body.find(name + "(")
        self.assertNotEqual(i, -1, "%s not found (#21)" % name)
        return self._span(class_body, i)

    def test_camera_flight_snaps_under_reduced_motion(self):
        body = self._class_body("CameraFlight")
        self.assertIn("reducedMotion", body,
                      "CameraFlight must carry/read reducedMotion (#21)")
        ctor = self._method(body, "constructor")
        self.assertRegex(ctor, r"reducedMotion\s*[:=]",
                         "CameraFlight's constructor must declare the flag (#21)")
        update = self._method(body, "update")
        self.assertIn("reducedMotion", update,
                      "CameraFlight.update must branch on the flag (#21)")
        self.assertIn("toPosition", update,
                      "the snap branch must land on toPosition (#21)")

    def test_top_camera_zoom_by_is_instant_under_reduced_motion(self):
        body = self._class_body("TopCamera")
        zoom = self._method(body, "zoomBy")
        self.assertIn("reducedMotion", zoom,
                      "TopCamera.zoomBy must name the flag (#21)")

    def test_orbit_toggle_spin_refuses_under_reduced_motion(self):
        body = self._class_body("OrbitCamera")
        toggle = self._method(body, "toggleSpin")
        self.assertIn("reducedMotion", toggle,
                      "OrbitCamera.toggleSpin must refuse under reduce (#21)")

    def test_main_observes_reduced_motion_live(self):
        self.assertRegex(self.main, r"let\s+reducedMotion\s*=",
                         "reducedMotion must be a live `let`, not a load-once const (#21)")
        self.assertIn("reducedMotionQuery", self.main,
                      "the MediaQueryList must be kept as reducedMotionQuery (#21)")
        self.assertRegex(
            self.main,
            r"reducedMotionQuery\.addEventListener\(\s*['\"]change['\"]",
            "main.js must attach a MediaQueryList 'change' listener (#21)",
        )
        i = self.main.find("reducedMotionQuery.addEventListener('change'")
        region = self.main[i:i + 3500] if i != -1 else ""
        self.assertIn("spinning = false", region,
                      "turning reduce on mid-session must stop a running spin (#21)")
        self.assertIn("tour.pause()", region,
                      "turning reduce on mid-session must pause the tour (#21)")

    def test_main_threads_the_live_flag_to_every_camera(self):
        self.assertIn("flight.reducedMotion = reducedMotion", self.main,
                      "the live flag must reach CameraFlight (#21)")
        self.assertIn("top.reducedMotion = reducedMotion", self.main,
                      "the live flag must reach TopCamera (#21)")
        self.assertIn("orbit.reducedMotion = reducedMotion", self.main,
                      "the live flag must reach OrbitCamera (#21)")

    def test_css_blanket_reduce_block_still_covers_panels(self):
        # Already true at base; pinned so a future stylesheet edit cannot
        # silently drop panel motion back in (transition of .g-switch,
        # #loading fade, spinner, tour progress bar).
        i = self.hud.find("@media (prefers-reduced-motion: reduce)")
        self.assertNotEqual(i, -1, "hud.css must carry the reduce block (#21)")
        block = self.hud[i:i + 1200]
        self.assertIn("animation-duration: 0.001ms", block,
                      "the blanket rule must neutralise animations (#21)")
        self.assertIn("transition-duration: 0.001ms", block,
                      "the blanket rule must neutralise transitions (#21)")


class LegendContrastTests(unittest.TestCase):
    """#19 (IMP-070): the legend's off/disabled text, the badge size, the
    dim accent and the subtitle backing, each asserted as a computed WCAG
    contrast ratio -- not by eyeballing a hex.

    Surfaces measured (every consumer's actual background, worst case):
    --panel-solid (#0b1220); the translucent --panel (rgba(10,14,24,0.95))
    composited over a white facade (the panels sit on the lit city, per the
    root comment); the guide hover/open amber washes over that; and for
    --accent-dim the chip track (rgba(148,163,184,0.18) over panel-solid),
    the palette input and tour-pause backgrounds. The prescription's own
    asserts (badge >=10px, old off colour gone, disabled opacity string,
    subtitle `background:`) are kept, and the ratios are computed from the
    hexes parsed out of the sheet so a future hex edit is judged by its
    measured contrast, not by whether the old string survived.

    The tour-pause surfaces are the composited stack, not a single wash:
    the button's `rgba(148,163,184,0.12)` fill, then `#tour`'s
    `rgba(8,11,19,0.9)`, then the scene. WCAG 1.4.11 measures a boundary
    against BOTH adjacent colours -- inside (the button's own fill over
    #tour over the scene) and outside (#tour over the scene) -- and the
    scene is built at both extremes (white, black). Alpha compositing is
    associative, so each side is one composited surface; the inside-over-
    white side is the brightest and therefore the binding one. Alphas are
    parsed from hud.css where the rule names them (#tour, #tour-pause) so
    a future alpha edit is judged against the stack it actually creates;
    the surfaces the sheet does not name a variable for keep their
    literals, cited in the block they came from.
    """

    def setUp(self) -> None:
        self.hud = read_text(os.path.join(ROOT, "viewer", "css", "hud.css"))

    @staticmethod
    def _hex(h: str) -> tuple:
        h = h.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

    @staticmethod
    def _lum(rgb) -> float:
        def f(c: float) -> float:
            c = c / 255.0
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        r, g, b = rgb
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)

    def _ratio(self, fg, bg) -> float:
        a, b = self._lum(fg), self._lum(bg)
        return (max(a, b) + 0.05) / (min(a, b) + 0.05)

    @staticmethod
    def _comp(fg, bg, a: float):
        return tuple(fg[i] * a + bg[i] * (1 - a) for i in range(3))

    def _prop(self, name: str) -> str:
        m = re.search(re.escape(name) + r"\s*:\s*(#[0-9a-fA-F]{6})\s*;", self.hud)
        self.assertIsNotNone(m, f"{name} must be declared as a hex in hud.css (#19)")
        return m.group(1)

    def _block(self, selector: str) -> str:
        m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", self.hud)
        self.assertIsNotNone(m, f"{selector} block must exist in hud.css (#19)")
        return m.group(1)

    _RGBA_RE = re.compile(
        r"rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([0-9.]+)\s*\)")

    def _rgba(self, block: str, prop: str):
        """(rgb, alpha) of `prop: rgba(...)` in a block -- the alphas the
        sheet actually declares, so the tour stack is measured as written."""
        m = re.search(re.escape(prop) + r"\s*:\s*" + self._RGBA_RE.pattern, block)
        self.assertIsNotNone(m, f"{prop}: rgba(...) must be declared (#19)")
        return tuple(int(m.group(i)) for i in (1, 2, 3)), float(m.group(4))

    def _tour_stack_surfaces(self):
        """#tour-pause's border against both adjacent colours, both scene
        extremes: inside = button fill over #tour over scene, outside =
        #tour over scene. Alphas parsed from the two rules."""
        tour_rgb, tour_a = self._rgba(self._block("#tour"), "background")
        btn_rgb, btn_a = self._rgba(self._block("#tour-pause"), "background")
        out = {}
        for scene_name, scene in (("white", (255, 255, 255)),
                                  ("black", (0, 0, 0))):
            tour = self._comp(tour_rgb, scene, tour_a)
            out[f"tour-pause border inside, {scene_name} scene"] = (
                self._comp(btn_rgb, tour, btn_a))
            out[f"tour-pause border outside, {scene_name} scene"] = tour
        return out

    def test_badge_is_at_least_10px(self):
        block = self._block(".g-badge")
        m = re.search(r"font-size\s*:\s*([0-9.]+)px", block)
        self.assertIsNotNone(m, ".g-badge must declare a font-size (#19)")
        self.assertGreaterEqual(float(m.group(1)), 10.0,
                                ".g-badge font-size must be at least 10px (#19)")

    def test_off_text_reaches_4_5_on_panel_solid_and_panel(self):
        # The issue's text pin: the old declaration is gone.
        self.assertNotRegex(
            self.hud,
            r"\.key-row\.off[^{]*\{[^}]*#64748b",
            "the old .key-row.off #64748b declaration must be gone (#19)",
        )
        block = self._block(".key-row.off .g-name, .key-row.off .g-short")
        m = re.search(r"color\s*:\s*(#[0-9a-fA-F]{6})", block)
        self.assertIsNotNone(m, ".key-row.off must declare a text colour (#19)")
        fg = self._hex(m.group(1))
        solid = self._hex(self._prop("--panel-solid"))
        white = (255, 255, 255)
        panel_over_white = self._comp((10, 14, 24), white, 0.95)
        hover = self._comp((255, 179, 71), panel_over_white, 0.07)
        opened = self._comp((255, 179, 71), panel_over_white, 0.09)
        for label, bg in (("--panel-solid", solid),
                          ("translucent panel over white", panel_over_white),
                          ("guide hover wash", hover),
                          ("guide open wash", opened)):
            self.assertGreaterEqual(
                self._ratio(fg, bg), 4.5,
                f".key-row.off text must reach 4.5:1 on {label} (#19)",
            )

    def test_disabled_opacity_at_least_0_85(self):
        block = self._block(".key-row.disabled")
        m = re.search(r"opacity\s*:\s*([0-9.]+)", block)
        self.assertIsNotNone(m, ".key-row.disabled must declare opacity (#19)")
        self.assertGreaterEqual(float(m.group(1)), 0.85,
                                ".key-row.disabled opacity must be at least 0.85 (#19)")
        # The computed consequence: --ink-dim text at that opacity over
        # --panel-solid still clears 4.5:1 (at 0.66 it composited to ~4.50:1
        # on solid and ~4.35:1 on the translucent panel).
        ink_dim = self._hex(self._prop("--ink-dim"))
        solid = self._hex(self._prop("--panel-solid"))
        effective = self._comp(ink_dim, solid, float(m.group(1)))
        self.assertGreaterEqual(
            self._ratio(effective, solid), 4.5,
            "--ink-dim at the disabled opacity must stay at 4.5:1 on --panel-solid (#19)",
        )

    def test_accent_dim_reaches_3_on_every_surface(self):
        fg = self._hex(self._prop("--accent-dim"))
        solid = self._hex(self._prop("--panel-solid"))
        white = (255, 255, 255)
        panel_over_white = self._comp((10, 14, 24), white, 0.95)
        surfaces = {
            "--panel-solid": solid,
            "translucent panel over white": panel_over_white,
            "tooltip (0.93) over white": self._comp((8, 11, 19), white, 0.93),
            "prompt (0.92) over white": self._comp((8, 11, 19), white, 0.92),
            "chip track over panel-solid": self._comp((148, 163, 184), solid, 0.18),
            "palette input over panel": self._comp((148, 163, 184), panel_over_white, 0.08),
            "guide hover wash": self._comp((255, 179, 71), panel_over_white, 0.07),
            "guide open wash": self._comp((255, 179, 71), panel_over_white, 0.09),
        }
        # `.g-more` (border-left plus its own 0.03 white wash) inside the
        # guide rows it appears in: plain, hovered and opened -- the row
        # washes are its actual backgrounds, not the panel alone.
        hover = self._comp((255, 179, 71), panel_over_white, 0.07)
        opened = self._comp((255, 179, 71), panel_over_white, 0.09)
        surfaces["g-more in hover row"] = self._comp((255, 255, 255), hover, 0.03)
        surfaces["g-more in open row"] = self._comp((255, 255, 255), opened, 0.03)
        surfaces["g-more plain"] = self._comp((255, 255, 255), panel_over_white, 0.03)
        # The composited tour stack (#19 retry): the attempt-1 value
        # #9a7034 cleared every surface above but read 2.871:1 on the
        # inside-over-white side, because the attempt-1 test stacked the
        # button fill directly over --panel and skipped the #tour layer.
        surfaces.update(self._tour_stack_surfaces())
        for label, bg in surfaces.items():
            self.assertGreaterEqual(
                self._ratio(fg, bg), 3.0,
                f"--accent-dim must reach 3:1 on {label} (#19)",
            )
        # The binding side carries margin, not a rounding-edge pass: the
        # inside-over-white composite is the brightest surface #tour-pause
        # can sit on, and the walk that clears it was required to land at
        # >= 3.05 there, so a future one-step darkening that still clears
        # 3:1 everywhere else fails here first.
        inside_white = surfaces["tour-pause border inside, white scene"]
        self.assertGreaterEqual(
            self._ratio(fg, inside_white), 3.05,
            "--accent-dim must clear 3.05:1 on the binding tour-pause "
            "inside-over-white composite (#19 retry)",
        )

    def test_accent_dim_tour_stack_both_sides_both_scenes(self):
        # The stack, isolated: #9a7034 (attempt 1) failed the inside-over-
        # white side at 2.871:1 while passing outside (3.530); every side
        # at both scene extremes must clear 3:1, and the white-scene inside
        # (brightest, hence binding) must clear 3.05:1.
        fg = self._hex(self._prop("--accent-dim"))
        for label, bg in self._tour_stack_surfaces().items():
            self.assertGreaterEqual(
                self._ratio(fg, bg), 3.0,
                f"--accent-dim must reach 3:1 on {label} (#19 retry)",
            )

    def test_subtitle_has_backing_and_text_clears_it(self):
        block = self._block("#city-subtitle")
        self.assertIn("background:", block,
                      "#city-subtitle must carry its own backing surface (#19)")
        self.assertIn("var(--panel-solid)", block,
                      "#city-subtitle backing must be the panel surface (#19)")
        # The 11.5px text is --ink-dim; on the backing it must clear 4.5:1,
        # where directly over a white facade it was 2.094:1.
        ink_dim = self._hex(self._prop("--ink-dim"))
        solid = self._hex(self._prop("--panel-solid"))
        self.assertGreaterEqual(
            self._ratio(ink_dim, solid), 4.5,
            "#city-subtitle text (--ink-dim) must reach 4.5:1 on its backing (#19)",
        )


class FooterKeyboardReferenceTests(unittest.TestCase):
    """#23 (IMP-074): the footer keyboard list is reference, not chrome, and on
    a phone it used to cost ~140px of an 844px viewport before any city showed.

    The pin holds the HTML/CSS half of the acceptance (the Playwright half is
    the 390x844 footer measurement quoted on #23): `index.html` carries a
    `<details class="keys-block">` with a `<summary>` that names itself and
    carries the live binding count -- derived from the rendered `<span>`
    entries, never hardcoded -- and the `@media (max-width: 900px)` block in
    `hud.css` collapses the block by default while desktop CSS keeps the list
    always expanded (hiding the summary) so the desktop footer is unchanged.
    The inner `.keys` div is kept verbatim: `tests/test_docs.py` pins the
    footer `<kbd>` set through it, and breaking that pin to satisfy this one
    would trade one gate for another.
    """

    def setUp(self) -> None:
        self.html = read_text(os.path.join(ROOT, "viewer", "index.html"))
        self.css = read_text(os.path.join(ROOT, "viewer", "css", "hud.css"))
        self.main = read_text(os.path.join(ROOT, "viewer", "js", "main.js"))

    def _details_block(self) -> str:
        m = re.search(r'<details class="keys-block"[^>]*>(.*?)</details>',
                      self.html, re.S)
        return m.group(1) if m else ""

    def _narrow_media_block(self) -> str:
        """The `@media (max-width: 900px)` block body, brace-balanced."""
        m = re.search(r"@media \(max-width: 900px\)\s*\{", self.css)
        if not m:
            return ""
        depth = 1
        i = start = m.end()
        while i < len(self.css) and depth:
            if self.css[i] == "{":
                depth += 1
            elif self.css[i] == "}":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        return self.css[start:i]

    def test_keys_block_is_a_details_with_a_named_counted_summary(self):
        block = self._details_block()
        self.assertTrue(block,
                        'viewer/index.html must carry <details class="keys-block"> (#23)')
        summary = re.search(r"<summary>(.*?)</summary>", block, re.S)
        self.assertIsNotNone(summary,
                             "the keys-block details must carry a <summary> (#23)")
        text = re.sub(r"<[^>]+>", " ", summary.group(1))
        text = re.sub(r"\s+", " ", text).strip().lower()
        self.assertIn("keyboard", text,
                      "the summary must name itself (keyboard reference) (#23)")
        # The count is derived from the rendered entries, not typed: it must
        # equal the number of <span> rows the block actually renders.
        entries = len(re.findall(r"<span>", block))
        self.assertGreater(entries, 0,
                           "the keys block renders no entries; the count has nothing to count (#23)")
        self.assertIn(str(entries), text,
                      "the summary must show the live entry count (%d) (#23)" % entries)

    def test_narrow_viewport_collapses_the_keys_block_by_default(self):
        block = self._narrow_media_block()
        self.assertTrue(block, "hud.css lost its @media (max-width: 900px) block (#23)")
        self.assertRegex(
            block,
            r"(?:\.keys-block:not\(\[open\]\)|details\.keys-block:not\(\[open\]\)|\.keys-block\s*\{[^}]*display\s*:\s*none)",
            "the narrow-viewport block must collapse .keys-block by default (#23)",
        )

    def test_desktop_renders_expanded_and_hides_the_summary(self):
        # Desktop rendering is unchanged: the details ships `open`, the
        # summary is hidden outside the narrow media block, and main.js
        # re-syncs the open state to the 900px breakpoint. A closed
        # `<details>` contributes 0x0 to its parent whatever is declared on
        # `.keys` (measured: `.keys` 832px tall/0 wide inside a 46px footer,
        # painting nothing; with `open` the desktop footer is 88px with a
        # 1226x34 list, byte-identical boxes to the pre-details footer) --
        # so the open state, not CSS on `.keys`, is what preserves desktop.
        self.assertRegex(self.html,
                         r'<details class="keys-block" open>',
                         "the keys-block details must ship open so desktop "
                         "renders expanded by default (#23)")
        self.assertRegex(self.css,
                         r"\.keys-block\s*>\s*summary\s*\{[^}]*display\s*:\s*none",
                         "desktop CSS must hide the keys-block summary (#23)")
        self.assertRegex(self.css,
                         r"\.keys-block\s*>\s*\.keys\s*\{[^}]*display\s*:\s*(?:flex|block)",
                         "desktop CSS must show the keys list (#23)")
        self.assertRegex(self.css,
                         r"(?<![\w-])\.keys-block\s*\{[^}]*display\s*:\s*contents",
                         "desktop CSS must remove the details box from layout "
                         "so the footer sizes from .keys (#23)")
        self.assertIn("matchMedia('(max-width: 900px)')", self.main,
                      "main.js must sync the keys-block open state to the "
                      "900px breakpoint (#23)")
        self.assertIn("keysBlock.open", self.main,
                      "main.js must drive the keys-block open state (#23)")

    def test_summary_remains_focusable(self):
        self.assertRegex(self.css, r"summary\s*:focus-visible",
                         "the summary must keep a visible focus ring (#23)")


class MainLandmarkAndHeadingOrderTests(unittest.TestCase):
    """#141: axe-core reported `landmark-one-main` + `region` x2 on first load
    and `heading-order` with the inspector open, at 1280 and 390 alike.

    The behavioural proof is the axe run quoted on #141 (axe 4.14.1, default
    rules, Playwright at 1280x900 / 390x844, inspector opened by verify_city's
    state-06 method): 3 violations on first load, 4 with the inspector open,
    0 after. This pin holds the three structural facts that run proved, in
    the file's established source-pin style (see TouchDragThresholdTests /
    FooterKeyboardReferenceTests): a Python test cannot run axe, but it can
    stop the next edit from silently deleting the landmark or re-skipping
    the heading level, which is the only way this violation comes back
    without anyone touching the accessibility tree on purpose.
    """

    def setUp(self) -> None:
        self.html = read_text(os.path.join(ROOT, "viewer", "index.html"))
        self.css = read_text(os.path.join(ROOT, "viewer", "css", "hud.css"))
        self.main = read_text(os.path.join(ROOT, "viewer", "js", "main.js"))
        self.inspector = read_text(os.path.join(ROOT, "viewer", "js", "inspector.js"))

    def test_exactly_one_main_wraps_scene_and_its_description(self):
        # Comments stripped first: the comment above the landmark names
        # `<main>` in prose, and prose is not a landmark.
        html = re.sub(r"<!--.*?-->", "", self.html, flags=re.S)
        mains = re.findall(r"<main\b", html)
        self.assertEqual(len(mains), 1,
                         "index.html must carry exactly one <main> landmark (#141)")
        m = re.search(r"<main\b[^>]*>(.*?)</main>", html, re.S)
        self.assertIsNotNone(m, "the <main> must be closed (#141)")
        body = m.group(1)
        self.assertIn('id="scene"', body,
                      "the <main> must wrap #scene (#141)")
        self.assertIn('id="scene-description"', body,
                      "the <main> must wrap #scene-description: with the canvas "
                      "it was the second region node (#141)")

    def test_canvas_keeps_its_screen_reader_name(self):
        # Acceptance 2: the canvas keeps role="img" + its descriptions; the
        # landmark fix must not rename it. ids/selectors are unchanged.
        m = re.search(r'<canvas id="scene"[^>]*>', self.html)
        self.assertIsNotNone(m, "the canvas must keep id=scene (#141)")
        tag = m.group(0)
        self.assertIn('role="img"', tag, "the canvas must keep role=img (#141)")
        self.assertRegex(tag, r'aria-label="[^"]+"',
                         "the canvas must keep its aria-label (#141)")
        self.assertIn("scene-description", tag,
                      "the canvas must keep its aria-describedby (#141)")

    def test_scene_main_takes_no_layout_space(self):
        self.assertRegex(self.css, r"#scene-main\s*\{[^}]*display\s*:\s*contents",
                         "#scene-main must be display:contents so the "
                         "full-viewport canvas does not push past the fold (#141)")

    def test_relationship_key_heading_cannot_skip_a_level(self):
        # Directly under #inspector-title (h2): h4 skipped to h2->h4.
        # Scoped to the function body: the file's own comments name the old
        # `createElement('h4')` when explaining why it changed.
        start = self.main.index("function renderRelationshipKey()")
        nxt = self.main.find("\nfunction ", start + 10)
        body = self.main[start:nxt if nxt > 0 else start + 4000]
        self.assertNotIn("createElement('h4')", body,
                         "renderRelationshipKey must not emit h4 under the "
                         "h2 inspector title (#141)")
        self.assertIn("createElement('h3')", body,
                      "renderRelationshipKey must emit h3 (#141)")
        # The visual size followed the tag rename, not the other way round:
        # hud.css sizes `#relationship-key h3` and no h4 rule remains.
        self.assertRegex(self.css, r"#relationship-key h3\s*\{",
                         "hud.css must size the h3 relationship heading (#141)")
        self.assertNotRegex(self.css, r"#relationship-key h4",
                            "no stale #relationship-key h4 rule may remain (#141)")

    def test_text_digest_headings_never_exceed_h3_then_h4(self):
        start = self.inspector.index("export function buildTextDigest")
        end = self.inspector.index("\nconst SIGNAL_NAMES", start)
        seg = self.inspector[start:end]
        levels = [int(n) for n in re.findall(r"el\('h([1-6])'", seg)]
        self.assertTrue(levels, "the digest must still emit headings (#141)")
        self.assertEqual(levels[0], 3,
                         "the digest title must be h3, under the host "
                         "document's h1/h2 (#141)")
        self.assertLessEqual(max(levels), 4,
                             "digest subsections must be h4, never deeper (#141)")


class CameraModeAnnouncementTests(unittest.TestCase):
    """IMP-076 (#30): a mode change must reach the screen reader.

    `setMode` used to move the camera between fly/walk/orbit/plan/interior
    without writing to `#hud-live` or touching `#scene`'s static aria-label,
    so a screen-reader reader heard "seen from the camera" while the viewer
    silently changed mode. The pin holds the wiring in the file's established
    source-pin style: `setMode` calls the shared announce helper, the helper
    writes both the live region and the canvas label, the two paths that
    bypass `setMode` (`enterInterior`/`exitInterior`) announce too, selection
    changes keep the canvas label current without re-announcing, and the
    `role="img"` + `aria-describedby` chain in `index.html` is untouched.
    Behavioural proof is the Playwright drive quoted on #30.
    """

    def setUp(self) -> None:
        self.html = read_text(os.path.join(ROOT, "viewer", "index.html"))
        self.main = read_text(os.path.join(ROOT, "viewer", "js", "main.js"))

    def _function_body(self, signature):
        start = self.main.index(signature)
        nxt = self.main.find("\nfunction ", start + 10)
        return self.main[start:nxt if nxt > 0 else start + 4000]

    def test_setmode_announces_through_the_shared_helper(self):
        body = self._function_body("function setMode(mode)")
        self.assertIn("announceCameraMode(", body,
                      "setMode must announce every mode change (#30)")

    def test_helper_writes_live_region_and_scene_label(self):
        start = self.main.index("function announceCameraMode")
        end = self.main.index("function setMode(mode)", start)
        helper = self.main[start:end]
        self.assertIn("getElementById('hud-live')", helper,
                      "the mode announcement must land in #hud-live (#30)")
        self.assertIn("getElementById('scene')", helper,
                      "the scene label must be rewritten with the mode (#30)")
        self.assertIn("setAttribute('aria-label'", helper,
                      "the canvas aria-label must name the mode (#30)")
        self.assertIn("lastAnnouncedCameraText", helper,
                      "an identical re-set must not re-announce (#30)")

    def test_interior_paths_that_bypass_setmode_also_announce(self):
        # enterInterior/exitInterior write state.mode directly; they are the
        # mode transitions setMode never sees, so both must announce.
        for signature in ("async function enterInterior(building)",
                          "function exitInterior()"):
            body = self._function_body(signature)
            self.assertIn("announceCameraMode(", body,
                          f"{signature} must announce its mode change (#30)")

    def test_selection_change_refreshes_the_label_silently(self):
        body = self._function_body("async function updateSelection(selection)")
        self.assertIn("announceLive: false", body,
                      "a selection change keeps the canvas label current "
                      "without speaking over the inspector announcement (#30)")

    def test_tour_start_stop_pause_are_announced(self):
        # The tour is a camera mode setMode never sets: main wraps its
        # methods at construction so start/stop/pause announce.
        for wrapped in ("context.tour.start =", "context.tour.stopTour =",
                        "context.tour.pause =", "context.tour.resume ="):
            self.assertIn(wrapped, self.main,
                          f"the tour wrapper for {wrapped} is missing (#30)")

    def test_scene_label_wiring_is_preserved(self):
        m = re.search(r'<canvas id="scene"[^>]*>', self.html)
        self.assertIsNotNone(m, "the canvas must keep id=scene (#30)")
        tag = m.group(0)
        self.assertIn('role="img"', tag, "the canvas must keep role=img (#30)")
        self.assertIn('aria-describedby="scene-description city-subtitle"', tag,
                      "the describedby chain must stay intact (#30)")
        live = re.search(r'<div id="hud-live"[^>]*>', self.html)
        self.assertIsNotNone(live, "#hud-live must exist (#30)")
        self.assertIn('aria-live="polite"', live.group(0),
                      "#hud-live must stay a polite live region (#30)")


class NonColourCueTests(unittest.TestCase):
    """IMP-077 (#46): a switch's off state and a lens band must read without colour.

    Acceptance: `.g-switch[aria-checked="false"]` draws a visible horizontal
    bar via `::before` at a >=20px-tall, >=34px-wide target with a 14px knob,
    and `.chip` carries a `data-pattern` (dot/bar/cross, >=3 selectors) that
    `main.js` sets from the lens band index — including the guide copy, which
    is a clone of the Filter key, so the patterns ride the clone. Patterns are
    keyed off the chip's own inline background (the lens colour): the overlay
    uses `currentColor`-independent fixed ink via a `rgba` wash, never a new
    hex, so `lensColour`/`MAP_STYLE` stay the only colour owners (CLAUDE.md).
    """

    def setUp(self) -> None:
        self.css = read_text(os.path.join(ROOT, "viewer", "css", "hud.css"))
        self.main = read_text(os.path.join(ROOT, "viewer", "js", "main.js"))

    def _rule(self, selector):
        m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", self.css)
        self.assertIsNotNone(m, f"hud.css must carry a {selector} rule (#46)")
        return m.group(1)

    def test_off_switch_draws_a_bar(self):
        body = self._rule('.g-switch[aria-checked="false"]::before')
        self.assertRegex(body, r'content\s*:\s*""',
                         "the off bar must be drawn (#46)")
        self.assertRegex(body, r"(width|height)\s*:\s*\d+px",
                         "the off bar needs a real size, not a 0px hairline (#46)")

    def test_switch_is_a_bigger_target_with_a_14px_knob(self):
        body = self._rule(".g-switch")
        self.assertIn("height: 20px", body,
                      ".g-switch must be 20px tall (#46)")
        self.assertIn("width: 34px", body,
                      ".g-switch must be 34px wide (#46)")
        knob = self._rule(".g-switch::after")
        self.assertIn("width: 14px", knob, "the knob must be 14px wide (#46)")
        self.assertIn("height: 14px", knob, "the knob must be 14px tall (#46)")

    def test_three_chip_patterns_are_defined(self):
        for name in ("dot", "bar", "cross"):
            self.assertRegex(self.css, r"\.chip\[data-pattern=\"" + name + r"\"\]",
                             f".chip[data-pattern=\"{name}\"] must exist (#46)")
        self.assertGreaterEqual(
            len(re.findall(r"\.chip\[data-pattern=", self.css)), 3,
            "at least three pattern selectors (#46)")

    def test_main_writes_data_pattern_from_the_band_index(self):
        self.assertRegex(self.main, r"dataset\.pattern\s*=",
                         "main.js must write a data-pattern value (#46)")
        self.assertRegex(self.main, r"lensPatternFor\s*\(",
                         "the pattern must come from the lens band index (#46)")
        body_start = self.main.index("function renderLensKey()")
        body = self.main[body_start:self.main.index("\nfunction ", body_start + 10)]
        self.assertIn("lensPatternFor(", body,
                      "renderLensKey must pattern its band chips (#46)")

    def test_pattern_paints_over_the_inline_fill(self):
        """The PAINTING contract (retry of #46, verifier F1): the pattern must
        actually composite, not merely exist as a selector.

        `renderLensKey` writes the lens fill as an inline `background`
        SHORTHAND (`chip.style.background = lensBandSwatch(band)` — a flat
        colour for a band, a `linear-gradient` for a ramp). CSS resets every
        unspecified background layer when the shorthand applies, so a
        stylesheet `background-image` on `.chip[data-pattern=…]` is wiped
        by the inline shorthand and never paints: all three heat bands
        computed to the single inline gradient, pixel-identical (F1).
        The fix paints the hatch on the chip's `::after` overlay, which no
        inline fill can reset, and the pin holds the contract structurally:

        - each pattern selector must target `::after` (the overlay), not the
          element's own `background-image` (the clobbered layer);
        - that `::after` must be a positioned, in-flow-free overlay inside
          the 12px box (`content`, `position: absolute`, `inset: 0`) with a
          real `background-image` gradient — a selector that paints nothing
          fails here exactly as it failed in the browser;
        - `pointer-events: none`, so the overlay can never swallow a click
          meant for the chip (chips are click targets in the guide);
        - `.chip` must establish the containing block (`position: relative`),
          or an absolutely-positioned `::after` escapes the 12px box.

        Fails on the attempt-1 tree (patterns on the element background,
        clobbered by the inline shorthand) and passes on the overlay fix.
        """
        whole = self.css
        for name in ("dot", "bar", "cross"):
            sel = f'.chip[data-pattern="{name}"]::after'
            self.assertRegex(whole, re.escape(sel) + r"\s*\{",
                             f"{sel} must carry the pattern (#46, F1)")
            body = re.search(re.escape(sel) + r"\s*\{([^}]*)\}", whole).group(1)
            self.assertRegex(body, r"background-image\s*:",
                             f"{sel} must paint a background-image gradient (#46, F1)")
            self.assertRegex(body, r"(radial-gradient|repeating-linear-gradient)\s*\(",
                             f"{sel} must hatch with a gradient (#46, F1)")
        overlay = re.search(r"\.chip::after\s*\{([^}]*)\}", whole)
        self.assertIsNotNone(overlay, ".chip::after overlay rule must exist (#46, F1)")
        ob = overlay.group(1)
        self.assertRegex(ob, r'content\s*:\s*""',
                         "the chip overlay must be generated content (#46, F1)")
        self.assertRegex(ob, r"position\s*:\s*absolute",
                         "the chip overlay must be positioned inside the chip (#46, F1)")
        self.assertRegex(ob, r"inset\s*:\s*0",
                         "the chip overlay must cover the whole chip (#46, F1)")
        self.assertRegex(ob, r"pointer-events\s*:\s*none",
                         "the chip overlay must not swallow clicks (#46, F1)")
        chip_m = re.search(r"(^|\n)\.chip\s*\{([^}]*)\}", whole)
        self.assertIsNotNone(chip_m, ".chip rule must exist (#46, F1)")
        chip = chip_m.group(2)
        self.assertRegex(chip, r"position\s*:\s*relative",
                         ".chip must contain its ::after overlay (#46, F1)")
        # The three pattern selectors must not regress to painting on the
        # element's own clobbered background-image layer.
        for name in ("dot", "bar", "cross"):
            self.assertNotRegex(
                whole,
                re.escape(f'.chip[data-pattern="{name}"]') + r"(?!::after)\s*\{[^}]*background-image",
                f'.chip[data-pattern="{name}"] must not paint on the element '
                "background the inline shorthand resets (#46, F1)")

    def test_switch_row_height_is_absorbed(self):
        """F2 (retry): the 34x20 switch must fit the guide row's base height
        (40.44px at 1280 and 390, measured), not grow it by 4.4px.

        `.key-row` is `padding: 4px 2px` with a 12px name line and a 14px
        badge-line; a 20px switch in that row's first cell made the row
        44.84px. The fix absorbs the switch into the row's ordinary padding
        for switch rows only (`.key-row:has(> .g-switch)`), so a switch row
        keeps the base row height while badge rows keep theirs. The pin
        holds both halves: the absorption rule exists with the measured
        numbers, and `.key-row`'s own padding is untouched (badge rows
        unchanged). Fails on the attempt-1 tree, which grew switch rows.
        """
        key_row = self._rule(".key-row")
        self.assertIn("padding: 4px 2px", key_row,
                      "badge rows must keep the base padding (#46, F2)")
        m = re.search(r"\.key-row:has\(>\s*\.g-switch\)\s*\{([^}]*)\}", self.css)
        self.assertIsNotNone(
            m, "switch rows must absorb the 20px switch into the row (#46, F2)")
        body = m.group(1)
        self.assertIn("padding: 1.8px 2px", body,
                      "a switch row trades 2.2px of vertical padding for the "
                      "switch height, keeping the base row height (#46, F2)")


class ZeroMatchInspectorTests(unittest.TestCase):
    """IMP-078 (#47): a filter that matches nothing must close the inspector.

    The issue's verification prescribes these pins: `applyActiveFilter`'s
    body calls `inspector.hide()` on the empty branch, and the non-empty
    branch still calls `showBuilding`/`showDistrict`. The second half does
    not describe this tree -- `applyActiveFilter` never re-shows an
    inspector on any branch; `showBuilding`/`showDistrict` live in
    `updateSelection`, reached through `inspector.onSelect`. So the pin
    asserts what holds instead, from the same body: the hide is guarded by
    the zero count (a selection inside a non-empty result keeps its
    panel), the summary names the dropped selection, and `updateSelection`
    still wires its show path. A region selection is outside the body's
    scope ("a building/district"), so the guard names building and district
    only.
    """

    def setUp(self) -> None:
        self.main = read_text(os.path.join(ROOT, "viewer", "js", "main.js"))
        self.body = _js_function(self.main, "applyActiveFilter")

    def test_zero_matches_hide_the_inspector(self):
        self.assertIn("inspector.hide()",
                      re.sub(r"//[^\n]*|/\*.*?\*/|`[^`]*`|'[^']*'|\"[^\"]*\"",
                             "", self.body, flags=re.DOTALL),
                      "applyActiveFilter never calls inspector.hide() (#47)")

    def test_the_hide_is_guarded_by_the_zero_count(self):
        self.assertRegex(self.body, r"result\.count\s*===\s*0",
                         "the zero-match guard is missing (#47)")
        hide_at = self.body.index("inspector.hide()")
        guard_at = self.body.index("result.count === 0")
        self.assertLess(guard_at, hide_at,
                        "hide() runs before its zero guard (#47)")

    def test_the_summary_names_the_dropped_selection(self):
        self.assertIn("currentSelectionName()", self.body,
                      "the dropped selection is never named (#47)")
        self.assertRegex(self.body, r"is no longer in the result set",
                         "the summary never says the selection left the set (#47)")

    def test_the_hide_covers_buildings_and_districts_only(self):
        self.assertRegex(self.body, r"selected\.kind\s*===\s*'building'",
                         "a dropped building is not closed (#47)")
        self.assertRegex(self.body, r"selected\.kind\s*===\s*'district'",
                         "a dropped district is not closed (#47)")
        self.assertNotRegex(self.body, r"selected\.kind\s*===\s*'region'",
                            "a region is outside the body's scope; closing "
                            "it would move beyond #47")

    def test_the_nonempty_path_still_shows_selections(self):
        """The issue's second pin, in the shape this tree actually has:
        `applyActiveFilter` never re-opens a panel on any branch, but
        `updateSelection` still wires building and district selection to
        `showBuilding`/`showDistrict`, and `applyActiveFilter` itself
        never hides a non-empty result's selection."""
        head = re.search(r"^(?:export\s+)?(?:async\s+)?function\s+updateSelection\s*\(",
                         self.main, re.MULTILINE)
        self.assertIsNotNone(head, "no `async function updateSelection(` in main.js (#47)")
        start = self.main.index("{", head.end() - 1)
        depth = 0
        update = ""
        for index in range(start, len(self.main)):
            if self.main[index] == "{":
                depth += 1
            elif self.main[index] == "}":
                depth -= 1
                if depth == 0:
                    update = self.main[start + 1:index]
                    break
        # The show path is the wiring at boot: `inspector.onSelect` routes
        # every selection into `updateSelection`, whose district branch
        # sets the folder focus that re-runs `applyActiveFilter`; the
        # call sites that open a panel (`showBuilding`/`showDistrict`)
        # are all through that wiring, and `applyActiveFilter` re-opens
        # nothing on any branch. What must not move is that wiring.
        self.assertRegex(self.main, r"inspector\.onSelect\s*=",
                         "the inspector no longer routes selections into "
                         "updateSelection (#47)")
        self.assertRegex(update, r"selection\.kind\s*===\s*'building'",
                         "updateSelection has lost its building branch (#47)")
        self.assertRegex(update, r"selection\.kind\s*===\s*'district'",
                         "updateSelection has lost its district branch (#47)")
        self.assertRegex(self.main, r"inspector\.showBuilding\(",
                         "no call site opens a building inspector (#47)")
        self.assertRegex(self.main, r"inspector\.showDistrict\(",
                         "no call site opens a district inspector (#47)")
        self.assertRegex(self.body, r"state\.filterMatches\s*=\s*result\.ids",
                         "applyActiveFilter no longer records its result set (#47)")
        # The only hide in the body sits inside the zero guard: a
        # non-empty result performs no hide at all.
        outside_guard = self.body.split("result.count === 0", 1)[0]
        self.assertNotIn("inspector.hide()", outside_guard,
                         "a hide runs outside the zero guard (#47)")


if __name__ == "__main__":
    unittest.main()
