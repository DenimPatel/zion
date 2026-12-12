"""Architect's signals: where a repository would most repay attention.

Everything here is derived from numbers `metrics.py` already measured -- no
file is re-read and no extra git call is made. Each signal is relative to
*this* repository (a percentile, not a fixed cut-off) wherever a fixed number
would mean something different in a 50-file repo and a 50,000-file one, and
each is gated on the same degeneration flag as the data it stands on:

- **Hotspot**: changed often *and* large. Change frequency times size is the
  classic place where refactoring pays back soonest; either alone is not a
  smell (a big stable file is fine, a small busy one is cheap to change).
- **Knowledge risk**: one author wrote at least half the file and has not
  committed anywhere in the repo for a long while -- the tenant moved out.
- **Oversized**: in the top 5% by logical lines *and* past an absolute floor,
  so a repo of ten-line files does not call its biggest one oversized.
- **Orphan candidate**: nothing in the repo imports it, it is not an entry
  point, and it has sat untouched for months. Import resolution is
  best-effort (Python `ast`, relative JS/TS paths), so this is a question to
  ask, never a verdict -- and it is raised only for a language something else
  in this repo is imported *into* (``resolved_languages``, built from the
  languages of the resolved *targets*). If nothing in that language is ever an
  import target, the resolver learned nothing about the language, and
  "nothing imports it" would be its silence rather than evidence.
- **Import cycle**: strongly connected components of the resolved import
  graph with more than one member.
- **Blast radius** (impact): how many files transitively import this one --
  everything a change here can reach. Tests and vendored code are not counted
  as dependents. Exact, and near-linear: one pass over the import graph's
  strongly connected components, carrying each one's dependents as an integer
  bitset that is dropped as soon as the last component that needs it is done.
- **Bug-prone**: the files whose commits most often say they fix something
  (fix, bug, hotfix, regression in the subject). Churn says a file changes;
  this says it keeps *breaking*. Top 5% by fix commits, with at least two of
  them and a quarter of the file's commits.
- **Defect-prone**: an unusually high share of the file's commits read as
  fixes (`gitmeta.FIX_RE`). Top decile, at least five commits and two fixes,
  and only when the repo's commit subjects say "fix" often enough to mean it.
- **Trend**: the last quarter's commits against the quarter before; a
  hotspot that is *rising* is the refactor that gets more expensive by the
  week. The shape needs only the two buckets; the hotspot behind it also needs
  the churn gate, so a single-file-commit history gets a live trend lens and
  an empty rising list.
- **Hub**: top decile of both fan-in and fan-out -- a change there ripples
  up and down the import graph at once. Claimed only over a population big
  enough for a decile to be a decile, and the note names the population and
  the absolute degree cut that actually decides a hub.
- **Import depth**: the longest chain of imports reachable from a file, with
  cycles collapsed to one step. Deep chains are where a leaf change travels.
- **Debt markers**: TODO/FIXME/HACK/XXX comments, counted and listed per file,
  and *per definition* as well -- a marker knows its line, so "which floor is
  on fire" is a lookup. Per-definition churn is not available (`gitmeta`
  records no line ranges) and says `-1` rather than zero.
- **Old and central**: `age_days` times `impact`, one number instead of two
  facts side by side. `metrics._finalize_zombies` excludes a file with an
  impact, so without this the old-and-central file is in no list at all.

Every list states the population it was taken over. `review()["populations"]`
names them, because a count with no population is a number over "the
repository", which is not a set -- and `health.review()` and `report.py` each
shipped an impact list under one name while filtering different sets.

Vendored third-party code (`vendor/`, `third_party/`, `*.min.js`, ...) is left
out of every signal: it is not this repository's to split or own.

All times are measured back from the repository's newest commit, never the
wall clock, so a build is reproducible and an old clone reads as it was.
"""

from __future__ import annotations

from .gitmeta import BUCKET_DAYS

HOTSPOT_FRACTION = 0.05
OVERSIZED_PERCENTILE = 0.95
OVERSIZED_MIN_LOC = 400
STALE_DAYS = 180.0
OWNER_AWAY_DAYS = 180.0
REVIEW_LIMIT = 15
# int.bit_count is Python 3.10+; the fallback is only ever slower, never wrong.
_popcount = int.bit_count if hasattr(int, "bit_count") else (lambda value: bin(value).count("1"))
BUGPRONE_FRACTION = 0.05
BUGPRONE_MIN_FIXES = 2
BUGPRONE_MIN_RATIO = 0.25
# The deeper signals: defect-prone, trend, hubs.
MIN_HISTORY_COMMITS = 10
DEFECT_PERCENTILE = 0.9
DEFECT_MIN_COMMITS = 5
DEFECT_MIN_FIXES = 2
DEFECT_MIN_RATIO = 0.3
TREND_MONTHS = 3  # a quarter, in gitmeta's 30-day buckets
# The trend reads two halves of `TREND_MONTHS` buckets, both counted back from
# the repository's own newest commit: days 0..90 against days 90..180. So the
# window it actually reads is `TREND_WINDOW_DAYS`, and naming it is the point --
# the constant the gate used to hold was a bare 150 days, a span *no* bucket
# loop can fill, because the loop reads 180. The lens therefore came on with
# the oldest bucket of the comparison still empty, read it as zero commits, and
# drew a flat "steady" line for a file that had never been measured against
# anything.
TREND_HALF_WINDOW_DAYS = TREND_MONTHS * BUCKET_DAYS
TREND_WINDOW_DAYS = TREND_HALF_WINDOW_DAYS * 2
# The floor below which there is no shape over time at all, and the lens goes
# off rather than drawing a one-entry scale. It sits *inside* the window on
# purpose: a repository that reaches the far edge of the "before" half, or
# nearly, still has a comparison worth drawing, and switching the whole lens
# off over a missing third bucket would throw away a rising file it can
# actually see. The gap between this floor and the full window is not guessed
# at per build -- `_finalize_trend` writes a note naming the bucket it could
# not fill.
TREND_MIN_SPAN_DAYS = 150.0
# How many definitions one building names in its per-floor risk list, and where
# the two halves of that list come from. The list exists because a red lamp on a
# 900-line module says nothing about which of its forty functions keeps
# breaking; the cap exists because a file with fifty TODOs spread over thirty
# definitions must say that five of them were shown, not read as a verdict on
# all thirty. Both numbers are disclosed in `flags.notes` when they bite.
FLOOR_RISK_LIMIT = 5
HUB_PERCENTILE = 0.9
HUB_MIN_DEGREE = 3
# A decile needs a population to be a decile *over*. `_rank` gives every tied
# value the higher rank, so a subpopulation in which every file reads 3-in and
# 3-out returns rank 1.0 for all of them: on three files "the top tenth of the
# repository" is every file in the repository, which is an arithmetic artefact
# and not a finding. The floor is `metrics.MIN_FOR_RELATIVE_SPLIT` (8), the
# same population at which that file stops ranking archetypes by percentile and
# falls back to absolute thresholds, because below it a percentile is a
# rounding artefact. `HUB_MIN_DEGREE` is what actually decides a hub, and the
# note `_finalize_hubs` writes says so, so a reader can tell which rule did the
# work rather than being told "top tenth" by both.
HUB_MIN_POPULATION = 8
# The defect layer's repository gate, deliberately mirroring the per-file one it
# feeds (`DEFECT_MIN_COMMITS`, `DEFECT_MIN_FIXES`, `DEFECT_MIN_RATIO`): a repo
# with too little history, or a single fix-shaped commit in a thousand, cannot
# say a file keeps breaking, and a legend row that can only be empty is a worse
# lie than no row at all. The commit floor is `DEFECT_MIN_COMMITS` -- no file can
# be defect-prone below it, so a stricter gate would switch off a signal that had
# something to say; the fix floor is one commit above what any *single* file
# needs, so more than one file could qualify; and the ratio keeps a big
# repository from being called defect-prone on three fixes.
REPO_DEFECT_MIN_COMMITS = DEFECT_MIN_COMMITS
REPO_DEFECT_MIN_FIXES = DEFECT_MIN_FIXES + 1
REPO_DEFECT_MIN_RATIO = 0.05

# Third-party code copied into the tree: not this repository's to refactor, so
# it is never a hotspot, oversized, an orphan or a knowledge risk.
VENDOR_DIRS = {"vendor", "vendors", "third_party", "thirdparty", "third-party", "external", "extern", "node_modules"}
VENDOR_SUFFIXES = (".min.js", ".min.css", "-min.js", ".bundle.js")


def is_vendored(rel: str) -> bool:
    parts = rel.lower().split("/")
    return any(part in VENDOR_DIRS for part in parts[:-1]) or parts[-1].endswith(VENDOR_SUFFIXES)


# Languages whose imports `metrics._finalize_downtown` can resolve at all.
IMPORT_LANGUAGES = ("python", "javascript", "typescript")
# Files that are reached by convention, not by import.
CONVENTIONAL_ENTRY_NAMES = {
    "__init__.py", "__main__.py", "setup.py", "conftest.py", "manage.py", "wsgi.py", "asgi.py",
    "index.js", "index.ts", "index.jsx", "index.tsx", "main.js", "main.ts",
}


def _is_code(record) -> bool:
    return not (
        record.is_binary or record.rows is not None or record.is_doc or record.is_ruin or is_vendored(record.rel)
    )


def _rank(values: list[tuple[str, float]]) -> dict[str, float]:
    """Percentile rank 0..1 of positive values; ties share the higher rank.

    The one percentile implementation in the analyzer. ``metrics._percentile_ranks``
    delegates here, because the two used to disagree about ties: a tie broken by
    position (sort order, or the order a dict was filled in) makes a file's score
    depend on where its path happened to sort -- `git ls-files` order, for the
    downtown components -- which is not a property of the file. Ties share the
    higher rank, so equal inputs always produce equal output, from both entry
    points and whatever order the caller collected them in.
    """
    positive = sorted((v, k) for k, v in values if v > 0)
    total = len(positive)
    ranks: dict[str, float] = {}
    i = 0
    while i < total:
        j = i
        while j + 1 < total and positive[j + 1][0] == positive[i][0]:
            j += 1
        for _, key in positive[i : j + 1]:
            ranks[key] = (j + 1) / total
        i = j + 1
    return ranks


def bus_factor(authors: dict[str, int]) -> int:
    """Fewest authors whose added lines reach half the file's added lines."""
    total = sum(v for v in authors.values() if v > 0)
    if total <= 0:
        return len(authors) and 1
    running = 0
    for count, value in enumerate(sorted((v for v in authors.values() if v > 0), reverse=True), start=1):
        running += value
        if running * 2 >= total:
            return count
    return len(authors)


def strongly_connected(edges: dict[str, set[str]], all_components: bool = False) -> list[list[str]]:
    """Tarjan's algorithm, iterative so a deep import chain cannot hit the
    recursion limit. Returns only components with more than one member,
    largest first -- or, with ``all_components``, every component in the order
    Tarjan finishes them.

    ``edges[a]`` holds the nodes ``a`` points at, so a component is emitted
    *after* every component it imports (everything reachable along its
    outgoing edges). That is the whole ordering guarantee, and it is the
    opposite direction from what a reader usually wants: to visit a node's
    *importers* you must walk this list backwards, which is exactly what
    :func:`_finalize_impact` does. Anyone treating the list as "dependents
    first" will silently compute the wrong blast radius.
    """
    index_of: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    components: list[list[str]] = []
    counter = 0

    nodes = sorted(set(edges) | {t for targets in edges.values() for t in targets})
    for start in nodes:
        if start in index_of:
            continue
        work = [(start, iter(sorted(edges.get(start, ()))))]
        index_of[start] = low[start] = counter
        counter += 1
        stack.append(start)
        on_stack.add(start)
        while work:
            node, children = work[-1]
            advanced = False
            for child in children:
                if child not in index_of:
                    index_of[child] = low[child] = counter
                    counter += 1
                    stack.append(child)
                    on_stack.add(child)
                    work.append((child, iter(sorted(edges.get(child, ())))))
                    advanced = True
                    break
                if child in on_stack:
                    low[node] = min(low[node], index_of[child])
            if advanced:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index_of[node]:
                members = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    members.append(member)
                    if member == node:
                        break
                if all_components or len(members) > 1:
                    components.append(sorted(members))
    if not all_components:
        components.sort(key=lambda c: (-len(c), c[0]))
    return components


def finalize_health(analysis, git) -> None:
    """Fill every file's architect signals and the matching repo flags."""
    files = analysis.files
    flags = analysis.flags
    head = git.last_ts if git is not None and git.available else 0.0

    # -- people -------------------------------------------------------------
    for record in files:
        record.author_count = len(record.authors)
        record.bus_factor = bus_factor(record.authors) if record.authors else 0
        if flags.authorship and head and record.primary_author:
            owner_last = git.author_last_ts.get(record.primary_author, 0.0)
            record.owner_away_days = max(0.0, (head - owner_last) / 86400.0) if owner_last else 0.0
            record.owner_inactive = record.owner_away_days >= OWNER_AWAY_DAYS
            record.knowledge_risk = (
                record.owner_inactive and record.ownership_share >= 0.5 and record.commits >= 1 and _is_code(record)
            )
    flags.knowledge = flags.authorship and any(f.knowledge_risk for f in files)
    if flags.authorship and not flags.knowledge:
        flags.notes.append("Every main owner has committed within the last six months - no knowledge-risk flags.")

    # -- size ---------------------------------------------------------------
    code = [f for f in files if _is_code(f)]
    size_ranks = _rank([(f.rel, float(f.logical_loc)) for f in code])
    for record in files:
        record.size_pct = size_ranks.get(record.rel, 0.0)
        record.is_oversized = (
            _is_code(record) and record.size_pct >= OVERSIZED_PERCENTILE and record.logical_loc >= OVERSIZED_MIN_LOC
        )
        definitions = [fl for fl in record.floors if fl.kind in ("function", "method")] or [
            fl for fl in record.floors if fl.kind not in ("heading", "cell", "section")
        ]
        if definitions:
            longest = max(definitions, key=lambda fl: (fl.loc, -fl.line))
            record.longest_floor = (longest.name, int(longest.loc))
        record.max_complexity = max((int(fl.complexity) for fl in record.floors), default=0)
        # Old AND central is one finding, not two facts side by side, and it is
        # read after the impact pass below: -1 here means "not measured yet".
        record.age_impact = -1.0

    # -- hotspots -----------------------------------------------------------
    if flags.churn:
        commit_ranks = _rank([(f.rel, float(f.commits)) for f in code])
        scored = []
        for record in code:
            score = commit_ranks.get(record.rel, 0.0) * size_ranks.get(record.rel, 0.0)
            record.hotspot = round(score, 4)
            if score > 0:
                scored.append(record)
        scored.sort(key=lambda f: (-f.hotspot, -f.commits, f.rel))
        cutoff = max(1, round(len(code) * HOTSPOT_FRACTION))
        for rank, record in enumerate(scored, start=1):
            record.hotspot_rank = rank
            record.is_hotspot = rank <= cutoff
    flags.hotspots = flags.churn and any(f.is_hotspot for f in files)

    # -- defects, trend and debt ----------------------------------------------
    _finalize_defects(analysis, git, code)
    _finalize_trend(analysis, git, code)
    # Vendored code's TODOs are its upstream's, not this repository's.
    for record in files:
        if record.debt and is_vendored(record.rel):
            record.debt = []
    flags.debt = any(f.debt_markers or f.debt for f in code)
    if not flags.debt:
        flags.notes.append("No TODO / FIXME / HACK / XXX markers in code comments - debt potholes disabled.")
    flags.notes.append(
        f"Debt markers are counted and listed over this repository's {len(code)} code file(s) -- vendored, "
        f"binary, documentation and data paths are outside the population, so the list and the total are "
        f"over the same files."
    )
    _finalize_floor_risks(analysis, files)

    # -- imports: orphans and cycles -----------------------------------------
    flags.imports = any(f.imports_resolved for f in files)
    # A submodule importing its own package's __init__ (to reach a re-export)
    # while the __init__ imports the submodule is how Python packages are
    # built, not a design smell -- those edges are left out of cycle search.
    edges: dict[str, set[str]] = {}
    for record in files:
        targets = {t for t in record.imports_resolved if not t.endswith("/__init__.py")}
        if targets:
            edges[record.rel] = targets
    if not flags.imports:
        flags.notes.append(
            "No imports resolved - orphan, import-cycle and import-depth checks disabled."
        )
        return

    resolved_languages = {f.language for f in files if f.import_in_degree > 0}
    for record in files:
        if record.language not in IMPORT_LANGUAGES or record.language not in resolved_languages:
            continue
        if not _is_code(record) or record.is_test or record.is_config:
            continue
        if record.import_in_degree > 0 or record.name in CONVENTIONAL_ENTRY_NAMES:
            continue
        if any(fl.is_entrypoint for fl in record.floors):
            continue
        idle = max(0.0, (head - record.last_ts) / 86400.0) if (head and record.last_ts) else None
        if idle is None or idle < STALE_DAYS:
            continue
        record.is_orphan = True

    by_rel = {f.rel: f for f in files}
    _finalize_impact(files, by_rel)
    _finalize_age_impact(files, flags.age)
    flags.notes.append(
        f"Blast radius is listed over every non-test file ({sum(1 for f in files if not f.is_test)} of them) "
        f"-- vendored code included as targets, because who imports a vendored library is still a blast radius -- which "
        f"is the same population report.py's impact list uses; dependents counted excluding tests and vendored, unlike fan-in, which counts importers including tests and vendored."
    )
    analysis.cycles = strongly_connected(edges)
    for cycle_id, members in enumerate(analysis.cycles, start=1):
        for rel in members:
            record = by_rel.get(rel)
            if record is not None:
                record.cycle_id = cycle_id
                record.cycle_size = len(members)

    _finalize_hubs(analysis, code)
    _finalize_depth(analysis, edges, by_rel)


def _finalize_defects(analysis, git, code) -> None:
    """Defect-prone and bug-prone files, both read off fix-like commit subjects.

    Two lenses on the same history: defect-prone ranks a file's fix *share*
    against its own commit count (top decile), bug-prone ranks the raw number
    of fix commits (top slice). Keeping both costs one pass and lets the
    report, the index and the City Guide each pick the reading they draw.
    """
    flags = analysis.flags
    fixes = git.fix_commits if git is not None and git.available else 0
    commits = git.commit_count if git is not None and git.available else 0
    # Its own rule, not the crane's, but a floor like every other one: a run of
    # single-file fix commits still says a file keeps breaking, and one "fix"
    # subject in a repository's whole history says nothing at all.
    flags.defects = (
        fixes >= REPO_DEFECT_MIN_FIXES
        and commits >= REPO_DEFECT_MIN_COMMITS
        and fixes >= REPO_DEFECT_MIN_RATIO * commits
    )
    if not flags.defects:
        flags.notes.append(
            f"Too little fix history to judge defect-prone files ({fixes} fix commit(s) in {commits}) "
            f"- bug-prone smoke disabled."
        )
        return
    for record in code:
        record.fix_ratio = round(record.fix_commits / record.commits, 4) if record.commits else 0.0
    # Defect-prone: an unusually high share of the file's commits read as fixes.
    busy = [f for f in code if f.commits >= DEFECT_MIN_COMMITS and not is_vendored(f.rel)]
    ranks = _rank([(f.rel, f.fix_ratio) for f in busy])
    for record in busy:
        record.is_defect = (
            ranks.get(record.rel, 0.0) >= DEFECT_PERCENTILE
            and record.fix_commits >= DEFECT_MIN_FIXES
            and record.fix_ratio >= DEFECT_MIN_RATIO
        )
    # Bug-prone: the top slice by raw fix commits, with a real share of them.
    ranked = sorted(
        (f for f in code if f.fix_commits >= BUGPRONE_MIN_FIXES and f.fix_ratio >= BUGPRONE_MIN_RATIO),
        key=lambda f: (-f.fix_commits, -f.fix_ratio, f.rel),
    )
    cutoff = max(1, round(len(code) * BUGPRONE_FRACTION))
    for record in ranked[:cutoff]:
        record.is_bugprone = True


def _finalize_trend(analysis, git, code) -> None:
    """Rising, steady or cooling: the last quarter against the one before.

    ``trend`` is a gate on the *shape over time* only: the per-file `trend`
    value is a comparison of two activity buckets and needs no crane, no
    co-change and no hotspot. `is_rising_hotspot` is a different thing -- a
    hotspot that is rising -- and it can only be true where `flags.churn` let a
    hotspot exist at all. So a repository that clears `trend` without clearing
    `churn` still has a working trend lens and an empty rising list; the note
    below says so, rather than the row looking broken.

    The window the comparison reads is `TREND_WINDOW_DAYS` (days 0-90 against
    days 90-180 back from HEAD). `TREND_MIN_SPAN_DAYS` is the floor at which a
    comparison still exists; a history that reaches the floor but not the full
    window keeps the lens and is told, in `flags.notes`, exactly which bucket
    it could not fill. Without that note the missing bucket reads as zero
    commits, and zero commits in the "before" half is the one value that turns
    a cooling file into a rising one.
    """
    flags = analysis.flags
    available = git is not None and git.available
    span = (git.last_ts - git.first_ts) / 86400.0 if available else 0.0
    commits = git.commit_count if available else 0
    # Its own rule, not the crane's: a history of one-file commits still has
    # a shape over time.
    flags.trend = bool(available and commits >= MIN_HISTORY_COMMITS and span >= TREND_MIN_SPAN_DAYS)
    if not flags.trend:
        flags.notes.append(
            f"Trend lens off: {commits} commit(s) over {span:.0f} days, and the comparison needs at least "
            f"{MIN_HISTORY_COMMITS} commits spanning {TREND_MIN_SPAN_DAYS:.0f} of the "
            f"{TREND_WINDOW_DAYS:.0f} days it reads (0-{TREND_HALF_WINDOW_DAYS:.0f} against "
            f"{TREND_HALF_WINDOW_DAYS:.0f}-{TREND_WINDOW_DAYS:.0f})."
        )
        return
    unfilled = _unfilled_trend_bucket(span)
    if unfilled is not None:
        low, high = unfilled
        flags.notes.append(
            f"Trend reads days 0-{TREND_HALF_WINDOW_DAYS:.0f} against days "
            f"{TREND_HALF_WINDOW_DAYS:.0f}-{TREND_WINDOW_DAYS:.0f} back from the newest commit, but this "
            f"history reaches {span:.0f} days, so the {low:.0f}-{high:.0f} day bucket cannot be filled: "
            f"'steady' there is not evidence that nothing changed."
        )
    if not flags.churn:
        flags.notes.append(
            "Too little churn history for hotspots - the trend lens is live, but no file can be a rising hotspot."
        )
    for record in code:
        activity = record.activity or []
        recent = sum(activity[:TREND_MONTHS])
        before = sum(activity[TREND_MONTHS : TREND_MONTHS * 2])
        if recent >= 2 and recent >= before * 1.5 + 1:
            record.trend = 1
        elif before >= 2 and recent * 2 <= before:
            record.trend = -1
        record.is_rising_hotspot = record.is_hotspot and record.trend == 1


def _unfilled_trend_bucket(span_days: float) -> tuple[float, float] | None:
    """The oldest ``BUCKET_DAYS`` window this history cannot reach, if any.

    The window the trend reads is ``TREND_WINDOW_DAYS`` wide and the buckets are
    ``BUCKET_DAYS`` wide, so bucket *i* covers days ``[i*30, (i+1)*30)`` back
    from HEAD. A history of ``span_days`` fills the first ``span // 30`` of
    them whole and the next one partly; anything at or past that is empty.
    Returns the day range of the first such bucket, or ``None`` when the whole
    window is covered -- which is the only case in which a "steady" reading is
    a reading.
    """
    if span_days >= TREND_WINDOW_DAYS:
        return None
    first_empty = max(0, int(span_days // BUCKET_DAYS))
    return (first_empty * BUCKET_DAYS, (first_empty + 1) * BUCKET_DAYS)


def _finalize_hubs(analysis, code) -> None:
    """Hubs: top decile of both fan-in and fan-out, past an absolute floor.

    The population is every importable, non-test, non-vendored file -- the
    files a decile can be taken over at all. A file that neither imports
    anything nor is imported has no rank in either direction, so it is not part
    of the population; one that does is ranked in both the fan-in and the
    fan-out ranking that decide the collar.

    Below `HUB_MIN_POPULATION` the decile is not claimed at all and the note
    says why: `_rank` breaks a tie upward, so a tiny population where the
    degrees are all equal reads as "top tenth" for every member. A file can
    also only be a hub at all once it clears `HUB_MIN_DEGREE` in both
    directions, and that absolute cut is what does the real work on a small
    repository -- so the note names it too, rather than letting the word
    "decile" stand in for a rule the reader cannot check.
    """
    eligible = [
        f
        for f in code
        if not is_vendored(f.rel) and not f.is_test and (f.import_in_degree > 0 or f.imports_resolved)
    ]
    population = len(eligible)
    analysis.flags.hubs = False
    if population < HUB_MIN_POPULATION:
        analysis.flags.notes.append(
            f"Only {population} importable file(s) to rank hubs over, and a top decile needs "
            f"{HUB_MIN_POPULATION} before it is a tenth of anything - hub collars disabled rather than "
            f"drawn on every file in the population."
        )
        return
    fan_in = _rank([(f.rel, float(f.import_in_degree)) for f in eligible if f.import_in_degree > 0])
    fan_out = _rank([(f.rel, float(len(f.imports_resolved))) for f in eligible if f.imports_resolved])
    for record in eligible:
        record.is_hub = (
            record.import_in_degree >= HUB_MIN_DEGREE
            and len(record.imports_resolved) >= HUB_MIN_DEGREE
            and fan_in.get(record.rel, 0.0) >= HUB_PERCENTILE
            and fan_out.get(record.rel, 0.0) >= HUB_PERCENTILE
        )
    analysis.flags.hubs = any(f.is_hub for f in eligible)
    analysis.flags.notes.append(
        f"Hub percentiles are taken over the {population} importable, non-test, non-vendored files; "
        f"the absolute cut that actually decides a hub is {HUB_MIN_DEGREE} importers and "
        f"{HUB_MIN_DEGREE} imports."
    )


def _finalize_depth(analysis, edges: dict[str, set[str]], by_rel: dict) -> None:
    """Longest import chain from every file, on the graph with cycles collapsed.

    Iterative, so a 50,000-file repository cannot hit the recursion limit.
    """
    component: dict[str, int] = {}
    for cycle_id, members in enumerate(analysis.cycles, start=1):
        for rel in members:
            component[rel] = -cycle_id
    nodes = set(edges) | {t for targets in edges.values() for t in targets}
    ids = {}
    for rel in sorted(nodes):
        key = component.get(rel)
        ids[rel] = key if key is not None else len(ids) + 1
    dag: dict[int, set[int]] = {}
    for source, targets in edges.items():
        a = ids[source]
        for target in targets:
            b = ids[target]
            if a != b:
                dag.setdefault(a, set()).add(b)
    depth: dict[int, int] = {}
    for start in dag:
        if start in depth:
            continue
        stack = [(start, iter(dag.get(start, ())))]
        on_path = {start}
        while stack:
            node, children = stack[-1]
            advanced = False
            for child in children:
                if child in depth or child in on_path:
                    continue
                stack.append((child, iter(dag.get(child, ()))))
                on_path.add(child)
                advanced = True
                break
            if advanced:
                continue
            stack.pop()
            on_path.discard(node)
            depth[node] = 1 + max((depth.get(c, 0) for c in dag.get(node, ())), default=-1)
    for rel, key in ids.items():
        record = by_rel.get(rel)
        if record is not None:
            record.import_depth = max(0, depth.get(key, 0))


def _is_dependent(record) -> bool:
    """A file whose import counts toward another's blast radius."""
    return not (record.is_test or is_vendored(record.rel))


def floor_risks(record, limit: int = FLOOR_RISK_LIMIT) -> tuple[list[dict], int]:
    """The definitions inside one file worth looking at, hottest first.

    `record.longest_floor` names the *longest* definition, and the `oversized`
    legend row sells that as "the first thing to split out" -- length, not risk.
    `record.max_complexity` is a per-file maximum over every definition, so the
    branchiest one in a 900-line module is invisible. Both facts describe the
    building; neither says which floor.

    The per-definition debt count is real data rather than an estimate: a marker
    carries the line it was written on (`parse.scan_debt` returns it), and a
    floor is a line span, so "which of the forty functions holds the TODOs" is a
    lookup and not a guess. The ranking is most markers, then most decision
    points, then longest, then earliest -- so the marked definition is named
    first even when a longer, quieter one shares the file.

    Every entry carries `churn: -1`. Per-definition churn is not available:
    `gitmeta.commit_log` keeps only `(timestamp, added + deleted)` per *file*,
    has no line ranges, and is emptied once the monthly buckets are derived
    (`gitmeta._finalize_activity`). There is no per-floor number to compute and
    inventing one would be a decoration. `-1` is a real answer -- "not
    measured" -- and must never be read as zero, "never changed".

    Returns the capped list and how many definitions the cap dropped; the count
    is the whole point of returning it, because a list that reads as complete
    while a cap quietly cut it is decoration by another name.
    """
    if not record.floors:
        return [], 0
    marker_lines: dict[int, int] = {}
    for line, _marker, _text in record.debt:
        marker_lines[line] = marker_lines.get(line, 0) + 1
    scored = []
    for floor in record.floors:
        start = max(1, int(floor.line or 1))
        end = int(floor.end_line or 0)
        if end < start:
            end = start
        marked = sum(count for line, count in marker_lines.items() if start <= line <= end)
        scored.append(
            {
                "name": floor.name,
                "kind": floor.kind,
                "line": start,
                "loc": int(floor.loc or 0),
                "complexity": int(floor.complexity or 0),
                "debtMarkers": marked,
                # gitmeta records no per-line ranges, so this is -1, not 0.
                "churn": -1,
                "isEntrypoint": bool(floor.is_entrypoint),
            }
        )
    scored.sort(
        key=lambda fl: (-fl["debtMarkers"], -fl["complexity"], -fl["loc"], fl["line"], fl["name"])
    )
    return scored[:limit], max(0, len(scored) - limit)


def _finalize_floor_risks(analysis, files) -> None:
    """Fill every file's per-definition risk list, and say where the cap bit."""
    flags = analysis.flags
    truncated_files = 0
    with_floors = 0
    for record in files:
        risks, dropped = floor_risks(record)
        record.floor_risks = risks
        record.floor_risks_truncated = dropped
        record.busiest_floor = risks[0] if risks else None
        if risks:
            with_floors += 1
        if dropped:
            truncated_files += 1
    if with_floors:
        flags.notes.append(
            f"Per-definition churn is not available: gitmeta keeps one (timestamp, added + deleted) total per "
            f"file and no line ranges, so every floor's churn reads -1 (not measured), never 0 (never changed)."
        )
    if truncated_files:
        flags.notes.append(
            f"{truncated_files} file(s) have more definitions than the {FLOOR_RISK_LIMIT} floors one building "
            f"names, so the hottest-floor list is cut; each building carries the dropped count."
        )


def _finalize_age_impact(files, age_known: bool) -> None:
    """Old *and* central, as one number: `age_days` times `impact`.

    `era` is an age tertile and `impact` is a centrality slice, and they live on
    different records written by different passes, so nothing ever joined them.
    That matters because `metrics._finalize_zombies` explicitly *excludes* a
    file with an impact -- precisely the old-and-central file -- and nothing
    else claims it: it is not a zombie, and a file nine years old that nothing
    has touched since is not a hotspot either. So the two facts sat side by
    side unconnected and the file was in no list at all.

    A plain number rather than a flag bit: nothing is *asserted*, only made
    visible, so no degeneration rule moves and no legend row changes meaning.
    `-1` when either half was never measured -- no age spread to rank over, or
    no resolved imports, so `impact` is unknown rather than zero -- because
    zero here would read as "old and nobody imports it", which is a claim the
    analyzer has not earned.
    """
    for record in files:
        record.age_impact = round(record.age_days * record.impact, 1) if age_known else -1.0


def _finalize_impact(files, by_rel) -> None:
    """Every file's transitive importers (``impact``) and their folders.

    Imports run importer -> imported, and a file's dependents are its
    importers plus theirs. Tarjan finishes a component after everything it
    imports, so walking its output backwards visits every importer before
    what it imports; each component's dependents are then the union of its
    importers' components and their dependents. Files and folders are bits
    in two Python ints, so a union is one C-level OR, and a component's
    bitset is released once every component it feeds has been computed.
    """
    imports: dict[str, set[str]] = {}
    for record in files:
        if not _is_dependent(record):
            continue
        targets = {t for t in record.imports_resolved if t != record.rel and t in by_rel}
        if targets:
            imports[record.rel] = targets
    if not imports:
        return
    components = strongly_connected(imports, all_components=True)
    comp_of: dict[str, int] = {}
    for index, members in enumerate(components):
        for rel in members:
            comp_of[rel] = index
    file_bit = {rel: 1 << i for i, rel in enumerate(sorted(comp_of))}
    folder_index: dict[str, int] = {}
    folder_bit: dict[str, int] = {}
    for rel in comp_of:
        folder = rel.rsplit("/", 1)[0] if "/" in rel else ""
        folder_bit[rel] = 1 << folder_index.setdefault(folder, len(folder_index))

    # Condensation: which components import which, and how many consumers
    # each component's bitset has left.
    feeds: list[set[int]] = [set() for _ in components]
    for src, targets in imports.items():
        a = comp_of[src]
        for dst in targets:
            b = comp_of[dst]
            if a != b:
                feeds[a].add(b)
    importers_of: list[set[int]] = [set() for _ in components]
    for a, targets in enumerate(feeds):
        for b in targets:
            importers_of[b].add(a)
    pending = [len(targets) for targets in feeds]
    files_of: dict[int, int] = {}
    folders_of: dict[int, int] = {}
    for index in range(len(components) - 1, -1, -1):
        members = components[index]
        # Upstream components never contain this one's members (that would
        # make them one component), so this is exactly "outside dependents".
        outside_files = 0
        outside_folders = 0
        for source in importers_of[index]:
            outside_files |= files_of[source]
            outside_folders |= folders_of[source]
            pending[source] -= 1
            if pending[source] == 0:
                del files_of[source], folders_of[source]
        for rel in members:
            reach_files = outside_files
            reach_folders = outside_folders
            if len(members) > 1:  # a cycle: every member reaches every other
                for other in members:
                    if other != rel:
                        reach_files |= file_bit[other]
                        reach_folders |= folder_bit[other]
            record = by_rel.get(rel)
            if record is not None:
                record.impact = _popcount(reach_files)
                record.impact_folders = _popcount(reach_folders)
        if pending[index]:
            files_of[index] = outside_files
            folders_of[index] = outside_folders
            for rel in members:
                files_of[index] |= file_bit[rel]
                folders_of[index] |= folder_bit[rel]


def review(analysis) -> dict:
    """The ranked lists City Hall's Architect's review shows, as file paths.

    Every list is filtered to a population, and two of those populations used to
    differ from the count printed beside them: `debt` scanned every file while
    the manifest's `totals.debt` counts code files only, so on a repository
    with vendored TODOs the list and the total were over different sets. Both
    now use `_is_code`, the predicate `emit.py` imports from here, so the list
    and its total cannot drift apart.

    `impact` had the same defect sideways: this list filtered by `_is_code`
    while `report.py`'s impact list filtered by `not f.is_test`, so one signal
    had two lists and two populations. It now uses `not f.is_test` -- the
    report's predicate -- because a test's dependents are not a blast radius,
    while a vendored library's are. That unifies the *lists* (both
    `not is_test` targets); it does not unify the *counts*: `impact`
    counts dependents excluding tests and vendored, while fan-in
    (`import_in_degree`) counts importers including tests and vendored.
    Both populations are named at every publish site (#133/#166).

    `populations` names the set each list above is drawn from, so a caller that
    adds up two numbers can see whether they were counted over the same files.
    """
    files = analysis.files
    flags = analysis.flags
    # The canonical debt accessors, which apply the vendored rule once at the
    # point of definition. Imported here rather than at module scope because
    # `metrics` imports this module for `_is_code` and `_rank` -- the same
    # local-import pattern `metrics.analyze` uses for `finalize_health`.
    from .metrics import debt_total, has_debt

    def top(pred, key, limit=REVIEW_LIMIT):
        return [f.rel for f in sorted((f for f in files if pred(f)), key=key)[:limit]]

    return {
        "hotspots": top(lambda f: f.is_hotspot, lambda f: f.hotspot_rank) if flags.hotspots else [],
        "oversized": top(lambda f: f.is_oversized, lambda f: (-f.logical_loc, f.rel)),
        "knowledge": top(lambda f: f.knowledge_risk, lambda f: (-f.logical_loc, f.rel)) if flags.knowledge else [],
        "orphans": top(lambda f: f.is_orphan, lambda f: (-f.logical_loc, f.rel)) if flags.imports else [],
        "cycles": [list(c) for c in analysis.cycles[:REVIEW_LIMIT]],
        # The next layer: architecture.py, testmap.py and owners.py.
        "violations": top(lambda f: f.is_violation, lambda f: (-len(f.import_violations), f.rel)),
        "untested": top(lambda f: f.untested_risk, lambda f: (f.hotspot_rank or 10**9, -f.logical_loc, f.rel)),
        "drift": top(lambda f: f.owner_drift, lambda f: (-f.logical_loc, f.rel)),
        "complexity": top(lambda f: f.is_braced, lambda f: (-f.brace_complexity, f.rel)),
        # Third layer: impact, defects, debt, building codes.
        "impact": top(lambda f: f.impact > 0 and not f.is_test, lambda f: (-f.impact, f.rel)) if flags.imports else [],
        "bugprone": top(lambda f: f.is_bugprone, lambda f: (-f.fix_commits, -f.fix_ratio, f.rel)),
        "codes": top(lambda f: bool(f.code_violations), lambda f: (-len(f.code_violations), -f.logical_loc, f.rel)),
        # The deeper layer.
        "defects": top(lambda f: f.is_defect, lambda f: (-f.fix_ratio, -f.fix_commits, f.rel)) if flags.defects else [],
        "rising": top(lambda f: f.is_rising_hotspot, lambda f: (f.hotspot_rank, f.rel)) if flags.trend else [],
        "hubs": top(lambda f: f.is_hub, lambda f: (-(f.import_in_degree + len(f.imports_resolved)), f.rel)),
        "debt": top(
            lambda f: has_debt(f) and _is_code(f), lambda f: (-debt_total(f), f.rel)
        ) if flags.debt else [],
        "clones": [[a, b] for a, b, _, _ in getattr(analysis, "clones", [])[:REVIEW_LIMIT]],
        "hiddenCoupling": [[a, b] for a, b, _ in getattr(analysis, "hidden_couplings", [])[:REVIEW_LIMIT]],
        # Which files each list above was drawn from. Not decoration: a count
        # with no population is a number over "the repository", which is not a
        # set, and that is how one signal ended up with two lists and a list
        # that disagreed with the total printed next to it.
        "populations": {
            "hotspots": "code files with commits, ranked by commit frequency x size",
            "oversized": "code files in the top 5% by logical lines and 400+ of them",
            "knowledge": "code files whose main owner has not committed in six months",
            "orphans": "code files nothing imports (including tests and vendored importers), that are not entry points, untouched six months",
            "cycles": "every import cycle found in the resolved import graph",
            "violations": "files with an import that breaks the layering",
            "untested": "risky files no linked test names, by import or name stem",
            "drift": "files CODEOWNERS names to someone who did not write them",
            "complexity": "code files with a definition of 15+ decision points",
            "impact": "every non-test file something transitively imports (vendored included); dependents counted excluding tests and vendored",
            "bugprone": "code files in the top 5% by fix commits, 2+ and a quarter of their commits",
            "codes": "code files that break a declared building code",
            "defects": "code files with 5+ commits, 2+ fixes and 30% fixes",
            "rising": "hotspots whose last 90 days out-commits the 90 before it",
            "hubs": "importable, non-test, non-vendored files at 3+ imports in and 3+ out; that fan-in counts including tests and vendored",
            "debt": "code files only: vendored, binary, documentation and data paths are excluded",
            "clones": "pairs of non-test, non-vendored source files sharing a run of fingerprints",
            "hiddenCoupling": "pairs of files in different folders that change together with no import",
        },
    }
