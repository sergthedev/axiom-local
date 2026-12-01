"""Tests of the evaluation preparation tooling (INT-001C-0 T6, Issue #35).

Everything here runs on invented fixtures (``tests/fixtures/axeval``) or on seeded random inputs
built in the test. No evaluation item, model, sealed, validation or held-out file is touched, and
no system is scored.
"""

from __future__ import annotations

import ast
import json
import random
import sys
from collections import Counter
from fractions import Fraction
from itertools import combinations
from pathlib import Path

import pytest

from axeval import __main__ as cli
from axeval.agreement import (
    alpha_from_rows,
    cohen_kappa,
    krippendorff_alpha_nominal,
    percent_agreement,
)
from axeval.bounds import (
    binomial_upper_bound,
    cluster_bootstrap,
    design_effect,
    effective_n,
    items_needed_for_zero_event_bound,
    wilson_interval,
)
from axeval.errors import InputError
from axeval.items import Item, ItemError, Outcome, check_collection, load_jsonl, parse_item
from axeval.leakage import Thresholds, leakage_report
from axeval.normalize import (
    char_ngrams,
    edit_ratio_at_most,
    header_set,
    jaccard,
    norm_case,
    norm_fold,
    schema_fingerprint,
)
from axeval.splits import assign, components, straddling_groups

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "axeval"


def _raw(**over):
    base = {
        "item_id": "FIX-900",
        "fictional_fixture": True,
        "request": "[FIXTURE] mean of fx_a",
        "language": "en",
        "item_type": "SU",
        "schema_family": "fx-fam-9",
        "headers": ["fx_a", "fx_b"],
        "author_id": "fx-author-9",
        "lineage_id": "fx-lin-900",
        "acceptable": [{"action": "PLAN", "plan": {"op": "inspect", "columns": ["fx_a"]}}],
    }
    base.update(over)
    return base


def _item(i, author, family, lineage, request=None, headers=None, paraphrase_of=None) -> Item:
    return Item(
        item_id=f"FIX-{i:04d}",
        fictional_fixture=True,
        request=request or f"[FIXTURE] invented request {i}",
        language="en",
        item_type="SU",
        schema_family=family,
        headers=tuple(headers or (f"fx_{family}_a", f"fx_{family}_b")),
        author_id=author,
        lineage_id=lineage,
        acceptable=(Outcome("PLAN", plan={"op": "inspect"}),),
        paraphrase_of=paraphrase_of,
    )


def _random_items(rng: random.Random, n: int) -> list[Item]:
    authors = [f"a{j}" for j in range(rng.randint(1, 8))]
    families = [f"f{j}" for j in range(rng.randint(1, 8))]
    items = []
    for i in range(n):
        link = f"FIX-{rng.randrange(i):04d}" if i and rng.random() < 0.1 else None
        items.append(
            _item(
                i,
                rng.choice(authors),
                rng.choice(families),
                f"l{rng.randrange(n)}",
                paraphrase_of=link,
            )
        )
    return items


# --- fixtures and items


def test_fixtures_are_fictional_and_load():
    for name in ("items_feasible.jsonl", "items_entangled.jsonl"):
        items = load_jsonl(FIX / name)
        assert items
        for item in items:
            assert item.fictional_fixture is True
            assert item.item_id.startswith("FIX-")
            assert item.request.startswith(("[FIXTURE]", "[FİKSTÜR]"))
            assert all(h.startswith("fx_") for h in item.headers)
    for line in (FIX / "labels.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        assert row["item_id"].startswith("FIX-") and row["rater_id"].startswith("fx-rater-")


def test_item_validation_rejects_bad_records():
    parse_item(_raw())
    bad = [
        _raw(language="de"),
        _raw(item_type="XX"),
        _raw(acceptable=[]),
        _raw(headers=[]),
        _raw(request="  "),
        _raw(fictional_fixture="yes"),
        _raw(item_id="has space"),
        _raw(extra_field=1),
        _raw(schema_version="axeval.item/9"),
        _raw(paraphrase_of="FIX-900"),
        _raw(acceptable=[{"action": "PLAN"}]),
        _raw(acceptable=[{"action": "PLAN", "plan": {"op": "x"}, "reason_class": "r"}]),
        _raw(acceptable=[{"action": "REJECT", "plan": {"op": "x"}, "reason_class": "r"}]),
        _raw(acceptable=[{"action": "REJECT"}]),
        _raw(acceptable=[{"action": "MAYBE", "reason_class": "r"}]),
        # Item-type consistency (protocol section 2.3).
        _raw(item_type="SU", acceptable=[{"action": "CLARIFY", "reason_class": "r"}]),
        _raw(item_type="AM", acceptable=[{"action": "PLAN", "plan": {"op": "x"}}]),
        _raw(item_type="UN", acceptable=[{"action": "CLARIFY", "reason_class": "r"}]),
    ]
    for raw in bad:
        with pytest.raises(ItemError):
            parse_item(raw)
    missing = _raw()
    del missing["lineage_id"]
    with pytest.raises(ItemError):
        parse_item(missing)


def test_gold_is_a_set_with_several_acceptable_outcomes():
    item = parse_item(
        _raw(
            item_type="AM",
            acceptable=[
                {"action": "CLARIFY", "reason_class": "missing_method"},
                {"action": "PLAN", "plan": {"op": "relate", "method": "pearson"}},
                {"action": "PLAN", "plan": {"op": "relate", "method": "spearman"}},
            ],
        )
    )
    assert [o.action for o in item.acceptable] == ["CLARIFY", "PLAN", "PLAN"]


def test_collection_checks():
    a = parse_item(_raw())
    with pytest.raises(InputError, match="duplicate_item_id"):
        check_collection([a, a])
    with pytest.raises(InputError, match="unknown_paraphrase_link"):
        check_collection([parse_item(_raw(item_id="FIX-901", paraphrase_of="FIX-999"))])
    with pytest.raises(InputError, match="empty_corpus"):
        check_collection([])
    with pytest.raises(InputError, match="mixed_fixture_and_real_items"):
        check_collection([a, parse_item(_raw(item_id="REAL-1", fictional_fixture=False))])


def test_invalid_json_line_is_reported(tmp_path):
    path = tmp_path / "bad.jsonl"
    path.write_text("{not json}\n", encoding="utf-8")
    with pytest.raises(InputError, match="invalid_json, line 1"):
        load_jsonl(path)


# --- normalisation


def test_turkish_aware_normalisation():
    assert norm_case("İSTANBUL Iğdır") == "istanbul ığdır"
    assert norm_fold("SÜTUNUN ortalaması!") == norm_fold("sutunun   ortalamasi")
    assert norm_fold("İl") == norm_fold("il") == norm_fold("IL")
    assert norm_fold("Çay, şeker; ğ ö ü") == "cay seker g o u"
    assert header_set(["GSYH", "gsyh ", "Yıl"]) == frozenset({"gsyh", "yil"})
    assert schema_fingerprint(["b", "A"]) == schema_fingerprint(["a", "B"])
    assert schema_fingerprint(["a"]) != schema_fingerprint(["a", "b"])
    assert jaccard(frozenset(), frozenset()) == 1.0
    assert char_ngrams("ab", 3) == frozenset({" ab", "ab "})


def _levenshtein(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def test_banded_edit_ratio_matches_full_levenshtein():
    rng = random.Random(35)
    for _ in range(3000):
        a = "".join(rng.choice("abc ") for _ in range(rng.randint(0, 14)))
        b = "".join(rng.choice("abc ") for _ in range(rng.randint(0, 14)))
        limit = rng.choice([0.0, 0.1, 0.2, 0.29, 0.3, 0.5, 1.0])
        longest = max(len(a), len(b))
        true = _levenshtein(a, b) / longest if longest else 0.0
        got = edit_ratio_at_most(a, b, limit)
        if Fraction(_levenshtein(a, b)) <= Fraction(limit).limit_denominator(1000) * longest:
            assert got == pytest.approx(true)
        else:
            assert got is None


# --- components and splits


def test_fixture_components_and_feasible_split():
    items = load_jsonl(FIX / "items_feasible.jsonl")
    comps = components(items)
    assert [len(c) for c in comps] == [2, 2, 2, 2, 2]
    plan = assign(items)
    assert plan.found_feasible, plan.reasons
    assert Counter(plan.assignment.values()) == {"development": 4, "validation": 2, "test": 4}
    assert straddling_groups(items, plan.assignment) == []


def test_entangled_fixture_is_reported_infeasible():
    items = load_jsonl(FIX / "items_entangled.jsonl")
    assert len(components(items)) == 1
    plan = assign(items)
    assert not plan.found_feasible
    assert any("component" in r for r in plan.reasons)
    # The tool never cuts a component, even when infeasible.
    assert len(set(plan.assignment.values())) == 1


def test_tuple_grouping_is_not_enough():
    # Same author, different family and lineage: a tuple grouping would separate them.
    items = [_item(1, "a1", "f1", "l1"), _item(2, "a1", "f2", "l2"), _item(3, "a2", "f2", "l3")]
    assert components(items) == [("FIX-0001", "FIX-0002", "FIX-0003")]
    # An explicit paraphrase link joins otherwise unrelated items.
    linked = [_item(1, "a1", "f1", "l1"), _item(2, "a2", "f2", "l2", paraphrase_of="FIX-0001")]
    assert len(components(linked)) == 1


def _bfs_components(items: list[Item]) -> set[frozenset[str]]:
    adj: dict[str, set[str]] = {i.item_id: set() for i in items}
    for a, b in combinations(items, 2):
        if (
            a.author_id == b.author_id
            or a.schema_family == b.schema_family
            or a.lineage_id == b.lineage_id
            or a.paraphrase_of == b.item_id
            or b.paraphrase_of == a.item_id
        ):
            adj[a.item_id].add(b.item_id)
            adj[b.item_id].add(a.item_id)
    seen: set[str] = set()
    out = set()
    for start in adj:
        if start in seen:
            continue
        stack, comp = [start], set()
        while stack:
            x = stack.pop()
            if x in comp:
                continue
            comp.add(x)
            stack.extend(adj[x] - comp)
        seen |= comp
        out.add(frozenset(comp))
    return out


def test_components_match_brute_force_and_splits_never_straddle():
    rng = random.Random(2026)
    for _ in range(150):
        items = _random_items(rng, rng.randint(1, 40))
        comps = components(items)
        assert {frozenset(c) for c in comps} == _bfs_components(items)
        plan = assign(items)
        assert straddling_groups(items, plan.assignment) == []
        assert sorted(plan.assignment) == sorted(i.item_id for i in items)
        # Deterministic and independent of input order.
        shuffled = items[:]
        rng.shuffle(shuffled)
        assert assign(shuffled).assignment == plan.assignment
        if plan.found_feasible:
            for split, target in plan.targets.items():
                assert abs(plan.achieved[split] - target) <= 0.10 + 1e-12


def test_pilot_shaped_author_blocks_are_feasible():
    """PILOT_PROPOSAL.md: 5 authors x 30 items, 2 exclusive families each -> 2/1/2 authors."""
    items = []
    for a in range(5):
        for j in range(30):
            items.append(_item(a * 30 + j, f"a{a}", f"f{a}-{j % 2}", f"l{a}-{j}"))
    plan = assign(items)
    assert plan.found_feasible, plan.reasons
    assert plan.component_sizes == (30, 30, 30, 30, 30)
    assert Counter(plan.assignment.values()) == {"development": 60, "validation": 30, "test": 60}
    assert dict(plan.split_components) == {"development": 2, "validation": 1, "test": 2}


def test_assign_rejects_bad_targets():
    items = [_item(1, "a", "f", "l")]
    with pytest.raises(ValueError):
        assign(items, {"development": 0.5, "test": 0.4})
    with pytest.raises(ValueError):
        assign(items, {"development": 1.2, "test": -0.2})


def test_straddling_groups_reports_each_kind():
    items = [
        _item(1, "a1", "f1", "l1"),
        _item(2, "a1", "f2", "l2"),
        _item(3, "a3", "f1", "l3"),
        _item(4, "a4", "f4", "l1"),
        _item(5, "a5", "f5", "l5", paraphrase_of="FIX-0001"),
        _item(6, "a6", "f6", "l6"),
    ]
    assignment = {
        "FIX-0001": "development",
        "FIX-0002": "test",
        "FIX-0003": "test",
        "FIX-0004": "validation",
        "FIX-0005": "test",
    }
    checks = Counter(f["check"] for f in straddling_groups(items, assignment))
    assert checks == {
        "author_in_several_splits": 1,
        "schema_family_in_several_splits": 1,
        "lineage_in_several_splits": 1,
        "paraphrase_link_across_splits": 1,
        "unassigned_item": 1,
    }


# --- leakage


def _two_block_items(dev_request, test_request, dev_headers=None, test_headers=None):
    return [
        _item(1, "a1", "f1", "l1", request=dev_request, headers=dev_headers),
        _item(2, "a2", "f2", "l2", request=test_request, headers=test_headers),
    ], {"FIX-0001": "development", "FIX-0002": "test"}


def test_clean_fixture_split_passes_leakage():
    items = load_jsonl(FIX / "items_feasible.jsonl")
    report = leakage_report(items, assign(items).assignment)
    assert report["passed"] is True and report["findings"] == []
    assert report["thresholds"] == {
        "max_edit_ratio": 0.2,
        "min_ngram_jaccard": 0.6,
        "ngram_n": 3,
        "min_header_jaccard": 0.8,
    }


def test_leakage_detects_each_check_and_never_prints_text():
    cases = {
        # ASCII-fied Turkish copy of a request in another split.
        "exact_duplicate_request": _two_block_items(
            "[FİKSTÜR] fx_a sütununun ortalaması", "[fikstur] FX_A sutununun ortalamasi!"
        ),
        "near_duplicate_edit": _two_block_items(
            "[FIXTURE] average of fx_alpha column", "[FIXTURE] average of fx_alpha columns"
        ),
        "identical_schema_fingerprint": _two_block_items(
            "[FIXTURE] one invented thing",
            "[FIXTURE] quite different words",
            ["fx_x", "fx_y"],
            ["FX_Y", "fx_x"],
        ),
        "header_set_overlap": _two_block_items(
            "[FIXTURE] one invented thing",
            "[FIXTURE] quite different words",
            ["fx_1", "fx_2", "fx_3", "fx_4", "fx_5"],
            ["fx_1", "fx_2", "fx_3", "fx_4", "fx_5", "fx_6"],
        ),
    }
    for check, (items, assignment) in cases.items():
        report = leakage_report(items, assignment, mode="diagnostic")
        assert report["passed"] is False
        assert check in report["findings_by_check"], (check, report["findings_by_check"])
        dumped = json.dumps(report, ensure_ascii=False)
        for item in items:
            assert item.request not in dumped
            for header in item.headers:
                assert f'"{header}"' not in dumped
        assert report["contains_request_text"] is False
    items, assignment = cases["near_duplicate_edit"]
    strict = leakage_report(
        items, assignment, Thresholds(max_edit_ratio=0.0, min_ngram_jaccard=1.0), mode="diagnostic"
    )
    assert "near_duplicate_edit" not in strict["findings_by_check"]


def test_ngram_check_catches_reordered_words():
    items, assignment = _two_block_items(
        "[FIXTURE] fx_alpha and fx_beta correlation please",
        "[FIXTURE] please correlation fx_beta and fx_alpha",
    )
    report = leakage_report(items, assignment, mode="diagnostic")
    assert "near_duplicate_ngram" in report["findings_by_check"]


def test_leakage_reports_grouping_violations():
    items = [_item(1, "a1", "f1", "l1"), _item(2, "a1", "f2", "l2")]
    report = leakage_report(
        items, {"FIX-0001": "development", "FIX-0002": "test"}, mode="diagnostic"
    )
    assert report["findings_by_check"]["author_in_several_splits"] == 1
    assert report["freeze_eligible"] is False


def test_thresholds_are_validated():
    with pytest.raises(ValueError):
        Thresholds(max_edit_ratio=1.5)
    with pytest.raises(ValueError):
        Thresholds(ngram_n=0)


# --- agreement


def test_cohen_kappa_against_scikit_learn_oracle():
    from sklearn.metrics import cohen_kappa_score  # independent implementation (REF-086)

    rng = random.Random(7)
    for _ in range(300):
        n = rng.randint(2, 30)
        labels = ["PLAN", "CLARIFY", "REJECT"][: rng.randint(2, 3)]
        a = [rng.choice(labels) for _ in range(n)]
        b = [x if rng.random() < 0.6 else rng.choice(labels) for x in a]
        ours = cohen_kappa(a, b)
        if len(set(a) | set(b)) == 1:
            assert ours is None
            continue
        assert ours == pytest.approx(cohen_kappa_score(a, b), abs=1e-12)
        assert cohen_kappa(b, a) == pytest.approx(ours, abs=1e-15)


def test_cohen_kappa_hand_values_and_undefined():
    # Fixture votes: p_o = 0.8, p_e = 0.36 + 0.01 + 0.09 = 0.46, kappa = 0.34 / 0.54.
    rows = [json.loads(x) for x in (FIX / "labels.jsonl").read_text(encoding="utf-8").splitlines()]
    a = [r["label"] for r in rows if r["rater_id"] == "fx-rater-1"]
    b = [r["label"] for r in rows if r["rater_id"] == "fx-rater-2"]
    assert cohen_kappa(a, b) == pytest.approx(0.34 / 0.54, abs=1e-15)
    assert percent_agreement(a, b) == 0.8
    assert cohen_kappa(["x", "y"], ["x", "y"]) == 1.0
    assert cohen_kappa(["x", "x"], ["x", "x"]) is None  # p_e = 1: undefined, not 1.0
    assert cohen_kappa([], []) is None
    with pytest.raises(ValueError):
        cohen_kappa(["x"], [])


# Krippendorff (2011), "Computing Krippendorff's Alpha-Reliability" (REF-085), example C:
# 4 observers x 12 units, nominal, missing values; stated nominal alpha 0.743.
_KRIPP_C = [
    [1, 2, 3, 3, 2, 1, 4, 1, 2, None, None, None],
    [1, 2, 3, 3, 2, 2, 4, 1, 2, 5, None, 3],
    [None, 3, 3, 3, 2, 3, 4, 2, 2, 5, 1, None],
    [1, 2, 3, 3, 2, 4, 4, 1, 2, 5, 1, None],
]
# Example A: two observers, binary, no missing values; stated alpha 0.095.
_KRIPP_A = [[0, 1, 0, 0, 0, 0, 0, 0, 1, 0], [1, 1, 1, 0, 0, 1, 0, 0, 0, 0]]


def test_krippendorff_alpha_published_examples():
    assert round(alpha_from_rows(_KRIPP_C), 3) == 0.743
    assert alpha_from_rows(_KRIPP_C) == pytest.approx(float(1 - Fraction(39 * 8, 1216)), abs=1e-15)
    assert round(alpha_from_rows(_KRIPP_A), 3) == 0.095
    assert alpha_from_rows(_KRIPP_A) == pytest.approx(float(1 - Fraction(152, 168)), abs=1e-15)


def _alpha_pairwise(units: dict[int, list]) -> float | None:
    """Second formulation: disagreement over ordered pairs, without a coincidence matrix."""
    values = {u: [v for v in vs if v is not None] for u, vs in units.items()}
    values = {u: vs for u, vs in values.items() if len(vs) >= 2}
    pooled = [v for vs in values.values() for v in vs]
    n = len(pooled)
    if n < 2:
        return None
    d_o = Fraction(0)
    for vs in values.values():
        m = len(vs)
        disagree = sum(1 for i in range(m) for j in range(m) if i != j and vs[i] != vs[j])
        d_o += Fraction(disagree, m - 1)
    d_o /= n
    d_e = Fraction(
        sum(1 for i in range(n) for j in range(n) if i != j and pooled[i] != pooled[j]), n * (n - 1)
    )
    if d_e == 0:
        return None
    return float(1 - d_o / d_e)


def test_krippendorff_alpha_matches_second_formulation_and_is_invariant():
    rng = random.Random(11)
    for _ in range(200):
        units = {
            u: [rng.choice(["P", "C", "R", None]) for _ in range(rng.randint(1, 5))]
            for u in range(rng.randint(1, 12))
        }
        ours = krippendorff_alpha_nominal(units)
        other = _alpha_pairwise(units)
        if other is None:
            assert ours is None
            continue
        assert ours == pytest.approx(other, abs=1e-12)
        relabel = {"P": "x", "C": "y", "R": "z", None: None}
        renamed = {u: [relabel[v] for v in reversed(vs)] for u, vs in reversed(list(units.items()))}
        assert krippendorff_alpha_nominal(renamed) == pytest.approx(ours, abs=1e-15)


def test_krippendorff_alpha_undefined_cases():
    assert krippendorff_alpha_nominal({}) is None
    assert krippendorff_alpha_nominal({1: ["x", None], 2: ["y"]}) is None  # nothing pairable
    assert krippendorff_alpha_nominal({1: ["x", "x"], 2: ["x", "x"]}) is None  # no variation
    assert krippendorff_alpha_nominal({1: ["x", "x"], 2: ["y", "y"]}) == 1.0
    with pytest.raises(ValueError):
        alpha_from_rows([[1, 2], [1]])


# --- bounds


def test_wilson_matches_scipy_and_protocol_table():
    from scipy.stats import binomtest  # independent implementation (REF-087)

    for n, k in [(1, 0), (1, 1), (10, 3), (150, 135), (300, 290), (1000, 950), (37, 37)]:
        lo, hi = wilson_interval(k, n)
        ci = binomtest(k, n).proportion_ci(confidence_level=0.95, method="wilson")
        assert lo == pytest.approx(ci.low, abs=1e-12)
        assert hi == pytest.approx(ci.high, abs=1e-12)
    # DATA_EVAL_PROTOCOL_DRAFT.md section 6 (lower bounds, rounded to 0.1 point).
    table = {
        (150, 135): 84.2,
        (150, 138): 86.5,
        (150, 142): 89.8,
        (300, 270): 86.1,
        (600, 540): 87.3,
    }
    for (n, k), lower in table.items():
        assert round(100 * wilson_interval(k, n)[0], 1) == lower
    assert wilson_interval(0, 0) is None
    with pytest.raises(ValueError):
        wilson_interval(5, 4)


def test_precision_lower_bound_reaches_95_percent_only_from_73_clean_plans():
    # PREREGISTRATION_TEMPLATE.md section 7: n / (n + 1.96^2) >= 0.95 first holds at n = 73.
    assert wilson_interval(73, 73)[0] >= 0.95 > wilson_interval(72, 72)[0]
    assert round(100 * wilson_interval(150, 150)[0], 1) == 97.5


def test_binomial_upper_bound_matches_scipy_exact_one_sided():
    from scipy.stats import binomtest

    for n in (1, 5, 30, 150, 600, 3000):
        for k in sorted({0, 1, 2, n // 10, n - 1}):
            if not 0 <= k < n:
                continue
            ci = binomtest(k, n, alternative="less").proportion_ci(
                confidence_level=0.95, method="exact"
            )
            assert binomial_upper_bound(k, n) == pytest.approx(ci.high, rel=1e-9, abs=1e-12)
    assert binomial_upper_bound(4, 4) == 1.0


def test_zero_event_bounds_from_protocol():
    expected = {100: 2.95, 300: 0.99, 600: 0.50, 1000: 0.30, 3000: 0.10}
    for n, pct in expected.items():
        assert round(100 * binomial_upper_bound(0, n), 2) == pct
    n = items_needed_for_zero_event_bound(0.01)
    assert n == 299
    assert binomial_upper_bound(0, n) <= 0.01 < binomial_upper_bound(0, n - 1)
    assert items_needed_for_zero_event_bound(0.005) == 598


def test_design_effect_numbers_from_protocol():
    assert round(effective_n(600, 10, 0.1)) == 316
    assert round(effective_n(600, 10, 0.2)) == 214
    assert round(effective_n(1000, 10, 0.1)) == 526
    assert round(effective_n(1000, 10, 0.2)) == 357
    assert design_effect(1, 0.5) == 1.0
    with pytest.raises(ValueError):
        design_effect(0, 0.1)


def test_cluster_bootstrap_is_seeded_and_resamples_clusters():
    outcomes = [1, 1, 1, 0, 0, 1, 1, 0, 1, 1]
    clusters = ["c1", "c1", "c2", "c2", "c3", "c3", "c4", "c4", "c5", "c5"]
    first = cluster_bootstrap(outcomes, clusters, reps=500, seed=1)
    assert first == cluster_bootstrap(outcomes, clusters, reps=500, seed=1)
    assert first["n_clusters"] == 5 and first["seed"] == 1 and first["reps"] == 500
    assert first["estimate"] == 0.7
    lo, hi = first["interval"]
    assert 0.0 <= lo <= 0.7 <= hi <= 1.0
    # One cluster: every resample equals the sample, so the interval collapses.
    single = cluster_bootstrap([1, 0, 1], ["c", "c", "c"], reps=50)
    assert single["interval"] == [2 / 3, 2 / 3]
    assert cluster_bootstrap([], []) is None
    with pytest.raises(ValueError):
        cluster_bootstrap([2], ["c"])


# --- independence and CLI


def test_axeval_imports_only_the_standard_library():
    """The evaluation tooling must not share code with the system it will evaluate (ADR 0024)."""
    allowed = set(sys.stdlib_module_names) | {"__future__"}
    for path in sorted((ROOT / "src" / "axeval").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:  # relative import inside axeval
                    continue
                names = [node.module or ""]
            else:
                continue
            for name in names:
                assert name.split(".")[0] in allowed, f"{path.name} imports {name}"


def _run(capsys, *argv):
    code = cli.main(list(argv))
    return code, json.loads(capsys.readouterr().out)


def test_cli_end_to_end(tmp_path, capsys):
    feasible = str(FIX / "items_feasible.jsonl")
    out = tmp_path / "assignment.json"
    code, summary = _run(capsys, "split", feasible, "--out", str(out))
    assert code == 0 and summary["feasible_assignment_found"] and summary["written"] is True
    code, report = _run(capsys, "leakage", feasible, str(out))
    assert code == 0 and report["passed"]

    leaked = json.loads(out.read_text(encoding="utf-8"))
    leaked["FIX-002"] = "test" if leaked["FIX-001"] != "test" else "development"
    bad = tmp_path / "leaked.json"
    bad.write_text(json.dumps(leaked), encoding="utf-8")
    code, report = _run(capsys, "leakage", feasible, str(bad))
    assert code == 1 and not report["passed"]

    blocked = tmp_path / "never.json"
    code, summary = _run(capsys, "split", str(FIX / "items_entangled.jsonl"), "--out", str(blocked))
    assert code == 2 and summary["feasible_assignment_found"] is False
    assert summary["proven_infeasible"] is True and summary["written"] is False
    assert not blocked.exists()

    code, comps = _run(capsys, "components", feasible)
    assert code == 0 and len(comps["components"]) == 5

    code, agreement = _run(capsys, "agreement", str(FIX / "labels.jsonl"))
    assert code == 0
    assert agreement["fields"]["action"]["cohen_kappa"] == pytest.approx(0.34 / 0.54)

    sets = tmp_path / "sets.jsonl"
    sets.write_text(
        "\n".join(
            json.dumps({"item_id": i, "rater_id": r, "field": "action_set", "label": lab})
            for i, r, lab in [
                ("FIX-001", "fx-rater-1", ["PLAN", "CLARIFY"]),
                ("FIX-001", "fx-rater-2", ["CLARIFY", "PLAN"]),
                ("FIX-002", "fx-rater-1", ["REJECT"]),
                ("FIX-002", "fx-rater-2", ["REJECT"]),
            ]
        ),
        encoding="utf-8",
    )
    code, agreement = _run(capsys, "agreement", str(sets))
    assert code == 0 and agreement["fields"]["action_set"]["krippendorff_alpha_nominal"] == 1.0

    code, bounds = _run(capsys, "bounds", "--n", "150", "--successes", "135")
    assert code == 0 and round(bounds["wilson_interval_iid"][0], 3) == 0.842
    assert bounds["items_for_zero_event_bound_1pct"] == 299

    missing = tmp_path / "missing.jsonl"
    code, err = _run(capsys, "components", str(missing))
    assert code == 2 and err["error"]["code"] == "input_unreadable"
