"""Studio service: the CSV-to-result slice through the real Guard and Core, and failures."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from axiom.errors import AxiomError
from axiom_router import GuardError
from axiom_studio.service import Service, ServiceError, error_fields

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "synthetic_regions.csv"
PROFILE = {
    "encoding": "utf-8",
    "delimiter": ",",
    "decimal": ".",
    "columns": [
        {"name": "region_id", "kind": "text"},
        {"name": "macro_region", "kind": "text"},
        {"name": "gdp_per_capita", "kind": "numeric"},
        {"name": "unemployment_rate", "kind": "numeric"},
        {"name": "education_years", "kind": "numeric"},
        {"name": "household_income", "kind": "numeric"},
    ],
}
PEARSON = {
    "operation": "relate",
    "x": "education_years",
    "y": "gdp_per_capita",
    "method": "pearson",
}


@pytest.fixture
def svc(tmp_path: Path) -> Service:
    return Service(data_dir=tmp_path / "data")


def load(svc: Service, path: Path = EXAMPLE, profile: dict | None = None) -> dict[str, Any]:
    return svc.dispatch("load_dataset", {"path": str(path), "profile": profile or PROFILE})


def preview(svc: Service, dataset_id: str, plan: dict | None = None) -> dict[str, Any]:
    out = svc.dispatch("propose_plan", {"dataset_id": dataset_id, "plan": plan or PEARSON})
    assert out["status"] == "awaiting_confirmation", out
    return out["confirmation"]


def run(svc: Service, dataset_id: str, view: dict) -> dict[str, Any]:
    params = {
        "dataset_id": dataset_id,
        "token": view["token"],
        "digest": view["confirmation_digest"],
    }
    return svc.dispatch("confirm_run", params)


def test_csv_to_result_slice_matches_a_direct_core_run(svc: Service) -> None:
    from axiom import ColumnSpec, CsvProfile, load_csv, parse_plan_json
    from axiom import run as core_run

    ds = load(svc)
    assert ds["n_rows"] == 150 and ds["n_columns"] == 6 and ds["active"] is True
    assert len(ds["raw_sha256"]) == 64 and len(ds["dataset_sha256"]) == 64
    assert {c["name"]: c["n_missing"] for c in ds["columns"]}["education_years"] == 5

    view = preview(svc, ds["dataset_id"])
    assert view["source"] == "manual" and view["operation"] == "relate"
    assert view["dataset_raw_sha256"] == ds["raw_sha256"]
    assert [c["role"] for c in view["columns"]] == ["x", "y"]

    out = run(svc, ds["dataset_id"], view)
    direct = core_run(
        load_csv(
            EXAMPLE,
            CsvProfile(columns=tuple(ColumnSpec(**c) for c in PROFILE["columns"])),
        ),
        parse_plan_json(json.dumps({"schema_version": "axiom.plan/1", **PEARSON})),
    )
    assert out["result_sha256"] == direct.result_sha256  # the same bytes the Core produces alone
    assert out["core"] == direct.core
    assert out["saved"] is True and out["provenance"] == "executed"
    assert out["confirmation"]["plan_sha256"] == direct.core["inputs"]["plan_sha256"]


def test_confirmation_is_one_shot_and_the_error_is_preserved(svc: Service) -> None:
    ds = load(svc)
    view = preview(svc, ds["dataset_id"])
    run(svc, ds["dataset_id"], view)
    with pytest.raises(GuardError) as err:
        run(svc, ds["dataset_id"], view)  # a double click
    assert err.value.code == "preview_consumed"
    code, _, kind, _ = error_fields(err.value)
    assert (code, kind) == ("preview_consumed", "GuardError")


def test_forged_token_or_digest_never_executes(svc: Service) -> None:
    ds = load(svc)
    view = preview(svc, ds["dataset_id"])
    forged = {**view, "confirmation_digest": "0" * 64}
    with pytest.raises(GuardError) as err:
        run(svc, ds["dataset_id"], forged)
    assert err.value.code == "digest_mismatch"
    with pytest.raises(GuardError) as err:
        run(svc, ds["dataset_id"], {**view, "token": "A" * 32})
    assert err.value.code == "unknown_token"
    with pytest.raises(GuardError) as err:
        run(svc, ds["dataset_id"], {**view, "token": "x"})
    assert err.value.code == "malformed_confirmation"
    run(svc, ds["dataset_id"], view)  # the genuine preview was not consumed by the refusals


def test_cancelled_preview_cannot_run(svc: Service) -> None:
    ds = load(svc)
    view = preview(svc, ds["dataset_id"])
    assert svc.dispatch("cancel_preview", {"dataset_id": ds["dataset_id"], "token": view["token"]})
    with pytest.raises(GuardError) as err:
        run(svc, ds["dataset_id"], view)
    assert err.value.code == "preview_cancelled"


def test_edit_supersedes_the_old_preview(svc: Service) -> None:
    ds = load(svc)
    first = preview(svc, ds["dataset_id"])
    edited = svc.dispatch(
        "edit_plan",
        {
            "dataset_id": ds["dataset_id"],
            "token": first["token"],
            "plan": {**PEARSON, "method": "spearman"},
        },
    )["confirmation"]
    assert edited["parameters"]["method"] == "spearman" and edited["token"] != first["token"]
    with pytest.raises(GuardError) as err:
        run(svc, ds["dataset_id"], first)
    assert err.value.code == "preview_superseded"
    assert run(svc, ds["dataset_id"], edited)["core"]["plan"]["method"] == "spearman"


def test_dataset_switch_makes_open_previews_stale(svc: Service, tmp_path: Path) -> None:
    other = tmp_path / "other.csv"
    other.write_text("a,b\n1,2\n2,4.5\n3,5\n4,9\n", encoding="utf-8")
    profile = {"columns": [{"name": "a", "kind": "numeric"}, {"name": "b", "kind": "numeric"}]}
    first = load(svc)
    view = preview(svc, first["dataset_id"])
    second = load(svc, other, profile)  # opening another dataset activates it
    assert second["active"] is True
    with pytest.raises(GuardError) as err:
        run(svc, second["dataset_id"], view)
    assert err.value.code in {"preview_stale", "preview_superseded"}
    with pytest.raises(ServiceError) as err2:
        svc.dispatch("propose_plan", {"dataset_id": first["dataset_id"], "plan": PEARSON})
    assert (
        err2.value.code == "dataset_not_active"
    )  # the UI cannot talk about a dataset that is not current
    svc.dispatch("activate_dataset", {"dataset_id": first["dataset_id"]})
    with pytest.raises(GuardError):
        run(svc, first["dataset_id"], view)  # switching away and back does not revive it


def test_invalid_selections_are_structured_refusals(svc: Service) -> None:
    ds = load(svc)
    did = ds["dataset_id"]
    wrong_kind = svc.dispatch(
        "propose_plan",
        {"dataset_id": did, "plan": {**PEARSON, "x": "macro_region"}},
    )
    assert wrong_kind["status"] == "binding_rejected" and wrong_kind["code"] == "wrong_column_kind"
    unknown = svc.dispatch("propose_plan", {"dataset_id": did, "plan": {**PEARSON, "x": "nope"}})
    assert unknown["status"] == "binding_rejected" and unknown["code"] == "unknown_column"
    with pytest.raises(AxiomError) as err:
        svc.dispatch(
            "propose_plan", {"dataset_id": did, "plan": {**PEARSON, "y": "education_years"}}
        )
    assert (
        err.value.code in {"invalid_plan", "plan_validation_failed"}
        or "x and y" in err.value.message
    )
    with pytest.raises(AxiomError):
        svc.dispatch("propose_plan", {"dataset_id": did, "plan": {"operation": "drop_table"}})
    with pytest.raises(ServiceError):
        svc.dispatch("propose_plan", {"dataset_id": "nope", "plan": PEARSON})


def test_malformed_csv_is_a_structured_input_error(svc: Service, tmp_path: Path) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n3\n", encoding="utf-8")
    profile = {"columns": [{"name": "a", "kind": "numeric"}, {"name": "b", "kind": "numeric"}]}
    with pytest.raises(AxiomError) as err:
        load(svc, bad, profile)
    assert err.value.code == "record_width" and err.value.details["record_ordinal"] == 2
    badnum = tmp_path / "badnum.csv"
    badnum.write_text("a,b\n1,2\n1,x\n", encoding="utf-8")
    with pytest.raises(AxiomError) as err:
        load(svc, badnum, profile)
    assert err.value.code == "invalid_numeric" and err.value.details["column"] == "b"
    with pytest.raises(AxiomError) as err:  # a profile that does not match the header
        load(svc, EXAMPLE, {"columns": [{"name": "zzz", "kind": "text"}]})
    assert err.value.code == "schema_mismatch"
    assert svc.dispatch("list_datasets", {})["datasets"] == []  # nothing half-loaded


def test_turkish_decimal_comma_loads_only_with_an_explicit_profile(
    svc: Service, tmp_path: Path
) -> None:
    f = tmp_path / "tr.csv"
    f.write_text("il;gelir\nAnkara;1234,5\nİzmir;2000,75\n", encoding="utf-8")
    cols = [{"name": "il", "kind": "text"}, {"name": "gelir", "kind": "numeric"}]
    with pytest.raises(AxiomError) as err:  # dot assumed: refused, never coerced
        load(svc, f, {"delimiter": ";", "decimal": ".", "columns": cols})
    assert err.value.code == "invalid_numeric"
    ok = load(svc, f, {"delimiter": ";", "decimal": ",", "columns": cols})
    assert ok["n_rows"] == 2 and ok["profile"]["decimal"] == ","
    preview_rows = svc.dispatch(
        "preview_rows", {"dataset_id": ok["dataset_id"], "offset": 0, "limit": 5}
    )
    assert preview_rows["rows"][1] == ["İzmir", 2000.75]


def test_source_file_is_never_modified(svc: Service, tmp_path: Path) -> None:
    f = tmp_path / "keep.csv"
    f.write_bytes(EXAMPLE.read_bytes())
    before = hashlib.sha256(f.read_bytes()).hexdigest()
    ds = load(svc, f)
    run(svc, ds["dataset_id"], preview(svc, ds["dataset_id"]))
    assert hashlib.sha256(f.read_bytes()).hexdigest() == before == ds["raw_sha256"]


def test_preview_rows_are_bounded_and_paged(svc: Service) -> None:
    ds = load(svc)
    page = svc.dispatch(
        "preview_rows", {"dataset_id": ds["dataset_id"], "offset": 148, "limit": 50}
    )
    assert len(page["rows"]) == 2 and page["n_rows"] == 150 and page["first_ordinal"] == 149
    for bad in ({"offset": -1, "limit": 5}, {"offset": 0, "limit": 201}, {"offset": 0, "limit": 0}):
        with pytest.raises(ServiceError):
            svc.dispatch("preview_rows", {"dataset_id": ds["dataset_id"], **bad})


def test_rules_mode_uses_the_same_guard_and_shows_only_the_schema(svc: Service) -> None:
    ds = load(svc)
    out = svc.dispatch(
        "propose_rules",
        {
            "dataset_id": ds["dataset_id"],
            "request": "pearson correlation of education_years and gdp_per_capita",
        },
    )
    assert out["status"] == "awaiting_confirmation"
    assert out["confirmation"]["source"] == "rules"
    assert out["router"]["name"] == "rules"
    sent = json.dumps(out["router_input"])
    assert "R001" not in sent and "23400.39" not in sent  # no row values reach the router
    assert [c["id"] for c in out["router_input"]["schema"]["columns"]][:2] == ["c1", "c2"]
    result = run(svc, ds["dataset_id"], out["confirmation"])
    assert result["source"] == "rules" and result["core"]["operation"] == "relate"


def test_rules_clarify_and_reject_are_not_plans(svc: Service) -> None:
    ds = load(svc)
    did = ds["dataset_id"]
    reject = svc.dispatch(
        "propose_rules", {"dataset_id": did, "request": "forecast next year's gdp"}
    )
    assert reject["status"] in {"reject", "clarify"} and reject["confirmation"] is None
    with pytest.raises(Exception) as err:
        svc.dispatch("propose_rules", {"dataset_id": did, "request": "   "})
    assert error_fields(err.value)[0] == "empty_request"


def test_every_operation_runs_through_the_guard(svc: Service) -> None:
    ds = load(svc)
    did = ds["dataset_id"]
    plans = [
        {"operation": "inspect", "columns": ["gdp_per_capita", "macro_region"]},
        {**PEARSON, "method": "spearman"},
        {"operation": "compare", "group_by": "macro_region", "measure": "household_income"},
        {"operation": "cluster", "features": ["gdp_per_capita", "education_years"], "k": 3},
    ]
    for plan in plans:
        out = run(svc, did, preview(svc, did, plan))
        assert out["core"]["operation"] == plan["operation"]
    cluster = out
    pts = svc.dispatch("plot_data", {"analysis_id": cluster["analysis_id"]})
    assert pts["kind"] == "cluster_scatter" and pts["n_shown"] <= 2000
    assert {p[2] for p in pts["points"]} <= {0, 1, 2}


def test_plot_data_is_sampled_and_labelled(svc: Service, tmp_path: Path) -> None:
    rows = "\n".join(f"{i},{(i * 7919) % 1000}" for i in range(5000))
    f = tmp_path / "big.csv"
    f.write_text("a,b\n" + rows + "\n", encoding="utf-8")
    cols = [{"name": "a", "kind": "numeric"}, {"name": "b", "kind": "numeric"}]
    ds = load(svc, f, {"columns": cols})
    out = run(
        svc, ds["dataset_id"], preview(svc, ds["dataset_id"], {**PEARSON, "x": "a", "y": "b"})
    )
    pts = svc.dispatch("plot_data", {"analysis_id": out["analysis_id"]})
    assert pts["sampled"] is True and pts["n_used"] == 5000 and pts["n_shown"] == 2000
    again = svc.dispatch("plot_data", {"analysis_id": out["analysis_id"]})
    assert again["points"] == pts["points"]  # deterministic sampling
    svc.dispatch("close_dataset", {"dataset_id": ds["dataset_id"]})
    with pytest.raises(ServiceError) as err:
        svc.dispatch("plot_data", {"analysis_id": out["analysis_id"]})
    assert err.value.code == "dataset_not_loaded"


def test_closing_the_dataset_invalidates_its_previews(svc: Service) -> None:
    ds = load(svc)
    view = preview(svc, ds["dataset_id"])
    svc.dispatch("close_dataset", {"dataset_id": ds["dataset_id"]})
    with pytest.raises(ServiceError):
        run(svc, ds["dataset_id"], view)


def test_passport_matches_and_replay_reports_the_real_verdict(svc: Service) -> None:
    ds = load(svc)
    out = run(svc, ds["dataset_id"], preview(svc, ds["dataset_id"]))
    assert out["passport"] is None  # no passport until one is actually created
    made = svc.dispatch("create_passport", {"analysis_id": out["analysis_id"]})
    passport = made["passport"]
    assert passport["matches_confirmed_result"] is True
    assert passport["identity"]["result_sha256"] == out["result_sha256"]
    assert any(
        c["id"] == "independent_reference" and c["status"] == "not_run"
        for c in passport["verification"]
    )
    assert all(c["status"] == "pass" for c in passport["integrity"])
    replayed = svc.dispatch("replay_passport", {"analysis_id": out["analysis_id"]})
    assert replayed["passport"]["replays"][-1]["verdict"] in {"exact_match", "numeric_agreement"}


def test_passport_refuses_when_the_file_changed_on_disk(svc: Service, tmp_path: Path) -> None:
    f = tmp_path / "moving.csv"
    f.write_bytes(EXAMPLE.read_bytes())
    ds = load(svc, f)
    out = run(svc, ds["dataset_id"], preview(svc, ds["dataset_id"]))
    f.write_bytes(EXAMPLE.read_bytes() + b"R999,Alpha,1,1,1,1\n")
    with pytest.raises(ServiceError) as err:
        svc.dispatch("create_passport", {"analysis_id": out["analysis_id"]})
    assert err.value.code == "file_changed"


def test_export_writes_exact_canonical_bytes(svc: Service, tmp_path: Path) -> None:
    ds = load(svc)
    out = run(svc, ds["dataset_id"], preview(svc, ds["dataset_id"]))
    dest = tmp_path / "result.json"
    info = svc.dispatch(
        "export_artifact", {"analysis_id": out["analysis_id"], "kind": "result", "path": str(dest)}
    )
    assert (
        hashlib.sha256(dest.read_bytes()).hexdigest() == out["result_sha256"] == info["file_sha256"]
    )
    with pytest.raises(ServiceError) as err:
        svc.dispatch(
            "export_artifact",
            {"analysis_id": out["analysis_id"], "kind": "passport", "path": str(dest)},
        )
    assert err.value.code == "no_passport"
    with pytest.raises(ServiceError):
        svc.dispatch(
            "export_artifact",
            {
                "analysis_id": out["analysis_id"],
                "kind": "result",
                "path": str(tmp_path / "no" / "x.json"),
            },
        )


def test_recent_records_are_genuine_and_saved_results_reopen(svc: Service, tmp_path: Path) -> None:
    assert svc.dispatch("list_recent", {})["items"] == []  # nothing is invented
    ds = load(svc)
    out = run(svc, ds["dataset_id"], preview(svc, ds["dataset_id"]))
    items = svc.dispatch("list_recent", {})["items"]
    assert [i["result_sha256"] for i in items] == [out["result_sha256"]]
    fresh = Service(data_dir=tmp_path / "data")  # a new session reading the same folder
    reopened = fresh.dispatch("open_saved", {"result_sha256": out["result_sha256"]})
    assert reopened["provenance"] == "saved_file" and reopened["core"] == out["core"]
    assert reopened["dataset_loaded"] is None and reopened["compute_seconds"] is None


def test_tampered_saved_result_is_refused(svc: Service, tmp_path: Path) -> None:
    ds = load(svc)
    out = run(svc, ds["dataset_id"], preview(svc, ds["dataset_id"]))
    saved = tmp_path / "data" / "results" / f"{out['result_sha256']}.json"
    saved.write_text(
        saved.read_text(encoding="utf-8").replace("0.906", "0.916", 1), encoding="utf-8"
    )
    with pytest.raises(ServiceError) as err:
        Service(data_dir=tmp_path / "data").dispatch(
            "open_saved", {"result_sha256": out["result_sha256"]}
        )
    assert err.value.code == "integrity_mismatch"


def test_settings_validate_and_persist_atomically(svc: Service, tmp_path: Path) -> None:
    assert svc.dispatch("get_settings", {})["settings"]["theme"] == "dark"
    svc.dispatch("set_settings", {"patch": {"theme": "light", "language": "tr", "left_width": 300}})
    assert (
        Service(data_dir=tmp_path / "data").dispatch("get_settings", {})["settings"]["language"]
        == "tr"
    )
    for bad in ({"theme": "neon"}, {"left_width": 5}, {"unknown": 1}, {"left_collapsed": "yes"}):
        with pytest.raises(Exception) as err:
            svc.dispatch("set_settings", {"patch": bad})
        assert error_fields(err.value)[0] in {"invalid_setting", "unknown_setting"}
    assert not list((tmp_path / "data").glob(".tmp-*"))  # no leftover temporary files


def test_without_a_data_directory_nothing_is_written() -> None:
    svc = Service(data_dir=None)
    ds = load(svc)
    out = run(svc, ds["dataset_id"], preview(svc, ds["dataset_id"]))
    assert out["saved"] is False and svc.dispatch("list_recent", {}) == {
        "persistent": False,
        "items": [],
    }


def test_dataset_cap_and_ax01_status(svc: Service) -> None:
    for _ in range(4):
        load(svc)
    with pytest.raises(ServiceError) as err:
        load(svc)
    assert err.value.code == "too_many_datasets"
    status = svc.dispatch("ax01_status", {})
    assert status["state"] in {"not_installed", "unsupported"} and status["pack"] is None


def test_unexpected_parameters_and_paths_are_refused(svc: Service) -> None:
    for op, params in (
        ("probe_csv", {"path": "relative.csv"}),
        ("probe_csv", {"path": str(EXAMPLE), "extra": 1}),
        ("load_dataset", {"path": str(EXAMPLE)}),
        ("load_dataset", {"path": "/etc/passwd", "profile": PROFILE}),
        ("probe_csv", {}),
    ):
        with pytest.raises(Exception) as err:
            svc.dispatch(op, params)
        assert error_fields(err.value)[0] in {
            "invalid_params",
            "invalid_path",
            "unsupported_file_type",
        }
