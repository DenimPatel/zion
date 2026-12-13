"""Emit the city: manifest, district chunks, floor detail and the string table.

Everything human-readable -- paths, names, authors, docstrings, stats labels --
lives in the string table and is referenced by integer index.  That is what makes
``--encrypt`` a clean swap rather than a re-serialization: the geometry in
``city.json`` and ``d/*.json`` is byte-identical locked or unlocked, and only
``strings.bin`` plus the ``f/*`` payloads change.

Source bodies are written to ``f/<id>.src`` as raw bytes with byte offsets
recorded in ``f/<id>.json``.  Interiors carry full source by explicit choice, and
a 10.8 MB HTML corpus would inflate noticeably if every page were JSON-escaped.
"""

from __future__ import annotations

import json
import math
import os
import time
from dataclasses import dataclass, field

from . import architecture as architecture_mod
from . import clones as clones_mod
from . import history
from . import parse as parse_pkg
from .health import _is_code as is_code_file
from .health import review as health_review
from .layout import ROAD_NAMES, ROOT_DISTRICT, CityLayout, DistrictLayout, build_layout
from .metrics import FileMetrics, RepoAnalysis, district_rollup
from .testmap import district_test_coverage
from .walk import crosses_symlink

FORMAT = "zion-city"
VERSION = 1
STRING_MAGIC = b"ZIONSTR1"

# The caps the emitter applies to lists it writes. Module-level, because
# `manifest.caps` quotes these numbers back to the reader in its notes: a
# disclosure that names a different limit from the one the code enforces would
# be a second, quieter lie.
#
# None of these is a target. They exist so a very large repository still builds
# -- they are what stops the emitter from taking unbounded memory and time --
# and every one of them is disclosed in `manifest.caps` when it bites.
MAX_BRIDGES = 2000  # co-change pairs in bridges.json, strongest first
MAX_IMPORT_EDGES = 300_000  # resolved import edges in imports.json
MAX_REMOVED_FILES = 200  # removed files named in delta.removed

# Legend entries, in display order: (id, label, unit, group, description).
# `enabled` is decided by RepoFlags. The label is the one-line encoding; the
# description is the longer "what it means and the exact rule" the City Guide
# shows when a row is expanded. Both are schema, not repository data.
LEGEND_SPEC = [
    ("height", "Logical source lines -> building height", "loc", "Size & shape",
     "Height grows with the square root of logical lines -- code, not blank lines or comments, and "
     "never bytes on disk. Data files use rows instead. A tower is a file with a lot of real code."),
    ("footprint", "Lines per floor -> footprint; even floors -> square plan", "plate", "Size & shape",
     "The ground a building covers grows with the average length of its definitions. Long functions give "
     "a wide, heavy plan; many short ones give a slender tower. Evenly sized definitions give a square plan, "
     "uneven ones a long slab."),
    ("floors", "Functions, classes, headings, cells -> floors", "count", "Size & shape",
     "Every top-level function, class, markdown heading or notebook cell is one floor, and each floor is one "
     "row of windows. A building with 2 floors has 2 top-level definitions. Walk in to see them by name."),
    ("lit_windows", "Docstring + comment ratio -> lit windows", "ratio", "Size & shape",
     "The share of lit windows is the share of documentation: docstrings, comments and prose. A dark facade "
     "is undocumented code."),
    ("district_area", "Folder content weight -> district area", "weight", "Ground",
     "Each folder at the chosen depth is a district. Its ground is sized by the code it holds, but never "
     "smaller than its buildings need."),
    ("roads", "Folder tree distance -> road class", "class", "Ground",
     "Roads get narrower as you go deeper into the folder tree. Highways separate top-level folders and ring "
     "City Hall, avenues split their sub-folders, then streets, then alleys. A wide road between two "
     "neighbourhoods means they are far apart in the folder tree."),
    ("regions", "Nested folders -> raised plinths", "level", "Ground",
     "Every folder that splits into several neighbourhoods stands on its own plinth, one step higher per "
     "level. Folders with a single sub-folder pass straight through. Click the plinth's edge to inspect the "
     "folder."),
    ("new_construction", "First commit within the newest activity window -> scaffolding", "days", "Construction & time",
     "Scaffolding marks a building still going up: the file's first commit is within the newest 10% of the "
     "repository's lifetime (at least 30 days)."),
    ("churn", "Top 10% of recent change -> cranes", "commits", "Construction & time",
     "A crane stands on files in the top 10% of recent, decay-weighted change. They are active construction "
     "sites."),
    ("heat", "Recent, decay-weighted churn -> rooftop beacons, cranes", "percentile", "Construction & time",
     "A rooftop beacon grades recent activity below the crane cut-off: grey is warm, amber busy, red very "
     "busy. A commit from a month ago counts half as much as one today."),
    ("weathering", "Days since last commit -> weathering", "days", "Construction & time",
     "Facades weather with time since the last commit, measured back from the repository's newest commit. "
     "Clean is fresh; grimy has not been touched in two years or more."),
    ("author_tint", "Dominant author -> building tint and Mayor", "authors", "People",
     "The building takes the colour of the author who added most of its lines. The author with the most lines "
     "in a district is its Mayor. The list of authors in a report is cut at five, and the last line of it is "
     "the share of those five's own shares -- the remainder belongs to everyone who did not fit, so a bar of "
     "five on a forty-author file never presents five people as the whole."),
    ("sole_tenant", "One author owns ≥ 90% of a file's lines -> a corner flag", "bool", "People",
     "A yellow corner flag means bus factor 1: a single author wrote at least 90% of the file "
     "across 3+ commits, and nothing else about that author is being claimed. The red flag on "
     "the same corner is a different signal -- `knowledge`, the owner has not committed "
     "anywhere in six months -- and it replaces this one rather than recolouring it, so a "
     "building whose owner has left carries no yellow at all."),
    ("town_hall", "README in folder -> Town Hall", "bool", "Civic",
     "A folder with its own README gets a Town Hall. A neighbourhood without one has no public notice board."),
    ("parks", "Test files -> parks", "bool", "Civic",
     "Test code is green space: low parks, not towers. Under the archetype colour lens a park is drawn in its own "
     "materials -- lawn, paving, water, hedges, trees and a bandstand; any other lens paints it one flat colour."),
    ("silos", "Data files -> silos (height = rows)", "rows", "Civic",
     "CSV/TSV/JSONL and other data files are silos. Height is rows, streamed and counted, never loaded."),
    ("monuments", "Binary artefacts -> monuments", "bool", "Civic",
     "Images, archives and other binaries are monuments. They have no floors because there is no source to "
     "read. Under the archetype lens they are granite, marble and bronze; any other lens paints them one colour."),
    ("downtown", "Co-change degree + import in-degree + heat + author count -> downtown towers", "percentile", "Civic",
     "The most central 5% of ranked code files (3-file floor on small repositories), by how many files change with them, import them, how hot they are and "
     "how many people touch them. They get glass and an antenna. Changes here ripple furthest."),
    ("skybridges", "Files changed in one commit -> co-change rings around the selected building", "pairs",
     "Civic",
     "Files that keep changing in the same commits are coupled even if they never import each other. Select a "
     "building and the files it changes with are ringed in teal on the ground; the pairs are also listed in its "
     "report, with pairs that cross district lines called out as hidden coupling."),
    ("hotspots", "Change frequency x size -> hazard barriers", "rank", "Health",
     "Striped barriers ring a hotspot: a file near the top of the repository by commit frequency times size. "
     "The cut is a share of this repository's code files, with a floor of one, so on a small repository the "
     "share is coarse and the list can be longer than it. Large and constantly changing is where refactoring "
     "pays back first."),
    ("oversized", "Top 5% by lines and 400+ lines -> steel buttresses", "loc", "Health",
     "Buttresses brace a building too heavy for its frame: near the top of the repository by logical lines "
     "and at least 400 of them. The cut is a share of this repository's code files, with a floor of one. Its "
     "report names the longest definition, the first thing to split out."),
    ("orphans", "No importers + untouched 6 months -> boarded up", "bool", "Health",
     "Boarded windows and a vacancy sign: nothing in the repository imports this file (including tests and vendored), it is not an entry "
     "point, and it has not changed in six months. Import resolution is best-effort (Python, relative JS/TS), "
     "so treat this as a question, not a verdict."),
    ("zombie", "Old, unimported, untested, not a way in -> dead weight", "days", "Health",
     "A zombie looks like dead weight because it is in the oldest quarter of this repository's own "
     "lifetime, nothing in the city imports it (excluding tests and vendored), no linked test names it, and no floor in it is an "
     "entry point. Any one of those alone is ordinary; all four together is a file the project has "
     "been keeping out of habit. Counted in City Hall, listed per file in its report and queryable "
     "in the Filter tab as is:zombie. On the ground it is drawn as a cleared plot: a kerb, a bare "
     "slab and a board on a leaning post, scaled to the file's own footprint, so the hole in the "
     "skyline is the size of the building that is not there."),
    ("cycles", "Import cycle -> matching rooftop pennants", "size", "Health",
     "Files that import each other in a loop fly pennants of the same colour. A cycle cannot be built, tested "
     "or understood one piece at a time. Break one edge."),
    ("knowledge", "Main owner inactive 6+ months -> red corner flag", "bool", "Health",
     "The author who wrote most of this file has not committed anywhere in the repository for six months. "
     "Whoever changes it next is on their own. Pair up or document it."),
    ("untested", "Risky file with no linked test -> traffic cones", "bool", "Health",
     "Traffic cones stand around a hotspot, oversized or downtown file that no test is linked to, by import or by "
     "name (test_layout.py, layout.test.ts, LayoutTest.java). That is where a regression costs the most and is "
     "caught the least. Linking is best-effort: a test reached another way is not seen. "
     "A district the manifest calls no-test-could-link is a reading limit, not a coverage finding: no test file "
     "in that district's language exists anywhere in this repository, so nothing could have linked. The "
     "district's testCoverage verdict in the manifest names that case beside linked and unlinked, so a "
     "district no test could be linked to reads as never measured rather than all untested."),
    ("complexity", "15+ decision points in one definition -> cross-bracing", "points", "Health",
     "Steel cross-bracing on the facade: one definition in the file has at least 15 decision points (if, for, "
     "while, try, boolean operators). Exact for Python, heuristic elsewhere. Hard to test every path; split it."),
    ("imports", "Resolved imports -> utility lines from the selected building", "edges", "Structure",
     "Select a building and its dependencies are drawn as utility lines: blue to the files it imports, amber from "
     "the files that import it (including tests and vendored), red for an import that breaks the layering. Only the selection is drawn, never the "
     "whole graph, so a line can always be followed to its end. Resolution is best-effort (Python, relative JS/TS)."),
    ("instability", "Share of imports that point outward -> instability lens", "ratio", "Structure",
     "Instability is fan-out / (fan-in + fan-out): 0 is a foundation many files lean on and that should change "
     "rarely, 1 is a leaf nothing depends on and that can change freely. The Filter tab's instability lens paints "
     "it per file; each folder's own value (Robert C. Martin's Ca / Ce) is in its inspector."),
    ("cohesion", "Imports that stay inside the folder -> district cohesion", "ratio", "Structure",
     "A district of strangers looks like a folder that never talks to itself because not one of the "
     "design imports between its own files is in the number: cohesion is the share of a folder's whole design "
     "import traffic -- arriving, leaving, and passing between its own files -- that never crosses "
     "the district boundary. Near 1 the neighbourhood is internally wired; near 0 every one of its "
     "files depends on somewhere else, which makes it a split candidate: a namespace rather than a "
     "module. -1 means the folder imports nothing at all in either direction, so there is no "
     "traffic to be a share of, and no kerb is drawn rather than a made-up one. On the ground it "
     "is a kerb around the district plate itself, not a mark on any building: green and almost "
     "continuous round a folder that is wired to itself, orange and broken up as that share falls, "
     "because the dashes are the share -- a folder of strangers has no unbroken edge to have."),
    ("violations", "Import against the layering -> red no-entry sign", "edges", "Structure",
     "A red no-entry sign stands at a file with an import that points the wrong way. With a .zion/rules.json in "
     "the repository the layers are yours; without one, a folder pair that imports both ways is a folder-level "
     "cycle, and the thinner direction is the edge to break."),
    ("district_coupling", "Co-change between folders -> links from the selected district", "pairs", "Structure",
     "Select a district and the folders it keeps changing together with are joined to it by arcs, thicker for "
     "more shared commits. Hidden coupling between parts: no import says so, the history does."),
    ("codeowners", "CODEOWNERS names someone else -> an owner notice", "bool", "People",
     "A purple notice board: the individuals CODEOWNERS names for this file commit to the repository but wrote "
     "almost none of it. The declared owner has drifted from the real one. Teams cannot be checked from history "
     "and are never called drifted."),
    ("experts", "Recency-weighted authorship -> who to ask", "authors", "People",
     "The people to ask about a file or folder: authors ranked by the lines they added, halved for every six "
     "months since they last touched it. Listed in the inspector, not drawn."),
    ("delta", "Changed since the baseline -> survey stakes", "files", "Construction & time",
     "A survey stake marks a file that changed since the baseline -- the previous build into this directory, or "
     "the revision given to --compare: green for added, blue for grown, grey for shrunk by 10% or more. The "
     "Health tab lists what became a hotspot, joined a cycle or broke a rule since."),
    ("impact", "Transitive importers -> flood rings around the selected building", "files", "Structure",
     "Select a building and the files a change to it can reach are ringed on the ground like a flood map: deep blue "
     "for the files that import it directly, paler for each further hop. Its report counts every file and folder "
     "downstream (excluding tests and vendored). The impact lens paints the blast radius of every file at once; foundations light up."),
    ("main_sequence", "Abstractness vs instability -> zone of pain / uselessness", "distance", "Structure",
     "A folder is placed on Robert C. Martin's main sequence: abstractness (the share of its classes that are "
     "ABCs, Protocols, interfaces or traits) plus instability should be about 1. Concrete code that everything "
"depends on sits in the zone of pain -- a listed building nobody may renovate; abstract code nothing uses "
      "sits in the zone of uselessness -- an empty show home. Shown in the folder's inspector and City Hall. "
      "Ca/Ce count design dependencies only — tests, vendored blobs and package re-exports are not "
      "dependencies of the design. A folder whose only dependants are tests, documents or vendored code is "
      "placed over every non-vendored importer instead, and a folder with no import in either direction has "
      "no distance at all and is listed as unmeasured rather than healthy."),
    ("externals", "Third-party packages -> the harbour manifest", "packages", "Structure",
     "Imports that leave the repository are trade with the outside world. Each file's report lists the packages it "
     "leans on; City Hall's harbour lists every package by how many files import it, and flags one imported but not "
     "declared in requirements / pyproject / package.json, or declared and never imported. The waterfront itself is "
     "drawn on the frame band along the edge the analyzer named, one crate per package stacked by how many files "
     "lean on it, and a gantry over every crate that no manifest declares -- so an undeclared package is the one "
     "thing on the quay that is inspected rather than stacked, which is the same finding the no-entry sign draws "
     "on a building. The crates and their gantries are one row's worth of geometry: the quay is the city's "
     "front door, and it goes away together."),
    ("bugprone", "Commits that fix it -> smoke from the roof", "commits", "Health",
     "Smoke rises off the roof of a file whose commits keep saying they fix something (fix, bug, hotfix, "
     "regression in the subject): near the top by fix commits, with at least two and a quarter of all its "
     "commits. The cut is a share of this repository's code files, with a floor of one, so a short list means "
     "few files qualified rather than that the list was cut. Churn says a file changes; smoke says it keeps "
     "catching fire."),
    ("debt", "TODO / FIXME / HACK in comments -> potholes", "markers", "Health",
     "Potholes in front of the building, one per few markers: debt the authors wrote down themselves as TODO, "
     "FIXME, HACK or XXX in a comment. Cheap to find, and the author already said what is wrong."),
    ("codes", "Breaks a declared building code -> a code-violation notice", "rules", "Health",
     "An orange notice is posted on a building that breaks a limit declared under \"codes\" in .zion/rules.json: "
     "logical lines, files imported, importers, decision points in one definition, floors or debt markers. The "
      "budgets are yours; the city enforces them."),
    ("defects", "High share of fix commits -> red warning lamp", "ratio", "Health",
     "A red warning lamp on the roof: an unusually large share of this file's commits read as fixes (\"fix\", "
     "\"bug\", \"hotfix\", \"revert\", \"closes #12\"). The top decile of the repository's code files, at least "
     "five commits and two fixes, so a short list means few qualified rather than that the list was cut. Bugs "
     "cluster; this is where the next one is most likely."),
    ("reverts", "Share of commits that took the change back -> reverts", "ratio", "Health",
     "A heavy revert ratio looks like the fire record's other half because the share is measured "
     "over commits whose subject says the change was undone -- \"revert\", \"back out\" -- against "
     "every commit the file has had, so a file a quarter of whose history was taken back reads "
     "differently from one that was reverted once in five years. It is the exact inverse question "
     "to smoke: churn says a file changes, reverts say some of that changing was wrong. On the "
     "roof it is drawn as a hook block and a counterweight -- a hoist winched back up -- cool iron "
     "for the file that was reverted once or twice and hot red as the ratio climbs. A repository "
     "without the history to judge it turns the row off rather than reporting a ratio out of one "
     "commit."),
    ("hubs", "Top 10% of both importers and imports -> steel collar", "edges", "Structure",
     "A steel collar rings a hub: a file near the top of the repository both for how many files import it "
     "(fan-in counts including tests and vendored) and for how many it imports. The cut is over this repository's importable, non-test, non-vendored files, and "
     "it needs eight of them before a tenth means anything; under that the collar is decided by an absolute cut "
     "of three in and three out, and the report says which of the two answered. A change at a hub ripples up "
     "and down the import graph at once. Split it along its callers."),
    ("import_depth", "Colour: import depth and hubs", "hops", "Structure",
     "A building is painted by how deep its own import chain goes: 0 imports nothing, "
     "and 5 imports something that itself is five imports from a way in. Depth is the "
     "longest chain of resolved imports below it (following imports out, cycles "
     "counted once), counted over the same "
     "resolved graph as the utility lines (Python, relative JS/TS), so a repository "
     "that resolves no imports reports every building as 0 rather than as deep, and "
     "the lens is turned off instead. The steel collar in the same lens is a file in "
     "the top tenth of the repository for both how many files import it and how many "
     "it imports."),
    ("trend", "Last quarter's commits vs the quarter before -> trend lens", "commits", "Construction & time",
     "Rising, steady or cooling: the commits in the last three months against the three before. A hotspot that "
     "is rising is the refactor that gets more expensive every week. Filter tab: colour by trend, or is:rising."),
    ("hidden_coupling", "Changed together, no import -> dashed arcs from the selected building", "pairs",
     "Structure",
     "Two files in different folders that change in the same commits at least half the time although neither "
     "imports the other. The dependency is real -- a format, a protocol, a copy -- but the code does not say "
     "so. Select a building to see its partners as dashed violet arcs."),
    ("clones", "Copied code -> twin links from the selected building", "pairs", "Structure",
     "Two files that share a long run of near-identical code, found by fingerprinting the normalised source "
     "(renamed variables and reformatting still match). A pair is twins at 50% of the smaller file's "
     "fingerprints, at least two of them, or at twelve shared fingerprints outright. A fix made in one is "
     "easily missed in the other. Select a building to see its twins linked in cyan."),
    ("abstractness", "Abstract share vs instability -> the main sequence", "ratio", "Structure",
     "For each folder, A is the share of its type definitions that are abstract (interfaces, ABCs, protocols) and "
     "D = |A + I - 1| its distance from the main sequence. Stable and concrete is the zone of pain: everything "
     "leans on it and nothing in it bends. City Hall plots every folder; the Filter tab colours by it. "
     "Ca/Ce count design dependencies only — tests, vendored blobs and package re-exports are not "
     "dependencies of the design. A folder whose only dependants are tests, documents or vendored code is "
     "placed over every non-vendored importer instead, and a folder with no import in either direction has "
     "no distance at all and is listed as unmeasured rather than healthy."),
    ("teams", "Recent authors per folder -> coordination cost", "authors", "People",
     "How many people worked in a folder in the last three 30-day buckets, how much of its work also had to "
     "touch another folder in the same commit, and whether anyone leads it. Many cooks means strictly more "
     "than five people with a commit inside the last three 30-day buckets from the repository's newest commit, "
     "and nobody above 40% of the folder's recency-weighted lines — a share of lines, not of people, measured "
     "inside the same window. Shown in the folder's inspector."),
    ("grades", "Weighted share of flagged code -> folder grade A-F", "grade", "Health",
     "Every folder, region and the city itself gets a letter: 100 minus the share of its code that carries a "
     "health signal, weighted by how serious the signal is (a hotspot or defect-prone file counts fully, hidden "
     "coupling a fifth) and by the square root of each file's lines. A >= 90, B >= 80, C >= 70, D >= 60, F below. "
     "It is recomputed at the baseline the same way, so an arrow says which way a folder is going. The badge "
     "sits on the folder's name; the inspector says which signals cost the points."),
    ("plan_flows", "Heaviest folder imports -> arrows in the plan view", "edges", "Structure",
     "In the plan view (P) the fifteen heaviest folder-to-folder design imports are drawn as arrows on the map, thicker "
     "for more imports, with every import that breaks the layering in red. Folder level and capped, so it reads "
     "as the shape of the architecture, not as a tangle of files."),
    ("timeline", "First commit dates -> the History slider", "days", "Construction & time",
     "Drag the History slider, or press play, and the city is rebuilt as it stood on that day: files appear on the "
     "day of their first commit and burn with that month's commits."),
]

# Legend entries that describe a number rather than a form, so there is no layer
# for the City Guide to switch on and off.  The viewer shows these with an
# "always" badge instead of a dead switch (see the guide rule in CLAUDE.md), and
# `tests/test_third_layer.py::MirrorTests` reads this set so that a new legend
# id with no LEGEND_KEYS row has to be declared here on purpose.
#
# Empty: `zombie`, `reverts` and `cohesion` were the last three, and city.js
# now draws all of them (the `zombie-marks` and `revert-marks` prop clusters
# and the per-district cohesion kerb), so `main.js::LEGEND_KEYS` has a row and a
# real switch for each.  An id must appear in exactly one of the two places, so
# a legend entry with geometry is no longer declared here.
LEGEND_SPEC_NO_LAYER: frozenset[str] = frozenset()


class StringTable:
    """Deduplicating string interning with stable integer indices."""

    def __init__(self) -> None:
        self._strings: list[str] = []
        self._index: dict[str, int] = {}
        self._bytes: bytes | None = None

    def add(self, value: str | None) -> int:
        if value is None:
            value = ""
        existing = self._index.get(value)
        if existing is not None:
            return existing
        position = len(self._strings)
        self._index[value] = position
        self._strings.append(value)
        self._bytes = None
        return position

    def __len__(self) -> int:
        return len(self._strings)

    def byte_size(self) -> int:
        """Size of the encoded table.

        The manifest reports this number (`stringTable.bytes`), so the function
        that builds the manifest has to be able to state it without the caller
        handing it in. Re-encoding the table a second time per build just to
        learn its length is a whole extra pass over every name in the
        repository, so `to_bytes` memoises and this reads the cache.
        """
        return len(self.to_bytes())

    def to_bytes(self) -> bytes:
        if self._bytes is not None:
            return self._bytes
        out = bytearray()
        out += STRING_MAGIC
        out += len(self._strings).to_bytes(4, "little")
        for value in self._strings:
            raw = value.encode("utf-8")
            out += len(raw).to_bytes(4, "little")
            out += raw
        self._bytes = bytes(out)
        return self._bytes


@dataclass
class EmitOptions:
    encrypt: bool = False
    passphrase: str | None = None
    single_file: bool = False
    include_source: bool = True
    # Change tracking (history.py): compare against this summary when given
    # (``--compare REV``), otherwise against the last build into `out_dir`.
    baseline: dict | None = None
    track_history: bool = True


@dataclass
class EmitResult:
    out_dir: str
    manifest: dict = field(default_factory=dict)
    strings: StringTable | None = None
    bytes_written: int = 0
    encrypted: bool = False
    encryption_seconds: float = 0.0
    source_bytes: int = 0
    single_file_path: str | None = None
    single_file_note: str = ""
    stages: dict = field(default_factory=dict)


def _write(path: str, data: bytes) -> int:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)
    return len(data)


def _write_owner_only(path: str, data: bytes) -> int:
    """Write `data` at `path` with owner-only (0o600) permissions.

    For the two name tables -- ``ext.bin`` (the always-plaintext extension
    table) and ``strings.bin`` (every repository name and text, encrypted or
    not) -- which a world-readable mode on a shared machine would disclose to
    every local user: the very table ``--encrypt`` exists to withhold. Created
    with ``os.open(..., 0o600)`` so there is no open-then-chmod window in
    which the file exists world-readable under a permissive umask (the newly
    created mode is intersected with ``~umask``, so owner-only survives any
    umask). A rebuild over a pre-existing file keeps that file's mode under
    ``O_TRUNC``, so the fd is also ``fchmod``ed to tighten a previously
    world-readable table. On platforms without ``fchmod`` (Windows) the file
    is still written, with whatever mode the platform gives it.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb", closefd=False) as fh:
            fh.write(data)
    finally:
        os.close(fd)
    return len(data)


def _json(data) -> bytes:
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _camera(bounds_w: float, bounds_h: float, max_height: float) -> dict:
    span = max(bounds_w, bounds_h)
    centre_x = bounds_w / 2.0
    centre_z = bounds_h / 2.0
    # Look at a point partway up the skyline, from outside the city and high
    # enough to see the whole footprint.
    target_y = max(6.0, max_height * 0.28)
    return {
        "eye": [centre_x, span * 0.55, centre_z + span * 1.35],
        "target": [centre_x, target_y, centre_z],
        "fov": 55.0,
        "near": 0.5,
        "far": max(2000.0, span * 8.0),
    }


def _district_ids(analysis: RepoAnalysis, layout: CityLayout) -> dict[str, int]:
    """District key -> district id, total over every file in the analysis.

    The single id authority, and deliberately a hard edge rather than a
    default.  It used to be read with `district_order.get(key, 0)` in three
    places, which made an unknown key answer `0` -- the *first* district's id.
    Two keys the layout never laid out therefore both claimed district 0, both
    wrote `d/0000.json`, and the second silently overwrote the first: a whole
    district deleted from the city with no error, no `caps` row to say a list
    had been cut, and an `index.json` claiming 0 for buildings that were in
    `d/0001.json`.  One unknown key was already enough to overwrite a real
    district.

    `layout.build_layout` assigns `record.district` from the very `grouped`
    keys it then lays out, so on the real pipeline this is total by
    construction.  A miss is therefore the analyzer and the layout disagreeing
    about what a district is, which is a contract break, and it raises naming
    the offending folder rather than inventing an id for it.
    """
    ids = {d.key: i for i, d in enumerate(layout.districts)}
    keys = {record.district for record in analysis.files}
    unlaid = sorted(keys - set(ids))
    if unlaid:
        raise KeyError(
            "no district in the layout holds "
            + ", ".join(repr(key) for key in unlaid)
            + f" -- {len(unlaid)} of this city's {len(keys)} district keys have no id. "
            "layout.build_layout assigns record.district from the keys it lays out, so a "
            "file in one of these folders is not in a district the layout knows about. "
            "Answering 0 for it is what used to write two districts into the same "
            "d/0000.json and lose one of them with no error, so this raises instead."
        )
    return ids


def _building_order(analysis: RepoAnalysis, layout: CityLayout) -> dict[str, int]:
    """Building id for every path: districts in layout order, files by path."""
    district_order = _district_ids(analysis, layout)
    by_district: dict[str, list[str]] = {}
    for record in analysis.files:
        by_district.setdefault(record.district, []).append(record.rel)
    order: dict[str, int] = {}
    for key in sorted(by_district, key=district_order.__getitem__):
        for rel in sorted(by_district[key]):
            order[rel] = len(order)
    return order


def _grade_fields(members: list[FileMetrics], analysis: RepoAnalysis) -> dict:
    """A folder's health grade now and at the baseline (analyzer/grades.py)."""
    from . import grades

    now = grades.current(members)
    then = grades.at_baseline(members, getattr(analysis, "baseline_summary", None), getattr(analysis, "baseline_key", None))
    return {
        "grade": now["grade"] if now else "",
        "score": now["score"] if now else -1,
        "gradeWhy": now["why"] if now else [],
        "baselineGrade": then["grade"] if then else "",
        "baselineScore": then["score"] if then else -1,
    }


def _regions(layout: CityLayout, strings: StringTable, analysis: RepoAnalysis | None = None) -> list[dict]:
    """Every intermediate folder plinth, parents before children."""
    index = {r.key: i for i, r in enumerate(layout.regions)}
    members: dict[str, list[FileMetrics]] = {}
    if analysis is not None:
        # By district, not by file: a region holds whole districts, and
        # scanning every file for every region is quadratic at scale.
        by_district: dict[str, list[FileMetrics]] = {}
        for record in analysis.files:
            by_district.setdefault(record.district, []).append(record)
        for r in layout.regions:
            prefix = r.key.rstrip("/") + "/"
            members[r.key] = [
                f for key, files in by_district.items() if key == r.key or key.startswith(prefix) for f in files
            ]
    return [
        {
            **(_grade_fields(members.get(r.key, []), analysis) if analysis is not None else {}),
            "id": i,
            "key": strings.add(r.key),
            "name": strings.add(r.name),
            "level": r.level,
            "parent": index.get(r.parent, -1),
            "rect": [round(r.rect.x, 3), round(r.rect.y, 3), round(r.rect.w, 3), round(r.rect.h, 3)],
            "districts": r.districts,
            "buildings": r.buildings,
            "logicalLoc": r.logical_loc,
            "rowsLoc": r.rows_loc,
        }
        for i, r in enumerate(layout.regions)
    ]


def _review(analysis: RepoAnalysis, order: dict[str, int]) -> dict:
    """City Hall's Architect's review: ranked building ids per signal."""
    lists = health_review(analysis)

    def ids(paths):
        return [order[p] for p in paths if p in order]

    return {
        "hotspots": ids(lists["hotspots"]),
        "oversized": ids(lists["oversized"]),
        "knowledge": ids(lists["knowledge"]),
        "orphans": ids(lists["orphans"]),
        "cycles": [ids(c) for c in lists["cycles"]],
        "violations": ids(lists["violations"]),
        "untested": ids(lists["untested"]),
        "drift": ids(lists["drift"]),
        "complexity": ids(lists["complexity"]),
        "impact": ids(lists["impact"]),
        "bugprone": ids(lists["bugprone"]),
        "codes": ids(lists["codes"]),
        "defects": ids(lists["defects"]),
        "rising": ids(lists["rising"]),
        "hubs": ids(lists["hubs"]),
        "debt": ids(lists["debt"]),
        "clones": [ids(pair) for pair in lists["clones"]],
        "hiddenCoupling": [ids(pair) for pair in lists["hiddenCoupling"]],
        "totals": {
            "defects": sum(1 for f in analysis.files if f.is_defect),
            "rising": sum(1 for f in analysis.files if f.is_rising_hotspot),
            "hubs": sum(1 for f in analysis.files if f.is_hub),
            "clones": len(analysis.clones),
            "hiddenCoupling": len(analysis.hidden_couplings),
            "violations": sum(1 for f in analysis.files if f.is_violation),
            "untested": sum(1 for f in analysis.files if f.untested_risk),
            "drift": sum(1 for f in analysis.files if f.owner_drift),
            "unowned": sum(1 for f in analysis.files if f.is_unowned),
            "complexity": sum(1 for f in analysis.files if f.is_braced),
            "hotspots": sum(1 for f in analysis.files if f.is_hotspot),
            "oversized": sum(1 for f in analysis.files if f.is_oversized),
            "knowledge": sum(1 for f in analysis.files if f.knowledge_risk),
            "orphans": sum(1 for f in analysis.files if f.is_orphan),
            "cycles": len(analysis.cycles),
            "impact": sum(1 for f in analysis.files if f.impact > 0 and is_code_file(f)),
            "bugprone": sum(1 for f in analysis.files if f.is_bugprone),
            "debt": sum(f.debt_markers for f in analysis.files if is_code_file(f)),
            "debtFiles": sum(1 for f in analysis.files if f.debt_markers and is_code_file(f)),
            "codes": sum(1 for f in analysis.files if f.code_violations),
        },
    }


def _subfolders_of(members: list[FileMetrics], district_key: str, depth: int) -> list[dict]:
    """One level of sub-folder structure below a district's own depth (S13).

    Deliberately not a full recursive re-layout of the treemap -- that risks
    the plaza reservation and street geometry every district's rect already
    depends on (see `layout.build_layout`). This is purely additive metadata:
    the district's own rect, buildings and chunk are completely unchanged: a
    breakdown of what a district's *files* look like one folder deeper, for
    the detail window's "sub-folders" section and the inspector's breadcrumb.
    """
    own_depth = 0 if district_key == ROOT_DISTRICT else district_key.count("/") + 1
    groups: dict[str, dict] = {}
    for record in members:
        dirs = record.rel.split("/")[:-1]
        if len(dirs) <= own_depth:
            continue  # the file sits directly in this district, not deeper
        name = dirs[own_depth]
        # Lines population only (#131), with the rows population alongside:
        # a subfolder's `loc` ranked and labelled as if it summed both.
        bucket = groups.setdefault(name, {"name": name, "files": 0, "loc": 0, "rows": 0})
        bucket["files"] += 1
        if record.rows is not None:
            bucket["rows"] += record.logical_loc
        elif not record.is_binary:
            bucket["loc"] += record.logical_loc
    return sorted(groups.values(), key=lambda g: -g["loc"])


def _district_trend(members: list[FileMetrics]) -> tuple[list[int], list[int]]:
    """Monthly commits and distinct active authors, most recent month first."""
    buckets = max((len(f.activity) for f in members), default=0)
    commits = [0] * buckets
    authors: list[set[str]] = [set() for _ in range(buckets)]
    for record in members:
        for i, value in enumerate(record.activity):
            commits[i] += value
        for author, touched in record.author_buckets.items():
            for i in touched:
                if 0 <= i < buckets:
                    authors[i].add(author)
    return commits, [len(a) for a in authors]


def _experts(members: list[FileMetrics], strings: StringTable, limit: int = 3) -> list[dict]:
    """Who to ask about a folder: recency-weighted authorship summed over its files."""
    scores: dict[str, float] = {}
    for record in members:
        for author, score in record.expert_scores.items():
            scores[author] = scores.get(author, 0.0) + score
    total = sum(scores.values())
    if total <= 0:
        return []
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]
    return [{"name": strings.add(author), "share": round(score / total, 4)} for author, score in ranked if score > 0]


def _internal_import_edges(analysis: RepoAnalysis) -> dict[str, int]:
    """Import edges whose two ends are files of the same district.

    One pass over the resolved imports, counted into the importing file's
    district. This is the numerator of district cohesion (`_district_extras`):
    a folder whose files never import one another is a district of strangers,
    however much of the city leans on it.

    Measured over the same edges architecture.py counts for `edges_in` and
    `edges_out` -- no tests, no vendored code, and an `__init__.py` is a package
    marker rather than a design dependency -- or the numerator and the
    denominator would not be the same population.
    """
    from .architecture import _eligible

    by_rel = {f.rel: f for f in analysis.files}
    counts: dict[str, int] = {}
    for record in analysis.files:
        if not _eligible(record):
            continue
        for target in record.imports_resolved:
            other = by_rel.get(target)
            if other is None or other.district != record.district:
                continue
            if target.endswith("/__init__.py") or not _eligible(other):
                continue
            counts[record.district] = counts.get(record.district, 0) + 1
    return counts


def _district_sccs(arch) -> tuple[list[list[str]], dict[str, int]]:
    """Strongly connected components of the district import graph.

    Two folders that import each other are one component of two: neither can be
    moved without the other, so each is a split candidate the other half of.
    Only components of more than one are named -- a district that merely stands
    alone is not a cycle. Iterative Tarjan, so a repository with thousands of
    districts cannot exhaust the recursion limit the way a per-file walk would
    anyway.

    Returns the components (as district keys) and the index of the component
    each district belongs to, -1 for none.
    """
    if arch is None or not arch.matrix:
        return [], {}
    edges: dict[str, set[str]] = {}
    for a, b in arch.matrix:
        edges.setdefault(a, set()).add(b)
        edges.setdefault(b, set())

    order: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    components: list[list[str]] = []
    counter = 0
    for root in sorted(edges):
        if root in order:
            continue
        order[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on_stack.add(root)
        work: list[list] = [[root, sorted(edges[root]), 0]]
        while work:
            frame = work[-1]
            node, successors = frame[0], frame[1]
            if frame[2] < len(successors):
                target = successors[frame[2]]
                frame[2] += 1
                if target not in order:
                    order[target] = low[target] = counter
                    counter += 1
                    stack.append(target)
                    on_stack.add(target)
                    work.append([target, sorted(edges[target]), 0])
                elif target in on_stack:
                    low[node] = min(low[node], order[target])
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[node])
            if low[node] == order[node]:
                component = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component.append(member)
                    if member == node:
                        break
                components.append(sorted(component))
    named = [component for component in components if len(component) > 1]
    return named, {key: i for i, component in enumerate(named) for key in component}


def _folder_rollup(analysis, key: str, members: list[FileMetrics]) -> dict[str, float]:
    """A folder's two roll-ups, as the analyzer measured them.

    `metrics.folder_rollup` is keyed by every ancestor of a file's directory
    (owners.folder_keys), and a district key is exactly such an ancestor
    (layout.district_key), so this is a lookup and not a second measurement.

    Read through `_required`, not `getattr(analysis, "folder_rollup", {})`. An
    absent `RepoAnalysis.folder_rollup` is the analyzer and the emitter
    disagreeing about what an analysis is; defaulting it would put a
    `revertRatio: 0.0` on every district in the city for a folder nobody
    measured, which is the same defect this wave exists to remove -- and it is
    worse here than for a cap, because 0.0 is a *plausible* ratio: a reader
    would take it as "nothing here was reverted".

    A district the analyzer bucketed no file under has no row at all. That is
    not a missing measurement to default: `district_rollup` is the analyzer's
    own emit-side entry point over the members this call was handed, and over
    an empty member list it answers 0.0 by its documented rule.
    """
    rollups = _required(analysis, "folder_rollup", "metrics.folder_rollup", "emit._folder_rollup")
    row = rollups.get(key)
    if row is None:
        row = district_rollup(members)
    missing = {"revertRatio", "ownershipGini"} - set(row)
    if missing:
        raise ValueError(
            f"analysis.folder_rollup[{key!r}] has no {sorted(missing)}: metrics.folder_rollup "
            "fills every row from district_rollup, which always returns both. A partial row "
            "is a broken contract between metrics.py and this emitter, and defaulting it "
            "would put a number on the district that nobody measured."
        )
    return {"revertRatio": row["revertRatio"], "ownershipGini": row["ownershipGini"]}


def _district_extras(
    key: str,
    members: list[FileMetrics],
    arch,
    strings: StringTable,
    flags,
    analysis: RepoAnalysis | None = None,
    internal: dict[str, int] | None = None,
    scc: dict[str, int] | None = None,
    coverage: dict | None = None,
) -> dict:
    deps = arch.districts.get(key) if arch is not None else None
    commits, active = _district_trend(members)
    code = [f for f in members if f.is_tested or f.is_untested]
    rollup = _folder_rollup(analysis, key, members)
    # Cohesion: the share of this folder's whole import traffic that never
    # crosses its own boundary. -1, not 0.0, when it has no traffic at all --
    # an unwired folder is not a district of strangers, it is an island.
    inner = (internal or {}).get(key, 0)
    traffic = inner + (deps.edges_in + deps.edges_out if deps else 0)
    # Test coverage ("is this district tested at all", Z-235), measured by
    # `testmap.district_test_coverage` over the whole city and handed in by
    # `build_manifest`: the per-district figure is computed once, not per
    # district. A district that key never named -- a layout district no file
    # carries, which `district_test_coverage` cannot see -- ships the
    # population it has in the manifest already (its `sourceFiles` count is
    # not this function's to re-derive), and its ratio refuses. A measured
    # 0.0 is a finding; -1.0 says never measured. The counts ride beside the
    # ratio so the population it was measured over is never implied.
    stat = (coverage or {}).get(key)
    if stat is None:
        test_coverage = {
            "source": len(code),
            "tested": 0,
            "untested": len(code),
            "ratio": -1.0,
            "untestedShare": -1.0,
            "linkable": False,
            "measured": False,
            "verdict": "no-source" if not code else "not-measured",
        }
    else:
        test_coverage = {
            "source": stat.source,
            "tested": stat.tested,
            "untested": stat.untested,
            "ratio": stat.ratio,
            "untestedShare": stat.untested_share,
            "linkable": stat.linkable,
            "measured": stat.measured,
            "verdict": stat.verdict,
        }
    return {
        # Dependency structure (architecture.py): Ca, Ce and I = Ce / (Ca + Ce).
        "ca": deps.ca if deps else 0,
        "ce": deps.ce if deps else 0,
        "instability": deps.instability if deps and deps.instability is not None else -1,
        "edgesIn": deps.edges_in if deps else 0,
        "edgesOut": deps.edges_out if deps else 0,
        # A split candidate: 1 is a folder wired to itself, 0 is a folder whose
        # files all point somewhere else, -1 is a folder with no imports.
        "cohesion": round(inner / traffic, 4) if traffic else -1.0,
        # Which of `dependencies.sccs` this folder is in, or -1 for none.
        "scc": (scc or {}).get(key, -1),
        "violations": deps.violations if deps else 0,
        # Trend: commits and distinct active authors per month, newest first.
        "activity": commits,
        "activeAuthors": active if flags.authorship else [],
        "experts": _experts(members, strings) if flags.authorship else [],
        # Tests, ownership and complexity (testmap.py, owners.py).
        "sourceFiles": len(code),
        "testedFiles": sum(1 for f in code if f.is_tested),
        "testCoverage": test_coverage,
        "untestedRisk": sum(1 for f in members if f.untested_risk),
        "ownerDrift": sum(1 for f in members if f.owner_drift),
        "unowned": sum(1 for f in members if f.is_unowned),
        "braced": sum(1 for f in members if f.is_braced),
        "changed": sum(1 for f in members if f.delta) if flags.delta else 0,
        # Main sequence (architecture.py): A, D = |A + I - 1| and its zone.
        "classes": deps.classes if deps else 0,
        "abstractClasses": deps.abstract if deps else 0,
        "abstractness": deps.abstractness if deps and deps.abstractness is not None else -1,
        "distance": deps.distance if deps and deps.distance is not None else -1,
        "zone": deps.zone if deps else "",
        # Defects, debt, codes and trade (health.py, architecture.py, deps.py).
        "bugprone": sum(1 for f in members if f.is_bugprone),
        "fixCommits": sum(f.fix_commits for f in members if is_code_file(f)),
        "debt": sum(f.debt_markers for f in members if is_code_file(f)),
        # The two folder roll-ups, spelled as the per-file record spells them so
        # the two levels of the city read as one measurement at two scales.
        **rollup,
        "codeViolations": sum(1 for f in members if f.code_violations),
        "packages": [[strings.add(name), n] for name, n in _district_packages(members)],
        # The deeper signals, per folder.
        "recentAuthors": deps.recent_authors if deps else 0,
        "crossShare": deps.cross_share if deps else 0.0,
        "topShare": deps.top_share if deps else 0.0,
        "manyCooks": bool(deps and deps.many_cooks),
        "defects": sum(1 for f in members if f.is_defect),
        "rising": sum(1 for f in members if f.is_rising_hotspot),
        "hubs": sum(1 for f in members if f.is_hub),
        "clones": sum(1 for f in members if f.is_clone),
    }


def _district_packages(members: list[FileMetrics], limit: int = 8) -> list[tuple[str, int]]:
    """The packages a folder leans on most, by importing files."""
    counts: dict[str, int] = {}
    for record in members:
        for name in record.packages:
            counts[name] = counts.get(name, 0) + 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))[:limit]


def _externals(analysis: RepoAnalysis, strings: StringTable) -> dict | None:
    """City Hall's harbour: third-party packages, and what the manifests miss.

    `packagesTruncated` is what the analyzer's own `MAX_PACKAGES` cap cut off the
    crate list, read from `analysis.externals` (deps.py) rather than recomputed
    here: `total` minus the length of the table would be the same arithmetic,
    but it would be *this file* claiming to know a limit that belongs to another
    module, and a cap that moved would then be disclosed under a number the
    disclosure was never derived from.

    Read with `getattr`-style `.get`, not `_required`, and that is deliberate.
    `_required` guards a field on `RepoAnalysis` the analyzer declares on every
    analysis; this is a key inside a plain dict, so a missing one is a builder
    that has not published it yet rather than a broken dataclass contract, and
    the honest response is `null` -- "this build does not report the cut" --
    not `0`, which would claim the table is the whole population. The key is
    always present in the manifest either way: a consumer must be able to ask
    the question without first checking which schema it is looking at.
    """
    ext = analysis.externals
    if not ext or not analysis.flags.externals:
        return None
    cut = ext.get("packagesTruncated")
    return {
        "packages": [
            [strings.add(p["name"]), p["ecosystem"], p["files"], p["folders"], p["declared"]] for p in ext["packages"]
        ],
        "total": ext["total"],
        "packagesTruncated": cut if isinstance(cut, int) else None,
        "undeclared": [strings.add(n) for n in ext["undeclared"]],
        "unused": [strings.add(n) for n in ext["unused"]],
        "manifests": [strings.add(m) for m in ext["manifests"]],
    }


def _main_sequence(analysis: RepoAnalysis, layout: CityLayout) -> list[list]:
    """[districtId, A, I, D, zone] for every folder with both axes known."""
    arch = analysis.architecture
    if arch is None:
        return []
    rows = []
    for index, district in enumerate(layout.districts):
        deps = arch.districts.get(district.key)
        if deps is None or deps.distance is None:
            continue
        rows.append([index, deps.abstractness, deps.instability, deps.distance, deps.zone])
    return rows


def _dependencies(
    analysis: RepoAnalysis,
    layout: CityLayout,
    strings: StringTable,
    scc_components: list[list[str]] | None = None,
) -> dict | None:
    """The folder-level dependency picture, by district id."""
    arch = analysis.architecture
    if arch is None or not analysis.flags.imports:
        return None
    district_id = {d.key: i for i, d in enumerate(layout.districts)}
    matrix = sorted(
        ([district_id[a], district_id[b], n] for (a, b), n in arch.matrix.items() if a in district_id and b in district_id),
        key=lambda row: (-row[2], row[0], row[1]),
    )
    violating_pairs: dict[tuple[int, int], int] = {}
    by_rel = {f.rel: f for f in analysis.files}
    for src, dst, _reason in arch.violations:
        a, b = by_rel[src].district, by_rel[dst].district
        if a in district_id and b in district_id and a != b:
            key = (district_id[a], district_id[b])
            violating_pairs[key] = violating_pairs.get(key, 0) + 1
    return {
        # A path inside the repository (".zion/rules.json") or "majority" --
        # schema, not repository content, but interned all the same.
        "rules": strings.add(arch.rules) if arch.rules else -1,
        "rulesError": strings.add(arch.rules_error) if arch.rules_error else -1,
        "matrix": matrix,
        "violatingPairs": [[a, b, n] for (a, b), n in sorted(violating_pairs.items(), key=lambda kv: -kv[1])],
        "coupling": [
            [district_id[a], district_id[b], n, c] for a, b, n, c in arch.coupling if a in district_id and b in district_id
        ],
        # Folder-level import cycles: the strongly connected components of the
        # district graph, by district id, each member also carrying the same
        # index in `districts[].scc`.
        "sccs": [
            sorted(district_id[key] for key in component)
            for component in (scc_components or [])
            if all(key in district_id for key in component)
        ],
        "violations": len(arch.violations),
    }


# --------------------------------------------------------------------------
# Disclosure: where a list was cut
# --------------------------------------------------------------------------
#
# Every list the emitter caps used to look exactly like a complete one. The
# geometry was honest -- the bytes said what they said -- but the *reading* was
# not: a reader who saw 2,000 co-change pairs had no way to know 40,000 more had
# been measured and thrown away, and would read a truncation as a finding.
#
# `manifest.caps` is that disclosure, in one place, additive: a list of
# `{id, label, kept, dropped, note}`. A cap that did not bite contributes no row
# at all, so an absent id is the positive statement "this list is complete" --
# which is the only way a reader can tell the difference. `kept` and `dropped`
# are the two halves of one total, so a consumer can render "1,200 of 3,400"
# instead of a number that looks like the whole truth.
#
# `note` is schema text, not repository data: it goes in the manifest as a
# literal rather than through the string table, exactly like the legend labels,
# and it must say which items the cap keeps -- a cap applied after a sort is a
# biased sample, and saying only the number would hide the bias.
#
# ## The surface a reader has, and the one the HUD has to draw
#
# `manifest.caps` is the whole contract, and it is complete as it stands: the key
# is always present (an empty list is the positive claim that nothing was cut),
# every row carries exactly the five fields above, and the rows arrive in
# `CAP_ORDER` so the list is stable between builds. Nothing else is needed to
# render it, and in particular no analyzer knowledge: a consumer can draw
# "2,000 of 40,000 -- <label>" with `kept`, `dropped` and `label`, and the whole
# sentence with `note`.
#
# The HUD half lives in `viewer/`, which this emitter does not own, so it is
# stated here instead of done here: the row group belongs in the existing
# `#blind-card` (`viewer/index.html`, rendered by `viewer/js/main.js::
# renderBlindCard`), the *field* is `manifest.caps` off the already-loaded
# manifest (`state.source.manifest.caps`), and `dropped === null` is the one
# value a renderer must not print as a number -- it means the analyzer records the
# cap but not the size of the tail, and that row's own `note` says so.
#
# Nothing here changes a cap, a sort order, or a single emitted byte.
#
# `CAP_ORDER` is a *closed* set: it is the vocabulary of `manifest.caps` ids, and
# a row outside it has no place in the list. It used to be enforced by nothing
# but the fact that `sorted(rows, key=lambda row: order[row["id"]])` raised a bare
# `KeyError` on the first unrecognised id -- a build crash naming a dictionary,
# with no indication of which cap had the typo or what the set was. Both entry
# points into a row are now guarded by `_require_cap_id`, which names the id,
# names the set, and says what to do about it.
# The closed vocabulary of `manifest.caps` ids, in the order the HUD draws them.
# Each id is the module-level constant that does the cutting, in `snake_case`
# with the `MAX_` prefix dropped, so an id and its cap are the same word.
#
# `oversized` here means SOURCES TOO LARGE TO FINGERPRINT, and it collides with
# `report.py::CAPS["oversized"]`, which is a report LIST LIMIT. Two surfaces,
# two vocabularies, one word. Renaming either side is a contract change and is
# left alone deliberately; the note on the row says which one this is.
CAP_ORDER = (
    "bridges", "imports", "removed", "pairs", "oversized",
    "coupling", "district_coupling", "hidden_pairs", "hidden_per_file",
    "partners", "packages",
)


def _cap_order_index() -> dict[str, int]:
    """`CAP_ORDER` as an id -> position map, with the tuple itself checked.

    A duplicate here would silently merge two caps into one position and make the
    list order depend on the sort's stability, so it is a loud error rather than
    a sort that quietly does the wrong thing.
    """
    order: dict[str, int] = {}
    for position, cap_id in enumerate(CAP_ORDER):
        if cap_id in order:
            raise ValueError(
                f"CAP_ORDER lists {cap_id!r} twice (positions {order[cap_id]} and "
                f"{position}). Every cap needs its own place in `manifest.caps`; two rows "
                f"sharing one id would be indistinguishable to a consumer. The set is "
                f"{list(CAP_ORDER)}."
            )
        order[cap_id] = position
    return order


def _require_cap_id(cap_id: str, producer: str) -> int:
    """Where `cap_id` sits in `CAP_ORDER`, or a `ValueError` that names it.

    Not a `KeyError`: the failure is not a missing dictionary key but a cap id
    the emitter's own closed vocabulary does not contain, and the reader of a
    `KeyError` learns neither which cap was wrong nor the set it had to be in.
    The message carries all three -- the id, the set, and the fix -- because a
    build that stops with "bridges" in the traceback and no list is a build
    somebody has to go and read the source to continue.
    """
    order = _cap_order_index()
    if cap_id not in order:
        raise ValueError(
            f"{producer} produced a manifest.caps row with id {cap_id!r}, which is not "
            f"one of CAP_ORDER {list(CAP_ORDER)}. Every cap the emitter discloses has to be "
            f"named in CAP_ORDER, because that tuple is what orders the list a consumer "
            f"reads: an unlisted id has no position, so the row could only be dropped or "
            f"sorted into the wrong place -- and dropping it would hide a truncation the "
            f"city has already applied. Add {cap_id!r} to CAP_ORDER in analyzer/emit.py, or "
            f"correct the spelling at the call site."
        )
    return order[cap_id]


def _required(analysis, name: str, producer: str, reader: str):
    """Read a field the analyzer is contracted to set, or say the contract broke.

    `getattr(analysis, name, default)` is the wrong shape here. A missing
    declaration is not "zero pairs were truncated"; it is the analyzer and the
    emitter disagreeing about what a `RepoAnalysis` is, and defaulting it turns
    that disagreement into a manifest that reports a cap it never applied.
    """
    if not hasattr(analysis, name):
        raise AttributeError(
            f"RepoAnalysis has no {name!r}: {producer} sets it on every analysis, but the "
            f"dataclass in analyzer/metrics.py does not declare it. Declare the field "
            f"there; {reader} will not default it, because a default of 0 would report "
            f"a truncation that never happened."
        )
    return getattr(analysis, name)


def _cap(cap_id: str, label: str, kept, dropped, note: str) -> dict:
    """One `manifest.caps` row: what a cap kept, what it discarded, and why.

    `dropped` is `None` only where the analyzer records the cap but not the size
    of the tail it cut; the note then says so rather than the number being
    invented here.

    The id is checked against `CAP_ORDER` here, at the point the row is built,
    so a typo in a call site is reported against the cap that has it rather than
    as a bare `KeyError` from the sort ten lines later in `_caps`.
    """
    _require_cap_id(cap_id, "emit._cap")
    return {"id": cap_id, "label": label, "kept": kept, "dropped": dropped, "note": note}


def _caps(analysis: RepoAnalysis, measured: list[dict] | None = None) -> list[dict]:
    """Every cap that actually bit, in a stable order.

    `measured` carries the two the emitter can only know after it has written
    the file (bridges, imports); the rest are derived from the analysis here.
    """
    rows = list(measured or ())

    delta = analysis.delta
    if delta:
        total = len(delta["removed"])
        kept = min(MAX_REMOVED_FILES, total)
        if kept < total:
            rows.append(_cap(
                "removed", "Files removed since the baseline", kept, total - kept,
                "A removed file has no building, so the delta is the only place it can be "
                f"named. The list is the biggest {MAX_REMOVED_FILES} by logical lines; "
                "delta.removedCount is the true total, and a path absent from it was still "
                "removed.",
            ))

    # The folder-coupling cap is the one that bites on an ordinary repository:
    # every pair of folders that ever changed together is ranked, and the list
    # is cut. The analyzer records the whole ranked population, so `dropped` is
    # a measured number here and not an estimate.
    # A soft read, not `_required`, and the difference is the point: these two
    # numbers are produced by `architecture.finalize_architecture`, which runs
    # inside `build_layout`. An analysis that never reached that stage has no
    # folder coupling to cap, so it gets no row -- "nothing was cut" -- whereas
    # `_required` would raise and take the whole build down over a stage that
    # legitimately did not run. A stage that ran and cut says so with numbers; a
    # stage that did not run says nothing.
    qualifying = getattr(analysis, "district_coupling_qualifying", 0)
    dropped = getattr(analysis, "district_coupling_dropped", 0)
    if dropped:
        rows.append(_cap(
            "district_coupling", "Folder pairs that changed together", qualifying - dropped, dropped,
            f"Ranked by how often a pair of folders changed in the same commits, cut to the "
            f"strongest {architecture_mod.MAX_DISTRICT_COUPLING:,}. {qualifying:,} qualified and "
            f"{dropped:,} are not listed, so a folder pair absent from this list is one that "
            f"never changed together often enough to be ranked -- not a pair that did.",
        ))

    if analysis.flags.clones:
        kept = len(analysis.clones)
        dropped = _required(analysis, "clone_pairs_truncated", "clones.finalize_clones", "emit._caps")
        if dropped:
            rows.append(_cap(
                "pairs", "Copied-code pairs", kept, dropped,
                f"Ranked by shared fingerprints and cut to the strongest {clones_mod.MAX_PAIRS:,}. "
                "The tail is measured and reported here, never drawn: a file absent from "
                "clones.pairs is not a file with no twin. clones.pairsTruncated is this "
                "same number.",
            ))
        sources = _required(analysis, "clone_oversized_sources", "clones.finalize_clones", "emit._caps")
        if len(sources) >= clones_mod.OVERSIZED_LIMIT:
            rows.append(_cap(
                "oversized", "Sources too large to fingerprint", len(sources), None,
                f"A source over {clones_mod.MAX_SOURCE_BYTES:,} bytes is never fingerprinted, so "
                f"it can never be a clone twin. The analyzer records at most "
                f"{clones_mod.OVERSIZED_LIMIT} of them and does not count the ones past that, so "
                "the size of this tail is not known to the manifest -- a full list means there "
                "may be more, not that there are exactly this many.",
            ))

    # The sort is where an unlisted id used to die, as a bare `KeyError` out of
    # the `order` dict with nothing in the message. Every row is validated here
    # first, so the disclosure is total whichever way a row was built -- by
    # `_cap` above, by the two measured rows `emit_city` hands in, or by a future
    # producer -- and a repeated id is refused rather than merged by the sort's
    # stability.
    order = _cap_order_index()
    seen: set[str] = set()
    for row in rows:
        _require_cap_id(row["id"], "emit._caps")
        if row["id"] in seen:
            raise ValueError(
                f"manifest.caps reports {row['id']!r} twice. One cap, one row: a consumer "
                f"that renders each row as a disclosure would show the same truncation twice "
                f"and, if the two rows disagreed on kept/dropped, show it as two different "
                f"truncations."
            )
        seen.add(row["id"])
    return sorted(rows, key=lambda row: order[row["id"]])


def _delta(analysis: RepoAnalysis, order: dict[str, int], strings: StringTable) -> dict | None:
    delta = analysis.delta
    if not delta:
        return None

    def ids(paths):
        return [order[p] for p in paths if p in order]

    path_keyed = delta["baseline"].get("keying") == "path"
    head = delta["baseline"].get("head") or ""
    return {
        "baseline": {
            "generated": delta["baseline"].get("generated", ""),
            "head": head[:12],
            "headTs": delta["baseline"].get("headTs", 0.0),
            "label": strings.add(delta["baseline"]["label"]) if delta["baseline"].get("label") else -1,
        },
        "added": ids(delta["added"]),
        # Always [id, change, unit]: the unit is "lines" or "rows" (#131), so
        # a +50 row growth can never be drawn as +50 lines. Old cities were
        # lines-only by construction (rows files were still in these lists,
        # unlabelled); the viewer reads the third element when present.
        "grown": [[order[p], d, u] for p, d, u in delta["grown"] if p in order],
        "shrunk": [[order[p], d, u] for p, d, u in delta["shrunk"] if p in order],
        # A removed file has no building; name it only when the baseline was
        # keyed by path (an encrypted city's baseline is keyed by HMAC). The
        # cap, and its disclosure in `manifest.caps`, are the same constant.
        "removed": [[strings.add(k) if path_keyed else -1, loc, unit] for k, loc, unit in delta["removed"][:MAX_REMOVED_FILES]],
        "removedCount": len(delta["removed"]),
        "became": {name: ids(paths) for name, paths in delta["became"].items()},
        "resolved": dict(delta["resolved"]),
        "before": dict(delta["before"]),
        "after": dict(delta["after"]),
    }


# Which legend entries each RepoFlags field decides, and the one entry that is
# schema rather than data. `enable_map` below is written out longhand because
# several of its values are conjunctions or depend on the data as well as the
# flag, and a table of flag names could not say that. This map is what the
# totality test in tests/test_emit.py checks it against: every flag must be
# listed here or in `ALWAYS_ON_FLAGS`, every id named here must be a real
# legend entry, and every legend entry that is not always on must be listed --
# so a forgotten row cannot be silently advertised to the reader.
#
# `main_sequence` and `plan_flows` are listed under `imports` because they read
# architecture.py's folder matrix, which is only ever non-empty when imports
# resolved; their own rules also require that matrix to have something in it.
ENABLE_MAP_FLAGS: dict[str, tuple[str, ...]] = {
    "authorship": ("author_tint", "sole_tenant", "experts"),
    "recency": ("weathering",),
    "churn": ("churn", "heat"),
    "coupling": ("skybridges", "district_coupling"),
    "age": ("new_construction", "timeline"),
    "centrality": ("downtown",),
    "hotspots": ("hotspots",),
    "knowledge": ("knowledge",),
    "imports": ("orphans", "cycles", "imports", "instability", "impact", "cohesion",
                "main_sequence", "plan_flows", "import_depth"),
    "layering": ("violations",),
    "codeowners": ("codeowners",),
    "tests": ("untested", "zombie"),
    "complexity": ("complexity",),
    "delta": ("delta",),
    "defects": ("bugprone", "defects", "reverts"),
    "trend": ("trend",),
    "hubs": ("hubs",),
    "debt": ("debt",),
    "abstractness": ("abstractness",),
    "hidden_coupling": ("hidden_coupling",),
    "clones": ("clones",),
    "teams": ("teams",),
    "externals": ("externals",),
    "codes": ("codes",),
}

# Flags that decide no legend entry on their own, because what they gate is
# never drawn in the first place. Empty today; a flag added here is a claim that
# turning it off changes nothing the reader can see, and the totality test makes
# that an explicit choice rather than an omission.
ALWAYS_ON_FLAGS: frozenset[str] = frozenset()

# Legend entries that are on for every city whatever the history looks like.
# The city's own structure (size, ground, archetype) has nothing to degenerate,
# `oversized` is a threshold health.py evaluates unconditionally, and `grades`
# is the A-F of the signals above it -- no signal, no grade, but always a grade.
ALWAYS_ON_LEGEND: frozenset[str] = frozenset({
    "height", "footprint", "floors", "lit_windows",
    "district_area", "roads", "regions",
    "town_hall", "parks", "silos", "monuments",
    "oversized", "grades",
})


def _enable_map(analysis: RepoAnalysis, arch) -> dict[str, bool]:
    """Legend id -> whether this repository can support it.

    The mirror of metrics.py's degeneration rules: a legend row that cannot
    mean anything here is reported disabled, with the reason already in
    `flags.notes` and, from `manifest.orientation`, in the reader's
    "what this city cannot tell you" panel.
    """
    flags = analysis.flags
    return {
        "hotspots": flags.hotspots,
        "knowledge": flags.knowledge,
        "orphans": flags.imports,
        "cycles": flags.imports and bool(analysis.cycles),
        "author_tint": flags.authorship,
        "churn": flags.churn,
        "weathering": flags.recency,
        "skybridges": flags.coupling,
        "new_construction": flags.age,
        "heat": flags.churn,
        "downtown": flags.centrality,
        "sole_tenant": flags.authorship,
        "untested": flags.tests,
        "complexity": flags.complexity,
        "imports": flags.imports,
        "instability": flags.imports,
        "violations": flags.layering,
        "district_coupling": flags.coupling and bool(arch is not None and arch.coupling),
        "codeowners": flags.codeowners,
        "experts": flags.authorship,
        "delta": flags.delta,
        "timeline": flags.age,
        "impact": flags.imports,
        "main_sequence": bool(arch is not None and any(d.distance is not None for d in arch.districts.values())),
        "externals": flags.externals,
        "bugprone": flags.defects and any(f.is_bugprone for f in analysis.files),
        "debt": flags.debt,
        "codes": flags.codes,
        "defects": flags.defects,
        # Reverts answer the same question as defects -- is there enough history
        # here to judge a commit's subject at all -- so they share its rule and
        # go off together on a degenerate history.
        "reverts": flags.defects,
        # The same conjunction that sets the flag, in metrics._finalize_zombies.
        "zombie": flags.age and flags.imports and flags.tests,
        "cohesion": flags.imports,
        "hubs": flags.hubs,
        "import_depth": flags.imports,
        "trend": flags.trend,
        "hidden_coupling": flags.hidden_coupling,
        "clones": flags.clones,
        "abstractness": flags.abstractness,
        "teams": flags.teams,
        "grades": True,
        "plan_flows": flags.imports and bool(arch is not None and arch.matrix),
    }


def _clones_meta(analysis: RepoAnalysis, strings: StringTable) -> dict:
    """What the clone pass could not see, so the twins it did find read right.

    `clone_pairs_truncated` is how many pairs the `MAX_PAIRS` cap dropped and
    `clone_oversized_sources` which files were too large to fingerprint at all
    (clones.py). Neither is visible in the city, and both change what a twin
    link means: a fix made in one twin is easily missed in the other, so how
    much of the repository was never compared is part of the claim.

    Both are read through `_required`, not `getattr(..., default)`. They are set
    unconditionally on every analysis, so a missing one is a broken contract
    between the analyzer and this emitter -- and a default of `0` / `[]` would
    answer it with "nothing was truncated", which is a claim about a repository
    this code has not looked at.
    """
    return {
        "pairs": len(analysis.clones),
        "pairCap": clones_mod.MAX_PAIRS,
        "pairsTruncated": _required(
            analysis, "clone_pairs_truncated", "clones.finalize_clones", "emit._clones_meta"
        ),
        "oversizedSources": [
            strings.add(path)
            for path in _required(
                analysis, "clone_oversized_sources", "clones.finalize_clones", "emit._clones_meta"
            )
        ],
        "oversizedLimit": clones_mod.OVERSIZED_LIMIT,
    }


# The README files a purpose line is read from, in the order they are preferred
# when a repository has more than one.
README_NAMES = ("readme.md", "readme.rst", "readme.txt", "readme")


def _first_heading(text: str) -> str:
    """A README's first heading, or its first line of prose.

    Setext underlines (`===`, `---`) are furniture rather than content, so they
    are skipped rather than read as a title made of punctuation.
    """
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or set(stripped) <= {"=", "-", "*", "#", " "}:
            continue
        return _trim(stripped.lstrip("#").lstrip("*").strip() or stripped, 120)
    return ""


def _readme_purpose(analysis: RepoAnalysis, layout: CityLayout) -> str:
    """The city's one-line purpose, from the first heading of a top-level README.

    A root README first, then one that sits directly in a top-level folder --
    the same preference City Hall gives its Town Halls. The text is repository
    content, so it goes through the string table and is withheld while locked;
    -1 is the answer when no such README exists. One reached through a symlink
    is skipped rather than read: this heading is the city's own one-line
    purpose, and what is behind a link is not this repository's text (IMP-001).
    """
    candidates = [
        d.readme_rel for d in layout.districts
        if d.readme_rel and (d.key == ROOT_DISTRICT or "/" not in d.key)
    ]
    ranked = sorted(candidates, key=lambda rel: (0 if rel.count("/") == 0 else 1, rel))
    for rel in ranked:
        path = os.path.join(analysis.root, rel)
        if crosses_symlink(analysis.root, rel):
            continue
        try:
            source = parse_pkg.read_text(path)
        except OSError:
            continue
        heading = _first_heading(source)
        if heading:
            return heading
    return ""


# Which legend ids can claim a building, worst first. The reason a top risk is
# listed is a set of these ids, so a reader can look each one up in the City
# Guide rather than being told "risky" and nothing else.
def _risk_reasons(record: FileMetrics) -> list[str]:
    reasons = []
    if record.zombie:
        reasons.append("zombie")
    if record.is_hotspot:
        reasons.append("hotspots")
    if record.is_oversized:
        reasons.append("oversized")
    if record.is_defect or record.is_bugprone:
        reasons.append("defects")
    if record.untested_risk:
        reasons.append("untested")
    if record.is_hub:
        reasons.append("hubs")
    if record.cycle_id:
        reasons.append("cycles")
    if record.is_orphan:
        reasons.append("orphans")
    if record.knowledge_risk:
        reasons.append("knowledge")
    if record.code_violations:
        reasons.append("codes")
    if record.debt_markers and is_code_file(record):
        reasons.append("debt")
    return reasons


# --------------------------------------------------------------------------
# `manifest.orientation.blind`: which rows are off, and whose fault it is
# --------------------------------------------------------------------------
#
# `metrics.RepoFlags.notes` carries why the degeneration rules fired, but as free
# sentences rather than keyed per flag. This used to be resolved by sweeping
# those sentences for a substring, per legend row, first match wins -- and that
# has two failure modes, one of them a plain false positive:
#
#   * A substring is not a word. The `hubs` row's anchor was the bare string
#     `"hub"`, which matches inside any word containing those three letters, so
#     the row could be handed a note about something else entirely. The anchors
#     are now matched with `\\b` boundaries, so an anchor is a word or a phrase
#     and never the start of a neighbouring one.
#
#   * The same note could be offered as the reason for many different rows. The
#     sweep was per-row and independent, so on the note "No imports resolved -
#     orphan, import-cycle and import-depth checks disabled." *nine* rows -- orphans, cycles,
#     imports, instability, impact, cohesion, main_sequence, plan_flows and
#     violations -- each claimed it as their own, and on "No test files found -
#     test coverage links disabled." both `untested` and `zombie` did. One cause
#     repeated nine times reads as nine findings.
#
# So the reason is a keyed lookup, resolved once: `BLIND_NOTE_ANCHORS` says which
# note each `RepoFlags` field produced, `_blind_reasons` turns the note list into
# `{flag: reason}` with every note owned by at most one flag, and
# `BLIND_REASON_FLAGS` says which flag governs which legend row. A row can
# therefore only ever be given the note its OWN gating flag produced, and no two
# rows are given the same note.
#
# The anchors are whole-word *phrases*, which makes them a contract with the
# prose in metrics.py / health.py / testmap.py / deps.py / owners.py. Rewording a
# note loses that row's reason -- it then reads as a bare id, the honest answer
# when the analyzer had nothing to add -- rather than gaining a wrong one. That
# is the right direction for a failure: this table can lose a reason, never
# invent one.
#
# If `RepoFlags` ever grows a `reasons` mapping (the keyed form this wants in the
# end), `_blind_reasons` reads it and these anchors stop mattering.
BLIND_NOTE_ANCHORS: dict[str, tuple[str, ...]] = {
    "authorship": ("single author", "no git history available"),
    "recency": ("fewer than three active commit dates", "weathering is uniform"),
    "churn": ("cranes disabled",),
    "coupling": ("co-change coupling disabled",),
    "age": ("birth date",),
    "centrality": ("downtown disabled",),
    "hotspots": ("churn history for hotspots",),
    "knowledge": ("knowledge-risk",),
    "imports": ("no imports resolved",),
    "debt": ("debt potholes disabled",),
    "defects": ("fix history to judge",),
    "trend": ("trend lens off",),
    "tests": ("no test files found", "no test could be linked"),
    "codeowners": ("ownership drift disabled",),
    "externals": ("harbour is empty",),
    "codes": ("no building codes declared",),
    "hubs": ("hub collars disabled",),
    "clones": ("no twin pairs",),
    # Present, and deliberately empty: these flags have no note producer, so the
    # rows below them read as bare ids. Declared rather than omitted, so a flag
    # that acquires a note has somewhere to say so.
    "complexity": (),
    "layering": (),
    "delta": (),
    "abstractness": (),
    "hidden_coupling": (),
    "teams": (),
}

# Legend id -> the `RepoFlags` fields that can explain it, in priority order.
# Every non-always-on legend row appears here: a row missing from this table has
# no gating flag to look up, and `tests/test_emit.py::EnableMapTests` plus
# `ManifestExtensionTests` check that it cannot quietly get that way.
#
# `zombie` is the one row with no flag at all, on purpose: it is gated on a
# conjunction of three (`flags.age and flags.imports and flags.tests`), so there
# is no single reason to attribute -- whichever one of the three fired is already
# on the row that flag governs, and repeating it here would be the third copy of
# a note two rows further up the card.
BLIND_REASON_FLAGS: dict[str, tuple[str, ...]] = {
    "new_construction": ("age",),
    "timeline": ("age",),
    "churn": ("churn",),
    "heat": ("churn",),
    "weathering": ("recency",),
    "author_tint": ("authorship",),
    "sole_tenant": ("authorship",),
    "experts": ("authorship",),
    "downtown": ("centrality",),
    "skybridges": ("coupling",),
    "district_coupling": ("coupling",),
    "hotspots": ("hotspots",),
    "orphans": ("imports",),
    "cycles": ("imports",),
    "imports": ("imports",),
    # The depth lens reads the same flag, so it can name no note of its own: a
    # note belongs to exactly one flag, and this one is already owned. Two rows
    # sharing a flag is fine -- `_blind_reasons` is keyed by flag, so they
    # resolve to the same sentence without the note being owned twice -- and the
    # sentence itself names every consumer, including this row, so neither shows
    # a reason that describes only the other.
    "import_depth": ("imports",),
    "instability": ("imports",),
    "impact": ("imports",),
    "cohesion": ("imports",),
    "main_sequence": ("imports",),
    "plan_flows": ("imports",),
    "violations": ("layering", "imports"),
    "knowledge": ("knowledge",),
    "untested": ("tests",),
    "zombie": (),
    "complexity": ("complexity",),
    "bugprone": ("defects",),
    "defects": ("defects",),
    "reverts": ("defects",),
    "debt": ("debt",),
    "codes": ("codes",),
    "codeowners": ("codeowners",),
    "externals": ("externals",),
    "hubs": ("hubs",),
    "trend": ("trend",),
    "hidden_coupling": ("hidden_coupling",),
    "clones": ("clones",),
    "abstractness": ("abstractness",),
    "teams": ("teams",),
    "delta": ("delta",),
}

# Anchor -> compiled whole-word matcher. Built once, lazily, so importing this
# module does not pay for twenty regexes nobody builds a city with.
_ANCHOR_PATTERNS: dict[str, "re.Pattern[str]"] = {}


def _anchor_matches(note_lowered: str, anchor: str) -> bool:
    """Whole-word `anchor` in `note_lowered` -- a phrase, never a fragment.

    `\\b` on both ends is the whole point: `"hub"` must not match inside
    `"harbour"`, and `"test"` must not match inside `"latest"`. A bare `in`
    check does both, which is how a row ends up explaining itself with a
    neighbour's sentence.

    Case is normalised here rather than trusted from the caller, so the function
    is total: a note reaches it exactly as the analyzer wrote it.
    """
    import re

    key = anchor.lower()
    pattern = _ANCHOR_PATTERNS.get(key)
    if pattern is None:
        pattern = re.compile(r"\b" + re.escape(key) + r"\b")
        _ANCHOR_PATTERNS[key] = pattern
    return pattern.search(note_lowered.lower()) is not None


def _blind_reasons(flags) -> dict[str, str]:
    """`RepoFlags` field name -> the one note that explains why it is off.

    Total over the flags that have a note, injective over the notes: a note is
    owned by at most one flag, so the same sentence can never become the reason
    on two rows. Ownership goes to the first flag in `BLIND_NOTE_ANCHORS` whose
    anchors match, which makes the answer a function of the note list alone
    rather than of the order the rows happen to be laid out in.

    `RepoFlags.reasons`, if the analyzer ever grows it, is authoritative and this
    sweep is not consulted at all.
    """
    declared = getattr(flags, "reasons", None)
    if isinstance(declared, dict):
        reasons: dict[str, str] = {}
        for flag, note in declared.items():
            if isinstance(note, str) and note.strip():
                reasons[flag] = note
        return reasons

    notes = [note for note in getattr(flags, "notes", ()) if isinstance(note, str)]
    lowered = [note.lower() for note in notes]
    reasons = {}
    claimed: set[int] = set()
    for flag, anchors in BLIND_NOTE_ANCHORS.items():
        for anchor in anchors:
            for position, note_lowered in enumerate(lowered):
                if position not in claimed and _anchor_matches(note_lowered, anchor):
                    reasons[flag] = notes[position]
                    claimed.add(position)
                    break
            if flag in reasons:
                break
    return reasons


def _blind_notes(enable_map: dict[str, bool], reasons: dict[str, str]) -> list[str]:
    """One `"<legend id>: <reason>"` string per legend row this repo cannot support.

    In LEGEND_SPEC order, and a note goes to at most one row: the first row whose
    own flag owns it. A row whose flag's note has already been stated further up
    the card reads as a bare id, which is the honest answer for a row that is off
    for a cause the card has already named.
    """
    rows = []
    spent: set[str] = set()
    for entry_id, _label, _unit, _group, _description in LEGEND_SPEC:
        if enable_map.get(entry_id, True):
            continue
        note = ""
        for flag in BLIND_REASON_FLAGS.get(entry_id, ()):
            reason = reasons.get(flag)
            if reason and reason not in spent:
                note = reason
                spent.add(reason)
                break
        rows.append(f"{entry_id}: {note}" if note else entry_id)
    return rows


ORIENTATION_ENTRY_POINTS = 40
ORIENTATION_RISKS = 8
ORIENTATION_HEAVIEST = 10


def _orientation(analysis: RepoAnalysis, layout: CityLayout, strings: StringTable) -> dict:
    """The orientation brief: what this city is, where to start, what to fear.

    Every entry points at a building id or an interned string, never a path,
    so the brief is a set of addresses into the city rather than a copy of it.
    `blind` is the important half: every legend entry this repository's history
    could not support, with the analyzer's own reason where there was one, so
    the reader can be told what the city cannot answer rather than left to
    assume an empty row means "nothing to see".
    """
    flags = analysis.flags
    order = _building_order(analysis, layout)

    def building_id(record: FileMetrics) -> int:
        return order.get(record.rel, -1)

    entries = sorted(
        (f for f in analysis.files if any(fl.is_entrypoint for fl in f.floors)),
        key=lambda f: (-f.import_in_degree, -f.logical_loc, f.rel),
    )
    ranked = sorted(
        ((f, _risk_reasons(f)) for f in analysis.files),
        key=lambda pair: (-len(pair[1]), -pair[0].logical_loc, pair[0].rel),
    )
    risks = [
        [building_id(record), strings.add(" ".join(reasons))]
        for record, reasons in ranked
        if reasons and record.rel in order
    ][:ORIENTATION_RISKS]

    enable_map = _enable_map(analysis, analysis.architecture)
    blind = [strings.add(line) for line in _blind_notes(enable_map, _blind_reasons(flags))]

    heaviest = sorted(
        (f for f in analysis.files if f.rel in order), key=lambda f: (-f.logical_loc, f.rel)
    )[:ORIENTATION_HEAVIEST]
    purpose = _readme_purpose(analysis, layout)
    return {
        "purpose": strings.add(purpose) if purpose else -1,
        "entryPoints": [building_id(f) for f in entries[:ORIENTATION_ENTRY_POINTS]],
        "topRisks": risks,
        "whoToAsk": [[e["name"], e["share"]] for e in _experts(analysis.files, strings) if flags.authorship],
        "docCoverage": round(analysis.documented_files / max(1, len(analysis.files)), 4),
        "heaviest": [building_id(f) for f in heaviest],
        "blind": blind,
        # Paths a README names that are not in the tree. Both halves are
        # interned: this is a manifest key, and `city.json` is plaintext in an
        # encrypted city too, so a bare string here would leak a filename out of
        # a locked city. `-1` for the document's own name when it is unreadable.
        "docDrift": [
            [strings.add(doc) if doc else -1, strings.add(path)]
            for doc, path in _doc_drift(analysis)
        ],
    }


def _blob_rows(analysis: RepoAnalysis, strings: StringTable) -> list[dict]:
    """The heaviest files by BYTES, which is the only ranking that can hold a
    screenshot or a font.

    `stats.largestFiles` is ranked by logical lines, so every asset in the
    repository is invisible to it by construction -- and an asset is exactly the
    thing that makes a repository large. The cap, if it bites, is the analyzer's
    (`architecture.MAX_BLOBS`), not one invented here.
    """
    arch = analysis.architecture
    blobs = getattr(arch, "blobs", None) if arch is not None else None
    return [
        {"path": strings.add(rel), "bytes": size, "share": share}
        for rel, size, share in (blobs or ())
    ]


def _blob_share(analysis: RepoAnalysis) -> float | None:
    """The share of all bytes held by files with no logical lines and no rows.

    `None` when the architecture pass did not run, which is different from
    `0.0`: a real measurement of nothing and no measurement at all.
    """
    arch = analysis.architecture
    if arch is None:
        return None
    share = getattr(arch, "blob_share", None)
    return None if share is None else round(float(share), 4)


def _doc_drift(analysis: RepoAnalysis) -> list[tuple[str, str]]:
    """The README paths that are not there, as ``(document, path)``.

    `architecture` resolves every repository-relative path a README names
    against the tree and keeps the ones that do not exist. It cannot intern
    them: it has no string table, and a note naming a path would leak one out
    of a locked city. So the finding lives on the data and is interned here,
    where the table is.
    """
    arch = analysis.architecture
    drift = getattr(arch, "doc_drift", None) if arch is not None else None
    return [(doc, path) for doc, path in (drift or ())]


# The waterfront runs along the south edge of the plan. The analyzer owns this
# so the viewer draws the same quay rather than re-deriving one from bounds.
HARBOUR_EDGE = "south"
HARBOUR_SLOT_LIMIT = 24
HARBOUR_SLOT_WIDTH = 6.0
HARBOUR_SLOT_GAP = 2.0
HARBOUR_MIN_HEIGHT = 4.0
HARBOUR_HEIGHT_PER_FILE = 1.6


def _harbour(layout: CityLayout, externals: dict | None, strings: StringTable) -> dict | None:
    """Where the waterfront stands and what stands on it.

    The packages are already named in `externals`; this is the geometry -- an
    edge and one slot per package, spread along it, height by how many files
    lean on that package. Emitted so the plan view and the harbour panel agree
    without either side deriving the other's numbers.
    """
    if not externals or not externals.get("packages"):
        return None
    packages = externals["packages"][:HARBOUR_SLOT_LIMIT]
    bounds = layout.bounds
    pitch = HARBOUR_SLOT_WIDTH + HARBOUR_SLOT_GAP
    span = (len(packages) - 1) * pitch + HARBOUR_SLOT_WIDTH
    start = bounds.x + max(0.0, (bounds.w - span) / 2.0)
    edge = bounds.y + bounds.h if HARBOUR_EDGE == "south" else bounds.y
    return {
        "edge": HARBOUR_EDGE,
        "slots": [
            [
                name,
                round(start + index * pitch, 3),
                round(edge, 3),
                round(max(HARBOUR_MIN_HEIGHT, math.sqrt(max(1, files)) * HARBOUR_HEIGHT_PER_FILE), 2),
                files,
                declared,
            ]
            for index, (name, _ecosystem, files, _folders, declared) in enumerate(packages)
        ],
    }


def _street_names(layout: CityLayout, strings: StringTable) -> list[list]:
    """`[streetIndex, nameIdx]`: the two neighbourhoods a road runs between.

    Read off the rects the layout already produced rather than off the split
    that cut the road, so it holds for the treemap roads, the band seams and
    the ring alike. `streets[i]` itself stays the five numbers it always was --
    this is a name, not a sixth element in the tuple.
    """
    tol = 0.001
    named = []
    for index, street in enumerate(layout.streets):
        x0, y0 = street.x, street.y
        x1, y1 = street.x + street.w, street.y + street.h
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        if street.w <= street.h:
            sides = (
                [d for d in layout.districts if abs(d.rect.x + d.rect.w - x0) <= tol],
                [d for d in layout.districts if abs(d.rect.x - x1) <= tol],
            )
        else:
            sides = (
                [d for d in layout.districts if abs(d.rect.y + d.rect.h - y0) <= tol],
                [d for d in layout.districts if abs(d.rect.y - y1) <= tol],
            )
        near = [
            min(group, key=lambda d: (d.rect.x + d.rect.w / 2.0 - cx) ** 2 + (d.rect.y + d.rect.h / 2.0 - cy) ** 2)
            for group in sides
            if group
        ]
        if len(near) != 2 or near[0].key == near[1].key:
            continue
        named.append([index, strings.add(f"{near[0].key} & {near[1].key}")])
    return named


def build_manifest(
    analysis: RepoAnalysis,
    layout: CityLayout,
    strings: StringTable,
    options: EmitOptions,
    crypto_meta: dict | None,
    measured_caps: list[dict] | None = None,
) -> dict:
    buildings_total = len(analysis.files)
    max_height = max((f.height for f in analysis.files), default=0.0)
    order = _building_order(analysis, layout)
    git = analysis.git
    git_first = git.first_ts if git is not None and git.available else 0.0
    git_last = git.last_ts if git is not None and git.available else 0.0

    flags = analysis.flags
    arch = analysis.architecture
    legend = []
    enable_map = _enable_map(analysis, arch)
    for entry_id, label, unit, group, description in LEGEND_SPEC:
        enabled = enable_map.get(entry_id, True)
        legend.append(
            {
                "id": entry_id,
                # A literal, not a string-table index: the legend describes what
                # the city *means*, which is public schema rather than repository
                # data, so it stays readable in a locked city. Notes and stats,
                # which do describe the repo, remain table indices.
                "label": label,
                "unit": unit,
                "group": group,
                "description": description,
                "enabled": enabled,
            }
        )

    # ---- districts, with skyline envelopes for the overview impostors ----
    # Group once: scanning every file for every district is O(districts x files),
    # which at 320 districts and 50,000 files is 16M comparisons per pass.
    members_by_district: dict[str, list[FileMetrics]] = {}
    for record in analysis.files:
        members_by_district.setdefault(record.district, []).append(record)

    # City-wide mean downtown density, so a district needs the CBD_DENSITY_MULTIPLE
    # rule imported from metrics.py rather than a magic number duplicated here.
    from .metrics import CBD_DENSITY_MULTIPLE

    city_downtown_share = (
        sum(1 for f in analysis.files if f.downtown) / len(analysis.files) if analysis.files else 0.0
    )

    # Folder-level structure, computed once over the whole city: which imports
    # never cross a district boundary, and which districts are bound into a
    # component with each other.
    internal_edges = _internal_import_edges(analysis)
    scc_components, scc_of = _district_sccs(arch)

    # Per-district test coverage, computed once over the whole city exactly
    # as `testmap.district_test_coverage` documents: it reads `record.district`,
    # which layout has already assigned, so it runs here and not in
    # `finalize_tests`. One call for every district row below, never one per
    # district -- `_district_extras` only reads its row out of the dict.
    coverage = district_test_coverage(analysis)

    districts = []
    for index, district in enumerate(layout.districts):
        members = members_by_district.get(district.key, [])
        heights = [f.height for f in members] or [0.0]
        envelope_w = max((b.width for b in district.buildings), default=0.0)
        envelope_d = max((b.depth for b in district.buildings), default=0.0)
        districts.append(
            {
                "id": index,
                "key": strings.add(district.key),
                "name": strings.add(district.name),
                # Ancestor folder names, for a breadcrumb -- "repo / src /
                # analyzer" -- even though only the leaf is its own district
                # block (S13's "first version": metadata, not a re-layout).
                "pathSegments": [strings.add(seg) for seg in district.key.split("/")]
                if district.key != ROOT_DISTRICT
                else [],
                "subfolders": [
                    {"name": strings.add(g["name"]), "files": g["files"], "loc": g["loc"], "rows": g["rows"]}
                    for g in _subfolders_of(members, district.key, layout.depth)
                ],
                "rect": [
                    round(district.rect.x, 3),
                    round(district.rect.y, 3),
                    round(district.rect.w, 3),
                    round(district.rect.h, 3),
                ],
                "buildings": district.building_count,
                "weight": round(district.weight, 3),
                "hasReadme": district.has_readme,
                "readmeRel": strings.add(district.readme_rel) if district.readme_rel else -1,
                "mayor": strings.add(district.mayor) if district.mayor else -1,
                "primaryLanguage": strings.add(district.primary_language),
                "logicalLoc": district.logical_loc,
                "rowsLoc": district.rows_loc,
                "documented": district.documented,
                "testFiles": district.test_files,
                "dataFiles": district.data_files,
                "level": district.level,
                "region": strings.add(district.region) if district.region else -1,
                "contributors": district.contributors,
                "busFactor": district.bus_factor,
                "hotspots": district.hotspots,
                "oversized": district.oversized,
                "orphans": district.orphans,
                "knowledgeRisks": district.knowledge_risks,
                "cycles": district.cycles,
                # Mean heat over the district's own files, not a city-wide
                # average -- "this neighbourhood is under active development"
                # relative to the district's own population.
                "heat": round(sum(f.heat for f in members) / len(members), 4) if members and flags.churn else 0.0,
                **_district_extras(district.key, members, arch, strings, flags, analysis, internal_edges, scc_of, coverage),
                **_grade_fields(members, analysis),
                "newFiles": sum(1 for f in members if f.is_new) if flags.age else 0,
                "isCbd": (
                    flags.centrality
                    and bool(members)
                    and city_downtown_share > 0
                    and (sum(1 for f in members if f.downtown) / len(members)) >= city_downtown_share * CBD_DENSITY_MULTIPLE
                ),
                "skyline": {
                    "maxHeight": round(max(heights), 2),
                    "avgHeight": round(sum(heights) / len(heights), 2),
                    "envelope": [round(envelope_w, 2), round(envelope_d, 2)],
                },
                "chunk": f"d/{index:04d}.json",
            }
        )

    # ---- repo-wide stats for City Hall ----
    # Per-language `loc` is the lines population (#131); a data language's
    # size is its rows, carried in `rows` beside it. Binaries (language
    # "binary") are in neither population and contribute 0 to both.
    languages: dict[str, dict] = {}
    for record in analysis.files:
        bucket = languages.setdefault(record.language, {"files": 0, "loc": 0, "rows": 0, "bytes": 0})
        bucket["files"] += 1
        if record.rows is not None:
            bucket["rows"] += record.logical_loc
        elif not record.is_binary:
            bucket["loc"] += record.logical_loc
        bucket["bytes"] += record.size
    language_rows = [
        {"name": strings.add(name), "files": v["files"], "loc": v["loc"], "rows": v["rows"], "bytes": v["bytes"]}
        for name, v in sorted(languages.items(), key=lambda kv: -kv[1]["loc"])
    ]

    author_rows = []
    if flags.authorship:
        owners: dict[str, dict] = {}
        for record in analysis.files:
            for author, lines in record.authors.items():
                entry = owners.setdefault(author, {"lines": 0, "files": 0})
                entry["lines"] += lines
                entry["files"] += 1
        author_rows = [
            {"name": strings.add(name), "lines": v["lines"], "files": v["files"]}
            for name, v in sorted(owners.items(), key=lambda kv: -kv[1]["lines"])
        ]

    largest = sorted(analysis.files, key=lambda f: -f.logical_loc)[:12]
    largest_rows = [
        {
            "path": strings.add(f.rel),
            "loc": f.logical_loc,
            "unit": "rows" if f.rows is not None else "lines",
            "bytes": f.size,
            "language": strings.add(f.language),
            "floors": len(f.floors),
            "documented": round(f.doc_ratio, 3),
        }
        for f in largest
    ]

    folder_rows = [
        {
            "name": strings.add(d.key),
            "buildings": d.building_count,
            "loc": d.logical_loc,
            "rows": d.rows_loc,
            "hasReadme": d.has_readme,
            "documented": d.documented,
            "language": strings.add(d.primary_language),
        }
        for d in layout.districts
    ]

    districts_with_readme = sum(1 for d in layout.districts if d.has_readme)
    documented_files = analysis.documented_files
    doc_coverage = documented_files / max(1, buildings_total)

    notes = [strings.add(note) for note in flags.notes]
    if not districts_with_readme:
        notes.append(strings.add("No district has its own README."))

    # Shared between the manifest and the harbour's placement geometry, so the
    # two are names of the same packages in the same order.
    manifest_externals = _externals(analysis, strings)

    stats = {
        "fileCount": buildings_total,
        "districtCount": len(layout.districts),
        # Lines population (#131), named: data rows are `rowsLoc`, beside it,
        # so this figure is never the mixed sum a reader computes by hand.
        "logicalLoc": analysis.total_logical_loc,
        "rowsLoc": analysis.total_rows,
        "totalBytes": analysis.total_bytes,
        "documentedFiles": documented_files,
        "docCoverage": round(doc_coverage, 4),
        "districtsWithReadme": districts_with_readme,
        "districtsTotal": len(layout.districts),
        "languages": language_rows,
        "authors": author_rows,
        "largestFiles": largest_rows,
        # `largestFiles` is ranked by logical lines, so it structurally cannot
        # hold a screenshot, an icon or a font -- and a repository that is mostly
        # assets has almost nothing to show there. This ranks by BYTES, which is
        # the only ranking that can. `path` is interned for the same reason the
        # rest of the manifest's paths are.
        "blobs": _blob_rows(analysis, strings),
        "blobShare": _blob_share(analysis),
        "folders": folder_rows,
        "notes": notes,
    }

    manifest = {
        "format": FORMAT,
        "version": VERSION,
        "meta": {
            "generated": _now_iso(),
            "walker": analysis.walk_source,
            "noiseExcluded": analysis.noise_excluded,
            "truncated": analysis.truncated,
            # The rule, not just the fact that it bit. `truncated: true` above
            # says a list was cut and nothing about which half survived, and the
            # cut is alphabetical: `--max-buildings` keeps the first N by
            # repository-relative path (analyzer/walk.py sorts every entry by
            # `e.rel` and then takes `entries[:max_buildings]`). So a city built
            # with `--max-buildings 200` can be missing a whole initial of the
            # alphabet -- every file under `analyzer/`, say -- while still
            # answering to its own name, and no reader of `meta.truncated` could
            # tell. `cap` is the number the promise was made at, `kept` the number
            # actually delivered, `dropped` is `None` because the walker discards
            # the tail without counting it (the honest null, same convention as
            # a `caps` row whose tail size the analyzer never recorded), and
            # `rule` is the rule in words.
            "truncation": {
                "cap": buildings_total if analysis.truncated else None,
                "kept": buildings_total,
                "dropped": None,
                "rule": (
                    "The walk is capped at --max-buildings and the cap keeps the first N "
                    "files by repository-relative path, compared as plain strings, so the "
                    "files that survive are the alphabetically first ones -- not the largest, "
                    "the hottest, the most coupled or the most recently changed. The rest are "
                    "discarded before anything is measured, so this city cannot describe them "
                    "at all and no number derived from it should be read as covering them."
                ),
            },
            "districtDepth": layout.depth,
            "buildingCount": buildings_total,
            "sourceMode": "full" if options.include_source else "none",
            "encrypted": bool(options.encrypt),
            # The repository's folder name, interned: it keys the reader's own
            # notes in the viewer (notes.js) and is withheld while locked.
            "name": strings.add(os.path.basename(os.path.abspath(analysis.root)) or "repo"),
            # The span of the history the History slider scrubs, in days back
            # from the newest commit (the same origin every age is measured from).
            "historyDays": round(max(0.0, (git_last - git_first) / 86400.0), 1),
            "headTs": git_last,
        },
        "crypto": crypto_meta,
        # Only the stages that actually ran. A stage that is not wired is
        # ABSENT, never 0.0, because a manifest claiming "emit took 0 seconds"
        # is a claim the build cannot support. `emit` is absent from here by
        # construction: the manifest is written before emit finishes.
        "stages": history.stage_seconds(),
        "flags": flags.to_dict(),
        "legend": legend,
        "bounds": [
            round(layout.bounds.x, 3),
            round(layout.bounds.y, 3),
            round(layout.bounds.w, 3),
            round(layout.bounds.h, 3),
        ],
        # [x, y, w, h, class]: class 0 highway, 1 avenue, 2 street, 3 alley.
        "streets": [
            [round(s.x, 2), round(s.y, 2), round(s.w, 2), round(s.h, 2), s.cls] for s in layout.streets
        ],
        # [streetIndex, nameIdx], for the roads that separate two districts.
        "streetNames": _street_names(layout, strings),
        "roads": {"names": list(ROAD_NAMES), "widths": [round(w, 2) for w in layout.road_widths]},
        "regions": _regions(layout, strings, analysis),
        "review": _review(analysis, order),
        "dependencies": _dependencies(analysis, layout, strings, scc_components),
        "mainSequence": _main_sequence(analysis, layout),
        "externals": manifest_externals,
        # The same packages, with the ground they stand on. `harbour` is null
        # when `externals` is: there is no water to walk to.
        "harbour": _harbour(layout, manifest_externals, strings),
        # How much of the repository the clone pass never compared.
        "clones": _clones_meta(analysis, strings),
        # The brief: what this city is, where to start, who to ask, and --
        # the half that matters most -- what it cannot tell you.
        "orientation": _orientation(analysis, layout, strings),
        "codesDeclared": bool(arch is not None and arch.codes_declared),
        # Totals of the last builds into this directory, oldest first: the census.
        "census": [
            {"headTs": e.get("headTs", 0.0), "totals": e.get("totals", {})} for e in getattr(analysis, "census", [])
        ],
        "delta": _delta(analysis, order, strings),
        # Every list this city cut short, and what the cut cost. Additive and
        # always present: an empty list is the positive claim that nothing was
        # truncated, which is the only thing a reader can act on. See _caps.
        "caps": _caps(analysis, measured_caps),
        "codeowners": strings.add(analysis.codeowners_path) if analysis.codeowners_path else -1,
        "cityHall": layout.city_hall(),
        "camera": _camera(layout.bounds.w, layout.bounds.h, max_height),
        "districts": districts,
        "stats": stats,
        # The whole city's grade, the same rule as every folder's.
        "grade": _grade_fields(analysis.files, analysis),
        # Only a pointer: the file itself is empty/absent whenever coupling is
        # disabled, so the viewer's "should I fetch this" check is one flag read.
        "bridges": "bridges.json" if flags.coupling else None,
        # Import edges `[[fromId, toId, violates], ...]`: ids only, so they are
        # the same bytes in a plain and an encrypted build.
        "imports": "imports.json" if flags.imports else None,
        "index": "index.json",
        "indexColumns": INDEX_COLUMNS,
        "extTable": "ext.bin",
        # The size of the string table these indices point into, and whether it
        # is a locked one. It lives here, in the function that builds the
        # manifest, rather than being bolted on by `emit_city` after the fact:
        # `build_manifest` is a public entry point, and a caller that used it
        # instead of `emit_city` used to get a manifest with one key fewer than
        # the file on disk -- a shape difference nobody would notice until a
        # viewer read a key that was not there.
        #
        # The two numbers are read off the table that was handed in. `emit_city`
        # calls this once, tracks the two measured caps a standalone caller
        # cannot know yet, and then patches `caps` and these two numbers onto
        # the returned dict (#78) — the table is finished by then, and the
        # patched numbers are the finished table's.
        "stringTable": {
            "count": len(strings),
            "bytes": strings.byte_size(),
            "encrypted": bool(options.encrypt),
        },
    }
    return manifest


def _now_iso() -> str:
    import datetime as _dt

    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


# --------------------------------------------------------------------------
# Viewer installation
# --------------------------------------------------------------------------

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def install_viewer(out_dir: str) -> int:
    """Copy the viewer and its vendored three.js next to the city data.

    The output directory becomes the whole website: `zion serve` only has to
    serve one folder, and a build stays self-contained when archived.
    """
    import shutil

    written = 0
    viewer = os.path.join(REPO_ROOT, "viewer")
    vendor = os.path.join(REPO_ROOT, "vendor")

    os.makedirs(os.path.join(out_dir, "js"), exist_ok=True)
    os.makedirs(os.path.join(out_dir, "css"), exist_ok=True)
    os.makedirs(os.path.join(out_dir, "vendor"), exist_ok=True)

    for rel in ("index.html", "detail.html", "favicon.ico", os.path.join("css", "hud.css")):
        destination = os.path.join(out_dir, rel)
        shutil.copyfile(os.path.join(viewer, rel), destination)
        written += os.path.getsize(destination)

    # The viewer's modules are copied as a tree, not as a flat folder: the
    # geometry assemblies live under `js/parts/`, and a build that dropped them
    # would serve a viewer whose import graph 404s.
    for root, _dirs, files in os.walk(os.path.join(viewer, "js")):
        for name in sorted(files):
            if not name.endswith(".js"):
                continue
            source = os.path.join(root, name)
            destination = os.path.join(out_dir, os.path.relpath(source, viewer))
            os.makedirs(os.path.dirname(destination), exist_ok=True)
            shutil.copyfile(source, destination)
            written += os.path.getsize(destination)

    three = os.path.join(vendor, "three.module.js")
    if os.path.exists(three):
        destination = os.path.join(out_dir, "vendor", "three.module.js")
        shutil.copyfile(three, destination)
        written += os.path.getsize(destination)

    return written


# --------------------------------------------------------------------------
# Chunks and floor detail
# --------------------------------------------------------------------------


# Bits of index.json's flagsBitmask column. Append-only: a new bit is added
# by a later phase (isNew, isDowntown) when that data exists, never
# renumbered, so an older cached index.json's bits keep meaning the same thing.
FLAG_IS_TEST = 1 << 0
FLAG_IS_DOC = 1 << 1
FLAG_IS_BINARY = 1 << 2
FLAG_IS_RUIN = 1 << 3
FLAG_IS_DATA = 1 << 4
FLAG_TOP_CHURN = 1 << 5
FLAG_IS_NEW = 1 << 6
FLAG_IS_DOWNTOWN = 1 << 7
FLAG_SOLE_TENANT = 1 << 8
FLAG_HOTSPOT = 1 << 9
FLAG_OVERSIZED = 1 << 10
FLAG_ORPHAN = 1 << 11
FLAG_CYCLE = 1 << 12
FLAG_KNOWLEDGE = 1 << 13
FLAG_VIOLATION = 1 << 14
FLAG_UNTESTED = 1 << 15
FLAG_UNTESTED_RISK = 1 << 16
FLAG_DRIFT = 1 << 17
FLAG_ADDED = 1 << 18
FLAG_GROWN = 1 << 19
FLAG_SHRUNK = 1 << 20
FLAG_BRACED = 1 << 21
FLAG_UNOWNED = 1 << 22
FLAG_BUGPRONE = 1 << 23
FLAG_DEBT = 1 << 24
FLAG_CODES = 1 << 25
FLAG_DEFECT = 1 << 26
FLAG_RISING = 1 << 27
FLAG_HUB = 1 << 28
FLAG_CLONE = 1 << 29
FLAG_HIDDEN_COUPLING = 1 << 30

# Bits of index.json's second flags2 column.  A second mask, not more bits in
# the first, because bit 31 is unusable in the browser: JS numbers are float64
# but `1 << 31` is -2147483648, so `facets.js` reading the column with `&`
# would see every bit of the number sign-extended.  This column starts again at
# bit 0 and its bits are appended here, never renumbered.  `viewer/js/facets.js`
# needs a `FLAG_BITS2` mirror beside its `FLAG_BITS`, name for name; this
# block is the authority: test_third_layer.Flag2MirrorTests checks the pair.
FLAG2_ZOMBIE = 1 << 0
# Reverted often enough to be a habit rather than a correction: a quarter of a
# file's commits taken back, over enough of them for the ratio to mean
# something. The legend row is gated on `flags.defects`, which is the same
# "there is enough history here to judge" rule; this is the per-file cut.
FLAG2_REVERT_HEAVY = 1 << 1
REVERT_HEAVY_RATIO = 0.25
REVERT_HEAVY_MIN_COMMITS = 3
# One building, one definition: a file whose whole source is a single top-level
# function, class, heading or cell.
FLAG2_SOLE_FLOOR = 1 << 2

# index.json's row shape, in column order. Kept as a manifest field so the
# viewer never hardcodes positions -- a later phase appends a column here and
# the viewer reads it by name, not by index literal.
INDEX_COLUMNS = [
    "id", "district", "archetype", "language", "ext", "name", "flags", "loc", "age", "heat", "path",
    # Appended for the richer query tokens (owner:, cx>, fanin>, fanout>, delta>). `fanin` counts importers
    # including tests and vendored (raw resolved specs); `imports:` is the deduped edge list over the
    # same population.
    "owner", "cx", "fanin", "fanout", "delta",
    # Appended for the third layer and the deeper signals
    # (impact>, fixes>, trend, todo>/debt>, depth>). `impact` counts transitive dependents excluding
    # tests and vendored as dependents; `depth` is the longest import chain below the file following
    # imports out (0 imports nothing), over resolved imports excluding __init__ targets.
    "impact", "fixes", "trend", "debt", "depth",
    # Appended for the documented, ownership and symbol queries
    # (doc<, own>, gini>, bus>, commits>, churn>, revert>, instab>, cyc>,
    # is:zombie, symbol:). `testfloors` is the file's own top-level floor names
    # interned as one "|"-joined string, capped at INDEX_FLOOR_LIMIT, which is
    # what makes a symbol searchable. `flags2` is a second bitmask; see above.
    "doc", "own", "gini", "bus", "commits", "churn", "revert", "instab", "cyc", "zombie", "testfloors",
    "flags2",
    # Appended for the age-and-centrality conjunction: old AND reached is a
    # different finding from either alone. `-1` is "not measured" (the age lens
    # was off), never `0.0` ("born today and reached by nobody").
    "ageImpact",
]

# How many of a file's top-level floor names the index carries.  Enough to name
# every floor of a typical module, few enough that index.json stays a filter
# table rather than a second copy of the city.
INDEX_FLOOR_LIMIT = 12


def _ext_for(rel: str) -> str:
    _, ext = os.path.splitext(rel)
    return ext.lower() if ext else "(none)"


def _top_decile_churn(files: list[FileMetrics]) -> set[str]:
    """Paths in the top decile of *recent* activity (``heat``) -- the set
    cranes are drawn from.

    ``heat`` is an exponentially-decayed, percentile-ranked score (see
    ``metrics._finalize_time_signals``): a file with a burst of commits last
    week outranks one with the same lifetime churn spread evenly across
    years. Falls back to lifetime churn only for files metrics.py never
    reached (heat left at its 0.0 default), so a repo built before this field
    existed still degrades to the old behaviour rather than losing cranes.
    """
    with_heat = [f for f in files if f.heat > 0]
    if with_heat:
        cutoff_rank = 0.9
        return {f.rel for f in with_heat if f.heat >= cutoff_rank}
    churny = sorted((f for f in files if f.churn > 0), key=lambda f: -f.churn)
    if not churny:
        return set()
    cutoff = max(1, len(churny) // 10)
    return {f.rel for f in churny[:cutoff]}


def _age_published(record, age_known: bool):
    """The `(ageDays, era)` pair a building record publishes.

    `-1.0` / "unknown" when the age signal was never measured (`flags.age`
    false: every file shares one birth date, or there is no git history at
    all). Same sentinel discipline as `ageImpact`, `instability` and the
    testmap ratio: zero would read as "born today", and a measured tertile
    label would claim a ranking nobody computed. One helper for both publish
    paths (the `f/*.json` record and the `index.json` "age" column) so the
    two numbers cannot disagree.
    """
    if not age_known:
        return -1.0, "unknown"
    return round(record.age_days, 1), record.era


def _building_record(
    index: int,
    record: FileMetrics,
    strings: StringTable,
    district_id: int,
    meta: dict,
    placed=None,
    top_churn: frozenset[str] = frozenset(),
    order: dict[str, int] | None = None,
    age_known: bool = True,
) -> dict:
    age_days, era = _age_published(record, age_known)
    order = order or {}
    placement = {
        "x": round(placed.x, 3) if placed else 0.0,
        "y": round(placed.y, 3) if placed else 0.0,
        "width": round(placed.width, 3) if placed else 4.0,
        "depth": round(placed.depth, 3) if placed else 4.0,
    }
    return {
        "id": index,
        **placement,
        "district": district_id,
        "name": strings.add(record.name),
        "path": strings.add(record.rel),
        "language": strings.add(record.language),
        "archetype": record.archetype,
        "loc": record.logical_loc,
        "physicalLines": record.physical_lines,
        "bytes": record.size,
        "floors": len(record.floors),
        "docRatio": round(record.doc_ratio, 4),
        "lit": None if record.lit_windows is None else round(record.lit_windows, 4),
        "isTest": record.is_test,
        "isDoc": record.is_doc,
        "isBinary": record.is_binary,
        "isRuin": record.is_ruin,
        "rows": record.rows,
        "parseConfidence": record.parse_confidence,
        "commits": record.commits,
        "churn": record.churn,
        "topChurn": record.rel in top_churn,
        "recencyDays": round(record.recency_days, 1),
        "ageDays": age_days,
        "isNew": record.is_new,
        "era": era,
        "activity": list(record.activity),
        "heat": round(record.heat, 4),
        "centrality": round(record.centrality, 4),
        "downtown": record.downtown,
        "importInDegree": record.import_in_degree,
        "soleTenant": record.sole_tenant,
        "author": strings.add(record.primary_author) if record.primary_author else -1,
        "ownership": round(record.ownership_share, 3),
        # The shape of that ownership, not just its top entry (owners.py): 0 is
        # an even split between everyone who touched the file, 1 is one person
        # having written all of it.
        "ownershipGini": round(record.ownership_gini, 4),
        "lastMessage": strings.add(record.last_message) if record.last_message else -1,
        # People: who made it, who last touched it -- days are measured back
        # from the repository's newest commit, so they are identical in a
        # plain and an encrypted build of the same history.
        "firstAuthor": strings.add(record.first_author) if record.first_author else -1,
        "lastAuthor": strings.add(record.last_author) if record.last_author else -1,
        "authorCount": record.author_count,
        "busFactor": record.bus_factor,
        "ownerAwayDays": round(record.owner_away_days, 1),
        "ownerInactive": record.owner_inactive,
        # Architect's signals (analyzer/health.py).
        "hotspot": record.hotspot,
        "hotspotRank": record.hotspot_rank,
        "isHotspot": record.is_hotspot,
        "sizePct": round(record.size_pct, 4),
        "oversized": record.is_oversized,
        "longestFloor": (
            {"name": strings.add(record.longest_floor[0]), "loc": record.longest_floor[1]}
            if record.longest_floor else None
        ),
        "maxComplexity": record.max_complexity,
        "orphan": record.is_orphan,
        "knowledgeRisk": record.knowledge_risk,
        "cycle": record.cycle_id,
        "cycleSize": record.cycle_size,
        # Dependency structure (architecture.py).
        "importsOut": len(record.imports_resolved),
        "instability": record.file_instability,
        "violations": len(record.import_violations),
        # Ownership (owners.py): shares of lines added, and who to ask.
        "authorShares": [[strings.add(a), share] for a, share in record.author_shares],
        # What the five-author cap left off the end (owners.MAX_AUTHOR_SHARES),
        # over the same filtered denominator the listed shares use. Without it a
        # bar of five on a forty-author file read as the whole file.
        "authorRestShare": round(record.author_rest_share, 4),
        "experts": [[strings.add(a), share] for a, share in record.experts],
        "declaredOwners": [strings.add(o) for o in record.declared_owners],
        "ownerDrift": record.owner_drift,
        "unowned": record.is_unowned,
        # Tests and complexity (testmap.py).
        "testedBy": [order[t] for t in record.tested_by if t in order][:8],
        # Which of the file's own floors its tests name, and which of the rest
        # are complex enough to be worth naming (testmap.py). Floor names are
        # repository text, so they go through the string table like every other
        # name; a locked city shows the counts and withholds the names.
        "testedFloors": [strings.add(name) for name in record.tested_floors],
        "untestedRiskyFloors": [strings.add(name) for name in record.untested_risky_floors],
        "untested": record.is_untested,
        "untestedRisk": record.untested_risk,
        "braced": record.is_braced,
        "braceComplexity": record.brace_complexity,
        # Change since the baseline (history.py). `locDelta` is in the file's
        # own population (#131); `locUnit` names it, because a rows file's
        # delta read as lines is the original misreading this issue fixes.
        "delta": record.delta,
        "locDelta": record.loc_delta,
        "locUnit": record.loc_unit,
        # How tall it stood at the baseline, by the same height rule, for the
        # ghost outline around a building that grew or shrank. A function of
        # line counts only, so identical in a plain and an encrypted build.
        "baselineHeight": _baseline_height(record),
        "became": list(record.became),
        # Third layer: blast radius, repairs, debt, abstractness, trade, codes.
        "impact": record.impact,
        "impactFolders": record.impact_folders,
        "fixCommits": record.fix_commits,
        "revertCommits": record.revert_commits,
        "fixRatio": record.fix_ratio,
        # The other half of the fire record: commits that took the change back.
        "revertRatio": record.revert_ratio,
        "bugprone": record.is_bugprone,
        "debt": record.debt_markers if is_code_file(record) else 0,
        "classes": record.class_count,
        "abstractClasses": record.abstract_count,
        "packages": [strings.add(p) for p in record.packages],
        "codeViolations": [strings.add(v) for v in record.code_violations],
        # The deeper signals (health.py, architecture.py, clones.py).
        "isDefect": record.is_defect,
        # Old, imported by nobody, covered by no test, and not a way in.
        "zombie": record.zombie,
        "trend": record.trend,
        "risingHotspot": record.is_rising_hotspot,
        "isHub": record.is_hub,
        "importDepth": record.import_depth,
        # Comment text goes through the string table: a locked city shows the
        # count and the line, never what the comment said.
        "debtMarkers": [[line, marker, strings.add(text) if text else -1] for line, marker, text in record.debt],
        # Partners are building ids, so an encrypted city leaks no path.
        "cloneOf": [[order[o], ratio] for o, ratio in record.clone_of if o in order],
        "hiddenCoupling": [[order[o], count] for o, count in record.hidden_coupling if o in order],
        "height": round(record.height, 2),
        "footprint": round(record.footprint, 2),
        "plate": round(record.logical_loc / len(record.floors), 1) if record.floors else None,
        "detail": f"f/{index}.json",
        "source": _source_pointer(index, record, meta),
    }


def _build_index(
    analysis: RepoAnalysis,
    building_index: dict[str, int],
    district_order: dict[str, int],
    strings: StringTable,
    ext_strings: StringTable,
    top_churn: frozenset[str],
    age_known: bool = True,
) -> list[list]:
    """Build ``index.json``: one compact row per building, for whole-repo
    filtering/counting without fetching every district chunk (the viewer only
    keeps camera-resident chunks loaded; see ``DistrictStreamer``).

    Name and language go through the encrypted string table, same as building
    records -- a locked city withholds them until unlock. Extension goes
    through its own always-plaintext table, deliberately separate, so
    ``ext:py`` style filtering works even while locked: an extension is not a
    filename and does not leak one.
    """
    rows = []
    for record in analysis.files:
        index = building_index.get(record.rel)
        if index is None:
            continue
        flags = 0
        if record.is_test:
            flags |= FLAG_IS_TEST
        if record.is_doc:
            flags |= FLAG_IS_DOC
        if record.is_binary:
            flags |= FLAG_IS_BINARY
        if record.is_ruin:
            flags |= FLAG_IS_RUIN
        if record.rows is not None:
            flags |= FLAG_IS_DATA
        if record.rel in top_churn:
            flags |= FLAG_TOP_CHURN
        if record.is_new:
            flags |= FLAG_IS_NEW
        if record.downtown:
            flags |= FLAG_IS_DOWNTOWN
        if record.sole_tenant:
            flags |= FLAG_SOLE_TENANT
        if record.is_hotspot:
            flags |= FLAG_HOTSPOT
        if record.is_oversized:
            flags |= FLAG_OVERSIZED
        if record.is_orphan:
            flags |= FLAG_ORPHAN
        if record.cycle_id:
            flags |= FLAG_CYCLE
        if record.knowledge_risk:
            flags |= FLAG_KNOWLEDGE
        if record.is_violation:
            flags |= FLAG_VIOLATION
        if record.is_untested:
            flags |= FLAG_UNTESTED
        if record.untested_risk:
            flags |= FLAG_UNTESTED_RISK
        if record.owner_drift:
            flags |= FLAG_DRIFT
        if record.delta == "added":
            flags |= FLAG_ADDED
        elif record.delta == "grown":
            flags |= FLAG_GROWN
        elif record.delta == "shrunk":
            flags |= FLAG_SHRUNK
        if record.is_braced:
            flags |= FLAG_BRACED
        if record.is_unowned:
            flags |= FLAG_UNOWNED
        if record.is_bugprone:
            flags |= FLAG_BUGPRONE
        if record.debt_markers and is_code_file(record):
            flags |= FLAG_DEBT
        if record.code_violations:
            flags |= FLAG_CODES
        if record.is_defect:
            flags |= FLAG_DEFECT
        if record.is_rising_hotspot:
            flags |= FLAG_RISING
        if record.is_hub:
            flags |= FLAG_HUB
        if record.is_clone:
            flags |= FLAG_CLONE
        if record.is_hidden_coupling:
            flags |= FLAG_HIDDEN_COUPLING
        flags2 = 0
        if record.zombie:
            flags2 |= FLAG2_ZOMBIE
        if record.revert_ratio >= REVERT_HEAVY_RATIO and record.commits >= REVERT_HEAVY_MIN_COMMITS:
            flags2 |= FLAG2_REVERT_HEAVY
        if len(record.floors) == 1 and record.logical_loc > 0:
            flags2 |= FLAG2_SOLE_FLOOR
        rows.append(
            [
                index,
                district_order[record.district],
                record.archetype,
                strings.add(record.language),
                ext_strings.add(_ext_for(record.rel)),
                strings.add(record.name),
                flags,
                record.logical_loc,
                _age_published(record, age_known)[0],
                round(record.heat, 4),
                strings.add(record.rel),
                strings.add(record.primary_author) if record.primary_author else -1,
                record.max_complexity,
                record.import_in_degree,
                len(record.imports_resolved),
                record.loc_delta,
                record.impact,
                record.fix_commits,
                record.trend,
                record.debt_markers if is_code_file(record) else 0,
                record.import_depth,
                # Documentation, the shape of ownership and the size of the
                # circle that can change this file.
                round(record.doc_ratio, 4),
                round(record.ownership_share, 3),
                round(record.ownership_gini, 4),
                record.bus_factor,
                record.commits,
                record.churn,
                record.revert_ratio,
                record.file_instability,
                record.cycle_size,
                1 if record.zombie else 0,
                # The file's own top-level floor names, interned as one string:
                # a symbol query reads one cell rather than a second index.
                strings.add("|".join(fl.name for fl in record.floors[:INDEX_FLOOR_LIMIT] if fl.name)),
                flags2,
                # Old AND reached. `-1` is "not measured" (the age lens was
                # off), which is a different fact from `0.0` — "born today and
                # reached by nobody" — and a query must be able to tell them.
                record.age_impact if getattr(record, "age_impact", -1.0) >= 0 else -1.0,
            ]
        )
    rows.sort(key=lambda row: row[0])
    return rows


def _baseline_height(record: FileMetrics) -> float | None:
    if record.delta not in ("grown", "shrunk") or record.is_binary:
        return None
    from .metrics import ARCH_MONUMENT, ARCH_PARK, height_for

    if record.archetype == ARCH_MONUMENT:
        return None
    old = max(0, record.logical_loc - record.loc_delta)
    rows = old if record.rows is not None else None
    height = height_for(record.language, old, rows, False)
    if record.archetype == ARCH_PARK:
        height = max(2.0, height * 0.25)
    return round(height, 2)


def _includes_source(record: FileMetrics) -> bool:
    return not record.is_binary and record.size > 0


def _source_pointer(index: int, record: FileMetrics, meta: dict) -> str:
    """The ``f/<id>.src`` this building advertises, or ``""`` when it has none.

    ``meta.sourceMode`` is the build's own account of whether it wrote source at
    all, so the pointer reads it instead of the record alone: what the emitter
    writes is the truth about the city, and a record naming a payload the build
    withheld is a pointer to a file that is not there -- ``viewer/js/interior.js``
    fetches whatever this names, once per interior entered, so every interior of
    a ``--no-source`` city was a 404.

    ``""`` is the value this key already carries for a binary or zero-byte file,
    and the viewer reads it as "no source here" (``loader.js::source`` returns
    without a request) rather than as a path.
    """
    if meta["sourceMode"] != "full" or not _includes_source(record):
        return ""
    return f"f/{index}.src"


def _floor_payload(record: FileMetrics, strings: StringTable) -> tuple[dict, bytes]:
    """Build ``f/<id>.json`` plus the raw ``f/<id>.src`` bytes.

    Floors carry byte offsets into the source blob rather than escaped text, so
    the viewer can slice exactly what the parser saw without JSON escaping a
    10 MB HTML corpus.
    """
    if record.is_binary:
        # The path is interned, not written literally: a locked city must not
        # leak a filename through the floor detail file.
        payload = {
            "id": None,
            "path": strings.add(record.rel),
            "language": strings.add(record.language),
            "binary": True,
            "bytes": record.size,
            "srcBytes": 0,
            "floors": [],
        }
        if record.is_symlink:
            # A path behind a link has no source of its own, so this is how a
            # reader tells one building from another with no floors.  It is
            # here, beside the interned path and inside `f/<id>.json`, because
            # that file is in `--encrypt`'s scope and `manifest.flags.notes` --
            # which is plaintext in every build -- cannot name the link (IMP-001).
            # `viewer/js/detail.js::renderBuilding` reads it; nothing else does.
            payload["symlink"] = True
        return payload, b""

    try:
        source = parse_pkg.read_text(record.abspath)
    except OSError:
        source = ""

    # A notebook's useful source is its cell source, not the ipynb JSON wrapper
    # (which is mostly base64 image output).  Concatenate the cells so the
    # floors' offsets point at readable code.
    if record.language == "notebook":
        return _notebook_payload(record, strings, source)

    blob = source.encode("utf-8", errors="replace")

    # Offsets are computed over the encoded blob so multi-byte characters in
    # docstrings do not shift a floor's slice.  ``offsets[0]`` is the start of
    # line 1, so line N starts at ``offsets[N - 1]``.  A floor's span is
    # INCLUSIVE ``[line, end_line]`` (see ``Floor``), so the slice ends at the
    # start of the line AFTER ``end_line`` -- which is ``offsets[end_line]``.
    offsets = _line_offsets(blob)
    last = len(offsets) - 1
    floors = []
    # `health.floor_risks` is hottest-first, not source order, and is keyed by
    # the floor's own name. The name is raw repository text, so it is matched
    # here and never written: the reader gets `strings.add`, which is what keeps
    # a definition name out of a locked city's `city.json`.
    risks: dict[str, dict] = {}
    for risk in getattr(record, "floor_risks", ()) or ():
        risks.setdefault(risk.get("name") or "", risk)
    for floor in record.floors:
        start_line = max(1, min(floor.line or 1, last + 1))
        # Inclusive means a one-line floor is a legal span, so the floor here is
        # ``start_line`` and not ``start_line + 1``: clamping to two lines would
        # read one line past every single-line definition.
        end_line = max(start_line, floor.end_line or start_line)
        start = offsets[start_line - 1]
        end = offsets[min(end_line, last)]
        risk = risks.get(floor.name or "", {})
        floors.append(
            {
                "name": strings.add(floor.name),
                "kind": floor.kind,
                "doc": strings.add(floor.doc) if floor.doc else -1,
                "line": floor.line,
                "endLine": floor.end_line,
                "loc": floor.loc,
                "depth": floor.depth,
                "complexity": floor.complexity,
                "isEntrypoint": floor.is_entrypoint,
                # Which floor is on fire, as opposed to which file is.
                "debtMarkers": int(risk.get("debtMarkers") or 0),
                # `-1` is "not measured", never "never changed".
                "churn": int(risk.get("churn", -1)),
                "srcOffset": start,
                "srcLength": max(0, end - start),
            }
        )

    payload = {
        "id": None,
        "path": strings.add(record.rel),
        "language": strings.add(record.language),
        "loc": record.logical_loc,
        "binary": False,
        "srcBytes": len(blob),
        "floors": floors,
        # How many definitions `FLOOR_RISK_LIMIT` dropped, so a list of five
        # floors cannot read as a complete account of a forty-floor file.
        "floorRisksTruncated": int(getattr(record, "floor_risks_truncated", 0) or 0),
        "ageImpact": record.age_impact if getattr(record, "age_impact", -1.0) >= 0 else -1.0,
    }
    return payload, blob


def _notebook_payload(record: FileMetrics, strings: StringTable, source: str) -> tuple[dict, bytes]:
    """Cell source, not the ipynb wrapper, is what a notebook's interior shows."""
    import json as _jsonlib

    try:
        doc = _jsonlib.loads(source)
    except ValueError:
        doc = {}
    cells = doc.get("cells") if isinstance(doc, dict) else None
    if not isinstance(cells, list):
        cells = []
        for sheet in (doc.get("worksheets") if isinstance(doc, dict) else None) or []:
            if isinstance(sheet, dict):
                cells.extend(sheet.get("cells") or [])

    blob = bytearray()
    floors = []
    for cell in cells:
        if not isinstance(cell, dict):
            continue
        kind = cell.get("cell_type")
        raw = cell.get("source") or cell.get("input") or ""
        if isinstance(raw, list):
            raw = "".join(str(p) for p in raw)
        text = str(raw)
        if not text.strip():
            continue
        encoded = text.encode("utf-8", errors="replace")
        start = len(blob)
        blob += encoded
        if not text.endswith("\n"):
            blob += b"\n"
        first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
        floors.append(
            {
                "name": strings.add(_trim(first, 80) or ("cell" if kind == "code" else "note")),
                "kind": "cell" if kind == "code" else "heading",
                "doc": strings.add(_trim(first)) if first else -1,
                "line": 0,
                "endLine": 0,
                "loc": len(encoded),
                "depth": 0,
                "srcOffset": start,
                "srcLength": len(encoded),
            }
        )

    payload = {
        "id": None,
        "path": strings.add(record.rel),
        "language": strings.add(record.language),
        "loc": record.logical_loc,
        "binary": False,
        "srcBytes": len(blob),
        "floors": floors,
    }
    return payload, bytes(blob)


def _trim(text: str, limit: int = 160) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "\u2026"


def _line_offsets(blob: bytes) -> list[int]:
    """Byte offset of each line start, found at C speed."""
    offsets = [0]
    position = blob.find(b"\n")
    while position != -1:
        offsets.append(position + 1)
        position = blob.find(b"\n", position + 1)
    return offsets


# --------------------------------------------------------------------------
# Top-level emit
# --------------------------------------------------------------------------


def emit_city(
    analysis: RepoAnalysis,
    out_dir: str,
    options: EmitOptions | None = None,
    layout: CityLayout | None = None,
    progress=None,
) -> EmitResult:
    _emit_started = time.perf_counter()
    options = options or EmitOptions()
    layout = layout or build_layout(analysis)
    strings = StringTable()
    result = EmitResult(out_dir=out_dir, strings=strings, encrypted=options.encrypt)

    crypto_meta = None
    encryptor = None
    if options.encrypt:
        from . import crypto

        if not options.passphrase:
            raise ValueError("--encrypt requires a passphrase (ZION_PASSPHRASE or prompt)")
        crypto_meta, encryptor = crypto.prepare(options.passphrase)

    # ---- change since the baseline ----
    #
    # Measured before anything is written: the delta rides in the manifest,
    # the chunks and the index, and the previous summary in `out_dir` is only
    # replaced once this build has used it.
    from . import history

    summary_key, keying = history.key_function(options.passphrase if options.encrypt else None)
    current_summary = history.summarize(analysis, summary_key, keying)
    baseline = options.baseline
    if baseline is None and options.track_history:
        baseline = history.previous_baseline(out_dir, current_summary)
    analysis.delta = history.apply_delta(analysis, baseline, summary_key)
    analysis.flags.delta = bool(analysis.delta)
    # Totals across builds (counts only, never a path): City Hall's census.
    census = history.census(out_dir, current_summary) if options.track_history else []
    # `apply_delta` drained the faults before the census ran, so a corrupt
    # census.json would otherwise be reported in the NEXT build. This is the
    # same-build report.
    history.drain_faults(analysis)
    analysis.census = census
    # Kept for the per-folder grades, which are recomputed at the baseline.
    analysis.baseline_summary = baseline
    analysis.baseline_key = summary_key

    manifest = build_manifest(analysis, layout, strings, options, crypto_meta)

    # ---- district chunks ----
    by_district: dict[str, list[FileMetrics]] = {}
    for record in analysis.files:
        by_district.setdefault(record.district, []).append(record)

    district_order = _district_ids(analysis, layout)
    # Placement is computed by layout, so carry it into the chunk records: the
    # viewer positions instances from the chunk, not from the manifest.
    placement = {
        b.rel: b for district in layout.districts for b in district.buildings
    }
    building_index = _building_order(analysis, layout)

    bytes_written = 0
    source_bytes = 0

    top_churn = _top_decile_churn(analysis.files) if analysis.flags.churn else frozenset()

    for key, members in by_district.items():
        # Total, and loud: an unlaid folder is a layout/analysis disagreement,
        # and a default of 0 here overwrote a whole district's chunk file with
        # another's. `_district_ids` raised at build_manifest above; this is the
        # same edge read as a plain lookup so a direct caller cannot slip past
        # it either.
        district_id = district_order[key]
        records = [
            _building_record(
                building_index[m.rel], m, strings, district_id, manifest["meta"],
                placement.get(m.rel), top_churn, building_index,
                age_known=analysis.flags.age,
            )
            for m in sorted(members, key=lambda f: f.rel)
        ]
        payload = _json({"district": district_id, "buildings": records})
        bytes_written += _write(os.path.join(out_dir, f"d/{district_id:04d}.json"), payload)
        if progress:
            progress(f"district {district_id:04d} {key}")

    # ---- co-change pairs ----
    #
    # Coupling pairs are computed once, over every commit (gitmeta.py), regardless
    # of the bulk-commit exclusion rule's effect on any single file. Only emit
    # them when the degeneration rule says they mean something, and only for
    # pairs where both ends survived into the city (a coupled file that was
    # walked out by .gitignore or noise-exclusion has no building to name here).
    #
    # This used to also draw an arc between every pair directly on the map
    # ("skybridges"). At any real resident-building count that read as an
    # unlabelled tangle with no way to tell one pair from another -- exactly
    # the kind of decoration the legend rule says nothing here may be. It was
    # removed; the data stays, surfaced instead as a named, clickable list
    # ("Changes together with") in a building's detail report
    # (viewer/js/detail.js), where a specific pair can actually be read.
    measured_caps: list[dict] = []
    if analysis.flags.coupling and analysis.git is not None:
        pairs = sorted(analysis.git.coupling.items(), key=lambda kv: -kv[1])
        bridges = []
        for (path_a, path_b), count in pairs:
            id_a = building_index.get(path_a)
            id_b = building_index.get(path_b)
            if id_a is None or id_b is None:
                continue
            bridges.append([id_a, id_b, count])
            if len(bridges) >= MAX_BRIDGES:
                break
        # The cap ranks by shared commits, so what it keeps is the strongest
        # pairs and what it drops is the weakest -- but only pairs that are
        # *in* the count: the loop above stops the moment the list is full, so
        # the tail is counted here rather than inside it.
        eligible = sum(1 for path_a, path_b in analysis.git.coupling
                       if path_a in building_index and path_b in building_index)
        if eligible > len(bridges):
            measured_caps.append(_cap(
                "bridges", "Files that change together", len(bridges), eligible - len(bridges),
                f"Co-change pairs are ranked by the commits two files shared and cut to the "
                f"strongest {MAX_BRIDGES:,}. The tail is measured, not written: a building "
                "absent from a pair list is not a building that never changes with anything. "
                "Pairs whose other end was walked out of the city are not counted here at all.",
            ))
        bytes_written += _write(os.path.join(out_dir, "bridges.json"), _json(bridges))

    # ---- import edges ----
    #
    # Drawn only for the selected building (viewer/js/parts/structure.js), so
    # the whole list is shipped once and never rendered at once.
    if analysis.flags.imports:
        violating = {(f.rel, t) for f in analysis.files for t in f.import_violations}
        edges = []
        for record in analysis.files:
            src = building_index.get(record.rel)
            if src is None:
                continue
            for target in record.imports_resolved:
                dst = building_index.get(target)
                if dst is None:
                    continue
                edges.append([src, dst, 1 if (record.rel, target) in violating else 0])
        edges.sort()
        kept_edges = edges[:MAX_IMPORT_EDGES]
        # This cap is NOT ranked: `edges.sort()` is what the file is written in,
        # and it orders by source building id, which is district layout order
        # and then path. So the cut keeps whole districts' import traffic and
        # discards the rest -- the first folders in the city, not the busiest
        # files in it. That is worth saying out loud, because a reader who
        # assumes the kept edges are the important ones will misread a missing
        # line as an unresolved import.
        if len(edges) > len(kept_edges):
            measured_caps.append(_cap(
                "imports", "Import edges between buildings", len(kept_edges), len(edges) - len(kept_edges),
                f"Import edges are sorted by source building id -- district order, then path -- "
                f"and then cut to {MAX_IMPORT_EDGES:,}, so the cap keeps the alphabetically-first "
                "sources rather than the most important edges: a file late in the city order can "
                "lose its imports entirely. The list is deduplicated and complete per source up "
                "to the cut; beyond the cut, nothing is written.",
            ))
        bytes_written += _write(os.path.join(out_dir, "imports.json"), _json(kept_edges))

    # ---- whole-repo facet index ----
    ext_strings = StringTable()
    index_rows = _build_index(
        analysis, building_index, district_order, strings, ext_strings, top_churn,
        age_known=analysis.flags.age,
    )
    bytes_written += _write(os.path.join(out_dir, "index.json"), _json(index_rows))
    # Always plaintext, regardless of --encrypt: an extension is not a
    # filename, so withholding it behind the vault would disable ext: filters
    # in a locked city for no privacy gained.
    bytes_written += _write_owner_only(os.path.join(out_dir, "ext.bin"), ext_strings.to_bytes())

    # ---- floor detail ----
    #
    # Payloads are queued rather than written immediately, so encryption can run
    # across processes in one batch. The pure-Python cipher manages ~0.44 MB/s,
    # and interiors carry full source, so a 12 MB corpus would otherwise cost
    # half a minute of single-threaded work.
    import time as _time

    writes: list[tuple[str, bytes, bool, str]] = []
    source_bytes = 0

    for record in analysis.files:
        index = building_index[record.rel]
        payload, blob = _floor_payload(record, strings)
        payload["id"] = index
        writes.append((f"f/{index}.json", _json(payload), True, f"f/{index}.json"))

        if blob and options.include_source:
            source_bytes += len(blob)
            writes.append((f"f/{index}.src", blob, True, f"f/{index}.src"))
        elif not blob and options.include_source:
            # Emit an empty source file so the viewer's fetch path is uniform.
            # For a genuinely sourceless file, never for a withheld build: under
            # `--no-source` this writes nothing at all, which is what
            # `meta.sourceMode` reports and what `_source_pointer` reads, so no
            # record in such a city names an `f/<id>.src`.
            writes.append((f"f/{index}.src", b"", True, f"f/{index}.src"))

    strings_plain = strings.to_bytes()
    writes.append(("strings.bin", strings_plain, True, "strings.bin"))

    crypto_seconds = 0.0
    if encryptor is not None:
        started = _time.time()
        jobs = [(record_id, data) for _, data, needs, record_id in writes if needs]
        encrypted = encryptor.encrypt_many(jobs)
        iterator = iter(encrypted)
        writes = [
            (path, next(iterator) if needs else data, needs, record_id)
            for path, data, needs, record_id in writes
        ]
        crypto_seconds = _time.time() - started

    for path, data, _needs, _record_id in writes:
        if path == "strings.bin":
            bytes_written += _write_owner_only(os.path.join(out_dir, path), data)
        else:
            bytes_written += _write(os.path.join(out_dir, path), data)

    # ---- finish the manifest: measured caps + finished string table ----
    #
    # `measured_caps` is patched in only here (`build_manifest(..., measured_caps)`
    # would recompute the whole manifest for two rows): the two caps the emitter
    # measures (bridges, imports) are the two it applies while writing, so they
    # cannot be known at the first call, and everything else in the dict is
    # already final -- districts, legend, orientation, stats and the interned
    # names the chunks/index/floors point at were all settled by the one call
    # above, which is also what put those names first in the string table.
    # Patching therefore touches exactly the two id-sensitive fields the second
    # call used to rebuild: `caps` (via the same `_caps` the first call ran, so
    # ordering and validation are identical) and `stringTable`'s counts (read
    # off the finished table, as the second call read them). `meta.generated`
    # and `stages` keep the first call's snapshot: `generated` is a build stamp
    # either way, and no stage is recorded during emit, so the snapshot cannot
    # have gone stale between the two calls. The dict is returned by reference
    # in `EmitResult.manifest` and serialised below; nothing read it between
    # the first call and here except `manifest["meta"]` for `_source_pointer`,
    # which the patch does not touch.
    manifest["caps"] = _caps(analysis, measured_caps)
    manifest["stringTable"] = {
        "count": len(strings),
        "bytes": strings.byte_size(),
        "encrypted": bool(options.encrypt),
    }
    bytes_written += _write(os.path.join(out_dir, "city.json"), _json(manifest))
    if options.track_history:
        bytes_written += history.write_summaries(out_dir, current_summary)
        bytes_written += history.write_census(out_dir, current_summary, census)

    bytes_written += install_viewer(out_dir)

    if options.single_file:
        single, note = build_single_file(out_dir, manifest, result)
        result.single_file_path = single
        result.single_file_note = note

    result.manifest = manifest
    result.bytes_written = bytes_written
    result.source_bytes = source_bytes
    result.encryption_seconds = crypto_seconds
    # The whole build, including emit. This is NOT written back into the shared
    # stage clock on purpose: the clock holds stages that finish before the
    # manifest is written, so `manifest["stages"]` can never carry an `emit`
    # figure that is really "elapsed into emit". `result.stages` is the one
    # place the whole build is accounted for.
    result.stages = history.stage_seconds()
    result.stages["emit"] = round(time.perf_counter() - _emit_started, 4)
    return result


# --------------------------------------------------------------------------
# Single-file build
# --------------------------------------------------------------------------

# Above this, inlining stops being sensible: base64 adds a third on top of the
# payload, and the browser must parse the whole document before the first frame.
SINGLE_FILE_MAX_BYTES = 32 * 1024 * 1024
SINGLE_FILE_MAX_BUILDINGS = 5000


def _rewrite_module_specifiers(source: str, rel_dir: str = "") -> str:
    """Point relative viewer imports at import-map keys.

    Inlined modules have no URL to resolve `./loader.js` against, so each
    module is registered under a bare `zion/<path>` key instead. `rel_dir` is
    the module's own directory inside `js/`, so a nested module's `../` still
    resolves to the right key rather than to whichever file happens to share
    its basename.
    """
    import re

    def key_for(specifier: str) -> str:
        parts: list[str] = []
        for piece in f"{rel_dir}/{specifier}".split("/"):
            if piece in ("", "."):
                continue
            if piece == "..":
                if parts:
                    parts.pop()
                continue
            parts.append(piece)
        return "zion/" + "/".join(parts)[:-3]  # drop the ".js"

    def replace(match: re.Match) -> str:
        prefix, specifier, suffix = match.group(1), match.group(2), match.group(3)
        if specifier.startswith("."):
            return f"{prefix}{key_for(specifier)}{suffix}"
        return match.group(0)

    return re.sub(
        r"(from\s+['\"])([^'\"]+)(['\"])",
        replace,
        source,
    )


def _data_url(source: bytes, mime: str = "text/javascript") -> str:
    import base64

    return f"data:{mime};base64," + base64.b64encode(source).decode("ascii")


def build_single_file(out_dir: str, manifest: dict, result: "EmitResult") -> tuple[str | None, str]:
    """Inline the viewer and the whole city into one `city.html`.

    Returns (path, reason). `path` is None when the city is too large to inline,
    because the two requirements -- opens by double-click, survives 50k files --
    genuinely cannot both hold: streaming needs fetch(), and file:// has no
    origin to fetch from.
    """
    import base64

    buildings = manifest["meta"]["buildingCount"]
    payload_paths: list[str] = ["city.json", "strings.bin"]
    for extra in ("index.json", "ext.bin", "bridges.json", "imports.json"):
        if os.path.exists(os.path.join(out_dir, extra)):
            payload_paths.append(extra)
    for subdir in ("d", "f"):
        directory = os.path.join(out_dir, subdir)
        if not os.path.isdir(directory):
            continue
        payload_paths.extend(
            f"{subdir}/{name}" for name in sorted(os.listdir(directory))
        )

    total = sum(os.path.getsize(os.path.join(out_dir, p)) for p in payload_paths)
    if buildings > SINGLE_FILE_MAX_BUILDINGS:
        return None, (
            f"{buildings:,} buildings exceeds the {SINGLE_FILE_MAX_BUILDINGS:,}-building "
            "limit for a single file; a single HTML document cannot stream, and inlining "
            "this city would mean parsing tens of megabytes before the first frame."
        )
    if total > SINGLE_FILE_MAX_BYTES:
        return None, (
            f"the city payload is {total / 1e6:.1f} MB, above the "
            f"{SINGLE_FILE_MAX_BYTES / 1e6:.0f} MB single-file limit (base64 inflates it "
            "by a further third)."
        )

    # Viewer modules, rewritten and registered under import-map keys. Walked as
    # a tree so `js/parts/*.js` is inlined under `zion/parts/*`, matching the
    # keys `_rewrite_module_specifiers` produces for nested imports.
    modules: dict[str, str] = {}
    js_root = os.path.join(out_dir, "js")
    for root, _dirs, files in os.walk(js_root):
        for name in sorted(files):
            if not name.endswith(".js"):
                continue
            path = os.path.join(root, name)
            rel = os.path.relpath(path, js_root)[:-3].replace(os.sep, "/")
            source = open(path, encoding="utf-8").read()
            modules[f"zion/{rel}"] = _data_url(
                _rewrite_module_specifiers(source, os.path.dirname(rel)).encode("utf-8")
            )

    three_path = os.path.join(out_dir, "vendor", "three.module.js")
    if os.path.exists(three_path):
        modules["three"] = _data_url(open(three_path, "rb").read())

    payload = {
        path: base64.b64encode(open(os.path.join(out_dir, path), "rb").read()).decode("ascii")
        for path in payload_paths
    }

    html = open(os.path.join(out_dir, "index.html"), encoding="utf-8").read()
    import json as _jsonlib

    importmap = '<script type="importmap">' + _jsonlib.dumps({"imports": modules}) + "</script>"
    # Replace the existing import map, and swap the external module for an
    # inline import of the inlined entry point.
    html = html.replace(
        '<script type="importmap">',
        "<!--ZION_IMPORTMAP-->",
        1,
    )
    start = html.find("<!--ZION_IMPORTMAP-->")
    end = html.find("</script>", start)
    html = html[:start] + importmap + html[end + len("</script>") :]
    # The entry point is a dynamic import so that module-graph failures are
    # reportable; the single-file build only has to repoint the specifier.
    html = html.replace("import('./js/main.js')", "import('zion/main')")
    html = html.replace(
        "<script type=\"module\">",
        "<script>window.__ZION_PAYLOAD__ = " + _jsonlib.dumps(payload) + ";</script>\n"
        '<script type="module">',
        1,
    )
    # The inlined build has no CSS file to fetch.
    css_path = os.path.join(out_dir, "css", "hud.css")
    if os.path.exists(css_path):
        css = open(css_path, encoding="utf-8").read()
        html = html.replace(
            '<link rel="stylesheet" href="./css/hud.css">',
            "<style>\n" + css + "\n</style>",
        )

    target = os.path.join(out_dir, "city.html")
    os.makedirs(os.path.dirname(target) or out_dir, exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(html)
    size = os.path.getsize(target)
    return target, f"inlined {len(payload)} payload files ({total / 1e6:.1f} MB raw) into {size / 1e6:.1f} MB"
