"""A health grade per folder: one letter an architect can compare at a glance.

The grade is a summary, never a new measurement: it is computed from the same
named per-file signals ``history.SIGNALS`` records in ``summary.json``, so the
grade a folder had at the baseline is computed the same way as the grade it
has now, and a change in letter is a change in the signals underneath it.

Each file contributes its share of the folder's code, times how serious its
signals are (``WEIGHTS``), capped at ``FILE_CAP`` so one file with every flag
cannot count for more than all of itself. The share is by the square root of
logical lines: a hotspot is large by definition, and weighting by raw lines
let one big file decide every folder's letter, while counting files alone
would let a folder of one-liners hide its one troubled module. The score is
100 minus that weighted share (as a percentage); the letter is a fixed cut of
the score:

    A >= 90   B >= 80   C >= 70   D >= 60   F below

Fixed cuts on purpose: a percentile grade would give every repository the
same spread of letters, and "most of this code carries a serious flag" should
read as an F whatever the rest of the repository looks like.

The cap hides something, so the result says so rather than letting the score
stand alone: ``worstFile`` names the file that cost the folder the most points
and ``flagDensity`` is the mean number of flags per file that carries any. A
signal the cap could not charge is left out of ``why`` entirely instead of
being listed at points it never took -- the points in ``why`` always sum to
what the score actually lost.
"""

from __future__ import annotations

import math

from .history import baseline_row

# How much each signal counts, in "one file fully flagged" units.
WEIGHTS = {
    "hotspot": 1.0,
    "defect": 1.0,
    # Missing until now, which meant a district of files that keep breaking
    # (bugprone) and of files that break a rule the repository itself declared
    # (codes) graded as though those signals did not exist.
    "bugprone": 1.0,
    "codes": 0.6,
    "cycle": 0.8,
    "violation": 0.6,
    "untested": 0.6,
    "knowledge": 0.6,
    "rising": 0.4,  # on top of hotspot: a hotspot that is getting worse
    "oversized": 0.5,
    "hub": 0.5,
    "clone": 0.4,
    "hiddencoupling": 0.2,
    "orphan": 0.2,
    "drift": 0.2,
    # Reserved, and inert today: `history.SIGNALS` is append-only and does not
    # name these two yet, so nothing can put them in a file's signal set (and
    # `history.py` is not ours to change). They are weighted here so that the
    # day a summary or a signal does name them, a file with debt written down
    # in it or owned by nobody costs what it should, and so that a reader of
    # this table sees the intent rather than a silent absence.
    "debt": 0.3,
    "unowned": 0.2,
}
FILE_CAP = 1.0
CUTS = ((90.0, "A"), (80.0, "B"), (70.0, "C"), (60.0, "D"))


def letter(score: float) -> str:
    for cut, name in CUTS:
        if score >= cut:
            return name
    return "F"


def _charged(weights: dict[str, float], cap: float) -> dict[str, float]:
    """The part of a file's signal weight the cap can actually charge.

    Heaviest signal first, so what a capped file is judged on is what it did
    most seriously; the signal the cap runs out on is charged in part, and
    everything after it is charged at nothing. Without this, a file with seven
    flags and one with a single flag would each be listed at the full price of
    every flag, and the list would not add up to what the score lost.
    """
    left = cap
    charged: dict[str, float] = {}
    for signal, weight in sorted(weights.items(), key=lambda kv: (-kv[1], kv[0])):
        if left <= 0:
            break
        charged[signal] = weight if weight <= left else left
        left -= charged[signal]
    return charged


def grade(files) -> dict | None:
    """``files`` is an iterable of ``(logical_loc, signals)`` or, when the caller
    knows the file's name, ``(path, logical_loc, signals)``.

    Returns ``{"score", "grade", "why": [[signal, points], ...], "worstFile",
    "flagDensity"}`` -- ``why`` is how many of the 100 points each signal took,
    largest first, and always adds up to what the score lost; ``worstFile`` is the
    file that cost the most (its path, or "" when the rows carry no name), and
    ``flagDensity`` is the mean number of signals per file that carries any. None
    for a folder with no code to grade.
    """
    rows = []
    for row in files:
        name, loc, signals = row if len(row) == 3 else ("", row[0], row[1])
        rows.append((name, math.sqrt(max(0, int(loc))), signals))
    total = sum(loc for _, loc, _ in rows)
    if total <= 0:
        return None
    lost = 0.0
    by_signal: dict[str, float] = {}
    worst_name, worst_taken, worst_flags = "", 0.0, 0
    flags = 0
    charged_files = 0
    for name, loc, signals in rows:
        if not loc or not signals:
            continue
        weights = {s: WEIGHTS[s] for s in signals if s in WEIGHTS}
        raw = sum(weights.values())
        if raw <= 0:
            continue
        capped = min(FILE_CAP, raw)
        taken = capped * loc / total
        lost += taken
        flags += len(weights)
        charged_files += 1
        if (taken, len(weights)) > (worst_taken, worst_flags):
            worst_name, worst_taken, worst_flags = name, taken, len(weights)
        for signal, weight in _charged(weights, capped).items():
            by_signal[signal] = by_signal.get(signal, 0.0) + taken * weight / capped
    score = round(max(0.0, 100.0 * (1.0 - lost)), 1)
    why = sorted(([s, round(p * 100, 1)] for s, p in by_signal.items() if p > 0), key=lambda r: (-r[1], r[0]))
    return {
        "score": score,
        "grade": letter(score),
        "why": why,
        "worstFile": worst_name,
        "flagDensity": round(flags / charged_files, 3) if charged_files else 0.0,
    }


def signals_of(record) -> set[str]:
    """The named signals a file carries now, as ``history.SIGNALS`` names them."""
    from .history import SIGNALS

    return {name for name, test in SIGNALS if test(record)}


def gradable(record) -> bool:
    from .health import _is_code

    return _is_code(record) and not record.is_test


def current(records) -> dict | None:
    return grade((r.rel, r.logical_loc, signals_of(r)) for r in records if gradable(r))


def at_baseline(records, baseline: dict | None, key=None) -> dict | None:
    """The same folder's grade from the baseline summary's per-file bits.

    Files are matched by the summary's key (path, or HMAC under --encrypt), so
    a folder is graded on the files it holds now, as they stood then; files
    added since are left out rather than counted as healthy.

    A ``summary.json`` is a file on disk that anyone can hand-edit, truncate or
    generate from an older format, so every per-file entry is taken apart
    defensively: anything that is not a two-number sequence is skipped rather
    than raising out of a report or a manifest. A file whose row is unreadable
    is simply not in the grade. The row is read through
    ``history.baseline_row`` -- the same reader ``history.apply_delta`` uses --
    because a baseline has exactly one shape and one reader has to agree on
    which rows of it are readable.
    """
    if not baseline:
        return None
    key = key or (lambda rel: rel)
    names = baseline.get("signals") or []
    before = baseline.get("files") or {}
    if not isinstance(before, dict):
        return None
    rows = []
    for record in records:
        if not gradable(record):
            continue
        row = baseline_row(before.get(key(record.rel)))
        if row is None:
            continue
        loc, bits, _unit = row
        rows.append((record.rel, loc, {name for i, name in enumerate(names) if bits & (1 << i)}))
    return grade(rows)
