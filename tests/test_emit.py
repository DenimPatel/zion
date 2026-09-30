"""Emit tests: the output is a self-contained website, and indices resolve."""

from __future__ import annotations

import base64
import json
import os
import random
import subprocess
import unittest

from support import (
    TempRepoCase,
    git_commit,
    load_manifest,
    make_repo,
    read_bytes,
    read_json,
    read_string_table,
    read_text,
)

from analyzer.emit import LEGEND_SPEC as _LEGEND
from analyzer.walk import FileWalker


def _write(repo: str, rel: str, body: str) -> None:
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path) or repo, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)


def _init(repo: str) -> None:
    os.makedirs(repo)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)


def _branchy(name: str, decisions: int = 16) -> str:
    """One function with enough decision points to count as branch-heavy."""
    return f"def {name}(v):\n" + "".join(
        f"    if v == {i}:\n        return {i}\n" for i in range(decisions)
    ) + "    return -1\n"


def _carry_repo(repo: str) -> str:
    """A city with one right answer for each carried field.

    Four birth dates so there is an oldest quarter; `old/orphan.py` reaches
    nobody and is covered by no test (the one zombie); `old/keep.py` is
    reverted twice out of five commits; `old/used.py` is written half by each of
    two people; `app/user.py` has a floor its test names and a branch-heavy one
    it does not.
    """
    _init(repo)
    _write(repo, "README.md", "# The emitter\n\nA city for repositories.\n")
    _write(repo, "old/__init__.py", "")
    _write(repo, "old/orphan.py", "def orphan_helper():\n    return 1\n")
    _write(repo, "old/used.py", "def used():\n    return 2\n")
    _write(repo, "old/keep.py", "def keep():\n    return 3\n\n\ndef keep_too():\n    return 4\n")
    _write(repo, "app/__init__.py", "")
    _write(
        repo,
        "app/user.py",
        "from old import used\n\n\ndef handle():\n    return used.used()\n\n\n" + _branchy("tangle_logic"),
    )
    _write(repo, "tests/__init__.py", "")
    _write(
        repo,
        "tests/test_user.py",
        "from app import user\n\n\ndef test_handle():\n    assert user.handle() == 2\n",
    )
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
    _write(repo, "old/keep.py", "def keep():\n    return 30\n\n\ndef keep_too():\n    return 4\n")
    _write(repo, "old/newest.py", "def newest():\n    return 4\n")
    git_commit(repo, "add the rest", date="2024-01-03T10:00:00+00:00")
    _write(repo, "old/keep.py", "def keep():\n    return 31\n\n\ndef keep_too():\n    return 4\n")
    git_commit(repo, "newest born", date="2024-01-05T10:00:00+00:00")
    _write(repo, "old/keep.py", "def keep():\n    return 32\n\n\ndef keep_too():\n    return 4\n")
    git_commit(repo, 'Revert "add the cache"', date="2024-01-06T10:00:00+00:00")
    _write(repo, "old/keep.py", "def keep():\n    return 33\n\n\ndef keep_too():\n    return 4\n")
    git_commit(repo, "revert: back out the flag", date="2024-01-07T10:00:00+00:00")
    _write(repo, "old/used.py", "def used():\n    return 2\n\n\ndef extra():\n    return 20\n")
    git_commit(
        repo,
        "grace adds a function",
        author="Grace Hopper",
        email="grace@example.com",
        date="2024-01-08T10:00:00+00:00",
    )
    return repo


def _structure_repo(repo: str) -> str:
    """`pkg` imports only itself; `left` and `right` import only each other."""
    _init(repo)
    _write(repo, "pkg/__init__.py", "")
    _write(repo, "pkg/a.py", "from pkg import b\n\n\ndef a():\n    return b.b()\n")
    _write(repo, "pkg/b.py", "def b():\n    return 1\n")
    _write(repo, "left/__init__.py", "")
    _write(repo, "left/x.py", "from right import y\n\n\ndef x():\n    return y.y()\n")
    _write(repo, "right/__init__.py", "")
    _write(repo, "right/y.py", "from left import x\n\n\ndef y():\n    return x.x()\n")
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
    return repo


def _trade_repo(repo: str) -> str:
    """Third-party trade and a real entry point, so the harbour has customers."""
    _init(repo)
    _write(repo, "README.md", "# Trade city\n\nA later heading that must not win.\n")
    _write(repo, "requirements.txt", "requests>=2\n")
    _write(repo, "cli/__init__.py", "")
    _write(repo, "cli/main.py", "import requests\n\n\ndef main():\n    return requests.get\n")
    _write(repo, "cli/worker.py", "import requests\n\n\ndef work():\n    return 1\n")
    _write(repo, "web/app.js", "import React from 'react';\nexport const x = React;\n")
    _write(repo, "svc/__init__.py", "")
    _write(repo, "svc/client.py", "import requests\n\n\ndef get():\n    return requests.get\n")
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
    return repo


# The columns the query words are named after, in the order they were appended.
CARRIED_COLUMNS = (
    "doc", "own", "gini", "bus", "commits", "churn", "revert", "instab", "cyc", "zombie",
    "testfloors", "flags2",
)
# Everything that shipped before them, which the append-only contract freezes.
FROZEN_COLUMNS = [
    "id", "district", "archetype", "language", "ext", "name", "flags", "loc", "age", "heat", "path",
    "owner", "cx", "fanin", "fanout", "delta",
    "impact", "fixes", "trend", "debt", "depth",
]


class EmitTests(TempRepoCase):
    def _build(self, **kwargs):
        repo = make_repo(self.scratch())
        return self.build_city(repo, **kwargs)

    def test_viewer_is_installed_next_to_the_data(self):
        _analysis, _layout, result = self._build()
        out = result.out_dir
        for rel in (
            "index.html",
            "css/hud.css",
            "js/main.js",
            "js/city.js",
            "js/shapes.js",
            "js/facade.js",
            "js/loader.js",
            "js/cameras.js",
            "js/sky.js",
            "js/inspector.js",
            "vendor/three.module.js",
        ):
            self.assertTrue(os.path.exists(os.path.join(out, rel)), f"missing {rel}")

    def test_build_is_offline_capable(self):
        """The viewer must not reference a CDN: it has to work with no network."""
        _analysis, _layout, result = self._build()
        html = read_text(os.path.join(result.out_dir, "index.html"))
        self.assertNotIn("http://", html.replace("http://www.w3.org", ""))
        self.assertNotIn("https://", html)
        self.assertIn("./vendor/three.module.js", html)

    def test_string_table_round_trips_every_index(self):
        _analysis, _layout, result = self._build()
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        manifest = load_manifest(result.out_dir)

        # Every index the viewer will dereference must be in range.
        indices = []
        for district in manifest["districts"]:
            indices += [district["key"], district["name"], district["primaryLanguage"]]
            if district["readmeRel"] >= 0:
                indices.append(district["readmeRel"])
        for entry in manifest["legend"]:
            # Legend labels are literal schema text, not table indices.
            self.assertIsInstance(entry["label"], str)
            self.assertTrue(entry["label"])
        indices += manifest["stats"]["notes"]
        for row in manifest["stats"]["folders"]:
            indices.append(row["name"])
        for row in manifest["stats"]["largestFiles"]:
            indices.append(row["path"])

        self.assertTrue(indices)
        for index in indices:
            self.assertGreaterEqual(index, 0)
            self.assertLess(index, len(strings))
            self.assertNotEqual(strings[index], "")

    def test_manifest_geometry_is_plaintext_and_complete(self):
        _analysis, layout, result = self._build()
        manifest = load_manifest(result.out_dir)
        self.assertEqual(manifest["format"], "zion-city")
        self.assertEqual(len(manifest["districts"]), len(layout.districts))
        self.assertIn("skyline", manifest["districts"][0])
        self.assertIsNone(manifest["crypto"])
        self.assertFalse(manifest["meta"]["encrypted"])
        # The overview must be renderable from the manifest alone.
        for district in manifest["districts"]:
            self.assertGreater(district["skyline"]["maxHeight"], 0)
            self.assertGreater(district["buildings"], 0)

    def test_floor_offsets_are_within_the_source_blob(self):
        _analysis, _layout, result = self._build()
        for name in os.listdir(os.path.join(result.out_dir, "f")):
            if not name.endswith(".json"):
                continue
            detail = read_json(os.path.join(result.out_dir, "f", name))
            if detail.get("binary"):
                continue
            source_path = os.path.join(result.out_dir, "f", name.replace(".json", ".src"))
            if not os.path.exists(source_path):
                continue
            size = os.path.getsize(source_path)
            for floor in detail["floors"]:
                self.assertGreaterEqual(floor["srcOffset"], 0)
                self.assertLessEqual(floor["srcOffset"] + floor["srcLength"], size)
            self.assertEqual(detail["srcBytes"], size)

    def test_bridges_emitted_only_when_coupling_is_eligible(self):
        # A single bulk commit: coupling is disabled, no bridges.json.
        analysis, _layout, result = self._build()
        manifest = result.manifest
        self.assertFalse(manifest["flags"]["coupling"])
        self.assertIsNone(manifest["bridges"])
        self.assertFalse(os.path.exists(os.path.join(result.out_dir, "bridges.json")))

    def test_bridges_match_coupling_when_eligible(self):
        repo = self.scratch()
        make_repo(repo, commit=False)
        git_commit(repo, "one", date="2024-01-01T10:00:00+00:00")
        with open(os.path.join(repo, "alpha", "main.py"), "a", encoding="utf-8") as fh:
            fh.write("\n# tweak one\n")
        with open(os.path.join(repo, "README.md"), "a", encoding="utf-8") as fh:
            fh.write("\ntweak\n")
        git_commit(repo, "two", date="2024-02-01T10:00:00+00:00")
        with open(os.path.join(repo, "alpha", "main.py"), "a", encoding="utf-8") as fh:
            fh.write("# tweak two\n")
        with open(os.path.join(repo, "README.md"), "a", encoding="utf-8") as fh:
            fh.write("tweak again\n")
        git_commit(repo, "three", date="2024-03-01T10:00:00+00:00")

        analysis, _layout, result = self.build_city(repo)
        manifest = result.manifest
        self.assertTrue(manifest["flags"]["coupling"])
        self.assertEqual(manifest["bridges"], "bridges.json")
        bridges = read_json(os.path.join(result.out_dir, "bridges.json"))
        self.assertTrue(bridges)
        # Resolve building ids back to paths via the string table and district
        # chunks, and confirm the coupled pair from gitmeta is represented.
        id_to_path = {}
        for district in manifest["districts"]:
            chunk = read_json(os.path.join(result.out_dir, district["chunk"]))
            for building in chunk["buildings"]:
                id_to_path[building["id"]] = building["path"]
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        found = {
            frozenset((strings[id_to_path[a]], strings[id_to_path[b]]))
            for a, b, _count in bridges
        }
        self.assertIn(frozenset(("README.md", "alpha/main.py")), found)

    def test_top_churn_only_set_when_churn_is_eligible(self):
        analysis, _layout, result = self._build()
        # The tiny fixture is one bulk commit: too little history for churn.
        self.assertFalse(result.manifest["flags"]["churn"])
        for district in result.manifest["districts"]:
            chunk = read_json(os.path.join(result.out_dir, district["chunk"]))
            for building in chunk["buildings"]:
                self.assertFalse(building["topChurn"])

    def test_index_covers_every_building_with_matching_flags(self):
        _analysis, _layout, result = self._build()
        manifest = result.manifest
        self.assertEqual(manifest["index"], "index.json")
        self.assertEqual(manifest["extTable"], "ext.bin")
        cols = {name: i for i, name in enumerate(manifest["indexColumns"])}
        index_rows = read_json(os.path.join(result.out_dir, "index.json"))
        self.assertEqual(len(index_rows), manifest["stats"]["fileCount"])

        by_id = {}
        for district in manifest["districts"]:
            chunk = read_json(os.path.join(result.out_dir, district["chunk"]))
            for building in chunk["buildings"]:
                by_id[building["id"]] = building

        self.assertEqual(set(by_id), {row[cols["id"]] for row in index_rows})
        for row in index_rows:
            building = by_id[row[cols["id"]]]
            self.assertEqual(row[cols["district"]], building["district"])
            self.assertEqual(row[cols["archetype"]], building["archetype"])
            self.assertEqual(row[cols["loc"]], building["loc"])
            flags = row[cols["flags"]]
            self.assertEqual(bool(flags & (1 << 0)), building["isTest"])
            self.assertEqual(bool(flags & (1 << 1)), building["isDoc"])
            self.assertEqual(bool(flags & (1 << 2)), building["isBinary"])
            self.assertEqual(bool(flags & (1 << 3)), building["isRuin"])
            self.assertEqual(bool(flags & (1 << 4)), building["rows"] is not None)
            self.assertEqual(bool(flags & (1 << 5)), building["topChurn"])

    def test_extension_table_is_plaintext_even_when_encrypted(self):
        repo = make_repo(self.scratch())
        _analysis, _layout, result = self.build_city(
            repo,
            out_dir=os.path.join(self._tmp, "locked"),
            encrypt=True,
            passphrase="correct horse battery staple",
        )
        # A plain ZIONSTR1 table, not a ZIONENC1 frame -- extension filtering
        # must work before unlock, since an extension is not a filename.
        with open(os.path.join(result.out_dir, "ext.bin"), "rb") as fh:
            self.assertEqual(fh.read(8), b"ZIONSTR1")
        ext_table = read_string_table(os.path.join(result.out_dir, "ext.bin"))
        self.assertIn(".py", ext_table)

    def test_district_carries_path_segments_and_subfolders(self):
        _analysis, _layout, result = self._build()
        manifest = result.manifest
        by_key = {}
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        for district in manifest["districts"]:
            by_key[strings[district["key"]]] = district

        root = by_key["(root)"]
        self.assertEqual(root["pathSegments"], [])
        beta = by_key.get("beta")
        if beta is not None:
            self.assertEqual([strings[i] for i in beta["pathSegments"]], ["beta"])
            # beta/tests/test_pipeline.py sits one folder deeper than beta itself.
            names = {strings[g["name"]] for g in beta["subfolders"]}
            self.assertIn("tests", names)

    def test_index_path_column_matches_building_path(self):
        _analysis, _layout, result = self._build()
        manifest = result.manifest
        self.assertIn("path", manifest["indexColumns"])
        cols = {name: i for i, name in enumerate(manifest["indexColumns"])}
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        index_rows = read_json(os.path.join(result.out_dir, "index.json"))
        by_id = {}
        for district in manifest["districts"]:
            chunk = read_json(os.path.join(result.out_dir, district["chunk"]))
            for building in chunk["buildings"]:
                by_id[building["id"]] = building
        for row in index_rows:
            building = by_id[row[cols["id"]]]
            self.assertEqual(strings[row[cols["path"]]], strings[building["path"]])

    def test_single_file_build_installs_detail_page_and_index(self):
        repo = make_repo(self.scratch())
        _analysis, _layout, result = self.build_city(
            repo, out_dir=os.path.join(self._tmp, "multi"), single_file=False
        )
        self.assertTrue(os.path.exists(os.path.join(result.out_dir, "detail.html")))
        self.assertTrue(os.path.exists(os.path.join(result.out_dir, "js", "facets.js")))
        self.assertTrue(os.path.exists(os.path.join(result.out_dir, "js", "detail.js")))
        # The geometry assemblies live in a subdirectory, and the import graph
        # reaches them: a build that flattened or skipped `js/parts/` would serve
        # a viewer whose modules 404.
        self.assertTrue(
            os.path.exists(os.path.join(result.out_dir, "js", "primitives.js"))
        )
        self.assertTrue(
            os.path.exists(os.path.join(result.out_dir, "js", "parts", "beacons.js"))
        )
        self.assertTrue(
            os.path.exists(os.path.join(result.out_dir, "js", "parts", "parks.js"))
        )


class SingleFileTests(TempRepoCase):
    def test_single_file_inlines_everything(self):
        repo = make_repo(self.scratch())
        _analysis, _layout, result = self.build_city(
            repo, out_dir=os.path.join(self._tmp, "city"), single_file=True
        )
        self.assertIsNotNone(result.single_file_path)
        html = read_text(result.single_file_path)

        # No external requests at all: a file:// document cannot make them.
        self.assertNotIn('src="./js/main.js"', html)
        self.assertNotIn('href="./css/hud.css"', html)
        self.assertNotIn('"three": "./vendor/three.module.js"', html)
        self.assertIn("data:text/javascript;base64", html)
        self.assertIn("__ZION_PAYLOAD__", html)
        # The entry point is a dynamic import (so module-graph failures are
        # reportable) and the single-file build repoints it at the inlined map.
        self.assertIn("import('zion/main')", html)
        self.assertNotIn("import('./js/main.js')", html)
        # The embedded payload must decode back to the real city files.
        payload_json = html.split("window.__ZION_PAYLOAD__ = ", 1)[1].split(";</script>", 1)[0]
        payload = json.loads(payload_json)
        self.assertIn("city.json", payload)
        self.assertIn("strings.bin", payload)
        strings = base64.b64decode(payload["strings.bin"])
        self.assertEqual(strings[:8], b"ZIONSTR1")
        manifest = json.loads(base64.b64decode(payload["city.json"]))
        self.assertEqual(manifest["format"], "zion-city")
        # The facet index and its plaintext extension table travel with the
        # single-file bundle too, or the filter bar would 404 under file://.
        self.assertIn("index.json", payload)
        self.assertIn("ext.bin", payload)
        self.assertIn("zion/facets", html)
        self.assertIn("zion/detail", html)
        # Nested modules are inlined under their own path, and a nested import
        # is rewritten to that key rather than to a basename that could belong
        # to any file.
        self.assertIn("zion/primitives", html)
        self.assertIn("zion/parts/beacons", html)
        self.assertIn("zion/parts/parks", html)

    def test_module_specifiers_are_rewritten_to_import_map_keys(self):
        from analyzer.emit import _rewrite_module_specifiers

        source = "import { a } from './loader.js';\nimport * as THREE from 'three';\n"
        rewritten = _rewrite_module_specifiers(source)
        self.assertIn("from 'zion/loader'", rewritten)
        self.assertIn("from 'three'", rewritten)

        nested = "import { x } from './parts/beacons.js';\nimport { y } from '../primitives.js';\n"
        self.assertIn(
            "from 'zion/parts/beacons'", _rewrite_module_specifiers(nested, "")
        )
        self.assertIn(
            "from 'zion/primitives'", _rewrite_module_specifiers(nested, "parts")
        )

    def test_oversized_cities_are_refused_with_a_reason(self):
        from analyzer.emit import SINGLE_FILE_MAX_BUILDINGS

        self.assertEqual(SINGLE_FILE_MAX_BUILDINGS, 5000)
        # The refusal path is exercised for real by the 50k benchmark; here we
        # only pin the reason-free invariant that the threshold exists and is
        # not silently ignored.
        self.assertGreater(SINGLE_FILE_MAX_BUILDINGS, 0)


class IndexColumnTests(TempRepoCase):
    """The index is the whole-city query table: every column has to be there,
    named, the right type, and the same length as every other row."""

    def _build(self):
        return self.build_city(_carry_repo(self.scratch()), district_depth=1)

    def test_the_previous_columns_keep_their_names_and_places(self):
        from analyzer import emit

        _analysis, _layout, result = self._build()
        columns = result.manifest["indexColumns"]
        self.assertEqual(columns[: len(FROZEN_COLUMNS)], FROZEN_COLUMNS)
        self.assertEqual(columns[len(FROZEN_COLUMNS) :], list(CARRIED_COLUMNS))
        self.assertEqual(columns, emit.INDEX_COLUMNS)

    def test_every_row_is_as_wide_as_the_header(self):
        _analysis, _layout, result = self._build()
        columns = result.manifest["indexColumns"]
        rows = read_json(os.path.join(result.out_dir, "index.json"))
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual(len(row), len(columns))

    def test_the_new_columns_carry_their_own_type_on_every_row(self):
        _analysis, _layout, result = self._build()
        columns = {name: i for i, name in enumerate(result.manifest["indexColumns"])}
        rows = read_json(os.path.join(result.out_dir, "index.json"))
        for row in rows:
            for name in ("doc", "own", "gini", "revert", "instab"):
                self.assertIsInstance(row[columns[name]], float, name)
            for name in ("bus", "commits", "churn", "cyc", "zombie", "testfloors", "flags2"):
                self.assertIsInstance(row[columns[name]], int, name)
            self.assertIn(row[columns["zombie"]], (0, 1))
            self.assertGreaterEqual(row[columns["testfloors"]], 0)
            self.assertGreaterEqual(row[columns["flags2"]], 0)

    def test_the_new_columns_agree_with_the_buildings_they_describe(self):
        _analysis, _layout, result = self._build()
        columns = {name: i for i, name in enumerate(result.manifest["indexColumns"])}
        buildings = {}
        for district in result.manifest["districts"]:
            for building in read_json(os.path.join(result.out_dir, district["chunk"]))["buildings"]:
                buildings[building["id"]] = building
        for row in read_json(os.path.join(result.out_dir, "index.json")):
            building = buildings[row[columns["id"]]]
            self.assertAlmostEqual(row[columns["doc"]], building["docRatio"], places=4)
            self.assertAlmostEqual(row[columns["own"]], building["ownership"], places=3)
            self.assertAlmostEqual(row[columns["gini"]], building["ownershipGini"], places=4)
            self.assertEqual(row[columns["bus"]], building["busFactor"])
            self.assertEqual(row[columns["commits"]], building["commits"])
            self.assertEqual(row[columns["churn"]], building["churn"])
            self.assertAlmostEqual(row[columns["revert"]], building["revertRatio"], places=4)
            self.assertAlmostEqual(row[columns["instab"]], building["instability"], places=4)
            self.assertEqual(row[columns["cyc"]], building["cycleSize"])
            self.assertEqual(row[columns["zombie"]], 1 if building["zombie"] else 0)


class Flag2Tests(TempRepoCase):
    """`flags` ran out of room at bit 31, so `flags2` is a second mask from
    bit 0 -- and it must never use the bit the browser cannot read."""

    def test_the_bits_are_distinct_powers_of_two_below_the_javascript_ceiling(self):
        from analyzer import emit

        bits = {
            name: value
            for name, value in vars(emit).items()
            if name.startswith("FLAG2_") and isinstance(value, int)
        }
        self.assertEqual(
            sorted(bits), ["FLAG2_REVERT_HEAVY", "FLAG2_SOLE_FLOOR", "FLAG2_ZOMBIE"]
        )
        for name, value in bits.items():
            self.assertEqual(bin(value).count("1"), 1, name)
            self.assertLess(value, 1 << 31, name)
        self.assertEqual(sorted(bits.values()), sorted(set(bits.values())))
        # The first mask still stops where it always did, and the second starts
        # at bit 0 rather than continuing from 31.
        self.assertEqual(emit.FLAG2_ZOMBIE, 1)
        self.assertEqual(emit.FLAG_HIDDEN_COUPLING, 1 << 30)

    def test_each_bit_is_set_exactly_when_it_means_something(self):
        from analyzer import emit

        _analysis, _layout, result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        columns, rows, buildings, _by_path, _strings = _index_view(result)
        seen = dict.fromkeys(
            (emit.FLAG2_ZOMBIE, emit.FLAG2_REVERT_HEAVY, emit.FLAG2_SOLE_FLOOR), 0
        )
        for row in rows:
            building = buildings[row[columns["id"]]]
            flags2 = row[columns["flags2"]]
            self.assertEqual(bool(flags2 & emit.FLAG2_ZOMBIE), building["zombie"])
            self.assertEqual(
                bool(flags2 & emit.FLAG2_REVERT_HEAVY),
                building["revertRatio"] >= emit.REVERT_HEAVY_RATIO
                and building["commits"] >= emit.REVERT_HEAVY_MIN_COMMITS,
            )
            self.assertEqual(
                bool(flags2 & emit.FLAG2_SOLE_FLOOR),
                building["floors"] == 1 and building["loc"] > 0,
            )
            for bit in seen:
                seen[bit] += 1 if flags2 & bit else 0
        # The fixture exists to exercise all three.
        for bit, count in seen.items():
            self.assertGreater(count, 0, bin(bit))


class CarriedFieldTests(TempRepoCase):
    def _build(self):
        return self.build_city(_carry_repo(self.scratch()), district_depth=1)

    def test_zombie_is_the_file_nobody_reaches_or_tests(self):
        analysis, _layout, _result = self._build()
        by = {f.rel: f for f in analysis.files}
        self.assertEqual(
            [f.rel for f in analysis.files if f.zombie], ["old/keep.py", "old/orphan.py"]
        )
        # The halves that make it a zombie, checked rather than assumed.
        self.assertEqual(by["old/orphan.py"].impact, 0)
        self.assertTrue(by["old/orphan.py"].is_untested)
        self.assertFalse(by["old/used.py"].zombie)  # reached by app/user.py
        self.assertFalse(by["app/user.py"].zombie)  # its test names it

    def test_revert_ratio_is_reverts_over_commits(self):
        analysis, _layout, result = self._build()
        keep = {f.rel: f for f in analysis.files}["old/keep.py"]
        self.assertEqual(keep.revert_commits, 2)
        self.assertEqual(keep.commits, 5)
        self.assertAlmostEqual(keep.revert_ratio, 0.4, places=3)
        columns, rows, buildings, _by_path, _strings = _index_view(result)
        by_rel = {buildings[row[columns["id"]]]["path"]: row[columns["revert"]] for row in rows}
        self.assertAlmostEqual(by_rel[_rel_of(result, "old/keep.py")], 0.4, places=3)
        self.assertEqual(by_rel[_rel_of(result, "old/newest.py")], 0.0)

    def test_ownership_gini_is_the_whole_distribution_not_the_top_author(self):
        analysis, _layout, result = self._build()
        by = {f.rel: f for f in analysis.files}
        # Two people, and the one with more lines is the only one over half:
        # ownership_share and gini answer different questions about one file.
        self.assertGreater(by["old/used.py"].ownership_share, 0.5)
        self.assertLess(by["old/used.py"].ownership_gini, 0.5)
        self.assertEqual(by["old/newest.py"].ownership_gini, 1.0)
        _columns, _rows, _by_id, by_path, _strings = _index_view(result)
        self.assertEqual(by_path[_rel_of(result, "old/newest.py")]["ownershipGini"], 1.0)

    def test_floor_names_reach_the_chunk_and_the_index(self):
        _analysis, _layout, result = self._build()
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        columns, rows, _by_id, by_path, _strings = _index_view(result)
        user = by_path[_rel_of(result, "app/user.py")]
        # The chunk carries the per-floor split; the index carries one string.
        self.assertEqual([strings[i] for i in user["testedFloors"]], ["handle"])
        self.assertEqual([strings[i] for i in user["untestedRiskyFloors"]], ["tangle_logic"])
        self.assertEqual(strings[_cell(rows, columns, user["id"], "testfloors")], "handle|tangle_logic")
        # A file with no linked test names nothing, in either place.
        orphan = by_path[_rel_of(result, "old/orphan.py")]
        self.assertEqual(orphan["testedFloors"], [])
        self.assertEqual(strings[_cell(rows, columns, orphan["id"], "testfloors")], "orphan_helper")


class LegendRowTests(TempRepoCase):
    """One test per new legend row, because a row nobody checks is a row that
    silently disappears the next time someone edits the list."""

    def _legend(self, result) -> dict:
        return {entry["id"]: entry for entry in result.manifest["legend"]}

    def test_zombie_is_a_health_row_in_days(self):
        analysis, _layout, result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        entry = self._legend(result)["zombie"]
        self.assertEqual(entry["unit"], "days")
        self.assertEqual(entry["group"], "Health")
        # The same conjunction that sets the flag, in metrics._finalize_zombies.
        self.assertEqual(
            entry["enabled"],
            analysis.flags.age and analysis.flags.imports and analysis.flags.tests,
        )
        self.assertTrue(entry["enabled"])

    def test_zombie_goes_off_with_either_gate(self):
        from analyzer import emit
        from analyzer.metrics import RepoFlags

        off = RepoFlags(age=True, imports=True, tests=False)
        self.assertFalse(emit._enable_map(_FakeAnalysis(off), None)["zombie"])
        off = RepoFlags(age=True, imports=False, tests=True)
        self.assertFalse(emit._enable_map(_FakeAnalysis(off), None)["zombie"])
        off = RepoFlags(age=False, imports=True, tests=True)
        self.assertFalse(emit._enable_map(_FakeAnalysis(off), None)["zombie"])

    def test_reverts_is_a_health_row_in_ratio_and_shares_the_defect_gate(self):
        analysis, _layout, result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        entry = self._legend(result)["reverts"]
        self.assertEqual(entry["unit"], "ratio")
        self.assertEqual(entry["group"], "Health")
        # Same rule as the warning lamp: too little history to judge a subject.
        self.assertEqual(entry["enabled"], analysis.flags.defects)
        self.assertFalse(entry["enabled"])  # this fixture has no fix history

    def test_reverts_goes_off_when_the_history_is_degenerate(self):
        from analyzer import emit
        from analyzer.metrics import RepoFlags

        self.assertFalse(emit._enable_map(_FakeAnalysis(RepoFlags()), None)["reverts"])
        self.assertTrue(
            emit._enable_map(_FakeAnalysis(RepoFlags(defects=True)), None)["reverts"]
        )

    def test_cohesion_is_a_structure_row_in_ratio_gated_on_imports(self):
        analysis, _layout, result = self.build_city(
            _structure_repo(self.scratch()), district_depth=1
        )
        entry = self._legend(result)["cohesion"]
        self.assertEqual(entry["unit"], "ratio")
        self.assertEqual(entry["group"], "Structure")
        self.assertEqual(entry["enabled"], analysis.flags.imports)
        self.assertTrue(entry["enabled"])

    def test_every_description_states_the_reason_not_just_the_fact(self):
        for entry_id in ("zombie", "reverts", "cohesion"):
            description = next(e[4] for e in _LEGEND if e[0] == entry_id)
            self.assertIn(" because ", description, entry_id)
            self.assertIn("looks like", description, entry_id)


class LegendDescriptionTests(unittest.TestCase):
    """A description that says "drawn as nothing" about a layer the viewer
    builds is a lie told to the reader, and no test can catch it by counting
    rows. These read `city.js` and `main.js` so the words in `LEGEND_SPEC` are
    checked against the geometry that actually ships.

    The mapping is a mirror, not a copy: the emitter describes the layer, the
    viewer names it, and this test is the seam between them. If someone renames
    a mesh without touching the description (or the reverse), this fails.
    """

    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # id -> (the mesh the viewer builds, a word that must appear in the
    # description because it is what the geometry is made of).
    DRAWN = {
        "zombie": ("zombie-marks", "kerb"),
        "reverts": ("revert-marks", "counterweight"),
        "cohesion": ("district-cohesion-edges", "kerb"),
    }
    # The harbour is drawn but has no switch, so it is not in `LEGEND_KEYS`'s
    # mesh rows; it is named in `PROP_PREFIXES` in city.js instead.
    ALWAYS_DRAWN = {"externals": ("harbour-crates", "crate")}

    def _viewer(self) -> str:
        with open(os.path.join(self.ROOT, "viewer", "js", "city.js"), encoding="utf-8") as fh:
            return fh.read()

    def _description(self, entry_id: str) -> str:
        return next(e[4] for e in _LEGEND if e[0] == entry_id)

    def test_each_rewritten_description_says_what_its_layer_draws(self):
        city = self._viewer()
        for entry_id, (mesh, word) in self.DRAWN.items():
            description = self._description(entry_id)
            self.assertTrue(description.strip(), entry_id)
            # The mesh really is built, so the description is describing
            # something rather than naming a layer that was never wired up.
            self.assertIn(f"'{mesh}'", city, f"{entry_id}: city.js builds no {mesh}")
            self.assertIn(word, description.lower(), f"{entry_id} does not describe its geometry")

    def test_no_description_claims_a_drawn_layer_is_drawn_as_nothing(self):
        """The exact regression: a legend row saying "it is drawn as nothing"
        for a layer city.js now builds. Cheap to check, expensive to miss."""
        city = self._viewer()
        for entry_id, (mesh, _word) in self.DRAWN.items():
            description = self._description(entry_id).lower()
            self.assertIn(f"'{mesh}'", city)
            self.assertNotIn("drawn as nothing", description, entry_id)
            self.assertNotIn("no form to give it", description, entry_id)

    def test_the_harbour_is_described_as_drawn_even_though_it_has_no_switch(self):
        city = self._viewer()
        for entry_id, (mesh, word) in self.ALWAYS_DRAWN.items():
            description = self._description(entry_id).lower()
            self.assertIn(f"'{mesh}'", city, f"{entry_id}: city.js builds no {mesh}")
            self.assertIn(word, description, f"{entry_id} does not describe the quay")
            # And it says so without claiming a switch it does not have.
            self.assertNotIn("drawn as nothing", description, entry_id)

    def test_legend_ids_are_unchanged(self):
        """The description audit was a text change. A viewer working in parallel
        reads these ids, so a rename here is a breaking change, not a fix."""
        self.assertEqual(
            [entry[0] for entry in _LEGEND],
            [
                "height", "footprint", "floors", "lit_windows", "district_area", "roads",
                "regions", "new_construction", "churn", "heat", "weathering", "author_tint",
                "sole_tenant", "town_hall", "parks", "silos", "monuments", "downtown",
                "skybridges", "hotspots", "oversized", "orphans", "zombie", "cycles",
                "knowledge", "untested", "complexity", "imports", "instability", "cohesion",
                "violations", "district_coupling", "codeowners", "experts", "delta", "impact",
                "main_sequence", "externals", "bugprone", "debt", "codes", "defects", "reverts",
                "hubs", "trend", "hidden_coupling", "clones", "abstractness", "teams", "grades",
                "plan_flows", "timeline",
            ],
        )


class _FakeAnalysis:
    """Just enough of a RepoAnalysis for the enable rules, which read no else."""

    def __init__(self, flags):
        self.flags = flags
        self.files = []
        self.cycles = []


class EnableMapTests(TempRepoCase):
    def test_every_repo_flag_decides_a_row_or_is_declared_to_decide_none(self):
        from dataclasses import fields

        from analyzer import emit
        from analyzer.metrics import RepoFlags

        names = {f.name for f in fields(RepoFlags()) if f.name != "notes"}
        # The totality the City Guide needs: a flag that decides nothing must
        # say so, rather than being left out of the map by accident.
        self.assertEqual(names - set(emit.ENABLE_MAP_FLAGS), set(emit.ALWAYS_ON_FLAGS))
        self.assertFalse(set(emit.ENABLE_MAP_FLAGS) & set(emit.ALWAYS_ON_FLAGS))

    def test_every_row_is_accounted_for_exactly_once(self):
        from analyzer import emit

        legend_ids = [entry[0] for entry in emit.LEGEND_SPEC]
        named = [entry for ids in emit.ENABLE_MAP_FLAGS.values() for entry in ids]
        self.assertEqual(sorted(named), sorted(set(named)), "a row is gated by two flags")
        self.assertEqual(set(legend_ids) - set(named), emit.ALWAYS_ON_LEGEND)
        self.assertTrue(set(named) <= set(legend_ids), sorted(set(named) - set(legend_ids)))

    def test_the_enable_map_names_exactly_the_rows_it_decides(self):
        from analyzer import emit
        from analyzer.metrics import RepoFlags

        named = {entry for ids in emit.ENABLE_MAP_FLAGS.values() for entry in ids}
        # `grades` is the one always-on row the map states explicitly; the rest
        # are left to the "absent means on" default in build_manifest.
        self.assertEqual(
            set(emit._enable_map(_FakeAnalysis(RepoFlags()), None)),
            named | {"grades"},
        )
        self.assertLessEqual(named | {"grades"}, {entry[0] for entry in emit.LEGEND_SPEC})

    def test_the_manifest_reports_exactly_what_the_map_decides(self):
        analysis, _layout, result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        from analyzer import emit

        manifest = result.manifest
        enabled = {entry["id"]: entry["enabled"] for entry in manifest["legend"]}
        # The manifest's rows, in order, are exactly the legend spec's rows.
        self.assertEqual(
            [entry["id"] for entry in manifest["legend"]], [entry[0] for entry in emit.LEGEND_SPEC]
        )
        for entry in manifest["legend"]:
            self.assertIn(entry["id"], enabled)
        # A flag off in this repository really does reach the reader.
        self.assertFalse(enabled["reverts"])
        self.assertFalse(enabled["clones"])
        self.assertTrue(enabled["grades"])  # ALWAYS_ON_LEGEND
        self.assertEqual(enabled["reverts"], analysis.flags.defects)


class ManifestExtensionTests(TempRepoCase):
    def test_orientation_is_a_brief_of_addresses_not_of_paths(self):
        analysis, _layout, result = self.build_city(
            _trade_repo(self.scratch()), district_depth=1
        )
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        brief = read_json(os.path.join(result.out_dir, "city.json"))["orientation"]
        self.assertEqual(set(brief), {
            "purpose", "entryPoints", "topRisks", "whoToAsk", "docCoverage", "heaviest", "blind",
        })
        # The first heading of the root README, through the string table.
        self.assertEqual(strings[brief["purpose"]], "Trade city")
        # Everything else is a building id or an index.
        self.assertIn(0, brief["heaviest"])
        self.assertTrue(all(isinstance(i, int) for i in brief["entryPoints"]))
        self.assertTrue(all(isinstance(i, int) for i in brief["heaviest"]))
        for building_id, reason in brief["topRisks"]:
            self.assertIsInstance(building_id, int)
            self.assertTrue(strings[reason])
        for name, share in brief["whoToAsk"]:
            self.assertTrue(strings[name])
            self.assertGreater(share, 0.0)
        self.assertAlmostEqual(
            brief["docCoverage"], analysis.documented_files / len(analysis.files), places=4
        )

    def test_orientation_blind_names_every_disabled_row(self):
        _analysis, _layout, result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        blind = [strings[index].split(":")[0] for index in manifest["orientation"]["blind"]]
        disabled = [e["id"] for e in manifest["legend"] if not e["enabled"]]
        self.assertEqual(sorted(blind), sorted(disabled))
        self.assertIn("reverts", blind)
        # The reason travels with the id when the analyzer had one to give.
        reasons = [strings[index] for index in manifest["orientation"]["blind"]]
        self.assertTrue(any(r.startswith("reverts: Too little fix history") for r in reasons), reasons)

    def test_orientation_has_no_purpose_when_no_top_level_readme_exists(self):
        repo = self.scratch()
        _init(repo)
        _write(repo, "pkg/__init__.py", "")
        _write(repo, "pkg/only.py", "def only():\n    return 1\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        _analysis, _layout, result = self.build_city(repo, district_depth=1)
        self.assertEqual(result.manifest["orientation"]["purpose"], -1)

    def test_harbour_places_every_package_on_the_waterside(self):
        _analysis, layout, result = self.build_city(
            _trade_repo(self.scratch()), district_depth=1
        )
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        harbour = manifest["harbour"]
        self.assertEqual(harbour["edge"], "south")
        self.assertEqual(
            [slot[0] for slot in harbour["slots"]],
            [package[0] for package in manifest["externals"]["packages"]],
        )
        edge = round(layout.bounds.y + layout.bounds.h, 3)
        for _name, x, z, height, files, declared in harbour["slots"]:
            self.assertAlmostEqual(z, edge, places=3)
            self.assertGreaterEqual(x, layout.bounds.x - 0.001)
            self.assertLessEqual(x, layout.bounds.x + layout.bounds.w + 0.001)
            self.assertGreater(height, 0.0)
            self.assertGreater(files, 0)
            self.assertIn(declared, (True, False))
        # A repository with no third-party imports has no waterfront at all.
        _a2, _l2, plain = self.build_city(
            _carry_repo(self.scratch("island")), district_depth=1
        )
        self.assertIsNone(plain.manifest["harbour"])

    def test_clones_says_what_it_never_compared(self):
        from analyzer.clones import MAX_PAIRS, OVERSIZED_LIMIT

        _analysis, _layout, result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        clones = result.manifest["clones"]
        self.assertEqual(clones["pairCap"], MAX_PAIRS)
        self.assertEqual(clones["oversizedLimit"], OVERSIZED_LIMIT)
        self.assertEqual(clones["pairs"], 0)
        self.assertEqual(clones["pairsTruncated"], 0)
        self.assertEqual(clones["oversizedSources"], [])

    def test_district_cohesion_separates_a_wired_folder_from_a_stranger(self):
        _analysis, _layout, result = self.build_city(
            _structure_repo(self.scratch()), district_depth=1
        )
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        by_name = {strings[d["key"]]: d for d in result.manifest["districts"]}
        # `pkg` imports only itself; `left` and `right` only ever point at each
        # other, so neither is cohesive and they are each other's split partner.
        self.assertEqual(by_name["pkg"]["cohesion"], 1.0)
        self.assertEqual(by_name["left"]["cohesion"], 0.0)
        self.assertEqual(by_name["right"]["cohesion"], 0.0)
        self.assertEqual(by_name["pkg"]["scc"], -1)
        self.assertEqual(result.manifest["dependencies"]["sccs"], [
            sorted([_district_id(result, "left"), _district_id(result, "right")])
        ])

    def test_cohesion_is_minus_one_for_a_folder_with_no_imports_at_all(self):
        _analysis, _layout, result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        for district in result.manifest["districts"]:
            self.assertTrue(
                district["cohesion"] == -1.0 or 0.0 <= district["cohesion"] <= 1.0, district["key"]
            )

    def test_street_names_pair_two_districts_without_touching_the_streets(self):
        _analysis, _layout, result = self.build_city(
            _trade_repo(self.scratch()), district_depth=1
        )
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        names = {index: strings[value] for index, value in manifest["streetNames"]}
        self.assertTrue(names)
        for index, name in names.items():
            # `streets[i]` is still the five numbers the contract pinned.
            self.assertEqual(len(manifest["streets"][index]), 5)
            left, right = name.split(" & ")
            self.assertNotEqual(left, right)
            self.assertIn(left, {strings[d["key"]] for d in manifest["districts"]})
            self.assertIn(right, {strings[d["key"]] for d in manifest["districts"]})
        self.assertEqual(sorted(names), sorted(set(names)))


def _district_id(result, key: str) -> int:
    strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
    return next(d["id"] for d in result.manifest["districts"] if strings[d["key"]] == key)


def _eligible_pairs(analysis, out_dir: str) -> int:
    """Co-change pairs with a building at both ends, counted independently.

    This is the population `MAX_BRIDGES` cuts, derived here from the git index
    and the written chunks rather than from `emit`'s own bookkeeping, so the
    `kept + dropped` assertion checks the disclosure against something rather
    than against itself. `path` in a chunk is a string-table index, so the
    table resolves it back to a real path before it is compared.
    """
    manifest = read_json(os.path.join(out_dir, "city.json"))
    strings = read_string_table(os.path.join(out_dir, "strings.bin"))
    in_city = set()
    for district in manifest["districts"]:
        for building in read_json(os.path.join(out_dir, district["chunk"]))["buildings"]:
            in_city.add(strings[building["path"]])
    return sum(
        1 for a, b in analysis.git.coupling if a in in_city and b in in_city
    )


def _coupled_repo(repo: str, files: int = 3, rounds: int = 4) -> str:
    """Enough genuinely co-changing files for `MAX_BRIDGES` to have to cut.

    Every commit touches every file, so every pair of files co-changes; with
    `files` files that is files*(files-1)/2 ranked pairs, all of them real.
    """
    _init(repo)
    for i in range(files):
        _write(repo, f"pkg{i}/mod.py", f"def one_{i}():\n    return {i}\n")
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
    for r in range(rounds):
        for i in range(files):
            _write(repo, f"pkg{i}/mod.py", f"def one_{i}():\n    return {i}\n\n\ndef two_{i}_{r}():\n    return {r}\n")
        git_commit(repo, f"round {r}", date=f"2024-02-{r + 1:02d}T10:00:00+00:00")
    return repo


# Bodies that differ in *shape*, not in identifiers: the clone fingerprint
# normalises every identifier and number away, so six copies of `def unit_i(v):
# return v * 2` collapse to a single fingerprint and no pair is ever found. A
# pair needs real structural difference, which is what these give.
_CLONE_SHAPES = (
    "    if a_{i} > {j}:\n        b_{i} = c_{i}\n",
    "    for d_{i} in e_{i}:\n        f_{i} += 1\n",
    "    try:\n        g_{i}()\n    except ValueError:\n        pass\n",
    "    while h_{i} < 3:\n        h_{i} += 1\n",
    "    return [x_{i} for x in y if x]\n",
)


def _clone_repo(repo: str, copies: int = 6) -> str:
    """`copies` files of identical structure: copies*(copies-1)/2 clone pairs,
    all of them measured, so lowering `MAX_PAIRS` has something to cut."""
    _init(repo)
    rng = random.Random(1000)
    body = "def run_0(value):\n" + "".join(
        _CLONE_SHAPES[rng.randrange(len(_CLONE_SHAPES))].format(i=i, j=i % 5)
        for i in range(40)
    ) + "    return value\n"
    for copy in range(copies):
        _write(repo, f"core/copy{copy}.py", body)
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
    return repo


def _importy_repo(repo: str, width: int = 4) -> str:
    """A package whose modules all import each other, so `imports.json` is long.

    `width` modules each importing every other one is width*(width-1) resolved
    edges, which is more than a lowered cap can hold.
    """
    _init(repo)
    for i in range(width):
        _write(repo, f"net/m{i}.py", "")
    for i in range(width):
        body = "".join(
            f"from net import m{j}\n" for j in range(width) if j != i
        )
        _write(repo, f"net/m{i}.py", body + f"\n\ndef node_{i}():\n    return {i}\n")
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
    return repo


def emit_mod_clones():
    """The live `analyzer.clones` module -- the one `emit` reads its limits
    from, so a test that lowers a cap lowers the cap the code actually uses."""
    from analyzer import clones

    return clones


class _Capped:
    """Context manager: run a build with an emitter cap temporarily lowered.

    The cap constants are module-level precisely so this is possible: a
    disclosure that can only be observed on a 300,000-edge repository is a
    disclosure nobody ever sees exercised. The caps themselves are unchanged in
    the shipped build; this only proves the disclosure follows the cap.
    """

    def __init__(self, case: TempRepoCase, **limits: int):
        self.case = case
        self.limits = limits

    def __enter__(self):
        from analyzer import emit

        self.previous = {name: getattr(emit, name) for name in self.limits}
        for name, value in self.limits.items():
            setattr(emit, name, value)
        return self

    def __exit__(self, *exc):
        from analyzer import emit

        for name, value in self.previous.items():
            setattr(emit, name, value)
        return False


class CapDisclosureTests(TempRepoCase):
    """`manifest.caps`: what every capped list kept, what it dropped, and why.

    The defect these cover is not a wrong number -- it is a list that looks
    complete when it is not, with nothing on the manifest to say so. So the
    tests check three things a consumer would need: that an honest build says
    nothing was cut, that a cut build says so, and that `kept`/`dropped` agree
    with the file that was actually written.
    """

    def _caps(self, result) -> dict:
        return {row["id"]: row for row in result.manifest["caps"]}

    def test_a_city_with_nothing_truncated_says_so_by_saying_nothing(self):
        """The positive claim matters as much as the disclosure: an absent id
        is the only way a reader learns a list is complete."""
        _analysis, _layout, result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        caps = result.manifest["caps"]
        self.assertEqual(caps, [], "nothing was capped, so nothing should be claimed")
        # And the key is present: a consumer must not have to guess whether the
        # field exists in this schema version.
        self.assertIn("caps", result.manifest)

    def test_a_capped_bridge_list_reports_what_it_kept_and_dropped(self):
        with _Capped(self, MAX_BRIDGES=2):
            analysis, _layout, result = self.build_city(
                _coupled_repo(self.scratch(), files=4), district_depth=1
            )
        self.assertTrue(result.manifest["flags"]["coupling"])
        written = read_json(os.path.join(result.out_dir, "bridges.json"))
        row = self._caps(result)["bridges"]
        # `kept` is the length of the file, not a claim about it.
        self.assertEqual(row["kept"], len(written))
        self.assertEqual(len(written), 2)
        self.assertGreater(row["dropped"], 0)
        # 4 files that all change together is 6 ranked pairs, whatever else the
        # repository has; `dropped` must be the difference from that, not from
        # some other total the emitter happened to be holding.
        eligible = _eligible_pairs(analysis, result.out_dir)
        self.assertEqual(row["kept"] + row["dropped"], eligible)
        self.assertEqual(eligible, 6)

    def test_a_capped_import_list_reports_what_it_kept_and_dropped(self):
        with _Capped(self, MAX_IMPORT_EDGES=3):
            analysis, _layout, result = self.build_city(
                _importy_repo(self.scratch(), width=4), district_depth=1
            )
        self.assertTrue(result.manifest["flags"]["imports"])
        written = read_json(os.path.join(result.out_dir, "imports.json"))
        row = self._caps(result)["imports"]
        self.assertEqual(row["kept"], len(written))
        self.assertEqual(len(written), 3)
        self.assertGreater(row["dropped"], 0)
        # 4 modules each importing 3 others is 12 resolved edges, counted here
        # from the analysis rather than from the emitter's own list length.
        resolved = sum(len(f.imports_resolved) for f in analysis.files)
        self.assertEqual(row["kept"] + row["dropped"], resolved)
        self.assertEqual(resolved, 12)

    def test_the_import_cap_says_plainly_that_its_cut_is_alphabetical(self):
        """The sort is `edges.sort()`, applied before the cut, so the kept
        edges are the first sources in the city's own order rather than the
        busiest ones. A reader who is not told that will read a missing line
        as an unresolved import, which is the specific misreading this note
        exists to prevent."""
        with _Capped(self, MAX_IMPORT_EDGES=3):
            _analysis, _layout, result = self.build_city(
                _importy_repo(self.scratch(), width=4), district_depth=1
            )
        note = self._caps(result)["imports"]["note"].lower()
        self.assertIn("sorted", note)
        self.assertIn("source building id", note)
        self.assertIn("rather than", note)

    def test_a_capped_removed_list_reports_what_it_kept_and_dropped(self):
        from analyzer import history

        repo = self.scratch()
        _init(repo)
        for i in range(6):
            _write(repo, f"gone/f{i}.py", "\n".join(f"def a{j}():\n    return {j}" for j in range(i + 1)))
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        before, _layout, _result = self.build_city(repo, district_depth=1)
        summary = history.summarize(before)
        for i in range(6):
            os.remove(os.path.join(repo, f"gone/f{i}.py"))
        git_commit(repo, "delete them all", date="2024-02-01T10:00:00+00:00")

        with _Capped(self, MAX_REMOVED_FILES=2):
            _analysis, _layout, result = self.build_city(
                repo, district_depth=1, baseline=summary
            )
        self.assertIsNotNone(result.manifest["delta"])
        row = self._caps(result)["removed"]
        self.assertEqual(row["kept"], 2)
        self.assertEqual(len(result.manifest["delta"]["removed"]), 2)
        # removedCount already told the truth; caps has to agree with it.
        self.assertEqual(row["kept"] + row["dropped"], result.manifest["delta"]["removedCount"])
        self.assertEqual(result.manifest["delta"]["removedCount"], 6)

    def test_a_small_removed_list_is_not_claimed_as_truncated(self):
        from analyzer import history

        repo = self.scratch()
        _init(repo)
        _write(repo, "keep/a.py", "def a():\n    return 1\n")
        _write(repo, "gone/b.py", "def b():\n    return 2\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        before, _layout, _result = self.build_city(repo, district_depth=1)
        summary = history.summarize(before)
        os.remove(os.path.join(repo, "gone/b.py"))
        git_commit(repo, "drop one", date="2024-02-01T10:00:00+00:00")

        _analysis, _layout, result = self.build_city(repo, district_depth=1, baseline=summary)
        self.assertEqual(result.manifest["delta"]["removedCount"], 1)
        self.assertNotIn("removed", self._caps(result))

    def test_a_capped_clone_pair_list_reports_what_it_kept_and_dropped(self):
        from analyzer import clones

        # 6 identical-shaped copies: 15 pairs against a cap of 4.
        previous = clones.MAX_PAIRS
        clones.MAX_PAIRS = 4
        try:
            analysis, _layout, result = self.build_city(
                _clone_repo(self.scratch()), district_depth=1
            )
        finally:
            clones.MAX_PAIRS = previous

        row = self._caps(result)["pairs"]
        self.assertEqual(row["kept"], 4)
        self.assertEqual(row["kept"], result.manifest["clones"]["pairs"])
        self.assertEqual(row["dropped"], result.manifest["clones"]["pairsTruncated"])
        self.assertGreater(row["dropped"], 0)
        self.assertEqual(row["kept"] + row["dropped"], 15)
        self.assertEqual(len(analysis.clones), 4)

    def test_kept_agrees_with_the_manifest_it_describes(self):
        """The two numbers a consumer renders must be the same two numbers the
        rest of the manifest already states, or the disclosure contradicts the
        data it is disclosing."""
        from analyzer import clones

        previous = clones.MAX_PAIRS
        clones.MAX_PAIRS = 4
        try:
            with _Capped(self, MAX_BRIDGES=2):
                analysis, _layout, result = self.build_city(
                    _clone_repo(self.scratch()), district_depth=1
                )
        finally:
            clones.MAX_PAIRS = previous

        caps = self._caps(result)
        manifest = result.manifest
        self.assertEqual(caps["pairs"]["kept"], manifest["clones"]["pairs"])
        self.assertEqual(caps["pairs"]["dropped"], manifest["clones"]["pairsTruncated"])
        if "bridges" in caps:
            self.assertEqual(
                caps["bridges"]["kept"],
                len(read_json(os.path.join(result.out_dir, "bridges.json"))),
            )
        # And the same repository, uncapped, claims nothing was cut -- so the
        # row above is the cap talking, not the fixture.
        again = self.build_city(_clone_repo(self.scratch("again")), district_depth=1)[2]
        self.assertEqual(again.manifest["caps"], [])

    def test_caps_are_in_a_stable_order_and_never_repeat_an_id(self):
        from analyzer import emit

        # Nothing measured, nothing claimed.
        self.assertEqual(emit._caps(_StubAnalysis()), [])
        for row_id in emit.CAP_ORDER:
            self.assertIn(row_id, emit.CAP_ORDER)

        previous = emit_mod_clones().MAX_PAIRS
        emit_mod_clones().MAX_PAIRS = 3
        try:
            with _Capped(self, MAX_BRIDGES=1, MAX_IMPORT_EDGES=1):
                _analysis, _layout, result = self.build_city(
                    _clone_repo(self.scratch()), district_depth=1
                )
        finally:
            emit_mod_clones().MAX_PAIRS = previous
        seen = [row["id"] for row in result.manifest["caps"]]
        self.assertEqual(len(seen), len(set(seen)), "a cap id is reported twice")
        self.assertEqual(seen, [i for i in emit.CAP_ORDER if i in set(seen)])

    def test_every_cap_row_has_the_five_fields_a_consumer_needs(self):
        _analysis, _layout, result = self.build_city(
            _coupled_repo(self.scratch(), files=4), district_depth=1
        )
        with _Capped(self, MAX_BRIDGES=1):
            _analysis, _layout, result = self.build_city(
                _coupled_repo(self.scratch("two"), files=4), district_depth=1
            )
        self.assertTrue(result.manifest["caps"])
        for row in result.manifest["caps"]:
            self.assertEqual(
                set(row), {"id", "label", "kept", "dropped", "note"}, row["id"]
            )
            self.assertIsInstance(row["id"], str)
            self.assertIsInstance(row["label"], str)
            self.assertTrue(row["label"].strip(), row["id"])
            self.assertIsInstance(row["note"], str)
            self.assertTrue(row["note"].strip(), row["id"])
            self.assertIsInstance(row["kept"], int)
            self.assertGreaterEqual(row["kept"], 0)
            # `dropped` is an int, or None only where the analyzer records the
            # cap but not the size of the tail -- and then the note must say so.
            self.assertTrue(row["dropped"] is None or isinstance(row["dropped"], int), row["id"])
            if row["dropped"] is None:
                self.assertIn("does not count", row["note"], row["id"])
            else:
                self.assertGreater(row["dropped"], 0, row["id"])

    def test_caps_are_plaintext_schema_with_no_repository_names_in_them(self):
        """They go in the manifest as literals, like the legend labels, so a
        locked city's disclosure is readable -- which means they must not carry
        a path, an author, or a floor name through unencrypted."""
        from analyzer import clones

        repo = self.scratch()
        _init(repo)
        body = "\n".join(
            f"def secret_floor_{i}(value):\n    total = value + {i}\n    return total * 5" for i in range(12)
        )
        for copy in range(6):
            _write(repo, f"core/copy{copy}.py", body)
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        previous = clones.MAX_PAIRS
        clones.MAX_PAIRS = 3
        try:
            _analysis, _layout, result = self.build_city(
                repo, district_depth=1, encrypt=True, passphrase="correct horse"
            )
        finally:
            clones.MAX_PAIRS = previous
        for row in result.manifest["caps"]:
            self.assertNotIn("secret_floor", row["note"])
            self.assertNotIn("copy", row["note"].replace("copying", ""))
            self.assertNotIn(".py", row["note"])


class AnalyzerContractTests(TempRepoCase):
    """A field the analyzer sets but the emitter cannot see is a broken
    contract, and the old `getattr(..., 0)` turned it into a false report of
    "nothing was truncated". These pin the loud behaviour."""

    def _analysis(self):
        analysis, _layout, result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        return analysis, result

    def test_a_missing_clone_field_raises_instead_of_reporting_zero(self):
        from analyzer import emit

        analysis, result = self._analysis()
        # What the real pipeline leaves on every analysis...
        self.assertEqual(result.manifest["clones"]["pairsTruncated"], 0)
        self.assertIsInstance(analysis.clone_pairs_truncated, int)
        # ...and what happens when it is not there. A default of 0 would make
        # this manifest claim the clone pass truncated nothing, which is a
        # claim about a repository this code never saw.
        del analysis.clone_pairs_truncated
        with self.assertRaises(AttributeError) as caught:
            emit._clones_meta(analysis, emit.StringTable())
        message = str(caught.exception)
        self.assertIn("clone_pairs_truncated", message)
        self.assertIn("analyzer/metrics.py", message)

    def test_a_missing_oversized_field_raises_instead_of_reporting_none(self):
        from analyzer import emit

        analysis, _result = self._analysis()
        del analysis.clone_oversized_sources
        with self.assertRaises(AttributeError) as caught:
            emit._clones_meta(analysis, emit.StringTable())
        self.assertIn("clone_oversized_sources", str(caught.exception))

    def test_the_error_names_the_producer_and_the_consumer(self):
        from analyzer import emit

        analysis, _result = self._analysis()
        # `_caps` only reads the clone fields when the clone pass ran, so the
        # flag has to be on for the missing field to be reached at all.
        analysis.flags.clones = True
        analysis.clones = [("a.py", "b.py", 1.0, 20)]
        del analysis.clone_pairs_truncated
        with self.assertRaises(AttributeError) as caught:
            emit._caps(analysis)
        message = str(caught.exception)
        self.assertIn("clones.finalize_clones", message)
        self.assertIn("emit._caps", message)

    def test_an_analysis_that_declares_the_fields_never_raises(self):
        """The other half: making this loud must not break the real pipeline."""
        from analyzer import emit

        analysis, result = self._analysis()
        self.assertEqual(emit._caps(analysis), [])
        self.assertIsNotNone(result.manifest["clones"]["oversizedSources"])


class _StubAnalysis:
    """Just enough of a RepoAnalysis for `emit._caps` on a city that measured
    nothing -- which is the state that has to produce an empty list, not a
    crash and not a row of zeros."""

    def __init__(self):
        from analyzer.metrics import RepoFlags

        self.flags = RepoFlags()
        self.clones = []
        self.delta = None
        self.clone_pairs_truncated = 0
        self.clone_oversized_sources = []


class EncryptedExtensionTests(TempRepoCase):
    """The new fields go through the string table like every other name, so a
    locked city leaks none of them -- and the geometry still does not move."""

    PROBES = (
        b"orphan_helper",  # a floor name, in the chunk and the index
        b"tangle_logic",
        b"The emitter",  # the README heading behind orientation.purpose
        b"Trade city",
        b"old/orphan.py",
        b"app/user.py",
    )

    def _out(self, name: str, encrypt: bool):
        repo = _carry_repo(self.scratch(name))
        return self.build_city(
            repo,
            district_depth=1,
            out_dir=os.path.join(self._tmp, name),
            encrypt=encrypt,
            passphrase="correct horse battery staple" if encrypt else None,
        )[2]

    def test_a_locked_city_leaks_no_new_field_text(self):
        locked = self._out("locked", True)
        for base, _dirs, names in os.walk(locked.out_dir):
            for name in names:
                if not name.endswith((".json", ".bin", ".src")):
                    continue
                blob = read_bytes(os.path.join(base, name))
                for probe in self.PROBES:
                    self.assertNotIn(probe, blob, f"{probe!r} leaked into {name}")
        # And the plain build really does contain them, or the probe is vacuous.
        plain = self._out("plain", False)
        table = read_bytes(os.path.join(plain.out_dir, "strings.bin"))
        self.assertIn(b"orphan_helper", table)
        self.assertIn(b"tangle_logic", table)
        self.assertIn(b"The emitter", table)
        # ... and the chunks carry only the index that points at them.
        joined = b"".join(
            read_bytes(os.path.join(plain.out_dir, "d", name))
            for name in sorted(os.listdir(os.path.join(plain.out_dir, "d")))
        )
        self.assertNotIn(b"orphan_helper", joined)
        self.assertNotIn(b"tangle_logic", joined)

    def test_the_new_chunk_fields_do_not_move_the_geometry(self):
        plain = self._out("plain2", False)
        locked = self._out("locked2", True)
        names = sorted(os.listdir(os.path.join(plain.out_dir, "d")))
        self.assertTrue(names)
        for name in names:
            self.assertEqual(
                read_bytes(os.path.join(plain.out_dir, "d", name)),
                read_bytes(os.path.join(locked.out_dir, "d", name)),
                name,
            )


def _index_view(result) -> tuple:
    """(columns by name, index rows, buildings by id, by path index, strings)."""
    manifest = read_json(os.path.join(result.out_dir, "city.json"))
    columns = {name: i for i, name in enumerate(manifest["indexColumns"])}
    rows = read_json(os.path.join(result.out_dir, "index.json"))
    by_id: dict = {}
    by_path: dict = {}
    for district in manifest["districts"]:
        for building in read_json(os.path.join(result.out_dir, district["chunk"]))["buildings"]:
            by_id[building["id"]] = building
            by_path[building["path"]] = building
    return columns, rows, by_id, by_path, read_string_table(os.path.join(result.out_dir, "strings.bin"))


def _rel_of(result, rel: str) -> int:
    """The string-table index of a path -- the only way to name a building."""
    return next(
        index
        for index, value in enumerate(read_string_table(os.path.join(result.out_dir, "strings.bin")))
        if value == rel
    )


def _cell(rows, columns, building_id: int, name: str):
    return next(row[columns[name]] for row in rows if row[columns["id"]] == building_id)


if __name__ == "__main__":
    unittest.main()
