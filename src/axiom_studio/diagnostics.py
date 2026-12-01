"""Local failure diagnostics for the planner and Insights paths (INT-001B T1).

The diagnostic is a small, additive record that says *what happened* and *which route produced it*, using only
identifiers from closed allow-lists:

* the outcome is one of the planner review statuses (``axiom_router.guard.ReviewStatus``) or one of the Insights
  outcomes (``insights_service``);
* the sub-code is a stable code that the existing contracts already raise (``CandidateError.code``,
  ``SemanticError.code``, ``PlanError.code``, ``WorkerError.code``, ``PackError.code``, ``CandidateRejected.code``) or
  a contract reason (``CLARIFY_REASONS``, ``REJECT_REASONS``);
* the route is ``manual``, ``rules`` or ``model`` and is set only where the code actually used that route;
* the pack identity is the registry pack id and version, set only when both are known.

Anything outside an allow-list becomes ``unspecified``. The record never carries model output, a prompt, a request,
a path, a row, a column name, a hash or a token, and nothing here writes to disk or sends anything anywhere. It
changes no prompt, validator, decoding setting, Guard decision or result. Optional counters keep counts per
identifier in memory only (see :class:`DiagnosticCounts`).
"""

from __future__ import annotations

import re
import threading
from typing import Any

from axiom_router.contract import CLARIFY_REASONS, REJECT_REASONS

VERSION = "axiom.diagnostic/1"
UNSPECIFIED = "unspecified"
ROUTES = ("manual", "rules", "model")
KINDS = ("planner", "insight")

# --------------------------------------------------------------------------- closed allow-lists

#: Stage-1 (strict JSON) codes of ``axiom_router.contract.CandidateError``.
_JSON_CODES = frozenset(
    {
        "duplicate_key",
        "float_not_allowed",
        "nonfinite_constant",
        "integer_too_long",
        "too_deep",
        "too_many_values",
        "list_too_long",
        "string_too_long",
        "invalid_unicode",
        "not_text",
        "bom",
        "too_large",
        "invalid_json",
        "not_an_object",
    }
)
#: ``WorkerError.code`` values the supervisor can raise for a request that was sent.
_WORKER_CODES = frozenset(
    {
        "worker_crashed",
        "worker_stopped",
        "worker_not_running",
        "worker_protocol_violation",
        "worker_protocol_mismatch",
        "resource_violation",
        "request_too_large",
        "worker_error",
    }
)
_TIMEOUT_CODES = frozenset({"timeout", "worker_timeout"})
#: ``axiom_studio.ax01.provider.STATES``, repeated here so the closed list stays visible; a test keeps them equal.
_PROVIDER_STATES = frozenset(
    {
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
    }
)

#: Planner outcomes (``ReviewStatus`` values plus the service-level ``cancelled``) and their sub-codes.
PLANNER_CODES: dict[str, frozenset[str]] = {
    "router_unavailable": frozenset({"not_ready"}),
    "router_timeout": _TIMEOUT_CODES,
    "router_error": _WORKER_CODES | {"output_too_large", "unexpected_status", "invalid_reply"},
    "stale_response": frozenset(
        {
            "unknown_request",
            "request_stale",
            "request_answered",
            "request_failed",
            "request_cancelled",
            "request_superseded",
        }
    ),
    "invalid_json": _JSON_CODES,
    "invalid_candidate": frozenset({"invalid_candidate", "invalid_plan"}),
    "semantic_invalid": frozenset(
        {
            "unknown_column_id",
            "wrong_column_kind",
            "column_collision",
            "too_many_columns",
            "k_out_of_range",
            "too_many_features",
            "invalid_candidate",
            "core_plan_invalid",
        }
    ),
    "binding_rejected": frozenset(
        {
            "invalid_plan",
            "unknown_column",
            "wrong_column_kind",
            "too_many_columns",
            "k_too_large",
            "too_many_features",
            "cluster_workload_too_large",
            "corr_matrix_workload_too_large",
            "corr_matrix_column_count",
        }
    ),
    "clarify": frozenset(CLARIFY_REASONS),
    "reject": frozenset(REJECT_REASONS),
    "awaiting_confirmation": frozenset(),
    "cancelled": frozenset(),
}

#: Insights outcomes and their sub-codes (``CandidateRejected.code`` is the validation family).
INSIGHT_CODES: dict[str, frozenset[str]] = {
    "ok": frozenset(),
    "model_busy": frozenset({"not_ready", "busy", "insight_in_progress"}),
    # Every provider state in which the model cannot be asked (``ready`` and ``busy`` can), plus the two provider
    # refusals that happen before anything is sent to the worker.
    "model_unavailable": frozenset(
        {"insight_unsupported", "invalid_purpose"} | (_PROVIDER_STATES - {"ready", "busy"})
    ),
    "timeout": _TIMEOUT_CODES,
    "model_error": _WORKER_CODES | {"output_too_large", "invalid_reply"},
    "cancelled": frozenset(),
    # The method is answered by the deterministic templates only; the model is never asked (Issue #34).
    "deterministic_only": frozenset(),
    "validation_failed": frozenset(
        {"invalid_json", "invalid_shape", "unknown_id", "duplicate_id", "invalid_list"}
    ),
}

_ALLOW = {"planner": PLANNER_CODES, "insight": INSIGHT_CODES}

# --------------------------------------------------------------------------- bilingual reasons

_Msg = tuple[str, str]  # (English, Turkish)

#: One line per outcome. Written for the person, free of data and of any model text.
_OUTCOME_MESSAGES: dict[tuple[str, str], _Msg] = {
    ("planner", "router_unavailable"): (
        "The AX-01 model is not available for this request. Nothing was run.",
        "AX-01 modeli bu istek için kullanılamıyor. Hiçbir şey çalıştırılmadı.",
    ),
    ("planner", "router_timeout"): (
        "AX-01 did not answer in time. Nothing was run; you can try again or use the rules or the manual form.",
        "AX-01 zamanında yanıt vermedi. Hiçbir şey çalıştırılmadı; yeniden deneyebilir ya da kuralları veya elle formu kullanabilirsiniz.",
    ),
    ("planner", "router_error"): (
        "AX-01 stopped with a technical error. Nothing was run.",
        "AX-01 teknik bir hatayla durdu. Hiçbir şey çalıştırılmadı.",
    ),
    ("planner", "stale_response"): (
        "The answer no longer belongs to the current request or dataset and was discarded.",
        "Yanıt artık geçerli isteğe veya veri kümesine ait değil ve atıldı.",
    ),
    ("planner", "invalid_json"): (
        "The proposal was not a valid JSON object under the AXIOM contract. It was rejected without any repair.",
        "Öneri, AXIOM sözleşmesine uygun geçerli bir JSON nesnesi değildi. Onarılmadan reddedildi.",
    ),
    ("planner", "invalid_candidate"): (
        "The proposal did not match the AXIOM candidate shape and was rejected.",
        "Öneri AXIOM aday biçimine uymuyordu ve reddedildi.",
    ),
    ("planner", "semantic_invalid"): (
        "The proposal does not fit this dataset's columns or limits and was rejected.",
        "Öneri bu veri kümesinin sütunlarına veya sınırlarına uymuyor ve reddedildi.",
    ),
    ("planner", "binding_rejected"): (
        "The plan could not be bound to this dataset and was rejected.",
        "Plan bu veri kümesine bağlanamadı ve reddedildi.",
    ),
    ("planner", "clarify"): (
        "More information is needed before a plan can be proposed.",
        "Bir plan önerilebilmesi için daha fazla bilgi gerekiyor.",
    ),
    ("planner", "reject"): (
        "This request is outside what AXIOM supports.",
        "Bu istek AXIOM'un desteklediği kapsamın dışında.",
    ),
    ("planner", "awaiting_confirmation"): (
        "A proposal is ready for your review. Nothing has run.",
        "İncelemeniz için bir öneri hazır. Hiçbir şey çalıştırılmadı.",
    ),
    ("planner", "cancelled"): (
        "The request was cancelled. Nothing was run.",
        "İstek iptal edildi. Hiçbir şey çalıştırılmadı.",
    ),
    ("insight", "ok"): (
        "AX-01 selected and ordered the offered items; every sentence and number still comes from the deterministic engine.",
        "AX-01 yalnızca sunulan öğeleri seçip sıraladı; her cümle ve sayı yine deterministik motordan gelir.",
    ),
    ("insight", "model_busy"): (
        "AX-01 could not take this request right now (it is busy or changing state). The deterministic interpretation is shown.",
        "AX-01 şu anda bu isteği alamadı (meşgul ya da durum değiştiriyor). Deterministik yorum gösteriliyor.",
    ),
    ("insight", "model_unavailable"): (
        "AX-01 could not be asked for this request. The deterministic interpretation is shown.",
        "AX-01'e bu istek için sorulamadı. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "timeout"): (
        "AX-01 did not answer in time. The deterministic interpretation is shown.",
        "AX-01 zamanında yanıt vermedi. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "model_error"): (
        "AX-01 stopped with a technical error. The deterministic interpretation is shown.",
        "AX-01 teknik bir hatayla durdu. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "cancelled"): (
        "The request was cancelled. The deterministic interpretation is shown.",
        "İstek iptal edildi. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "deterministic_only"): (
        "This analysis has a deterministic interpretation only; AX-01 is not asked about it. The deterministic interpretation is shown.",
        "Bu analizin yalnızca deterministik yorumu vardır; AX-01'e sorulmaz. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "validation_failed"): (
        "The AX-01 selection did not pass validation and was discarded. The deterministic interpretation is shown.",
        "AX-01 seçimi doğrulamadan geçmedi ve atıldı. Deterministik yorum gösteriliyor.",
    ),
}

#: A few sub-codes deserve their own sentence; every other sub-code uses its outcome's sentence.
_CODE_MESSAGES: dict[tuple[str, str, str], _Msg] = {
    ("planner", "semantic_invalid", "wrong_column_kind"): (
        "A column in the proposal has the wrong kind for the chosen operation (for example a numeric column used for grouping). It was rejected.",
        "Önerideki bir sütun seçilen işlem için uygun türde değil (örneğin gruplama için sayısal sütun). Reddedildi.",
    ),
    ("planner", "semantic_invalid", "unknown_column_id"): (
        "The proposal named a column that does not exist in this dataset and was rejected.",
        "Öneri, bu veri kümesinde bulunmayan bir sütunu andı ve reddedildi.",
    ),
    ("planner", "semantic_invalid", "k_out_of_range"): (
        "The proposed number of clusters is above the allowed limit and was rejected.",
        "Önerilen küme sayısı izin verilen sınırın üzerinde ve reddedildi.",
    ),
    ("planner", "router_error", "output_too_large"): (
        "AX-01's answer was longer than the allowed size and was discarded. Nothing was run.",
        "AX-01 yanıtı izin verilen boyuttan uzundu ve atıldı. Hiçbir şey çalıştırılmadı.",
    ),
    ("planner", "router_error", "worker_crashed"): (
        "The AX-01 process stopped unexpectedly. Nothing was run; the model must be loaded again.",
        "AX-01 süreci beklenmedik biçimde durdu. Hiçbir şey çalıştırılmadı; modelin yeniden yüklenmesi gerekir.",
    ),
    ("planner", "stale_response", "request_stale"): (
        "The dataset changed while AX-01 was working, so its answer was discarded.",
        "AX-01 çalışırken veri kümesi değişti; bu yüzden yanıtı atıldı.",
    ),
    ("insight", "model_busy", "busy"): (
        "AX-01 is busy with another request. The deterministic interpretation is shown.",
        "AX-01 başka bir istekle meşgul. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "model_busy", "insight_in_progress"): (
        "Another Insights request is already running. The deterministic interpretation is shown.",
        "Başka bir İçgörü isteği zaten çalışıyor. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "model_unavailable", "unsupported"): (
        "AX-01 is not supported on this computer (it needs macOS on Apple Silicon). The deterministic interpretation is shown.",
        "AX-01 bu bilgisayarda desteklenmiyor (Apple Silicon üzerinde macOS gerekir). Deterministik yorum gösteriliyor.",
    ),
    ("insight", "model_unavailable", "not_installed"): (
        "No AX-01 model pack is installed. The deterministic interpretation is shown.",
        "Kurulu bir AX-01 model paketi yok. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "model_unavailable", "installed"): (
        "AX-01 is installed but not loaded. The deterministic interpretation is shown.",
        "AX-01 kurulu ancak yüklü değil. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "model_unavailable", "installing"): (
        "An AX-01 pack is being installed, so AX-01 was not asked. The deterministic interpretation is shown.",
        "Bir AX-01 paketi kuruluyor; bu yüzden AX-01'e sorulmadı. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "model_unavailable", "verifying"): (
        "An AX-01 pack is being verified, so AX-01 was not asked. The deterministic interpretation is shown.",
        "Bir AX-01 paketi doğrulanıyor; bu yüzden AX-01'e sorulmadı. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "model_unavailable", "loading"): (
        "AX-01 is still loading, so it was not asked. The deterministic interpretation is shown.",
        "AX-01 hâlâ yükleniyor; bu yüzden ona sorulmadı. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "model_unavailable", "unloading"): (
        "AX-01 is being unloaded, so it was not asked. The deterministic interpretation is shown.",
        "AX-01 bellekten kaldırılıyor; bu yüzden ona sorulmadı. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "model_unavailable", "error"): (
        "AX-01 is in an error state, so it was not asked. The deterministic interpretation is shown.",
        "AX-01 hata durumunda; bu yüzden ona sorulmadı. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "model_unavailable", "insight_unsupported"): (
        "This AX-01 pack has no Insights capability, so it was not asked. The deterministic interpretation is shown.",
        "Bu AX-01 paketinin İçgörü yeteneği yok; bu yüzden ona sorulmadı. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "model_unavailable", "invalid_purpose"): (
        "AX-01 did not accept this kind of request, so it was not asked. The deterministic interpretation is shown.",
        "AX-01 bu tür bir isteği kabul etmedi; bu yüzden ona sorulmadı. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "validation_failed", "invalid_json"): (
        "The AX-01 selection was not valid JSON and was discarded. The deterministic interpretation is shown.",
        "AX-01 seçimi geçerli JSON değildi ve atıldı. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "validation_failed", "invalid_shape"): (
        "The AX-01 selection did not have the expected fields and was discarded. The deterministic interpretation is shown.",
        "AX-01 seçimi beklenen alanlara sahip değildi ve atıldı. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "validation_failed", "unknown_id"): (
        "The AX-01 selection named an item that was not offered and was discarded. The deterministic interpretation is shown.",
        "AX-01 seçimi sunulmayan bir öğeyi andı ve atıldı. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "validation_failed", "duplicate_id"): (
        "The AX-01 selection repeated an item and was discarded. The deterministic interpretation is shown.",
        "AX-01 seçimi bir öğeyi yineledi ve atıldı. Deterministik yorum gösteriliyor.",
    ),
    ("insight", "validation_failed", "invalid_list"): (
        "An AX-01 selection list had the wrong form or length and was discarded. The deterministic interpretation is shown.",
        "AX-01 seçim listelerinden biri yanlış biçimde veya uzunluktaydı ve atıldı. Deterministik yorum gösteriliyor.",
    ),
}

#: Used only when an outcome itself is not in the allow-list (a defect elsewhere must not become a blank line).
_GENERIC: _Msg = (
    "The request did not complete. Nothing was run.",
    "İstek tamamlanamadı. Hiçbir şey çalıştırılmadı.",
)

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")  # used with fullmatch only
_SAFE_VERSION = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9._/-]{0,63}"
)  # fullmatch only; e.g. axiom.rules/0.1


# --------------------------------------------------------------------------- building the record


def _clean_code(kind: str, outcome: str, code: Any) -> str | None:
    if code is None:
        return None
    allowed = _ALLOW[kind].get(outcome, frozenset())
    return code if isinstance(code, str) and code in allowed else UNSPECIFIED


def _clean_pack(pack: Any) -> dict[str, str] | None:
    """The registry pack id and version, only when both are known and look like identifiers."""
    if not isinstance(pack, dict):
        return None
    pack_id, version = pack.get("pack_id"), pack.get("pack_version")
    if (
        isinstance(pack_id, str)
        and isinstance(version, str)
        and _SAFE_ID.fullmatch(pack_id)
        and _SAFE_ID.fullmatch(version)
    ):
        return {"pack_id": pack_id, "pack_version": version}
    return None


def _build(
    kind: str,
    outcome: str,
    code: Any,
    route: str | None,
    pack: Any,
    route_version: str | None,
) -> dict[str, Any]:
    known = outcome in _ALLOW[kind]
    outcome = outcome if known else UNSPECIFIED
    code = _clean_code(kind, outcome, code) if known else None
    if route not in ROUTES:
        route = None
    if outcome == UNSPECIFIED:
        en, tr = _GENERIC
    else:
        en, tr = _CODE_MESSAGES.get((kind, outcome, code or ""), _OUTCOME_MESSAGES[(kind, outcome)])
    ident = f"{kind}.{outcome}" + (f".{code}" if code else "")
    return {
        "version": VERSION,
        "kind": kind,
        "id": ident,
        "outcome": outcome,
        "code": code,
        "route": route,
        # The rules version is a constant of the code, not a model fact; a model has a pack instead.
        "route_version": route_version
        if route == "rules" and _SAFE_VERSION.fullmatch(route_version or "")
        else None,
        "pack": _clean_pack(pack) if route == "model" else None,
        "message": {"en": en, "tr": tr},
    }


def planner_diagnostic(
    status: str,
    *,
    code: Any = None,
    reason: Any = None,
    route: str | None,
    pack: Any = None,
    route_version: str | None = None,
) -> dict[str, Any]:
    """Diagnostic for one planner review. CLARIFY and REJECT carry their contract ``reason`` as the sub-code."""
    return _build(
        "planner",
        status,
        reason if status in ("clarify", "reject") else code,
        route,
        pack,
        route_version,
    )


def insight_diagnostic(
    outcome: str, *, code: Any = None, route: str | None, pack: Any = None
) -> dict[str, Any]:
    """Diagnostic for one ``insight_generate`` reply. ``route`` is ``model`` only if the model was asked."""
    return _build("insight", outcome, code, route, pack, None)


# --------------------------------------------------------------------------- bounded in-memory counts


class DiagnosticCounts:
    """Counts of diagnostic identifiers since the process started. Memory only, never persisted or sent.

    A key is ``(kind, route, outcome, code)``: every part comes from a closed list, so the key space is bounded;
    ``MAX_KEYS`` is a second, defensive bound. Only integers are stored, never text from a request or a model.
    """

    MAX_KEYS = 512

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counts: dict[tuple[str, str, str, str], int] = {}
        self._overflow = 0

    def record(self, diagnostic: dict[str, Any]) -> None:
        key = (
            str(diagnostic.get("kind")),
            str(diagnostic.get("route") or "none"),
            str(diagnostic.get("outcome")),
            str(diagnostic.get("code") or "none"),
        )
        with self._lock:
            if key in self._counts or len(self._counts) < self.MAX_KEYS:
                self._counts[key] = self._counts.get(key, 0) + 1
            else:
                self._overflow += 1

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            rows = [
                {"kind": k, "route": r, "outcome": o, "code": c, "count": n}
                for (k, r, o, c), n in sorted(self._counts.items())
            ]
            return {"version": VERSION, "counts": rows, "overflow": self._overflow}

    def clear(self) -> None:
        with self._lock:
            self._counts.clear()
            self._overflow = 0


__all__ = [
    "INSIGHT_CODES",
    "PLANNER_CODES",
    "ROUTES",
    "UNSPECIFIED",
    "VERSION",
    "DiagnosticCounts",
    "insight_diagnostic",
    "planner_diagnostic",
]
