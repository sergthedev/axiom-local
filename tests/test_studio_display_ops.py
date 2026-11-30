"""STUDIO-005 R1: read-only display projections (histogram extrema, cluster members, eligibility
preview, reopening a saved result's file, axis domains) through the real service, Guard and Core."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from axiom.errors import AxiomError
from axiom_router import GuardError
from axiom_studio.display_ops import DisplayOpError, validated_cluster_arrays
from axiom_studio.service import Service, ServiceError


@pytest.fixture
def svc(tmp_path: Path) -> Service:
    return Service(data_dir=tmp_path / "data")


def write_csv(path: Path, header: list[str], rows: list[list[Any]], newline: str = "\n") -> Path:
    def cell(v: Any) -> str:
        return "" if v is None else str(v)

    text = newline.join(",".join(cell(v) for v in r) for r in [header, *rows]) + newline
    path.write_bytes(text.encode("utf-8"))
    return path


def profile(**kinds: str) -> dict[str, Any]:
    return {
        "encoding": "utf-8",
        "delimiter": ",",
        "decimal": ".",
        "columns": [{"name": n, "kind": k} for n, k in kinds.items()],
    }


def load(svc: Service, path: Path, prof: dict[str, Any]) -> dict[str, Any]:
    return svc.dispatch("load_dataset", {"path": str(path), "profile": prof})


def preview(svc: Service, dataset_id: str, plan: dict[str, Any]) -> dict[str, Any]:
    out = svc.dispatch("propose_plan", {"dataset_id": dataset_id, "plan": plan})
    assert out["status"] == "awaiting_confirmation", out
    return out["confirmation"]


def confirm(svc: Service, dataset_id: str, view: dict[str, Any]) -> dict[str, Any]:
    return svc.dispatch(
        "confirm_run",
        {"dataset_id": dataset_id, "token": view["token"], "digest": view["confirmation_digest"]},
    )


def hist(svc: Service, dataset_id: str, column: str, bins: int = 20) -> dict[str, Any]:
    return svc.dispatch("histogram", {"dataset_id": dataset_id, "column": column, "bins": bins})


# ------------------------------------------------------------------------------------- histogram


def test_histogram_reports_actual_extrema_not_bin_edges(svc: Service, tmp_path: Path) -> None:
    f = write_csv(tmp_path / "h.csv", ["c", "r", "one", "none", "neg", "gap"],
                  [[100, 1.5, 7, None, -3.25, 1], [100, 2.5, None, None, -1.0, None],
                   [100, 9.5, None, None, -8.0, 3], [100, 4.0, None, None, 0.0, 5]])  # fmt: skip
    ds = load(svc, f, profile(c="numeric", r="numeric", one="numeric", none="numeric",
                              neg="numeric", gap="numeric"))  # fmt: skip
    did = ds["dataset_id"]

    constant = hist(svc, did, "c")  # 100, 100, 100, 100: NumPy alone would say 99.5 to 100.5
    assert (constant["min"], constant["max"]) == (100.0, 100.0)
    assert constant["constant"] is True and constant["edges"] == [] and constant["counts"] == []
    assert constant["n_valid"] == 4 and constant["unavailable"] is None

    single = hist(svc, did, "one")
    assert (single["min"], single["max"], single["n_valid"], single["constant"]) == (
        7.0,
        7.0,
        1,
        True,
    )

    empty = hist(svc, did, "none")
    assert (empty["min"], empty["max"], empty["n_valid"]) == (None, None, 0)
    assert empty["unavailable"] == "no_valid_values" and empty["edges"] == []

    negative = hist(svc, did, "neg")
    assert (negative["min"], negative["max"]) == (
        -8.0,
        0.0,
    )  # a zero maximum is a value, not "missing"
    assert negative["edges"][0] == -8.0 and negative["edges"][-1] == 0.0

    gap = hist(svc, did, "gap")
    assert gap["n_valid"] == 3 and gap["n_missing"] == 1


def test_ordinary_histogram_is_unchanged_and_consistent(svc: Service, tmp_path: Path) -> None:
    rng = np.random.default_rng(7)
    values = [round(float(v), 4) for v in rng.normal(10, 3, 400)]
    f = write_csv(tmp_path / "o.csv", ["v"], [[v] for v in values])
    did = load(svc, f, profile(v="numeric"))["dataset_id"]
    out = hist(svc, did, "v", 30)
    counts, edges = np.histogram(np.array(values), bins=30)  # the previous payload, bit for bit
    assert out["counts"] == [int(c) for c in counts]
    assert out["edges"] == [float(e) for e in edges]
    assert (out["min"], out["max"]) == (min(values), max(values))
    assert sum(out["counts"]) == out["n_valid"] == 400 and out["unavailable"] is None


def test_extreme_finite_range_is_reported_without_inventing_bins(
    svc: Service, tmp_path: Path
) -> None:
    f = write_csv(tmp_path / "x.csv", ["v"], [["-1.7e308"], ["1.7e308"], [0]])
    did = load(svc, f, profile(v="numeric"))["dataset_id"]
    out = hist(svc, did, "v")
    assert out["unavailable"] == "range_overflow" and out["counts"] == [] and out["edges"] == []
    assert (out["min"], out["max"]) == (-1.7e308, 1.7e308)  # the extrema are still true


def test_histogram_refuses_text_and_unknown_columns_and_bad_bins(
    svc: Service, tmp_path: Path
) -> None:
    f = write_csv(tmp_path / "t.csv", ["name", "v"], [["a", 1], ["b", 2]])
    did = load(svc, f, profile(name="text", v="numeric"))["dataset_id"]
    for column in ("name", "nope", 5):
        with pytest.raises(ServiceError) as err:
            hist(svc, did, column)  # type: ignore[arg-type]
        assert err.value.code == "invalid_params"
    with pytest.raises(ServiceError):
        hist(svc, did, "v", 3)


def test_inspect_plot_histograms_carry_extrema(svc: Service, tmp_path: Path) -> None:
    f = write_csv(tmp_path / "i.csv", ["v"], [[5], [5], [5]])
    did = load(svc, f, profile(v="numeric"))["dataset_id"]
    out = confirm(svc, did, preview(svc, did, {"operation": "inspect", "columns": ["v"]}))
    plot = svc.dispatch("plot_data", {"analysis_id": out["analysis_id"]})
    assert plot["histograms"][0]["min"] == 5.0 and plot["histograms"][0]["constant"] is True


# ------------------------------------------------------------------------------ cluster members

PROVINCES = [  # (name, population, gdp): two clear groups, one more in the middle, some gaps
    ("Adana", 2200, 7.0), ("Ankara", 5700, 9.5), ("Bolu", 320, 8.1), ("Çorum", 520, 6.2),
    ("Düzce", 410, 6.9), ("Edirne", 410, 8.8), ("Van", 1100, 2.1), ("Siirt", 330, 2.4),
    ("Şırnak", 540, 2.0), ("Muş", 410, 2.6), ("Hakkari", 280, 2.2), ("Ağrı", 520, 2.3),
    ("Aksaray", 430, 5.0), ("Kars", 280, 4.6), ("Rize", 350, 5.2), ("Sinop", 220, 4.8),
]  # fmt: skip


def cluster_fixture(svc: Service, tmp_path: Path, extra: list[list[Any]] | None = None):
    rows = [[i + 1, n, p, g] for i, (n, p, g) in enumerate(PROVINCES)]
    rows += extra or []
    f = write_csv(tmp_path / "c.csv", ["code", "name", "pop", "gdp"], rows)
    ds = load(svc, f, profile(code="numeric", name="text", pop="numeric", gdp="numeric"))
    plan = {"operation": "cluster", "features": ["pop", "gdp"], "k": 3, "seed": 1}
    out = confirm(svc, ds["dataset_id"], preview(svc, ds["dataset_id"], plan))
    return ds, out


def members(svc: Service, analysis_id: str, **params: Any) -> dict[str, Any]:
    return svc.dispatch("cluster_members", {"analysis_id": analysis_id, **params})


def test_members_are_the_cores_own_assignments_with_missing_rows_excluded(
    svc: Service, tmp_path: Path
) -> None:
    ds, out = cluster_fixture(svc, tmp_path, [[17, "Hatay", None, 5.5], [18, "Mersin", 900, None]])
    res = out["core"]["result"]
    assert res["n_excluded"] == 2 and res["n_eligible"] == 16
    page = members(svc, out["analysis_id"], limit=200, label_column="name")
    got = [(r["ordinal"], r["cluster"]) for r in page["rows"]]
    assert got == list(zip(res["eligible_row_ordinals"], res["assignments"], strict=True))
    assert page["total_matching"] == 16 and page["n_excluded"] == 2
    assert sum(page["cluster_counts"]) == 16
    assert page["cluster_counts"] == [c["size"] for c in res["clusters"]]
    by_ordinal = {r["ordinal"]: r for r in page["rows"]}
    assert by_ordinal[1]["label"] == "Adana" and by_ordinal[1]["features"] == {
        "pop": 2200.0,
        "gdp": 7.0,
    }
    assert 17 not in by_ordinal and 18 not in by_ordinal  # excluded rows never get a cluster
    ex = members(svc, out["analysis_id"], scope="excluded", label_column="name")
    assert [r["ordinal"] for r in ex["rows"]] == [17, 18] and all(
        r["cluster"] is None for r in ex["rows"]
    )
    assert ex["rows"][0]["features"]["pop"] is None and ex["rows"][1]["features"]["gdp"] is None
    assert ex["rows"][0]["label"] == "Hatay"


def test_members_paginate_filter_and_search_without_changing_counts(
    svc: Service, tmp_path: Path
) -> None:
    _, out = cluster_fixture(svc, tmp_path)
    aid = out["analysis_id"]
    first = members(svc, aid, offset=0, limit=5, label_column="name")
    second = members(svc, aid, offset=5, limit=5, label_column="name")
    assert len(first["rows"]) == 5 and first["total_matching"] == 16
    assert [r["ordinal"] for r in first["rows"] + second["rows"]] == list(range(1, 11))
    one = members(svc, aid, cluster=0, limit=200)
    assert one["total_matching"] == one["cluster_counts"][0] and one["n_eligible"] == 16
    assert all(r["cluster"] == 0 for r in one["rows"])
    for typed in (
        "şırnak",
        "ŞIRNAK",
        "sirnak",
        "SİRNAK",
    ):  # Turkish case and diacritics fold together
        hit = members(svc, aid, query=typed, label_column="name")
        assert [r["ordinal"] for r in hit["rows"]] == [9], typed
    agri = members(svc, aid, query="AGRI", label_column="name")
    assert [r["ordinal"] for r in agri["rows"]] == [12]
    assert members(svc, aid, query="7", limit=200)["rows"][0]["ordinal"] == 7  # ordinal search
    assert members(svc, aid, query="zzz", label_column="name")["total_matching"] == 0
    for bad in ({"limit": 0}, {"limit": 201}, {"offset": -1}, {"cluster": 3}, {"scope": "x"},
                {"query": "a" * 201}, {"label_column": "nope"}):  # fmt: skip
        with pytest.raises(ServiceError) as err:
            members(svc, aid, **bad)
        assert err.value.code in {"invalid_params"}


def test_duplicate_missing_labels_are_never_keys(svc: Service, tmp_path: Path) -> None:
    f = write_csv(tmp_path / "d.csv", ["name", "x", "y"],
                  [["A", 1, 1], ["A", 1.1, 1.1], [None, 1.2, 1], ["B", 9, 9], ["B", 9.1, 9],
                   ["", 9.2, 9.1]])  # fmt: skip
    ds = load(svc, f, profile(name="text", x="numeric", y="numeric"))
    plan = {"operation": "cluster", "features": ["x", "y"], "k": 2, "seed": 3}
    out = confirm(svc, ds["dataset_id"], preview(svc, ds["dataset_id"], plan))
    page = members(svc, out["analysis_id"], label_column="name", limit=200)
    assert [r["ordinal"] for r in page["rows"]] == [1, 2, 3, 4, 5, 6]  # one entry per source row
    labels = [r["label"] for r in page["rows"]]
    assert labels.count("A") == 2 and labels.count("B") == 2 and labels.count(None) == 2


def test_saved_result_shows_authoritative_assignments_without_the_file(
    svc: Service, tmp_path: Path
) -> None:
    _, out = cluster_fixture(svc, tmp_path)
    fresh = Service(data_dir=tmp_path / "data")
    saved = fresh.dispatch("open_saved", {"result_sha256": out["result_sha256"]})
    assert saved["dataset_loaded"] is None
    page = members(fresh, saved["analysis_id"], limit=200)
    assert page["dataset_loaded"] is False and page["columns"] == []
    assert [r["cluster"] for r in page["rows"]] == out["core"]["result"]["assignments"]
    assert all("label" not in r and "features" not in r for r in page["rows"])
    with pytest.raises(ServiceError) as err:
        members(fresh, saved["analysis_id"], label_column="name")
    assert err.value.code == "dataset_not_loaded"


def test_corrupt_cluster_arrays_are_refused() -> None:
    base = {
        "operation": "cluster",
        "result": {
            "k": 2, "n_rows_total": 4, "n_eligible": 3, "n_excluded": 1,
            "eligible_row_ordinals": [1, 2, 4], "assignments": [0, 1, 1],
            "clusters": [{"size": 1}, {"size": 2}],
        },
    }  # fmt: skip
    assert validated_cluster_arrays(base)[2:] == (4, 2)

    def broken(**changes: Any) -> dict[str, Any]:
        c = json.loads(json.dumps(base))
        c["result"].update(changes)
        return c

    for corrupt in (
        broken(assignments=[0, 1]),                      # length
        broken(eligible_row_ordinals=[1, 1, 4]),         # duplicate ordinal
        broken(eligible_row_ordinals=[1, 2, 5]),         # out of bounds
        broken(eligible_row_ordinals=[2, 1, 4]),         # not increasing
        broken(assignments=[0, 1, 2]),                   # cluster id outside 0..k-1
        broken(clusters=[{"size": 2}, {"size": 1}]),     # sizes disagree with assignments
        broken(n_excluded=2),                            # counts disagree
    ):  # fmt: skip
        with pytest.raises(DisplayOpError) as err:
            validated_cluster_arrays(corrupt)
        assert err.value.code == "cluster_result_invalid"
    with pytest.raises(DisplayOpError) as err:
        validated_cluster_arrays({"operation": "relate", "result": {}})
    assert err.value.code == "not_cluster"


def test_membership_pages_a_large_result_without_sending_the_dataset(
    svc: Service, tmp_path: Path
) -> None:
    rng = np.random.default_rng(11)
    pts = np.concatenate([rng.normal(0, 1, (1500, 2)), rng.normal(8, 1, (1500, 2))])
    f = write_csv(
        tmp_path / "big.csv", ["x", "y"], [[round(float(a), 5), round(float(b), 5)] for a, b in pts]
    )
    ds = load(svc, f, profile(x="numeric", y="numeric"))
    out = confirm(svc, ds["dataset_id"], preview(svc, ds["dataset_id"],
                  {"operation": "cluster", "features": ["x", "y"], "k": 2, "seed": 5}))  # fmt: skip
    page = members(svc, out["analysis_id"], offset=2900, limit=200)
    assert page["total_matching"] == 3000 and len(page["rows"]) == 100
    assert sum(page["cluster_counts"]) == 3000
    assert len(json.dumps(page)) < 100_000  # a page, never the dataset


def test_members_do_not_change_the_result_or_the_passport_path(
    svc: Service, tmp_path: Path
) -> None:
    _, out = cluster_fixture(svc, tmp_path)
    before = (out["result_sha256"], json.dumps(out["core"], sort_keys=True))
    members(svc, out["analysis_id"], limit=200, label_column="name")
    again = svc.dispatch("get_analysis", {"analysis_id": out["analysis_id"]})
    assert (again["result_sha256"], json.dumps(again["core"], sort_keys=True)) == before
    created = svc.dispatch("create_passport", {"analysis_id": out["analysis_id"]})
    assert created["passport"]["matches_confirmed_result"] is True
    assert created["result_sha256"] == out["result_sha256"]


# --------------------------------------------------------------------------- eligibility preview

GAPS = [  # overlapping and disjoint missingness, a constant column, an all-missing column
    # key,  a,    b,    c,    const, none
    ["g1", 1.0, 2.0, 3.0, 4.0, None],
    ["g1", None, 2.5, 3.5, 4.0, None],
    ["g2", 2.0, None, 4.5, 4.0, None],
    ["g2", None, None, 5.5, 4.0, None],
    [None, 3.0, 3.0, None, 4.0, None],
    ["g3", 3.5, 3.5, 6.0, 4.0, None],
    ["g3", 4.0, None, 6.5, 4.0, None],
    ["g1", 5.0, 5.0, None, 4.0, None],
    [None, None, None, None, 4.0, None],
    ["g2", 6.0, 6.5, 7.0, 4.0, None],
    ["g3", 7.0, 7.5, 8.0, 4.0, None],
    ["g1", 8.0, 8.5, 9.0, 4.0, None],
]  # fmt: skip
KINDS = {
    "key": "text",
    "a": "numeric",
    "b": "numeric",
    "c": "numeric",
    "const": "numeric",
    "none": "numeric",
}


def gap_dataset(svc: Service, tmp_path: Path) -> str:
    f = write_csv(tmp_path / "gaps.csv", list(KINDS), GAPS)
    return load(svc, f, profile(**KINDS))["dataset_id"]


def eligibility(svc: Service, did: str, view: dict[str, Any]) -> dict[str, Any]:
    return svc.dispatch(
        "preview_eligibility",
        {"dataset_id": did, "token": view["token"], "digest": view["confirmation_digest"]},
    )


@pytest.mark.parametrize(
    ("x", "y"), [("a", "b"), ("a", "c"), ("b", "none"), ("a", "const"), ("const", "c")]
)
def test_relate_preview_matches_the_core_result(
    svc: Service, tmp_path: Path, x: str, y: str
) -> None:
    did = gap_dataset(svc, tmp_path)
    view = preview(svc, did, {"operation": "relate", "x": x, "y": y, "method": "pearson"})
    pre = eligibility(svc, did, view)
    assert pre["exact"] is True and pre["unit"] == "rows" and pre["operation"] == "relate"
    res = confirm(svc, did, view)["core"]["result"]
    assert (pre["n_total"], pre["n_used"], pre["n_excluded"]) == (
        res["n_rows_total"], res["n_used"], res["n_excluded"])  # fmt: skip
    reasons = {r["code"]: r["n"] for r in pre["reasons"]}
    assert reasons == {
        "missing_x_only": res["excluded_missing_x_only"],
        "missing_y_only": res["excluded_missing_y_only"],
        "missing_both": res["excluded_missing_both"],
    }
    assert pre["n_excluded"] == sum(
        reasons.values()
    )  # the union of missing rows, never a sum of cells


def test_zero_eligible_relate_is_reported_before_confirmation(svc: Service, tmp_path: Path) -> None:
    did = gap_dataset(svc, tmp_path)
    view = preview(svc, did, {"operation": "relate", "x": "a", "y": "none", "method": "pearson"})
    pre = eligibility(svc, did, view)
    assert (pre["n_used"], pre["n_excluded"]) == (0, 12)
    assert confirm(svc, did, view)["core"]["result"]["n_used"] == 0


@pytest.mark.parametrize("features", [["a", "b"], ["a", "b", "c"]])
def test_cluster_preview_matches_the_core_result(
    svc: Service, tmp_path: Path, features: list[str]
) -> None:
    did = gap_dataset(svc, tmp_path)
    view = preview(svc, did, {"operation": "cluster", "features": features, "k": 2, "seed": 1})
    pre = eligibility(svc, did, view)
    res = confirm(svc, did, view)["core"]["result"]
    assert (pre["n_total"], pre["n_used"], pre["n_excluded"]) == (
        res["n_rows_total"], res["n_eligible"], res["n_excluded"])  # fmt: skip
    assert pre["rule"].startswith("complete cases") and pre["enough_rows"] is True
    assert [p["column"] for p in pre["per_column"]] == features


def test_cluster_preview_with_a_constant_feature_counts_rows_and_the_core_refuses(
    svc: Service, tmp_path: Path
) -> None:
    did = gap_dataset(svc, tmp_path)
    view = preview(svc, did, {"operation": "cluster", "features": ["a", "const"], "k": 2})
    pre = eligibility(svc, did, view)
    assert (pre["n_used"], pre["n_excluded"]) == (9, 3)  # the preview counts rows, not validity
    with pytest.raises(AxiomError) as err:
        confirm(svc, did, view)
    assert err.value.code == "constant_feature"


def test_cluster_preview_flags_too_few_rows_and_the_core_agrees(
    svc: Service, tmp_path: Path
) -> None:
    did = gap_dataset(svc, tmp_path)
    view = preview(svc, did, {"operation": "cluster", "features": ["a", "none"], "k": 2})
    pre = eligibility(svc, did, view)
    assert pre["n_used"] == 0 and pre["enough_rows"] is False
    with pytest.raises(AxiomError) as err:
        confirm(svc, did, view)
    assert err.value.code == "too_few_rows"


@pytest.mark.parametrize("measure", ["a", "b", "c", "const", "none"])
def test_compare_preview_separates_missing_keys_from_missing_measures(
    svc: Service, tmp_path: Path, measure: str
) -> None:
    did = gap_dataset(svc, tmp_path)
    view = preview(svc, did, {"operation": "compare", "group_by": "key", "measure": measure})
    pre = eligibility(svc, did, view)
    res = confirm(svc, did, view)["core"]["result"]
    assert pre["n_excluded"] == res["n_missing_group_key"] == 2  # rows without a group value
    assert pre["n_used"] == res["n_rows_total"] - res["n_missing_group_key"]
    assert pre["n_groups"] == res["n_groups"]
    assert pre["n_measure_missing"] == sum(g["n_missing"] for g in res["groups"])
    assert pre["n_measure_valid"] == sum(
        g["n_valid"] for g in res["groups"]
    )  # separate denominators


def test_inspect_preview_counts_cells_per_column_and_leaves_no_rows_out(
    svc: Service, tmp_path: Path
) -> None:
    did = gap_dataset(svc, tmp_path)
    view = preview(svc, did, {"operation": "inspect", "columns": ["a", "key", "none"]})
    pre = eligibility(svc, did, view)
    res = confirm(svc, did, view)["core"]["result"]
    assert pre["unit"] == "cells" and "n_excluded" not in pre  # no invented listwise exclusion
    assert [(c["column"], c["n_valid"], c["n_missing"]) for c in pre["columns"]] == [
        (c["name"], c["n_valid"], c["n_missing"]) for c in res["columns"]]  # fmt: skip


def test_preview_runs_nothing_and_leaves_the_guard_untouched(svc: Service, tmp_path: Path) -> None:
    did = gap_dataset(svc, tmp_path)
    view = preview(svc, did, {"operation": "relate", "x": "a", "y": "b", "method": "pearson"})
    before = (len(svc._analyses), svc._latest_view, dict(svc._views[view["token"]]))
    for _ in range(3):
        eligibility(svc, did, view)
    assert (len(svc._analyses), svc._latest_view, svc._views[view["token"]]) == before
    out = confirm(svc, did, view)  # still confirmable exactly once with the same digest
    assert out["provenance"] == "executed"
    with pytest.raises(GuardError) as err:
        confirm(svc, did, view)
    assert err.value.code == "preview_consumed"
    with pytest.raises(ServiceError) as stale:
        eligibility(svc, did, view)  # a consumed preview has no preview any more
    assert stale.value.code == "preview_not_current"


def test_preview_is_bound_to_the_current_preview_digest_and_dataset(
    svc: Service, tmp_path: Path
) -> None:
    did = gap_dataset(svc, tmp_path)
    one = preview(svc, did, {"operation": "relate", "x": "a", "y": "b", "method": "pearson"})
    forged = {**one, "confirmation_digest": "0" * 64}
    with pytest.raises(ServiceError) as err:
        eligibility(svc, did, forged)
    assert err.value.code == "digest_mismatch"
    for params in ({"dataset_id": did, "token": one["token"], "digest": one["confirmation_digest"],
                    "plan": {"operation": "inspect", "columns": ["a"]}},  # a client-supplied plan
                   {"dataset_id": did, "token": one["token"]}):  # fmt: skip
        with pytest.raises(ServiceError) as bad:
            svc.dispatch("preview_eligibility", params)
        assert bad.value.code in {"invalid_params", "preview_not_current"}
    two = preview(svc, did, {"operation": "relate", "x": "a", "y": "c", "method": "pearson"})
    with pytest.raises(ServiceError) as superseded:
        eligibility(svc, did, one)  # a newer preview supersedes the older one
    assert superseded.value.code == "preview_not_current"
    assert eligibility(svc, did, two)["n_used"] > 0
    other = write_csv(tmp_path / "other.csv", ["a"], [[1], [2]])
    load(svc, other, profile(a="numeric"))  # activating another dataset makes every preview stale
    with pytest.raises(ServiceError) as moved:
        eligibility(svc, did, two)
    assert moved.value.code in {"dataset_not_active", "preview_not_current"}


# -------------------------------------------------------------------- reopen the matching file


def saved_result(tmp_path: Path) -> tuple[Path, Path, dict[str, Any], dict[str, Any]]:
    csv = write_csv(tmp_path / "src.csv", ["a", "b", "label"],
                    [[i, (i * i) % 11 + 1, f"r{i}"] for i in range(1, 21)])  # fmt: skip
    prof = profile(a="numeric", b="numeric", label="text")
    first = Service(data_dir=tmp_path / "data")
    did = load(first, csv, prof)["dataset_id"]
    out = confirm(first, did, preview(first, did,
                  {"operation": "relate", "x": "a", "y": "b", "method": "spearman"}))  # fmt: skip
    return csv, tmp_path / "data", prof, out


def reopen(tmp_path: Path):
    csv, data, prof, out = saved_result(tmp_path)
    fresh = Service(data_dir=data)
    saved = fresh.dispatch("open_saved", {"result_sha256": out["result_sha256"]})
    return fresh, saved, csv, prof, out


def link(svc: Service, aid: str, path: Path, prof: dict[str, Any]) -> dict[str, Any]:
    return svc.dispatch(
        "load_matching_dataset", {"analysis_id": aid, "path": str(path), "profile": prof}
    )


def test_matching_file_links_without_activating_or_recomputing(tmp_path: Path) -> None:
    svc, saved, csv, prof, out = reopen(tmp_path)
    assert saved["dataset_loaded"] is None
    with pytest.raises(ServiceError) as err:
        svc.dispatch("plot_data", {"analysis_id": saved["analysis_id"]})
    assert err.value.code == "dataset_not_loaded"
    done = link(svc, saved["analysis_id"], csv, prof)
    assert done["linked"] is True and done["already_open"] is False
    assert svc._active is None and svc._guard is None  # linking never activates anything
    again = svc.dispatch("get_analysis", {"analysis_id": saved["analysis_id"]})
    assert again["dataset_loaded"] == done["dataset"]["dataset_id"]
    assert again["result_sha256"] == out["result_sha256"] and again["core"] == out["core"]
    assert again["provenance"] == "saved_file" and again["compute_seconds"] is None
    plot = svc.dispatch("plot_data", {"analysis_id": saved["analysis_id"]})
    assert plot["kind"] == "scatter" and plot["n_used"] == 20
    twice = link(svc, saved["analysis_id"], csv, prof)
    assert twice["already_open"] is True and len(svc._datasets) == 1
    with pytest.raises(
        ServiceError
    ) as pp:  # no fabricated history: a passport needs the live source
        svc.dispatch("create_passport", {"analysis_id": saved["analysis_id"]})
    assert pp.value.code == "passport_needs_source"


def test_linking_keeps_the_current_unrelated_dataset_active(tmp_path: Path) -> None:
    svc, saved, csv, prof, _ = reopen(tmp_path)
    other = write_csv(tmp_path / "other.csv", ["q"], [[1], [2], [3]])
    cur = load(svc, other, profile(q="numeric"))
    view = preview(svc, cur["dataset_id"], {"operation": "inspect", "columns": ["q"]})
    link(svc, saved["analysis_id"], csv, prof)
    assert svc._active == cur["dataset_id"]
    assert confirm(svc, cur["dataset_id"], view)["provenance"] == "executed"  # preview survived


@pytest.mark.parametrize(
    "case", ["altered_value", "reordered_rows", "crlf_bytes", "wrong_kind", "wrong_file"]
)
def test_wrong_files_are_refused_and_bind_nothing(tmp_path: Path, case: str) -> None:
    svc, saved, csv, prof, out = reopen(tmp_path)
    text = csv.read_bytes().decode()
    path, use = tmp_path / "wrong.csv", prof
    if case == "altered_value":
        path.write_text(text.replace("r7", "r8", 1))  # same name and schema, different content
    elif case == "reordered_rows":
        lines = text.splitlines()
        path.write_text("\n".join([lines[0], lines[2], lines[1], *lines[3:]]) + "\n")
    elif case == "crlf_bytes":
        path.write_bytes(text.replace("\n", "\r\n").encode())  # same values, different bytes
    elif case == "wrong_kind":
        path.write_bytes(text.encode())
        use = profile(a="numeric", b="text", label="text")  # parsed another way
    else:
        path.write_text("a,b,label\n1,2,x\n")
    with pytest.raises(ServiceError) as err:
        link(svc, saved["analysis_id"], path, use)
    assert err.value.code == "dataset_mismatch"
    assert len(svc._datasets) == 0 and svc._active is None
    unchanged = svc.dispatch("get_analysis", {"analysis_id": saved["analysis_id"]})
    assert (
        unchanged["dataset_loaded"] is None and unchanged["result_sha256"] == out["result_sha256"]
    )
    if (
        case == "crlf_bytes"
    ):  # the logical (typed) content is equal, the raw bytes are not: still refused
        assert (
            err.value.details["logical_matches"] is True
            and err.value.details["raw_matches"] is False
        )
    if case == "altered_value":
        assert (
            err.value.details["logical_matches"] is False
            and err.value.details["raw_matches"] is False
        )


def test_failed_or_cancelled_import_leaves_the_saved_result_alone(tmp_path: Path) -> None:
    svc, saved, csv, prof, out = reopen(tmp_path)
    for params in (
        {
            "analysis_id": saved["analysis_id"],
            "path": str(tmp_path / "missing.csv"),
            "profile": prof,
        },
        {"analysis_id": "nope", "path": str(csv), "profile": prof},
        {"analysis_id": saved["analysis_id"], "path": str(csv)},  # no profile: nothing is guessed
    ):
        with pytest.raises((ServiceError, AxiomError, KeyError)):
            svc.dispatch("load_matching_dataset", params)
    assert len(svc._datasets) == 0
    assert (
        svc.dispatch("get_analysis", {"analysis_id": saved["analysis_id"]})["dataset_loaded"]
        is None
    )


def test_multiple_datasets_only_the_matching_one_is_linked(tmp_path: Path) -> None:
    svc, saved, csv, prof, _ = reopen(tmp_path)
    decoy = write_csv(tmp_path / "decoy.csv", ["a", "b", "label"], [[1, 1, "z"], [2, 2, "y"]])
    dec = load(svc, decoy, profile(a="numeric", b="numeric", label="text"))
    done = link(svc, saved["analysis_id"], csv, prof)
    now = svc.dispatch("get_analysis", {"analysis_id": saved["analysis_id"]})
    assert now["dataset_loaded"] == done["dataset"]["dataset_id"] != dec["dataset_id"]


def test_the_exact_file_bytes_are_what_the_saved_hash_names(tmp_path: Path) -> None:
    svc, saved, csv, prof, out = reopen(tmp_path)
    assert hashlib.sha256(csv.read_bytes()).hexdigest() == out["core"]["inputs"]["raw_sha256"]
    link(svc, saved["analysis_id"], csv, prof)


# ----------------------------------------------------------------------------------- axis domains


def test_log_eligibility_covers_every_value_not_only_the_drawn_sample(
    svc: Service, tmp_path: Path
) -> None:
    n = 6000  # more than the 2000 drawn points
    rows = [[i + 1, 10.0 + i] for i in range(n)]
    rows[n - 1][1] = 0.0  # a single non-positive value the stride sample does not draw
    rows[3][0] = -2  # and a negative one on the other axis
    f = write_csv(tmp_path / "pos.csv", ["x", "y"], rows)
    ds = load(svc, f, profile(x="numeric", y="numeric"))
    out = confirm(svc, ds["dataset_id"], preview(svc, ds["dataset_id"],
                  {"operation": "relate", "x": "x", "y": "y", "method": "pearson"}))  # fmt: skip
    plot = svc.dispatch("plot_data", {"analysis_id": out["analysis_id"]})
    assert plot["sampled"] is True and all(
        p[1] > 0 for p in plot["points"]
    )  # the sample looks fine
    dom = plot["domain"]
    assert dom["y"]["log_ok"] is False and dom["y"]["n_non_positive"] == 1
    assert dom["y"]["reason"] == "non_positive_values" and dom["y"]["min"] == 0.0
    assert dom["x"]["log_ok"] is False and dom["x"]["min"] == -2.0
    assert out["core"]["result"]["n_used"] == n  # the result itself is untouched


def test_positive_extreme_and_constant_axes_are_log_eligible(svc: Service, tmp_path: Path) -> None:
    f = write_csv(tmp_path / "p.csv", ["x", "y"],
                  [["1e-300", 5], ["1e300", 5], [1, 5], [10, 5]])  # fmt: skip
    ds = load(svc, f, profile(x="numeric", y="numeric"))
    out = confirm(svc, ds["dataset_id"], preview(svc, ds["dataset_id"],
                  {"operation": "relate", "x": "x", "y": "y", "method": "spearman"}))  # fmt: skip
    dom = svc.dispatch("plot_data", {"analysis_id": out["analysis_id"]})["domain"]
    assert dom["x"]["log_ok"] is True and dom["x"]["min"] == 1e-300 and dom["x"]["max"] == 1e300
    assert dom["y"]["log_ok"] is True and dom["y"]["min"] == dom["y"]["max"] == 5.0


def test_cluster_axis_domain_includes_the_centroids_and_only_eligible_rows(
    svc: Service, tmp_path: Path
) -> None:
    rows = [[i + 1, 5 + (i % 4), 100 + i] for i in range(40)]
    rows.append(
        [41, -9, None]
    )  # excluded from the clustering: its negative value is not represented
    f = write_csv(tmp_path / "cl.csv", ["id", "x", "y"], rows)
    ds = load(svc, f, profile(id="numeric", x="numeric", y="numeric"))
    out = confirm(svc, ds["dataset_id"], preview(svc, ds["dataset_id"],
                  {"operation": "cluster", "features": ["x", "y"], "k": 2, "seed": 1}))  # fmt: skip
    plot = svc.dispatch("plot_data", {"analysis_id": out["analysis_id"]})
    assert plot["domain"]["x"]["log_ok"] is True and plot["domain"]["x"]["min"] == 5.0
    assert plot["domain"]["y"]["log_ok"] is True and plot["domain"]["x"]["n"] == 40


# ------------------------------------------------------------- protected identities stay identical

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "synthetic_regions.csv"
EXAMPLE_PROFILE = profile(
    region_id="text",
    macro_region="text",
    gdp_per_capita="numeric",
    unemployment_rate="numeric",
    education_years="numeric",
    household_income="numeric",
)
PLANS = {
    "inspect": {"operation": "inspect", "columns": ["gdp_per_capita", "education_years"]},
    "relate": {
        "operation": "relate",
        "x": "education_years",
        "y": "gdp_per_capita",
        "method": "pearson",
    },
    "compare": {"operation": "compare", "group_by": "macro_region", "measure": "gdp_per_capita"},
    "cluster": {"operation": "cluster", "features": ["gdp_per_capita", "education_years"], "k": 3},
}  # fmt: skip


@pytest.mark.parametrize("operation", list(PLANS))
def test_display_projections_leave_result_plan_passport_and_replay_identities_unchanged(
    svc: Service, operation: str
) -> None:
    from axiom import ColumnSpec, CsvProfile, load_csv, parse_plan_json
    from axiom import run as core_run

    direct = core_run(
        load_csv(
            EXAMPLE, CsvProfile(columns=tuple(ColumnSpec(**c) for c in EXAMPLE_PROFILE["columns"]))
        ),
        parse_plan_json(json.dumps({"schema_version": "axiom.plan/1", **PLANS[operation]})),
    )
    did = load(svc, EXAMPLE, EXAMPLE_PROFILE)["dataset_id"]
    view = preview(svc, did, PLANS[operation])
    eligibility(svc, did, view)  # read-only, before the confirmation
    out = confirm(svc, did, view)
    assert out["result_sha256"] == direct.result_sha256 and out["core"] == direct.core
    assert out["core"]["inputs"]["plan_sha256"] == view["plan_sha256"]
    for column in ("gdp_per_capita", "education_years"):
        hist(svc, did, column)
    if operation != "compare":  # Compare has no plot
        svc.dispatch("plot_data", {"analysis_id": out["analysis_id"]})
    if operation == "cluster":
        members(svc, out["analysis_id"], limit=200, label_column="region_id")
        members(svc, out["analysis_id"], scope="excluded")
    again = svc.dispatch("get_analysis", {"analysis_id": out["analysis_id"]})
    assert again["result_sha256"] == direct.result_sha256 and again["core"] == direct.core
    created = svc.dispatch("create_passport", {"analysis_id": out["analysis_id"]})
    assert created["passport"]["matches_confirmed_result"] is True
    assert created["passport"]["identity"]["result_sha256"] == direct.result_sha256
    replayed = svc.dispatch("replay_passport", {"analysis_id": out["analysis_id"]})
    assert replayed["passport"]["replays"][-1]["verdict"] == "exact_match"
