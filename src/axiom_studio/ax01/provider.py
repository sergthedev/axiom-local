"""The AX-01 provider: pack, worker, state machine and resource policy (STUDIO-002).

The provider knows nothing about the Guard or datasets. It installs and verifies a model pack, starts one
supervised worker on an explicit request, reports its *real* state, and turns a bounded chat request into the
worker's raw text. Nothing is automatic: no load at start-up, no retry, no fallback to another router, no
repair of the output. The service joins the result to the Guard's request context.

States: ``unsupported`` (not Apple Silicon macOS), ``not_installed``, ``installed`` (present, not loaded),
``installing``, ``verifying``, ``loading``, ``ready``, ``busy``, ``unloading``, ``error`` (last failure, with a
stable code; the model is not loaded).
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import platform
import secrets
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import INSTALLED_SCHEMA, WORKER_PROTOCOL
from .client import WorkerClient, WorkerError
from .manifest import (
    PackError,
    installed_pack_dir,
    load_registry,
    read_json,
    verify_pack,
)
from .resources import (
    GB,
    ResourceLimits,
    ResourceMonitor,
    SampleError,
    sample_os,
    violation,
)

STATES = (
    "unsupported",
    "not_installed",
    "installed",
    "installing",
    "verifying",
    "loading",
    "ready",
    "busy",
    "unloading",
    "error",
)
DEFAULT_REQUEST_TIMEOUT_S = 45.0
MAX_REQUEST_TIMEOUT_S = 120.0
LOAD_TIMEOUT_S = 180.0
PACK_ENV = (
    "AXIOM_AX01_PACK_DIR"  # development and test override; the installed record is the product path
)


def supported_platform() -> bool:
    return platform.system() == "Darwin" and platform.machine() == "arm64"


def _atomic_json(path: Path, obj: Any) -> None:
    import json

    from axiom_studio.store import atomic_write

    atomic_write(path, json.dumps(obj, indent=2, sort_keys=True).encode() + b"\n")


class Ax01Provider:
    def __init__(
        self,
        data_dir: Path | None,
        *,
        worker_script: Path | None = None,
        registry: dict[str, Any] | None = None,
        limits: ResourceLimits | None = None,
        sampler: Callable[[int | None], dict[str, Any]] = sample_os,
        client_factory: Callable[..., WorkerClient] = WorkerClient,
        platform_ok: Callable[[], bool] = supported_platform,
        pack_override: Path | None = None,
        monitor_interval: float = 1.0,
    ) -> None:
        self.data_dir = data_dir
        self.worker_script = worker_script or Path(__file__).with_name("worker.py")
        self.registry = registry if registry is not None else load_registry()
        self.limits = limits or ResourceLimits()
        self._sampler = sampler
        self._client_factory = client_factory
        self._platform_ok = platform_ok
        self._pack_override = pack_override
        self._monitor_interval = monitor_interval
        self.request_timeout_s = DEFAULT_REQUEST_TIMEOUT_S
        self._lock = threading.RLock()  # state fields
        self._op = threading.Lock()  # one load/unload/install/generate at a time
        self._state = "unsupported" if not platform_ok() else "not_installed"
        self._phase: str | None = None
        self._error: dict[str, str] | None = None
        self._client: WorkerClient | None = None
        self._monitor: ResourceMonitor | None = None
        self._entry: dict[str, Any] | None = None
        self._pack_dir: Path | None = None
        self._hello: dict[str, Any] | None = None
        self._baseline_swap = 0.0
        self.last_load: dict[str, Any] | None = None
        self.verification: dict[str, Any] | None = (
            None  # what was actually checked for the loaded model
        )
        self.last_request: dict[str, Any] | None = None
        self.requests_made = 0
        self._cancelled = threading.Event()
        self._refresh_installed()

    # ------------------------------------------------------------------ pack discovery

    def _resolve_pack(self) -> Path | None:
        if self._pack_override is not None:
            return self._pack_override
        env = os.environ.get(PACK_ENV)
        if env:
            return Path(env)
        if self.data_dir is None:
            return None
        found = installed_pack_dir(self.data_dir)
        return found[0] if found else None

    def _refresh_installed(self) -> None:
        with self._lock:
            if self._state in (
                "unsupported",
                "loading",
                "verifying",
                "ready",
                "busy",
                "unloading",
                "installing",
            ):
                return
            try:
                pack = self._resolve_pack()
            except PackError as exc:
                self._state, self._error = "error", {"code": exc.code, "message": exc.message}
                return
            if pack is None or not (pack / "manifest.json").is_file():
                self._state, self._pack_dir, self._entry = "not_installed", None, None
                return
            try:
                report, entry = verify_pack(pack, self.registry, hash_files=False)
            except PackError as exc:
                self._state, self._error = "error", {"code": exc.code, "message": exc.message}
                return
            if not report.ok:
                self._state = "error"
                self._error = {
                    "code": "pack_verification_failed",
                    "message": "; ".join(report.problems[:3]),
                }
                return
            self._pack_dir, self._entry = pack, entry
            self._state = "installed"
            self._error = None

    # ------------------------------------------------------------------ status

    def _set(
        self, state: str, phase: str | None = None, error: dict[str, str] | None = None
    ) -> None:
        with self._lock:
            self._state, self._phase = state, phase
            if error is not None or state in ("ready", "installed", "not_installed"):
                self._error = error

    def _check_alive(self) -> None:
        """A model that is shown as ready must still have a live worker (crash, kill, resource stop)."""
        with self._lock:
            client = self._client
            if self._state != "ready" or client is None or client.alive:
                return
        if self._op.acquire(blocking=False):
            try:
                with self._lock:
                    if (
                        self._state in ("ready", "busy")
                        and self._client is client
                        and not client.alive
                    ):
                        reason = client.terminated_reason or "exited"
                        code = (
                            "resource_violation"
                            if reason.startswith("resource:")
                            else "worker_exited"
                        )
                        message = (
                            reason[9:]
                            if code == "resource_violation"
                            else f"exit code {client.exit_code}"
                        )
                        self._error = {"code": code, "message": message}
                        self._state, self._phase = "error", None
                        monitor, self._monitor, self._client, self._hello = (
                            self._monitor,
                            None,
                            None,
                            None,
                        )
                    else:
                        return
                if monitor is not None:
                    monitor.stop()
                client.stop()
                self.verification = None
            finally:
                self._op.release()

    def status(self) -> dict[str, Any]:
        self._check_alive()
        with self._lock:
            state = self._state
            entry = self._entry
            pack: dict[str, Any] | None = None
            if entry is not None:
                pack = {
                    "pack_id": entry["pack_id"],
                    "pack_version": entry["pack_version"],
                    "display_name": entry.get("display_name"),
                    "note": entry.get("status"),
                    "model": {
                        "repo_id": entry["model"]["repo_id"],
                        "revision": entry["model"]["revision"],
                        "dtype": entry["model"].get("dtype"),
                    },
                    "adapter": {
                        "sha256": entry["adapter"]["files"]["adapters.safetensors"]["sha256"],
                        "config_sha256": entry["adapter"]["files"]["adapter_config.json"]["sha256"],
                        "tensors": entry["adapter"]["tensors"],
                        "parameters": entry["adapter"]["parameters"],
                    },
                    "runtime": entry["runtime"],
                    "prompt": entry["prompt"],
                    "decoding": entry["decoding"],
                }
            monitor = self._monitor
            return {
                "state": state,
                "phase": self._phase,
                "reason": None
                if state in ("ready", "busy", "installed", "loading", "verifying")
                else state,
                "error": self._error,
                "pack": pack,
                "protocol": WORKER_PROTOCOL,
                "worker": None
                if self._hello is None
                else {
                    "python": self._hello.get("python_full"),
                    "mlx": self._hello.get("mlx"),
                    "mlx-lm": self._hello.get("mlx-lm"),
                    "offline": self._hello.get("offline"),
                    "network_guard": self._hello.get("network_guard"),
                },
                "limits": {
                    "mlx_peak_gb": self.limits.mlx_peak_gb,
                    "rss_gb": self.limits.rss_gb,
                    "swap_growth_gb": self.limits.swap_growth_gb,
                    "request_timeout_s": self.request_timeout_s,
                    "max_new_tokens": entry["decoding"]["max_new_tokens"] if entry else 256,
                },
                "verification": self.verification if state in ("ready", "busy") else None,
                "last_load": self.last_load,
                "last_request": self.last_request,
                "requests_made": self.requests_made,
                "monitor": None
                if monitor is None
                else {
                    "samples": monitor.samples,
                    "peak_rss_gb": round(monitor.peak_rss_gb, 3),
                    "last": monitor.last,
                },
                "states": list(STATES),
            }

    @property
    def state(self) -> str:
        with self._lock:
            return self._state

    @property
    def ready(self) -> bool:
        return self.state in ("ready", "busy")

    # ------------------------------------------------------------------ install and remove

    def install(self, source: Path) -> dict[str, Any]:
        """Verify a pack folder, copy it into the app data folder, verify the copy, record it atomically."""
        if self.data_dir is None:
            raise PackError("persistence_unavailable", "no data folder is configured for packs")
        with self._op:
            if self.state in ("loading", "verifying", "ready", "busy", "unloading"):
                raise PackError("model_loaded", "unload the model before installing a pack")
            self._set("installing", "verifying the source")
            staging: Path | None = None
            try:
                report, entry = verify_pack(source, self.registry)
                report.raise_if_bad()
                packs = self.data_dir / "ax01" / "packs"
                packs.mkdir(parents=True, exist_ok=True)
                name = f"{entry['pack_id']}-{entry['pack_version']}"
                staging = packs / f".staging-{secrets.token_hex(4)}"
                self._set("installing", "copying")
                self._copy_tree(source, staging)
                self._set("installing", "verifying the copy")
                copy_report, _ = verify_pack(staging, self.registry)
                copy_report.raise_if_bad()
                final = packs / name
                backup: Path | None = None
                if final.exists():
                    backup = packs / f".old-{secrets.token_hex(4)}"
                    os.replace(final, backup)
                try:
                    os.replace(staging, final)
                    staging = None
                    _atomic_json(
                        self.data_dir / "ax01" / "installed.json",
                        {
                            "schema": INSTALLED_SCHEMA,
                            "dir": name,
                            "pack_id": entry["pack_id"],
                            "pack_version": entry["pack_version"],
                        },
                    )
                except BaseException:
                    if backup is not None and not final.exists():
                        os.replace(backup, final)  # roll back
                    raise
                if backup is not None:
                    shutil.rmtree(backup, ignore_errors=True)
                self._set("installed")
                self._refresh_installed()
                return {
                    "installed": True,
                    "pack_id": entry["pack_id"],
                    "pack_version": entry["pack_version"],
                    "files_verified": report.files_checked,
                    "bytes_verified": report.bytes_checked,
                }
            except BaseException as exc:
                self._set("not_installed")
                self._refresh_installed()
                if isinstance(exc, OSError):
                    raise PackError(
                        "install_failed", f"could not install the pack ({type(exc).__name__})"
                    ) from None
                raise
            finally:
                if staging is not None:
                    shutil.rmtree(staging, ignore_errors=True)

    @staticmethod
    def _copy_tree(source: Path, dest: Path) -> None:
        """Copy a pack (APFS clone when the volume allows it, an ordinary copy otherwise)."""
        cp = ["/bin/cp", "-cR", str(source), str(dest)]
        try:
            subprocess.run(
                cp, check=True, capture_output=True, timeout=1800, stdin=subprocess.DEVNULL
            )
            return
        except (OSError, subprocess.SubprocessError):
            shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(source, dest, symlinks=True)

    def remove(self) -> dict[str, Any]:
        if self.data_dir is None:
            raise PackError("persistence_unavailable", "no data folder is configured for packs")
        with self._op:
            if self.state in ("loading", "verifying", "ready", "busy", "unloading"):
                raise PackError("model_loaded", "unload the model before removing the pack")
            found = installed_pack_dir(self.data_dir)
            if found is None:
                return {"removed": False}
            pack, _ = found
            (self.data_dir / "ax01" / "installed.json").unlink(missing_ok=True)
            shutil.rmtree(pack, ignore_errors=True)
            self._set("not_installed")
            self._refresh_installed()
            return {"removed": True}

    # ------------------------------------------------------------------ load / unload

    def _worker_env(self) -> dict[str, str]:
        cache = (self.data_dir / "ax01" / "cache") if self.data_dir else Path("/nonexistent-cache")
        with contextlib.suppress(OSError):
            cache.mkdir(parents=True, exist_ok=True)
        return {
            "PATH": "/usr/bin:/bin",
            "HOME": str(cache),
            "TMPDIR": os.environ.get("TMPDIR", "/tmp"),
            "HF_HOME": str(cache),
            "XDG_CACHE_HOME": str(cache),
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "NO_COLOR": "1",
            "LANG": "en_US.UTF-8",
        }

    def load(self, on_status: Callable[[], None] | None = None) -> dict[str, Any]:
        with self._op:
            with self._lock:
                if self._state in ("ready", "busy"):
                    raise PackError("already_loaded", "the model is already loaded")
                if self._state == "unsupported":
                    raise PackError("unsupported_platform", "AX-01 needs macOS on Apple Silicon")
            self._refresh_installed()
            if self.state != "installed":
                err = self._error or {
                    "code": "not_installed",
                    "message": "no model pack is installed",
                }
                raise PackError(err["code"], err["message"])
            assert self._pack_dir is not None and self._entry is not None
            pack, entry = self._pack_dir, self._entry
            self._cancelled.clear()
            self._set("verifying", "hashing the model and adapter files")
            try:
                report, _ = verify_pack(pack, self.registry, hash_files=True)
                # the runtime tree was verified at install; here only the model and adapter are re-hashed
                if report.problems and any(not p.startswith("runtime:") for p in report.problems):
                    report.problems = [p for p in report.problems if not p.startswith("runtime:")]
                    report.ok = False
                else:
                    report.ok = True
                report.raise_if_bad()
                try:
                    baseline = self._sampler(None)
                except SampleError as exc:
                    raise PackError(
                        "invalid_sample", "the system could not be sampled; not loading"
                    ) from exc
                bad = violation({**baseline, "rss_gb": None}, self.limits, baseline["swap_used_gb"])
                if bad:
                    raise PackError(
                        bad, "the system is already beyond a resource limit; not loading"
                    )
                self._baseline_swap = baseline["swap_used_gb"]
                self._set("loading", "starting the worker")
                if on_status:
                    on_status()
                client = self._client_factory(
                    pack / "runtime" / "bin" / "python3.12",
                    self.worker_script,
                    env=self._worker_env(),
                )
                client.start()
                self._client = client
                hello = client.hello(timeout=60.0)
                if hello.get("network_guard") is not True or hello.get("offline") != {
                    "HF_HUB_OFFLINE": "1",
                    "TRANSFORMERS_OFFLINE": "1",
                }:
                    raise WorkerError(
                        "offline_not_enforced", "the worker did not confirm offline mode"
                    )
                self._hello = hello
                monitor = ResourceMonitor(
                    client.pid or 0,
                    self.limits,
                    self._baseline_swap,
                    lambda code: client.kill(f"resource:{code}"),
                    interval=self._monitor_interval,
                    sampler=self._sampler,
                )
                monitor.start()
                self._monitor = monitor
                self._set("loading", "loading the model and adapter")
                expect = {
                    "versions": entry["runtime"]["packages"],
                    "python": entry["runtime"]["python"],
                    "stop_token_ids": entry["decoding"]["stop_token_ids"],
                    "max_new_tokens": entry["decoding"]["max_new_tokens"],
                    "system_sha256": entry["prompt"]["system_sha256"],
                    "insight_system_sha256": (entry.get("insight") or {})
                    .get("prompt", {})
                    .get("system_sha256"),
                    "lora": entry["adapter"]["lora"],
                    "tensors": entry["adapter"]["tensors"],
                    "parameters": entry["adapter"]["parameters"],
                }
                t0 = time.perf_counter()
                result = client.call(
                    "load",
                    {
                        "model_dir": str(pack / "model"),
                        "adapter_dir": str(pack / "adapter"),
                        "expect": expect,
                        "memory_limit_bytes": int(self.limits.mlx_peak_gb * GB),
                    },
                    timeout=LOAD_TIMEOUT_S,
                )
                if result.get("mlx_peak_bytes", 0) / GB > self.limits.mlx_peak_gb:
                    client.kill("resource:mlx_peak_limit")
                    raise WorkerError("resource_violation", "mlx_peak_limit")
                after = self._sampler(client.pid)
                self.last_load = {
                    "seconds": result.get("load_seconds"),
                    "wall_seconds": round(time.perf_counter() - t0, 3),
                    "mlx_active_bytes": result.get("mlx_active_bytes"),
                    "mlx_peak_bytes": result.get("mlx_peak_bytes"),
                    "rss_gb": after["rss_gb"],
                    "swap_used_gb": after["swap_used_gb"],
                    "swap_baseline_gb": self._baseline_swap,
                    "adapter": result.get("adapter"),
                    "stop_token_ids": result.get("stop_token_ids"),
                    "baseline_swap_gb": self._baseline_swap,
                }
                self.verification = {
                    "files_hashed": report.files_checked,
                    "bytes_hashed": report.bytes_checked,
                    "model_revision": entry["model"]["revision"],
                    "adapter_sha256": entry["adapter"]["files"]["adapters.safetensors"]["sha256"],
                    "adapter_config_sha256": entry["adapter"]["files"]["adapter_config.json"][
                        "sha256"
                    ],
                    "worker_protocol": hello.get("protocol"),
                    "worker_python": hello.get("python_full"),
                    "runtime_packages": {"mlx": hello.get("mlx"), "mlx-lm": hello.get("mlx-lm")},
                    "offline_confirmed": True,  # the load is refused unless the worker confirmed it
                    "socket_guard": hello.get("network_guard") is True,
                    "adapter_tensors": (result.get("adapter") or {}).get("tensors"),
                    "adapter_parameters": (result.get("adapter") or {}).get("parameters"),
                    "adapter_all_finite": (result.get("adapter") or {}).get("all_finite"),
                    "adapter_equals_saved_file": (result.get("adapter") or {}).get(
                        "loaded_equals_saved"
                    ),
                    "stop_token_ids": result.get("stop_token_ids"),
                    "generated_tokens_during_load": 0,
                }
                self._set("ready")
                return self.last_load
            except BaseException as exc:
                self._teardown()
                code, msg = self._describe(exc)
                self._set("error", None, {"code": code, "message": msg})
                if isinstance(exc, (PackError, WorkerError)):
                    raise
                raise PackError(code, msg) from None

    @staticmethod
    def _describe(exc: BaseException) -> tuple[str, str]:
        if isinstance(exc, (PackError, WorkerError)):
            code = exc.code
            extra = exc.details.get("worker_code") if hasattr(exc, "details") else None
            return (f"{code}:{extra}" if extra else code), exc.message[:200]
        return "load_failed", type(exc).__name__

    def _teardown(self) -> None:
        monitor, client = self._monitor, self._client
        self._monitor = self._client = None
        self.verification = None
        if monitor is not None:
            monitor.stop()
        if client is not None:
            client.stop()
        self._hello = None

    def unload(self) -> dict[str, Any]:
        with self._op:
            if self.state not in ("ready", "busy", "error", "loading"):
                return {"unloaded": False, "state": self.state}
            self._set("unloading")
            result: dict[str, Any] = {}
            client = self._client
            if client is not None and client.alive:
                try:
                    result = client.call("unload", {}, timeout=30.0)
                except WorkerError:
                    pass
            self._teardown()
            self._set("not_installed")
            self._refresh_installed()
            return {"unloaded": True, **{k: v for k, v in result.items() if k.startswith("mlx_")}}

    # ------------------------------------------------------------------ one request

    def generate(
        self,
        messages: list[dict[str, str]],
        timeout_s: float | None = None,
        purpose: str = "planner",
    ) -> dict[str, Any]:
        """Run one bounded request. Raises WorkerError (stable codes); never retries or repairs.

        ``purpose`` selects the fixed system-instruction contract the worker enforces: the planner (default,
        unchanged) or ``insight`` (a separate interpretation contract with its own prompt hash and token cap).
        """
        if purpose not in ("planner", "insight"):
            raise PackError("invalid_purpose", "unknown request purpose")
        timeout = min(MAX_REQUEST_TIMEOUT_S, timeout_s or self.request_timeout_s)
        with self._lock:
            if self._state != "ready":
                raise PackError("not_ready", "the model is not loaded")
            self._state = "busy"
        assert self._client is not None and self._entry is not None
        client, entry = self._client, self._entry
        max_tokens = entry["decoding"]["max_new_tokens"]
        params_extra: dict[str, Any] = {}
        if purpose == "insight":
            cfg = entry.get("insight")
            if not cfg:
                self._set("ready")
                raise PackError("insight_unsupported", "this pack has no insight contract")
            max_tokens = min(max_tokens, int(cfg["max_new_tokens"]))
            params_extra = {"purpose": "insight"}
        self.requests_made += 1
        t0 = time.perf_counter()
        monitor = self._monitor
        try:
            result = client.call(
                "generate",
                {
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "timeout_s": timeout,
                    **params_extra,
                },
                timeout=timeout + 10.0,
            )
        except WorkerError as exc:
            if exc.code == "worker_timeout":
                with contextlib.suppress(WorkerError):
                    client.call("cancel", {}, timeout=3.0)
                    # the worker stops at its next token; the late answer is discarded by the client
            if exc.code in (
                "worker_crashed",
                "worker_protocol_violation",
                "resource_violation",
                "worker_stopped",
            ):
                self._teardown()
                self._set("error", None, {"code": exc.code, "message": exc.message[:200]})
            else:
                self._set("ready")
            self.last_request = {
                "status": exc.code,
                "wall_ms": round((time.perf_counter() - t0) * 1000, 1),
            }
            raise
        wall_ms = round((time.perf_counter() - t0) * 1000, 1)
        peak_over = result.get("mlx_peak_bytes", 0) / GB > self.limits.mlx_peak_gb
        self.last_request = {
            "status": result.get("status"),
            "wall_ms": wall_ms,
            "elapsed_ms": result.get("elapsed_ms"),
            "prompt_tokens": result.get("prompt_tokens"),
            "generation_tokens": result.get("generation_tokens"),
            "finish_reason": result.get("finish_reason"),
            "generation_tps": result.get("generation_tps"),
            "mlx_peak_bytes": result.get("mlx_peak_bytes"),
            "mlx_active_bytes": result.get("mlx_active_bytes"),
            "rss_peak_gb": round(monitor.peak_rss_gb, 3) if monitor else None,
        }
        if peak_over:
            client.kill("resource:mlx_peak_limit")
            self._teardown()
            self._set("error", None, {"code": "resource_violation", "message": "mlx_peak_limit"})
            raise WorkerError("resource_violation", "mlx_peak_limit")
        self._set("ready")
        return result

    def cancel(self) -> bool:
        """Ask the running request to stop at its next token (no effect when idle)."""
        client = self._client
        if client is None or not client.alive or self.state != "busy":
            return False
        try:
            client.call("cancel", {}, timeout=3.0)
        except WorkerError:
            return False
        return True

    def shutdown(self) -> None:
        """Stop the worker and every child (application exit). Safe to call at any time."""
        with self._lock:
            client = self._client
        if client is not None:
            client.kill("shutdown")
        self._teardown()


def system_sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


__all__ = ["Ax01Provider", "STATES", "PACK_ENV", "read_json", "system_sha256"]
