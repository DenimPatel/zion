"""Brace-family scanner for js/ts/jsx/tsx/java/go/c/cpp/cs/rs/kt/swift/php/scala.

This is a **heuristic**.  It strips strings, comments and (in js/ts) regex
literals with a small state machine, tracks brace depth, and regex-matches
declarations at the shallowest depth that has any.  That is enough to count
floors and comment ratio honestly; it is not an AST and must not be trusted for
anything semantic.  Results carry ``confidence="medium"`` to say so out loud,
and ``"low"`` when a floor's extent could not be bounded (see FLOOR_SPAN_CAP).
"""

from __future__ import annotations

import re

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
_RE_METHOD_FORM = re.compile(
    r"^\s*(?:(?:public|private|protected|internal|static|final|virtual|override|"
    r"abstract|synchronized|native|unsafe|async|inline|constexpr|explicit|friend|"
    r"sealed|partial|extern|\s)+)"
    r"[A-Za-z_][\w:<>,\[\]\.\?\*\s&]*?\s+([A-Za-z_]\w*)\s*\("
)

METHOD_FORM_LANGS = {"java", "csharp", "cpp", "c", "dart", "groovy", "scala", "kt", "kotlin"}

# How far the search for a floor's closing brace may walk.  Normally it stops
# at the next line back at base depth, which costs one line per floor; when
# the braces never balance it would instead run to EOF and be paid again by the
# complexity pass, once per floor.  The ceiling makes that a constant per
# floor.  A body that hits it is reported truncated and the file drops to
# "low" confidence rather than claiming a span it did not read.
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


def _ends_expression(last_char: str, last_word: str) -> bool:
    """True when a `/` here is division rather than the start of a regex.

    Whitespace is not part of the answer, so the caller tracks the last
    non-space character.  An empty one (start of file) may be a regex.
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


def _strip(source: str, language: str) -> tuple[list[str], list[int], set[int], int]:
    """Return (masked lines, depth at start of each line, pure-comment lines,
    debt markers written inside comments).

    Strings, comments and js/ts regex literals are replaced by spaces while
    newlines are preserved, so offsets stay aligned with the original source
    and regex matching cannot see a declaration inside a literal.  Braces in a
    regex (`/[{}]/`, `s.replace(/{/g, "")`) must be masked too, or they move the
    depth and drop every declaration after them.
    """
    hash_comments = language in {"php", "perl", "shell", "ruby", "python", "r"}
    regex_langs = language in REGEX_LANGS
    out: list[str] = []
    depth_at_line: list[int] = []
    comment_only: set[int] = set()
    debt = 0

    depth = 0
    line = 1
    i = 0
    n = len(source)
    line_has_code = False
    line_has_comment = False
    depth_at_line.append(0)
    # The last piece of code seen, to tell a regex literal from a division.
    last_char = ""
    last_word = ""

    def newline() -> None:
        nonlocal line, line_has_code, line_has_comment
        out.append("\n")
        if line_has_comment and not line_has_code:
            comment_only.add(line)
        line += 1
        line_has_code = False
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
                    newline()
                i += 1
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
        if ch in STRING_QUOTES:
            quote = ch
            i += 1
            while i < n:
                cur = source[i]
                if cur == "\\":
                    i += 2
                    continue
                if cur == quote:
                    i += 1
                    break
                if cur == "\n":
                    # Unterminated string: stop at line end.
                    newline()
                    i += 1
                    if quote != "`":
                        break
                    continue
                i += 1
            line_has_code = True
            last_char = quote
            last_word = ""
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        if not ch.isspace():
            line_has_code = True
            if ch.isalnum() or ch in _WORD_CHARS:
                last_word += ch
            else:
                last_word = ""
            last_char = ch
        out.append(ch)
        i += 1

    return "".join(out).splitlines(), depth_at_line, comment_only, debt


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
    span = masked_lines[max(0, start - 1) : max(0, end - 1)]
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
# C++ pure virtual: `virtual void f() = 0;`
_RE_PURE_VIRTUAL = re.compile(r"\bvirtual\b[^;{]*\)\s*(?:const\s*)?=\s*0\s*;")


def _abstractness(masked_lines: list[str], language: str) -> tuple[int, int]:
    text = "\n".join(masked_lines)
    classes = len(_RE_TYPE_DECL.findall(text))
    abstract = len(_RE_ABSTRACT_DECL.findall(text))
    if language == "cpp" and _RE_PURE_VIRTUAL.search(text):
        abstract += 1
    return classes, min(abstract, classes)


def parse_brace(source: str, language: str) -> ParseResult:
    masked_lines, depth_at_line, comment_only, debt = _strip(source, language)

    lines = source.splitlines()
    blank = sum(1 for line in lines if not line.strip())
    comment_lines = len(comment_only)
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
    if candidates:
        base = min(depth for depth, _ in candidates)
        last_line = len(lines) + 1

        def block_end(start_line: int) -> tuple[int, bool]:
            """First line after `start_line` where the body has closed again,
            and whether the walk stopped at the span cap instead of at EOF.

            Gives each function a real extent rather than a single line, so an
            interior can show the function body and not just its signature.
            """
            limit = min(last_line, start_line + FLOOR_SPAN_CAP)
            for line_no in range(start_line + 1, limit + 1):
                if depth_of(line_no) <= base:
                    return line_no, False
            return limit, limit < last_line

        for depth, floor in candidates:
            if depth != base:
                continue
            floor.end_line, capped = block_end(floor.line)
            floor.loc = max(1, floor.end_line - floor.line)
            floor.complexity = _complexity_of_lines(masked_lines, floor.line, floor.end_line)
            floor.is_entrypoint = floor.name in ("main", "run")
            if capped:
                confidence = "low"
            floors.append(floor)

    class_count, abstract = _abstractness(masked_lines, language)
    is_js = language in ("javascript", "typescript")
    return ParseResult(
        language=language,
        logical_loc=logical,
        floors=floors,
        comment_lines=comment_lines,
        doc_lines=comment_lines,
        confidence=confidence,
        imports=_relative_imports(source) if is_js else [],
        packages=_bare_packages(source) if is_js else [],
        debt_markers=debt,
        class_count=class_count,
        abstract_count=abstract,
    )
