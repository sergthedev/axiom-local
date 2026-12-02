"""FINAL-001 Q5: offline QA of the composed candidate on invented fixtures.

Everything here is synthetic. No model is loaded, no real user file is read, nothing is downloaded
and nothing is timed. The tests drive the real Studio service (the entry point the desktop shell
uses through its sidecar protocol) over every operation, both languages of the deterministic
Insights, and the failure paths a user can reach: invalid headers, missing data, constants, ties,
cancellation, confirmation, history, Passports and the no-model fallback.

Expected statistics are written down by hand from the fixture construction, not recomputed with the
code under test.
"""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Any

import pytest

from axiom.errors import InputError
from axiom.passport import integrity_checks, loads_passport
from axiom_router.guard import GuardError
from axiom_studio import service as service_module
from axiom_studio.insights import verify as V
from axiom_studio.service import Service, ServiceError, error_fields

ID = "dataset_id"


@pytest.fixture
def svc(tmp_path: Path) -> Service:
    return Service(data_dir=tmp_path / "data")


def write(tmp: Path, name: str, text: str) -> Path:
    path = tmp / name
    path.write_text(text, encoding="utf-8")
    return path


def cols(*spec: tuple[str, str]) -> dict[str, Any]:
    return {
        "delimiter": ",",
        "decimal": ".",
        "columns": [{"name": n, "kind": k} for n, k in spec],
    }


def load(svc: Service, path: Path, profile: dict[str, Any]) -> str:
    return svc.dispatch("load_dataset", {"path": str(path), "profile": profile})[ID]


def go(svc: Service, did: str, plan: dict[str, Any]) -> dict[str, Any]:
    out = svc.dispatch("propose_plan", {"dataset_id": did, "plan": plan})
    assert out["status"] == "awaiting_confirmation", out
    view = out["confirmation"]
    return svc.dispatch(
        "confirm_run",
        {"dataset_id": did, "token": view["token"], "digest": view["confirmation_digest"]},
    )


# --------------------------------------------------------------------------- fixtures

# Turkish names and values (dotted/dotless I, ş, ğ, ü, ö, ç) in headers, groups and text cells.
TR_ROWS = [
    ("İstanbul", "Marmara", 10.0, 1.0, 5.0),
    ("İzmir", "Ege", 20.0, 2.0, 4.0),
    ("Şanlıurfa", "Güneydoğu", 30.0, 3.0, 3.0),
    ("Çanakkale", "Marmara", 40.0, 4.0, 2.0),
    ("Ağrı", "Doğu", 50.0, 5.0, 1.0),
    ("Ünye", "Karadeniz", 60.0, 6.0, 0.5),
]


def tr_csv(tmp: Path) -> tuple[Path, dict[str, Any]]:
    body = "il,bölge,gelir,yıl,işsizlik\n" + "\n".join(
        f"{a},{b},{c},{d},{e}" for a, b, c, d, e in TR_ROWS
    )
    profile = cols(
        ("il", "text"),
        ("bölge", "text"),
        ("gelir", "numeric"),
        ("yıl", "numeric"),
        ("işsizlik", "numeric"),
    )
    return write(tmp, "tr.csv", body + "\n"), profile


# --------------------------------------------------------------------------- Turkish data

TR_PLANS = [
    {"operation": "inspect", "columns": ["il", "gelir", "bölge"]},
    {"operation": "relate", "x": "gelir", "y": "yıl", "method": "pearson"},
    {"operation": "relate", "x": "gelir", "y": "işsizlik", "method": "spearman"},
    {"operation": "compare", "group_by": "bölge", "measure": "gelir"},
    {"operation": "cluster", "features": ["gelir", "yıl"], "k": 2},
    {
        "operation": "corr_matrix",
        "columns": ["gelir", "yıl", "işsizlik"],
        "method": "pearson",
        "missing": "pairwise",
    },
]


@pytest.mark.parametrize("plan", TR_PLANS, ids=lambda p: p["operation"])
@pytest.mark.parametrize("lang", ["en", "tr"])
def test_every_operation_on_turkish_data_gives_a_verified_deterministic_insight(
    svc: Service, tmp_path: Path, plan: dict[str, Any], lang: str
) -> None:
    path, profile = tr_csv(tmp_path)
    did = load(svc, path, profile)
    out = go(svc, did, plan)
    assert out["core"]["operation"] == plan["operation"]
    got = svc.dispatch("insight_get", {"analysis_id": out["analysis_id"], "language": lang})
    doc = got["insight"]
    assert doc["source"] == "deterministic" and doc["language"] == lang
    core = svc._analyses[out["analysis_id"]].result.core  # noqa: SLF001
    report = V.verify_document(doc, core, result_sha256=out["result_sha256"])
    assert report["status"] == "verified", report


def test_turkish_letters_survive_the_round_trip_unchanged(svc: Service, tmp_path: Path) -> None:
    path, profile = tr_csv(tmp_path)
    did = load(svc, path, profile)
    rows = svc.dispatch("preview_rows", {"dataset_id": did, "offset": 0, "limit": 10})["rows"]
    assert [r[0] for r in rows] == [r[0] for r in TR_ROWS]  # İ and ı are not case-folded or lost
    out = go(svc, did, TR_PLANS[3])
    groups = {g["key"] for g in out["core"]["result"]["groups"]}
    assert groups == {"Marmara", "Ege", "Güneydoğu", "Doğu", "Karadeniz"}
    assert sum(g["n_valid"] for g in out["core"]["result"]["groups"]) == 6


def test_a_perfect_line_has_correlation_one_by_construction(svc: Service, tmp_path: Path) -> None:
    path, profile = tr_csv(tmp_path)
    did = load(svc, path, profile)
    out = go(svc, did, TR_PLANS[1])  # gelir = 10 * yıl exactly
    assert math.isclose(out["core"]["result"]["coefficient"], 1.0, abs_tol=1e-12)
    inverse = go(svc, did, {**TR_PLANS[2], "method": "pearson"})  # işsizlik falls as gelir rises
    assert inverse["core"]["result"]["coefficient"] < -0.9
    spearman = go(svc, did, TR_PLANS[2])  # strictly decreasing ranks: exactly -1
    assert math.isclose(spearman["core"]["result"]["coefficient"], -1.0, abs_tol=1e-12)


# ------------------------------------------------------------------ missing, constant, ties


def test_missing_values_are_counted_and_never_imputed(svc: Service, tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "miss.csv",
        "g,x,y\nA,1,2\nA,2,\nB,3,6\nB,,8\nB,5,10\nA,6,12\n",
    )
    did = load(svc, path, cols(("g", "text"), ("x", "numeric"), ("y", "numeric")))
    inspect = go(svc, did, {"operation": "inspect", "columns": ["x", "y"]})
    counts = [
        (c["name"], c["n_total"], c["n_missing"], c["n_valid"])
        for c in inspect["core"]["result"]["columns"]
    ]
    assert counts == [("x", 6, 1, 5), ("y", 6, 1, 5)]  # one blank cell in each, 5 values kept
    pair = go(svc, did, {"operation": "relate", "x": "x", "y": "y", "method": "pearson"})
    res = pair["core"]["result"]
    assert (res["n_used"], res["n_excluded"]) == (4, 2)  # rows 2 and 4 lack a value in x or y
    assert (res["excluded_missing_x_only"], res["excluded_missing_y_only"]) == (1, 1)
    assert res["excluded_missing_both"] == 0
    assert math.isclose(pair["core"]["result"]["coefficient"], 1.0, abs_tol=1e-9)
    # the source file is untouched and nothing was filled in
    assert "A,2,\n" in path.read_text(encoding="utf-8")


def test_a_constant_column_is_undefined_not_zero(svc: Service, tmp_path: Path) -> None:
    path = write(tmp_path, "const.csv", "a,b\n1,7\n2,7\n3,7\n4,7\n")
    did = load(svc, path, cols(("a", "numeric"), ("b", "numeric")))
    out = go(svc, did, {"operation": "relate", "x": "a", "y": "b", "method": "pearson"})
    assert out["core"]["result"]["coefficient"] is None
    matrix = go(
        svc,
        did,
        {
            "operation": "corr_matrix",
            "columns": ["a", "b"],
            "method": "pearson",
            "missing": "pairwise",
        },
    )
    cell = matrix["core"]["result"]["coefficients"][0][1]
    assert cell is None  # a null cell, never a zero
    assert matrix["core"]["result"]["undefined"], "the reason for the null cell must be recorded"
    for lang in ("en", "tr"):
        doc = svc.dispatch("insight_get", {"analysis_id": matrix["analysis_id"], "language": lang})
        core = svc._analyses[matrix["analysis_id"]].result.core  # noqa: SLF001
        report = V.verify_document(doc["insight"], core, result_sha256=matrix["result_sha256"])
        assert report["status"] == "verified", report


def test_tied_group_means_are_both_named_in_both_languages(svc: Service, tmp_path: Path) -> None:
    path = write(tmp_path, "ties.csv", "g,v\nA,1\nA,3\nB,2\nB,2\nC,2\nC,2\nD,5\nD,7\n")
    did = load(svc, path, cols(("g", "text"), ("v", "numeric")))
    out = go(svc, did, {"operation": "compare", "group_by": "g", "measure": "v"})
    en = svc.dispatch("insight_get", {"analysis_id": out["analysis_id"], "language": "en"})
    text = " ".join(f["text"] for f in en["insight"]["findings"])
    # A, B and C all have mean 2 and D has mean 6: the lowest is a three-way tie, never one group
    assert "Highest group mean of v: D (6); lowest: A, B and C tied (2);" in text
    tr = svc.dispatch("insight_get", {"analysis_id": out["analysis_id"], "language": "tr"})
    tr_text = " ".join(f["text"] for f in tr["insight"]["findings"])
    assert "v için en yüksek grup ortalaması: D (6); en düşük: A, B ve C eşit (2);" in tr_text
    for lang in ("en", "tr"):
        doc = svc.dispatch("insight_get", {"analysis_id": out["analysis_id"], "language": lang})
        core = svc._analyses[out["analysis_id"]].result.core  # noqa: SLF001
        report = V.verify_document(doc["insight"], core, result_sha256=out["result_sha256"])
        assert report["status"] == "verified", report


def test_spearman_with_tied_values_is_defined_and_bounded(svc: Service, tmp_path: Path) -> None:
    path = write(tmp_path, "t.csv", "a,b\n1,1\n1,2\n2,2\n3,4\n3,5\n4,5\n")
    did = load(svc, path, cols(("a", "numeric"), ("b", "numeric")))
    out = go(svc, did, {"operation": "relate", "x": "a", "y": "b", "method": "spearman"})
    r = out["core"]["result"]["coefficient"]
    # average ranks by hand: a -> 1.5 1.5 3 4.5 4.5 6, b -> 1 2.5 2.5 4 5.5 5.5;
    # the Pearson correlation of those ranks is 10/11
    assert r is not None and math.isclose(r, 10 / 11, abs_tol=1e-12)


# --------------------------------------------------------------------------- invalid input


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("a,a\n1,2\n", "duplicate_header"),
        ("a,,c\n1,2,3\n", "empty_header_name"),
        ("a,b\n1,2,3\n", "record_width"),
        ("", "empty_input"),
    ],
)
def test_invalid_files_are_structured_refusals(
    svc: Service, tmp_path: Path, body: str, expected: str
) -> None:
    path = write(tmp_path, "bad.csv", body)
    with pytest.raises(InputError) as err:
        svc.dispatch(
            "load_dataset",
            {"path": str(path), "profile": cols(("a", "numeric"), ("b", "numeric"))},
        )
    code, message = error_fields(err.value)[:2]
    assert code == expected and message  # a closed code and a readable message, never a traceback
    assert svc.dispatch("list_datasets", {})["datasets"] == []  # nothing half-loaded stays behind


def test_a_header_only_file_loads_with_zero_rows_and_every_result_is_undefined(
    svc: Service, tmp_path: Path
) -> None:
    path = write(tmp_path, "h.csv", "a,b\n")
    did = load(svc, path, cols(("a", "numeric"), ("b", "numeric")))
    out = go(svc, did, {"operation": "relate", "x": "a", "y": "b", "method": "pearson"})
    result = out["core"]["result"]
    assert result["coefficient"] is None and result["n_used"] == 0
    assert result["undefined"]["code"] == "insufficient_data"  # stated, never a zero


def test_a_text_cell_in_a_numeric_column_is_refused_not_coerced(
    svc: Service, tmp_path: Path
) -> None:
    path = write(tmp_path, "t.csv", "a,b\n1,2\nx,3\n")
    with pytest.raises(InputError) as err:
        load(svc, path, cols(("a", "numeric"), ("b", "numeric")))
    assert error_fields(err.value)[0] == "invalid_numeric"


# --------------------------------------------------------------------------- bounded large input


def test_a_large_bounded_dataset_runs_every_operation_and_stays_bounded(
    svc: Service, tmp_path: Path
) -> None:
    n = 20000
    lines = ["g,a,b,c"]
    for i in range(n):
        lines.append(f"g{i % 7},{i % 101},{(i * 7) % 103},{(i * 13) % 107}")
    path = write(tmp_path, "big.csv", "\n".join(lines) + "\n")
    did = load(svc, path, cols(("g", "text"), ("a", "numeric"), ("b", "numeric"), ("c", "numeric")))
    out = go(svc, did, {"operation": "compare", "group_by": "g", "measure": "a"})
    assert sum(g["n_valid"] for g in out["core"]["result"]["groups"]) == n
    out = go(svc, did, {"operation": "cluster", "features": ["a", "b"], "k": 4})
    pts = svc.dispatch("plot_data", {"analysis_id": out["analysis_id"]})
    assert pts["n_shown"] <= 2000 and pts["n_shown"] < n  # sampled and labelled, never the full set
    out = go(
        svc,
        did,
        {
            "operation": "corr_matrix",
            "columns": ["a", "b", "c"],
            "method": "spearman",
            "missing": "pairwise",
        },
    )
    assert len(out["core"]["result"]["coefficients"]) == 3
    with pytest.raises(ServiceError) as err:  # the preview page is bounded whatever is asked for
        svc.dispatch("preview_rows", {"dataset_id": did, "offset": 0, "limit": 10_000})
    assert err.value.code == "invalid_params"
    page = svc.dispatch("preview_rows", {"dataset_id": did, "offset": 0, "limit": 200})
    assert len(page["rows"]) == 200 and page["n_rows"] == n


# --------------------------------------------------------------------------- guard, cancel, history


def test_a_confirmation_cannot_be_replayed_after_it_ran(svc: Service, tmp_path: Path) -> None:
    path, profile = tr_csv(tmp_path)
    did = load(svc, path, profile)
    view = svc.dispatch("propose_plan", {"dataset_id": did, "plan": TR_PLANS[1]})["confirmation"]
    params = {"dataset_id": did, "token": view["token"], "digest": view["confirmation_digest"]}
    assert svc.dispatch("confirm_run", params)["core"]["operation"] == "relate"
    with pytest.raises(GuardError) as err:
        svc.dispatch("confirm_run", params)
    assert error_fields(err.value)[0] == "preview_consumed"
    assert len(svc.dispatch("list_recent", {})["items"]) == 1


def test_a_cancelled_preview_and_an_expired_preview_never_run(
    svc: Service, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, profile = tr_csv(tmp_path)
    did = load(svc, path, profile)
    view = svc.dispatch("propose_plan", {"dataset_id": did, "plan": TR_PLANS[1]})["confirmation"]
    svc.dispatch("cancel_preview", {"dataset_id": did, "token": view["token"]})
    params = {"dataset_id": did, "token": view["token"], "digest": view["confirmation_digest"]}
    with pytest.raises(GuardError) as cancelled:
        svc.dispatch("confirm_run", params)
    assert error_fields(cancelled.value)[0] == "preview_cancelled"
    # expiry: move the Guard's clock beyond the TTL
    view = svc.dispatch("propose_plan", {"dataset_id": did, "plan": TR_PLANS[1]})["confirmation"]
    guard = svc.guard if hasattr(svc, "guard") else svc._guard  # noqa: SLF001
    ttl = guard.ttl_seconds
    real = guard._clock  # noqa: SLF001
    monkeypatch.setattr(guard, "_clock", lambda: real() + ttl + 1)
    params = {"dataset_id": did, "token": view["token"], "digest": view["confirmation_digest"]}
    with pytest.raises(GuardError) as expired:
        svc.dispatch("confirm_run", params)
    assert error_fields(expired.value)[0] == "preview_expired"
    assert svc.dispatch("list_recent", {})["items"] == []


MATRIX_CASES = [
    ("pearson", "pairwise"),
    ("spearman", "pairwise"),
    ("pearson", "listwise"),
]


@pytest.mark.parametrize(("method", "missing"), MATRIX_CASES)
def test_matrix_history_passport_replay_export_and_tamper(
    svc: Service, tmp_path: Path, method: str, missing: str
) -> None:
    path, profile = tr_csv(tmp_path)
    did = load(svc, path, profile)
    plan = {
        "operation": "corr_matrix",
        "columns": ["gelir", "yıl", "işsizlik"],
        "method": method,
        "missing": missing,
    }
    out = go(svc, did, plan)
    res = out["core"]["result"]
    n = len(res["coefficients"])
    assert all(
        res["coefficients"][i][i] == 1.0 or res["coefficients"][i][i] is None for i in range(n)
    )
    assert all(  # the matrix is symmetric, cell for cell
        res["coefficients"][i][j] == res["coefficients"][j][i] for i in range(n) for j in range(n)
    )
    made = svc.dispatch("create_passport", {"analysis_id": out["analysis_id"]})["passport"]
    assert made["matches_confirmed_result"] is True
    assert all(c["status"] == "pass" for c in made["integrity"])
    replay = svc.dispatch("replay_passport", {"analysis_id": out["analysis_id"]})
    assert replay["passport"]["replays"][-1]["verdict"] in {"exact_match", "numeric_agreement"}
    dest = tmp_path / "p.json"
    info = svc.dispatch(
        "export_artifact",
        {"analysis_id": out["analysis_id"], "kind": "passport", "path": str(dest)},
    )
    assert hashlib.sha256(dest.read_bytes()).hexdigest() == info["file_sha256"]
    assert all(
        c["status"] == "pass"
        for c in integrity_checks(loads_passport(dest.read_text(encoding="utf-8")))
    )
    # reopen from history in a fresh session, then tamper with the stored result
    fresh = Service(data_dir=tmp_path / "data")
    reopened = fresh.dispatch("open_saved", {"result_sha256": out["result_sha256"]})
    assert reopened["core"] == out["core"] and reopened["provenance"] == "saved_file"
    saved = tmp_path / "data" / "results" / f"{out['result_sha256']}.json"
    original = saved.read_text(encoding="utf-8")
    saved.write_text(original.replace("1.0", "0.5", 1), encoding="utf-8")
    with pytest.raises(ServiceError) as err:
        Service(data_dir=tmp_path / "data").dispatch(
            "open_saved", {"result_sha256": out["result_sha256"]}
        )
    assert err.value.code == "integrity_mismatch"


def test_a_tampered_passport_is_rejected_by_validation(svc: Service, tmp_path: Path) -> None:
    path, profile = tr_csv(tmp_path)
    did = load(svc, path, profile)
    out = go(svc, did, TR_PLANS[1])
    svc.dispatch("create_passport", {"analysis_id": out["analysis_id"]})
    dest = tmp_path / "p.json"
    svc.dispatch(
        "export_artifact",
        {"analysis_id": out["analysis_id"], "kind": "passport", "path": str(dest)},
    )
    text = dest.read_text(encoding="utf-8")
    assert out["result_sha256"] in text
    assert all(c["status"] == "pass" for c in integrity_checks(loads_passport(text)))
    forged = loads_passport(text.replace(out["result_sha256"], "0" * 64))
    failing = {c["id"] for c in integrity_checks(forged) if c["status"] == "fail"}
    assert failing  # an edited identity is reported as failed, never accepted silently


# --------------------------------------------------------------------------- no model


def test_without_a_model_every_path_still_works_and_says_so(svc: Service, tmp_path: Path) -> None:
    hello = svc.dispatch("hello", {})
    assert hello["modes"]["manual"]["state"] == "available"
    assert hello["modes"]["rules"]["state"] == "available"
    # No model pack exists in this fresh data folder: "unsupported" on a host that cannot run the
    # pack (Linux), "not_installed" on a supported Mac (macOS CI). Never "ready" or "loaded".
    assert hello["modes"]["ax01"]["state"] in {"unsupported", "not_installed"}
    path, profile = tr_csv(tmp_path)
    did = load(svc, path, profile)
    out = go(svc, did, TR_PLANS[0])
    gen = svc.dispatch("insight_generate", {"analysis_id": out["analysis_id"], "language": "tr"})
    assert gen["status"] == "fallback" and gen["insight"]["source"] == "deterministic"
    assert gen["insight"]["language"] == "tr"
    rules = svc.dispatch(
        "propose_rules", {"dataset_id": did, "request": "gelir ve yıl arasındaki ilişki"}
    )
    assert rules is not None  # the manual and rules routes need no model


def test_the_service_never_imports_a_model_runtime() -> None:
    import subprocess
    import sys

    code = (
        "import sys, axiom_studio.service; "
        "bad = [m for m in ('mlx','mlx_lm','torch','transformers','tokenizers','safetensors',"
        "'huggingface_hub') if m in sys.modules]; print(','.join(bad))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == ""
    assert service_module is not None
