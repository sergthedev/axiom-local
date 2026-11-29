"""Bounded CSV probing: a *proposal* for the explicit schema review (ADR 0013).

The Core never guesses (ADR 0003): encoding, delimiter, decimal mark and column kinds are supplied
by the caller. This module reads a bounded sample and proposes values for the person to review. It
never decides anything that is ambiguous: an ambiguous delimiter or decimal mark is returned as
``None`` with the evidence, and the schema cannot be confirmed until the person chooses. Whatever
is proposed is checked again by the Core when the dataset is loaded; a proposal is not a result.
"""

from __future__ import annotations

import codecs
import csv
import io
import os
import re
from pathlib import Path
from typing import Any

from axiom.errors import InputError
from axiom.ingest import read_header
from axiom.limits import DEFAULT_LIMITS, Limits

SAMPLE_BYTES = 256 * 1024
SAMPLE_RECORDS = 500
EXAMPLES_PER_COLUMN = 3
SAMPLE_ROWS_SHOWN = 8
ALLOWED_SUFFIXES = (".csv", ".txt")
_BOM = b"\xef\xbb\xbf"
_DOT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_COMMA = re.compile(r"[+-]?(?:[0-9]+(?:,[0-9]*)?|,[0-9]+)(?:[eE][+-]?[0-9]+)?")
_FRACTIONAL_DOT = re.compile(r"[+-]?[0-9]*\.[0-9]+(?:[eE][+-]?[0-9]+)?")
_FRACTIONAL_COMMA = re.compile(r"[+-]?[0-9]*,[0-9]+(?:[eE][+-]?[0-9]+)?")
_INTEGER = re.compile(r"[+-]?[0-9]+")
_GROUPED = re.compile(r"[+-]?[0-9]{1,3}(?:[.,][0-9]{3})+(?:[.,][0-9]+)?")


def file_problem(path: str, limits: Limits = DEFAULT_LIMITS) -> InputError | None:
    """Cheap checks on a file the shell has granted: regular file, suffix, size cap."""
    p = Path(path)
    if not p.is_absolute():
        return InputError("invalid_path", "the file reference is not an absolute path")
    try:
        st = os.stat(p)  # follows symlinks: the granted target is what is read
    except OSError as exc:
        return InputError("unreadable_file", f"cannot read the file ({type(exc).__name__})")
    if not os.path.isfile(p):
        return InputError("not_a_file", "the selection is not a regular file")
    if p.suffix.lower() not in ALLOWED_SUFFIXES:
        return InputError(
            "unsupported_file_type",
            "only .csv text files are supported",
            suffix=p.suffix.lower(),
        )
    if st.st_size == 0:
        return InputError("empty_input", "the file is empty")
    if st.st_size > limits.max_bytes:
        return InputError(
            "input_too_large", "file exceeds the byte cap", cap=limits.max_bytes, size=st.st_size
        )
    return None


def _read_sample(path: str) -> tuple[bytes, bool]:
    with open(path, "rb") as handle:
        data = handle.read(SAMPLE_BYTES + 1)
    truncated = len(data) > SAMPLE_BYTES
    return data[:SAMPLE_BYTES], truncated


def _decode_sample(data: bytes, truncated: bool) -> tuple[str, str] | InputError:
    encoding = "utf-8-sig" if data.startswith(_BOM) else "utf-8"
    decoder = codecs.getincrementaldecoder(encoding)(errors="strict")
    try:
        text = decoder.decode(data, final=not truncated)
    except UnicodeDecodeError as exc:
        return InputError(
            "invalid_encoding",
            "the file is not valid UTF-8 (UTF-8 and UTF-8 with BOM are the supported encodings)",
            pos=exc.start,
        )
    return text, encoding


def _records(text: str, delimiter: str, truncated: bool) -> tuple[list[list[str]], bool]:
    """Parse up to SAMPLE_RECORDS records; drop a trailing partial record of a cut sample."""
    if truncated:
        cut = text.rfind("\n")
        text = text[: cut + 1] if cut >= 0 else text
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    out: list[list[str]] = []
    try:
        for record in reader:
            if not record:
                continue
            out.append(record)
            if len(out) > SAMPLE_RECORDS:
                break
    except csv.Error:
        return out, False
    return out, True


def _delimiter_evidence(text: str, truncated: bool) -> dict[str, dict[str, Any]]:
    evidence: dict[str, dict[str, Any]] = {}
    for delimiter in (",", ";"):
        records, parsed = _records(text, delimiter, truncated)
        widths = {len(r) for r in records}
        evidence[delimiter] = {
            "n_records": len(records),
            "n_fields": len(records[0]) if records else 0,
            "consistent": parsed and len(widths) == 1 and len(records[0]) > 1,
            "records": records,
        }
    return evidence


def _classify(tokens: list[str], decimal: str) -> tuple[bool, str | None]:
    """Is every non-empty token a plain number under ``decimal``? Plus an optional caution."""
    pattern = _DOT if decimal == "." else _COMMA
    non_empty = [t for t in tokens if t != ""]
    if not non_empty:
        return False, "all_empty_in_sample"
    if not all(pattern.fullmatch(t) for t in non_empty):
        return False, None
    integers = [t for t in non_empty if _INTEGER.fullmatch(t)]
    if len(integers) == len(non_empty):
        if any(len(t.lstrip("+-")) > 1 and t.lstrip("+-").startswith("0") for t in integers):
            return False, "leading_zeros_identifier_like"
        if any(len(t.lstrip("+-")) >= 12 for t in integers):
            return False, "long_integer_identifier_like"
    return True, None


def probe_file(
    path: str,
    limits: Limits = DEFAULT_LIMITS,
    *,
    choose_delimiter: str | None = None,
    choose_decimal: str | None = None,
) -> dict[str, Any]:
    """Return a schema proposal for a granted file. Raises :class:`InputError` when unusable.

    ``choose_delimiter`` and ``choose_decimal`` are the person's explicit choices and override the
    proposal.
    """
    choices = (
        ("delimiter", choose_delimiter, (",", ";")),
        ("decimal", choose_decimal, (".", ",")),
    )
    for name, value, allowed in choices:
        if value is not None and value not in allowed:
            raise InputError("invalid_choice", f"{name} must be one of {list(allowed)}")
    problem = file_problem(path, limits)
    if problem is not None:
        raise problem
    try:
        data, truncated = _read_sample(path)
    except OSError as exc:
        raise InputError("unreadable_file", f"cannot read the file ({type(exc).__name__})") from exc
    decoded = _decode_sample(data, truncated)
    if isinstance(decoded, InputError):
        raise decoded
    text, encoding = decoded
    if "\x00" in text:
        raise InputError("nul_character", "NUL character in input")
    size = os.stat(path).st_size

    evidence = _delimiter_evidence(text, truncated)
    consistent = [d for d in (",", ";") if evidence[d]["consistent"]]
    notes: list[dict[str, Any]] = []
    needs: list[str] = []
    delimiter: str | None
    if choose_delimiter is not None:
        delimiter = choose_delimiter  # the person's explicit choice
    elif len(consistent) == 1:
        delimiter = consistent[0]
    elif len(consistent) == 2:
        delimiter = None
        needs.append("delimiter")
        notes.append({"code": "ambiguous_delimiter"})
    else:
        delimiter = None
        needs.append("delimiter")
        notes.append({"code": "no_consistent_delimiter"})
    if truncated:
        notes.append({"code": "sample_only", "bytes": SAMPLE_BYTES, "file_bytes": size})

    chosen = delimiter or ","  # only used to display a header/sample for review
    records = evidence[chosen]["records"] if evidence[chosen]["n_records"] else []
    header_error: dict[str, Any] | None = None
    header: list[str] = []
    try:
        head_text = text.split("\n", 1)[0].encode("utf-8")
        header = list(read_header(head_text, encoding="utf-8", delimiter=chosen))  # type: ignore[arg-type]
    except InputError as exc:
        header_error = exc.to_dict()
    if header_error is None and records and len(records[0]) != len(header):
        header_error = {"code": "header_parse_mismatch", "message": "header could not be parsed"}
    rows = records[1:] if records else []
    n_columns = len(header) if header else (len(records[0]) if records else 0)

    # Decimal mark: only a semicolon file may use a decimal comma (Core rule, ADR 0003).
    dot_hits = comma_hits = grouped = 0
    for row in rows:
        for token in row:
            if _FRACTIONAL_DOT.fullmatch(token):
                dot_hits += 1
            elif _FRACTIONAL_COMMA.fullmatch(token):
                comma_hits += 1
            elif _GROUPED.fullmatch(token):
                grouped += 1
    decimal: str | None
    if delimiter == ",":
        decimal = "."
        if comma_hits:
            notes.append({"code": "quoted_decimal_comma_unsupported", "count": comma_hits})
    elif delimiter == ";":
        if comma_hits and dot_hits:
            decimal = None
            needs.append("decimal")
            notes.append({"code": "ambiguous_decimal", "dot": dot_hits, "comma": comma_hits})
        elif comma_hits:
            decimal = ","
        elif dot_hits:
            decimal = "."
        else:
            decimal = None
            needs.append("decimal")
            notes.append({"code": "decimal_unverified"})
    else:
        decimal = None
    if choose_decimal is not None:
        decimal = choose_decimal  # the person's explicit choice
        needs = [n for n in needs if n != "decimal"]
        if decimal == "," and delimiter != ";":
            notes.append({"code": "decimal_comma_requires_semicolon"})
            needs.append("decimal")
    if grouped:
        notes.append({"code": "thousands_separators_unsupported", "count": grouped})

    columns: list[dict[str, Any]] = []
    for j in range(n_columns):
        tokens = [row[j] if j < len(row) else "" for row in rows]
        examples: list[str] = []
        for t in tokens:
            if t != "" and t not in examples:
                examples.append(t[:40])
            if len(examples) == EXAMPLES_PER_COLUMN:
                break
        kind = "text"
        caution: str | None = None
        if decimal is not None:
            numeric, caution = _classify(tokens, decimal)
            kind = "numeric" if numeric else "text"
        else:
            other_dot, _ = _classify(tokens, ".")
            other_comma, _ = _classify(tokens, ",")
            caution = "kind_depends_on_decimal" if (other_dot or other_comma) else None
        columns.append(
            {
                "index": j,
                "name": header[j] if header else f"column_{j + 1}",
                "proposed_kind": kind,
                "n_sampled": len(tokens),
                "n_empty": sum(1 for t in tokens if t == ""),
                "examples": examples,
                "caution": caution,
            }
        )
    sample_rows = [[cell[:40] for cell in row] for row in rows[:SAMPLE_ROWS_SHOWN]]
    return {
        "sample_rows": sample_rows,
        "file_size": size,
        "encoding": encoding,
        "bom": data.startswith(_BOM),
        "delimiter": delimiter,
        "decimal": decimal,
        "needs_choice": needs,
        "header_error": header_error,
        "n_columns": n_columns,
        "sample_records": max(0, len(records) - 1) if records else 0,
        "sample_truncated": truncated,
        "columns": columns,
        "notes": notes,
        "delimiter_evidence": {
            d: {"consistent": bool(e["consistent"]), "n_fields": e["n_fields"]}
            for d, e in evidence.items()
        },
        "supported": {
            "encodings": ["utf-8", "utf-8-sig"],
            "delimiters": [",", ";"],
            "decimals": [".", ","],
            "decimal_comma_requires": ";",
        },
    }
