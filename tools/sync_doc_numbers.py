#!/usr/bin/env python3
"""Rewrite the suite-size figures the documents state to what the tree holds.

`tests/test_docs.py::DocumentedNumbersTests` fails whenever `README.md` or
`CLAUDE.md` states a test or module count the tree no longer has, which is
right: a stale figure is a wrong document.  But every change that adds a test
then has to edit the same three numbers by hand, and forgetting one turns a
correct change into a red suite and a whole re-verification.  This tool makes
the documents agree with the tree in one step.

It never decides what a figure *should* look like.  The patterns it rewrites
are imported from `tests/test_docs.py` (`SUITE_SIZE`, `SUITE_SIZE_BARE`,
`DOC_FILES`), so the tool and the gate cannot disagree about which text is a
figure, and the count is the one discovery would collect.

The viewer's self-test figures are *not* rewritten: their lines often quote
several numbers, so which one to replace is a judgement, and
`python3 zion.py selftest --check` already names each stale line.

usage:
    python3 tools/sync_doc_numbers.py           # rewrite stale figures, list each change
    python3 tools/sync_doc_numbers.py --check   # change nothing; exit 1 if any figure is stale

Standard library only; Python 3.9+.
"""

from __future__ import annotations

import argparse
import ast
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _gate():
    """The documented-numbers gate's own definitions, imported, never copied."""
    tests = os.path.join(ROOT, "tests")
    for path in (tests, ROOT):
        if path not in sys.path:
            sys.path.insert(0, path)
    import test_docs  # noqa: E402  (needs tests/ on sys.path, like discovery)

    return test_docs.SUITE_SIZE, test_docs.SUITE_SIZE_BARE, test_docs.DOC_FILES


def suite_size(root: str = ROOT) -> tuple[int, int]:
    """``(tests, modules)`` under ``root/tests`` as discovery collects them.

    The same rule as `tests/test_docs.py::_suite_size` (test methods defined on
    a class, one module per ``test_*.py``), taking a root so the tool can be
    exercised on a scratch tree.  `tests/test_sync_doc_numbers.py` holds the two
    to the same answer on this repository.
    """
    paths = sorted(glob.glob(os.path.join(root, "tests", "test_*.py")))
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


def _format_like(old: str, value: int) -> str:
    """Keep the document's own digit grouping: ``1,204`` stays grouped."""
    return f"{value:,}" if "," in old else str(value)


def _rewrite(text: str, pattern: str, values: tuple[int, ...]) -> tuple[str, list[tuple[int, str, str]]]:
    """Replace each capture group of each match with ``values`` in order.

    Returns the new text and ``(line, old, new)`` for every match that changed.
    """
    changes = []
    out = []
    last = 0
    for match in re.finditer(pattern, text):
        groups = match.groups()
        replaced = text[match.start():match.end()]
        # Splice from the right so earlier group offsets stay valid.
        for index in range(len(groups), 0, -1):
            start = match.start(index) - match.start()
            end = match.end(index) - match.start()
            new = _format_like(groups[index - 1], values[index - 1])
            replaced = replaced[:start] + new + replaced[end:]
        if replaced != match.group(0):
            line = text.count("\n", 0, match.start()) + 1
            changes.append((line, match.group(0), replaced))
        out.append(text[last:match.start()])
        out.append(replaced)
        last = match.end()
    out.append(text[last:])
    return "".join(out), changes


def sync(root: str = ROOT, write: bool = True) -> list[tuple[str, int, str, str]]:
    """Bring every documented suite size under ``root`` to the tree's figure.

    Returns ``(document, line, old, new)`` per stale figure; writes only when
    ``write`` is true and something changed.
    """
    size, bare, documents = _gate()
    tests, modules = suite_size(root)
    stale = []
    for name in documents:
        path = os.path.join(root, name)
        try:
            with open(path, encoding="utf-8") as fh:
                original = fh.read()
        except OSError:
            continue
        text, first = _rewrite(original, size, (tests, modules))
        text, second = _rewrite(text, bare, (tests,))
        for line, old, new in first + second:
            stale.append((name, line, old, new))
        if write and text != original:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
    return stale


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="change nothing; exit 1 if a figure is stale")
    parser.add_argument("--root", default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    tests, modules = suite_size(args.root)
    stale = sync(args.root, write=not args.check)
    verb = "stale" if args.check else "rewrote"
    for name, line, old, new in stale:
        print(f"  {verb}  {name}:{line}  {old!r} -> {new!r}")
    if not stale:
        print(f"documented suite size matches the tree: {tests} tests in {modules} modules")
        return 0
    if args.check:
        print(f"{len(stale)} documented figure(s) disagree with the tree ({tests} tests in {modules} modules)")
        return 1
    print(f"{len(stale)} figure(s) now read {tests} tests in {modules} modules")
    return 0


if __name__ == "__main__":
    sys.exit(main())
