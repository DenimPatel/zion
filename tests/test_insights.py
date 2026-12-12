"""The next layer of architect's signals: structure, ownership, tests, change.

Each test builds a small repository where every signal has exactly one right
answer, the same way `test_health.py` does for the first layer.
"""

from __future__ import annotations

import inspect
import json
import os
import subprocess
import sys
import unittest

from support import ROOT, TempRepoCase, git_commit, read_bytes, read_json

from analyzer import report as report_mod
from analyzer.gitmeta import FIX_RE, is_fix
from analyzer.owners import owners_for, parse_codeowners, resolve_owner
from analyzer.report import CAPS, build_report, evaluate_gates, render_markdown
from analyzer.testmap import test_stem as stem_of


def _write(repo: str, rel: str, body: str) -> None:
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path) or repo, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)


def _init(repo: str) -> None:
    os.makedirs(repo)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)


def _layered_repo(repo: str) -> str:
    """ui -> app -> core, plus one import from core back up into app."""
    _init(repo)
    _write(repo, "core/__init__.py", "")
    _write(repo, "core/model.py", "def entity():\n    return 1\n")
    _write(repo, "core/rules.py", "from app import service\n\ndef rule():\n    return service.run()\n")
    _write(repo, "app/__init__.py", "")
    _write(repo, "app/service.py", "from core import model\n\ndef run():\n    return model.entity()\n")
    _write(repo, "app/jobs.py", "from core import model\n\ndef job():\n    return model.entity()\n")
    _write(repo, "ui/__init__.py", "")
    _write(repo, "ui/view.py", "from app import service\n\ndef show():\n    return service.run()\n")
    _write(repo, "tests/test_service.py", "from app import service\n\ndef test_run():\n    assert service.run() == 1\n")
    git_commit(repo, "initial", author="Ada Lovelace", email="ada@example.com", date="2024-01-01T10:00:00+00:00")
    return repo


class ArchitectureTests(TempRepoCase):
    def test_folder_coupling_and_instability(self):
        analysis, layout, _result = self.build_city(_layered_repo(self.scratch()), district_depth=1)
        arch = analysis.architecture
        self.assertEqual(arch.rules, "majority")
        # core is imported by app (service, jobs) and imports app once (rules.py).
        core = arch.districts["core"]
        self.assertEqual(core.ca, 2)
        self.assertEqual(core.ce, 1)
        self.assertAlmostEqual(core.instability, 1 / 3, places=3)
        ui = arch.districts["ui"]
        self.assertEqual((ui.ca, ui.ce, ui.instability), (0, 1, 1.0))
        # Tests do not count as design dependencies.
        self.assertNotIn(("tests", "app"), arch.matrix)
        self.assertEqual(arch.matrix[("app", "core")], 2)

    def test_majority_rule_flags_the_thinner_direction(self):
        analysis, _layout, _result = self.build_city(_layered_repo(self.scratch()), district_depth=1)
        violations = [(src, dst) for src, dst, _ in analysis.architecture.violations]
        self.assertEqual(violations, [("core/rules.py", "app/service.py")])
        by_rel = {f.rel: f for f in analysis.files}
        self.assertTrue(by_rel["core/rules.py"].is_violation)
        self.assertFalse(by_rel["app/service.py"].is_violation)
        self.assertTrue(analysis.flags.layering)

    def test_rules_file_layers_and_forbid(self):
        repo = _layered_repo(self.scratch())
        _write(repo, ".zion/rules.json", json.dumps({"layers": ["ui", "app", "core"], "forbid": [["ui", "core"]]}))
        _write(repo, "ui/direct.py", "from core import model\n\ndef peek():\n    return model.entity()\n")
        git_commit(repo, "rules", date="2024-01-02T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo, district_depth=1)
        arch = analysis.architecture
        self.assertEqual(arch.rules, ".zion/rules.json")
        found = {(src, dst): reason for src, dst, reason in arch.violations}
        self.assertIn(("core/rules.py", "app/service.py"), found)
        self.assertIn("layer 3 imports layer 2", found[("core/rules.py", "app/service.py")])
        self.assertIn(("ui/direct.py", "core/model.py"), found)
        self.assertTrue(found[("ui/direct.py", "core/model.py")].startswith("forbidden"))
        # Downward imports are fine under the rules.
        self.assertNotIn(("app/service.py", "core/model.py"), found)

    def test_import_edges_are_emitted_by_id_and_match_when_encrypted(self):
        repo = _layered_repo(self.scratch())
        _, _, plain = self.build_city(repo, district_depth=1, out_dir=os.path.join(self._tmp, "plain"))
        _, _, locked = self.build_city(
            repo, district_depth=1, out_dir=os.path.join(self._tmp, "locked"), encrypt=True, passphrase="p"
        )
        edges = read_json(os.path.join(plain.out_dir, "imports.json"))
        self.assertTrue(edges)
        self.assertTrue(all(len(e) == 3 and e[2] in (0, 1) for e in edges))
        self.assertEqual(sum(e[2] for e in edges), 1)
        self.assertEqual(read_bytes(os.path.join(plain.out_dir, "imports.json")),
                         read_bytes(os.path.join(locked.out_dir, "imports.json")))
        manifest = read_json(os.path.join(plain.out_dir, "city.json"))
        self.assertEqual(manifest["imports"], "imports.json")
        deps = manifest["dependencies"]
        self.assertEqual(deps["violations"], 1)
        self.assertEqual(len(deps["violatingPairs"]), 1)
        legend = {e["id"]: e for e in manifest["legend"]}
        for key in ("imports", "instability", "violations", "district_coupling", "untested", "complexity",
                    "codeowners", "experts", "delta", "timeline"):
            self.assertIn(key, legend)
        self.assertTrue(legend["violations"]["enabled"])
        district = next(d for d in manifest["districts"] if d["ca"] or d["ce"])
        for field in ("ca", "ce", "instability", "violations", "activity", "experts", "testedFiles", "sourceFiles"):
            self.assertIn(field, district)


class OwnershipTests(TempRepoCase):
    def test_codeowners_patterns_follow_gitignore_semantics(self):
        rules = parse_codeowners(
            "# comment\n*.js @web\n/docs/ @writers\napp/ @ada\napp/legacy/** @old-team/owners\nREADME.md\n"
        )
        self.assertEqual(owners_for("src/index.js", rules), ["@web"])
        self.assertEqual(owners_for("docs/guide.md", rules), ["@writers"])
        self.assertIsNone(owners_for("src/docs/guide.md", rules))
        self.assertEqual(owners_for("app/main.py", rules), ["@ada"])
        self.assertEqual(owners_for("lib/app/x.py", rules), ["@ada"])  # unanchored folder
        self.assertEqual(owners_for("app/legacy/old.py", rules), ["@old-team/owners"])
        self.assertEqual(owners_for("README.md", rules), [])  # explicitly unowned
        self.assertIsNone(owners_for("setup.py", rules))

    def test_owner_resolution(self):
        keys = {"adalovelace": "Ada Lovelace", "ada": "Ada Lovelace", "grace": "Grace Hopper"}
        self.assertEqual(resolve_owner("@ada", keys), "Ada Lovelace")
        self.assertEqual(resolve_owner("@AdaLovelace", keys), "Ada Lovelace")
        self.assertIsNone(resolve_owner("@org/team", keys))
        self.assertIsNone(resolve_owner("@nobody", keys))

    def _owned_repo(self) -> str:
        repo = self.scratch()
        _init(repo)
        _write(repo, "CODEOWNERS", "* @grace\nlib/ @ada\n")
        _write(repo, "lib/core.py", "".join(f"def core{i}():\n    return {i}\n\n" for i in range(8)))
        _write(repo, "app/main.py", "def main():\n    return 2\n")
        git_commit(repo, "ada writes lib", author="Ada Lovelace", email="ada@example.com", date="2023-01-01T10:00:00+00:00")
        # Grace, whom CODEOWNERS names for app/, never writes app/main.py;
        # she does commit elsewhere, so she resolves to a real author.
        _write(repo, "app/main.py", "def main():\n    return 3\n\ndef extra():\n    return 4\n")
        git_commit(repo, "ada writes app", author="Ada Lovelace", email="ada@example.com", date="2023-02-01T10:00:00+00:00")
        _write(repo, "notes.md", "# notes\n")
        git_commit(repo, "grace", author="Grace Hopper", email="grace@example.com", date="2024-06-01T10:00:00+00:00")
        with open(os.path.join(repo, "lib/core.py"), "a", encoding="utf-8") as fh:
            fh.write("".join(f"def more{i}():\n    return {i}\n\n" for i in range(3)))
        git_commit(repo, "grace touches lib", author="Grace Hopper", email="grace@example.com", date="2024-06-02T10:00:00+00:00")
        return repo

    def test_drift_and_experts(self):
        analysis, _layout, _result = self.build_city(self._owned_repo())
        by_rel = {f.rel: f for f in analysis.files}
        self.assertTrue(analysis.flags.codeowners)
        self.assertEqual(by_rel["app/main.py"].declared_owners, ["@grace"])
        self.assertTrue(by_rel["app/main.py"].owner_drift)
        self.assertFalse(by_rel["lib/core.py"].owner_drift)  # @ada wrote most of it
        # Ada wrote most of lib/core.py (24 lines to 9), but Grace touched it
        # eighteen months later: halved every six months, Ada's 24 lines count
        # for about 3 today against Grace's 9, so Grace is the one to ask.
        experts = [name for name, _ in by_rel["lib/core.py"].experts]
        self.assertEqual(experts[0], "Grace Hopper")
        shares = dict(by_rel["lib/core.py"].author_shares)
        self.assertGreater(shares["Ada Lovelace"], shares["Grace Hopper"])

    def test_no_codeowners_means_no_drift(self):
        analysis, _layout, result = self.build_city(_layered_repo(self.scratch()))
        self.assertFalse(analysis.flags.codeowners)
        self.assertFalse(any(f.owner_drift or f.is_unowned for f in analysis.files))
        legend = {e["id"]: e["enabled"] for e in read_json(os.path.join(result.out_dir, "city.json"))["legend"]}
        self.assertFalse(legend["codeowners"])


class TestLinkTests(TempRepoCase):
    def test_stems(self):
        self.assertEqual(stem_of("test_layout.py"), "layout")
        self.assertEqual(stem_of("layout_test.go"), "layout")
        self.assertEqual(stem_of("layout.test.ts"), "layout")
        self.assertEqual(stem_of("LayoutTest.java"), "layout")
        self.assertEqual(stem_of("conftest.py"), "")
        self.assertEqual(stem_of("test_latest.py"), "latest")

    def test_links_by_import_and_by_name(self):
        repo = _layered_repo(self.scratch())
        _write(repo, "tests/test_model.py", "def test_nothing():\n    assert True\n")
        git_commit(repo, "name-only test", date="2024-01-02T10:00:00+00:00")
        analysis, _layout, _result = self.build_city(repo)
        by_rel = {f.rel: f for f in analysis.files}
        self.assertTrue(analysis.flags.tests)
        self.assertEqual(by_rel["app/service.py"].tested_by, ["tests/test_service.py"])  # import
        self.assertEqual(by_rel["core/model.py"].tested_by, ["tests/test_model.py"])  # name
        self.assertTrue(by_rel["ui/view.py"].is_untested)
        self.assertFalse(by_rel["tests/test_service.py"].is_untested)

    def test_no_linkable_tests_disables_the_signal(self):
        repo = self.scratch()
        _init(repo)
        _write(repo, "a.py", "def a():\n    return 1\n")
        git_commit(repo, "only")
        analysis, _layout, _result = self.build_city(repo)
        self.assertFalse(analysis.flags.tests)
        self.assertFalse(any(f.is_untested for f in analysis.files))


class HistoryTests(TempRepoCase):
    def test_second_build_reports_what_changed(self):
        repo = _layered_repo(self.scratch())
        out = os.path.join(self._tmp, "city")
        first, _layout, _result = self.build_city(repo, out_dir=out)
        self.assertIsNone(first.delta)
        self.assertFalse(first.flags.delta)
        self.assertTrue(os.path.exists(os.path.join(out, "summary.json")))

        body = "from core import model\n\n" + "".join(f"def f{i}():\n    return model.entity()\n\n" for i in range(30))
        _write(repo, "app/service.py", body)
        _write(repo, "app/new.py", "def fresh():\n    return 0\n")
        os.remove(os.path.join(repo, "app/jobs.py"))
        git_commit(repo, "grow", date="2024-02-01T10:00:00+00:00")

        second, _layout, result = self.build_city(repo, out_dir=out)
        delta = second.delta
        self.assertTrue(second.flags.delta)
        self.assertEqual(delta["added"], ["app/new.py"])
        self.assertEqual([p for p, _, _ in delta["removed"]], ["app/jobs.py"])
        self.assertIn("app/service.py", [p for p, _, _ in delta["grown"]])
        by_rel = {f.rel: f for f in second.files}
        self.assertEqual(by_rel["app/new.py"].delta, "added")
        self.assertEqual(by_rel["app/service.py"].delta, "grown")
        self.assertGreater(by_rel["app/service.py"].loc_delta, 20)
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        self.assertEqual(manifest["delta"]["removedCount"], 1)
        self.assertTrue(manifest["delta"]["added"])
        self.assertIn("files", manifest["delta"]["before"])

        # Rebuilding the same commit keeps comparing against the commit before.
        third, _layout, _result = self.build_city(repo, out_dir=out)
        self.assertEqual(third.delta["added"], ["app/new.py"])

    def test_encrypted_summaries_carry_no_paths(self):
        repo = _layered_repo(self.scratch())
        out = os.path.join(self._tmp, "locked")
        self.build_city(repo, out_dir=out, encrypt=True, passphrase="p")
        raw = read_bytes(os.path.join(out, "summary.json"))
        for probe in (b"service.py", b"core/", b"view.py"):
            self.assertNotIn(probe, raw)
        self.assertEqual(json.loads(raw)["keying"], "hmac")

    def test_compare_against_a_revision_and_gate(self):
        repo = _layered_repo(self.scratch())
        _write(repo, ".zion/rules.json", json.dumps({"layers": ["ui", "app", "core"]}))
        git_commit(repo, "layering rules", date="2024-01-15T10:00:00+00:00")
        _write(repo, "core/extra.py", "from ui import view\n\ndef bad():\n    return view.show()\n")
        git_commit(repo, "a new upward import", date="2024-02-01T10:00:00+00:00")
        env = dict(os.environ, ZION_CACHE=os.path.join(self._tmp, "cache"))
        run = lambda *args: subprocess.run(  # noqa: E731
            [sys.executable, os.path.join(ROOT, "zion.py"), *args], capture_output=True, text=True, env=env
        )
        ok = run("report", repo, "--compare", "HEAD~1", "--fail-on", "cycles")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("Since HEAD~1", ok.stdout)
        gated = run("report", repo, "--compare", "HEAD~1", "--fail-on", "new-violation,violations-up")
        self.assertEqual(gated.returncode, 1)
        self.assertIn("gate failed", gated.stderr)
        report = json.loads(run("report", repo, "--format", "json", "--fail-on", "new-cycle").stdout)
        self.assertEqual(report["gate"]["failures"], [])
        self.assertTrue(report["gate"]["unevaluated"])  # no baseline: said, not silently passed
        # The analyzed repository is never written to.
        status = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True)
        self.assertEqual(status.stdout.strip(), "")

    def test_build_compare_marks_the_city(self):
        repo = _layered_repo(self.scratch())
        _write(repo, "app/new.py", "def fresh():\n    return 0\n")
        git_commit(repo, "add", date="2024-02-01T10:00:00+00:00")
        out = os.path.join(self._tmp, "compared")
        proc = subprocess.run(
            [sys.executable, os.path.join(ROOT, "zion.py"), "build", repo, "-o", out, "--compare", "HEAD~1"],
            capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        manifest = read_json(os.path.join(out, "city.json"))
        self.assertEqual(len(manifest["delta"]["added"]), 1)
        legend = {e["id"]: e["enabled"] for e in manifest["legend"]}
        self.assertTrue(legend["delta"])


class ReportTests(TempRepoCase):
    def _budget_repo(self, count: int) -> str:
        """`count` code files, every one of them over a two-line budget."""
        repo = self.scratch()
        _init(repo)
        for i in range(count):
            _write(repo, f"pkg{i:02d}/mod.py", "def f():\n    x = 1\n    return x\n")
        _write(repo, "zion.rules.json", json.dumps({"budgets": {"max_file_loc": 2}}))
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        return repo

    def _churn_repo(self, count: int, name: str = "repo") -> str:
        """`count` code files of distinct size, with enough history for churn.

        Every file has one commit, so the commit ranks all tie and the hotspot
        score is the size rank alone: the largest files are the hotspots, and
        `round(count * 0.05)` of them is the cut.
        """
        repo = self.scratch(name)
        _init(repo)
        for i in range(count):
            body = "".join(f"    x = x + {n}\n" for n in range(4 + i))
            _write(repo, f"mod{i:02d}.py", "def f():\n    x = 0\n" + body + "    return x\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        for n in range(4):
            # Two files a commit, or the churn gate reads a one-file commit as
            # no relationship at all (`git.max_eligible_commit_files >= 2`).
            for touched in (n % 2, (n + 1) % 2):
                _write(repo, f"mod{touched:02d}.py",
                       f"def f{n}_{touched}():\n    return {n}\n# revision {n}\n")
            git_commit(repo, f"touch {n}", author="Grace Hopper" if n % 2 else "Ada Lovelace",
                       email=f"dev{n}@example.com", date=f"2024-02-0{n + 1}T10:00:00+00:00")
        return repo

    def test_markdown_names_every_section(self):
        analysis, layout, _result = self.build_city(_layered_repo(self.scratch()), district_depth=1)
        report = build_report(analysis, layout)
        text = render_markdown(report)
        for heading in ("Hotspots", "Import cycles", "Layering violations", "Untested risky files", "## Folders"):
            self.assertIn(heading, text)
        self.assertIn("`core/rules.py` imports `app/service.py`", text)
        failures, skipped = evaluate_gates(report, ["violations", "cycles", "bogus"])
        self.assertEqual(len(failures), 1)
        self.assertTrue(any("bogus" in s for s in skipped))

    def test_district_keys_carry_abstractness_and_distance_once(self):
        """#151: collapsing report.py's duplicate district dict keys
        (`abstractness`/`distance` written twice, identical values)
        leaves the JSON key set unchanged -- each key present exactly
        once in the built dict (a dict cannot hold a key twice, so
        this pins the *set*, the output contract)."""
        analysis, layout, _result = self.build_city(_layered_repo(self.scratch()), district_depth=1)
        report = build_report(analysis, layout)
        table = report["districtTable"]
        self.assertTrue(table)
        for district in table:
            self.assertIn("abstractness", district)
            self.assertIn("distance", district)
            self.assertIn("zone", district)
        # And the JSON rendering parses back with the same key set.
        round_tripped = json.loads(json.dumps(report))
        for district in round_tripped["districtTable"]:
            self.assertEqual(
                set(district) & {"abstractness", "distance", "zone"},
                {"abstractness", "distance", "zone"},
            )

    def test_review_reports_what_each_limit_dropped(self):
        """Every list this report cuts says what it showed and what it dropped.

        The Health tab's own caps live in `health.review`; these are the report's
        -- the same promise, on the surface this renderer owns.
        """
        analysis, layout, _result = self.build_city(self._budget_repo(35), district_depth=1)
        report = build_report(analysis, layout)
        text = render_markdown(report)
        caps = {row["id"]: row for row in report["caps"]}

        # 35 files are over the two-line budget; the list shows 30.
        self.assertEqual(report["overBudgetCount"], 35)
        self.assertEqual(len(report["overBudget"]), 30)
        self.assertEqual(caps["overBudget"], {"id": "overBudget", "kept": 30, "dropped": 5, "limit": 30})
        self.assertIn("…and 5 more files not shown: this list is cut at 30 of 35.", text)

        # A list the cap did not cut contributes no sentence -- but it is still
        # in the data, because `dropped: 0` is the positive claim that the list
        # is whole, and it is the only way to tell a whole list from a cut one.
        self.assertEqual(caps["debt"], {"id": "debt", "kept": 0, "dropped": 0, "limit": CAPS["debt"]})
        self.assertEqual({row["id"] for row in report["caps"] if row["dropped"]}, {"overBudget"})
        self.assertEqual(text.count("this list is cut at"), 1)

    def test_fix_words_in_the_legend_come_from_FIX_RE(self):
        """The report's fix vocabulary is read out of the pattern, not retyped.

        The legend printed `("fix", "bug", "hotfix", "revert", "closes #12")` while
        the analyzer counted a twelve-alternative pattern that then subtracts
        every revert -- a published vocabulary the tool could not honour.
        """
        analysis, layout, _result = self.build_city(_layered_repo(self.scratch()), district_depth=1)
        report = build_report(analysis, layout)
        text = render_markdown(report)
        published = report["fixWords"]

        self.assertEqual(published["source"], "gitmeta.FIX_RE")
        self.assertEqual(published["pattern"], FIX_RE.pattern)
        # Every word the report publishes is one the matcher really counts.
        for word in published["words"] + published["forms"]:
            self.assertTrue(is_fix(word), f"{word!r} is published but FIX_RE does not match it")
        for word in ("fix", "bug", "hotfix", "bugfix", "regression", "patch", "crash"):
            self.assertIn(word, published["words"])
            self.assertIn(f"`{word}`", text)
        # Words the pattern deliberately excludes: "prefix" and "debug" are not
        # fixes, which is why every alternative is anchored on a boundary.
        for word in ("debug", "prefix", "cleanup", "refactor"):
            self.assertNotIn(word, published["words"])
            self.assertFalse(is_fix(word))
        # `revert` is in the pattern and is then taken back out, so it is
        # published with that qualification rather than quietly counted.
        self.assertIn("revert", published["words"])
        self.assertTrue(published["revertedIsNotAFix"])
        self.assertIn("is_fix(subject) and not is_revert(subject)", text)
        self.assertIn("counted as a revert and never as a fix", text)

    def test_externals_reports_the_crate_cut(self):
        """`total` says 60 while the list is forty of it: name both, and the gap."""
        repo = self.scratch()
        _init(repo)
        for i in range(20):
            _write(repo, f"client/app{i}.py", f"import acmelib{i}\n\ndef call():\n    return acmelib{i}\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, layout, _result = self.build_city(repo, district_depth=1)
        report = build_report(analysis, layout)
        text = render_markdown(report)
        ext = report["externals"]
        self.assertEqual(ext["total"], 20)
        # The list the report publishes is the cut one, and the row beside it
        # says what it cost -- the two must never be two different lists.
        self.assertEqual(len(ext["packages"]), 15)
        self.assertEqual(ext["packages"][0]["name"], "acmelib0")  # the 15 heaviest, by name
        caps = {row["id"]: row for row in report["caps"]}
        self.assertEqual(caps["packages"], {"id": "packages", "kept": 15, "dropped": 5, "limit": 15})
        self.assertIn(
            "20 third-party package(s) imported; manifests: none found. "
            "The 15 heaviest are tabulated below, out of the 20 imported.",
            text,
        )
        self.assertIn(
            "…and 5 more packages not shown: this list is cut at 15 of 20. "
            "`total` is the true count of imported packages, not the length of the table.",
            text,
        )

    def test_hotspot_fraction_declines_to_flag_a_tiny_population(self):
        """Five code files cannot support a 5% cut: the fraction allows none.

        `round(5 * 0.05)` is 0, so on a population this small the floor of one
        *is* the answer, and one file in five was published as "the top 5% of the
        repository". The report says which of the two it is, and how many files
        the claim was made over.
        """
        analysis, layout, _result = self.build_city(self._churn_repo(5, "small"), district_depth=1)
        report = build_report(analysis, layout)
        text = render_markdown(report)
        row = report["populations"]["hotspots"]
        self.assertEqual(row["population"], 5)
        self.assertEqual(row["populationName"], "code files")
        self.assertEqual(row["allows"], 0)  # round(5 * 0.05)
        self.assertEqual(row["floor"], 1)
        self.assertTrue(row["inList"] <= 1, f"a 5% cut on 5 files cannot name more than the floor: {row}")
        self.assertIn("Measured over 5 code files: ", text)
        if row["inList"]:
            # The analyzer's floor is the answer, and the label must say so.
            self.assertTrue(row["floorIsAnswer"])
            self.assertEqual(row["share"], 0.2)
            self.assertIn(
                "The 5.0% cut allows 0, so its floor of 1 is the answer: 20.0% of the population, not 5.0%.",
                text,
            )
        else:
            self.assertFalse(row["floorIsAnswer"])
            self.assertIn("The 5.0% cut allows 0 of them", text)

        # 60 files: the fraction can be honoured, and names the top 3.
        analysis, layout, _result = self.build_city(self._churn_repo(60, "big"), district_depth=1)
        report = build_report(analysis, layout)
        text = render_markdown(report)
        row = report["populations"]["hotspots"]
        self.assertEqual(row["population"], 60)
        self.assertEqual(row["allows"], 3)
        self.assertEqual(row["inList"], 3)
        self.assertFalse(row["floorIsAnswer"])
        self.assertEqual(row["share"], 0.05)
        self.assertIn("Measured over 60 code files: 3 in this list (5.0%).", text)
        self.assertIn("The 5.0% cut allows 3 of them.", text)

    def test_every_capped_list_is_named(self):
        """No list may be cut without a name, and no name without a list.

        `emit.CAP_ORDER` is the emitter's disclosure vocabulary; `report.CAPS` is
        this renderer's, and it exists because eight capped lists were not in the
        other one. A cap that is not named here is a cap that reports nothing.
        """
        repo = _layered_repo(self.scratch())
        out = os.path.join(self._tmp, "city")
        _write(repo, "lib/big.py", "def small():\n    return 0\n")
        _write(repo, "svc/harbour.py", "import acmelib\n\ndef call():\n    return acmelib.go()\n")
        git_commit(repo, "add the harbour", date="2024-02-15T10:00:00+00:00")
        self.build_city(repo, out_dir=out, district_depth=1)
        # The second build grows a file that the baseline already knows, which
        # is what turns a list on: an *added* file is reported as added and is
        # never "became" anything.  This one passes 400 lines, so it becomes
        # oversized (the `oversized` list), it grows (the `deltaGrown` cap) and
        # it becomes oversized in the delta (the `deltaBecame` cap); the
        # `acmelib` import in `svc/harbour.py` is what gives the `packages` cap
        # a list at all.  Nothing else in the report is a cap, so every name in
        # CAPS must come back a row.
        _write(repo, "lib/big.py", "".join(
            f"def big{i}():\n    return {i}\n\n" for i in range(200)))
        git_commit(repo, "grow", date="2024-03-01T10:00:00+00:00")
        analysis, layout, _result = self.build_city(repo, out_dir=out, district_depth=1)
        report = build_report(analysis, layout, analysis.delta)

        names = {row["id"] for row in report["caps"]}
        self.assertEqual(names, set(CAPS), f"a cap in CAPS was never recorded, or one was invented: {names}")
        for row in report["caps"]:
            self.assertEqual(row["limit"], CAPS[row["id"]])
            self.assertGreaterEqual(row["kept"], 0)
            if row["dropped"] is not None:
                self.assertGreaterEqual(row["dropped"], 0)
                self.assertEqual(row["kept"], min(row["limit"], row["kept"] + row["dropped"]))

        # The table is the whole vocabulary: a slice that bypasses `cut()` is a
        # cap with no name, which is the bug this table exists to make impossible.
        source = inspect.getsource(report_mod)
        for forbidden in ("[:LIST_LIMIT", "[: LIST_LIMIT", "[:3]"):
            self.assertNotIn(forbidden, source, f"an unnamed slice survived in report.py: {forbidden}")


if __name__ == "__main__":
    unittest.main()
