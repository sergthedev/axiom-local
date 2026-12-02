"""FINAL-001 Q4: behaviours that exist only in the composed candidate.

T0 (the Guard owns preview currency) and T4 (a confirmed correlation matrix can be cancelled,
including at the final checkpoints) were built on separate branches. Here they are exercised
together on invented data.
"""

from __future__ import annotations

from typing import Any

import pytest

from axiom_studio import service as service_module
from axiom_studio.service import Service, error_fields
from test_corr_matrix_studio import MATRIX
from test_studio_service import load, preview, run


@pytest.fixture
def svc(tmp_path: Any) -> Service:
    return Service(data_dir=tmp_path / "data")


def _code(exc: BaseException) -> str:
    return error_fields(exc)[0]


def _checkpoints(svc: Service, did: str, monkeypatch: pytest.MonkeyPatch) -> int:
    """How many times a full, uncancelled matrix run asks whether it was cancelled."""
    real, calls = service_module.execute, []

    def counting(dataset: Any, bound: Any, limits: Any, **kwargs: Any) -> Any:
        cancel = kwargs.pop("cancel", None)

        def watch() -> bool:
            calls.append(1)
            return bool(cancel and cancel())

        return real(dataset, bound, limits, cancel=watch, **kwargs)

    monkeypatch.setattr(service_module, "execute", counting)
    run(svc, did, preview(svc, did, MATRIX))
    monkeypatch.setattr(service_module, "execute", real)
    return len(calls)


@pytest.mark.parametrize("from_end", [1, 2])
def test_a_matrix_cancelled_at_a_final_checkpoint_leaves_no_result_and_no_live_preview(
    svc: Service, monkeypatch: pytest.MonkeyPatch, from_end: int
) -> None:
    did = load(svc)["dataset_id"]
    total = _checkpoints(svc, did, monkeypatch)
    assert total >= 3  # at least one cell checkpoint and the two final ones
    stored_before = len(svc._analyses)  # noqa: SLF001
    view = preview(svc, did, MATRIX)
    real, seen = service_module.execute, []

    def cancel_at_the_end(dataset: Any, bound: Any, limits: Any, **kwargs: Any) -> Any:
        cancel = kwargs.pop("cancel", None)

        def watch() -> bool:
            seen.append(1)
            return len(seen) >= total - from_end + 1  # true from the chosen final checkpoint on

        assert cancel is not None  # the composed service always supplies its cancellation flag
        return real(dataset, bound, limits, cancel=watch, **kwargs)

    monkeypatch.setattr(service_module, "execute", cancel_at_the_end)
    with pytest.raises(Exception) as err:
        run(svc, did, view)
    assert _code(err.value) == "cancelled"
    monkeypatch.setattr(service_module, "execute", real)
    assert len(svc._analyses) == stored_before  # noqa: SLF001  nothing was recorded
    # T0: the Guard consumed the preview before dispatch, so it is neither confirmable
    # nor countable again
    with pytest.raises(Exception) as err:
        run(svc, did, view)
    assert _code(err.value) in {"preview_consumed", "unknown_token", "preview_not_current"}
    with pytest.raises(Exception) as err:
        svc.dispatch(
            "preview_eligibility",
            {"dataset_id": did, "token": view["token"], "digest": view["confirmation_digest"]},
        )
    assert _code(err.value) == "preview_not_current"
    assert svc._require_guard(did)[0].pending_preview(view["token"]) is None  # noqa: SLF001
    # and a fresh preview of the same plan still runs to completion with the flag cleared
    out = run(svc, did, preview(svc, did, MATRIX))
    assert out["core"]["operation"] == "corr_matrix"
