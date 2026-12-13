"""The third layer: blast radius, defects, debt, the main sequence, building
codes, external dependencies and the census.

Like `test_insights.py`, each test builds a small repository in which every
signal has exactly one right answer.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import unittest

from support import ROOT, TempRepoCase, git_commit, read_bytes, read_json

from analyzer.parse.brace import parse_brace
from analyzer.parse.python_ast import parse_python
from analyzer.report import build_report, evaluate_gates, render_markdown


def _write(repo: str, rel: str, body: str) -> None:
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path) or repo, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)


def _init(repo: str) -> None:
    os.makedirs(repo)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)


def _chain_repo(repo: str) -> str:
    """base <- mid <- top, base <- side; a test imports top; one TODO in base."""
    _init(repo)
    _write(repo, "lib/__init__.py", "")
    _write(repo, "lib/base.py", "# TODO: split this\ndef base():\n    return 1\n")
    _write(repo, "lib/mid.py", "from lib import base\n\ndef mid():\n    return base.base()\n")
    _write(repo, "app/__init__.py", "")
    _write(repo, "app/top.py", "from lib import mid\n\ndef top():\n    return mid.mid()\n")
    _write(repo, "app/side.py", "from lib import base\n\ndef side():\n    return base.base()\n")
    _write(repo, "tests/test_top.py", "from app import top\n\ndef test_top():\n    assert top.top() == 1\n")
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
    return repo


class ParserTests(unittest.TestCase):
    def test_python_debt_and_abstractness(self):
        result = parse_python(
            "import abc\nfrom typing import Protocol\n"
            "# TODO: one\n# FIXME and HACK here\n"
            "note = '# TODO inside a string is not debt'\n"
            "# a todo in lower case is prose\n"
            "class A(abc.ABC):\n    pass\n"
            "class P(Protocol):\n    pass\n"
            "class M:\n    @abc.abstractmethod\n    def f(self):\n        pass\n"
            "class C:\n    pass\n"
        )
        self.assertEqual(result.debt_markers, 3)
        self.assertEqual(result.class_count, 4)
        self.assertEqual(result.abstract_count, 3)

    def test_brace_debt_packages_and_interfaces(self):
        result = parse_brace(
            "import React from 'react';\n"
            "import { x } from \"@scope/pkg/deep\";\n"
            "import './local';\n"
            "const fs = require('node:fs');\n"
            "const s = '// TODO not a comment';\n"
            "// TODO fix this\n/* FIXME: and XXX */\n"
            "export interface Shape { area(): number }\n"
            "export abstract class Base { }\n"
            "export class Real extends Base { }\n",
            "typescript",
        )
        self.assertEqual(result.packages, ["react", "@scope/pkg", "node:fs"])
        self.assertEqual(result.imports, ["./local"])
        self.assertEqual(result.debt_markers, 3)
        self.assertEqual(result.class_count, 3)
        self.assertEqual(result.abstract_count, 2)


class ImpactTests(TempRepoCase):
    def test_blast_radius_is_transitive_and_leaves_out_tests(self):
        analysis, _layout, result = self.build_city(_chain_repo(self.scratch()))
        by_rel = {f.rel: f for f in analysis.files}
        # base <- mid, side; mid <- top. The test that imports top is not counted.
        self.assertEqual(by_rel["lib/base.py"].impact, 3)
        self.assertEqual(by_rel["lib/base.py"].impact_folders, 2)
        self.assertEqual(by_rel["lib/mid.py"].impact, 1)
        self.assertEqual(by_rel["app/top.py"].impact, 0)
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        columns = manifest["indexColumns"]
        # Append-only: pinned by position, so a later column cannot move it.
        self.assertEqual(columns[16:21], ["impact", "fixes", "trend", "debt", "depth"])
        index = read_json(os.path.join(result.out_dir, "index.json"))
        rows = {row[columns.index("id")]: row for row in index}
        base_id = next(
            row[columns.index("id")] for row in index if row[columns.index("loc")] and row[columns.index("impact")] == 3
        )
        self.assertEqual(rows[base_id][columns.index("debt")], 1)
        self.assertTrue(analysis.flags.debt)
        legend = {e["id"]: e["enabled"] for e in manifest["legend"]}
        self.assertTrue(legend["impact"])
        self.assertTrue(legend["debt"])


class DefectTests(TempRepoCase):
    def test_fix_commits_mark_the_bug_prone_file(self):
        repo = self.scratch()
        _init(repo)
        _write(repo, "src/fragile.py", "def f():\n    return 0\n")
        _write(repo, "src/steady.py", "def g():\n    return 0\n")
        for i in range(8):
            _write(repo, f"src/other{i}.py", f"def h{i}():\n    return {i}\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        subjects = ["Fix off-by-one", "fix: crash on empty", "Revert \"add cache\"", "hotfix for login"]
        for day, subject in enumerate(subjects, start=2):
            _write(repo, "src/fragile.py", f"def f():\n    return {day}\n")
            _write(repo, "src/steady.py", f"def g():\n    return {day}\n\n\ndef g{day}():\n    return 0\n")
            git_commit(repo, subject, date=f"2024-01-{day:02d}T10:00:00+00:00")
            # steady.py also changes in feature commits of its own.
            _write(repo, "src/steady.py", f"def g():\n    return {day * 10}\n")
            _write(repo, "src/other0.py", f"def h0():\n    return {day}\n")
            git_commit(repo, f"add feature {day}", date=f"2024-01-{day:02d}T12:00:00+00:00")
        analysis, _layout, result = self.build_city(repo)
        by_rel = {f.rel: f for f in analysis.files}
        fragile = by_rel["src/fragile.py"]
        self.assertTrue(analysis.flags.defects)
        self.assertEqual(fragile.fix_commits, 3)
        self.assertEqual(fragile.revert_commits, 1)
        self.assertTrue(fragile.is_bugprone)
        # other0.py only ever changed in feature commits.
        self.assertEqual(by_rel["src/other0.py"].fix_commits, 0)
        self.assertFalse(by_rel["src/other0.py"].is_bugprone)
        self.assertEqual(analysis.git.revert_commits, 1)
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        self.assertEqual(len(manifest["review"]["bugprone"]), 1)
        self.assertEqual(manifest["review"]["totals"]["bugprone"], sum(1 for f in analysis.files if f.is_bugprone))

    def test_no_fix_subjects_disables_the_signal(self):
        analysis, _layout, _result = self.build_city(_chain_repo(self.scratch()))
        self.assertFalse(analysis.flags.defects)
        self.assertFalse(any(f.is_bugprone for f in analysis.files))
        self.assertTrue(any("bug-prone" in note for note in analysis.flags.notes))


def _zones_repo(repo: str) -> str:
    """`core` holds concrete classes that three other folders import: pain.
    `api` holds only protocols and nothing imports it, while it imports core:
    uselessness."""
    _init(repo)
    _write(repo, "core/__init__.py", "")
    _write(repo, "core/model.py", "class Order:\n    pass\n\n\nclass Line:\n    pass\n")
    for name in ("web", "jobs", "cli"):
        _write(repo, f"{name}/__init__.py", "")
        _write(repo, f"{name}/main.py", "from core import model\n\n\ndef run():\n    return model.Order()\n")
    _write(repo, "api/__init__.py", "")
    _write(
        repo,
        "api/ports.py",
        "from typing import Protocol\nfrom core import model\n\n\nclass Repo(Protocol):\n    pass\n\n\n"
        "class Bus(Protocol):\n    pass\n\n\nclass Clock(Protocol):\n    pass\n",
    )
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
    return repo


class MainSequenceTests(TempRepoCase):
    def test_zones_of_pain_and_uselessness(self):
        analysis, layout, result = self.build_city(_zones_repo(self.scratch()), district_depth=1)
        districts = analysis.architecture.districts
        core = districts["core"]
        self.assertEqual((core.classes, core.abstract), (2, 0))
        self.assertEqual(core.abstractness, 0.0)
        self.assertEqual(core.instability, 0.0)
        self.assertEqual(core.distance, 1.0)
        self.assertEqual(core.zone, "pain")
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        rows = {manifest["districts"][r[0]]["zone"] for r in manifest["mainSequence"]}
        self.assertIn("pain", rows)
        report = build_report(analysis, layout)
        self.assertEqual(report["totals"]["zonePain"], 1)
        failures, _skipped = evaluate_gates(report, ["zone-of-pain"])
        self.assertTrue(failures)
        self.assertIn("zone of pain", render_markdown(report))


class BuildingCodeTests(TempRepoCase):
    def test_declared_codes_are_enforced_per_path(self):
        repo = _chain_repo(self.scratch())
        big = "".join(f"def f{i}():\n    return {i}\n\n" for i in range(12))
        _write(repo, "app/big.py", big)
        _write(
            repo,
            ".zion/rules.json",
            json.dumps({"codes": [{"max_loc": 20}, {"paths": "lib/**", "max_loc": 1, "max_debt": 0}]}),
        )
        git_commit(repo, "codes", date="2024-01-02T10:00:00+00:00")
        analysis, layout, result = self.build_city(repo)
        by_rel = {f.rel: f for f in analysis.files}
        self.assertTrue(analysis.flags.codes)
        self.assertEqual(by_rel["app/big.py"].code_violations, ["max_loc: 24 logical lines > 20"])
        self.assertIn("max_debt: 1 debt markers > 0", by_rel["lib/base.py"].code_violations)
        self.assertEqual(by_rel["app/top.py"].code_violations, [])
        self.assertEqual(by_rel["tests/test_top.py"].code_violations, [])  # tests are exempt
        index = read_json(os.path.join(result.out_dir, "index.json"))
        flags_col = read_json(os.path.join(result.out_dir, "city.json"))["indexColumns"].index("flags")
        self.assertEqual(sum(1 for row in index if row[flags_col] & (1 << 25)), sum(1 for f in analysis.files if f.code_violations))
        report = build_report(analysis, layout)
        self.assertTrue(evaluate_gates(report, ["codes"])[0])
        self.assertIn("Building-code breaches", render_markdown(report))

    def test_codes_only_rules_keep_the_majority_layering(self):
        repo = self.scratch()
        _init(repo)
        _write(repo, "a/__init__.py", "")
        _write(repo, "a/one.py", "from b import two\n\ndef one():\n    return two.two()\n")
        _write(repo, "a/three.py", "from b import two\n\ndef three():\n    return two.two()\n")
        _write(repo, "b/__init__.py", "")
        _write(repo, "b/two.py", "from a import one\n\ndef two():\n    return 2\n")
        _write(repo, ".zion/rules.json", json.dumps({"codes": {"max_loc": 1000}}))
        git_commit(repo, "initial")
        analysis, _layout, _result = self.build_city(repo, district_depth=1)
        self.assertEqual(analysis.architecture.rules, "majority")
        self.assertEqual([(s, d) for s, d, _ in analysis.architecture.violations], [("b/two.py", "a/one.py")])

    def test_no_codes_declared_says_so(self):
        analysis, _layout, _result = self.build_city(_chain_repo(self.scratch()))
        self.assertFalse(analysis.flags.codes)
        notes = [n for n in analysis.flags.notes if "building codes" in n]
        self.assertEqual(len(notes), 1)  # stated once, though the layout runs twice


def _trade_repo(repo: str) -> str:
    _init(repo)
    _write(repo, "requirements.txt", "requests>=2\nunusedpkg==1.0\npytest\n# a comment\n")
    _write(repo, "package.json", json.dumps({"dependencies": {"react": "18", "lodash": "4"}, "devDependencies": {"typescript": "5"}}))
    _write(repo, "svc/__init__.py", "")
    _write(repo, "svc/client.py", "import os\nimport requests\nimport yaml\nfrom svc import util\n\ndef get():\n    return requests.get\n")
    _write(repo, "svc/util.py", "import requests\n\ndef u():\n    return 1\n")
    _write(repo, "web/app.js", "import React from 'react';\nimport { thing } from '@acme/ui/button';\nimport './local';\nconst p = require('path');\n")
    _write(repo, "web/local.js", "export const x = 1;\n")
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
    return repo


class ExternalTests(TempRepoCase):
    def test_packages_undeclared_and_unused(self):
        analysis, layout, result = self.build_city(_trade_repo(self.scratch()))
        ext = analysis.externals
        names = {p["name"]: p for p in ext["packages"]}
        self.assertEqual(names["requests"]["files"], 2)
        self.assertTrue(names["requests"]["declared"])
        self.assertIn("pyyaml", names)  # `import yaml` is the pyyaml distribution
        self.assertNotIn("os", names)  # standard library
        self.assertNotIn("svc", names)  # the repository's own package
        self.assertNotIn("path", names)  # a node builtin
        self.assertEqual(ext["undeclared"], ["@acme/ui", "pyyaml"])
        self.assertEqual(ext["unused"], ["lodash", "unusedpkg"])  # pytest and typescript are tools
        self.assertEqual(ext["manifests"], ["package.json", "requirements.txt"])
        by_rel = {f.rel: f for f in analysis.files}
        self.assertEqual(by_rel["svc/client.py"].packages, ["requests", "pyyaml"])
        self.assertEqual(by_rel["web/app.js"].packages, ["react", "@acme/ui"])
        report = build_report(analysis, layout)
        self.assertEqual(report["totals"]["undeclared"], 2)
        self.assertTrue(evaluate_gates(report, ["undeclared-dep"])[0])
        self.assertIn("## External dependencies", render_markdown(report))

    def test_package_names_are_encrypted(self):
        repo = _trade_repo(self.scratch())
        out = os.path.join(self._tmp, "locked")
        self.build_city(repo, out_dir=out, encrypt=True, passphrase="p")
        for rel in ("city.json", "index.json", "summary.json", "census.json"):
            raw = read_bytes(os.path.join(out, rel))
            for probe in (b"requests", b"pyyaml", b"@acme", b"lodash"):
                self.assertNotIn(probe, raw, f"{probe!r} leaked into {rel}")
        chunks = os.path.join(out, "d")
        for name in os.listdir(chunks):
            self.assertNotIn(b"requests", read_bytes(os.path.join(chunks, name)))


class CensusTests(TempRepoCase):
    def test_census_keeps_one_entry_per_commit(self):
        repo = _chain_repo(self.scratch())
        out = os.path.join(self._tmp, "city")
        self.build_city(repo, out_dir=out)
        self.build_city(repo, out_dir=out)  # same head: replaced, not appended
        census = read_json(os.path.join(out, "census.json"))
        self.assertEqual(len(census["entries"]), 1)
        _write(repo, "lib/more.py", "# TODO later\n# FIXME too\ndef more():\n    return 2\n")
        git_commit(repo, "more", date="2024-02-01T10:00:00+00:00")
        _analysis, _layout, result = self.build_city(repo, out_dir=out)
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        self.assertEqual(len(manifest["census"]), 2)
        self.assertEqual([e["totals"]["debt"] for e in manifest["census"]], [1, 3])
        self.assertNotIn(b"lib/", read_bytes(os.path.join(out, "census.json")))


# --- The second bitmask: the one cross-language contract with no check -------
#
# `analyzer/emit.py` writes index.json's `flags2` column and `viewer/js/facets.js`
# reads it with `&`. The two lists are kept by hand on either side of the
# language boundary and nothing asserted they agreed, so swapping two bits
# relabelled every field of every city that had ever been built. The rule the
# code actually relies on, in one sentence:
#
#   Every FLAG2_* constant is exactly one bit at an index in 0..30, the viewer
#   holds a key of the same name at the same index, no index is used twice on
#   either side, and both sides list the flags in ascending index order.
#
# Three parts of that are doing real work. "Same name" is derived, not
# asserted, so a rename on either side breaks the test rather than leaving a
# query word that matches nothing. Distinct indices are what makes a bit
# readable back into exactly one flag. The ascending-order rule is the
# append-only rule made checkable: a new flag takes the next free index, so a
# reorder is a format break for every city already on disk, and it is the one
# drift a same-set comparison like `test_deeper.ContractTests` performs for the
# first mask would not see.
#
# 30 is the ceiling and 31 is reserved on purpose: `1 << 31` is -2147483648 in
# JavaScript, so a bit there would sign-extend through the `&` that reads the
# column and corrupt every other bit (CLAUDE.md).

FLAG2_PREFIX = "FLAG2_"
FLAG2_MAX_BIT = 30
_JS_FLAG_ENTRY = re.compile(r"([A-Za-z_$][\w$]*)\s*:\s*1\s*<<\s*(\d+)\s*,")


def _flag2_key(name: str) -> str:
    """`FLAG2_REVERT_HEAVY` -> `revertheavy`, the word the viewer answers to."""
    return name[len(FLAG2_PREFIX) :].lower().replace("_", "")


def _flag2_from_emit(module) -> "list[tuple[str, int]]":
    """The emitter's FLAG2_* bits, in assignment order, as (key, index)."""
    bits = []
    for name, value in vars(module).items():
        if not name.startswith(FLAG2_PREFIX) or not isinstance(value, int) or isinstance(value, bool):
            continue
        if value < 1 or value & (value - 1):
            raise AssertionError(f"{name} is not a single bit: {value!r}")
        bits.append((_flag2_key(name), value.bit_length() - 1))
    return bits


def _flag2_from_facets(text: str) -> "list[tuple[str, int]]":
    """`facets.js::FLAG_BITS2`'s entries, in file order, as (key, index)."""
    start = text.index("export const FLAG_BITS2 = {")
    block = text[start : text.index("};", start)]
    bits = []
    for line in block.splitlines()[1:]:
        statement = line.split("//", 1)[0].strip()
        if not statement:
            continue
        match = _JS_FLAG_ENTRY.fullmatch(statement)
        if not match:
            raise AssertionError(f"FLAG_BITS2 has an entry that is not one literal bit: {statement!r}")
        bits.append((match.group(1), int(match.group(2))))
    return bits


def _assert_flag2_agree(python: "list[tuple[str, int]]", viewer: "list[tuple[str, int]]") -> None:
    """Raise unless the emitter and the viewer describe the same bits."""
    if not python or not viewer:
        raise AssertionError(f"a side is empty: {len(python)} from the emitter, {len(viewer)} from the viewer")
    here, there = dict(python), dict(viewer)
    if set(here) != set(there):
        raise AssertionError(
            "the two sides name different flags: emitter only %s, viewer only %s"
            % (sorted(set(here) - set(there)), sorted(set(there) - set(here)))
        )
    if len(here) != len(python):
        raise AssertionError("the emitter names a flag twice")
    wrong = {key: (index, there[key]) for key, index in here.items() if index != there[key]}
    if wrong:
        raise AssertionError("the two sides give a flag different bits: %s" % wrong)
    for label, bits in (("emitter", python), ("viewer", viewer)):
        indices = [index for _key, index in bits]
        if len(set(indices)) != len(indices):
            raise AssertionError(f"the {label} uses one bit twice: {sorted(indices)}")
        if max(indices) > FLAG2_MAX_BIT:
            raise AssertionError(f"the {label} hands out bit {max(indices)}; {FLAG2_MAX_BIT} is the last usable bit")
        if indices != sorted(indices):
            raise AssertionError(
                f"the {label} is not in ascending bit order, so a bit was renumbered: {bits}. "
                "A new flag is appended at the next free index (CLAUDE.md: append-only, never renumbered)."
            )
    if python != viewer:
        raise AssertionError("the two sides list the same flags in a different order: %s vs %s" % (python, viewer))


class MirrorTests(unittest.TestCase):
    def test_viewer_flag_bits_and_legend_rows_match_the_emitter(self):
        from analyzer import emit

        facets = open(os.path.join(ROOT, "viewer", "js", "facets.js"), encoding="utf-8").read()
        for name, bit in (("bugprone", emit.FLAG_BUGPRONE), ("debt", emit.FLAG_DEBT), ("codes", emit.FLAG_CODES)):
            match = re.search(rf"\b{name}: 1 << (\d+)", facets)
            self.assertIsNotNone(match, name)
            self.assertEqual(1 << int(match.group(1)), bit, name)
        main = open(os.path.join(ROOT, "viewer", "js", "main.js"), encoding="utf-8").read()
        keys = _legend_keys_block(main)
        for entry in emit.LEGEND_SPEC:
            entry_id = entry[0]
            if entry_id in emit.LEGEND_SPEC_NO_LAYER:
                # A legend entry with no form of its own is shown with an
                # "always" badge rather than a switch, so it has no
                # LEGEND_KEYS row to draw anything. It is still declared, which
                # is what keeps a viewer from quietly losing the row.
                self.assertNotRegex(keys, rf"\n  {entry_id}: \{{")
                continue
            self.assertRegex(keys, rf"\n  {entry_id}: \{{", f"LEGEND_KEYS has no row for {entry_id}")

    def test_the_no_layer_set_is_declared_and_disjoint_from_the_layered_ones(self):
        from analyzer import emit

        ids = [entry[0] for entry in emit.LEGEND_SPEC]
        self.assertEqual(len(ids), len(set(ids)), "a duplicate legend id")
        for entry_id in emit.LEGEND_SPEC_NO_LAYER:
            self.assertIn(entry_id, ids, f"{entry_id} is declared no-layer but is not a legend entry")
        main = open(os.path.join(ROOT, "viewer", "js", "main.js"), encoding="utf-8").read()
        keys = _legend_keys_block(main)
        for entry_id in emit.LEGEND_SPEC_NO_LAYER:
            self.assertNotRegex(keys, rf"\n  {entry_id}: \{{")

    def test_every_manifest_flag_the_viewer_reads_is_emitted(self):
        """Every `manifest.flags.<key>` the viewer reads must be a key `RepoFlags.to_dict` emits (#129).

        The viewer gates geometry on `manifest.flags` (`city.js` `flag(...)`/`lensColour`,
        `detail.js` `flags.*`, `inspector.js`, `main.js`). `RepoFlags.to_dict()` is the
        emitted key set (`emit.py:2051` writes it verbatim as `manifest.flags`). A read of a
        key the emitter never writes is permanently falsy, so the layer it gates is dead on
        every city while the legend beside it (driven by `emit.py::_enable_map`, which maps
        `centrality` onto the `downtown` legend id) still claims it is on -- #129 read
        `flags.downtown` in `city.js`/`detail.js` while the analyzer emits `centrality`.
        This pins the same contract from the reader's side: scan the viewer for flag reads
        and require each one to be emitted. Dynamic reads (`manifest.flags[name]`,
        `flags[section.flag]`) are live keys only when their argument is a literal key set:
        the `flag('...')` calls and the `HEALTH_SECTIONS` `flag: '...'` values are collected
        here, and a non-literal dynamic read with no literal anywhere would leave the set
        empty and fail the floor below rather than pass vacuous.
        """
        from analyzer.metrics import RepoFlags

        emitted = set(RepoFlags().to_dict())
        self.assertIn("centrality", emitted, "the downtown gating flag itself must be emitted")
        viewer_dir = os.path.join(ROOT, "viewer", "js")
        read = set()
        for dirpath, _dirs, files in os.walk(viewer_dir):
            for fname in files:
                if not fname.endswith(".js"):
                    continue
                with open(os.path.join(dirpath, fname), encoding="utf-8") as fh:
                    text = fh.read()
                # Strip comments so prose naming a flag (`flags.churn` in a comment,
                # `flags.to_dict()` at city.js:887) is not read as code.
                text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
                text = re.sub(r"(?m)^\s*//.*$", "", text)
                text = re.sub(r"(?<!:)//[^\n]*", "", text)
                for match in re.finditer(r"\bflags\.([A-Za-z_][A-Za-z0-9_]*)", text):
                    read.add(match.group(1))
                for match in re.finditer(r"\bflag\(\s*['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\s*\)", text):
                    read.add(match.group(1))
                for match in re.finditer(r"\bflag:\s*['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]", text):
                    read.add(match.group(1))
        # `flags` on its own is also the name of the filter-help key list
        # (main.js `flags.filter(...)`) and of the index `flags` bitmask
        # column; neither is a manifest read. The filter-help list's only
        # `.<method>` shape the scan collects is `.filter`, excluded here so
        # the scan stays a scan of manifest reads.
        read.discard("filter")
        self.assertGreaterEqual(
            len(read), 10,
            "only %d viewer flag reads found; a floor keeps this from passing on an empty scan" % len(read),
        )
        unread = sorted(read - emitted)
        self.assertEqual(
            unread, [],
            "viewer reads manifest flag key(s) %s that RepoFlags.to_dict never emits, "
            "so the layers they gate can never turn on" % unread,
        )

    def test_no_layer_descriptions_still_complete_the_design_law(self):
        """"X looks like Y because Z" -- including the rows that draw nothing."""
        from analyzer import emit

        for entry in emit.LEGEND_SPEC:
            entry_id, label, unit, group, description = entry
            if entry_id not in emit.LEGEND_SPEC_NO_LAYER:
                continue
            self.assertIn(" because ", description, f"{entry_id} states a fact, not a reason")
            self.assertTrue(label.strip(), entry_id)
            self.assertTrue(unit.strip(), entry_id)
            self.assertIn(group, ("Size & shape", "Ground", "Construction & time", "People", "Civic", "Health", "Structure"), entry_id)


# --- IMP-023 (#62): every LEGEND_KEYS target still exists in the renderer ----
#
# `LEGEND_KEYS` in viewer/js/main.js:267 names each switchable layer by string:
# `target` (plus `meshes` for a row owning more than one cluster). Nothing
# checked those names still exist, so renaming a cluster in the renderer left a
# legend row whose switch silently did nothing while the text still promised a
# visual encoding. `MirrorTests` above proves every LEGEND_SPEC id HAS a row;
# this proves the row's target still resolves on the renderer's side.
#
# Measured at HEAD 0fbe75e (re-counted from source, not copied from the issue):
# 53 entries, 34 carry a `target:` (34 distinct -- no two rows share one),
# 2 carry `meshes:` extras (`harbour-gantries`, `grade-masts`), 14 are
# `kind: null` and carry no target at all -- they name no layer and are
# excluded by construction (the count is over rows WITH a target field, so a
# null-kind row gaining a target moves the pin). The issue body pins "34";
# the Selector's "37 raw `target:` hits" in main.js is the whole file (37 =
# 34 LEGEND_KEYS + spec.target/name + target:null at :4346), not the table.
#
# Searched set (deliberate deviation from the body's literal file list, proved
# by grep at HEAD -- where each target REALLY lives):
#
#   * `viewer/js/city.js` -- every mesh/archetype target (mesh.name, budget
#     tables, WINDOWED/PAINTED sets) and both `meshes` extras.
#   * `viewer/js/parts/*.js` -- verbatim occurrences for some mesh names
#     (e.g. `scaffolding` in construction.js) but no target is unique to a
#     parts file; included because the body names it and a rename there counts.
#   * `viewer/js/selection.js` -- every overlay target (`_mesh(...)` names,
#     `` `impact-rings-${i+1}` `` template prefix, `plan-flows` group).
#   * `viewer/js/labels.js` -- ONLY for the one documented exception below.
#
# Exception -- `grade-badges` (grades target): it is the ONLY target that does
# not appear verbatim anywhere in city.js/parts/selection.js (verified by grep
# over the whole viewer tree: zero hits outside main.js). It is not a mesh
# name: `main.js::applyHiddenLayers` routes overlay targets to
# `context.overlay.setLayerVisible(spec.target, on)` (a no-op walk for this
# name -- no selection child starts with it) and switches the actual DOM
# badges through `context.labels.setGradesShown(...)` by LEGEND ID, while
# `labels.js` draws the class `grade-badge` (singular). So the switch works
# via id, not via the target string -- a dead-string quirk, not a dead switch
# (self-test `legend-switch-drives-geometry` flips it and watches the masts).
# Searching labels.js for `grade-badges` would pass vacuously on nothing, so
# the test pins the exception to its one row and proves the live path in
# labels.js instead: `setGradesShown` + the `grade-badge` class both present.
# If `grade-badges` ever becomes a real mesh name, it must leave the exception
# set in the same commit or the "exactly one exceptional row" floor fails.
#
# Dynamic forms the verbatim substring still catches: `impact-rings` occurs as
# a template prefix and in selection.js's header comment; `district-links`
# and `import-lines` occur as `district-links-out`/`import-lines-out`
# prefixes. The gate is the documented intent (a renderer rename kills the
# pin), and a substring that survives only in a comment still fails the
# sample-pair mutation below only when the code occurrence is renamed too --
# the mutation proves the detector reads both occurrences' text together.
#
# The searched set is closed and enumerated (no glob-everything): city.js,
# selection.js, the seven parts/*.js files, plus labels.js for the exception
# proof only. Adding a renderer file without adding it here is exactly the
# drift this closes -- and the pinned count (34 distinct targets) fails loudly
# if a row is added without its target existing.

_LEGEND_TARGET_FILES = (
    os.path.join("viewer", "js", "city.js"),
    os.path.join("viewer", "js", "selection.js"),
)
_LEGEND_TARGET_PARTS = tuple(
    os.path.join("viewer", "js", "parts", name)
    for name in (
        "beacons.js",
        "civic.js",
        "construction.js",
        "health.js",
        "massing.js",
        "parks.js",
        "structure.js",
    )
)
#: The one row whose `target` is an id-routed DOM label, not a mesh name.
#: Pinned by id so a second phantom target cannot smuggle itself in.
_LEGEND_PHANTOM_TARGET = {"grades": "grade-badges"}
_PINNED_DISTINCT_LEGEND_TARGETS = 34


def _legend_keys_block(source: str) -> str:
    """The `LEGEND_KEYS` literal, sliced the way `MirrorTests` slices it."""
    start = source.index("const LEGEND_KEYS = {")
    return source[start : source.index("};", start)]


_LEGEND_ENTRY = re.compile(r"\n  ([a-z_]+): \{([^\n]*)\}")


def _legend_targets(block: str) -> "dict[str, tuple[str | None, list[str]]]":
    """`(id, kind, [target, *meshes])` per LEGEND_KEYS row carrying a `target:`.

    One row is one line in the table today. The kind is read off the same line
    so `kind: null` rows (which carry no `target:`) are excluded by
    construction, not by a hand-kept id list.
    """
    rows = {}
    for entry_id, rest in _LEGEND_ENTRY.findall(block):
        match = re.search(r"target:\s*'([^']+)'", rest)
        if not match:
            continue
        names = [match.group(1)]
        meshes = re.search(r"meshes:\s*\[([^\]]*)\]", rest)
        if meshes:
            names += re.findall(r"'([^']+)'", meshes.group(1))
        rows[entry_id] = (names[0], names[1:])
    return rows


def _legend_target_source() -> str:
    """Concatenated source of the renderer modules the targets live in."""
    parts = []
    for rel in _LEGEND_TARGET_FILES + _LEGEND_TARGET_PARTS:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
            parts.append(fh.read())
    return "\n".join(parts)


def _missing_legend_targets(rows, source: str, phantom=_LEGEND_PHANTOM_TARGET) -> "list[str]":
    """Targets (with their row id) absent verbatim from `source`, phantom-exempt."""
    missing = []
    for entry_id, (target, meshes) in sorted(rows.items()):
        if phantom.get(entry_id) == target:
            continue
        for name in (target, *meshes):
            if name not in source:
                missing.append(f"{entry_id}: target {name!r}")
    return missing


class LegendTargetExistsTests(unittest.TestCase):
    """IMP-023 (#62): a LEGEND_KEYS target renamed in the renderer fails here.

    The body searched city.js + parts/*.js + selection.js verbatim. At HEAD
    33 of 34 targets satisfy that literally; `grades`/`grade-badges` does not
    (it is routed by legend id to `labels.js::setGradesShown`, class
    `grade-badge`). The test therefore keeps the body's closed set for mesh
    and overlay names, pins that ONE exception by id with its live path proved
    in labels.js, and pins the distinct-target count over ALL rows carrying a
    `target:` -- null-kind rows carry none and are excluded by construction.
    """

    def _rows(self):
        with open(os.path.join(ROOT, "viewer", "js", "main.js"), encoding="utf-8") as fh:
            return _legend_targets(_legend_keys_block(fh.read()))

    def test_every_legend_target_exists_in_the_renderer(self):
        rows = self._rows()
        self.assertTrue(rows, "no LEGEND_KEYS target parsed -- the slicing changed")
        source = _legend_target_source()
        # Floor: the searched set must be the files the body names, so an empty
        # or moved glob cannot pass vacuously.
        for rel in _LEGEND_TARGET_FILES + _LEGEND_TARGET_PARTS:
            self.assertIn(rel.replace(os.sep, "/"), (
                "viewer/js/city.js",
                "viewer/js/selection.js",
                "viewer/js/parts/beacons.js",
                "viewer/js/parts/civic.js",
                "viewer/js/parts/construction.js",
                "viewer/js/parts/health.js",
                "viewer/js/parts/massing.js",
                "viewer/js/parts/parks.js",
                "viewer/js/parts/structure.js",
            ), rel)
        missing = _missing_legend_targets(rows, source)
        self.assertEqual(
            missing, [],
            "LEGEND_KEYS target(s) no longer exist verbatim in city.js/parts/*.js/selection.js: %s"
            % ", ".join(missing),
        )

    def test_distinct_target_count_is_pinned(self):
        rows = self._rows()
        distinct = {target for target, _meshes in rows.values()}
        self.assertEqual(
            len(distinct), _PINNED_DISTINCT_LEGEND_TARGETS,
            "distinct LEGEND_KEYS targets moved: %d (pinned %d); a row was added, "
            "removed, or given a second name -- re-measure and re-pin deliberately"
            % (len(distinct), _PINNED_DISTINCT_LEGEND_TARGETS),
        )
        # No two rows share a target today; a collision would silently alias
        # two switches onto one mesh.
        self.assertEqual(
            len(rows), len(distinct),
            "two LEGEND_KEYS rows now share one target: %s" % sorted(distinct),
        )

    def test_the_grade_badges_phantom_is_exactly_one_row_and_routed_by_id(self):
        rows = self._rows()
        self.assertEqual(rows.get("grades"), ("grade-badges", ["grade-masts"]))
        self.assertEqual(_LEGEND_PHANTOM_TARGET, {"grades": "grade-badges"})
        # Its mesh half is a real verbatim target.
        self.assertIn("grade-masts", _legend_target_source())
        # Its DOM half is routed by legend id, not by the target string:
        # labels.js owns `setGradesShown` and the `grade-badge` class.
        with open(os.path.join(ROOT, "viewer", "js", "labels.js"), encoding="utf-8", errors="replace") as fh:
            labels = fh.read()
        self.assertIn("setGradesShown", labels)
        self.assertIn("grade-badge", labels)
        # And the phantom name really is absent from the mesh set, so the
        # exception is proved necessary rather than decorative.
        self.assertNotIn("grade-badges", _legend_target_source())

    def test_a_renamed_target_is_caught_over_a_sample_pair(self):
        """Criterion 3: rename one target in the searched source; the gate fires.

        A sample pair spanning both halves of the searched set: a city.js mesh
        (`cranes`) and a selection.js overlay (`import-lines`). The mutation is
        applied to the source string the gate reads; the detector must name the
        renamed target and must not name the untouched one.
        """
        source = _legend_target_source()
        rows = self._rows()
        self.assertEqual(_missing_legend_targets(rows, source), [], "undrifted source must pass first")
        for sample in ("cranes", "import-lines"):
            self.assertIn(sample, source, sample)
            # Rename every occurrence: a cluster name is repeated across the
            # budget table and its `mesh.name` assignment, so one hit is not
            # the rename a renderer edit makes. The replacement must not
            # CONTAIN the old name either (`cranes-renamed` still reads as
            # `cranes` to a substring gate), so it goes to a disjoint token.
            mutated = source.replace(sample, "renamed-cluster")
            missing = _missing_legend_targets(rows, mutated)
            self.assertTrue(
                any(sample in entry for entry in missing),
                "renaming %r did not trip the gate; missing=%s" % (sample, missing),
            )


class Flag2MirrorTests(unittest.TestCase):
    """The `flags2` contract (IMP-006); `facets.js:48-56` points here for the check.

    `MirrorTests` above only samples three names out of the first mask, and
    `test_deeper.ContractTests` compares the first mask as a *set* of bit
    indices, so neither would notice a name added to the second mask and missed
    in the viewer, a bit swapped between two `flags2` names, or the second mask
    emptied. These read both structures whole.
    """

    def _both_sides(self):
        from analyzer import emit

        with open(os.path.join(ROOT, "viewer", "js", "facets.js"), encoding="utf-8") as fh:
            facets = fh.read()
        return _flag2_from_emit(emit), _flag2_from_facets(facets)

    def test_every_flag2_bit_is_the_bit_the_viewer_reads(self):
        python, viewer = self._both_sides()
        _assert_flag2_agree(python, viewer)
        self.assertGreaterEqual(
            len(python),
            3,
            "the emitter now has %d FLAG2_* bits; a floor of three keeps this check from "
            "passing on a table that was emptied or truncated" % len(python),
        )

    def test_bit_31_is_reserved_in_the_flags2_pair(self):
        from analyzer import emit

        python, viewer = self._both_sides()
        for key, index in python:
            self.assertLessEqual(index, FLAG2_MAX_BIT, f"FLAG2_* hands out bit 31 for {key}")
        for key, index in viewer:
            self.assertLessEqual(index, FLAG2_MAX_BIT, f"FLAG_BITS2 hands out bit 31 for {key}")
        # The first mask has the same ceiling, and nothing in it may reach bit 31
        # either. `test_deeper.ContractTests` compares it as a set, so it catches a
        # bit 31 on one side only; this is the statement that neither side has it.
        for name, value in vars(emit).items():
            if name.startswith("FLAG_") and isinstance(value, int) and not isinstance(value, bool):
                self.assertNotEqual(value, 1 << 31, f"{name} is the sign bit, unusable in the browser")

    def test_every_drift_the_two_sides_could_develop_is_caught(self):
        """The check is only worth having if it fails, so it is run over drift."""
        agree = [("zombie", 0), ("revertheavy", 1), ("solefloor", 2)]
        _assert_flag2_agree(agree, list(agree))  # the undrifted case must pass, or nothing below means anything
        added_here = agree + [("newflag", 3)]
        drifts = {
            "a flag added to the emitter but not the viewer": (added_here, agree),
            "a flag added to the viewer but not the emitter": (agree, added_here),
            "a name spelled differently in the viewer": (agree, [("zombie", 0), ("revertheavy", 1), ("sole_floor", 2)]),
            "two flags' bits swapped": (agree, [("zombie", 1), ("revertheavy", 0), ("solefloor", 2)]),
            "a bit renumbered in the viewer only": (agree, [("zombie", 0), ("revertheavy", 1), ("solefloor", 3)]),
            "a bit renumbered in the emitter only": ([("zombie", 0), ("revertheavy", 1), ("solefloor", 4)], agree),
            "one bit given to two flags in the viewer": (agree, [("zombie", 0), ("revertheavy", 0), ("solefloor", 2)]),
            "one bit given to two flags in the emitter": ([("zombie", 0), ("revertheavy", 0), ("solefloor", 2)], agree),
            "bit 31 handed out": ([("zombie", 0), ("revertheavy", 1), ("solefloor", 31)], agree),
            "the flags listed out of order": (agree, [("revertheavy", 1), ("zombie", 0), ("solefloor", 2)]),
            "the viewer's table emptied": (agree, []),
            "the emitter's table emptied": ([], agree),
        }
        for drift, (python, viewer) in drifts.items():
            with self.subTest(drift=drift):
                with self.assertRaises(AssertionError):
                    _assert_flag2_agree(python, viewer)

    def test_the_flags2_bits_already_shipped_keep_their_numbers(self):
        """The one drift a two-table comparison cannot see: both edited together.

        `city.json` is a wire format and `flags2` is on it, so a bit that moves
        is a format break for every city already on disk, whatever the two
        tables say today. A new flag is added at the next free index; these
        three never move. (The same freeze `test_emit` holds over the first 21
        columns of `INDEX_COLUMNS`.)
        """
        from analyzer import emit

        shipped = (("FLAG2_ZOMBIE", 0), ("FLAG2_REVERT_HEAVY", 1), ("FLAG2_SOLE_FLOOR", 2))
        for name, index in shipped:
            self.assertTrue(hasattr(emit, name), f"{name} was renamed; flags2 is a wire format")
            self.assertEqual(getattr(emit, name), 1 << index, name)
        self.assertEqual(
            _flag2_from_emit(emit)[: len(shipped)],
            [(_flag2_key(name), index) for name, index in shipped],
            "a flags2 bit was renumbered",
        )

    def test_a_flag2_constant_that_is_not_one_bit_is_rejected(self):
        module = type("module", (), {"FLAG2_ZOMBIE": 1 << 0, "FLAG2_REVERT_HEAVY": (1 << 1) | (1 << 4), "NOT_A_FLAG": 3})
        with self.assertRaises(AssertionError):
            _flag2_from_emit(module)

    def test_a_flag_bits2_entry_that_is_not_one_bit_is_rejected(self):
        text = "export const FLAG_BITS2 = {\n  zombie: 1 << 0,\n  revertheavy: 1 << 1,\n  broken: 1 << 1 | 1 << 2,\n};\n"
        with self.assertRaises(AssertionError):
            _flag2_from_facets(text)


class BootManifestGuardTests(unittest.TestCase):
    """Every unguarded manifest read on the boot path stays guarded (#15).

    The boot path is `main.js::boot` plus what it calls before the first
    frame: `maxHeightOf`, `rebuildCity`/`createImpostors`, `renderGuide`
    (→ Health → `mainSequencePlot`) and `renderTitle`, and the sites the
    viewer's own self-test reaches immediately after boot (`teleportTo` to a
    district, tour `stopPlan`, minimap navigate, the district panels in
    `detail.js`/`inspector.js`). A bare `manifest.camera.far` writes
    `undefined` into the projection matrix on a partial manifest and NaNs
    every frame; a bare `d.skyline.maxHeight` throws TypeError the same way;
    and a spread into `Math.max` over an unbounded district/row list throws
    RangeError once the city is large enough (#15 was filed for camera +
    maxHeightOf; the inventory below is the full boot set, so a sibling
    cannot regress while a filed site stays fixed). Placement is here, not
    `test_architecture.py`, because this module already owns the
    emit↔viewer mirror lane (`MirrorTests`, `Flag2MirrorTests`): it reads
    whole viewer files and pins what the emitter writes against what the
    viewer dereferences. `test_architecture.py` builds analyzer fixtures;
    this pins the JS reader's side of the same wire format.
    """

    _FILES = ("main.js", "city.js", "tour.js", "detail.js", "inspector.js", "cameras.js")

    def _viewer(self, name):
        with open(os.path.join(ROOT, "viewer", "js", name), encoding="utf-8") as fh:
            return fh.read()

    @staticmethod
    def _code(text):
        # Strip comments so prose naming a bare read is not read as code.
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        text = re.sub(r"(?m)^\s*//.*$", "", text)
        return re.sub(r"(?<!:)//[^\n]*", "", text)

    def _all_code(self):
        return {name: self._code(self._viewer(name)) for name in self._FILES}

    def test_no_bare_camera_far_or_fov_assignment_remains(self):
        main = self._all_code()["main.js"]
        # The issue's prescribed shape: neither line is a bare assignment.
        self.assertNotRegex(main, r"camera\.far\s*=\s*manifest\.camera\.far\b")
        self.assertNotRegex(main, r"camera\.fov\s*=\s*manifest\.camera\.fov\b")
        # And the guarded form it prescribes is present with a finite check, so
        # a non-finite (or absent) field leaves the camera's own default alone.
        self.assertRegex(main, r"const cameraSpec = manifest\.camera \|\| \{\};")
        self.assertRegex(main, r"Number\.isFinite\(cameraSpec\.far\)")
        self.assertRegex(main, r"Number\.isFinite\(cameraSpec\.fov\)")
        # The precedent itself must stay finite-safe: `easeFov` eases toward
        # the manifest fov every frame, so a non-finite one would NaN the
        # projection even after boot left the field alone.
        self.assertRegex(main, r"Number\.isFinite\(state\.source\.manifest\.camera\.fov\)")
        # `setFromManifest` dereferences eye/target, so boot must not call it
        # with a possibly-empty spec: the call stays behind the array guard.
        self.assertRegex(main, r"Array\.isArray\(cameraSpec\.eye\) && Array\.isArray\(cameraSpec\.target\)")
        self.assertRegex(main, r"context\.fly\.setFromManifest\(cameraSpec\)")
        self.assertNotRegex(main, r"setFromManifest\(manifest\.camera\)")

    def test_max_height_of_loops_without_spread_or_bare_skyline(self):
        main = self._all_code()["main.js"]
        start = main.index("function maxHeightOf(manifest) {")
        body = main[start : main.index("\n}", start) + 2]
        self.assertNotIn("...", body, "maxHeightOf must not spread an unbounded district list into Math.max")
        self.assertNotRegex(body, r"(?<![\w.])d\.skyline\.maxHeight\b")
        self.assertRegex(body, r"for \(const district of")
        self.assertRegex(body, r"Number\.isFinite\(height\)")
        # district.skyline may only be read behind its own guard on this line.
        self.assertRegex(body, r"district && district\.skyline \? district\.skyline\.maxHeight")

    def test_every_formerly_bare_skyline_site_is_guarded(self):
        code = self._all_code()
        # Each entry: (file, the guarded shape that must be present). A bare
        # `district.skyline.maxHeight` / `target.district.skyline.maxHeight`
        # with no `skyline ||` / guard on the same statement fails below.
        guarded_shapes = {
            "main.js": [
                r"district && district\.skyline && Number\.isFinite\(district\.skyline\.maxHeight\)",
                r"const skyline = \(target\.district \|\| \{\}\)\.skyline",
                r"\(\(district\.skyline \|\| \{\}\)\.maxHeight",
            ],
            "tour.js": [
                r"const skyline = \(district \|\| \{\}\)\.skyline",
                r"Number\.isFinite\(skyline\.maxHeight\)",
            ],
            "city.js": [
                r"const skyline = district\.skyline \|\| \{\};",
                r"Number\.isFinite\(skyline\.maxHeight\)",
            ],
            "detail.js": [r"\(\(district\.skyline \|\| \{\}\)\.maxHeight\)"],
            "inspector.js": [r"\(\(district\.skyline \|\| \{\}\)\.maxHeight\)"],
        }
        for name, shapes in guarded_shapes.items():
            for shape in shapes:
                self.assertRegex(code[name], shape, f"{name} lost its skyline guard: {shape}")
        # No unguarded statement remains anywhere in the boot set: every
        # `.skyline.maxHeight` read is either behind `skyline &&` / a filter
        # guard, or through a `(…skyline || {})` local. The grade-mast filter
        # (`d.skyline &&`) is the guard for its own loop body below it, so the
        # window for that one reaches back to the filter line; every other
        # site must carry its guard on its own statement.
        allowed = (
            r"(?:skyline &&|d\.skyline &&|district\.skyline \?|Number\.isFinite\(|\(\(district\.skyline \|\|)"
        )
        for name, text in code.items():
            for match in re.finditer(r"\.skyline\.maxHeight", text):
                window = text[max(0, match.start() - 90) : match.start()]
                if re.search(r"district\.score / 100", window):
                    # The grade-mast loop body: its filter ~620 chars above
                    # is the guard, so the window reaches back to that line.
                    self.assertRegex(
                        text[max(0, match.start() - 700) : match.start()],
                        r"d\.skyline && d\.skyline\.maxHeight > 0",
                        f"{name}: grade-mast read lost its filter guard",
                    )
                    continue
                self.assertRegex(
                    window, allowed,
                    f"{name}: unguarded .skyline.maxHeight near ...{window[-60:]!r}",
                )

    def test_boot_spreads_over_unbounded_lists_are_looped(self):
        code = self._all_code()
        # mainSequencePlot sizes its dots from one row per district; it is
        # drawn at boot via renderGuide -> renderHealth.
        main = code["main.js"]
        start = main.index("function mainSequencePlot(")
        body = main[start : main.index("\n  return svg;", start)]
        self.assertNotRegex(body, r"Math\.max\(1, \.\.\.rows\.map")
        self.assertRegex(body, r"for \(const \[id\] of rows\)")
        # renderTitle reads stats/meta unconditionally at boot.
        start = main.index("function renderTitle() {")
        body = main[start : main.index("\n}", start) + 2]
        self.assertRegex(body, r"const stats = manifest\.stats \|\| \{\}")
        self.assertRegex(body, r"const meta = manifest\.meta \|\| \{\}")
        self.assertRegex(body, r"meta\.noiseExcluded")
        self.assertNotRegex(body, r"(?<![\w.])manifest\.meta\.noiseExcluded")
        # boot() sizes the resident set from meta.buildingCount before any
        # frame: a partial manifest without meta must not throw there.
        self.assertRegex(main, r"const buildingCount = \(manifest\.meta \|\| \{\}\)\.buildingCount;")
        self.assertNotRegex(main, r"manifest\.meta\.buildingCount")
        # renderGuide (boot) reads stats.notes, and the self-test reads
        # stats.authors: both must survive a manifest with no stats block.
        self.assertRegex(main, r"\(\(manifest\.stats \|\| \{\}\)\.notes \|\| \[\]\)")
        self.assertRegex(main, r"\(\(manifest\.stats \|\| \{\}\)\.authors \|\| \[\]\)\[0\]")
        self.assertNotRegex(main, r"manifest\.stats\.(notes|authors)\b")

    def test_finished_guards_the_emitter_already_guarantees_stay(self):
        """Presence-guarded additive keys are not re-derived (#15 scope).

        `manifest.harbour`/`streetNames` are drawn/resolved, never derived:
        `_addHarbour` returns early without slots and the street plates and
        labels read `manifest.streetNames || []`. Pin that they stay guarded
        (and stay draws, not derivations from bounds/district lists).
        """
        city = self._code(self._viewer("city.js"))
        labels = self._code(self._viewer("labels.js"))
        self.assertRegex(city, r"if \(!harbour \|\| !harbour\.slots")
        self.assertRegex(city, r"const pairs = manifest\.streetNames \|\| \[\];")
        self.assertRegex(labels, r"manifest\.streetNames \|\| \[\]")
        # Bounds are bare-but-safe: the emitter always writes bounds
        # (`emit.py` manifest literal), so city.js/main.js destructuring them
        # is proven, not hopeful. Pin the emitter side so the proof has a
        # load-bearing half.
        with open(os.path.join(ROOT, "analyzer", "emit.py"), encoding="utf-8") as fh:
            emit = fh.read()
        self.assertIn('"bounds": [', emit)
        self.assertIn('"camera": _camera(', emit)


class DetailPageGuardTests(unittest.TestCase):
    """IMP-068 (#17): `detail.html` rejects a non-numeric id and owns its title.

    Placed here, not `test_architecture.py`, for the same reason as
    `BootGuardTests` above: this pins the JavaScript reader's side of the wire
    (whole viewer-file source assertions), while `test_architecture.py`
    builds analyzer fixtures. The issue's prescription asserts the building
    branch; these extend it to both parameters and both not-found branches,
    as the acceptance criteria require. `?d=` stays a numeric district id:
    what the parameter should accept semantically is #119's open decision,
    and nothing here decides it.
    """

    def _detail(self):
        with open(os.path.join(ROOT, "viewer", "js", "detail.js"), encoding="utf-8") as fh:
            return fh.read()

    def _slice(self, source, marker, end_marker):
        start = source.index(marker)
        return source[start : source.index(end_marker, start)]

    def _boot(self):
        return self._slice(self._detail(), "async function boot()", "// Only auto-run when loaded")

    def _assert_not_found_sets_title(self, marker, end_marker, branch, subject):
        body = self._slice(self._detail(), marker, end_marker)
        window = body[body.index(branch) : body.index(branch) + 600]
        self.assertIn(
            "title.textContent",
            window,
            "the %s not-found branch returns without setting title.textContent, "
            "so #detail-title survives as 'loading…'" % subject,
        )
        self.assertLess(
            window.index("title.textContent"),
            window.index("return;"),
            "the %s not-found branch returns before setting its title" % subject,
        )

    def test_boot_guards_both_ids_with_isinteger_before_any_render(self):
        boot = self._boot()
        squashed = re.sub(r"\s+", " ", boot)
        first_render = min(
            boot.index("renderBuilding(source,"),
            boot.index("renderDistrict(source,"),
        )
        for guard in ("Number.isInteger(buildingId)", "Number.isInteger(districtId)"):
            self.assertIn(guard, squashed, "boot() never applies %s" % guard)
            self.assertLess(
                boot.index(guard),
                first_render,
                "boot() applies %s only after a render branch is entered" % guard,
            )

    def test_boot_rejects_a_non_integer_id_with_the_link_message(self):
        boot = self._boot()
        self.assertIn(
            "That link does not name a building in this city",
            boot,
            "a rejected ?b= does not render the prescribed refusal",
        )
        self.assertIn(
            "That link does not name a district in this city",
            boot,
            "a rejected ?d= does not render the parallel refusal",
        )
        self.assertEqual(
            boot.count("title.textContent = 'Not found'"),
            2,
            "each rejected-id branch must set its own title (building and district), "
            "or #detail-title survives as 'loading…'",
        )

    def test_render_building_not_found_sets_its_title_before_returning(self):
        self._assert_not_found_sets_title(
            "export async function renderBuilding(",
            "export async function renderDistrict(",
            "if (!row)",
            "building",
        )

    def test_render_district_not_found_sets_its_title_before_returning(self):
        self._assert_not_found_sets_title(
            "export async function renderDistrict(",
            "async function unlockFlow(",
            "if (!district)",
            "district",
        )


if __name__ == "__main__":
    unittest.main()
