"""Synthetic schema fixtures for the INT-001B T2 understanding and verifier tests.

Every schema here is constructed in code from (name, kind) pairs; no dataset file is read and no row
or value exists. The two "recorded shape" schemas reuse only the *header names and kinds* documented
in ``docs/evidence/studio-005/DATA_SOURCES.md`` so that the STUDIO-005 request shapes can be
replayed as designed behaviour; they are not data and not an evaluation.
"""

from __future__ import annotations

from axiom_router.contract import parse_candidate
from axiom_router.schema import SchemaView, project_columns

MACRO_SHAPE = (
    ("year", "numeric"),
    ("gdp_growth_pct", "numeric"),
    ("cpi_inflation_pct", "numeric"),
    ("unemployment_pct", "numeric"),
    ("exports_pct_gdp", "numeric"),
    ("gdp_per_capita_usd_2015", "numeric"),
    ("fdi_inflow_pct_gdp", "numeric"),
)

PROVINCES_SHAPE = (
    ("province_code", "text"),
    ("province", "text"),
    ("nuts1_region", "text"),
    ("nuts2_code", "text"),
    ("population_2024", "numeric"),
    ("gdp_per_capita_eur_2015", "numeric"),
    ("gdp_per_capita_eur_2024", "numeric"),
    ("gdp_per_capita_pps_2024", "numeric"),
    ("gdp_per_capita_pps_index_eu27_2024", "numeric"),
    ("gdp_mio_eur_2024", "numeric"),
)

# Request texts of the STUDIO-005 model-request ledger (planner requests #1, #3 and #4; #4 has the
# same wording as #1). Requests #2 and #5 were Insights selections with no request text.
REQUEST_1 = "Enflasyon ile ekonomik büyüme arasında bir ilişki var mı?"
REQUEST_3 = "İlleri nüfus ve kişi başı GSYH (PPS) değerlerine göre 4 kümeye ayır."
REQUEST_4 = REQUEST_1

# The candidates the installed model produced for those requests, as recorded in the ledger.
RECORDED_CANDIDATE_1 = (
    '{"version":"axiom.candidate/1","action":"PLAN","operation":"compare",'
    '"group_by":"c3","measure":"c2"}'
)
RECORDED_CANDIDATE_3 = (
    '{"version":"axiom.candidate/1","action":"CLARIFY","reason":"missing_cluster_count"}'
)

MIXED = (
    ("region", "text"),
    ("income", "numeric"),
    ("household income", "numeric"),
    ("age", "numeric"),
    ("ücret", "numeric"),
    ("şehir", "text"),
    ("hane_geliri", "numeric"),
)

ALL_NUMERIC = (("alpha", "numeric"), ("beta", "numeric"), ("gamma", "numeric"))


def view(columns) -> SchemaView:
    return project_columns(list(columns))


def cand(**fields):
    import json

    return parse_candidate(
        json.dumps({"version": "axiom.candidate/1", **fields}, ensure_ascii=False)
    )
