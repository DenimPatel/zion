"""Dependency structure between the parts of a repository.

`metrics._finalize_downtown` resolves every file's imports to other files, and
`health.py` looks for cycles in them. That answers "is this file tangled?". An
architect's next question is about the *parts*: which folder depends on which,
which boundaries are crossed against the grain, and how stable each folder is.

Everything here works on the leaf districts `layout.build_layout` assigns, so
it runs once the layout exists (it is called at the end of `build_layout`) and
is idempotent: a second layout pass recomputes it from scratch.

Signals, each relative to the repository itself:

- **Afferent / efferent coupling** per folder (Robert C. Martin's Ca and Ce):
  how many files outside import something inside, and how many files inside
  import something outside. **Instability** is ``Ce / (Ca + Ce)``: 0 is a
  foundation everything leans on, 1 is a leaf nothing depends on.
- **The dependency matrix**: file-level import edges summed per folder pair.
- **Layering violations**: an import that points the wrong way. With a rules
  file (``.zion/rules.json`` or ``zion.rules.json`` in the analyzed repo, read
  only) the rule is the file's; without one it is "against the majority
  direction between two folders" -- a folder pair that imports both ways is
  a folder-level cycle, and the thinner direction is the edge to break.
- **Cross-folder co-change**: co-change pairs whose ends live in different
  folders, summed per folder pair. Hidden coupling, at the scale of parts.
- **Hidden coupling**, file by file: two files in different folders that keep
  changing together although neither imports the other. The dependency is
  real -- a shared format, a protocol, a copy -- but the code does not say so.
- **Coordination cost** (Conway): per folder, how many people worked in it
  over the last three months, how much of its work also had to touch another
  folder in the same commit, and whether anyone leads it. Many recent authors
  and no expert above 40% is "many cooks": the folder has no owner in practice.
- **Abstractness and distance from the main sequence** (Martin's A and D):
  ``A`` is the share of a folder's type definitions that are abstract, and
  ``D = |A + I - 1|``. A stable, concrete folder (low A, low I) is the "zone
  of pain": everything leans on it and nothing in it bends. An abstract folder
  nothing depends on (high A, high I) is the "zone of uselessness".

- **Abstractness and the main sequence**: the share of a folder's classes that
  are abstract (ABCs, Protocols, interfaces, traits). With instability it
  places the folder against Martin's main sequence ``A + I = 1``; the distance
  ``D = |A + I - 1|`` is small for a healthy folder. Far off it, a concrete
  folder everything leans on is in the *zone of pain* (hard to change, and
  every change ripples), an abstract folder nothing uses in the *zone of
  uselessness*.
- **Building codes**: declared limits per file (size, fan-out, fan-in, the
  branchiest function, floors, debt markers), read from the same rules file.
  They need no import data and are checked whether or not imports resolved.

The rules file format::

    {
      "layers": ["web", "app", ["domain", "model"], "infra"],
      "forbid": [["domain", "web"], {"from": "lib/**", "to": "app/**"}],
      "codes": {"max_loc": 800, "max_fanout": 20}
    }

``codes`` is either one object (the whole repository) or a list of them, each
with an optional ``paths`` (a pattern or list of patterns); a later entry that
matches a file overrides an earlier one, limit by limit.

``layers`` is ordered top to bottom: a file may import its own layer or any
layer below it, never one above. Each entry is a path prefix, a glob, or a list
of them. ``forbid`` lists (from, to) pairs that must never be imported, in
either list or object form.

A third object, ``architecture``, overrides the bars this module invented. The
bars below are the analyzer's defaults; a repository that knows better says so
in the same file the layering lives in, and its numbers win::

    {
      "architecture": {
        "zone.min_distance": 0.4,
        "zone.min_classes": 3,
        "zone.min_coupling": 5,
        "teams.recent_months": 6,
        "teams.many_cooks_authors": 3,
        "teams.many_cooks_top_share": 0.5,
        "clones.min_run_lines": 20,
        "clones.share_ratio": 0.4
      }
    }

Anything unrecognized or non-numeric is ignored, and a note says which
overrides were in force, so a reader is never told a number the repository did
not choose.

Two populations
---------------

``ca``/``ce`` count *design* dependants: tests, vendored blobs and package
re-exports are not dependencies of the design, so none of them appears in
either number. A folder whose only neighbours are tests, prose or vendored code
therefore reads ``ca = ce = 0``, has no instability, and can never satisfy the
zone gate -- thirteen of this repository's nineteen districts, among them
``tests``, ``viewer/css``, ``docs`` and ``vendor``. The zone rule would then be
silent about most of the city, which is the same as saying those folders are
fine.

So each district is placed in one population or the other, and the district
records which. ``reach_in``/``reach_out`` count every non-vendored file --
tests and documents included -- and a district with no design edge either way is
placed on the wider one, with ``instability_population`` saying ``"reach"``
rather than ``"design"``, because ``I = 0.0`` for a folder nothing in the
design depends on is a statement about the reach population and not about the
design. A district with no import in *either* population is not healthy, it is
unmeasured: ``distance`` stays ``None``, ``unplaced`` names the missing axis,
and ``flags.notes`` lists the folders, so an absence is a stated finding rather
than a comfortable silence.

What this module says out loud
------------------------------

``flags.notes`` is where a finding a reader cannot see in a number goes: the
folders no population could measure, the folders placed on the wider one, the
owning rules the repository overrode, the twin bar with the best run the clone
pass reached, and the files whose red flag has nothing beneath it. A risk a
reader can act on progressively has a ladder -- the yellow flag first, the red
one on top of it -- and a red flag that can appear on its own is a red flag the
reader has to take or leave.

**A note carries no path and no name.** ``flags.notes`` is a plaintext list in
``city.json``, and CLAUDE.md's invariant is that nothing about the repository
reaches ``city.json`` in plaintext under ``--encrypt`` -- so a note that named
a file would leak it out of a locked city, and the string table exists
precisely so names can be withheld. Every note below therefore states the
count, the reason and the bar, and the names live beside it as data on this
module's own fields, which ``emit.py`` interns. ``tests/test_architecture.py``
holds the line: a note in a locked build must not contain a path, and a test
here builds an encrypted city and reads every file in it.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
from dataclasses import dataclass, field

from .clones import WINDOW as CLONE_WINDOW
from .health import is_vendored
from .walk import crosses_symlink

RULES_FILES = (".zion/rules.json", "zion.rules.json")
# The co-change between folders that is worth naming: the strongest few pairs.
MAX_DISTRICT_COUPLING = 12
#
# Every cap in this module records what it cost, under a field named after the
# cap id with `_dropped` for the count it discarded and `_qualifying` for the
# size of the population it was cut from:
#
#   `district_coupling` -> district_coupling_dropped / district_coupling_qualifying
#   `hidden_pairs`      -> hidden_pairs_dropped / hidden_pairs_qualifying / hidden_pairs_capped
#   `hidden_per_file`   -> hidden_per_file  (a per-file {kept, dropped} map)
#
# All three are `int` because all three populations are materialised in full
# before they are cut -- a slice of a list that was built is a list whose length
# is known, and re-measuring the population to find out how long it was is the
# kind of second pass this module does not do. What is NOT knowable anywhere
# here is stated as a note instead of a number: `hidden_pairs` is drawn from
# `git.coupling`, so when `gitmeta.coupling_capped` is set its own population
# was already short of pairs and the count below is the tail of a tail.
# Main sequence: how far off A + I = 1 a folder must sit to be in a zone, and
# how much there must be to judge -- two classes and three coupled files. Half
# the sequence is Martin's own cut, the other two are the floor below which a
# folder is too thin to call: one class is a class, and two coupled files are a
# conversation, not a dependency structure.
ZONE_DISTANCE = 0.5
ZONE_MIN_CLASSES = 2
ZONE_MIN_COUPLING = 3
# Why a folder is not in a zone, in the order the checks can fail. `""` means
# the district was placed and either sits near the main sequence or is in a
# zone; the rest is the reason it was not placed, and it is the difference
# between a folder that was measured and a folder nobody could measure.
UNPLACED_NO_TYPES = "no types to abstract"
UNPLACED_FEW_TYPES = "too few types to judge abstractness"
UNPLACED_NO_COUPLING = "no import in either direction"
UNPLACED_FEW_COUPLED = "far from the sequence, too little coupled to call it a zone"
UNPLACED_ON_SEQUENCE = "near the main sequence"
# Building codes: limit name -> (what it measures, how the report words it).
CODE_LIMITS = {
    "max_loc": (lambda f: f.logical_loc, "logical lines"),
    "max_fanout": (lambda f: len(f.imports_resolved), "files imported"),
    "max_fanin": (lambda f: f.import_in_degree, "importers"),
    "max_cx": (lambda f: f.brace_complexity or f.max_complexity, "decision points in one definition"),
    "max_floors": (lambda f: len(f.floors), "floors"),
    "max_debt": (lambda f: f.debt_markers, "debt markers"),
}
# File pairs: at least this many shared commits, and together in at least half
# of the quieter file's commits, so two busy files are not paired by chance.
HIDDEN_MIN_COMMITS = 3
HIDDEN_MIN_SHARE = 0.5
MAX_HIDDEN_PAIRS = 200
MAX_HIDDEN_PER_FILE = 8
# A folder needs a few recent authors working across folders to say its
# coordination cost is real.
#
# "Many cooks" is one definition, settled here, and it is two halves measured in
# the same currency over the same window. The crowd is *strictly* more than
# `MANY_COOKS_AUTHORS` distinct people with a commit inside the window: five
# people on a folder is a roster, six is a crowd, and a rule that counted five
# would call a department of five a kitchen nobody runs. The window is
# `RECENT_MONTHS` thirty-day buckets from the repository's own head commit, so
# three is ninety days. The leader is a share of *recency-weighted lines*, not a
# share of people, and it is the leading author **inside the same window**: a
# folder whose owner has not opened it since last year is not owned today, and
# `top_share` (all-time, decayed) is kept beside it for the inspector.
RECENT_MONTHS = 3
MANY_COOKS_AUTHORS = 5
MANY_COOKS_TOP_SHARE = 0.4
# The twin rule, and the sentence each of its numbers was missing.
#
# `clones.py` divides the shared fingerprint count by the whole of the smaller
# file, which is the right denominator for one thing only: a file that was
# copied. Measured here, the best pair in this tree is viewer/js/interior.js
# <-> viewer/js/city.js with 4 shared fingerprints of 96 -- a ratio of 0.042 --
# and its only other bar is 12 shared fingerprints, which is roughly fifty
# lines of identical code, so `finalize_clones` returns zero pairs over 65,735
# logical lines. Two houses with nine matching bricks are then not twins because
# the smaller house has ninety, and the reader is told "no twins" when the truth
# is "no run came near".
#
# So the denominator rule is: the share stays the share of the smaller file --
# it is the description of a real copy and the number the city prints -- and the
# *gate* is the run. A contiguous run of `CLONE_MIN_RUN_LINES` identical lines
# is a twin whatever surrounds it, and so is half the smaller file, which is
# what a copy is. Twelve lines is the run worth a twin link: the fingerprinting
# needs K_LINES + WINDOW - 1 = 9 lines to produce a shared fingerprint at all
# (clones.py, step 3), so twelve is the shortest run that is certain to be seen
# and long enough to carry a fix.
CLONE_MIN_RUN_LINES = 12
CLONE_SHARE_RATIO = 0.5
# How many winnowed fingerprints that run is worth. Winnowing keeps one
# fingerprint in every WINDOW k-grams, so a run of L lines yields about
# L / WINDOW of them and the two are converted in one direction only: never
# claim a run is longer than the fingerprints can prove.
CLONE_RUN_FINGERPRINTS = (CLONE_MIN_RUN_LINES + CLONE_WINDOW - 1) // CLONE_WINDOW
# Z-237 -- documentation that has drifted. The README files read here are the
# same set `emit.README_NAMES` resolves a purpose line against, kept as a
# separate tuple because emit imports this module and the reverse would be a
# cycle; the two lists have to be kept in step by hand.
README_NAMES = ("readme.md", "readme.rst", "readme.txt", "readme")
# Paths a README may name without naming a file in the tree: a contract the
# repository authors (a `.zion/rules.json` is written, not shipped), a manifest
# a package installs, or a build artifact a build produces. Reporting these
# would be reporting every README that tells you how to set the thing up.
DOC_PATH_ALLOWLIST = frozenset({
    ".zion/rules.json", "zion.rules.json", "package.json", "package-lock.json",
    "pyproject.toml", "requirements.txt", "requirements-dev.txt", "setup.py",
    "setup.cfg", "tox.ini", "Makefile", "LICENSE", "LICENSE.md", "CLAUDE.md",
})
DOC_BUILD_PREFIXES = ("out/", "dist/", "build/", "city/", "site/", "target/", "_site/")
# A candidate path: inline code, a markdown link's label or target, or a bare
# token with a slash in it. A bare name like `three.js` is a name, not a path,
# and a URL is somebody else's file, so neither is read as a path here.
DOC_PATH = re.compile(
    r"`([^`\n]+)`"
    r"|\[[^\]\n]*\]\(([^)\n]+)\)"
    r"|(?<![^\s\[(|<])((?:[\w.-]+/){1,6}[\w.-]+)"
)
# A path named in a sentence that denies it is not drift. The window is the
# sentence, not the line, because a denial often follows the name it denies
# ("there is no `viewer/js/cityhall/` module and there never was"), and a
# denial in a *different* sentence from the path is not caught. This is a
# heuristic and it is stated here rather than hidden in a filter: the note says
# "named and not found" for exactly this reason.
DOC_DENIAL = re.compile(
    r"no such|not there|never was|never existed|is not\b|are not\b|does not exist|"
    r"do not exist|did not exist|was removed|were removed|renamed to|instead of",
    re.IGNORECASE,
)
# Z-238 -- the byte story. A file heavier than this share of the repository is
# its own finding, and mass with no lines in it at all is a share of the
# repository that no lines-ranked table can express.
BLOB_HEAVY_SHARE = 0.1
BLOB_UNRANKED_SHARE = 0.1
MAX_BLOBS = 12
# The bars a `.zion/rules.json` `architecture` object may override, and what each
# one is. A rule the analyzer invented is a default the repository is entitled
# to change; the key is the name the user writes in the rules file.
THRESHOLD_DEFAULTS: dict[str, float] = {
    "zone.min_distance": ZONE_DISTANCE,
    "zone.min_classes": ZONE_MIN_CLASSES,
    "zone.min_coupling": ZONE_MIN_COUPLING,
    "teams.recent_months": RECENT_MONTHS,
    "teams.many_cooks_authors": MANY_COOKS_AUTHORS,
    "teams.many_cooks_top_share": MANY_COOKS_TOP_SHARE,
    "clones.min_run_lines": CLONE_MIN_RUN_LINES,
    "clones.share_ratio": CLONE_SHARE_RATIO,
}


def _thresholds(rules_data: dict | None) -> dict[str, float]:
    """The bars above, with the repository's own overrides applied.

    Returns the resolved numbers and, in `_overrides`, which of them the rules
    file actually changed -- the difference between the analyzer's default and
    the repository's answer, which is exactly what a note has to say. A key
    named with the default value is not a change and is not reported as one.
    """
    resolved = dict(THRESHOLD_DEFAULTS)
    declared = (rules_data or {}).get("architecture")
    if not isinstance(declared, dict):
        return resolved
    applied: list[str] = []
    for key, value in declared.items():
        if key not in resolved or isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        number = float(value)
        if number < 0:
            continue
        applied.append(key)
        resolved[key] = number
    resolved["_overrides"] = [
        f"{key} = {resolved[key]:g}" for key in sorted(applied) if resolved[key] != THRESHOLD_DEFAULTS[key]
    ]
    return resolved


def _note(analysis, text: str) -> None:
    """One finding, said once. `build_layout` can run twice on one analysis."""
    if text not in analysis.flags.notes:
        analysis.flags.notes.append(text)


@dataclass
class DistrictDeps:
    ca: int = 0  # files outside that import something here
    ce: int = 0  # files here that import something outside
    instability: float | None = None
    # The same question over the wider population: every non-vendored file, so
    # a folder whose only dependants are tests or documents is visible here
    # even though it is invisible to `ca`/`ce`. See the module docstring.
    reach_in: int = 0
    reach_out: int = 0
    # Which population `instability` was measured over: "design", "reach", or
    # "" when there is no instability at all. The two are different
    # measurements and a district says which one it was placed on.
    instability_population: str = ""
    edges_in: int = 0
    edges_out: int = 0
    violations: int = 0  # violating edges that start here
    classes: int = 0
    abstract: int = 0
    abstractness: float | None = None  # A: abstract / all type definitions
    distance: float | None = None  # D = |A + I - 1|, distance from the main sequence
    zone: str = ""  # "" | "pain" | "uselessness"
    unplaced: str = ""  # why there is no zone; "" when the district was placed
    # Coordination cost (Conway): who works here, and how much of the work
    # here also has to touch another folder in the same commit.
    recent_authors: int = 0  # distinct authors in the last three months
    commits: int = 0  # commits touching this folder
    cross_share: float = 0.0  # of those, the share that also touched another folder
    top_share: float = 0.0  # the leading expert's share of recency-weighted authorship
    # The same share over the recent window only: the leader `many_cooks` is
    # actually weighed against, so the crowd and the leader cannot be measured
    # a year apart and still mean one question.
    recent_top_share: float = 0.0
    many_cooks: bool = False


@dataclass
class Architecture:
    rules: str = ""  # "" (no imports), "majority", or the rules file's path
    rules_error: str = ""
    matrix: dict[tuple[str, str], int] = field(default_factory=dict)
    districts: dict[str, DistrictDeps] = field(default_factory=dict)
    # (importer rel, imported rel, the rule it breaks)
    violations: list[tuple[str, str, str]] = field(default_factory=list)
    # (district a, district b, co-changed file pairs, commits between them)
    coupling: list[tuple[str, int, int, int]] = field(default_factory=list)
    codes_declared: bool = False
    code_violations: int = 0
    # The bars in force for this build, and which of them the rules file
    # changed. `flags.notes` says so in words; this is the number behind it.
    thresholds: dict[str, float] = field(default_factory=dict)
    # Folders no population could place on the main sequence, and folders placed
    # over the wider reach population rather than over design dependencies.
    # Both are named in `flags.notes` too: these are the lists, the note is the
    # sentence, and the note is written from these.
    unmeasured: list[str] = field(default_factory=list)
    widened: list[str] = field(default_factory=list)
    # Files whose owner-gone red flag has no corner flag beneath it. Same
    # arrangement: the count is in a note, the names are here for the emitter
    # to intern.
    flag_gaps: list[str] = field(default_factory=list)
    # (doc rel, the repository-relative path it names) for every path the
    # repository's own README files point at that no longer exists. The
    # manifest wants it as `{doc, path, base}` string-table indices, which is
    # emit.py's to write; the finding itself is computed here, where the file
    # list and the documentation are both in hand.
    doc_drift: list[tuple[str, str]] = field(default_factory=list)
    # What is making the repository big, which a lines-ranked list cannot say:
    # `(rel, bytes, share of the repository)` heaviest first, and the share of
    # all bytes held by files with no logical lines and no rows at all -- the
    # mass that sorts below every source file in a table ranked by lines.
    blobs: list[tuple[str, int, float]] = field(default_factory=list)
    blob_share: float = 0.0


def _matches(rel: str, pattern: str) -> bool:
    pattern = pattern.strip().strip("/")
    if not pattern:
        return False
    if any(ch in pattern for ch in "*?["):
        if fnmatch.fnmatch(rel, pattern):
            return True
        # `src/**` should also match `src` itself as a folder prefix.
        return pattern.endswith("/**") and (rel + "/").startswith(pattern[:-2])
    return rel == pattern or rel.startswith(pattern + "/")


def _patterns(entry) -> list[str]:
    if isinstance(entry, str):
        return [entry]
    if isinstance(entry, (list, tuple)):
        return [str(p) for p in entry if isinstance(p, str)]
    return []


def load_rules(root: str) -> tuple[dict | None, str, str]:
    """(rules, path, error). Read-only: the analyzed repository is never written.

    A symlinked rules file -- or one reached through a symlinked directory -- is
    treated as absent rather than followed, like every other tracked path the
    analyzer opens (IMP-001).
    """
    for rel in RULES_FILES:
        path = os.path.join(root, rel)
        if not os.path.isfile(path) or crosses_symlink(root, rel):
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError) as error:
            return None, rel, f"{rel} could not be read: {error}"
        if not isinstance(data, dict):
            return None, rel, f"{rel} must hold a JSON object"
        return data, rel, ""
    return None, "", ""


class _RuleSet:
    def __init__(self, data: dict) -> None:
        self.layers = [_patterns(entry) for entry in data.get("layers") or []]
        self.forbid: list[tuple[list[str], list[str]]] = []
        for entry in data.get("forbid") or []:
            if isinstance(entry, dict):
                self.forbid.append((_patterns(entry.get("from")), _patterns(entry.get("to"))))
            elif isinstance(entry, (list, tuple)) and len(entry) == 2:
                self.forbid.append((_patterns(entry[0]), _patterns(entry[1])))

    def layer_of(self, rel: str) -> int | None:
        for index, patterns in enumerate(self.layers):
            if any(_matches(rel, p) for p in patterns):
                return index
        return None

    def check(self, src: str, dst: str) -> str:
        for sources, targets in self.forbid:
            if any(_matches(src, p) for p in sources) and any(_matches(dst, p) for p in targets):
                return f"forbidden: {'/'.join(sources)} must not import {'/'.join(targets)}"
        a, b = self.layer_of(src), self.layer_of(dst)
        if a is not None and b is not None and b < a:
            return f"layer {a + 1} imports layer {b + 1}, which sits above it"
        return ""


def _code_entries(data: dict | None) -> list[tuple[list[str], dict[str, float]]]:
    """(patterns, limits) per `codes` entry; no patterns means every file."""
    if not data:
        return []
    raw = data.get("codes")
    entries = raw if isinstance(raw, list) else [raw] if isinstance(raw, dict) else []
    out = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        limits = {
            key: float(value)
            for key, value in entry.items()
            if key in CODE_LIMITS and isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0
        }
        if limits:
            out.append((_patterns(entry.get("paths")), limits))
    return out


def _apply_codes(analysis, arch: Architecture, rules_data: dict | None) -> None:
    """Mark every file that breaks a declared building code."""
    entries = _code_entries(rules_data)
    arch.codes_declared = bool(entries)
    count = 0
    for record in analysis.files:
        record.code_violations = []
        if not entries or record.is_binary or record.rows is not None or record.is_doc or record.is_ruin:
            continue
        if not _eligible(record):
            continue
        limits: dict[str, float] = {}
        for patterns, entry_limits in entries:
            if not patterns or any(_matches(record.rel, p) for p in patterns):
                limits.update(entry_limits)
        for key, limit in sorted(limits.items()):
            measure, words = CODE_LIMITS[key]
            value = measure(record)
            if value > limit:
                record.code_violations.append(f"{key}: {value:g} {words} > {limit:g}")
        count += bool(record.code_violations)
    arch.code_violations = count
    analysis.flags.codes = count > 0
    # The layout can run this twice; a note is stated once.
    note = (
        "No building codes declared in .zion/rules.json - code notices disabled."
        if not entries
        else "" if count else "Every file meets the declared building codes."
    )
    if note and note not in analysis.flags.notes:
        analysis.flags.notes.append(note)


def _reaches(record) -> bool:
    """Files whose imports say a folder has any dependant at all.

    Wider than `_eligible` on purpose: a test's import of a module is a real
    dependant, a document's is a real reader. Vendored blobs, binaries and
    ruins are still out -- nobody depends on code the repository does not own,
    and a stray artefact's imports are its author's, not the design's.
    """
    return not is_vendored(record.rel) and not record.is_binary and not record.is_ruin


def _main_sequence(files, arch: Architecture, limits: dict[str, float]) -> None:
    """Abstractness per folder and its distance from A + I = 1.

    `I` is the design population's instability where there is one. Where there
    is not -- `ca = ce = 0`, because every dependant of the folder is a test, a
    document or a vendored blob -- the wider reach population is used instead
    and the district records that it was placed there, because `I = 0.0` for a
    folder nothing in the design depends on is a fact about the reach
    population and not about the design, and a reader is entitled to know which
    one they are looking at.

    The gate is a ladder, in this order, and each rung states itself in
    `unplaced` so a folder that is *not* in a zone is distinguishable from a
    folder nobody could measure: it needs types, it needs an instability, it
    needs to be far enough off the sequence, and it needs enough files leaning
    on it for a distance to mean anything. A district in a zone has been
    through all four, and that is the invariant.

    The axes come from one population per district -- the design's where there
    is one, the reach population's where there is not -- but the coupling floor
    is always read over the reach population. "How much leans on this folder" is
    the same question whichever population you ask it of, and a floor set over
    the narrower one is a floor about something the reader cannot see: at this
    repository's `analyzer` folder the design counts 2 dependants and the
    repository counts 19, and the 17 it omits are the test suite.
    """
    for record in files:
        if not _eligible(record) or not record.class_count:
            continue
        deps = arch.districts.get(record.district)
        if deps is not None:
            deps.classes += record.class_count
            deps.abstract += min(record.abstract_count, record.class_count)
    for deps in arch.districts.values():
        if deps.classes:
            deps.abstractness = round(deps.abstract / deps.classes, 4)
        if deps.instability is None:
            wider = deps.reach_in + deps.reach_out
            if wider:
                deps.instability = round(deps.reach_out / wider, 4)
                deps.instability_population = "reach"
        elif deps.abstractness is not None:
            deps.instability_population = "design"
        if deps.abstractness is None:
            deps.unplaced = UNPLACED_NO_TYPES
            continue
        if deps.instability is None:
            deps.unplaced = UNPLACED_NO_COUPLING
            continue
        deps.distance = round(abs(deps.abstractness + deps.instability - 1.0), 4)
        if deps.classes < limits["zone.min_classes"]:
            deps.unplaced = UNPLACED_FEW_TYPES
            continue
        if deps.distance < limits["zone.min_distance"]:
            deps.unplaced = UNPLACED_ON_SEQUENCE
            continue
        if deps.reach_in + deps.reach_out < limits["zone.min_coupling"]:
            deps.unplaced = UNPLACED_FEW_COUPLED
            continue
        deps.zone = "pain" if deps.abstractness + deps.instability < 1.0 else "uselessness"


def _eligible(record) -> bool:
    """Files whose imports say something about the design: no tests, no vendored code."""
    return not record.is_test and not is_vendored(record.rel)


def finalize_architecture(analysis, root: str | None = None) -> Architecture:
    """Fill `analysis.architecture` and each file's violation fields."""
    arch = Architecture()
    files = analysis.files
    by_rel = {f.rel: f for f in files}
    analysis.hidden_couplings = []
    analysis.flags.hidden_coupling = False
    analysis.flags.abstractness = False
    # Reset here rather than at the cut, because this function returns early
    # when imports did not resolve and never reaches the co-change block: a
    # field that only the cut site sets is a field `_required` raises on for
    # every repository without import data. An absent cap is zero.
    analysis.district_coupling_qualifying = 0
    analysis.district_coupling_dropped = 0
    analysis.hidden_pairs_qualifying = 0
    analysis.hidden_pairs_dropped = 0
    analysis.hidden_pairs_capped = False
    analysis.hidden_per_file = {}
    for record in files:
        record.import_violations = []
        record.is_violation = False
        record.hidden_coupling = []
        record.is_hidden_coupling = False
        out = len(record.imports_resolved)
        total = out + record.import_in_degree
        record.file_instability = round(out / total, 4) if total else -1.0

    rules_data, rules_path, error = load_rules(root or analysis.root)
    arch.rules_error = error
    limits = _thresholds(rules_data)
    arch.thresholds = {k: v for k, v in limits.items() if not k.startswith("_")}
    _rule_notes(analysis, limits)
    _apply_codes(analysis, arch, rules_data)
    _teams(analysis, arch, limits)
    _clone_note(analysis, limits)
    _flag_ladder(analysis, arch)
    _doc_drift(analysis, arch)
    _byte_story(analysis, arch)

    if not analysis.flags.imports:
        analysis.architecture = arch
        analysis.flags.layering = False
        _zone_notes(analysis, arch)
        return arch

    edges: list[tuple[str, str]] = []
    for record in files:
        if not _eligible(record):
            continue
        for target in record.imports_resolved:
            other = by_rel.get(target)
            if other is None or not _eligible(other) or target.endswith("/__init__.py"):
                continue
            edges.append((record.rel, target))

    # -- per-folder coupling ------------------------------------------------
    importers_in: dict[str, set[str]] = {}
    importers_out: dict[str, set[str]] = {}
    for src, dst in edges:
        d_src, d_dst = by_rel[src].district, by_rel[dst].district
        if d_src == d_dst:
            continue
        arch.matrix[(d_src, d_dst)] = arch.matrix.get((d_src, d_dst), 0) + 1
        importers_in.setdefault(d_dst, set()).add(src)
        importers_out.setdefault(d_src, set()).add(src)
    # -- the same question over the wider population -------------------------
    # Walked separately rather than by relaxing `_eligible`, because the two
    # answers are reported side by side and must not be confused: `ca`/`ce` are
    # the design's, `reach_in`/`reach_out` are the repository's.
    reach_in: dict[str, set[str]] = {}
    reach_out: dict[str, set[str]] = {}
    for record in files:
        if not _reaches(record):
            continue
        for target in record.imports_resolved:
            other = by_rel.get(target)
            if other is None or not _reaches(other) or target.endswith("/__init__.py"):
                continue
            if other.district == record.district:
                continue
            reach_in.setdefault(other.district, set()).add(record.rel)
            reach_out.setdefault(record.district, set()).add(record.rel)
    for key in {f.district for f in files}:
        deps = arch.districts.setdefault(key, DistrictDeps())
        deps.ca = len(importers_in.get(key, ()))
        deps.ce = len(importers_out.get(key, ()))
        total = deps.ca + deps.ce
        deps.instability = round(deps.ce / total, 4) if total else None
        deps.reach_in = len(reach_in.get(key, ()))
        deps.reach_out = len(reach_out.get(key, ()))
    for (d_src, d_dst), count in arch.matrix.items():
        arch.districts[d_src].edges_out += count
        arch.districts[d_dst].edges_in += count
    _main_sequence(files, arch, limits)
    analysis.flags.abstractness = any(d.distance is not None for d in arch.districts.values())
    _zone_notes(analysis, arch)

    # -- violations -----------------------------------------------------------
    # A rules file that only declares building codes says nothing about the
    # layering, so the majority rule still applies.
    if rules_data is not None and (rules_data.get("layers") or rules_data.get("forbid")):
        arch.rules = rules_path
        ruleset = _RuleSet(rules_data)
        for src, dst in edges:
            reason = ruleset.check(src, dst)
            if reason:
                arch.violations.append((src, dst, reason))
    else:
        arch.rules = "majority"
        for src, dst in edges:
            d_src, d_dst = by_rel[src].district, by_rel[dst].district
            if d_src == d_dst:
                continue
            forward = arch.matrix.get((d_src, d_dst), 0)
            backward = arch.matrix.get((d_dst, d_src), 0)
            # Only a folder pair that imports both ways has a wrong way. The
            # thinner direction is the one to cut; a tie is a tangle, and both
            # directions are reported.
            if backward and forward <= backward:
                arch.violations.append(
                    (src, dst, f"{forward} import(s) this way against {backward} the other way: a folder-level cycle")
                )

    for src, dst, _reason in arch.violations:
        record = by_rel[src]
        record.import_violations.append(dst)
        record.is_violation = True
        deps = arch.districts.get(record.district)
        if deps is not None:
            deps.violations += 1
    analysis.flags.layering = bool(arch.violations)

    # -- co-change across folders --------------------------------------------
    git = analysis.git
    if analysis.flags.coupling and git is not None:
        pairs: dict[tuple[str, str], list[int]] = {}
        for (path_a, path_b), count in git.coupling.items():
            a, b = by_rel.get(path_a), by_rel.get(path_b)
            if a is None or b is None or a.district == b.district:
                continue
            key = tuple(sorted((a.district, b.district)))
            bucket = pairs.setdefault(key, [0, 0])
            bucket[0] += 1
            bucket[1] += count
        ranked = sorted(pairs.items(), key=lambda kv: (-kv[1][1], -kv[1][0], kv[0]))
        arch.coupling = [(a, b, n, c) for (a, b), (n, c) in ranked[:MAX_DISTRICT_COUPLING]]
        # `ranked` is the whole population and the list above is its first
        # `MAX_DISTRICT_COUPLING`, so the size of what fell off is `len(ranked)`
        # and costs nothing to state. It used to be re-measured from
        # `git.coupling` by `report._district_pairs`, which had to re-derive the
        # ranking and could not prove it had matched -- and returned `None`
        # rather than a number it could not stand behind when it had not.
        analysis.district_coupling_qualifying = len(ranked)
        analysis.district_coupling_dropped = max(0, len(ranked) - MAX_DISTRICT_COUPLING)
        _hidden_coupling(analysis, by_rel)

    analysis.architecture = arch
    return arch


def _rule_notes(analysis, limits: dict[str, float]) -> None:
    """Say which of the analyzer's bars the repository replaced with its own.

    A bar the user overrode is still the number the city prints, so a reader
    comparing two builds needs to know which of the numbers are defaults. A key
    the rules file names with the analyzer's own value is not an override and
    is not reported as one.
    """
    changed = limits.get("_overrides") or []
    if not changed:
        return
    _note(
        analysis,
        f"Folder rules from the repository's own rules file: {', '.join(changed)}. These are the "
        f"analyzer's defaults moved by the repository, and the numbers in the city are the "
        f"repository's.",
    )

def _zone_notes(analysis, arch: Architecture) -> None:
    """Why a folder is not on the main sequence, said out loud.

    A district with no import in either direction has no instability, so no
    distance and no zone -- and a folder that simply is not wired reads exactly
    like a folder that was measured and found healthy. The two are counted here
    and named in `arch.unmeasured` and `arch.widened`, which the emitter interns:
    a district is a name, and a note is plaintext.

    It is a count and not a list because a count is the finding. Twelve
    folders nobody could measure is a different city from one folder, and the
    reader who wants the twelve has the list.
    """
    arch.unmeasured = sorted(k for k, d in arch.districts.items() if d.instability is None)
    arch.widened = sorted(
        k for k, d in arch.districts.items() if d.instability_population == "reach"
    )
    if arch.unmeasured:
        _note(
            analysis,
            f"{len(arch.unmeasured)} folder(s) have no import in either direction, so no distance "
            f"from the main sequence can be measured for them. They are not healthy, they are "
            f"unmeasured; the city lists them by name.",
        )
    if arch.widened:
        _note(
            analysis,
            f"{len(arch.widened)} folder(s) are placed on the main sequence over every importer "
            f"including tests, not over design dependencies alone.",
        )


def _flag_ladder(analysis, arch: Architecture) -> None:
    """Name the files whose red flag has nothing beneath it.

    The corner flag is the yellow one: `metrics.py` raises it at 90% of a
    file's lines over three or more commits. The owner-gone red is
    `health.py`'s `knowledge_risk`, and its gate is the weaker 50% over one
    commit, so a two-commit file written by one author who has since left is red
    with no corner flag under it -- and the viewer draws the two in the same
    `else if` chain, so the yellow one is not merely missing, it is skipped.

    The gates are not this module's to move: `metrics.SOLE_TENANT_SHARE` and
    `metrics.SOLE_TENANT_MIN_COMMITS`, and the inline 0.5 and 1 in
    `health.finalize_health`. What this module can do is name the files where
    the ladder has a hole, so the red is never a red the reader has to take or
    leave with nothing underneath it.
    """
    stranded = sorted(f.rel for f in analysis.files if f.knowledge_risk and not f.sole_tenant)
    if not stranded:
        return
    arch.flag_gaps = stranded
    _note(
        analysis,
        f"{len(stranded)} file(s) show the owner-gone red flag with no corner flag under it: the "
        f"red needs 50% of the lines over one commit and the corner flag 90% over three, so a "
        f"young file with one author who has left is red on its own.",
    )


def clone_twin(shared: int, smaller: int, limits: dict[str, float] | None = None) -> tuple[bool, float]:
    """Whether two files are twins, and the share of the smaller one they hold.

    `(is_twin, share)`. The share is the whole smaller file and stays the
    description of a copy; the gate is the run, because a run is the thing a
    reader can act on -- twelve identical lines is a fix that can land in one
    file and not the other, and half a file is a copy whoever made it. A pair
    that shares one fingerprint is an accident of a common idiom, so there is a
    floor of two.
    """
    bars = limits or {}
    run = bars.get("clones.min_run_lines", CLONE_MIN_RUN_LINES)
    share = bars.get("clones.share_ratio", CLONE_SHARE_RATIO)
    smaller = max(1, int(smaller))
    shared = max(0, int(shared))
    ratio = round(min(1.0, shared / smaller), 4)
    fingerprints = (run + CLONE_WINDOW - 1) // CLONE_WINDOW
    is_twin = shared >= 2 and (shared >= fingerprints or ratio >= share)
    return is_twin, ratio


def _clone_note(analysis, limits: dict[str, float]) -> None:
    """The twin bar, and the best run the pass actually reached.

    "No twins" and "no pair came near the bar" are different sentences, and a
    note that only says the first one is the difference between a finding and a
    shrug. The fingerprint pass does not record the pairs it rejected, so where
    there are no twins this says so rather than inventing a near miss.
    """
    run = limits.get("clones.min_run_lines", CLONE_MIN_RUN_LINES)
    share = limits.get("clones.share_ratio", CLONE_SHARE_RATIO)
    fingerprints = (run + CLONE_WINDOW - 1) // CLONE_WINDOW
    bar = (
        f"a shared run of {run:g} identical lines ({fingerprints} fingerprint(s)) or "
        f"{share:.0%} of the smaller file"
    )
    pairs = getattr(analysis, "clones", None) or []
    if pairs:
        _a, _b, _best, count = max(pairs, key=lambda p: (p[3], p[2]))
        best = max(p[2] for p in pairs)
        _note(
            analysis,
            f"Best twin pair: {count} shared fingerprint(s) -- about {count * CLONE_WINDOW} "
            f"identical lines if the run is contiguous, {best:.1%} of the smaller file. A pair is "
            f"twins at {bar}. The two files are named in the report, not here: a note is "
            f"plaintext.",
        )
        return
    _note(
        analysis,
        f"No twin pairs: a pair of files is twins at {bar}, and this repository has none. The "
        f"clone pass does not record the pairs it rejected, so how close the closest pair came "
        f"cannot be said from here.",
    )


def _read(analysis, record) -> str:
    """A text file's contents, or "" when it is not text this module can read.

    A symlink is "" here too: `walk._classify` drew it without reading it, and a
    README that points somewhere outside the repository has nothing to say about
    this repository's paths (IMP-001).
    """
    if record.is_symlink:
        return ""
    try:
        with open(os.path.join(analysis.root, record.rel), encoding="utf-8") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError, ValueError):
        return ""


def _doc_path(clean: str) -> str:
    """The trailing punctuation a Markdown table or a sentence leaves behind."""
    return clean.strip().strip("<>").rstrip(".,;:)]}'\"*_|")


def _sentence(text: str, at: int, until: int) -> str:
    """The sentence around a match, for reading a denial in context.

    The forward boundary is the end of the match, not its start: the token
    itself is a path, so the first `.` after it belongs to the file's extension
    and would cut the sentence in half exactly where the denial is.
    """
    start = max(text.rfind(".", 0, at), text.rfind("\n", 0, at), text.rfind("!", 0, at),
                text.rfind("?", 0, at), 0)
    end = min((i for i in (text.find(".", until), text.find("\n", until), text.find("!", until),
                           text.find("?", until)) if i > 0), default=len(text))
    return text[start:end]


def _doc_drift(analysis, arch: Architecture) -> None:
    """Every path the repository's own README files point at, checked.

    A README with four street names on it and no street is a survey that has
    drifted, and the drift is invisible to every other signal here: the file it
    names is not a building, so nothing counts its absence. The two paths this
    repository's own README still names -- `assets/data/llm-bpe-vocab.json` and
    `assets/data/llm-word-vectors.json`, with their byte counts and their floor
    counts -- are left over from the tabular-parser example, and there is no
    `assets/` directory at all.

    A path a README names on purpose is not drift: a contract the repository
    authors, a manifest an install produces, an artifact a build writes. Those
    are in the allowlist above, and a name without a slash in it (`three.js`)
    is a name, not a path -- the README of this repository calls the vendored
    file `three.js` while the tree holds `vendor/three.module.js`, and
    reporting that would be reporting a nickname.

    The note says a path is "named and not found" rather than "stale", because
    a check that resolved every sentence could not claim the difference.
    """
    tracked = {f.rel for f in analysis.files}
    folders = {rel[: rel.rfind("/") + 1] for rel in tracked if "/" in rel}
    names = {rel.rsplit("/", 1)[-1] for rel in tracked}
    found: list[tuple[str, str]] = []
    for record in analysis.files:
        if record.rel.split("/")[-1].lower() not in README_NAMES:
            continue
        text = _read(analysis, record)
        if not text:
            continue
        base = record.rel[: record.rel.rfind("/") + 1] if "/" in record.rel else ""
        for match in DOC_PATH.finditer(text):
            raw = next(group for group in match.groups() if group)
            path = _doc_path(raw)
            if not _is_repo_path(path, tracked, folders, names, base):
                continue
            if DOC_DENIAL.search(_sentence(text, match.start(), match.end())):
                continue
            if (record.rel, path) not in found:
                found.append((record.rel, path))
    arch.doc_drift = found
    if not found:
        return
    docs = len({doc for doc, _path in found})
    _note(
        analysis,
        f"{len(found)} path(s) named in the repository's own README file(s) are named and not "
        f"found in the tree, across {docs} document(s). They are named in the report, not here: "
        f"a note is plaintext.",
    )


def _is_repo_path(path: str, tracked: set[str], folders: set[str], names: set[str], base: str) -> bool:
    """Whether this token is a repository-relative path that is not in the tree.

    The filters are deliberately severe, because a drift check that cries wolf
    on a glob or a shortened reference is a check nobody reads:

    * a slash, because `three.js` is a name and this repository's own README
      calls the vendored file that while the tree holds `vendor/three.module.js`
      -- and a bare name is not a path this check can locate inside the tree,
      so a stale top-level `CHANGELOG.md` is out of scope by construction;
    * a file extension or a trailing slash, so `p50/p80/p95` and
      `js/ts/java/go` are not paths;
    * no glob, no template, no symbol, no space and no punctuation that means
      the token is an argument, a query or a query word (`city>0.2`,
      `main.js::runSelfTest`, `f/<id>.json`, `*.min.js`);
    * resolvable from neither the repository root nor the document's own
      folder, so a fixture's README naming its own sub-folders is not drift;
    * and a file name that exists *somewhere* in the tree is a shortened
      reference (`css/hud.css` for `viewer/css/hud.css`), not a dead path.
      A file that moved is a different finding and is not reported as this one.
    """
    if not path or " " in path or "/" not in path:
        return False
    if any(ch in path for ch in "*?<>{}()#=,:[]|"):
        return False
    if path.startswith(("/", "./", "../", "~/")) or "://" in path:
        return False
    if path.startswith(DOC_BUILD_PREFIXES) or path in DOC_PATH_ALLOWLIST:
        return False
    last = path.rstrip("/").rsplit("/", 1)[-1]
    if "." not in last and not path.endswith("/"):
        return False
    for candidate in (path, base + path, path.lstrip("./")):
        if candidate in tracked or candidate in folders:
            return False
    return last not in names


def _byte_story(analysis, arch: Architecture) -> None:
    """What is making the repository big, said in bytes.

    `stats.largestFiles` is ranked by logical lines, and a screenshot has none,
    so the two heaviest files in this repository -- `sample-zion.gif` at
    6,612,339 bytes and `sample-zion.png` at 2,911,399 -- appear on no list at
    all, while a reader asking what is taking up the space is shown a table of
    the biggest source files. Nothing about the geometry changes here: a
    building's height is its logical lines and always will be. This is a share
    of bytes, which a lines-ranked list cannot express by construction.
    """
    total = max(1, int(analysis.total_bytes or 0))
    ranked = sorted(analysis.files, key=lambda f: (-f.size, f.rel))
    arch.blobs = [(f.rel, f.size, round(f.size / total, 4)) for f in ranked[:MAX_BLOBS]]
    unranked = [f for f in analysis.files if not f.logical_loc and f.rows is None]
    arch.blob_share = round(sum(f.size for f in unranked) / total, 4)
    # Only the heaviest file is a finding on its own: in a small repository a
    # dozen files are over a tenth of the bytes and that is not worth a sentence.
    heaviest = ranked[0] if ranked else None
    if heaviest is not None and heaviest.size / total > BLOB_HEAVY_SHARE:
        _note(
            analysis,
            f"The heaviest file is {heaviest.size / total:.0%} of this repository's bytes "
            f"({heaviest.size:,} of {total:,}) and {heaviest.logical_loc} lines, so a list ranked "
            f"by lines cannot describe it. The city lists it by name; a note is plaintext.",
        )
    if arch.blob_share >= BLOB_UNRANKED_SHARE:
        _note(
            analysis,
            f"{arch.blob_share:.0%} of this repository's bytes are in {len(unranked)} file(s) with "
            f"no lines and no rows, so ranking by lines cannot say what this repository weighs.",
        )


def _hidden_coupling(analysis, by_rel: dict) -> None:
    """Co-change without an import either way, across folders."""
    git = analysis.git
    for record in analysis.files:
        record.hidden_coupling = []
        record.is_hidden_coupling = False
    resolved = {f.language for f in analysis.files if f.import_in_degree > 0}
    found: list[tuple[str, str, int]] = []
    for (path_a, path_b), count in git.coupling.items():
        if count < HIDDEN_MIN_COMMITS:
            continue
        a, b = by_rel.get(path_a), by_rel.get(path_b)
        if a is None or b is None or a.district == b.district:
            continue
        if not (_eligible(a) and _eligible(b)) or a.is_doc or b.is_doc or a.is_binary or b.is_binary:
            continue
        # Only where imports can be seen at all: otherwise every pair would be
        # "hidden" simply because this language's imports never resolve.
        if a.language not in resolved or b.language not in resolved:
            continue
        if path_b in a.imports_resolved or path_a in b.imports_resolved:
            continue
        quieter = max(1, min(a.commits, b.commits))
        if count / quieter < HIDDEN_MIN_SHARE:
            continue
        found.append((path_a, path_b, count))
    found.sort(key=lambda p: (-p[2], p[0], p[1]))
    # The cap is a slice of a list that was built in full, so what it cost is
    # known rather than inferred: `len(found)` before the slice is the whole
    # population and is what the list below was cut from.
    analysis.hidden_pairs_qualifying = len(found)
    analysis.hidden_pairs_dropped = max(0, len(found) - MAX_HIDDEN_PAIRS)
    analysis.hidden_pairs_capped = len(found) > MAX_HIDDEN_PAIRS
    found = found[:MAX_HIDDEN_PAIRS]
    # Per file, what the eight-partner bar cost. Same shape as a `manifest.caps`
    # row so the emitter can add one up without a second pass, and holding only
    # the files that actually lost a partner: a file with nothing dropped is the
    # positive statement that its list is complete, which is what an absent row
    # already says. A file here is a building in the city, so this is the cap
    # that decides which arcs it draws at all.
    per_file: dict[str, dict] = {}
    for path_a, path_b, count in found:
        for this, other in ((path_a, path_b), (path_b, path_a)):
            record = by_rel[this]
            row = per_file.setdefault(this, {"kept": 0, "dropped": 0})
            record.is_hidden_coupling = True
            if len(record.hidden_coupling) < MAX_HIDDEN_PER_FILE:
                record.hidden_coupling.append((other, count))
                row["kept"] += 1
            else:
                row["dropped"] += 1
    analysis.hidden_per_file = {
        rel: row for rel, row in per_file.items() if row["dropped"]
    }
    analysis.hidden_couplings = found
    analysis.flags.hidden_coupling = bool(found)


def _teams(analysis, arch: Architecture, limits: dict[str, float]) -> None:
    """Per-folder coordination cost, from the commit hashes gitmeta kept.

    The window, the crowd and the leader are all settled at the top of this
    module and read from one place here, so "many cooks" is one definition and
    not one per module: strictly more than `teams.many_cooks_authors` people
    with a commit inside `teams.recent_months` thirty-day buckets, and no one
    of them above `teams.many_cooks_top_share` of the folder's
    recency-weighted lines. A rules file may move all three.
    """
    git = analysis.git
    flags = analysis.flags
    flags.teams = False
    if not flags.authorship or git is None or not git.available:
        return
    months = int(limits.get("teams.recent_months", RECENT_MONTHS))
    cooks = limits.get("teams.many_cooks_authors", MANY_COOKS_AUTHORS)
    lead = limits.get("teams.many_cooks_top_share", MANY_COOKS_TOP_SHARE)
    districts_of_commit: dict[str, set[str]] = {}
    members: dict[str, list] = {}
    for record in analysis.files:
        members.setdefault(record.district, []).append(record)
        file_git = git.files.get(record.rel)
        if file_git is None:
            continue
        for commit in file_git.hashes:
            districts_of_commit.setdefault(commit, set()).add(record.district)
    for key, records in members.items():
        deps = arch.districts.setdefault(key, DistrictDeps())
        recent = set()
        scores: dict[str, float] = {}
        commits: set[str] = set()
        for record in records:
            for author, buckets in record.author_buckets.items():
                if any(b < months for b in buckets):
                    recent.add(author)
            for author, score in record.expert_scores.items():
                scores[author] = scores.get(author, 0.0) + score
            file_git = git.files.get(record.rel)
            if file_git is not None:
                commits.update(file_git.hashes)
        deps.recent_authors = len(recent)
        deps.commits = len(commits)
        crossing = sum(1 for c in commits if len(districts_of_commit.get(c, ())) > 1)
        deps.cross_share = round(crossing / len(commits), 4) if commits else 0.0
        total = sum(scores.values())
        deps.top_share = round(max(scores.values()) / total, 4) if total else 0.0
        # The leader the rule weighs is the leading author *inside the window*,
        # because the crowd is counted inside it too. `top_share` is a
        # half-life, not a window: an owner who last opened the folder a year
        # ago still holds a third of the decayed mass, and a folder with six
        # people working on it this quarter reads as somebody else's because
        # somebody else used to own it.
        windowed = {a: score for a, score in scores.items() if a in recent}
        recent_total = sum(windowed.values())
        deps.recent_top_share = (
            round(max(windowed.values()) / recent_total, 4) if recent_total else 0.0
        )
        deps.many_cooks = (
            deps.recent_authors > cooks and deps.recent_top_share < lead
        )
        if deps.recent_authors:
            flags.teams = True
