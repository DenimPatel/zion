"""Python parsing via the standard-library ``ast`` module.

Height comes from logical source lines, not bytes.  Logical means: the lines
that carry code -- a line with a trailing ``#`` comment still carries its code,
a comment-only line does not, and a docstring body does not (found with
``ast``, so a long help block does not inflate the building).  A ``#`` inside a
string is not a comment (found with ``tokenize``).  ``comment_lines`` and
``doc_lines`` still count every line a comment or docstring touches, so the
documentation ratio keeps its old meaning.

Floors are one per top-level function or class, with methods hanging off a class
as nested floors at ``depth=1``.

The one construct this interpreter may not be able to read is 3.10's ``match``
statement.  It costs the module its whole floor plan under the generic
fallback, and the fallback carries no imports, so the module also becomes an
import-graph leaf -- three wrong readings from one construct.  ``match``/``case``
are therefore re-read line-for-line as ``if``/``else`` when ``ast.parse``
refuses them, which preserves the floors, the line numbers and one decision
point per case arm, and the result says so (``confidence="medium"`` plus a
``parse_error`` naming the construct).  On 3.10+ the native nodes are counted
instead and nothing is re-read.
"""

from __future__ import annotations

import ast
import io
import re
import sys
import tokenize
import warnings

from . import DEBT_MARKER, Floor, ParseResult, _shorten


def _comments(source: str) -> tuple[set[int], int]:
    """Exact line numbers occupied by ``#`` comments, and the debt markers
    (TODO/FIXME/HACK/XXX) written inside them."""
    found: set[int] = set()
    debt = 0
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.COMMENT:
                found.add(tok.start[0])
                debt += len(DEBT_MARKER.findall(tok.string))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        # Broken file: fall back to a line-level heuristic.
        found.clear()
        debt = 0
        for i, line in enumerate(source.splitlines(), 1):
            if line.strip().startswith("#"):
                found.add(i)
                debt += len(DEBT_MARKER.findall(line))
    return found, debt


_TRIVIA_TOKENS = frozenset(
    {
        tokenize.COMMENT,
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.ENDMARKER,
    }
)


def _code_lines(source: str, doc_spans: tuple = ()) -> set[int] | None:
    """Line numbers carrying a real token, or ``None`` when tokenize refuses.

    A trailing comment (``x = 1  # note``) leaves code tokens on its line, so
    the line is code; only a line whose tokens are all trivia is not.  A
    multi-line string touches every line it spans, blanks included, which is
    what keeps a blank inside an ordinary (non-docstring) string literal
    counted once, as code.  A docstring's own ``STRING`` token is skipped:
    its interior lines then carry no mark at all, and its first/last lines
    count only when a real token shares them (``def f(): \"\"\"d\"\"\"``).
    """
    touched: set[int] = set()
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type in _TRIVIA_TOKENS:
                continue
            if tok.type == tokenize.STRING and doc_spans:
                if any(start <= tok.start and tok.end <= end for start, end in doc_spans):
                    continue
            for number in range(tok.start[0], tok.end[0] + 1):
                touched.add(number)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return None
    return touched


def _docstring_lines(tree: ast.AST) -> set[int]:
    """Line numbers covered by module, class and function docstrings."""
    covered: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = getattr(node, "body", None)
        if not body:
            continue
        first = body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            start = first.lineno
            end = getattr(first, "end_lineno", start) or start
            covered.update(range(start, end + 1))
    return covered


def _docstring_spans(tree: ast.AST) -> tuple:
    """``((start_row, start_col), (end_row, end_col))`` per docstring."""
    spans = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = getattr(node, "body", None)
        if not body:
            continue
        first = body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            value = first.value
            start = (value.lineno, value.col_offset)
            end_lineno = getattr(value, "end_lineno", value.lineno) or value.lineno
            end = (end_lineno, getattr(value, "end_col_offset", value.col_offset) or 0)
            spans.append((start, end))
    return tuple(spans)


def _floor_from(node: ast.AST, kind: str, depth: int, docstring: str) -> Floor:
    start = getattr(node, "lineno", 0) or 0
    end = getattr(node, "end_lineno", start) or start
    return Floor(
        name=getattr(node, "name", "<anonymous>"),
        kind=kind,
        doc=_shorten(docstring),
        line=start,
        # ast's `end_lineno` is already the last line of the node, which is
        # exactly `Floor`'s convention; `loc` is that span's length.
        end_line=end,
        loc=max(1, end - start + 1),
        depth=depth,
    )


def _imports_from(tree: ast.AST, alts: dict | None = None) -> list[str]:
    """Raw import specifiers, resolved to repo paths later (metrics.py).

    ``alts``, when given, is filled with the *other* reading of each
    ``from ... import name`` specifier: `from pkg import utils` may mean the
    submodule ``pkg.utils`` or the name ``utils`` inside ``pkg/__init__.py``,
    and only the resolver can say which.  ``imports`` keeps the longer form.

    ``import a.b.c`` yields ``"a.b.c"``. ``from a.b import c`` yields
    ``"a.b.c"`` -- the module the name most likely came from, not the name
    itself, since a symbol inside a module does not change which *file* the
    import points at.  A relative ``from . import x`` / ``from ..pkg import y``
    yields the literal leading dots plus whatever module followed them
    (``"."``, ``"..pkg"``), which metrics.py resolves against the importing
    file's own package directory.
    """
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            dots = "." * node.level
            module = node.module or ""
            if not dots and not module:
                continue
            # `from pkg import utils` is ambiguous between "the submodule
            # pkg.utils" and "the name utils inside pkg/__init__.py" without
            # deeper resolution than this parser does.  The longer form goes
            # into `imports` (the more common submodule case) and the package
            # itself into `alts`, so the resolver can fall back to it without
            # re-parsing the file.  A dot separator is only inserted between two
            # non-empty parts, so `from . import x` (dots=".", module="")
            # yields ".x", not "..x".
            names = [alias.name for alias in node.names if alias.name != "*"]
            if names:
                for name in names:
                    spec = f"{dots}{module}.{name}" if module else f"{dots}{name}"
                    imports.append(spec)
                    if alts is not None and spec not in alts:
                        alts[spec] = f"{dots}{module}"
            else:
                imports.append(f"{dots}{module}")
    return imports


_COMPLEXITY_NODES = (
    ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try,
    ast.BoolOp, ast.comprehension, ast.With, ast.AsyncWith,
)
# `match`/`case` is 3.10 syntax, and this analyzer runs on 3.9 where neither node
# class exists -- naming `ast.Match` unguarded is an AttributeError at *import*
# time, which would take the whole analyzer with it rather than one file's
# floor plan.  So both are looked up rather than referenced, and both count one
# decision point each, which is exactly what `_match_fallback` below produces
# when it re-reads the same construct as `if`/`else` on a 3.9 interpreter.
_MATCH_NODES = tuple(
    node
    for node in (getattr(ast, "Match", None), getattr(ast, "match_case", None))
    if node is not None
)
_COMPLEXITY_NODES = _COMPLEXITY_NODES + _MATCH_NODES


def _complexity_of(node: ast.AST) -> int:
    """Decision points inside one floor's own node -- not the whole file.

    A plain count of branch/loop/exception-handler/boolean-combination nodes.
    Not McCabe-exact (no +1 baseline), but monotonic in the right direction:
    more branches, higher number.  A `match` statement is one decision point
    and each `case` arm is one more.
    """
    return sum(1 for child in ast.walk(node) if isinstance(child, _COMPLEXITY_NODES))


# --------------------------------------------------------------------------
# `match` on an interpreter that cannot parse it
# --------------------------------------------------------------------------
#
# `ast.parse` on 3.9 raises SyntaxError for a `match` statement, and the
# generic fallback has no `imports` and no floors -- so the module becomes an
# import-graph leaf, an orphan candidate and a pass-through module all at once,
# with `confidence="low"` and no note saying why.  The fix is not to swallow
# the error but to read the construct: both heads are single lines that open a
# block, so replacing each with `if True:` keeps the line count, the line
# numbers and the nesting, and the file parses.  One decision point per `case`
# arm comes out of the rewrite, which is what `ast.match_case` would have
# contributed on 3.10.

_MATCH_HEAD = re.compile(r"^\s*match\s+\S.*:\s*(?:#.*)?$")
_CASE_HEAD = re.compile(r"^\s*case\s+\S.*:\s*(?:#.*)?$")


def _spanning_string_lines(source: str) -> set[int]:
    """Lines that sit inside a multi-line string literal.

    A module docstring that documents a `match` statement must not be
    rewritten out from under itself, so those lines are left alone.
    """
    inside: set[int] = set()
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.STRING and tok.end[0] > tok.start[0]:
                inside.update(range(tok.start[0], tok.end[0] + 1))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        # A file that cannot even be tokenized gets the crude reading below.
        return _crude_string_lines(source)
    return inside


def _crude_string_lines(source: str) -> set[int]:
    """Triple-quote-toggled line numbers, for a file ``tokenize`` cannot read."""
    inside: set[int] = set()
    open_quote = ""
    for number, line in enumerate(source.splitlines(), 1):
        if open_quote:
            inside.add(number)
            if open_quote in line:
                open_quote = ""
            continue
        for quote in ('"""', "'''"):
            if quote in line:
                inside.add(number)
                if line.count(quote) % 2:
                    open_quote = quote
                break
    return inside


def _match_fallback(source: str) -> tuple[str, int] | None:
    """Re-read a 3.10 `match` statement as `if`/`else`, or say there is none.

    Returns ``(rewritten source, case count)`` only when the rewrite actually
    parses -- a subject or pattern split across lines is not something a
    line-for-line substitution can fix, and a guess that does not parse would
    be worse than the honest failure the caller already has.
    """
    inside = _spanning_string_lines(source)
    cases = 0
    rewritten = []
    for number, line in enumerate(source.splitlines(), 1):
        if number in inside:
            rewritten.append(line)
            continue
        if _MATCH_HEAD.match(line) or _CASE_HEAD.match(line):
            if _CASE_HEAD.match(line):
                cases += 1
            rewritten.append(line[: len(line) - len(line.lstrip())] + "if True:")
            continue
        rewritten.append(line)
    if not cases:
        return None
    text = "\n".join(rewritten) + ("\n" if source.endswith("\n") else "")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            ast.parse(text)
    except SyntaxError:
        return None
    return text, cases


def _entrypoint_names(tree: ast.AST) -> set[str]:
    """Names of functions the front door actually calls.

    A function literally named `main` is one entrypoint; the other is
    whatever a top-level `if __name__ == "__main__":` guard calls, which is
    often something else (`run`, `cli`, `app.main`). Best-effort: only bare
    ``name()`` calls are recognised, not ``module.name()``.
    """
    names = {"main"}
    for node in getattr(tree, "body", []):
        if not isinstance(node, ast.If):
            continue
        test = node.test
        if not (
            isinstance(test, ast.Compare)
            and isinstance(test.left, ast.Name)
            and test.left.id == "__name__"
            and any(isinstance(c, ast.Constant) and c.value == "__main__" for c in test.comparators)
        ):
            continue
        for child in ast.walk(node):
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name):
                names.add(child.func.id)
    return names


# Base classes and metaclasses that make a class abstract: an interface to be
# implemented rather than code to be run.
_ABSTRACT_BASES = {"ABC", "ABCMeta", "Protocol"}


def _name_of(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):  # Protocol[T], Generic[T]
        return _name_of(node.value)
    return ""


def _abstractness(tree: ast.AST) -> tuple[int, int]:
    """(classes, abstract classes) anywhere in the module.

    Abstract means declared so: an ``ABC``/``Protocol`` base, an ``ABCMeta``
    metaclass, or at least one ``@abstractmethod``. Exact, since it is read
    off the AST rather than guessed from names.
    """
    classes = 0
    abstract = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        classes += 1
        bases = {_name_of(b) for b in node.bases}
        meta = {_name_of(k.value) for k in node.keywords if k.arg == "metaclass"}
        decorated = any(
            _name_of(d) in ("abstractmethod", "abstractproperty")
            for child in node.body
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
            for d in child.decorator_list
        )
        if bases & _ABSTRACT_BASES or meta & _ABSTRACT_BASES or decorated:
            abstract += 1
    return classes, abstract


def _parse_tree(source: str) -> ast.AST:
    # Compiling someone else's code surfaces their SyntaxWarnings (e.g. an
    # invalid escape like '\\ ' on 3.12+); they say nothing about the city.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return ast.parse(source)


def parse_python(source: str) -> ParseResult:
    note = ""
    try:
        tree = _parse_tree(source)
    except SyntaxError:
        # A 3.10 `match` statement is a SyntaxError on 3.9, and the generic
        # fallback that catches it has no floors and no imports.  Re-read it
        # rather than lose the whole plan, and say out loud that the reading is
        # a re-reading -- a degraded parse must never claim `high`.
        rewritten = _match_fallback(source)
        if rewritten is None:
            raise
        text, cases = rewritten
        tree = _parse_tree(text)
        note = (
            f"3.10 match statement on a {sys.version_info.major}.{sys.version_info.minor} "
            f"interpreter: {cases} case arm(s) re-read as if/else branches"
        )

    comments, debt = _comments(source)
    docstrings = _docstring_lines(tree)
    total = len(source.splitlines())

    # Height is the lines that carry code.  Subtracting comment and docstring
    # line *sets* from the total loses a line that carries both code and a
    # trailing comment, and double-subtracts a blank inside a docstring (it is
    # already a blank line), so count the survivors directly: a line is code
    # iff tokenize puts a real token on it, with docstring string tokens
    # excluded, so a docstring-only line carries no mark and a shared line
    # (``def f(): \"\"\"d\"\"\"``, code after ``;``) keeps counting through its
    # other tokens.  ``comment_lines``/``doc_lines`` keep their old meaning --
    # every line a comment or docstring touches -- so the documentation ratio
    # does not move with this fix.
    code = _code_lines(source, _docstring_spans(tree))
    if code is None:
        # Untokenizable source.  ``parse_python`` only reaches the counting
        # below with a tree it built -- the original source, or the
        # line-for-line ``match`` re-read, which tokenizes by construction --
        # so this is a defensive path, not a measured one.  Count a line as
        # code when text precedes its first ``#`` (a trailing comment keeps
        # its line, a comment-only line does not), and drop docstring lines
        # that carry nothing but the docstring opener.
        lines = source.splitlines()
        logical = 0
        for number, line in enumerate(lines, 1):
            if not line.strip():
                continue
            if number in comments and not line.partition("#")[0].strip():
                continue
            if number in docstrings and line.strip().startswith(('"""', "'''")):
                continue
            logical += 1
    else:
        logical = len(code)

    entrypoints = _entrypoint_names(tree)
    floors: list[Floor] = []
    alts: dict[str, str] = {}
    imports = _imports_from(tree, alts)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            floor = _floor_from(node, "function", 0, ast.get_docstring(node) or "")
            floor.complexity = _complexity_of(node)
            floor.is_entrypoint = node.name in entrypoints
            floors.append(floor)
        elif isinstance(node, ast.ClassDef):
            floor = _floor_from(node, "class", 0, ast.get_docstring(node) or "")
            floor.complexity = _complexity_of(node)
            floors.append(floor)
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    method = _floor_from(child, "method", 1, ast.get_docstring(child) or "")
                    method.complexity = _complexity_of(child)
                    floors.append(method)

    class_count, abstract = _abstractness(tree)
    return ParseResult(
        language="python",
        logical_loc=logical,
        floors=floors,
        comment_lines=len(comments),
        doc_lines=len(comments | docstrings),
        # A re-read floor plan is a real one, but it is not the interpreter's
        # own reading of the module, so it says "medium" and names the reason.
        confidence="medium" if note else "high",
        parse_error=note,
        imports=imports,
        import_alts=alts,
        debt_markers=debt,
        class_count=class_count,
        abstract_count=abstract,
    )
