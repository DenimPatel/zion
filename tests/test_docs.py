"""Documentation tests: the repository's own Markdown must survive a renderer,
and its numbers must be the tree's numbers.

The reader that matters here is not the analyzer but GitHub: a fence that is
never closed turns every heading and table below it into monospace text, and
nothing in the tree notices. ``README.md`` shipped one such fence at line 40 for
long enough to hide three of its own headings and its 52-row legend table
(IMP-091), so the shape is pinned here rather than re-checked by eye.

The fence rule is ``parse/markup.py``'s, not CommonMark's: a closing run must
be the same character as the opener, at least as long, and carry nothing after
it, so a ``json`` info string on a run cannot close the fence above it and a
three-backtick run inside a four-backtick block is content.

The second half is the other way round. The README states prerequisites (IMP-092)
and the ``selftest --check`` gate holds the viewer's self-test figures to the
tree, but a prerequisite is only worth stating if it is true, and every figure in
a document rots on its own. So the Python floor, the subcommand list, the paths,
the CI pin and the suite size are all *derived* here -- from the runtime sources,
the argument parser, the tree and the workflow -- and the prose is checked against
the derivation rather than against a second typed copy of it.

Both halves have a stated edge. The floor derivation is a hand-kept table of
post-3.9 names rather than a proof; ``_derived_floor`` says exactly what it does
and does not establish, because the README quotes its answer. And these tests
cover derived *facts*, not English: deleting the ``-o`` caveat or the whole
"writes nothing into the repository" guarantee from the README leaves them green,
and closing that is IMP-146's job. What could be derived, is derived -- including
the one claim that had to be false to begin with, where a subcommand the parser
gives no ``repo`` positional was described as taking a repository path, and the
one that promised a browser ``serve`` does not open unless it is told to (IMP-093).

``QuickstartTests`` is the same rule applied to the front page's first-run route
(IMP-094), and it is the one place where *order* is asserted as a design
decision rather than derived: which command comes first, and that the one that
reaches a city comes last, are choices a reader is being sold. Everything the
steps name is derived instead -- every command goes to ``zion.build_parser()``,
the first step is checked for the absence of an ``--output`` the parser gives it,
and the viewer keys the last step names are read out of ``main.js``'s own switch
and have to be bound the way the step says. That is how the quickstart inherits
the correction FEATURES.md got wrong on the way in: the acceptance criteria asked
for "City Guide via ``C``", and ``case 'KeyC'`` opens City Hall.
"""

from __future__ import annotations

import ast
import contextlib
import glob
import importlib.util
import io
import os
import re
import sys
import unittest

from support import ROOT

DOC_FILES = ("README.md", "CLAUDE.md")

FENCE = re.compile(r"^(\s{0,3})(`{3,}|~{3,})(.*)$")
ATX = re.compile(r"^(#{1,6})\s")


def _fence_spans(lines):
    """``(open, close)`` 1-based line pairs, plus the opener left unclosed."""
    spans = []
    char = ""
    length = 0
    start = 0
    for number, raw in enumerate(lines, 1):
        match = FENCE.match(raw)
        if not match:
            continue
        run, rest = match.group(2), match.group(3).strip()
        if not start:
            start, char, length = number, run[0], len(run)
        elif run[0] == char and len(run) >= length and not rest:
            spans.append((start, number))
            start = 0
    return spans, start


def _headings_inside(lines):
    """Headings a renderer would paint as code, at ``##`` and deeper."""
    spans, _ = _fence_spans(lines)
    inside = []
    for open_line, close_line in spans:
        for number in range(open_line + 1, close_line):
            if ATX.match(lines[number - 1]) and len(ATX.match(lines[number - 1]).group(1)) >= 2:
                inside.append((number, lines[number - 1].strip()))
    return inside


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        return fh.read()


def _lines(name):
    return _read(name).split("\n")


def _section(name, heading):
    """One ``##`` section as text, heading included, next heading excluded.

    Fence state decides where a section ends, so a ``## `` line inside a code
    block cannot truncate the one above it and make a claim look absent.
    """
    lines = _lines(name)
    spans, _ = _fence_spans(lines)
    fenced = set()
    for open_line, close_line in spans:
        fenced.update(range(open_line, close_line + 1))
    start = next((n for n, raw in enumerate(lines) if n + 1 not in fenced and raw.startswith(heading)), None)
    if start is None:
        raise AssertionError("%s has no %r section" % (name, heading))
    for number in range(start + 1, len(lines)):
        raw = lines[number]
        if number + 1 in fenced:
            continue
        match = ATX.match(raw)
        if match and len(match.group(1)) == 2:
            return "\n".join(lines[start:number])
    return "\n".join(lines[start:])


def _runtime_sources():
    """The runtime tree the floor and the stdlib gate read: ``zion.py`` and every
    module under ``analyzer/``.

    Not every module a newcomer reaches.  ``zion.py:448`` imports ``bench``
    lazily for the ``bench`` subcommand, so ``bench/generate_repo.py`` is runtime
    code this does not read; nothing under ``bench/`` has used a post-3.9
    feature, and the README's claims are about ``zion.py`` and ``analyzer/``, so
    the gap is stated here rather than papered over.
    """
    found = [os.path.join(ROOT, "zion.py")]
    analyzer = os.path.join(ROOT, "analyzer")
    for base, directories, files in os.walk(analyzer):
        directories[:] = sorted(d for d in directories if d != "__pycache__")
        found += [os.path.join(base, name) for name in sorted(files) if name.endswith(".py")]
    return sorted(found)


def _parents(tree):
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def _imported_modules(node):
    """Top-level module names an import statement pulls in.

    A symbol is not a module: ``from dataclasses import dataclass`` needs
    ``dataclasses``, which is standard library, and not a package called
    ``dataclass``.
    """
    if isinstance(node, ast.Import):
        return [alias.name.split(".")[0] for alias in node.names]
    if isinstance(node, ast.ImportFrom) and node.module and not node.level:
        return [node.module.split(".")[0]]
    return []


def _imported_symbols(node):
    """Names an import statement binds, some of which are stdlib names."""
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return [alias.name.split(".")[0] for alias in node.names]
    return []


# A handler that survives the name not existing at all.
CATCHES_ABSENCE = {"ImportError", "ModuleNotFoundError", "AttributeError", "Exception", "BaseException"}

# Standard-library names that arrived after the floor, and so raise it unless the
# code asks for them behind a fallback.  Adding an entry here cannot lower the
# derivation; it can only make a future use of that name visible.
LATE_STDLIB = {
    "anext": (3, 10),
    "aiter": (3, 10),
    "bit_count": (3, 10),
    "pairwise": (3, 10),
    "ExceptionGroup": (3, 11),
    "LiteralString": (3, 11),
    "NotRequired": (3, 11),
    "Required": (3, 11),
    "Self": (3, 11),
    "StrEnum": (3, 11),
    "TaskGroup": (3, 11),
    "UTC": (3, 11),
    "assert_never": (3, 11),
    "file_digest": (3, 11),
    "tomllib": (3, 11),
    "batched": (3, 12),
}

# The oldest interpreter the suite is run on, and the only number in this module
# that is not derived.  It is the *starting point*: the derivation can raise it.
BASELINE_FLOOR = (3, 9)


def _catches_absence(node, parents):
    """Is ``node`` inside a ``try`` that keeps going when the name is missing?"""
    while node in parents:
        node = parents[node]
        if isinstance(node, ast.Try):
            for handler in node.handlers:
                if handler.type is None:
                    return True
                caught = {handler.type.id} if isinstance(handler.type, ast.Name) else set()
                caught |= {getattr(handler.type, "attr", "")}
                if caught & CATCHES_ABSENCE:
                    return True
    return False


def _name_uses(tree):
    """``(name, line)`` for every module name, attribute and loaded name."""
    bound = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            bound.add(node.id)
        elif isinstance(node, ast.arg):
            bound.add(node.arg)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
    uses = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            uses.append((node.attr, node.lineno))
        elif isinstance(node, ast.Name) and node.id not in bound:
            uses.append((node.id, node.lineno))
        else:
            for name in _imported_modules(node) + _imported_symbols(node):
                uses.append((name, node.lineno))
    return uses


def _derived_floor():
    """``(floor, offenders)`` -- the Python version the runtime tree needs.

    A name from ``LATE_STDLIB`` counts only where it is *not* asked for behind a
    fallback: an import inside a ``try`` that catches its absence, or an
    attribute chosen by ``hasattr``.  Those two are the shapes the tree already
    uses for ``tomllib`` and ``int.bit_count``.

    What that proves, and what it does not, since the README quotes the result.
    It cannot *understate* the floor: every unguarded name in ``LATE_STDLIB``
    raises it, and ``ast.parse`` by the running interpreter makes a post-3.9
    *syntax* form fatal at parse time regardless of the table.  It cannot be
    trusted to *overstate* it, for two reasons a reviewer demonstrated against
    this code.  ``LATE_STDLIB`` is a hand-kept list of post-3.9 names, so a later
    arrival outside it -- ``typing.override``, ``Path.walk``, ``enum.member`` --
    passes unflagged.  And ``guarded`` is per module rather than per use: one
    guarded import exempts every later use of that name in the same file, and the
    ``hasattr`` exemption is a substring test on the source line, not a dominance
    check.  Keying ``guarded`` by line instead was tried and rejected: it flags
    ``analyzer/deps.py``'s ``tomllib.loads``, which *is* semantically behind that
    module's guard, so closing the hole properly needs flow analysis.  This is
    why the README calls 3.9 a supported floor and not a proven minimum, and why
    the 3.9.6 run of the suite, not this function, is the real evidence.
    """
    floor = BASELINE_FLOOR
    offenders = []
    for path in _runtime_sources():
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        tree = ast.parse(source, path)
        parents = _parents(tree)
        source_lines = source.split("\n")
        guarded = set()
        for node in ast.walk(tree):
            names = _imported_modules(node) + _imported_symbols(node)
            if any(name in LATE_STDLIB for name in names) and _catches_absence(node, parents):
                guarded.update(names)
            if isinstance(node, ast.Call):
                for keyword in node.keywords:
                    if keyword.arg == "slots" and getattr(keyword.value, "value", None) is True:
                        offenders.append(
                            "%s:%d: a call with slots=True needs Python 3.10"
                            % (os.path.relpath(path, ROOT), node.lineno)
                        )
                        floor = max(floor, (3, 10))
        for name, number in _name_uses(tree):
            if name not in LATE_STDLIB or name in guarded:
                continue
            if "hasattr(" in source_lines[number - 1]:
                guarded.add(name)
                continue
            version = LATE_STDLIB[name]
            offenders.append(
                "%s:%d: %s needs Python %d.%d and is not behind a fallback"
                % (os.path.relpath(path, ROOT), number, name, version[0], version[1])
            )
            floor = max(floor, version)
    return floor, offenders


def _stdlib_root():
    return os.path.dirname(os.path.abspath(os.__file__))


def _is_stdlib(name):
    """True when the name resolves inside the interpreter's own library."""
    if name == "__future__" or name in sys.builtin_module_names:
        return True
    # `sys.stdlib_module_names` (3.10+) is authoritative for frozen/builtin
    # top-level modules, which report origin "frozen"/"built-in" and carry no
    # path under the stdlib root; the path test below covers the rest.
    if name in getattr(sys, "stdlib_module_names", ()):
        return True
    try:
        spec = importlib.util.find_spec(name)
    except (ImportError, ValueError):
        return False
    if spec is None or spec.origin in (None, "built-in", "frozen"):
        return False
    root = _stdlib_root()
    try:
        return os.path.commonpath([os.path.abspath(spec.origin), root]) == root
    except ValueError:  # pragma: no cover - different drives, Windows only
        return False


def _suite_size():
    """``(tests, modules)`` as ``unittest discover`` would collect them.

    Counted from the syntax tree rather than by running the suite, so the check
    costs nothing and cannot be perturbed by the ports the suite binds.  Only
    methods on a class are counted, which is exactly what discovery collects.
    """
    paths = sorted(glob.glob(os.path.join(ROOT, "tests", "test_*.py")))
    total = 0
    for path in paths:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), path)
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                total += sum(
                    1
                    for member in node.body
                    if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and member.name.startswith("test")
                )
    return total, len(paths)


def _subcommands():
    """The subcommands ``zion.py --help`` prints, read off the parser itself."""
    import zion

    parser = zion.build_parser()
    usage = parser.format_usage()
    listed = re.search(r"\{([^}]*)\}", usage)
    if listed is None:
        raise AssertionError("no subcommands in %r" % usage)
    return {name.strip() for name in listed.group(1).split(",") if name.strip()}


def _subcommands_taking_a_repo():
    """The subcommands whose parser accepts a positional repository path.

    Asked the way the sentence at ``README.md`` is asked, because that sentence
    was wrong for exactly this reason: ``build REPO`` parses, ``bench REPO`` does
    not (its positional is an ``action`` drawn from a fixed set of choices) and
    ``selftest`` has no positional at all.  argparse's own rejection is the
    discriminator, so this re-implements none of the parser's grammar.
    """
    import zion

    parser = zion.build_parser()
    probe = "zion-doc-probe"
    takes = set()
    for name in sorted(_subcommands()):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                parsed = parser.parse_args([name, probe])
            except SystemExit:  # argparse already wrote the usage to the buffer
                continue
        if getattr(parsed, "repo", None) == probe:
            takes.add(name)
    return takes


def _code_spans(text):
    return set(re.findall(r"`([^`\n]+)`", text))


# A documented command, not prose about one: the word after `zion.py` has to be an
# invocation, so the block's indentation, a quickstart's `1.` numbering and a `$`
# prompt are all allowed and a sentence that merely mentions `serve` is not.
SERVE_INVOCATION = re.compile(r"python3\s+zion\.py\s+serve(?=[\s`]|$)")

# What a trailing comment claims when it says the command opens one.
CLAIMS_A_BROWSER = re.compile(r"open(?:s|ed|ing)?\s+(?:a|the|your)\s+browser", re.IGNORECASE)

# The flag as the parser names it.  It is checked against the parser below rather
# than trusted, so renaming it cannot silently desynchronise the documents from it;
# this is the name the documents are expected to use.
BROWSER_FLAG = "--open"


def _serve_invocations(text):
    """``(command, comment)`` for every documented ``zion.py serve`` invocation.

    The command is the invocation through the first ``#``; the comment is the rest
    of the line.  A ``#`` inside a path would be misread, but no documented command
    here carries one, and parsing shell properly is not what this is for.
    """
    found = []
    for line in text.split("\n"):
        match = SERVE_INVOCATION.search(line)
        if match is None:
            continue
        command, _, comment = line[match.start():].partition("#")
        found.append((command.strip(), comment.strip()))
    return found


def _fenced_lines(name):
    """1-based line numbers of *name* that sit inside a code block."""
    lines = _lines(name)
    spans, _ = _fence_spans(lines)
    inside = set()
    for open_line, close_line in spans:
        inside.update(range(open_line, close_line + 1))
    return inside


PREREQUISITES = "## Install and requirements"
WORKFLOW = os.path.join(".github", "workflows", "pages-vllm.yml")


class MarkdownFenceTests(unittest.TestCase):
    def test_every_root_document_balances_its_fences(self):
        for name in DOC_FILES:
            with self.subTest(document=name):
                path = os.path.join(ROOT, name)
                with open(path, encoding="utf-8") as fh:
                    lines = fh.read().split("\n")
                markers = [n for n, raw in enumerate(lines, 1) if FENCE.match(raw)]
                self.assertEqual(
                    len(markers) % 2, 0, "%s has an odd number of fence lines: %s" % (name, markers)
                )
                _, unclosed = _fence_spans(lines)
                self.assertEqual(unclosed, 0, "%s never closes the fence opened at line %d" % (name, unclosed))

    def test_no_section_heading_sits_inside_a_code_block(self):
        for name in DOC_FILES:
            with self.subTest(document=name):
                path = os.path.join(ROOT, name)
                with open(path, encoding="utf-8") as fh:
                    lines = fh.read().split("\n")
                self.assertEqual(_headings_inside(lines), [], "%s hides headings in a code block" % name)

    def test_the_readme_legend_table_renders_as_a_table(self):
        """The regression itself: the 52-row table was inside the stray fence."""
        path = os.path.join(ROOT, "README.md")
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().split("\n")
        spans, _ = _fence_spans(lines)
        legend = next(n for n, raw in enumerate(lines, 1) if raw.startswith("## The legend"))
        for open_line, close_line in spans:
            self.assertFalse(
                open_line < legend < close_line,
                "## The legend (line %d) is inside the code block opened at line %d"
                % (legend, open_line),
            )
        header = legend + 4
        self.assertTrue(lines[header - 1].startswith("| Repo signal"), lines[header - 1])
        self.assertTrue(lines[header].startswith("|---"), lines[header])


class FenceExampleFiguresTests(unittest.TestCase):
    """CLAUDE.md's fence-recovery worked example, held to the README (#152).

    The behaviour half of that bullet -- one opener abandoned, the
    ``MAX_RECOVERY_BYTES`` cut, the disclosed fault -- is pinned as behaviour
    by ``FenceAccountingTests`` in test_parsers.py and is not re-asserted
    here.  What rotted was the worked example's tail: "the fence-balanced
    file measures 21 floors, 1,180 documentation lines" kept describing a
    README that had since grown.  So the quoted pair is derived from the
    reader the example itself describes -- ``parse_markdown`` over
    ``README.md`` -- and the prose must name that derivation beside the
    numbers, so the fix when this fails is to re-run it, not to guess.  The
    other number the same bullet quotes is a constant, not a measurement,
    and its value is held to the code it names.
    """

    CLAIM = re.compile(r"measures (\d+) floors, ([\d,]+) documentation lines")

    def test_the_fence_example_figures_are_the_readmes(self):
        from analyzer.parse.markup import MAX_RECOVERY_BYTES, parse_markdown

        readme = parse_markdown(_read("README.md"))
        derived = (len(readme.floors), readme.doc_lines)
        text = _read("CLAUDE.md")
        claims = list(self.CLAIM.finditer(text))
        self.assertTrue(
            claims,
            "CLAUDE.md's fence example no longer states floors/doc-lines this test can check",
        )
        for claim in claims:
            stated_floors, stated_doc_lines = claim.groups()
            self.assertEqual(
                (int(stated_floors), int(stated_doc_lines.replace(",", ""))),
                derived,
                "CLAUDE.md's fence example says %s floors, %s documentation lines where "
                "parse_markdown(README.md) measures %d floors, %d doc lines -- re-measure "
                "with parse_markdown on README.md and update the example"
                % (stated_floors, stated_doc_lines, derived[0], derived[1]),
            )
            self.assertIn(
                "parse_markdown",
                text[claim.end():claim.end() + 400],
                "CLAUDE.md quotes %s documentation lines without naming the parse_markdown "
                "derivation beside the numbers" % stated_doc_lines,
            )
        stated_cut = re.search(r"MAX_RECOVERY_BYTES` \(([\d,]+)", text)
        self.assertIsNotNone(
            stated_cut, "CLAUDE.md no longer quotes the MAX_RECOVERY_BYTES cut this test can check"
        )
        self.assertEqual(
            int(stated_cut.group(1).replace(",", "")),
            MAX_RECOVERY_BYTES,
            "CLAUDE.md quotes a MAX_RECOVERY_BYTES cut of %s where markup.py holds %d"
            % (stated_cut.group(1), MAX_RECOVERY_BYTES),
        )


class PrerequisitesTests(unittest.TestCase):
    """The README's requirements section, held to what the tree actually is.

    A prerequisite nobody checks is a rumour. Every claim the section makes is
    either read off the code here (the floor, the subcommands, the paths, the CI
    pin) or is a fact about the tree's shape (no packaging file to install from,
    no third-party runtime import).
    """

    def section(self):
        return _section("README.md", PREREQUISITES)

    def test_the_section_states_the_floor_and_how_to_check_it(self):
        section = self.section()
        self.assertRegex(section, r"Python \d+\.\d+ or newer")
        for command in ("python3 --version", "git --version", "git clone"):
            self.assertIn(command, section, "%s is not in the requirements section" % command)

    def test_the_stated_floor_is_the_one_the_runtime_tree_needs(self):
        stated = re.search(r"Python (\d+)\.(\d+) or newer", self.section())
        self.assertIsNotNone(stated, "the requirements section states no Python floor")
        floor, offenders = _derived_floor()
        self.assertEqual(offenders, [], "the floor is stale, or these uses need a fallback:\n%s" % "\n".join(offenders))
        self.assertEqual(
            (int(stated.group(1)), int(stated.group(2))),
            floor,
            "README says Python %s.%s; zion.py and analyzer/ need %d.%d"
            % (stated.group(1), stated.group(2), floor[0], floor[1]),
        )

    def test_the_runtime_tree_needs_nothing_installed(self):
        """Stdlib, this repository, or an optional import behind a fallback."""
        for path in _runtime_sources():
            with self.subTest(source=os.path.relpath(path, ROOT)):
                with open(path, encoding="utf-8") as fh:
                    tree = ast.parse(fh.read(), path)
                parents = _parents(tree)
                wanted = set()
                for node in ast.walk(tree):
                    for name in _imported_modules(node):
                        if _is_stdlib(name) or os.path.exists(os.path.join(ROOT, name)):
                            continue
                        if _catches_absence(node, parents):
                            continue
                        wanted.add(name)
                self.assertEqual(
                    wanted,
                    set(),
                    "%s imports %s, which is neither standard library nor this repository"
                    % (os.path.relpath(path, ROOT), ", ".join(sorted(wanted))),
                )

    def test_there_is_no_packaging_file_to_install_from(self):
        for name in ("requirements.txt", "pyproject.toml", "setup.py", "package.json"):
            self.assertFalse(
                os.path.exists(os.path.join(ROOT, name)),
                "%s exists, so the README's 'nothing to install' is wrong" % name,
            )

    def test_the_section_names_every_subcommand_that_exists(self):
        real = _subcommands()
        named = _code_spans(self.section()) & real
        self.assertEqual(
            named,
            real,
            "the requirements section names %s of the %d subcommands: %s"
            % (len(named), len(real), ", ".join(sorted(real - named)) or "none"),
        )

    def test_only_the_subcommands_that_take_one_are_described_as_taking_a_repo(self):
        """The sentence that was wrong: `bench` and `selftest` take no path.

        Derived from the parser, not matched against the English, so it fails both
        ways -- naming a path for a subcommand that has none, and omitting a
        subcommand that has one.
        """
        takes = _subcommands_taking_a_repo()
        self.assertTrue(takes, "no subcommand takes a repository path, so the parser changed")
        claims = set()
        for sentence in re.split(r"(?<=[.;])\s", self.section()):
            if not re.search(r"path of a repository|repository path|repository to read", sentence):
                continue
            claims |= _code_spans(sentence) & _subcommands()
        self.assertEqual(
            claims,
            takes,
            "the requirements section describes these subcommands as taking a repository "
            "path: %s; the parser gives a `repo` positional to: %s"
            % (", ".join(sorted(claims)) or "none", ", ".join(sorted(takes))),
        )

    def test_every_path_the_section_names_exists(self):
        section = self.section()
        checked = 0
        for match in re.finditer(r"`([^`\n]+)`", section):
            span = match.group(1)
            if not span.endswith(("/", ".py", ".toml", ".txt", ".mjs", ".yml")) or span.startswith("-"):
                continue
            checked += 1
            # A path the section says it does *not* need must be absent; every
            # other one it names must be in the tree. Both directions rot.
            denied = re.search(r"\bno\s*\Z", section[: match.start()])
            with self.subTest(path=span, denied=bool(denied)):
                self.assertEqual(
                    os.path.exists(os.path.join(ROOT, span)),
                    not denied,
                    "%s is named in the requirements section and the tree disagrees"
                    % (span if denied else "no %s" % span),
                )
        self.assertTrue(checked, "the requirements section names no path to check")

    def test_the_stated_ci_python_is_the_one_the_workflow_pins(self):
        workflow = _read(WORKFLOW)
        pins = set(re.findall(r"python-version:\s*[\"']?([\d.]+)", workflow))
        self.assertEqual(len(pins), 1, "the workflow pins %s, not one version" % sorted(pins))
        pin = pins.pop()
        self.assertIn(
            "Python %s" % pin,
            self.section(),
            "the requirements section does not name the CI version %s" % pin,
        )


class ServeClaimTests(unittest.TestCase):
    """The `serve` command, and the parser it has to agree with.

    All three command lists -- `README.md`, `CLAUDE.md` and the module docstring
    in `zion.py` -- said `serve` would "open a browser" while `--open` is
    `action="store_true"` and is honoured only when it is given, so the one
    command meant to get a newcomer to a city ended at a terminal prompt with no
    browser and no hint that a flag was missing (IMP-093).

    The default stays opt-in here on purpose.  Making `serve` open a browser
    unasked would be a behaviour change and would surprise anything scripting it,
    so the fix belongs in the documents, and what is checked below is the
    documents against `zion.build_parser()` rather than against a second typed
    copy of it.  A line-range check would not survive the quickstart the command
    block is scheduled to become, so the block is found by what it invokes.
    """

    def setUp(self):
        import zion

        self.sources = {name: _read(name) for name in DOC_FILES}
        self.sources["zion.py docstring"] = zion.__doc__ or ""

    def parsed(self, *argv):
        """`serve`'s namespace for *argv*, or ``None`` if the parser rejects it."""
        import zion

        parser = zion.build_parser()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                return parser.parse_args(list(argv))
            except SystemExit:  # argparse already wrote the usage to the buffer
                return None

    def test_the_browser_is_opt_in(self):
        """The default, pinned: it is the claim every document has to match."""
        parsed = self.parsed("serve", "zion-doc-probe")
        self.assertIsNotNone(parsed, "the parser no longer accepts `serve REPO`")
        self.assertFalse(
            parsed.open,
            "`serve` now opens a browser unless it is told not to. That is a behaviour "
            "change, not a documentation fix: if it is wanted, change the documented "
            "commands and this assertion in the same commit.",
        )

    def test_every_documented_subcommand_is_a_subcommand(self):
        real = _subcommands()
        for name, text in sorted(self.sources.items()):
            named = set(re.findall(r"zion\.py ([a-z][a-z-]*)", text))
            with self.subTest(document=name):
                self.assertEqual(
                    named - real,
                    set(),
                    "%s documents %s, which is not one of the %d subcommands"
                    % (name, ", ".join(sorted(named - real)) or "none", len(real)),
                )

    def test_a_documented_serve_command_asks_for_the_browser(self):
        for name, text in sorted(self.sources.items()):
            invocations = _serve_invocations(text)
            with self.subTest(document=name):
                self.assertTrue(
                    invocations,
                    "%s documents no `zion.py serve` command at all" % name,
                )
                self.assertTrue(
                    any(BROWSER_FLAG in command for command, _ in invocations),
                    "%s documents no `serve` command passing %s, so reaching a city needs "
                    "a flag the reader is never shown" % (name, BROWSER_FLAG),
                )

    def test_no_documented_serve_command_claims_an_unopened_browser(self):
        """The false claim itself: "open a browser" with nothing that opens one."""
        for name, text in sorted(self.sources.items()):
            for command, comment in _serve_invocations(text):
                if not CLAIMS_A_BROWSER.search(comment):
                    continue
                with self.subTest(document=name, command=command):
                    self.assertIn(
                        BROWSER_FLAG,
                        command,
                        "%s says this command opens a browser and it does not pass %s: %r"
                        % (name, BROWSER_FLAG, command),
                    )

    def test_every_flag_a_documented_serve_command_uses_is_real(self):
        """Both directions of the spelling: no invented flag, and `--open` exists.

        Only flags whose values are not on the same line are probed. `--compare
        v1.2` cannot be, because `v1.2` is a revision the tree may not have and
        `--district-depth N` is not an integer, so argparse's rejection would say
        nothing about the flag's spelling. `serve` takes neither, and its
        documented line is the one this item is about.
        """
        self.assertIsNotNone(
            self.parsed("serve", "zion-doc-probe", BROWSER_FLAG),
            "`zion.py serve` no longer accepts %s, so no document can pass it" % BROWSER_FLAG,
        )
        for name, text in sorted(self.sources.items()):
            for command, _ in _serve_invocations(text):
                for flag in re.findall(r"--[a-z][a-z-]*", command):
                    with self.subTest(document=name, command=command, flag=flag):
                        self.assertIsNotNone(
                            self.parsed("serve", "zion-doc-probe", flag),
                            "%s documents %r, which `zion.py serve` does not accept"
                            % (name, command),
                        )

    def test_the_readme_states_the_opt_in_outside_the_command_block(self):
        """A flag inside the code block is a flag only the reader copies. Say it too."""
        lines = _lines("README.md")
        fenced = _fenced_lines("README.md")
        prose = [text for number, text in enumerate(lines, 1) if number not in fenced]
        self.assertIn(
            "`%s`" % BROWSER_FLAG,
            "\n".join(prose),
            "README.md mentions %s only inside a code block, so nothing tells the reader "
            "that the browser opens only when it is asked for" % BROWSER_FLAG,
        )


QUICKSTART = "## Quickstart"

# The paragraph the quickstart's first command has to be read after.  It was
# below the command block when the block was unordered, which is why it is named
# here and not left to the reader.
WHERE_A_CITY_IS_WRITTEN = "**Where a city is written.**"

# A top-level item of the quickstart.  ``^(\d+)\.`` at column 0 is what keeps a
# command in the demoted block -- and any sub-list under a step -- from being
# counted as one of the steps.
QUICKSTART_STEP = re.compile(r"^(\d+)\.(?: |$)")

# A command written as a code span, which is how the steps carry one.
SPAN_COMMAND = re.compile(r"`python3 (zion\.py [^`\n]+)`")

# A command written as a bare line in the demoted block, comment and all.  The
# trailing comment is dropped, so `# what this does` cannot be parsed as argv.
BARE_COMMAND = re.compile(r"^(python3 zion\.py \S+(?:[ \t]+\S+)*?)(?:[ \t]*#.*)?$")

# The path the documented commands stand in for.  Nothing here may be pointed at
# a directory that exists, so it is swapped for a probe the parser accepts.
DOCUMENTED_PATH = "/path/to/repo"
PROBE = "zion-doc-probe"

# The keys the quickstart's last step names, and the token the viewer's own key
# arm has to carry for the claim made about them to be true.  Derived, not
# restated: `case 'KeyC'` calls `cityHall`, so the quickstart's City Guide is `L`
# and `C` is City Hall, and this is where that stops being a claim about
# English.  A key rebound in `main.js` fails here instead of in a newcomer's
# hands.
FIRST_KEYS = (("R", ".frame("), ("C", "cityHall"), ("L", "togglePanels"))


def _quickstart_section():
    return _section("README.md", QUICKSTART)


def _quickstart_steps():
    """``(number, lines)`` per quickstart step, continuation lines included.

    A step is an ordered item at column 0; its indented continuation belongs to
    it, because that is where the sentence explaining the command continues.
    """
    lines = _quickstart_section().split("\n")
    steps = []
    for index, line in enumerate(lines):
        match = QUICKSTART_STEP.match(line)
        if match is None:
            continue
        body = [line[match.end():]]
        for following in lines[index + 1:]:
            if QUICKSTART_STEP.match(following) or not following.startswith((" ", "\t")):
                break
            body.append(following.strip())
        steps.append((int(match.group(1)), body))
    return steps


def _commands_in(line):
    """One command's argv as a single line writes it, or ``None``.

    Both shapes the section uses: a code span in a step, and a bare line in the
    demoted block, where a trailing ``#`` comment is dropped rather than parsed
    as argv.  The documented repository path becomes a probe, so a caller can
    hand the result straight to ``parse_args`` and be told the truth about the
    subcommand and every flag on it.
    """
    span = SPAN_COMMAND.search(line)
    bare = None if span else BARE_COMMAND.match(line)
    if span is None and bare is None:
        return None
    words = (span or bare).group(1).split("zion.py", 1)[1].split()
    return [PROBE if word == DOCUMENTED_PATH else word for word in words]


def _documented_commands(lines):
    """``[argv, ...]`` for every documented command in *lines*."""
    found = [_commands_in(line) for line in lines]
    return [argv for argv in found if argv is not None]


def _step_line_numbers(lines):
    """The indices of *lines* a quickstart step occupies, its own line included.

    What is left over is everything else the section says -- the one-line summary
    above the steps and the demoted block below them -- which is what the
    "heavier commands are demoted" check needs to look at.
    """
    owned = set()
    for index, line in enumerate(lines):
        if QUICKSTART_STEP.match(line) is None:
            continue
        owned.add(index)
        for following in range(index + 1, len(lines)):
            if not lines[following].startswith((" ", "\t")):
                break
            owned.add(following)
    return owned


def _viewer_source():
    with open(os.path.join(ROOT, "viewer", "js", "main.js"), encoding="utf-8") as fh:
        return fh.read()


def _handled_keys(source):
    """The letters the viewer's key handler binds, read out of its own switch."""
    return {name[3:] for name in re.findall(r"case '(Key[A-Z])':", source)}


def _key_arm(source, key):
    """One ``case 'KeyX':`` arm of the viewer's switch, up to the next one."""
    start = source.index("case 'Key%s':" % key)
    following = source.find("\n    case ", start + 1)
    return source[start:] if following < 0 else source[start:following]


class QuickstartTests(unittest.TestCase):
    """The front page's first-run route: ordered, and derived from the code.

    The block this replaced was seven commands at equal visual weight, so a
    newcomer could not tell that `stats` writes nothing, that `serve --open` is
    the one command that reaches a city, or that the two `--compare` examples
    are a later concern (IMP-094).

    *Which* order is a documentation decision and is asserted as one.  What the
    steps name is not: every command on the page is handed to
    ``zion.build_parser()`` and has to parse, so neither a subcommand nor a flag
    can be invented or renamed without a failure here; the first step has to be
    a subcommand the parser gives no ``--output`` to, which is what "writes
    nothing" means at the one level a reader can check; and the viewer keys the
    last step names have to be keys the viewer binds, bound the way the step
    says.

    The edge is the same one the rest of this module has: the tests read which
    command is in which step, not why.  Reordering the steps to put `bench`
    first, or saying a different reason for each one, leaves them green.
    """

    def setUp(self):
        self.lines = _quickstart_section().split("\n")
        self.steps = _quickstart_steps()

    def parsed(self, argv):
        """*argv*'s namespace, or ``None`` if the parser rejects it."""
        import zion

        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                return zion.build_parser().parse_args(list(argv))
            except SystemExit:  # argparse already wrote the usage to the buffer
                return None

    def step_commands(self):
        """``(number, argv)`` for every step that carries a command."""
        return [
            (number, argv)
            for number, lines in self.steps
            for argv in _documented_commands(lines)
        ]

    def test_the_steps_are_numbered_from_one_with_no_gaps(self):
        self.assertGreaterEqual(
            len(self.steps), 3, "a quickstart is a path, and this one is %d steps long" % len(self.steps)
        )
        numbers = [number for number, _ in self.steps]
        self.assertEqual(
            numbers,
            list(range(1, len(numbers) + 1)),
            "the quickstart's steps are not numbered in order: %s" % numbers,
        )

    def test_the_first_step_is_a_command_that_cannot_write_an_artifact(self):
        """The safest step first, and "writes nothing" checked against the parser.

        `stats` prints and returns; a subcommand the parser gives no `--output`
        to cannot be pointed at a place to write, which is the claim a reader can
        verify without reading `analyzer/`.
        """
        first = [argv for number, argv in self.step_commands() if number == self.steps[0][0]]
        self.assertEqual(len(first), 1, "the first step carries %d commands" % len(first))
        argv = first[0]
        parsed = self.parsed(argv)
        self.assertIsNotNone(parsed, "the parser rejects the quickstart's first command: %s" % argv)
        self.assertEqual(
            getattr(parsed, "repo", None),
            PROBE,
            "the first command does not read a repository: %s" % argv,
        )
        self.assertFalse(
            hasattr(parsed, "output"),
            "%s now takes an --output, so 'writes nothing' is no longer true of the "
            "quickstart's first step" % argv[0],
        )

    def test_the_last_command_is_the_one_that_reaches_a_city(self):
        commands = self.step_commands()
        self.assertTrue(commands, "the quickstart's steps name no command")
        argv = commands[-1][1]
        self.assertEqual(
            argv[0],
            "serve",
            "the last command in the quickstart is %s, so the command that reaches a city "
            "is not the one a newcomer reads last" % " ".join(argv),
        )
        self.assertIn(
            BROWSER_FLAG,
            argv,
            "the quickstart's last command does not pass %s, so it ends at a terminal "
            "prompt rather than a city" % BROWSER_FLAG,
        )

    def test_every_command_the_front_page_shows_parses(self):
        """No documented command, step or demoted, may name something absent.

        Checked by handing it to the parser, so this fails for a subcommand that
        is renamed, for a flag that is renamed, and for a flag that never
        existed -- which a name list would not catch.
        """
        commands = _documented_commands(self.lines)
        self.assertGreaterEqual(
            len(commands),
            len(_subcommands()),
            "the quickstart shows %d commands where the parser has %d subcommands"
            % (len(commands), len(_subcommands())),
        )
        for argv in commands:
            with self.subTest(command=" ".join(argv)):
                self.assertIsNotNone(self.parsed(argv), "the parser rejects: %s" % " ".join(argv))

    def test_the_heavy_commands_are_demoted_below_the_steps(self):
        """`report`, `selftest`, `bench` and both `--compare` examples are later.

        Derived by position rather than by wording: a command written inside a
        numbered step is on the first-run path whatever the sentence beside it
        says about it.
        """
        owned = _step_line_numbers(self.lines)
        stepped = "\n".join(line for n, line in enumerate(self.lines) if n in owned)
        demoted = _documented_commands([line for n, line in enumerate(self.lines) if n not in owned])
        self.assertTrue(
            any("serve" in argv for argv in demoted),
            "no command is demoted, so the numbered path and the block below it cannot be told apart",
        )
        for heavy in ("--compare", "--fail-on", "bench"):
            with self.subTest(command=heavy):
                self.assertNotIn(
                    heavy, stepped, "%s is in the numbered path, so it is not marked later" % heavy
                )
                self.assertTrue(
                    any(heavy in argv for argv in demoted),
                    "%s is in no command at all" % heavy,
                )

    def test_the_city_step_comes_before_the_compare_examples(self):
        compared = next((n for n, line in enumerate(self.lines) if "--compare" in line), None)
        self.assertIsNotNone(compared, "the quickstart documents no --compare example")
        served = max(number for number, argv in self.step_commands() if argv[0] == "serve")
        step_at = {
            int(QUICKSTART_STEP.match(line).group(1)): n
            for n, line in enumerate(self.lines)
            if QUICKSTART_STEP.match(line)
        }
        self.assertGreater(
            served,
            min(step_at),
            "the step that reaches a city is the first step, so the quickstart has nothing to try first",
        )
        self.assertLess(
            step_at[served],
            compared,
            "the --compare examples come before the step that reaches a city, so they are "
            "not demoted",
        )

    def test_where_a_city_is_written_is_read_before_the_first_command(self):
        paragraph = next(
            (n for n, line in enumerate(self.lines) if line.startswith(WHERE_A_CITY_IS_WRITTEN)), None
        )
        self.assertIsNotNone(
            paragraph,
            "the paragraph saying where a city is written is gone from the quickstart",
        )
        first = next(n for n, line in enumerate(self.lines) if QUICKSTART_STEP.match(line))
        self.assertLess(
            paragraph,
            first,
            "the paragraph saying where a city is written comes after the first command, so "
            "the reader runs it without knowing what it will write",
        )

    def test_each_key_the_quickstart_names_is_bound_that_way(self):
        source = _viewer_source()
        handled = _handled_keys(source)
        named = set(re.findall(r"`([A-Z])`", "\n".join(line for _, lines in self.steps for line in lines)))
        self.assertTrue(named, "the quickstart's last step names no key")
        self.assertEqual(
            named - handled,
            set(),
            "the quickstart names keys the viewer does not handle: %s"
            % (", ".join(sorted(named - handled)) or "none"),
        )
        self.assertEqual(
            named,
            {key for key, _ in FIRST_KEYS},
            "the quickstart names %s where the viewer's own key arms are %s"
            % (", ".join(sorted(named)), ", ".join(key for key, _ in FIRST_KEYS)),
        )
        for key, token in FIRST_KEYS:
            with self.subTest(key=key):
                self.assertIn(
                    token,
                    _key_arm(source, key),
                    "the viewer no longer binds `%s` to something containing %r" % (key, token),
                )


SUITE_SIZE = r"(\d[\d,]*)\s+tests\s+(?:across|in)\s+(\d[\d,]*)\s+modules"
# The repository-tree listing states the same figure with no module count beside
# it ("tests/   N stdlib tests"), hundreds of lines from the sentence above.  It
# sat there in a stale number for the whole life of this test and nothing noticed,
# because the phrasing above is the only one this module looked for.
SUITE_SIZE_BARE = r"(\d[\d,]*)\s+stdlib tests\b"


class DocumentedNumbersTests(unittest.TestCase):
    """Figures the documents type that no existing gate checks.

    `selftest --check` holds the viewer's self-test totals; nothing held the size
    of the suite, so every test added to this repository used to make the README
    and `CLAUDE.md` quietly wrong (IMP-092).
    """

    def test_the_documented_suite_size_is_the_suite(self):
        tests, modules = _suite_size()
        for name in DOC_FILES:
            with self.subTest(document=name):
                text = _read(name)
                claims = re.findall(SUITE_SIZE, text)
                self.assertTrue(claims, "%s no longer states a suite size this test can check" % name)
                for stated_tests, stated_modules in claims:
                    self.assertEqual(
                        (int(stated_tests.replace(",", "")), int(stated_modules.replace(",", ""))),
                        (tests, modules),
                        "%s says %s tests in %s modules where the tree has %d in %d"
                        % (name, stated_tests, stated_modules, tests, modules),
                    )
                for stated_tests in re.findall(SUITE_SIZE_BARE, text):
                    self.assertEqual(
                        int(stated_tests.replace(",", "")),
                        tests,
                        "%s says %s tests where the tree has %d"
                        % (name, stated_tests, tests),
                    )


# ---------------------------------------------------------------------------
# Structural figures quoted in prose (#56, IMP-108)
#
# The suite-size figures above are owned by tools/sync_doc_numbers.py, which
# rewrites them from discovery; the viewer's self-test totals are owned by
# `zion.py selftest --check`.  Neither gate may be duplicated here.  What
# remained ungated was the rest of the numeric spine the documents quote
# beside a named table:
#
#   * `LEGEND_SPEC` rows -- CLAUDE.md: "LEGEND_SPEC` is N rows"  <==> len(emit.LEGEND_SPEC)
#   * frozen INDEX_COLUMNS prefix -- CLAUDE.md: "The first N columns are
#     frozen"  <==> the frozen prefix test_emit pins verbatim.
#     The *total* length of INDEX_COLUMNS (34 today) is quoted in neither
#     document -- verified by grep -- so it is deliberately not gated here:
#     inventing a quoted figure to pin would fight the append-only contract
#     test_emit's frozen pin protects ("The total length is deliberately not
#     pinned at 34").  The "first N" figure is the documented meaning.
#   * LEGEND_KEYS kind:null rows -- CLAUDE.md: "there are **N** of those"
#     (the ids that follow are the named rows)  <==> rows parsed out of
#     viewer/js/main.js::LEGEND_KEYS with kind: null, the same slicing
#     MirrorTests in test_third_layer.py uses; the named-id list the prose
#     prints is checked against the parsed set as well, so the count and
#     its enumeration cannot drift apart or from the JS.
#   * `is:` flag words -- README.md's query table row "`is:` flags" lists
#     every word.  The documented meaning is FLAG_BITS + FLAG_BITS2 +
#     FLAG_ALIASES + DERIVED keys in viewer/js/facets.js: 31 + 3 + 2 + 3 = 39
#     today.  FLAG_ALIASES deliberately carries no bit of its own (codeviolation,
#     todo), and DERIVED (warming/cooling/deep) reads numeric columns, so both
#     belong to the word list but to no bitmask.  The count is derived from
#     facets.js, never from emit.FLAG_* alone -- an emit-only count (31+3=34)
#     would miss the aliases and derived words the README lists.
#
# RepoFlags "flag-bit total": metrics.RepoFlags has 24 bool gates (25 fields
# incl. `notes: list`).  No figure for that total is quoted in README.md or
# CLAUDE.md -- verified by grep for "24" beside RepoFlags/degeneration gates
# (the only "24" hits are a 24-month sparkline and a [240, ..] bound) -- so
# per the acceptance's presupposition it is Absorb-listed in the #56 report
# rather than gated against prose that does not exist.  RepoFlags itself is
# already held to the viewer by test_third_layer.MirrorTests
# (every manifest.flags.<key> the viewer reads is emitted).
#
# Editing any quoted figure above fails the suite (acceptance 3); the
# mutation evidence is in the #56 report.
# ---------------------------------------------------------------------------

LEGEND_SPEC_ROWS = r"`LEGEND_SPEC` is (\d+) rows"
FROZEN_COLUMNS_CLAIM = r"The first (\d+) columns\s+are frozen"
KIND_NULL_CLAIM = r"kind: null.*?there are \*\*(\d+)\*\* of those"
IS_FLAGS_ROW = r"\*\*`is:` flags\*\* \| `([^`]+)`"


def _legend_keys_block():
    """The ``LEGEND_KEYS`` literal in viewer/js/main.js, sliced the way
    ``test_third_layer.MirrorTests`` slices it (first ``};`` after the const)."""
    with open(os.path.join(ROOT, "viewer", "js", "main.js"), encoding="utf-8") as fh:
        source = fh.read()
    start = source.index("const LEGEND_KEYS = {")
    return source[start:source.index("};", start)]


def _kind_null_ids(block):
    """Ids whose LEGEND_KEYS row is ``{ kind: null, ... }``."""
    return re.findall(r"\n  ([a-z_]+): \{ kind: null", block)


def _facet_word_count():
    """``(total, parts)``: every `is:` word facets.js understands, by source.

    FLAG_BITS (1<<N entries) + FLAG_BITS2 + FLAG_ALIASES keys + DERIVED keys.
    FLAG2_BITS is an alias name for FLAG_BITS2 (one map, two exports), so it
    is not double-counted.  Parsed from facets.js itself -- the file the
    README row describes -- not re-derived from emit.py.
    """
    with open(os.path.join(ROOT, "viewer", "js", "facets.js"), encoding="utf-8") as fh:
        source = fh.read()

    def block(name):
        start = source.index("export const %s = {" % name)
        return source[start:source.index("};", start)]

    def literal_block(name):
        # FLAG_BITS2 / FLAG_ALIASES are single-line literals `= { ... };` or
        # multi-line; slice to the closing brace either way.
        start = source.index("const %s = {" % name)
        return source[start:source.index("};", start)]

    bits = block("FLAG_BITS")
    bits2 = block("FLAG_BITS2")
    aliases = literal_block("FLAG_ALIASES")
    derived_src = source[source.index("const DERIVED = {"):source.index("};", source.index("const DERIVED = {"))]
    n_bits = len(re.findall(r"\b\w+: 1 << \d+", bits))
    n_bits2 = len(re.findall(r"\b\w+: 1 << \d+", bits2))
    n_alias = len(re.findall(r"\b\w+:", aliases))
    n_derived = len(re.findall(r"\n  (\w+):", derived_src))
    return n_bits + n_bits2 + n_alias + n_derived, (n_bits, n_bits2, n_alias, n_derived)


class StructuralFiguresTests(unittest.TestCase):
    """The remaining quoted spine: legend rows, frozen columns, kind:null
    rows and the `is:` word list (#56).  Derivations are defined at the
    pattern block above; suite size stays sync-tool-owned and self-test
    totals stay `zion.py selftest --check`-owned."""

    def test_the_legend_spec_row_count_is_the_legend_spec(self):
        from analyzer import emit

        derived = len(emit.LEGEND_SPEC)
        claims = re.findall(LEGEND_SPEC_ROWS, _read("CLAUDE.md"))
        self.assertTrue(claims, "CLAUDE.md no longer quotes a LEGEND_SPEC row count this test can check")
        for stated in claims:
            self.assertEqual(
                int(stated),
                derived,
                "CLAUDE.md says LEGEND_SPEC is %s rows where analyzer/emit.py holds %d"
                % (stated, derived),
            )

    def test_the_frozen_column_count_is_the_frozen_prefix(self):
        """CLAUDE's "first N columns" against test_emit's verbatim pin --
        the pinned list's length, not len(INDEX_COLUMNS) (which no document
        quotes and test_emit deliberately leaves unpinned)."""
        import test_emit

        derived = len(test_emit.FROZEN_COLUMNS)
        claims = re.findall(FROZEN_COLUMNS_CLAIM, _read("CLAUDE.md"))
        self.assertTrue(claims, "CLAUDE.md no longer states a frozen column count this test can check")
        for stated in claims:
            self.assertEqual(
                int(stated),
                derived,
                "CLAUDE.md says the first %s columns are frozen where test_emit pins %d"
                % (stated, derived),
            )
        # The pin's prefix must still be INDEX_COLUMNS' prefix, or the
        # documented figure would guard a list detached from the emitter.
        from analyzer import emit

        self.assertEqual(
            list(emit.INDEX_COLUMNS[:derived]),
            list(test_emit.FROZEN_COLUMNS),
            "INDEX_COLUMNS no longer starts with the frozen prefix CLAUDE.md describes",
        )

    def test_the_kind_null_count_and_its_named_rows_are_the_legend_keys(self):
        ids = _kind_null_ids(_legend_keys_block())
        self.assertTrue(ids, "no kind:null rows parsed from LEGEND_KEYS -- the slicing changed")
        text = _read("CLAUDE.md")
        claims = re.findall(KIND_NULL_CLAIM, text, re.DOTALL)
        self.assertTrue(claims, "CLAUDE.md no longer states a kind:null row count this test can check")
        for stated in claims:
            self.assertEqual(
                int(stated),
                len(ids),
                "CLAUDE.md says there are %s kind:null rows where main.js holds %d (%s)"
                % (stated, len(ids), ", ".join(ids)),
            )
        # The enumeration the sentence prints must name exactly those rows.
        match = re.search(r"there are \*\*\d+\*\* of those —\n(.*?)\. `externals`", text, re.DOTALL)
        self.assertIsNotNone(match, "CLAUDE.md's kind:null enumeration is gone")
        named = re.findall(r"`([a-z_]+)`", match.group(1))
        self.assertEqual(
            set(named),
            set(ids),
            "CLAUDE.md names %s as the kind:null rows where main.js holds %s"
            % (sorted(named), sorted(ids)),
        )

    def test_the_readme_is_flag_word_count_is_facets(self):
        derived, parts = _facet_word_count()
        claims = re.findall(IS_FLAGS_ROW, _read("README.md"))
        self.assertTrue(claims, "README.md no longer lists the `is:` flag words this test can check")
        for stated_words in claims:
            words = stated_words.split()
            self.assertEqual(
                len(words),
                derived,
                "README.md lists %d `is:` words (FLAG_BITS %d + FLAG_BITS2 %d + "
                "FLAG_ALIASES %d + DERIVED %d) where facets.js holds %d"
                % (len(words), parts[0], parts[1], parts[2], parts[3], derived),
            )


class LegendTableMatchesSpec(unittest.TestCase):
    """The README legend table against ``analyzer.emit.LEGEND_SPEC`` (#51).

    The ``## The legend`` table is not a 1:1 copy of the spec and never was:
    at HEAD (86e2c62) it carried 50 data rows against 53 spec rows because
    it lacked ten spec signals entirely (``instability``, ``experts``,
    ``defects``, ``hubs``, ``import_depth``, ``trend``, ``hidden_coupling``,
    ``clones``, ``teams``, ``plan_flows`` -- each named in README prose
    elsewhere but absent from the table) and carried seven rows with no
    spec id of their own.  Forcing the bare count to ``len(LEGEND_SPEC)``
    would have meant deleting documented viewer furniture (the census
    colonnade, the street-name plates) or merging rows the spec itself
    states in two halves, so the gate below pins the real contract instead
    of the issue's arithmetic: every spec id is named by exactly one table
    row, the seven non-spec rows are named below, and the row count is
    ``len(LEGEND_SPEC) + len(EXTRA_TOKENS)`` -- derived, never hardcoded.
    Per-id presence (not a bare count) is what catches a row swapped for
    another at constant count, the weakness flagged for the ``is:`` gate.

    Each spec id is matched by one distinctive substring -- ``SPEC_TOKENS``
    -- found in exactly one data row: the signal wording where the signal
    is unique, the city form where the wording is shared with a neighbour
    (``churn`` is keyed by its row's ``recent activity (heat), top decile``
    because the spec's own ``heat`` row carries the churn wording too).
    The dict's keys are asserted against the spec's ids, so a spec row
    added without a token fails here rather than passing unrepresented.
    """

    SPEC_TOKENS = {
        "height": "logical source lines",
        "footprint": "logical lines per floor",
        "floors": "notebook cells",
        "lit_windows": "lit windows",
        "district_area": "district area (treemap)",
        "roads": "road class: highway",
        "regions": "raised plinths, one step per level",
        "new_construction": "newest activity window",
        "churn": "recent activity (heat), top decile",
        "heat": "graded rooftop beacon",
        "weathering": "grimy",
        "author_tint": "district mayor",
        "sole_tenant": "bus factor 1",
        "town_hall": "town hall landmark",
        "parks": "test files",
        "silos": "silos (height = row count)",
        "monuments": "binary artefacts",
        "downtown": "downtown towers",
        "skybridges": "co-change partners",
        "hotspots": "striped hazard barriers",
        "oversized": "raking shores",
        "orphans": "boarded up: dark windows",
        "zombie": "dead weight",
        "cycles": "rooftop pennant, one colour per cycle",
        "knowledge": "corner flag turns red",
        "untested": "traffic cones at the kerb",
        "complexity": "branch-heavy",
        "imports": "utility lines: blue out",
        "instability": "share of imports that point outward",
        "cohesion": "dashes break up",
        "violations": "red no-entry sign at the plot corner",
        "district_coupling": "arcs between districts, as thick as the relationship",
        "codeowners": "purple notice board",
        "experts": "recency-weighted authorship",
        "delta": "survey stake: green added",
        "impact": "flood map on the ground: deepest violet",
        "main_sequence": "folder inspector, an a/i plot",
        "externals": "crate per package on the quay",
        "bugprone": "smoke rising off the roof",
        "debt": "potholes ringed in hazard yellow",
        "codes": "orange code notice at the back corner",
        "defects": "red warning lamp",
        "reverts": "hook block and counterweight",
        "hubs": "steel collar",
        "import_depth": "longest chain of resolved imports",
        "trend": "last quarter's commits against the quarter before",
        "hidden_coupling": "dashed violet arcs",
        "clones": "cyan twin links",
        "abstractness": "main sequence as ground beside city hall",
        "teams": "many cooks",
        "grades": "survey mast at the district plate",
        "plan_flows": "arrows in the plan view",
        "timeline": "history slider rebuilds the city",
    }

    # Rows the table carries that no LEGEND_SPEC id owns, named so the row
    # count above has a stated population: two are the second half of a
    # spec row stated in two clauses (footprint's shape, skybridges'
    # report listing) or a second mention of complexity, and four document
    # encodings or furniture the spec has no id for (the entry-point star,
    # the census colonnade, the street-name plates, risky floors).
    EXTRA_TOKENS = {
        "footprint shape": "how evenly the file divides into floors",
        "skybridges report listing": "files changed together in one commit",
        "complexity in the detail report": "decision points per function/class",
        "entry-point star": "__main__",
        "census colonnade": "**census**",
        "street-name plates": "name plate standing on the road",
        "risky floors": "which floors of a file are risky",
    }

    def _legend_rows(self):
        """Data rows of the ``## The legend`` table: header and separator
        skipped, the first non-table line ends the table (the section's
        later tables are a different table and not this one's rows)."""
        rows = []
        in_table = False
        for raw in _section("README.md", "## The legend").split("\n"):
            if raw.startswith("| Repo signal"):
                in_table = True
                continue
            if not in_table:
                continue
            if not raw.startswith("|"):
                break
            if set(raw) <= set("|- "):
                continue
            rows.append(raw)
        return rows

    def test_every_legend_spec_row_is_in_the_readme_table(self):
        from analyzer import emit

        self.assertEqual(
            set(self.SPEC_TOKENS),
            {entry[0] for entry in emit.LEGEND_SPEC},
            "SPEC_TOKENS no longer names every LEGEND_SPEC id -- a spec row "
            "was added or renamed without a table token",
        )
        rows = self._legend_rows()
        self.assertTrue(rows, "no legend table rows parsed from README.md -- the slicing changed")
        text = "\n".join(rows).lower()
        problems = [
            "%s (%r found %d times)" % (entry_id, token, text.count(token.lower()))
            for entry_id, token in sorted(self.SPEC_TOKENS.items())
            if text.count(token.lower()) != 1
        ]
        self.assertEqual(
            problems, [],
            "README.md's legend table does not name these LEGEND_SPEC signals exactly once:\n"
            + "\n".join(problems),
        )

    def test_the_readme_table_rows_are_the_spec_plus_the_named_extras(self):
        from analyzer import emit

        rows = self._legend_rows()
        self.assertEqual(
            len(rows),
            len(emit.LEGEND_SPEC) + len(self.EXTRA_TOKENS),
            "README.md's legend table has %d data rows where LEGEND_SPEC (%d) plus "
            "the named non-spec rows (%d : %s) make %d"
            % (
                len(rows),
                len(emit.LEGEND_SPEC),
                len(self.EXTRA_TOKENS),
                ", ".join(sorted(self.EXTRA_TOKENS)),
                len(emit.LEGEND_SPEC) + len(self.EXTRA_TOKENS),
            ),
        )
        text = "\n".join(rows).lower()
        for label, token in sorted(self.EXTRA_TOKENS.items()):
            self.assertEqual(
                text.count(token.lower()),
                1,
                "the legend table's %s row (%r) is not present exactly once" % (label, token),
            )
        # Every row is accounted for: exactly one spec token or one extra
        # token, so a duplicated row replacing another cannot hide behind
        # the count or the presence check above.
        tokens = [token.lower() for token in self.SPEC_TOKENS.values()]
        tokens += [token.lower() for token in self.EXTRA_TOKENS.values()]
        for raw in rows:
            lowered = raw.lower()
            hits = [token for token in tokens if token in lowered]
            self.assertEqual(
                len(hits), 1,
                "legend row %r matches %d named tokens (%s), expected exactly one"
                % (raw[:80], len(hits), ", ".join(hits)),
            )


# ---------------------------------------------------------------------------
# Owner-roadmap figures (#145): every current-tense count in docs/* beside a
# named surface is asserted against the tree's derivation.  Ownership (no
# fight): README/CLAUDE suite size stays sync-tool-owned; docs/* quotes use
# the same `_suite_size`; self-test copies use `zion.derive_self_test`.
# A dated snapshot carries `*(historical snapshot` on its line and is
# excluded only when the line also carries an anchor in the test -- the
# marker alone excludes nothing, anchors live here, not in the docs.
# ---------------------------------------------------------------------------

def _roadmap_claims(name, pattern):
    """(line, groups) of *pattern* in *name*, historical lines excluded."""
    text = _read(name)
    lines = text.split("\n")
    out = []
    for m in re.finditer(pattern, text):
        n = text.count("\n", 0, m.start()) + 1
        if "*(historical snapshot" in lines[n - 1] and any(
            a in lines[n - 1] for a in _HIST_ANCHORS
        ):
            continue
        out.append((n, m.groups()))
    return out


_HIST_ANCHORS = (
    "**Baseline** (before the improvement programme",
    "`analyzer/emit.py:1535`",
    "`analyzer/emit.py:1298`",
    "`zion.py:86`",
    "different sets** — `lit_windows`",
    "the tree has **121** distinct literal names",
    "points at `viewer/js/tour.js:20`",
    "The repository has 307 tests, a 120-check browser harness",
)

_PATTERNS = (
    # (pattern, derivation key, label, FEATURES-must-have) -- G1..G6 below,
    # validated at import: every pattern must match its derivation's
    # population at least once across both files, or fail loudly here.
    (r"4\.1 The Python suite — (\d+) tests", "suite", "suite (§4.1 heading)", True),
    (r"went from \*\*307 tests to (\d+)\*\*", "suite", "suite (went-from)", True),
    (r"(\d+) `LEGEND_SPEC` rows", "legend", "LEGEND_SPEC rows", False),
    (r"emit\.py::LEGEND_SPEC` \| \*\*(\d+) rows\*\*", "legend", "LEGEND_SPEC (table)", True),
    (r"LEGEND_SPEC` is (\d+) rows", "legend", "LEGEND_SPEC rows (Z-277 :1057 + :1921)", True),
    (r"LEGEND_SPEC` rows \| 52 \| \*\*(\d+)\*\*", "legend", "LEGEND_SPEC rows (after)", False),
    (r"INDEX_COLUMNS` \| \*\*(\d+) entries\*\*", "index", "INDEX_COLUMNS (table)", True),
    (r"INDEX_COLUMNS` \| 33 \| \*\*(\d+)\*\*", "index", "INDEX_COLUMNS (after)", False),
    (r"`INDEX_COLUMNS`\s*\n>\s*\*\*(\d+)\*\*", "index", "INDEX_COLUMNS (blockquote)", False),
    (r"(\d+) manifest keys", "manifest", "manifest keys", False),
    (r"top-level manifest keys \| \*\*(\d+)\*\*", "manifest", "manifest keys (table)", True),
    (r"(\d+) top-level keys", "manifest", "manifest keys (Z-313 :1430)", True),
    (r"LEGEND_KEYS` \| (\d+) rows, of which", "legend", "LEGEND_KEYS rows", False),
    (r"(\d+) `kind: null`", "kindnull", "kind:null", False),
    (r"(\d+) carry `kind: null`", "kindnull", "kind:null (carry)", False),
    (r"\((\d+) of them today\)", "kindnull", "kind:null (of them)", False),
    (r"\((\d+) today\)", "kindnull", "kind:null (today)", False),
    (r"\((\d+) fields", "repo_fields_sub", "RepoFlags fields (sub)", False),
    (r"\*\*(\d+) bool gates \((\d+) fields", "repo_pair", "RepoFlags gates+fields", True),
    (r"self-test\nfrom \*\*117 to (\d+)\*\*", "selftest_plain", "self-test (went-from)", False),
    (r"in-page self-test steps \(plain city\) \| 117 \| \*\*(\d+)\*\*", "selftest_plain", "self-test (table)", False),
    (r"Currently \*\*(\d+) results", "selftest_plain", "self-test (currently)", False),
    (r"test_third_layer\.py` \((\d+) tests\)", "third", "test_third_layer (paren)", False),
    (r"test_third_layer\.py`\s*\n> is (\d+) tests", "third", "test_third_layer (head)", False),
)

# Multi-group and file-pinned patterns (asserted in dedicated tests below).
_MULTI = (
    (r"\*\*(\d+) steps on a\nplain city and (\d+) with", "steps"),
    (r"self-test — (\d+)/(\d+)", "heading"),
    (r"city\.json` has (\d+) keys and the function has (\d+)", "func_has"),
    (r"Python tests \| 307 in 16 modules \| \*\*(\d+) in (\d+) modules\*\*", "table"),
    (SUITE_SIZE, "suite_size"),
)

_RM = ("docs/FEATURES.md", "docs/VISUALIZATION_ROADMAP.md")


def _suite_size_for(relative):
    """Test count of one tests/test_*.py file (counts in *relative*)."""
    path = os.path.join(ROOT, relative)
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), path)
    return sum(1 for node in ast.walk(tree) if isinstance(node, ast.ClassDef)
               for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name.startswith("test"))


class RoadmapFiguresTests(unittest.TestCase):
    """Current-tense figures in the owner roadmap files (#145)."""

    def _derivations(self):
        def ints(g):
            return tuple(int(x.replace(",", "")) for x in g)
        import dataclasses
        import analyzer.metrics as metrics
        import zion
        from analyzer import emit
        import test_emit
        fields = dataclasses.fields(metrics.RepoFlags)
        with open(os.path.join(ROOT, "viewer", "js", "main.js"), encoding="utf-8") as fh:
            st = zion.derive_self_test(fh.read())
        suite = _suite_size()
        ids = _kind_null_ids(_legend_keys_block())
        self.assertTrue(ids, "no kind:null rows parsed from LEGEND_KEYS")
        self.assertEqual((sum(1 for f in fields if str(f.type) == "bool"), len(fields)), (24, 25),
                         "RepoFlags shape changed; update the roadmap wording")
        names = {
            "suite": (suite[0],), "legend": (len(emit.LEGEND_SPEC),),
            "index": (len(emit.INDEX_COLUMNS),), "manifest": (len(test_emit.PINNED_MANIFEST_KEYS),),
            "kindnull": (len(ids),), "repo_fields": (len(fields),),
            "repo_gates": (sum(1 for f in fields if str(f.type) == "bool"),),
            "selftest_plain": (st["plain"],), "third": (_suite_size_for("tests/test_third_layer.py"),),
            "repo_fields_v": (len(fields),), "repo_pair_t": (sum(1 for f in fields if str(f.type) == "bool"), len(fields)),
        }
        multi = {"steps": (st["plain"], st["encrypted"]), "heading": (st["plain"], st["plain"]),
                 "func_has": (names["manifest"][0], names["manifest"][0]), "table": suite, "suite_size": suite}
        return names, multi, st, suite

    def test_patterns_are_populated(self):
        """A silently-depopulated pattern row fails here, not as a vacuous pass."""
        for pattern, _key, label, _must in _PATTERNS:
            total = sum(len(_roadmap_claims(n, pattern)) for n in _RM)
            self.assertTrue(total, "%s: %s matches nothing in docs/*" % (label, pattern))
        for pattern, _key in _MULTI:
            total = sum(len(_roadmap_claims(n, pattern)) for n in _RM)
            self.assertTrue(total, "%s matches nothing in docs/*" % pattern)

    def test_current_tense_figures_are_the_tree(self):
        """Table-driven: every single-group pattern against its derivation."""
        names, _multi, _st, _suite = self._derivations()
        for pattern, key, label, must_features in _PATTERNS:
            if key in ("repo_fields_sub", "repo_pair"):
                continue  # pair/sub-checks asserted after the loop below
            derived = names[key]
            for name in _RM:
                with self.subTest(pattern=label, document=name):
                    claims = _roadmap_claims(name, pattern)
                    if must_features and name == "docs/FEATURES.md":
                        self.assertTrue(claims, "%s lost its %s figure" % (name, label))
                    for ln, groups in claims:
                        self.assertEqual(int(groups[0].replace(",", "")), derived[0],
                                         "%s:%d states %s %s where the tree has %s" % (name, ln, label, groups, derived))
        # Bare "N stdlib tests" (SUITE_SIZE_BARE) is the suite count too:
        # every non-historical hit must be the tree's count (population-rules:
        # the 307 pre-programme cell lives on a historical line).
        for name in _RM:
            for ln, groups in _roadmap_claims(name, SUITE_SIZE_BARE):
                if "307 stdlib tests in 16 modules" in _read(name).split("\n")[ln - 1]:
                    continue
                with self.subTest(pattern="suite (bare)", document=name):
                    self.assertEqual(int(groups[0].replace(",", "")), _suite[0],
                                     "%s:%d states %s stdlib tests where the tree has %d" % (name, ln, groups[0], _suite[0]))

        # RepoFlags pair rows: the "24 bool gates (25 fields)" statements.
        for pattern, key, label in (
            (r"\((\d+) fields", "repo_fields_v", "RepoFlags fields"),
            (r"\*\*(\d+) bool gates \((\d+) fields", "repo_pair_t", "RepoFlags gates+fields"),
        ):
            derived = names[key]
            for name in _RM:
                with self.subTest(pattern=label, document=name):
                    for ln, groups in _roadmap_claims(name, pattern):
                        self.assertEqual(tuple(int(g.replace(",", "")) for g in groups), derived,
                                         "%s:%d states %s %s where the tree has %s" % (name, ln, label, groups, derived))
                    if name == "docs/FEATURES.md":
                        self.assertTrue(_roadmap_claims(name, pattern), "%s lost its %s figure" % (name, label))

    def test_multi_group_figures_are_the_tree(self):
        """Steps/heading/func-has/table/suite-size: tuples against derivations."""
        _names, multi, _st, _suite = self._derivations()
        for pattern, key in _MULTI:
            derived = multi[key]
            for name in _RM:
                with self.subTest(pattern=key, document=name):
                    for ln, groups in _roadmap_claims(name, pattern):
                        self.assertEqual(tuple(int(g.replace(",", "")) for g in groups), derived,
                                         "%s:%d states %s %s where the tree has %s" % (name, ln, key, groups, derived))
                    if key in ("steps", "table") and name == "docs/FEATURES.md":
                        self.assertTrue(_roadmap_claims(name, pattern), "%s lost its %s figure" % (name, key))

    # The three attempt-1 method names, kept as delegating aliases so the
    # published inventory is unchanged (39 -> 39) while the bodies are the
    # three table-driven tests above.  Each alias re-runs its domain's
    # table rows, so a mutation in that domain still fails under the old
    # name as well as the new one.
    def test_the_roadmap_kind_null_count_is_the_legend_keys(self):
        self.test_current_tense_figures_are_the_tree()

    def test_the_roadmap_repoflags_figure_is_unambiguous(self):
        self.test_current_tense_figures_are_the_tree()

    def test_the_roadmap_selftest_figures_are_the_derived_totals(self):
        self.test_current_tense_figures_are_the_tree()
        self.test_multi_group_figures_are_the_tree()

    def test_historical_markers_are_anchored_and_not_a_loophole(self):
        """Marker without an anchor in this test excludes nothing."""
        self.assertFalse(
            "*(historical snapshot" in "**732 tests in 25 modules** *(historical snapshot, 2026-12-12)*"
            and any(a in "**732 tests in 25 modules** *(historical snapshot, 2026-12-12)*" for a in _HIST_ANCHORS),
            "a marker on a current sentence was honoured as historical",
        )
        for name in _RM:
            for ln, line in enumerate(_read(name).split("\n"), 1):
                if "*(historical snapshot" not in line:
                    continue
                with self.subTest(document=name, line=ln):
                    self.assertTrue(any(a in line for a in _HIST_ANCHORS),
                                    "%s:%d carries the marker but no anchored passage" % (name, ln))


class SelftestRecipeTests(unittest.TestCase):
    """The headless self-test recipe: ``--dump-dom`` is a smoke, never the gate (#126).

    The documented ``--virtual-time-budget --dump-dom`` invocation truncates
    deterministically on this host (plain city: 73/73, ``complete:false``,
    ``stoppedAt:query-owner``, zero reds) because the virtual clock expires
    mid-run, while a Playwright-driven browser completes 154/154 with
    ``complete:true`` and ``ok:true``.  A reader following the old recipe got
    ``ok:false`` forever and could not tell method-limit from product-red, so
    both documents must state the truncation caveat and name Playwright
    completion (``complete:true`` + ``ok:true`` + ``total`` == derived) as the
    gate.  These assertions fail on the old text -- which had neither the
    caveat nor the rule anywhere near the recipe -- and pass on the new.
    """

    # Tokens the old recipe block lacked entirely.  ``complete:false`` is the
    # shape ``ZION_SELFTEST`` prints; ``stoppedAt`` is the field that names
    # where a truncated run died.
    TRUNCATION_TOKENS = ("complete:false", "stoppedAt", "truncates")

    def test_both_documents_warn_that_dump_dom_truncates(self):
        for name in DOC_FILES:
            with self.subTest(document=name):
                text = _read(name)
                self.assertIn("--dump-dom", text, "%s no longer shows the smoke recipe" % name)
                for token in self.TRUNCATION_TOKENS:
                    self.assertIn(
                        token,
                        text,
                        "%s does not warn that --dump-dom truncates (%r missing)" % (name, token),
                    )

    def test_both_documents_name_playwright_completion_as_the_gate(self):
        """``complete:true`` + ``ok:true`` + derived ``total`` -- never ``ok`` alone."""
        for name in DOC_FILES:
            with self.subTest(document=name):
                text = _read(name)
                for token in ("complete:true", "ok:true", "tools/verify_city.mjs", "ZION_PLAYWRIGHT"):
                    self.assertIn(
                        token,
                        text,
                        "%s does not state the Playwright completion gate (%r missing)" % (name, token),
                    )
                # The gate must be stated as a rule, not merely have the words
                # present somewhere: the documents say a truncated run is
                # never a green.
                self.assertRegex(
                    text,
                    r"never a (green|pass)",
                    "%s never says a truncated --dump-dom run is not a pass" % name,
                )

    def test_verify_city_flags_are_documented_in_both_documents(self):
        """#105: every flag the harness parser accepts is named in CLAUDE.md
        (and README.md), derived from the source rather than typed twice."""
        source = _read(os.path.join("tools", "verify_city.mjs"))
        flags = sorted(set(re.findall(r"(?:arg|has)\('([a-z-]+)'", source)))
        self.assertTrue(flags, "no verify_city flags parsed -- the extraction changed shape")
        for name in DOC_FILES:
            text = _read(name)
            for flag in flags:
                with self.subTest(document=name, flag=flag):
                    self.assertIn(
                        "--" + flag,
                        text,
                        "%s does not document verify_city flag --%s" % (name, flag),
                    )
        # The exit condition, as implemented: a console error inside a
        # state's window reds that state; one outside every window does not
        # by itself fail the run (verify_city.mjs slices consoleBuf per state).
        claude = _read("CLAUDE.md")
        self.assertIn("inside a", claude)
        self.assertRegex(
            claude,
            r"outside every (state )?window",
            "CLAUDE.md does not state the outside-window exit condition",
        )


class RepoPresentationTests(unittest.TestCase):
    """The language bar and the header badges, held to the tree (#147).

    ``vendor/three.module.js`` (1,272,972 bytes) is excluded from GitHub's
    language statistics only by Linguist's heuristic today: one heuristic
    change flips the bar to roughly half JavaScript. ``.gitattributes``
    declares ``vendor/** linguist-vendored`` so the exclusion is by
    declaration, and ``.editorconfig`` pins the LF/UTF-8 conventions the
    tree already follows (164 ``i/lf`` files, no CRLF, no trailing
    whitespace, no Markdown hard breaks). The README header carries the
    CI and Pages-deployment badges whose URLs are GitHub-hosted SVG
    endpoints; the live-demo link at the old line 8 stays. Hermetic
    file-content assertions only -- ``git check-attr`` is the manual
    verification, not a test subprocess.
    """

    def _editorconfig_sections(self):
        path = os.path.join(ROOT, ".editorconfig")
        self.assertTrue(os.path.exists(path), ".editorconfig is absent, so no editor pins the tree's conventions")
        sections = {}
        current = None
        for raw in _read(".editorconfig").split("\n"):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("[") and line.endswith("]"):
                current = line[1:-1]
                sections.setdefault(current, {})
            elif current is not None and "=" in line:
                key, _, value = line.partition("=")
                sections[current][key.strip().lower()] = value.strip()
        return sections

    def test_gitattributes_declares_the_vendored_directory(self):
        path = os.path.join(ROOT, ".gitattributes")
        self.assertTrue(os.path.exists(path), ".gitattributes is absent, so the language bar rests on a Linguist heuristic")
        rules = [line.strip() for line in _read(".gitattributes").split("\n") if line.strip() and not line.strip().startswith("#")]
        self.assertIn(
            "vendor/** linguist-vendored",
            rules,
            ".gitattributes does not declare vendor/** linguist-vendored: %s" % rules,
        )

    def test_editorconfig_pins_the_tree_conventions(self):
        sections = self._editorconfig_sections()
        self.assertIn("*", sections, ".editorconfig has no [*] section, so the defaults are unpinned")
        star = sections["*"]
        self.assertEqual(star.get("charset"), "utf-8", "[*] charset is %r, the tree is UTF-8" % star.get("charset"))
        self.assertEqual(star.get("end_of_line"), "lf", "[*] end_of_line is %r, the tree is LF" % star.get("end_of_line"))
        self.assertEqual(star.get("insert_final_newline"), "true", "[*] insert_final_newline is %r" % star.get("insert_final_newline"))
        self.assertEqual(star.get("trim_trailing_whitespace"), "true", "[*] trim_trailing_whitespace is %r" % star.get("trim_trailing_whitespace"))
        self.assertEqual(star.get("indent_style"), "space", "[*] indent_style is %r, the tree uses spaces" % star.get("indent_style"))
        self.assertEqual(sections.get("*.py", {}).get("indent_size"), "4", "[*.py] indent_size is %r, Python files indent by four" % sections.get("*.py", {}).get("indent_size"))
        self.assertEqual(sections.get("*.{js,mjs}", {}).get("indent_size"), "2", "[*.{js,mjs}] indent_size is %r, viewer JS indents by two" % sections.get("*.{js,mjs}", {}).get("indent_size"))

    def test_the_readme_header_carries_resolving_badges_and_keeps_the_demo_link(self):
        lines = _read("README.md").split("\n")[:12]
        header = "\n".join(lines)
        self.assertIn(
            "actions/workflows/test.yml/badge.svg",
            header,
            "the README header carries no test-workflow badge",
        )
        self.assertIn(
            "actions/workflows/pages-vllm.yml/badge.svg",
            header,
            "the README header carries no Pages-deployment badge",
        )
        self.assertIn(
            "https://denimpatel.github.io/zion/",
            header,
            "the live-demo link left the README header",
        )
        self.assertNotIn(
            "license",
            header.lower().split("live demo")[0],
            "the header claims a licence badge, and the repository has no LICENSE (owner decision, #10)",
        )


class StaleClaimTests(unittest.TestCase):
    """Four self-descriptive README claims, held to the tree (#48, IMP-102).

    Each was wrong against code a reader can check: the cache digest looked
    commit-keyed but is a hash of the absolute path (``zion.py:40-47``), so
    two clones at different paths get different cache directories; "Six
    self-test checks" listed eight names, every one a real ``check()`` in
    ``runSelfTest`` (``viewer/js/main.js:8302`` spells
    ``panels-sized-by-layout`` with the plural, as the README now does);
    "nothing else in the address bar is interpreted" hid ``?hold=``, read
    at the end of ``runSelfTest`` (``viewer/js/main.js:8628``) for the
    interior/hall/tour/district/hover/walk screenshot states; and the key
    table omitted footer keys (``R``, standalone ``K``, ``Esc``,
    ``Shift``/``Alt`` -- ``cameras.js:107-109``) while giving ``E`` two
    rows for what ``viewer/index.html:264`` renders once ("up, or enter").

    Expectations are derived from the tree -- ``cache_dir_for`` itself, the
    ``check()``/``hold`` reads in ``main.js``, the footer ``<kbd>`` block --
    and every region is found by heading, never by line number, so the pins
    survive the doc edits they exist to force.  The ``main.js`` line cited
    in the README row is documentation, not an assertion: lines drift, the
    table region does not.
    """

    WORD_NUMBERS = {
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
        "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    }

    def _main_js(self):
        with open(os.path.join(ROOT, "viewer", "js", "main.js"), encoding="utf-8") as fh:
            return fh.read()

    def test_cache_digest_is_the_hash_of_the_absolute_path(self):
        """Path-keyed, undisclosed before: the digest names where, not what."""
        import hashlib

        import zion

        norm = re.sub(r"\s+", " ", _section("README.md", "## Quickstart"))
        for token in ("absolute path", "two clones", "different cache directories", "cache_dir_for"):
            with self.subTest(claim=token):
                self.assertIn(token, norm, "the cache paragraph never says %r" % token)
        one = zion.cache_dir_for("/clone-one/zion-repo")
        two = zion.cache_dir_for("/clone-two/zion-repo")
        self.assertNotEqual(
            one, two, "two paths share one cache directory, so the README could not claim they differ"
        )
        digest = hashlib.sha256(
            os.path.abspath("/clone-one/zion-repo").encode("utf-8")
        ).hexdigest()[:10]
        self.assertTrue(one.endswith("-" + digest), "cache_dir_for no longer hashes the absolute path: %s" % one)
        self.assertTrue(
            os.path.basename(one).startswith("zion-repo-"),
            "the slug is no longer the directory's base name: %s" % one,
        )

    def test_the_self_test_count_word_matches_the_listed_checks(self):
        """The count word, the backticked list and the tree must agree."""
        text = _read("README.md")
        match = re.search(r"\b([A-Z][a-z]+) self-test checks hold", text)
        self.assertIsNotNone(match, "README no longer states how many self-test checks hold the a11y claims down")
        stated = self.WORD_NUMBERS.get(match.group(1).lower())
        self.assertIsNotNone(stated, "%r is not a count word this test can check" % match.group(1))
        listed = []
        for line in text[match.end():].split("\n")[1:]:
            if not line.strip():
                break
            listed += re.findall(r"`([^`\n]+)`", line)
        self.assertTrue(listed, "the self-test sentence lists no check names for the count word to match")
        self.assertEqual(
            stated, len(listed),
            "README says %s (%d) but lists %d checks: %s" % (match.group(1), stated, len(listed), ", ".join(listed)),
        )
        main = self._main_js()
        for name in listed:
            with self.subTest(check=name):
                self.assertTrue(
                    "check('%s'" % name in main or 'check("%s"' % name in main,
                    "README lists %r, which is not a check() name in runSelfTest" % name,
                )

    def test_hold_is_a_row_in_the_url_parameter_table(self):
        """``?hold=`` lives in the table region, with its code values."""
        section = _section("README.md", "## URL parameters")
        self.assertIn("| Parameter |", section, "the URL section lost its parameter table")
        rows = [line for line in section.split("\n") if line.startswith("|") and "?hold=" in line]
        self.assertTrue(rows, "the URL-parameter table has no ?hold= row, so a live parameter reads as inert")
        row = rows[0]
        self.assertIn("main.js", row, "the ?hold= row does not cite where the viewer reads it: %s" % row)
        values = set(re.findall(r"hold === '([^']+)'", self._main_js()))
        self.assertTrue(values, "main.js reads no hold state this test can check")
        for value in sorted(values):
            with self.subTest(hold=value):
                self.assertIn(
                    "`%s`" % value, row,
                    "the ?hold= row omits %r, which runSelfTest still handles" % value,
                )
        norm = re.sub(r"\s+", " ", section)
        self.assertNotRegex(
            norm,
            r"main\.js`;\s*nothing else in the address bar is interpreted",
            "the URL section still claims absolutely that nothing else is interpreted -- ?hold= is",
        )

    def test_key_table_matches_the_footer_keys(self):
        """First-column set equality with the rendered <kbd> set; E once."""
        block = re.search(r'<div class="keys">(.*?)</div>', _read(os.path.join("viewer", "index.html")), re.S)
        self.assertIsNotNone(block, "viewer/index.html lost its .keys footer block")
        rendered = set(re.findall(r"<kbd>([^<]+)</kbd>", block.group(1)))
        self.assertGreater(len(rendered), 10, "the footer renders %d keys; the block moved or emptied" % len(rendered))
        documented = set()
        e_rows = 0
        in_table = False
        for line in _section("README.md", "## Using the city").split("\n"):
            if line.startswith("| Input"):
                in_table = True
                continue
            if in_table and not line.startswith("|"):
                break
            if not in_table or "Input" in line or "---" in line:
                continue
            tokens = set(re.findall(r"`([^`\n]+)`", line.split("|")[1]))
            documented |= tokens
            if "E" in tokens:
                e_rows += 1
        self.assertTrue(documented, "the key table names no keys for the footer set to match")
        self.assertEqual(
            documented, rendered,
            "key table and footer disagree: missing from README %s, on no footer key %s"
            % (", ".join(sorted(rendered - documented)) or "none",
               ", ".join(sorted(documented - rendered)) or "none"),
        )
        self.assertEqual(e_rows, 1, "`E` has %d rows in the key table; index.html renders it once" % e_rows)


class AgentsPointerTests(unittest.TestCase):
    """``AGENTS.md`` is a thin pointer at ``CLAUDE.md``, never a copy (#146).

    Agents look for ``AGENTS.md`` first; copying ``CLAUDE.md`` into it would
    guarantee the drift the figure gates exist to prevent.  So the file must
    exist, name ``CLAUDE.md`` as authoritative, and carry no digit-bearing
    count claim that can rot: no suite size, no self-test total, no legend
    row count.  A bare ``\\d+`` ban would be wrong -- it would forbid the
    Python floor (``3.9``), edition markers (``§5``) and section-style
    references a pointer legitimately carries -- so only count-claim
    shapes are forbidden, each named by the noun it counts.  Word numbers
    (``three`` tiers) are not banned: the invariant list keeps them in
    words, matching how CLAUDE.md spells that tier count, and a word count
    cannot be confused with the typed figures the gates hold.
    """

    AGENTS = "AGENTS.md"

    # Count-claim shapes, noun by noun.  Versions (``3.9``), section refs
    # (``§5``, ``section 5``) and prose numbers stay allowed; a digit next
    # to one of these nouns is a duplicated figure that can rot.
    COUNT_CLAIMS = (
        r"\b\d[\d,]*\s+(?:tests?\b|modules?\b|checks?\b|results?\b|steps?\b|rows?\b|"
        r"columns?\b|call sites?\b|distinct\b)",
        r"\b\d[\d,]*\s+`?LEGEND_SPEC`?",
        r"`LEGEND_SPEC`\s+is\s+\d+",
        r"\b\d[\d,]*\s+tiers?\b",
        r"\b\d+(?:\.\d+)?\s*(?:s|ms|m|km)\b\s*$",
    )

    def _agents(self):
        with self.subTest(check="AGENTS.md exists"):
            self.assertTrue(
                os.path.exists(os.path.join(ROOT, self.AGENTS)),
                "AGENTS.md is absent, so an agent that looks for it first never finds "
                "CLAUDE.md's invariants",
            )
        return _read(self.AGENTS)

    def test_agents_pointer_names_claude_as_authoritative(self):
        text = self._agents()
        self.assertIn("CLAUDE.md", text, "AGENTS.md never names the document it points at")
        self.assertRegex(
            text,
            r"CLAUDE\.md[^.\n]{0,120}authoritative",
            "AGENTS.md never says CLAUDE.md is authoritative",
        )
        self.assertRegex(
            text,
            r"must be read first|read first|must-read-first",
            "AGENTS.md never says CLAUDE.md must be read first",
        )
        self.assertRegex(
            text,
            r"`?Key invariants[^`\n]*`?|## Key invariants",
            "AGENTS.md points at no CLAUDE.md invariants section",
        )

    def test_agents_pointer_has_no_rotting_count_claims(self):
        text = self._agents()
        for pattern in self.COUNT_CLAIMS:
            with self.subTest(pattern=pattern):
                self.assertNotRegex(
                    text,
                    pattern,
                    "AGENTS.md carries a digit-bearing count claim (%r); the pointer "
                    "exists so figures live only where the gates hold them" % pattern,
                )
        # The specific stale figures the issue names, in any grouping --
        # even without their nouns, four digits are never a pointer.
        for figure in ("571", "153", "161", "53"):
            with self.subTest(figure=figure):
                self.assertNotIn(
                    figure,
                    text,
                    "AGENTS.md repeats the %s figure; it must point, not copy" % figure,
                )

    def test_claude_notes_that_agents_points_at_it(self):
        text = _read("CLAUDE.md")
        self.assertIn(
            "AGENTS.md",
            text,
            "CLAUDE.md never notes that AGENTS.md points at it, so the pair looks "
            "accidental",
        )
        self.assertRegex(
            text,
            r"AGENTS\.md[^.\n]{0,80}points at",
            "CLAUDE.md's mention of AGENTS.md does not say it points at CLAUDE.md",
        )


class MediaScreenshotTests(unittest.TestCase):
    """The lightweight docs screenshot and the untouched heroes (#149).

    ``docs/media/`` holds the one current-UI screenshot a reader can load
    quickly (at most 300 KB, every file in it), and the README must show it.
    The hero pair at the repository root is owner-owned (checklist #10):
    this landed adding files beside it, never replacing it, so the pair is
    held byte-identical to the base it landed on. The diff half skips --
    by name, never silently -- where the checkout has no usable git
    history for that base (a shallow CI checkout cannot diff against a
    commit it does not have, and a diff against nothing proves nothing);
    the size gate runs unconditionally everywhere.
    """

    # The base the hero pair is held to. Bump only when the owner's
    # checklist (#10) decides the heroes' fate.
    HERO_BASE = "82a9bd2"
    MAX_BYTES = 307200  # 300 KB

    def _media_files(self):
        media = os.path.join(ROOT, "docs", "media")
        if not os.path.isdir(media):
            return []
        return sorted(
            os.path.relpath(os.path.join(media, name), ROOT)
            for name in os.listdir(media)
            if os.path.isfile(os.path.join(media, name))
        )

    def test_every_media_file_is_a_lightweight_screenshot_the_readme_shows(self):
        files = self._media_files()
        self.assertTrue(files, "docs/media/ holds no screenshot -- #149 added none")
        readme = _read("README.md")
        for rel in files:
            with self.subTest(file=rel):
                size = os.path.getsize(os.path.join(ROOT, rel))
                self.assertLessEqual(
                    size, self.MAX_BYTES,
                    "%s is %d bytes; the ceiling is %d (300 KB)" % (rel, size, self.MAX_BYTES),
                )
                self.assertIn(
                    os.path.basename(rel), readme,
                    "README.md never references %s" % rel,
                )

    def test_the_hero_pair_is_byte_identical_to_the_base(self):
        import subprocess

        def git(*argv):
            return subprocess.run(["git", *argv], cwd=ROOT, capture_output=True, timeout=60)

        probe = git("rev-parse", "--is-inside-work-tree")
        if probe.returncode != 0 or probe.stdout.strip() != b"true":
            self.skipTest("not a git work tree -- the hero byte-identity gate has no base to diff against")
        base = git("cat-file", "-e", self.HERO_BASE + "^{commit}")
        if base.returncode != 0:
            self.skipTest(
                "%s is not in this checkout's history (shallow?) -- hero diff unavailable" % self.HERO_BASE
            )
        diff = git("diff", self.HERO_BASE, "--", "sample-zion.gif", "sample-zion.png")
        self.assertEqual(
            diff.returncode, 0,
            "git diff against %s failed: %s" % (self.HERO_BASE, diff.stderr.decode("utf-8", "replace")),
        )
        self.assertEqual(
            diff.stdout, b"",
            "the hero pair changed against %s -- owner checklist #10 owns that decision" % self.HERO_BASE,
        )


class CommunityTemplatesTests(unittest.TestCase):
    """The .github issue/PR templates, held to the real evidence rule (#148).

    The templates require exactly the evidence the loop already counts
    (CLAUDE.md / improve.md §5): commands with exit codes,
    ``selftest --check``, plain + ``--encrypt`` builds with the leak
    probe when emit/crypto is touched, and screenshots at 1280/390 when
    the viewer is touched.  They carry no test-count or self-test
    figures, because those figures drift (issue criterion 3) -- the
    templates say "the derived total", never a number.  SECURITY.md
    (#169, needs-human) and CONTRIBUTING.md (#113) are deliberately
    absent and deliberately unpinned: pinning their absence here would
    fight the issues that own them.
    """

    TEMPLATES = os.path.join(ROOT, ".github", "ISSUE_TEMPLATE")
    PR_TEMPLATE = os.path.join(ROOT, ".github", "PULL_REQUEST_TEMPLATE.md")

    def _template(self, name):
        path = os.path.join(self.TEMPLATES, name)
        self.assertTrue(os.path.exists(path), "%s is absent -- #148 adds it" % path)
        with open(path, encoding="utf-8") as fh:
            return fh.read()

    def _pr_template(self):
        self.assertTrue(
            os.path.exists(self.PR_TEMPLATE),
            "%s is absent -- #148 adds it" % self.PR_TEMPLATE,
        )
        with open(self.PR_TEMPLATE, encoding="utf-8") as fh:
            return fh.read()

    def test_the_bug_and_feature_templates_exist_with_front_matter(self):
        # YAML issue forms carry their spec as top-level keys (name/
        # description/title/labels/body); the `---` front-matter block with
        # `about:` is the Markdown form's shape, which these are not --
        # asserting it would pin the wrong file format.
        for name, keys in (
            ("bug_report.yml", ("name:", "description:", "title:", "labels:", "body:")),
            ("feature_request.yml", ("name:", "description:", "title:", "labels:", "body:")),
        ):
            with self.subTest(template=name):
                text = self._template(name)
                for key in keys:
                    with self.subTest(key=key):
                        self.assertTrue(
                            any(line.startswith(key) for line in text.splitlines()),
                            "%s lacks the top-level %s key" % (name, key),
                        )

    def test_config_disables_blank_issues_and_links_only_real_pages(self):
        text = self._template("config.yml")
        self.assertIn("blank_issues_enabled: false", text)
        self.assertIn("contact_links:", text)
        for url in re.findall(r"https?://\S+", text):
            self.assertIn(
                url.rstrip(".,)\"'"),
                (
                    "https://denimpatel.github.io/zion/",
                    "https://github.com/DenimPatel/zion/blob/main/CLAUDE.md",
                    "https://github.com/DenimPatel/zion/blob/main/README.md",
                ),
                "config.yml links %s, which is not a page this repo serves" % url,
            )

    def test_the_pr_template_requires_the_section_5_evidence(self):
        text = self._pr_template()
        for token in (
            "Refs #",
            "exit code",
            "selftest --check",
            "--encrypt",
            "leak probe",
            "verify_city",
            "1280",
            "390",
            "vendor/",
            "generated",
            "sync_doc_numbers",
        ):
            with self.subTest(token=token):
                self.assertIn(token, text)

    def test_the_issue_templates_ask_for_the_real_fields(self):
        bug = self._template("bug_report.yml")
        for token in (
            "Expected behaviour",
            "Actual behaviour",
            "commit",
            "python3 --version",
            "minimal",
            "exit code",
        ):
            with self.subTest(template="bug_report.yml", token=token):
                self.assertIn(token, bug)
        feature = self._template("feature_request.yml")
        for token in (
            "Problem",
            "Proposed behaviour",
            "roadmap",
            "Acceptance",
        ):
            with self.subTest(template="feature_request.yml", token=token):
                self.assertIn(token, feature)

    def test_no_template_states_a_suite_or_selftest_figure(self):
        texts = {
            "bug_report.yml": self._template("bug_report.yml"),
            "feature_request.yml": self._template("feature_request.yml"),
            "config.yml": self._template("config.yml"),
            "PULL_REQUEST_TEMPLATE.md": self._pr_template(),
        }
        for name, text in texts.items():
            with self.subTest(template=name):
                self.assertIsNone(
                    re.search(r"\b\d[\d,]*\s+(?:tests|modules|steps|results)\b", text),
                    "%s states a drifting figure; say 'derived' instead" % name,
                )


if __name__ == "__main__":
    unittest.main()
