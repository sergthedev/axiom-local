"""Read-only display projections of a loaded dataset or a Core result (STUDIO-005 R1, ADR 0016).

Nothing here runs an analysis, builds a result, mints or consumes a Guard token, or changes a Core
value. Each function is a pure projection that the Studio interface shows next to a Core result:

* ``display_histogram``: the distribution of one numeric column with the *actual* extrema.
* ``cluster_members``: which source row is in which cluster, read from the Core's own
  ``eligible_row_ordinals`` and ``assignments`` (never re-fitted, never inferred from plot points).
* ``eligibility_preview``: how many rows or cells an operation will use or leave out, using the same
  rules as the Core operations, before the person confirms.
* ``axis_domain``: whether every represented value of an axis is finite and strictly positive, the
  condition for offering a base-10 logarithmic display axis.
"""

from __future__ import annotations

import math
import unicodedata
from collections.abc import Sequence
from typing import Any

import numpy as np

from axiom.ingest import Dataset

MAX_MEMBER_PAGE = 200
MAX_QUERY_CHARS = 200
MEMBER_CODES = frozenset({"members", "excluded"})


def fold_for_search(text: str) -> str:
    """Case- and diacritic-insensitive form for a view-only search, aware of Turkish letters.

    ``İ``, ``I`` and ``ı`` all fold to ``i`` and ``ğ ş ç ö ü`` to their ASCII letters, so typing
    ``AGRI`` or ``agri`` finds ``Ağrı``. It only decides which rows a person sees, never the data.
    """
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return stripped.replace("ı", "i")


class DisplayOpError(Exception):
    """A structured refusal; the service turns it into a ``ServiceError`` with the same code."""

    def __init__(self, code: str, message: str, **details: Any) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details


# ---------------------------------------------------------------------------------------- histogram


def display_histogram(ds: Dataset, column: Any, bins: int) -> dict[str, Any]:
    """Equal-width bins plus the actual finite minimum and maximum of the same valid values.

    ``edges`` are the bin geometry (a plot aid); ``min`` and ``max`` are the observed extrema. For a
    constant column NumPy widens the range by +-0.5, so the edges are not the data range; the
    payload then carries ``constant: true`` and no bars. ``unavailable`` names why bars could not
    be drawn (no valid values, non-finite values, a range that overflows); the extrema stay when
    they are finite.
    """
    if not isinstance(column, str) or column not in ds.columns or ds.kind(column) != "numeric":
        raise DisplayOpError("invalid_params", "column must be a numeric column of the dataset")
    valid = [v for v in ds.columns[column] if v is not None]
    out: dict[str, Any] = {
        "column": column,
        "n_valid": len(valid),
        "n_missing": len(ds.columns[column]) - len(valid),
        "kind": "display_histogram",
        "min": None,
        "max": None,
        "constant": False,
        "edges": [],
        "counts": [],
        "unavailable": None,
        "note": "equal-width bins over the valid values; a display aid derived by Studio,"
        " not a Core result",
    }
    if not valid:
        out["unavailable"] = "no_valid_values"
        return out
    values = np.array(valid, dtype=np.float64)
    if not bool(np.all(np.isfinite(values))):
        out["unavailable"] = "non_finite_values"
        return out
    lo, hi = float(values.min()), float(values.max())
    out["min"], out["max"] = lo, hi
    if lo == hi:
        out["constant"] = True
        return out
    try:
        with np.errstate(all="raise"):
            counts, edges = np.histogram(values, bins=bins, range=(lo, hi))
    except (ValueError, OverflowError, FloatingPointError):
        out["unavailable"] = "range_overflow"
        return out
    if not bool(np.all(np.isfinite(edges))) or int(counts.sum()) != len(valid):
        out["unavailable"] = "range_overflow"
        return out
    out["edges"] = [float(e) for e in edges]
    out["counts"] = [int(c) for c in counts]
    return out


# ---------------------------------------------------------------------------------- cluster members


def validated_cluster_arrays(core: dict[str, Any]) -> tuple[list[int], list[int], int, int]:
    """The authoritative ordinals and labels of a Cluster result, checked against each other.

    Returns ``(ordinals, labels, n_rows_total, k)``. Raises ``DisplayOpError`` when the result is
    not a Cluster result or its arrays are inconsistent (length, bounds, uniqueness, order, label
    range, or the cluster sizes the Core itself reported).
    """
    bad = "cluster_result_invalid"
    if core.get("operation") != "cluster":
        raise DisplayOpError("not_cluster", "this analysis is not a cluster result")
    res = core.get("result")
    if not isinstance(res, dict):
        raise DisplayOpError(bad, "the result block is missing")
    ordinals, labels = res.get("eligible_row_ordinals"), res.get("assignments")
    n_total, k = res.get("n_rows_total"), res.get("k")
    ok = (
        isinstance(ordinals, list)
        and isinstance(labels, list)
        and type(n_total) is int
        and type(k) is int
        and len(ordinals) == len(labels)
        and len(ordinals) == res.get("n_eligible")
        and len(ordinals) + int(res.get("n_excluded", -1)) == n_total
    )
    if not ok:
        raise DisplayOpError(bad, "assignment lengths or counts are inconsistent")
    previous = 0
    for o in ordinals:
        if type(o) is not int or o <= previous or o > n_total:
            raise DisplayOpError(
                bad, "row ordinals must be strictly increasing within the row count"
            )
        previous = o
    for lab in labels:
        if type(lab) is not int or not 0 <= lab < k:
            raise DisplayOpError(bad, "a cluster id is outside 0..k-1")
    sizes = [0] * k
    for lab in labels:
        sizes[lab] += 1
    reported = [c.get("size") for c in res.get("clusters", [])]
    if reported != sizes:
        raise DisplayOpError(bad, "cluster sizes do not match the assignments")
    return ordinals, labels, n_total, k


def _cell(ds: Dataset, column: str, index: int) -> Any:
    value = ds.columns[column][index]
    if isinstance(value, str) and len(value) > 200:
        return value[:200] + "…"
    return value


def cluster_members(
    core: dict[str, Any],
    ds: Dataset | None,
    *,
    scope: str,
    cluster: int | None,
    label_column: str | None,
    query: str | None,
    offset: int,
    limit: int,
) -> dict[str, Any]:
    """One page of a Cluster result's membership (view only; counts are always the full ones)."""
    if scope not in MEMBER_CODES:
        raise DisplayOpError("invalid_params", "scope must be 'members' or 'excluded'")
    if (
        type(offset) is not int
        or type(limit) is not int
        or offset < 0
        or not 1 <= limit <= MAX_MEMBER_PAGE
    ):
        raise DisplayOpError("invalid_params", "offset >= 0 and 1 <= limit <= 200 are required")
    ordinals, labels, n_total, k = validated_cluster_arrays(core)
    res = core["result"]
    features: list[str] = list(res["features"])
    if ds is not None:
        if ds.n_rows != n_total or ds.n_rows != core["inputs"]["n_rows"]:
            raise DisplayOpError("dataset_mismatch", "the loaded dataset has a different row count")
        if label_column is not None and label_column not in ds.columns:
            raise DisplayOpError("invalid_params", "label_column is not a column of the dataset")
        missing = [f for f in features if f not in ds.columns]
        if missing:
            raise DisplayOpError(
                "dataset_mismatch", "a feature column is not in the loaded dataset"
            )
    elif label_column is not None:
        raise DisplayOpError(
            "dataset_not_loaded", "identifying columns need the matching data file"
        )
    if cluster is not None and (type(cluster) is not int or not 0 <= cluster < k):
        raise DisplayOpError("invalid_params", "cluster must be an integer from 0 to k-1")
    if query is not None and (not isinstance(query, str) or len(query) > MAX_QUERY_CHARS):
        raise DisplayOpError("invalid_params", "query must be short text")

    counts = [0] * k
    for lab in labels:
        counts[lab] += 1
    if scope == "members":
        rows = [(o, lab) for o, lab in zip(ordinals, labels, strict=True)]
        if cluster is not None:
            rows = [r for r in rows if r[1] == cluster]
    else:
        present = set(ordinals)
        rows = [(o, None) for o in range(1, n_total + 1) if o not in present]

    needle = fold_for_search((query or "").strip())
    if needle:

        def matches(item: tuple[int, int | None]) -> bool:
            o = item[0]
            if needle.isdigit() and needle == str(o):
                return True
            if ds is not None and label_column is not None:
                v = ds.columns[label_column][o - 1]
                return v is not None and needle in fold_for_search(str(v))
            return False

        rows = [r for r in rows if matches(r)]
    total = len(rows)
    page = rows[offset : offset + limit]
    out_rows: list[dict[str, Any]] = []
    for o, lab in page:
        item: dict[str, Any] = {"ordinal": o, "cluster": lab}
        if ds is not None:
            i = o - 1
            if label_column is not None:
                item["label"] = _cell(ds, label_column, i)
            item["features"] = {f: _cell(ds, f, i) for f in features}
        out_rows.append(item)
    return {
        "scope": scope,
        "k": k,
        "n_rows_total": n_total,
        "n_eligible": len(ordinals),
        "n_excluded": n_total - len(ordinals),
        "cluster_counts": counts,
        "features": features,
        "dataset_loaded": ds is not None,
        "label_column": label_column if ds is not None else None,
        "columns": (
            [
                {"name": n, "kind": kd}
                for n, kd in zip(ds.column_names, ds.column_kinds, strict=True)
            ]
            if ds is not None
            else []
        ),
        "query": query or "",
        "cluster": cluster,
        "offset": offset,
        "limit": limit,
        "total_matching": total,
        "rows": out_rows,
        "label_convention": "cluster number = cluster id + 1, as in the chart; ids are arbitrary",
    }


# ------------------------------------------------------------------------------ eligibility preview


def _count_missing(values: Sequence[Any]) -> int:
    return sum(1 for v in values if v is None)


def eligibility_preview(ds: Dataset, plan: dict[str, Any]) -> dict[str, Any]:
    """Exact counts for a validated plan, with the same eligibility rules as the Core operations.

    ``plan`` must be the canonical plan dictionary of a bound, validated plan (the service reads it
    from its own record of the Guard preview, never from the client). The result never contains
    values, only counts.
    """
    op = plan.get("operation")
    n = ds.n_rows
    if op == "relate":
        x, y = ds.columns[plan["x"]], ds.columns[plan["y"]]
        both = sum(1 for i in range(n) if x[i] is None and y[i] is None)
        x_only = sum(1 for i in range(n) if x[i] is None and y[i] is not None)
        y_only = sum(1 for i in range(n) if y[i] is None and x[i] is not None)
        used = n - both - x_only - y_only
        return {
            "operation": op,
            "unit": "rows",
            "exact": True,
            "n_total": n,
            "n_used": used,
            "n_excluded": n - used,
            "reasons": [
                {"code": "missing_x_only", "column": plan["x"], "n": x_only},
                {"code": "missing_y_only", "column": plan["y"], "n": y_only},
                {"code": "missing_both", "column": None, "n": both},
            ],
            "rule": "paired complete cases",
        }
    if op == "cluster":
        cols = [ds.columns[f] for f in plan["features"]]
        eligible = sum(1 for i in range(n) if all(c[i] is not None for c in cols))
        return {
            "operation": op,
            "unit": "rows",
            "exact": True,
            "n_total": n,
            "n_used": eligible,
            "n_excluded": n - eligible,
            "k": plan["k"],
            "enough_rows": eligible >= plan["k"],
            "per_column": [
                {"column": f, "n_missing": _count_missing(c)}
                for f, c in zip(plan["features"], cols, strict=True)
            ],
            "reasons": [{"code": "missing_any_feature", "column": None, "n": n - eligible}],
            "rule": "complete cases across all selected features",
        }
    if op == "compare":
        keys, measure = ds.columns[plan["group_by"]], ds.columns[plan["measure"]]
        keyed = [i for i in range(n) if keys[i] is not None]
        measure_missing = sum(1 for i in keyed if measure[i] is None)
        return {
            "operation": op,
            "unit": "rows",
            "exact": True,
            "n_total": n,
            "n_used": len(keyed),
            "n_excluded": n - len(keyed),
            "n_groups": len({keys[i] for i in keyed}),
            "n_measure_missing": measure_missing,
            "n_measure_valid": len(keyed) - measure_missing,
            "reasons": [
                {"code": "missing_group_key", "column": plan["group_by"], "n": n - len(keyed)}
            ],
            "rule": "rows without a group value are left out; missing measure values are counted"
            " inside their group",
        }
    if op == "corr_matrix":
        return _corr_matrix_eligibility(ds, plan)
    if op == "inspect":
        return {
            "operation": op,
            "unit": "cells",
            "exact": True,
            "n_total": n,
            "columns": [
                {
                    "column": c,
                    "n_valid": n - _count_missing(ds.columns[c]),
                    "n_missing": _count_missing(ds.columns[c]),
                }
                for c in plan["columns"]
            ],
            "reasons": [],
            "rule": "each column is described on its own valid values; no rows are left out",
        }
    raise DisplayOpError("invalid_params", "this plan has no eligibility preview")


def _corr_matrix_eligibility(ds: Dataset, plan: dict[str, Any]) -> dict[str, Any]:
    """Exact row counts for a correlation matrix under its explicit missing-data policy.

    The plan already passed the Core's binding, including the work cap, so counting every column
    pair here is bounded by the same cap. Counts only; no coefficient is computed.
    """
    names = list(plan["columns"])
    n = ds.n_rows
    masks = [[v is not None for v in ds.columns[c]] for c in names]
    per_column = [
        {"column": c, "n_valid": sum(m), "n_missing": n - sum(m), "below_minimum": sum(m) < 3}
        for c, m in zip(names, masks, strict=True)
    ]
    body: dict[str, Any] = {
        "operation": "corr_matrix",
        "unit": "rows",
        "exact": True,
        "n_total": n,
        "missing": plan["missing"],
        "method": plan["method"],
        "n_columns": len(names),
        "n_pairs": len(names) * (len(names) - 1) // 2,
        "minimum_n": 3,
        "per_column": per_column,
    }
    if plan["missing"] == "listwise":
        used = sum(1 for i in range(n) if all(m[i] for m in masks))
        body.update(
            n_used=used,
            n_excluded=n - used,
            reasons=[{"code": "missing_any_selected_column", "column": None, "n": n - used}],
            rule="complete cases across all selected columns; one row count for every cell",
        )
        return body
    pair_n = [
        sum(1 for a, b in zip(masks[i], masks[j], strict=True) if a and b)
        for i in range(len(names))
        for j in range(i + 1, len(names))
    ]
    body.update(
        n_pair_min=min(pair_n),
        n_pair_max=max(pair_n),
        n_pairs_below_minimum=sum(1 for v in pair_n if v < 3),
        reasons=[],
        rule="pairwise complete cases: each cell uses the rows where both of its columns have a "
        "value, so cells can describe different rows",
    )
    return body


# ------------------------------------------------------------------------------------------ axes


def axis_domain(values: Sequence[float], extra: Sequence[float] = ()) -> dict[str, Any]:
    """Extent and log10 eligibility of an axis over *all* represented values (not only the sample).

    ``extra`` are values drawn on the axis as well (cluster centroids). A logarithmic axis is
    offered only when every value is finite and strictly positive; the reason names why not.
    """
    n = len(values)
    all_values = list(values) + list(extra)
    if not all_values:
        return {
            "n": 0,
            "min": None,
            "max": None,
            "n_non_positive": 0,
            "log_ok": False,
            "reason": "no_values",
        }
    finite = [v for v in all_values if isinstance(v, int | float) and math.isfinite(v)]
    if len(finite) != len(all_values):
        return {
            "n": n,
            "min": None,
            "max": None,
            "n_non_positive": 0,
            "log_ok": False,
            "reason": "non_finite",
        }
    lo, hi = min(finite), max(finite)
    non_positive = sum(1 for v in finite if v <= 0)
    return {
        "n": n,
        "min": float(lo),
        "max": float(hi),
        "n_non_positive": non_positive,
        "log_ok": non_positive == 0,
        "reason": None if non_positive == 0 else "non_positive_values",
    }


__all__ = [
    "MAX_MEMBER_PAGE",
    "DisplayOpError",
    "axis_domain",
    "cluster_members",
    "display_histogram",
    "eligibility_preview",
    "validated_cluster_arrays",
]
