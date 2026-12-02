"""Service operations for AX-01 Insights, kept apart from the planner path in ``service.py``.

``insight_get`` is deterministic and instant (no model). ``insight_generate`` optionally asks
the loaded AX-01 for an id selection through the separate interpretation contract; every
failure falls back to the deterministic document with an honest reason. ``insight_cancel``
withdraws the request being served. A planner request always takes priority: the Service
cancels a running insight request before queueing one (``preempt``).
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from typing import TYPE_CHECKING, Any

from .ax01.client import WorkerError
from .ax01.manifest import PackError
from .diagnostics import insight_diagnostic
from .insights import PROMPT_VERSION
from .insights.compose import InsightError, candidates, compose, validate_context, validate_language
from .insights.facts import EvidenceError
from .insights.model import CandidateRejected, messages, validate_candidate

if TYPE_CHECKING:
    from .service import AnalysisRecord, Service

MAX_CACHED = 32
INSIGHT_TIMEOUT_S = 45.0
#: Results the model is never asked about: only the deterministic templates describe them. A new
#: method is not exposed to the model's interpretation contract without a separate approval.
DETERMINISTIC_ONLY_OPERATIONS = frozenset({"corr_matrix"})


class InsightRuntime:
    def __init__(self, service: Service) -> None:
        self.service = service
        self._lock = threading.Lock()
        self._cache: OrderedDict[tuple[str, str, str], dict[str, Any]] = OrderedDict()
        self._inflight: tuple[str, str, str] | None = None
        self._cancelled = False

    # ------------------------------------------------------------------ helpers

    def _prepare(
        self, params: dict[str, Any]
    ) -> tuple[AnalysisRecord, str, dict[str, str], dict[str, Any]]:
        from .service import ServiceError, _id_param

        record = self.service._analysis(_id_param(params, "analysis_id"))
        core = record.result.core
        try:
            language = validate_language(params["language"])
            columns = [c["name"] for c in core["inputs"]["columns"]]
            context = validate_context(params.get("context"), columns)
        except InsightError as exc:
            raise ServiceError(exc.code, str(exc)) from exc
        ld = self.service._find_dataset(
            core["inputs"]["raw_sha256"], core["inputs"]["dataset_sha256"]
        )
        hints = {"distinct": dict(ld.n_distinct)} if ld is not None else {}
        return record, language, context, hints

    @staticmethod
    def _key(
        record: AnalysisRecord, language: str, context: dict[str, str], hints: dict[str, Any]
    ) -> tuple[str, str, str]:
        body = json.dumps(
            {"c": sorted(context.items()), "h": sorted((hints.get("distinct") or {}).items())},
            sort_keys=True,
        )
        return (record.id, language, hashlib.sha256(body.encode()).hexdigest()[:16])

    def _deterministic(
        self,
        record: AnalysisRecord,
        language: str,
        context: dict[str, str],
        hints: dict[str, Any],
        fallback: str | None,
    ) -> dict[str, Any]:
        from .service import ServiceError

        try:
            return compose(
                record.result.core,
                language,
                context,
                hints=hints,
                fallback=fallback,
                result_sha256=record.result.result_sha256,
            )
        except EvidenceError as exc:
            raise ServiceError("insight_unavailable", "this result cannot be interpreted") from exc

    # ------------------------------------------------------------------ operations

    def get(self, params: dict[str, Any]) -> dict[str, Any]:
        record, language, context, hints = self._prepare(params)
        key = self._key(record, language, context, hints)
        with self._lock:
            cached = self._cache.get(key)
        if cached is not None:
            return {"status": "ok", "insight": cached, "cached": True}
        doc = self._deterministic(record, language, context, hints, "not_requested")
        return {"status": "ok", "insight": doc, "cached": False}

    def generate(self, params: dict[str, Any]) -> dict[str, Any]:
        record, language, context, hints = self._prepare(params)
        key = self._key(record, language, context, hints)
        svc = self.service
        ax = svc.ax01

        asked: dict[str, Any] = {
            "route": None,
            "pack": None,
        }  # set only once the model is really asked

        def reply(
            outcome: str,
            doc: dict[str, Any],
            status: str,
            code: str | None = None,
            **extra: Any,
        ) -> dict[str, Any]:
            diagnostic = insight_diagnostic(
                outcome, code=code, route=asked["route"], pack=asked["pack"]
            )
            svc.diagnostics.record(diagnostic)
            return {
                "status": status,
                "insight": doc,
                "cached": False,
                **extra,
                "diagnostic": diagnostic,
            }

        def fallback(
            reason: str, status: str = "fallback", *, code: str | None = None, **extra: Any
        ) -> dict[str, Any]:
            doc = self._deterministic(record, language, context, hints, reason)
            return reply(reason, doc, status, code, **extra)

        if record.result.core["operation"] in DETERMINISTIC_ONLY_OPERATIONS:
            return fallback("deterministic_only")  # the model is never asked (Issue #34)
        if not ax.ready:
            state = ax.state
            return fallback("model_busy" if state == "busy" else "model_unavailable", code=state)
        core = record.result.core
        cand = candidates(core, context, hints)
        evidence_ids = {f["id"] for f in cand["facts"] if not f["core"]}
        hyp_ids = [h.id for h in cand["hypotheses"]]
        next_ids = [f.id for f, _ in cand["next"]]
        msgs = messages(cand["op"], cand["facts"], hyp_ids, next_ids)
        with self._lock:
            if self._inflight is not None:
                return fallback("model_busy", code="insight_in_progress")
            self._inflight, self._cancelled = key, False
        asked.update(
            route="model", pack=svc._ax01_identity()
        )  # the pack as asked, for the diagnostic
        try:
            result = ax.generate(msgs, timeout_s=INSIGHT_TIMEOUT_S, purpose="insight")
        except WorkerError as exc:
            reason = "timeout" if exc.code == "worker_timeout" else "model_error"
            return self._finish(fallback(reason, code=exc.code, error=exc.code))
        except PackError as exc:
            return self._finish(
                fallback(
                    "model_busy" if exc.code == "not_ready" else "model_unavailable",
                    code=exc.code,
                    error=exc.code,
                )
            )
        status, raw = result.get("status"), result.get("raw_output")
        with self._lock:
            cancelled = self._cancelled
        if cancelled or status == "cancelled":
            return self._finish(fallback("cancelled", status="cancelled"))
        if status == "timeout":
            return self._finish(fallback("timeout", code="timeout"))
        if status != "ok" or not isinstance(raw, str):
            return self._finish(
                fallback(
                    "model_error",
                    code="invalid_reply" if status == "ok" else str(status),
                    error=str(status),
                )
            )
        try:
            selection = validate_candidate(raw, evidence_ids, set(hyp_ids), set(next_ids))
        except CandidateRejected as exc:
            return self._finish(fallback("validation_failed", code=exc.code, error=exc.code))
        pack = svc._ax01_identity()
        model = {
            "pack_id": pack["pack_id"],
            "pack_version": pack["pack_version"],
            "model_revision": pack["model_revision"],
            "adapter_sha256": pack["adapter_sha256"],
            "prompt": PROMPT_VERSION,
            "elapsed_ms": result.get("elapsed_ms"),
            "prompt_tokens": result.get("prompt_tokens"),
            "generation_tokens": result.get("generation_tokens"),
        }
        doc = compose(
            core,
            language,
            context,
            selection=selection,
            hints=hints,
            result_sha256=record.result.result_sha256,
            model=model,
        )
        with self._lock:
            self._cache[key] = doc
            while len(self._cache) > MAX_CACHED:
                self._cache.popitem(last=False)
        return self._finish(reply("ok", doc, "ok"))

    def _finish(self, out: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._inflight = None
        return out

    def cancel(self, _params: dict[str, Any] | None = None) -> bool:
        with self._lock:
            if self._inflight is None:
                return False
            self._cancelled = True
        self.service.ax01.cancel()
        return True

    @property
    def active(self) -> bool:
        with self._lock:
            return self._inflight is not None
