"""Git metadata from exactly one subprocess.

A single ``git log --numstat`` pass yields author, ISO date and per-file
added/deleted counts for every commit.  That is enough for authorship, churn,
recency *and* co-change coupling (files touched by the same commit).  Running
``git blame`` per file would be O(files) subprocesses and fatal at 50k; this is
one process, streamed.

Degenerate history is expected and handled rather than hidden.  Both reference
repositories have a single author and a single commit date, and
``interactive-courses`` has exactly one commit that touches all 357 files.
Naive co-change coupling on that commit is a complete graph -- 63,546
skybridges -- so bulk commits are excluded from coupling by an explicit rule.
"""

from __future__ import annotations

import datetime as _dt
import os
import re
import subprocess
import time
from collections import Counter
from dataclasses import dataclass, field
from itertools import combinations

from .history import stage_clock

RECORD = "\x1e"
FIELD = "\x1f"
# Both separators are single ASCII control characters, so they are the same
# bytes in a decoded string; the log is walked as bytes so that only one copy of
# the repository's whole history is ever in memory.
RECORD_BYTES = RECORD.encode("ascii")

# A commit is coupling-eligible only if it touched few enough files to express a
# real relationship.  `max(8, ...)` keeps small repos working; the 0.2 fraction
# and the absolute 200 cap together exclude initial and bulk/generated commits.
MIN_ELIGIBLE_FILES = 8
BULK_FRACTION = 0.2
BULK_ABSOLUTE_CAP = 200
MAX_COUPLING_PAIRS = 200_000

# Activity buckets are calendar months, counted back from the repo's own
# newest commit -- never wall-clock "now" -- so an old clone still shows its
# newest files as new, and the test suite stays deterministic regardless of
# when it runs.
ACTIVITY_BUCKETS = 24
BUCKET_DAYS = 30.0
# Half-life for the "hot vs. stable" score: a commit from a month ago counts
# for half as much as one from today, so lifetime churn (which cranes already
# used before this) and *recent* churn tell different stories.
HEAT_HALF_LIFE_DAYS = 30.0

# ISO date string -> unix timestamp, filled by `_iso_to_ts`. A repository has
# far fewer distinct commit dates than commits, and the parse is pure, so the
# memo is invisible in the output and worth a great deal in the loop.
_ISO_TS: dict[str, float] = {}

# Every timestamp this module produces is a **UTC** instant, and it has to be:
# `age_days`, `heat`, the activity buckets, `recency_days` and `summary.json`'s
# `headTs` are all differences between two of them, so a single timestamp read
# in the machine's timezone moves a building's era and new-ness, the note that
# explains why a lens is off, a `--fail-on` gate, and the date the History
# slider names -- and two developers analysing the same commit get different
# cities. (Height is not one of these: `metrics.height_for` is a function of
# logical lines alone, so a city's massing is already machine-independent.)
# UTC is also the only unambiguous choice for the fields a city ships: an epoch
# second is the same number on every machine, and the strings it prints are read
# back by `viewer/js/main.js` with `toISOString()`, which is UTC by definition.
#
# `datetime.UTC` is the 3.11 spelling of this; `datetime.timezone.utc` is the one
# that exists on the 3.9 floor, so that is what is written here.
_UTC = _dt.timezone.utc

# The shape git's `%aI`/`%cI` prints: date, `T`, time, an optional fractional
# part of *any* length (git emits nanoseconds when a commit carries them) and an
# optional offset.  Matched by regex rather than handed to
# `datetime.fromisoformat` because that function's answer depends on the
# interpreter: 3.11 widened it to accept nine fractional digits, 3.9 and 3.10
# still raise on them.  A parse whose result moves with the Python version is a
# parse whose output cannot be compared between machines, which is the property
# this module exists to provide.
_ISO_RE = re.compile(
    r"(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})"
    r"[T ](?P<hour>\d{2}):(?P<minute>\d{2})(?::(?P<second>\d{2}))?"
    r"(?:[.,](?P<fraction>\d+))?"
    r"(?P<offset>[Zz]|[+-]\d{2}:?\d{2})?"
)

# A commit whose subject says it repairs something. Conventional-commit
# prefixes (`fix:`, `fix(api):`), the words people actually write, and issue
# references with a closing verb. Deliberately narrow: "prefix" and "debug"
# are not fixes, which is why every word is anchored on a boundary.
FIX_RE = re.compile(
    r"^(?:fix|hotfix|bugfix)(?:\([^)]*\))?!?:"
    r"|\b(?:fix(?:e[sd])?|fixing|bug|bugs|hotfix|bugfix|regression|revert(?:s|ed)?|patch(?:e[sd])?|crash(?:es)?)\b"
    r"|\b(?:close[sd]?|resolve[sd]?)\s+#\d+",
    re.IGNORECASE,
)


def is_fix(message: str) -> bool:
    return bool(FIX_RE.search(message or ""))


# A commit that undoes an earlier one, kept apart from repairs: reverting is
# tracked as its own signal, and a revert is never also counted as a fix.
REVERT_RE = re.compile(r"^\s*(?:revert\b|back(?:ed)?\s*out\b)", re.IGNORECASE)


def is_revert(message: str) -> bool:
    return bool(REVERT_RE.search(message or ""))


@dataclass
class FileGit:
    authors: dict[str, int] = field(default_factory=dict)  # author -> lines added
    commits: int = 0
    added: int = 0
    deleted: int = 0
    first_ts: float = 0.0
    last_ts: float = 0.0
    last_author: str = ""
    last_message: str = ""
    # Commits whose subject says they repair something (fix, bug, hotfix,
    # regression; see FIX_RE) and, separately, ones that undo an earlier one.
    fix_commits: int = 0
    revert_commits: int = 0
    # Who made the file: the author of its oldest commit in the history
    # walked (renames are not followed, so a moved file is "made" by the move).
    first_author: str = ""
    hashes: list[str] = field(default_factory=list)
    # (timestamp, added+deleted) for every commit touching this file. Kept
    # only long enough to derive `activity`/`recent_churn` below -- it is not
    # itself exposed past gitmeta.py.
    commit_log: list[tuple[float, int]] = field(default_factory=list)
    # author -> timestamp of their newest commit to *this* file, so "who to
    # ask" can prefer the people who worked on it recently over the ones who
    # wrote it years ago (see analyzer/owners.py).
    author_last: dict[str, float] = field(default_factory=dict)
    # author -> the activity buckets (months back from the repo head) in which
    # they touched this file; summed per district into an active-author trend.
    author_buckets: dict[str, set[int]] = field(default_factory=dict)
    _author_log: list[tuple[float, str]] = field(default_factory=list)
    # Filled by `_finalize_activity` once the repo's newest commit is known:
    # monthly commit counts, most recent first, and an exponentially
    # decayed churn score (half-life `HEAT_HALF_LIFE_DAYS`).
    activity: list[int] = field(default_factory=lambda: [0] * ACTIVITY_BUCKETS)
    recent_churn: float = 0.0

    @property
    def primary_author(self) -> str:
        if not self.authors:
            return ""
        return max(self.authors.items(), key=lambda kv: (kv[1], kv[0]))[0]

    @property
    def churn(self) -> int:
        return self.added + self.deleted

    def ownership_share(self) -> float:
        total = sum(self.authors.values())
        if total <= 0:
            return 0.0
        return self.authors.get(self.primary_author, 0) / total


@dataclass
class GitIndex:
    available: bool = False
    reason: str = ""
    files: dict[str, FileGit] = field(default_factory=dict)
    authors: dict[str, int] = field(default_factory=dict)
    commit_count: int = 0
    bulk_commits: int = 0
    # Repo-wide, for the defect degeneration rule: commits whose subject names
    # a repair, and those that undo an earlier commit.
    fix_commits: int = 0
    revert_commits: int = 0
    eligible_commits: int = 0
    first_ts: float = 0.0
    last_ts: float = 0.0
    active_dates: int = 0
    # path pair -> commits that touched both. A `Counter` because the co-change
    # pass ADDS to it: `dict.update` would *replace* an existing key with the
    # count from this commit, resetting "these two changed together 4 times" to
    # 1 for every pair after the first. `Counter.update` on a plain iterable of
    # keys is the one add-per-key path that runs in C, and it is what the pair
    # loop below uses.
    coupling: dict = field(default_factory=Counter)
    # -- what `MAX_COUPLING_PAIRS` cost, in three numbers ------------------
    #
    # The cap used to cut the pair pass and record nothing, so a repository
    # where it bit was indistinguishable from one where the history simply had
    # no more pairs in it. These are the disclosure: `emit` turns them into the
    # `coupling` row of `manifest.caps`.
    #
    # `coupling_capped` is the positive statement that the cap ever bit. It is
    # a separate field rather than `bool(coupling_pairs_dropped)` because "the
    # cap bit and dropped nothing" is reachable and means something: a commit
    # whose files are all ones the counter already holds adds no new keys, so
    # it can be excluded with a dropped count of zero.
    coupling_capped: bool = False
    # Eligible commits refused whole, once the cap was reached. A reader who
    # sees this knows the number below is not the whole history, however small
    # it is.
    coupling_skipped_commits: int = 0
    # Co-change pair OCCURRENCES in the commits the cap excluded, as
    # k(k-1)/2 per commit over that commit's own unique paths.
    #
    # This is deliberately not called a count of pairs: the same pair seen in
    # two excluded commits is two occurrences and one missing key, so this
    # number is an UPPER BOUND on the keys the counter is missing and never
    # understates it. It is exact about what it measures -- the work the cap
    # declined to do -- and it is O(1) per skipped commit, which is the only
    # reason it can be recorded at all: counting the distinct pairs those
    # commits would have added is the very expansion the cap exists to avoid.
    # So `len(coupling) + coupling_pairs_dropped` is NOT a total; the honest
    # total is unknown by construction and a consumer must not print it.
    coupling_pairs_dropped: int = 0
    # author -> timestamp of their newest commit anywhere in the repo, so a
    # file's owner can be told apart from an owner who has since moved on.
    author_last_ts: dict[str, float] = field(default_factory=dict)
    # author name -> every email address they committed with, so CODEOWNERS
    # handles (which are GitHub logins or emails, not display names) can be
    # matched to the people git actually records.
    author_emails: dict[str, set[str]] = field(default_factory=dict)
    head: str = ""  # the commit the history was read up to

    # -- derived confidence signals -------------------------------------
    @property
    def author_count(self) -> int:
        return len(self.authors)

    @property
    def max_eligible_commit_files(self) -> int:
        return self._max_eligible

    _max_eligible: int = 0


def _normalize_path(path: str) -> str:
    """Collapse git's rename notation down to the destination path."""
    if " => " not in path:
        return path
    if "{" in path and "}" in path:
        pre, rest = path.split("{", 1)
        middle, post = rest.split("}", 1)
        new = middle.split(" => ")[-1]
        return (pre + new + post).replace("//", "/")
    return path.split(" => ")[-1]


def _run_git(root: str, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", root, *args],
        capture_output=True,
    )


def _git_failure(proc: subprocess.CompletedProcess) -> str:
    """The one line of stderr that says why a git call failed."""
    text = (proc.stderr or b"").decode("utf-8", "replace").strip().split("\n")[-1]
    return f"exit {proc.returncode}" + (f": {text}" if text else "")


def _iter_blocks(data: bytes):
    """One `git log` record at a time, never the whole log as a list of records.

    `git log --numstat` is the largest thing the analyzer reads -- one line per
    file per commit -- so the records are walked as a sliding window over the
    bytes.  Splitting the decoded text would hold three copies of the
    repository's history at once: the bytes, the decoded string, and a list
    holding every record.
    """
    start = 0
    length = len(data)
    while start < length:
        end = data.find(RECORD_BYTES, start)
        if end < 0:
            end = length
        yield data[start:end]
        start = end + 1


def read_git_index(root: str, candidates: set[str] | None = None, rev: str | None = None) -> GitIndex:
    """Read all git-derived metrics in one pass.

    ``candidates`` is the set of paths the walker decided belong to the project;
    commits are still read in full so coupling can see relationships, but only
    candidate paths are recorded. ``rev`` reads the history as of an older
    commit instead of HEAD (``zion.py --compare``); nothing is checked out.
    """
    with stage_clock().measure("git"):
        return _read_git_index(root, candidates, rev)


def _read_git_index(root: str, candidates: set[str] | None, rev: str | None) -> GitIndex:
    """`read_git_index`, split out so the `git` stage clock can wrap it whole."""
    index = GitIndex()

    probe = _run_git(root, ["rev-parse", "--is-inside-work-tree"])
    if probe.returncode != 0 or probe.stdout.strip() != b"true":
        index.reason = "not a git working tree"
        return index

    tracked = (
        _run_git(root, ["ls-tree", "-r", "--name-only", rev]) if rev else _run_git(root, ["ls-files"])
    )
    if tracked.returncode != 0:
        # A listing that FAILED is not a repository with nothing in it.  The two
        # states look identical from the stdout alone -- a failed call prints
        # nothing -- and they are not the same claim: one is a fact about the
        # repository, the other is a fault in the reading of it.  The sibling
        # `git log` call below already checks, which is what made the omission a
        # bug rather than a house style.  `reason` is a diagnostic, not a flag:
        # `metrics.compute_flags` still turns an unavailable index into the one
        # "no git history" note.
        command = "ls-tree" if rev else "ls-files"
        index.reason = f"git {command} failed ({_git_failure(tracked)})"
        return index
    tracked_count = len([p for p in tracked.stdout.decode("utf-8", "replace").split("\n") if p])
    if tracked_count == 0:
        index.reason = "no tracked files"
        return index

    eligible_limit = max(MIN_ELIGIBLE_FILES, min(int(tracked_count * BULK_FRACTION), BULK_ABSOLUTE_CAP))

    proc = _run_git(
        root,
        [
            "log",
            f"--pretty=format:{RECORD}%H{FIELD}%an{FIELD}%aI{FIELD}%ae{FIELD}%s",
            "--numstat",
            "--no-renames",
            "--date-order",
            *([rev] if rev else []),
        ],
    )
    if proc.returncode != 0:
        index.reason = f"git log failed ({_git_failure(proc)})"
        return index

    dates_seen: set[str] = set()

    for raw in _iter_blocks(proc.stdout):
        block = raw.decode("utf-8", "replace").strip("\n")
        if not block.strip():
            continue
        lines = block.split("\n")
        header = lines[0].split(FIELD)
        if len(header) < 5:
            continue
        commit_hash, author, iso_date, email = header[0], header[1], header[2], header[3]
        # The subject is last, so a stray separator inside it cannot shift fields.
        message = FIELD.join(header[4:])
        if not index.head:
            index.head = commit_hash

        entries: list[tuple[str, int, int]] = []
        for line in lines[1:]:
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            added_raw, deleted_raw, path = parts[0], parts[1], parts[2]
            try:
                added = int(added_raw)
            except ValueError:
                added = 0
            try:
                deleted = int(deleted_raw)
            except ValueError:
                deleted = 0
            entries.append((_normalize_path(path), added, deleted))

        if not entries:
            continue

        reverted = is_revert(message)
        fixed = is_fix(message) and not reverted
        index.commit_count += 1
        index.fix_commits += fixed
        index.revert_commits += reverted
        ts = _iso_to_ts(iso_date)
        if ts:
            index.first_ts = ts if not index.first_ts else min(index.first_ts, ts)
            index.last_ts = max(index.last_ts, ts)
            dates_seen.add(iso_date[:10])
            if ts > index.author_last_ts.get(author, 0.0):
                index.author_last_ts[author] = ts
        if email:
            index.author_emails.setdefault(author, set()).add(email.lower())

        if len(entries) > eligible_limit:
            index.bulk_commits += 1
        else:
            index.eligible_commits += 1
            index._max_eligible = max(index._max_eligible, len(entries))
            paths = sorted({p for p, _, _ in entries})
            if len(index.coupling) < MAX_COUPLING_PAIRS:
                # Counting the combinations of one commit is k(k-1)/2 pairs --
                # 19,900 of them at the 200-file ceiling -- and doing it one
                # Python iteration at a time is the longest thing in the build.
                # `Counter.update` over a plain iterable of keys adds one per key
                # in C, so a commit costs two C passes instead of k(k-1)/2
                # interpreted ones, and the pairs arrive in the order the loops
                # produced them: the dict's iteration order is unchanged, which
                # is what a stable sort by shared-commit count in `bridges.json`
                # relies on.
                index.coupling.update(combinations(paths, 2))
                if len(index.coupling) >= MAX_COUPLING_PAIRS:
                    index.coupling_capped = True
            else:
                # Past the cap the commit is refused whole -- that is the
                # contract `test_the_coupling_cap_admits_a_whole_commit_or_
                # skips_it_whole` pins, and moving the check into the pair loop
                # would move every bridge. What is left of it is counted at
                # O(1): the pair occurrences it carried, which is the work the
                # cap declined to do, and the commits it declined it for.
                index.coupling_capped = True
                index.coupling_skipped_commits += 1
                index.coupling_pairs_dropped += len(paths) * (len(paths) - 1) // 2

        for path, added, deleted in entries:
            if candidates is not None and path not in candidates:
                continue
            record = index.files.setdefault(path, FileGit())
            record.authors[author] = record.authors.get(author, 0) + added
            record.commits += 1
            record.added += added
            record.deleted += deleted
            record.hashes.append(commit_hash)
            record.fix_commits += fixed
            record.revert_commits += reverted
            if ts:
                if not record.first_ts or ts <= record.first_ts:
                    record.first_author = author
                record.first_ts = ts if not record.first_ts else min(record.first_ts, ts)
                record.commit_log.append((ts, added + deleted))
                record._author_log.append((ts, author))
                if ts > record.author_last.get(author, 0.0):
                    record.author_last[author] = ts
            if ts >= record.last_ts:
                record.last_ts = ts
                record.last_author = author
                record.last_message = message
            index.authors[author] = index.authors.get(author, 0) + added

    index.active_dates = len(dates_seen)
    index.available = index.commit_count > 0
    if not index.available:
        index.reason = "no commit history"
        return index

    _finalize_activity(index)
    return index


def _finalize_activity(index: "GitIndex") -> None:
    """Turn each file's raw commit log into monthly buckets and a heat score.

    Both are relative to the *repo's* newest commit (``index.last_ts``), never
    wall-clock time: an old clone should show its own newest files as new, and
    the buckets must not shift every time the test suite runs.
    """
    now = index.last_ts
    for record in index.files.values():
        for ts, churn in record.commit_log:
            days_ago = max(0.0, (now - ts) / 86400.0)
            bucket = min(ACTIVITY_BUCKETS - 1, int(days_ago // BUCKET_DAYS))
            record.activity[bucket] += 1
            record.recent_churn += churn * (0.5 ** (days_ago / HEAT_HALF_LIFE_DAYS))
        for ts, author in record._author_log:
            days_ago = max(0.0, (now - ts) / 86400.0)
            if days_ago < ACTIVITY_BUCKETS * BUCKET_DAYS:
                record.author_buckets.setdefault(author, set()).add(int(days_ago // BUCKET_DAYS))
        # The raw logs are only a scratch pad for the derived fields above.
        record.commit_log = []
        record._author_log = []


def _offset_zone(text: str | None) -> _dt.tzinfo:
    """`*text*` as a fixed UTC offset, or UTC itself when it names none.

    A date that carries no offset is read as UTC rather than left to the
    machine: "unspecified" has to become one specific instant for the timestamp
    to mean the same thing twice, and UTC is the one that does not make the
    answer depend on where the build is running.
    """
    if not text or text in ("Z", "z"):
        return _UTC
    digits = text[1:].replace(":", "")
    delta = _dt.timedelta(hours=int(digits[:2]), minutes=int(digits[2:4]))
    return _dt.timezone(-delta if text[0] == "-" else delta)


def _iso_to_epoch(iso: str) -> float | None:
    """The instant `iso` names, or None when it names none.

    Never returns a naive datetime's `.timestamp()`: the offset is attached
    here, on every path, because `.timestamp()` on a naive value is defined by
    the interpreter's local timezone and that is the whole defect this replaces.
    """
    match = _ISO_RE.fullmatch(iso)
    if match is None:
        return None
    parts = match.groupdict()
    # Microseconds are the resolution `datetime` keeps, so git's extra digits are
    # truncated rather than rounded: the value can only move down, and by less
    # than a microsecond.
    fraction = (parts["fraction"] or "")[:6]
    try:
        moment = _dt.datetime(
            int(parts["year"]),
            int(parts["month"]),
            int(parts["day"]),
            int(parts["hour"]),
            int(parts["minute"]),
            int(parts["second"] or 0),
            int(fraction.ljust(6, "0")) if fraction else 0,
            tzinfo=_offset_zone(parts["offset"]),
        )
        return moment.timestamp()
    except ValueError:
        return None


def _iso_to_ts(iso: str) -> float:
    """Git's ISO-8601 commit date as a UTC unix timestamp, or 0.0 for none.

    Memoised on the *stripped* string: the parse is a pure function of its
    argument, so a repository with 200,000 commits and 40 distinct dates parses
    40 times rather than 200,000. The import that used to sit inside this
    function ran once per commit, which is the other half of the cost and the
    reason it is at module scope now.
    """
    iso = iso.strip()
    cached = _ISO_TS.get(iso)
    if cached is not None:
        return cached
    value = _iso_to_epoch(iso)
    if value is None:
        # Not the shape git writes, but still a date somebody can mean.  3.11's
        # `fromisoformat` accepts forms the regex above does not (a basic-format
        # `20240101T100000`, say), and it may hand back a naive datetime, so the
        # offset is attached here too rather than left to the machine.
        try:
            moment = _dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
        except ValueError:
            value = 0.0
        else:
            value = (moment if moment.tzinfo else moment.replace(tzinfo=_UTC)).timestamp()
    _ISO_TS[iso] = value
    return value


def days_since(ts: float, now: float | None = None) -> float:
    if not ts:
        return 0.0
    now = now if now is not None else time.time()
    return max(0.0, (now - ts) / 86400.0)
