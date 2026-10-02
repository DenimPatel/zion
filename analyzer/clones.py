"""Clone twins: files that share a substantial block of near-identical code.

Copy-and-paste is how duplicated logic starts, and duplicated logic is how a
fix lands in one place and not the other. This finds it with the standard
document-fingerprinting technique (winnowing, as used by MOSS), in pure
standard library:

1. **Normalise** each line: strip whitespace, drop blank and comment-only
   lines, replace every string and number literal with a placeholder and every
   identifier that is not a keyword with ``I``. A renamed variable is still a
   copy; a reformatted file is still a copy.
2. **Hash k-grams** of consecutive normalised lines (``K_LINES``), skipping the
   trivial lines (a lone ``}``, ``return I``) that every file shares.
3. **Winnow**: keep the minimum hash of every window of ``WINDOW`` k-grams.
   Any shared run of at least ``K_LINES + WINDOW - 1`` lines is guaranteed to
   produce at least one shared fingerprint.
4. **Pair** files through an inverted index (fingerprint -> files), ignoring
   fingerprints so common they are boilerplate, and call two files twins when
   they share at least half of the smaller one's fingerprints, or a long run
   outright.

Tests, vendored code and non-code files are left out: a test suite is
repetitive by design, and a vendored copy is not this repository's to merge.
"""

from __future__ import annotations

import re
import zlib

K_LINES = 6
WINDOW = 4
MAX_SOURCE_BYTES = 400_000  # a generated blob is not a copy-paste candidate
MIN_LINE_CHARS = 6  # normalised lines shorter than this carry no identity
BOILERPLATE_FILES = 12  # a fingerprint in more files than this is an idiom
SHARE_RATIO = 0.5
SHARE_ABSOLUTE = 12
MAX_PARTNERS = 8
# A heavily idiomatic repository can make every fingerprint a pair with every
# other: the fan-out cap bounds one fingerprint, not the whole set. The rank and
# the count are kept, the tail is dropped, and how many pairs that was is
# recorded on the analysis (emit turns it into a note).
MAX_PAIRS = 600
# Files too large to fingerprint, listed so the city can say why they are blank
# instead of silently showing nothing.
OVERSIZED_LIMIT = 20

_KEYWORDS = frozenset(
    """
    and as assert async await break case catch class const continue def default del do elif else
    enum except export extends final finally fn for from func function go if impl import in
    interface is lambda let loop match mod new nil none not null or package pass private protected
    pub public raise return self static struct super switch this throw throws trait try type
    typeof use var void while with yield true false True False None
    """.split()
)
# The keywords of the other brace languages, so a keyword-named identifier (a
# Go `range` loop variable, a Java `record`, a C# `var`) is not folded to `I` in
# one language and kept in another: the same copied block would then fingerprint
# differently from itself.  `keywords_for` picks a language's table; each one
# already carries `_KEYWORDS`, and `parse_text` names the language it just
# parsed, so every file is normalised with its own table rather than the shared
# one.  Languages with no table here (css, json, …) fall back to `_KEYWORDS`,
# which is the right default for them: they have no keywords of their own.
_LANGUAGE_KEYWORDS = {
    "go": """
        break case chan const continue default defer else fallthrough for func go goto if import
        interface map package range return select struct switch type var nil true false iota
    """,
    "rust": """
        as async await break const continue crate dyn else enum extern false fn for if impl in let
        loop match mod move mut pub ref return self Self static struct super trait true type unsafe
        use where while async_await
    """,
    "java": """
        abstract assert boolean break byte case catch char class const continue default do double else
        enum extends final finally float for goto if implements import instanceof int interface long
        native new package private protected public return short static strictfp super switch
        synchronized this throw throws transient try void volatile while true false null var record
        sealed permits yield
    """,
    "c": """
        auto break case char const continue default do double else enum extern float for goto if
        inline int long register restrict return short signed sizeof static struct switch typedef
        union unsigned void volatile while NULL size_t
    """,
    "cpp": """
        alignas alignof and asm auto bool break case catch char class const constexpr continue
        decltype default delete do double dynamic_cast else enum explicit export extern false float
        for friend goto if inline int long mutable namespace new noexcept nullptr operator or private
        protected public register reinterpret_cast return short signed sizeof static static_cast
        struct switch template this throw true try typedef typeid typename union unsigned using
        virtual void volatile while wchar_t size_t
    """,
    "csharp": """
        abstract as base bool break byte case catch char checked class const continue decimal default
        delegate do double else enum event explicit extern false finally fixed float for foreach goto
        if implicit in int interface internal is lock long namespace new null object operator out
        override params private protected public readonly ref return sbyte sealed short sizeof
        stackalloc static string struct switch this throw true try typeof uint ulong unchecked
        unsafe ushort using var virtual void volatile while
    """,
    "php": """
        abstract and array as break callable case catch class clone const continue declare default do
        echo else elseif empty enddeclare endfor endforeach endif endswitch endwhile enum extends final
        finally fn for foreach function global goto if implements include include_once instanceof
        insteadof interface isset list match namespace new or print private protected public readonly
        require require_once return static switch throw trait try unset use var while xor yield true
        false null
    """,
    "swift": """
        associatedtype async await break case catch class continue default defer deinit didSet do else
        enum extension fallthrough fileprivate final for func get guard if import in init inout
        internal is lazy let mutating nil open operator private protocol public repeat required rethrows
        return self Self set some static struct subscript super switch throw throws try typealias var
        weak where while true false
    """,
    "kotlin": """
        as break by catch class companion const constructor continue crossinline data delegate do
        dynamic else enum external false field file final finally for fun get if import in infix init
        inline inner interface internal is lateinit noinline null object open operator out override
        package private protected public reified return sealed set super suspend tailrec this throw
        true try typealias val var vararg when where while
    """,
    "scala": """
        abstract case catch class def do else extends false final finally for forSome given if implicit
        import lazy match new null object override package private protected return sealed super this
        throw trait try true type val var while with yield
    """,
}
# The language keyword tables, keyed by the name `parse.EXT_LANGS` gives a file.
LANGUAGE_KEYWORDS = {
    language: frozenset(words.split()) | _KEYWORDS
    for language, words in _LANGUAGE_KEYWORDS.items()
}
_STRING = re.compile(r"(\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|`[^`]*`)")
_NUMBER = re.compile(r"\b\d[\d_.xXa-fA-F]*\b")
_IDENT = re.compile(r"[A-Za-z_$][\w$]*")
_COMMENT_START = ("#", "//", "/*", "*", "--", "<!--")


def keywords_for(language: str) -> frozenset[str]:
    """The keywords to keep for `language`, or the shared set when it is not
    one of the brace languages `LANGUAGE_KEYWORDS` knows."""
    return LANGUAGE_KEYWORDS.get((language or "").lower(), _KEYWORDS)


def _normalise(line: str, keywords: frozenset[str] = _KEYWORDS) -> str:
    text = line.strip()
    if not text or text.startswith(_COMMENT_START):
        return ""
    text = _STRING.sub("S", text)
    text = _NUMBER.sub("N", text)
    text = _IDENT.sub(lambda m: m.group(0) if m.group(0) in keywords else "I", text)
    return re.sub(r"\s+", "", text)


def fingerprint(source: str, keywords: frozenset[str] | None = None) -> list[int]:
    """Winnowed fingerprints of one file's normalised source, sorted and unique.

    `keywords` is the language's own keyword set (`keywords_for("go")`): an
    identifier that happens to be a keyword in this language is kept, so a
    copied block fingerprints the same in both files.  The default is the shared
    set, which is what every caller has always used -- the fingerprints already
    stored in a `ParseResult` were computed without a language, and changing
    that would change every pair the city draws.
    """
    if len(source) > MAX_SOURCE_BYTES:
        return []
    words = _KEYWORDS if keywords is None else keywords
    lines = [n for n in (_normalise(line, words) for line in source.splitlines()) if len(n) >= MIN_LINE_CHARS]
    if len(lines) < K_LINES:
        return []
    grams = [zlib.crc32("\n".join(lines[i : i + K_LINES]).encode("utf-8")) for i in range(len(lines) - K_LINES + 1)]
    if len(grams) <= WINDOW:
        return [min(grams)]
    chosen: set[int] = set()
    for i in range(len(grams) - WINDOW + 1):
        chosen.add(min(grams[i : i + WINDOW]))
    return sorted(chosen)


def _eligible(record) -> bool:
    from .health import is_vendored

    return bool(record.fingerprints) and not record.is_test and not is_vendored(record.rel)


def _oversized(analysis) -> list[str]:
    """Code files the parsers declined to fingerprint, so the city can say so.

    A source over `MAX_SOURCE_BYTES` fingerprints to nothing at all, and a
    building with no twin links looks the same as a building with no twins.
    The test is the file's size on disk, which is what the cap is about; a
    non-ASCII file can sit just under the character cap and still be listed.
    """
    from .health import is_vendored
    from .parse import CODE_LANGUAGES

    return sorted(
        record.rel
        for record in analysis.files
        if record.size > MAX_SOURCE_BYTES
        and record.language in CODE_LANGUAGES
        and not record.is_test
        and not is_vendored(record.rel)
    )[:OVERSIZED_LIMIT]


def finalize_clones(analysis) -> list[tuple[str, str, float, int]]:
    """Mark clone twins on every file; return the pairs, strongest first.

    Each pair is ``(a, b, ratio, shared)``: ``ratio`` is the share of the
    smaller file's fingerprints the two have in common, ``shared`` the count.
    The set is ranked by shared fingerprints and then cut to `MAX_PAIRS`, so a
    repository where every file is the same file still emits its strongest
    pairs; the size of the tail is left on the analysis as
    `clone_pairs_truncated`, the partners each file lost to `MAX_PARTNERS` as
    `clone_partners`, and the files too large to fingerprint as
    `clone_oversized_sources`.

    The marks are written rather than accumulated and the fingerprints they
    read are left where they were found, so the pass answers the same question
    the same way however often it is run over one analysis.  Emptying the
    fingerprints here instead -- as this pass used to, on the way out -- left
    the second run nothing to pair, so it reported no twins and cleared the
    flag while every twin arc from the first run stayed drawn:
    `analysis.clones` and `record.clone_of` had become two different answers
    to one question.  `drop_fingerprints` is the other half of that contract,
    and it belongs to the caller, which is what knows the pass is over.
    """
    # Its own output, cleared before it is written and not appended to, the way
    # `testmap.finalize_tests` resets the fields it owns. A `clone_of` left
    # over from an earlier pass is a link the viewer draws out of a pair set
    # this run never produced, and one city cannot say both things.
    for record in analysis.files:
        record.clone_of = []
        record.is_clone = False

    files = [f for f in analysis.files if _eligible(f)]
    index: dict[int, list[int]] = {}
    for position, record in enumerate(files):
        for fp in record.fingerprints:
            index.setdefault(fp, list()).append(position)

    shared: dict[tuple[int, int], int] = {}
    for members in index.values():
        if len(members) < 2 or len(members) > BOILERPLATE_FILES:
            continue
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                key = (members[i], members[j])
                shared[key] = shared.get(key, 0) + 1

    pairs: list[tuple[str, str, float, int]] = []
    for (i, j), count in shared.items():
        a, b = files[i], files[j]
        smaller = max(1, min(len(a.fingerprints), len(b.fingerprints)))
        ratio = count / smaller
        if ratio >= SHARE_RATIO and count >= 2 or count >= SHARE_ABSOLUTE:
            pairs.append((a.rel, b.rel, round(min(1.0, ratio), 3), count))
    pairs.sort(key=lambda p: (-p[3], -p[2], p[0], p[1]))
    truncated = max(0, len(pairs) - MAX_PAIRS)
    if truncated:
        pairs = pairs[:MAX_PAIRS]

    by_rel = {f.rel: f for f in analysis.files}
    # `MAX_PARTNERS` is the second of this module's two caps and it used to cut
    # `record.clone_of` with nothing recorded, so a file drawn with eight twins
    # and a file drawn with every twin it has looked the same in the city.
    #
    # The population is `pairs` -- already ranked and already cut to `MAX_PAIRS`,
    # which `clone_pairs_truncated` discloses -- so what is counted here is
    # exactly "partners this file has among the pairs that survived the pair
    # cap, minus the eight drawn", with no second pass over the fingerprints.
    # A pair the pair cap already removed is NOT counted as a dropped partner:
    # it is a dropped pair, and the two caps are told apart rather than summed
    # into one number that means neither.
    per_file: dict[str, dict] = {}
    for a, b, ratio, count in pairs:
        for this, other in ((a, b), (b, a)):
            record = by_rel[this]
            row = per_file.setdefault(this, {"kept": 0, "dropped": 0})
            if len(record.clone_of) < MAX_PARTNERS:
                record.clone_of.append((other, ratio))
                row["kept"] += 1
            else:
                row["dropped"] += 1
            record.is_clone = True
    analysis.clones = pairs
    analysis.clone_pairs_truncated = truncated
    analysis.clone_partners = {
        rel: row for rel, row in per_file.items() if row["dropped"]
    }
    analysis.clone_oversized_sources = _oversized(analysis)
    analysis.flags.clones = bool(pairs)
    return pairs


def drop_fingerprints(analysis) -> None:
    """Empty the scratch pad `finalize_clones` read, once the pass is over.

    The winnowed fingerprints exist for the clone pass and for nothing else:
    they are the heaviest thing a `FileMetrics` carries that no emitted field
    needs, and `analyze` drops them here so they never reach emit. The pass
    itself does not, because it has to be able to run again over the records it
    was given -- see `finalize_clones`.
    """
    for record in analysis.files:
        record.fingerprints = []
