"""Tiny invented Core-shaped results for the claim-verifier tests (INT-001E-0, T7).

Every number below is invented by hand so that the expected truth is obvious without running any
code: the sign, band, ranking, sizes and counts are stated in the docstrings. None of it is real or
personal data and none of it comes from a measurement. Each builder returns a *new* dictionary so
tests may mutate it.
"""

from __future__ import annotations

from typing import Any

#: A syntactically valid result identity (invented, not the hash of anything).
SHA = "ab" * 32
OTHER_SHA = "cd" * 32


def _columns(*names: str | tuple[str, str]) -> list[dict[str, str]]:
    return [
        {"name": n, "kind": "numeric"} if isinstance(n, str) else {"name": n[0], "kind": n[1]}
        for n in names
    ]


def relate_core(
    coefficient: float | None = -0.42,
    *,
    method: str = "pearson",
    x: str = "alpha",
    y: str = "beta",
    n_used: int = 24,
    n_total: int = 26,
    x_only: int = 2,
    y_only: int = 0,
    both: int = 0,
    undefined: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """-0.42 is negative and, by the documented bands, moderate (0.3 <= |r| < 0.5)."""
    return {
        "operation": "relate",
        "plan": {"operation": "relate", "x": x, "y": y, "method": method},
        "inputs": {"n_rows": n_total, "columns": _columns(x, y, ("team", "text"))},
        "result": {
            "x": x,
            "y": y,
            "method": method,
            "coefficient": coefficient,
            "undefined": undefined,
            "n_used": n_used,
            "n_rows_total": n_total,
            "n_excluded": n_total - n_used,
            "excluded_missing_x_only": x_only,
            "excluded_missing_y_only": y_only,
            "excluded_missing_both": both,
        },
    }


def _numeric(name: str, n_total: int, n_missing: int, **stats: float | None) -> dict[str, Any]:
    st: dict[str, float | None] = {
        "mean": 10.0,
        "median": 8.0,
        "q1": 6.0,
        "q3": 12.0,
        "iqr": 6.0,
        "min": 2.0,
        "max": 30.0,
        "sample_sd": 5.5,
        "sample_variance": 30.25,
    }
    st.update(stats)
    return {
        "kind": "numeric",
        "name": name,
        "n_total": n_total,
        "n_valid": n_total - n_missing,
        "n_missing": n_missing,
        "stats": st,
        "undefined": {k: "requires_n_ge_2" for k, v in st.items() if v is None},
    }


def inspect_core() -> dict[str, Any]:
    """20 rows. ``height``: 3 missing, mean 10 is 2 above the median 8.
    ``weight``: one value, so no standard deviation. ``city`` is a clean text column."""
    return {
        "operation": "inspect",
        "plan": {"operation": "inspect", "columns": ["height", "weight", "city"]},
        "inputs": {"n_rows": 20, "columns": _columns("height", "weight", ("city", "text"))},
        "result": {
            "n_rows": 20,
            "columns": [
                _numeric("height", 20, 3),
                _numeric(
                    "weight",
                    20,
                    19,
                    mean=5.0,
                    median=5.0,
                    q1=5.0,
                    q3=5.0,
                    iqr=0.0,
                    min=5.0,
                    max=5.0,
                    sample_sd=None,
                    sample_variance=None,
                ),
                {"kind": "text", "name": "city", "n_total": 20, "n_valid": 20, "n_missing": 0},
            ],
        },
    }


def _group(key: str, n: int, mean: float | None, n_missing: int = 0) -> dict[str, Any]:
    stats = {
        "mean": mean,
        "median": mean,
        "sample_sd": 4.0 if n > 1 else None,
        "min": 40.0,
        "max": 70.0,
    }
    return {
        "key": key,
        "n_total": n + n_missing,
        "n_valid": n,
        "n_missing": n_missing,
        "stats": stats,
        "undefined": {k: "requires_n_ge_2" for k, v in stats.items() if v is None},
    }


def compare_core(
    groups: list[dict[str, Any]] | None = None, *, n_missing_key: int = 1
) -> dict[str, Any]:
    """Means by hand: B 62.5 (n = 8, a small group) > A 50.0 (n = 12) > C 41.25 (n = 12).
    One row has no group key."""
    groups = groups or [_group("A", 12, 50.0), _group("B", 8, 62.5), _group("C", 12, 41.25)]
    return {
        "operation": "compare",
        "plan": {"operation": "compare", "group_by": "team", "measure": "score"},
        "inputs": {
            "n_rows": sum(g["n_total"] for g in groups) + n_missing_key,
            "columns": _columns("score", "other", ("team", "text")),
        },
        "result": {
            "group_by": "team",
            "measure": "score",
            "n_groups": len(groups),
            "n_rows_total": sum(g["n_total"] for g in groups) + n_missing_key,
            "n_missing_group_key": n_missing_key,
            "groups": groups,
        },
    }


def group(key: str, n: int, mean: float | None, n_missing: int = 0) -> dict[str, Any]:
    return _group(key, n, mean, n_missing)


def cluster_core(sizes: tuple[int, ...] = (12, 8), *, n_excluded: int = 2) -> dict[str, Any]:
    """k = 2 clusters of 12 and 8 rows from 20 eligible rows (22 rows, 2 left out)."""
    clusters = [
        {
            "id": i,
            "size": size,
            "centroid_standardized": [0.5 - i, -0.5 + i],
            "original_units": {
                "f1": {"mean": 10.0 + i, "min": 1.0, "max": 20.0},
                "f2": {"mean": 3.0 - i, "min": 0.0, "max": 9.0},
            },
        }
        for i, size in enumerate(sizes)
    ]
    n_eligible = sum(sizes)
    return {
        "operation": "cluster",
        "plan": {"operation": "cluster", "features": ["f1", "f2"], "k": len(sizes)},
        "inputs": {"n_rows": n_eligible + n_excluded, "columns": _columns("f1", "f2")},
        "result": {
            "features": ["f1", "f2"],
            "k": len(sizes),
            "n_rows_total": n_eligible + n_excluded,
            "n_eligible": n_eligible,
            "n_excluded": n_excluded,
            "inertia_standardized": 12.5,
            "solver": {"seed": 7, "n_init": 5},
            "scaler": {"kind": "standard_ddof0"},
            "clusters": clusters,
        },
    }


ALL = {
    "relate": relate_core,
    "inspect": inspect_core,
    "compare": compare_core,
    "cluster": cluster_core,
}


def matrix_core(
    *,
    undefined_pair: bool = True,
    listwise: bool = False,
    psd: bool = False,
    method: str = "pearson",
) -> dict[str, Any]:
    """A hand-written correlation matrix of three columns (FINAL-001 Q4).

    a-b is +0.9 (20 rows), a-c is -0.6 (18 rows), b-c is undefined (constant input) when
    ``undefined_pair``, else +0.5 (16 rows). So the strongest positive pair is a-b and the
    strongest negative pair is a-c.
    """
    bc = None if undefined_pair else 0.5
    coefficients = [[1.0, 0.9, -0.6], [0.9, 1.0, bc], [-0.6, bc, 1.0]]
    n = [[26, 20, 18], [20, 26, 16], [18, 16, 26]]
    und: list[list[Any]] = [[None] * 3 for _ in range(3)]
    if undefined_pair:
        und[1][2] = und[2][1] = {"code": "constant_input"}
    result: dict[str, Any] = {
        "columns": ["a", "b", "c"],
        "method": method,
        "missing": "listwise" if listwise else "pairwise",
        "coefficients": coefficients,
        "n": n if not listwise else [[20] * 3 for _ in range(3)],
        "undefined": und,
        "n_rows_total": 26,
        "listwise": {"n_used": 20, "n_excluded": 6} if listwise else None,
    }
    if psd:
        result["psd_diagnostic"] = {
            "classification": "negative_eigenvalue_beyond_tolerance",
            "min_eigenvalue": -0.12,
            "tolerance": 1e-9,
        }
    return {
        "operation": "corr_matrix",
        "plan": {"operation": "corr_matrix", "columns": ["a", "b", "c"], "method": method},
        "inputs": {"n_rows": 26, "columns": _columns("a", "b", "c")},
        "result": result,
    }
