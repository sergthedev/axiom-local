"""Correlation matrix: Pearson or Spearman for every pair of selected numeric columns (Issue #34).

Method id ``relate.corr_matrix``, result block ``axiom.result.corr_matrix/1`` (ADR 0019, ADR 0023).
Descriptive only: no p-value, interval, adjustment for other columns, causal reading, forecast or
regression.

* Every off-diagonal cell is the verified pair kernel :func:`axiom.kernels.correlate` (ADR 0004) on
  that cell's rows, so the accuracy criterion, range guards and undefined reasons are exactly those
  of the ``relate`` operation. Only the upper triangle is computed; the lower triangle is a copy, so
  the matrix is exactly symmetric.
* The diagonal is ``1.0`` when the column, paired with itself, passes the same guards (at least
  :data:`~axiom.kernels.MIN_PAIRS` values, not constant, and for Pearson not near-constant);
  otherwise ``None`` with that guard's reason. It is never a computed approximation of 1.
* Missing data is an explicit plan policy, never a default. ``pairwise``: each cell uses the rows
  where both of its columns have a value, so ``n`` differs per cell. ``listwise``: only rows with a
  value in every selected column are used, one ``n`` for the whole matrix.
* A pairwise matrix need not be positive semi-definite (R ``cor`` documentation, REF-015). When
  every cell is finite, the smallest eigenvalue is reported as a disclosed diagnostic with an a
  priori tolerance and a three-way classification. Nothing is repaired, and positive
  semi-definiteness is never asserted from an approximate eigenvalue.
* Resources: a work proxy (rows times computed cells, times a sort factor for Spearman) is capped at
  binding (:func:`axiom.plan.corr_matrix_work`); memory beyond the dataset is one pair of columns'
  rows at a time plus the ``p x p`` output. An optional ``cancel`` callable is checked between
  cells.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from .errors import ComputationError
from .ingest import Dataset
from .kernels import MIN_PAIRS, correlate
from .limits import Limits
from .ops_common import capped_ordinals, warn
from .plan import CorrMatrixPlan

RESULT_VERSION = "axiom.result.corr_matrix/1"
METHOD_ID = "relate.corr_matrix"
# Closed vocabularies of the result block (also enforced by the Passport schema).
UNDEFINED_CODES = ("insufficient_data", "constant_input", "near_constant_input")
PSD_NOT_COMPUTED_REASONS = (
    "listwise_psd_in_exact_arithmetic",
    "matrix_has_undefined_cells",
    "eigenvalue_not_finite",
    "eigenvalue_not_converged",
)
PSD_CLASSIFICATIONS = (
    "negative_eigenvalue_beyond_tolerance",
    "inconclusive_within_tolerance",
    "no_negative_eigenvalue_beyond_tolerance",
)

# Project conventions (not statistical thresholds): small-sample warning below 10 rows (as in
# relate); n-variation warning when the largest pairwise n is at least twice the smallest.
SMALL_PAIRS_N = 10
N_VARIATION_FACTOR = 2
# Weyl term of the eigenvalue tolerance: every cell is within 1e-12 of its exact value (ADR 0004),
# so the perturbation matrix has spectral norm at most p * 1e-12.
CELL_ABS_ERROR = 1e-12


def _check_cancel(cancel: Callable[[], bool] | None, done: int, total: int) -> None:
    if cancel is not None and cancel():
        raise ComputationError(
            "cancelled", "the correlation matrix was cancelled", cells_done=done, cells_total=total
        )


def psd_tolerance(p: int, frobenius_norm: float) -> float:
    """A priori tolerance for the smallest eigenvalue of a ``p x p`` finite correlation matrix.

    ``p * 1e-12`` bounds the effect of the per-cell error (Weyl); ``p * p * 2**-52 * ||A||_F`` is a
    conservative allowance for the backward error of a symmetric eigensolver (a modest multiple of
    ``p * eps * ||A||``). A project convention fixed in the EXP-014 pre-registration, not a proven
    bound for every LAPACK build.
    """
    return p * CELL_ABS_ERROR + p * p * 2.0**-52 * frobenius_norm


def _psd_diagnostic(missing: str, coefficients: list[list[float | None]]) -> dict[str, Any]:
    empty = {"min_eigenvalue": None, "tolerance": None, "classification": None}
    # Undefined cells take precedence for both policies: a matrix with a null cell is not a
    # correlation matrix, so nothing about positive semi-definiteness can be said of it.
    if any(v is None for row in coefficients for v in row):
        return {"status": "not_computed", "reason": "matrix_has_undefined_cells", **empty}
    if missing == "listwise":
        # A fully defined listwise matrix is a Gram matrix of the same rows: positive
        # semi-definite in exact arithmetic, so no approximate check is reported.
        return {"status": "not_computed", "reason": "listwise_psd_in_exact_arithmetic", **empty}
    import numpy as np
    from threadpoolctl import threadpool_limits

    matrix = np.array(coefficients, dtype=np.float64)
    try:
        with threadpool_limits(limits=1):
            eigenvalues = np.linalg.eigvalsh(matrix)  # LAPACK _syevd; ascending order
    except np.linalg.LinAlgError:  # the only documented failure: no convergence
        return {"status": "not_computed", "reason": "eigenvalue_not_converged", **empty}
    smallest = float(eigenvalues[0])
    if not math.isfinite(smallest):
        return {"status": "not_computed", "reason": "eigenvalue_not_finite", **empty}
    tol = psd_tolerance(len(coefficients), float(np.linalg.norm(matrix)))
    if smallest < -tol:
        classification = "negative_eigenvalue_beyond_tolerance"
    elif smallest <= tol:
        classification = "inconclusive_within_tolerance"
    else:
        classification = "no_negative_eigenvalue_beyond_tolerance"
    return {
        "status": "computed",
        "reason": None,
        "min_eigenvalue": smallest + 0.0,
        "tolerance": tol,
        "classification": classification,
    }


def _undefined(code: str, names: list[str]) -> dict[str, Any]:
    return {"code": code, "columns": names}


def run_corr_matrix(
    ds: Dataset,
    plan: CorrMatrixPlan,
    limits: Limits,
    cancel: Callable[[], bool] | None = None,
) -> tuple[dict[str, Any], list]:
    names = list(plan.columns)
    p = len(names)
    cols = [ds.columns[name] for name in names]
    n_total = ds.n_rows
    rows = range(n_total)
    present = [[v is not None for v in col] for col in cols]

    listwise_rows: list[int] | None = None
    listwise: dict[str, Any] | None = None
    if plan.missing == "listwise":
        listwise_rows = [i for i in rows if all(mask[i] for mask in present)]
        kept = set(listwise_rows)
        excluded = [i + 1 for i in rows if i not in kept]
        listwise = {
            "n_used": len(listwise_rows),
            "n_excluded": len(excluded),
            "excluded": capped_ordinals(excluded, limits),
        }

    coefficients: list[list[float | None]] = [[None] * p for _ in range(p)]
    n_matrix: list[list[int]] = [[0] * p for _ in range(p)]
    undefined: list[list[dict[str, Any] | None]] = [[None] * p for _ in range(p)]
    total_cells = p * (p + 1) // 2
    done = 0
    for i in range(p):
        for j in range(i, p):
            _check_cancel(cancel, done, total_cells)
            if listwise_rows is not None:
                used = listwise_rows
            else:
                pi, pj = present[i], present[j]
                used = [r for r in rows if pi[r] and pj[r]]
            xs = [cols[i][r] for r in used]
            if i == j:
                value, reason = correlate(xs, xs, plan.method)
                cell = (
                    None
                    if reason is None
                    else _undefined(reason[0], [names[i]] if reason[1] else [])
                )
                coefficient = None if reason is not None else 1.0
            else:
                ys = [cols[j][r] for r in used]
                coefficient, reason = correlate(xs, ys, plan.method)
                cell = None
                if reason is not None:
                    role = {"x": names[i], "y": names[j]}
                    cell = _undefined(reason[0], [role[r] for r in reason[1]])
            coefficients[i][j] = coefficients[j][i] = coefficient
            n_matrix[i][j] = n_matrix[j][i] = len(used)
            undefined[i][j] = cell
            undefined[j][i] = None if cell is None else {**cell, "columns": list(cell["columns"])}
            done += 1

    # Checkpoints after the last cell and after the diagnostic: a cancellation observed before the
    # result is returned always yields no result. A request arriving after the last checkpoint is
    # too late and the run completes (the kernel and the eigensolver are never interrupted).
    _check_cancel(cancel, done, total_cells)
    per_column = [
        {"name": name, "n_valid": sum(mask), "n_missing": n_total - sum(mask)}
        for name, mask in zip(names, present, strict=True)
    ]
    psd = _psd_diagnostic(plan.missing, coefficients)
    _check_cancel(cancel, done, total_cells)
    result: dict[str, Any] = {
        "result_version": RESULT_VERSION,
        "method_id": METHOD_ID,
        "method": plan.method,
        "missing": plan.missing,
        "columns": names,
        "n_rows_total": n_total,
        "minimum_n": MIN_PAIRS,
        "coefficients": coefficients,
        "n": n_matrix,
        "undefined": undefined,
        "per_column": per_column,
        "listwise": listwise,
        "psd_diagnostic": psd,
    }
    return result, _warnings(plan, n_matrix, coefficients, psd)


def _warnings(
    plan: CorrMatrixPlan,
    n_matrix: list[list[int]],
    coefficients: list[list[float | None]],
    psd: dict[str, Any],
) -> list[dict[str, str]]:
    pearson = plan.method == "pearson"
    warns = [
        warn("not_causal", "a correlation coefficient does not establish causation"),
        warn(
            "not_adjusted",
            "each cell is a pairwise association, not adjusted for the other selected columns",
        ),
        warn(
            "linear_only" if pearson else "monotonic_only",
            "Pearson measures linear association only; zero does not imply independence"
            if pearson
            else "Spearman measures monotonic association (average ranks for ties)",
        ),
    ]
    p = len(n_matrix)
    off = [(i, j) for i in range(p) for j in range(i + 1, p)]
    n_undefined = sum(1 for i, j in off if coefficients[i][j] is None)
    if n_undefined:
        warns.append(
            warn("undefined_cells", f"{n_undefined} of {len(off)} column pairs are undefined")
        )
    if any(coefficients[i][j] is not None and n_matrix[i][j] < SMALL_PAIRS_N for i, j in off):
        warns.append(
            warn("small_sample", f"some defined cells have fewer than {SMALL_PAIRS_N} rows")
        )
    if plan.missing == "pairwise":
        ns = [n_matrix[i][j] for i, j in off]
        if ns and (
            min(ns) == 0 and max(ns) > 0 or min(ns) > 0 and max(ns) >= N_VARIATION_FACTOR * min(ns)
        ):
            warns.append(
                warn(
                    "n_varies",
                    f"pairwise row counts range from {min(ns)} to {max(ns)}: "
                    "cells describe different rows",
                )
            )
        if psd["classification"] == "negative_eigenvalue_beyond_tolerance":
            warns.append(
                warn(
                    "not_positive_semidefinite",
                    "the pairwise matrix has a negative eigenvalue beyond the tolerance; it is "
                    "not the correlation matrix of one data set and is reported unchanged",
                )
            )
    return warns
