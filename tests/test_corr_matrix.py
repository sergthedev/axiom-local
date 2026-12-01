"""Correlation matrix (Issue #34): oracle, kernel identity, metamorphic, missingness, caps.

Criteria are the ones frozen in
``docs/evidence/experiments/EXP-014-corr-matrix-validation/PREREGISTRATION.md`` before any
measurement (IDs C1..C7, M1..M6, P1, P2, L1 below). Development seeds 0..119 only; the confirmation
seeds live in ``test_corr_matrix_confirmation.py``. Synthetic data only; no benchmark, no model.
"""

from __future__ import annotations

import copy
import math
import random
from decimal import Decimal
from fractions import Fraction

import numpy as np
import pytest
import scipy.stats

import axiom.plan as core_plan
from _helpers import make_dataset
from axiom import ComputationError, PlanError, parse_plan_object, run
from axiom.agreement import compare_cores
from axiom.kernels import MIN_PAIRS, correlate
from axiom.limits import DEFAULT_LIMITS
from axiom.ops_corr_matrix import psd_tolerance
from axiom.passport import result_problems
from axiom.passport_schema import RESULT_CORE, PassportError, validate_document
from corr_fixtures import crosscheck_family, family_general, family_ties, to_dataset
from oracles import average_ranks, exact_pearson_decimal, exact_spearman_decimal

ORACLE_ABS = Decimal("1e-12")  # C1 (ADR 0004)
PAIR_ABS = 2e-12  # M1-M3, M6: two conforming results (ADR 0008)
CROSS_ABS = 1e-9  # C7 (cross-check, not independence)
DEV_SEEDS = range(120)


def plan(columns, method="pearson", missing="pairwise"):
    return parse_plan_object(
        {
            "schema_version": "axiom.plan/1",
            "operation": "corr_matrix",
            "columns": list(columns),
            "method": method,
            "missing": missing,
        }
    )


def matrix(ds, columns, method="pearson", missing="pairwise", **kw):
    return run(ds, plan(columns, method, missing), **kw).core


# --------------------------------------------------------------------------- independent oracle


def cell_rows(columns, i, j, missing):
    n = len(columns[0])
    if missing == "listwise":
        return [r for r in range(n) if all(c[r] is not None for c in columns)]
    return [r for r in range(n) if columns[i][r] is not None and columns[j][r] is not None]


def oracle_cell(xs, ys, method):
    """(exact Decimal or None, reason) from exact arithmetic and the documented guards."""
    if len(xs) < MIN_PAIRS:
        return None, "insufficient_data"
    if min(xs) == max(xs) or min(ys) == max(ys):
        return None, "constant_input"
    if method == "pearson":
        return exact_pearson_decimal(xs, ys), None
    return exact_spearman_decimal(xs, ys), None


def check_against_oracle(names, columns, method, missing):
    """Run C1, C2, C4, C5, C6 for one fixture; return the largest absolute error seen."""
    ds = to_dataset(names, columns)
    core = matrix(ds, names, method, missing)
    res = core["result"]
    assert result_problems(core, DEFAULT_LIMITS) == []
    coef, n, und = res["coefficients"], res["n"], res["undefined"]
    p = len(names)
    worst = Decimal(0)
    for i in range(p):
        for j in range(p):
            # C5: exact symmetry of every matrix
            assert coef[i][j] == coef[j][i] and n[i][j] == n[j][i] and und[i][j] == und[j][i]
            rows = cell_rows(columns, i, j, missing)
            assert n[i][j] == len(rows)  # C6
            xs = [columns[i][r] for r in rows]
            ys = [columns[j][r] for r in rows]
            if i == j:  # C4
                if len(xs) < MIN_PAIRS:
                    assert coef[i][i] is None and und[i][i]["code"] == "insufficient_data"
                elif min(xs) == max(xs):
                    assert coef[i][i] is None and und[i][i]["code"] == "constant_input"
                else:
                    assert coef[i][i] == 1.0 and und[i][i] is None
                continue
            exact, reason = oracle_cell(xs, ys, method)
            if exact is None:  # C2
                assert coef[i][j] is None and und[i][j]["code"] == reason
            else:
                assert und[i][j] is None and coef[i][j] is not None
                err = abs(Decimal(coef[i][j]) - exact)
                assert err <= ORACLE_ABS, (names[i], names[j], coef[i][j], exact)  # C1
                worst = max(worst, err)
            # C3: bitwise the verified pair kernel on the same complete pairs
            assert coef[i][j] == correlate(xs, ys, method)[0]
    if missing == "listwise":
        kept = cell_rows(columns, 0, 0, "listwise")
        assert res["listwise"]["n_used"] == len(kept)
        assert res["listwise"]["n_excluded"] == len(columns[0]) - len(kept)
    else:
        assert res["listwise"] is None
    for c, col in zip(res["per_column"], columns, strict=True):
        assert c["n_valid"] == sum(v is not None for v in col)
    return worst


@pytest.mark.parametrize("method", ["pearson", "spearman"])
@pytest.mark.parametrize("missing", ["pairwise", "listwise"])
@pytest.mark.parametrize("family", [family_general, family_ties])
def test_c1_to_c6_every_cell_against_the_exact_oracle(family, missing, method) -> None:
    worst = Decimal(0)
    for seed in DEV_SEEDS:
        names, columns, _ = family(seed)
        worst = max(worst, check_against_oracle(names, columns, method, missing))
    assert worst <= ORACLE_ABS


@pytest.mark.parametrize("method", ["pearson", "spearman"])
def test_c3_pairwise_cells_equal_the_existing_relate_operation_bitwise(method) -> None:
    for seed in range(30):
        names, columns, _ = family_general(seed)
        ds = to_dataset(names, columns)
        res = matrix(ds, names, method, "pairwise")["result"]
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                rel = run(
                    ds,
                    parse_plan_object(
                        {
                            "schema_version": "axiom.plan/1",
                            "operation": "relate",
                            "x": names[i],
                            "y": names[j],
                            "method": method,
                        }
                    ),
                ).core["result"]
                assert res["coefficients"][i][j] == rel["coefficient"]
                assert res["n"][i][j] == rel["n_used"]
                if rel["undefined"] is None:
                    assert res["undefined"][i][j] is None
                else:
                    assert res["undefined"][i][j]["code"] == rel["undefined"]["code"]


@pytest.mark.parametrize("method", ["pearson", "spearman"])
def test_c7_cross_checks_with_scipy_and_numpy(method) -> None:
    for seed in DEV_SEEDS:
        names, columns, _ = crosscheck_family(seed)
        ds = to_dataset(names, columns)
        res = matrix(ds, names, method, "listwise")["result"]
        arr = np.array(columns, dtype=np.float64)
        ranked = [[float(r) for r in average_ranks(c)] for c in columns]
        ref = arr if method == "pearson" else np.array(ranked)
        np_matrix = np.corrcoef(ref)
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                c = res["coefficients"][i][j]
                if c is None:
                    continue
                fn = scipy.stats.pearsonr if method == "pearson" else scipy.stats.spearmanr
                sp = float(fn(arr[i], arr[j])[0])
                assert abs(c - sp) <= CROSS_ABS, (seed, i, j, c, sp)
                assert abs(c - float(np_matrix[i, j])) <= CROSS_ABS


# --------------------------------------------------------------------------- metamorphic


def _close(a, b, tol=PAIR_ABS):
    return (a is None and b is None) or (a is not None and b is not None and abs(a - b) <= tol)


@pytest.mark.parametrize("method", ["pearson", "spearman"])
@pytest.mark.parametrize("missing", ["pairwise", "listwise"])
def test_m1_column_permutation_permutes_the_matrix(method, missing) -> None:
    for seed in range(40):
        names, columns, _ = family_general(seed)
        ds = to_dataset(names, columns)
        base = matrix(ds, names, method, missing)["result"]
        perm = list(range(len(names)))
        random.Random(seed).shuffle(perm)
        moved = matrix(ds, [names[k] for k in perm], method, missing)["result"]
        for a, pa in enumerate(perm):
            for b, pb in enumerate(perm):
                assert _close(moved["coefficients"][a][b], base["coefficients"][pa][pb])
                assert moved["n"][a][b] == base["n"][pa][pb]


@pytest.mark.parametrize("method", ["pearson", "spearman"])
def test_m2_row_permutation_leaves_every_cell_within_tolerance(method) -> None:
    for seed in range(40):
        names, columns, _ = family_general(seed)
        order = list(range(len(columns[0])))
        random.Random(1000 + seed).shuffle(order)
        shuffled = [[c[r] for r in order] for c in columns]
        a = matrix(to_dataset(names, columns), names, method)["result"]
        b = matrix(to_dataset(names, shuffled), names, method)["result"]
        for i in range(len(names)):
            for j in range(len(names)):
                assert _close(a["coefficients"][i][j], b["coefficients"][i][j])
                assert a["n"][i][j] == b["n"][i][j]


def _integer_family(seed):
    rng = random.Random(seed)
    p, n = rng.randint(2, 6), rng.randint(3, 40)
    names = [f"k{i}" for i in range(p)]
    columns = [[None if rng.random() < 0.1 else float(rng.randint(-50, 50)) for _ in range(n)]
               for _ in range(p)]  # fmt: skip
    return names, columns


def test_m3_exact_positive_affine_maps_leave_pearson_unchanged_and_negation_flips_sign() -> None:
    for seed in range(60):
        names, columns = _integer_family(seed)
        base = matrix(to_dataset(names, columns), names)["result"]
        for scale, shift in ((4.0, 7.0), (0.25, -3.0), (-2.0, 5.0)):
            moved = copy.deepcopy(columns)
            moved[0] = [None if v is None else scale * v + shift for v in moved[0]]
            out = matrix(to_dataset(names, moved), names)["result"]
            sign = 1.0 if scale > 0 else -1.0
            for i in range(len(names)):
                for j in range(len(names)):
                    b, o = base["coefficients"][i][j], out["coefficients"][i][j]
                    flip = sign if (i == 0) != (j == 0) else 1.0
                    assert _close(o, None if b is None else flip * b)


def test_m4_strictly_increasing_transforms_leave_spearman_bitwise_unchanged() -> None:
    for seed in range(60):
        names, columns = _integer_family(seed)
        base = matrix(to_dataset(names, columns), names, "spearman")["result"]
        for fn in (lambda v: v**3, lambda v: 2 * v + 1):
            moved = copy.deepcopy(columns)
            moved[-1] = [None if v is None else fn(v) for v in moved[-1]]
            out = matrix(to_dataset(names, moved), names, "spearman")["result"]
            assert out["coefficients"] == base["coefficients"]
            assert out["undefined"] == base["undefined"]


@pytest.mark.parametrize("method", ["pearson", "spearman"])
def test_m5_a_duplicate_column_correlates_one_with_its_copy(method) -> None:
    for seed in range(40):
        names, columns, _ = family_general(seed)
        names2, columns2 = [*names, "copy"], [*columns, list(columns[0])]
        res = matrix(to_dataset(names2, columns2), names2, method)["result"]
        c = res["coefficients"][0][len(names)]
        if c is not None:
            assert abs(c - 1.0) <= 1e-12


@pytest.mark.parametrize("method", ["pearson", "spearman"])
def test_m6_duplicating_every_row_leaves_every_cell_within_tolerance(method) -> None:
    for seed in range(40):
        names, columns, _ = family_general(seed)
        doubled = [c + c for c in columns]
        a = matrix(to_dataset(names, columns), names, method)["result"]
        b = matrix(to_dataset(names, doubled), names, method)["result"]
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                if a["coefficients"][i][j] is not None:
                    assert _close(a["coefficients"][i][j], b["coefficients"][i][j])


# --------------------------------------------------------------------------- PSD diagnostic


def _not_psd_fixture():
    """Pairwise cells exactly +1, +1, -1: [[1,1,1],[1,1,-1],[1,-1,1]] has eigenvalue -1 (P1)."""
    a, b, c = [], [], []
    for v in (1.0, 2.0, 3.0, 4.0):  # a and b present, b == a
        a.append(v), b.append(v), c.append(None)
    for v in (1.0, 2.0, 3.0, 4.0):  # a and c present, c == a
        a.append(v), b.append(None), c.append(v)
    for v in (1.0, 2.0, 3.0, 4.0):  # b and c present, c == -b
        a.append(None), b.append(v), c.append(-v)
    return ["a", "b", "c"], [a, b, c]


def test_p1_pairwise_not_psd_fixture_is_classified_and_reported_unchanged() -> None:
    names, columns = _not_psd_fixture()
    core = matrix(to_dataset(names, columns), names, "pearson", "pairwise")
    res = core["result"]
    assert [[round(v, 12) for v in row] for row in res["coefficients"]] == [
        [1.0, 1.0, 1.0],
        [1.0, 1.0, -1.0],
        [1.0, -1.0, 1.0],
    ]
    psd = res["psd_diagnostic"]
    assert psd["status"] == "computed"
    assert psd["classification"] == "negative_eigenvalue_beyond_tolerance"
    assert abs(psd["min_eigenvalue"] + 1.0) <= 1e-9
    frob = float(np.linalg.norm(np.array(res["coefficients"])))
    assert psd["tolerance"] == psd_tolerance(3, frob)
    assert "not_positive_semidefinite" in {w["code"] for w in core["warnings"]}
    # Spearman on the same rows: ranks are a monotone image, so the same exact matrix.
    spear = matrix(to_dataset(names, columns), names, "spearman", "pairwise")["result"]
    assert spear["psd_diagnostic"]["classification"] == "negative_eigenvalue_beyond_tolerance"
    # Listwise: no row is complete, every cell undefined; no diagnostic, and nothing repaired.
    # (Review revision: undefined cells take precedence, so this is not "PSD by construction".)
    lw = matrix(to_dataset(names, columns), names, "pearson", "listwise")["result"]
    assert lw["listwise"]["n_used"] == 0
    assert lw["psd_diagnostic"]["reason"] == "matrix_has_undefined_cells"
    assert all(v is None for row in lw["coefficients"] for v in row)


def test_p2_diagnostic_classes_and_not_computed_reasons() -> None:
    assert psd_tolerance(3, 3.0) == 3e-12 + 9 * 2.0**-52 * 3.0
    names = ["x", "y", "z"]
    cols = [[1.0, 2.0, 3.0, 4.0, 5.0], [2.0, 1.0, 4.0, 3.0, 6.0], [5.0, 3.0, 4.0, 1.0, 2.0]]
    res = matrix(to_dataset(names, cols), names)["result"]
    assert res["psd_diagnostic"]["classification"] == "no_negative_eigenvalue_beyond_tolerance"
    # A duplicate column makes the exact matrix singular: the eigenvalue is 0 within tolerance.
    names2, cols2 = ["x", "y", "x2"], [cols[0], cols[1], list(cols[0])]
    res2 = matrix(to_dataset(names2, cols2), names2)["result"]
    assert res2["psd_diagnostic"]["classification"] == "inconclusive_within_tolerance"
    # An undefined cell: not computed, with the reason.
    cols3 = [cols[0], cols[1], [7.0] * 5]
    res3 = matrix(to_dataset(names, cols3), names)["result"]
    assert res3["psd_diagnostic"] == {
        "status": "not_computed",
        "reason": "matrix_has_undefined_cells",
        "min_eigenvalue": None,
        "tolerance": None,
        "classification": None,
    }


# --------------------------------------------------------------------------- D3 edge cases


def test_d3_all_missing_constant_small_and_single_value_columns() -> None:
    ds = make_dataset(
        "a,b,c,d,e\n1,,5,9,\n2,,5,8,\n3,,5,,\n4,,5,6,2\n",
        dict.fromkeys("abcde", "numeric"),
    )
    res = matrix(ds, list("abcde"))["result"]
    und, coef, n = res["undefined"], res["coefficients"], res["n"]
    assert coef[0][0] == 1.0 and und[0][0] is None
    assert und[1][1] == {"code": "insufficient_data", "columns": []} and n[1][1] == 0  # all missing
    assert und[0][1]["code"] == "insufficient_data" and n[0][1] == 0
    assert und[2][2] == {"code": "constant_input", "columns": ["c"]}  # constant
    assert und[0][2] == {"code": "constant_input", "columns": ["c"]}
    assert und[2][0] == {"code": "constant_input", "columns": ["c"]}
    assert n[0][3] == 3 and coef[0][3] is not None  # three complete pairs: defined
    assert und[4][4]["code"] == "insufficient_data" and n[4][4] == 1  # single value
    assert res["per_column"][1] == {"name": "b", "n_valid": 0, "n_missing": 4}


def test_d3_near_constant_and_extreme_magnitudes() -> None:
    base = 2.0**40
    near = [base + k * 2.0**-12 for k in range(6)]  # relative spread below 2**-40
    names = ["near", "big", "tiny", "plain"]
    big = [1e300 * v for v in (1.0, 2.0, 1.5, 3.0, 2.5, 4.0)]
    tiny = [1e-300 * v for v in (1.0, 2.0, 1.5, 3.0, 2.5, 4.0)]
    plain = [1.0, 2.0, 1.5, 3.0, 2.5, 4.0]
    columns = [near, big, tiny, plain]
    res = matrix(to_dataset(names, columns), names, "pearson")["result"]
    assert res["undefined"][0][0]["code"] == "near_constant_input"
    assert res["undefined"][0][3] == {"code": "near_constant_input", "columns": ["near"]}
    for i, j in ((1, 2), (1, 3), (2, 3)):  # scaled copies: exactly 1 in exact arithmetic
        exact = exact_pearson_decimal(columns[i], columns[j])
        assert abs(Decimal(res["coefficients"][i][j]) - exact) <= ORACLE_ABS
    spear = matrix(to_dataset(names, columns), names, "spearman")["result"]
    assert spear["coefficients"][0][0] == 1.0  # ranks of a near-constant but distinct column
    assert spear["coefficients"][1][2] == 1.0


def test_ties_spearman_known_answer() -> None:
    ds = make_dataset("x,y\n1,1\n1,2\n2,3\n", {"x": "numeric", "y": "numeric"})
    res = matrix(ds, ["x", "y"], "spearman")["result"]
    assert res["coefficients"][0][1] == pytest.approx(math.sqrt(3) / 2, abs=1e-15)


# --------------------------------------------------------------------------- plan, caps, cancel


def test_plan_requires_explicit_method_and_missing_policy_and_2_to_64_unique_columns() -> None:
    good = {"schema_version": "axiom.plan/1", "operation": "corr_matrix", "columns": ["a", "b"],
            "method": "pearson", "missing": "listwise"}  # fmt: skip
    parse_plan_object(good)
    for key in ("method", "missing"):
        with pytest.raises(PlanError):
            parse_plan_object({k: v for k, v in good.items() if k != key})
    for bad in ({"missing": "complete"}, {"method": "kendall"}, {"columns": ["a"]},
                {"columns": ["a", "a"]}, {"columns": [f"c{k}" for k in range(65)]}):  # fmt: skip
        with pytest.raises(PlanError):
            parse_plan_object({**good, **bad})
    parse_plan_object({**good, "columns": [f"c{k}" for k in range(64)]})


def test_binding_refuses_text_columns_and_unknown_columns() -> None:
    ds = make_dataset("a,b,t\n1,2,x\n2,3,y\n3,5,z\n", {"a": "numeric", "b": "numeric", "t": "text"})
    with pytest.raises(PlanError) as e:
        matrix(ds, ["a", "t"])
    assert e.value.code == "wrong_column_kind"
    with pytest.raises(PlanError) as e:
        matrix(ds, ["a", "zz"])
    assert e.value.code == "unknown_column"


def test_l1_work_proxy_and_cap() -> None:
    p8 = plan([f"c{k}" for k in range(8)], "pearson")
    assert core_plan.corr_matrix_work(p8, 1000) == 1000 * 36
    s8 = plan([f"c{k}" for k in range(8)], "spearman")
    assert core_plan.corr_matrix_work(s8, 1000) == 1000 * 36 * 11  # 1 + ceil(log2 1000)
    assert core_plan.corr_matrix_work(s8, 1) == 1 * 36 * 2
    big = plan([f"c{k}" for k in range(64)], "pearson")
    assert core_plan.corr_matrix_work(big, 1_000_000) > core_plan.MAX_CORR_MATRIX_WORK  # no 64 x 1M
    assert core_plan.corr_matrix_work(big, 96_000) <= core_plan.MAX_CORR_MATRIX_WORK


def test_l1_cap_is_enforced_at_binding(monkeypatch) -> None:
    ds = make_dataset("a,b,c\n1,2,3\n2,1,4\n3,5,1\n4,4,4\n", dict.fromkeys("abc", "numeric"))
    monkeypatch.setattr(core_plan, "MAX_CORR_MATRIX_WORK", 4 * 6 - 1)
    with pytest.raises(PlanError) as e:
        matrix(ds, ["a", "b", "c"])
    assert e.value.code == "corr_matrix_workload_too_large"
    assert e.value.details == {"work": 24, "cap": 23}
    monkeypatch.setattr(core_plan, "MAX_CORR_MATRIX_WORK", 24)
    matrix(ds, ["a", "b", "c"])


def test_cancellation_between_cells_produces_no_result() -> None:
    ds = make_dataset("a,b,c\n1,2,3\n2,1,4\n3,5,1\n4,4,4\n", dict.fromkeys("abc", "numeric"))
    calls = []

    def cancel() -> bool:
        calls.append(1)
        return len(calls) > 2

    with pytest.raises(ComputationError) as e:
        matrix(ds, ["a", "b", "c"], cancel=cancel)
    assert e.value.code == "cancelled"
    assert e.value.details == {"cells_done": 2, "cells_total": 6}
    # A cancel callable that never fires changes nothing.
    assert (
        run(ds, plan(["a", "b", "c"]), cancel=lambda: False).canonical_json
        == run(ds, plan(["a", "b", "c"])).canonical_json
    )


def test_cancel_is_ignored_by_operations_that_do_not_check_it() -> None:
    ds = make_dataset("a,b\n1,2\n2,1\n3,5\n", {"a": "numeric", "b": "numeric"})
    rel = parse_plan_object({"schema_version": "axiom.plan/1", "operation": "relate", "x": "a",
                             "y": "b", "method": "pearson"})  # fmt: skip
    assert run(ds, rel, cancel=lambda: True).canonical_json == run(ds, rel).canonical_json


# --------------------------------------------------------------------------- result contract


def _core():
    names, columns, _ = family_general(3)
    return matrix(to_dataset(names, columns), names, "pearson", "pairwise")


def test_result_block_is_versioned_and_carries_method_id_and_warnings() -> None:
    core = _core()
    res = core["result"]
    assert core["operation"] == "corr_matrix" and core["schema_version"] == "axiom.result/1"
    assert res["result_version"] == "axiom.result.corr_matrix/1"
    assert res["method_id"] == "relate.corr_matrix"
    codes = [w["code"] for w in core["warnings"]]
    assert codes[:3] == ["not_causal", "not_adjusted", "linear_only"]
    validate_document({"r": core}, {"r": RESULT_CORE}, "result")
    for forbidden in ("p_value", "pvalue", "interval", "ci", "significance"):
        assert forbidden not in res


def test_result_problems_detects_tampering() -> None:
    core = _core()
    assert result_problems(core, DEFAULT_LIMITS) == []
    cases = []
    c = copy.deepcopy(core)
    c["result"]["coefficients"][0][1] = 0.123456  # asymmetric
    cases.append(c)
    c = copy.deepcopy(core)
    c["result"]["n"][1][0] += 1
    cases.append(c)
    c = copy.deepcopy(core)
    c["result"]["coefficients"][0][0] = 0.99  # diagonal neither 1 nor undefined
    cases.append(c)
    c = copy.deepcopy(core)
    c["result"]["missing"] = "listwise"  # policy no longer matches the plan or the listwise block
    cases.append(c)
    c = copy.deepcopy(core)
    assert c["result"]["psd_diagnostic"]["status"] == "computed"
    # the recorded eigenvalue is positive, so this class contradicts the rule
    c["result"]["psd_diagnostic"]["classification"] = "negative_eigenvalue_beyond_tolerance"
    cases.append(c)
    c = copy.deepcopy(core)
    c["result"]["psd_diagnostic"]["reason"] = "matrix_has_undefined_cells"  # reason while computed
    cases.append(c)
    c = copy.deepcopy(core)
    c["result"]["coefficients"].pop()  # not square
    cases.append(c)
    for bad in cases:
        assert result_problems(bad, DEFAULT_LIMITS) != []


def test_unknown_result_shape_is_refused_by_the_passport_schema() -> None:
    core = _core()
    bad = copy.deepcopy(core)
    bad["result"]["p_value"] = 0.01
    with pytest.raises(PassportError):
        validate_document({"r": bad}, {"r": RESULT_CORE}, "result")
    validate_document({"r": core}, {"r": RESULT_CORE}, "result")


def test_agreement_uses_the_correlation_criterion_per_cell_and_ignores_the_diagnostic() -> None:
    core = _core()
    other = copy.deepcopy(core)
    other["result"]["coefficients"][0][1] += 1e-12
    other["result"]["coefficients"][1][0] += 1e-12
    report = compare_cores(core, other)
    assert report["verdict"] == "within_criteria"
    assert {f["rule"] for f in report["field_differences"]} == {"abs<=2e-12"}
    far = copy.deepcopy(core)
    far["result"]["coefficients"][0][1] += 1e-9
    assert compare_cores(core, far)["verdict"] == "outside_criteria"
    names, columns = _not_psd_fixture()
    psd = matrix(to_dataset(names, columns), names)
    shifted = copy.deepcopy(psd)
    shifted["result"]["psd_diagnostic"]["min_eigenvalue"] += 1e-6
    assert compare_cores(psd, shifted)["n_gating_failures"] == 0


def test_listwise_exclusions_and_ordinals() -> None:
    ds = make_dataset("a,b,c\n1,2,3\n,1,4\n3,,1\n4,4,4\n5,1,\n6,2,2\n",
                      dict.fromkeys("abc", "numeric"))  # fmt: skip
    res = matrix(ds, ["a", "b", "c"], missing="listwise")["result"]
    assert res["listwise"] == {
        "n_used": 3,
        "n_excluded": 3,
        "excluded": {"row_ordinals": [2, 3, 5], "row_ordinals_truncated": False},
    }
    assert all(v == 3 for row in res["n"] for v in row)
    pw = matrix(ds, ["a", "b", "c"], missing="pairwise")["result"]
    assert pw["n"] == [[5, 4, 4], [4, 5, 4], [4, 4, 5]]
    assert pw["listwise"] is None


def test_oracle_uses_a_different_formulation_than_the_engine() -> None:
    """Guard against comparing a library with itself: the oracle is exact rational arithmetic."""
    xs, ys = [1.0, 2.0, 4.0], [1.0, 3.0, 2.0]
    exact = exact_pearson_decimal(xs, ys)
    mx, my = Fraction(7, 3), Fraction(2)
    sxy = sum((Fraction(a) - mx) * (Fraction(b) - my) for a, b in zip(xs, ys, strict=True))
    assert sxy == Fraction(1)
    assert abs(Decimal(correlate(xs, ys, "pearson")[0]) - exact) <= ORACLE_ABS


def test_p2_eigenvalue_non_convergence_is_reported_not_raised(monkeypatch) -> None:
    """numpy documents LinAlgError as the only failure of eigvalsh; it becomes a reason."""

    def fail(_matrix):
        raise np.linalg.LinAlgError("Eigenvalues did not converge")

    monkeypatch.setattr(np.linalg, "eigvalsh", fail)
    names, columns, _ = crosscheck_family(1)
    psd = matrix(to_dataset(names, columns), names, "pearson", "pairwise")["result"][
        "psd_diagnostic"
    ]
    assert psd["status"] == "not_computed" and psd["reason"] == "eigenvalue_not_converged"
    assert psd["classification"] is None


def test_r1_existing_operations_are_byte_identical_to_the_t1_base() -> None:
    """EXP-014 R1: the five committed example plans give the digests recorded at the T1 base."""
    import json
    from pathlib import Path

    from axiom import load_csv, parse_plan_json
    from axiom.passport import profile_from_dict
    from axiom.plan import plan_sha256

    root = Path(__file__).resolve().parents[1]
    record = root / "docs/evidence/int-001b/t4/r1_identity_before.json"
    before = json.loads(record.read_text(encoding="utf-8"))
    examples = root / "examples"
    profile = profile_from_dict(
        json.loads((examples / "profiles/synthetic_regions.json").read_text())
    )
    ds = load_csv(examples / "synthetic_regions.csv", profile)
    assert ds.logical_sha256 == before["dataset_sha256"]
    assert len(before["plans"]) == 5
    for name, expected in before["plans"].items():
        p = parse_plan_json((examples / "plans" / name).read_text(encoding="utf-8"))
        result = run(ds, p)
        assert plan_sha256(p) == expected["plan_sha256"], name
        assert result.result_sha256 == expected["result_sha256"], name
        assert len(result.canonical_json.encode("utf-8")) == expected["canonical_bytes"], name


# --------------------------------------------------------------------------- T4 review revision
# Regressions for the Technical Lead review of PR #41 (comment 7317603349). The frozen EXP-014
# criteria and the first recorded confirmation run are untouched; these tests add cases.

_FULL = "a,b,c\n1,2,3\n2,1,4\n3,5,1\n4,4,4\n5,3,2\n6,6,6\n"
_CONSTANT_C = "a,b,c\n1,2,7\n2,1,7\n3,5,7\n4,4,7\n5,3,7\n6,6,7\n"
_SPARSE = "a,b,c\n1,2,\n2,1,\n3,5,\n4,4,\n5,,1\n6,,2\n"  # c has two values: every c cell is short


def _ds(text):
    return make_dataset(text, dict.fromkeys("abc", "numeric"))


@pytest.mark.parametrize("text", [_CONSTANT_C, _SPARSE])
@pytest.mark.parametrize("missing", ["pairwise", "listwise"])
def test_p2_undefined_cells_take_precedence_over_the_policy(text, missing) -> None:
    core = matrix(_ds(text), ["a", "b", "c"], "pearson", missing)
    res = core["result"]
    assert any(v is None for row in res["coefficients"] for v in row)
    assert res["psd_diagnostic"]["status"] == "not_computed"
    assert res["psd_diagnostic"]["reason"] == "matrix_has_undefined_cells"
    assert result_problems(core, DEFAULT_LIMITS) == []


def test_p2_a_fully_defined_listwise_matrix_keeps_its_own_reason() -> None:
    res = matrix(_ds(_FULL), ["a", "b", "c"], "pearson", "listwise")["result"]
    assert all(v is not None for row in res["coefficients"] for v in row)
    assert res["psd_diagnostic"]["reason"] == "listwise_psd_in_exact_arithmetic"


def test_p2_listwise_with_no_complete_rows_is_undefined_not_psd_by_construction() -> None:
    text = "a,b,c\n1,,3\n2,1,\n,5,1\n4,4,\n"  # no row has all three values
    core = matrix(_ds(text), ["a", "b", "c"], "pearson", "listwise")
    assert core["result"]["listwise"]["n_used"] == 0
    assert core["result"]["psd_diagnostic"]["reason"] == "matrix_has_undefined_cells"
    assert result_problems(core, DEFAULT_LIMITS) == []


def test_p2_the_consistency_check_enforces_the_precedence() -> None:
    core = matrix(_ds(_CONSTANT_C), ["a", "b", "c"], "pearson", "listwise")
    forged = copy.deepcopy(core)
    forged["result"]["psd_diagnostic"]["reason"] = "listwise_psd_in_exact_arithmetic"
    assert any("psd diagnostic" in p for p in result_problems(forged, DEFAULT_LIMITS))
    full = matrix(_ds(_FULL), ["a", "b", "c"], "pearson", "pairwise")
    forged = copy.deepcopy(full)
    forged["result"]["psd_diagnostic"] = {
        "status": "not_computed", "reason": "listwise_psd_in_exact_arithmetic",
        "min_eigenvalue": None, "tolerance": None, "classification": None,
    }  # fmt: skip
    assert any("psd diagnostic" in p for p in result_problems(forged, DEFAULT_LIMITS))


class _Trigger:
    """A deterministic cancel callable: false for the first ``n_calls - 1`` calls, then true."""

    def __init__(self, fire_at: int) -> None:
        self.fire_at, self.calls = fire_at, 0

    def __call__(self) -> bool:
        self.calls += 1
        return self.calls >= self.fire_at


def test_cancel_final_checkpoints_after_the_last_cell_and_after_the_diagnostic() -> None:
    ds = _ds(_FULL)
    cells = 6  # p = 3: p(p+1)/2
    # the call right after the last cell: cancelled, no diagnostic is reported
    with pytest.raises(ComputationError) as e:
        matrix(ds, ["a", "b", "c"], cancel=_Trigger(cells + 1))
    assert e.value.code == "cancelled" and e.value.details["cells_done"] == cells
    # the call after the diagnostic (the last checkpoint): still no result
    trigger = _Trigger(cells + 2)
    with pytest.raises(ComputationError) as e:
        matrix(ds, ["a", "b", "c"], cancel=trigger)
    assert e.value.code == "cancelled" and trigger.calls == cells + 2
    # a request after the final checkpoint is too late: the run completes, never half-persisted
    late = _Trigger(cells + 3)
    done = matrix(ds, ["a", "b", "c"], cancel=late)
    assert done["operation"] == "corr_matrix" and late.calls == cells + 2


def test_cancel_requested_during_the_eigensolver_is_seen_at_the_last_checkpoint(
    monkeypatch,
) -> None:
    flag = {"set": False}
    real = np.linalg.eigvalsh

    def solver_then_request(matrix_):
        out = real(matrix_)
        flag["set"] = True  # the request arrives while the solver runs
        return out

    monkeypatch.setattr(np.linalg, "eigvalsh", solver_then_request)
    with pytest.raises(ComputationError) as e:
        matrix(_ds(_FULL), ["a", "b", "c"], cancel=lambda: flag["set"])
    assert e.value.code == "cancelled"


# Tampering: objective internal contradictions in a matrix block (no values are reconstructed).


def _problems(core):
    return result_problems(core, DEFAULT_LIMITS)


def test_passport_rejects_pairwise_counts_below_the_possible_intersection() -> None:
    core = matrix(_ds(_FULL), ["a", "b", "c"], "pearson", "pairwise")
    assert _problems(core) == []
    forged = copy.deepcopy(core)
    forged["result"]["n"][0][1] = forged["result"]["n"][1][0] = 5  # 6 + 6 - 6 = 6 rows must overlap
    assert any("n too small" in p for p in _problems(forged))
    # a legitimately small intersection is accepted: the bound is exact, not a heuristic
    sparse = matrix(_ds(_SPARSE), ["a", "b", "c"], "pearson", "pairwise")
    assert _problems(sparse) == []


def test_passport_rejects_contradictory_undefined_reasons() -> None:
    core = matrix(_ds(_CONSTANT_C), ["a", "b", "c"], "pearson", "pairwise")
    assert core["result"]["undefined"][0][2]["code"] == "constant_input"
    assert core["result"]["n"][0][2] >= MIN_PAIRS
    forged = copy.deepcopy(core)
    forged["result"]["undefined"][0][2]["code"] = "insufficient_data"  # n >= 3 contradicts it
    forged["result"]["undefined"][2][0]["code"] = "insufficient_data"
    assert any("reason vs n" in p for p in _problems(forged))
    sparse = matrix(_ds(_SPARSE), ["a", "b", "c"], "pearson", "pairwise")
    assert sparse["result"]["undefined"][0][2]["code"] == "insufficient_data"
    assert sparse["result"]["n"][0][2] < MIN_PAIRS
    forged = copy.deepcopy(sparse)
    forged["result"]["undefined"][0][2]["code"] = "constant_input"  # n < 3 contradicts it
    forged["result"]["undefined"][2][0]["code"] = "constant_input"
    assert any("reason vs n" in p for p in _problems(forged))


def test_passport_rejects_near_constant_for_spearman_and_a_negative_tolerance() -> None:
    sp = matrix(_ds(_CONSTANT_C), ["a", "b", "c"], "spearman", "pairwise")
    forged = copy.deepcopy(sp)
    for i, j in ((0, 2), (2, 0)):
        forged["result"]["undefined"][i][j]["code"] = "near_constant_input"
    assert any("near_constant_input outside pearson" in p for p in _problems(forged))
    full = matrix(_ds(_FULL), ["a", "b", "c"], "pearson", "pairwise")
    assert full["result"]["psd_diagnostic"]["status"] == "computed"
    forged = copy.deepcopy(full)
    forged["result"]["psd_diagnostic"]["tolerance"] = -1.0
    forged["result"]["psd_diagnostic"]["classification"] = "no_negative_eigenvalue_beyond_tolerance"
    assert any("psd tolerance below its lower bound" in p for p in _problems(forged))
    forged = copy.deepcopy(full)
    forged["result"]["psd_diagnostic"]["tolerance"] = 0.0
    assert any("psd tolerance" in p for p in _problems(forged))
