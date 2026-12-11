"""Walker tests: what belongs to the project, and what does not."""

from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from support import (
    NOISE_FILES,
    ROOT,
    TempRepoCase,
    git_commit,
    make_repo,
    read_bytes,
    read_json,
    read_string_table,
    resolve,
)

from analyzer.health import _is_code, review as review_lists
from analyzer.report import build_report, render_markdown
from analyzer.walk import FileWalker

# The text the linked file holds. Nothing derived from it may reach a city: the
# file is not this repository's, and CI publishes the city to GitHub Pages.
SENTINEL = "SECRET_TOKEN=AKIA-ZION-LINKED-TARGET"
SECOND_LINE = "AWS_SECRET_ACCESS_KEY=also-not-the-repository"
# The same leak one level up, reached through a directory rather than a file.
PARENT_SENTINEL = "SECRET_TOKEN=AKIA-ZION-LINKED-DIRECTORY"


class WalkerTests(TempRepoCase):
    def test_git_first_excludes_ignored_files(self):
        repo = make_repo(self.scratch())
        result = FileWalker(repo).walk()

        self.assertEqual(result.source, "git")
        rels = {e.rel for e in result.files}
        for noisy in NOISE_FILES:
            self.assertNotIn(noisy, rels, f"{noisy} should be excluded")
        # The injected noise is reported, not silently dropped.
        self.assertGreaterEqual(result.noise_excluded, len(NOISE_FILES))
        self.assertIn("alpha/main.py", rels)
        self.assertIn("delta gamma/thing.js", rels)

    def test_include_noise_walks_the_filesystem(self):
        repo = make_repo(self.scratch())
        clean = FileWalker(repo).walk()
        noisy = FileWalker(repo, include_noise=True).walk()

        self.assertEqual(noisy.source, "walk-all")
        self.assertGreater(len(noisy.files), len(clean.files))
        rels = {e.rel for e in noisy.files}
        self.assertIn("debug.log", rels)
        self.assertIn(".DS_Store", rels)

    def test_paths_with_spaces_survive(self):
        repo = make_repo(self.scratch())
        rels = {e.rel for e in FileWalker(repo).walk().files}
        self.assertIn("delta gamma/thing.js", rels)

    def test_non_git_directory_falls_back_to_noise_rules(self):
        repo = make_repo(self.scratch(), init=False, commit=False)
        result = FileWalker(repo).walk()
        self.assertEqual(result.source, "walk")
        rels = {e.rel for e in result.files}
        self.assertNotIn("debug.log", rels)
        self.assertNotIn("build/ignored.py", rels)

    def test_binary_detection(self):
        repo = make_repo(self.scratch())
        result = FileWalker(repo).walk()
        by_rel = {e.rel: e for e in result.files}
        self.assertFalse(by_rel["alpha/main.py"].is_binary)
        self.assertFalse(by_rel["huge.json"].is_binary)

    def test_gitignored_directory_contents_are_absent(self):
        repo = make_repo(self.scratch())
        rels = {e.rel for e in FileWalker(repo).walk().files}
        self.assertFalse(any(r.startswith("build/") for r in rels))
        self.assertFalse(any("__pycache__" in r for r in rels))

    def test_max_buildings_truncates_and_reports(self):
        repo = make_repo(self.scratch())
        result = FileWalker(repo, max_buildings=3).walk()
        self.assertEqual(len(result.files), 3)
        self.assertTrue(result.truncated)


class SymlinkSourceTests(TempRepoCase):
    """A path behind a symlink is drawn as a building; nothing behind it is published.

    `git ls-files` lists a tracked link and both `getsize` and `open` resolve
    one, so a build that followed it measured the target and wrote the target's
    text to `f/<id>.src`. The link here points at a file outside the repository,
    which is the case that matters: a tracked `sub/leak.py -> ~/.aws/credentials`
    is a public city carrying somebody's credentials.

    Asking only whether *the file* is a link is not enough. Reading `sub/leak.py`
    reads it through `sub`, so the rule is asked of every component between the
    root and the file, and a path behind a link is drawn with no size at all.
    """

    LINK = "beta/linked.py"
    LINKED_DIR = "zeta"

    def _outside_file(self, name: str, text: str) -> str:
        """A file beside the repository, not in it, holding the leak probe."""
        outside = os.path.join(self._tmp, "outside-the-repo")
        os.makedirs(outside, exist_ok=True)
        with open(os.path.join(outside, name), "w", encoding="utf-8") as fh:
            fh.write(text)
        return os.path.join(outside, name)

    def _repo_with_a_link(self) -> tuple[str, str]:
        """A fixture repo tracking a link to a secret file beside it, not in it."""
        secret = self._outside_file("credentials.txt", f"{SENTINEL}\n{SECOND_LINE}\n")

        repo = make_repo(self.scratch())
        os.symlink(secret, os.path.join(repo, self.LINK))
        git_commit(repo, "track a symlink whose target is outside the repository")
        return repo, secret

    def _repo_behind_a_linked_directory(self) -> tuple[str, str]:
        """A repo whose tracked `zeta/module.py` is reached through a symlink.

        Git cannot store a link and a path beneath it in one tree -- `zeta` and
        `zeta/module.py` are mutually exclusive in the index -- so this is what a
        tampered or half-restored checkout looks like: the index still says the
        directory holds a file, and the working tree says it is a link. Reading
        `zeta/module.py` then returns whatever the link points at, and that is
        the shape a `git ls-files` walk cannot see by looking at the file's own
        name.
        """
        outside = os.path.join(self._tmp, "outside-the-repo")
        os.makedirs(outside, exist_ok=True)
        with open(os.path.join(outside, "module.py"), "w", encoding="utf-8") as fh:
            fh.write(f"def hijacked():\n    return {PARENT_SENTINEL!r}\n")

        repo = make_repo(self.scratch())
        module = os.path.join(repo, self.LINKED_DIR, "module.py")
        os.makedirs(os.path.dirname(module), exist_ok=True)
        with open(module, "w", encoding="utf-8") as fh:
            fh.write('def benign():\n    return 1\n')
        git_commit(repo, "track a module inside a directory")
        # Only now does the working tree stop matching the index.
        shutil.rmtree(os.path.join(repo, self.LINKED_DIR))
        os.symlink(outside, os.path.join(repo, self.LINKED_DIR))
        return repo, outside

    def _floor_id(self, out_dir: str, rel: str) -> int:
        """The `f/<id>.json` of one path, found the way the viewer finds it."""
        strings = read_string_table(os.path.join(out_dir, "strings.bin"))
        for name in sorted(os.listdir(os.path.join(out_dir, "f"))):
            if not name.endswith(".json"):
                continue
            detail = read_json(os.path.join(out_dir, "f", name))
            if resolve(strings, detail.get("path")) == rel:
                return int(detail["id"])
        raise AssertionError(f"no building for {rel} in {out_dir}")

    def _payloads(self, out_dir: str):
        """Every emitted file that could carry text out of the city."""
        for base, _dirs, names in os.walk(out_dir):
            for name in sorted(names):
                if name.endswith((".json", ".src", ".bin")):
                    yield os.path.join(base, name)

    def _assert_nothing_leaked(self, out_dir: str, probes, label: str):
        for path in self._payloads(out_dir):
            blob = read_bytes(path)
            for probe in probes:
                self.assertNotIn(probe, blob, f"{label}: {os.path.basename(path)} leaks {probe!r}")

    def test_the_rule_is_asked_of_every_component_not_just_the_file(self):
        """The rule itself, at each depth, with the same answer at every one."""
        # Imported here, not at module scope, so that this file still loads
        # against a tree without the rule -- which is how a regression check
        # against the pre-change analyzer runs (see .improve/reports/).
        from analyzer.walk import crosses_symlink

        repo = make_repo(self.scratch("plain"))
        self.assertFalse(crosses_symlink(repo, "alpha/main.py"))

        os.symlink("/etc", os.path.join(repo, "zeta"))
        # The file is the link.
        self.assertTrue(crosses_symlink(repo, "zeta"))
        # One directory above it: same answer, and the walk stops at the link
        # rather than asking the filesystem about anything beneath it.
        self.assertTrue(crosses_symlink(repo, "zeta/module.py"))
        self.assertTrue(crosses_symlink(repo, "zeta/deeper/thing.py"))
        # A path with a space in it, and one that walks back out of the root:
        # both fail closed, because neither is a plain name inside the root.
        self.assertTrue(crosses_symlink(repo, "delta gamma/../zeta/passwd"))

    def test_the_walk_measures_nothing_through_a_link(self):
        repo, secret = self._repo_with_a_link()
        entries = {e.rel: e for e in FileWalker(repo).walk().files}

        entry = entries[self.LINK]
        self.assertTrue(entry.is_symlink)
        # Non-source, whatever the extension says: nothing downstream opens it.
        self.assertTrue(entry.is_binary)
        # No size at all -- neither the target's bytes nor the link's own, which
        # is the length of a path that may be outside this machine's home
        # directory. Nothing about the target is disclosed, not even its size.
        self.assertEqual(entry.size, 0)
        self.assertGreater(len(os.readlink(entry.abs)), 0)
        self.assertGreater(os.path.getsize(secret), 0)

    def test_a_path_behind_a_linked_directory_is_never_read_either(self):
        """The parent-directory case: the file is real, the directory is not."""
        repo, outside = self._repo_behind_a_linked_directory()
        entries = {e.rel: e for e in FileWalker(repo).walk().files}

        entry = entries[f"{self.LINKED_DIR}/module.py"]
        self.assertTrue(entry.is_symlink)
        self.assertTrue(entry.is_binary)
        self.assertEqual(entry.size, 0)
        # The link itself is enumerated too, and is non-source in the same way.
        self.assertTrue(entries[self.LINKED_DIR].is_symlink)

    def test_the_targets_text_is_in_no_emitted_payload(self):
        repo, secret = self._repo_with_a_link()
        analysis, _layout, result = self.build_city(repo)
        out_dir = result.out_dir

        self._assert_nothing_leaked(
            out_dir, (SENTINEL.encode(), SECOND_LINE.encode(), secret.encode()), "a tracked link"
        )

        # Not vacuous: a real source file's own `.src` is written, and it is code.
        main = self._floor_id(out_dir, "alpha/main.py")
        self.assertIn(b"def documented", read_bytes(os.path.join(out_dir, "f", f"{main}.src")))

        # The link is a building, and the file behind it is not that building's
        # source: zero logical lines, and an empty payload at its own id.
        record = next(f for f in analysis.files if f.rel == self.LINK)
        self.assertEqual(record.logical_loc, 0)
        self.assertEqual(record.size, 0)
        floor_id = self._floor_id(out_dir, self.LINK)
        self.assertEqual(read_bytes(os.path.join(out_dir, "f", f"{floor_id}.src")), b"")

    def test_the_text_behind_a_linked_directory_is_in_no_emitted_payload(self):
        """The end-to-end proof for the parent case: build it, then grep it."""
        repo, outside = self._repo_behind_a_linked_directory()
        analysis, _layout, result = self.build_city(repo)
        out_dir = result.out_dir

        self._assert_nothing_leaked(
            out_dir, (PARENT_SENTINEL.encode(), outside.encode()), "a linked parent directory"
        )

        rel = f"{self.LINKED_DIR}/module.py"
        record = next(f for f in analysis.files if f.rel == rel)
        self.assertEqual(record.logical_loc, 0)
        self.assertEqual(record.size, 0)
        # Drawn, with nothing behind it: an empty payload at its own id.
        floor_id = self._floor_id(out_dir, rel)
        detail = read_json(os.path.join(out_dir, "f", f"{floor_id}.json"))
        self.assertTrue(detail["binary"])
        self.assertTrue(detail["symlink"])
        self.assertEqual(detail["bytes"], 0)
        self.assertEqual(read_bytes(os.path.join(out_dir, "f", f"{floor_id}.src")), b"")
        # And the note says so: the directory is one of the two paths.
        notes = [note for note in analysis.flags.notes if "symlink" in note]
        self.assertEqual(len(notes), 1, analysis.flags.notes)
        self.assertIn("2 path(s)", notes[0])

    def test_the_link_is_a_building_with_no_source_and_the_note_says_so(self):
        repo, secret = self._repo_with_a_link()
        analysis, layout, result = self.build_city(repo)
        out_dir = result.out_dir

        record = next(f for f in analysis.files if f.rel == self.LINK)
        self.assertEqual(record.logical_loc, 0)
        floor_id = self._floor_id(out_dir, self.LINK)
        detail = read_json(os.path.join(out_dir, "f", f"{floor_id}.json"))
        # The building says it is a link, beside its interned path -- which is
        # how a reader tells it from an artefact that is merely binary.
        self.assertTrue(detail["binary"])
        self.assertTrue(detail["symlink"])

        notes = [note for note in analysis.flags.notes if "symlink" in note]
        self.assertEqual(len(notes), 1, analysis.flags.notes)
        self.assertIn("1 path(s)", notes[0])
        self.assertIn("never read", notes[0])
        # The note names no path: `manifest.flags.notes` is plaintext in every
        # build, and CLAUDE.md says a note naming repository text has to go
        # through the string table, which a note cannot. Neither the link nor
        # the file it points at may appear in it.
        self.assertNotIn(self.LINK, notes[0])
        self.assertNotIn(secret, notes[0])
        strings = read_string_table(os.path.join(out_dir, "strings.bin"))
        published = [resolve(strings, i) for i in result.manifest["stats"]["notes"]]
        self.assertTrue([note for note in published if "symlink" in note], published)

        # So the names are in the one artifact that writes paths in the clear.
        report = build_report(analysis, layout)
        self.assertEqual(report["symlinks"], [self.LINK])
        self.assertIn(f"`{self.LINK}`", render_markdown(report))

    def test_the_viewer_reads_the_symlink_flag_it_is_given(self):
        """A payload key no JS reads is silent breakage waiting for a rename."""
        with open(os.path.join(ROOT, "viewer", "js", "detail.js"), encoding="utf-8") as fh:
            detail_js = fh.read()
        self.assertIn("detail.symlink", detail_js)
        self.assertIn("Behind a symlink", detail_js)

    def test_a_repository_without_symlinks_says_nothing_about_them(self):
        repo = make_repo(self.scratch("plain"))
        analysis, _layout, _result = self.build_city(repo)
        self.assertEqual([n for n in analysis.flags.notes if "symlink" in n], [])
        self.assertFalse(any(f.is_symlink for f in analysis.files))

    def test_a_dangling_link_is_still_drawn(self):
        """Behaviour change: `getsize` used to raise on a link with no target.

        The walk dropped the path and the repository silently lost a building it
        tracks. The link is content the repository owns -- it has a path, a plot
        and a history -- and whether its target exists is the reader's business,
        so it is drawn as a 0-byte non-source building and no filesystem question
        is asked about it at all.
        """
        repo = make_repo(self.scratch("dangling"))
        os.symlink(os.path.join(self._tmp, "never-created"), os.path.join(repo, self.LINK))
        git_commit(repo, "track a link whose target does not exist")

        entries = {e.rel: e for e in FileWalker(repo).walk().files}
        entry = entries[self.LINK]
        self.assertTrue(entry.is_symlink)
        self.assertTrue(entry.is_binary)
        self.assertEqual(entry.size, 0)
        self.assertFalse(os.path.exists(entry.abs))

    def test_a_link_is_outside_the_code_population(self):
        """Behaviour change: `is_binary` is the existing "no source to read" word.

        It costs the link a place in every code-health list, which is the right
        trade -- there is nothing measured about it to rank -- but it is a
        consequence of the classification and not an accident of it, so it is
        pinned here rather than left to be rediscovered.
        """
        repo, _secret = self._repo_with_a_link()
        analysis, _layout, _result = self.build_city(repo)

        link = next(f for f in analysis.files if f.rel == self.LINK)
        code = next(f for f in analysis.files if f.rel == "alpha/main.py")
        self.assertTrue(link.is_binary)
        self.assertTrue(_is_code(code))
        self.assertFalse(_is_code(link))
        # And it is in none of the ranked lists City Hall draws over code files.
        self.assertNotIn(self.LINK, json.dumps(review_lists(analysis)))

    def test_the_raw_disk_walk_still_drops_links_where_git_draws_them(self):
        """Behaviour change: two enumerations, now two different answers.

        `git ls-files` is authoritative and lists a tracked link, so the git walk
        draws it. The `--include-noise` filesystem walk has always dropped links
        (`os.walk` is not asked to follow them, and its own file loop skips
        them), and this change did not touch that. Recorded here because the two
        answers now differ in a way a reader of the walk can see, and a future
        fix to one of them should have to come here first.
        """
        repo, _secret = self._repo_with_a_link()
        git_rels = {e.rel for e in FileWalker(repo).walk().files}
        noise_rels = {e.rel for e in FileWalker(repo, include_noise=True).walk().files}
        self.assertIn(self.LINK, git_rels)
        self.assertNotIn(self.LINK, noise_rels)

    def test_a_locked_city_keeps_the_link_name_out_of_plaintext(self):
        """`city.json`, `d/*.json` and `index.json` are plaintext even when locked.

        The link's name and the file behind it must both stay out of every one
        of them; only `strings.bin`, `f/*.json` and `f/*.src` are encrypted.
        """
        repo, secret = self._repo_with_a_link()
        # A directory of its own: the plain build below must not overwrite the
        # encrypted one this test has already asserted on.
        _analysis, _layout, result = self.build_city(
            repo,
            encrypt=True,
            passphrase="correct horse battery staple",
            out_dir=self.scratch("city-locked"),
        )
        self.assertTrue(result.encrypted)
        self._assert_nothing_leaked(
            result.out_dir, (self.LINK.encode(), secret.encode(), SENTINEL.encode()), "a locked city"
        )
        # And the plain build of the same repository does publish the name, so
        # the probe above is not passing because nothing was ever written.
        plain = self.build_city(repo, out_dir=self.scratch("city-plain"))[2]
        self.assertIn(self.LINK.encode(), read_bytes(os.path.join(plain.out_dir, "strings.bin")))



if __name__ == "__main__":
    unittest.main()


class CollisionGridGuardTests(unittest.TestCase):
    """#14 (IMP-065): a non-finite building position must not reach the grid.

    The constructor used to read ``x``/``y`` straight into the cell-key
    computation: a missing ``x`` made every cell index ``NaN``, the
    ``cx <= cx1`` loop never ran, and the building was silently non-solid
    while ``grid.count`` still claimed it. An infinite coordinate was
    worse — the loop never terminated. The guard rejects the record
    *before* any cell key exists and counts it on
    ``grid.skippedNonFinite``; a skipped building stays walk-through
    (the pre-existing silent behaviour, made observable), never solid at
    an invented origin.
    """

    def _collision_source(self) -> str:
        with open(os.path.join(ROOT, "viewer", "js", "collision.js"), encoding="utf-8") as fh:
            return fh.read()

    def test_the_finite_guard_precedes_any_cell_key(self):
        source = self._collision_source()
        # The guard names the position it rejects, on the counter the
        # acceptance criteria require.
        self.assertIn("Number.isFinite(minX)", source)
        self.assertIn("Number.isFinite(minZ)", source)
        self.assertIn("this.skippedNonFinite++", source)
        # Guard before key: no cell-key template literal may appear before
        # the first finite guard in the constructor body.
        ctor = source.index("constructor(placed)")
        guard = source.index("Number.isFinite(minX)", ctor)
        key = source.index("`${cx},${cz}`", ctor)
        self.assertLess(guard, key, "cell key is computed before the finite guard")
        # addBox carries the same one-line guard (its x0/z0/x1/z1 were
        # equally unguarded: NaN silently registered nothing, an infinite
        # corner hung the cell loop).
        add_box = source.index("addBox(box)")
        self.assertIn("Number.isFinite(box.x0)", source[add_box:])
        self.assertLess(source.index("Number.isFinite(box.x0)", add_box),
                        source.index("`${cx},${cz}`", add_box))

    def test_a_missing_x_never_reaches_the_cells(self):
        """Behavioural: run the real module in node on a synthetic list.

        ``collision.js`` has no DOM dependency at module scope (it only
        touches ``window`` inside ``WalkCamera``'s constructor), so the
        grid can be exercised directly — this checks the counter, the
        count and the cells, which a text pin cannot.
        """
        node = _collision_node()
        if node is None:
            self.skipTest("node is not available on this machine")
        work = tempfile.mkdtemp(prefix="zion-collision-")
        try:
            probe = os.path.join(work, "probe.mjs")
            with open(probe, "w", encoding="utf-8") as fh:
                fh.write(_COLLISION_PROBE)
            # The viewer ships bare .js modules (no package.json to mark
            # them ESM), so copy the real source next to the probe as .mjs;
            # same bytes, only the extension node needs to load it.
            # collision.js imports isTypingTarget from ./cameras.js (#20),
            # so copy that module alongside too -- cameras.js has no imports
            # of its own, so the pair is the complete closure. The probe
            # still loads the real collision source unmodified.
            module_copy = os.path.join(work, "collision.mjs")
            shutil.copyfile(os.path.join(ROOT, "viewer", "js", "collision.js"), module_copy)
            shutil.copyfile(os.path.join(ROOT, "viewer", "js", "cameras.js"),
                            os.path.join(work, "cameras.js"))
            proc = subprocess.run(
                [node, probe, module_copy],
                capture_output=True, text=True, timeout=30,
            )
        finally:
            shutil.rmtree(work, ignore_errors=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        results = json.loads(proc.stdout)
        normal = results["normalOnly"]
        self.assertEqual(normal["count"], 1)
        self.assertEqual(normal["skippedNonFinite"], 0)
        for case in ("missingX", "nanX", "nanY", "infX"):
            got = results[case]
            # A skipped record must not inflate count nor appear in cells,
            # and the skip is observable on the counter.
            self.assertEqual(got["count"], 1, case)
            self.assertEqual(got["skippedNonFinite"], 1, case)
            self.assertEqual(got["idsInCells"], [1], case)
            self.assertFalse(got["hasNaNKey"], case)
            self.assertFalse(got["hasInfKey"], case)
            # Normal records keep their exact cells.
            self.assertEqual(got["cellKeys"], normal["cellKeys"], case)
        bad_box = results["addBoxNonFinite"]
        self.assertEqual(bad_box["count"], 1)
        self.assertEqual(bad_box["skippedNonFinite"], 1)
        self.assertEqual(bad_box["idsInCells"], [1])


def _collision_node():
    """The `node` binary, as `test_architecture` finds it (nvm glob)."""
    found = shutil.which("node")
    if found is None:
        for pattern in ("~/.nvm/versions/node/*/bin/node", "/opt/homebrew/bin/node",
                        "/usr/local/bin/node"):
            matches = sorted(glob.glob(os.path.expanduser(pattern)))
            if matches:
                found = matches[-1]
                break
    return found


_COLLISION_PROBE = """
import { pathToFileURL } from 'node:url';
const { CollisionGrid } = await import(pathToFileURL(process.argv[2]).href);
const normal = { x: 10, y: 20, width: 4, depth: 4, height: 5, id: 1, rel: 'a.py' };
const bad = (extra) => ({ width: 4, depth: 4, height: 5, id: 9, rel: 'bad.py', ...extra });
const cases = {
  normalOnly: [normal],
  missingX: [normal, bad({ y: 20 })],
  nanX: [normal, bad({ x: NaN, y: 20 })],
  nanY: [normal, bad({ x: 10, y: NaN })],
  infX: [normal, bad({ x: Infinity, y: 20 })],
};
const summarise = (grid) => {
  const keys = [...grid.cells.keys()].sort();
  const ids = [];
  for (const bucket of grid.cells.values()) {
    for (const box of bucket) if (!ids.includes(box.id)) ids.push(box.id);
  }
  return {
    count: grid.count,
    skippedNonFinite: grid.skippedNonFinite ?? null,
    cellKeys: keys,
    idsInCells: ids,
    hasNaNKey: keys.some((k) => k.includes('NaN')),
    hasInfKey: keys.some((k) => k.includes('Infinity')),
  };
};
const results = {};
for (const [name, placed] of Object.entries(cases)) results[name] = summarise(new CollisionGrid(placed));
const withBox = new CollisionGrid([normal]);
withBox.addBox({ x0: NaN, z0: 0, x1: 4, z1: 4, height: 9, id: 'hall' });
results.addBoxNonFinite = summarise(withBox);
console.log(JSON.stringify(results));
"""
