"""Data file parsing: row counts, streamed, never fully loaded.

A 116,769-byte JSON file with **zero newlines** is the reason this module does
not count lines.  Silo height has to come from logical rows, so:

  * CSV/TSV  -> data rows counted with ``csv.reader`` over an on-disk stream.
  * JSON     -> the length of the largest top-level array (the table inside the
                document), falling back to the number of top-level keys only
                when the document has no such array at all.  An *empty* table
                is still a table: it has zero rows, and the key count must not
                invent one (``{"empty": []}`` is a 0-row silo, height 4.0 m,
                not a 1-row one at 5.1 m).  ``llm-bpe-vocab.json`` measures
                1,565 rows, not 2 keys and not 1 line.  Both routes
                (``parse_data`` and ``parse_data_file``) apply this one rule,
                so the entry point can never change a building's height.
  * JSONL    -> record count.

Files are read in chunks with a small state machine, so a multi-gigabyte data
asset costs constant memory -- and each file is read exactly **once**: the
physical line count rides the same pass as the row count.
"""

from __future__ import annotations

import csv
import io

from . import ParseResult

CHUNK = 1 << 16


class _LineTally:
    """Physical lines, counted in the same pass that counts the rows.

    A data file is streamed once; counting newlines in a second pass would
    double the I/O of every silo in the city for a number only the report reads.
    The two feeds differ in one place: a text-mode iterator already yields a
    final line that has no newline of its own, while the byte-at-a-time JSON
    scanner has to notice that itself.
    """

    __slots__ = ("lines", "partial", "seen")

    def __init__(self) -> None:
        self.lines = 0
        self.partial = False
        self.seen = False

    def add_text_line(self) -> None:
        """One line as yielded by a text-mode file iterator."""
        self.seen = True
        self.lines += 1

    def add_chunk(self, chunk: bytes) -> None:
        """One raw chunk, for the byte-at-a-time JSON scanner."""
        self.seen = True
        self.lines += chunk.count(b"\n")
        self.partial = not chunk.endswith(b"\n")

    def total(self) -> int:
        return self.lines + 1 if self.partial and self.seen else self.lines


def _count_delimited(path: str, delimiter: str, tally: _LineTally) -> int:
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.reader(_tally_lines(fh, tally), delimiter=delimiter)
        total = 0
        try:
            for _ in reader:
                total += 1
        except csv.Error:
            pass
    return max(0, total - 1)  # drop the header


def _tally_lines(fh, tally: _LineTally):
    for line in fh:
        tally.add_text_line()
        yield line


def _count_jsonl(path: str, tally: _LineTally) -> int:
    count = 0
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            tally.add_text_line()
            if line.strip():
                count += 1
    return count


_STRUCTURAL = (
    (bytes([34]), 34), (bytes([123]), 123), (bytes([91]), 91),
    (bytes([125]), 125), (bytes([93]), 93),
)
_WS_BYTES = b" \t\n\r\x0b\x0c\x1c\x1d\x1e\x1f"


def _segment_has_element(segment: bytes) -> bool:
    """Whether an out-of-string segment marks its array as populated.

    The old per-character scanner marked an element for every character that
    was neither whitespace (``str.isspace``) nor one of the structural cases
    it handled -- which is why a pure string array read as zero rows, and why
    commas never mark.  This keeps that exact rule on raw bytes: commas are
    deleted first, then the segment is whitespace-stripped; a non-ASCII tail
    decodes (with ``errors="replace"``, like the old incremental decoder) so
    Unicode spaces such as U+00A0 still do not mark, and a trailing split
    multi-byte sequence reads as the replacement character it becomes.
    """
    seg = segment.replace(b",", b"").strip(_WS_BYTES)
    if not seg:
        return False
    if seg.isascii():
        return True
    return bool(seg.decode("utf-8", "replace").strip())


def count_json_rows(path: str, tally: _LineTally | None = None) -> tuple[int, int, int]:
    """Stream a JSON document and return (largest_top_level_array, keys, depth).

    ``largest_top_level_array`` is the row proxy; ``keys`` is the fallback for a
    document that is a plain object of scalars.  ``tally``, when given, collects
    the physical line count from the same pass.

    The scan advances with ``bytes.find`` over the structural delimiters
    (``"``, ``{``, ``[``, ``}``, ``]``) instead of iterating characters: the
    bytes between delimiters are one segment, strings are skipped wholesale,
    and the in-string / escape / depth state machine is unchanged -- including
    its element-marking rule (scalar bytes mark, string bodies and commas do
    not), which this module's golden cities and the #132 two-route parity pin
    depend on.  All five delimiters are ASCII, and UTF-8 continuation bytes
    are never ASCII, so they cannot be mistaken for one; a multi-byte
    sequence split across a chunk edge is held back one chunk (``pending``)
    rather than decoded, which is the bytes twin of the old incremental
    decoder carrying its state.
    """
    depth = 0
    in_string = False
    escape = False
    pending = b""
    root_is_object: bool | None = None
    keys = 0
    expecting_key = False

    # Array element counting for arrays that sit directly under a top-level key.
    tracking_array = False
    arr_commas = 0
    arr_has_element = False
    largest = 0
    saw_table_array = False

    # Top-level array (document is itself a list).
    top_commas = 0
    top_has_element = False

    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(CHUNK)
            if not chunk:
                break
            if tally is not None:
                tally.add_chunk(chunk)
            if pending:
                chunk = pending + chunk
                pending = b""
            end = len(chunk)
            # Hold back a trailing incomplete UTF-8 sequence (lead byte plus
            # fewer continuations than it needs) so a character split across
            # the chunk edge is judged whole, exactly as the old incremental
            # decoder judged it.  Only out-of-string segments are decoded, so
            # a string that runs to the edge needs no hold-back.  ``pending``
            # is rescanned from the top next chunk; a hold-back that is still
            # incomplete at EOF is flushed below, never re-held.
            if not in_string and end:
                j = end - 1
                while j >= 0 and 0x80 <= chunk[j] <= 0xBF:
                    j -= 1
                if j >= 0 and chunk[j] >= 0xC0:
                    lead = chunk[j]
                    need = 1 if lead < 0xE0 else (2 if lead < 0xF0 else 3)
                    if end - 1 - j < need:
                        pending = chunk[j:]
                        end = j
            find = chunk.find
            i = 0
            if escape:
                # The previous chunk ended on a backslash inside a string:
                # its escaped character is this chunk's first byte.
                i = 1
                escape = False
            while i < end:
                if in_string:
                    quote = find(b'"', i, end)
                    slash = find(b"\\", i, end)
                    if slash != -1 and (quote == -1 or slash < quote):
                        if slash + 1 < end:
                            i = slash + 2
                            continue
                        escape = True
                        i = end
                        break
                    if quote == -1:
                        i = end
                        break
                    in_string = False
                    i = quote + 1
                    continue

                # Nearest structural delimiter at or after i (ASCII bytes;
                # UTF-8 continuation bytes can never equal one).
                best = -1
                byte = -1
                for needle, value in _STRUCTURAL:
                    pos = find(needle, i, end)
                    if pos != -1 and (best == -1 or pos < best):
                        best = pos
                        byte = value
                        if pos == i:
                            break
                stop = best if best != -1 else end
                if stop > i:
                    segment = chunk[i:stop]
                    if depth == 1 and root_is_object is False:
                        top_commas += segment.count(b",")
                        if not top_has_element and _segment_has_element(segment):
                            top_has_element = True
                    elif depth == 2 and tracking_array:
                        arr_commas += segment.count(b",")
                        if not arr_has_element and _segment_has_element(segment):
                            arr_has_element = True
                    elif depth == 1 and root_is_object:
                        if b"," in segment:
                            expecting_key = True
                if best == -1:
                    i = end
                    break
                i = best + 1

                if byte == 34:  # "
                    in_string = True
                    if root_is_object and depth == 1 and expecting_key:
                        keys += 1
                        expecting_key = False
                elif byte == 123 or byte == 91:  # { or [
                    # A container that *opens* inside a tracked array is itself
                    # an element of that array, so an array of objects must
                    # count as non-empty.  (Counting only scalar characters got
                    # this wrong: every separator was a comma at the parent
                    # depth and nothing ever marked the array as populated.)
                    if root_is_object is False and depth == 1:
                        top_has_element = True
                    elif root_is_object and depth == 2 and tracking_array:
                        arr_has_element = True

                    depth += 1
                    if depth == 1:
                        root_is_object = byte == 123
                        expecting_key = byte == 123
                    elif depth == 2 and root_is_object and byte == 91:
                        tracking_array = True
                        saw_table_array = True
                        arr_commas = 0
                        arr_has_element = False
                else:  # } or ]
                    if depth == 2 and tracking_array and byte == 93:
                        length = arr_commas + 1 if arr_has_element else 0
                        largest = max(largest, length)
                        tracking_array = False
                    depth = max(0, depth - 1)

        if pending and not in_string:
            # EOF on an incomplete sequence: the old decoder flushed one
            # replacement character, which is not whitespace and marks.  An
            # unterminated string never marks (its bytes were skipped), so a
            # hold-back taken while ``in_string`` was still false -- a string
            # opened inside the held tail cannot happen, delimiters are
            # ASCII -- is judged here; one taken inside a string needs no
            # hold-back at all and is simply dropped with the string.
            if depth == 1 and root_is_object is False:
                if _segment_has_element(pending):
                    top_has_element = True
            elif depth == 2 and tracking_array:
                if _segment_has_element(pending):
                    arr_has_element = True

    if root_is_object is False:
        length = top_commas + 1 if top_has_element else 0
        largest = max(largest, length)
        saw_table_array = True

    # ``largest`` must stay distinguishable from "no array was seen": an empty
    # table (largest 0, saw_table_array True) has zero rows and the keys
    # fallback must not fire.  Encode that in the returned ``keys`` slot --
    # ``-1`` means "a table existed, ignore keys" -- so existing readers of
    # the triple keep working unchanged.
    return largest, (-1 if saw_table_array else keys), depth


def parse_data_file(path: str, language: str, ext: str) -> ParseResult:
    """Parse a data file from disk with constant memory, in a single pass."""
    rows = 0
    tally = _LineTally()
    try:
        if ext == ".csv":
            rows = _count_delimited(path, ",", tally)
        elif ext == ".tsv":
            rows = _count_delimited(path, "\t", tally)
        elif ext in {".jsonl", ".ndjson"}:
            rows = _count_jsonl(path, tally)
        elif ext in {".json", ".jsonc"}:
            largest, keys, _depth = count_json_rows(path, tally)
            # ``keys == -1``: a table array existed (possibly empty), so the
            # key fallback does not apply -- same rule as parse_data.
            rows = largest if keys < 0 else max(largest, keys)
        elif ext == ".parquet":
            rows = 0
    except (OSError, ValueError):
        return ParseResult(language=language, confidence="low", rows=0)

    return ParseResult(
        language=language,
        logical_loc=rows,          # for silos, height is rows
        physical_lines=tally.total(),
        floors=[],                 # data files have no floors
        comment_lines=0,
        doc_lines=0,
        rows=rows,
        confidence="high" if rows else "medium",
    )


def parse_data(source: str, language: str) -> ParseResult:
    """In-memory variant, used by tests and small documents."""
    rows = 0
    if language == "csv":
        reader = csv.reader(io.StringIO(source), delimiter=",")
        rows = max(0, sum(1 for _ in reader) - 1)
    elif language == "tsv":
        reader = csv.reader(io.StringIO(source), delimiter="\t")
        rows = max(0, sum(1 for _ in reader) - 1)
    elif language == "jsonl":
        rows = sum(1 for line in source.splitlines() if line.strip())
    elif language == "json":
        import json

        try:
            doc = json.loads(source)
        except ValueError:
            return ParseResult(language=language, confidence="low", rows=0)
        if isinstance(doc, list):
            rows = len(doc)
        elif isinstance(doc, dict):
            arrays = [len(v) for v in doc.values() if isinstance(v, list)]
            rows = max(arrays) if arrays else len(doc)
    return ParseResult(
        language=language,
        logical_loc=rows,
        floors=[],
        rows=rows,
        confidence="high" if rows else "medium",
    )
