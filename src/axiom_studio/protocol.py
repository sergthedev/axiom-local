"""Framing and validation for the Studio service protocol ``axiom.studio/1`` (ADR 0013).

One JSON object per line (UTF-8, ``\\n`` terminated) on the service's stdin and stdout. A request is
``{"v": 1, "id": <str>, "op": <str>, "params": {...}}``; a response is
``{"v": 1, "id": <str|null>, "ok": true, "result": ...}`` or
``{"v": 1, "id": <str|null>, "ok": false, "error": {"code", "message", "type", "details"}}``.
Requests larger than ``MAX_REQUEST_BYTES`` are refused without being parsed; duplicate keys,
non-finite numbers, unknown envelope fields and unknown operations are refused. There is no
general command, shell or path operation: only the explicit operations of the service table.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import IO, Any

from . import PROTOCOL_VERSION

WIRE_VERSION = 1
MAX_REQUEST_BYTES = 1 << 20  # 1 MiB
MAX_RESPONSE_BYTES = 48 << 20  # 48 MiB (the largest legitimate result is a 1M-row cluster result)
_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}", re.ASCII)
_ENVELOPE_KEYS = frozenset({"v", "id", "op", "params"})


class ProtocolError(Exception):
    """A request that cannot be dispatched. ``request_id`` is set when it was readable."""

    def __init__(self, code: str, message: str, request_id: str | None = None) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.request_id = request_id


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate key")
    return dict(pairs)


def _no_constant(name: str) -> Any:
    raise ValueError(f"{name} is not allowed")


def parse_request(line: bytes, operations: frozenset[str]) -> tuple[str, str, dict[str, Any]]:
    """Return ``(id, op, params)`` or raise :class:`ProtocolError`."""
    if len(line) > MAX_REQUEST_BYTES:
        raise ProtocolError("request_too_large", "request exceeds the size limit")
    try:
        text = line.decode("utf-8")
        obj = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise ProtocolError(
            "invalid_json", f"request is not valid strict JSON ({type(exc).__name__})"
        ) from None
    if not isinstance(obj, dict):
        raise ProtocolError("invalid_request", "request must be a JSON object")
    request_id = obj.get("id")
    rid = request_id if isinstance(request_id, str) and _ID_RE.fullmatch(request_id) else None
    if set(obj) != _ENVELOPE_KEYS:
        raise ProtocolError("invalid_request", "envelope must be exactly v, id, op, params", rid)
    if obj["v"] != WIRE_VERSION or type(obj["v"]) is not int:
        raise ProtocolError("unsupported_version", f"expected wire version {WIRE_VERSION}", rid)
    if rid is None:
        raise ProtocolError("invalid_request", "id must be 1-64 characters of [A-Za-z0-9_-]")
    op = obj["op"]
    if not isinstance(op, str) or op not in operations:
        raise ProtocolError("unknown_operation", "operation is not on the service allow-list", rid)
    params = obj["params"]
    if not isinstance(params, dict):
        raise ProtocolError("invalid_request", "params must be an object", rid)
    return rid, op, params


def ok_response(request_id: str, result: Any) -> bytes:
    return _encode({"v": WIRE_VERSION, "id": request_id, "ok": True, "result": result}, request_id)


def error_response(
    request_id: str | None,
    code: str,
    message: str,
    *,
    kind: str = "ServiceError",
    details: dict[str, Any] | None = None,
) -> bytes:
    body = {
        "v": WIRE_VERSION,
        "id": request_id,
        "ok": False,
        "error": {"code": code, "message": message, "type": kind, "details": details or {}},
    }
    return _encode(body, request_id, _fallback=False)


def _encode(body: dict[str, Any], request_id: str | None, _fallback: bool = True) -> bytes:
    try:
        data = json.dumps(body, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        raw = data.encode("utf-8") + b"\n"
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError):
        if not _fallback:
            raise
        return error_response(
            request_id, "response_not_serializable", "the response could not be encoded"
        )
    if len(raw) > MAX_RESPONSE_BYTES:
        if not _fallback:
            raise ValueError("error response too large")
        return error_response(
            request_id,
            "response_too_large",
            "the response exceeds the size limit",
            details={"limit_bytes": MAX_RESPONSE_BYTES},
        )
    return raw


def read_request_line(stream: IO[bytes]) -> bytes | None:
    """Read one line of at most ``MAX_REQUEST_BYTES``; oversize lines are drained and flagged.

    Returns ``None`` at end of input; an oversize line is returned truncated to ``MAX + 1`` bytes so
    that :func:`parse_request` reports ``request_too_large``.
    """
    line = stream.readline(MAX_REQUEST_BYTES + 1)
    if not line:
        return None
    if len(line) > MAX_REQUEST_BYTES and not line.endswith(b"\n"):
        while True:  # drain the rest of the oversize line in bounded chunks
            chunk = stream.readline(65536)
            if not chunk or chunk.endswith(b"\n"):
                break
    return line.rstrip(b"\r\n")


Handler = Callable[[dict[str, Any]], Any]
__all__ = [
    "MAX_REQUEST_BYTES",
    "MAX_RESPONSE_BYTES",
    "PROTOCOL_VERSION",
    "WIRE_VERSION",
    "ProtocolError",
    "error_response",
    "ok_response",
    "parse_request",
    "read_request_line",
]
