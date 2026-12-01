"""Core+ method registry (``axiom.method-registry/1``, ADR 0019 decision 1; Issue #34).

One data entry per Core+ method. It records what each method promises and where its evidence
lives; it is not a dispatch table (execution stays in :mod:`.engine`).
``tests/test_method_registry.py`` iterates the registry, so a method without its plan tag, result
version, oracle tests, Guard rule, interface contract, insight facts and EN/TR method cards fails
CI. The four original operations predate the registry and are documented by ADR 0004 to ADR 0006;
they are not listed here.

``expert_review`` is ``"pending"`` until an independent reviewer signs; no entry names a reviewer
it does not have.
"""

from __future__ import annotations

from typing import Any

from . import ops_corr_matrix as corr
from .plan import MAX_CORR_COLUMNS, MAX_CORR_MATRIX_WORK, MIN_CORR_COLUMNS

REGISTRY_VERSION = "axiom.method-registry/1"

METHODS: tuple[dict[str, Any], ...] = (
    {
        "method_id": corr.METHOD_ID,
        "stage": "CP1",
        "operation": "corr_matrix",
        "plan_schema": "axiom.plan/1",
        "result_version": corr.RESULT_VERSION,
        "estimand": (
            "Pearson product-moment or Spearman rank correlation for every pair of the "
            "selected numeric columns; descriptive, no inference"
        ),
        "inputs": {
            "columns": f"{MIN_CORR_COLUMNS} to {MAX_CORR_COLUMNS} distinct numeric columns",
            "method": ["pearson", "spearman"],
            "missing": ["pairwise", "listwise"],
        },
        "assumptions": [
            "Pearson describes linear association only; Spearman monotone association only",
            "pairwise cells can describe different rows; the matrix need not be positive "
            "semi-definite",
            "association is not causation; no p-values, intervals or multiplicity adjustment",
        ],
        "missing_policy": "explicit in the plan (pairwise or listwise); no default",
        "undefined_reasons": list(corr.UNDEFINED_CODES),
        "diagnostics": {
            "psd": list(corr.PSD_CLASSIFICATIONS),
            "psd_not_computed": list(corr.PSD_NOT_COMPUTED_REASONS),
        },
        "kernel": "axiom.kernels.correlate (the Relate kernel, reused unchanged)",
        "workload_cap": {"proxy": "rows * p(p+1)/2 * w", "max": MAX_CORR_MATRIX_WORK},
        "cancellable": True,
        "oracle_tests": ["tests/test_corr_matrix.py", "tests/test_corr_matrix_confirmation.py"],
        "integration_tests": [
            "tests/test_corr_matrix_studio.py",
            "studio/src/test/corrmatrix.test.tsx",
        ],
        "tolerances": "docs/evidence/experiments/EXP-014-corr-matrix-validation/PREREGISTRATION.md",
        "guard": {"routes": ["manual"], "model_route": "refused (manual-only operation)"},
        "ui_contract": "studio/src/components/CorrMatrix.tsx",
        "insight_facts": [
            "corr_matrix.scope",
            "corr_matrix.strongest_positive",
            "corr_matrix.strongest_negative",
            "corr_matrix.undefined",
            "corr_matrix.not_psd",
        ],
        "insight_mode": "deterministic_only",
        "method_cards": {
            "en": "docs/methods/relate.corr_matrix.en.md",
            "tr": "docs/methods/relate.corr_matrix.tr.md",
        },
        "references": ["REF-007", "REF-010", "REF-011", "REF-015", "REF-079"],
        "decision": "docs/decisions/0023-correlation-matrix.md",
        "expert_review": "pending",
    },
)


def method(method_id: str) -> dict[str, Any]:
    """The registry entry for ``method_id`` (KeyError if absent)."""
    for entry in METHODS:
        if entry["method_id"] == method_id:
            return entry
    raise KeyError(method_id)
