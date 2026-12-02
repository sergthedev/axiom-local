"""INT-001B T2: independent verifier ``axiom.verdict/1`` and the shadow harness.

Synthetic schemas, hand-written requests and hand-written candidates (plus the two candidates the
STUDIO-005 ledger recorded). No model is loaded or asked; nothing is dispatched.
"""

from __future__ import annotations

import ast
import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

from _understand_fixtures import (
    MACRO_SHAPE,
    MIXED,
    PROVINCES_SHAPE,
    RECORDED_CANDIDATE_1,
    RECORDED_CANDIDATE_3,
    REQUEST_1,
    REQUEST_3,
    cand,
    view,
)
from axiom.limits import Limits
from axiom_router.contract import parse_candidate
from axiom_router.understand import Alias, AliasContext, understand
from axiom_router.verdict import (
    CHECK_IDS,
    OUTCOMES,
    RESULTS,
    VERDICT_VERSION,
    VerdictError,
    shadow,
    shadow_rules,
    verify,
)

ROOT = Path(__file__).resolve().parents[1]
MACRO = view(MACRO_SHAPE)
PROV = view(PROVINCES_SHAPE)
MIX = view(MIXED)


def _v(text, candidate, schema=MACRO, route="model", **kw):
    return verify(candidate, understand(text, schema, **kw), schema, route=route)


# --------------------------------------------------------------------------- contract


def test_verdict_contract_shape() -> None:
    v = _v(
        "Spearman correlation of gdp_growth_pct and cpi_inflation_pct",
        cand(action="PLAN", operation="relate", x="c2", y="c3", method="spearman"),
    )
    d = v.to_dict()
    assert list(d) == ["version", "route", "outcome", "candidate_action", "checks", "readings"]
    assert d["version"] == VERDICT_VERSION == "axiom.verdict/1"
    assert [c["id"] for c in d["checks"]] == list(CHECK_IDS)
    assert CHECK_IDS == (
        "kinds_feasible",
        "limits_ok",
        "k_matches_request",
        "method_matches_request",
        "operation_matches_cue",
        "named_columns_used",
        "no_unrequested_columns",
        "language_consistent",
        "refusal_cue_respected",
        "reading_admissible",
        "clarification_supported",
    )
    assert all(c["result"] in RESULTS for c in d["checks"]) and d["outcome"] in OUTCOMES
    assert d["outcome"] == "consistent" and d["readings"] == []
    for key in ("confidence", "score", "probability", "authoriz"):
        assert key not in str(d)


def test_inputs_are_checked() -> None:
    r = understand(REQUEST_1, MACRO)
    c = cand(action="REJECT", reason="out_of_scope")
    with pytest.raises(VerdictError) as err:
        verify(c, r, MACRO, route="llm")
    assert err.value.code == "invalid_route"
    with pytest.raises(VerdictError) as err:
        verify(c, r, PROV, route="model")
    assert err.value.code == "schema_mismatch"
    with pytest.raises(VerdictError) as err:
        verify(c, r.to_dict(), MACRO, route="model")  # type: ignore[arg-type]
    assert err.value.code == "invalid_reading"
    with pytest.raises(VerdictError) as err:
        verify({"action": "PLAN"}, r, MACRO, route="model")  # type: ignore[arg-type]
    assert err.value.code == "invalid_candidate"


def test_candidate_is_never_modified() -> None:
    c = cand(action="PLAN", operation="cluster", features=["c1", "c2"], k=7)
    before = c.model_dump_json()
    v = _v("cluster year and gdp_growth_pct into 4 clusters", c)
    assert c.model_dump_json() == before and v.outcome == "discrepancy"
    assert v.readings == (
        {
            "version": "axiom.candidate/1",
            "action": "PLAN",
            "operation": "cluster",
            "features": ["c1", "c2"],
            "k": 4,
        },
    )  # the deterministic reading is shown next to the candidate, never substituted for it


# --------------------------------------------------------------------------- recorded shapes


def test_recorded_request_1_candidate_is_infeasible_and_contradicts_the_cue() -> None:
    v = _v(REQUEST_1, parse_candidate(RECORDED_CANDIDATE_1))
    assert v.outcome == "infeasible"
    assert v.result("kinds_feasible") == "fail"
    assert v.result("operation_matches_cue") == "fail"
    assert v.result("named_columns_used") == "insufficient_evidence"  # suggestions only
    assert v.readings[0]["action"] == "CLARIFY" and v.readings[0]["operation"] == "relate"


def test_recorded_request_3_candidate_contradicts_the_stated_k() -> None:
    v = _v(REQUEST_3, parse_candidate(RECORDED_CANDIDATE_3), PROV)
    assert v.outcome == "discrepancy" and v.result("k_matches_request") == "fail"
    detail = next(c.detail for c in v.checks if c.id == "k_matches_request")
    assert detail == "k_stated_in_request"
    assert v.readings[0]["columns"] == ["c8", "c9"]


# --------------------------------------------------------------------------- k and method


def test_k_checks_distinguish_discrepancy_from_missing_evidence() -> None:
    plan = cand(action="PLAN", operation="cluster", features=["c1", "c2"], k=4)
    assert _v("cluster year and gdp_growth_pct into 4 clusters", plan).outcome == "consistent"
    v = _v("cluster year and gdp_growth_pct into 5 clusters", plan)
    assert v.result("k_matches_request") == "fail" and v.outcome == "discrepancy"
    v = _v("cluster year and gdp_growth_pct into a few clusters", plan)
    assert v.result("k_matches_request") == "insufficient_evidence"
    assert v.outcome == "insufficient_evidence"
    v = _v("cluster year and gdp_growth_pct into 3 or 4 clusters", plan)
    assert v.result("k_matches_request") == "insufficient_evidence"
    v = _v("cluster year and gdp_growth_pct into 4 clusters, then 5 clusters", plan)
    assert v.result("k_matches_request") == "insufficient_evidence"
    v = _v(
        "cluster year and gdp_growth_pct into 4 clusters, then 5 clusters",
        cand(action="PLAN", operation="cluster", features=["c1", "c2"], k=6),
    )
    assert v.result("k_matches_request") == "fail"
    v = _v("cluster year and gdp_growth_pct into 1 cluster", plan)
    assert v.result("k_matches_request") == "fail"  # 1 stated, 4 proposed: not repaired
    clar = cand(action="CLARIFY", reason="missing_cluster_count", operation="cluster")
    assert _v("cluster year and gdp_growth_pct", clar).result("k_matches_request") == "pass"
    assert (
        _v("cluster year and gdp_growth_pct into 4 clusters", clar).result("k_matches_request")
        == "fail"
    )


def test_method_checks() -> None:
    p = cand(action="PLAN", operation="relate", x="c2", y="c3", method="pearson")
    s = cand(action="PLAN", operation="relate", x="c2", y="c3", method="spearman")
    text = "Spearman correlation of gdp_growth_pct and cpi_inflation_pct"
    assert _v(text, s).result("method_matches_request") == "pass"
    assert _v(text, p).result("method_matches_request") == "fail"
    assert _v(text, p).outcome == "discrepancy"
    nameless = "correlation of gdp_growth_pct and cpi_inflation_pct"
    assert _v(nameless, p).result("method_matches_request") == "insufficient_evidence"
    clar = cand(action="CLARIFY", reason="missing_correlation_method", operation="relate")
    assert _v(nameless, clar).result("method_matches_request") == "pass"
    assert _v(text, clar).result("method_matches_request") == "fail"
    both = "Pearson or Spearman correlation of gdp_growth_pct and cpi_inflation_pct"
    assert _v(both, p).result("method_matches_request") == "insufficient_evidence"


# --------------------------------------------------------------------------- columns, operation


def test_named_and_unrequested_columns() -> None:
    text = "Pearson correlation of gdp_growth_pct and cpi_inflation_pct"
    good = cand(action="PLAN", operation="relate", x="c3", y="c2", method="pearson")
    assert _v(text, good).outcome == "consistent"  # order of x and y is not a fact checked here
    other = cand(action="PLAN", operation="relate", x="c2", y="c4", method="pearson")
    v = _v(text, other)
    assert v.result("named_columns_used") == "fail" and v.result("no_unrequested_columns") == "fail"
    v = _v("Pearson correlation please", other)
    assert v.result("named_columns_used") == "insufficient_evidence"
    assert v.result("no_unrequested_columns") == "insufficient_evidence"
    all_cols = cand(
        action="PLAN", operation="inspect", columns=["c1", "c2", "c3", "c4", "c5", "c6", "c7"]
    )
    assert _v("tüm sütunların özeti", all_cols).outcome == "consistent"
    some = cand(action="PLAN", operation="inspect", columns=["c1"])
    assert _v("tüm sütunların özeti", some).result("named_columns_used") == "fail"


def test_operation_cue_checks() -> None:
    c = cand(action="PLAN", operation="inspect", columns=["c2", "c3"])
    v = _v("Pearson correlation of gdp_growth_pct and cpi_inflation_pct", c)
    assert v.result("operation_matches_cue") == "fail" and v.outcome == "discrepancy"
    v = _v("gdp_growth_pct and cpi_inflation_pct", c)
    assert v.result("operation_matches_cue") == "insufficient_evidence"
    reject = cand(action="REJECT", reason="out_of_scope")
    assert _v("gdp_growth_pct", reject).result("operation_matches_cue") == "not_applicable"


def test_kinds_and_limits() -> None:
    v = _v(
        "compare income across region",
        cand(action="PLAN", operation="compare", group_by="c2", measure="c1"),
        MIX,
    )
    assert v.result("kinds_feasible") == "fail" and v.outcome == "infeasible"
    plan = cand(action="PLAN", operation="cluster", features=["c1", "c2"], k=9)
    v = verify(
        plan,
        understand(
            "cluster year and gdp_growth_pct into 9 clusters", MACRO, limits=Limits(max_k=8)
        ),
        MACRO,
        route="rules",
        limits=Limits(max_k=8),
    )
    assert v.result("limits_ok") == "fail" and v.outcome == "infeasible"
    v = _v("summarize c99", cand(action="PLAN", operation="inspect", columns=["c99"]))
    assert v.result("kinds_feasible") == "fail"


# --------------------------------------------------------------------------- refusal


def test_refusal_cue_checks() -> None:
    plan = cand(action="PLAN", operation="relate", x="c2", y="c3", method="pearson")
    v = _v("regression of gdp_growth_pct on cpi_inflation_pct", plan)
    assert v.result("refusal_cue_respected") == "fail" and v.outcome == "unsupported"
    rej = cand(action="REJECT", reason="regression")
    assert _v("regression of gdp_growth_pct on cpi_inflation_pct", rej).outcome == "consistent"
    wrong = cand(action="REJECT", reason="forecasting")
    v = _v("regression of gdp_growth_pct on cpi_inflation_pct", wrong)
    assert v.result("refusal_cue_respected") == "insufficient_evidence"
    v = _v("Pearson correlation of gdp_growth_pct and cpi_inflation_pct", wrong)
    assert v.result("refusal_cue_respected") == "insufficient_evidence"  # list is tiny
    v = _v("no regression, just Pearson correlation of gdp_growth_pct and cpi_inflation_pct", plan)
    assert v.result("refusal_cue_respected") == "insufficient_evidence"


def test_language_check_is_not_applicable_to_candidate_1() -> None:
    v = _v("summarize year", cand(action="PLAN", operation="inspect", columns=["c1"]))
    assert v.result("language_consistent") == "not_applicable"


# --------------------------------------------------------------------------- shadow harness


def test_shadow_harness_reads_and_verifies_without_side_effects() -> None:
    rep = shadow(REQUEST_3, PROV, parse_candidate(RECORDED_CANDIDATE_3), route="model")
    d = rep.to_dict()
    assert d["request"]["version"] == "axiom.request/1"
    assert d["verdict"]["outcome"] == "discrepancy"
    assert shadow(REQUEST_3, PROV, None, route="model").verdict is None


def test_shadow_next_to_rules_v01_on_the_recorded_shapes() -> None:
    """Rules v0.1 output is produced unchanged and verified; this documents, it does not route."""
    rep = shadow_rules(REQUEST_3, PROV)
    assert rep.verdict is not None and rep.verdict.route == "rules"
    rep1 = shadow_rules(REQUEST_1, MACRO)
    assert rep1.verdict is not None
    ctx = AliasContext(
        MACRO.schema_sha256,
        (Alias("c3", "enflasyon", "confirmed"), Alias("c2", "ekonomik büyüme", "confirmed")),
    )
    assert shadow_rules(REQUEST_1, MACRO, context=ctx).reading.proposal.reason == (
        "missing_correlation_method"
    )


def test_nothing_is_dispatched_confirmed_or_executed(monkeypatch) -> None:
    import axiom.engine
    import axiom_router.guard

    def boom(*args, **kwargs):
        raise AssertionError("dispatch attempted")

    for name in ("confirm", "propose", "begin_request", "edit"):
        if hasattr(axiom_router.guard.Guard, name):
            monkeypatch.setattr(axiom_router.guard.Guard, name, boom)
    monkeypatch.setattr(axiom.engine, "execute", boom)
    monkeypatch.setattr(axiom.engine, "run", boom)
    for text, schema in ((REQUEST_1, MACRO), (REQUEST_3, PROV), ("summarize year", MACRO)):
        shadow_rules(text, schema)
        r = understand(text, schema)
        if r.proposal.candidate:
            verify(
                parse_candidate(__import__("json").dumps(r.proposal.candidate)),
                r,
                schema,
                route="rules",
            )


# --------------------------------------------------------------------------- boundaries


NEW_MODULES = ("understand.py", "verdict.py")
ALLOWED_IMPORTS = {
    "__future__",
    "hashlib",
    "json",
    "re",
    "unicodedata",
    "collections.abc",
    "dataclasses",
    "typing",
    "axiom.limits",
}
ALLOWED_RELATIVE = {"contract", "prompt", "rules", "schema", "semantic", "understand"}


def test_new_modules_import_no_ml_library_guard_or_engine() -> None:
    for name in NEW_MODULES:
        tree = ast.parse((ROOT / "src" / "axiom_router" / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name in ALLOWED_IMPORTS, (name, alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    assert node.module in ALLOWED_RELATIVE, (name, node.module)
                else:
                    assert node.module in ALLOWED_IMPORTS, (name, node.module)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in ("eval", "exec", "compile", "open", "__import__")
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
            n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
        }
        forbidden = {"logging", "print", "Guard", "execute", "confirm", "socket", "urllib"}
        assert not names & forbidden, (name, names & forbidden)


def test_importing_the_new_modules_loads_no_model_runtime() -> None:
    code = (
        "import sys, axiom_router.understand, axiom_router.verdict; "
        "bad = [m for m in ('mlx', 'mlx_lm', 'torch', 'transformers', 'tokenizers', "
        "'safetensors', 'huggingface_hub', 'llguidance', 'xgrammar', 'outlines', "
        "'sentence_transformers') if m in sys.modules]; print(','.join(bad))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == ""


# Existing contracts must stay byte-for-byte (T2 adds modules; it changes none of these).
# SHA-256 of each file at the T1 head 3379e322fbe9935b6481c5d0b7b53c4eb3f3238b, line endings
# normalized to LF so the pin holds on a Windows checkout.
PINNED = {
    "src/axiom_router/__init__.py": (
        "c056d6aba9015ed76eff87f5bb7bb6ce5247967835659c2962b960a0b97a3a97"
    ),
    "src/axiom_router/contract.py": (
        "ad3e4d145f5afcdec5071eb43d6cce97b8c5fe6d83d644a8cf1eb1c10c28b56d"
    ),
    "src/axiom_router/guard.py": (
        "1d4e364b66926c1ee58d772795a92550f4c87605ea05465052359481ea11b220"
    ),
    "src/axiom_router/prompt.py": (
        "9cfbce42f32656d7d3c5990ea123d206ba65bbdd984b4804e8aff16682027c19"
    ),
    "src/axiom_router/rules.py": (
        "cc8c374300a2c8a4b8a939e2deb487eefe1de5113658ceba4775fda804776b3b"
    ),
    "src/axiom_router/schema.py": (
        "d064157e52adb008d61cf4c7e5eddb2856d9b68c3e8e640d0ecb600797ca5106"
    ),
    "src/axiom_router/semantic.py": (
        "4ce4f16c29eddfa350403d83143ae3f60bf728f745c40c5fc2b8471696bb5aac"
    ),
    "src/axiom_studio/ax01/registry.json": (
        "d4deee88eb7a2be86c452514fb8485340d15ddf4160f7bba1a8899da4c97ccbe"
    ),
    "src/axiom_studio/ax01/worker.py": (
        "311b2aa8294e62eb64c8e47062d6f9aab6684fe99b39daa89e7ddca2d36fa412"
    ),
}


#: FINAL-001 Q3 (composed candidate only): two of the files above are changed, on purpose and by
#: other accepted tickets, so their composed content is pinned beside the T1 baseline.
#: ``guard.py`` carries T0 (preview lifetime: ``PreviewIdentity``, ``pending_preview``) and T4
#: (the cancellable ``executor`` and the manual-only operations); ``__init__.py`` re-exports their
#: names. The only hand-written merge line is the union of the two ``__all__`` entries. T2
#: itself still changes none of these files.
COMPOSED = {
    "src/axiom_router/__init__.py": (
        "5f57a8c305235869f8413cc9624e5b8b0f10ec701aaf0c7373293d51cc8c3c32"
    ),
    "src/axiom_router/guard.py": (
        "c6f7110a0781552b95b6aacd3404e6bbec5e3cf2c072776633e053717247a0f5"
    ),
}


@pytest.mark.parametrize("path", sorted(PINNED))
def test_existing_router_contracts_are_unchanged(path) -> None:
    data = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(data).hexdigest() in {PINNED[path], COMPOSED.get(path)}


def test_contract_versions_are_unchanged() -> None:
    from axiom_router import CANDIDATE_VERSION, GUARD_POLICY_VERSION, PROMPT_VERSION
    from axiom_router.rules import RULES_VERSION
    from axiom_router.schema import SCHEMA_VIEW_VERSION

    assert CANDIDATE_VERSION == "axiom.candidate/1"
    assert PROMPT_VERSION == "axiom.prompt/1"
    assert RULES_VERSION == "axiom.rules/0.1"
    assert SCHEMA_VIEW_VERSION == "axiom.schema-view/1"
    assert GUARD_POLICY_VERSION == "axiom.guard-policy/2"
