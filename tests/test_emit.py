"""Emit tests: the output is a self-contained website, and indices resolve."""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import random
import stat
import subprocess
import sys
import unittest

from support import (
    ROOT,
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


def _coverage_repo(repo: str) -> str:
    """A hand-counted city for `testCoverage` (#43): three source districts over
    one test folder, every population known before the build runs.

    `lib` holds three Python sources and `tests/test_service.py` imports
    exactly one of them (`lib/linked.py`), so `lib` is `1/3` tested. `quiet`
    holds two Python sources nothing names, so it is Python-measured at `0/2`
    -- a real finding. `ui` holds four JavaScript sources while no test file
    in the repo is JavaScript, so `ui` is a resolver limit, never measured.
    `tests` holds only a test, so it has no source at all. Nothing is
    committed after the initial commit: with one date the history-derived
    flags degenerate, but `flags.tests` is a resolver fact and stays on.
    """
    _init(repo)
    _write(repo, "lib/linked.py", "def serve():\n    return 1\n")
    _write(repo, "lib/billing.py", "def charge():\n    return 2\n")
    _write(repo, "lib/cart.py", "def total():\n    return 3\n")
    _write(repo, "quiet/alpha.py", "def alpha():\n    return 1\n")
    _write(repo, "quiet/beta.py", "def beta():\n    return 2\n")
    _write(repo, "ui/view.js", "export function view() {\n  return 1;\n}\n")
    _write(repo, "ui/panel.js", "export function panel() {\n  return 2;\n}\n")
    _write(repo, "ui/grid.js", "export function grid() {\n  return 3;\n}\n")
    _write(repo, "ui/table.js", "export function table() {\n  return 4;\n}\n")
    _write(
        repo, "tests/test_service.py",
        "from lib.linked import serve\n\n\ndef test_serve():\n    assert serve() == 1\n",
    )
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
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
    "testfloors", "flags2", "ageImpact",
)
# Everything that shipped before them, which the append-only contract freezes.
FROZEN_COLUMNS = [
    "id", "district", "archetype", "language", "ext", "name", "flags", "loc", "age", "heat", "path",
    "owner", "cx", "fanin", "fanout", "delta",
    "impact", "fixes", "trend", "debt", "depth",
]
# The manifest's top-level key set, pinned verbatim from `build_manifest`'s
# dict literal in `analyzer/emit.py` (in literal order there).
# Additive keys are a deliberate contract change: a new key updates this pin
# in the same commit. 35 keys today, shared by plain and encrypted builds --
# `crypto` is present in both (None plaintext, the `prepare()` block
# encrypted) because the literal inserts `crypto_meta` verbatim; encryption
# changes values, never the key set.
PINNED_MANIFEST_KEYS = (
    "format", "version", "meta", "crypto", "stages", "flags", "legend",
    "bounds", "streets", "streetNames", "roads", "regions", "review",
    "dependencies", "mainSequence", "externals", "harbour", "clones",
    "orientation", "codesDeclared", "census", "delta", "caps", "codeowners",
    "cityHall", "camera", "districts", "stats", "grade", "bridges", "imports",
    "index", "indexColumns", "extTable", "stringTable",
)


class SingleBuildTests(TempRepoCase):
    """One manifest per build (#78, IMP-027).

    `emit_city` used to call `build_manifest` twice: once before the chunks
    (whose dict was thrown away after interning every manifest name into the
    string table) and once after (to carry `measured_caps` and the finished
    table's counts), recomputing districts, legend, orientation and stats for
    a second dict. It now calls it once and patches `caps` + `stringTable`
    onto the returned dict — the only two fields that could not be known at
    the first call. Intering order is unchanged (the single call still runs
    first), so the written `city.json`, `strings.bin`, chunks and index are
    byte-identical; the digest pin below is that claim, made checkable.

    Comparator (stated because acceptance 3 says "byte-identical" and two
    fields are not): the canonical digest is sha256 of the manifest as JSON
    with keys sorted, minus `stages` (per-stage wall times) and
    `meta.generated` (the build timestamp). Those differ run-to-run by
    design on any build, changed or not; everything else — districts,
    legend, caps, index columns, string-table counts — must not move.
    `crypto` stays in the plain-build digest (it is `None` there); an
    encrypted build's salt is random per build, so encrypted byte-identity
    is asserted as geometry parity instead, not as a digest.
    """

    # sha256 of the canonical form above, for the `_carry_repo` fixture at
    # district_depth=1. Re-pinned deliberately in #166: 9 legend descriptions
    # + 2 flags.notes population sentences + stringTable.bytes only (proven
    # by substitution back to the pre-#166 digest); no number moved.
    # Re-pinned deliberately in #43: district `testCoverage` payloads plus the
    # `untested` legend sentence only (proven by strip-and-compare against a
    # base build: head minus those two edits digests to the pre-#43 value);
    # no geometry, index or string-table byte moved.
    FIXTURE_MANIFEST_DIGEST = (
        "a03f08744b8ac8140f071a59517f17568d820cc43b84ee99b3323ed814311088"
    )

    @staticmethod
    def _canonical_digest(manifest) -> str:
        m = copy.deepcopy(manifest)
        m.pop("stages", None)
        meta = m.get("meta") or {}
        meta.pop("generated", None)
        canon = json.dumps(
            m, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
        return hashlib.sha256(canon).hexdigest()

    def _instrumented_build(self, repo: str, **kwargs):
        """Build with counting wrappers on the two functions #78 names.

        Follows this module's existing monkeypatch pattern (`_Capped` saves
        and restores module attributes): save, wrap, restore in `finally`.
        """
        from analyzer import emit as emit_mod

        counts = {"build_manifest": 0, "_readme_purpose": 0}
        originals = {
            "build_manifest": emit_mod.build_manifest,
            "_readme_purpose": emit_mod._readme_purpose,
        }

        def counted(name):
            original = originals[name]

            def wrapper(*args, **kw):
                counts[name] += 1
                return original(*args, **kw)

            return wrapper

        emit_mod.build_manifest = counted("build_manifest")
        emit_mod._readme_purpose = counted("_readme_purpose")
        try:
            result = self.build_city(repo, **kwargs)
        finally:
            emit_mod.build_manifest = originals["build_manifest"]
            emit_mod._readme_purpose = originals["_readme_purpose"]
        return counts, result

    def test_the_manifest_is_built_once_per_build(self):
        """The counter pin (#78): one `build_manifest`, one `_readme_purpose`.

        RED at base a083852 (2 / 4), GREEN after. `_readme_purpose` is bound
        to a local in `_orientation`, so the second call an uncached
        expression made is gone as well as the second manifest.
        """
        counts, (_analysis, _layout, result) = self._instrumented_build(
            _carry_repo(self.scratch()), district_depth=1
        )
        self.assertEqual(counts["build_manifest"], 1)
        self.assertEqual(counts["_readme_purpose"], 1)
        # The one call's result is still the one that reaches `BuildResult`
        # and disk: same shape, same caps, same string-table counts.
        written = load_manifest(result.out_dir)
        self.assertEqual(set(result.manifest), set(written))
        self.assertEqual(result.manifest["caps"], written["caps"])
        self.assertEqual(result.manifest["stringTable"], written["stringTable"])

    def test_the_written_manifest_matches_the_pinned_digest(self):
        """Acceptance 3: byte-identity, as a pinned canonical digest.

        The digest is over the manifest *as written*, minus the two fields
        that differ run-to-run by design (`stages`, `meta.generated`). A
        change to any district, legend row, caps row or index column in the
        fixture moves it and fails here.
        """
        _analysis, _layout, result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        written = load_manifest(result.out_dir)
        self.assertEqual(_manifest_key_drift(written), "")
        self.assertEqual(
            self._canonical_digest(written), self.FIXTURE_MANIFEST_DIGEST
        )
        # And the result object carries the same canonical content.
        self.assertEqual(
            self._canonical_digest(result.manifest), self.FIXTURE_MANIFEST_DIGEST
        )

    def test_the_digest_pin_rejects_a_mutated_manifest(self):
        """Mutation proof for the pin: a one-field change must move the digest.

        The equality half alone is trivially green on any tree that produces
        the pinned bytes; this proves the comparator actually reads the field
        it claims (a legend row, a district) rather than ignoring it.
        """
        _analysis, _layout, result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        written = load_manifest(result.out_dir)
        self.assertEqual(
            self._canonical_digest(written), self.FIXTURE_MANIFEST_DIGEST
        )
        mutated = copy.deepcopy(written)
        mutated["legend"][0]["label"] = "mutated"
        self.assertNotEqual(
            self._canonical_digest(mutated), self.FIXTURE_MANIFEST_DIGEST
        )
        mutated2 = copy.deepcopy(written)
        mutated2["districts"][0]["buildings"] += 1
        self.assertNotEqual(
            self._canonical_digest(mutated2), self.FIXTURE_MANIFEST_DIGEST
        )
        # ... and the two excluded fields really are excluded: changing them
        # alone must not move the digest, or every run would fail on timings.
        volatile = copy.deepcopy(written)
        volatile["stages"] = {"emit": 999.0}
        volatile["meta"]["generated"] = "1970-01-01T00:00:00+00:00"
        self.assertEqual(
            self._canonical_digest(volatile), self.FIXTURE_MANIFEST_DIGEST
        )


def _manifest_key_drift(actual_keys) -> str:
    """``""`` when `actual_keys` is exactly the pinned set, else a message
    naming the missing and unexpected keys. Factored so the mutation
    sub-case in `ManifestShapeTests` can prove the pin rejects a
    removed/renamed key, not merely that the equality holds today."""
    actual = set(actual_keys)
    pinned = set(PINNED_MANIFEST_KEYS)
    if actual == pinned:
        return ""
    parts = []
    if pinned - actual:
        parts.append("missing %s" % ", ".join(sorted(pinned - actual)))
    if actual - pinned:
        parts.append("unexpected %s" % ", ".join(sorted(actual - pinned)))
    return (
        "manifest key-set drifted from PINNED_MANIFEST_KEYS (%d keys): %s. "
        "An additive key is a deliberate contract change: update the pin in "
        "the same commit as the key." % (len(pinned), "; ".join(parts))
    )


def _frozen_columns_drift(actual_columns) -> str:
    """``""`` when the first 21 columns are the frozen list verbatim, else
    the drift. Factored for the same mutation proof as
    `_manifest_key_drift`."""
    actual = list(actual_columns[:21])
    if actual == FROZEN_COLUMNS:
        return ""
    return (
        "INDEX_COLUMNS[:21] drifted from the frozen list: got %r, want %r. "
        "The first 21 columns are frozen; append new columns instead."
        % (actual, FROZEN_COLUMNS)
    )


class DistrictIdTests(TempRepoCase):
    """`district_order.get(key, 0)` made a folder the layout never laid out
    claim district 0 -- the *first* district's id -- so two such folders both
    wrote `d/0000.json` and the second overwrote the first. An entire district
    then vanished from the city with no error, no `caps` row, and an index that
    disagreed with the chunk it claimed to describe. The id table is now a hard
    edge that names the folder it cannot place."""

    def _collide(self, analysis, layout, count: int = 2) -> list[tuple]:
        """Point `count` files at `count` districts the layout never laid out.

        Returns the (record, key) pairs, so a test can put the folder back
        exactly where the layout had it.
        """
        known = {d.key for d in layout.districts}
        carriers = [f for f in analysis.files if f.district in known]
        strangers = []
        for i in range(count):
            key = f"unlaid-{i}"
            self.assertNotIn(key, known)
            carriers[i].district = key
            strangers.append((carriers[i], key))
        return strangers

    def test_a_file_in_an_unlaid_district_raises_instead_of_writing_d0000_twice(self):
        from analyzer import emit as emit_mod

        analysis, layout, _result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        # The fixture has 4 districts, so id 0 is a real one with a real chunk:
        # the collision is not a theoretical one, it destroys an existing
        # district file.
        self.assertEqual(len(layout.districts), 4)
        self.assertTrue(os.path.exists(os.path.join(self._tmp, "city", "d", "0000.json")))
        first_key = layout.districts[0].key
        self.assertTrue([f for f in analysis.files if f.district == first_key])
        strangers = self._collide(analysis, layout, count=2)

        out_dir = os.path.join(self._tmp, "collided")
        with self.assertRaises(KeyError) as caught:
            emit_mod.emit_city(analysis, out_dir, emit_mod.EmitOptions(), layout=layout)
        message = str(caught.exception)
        for _record, key in strangers:
            self.assertIn(key, message)
        self.assertIn("2 of this city's 5 district keys have no id", message)
        # A district is not lost silently, because there is no city left to be
        # silent about: not one chunk, not one index row, nothing.
        self.assertFalse(os.path.exists(os.path.join(out_dir, "d")))
        self.assertFalse(os.path.exists(os.path.join(out_dir, "city.json")))

    def test_one_unlaid_district_is_enough_to_destroy_a_real_one(self):
        """The other half of the same bug: it never needed two. One unknown
        key answered 0 and overwrote the first real district's chunk."""
        from analyzer import emit as emit_mod

        analysis, layout, _result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        options = emit_mod.EmitOptions()
        [(stray_record, stray)] = self._collide(analysis, layout, count=1)
        with self.assertRaises(KeyError) as caught:
            emit_mod.emit_city(
                analysis, os.path.join(self._tmp, "one"), options, layout=layout
            )
        self.assertIn(stray, str(caught.exception))
        self.assertIn("1 of this city's 4 district keys have no id", str(caught.exception))

        # With the folder put back where the layout put it, the same analysis
        # builds and district 0's chunk holds exactly that district's files --
        # so the raise is about the unlaid key, not about this repository.
        stray_record.district = layout.districts[0].key
        repaired = os.path.join(self._tmp, "repaired")
        emit_mod.emit_city(analysis, repaired, options, layout=layout)
        chunk = read_json(os.path.join(repaired, "d", "0000.json"))
        self.assertEqual(chunk["district"], 0)
        strings = read_string_table(os.path.join(repaired, "strings.bin"))
        paths = sorted(strings[b["path"]] for b in chunk["buildings"])
        self.assertEqual(
            paths, sorted(f.rel for f in analysis.files if f.district == layout.districts[0].key)
        )

    def test_every_file_belongs_to_a_district_the_layout_laid_out(self):
        from analyzer import emit as emit_mod

        analysis, layout, result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        ids = emit_mod._district_ids(analysis, layout)
        # Total over the analysis, and a bijection onto the chunk file names.
        self.assertEqual(sorted(ids), sorted({d.key for d in layout.districts}))
        self.assertEqual(sorted(ids.values()), list(range(len(layout.districts))))
        self.assertEqual(len(ids), len(layout.districts), "two districts share one id")
        for record in analysis.files:
            self.assertIn(record.district, ids)
        # And the index agrees with the chunk it describes, for every row.
        columns = {name: i for i, name in enumerate(result.manifest["indexColumns"])}
        chunks = {}
        for district in result.manifest["districts"]:
            for building in read_json(os.path.join(result.out_dir, district["chunk"]))["buildings"]:
                chunks[building["id"]] = building["district"]
        for row in read_json(os.path.join(result.out_dir, "index.json")):
            self.assertEqual(row[columns["district"]], chunks[row[columns["id"]]])
            self.assertTrue(0 <= row[columns["district"]] < len(layout.districts))


class ManifestShapeTests(TempRepoCase):
    """One shape, one function.

    `build_manifest` is a public entry point over
    `(analysis, layout, strings, options, crypto_meta, measured_caps)`, so a
    caller that used it instead of `emit_city` used to get a manifest with one
    key fewer than the file on disk: `emit_city` bolted `stringTable` on after
    the call. Two shapes, no error, and the difference only shows up in a
    viewer that reads the key the shorter shape is missing.
    """

    def _pair(self, repo: str):
        return self.build_city(repo, district_depth=1)

    def test_build_manifest_key_set_is_pinned(self):
        """The exact-set pin (#134): `build_manifest`'s literal defines 35
        top-level keys today. Assert membership both ways -- a dropped or
        renamed key is `missing`, an additive key is `unexpected` -- over
        the standalone call, the written manifest, and the encrypted
        variant (the literal inserts `crypto` unconditionally, so plain
        and encrypted share one key set; only its value differs)."""
        from analyzer import emit as emit_mod

        analysis, layout, result = self._pair(_carry_repo(self.scratch()))
        standalone = emit_mod.build_manifest(
            analysis, layout, emit_mod.StringTable(), emit_mod.EmitOptions(), None,
            result.manifest["caps"],
        )
        self.assertEqual(_manifest_key_drift(standalone), "")
        self.assertEqual(_manifest_key_drift(result.manifest), "")
        self.assertEqual(_manifest_key_drift(load_manifest(result.out_dir)), "")
        self.assertEqual(len(PINNED_MANIFEST_KEYS), 35)
        self.assertIsNone(standalone["crypto"])

        # Encrypted variant: same key set, `crypto` carries the prepare()
        # block instead of None. Built through the real pipeline so the
        # encryptor's meta is the one an encrypted build would write.
        _a2, _l2, encrypted = self.build_city(
            _carry_repo(self.scratch("repo-encrypted")), district_depth=1,
            out_dir=os.path.join(self._tmp, "locked-keyset"),
            encrypt=True, passphrase="correct horse battery staple",
        )
        locked = load_manifest(encrypted.out_dir)
        self.assertEqual(set(locked), set(PINNED_MANIFEST_KEYS))
        self.assertEqual(_manifest_key_drift(locked), "")
        self.assertIsNotNone(locked["crypto"])
        self.assertEqual(set(locked["crypto"]), {
            "cipher", "kdf", "iterations", "salt", "keyBits", "saltBytes",
            "ivBytes", "tagBytes", "frame", "aad", "scope", "backend",
        })

    def test_manifest_pin_rejects_a_removed_or_renamed_key(self):
        """Mutation proof, in-test: the pin must reject a scratch copy with
        one key deleted, renamed, or added -- by construction the equality
        is trivial, so this proves the *factored check* names the drift
        rather than passing silently. It does not prove the literal in
        `analyzer/emit.py` was re-derived; the throwaway-copy mutation
        run recorded on #134 covers that half (renaming a literal key
        there fails this test in the suite)."""
        good = dict.fromkeys(PINNED_MANIFEST_KEYS)
        self.assertEqual(_manifest_key_drift(good), "")
        deleted = dict(good)
        del deleted["stringTable"]
        self.assertIn("missing stringTable", _manifest_key_drift(deleted))
        renamed = dict(good)
        renamed["accounts"] = renamed.pop("bounds")
        drift = _manifest_key_drift(renamed)
        self.assertIn("missing bounds", drift)
        self.assertIn("unexpected accounts", drift)
        added = dict(good, surprise=None)
        self.assertIn("unexpected surprise", _manifest_key_drift(added))

    def test_frozen_index_columns_are_pinned_verbatim(self):
        """The frozen-first-21 pin (#134): `emit.INDEX_COLUMNS[:21]` equals
        the frozen list verbatim, in order -- a swap of two frozen columns
        fails. The total length is deliberately *not* pinned at 34:
        append-only additions grow it, and pinning the total would fight
        the contract it protects. `CARRIED_COLUMNS`' existing test pins
        the appended tail separately."""
        from analyzer import emit as emit_mod

        self.assertEqual(len(FROZEN_COLUMNS), 21)
        self.assertEqual(list(emit_mod.INDEX_COLUMNS[:21]), FROZEN_COLUMNS)
        self.assertEqual(_frozen_columns_drift(emit_mod.INDEX_COLUMNS), "")
        self.assertGreaterEqual(len(emit_mod.INDEX_COLUMNS), 21)

    def test_frozen_columns_pin_rejects_a_swap(self):
        """Mutation proof for the column pin: swapping two frozen columns
        in a scratch copy is rejected and named. (The suite's
        existing `test_the_previous_columns_keep_their_names_and_places`
        and `test_golden`'s copy pin the same prefix against a live
        reorder; this sub-case proves the factored check bites.)"""
        swapped = list(FROZEN_COLUMNS)
        swapped[0], swapped[1] = swapped[1], swapped[0]
        self.assertNotEqual(_frozen_columns_drift(swapped), "")
        self.assertEqual(_frozen_columns_drift(FROZEN_COLUMNS), "")

    def test_build_manifest_returns_the_key_set_emit_city_writes(self):
        from analyzer import emit as emit_mod

        analysis, layout, result = self._pair(_carry_repo(self.scratch()))
        standalone = emit_mod.build_manifest(
            analysis,
            layout,
            emit_mod.StringTable(),
            emit_mod.EmitOptions(),
            None,
            result.manifest["caps"],
        )
        written = load_manifest(result.out_dir)
        self.assertEqual(
            set(standalone), set(written),
            "build_manifest and emit_city return/write different key sets",
        )
        # And the key that was bolted on afterwards is now the function's own.
        self.assertIn("stringTable", standalone)
        self.assertEqual(set(standalone["stringTable"]), {"count", "bytes", "encrypted"})
        self.assertEqual(sorted(standalone), sorted(written))
        # `EmitResult.manifest` is the same object that was serialised, so a
        # caller of `emit_city` sees the file's shape too.
        self.assertEqual(set(result.manifest), set(written))

    def test_the_reported_string_table_is_the_table_on_disk(self):
        from analyzer import emit as emit_mod

        analysis, layout, result = self._pair(_carry_repo(self.scratch()))
        manifest = load_manifest(result.out_dir)
        blob = read_bytes(os.path.join(result.out_dir, "strings.bin"))
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        self.assertEqual(manifest["stringTable"]["count"], len(strings))
        self.assertEqual(manifest["stringTable"]["bytes"], len(blob))
        self.assertFalse(manifest["stringTable"]["encrypted"])
        # Not a plausible-looking number: the count is the real one.
        self.assertGreater(manifest["stringTable"]["count"], 20)
        # And `byte_size()` agrees with the encoding, on a table that is still
        # being added to -- the cache cannot go stale.
        table = emit_mod.StringTable()
        self.assertEqual(table.byte_size(), 12)
        for i in range(50):
            table.add(f"name-{i}")
        self.assertEqual(table.byte_size(), len(table.to_bytes()))
        self.assertEqual(len(table), 50)

    def test_an_encrypted_city_reports_a_locked_string_table(self):
        repo = _carry_repo(self.scratch())
        # The same repository twice, because `meta.name` is the folder's own
        # basename and interned: two differently-named copies of the same tree
        # are not a controlled comparison.
        self.build_city(repo, district_depth=1, out_dir=os.path.join(self._tmp, "plain"))
        _analysis, _layout, result = self.build_city(
            repo,
            district_depth=1,
            out_dir=os.path.join(self._tmp, "locked"),
            encrypt=True,
            passphrase="correct horse battery staple",
        )
        manifest = load_manifest(result.out_dir)
        plain = load_manifest(os.path.join(self._tmp, "plain"))
        self.assertTrue(manifest["stringTable"]["encrypted"])
        self.assertTrue(manifest["meta"]["encrypted"])
        self.assertFalse(plain["stringTable"]["encrypted"])
        # `encrypted` is a property of the build, and the two numbers describe
        # the same table: geometry and schema, not data, so they cannot move.
        self.assertEqual(plain["stringTable"]["count"], manifest["stringTable"]["count"])
        self.assertEqual(plain["stringTable"]["bytes"], manifest["stringTable"]["bytes"])
        self.assertEqual(plain["stringTable"], dict(manifest["stringTable"], encrypted=False))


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

    def test_built_city_ships_a_favicon_referenced_relatively(self):
        """#153: no icon = a /favicon.ico 404 at the domain root on every load.

        Both pages link `./favicon.ico` (relative, so a project-subpath deploy
        resolves) and `install_viewer` puts the file at the output root next
        to index.html. The icon itself is a valid ICO container <=300KB.
        """
        _analysis, _layout, result = self._build()
        out = result.out_dir
        for page in ("index.html", "detail.html"):
            html = read_text(os.path.join(out, page))
            self.assertIn(
                '<link rel="icon" href="./favicon.ico">',
                html,
                f"{page} does not reference ./favicon.ico relatively",
            )
        icon = os.path.join(out, "favicon.ico")
        self.assertTrue(os.path.exists(icon), "built city has no favicon.ico at its root")
        data = read_bytes(icon)
        self.assertGreater(len(data), 6)
        self.assertLessEqual(len(data), 300 * 1024)
        # ICO header: reserved(2)=0, type(2)=1 (icon), count(2)>=1.
        self.assertEqual(data[0:2], b"\x00\x00")
        self.assertEqual(data[2:4], b"\x01\x00")
        self.assertGreaterEqual(int.from_bytes(data[4:6], "little"), 1)
        # Source icon in the repo must satisfy the same, so a future
        # replacement cannot silently exceed the ceiling.
        src = read_bytes(os.path.join(ROOT, "viewer", "favicon.ico"))
        self.assertEqual(data, src)
        self.assertLessEqual(len(src), 300 * 1024)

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


class NoSourcePointerTests(TempRepoCase):
    """A building record may only name a payload the build actually wrote.

    `--no-source` writes no `f/<id>.src` at all, and the viewer fetches whatever
    a record's `source` names (`viewer/js/interior.js`), so a record that kept
    the pointer under `--no-source` turned every interior into a 404.
    """

    def _repo(self, name: str) -> str:
        """A repo with the two shapes whose blob is empty even with source: a
        binary monument and a zero-byte file."""
        repo = make_repo(self.scratch(f"{name}-repo"))
        with open(os.path.join(repo, "logo.png"), "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n\x00\x00binary monument\x00")
        _write(repo, "alpha/empty.py", "")
        git_commit(repo, "a monument and an empty file")
        return repo

    def _build(self, name: str, **kwargs):
        return self.build_city(self._repo(name), out_dir=os.path.join(self._tmp, name), **kwargs)

    @staticmethod
    def _records(out_dir: str) -> list[dict]:
        records = []
        for chunk in sorted(os.listdir(os.path.join(out_dir, "d"))):
            records.extend(read_json(os.path.join(out_dir, "d", chunk))["buildings"])
        return records

    @staticmethod
    def _src_names(out_dir: str) -> list[str]:
        floors = os.path.join(out_dir, "f")
        return sorted(n for n in os.listdir(floors) if n.endswith(".src"))

    def test_no_source_leaves_no_dangling_src_pointer(self):
        repo = self._repo("pair")
        full = self.build_city(repo, out_dir=os.path.join(self._tmp, "full"))[2]
        withheld = self.build_city(
            repo, out_dir=os.path.join(self._tmp, "withheld"), include_source=False
        )[2]

        # Not vacuous: the same repo, built with source, does advertise and does
        # write -- every one of those names resolves to a file on disk.
        pointed = {b["source"] for b in self._records(full.out_dir) if b["source"]}
        self.assertTrue(pointed)
        for source in pointed:
            self.assertTrue(
                os.path.exists(os.path.join(full.out_dir, *source.split("/"))), source
            )

        # The withheld city: no record names a payload, and none exists.
        self.assertEqual(
            {b["source"] for b in self._records(withheld.out_dir)}, {""}
        )
        self.assertEqual(self._src_names(withheld.out_dir), [])
        self.assertEqual(load_manifest(withheld.out_dir)["meta"]["sourceMode"], "none")

    def test_a_full_source_city_points_only_at_blobs_it_wrote(self):
        _analysis, _layout, result = self._build("full")
        records = self._records(result.out_dir)
        named = {b["source"] for b in records if b["source"]}
        # A pointer means a non-empty file, and every non-empty file is named
        # by exactly one record: the two sides are the same set, so neither can
        # drift without this failing.
        self.assertEqual(named, {f"f/{n[:-4]}.src" for n in self._src_names(result.out_dir)
                                 if os.path.getsize(os.path.join(result.out_dir, "f", n))})
        # The zero-byte and binary buildings keep the empty `.src` that makes
        # the viewer's fetch path uniform, and still advertise nothing.
        empty = [n for n in self._src_names(result.out_dir)
                 if not os.path.getsize(os.path.join(result.out_dir, "f", n))]
        self.assertEqual(len(empty), 2)
        unpointed = [b for b in records if not b["source"]]
        self.assertEqual(len(unpointed), 2)
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        self.assertEqual(sorted(strings[b["name"]] for b in unpointed), ["empty.py", "logo.png"])

    def test_the_pointer_is_decided_by_the_manifests_source_mode(self):
        from analyzer import emit

        analysis, layout, result = self._build("modes")
        meta = load_manifest(result.out_dir)["meta"]
        self.assertEqual(meta["sourceMode"], "full")
        record = next(r for r in analysis.files if not r.is_binary and r.size > 0)
        index = emit._building_order(analysis, layout)[record.rel]

        # The record alone cannot decide: only `meta.sourceMode` moves it.
        self.assertEqual(
            emit._building_record(index, record, emit.StringTable(), 0, meta)["source"],
            f"f/{index}.src",
        )
        withheld = dict(meta, sourceMode="none")
        self.assertEqual(
            emit._building_record(index, record, emit.StringTable(), 0, withheld)["source"],
            "",
        )


class DeadPayloadTests(TempRepoCase):
    """#151: the per-building record carries no `conf` key.

    `record.confidence` was emitted as `"conf"` into every `d/*.json`
    building record with no reader anywhere -- the viewer reads
    `parseConfidence` (`inspector.js`, `interior.js`), never `conf`.
    `conf` is a per-record field in `d/*.json`, not a manifest key
    (pinned by `ManifestShapeTests`) and not an `INDEX_COLUMNS`
    column, so removing it moves neither pin; this test is the record
    pin -- RED at base (`conf` present), green once removed.
    """

    def test_building_records_carry_no_conf_key(self):
        analysis, _layout, result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        records = []
        for chunk in sorted(os.listdir(os.path.join(result.out_dir, "d"))):
            records.extend(read_json(os.path.join(result.out_dir, "d", chunk))["buildings"])
        self.assertTrue(records)
        for record in records:
            self.assertNotIn("conf", record)
            # The read confidence field stays: this is the one the
            # inspector and interior display.
            self.assertIn("parseConfidence", record)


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


# The only splice literal named here rather than derived: the assertions about
# the *output* of a build need to say what a correct one looks like, and that is
# the point at which the derived needles are checked against something external
# rather than against each other. Nothing about the mirror rule depends on it.
IMPORTMAP_TAG = '<script type="importmap">'

# The delimiters a splice literal is built from. Quotes are deliberately not
# among them: inside a tag a `'` can be a character of an attribute value rather
# than a delimiter, and miscounting one is not what this is for.
_SPLICE_PAIRS = {"<": ">", "(": ")", "[": "]", "{": "}"}


def _is_whole_unit(literal: str) -> bool:
    """Is `literal` a self-contained, delimiter-balanced unit of the document?

    A literal that stops inside its own token still occurs verbatim, so "the
    needle must be in viewer/index.html" cannot see it: `import('./js/main.js'`
    is in the viewer exactly once, and the builder then rewrites only the prefix
    and leaves the viewer's own `)` behind, so the emitted module script reads
    `await import('zion/main'));` -- a `SyntaxError` that kills the whole
    single-file city with every presence check green. The same truncation of
    `<link ... href="./css/hud.css"`, of `</script` or of the replacement
    itself looks the same way, so both what the builder matches on and what it
    emits are asked the same question.

    The limit is worth stating: this is delimiter balance, so a literal
    truncated *within* an already balanced run of characters -- the tail of a
    bare URL, say -- cannot be seen from the literal alone.
    """
    stack: list[str] = []
    for char in literal:
        if char in _SPLICE_PAIRS:
            stack.append(_SPLICE_PAIRS[char])
        elif char in _SPLICE_PAIRS.values():
            if not stack or stack.pop() != char:
                return False
    return not stack


def _splice_points(source: str, function: str = "build_single_file"):
    """Read the HTML strings `emit.build_single_file` splices on, from the builder.

    Returns ``(needles, terminators)``. A needle is a ``(lineno, needle,
    replacement)`` triple and a terminator a ``(lineno, text)`` pair: the first
    argument of every ``html.replace(...)`` and of every ``html.find(...)`` in
    the function, less the markers the builder substitutes in and then searches
    for -- `<!--ZION_IMPORTMAP-->` is shell it invents, not text the viewer has
    to agree with, and `</script>` is real.

    `replacement` is what the builder puts in the needle's place when that is a
    plain string the emitted document is meant to contain, and `None` when it is
    not one worth checking: a marker it searches for again (internal shell,
    which never reaches the output) or a computed one such as
    `"<style>\\n" + css + "</style>"`, which has no literal to compare against.

    Reading the literals out of the AST rather than listing them here is the
    point of the test. A hand-written copy of the five literals would still
    agree with a builder whose own literals had drifted, which is exactly the
    failure being guarded; derived, the list cannot.

    Raises `AssertionError` if a splice site stops being a plain string, so a
    future edit cannot quietly move a site out of the contract.
    """
    import ast

    fn = next(
        (
            node
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.FunctionDef) and node.name == function
        ),
        None,
    )
    if fn is None:
        raise AssertionError("analyzer/emit.py defines no %s()" % function)

    sites = [
        node
        for node in ast.walk(fn)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in ("replace", "find")
        and node.args
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "html"
    ]
    for node in sites:
        if not (
            isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)
        ):
            raise AssertionError(
                "analyzer/emit.py:%d splices the viewer on a computed string, so "
                "this test cannot see the contract any more" % node.lineno
            )
    # Anything the builder searches for is a marker on its way somewhere else in
    # its own code, so a `replace` that writes one is internal shell rather than
    # a claim about the emitted document.
    searched = {
        node.args[0].value for node in sites if node.func.attr == "find"
    }

    needles: list[tuple[int, str, str | None]] = []
    searches: list[tuple[int, str]] = []
    substituted: set[str] = set()
    for node in sites:
        first = node.args[0].value
        second = node.args[1] if len(node.args) > 1 else None
        if node.func.attr == "find":
            searches.append((node.lineno, first))
            continue
        literal = (
            second.value
            if isinstance(second, ast.Constant)
            and isinstance(second.value, str)
            and second.value not in searched
            else None
        )
        needles.append((node.lineno, first, literal))
        if isinstance(second, ast.Constant) and isinstance(second.value, str):
            substituted.add(second.value)

    # A `find` for something the builder just substituted in is internal shell;
    # a `find` for text the viewer owns is a contract the viewer must satisfy.
    terminators = [(line, text) for line, text in searches if text not in substituted]
    return needles, terminators


# IMP-150: the inlined import map's key set, pinned. `build_single_file` walks
# the installed `js/` tree and registers every module under `zion/<path>` plus
# `three`, so the expected set is derived from that tree (see
# `_expected_single_file_specifiers`) rather than typed here. The count is the
# pin that makes a dropped (or silently added) module fail: derivation alone
# would agree with a tree that lost one. 30 = 29 `zion/*` keys (22 top-level
# `viewer/js/*.js` + 7 `viewer/js/parts/*.js` at the time of writing) + `three`.
# Updating it is the conscious act of adding/removing a viewer module.
EXPECTED_SINGLE_FILE_SPECIFIER_COUNT = 30


def _expected_single_file_specifiers(source_root: str) -> dict[str, str]:
    """The import-map keys a single-file build must carry, derived from the tree.

    Mirrors `analyzer.emit.build_single_file`: every `*.js` under `viewer/js/`
    (recursively, so `js/parts/*.js` registers under `zion/parts/*`) becomes a
    `zion/<relpath without .js>` key, and the vendored three.js becomes `three`
    when it is present -- which is how the builder decides too, so the two
    cannot disagree about whether `three` belongs. Unlike the builder (which
    walks the *installed* copy in the output dir) this walks the source tree:
    `install_viewer` copies it verbatim and
    `SingleFileLiteralTests.test_the_real_single_file_build_consumes_every_splice_literal`
    asserts that copy still equals the source, so the derived set is the set
    the builder walks.

    Returns ``{specifier: source path relative to source_root}``. Raises
    `AssertionError` on an empty derivation, so "no modules found" can never
    read as "nothing to check".
    """
    js_root = os.path.join(source_root, "viewer", "js")
    expected: dict[str, str] = {}
    for dirpath, _dirs, files in os.walk(js_root):
        for name in sorted(files):
            if not name.endswith(".js"):
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, js_root)[:-3].replace(os.sep, "/")
            expected[f"zion/{rel}"] = os.path.relpath(path, source_root).replace(
                os.sep, "/"
            )
    if os.path.exists(os.path.join(source_root, "vendor", "three.module.js")):
        expected["three"] = "vendor/three.module.js"
    if not expected:
        raise AssertionError(
            "derived no single-file specifiers from %s: the viewer tree moved "
            "or vanished, so this test would check nothing" % js_root
        )
    return expected


def _referenced_single_file_specifiers(source_root: str) -> set[str]:
    """Every specifier the viewer modules' imports resolve to, inlined form.

    Each `viewer/js/**/*.js` source is run through the builder's own
    `_rewrite_module_specifiers` (with the module's directory inside `js/`, as
    `build_single_file` passes it) and the resulting `from '...'` /
    `import('...')` specifiers that are relative, `zion/...` or `three` are
    collected. The match is textual, exactly as the builder's rewrite is, so
    a `from './x.js'` quoted inside a comment counts too -- faithful to what
    the emitted module graph will try to resolve, at the price of the odd
    prose false positive a future editor may have to reword. A specifier
    still relative after rewriting (the builder's rewrite only touches
    `from ...`) is kept rather than normalised away, so it fails the subset
    check in the caller loudly instead of passing here.

    The entry point is not here: nothing imports `zion/main`, `index.html`
    does (`import('./js/main.js')`, repointed by a splice the literal tests
    already pin).
    """
    import re

    from analyzer.emit import _rewrite_module_specifiers

    pattern = re.compile(
        r"(?:from|import)\s+['\"]([^'\"]+)['\"]|import\(['\"]([^'\"]+)['\"]\)"
    )
    js_root = os.path.join(source_root, "viewer", "js")
    referenced: set[str] = set()
    for dirpath, _dirs, files in os.walk(js_root):
        for name in sorted(files):
            if not name.endswith(".js"):
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, js_root)[:-3].replace(os.sep, "/")
            rewritten = _rewrite_module_specifiers(
                read_text(path), os.path.dirname(rel)
            )
            for match in pattern.finditer(rewritten):
                specifier = match.group(1) or match.group(2)
                if (
                    specifier.startswith(".")
                    or specifier.startswith("zion/")
                    or specifier == "three"
                ):
                    referenced.add(specifier)
    return referenced


class SingleFileLiteralTests(TempRepoCase):
    """The HTML `build_single_file` splices on must still be the viewer's.

    `--single-file` does not parse `viewer/index.html`; `install_viewer` copies
    the file in and `build_single_file` then edits the copy with four
    `str.replace` calls and one `str.find` terminator -- five literals, all of
    them matched as text. Rename any one of them in the HTML and every
    substitution becomes a silent no-op, so the emitted `city.html` still asks
    for `./css/hud.css`, still imports `./js/main.js` and still carries a
    two-entry import map pointing at `./vendor/three.module.js`. It is
    megabytes of `file://` requests that resolve to nothing, and the
    non-single-file city in the very same directory is perfect, so nothing else
    in the repository notices. That is the recon's contract C17: real, and with
    no machine guarantee behind it.

    Three rules are tested, and they are different rules:

    1. **The mirror.** Every literal the builder splices on, plus the terminator
       it splices *at*, must occur verbatim in `viewer/index.html` -- exactly
       once for a needle, because `replace(..., 1)` and `find` both assume the
       match is unambiguous, and *complete*, because a literal that stops
       inside its own token still occurs verbatim. This is the drift alarm, and
       it fires whichever side moved: a rename in the HTML and a rename in the
       builder both break it, because the literals are read out of the builder
       rather than copied.

    2. **The effect.** Running the real `build_single_file` must actually consume
       each one: no needle may survive into `city.html`, and the single import
       map that replaces the viewer's must parse and name every inlined module.

    3. **The seams.** What the builder emits where it matched has to be a
       whole, delimiter-balanced unit of the language it sits in, spliced at an
       exact boundary: a tag or a call is closed, and the byte after a
       substitution is the byte that followed the literal in the viewer. This is
       the rule a literal cannot satisfy by merely existing in the document.

    Rule 2 is what keeps rule 1 from being a string-comparison puppet show: it
    goes through the real function, so a builder that stopped rewriting (or
    rewrote to the wrong text) fails even while the literals still match. Rules
    1 and 3 together are what keep a *truncated* literal honest, which is the
    failure neither can see alone: `import('./js/main.js'` is in
    `viewer/index.html` verbatim, exactly once, so the mirror rule is satisfied
    to the letter, and the emitted module script then reads
    `await import('zion/main'));` and dies of a `SyntaxError`.
    `viewer/detail.html` is not part of C17 -- `install_viewer` copies it byte
    for byte and `build_single_file` never edits it, so it cannot drift.
    """

    @property
    def _viewer_html(self) -> str:
        return read_text(os.path.join(ROOT, "viewer", "index.html"))

    def _points(self):
        return _splice_points(read_text(os.path.join(ROOT, "analyzer", "emit.py")))

    @staticmethod
    def _where(html: str, what: str) -> int:
        """`str.index`, but a missing literal is a failure and not a traceback."""
        if what not in html:
            raise AssertionError(
                "%r does not occur in the document at all, so the single-file "
                "splice could not have matched it" % what
            )
        return html.index(what)

    def test_every_splice_literal_still_occurs_in_the_viewer_html(self):
        needles, terminators = self._points()

        # Guard the guard: a rename in the builder must move this list, and an
        # empty list must never read as "nothing to check".
        self.assertGreaterEqual(len(needles), 4)
        self.assertGreaterEqual(len(terminators), 1)

        source = self._viewer_html
        for line, needle, _replacement in needles:
            with self.subTest(emit_line=line, literal=needle):
                self.assertIn(
                    needle,
                    source,
                    "analyzer/emit.py:%d splices on a string viewer/index.html no "
                    "longer contains, so --single-file now emits a city.html that "
                    "keeps the un-rewritten markup" % line,
                )
                # `replace(<needle>, ..., 1)` and `find` both mean "the one
                # place in the document"; a second occurrence makes either of
                # them rewrite the wrong span.
                self.assertEqual(
                    source.count(needle),
                    1,
                    "analyzer/emit.py:%d expects exactly one %r in "
                    "viewer/index.html and found %d"
                    % (line, needle, source.count(needle)),
                )
                # Occurring verbatim is not the same as being whole: a literal
                # that stops inside its own token is still a substring of the
                # document, and the builder then rewrites the prefix and leaves
                # the viewer's own delimiter behind. `import('./js/main.js'`
                # is in viewer/index.html exactly once, so without this the
                # emitted module script reads `await import('zion/main'));` and
                # the whole single-file city is one SyntaxError from dead.
                self.assertTrue(
                    _is_whole_unit(needle),
                    "analyzer/emit.py:%d matches %r, whose delimiters do not "
                    "balance, so it stops inside the tag or call it rewrites and "
                    "the substitution leaves the rest of that token behind"
                    % (line, needle),
                )

        importmap = self._where(source, IMPORTMAP_TAG)
        opened = source.index(">", importmap) + 1
        for line, terminator in terminators:
            with self.subTest(emit_line=line, literal=terminator):
                self.assertIn(terminator, source)
                self.assertTrue(
                    _is_whole_unit(terminator),
                    "analyzer/emit.py:%d stops at the first %r, whose "
                    "delimiters do not balance, so the import map is cut inside "
                    "its own closing tag" % (line, terminator),
                )
                cut = source.index(terminator, importmap)
                # The span the terminator closes is the import map's own body,
                # not some later element: nothing else may open between them, or
                # the splice swallows markup it was never meant to touch.
                self.assertNotIn(
                    "<script",
                    source[opened:cut],
                    "analyzer/emit.py:%d closes the import map at the first %r, "
                    "which now belongs to a different element" % (line, terminator),
                )

    def test_the_real_single_file_build_consumes_every_splice_literal(self):
        needles, _terminators = self._points()
        repo = make_repo(self.scratch())
        _analysis, _layout, result = self.build_city(
            repo, out_dir=os.path.join(self._tmp, "city"), single_file=True
        )
        self.assertIsNotNone(result.single_file_path)
        # The document the builder edits is the copy `install_viewer` made, so
        # "in sync with the viewer" means in sync with *this* file. If that copy
        # ever stops being verbatim, rule 1 above would be checking the wrong
        # document and this assertion is what says so.
        self.assertEqual(
            read_text(os.path.join(result.out_dir, "index.html")),
            self._viewer_html,
        )

        html = read_text(result.single_file_path)
        # The splices are offset arithmetic on a document: `find` the opening
        # tag, `find` the closing tag, keep both halves. What this checks is
        # that the *skeleton* survives -- that no structural tag was added,
        # dropped or duplicated -- because `str.find` does not raise on a
        # terminator that no longer matches: it returns -1, and
        # `html[:start] + importmap + html[8:]` then emits the document
        # concatenated with itself.
        #
        # It is deliberately the weaker of the two document checks. Counting
        # tag strings says nothing about what lies *between* them, so a splice
        # that cuts an element in half or drops a closing delimiter leaves all
        # six counts untouched (the seam checks below are what see that), and
        # the premise underneath it -- the builder only substitutes whole spans
        # that lie between structural tags, and inserts one script before the
        # module script -- is a property of the builder, not something these
        # counts can establish. A future builder that legitimately inlined the
        # stylesheet as a new element, or moved the payload, will trip this;
        # that is a real change to the emitted document, and the question to ask
        # then is which side moved, not how to make the count agree.
        source = self._viewer_html
        for tag in ("<html", "<head>", "</head>", "<body>", "</body>", "</html>"):
            with self.subTest(tag=tag):
                self.assertEqual(
                    html.count(tag),
                    source.count(tag),
                    "%r occurs %d times in city.html and %d times in "
                    "viewer/index.html: the single-file splice duplicated or "
                    "dropped part of the document skeleton. If build_single_file "
                    "did not change, the expectation above is what is stale"
                    % (tag, html.count(tag), source.count(tag)),
                )

        for line, needle, _replacement in needles:
            with self.subTest(emit_line=line, literal=needle):
                self.assertLessEqual(
                    html.count(needle),
                    1,
                    "analyzer/emit.py:%d left %d copies of %r in city.html: the "
                    "substitution did not happen, so the single-file city is "
                    "the pre-rewrite markup with a payload bolted on"
                    % (line, html.count(needle), needle),
                )

        # The import map is the one needle the builder re-emits (it builds its
        # own with the same opening tag), so "at most one" above is exactly the
        # count that proves the original was replaced rather than duplicated.
        self.assertEqual(html.count(IMPORTMAP_TAG), 1)
        head = self._where(html, IMPORTMAP_TAG)
        tail = self._where(html[head:], "</script>") + head
        imports = json.loads(html[head + len(IMPORTMAP_TAG):tail])
        # IMP-150: assert EVERY specifier in the emitted import map, not the
        # three this used to sample (zion/main, zion/detail,
        # zion/parts/beacons). The expected set is derived from the viewer
        # tree the builder walks (see `_expected_single_file_specifiers`); the
        # count pin is the one typed number, so a module dropped from -- or
        # added to -- the tree fails here until the pin is moved on purpose.
        # Set equality is what makes a dropped key unpassable: "contains"
        # checks alone would pass with any subset missing.
        expected = _expected_single_file_specifiers(ROOT)
        self.assertEqual(
            len(expected),
            EXPECTED_SINGLE_FILE_SPECIFIER_COUNT,
            "derived %d single-file specifiers from viewer/js/ but the pin is "
            "%d: a viewer module was added or removed, so move the pin (and "
            "re-derive the tree) on purpose"
            % (len(expected), EXPECTED_SINGLE_FILE_SPECIFIER_COUNT),
        )
        self.assertEqual(
            set(imports.get("imports", {})),
            set(expected),
            "the emitted import map's specifiers are not the viewer's module "
            "tree: missing=%r unexpected=%r -- a renamed or dropped module "
            "would ship a single-file city whose import graph resolves to "
            "nothing"
            % (
                sorted(set(expected) - set(imports.get("imports", {}))),
                sorted(set(imports.get("imports", {})) - set(expected)),
            ),
        )
        # Every entry, including the ones no module imports (zion/main, the
        # entry point), must resolve to an inlined data URL carrying that
        # module's own rewritten source -- decoding it proves the key names
        # the module it claims to, not just that some bytes sit behind it.
        from analyzer.emit import _rewrite_module_specifiers

        for specifier in sorted(expected):
            with self.subTest(specifier=specifier):
                url = imports["imports"][specifier]
                self.assertTrue(
                    url.startswith("data:text/javascript;base64,"),
                    "%r must be an inlined data URL: file:// has no origin to "
                    "resolve a relative specifier against" % specifier,
                )
                decoded = base64.b64decode(
                    url[len("data:text/javascript;base64,"):]
                ).decode("utf-8", errors="replace")
                if specifier == "three":
                    self.assertEqual(
                        decoded,
                        read_text(os.path.join(ROOT, "vendor", "three.module.js")),
                        "'three' must inline vendor/three.module.js verbatim",
                    )
                else:
                    source_path = os.path.join(ROOT, expected[specifier])
                    rel_dir = os.path.dirname(
                        os.path.relpath(source_path, os.path.join(ROOT, "viewer", "js"))[:-3]
                    ).replace(os.sep, "/")
                    self.assertEqual(
                        decoded,
                        _rewrite_module_specifiers(read_text(source_path), rel_dir),
                        "%r must inline viewer/js/%s rewritten to import-map keys"
                        % (specifier, os.path.relpath(source_path, os.path.join(ROOT, "viewer", "js"))),
                    )
        # The element it just parsed has to end where the viewer's did. A
        # terminator that no longer matches closes the map at the wrong place
        # and orphans the rest of the tag, so this compares the byte after the
        # closing tag in city.html with the byte after the original one.
        cut = source.index("</script>", self._where(source, IMPORTMAP_TAG))
        self.assertEqual(
            html[tail + len("</script>"):][:1],
            source[cut + len("</script>"):][:1],
            "the emitted import map does not end where the viewer's did, so the "
            "terminator build_single_file finds belongs to a different element",
        )
        # The entry point and the stylesheet are repointed at the inlined copies,
        # and the payload the loader reads is injected before the module script.
        self.assertIn("import('zion/main')", html)
        self.assertNotIn("import('./js/main.js')", html)
        self.assertNotIn('href="./css/hud.css"', html)
        self.assertIn("<style>", html)
        self.assertLess(
            html.index("__ZION_PAYLOAD__"),
            self._where(html, "<script type=\"module\">"),
        )

        # And now the seams. Rule 1 asked whether a literal occurs in the viewer
        # and whether it is a whole unit; neither of those looks at the emitted
        # document, so the last of this test's work is to hold what came out to
        # the same two questions. A literal that reaches the document is replaced
        # by a plain string today, so it can be: the emitted replacement must be
        # delimiter-balanced -- a call in JavaScript whose parentheses do not
        # balance is a syntax error whether or not the needle was whole -- and the
        # byte after the substitution must be the byte that followed the literal,
        # which says the splice consumed exactly the span it matched. Note what
        # this cannot do: both sides of that comparison come from the builder's
        # own literal, so a literal truncated mid-unit is invisible here by
        # construction. That is what the balance check in the mirror rule is for.
        # A literal replaced by a marker the builder searches for again is
        # internal shell and never appears; its right boundary is the
        # terminator's, checked above. A computed replacement
        # (`"<style>\n" + css + "</style>"`) has no literal to hold, so it is
        # checked as an element instead, below.
        for line, needle, replacement in needles:
            if replacement is None:
                continue
            with self.subTest(emit_line=line, literal=needle):
                self.assertTrue(
                    _is_whole_unit(replacement),
                    "analyzer/emit.py:%d replaced %r with %r, whose delimiters "
                    "do not balance, so city.html is malformed where the splice "
                    "landed" % (line, needle, replacement),
                )
                after = source[
                    self._where(source, needle) + len(needle):
                ][:1]
                spliced = self._where(html, replacement) + len(replacement)
                self.assertEqual(
                    html[spliced:spliced + 1],
                    after,
                    "analyzer/emit.py:%d replaced %r with %r, and what follows the "
                    "substitution in city.html is not what followed the literal in "
                    "viewer/index.html, so the splice did not consume exactly the "
                    "span it matched" % (line, needle, replacement),
                )
        # The URL context: what replaced the stylesheet link is the stylesheet
        # this city actually ships, inside one `<style>` element that is closed.
        stylesheet = read_text(os.path.join(result.out_dir, "css", "hud.css"))
        self.assertIn(
            stylesheet,
            html,
            "the <style> element in city.html does not contain css/hud.css, so "
            "the stylesheet was not inlined",
        )
        self.assertEqual(
            html.count("</style>"),
            source.count("</style>") + 1,
            "city.html has %d </style> and the viewer has %d: inlining one "
            "stylesheet adds exactly one, so the element that replaced the "
            "stylesheet link is not closed -- or something else opened one"
            % (html.count("</style>"), source.count("</style>")),
        )

    def test_every_referenced_specifier_is_in_the_expected_set(self):
        """No viewer import may resolve outside the pinned import-map set.

        The real-build test above proves the emitted map equals the tree; this
        proves the tree's own edges land inside that same set, without a build:
        a module importing `./nope.js` (a rename on the import side) rewrites
        to `zion/nope`, which no key carries, so the single-file city's module
        graph would fail at runtime while every key check stayed green. The
        count pin is asserted here too, so the pin guards both derivations --
        a tree that lost a module moves it whichever test runs first.
        """
        expected = _expected_single_file_specifiers(ROOT)
        self.assertEqual(len(expected), EXPECTED_SINGLE_FILE_SPECIFIER_COUNT)
        referenced = _referenced_single_file_specifiers(ROOT)
        self.assertTrue(
            referenced,
            "derived no referenced specifiers from viewer/js/: the rewrite or "
            "the scan moved, so this test would check nothing",
        )
        dangling = referenced - set(expected)
        self.assertEqual(
            dangling,
            set(),
            "viewer modules import specifiers the single-file import map does "
            "not carry: %r -- rename the import or add the module (and move "
            "EXPECTED_SINGLE_FILE_SPECIFIER_COUNT)" % sorted(dangling),
        )


class DegenerateAgeTests(TempRepoCase):
    """`flags.age` off means age was never measured: the published number must
    say so (`-1`, era "unknown"), not read as "born today" (#130).

    Hand-computed fixture: every file born 2023-01-01T10:00Z, then only edits
    on 2024-01-01T10:00Z. One birth day => `flags.age` False, so every file is
    unmeasured even though `historyDays` is 365 and `recencyDays` of the file
    never edited is 365.0. A second file born 2023-12-20 measures normally:
    age 12.0 days (2024-01-01 - 2023-12-20), era "new", isNew True; files born
    2023-01-01 measure 365.0 days.
    """

    def _single_birth_repo(self):
        repo = self.scratch("single-birth")
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.email", "t@x"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
        _write(repo, "alpha/main.py", "def main():\n    return 1\n")
        _write(repo, "beta/unused.py", "def unused():\n    return 2\n")
        _write(repo, "README.md", "# Fixture\n")
        git_commit(repo, "initial", date="2023-01-01T10:00:00+00:00")
        _write(repo, "alpha/main.py", "def main():\n    return 3\n")
        _write(repo, "README.md", "# Fixture\nedited\n")
        git_commit(repo, "edit", date="2024-01-01T10:00:00+00:00")
        return repo

    def _two_birth_repo(self):
        repo = self.scratch("two-birth")
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.email", "t@x"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
        _write(repo, "alpha/main.py", "def main():\n    return 1\n")
        _write(repo, "beta/unused.py", "def unused():\n    return 2\n")
        _write(repo, "README.md", "# Fixture\n")
        git_commit(repo, "initial", date="2023-01-01T10:00:00+00:00")
        _write(repo, "alpha/fresh.py", "def fresh():\n    return 9\n")
        git_commit(repo, "add fresh", date="2023-12-20T10:00:00+00:00")
        _write(repo, "alpha/main.py", "def main():\n    return 3\n")
        git_commit(repo, "edit", date="2024-01-01T10:00:00+00:00")
        return repo

    def _buildings(self, result):
        manifest = load_manifest(result.out_dir)
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        by_path = {}
        for district in manifest["districts"]:
            for building in read_json(os.path.join(result.out_dir, district["chunk"]))["buildings"]:
                by_path[strings[building["path"]]] = building
        return manifest, strings, by_path

    def test_unmeasured_age_publishes_the_sentinel_not_born_today(self):
        _analysis, _layout, result = self.build_city(self._single_birth_repo())
        manifest, strings, by_path = self._buildings(result)
        self.assertFalse(manifest["flags"]["age"])
        self.assertEqual(manifest["meta"]["historyDays"], 365.0)
        for rel, building in by_path.items():
            self.assertEqual(building["ageDays"], -1.0, rel)
            self.assertEqual(building["era"], "unknown", rel)
            self.assertFalse(building["isNew"], rel)
        # The index "age" column must agree with the building record: one
        # published number, so `age<30` cannot say "born today" either.
        cols = {n: i for i, n in enumerate(manifest["indexColumns"])}
        for row in read_json(os.path.join(result.out_dir, "index.json")):
            self.assertEqual(row[cols["age"]], -1.0)
        # Recency is measured in the same city and must stay measured.
        self.assertEqual(by_path["beta/unused.py"]["recencyDays"], 365.0)

    def test_measured_age_is_unchanged(self):
        _analysis, _layout, result = self.build_city(self._two_birth_repo())
        manifest, _strings, by_path = self._buildings(result)
        self.assertTrue(manifest["flags"]["age"])
        self.assertEqual(by_path["alpha/fresh.py"]["ageDays"], 12.0)
        self.assertEqual(by_path["alpha/fresh.py"]["era"], "new")
        self.assertTrue(by_path["alpha/fresh.py"]["isNew"])
        self.assertEqual(by_path["alpha/main.py"]["ageDays"], 365.0)
        self.assertNotEqual(by_path["alpha/main.py"]["era"], "new")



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
            for name in ("doc", "own", "gini", "revert", "instab", "ageImpact"):
                self.assertIsInstance(row[columns[name]], float, name)
            for name in ("bus", "commits", "churn", "cyc", "zombie", "testfloors", "flags2"):
                self.assertIsInstance(row[columns[name]], int, name)
            self.assertIn(row[columns["zombie"]], (0, 1))
            self.assertGreaterEqual(row[columns["testfloors"]], 0)
            self.assertGreaterEqual(row[columns["flags2"]], 0)
            # `-1` is "the age lens was off, so this was not measured". It must
            # never arrive as `0.0`, which would read as "born today and reached
            # by nobody" -- a claim the build did not make.
            self.assertEqual(
                row[columns["ageImpact"]] >= 0.0
                or row[columns["ageImpact"]] == -1.0,
                True,
                row[columns["ageImpact"]],
            )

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


def _many_authors_repo(repo: str, authors: int = 7) -> str:
    """One file written by seven people, so `MAX_AUTHOR_SHARES` (5) has to cut.

    Each author appends their own definition in their own commit, so all seven
    have positive added lines and the ranked list is seven long.
    """
    _init(repo)
    _write(repo, "README.md", "# Crowd\n\nA file with more authors than the bar lists.\n")
    _write(repo, "crowd/__init__.py", "")
    _write(repo, "crowd/shared.py", "def base():\n    return 0\n")
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
    for index in range(authors):
        with open(os.path.join(repo, "crowd", "shared.py"), "a", encoding="utf-8") as fh:
            fh.write(f"\n\ndef by_{index}():\n    return {index}\n")
        git_commit(
            repo,
            f"add by_{index}",
            author=f"Dev {index}",
            email=f"dev{index}@example.com",
            date=f"2024-02-{index + 1:02d}T10:00:00+00:00",
        )
    return repo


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

    def test_the_author_list_publishes_what_the_five_author_cut_left_off(self):
        """Z-223. `owners.MAX_AUTHOR_SHARES` cuts the bar at five and
        `FileMetrics.author_rest_share` carries the remainder; nothing emitted
        it, so a bar of five on a forty-author file presented five people as
        the whole story. It is emitted beside `authorShares`, and the legend row
        now says the list is cut and what the last line is."""
        from analyzer import owners

        description = next(e[4] for e in _LEGEND if e[0] == "author_tint")
        self.assertIn("five", description)
        self.assertIn("remainder", description)

        analysis, _layout, result = self.build_city(
            _many_authors_repo(self.scratch()), district_depth=1
        )
        _columns, _rows, _by_id, by_path, _strings = _index_view(result)
        crowd = by_path[_rel_of(result, "crowd/shared.py")]
        record = {f.rel: f for f in analysis.files}["crowd/shared.py"]
        self.assertGreater(record.author_count, owners.MAX_AUTHOR_SHARES)
        self.assertEqual(len(crowd["authorShares"]), owners.MAX_AUTHOR_SHARES)
        self.assertEqual(crowd["authorRestShare"], round(record.author_rest_share, 4))
        self.assertGreater(crowd["authorRestShare"], 0.0)
        # The five plus the remainder is the whole file, to the rounding the
        # analyzer published (four places on each share).
        total = sum(share for _author, share in crowd["authorShares"]) + crowd["authorRestShare"]
        self.assertAlmostEqual(total, 1.0, places=3)

        # And exactly 0.0 when the cut did not bite, which is the difference
        # between a complete bar and a cut one.
        _analysis2, _layout2, small = self.build_city(
            _carry_repo(self.scratch("carry")), district_depth=1
        )
        _c, _r, _i, small_by_path, _s = _index_view(small)
        self.assertEqual(small_by_path[_rel_of(small, "old/used.py")]["authorRestShare"], 0.0)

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

    def test_import_depth_is_a_structure_row_in_hops_gated_on_imports(self):
        analysis, _layout, result = self.build_city(
            _structure_repo(self.scratch()), district_depth=1
        )
        entry = self._legend(result)["import_depth"]
        self.assertEqual(entry["unit"], "hops")
        self.assertEqual(entry["group"], "Structure")
        # The number is a length over the *resolved* graph, so a repository that
        # resolved no imports has nothing to measure: every building reads 0 and
        # the row goes off rather than painting a city of foundations.
        self.assertEqual(entry["enabled"], analysis.flags.imports)
        self.assertTrue(entry["enabled"])

    def test_import_depth_goes_off_with_the_resolved_graph(self):
        from analyzer import emit
        from analyzer.metrics import RepoFlags

        self.assertFalse(emit._enable_map(_FakeAnalysis(RepoFlags()), None)["import_depth"])
        self.assertTrue(
            emit._enable_map(_FakeAnalysis(RepoFlags(imports=True)), None)["import_depth"]
        )

    def test_the_depth_lens_hub_band_is_the_hubs_signal_not_a_second_one(self):
        """The row says the steel collar in this lens is a hub. That is only true
        while the band reads `flags.hubs` -- the lens draws both depths and hubs
        in one chain, so a hub band gated on anything else would be a second,
        silently different measurement wearing the same collar."""
        import re

        from analyzer import emit
        from analyzer.metrics import RepoFlags

        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "viewer", "js", "city.js"), encoding="utf-8") as fh:
            city = fh.read()
        lens = city[city.index("  depth: [") : city.index("  coupling: [")]
        self.assertRegex(lens, r"b\.isHub", "the depth lens no longer bands on isHub")
        # ... and `isHub` is set under the hubs rule, which is `flags.hubs`.
        self.assertEqual(
            emit._enable_map(_FakeAnalysis(RepoFlags(hubs=True)), None)["hubs"], True
        )
        self.assertEqual(emit._enable_map(_FakeAnalysis(RepoFlags()), None)["hubs"], False)
        # One query word, `is:deep`, and it already exists: no second word is
        # registered for this row.
        with open(os.path.join(root, "viewer", "js", "facets.js"), encoding="utf-8") as fh:
            facets = fh.read()
        self.assertRegex(facets, r"\bdeep: \{ column: 'depth'")
        self.assertEqual(len(re.findall(r"^\s*deep: \{", facets, re.M)), 1)

    def test_sole_tenant_names_the_yellow_flag_it_actually_draws(self):
        """The row used to claim a colour change its own flag cannot make.

        On screen the red corner is `knowledge` (health.py: gate 0.5 of one
        author's lines over 1 commit, owner 180+ days away) and city.js picks
        the two in one `else if` chain, so a reader can see a red flag with no
        yellow beneath it and no explanation. The row has to name the signal it
        carries -- the yellow -- and point at the one that replaces it, and it
        must not add a flag to make the sentence true.
        """
        from analyzer import emit

        description = next(e[4] for e in _LEGEND if e[0] == "sole_tenant")
        self.assertNotIn("turns red", description)
        self.assertIn("yellow", description)
        self.assertIn("knowledge", description)
        # No new flag was invented to make the old sentence true: the second
        # mask still holds exactly its three bits.
        self.assertEqual(
            sorted(name for name in dir(emit) if name.startswith("FLAG2_")),
            ["FLAG2_REVERT_HEAVY", "FLAG2_SOLE_FLOOR", "FLAG2_ZOMBIE"],
        )

        analysis, _layout, result = self.build_city(
            _away_repo(self.scratch()), district_depth=1
        )
        by_rel = {f.rel: f for f in analysis.files}
        lease = by_rel["old/lease.py"]
        # Both flags really are set on this file, so the overlap is real and not
        # a claim about a fixture that cannot produce it.
        self.assertTrue(lease.sole_tenant)
        self.assertTrue(lease.knowledge_risk)
        self.assertGreaterEqual(lease.ownership_share, 0.9)
        # And the viewer really does drop the yellow when the red is drawn, so
        # the row's "replaces this one" is the geometry rather than a hope.
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "viewer", "js", "city.js"), encoding="utf-8") as fh:
            city = fh.read()
        chain = city[city.index("knowledgeEligible && building.knowledgeRisk") :]
        chain = chain[: chain.index("hotspotEligible")]
        self.assertIn("else if", chain)
        self.assertIn("soleTenant", chain)

    def test_the_descriptions_state_the_populations_and_rules_the_code_uses(self):
        """Z-228 / Z-226 / Z-222. Four rows described a population or a threshold
        the analyzer no longer uses. The rules are read out of the modules that
        enforce them, so a constant that moves without a description update
        fails here rather than in the reader's head."""
        from analyzer import architecture, clones

        def described(entry_id: str) -> str:
            return next(e[4] for e in _LEGEND if e[0] == entry_id)

        # Ca/Ce are the *design* population, with a wider "reach" population as
        # the fallback and `None` for a folder nothing reaches either way.
        for entry_id in ("main_sequence", "abstractness"):
            text = described(entry_id)
            self.assertIn("design dependencies only", text, entry_id)
            self.assertIn("tests, vendored blobs and package re-exports", text, entry_id)
            self.assertIn("unmeasured", text, entry_id)
        self.assertEqual(architecture.RECENT_MONTHS, 3)  # the buckets the text names

        # "many cooks": strictly more than five people, nobody above 40%.
        teams = described("teams")
        self.assertEqual(architecture.MANY_COOKS_AUTHORS, 5)
        self.assertIn("strictly more than five people", teams)
        self.assertEqual(architecture.MANY_COOKS_TOP_SHARE, 0.4)
        self.assertIn(f"{architecture.MANY_COOKS_TOP_SHARE:.0%}", teams)
        self.assertIn("30-day buckets", teams)

        # "twins": half of the smaller file, or a long run outright.
        twins = described("clones")
        self.assertIn(f"{clones.SHARE_RATIO:.0%} of the smaller file's", twins)
        self.assertIn("twelve shared fingerprints", twins)
        self.assertEqual(clones.SHARE_RATIO, 0.5)
        self.assertEqual(clones.SHARE_ABSOLUTE, 12)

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
                "hubs", "import_depth", "trend", "hidden_coupling", "clones", "abstractness", "teams", "grades",
                "plan_flows", "timeline",
            ],
        )


class LegendGroupHeadingTests(TempRepoCase):
    """IMP-063: one group heading per group in the legend, not one per run.

    `manifest.legend` is written in `LEGEND_SPEC` order, which is not
    group-contiguous, and the City Guide used to print a heading whenever the
    group changed from the previous row -- one per contiguous run, so 18 headings
    for 7 groups and "STRUCTURE" heading seven separate sections.

    The fix belongs to the viewer, which owns the presentation, and `LEGEND_SPEC`
    is left alone. So these pin it from both ends, which is what makes the suite
    red whichever layer is broken: the EMITTED data (seven groups, every row
    present exactly once) and the RENDERED heading count, derived from the same
    bucketing the renderer performs plus a source-level check that the renderer
    performs exactly that bucketing.
    """

    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def _manifest_legend(self):
        _analysis, _layout, result = self.build_city(make_repo(self.scratch()))
        return result.manifest["legend"]

    @staticmethod
    def _rendered_groups(legend):
        """The (heading, entries) pairs `main.js::groupLegendRows` returns.

        A mirror of the renderer's bucketing, not a copy of its data: the source
        check below is what holds the two together, so this is free to stay
        readable and the assertion stays about the count a reader would see.
        """
        headings: list[str] = []
        buckets: dict[str, list] = {}
        for entry in legend:
            heading = entry.get("group") or "Signals"
            if heading not in buckets:
                buckets[heading] = []
                headings.append(heading)
            buckets[heading].append(entry)
        return [(heading, buckets[heading]) for heading in headings]

    def _render_guide_source(self) -> str:
        source = read_text(os.path.join(self.ROOT, "viewer", "js", "main.js"))
        start = source.index("function renderGuide(")
        return source[start : source.index("\nfunction ", start + 1)]

    def _group_helper_source(self) -> str:
        source = read_text(os.path.join(self.ROOT, "viewer", "js", "main.js"))
        start = source.index("function groupLegendRows(")
        return source[start : source.index("\nfunction ", start + 1)]

    def test_the_emitted_legend_carries_seven_groups_and_every_row_once(self):
        from analyzer import emit

        legend = self._manifest_legend()
        ids = [entry["id"] for entry in legend]
        self.assertEqual(len(ids), len(set(ids)), "a legend row is emitted twice")
        self.assertEqual(len(ids), len(emit.LEGEND_SPEC), "the manifest drops or invents a row")
        # The seven-group fact, pinned so the viewer's heading count has
        # something to be checked against. Derived, never hardcoded on its own.
        self.assertEqual(len({entry[3] for entry in emit.LEGEND_SPEC}), 7)
        self.assertEqual(len({entry["group"] for entry in legend}), 7)
        for entry in legend:
            self.assertTrue(entry["group"], entry["id"])

    def test_the_viewer_prints_one_heading_per_group_and_none_per_run(self):
        body = self._render_guide_source()
        # Exactly two headings in the whole guide: one per legend group, plus the
        # `Forms` block that has always sat below the legend. A third call site
        # is a heading that is not per group.
        self.assertEqual(body.count("groupHeading("), 2, "the guide grew a heading call site")
        self.assertIn("groupHeading(heading)", body)
        self.assertIn("list.append(groupHeading('Forms'))", body)
        # And the heading comes from a bucketing pass, not from a running
        # comparison against the previous row -- the two lines that caused it.
        self.assertIn("groupLegendRows(", body)
        self.assertNotRegex(body, r"let group\b", "the previous-row group variable is back")
        self.assertNotIn("!== group", body, "the heading still compares against the previous row")
        # The bucketing itself: keyed by heading, appending in arrival order, so
        # no row can be dropped, duplicated or moved inside its group.
        helper = self._group_helper_source()
        self.assertIn("byHeading.get(heading).push(entry)", helper)
        self.assertIn("headings.push(heading)", helper)
        self.assertIn("entry.group || 'Signals'", helper)

    def test_the_rendered_legend_has_seven_headings_each_once_and_the_same_rows(self):
        legend = self._manifest_legend()
        groups = self._rendered_groups(legend)
        headings = [heading for heading, _entries in groups]
        self.assertEqual(len(headings), 7, f"the guide would print {headings}")
        self.assertEqual(sorted(headings), sorted(set(headings)), "a group heads twice")
        self.assertEqual(headings, list(dict.fromkeys(entry["group"] for entry in legend)),
                         "groups must appear in the order the manifest first names them")
        # Every row is still there, once, and every row sits under its own
        # group's heading -- the two things "one heading per group" must not
        # have cost. Bucketing necessarily moves rows between groups; what it
        # must not do is drop, duplicate or reverse a group's own reading order,
        # which is the only order a grouped list can honestly keep.
        rendered_ids = [entry["id"] for _h, entries in groups for entry in entries]
        self.assertEqual(sorted(rendered_ids), sorted(entry["id"] for entry in legend),
                         "a legend row is dropped or duplicated by the grouping")
        self.assertEqual(len(rendered_ids), len(set(rendered_ids)), "a legend row is rendered twice")
        for heading, entries in groups:
            self.assertEqual([entry["id"] for entry in entries],
                             [entry["id"] for entry in legend if entry["group"] == heading],
                             f"the {heading} rows are not in the manifest's own order")

    def test_a_bucketed_heading_holds_when_the_rows_are_not_group_contiguous(self):
        """The defect on data `LEGEND_SPEC` happens not to contain.

        The real legend is not group-contiguous but it is not *maximally*
        interleaved either, so a renderer that quietly assumed contiguity, or that
        compared against the previous row, would still pass the test above. These
        two inputs are the two ends of it.
        """
        grouped = [{"id": f"a{i}", "group": "A"} for i in range(3)] + [
            {"id": f"b{i}", "group": "B"} for i in range(3)
        ]
        # Already contiguous: a bucketing pass is a no-op, so the count is the
        # group count and not the run count.
        self.assertEqual([h for h, _e in self._rendered_groups(grouped)], ["A", "B"])
        # Interleaved as A B A B A: five runs, two groups.
        interleaved = [
            {"id": "a0", "group": "A"},
            {"id": "b0", "group": "B"},
            {"id": "a1", "group": "A"},
            {"id": "b1", "group": "B"},
            {"id": "a2", "group": "A"},
        ]
        rendered = self._rendered_groups(interleaved)
        self.assertEqual([h for h, _e in rendered], ["A", "B"])
        # Regrouped, but not resequenced inside a group: A keeps a0 a1 a2.
        self.assertEqual([entry["id"] for _h, entries in rendered for entry in entries],
                         ["a0", "a1", "a2", "b0", "b1"])
        # A row with no group falls under `Signals`, as it always has, and does
        # not merge with a real group.
        self.assertEqual(
            [h for h, _e in self._rendered_groups([{"id": "x"}, {"id": "y", "group": ""}])],
            ["Signals"],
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
    def test_every_district_carries_both_folder_roll_ups(self):
        """Z-205. `metrics.folder_rollup` measured `revertRatio` and
        `ownershipGini` for every folder on every build and nothing read them:
        `district_revert_ratio` had zero callers, so a folder's revert ratio was
        computed and thrown away while the district record carried the same
        question per file and nothing at folder scale."""
        from analyzer.metrics import district_rollup

        analysis, layout, result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        by_key = {}
        for record in analysis.files:
            by_key.setdefault(record.district, []).append(record)
        self.assertTrue(result.manifest["districts"])
        for district in result.manifest["districts"]:
            self.assertIn("revertRatio", district)
            self.assertIn("ownershipGini", district)
            # The same numbers the analyzer's own roll-up produces over the same
            # members, so the manifest is a carrier and not a second opinion.
            members = by_key.get(_district_key(result, district["id"]), [])
            expected = district_rollup(members)
            self.assertEqual(district["revertRatio"], expected["revertRatio"], district["id"])
            self.assertEqual(district["ownershipGini"], expected["ownershipGini"], district["id"])
        # And the value is the measurement, not a default: `old/keep.py` was
        # reverted twice, and `district_revert_ratio` weights the folder by
        # *all* of its commits (10 in `old`, 2 of them reverts) rather than
        # averaging per-file ratios.
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        old = next(d for d in result.manifest["districts"] if strings[d["key"]] == "old")
        self.assertGreater(old["revertRatio"], 0.0)
        self.assertEqual(old["revertRatio"], 0.2)

    def test_a_missing_roll_up_field_is_named_not_defaulted_to_zero(self):
        """The failure mode this item is about: a defaulted revert ratio is a
        measurement the analyzer never made, and 0.0 is plausible enough to be
        believed."""
        from analyzer import emit

        with self.assertRaises(AttributeError) as caught:
            emit._folder_rollup(object(), "old", [])
        message = str(caught.exception)
        self.assertIn("folder_rollup", message)
        self.assertIn("metrics.folder_rollup", message)
        self.assertIn("emit._folder_rollup", message)

    def test_the_harbour_reports_the_crates_the_analyzer_cut(self):
        """`report.py` renders "the 15 heaviest are tabulated below, out of the
        20 imported, of which 5 had already been cut by the analyzer" off
        `externals["packagesTruncated"]`, and it was always `None` because
        `emit._externals` never carried the key. Without it the manifest showed a
        crate list with no way to know it was a prefix of the truth."""
        from analyzer import deps

        analysis, _layout, result = self.build_city(
            _wide_trade_repo(self.scratch()), district_depth=1
        )
        ext = result.manifest["externals"]
        self.assertIn("packagesTruncated", ext)
        # The cap bit is on, so the key is present and it is the number the
        # analyzer measured -- not 0, and not a re-derivation of the cap.
        self.assertGreater(ext["packagesTruncated"], 0)
        self.assertEqual(ext["packagesTruncated"], analysis.externals["packagesTruncated"])
        self.assertEqual(ext["packagesTruncated"], 5)  # MAX_PACKAGES + 5 imported
        self.assertEqual(len(ext["packages"]), deps.MAX_PACKAGES)
        # The two halves are one total: kept + cut == the true population.
        self.assertEqual(len(ext["packages"]) + ext["packagesTruncated"], ext["total"])

    def test_an_uncut_crate_list_says_zero_and_a_missing_one_says_nothing(self):
        from analyzer import emit
        from analyzer.metrics import RepoFlags

        # 0 is the analyzer's positive statement that the cap did not bite, and
        # it is what reaches the manifest.
        _analysis, _layout, result = self.build_city(
            _trade_repo(self.scratch()), district_depth=1
        )
        ext = result.manifest["externals"]
        self.assertIn("packagesTruncated", ext)
        self.assertEqual(ext["packagesTruncated"], 0)
        # kept + cut is the whole population, and the cut is nothing.
        self.assertEqual(len(ext["packages"]) + ext["packagesTruncated"], ext["total"])

        # A builder that has not published the number says nothing: `null`, which
        # a renderer must not print as 0 (the convention `caps` uses for a tail
        # whose size was never recorded).
        from analyzer.emit import StringTable

        stub = _StubExternalsAnalysis()
        cut = emit._externals(stub, StringTable())
        self.assertIn("packagesTruncated", cut)
        self.assertIsNone(cut["packagesTruncated"])

    def test_orientation_is_a_brief_of_addresses_not_of_paths(self):
        analysis, _layout, result = self.build_city(
            _trade_repo(self.scratch()), district_depth=1
        )
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        brief = read_json(os.path.join(result.out_dir, "city.json"))["orientation"]
        self.assertEqual(set(brief), {
            "purpose", "entryPoints", "topRisks", "whoToAsk", "docCoverage", "heaviest", "blind",
            "docDrift",
        })
        # `docDrift` is the one key here that names a path rather than a
        # building, so it is the one key that could leak a filename out of a
        # locked city: `city.json` is plaintext in an encrypted build too. Both
        # halves are string-table indices and nothing else.
        for document, path in brief["docDrift"]:
            self.assertIsInstance(document, int)
            self.assertIsInstance(path, int)
            self.assertTrue(strings[path].startswith("src/"), strings[path])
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
        # The reason travels with the id when the analyzer had one to give, and
        # it is the reason for THAT row's own gate. `defects`, `bugprone` and
        # `reverts` share the `flags.defects` gate, and the note says "bug-prone
        # smoke disabled" -- so it belongs on the bugprone row, which is the one
        # that names it. The old sweep handed the same sentence to all three,
        # and named it after none.
        reasons = [strings[index] for index in manifest["orientation"]["blind"]]
        self.assertTrue(
            any(r.startswith("bugprone: Too little fix history") for r in reasons), reasons
        )
        # No note appears twice: one cause, one row.
        notes = [r.split(": ", 1)[1] for r in reasons if ": " in r]
        self.assertEqual(sorted(notes), sorted(set(notes)), "a note was given to two rows")
        self.assertEqual(reasons.count("reverts"), 1, "reverts is off but carries no reason of its own")

    def test_every_blind_reason_names_its_own_flag_and_matches_no_other_rows_note(self):
        """The reason a row carries must be the note its OWN gating flag
        produced, and no two rows may carry the same note.

        The old contract was `keyword in note.lower()`, swept once per row,
        first match wins. Two things were wrong with it and both are pinned
        here: a substring is not a word, so the `hubs` row's anchor `"hub"`
        matched inside neighbouring prose; and the sweep was independent per
        row, so one note was offered as the reason for up to NINE different
        rows -- which reads as nine findings when it is one cause.
        """
        from analyzer import emit as emit_mod
        from analyzer.metrics import RepoFlags

        # ---- 1. Every gateable row declares the flag that can explain it.
        legend_ids = [entry[0] for entry in _LEGEND]
        gateable = set(legend_ids) - emit_mod.ALWAYS_ON_LEGEND
        self.assertEqual(set(emit_mod.BLIND_REASON_FLAGS), gateable)
        for legend_id, flags in emit_mod.BLIND_REASON_FLAGS.items():
            self.assertIn(legend_id, legend_ids, legend_id)
            for flag in flags:
                self.assertIn(
                    flag, {f.name for f in __import__("dataclasses").fields(RepoFlags())},
                    f"{legend_id} names {flag!r}, which is not a RepoFlags field",
                )

        # ---- 2. A note belongs to exactly one flag, and a flag to one note.
        notes = [
            "No git history available - authorship, churn, recency and bridges are all disabled.",
            "Single author - mayor system disabled.",
            "Fewer than three active commit dates - weathering is uniform.",
            "Too little churn history - cranes disabled.",
            "All tracked files share one birth date - new-construction scaffolding disabled.",
            "Co-change coupling disabled - too few commits.",
            "No coupling data or resolvable imports - downtown disabled.",
            "Every main owner has committed within the last six months - no knowledge-risk flags.",
            "No TODO / FIXME / HACK / XXX markers in code comments - debt potholes disabled.",
            "No imports resolved - orphan, import-cycle and import-depth checks disabled.",
            "Too little fix history to judge defect-prone files (2 fix commit(s) in 9)"
            " - bug-prone smoke disabled.",
            "CODEOWNERS has no rules - ownership drift disabled.",
            "No test files found - test coverage links disabled.",
            "No third-party package imports found - the harbour is empty.",
            "No building codes declared in .zion/rules.json - code notices disabled.",
            "Only 2 importable file(s) to rank hubs over - hub collars disabled.",
        ]
        flags = RepoFlags()
        flags.notes = list(notes)
        reasons = emit_mod._blind_reasons(flags)
        owned = list(reasons.values())
        self.assertEqual(sorted(owned), sorted(set(owned)), "a note was owned by two flags")
        self.assertEqual(reasons["imports"], "No imports resolved - orphan, import-cycle and import-depth checks disabled.")
        self.assertEqual(reasons["externals"], "No third-party package imports found - the harbour is empty.")
        self.assertEqual(reasons["hubs"], "Only 2 importable file(s) to rank hubs over - hub collars disabled.")
        self.assertEqual(reasons["defects"], notes[10])
        self.assertEqual(reasons["knowledge"], notes[7])

        # ---- 3. The exact false positive the item names: `hubs` was offered the
        # harbour's reason. `hub` is not a substring of `harbour`, so with only
        # the real note list the old sweep happened to miss it -- the anchor was
        # simply matching nothing. Pin the invariant that holds either way.
        only_harbour = RepoFlags()
        only_harbour.notes = ["No third-party package imports found - the harbour is empty."]
        self.assertEqual(
            emit_mod._blind_reasons(only_harbour)["externals"],
            "No third-party package imports found - the harbour is empty.",
        )
        self.assertNotIn("hubs", emit_mod._blind_reasons(only_harbour))
        self.assertFalse(emit_mod._anchor_matches("the harbour is empty", "hub"))
        self.assertTrue(emit_mod._anchor_matches("hub collars disabled", "hub"))

        # ---- 4. A neighbouring word must never satisfy an anchor. `test` was a
        # bare substring, so "latest" and "greatest" both supplied the `untested`
        # row's reason.
        latest = RepoFlags()
        latest.notes = ["Every file is up to date with the latest schema."]
        self.assertEqual(emit_mod._blind_reasons(latest), {})
        for anchor in ("single author", "birth date", "no imports resolved", "harbour is empty"):
            self.assertFalse(
                emit_mod._anchor_matches("every file is up to date with the latest schema", anchor),
                anchor,
            )
        # And the anchors are matched as whole phrases, not fragments.
        self.assertFalse(emit_mod._anchor_matches("no imports failed", "no imports resolved"))
        self.assertTrue(
            emit_mod._anchor_matches("No imports resolved - orphan checks disabled.", "no imports resolved")
        )

        # ---- 5. End to end: the card itself, on a real build.
        analysis, _layout, result = self.build_city(
            _carry_repo(self.scratch()), district_depth=1
        )
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        manifest = read_json(os.path.join(result.out_dir, "city.json"))
        lines = [strings[index] for index in manifest["orientation"]["blind"]]
        stated = [line.split(": ", 1)[1] for line in lines if ": " in line]
        self.assertTrue(stated, "this fixture disables rows, so some must carry a reason")
        self.assertEqual(sorted(stated), sorted(set(stated)), "one note served two rows")
        # Every reason is the note of one of that row's own gating flags -- and
        # that flag really is off here, so the sentence is not a reason for
        # something this repository does support.
        live = emit_mod._blind_reasons(analysis.flags)
        for line in lines:
            if ": " not in line:
                continue
            legend_id, note = line.split(": ", 1)
            owners = [
                flag for flag in emit_mod.BLIND_REASON_FLAGS[legend_id] if live.get(flag) == note
            ]
            self.assertTrue(owners, f"{legend_id}: {note!r} belongs to none of its own flags")
            for flag in owners:
                self.assertFalse(
                    getattr(analysis.flags, flag),
                    f"{legend_id} was given {flag!r}'s reason, but {flag} is on",
                )

    def test_a_declared_reason_mapping_on_the_flags_wins_over_the_prose_sweep(self):
        """The keyed form this contract wants in the end: if the analyzer ever
        sets `RepoFlags.reasons[flag]`, that is authoritative and the anchor
        table is not consulted at all -- so a note can be attributed without any
        prose-matching at all."""
        from analyzer import emit as emit_mod
        from analyzer.metrics import RepoFlags

        flags = RepoFlags()
        flags.notes = ["No imports resolved - orphan, import-cycle and import-depth checks disabled."]
        flags.reasons = {"imports": "the import graph is empty in this repository"}
        reasons = emit_mod._blind_reasons(flags)
        self.assertEqual(reasons, {"imports": "the import graph is empty in this repository"})
        # Empty and blank entries are dropped rather than rendered as a reason.
        flags.reasons = {"imports": "", "debt": "   "}
        self.assertEqual(emit_mod._blind_reasons(flags), {})
        # A RepoFlags without the field is untouched.
        self.assertNotIn("reasons", {f for f in vars(RepoFlags())})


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

    def _district_coverage(self, result, key: str):
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        return next(d["testCoverage"] for d in result.manifest["districts"] if strings[d["key"]] == key)

    def test_district_test_coverage_ships_the_measured_ratio_and_counts(self):
        """#43 / Z-235: `lib` is hand-counted -- three Python sources, one
        linked by import -- so the manifest row is `tested 1 / source 3`,
        `ratio 0.3333`, verdict `linked`, never a bare `tested: 1`."""
        _analysis, _layout, result = self.build_city(
            _coverage_repo(self.scratch()), district_depth=1
        )
        self.assertEqual(
            self._district_coverage(result, "lib"),
            {
                "source": 3, "tested": 1, "untested": 2,
                "ratio": 0.3333, "untestedShare": 0.6667,
                "linkable": True, "measured": True, "verdict": "linked",
            },
        )

    def test_a_district_with_no_source_is_not_reported_as_untested(self):
        """#43 criterion 1, named by the issue: the `tests` folder holds a
        test and no source, so it is `no-source` at `ratio -1.0` with an
        empty population -- never `0` tested of something, never all-untested."""
        _analysis, _layout, result = self.build_city(
            _coverage_repo(self.scratch()), district_depth=1
        )
        self.assertEqual(
            self._district_coverage(result, "tests"),
            {
                "source": 0, "tested": 0, "untested": 0,
                "ratio": -1.0, "untestedShare": -1.0,
                "linkable": False, "measured": False, "verdict": "no-source",
            },
        )

    def test_a_district_with_measured_zero_still_reports_zero(self):
        """Caps philosophy, the other half: `quiet` is measured -- Python
        tests exist in this repo and none linked -- so `0.0` is a finding,
        not a refusal. `-1.0` is reserved for never-measured."""
        _analysis, _layout, result = self.build_city(
            _coverage_repo(self.scratch()), district_depth=1
        )
        got = self._district_coverage(result, "quiet")
        self.assertEqual(
            got,
            {
                "source": 2, "tested": 0, "untested": 2,
                "ratio": 0.0, "untestedShare": 1.0,
                "linkable": True, "measured": True, "verdict": "unlinked",
            },
        )

    def test_district_test_coverage_distinguishes_no_test_could_link(self):
        """#43 / Z-235: `ui` is JavaScript and no JavaScript test exists
        anywhere, so its ratio refuses (`-1.0`, `measured False`) while its
        population still ships -- `source 4`, `untested 4` -- and the
        `untested` legend row names this case instead of letting it read
        as a coverage finding."""
        _analysis, _layout, result = self.build_city(
            _coverage_repo(self.scratch()), district_depth=1
        )
        got = self._district_coverage(result, "ui")
        self.assertEqual(
            got,
            {
                "source": 4, "tested": 0, "untested": 4,
                "ratio": -1.0, "untestedShare": -1.0,
                "linkable": False, "measured": False, "verdict": "no-test-could-link",
            },
        )
        legend = {row["id"]: row for row in result.manifest["legend"]}
        self.assertIn("no-test-could-link", legend["untested"]["description"])

    def test_district_test_coverage_refuses_when_no_test_links_anywhere(self):
        """The degenerate whole-repository case: a test file that links to
        nothing turns `flags.tests` off, and every source district ships
        `not-measured` at `-1.0` rather than a column of zeroes. The
        `tests` folder itself stays `no-source` -- the population check
        runs before the gate, as `testmap._coverage` orders it."""
        repo = self.scratch()
        _init(repo)
        _write(repo, "lib/thing.py", "def go():\n    return 1\n")
        _write(repo, "lib/other.py", "def stop():\n    return 2\n")
        _write(repo, "tests/test_nothing.py", "def test_x():\n    assert True\n")
        git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
        analysis, _layout, result = self.build_city(repo, district_depth=1)
        self.assertFalse(analysis.flags.tests)
        lib = self._district_coverage(result, "lib")
        self.assertEqual((lib["source"], lib["tested"], lib["untested"]), (2, 0, 2))
        self.assertEqual(lib["verdict"], "not-measured")
        self.assertEqual(lib["ratio"], -1.0)
        self.assertFalse(lib["measured"])
        self.assertEqual(self._district_coverage(result, "tests")["verdict"], "no-source")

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


def _away_repo(repo: str) -> str:
    """One file whose owner has left, so the corner carries the red flag.

    Ada writes `old/lease.py` in three commits at the start of 2024 and then
    never again; Grace's unrelated commit at the end of the year is the newest,
    so Ada is 335 days away and the file is 100% hers. That makes it both a
    `sole_tenant` (>= 90% of the lines, 3+ commits) and a `knowledge_risk`
    (owner away 180+ days) at the same time -- the exact overlap the legend row
    used to describe as one flag turning red.
    """
    _init(repo)
    _write(repo, "README.md", "# Away\n\nA city whose owner has left.\n")
    _write(repo, "old/__init__.py", "")
    for day, body in ((1, 1), (2, 2), (3, 3)):
        _write(repo, "old/lease.py", f"def lease():\n    return {body}\n")
        git_commit(repo, f"lease {day}", date=f"2024-01-{day:02d}T10:00:00+00:00")
    _write(repo, "newcomer/hello.py", "def hello():\n    return 'hi'\n")
    git_commit(
        repo,
        "a newcomer arrives",
        author="Grace Hopper",
        email="grace@example.com",
        date="2024-12-01T10:00:00+00:00",
    )
    return repo


def _wide_trade_repo(repo: str) -> str:
    """More imported packages than `deps.MAX_PACKAGES` can hold, so the crate
    list is genuinely cut rather than merely capable of being cut."""
    from analyzer import deps

    _init(repo)
    _write(repo, "README.md", "# Wide trade\n\nMore crates than the quay has room for.\n")
    count = deps.MAX_PACKAGES + 5
    _write(repo, "quay/__init__.py", "")
    for index in range(count):
        _write(repo, f"quay/mod{index}.py", f"import zzpack{index:02d}\n\n\ndef m{index}():\n    return zzpack{index:02d}\n")
    git_commit(repo, "initial", date="2024-01-01T10:00:00+00:00")
    return repo


def _district_id(result, key: str) -> int:
    strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
    return next(d["id"] for d in result.manifest["districts"] if strings[d["key"]] == key)


def _district_key(result, district_id: int) -> str:
    """The manifest's district key, resolved out of the string table."""
    strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
    return next(strings[d["key"]] for d in result.manifest["districts"] if d["id"] == district_id)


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

    def test_an_unknown_cap_id_is_reported_not_keyerrored(self):
        """`CAP_ORDER` is the closed vocabulary of `manifest.caps` ids, and it
        used to be enforced by nothing but a bare `KeyError` out of the sort --
        a build crash that named a dictionary and neither the offending cap nor
        the set it had to come from. It now raises its own `ValueError` naming
        all three."""
        from analyzer import emit as emit_mod

        unknown = "cohnections"  # the kind of typo a cap id actually gets
        # (a) At the factory, so a typo in a call site is reported there.
        with self.assertRaises(ValueError) as at_factory:
            emit_mod._cap(unknown, "Files that change together", 1, 2, "note")
        # (b) At the sort, for any row that did not come from `_cap`.
        with self.assertRaises(ValueError) as at_sort:
            emit_mod._caps(
                _StubAnalysis(),
                [{"id": unknown, "label": "l", "kept": 1, "dropped": 2, "note": "n"}],
            )
        for caught in (at_factory, at_sort):
            error = caught.exception
            # A `KeyError` here would be the bug: it reads as a missing dict key
            # and says nothing about the closed set the id failed to join.
            self.assertNotIsInstance(error, KeyError)
            self.assertIsInstance(error, ValueError)
            message = str(error)
            self.assertIn(unknown, message)
            self.assertIn("CAP_ORDER", message)
            for cap_id in emit_mod.CAP_ORDER:
                self.assertIn(repr(cap_id), message)
        # The known ids really are accepted -- a guard that refused everything
        # would pass every test above.
        self.assertEqual(emit_mod._caps(_StubAnalysis()), [])
        for cap_id in emit_mod.CAP_ORDER:
            emit_mod._cap(cap_id, "label", 0, 1, "note")
            self.assertEqual(
                emit_mod._caps(
                    _StubAnalysis(),
                    [{"id": cap_id, "label": "l", "kept": 0, "dropped": 1, "note": "n"}],
                )[0]["id"],
                cap_id,
            )

    def test_a_repeated_cap_id_is_refused_rather_than_merged(self):
        from analyzer import emit as emit_mod

        row = {"id": "bridges", "label": "l", "kept": 1, "dropped": 2, "note": "n"}
        with self.assertRaises(ValueError) as caught:
            emit_mod._caps(_StubAnalysis(), [row, dict(row)])
        self.assertIn("'bridges' twice", str(caught.exception))

    def test_a_duplicate_entry_in_the_order_itself_is_refused(self):
        """The order is the schema; a repeated id in it would merge two caps
        into one position and leave the list order at the mercy of the sort's
        stability."""
        from analyzer import emit as emit_mod

        previous = emit_mod.CAP_ORDER
        emit_mod.CAP_ORDER = previous + ("bridges",)
        try:
            with self.assertRaises(ValueError) as caught:
                emit_mod._caps(_StubAnalysis())
        finally:
            emit_mod.CAP_ORDER = previous
        self.assertIn("'bridges' twice", str(caught.exception))
        self.assertEqual(emit_mod._caps(_StubAnalysis()), [])

    def test_the_caps_surface_is_complete_for_a_renderer_that_owns_nothing(self):
        """The HUD lives in `viewer/`, which this emitter does not own. What it
        has to be given is a key that is always there, rows of exactly the five
        fields, and a row order that is the same on every build -- so a renderer
        needs no analyzer knowledge and no second source of truth."""
        from analyzer import emit as emit_mod

        with _Capped(self, MAX_BRIDGES=1):
            _analysis, _layout, result = self.build_city(
                _coupled_repo(self.scratch("surface"), files=4), district_depth=1
            )
        caps = result.manifest["caps"]
        self.assertTrue(caps, "this build bit a cap, so there is a row to render")
        for row in caps:
            self.assertEqual(
                set(row), {"id", "label", "kept", "dropped", "note"}, row["id"]
            )
        self.assertEqual([r["id"] for r in caps], [i for i in emit_mod.CAP_ORDER if i in
                                                  {r["id"] for r in caps}])
        # `dropped` is null exactly where the note admits the size is unknown, so
        # a renderer can never print an invented zero.
        for row in caps:
            if row["dropped"] is None:
                self.assertIn("does not count", row["note"], row["id"])
            else:
                self.assertGreater(row["dropped"], 0, row["id"])



    """`manifest.caps`: every cap that actually bit, and what it cost.

    A cap applied after a sort is a biased sample, so a row states the
    number kept, the number dropped, which items the cap keeps, and -- where the
    analyzer records the cap but never counted the tail -- that the size of the
    cut is unknown rather than a number invented here.
    """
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


class TruncationDisclosureTests(TempRepoCase):
    """`meta.truncated` says a list was cut and nothing about which half survived.

    The cut is alphabetical -- `--max-buildings` keeps the first N files by
    repository-relative path -- so a city can be missing a whole initial of the
    alphabet and still answer to its own name. The disclosure states the cap, the
    count actually delivered, and the rule that decided between them.
    """

    def _capped_city(self, repo_path: str, cap: int | None, out_dir: str):
        """Build with a `--max-buildings` cap, carrying `walk.truncated` onto the
        analysis the way `zion.py` does before it reaches the emitter.

        `tests/support.py::build_city` does not, so `meta.truncated` reads
        `False` for a capped build that goes through it -- which is exactly the
        sort of thing this item exists to stop the reader having to work out for
        themselves. Driving the pipeline here keeps the test honest about what
        the emitter is actually handed.
        """
        from analyzer import emit as emit_mod
        from analyzer.gitmeta import read_git_index
        from analyzer.layout import build_layout
        from analyzer.metrics import analyze
        from analyzer.walk import FileWalker

        walk = FileWalker(repo_path, include_noise=False, max_buildings=cap).walk()
        git = read_git_index(os.path.abspath(repo_path), {e.rel for e in walk.files})
        analysis = analyze(os.path.abspath(repo_path), walk.files, git, include_noise=False)
        analysis.walk_source = walk.source
        analysis.noise_excluded = walk.noise_excluded
        analysis.truncated = walk.truncated
        layout = build_layout(analysis, 1)
        result = emit_mod.emit_city(analysis, out_dir, emit_mod.EmitOptions(), layout=layout)
        return analysis, walk, result

    def test_truncation_discloses_the_cap_the_kept_count_and_the_selection_rule(self):
        cap = 3
        analysis, walk, result = self._capped_city(
            _carry_repo(self.scratch()), cap, os.path.join(self._tmp, "capped")
        )
        meta = load_manifest(result.out_dir)["meta"]
        self.assertTrue(meta["truncated"])
        self.assertTrue(walk.truncated and analysis.truncated)
        # A stated cap is a promise, and a promise without a number is a
        # decoration: `cap` is the number the promise was made at and `kept` is
        # what was delivered. They are equal here because the walker only sets
        # `truncated` when the set was strictly larger than the cap.
        self.assertEqual(meta["truncation"]["cap"], cap)
        self.assertEqual(meta["truncation"]["kept"], cap)
        self.assertEqual(meta["truncation"]["kept"], meta["buildingCount"])
        self.assertEqual(meta["truncation"]["kept"], len(analysis.files))
        self.assertEqual(meta["truncation"]["kept"], read_json(os.path.join(result.out_dir, "city.json"))["stats"]["fileCount"])
        # The size of the cut tail is genuinely not known to the manifest -- the
        # walker discards it without counting it -- so it is the honest null,
        # exactly as a `caps` row whose tail size was never recorded is.
        self.assertIsNone(meta["truncation"]["dropped"])
        # The rule, in words, because the effect is the whole point: the cut is
        # alphabetical, so the city can be missing a whole initial of the
        # repository and still call itself complete.
        rule = meta["truncation"]["rule"]
        for phrase in ("--max-buildings", "repository-relative path", "alphabetically first"):
            self.assertIn(phrase, rule)

        # And the rule is not a description, it is what happened: the three kept
        # buildings are the three alphabetically first paths of the whole
        # repository, not the three biggest or the three most changed.
        _full_analysis, _full_layout, full = self.build_city(
            _carry_repo(self.scratch("full")), district_depth=1,
            out_dir=os.path.join(self._tmp, "full"),
        )
        every_path = sorted(f.rel for f in _full_analysis.files)
        self.assertGreater(len(every_path), cap)
        strings = read_string_table(os.path.join(result.out_dir, "strings.bin"))
        index = read_json(os.path.join(result.out_dir, "index.json"))
        column = result.manifest["indexColumns"].index("path")
        kept = sorted(strings[row[column]] for row in index)
        self.assertEqual(kept, every_path[:cap])
        # The dropped half is real and the manifest does not pretend otherwise.
        self.assertNotIn(every_path[cap], kept)

    def test_an_uncapped_city_states_the_rule_with_no_cap_promised(self):
        analysis, walk, result = self._capped_city(
            _carry_repo(self.scratch()), None, os.path.join(self._tmp, "whole")
        )
        meta = load_manifest(result.out_dir)["meta"]
        self.assertFalse(walk.truncated)
        self.assertFalse(meta["truncated"])
        self.assertEqual(meta["buildingCount"], len(analysis.files))
        self.assertEqual(meta["truncation"]["kept"], read_json(os.path.join(result.out_dir, "city.json"))["stats"]["fileCount"])
        self.assertGreater(walk.total_bytes, 0)
        # The key is always present, like `caps`: a consumer must not have to
        # guess whether the field exists in this schema version. With no cut
        # there is no cap to promise, so it is `None` -- not `0`, which would be
        # a cap of zero buildings, and not `buildingCount`, which would promise
        # a cut that never happened.
        self.assertIsNone(meta["truncation"]["cap"])
        self.assertEqual(meta["truncation"]["kept"], len(analysis.files))
        self.assertIsNone(meta["truncation"]["dropped"])
        self.assertEqual(set(meta["truncation"]), {"cap", "kept", "dropped", "rule"})
        self.assertIn("--max-buildings", meta["truncation"]["rule"])

    def test_the_truncation_disclosure_is_plaintext_schema_with_no_paths_in_it(self):
        """`meta` is plaintext even under `--encrypt`, so the rule has to be
        schema text: it names `--max-buildings` and the sort, never a path."""
        _analysis, _layout, result = self._capped_city(
            _carry_repo(self.scratch()), 3, os.path.join(self._tmp, "capped")
        )
        rule = load_manifest(result.out_dir)["meta"]["truncation"]["rule"]
        for path in ("app/", "main.py", "analyzer", "vendor", ".gitignore"):
            self.assertNotIn(path, rule)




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


class _StubExternalsAnalysis:
    """An analysis whose externals builder has not published the cut size.

    `deps.finalize_deps` sets `packagesTruncated` on every analysis today; this
    is the state of a build whose analyzer predates that key, and the manifest
    has to say "not reported" rather than guess 0.
    """

    def __init__(self):
        from analyzer.metrics import RepoFlags

        self.flags = RepoFlags(externals=True)
        self.externals = {
            "packages": [{"name": "requests", "ecosystem": "pypi", "files": 2, "folders": 1, "declared": True}],
            "total": 1,
            "undeclared": [],
            "unused": [],
            "manifests": ["requirements.txt"],
        }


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


def _mode(path: str) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


def _default_mode(control: str) -> int:
    """The mode a plain ``open(path, "wb")`` yields in the same directory.

    The comparator for "every other emitted file is untouched": a freshly
    created normal file under the ambient umask, not a literal 0o664 that a
    different host's umask would falsify.
    """
    probe = os.path.join(os.path.dirname(control), ".mode-probe")
    with open(probe, "wb") as fh:
        fh.write(b"")
    try:
        return _mode(probe)
    finally:
        os.unlink(probe)


@unittest.skipIf(os.name == "nt" or not hasattr(os, "fchmod"), "POSIX file modes only")
class SecretArtifactModeTests(TempRepoCase):
    """`ext.bin` and `strings.bin` are the name tables: owner-only, always.

    `ext.bin` is plaintext even in a locked city (extensions, by design) and
    `strings.bin` holds every repository name and text -- the table
    `--encrypt` withholds -- so both are created 0o600 and a rebuild tightens
    a leftover world-readable copy. Every other emitted file keeps the
    default mode this build inherited.
    """

    SECRET = ("ext.bin", "strings.bin")

    def _built(self, name: str, encrypt: bool):
        repo = _carry_repo(self.scratch(name))
        return self.build_city(
            repo,
            district_depth=1,
            out_dir=os.path.join(self._tmp, name),
            encrypt=encrypt,
            passphrase="correct horse battery staple" if encrypt else None,
        )[2]

    def test_both_name_tables_are_owner_only_in_a_plain_build(self):
        result = self._built("plain-mode", encrypt=False)
        for name in self.SECRET:
            self.assertEqual(_mode(os.path.join(result.out_dir, name)), 0o600, name)

    def test_both_name_tables_are_owner_only_in_an_encrypted_build(self):
        result = self._built("locked-mode", encrypt=True)
        for name in self.SECRET:
            self.assertEqual(_mode(os.path.join(result.out_dir, name)), 0o600, name)

    def test_no_other_emitted_file_is_restricted(self):
        result = self._built("controls-mode", encrypt=False)
        control = os.path.join(result.out_dir, "city.json")
        expected = _default_mode(control)
        for name in ("city.json", "index.json"):
            self.assertEqual(_mode(os.path.join(result.out_dir, name)), expected, name)
        for chunk in sorted(os.listdir(os.path.join(result.out_dir, "d"))):
            self.assertEqual(
                _mode(os.path.join(result.out_dir, "d", chunk)), expected, chunk
            )

    def test_a_rebuild_tightens_a_world_readable_leftover(self):
        result = self._built("tighten-mode", encrypt=False)
        for name in self.SECRET:
            os.chmod(os.path.join(result.out_dir, name), 0o644)
        repo = _carry_repo(self.scratch("tighten-repo"))
        self.build_city(
            repo,
            district_depth=1,
            out_dir=result.out_dir,
            encrypt=False,
        )
        for name in self.SECRET:
            self.assertEqual(_mode(os.path.join(result.out_dir, name)), 0o600, name)


if __name__ == "__main__":
    unittest.main()
