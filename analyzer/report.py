"""The architect's report: the city's findings as Markdown or JSON, and a CI gate.

``python3 zion.py report <repo>`` prints what the City Guide's Health tab and
the inspectors show, as text a pull request, a wiki page or a CI log can
carry. ``--fail-on`` turns it into a gate: the command exits 1 when a named
condition holds, so a pipeline can refuse a change that adds an import cycle
or a layering violation.

Gate conditions (comma-separated):

- ``<signal>``: any file carries it now -- ``cycles``, ``violations``,
  ``hotspots``, ``oversized``, ``orphans``, ``knowledge``, ``untested``,
  ``drift``, ``bugprone``, ``defects``, ``rising-hotspots``, ``hubs``,
  ``clones``, ``hidden-coupling``, ``debt``, ``codes`` (a declared building
  code is broken), ``zone-of-pain`` (a folder sits there or in it),
  ``undeclared-dep`` (a third-party package is imported but no manifest
  declares it);
- ``budgets``: a file is over a numeric budget from the rules file
  (``.zion/rules.json`` / ``zion.rules.json``, read only)::

      {"budgets": {"max_file_loc": 800, "max_function_cx": 20,
                   "max_fanout": 15, "max_import_depth": 8}}

- ``<signal>-up``: the repository-wide total rose against the baseline;
- ``new-<signal>``: at least one file gained it since the baseline
  (``new-hotspot``, ``new-cycle``, ``new-violation``, ``new-untested`` ...).

The ``-up`` and ``new-`` forms need a baseline (``--compare REV`` or
``--baseline summary.json``); without one they cannot fire, and the report says
so rather than passing silently.  A name in none of these forms is not a
condition at all: ``unknown_conditions`` refuses it, and the gate is never run
with it, because a gate that does not recognise what it was asked to check and
passes anyway is worse than no gate.

Two promises this renderer keeps, because a number with nothing behind it reads
as an answer:

- **A list that was cut says so.** Every cut is named in ``CAPS``, recorded in
  ``report["caps"]`` as one ``{id, kept, dropped, limit}`` row, and printed in
  the Markdown under the list it belongs to. A row with ``dropped: 0`` is the
  positive statement that the list is complete -- the only way a reader can tell
  a whole list from a cut one, and the same convention ``emit.py::CAP_ORDER``
  uses for ``manifest.caps``.
- **A list that is a fraction of a population names it.** ``report["populations"]``
  carries the population, its size, the fraction the analyzer claims and whether
  the fraction or its floor decided the answer, because the top 5% of five code
  files is one file.
"""

from __future__ import annotations

import datetime as _dt
import os
import re

from .architecture import MAX_DISTRICT_COUPLING, load_rules
from .gitmeta import FIX_RE, REVERT_RE, is_fix
from .health import (
    BUGPRONE_FRACTION,
    BUGPRONE_MIN_FIXES,
    BUGPRONE_MIN_RATIO,
    HUB_MIN_DEGREE,
    HUB_PERCENTILE,
    HOTSPOT_FRACTION,
    OVERSIZED_MIN_LOC,
    _is_code,
    is_vendored,
)
from .history import totals

TOTAL_KEYS = {
    "cycles": "cycles",
    "violations": "violations",
    "hotspots": "hotspots",
    "oversized": "oversized",
    "orphans": "orphans",
    "knowledge": "knowledge",
    "untested": "untested",
    "drift": "drift",
    "bugprone": "bugprone",
    "codes": "codes",
    "debt": "debt",
    "defects": "defects", "defect": "defects",
    "rising": "rising", "rising-hotspot": "rising", "rising-hotspots": "rising",
    "hubs": "hubs", "hub": "hubs",
    "clones": "clones", "clone": "clones",
    "hidden-coupling": "hiddenCoupling", "hiddencoupling": "hiddenCoupling",
    "zone-of-pain": "zonePain", "pain": "zonePain",
    "undeclared-dep": "undeclared",
    "undeclared": "undeclared",
    # #131: the two size populations, gateable in their own unit. A baseline
    # written before the key existed has no number for it, so its `-up` form
    # is unevaluable (see `evaluate_gates`) rather than a rise from 0.
    "loc": "loc", "lines": "lines", "rows": "rows",
}
# Budget keys a rules file may set, and how each is measured on a file.
BUDGETS = {
    "max_file_loc": ("logical lines", lambda f: f.logical_loc),
    "max_function_cx": ("decision points in one definition", lambda f: max(f.max_complexity, f.brace_complexity)),
    "max_fanout": ("resolved imports", lambda f: len(f.imports_resolved)),
    "max_import_depth": ("import depth", lambda f: f.import_depth),
}
SIGNAL_ALIASES = {
    "hotspot": "hotspot", "hotspots": "hotspot", "cycle": "cycle", "cycles": "cycle",
    "violation": "violation", "violations": "violation", "oversized": "oversized",
    "orphan": "orphan", "orphans": "orphan", "knowledge": "knowledge", "untested": "untested",
    "drift": "drift", "bugprone": "bugprone", "code": "codes", "codes": "codes",
    "defect": "defect", "defects": "defect", "rising": "rising", "rising-hotspot": "rising",
    "hub": "hub", "hubs": "hub", "clone": "clone", "clones": "clone",
    "hidden-coupling": "hiddencoupling", "hiddencoupling": "hiddencoupling",
}
LIST_LIMIT = 15
# The district table's "who to ask" column: three names per folder, and how many
# were left out. Named for the same reason LIST_LIMIT is: a cut with no word is
# a cap that does not exist.
EXPERTS_LIMIT = 3
# Every list this report cuts, under the name it is cut as. `build_report`
# records one `caps` row per entry and `render_markdown` prints what the cap
# cost underneath the list it belongs to: a list that reads as complete while it
# was cut is the same lie as a legend row that overstates its encoding. Every
# slice in `build_report` goes through `cut()` or `top()`, so this table is the
# whole vocabulary of the report's caps -- `test_every_capped_list_is_named`
# fails if a slice appears without one.
#
# The last four are caps the analyzer applies before this report sees the data.
# They are named here so the report can say what it is not showing: the
# district-coupling list `architecture` cuts, and -- measured against
# `deps.MAX_PACKAGES`, the largest list `analysis.externals` can hold -- the
# package list itself.
CAPS = {
    "hotspots": LIST_LIMIT,
    "oversized": LIST_LIMIT,
    "cycles": LIST_LIMIT,
    "violations": LIST_LIMIT * 2,
    "knowledge": LIST_LIMIT,
    "orphans": LIST_LIMIT,
    "untested": LIST_LIMIT,
    "drift": LIST_LIMIT,
    "complexity": LIST_LIMIT,
    "impact": LIST_LIMIT,
    "bugprone": LIST_LIMIT,
    "defects": LIST_LIMIT,
    "rising": LIST_LIMIT,
    "hubs": LIST_LIMIT,
    "clones": LIST_LIMIT,
    "hiddenCoupling": LIST_LIMIT,
    "debt": LIST_LIMIT,
    "codes": LIST_LIMIT,
    "coupling": MAX_DISTRICT_COUPLING,
    "packages": LIST_LIMIT,
    "overBudget": LIST_LIMIT * 2,
    "districtExperts": EXPERTS_LIMIT,
    "deltaGrown": LIST_LIMIT,
    "deltaShrank": LIST_LIMIT,
    "deltaBecame": LIST_LIMIT,
}


def over_budget(analysis) -> tuple[dict, list[dict], str]:
    """(budgets, files over them, error) from the repository's rules file."""
    data, _path, error = load_rules(analysis.root)
    raw = (data or {}).get("budgets") or {}
    budgets = {k: int(v) for k, v in raw.items() if k in BUDGETS and isinstance(v, (int, float)) and v > 0}
    unknown = sorted(k for k in raw if k not in BUDGETS)
    if unknown and not error:
        error = f"unknown budget(s): {', '.join(unknown)}"
    over = []
    for record in analysis.files:
        if record.is_binary or record.rows is not None or is_vendored(record.rel):
            continue
        for key, limit in budgets.items():
            label, measure = BUDGETS[key]
            value = measure(record)
            if value > limit:
                over.append({"path": record.rel, "budget": key, "what": label, "value": value, "limit": limit})
    over.sort(key=lambda o: (-(o["value"] / max(1, o["limit"])), o["path"]))
    return budgets, over, error


def _pct(value: float) -> str:
    return f"{round(value * 100)}%"


def _pct1(value: float) -> str:
    """A share with one decimal: "5.5%", where `_pct` would round it to 6%."""
    return f"{value * 100:.1f}%"


# --------------------------------------------------------------------------
# What a fix commit is, read out of the pattern that decides it
# --------------------------------------------------------------------------
#
# `gitmeta.FIX_RE` is the only definition of a fix commit in the analyzer, and
# the words a reader is told to expect are not in it: the notice board quoted a
# bylaw the clerk had amended. So the report derives its vocabulary from the
# pattern and checks every word it prints against the matcher that counts
# commits -- a word this cannot read is dropped rather than published, and a
# word it prints is one `gitmeta` really counts. `revert` is in the pattern and
# is then subtracted again (`gitmeta.REVERT_RE`), so it is published with that
# qualification attached rather than quietly dropped or quietly counted.

def _unmark(text: str) -> str:
    """Drop the `\\b` word boundaries, and only those (`str.strip` eats letters)."""
    if text.startswith("\\b"):
        text = text[2:]
    if text.endswith("\\b"):
        text = text[:-2]
    return text.strip()


def _first_group(text: str) -> tuple[str | None, str]:
    """``(inner, tail)`` of the first ``(?:...)`` group in `text`, or ``(None, text)``."""
    start = text.find("(?:")
    if start < 0:
        return None, text
    depth, position, in_class = 0, start, False
    while position < len(text):
        char = text[position]
        if char == "\\":
            position += 2
            continue
        if in_class:
            in_class = char != "]"
        elif char == "[":
            in_class = True
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return text[start + 3 : position], text[position + 1 :]
        position += 1
    return None, text


def _split_alternatives(pattern: str) -> list[str]:
    """`pattern` split on the `|`s outside any group or character class."""
    parts: list[str] = []
    current = ""
    depth, index, in_class = 0, 0, False
    while index < len(pattern):
        char = pattern[index]
        if char == "\\":
            current += pattern[index : index + 2]
            index += 2
            continue
        if in_class:
            in_class = char != "]"
        elif char == "[":
            in_class = True
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "|" and depth == 0:
            parts.append(current)
            current = ""
            index += 1
            continue
        current += char
        index += 1
    parts.append(current)
    return parts


def _endings(inner: str) -> list[str]:
    """What an optional group can add to its stem: `e[sd]` -> "", "es", "ed"."""
    if "|" in inner:
        return [""] + inner.split("|")
    if "[" in inner:
        prefix, _, rest = inner.partition("[")
        return [""] + [prefix + char for char in rest.split("]")[0]]
    return ["", inner]


def _expand(alternative: str) -> tuple[str, list[str]]:
    """``(stem, endings)`` for one alternative: `fix(?:e[sd])?` -> ("fix", ...)."""
    alternative = _unmark(alternative)
    if alternative.endswith(")") or (alternative.endswith(")?") and alternative[-2] == ")"):
        inner, tail = _first_group(alternative)
        if inner is not None:
            return _unmark(alternative[: alternative.find("(?:")]), (
                _endings(inner) if tail.startswith("?") else [""]
            )
    trailing = re.search(r"\[([^\]]*)\]\??$", alternative)
    if trailing:
        return _unmark(alternative[: trailing.start()]), [""] + list(trailing.group(1))
    return alternative, [""]


def fix_vocabulary(pattern: str = FIX_RE.pattern) -> tuple[list[str], list[str]]:
    """``(words, forms)`` the pattern matches, each one checked against it.

    `words` are single subjects a commit message may be exactly ("bug"); `forms`
    are subjects that need something after the verb ("close #12"). Anything the
    expander produces that the matcher does not agree with is dropped, so the
    published vocabulary can only under-claim, never over-claim.
    """
    words: list[str] = []
    forms: list[str] = []
    for branch in _split_alternatives(pattern):
        inner, tail = _first_group(branch)
        if inner is None:
            continue
        # A branch that needs a trailing literal is a form, not a word: its verb
        # alone does not match.
        is_form = "#" in tail or "\\d" in tail
        for alternative in _split_alternatives(inner):
            stem, endings = _expand(alternative)
            if not stem or not stem.isalpha():
                continue
            if is_form:
                candidate = f"{stem} #12"
                if is_fix(candidate) and candidate not in forms:
                    forms.append(candidate)
                continue
            for ending in endings:
                word = stem + ending
                if word.isalpha() and is_fix(word) and word not in words:
                    words.append(word)
    return words, forms


# --------------------------------------------------------------------------
# The population behind a percentage
# --------------------------------------------------------------------------


def populations(files: list) -> dict:
    """Every list the report states as a fraction of a population, sized.

    A percentage threshold on a population too small to support it produces a
    meaningless label: `round(5 * 0.05)` is 0, so the floor of one *is* the
    answer, and a fifth of the repository reads as "the top 5%". Each row
    therefore carries the population and its size, the fraction the analyzer
    claims, how many that fraction allows before the floor, and whether the
    floor rather than the fraction decided the cut. `ranked` is the number of
    files that actually received a rank, which is smaller than the population
    whenever some file scores zero.
    """
    code = [f for f in files if _is_code(f)]
    population = len(code)
    ranked = sum(1 for f in code if getattr(f, "hotspot", 0.0) > 0)
    hub_population = [
        f for f in code
        if not is_vendored(f.rel) and not f.is_test and (f.import_in_degree or f.imports_resolved)
    ]
    rows: dict[str, dict] = {}

    def row(signal, population_size, population_name, claim, fraction=None, floor=None,
            requirement="", ranked_count=None):
        allows = round(population_size * fraction) if fraction is not None else None
        rows[signal] = {
            "id": signal,
            "population": population_size,
            "populationName": population_name,
            "ranked": ranked_count,
            "claim": claim,
            "fraction": fraction,
            "allows": allows,
            "floor": floor,
            "requirement": requirement,
            "inList": 0,
            "share": 0.0,
            "floorIsAnswer": False,
        }
        return rows[signal]

    row("hotspots", population, "code files", "by commit frequency x size",
        fraction=HOTSPOT_FRACTION, floor=1, ranked_count=ranked)
    row("bugprone", population, "code files", "by fix commits",
        fraction=BUGPRONE_FRACTION, floor=1,
        requirement=f"at least {BUGPRONE_MIN_FIXES} fix commits and "
                    f"{_pct(BUGPRONE_MIN_RATIO)} of all its commits")
    row("oversized", population, "code files", "in the top 5% by logical lines", floor=OVERSIZED_MIN_LOC)
    row("hubs", len(hub_population), "importable, non-test, non-vendored files that import, or are imported; fan-in counts including tests and vendored", "the top tenth each way",
        fraction=1 - HUB_PERCENTILE,
        requirement=f"at least {HUB_MIN_DEGREE} imports in and {HUB_MIN_DEGREE} out")
    return rows


def count_population(rows: dict, signal: str, shown: int) -> dict:
    """Fill in what a signal's list turned out to hold of its population."""
    row = rows[signal]
    size = row["population"]
    row["inList"] = shown
    row["share"] = round(shown / size, 4) if size else 0.0
    allows = row["allows"]
    row["floorIsAnswer"] = bool(allows is not None and shown > allows)
    return row


def population_sentence(row: dict) -> str:
    """One sentence: what the list is a fraction of, how big that is, and whether
    the fraction or its floor decided the answer."""
    share = _pct1(row["share"])
    sentence = (
        f"Measured over {row['population']} {row['populationName']}: "
        f"{row['inList']} in this list ({share})."
    )
    if row["ranked"] is not None and row["ranked"] < row["population"]:
        sentence += (
            f" {row['ranked']} of those scored above zero and were ranked; the rest could not be."
        )
    if row["fraction"] is None:
        return f"{sentence} {row['claim'].capitalize()}, and {row['floor']} lines or more each."
    claim = _pct1(row["fraction"])
    tail = f"The {claim} cut allows {row['allows']} of them"
    if row["requirement"]:
        tail += f", and each needs {row['requirement']}"
    if row["floorIsAnswer"]:
        return (
            f"{sentence} The {claim} cut allows {row['allows']}, so its floor of {row['floor']} is "
            f"the answer: {share} of the population, not {claim}."
        )
    tail += "."
    if row["inList"] < row["allows"]:
        tail += " This list is short because few qualify, not because it was cut."
    return f"{sentence} {tail}"


def cut_line(row: dict, noun: str = "entry") -> str:
    """The sentence a cap owes the reader: what it shows and what it dropped."""
    if row["dropped"] is None:
        return (
            f"…and a further {noun} or more that this list does not show: the analyzer caps it at "
            f"{row['limit']} and does not count the tail, so its size is not known here."
        )
    return (
        f"…and {row['dropped']} more {noun if row['dropped'] == 1 else noun + 's'} not shown: "
        f"this list is cut at {row['kept']} of {row['kept'] + row['dropped']}."
    )


def _fix_words() -> dict:
    """The fix vocabulary this report publishes, and where it came from.

    Every word is one `gitmeta.is_fix` agrees with, and `revert` is published
    with the subtraction that keeps it out of the count -- the notice board's
    disagreement with the clerk was never that `revert` matches; it was that
    the board printed it as a word that makes a fix commit.
    """
    words, forms = fix_vocabulary()
    return {
        "source": "gitmeta.FIX_RE",
        "pattern": FIX_RE.pattern,
        "words": words,
        "forms": forms,
        "revertPattern": REVERT_RE.pattern,
        # `gitmeta` counts `is_fix(subject) and not reverted`, so a subject that
        # is itself a revert is a revert and never also a fix.
        "revertedIsNotAFix": True,
    }


def _district_pairs(analysis, arch) -> tuple[int | None, int]:
    """``(folder pairs that qualify, co-change pairs in the history)``.

    `architecture` ranks the folder pairs that change together and keeps the
    strongest `MAX_DISTRICT_COUPLING`, so the size of the tail it dropped is not
    in the list this report was handed. The same ranking is re-run over
    `git.coupling` -- the one place the uncut pairs still exist -- and `None` is
    returned rather than a number the report cannot stand behind if the two
    disagree, so a rule changed in `architecture` can never leave the report
    printing a confident wrong count.
    """
    git = analysis.git
    if arch is None or git is None or not analysis.flags.coupling:
        return None, 0
    by_rel = {f.rel: f for f in analysis.files}
    pairs: dict[tuple[str, str], list[int]] = {}
    for (path_a, path_b), count in git.coupling.items():
        a, b = by_rel.get(path_a), by_rel.get(path_b)
        if a is None or b is None or a.district == b.district:
            continue
        bucket = pairs.setdefault(tuple(sorted((a.district, b.district))), [0, 0])
        bucket[0] += 1
        bucket[1] += count
    ranked = sorted(pairs.items(), key=lambda kv: (-kv[1][1], -kv[1][0], kv[0]))
    mine = [(a, b, n, c) for (a, b), (n, c) in ranked[:MAX_DISTRICT_COUPLING]]
    return (len(pairs) if mine == list(arch.coupling) else None), len(git.coupling)


def build_report(analysis, layout, delta: dict | None = None) -> dict:
    files = analysis.files
    flags = analysis.flags
    arch = analysis.architecture
    git = analysis.git
    caps: dict[str, dict] = {}

    def cut(cap_id: str, population: list) -> list:
        """The first `CAPS[cap_id]` of `population`, and what that cost.

        Every slice in this function goes through here (or through `top`, which
        calls it), so `caps` is a complete record of what the report shows and
        what it left out -- `dropped: 0` being the positive statement that the
        list is whole. Rows accumulate, so a cap applied once per row of a table
        (the districts' "who to ask") is reported once, summed.
        """
        limit = CAPS[cap_id]
        row = caps.setdefault(cap_id, {"id": cap_id, "kept": 0, "dropped": 0, "limit": limit})
        shown = population[:limit]
        row["kept"] += len(shown)
        row["dropped"] += len(population) - len(shown)
        return shown

    def top(cap_id, pred, key, gate=True):
        population = sorted((f for f in files if pred(f)), key=key) if gate else []
        return cut(cap_id, population)

    districts = []
    for district in layout.districts:
        deps = arch.districts.get(district.key) if arch is not None else None
        members = [f for f in files if f.district == district.key]
        code = [f for f in members if f.is_tested or f.is_untested]
        scores: dict[str, float] = {}
        for record in members:
            for author, score in record.expert_scores.items():
                scores[author] = scores.get(author, 0.0) + score
        experts = cut(
            "districtExperts",
            [a for a, _ in sorted(scores.items(), key=lambda kv: -kv[1])] if flags.authorship else [],
        )
        districts.append({
            "folder": district.key,
            "files": district.building_count,
            # Lines population (#131); data rows ride in "rows" beside it.
            "loc": district.logical_loc,
            "rows": district.rows_loc,
            "readme": district.has_readme,
            "ca": deps.ca if deps else 0,
            "ce": deps.ce if deps else 0,
            "instability": deps.instability if deps else None,
            "violations": deps.violations if deps else 0,
            "busFactor": district.bus_factor,
            "abstractness": deps.abstractness if deps else None,
            "distance": deps.distance if deps else None,
            "zone": deps.zone if deps else "",
            "hotspots": district.hotspots,
            "tested": f"{sum(1 for f in code if f.is_tested)}/{len(code)}" if code else "",
            "experts": experts,
            "recentAuthors": deps.recent_authors if deps else 0,
            "crossShare": deps.cross_share if deps else 0.0,
            "manyCooks": bool(deps and deps.many_cooks),
        })
    budgets, over, budget_error = over_budget(analysis)
    sizes = populations(files)
    externals = dict(analysis.externals) if flags.externals else None
    # The district-coupling list was already cut by `architecture`, so the
    # report measures the population it was cut from rather than the one it
    # received. `dropped: None` when the two disagree -- see `_district_pairs`.
    qualifying, raw_pairs = _district_pairs(analysis, arch)
    caps["coupling"] = {
        "id": "coupling",
        "kept": len(arch.coupling) if arch is not None else 0,
        "limit": MAX_DISTRICT_COUPLING,
        "dropped": None if qualifying is None else max(0, qualifying - MAX_DISTRICT_COUPLING),
        "population": qualifying,
        "measured": "district pairs ranked from git.coupling",
        "coChangePairs": raw_pairs,
    }

    report = {
        "repo": os.path.basename(os.path.abspath(analysis.root)) or analysis.root,
        "head": git.head[:12] if git is not None and git.head else "",
        "files": len(files),
        # Lines population (#131), named: `rows` is the data-rows total beside
        # it, so the header number can no longer be misread as the sum of the
        # per-file sizes underneath it.
        "loc": analysis.total_logical_loc,
        "rows": analysis.total_rows,
        "districts": len(layout.districts),
        "docCoverage": round(analysis.documented_files / max(1, len(files)), 4),
        "flags": {k: v for k, v in flags.to_dict().items() if k != "notes"},
        "notes": list(flags.notes),
        # The paths this city drew behind a symlink and never read (IMP-001).
        # Named here because this is the artifact that writes repository paths
        # in the clear: the note in `city.json` cannot, since
        # `manifest.flags.notes` is plaintext in every build.
        "symlinks": sorted(f.rel for f in files if f.is_symlink),
        "rules": arch.rules if arch is not None else "",
        "totals": totals(analysis),
        "hotspots": [
            {"path": f.rel, "rank": f.hotspot_rank, "commits": f.commits, "loc": f.logical_loc}
            for f in top("hotspots", lambda f: f.is_hotspot, lambda f: f.hotspot_rank, flags.hotspots)
        ],
        "oversized": [
            {"path": f.rel, "loc": f.logical_loc, "longest": f.longest_floor[0] if f.longest_floor else ""}
            for f in top("oversized", lambda f: f.is_oversized, lambda f: (-f.logical_loc, f.rel))
        ],
        "cycles": [list(c) for c in cut("cycles", analysis.cycles)],
        "violations": [
            {"from": src, "to": dst, "reason": reason}
            for src, dst, reason in cut("violations", arch.violations if arch is not None else [])
        ],
        "knowledge": [
            {"path": f.rel, "owner": f.primary_author, "awayDays": round(f.owner_away_days)}
            for f in top("knowledge", lambda f: f.knowledge_risk, lambda f: (-f.logical_loc, f.rel))
        ],
        "orphans": [
            f.rel for f in top("orphans", lambda f: f.is_orphan, lambda f: (-f.logical_loc, f.rel))
        ],
        "untested": [
            {"path": f.rel, "why": ", ".join(w for w, on in (("hotspot", f.is_hotspot), ("oversized", f.is_oversized), ("downtown", f.downtown)) if on)}
            for f in top("untested", lambda f: f.untested_risk, lambda f: (f.hotspot_rank or 10**9, -f.logical_loc))
        ],
        "drift": [
            {"path": f.rel, "declared": f.declared_owners, "actual": f.primary_author}
            for f in top("drift", lambda f: f.owner_drift, lambda f: (-f.logical_loc, f.rel))
        ],
        "complexity": [
            {"path": f.rel, "maxComplexity": f.brace_complexity}
            for f in top("complexity", lambda f: f.is_braced, lambda f: (-f.brace_complexity, f.rel))
        ],
        "coupling": [
            {"a": a, "b": b, "pairs": n, "commits": c} for a, b, n, c in (arch.coupling if arch is not None else [])
        ],
        "impact": [
            {"path": f.rel, "files": f.impact, "folders": f.impact_folders}
            for f in top("impact", lambda f: f.impact > 0 and not f.is_test, lambda f: (-f.impact, f.rel), flags.imports)
        ],
        "bugprone": [
            {"path": f.rel, "fixes": f.fix_commits, "commits": f.commits, "reverts": f.revert_commits}
            for f in top("bugprone", lambda f: f.is_bugprone, lambda f: (-f.fix_commits, -f.fix_ratio, f.rel))
        ],
        "defects": [
            {"path": f.rel, "fixes": f.fix_commits, "commits": f.commits, "ratio": f.fix_ratio}
            for f in top("defects", lambda f: f.is_defect, lambda f: (-f.fix_ratio, -f.fix_commits, f.rel), flags.defects)
        ],
        "rising": [
            {"path": f.rel, "rank": f.hotspot_rank}
            for f in top("rising", lambda f: f.is_rising_hotspot, lambda f: (f.hotspot_rank, f.rel), flags.trend)
        ],
        "hubs": [
            {"path": f.rel, "fanIn": f.import_in_degree, "fanOut": len(f.imports_resolved), "depth": f.import_depth}
            for f in top("hubs", lambda f: f.is_hub, lambda f: (-(f.import_in_degree + len(f.imports_resolved)), f.rel))
        ],
        "clones": [
            {"a": a, "b": b, "shared": ratio, "fingerprints": n}
            for a, b, ratio, n in cut("clones", analysis.clones)
        ],
        "hiddenCoupling": [
            {"a": a, "b": b, "commits": n} for a, b, n in cut("hiddenCoupling", analysis.hidden_couplings)
        ],
        "debt": [
            {"path": f.rel, "markers": len(f.debt) or f.debt_markers,
             "first": f"{f.debt[0][1]} line {f.debt[0][0]}: {f.debt[0][2]}" if f.debt else ""}
            for f in top("debt", lambda f: bool(f.debt or f.debt_markers), lambda f: (-(len(f.debt) or f.debt_markers), f.rel), flags.debt)
        ],
        "codes": [
            {"path": f.rel, "broken": list(f.code_violations)}
            for f in top("codes", lambda f: bool(f.code_violations), lambda f: (-len(f.code_violations), f.rel))
        ],
        "zones": [
            {"folder": key, "zone": d.zone, "abstractness": d.abstractness, "instability": d.instability,
             "distance": d.distance}
            for key, d in sorted(
                ((k, d) for k, d in (arch.districts.items() if arch is not None else []) if d.zone),
                key=lambda kv: (-kv[1].distance, kv[0]),
            )
        ],
        "externals": externals,
        "budgets": budgets,
        "overBudget": cut("overBudget", over),
        "overBudgetCount": len(over),
        "budgetError": budget_error,
        "districtTable": sorted(districts, key=lambda d: (-(d["ca"] + d["ce"]), d["folder"])),
        "fixWords": _fix_words(),
        "delta": None,
    }
    # A percentage is a claim about a population, so the population and its
    # size travel with every list the report states as a fraction of one.
    report["populations"] = {
        signal: count_population(sizes, signal, len(report[signal]))
        for signal in ("hotspots", "oversized", "bugprone", "hubs")
    }
    # #133/#166: the two import counts publish over different populations, so
    # each is named where its list is read, not three sections away.
    report["populations"]["fanin"] = "importers including tests and vendored"
    report["populations"]["impact"] = "transitive dependents excluding tests and vendored"
    if externals:
        # The declared total is the count of imported packages; the list beside
        # it is the cap. Naming only the total is a harbour sign reading
        # "cargo: 60" above forty crates -- and leaving the uncut list in the
        # JSON while the Markdown prints the cut one would be the same defect
        # with the two halves in two formats.
        externals["packages"] = cut("packages", externals["packages"])
    if delta:
        became = {}
        for signal, paths in delta["became"].items():
            if paths:
                became[signal] = cut("deltaBecame", paths)
        report["delta"] = {
            "baseline": delta["baseline"],
            "added": len(delta["added"]),
            "removed": len(delta["removed"]),
            # #131: a growth number carries its unit. "lines" keeps the
            # legacy key; "rows" growth is under "rows", never under "lines".
            "grown": [{"path": p, "lines": d, "unit": u} if u == "lines"
                      else {"path": p, "rows": d, "unit": u}
                      for p, d, u in cut("deltaGrown", delta["grown"])],
            "grownCount": len(delta["grown"]),
            "shrunk": [{"path": p, "lines": d, "unit": u} if u == "lines"
                       else {"path": p, "rows": d, "unit": u}
                       for p, d, u in cut("deltaShrank", delta["shrunk"])],
            "shrunkCount": len(delta["shrunk"]),
            "became": became,
            "becameCount": {signal: len(paths) for signal, paths in delta["became"].items() if paths},
            "resolved": {k: v for k, v in delta["resolved"].items() if v},
            "before": delta["before"],
            "after": delta["after"],
        }
    # Every list this report cut, in the order `CAPS` names them. Written last,
    # because the delta and the externals are cut after the body is built.
    report["caps"] = [caps[cap_id] for cap_id in CAPS if cap_id in caps]
    return report


def accepted_conditions() -> set[str]:
    """Every ``--fail-on`` name ``evaluate_gates`` can actually run.

    Derived from the three tables that decide it, never written out here: a bare
    signal and its ``-up`` form from ``TOTAL_KEYS``, ``new-<signal>`` from
    ``SIGNAL_ALIASES``, and the two budget spellings.  That is the point -- this
    set is what the CLI rejects an unrecognised condition against, so a fourth
    copy of the vocabulary typed anywhere would be a gate refusing a name it
    supports, which is the same drift that left ``--help`` naming 13 conditions
    while this set held far more (85 at the time of writing, derived — not
    typed — in `zion.py`'s parser and pinned by
    `tests/test_cli.py::FailOnHelpCompletenessTests`).
    """
    names = set(TOTAL_KEYS)
    names.update(f"{name}-up" for name in TOTAL_KEYS)
    names.update(f"new-{signal}" for signal in SIGNAL_ALIASES)
    names.update(("budgets", "budget"))
    return names


def unknown_conditions(conditions: list[str]) -> list[str]:
    """The conditions naming no gate, in the order given.

    Strips and lowercases exactly as ``evaluate_gates`` does, because a name it
    would only skip is not a condition and a condition the caller spelled in a
    different case still is one.  An empty token is not reported: it names
    nothing, and a list of nothing is the caller's own business.
    """
    accepted = accepted_conditions()
    return [raw.strip() for raw in conditions if raw.strip() and raw.strip().lower() not in accepted]


def format_conditions(width: int = 72) -> str:
    """The accepted conditions, sorted and wrapped, for an error that must say
    what the gate does accept rather than only what it does not.

    Every wrapped line keeps the comma that separates it from the next, so the
    block is one list a reader can copy and a reader with a script can split: a
    bare newline turns ``clones`` / ``clones-up`` into two lines that cannot be
    told from a break inside one name.
    """
    names = sorted(accepted_conditions())
    tokens = [f"{name}," for name in names[:-1]] + [names[-1]]
    lines: list[str] = []
    current = ""
    for token in tokens:
        candidate = f"{current} {token}" if current else token
        if current and len(candidate) > width:
            lines.append(current)
            current = token
        else:
            current = candidate
    lines.append(current)
    return "\n".join(lines)


def evaluate_gates(report: dict, conditions: list[str]) -> tuple[list[str], list[str]]:
    """(failures, unevaluable) for the ``--fail-on`` conditions."""
    failures: list[str] = []
    skipped: list[str] = []
    now = report["totals"]
    delta = report.get("delta")
    for raw in conditions:
        cond = raw.strip().lower()
        if not cond:
            continue
        if cond in ("budgets", "budget"):
            if not report.get("budgets"):
                skipped.append(f"{raw}: no budgets in the rules file (.zion/rules.json or zion.rules.json)")
            elif report.get("overBudgetCount"):
                first = report["overBudget"][0]
                failures.append(
                    f"{raw}: {report['overBudgetCount']} over budget, e.g. {first['path']} has "
                    f"{first['value']} {first['what']} (limit {first['limit']})"
                )
            continue
        if cond.startswith("new-"):
            signal = SIGNAL_ALIASES.get(cond[4:])
            if signal is None:
                skipped.append(f"{raw}: unknown signal")
            elif delta is None:
                skipped.append(f"{raw}: needs a baseline (--compare REV or --baseline FILE)")
            elif delta["became"].get(signal):
                failures.append(f"{raw}: {len(delta['became'][signal])} file(s) became {signal}, e.g. {delta['became'][signal][0]}")
        elif cond.endswith("-up"):
            key = TOTAL_KEYS.get(cond[:-3])
            if key is None:
                skipped.append(f"{raw}: unknown total")
            elif delta is None:
                skipped.append(f"{raw}: needs a baseline (--compare REV or --baseline FILE)")
            elif key not in delta["before"]:
                # A baseline written before this total existed has no number
                # for it: unevaluable, not a rise from 0 (#131). `lines`
                # against a v1 baseline is the same case — v1 recorded only
                # `loc`, so `lines-up` cannot be judged from it either.
                skipped.append(f"{raw}: baseline has no {key} total (written before it was recorded)")
            elif now.get(key, 0) > delta["before"].get(key, 0):
                failures.append(f"{raw}: {key} rose from {delta['before'].get(key, 0)} to {now.get(key, 0)}")
        else:
            key = TOTAL_KEYS.get(cond)
            if key is None:
                skipped.append(f"{raw}: unknown condition")
            elif now.get(key, 0) > 0:
                failures.append(f"{raw}: {now[key]} found")
    return failures, skipped


def utc_stamp(stamp: str) -> str:
    """`stamp` -- a build time written by `datetime.now().astimezone()` -- in UTC.

    Every other time this project shows a reader is UTC: `historyDate` in
    `viewer/js/main.js` is `toISOString()`, and `analyzer/gitmeta.py` parses
    commit dates to UTC epoch seconds precisely so that two machines agree. The
    one exception is a build stamp, which records the offset of whichever
    machine wrote it -- so a baseline built in Kiritimati reads
    ``2026-10-04T16:04:22+14:00`` and the same baseline built in New York reads
    ``2026-10-03T22:04:30-04:00``, which are different *days* on the page for
    what a reader cannot tell is the same night.

    The instant was never in doubt: the offset is right there in the string.
    What is wrong is showing a reader somebody else's wall clock under a heading
    that reads "Since", in a report whose every other number is UTC. So the
    offset is normalised in the *label*, not in the artifact: `summary.json`,
    `census.json` and `city.json` keep the stamp exactly as written, because
    they are data and something may legitimately want the builder's local time,
    while this is prose and only the reader is looking at it.

    A stamp this cannot read is returned unchanged rather than guessed at. The
    writer is `history.summarize`, so the shape is known -- but a baseline
    loaded from a hand-edited or older file need not be, and rendering a
    mangled label is worse than rendering an honest one.
    """
    text = (stamp or "").strip()
    if not text:
        return text
    try:
        moment = _dt.datetime.fromisoformat(text)
    except ValueError:
        return text
    if moment.tzinfo is None:
        # No offset means the writer never said one. Reading it as UTC would
        # invent a precision this function does not have.
        return text
    return moment.astimezone(_dt.timezone.utc).isoformat(timespec="seconds")


def render_markdown(report: dict) -> str:
    out: list[str] = []
    add = out.append
    caps = {row["id"]: row for row in report.get("caps", ())}
    add(f"# Architect's report: {report['repo']}")
    add("")
    head = f" at `{report['head']}`" if report["head"] else ""
    # #131: the header names its population. The lines total excludes data
    # rows and binaries; the rows total rides beside it, so neither number
    # can be mistaken for the sum of the other.
    rows_clause = f", {report['rows']:,} data rows" if report.get("rows") else ""
    add(f"{report['files']:,} files, {report['loc']:,} logical lines{rows_clause} in {report['districts']} districts{head}. "
        f"{_pct(report['docCoverage'])} of files are documented.")
    add("")
    t = report["totals"]
    add("| Signal | Now |" + (" Baseline | Change |" if report["delta"] else ""))
    add("|---|---|" + ("---|---|" if report["delta"] else ""))
    for key, label in (
        ("hotspots", "Hotspots"), ("oversized", "Oversized files"), ("cycles", "Import cycles"),
        ("violations", "Layering violations"), ("untested", "Untested risky files"), ("knowledge", "Knowledge risks"),
        ("orphans", "Possible dead code"), ("drift", "CODEOWNERS drift"), ("bugprone", "Bug-prone files"),
        ("defects", "Defect-prone files"), ("rising", "Rising hotspots"), ("hubs", "Hubs"),
        ("clones", "Clone pairs"), ("hiddenCoupling", "Hidden coupling pairs"),
        ("debt", "Debt markers"), ("codes", "Building-code breaches"), ("zonePain", "Folders in the zone of pain"),
        ("undeclared", "Undeclared packages"), ("files", "Files"), ("loc", "Logical lines (code, excl. data rows)"),
        ("rows", "Data rows"),
    ):
        row = f"| {label} | {t.get(key, 0):,} |"
        if report["delta"]:
            before = report["delta"]["before"].get(key, 0)
            change = t.get(key, 0) - before
            row += f" {before:,} | {'+' if change > 0 else ''}{change:,} |"
        add(row)
    add("")

    if report["delta"]:
        d = report["delta"]
        # `generated` is the last fallback and the only one that can be a date:
        # it is a build stamp, so it arrives carrying the writing machine's
        # offset. `utc_stamp` takes that out of the label -- see its docstring
        # for why the artifact keeps the offset and the prose does not.
        label = (
            d["baseline"].get("label")
            or (d["baseline"].get("head") or "")[:12]
            or utc_stamp(d["baseline"].get("generated", ""))
        )
        add(f"## Since {label}")
        add("")
        add(f"{d['added']} file(s) added, {d['removed']} removed, {d['grownCount']} grown and "
            f"{d['shrunkCount']} shrunk by 10% or more.")
        for signal, paths in d["became"].items():
            add(f"- **Became {signal}:** " + ", ".join(f"`{p}`" for p in paths))
            hidden = d["becameCount"][signal] - len(paths)
            if hidden:
                add(f"- …and {hidden} more file(s) that became {signal}, not shown "
                    f"({len(paths)} of {d['becameCount'][signal]}, cut at {LIST_LIMIT}).")
        for signal, count in d["resolved"].items():
            add(f"- **No longer {signal}:** {count} file(s)")
        if d["grown"]:
            def _grown(g):
                if g.get("unit") == "rows":
                    return f"`{g['path']}` (+{g['rows']} rows)"
                return f"`{g['path']}` (+{g['lines']})"
            add("- **Grew most:** " + ", ".join(_grown(g) for g in d["grown"][:5]))
        for cap_id, noun in (("deltaGrown", "grown file"), ("deltaShrank", "shrunk file")):
            row = caps.get(cap_id)
            if row and row["dropped"]:
                add(f"- {cut_line(row, noun)}")
        add("")

    sizes = report.get("populations", {})

    def section(title, items, render, empty="None found.", cap=None, noun="entry", population=None):
        add(f"## {title}")
        add("")
        if population:
            add(population_sentence(population))
            add("")
        if not items:
            add(empty)
        for item in items:
            add(f"- {render(item)}")
        row = caps.get(cap) if cap else None
        if row and row["dropped"]:
            add(f"- {cut_line(row, noun)}")
        add("")

    flags = report["flags"]
    section("Hotspots (change frequency × size)", report["hotspots"],
            lambda h: f"#{h['rank']} `{h['path']}` — {h['commits']} commits, {h['loc']:,} lines",
            "Disabled: too little history." if not flags.get("hotspots") else "None found.",
            cap="hotspots", noun="hotspot", population=sizes.get("hotspots"))
    section("Oversized files", report["oversized"],
            lambda o: f"`{o['path']}` — {o['loc']:,} lines" + (f"; split out `{o['longest']}` first" if o["longest"] else ""),
            cap="oversized", noun="file", population=sizes.get("oversized"))
    section("Import cycles", report["cycles"], lambda c: " → ".join(f"`{p}`" for p in c),
            cap="cycles", noun="cycle")
    rules = report["rules"]
    section(f"Layering violations ({'rules: ' + rules if rules and rules != 'majority' else 'against the majority direction between folders'})",
            report["violations"], lambda v: f"`{v['from']}` imports `{v['to']}` — {v['reason']}",
            "No imports resolved." if not flags.get("imports") else "None found.",
            cap="violations", noun="violation")
    section("Untested risky files", report["untested"], lambda u: f"`{u['path']}` ({u['why']})",
            "Disabled: no test could be linked to a source file." if not flags.get("tests") else "None found.",
            cap="untested", noun="file")
    section("Knowledge risk (main owner inactive 6+ months)", report["knowledge"],
            lambda k: f"`{k['path']}` — {k['owner']}, away {k['awayDays']} days",
            cap="knowledge", noun="file")
    section("Branch-heavy code (15+ decision points)", report["complexity"],
            lambda c: f"`{c['path']}` — {c['maxComplexity']} decision points",
            cap="complexity", noun="file")
    if flags.get("codeowners"):
        section("CODEOWNERS drift", report["drift"],
                lambda d: f"`{d['path']}` — declared {', '.join(d['declared'])}, written by {d['actual']}",
                cap="drift", noun="file")
    section("Possible dead code", report["orphans"], lambda p: f"`{p}`",
            cap="orphans", noun="file")
    section("Blast radius (excluding tests and vendored): files that transitively import it", report["impact"],
            lambda i: f"`{i['path']}` — {i['files']:,} file(s) in {i['folders']} folder(s) (excluding tests and vendored dependents)",
            "No imports resolved." if not flags.get("imports") else "None found.",
            cap="impact", noun="file")
    # The vocabulary the two lists below are counted with, read out of the
    # pattern that counts them: the report must not quote a fix word the
    # analyzer does not use, nor use one it will not count.
    fix = report.get("fixWords") or {}
    if fix.get("words"):
        quoted = ", ".join(f"`{w}`" for w in fix["words"])
        add("> **What counts as a fix.** A commit counts as a fix when its subject matches "
            f"`{fix['source']}`: {quoted}"
            + (f", or a closing verb with an issue number (`{'`, `'.join(fix['forms'])}`)"
               if fix.get("forms") else "")
            + f". `revert` is in that pattern and is then taken back out: the analyzer counts "
            f"`is_fix(subject) and not is_revert(subject)`, so a commit whose subject starts "
            f"\"revert\" or \"back out\" is counted as a revert and never as a fix "
            f"(`{fix['revertPattern']}`).")
        add("")
    section("Bug-prone files (commits that fix them)", report["bugprone"],
            lambda b: f"`{b['path']}` — {b['fixes']} of {b['commits']} commits are fixes"
            + (f", {b['reverts']} revert(s)" if b["reverts"] else ""),
            "No commit subject names a fix." if not flags.get("defects") else "None found.",
            cap="bugprone", noun="file", population=sizes.get("bugprone"))
    section("Defect-prone files (share of fix commits)", report["defects"],
            lambda d: f"`{d['path']}` — {d['fixes']} of {d['commits']} commits are fixes ({_pct(d['ratio'])})",
            "Disabled: too few commit subjects read as fixes." if not flags.get("defects") else "None found.",
            cap="defects", noun="file")
    section("Rising hotspots (busier this quarter than the last)", report["rising"],
            lambda r: f"#{r['rank']} `{r['path']}`",
            "Disabled: needs 10+ commits over five months." if not flags.get("trend") else "None found.",
            cap="rising", noun="file")
    section("Hubs (top tenth of both importers and imports; fan-in including tests and vendored)", report["hubs"],
            lambda h: f"`{h['path']}` — imported by {h['fanIn']} (including tests and vendored), imports {h['fanOut']}, depth {h['depth']}",
            cap="hubs", noun="file", population=sizes.get("hubs"))
    section("Copied code (clone twins)", report["clones"],
            lambda c: f"`{c['a']}` ≈ `{c['b']}` — {_pct(c['shared'])} of the smaller file's fingerprints shared",
            cap="clones", noun="pair")
    section("Hidden coupling (change together, no import)", report["hiddenCoupling"],
            lambda h: f"`{h['a']}` ↔ `{h['b']}` — {h['commits']} shared commits",
            "Disabled: too little history or no resolved imports." if not flags.get("coupling") else "None found.",
            cap="hiddenCoupling", noun="pair")
    section("Written-down debt (TODO / FIXME / HACK)", report["debt"],
            lambda d: f"`{d['path']}` — {d['markers']} marker(s)" + (f"; {d['first']}" if d["first"] else ""),
            cap="debt", noun="file")
    if report["codes"] or flags.get("codes"):
        section("Building-code breaches (.zion/rules.json)", report["codes"],
                lambda c: f"`{c['path']}` — " + "; ".join(c["broken"]),
                cap="codes", noun="file")
    if report.get("budgets") or report.get("budgetError"):
        limits = ", ".join(f"{k} {v}" for k, v in report["budgets"].items())
        section(f"Over budget ({limits or 'no valid budgets'})", report["overBudget"],
                lambda o: f"`{o['path']}` — {o['value']} {o['what']} (limit {o['limit']})",
                report.get("budgetError") or "Every file is within budget.",
                cap="overBudget", noun="file")
    section("Main sequence: folders far from A + I = 1", report["zones"],
            lambda z: f"`{z['folder']}` — zone of {z['zone']} (A {z['abstractness']:.2f}, I {z['instability']:.2f}, "
            f"D {z['distance']:.2f})")
    ext = report["externals"]
    if ext:
        packages = caps["packages"]["kept"] if "packages" in caps else len(ext["packages"])
        analyzer_cut = ext.get("packagesTruncated")
        add("## External dependencies")
        add("")
        add(f"{ext['total']} third-party package(s) imported; manifests: "
            + (", ".join(f"`{m}`" for m in ext["manifests"]) or "none found")
            + (f". All {ext['total']} are tabulated below." if packages >= ext["total"] else
               f". The {packages} heaviest are tabulated below, out of the {ext['total']} imported"
               + (f", of which {analyzer_cut} had already been cut by the analyzer."
                  if isinstance(analyzer_cut, int) and analyzer_cut else ".")))
        if "packages" in caps and caps["packages"]["dropped"]:
            add("")
            add(f"- {cut_line(caps['packages'], 'package')} `total` is the true count of "
                "imported packages, not the length of the table.")
        add("")
        add("| Package | Ecosystem | Files | Folders | Declared |")
        add("|---|---|---|---|---|")
        for p in ext["packages"]:
            declared = "yes" if p["declared"] else ("**no**" if ext["manifests"] else "—")
            add(f"| `{p['name']}` | {p['ecosystem']} | {p['files']} | {p['folders']} | {declared} |")
        add("")
        if ext["undeclared"]:
            add("- **Imported, not declared:** " + ", ".join(f"`{n}`" for n in ext["undeclared"]))
        if ext["unused"]:
            add("- **Declared, never imported:** " + ", ".join(f"`{n}`" for n in ext["unused"]))
        add("")
    coupling_cap = caps.get("coupling")
    section("Folders that change together", report["coupling"],
            lambda c: f"`{c['a']}` ↔ `{c['b']}` — {c['pairs']} file pairs, {c['commits']} shared commits",
            "Disabled: too little history." if not flags.get("coupling") else "None found.",
            cap="coupling", noun="folder pair")
    if coupling_cap and coupling_cap.get("coChangePairs"):
        ranked = coupling_cap.get("population")
        add(f"Ranked from {coupling_cap['coChangePairs']:,} recorded co-change file pairs in this "
            f"repository's history"
            + (f", grouped into {ranked} folder pair(s) that changed together; the strongest "
               f"{MAX_DISTRICT_COUPLING} are listed." if ranked else "."))
        add("")

    add("## Folders")
    add("")
    # "Lines" is the lines population (#131); a folder's data rows ride in
    # their own column, so the two never sum into one unlabelled number.
    add("| Folder | Files | Lines | Data rows | Ca | Ce | Instability | A | D | Violations | Bus factor | Recent people | Tested | Ask |")
    add("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for d in report["districtTable"]:
        inst = "—" if d["instability"] is None else f"{d['instability']:.2f}"
        a = "—" if d.get("abstractness") is None else f"{d['abstractness']:.2f}"
        dist = "—" if d.get("distance") is None else f"{d['distance']:.2f}" + (f" ({d['zone']})" if d.get("zone") else "")
        people = str(d.get("recentAuthors", 0)) + (" (many cooks)" if d.get("manyCooks") else "")
        add(f"| `{d['folder']}` | {d['files']} | {d['loc']:,} | {d.get('rows', 0):,} | {d['ca']} | {d['ce']} | {inst} | {a} | {dist} | "
            f"{d['violations']} | {d['busFactor']} | {people} | {d['tested'] or '—'} | {', '.join(d['experts']) or '—'} |")
    add("")
    experts_cap = caps.get("districtExperts")
    if experts_cap and experts_cap["dropped"]:
        add(f"- {cut_line(experts_cap, 'name')} That cap is per folder, summed over the "
            f"{len(report['districtTable'])} folders above.")
        add("")
    if report.get("symlinks"):
        add("## Symlinks")
        add("")
        add(f"{len(report['symlinks'])} path(s) in this repository cross a symlink -- the path itself, "
            "or a directory above it -- and are drawn as buildings that are never read: what a link "
            "points at can live outside this repository, so nothing behind one is measured or quoted. "
            "`git ls-files -s` lists mode `120000` entries, which is where the links themselves are.")
        add("")
        for rel in report["symlinks"]:
            add(f"- `{rel}`")
        add("")
    if report["notes"]:
        add("## Notes")
        add("")
        for note in report["notes"]:
            add(f"- {note}")
        add("")
    return "\n".join(out)

