"""Brace-family scanner for js/ts/jsx/tsx/java/go/c/cpp/cs/rs/kt/swift/php/scala.

This is a **heuristic**.  It strips strings, comments and (in js/ts) regex
literals with a small state machine, tracks brace depth, and regex-matches
declarations at the shallowest depth that has any.  That is enough to count
floors and comment ratio honestly; it is not an AST and must not be trusted for
anything semantic.  Results carry ``confidence="medium"`` to say so out loud.

Three failures demote the file to ``confidence="low"`` rather than letting the
reader believe a shorter floor plan than the file has:

  * a construct that runs off the end of the source (an unterminated ``/*``,
    a quote with no partner) masks everything after it, so ``balanced`` is
    ``False`` and ``parse_error`` names it;
  * the braces do not balance -- a ``}`` with no ``{``, or a ``{`` with no
    ``}``.  Depth is still clamped at zero, because an unclamped dip would drag
    the base depth below the file's top level and delete the floors above it,
    but the clamp no longer swallows the fault: a ``}`` with nothing open is
    counted and a file that ends deep is measured, so ``balanced`` is ``False``,
    ``confidence`` is ``low`` and ``parse_error`` says which way it is out;
  * every floor hit ``FLOOR_SPAN_CAP``, so nothing could be bounded.  A
    *fraction* of floors hitting the cap is not the file's fault: each of those
    floors carries ``Floor.truncated``, and the file names the count.
"""

from __future__ import annotations

import re
from typing import Callable, NamedTuple

from . import DEBT_MARKER, Floor, ParseResult

STRING_QUOTES = {'"', "'", "`"}

_CLASS_KEYWORDS = ("class", "interface", "struct", "enum", "impl", "trait", "object",
                   "protocol", "extension", "record", "union", "namespace")
_FUNC_KEYWORDS = ("function", "func", "fn", "def", "fun", "sub", "proc", "constructor")

# Regexes built per language family, applied to the masked source.
_RE_CLASS = re.compile(
    r"^\s*(?:(?:export|public|private|protected|internal|abstract|final|open|sealed|data|"
    r"pub|static|partial|async)\s+)*"
    r"(?:" + "|".join(_CLASS_KEYWORDS) + r")\s+([A-Za-z_$][\w$]*)"
)
_RE_FUNC = re.compile(
    r"^\s*(?:(?:export|public|private|protected|internal|abstract|final|open|sealed|"
    r"pub|static|partial|async|virtual|override|synchronized|native|unsafe|inline|"
    r"constexpr|extern|default)\s+)*"
    r"(?:" + "|".join(_FUNC_KEYWORDS) + r")\s+\*?\s*([A-Za-z_$][\w$]*)"
)
# `const handler = async (a) => {}` / `let f = function () {}`
_RE_ASSIGN_FN = re.compile(
    r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*"
    r"(?:async\s+)?(?:function\b|\([^)]*\)\s*(?::[^=]+)?=>|[A-Za-z_$][\w$]*\s*=>)"
)
# Java/C#/C++ style: `public static int compute(` at depth 0.
#
# `\s` used to sit inside *both* the modifier group and the type class, so one
# whitespace run had one valid split per character and the engine tried every
# one: 4.0x per doubling, 2.6 s for an 8,000-character run.  Each construct
# now owns a disjoint part of the line, so that split is unique: the same run
# costs 2.0x per doubling, 0.0007 s at 8,000 characters, measured the same way
# out to 512,000.
#
# That was the only ambiguity here, and removing it is all this rewrite did.
# A *modifier chain* -- `public ` repeated with nothing after it -- is still
# quadratic, and this pattern is *not* a linear search: the prefix group can
# end at every token boundary and the lazy `(?:\s+TYPE+)*?` then tries every
# iteration count, so k keywords cost k^2 attempts.  Measured at 8,000
# characters: 4.0x per doubling, 0.33 s.  The previous pattern was quadratic
# there too, so that is not a regression, but the constant is bigger --
# 1.29x slower on `public `, 2.07x slower on `public` with no space at all.
# Closing that last one needs `(?>...)` or a possessive quantifier, both of
# which are Python 3.11 and this repo must run on 3.9.
#
# MATCH ONLY.  `parse_brace` is the sole call site and it calls `.match`, once
# per non-blank line.  The old pattern began with `^`, which makes `search`
# short-circuit to offset 0; without the anchor `search` retries at every
# offset and measures 174x slower at 1,400 characters and 347x at 2,800 on a
# modifier chain.  Do not point this pattern at a whole file with `search` or
# `findall`.
_RE_METHOD_FORM = re.compile(
    r"(?:(?:public|private|protected|internal|static|final|virtual|override|"
    r"abstract|synchronized|native|unsafe|async|inline|constexpr|explicit|friend|"
    r"sealed|partial|extern|\s)+)"
    r"[A-Za-z_][\w:<>,\[\]\.\?\*&]*(?:\s+[\w:<>,\[\]\.\?\*&]+)*?"
    r"\s+([A-Za-z_]\w*)\s*\("
)

METHOD_FORM_LANGS = {"java", "csharp", "cpp", "c", "dart", "groovy", "scala", "kt", "kotlin"}

# How far the search for a floor's closing brace may walk.  Normally it stops
# at the next line back at base depth, which costs one line per floor; when
# the braces never balance it would instead run to EOF and be paid again by the
# complexity pass, once per floor.  The ceiling makes that a constant per
# floor.  A body that hits it is reported as `Floor.truncated` -- its `end_line`
# is the line the walk reached, not the line it read to -- and the file says how
# many floors that was, instead of the whole file being blamed for one of them.
FLOOR_SPAN_CAP = 2000

# Keywords that a method-form match must not be mistaken for.
_CONTROL = {
    "if", "for", "while", "switch", "catch", "return", "do", "else", "case", "new",
    "throw", "try", "using", "foreach", "synchronized", "sizeof", "typeof", "delete",
    "await", "yield", "assert", "sizeof", "namespace",
}

# --------------------------------------------------------------------------
# Regex literals (js/ts only)
# --------------------------------------------------------------------------

# Only these languages spell a regex as `/…/`; in C/Java/Go a `/` is always
# division or a comment, so the branch below never runs for them.
REGEX_LANGS = {"javascript", "typescript"}

# A `/` that can only be division opens nothing.  Everything else may start a
# regex literal -- including after a keyword that takes an expression
# (`return /x/`) -- which is the best a scanner can do without parsing.
_REGEX_PRECEDING = {
    "return", "typeof", "instanceof", "in", "of", "new", "delete", "void",
    "case", "do", "else", "yield", "await", "throw",
}
_WORD_CHARS = "_$"

# A `)` that closes one of these is the end of a *control header*, and a control
# header is followed by a statement rather than by a second operand: in
# `if (x) /\{/.test(s)` the `/` opens a regex literal, not a division.  The
# scanner only knows the closing paren, so it remembers what each `(` was
# opened behind; that is the whole difference between "a regex" and "a division"
# here, and getting it wrong leaves the quantifier brace of `/\{/` in the
# stream, which puts every later declaration one level too deep and deletes it.
_CONTROL_PAREN = {"if", "elif", "while", "for", "foreach", "with", "switch", "catch"}


def _ends_expression(last_char: str, last_word: str) -> bool:
    """True when a `/` here is division rather than the start of a regex.

    Whitespace is not part of the answer, so the caller tracks the last
    non-space character.  An empty one -- the start of the file, or the
    position just after a control header's `)` -- may be a regex, because a
    control header is followed by a statement and a statement can begin with
    one.
    """
    if last_word in _REGEX_PRECEDING:
        return False
    return bool(last_char) and (last_char.isalnum() or last_char in "_$)]}\"'`")


def _regex_end(source: str, start: int) -> int:
    """Index just past the `/…/` literal opening at `start`, else -1.

    A regex literal cannot span lines and cannot be unterminated, so a newline
    or the end of the file before the closing slash means this `/` was
    division after all -- the caller falls back rather than swallowing the rest
    of the file.  A `/` inside a character class is an ordinary member.
    """
    i = start + 1
    n = len(source)
    in_class = False
    while i < n:
        ch = source[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "\n":
            return -1
        if in_class:
            if ch == "]":
                in_class = False
        elif ch == "/":
            return i + 1
        elif ch == "[":
            in_class = True
        i += 1
    return -1


# --------------------------------------------------------------------------
# Quoted literals
# --------------------------------------------------------------------------
#
# A template literal's `${…}` is code, and it may hold another template
# literal.  Scanning a backtick to the next backtick -- which is what this used
# to do -- closes the *outer* template on the one nested inside `${…}` and then
# reads the rest of the substitution as code, so `` `a ${`b{`} c` `` leaves the
# brace depth permanently one too high and every declaration after it reads as
# nested.  The substitution is therefore consumed as a balanced unit, recursively,
# so the whole literal is masked and the depth never moves.


def _scan_quoted(source: str, i: int, n: int, on_newline: Callable[[], None]) -> int:
    """Index just past the quoted literal opening at `i`, or -1 if it ran off
    the end of the file without closing.

    `on_newline` is called once per line the literal crosses, so the masked
    output keeps its line numbering.  A `'`/`"` string cannot span lines, so a
    newline ends it (and is consumed, as before); a backtick template can, so
    the newline is only counted.
    """
    quote = source[i]
    i += 1
    while i < n:
        ch = source[i]
        if ch == "\\":
            i += 2
            continue
        if quote == "`" and ch == "$" and i + 1 < n and source[i + 1] == "{":
            end = _scan_substitution(source, i + 2, n, on_newline)
            if end > 0:
                i = end
                continue
            # A `${` that never closes is malformed input: fall back to reading
            # the template as one flat run of characters rather than guessing.
            return _scan_to_quote(source, i, n, quote, on_newline)
        if ch == quote:
            return i + 1
        if ch == "\n":
            on_newline()
            i += 1
            if quote != "`":
                return i
            continue
        i += 1
    return -1


def _scan_to_quote(source: str, i: int, n: int, quote: str, on_newline: Callable[[], None]) -> int:
    """The flat scan: everything up to the next unescaped `quote`."""
    while i < n:
        ch = source[i]
        if ch == "\\":
            i += 2
            continue
        if ch == quote:
            return i + 1
        if ch == "\n":
            on_newline()
            i += 1
            if quote != "`":
                return i
            continue
        i += 1
    return -1


def _scan_substitution(source: str, i: int, n: int, on_newline: Callable[[], None]) -> int:
    """Index just past the `}` closing a `${…}` substitution, or -1.

    A substitution is an expression, so its braces nest and it may hold further
    strings.  A newline before the closing brace means this is not a
    substitution after all (a `$` in prose, a regex), and -1 says so.
    """
    depth = 0
    while i < n:
        ch = source[i]
        if ch == "\\":
            i += 2
            continue
        if ch in STRING_QUOTES:
            end = _scan_quoted(source, i, n, on_newline)
            if end < 0:
                return -1
            i = end
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            if not depth:
                return i + 1
            depth -= 1
        elif ch == "\n":
            return -1
        i += 1
    return -1


def _is_rust_lifetime(source: str, i: int, n: int) -> bool:
    """Whether the `'` at `i` is a Rust lifetime rather than a character literal.

    Rust has no multi-character `'` string.  The only literals there are are
    `'a'`, `'\n'`, `'\\''` and `'\\u{1F600}'`, so a `'` whose literal does not close
    the way one of those does is a lifetime: `&'static str`, `struct S<'a>`,
    `impl<'a, 'b>`.  Read as a string opener it masked the rest of its line,
    because a `'`-string cannot span lines -- so in `fn f() -> &'static str {`
    the `{` was swallowed, the matching `}` arrived with nothing open, and one
    of the commonest signatures in the language was reported as unbalanced.
    A lifetime masks nothing, so the line is left to be read as code.

    This cannot be a rule for every language here: `'` opens a real string in
    js, c, csharp, java, kotlin, scala, swift, php, dart, go, groovy, solidity,
    zig and objectivec, and none of them may be changed.  Rust is the one that
    spells an identifier with `'`.
    """
    if i >= n or source[i] != "'":
        return False
    j = i + 1
    if j < n and source[j] == "\\":
        j += 1
        if j < n and source[j] == "u" and j + 1 < n and source[j + 1] == "{":
            close = source.find("}", j + 2)
            if close < 0:
                return False  # unterminated escape: let the flat scan report it
            j = close
        return not (j + 1 < n and source[j + 1] == "'")
    if j < n:
        j += 1
    return not (j < n and source[j] == "'")


class _Stripped(NamedTuple):
    """What one masking pass over a source produced."""

    lines: list[str]          # the masked source, one entry per source line
    depth_at_line: list[int]  # brace depth at the *start* of each line, +1 entry
    comment_only: set[int]    # lines that carry a comment and no code
    debt: int                 # debt markers written inside comments
    unterminated: str         # "" or the construct that ran off the end of the file
    negative_depth: int       # `}` seen with nothing open: a brace with no partner
    final: int                # the depth at end of file, above 0 if a `{` never closed


def _strip(source: str, language: str) -> _Stripped:
    """Mask strings, comments and js/ts regex literals, and track brace depth.

    Strings, comments and js/ts regex literals are replaced by spaces while
    newlines are preserved, so offsets stay aligned with the original source
    and regex matching cannot see a declaration inside a literal.  Braces in a
    regex (`/[{}]/`, `s.replace(/{/g, "")`) must be masked too, or they move the
    depth and drop every declaration after them.

    A construct that runs off the end of the file -- an unterminated `/*`, a
    quote with no closing partner -- masks everything after it, and everything
    after it is then *invisible* rather than *absent*.  The pass names it in
    `unterminated` so the caller can demote the file and say why, rather than
    reporting the floors it could see as though they were all of them.

    One quote is not a quote in every language.  A `'` opens a string everywhere
    except Rust, where it opens a one-character literal or a lifetime; see
    `_is_rust_lifetime`, which is what keeps `fn f() -> &'static str {` from
    having its `{` masked away by the rest of the signature.

    Depth **is** clamped at zero, and that clamp is load-bearing: every
    comparison this module makes is against `base`, the shallowest depth any
    declaration was found at, so an unclamped extra `}` drags `base` below the
    file's own top level and silently deletes the floors that were above it --
    measured, one stray `}` after `class Store` cost the plan the `Store` floor
    entirely.  Clamping is therefore kept, and the two facts the verdict needs are
    read off the walk instead, which clamping loses neither of: `negative_depth`
    counts the `}` that arrived with nothing open, and `final` is the depth the
    walk ended at.  Either being non-zero says the braces do not balance, and the
    caller reports that rather than the scanner absorbing it.
    """
    hash_comments = language in {"php", "perl", "shell", "ruby", "python", "r"}
    regex_langs = language in REGEX_LANGS
    out: list[str] = []
    depth_at_line: list[int] = []
    comment_only: set[int] = set()
    debt = 0
    unterminated = ""

    depth = 0
    negative_depth = 0
    line = 1
    i = 0
    n = len(source)
    line_has_code = False
    line_has_comment = False
    depth_at_line.append(0)
    # The last piece of code seen, to tell a regex literal from a division.
    last_char = ""
    last_word = ""
    # What each open paren was opened behind, and the control keyword a just-
    # closed one was, so a `/` after `)` can be read as a regex.
    paren_stack: list[str] = []
    forced_word = ""

    def newline(inside_comment: bool = False) -> None:
        """End a line.  ``inside_comment`` keeps the comment flag set, so every
        line a multi-line ``/* … */`` block covers counts as a comment line and
        not only the one it opened on.  This mirrors the stylesheet reader's
        carry in ``markup.py``; without it the block's interior and closing
        lines read as code, inflating height and deflating the doc share
        (#128)."""
        nonlocal line, line_has_code, line_has_comment
        out.append("\n")
        if line_has_comment and not line_has_code:
            comment_only.add(line)
        line += 1
        line_has_code = False
        if not inside_comment:
            line_has_comment = False
        depth_at_line.append(depth)

    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""

        if ch == "\n":
            newline()
            i += 1
            continue

        if (ch == "/" and nxt == "/") or (hash_comments and ch == "#"):
            start = i
            while i < n and source[i] != "\n":
                i += 1
            debt += len(DEBT_MARKER.findall(source, start, i))
            line_has_comment = True
            continue
        if ch == "/" and nxt == "*":
            start = i
            i += 2
            line_has_comment = True
            while i < n and not (source[i] == "*" and i + 1 < n and source[i + 1] == "/"):
                if source[i] == "\n":
                    newline(inside_comment=True)
                i += 1
            if i >= n:
                # No `*/` anywhere: the rest of the file is inside this comment.
                unterminated = "block comment"
            else:
                i += 2
            debt += len(DEBT_MARKER.findall(source, start, min(i, n)))
            continue
        if ch == "/" and regex_langs and not _ends_expression(last_char, last_word):
            end = _regex_end(source, i)
            if end > 0:
                # A regex literal holds no newline, so spaces keep the line
                # offsets intact.
                out.append(" " * (end - i))
                line_has_code = True
                last_char = ""
                last_word = ""
                i = end
                continue
        if ch in STRING_QUOTES and not (language == "rust" and _is_rust_lifetime(source, i, n)):
            end = _scan_quoted(source, i, n, newline)
            if end < 0:
                # A quote with no partner before the end of the file: what
                # follows is masked, not measured, so the caller must say so.
                unterminated = unterminated or f"{ch} string"
                i = n
            else:
                i = end
            line_has_code = True
            last_char = ch
            last_word = ""
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            # Clamped, because an unclamped dip moves `base` and deletes the
            # floors above it; counted, because that is the whole fault.
            if depth:
                depth -= 1
            else:
                negative_depth += 1
        elif ch == "(":
            paren_stack.append(last_word)
        elif ch == ")":
            closed = paren_stack.pop() if paren_stack else ""
            if closed in _CONTROL_PAREN:
                forced_word = closed
        if not ch.isspace():
            line_has_code = True
            if forced_word:
                # A control header ended here.  What follows it is a statement,
                # not a second operand, so there is no preceding value for a `/`
                # to divide: the next one may open a regex.
                last_word = forced_word
                last_char = ""
                forced_word = ""
            else:
                last_char = ch
                if ch.isalnum() or ch in _WORD_CHARS:
                    last_word += ch
                else:
                    last_word = ""
        out.append(ch)
        i += 1

    # A final line with no trailing newline never passes through `newline()`,
    # so flush it here -- but only when the file's last character is not a
    # newline.  When it is one, the line in hand is the phantom past EOF
    # (already counted on its last real line by the `newline()` that consumed
    # it), and counting it would invent a comment line the file does not have
    # and break the unterminated invariant (#128).  The flush records what
    # `newline()` would have had the file ended with a newline: a trailing
    # `//` line, or a block closing on the last line.
    if line_has_comment and not line_has_code and not source.endswith("\n"):
        comment_only.add(line)
    return _Stripped(
        "".join(out).splitlines(), depth_at_line, comment_only, debt, unterminated,
        negative_depth, depth,
    )


# Relative import/require specifiers only: `import x from 'react'` cannot
# resolve to a file in this repo and is not worth carrying past this module.
# Applied to the raw source rather than the masked one -- a heuristic on top
# of a heuristic, medium confidence either way, and false positives from a
# commented-out import are rare enough not to matter for a centrality score.
_RE_RELATIVE_IMPORT = re.compile(
    r"""(?:from|import)\s+['"](\.[^'"]+)['"]|require\(\s*['"](\.[^'"]+)['"]\s*\)"""
)


def _relative_imports(source: str) -> list[str]:
    imports = []
    for match in _RE_RELATIVE_IMPORT.finditer(source):
        imports.append(match.group(1) or match.group(2))
    return imports


# The other half: bare specifiers (`'react'`, `'@scope/pkg/sub'`, `'node:fs'`)
# are packages from outside the repository -- its external trade. Reduced to
# the package name (`@scope/pkg`, `lodash`), which is what a manifest declares.
#
# The first alternative's run between `export` and `from` is **bounded**.  Left
# unbounded it is quadratic on an ordinary repository: a generated module is
# thousands of quote-free `export const x = compute(1);` lines, and at each of
# them the lazy run walks the whole rest of the file looking for a `from` that
# is not there.  A real `from` clause is on the same line as its `import`, or a
# short braced list below it; 200 characters covers that and bounds the work
# per start position at a constant.
_RE_BARE_IMPORT = re.compile(
    r"""(?:^|[\s;])(?:import|export)\s[^'"]{0,200}?from\s+['"]([^'"./][^'"]*)['"]"""
    r"""|(?:^|[\s;])import\s+['"]([^'"./][^'"]*)['"]"""
    r"""|\brequire\(\s*['"]([^'"./][^'"]*)['"]\s*\)"""
    r"""|\bimport\(\s*['"]([^'"./][^'"]*)['"]\s*\)""",
    re.MULTILINE,
)
# A specifier is named by a quote and reached through one of these three words,
# so a source with none of them cannot produce a package however the pattern
# above is written.  Substring tests over the source, so linear.
_BARE_HINTS = ("import", "export", "require")


def package_name(spec: str) -> str:
    """`@scope/pkg/deep` -> `@scope/pkg`; `lodash/fp` -> `lodash`; `node:fs` -> `node:fs`."""
    parts = spec.split("/")
    if spec.startswith("@") and len(parts) >= 2:
        return "/".join(parts[:2])
    return parts[0]


def _bare_packages(source: str) -> list[str]:
    """The packages a js/ts source imports by bare specifier, in first-seen order.

    The two guards are what a generated module needs: it is long, and it is
    mostly quote-free, so the pattern has nothing to latch onto and every start
    position is a full-length retry.
    """
    if "'" not in source and '"' not in source:
        return []
    if not any(hint in source for hint in _BARE_HINTS):
        return []
    found = []
    for match in _RE_BARE_IMPORT.finditer(source):
        spec = next(g for g in match.groups() if g)
        name = package_name(spec.strip())
        if name and name not in found:
            found.append(name)
    return found


# Keyword-count complexity heuristic, applied to a floor's own masked line
# range. Not an AST, so this over- or under-counts (a `case` inside a string
# is already stripped by `_strip`, but a `for` inside a comment slipping past
# it would not be); confidence for brace languages is "medium" everywhere
# else in this file for the same reason.
_RE_COMPLEXITY_KEYWORD = re.compile(r"\b(?:if|for|foreach|while|catch|case)\b")
_RE_COMPLEXITY_OPERATOR = re.compile(r"&&|\|\||\?\?")


def _complexity_of_lines(masked_lines: list[str], start: int, end: int) -> int:
    # `end` is inclusive, so the span is [start - 1, end) of the masked lines.
    span = masked_lines[max(0, start - 1) : max(0, end)]
    return sum(
        len(_RE_COMPLEXITY_KEYWORD.findall(line)) + len(_RE_COMPLEXITY_OPERATOR.findall(line))
        for line in span
    )


# Type declarations anywhere in the masked source, and the abstract ones among
# them. Keyword counts on stripped code: medium confidence, like the rest here.
_RE_TYPE_DECL = re.compile(r"\b(?:class|interface|trait|protocol|struct)\s+[A-Za-z_$][\w$]*")
_RE_ABSTRACT_DECL = re.compile(
    r"\b(?:interface|trait|protocol)\s+[A-Za-z_$][\w$]*|\babstract\s+(?:\w+\s+)*class\b"
)
# C++ pure virtual: `virtual void f() = 0;`  (IMP-147)
#
# The old one-shot pattern `\bvirtual\b[^;{]*\)\s*(?:const\s*)?=\s*0\s*;` was
# quadratic under `.search`: with no `;` or `{` after it, the unbounded middle
# of every `virtual` occurrence rescanned to end of file -- 4.0x per doubling,
# 7.5 s on a 136 KB crafted file.  A lazy middle does not fix that (it still
# rescans per occurrence), and a tempered middle that stops at the next
# `virtual` would change the match span when one sits inside the first match's
# middle, so the scan is written out instead: one pass over `virtual`
# occurrences, each examined only up to the next `;` or `{` (the old middle's
# barrier), with the tail pattern alone deciding the rest.  The next-`;`/`{`
# cursors only ever advance, so no terminator is rescanned from an earlier
# start -- per-`virtual` `find`s would rescan to EOF whenever one terminator
# is absent from the file.  At most one `)` in a segment can start a matching
# tail, so the span is the old pattern's.
_RE_VIRTUAL_WORD = re.compile(r"\bvirtual\b")
_RE_PURE_VIRTUAL_TAIL = re.compile(r"\s*(?:const\s*)?=\s*0\s*;")


def _pure_virtual_span(text: str) -> tuple[int, int] | None:
    """Span of the first pure-virtual match in `text`, or None -- the old search's span.

    One monotone pass: `semi`/`brace` are the next terminators at or after the
    current position, advanced only forward, so the position of the next `;`
    is never rescanned from an earlier start.  (Re-finding the *absent*
    terminator from every `virtual` -- e.g. `find("{")` on a file with no `{`
    -- costs a full scan to EOF per occurrence and is quadratic; that was
    attempt 1's shape (b)/(c) regression.  Caching the EOF miss alone would
    fix those two, but the monotone advance makes the whole scan linear by
    construction.)  `word`/`paren` likewise only move forward.
    """
    pos = 0
    # Next `;` / `{` at or after pos (-1 == none left; once -1, stays -1).
    semi = text.find(";", pos)
    brace = text.find("{", pos)
    while True:
        word = _RE_VIRTUAL_WORD.search(text, pos)
        if word is None:
            return None
        # Advance both terminators to the first at/after word.start().  A
        # terminator already past the word stays; a -1 stays -1 (no terminator
        # left at/after any later position either), so the min-semantics below
        # (which segment, if any, this word ends) are unchanged.
        while semi != -1 and semi < word.start():
            semi = text.find(";", semi + 1)
        while brace != -1 and brace < word.start():
            brace = text.find("{", brace + 1)
        if semi == -1 and brace == -1:
            return None  # no terminator left: no later occurrence can match either
        if brace != -1 and (semi == -1 or brace < semi):
            pos = brace + 1  # this segment cannot match; a later one still may
            continue
        paren = text.find(")", word.start())
        while paren != -1 and paren < semi:
            tail = _RE_PURE_VIRTUAL_TAIL.match(text, paren + 1)
            if tail is not None and tail.end() == semi + 1:
                return (word.start(), semi + 1)
            paren = text.find(")", paren + 1)
        pos = semi + 1  # no `)` in this segment can match; skip past it


def _abstractness(masked_lines: list[str], language: str) -> tuple[int, int]:
    text = "\n".join(masked_lines)
    classes = len(_RE_TYPE_DECL.findall(text))
    abstract = len(_RE_ABSTRACT_DECL.findall(text))
    if language == "cpp" and _pure_virtual_span(text) is not None:
        abstract += 1
    return classes, min(abstract, classes)


def parse_brace(source: str, language: str) -> ParseResult:
    stripped = _strip(source, language)
    masked_lines, depth_at_line, comment_only, debt = (
        stripped.lines,
        stripped.depth_at_line,
        stripped.comment_only,
        stripped.debt,
    )

    lines = source.splitlines()
    comment_lines = len(comment_only)
    # A blank line *inside* a block comment is both blank and a comment line,
    # so it is counted once: ``blank`` excludes anything the stripper already
    # owns.  This is the stylesheet rule (`markup.py`); without it a blank
    # interior line would be subtracted twice and could drive ``logical``
    # negative on a comment-only file (#128).
    blank = sum(
        1
        for number, line in enumerate(lines, 1)
        if not line.strip() and number not in comment_only
    )
    logical = max(0, len(lines) - blank - comment_lines)

    floors: list[Floor] = []
    seen: set[tuple[str, int]] = set()
    candidates: list[tuple[int, Floor]] = []

    def depth_of(line_no: int) -> int:
        idx = min(line_no - 1, len(depth_at_line) - 1)
        return depth_at_line[idx] if idx >= 0 else 0

    def offer(line_no: int, name: str, kind: str) -> None:
        if (name, line_no) in seen:
            return
        seen.add((name, line_no))
        candidates.append(
            (depth_of(line_no), Floor(name=name, kind=kind, line=line_no, end_line=line_no, loc=1))
        )

    for idx, raw in enumerate(masked_lines, 1):
        if not raw.strip():
            continue

        match = _RE_FUNC.match(raw)
        if match and match.group(1) not in _CONTROL:
            offer(idx, match.group(1), "function")
            continue

        match = _RE_CLASS.match(raw)
        if match:
            offer(idx, match.group(1), "class")
            continue

        match = _RE_ASSIGN_FN.match(raw)
        if match:
            offer(idx, match.group(1), "function")
            continue

        if language in METHOD_FORM_LANGS:
            match = _RE_METHOD_FORM.match(raw)
            if match and match.group(1) not in _CONTROL and "=" not in raw.split("(", 1)[0]:
                offer(idx, match.group(1), "function")

    # Declarations are taken at the shallowest depth that has any, not strictly
    # at depth 0.  Wrapping everything in an IIFE -- `(function (global) { ... })`
    # -- is extremely common in browser JS, and a strict depth-0 rule reports
    # zero floors for a 1,384-line module.
    confidence = "medium"
    notes: list[str] = []
    if candidates:
        base = min(depth for depth, _ in candidates)

        def block_end(start_line: int) -> tuple[int, bool]:
            """Last line of the body (inclusive) and whether the walk stopped
            at the span cap instead of at EOF.

            Gives each function a real extent rather than a single line, so an
            interior can show the function body and not just its signature.
            The returned line is the last one the walk *read*, so a capped
            floor's `end_line` is a bound and its `truncated` flag says so.
            """
            limit = min(len(lines), start_line + FLOOR_SPAN_CAP)
            for line_no in range(start_line + 1, limit + 2):
                if depth_of(line_no) <= base:
                    # The body closed above: the floor ends on the line before
                    # the one that is back at base depth.
                    return min(line_no - 1, limit), False
            return limit, limit < len(lines)

        for depth, floor in candidates:
            if depth != base:
                continue
            floor.end_line, capped = block_end(floor.line)
            floor.truncated = capped
            floor.loc = max(1, floor.end_line - floor.line + 1)
            floor.complexity = _complexity_of_lines(masked_lines, floor.line, floor.end_line)
            floor.is_entrypoint = floor.name in ("main", "run")
            floors.append(floor)

        # One floor that ran past the cap says nothing about the other 199, so
        # the floor carries `truncated` and the file names the fraction.  Only a
        # file where *nothing* could be bounded has nothing to report.
        cut = sum(1 for floor in floors if floor.truncated)
        if cut:
            notes.append(
                f"{cut} of {len(floors)} floors hit FLOOR_SPAN_CAP "
                f"({FLOOR_SPAN_CAP} lines); their end_line is a bound, not a reading"
            )
            if cut == len(floors):
                confidence = "low"

    # A construct that ran off the end of the file masks everything after it, so
    # the floors above are the ones the parser could *see*, not the ones that are
    # there.  That is a fault in the reading, not in the file, and it is the one
    # case where a brace file's rating is "low" no matter how good the rest was.
    balanced = not stripped.unterminated
    if not balanced:
        notes.append(
            f"unterminated {stripped.unterminated}: everything after it is masked, "
            f"so the floors above are only what could be read"
        )
        confidence = "low"

    # Braces that do not balance are the file's own fault, and both directions
    # are reported the same way.  An extra `}` has no partner to close; a `{` that
    # never closed leaves the walk `final` levels deep at end of file.  Neither can
    # be absorbed into a floor plan -- `_strip` clamps depth, so the plan is still
    # reported whole, but the depths it rests on are not the file's -- so the file
    # says which way it is out, is rated low, and `balanced` is False.  `balanced`
    # used to mean only "no unterminated literal", so a file with a stray `}` read
    # as balanced and as `medium`, and no reader could tell the plan was a guess.
    if stripped.negative_depth:
        notes.append(
            f"unbalanced braces: {stripped.negative_depth} closing brace(s) with no "
            f"partner; depth is clamped, so every depth after it is approximate"
        )
        balanced = False
    if stripped.final:
        notes.append(
            f"unbalanced braces: {stripped.final} opening brace(s) never closed; "
            f"the file ends {stripped.final} level(s) deep"
        )
        balanced = False
    if not balanced:
        confidence = "low"

    class_count, abstract = _abstractness(masked_lines, language)
    is_js = language in ("javascript", "typescript")
    return ParseResult(
        language=language,
        logical_loc=logical,
        floors=floors,
        comment_lines=comment_lines,
        doc_lines=comment_lines,
        confidence=confidence,
        parse_error="; ".join(notes)[:200],
        balanced=balanced,
        imports=_relative_imports(source) if is_js else [],
        packages=_bare_packages(source) if is_js else [],
        debt_markers=debt,
        class_count=class_count,
        abstract_count=abstract,
    )
