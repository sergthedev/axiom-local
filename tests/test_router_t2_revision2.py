"""INT-001B T2 second review revision (PR #38, Technical Lead comment 7293665324).

Written before the fixes. Synthetic schemas and hand-written requests and candidates only.
"""

from __future__ import annotations

import pytest

from _understand_fixtures import (
    MACRO_SHAPE,
    PROVINCES_SHAPE,
    RECORDED_CANDIDATE_3,
    REQUEST_3,
    cand,
    view,
)
from axiom_router.contract import parse_candidate
from axiom_router.understand import MAX_MENTIONS, understand
from axiom_router.verdict import verify

MACRO = view(MACRO_SHAPE)
PROV = view(PROVINCES_SHAPE)

# ---- 1. signs and whitespace

WHITESPACE = ("\n", "\r\n", " \n ", " ", " ", "　", "\t\n", " ")
SIGNS = ("-", "−", "+")
TEMPLATES = (
    "cluster year and gdp_growth_pct into {s}{w}4 clusters",
    "k-means of year and gdp_growth_pct with k={s}{w}4",
    "k-means of year and gdp_growth_pct with k ={w}{s}{w}4",
    "cluster year and gdp_growth_pct; cluster count is {s}{w}4",
    "year ve gdp_growth_pct değerlerini {s}{w}4 kümeye ayır",
)


@pytest.mark.parametrize("template", TEMPLATES)
@pytest.mark.parametrize("sign", SIGNS)
@pytest.mark.parametrize("ws", WHITESPACE)
def test_a_sign_is_seen_through_any_allowed_whitespace(template, sign, ws) -> None:
    text = template.format(s=sign, w=ws)
    r = understand(text, MACRO)
    assert not r.clear and r.candidate is None, (repr(text), r.k)
    assert r.k.value is None and r.k.status != "stated", (repr(text), r.k)
    assert "k" not in r.proposal.prefilled


@pytest.mark.parametrize("ws", WHITESPACE)
def test_ranges_and_unrelated_years_are_unchanged_across_whitespace(ws) -> None:
    r = understand(f"cluster year and gdp_growth_pct into 3{ws}-{ws}5 clusters", MACRO)
    assert r.k.status == "range"
    r = understand(f"for 2024 -{ws}cluster year and gdp_growth_pct into 4 clusters", MACRO)
    assert r.k.status == "stated" and r.k.value == 4
    r = understand(f"cluster year and gdp_growth_pct{ws}into 4 clusters", MACRO)
    assert r.k.status == "stated" and r.k.value == 4 and r.clear


# ---- 2. clarification relevance


@pytest.mark.parametrize(
    ("text", "fields"),
    [
        ("summarize year", {"reason": "missing_cluster_count"}),
        ("summarize year", {"reason": "missing_correlation_method"}),
        ("summarize year", {"reason": "missing_cluster_count", "operation": "inspect"}),
        ("summarize year", {"reason": "missing_correlation_method", "operation": "inspect"}),
        (
            "cluster year and gdp_growth_pct",
            {"reason": "missing_correlation_method", "operation": "cluster"},
        ),
        ("correlation of year and gdp_growth_pct", {"reason": "missing_cluster_count"}),
    ],
)
def test_an_irrelevant_parameter_clarification_is_a_discrepancy(text, fields) -> None:
    v = verify(cand(action="CLARIFY", **fields), understand(text, MACRO), MACRO, route="model")
    assert v.result("clarification_supported") == "fail", v.to_dict()
    assert v.outcome == "discrepancy"


@pytest.mark.parametrize(
    ("text", "fields"),
    [
        ("year and gdp_growth_pct", {"reason": "missing_cluster_count"}),
        ("year and gdp_growth_pct", {"reason": "missing_correlation_method"}),
        ("year and gdp_growth_pct", {"reason": "missing_cluster_count", "operation": "cluster"}),
    ],
)
def test_unresolved_operation_relevance_is_not_agreement(text, fields) -> None:
    v = verify(cand(action="CLARIFY", **fields), understand(text, MACRO), MACRO, route="model")
    assert v.result("clarification_supported") == "insufficient_evidence", v.to_dict()
    assert v.outcome != "consistent"


@pytest.mark.parametrize(
    ("text", "fields"),
    [
        ("cluster year and gdp_growth_pct", {"reason": "missing_cluster_count"}),
        (
            "cluster year and gdp_growth_pct",
            {"reason": "missing_cluster_count", "operation": "cluster"},
        ),
        ("correlation of year and gdp_growth_pct", {"reason": "missing_correlation_method"}),
        (
            "correlation of year and gdp_growth_pct",
            {"reason": "missing_correlation_method", "operation": "relate"},
        ),
    ],
)
def test_genuine_parameter_clarifications_stay_consistent(text, fields) -> None:
    v = verify(cand(action="CLARIFY", **fields), understand(text, MACRO), MACRO, route="model")
    assert v.result("clarification_supported") == "pass", v.to_dict()
    assert v.outcome == "consistent", v.to_dict()


def test_recorded_request_3_is_still_a_discrepancy_on_k() -> None:
    r = understand(REQUEST_3, PROV)
    v = verify(parse_candidate(RECORDED_CANDIDATE_3), r, PROV, route="model")
    assert v.outcome == "discrepancy"
    assert v.result("k_matches_request") == "fail"
    assert v.result("clarification_supported") == "pass"


def test_the_mention_cap_fixture_actually_triggers_the_cap() -> None:
    schema = view([(f"w{i}x", "numeric") for i in range(64)])
    text = (
        "summarize "
        + " ".join(f"w{i}x" for i in range(64))
        + " "
        + " ".join(f"w{i}xs" for i in range(10))
    )
    assert len(text) <= 2000
    r = understand(text, schema)
    assert "too_many_mentions" in r.missing and len(r.mentions) == MAX_MENTIONS
    v = verify(cand(action="PLAN", operation="inspect", columns=["c1"]), r, schema, route="model")
    assert v.result("reading_admissible") == "insufficient_evidence"
    assert v.outcome != "consistent"
