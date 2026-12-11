"""Change over time: what moved since the last build, or since a release.

A city is a snapshot. Keeping a repository healthy is about direction, so
every build also writes a small ``summary.json`` next to the city: per file,
its logical lines and which architect's signals it carries; per repository,
the totals. The next build into the same directory compares itself against
it, and ``zion.py build --compare REV`` compares against the repository as it
was at any commit, analysed in a temporary directory (``git archive``, read
only -- nothing is checked out in the analyzed repository).

Every build also appends its totals to ``census.json`` in the same directory
(the last ``CENSUS_LIMIT`` builds, one entry per commit): no path, only
counts, so it is the same in a plain and an encrypted city. City Hall draws it
as the census -- the direction of every signal across builds, not just the
one step since the last.

The result is a *delta*: files added, grown and shrunk; files that became a
hotspot, joined a cycle or broke a layering rule; files that stopped being
one; removed files; and the before/after totals for the trend line.

Summaries of an encrypted city are keyed by ``HMAC(passphrase, path)`` rather
than the path, so the summary leaks nothing the city itself does not; removed
files are then counted but cannot be named.
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import hashlib
import hmac
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

SUMMARY_FILE = "summary.json"
PREVIOUS_FILE = "summary.prev.json"
CENSUS_FILE = "census.json"
CENSUS_LIMIT = 30
SUMMARY_FORMAT = "zion-summary"

# Per-file signal bits in a summary. Append-only.
SIGNALS = (
    ("hotspot", lambda f: f.is_hotspot),
    ("oversized", lambda f: f.is_oversized),
    ("cycle", lambda f: bool(f.cycle_id)),
    ("violation", lambda f: f.is_violation),
    ("orphan", lambda f: f.is_orphan),
    ("knowledge", lambda f: f.knowledge_risk),
    ("untested", lambda f: f.untested_risk),
    ("drift", lambda f: f.owner_drift),
    ("bugprone", lambda f: f.is_bugprone),
    ("codes", lambda f: bool(f.code_violations)),
    # Appended: a summary names its signals, so older summaries still read.
    ("defect", lambda f: f.is_defect),
    ("rising", lambda f: f.is_rising_hotspot),
    ("hub", lambda f: f.is_hub),
    ("clone", lambda f: f.is_clone),
    ("hiddencoupling", lambda f: f.is_hidden_coupling),
)
GROWTH_MIN_LINES = 10
GROWTH_MIN_FRACTION = 0.1


# --------------------------------------------------------------------------
# Where a build's seconds went
# --------------------------------------------------------------------------

# The pipeline's stages, in the order they run. This is the shape of
# `manifest.stages`: a stage that is in `STAGES` and absent from the measured
# map has not been timed yet, which is a different statement from "it took no
# time" -- so it is absent rather than 0.0.
STAGES = ("walk", "git", "metrics", "layout", "emit")


class StageClock:
    """Wall-clock seconds per pipeline stage, for the current build.

    A slow build that reports only its total cannot be attributed, and a total
    that cannot be attributed cannot be compared to the next one. The clock is
    honest about the difference between *not measured* and *measured as zero*:
    `seconds()` carries only stages that actually ran.

    A stage that runs more than once in a build (`--compare` walks, reads git,
    measures and lays out a second time, for the older revision) accumulates, so
    the number is the seconds the build spent there, not the seconds of its last
    call.
    """

    def __init__(self) -> None:
        self._seconds: dict[str, float] = {}

    def reset(self) -> None:
        self._seconds.clear()

    def add(self, stage: str, seconds: float) -> None:
        if seconds < 0:  # a monotonic clock cannot go backwards
            seconds = 0.0
        self._seconds[stage] = self._seconds.get(stage, 0.0) + seconds

    @contextlib.contextmanager
    def measure(self, stage: str):
        started = time.perf_counter()
        try:
            yield
        finally:
            self.add(stage, time.perf_counter() - started)

    def seconds(self) -> dict[str, float]:
        return {name: round(value, 4) for name, value in self._seconds.items()}


_STAGE_CLOCK = StageClock()


def stage_clock() -> StageClock:
    """The build's stage clock. `walk.py` resets it: a new walk is a new build."""
    return _STAGE_CLOCK


def stage_seconds() -> dict[str, float]:
    """The stages measured so far, in seconds. See `StageClock`."""
    return _STAGE_CLOCK.seconds()


# --------------------------------------------------------------------------
# Files on disk that could not be read
# --------------------------------------------------------------------------

# (path, sentence) pairs, drained into `flags.notes` and stderr by the next
# `apply_delta` (or by an explicit `drain_faults`). A `summary.json` or
# `census.json` that is present and unreadable is a fault, and a fault is not
# the same as a file that is not there: the delta is what the previous build
# said, so a corrupt one used to make every "since the baseline" claim vanish
# while `manifest.caps` -- whose empty list is the positive claim that nothing
# was truncated -- said the build had measured everything.
_FAULTS: list[tuple[str, str]] = []


def _read_json(path: str):
    """`(document, fault)`: the file's contents, or None.

    `fault` is None for a file that is simply absent -- there is nothing wrong
    with a first build -- and a sentence naming the parse error for one that is
    present and unreadable.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh), None
    except FileNotFoundError:
        return None, None
    except (OSError, ValueError) as error:
        return None, f"{type(error).__name__}: {error}"


def _record_fault(path: str, sentence: str) -> None:
    """Remember a file that could not be read, once per path.

    The sentence is phrased about the observation rather than the present, so it
    stays true whether it is drained by the build that made the observation or by
    the next one (a `census.json` is read after `apply_delta` has already run).
    """
    if all(known != path for known, _ in _FAULTS):
        _FAULTS.append((path, sentence))


def _forget(path: str) -> None:
    """Drop a pending fault about a file this build has just replaced whole.

    Only correct for a file whose fault is guaranteed to have been drained
    already: `write_summaries` runs after `apply_delta`, which drains on every
    build, so anything still pending was re-recorded by the read inside it and
    describes a file that no longer exists. `write_census` must NOT do this --
    `census()` is read *after* that drain, so its fault is still the news.
    """
    _FAULTS[:] = [entry for entry in _FAULTS if entry[0] != path]


def _note(analysis, text: str) -> None:
    """A `flags.notes` line, for a fault the build recovered from but the
    reader should still hear about."""
    notes = getattr(getattr(analysis, "flags", None), "notes", None)
    if notes is not None:
        notes.append(text)


def drain_faults(analysis=None) -> list[str]:
    """The unreadable-file faults so far, cleared; each one becomes a note.

    `analysis` is optional: without it the sentences are returned and not
    recorded, which is what a caller that is not building a city wants.
    """
    faults = [sentence for _path, sentence in _FAULTS]
    _FAULTS.clear()
    for sentence in faults:
        if analysis is not None:
            _note(analysis, sentence)
        print(f"zion: {sentence}", file=sys.stderr)
    return faults


def key_function(passphrase: str | None):
    if not passphrase:
        return (lambda rel: rel), "path"
    secret = passphrase.encode("utf-8")
    return (lambda rel: hmac.new(secret, rel.encode("utf-8"), hashlib.sha256).hexdigest()[:24]), "hmac"


def _bits(record) -> int:
    value = 0
    for position, (_name, test) in enumerate(SIGNALS):
        if test(record):
            value |= 1 << position
    return value


def _unit_of(record) -> str:
    """The population a record's ``logical_loc`` belongs to (#131).

    Read off the record itself rather than recomputed from ``rows`` here, so
    the summary writer and the metrics pass that measured the file agree by
    construction. A record built without the field (a test double) falls
    back to the same rule `metrics.loc_unit_of` applies.
    """
    unit = getattr(record, "loc_unit", None)
    if unit in ("lines", "rows"):
        return unit
    return "rows" if getattr(record, "rows", None) is not None else "lines"


def totals(analysis) -> dict:
    from .health import _is_code

    files = analysis.files
    arch = getattr(analysis, "architecture", None)
    # Two populations, named (#131). ``loc`` is the legacy key and keeps its
    # legacy meaning -- logical *lines* only, data rows and binaries
    # excluded (`metrics.RepoAnalysis.total_logical_loc`) -- so every
    # existing consumer (report, census, --fail-on -up gates, the viewer)
    # reads the same number it always did. ``lines`` and ``rows`` are the
    # population-named companions: each equals the sum of its own per-file
    # population in `summarize`'s rows, and `lines + rows` is the mixed sum
    # a reader used to compute (and misread as lines) by hand. Binaries are
    # in neither sum: they have no lines and no rows.
    lines = analysis.total_logical_loc
    rows_total = getattr(analysis, "total_rows", None)
    if rows_total is None:
        rows_total = sum(f.logical_loc for f in files if getattr(f, "rows", None) is not None)
    return {
        "files": len(files),
        "loc": lines,
        "lines": lines,
        "rows": rows_total,
        "documented": analysis.documented_files,
        "hotspots": sum(1 for f in files if f.is_hotspot),
        "oversized": sum(1 for f in files if f.is_oversized),
        "cycles": len(analysis.cycles),
        "violations": len(arch.violations) if arch is not None else 0,
        "orphans": sum(1 for f in files if f.is_orphan),
        "knowledge": sum(1 for f in files if f.knowledge_risk),
        "untested": sum(1 for f in files if f.untested_risk),
        "drift": sum(1 for f in files if f.owner_drift),
        "bugprone": sum(1 for f in files if f.is_bugprone),
        "debt": sum(f.debt_markers for f in files if _is_code(f)),
        "codes": sum(1 for f in files if f.code_violations),
        "defects": sum(1 for f in files if f.is_defect),
        "rising": sum(1 for f in files if f.is_rising_hotspot),
        "hubs": sum(1 for f in files if f.is_hub),
        "clones": len(getattr(analysis, "clones", []) or []),
        "hiddenCoupling": len(getattr(analysis, "hidden_couplings", []) or []),
        "zonePain": sum(1 for d in (arch.districts.values() if arch is not None else []) if d.zone == "pain"),
        "undeclared": len((getattr(analysis, "externals", None) or {}).get("undeclared", [])),
    }


def summarize(analysis, key=None, keying: str = "path", label: str = "") -> dict:
    key = key or (lambda rel: rel)
    git = analysis.git
    return {
        "format": SUMMARY_FORMAT,
        # Version 2 (#131): each per-file row gains a third element naming its
        # size population -- "lines" or "rows" -- and the document states the
        # populations in `loc_populations`, so ``totals.loc`` (lines only)
        # can never be misread as the sum of the rows beside it. Version 1
        # rows had two elements; `baseline_row` reads those as lines, which
        # is what a v1 "loc" always was.
        "version": 2,
        "keying": keying,
        "root": hashlib.sha256(os.path.abspath(analysis.root).encode("utf-8")).hexdigest()[:16],
        "generated": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "head": git.head if git is not None else "",
        "headTs": git.last_ts if git is not None else 0.0,
        "label": label,
        "signals": [name for name, _ in SIGNALS],
        "loc_populations": ["lines", "rows"],
        "files": {key(f.rel): [f.logical_loc, _bits(f), _unit_of(f)] for f in analysis.files},
        "totals": totals(analysis),
    }


def load_summary(path: str) -> dict | None:
    data, fault = _read_json(path)
    if fault is not None:
        _record_fault(
            path,
            f"The baseline summary {os.path.basename(path)} could not be read ({fault}) - the build "
            "that read it had no baseline, so it reports nothing changed rather than measuring the change.",
        )
        return None
    if not isinstance(data, dict) or data.get("format") != SUMMARY_FORMAT:
        return None
    return data


def previous_baseline(out_dir: str, current: dict) -> dict | None:
    """The summary a build into `out_dir` should compare itself to.

    The last build's, unless it was of the same commit -- then the one before
    that, so rebuilding a commit keeps showing what that commit changed rather
    than an empty delta.
    """
    last = load_summary(os.path.join(out_dir, SUMMARY_FILE))
    if last is None or last.get("root") != current.get("root") or last.get("keying") != current.get("keying"):
        return None
    if last.get("head") and last.get("head") == current.get("head"):
        before = load_summary(os.path.join(out_dir, PREVIOUS_FILE))
        if before is not None and before.get("root") == current.get("root") and before.get("keying") == current.get("keying"):
            return before
    return last


def census(out_dir: str, current: dict) -> list[dict]:
    """Earlier builds' totals plus this one's, oldest first, one per commit."""
    entries: list[dict] = []
    path = os.path.join(out_dir, CENSUS_FILE)
    data, fault = _read_json(path)
    if fault is not None:
        # Unchanged in shape: a census that cannot be read still contributes
        # this build's entry, so the sparkline restarts rather than lying about
        # a history it does not have. The note is separate from that: the entry
        # count is the measurement, the note is why it is one.
        _record_fault(
            path,
            f"The census {CENSUS_FILE} could not be read ({fault}) - the build that read it started "
            "the recorded history again from one entry.",
        )
        data = None
    if (
        isinstance(data, dict)
        and data.get("root") == current.get("root")
        and data.get("keying") == current.get("keying")
        and isinstance(data.get("entries"), list)
    ):
        entries = [e for e in data["entries"] if isinstance(e, dict) and isinstance(e.get("totals"), dict)]
    head = current.get("head") or ""
    entries = [e for e in entries if not head or e.get("head") != head[:12]]
    entries.append(
        {
            "generated": current.get("generated", ""),
            "head": head[:12],
            "headTs": current.get("headTs", 0.0),
            "totals": dict(current.get("totals") or {}),
        }
    )
    entries.sort(key=lambda e: (e.get("headTs") or 0.0, e.get("generated") or ""))
    return entries[-CENSUS_LIMIT:]


def write_census(out_dir: str, current: dict, entries: list[dict]) -> int:
    data = json.dumps(
        {"format": "zion-census", "root": current.get("root"), "keying": current.get("keying"), "entries": entries},
        separators=(",", ":"),
    ).encode("utf-8")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, CENSUS_FILE), "wb") as fh:
        fh.write(data)
    return len(data)


def write_summaries(out_dir: str, current: dict) -> int:
    """Rotate: the last build's summary becomes `summary.prev.json` when the head moved."""
    written = 0
    last_path = os.path.join(out_dir, SUMMARY_FILE)
    last = load_summary(last_path)
    if last is not None and last.get("head") != current.get("head") and last.get("root") == current.get("root"):
        shutil.copyfile(last_path, os.path.join(out_dir, PREVIOUS_FILE))
    data = json.dumps(current, separators=(",", ":")).encode("utf-8")
    os.makedirs(out_dir, exist_ok=True)
    with open(last_path, "wb") as fh:
        fh.write(data)
    _forget(last_path)
    written += len(data)
    return written


def baseline_row(row) -> tuple[int, int, str] | None:
    """`(logical_loc, signal bits, unit)` from a summary's per-file row, or None.

    A `summary.json` is a file on disk: it can be truncated, half written,
    hand-edited, or written by an older version of this analyzer. So the row is
    taken apart defensively -- anything that is not a sequence of at least two
    numbers is skipped rather than raising out of a report or a manifest. An
    extra third element was ignored; since #131 it is the row's size
    population ("lines" or "rows"), and anything that is not exactly one of
    those -- a missing element (a version-1 row), a stray number, a hand-edited
    word -- reads as "lines", which is what a v1 ``loc`` always was. Both
    readers (`apply_delta`, `grades.at_baseline`) come through here rather than
    each unpacking the row themselves, so they cannot disagree about a row.
    """
    if not isinstance(row, (list, tuple)) or len(row) < 2:
        return None
    try:
        unit = row[2] if len(row) >= 3 else "lines"
        return int(row[0]), int(row[1]), unit if unit in ("lines", "rows") else "lines"
    except (TypeError, ValueError):
        return None


def _signal_positions(names) -> dict[str, int]:
    """`{signal name: bit position}` for a baseline's own signal table.

    Built once per delta rather than scanned once per (file, signal) pair: with
    fifteen signals that is a list scan per pair, about 22 million string
    comparisons at 50,000 files. `setdefault` keeps the FIRST occurrence, which
    is what `list.index` returned, so a hand-edited table that names a signal
    twice still reads at the position it had before.
    """
    positions: dict[str, int] = {}
    if not isinstance(names, (list, tuple)):
        return positions
    for position, name in enumerate(names):
        if isinstance(name, str):
            positions.setdefault(name, position)
    return positions


def apply_delta(analysis, baseline: dict | None, key=None) -> dict | None:
    """Mark every file's change against `baseline` and return the delta.

    Also where an unreadable `summary.json` or `census.json` becomes a note: the
    delta is the first thing a build computes that has the analysis in hand, and
    a note that appears one build late is a note about a file that has since been
    rewritten.
    """
    key = key or (lambda rel: rel)
    drain_faults(analysis)
    for record in analysis.files:
        record.delta = ""
        record.loc_delta = 0
        record.became = []
    if not baseline:
        return None
    positions = _signal_positions(baseline.get("signals") or [name for name, _ in SIGNALS])
    before_files: dict = baseline.get("files") or {}
    # Files whose population changed between builds (a path that was data and
    # is now code, or the reverse): their sizes are in different units, so no
    # growth claim can be made across the change. Counted and noted, never
    # silently subtracted (#131).
    unit_changes = 0
    seen = set()
    added, grown, shrunk = [], [], []
    became: dict[str, list[str]] = {name: [] for name, _ in SIGNALS}
    resolved: dict[str, int] = {name: 0 for name, _ in SIGNALS}
    unreadable = 0
    for record in analysis.files:
        k = key(record.rel)
        seen.add(k)
        old = before_files.get(k)
        bits_now = _bits(record)
        if old is None:
            record.delta = "added"
            added.append(record.rel)
            continue
        row = baseline_row(old)
        if row is None:
            # The file is in both builds; only the baseline's row is unreadable.
            # It is therefore neither added nor removed, and no claim about its
            # signals or its size can be made either way.
            unreadable += 1
            continue
        old_loc, old_bits, old_unit = row
        unit = _unit_of(record)
        record.loc_unit = unit
        if old_unit != unit:
            # Lines against rows is not a difference, it is two measurements.
            # Leave the file out of the growth lists and say so once below;
            # its signal changes are still read, because the bits are in
            # neither unit.
            unit_changes += 1
        else:
            change = record.logical_loc - old_loc
            record.loc_delta = change
            if abs(change) >= GROWTH_MIN_LINES and abs(change) >= GROWTH_MIN_FRACTION * max(1, old_loc):
                record.delta = "grown" if change > 0 else "shrunk"
                (grown if change > 0 else shrunk).append((record.rel, change, unit))
        for position, (name, _test) in enumerate(SIGNALS):
            was_position = positions.get(name)
            if was_position is None:
                # A signal the baseline never recorded cannot have been "gained":
                # comparing against an older summary must not call every file
                # that carries it new.
                continue
            # `now` is read at the *current* bit position and `was` at the
            # baseline's own, because a baseline written by an older analyzer
            # can number its signals differently.
            was = bool(old_bits & (1 << was_position))
            now = bool(bits_now & (1 << position))
            if now and not was:
                became[name].append(record.rel)
                record.became.append(name)
            elif was and not now:
                resolved[name] += 1
    # A file the baseline has and this build does not, biggest first. Its row is
    # read through the same guard: a truncated row must not raise here either,
    # and there is no honest size to report for one that cannot be read, so the
    # file is left out of the list and counted below.
    removed = []
    for k, v in before_files.items():
        if k in seen:
            continue
        row = baseline_row(v)
        if row is None:
            unreadable += 1
            continue
        removed.append((k, row[0], row[2]))
    if unreadable:
        _note(
            analysis,
            f"{unreadable} file(s) in the baseline summary are unreadable (truncated, hand-edited or "
            "from an older format) and are left out of this delta rather than reported as changed.",
        )
    if unit_changes:
        _note(
            analysis,
            f"{unit_changes} file(s) changed population (lines vs rows) since the baseline; their size "
            "change is not reported, because a line difference and a row difference are not the same unit.",
        )
    removed.sort(key=lambda kv: (-kv[1], kv[0]))
    grown.sort(key=lambda kv: -kv[1])
    shrunk.sort(key=lambda kv: kv[1])
    return {
        "baseline": {
            "generated": baseline.get("generated", ""),
            "head": baseline.get("head", ""),
            "headTs": baseline.get("headTs", 0.0),
            "label": baseline.get("label", ""),
            "keying": baseline.get("keying", "path"),
        },
        "added": sorted(added),
        "grown": grown,
        "shrunk": shrunk,
        "removed": removed,
        "became": became,
        "resolved": resolved,
        "before": baseline.get("totals") or {},
        "after": totals(analysis),
    }


# --------------------------------------------------------------------------
# Analysis of an older revision
# --------------------------------------------------------------------------


def _git(root: str, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", root, *args], capture_output=True)


def resolve_revision(root: str, rev: str) -> str:
    proc = _git(root, ["rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"])
    if proc.returncode != 0:
        raise ValueError(f"not a commit in this repository: {rev}")
    return proc.stdout.decode().strip()


def _extract(root: str, sha: str, target: str) -> None:
    """`git archive` the revision into `target` (outside the analyzed repo)."""
    proc = _git(root, ["archive", "--format=tar", sha])
    if proc.returncode != 0:
        raise ValueError(f"git archive failed for {sha}: {proc.stderr.decode(errors='replace').strip()}")
    import io

    with tarfile.open(fileobj=io.BytesIO(proc.stdout)) as archive:
        base = os.path.realpath(target)
        for member in archive.getmembers():
            if not (member.isfile() or member.isdir()):
                continue  # no links, devices or fifos from an archive
            destination = os.path.realpath(os.path.join(target, member.name))
            if not destination.startswith(base + os.sep):
                continue
            if member.isdir():
                os.makedirs(destination, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(destination), exist_ok=True)
            source = archive.extractfile(member)
            if source is None:
                continue
            with open(destination, "wb") as fh:
                shutil.copyfileobj(source, fh)


def analyze_revision(root: str, rev: str, include_noise: bool = False, max_buildings: int | None = None):
    """The analysis (and layout) of `root` as it was at `rev`.

    Returns ``(analysis, sha)``. The tree is extracted into a temporary
    directory and removed afterwards; git history is read up to `rev`.
    """
    from .gitmeta import read_git_index
    from .layout import build_layout
    from .metrics import analyze
    from .walk import _classify

    root = os.path.abspath(root)
    sha = resolve_revision(root, rev)
    listing = _git(root, ["ls-tree", "-r", "-z", "--name-only", sha])
    rels = sorted(p for p in listing.stdout.decode("utf-8", "replace").split("\0") if p)
    scratch = tempfile.mkdtemp(prefix="zion-rev-")
    try:
        _extract(root, sha, scratch)
        link_cache: dict = {}
        entries = [
            e for e in (_classify(scratch, rel, link_cache) for rel in rels) if e is not None
        ]
        if max_buildings is not None:
            entries = entries[:max_buildings]
        git = read_git_index(root, {e.rel for e in entries}, rev=sha)
        # `metrics.analyze` times itself under "metrics" (see metrics.py): this
        # pass is billed exactly once, by the same wrap the main path uses, so
        # `manifest.stages` accumulates the two passes rather than counting
        # this one twice.
        analysis = analyze(scratch, entries, git, include_noise=include_noise)
        with stage_clock().measure("layout"):
            build_layout(analysis)
        # Paths and summaries are relative, but the root identity must be the
        # real repository's for a baseline to be accepted.
        analysis.root = root
        return analysis, sha
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
