"""Typed, language-independent facts derived from a trusted Core result (no new statistics).

Each fact has an evidence id (``e1``..), a ``kind``, the exact Core ``values`` it states, a typed ``path`` into the
result it was read from, and the ``columns`` it concerns. Facts only restate computed values or make transparent
display comparisons of values that are already in the result (a difference of two means, a share of a count, the
highest and lowest of a list, the mean-versus-median contrast in units of the interquartile range). A value the
Core marked undefined stays undefined: nothing is invented, estimated or filled in.
"""

from __future__ import annotations

import math
from typing import Any

MAX_INSPECT_COLUMNS = 24
MAX_GROUPS = 12
MAX_CLUSTERS = 12
MAX_FEATURES = 8
MAX_NAME_CHARS = 48
MAX_MATRIX_PAIRS = 6  # pairs named in one correlation-matrix fact; the Results table lists all
#: Conventional rule-of-thumb bands for |coefficient| (domain dependent; not a significance test).
STRENGTH_BANDS = (
    (0.1, "negligible"),
    (0.3, "weak"),
    (0.5, "moderate"),
    (0.8, "strong"),
    (1.0000001, "very_strong"),
)
IMBALANCE_RATIO = (
    3.0  # the largest group is flagged when it holds more than this many times the smallest
)


class EvidenceError(ValueError):
    """The result does not have the shape of a Core result this layer understands."""


def clean_name(value: Any) -> str:
    """A column name or group key for display: text only, control characters removed, bounded."""
    text = "".join(ch if ch.isprintable() else " " for ch in str(value))
    text = " ".join(text.split())
    return text if len(text) <= MAX_NAME_CHARS else text[: MAX_NAME_CHARS - 1] + "…"


def _num(value: Any) -> float | None:
    return (
        float(value)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        else None
    )


class _Builder:
    def __init__(self) -> None:
        self.facts: list[dict[str, Any]] = []
        self.truncated: list[str] = []

    def add(
        self,
        kind: str,
        values: dict[str, Any],
        path: str,
        columns: list[str] | None = None,
        core: bool = False,
    ) -> str:
        fid = f"e{len(self.facts) + 1}"
        self.facts.append(
            {
                "id": fid,
                "kind": kind,
                "values": values,
                "path": path,
                "columns": [clean_name(c) for c in (columns or [])],
                "core": core,  # always shown, whatever a model selects
            }
        )
        return fid


def _strength(coefficient: float) -> str:
    a = abs(coefficient)
    for bound, label in STRENGTH_BANDS:
        if a < bound:
            return label
    return "very_strong"


def build_facts(core: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    """Return ``(facts, truncated_parts, meta)`` for a Core result dictionary."""
    try:
        op = core["operation"]
        res = core["result"]
        n_rows = core["inputs"]["n_rows"]
    except (KeyError, TypeError) as exc:
        raise EvidenceError("not a Core result") from exc
    b = _Builder()
    if op == "relate":
        _relate(b, res)
    elif op == "inspect":
        _inspect(b, res, n_rows)
    elif op == "compare":
        _compare(b, res)
    elif op == "cluster":
        _cluster(b, res)
    elif op == "corr_matrix":
        _corr_matrix(b, res)
    else:
        raise EvidenceError(f"unsupported operation {op!r}")
    return b.facts, b.truncated, {"operation": op}


def _relate(b: _Builder, res: dict[str, Any]) -> None:
    coef = _num(res.get("coefficient"))
    undefined = res.get("undefined")
    values = {
        "method": res["method"], "x": clean_name(res["x"]), "y": clean_name(res["y"]), "coefficient": coef,
        "undefined": (undefined or {}).get("code") if isinstance(undefined, dict) else None,
        "n_used": res.get("n_used"), "n_total": res.get("n_rows_total"), "n_excluded": res.get("n_excluded"),
    }  # fmt: skip
    cols = [res["x"], res["y"]]
    b.add("relate.association", values, "result.coefficient", cols, core=True)
    if coef is not None:
        b.add("relate.direction_strength", {"coefficient": coef, "sign": "positive" if coef > 0 else "negative" if coef < 0 else "zero", "strength": _strength(coef), "x": clean_name(res["x"]), "y": clean_name(res["y"]), "method": res["method"]}, "result.coefficient", cols)  # fmt: skip
    if (res.get("n_excluded") or 0) > 0:
        b.add("relate.exclusion", {"n_excluded": res["n_excluded"], "x_only": res.get("excluded_missing_x_only"), "y_only": res.get("excluded_missing_y_only"), "both": res.get("excluded_missing_both"), "x": clean_name(res["x"]), "y": clean_name(res["y"])}, "result.n_excluded", cols)  # fmt: skip


def _inspect(b: _Builder, res: dict[str, Any], n_rows: int) -> None:
    columns = res.get("columns", [])
    shown = columns[:MAX_INSPECT_COLUMNS]
    if len(columns) > len(shown):
        b.truncated.append("columns")
    b.add(
        "inspect.scope",
        {"n_rows": res.get("n_rows", n_rows), "n_columns": len(columns), "n_shown": len(shown)},
        "result.columns",
        [],
        core=True,
    )
    missing: list[tuple[str, int]] = []
    for i, col in enumerate(shown):
        name = clean_name(col["name"])
        base = {
            "name": name,
            "n_valid": col.get("n_valid"),
            "n_missing": col.get("n_missing"),
            "n_total": col.get("n_total"),
        }
        if (col.get("n_missing") or 0) > 0:
            missing.append((name, col["n_missing"]))
        if col.get("kind") == "numeric":
            st = col.get("stats", {})
            values = {
                **base,
                **{
                    k: _num(st.get(k))
                    for k in ("mean", "median", "q1", "q3", "iqr", "min", "max", "sample_sd")
                },
                "undefined": sorted((col.get("undefined") or {}).keys()),
            }
            b.add(
                "inspect.numeric", values, f"result.columns[{i}].stats", [col["name"]], core=i < 2
            )
            mean, median, iqr = values["mean"], values["median"], values["iqr"]
            if mean is not None and median is not None and iqr is not None and iqr > 0:
                diff = mean - median
                b.add("inspect.asymmetry", {"name": name, "mean": mean, "median": median, "iqr": iqr, "difference": diff, "ratio_to_iqr": abs(diff) / iqr, "direction": "above" if diff > 0 else "below" if diff < 0 else "equal"}, f"result.columns[{i}].stats", [col["name"]])  # fmt: skip
        else:
            b.add("inspect.text", base, f"result.columns[{i}]", [col["name"]], core=i < 2)
    if missing:
        b.add(
            "inspect.missing",
            {"columns": [{"name": n, "n_missing": m} for n, m in missing[:MAX_INSPECT_COLUMNS]]},
            "result.columns[*].n_missing",
            [n for n, _ in missing],
        )


def _group_stats(g: dict[str, Any]) -> dict[str, Any]:
    st = g.get("stats", {})
    return {"key": clean_name(g.get("key")), "n_valid": g.get("n_valid"), "n_missing": g.get("n_missing"), "n_total": g.get("n_total"),
            **{k: _num(st.get(k)) for k in ("mean", "median", "sample_sd", "min", "max")}, "undefined": sorted((g.get("undefined") or {}).keys())}  # fmt: skip


def _compare(b: _Builder, res: dict[str, Any]) -> None:
    groups = res.get("groups", [])
    shown = groups[:MAX_GROUPS]
    if len(groups) > len(shown):
        b.truncated.append("groups")
    cols = [res["group_by"], res["measure"]]
    b.add("compare.scope", {"measure": clean_name(res["measure"]), "group_by": clean_name(res["group_by"]), "n_groups": res.get("n_groups", len(groups)), "n_shown": len(shown), "n_rows": res.get("n_rows_total"), "n_missing_key": res.get("n_missing_group_key")}, "result.n_groups", cols, core=True)  # fmt: skip
    for i, g in enumerate(shown):
        b.add("compare.group", _group_stats(g), f"result.groups[{i}].stats", cols, core=i < 2)
    means = [
        (clean_name(g["key"]), _num(g["stats"].get("mean")), i)
        for i, g in enumerate(groups)
        if _num(g.get("stats", {}).get("mean")) is not None
    ]
    if len(means) >= 2:
        hi = max(means, key=lambda t: t[1])  # type: ignore[arg-type,return-value]
        lo = min(means, key=lambda t: t[1])  # type: ignore[arg-type,return-value]
        diff = hi[1] - lo[1]  # type: ignore[operator]
        ratio = hi[1] / lo[1] if lo[1] and lo[1] > 0 and hi[1] > 0 else None  # type: ignore[operator]
        # FINAL-001 Q4 (template /3): every other group tied with an extreme is named, so a tie is never hidden
        hi_also = [k for k, m, i in means if m == hi[1] and i != hi[2]]
        lo_also = [k for k, m, i in means if m == lo[1] and i != lo[2]]
        b.add("compare.extremes", {"measure": clean_name(res["measure"]), "hi_key": hi[0], "hi_mean": hi[1], "lo_key": lo[0], "lo_mean": lo[1], "difference": diff, "ratio": ratio, "truncated_input": len(groups) > MAX_GROUPS, "hi_also": hi_also, "lo_also": lo_also}, f"result.groups[{hi[2]}|{lo[2]}].stats.mean", cols)  # fmt: skip
    sizes = [
        (clean_name(g["key"]), g.get("n_valid"))
        for g in groups
        if isinstance(g.get("n_valid"), int)
    ]
    if len(sizes) >= 2:
        big = max(sizes, key=lambda t: t[1])
        small = min(sizes, key=lambda t: t[1])
        b.add("compare.balance", {"n_max": big[1], "key_max": big[0], "n_min": small[1], "key_min": small[0], "imbalanced": small[1] > 0 and big[1] / small[1] > IMBALANCE_RATIO or small[1] == 0, "ratio_rule": IMBALANCE_RATIO}, "result.groups[*].n_valid", cols)  # fmt: skip


def _cluster(b: _Builder, res: dict[str, Any]) -> None:
    features = [clean_name(f) for f in res.get("features", [])][:MAX_FEATURES]
    clusters = res.get("clusters", [])
    shown = clusters[:MAX_CLUSTERS]
    if len(clusters) > len(shown):
        b.truncated.append("clusters")
    solver, scaler = res.get("solver", {}), res.get("scaler", {})
    b.add("cluster.overview", {"k": res.get("k"), "features": features, "scaling": scaler.get("kind"), "seed": solver.get("seed"), "n_init": solver.get("n_init"), "n_eligible": res.get("n_eligible"), "n_total": res.get("n_rows_total"), "n_excluded": res.get("n_excluded"), "inertia": _num(res.get("inertia_standardized"))}, "result.k", res.get("features", []), core=True)  # fmt: skip
    n_eligible = res.get("n_eligible") or 0
    b.add("cluster.sizes", {"clusters": [{"id": c.get("id"), "size": c.get("size"), "share": (c.get("size") / n_eligible) if n_eligible and isinstance(c.get("size"), int) else None} for c in shown]}, "result.clusters[*].size", res.get("features", []), core=True)  # fmt: skip
    for i, c in enumerate(shown):
        units = c.get("original_units", {})
        means = {
            clean_name(f): _num((units.get(f) or {}).get("mean"))
            for f in res.get("features", [])[:MAX_FEATURES]
        }
        std = [_num(v) for v in c.get("centroid_standardized", [])][:MAX_FEATURES]
        b.add("cluster.centroid", {"id": c.get("id"), "size": c.get("size"), "share": (c.get("size") / n_eligible) if n_eligible and isinstance(c.get("size"), int) else None, "means": means, "standardized": std, "features": features}, f"result.clusters[{i}]", res.get("features", []), core=i < 2)  # fmt: skip
    if len(shown) >= 2:
        for f in res.get("features", [])[:MAX_FEATURES]:
            vals = [
                (c.get("id"), _num((c.get("original_units", {}).get(f) or {}).get("mean")))
                for c in shown
            ]
            vals = [(i, v) for i, v in vals if v is not None]
            if len(vals) >= 2:
                hi, lo = max(vals, key=lambda t: t[1]), min(vals, key=lambda t: t[1])
                # FINAL-001 Q4 (template /3): ties are named and the true scope (displayed clusters) is stated
                hi_also = [i for i, v in vals if v == hi[1] and i != hi[0]]
                lo_also = [i for i, v in vals if v == lo[1] and i != lo[0]]
                b.add("cluster.extremes", {"feature": clean_name(f), "hi_id": hi[0], "hi_mean": hi[1], "lo_id": lo[0], "lo_mean": lo[1], "hi_also": hi_also, "lo_also": lo_also, "n_shown": len(shown), "n_total": len(clusters)}, f"result.clusters[*].original_units.{clean_name(f)}.mean", [f])  # fmt: skip


def _corr_matrix(b: _Builder, res: dict[str, Any]) -> None:
    """Facts of a correlation matrix: scope, strongest pairs (diagonal excluded, ties kept), gaps.

    Descriptive only. No hypothesis is derived from a matrix (CORE_PLUS_ROADMAP 3.1), and the
    strongest pair is the largest stored coefficient, never a significance ranking.
    """
    names = list(res["columns"])
    coef, n, und = res["coefficients"], res["n"], res["undefined"]
    p = len(names)
    off = [(i, j) for i in range(p) for j in range(i + 1, p)]
    defined = [(i, j) for i, j in off if _num(coef[i][j]) is not None]
    undefined = [(i, j) for i, j in off if coef[i][j] is None]
    ns = [n[i][j] for i, j in off]
    lw = res.get("listwise")
    b.add("corr_matrix.scope", {"method": res["method"], "missing": res["missing"], "n_columns": p, "n_pairs": len(off), "n_defined": len(defined), "n_undefined": len(undefined), "n_total": res.get("n_rows_total"), "n_used": lw["n_used"] if lw else None, "n_excluded": lw["n_excluded"] if lw else None, "n_min": min(ns) if ns else None, "n_max": max(ns) if ns else None}, "result.coefficients", names, core=True)  # fmt: skip

    def pair(i: int, j: int) -> dict[str, Any]:
        return {"x": clean_name(names[i]), "y": clean_name(names[j]), "n": n[i][j]}

    for kind, sign in (
        ("corr_matrix.strongest_positive", 1),
        ("corr_matrix.strongest_negative", -1),
    ):
        side = [(coef[i][j], i, j) for i, j in defined if sign * coef[i][j] > 0]
        if not side:
            continue
        best = max(sign * c for c, _, _ in side) * sign
        tied = [(i, j) for c, i, j in side if c == best]
        i0, j0 = tied[0]
        b.add(kind, {"coefficient": best, "strength": _strength(best), "method": res["method"], "pairs": [pair(i, j) for i, j in tied[:MAX_MATRIX_PAIRS]], "n_tied": len(tied)}, f"result.coefficients[{i0}][{j0}]", sorted({names[k] for i, j in tied for k in (i, j)}), core=True)  # fmt: skip
    if undefined:
        b.add("corr_matrix.undefined", {"n_undefined": len(undefined), "pairs": [{**pair(i, j), "code": und[i][j]["code"]} for i, j in undefined[:MAX_MATRIX_PAIRS]]}, "result.undefined", sorted({names[k] for i, j in undefined for k in (i, j)}))  # fmt: skip
    psd = res.get("psd_diagnostic") or {}
    if psd.get("classification") == "negative_eigenvalue_beyond_tolerance":
        b.add("corr_matrix.not_psd", {"min_eigenvalue": _num(psd.get("min_eigenvalue")), "tolerance": _num(psd.get("tolerance"))}, "result.psd_diagnostic", names)  # fmt: skip
