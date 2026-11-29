"""Insights through the Studio service (STUDIO-004), with the labelled FAKE worker only.

No real model is ever invoked here. The fake returns canned text so the contract (separate prompt, id selection,
validation, fallback, cancel, priority) is tested; nothing in this file measures model quality.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from _ax01_helpers import fake_factory, make_registry_and_pack, no_sample, posix_only
from axiom_router.prompt import SYSTEM_INSTRUCTION as PLANNER_PROMPT
from axiom_studio import insights_service
from axiom_studio.ax01.client import WorkerError
from axiom_studio.ax01.provider import Ax01Provider
from axiom_studio.service import Service, ServiceError
from test_studio_ax01_service import PLAN_ASK, rules_answer
from test_studio_service import PEARSON, load, preview, run

pytestmark = posix_only
CAND = "axiom.insight.candidate/1"
GOOD = json.dumps(
    {
        "version": CAND,
        "highlights": [],
        "hypotheses": ["h.reverse", "h.confounding"],
        "next": ["n.inspect_pair"],
    }
)


def make(tmp_path: Path, mode: str = "ok", **env: str) -> Service:
    reg, pack = make_registry_and_pack(tmp_path)
    provider = Ax01Provider(
        tmp_path / "data", registry=reg, client_factory=fake_factory(mode, **env), sampler=no_sample,
        platform_ok=lambda: True, monitor_interval=0.05,
    )  # fmt: skip
    provider.install(pack)
    return Service(data_dir=tmp_path / "data", ax01=provider)


def analysed(svc: Service, plan: dict[str, Any] | None = None) -> tuple[str, str]:
    ds = load(svc)["dataset_id"]
    out = run(svc, ds, preview(svc, ds, plan or PEARSON))
    return ds, out["analysis_id"]


def ask(
    svc: Service, aid: str, op: str = "insight_generate", lang: str = "en", **extra: Any
) -> dict[str, Any]:
    return svc.dispatch(op, {"analysis_id": aid, "language": lang, **extra})


@pytest.fixture
def ready(tmp_path: Path):
    svc = make(tmp_path, FAKE_AX01_INSIGHT_ANSWER=GOOD)
    ds, aid = analysed(svc)
    svc.dispatch("ax01_load", {})
    yield svc, ds, aid
    svc.close()


def test_get_is_deterministic_instant_and_needs_no_model(tmp_path: Path) -> None:
    svc = Service(data_dir=tmp_path / "d")
    _, aid = analysed(svc)
    out = ask(svc, aid, "insight_get")
    doc = out["insight"]
    assert (
        out["status"] == "ok"
        and doc["source"] == "deterministic"
        and doc["fallback"] == "not_requested"
    )
    assert doc["identity"]["result_sha256"] == svc._analyses[aid].result.result_sha256  # noqa: SLF001
    assert ask(svc, aid, "insight_get")["insight"] == doc
    assert ask(svc, aid, "insight_get", lang="tr")["insight"]["language"] == "tr"


def test_lanes_and_registration(tmp_path: Path) -> None:
    svc = Service(data_dir=tmp_path / "d")
    assert svc.lane("insight_get") == "light" and svc.lane("insight_cancel") == "light"
    assert svc.lane("insight_generate") == "model"  # never delays the Core or the interface


def test_without_a_loaded_model_generate_falls_back_honestly(tmp_path: Path) -> None:
    svc = make(tmp_path)
    try:
        _, aid = analysed(svc)
        out = ask(svc, aid)
        assert out["status"] == "fallback" and out["insight"]["source"] == "deterministic"
        assert out["insight"]["fallback"] == "model_unavailable"
        assert any("not loaded" in n for n in out["insight"]["notices"])
    finally:
        svc.close()


def test_a_valid_selection_gives_an_ax01_labelled_document_with_provenance(ready) -> None:
    svc, _, aid = ready
    out = ask(
        svc,
        aid,
        context=[
            {"column": "education_years", "tag": "education"},
            {"column": "gdp_per_capita", "tag": "output_per_capita"},
        ],
    )
    doc = out["insight"]
    assert out["status"] == "ok" and doc["source"] == "ax01" and doc["fallback"] is None
    assert [h["id"] for h in doc["hypotheses"]] == ["h.reverse", "h.confounding"]
    assert (
        doc["model"]["pack_id"] == "ax01-test-pack"
        and doc["model"]["prompt"] == "axiom.insight.prompt/1"
    )
    assert any("exploratory" in n for n in doc["notices"])  # honest about the model's status
    cached = ask(
        svc,
        aid,
        "insight_get",
        context=[
            {"column": "education_years", "tag": "education"},
            {"column": "gdp_per_capita", "tag": "output_per_capita"},
        ],
    )
    assert cached["cached"] and cached["insight"]["source"] == "ax01"
    other = ask(
        svc, aid, "insight_get", lang="tr"
    )  # another language is a different request: not served from the cache
    assert other["insight"]["source"] == "deterministic"


@pytest.mark.parametrize(
    "answer",
    [
        "not json",
        '{"version":"axiom.insight.candidate/1","highlights":["e999"],"hypotheses":[],"next":[]}',
        '{"version":"axiom.insight.candidate/1","highlights":[],"hypotheses":[],"next":[],"note":"x causes y"}',
        '{"version":"axiom.candidate/1","action":"REJECT","reason":"out_of_scope"}',  # a planner-shaped answer is not an insight
    ],
)
def test_an_invalid_model_answer_falls_back_to_the_deterministic_document(
    tmp_path: Path, answer: str
) -> None:
    svc = make(tmp_path, FAKE_AX01_INSIGHT_ANSWER=answer)
    try:
        _, aid = analysed(svc)
        svc.dispatch("ax01_load", {})
        out = ask(svc, aid)
        assert (
            out["status"] == "fallback"
            and out["error"]
            and out["insight"]["source"] == "deterministic"
        )
        assert out["insight"]["fallback"] == "validation_failed"
        assert out["insight"]["model"] is None
        base = ask(svc, aid, "insight_get")["insight"]
        skip = ("fallback", "notices", "identity")
        assert {k: v for k, v in out["insight"].items() if k not in skip} == {
            k: v for k, v in base.items() if k not in skip
        }
    finally:
        svc.close()


def test_timeout_and_crash_fall_back_and_the_application_stays_usable(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(insights_service, "INSIGHT_TIMEOUT_S", 1.0)
    svc = make(tmp_path, "hang")
    try:
        _, aid = analysed(svc)
        svc.dispatch("ax01_load", {})
        out = ask(svc, aid)
        assert out["status"] == "fallback" and out["insight"]["fallback"] == "timeout"
    finally:
        svc.close()
    svc = make(tmp_path / "c", "crash")
    try:
        _, aid = analysed(svc)
        svc.dispatch("ax01_load", {})
        out = ask(svc, aid)
        assert out["status"] == "fallback" and out["insight"]["fallback"] == "model_error"
        assert ask(svc, aid, "insight_get")["insight"][
            "findings"
        ]  # the deterministic layer is unaffected
    finally:
        svc.close()


def test_cancel_withdraws_the_request_and_a_late_answer_is_discarded(tmp_path: Path) -> None:
    svc = make(tmp_path, "slow", FAKE_AX01_DELAY="5", FAKE_AX01_INSIGHT_ANSWER=GOOD)
    try:
        _, aid = analysed(svc)
        svc.dispatch("ax01_load", {})
        box: dict[str, Any] = {}
        thread = threading.Thread(target=lambda: box.update(ask(svc, aid)))
        thread.start()
        for _ in range(100):
            if svc.insights.active:
                break
            time.sleep(0.02)
        assert svc.dispatch("insight_cancel", {}) == {"cancelled": True}
        thread.join(10)
        assert box["status"] == "cancelled" and box["insight"]["source"] == "deterministic"
        assert box["insight"]["fallback"] == "cancelled"
        assert (
            ask(svc, aid, "insight_get")["cached"] is False
        )  # nothing from the cancelled request was kept
        assert svc.dispatch("insight_cancel", {}) == {"cancelled": False}
    finally:
        svc.close()


def test_a_planner_request_preempts_a_running_insight_request(tmp_path: Path) -> None:
    svc = make(tmp_path, "slow", FAKE_AX01_DELAY="5", FAKE_AX01_INSIGHT_ANSWER=GOOD)
    try:
        _, aid = analysed(svc)
        svc.dispatch("ax01_load", {})
        box: dict[str, Any] = {}
        thread = threading.Thread(target=lambda: box.update(ask(svc, aid)))
        thread.start()
        for _ in range(100):
            if svc.insights.active:
                break
            time.sleep(0.02)
        svc.preempt("ax01_propose")  # what the dispatcher does before queueing a planner request
        thread.join(10)
        assert box["status"] == "cancelled"
        svc.preempt("insight_generate")  # only a planner request preempts
    finally:
        svc.close()


def test_a_busy_model_is_reported_not_queued_behind_silently(tmp_path: Path) -> None:
    probe = Service(data_dir=tmp_path / "p")
    answer = rules_answer(probe, load(probe)["dataset_id"])
    svc = make(tmp_path, "slow", FAKE_AX01_DELAY="3", FAKE_AX01_ANSWER=answer)
    try:
        ds, aid = analysed(svc)
        svc.dispatch("ax01_load", {})
        thread = threading.Thread(
            target=lambda: svc.dispatch("ax01_propose", {"dataset_id": ds, "request": PLAN_ASK})
        )
        thread.start()
        for _ in range(100):
            if svc.ax01.state == "busy":
                break
            time.sleep(0.02)
        out = ask(svc, aid)
        assert out["insight"]["fallback"] == "model_busy" and out["status"] == "fallback"
        svc.cancel_ax01_request()
        thread.join(10)
    finally:
        svc.close()


def test_planner_behaviour_is_unchanged_and_the_two_contracts_cannot_be_swapped(ready) -> None:
    svc, ds, aid = ready
    ask(svc, aid)  # an insight request first
    # the worker enforces which system instruction belongs to which purpose
    planner_msgs = [
        {"role": "system", "content": PLANNER_PROMPT},
        {"role": "user", "content": "{}"},
    ]
    with pytest.raises(WorkerError) as err:
        svc.ax01.generate(planner_msgs, purpose="insight")
    assert err.value.details["worker_code"] == "prompt_contract_mismatch"
    from axiom_studio.insights.model import SYSTEM_INSTRUCTION

    with pytest.raises(WorkerError) as err2:
        svc.ax01.generate(
            [{"role": "system", "content": SYSTEM_INSTRUCTION}, {"role": "user", "content": "{}"}]
        )
    assert err2.value.details["worker_code"] == "prompt_contract_mismatch"
    assert svc.ax01.state == "ready"
    from axiom_studio.ax01.manifest import PackError

    with pytest.raises(PackError):
        svc.ax01.generate(planner_msgs, purpose="other")


def test_insights_do_not_change_results_hashes_or_passports(tmp_path: Path) -> None:
    svc = make(tmp_path, FAKE_AX01_INSIGHT_ANSWER=GOOD)
    try:
        ds, aid = analysed(svc)
        svc.dispatch("ax01_load", {})
        before = svc.dispatch("get_analysis", {"analysis_id": aid})
        passport = svc.dispatch("create_passport", {"analysis_id": aid})
        ask(svc, aid, "insight_get")
        ask(svc, aid)
        ask(svc, aid, lang="tr")
        after = svc.dispatch("get_analysis", {"analysis_id": aid})
        assert after["result_sha256"] == before["result_sha256"] and after["core"] == before["core"]
        again = svc.dispatch("get_analysis", {"analysis_id": aid})["passport"]
        assert again["passport_sha256"] == passport["passport"]["passport_sha256"]
        assert "insight" not in json.dumps(after["passport"]).lower()
    finally:
        svc.close()


def test_results_opened_from_disk_are_interpretable_too(tmp_path: Path) -> None:
    svc = Service(data_dir=tmp_path / "d")
    _, aid = analysed(svc)
    sha = svc._analyses[aid].result.result_sha256  # noqa: SLF001
    fresh = Service(data_dir=tmp_path / "d")
    reopened = fresh.dispatch("open_saved", {"result_sha256": sha})
    assert reopened["provenance"] == "saved_file"
    out = ask(fresh, reopened["analysis_id"], "insight_get", lang="tr")
    assert out["insight"]["language"] == "tr" and out["insight"]["identity"]["result_sha256"] == sha
    assert out["insight"]["findings"]


def test_bad_requests_are_refused_with_stable_codes(tmp_path: Path) -> None:
    svc = Service(data_dir=tmp_path / "d")
    _, aid = analysed(svc)
    for params, code in (
        ({"analysis_id": "nope", "language": "en"}, "unknown_analysis"),
        ({"analysis_id": aid, "language": "de"}, "invalid_language"),
        (
            {"analysis_id": aid, "language": "en", "context": [{"column": "zzz", "tag": "income"}]},
            "invalid_context",
        ),
        (
            {
                "analysis_id": aid,
                "language": "en",
                "context": [{"column": "education_years", "tag": "bogus"}],
            },
            "invalid_context",
        ),
        ({"analysis_id": aid, "language": "en", "extra": 1}, "invalid_params"),
        ({"analysis_id": aid}, "invalid_params"),
        ({"analysis_id": "../x", "language": "en"}, "invalid_params"),
    ):
        with pytest.raises(ServiceError) as err:
            svc.dispatch("insight_get", params)
        assert err.value.code == code, params
    with pytest.raises(ServiceError):
        svc.dispatch("insight_cancel", {"x": 1})


def test_insight_settings_default_persist_and_validate(tmp_path: Path) -> None:
    svc = Service(data_dir=tmp_path / "d")
    s = svc.dispatch("get_settings", {})["settings"]
    assert (
        s["insights_enabled"] is True and s["insights_auto_model"] is False
    )  # no automatic model use by default
    svc.dispatch(
        "set_settings", {"patch": {"insights_enabled": False, "insights_auto_model": True}}
    )
    again = Service(data_dir=tmp_path / "d").dispatch("get_settings", {})["settings"]
    assert again["insights_enabled"] is False and again["insights_auto_model"] is True
    with pytest.raises(Exception):  # noqa: B017,PT011
        svc.dispatch("set_settings", {"patch": {"insights_enabled": "yes"}})


def test_the_real_worker_enforces_the_purpose_specific_prompt_hash() -> None:
    """The real worker module is exercised in a child process (it disables sockets on import); no model is loaded."""
    import subprocess
    import sys

    script = r"""
import hashlib, json, sys
sys.path.insert(0, "src")
from axiom_router.prompt import SYSTEM_INSTRUCTION as P
from axiom_studio.insights.model import SYSTEM_INSTRUCTION as I
from axiom_studio.ax01 import worker
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
seen = []
worker.reply = lambda rid, ok, **b: seen.append(("reply", rid, ok))
worker.fail = lambda rid, code, message="": seen.append(("fail", rid, code))
def session(expect):
    s = worker.Session(); s.model = object(); s.expect = expect
    s._generate = lambda *a, **k: None
    return s
msgs = lambda sysmsg: [{"role": "system", "content": sysmsg}, {"role": "user", "content": "{}"}]
def go(s, sysmsg, **extra):
    seen.clear()
    s.start_generate("r", {"messages": msgs(sysmsg), "max_tokens": 100, "timeout_s": 5, **extra})
    if s.busy.locked(): s.busy.release()
    return seen[0][2] if seen else "started"
both = session({"system_sha256": sha(P), "insight_system_sha256": sha(I), "max_new_tokens": 256})
planner_only = session({"system_sha256": sha(P), "insight_system_sha256": None, "max_new_tokens": 256})
out = {
  "planner_ok": go(both, P),
  "planner_with_insight_prompt": go(both, I),
  "insight_ok": go(both, I, purpose="insight"),
  "insight_with_planner_prompt": go(both, P, purpose="insight"),
  "unknown_purpose": go(both, I, purpose="other"),
  "no_insight_contract": go(planner_only, I, purpose="insight"),
}
print(json.dumps(out))
"""
    done = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=Path(__file__).parents[1],
        check=True,
    )
    got = json.loads(done.stdout.strip().splitlines()[-1])
    assert got == {
        "planner_ok": "started",
        "planner_with_insight_prompt": "prompt_contract_mismatch",
        "insight_ok": "started",
        "insight_with_planner_prompt": "prompt_contract_mismatch",
        "unknown_purpose": "invalid_params",
        "no_insight_contract": "invalid_params",
    }
