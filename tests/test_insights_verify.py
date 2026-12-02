"""Claim verifier for Insights facts and templates (INT-001E-0, T7): offline, deterministic, model-free.

Everything runs on tiny invented Core-shaped fixtures (``_insight_fixtures``) whose expected truth is stated by hand,
plus one check on real Core results from the synthetic example dataset. No model, no network, no new statistic.

The expected values in these tests are written independently of ``facts.py`` and ``verify.py``: signs, bands,
rankings, sizes and counts are read off the fixture docstrings, not recomputed with the code under test.
"""

from __future__ import annotations

import ast
import copy
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from _insight_fixtures import (
    ALL,
    OTHER_SHA,
    SHA,
    cluster_core,
    compare_core,
    group,
    inspect_core,
    relate_core,
)
from axiom_studio.insights import facts as facts_module
from axiom_studio.insights import verify as V
from axiom_studio.insights.compose import compose, insight_hash
from axiom_studio.insights.facts import EvidenceError, build_facts
from axiom_studio.insights.texts import LIMITATIONS

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "evidence" / "int-001b" / "T7_CLAIM_VERIFIER.md"
LANGS = ("en", "tr")

# --- helpers ------------------------------------------------------------------------------------------------------


def ref(core: dict[str, Any], kind: str, i: int = 0) -> dict[str, str]:
    f = [x for x in build_facts(core)[0] if x["kind"] == kind][i]
    return {"id": f["id"], "kind": f["kind"], "path": f["path"]}


def _ev(over: dict[str, Any], core: dict[str, Any], *kinds: str) -> list[dict[str, str]]:
    """The default evidence reference(s), looked up only when the caller does not override them."""
    return over["evidence"] if "evidence" in over else [ref(core, k) for k in kinds]


def mk(
    predicate: str,
    args: dict[str, Any],
    *,
    cid: str = "k1",
    sha: str | None = SHA,
    level: str = "descriptive",
    hedge: str = "none",
) -> dict[str, Any]:
    return {
        "id": cid,
        "predicate": predicate,
        "args": args,
        "result_sha256": sha,
        "claim_level": level,
        "hedge": hedge,
    }


def direction(core: dict[str, Any], d: str = "negative", **over: Any) -> dict[str, Any]:
    args = {
        "evidence": _ev(over, core, "relate.direction_strength"),
        "x": "alpha",
        "y": "beta",
        "method": "pearson",
        "direction": d,
    }
    cid = over.pop("cid", "k1")
    return mk("association_direction", {**args, **over}, cid=cid)


def strength(core: dict[str, Any], s: str = "moderate", **over: Any) -> dict[str, Any]:
    args = {
        "evidence": _ev(over, core, "relate.direction_strength"),
        "x": "alpha",
        "y": "beta",
        "method": "pearson",
        "strength": s,
    }
    cid = over.pop("cid", "k1")
    return mk("association_strength_band", {**args, **over}, cid=cid)


def difference(core: dict[str, Any], hi: str = "B", lo: str = "C", **over: Any) -> dict[str, Any]:
    args = {
        "evidence": _ev(over, core, "compare.extremes"),
        "group_by": "team",
        "measure": "score",
        "higher": hi,
        "lower": lo,
    }
    cid = over.pop("cid", "k1")
    return mk("group_difference_direction", {**args, **over}, cid=cid, hedge="tentative")


def ranking(
    core: dict[str, Any], rank: str = "highest", keys: Any = None, **over: Any
) -> dict[str, Any]:
    args = {
        "evidence": _ev(over, core, "compare.extremes"),
        "group_by": "team",
        "measure": "score",
        "rank": rank,
        "keys": keys if keys is not None else (["B"] if rank == "highest" else ["C"]),
    }
    cid = over.pop("cid", "k1")
    return mk("group_ranking", {**args, **over}, cid=cid, hedge="tentative")


def sizes(
    core: dict[str, Any], k: int = 2, listed: Any = None, complete: Any = None, **over: Any
) -> dict[str, Any]:
    args = {
        "evidence": _ev(over, core, "cluster.overview", "cluster.sizes"),
        "k": k,
        "sizes": listed or [{"id": 0, "size": 12}, {"id": 1, "size": 8}],
        "complete": listed is None if complete is None else complete,
    }
    return mk("cluster_sizes", {**args, **over})


def quality(
    core: dict[str, Any], kind: str, issue: str, subject: Any, count: int, **over: Any
) -> dict[str, Any]:
    args = {"evidence": _ev(over, core, kind), "issue": issue, "subject": subject, "count": count}
    return mk("data_quality_issue", {**args, **over})


def undefined(
    core: dict[str, Any], kind: str, subject: Any, stat: str, code: Any, i: int = 0
) -> dict[str, Any]:
    args = {"evidence": [ref(core, kind, i)], "subject": subject, "statistic": stat, "code": code}
    return mk("undefined_value", args)


UNDEFINED_RELATE = relate_core(None, undefined={"code": "constant_input", "columns": ["x"]})
TIED = compare_core(
    [group("A", 12, 50.0), group("B", 12, 62.5), group("C", 12, 62.5)], n_missing_key=0
)
IMBALANCED = compare_core([group("A", 30, 50.0), group("B", 5, 62.5)], n_missing_key=0)
UNDEFINED_GROUP = compare_core([group("A", 12, 50.0), group("B", 1, 62.5), group("C", 12, 41.25)])


def verdict(claims: list[dict[str, Any]], core: dict[str, Any], **kw: Any) -> list[dict[str, Any]]:
    return V.verify_claims(claims, core, result_sha256=SHA, **kw)["claims"]


def one(claim: dict[str, Any], core: dict[str, Any], **kw: Any) -> dict[str, Any]:
    return verdict([claim], core, **kw)[0]


def rehash(doc: dict[str, Any]) -> dict[str, Any]:
    doc["identity"]["insight_sha256"] = insight_hash(doc)
    return doc


# --- legacy documents are unchanged (pinned on the T1 base before the verifier existed) ----------------------------

#: ``insight_sha256`` of the deterministic document of each fixture, recorded at T1 head 3379e322 before this change.
LEGACY_HASHES = {
    ("relate", "en"): "f43b838bcd0f0e40523fe692975898748ba2d6478ddcbe35a475d4a497b8d6e6",
    ("relate", "tr"): "8d57c78e8a02ddcacbd61c6300804e33c21a4879cc396005a198570f75f85d80",
    ("inspect", "en"): "a48640382f686dd906b68ccd13d536bff5da4aa7a3146a6af414667777895bb0",
    ("inspect", "tr"): "ad85757063f65e966fd6f74b25aaa79aec5a3994b7d2cbe5971451a968db89de",
    ("compare", "en"): "05963982a6c0992044af176b21fd07cc9a5fa698e9a49c20acaa6456e3ebe59d",
    ("compare", "tr"): "1bfccdba9f280e4871cf257f65fac77b21d835c3b3908a520319d28cca2447c5",
    ("cluster", "en"): "16334c24ff19970b2a34bcd0596f30298237efbac4dd0aa72a784fdc33ec912d",
    ("cluster", "tr"): "fbf05fd8b7262258f5a70cf4f0875768b0673ed430f869f217cd0da46629f1e3",
}


#: FINAL-001 Q3 (composed candidate): T4 raised ``TEMPLATE_VERSION`` to ``axiom.insight.templates/2`` (correlation-matrix
#: templates added, "existing wording unchanged"), and ``identity.template_version`` is inside the hashed document, so
#: every legacy hash moves. The T1 baseline above is kept untouched; these are the hashes of the same eight documents
#: under ``/2``, recorded on the composed tree. The test below proves the move is the version string and nothing else.
TEMPLATE2_HASHES = {
    ("relate", "en"): "6446412ec819fc39bda77e6fdfbd5413b98ee611b0ff15170ce4386319820cb9",
    ("relate", "tr"): "b543889e078bfcc74561b1a716d4f09892f76ac6023f5da84754600b7ca224ec",
    ("inspect", "en"): "9f5b1149e3b89c740d8d18ebbc4c063e454fcdce731a32216e5ef1df51caf02c",
    ("inspect", "tr"): "4c7ef833fec2c72987154fadc17be13400851270fa9d49b2d625568f77efef01",
    ("compare", "en"): "578a0b73e4faa9bb5b3cc6baa88a0fc1c89d78f89a96d2eb7db07025e7c25a1f",
    ("compare", "tr"): "ec4b2350443c64de3076eede70c1e38513e463104652c6b3c1531418482dc4ea",
    ("cluster", "en"): "3f7bc42f60c2ef073eb0f468fbe423ea1260902fd5714ca63f589a3da8bb395a",
    ("cluster", "tr"): "b17dfeba38f4de05dabd7fc9388ec35fc8068e6fe36feb693f7ad6c63bdddd56",
}
_TEMPLATES_1 = "axiom.insight.templates/1"


#: FINAL-001 Q4: template /3 (ties and scope named, relate small-n caution, exact band wording). Recorded on the
#: composed tree after the change; the unchanged sentences are pinned in ``test_insights_q4.py``.
TEMPLATE3_HASHES = {
    ("relate", "en"): "9e37548f1181e71c9e3eaa3c8382621bdf076c4ca3ede38318a66f91b7faf2a7",
    ("relate", "tr"): "1986e1c43e8eeeb3614963ef6028f1804d0f18d6cb25949c1450938aba2d325e",
    ("inspect", "en"): "5c879826d589f73dabab39ee4320ddb5bc923eeb6da6d37c17a67bd9568c081b",
    ("inspect", "tr"): "b3246eef740148926bb8f9f61fa18283270fb333a63dfedfc0875c0a01b2bf2d",
    ("compare", "en"): "7ff3dd5acdf7d3c84f23a8e6cf1322e0046f16553cb5659828d6b33dd210ea84",
    ("compare", "tr"): "1ffe1928a35772277630e0019c95c06799b5fb5ebd0831c8a0b9209af4b2a417",
    ("cluster", "en"): "e78b8d2f07092b8c142e6fc3bd1a3925c04c62b103fb084e2bae6220a2e2a0bd",
    ("cluster", "tr"): "8eee74a884ed49b462b93e4c9ffd3d182662491d697599fcce4a2d6c88711465",
}
_TEMPLATES_1 = "axiom.insight.templates/1"
_TEMPLATES_2 = "axiom.insight.templates/2"


def _expected_hash(op: str, lang: str) -> str:
    from axiom_studio.insights import TEMPLATE_VERSION

    table = {
        _TEMPLATES_1: LEGACY_HASHES,
        _TEMPLATES_2: TEMPLATE2_HASHES,
    }.get(TEMPLATE_VERSION, TEMPLATE3_HASHES)
    return table[(op, lang)]


@pytest.mark.parametrize("op", ALL)
@pytest.mark.parametrize("lang", LANGS)
def test_legacy_documents_are_byte_identical_to_the_t1_baseline(op: str, lang: str) -> None:
    """The document hash equals the recorded value of the current template version. For ``inspect``, nothing in the
    document changed in /2 or /3, so putting only the version string back to /1 reproduces the T1 baseline hash; for
    the other operations the exact differences are pinned sentence by sentence in ``test_insights_q4.py``."""
    doc = compose(ALL[op](), lang, {}, result_sha256=SHA)
    assert doc["version"] == "axiom.insight/1"
    assert doc["identity"]["insight_sha256"] == _expected_hash(op, lang)
    if op == "inspect":
        back = copy.deepcopy(doc)
        back["identity"]["template_version"] = _TEMPLATES_1
        assert insight_hash(back) == LEGACY_HASHES[(op, lang)]


@pytest.mark.parametrize("op", ALL)
@pytest.mark.parametrize("lang", LANGS)
def test_verification_never_modifies_the_document_or_the_core_result(op: str, lang: str) -> None:
    core = ALL[op]()
    doc = compose(core, lang, {}, result_sha256=SHA)
    before_doc, before_core = copy.deepcopy(doc), copy.deepcopy(core)
    first = V.verify_document(doc, core, result_sha256=SHA)
    second = V.verify_document(doc, core, result_sha256=SHA)
    assert doc == before_doc and core == before_core
    assert json.dumps(first, sort_keys=True) == json.dumps(
        second, sort_keys=True
    )  # deterministic report
    assert doc["identity"]["insight_sha256"] == _expected_hash(op, lang)


# --- positive: every operation, both languages, every supported predicate ------------------------------------------

POSITIVE_FIXTURES = {
    "relate": relate_core(),
    "relate_undefined": UNDEFINED_RELATE,
    "inspect": inspect_core(),
    "compare": compare_core(),
    "compare_imbalanced": IMBALANCED,
    "compare_undefined_stat": UNDEFINED_GROUP,
    "cluster": cluster_core(),
}


@pytest.mark.parametrize("name", POSITIVE_FIXTURES)
@pytest.mark.parametrize("lang", LANGS)
def test_existing_templates_verify_in_both_languages(name: str, lang: str) -> None:
    core = POSITIVE_FIXTURES[name]
    doc = compose(core, lang, {}, result_sha256=SHA)
    report = V.verify_document(doc, core, result_sha256=SHA)
    assert report["status"] == "verified", report
    assert report["rejected"] == [] and report["counts"]["insufficient"] == 0
    assert all(c["status"] == "verified" for c in report["document"])
    assert report["counts"]["verified"] == len(report["claims"]) > 0


def test_the_derived_claims_cover_every_supported_predicate_and_nothing_else() -> None:
    seen: set[str] = set()
    for core in POSITIVE_FIXTURES.values():
        doc = compose(core, "en", {}, result_sha256=SHA)
        seen |= {c["predicate"] for c in V.derive_claims(doc, core, result_sha256=SHA)}
    assert seen == set(V.SUPPORTED_PREDICATES)
    assert set(V.PREDICATES) - set(V.SUPPORTED_PREDICATES) == set(V.DEFERRED_PREDICATES)
    assert len(V.PREDICATES) == 10


def test_expected_claims_of_the_compare_fixture_are_the_hand_written_ones() -> None:
    core = compare_core()
    doc = compose(core, "en", {}, result_sha256=SHA)
    got = {
        (
            c["predicate"],
            json.dumps({k: v for k, v in c["args"].items() if k != "evidence"}, sort_keys=True),
        )
        for c in V.derive_claims(doc, core, result_sha256=SHA)
    }
    base = {"group_by": "team", "measure": "score"}
    assert got == {
        ("group_ranking", json.dumps({**base, "rank": "highest", "keys": ["B"]}, sort_keys=True)),
        ("group_ranking", json.dumps({**base, "rank": "lowest", "keys": ["C"]}, sort_keys=True)),
        (
            "group_difference_direction",
            json.dumps({**base, "higher": "B", "lower": "C"}, sort_keys=True),
        ),
        (
            "data_quality_issue",
            json.dumps({"issue": "missing_group_key", "subject": None, "count": 1}, sort_keys=True),
        ),
    }


@pytest.mark.parametrize(
    ("coefficient", "sign", "band"),
    [
        (-0.42, "negative", "moderate"),
        (0.42, "positive", "moderate"),
        (0.0, "zero", "negligible"),
        (-0.0999, "negative", "negligible"),
        (0.1, "positive", "weak"),
        (0.2999, "positive", "weak"),
        (0.3, "positive", "moderate"),
        (-0.5, "negative", "strong"),
        (0.7999, "positive", "strong"),
        (0.8, "positive", "very_strong"),
        (-1.0, "negative", "very_strong"),
        (1.0, "positive", "very_strong"),
    ],
)
@pytest.mark.parametrize("method", V.METHODS)
def test_association_direction_and_band_are_verified_from_the_core_coefficient(
    coefficient: float, sign: str, band: str, method: str
) -> None:
    core = relate_core(coefficient, method=method)
    d = direction(core, sign, method=method)
    s = strength(core, band, method=method, cid="k2")
    assert [c["status"] for c in verdict([d, s], core)] == ["verified", "verified"]
    assert (
        V.sign(coefficient) == sign and V.band(coefficient) == band
    )  # public helpers agree with the table


def test_verifier_band_table_agrees_with_the_fact_builder_on_a_fine_grid() -> None:
    for i in range(-1000, 1001):
        c = i / 1000
        assert V.band(c) == facts_module._strength(c), c  # noqa: SLF001


def test_every_wrong_sign_or_band_on_the_grid_is_rejected() -> None:
    wrong = {"positive": "negative", "negative": "positive", "zero": "positive"}
    for c in (-0.9, -0.42, -0.05, 0.0, 0.05, 0.42, 0.9):
        core = relate_core(c)
        s = V.sign(c)
        assert one(direction(core, wrong[s]), core)["reasons"] == ["direction_mismatch"]
        other = next(b for b in V.STRENGTH_LABELS if b != V.band(c))
        assert one(strength(core, other), core)["reasons"] == ["band_mismatch"]


def test_group_ranking_and_difference_on_hand_computed_means() -> None:
    core = compare_core()  # B 62.5 > A 50.0 > C 41.25
    out = verdict(
        [
            difference(core, "B", "C", cid="k1"),
            ranking(core, "highest", ["B"], cid="k2"),
            ranking(core, "lowest", ["C"], cid="k3"),
        ],
        core,
    )
    assert [c["status"] for c in out] == ["verified"] * 3, out


def test_group_claims_citing_the_extremes_fact_cover_only_its_two_groups() -> None:
    core = compare_core()
    # A (50.0) > C (41.25) is true, but the cited extremes fact (B, C) is not evidence about A.
    out = one(difference(core, "A", "C"), core)
    assert out["reasons"] == ["evidence_subject_mismatch"]
    # the per-group facts cover their own group, so citing both makes the same true claim verifiable
    both = difference(
        core, "A", "C", evidence=[ref(core, "compare.group", 0), ref(core, "compare.group", 2)]
    )
    assert one(both, core)["status"] == "verified"


def test_cluster_sizes_and_data_quality_and_undefined_values_verify() -> None:
    cl = cluster_core()
    assert one(sizes(cl), cl)["status"] == "verified"
    assert (
        one(sizes(cl, 2, [{"id": 1, "size": 8}]), cl)["status"] == "verified"
    )  # a listed subset is allowed
    assert (
        one(quality(cl, "cluster.overview", "rows_excluded", None, 2), cl)["status"] == "verified"
    )
    rel = relate_core()
    assert (
        one(quality(rel, "relate.exclusion", "rows_excluded", None, 2), rel)["status"] == "verified"
    )
    ins = inspect_core()
    assert (
        one(quality(ins, "inspect.missing", "missing_values", "height", 3), ins)["status"]
        == "verified"
    )
    assert (
        one(quality(ins, "inspect.missing", "missing_values", "weight", 19), ins)["status"]
        == "verified"
    )
    cmp_ = compare_core()
    assert (
        one(quality(cmp_, "compare.scope", "missing_group_key", None, 1), cmp_)["status"]
        == "verified"
    )
    imb = quality(IMBALANCED, "compare.balance", "group_size_imbalance", None, 5, n_max=30)
    assert one(imb, IMBALANCED)["status"] == "verified"
    assert one(undefined(UNDEFINED_RELATE, "relate.association", None, "coefficient", "constant_input"), UNDEFINED_RELATE)["status"] == "verified"  # fmt: skip
    assert one(undefined(ins, "inspect.numeric", "weight", "sample_sd", "requires_n_ge_2", 1), ins)["status"] == "verified"  # fmt: skip
    assert one(undefined(UNDEFINED_GROUP, "compare.group", "B", "sample_sd", None, 1), UNDEFINED_GROUP)["status"] == "verified"  # fmt: skip


# --- ties, undefined, small n --------------------------------------------------------------------------------------


def test_tied_extremes_must_be_disclosed() -> None:
    # B and C both have the highest mean 62.5
    one_key = ranking(TIED, "highest", ["B"], evidence=[ref(TIED, "compare.extremes")])
    assert one(one_key, TIED)["reasons"] == ["tie_undisclosed"]
    both = ranking(
        TIED,
        "highest",
        ["B", "C"],
        evidence=[ref(TIED, "compare.group", 1), ref(TIED, "compare.group", 2)],
    )
    assert one(both, TIED)["status"] == "verified"
    tie_diff = difference(
        TIED, "B", "C", evidence=[ref(TIED, "compare.group", 1), ref(TIED, "compare.group", 2)]
    )
    assert one(tie_diff, TIED)["reasons"] == ["tie_undisclosed"]
    wrong = ranking(TIED, "highest", ["A"])
    assert "ranking_mismatch" in one(wrong, TIED)["reasons"]


def test_closed_template_gap_tied_group_extremes_are_named_and_the_document_verifies() -> None:
    """CLOSED in template /3 (FINAL-001 Q4). Under /1 and /2 ``compare.extremes`` named the first of several groups
    with equal means and this document was rejected with ``tie_undisclosed``. The fact now lists every tied group
    (``hi_also``, ``lo_also``), the sentence says 'B and C tied', and the derived ranking claim names both."""
    doc = compose(TIED, "en", {}, result_sha256=SHA)
    report = V.verify_document(doc, TIED, result_sha256=SHA)
    assert report["status"] == "verified", report
    assert all(c["status"] == "verified" for c in report["document"])
    text = next(f["text"] for f in doc["findings"] if "Highest group mean" in f["text"])
    assert "B and C tied" in text


def test_undefined_evidence_is_insufficient_not_rejected_or_verified() -> None:
    core = UNDEFINED_RELATE
    # no direction/strength fact exists when the coefficient is undefined, so a claim cannot cite one
    assert "relate.direction_strength" not in {f["kind"] for f in build_facts(core)[0]}
    cited = direction(
        relate_core(), "negative", evidence=[ref(relate_core(), "relate.direction_strength")]
    )
    # (e2 exists in this result, but it is the exclusion fact, not a direction fact)
    assert one(cited, core)["reasons"] == ["evidence_mismatch"]
    assert one(direction(core, "negative", evidence=[ref(core, "relate.association")]), core)[
        "reasons"
    ] == ["evidence_kind_not_allowed"]
    # only one group has a defined mean, so a ranking cannot be evaluated: insufficient evidence
    single = compare_core(
        [group("A", 12, 50.0), group("B", 0, None), group("C", 0, None)], n_missing_key=0
    )
    out = one(ranking(single, "highest", ["A"], evidence=[ref(single, "compare.group", 0)]), single)
    assert out["status"] == "insufficient" and out["reasons"] == ["evidence_undefined"]
    pair = difference(
        single,
        "A",
        "B",
        evidence=[ref(single, "compare.group", 0), ref(single, "compare.group", 1)],
    )
    out = one(pair, single)
    assert out["status"] == "insufficient" and out["reasons"] == ["evidence_undefined"]


def test_small_n_requires_a_hedge() -> None:
    small = relate_core(-0.42, n_used=6, n_total=8, x_only=2)
    plain = direction(small)
    assert one(plain, small)["reasons"] == ["hedge_insufficient_small_n"]
    tentative = mk(plain["predicate"], plain["args"], hedge="tentative")
    assert one(tentative, small)["status"] == "verified"
    assert (
        one(mk(plain["predicate"], plain["args"], hedge="hypothesis"), small)["status"]
        == "verified"
    )
    big = relate_core(-0.42, n_used=10, n_total=12, x_only=2)
    assert (
        one(direction(big), big)["status"] == "verified"
    )  # n = 10 is not small (threshold: fewer than 10)
    # group claims involving the 8-row group B need a hedge
    core = compare_core()
    bad = mk("group_ranking", {**ranking(core)["args"]}, hedge="none")
    assert one(bad, core)["reasons"] == ["hedge_insufficient_small_n"]
    assert one(ranking(core), core)["status"] == "verified"
    assert (
        one(bad, core, small_n=8)["status"] == "verified"
    )  # the threshold is a documented policy parameter


def test_closed_template_gap_small_correlations_carry_a_small_n_caution() -> None:
    """CLOSED in template /3 (FINAL-001 Q4). Under /1 and /2 the relate document for n_used = 6 asserted a direction
    and band with no matching caution and was rejected with ``hedge_insufficient_small_n``. It now carries the dynamic
    limitation ``l.relate_n``, so the derived claims are hedged and verify. The claim-level rule is unchanged: an
    unhedged claim on fewer than ``SMALL_N`` values is still rejected."""
    core = relate_core(-0.42, n_used=6, n_total=8, x_only=2)
    doc = compose(core, "en", {}, result_sha256=SHA)
    assert "l.relate_n" in {x["id"] for x in doc["limitations"]}
    assert V.verify_document(doc, core, result_sha256=SHA)["status"] == "verified"
    assert "hedge_insufficient_small_n" in one(direction(core), core)["reasons"]
    # the compare document carries its own small-n caveat (l.compare_n), so its group claims are hedged and verify
    cmp_doc = compose(compare_core(), "en", {}, result_sha256=SHA)
    assert {c["hedge"] for c in V.derive_claims(cmp_doc, compare_core(), result_sha256=SHA)} == {
        "tentative",
        "none",
    }


def test_applicable_limitations_are_required_when_a_rendering_is_supplied() -> None:
    core = relate_core()
    assert one(direction(core), core, limitations={"l.relate_causal"})["status"] == "verified"
    assert one(direction(core), core, limitations=set())["reasons"] == ["limitation_missing"]
    assert one(direction(core), core)["status"] == "verified"  # not supplied: not checked
    cl = cluster_core()
    assert one(sizes(cl), cl, limitations={"l.scope"})["reasons"] == ["limitation_missing"]


# --- claim-level negative and adversarial cases (table-driven; every reason code appears) ----------------------------

R, C, INS, G = relate_core(), compare_core(), inspect_core(), cluster_core()


def _with(c: dict[str, Any], **over: Any) -> dict[str, Any]:
    return {**c, **over}


def _args(c: dict[str, Any], **over: Any) -> dict[str, Any]:
    return {**c, "args": {**c["args"], **over}}


def _inconsistent_cluster() -> tuple[dict[str, Any], dict[str, Any]]:
    core = cluster_core()
    core["result"]["clusters"][0]["size"] = 13  # sizes no longer sum to n_eligible
    return core, sizes(core)


BROKEN_CLUSTER, BROKEN_CLUSTER_CLAIM = _inconsistent_cluster()
SMALL_R = relate_core(-0.42, n_used=6, n_total=8, x_only=2)
NO_EVIDENCE_KEY = _with(
    direction(R), args={k: v for k, v in direction(R)["args"].items() if k != "evidence"}
)


CLAIM_CASES: list[tuple[str, Any, list[dict[str, Any]], dict[str, Any], int, str]] = [
    # (name, core, claims, verify kwargs, index of the claim under test, expected reason)
    (
        "shape_missing_key",
        R,
        [{k: v for k, v in direction(R).items() if k != "hedge"}],
        {},
        0,
        "invalid_claim_shape",
    ),
    (
        "shape_extra_key",
        R,
        [_with(direction(R), model_proposed=True)],
        {},
        0,
        "invalid_claim_shape",
    ),
    ("shape_not_a_dict", R, ["a claim"], {}, 0, "invalid_claim_shape"),
    ("shape_bad_id", R, [_with(direction(R), id="has space")], {}, 0, "invalid_claim_shape"),
    ("shape_args_not_dict", R, [_with(direction(R), args=["x"])], {}, 0, "invalid_claim_shape"),
    ("duplicate_id", R, [direction(R), strength(R)], {}, 1, "duplicate_claim_id"),
    ("unsupported_predicate", R, [mk("association_is_causal", {})], {}, 0, "unsupported_predicate"),
    ("deferred_interval", R, [mk("interval_includes_zero", {})], {}, 0, "predicate_deferred"),
    ("deferred_effect_size", C, [mk("effect_size_band", {})], {}, 0, "predicate_deferred"),
    ("deferred_diagnostic", C, [mk("diagnostic_flag", {})], {}, 0, "predicate_deferred"),
    ("level_unknown", R, [_with(direction(R), claim_level="heroic")], {}, 0, "invalid_claim_level"),
    (
        "level_inferential",
        R,
        [_with(direction(R), claim_level="inferential")],
        {},
        0,
        "claim_level_exceeds_analysis",
    ),
    (
        "level_predictive",
        C,
        [_with(difference(C), claim_level="predictive")],
        {},
        0,
        "claim_level_exceeds_analysis",
    ),
    (
        "level_causal",
        R,
        [_with(direction(R), claim_level="causal")],
        {},
        0,
        "causal_claim_not_licensed",
    ),
    ("hedge_unknown", R, [_with(direction(R), hedge="maybe")], {}, 0, "invalid_hedge"),
    (
        "identity_missing",
        R,
        [_with(direction(R), result_sha256=None)],
        {},
        0,
        "result_identity_missing",
    ),
    (
        "identity_mismatch",
        R,
        [_with(direction(R), result_sha256=OTHER_SHA)],
        {},
        0,
        "result_identity_mismatch",
    ),
    ("evidence_empty", R, [_args(direction(R), evidence=[])], {}, 0, "evidence_missing"),
    ("evidence_absent_key", R, [NO_EVIDENCE_KEY], {}, 0, "invalid_argument"),
    (
        "evidence_unknown_id",
        R,
        [
            _args(
                direction(R),
                evidence=[
                    {"id": "e99", "kind": "relate.direction_strength", "path": "result.coefficient"}
                ],
            )
        ],
        {},
        0,
        "evidence_unknown",
    ),  # fmt: skip
    (
        "evidence_wrong_path",
        R,
        [
            _args(
                direction(R),
                evidence=[{**ref(R, "relate.direction_strength"), "path": "result.n_used"}],
            )
        ],
        {},
        0,
        "evidence_mismatch",
    ),  # fmt: skip
    (
        "evidence_wrong_kind_label",
        R,
        [
            _args(
                direction(R),
                evidence=[{**ref(R, "relate.direction_strength"), "kind": "relate.exclusion"}],
            )
        ],
        {},
        0,
        "evidence_mismatch",
    ),  # fmt: skip
    (
        "evidence_kind_not_allowed",
        R,
        [_args(direction(R), evidence=[ref(R, "relate.association")])],
        {},
        0,
        "evidence_kind_not_allowed",
    ),  # fmt: skip
    ("evidence_ref_shape", R, [_args(direction(R), evidence=["e2"])], {}, 0, "invalid_argument"),
    ("evidence_subject", C, [difference(C, "A", "C")], {}, 0, "evidence_subject_mismatch"),
    (
        "operation_on_compare",
        C,
        [_args(direction(R), evidence=[ref(C, "compare.extremes")])],
        {},
        0,
        "operation_mismatch",
    ),  # fmt: skip
    ("operation_cluster_claim_on_relate", R, [sizes(G)], {}, 0, "operation_mismatch"),
    (
        "column_swapped",
        R,
        [direction(R, "negative", x="beta", y="alpha")],
        {},
        0,
        "column_mismatch",
    ),
    ("column_unknown", R, [strength(R, "moderate", y="gamma")], {}, 0, "column_mismatch"),
    ("compare_wrong_measure", C, [ranking(C, measure="income")], {}, 0, "column_mismatch"),
    ("method_mismatch", R, [direction(R, "negative", method="spearman")], {}, 0, "method_mismatch"),
    ("direction_flipped", R, [direction(R, "positive")], {}, 0, "direction_mismatch"),
    ("direction_zero_claimed", R, [direction(R, "zero")], {}, 0, "direction_mismatch"),
    ("band_inflated", R, [strength(R, "strong")], {}, 0, "band_mismatch"),
    ("band_deflated", R, [strength(R, "weak")], {}, 0, "band_mismatch"),
    ("direction_bad_value", R, [direction(R, "up")], {}, 0, "invalid_argument"),
    ("group_unknown", C, [difference(C, "B", "Z")], {}, 0, "group_unknown"),
    ("difference_reversed", C, [difference(C, "C", "B")], {}, 0, "ranking_mismatch"),
    ("ranking_wrong_highest", C, [ranking(C, "highest", ["C"])], {}, 0, "ranking_mismatch"),
    ("ranking_wrong_lowest", C, [ranking(C, "lowest", ["B"])], {}, 0, "ranking_mismatch"),
    ("ranking_empty_keys", C, [ranking(C, keys=[])], {}, 0, "invalid_argument"),
    ("ranking_duplicate_keys", C, [ranking(C, "highest", ["B", "B"])], {}, 0, "invalid_argument"),
    ("ranking_tie_one_key", TIED, [ranking(TIED, "highest", ["B"])], {}, 0, "tie_undisclosed"),
    ("cluster_k_wrong", G, [sizes(G, 3)], {}, 0, "cluster_count_mismatch"),
    (
        "cluster_size_wrong",
        G,
        [sizes(G, 2, [{"id": 0, "size": 8}, {"id": 1, "size": 12}])],
        {},
        0,
        "cluster_size_mismatch",
    ),
    (
        "cluster_unknown_id",
        G,
        [sizes(G, 2, [{"id": 7, "size": 12}])],
        {},
        0,
        "cluster_size_mismatch",
    ),
    (
        "cluster_duplicate_ids",
        G,
        [sizes(G, 2, [{"id": 0, "size": 12}, {"id": 0, "size": 12}])],
        {},
        0,
        "invalid_argument",
    ),
    ("cluster_bool_k", G, [sizes(G, True)], {}, 0, "invalid_argument"),
    (
        "cluster_core_inconsistent",
        BROKEN_CLUSTER,
        [BROKEN_CLUSTER_CLAIM],
        {},
        0,
        "evidence_inconsistent",
    ),
    (
        "quality_count_wrong",
        R,
        [quality(R, "relate.exclusion", "rows_excluded", None, 3)],
        {},
        0,
        "quality_count_mismatch",
    ),  # fmt: skip
    (
        "quality_missing_count_wrong",
        INS,
        [quality(INS, "inspect.missing", "missing_values", "height", 4)],
        {},
        0,
        "quality_count_mismatch",
    ),  # fmt: skip
    (
        "quality_missing_wrong_column",
        INS,
        [quality(INS, "inspect.missing", "missing_values", "weight", 3)],
        {},
        0,
        "quality_count_mismatch",
    ),  # fmt: skip
    (
        "quality_column_not_in_evidence",
        INS,
        [quality(INS, "inspect.text", "missing_values", "height", 3)],
        {},
        0,
        "evidence_subject_mismatch",
    ),  # fmt: skip
    (
        "quality_unknown_column",
        INS,
        [quality(INS, "inspect.missing", "missing_values", "nope", 3)],
        {},
        0,
        "column_mismatch",
    ),  # fmt: skip
    (
        "quality_issue_absent_zero_missing",
        INS,
        [quality(INS, "inspect.text", "missing_values", "city", 0)],
        {},
        0,
        "issue_absent",
    ),  # fmt: skip
    (
        "quality_issue_absent_balanced",
        C,
        [quality(C, "compare.balance", "group_size_imbalance", None, 8, n_max=12)],
        {},
        0,
        "issue_absent",
    ),  # fmt: skip
    (
        "quality_imbalance_counts_wrong",
        IMBALANCED,
        [quality(IMBALANCED, "compare.balance", "group_size_imbalance", None, 5, n_max=29)],
        {},
        0,
        "quality_count_mismatch",
    ),  # fmt: skip
    (
        "quality_unknown_issue",
        R,
        [quality(R, "relate.exclusion", "dirty_data", None, 2)],
        {},
        0,
        "invalid_argument",
    ),
    (
        "quality_issue_wrong_operation",
        C,
        [quality(C, "compare.scope", "missing_values", "score", 1)],
        {},
        0,
        "operation_mismatch",
    ),  # fmt: skip
    (
        "undefined_not_present",
        R,
        [undefined(R, "relate.association", None, "coefficient", None)],
        {},
        0,
        "undefined_not_present",
    ),  # fmt: skip
    (
        "undefined_code_wrong",
        UNDEFINED_RELATE,
        [
            undefined(
                UNDEFINED_RELATE, "relate.association", None, "coefficient", "insufficient_data"
            )
        ],
        {},
        0,
        "undefined_code_mismatch",
    ),  # fmt: skip
    (
        "undefined_stat_defined",
        INS,
        [undefined(INS, "inspect.numeric", "height", "mean", None)],
        {},
        0,
        "undefined_not_present",
    ),  # fmt: skip
    (
        "undefined_group_unknown",
        UNDEFINED_GROUP,
        [undefined(UNDEFINED_GROUP, "compare.group", "Z", "sample_sd", None, 1)],
        {},
        0,
        "group_unknown",
    ),  # fmt: skip
    ("nonfinite_argument", R, [_args(direction(R), x=math.nan)], {}, 0, "nonfinite_argument"),
    (
        "infinite_argument",
        G,
        [sizes(G, 2, [{"id": 0, "size": math.inf}])],
        {},
        0,
        "nonfinite_argument",
    ),
    ("float_where_int", G, [sizes(G, 2, [{"id": 0, "size": 12.0}])], {}, 0, "invalid_argument"),
    ("hedge_small_n", SMALL_R, [direction(SMALL_R)], {}, 0, "hedge_insufficient_small_n"),
    ("limitation_missing", R, [direction(R)], {"limitations": set()}, 0, "limitation_missing"),
    (
        "contradiction_a",
        R,
        [direction(R, "negative", cid="k1"), direction(R, "positive", cid="k2")],
        {},
        1,
        "contradictory_claims",
    ),  # fmt: skip
    (
        "contradiction_ranking",
        C,
        [ranking(C, "highest", ["B"], cid="k1"), ranking(C, "highest", ["A"], cid="k2")],
        {},
        1,
        "contradictory_claims",
    ),  # fmt: skip
]


@pytest.mark.parametrize(
    ("name", "core", "claims", "kw", "idx", "reason"), CLAIM_CASES, ids=[c[0] for c in CLAIM_CASES]
)
def test_adversarial_claim_is_reported_with_its_exact_reason(
    name: str, core: dict[str, Any], claims: list[Any], kw: dict[str, Any], idx: int, reason: str
) -> None:
    report = V.verify_claims(copy.deepcopy(claims), core, result_sha256=SHA, **kw)
    got = report["claims"][idx]
    assert reason in got["reasons"], (name, got)
    expected_status = "insufficient" if reason in V.INSUFFICIENT_REASONS else "rejected"
    assert got["status"] == expected_status, (name, got)
    assert report["status"] in {"rejected", "insufficient"} and report["status"] != "verified"
    if expected_status == "rejected":
        assert got["id"] in report["rejected"] or got["id"] is None


def test_the_correct_claim_next_to_each_wrong_one_is_still_verified() -> None:
    good, bad = direction(R, "negative", cid="ok"), direction(R, "positive", cid="bad")
    out = V.verify_claims([bad, good], R, result_sha256=SHA)
    assert {c["id"]: c["status"] for c in out["claims"]} == {"bad": "rejected", "ok": "verified"}
    assert (
        out["rejected"] == ["bad"] and out["status"] == "rejected"
    )  # reported, never silently dropped or repaired


def test_a_claim_is_never_repaired_or_mutated_by_verification() -> None:
    claims = [direction(R, "positive"), strength(R, "strong")]
    before = copy.deepcopy(claims)
    V.verify_claims(claims, R, result_sha256=SHA)
    assert claims == before


def test_insufficient_reasons_are_reported_as_insufficient() -> None:
    assert one(_with(direction(R), result_sha256=None), R)["status"] == "insufficient"
    assert one(_args(direction(R), evidence=[]), R)["status"] == "insufficient"
    single = compare_core([group("A", 12, 50.0), group("B", 0, None)], n_missing_key=0)
    out = one(ranking(single, "highest", ["A"], evidence=[ref(single, "compare.group", 0)]), single)
    assert out["status"] == "insufficient"
    mixed = _with(direction(R, "positive"), result_sha256=None)
    assert one(mixed, R)["status"] == "rejected"  # one hard reason outweighs a missing identity


def test_a_forged_or_inconsistent_fact_is_caught_independently_of_the_fact_builder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If ``build_facts`` ever disagreed with the Core result, the independent re-reading would say so."""
    real = V.build_facts

    def corrupt(core: dict[str, Any]) -> Any:
        facts, trunc, meta = real(core)
        for f in facts:
            if f["kind"] == "relate.direction_strength":
                f["values"] = {**f["values"], "sign": "positive", "coefficient": 0.42}
        return facts, trunc, meta

    monkeypatch.setattr(V, "build_facts", corrupt)
    out = one(direction(R, "negative"), R)
    assert "evidence_inconsistent" in out["reasons"] and out["status"] == "rejected"


def test_a_dangling_typed_path_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    real = V.build_facts

    def dangle(core: dict[str, Any]) -> Any:
        facts, trunc, meta = real(core)
        for f in facts:
            if f["kind"] == "inspect.numeric":
                f["path"] = "result.columns[9].stats"
        return facts, trunc, meta

    monkeypatch.setattr(V, "build_facts", dangle)
    claim = quality(INS, "inspect.numeric", "missing_values", "height", 3)
    claim["args"]["evidence"] = [
        {"id": "e2", "kind": "inspect.numeric", "path": "result.columns[9].stats"}
    ]
    assert "path_unresolved" in one(claim, INS)["reasons"]


def test_core_results_that_break_their_own_arithmetic_are_rejected() -> None:
    bad_rel = relate_core(0.5)
    bad_rel["result"]["n_used"] = 20  # 20 + 2 excluded != 26 rows
    assert one(quality(bad_rel, "relate.exclusion", "rows_excluded", None, 2), bad_rel)["reasons"] == ["evidence_inconsistent"]  # fmt: skip
    big = relate_core(1.5)  # a coefficient outside [-1, 1] is not a correlation
    assert "evidence_inconsistent" in one(direction(big, "positive"), big)["reasons"]
    nan = relate_core(
        math.nan
    )  # non-finite with no recorded reason: no direction fact exists to cite
    assert "relate.direction_strength" not in {f["kind"] for f in build_facts(nan)[0]}
    assert "undefined_not_present" in one(undefined(nan, "relate.association", None, "coefficient", None), nan)["reasons"]  # fmt: skip


def test_invalid_trusted_inputs_raise_instead_of_producing_a_verdict() -> None:
    with pytest.raises(ValueError):
        V.verify_claims([], R, result_sha256="not-a-digest")
    with pytest.raises(ValueError):
        V.verify_claims([], R, result_sha256=SHA.upper())
    with pytest.raises(EvidenceError):
        V.verify_claims(
            [], {"operation": "forecast", "result": {}, "inputs": {"n_rows": 1}}, result_sha256=SHA
        )
    with pytest.raises(EvidenceError):
        V.verify_claims([], {"nothing": 1}, result_sha256=SHA)


def test_the_batch_status_is_the_worst_claim_status() -> None:
    ok = direction(R, "negative", cid="a")
    assert V.verify_claims([ok], R, result_sha256=SHA)["status"] == "verified"
    assert V.verify_claims([ok, _with(strength(R, cid="b"), result_sha256=None)], R, result_sha256=SHA)["status"] == "insufficient"  # fmt: skip
    assert (
        V.verify_claims([ok, direction(R, "positive", cid="c")], R, result_sha256=SHA)["status"]
        == "rejected"
    )
    empty = V.verify_claims([], R, result_sha256=SHA)  # an empty batch is not evidence of anything
    assert empty["status"] == "insufficient" and empty["reasons"] == ["empty_batch"]


# --- document-level regression guard: mutations of the deterministic document ---------------------------------------


def _doc(core: dict[str, Any], lang: str) -> dict[str, Any]:
    return compose(core, lang, {}, result_sha256=SHA)


def _mut_text_sign(d: dict[str, Any]) -> None:
    d["findings"][1]["text"] = (
        d["findings"][1]["text"].replace("negative", "positive").replace("negatif", "pozitif")
    )


def _mut_evidence_value(d: dict[str, Any]) -> None:
    d["evidence"][1]["values"]["coefficient"] = 0.42


def _mut_evidence_column(d: dict[str, Any]) -> None:
    d["evidence"][0]["columns"] = ["gamma", "beta"]


def _mut_finding_id(d: dict[str, Any]) -> None:
    d["findings"][1]["evidence"] = ["e9"]


def _mut_finding_pointer(d: dict[str, Any]) -> None:
    d["findings"][1]["evidence"] = ["e1"]  # cites another fact than its own id


def _mut_drop_core(d: dict[str, Any]) -> None:
    del d["findings"][0]


def _mut_headline(d: dict[str, Any]) -> None:
    d["headline"] = d["headline"] + " (causal)"


def _mut_drop_limitation(d: dict[str, Any]) -> None:
    d["limitations"] = [x for x in d["limitations"] if x["id"] != "l.relate_causal"]


def _mut_limitation_text(d: dict[str, Any]) -> None:
    for x in d["limitations"]:
        if x["id"] == "l.relate_causal":
            x["text"] = "A correlation coefficient shows that one variable causes the other."


def _mut_hypothesis_label(d: dict[str, Any]) -> None:
    d["hypotheses"][0]["label"] = "finding"


def _mut_hypothesis_text(d: dict[str, Any]) -> None:
    d["hypotheses"][0]["text"] = "This proves a third factor produces the pattern."


def _mut_hypothesis_unknown(d: dict[str, Any]) -> None:
    d["hypotheses"][0]["id"] = "h.invented"


def _mut_hypothesis_as_finding(d: dict[str, Any]) -> None:
    d["findings"].append({"id": "h.confounding", "text": "A third factor causes this.", "evidence": ["h.confounding"], "core": False})  # fmt: skip


def _mut_version(d: dict[str, Any]) -> None:
    d["version"] = "axiom.insight/2"


def _mut_template_version(d: dict[str, Any]) -> None:
    d["identity"]["template_version"] = "axiom.insight.templates/9"


def _mut_identity_other(d: dict[str, Any]) -> None:
    d["identity"]["result_sha256"] = OTHER_SHA


def _mut_identity_none(d: dict[str, Any]) -> None:
    d["identity"]["result_sha256"] = None


def _mut_operation(d: dict[str, Any]) -> None:
    d["operation"] = "compare"


def _mut_language(d: dict[str, Any]) -> None:
    d["language"] = "de"


#: (name, mutator, rehash after mutating, expected check, expected reason)
DOC_CASES = [
    ("sign_in_text", _mut_text_sign, True, "findings", "text_mismatch"),
    ("evidence_value", _mut_evidence_value, True, "evidence", "evidence_forged"),
    ("evidence_column", _mut_evidence_column, True, "evidence", "evidence_forged"),
    ("finding_unknown_evidence", _mut_finding_id, True, "findings", "finding_evidence_invalid"),
    (
        "finding_points_elsewhere",
        _mut_finding_pointer,
        True,
        "findings",
        "finding_evidence_invalid",
    ),
    ("core_finding_dropped", _mut_drop_core, True, "findings", "core_finding_missing"),
    ("headline", _mut_headline, True, "headline", "headline_mismatch"),
    ("limitation_dropped", _mut_drop_limitation, True, "limitations", "limitation_missing"),
    ("limitation_text", _mut_limitation_text, True, "limitations", "limitation_text_mismatch"),
    ("hypothesis_label", _mut_hypothesis_label, True, "hypotheses", "hypothesis_mislabelled"),
    ("hypothesis_text", _mut_hypothesis_text, True, "hypotheses", "hypothesis_invalid"),
    ("hypothesis_unknown", _mut_hypothesis_unknown, True, "hypotheses", "hypothesis_invalid"),
    (
        "hypothesis_as_finding",
        _mut_hypothesis_as_finding,
        True,
        "hypotheses",
        "hypothesis_mislabelled",
    ),
    ("version", _mut_version, True, "identity", "version_mismatch"),
    ("template_version", _mut_template_version, True, "identity", "version_mismatch"),
    ("identity_other", _mut_identity_other, True, "identity", "result_identity_mismatch"),
    ("identity_none", _mut_identity_none, True, "identity", "result_identity_missing"),
    ("operation", _mut_operation, True, "identity", "operation_mismatch"),
    ("language", _mut_language, True, "identity", "language_mismatch"),
    ("hash_not_refreshed", _mut_text_sign, False, "identity", "insight_hash_mismatch"),
]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    ("name", "mutate", "fix_hash", "check", "reason"), DOC_CASES, ids=[c[0] for c in DOC_CASES]
)
def test_mutated_documents_are_rejected_with_the_exact_reason(
    name: str, mutate: Any, fix_hash: bool, check: str, reason: str, lang: str
) -> None:
    core = relate_core()
    doc = _doc(core, lang)
    mutate(doc)
    if fix_hash:
        rehash(doc)
    report = V.verify_document(doc, core, result_sha256=SHA)
    by_check = {c["check"]: c for c in report["document"]}
    assert reason in by_check[check]["reasons"], (name, report["document"])
    assert report["status"] in {"rejected", "insufficient"}
    if reason in V.INSUFFICIENT_REASONS:
        assert by_check[check]["status"] == "insufficient"
    else:
        assert by_check[check]["status"] == "rejected" and report["status"] == "rejected"


def test_a_document_for_another_result_is_rejected_everywhere() -> None:
    doc = _doc(relate_core(0.42), "en")  # a positive result
    report = V.verify_document(
        doc, relate_core(-0.42), result_sha256=SHA
    )  # the trusted result is negative
    assert report["status"] == "rejected"
    by_check = {c["check"]: c for c in report["document"]}
    assert "evidence_forged" in by_check["evidence"]["reasons"]
    assert "text_mismatch" in by_check["findings"]["reasons"]
    assert "headline_mismatch" in by_check["headline"]["reasons"]
    # a relate document checked against a compare result
    other = V.verify_document(_doc(relate_core(), "en"), compare_core(), result_sha256=SHA)
    assert other["status"] == "rejected"
    assert "operation_mismatch" in {r for c in other["document"] for r in c["reasons"]}


def test_a_selected_subset_of_findings_still_needs_every_core_finding() -> None:
    core = compare_core()
    doc = _doc(core, "en")
    doc["findings"] = [f for f in doc["findings"] if f["core"] is False]
    rehash(doc)
    report = V.verify_document(doc, core, result_sha256=SHA)
    assert "core_finding_missing" in {r for c in report["document"] for r in c["reasons"]}


def test_only_findings_that_are_shown_produce_claims() -> None:
    core = compare_core()
    doc = _doc(core, "en")
    full = {c["predicate"] for c in V.derive_claims(doc, core, result_sha256=SHA)}
    ext = next(f["id"] for f in doc["evidence"] if f["kind"] == "compare.extremes")
    doc["findings"] = [f for f in doc["findings"] if f["id"] != ext]
    shown = {c["predicate"] for c in V.derive_claims(doc, core, result_sha256=SHA)}
    assert "group_ranking" in full and "group_ranking" not in shown


def test_undefined_correlation_document_needs_its_undefined_limitation() -> None:
    core = UNDEFINED_RELATE
    doc = _doc(core, "en")
    doc["limitations"] = [x for x in doc["limitations"] if x["id"] != "l.undefined"]
    rehash(doc)
    report = V.verify_document(doc, core, result_sha256=SHA)
    assert "limitation_missing" in {r for c in report["document"] for r in c["reasons"]}


def test_truncated_results_need_their_truncation_limitation() -> None:
    many = compare_core([group(f"G{i:02d}", 12, 40.0 + i) for i in range(14)], n_missing_key=0)
    doc = _doc(many, "en")
    assert any(x["id"] == "l.truncated" for x in doc["limitations"])
    assert V.verify_document(doc, many, result_sha256=SHA)["status"] == "verified"
    doc["limitations"] = [x for x in doc["limitations"] if x["id"] != "l.truncated"]
    rehash(doc)
    assert V.verify_document(doc, many, result_sha256=SHA)["status"] == "rejected"


def test_economic_hypotheses_stay_conditional_on_independently_confirmed_context() -> None:
    core = relate_core(0.9, x="education", y="income")
    ctx = {"education": "education", "income": "income"}
    doc = compose(core, "en", ctx, result_sha256=SHA)
    assert any(h["economic"] for h in doc["hypotheses"])
    assert (
        V.verify_document(doc, core, result_sha256=SHA, confirmed_context=ctx)["status"]
        == "verified"
    )
    doc["context"] = []  # the same hypotheses without the context that licensed them
    rehash(doc)
    report = V.verify_document(doc, core, result_sha256=SHA, confirmed_context=ctx)
    assert "context_mismatch" in {r for c in report["document"] for r in c["reasons"]}
    assert report["status"] == "rejected"


# --- every stored value of every fact kind is re-read from the Core result -------------------------------------------

#: Stored values the verifier does not fully re-derive. ``truncated_input`` and ``n_shown`` record where the fact
#: builder cut a list at its own display constant (12 groups, 24 columns); re-deriving them would copy those
#: constants, so ``n_shown`` is only bounds-checked (0 < n_shown <= total) and ``truncated_input`` is not read by any
#: template. The ``l.truncated`` limitation is still required whenever the builder reports a truncation.
UNRESTATED = {"compare.extremes": {"truncated_input"}, "compare.scope": {"n_shown"}}


def _perturbed(value: Any) -> Any:
    if isinstance(value, bool):
        return not value
    if isinstance(value, (int, float)):
        return value + 1
    if isinstance(value, str):
        return value + "x"
    if value is None:
        return 1
    if isinstance(value, list):
        return [*value, value[0]] if value else ["x"]
    return {**value, "extra": 1}


def test_changing_any_stored_value_of_any_fact_kind_is_detected_against_the_core_result() -> None:
    survivors: dict[str, set[str]] = {}
    kinds: set[str] = set()
    cores = [
        *POSITIVE_FIXTURES.values(),
        compare_core([group(f"G{i:02d}", 12, 40.0 + i) for i in range(14)]),
    ]
    for core in cores:
        ctx = V._Context(core, SHA, V.SMALL_N)  # noqa: SLF001
        for fact in ctx.fact_list:
            kinds.add(fact["kind"])
            assert V._restate(fact, ctx) == [], (fact["kind"], V._restate(fact, ctx))  # noqa: SLF001
            for key, value in fact["values"].items():
                forged = {**fact, "values": {**fact["values"], key: _perturbed(value)}}
                if V._restate(forged, ctx) == []:  # noqa: SLF001
                    survivors.setdefault(fact["kind"], set()).add(key)
    assert len(kinds) == 16
    assert survivors == UNRESTATED


# --- real Core results from the synthetic example dataset ----------------------------------------------------------


@pytest.fixture(scope="module")
def real_cores(tmp_path_factory: pytest.TempPathFactory) -> dict[str, tuple[dict[str, Any], str]]:
    from axiom_studio.service import Service
    from test_insights import PLANS
    from test_studio_service import load, preview, run

    svc = Service(data_dir=tmp_path_factory.mktemp("verify"))
    ds = load(svc)["dataset_id"]
    out: dict[str, tuple[dict[str, Any], str]] = {}
    for op, plan in PLANS.items():
        run(svc, ds, preview(svc, ds, plan))
        rec = list(svc._analyses.values())[-1]  # noqa: SLF001
        out[op] = (rec.result.core, rec.result.result_sha256)
    return out


@pytest.mark.parametrize("op", ["relate", "inspect", "compare", "cluster"])
@pytest.mark.parametrize("lang", LANGS)
def test_real_core_results_verify_through_the_unchanged_service_path(
    real_cores: dict[str, tuple[dict[str, Any], str]], op: str, lang: str
) -> None:
    core, sha = real_cores[op]
    doc = compose(core, lang, {}, result_sha256=sha)
    report = V.verify_document(doc, core, result_sha256=sha)
    assert report["status"] == "verified", report
    assert report["counts"]["verified"] > 0


# --- vocabulary, reasons, tables, no model ------------------------------------------------------------------------


def test_deferred_predicates_are_enumerated_with_the_missing_evidence() -> None:
    assert set(V.DEFERRED_PREDICATES) == {
        "interval_includes_zero",
        "effect_size_band",
        "diagnostic_flag",
    }
    assert all(V.DEFERRED_PREDICATES.values())
    # the limitation the deferral rests on: the existing documents state that no interval or test was computed
    assert "l.sample" in {lid for lid, _ in LIMITATIONS["all"]}


def test_the_imbalance_rule_matches_the_template_rule() -> None:
    assert V.IMBALANCE_RATIO == facts_module.IMBALANCE_RATIO == 3.0


def test_every_fact_kind_is_documented_in_the_coverage_table() -> None:
    kinds: set[str] = set()
    for core in POSITIVE_FIXTURES.values():
        kinds |= {f["kind"] for f in build_facts(core)[0]}
    assert len(kinds) == 16
    text = DOC.read_text(encoding="utf-8")
    assert all(f"`{k}`" in text for k in kinds), [k for k in kinds if f"`{k}`" not in text]


def test_the_documentation_lists_every_predicate_and_reason_code() -> None:
    text = DOC.read_text(encoding="utf-8")
    assert all(f"`{p}`" in text for p in V.PREDICATES)
    assert all(f"`{r}`" in text for r in V.REASONS), [r for r in V.REASONS if f"`{r}`" not in text]


def test_the_verifier_cannot_reach_a_model_the_network_or_the_filesystem() -> None:
    src = (ROOT / "src" / "axiom_studio" / "insights" / "verify.py").read_text(encoding="utf-8")
    imported: set[str] = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(("." * node.level) + (node.module or ""))
    allowed = {
        "__future__",
        "json",
        "math",
        "re",
        "typing",
        ".",
        ".catalogue",
        ".compose",
        ".facts",
        ".texts",
    }
    assert imported <= allowed, imported - allowed
    assert not any(
        w in src
        for w in (
            "socket",
            "subprocess",
            "urllib",
            "requests",
            "open(",
            "ax01",
            "worker",
            "provider",
        )
    )  # noqa: E501


def test_importing_the_verifier_loads_no_model_worker_or_network_module() -> None:
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]);"
        "import axiom_studio.insights.verify;"
        "bad = [m for m in sys.modules if m.startswith(('axiom_studio.ax01', 'axiom_studio.insights.model',"
        " 'axiom_studio.service', 'mlx', 'torch', 'socket', 'urllib.request', 'http.client'))];"
        "print(bad); sys.exit(1 if bad else 0)"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", code, str(ROOT / "src")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
