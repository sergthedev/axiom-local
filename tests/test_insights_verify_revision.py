"""T7 revision (Technical Lead review of PR #46): fail-closed shapes, subject binding, document scope, extremes.

Written before the corrections. Every test here describes behaviour the first revision did not have; each one fails on
that revision (the exact counts are in ``docs/evidence/int-001b/T7_CLAIM_VERIFIER.md``). Still only tiny invented
fixtures, no model, no network, no new statistic.
"""

from __future__ import annotations

import copy
import math
from typing import Any

import pytest

from _insight_fixtures import SHA, cluster_core, compare_core, group, inspect_core, relate_core
from axiom_studio.insights import verify as V
from axiom_studio.insights.compose import compose
from axiom_studio.insights.facts import build_facts
from test_insights_verify import (
    CLAIM_CASES,
    DOC_CASES,
    IMBALANCED,
    UNDEFINED_GROUP,
    UNDEFINED_RELATE,
    _doc,
    difference,
    direction,
    mk,
    one,
    quality,
    ranking,
    ref,
    rehash,
    sizes,
    strength,
    undefined,
    verdict,
)

LANGS = ("en", "tr")


def _deep(n: int) -> Any:
    node: Any = []
    for _ in range(n):
        node = [node]
    return node


#: JSON-compatible (and a few JSON-incompatible) values an untrusted payload may carry in any position.
JUNK: list[Any] = [
    None, True, False, 0, -1, 7, 2**70, 1.5, math.nan, math.inf, "", "x", "x" * 300,
    [], [None], [[]], [[], []], {}, {"a": None}, {"a": []}, _deep(30),
]  # fmt: skip


def _same_value(a: Any, b: Any) -> bool:
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    return type(a) is type(b) and a == b


def _paths(node: Any, prefix: tuple[Any, ...] = (), depth: int = 4):
    """Every position (dict key or list index) up to ``depth`` levels below ``node``."""
    if depth == 0:
        return
    if isinstance(node, dict):
        for k, v in node.items():
            yield (*prefix, k)
            yield from _paths(v, (*prefix, k), depth - 1)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield (*prefix, i)
            yield from _paths(v, (*prefix, i), depth - 1)


def _get(node: Any, path: tuple[Any, ...]) -> Any:
    for p in path:
        node = node[p]
    return node


def _set(node: Any, path: tuple[Any, ...], value: Any) -> None:
    _get(node, path[:-1])[path[-1]] = value


# --- the base claims every mutation starts from ---------------------------------------------------------------------


def base_claims() -> list[tuple[str, dict[str, Any], dict[str, Any]]]:
    r, c, i, g = relate_core(), compare_core(), inspect_core(), cluster_core()
    return [
        ("direction", r, direction(r)),
        ("band", r, strength(r)),
        ("difference", c, difference(c)),
        ("ranking", c, ranking(c)),
        ("cluster_sizes", g, sizes(g)),
        ("cluster_subset", g, sizes(g, 2, [{"id": 1, "size": 8}])),
        ("excluded", r, quality(r, "relate.exclusion", "rows_excluded", None, 2)),
        ("missing", i, quality(i, "inspect.missing", "missing_values", "height", 3)),
        ("group_key", c, quality(c, "compare.scope", "missing_group_key", None, 1)),
        (
            "imbalance",
            IMBALANCED,
            quality(IMBALANCED, "compare.balance", "group_size_imbalance", None, 5, n_max=30),
        ),  # fmt: skip
        (
            "undefined_relate",
            UNDEFINED_RELATE,
            undefined(
                UNDEFINED_RELATE, "relate.association", None, "coefficient", "constant_input"
            ),
        ),  # fmt: skip
        (
            "undefined_inspect",
            i,
            undefined(i, "inspect.numeric", "weight", "sample_sd", "requires_n_ge_2", 1),
        ),  # fmt: skip
        (
            "undefined_group",
            UNDEFINED_GROUP,
            undefined(UNDEFINED_GROUP, "compare.group", "B", "sample_sd", None, 1),
        ),  # fmt: skip
    ]


@pytest.mark.parametrize(
    ("name", "core", "claim"), base_claims(), ids=[b[0] for b in base_claims()]
)
def test_the_base_claims_are_verified(
    name: str, core: dict[str, Any], claim: dict[str, Any]
) -> None:
    assert one(claim, core)["status"] == "verified", one(claim, core)


# --- 1. untrusted shapes fail closed -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "core", "claim"), base_claims(), ids=[b[0] for b in base_claims()]
)
def test_no_junk_in_any_position_of_a_claim_raises_or_verifies(
    name: str, core: dict[str, Any], claim: dict[str, Any]
) -> None:
    count = 0
    for path in _paths(claim):
        original = _get(claim, path)
        for junk in JUNK:
            if _same_value(junk, original):
                continue
            if path == ("id",) and isinstance(junk, str) and junk and len(junk) <= 32:
                continue  # another valid identifier is still a valid claim
            if path == ("args", "code") and junk is None:
                continue  # an undefined_value claim may leave the reason code unstated (a true, weaker claim)
            mutated = copy.deepcopy(claim)
            _set(mutated, path, junk)
            out = V.verify_claims([mutated], core, result_sha256=SHA)  # must not raise
            assert out["status"] != "verified", (path, junk, out)
            assert out["claims"][0]["status"] != "verified", (path, junk, out)
            count += 1
        if isinstance(_get(claim, path[:-1]), dict):  # deleting a key is also a mutation
            mutated = copy.deepcopy(claim)
            del _get(mutated, path[:-1])[path[-1]]
            assert V.verify_claims([mutated], core, result_sha256=SHA)["status"] != "verified", path
    assert count > 100


@pytest.mark.parametrize(
    ("label", "mutate"),
    [
        ("predicate_list", lambda c: c.update(predicate=[])),
        ("predicate_dict", lambda c: c.update(predicate={})),
        ("hedge_list", lambda c: c.update(hedge=[])),
        ("level_list", lambda c: c.update(claim_level=[])),
        ("issue_list", lambda c: c["args"].update(issue=[])),
        ("issue_dict", lambda c: c["args"].update(issue={})),
        ("issue_missing", lambda c: c["args"].pop("issue")),
        ("id_list", lambda c: c.update(id=[])),
        ("sha_list", lambda c: c.update(result_sha256=[])),
        ("args_none", lambda c: c.update(args=None)),
    ],
)
def test_review_counterexamples_for_data_quality_claims_fail_closed(
    label: str, mutate: Any
) -> None:
    core = inspect_core()
    claim = quality(core, "inspect.missing", "missing_values", "height", 3)
    claims = [claim, direction(relate_core(), "negative", cid="k9")]
    mutate(claim)
    out = V.verify_claims(claims, core, result_sha256=SHA)  # incl. the contradiction pass
    assert out["status"] != "verified"
    assert out["claims"][0]["status"] != "verified"


def test_contradiction_grouping_ignores_malformed_claims() -> None:
    core = relate_core()
    good_a, good_b = direction(core, "negative", cid="a"), direction(core, "positive", cid="b")
    bad = [mk([], {}, cid="c"), mk("association_direction", {"x": []}, cid="d"), None, 5, "x", []]  # type: ignore[arg-type]
    out = V.verify_claims([good_a, good_b, *bad], core, result_sha256=SHA)
    by_id = {c["id"]: c for c in out["claims"]}
    assert by_id["a"]["status"] == "verified"
    assert "contradictory_claims" in by_id["b"]["reasons"]
    assert all(c["status"] != "verified" for c in out["claims"][2:])


@pytest.mark.parametrize("batch", [None, {}, "claims", 5, ({},), {"a": 1}])
def test_a_malformed_batch_is_rejected_not_verified(batch: Any) -> None:
    out = V.verify_claims(batch, relate_core(), result_sha256=SHA)
    assert (
        out["status"] == "rejected" and out["reasons"] == ["invalid_batch"] and out["claims"] == []
    )


def test_an_empty_batch_is_not_evidence() -> None:
    out = V.verify_claims([], relate_core(), result_sha256=SHA)
    assert out["status"] == "insufficient" and out["reasons"] == ["empty_batch"]
    assert out["counts"] == {"verified": 0, "rejected": 0, "insufficient": 0}


def test_oversized_batches_arguments_and_nesting_are_bounded() -> None:
    core = relate_core()
    out = V.verify_claims([direction(core)] * (V.MAX_CLAIMS + 1), core, result_sha256=SHA)
    assert (
        out["status"] == "rejected"
        and out["reasons"] == ["input_too_large"]
        and out["claims"] == []
    )
    long_list = direction(core, "negative", x="alpha")
    long_list["args"]["evidence"] = [ref(core, "relate.direction_strength")] * (V.MAX_ARG_ITEMS + 1)
    assert "input_too_large" in one(long_list, core)["reasons"]
    deep = direction(core)
    deep["args"]["x"] = _deep(V.MAX_ARG_DEPTH + 2)
    assert "input_too_large" in one(deep, core)["reasons"]
    wide = direction(core)
    wide["args"]["x"] = "x" * (V.MAX_TEXT + 1)
    assert "input_too_large" in one(wide, core)["reasons"]


@pytest.mark.parametrize("bad", [True, False, 0, -1, 2.5, "10", None, [10]])
def test_the_trusted_small_n_policy_must_be_a_positive_integer(bad: Any) -> None:
    core = relate_core()
    doc = compose(core, "en", {}, result_sha256=SHA)
    with pytest.raises(ValueError, match="small_n"):
        V.verify_claims([direction(core)], core, result_sha256=SHA, small_n=bad)
    with pytest.raises(ValueError, match="small_n"):
        V.verify_document(doc, core, result_sha256=SHA, small_n=bad)
    with pytest.raises(ValueError, match="small_n"):
        V.derive_claims(doc, core, result_sha256=SHA, small_n=bad)


@pytest.mark.parametrize("bad", ["l.relate_causal", 5, [1], {"a": 1}])
def test_the_trusted_limitations_argument_must_be_a_collection_of_ids(bad: Any) -> None:
    with pytest.raises(ValueError, match="limitations"):
        V.verify_claims(
            [direction(relate_core())], relate_core(), result_sha256=SHA, limitations=bad
        )


@pytest.mark.parametrize("root", [None, [], "doc", 5, 1.5, True, [{"findings": []}]])
def test_a_malformed_document_root_is_rejected(root: Any) -> None:
    core = relate_core()
    out = V.verify_document(root, core, result_sha256=SHA)
    assert out["status"] == "rejected" and out["claims"] == []
    assert out["document"][0]["reasons"] == ["invalid_document_shape"]
    assert V.derive_claims(root, core, result_sha256=SHA) == []


DOC_BASES = {
    "relate": relate_core(),
    "inspect": inspect_core(),
    "compare": compare_core(),
    "cluster": cluster_core(),
}
#: top-level keys the verifier does not check (declared in the report's ``scope``); everything else is checked
UNCHECKED_KEYS = {"source", "fallback", "next", "notices", "model"}


@pytest.mark.parametrize("op", DOC_BASES)
def test_no_junk_in_any_position_of_a_document_raises_and_checked_parts_never_verify(
    op: str,
) -> None:
    core = DOC_BASES[op]
    doc = _doc(core, "en")
    assert V.verify_document(doc, core, result_sha256=SHA)["status"] == "verified"
    checked_mutations = 0
    for path in _paths(doc, depth=3):
        original = _get(doc, path)
        for junk in JUNK:
            if _same_value(junk, original):
                continue
            if path == ("hypotheses",) and junk == []:
                continue  # showing fewer hypotheses is a legitimate selection, not a forgery
            mutated = copy.deepcopy(doc)
            _set(mutated, path, junk)
            out = V.verify_document(mutated, core, result_sha256=SHA)  # must not raise
            derived = V.derive_claims(mutated, core, result_sha256=SHA)  # must not raise either
            assert isinstance(derived, list)
            if path[0] not in UNCHECKED_KEYS:
                assert out["status"] != "verified", (path, junk)
                checked_mutations += 1
        if (
            isinstance(_get(doc, path[:-1]) if len(path) > 1 else doc, dict)
            and path[0] not in UNCHECKED_KEYS
        ):
            mutated = copy.deepcopy(doc)
            parent = _get(mutated, path[:-1]) if len(path) > 1 else mutated
            del parent[path[-1]]
            assert V.verify_document(mutated, core, result_sha256=SHA)["status"] != "verified", path
    assert checked_mutations > 200


@pytest.mark.parametrize(
    ("label", "mutate"),
    [
        ("finding_id_list", lambda d: d["findings"][0].update(id=["e1"])),
        ("finding_id_dict", lambda d: d["findings"][1].update(id={})),
        ("findings_none", lambda d: d.update(findings=None)),
        ("findings_dict", lambda d: d.update(findings={"a": 1})),
        ("finding_not_a_dict", lambda d: d["findings"].append(7)),
        ("limitations_none", lambda d: d.update(limitations=None)),
        ("limitation_id_list", lambda d: d["limitations"][0].update(id=[])),
        ("limitation_not_a_dict", lambda d: d["limitations"].append("l.scope")),
        ("context_none", lambda d: d.update(context=None)),
        ("context_entry_list", lambda d: d.update(context=[[]])),
        ("context_column_list", lambda d: d.update(context=[{"column": [], "tag": "income"}])),
        ("hypotheses_none", lambda d: d.update(hypotheses=None)),
        ("hypothesis_id_list", lambda d: d["hypotheses"][0].update(id=[])),
        ("hypothesis_not_a_dict", lambda d: d["hypotheses"].append(None)),
        ("evidence_none", lambda d: d.update(evidence=None)),
        ("identity_none", lambda d: d.update(identity=None)),
        ("identity_list", lambda d: d.update(identity=[])),
        ("truncated_none", lambda d: d.update(truncated=None)),
        ("language_list", lambda d: d.update(language=[])),
        ("version_list", lambda d: d.update(version=[])),
        ("operation_list", lambda d: d.update(operation=[])),
        ("headline_list", lambda d: d.update(headline=[])),
    ],
)
@pytest.mark.parametrize("lang", LANGS)
def test_review_counterexamples_for_documents_fail_closed(
    label: str, mutate: Any, lang: str
) -> None:
    core = relate_core()
    doc = _doc(core, lang)
    mutate(doc)
    out = V.verify_document(doc, core, result_sha256=SHA)
    assert out["status"] in {"rejected", "insufficient"}, (label, out)
    V.derive_claims(doc, core, result_sha256=SHA)


def test_oversized_documents_are_bounded() -> None:
    core = relate_core()
    doc = _doc(core, "en")
    doc["findings"] = doc["findings"] * V.MAX_DOC_LIST
    out = V.verify_document(doc, core, result_sha256=SHA)
    assert out["status"] == "rejected"
    assert "input_too_large" in {r for c in out["document"] for r in c["reasons"]}
    doc = _doc(core, "en")
    doc["findings"][0]["text"] = "x" * (V.MAX_TEXT + 1)
    assert "input_too_large" in {r for c in V.verify_document(doc, core, result_sha256=SHA)["document"] for r in c["reasons"]}  # fmt: skip


def test_claims_are_derived_only_from_validated_findings() -> None:
    core = compare_core()
    doc = _doc(core, "en")
    full = V.derive_claims(doc, core, result_sha256=SHA)
    assert full
    ext = next(f["id"] for f in doc["evidence"] if f["kind"] == "compare.extremes")
    forged = copy.deepcopy(doc)
    for f in forged["findings"]:
        if f["id"] == ext:
            f["text"] = "Highest group mean of score: Z (99)."  # not its template sentence
    derived = {c["predicate"] for c in V.derive_claims(forged, core, result_sha256=SHA)}
    assert "group_ranking" not in derived and "group_difference_direction" not in derived
    pointing_elsewhere = copy.deepcopy(doc)
    for f in pointing_elsewhere["findings"]:
        if f["id"] == ext:
            f["evidence"] = ["e1"]
    assert "group_ranking" not in {c["predicate"] for c in V.derive_claims(pointing_elsewhere, core, result_sha256=SHA)}  # fmt: skip


# --- 2. evidence-subject binding ------------------------------------------------------------------------------------

I = inspect_core()  # noqa: E741
C = compare_core()
G = cluster_core()


def _centroid_ref(core: dict[str, Any], i: int) -> dict[str, str]:
    return ref(core, "cluster.centroid", i)


REV_CLAIM_CASES: list[tuple[str, Any, list[dict[str, Any]], dict[str, Any], int, str]] = [
    (
        "undefined_cites_another_column",
        I,
        [
            undefined(I, "inspect.numeric", "weight", "sample_sd", "requires_n_ge_2", 0)
        ],  # fact of height
        {},
        0,
        "evidence_subject_mismatch",
    ),
    (
        "undefined_cites_another_group",
        UNDEFINED_GROUP,
        [undefined(UNDEFINED_GROUP, "compare.group", "B", "sample_sd", None, 0)],  # fact of group A
        {},
        0,
        "evidence_subject_mismatch",
    ),
    (
        "undefined_statistic_not_in_cited_fact",
        I,
        [undefined(I, "inspect.numeric", "height", "sample_sd", None, 0)],
        {},
        0,
        "undefined_not_present",
    ),
    (
        "missing_values_cites_another_columns_fact",
        I,
        [
            quality(
                I,
                "inspect.numeric",
                "missing_values",
                "height",
                3,
                evidence=[ref(I, "inspect.numeric", 1)],
            )
        ],
        {},
        0,
        "evidence_subject_mismatch",
    ),
    (
        "missing_values_count_not_in_cited_fact",
        I,
        [quality(I, "inspect.missing", "missing_values", "weight", 3)],
        {},
        0,
        "evidence_subject_mismatch",
    ),
    (
        "cluster_size_cites_unrelated_centroid",
        G,
        [
            sizes(
                G,
                2,
                [{"id": 1, "size": 8}],
                True,
                evidence=[ref(G, "cluster.overview"), _centroid_ref(G, 0)],
            )
        ],
        {},
        0,
        "evidence_subject_mismatch",
    ),
    (
        "cluster_k_without_overview",
        G,
        [sizes(G, 2, None, True, evidence=[ref(G, "cluster.sizes")])],
        {},
        0,
        "evidence_subject_mismatch",
    ),
    (
        "cluster_k_not_supported_by_cited_overview",
        G,
        [sizes(G, 3)],
        {},
        0,
        "evidence_subject_mismatch",
    ),
    (
        "cluster_complete_claimed_for_a_subset",
        G,
        [sizes(G, 2, [{"id": 1, "size": 8}], True)],
        {},
        0,
        "cluster_count_mismatch",
    ),
    (
        "cluster_subset_claimed_for_all",
        G,
        [sizes(G, 2, [{"id": 0, "size": 12}, {"id": 1, "size": 8}], False)],
        {},
        0,
        "cluster_count_mismatch",
    ),
    (
        "cluster_complete_missing",
        G,
        [{**sizes(G), "args": {k: v for k, v in sizes(G)["args"].items() if k != "complete"}}],
        {},
        0,
        "invalid_argument",
    ),  # fmt: skip
    ("cluster_complete_not_bool", G, [sizes(G, 2, None, 1)], {}, 0, "invalid_argument"),
]


@pytest.mark.parametrize(
    ("name", "core", "claims", "kw", "idx", "reason"),
    REV_CLAIM_CASES,
    ids=[c[0] for c in REV_CLAIM_CASES],
)
def test_claims_must_be_bound_to_the_subject_of_their_evidence(
    name: str, core: dict[str, Any], claims: list[Any], kw: dict[str, Any], idx: int, reason: str
) -> None:
    got = V.verify_claims(copy.deepcopy(claims), core, result_sha256=SHA, **kw)["claims"][idx]
    assert reason in got["reasons"], (name, got)
    assert got["status"] == "rejected"


def test_a_cluster_claim_may_cite_the_centroid_of_the_cluster_it_names() -> None:
    claim = sizes(
        G,
        2,
        [{"id": 1, "size": 8}],
        False,
        evidence=[ref(G, "cluster.overview"), _centroid_ref(G, 1)],
    )
    assert one(claim, G)["status"] == "verified"


# display names are not identities


def _collide_groups() -> dict[str, Any]:
    return compare_core(
        [group("A", 12, 50.0), group("A\t", 12, 60.0), group("C", 12, 41.25)], n_missing_key=0
    )


def _collide_long_groups() -> dict[str, Any]:
    return compare_core([group("x" * 60 + "a", 12, 50.0), group("x" * 60 + "b", 12, 60.0), group("C", 12, 41.25)], n_missing_key=0)  # fmt: skip


def _collide_columns() -> dict[str, Any]:
    core = inspect_core()
    twin = copy.deepcopy(core["result"]["columns"][0])
    twin["name"] = "height\t"
    twin["n_missing"], twin["n_valid"] = 5, 15
    core["result"]["columns"].append(twin)
    core["inputs"]["columns"].append({"name": "height\t", "kind": "numeric"})
    return core


def _collide_relate() -> dict[str, Any]:
    return relate_core(x="a", y="a\t")


def test_the_fixtures_really_collide_after_display_cleaning() -> None:
    from axiom_studio.insights.facts import clean_name

    assert clean_name("A") == clean_name("A\t")
    assert clean_name("x" * 60 + "a") == clean_name("x" * 60 + "b")
    assert clean_name("height") == clean_name("height\t")
    assert clean_name("a") == clean_name("a\t")


@pytest.mark.parametrize(
    ("make", "build"),
    [
        (
            _collide_groups,
            lambda c: difference(
                c, "A", "C", evidence=[ref(c, "compare.group", 0), ref(c, "compare.group", 2)]
            ),
        ),
        (
            _collide_groups,
            lambda c: ranking(c, "highest", ["A"], evidence=[ref(c, "compare.group", 1)]),
        ),
        (
            _collide_long_groups,
            lambda c: ranking(
                c, "highest", [V.clean_name("x" * 60 + "b")], evidence=[ref(c, "compare.group", 1)]
            ),
        ),  # fmt: skip
        (
            _collide_columns,
            lambda c: quality(
                c,
                "inspect.numeric",
                "missing_values",
                "height",
                3,
                evidence=[ref(c, "inspect.numeric", 0)],
            ),
        ),  # fmt: skip
        (
            _collide_columns,
            lambda c: undefined(c, "inspect.numeric", "height", "sample_sd", None, 0),
        ),
        (_collide_relate, lambda c: direction(c, "negative", x="a", y="a")),
        (_collide_relate, lambda c: strength(c, "moderate", x="a", y="a")),
    ],
)
def test_names_that_render_identically_are_ambiguous_not_silently_resolved(
    make: Any, build: Any
) -> None:
    core = make()
    claim = build(core)
    out = one(claim, core)
    assert "subject_ambiguous" in out["reasons"], out
    assert out["status"] in {"insufficient", "rejected"} and out["status"] != "verified"


def test_a_false_ranking_that_names_none_of_the_colliding_groups_is_rejected_not_ambiguous() -> (
    None
):
    core = _collide_groups()  # 'A<tab>' (60) is the true highest; 'C' (41.25) is not
    claim = ranking(core, "highest", ["C"], evidence=[ref(core, "compare.group", 2)])
    out = one(claim, core)
    assert out["status"] == "rejected" and "ranking_mismatch" in out["reasons"], out
    assert "subject_ambiguous" not in out["reasons"]


def test_a_ranking_that_names_a_colliding_group_is_ambiguous_even_when_not_the_extreme() -> None:
    core = _collide_groups()
    claim = ranking(core, "lowest", ["A"], evidence=[ref(core, "compare.group", 0)])
    assert "subject_ambiguous" in one(claim, core)["reasons"]


def test_a_claim_about_a_subject_the_collision_does_not_touch_is_still_verified() -> None:
    """A and 'A<tab>' collide, but 'C' is the unique lowest group and the claim cites only C."""
    core = _collide_groups()
    claim = ranking(core, "lowest", ["C"], evidence=[ref(core, "compare.group", 2)])
    assert one(claim, core)["status"] == "verified"


@pytest.mark.parametrize("make", [_collide_groups, _collide_long_groups, _collide_columns])
@pytest.mark.parametrize("lang", LANGS)
def test_documents_over_colliding_names_are_not_verified(make: Any, lang: str) -> None:
    core = make()
    doc = compose(core, lang, {}, result_sha256=SHA)
    out = V.verify_document(doc, core, result_sha256=SHA)
    found = {r for c in out["claims"] for r in c["reasons"]} | {
        r for c in out["document"] for r in c["reasons"]
    }
    assert out["status"] != "verified" and "subject_ambiguous" in found


# --- 3. document scope: limitations, context, what is unchecked ----------------------------------------------------


def _extra_limitation(d: dict[str, Any]) -> None:
    d["limitations"].append({"id": "l.reassurance", "text": "All of this is statistically proven."})


def _dup_limitation(d: dict[str, Any]) -> None:
    d["limitations"].append(copy.deepcopy(d["limitations"][0]))


def _limitation_extra_key(d: dict[str, Any]) -> None:
    d["limitations"][0]["note"] = "x"


def _undefined_not_applicable(d: dict[str, Any]) -> None:
    d["limitations"].append({"id": "l.undefined", "text": "A value the Core marked undefined stays undefined here."})  # fmt: skip


def _undefined_text(d: dict[str, Any]) -> None:
    for x in d["limitations"]:
        if x["id"] == "l.undefined":
            x["text"] = "Undefined values were estimated."


def _truncated_text(d: dict[str, Any]) -> None:
    for x in d["limitations"]:
        if x["id"] == "l.truncated":
            x["text"] = "Everything is shown."


def _truncated_flag(d: dict[str, Any]) -> None:
    d["truncated"] = []


def _extra_top_key(d: dict[str, Any]) -> None:
    d["approved_by_model"] = True


def _identity_extra_key(d: dict[str, Any]) -> None:
    d["identity"]["verified"] = True


MANY = compare_core([group(f"G{i:02d}", 12, 40.0 + i) for i in range(14)], n_missing_key=0)

#: (name, core, mutation, rehash?, expected reason)
REV_DOC_CASES = [
    ("limitation_extra_id", relate_core(), _extra_limitation, "limitation_unexpected"),
    ("limitation_duplicate", relate_core(), _dup_limitation, "limitation_duplicate"),
    ("limitation_entry_extra_key", relate_core(), _limitation_extra_key, "invalid_document_shape"),
    (
        "undefined_limitation_when_defined",
        relate_core(),
        _undefined_not_applicable,
        "limitation_unexpected",
    ),
    ("undefined_limitation_text", UNDEFINED_RELATE, _undefined_text, "limitation_text_mismatch"),
    ("truncated_limitation_text", MANY, _truncated_text, "limitation_text_mismatch"),
    ("truncated_list", MANY, _truncated_flag, "invalid_document_shape"),
    ("extra_top_level_key", relate_core(), _extra_top_key, "invalid_document_shape"),
    ("identity_extra_key", relate_core(), _identity_extra_key, "invalid_document_shape"),
]


@pytest.mark.parametrize(
    ("name", "core", "mutate", "reason"), REV_DOC_CASES, ids=[c[0] for c in REV_DOC_CASES]
)
@pytest.mark.parametrize("lang", LANGS)
def test_document_scope_is_exact_not_merely_present(name: str, core: dict[str, Any], mutate: Any, reason: str, lang: str) -> None:  # fmt: skip
    doc = compose(core, lang, {}, result_sha256=SHA)
    assert V.verify_document(doc, core, result_sha256=SHA)["status"] == "verified"
    mutate(doc)
    rehash(doc)
    out = V.verify_document(doc, core, result_sha256=SHA)
    assert reason in {r for c in out["document"] for r in c["reasons"]}, (name, out["document"])
    assert out["status"] == "rejected"


@pytest.mark.parametrize("lang", LANGS)
def test_the_dynamic_limitation_texts_equal_what_the_producer_renders(lang: str) -> None:
    for core, lid in ((UNDEFINED_RELATE, "l.undefined"), (MANY, "l.truncated")):
        doc = compose(core, lang, {}, result_sha256=SHA)
        assert any(x["id"] == lid for x in doc["limitations"])
        assert V.verify_document(doc, core, result_sha256=SHA)["status"] == "verified"


CTX = {"education": "education", "income": "income"}


def _economic() -> tuple[dict[str, Any], dict[str, Any]]:
    core = relate_core(0.9, x="education", y="income")
    return core, compose(core, "en", CTX, result_sha256=SHA)


def test_context_asserted_only_by_the_document_is_not_trusted() -> None:
    core, doc = _economic()
    assert any(h["economic"] for h in doc["hypotheses"]) and doc["context"]
    unconfirmed = V.verify_document(doc, core, result_sha256=SHA)
    reasons = {r for c in unconfirmed["document"] for r in c["reasons"]}
    assert "context_unconfirmed" in reasons and unconfirmed["status"] == "insufficient"
    by_check = {c["check"]: c["reasons"] for c in unconfirmed["document"]}
    assert "context_unconfirmed" in by_check["context"]  # the context itself ...
    assert (
        "context_unconfirmed" in by_check["hypotheses"]
    )  # ... and the hypothesis that depends on it
    confirmed = V.verify_document(doc, core, result_sha256=SHA, confirmed_context=CTX)
    assert confirmed["status"] == "verified"


def test_a_document_context_that_differs_from_the_confirmed_one_is_rejected() -> None:
    core, doc = _economic()
    other = {"education": "income", "income": "education"}
    out = V.verify_document(doc, core, result_sha256=SHA, confirmed_context=other)
    assert (
        "context_mismatch" in {r for c in out["document"] for r in c["reasons"]}
        and out["status"] == "rejected"
    )
    out = V.verify_document(doc, core, result_sha256=SHA, confirmed_context={})
    assert "context_mismatch" in {r for c in out["document"] for r in c["reasons"]}


def test_economic_hypotheses_without_any_context_are_not_applicable() -> None:
    core, doc = _economic()
    plain = compose(core, "en", {}, result_sha256=SHA)
    assert not any(h["economic"] for h in plain["hypotheses"])
    assert V.verify_document(plain, core, result_sha256=SHA)["status"] == "verified"
    graft = copy.deepcopy(doc)
    graft["context"] = []
    rehash(graft)
    out = V.verify_document(graft, core, result_sha256=SHA, confirmed_context={})
    assert "hypothesis_invalid" in {r for c in out["document"] for r in c["reasons"]}


@pytest.mark.parametrize("bad", [[("education", "education")], "education", 5, {"education": "astrology"}, {"nope": "income"}, {"education": []}, {1: "income"}])  # fmt: skip
def test_the_trusted_confirmed_context_must_be_a_valid_mapping(bad: Any) -> None:
    core, doc = _economic()
    with pytest.raises(ValueError, match="confirmed_context"):
        V.verify_document(doc, core, result_sha256=SHA, confirmed_context=bad)


@pytest.mark.parametrize("op", DOC_BASES)
@pytest.mark.parametrize("lang", LANGS)
def test_the_report_states_what_was_checked_and_what_was_not(op: str, lang: str) -> None:
    core = DOC_BASES[op]
    doc = _doc(core, lang)
    out = V.verify_document(doc, core, result_sha256=SHA)
    scope = out["scope"]
    assert scope["complete"] is False
    assert set(scope["unchecked"]) == UNCHECKED_KEYS
    assert not set(scope["checked"]) & UNCHECKED_KEYS
    assert set(scope["checked"]) | set(scope["unchecked"]) == set(doc)
    # the unchecked parts really are not examined: changing them does not change the verdict
    for key in UNCHECKED_KEYS:
        changed = copy.deepcopy(doc)
        changed[key] = "anything"
        if key != "model":  # the producer's integrity hash covers every part but ``model``
            assert V.verify_document(changed, core, result_sha256=SHA)["status"] != "verified"
            rehash(changed)
        assert V.verify_document(changed, core, result_sha256=SHA)["status"] == out["status"], key


def test_a_claim_report_does_not_claim_to_cover_a_document() -> None:
    out = V.verify_claims([direction(relate_core())], relate_core(), result_sha256=SHA)
    assert "scope" not in out and out["status"] == "verified"


# --- 4. independent restatement of extremes ----------------------------------------------------------------------


def _ctx(core: dict[str, Any]) -> Any:
    return V._Context(core, SHA, V.SMALL_N)  # noqa: SLF001


def _fact(ctx: Any, kind: str, i: int = 0) -> dict[str, Any]:
    return [f for f in ctx.fact_list if f["kind"] == kind][i]


def _forge(fact: dict[str, Any], **values: Any) -> dict[str, Any]:
    return {**fact, "values": {**fact["values"], **values}}


def test_cluster_extremes_must_be_the_actual_extremes_of_the_displayed_clusters() -> None:
    core = cluster_core((5, 4, 3, 2, 1))  # f1 means 10, 11, 12, 13, 14 (higher id, higher mean)
    ctx = _ctx(core)
    f1 = next(
        f
        for f in ctx.fact_list
        if f["kind"] == "cluster.extremes" and f["values"]["feature"] == "f1"
    )
    assert (f1["values"]["hi_id"], f1["values"]["lo_id"]) == (4, 0)
    assert V._restate(f1, ctx) == []  # noqa: SLF001
    # substitute an intermediate cluster: self-consistent with the cluster it names, but not the maximum
    assert V._restate(_forge(f1, hi_id=2, hi_mean=12.0), ctx) == ["evidence_inconsistent"]  # noqa: SLF001
    assert V._restate(_forge(f1, lo_id=2, lo_mean=12.0), ctx) == ["evidence_inconsistent"]  # noqa: SLF001
    assert V._restate(_forge(f1, hi_id=0, hi_mean=10.0, lo_id=4, lo_mean=14.0), ctx) == [
        "evidence_inconsistent"
    ]  # noqa: SLF001


def test_cluster_extremes_are_scoped_to_the_displayed_clusters() -> None:
    core = cluster_core(
        tuple([2] * 14), n_excluded=0
    )  # f1 means 10..23; the producer displays the first 12
    ctx = _ctx(core)
    f1 = next(
        f
        for f in ctx.fact_list
        if f["kind"] == "cluster.extremes" and f["values"]["feature"] == "f1"
    )
    assert (
        f1["values"]["hi_id"] == 11
    )  # the maximum among the displayed clusters, not of all fourteen
    assert V._restate(f1, ctx) == []  # noqa: SLF001
    assert V._restate(_forge(f1, hi_id=13, hi_mean=23.0), ctx) == ["evidence_inconsistent"]  # noqa: SLF001
    doc = compose(core, "en", {}, result_sha256=SHA)
    assert V.verify_document(doc, core, result_sha256=SHA)["status"] == "verified"


def test_known_gap_cluster_extremes_evidence_covers_the_first_twelve_clusters_only() -> None:
    """KNOWN GAP (recorded, not repaired): with more than 12 clusters the ``cluster.extremes`` evidence entry names
    the extreme among the displayed clusters only (cluster 11); cluster 13 has a higher mean. The 14 findings are
    already full of per-cluster sentences, so no extremes sentence is displayed, the truncation limitation is
    present and the document verifies. The verifier restates exactly what the producer displayed."""
    core = cluster_core(tuple([2] * 14), n_excluded=0)
    assert core["result"]["clusters"][13]["original_units"]["f1"]["mean"] == 23.0
    doc = compose(core, "en", {}, result_sha256=SHA)
    assert any(x["id"] == "l.truncated" for x in doc["limitations"])
    assert doc["truncated"] == ["clusters"]
    assert not any("highest cluster mean" in f["text"] for f in doc["findings"])
    extremes = next(
        e
        for e in doc["evidence"]
        if e["kind"] == "cluster.extremes" and e["values"]["feature"] == "f1"
    )
    assert extremes["values"]["hi_id"] == 11
    assert V.verify_document(doc, core, result_sha256=SHA)["status"] == "verified"


def test_closed_gap_tied_cluster_extremes_are_named() -> None:
    """CLOSED in template /3 (FINAL-001 Q4). Under /1 and /2 ``cluster.extremes`` named the first of several clusters
    with equal means and the verifier accepted any of them. The fact now lists the other tied clusters
    (``hi_also``), so the named set must be exactly the tied set."""
    core = cluster_core((6, 5, 4, 3), n_excluded=0)
    for i in (2, 3):
        core["result"]["clusters"][i]["original_units"]["f1"]["mean"] = 99.0
    ctx = _ctx(core)
    f1 = next(
        f
        for f in ctx.fact_list
        if f["kind"] == "cluster.extremes" and f["values"]["feature"] == "f1"
    )
    assert f1["values"]["hi_id"] == 2 and f1["values"]["hi_also"] == [3]
    assert V._restate(f1, ctx) == []  # noqa: SLF001
    assert V._restate(_forge(f1, hi_also=[]), ctx) == ["evidence_inconsistent"]  # noqa: SLF001  (hides the tie)
    assert V._restate(_forge(f1, hi_id=3, hi_also=[2]), ctx) == []  # noqa: SLF001  (same tied set)
    assert V._restate(_forge(f1, hi_id=1, hi_mean=99.0), ctx) == ["evidence_inconsistent"]  # noqa: SLF001
    doc = compose(core, "en", {}, result_sha256=SHA)
    assert V.verify_document(doc, core, result_sha256=SHA)["status"] == "verified"


def test_compare_extremes_must_be_the_actual_extremes_of_all_groups() -> None:
    core = compare_core()  # B 62.5 > A 50.0 > C 41.25
    ctx = _ctx(core)
    ext = _fact(ctx, "compare.extremes")
    assert (ext["values"]["hi_key"], ext["values"]["lo_key"]) == ("B", "C")
    assert V._restate(ext, ctx) == []  # noqa: SLF001
    middle = _forge(ext, hi_key="A", hi_mean=50.0, difference=50.0 - 41.25, ratio=50.0 / 41.25)
    assert V._restate(middle, ctx) == ["evidence_inconsistent"]  # noqa: SLF001
    middle = _forge(ext, lo_key="A", lo_mean=50.0, difference=62.5 - 50.0, ratio=62.5 / 50.0)
    assert V._restate(middle, ctx) == ["evidence_inconsistent"]  # noqa: SLF001


def test_extremes_over_colliding_names_are_ambiguous() -> None:
    core = _collide_groups()
    ctx = _ctx(core)
    assert V._restate(_fact(ctx, "compare.extremes"), ctx) == ["subject_ambiguous"]  # noqa: SLF001


def test_restating_never_raises_on_forged_values_of_the_wrong_type() -> None:
    core = cluster_core()
    ctx = _ctx(core)
    for fact in ctx.fact_list:
        for key in fact["values"]:
            for junk in JUNK:
                forged = _forge(fact, **{key: junk})
                assert isinstance(V._restate(forged, ctx), list)  # noqa: SLF001


# --- the reason vocabulary: every code is exercised ------------------------------------------------------------------


def test_every_reason_code_is_exercised_by_a_table_or_a_dedicated_test() -> None:
    declared = {c[5] for c in CLAIM_CASES} | {c[4] for c in DOC_CASES}
    declared |= {c[5] for c in REV_CLAIM_CASES} | {c[3] for c in REV_DOC_CASES}
    dedicated = {
        # claim and document tables above and in test_insights_verify.py cover most codes; these have dedicated tests
        "evidence_undefined", "evidence_inconsistent", "path_unresolved", "contradictory_claims",
        "empty_batch", "invalid_batch", "input_too_large", "invalid_document_shape", "subject_ambiguous",
        "context_unconfirmed", "context_mismatch",
    }  # fmt: skip
    assert len(V.REASONS) == len(set(V.REASONS))
    assert declared | dedicated == set(V.REASONS), set(V.REASONS) ^ (declared | dedicated)


def test_every_verdict_class_is_consistent_with_the_reason_lists() -> None:
    assert set(V.INSUFFICIENT_REASONS) == {
        "evidence_missing", "evidence_undefined", "result_identity_missing",
        "empty_batch", "subject_ambiguous", "context_unconfirmed",
    }  # fmt: skip
    assert not set(V.INSUFFICIENT_REASONS) & set(V.REJECT_REASONS)
    assert verdict([direction(relate_core())], relate_core())[0]["status"] == "verified"
    assert build_facts(relate_core())[0]


def test_the_verifiers_display_constants_equal_the_fact_builders() -> None:
    from axiom_studio.insights import facts as F

    assert V.DISPLAY_CLUSTERS == F.MAX_CLUSTERS == 12
    assert V.DISPLAY_FEATURES == F.MAX_FEATURES == 8
