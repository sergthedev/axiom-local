"""AX-01 through the Studio service and the real Guard, with the FAKE worker (STUDIO-002).

The fake worker returns canned text; everything else (request context, Guard review, preview,
confirmation, Core execution) is the real code. These are contract tests, not model evaluations.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from _ax01_helpers import fake_factory, make_registry_and_pack, no_sample, posix_only
from axiom_router import GuardError
from axiom_studio.ax01.provider import Ax01Provider
from axiom_studio.service import Service, ServiceError
from test_studio_service import EXAMPLE, PEARSON, PROFILE, load

PLAN_ASK = "pearson correlation of education_years and gdp_per_capita"


pytestmark = posix_only


def make_service(tmp_path: Path, mode: str = "ok", **env: str) -> Service:
    reg, pack = make_registry_and_pack(tmp_path)
    provider = Ax01Provider(
        tmp_path / "data",
        registry=reg,
        client_factory=fake_factory(mode, **env),
        sampler=no_sample,
        platform_ok=lambda: True,
        monitor_interval=0.05,
    )
    provider.install(pack)
    svc = Service(data_dir=tmp_path / "data", ax01=provider)
    return svc


def rules_answer(svc: Service, dataset_id: str) -> str:
    """A valid PLAN candidate for this schema (from the rule baseline) for the fake to return."""
    out = svc.dispatch("propose_rules", {"dataset_id": dataset_id, "request": PLAN_ASK})
    assert out["status"] == "awaiting_confirmation", out
    svc.dispatch(
        "cancel_preview", {"dataset_id": dataset_id, "token": out["confirmation"]["token"]}
    )
    return out["candidate_text"]


@pytest.fixture
def ready(tmp_path: Path):
    """A service with a loaded dataset and a loaded (fake) AX-01 answering with a valid PLAN."""
    probe = Service(data_dir=tmp_path / "p")
    answer = rules_answer(probe, load(probe)["dataset_id"])
    svc = make_service(tmp_path, FAKE_AX01_ANSWER=answer)
    ds = load(svc)["dataset_id"]
    svc.dispatch("ax01_load", {})
    yield svc, ds
    svc.close()


def propose(svc: Service, ds: str, request: str = PLAN_ASK) -> dict[str, Any]:
    return svc.dispatch("ax01_propose", {"dataset_id": ds, "request": request})


def test_the_model_answer_reaches_the_guard_as_a_model_source_preview_and_nothing_runs(
    ready,
) -> None:
    svc, ds = ready
    out = propose(svc, ds)
    assert out["status"] == "awaiting_confirmation"
    assert out["confirmation"]["source"] == "model"  # truthful source, never "rules" or "manual"
    assert out["router"]["name"] == "ax01" and out["router"]["pack_id"] == "ax01-test-pack"
    assert (
        json.loads(out["candidate_text"])["action"] == "PLAN"
    )  # the raw output is shown unchanged
    # no execution happened: only a person's confirmation can run the plan
    assert svc.dispatch("list_recent", {})["items"] == []
    assert not svc._analyses  # noqa: SLF001
    view = out["confirmation"]
    run = svc.dispatch(
        "confirm_run",
        {"dataset_id": ds, "token": view["token"], "digest": view["confirmation_digest"]},
    )  # fixture: a test confirms a fake's plan; a model never grants itself authority
    assert run["source"] == "model"
    with pytest.raises(GuardError):  # a second confirmation of the same preview is refused
        svc.dispatch(
            "confirm_run",
            {"dataset_id": ds, "token": view["token"], "digest": view["confirmation_digest"]},
        )


def test_the_worker_receives_only_the_router_input(tmp_path: Path) -> None:
    svc = make_service(tmp_path, "echo")
    try:
        info = load(svc)
        ds = info["dataset_id"]
        svc.dispatch("ax01_load", {})
        out = propose(svc, ds, "Describe the data")
        sent = json.loads(out["candidate_text"])  # echo mode returns the messages it was sent
        assert [m["role"] for m in sent] == ["system", "user"]
        user = json.loads(sent[1]["content"])
        assert set(user) == {"version", "schema", "request"}
        blob = json.dumps(sent)
        for secret in (
            str(EXAMPLE),
            info["raw_sha256"],
            info["dataset_sha256"],
            info["schema_sha256"],
            "token",
            "digest",
            ds,
            "synthetic_regions.csv",
        ):
            assert secret not in blob, secret
        assert "Describe the data" in blob and "gdp_per_capita" in blob  # schema names are allowed
        assert "NO_ROW_VALUES" not in blob
        first_row_value = svc.dispatch("preview_rows", {"dataset_id": ds, "offset": 0, "limit": 1})
        cells = [str(c) for c in first_row_value["rows"][0]] if "rows" in first_row_value else []
        assert not any(len(c) > 5 and c in blob for c in cells)  # no row values
    finally:
        svc.close()


@pytest.mark.parametrize(
    ("answer", "status"),
    [
        ("this is not json", "invalid_json"),
        ('{"version":"axiom.candidate/1","action":"REJECT","reason":"forecasting"}', "reject"),
        (
            '{"version":"axiom.candidate/1","action":"CLARIFY","reason":"missing_correlation_method"}',
            "clarify",
        ),
        (
            '{"version":"axiom.candidate/1","action":"PLAN","operation":"inspect","columns":["c99"]}',
            "semantic_invalid",
        ),
        ('{"version":"axiom.candidate/1","action":"PLAN","extra":1}', "invalid_candidate"),
    ],
)
def test_every_kind_of_answer_gets_its_own_truthful_status_and_never_a_repair(
    tmp_path: Path, answer: str, status: str
) -> None:
    svc = make_service(tmp_path, FAKE_AX01_ANSWER=answer)
    try:
        ds = load(svc)["dataset_id"]
        svc.dispatch("ax01_load", {})
        out = propose(svc, ds)
        assert out["status"] == status and out["confirmation"] is None
        assert out["candidate_text"] == answer  # shown exactly as received
        assert not svc._analyses  # noqa: SLF001
    finally:
        svc.close()


def test_a_dataset_change_cancels_the_request_and_a_bypassing_late_answer_is_stale(
    tmp_path: Path,
) -> None:
    probe = Service(data_dir=tmp_path / "p")
    answer = rules_answer(probe, load(probe)["dataset_id"])
    svc = make_service(tmp_path, "slow", FAKE_AX01_ANSWER=answer, FAKE_AX01_DELAY="1.0")
    try:
        ds = load(svc)["dataset_id"]
        svc.dispatch("ax01_load", {})
        box: dict[str, Any] = {}
        t = threading.Thread(target=lambda: box.update(propose(svc, ds)))
        t.start()
        time.sleep(0.4)
        svc.dispatch("activate_dataset", {"dataset_id": load(svc)["dataset_id"]})  # another dataset
        t.join(10)
        assert box["status"] == "cancelled"
        assert svc.dispatch("list_recent", {})["items"] == []
        # a late answer for a context whose dataset changed behind the service's back is refused
        ds2 = svc.dispatch("list_datasets", {})["active"]
        guard = svc._guard  # noqa: SLF001
        box2: dict[str, Any] = {}
        t2 = threading.Thread(target=lambda: box2.update(propose(svc, ds2)))
        t2.start()
        time.sleep(0.4)
        guard.set_dataset(svc._datasets[ds2].dataset)  # noqa: SLF001  (no service-level cancel)
        t2.join(10)
        assert box2["status"] == "stale_response" and box2["confirmation"] is None
    finally:
        svc.close()


def test_cancel_is_light_and_withdraws_the_request(tmp_path: Path) -> None:
    svc = make_service(tmp_path, "hang")
    try:
        ds = load(svc)["dataset_id"]
        svc.dispatch("ax01_load", {})
        assert svc.lane("ax01_cancel") == "light" and svc.lane("ax01_status") == "light"
        assert svc.lane("ax01_propose") == "model" and svc.lane("ax01_load") == "model"
        assert svc.lane("load_dataset") == "heavy" and svc.lane("propose_rules") == "light"
        box: dict[str, Any] = {}
        t = threading.Thread(target=lambda: box.update(propose(svc, ds)))
        t.start()
        time.sleep(0.4)
        assert svc.dispatch("ax01_status", {})["state"] == "busy"  # answered while the model works
        assert svc.dispatch("ax01_cancel", {}) == {"cancelled": True}
        t.join(10)
        assert box["status"] == "cancelled" and box["confirmation"] is None
        assert svc.dispatch("ax01_status", {})["state"] == "ready"
        assert svc.dispatch("ax01_cancel", {}) == {"cancelled": False}
    finally:
        svc.close()


def test_a_timeout_is_a_system_status_not_a_reject(tmp_path: Path) -> None:
    svc = make_service(tmp_path, "hang")
    try:
        ds = load(svc)["dataset_id"]
        svc.dispatch("ax01_load", {})
        svc.ax01.request_timeout_s = 0.6
        out = propose(svc, ds)
        assert out["status"] == "router_timeout" and out["confirmation"] is None
        assert svc.dispatch("ax01_status", {})["state"] == "ready"  # no automatic retry or restart
        assert svc.ax01.requests_made == 1
    finally:
        svc.close()


def test_a_crash_is_reported_and_manual_and_rules_keep_working(tmp_path: Path) -> None:
    svc = make_service(tmp_path, "crash")
    try:
        ds = load(svc)["dataset_id"]
        svc.dispatch("ax01_load", {})
        out = propose(svc, ds)
        assert out["status"] == "router_error" and out["code"] == "worker_crashed"
        status = svc.dispatch("ax01_status", {})
        assert status["state"] == "error" and status["error"]["code"] == "worker_crashed"
        with pytest.raises(ServiceError) as err:
            propose(svc, ds)  # no automatic retry or restart
        assert err.value.code == "ax01_not_ready"
        rules = svc.dispatch("propose_rules", {"dataset_id": ds, "request": PLAN_ASK})
        assert (
            rules["status"] == "awaiting_confirmation"
            and rules["confirmation"]["source"] == "rules"
        )
        manual = svc.dispatch("propose_plan", {"dataset_id": ds, "plan": PEARSON})
        assert (
            manual["status"] == "awaiting_confirmation"
            and manual["confirmation"]["source"] == "manual"
        )
    finally:
        svc.close()


def test_when_the_model_is_not_loaded_the_guard_is_not_touched(tmp_path: Path) -> None:
    svc = make_service(tmp_path)
    try:
        ds = load(svc)["dataset_id"]
        preview = svc.dispatch("propose_plan", {"dataset_id": ds, "plan": PEARSON})["confirmation"]
        with pytest.raises(ServiceError) as err:
            propose(svc, ds)
        assert err.value.code == "ax01_not_ready" and err.value.details["state"] == "installed"
        run = svc.dispatch(  # the earlier preview is still valid: no request context was opened
            "confirm_run",
            {"dataset_id": ds, "token": preview["token"], "digest": preview["confirmation_digest"]},
        )
        assert run["source"] == "manual"
    finally:
        svc.close()


def test_status_exposes_identity_and_limits_but_no_local_path(ready) -> None:
    svc, _ = ready
    status = svc.dispatch("ax01_status", {})
    text = json.dumps(status)
    assert "/private/" not in text and "/var/" not in text and "/Users/" not in text
    assert status["pack"]["model"]["revision"] == "0" * 40
    assert status["limits"]["rss_gb"] == 11.0 and status["limits"]["max_new_tokens"] == 256
    assert status["worker"]["network_guard"] is True
    assert svc.dispatch("hello", {})["modes"]["ax01"]["state"] == "ready"


def test_invalid_requests_never_reach_the_model(ready) -> None:
    svc, ds = ready
    for bad in ("", "   ", "x" * 5000):
        with pytest.raises(Exception) as err:  # noqa: B017
            propose(svc, ds, bad)
        assert getattr(err.value, "code", "") in {"empty_request", "request_too_long"}
    assert svc.ax01.requests_made == 0


def test_closing_the_service_ends_the_worker(tmp_path: Path) -> None:
    svc = make_service(tmp_path)
    load(svc)
    svc.dispatch("ax01_load", {})
    pid = svc.ax01._client.pid  # noqa: SLF001
    svc.close()
    import os

    deadline = time.time() + 5
    while time.time() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.05)
    raise AssertionError("worker survived Service.close()")


def test_install_and_unload_operations_round_trip(tmp_path: Path) -> None:
    reg, pack = make_registry_and_pack(tmp_path)
    provider = Ax01Provider(
        tmp_path / "data",
        registry=reg,
        client_factory=fake_factory("ok"),
        sampler=no_sample,
        platform_ok=lambda: True,
    )
    svc = Service(data_dir=tmp_path / "data", ax01=provider)
    try:
        assert svc.dispatch("ax01_status", {})["state"] == "not_installed"
        out = svc.dispatch("ax01_install", {"path": str(pack)})
        assert out["installed"] and out["status"]["state"] == "installed"
        svc.dispatch("ax01_load", {})
        assert svc.dispatch("ax01_status", {})["state"] == "ready"
        with pytest.raises(Exception) as err:  # noqa: B017
            svc.dispatch("ax01_install", {"path": str(pack)})  # not while loaded
        assert err.value.code == "model_loaded"  # type: ignore[attr-defined]
        assert svc.dispatch("ax01_unload", {})["status"]["state"] == "installed"
        assert svc.dispatch("ax01_remove", {})["removed"] is True
        assert svc.dispatch("ax01_status", {})["state"] == "not_installed"
        with pytest.raises(ServiceError):
            svc.dispatch("ax01_install", {"path": str(pack), "extra": 1})
    finally:
        svc.close()


def test_old_saved_passports_and_the_rest_of_the_flow_do_not_depend_on_ax01(tmp_path: Path) -> None:
    svc = Service(data_dir=tmp_path / "d")  # no pack, no worker
    ds = svc.dispatch("load_dataset", {"path": str(EXAMPLE), "profile": PROFILE})["dataset_id"]
    view = svc.dispatch("propose_plan", {"dataset_id": ds, "plan": PEARSON})["confirmation"]
    run = svc.dispatch(
        "confirm_run",
        {"dataset_id": ds, "token": view["token"], "digest": view["confirmation_digest"]},
    )
    assert (
        run["source"] == "manual"
        and svc.dispatch("hello", {})["modes"]["manual"]["state"] == "available"
    )
    svc.close()
