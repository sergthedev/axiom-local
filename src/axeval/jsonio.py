"""Strict JSON reading: duplicate keys and non-finite constants are rejected, errors are coded."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .errors import InputError

# Pseudonymous, controlled identifiers: letters, digits and ``._:-``, at most 64 characters.
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}")


def is_identifier(value: Any) -> bool:
    return isinstance(value, str) and IDENTIFIER.fullmatch(value) is not None


class _Invalid(Exception):
    pass


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise _Invalid
        out[key] = value
    return out


def _constant(_name: str) -> Any:
    raise _Invalid


def loads(text: str, line: int | None = None) -> Any:
    try:
        return json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
    except (_Invalid, ValueError, RecursionError):
        raise InputError("invalid_json", line) from None


def read_text(path: str | Path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise InputError("input_unreadable") from None


def read_lines(path: str | Path) -> list[tuple[int, Any]]:
    """Decoded objects of a JSON Lines file with 1-based line numbers (blank lines skipped)."""
    return [
        (number, loads(line, number))
        for number, line in enumerate(read_text(path).splitlines(), start=1)
        if line.strip()
    ]
