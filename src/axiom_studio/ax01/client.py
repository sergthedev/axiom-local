"""Supervisor for the AX-01 worker process (STUDIO-002).

One owned child process, started from a fixed executable with a cleared environment and fixed arguments,
reached only through ``axiom.ax01-worker/1`` JSON lines on its stdio. Every request has an id, a bounded
payload and a timeout. A reply that is oversize, not strict JSON, malformed, for an unknown id or
duplicated is a protocol violation and stops the child. Crashes, timeouts and resource violations end in a
stable error code, never in a fake answer; there is no automatic restart or retry. ``stop`` always ends the
whole process group (no orphan), and the worker itself exits if this process disappears.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import threading
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import WORKER_PROTOCOL

MAX_REPLY_BYTES = 4 << 20
MAX_REQUEST_BYTES = 512 * 1024
STDERR_KEEP = 20


class WorkerError(Exception):
    """A worker failure with a stable code. ``details`` never contains request or output text."""

    def __init__(self, code: str, message: str = "", **details: Any) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.details = details


def _strict_loads(data: bytes) -> Any:
    def no_dups(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        keys = [k for k, _ in pairs]
        if len(set(keys)) != len(keys):
            raise ValueError("duplicate key")
        return dict(pairs)

    def no_const(name: str) -> Any:
        raise ValueError(name)

    return json.loads(data.decode("utf-8"), object_pairs_hook=no_dups, parse_constant=no_const)


class WorkerClient:
    def __init__(
        self,
        python: Path,
        script: Path,
        *,
        env: dict[str, str],
        popen: Callable[..., subprocess.Popen] = subprocess.Popen,
    ) -> None:
        self._python = python
        self._script = script
        self._env = env
        self._popen = popen
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()  # pending table and writes
        self._pending: dict[str, tuple[threading.Event, list[Any]]] = {}
        self._timed_out: deque[str] = deque(maxlen=64)
        self._counter = 0
        self._stderr: deque[str] = deque(maxlen=STDERR_KEEP)
        self.terminated_reason: str | None = None
        self.exit_code: int | None = None

    # ------------------------------------------------------------------ lifecycle

    @property
    def pid(self) -> int | None:
        return self._proc.pid if self._proc else None

    @property
    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    @property
    def stderr_tail(self) -> list[str]:
        return list(self._stderr)

    def start(self) -> None:
        if self._proc is not None:
            raise WorkerError("already_started", "the worker was already started")
        try:
            self._proc = self._popen(
                [str(self._python), "-I", str(self._script)],
                env=self._env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
                cwd=str(Path(self._script).parent),
            )
        except OSError as exc:
            raise WorkerError("spawn_failed", type(exc).__name__) from None
        threading.Thread(target=self._read_replies, name="ax01-reader", daemon=True).start()
        threading.Thread(target=self._read_stderr, name="ax01-stderr", daemon=True).start()

    def _read_stderr(self) -> None:
        proc = self._proc
        assert proc is not None and proc.stderr is not None
        for raw in proc.stderr:
            self._stderr.append(raw.decode("utf-8", "replace").rstrip()[:200])

    def _read_replies(self) -> None:
        proc = self._proc
        assert proc is not None and proc.stdout is not None
        while True:
            try:
                line = proc.stdout.readline(MAX_REPLY_BYTES + 1)
            except (OSError, ValueError):
                break
            if not line:
                break
            if len(line) > MAX_REPLY_BYTES or not line.endswith(b"\n"):
                self._violation("reply_too_large")
                break
            try:
                msg = _strict_loads(line)
            except (ValueError, RecursionError):
                self._violation("reply_not_json")
                break
            if (
                not isinstance(msg, dict)
                or msg.get("v") != 1
                or not isinstance(msg.get("ok"), bool)
            ):
                self._violation("reply_malformed")
                break
            rid = msg.get("id")
            with self._lock:
                slot = self._pending.pop(rid, None) if isinstance(rid, str) else None
                late = isinstance(rid, str) and rid in self._timed_out
            if slot is None:
                if late:
                    continue  # the answer to a request that already timed out is discarded, not used
                if rid is None and not msg["ok"]:
                    continue  # the worker's own refusal of an unreadable line
                self._violation("reply_unexpected_id")
                break
            slot[1].append(msg)
            slot[0].set()
        # end of output (or a violation): the process is gone or being killed; reap it, fail the waiters
        reason = self.terminated_reason or ""
        self._reap()
        self._fail_pending(
            "worker_protocol_violation" if reason.startswith("reply_") else "worker_crashed"
        )

    def _reap(self) -> None:
        proc = self._proc
        if proc is not None:
            try:
                self.exit_code = proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.exit_code = None

    def _violation(self, code: str) -> None:
        self.terminated_reason = self.terminated_reason or code
        self.kill()

    def _fail_pending(self, code: str) -> None:
        with self._lock:
            items = list(self._pending.values())
            self._pending.clear()
        for event, slot in items:
            slot.append({"_failure": code})
            event.set()

    def kill(self, reason: str | None = None) -> None:
        """End the whole process group now (resource violation, protocol violation, cleanup)."""
        if reason:
            self.terminated_reason = self.terminated_reason or reason
        proc = self._proc
        if proc is None or proc.poll() is not None:
            return
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            try:
                proc.kill()
            except OSError:
                pass

    def stop(self, grace: float = 3.0) -> None:
        """Polite shutdown, then terminate, then kill. Idempotent."""
        proc = self._proc
        if proc is None:
            return
        if proc.poll() is None:
            try:
                self.call("shutdown", {}, timeout=grace)
            except WorkerError:
                pass
            try:
                proc.wait(timeout=grace)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                    proc.wait(timeout=grace)
                except (subprocess.TimeoutExpired, ProcessLookupError, PermissionError):
                    self.kill()
        self._reap()
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            try:
                if stream:
                    stream.close()
            except OSError:
                pass
        self._fail_pending("worker_stopped")

    # ------------------------------------------------------------------ requests

    def call(self, op: str, params: dict[str, Any], timeout: float) -> dict[str, Any]:
        """One request and its reply. Raises :class:`WorkerError` for every failure."""
        proc = self._proc
        if proc is None or proc.poll() is not None or proc.stdin is None:
            raise WorkerError(self.terminated_reason and "worker_stopped" or "worker_not_running")
        with self._lock:
            self._counter += 1
            rid = f"w{self._counter}"
            event: threading.Event = threading.Event()
            slot: list[Any] = []
            self._pending[rid] = (event, slot)
        line = json.dumps(
            {"v": 1, "id": rid, "op": op, "params": params},
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode()
        if len(line) > MAX_REQUEST_BYTES:
            with self._lock:
                self._pending.pop(rid, None)
            raise WorkerError("request_too_large", "payload exceeds the worker request limit")
        try:
            with self._lock:
                proc.stdin.write(line + b"\n")
                proc.stdin.flush()
        except (OSError, ValueError):
            with self._lock:
                self._pending.pop(rid, None)
            raise WorkerError("worker_crashed", "the worker stopped accepting requests") from None
        if not event.wait(timeout):
            with self._lock:
                self._pending.pop(rid, None)
                self._timed_out.append(rid)
            raise WorkerError("worker_timeout", f"no reply within {timeout:g} s", op=op)
        msg = slot[0]
        if "_failure" in msg:
            code = msg["_failure"]
            if self.terminated_reason and self.terminated_reason.startswith("resource:"):
                raise WorkerError("resource_violation", self.terminated_reason[9:])
            raise WorkerError(code, self.terminated_reason or "")
        if not msg["ok"]:
            err = msg.get("error") if isinstance(msg.get("error"), dict) else {}
            raise WorkerError(
                "worker_error",
                str(err.get("message", ""))[:200],
                worker_code=str(err.get("code", ""))[:64],
            )
        result = msg.get("result")
        if not isinstance(result, dict):
            self._violation("reply_malformed")
            raise WorkerError("worker_protocol_violation", "reply lacks a result object")
        return result

    def hello(self, timeout: float = 60.0) -> dict[str, Any]:
        info = self.call("hello", {}, timeout)
        if info.get("protocol") != WORKER_PROTOCOL:
            self.kill("protocol_mismatch")
            raise WorkerError("worker_protocol_mismatch", "the worker speaks another protocol")
        return info
