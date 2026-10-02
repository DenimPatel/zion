"""File enumeration.

The primary strategy is deliberately *not* a hand-rolled `.gitignore`
implementation.  When the target is a git working tree we ask git for the
authoritative file set:

    git ls-files -z --cached --others --exclude-standard

That single subprocess honours nested `.gitignore` files, negations,
anchoring, `**` patterns and core.excludesFile exactly, and it is fast
(measured: 29 ms on a 357-file / 595-directory repository).  It is also the
only way the measured numbers sit right: `macro-harness` has 81 files on disk
but 28 that belong to the project, and `interactive-courses` has 718 on disk
but 357 -- the missing 360 are generated Jekyll output under `_site/`.

Hand-rolled noise rules are used only as a fallback, for a directory that is
not a git working tree.  `--include-noise` forces the disk walk on purpose so
excluded files can be rendered as ruins.

A symlink is enumerated and drawn but never read.  `git ls-files` lists a
tracked link, and both `os.path.getsize` and `open` resolve it, so following one
would measure -- and, through `emit._floor_payload`, publish -- the *target's*
text, which is allowed to live anywhere on the machine (`~/.aws/credentials`,
`~/.ssh/id_rsa`, `/etc/passwd`).

The rule is over the whole path, not the file's own name.  Reading `sub/x.py`
means reading `root/sub/x.py`, and if `sub` is a link then every byte that read
returns belongs to the target -- so `_classify` asks `crosses_symlink` whether
*any* component below the root is a link, and a path that crosses one is
non-source with **no** size at all.  Neither the target's text nor its byte
count is published, and the answer does not depend on where in the path the
link happens to sit.  Every other reader of a classified path
(`emit._readme_purpose`, `deps`, `architecture`, `owners`) asks the same
question through the same helper.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field

from .history import stage_clock

# Directories and files that are never project content.  Only consulted on the
# fallback (non-git) path, because git's own answer is strictly better.
NOISE_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "__pycache__",
        ".ipynb_checkpoints",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".tox",
        ".eggs",
        "node_modules",
        ".venv",
        "venv",
        "env",
        ".bundle",
        "vendor",
        "dist",
        "build",
        ".next",
        ".nuxt",
        ".cache",
        ".idea",
        ".vscode",
        "_site",
        ".sass-cache",
        ".jekyll-cache",
    }
)

NOISE_FILES = frozenset(
    {
        ".DS_Store",
        "Thumbs.db",
        "desktop.ini",
        ".localized",
    }
)

# Suffixes skipped on the fallback (non-git) path only.  Without a repository we
# cannot know the project's real ignore rules, so this is a conservative guess at
# editor and log droppings.
NOISE_SUFFIXES = (".log", ".tmp", ".bak", ".swp", ".swx", ".orig", ".rej", "~")

# Extensions treated as binary artefacts (monuments), independent of content.
BINARY_EXTS = frozenset(
    {
        ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".tiff", ".svgz",
        ".pdf", ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar", ".whl", ".jar",
        ".pyc", ".pyo", ".pyd", ".so", ".dylib", ".dll", ".a", ".o", ".class",
        ".exe", ".bin", ".dat", ".db", ".sqlite", ".sqlite3", ".parquet", ".arrow",
        ".npy", ".npz", ".pkl", ".pickle", ".joblib", ".h5", ".hdf5", ".pt", ".pth",
        ".onnx", ".pb", ".tflite", ".safetensors", ".ckpt", ".mp3", ".wav", ".ogg",
        ".flac", ".mp4", ".mov", ".avi", ".mkv", ".webm", ".woff", ".woff2", ".ttf",
        ".otf", ".eot", ".lockb", ".wasm",
    }
)

# Extensions that look binary but are entirely readable project text.
TEXT_EXTS = frozenset(
    {
        ".py", ".pyi", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".html", ".htm",
        ".css", ".scss", ".sass", ".less", ".json", ".jsonl", ".ndjson", ".md",
        ".markdown", ".rst", ".txt", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf",
        ".csv", ".tsv", ".sh", ".bash", ".zsh", ".fish", ".rb", ".go", ".rs", ".java",
        ".kt", ".kts", ".swift", ".c", ".h", ".cc", ".cpp", ".hpp", ".cs", ".php",
        ".scala", ".sql", ".r", ".jl", ".lua", ".pl", ".vue", ".svelte", ".xml", ".ipynb",
        ".gitignore", ".gitattributes", ".dockerignore", ".editorconfig", ".env",
        "dockerfile", "makefile", "gemfile", "rakefile", "procfile",
    }
)


@dataclass
class FileEntry:
    """One project file, ready for parsing."""

    rel: str          # POSIX-style path relative to the repo root
    abs: str          # absolute path on disk
    size: int         # bytes on disk
    ext: str          # lowercased extension including the dot ("" if none)
    name: str         # basename
    is_binary: bool
    district: str = ""  # assigned later by layout
    # This path crosses a symlink -- either it is one, or a directory above it
    # is. The building is drawn; `abs` is never opened and never stat'ed,
    # because what is behind a link is not this repository's content. See the
    # module docstring, and `crosses_symlink` for the rule.
    is_symlink: bool = False


@dataclass
class WalkResult:
    files: list[FileEntry] = field(default_factory=list)
    source: str = "unknown"      # "git" | "walk" | "walk-all"
    noise_excluded: int = 0      # files present on disk but not in the project
    total_bytes: int = 0
    truncated: bool = False      # max_buildings clipped the set


def _ext_of(name: str) -> str:
    dot = name.rfind(".")
    if dot <= 0:
        return ""
    return name[dot:].lower()


def _looks_binary(path: str) -> bool:
    """Content sniff.  A NUL byte in the first 8 KiB means binary."""
    try:
        with open(path, "rb") as fh:
            chunk = fh.read(8192)
    except OSError:
        return False
    return b"\x00" in chunk


def _link_in_path(root: str, rel: str, cache: dict) -> bool:
    """Whether a symlink stands anywhere between `root` and `rel`.

    Every component is asked, from the file itself down to its first directory,
    because the answer does not depend on which one is the link: `link/leak.py`
    is read through `link` exactly as `link` is read through itself.  A
    component that is not a plain name (`.`, `..`) fails closed for the same
    reason -- a path this walker cannot account for inside the root is not
    content it is willing to publish.

    `cache` memoises the `islink` answer per absolute path; a repository has far
    fewer directories than paths, and without it every file re-asks the
    filesystem about each of its ancestors.
    """
    path = root
    for part in rel.split("/"):
        if part in ("", ".", ".."):
            return True
        path = os.path.join(path, part)
        hit = cache.get(path)
        if hit is None:
            hit = os.path.islink(path)
            cache[path] = hit
        if hit:
            return True
    return False


def crosses_symlink(root: str, rel: str) -> bool:
    """Public form of the walker's rule, for the readers that open a path too.

    `emit._readme_purpose`, `architecture.load_rules` and `owners.load_codeowners`
    read a fixed path rather than a walked one, so they cannot inherit
    `FileEntry.is_symlink`; they ask this instead.  Same question, same answer:
    is any component of `rel` below `root` a symlink?
    """
    return _link_in_path(root, rel, {})


def _classify(root: str, rel: str, link_cache: dict | None = None) -> FileEntry | None:
    abspath = os.path.join(root, rel)
    name = rel.rsplit("/", 1)[-1]
    ext = _ext_of(name)
    cache: dict = {} if link_cache is None else link_cache
    crosses = _link_in_path(root, rel, cache)
    if crosses:
        # Drawn, never read, and never measured: `lstat` on the file itself
        # still resolves every directory above it, so even the link's own byte
        # count is the length of a path that may sit anywhere on this machine.
        # Zero is the only size that discloses nothing about the target, and it
        # keeps the height invariant unambiguous -- nothing here is bytes-on-disk.
        size = 0
        is_binary = True
    else:
        try:
            size = os.path.getsize(abspath)
        except OSError:
            return None
        if ext in BINARY_EXTS:
            is_binary = True
        elif ext in TEXT_EXTS or name.lower() in TEXT_EXTS:
            is_binary = False
        else:
            is_binary = _looks_binary(abspath)
    return FileEntry(
        rel=rel,
        abs=abspath,
        size=size,
        ext=ext,
        name=name,
        is_binary=is_binary,
        is_symlink=crosses,
    )


def _is_git_worktree(root: str) -> bool:
    probe = subprocess.run(
        ["git", "-C", root, "rev-parse", "--is-inside-work-tree"],
        capture_output=True,
        text=True,
    )
    return probe.returncode == 0 and probe.stdout.strip() == "true"


def _git_files(root: str) -> list[str] | None:
    """Authoritative project file list, or None if git cannot answer."""
    proc = subprocess.run(
        [
            "git", "-C", root, "ls-files", "-z",
            "--cached", "--others", "--exclude-standard",
        ],
        capture_output=True,
    )
    if proc.returncode != 0:
        return None
    out = proc.stdout.decode("utf-8", errors="surrogateescape")
    return [p for p in out.split("\0") if p]


def _disk_walk(root: str, include_noise: bool, follow_symlinks: bool = False) -> list[str]:
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=follow_symlinks):
        if not include_noise:
            dirnames[:] = [d for d in dirnames if d not in NOISE_DIRS]
        else:
            dirnames[:] = [d for d in dirnames if d != ".git"]
        dirnames.sort()
        for fn in sorted(filenames):
            if not include_noise and fn in NOISE_FILES:
                continue
            if not include_noise and fn.endswith(NOISE_SUFFIXES):
                continue
            full = os.path.join(dirpath, fn)
            if os.path.islink(full) and not follow_symlinks:
                continue
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            found.append(rel)
    return found


class FileWalker:
    """Enumerate the files that belong to a project.

    Parameters
    ----------
    root: directory to analyze.
    include_noise: walk the raw filesystem instead of asking git, so that
        ignored files (build output, caches, sessions) are included.  This is
        the documented way to render the excluded set as ruins.
    max_buildings: stop after this many files; the caller reports truncation.
    """

    def __init__(self, root: str, include_noise: bool = False, max_buildings: int | None = None):
        self.root = os.path.abspath(root)
        if not os.path.isdir(self.root):
            raise NotADirectoryError(f"not a directory: {self.root}")
        self.include_noise = include_noise
        self.max_buildings = max_buildings

    def walk(self) -> WalkResult:
        # The walk is the first stage of every build, so it is where the build's
        # stage clock starts: a new walk is a new build, and the seconds the
        # next stages spend are then this build's and not the last one's.
        stage_clock().reset()
        with stage_clock().measure("walk"):
            return self._walk()

    def _walk(self) -> WalkResult:
        result = WalkResult()
        rels: list[str] | None = None
        if not self.include_noise and _is_git_worktree(self.root):
            rels = _git_files(self.root)
            if rels is not None:
                result.source = "git"

        if rels is None:
            rels = _disk_walk(self.root, include_noise=self.include_noise)
            result.source = "walk-all" if self.include_noise else "walk"

        # Count what the project's own ignore rules hid, for the stats report.
        # The raw walk excludes only `.git`, so this is "everything that is on
        # disk minus everything that belongs to the project".
        if result.source == "git":
            everything = _disk_walk(self.root, include_noise=True)
            result.noise_excluded = max(0, len(everything) - len(rels))

        entries: list[FileEntry] = []
        link_cache: dict = {}
        for rel in rels:
            if rel.startswith("../") or os.path.isabs(rel):
                continue
            entry = _classify(self.root, rel, link_cache)
            if entry is not None:
                entries.append(entry)

        entries.sort(key=lambda e: e.rel)
        if self.max_buildings is not None and len(entries) > self.max_buildings:
            entries = entries[: self.max_buildings]
            result.truncated = True

        result.files = entries
        result.total_bytes = sum(e.size for e in entries)
        return result
