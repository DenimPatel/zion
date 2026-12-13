#!/usr/bin/env python3
"""Zion -- turn any repository into an explorable 3D city.

    python3 zion.py stats  <repo>            # text report, no 3D at all
    python3 zion.py build  <repo> [-o DIR]   # write a city
    python3 zion.py serve  <repo> --open     # build if needed, serve, open a browser
    python3 zion.py report <repo>            # architect's report (Markdown/JSON), CI gate
    python3 zion.py bench  generate          # synthetic repo for 50k testing
    python3 zion.py selftest [--check]       # derive the viewer's self-test total

Pure standard library.  No npm, no Node, no third-party packages.

Analyzing never writes into the analyzed repository: `build` and `serve` both
write to `-o DIR` when it is given and to `cache_dir_for(repo)` when it is not.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from analyzer import emit as emit_mod
from analyzer.gitmeta import read_git_index
from analyzer.layout import build_layout, choose_depth, district_counts
from analyzer.metrics import analyze
from analyzer.walk import FileWalker


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


def _validated_zion_cache(raw, default, *, unset_hint) -> str:
    """The `ZION_CACHE` contract, shared by `zion.py` and `tools/check.py` (#168).

    ``raw`` is the env value (``None`` when unset); ``default`` is what an
    unset or empty value means for the caller, and ``unset_hint`` is that
    destination spelled out for the refusal messages.  A set-but-unusable
    value is a usage error, never a silent fallback: a relative,
    whitespace-only or file-valued `ZION_CACHE` used to relocate every build
    to a cwd-dependent directory, invisibly.  `""` is unset (the historical
    `os.environ.get(...) or default` reading), an absolute path that does
    not exist yet is fine (the caller creates it), and `~` expands.
    """
    if raw is None or raw == "":
        return default
    value = raw.strip()
    if not value:
        print("error: ZION_CACHE is blank; set ZION_CACHE to an absolute directory "
              f"path, or unset it to use {unset_hint}", file=sys.stderr)
        raise SystemExit(2)
    expanded = os.path.expanduser(value)
    if not os.path.isabs(expanded):
        print(f"error: ZION_CACHE must be an absolute directory path, got {raw!r}; "
              "set ZION_CACHE to an absolute path (for example /tmp/zion-cache), "
              f"or unset it to use {unset_hint}", file=sys.stderr)
        raise SystemExit(2)
    base = os.path.abspath(expanded)
    if os.path.exists(base) and not os.path.isdir(base):
        print(f"error: ZION_CACHE is not a directory: {base}; "
              f"set ZION_CACHE to an absolute directory path, or unset it to use {unset_hint}",
              file=sys.stderr)
        raise SystemExit(2)
    return base


def _zion_cache_base() -> str:
    """Where default build output roots: `$ZION_CACHE`, else `~/.cache/zion`."""
    return _validated_zion_cache(
        os.environ.get("ZION_CACHE"),
        os.path.join(os.path.expanduser("~"), ".cache", "zion"),
        unset_hint="~/.cache/zion",
    )


def cache_dir_for(root: str) -> str:
    """Build output outside the analyzed repo, so analyzing never writes to it."""
    base = _zion_cache_base()
    slug = os.path.basename(os.path.abspath(root).rstrip("/")) or "repo"
    digest = hashlib.sha256(os.path.abspath(root).encode("utf-8")).hexdigest()[:10]
    return os.path.join(base, f"{slug}-{digest}")


def prepare_analysis(root: str, include_noise: bool, max_buildings: int | None):
    walk = FileWalker(root, include_noise=include_noise, max_buildings=max_buildings).walk()
    git = read_git_index(os.path.abspath(root), {entry.rel for entry in walk.files})
    analysis = analyze(os.path.abspath(root), walk.files, git, include_noise=include_noise)
    analysis.walk_source = walk.source
    analysis.noise_excluded = walk.noise_excluded
    analysis.truncated = walk.truncated
    return analysis


def compare_baseline(args, analysis, passphrase: str | None = None):
    """A `--compare REV` baseline summary, or None."""
    rev = getattr(args, "compare", None)
    if not rev:
        return None
    from analyzer import history

    key, keying = history.key_function(passphrase)
    old, sha = history.analyze_revision(args.repo, rev, args.include_noise, args.max_buildings)
    label = rev if rev.startswith(sha[:7]) else f"{rev} ({sha[:7]})"
    return history.summarize(old, key, keying, label=label)


def human_bytes(value: int) -> str:
    size = float(value)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:,.1f} {unit}" if unit != "B" else f"{int(size):,} B"
        size /= 1024
    return f"{size:,.1f} GB"


def human_int(value: int) -> str:
    return f"{value:,}"


# --------------------------------------------------------------------------
# The gate: which legend entries this repository's history can support
# --------------------------------------------------------------------------

# `analyzer/metrics.py::RepoFlags` writes its reasons as free prose in
# `flags.notes`, so this is where each gate names the phrase its own note
# carries.  A gate with no note of its own says so rather than disappearing.
FLAG_NOTES: dict[str, tuple[str, ...]] = {
    "authorship": ("no git history available", "single author"),
    "recency": ("no git history available", "fewer than three active commit dates"),
    "churn": ("no git history available", "too little churn history - cranes"),
    "coupling": ("no git history available", "co-change coupling disabled"),
    "age": ("all tracked files share one birth date",),
    "centrality": ("downtown disabled",),
    "hotspots": ("too little churn history for hotspots",),
    "knowledge": ("no knowledge-risk flags",),
    "imports": ("no imports resolved",),
    "layering": (),
    "codeowners": ("ownership drift disabled",),
    "tests": ("test coverage links disabled", "untested markers disabled"),
    "complexity": (),
    "delta": (),
    "defects": ("too little fix history",),
    "trend": ("trend lens off", "too little churn history for hotspots"),
    "hubs": (),
    "debt": ("debt potholes disabled",),
    "abstractness": (),
    "hiddenCoupling": (),
    "clones": (),
    "teams": (),
    "externals": ("the harbour is empty",),
    "codes": ("code notices disabled",),
}


def flag_reason(flags, name: str) -> str:
    """The note that says why this gate is off, or "" when it owes no note."""
    keyed = getattr(flags, "reasons", None)
    if isinstance(keyed, dict) and keyed.get(name):
        return str(keyed[name])
    lowered = [note.lower() for note in flags.notes]
    for hint in FLAG_NOTES.get(name, ()):
        for note, low in zip(flags.notes, lowered):
            if hint in low:
                return note
    return ""


def flag_gate(flags) -> list[tuple[str, bool]]:
    """Every `RepoFlags` gate in declaration order -- the gate, not a subset."""
    return [(name, bool(value)) for name, value in flags.to_dict().items() if name != "notes"]


# --------------------------------------------------------------------------
# stats
# --------------------------------------------------------------------------


def cmd_stats(args) -> int:
    analysis = prepare_analysis(args.repo, args.include_noise, args.max_buildings)
    layout = build_layout(analysis, args.district_depth)

    archetypes: dict[str, int] = {}
    language_stats: dict[str, dict[str, int]] = {}
    for record in analysis.files:
        archetypes[record.archetype] = archetypes.get(record.archetype, 0) + 1
        bucket = language_stats.setdefault(
            record.language, {"files": 0, "loc": 0, "rows": 0, "physical": 0, "bytes": 0}
        )
        bucket["files"] += 1
        # Lines population only (#131); a data language's rows ride in "rows".
        if record.rows is not None:
            bucket["rows"] += record.logical_loc
        elif not record.is_binary:
            bucket["loc"] += record.logical_loc
        bucket["physical"] += record.physical_lines
        bucket["bytes"] += record.size

    payload = {
        "root": analysis.root,
        "walker": analysis.walk_source,
        "files": len(analysis.files),
        "bytes": analysis.total_bytes,
        # Lines population (#131), named beside the rows total it excludes.
        "logical_loc": analysis.total_logical_loc,
        "logical_rows": analysis.total_rows,
        "physical_lines": sum(f.physical_lines for f in analysis.files),
        "noise_excluded": analysis.noise_excluded,
        "truncated": analysis.truncated,
        "district_depth": layout.depth,
        "districts": len(layout.districts),
        "district_depth_candidates": district_counts(analysis.files, 4),
        "auto_depth": choose_depth(analysis.files),
        "languages": language_stats,
        "archetypes": archetypes,
        "flags": analysis.flags.to_dict(),
        "documented_files": analysis.documented_files,
    }

    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0

    flags = analysis.flags
    print(f"Zion -- {os.path.basename(analysis.root) or analysis.root}")
    print(f"  root               {analysis.root}")
    print(f"  walker             {analysis.walk_source}"
          + (f"  ({analysis.noise_excluded} files hidden by .gitignore)" if analysis.noise_excluded else ""))
    print(f"  files              {human_int(len(analysis.files))}"
          + ("  (truncated)" if analysis.truncated else ""))
    print(f"  bytes on disk      {human_bytes(analysis.total_bytes)}")
    print(f"  physical lines     {human_int(payload['physical_lines'])}")
    print(f"  logical source     {human_int(analysis.total_logical_loc)}"
          + (f"  (+ {human_int(analysis.total_rows)} data rows)" if analysis.total_rows else ""))
    print(f"  documented         {analysis.documented_files} files "
          f"({analysis.documented_files / max(1, len(analysis.files)):.0%})")
    print(f"  districts          {len(layout.districts)} at depth {layout.depth} "
          f"(candidates {payload['district_depth_candidates']})")

    print("  languages")
    for name, bucket in sorted(language_stats.items(), key=lambda kv: -kv[1]["loc"]):
        size = (f"{bucket['rows']:>9,} rows" if bucket["rows"]
                else f"{bucket['loc']:>9,} logical")
        print(
            f"      {name:<12} {bucket['files']:>5} files  "
            f"{size}  {bucket['physical']:>9,} lines  "
            f"{human_bytes(bucket['bytes']):>10}"
        )

    print("  archetypes         " + ", ".join(
        f"{k}={v}" for k, v in sorted(archetypes.items(), key=lambda kv: -kv[1])
    ))
    gate = flag_gate(flags)
    enabled = sum(1 for _, on in gate if on)
    print(f"  legend gates      {len(gate)} flags measured, {enabled} on, {len(gate) - enabled} off")
    for name, on in gate:
        reason = "" if on else flag_reason(flags, name)
        tail = f"   {reason}" if reason else ("" if on else "   [no note from the analyzer]")
        print(f"      {name:<16}{'on' if on else 'off'}{tail}")
    for note in flags.notes:
        print(f"      note: {note}")
    arch = analysis.architecture
    if arch is not None and flags.imports:
        rules = "rules from " + arch.rules if arch.rules not in ("", "majority") else "majority direction"
        print(f"  structure          {len(arch.matrix)} folder-to-folder import pairs, "
              f"{len(arch.violations)} against the layering ({rules})")
    sources = [f for f in analysis.files if f.is_tested or f.is_untested]
    if flags.tests:
        print(f"  tests              {sum(1 for f in sources if f.is_tested)} of {len(sources)} source files "
              f"have a linked test; {sum(1 for f in sources if f.untested_risk)} risky ones do not")
    if flags.codeowners:
        print(f"  CODEOWNERS         {analysis.codeowners_path}: {sum(1 for f in analysis.files if f.owner_drift)} drifted, "
              f"{sum(1 for f in analysis.files if f.is_unowned)} unowned")
    print("  (python3 zion.py report <repo> for the full architect's report)")
    missing = [d for d in layout.districts if not d.has_readme]
    print(f"  town halls         {len(layout.districts) - len(missing)} of "
          f"{len(layout.districts)} districts have a README")
    return 0


# --------------------------------------------------------------------------
# build
# --------------------------------------------------------------------------


def resolve_passphrase(encrypt: bool) -> tuple[str | None, bool]:
    """`--encrypt`'s key: `ZION_PASSPHRASE`, else a prompt.

    Returns `(passphrase, refused)`.  A prompt with no terminal behind it -- a
    CI job, a closed stdin -- is an empty passphrase and an exit code, not a
    traceback out of `getpass`.
    """
    if not encrypt:
        return None, False
    passphrase = os.environ.get("ZION_PASSPHRASE")
    if passphrase:
        return passphrase, False
    import getpass

    try:
        passphrase = getpass.getpass("Zion passphrase: ")
    except (EOFError, KeyboardInterrupt):
        passphrase = ""
    if not passphrase:
        print("error: empty passphrase", file=sys.stderr)
        return None, True
    return passphrase, False


def cmd_build(args, passphrase: str | None = None) -> int:
    import time

    root = args.repo
    started = time.time()
    analysis = prepare_analysis(root, args.include_noise, args.max_buildings)
    layout = build_layout(analysis, args.district_depth)
    elapsed_analysis = time.time() - started

    # Output never lands in the analyzed repository: `-o DIR` when it is given,
    # the cache dir otherwise -- the same directory `serve` reads by default.
    explicit = bool(args.output)
    out_dir = args.output or cache_dir_for(root)
    # `passphrase` is the caller's resolved key (today only `serve` supplies
    # one, from its own `resolve_passphrase` call).  A caller that supplies
    # none -- the real `build` command, whose argparse namespace never carries
    # the key -- resolves here, once: `ZION_PASSPHRASE`, else the prompt.
    if args.encrypt and not passphrase:
        passphrase, refused = resolve_passphrase(True)
        if refused:
            return 2

    try:
        baseline = compare_baseline(args, analysis, passphrase if args.encrypt else None)
    except ValueError as error:
        print(f"error: --compare: {error}", file=sys.stderr)
        return 2
    options = emit_mod.EmitOptions(
        encrypt=args.encrypt,
        passphrase=passphrase,
        single_file=args.single_file,
        include_source=not args.no_source,
        baseline=baseline,
    )
    result = emit_mod.emit_city(analysis, out_dir, options, layout=layout)

    total = time.time() - started
    print(f"Zion built {os.path.basename(os.path.abspath(root)) or root}")
    print(f"  output        {out_dir}" + ("" if explicit else "  (cache dir, from cache_dir_for)"))
    print(f"  buildings     {len(analysis.files)} in {len(layout.districts)} districts")
    # #44 (IMP-043): a capped city is partial, and the manifest's disclosure
    # (`meta.truncation`) must reach the terminal too -- one line naming the
    # cap, the kept count and the selection rule, read from the very manifest
    # just written (`result.manifest`) so the printed numbers can never drift
    # from the filed ones. `dropped` is null by construction (the walker
    # discards the tail uncounted), so it renders as "tail not counted",
    # never as a measured 0. Uncapped, nothing prints: silence is the claim.
    truncation = result.manifest.get("meta", {}).get("truncation") if result.manifest else None
    if truncation and analysis.truncated:
        dropped = truncation.get("dropped")
        dropped_text = "tail not counted" if dropped is None else f"{human_int(dropped)} dropped"
        print(f"  truncation    --max-buildings cap {human_int(truncation['cap'])}: "
              f"kept {human_int(truncation['kept'])}, {dropped_text}; "
              f"keeps the first N files by repository-relative path "
              f"(alphabetically first) -- not the largest, hottest or most coupled")
    print(f"  source        {human_bytes(result.source_bytes)} of source written")
    print(f"  city size     {human_bytes(result.bytes_written)}")
    print(f"  analyze       {elapsed_analysis:.2f}s")
    print(f"  total         {total:.2f}s")
    delta = analysis.delta
    if delta:
        # The same label `zion report` prints under "## Since", and for the same
        # reason: `generated` is a build stamp carrying the writing machine's
        # offset, and no other time either command shows a reader is in anything
        # but UTC. See `analyzer.report.utc_stamp`.
        from analyzer.report import utc_stamp
        label = (
            delta["baseline"].get("label")
            or utc_stamp(delta["baseline"].get("generated", ""))
            or "the last build"
        )
        print(f"  changed       since {label}: {len(delta['added'])} added, {len(delta['removed'])} removed, "
              f"{len(delta['grown'])} grown, {len(delta['shrunk'])} shrunk")
    if args.encrypt:
        print(f"  encrypted     yes ({result.encryption_seconds:.2f}s of AES-GCM)")
    else:
        print("  encrypted     no (plain city, real labels)")
    if args.single_file:
        if result.single_file_path:
            print(f"  single file   {result.single_file_path}")
            print(f"                {result.single_file_note}")
        else:
            print(f"  single file   not produced: {result.single_file_note}")
    return 0


# --------------------------------------------------------------------------
# report
# --------------------------------------------------------------------------


def cmd_report(args) -> int:
    from analyzer import history
    from analyzer.report import (
        build_report,
        evaluate_gates,
        format_conditions,
        render_markdown,
        unknown_conditions,
    )

    # What the gate was asked to check, refused before anything is analyzed: an
    # unrecognised name cannot fail, so letting it through makes a typo in a
    # pipeline turn a gate off with nothing but a skipped line to say so.  The
    # names come from the report's own tables, so this cannot refuse a condition
    # the gate supports.  `None` means `--fail-on` was not given at all, which is
    # not an empty list: `--fail-on ""` is somebody who asked for a gate.
    requested = args.fail_on
    conditions = [c for c in (requested or "").split(",") if c.strip()]
    if requested is not None and not conditions:
        print("error: --fail-on: no condition given, so the gate would pass without checking anything",
              file=sys.stderr)
        print(f"error: accepted --fail-on conditions:\n{format_conditions()}", file=sys.stderr)
        return 2
    unknown = unknown_conditions(conditions)
    if unknown:
        for name in unknown:
            print(f"error: unknown --fail-on condition: {name}", file=sys.stderr)
        print(f"error: accepted --fail-on conditions:\n{format_conditions()}", file=sys.stderr)
        return 2

    analysis = prepare_analysis(args.repo, args.include_noise, args.max_buildings)
    layout = build_layout(analysis, args.district_depth)
    baseline = None
    try:
        baseline = compare_baseline(args, analysis)
    except ValueError as error:
        print(f"error: --compare: {error}", file=sys.stderr)
        return 2
    if baseline is None and args.baseline:
        baseline = history.load_summary(args.baseline)
        if baseline is None:
            print(f"error: --baseline: not a Zion summary: {args.baseline}", file=sys.stderr)
            return 2
    delta = history.apply_delta(analysis, baseline)
    report = build_report(analysis, layout, delta)
    failures, skipped = evaluate_gates(report, conditions)
    report["gate"] = {"conditions": conditions, "failures": failures, "unevaluated": skipped}

    text = json.dumps(report, indent=2) if args.format == "json" else render_markdown(report)
    if args.format != "json" and conditions:
        lines = ["## Gate", ""]
        lines += [f"- ❌ {f}" for f in failures] or ["- ✅ every condition passed"]
        lines += [f"- ⚠️ not evaluated: {s}" for s in skipped]
        text += "\n" + "\n".join(lines) + "\n"
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(text)
    else:
        print(text)
    if failures:
        for failure in failures:
            print(f"zion: gate failed: {failure}", file=sys.stderr)
        return 1
    return 0


# --------------------------------------------------------------------------
# serve
# --------------------------------------------------------------------------


def cmd_serve(args) -> int:
    import errno
    import http.server
    import socketserver
    import threading
    import webbrowser

    out_dir = args.output or cache_dir_for(args.repo)
    index = os.path.join(out_dir, "city.json")
    if args.no_rebuild and not os.path.exists(index):
        print(f"error: --no-rebuild and there is no {index} in {out_dir}; not serving", file=sys.stderr)
        return 2
    if not args.no_rebuild and not os.path.exists(index):
        encrypt = bool(getattr(args, "encrypt", False))
        passphrase, refused = resolve_passphrase(encrypt)
        if refused:
            return 2
        # Whatever `build` accepts, `serve` accepts: an encrypted, single-file
        # or source-free city is only reachable if these three are threaded.
        build_args = argparse.Namespace(
            repo=args.repo,
            output=out_dir,
            encrypt=encrypt,
            single_file=bool(getattr(args, "single_file", False)),
            include_noise=args.include_noise,
            district_depth=args.district_depth,
            max_buildings=args.max_buildings,
            no_source=bool(getattr(args, "no_source", False)),
            compare=args.compare,
        )
        code = cmd_build(build_args, passphrase=passphrase)
        if code != 0:
            print(f"error: build failed (exit {code}); not serving {out_dir}", file=sys.stderr)
            return code
        if not os.path.exists(index):
            print(f"error: the build wrote no {index}; not serving {out_dir}", file=sys.stderr)
            return 2

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=out_dir, **kw)

        def log_message(self, *a):  # pragma: no cover - noise control
            pass

    class Server(socketserver.ThreadingTCPServer):
        # Restarting on the same port must just work: the default leaves the
        # socket in TIME_WAIT and the next start fails with EADDRINUSE.
        allow_reuse_address = True
        daemon_threads = True

    # A port the machine will not give us is the ordinary way `serve` fails, so
    # it gets one line and a usage exit rather than a traceback: anything else
    # is a real fault and still propagates.
    host = "127.0.0.1"
    try:
        httpd = Server((host, args.port), QuietHandler)
    except OSError as error:
        if error.errno == errno.EADDRINUSE:
            print(f"error: cannot bind {host}:{args.port}: address already in use", file=sys.stderr)
            return 2
        if error.errno in (errno.EACCES, errno.EPERM):
            print(f"error: cannot bind {host}:{args.port}: permission denied "
                  f"(ports below 1024 need root; --port 0 takes any free port)", file=sys.stderr)
            return 2
        raise

    with httpd:
        url = f"http://{host}:{httpd.server_address[1]}/"
        # Flushed: a server that prints its address into a pipe (or a log file)
        # and then blocks would otherwise say nothing at all until it is killed.
        print(f"Zion serving {out_dir}", flush=True)
        print(f"  {url}", flush=True)
        if args.open:
            threading.Timer(0.4, lambda: webbrowser.open(url)).start()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nstopped")
    return 0


# --------------------------------------------------------------------------
# bench
# --------------------------------------------------------------------------


def cmd_bench(args) -> int:
    from bench import generate_repo

    target = args.dir or os.path.join(os.getcwd(), "bench", "tmp", f"repo-{args.files}")
    if args.action == "generate":
        path = generate_repo.generate(target, args.files)
        print(f"generated {args.files} files at {path}")
        return 0
    # Bare `bench` (no action) is a plan, never a generation: printing what
    # `bench generate` would write, and writing nothing, is the whole point of
    # requiring the explicit action behind a 50,000-file write.
    print(f"bench plan: {args.files} files, 40 commits at {target}")
    print(f"run `python3 zion.py bench generate --files {args.files} --dir {target}` to generate it")
    return 0


# --------------------------------------------------------------------------
# selftest: the viewer's self-test total, derived
# --------------------------------------------------------------------------

HERE = os.path.dirname(os.path.abspath(__file__))
SELFTEST_SOURCE = os.path.join(HERE, "viewer", "js", "main.js")
DOC_FILES = ("README.md", "CLAUDE.md")

# What a documented number has to look like for `--check` to hold it to the
# tree.  A line that matches an anchor is compared by value, never by position.
DOC_CLAIMS = (
    ("plain", r"results on a plain city"),
    ("encrypted", r"&rawkey=`"),
    ("distinct", r"distinct `check\(\)` names"),
    ("sites", r"call sites"),
)


def _brace_span(text: str, opening: int) -> tuple[int, int]:
    """The ``}`` matching the ``{`` at ``opening``, counting only real code.

    A bare brace count is wrong the moment a string, a comment or a
    template-literal interpolation contains a brace, and ``runSelfTest`` is full
    of detail strings and ``${...}`` interpolations. Counting those made the
    span close hundreds of lines early and silently dropped the last two
    checks from the derived total -- which is the one thing this function
    exists to prevent, since a wrong derived number is worse than no number.

    Known limit: deciding `/` from a following `/` needs to know whether it opens
    a regex or divides, which only a parser knows. The usual heuristic is used:
    a `/` after a character that cannot end an expression opens a regex. It is
    wrong only for code like `if (a) /re/.test(b)`, which `runSelfTest` does
    not contain; a failure here raises rather than guesses.
    """
    depth = 0
    index = opening
    length = len(text)
    # A `/` right after one of these cannot be division, so it opens a regex.
    # Without this, a regex like `/[^;}]/` contributes a `}` that is not code
    # and the span closes hundreds of lines early.
    before_regex = set("(,=:[!&|?{};+-*%~^<>")
    previous = ""
    while index < length:
        char = text[index]
        if char == "/" and index + 1 < length and text[index + 1] == "/":
            index = text.find("\n", index)
            if index == -1:
                break
            continue
        if char == "/" and index + 1 < length and text[index + 1] == "*":
            end = text.find("*/", index + 2)
            index = length if end == -1 else end + 2
            continue
        if char == "/" and (not previous or previous in before_regex):
            index += 1
            in_class = False
            while index < length and text[index] != "\n":
                if text[index] == "\\":
                    index += 2
                    continue
                if text[index] == "[":
                    in_class = True
                elif text[index] == "]":
                    in_class = False
                elif text[index] == "/" and not in_class:
                    break
                index += 1
            index += 1
            previous = "/"
            continue
        if char in "'\"":
            quote = char
            index += 1
            while index < length and text[index] != quote:
                index += 2 if text[index] == "\\" else 1
            index += 1
            previous = quote
            continue
        if char == "`":
            index += 1
            while index < length and text[index] != "`":
                if text[index] == "\\":
                    index += 2
                    continue
                # `${ ... }` is code, so its braces are counted, but the
                # template around it is not.
                if text[index] == "$" and index + 1 < length and text[index + 1] == "{":
                    index = _brace_span(text, index + 1)[1] + 1
                    previous = "}"
                    continue
                index += 1
            index += 1
            previous = "`"
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return opening, index
        if not char.isspace():
            previous = char
        index += 1
    raise ValueError("unbalanced braces: the self-test count cannot be derived")


def derive_self_test(source: str) -> dict:
    """Every number the viewer's self-test total is made of, from `main.js`.

    The rule `README.md` states, implemented over the whole text rather than
    one line at a time: the literal `check('name')` steps, the steps pushed
    without a call site, the steps a loop emits once per id, and the steps only
    a locked city reaches.  Two totals come out of those, and neither is typed
    anywhere.
    """
    start = source.index("async function runSelfTest()")
    opening = source.index("{", start)
    body = source[opening : _brace_span(source, opening)[1] + 1]
    names = set(re.findall(r"\bcheck\(\s*'([^']+)'", body))
    pushed = re.findall(r"results\.push\(\s*\{\s*step:\s*'([^']+)'", body)

    looped = []
    loops = list(re.finditer(r"for \(const (\w+) of \[([^\]]*)\]\)", body))
    for match in re.finditer(r"\bcheck\(\s*`([^`]+)`", body):
        earlier = [loop for loop in loops if loop.start() < match.start()]
        if not earlier:
            raise ValueError(f"a templated check with no loop over its ids: {match.group(1)}")
        variable, ids = earlier[-1].group(1), re.findall(r"'([^']+)'", earlier[-1].group(2))
        looped += [match.group(1).replace("${%s}" % variable, name) for name in ids]

    encrypted_only = set()
    branch = re.search(r"if \(encrypted\) \{", body)
    if branch is not None:
        inner = _brace_span(body, branch.end() - 1)
        encrypted_only = set(re.findall(r"\bcheck\(\s*'([^']+)'", body[inner[0] : inner[1] + 1]))
    plain = len(names) - len(encrypted_only) + len(pushed) + len(looped)
    return {
        "sites": body.count("check("),
        "distinct": len(names),
        "vault": len([name for name in names if name.startswith("vault-")]),
        "encryptedOnly": len(encrypted_only),
        "pushed": pushed,
        "looped": looped,
        "plain": plain,
        "encrypted": plain + len(encrypted_only),
    }


def cmd_selftest(args) -> int:
    try:
        with open(SELFTEST_SOURCE, encoding="utf-8") as fh:
            counts = derive_self_test(fh.read())
    except (OSError, ValueError) as error:
        print(f"error: cannot derive the self-test count: {error}", file=sys.stderr)
        return 2

    print("Zion viewer self-test -- derived from viewer/js/main.js")
    for label, value in (
        ("distinct", counts["distinct"]),
        ("call sites", counts["sites"]),
        ("vault names", counts["vault"]),
        ("encrypted only", counts["encryptedOnly"]),
        ("pushed directly", len(counts["pushed"])),
        ("loop emitted", len(counts["looped"])),
        ("plain city", counts["plain"]),
        ("encrypted city", counts["encrypted"]),
    ):
        print(f"  {label:<18}{value}")
    for name in counts["pushed"]:
        print(f"      pushed: {name}")
    print(f"      looped: {', '.join(counts['looped'])}")

    if not args.check:
        return 0

    print("")
    print("  documentation")
    stale = 0
    for name in DOC_FILES:
        path = os.path.join(HERE, name)
        try:
            with open(path, encoding="utf-8") as fh:
                lines = fh.read().split("\n")
        except OSError:  # pragma: no cover - the docs ship with the repository
            continue
        for number, line in enumerate(lines, 1):
            for key, anchor in DOC_CLAIMS:
                if not re.search(anchor, line):
                    continue
                quoted = [int(n) for n in re.findall(r"\d+", line)]
                if counts[key] in quoted:
                    print(f"      ok        {name}:{number}")
                else:
                    stale += 1
                    print(f"      MISMATCH  {name}:{number}  {key} is {counts[key]}, "
                          f"line says {' '.join(str(n) for n in quoted) or 'nothing numeric'}")
    if stale:
        print(f"  {stale} documented count(s) disagree with the tree")
    return 1 if stale else 0


# --------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------


def port_number(text: str) -> int:
    """`--port` as argparse wants it: a number in 0-65535, or a usage error.

    Checked here rather than at the bind, because a port nobody can use is
    wrong in the invocation, and `bind()` answers that with an `OverflowError`
    traceback and a 1 that means "a gate failed".  argparse already exits 2 for
    an unusable argument, which is the same code `serve` refuses with.
    """
    try:
        port = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a port number")
    if not 0 <= port <= 65535:
        raise argparse.ArgumentTypeError(f"port {port} is outside 0-65535")
    return port


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="zion", description="Turn a repository into an explorable 3D city."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("repo", help="path to the repository to analyze")
    common.add_argument("--include-noise", action="store_true",
                        help="include files ignored by .gitignore, rendered as ruins")
    common.add_argument("--district-depth", type=int, default=None,
                        help="override the automatic district depth")
    common.add_argument("--max-buildings", type=int, default=None,
                        help="cap the number of buildings (for very large repos)")

    p_stats = sub.add_parser("stats", parents=[common], help="text report, no 3D")
    p_stats.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    p_stats.set_defaults(func=cmd_stats)

    p_build = sub.add_parser("build", parents=[common], help="write a city")
    p_build.add_argument("-o", "--output", default=None, help="output directory")
    p_build.add_argument("--compare", default=None, metavar="REV",
                         help="mark what changed since REV (a tag, branch or commit) instead of the last build")
    p_build.add_argument("--encrypt", action="store_true",
                         help="encrypt the string table and floor detail (AES-256-GCM)")
    p_build.add_argument("--single-file", action="store_true",
                         help="inline everything into one city.html (small repos only)")
    p_build.add_argument("--no-source", action="store_true",
                         help="omit interior source bodies")
    p_build.set_defaults(func=cmd_build)

    p_serve = sub.add_parser("serve", parents=[common], help="build if needed and serve")
    p_serve.add_argument("-o", "--output", default=None, help="output directory")
    p_serve.add_argument("--compare", default=None, metavar="REV",
                         help="mark what changed since REV instead of the last build")
    p_serve.add_argument("--encrypt", action="store_true",
                         help="encrypt the string table and floor detail (AES-256-GCM)")
    p_serve.add_argument("--single-file", action="store_true",
                         help="inline everything into one city.html (small repos only)")
    p_serve.add_argument("--no-source", action="store_true",
                         help="omit interior source bodies")
    p_serve.add_argument("--port", type=port_number, default=8765, metavar="PORT",
                         help="port to bind on 127.0.0.1, 0-65535 (0 takes any free port)")
    p_serve.add_argument("--open", action="store_true", help="open a browser")
    p_serve.add_argument("--no-rebuild", action="store_true", help="serve the existing build")
    p_serve.set_defaults(func=cmd_serve)

    p_report = sub.add_parser("report", parents=[common], help="architect's report as Markdown or JSON; CI gate")
    p_report.add_argument("--format", choices=["md", "json"], default="md")
    p_report.add_argument("-o", "--output", default=None, help="write the report to this file")
    p_report.add_argument("--compare", default=None, metavar="REV",
                          help="compare against the repository at REV (tag, branch or commit)")
    p_report.add_argument("--baseline", default=None, metavar="FILE",
                          help="compare against a summary.json written by an earlier build")
    # The condition list is derived from `accepted_conditions()` — the same set
    # `cmd_report` refuses an unknown name against — never typed here: a second
    # copy of the vocabulary is how `--help` came to name 13 conditions while
    # the gate accepted far more. Imported here, like `cmd_report` imports it,
    # so building the parser stays free of the report's import graph until the
    # report subcommand is actually built.
    from analyzer.report import accepted_conditions

    conditions = ", ".join(sorted(accepted_conditions()))
    p_report.add_argument("--fail-on", default=None, metavar="LIST",
                          help="exit 1 when any condition holds (comma-separated): "
                               f"{conditions}, <signal>-up, new-<signal>. "
                               "Exit 2, refused before analysis (cannot start), for an unknown "
                               "condition or an empty --fail-on '' (not absent): exit 1 above "
                               "alone means the gate fired. The <signal>-up and new-<signal> "
                               "forms need --baseline or --compare.")
    p_report.set_defaults(func=cmd_report)

    p_bench = sub.add_parser("bench", help="synthetic scale benchmark")
    # No default action: a bare `bench` prints the plan and writes nothing;
    # generation needs the explicit `generate` action.
    p_bench.add_argument("action", choices=["generate"], default=None, nargs="?",
                         help="generate a synthetic repository (omit to print the plan only)")
    p_bench.add_argument("--files", type=int, default=50000,
                         help="number of files to generate (default: 50000)")
    p_bench.add_argument("--dir", default=None,
                         help="target directory (default: <cwd>/bench/tmp/repo-<files>)")
    p_bench.set_defaults(func=cmd_bench)

    p_self = sub.add_parser("selftest", help="derive the viewer's self-test total from the tree")
    p_self.add_argument("--check", action="store_true",
                        help="exit 1 when a number in README.md or CLAUDE.md disagrees with the tree")
    p_self.set_defaults(func=cmd_selftest)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
