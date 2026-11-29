"""Studio protocol and process-level tests (ADR 0013): framing, bounds, allow-list, lifecycle."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from axiom_studio.protocol import (
    MAX_REQUEST_BYTES,
    ProtocolError,
    error_response,
    ok_response,
    parse_request,
    read_request_line,
)

OPS = frozenset({"hello", "shutdown"})


def req(**kw: object) -> bytes:
    body = {"v": 1, "id": "r1", "op": "hello", "params": {}}
    body.update(kw)
    return json.dumps(body).encode()


def test_parses_a_valid_request() -> None:
    assert parse_request(req(), OPS) == ("r1", "hello", {})


@pytest.mark.parametrize(
    ("line", "code"),
    [
        (b"not json", "invalid_json"),
        (b'{"v":1,"id":"a","op":"hello","params":{},"params":{}}', "invalid_json"),
        (b'{"v":1,"id":"a","op":"hello","params":{"x":NaN}}', "invalid_json"),
        (b"[1]", "invalid_request"),
        (req(extra=1), "invalid_request"),
        (req(v=2), "unsupported_version"),
        (req(v=True), "unsupported_version"),
        (req(id="bad id!"), "invalid_request"),
        (req(id=""), "invalid_request"),
        (req(op="rm"), "unknown_operation"),
        (req(op=["hello"]), "unknown_operation"),
        (req(params=[]), "invalid_request"),
        (b"\xff\xfe", "invalid_json"),
    ],
)
def test_refuses_malformed_requests(line: bytes, code: str) -> None:
    with pytest.raises(ProtocolError) as err:
        parse_request(line, OPS)
    assert err.value.code == code


def test_oversize_request_is_refused_and_the_stream_is_resynchronized() -> None:
    big = (
        b'{"v":1,"id":"a","op":"hello","params":{"p":"' + b"x" * (MAX_REQUEST_BYTES + 10) + b'"}}\n'
    )
    stream = io.BytesIO(big + req() + b"\n")
    first = read_request_line(stream)
    assert first is not None
    with pytest.raises(ProtocolError) as err:
        parse_request(first, OPS)
    assert err.value.code == "request_too_large"
    second = read_request_line(stream)  # the next, well-formed request is still readable
    assert second is not None
    assert parse_request(second, OPS)[1] == "hello"
    assert read_request_line(stream) is None


def test_responses_are_single_lines_and_refuse_non_finite_numbers() -> None:
    line = ok_response("r1", {"text": "a\nb", "n": 1.5})
    assert line.endswith(b"\n") and line.count(b"\n") == 1
    assert json.loads(line) == {
        "v": 1,
        "id": "r1",
        "ok": True,
        "result": {"text": "a\nb", "n": 1.5},
    }
    bad = json.loads(ok_response("r1", {"x": float("nan")}))
    assert bad["ok"] is False and bad["error"]["code"] == "response_not_serializable"
    err = json.loads(error_response(None, "c", "m"))
    assert err["id"] is None and err["error"]["code"] == "c"


# ---------------------------------------------------------------------- real process


class Proc:
    def __init__(self, data_dir: Path | None = None) -> None:
        env = dict(os.environ)
        env.pop("AXIOM_STUDIO_DATA_DIR", None)
        if data_dir is not None:
            env["AXIOM_STUDIO_DATA_DIR"] = str(data_dir)
        self.p = subprocess.Popen(
            [sys.executable, "-I", "-m", "axiom_studio"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        self.n = 0

    def raw(self, data: bytes) -> dict:
        assert self.p.stdin and self.p.stdout
        self.p.stdin.write(data)
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def call(self, op: str, params: dict | None = None) -> dict:
        self.n += 1
        line = json.dumps({"v": 1, "id": f"r{self.n}", "op": op, "params": params or {}})
        return self.raw(line.encode() + b"\n")

    def close(self) -> int:
        assert self.p.stdin
        self.p.stdin.close()
        code = self.p.wait(timeout=30)
        assert self.p.stdout and self.p.stderr
        self.p.stdout.close()
        self.p.stderr.close()
        return code


def test_service_process_answers_hello_and_exits_on_shutdown() -> None:
    proc = Proc()
    try:
        hello = proc.call("hello")
        assert hello["ok"] and hello["result"]["protocol"] == "axiom.studio/1"
        # no pack is installed in a fresh process; Windows (no MLX) reports it as unsupported
        assert hello["result"]["modes"]["ax01"]["state"] in {"not_installed", "unsupported"}
        assert hello["result"]["persistence"] == {"available": False}
        assert proc.call("shutdown")["result"] == {"stopping": True}
    finally:
        assert proc.close() == 0


def test_service_process_survives_garbage_and_exits_at_end_of_input() -> None:
    proc = Proc()
    try:
        bad = proc.raw(b"this is not json\n")
        assert bad["ok"] is False and bad["error"]["code"] == "invalid_json" and bad["id"] is None
        unknown = proc.call("run_shell", {"cmd": "ls"})
        assert unknown["error"]["code"] == "unknown_operation"
        assert proc.call("hello")["ok"]  # still serving
    finally:
        assert proc.close() == 0  # end of input is a clean stop


def test_service_process_rejects_unexpected_parameters() -> None:
    proc = Proc()
    try:
        reply = proc.call("hello", {"shell": "true"})
        assert reply["error"]["code"] == "invalid_params"
    finally:
        proc.close()


# ---------------------------------------------------------------------- allow-list consistency

ROOT = Path(__file__).resolve().parents[1]


def _quoted(text: str) -> set[str]:
    import re

    return set(re.findall(r'"([a-z_0-9]+)"', text))


def test_python_rust_and_typescript_allow_lists_are_identical() -> None:
    """The three allow-lists must not drift: shutdown is the only service-internal operation."""
    from axiom_studio.service import Service

    python_ops = set(Service().operations) - {"shutdown"}
    ts = (ROOT / "studio" / "src" / "bridge" / "ops.ts").read_text(encoding="utf-8")
    ts_ops = _quoted(ts.split("ALLOWED_OPS = [", 1)[1].split("] as const", 1)[0])
    rust = (ROOT / "studio" / "src-tauri" / "src" / "sidecar.rs").read_text(encoding="utf-8")
    rust_ops = _quoted(rust.split("pub const ALLOWED_OPS", 1)[1].split("];", 1)[0])
    assert ts_ops == python_ops
    assert rust_ops == python_ops
