"""Guard preview lifetime consistency in the Studio service (Issue #30).

The Studio keeps a pointer to "the Guard's current preview" for the read-only eligibility
projection. These tests drive the normal service operations with an injected Guard clock and check
that the pointer follows the Guard's own record of the preview: still pending, same active dataset,
unexpired. Authorization (``confirm_run``) is checked alongside every scenario: an executor spy
proves that nothing is dispatched before an explicit, valid confirmation.

Everything runs on synthetic CSV fixtures; no model is loaded.
"""

from __future__ import annotations

import functools
import threading
from pathlib import Path
from typing import Any

import pytest

import axiom_studio.service as service_module
from axiom.engine import execute
from axiom_router import Guard, GuardError
from axiom_studio.service import Service, ServiceError, error_fields

TTL = 900.0
HEADER = ["a", "b", "c", "d", "g"]
ROWS = [
    [1.0, 2.0, 10.0, 5.0, "x"],
    [2.0, 4.1, None, 6.0, "x"],
    [3.0, 5.9, 12.0, 7.5, "y"],
    [4.0, None, 15.0, 8.0, "y"],
    [5.0, 9.8, 11.0, 9.0, "x"],
    [6.0, 12.2, 14.0, 12.5, "y"],
    [7.0, 13.9, 18.0, 11.0, "x"],
    [8.0, 16.1, 17.0, 13.0, "y"],
]
KINDS = {"a": "numeric", "b": "numeric", "c": "numeric", "d": "numeric", "g": "text"}
PLANS: dict[str, dict[str, Any]] = {
    "inspect": {"operation": "inspect", "columns": ["a", "b"]},
    "relate": {"operation": "relate", "x": "a", "y": "b", "method": "pearson"},
    "compare": {"operation": "compare", "group_by": "g", "measure": "a"},
    "cluster": {"operation": "cluster", "features": ["a", "d"], "k": 2},
}
OTHER = {"operation": "relate", "x": "a", "y": "c", "method": "spearman"}


class Env:
    """A service whose Guard has a fake clock and an executor spy."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.now = [1000.0]
        self.executed: list[Any] = []

        def spy(dataset, bound, limits, **kwargs):
            self.executed.append(bound.plan_sha256)
            return execute(dataset, bound, limits, **kwargs)

        # The composed service hands the Guard its own executor (T4's cancellable ``_execute``), which
        # calls ``service_module.execute``; the spy therefore sits on that function instead of replacing
        # the Guard's executor argument, and still sees exactly the calls that reach the Core.
        monkeypatch.setattr(service_module, "execute", spy)
        monkeypatch.setattr(
            service_module,
            "Guard",
            functools.partial(Guard, clock=lambda: self.now[0], ttl_seconds=TTL),
        )
        self.svc = Service(data_dir=tmp_path / "data")
        self.tmp = tmp_path

    def csv(self, name: str, rows: list[list[Any]] | None = None) -> Path:
        body = [HEADER, *(rows if rows is not None else ROWS)]
        text = "\n".join(",".join("" if v is None else str(v) for v in r) for r in body) + "\n"
        path = self.tmp / name
        path.write_bytes(text.encode("utf-8"))
        return path

    def load(self, name: str = "d.csv", rows: list[list[Any]] | None = None) -> str:
        profile = {
            "encoding": "utf-8",
            "delimiter": ",",
            "decimal": ".",
            "columns": [{"name": n, "kind": k} for n, k in KINDS.items()],
        }
        out = self.svc.dispatch(
            "load_dataset", {"path": str(self.csv(name, rows)), "profile": profile}
        )
        return out["dataset_id"]

    def preview(self, did: str, plan: dict[str, Any]) -> dict[str, Any]:
        out = self.svc.dispatch("propose_plan", {"dataset_id": did, "plan": plan})
        assert out["status"] == "awaiting_confirmation", out
        return out["confirmation"]

    def rules(self, did: str, request: str) -> dict[str, Any]:
        return self.svc.dispatch("propose_rules", {"dataset_id": did, "request": request})

    def eligibility(self, did: str, view: dict[str, Any]) -> dict[str, Any]:
        return self.svc.dispatch(
            "preview_eligibility",
            {"dataset_id": did, "token": view["token"], "digest": view["confirmation_digest"]},
        )

    def refused(self, did: str, view: dict[str, Any]) -> str:
        with pytest.raises(ServiceError) as err:
            self.eligibility(did, view)
        return err.value.code

    def confirm_refused(self, did: str, view: dict[str, Any]) -> str:
        before = len(self.executed)
        with pytest.raises(GuardError) as err:
            self.svc.dispatch(
                "confirm_run",
                {"dataset_id": did, "token": view["token"], "digest": view["confirmation_digest"]},
            )
        assert len(self.executed) == before  # a refusal never reaches the executor
        return err.value.code


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Env:
    return Env(tmp_path, monkeypatch)


# ------------------------------------------------------------------- the baseline stays correct


@pytest.mark.parametrize("operation", sorted(PLANS))
def test_current_preview_counts_for_every_method(env: Env, operation: str) -> None:
    did = env.load()
    view = env.preview(did, PLANS[operation])
    body = env.eligibility(did, view)
    assert body["operation"] == operation
    assert body["plan_sha256"] == view["plan_sha256"]
    assert env.executed == []  # counting executes nothing


def test_confirmation_reports_the_guards_ttl_not_a_second_copy(env: Env) -> None:
    did = env.load()
    assert env.preview(did, PLANS["relate"])["ttl_seconds"] == TTL


# ------------------------------------------------------------------- supersession by a request


@pytest.mark.parametrize(
    "request_text",
    [
        "pearson correlation of a and b",  # a valid new preview
        "forecast next year's a",  # REJECT
        "relate a with b",  # CLARIFY (no method)
        "run this python code",  # REJECT (instruction cue)
    ],
)
def test_a_new_rules_request_supersedes_the_old_preview(env: Env, request_text: str) -> None:
    did = env.load()
    old = env.preview(did, PLANS["relate"])
    out = env.rules(did, request_text)
    assert env.confirm_refused(did, old) == "preview_superseded"
    assert env.refused(did, old) == "preview_not_current"  # was: counts for a dead preview
    if out["confirmation"] is not None:
        assert env.eligibility(did, out["confirmation"])["n_total"] == len(ROWS)
    assert env.executed == []


def test_a_request_refused_before_the_guard_opens_leaves_the_preview_alone(env: Env) -> None:
    """An empty request never reaches the Guard's supersession: the preview is still the one."""
    did = env.load()
    old = env.preview(did, PLANS["inspect"])
    with pytest.raises(Exception) as err:
        env.rules(did, "   ")
    assert error_fields(err.value)[0] == "empty_request"
    assert env.eligibility(did, old)["operation"] == "inspect"
    out = env.svc.dispatch(
        "confirm_run",
        {"dataset_id": did, "token": old["token"], "digest": old["confirmation_digest"]},
    )
    assert out["provenance"] == "executed"
    assert len(env.executed) == 1


def test_cancelling_a_request_does_not_revive_a_superseded_preview(env: Env) -> None:
    did = env.load()
    old = env.preview(did, PLANS["relate"])
    env.rules(did, "forecast next year's a")
    env.svc.dispatch("ax01_cancel", {})
    assert env.refused(did, old) == "preview_not_current"
    assert env.confirm_refused(did, old) == "preview_superseded"


def test_a_failed_edit_leaves_no_current_preview(env: Env) -> None:
    did = env.load()
    old = env.preview(did, PLANS["relate"])
    bad = {"operation": "relate", "x": "a", "y": "g", "method": "pearson"}  # text column
    out = env.svc.dispatch("edit_plan", {"dataset_id": did, "token": old["token"], "plan": bad})
    assert out["confirmation"] is None
    assert env.confirm_refused(did, old) == "preview_superseded"
    assert env.refused(did, old) == "preview_not_current"


def test_editing_a_preview_makes_the_new_one_current(env: Env) -> None:
    did = env.load()
    old = env.preview(did, PLANS["relate"])
    out = env.svc.dispatch("edit_plan", {"dataset_id": did, "token": old["token"], "plan": OTHER})
    new = out["confirmation"]
    assert env.refused(did, old) == "preview_not_current"
    assert env.eligibility(did, new)["operation"] == "relate"


# ------------------------------------------------------------------------------------ expiry


def test_expiry_boundary_follows_the_guards_clock(env: Env) -> None:
    did = env.load()
    view = env.preview(did, PLANS["relate"])
    env.now[0] += TTL  # exactly at the TTL the Guard still accepts (age > ttl refuses)
    assert env.eligibility(did, view)["n_total"] == len(ROWS)
    env.now[0] += 0.001  # one tick later the Guard refuses
    assert env.refused(did, view) == "preview_not_current"  # was: counts for an expired preview
    assert env.confirm_refused(did, view) == "preview_expired"


def test_expiry_check_is_read_only_the_guard_still_decides_confirm(env: Env) -> None:
    did = env.load()
    view = env.preview(did, PLANS["relate"])
    env.now[0] += TTL + 1
    env.refused(did, view)
    # The projection did not mark the preview; the Guard's own refusal is the authoritative one.
    assert env.confirm_refused(did, view) == "preview_expired"
    assert env.confirm_refused(did, view) == "preview_stale"


# ------------------------------------------------------------------ consume, cancel, switch


def test_consumed_and_cancelled_previews_have_no_counts(env: Env) -> None:
    did = env.load()
    one = env.preview(did, PLANS["relate"])
    env.svc.dispatch(
        "confirm_run",
        {"dataset_id": did, "token": one["token"], "digest": one["confirmation_digest"]},
    )
    assert len(env.executed) == 1
    assert env.refused(did, one) == "preview_not_current"
    two = env.preview(did, PLANS["inspect"])
    env.svc.dispatch("cancel_preview", {"dataset_id": did, "token": two["token"]})
    assert env.refused(did, two) == "preview_not_current"
    assert env.confirm_refused(did, two) == "preview_cancelled"


def test_failed_confirmation_does_not_leave_a_current_pointer(env: Env) -> None:
    did = env.load()
    view = env.preview(did, PLANS["relate"])
    env.now[0] += TTL + 1
    assert env.confirm_refused(did, view) == "preview_expired"
    assert env.refused(did, view) == "preview_not_current"


def test_switching_away_and_back_does_not_revive_a_preview(env: Env) -> None:
    first = env.load("one.csv")
    view = env.preview(first, PLANS["relate"])
    other = env.load("two.csv", [[*r[:4], r[4]] for r in ROWS[:6]])
    assert env.refused(first, view) in {"dataset_not_active", "preview_not_current"}
    env.svc.dispatch("activate_dataset", {"dataset_id": first})
    assert env.refused(first, view) == "preview_not_current"  # was: counts for a stale preview
    assert env.confirm_refused(first, view) == "preview_stale"
    assert other != first


def test_closing_the_dataset_drops_every_preview(env: Env) -> None:
    did = env.load()
    view = env.preview(did, PLANS["relate"])
    env.svc.dispatch("close_dataset", {"dataset_id": did})
    assert env.refused(did, view) in {"unknown_dataset", "dataset_not_active"}


# ----------------------------------------------------------------------- tampering, replay


def test_wrong_token_digest_and_dataset_are_refused(env: Env) -> None:
    did = env.load()
    view = env.preview(did, PLANS["relate"])
    assert env.refused(did, {**view, "token": "x" * 32}) == "preview_not_current"
    assert env.refused(did, {**view, "confirmation_digest": "0" * 64}) == "digest_mismatch"
    with pytest.raises(ServiceError):
        env.eligibility("no-such-dataset", view)


def test_existing_exact_replay_still_executes_once_and_only_once(env: Env) -> None:
    did = env.load()
    view = env.preview(did, PLANS["cluster"])
    assert env.executed == []
    out = env.svc.dispatch(
        "confirm_run",
        {"dataset_id": did, "token": view["token"], "digest": view["confirmation_digest"]},
    )
    assert out["provenance"] == "executed"
    assert len(env.executed) == 1
    assert env.confirm_refused(did, view) == "preview_consumed"
    assert len(env.executed) == 1


# ------------------------------------------------------------------- race and late responses


def test_late_request_during_count_projection_is_not_reported_as_current(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A new request lands while the counts are being computed: the stale counts are refused."""
    did = env.load()
    old = env.preview(did, PLANS["relate"])
    real = service_module.eligibility_preview

    def racing(dataset, plan):
        body = real(dataset, plan)
        env.rules(did, "forecast next year's a")  # supersedes the preview mid-projection
        return body

    monkeypatch.setattr(service_module, "eligibility_preview", racing)
    with pytest.raises(ServiceError) as err:
        env.eligibility(did, old)
    assert err.value.code == "preview_not_current"
    assert env.confirm_refused(did, old) == "preview_superseded"


def test_concurrent_projections_and_requests_never_dispatch(env: Env) -> None:
    did = env.load()
    view = env.preview(did, PLANS["relate"])
    errors: list[BaseException] = []

    def project() -> None:
        for _ in range(20):
            try:
                env.eligibility(did, view)
            except ServiceError:
                pass
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

    def supersede() -> None:
        for _ in range(5):
            try:
                env.rules(did, "forecast next year's a")
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

    threads = [threading.Thread(target=project) for _ in range(3)]
    threads.append(threading.Thread(target=supersede))
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert env.executed == []
    assert env.refused(did, view) == "preview_not_current"


# ------------------------------------------------------------------ results are unchanged


@pytest.mark.parametrize("operation", sorted(PLANS))
def test_result_hash_equals_a_direct_core_run_after_lifetime_traffic(
    env: Env, operation: str
) -> None:
    """Superseded, expired and refused previews around a confirmation change no result byte."""
    import json

    from axiom import ColumnSpec, CsvProfile, load_csv, parse_plan_json
    from axiom import run as core_run

    path = env.csv("direct.csv")
    direct = core_run(
        load_csv(
            path, CsvProfile(columns=tuple(ColumnSpec(name=n, kind=k) for n, k in KINDS.items()))
        ),
        parse_plan_json(json.dumps({"schema_version": "axiom.plan/1", **PLANS[operation]})),
    )
    did = env.load("served.csv")
    stale = env.preview(did, OTHER)
    env.rules(did, "forecast next year's a")  # supersedes `stale`
    expired = env.preview(did, PLANS["inspect"])
    env.now[0] += TTL + 1
    assert env.refused(did, stale) == "preview_not_current"
    assert env.refused(did, expired) == "preview_not_current"
    view = env.preview(did, PLANS[operation])
    env.eligibility(did, view)
    out = env.svc.dispatch(
        "confirm_run",
        {"dataset_id": did, "token": view["token"], "digest": view["confirmation_digest"]},
    )
    assert out["result_sha256"] == direct.result_sha256
    assert out["core"] == direct.core
    assert env.executed == [view["plan_sha256"]]
