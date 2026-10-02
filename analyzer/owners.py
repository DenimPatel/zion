"""Ownership as declared versus ownership as practised.

Three questions a long-lived repository keeps asking:

- **How is this file shared?** The Gini coefficient of the file's added lines
  per author, and the same number rolled up per folder: how evenly the work was
  shared, which the primary author's share alone cannot say.
- **Who should I ask about this?** Not necessarily whoever wrote most of it:
  the person who wrote it four years ago may have moved on. Each file's
  *experts* are its authors ranked by the lines they added, discounted by how
  long ago they last touched *this file* (half-life 180 days), so an active
  maintainer outranks a departed founder.
- **Does CODEOWNERS still describe reality?** A ``CODEOWNERS`` file (root,
  ``.github/`` or ``docs/``, read only) names who reviews each path. When the
  individuals it names for a file are people who commit to this repository but
  not to that file, the declared owner has drifted from the real one. A path no
  rule covers is *unowned*. Teams (``@org/team``) cannot be resolved from git
  history, so a file owned only by teams is never called drifted.

Handles are matched to git authors by display name and by email (including
GitHub's ``id+login@users.noreply.github.com`` form), case- and
punctuation-insensitively. Matching is best-effort by nature; the report says
so.

Two different ownership denominators exist on purpose, and both are emitted:

- ``FileMetrics.ownership_share`` is ``gitmeta.FileGit.ownership_share`` -- the
  primary author over ``sum(authors.values())``, every entry, unfiltered. It is
  what ``health.knowledge_risk`` and the ``sole_tenant`` gate read.
- ``author_shares`` below is each author over the entries with ``v > 0``, so
  every share is a share of the file's whole authorship (only the top
  ``MAX_AUTHOR_SHARES`` authors are listed, so the list itself need not sum to
  1.0). It is what the inspector bar draws.

They are the same number whenever every entry is positive, which is the normal
case (git's numstat added-line counts are never negative), and they differ only
when an entry is not: a zero entry changes neither denominator, and a negative
one shrinks the unfiltered denominator and so *raises* the unfiltered share.
Neither is changed here; both are pinned, so they are documented instead, and
``tests/test_people.py`` asserts the relationship so a change that quietly
widens the gap fails loudly.

What the bar does not draw is now named rather than dropped. Two numbers leave
this module beside the per-file list, and both are roll-ups of the *same* added
lines, so neither is a second opinion about them:

- ``author_rest_share`` -- the share the ``MAX_AUTHOR_SHARES`` cap leaves off
  the end of ``author_shares``, over the *same* positive-lines denominator the
  listed shares use. It is 0.0 exactly when the cap did not fire, so a bar that
  is complete and a bar that was cut are different sentences. (It is the true
  share of the omitted authors, not ``1.0 - sum(listed)``: the listed shares are
  each rounded to four places, so their complement can sit one unit in the last
  place away from the real number.)
- ``analysis.folder_ownership_gini`` -- the same :func:`ownership_gini` rolled
  up per folder, keyed by **every ancestor of a file's directory** so that the
  key the city draws a district under always has an entry (see
  :func:`folder_keys`). A district's own shape is then a lookup, not a second
  pass.

And two functions measure the thing a *headline* about authorship actually
claims -- a number of people -- because neither a top share nor a Gini can:
:func:`folder_authors` and :func:`folder_recent_authors`. Two people at 50/50
and nine at 11% are the same ``top_share`` and the same ``folder_ownership_gini``
(0.0 either way: both are even), and only a headcount tells them apart. That is
also the honest reading of ``architecture.many_cooks``, whose ``top_share`` is a
share of *decayed lines* rather than of people.
"""

from __future__ import annotations

import os
import re

from .health import _is_code
from .layout import ROOT_DISTRICT
from .walk import crosses_symlink

CODEOWNERS_PATHS = ("CODEOWNERS", ".github/CODEOWNERS", "docs/CODEOWNERS", ".gitlab/CODEOWNERS")
EXPERT_HALF_LIFE_DAYS = 180.0
MAX_EXPERTS = 3
# How many authors the inspector's bar lists, and why the list stops there: the
# bar is read at a glance, and by the fifth entry the slices are already too
# thin to compare by eye. So it is cut -- and the share the cut leaves off the
# end is published as `FileMetrics.author_rest_share` rather than vanishing, so
# a file with forty contributors does not present five of them as the whole.
MAX_AUTHOR_SHARES = 5
# How far back "recent" reaches when a folder's *people* are counted, measured
# back from the repository's own newest commit (the same "now" as the expert
# half-life above, never the wall clock). Three months: one quarter's worth of
# handover, and the window `architecture.RECENT_MONTHS` already names.
RECENT_AUTHOR_DAYS = 90.0
# A declared owner counts as a real one if they wrote at least this share.
ALIGNED_SHARE = 0.10


def ownership_gini(shares: list[float]) -> float:
    """Concentration of a file's or folder's authorship, 0..1.

    The normalised Gini coefficient of the per-author shares: 0.0 when everyone
    who touched a file wrote exactly as much as everyone else, approaching 1.0
    as one person takes all of it. It is the shape-aware companion to
    ``ownership_share``, which only ever looks at the top author -- 90% held by
    one person out of two is a smaller share than 90% held by one person out of
    nine, and only this number says so.

    Defined at the ends rather than left to a division by zero: a file nobody has
    committed to has no distribution to be spread over (0.0, no authorship at
    all), and a file one person has written is as concentrated as authorship can
    be (1.0). A single-author *repository* therefore scores 1.0 everywhere, which
    is the truth about it; ``RepoFlags.authorship`` is the gate that says whether
    that truth is worth reading.
    """
    positive = [s for s in shares if s > 0]
    total = len(positive)
    if total == 0:
        return 0.0
    if total == 1:
        return 1.0
    spread = sum(abs(a - b) for a in positive for b in positive)
    return round(spread / (2.0 * total * sum(positive)), 4)


def folder_of(rel: str) -> str:
    """A file's containing folder: its parent path, "" at the repository root.

    Districts are only assigned later, by build_layout, so ownership roll-ups
    that run during analysis use the same convention as ``health._finalize_impact``.
    """
    return rel.rsplit("/", 1)[0] if "/" in rel else ""


def folder_keys(rel: str) -> list[str]:
    """Every folder key a roll-up of ``rel``'s authorship can be read back under.

    A district is the file's directory truncated to at most ``depth`` segments
    (``layout.district_key``), and the depth is chosen per repository *after*
    this module has run. A roll-up keyed by the immediate parent alone
    therefore has a key for ``viewer/js`` and none at all for ``viewer`` -- the
    very key the city draws that district under when the depth rule picks 1 or
    2, and the key the root district is named by. So the keys are every
    ancestor of the parent, which covers every key ``build_layout`` can produce
    at every depth, plus the repository root under ``layout.ROOT_DISTRICT`` --
    the name the city uses for it, not the empty string.
    """
    directory = folder_of(rel)
    if not directory:
        return [ROOT_DISTRICT]
    parts = directory.split("/")
    return ["/".join(parts[: i + 1]) for i in range(len(parts))]


def _folder_people(analysis, keep) -> dict[str, int]:
    """Distinct authors per folder, ``keep(record) -> dict[str, bool]``.

    The shared body of :func:`folder_authors` and
    :func:`folder_recent_authors`: the same roll-up at every ancestor of every
    file's directory, so a headcount read for ``viewer`` is the headcount of
    everyone who wrote anything under it rather than of one subfolder.

    A folder with authorship but nobody who qualifies reads **0**, not absent:
    "nobody has touched this folder since April" is an answer, and dropping the
    key would make it indistinguishable from a folder nobody ever wrote in --
    which is absent here, exactly as it is in
    ``analysis.folder_ownership_gini``.
    """
    folders: dict[str, set[str]] = {}
    for record in analysis.files:
        if not any(lines > 0 for lines in record.authors.values()):
            continue
        people = {author for author, present in keep(record).items() if present}
        for key in folder_keys(record.rel):
            folders.setdefault(key, set()).update(people)
    return {key: len(names) for key, names in folders.items()}


def folder_authors(analysis) -> dict[str, int]:
    """How many *people* wrote anything in each folder, over the repository.

    A headcount, and the one ownership number that separates a small even
    committee from a large even one: two authors at 50/50 and nine at 11% hold
    the same ``top_share`` and the same ``ownership_gini`` (both distributions
    are perfectly even, so both read 0.0), and only this number says "two" and
    "nine" apart. It is the measure a signal *named* for a social fact -- "many
    cooks" -- has to be read from; ``architecture.many_cooks`` gates on a share
    of decayed lines instead, and a leader's share of lines is not a count of
    people.

    Keyed like :func:`folder_keys`, so the number exists for every district the
    city draws. A folder nobody has committed to is absent rather than 0, the
    same convention ``analysis.folder_ownership_gini`` uses.
    """
    return _folder_people(analysis, lambda record: {
        author: lines > 0 for author, lines in record.authors.items()
    })


def folder_recent_authors(analysis, days: float = RECENT_AUTHOR_DAYS) -> dict[str, int]:
    """:func:`folder_authors` restricted to people still turning up.

    "Recent" is measured from git's own record of when each author last
    committed to that file (``FileGit.author_last``), counted back from the
    repository's newest commit, so it is arithmetic rather than a race with the
    calendar: the same clone counts the same people on any day. Deliberately
    *not* bucketed -- ``architecture.recent_authors`` rounds the same question
    into 30-day buckets, and a bucket edge moves a person in or out of the
    window; a stamped date does not. The two can therefore differ by a person
    within a few days of a bucket boundary, and both keys are published so the
    two are never mistaken for one number.

    With no history at all there is no authorship to count, so the answer is the
    empty mapping rather than a count of everyone. With history the repository
    cannot time -- a zero head timestamp -- every folder reads 0, which is the
    honest reading: nothing here can be *shown* to be recent.
    """
    git = analysis.git
    head = git.last_ts if git is not None and git.available else 0.0

    def keep(record) -> dict[str, bool]:
        file_git = git.files.get(record.rel) if git is not None else None
        if not head or file_git is None:
            return {}
        recent = {}
        for author, lines in record.authors.items():
            if lines <= 0:
                continue
            last = file_git.author_last.get(author, 0.0)
            recent[author] = bool(last) and (head - last) / 86400.0 <= days
        return recent

    return _folder_people(analysis, keep)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _pattern_regex(pattern: str) -> re.Pattern:
    """gitignore-style CODEOWNERS pattern -> regex over a POSIX relative path."""
    directory = pattern.endswith("/")
    body = pattern.strip("/")
    anchored = pattern.startswith("/") or "/" in body
    out = []
    i = 0
    while i < len(body):
        if body.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif body.startswith("/**", i) and i + 3 == len(body):
            out.append("(?:/.*)?")
            i += 3
        elif body.startswith("**", i):
            out.append(".*")
            i += 2
        elif body[i] == "*":
            out.append("[^/]*")
            i += 1
        elif body[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(body[i]))
            i += 1
    core = "".join(out)
    tail = "/.*" if directory else "(?:/.*)?"
    prefix = "^" if anchored else "(?:^|.*/)"
    return re.compile(prefix + core + tail + "$")


def parse_codeowners(text: str) -> list[tuple[re.Pattern, list[str]]]:
    rules = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("["):
            continue
        # A trailing comment is allowed after whitespace.
        line = re.split(r"\s+#", line, maxsplit=1)[0]
        parts = line.split()
        if not parts:
            continue
        rules.append((_pattern_regex(parts[0]), parts[1:]))
    return rules


def owners_for(rel: str, rules: list[tuple[re.Pattern, list[str]]]) -> list[str] | None:
    """The owners of the last matching rule (CODEOWNERS semantics), or None."""
    found = None
    for regex, owners in rules:
        if regex.match(rel):
            found = owners
    return found


def load_codeowners(root: str) -> tuple[str, list[tuple[re.Pattern, list[str]]]]:
    for rel in CODEOWNERS_PATHS:
        path = os.path.join(root, rel)
        # A symlink is not this repository's CODEOWNERS: reading one would
        # publish an outsider's owner names as this repository's declared
        # owners, through the same resolution every other file read is stopped
        # for (IMP-001).  `.github/CODEOWNERS` is one directory deep, so the
        # question is asked of the whole path and not of the name alone.
        if os.path.isfile(path) and not crosses_symlink(root, rel):
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    return rel, parse_codeowners(fh.read())
            except OSError:
                return rel, []
    return "", []


def _identity_keys(git) -> dict[str, str]:
    """Normalised name / email / login -> the git author name it belongs to."""
    keys: dict[str, str] = {}
    for author in git.authors if git is not None else ():
        keys.setdefault(_norm(author), author)
    for author, emails in (git.author_emails if git is not None else {}).items():
        for email in emails:
            keys.setdefault(_norm(email), author)
            local = email.split("@", 1)[0]
            if "+" in local and email.endswith("users.noreply.github.com"):
                local = local.split("+", 1)[1]
            keys.setdefault(_norm(local), author)
    return keys


def resolve_owner(owner: str, keys: dict[str, str]) -> str | None:
    """A CODEOWNERS entry -> a git author name, or None (a team, or unknown)."""
    if owner.startswith("@") and "/" in owner:
        return None  # @org/team: membership is not in the history
    handle = owner[1:] if owner.startswith("@") else owner
    return keys.get(_norm(handle))


def finalize_owners(analysis, git) -> None:
    """Fill every file's authorship fields: shares, residual, experts, CODEOWNERS.

    Adds ``record.ownership_gini``, ``record.author_rest_share`` and
    ``analysis.folder_ownership_gini`` (see :func:`ownership_gini`,
    :func:`folder_keys`); nothing else in the city changes, so no existing
    signal moves. ``author_rest_share`` is declared on ``metrics.FileMetrics``
    and written here and nowhere else; the emitter's ``authorShares`` line is
    where it has yet to be read.
    """
    files = analysis.files
    flags = analysis.flags
    head = git.last_ts if git is not None and git.available else 0.0

    # -- experts and author shares -------------------------------------------
    # Every author's added lines, per folder, so the folder's own
    # concentration is a roll-up of the same numbers rather than a second
    # opinion about them -- and at every folder key, not just the immediate
    # parent, so the district record can read its own shape out of this.
    folder_lines: dict[str, dict[str, int]] = {}
    for record in files:
        lines = {author: count for author, count in record.authors.items() if count > 0}
        if not lines:
            continue
        for key in folder_keys(record.rel):
            bucket = folder_lines.setdefault(key, {})
            for author, count in lines.items():
                bucket[author] = bucket.get(author, 0) + count
    analysis.folder_ownership_gini = {
        folder: ownership_gini(list(lines.values())) for folder, lines in folder_lines.items()
    }

    for record in files:
        file_git = git.files.get(record.rel) if git is not None else None
        # The positive-line denominator, as documented in the module docstring:
        # `ownership_share` above uses the unfiltered one and the two agree
        # unless some author entry is zero or negative.
        total = sum(v for v in record.authors.values() if v > 0)
        ranked = sorted(record.authors.items(), key=lambda kv: (-kv[1], kv[0]))
        listed = [(author, lines) for author, lines in ranked[:MAX_AUTHOR_SHARES] if lines > 0]
        record.author_shares = [(author, round(lines / total, 4)) for author, lines in listed] if total else []
        # What the cap left off the end, over the same denominator the listed
        # shares use. Exactly 0.0 when the cap did not fire -- which is the point:
        # a complete bar and a cut one are now different numbers rather than the
        # same five rows. The omitted lines are subtracted rather than read as
        # `1.0 - sum(author_shares)`, which would inherit the listed shares'
        # four-place rounding instead of the lines.
        unlisted = sum(lines for _, lines in ranked if lines > 0) - sum(lines for _, lines in listed)
        record.author_rest_share = round(unlisted / total, 4) if total else 0.0
        record.ownership_gini = ownership_gini([v for v in record.authors.values() if v > 0])
        scores: dict[str, float] = {}
        if file_git is not None and head:
            for author, lines in record.authors.items():
                last = file_git.author_last.get(author, 0.0)
                away = max(0.0, (head - last) / 86400.0) if last else 10_000.0
                scores[author] = max(0, lines) * (0.5 ** (away / EXPERT_HALF_LIFE_DAYS))
        # `expert_scores` is a count of *decayed lines*, not a count of people,
        # and the honest name for the share architecture.py builds out of it is
        # "a share of decayed lines": nine people at 11% each and two at 50% each
        # give it the same answer, which is why the headcount above exists.
        record.expert_scores = scores
        score_total = sum(scores.values())
        record.experts = [
            (author, round(score / score_total, 4))
            for author, score in sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_EXPERTS]
            if score > 0
        ] if score_total else []

    # -- CODEOWNERS -------------------------------------------------------------
    rel, rules = load_codeowners(analysis.root)
    analysis.codeowners_path = rel
    flags.codeowners = bool(rules)
    if rel and not rules:
        flags.notes.append(f"{rel} has no rules - ownership drift disabled.")
    if not rules:
        return
    keys = _identity_keys(git)
    for record in files:
        declared = owners_for(record.rel, rules)
        record.declared_owners = list(declared or [])
        if not _is_code(record) or record.is_ruin:
            continue
        if not declared:
            record.is_unowned = True
            continue
        resolved = {resolve_owner(o, keys) for o in declared} - {None}
        if not resolved or not record.authors:
            continue
        total = sum(v for v in record.authors.values() if v > 0) or 1
        aligned = any(
            author == record.primary_author or record.authors.get(author, 0) / total >= ALIGNED_SHARE
            for author in resolved
        )
        record.owner_drift = not aligned
