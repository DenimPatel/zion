"""Which filenames mean "test" and "configuration".

Park and non-design classification is a naming question, and the answer belongs
here rather than in whichever module happened to ask first.  ``metrics.py``
imports ``TEST_FILE_PATTERNS`` / ``CONFIG_NAMES`` / ``TEST_DIR_SEGMENTS`` from
here -- this module is the single home of the tables, kept beside the parsers
so it can be imported without pulling in the whole analysis. The direction is
acyclic: ``metrics`` already imports the ``parse`` package, while this module
imports only ``re``.

Every pattern is anchored and ends in a known extension.  Whole path *segments*
are the other half of the test test and are matched exactly, because the large
reference repository contains ``hypothesis-testing/``, ``test-zoo/`` and
``testing/``: real content directories, none of which are parks.
"""

from __future__ import annotations

import re

TEST_DIR_SEGMENTS = frozenset({"tests", "test", "__tests__", "spec", "specs", "testdata"})

TEST_FILE_PATTERNS = (
    # Python: pytest and unittest both accept either order.
    re.compile(r"^test_.*\.py$"),
    re.compile(r"^.*_test\.py$"),
    re.compile(r"^spec_.*\.py$"),
    re.compile(r"^conftest\.py$"),
    # Go's only convention.
    re.compile(r"^.*_test\.go$"),
    # Rust: an inline `#[cfg(test)]` module, or a tests/ file.
    re.compile(r"^test_.*\.rs$"),
    re.compile(r"^.*_test\.rs$"),
    # Ruby: RSpec writes _spec, minitest writes _test.
    re.compile(r"^.*_(spec|test)\.rb$"),
    re.compile(r"^(spec|test)_helper\.rb$"),
    # JVM/C#: FooTest, FooTests, FooSpec, FooIT (the failsafe suffix).
    re.compile(r"^.*(Test|Tests|Spec|Specs|IT|ITs)\.(java|kt|kts|scala|groovy|cs|groovy)$"),
    re.compile(r"^.*_(test|spec|it)\.(java|kt|kts|scala|cs|groovy)$"),
    # XCTest (swift) and Quick's Spec.
    re.compile(r"^.*(Test|Tests|Spec)\.swift$"),
    # PHPUnit and Laravel: FooTest.php, foo_test.php.
    re.compile(r"^.*(Test|Tests)\.php$"),
    re.compile(r"^.*_(test|Test)\.php$"),
    # Dart/Flutter's only convention.
    re.compile(r"^.*_test\.dart$"),
    # Elixir's ExUnit.
    re.compile(r"^.*_test\.exs$"),
    # C/C++ under googletest/catch.
    re.compile(r"^(test_.*|.*_test|.*Test)\.(c|cc|cpp|cxx|h|hpp)$"),
    # Zig.
    re.compile(r"^.*_test\.zig$"),
    # Solidity (Foundry writes Counter.t.sol), and the scripting languages.
    re.compile(r"^.*\.(t|test|spec)\.sol$"),
    re.compile(r"^.*_(test|spec)\.(lua|vim|sh)$"),
    re.compile(r"^.*_test\.(rb|js|ts|jsx|tsx|mjs|cjs)$"),
    re.compile(r"^.*\.(test|spec)\.(js|ts|jsx|tsx|mjs|cjs)$"),
)


def is_test_name(name: str) -> bool:
    """True for a basename that is a test file by convention alone.

    A file inside a ``tests/`` directory is also a test, but that is a decision
    about the path, not the name -- see ``is_test_path`` in metrics.py.
    """
    return any(pattern.match(name) for pattern in TEST_FILE_PATTERNS)


# A town hall is a folder with its own README; a "monument" in the analysis is
# a file that configures the project rather than running it.  Names only, so a
# `.github/workflows/ci.yml` is a config file wherever it sits.
CONFIG_NAMES = frozenset(
    {
        "pyproject.toml", "setup.py", "setup.cfg", "package.json", "cargo.toml",
        "go.mod", "gemfile", "rakefile", "makefile", "dockerfile", "procfile",
        ".gitignore", ".gitattributes", ".dockerignore", ".editorconfig",
        ".env", ".env.local", ".env.example", "requirements.txt",
        "requirements-dev.txt", "constraints.txt", "poetry.lock", "package-lock.json",
        "yarn.lock", "pnpm-lock.yaml", "composer.json", "build.gradle",
        "build.gradle.kts", "pom.xml", "mix.exs", "tox.ini", "noxfile.py",
        "tsconfig.json", "jsconfig.json", "webpack.config.js", "vite.config.js",
        "rollup.config.js", "babel.config.js", "_config.yml", "netlify.toml",
        "vercel.json", "renovate.json", ".prettierrc", ".eslintrc", ".editorconfig",
    }
)


def is_config_name(name: str) -> bool:
    """True for a basename that configures the project rather than running it."""
    return name.lower() in CONFIG_NAMES


# --------------------------------------------------------------------------
# Wiring (#40)
# --------------------------------------------------------------------------
#
# metrics.py imports TEST_FILE_PATTERNS, CONFIG_NAMES and TEST_DIR_SEGMENTS
# from here (the acyclic direction: metrics imports the parse package,
# filenames imports only `re`).  `is_test_path`'s directory-segment check
# stays in metrics.py; `is_test_name()` is the basename half of the same
# predicate, and `is_config_name()` is the basename test the pipeline's
# `is_config` assignment now shares.
#
# #151 exception (recorded for the history): TEST_DIR_SEGMENTS was the first
# table to move here; #40 completed the move for the other two.
