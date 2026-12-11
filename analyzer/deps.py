"""External trade: the third-party packages a repository leans on.

`metrics._finalize_downtown` resolves imports that point at files in the
repository. Everything left over is trade with the outside world: the
standard library (not interesting) and third-party packages (very
interesting to an architect -- which parts depend on which libraries, and
whether the manifests say so).

Two ecosystems are read, because they are the two whose imports the parsers
collect: Python (`import x`, from `python_ast`) against `requirements*.txt` and
`pyproject.toml`, and JavaScript/TypeScript (bare specifiers, from `brace`)
against `package.json`. For each package: how many files import it and from
how many folders, and whether a manifest declares it. Per ecosystem, and only
when that ecosystem has a manifest at all:

- **undeclared**: imported but not declared -- it works on the author's machine;
- **unused**: declared but never imported -- dead weight, or a plugin/CLI
  loaded by name (so this is a question, never a verdict).

Manifests are read, never written. Tests count as importers: a package only
the tests use is still used, and belongs in the dev dependencies. Tools that
are run rather than imported (linters, test runners, bundlers, servers) are
never called unused.
"""

from __future__ import annotations

import fnmatch
import functools
import json
import os
import re
import sys
from dataclasses import dataclass, field

from .health import is_vendored

MAX_PACKAGES = 40

# Import name -> distribution name, for the common packages where they differ.
PY_ALIASES = {
    "yaml": "pyyaml", "pil": "pillow", "sklearn": "scikit-learn", "bs4": "beautifulsoup4",
    "cv2": "opencv-python", "dateutil": "python-dateutil", "jwt": "pyjwt", "dotenv": "python-dotenv",
    "attr": "attrs", "openssl": "pyopenssl", "crypto": "pycryptodome", "magic": "python-magic",
    "serial": "pyserial", "git": "gitpython", "docx": "python-docx", "pptx": "python-pptx",
    "zmq": "pyzmq", "skimage": "scikit-image", "google.protobuf": "protobuf", "multipart": "python-multipart",
    "jose": "python-jose", "slugify": "python-slugify", "psycopg2": "psycopg2-binary",
}
NODE_BUILTINS = {
    "assert", "async_hooks", "buffer", "child_process", "cluster", "console", "constants", "crypto", "dgram",
    "diagnostics_channel", "dns", "domain", "events", "fs", "http", "http2", "https", "inspector", "module", "net",
    "os", "path", "perf_hooks", "process", "punycode", "querystring", "readline", "repl", "stream",
    "string_decoder", "sys", "timers", "tls", "trace_events", "tty", "url", "util", "v8", "vm", "wasi",
    "worker_threads", "zlib",
}
# `sys.stdlib_module_names` is Python 3.10+; the fallback keeps a 3.9/3.10 build
# from mistaking the standard library for third-party trade.
_FALLBACK_STDLIB = {
    "abc", "argparse", "array", "ast", "asyncio", "base64", "binascii", "bisect", "builtins", "bz2",
    "calendar", "cmath", "codecs", "collections", "concurrent", "configparser", "contextlib", "copy", "csv",
    "ctypes", "dataclasses", "datetime", "decimal", "difflib", "dis", "email", "enum", "errno", "fnmatch",
    "fractions", "ftplib", "functools", "gc", "getpass", "gettext", "glob", "gzip", "hashlib", "heapq",
    "hmac", "html", "http", "importlib", "inspect", "io", "ipaddress", "itertools", "json", "keyword",
    "linecache", "locale", "logging", "lzma", "math", "mimetypes", "multiprocessing", "numbers", "operator",
    "os", "pathlib", "pickle", "pkgutil", "platform", "plistlib", "pprint", "queue", "random", "re",
    "readline", "secrets", "select", "selectors", "shelve", "shlex", "shutil", "signal", "site", "smtplib",
    "socket", "socketserver", "sqlite3", "ssl", "stat", "statistics", "string", "struct", "subprocess", "sys",
    "sysconfig", "tarfile", "tempfile", "textwrap", "threading", "time", "timeit", "token", "tokenize",
    "traceback", "tracemalloc", "types", "typing", "unicodedata", "unittest", "urllib", "uuid", "venv",
    "warnings", "wave", "weakref", "webbrowser", "xml", "xmlrpc", "zipfile", "zipimport", "zlib", "zoneinfo",
}
# What 3.10, 3.11 and 3.12 added on top of the 3.9 set.  (3.12 added no new
# top-level module: it removed distutils, imp, asynchat, asyncore and smtpd.)
# `_asyncio` is a private C module of the 3.10+ set, and `graphlib`/`tomllib`
# are the public ones a 3.9 fallback most often mistakes for third-party trade.
_LATER_STDLIB = {
    "aifc", "asynchat", "asyncore", "audioop", "cgitb", "chunk", "crypt", "graphlib",
    "imghdr", "mailcap", "msilib", "nis", "nntplib", "ossaudiodev", "pipes", "smtpd",
    "sndhdr", "spwd", "sunau", "telnetlib", "tomllib", "uu", "xdrlib", "_asyncio",
}
_stdlib = getattr(sys, "stdlib_module_names", None)
# Every builtin C module is standard library on any interpreter, so a 3.9/3.10
# build gets the private names (`_abc`, `_io`, `_sre`, ...) for free.  The live
# set, when present, is unioned with both fallbacks rather than replacing
# them: a 3.12 interpreter no longer lists `asynchat`/`asyncore`/`smtpd`, but a
# target repo pinned to an older interpreter still imports them as standard
# library, not trade.
PY_STDLIB = (
    (
        set(_stdlib)
        | _FALLBACK_STDLIB
        | _LATER_STDLIB
        | set(sys.builtin_module_names)
    )
    if _stdlib is not None
    else _FALLBACK_STDLIB | _LATER_STDLIB | set(sys.builtin_module_names)
) | {"__future__"}
# Namespace packages whose distribution name is the first three segments.
PY_NAMESPACES = {"google", "azure"}
# Declared to be run, not imported: never "unused".
TOOLS = (
    "pytest*", "black", "ruff", "flake8*", "mypy", "isort", "pre-commit", "coverage", "tox", "nox", "pylint",
    "sphinx*", "twine", "build", "wheel", "setuptools*", "pip", "hatch*", "poetry*", "flit*", "uvicorn",
    "gunicorn", "ipykernel", "jupyter*", "eslint*", "@eslint/*", "prettier*", "typescript", "@types/*",
    "types-*", "jest*", "vitest", "webpack*", "vite", "@vitejs/*", "babel*", "@babel/*", "ts-node", "tsx",
    "nodemon", "husky", "lint-staged", "rollup*", "@rollup/*", "esbuild", "concurrently", "rimraf",
    "@typescript-eslint/*", "stylelint*", "postcss*", "autoprefixer", "tailwindcss", "playwright",
    "@playwright/*", "cypress",
)


@functools.lru_cache(maxsize=65536)
def normalize(name: str) -> str:
    """PEP 503 normalisation, also good enough to compare npm names."""
    return re.sub(r"[-_.]+", "-", name.strip()).lower()


@dataclass
class Package:
    name: str
    ecosystem: str  # "python" | "npm"
    files: set[str] = field(default_factory=set)
    declared: bool = False


# --------------------------------------------------------------------------
# Manifests
# --------------------------------------------------------------------------

_REQ_LINE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def _requirements(text: str) -> set[str]:
    names = set()
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or line.startswith(("-", "git+", "http:", "https:")):
            continue
        match = _REQ_LINE.match(line)
        if match:
            names.add(normalize(match.group(1)))
    return names


def _pyproject(text: str) -> set[str]:
    try:
        import tomllib
    except ImportError:  # tomllib is Python 3.11+; this repo supports 3.9
        return _pyproject_regex(text)["names"]
    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, ValueError):
        # A malformed file (a missing comma, say) must not declare nothing:
        # that would make every imported package read as undeclared. The
        # regex reader is best-effort by design and salvages what it can.
        # An empty yet valid file never reaches here -- it parses fine and
        # yields the empty set through the success path below.
        return _pyproject_regex(text)["names"]
    names: set[str] = set()
    project = data.get("project") or {}
    specs = list(project.get("dependencies") or [])
    optional = project.get("optional-dependencies") or {}
    for group in (optional.values() if isinstance(optional, dict) else []):
        specs.extend(s for s in (group or []) if isinstance(s, str))
    # PEP 735 allows `[dependency-groups]` as a table or as an array of tables;
    # a real parser reads both shapes, so neither may raise here.
    groups = data.get("dependency-groups") or []
    if isinstance(groups, dict):
        groups = list(groups.values())
    for group in groups:
        entries = group.get("dependencies") or [] if isinstance(group, dict) else group or []
        specs.extend(s for s in entries if isinstance(s, str))
    for spec in specs:
        if isinstance(spec, str):
            match = _REQ_LINE.match(spec)
            if match:
                names.add(normalize(match.group(1)))
    poetry = (data.get("tool") or {}).get("poetry") or {}
    tables = [poetry.get("dependencies") or {}, poetry.get("dev-dependencies") or {}]
    for group in (poetry.get("group") or {}).values():
        tables.append((group or {}).get("dependencies") or {})
    for table in tables:
        names.update(normalize(key) for key in table if key.lower() != "python")
    return names


# --------------------------------------------------------------------------
# pyproject.toml without tomllib
# --------------------------------------------------------------------------
# This is a regex reader, not a TOML parser, and does not pretend to be one: it
# reads the four tables that carry dependencies -- `[project].dependencies`, the
# `[project.optional-dependencies]` groups, the PEP 735 `[dependency-groups]`
# and `[tool.poetry]` -- and leaves everything else alone.  A malformed file
# must not be able to fail the build, so every step is best-effort: whatever is
# understood is returned and the rest is skipped.
_TOML_TABLE = re.compile(r"^\s*\[\[?\s*([^\[\]]+?)\s*\]\]?\s*(?:#.*)?$")
_TOML_PAIR = re.compile(r"^\s*(.+?)\s*=\s*(.*)$")
_TOML_STRING = re.compile(r'"""(.*?)"""|"(?:[^"\\]|\\.)*"|\'[^\']*\'', re.DOTALL)
_TOML_BARE_KEY = re.compile(r"^[A-Za-z0-9_.\-]+$")
# `name = ["a", "b"]` inside a one-line inline table (`optional-dependencies`).
_TOML_INLINE_GROUP = re.compile(r"([A-Za-z0-9_.\-]+)\s*=\s*\[([^\]]*)\]")


def _toml_key(raw: str) -> str:
    """A table or key name, unquoted; "" when it is not one we can read."""
    key = raw.strip()
    if len(key) > 1 and key[0] == key[-1] and key[0] in "\"'":
        key = key[1:-1].strip()
    return key if _TOML_BARE_KEY.match(key) else ""


def _toml_strings(text: str) -> list[str]:
    """Every string literal in `text`, with the quotes off."""
    out: list[str] = []
    for match in _TOML_STRING.finditer(text):
        raw = match.group(1)
        if raw is None:
            raw = match.group(0)[1:-1]
        out.append(raw)
    return out


def _brackets(value: str) -> int:
    """Unclosed `[` count: 0 once a multi-line array is complete."""
    return value.count("[") - value.count("]")


def _add_specs(names: set[str], text: str) -> None:
    """Requirement strings -> distribution names, markers and extras and all.

    `_REQ_LINE` stops at the first character that cannot be part of a name, so
    `requests[socks]>=2` and `tomli; python_version < "3.11"` both name the
    distribution they declare.  An inline table is not a requirement, so
    everything from its opening brace on is another entry's business (PEP 735's
    `{include-group = "lint"}` is a reference, not a distribution).
    """
    for spec in _toml_strings(text.split("{", 1)[0]):
        match = _REQ_LINE.match(spec)
        if match:
            names.add(normalize(match.group(1)))


def _is_poetry_table(table: tuple[str, ...]) -> bool:
    """`[tool.poetry.dependencies]`, `[...dev-dependencies]`, a group."""
    if table[:3] in (("tool", "poetry", "dependencies"), ("tool", "poetry", "dev-dependencies")):
        return True
    return table[:3] == ("tool", "poetry", "group") and table[4:5] == ("dependencies",)


def _is_spec_table(table: tuple[str, ...], key: str) -> bool:
    """A table whose values are requirement strings rather than names."""
    if table[:2] == ("project", "optional-dependencies"):
        return True
    if table[:1] == ("dependency-groups",):
        return True
    return table == ("project",) and key in (
        "dependencies", "dev-dependencies", "optional-dependencies", "requires",
    )


def _pyproject_regex(text: str) -> dict:
    """`{"names": set[str], "requires_python": str}` read with regexes.

    `requires_python` is read so it is never mistaken for a dependency (it is
    the same reason the poetry tables skip their `python` entry).  Never raises.
    """
    names: set[str] = set()
    requires = ""
    table: tuple[str, ...] = ()
    pending: tuple[str, ...] | None = None  # the multi-line array being collected
    buffer = ""
    for raw in text.splitlines():
        if pending is not None:
            # Inside an array: comment lines are the only ones to skip, and only
            # a string literal could hide one (documented, not defended against).
            if not raw.strip() or raw.strip().startswith("#"):
                continue
            buffer += " " + raw.strip()
            if _brackets(buffer) <= 0:
                _add_specs(names, buffer)
                pending, buffer = None, ""
            continue
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        header = _TOML_TABLE.match(line)
        if header:
            if pending is not None:  # the array never closed: keep what it had
                _add_specs(names, buffer)
                pending, buffer = None, ""
            table = tuple(_toml_key(part) for part in header.group(1).split("."))
            continue
        pair = _TOML_PAIR.match(line)
        if not pair:
            continue
        key = _toml_key(pair.group(1))
        if not key:
            continue
        value = pair.group(2).strip()
        if table == ("project",) and key == "requires-python":
            requires = value.strip("\"'")
            continue
        if _is_poetry_table(table):
            # Poetry writes `name = "^1.2"`, `name = {version = "^1.2"}` or
            # `name = ["^1.2", "!=1.3"]`: the key is always the distribution.
            if key.lower() not in ("python", "requires-python"):
                names.add(normalize(key))
            continue
        if _is_spec_table(table, key):
            if value.startswith("{"):
                for group in _TOML_INLINE_GROUP.finditer(value):
                    _add_specs(names, group.group(2))
            elif value.startswith("["):
                if _brackets(value) <= 0:
                    _add_specs(names, value)
                else:
                    pending, buffer = table + (key,), value
    return {"names": names, "requires_python": requires}


def _package_json(text: str) -> set[str]:
    try:
        data = json.loads(text)
    except ValueError:
        return set()
    if not isinstance(data, dict):
        return set()
    names: set[str] = set()
    for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        table = data.get(key)
        if isinstance(table, dict):
            names.update(normalize(k) for k in table)
    return names


def _read(path: str, limit: int = 2_000_000) -> str:
    try:
        with open(path, "rb") as fh:
            return fh.read(limit).decode("utf-8", errors="replace")
    except OSError:
        return ""


def _manifests(files) -> tuple[dict[str, set[str]], list[str]]:
    """Declared names per ecosystem, and the manifest paths that declared them.

    A symlink named like a manifest is skipped rather than read: a link to some
    other project's `package.json` would put that project's dependencies in this
    city's harbour, which is the same leak `walk._classify` stops for source and
    the same rule it stops it with -- a symlink is drawn, never opened.
    """
    declared: dict[str, set[str]] = {}
    paths: list[str] = []
    for record in files:
        if is_vendored(record.rel) or "node_modules/" in record.rel or record.is_symlink:
            continue
        name = record.name.lower()
        if name.startswith("requirements") and name.endswith((".txt", ".in")):
            ecosystem, names = "python", _requirements(_read(record.abspath))
        elif name == "pyproject.toml":
            ecosystem, names = "python", _pyproject(_read(record.abspath))
        elif name == "package.json":
            ecosystem, names = "npm", _package_json(_read(record.abspath))
        else:
            continue
        declared.setdefault(ecosystem, set()).update(names)
        paths.append(record.rel)
    return declared, sorted(paths)


# --------------------------------------------------------------------------
# Imports
# --------------------------------------------------------------------------


def _local_names(files) -> set[str]:
    """Every folder and module name in the repository: an import of one of
    these is this repository's own code (a `src/` layout, a sibling package),
    never a third-party package."""
    raw: set[str] = set()
    for record in files:
        parts = record.rel.split("/")
        raw.update(parts[:-1])
        raw.add(os.path.splitext(parts[-1])[0])
    raw.discard("")
    return {normalize(name) for name in raw}


def _python_package(spec: str, local: set[str]) -> str:
    if not spec or spec.startswith("."):
        return ""
    parts = spec.split(".")
    top = parts[0]
    if top in PY_STDLIB or normalize(top) in local:
        return ""
    if top in PY_NAMESPACES and len(parts) >= 3:
        return normalize(".".join(parts[:3]))
    two = ".".join(parts[:2]).lower()
    return PY_ALIASES.get(two) or PY_ALIASES.get(top.lower()) or top


def _npm_package(name: str, local: set[str]) -> str:
    if not name or name.startswith(("node:", "@/", "~", "#")):
        return ""
    if name in NODE_BUILTINS or normalize(name) in local:
        return ""
    return name


def finalize_deps(analysis) -> None:
    """Fill every file's `packages` and `analysis.externals`."""
    files = analysis.files
    local = _local_names(files)
    packages: dict[tuple[str, str], Package] = {}

    for record in files:
        # A vendored bundle is not this repository's trade: webpack's runtime in
        # `*.min.js` would otherwise show up as a package the author chose.
        if is_vendored(record.rel):
            record.packages = []
            continue
        found: list[tuple[str, str]] = []
        if record.language == "python":
            for spec in record.raw_imports:
                name = _python_package(spec, local)
                if name:
                    found.append(("python", name))
        for name in record.packages:  # bare specifiers from the brace parser
            name = _npm_package(name, local)
            if name:
                found.append(("npm", name))
        names: list[str] = []
        for ecosystem, name in found:
            key = (ecosystem, normalize(name))
            if key not in packages:
                packages[key] = Package(name=name, ecosystem=ecosystem)
            packages[key].files.add(record.rel)
            if name not in names:
                names.append(name)
        record.packages = names

    declared, manifests = _manifests(files)
    undeclared: list[str] = []
    for (ecosystem, key), package in packages.items():
        package.declared = key in declared.get(ecosystem, ())
        # Only an ecosystem with a manifest can be missing something from it.
        if ecosystem in declared and not package.declared:
            undeclared.append(package.name)
    imported = {key for key in packages}
    unused = sorted(
        name
        for ecosystem, names in declared.items()
        for name in names
        if (ecosystem, name) not in imported
        and not any(fnmatch.fnmatch(name, pattern) for pattern in TOOLS)
    )

    ranked = sorted(packages.values(), key=lambda p: (-len(p.files), p.name.lower()))
    # `total` was the population and the table was its first `MAX_PACKAGES`, but
    # nothing said so in `externals` itself, so a consumer reading the list had
    # to know the constant to know whether the list was whole.
    # `packagesTruncated` is what fell off -- 0 when the cap did not bite, which
    # is the positive statement that the table is the whole population. The
    # key is spelled the way `report.py` reads it (`ext.get
    # ("packagesTruncated")`); it is the one camelCase key in a dictionary that
    # is otherwise snake_case, which is an inconsistency rather than a choice.
    analysis.externals = {
        "packages": [
            {
                "name": p.name,
                "ecosystem": p.ecosystem,
                "files": len(p.files),
                "folders": len({f.rsplit("/", 1)[0] if "/" in f else "" for f in p.files}),
                "declared": p.declared,
            }
            for p in ranked[:MAX_PACKAGES]
        ],
        "total": len(packages),
        "packagesTruncated": max(0, len(packages) - MAX_PACKAGES),
        "undeclared": sorted(undeclared, key=str.lower),
        "unused": unused,
        "manifests": manifests,
    }
    analysis.flags.externals = bool(packages)
    if not packages:
        analysis.flags.notes.append("No third-party package imports found - the harbour is empty.")
