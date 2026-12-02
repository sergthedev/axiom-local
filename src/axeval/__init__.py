"""AXEVAL: preparation tooling for the independent AX-01 evaluation (INT-001C-0, Issue #35).

Draft tooling only. It validates item records, groups items into split-assignment components,
assigns whole components to splits, checks cross-split leakage, computes inter-annotator
agreement and planning arithmetic for interval bounds. It does **not** score any system, run a
model, read a sealed, validation or held-out file, or collect data. It is tested on tiny invented
fixtures only (``tests/fixtures/axeval``), which are not an evaluation corpus.

Independence: this package imports only the Python standard library. It never imports the system
under evaluation (``axiom_router``, ``axiom_studio``) or the AXBENCH tooling written for earlier,
self-authored benchmarks, so the evaluation cannot silently share normalisation or vocabulary
with the router it will one day measure (ADR 0024).
"""

from __future__ import annotations

ITEM_SCHEMA_VERSION = "axeval.item/0.1-draft"
TOOL_VERSION = "axeval/0.1-draft"

__all__ = ["ITEM_SCHEMA_VERSION", "TOOL_VERSION"]
