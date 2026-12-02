"""The Studio application service: authoritative state and the explicit operation table (ADR 0013).

The service holds the loaded datasets, the one Guard of the session, every pending preview, every
result and passport. The desktop UI is a view: it asks, and shows what the service answers. Approval
is never synthesized anywhere else: the token and digest the UI submits are the ones this service
issued, and the Guard checks them, once, against the current dataset snapshot.

Operations are an explicit allow-list (``Service.operations``); there is no generic command, shell,
query or free path operation. Paths arrive only for the three file operations, from the desktop
shell's grant table (a file the person picked or dropped), and are re-checked here.
"""

from __future__ import annotations

import dataclasses
import json
import os
import secrets
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from axiom import __version__ as axiom_version
from axiom.canonical import canonical_dumps, sha256_hex
from axiom.engine import CANCELLABLE_OPERATIONS, AnalysisResult, execute
from axiom.environment import capture_environment
from axiom.errors import AxiomError, InputError, PlanError
from axiom.ingest import CsvProfile, Dataset, load_csv_bytes
from axiom.limits import DEFAULT_LIMITS, Limits
from axiom.passport import (
    PassportError,
    dumps_passport,
    integrity_checks,
    loads_passport,
    profile_from_dict,
    result_problems,
)
from axiom.plan import POLICY_VERSION, parse_plan_object
from axiom.replay import AnalysisFailed, VerifyError, analyze, replay
from axiom_router import GUARD_POLICY_VERSION, Guard, GuardError, Review, ReviewStatus
from axiom_router.prompt import RouterInputError, chat_messages
from axiom_router.rules import RULES_VERSION, RuleRouter
from axiom_router.schema import display_name, project_schema

from . import PROTOCOL_VERSION, SERVICE_VERSION
from .ax01.client import WorkerError
from .ax01.manifest import PackError
from .ax01.provider import Ax01Provider
from .csvprobe import file_problem, probe_file
from .diagnostics import DiagnosticCounts, planner_diagnostic
from .display_ops import (
    DisplayOpError,
    axis_domain,
    cluster_members,
    display_histogram,
    eligibility_preview,
)
from .insights_service import InsightRuntime
from .store import Store, StoreError

MAX_DATASETS = 4
MAX_ANALYSES = 24
MAX_VIEWS = 256
MAX_PREVIEW_ROWS = 200
MAX_PLOT_POINTS = 2000
MAX_CELL_CHARS = 200
PLAN_VERSION = "axiom.plan/1"


class ServiceError(Exception):
    """A refusal with a stable code. Shown to the person as is; never reworded into success."""

    def __init__(self, code: str, message: str, **details: Any) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.details = details
        self.type = "ServiceError"


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return (
            value if value == value and value not in (float("inf"), float("-inf")) else str(value)
        )
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_jsonable(v) for v in value]
    return str(value)


def error_fields(exc: BaseException) -> tuple[str, str, str, dict[str, Any]]:
    """Map any exception to ``(code, message, type, details)`` without leaking internals."""
    if isinstance(exc, (AxiomError, ServiceError)):
        return exc.code, exc.message, type(exc).__name__, _jsonable(exc.details)
    if isinstance(exc, (PackError, WorkerError)):
        return exc.code, exc.message, type(exc).__name__, _jsonable(exc.details)
    if isinstance(exc, (RouterInputError, StoreError, PassportError, VerifyError)):
        return (
            getattr(exc, "code", "error"),
            getattr(exc, "message", str(exc)),
            type(exc).__name__,
            {},
        )
    if isinstance(exc, AnalysisFailed):
        response = exc.response
        err = response.get("error") or {}
        return (
            "analysis_failed",
            "the fresh-process analysis did not produce a result",
            "AnalysisFailed",
            _jsonable({"status": response.get("status"), "error": err}),
        )
    return "internal_error", "the service hit an unexpected error", type(exc).__name__, {}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(slots=True)
class LoadedDataset:
    id: str
    name: str
    path: str
    dataset: Dataset
    profile: CsvProfile
    n_bytes: int
    n_missing: dict[str, int]
    n_distinct: dict[str, int]
    loaded_utc: str


@dataclass(slots=True)
class AnalysisRecord:
    id: str
    result: AnalysisResult
    created_utc: str
    dataset_name: str
    path: str | None
    profile: CsvProfile | None
    n_bytes: int | None
    confirmation: dict[str, Any] | None
    source: str
    provenance: str  # "executed" (this session) or "saved_file"
    compute_seconds: float | None = None
    saved: bool = False
    save_error: str | None = None
    passport: dict[str, Any] | None = None
    passport_text: str | None = None
    passport_matches: bool | None = None
    replays: list[dict[str, Any]] = field(default_factory=list)


def _path_param(params: dict[str, Any], key: str = "path") -> str:
    value = params.get(key)
    if not isinstance(value, str) or not value or len(value) > 4096 or "\x00" in value:
        raise ServiceError("invalid_params", f"{key} must be a non-empty path string")
    return value


def _only(params: dict[str, Any], allowed: set[str], required: set[str] | None = None) -> None:
    extra = set(params) - allowed
    if extra:
        raise ServiceError("invalid_params", "unexpected parameter", names=sorted(extra))
    missing = (required if required is not None else allowed) - set(params)
    if missing:
        raise ServiceError("invalid_params", "missing parameter", names=sorted(missing))


def _id_param(params: dict[str, Any], key: str) -> str:
    value = params.get(key)
    if not isinstance(value, str) or not (1 <= len(value) <= 64) or not value.isalnum():
        raise ServiceError("invalid_params", f"{key} must be an identifier")
    return value


class Service:
    def __init__(
        self,
        data_dir: str | os.PathLike[str] | None = None,
        *,
        limits: Limits = DEFAULT_LIMITS,
        ax01: Ax01Provider | None = None,
    ) -> None:
        self.limits = limits
        self.store = Store(data_dir)
        self._lock = threading.RLock()
        self._datasets: OrderedDict[str, LoadedDataset] = OrderedDict()
        self._active: str | None = None
        self._guard: Guard | None = None
        self._views: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._analyses: OrderedDict[str, AnalysisRecord] = OrderedDict()
        self._rules = RuleRouter()
        self.ax01 = Ax01Provider(Path(data_dir) if data_dir else None) if ax01 is None else ax01
        self.insights = InsightRuntime(self)
        self.diagnostics = (
            DiagnosticCounts()
        )  # counts of closed identifiers; memory only (INT-001B T1)
        self._inflight: Any = None  # the Guard request context of the AX-01 request being served
        # Cooperative cancellation of the confirmed run being computed (Issue #34). Set by the light
        # cancel_run operation; checked by operations that support it between units of work.
        self._run_cancel = threading.Event()
        self._run_active = False
        self._run_operation: str | None = None
        self._inflight_cancelled = False
        # name -> (handler, heavy). Heavy operations touch files or compute and run off the reader.
        self.operations: dict[str, tuple[Any, bool]] = {
            "hello": (self.op_hello, False),
            "engine_status": (self.op_engine_status, True),
            "get_settings": (self.op_get_settings, False),
            "set_settings": (self.op_set_settings, False),
            "probe_csv": (self.op_probe_csv, True),
            "load_dataset": (self.op_load_dataset, True),
            "list_datasets": (self.op_list_datasets, False),
            "activate_dataset": (self.op_activate_dataset, False),
            "close_dataset": (self.op_close_dataset, False),
            "preview_rows": (self.op_preview_rows, False),
            "histogram": (self.op_histogram, True),
            "preview_eligibility": (self.op_preview_eligibility, True),
            "load_matching_dataset": (self.op_load_matching_dataset, True),
            "cluster_members": (self.op_cluster_members, True),
            "propose_plan": (self.op_propose_plan, False),
            "propose_rules": (self.op_propose_rules, False),
            "edit_plan": (self.op_edit_plan, False),
            "cancel_preview": (self.op_cancel_preview, False),
            "confirm_run": (self.op_confirm_run, True),
            "cancel_run": (self.op_cancel_run, False),
            "get_analysis": (self.op_get_analysis, False),
            "plot_data": (self.op_plot_data, True),
            "create_passport": (self.op_create_passport, True),
            "replay_passport": (self.op_replay_passport, True),
            "export_artifact": (self.op_export_artifact, True),
            "list_recent": (self.op_list_recent, False),
            "open_saved": (self.op_open_saved, True),
            "open_passport": (self.op_open_passport, True),
            "ax01_status": (self.op_ax01_status, False),
            "ax01_install": (self.op_ax01_install, False),
            "ax01_remove": (self.op_ax01_remove, False),
            "ax01_load": (self.op_ax01_load, False),
            "ax01_unload": (self.op_ax01_unload, False),
            "ax01_propose": (self.op_ax01_propose, False),
            "ax01_cancel": (self.op_ax01_cancel, False),
            "insight_get": (self.op_insight_get, False),
            "insight_generate": (self.op_insight_generate, False),
            "insight_cancel": (self.op_insight_cancel, False),
            "shutdown": (self.op_shutdown, False),
        }
        # Work lanes. Light operations answer on the reader thread; heavy ones (files, computation)
        # run one at a time on the heavy worker; model operations run on their own worker, so
        # loading or asking the model never delays the Core, and cancel and status are always light.
        self.model_ops = frozenset(
            {
                "ax01_install",
                "ax01_remove",
                "ax01_load",
                "ax01_unload",
                "ax01_propose",
                "insight_generate",
            }
        )
        self.shutdown_requested = False

    # ------------------------------------------------------------------ dispatch

    def dispatch(self, op: str, params: dict[str, Any]) -> Any:
        handler, _ = self.operations[op]
        return handler(params)

    def is_heavy(self, op: str) -> bool:
        return self.operations[op][1]

    def lane(self, op: str) -> str:
        if op in self.model_ops:
            return "model"
        return "heavy" if self.operations[op][1] else "light"

    def close(self) -> None:
        """End every owned child process (the AX-01 worker). Safe to call more than once."""
        self.ax01.shutdown()

    # ------------------------------------------------------------------ status and settings

    def op_hello(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, set())
        return {
            "protocol": PROTOCOL_VERSION,
            "service_version": SERVICE_VERSION,
            "axiom_version": axiom_version,
            "guard_policy": GUARD_POLICY_VERSION,
            "plan_policy": POLICY_VERSION,
            "plan_schema": PLAN_VERSION,
            "persistence": {"available": self.store.available},
            "capabilities": self._capabilities(),
            "modes": {
                "manual": {"state": "available"},
                "rules": {"state": "available", "version": RULES_VERSION},
                "ax01": self._ax01_mode(),
            },
            "limits": {
                "max_bytes": self.limits.max_bytes,
                "max_rows": self.limits.max_rows,
                "max_columns": self.limits.max_columns,
                "max_k": self.limits.max_k,
            },
            "settings": self.store.settings(),
        }

    def _capabilities(self) -> dict[str, Any]:
        """Versioned handshake: what this service speaks and what each component is."""
        from axiom_router.prompt import PROMPT_VERSION

        from .ax01 import WORKER_PROTOCOL

        return {
            "schema": "axiom.studio-capabilities/1",
            "operations": sorted(op for op in self.operations if op != "shutdown"),
            "ax01_worker_protocol": WORKER_PROTOCOL,
            "storage": self.store.storage_info(),
            "components": {
                "service": SERVICE_VERSION,
                "core": axiom_version,
                "guard_policy": GUARD_POLICY_VERSION,
                "plan_policy": POLICY_VERSION,
                "prompt_contract": PROMPT_VERSION,
                "ax01_packs": [
                    f"{p['pack_id']} {p['pack_version']}" for p in self.ax01.registry["packs"]
                ],
            },
        }

    def op_engine_status(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, set())
        env = capture_environment()
        return {
            "axiom_version": axiom_version,
            "python": env["python"]["version"],
            "implementation": env["python"]["implementation"],
            "os": env["os"]["platform"],
            "machine": env["os"]["machine"],
            "packages": env["packages"],
            "numerical_backend": env["numerical_backend"],
            "code": env["code"],
            "threads": {
                "fit_limit_probe": env["threads"]["fit_limit_probe"],
                "blas_thread_control": env["threads"]["blas_thread_control"],
            },
            "persistence": {"available": self.store.available},
        }

    def op_get_settings(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, set())
        return {"settings": self.store.settings(), "persistent": self.store.available}

    def op_set_settings(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"patch"})
        patch = params["patch"]
        if not isinstance(patch, dict):
            raise ServiceError("invalid_params", "patch must be an object")
        try:
            settings = self.store.update_settings(patch)
        except OSError as exc:
            raise ServiceError(
                "settings_not_saved", f"could not write settings ({type(exc).__name__})"
            ) from exc
        return {"settings": settings, "persistent": self.store.available}

    def _ax01_mode(self) -> dict[str, Any]:
        status = self.ax01.status()
        return {
            "state": status["state"],
            "reason": (status["error"] or {}).get("code", status["state"]),
        }

    # ------------------------------------------------------------------ AX-01 (optional model)

    def op_ax01_status(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, set())
        return self.ax01.status()

    def op_ax01_install(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"path"})
        out = self.ax01.install(Path(_path_param(params)))
        return {**out, "status": self.ax01.status()}

    def op_ax01_remove(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, set())
        out = self.ax01.remove()
        return {**out, "status": self.ax01.status()}

    def op_ax01_load(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, set())
        self.ax01.load()
        return self.ax01.status()

    def op_ax01_unload(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, set())
        self.cancel_ax01_request()
        out = self.ax01.unload()
        return {**out, "status": self.ax01.status()}

    def cancel_ax01_request(self) -> bool:
        """Withdraw the request being served; a late answer is refused as stale by the Guard."""
        insight = self.insights.cancel()
        with self._lock:
            context, guard = self._inflight, self._guard
            if context is None or guard is None:
                return insight
            self._inflight_cancelled = True
        guard.cancel_request(context)
        self.ax01.cancel()
        return True

    def op_ax01_cancel(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, set())
        return {"cancelled": self.cancel_ax01_request()}

    # ------------------------------------------------------------------ AX-01 Insights

    def op_insight_get(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"analysis_id", "language", "context"}, {"analysis_id", "language"})
        return self.insights.get(params)

    def op_insight_generate(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"analysis_id", "language", "context"}, {"analysis_id", "language"})
        return self.insights.generate(params)

    def op_insight_cancel(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, set())
        return {"cancelled": self.insights.cancel()}

    def preempt(self, op: str) -> None:
        """A planner request outranks an insight request: withdraw a running insight first."""
        if op == "ax01_propose":
            self.insights.cancel()

    def op_ax01_propose(self, params: dict[str, Any]) -> dict[str, Any]:
        """Ask AX-01 for a candidate and give it to the Guard exactly as a router answer.

        The model receives the Guard's router input (the request and the schema projection) and
        nothing else: no rows, paths, dataset identity or confirmation token. The answer is reviewed
        against the request context captured *before* inference; a late, duplicate or cross-dataset
        answer is refused as stale. Nothing here executes a plan: a valid PLAN becomes a preview
        that only the person can confirm.
        """
        _only(params, {"dataset_id", "request"})
        guard, _ = self._require_guard(_id_param(params, "dataset_id"))
        if not self.ax01.ready:
            raise ServiceError("ax01_not_ready", "AX-01 is not loaded", state=self.ax01.state)
        context = guard.begin_request(
            params["request"]
        )  # RouterInputError for empty/over-long text
        with self._lock:
            self._inflight, self._inflight_cancelled = context, False
        extra: dict[str, Any] = {
            "router": self._ax01_identity(),
            "router_input": {
                "request": context.router_input.request,
                "schema": context.router_input.schema,
            },
        }
        failure: tuple[ReviewStatus, str] | None = None
        raw: Any = None
        try:
            result = self.ax01.generate(chat_messages(context.router_input))
            status = result.get("status")
            raw = result.get("raw_output")
            extra["metrics"] = {
                k: result.get(k)
                for k in (
                    "elapsed_ms",
                    "prompt_tokens",
                    "generation_tokens",
                    "finish_reason",
                    "generation_tps",
                    "mlx_peak_bytes",
                )
            }
            if status == "timeout":
                failure = (ReviewStatus.ROUTER_TIMEOUT, "timeout")
            elif status == "output_too_large":
                failure = (ReviewStatus.ROUTER_ERROR, "output_too_large")
            elif status != "ok" and status != "cancelled":
                failure = (ReviewStatus.ROUTER_ERROR, "unexpected_status")
            elif status == "ok" and not isinstance(raw, str):
                failure = (ReviewStatus.ROUTER_ERROR, "invalid_reply")
        except WorkerError as exc:
            kind = (
                ReviewStatus.ROUTER_TIMEOUT
                if exc.code == "worker_timeout"
                else ReviewStatus.ROUTER_ERROR
            )
            failure = (kind, exc.code)
        except PackError as exc:
            failure = (ReviewStatus.ROUTER_UNAVAILABLE, exc.code)
        with self._lock:
            cancelled = self._inflight_cancelled
            self._inflight = None
        if cancelled or (failure is None and result.get("status") == "cancelled"):
            guard.cancel_request(context)
            diagnostic = planner_diagnostic("cancelled", route="model", pack=extra["router"])
            self.diagnostics.record(diagnostic)
            return {"status": "cancelled", "code": None, "reason": None, "details": {},
                    "confirmation": None, **extra, "diagnostic": diagnostic}  # fmt: skip
        if failure is not None:
            review = guard.router_failure(context, failure[0], failure[1])
            return self._review(guard, review, extra, route="model", pack=extra["router"])
        review = guard.review_candidate_text(context, raw, source="model")
        extra["candidate_text"] = raw
        return self._review(guard, review, extra, route="model", pack=extra["router"])

    def _ax01_identity(self) -> dict[str, Any]:
        pack = self.ax01.status()["pack"] or {}
        return {
            "name": "ax01",
            "pack_id": pack.get("pack_id"),
            "pack_version": pack.get("pack_version"),
            "model_revision": (pack.get("model") or {}).get("revision"),
            "adapter_sha256": (pack.get("adapter") or {}).get("sha256"),
            "prompt": (pack.get("prompt") or {}).get("version"),
        }

    def op_shutdown(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, set())
        self.shutdown_requested = True
        return {"stopping": True}

    # ------------------------------------------------------------------ datasets

    def op_probe_csv(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"path", "delimiter", "decimal"}, {"path"})
        path = _path_param(params)
        proposal = probe_file(
            path,
            self.limits,
            choose_delimiter=params.get("delimiter"),
            choose_decimal=params.get("decimal"),
        )
        proposal["name"] = Path(path).name
        return proposal

    def _summary(self, ld: LoadedDataset) -> dict[str, Any]:
        ds = ld.dataset
        view = project_schema(ds)
        return {
            "dataset_id": ld.id,
            "name": ld.name,
            "n_rows": ds.n_rows,
            "n_columns": len(ds.column_names),
            "n_bytes": ld.n_bytes,
            "raw_sha256": ds.raw_sha256,
            "dataset_sha256": ds.logical_sha256,
            "schema_sha256": view.schema_sha256,
            "n_blank_lines": ds.n_blank_lines,
            "n_all_empty_records": ds.n_all_empty_records,
            "loaded_utc": ld.loaded_utc,
            "profile": {
                "encoding": ds.profile.encoding,
                "delimiter": ds.profile.delimiter,
                "decimal": ds.profile.decimal,
            },
            "columns": [
                {
                    "id": col.id,
                    "name": col.name,
                    "display_name": display_name(col.name),
                    "kind": col.kind,
                    "n_missing": ld.n_missing[col.name],
                    "n_distinct": ld.n_distinct.get(col.name),  # text columns only
                }
                for col in view.columns
            ],
            "collisions": [list(group) for group in view.collisions],
            "active": ld.id == self._active,
        }

    def _read_dataset(self, params: dict[str, Any]) -> LoadedDataset:
        """Read and parse one file with an explicit profile. Registers nothing."""
        path = _path_param(params)
        profile_raw = params["profile"]
        if not isinstance(profile_raw, dict):
            raise ServiceError("invalid_params", "profile must be an object")
        problem = file_problem(path, self.limits)
        if problem is not None:
            raise problem
        with self._lock:
            if len(self._datasets) >= MAX_DATASETS:
                raise ServiceError(
                    "too_many_datasets", "close a dataset before opening another", cap=MAX_DATASETS
                )
        profile = profile_from_dict(profile_raw)  # strict; raises a structured AxiomError
        try:
            with open(path, "rb") as handle:
                data = handle.read(self.limits.max_bytes + 1)
        except OSError as exc:
            raise InputError(
                "unreadable_file", f"cannot read the file ({type(exc).__name__})"
            ) from exc
        dataset = load_csv_bytes(data, profile, self.limits)  # the Core decides; nothing is coerced
        n_missing = {
            name: sum(1 for v in dataset.columns[name] if v is None)
            for name in dataset.column_names
        }
        n_distinct = {
            name: len({v for v in dataset.columns[name] if v is not None})
            for name, kind in zip(dataset.column_names, dataset.column_kinds, strict=True)
            if kind == "text"
        }
        return LoadedDataset(
            id=secrets.token_hex(8),
            name=Path(path).name,
            path=path,
            dataset=dataset,
            profile=profile,
            n_bytes=len(data),
            n_missing=n_missing,
            n_distinct=n_distinct,
            loaded_utc=_now(),
        )

    def op_load_dataset(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"path", "profile"})
        ld = self._read_dataset(params)
        with self._lock:
            self._datasets[ld.id] = ld
            self._activate(ld)
            return self._summary(ld)

    def op_load_matching_dataset(self, params: dict[str, Any]) -> dict[str, Any]:
        """Link a saved result to its source file (U18).

        The file is registered only when BOTH the raw and the logical (typed) SHA-256 equal the
        saved result's, and it is never activated here: the active dataset, the Guard and every
        open preview stay as they are.
        """
        _only(params, {"path", "profile", "analysis_id"})
        record = self._analysis(_id_param(params, "analysis_id"))
        inputs = record.result.core["inputs"]
        ld = self._read_dataset(params)  # parsed and discarded unless it matches
        raw_ok = ld.dataset.raw_sha256 == inputs["raw_sha256"]
        logical_ok = ld.dataset.logical_sha256 == inputs["dataset_sha256"]
        if not (raw_ok and logical_ok):
            raise ServiceError(
                "dataset_mismatch",
                "this file is not the dataset the saved result was computed from",
                raw_matches=raw_ok,
                logical_matches=logical_ok,
            )
        existing = self._find_dataset(inputs["raw_sha256"], inputs["dataset_sha256"])
        if existing is not None:
            return {"linked": True, "already_open": True, "dataset": self._summary(existing)}
        with self._lock:
            self._datasets[ld.id] = ld
            return {"linked": True, "already_open": False, "dataset": self._summary(ld)}

    def _activate(self, ld: LoadedDataset) -> None:
        with self._lock:
            if self._guard is None:
                self._guard = Guard(ld.dataset, limits=self.limits, executor=self._execute)
            else:
                self._guard.set_dataset(ld.dataset)  # every open preview and request goes stale
            self._active = ld.id
        self.cancel_ax01_request()

    def _dataset(self, dataset_id: str) -> LoadedDataset:
        ld = self._datasets.get(dataset_id)
        if ld is None:
            raise ServiceError("unknown_dataset", "no such dataset in this session")
        return ld

    def op_list_datasets(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, set())
        with self._lock:
            return {
                "active": self._active,
                "datasets": [self._summary(ld) for ld in self._datasets.values()],
            }

    def op_activate_dataset(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"dataset_id"})
        with self._lock:
            ld = self._dataset(_id_param(params, "dataset_id"))
            if self._active != ld.id:
                self._activate(ld)
            return self._summary(ld)

    def op_close_dataset(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"dataset_id"})
        with self._lock:
            ld = self._dataset(_id_param(params, "dataset_id"))
            del self._datasets[ld.id]
            if self._active == ld.id:
                self.cancel_ax01_request()  # an answer for the closed dataset must never be used
                self._active = None
                self._guard = None  # previews of the closed dataset can never be confirmed
                self._views.clear()
                if self._datasets:
                    self._activate(next(reversed(self._datasets.values())))
            return {"closed": ld.id, "active": self._active}

    def op_preview_rows(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"dataset_id", "offset", "limit"})
        ld = self._dataset(_id_param(params, "dataset_id"))
        offset, limit = params["offset"], params["limit"]
        if (
            type(offset) is not int
            or type(limit) is not int
            or offset < 0
            or not 1 <= limit <= MAX_PREVIEW_ROWS
        ):
            raise ServiceError("invalid_params", "offset >= 0 and 1 <= limit <= 200 are required")
        ds = ld.dataset
        end = min(ds.n_rows, offset + limit)
        rows: list[list[Any]] = []
        for i in range(offset, end):
            row: list[Any] = []
            for name in ds.column_names:
                v = ds.columns[name][i]
                if isinstance(v, str):
                    v = display_name(v)
                    if len(v) > MAX_CELL_CHARS:
                        v = v[:MAX_CELL_CHARS] + "…"
                row.append(v)
            rows.append(row)
        return {"offset": offset, "n_rows": ds.n_rows, "rows": rows, "first_ordinal": offset + 1}

    def op_histogram(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"dataset_id", "column", "bins"})
        ld = self._dataset(_id_param(params, "dataset_id"))
        column, bins = params["column"], params["bins"]
        if type(bins) is not int or not 4 <= bins <= 60:
            raise ServiceError("invalid_params", "bins must be an integer from 4 to 60")
        return self._histogram(ld.dataset, column, bins)

    @staticmethod
    def _histogram(ds: Dataset, column: Any, bins: int) -> dict[str, Any]:
        try:
            return display_histogram(ds, column, bins)
        except DisplayOpError as exc:
            raise ServiceError(exc.code, exc.message, **exc.details) from exc

    # ------------------------------------------------------------------ guard: previews

    def _require_guard(self, dataset_id: str) -> tuple[Guard, LoadedDataset]:
        with self._lock:
            ld = self._dataset(dataset_id)
            if self._guard is None or self._active != ld.id:
                raise ServiceError(
                    "dataset_not_active", "activate this dataset before proposing an analysis"
                )
            return self._guard, ld

    def _plan_from(self, plan: Any) -> Any:
        if not isinstance(plan, dict):
            raise ServiceError("invalid_params", "plan must be an object")
        body = {"schema_version": PLAN_VERSION, **plan}
        return parse_plan_object(body, self.limits)  # strict; raises a structured PlanError

    def _review(
        self,
        guard: Guard,
        review: Review,
        extra: dict[str, Any] | None = None,
        *,
        route: str,
        pack: dict[str, Any] | None = None,
        route_version: str | None = None,
    ) -> dict[str, Any]:
        view = None
        if review.confirmation is not None:
            view = dataclasses.asdict(review.confirmation)
            view["columns"] = [dict(c) for c in view["columns"]]
            view["ttl_seconds"] = guard.ttl_seconds  # the Guard's own lifetime, never a copy
            with self._lock:
                self._views[view["token"]] = view
                while len(self._views) > MAX_VIEWS:
                    self._views.popitem(last=False)
        out = {
            "status": review.status.value,
            "code": review.code,
            "reason": review.reason,
            "details": _jsonable(review.details),
            "confirmation": view,
        }
        if extra:
            out.update(extra)
        # Additive, local (INT-001B T1): closed identifiers and the route that produced this review.
        diagnostic = planner_diagnostic(
            review.status.value,
            code=review.code,
            reason=review.reason,
            route=route,
            pack=pack,
            route_version=route_version,
        )
        self.diagnostics.record(diagnostic)
        out["diagnostic"] = diagnostic
        return out

    def op_propose_plan(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"dataset_id", "plan"})
        guard, _ = self._require_guard(_id_param(params, "dataset_id"))
        plan = self._plan_from(params["plan"])
        return self._review(guard, guard.propose_manual(plan), route="manual")

    def op_edit_plan(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"dataset_id", "token", "plan"})
        guard, _ = self._require_guard(_id_param(params, "dataset_id"))
        token = params["token"]
        if not isinstance(token, str):
            raise ServiceError("invalid_params", "token must be text")
        plan = self._plan_from(params["plan"])
        return self._review(guard, guard.edit(token, plan), route="manual")

    def op_cancel_preview(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"dataset_id", "token"})
        guard, _ = self._require_guard(_id_param(params, "dataset_id"))
        token = params["token"]
        if not isinstance(token, str):
            raise ServiceError("invalid_params", "token must be text")
        guard.cancel(token)
        with self._lock:
            self._views.pop(token, None)
        return {"cancelled": True}

    def op_propose_rules(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"dataset_id", "request"})
        guard, _ = self._require_guard(_id_param(params, "dataset_id"))
        request = params["request"]
        context = guard.begin_request(request)  # RouterInputError for empty/over-long requests
        candidate_text = self._rules.route(context.router_input)
        review = guard.review_candidate_text(context, candidate_text, source="rules")
        return self._review(
            guard,
            review,
            {
                "router": {"name": "rules", "version": RULES_VERSION},
                "router_input": {
                    "request": context.router_input.request,
                    "schema": context.router_input.schema,
                },
                "candidate_text": candidate_text,
            },
            route="rules",
            route_version=RULES_VERSION,
        )

    # ------------------------------------------------------------------ execution

    def _execute(self, dataset: Dataset, bound: Any, limits: Limits) -> AnalysisResult:
        """The Guard's executor: the Core's ``execute`` with this session's cancellation flag."""
        return execute(dataset, bound, limits, cancel=self._run_cancel.is_set)

    def op_cancel_run(self, params: dict[str, Any]) -> dict[str, Any]:
        """Request that the confirmed run being computed stop (light; answers while it is busy).

        This is a *request*, not a completed cancellation. The answer says whether a run was active
        (``requested``) and whether that operation checks for cancellation at all (``supported``;
        today only the correlation matrix). The run stops only at its next checkpoint, between cells
        and once more before the result is returned; a kernel call or the eigensolver already
        running is never interrupted. If the request arrives after the last checkpoint the run
        completes and its result is returned and stored as usual. The outcome is whatever
        ``confirm_run`` then answers: the structured error ``cancelled`` (no result, no recent
        entry, no Passport, the preview stays consumed) or the finished analysis.
        """
        _only(params, set())
        with self._lock:
            active = self._run_active
            supported = active and self._run_operation in CANCELLABLE_OPERATIONS
            if supported:
                self._run_cancel.set()
        return {"requested": supported, "active": active, "supported": supported}

    def op_confirm_run(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"dataset_id", "token", "digest"})
        guard, ld = self._require_guard(_id_param(params, "dataset_id"))
        token, digest = params["token"], params["digest"]
        with self._lock:
            view = self._views.get(token) if isinstance(token, str) else None
            self._run_cancel.clear()
            self._run_active = True
            self._run_operation = (view or {}).get("operation")
        t0 = time.perf_counter()
        try:
            result = guard.confirm(
                token, digest
            )  # GuardError / AxiomError propagate as structured errors
        except AxiomError as exc:
            if exc.code == "cancelled":
                # The Guard consumed the preview before dispatching, so it stays one-shot: drop
                # this service's copy too. No record, recent entry, Passport or file is written.
                with self._lock:
                    self._views.pop(token, None)
                    if self._latest_view == token:
                        self._latest_view = None
            raise
        finally:
            with self._lock:
                self._run_active = False
                self._run_operation = None
                self._run_cancel.clear()
        seconds = time.perf_counter() - t0
        with self._lock:
            self._views.pop(token, None)
        record = AnalysisRecord(
            id=secrets.token_hex(8),
            result=result,
            created_utc=_now(),
            dataset_name=ld.name,
            path=ld.path,
            profile=ld.profile,
            n_bytes=ld.n_bytes,
            confirmation=view,
            source=(view or {}).get("source", "unknown"),
            provenance="executed",
            compute_seconds=seconds,
        )
        self._persist(record)
        self._remember(record)
        return self._analysis_payload(record)

    def _persist(self, record: AnalysisRecord) -> None:
        if not self.store.available:
            return
        core = record.result.core
        try:
            self.store.save_blob(
                "results", record.result.result_sha256, record.result.canonical_json.encode("utf-8")
            )
            self.store.add_recent(
                {
                    "result_sha256": record.result.result_sha256,
                    "operation": core["operation"],
                    "dataset_name": record.dataset_name,
                    "n_rows": core["inputs"]["n_rows"],
                    "raw_sha256": core["inputs"]["raw_sha256"],
                    "created_utc": record.created_utc,
                    "source": record.source,
                    "plan": core["plan"],
                }
            )
            record.saved = True
        except (OSError, StoreError) as exc:
            record.save_error = getattr(exc, "code", type(exc).__name__)

    def _remember(self, record: AnalysisRecord) -> None:
        with self._lock:
            self._analyses[record.id] = record
            while len(self._analyses) > MAX_ANALYSES:
                self._analyses.popitem(last=False)

    def _analysis(self, analysis_id: str) -> AnalysisRecord:
        record = self._analyses.get(analysis_id)
        if record is None:
            raise ServiceError("unknown_analysis", "no such analysis in this session")
        return record

    def _analysis_payload(self, record: AnalysisRecord) -> dict[str, Any]:
        core = record.result.core
        loaded = self._find_dataset(core["inputs"]["raw_sha256"], core["inputs"]["dataset_sha256"])
        return {
            "analysis_id": record.id,
            "created_utc": record.created_utc,
            "provenance": record.provenance,
            "dataset_name": record.dataset_name,
            "dataset_loaded": loaded.id if loaded else None,
            "source": record.source,
            "operation": core["operation"],
            "result_sha256": record.result.result_sha256,
            "core": core,
            "confirmation": record.confirmation,
            "compute_seconds": record.compute_seconds,
            "saved": record.saved,
            "save_error": record.save_error,
            "passport": self._passport_payload(record),
        }

    def _find_dataset(self, raw_sha: str, logical_sha: str) -> LoadedDataset | None:
        with self._lock:
            for ld in self._datasets.values():
                if ld.dataset.raw_sha256 == raw_sha and ld.dataset.logical_sha256 == logical_sha:
                    return ld
        return None

    def op_get_analysis(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"analysis_id"})
        return self._analysis_payload(self._analysis(_id_param(params, "analysis_id")))

    # ------------------------------------------------------------------ read-only projections

    def op_preview_eligibility(self, params: dict[str, Any]) -> dict[str, Any]:
        """Exact row or cell counts for the plan the Guard is previewing (U21).

        Bound to the Guard's own record of that preview, asked through its read-only query: the
        token must be a preview the Guard would still accept now (pending, not superseded,
        cancelled, consumed or expired by the Guard's clock and TTL, same dataset, schema and
        policy), the digest must equal the one shown, and the dataset must still be the active one
        with the same raw and logical SHA-256. The plan is read from the service's record of that
        preview, never from the client. The Guard is asked again after the counts are computed, so
        a preview that was superseded, cancelled, consumed or expired meanwhile is refused instead
        of reported. Nothing runs, and no Guard state is minted, changed, expired or consumed.
        """
        _only(params, {"dataset_id", "token", "digest"})
        dataset_id = _id_param(params, "dataset_id")
        guard, ld = self._require_guard(dataset_id)
        token, digest = params["token"], params["digest"]
        with self._lock:
            view = self._views.get(token) if isinstance(token, str) else None
        identity = guard.pending_preview(token)
        if view is None or identity is None or not isinstance(digest, str):
            raise ServiceError("preview_not_current", "this preview is no longer the current one")
        if identity.confirmation_digest != digest or view["confirmation_digest"] != digest:
            raise ServiceError("digest_mismatch", "the digest does not match the preview")
        if (
            view["plan_sha256"] != identity.plan_sha256
            or view["dataset_raw_sha256"] != ld.dataset.raw_sha256
            or view["dataset_logical_sha256"] != ld.dataset.logical_sha256
            or identity.dataset_raw_sha256 != ld.dataset.raw_sha256
            or identity.dataset_logical_sha256 != ld.dataset.logical_sha256
        ):
            raise ServiceError("preview_stale", "the dataset changed since the preview")
        try:
            body = eligibility_preview(ld.dataset, view["plan"])
        except DisplayOpError as exc:
            raise ServiceError(exc.code, exc.message, **exc.details) from exc
        # Recheck: the answer is only reported if the same preview is still the Guard's, for the
        # same Guard and the same active dataset, after the counts were computed.
        with self._lock:
            same_session = self._guard is guard and self._active == ld.id
        if not same_session or guard.pending_preview(token) != identity:
            raise ServiceError("preview_not_current", "this preview is no longer the current one")
        body["plan_sha256"] = view["plan_sha256"]
        body["dataset_sha256"] = ld.dataset.logical_sha256
        return body

    def op_cluster_members(self, params: dict[str, Any]) -> dict[str, Any]:
        """A page of the Core's own cluster assignments, joined to the matching dataset (U19)."""
        _only(
            params,
            {"analysis_id", "scope", "cluster", "label_column", "query", "offset", "limit"},
            {"analysis_id"},
        )
        record = self._analysis(_id_param(params, "analysis_id"))
        core = record.result.core
        ld = self._find_dataset(core["inputs"]["raw_sha256"], core["inputs"]["dataset_sha256"])
        try:
            return cluster_members(
                core,
                ld.dataset if ld else None,
                scope=params.get("scope", "members"),
                cluster=params.get("cluster"),
                label_column=params.get("label_column"),
                query=params.get("query"),
                offset=params.get("offset", 0),
                limit=params.get("limit", 50),
            )
        except DisplayOpError as exc:
            raise ServiceError(exc.code, exc.message, **exc.details) from exc

    # ------------------------------------------------------------------ plots (display aids)

    @staticmethod
    def _stride(n: int, cap: int) -> list[int]:
        if n <= cap:
            return list(range(n))
        return [i * n // cap for i in range(cap)]

    def op_plot_data(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"analysis_id", "x", "y"}, {"analysis_id"})
        record = self._analysis(_id_param(params, "analysis_id"))
        core = record.result.core
        ld = self._find_dataset(core["inputs"]["raw_sha256"], core["inputs"]["dataset_sha256"])
        if ld is None:
            raise ServiceError(
                "dataset_not_loaded",
                "plot points are derived from the dataset, which is not open in this session",
            )
        ds, op, res = ld.dataset, core["operation"], core["result"]
        if op == "relate":
            xs, ys = ds.columns[res["x"]], ds.columns[res["y"]]
            used = [i for i in range(ds.n_rows) if xs[i] is not None and ys[i] is not None]
            keep = self._stride(len(used), MAX_PLOT_POINTS)
            return {
                "kind": "scatter",
                "x": res["x"],
                "y": res["y"],
                "n_used": len(used),
                "n_shown": len(keep),
                "sampled": len(keep) < len(used),
                "sampling": "evenly spaced rows in source order (deterministic)",
                "points": [[xs[used[k]], ys[used[k]]] for k in keep],
                "domain": {
                    "x": axis_domain([xs[i] for i in used]),
                    "y": axis_domain([ys[i] for i in used]),
                },
            }
        if op == "cluster":
            features = res["features"]
            x = params.get("x", features[0])
            y = params.get("y", features[1] if len(features) > 1 else features[0])
            if x not in features or y not in features:
                raise ServiceError("invalid_params", "axes must be features of the clustering")
            ordinals = res["eligible_row_ordinals"]
            labels = res["assignments"]
            keep = self._stride(len(ordinals), MAX_PLOT_POINTS)
            cx, cy = ds.columns[x], ds.columns[y]
            return {
                "kind": "cluster_scatter",
                "x": x,
                "y": y,
                "features": features,
                "n_used": len(ordinals),
                "n_shown": len(keep),
                "sampled": len(keep) < len(ordinals),
                "sampling": "evenly spaced eligible rows in source order (deterministic)",
                "points": [[cx[ordinals[k] - 1], cy[ordinals[k] - 1], labels[k]] for k in keep],
                "centers": [
                    [c["original_units"][x]["mean"], c["original_units"][y]["mean"]]
                    for c in res["clusters"]
                ],
                "domain": {
                    "x": axis_domain(
                        [cx[o - 1] for o in ordinals],
                        [c["original_units"][x]["mean"] for c in res["clusters"]],
                    ),
                    "y": axis_domain(
                        [cy[o - 1] for o in ordinals],
                        [c["original_units"][y]["mean"] for c in res["clusters"]],
                    ),
                },
            }
        if op == "inspect":
            return {
                "kind": "histograms",
                "histograms": [
                    self._histogram(ds, c["name"], 20)
                    for c in res["columns"]
                    if c["kind"] == "numeric"
                ],
            }
        raise ServiceError("no_plot", "this operation has no plot data")

    # ------------------------------------------------------------------ passports and replay

    def _passport_payload(self, record: AnalysisRecord) -> dict[str, Any] | None:
        passport = record.passport
        if passport is None:
            return None
        env = passport["environment"]
        return {
            "passport_sha256": passport["passport_sha256"],
            "passport_version": passport["passport_version"],
            "identity": passport["identity"],
            "environment": {
                "python": env["python"]["version"],
                "os": env["os"]["platform"],
                "machine": env["os"]["machine"],
                "packages": env["packages"],
                "code": env["code"],
            },
            "execution": {
                k: passport["execution"].get(k) for k in ("mode", "workspace", "timing_seconds")
            },
            "verification": passport["verification"],
            "integrity": integrity_checks(passport),
            "matches_confirmed_result": record.passport_matches,
            "replays": record.replays,
        }

    def op_create_passport(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"analysis_id"})
        record = self._analysis(_id_param(params, "analysis_id"))
        if record.provenance != "executed" or record.path is None or record.profile is None:
            raise ServiceError(
                "passport_needs_source",
                "a passport can only be created for an analysis run in this session",
            )
        if record.passport is not None:
            return self._analysis_payload(record)
        core = record.result.core
        plan = parse_plan_object(core["plan"], self.limits)
        passport = analyze(record.path, record.profile, plan, self.limits)
        if passport["identity"]["raw_sha256"] != core["inputs"]["raw_sha256"]:
            raise ServiceError(
                "file_changed",
                "the file on disk no longer matches the analyzed dataset; no passport was issued",
            )
        matches = passport["identity"]["result_sha256"] == record.result.result_sha256
        record.passport = passport
        record.passport_text = dumps_passport(passport)
        record.passport_matches = matches
        if self.store.available:
            try:
                self.store.save_blob(
                    "passports", passport["passport_sha256"], record.passport_text.encode("utf-8")
                )
                self.store.add_recent(
                    {
                        "result_sha256": record.result.result_sha256,
                        "passport_sha256": passport["passport_sha256"],
                    }
                )
            except (OSError, StoreError) as exc:
                record.save_error = getattr(exc, "code", type(exc).__name__)
        return self._analysis_payload(record)

    def op_replay_passport(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"analysis_id"})
        record = self._analysis(_id_param(params, "analysis_id"))
        if record.passport is None or record.path is None:
            raise ServiceError("no_passport", "create a passport before replaying it")
        report = replay(record.passport, record.path, runs=1)
        runs = report.get("runs") or []
        entry = {
            "verdict": report["verdict"],
            "ran_utc": _now(),
            "runs_requested": len(runs),
            "environment_status": runs[0].get("environment_status") if runs else None,
            "checks": _jsonable(report.get("checks", [])),
        }
        record.replays.append(entry)
        del record.replays[:-5]
        return self._analysis_payload(record)

    def op_open_passport(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"passport_sha256"})
        sha = params["passport_sha256"]
        data = self.store.load_blob("passports", sha if isinstance(sha, str) else "")
        passport = loads_passport(data)
        problems = []
        if passport["passport_sha256"] != sha:
            problems.append("file name does not match the passport digest")
        env = passport["environment"]
        return {
            "passport_sha256": passport["passport_sha256"],
            "identity": passport["identity"],
            "environment": {
                "python": env["python"]["version"],
                "os": env["os"]["platform"],
                "machine": env["os"]["machine"],
                "packages": env["packages"],
                "code": env["code"],
            },
            "verification": passport["verification"],
            "integrity": integrity_checks(passport),
            "problems": problems,
            "provenance": "saved_file",
        }

    # ------------------------------------------------------------------ export, recent, saved

    def op_export_artifact(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"analysis_id", "kind", "path"})
        record = self._analysis(_id_param(params, "analysis_id"))
        kind = params["kind"]
        path = Path(_path_param(params))
        if not path.is_absolute() or not path.parent.is_dir():
            raise ServiceError("invalid_path", "the destination folder does not exist")
        if kind == "result":
            data = record.result.canonical_json.encode("utf-8")  # sha256(file) == result_sha256
            identity = record.result.result_sha256
        elif kind == "passport":
            if record.passport_text is None:
                raise ServiceError("no_passport", "create a passport before exporting it")
            data = record.passport_text.encode("utf-8")
            identity = record.passport["passport_sha256"]  # type: ignore[index]
        else:
            raise ServiceError("invalid_params", "kind must be 'result' or 'passport'")
        from .store import atomic_write

        try:
            atomic_write(path, data)
        except OSError as exc:
            raise ServiceError(
                "export_failed", f"could not write the file ({type(exc).__name__})"
            ) from exc
        return {
            "kind": kind,
            "bytes": len(data),
            "identity": identity,
            "file_sha256": sha256_hex(data),
        }

    def op_list_recent(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, set())
        return {"persistent": self.store.available, "items": self.store.recent()}

    def op_open_saved(self, params: dict[str, Any]) -> dict[str, Any]:
        _only(params, {"result_sha256"})
        sha = params["result_sha256"]
        data = self.store.load_blob("results", sha if isinstance(sha, str) else "")
        problems: list[str] = []
        if sha256_hex(data) != sha:
            raise ServiceError("integrity_mismatch", "the saved file does not match its identity")
        try:
            text = data.decode("utf-8")
            core = json.loads(text)
            if canonical_dumps(core) != text:
                problems.append("saved text is not canonical")
            problems += result_problems(core, self.limits)
        except (UnicodeDecodeError, ValueError, KeyError, TypeError, RecursionError) as exc:
            raise ServiceError(
                "saved_result_invalid", f"saved result is unreadable ({type(exc).__name__})"
            ) from exc
        if problems:
            raise ServiceError(
                "saved_result_inconsistent", "saved result failed its checks", problems=problems
            )
        recent = next((e for e in self.store.recent() if e.get("result_sha256") == sha), {})
        record = AnalysisRecord(
            id=secrets.token_hex(8),
            result=AnalysisResult(text),
            created_utc=str(recent.get("created_utc", "")),
            dataset_name=str(recent.get("dataset_name", "")),
            path=None,
            profile=None,
            n_bytes=None,
            confirmation=None,
            source=str(recent.get("source", "saved")),
            provenance="saved_file",
            saved=True,
        )
        self._remember(record)
        return self._analysis_payload(record)


__all__ = ["GuardError", "PlanError", "ReviewStatus", "Service", "ServiceError", "error_fields"]
