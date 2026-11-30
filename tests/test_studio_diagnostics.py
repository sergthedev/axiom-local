"""Failure diagnostics and route labels (INT-001B T1), with the labelled FAKE worker and synthetic fixtures only.

No real model is ever loaded or asked. The fake worker returns canned text, so these are contract tests of the
diagnostic record (closed identifiers, bilingual reasons, route and pack identity, no data disclosure); nothing in
this file measures model quality. Part A tests the module and its drift guards; part B drives the planner path; part C
drives the Insights path; part D checks privacy and the bounded counts.
"""

from __future__ import annotations

import inspect
import json
import re
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from _ax01_helpers import fake_factory, make_registry_and_pack, no_sample, posix_only
from axiom import plan as core_plan
from axiom.limits import Limits
from axiom_router import guard as guard_module
from axiom_router.contract import CLARIFY_REASONS, REJECT_REASONS
from axiom_router.guard import ReviewStatus
from axiom_router.rules import RULES_VERSION
from axiom_studio import diagnostics as dg
from axiom_studio import insights_service
from axiom_studio.ax01.client import WorkerError
from axiom_studio.ax01.manifest import PackError
from axiom_studio.ax01.provider import Ax01Provider
from axiom_studio.service import Service
from test_studio_ax01_service import PLAN_ASK, rules_answer
from test_studio_service import EXAMPLE, PEARSON, load, preview, run

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
CAND = "axiom.candidate/1"
ICAND = "axiom.insight.candidate/1"
GOOD_SELECTION = json.dumps(
    {
        "version": ICAND,
        "highlights": [],
        "hypotheses": ["h.reverse", "h.confounding"],
        "next": ["n.inspect_pair"],
    }
)
MARKER_REQUEST = "ZZREQUESTMARKER"
MARKER_OUTPUT = "ZZMODELOUTPUTMARKER"


def _src(rel: str) -> str:
    return (SRC / rel).read_text(encoding="utf-8")


# =========================================================================== A. the module and its drift guards


def test_every_planner_status_and_insight_outcome_is_in_the_allow_list_with_both_messages() -> None:
    assert {s.value for s in ReviewStatus} | {"cancelled"} == set(dg.PLANNER_CODES)
    for kind, table in (("planner", dg.PLANNER_CODES), ("insight", dg.INSIGHT_CODES)):
        for outcome in table:
            en, tr = dg._OUTCOME_MESSAGES[(kind, outcome)]  # noqa: SLF001
            assert en.strip() and tr.strip() and en != tr
    assert set(dg._OUTCOME_MESSAGES) == {  # noqa: SLF001
        ("planner", o) for o in dg.PLANNER_CODES
    } | {("insight", o) for o in dg.INSIGHT_CODES}
    for kind, outcome, code in dg._CODE_MESSAGES:  # noqa: SLF001
        assert code in dg._ALLOW[kind][outcome], (kind, outcome, code)  # noqa: SLF001
    for en, tr in [*dg._OUTCOME_MESSAGES.values(), *dg._CODE_MESSAGES.values()]:  # noqa: SLF001
        assert not re.search(
            r"[{}%]", en + tr
        )  # no placeholders: nothing from outside is interpolated


def test_the_json_stage_codes_are_exactly_the_codes_the_contract_raises() -> None:
    raised = set(
        re.findall(r'CandidateError\(\s*"json",\s*"([a-z_]+)"', _src("axiom_router/contract.py"))
    )
    assert raised == set(dg.PLANNER_CODES["invalid_json"])
    assert set(
        re.findall(r'CandidateError\(\s*"schema",\s*"([a-z_]+)"', _src("axiom_router/contract.py"))
    ) == {"invalid_candidate"}


def test_the_semantic_codes_are_exactly_the_codes_the_validator_raises() -> None:
    raised = set(re.findall(r'SemanticError\(\s*"([a-z_]+)"', _src("axiom_router/semantic.py")))
    assert raised == set(dg.PLANNER_CODES["semantic_invalid"])


def test_the_binding_codes_cover_what_core_validation_raises_for_a_bound_plan() -> None:
    body = inspect.getsource(core_plan.validate_plan_for_dataset)
    raised = set(re.findall(r'PlanError\(\s*"([a-z_]+)"', body))
    raised |= set(
        re.findall(r'PlanError\(\s*"([a-z_]+)"', inspect.getsource(core_plan.revalidate_plan))
    )
    assert raised <= set(dg.PLANNER_CODES["binding_rejected"]) | set(
        dg.PLANNER_CODES["invalid_candidate"]
    )
    assert set(dg.PLANNER_CODES["binding_rejected"]) - raised <= {"invalid_plan"}


def test_the_stale_codes_follow_the_guard_request_states() -> None:
    states = {f"request_{s.value}" for s in guard_module._RequestState} - {"request_open"}  # noqa: SLF001
    assert set(dg.PLANNER_CODES["stale_response"]) == states | {"unknown_request", "request_stale"}
    assert 'code="unknown_request"' in inspect.getsource(guard_module.Guard._take_request)  # noqa: SLF001


def test_the_clarify_and_reject_codes_are_the_contract_reasons() -> None:
    assert dg.PLANNER_CODES["clarify"] == frozenset(CLARIFY_REASONS)
    assert dg.PLANNER_CODES["reject"] == frozenset(REJECT_REASONS)


def test_the_worker_codes_cover_every_code_the_client_can_raise_for_a_request() -> None:
    raised = set(re.findall(r'WorkerError\(\s*"([a-z_]+)"', _src("axiom_studio/ax01/client.py")))
    raised |= set(re.findall(r'WorkerError\(\s*"([a-z_]+)"', _src("axiom_studio/ax01/provider.py")))
    client = _src("axiom_studio/ax01/client.py")
    assert (
        '"worker_stopped"' in client and '"worker_not_running"' in client
    )  # a conditional expression
    raised |= {"worker_stopped", "worker_not_running"}
    not_for_a_sent_request = {
        "already_started",
        "spawn_failed",
        "offline_not_enforced",
    }  # start, load
    allowed = set(dg._WORKER_CODES) | set(dg._TIMEOUT_CODES)  # noqa: SLF001
    assert raised - not_for_a_sent_request == allowed - {"timeout"}


def test_the_insight_validation_codes_are_exactly_the_codes_the_validator_raises() -> None:
    raised = set(
        re.findall(r'CandidateRejected\(\s*"([a-z_]+)"', _src("axiom_studio/insights/model.py"))
    )
    assert raised == set(dg.INSIGHT_CODES["validation_failed"])
    used = set(re.findall(r'fallback\(\s*"([a-z_]+)"', _src("axiom_studio/insights_service.py")))
    assert used <= set(dg.INSIGHT_CODES)


def test_unknown_values_become_unspecified_and_cannot_carry_text() -> None:
    hostile = "/private/example/data.csv"
    d = dg.planner_diagnostic("semantic_invalid", code=hostile, route="model", pack=None)
    assert d["code"] == "unspecified" and hostile not in json.dumps(d)
    d = dg.planner_diagnostic("not_a_status", code="x", route="model")
    assert (
        d["outcome"] == "unspecified"
        and d["code"] is None
        and d["message"]["en"]
        and d["message"]["tr"]
    )
    d = dg.planner_diagnostic("clarify", reason="a free-text reason from a model", route="model")
    assert d["code"] == "unspecified"
    d = dg.insight_diagnostic("validation_failed", code={"raw": MARKER_OUTPUT}, route="model")
    assert d["code"] == "unspecified" and MARKER_OUTPUT not in json.dumps(d)
    assert dg.planner_diagnostic("cancelled", code=None, route="bogus")["route"] is None
    assert dg.insight_diagnostic("ok", route="model")["code"] is None


def test_pack_identity_is_kept_only_for_the_model_route_and_only_if_it_looks_like_an_identifier() -> (
    None
):
    pack = {
        "pack_id": "ax01-test-pack",
        "pack_version": "0.0.1",
        "adapter_sha256": "ab" * 32,
        "x": "/p",
    }
    d = dg.planner_diagnostic("router_timeout", code="timeout", route="model", pack=pack)
    assert d["pack"] == {"pack_id": "ax01-test-pack", "pack_version": "0.0.1"}
    assert (
        dg.planner_diagnostic("clarify", reason="missing_cluster_count", route="rules", pack=pack)[
            "pack"
        ]
        is None
    )
    assert dg.planner_diagnostic("cancelled", route="manual", pack=pack)["pack"] is None
    for bad in (
        None,
        {},
        {"pack_id": None, "pack_version": None},
        {"pack_id": "a/b", "pack_version": "1"},
    ):
        assert dg.planner_diagnostic("cancelled", route="model", pack=bad)["pack"] is None
    rules = dg.planner_diagnostic(
        "clarify", reason="missing_cluster_count", route="rules", route_version=RULES_VERSION
    )
    assert rules["route_version"] == RULES_VERSION and rules["pack"] is None


def test_the_record_has_a_fixed_shape_and_a_stable_id() -> None:
    d = dg.planner_diagnostic("semantic_invalid", code="wrong_column_kind", route="model")
    assert set(d) == {
        "version",
        "kind",
        "id",
        "outcome",
        "code",
        "route",
        "route_version",
        "pack",
        "message",
    }
    assert (
        d["id"] == "planner.semantic_invalid.wrong_column_kind"
        and d["version"] == "axiom.diagnostic/1"
    )
    assert set(d["message"]) == {"en", "tr"} and "kind" in d["message"]["en"]
    assert dg.insight_diagnostic("cancelled", route=None)["id"] == "insight.cancelled"


# =========================================================================== B. planner path (FAKE worker)


def make_service(
    tmp_path: Path, mode: str = "ok", *, limits: Limits | None = None, **env: str
) -> Service:
    reg, pack = make_registry_and_pack(tmp_path)
    provider = Ax01Provider(
        tmp_path / "data", registry=reg, client_factory=fake_factory(mode, **env), sampler=no_sample,
        platform_ok=lambda: True, monitor_interval=0.05,
    )  # fmt: skip
    provider.install(pack)
    return Service(
        data_dir=tmp_path / "data", ax01=provider, **({"limits": limits} if limits else {})
    )


def propose(svc: Service, ds: str, request: str = PLAN_ASK) -> dict[str, Any]:
    return svc.dispatch("ax01_propose", {"dataset_id": ds, "request": request})


def _cand(**fields: Any) -> str:
    return json.dumps({"version": CAND, **fields})


PLANNER_CASES = [
    pytest.param("this is not json", "invalid_json", "invalid_json", id="invalid_json"),
    pytest.param('{"a":1,"a":2}', "invalid_json", "duplicate_key", id="duplicate_key"),
    pytest.param("[1, 2]", "invalid_json", "not_an_object", id="not_an_object"),
    pytest.param(
        _cand(action="PLAN", extra=1),
        "invalid_candidate",
        "invalid_candidate",
        id="invalid_candidate",
    ),
    pytest.param(
        _cand(action="PLAN", operation="inspect", columns=["c99"]),
        "semantic_invalid",
        "unknown_column_id",
        id="unknown_column",
    ),  # fmt: skip
    pytest.param(
        _cand(action="PLAN", operation="compare", group_by="c3", measure="c4"),
        "semantic_invalid",
        "wrong_column_kind",
        id="wrong_column_kind",
    ),  # fmt: skip
    pytest.param(
        _cand(action="PLAN", operation="cluster", features=["c3", "c4"], k=65),
        "semantic_invalid",
        "k_out_of_range",
        id="k_out_of_range",
    ),  # fmt: skip
    pytest.param(
        _cand(action="CLARIFY", reason="missing_cluster_count"),
        "clarify",
        "missing_cluster_count",
        id="clarify",
    ),
    pytest.param(
        _cand(action="REJECT", reason="forecasting"), "reject", "forecasting", id="reject"
    ),
]


@posix_only
@pytest.mark.parametrize(("answer", "outcome", "code"), PLANNER_CASES)
def test_a_model_answer_gets_its_own_outcome_code_route_and_pack(
    tmp_path: Path, answer: str, outcome: str, code: str
) -> None:
    svc = make_service(tmp_path, FAKE_AX01_ANSWER=answer)
    try:
        ds = load(svc)["dataset_id"]
        svc.dispatch("ax01_load", {})
        out = propose(svc, ds)
        d = out["diagnostic"]
        assert out["status"] == outcome and d["outcome"] == outcome and d["code"] == code
        assert d["kind"] == "planner" and d["route"] == "model" and d["route_version"] is None
        assert d["pack"] == {"pack_id": "ax01-test-pack", "pack_version": "0.0.1"}
        assert (
            d["message"]["en"] and d["message"]["tr"] and d["message"]["en"] != d["message"]["tr"]
        )
        assert out["confirmation"] is None and not svc._analyses  # noqa: SLF001  (nothing ran)
        assert out["candidate_text"] == answer  # the existing field is unchanged by the diagnostic
        assert svc.diagnostics.snapshot()["counts"] == [
            {"kind": "planner", "route": "model", "outcome": outcome, "code": code, "count": 1}
        ]
    finally:
        svc.close()


@posix_only
def test_a_valid_model_proposal_is_labelled_model_with_the_pack_and_runs_nothing(
    tmp_path: Path,
) -> None:
    probe = Service(data_dir=tmp_path / "p")
    answer = rules_answer(probe, load(probe)["dataset_id"])
    svc = make_service(tmp_path, FAKE_AX01_ANSWER=answer)
    try:
        ds = load(svc)["dataset_id"]
        svc.dispatch("ax01_load", {})
        out = propose(svc, ds)
        d = out["diagnostic"]
        assert out["status"] == "awaiting_confirmation" and out["confirmation"]["source"] == "model"
        assert (d["route"], d["outcome"], d["code"]) == ("model", "awaiting_confirmation", None)
        assert d["pack"] == {"pack_id": "ax01-test-pack", "pack_version": "0.0.1"}
        assert not svc._analyses  # noqa: SLF001
    finally:
        svc.close()


@posix_only
def test_a_cluster_proposal_that_core_cannot_bind_is_binding_rejected(tmp_path: Path) -> None:
    answer = _cand(action="PLAN", operation="cluster", features=["c3", "c4"], k=3)
    svc = make_service(tmp_path, limits=Limits(max_cluster_work=1), FAKE_AX01_ANSWER=answer)
    try:
        ds = load(svc)["dataset_id"]
        svc.dispatch("ax01_load", {})
        d = propose(svc, ds)["diagnostic"]
        assert (d["outcome"], d["code"], d["route"]) == (
            "binding_rejected",
            "cluster_workload_too_large",
            "model",
        )
    finally:
        svc.close()


@posix_only
def test_timeout_crash_and_unavailable_are_system_outcomes_not_rejections(tmp_path: Path) -> None:
    svc = make_service(tmp_path, "hang")
    try:
        ds = load(svc)["dataset_id"]
        svc.dispatch("ax01_load", {})
        svc.ax01.request_timeout_s = 0.6
        out = propose(svc, ds)
        d = out["diagnostic"]
        assert out["status"] == "router_timeout" and (d["outcome"], d["route"]) == (
            "router_timeout",
            "model",
        )
        assert (
            d["code"] in {"timeout", "worker_timeout"} and d["pack"]["pack_id"] == "ax01-test-pack"
        )
    finally:
        svc.close()
    svc = make_service(tmp_path / "c", "crash")
    try:
        ds = load(svc)["dataset_id"]
        svc.dispatch("ax01_load", {})
        out = propose(svc, ds)
        d = out["diagnostic"]
        assert out["status"] == "router_error" and (d["outcome"], d["code"]) == (
            "router_error",
            "worker_crashed",
        )
        assert (
            d["pack"]["pack_id"] == "ax01-test-pack"
        )  # the pack as it was when the request was made
    finally:
        svc.close()
    svc = make_service(tmp_path / "u")
    try:
        ds = load(svc)["dataset_id"]
        svc.dispatch("ax01_load", {})

        def not_ready(*_a: Any, **_k: Any) -> dict[str, Any]:
            raise PackError("not_ready", "the model is not loaded")

        svc.ax01.generate = not_ready  # type: ignore[method-assign]
        out = propose(svc, ds)
        d = out["diagnostic"]
        assert out["status"] == "router_unavailable" and (d["outcome"], d["code"]) == (
            "router_unavailable",
            "not_ready",
        )
    finally:
        svc.close()


@posix_only
def test_output_larger_than_the_worker_cap_is_router_error_with_its_own_code(
    tmp_path: Path,
) -> None:
    svc = make_service(tmp_path)
    try:
        ds = load(svc)["dataset_id"]
        svc.dispatch("ax01_load", {})

        def too_large(*_a: Any, **_k: Any) -> dict[str, Any]:
            return {"status": "output_too_large", "raw_output": None}

        svc.ax01.generate = too_large  # type: ignore[method-assign]
        d = propose(svc, ds)["diagnostic"]
        assert (d["outcome"], d["code"]) == ("router_error", "output_too_large")
        assert "longer than" in d["message"]["en"] and d["message"]["tr"]
    finally:
        svc.close()


@posix_only
def test_cancel_is_labelled_cancelled_and_a_bypassed_late_answer_is_stale(tmp_path: Path) -> None:
    svc = make_service(tmp_path, "hang")
    try:
        ds = load(svc)["dataset_id"]
        svc.dispatch("ax01_load", {})
        box: dict[str, Any] = {}
        t = threading.Thread(target=lambda: box.update(propose(svc, ds)))
        t.start()
        time.sleep(0.4)
        assert svc.dispatch("ax01_cancel", {}) == {"cancelled": True}
        t.join(10)
        d = box["diagnostic"]
        assert box["status"] == "cancelled" and (d["outcome"], d["code"], d["route"]) == (
            "cancelled",
            None,
            "model",
        )
    finally:
        svc.close()
    probe = Service(data_dir=tmp_path / "p")
    answer = rules_answer(probe, load(probe)["dataset_id"])
    svc = make_service(tmp_path / "s", "slow", FAKE_AX01_ANSWER=answer, FAKE_AX01_DELAY="1.0")
    try:
        ds = load(svc)["dataset_id"]
        svc.dispatch("ax01_load", {})
        box2: dict[str, Any] = {}
        t2 = threading.Thread(target=lambda: box2.update(propose(svc, ds)))
        t2.start()
        time.sleep(0.4)
        svc._guard.set_dataset(svc._datasets[ds].dataset)  # noqa: SLF001  (no service-level cancel)
        t2.join(10)
        d = box2["diagnostic"]
        assert box2["status"] == "stale_response" and (d["outcome"], d["route"]) == (
            "stale_response",
            "model",
        )
        assert d["code"] == "request_stale" and d["message"]["en"] and d["message"]["tr"]
    finally:
        svc.close()


def test_rules_and_manual_routes_are_labelled_without_a_pack(tmp_path: Path) -> None:
    svc = Service(data_dir=tmp_path / "d")
    ds = load(svc)["dataset_id"]
    rules = svc.dispatch("propose_rules", {"dataset_id": ds, "request": PLAN_ASK})
    d = rules["diagnostic"]
    assert (d["route"], d["route_version"], d["pack"]) == ("rules", RULES_VERSION, None)
    assert rules["router"] == {
        "name": "rules",
        "version": RULES_VERSION,
    }  # existing field unchanged
    svc.dispatch("cancel_preview", {"dataset_id": ds, "token": rules["confirmation"]["token"]})
    clarify = svc.dispatch("propose_rules", {"dataset_id": ds, "request": "Describe the data"})
    assert (
        clarify["diagnostic"]["route"] == "rules"
        and clarify["diagnostic"]["outcome"] == clarify["status"]
    )
    manual = svc.dispatch("propose_plan", {"dataset_id": ds, "plan": PEARSON})
    d = manual["diagnostic"]
    assert (d["route"], d["outcome"], d["pack"]) == ("manual", "awaiting_confirmation", None)
    bad = svc.dispatch(
        "propose_plan", {"dataset_id": ds, "plan": {**PEARSON, "x": "no_such_column"}}
    )
    d = bad["diagnostic"]
    assert (d["route"], d["outcome"], d["code"]) == ("manual", "binding_rejected", "unknown_column")
    edited = svc.dispatch(
        "edit_plan", {"dataset_id": ds, "token": manual["confirmation"]["token"], "plan": PEARSON}
    )
    assert edited["diagnostic"]["route"] == "manual"


def test_a_route_is_never_claimed_when_none_was_used(tmp_path: Path) -> None:
    svc = Service(data_dir=tmp_path / "d")
    ds = load(svc)["dataset_id"]
    # the manual path never shows a model route or a pack, whatever the status
    for plan in (PEARSON, {**PEARSON, "x": "no_such_column"}):
        d = svc.dispatch("propose_plan", {"dataset_id": ds, "plan": plan})["diagnostic"]
        assert d["route"] == "manual" and d["pack"] is None and d["route_version"] is None


def test_legacy_reply_fields_are_unchanged_and_the_diagnostic_is_additive(tmp_path: Path) -> None:
    svc = Service(data_dir=tmp_path / "d")
    ds = load(svc)["dataset_id"]
    out = svc.dispatch("propose_plan", {"dataset_id": ds, "plan": PEARSON})
    assert set(out) == {"status", "code", "reason", "details", "confirmation", "diagnostic"}
    view = out["confirmation"]
    result = run(svc, ds, view)  # the diagnostic does not touch execution, hashes or the result
    assert result["source"] == "manual" and "diagnostic" not in result
    direct = Service(data_dir=tmp_path / "e")
    ds2 = load(direct)["dataset_id"]
    again = run(direct, ds2, preview(direct, ds2))
    assert again["result_sha256"] == result["result_sha256"]


# =========================================================================== C. Insights path (FAKE worker)


def make_insight_service(tmp_path: Path, mode: str = "ok", **env: str) -> Service:
    return make_service(tmp_path, mode, **env)


def analysed(svc: Service) -> str:
    ds = load(svc)["dataset_id"]
    return run(svc, ds, preview(svc, ds))["analysis_id"]


def ask(svc: Service, aid: str, op: str = "insight_generate", **extra: Any) -> dict[str, Any]:
    return svc.dispatch(op, {"analysis_id": aid, "language": "en", **extra})


INSIGHT_CASES = [
    pytest.param("not json at all", "invalid_json", id="invalid_json"),
    pytest.param(
        json.dumps({"version": ICAND, "highlights": [], "hypotheses": [], "next": [], "note": "x"}),
        "invalid_shape",
        id="invalid_shape_extra_key",
    ),  # fmt: skip
    pytest.param(
        json.dumps({"version": "axiom.candidate/1", "action": "REJECT", "reason": "out_of_scope"}),
        "invalid_shape",
        id="invalid_shape_planner_answer",
    ),  # fmt: skip
    pytest.param(
        json.dumps({"version": ICAND, "highlights": ["e999"], "hypotheses": [], "next": []}),
        "unknown_id",
        id="unknown_id",
    ),  # fmt: skip
    pytest.param(
        json.dumps(
            {
                "version": ICAND,
                "highlights": [],
                "hypotheses": ["h.reverse", "h.reverse"],
                "next": [],
            }
        ),
        "duplicate_id",
        id="duplicate_id",
    ),  # fmt: skip
    pytest.param(
        json.dumps({"version": ICAND, "highlights": "e1", "hypotheses": [], "next": []}),
        "invalid_list",
        id="invalid_list_not_a_list",
    ),  # fmt: skip
    pytest.param(
        json.dumps(
            {"version": ICAND, "highlights": [], "hypotheses": ["h.reverse"] * 6, "next": []}
        ),
        "invalid_list",
        id="invalid_list_too_long",
    ),  # fmt: skip
]


@posix_only
@pytest.mark.parametrize(("answer", "code"), INSIGHT_CASES)
def test_every_insight_validation_code_is_reported_and_the_document_is_unchanged(
    tmp_path: Path, answer: str, code: str
) -> None:
    svc = make_insight_service(tmp_path, FAKE_AX01_INSIGHT_ANSWER=answer)
    try:
        aid = analysed(svc)
        svc.dispatch("ax01_load", {})
        baseline = ask(svc, aid, "insight_get")["insight"]
        out = ask(svc, aid)
        d = out["diagnostic"]
        assert (
            out["status"] == "fallback" and out["error"] == code
        )  # the existing field is unchanged
        assert (d["kind"], d["outcome"], d["code"], d["route"]) == (
            "insight",
            "validation_failed",
            code,
            "model",
        )
        assert d["pack"] == {"pack_id": "ax01-test-pack", "pack_version": "0.0.1"}
        assert d["message"]["en"] and d["message"]["tr"] and "deterministic" in d["message"]["en"]
        skip = ("fallback", "notices", "identity")
        assert {k: v for k, v in out["insight"].items() if k not in skip} == {
            k: v for k, v in baseline.items() if k not in skip
        }  # the interpretation itself is exactly the deterministic one
        assert "diagnostic" not in out["insight"]
    finally:
        svc.close()


@posix_only
def test_a_valid_selection_reports_ok_with_the_model_route_and_pack(tmp_path: Path) -> None:
    svc = make_insight_service(tmp_path, FAKE_AX01_INSIGHT_ANSWER=GOOD_SELECTION)
    try:
        aid = analysed(svc)
        svc.dispatch("ax01_load", {})
        out = ask(svc, aid)
        d = out["diagnostic"]
        assert out["status"] == "ok" and out["insight"]["source"] == "ax01"
        assert (d["outcome"], d["code"], d["route"]) == ("ok", None, "model")
        assert d["pack"]["pack_id"] == out["insight"]["model"]["pack_id"] == "ax01-test-pack"
        assert d["pack"]["pack_version"] == out["insight"]["model"]["pack_version"]
        assert set(d["pack"]) == {"pack_id", "pack_version"}  # no adapter hash, no revision
    finally:
        svc.close()


@posix_only
def test_insight_timeout_crash_unavailable_busy_and_cancel_are_distinct_outcomes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(insights_service, "INSIGHT_TIMEOUT_S", 1.0)
    svc = make_insight_service(tmp_path / "t", "hang")
    try:
        aid = analysed(svc)
        svc.dispatch("ax01_load", {})
        d = ask(svc, aid)["diagnostic"]
        assert (d["outcome"], d["route"]) == ("timeout", "model") and d["code"] in {
            "timeout",
            "worker_timeout",
        }
    finally:
        svc.close()
    svc = make_insight_service(tmp_path / "c", "crash")
    try:
        aid = analysed(svc)
        svc.dispatch("ax01_load", {})
        d = ask(svc, aid)["diagnostic"]
        assert (d["outcome"], d["code"], d["route"]) == ("model_error", "worker_crashed", "model")
        assert d["pack"]["pack_id"] == "ax01-test-pack"
    finally:
        svc.close()
    svc = make_insight_service(tmp_path / "u")  # installed, never loaded: the model was not asked
    try:
        aid = analysed(svc)
        out = ask(svc, aid)
        d = out["diagnostic"]
        assert out["status"] == "fallback" and (d["outcome"], d["code"]) == (
            "model_unavailable",
            "installed",
        )
        assert (
            d["route"] is None and d["pack"] is None
        )  # no route is claimed when no model was asked
    finally:
        svc.close()
    svc = Service(data_dir=tmp_path / "n")  # no pack at all
    try:
        aid = analysed(svc)
        d = ask(svc, aid)["diagnostic"]
        assert d["outcome"] == "model_unavailable" and d["route"] is None and d["pack"] is None
    finally:
        svc.close()


@posix_only
def test_insight_cancel_and_busy_report_their_outcome(tmp_path: Path) -> None:
    svc = make_insight_service(
        tmp_path, "slow", FAKE_AX01_DELAY="5", FAKE_AX01_INSIGHT_ANSWER=GOOD_SELECTION
    )
    try:
        aid = analysed(svc)
        svc.dispatch("ax01_load", {})
        box: dict[str, Any] = {}
        thread = threading.Thread(target=lambda: box.update(ask(svc, aid)))
        thread.start()
        for _ in range(100):
            if svc.insights.active and svc.ax01.state == "busy":
                break
            time.sleep(0.02)
        busy = ask(svc, aid)["diagnostic"]  # a second insight request while the first is in flight
        assert (busy["outcome"], busy["code"], busy["route"]) == (
            "model_busy",
            "insight_in_progress",
            None,
        )
        assert svc.dispatch("insight_cancel", {}) == {"cancelled": True}
        thread.join(10)
        d = box["diagnostic"]
        assert box["status"] == "cancelled" and (d["outcome"], d["code"], d["route"]) == (
            "cancelled",
            None,
            "model",
        )
    finally:
        svc.close()


@posix_only
def test_insight_request_while_a_planner_request_is_running_is_model_busy(tmp_path: Path) -> None:
    probe = Service(data_dir=tmp_path / "p")
    answer = rules_answer(probe, load(probe)["dataset_id"])
    svc = make_service(tmp_path, "slow", FAKE_AX01_DELAY="3", FAKE_AX01_ANSWER=answer)
    try:
        ds = load(svc)["dataset_id"]
        aid = run(svc, ds, preview(svc, ds))["analysis_id"]
        svc.dispatch("ax01_load", {})
        thread = threading.Thread(target=lambda: propose(svc, ds))
        thread.start()
        for _ in range(100):
            if svc.ax01.state == "busy":
                break
            time.sleep(0.02)
        out = ask(svc, aid)
        d = out["diagnostic"]
        assert out["status"] == "fallback" and (d["outcome"], d["code"]) == (
            "model_busy",
            "not_ready",
        )
        svc.cancel_ax01_request()
        thread.join(10)
    finally:
        svc.close()


@posix_only
def test_insight_get_is_deterministic_and_has_no_diagnostic(tmp_path: Path) -> None:
    svc = Service(data_dir=tmp_path / "d")
    aid = analysed(svc)
    out = ask(svc, aid, "insight_get")
    assert "diagnostic" not in out and out["insight"]["source"] == "deterministic"


# =========================================================================== D. privacy and bounded counts


@posix_only
def test_no_request_model_output_path_column_hash_or_token_appears_in_any_diagnostic(
    tmp_path: Path,
) -> None:
    secret_answer = f"{MARKER_OUTPUT} " + _cand(action="PLAN", operation="inspect", columns=["c99"])
    svc = make_service(
        tmp_path, FAKE_AX01_ANSWER=secret_answer, FAKE_AX01_INSIGHT_ANSWER=secret_answer
    )
    try:
        info = load(svc)
        ds = info["dataset_id"]
        aid = run(svc, ds, preview(svc, ds))["analysis_id"]
        svc.dispatch("ax01_load", {})
        planner = propose(svc, ds, f"{PLAN_ASK} {MARKER_REQUEST}")
        insight = ask(svc, aid)
        rules = svc.dispatch(
            "propose_rules", {"dataset_id": ds, "request": f"{MARKER_REQUEST} cluster"}
        )
        records = [planner["diagnostic"], insight["diagnostic"], rules["diagnostic"]]
        blob = json.dumps(records, ensure_ascii=False) + json.dumps(svc.diagnostics.snapshot())
        forbidden = [
            MARKER_REQUEST, MARKER_OUTPUT, str(EXAMPLE), EXAMPLE.name, str(tmp_path), "synthetic_regions",
            "education_years", "gdp_per_capita", "macro_region", "region_id", "R001",
            info["raw_sha256"], info["dataset_sha256"], info["schema_sha256"],
            planner["router"]["adapter_sha256"] or "no-adapter", ds, aid, "token", "digest",
        ]  # fmt: skip
        for item in forbidden:
            assert item not in blob, item
        assert re.search(r"[0-9a-f]{40,}", blob) is None  # no hash of any kind
        assert (
            planner["status"] == "invalid_json"
        )  # the marker precedes the JSON, so it is not an object
        assert records[0]["code"] == "invalid_json" and records[1]["code"] == "invalid_json"
    finally:
        svc.close()


@posix_only
def test_nothing_is_written_to_disk_or_logged_by_default(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    caplog.set_level("DEBUG")
    svc = make_service(tmp_path, FAKE_AX01_ANSWER="not json " + MARKER_OUTPUT)
    try:
        ds = load(svc)["dataset_id"]
        svc.dispatch("ax01_load", {})
        before = {p: p.stat().st_mtime_ns for p in (tmp_path / "data").rglob("*") if p.is_file()}
        out = propose(svc, ds, f"{PLAN_ASK} {MARKER_REQUEST}")
        assert out["diagnostic"]["code"] == "invalid_json"
        after = {p: p.stat().st_mtime_ns for p in (tmp_path / "data").rglob("*") if p.is_file()}
        assert after == before  # the diagnostic and its counts created or changed no file
        for path in (tmp_path / "data").rglob("*"):
            if path.is_file():
                text = path.read_bytes()
                assert b"axiom.diagnostic" not in text and MARKER_REQUEST.encode() not in text
        captured = capsys.readouterr()
        assert "axiom.diagnostic" not in captured.out + captured.err + caplog.text
    finally:
        svc.close()


def test_counts_hold_only_closed_identifiers_and_integers(tmp_path: Path) -> None:
    counts = dg.DiagnosticCounts()
    d = dg.planner_diagnostic("semantic_invalid", code="wrong_column_kind", route="model")
    for _ in range(3):
        counts.record(d)
    counts.record(dg.insight_diagnostic("model_unavailable", code="installed", route=None))
    snap = counts.snapshot()
    assert snap["overflow"] == 0 and snap["counts"] == [
        {
            "kind": "insight",
            "route": "none",
            "outcome": "model_unavailable",
            "code": "installed",
            "count": 1,
        },
        {
            "kind": "planner",
            "route": "model",
            "outcome": "semantic_invalid",
            "code": "wrong_column_kind",
            "count": 3,
        },
    ]
    counts.clear()
    assert counts.snapshot()["counts"] == []


def test_the_counts_are_bounded_and_thread_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dg.DiagnosticCounts, "MAX_KEYS", 3)
    counts = dg.DiagnosticCounts()
    codes = sorted(dg.PLANNER_CODES["invalid_json"])[:6]
    threads = [
        threading.Thread(
            target=lambda c=c: [
                counts.record(dg.planner_diagnostic("invalid_json", code=c, route="model"))
                for _ in range(50)
            ]
        )
        for c in codes
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    snap = counts.snapshot()
    assert (
        len(snap["counts"]) == 3
        and sum(r["count"] for r in snap["counts"]) + snap["overflow"] == 300
    )
    assert snap["overflow"] == 150  # six keys, three kept: the rest are counted, not stored
    # a known key keeps counting after the bound is reached
    kept = snap["counts"][0]
    counts.record(dg.planner_diagnostic("invalid_json", code=kept["code"], route="model"))
    assert counts.snapshot()["counts"][0]["count"] == kept["count"] + 1


@posix_only
def test_counts_reset_with_the_process_and_are_not_part_of_the_protocol(tmp_path: Path) -> None:
    svc = Service(data_dir=tmp_path / "d")
    ds = load(svc)["dataset_id"]
    svc.dispatch("propose_plan", {"dataset_id": ds, "plan": PEARSON})
    assert svc.diagnostics.snapshot()["counts"]
    assert (
        Service(data_dir=tmp_path / "d").diagnostics.snapshot()["counts"] == []
    )  # a new process starts empty
    assert not any(
        "diagnostic" in name for name in svc.operations
    )  # no export op: deferred (see the T1 report)


def test_worker_and_pack_errors_with_unexpected_codes_degrade_to_unspecified() -> None:
    exc = WorkerError("some_future_code", "x")
    d = dg.planner_diagnostic("router_error", code=exc.code, route="model")
    assert d["code"] == "unspecified" and d["message"]["en"] and d["message"]["tr"]


# =========================================================================== E. review revision (Issue #31, PR #37)


def test_the_provider_state_vocabulary_matches_the_provider() -> None:
    from axiom_studio.ax01.provider import STATES

    assert set(dg._PROVIDER_STATES) == set(STATES)  # noqa: SLF001
    for state in set(STATES) - {"ready", "busy"}:  # every state in which the model cannot be asked
        assert state in dg.INSIGHT_CODES["model_unavailable"], state
    assert {"insight_unsupported", "invalid_purpose"} <= dg.INSIGHT_CODES["model_unavailable"]
    assert "busy" in dg.INSIGHT_CODES["model_busy"]
    for state in ("installing", "verifying", "unloading"):  # the states the first version omitted
        assert dg.insight_diagnostic("model_unavailable", code=state, route=None)["code"] == state
    assert (
        dg.insight_diagnostic("model_unavailable", code="rebooting", route=None)["code"]
        == "unspecified"
    )


def test_unavailable_wording_is_neutral_and_never_says_not_loaded_unless_that_is_the_state() -> (
    None
):
    generic = dg.insight_diagnostic("model_unavailable", code=None, route=None)["message"]
    assert "not loaded" not in generic["en"].lower() and "yüklü değil" not in generic["tr"].lower()
    for state in sorted(set(dg._PROVIDER_STATES) - {"ready", "busy"}):  # noqa: SLF001
        message = dg.insight_diagnostic("model_unavailable", code=state, route=None)["message"]
        assert message["en"] != generic["en"] and message["tr"] != generic["tr"], (
            state
        )  # specific, not generic
        assert message["en"].strip() and message["tr"].strip()
        if state != "installed":
            assert "not loaded" not in message["en"].lower(), state
            assert "yüklü değil" not in message["tr"].lower(), state
    unsupported = dg.insight_diagnostic(
        "model_unavailable", code="insight_unsupported", route="model"
    )["message"]
    assert "Insights" in unsupported["en"] and "not loaded" not in unsupported["en"].lower()
    assert "İçgörü" in unsupported["tr"] and "yüklü değil" not in unsupported["tr"].lower()
    for outcome in dg.INSIGHT_CODES:
        for code in [None, *sorted(dg.INSIGHT_CODES[outcome])]:
            text = dg.insight_diagnostic(outcome, code=code, route=None)["message"]
            if (
                outcome != "ok"
            ):  # a diagnostic never claims inference or an executed analysis on a failure
                assert (
                    "selected and ordered" not in text["en"] and "seçip sıraladı" not in text["tr"]
                )


@posix_only
@pytest.mark.parametrize(
    "state",
    [
        "unsupported",
        "not_installed",
        "installed",
        "installing",
        "verifying",
        "loading",
        "unloading",
        "error",
    ],
)
def test_every_provider_state_that_blocks_a_request_is_reported_truthfully(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    svc = make_service(tmp_path)
    try:
        aid = analysed(svc)
        monkeypatch.setattr(type(svc.ax01), "state", property(lambda _self: state))
        before = ask(svc, aid, "insight_get")["insight"]
        out = ask(svc, aid)
        d = out["diagnostic"]
        assert out["status"] == "fallback" and out["insight"]["source"] == "deterministic"
        assert (
            out["insight"]["fallback"] == "model_unavailable"
        )  # the existing fields are unchanged
        assert (d["outcome"], d["code"], d["route"], d["pack"]) == (
            "model_unavailable",
            state,
            None,
            None,
        )
        assert (
            d["message"]["en"]
            == dg.insight_diagnostic("model_unavailable", code=state, route=None)["message"]["en"]
        )
        skip = ("fallback", "notices", "identity")
        assert {k: v for k, v in out["insight"].items() if k not in skip} == {
            k: v for k, v in before.items() if k not in skip
        }
        assert svc.ax01.requests_made == 0  # the worker was never asked
    finally:
        svc.close()


@posix_only
def test_a_loaded_pack_without_the_insights_contract_is_not_reported_as_not_loaded(
    tmp_path: Path,
) -> None:
    reg, pack = make_registry_and_pack(tmp_path)
    reg["packs"][0].pop("insight")  # this pack has no Insights contract
    provider = Ax01Provider(
        tmp_path / "data", registry=reg, client_factory=fake_factory("ok"), sampler=no_sample,
        platform_ok=lambda: True, monitor_interval=0.05,
    )  # fmt: skip
    provider.install(pack)
    svc = Service(data_dir=tmp_path / "data", ax01=provider)
    try:
        aid = analysed(svc)
        svc.dispatch("ax01_load", {})
        assert svc.ax01.state == "ready"
        out = ask(svc, aid)
        d = out["diagnostic"]
        assert out["status"] == "fallback" and out["insight"]["fallback"] == "model_unavailable"
        assert out["error"] == "insight_unsupported"  # the existing field is unchanged
        assert (d["outcome"], d["code"]) == ("model_unavailable", "insight_unsupported")
        assert d["pack"] == {"pack_id": "ax01-test-pack", "pack_version": "0.0.1"}
        assert "Insights" in d["message"]["en"] and "not loaded" not in d["message"]["en"].lower()
        assert "yüklü değil" not in d["message"]["tr"].lower()
        assert (
            svc.ax01.state == "ready" and svc.ax01.requests_made == 0
        )  # nothing was sent to the worker
        assert svc.dispatch("ax01_status", {})["state"] == "ready"
    finally:
        svc.close()


@pytest.mark.parametrize(
    "bad",
    [
        "ax01-test-pack\n",
        "ax01-test-pack \n",
        " ax01-test-pack",
        "ax01 test",
        "ax01/test",
        "ax01\ttest",
        "-ax01",
        "",
        "a" * 65,
        "ax01-pakı",  # a non-ASCII letter
        "１２",  # full-width digits
        "ax01\x00",
    ],
)
def test_pack_identifiers_must_match_completely_and_never_pass_with_trailing_text(bad: str) -> None:
    assert (
        dg.planner_diagnostic(
            "cancelled", route="model", pack={"pack_id": bad, "pack_version": "0.0.1"}
        )["pack"]
        is None
    )
    assert (
        dg.planner_diagnostic(
            "cancelled", route="model", pack={"pack_id": "ax01-test-pack", "pack_version": bad}
        )["pack"]
        is None
    )


@pytest.mark.parametrize(
    "bad",
    [
        RULES_VERSION + "\n",
        " " + RULES_VERSION,
        RULES_VERSION + " ",
        "axiom rules/0.1",
        "axiom.rules\\0.1",
        "",
        "x" * 65,
        "axiom.rules/0.1;",
        "axiom.rules/0.١",
    ],
)
def test_the_rules_version_must_match_completely(bad: str) -> None:
    d = dg.planner_diagnostic(
        "clarify", reason="missing_cluster_count", route="rules", route_version=bad
    )
    assert d["route_version"] is None and d["route"] == "rules"


def test_valid_registry_identifiers_and_the_current_rules_version_still_pass() -> None:
    registry = json.loads(
        (SRC / "axiom_studio" / "ax01" / "registry.json").read_text(encoding="utf-8")
    )
    assert registry["packs"]
    for entry in registry["packs"]:
        pack = {"pack_id": entry["pack_id"], "pack_version": entry["pack_version"]}
        assert dg.planner_diagnostic("cancelled", route="model", pack=pack)["pack"] == pack
    for pack_id, version in (
        ("ax01-test-pack", "0.0.1"),
        ("A", "1"),
        ("a.b_c-d", "10.20.30"),
        ("a" * 64, "9" * 64),
    ):
        pack = {"pack_id": pack_id, "pack_version": version}
        assert dg.planner_diagnostic("cancelled", route="model", pack=pack)["pack"] == pack
    d = dg.planner_diagnostic(
        "clarify", reason="missing_cluster_count", route="rules", route_version=RULES_VERSION
    )
    assert d["route_version"] == RULES_VERSION


def test_the_ticket_status_text_matches_the_open_tickets() -> None:
    path = ROOT / "docs" / "research" / "intelligence-001" / "TICKETS_AND_DEPENDENCIES.md"
    text = path.read_text(encoding="utf-8")
    head = text.split("## 1. Priority and dependency table")[0]
    assert head.startswith("# INT-001A proposed tickets")
    assert (
        "Historical status" in head and "Current status" in head
    )  # proposal text kept apart from status
    for needle in (
        "Issue #32",
        "Issue #33",
        "Issue #34",
        "Issue #35",
        "start gate",
        "not separately authorized",
    ):
        assert needle in head, needle
    assert (
        "T5 | none | **not separately authorized**" in head
        and "T7 | none | **not separately authorized**" in head
    )
    assert "T2 to T7 are *not* open" not in text and "Status: **proposal. No ticket" not in text
    assert "No work on any of them has started" in (
        ROOT / "docs" / "evidence" / "int-001b" / "GOVERNANCE_STATUS.md"
    ).read_text(encoding="utf-8")
