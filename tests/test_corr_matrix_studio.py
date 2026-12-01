"""Correlation matrix (Issue #34) through the Guard, the Studio service, Passports and Insights.

The Core numerics are tested in ``test_corr_matrix.py``. Here: the manual-only route, the exact
eligibility preview, cancellation of a confirmed run, deterministic-only insights, a new Passport's
replay, and the replay of a legacy reference Passport on this engine (ADR 0008 semantics).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from axiom import parse_plan_object
from axiom.passport import loads_passport, validate_passport
from axiom.passport_schema import PassportError
from axiom.replay import replay
from axiom_router import Guard, ReviewStatus
from axiom_router.guard import MANUAL_ONLY_OPERATIONS
from axiom_studio import service as service_module
from axiom_studio.insights.compose import compose
from axiom_studio.insights.facts import build_facts
from axiom_studio.insights.texts import render_fact
from axiom_studio.service import Service, error_fields
from test_studio_service import EXAMPLE, load, preview, run

ROOT = Path(__file__).resolve().parents[1]
LEGACY = ROOT / "docs/evidence/experiments/EXP-005-cross-platform/reference"
COLUMNS = ["gdp_per_capita", "unemployment_rate", "education_years", "household_income"]
MATRIX = {
    "operation": "corr_matrix",
    "columns": COLUMNS,
    "method": "pearson",
    "missing": "pairwise",
}


@pytest.fixture
def svc(tmp_path: Path) -> Service:
    return Service(data_dir=tmp_path / "data")


def _matrix_run(svc: Service, plan: dict[str, Any] | None = None) -> tuple[str, dict[str, Any]]:
    did = load(svc)["dataset_id"]
    return did, run(svc, did, preview(svc, did, plan or MATRIX))


# --------------------------------------------------------------------------- Guard and service


def test_manual_preview_shows_every_column_and_both_explicit_parameters(svc: Service) -> None:
    did = load(svc)["dataset_id"]
    view = preview(svc, did, MATRIX)
    assert view["source"] == "manual" and view["operation"] == "corr_matrix"
    assert [c["role"] for c in view["columns"]] == ["column"] * 4
    assert [c["name"] for c in view["columns"]] == COLUMNS
    assert view["parameters"] == {"method": "pearson", "missing": "pairwise"}
    assert "pairwise" in view["missing_values"].lower()
    out = run(svc, did, view)
    res = out["core"]["result"]
    assert res["columns"] == COLUMNS and len(res["coefficients"]) == 4
    assert all(res["coefficients"][i][i] == 1.0 for i in range(4))


def test_router_cannot_propose_a_matrix_and_the_guard_refuses_a_non_manual_source() -> None:
    from axiom_router import CandidateError
    from axiom_router.contract import parse_candidate

    text = json.dumps(
        {"version": "axiom.candidate/1", "action": "PLAN", "operation": "corr_matrix",
         "columns": ["c1", "c2"], "method": "pearson", "missing": "pairwise"}
    )  # fmt: skip
    with pytest.raises(CandidateError):
        parse_candidate(text)
    assert MANUAL_ONLY_OPERATIONS == frozenset({"corr_matrix"})
    from test_guard import DS

    guard = Guard(DS, executor=lambda *a: pytest.fail("must not execute"))
    plan = parse_plan_object(
        {"schema_version": "axiom.plan/1", "operation": "corr_matrix",
         "columns": ["income", "age"], "method": "pearson", "missing": "listwise"}
    )  # fmt: skip
    with guard._lock:  # noqa: SLF001 - the defensive branch is unreachable through the router
        review = guard._open_preview(plan, "model")  # noqa: SLF001
    assert review.status is ReviewStatus.SEMANTIC_INVALID
    assert review.code == "core_plan_invalid" and review.confirmation is None
    assert guard.propose_manual(plan).status is ReviewStatus.AWAITING_CONFIRMATION


def test_eligibility_preview_gives_exact_pair_counts_for_both_policies(svc: Service) -> None:
    did = load(svc)["dataset_id"]
    for missing in ("pairwise", "listwise"):
        plan = {**MATRIX, "missing": missing}
        view = preview(svc, did, plan)
        body = svc.dispatch(
            "preview_eligibility",
            {"dataset_id": did, "token": view["token"], "digest": view["confirmation_digest"]},
        )
        result = run(svc, did, view)["core"]["result"]
        n = result["n"]
        off = [n[i][j] for i in range(4) for j in range(i + 1, 4)]
        assert body["missing"] == missing and body["n_columns"] == 4 and body["n_pairs"] == 6
        assert [c["n_valid"] for c in body["per_column"]] == [
            c["n_valid"] for c in result["per_column"]
        ]
        if missing == "listwise":
            assert body["n_used"] == result["listwise"]["n_used"] == off[0]
            assert body["n_excluded"] == result["listwise"]["n_excluded"]
        else:
            assert (body["n_pair_min"], body["n_pair_max"]) == (min(off), max(off))
            assert body["n_pairs_below_minimum"] == 0


def test_cancel_run_stops_a_confirmed_matrix_and_leaves_no_result(
    svc: Service, monkeypatch: pytest.MonkeyPatch
) -> None:
    did = load(svc)["dataset_id"]
    view = preview(svc, did, MATRIX)
    real = service_module.execute
    answers: list[dict[str, Any]] = []

    def cancel_then_execute(*args: Any, **kwargs: Any) -> Any:
        answers.append(svc.dispatch("cancel_run", {}))  # the light op, while the run is active
        return real(*args, **kwargs)

    monkeypatch.setattr(service_module, "execute", cancel_then_execute)
    with pytest.raises(Exception) as err:
        run(svc, did, view)
    assert error_fields(err.value)[0] == "cancelled"
    assert answers == [{"requested": True, "active": True, "supported": True}]
    assert not svc._analyses  # noqa: SLF001 - nothing was recorded
    idle = {"requested": False, "active": False, "supported": False}
    assert svc.dispatch("cancel_run", {}) == idle  # no run active: nothing to request
    monkeypatch.setattr(service_module, "execute", real)
    out = run(svc, did, preview(svc, did, MATRIX))  # the flag was cleared: a new run completes
    assert out["core"]["operation"] == "corr_matrix"


def test_cancel_run_does_not_stop_operations_without_checkpoints(
    svc: Service, monkeypatch: pytest.MonkeyPatch
) -> None:
    did = load(svc)["dataset_id"]
    view = preview(svc, did, {"operation": "inspect", "columns": ["gdp_per_capita"]})
    real = service_module.execute

    answers: list[dict[str, Any]] = []

    def cancel_then_execute(*args: Any, **kwargs: Any) -> Any:
        answers.append(svc.dispatch("cancel_run", {}))
        return real(*args, **kwargs)

    monkeypatch.setattr(service_module, "execute", cancel_then_execute)
    assert run(svc, did, view)["core"]["operation"] == "inspect"
    # the answer says honestly that this operation has no checkpoints, so nothing was requested
    assert answers == [{"requested": False, "active": True, "supported": False}]


def _recorded(svc: Service) -> tuple[int, list[Any]]:
    return len(svc._analyses), svc.dispatch("list_recent", {})["items"]  # noqa: SLF001


def test_a_request_during_the_eigensolver_yields_no_result_no_recent_and_no_passport(
    svc: Service, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cancellation observed before completion writes nothing; the token stays one-shot."""
    import numpy as np

    did = load(svc)["dataset_id"]
    view = preview(svc, did, MATRIX)
    real_eig = np.linalg.eigvalsh
    seen: list[dict[str, Any]] = []

    def request_while_solving(a: Any) -> Any:
        out = real_eig(a)
        seen.append(svc.dispatch("cancel_run", {}))  # arrives while the solver runs
        return out

    monkeypatch.setattr(np.linalg, "eigvalsh", request_while_solving)
    with pytest.raises(Exception) as err:
        run(svc, did, view)
    assert error_fields(err.value)[0] == "cancelled"
    assert seen == [{"requested": True, "active": True, "supported": True}]
    assert _recorded(svc) == (0, [])
    blobs = [
        f for d in ("results", "passports") for f in svc.store.root.rglob(f"{d}/*") if f.is_file()
    ]
    assert blobs == []  # nothing was written to the store
    with pytest.raises(Exception) as again:  # the consumed token cannot be replayed
        run(svc, did, view)
    assert error_fields(again.value)[0] != "cancelled"
    monkeypatch.setattr(np.linalg, "eigvalsh", real_eig)
    out = run(svc, did, preview(svc, did, MATRIX))  # the next run is unaffected
    assert out["core"]["operation"] == "corr_matrix"
    assert _recorded(svc)[0] == 1


def test_a_request_after_the_last_checkpoint_is_too_late_and_the_run_completes(
    svc: Service, monkeypatch: pytest.MonkeyPatch
) -> None:
    did = load(svc)["dataset_id"]
    view = preview(svc, did, MATRIX)
    real = service_module.execute
    answers: list[dict[str, Any]] = []

    def finish_then_request(*args: Any, **kwargs: Any) -> Any:
        result = real(*args, **kwargs)  # every checkpoint has passed
        answers.append(svc.dispatch("cancel_run", {}))
        return result

    monkeypatch.setattr(service_module, "execute", finish_then_request)
    out = run(svc, did, view)  # a request is not a completed cancellation
    assert out["core"]["operation"] == "corr_matrix"
    assert answers == [{"requested": True, "active": True, "supported": True}]
    assert _recorded(svc)[0] == 1
    # and the stale request does not leak into the next run
    monkeypatch.setattr(service_module, "execute", real)
    assert run(svc, did, preview(svc, did, MATRIX))["core"]["operation"] == "corr_matrix"


def test_cancel_run_is_on_every_allow_list() -> None:
    rust = (ROOT / "studio/src-tauri/src/sidecar.rs").read_text("utf-8")
    ts = (ROOT / "studio/src/bridge/ops.ts").read_text("utf-8")
    assert '"cancel_run"' in rust and '"cancel_run"' in ts
    assert "cancel_run" in Service(data_dir=None).operations


def test_binding_refusal_is_structured(svc: Service) -> None:
    did = load(svc)["dataset_id"]
    out = svc.dispatch(
        "propose_plan",
        {"dataset_id": did, "plan": {**MATRIX, "columns": ["gdp_per_capita", "macro_region"]}},
    )
    assert out["status"] == "binding_rejected" and out["confirmation"] is None


# --------------------------------------------------------------------------- Insights


def test_insights_are_deterministic_only_and_the_model_is_never_asked(svc: Service) -> None:
    _, out = _matrix_run(svc)
    reply = svc.dispatch("insight_generate", {"analysis_id": out["analysis_id"], "language": "en"})
    assert reply["status"] == "fallback"
    assert reply["diagnostic"]["outcome"] == "deterministic_only"
    assert reply["diagnostic"].get("route") is None
    assert reply["insight"]["findings"]


@pytest.mark.parametrize("lang", ["en", "tr"])
def test_matrix_facts_state_only_stored_values_and_no_hypothesis(svc: Service, lang: str) -> None:
    _, out = _matrix_run(svc)
    core = list(svc._analyses.values())[-1].result.core  # noqa: SLF001
    facts, truncated, _ = build_facts(core)
    kinds = [f["kind"] for f in facts]
    assert kinds[0] == "corr_matrix.scope"
    assert "corr_matrix.strongest_positive" in kinds or "corr_matrix.strongest_negative" in kinds
    res = core["result"]
    stored = {res["coefficients"][i][j] for i in range(4) for j in range(4) if i != j}
    for f in facts:
        if "coefficient" in f["values"]:
            assert f["values"]["coefficient"] in stored
        assert render_fact(f, lang)
    doc = compose(core, lang, {})
    assert doc["hypotheses"] == []  # no hypothesis is derived from a matrix
    texts = [doc["headline"], *(x["text"] for k in ("findings", "limitations") for x in doc[k])]
    for text in texts:
        assert text and "{" not in text and "None" not in text
    assert truncated == []
    ids = {x["id"] for x in doc["limitations"]}
    assert {"l.corr_matrix_pairwise_only", "l.corr_matrix_shape", "l.corr_matrix_missing"} <= ids


# --------------------------------------------------------------------------- Passports


def test_new_matrix_passport_validates_and_replays_exactly(svc: Service) -> None:
    _, out = _matrix_run(svc)
    made = svc.dispatch("create_passport", {"analysis_id": out["analysis_id"]})["passport"]
    assert made["matches_confirmed_result"] is True
    assert all(c["status"] == "pass" for c in made["integrity"])
    replayed = svc.dispatch("replay_passport", {"analysis_id": out["analysis_id"]})
    assert replayed["passport"]["replays"][-1]["verdict"] == "exact_match"


def test_legacy_reference_passport_replays_on_this_engine_and_is_not_rewritten() -> None:
    path = LEGACY / "example__relate_pearson.passport.json"
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    report = replay(loads_passport(path.read_bytes()), EXAMPLE)
    assert report["verdict"] == "exact_match"  # byte-identical result bytes
    assert report["comparison_mode"] == "cross_environment_numeric"
    differing = {d["field"] for d in report["environment"]["differences"]}
    assert "code.package_files_sha256" in differing  # new engine files: identity changed
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


def test_an_engine_without_the_operation_refuses_a_matrix_passport(svc: Service) -> None:
    """An engine that predates the operation rejects the result block structurally."""
    from axiom import passport_schema as ps

    _, out = _matrix_run(svc)
    svc.dispatch("create_passport", {"analysis_id": out["analysis_id"]})
    document = list(svc._analyses.values())[-1].passport  # noqa: SLF001
    validate_passport(document)
    variant = ps._core_variant  # noqa: SLF001
    older = {op: variant(op) for op in ps.OPERATION_RESULTS if op != "corr_matrix"}
    old_spec = {
        **ps.passport_spec(document["passport_version"]),
        "result": ps.one_of("operation", older),
    }
    with pytest.raises(PassportError) as err:
        ps.validate_document(document, old_spec, "passport")
    assert err.value.code == "invalid_passport"
