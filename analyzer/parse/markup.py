"""Markdown, HTML and stylesheet parsing.

Both formats turn structure into floors.  For Markdown the floor plan *is* the
heading tree.  For HTML -- which is the dominant language in a large
self-contained site, e.g. 284 pages / 152,362 lines in the reference repo --
headings give the floors and every inline ``<script>`` block is handed to the
brace scanner so real functions show up as real floors too.

Stylesheets (``.css``, ``.scss``, ``.sass``, ``.less``) are here for the same
reason: they are rule-structured text with a real comment syntax, and reading
them properly is the difference between a floor plan and a slab.  See
:func:`parse_stylesheet` -- the short version is that ``/* … */`` is
documentation, ``#id`` is a selector and not a comment, and each top-level rule
is one floor.
"""

from __future__ import annotations

import bisect
import re
from typing import NamedTuple

from . import Floor, ParseResult, STYLESHEET_EXTS, _shorten

# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------

_ATX = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
# A fence is a run of three or more backticks or three or more tildes, which
# may be indented (a fence inside a list item is still a fence to this reader;
# CommonMark's three-space limit is not enforced, so an indented fence never
# becomes prose).  The *whole run* is captured because its length and character
# are part of the fence: a closing fence must be the same character, at least as
# long as the one that opened the block, and carry nothing after it.  A shorter
# run (``` inside a ```` block) and a run with a trailing info string (```` ```json ````
# opening a block of its own) are therefore content, not terminators -- reading
# them as terminators is what mis-paired every fence in a document and left one
# code block open for a thousand lines.
_FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})(.*)$")
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)

# The recovery pass is the one reading in this module that *infers*, and it is
# only affordable because it happens once (see `parse_markdown`).  This bounds
# it anyway, so no file can buy the analyzer a second pass over its whole tail:
# past the cut the pre-existing reading is kept -- an unterminated fence obeyed
# -- and the file says the recovery was skipped, because a cut the reader cannot
# see is a measurement that found nothing.  The cut is this module's own rather
# than `clones.MAX_SOURCE_BYTES`: that one bounds a *measurement* (fingerprinting
# for twins) and this one bounds a *reading*, and the two are allowed to move
# apart.
MAX_RECOVERY_BYTES = 400_000


def parse_markdown(source: str) -> ParseResult:
    """One floor per heading, prose as documentation, code excluded.

    **An unterminated fence is abandoned, not obeyed.**  A fence that is never
    closed is a fault in the *reading*, not a statement that the rest of the file
    is code: nothing after it says where the code stops.  Running the fenced
    region to end-of-file therefore throws away every heading and every prose
    line after the opener and reports a document with almost no floors -- a
    silent, whole-file loss, which is the worst failure a city has (this reader
    once measured its own 1,553-line README at 2 floors and 101 documentation
    lines).  So the file is read a second time with that opener entering no
    fence, and its tail is read as markdown again.  The alternative failure -- a
    `#` comment inside a genuinely unterminated code block becoming a heading --
    is bounded and is *said*: ``parse_error`` names the line and ``confidence``
    drops to "low" (as `brace.py` does for an unterminated `/*`), so no reader
    mistakes the recovered tail for a measurement.

    **Exactly one opener is abandoned.**  Re-reading the file until nothing is
    open is quadratic on a file full of stray openers -- measured at 4x per
    doubling, 38.5 s on a 19,200-line file -- and every extra pass finds another
    unterminated opener to *report*, so a file with one typo is described as
    having three faults.  One abandoned opener costs two passes over the file
    whatever the file contains, and what is left unclosed afterwards is named
    rather than peeled.  Above `MAX_RECOVERY_BYTES` even those two passes are
    not spent: the fence is obeyed, the pre-existing reading stands, and the note
    says the recovery was skipped.

    **What the recovery costs.**  Fence *body* lines already increment `logical`
    before the `in_fence` skip, so `logical_loc` is unchanged whenever the
    abandoned tail carries no further fence-looking line.  When it does carry
    one, those markers become structure under the recovery and stop counting as
    logical source lines, so `logical_loc` moves by one per reclassified marker.
    That movement is real and is not claimed away: this is the one recovery in
    this reader that can move a height, and it is disclosed (`confidence` drops
    to "low") whenever it happens.
    """
    lines = source.splitlines()

    def scan(abandon: int) -> tuple[list[Floor], int, int, int]:
        """One pass over `lines`, yielding (floors, prose, logical, unclosed).

        `abandon` is the 1-based line of an opening fence that never closed, or
        0 for none: that line opens nothing, so what follows it is read as
        markdown with fence matching restarted from there.
        """
        floors: list[Floor] = []
        in_fence = False
        fence_char = ""
        fence_len = 0
        unclosed = 0
        prose = 0
        logical = 0

        for i, raw in enumerate(lines, 1):
            stripped = raw.strip()
            fence = _FENCE.match(raw)
            if fence:
                run, rest = fence.group(2), fence.group(3)
                if not in_fence:
                    if i != abandon:
                        in_fence = True
                        fence_char = run[0]
                        fence_len = len(run)
                        unclosed = i
                    continue
                if run[0] == fence_char and len(run) >= fence_len and not rest.strip():
                    in_fence = False
                    unclosed = 0
                elif stripped:
                    # Looks like a fence and cannot be one: a shorter run than
                    # the opener, or a run carrying an info string.  It is a
                    # line of the document, so it counts as one.
                    logical += 1
                continue
            if not stripped:
                continue
            logical += 1
            if in_fence:
                continue
            heading = _ATX.match(raw)
            if heading:
                floors.append(
                    Floor(
                        name=_shorten(heading.group(2), 80) or "(untitled)",
                        kind="heading",
                        line=i,
                        # A heading is one line, and `end_line` is that line.
                        end_line=i,
                        loc=1,
                        depth=len(heading.group(1)) - 1,
                    )
                )
            else:
                prose += 1

        return floors, prose, logical, unclosed

    floors, prose, logical, unclosed = scan(0)
    # The one opener the recovery abandons, the fence the recovered reading
    # still ends inside, and whether the recovery was cut short by size.
    still_open = 0
    skipped = False
    if unclosed:
        if len(source) > MAX_RECOVERY_BYTES:
            skipped = True
        else:
            floors, prose, logical, still_open = scan(unclosed)

    notes: list[str] = []
    confidence = "high"
    if unclosed:
        confidence = "low"
        if skipped:
            notes.append(
                f"unterminated code fence opened at line {unclosed}: source over "
                f"MAX_RECOVERY_BYTES ({MAX_RECOVERY_BYTES}), so the recovery was "
                f"skipped and its tail was read as code"
            )
        else:
            notes.append(
                f"unterminated code fence opened at line {unclosed}: its tail is "
                f"read as markdown, not code, so the floors below it are inferred"
            )
            if still_open:
                # One fault was repaired and the file still ends inside a fence:
                # that body was read as code, so reporting only the abandoned
                # opener would understate what the reading could not see.  It is
                # named as what it is -- a fence still open -- and never counted
                # as a second fault in the file, because the file has one.
                notes.append(
                    f"the reading still ends inside a fence at line {still_open}, "
                    f"read as code"
                )

    # Markdown prose documents itself; fenced code does not have to.
    comments = len(_HTML_COMMENT.findall(source))
    return ParseResult(
        language="markdown",
        logical_loc=logical,
        floors=floors,
        comment_lines=comments,
        doc_lines=prose + comments,
        confidence=confidence,
        parse_error="; ".join(notes)[:200],
        balanced=not unclosed,
    )


# --------------------------------------------------------------------------
# HTML
# --------------------------------------------------------------------------

_HEADING = re.compile(r"<h([1-6])\b[^>]*>(.*?)</h\1\s*>", re.IGNORECASE | re.DOTALL)
_SCRIPT = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.IGNORECASE | re.DOTALL)
_STYLE = re.compile(r"<style\b[^>]*>(.*?)</style\s*>", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<[^>]+>")
_ATTR_SRC = re.compile(r"\bsrc\s*=", re.IGNORECASE)


def _text_of(html: str) -> str:
    text = _TAG.sub(" ", html)
    text = (
        text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
        .replace("&gt;", ">").replace("&quot;", '"').replace("&#39;", "'")
    )
    return " ".join(text.split())


def _line_starts(source: str) -> list[int]:
    """Offset of the first character of every line.

    Turning a match offset into a line number by counting newlines up to it is
    O(len) per match, which on a page with many headings is quadratic in the
    page.  One pass here plus a bisect per match is O(len + matches log len).
    """
    starts = [0]
    pos = source.find("\n")
    while pos != -1:
        starts.append(pos + 1)
        pos = source.find("\n", pos + 1)
    return starts


def parse_html(source: str) -> ParseResult:
    lines = source.splitlines()
    blank = sum(1 for line in lines if not line.strip())
    logical = len(lines) - blank

    floors: list[Floor] = []
    line_starts = _line_starts(source)

    # Headings -> floors.
    for match in _HEADING.finditer(source):
        name = _text_of(match.group(2))
        if not name:
            continue
        line_no = bisect.bisect_right(line_starts, match.start())
        floors.append(
            Floor(
                name=_shorten(name, 80),
                kind="heading",
                line=line_no,
                end_line=line_no,
                loc=1,
                depth=int(match.group(1)) - 1,
            )
        )

    # Inline scripts -> functions and classes, via the shared brace scanner.
    script_lines = 0
    for match in _SCRIPT.finditer(source):
        attrs, body = match.group(1), match.group(2)
        if _ATTR_SRC.search(attrs or "") or not body.strip():
            continue
        # Line the body starts on, less one: the inner floors are numbered from
        # the body, so this is what maps them back onto the page.
        offset = bisect.bisect_right(line_starts, match.start(2)) - 1
        script_lines += body.count("\n") + 1
        try:
            from .brace import parse_brace

            inner = parse_brace(body, "javascript")
        except Exception:
            continue
        for floor in inner.floors:
            # Carry every field of the inner floor, re-basing only its line
            # numbers onto the page.  Dropping `complexity`, `is_entrypoint`
            # or `truncated` here made a page's real branchiness read as 0
            # exactly where the file claimed it had been measured (#42).
            floors.append(
                Floor(
                    name=floor.name,
                    kind=floor.kind,
                    doc=floor.doc,
                    line=floor.line + offset,
                    end_line=floor.end_line + offset,
                    loc=floor.loc,
                    depth=floor.depth,
                    is_entrypoint=floor.is_entrypoint,
                    complexity=floor.complexity,
                    truncated=floor.truncated,
                )
            )

    # Hide script/style bodies so they are not mistaken for page prose.
    without_code = _STYLE.sub(" ", source)
    without_code = _SCRIPT.sub(" ", without_code)
    # Remove comments, then count lines that still carry visible text.
    body_no_comments = _HTML_COMMENT.sub(" ", without_code)
    prose_lines = 0
    for line in body_no_comments.splitlines():
        if _text_of(line):
            prose_lines += 1

    comment_count = len(_HTML_COMMENT.findall(source))

    # Debt and clone fingerprints are combined over the whole page here,
    # rather than left to `parse_text`: `html` is not in `CODE_LANGUAGES`,
    # so the wrapper never scans a page, and an inline script's own debt
    # would otherwise be lost with its floors' complexity (#42).  `scan_debt`
    # over the full source already covers the HTML comments and the script
    # bodies (each marker must start its comment, so prose mentioning TODO
    # is not counted).  Fingerprints use the javascript keyword table --
    # the language the inline scripts were parsed as -- via the shared set
    # `keywords_for` returns for a name it does not know.
    from . import scan_debt

    debt = scan_debt(source)
    fingerprints: list[int] = []
    try:
        from ..clones import MAX_SOURCE_BYTES, fingerprint, keywords_for

        if len(source) <= MAX_SOURCE_BYTES:
            fingerprints = fingerprint(source, keywords_for("javascript"))
    except Exception:  # pragma: no cover - extras never break a parse
        fingerprints = []

    if not floors and logical:
        # No structure at all: one floor for the whole page, so there is
        # something to enter.  `line` is 1 and `end_line` the last line, which
        # is the same convention every other floor uses.
        page_end = max(1, len(lines))
        floors.append(
            Floor(
                name="page",
                kind="section",
                line=1,
                end_line=page_end,
                loc=page_end,
                depth=0,
            )
        )

    return ParseResult(
        language="html",
        logical_loc=logical,
        floors=floors,
        comment_lines=comment_count,
        doc_lines=prose_lines + comment_count,
        confidence="high" if logical else "medium",
        debt=debt,
        debt_markers=len(debt),
        fingerprints=fingerprints,
    )


# --------------------------------------------------------------------------
# Stylesheets
# --------------------------------------------------------------------------
#
# A stylesheet is the one text format where the generic fallback reads backwards:
# `#` opens an id selector, which is a *rule head* and therefore code, and
# `/* … */` is a comment, which is therefore documentation.  The generic reader
# had those two exactly swapped, so a stylesheet's height was its comment count
# and its documentation ratio was its selectors.
#
# A real reader fixes both halves.  `/* … */` and sass's `//` are stripped before
# anything else, so `logical_loc` counts the rules and declarations that are
# there -- which is the height rule this analyzer keeps everywhere: height is
# logical source lines, never bytes and never a comment.  Then a brace-depth walk
# over the masked text gives one floor per *top-level* rule, which is the unit a
# stylesheet is actually written in.
#
# `STYLESHEET_EXTS` is defined once in the package dispatch table
# (`analyzer/parse/__init__.py`, #151) and imported above; this module is the
# reader it dispatches to, so the table and the reader cannot drift apart.


class _Stripped(NamedTuple):
    """One masking pass over a stylesheet."""

    lines: list[str]          # comments and string bodies replaced by spaces
    comment_only: set[int]    # lines that carry a comment and no code
    unterminated: str         # "" or the construct that ran off the end


def _strip_stylesheet(source: str) -> _Stripped:
    """Mask comments and strings, keeping every line break in place.

    The line numbering is what the floor plan and the height are both measured
    in, so a masked line is the same line: newlines are emitted, the rest of a
    comment or a string is dropped.
    """
    out: list[str] = []
    comment_only: set[int] = set()
    unterminated = ""
    line = 1
    line_has_code = False
    line_has_comment = False
    i = 0
    n = len(source)
    last = ""  # the last code character, to tell `http://` from a `//` comment

    def newline(inside_comment: bool = False) -> None:
        """End a line.  ``inside_comment`` keeps the comment flag set, so every
        line a multi-line comment covers counts as a comment line and not only
        the one the comment opened on."""
        nonlocal line, line_has_code, line_has_comment
        out.append("\n")
        if line_has_comment and not line_has_code:
            comment_only.add(line)
        line += 1
        line_has_code = False
        if not inside_comment:
            line_has_comment = False

    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if ch == "\n":
            newline()
            i += 1
            continue
        if ch == "/" and nxt == "*":
            i += 2
            line_has_comment = True
            closed = False
            while i < n:
                if source[i] == "*" and i + 1 < n and source[i + 1] == "/":
                    i += 2
                    closed = True
                    break
                if source[i] == "\n":
                    newline(inside_comment=True)
                i += 1
            if not closed:
                # Everything after this is inside a comment that never ends.
                unterminated = "block comment"
            continue
        if ch == "/" and nxt == "/" and last != ":":
            # `//` is a line comment in sass/scss/less.  The `:` guard is what
            # keeps `url(http://…)` from swallowing the rest of its line.
            while i < n and source[i] != "\n":
                i += 1
            line_has_comment = True
            continue
        if ch in "\"'":
            quote = ch
            i += 1
            line_has_code = True
            last = quote
            while i < n:
                cur = source[i]
                if cur == "\\":
                    i += 2
                    continue
                i += 1
                if cur == quote or cur == "\n":
                    break
            continue
        if ch.isspace():
            out.append(ch)
        else:
            line_has_code = True
            last = ch
            out.append(ch)
        i += 1
    if line_has_comment and not line_has_code:
        comment_only.add(line)
    return _Stripped("".join(out).splitlines(), comment_only, unterminated)


def _rule_name(prelude: str) -> str:
    """The name a top-level rule is known by.

    A selector loses its leading combinators (``#header`` is ``header``,
    ``.btn.primary`` is ``btn.primary``) because those are punctuation, not
    part of what the rule is called.  An at-rule keeps its ``@``, since that is
    the token that says it is a group of rules rather than a rule.
    """
    text = " ".join(prelude.split()).rstrip(";").strip()
    if not text:
        return "rule"
    if text.startswith("@"):
        return _shorten(text, 80)
    return _shorten(text.lstrip("#.:[]&>+~*"), 80) or "rule"


def parse_stylesheet(source: str) -> ParseResult:
    """One floor per top-level rule, comments as documentation, honest height.

    ``confidence`` is "medium", not "high": the rules come from a brace-depth
    walk over masked text rather than a CSS parser, so nesting, at-rule preludes
    and selector lists are read as well as a brace scan can read them and no
    better.  Saying so is the point.
    """
    stripped = _strip_stylesheet(source)
    lines = source.splitlines()
    comment_lines = len(stripped.comment_only)
    # A blank line *inside* a block comment is both blank and a comment line, so
    # it is counted once: `blank` excludes anything the stripper already owns.
    blank = sum(
        1
        for number, line in enumerate(lines, 1)
        if not line.strip() and number not in stripped.comment_only
    )
    # Height is logical source lines: the comments are subtracted *before* this,
    # so a 40-line banner comment is documentation and not forty floors.
    logical = max(0, len(lines) - blank - comment_lines)

    floors: list[Floor] = []
    open_rules: list[tuple[Floor, int]] = []  # (floor, depth it opened at)
    prelude: list[str] = []
    prelude_line = 0
    depth = 0
    for number, raw in enumerate(stripped.lines, 1):
        if not open_rules and not prelude and not raw.strip():
            continue
        if not open_rules and not prelude and prelude_line == 0:
            prelude_line = number
        for ch in raw:
            if ch == "{":
                floor = Floor(
                    name=_rule_name("".join(prelude)),
                    kind="rule",
                    line=prelude_line or number,
                    end_line=number,
                    loc=1,
                    depth=depth,
                )
                open_rules.append((floor, depth))
                depth += 1
                prelude = []
                prelude_line = 0
            elif ch == "}":
                if open_rules:
                    floor, opened_at = open_rules.pop()
                    floor.end_line = number
                    floor.loc = max(1, floor.end_line - floor.line + 1)
                    if opened_at == 0:
                        # Only the top level is a floor; a rule nested inside an
                        # `@media` is part of its parent's plate, not a plate.
                        floors.append(floor)
                depth = max(0, depth - 1)
                prelude = []
                prelude_line = 0
            elif ch == ";" and not open_rules:
                # An at-statement (`@import "x";`): a line of code with no block.
                prelude = []
                prelude_line = 0
            elif not open_rules:
                prelude.append(ch)

    notes: list[str] = []
    confidence = "medium"
    unclosed = [floor for floor, _ in open_rules]
    for floor in unclosed:
        # The `}` never came, so the extent is the end of the file and is a
        # bound rather than a reading -- exactly what `Floor.truncated` is for.
        floor.truncated = True
        floor.end_line = max(floor.end_line, len(lines))
        floor.loc = max(1, floor.end_line - floor.line + 1)
        if floor.depth == 0:
            floors.append(floor)
    if unclosed:
        notes.append(
            f"{len(unclosed)} rule(s) never closed; their end_line is the end of "
            f"the file, not a measured extent"
        )
        confidence = "low"
    if stripped.unterminated:
        notes.append(
            f"unterminated {stripped.unterminated}: everything after it is masked, "
            f"so the floors above are only what could be read"
        )
        confidence = "low"

    return ParseResult(
        language="css",
        logical_loc=logical,
        floors=floors,
        comment_lines=comment_lines,
        doc_lines=comment_lines,
        confidence=confidence,
        parse_error="; ".join(notes)[:200],
        balanced=not stripped.unterminated,
    )
