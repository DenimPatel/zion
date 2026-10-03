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


if __name__ == "__main__":
    unittest.main()