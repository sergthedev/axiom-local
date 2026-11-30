"""INT-001B T2 review revision (PR #38, Technical Lead comment 7293435731): regression tests.

Written before the fixes. Synthetic schemas and hand-written requests and candidates only.
"""

from __future__ import annotations

import pytest

from _understand_fixtures import MACRO_SHAPE, cand, view
from axiom_router.understand import understand
from axiom_router.verdict import CHECK_IDS, verify

MACRO = view(MACRO_SHAPE)
MINUS_SIGNS = ("-", "−", "–", "‒", "﹣", "－")


def _v(text, candidate, schema=MACRO):
    return verify(candidate, understand(text, schema), schema, route="model")


# --------------------------------------------------------------------------- 1. signed k


@pytest.mark.parametrize("sign", MINUS_SIGNS)
@pytest.mark.parametrize(
    "template",
    [
        "cluster year and gdp_growth_pct into {s}4 clusters",
        "cluster year and gdp_growth_pct into {s} 4 clusters",
        "cluster year and gdp_growth_pct; cluster count is {s}4",
        "cluster year and gdp_growth_pct, number of clusters {s}4",
        "year ve gdp_growth_pct kümele, küme sayısı {s}4",
        "k-means of year and gdp_growth_pct with k={s}4",
        "k-means of year and gdp_growth_pct with k = {s}4",
        "year ve gdp_growth_pct değerlerini {s}4 kümeye ayır",
    ],
)
def test_a_negative_k_is_never_read_as_positive(sign, template) -> None:
    text = template.format(s=sign)
    r = understand(text, MACRO)
    assert r.k.value is None and 4 not in r.k.values, (text, r.k)
    assert r.k.status == "invalid", (text, r.k)
    assert not r.clear and r.candidate is None and "k" not in r.proposal.prefilled
    plan = cand(action="PLAN", operation="cluster", features=["c1", "c2"], k=4)
    assert verify(plan, r, MACRO, route="model").outcome != "consistent"


@pytest.mark.parametrize(
    "text",
    [
        "cluster year and gdp_growth_pct into +4 clusters",
        "k-means of year and gdp_growth_pct with k=+4",
    ],
)
def test_an_explicitly_signed_positive_k_fails_closed(text) -> None:
    r = understand(text, MACRO)
    assert r.k.status == "invalid" and not r.clear


@pytest.mark.parametrize(
    ("text", "k"),
    [
        ("cluster year and gdp_growth_pct into 4 clusters", 4),
        ("cluster year and gdp_growth_pct into four-cluster groups", 4),
        ("cluster year and gdp_growth_pct; cluster count is 4", 4),
        ("cluster year and gdp_growth_pct, number of clusters: 4", 4),
        ("k-means of year and gdp_growth_pct with k=4", 4),
        ("for 2024-2025, cluster year and gdp_growth_pct into 4 clusters", 4),
        ("2024 için year ve gdp_growth_pct değerlerini 4 kümeye ayır", 4),
    ],
)
def test_positive_counts_and_unrelated_years_still_work(text, k) -> None:
    r = understand(text, MACRO)
    assert r.k.status == "stated" and r.k.value == k, (text, r.k)
    assert r.clear


@pytest.mark.parametrize(
    "text",
    [
        "cluster year and gdp_growth_pct; cluster count is. 4 is my lucky number",
        "cluster year and gdp_growth_pct, number of clusters (see table 4)",
        "cluster year and gdp_growth_pct, number of clusters, 4 times",
        "cluster year and gdp_growth_pct; küme sayısı? 4 değil",
    ],
)
def test_a_count_phrase_does_not_reach_across_punctuation(text) -> None:
    r = understand(text, MACRO)
    assert not any(f.form == "count_phrase" for f in r.k.forms), (text, r.k.forms)
    assert not r.clear


# --------------------------------------------------------------------------- 2. blocked readings


def test_reading_admissibility_is_a_closed_check() -> None:
    assert "reading_admissible" in CHECK_IDS


@pytest.mark.parametrize(
    ("text", "candidate", "blocker"),
    [
        ("summarize year​", {"operation": "inspect", "columns": ["c1"]}, "format_characters"),
        ("summarize ‮year", {"operation": "inspect", "columns": ["c1"]}, "format_characters"),
        (
            "summarize year without gdp_growth_pct",
            {"operation": "inspect", "columns": ["c1"]},
            "negation",
        ),
        (
            "Pearson correlation of year and gdp_growth_pct, not Spearman",
            {"operation": "relate", "x": "c1", "y": "c2", "method": "pearson"},
            "negation",
        ),
        (
            "summarize year, k=4",
            {"operation": "inspect", "columns": ["c1"]},
            "unexpected_parameter",
        ),
    ],
)
def test_a_blocked_reading_never_gives_a_consistent_verdict(text, candidate, blocker) -> None:
    r = understand(text, MACRO)
    assert blocker in r.missing and not r.clear
    v = verify(cand(action="PLAN", **candidate), r, MACRO, route="model")
    assert v.outcome != "consistent", (text, v.to_dict())
    assert v.result("reading_admissible") == "insufficient_evidence"


def test_blocked_readings_from_names_and_the_mention_cap() -> None:
    schema = view([("k=9", "numeric"), ("beta", "numeric")])
    r = understand("summarize k=9 and beta", schema)
    assert "cue_inside_column_name" in r.missing
    v = verify(
        cand(action="PLAN", operation="inspect", columns=["c1", "c2"]), r, schema, route="model"
    )
    assert v.outcome == "insufficient_evidence"
    wide = view([(f"w{i}x", "numeric") for i in range(64)])
    text = "summarize " + " ".join(f"w{i}x w{i}y" for i in range(64))
    r = understand(text[:2000], wide)
    if "too_many_mentions" in r.missing:
        v = verify(cand(action="PLAN", operation="inspect", columns=["c1"]), r, wide, route="model")
        assert v.outcome != "consistent"


def test_infeasible_unsupported_and_discrepancy_keep_priority_over_admissibility() -> None:
    v = _v(
        "summarize year​ and compare",
        cand(action="PLAN", operation="cluster", features=["c1"], k=99),
    )
    assert v.outcome == "infeasible"
    v = _v(
        "regression of year on gdp_growth_pct​",
        cand(action="PLAN", operation="relate", x="c1", y="c2", method="pearson"),
    )
    assert v.outcome == "unsupported"
    v = _v(
        "cluster year and gdp_growth_pct into 4 clusters​",
        cand(action="PLAN", operation="cluster", features=["c1", "c2"], k=5),
    )
    assert v.outcome == "discrepancy"


def test_matching_refusal_and_targeted_clarification_stay_distinguishable() -> None:
    rej = cand(action="REJECT", reason="regression")
    assert _v("regression of year on gdp_growth_pct", rej).outcome == "consistent"
    clar = cand(
        action="CLARIFY",
        reason="missing_correlation_method",
        operation="relate",
        columns=["c1", "c2"],
    )
    v = _v("correlation of year and gdp_growth_pct", clar)
    assert v.outcome == "consistent", v.to_dict()
    assert v.result("reading_admissible") == "pass"


# --------------------------------------------------------------------------- 3. clarifications


def test_clarification_is_checked_against_the_reading() -> None:
    assert "clarification_supported" in CHECK_IDS


@pytest.mark.parametrize(
    ("text", "clarify", "expected"),
    [
        # contradicted by what the reader established
        ("summarize year", {"reason": "missing_column", "operation": "inspect"}, "fail"),
        ("summarize year", {"reason": "missing_column"}, "fail"),
        (
            "Pearson correlation of year and gdp_growth_pct",
            {"reason": "missing_column", "operation": "relate"},
            "fail",
        ),
        (
            "cluster year and gdp_growth_pct into 4 clusters",
            {"reason": "missing_cluster_count", "operation": "cluster"},
            "fail",
        ),
        (
            "Spearman correlation of year and gdp_growth_pct",
            {"reason": "missing_correlation_method", "operation": "relate"},
            "fail",
        ),
        (
            "summarize year",
            {"reason": "missing_operation"},
            "fail",
        ),
        # genuine targeted clarifications
        ("summarize", {"reason": "missing_column", "operation": "inspect"}, "pass"),
        (
            "Pearson correlation of year",
            {"reason": "missing_column", "operation": "relate"},
            "pass",
        ),
        (
            "cluster year and gdp_growth_pct",
            {"reason": "missing_cluster_count", "operation": "cluster"},
            "pass",
        ),
        (
            "correlation of year and gdp_growth_pct",
            {"reason": "missing_correlation_method", "operation": "relate"},
            "pass",
        ),
        ("year and gdp_growth_pct", {"reason": "missing_operation"}, "pass"),
        # nothing objective either way
        ("please help", {"reason": "column_not_found"}, "insufficient_evidence"),
    ],
)
def test_clarification_reasons(text, clarify, expected) -> None:
    v = _v(text, cand(action="CLARIFY", **clarify))
    results = {v.result("clarification_supported")}
    if clarify["reason"] == "missing_cluster_count":
        results.add(v.result("k_matches_request"))
    if clarify["reason"] == "missing_correlation_method":
        results.add(v.result("method_matches_request"))
    if expected == "fail":
        assert "fail" in results and v.outcome == "discrepancy", v.to_dict()
    elif expected == "pass":
        assert "fail" not in results and v.result("clarification_supported") in (
            "pass",
            "not_applicable",
        ), v.to_dict()
    else:
        assert v.outcome == "insufficient_evidence", v.to_dict()


def test_clarification_column_ids_must_exist() -> None:
    v = _v(
        "summarize",
        cand(action="CLARIFY", reason="missing_column", operation="inspect", columns=["c99"]),
    )
    assert v.result("clarification_supported") == "fail" and v.outcome == "discrepancy"


def test_recorded_request_3_clarification_still_a_discrepancy() -> None:
    from _understand_fixtures import PROVINCES_SHAPE, RECORDED_CANDIDATE_3, REQUEST_3
    from axiom_router.contract import parse_candidate

    prov = view(PROVINCES_SHAPE)
    v = verify(
        parse_candidate(RECORDED_CANDIDATE_3), understand(REQUEST_3, prov), prov, route="model"
    )
    assert v.outcome == "discrepancy" and v.result("k_matches_request") == "fail"
