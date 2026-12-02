"""Deterministic claim verification for Insights facts and templates (INT-001E-0, ticket T7).

A pure, offline regression guard. It checks *claims* (typed statements drawn from a closed predicate vocabulary,
``ASSISTANT_CONTRACTS.md`` section 8, ADR 0018 item 5) and the existing ``axiom.insight/1`` documents against the
trusted Core result they explain. It never calls a model, never trusts a model-proposed claim, never repairs a claim
and never computes a new statistic: every check restates or compares values the Core already produced.

Three verdicts are kept apart:

* ``verified``: the evidence exists, is the right evidence, and an independent re-derivation from the Core result
  agrees with every part of the claim;
* ``rejected``: the claim is malformed, forged, mismatched, contradicted by the Core result, or claims more than the
  analysis licenses;
* ``insufficient``: the claim cannot be evaluated because the evidence it needs is missing, undefined or ambiguous.

Trust boundary. The Core result, its identity, the policy parameters (``small_n``, ``limitations``,
``confirmed_context``) are *trusted* inputs: a malformed one raises ``ValueError`` or ``EvidenceError``. Claims,
documents and everything inside them are *untrusted*: any JSON-compatible value in any position yields a closed
verdict, never an exception and never ``verified`` for something malformed. Input sizes are bounded.

Nothing here changes ``axiom.insight/1``, a template, a fact, a result or a Passport; it is not wired into the
service. See ``docs/evidence/int-001b/T7_CLAIM_VERIFIER.md`` for the contract, the predicate coverage and the limits.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

from . import CATALOGUE_VERSION, INSIGHT_VERSION, LANGUAGES, TEMPLATE_VERSION
from .catalogue import CONTEXT_TAGS, HYPOTHESIS_BY_ID, MAX_CONTEXT_ENTRIES, applicable_hypotheses
from .compose import _truncation_text, insight_hash
from .facts import EvidenceError, build_facts, clean_name
from .texts import LIMITATIONS, headline, render_fact

VERIFIER_VERSION = "axiom.insight.verifier/1"

VERIFIED, REJECTED, INSUFFICIENT = "verified", "rejected", "insufficient"

#: The closed predicate vocabulary of ASSISTANT_CONTRACTS.md section 8 (initial list).
PREDICATES = (
    "association_direction",
    "association_strength_band",
    "group_difference_direction",
    "group_ranking",
    "cluster_sizes",
    "data_quality_issue",
    "undefined_value",
    "interval_includes_zero",
    "effect_size_band",
    "diagnostic_flag",
)
#: Predicates the existing T1 facts can actually support (each has a verifier below).
SUPPORTED_PREDICATES = frozenset(PREDICATES[:7])
#: Predicates deferred because the Core computes no interval, effect size or diagnostic; nothing is invented for them.
DEFERRED_PREDICATES = {
    "interval_includes_zero": "no confidence or credible interval is computed by any of the four operations",
    "effect_size_band": "no standardized effect size is computed (a correlation coefficient is covered by association_strength_band)",
    "diagnostic_flag": "no assumption or model diagnostic is computed",
}

CLAIM_LEVELS = ("descriptive", "inferential", "predictive", "causal")
#: The highest claim level each current operation licenses. All four are descriptive: none computes inference.
ANALYSIS_LEVEL = {
    "inspect": "descriptive",
    "relate": "descriptive",
    "compare": "descriptive",
    "cluster": "descriptive",
    "corr_matrix": "descriptive",  # FINAL-001 Q4: T4's matrix; no predicate of the closed vocabulary is about it
}
HEDGES = ("none", "tentative", "hypothesis")
#: A group or sample with fewer valid values than this needs at least a ``tentative`` hedge. Provisional descriptive
#: caution policy mirroring the catalogue rule ``h.small_groups`` (fewer than 10); it is a convention, not an
#: inferential significance threshold, and is a parameter of the trusted caller.
SMALL_N = 10
#: The imbalance rule the compare template states (largest group more than this many times the smallest).
IMBALANCE_RATIO = 3.0
#: What the fact builder displays of long lists (its own constants, written out here so a change is noticed).
DISPLAY_CLUSTERS = 12
DISPLAY_FEATURES = 8
DISPLAY_MATRIX_PAIRS = 6  # pairs named in one matrix fact (``facts.MAX_MATRIX_PAIRS``)

#: Input bounds for untrusted claims and documents.
MAX_CLAIMS = 256
MAX_ARG_DEPTH = 6
MAX_ARG_ITEMS = 64
MAX_TEXT = 20000
MAX_DOC_LIST = 512

#: Documented rule-of-thumb bands for |coefficient| (``texts.BAND_NOTE``), written out independently of ``facts``.
_BANDS = ((0.1, "negligible"), (0.3, "weak"), (0.5, "moderate"), (0.8, "strong"))
STRENGTH_LABELS = ("negligible", "weak", "moderate", "strong", "very_strong")
DIRECTIONS = ("positive", "negative", "zero")
METHODS = ("pearson", "spearman")
STAT_NAMES = ("mean", "median", "q1", "q3", "iqr", "min", "max", "sample_sd", "sample_variance")

# --- reason codes -------------------------------------------------------------------------------------------------

#: Reasons that mean "cannot be evaluated" (verdict ``insufficient``); every other reason is a rejection.
INSUFFICIENT_REASONS = (
    "evidence_missing",
    "evidence_undefined",
    "result_identity_missing",
    "empty_batch",
    "subject_ambiguous",
    "context_unconfirmed",
)
REJECT_REASONS = (
    "invalid_claim_shape", "duplicate_claim_id", "unsupported_predicate", "predicate_deferred", "invalid_argument",
    "nonfinite_argument", "invalid_claim_level", "claim_level_exceeds_analysis", "causal_claim_not_licensed",
    "invalid_hedge", "result_identity_mismatch", "evidence_unknown", "evidence_mismatch", "evidence_kind_not_allowed",
    "evidence_subject_mismatch", "evidence_inconsistent", "path_unresolved", "operation_mismatch", "column_mismatch",
    "method_mismatch", "group_unknown", "direction_mismatch", "band_mismatch", "ranking_mismatch", "tie_undisclosed",
    "cluster_count_mismatch", "cluster_size_mismatch", "quality_count_mismatch", "issue_absent",
    "undefined_not_present", "undefined_code_mismatch", "limitation_missing", "hedge_insufficient_small_n",
    "contradictory_claims", "version_mismatch", "language_mismatch", "insight_hash_mismatch", "evidence_forged",
    "finding_evidence_invalid", "text_mismatch", "headline_mismatch", "core_finding_missing",
    "limitation_text_mismatch", "hypothesis_invalid", "hypothesis_mislabelled",
    "invalid_batch", "input_too_large", "invalid_document_shape", "limitation_unexpected", "limitation_duplicate",
    "context_mismatch",
)  # fmt: skip
REASONS = INSUFFICIENT_REASONS + REJECT_REASONS
_ORDER = {code: i for i, code in enumerate(REASONS)}

# --- predicate domains --------------------------------------------------------------------------------------------

_CLAIM_KEYS = {"id", "predicate", "args", "result_sha256", "claim_level", "hedge"}
_REF_KEYS = {"id", "kind", "path"}
_ID = re.compile(r"[A-Za-z0-9_.-]{1,32}")
_SHA = re.compile(r"[0-9a-f]{64}")

#: predicate -> (operations it may describe, exact argument keys without ``evidence``, allowed evidence kinds)
_DOMAIN: dict[str, tuple[tuple[str, ...], frozenset[str], frozenset[str]]] = {
    "association_direction": (("relate",), frozenset({"x", "y", "method", "direction"}), frozenset({"relate.direction_strength"})),
    "association_strength_band": (("relate",), frozenset({"x", "y", "method", "strength"}), frozenset({"relate.direction_strength"})),
    "group_difference_direction": (("compare",), frozenset({"group_by", "measure", "higher", "lower"}), frozenset({"compare.extremes", "compare.group"})),
    "group_ranking": (("compare",), frozenset({"group_by", "measure", "rank", "keys"}), frozenset({"compare.extremes", "compare.group"})),
    "cluster_sizes": (("cluster",), frozenset({"k", "sizes", "complete"}), frozenset({"cluster.sizes", "cluster.overview", "cluster.centroid"})),
    "data_quality_issue": (("relate", "inspect", "compare", "cluster"), frozenset({"issue", "subject", "count"}), frozenset({"relate.exclusion", "cluster.overview", "inspect.missing", "inspect.numeric", "inspect.text", "compare.scope", "compare.balance"})),
    "undefined_value": (("relate", "inspect", "compare"), frozenset({"subject", "statistic", "code"}), frozenset({"relate.association", "inspect.numeric", "compare.group"})),
}  # fmt: skip
#: The limitation id a rendering must carry next to a claim of this predicate (checked when limitations are supplied).
_REQUIRED_LIMITATION = {
    "association_direction": "l.relate_causal",
    "association_strength_band": "l.relate_causal",
    "group_difference_direction": "l.compare_desc",
    "group_ranking": "l.compare_desc",
    "cluster_sizes": "l.cluster_desc",
}
#: data_quality_issue: issue -> (operations, evidence kinds)
_ISSUES = {
    "rows_excluded": (("relate", "cluster"), frozenset({"relate.exclusion", "cluster.overview"})),
    "missing_values": (
        ("inspect",),
        frozenset({"inspect.missing", "inspect.numeric", "inspect.text"}),
    ),
    "missing_group_key": (("compare",), frozenset({"compare.scope"})),
    "group_size_imbalance": (("compare",), frozenset({"compare.balance"})),
}
_SMALL_N_CAVEATS = (
    "l.compare_n",
    "l.relate_n",
)  # limitation ids that count as a small-n caveat carried by a rendering

#: The wording of the dynamic ``l.undefined`` limitation (``compose.py`` builds it inline; pinned by a test).
UNDEFINED_LIMITATION = {
    "en": "A value the Core marked undefined stays undefined here; nothing was estimated in its place.",
    "tr": "Core'un tanımsız işaretlediği bir değer burada da tanımsız kalır; yerine tahmin yapılmadı.",
}
#: The wording of the dynamic ``l.relate_n`` limitation (template /3; ``texts.py`` holds the producer's copy, pinned by a test).
RELATE_N_LIMITATION = {
    "en": "Fewer than 10 rows were valid for this correlation, so the coefficient is unstable. Read its sign and size as a description of this small sample only, and check it with more data.",
    "tr": "Bu korelasyon için 10'dan az geçerli satır vardı; bu nedenle katsayı kararsızdır. İşaretini ve büyüklüğünü yalnızca bu küçük örneğin bir betimlemesi olarak okuyun ve daha fazla veriyle sınayın.",
}
#: Exact top-level and identity keys of an ``axiom.insight/1`` document, and the parts this verifier does not examine.
DOC_KEYS = frozenset({
    "version", "language", "operation", "source", "fallback", "headline", "findings", "hypotheses",
    "limitations", "next", "notices", "evidence", "context", "truncated", "identity", "model",
})  # fmt: skip
IDENTITY_KEYS = frozenset(
    {"result_sha256", "template_version", "catalogue_version", "insight_sha256"}
)
UNCHECKED_PARTS = ("source", "fallback", "next", "notices", "model")


# --- small helpers ------------------------------------------------------------------------------------------------


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_str(value: Any) -> bool:
    return isinstance(value, str)


def _canon(value: Any) -> str | None:
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        return None


def band(coefficient: float) -> str:
    """The documented rule-of-thumb band of a correlation coefficient (lower bounds inclusive)."""
    a = abs(coefficient)
    for limit, label in _BANDS:
        if a < limit:
            return label
    return "very_strong"


def sign(coefficient: float) -> str:
    return "positive" if coefficient > 0 else "negative" if coefficient < 0 else "zero"


def _bounded(value: Any, depth: int = 0) -> str | None:
    """A reason when an untrusted value is not bounded JSON data, else ``None``.

    ``nonfinite_argument`` for NaN or infinity, ``invalid_argument`` for any float (no argument is a float) or a
    non-JSON type, ``input_too_large`` beyond the depth, item and text bounds.
    """
    if depth > MAX_ARG_DEPTH:
        return "input_too_large"
    if value is None or isinstance(value, (bool, int)):
        return None
    if isinstance(value, float):
        return "nonfinite_argument" if not math.isfinite(value) else "invalid_argument"
    if isinstance(value, str):
        return "input_too_large" if len(value) > MAX_TEXT else None
    if isinstance(value, list):
        items: list[Any] = value
    elif isinstance(value, dict):
        if not all(isinstance(k, str) for k in value):
            return "invalid_argument"
        items = list(value.values())
    else:
        return "invalid_argument"
    if len(items) > MAX_ARG_ITEMS:
        return "input_too_large"
    for item in items:
        found = _bounded(item, depth + 1)
        if found:
            return found
    return None


def _positive_int(value: Any, name: str) -> int:
    if not _is_int(value) or value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return int(value)


def _dupes(names: list[str]) -> set[str]:
    seen: set[str] = set()
    out: set[str] = set()
    for n in names:
        (out if n in seen else seen).add(n)
    return out


class _Context:
    """The trusted view of one Core result: its operation, result, facts, identity and display-name collisions."""

    def __init__(self, core: dict[str, Any], result_sha256: str, small_n: int) -> None:
        if not isinstance(result_sha256, str) or not _SHA.fullmatch(result_sha256):
            raise ValueError("result_sha256 must be a lowercase 64-hex digest")
        self.small_n = _positive_int(small_n, "small_n")
        try:
            self.op: str = core["operation"]
            self.res: dict[str, Any] = core["result"]
        except (KeyError, TypeError) as exc:
            raise EvidenceError("not a Core result") from exc
        self.core = core
        self.sha = result_sha256
        facts, self.truncated, _ = build_facts(
            core
        )  # EvidenceError propagates: the Core result is trusted input
        self.facts = {f["id"]: f for f in facts}
        self.fact_list = facts
        # Display names are not identities: ``clean_name`` removes control characters and truncates, so two raw
        # names can render identically. Subjects named by such a clean name cannot be resolved and fail closed.
        self.dup_groups = _dupes([clean_name(g.get("key")) for g in self.res.get("groups", [])]) if self.op == "compare" else set()  # fmt: skip
        if self.op == "inspect":
            self.dup_columns = _dupes(
                [clean_name(c.get("name")) for c in self.res.get("columns", [])]
            )
        elif self.op == "corr_matrix":  # the matrix names its columns as plain strings
            self.dup_columns = _dupes([clean_name(c) for c in self.res.get("columns", [])])
        else:
            self.dup_columns = set()
        self.relate_dup = self.op == "relate" and clean_name(self.res.get("x")) == clean_name(
            self.res.get("y")
        )


# --- evidence references and restatement --------------------------------------------------------------------------


def _check_refs(
    args: dict[str, Any], allowed: frozenset[str], ctx: _Context
) -> tuple[list[str], list[dict[str, Any]]]:
    """Typed evidence references: present, known, exactly the trusted id/kind/path, and of an allowed kind."""
    reasons: list[str] = []
    refs = args.get("evidence")
    if not isinstance(refs, list):
        return ["invalid_argument"], []
    if not refs:
        return ["evidence_missing"], []
    found: list[dict[str, Any]] = []
    for ref in refs:
        if (
            not isinstance(ref, dict)
            or set(ref) != _REF_KEYS
            or not all(isinstance(v, str) for v in ref.values())
        ):
            reasons.append("invalid_argument")
            continue
        fact = ctx.facts.get(ref["id"])
        if fact is None:
            reasons.append("evidence_unknown")
            continue
        if ref["kind"] != fact["kind"] or ref["path"] != fact["path"]:
            reasons.append("evidence_mismatch")
            continue
        if fact["kind"] not in allowed:
            reasons.append("evidence_kind_not_allowed")
            continue
        found.append(fact)
    return reasons, found


def _resolve(core: dict[str, Any], path: str) -> Any:
    node: Any = core
    for seg in path.split("."):
        m = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)(?:\[(\d+)\])?", seg)
        if not m:
            raise KeyError(path)
        node = node[m.group(1)]
        if m.group(2) is not None:
            node = node[int(m.group(2))]
    return node


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        fa, fb = _finite(a), _finite(b)
        return (
            fa is not None and fb is not None and math.isclose(fa, fb, rel_tol=1e-12, abs_tol=0.0)
        )
    return bool(a == b)


def _eq(a: Any, b: Any) -> bool:
    """Equal numbers (relative tolerance 1e-12), or both absent, or equal non-numbers."""
    if a is None or b is None:
        return a is None and b is None
    return _same(a, b)


def _group_rows(res: dict[str, Any]) -> list[tuple[str, float | None, int | None]]:
    """``(display name, finite mean or None, valid count or None)`` for every raw group, in result order."""
    rows = []
    for g in res.get("groups", []):
        n = g.get("n_valid")
        rows.append(
            (
                clean_name(g.get("key")),
                _finite((g.get("stats") or {}).get("mean")),
                n if _is_int(n) else None,
            )
        )
    return rows


def _fact_node(ctx: _Context, fact: dict[str, Any]) -> dict[str, Any]:
    """The column or group a fact's typed path points at (``.stats`` stripped)."""
    path = fact["path"]
    node = _resolve(ctx.core, path[: -len(".stats")] if path.endswith(".stats") else path)
    if not isinstance(node, dict):
        raise KeyError(path)
    return node


def _restate(fact: dict[str, Any], ctx: _Context) -> list[str]:
    """Re-read the Core value behind a fact and compare it with the values the fact stores.

    Every one of the sixteen fact kinds is covered. Where the path names a single place it is resolved (a dangling
    path is ``path_unresolved``); the others are re-read by kind. Extremes are re-derived from the scope the fact
    builder displays (all groups; the first ``DISPLAY_CLUSTERS`` clusters). Display-only bookkeeping that depends on
    the builder's own truncation constants (``n_shown``, ``truncated_input``) is only bounds-checked, and the
    ``imbalanced`` flag is recomputed with the verifier's own rule. Returns reason codes (empty when consistent).
    """
    kind, v, res = fact["kind"], fact["values"], ctx.res
    try:
        checks: list[bool] = []
        if kind in ("relate.association", "relate.direction_strength", "relate.exclusion"):
            _resolve(ctx.core, fact["path"])
            coef = _finite(res["coefficient"])
            checks += [v["x"] == clean_name(res["x"]), v["y"] == clean_name(res["y"])]
            if kind != "relate.exclusion":
                checks += [v["method"] == res["method"], _eq(v["coefficient"], coef)]
            if kind == "relate.direction_strength":
                checks.append(
                    coef is not None and v["sign"] == sign(coef) and v["strength"] == band(coef)
                )
            if kind == "relate.association":
                und = res.get("undefined")
                checks += [
                    v["n_used"] == res.get("n_used"),
                    v["n_total"] == res.get("n_rows_total"),
                    v["n_excluded"] == res.get("n_excluded"),
                    v["undefined"] == (und.get("code") if isinstance(und, dict) else None),
                ]
            if kind == "relate.exclusion":
                checks += [
                    v["n_excluded"] == res.get("n_excluded"),
                    v["x_only"] == res.get("excluded_missing_x_only"),
                    v["y_only"] == res.get("excluded_missing_y_only"),
                    v["both"] == res.get("excluded_missing_both"),
                ]
        elif kind == "inspect.scope":
            cols = _resolve(ctx.core, fact["path"])
            checks = [
                v["n_columns"] == len(cols),
                v["n_rows"] == res.get("n_rows", ctx.core["inputs"]["n_rows"]),
                0 < v["n_shown"] <= len(cols),
            ]
        elif kind in ("inspect.numeric", "inspect.asymmetry", "inspect.text"):
            col = _fact_node(ctx, fact)
            st = col.get("stats", {})
            checks = [v["name"] == clean_name(col["name"])]
            if kind != "inspect.asymmetry":
                checks += [v["n_valid"] == col["n_valid"], v["n_missing"] == col["n_missing"], v["n_total"] == col["n_total"]]  # fmt: skip
            if kind == "inspect.numeric":
                checks += [_eq(v[k], _finite(st.get(k))) for k in ("mean", "median", "q1", "q3", "iqr", "min", "max", "sample_sd")]  # fmt: skip
                checks.append(v["undefined"] == sorted(col.get("undefined", {})))
            if kind == "inspect.asymmetry":
                mean, median, iqr = (_finite(st.get(k)) for k in ("mean", "median", "iqr"))
                if mean is None or median is None or iqr is None or iqr <= 0:
                    checks.append(False)
                else:
                    diff = mean - median
                    checks += [
                        _same(v["mean"], mean), _same(v["median"], median), _same(v["iqr"], iqr),
                        _same(v["difference"], diff), _same(v["ratio_to_iqr"], abs(diff) / iqr),
                        v["direction"] == ("above" if diff > 0 else "below" if diff < 0 else "equal"),
                    ]  # fmt: skip
        elif kind == "inspect.missing":
            missing = [(clean_name(c["name"]), c["n_missing"]) for c in res["columns"] if (c.get("n_missing") or 0) > 0]  # fmt: skip
            shown = [(c["name"], c["n_missing"]) for c in v["columns"]]
            checks = [len(shown) > 0, shown == missing[: len(shown)]]
        elif kind == "compare.scope":
            _resolve(ctx.core, fact["path"])
            checks = [
                v["n_groups"] == res.get("n_groups"),
                v["n_rows"] == res.get("n_rows_total"),
                v["n_missing_key"] == res.get("n_missing_group_key"),
                v["measure"] == clean_name(res["measure"]),
                v["group_by"] == clean_name(res["group_by"]),
                0 < v["n_shown"] <= v["n_groups"],
            ]
        elif kind == "compare.group":
            g = _fact_node(ctx, fact)
            checks = [
                v["key"] == clean_name(g["key"]), v["n_valid"] == g["n_valid"], v["n_missing"] == g["n_missing"],
                v["n_total"] == g["n_total"], v["undefined"] == sorted(g.get("undefined", {})),
            ]  # fmt: skip
            checks += [
                _eq(v[k], _finite(g["stats"].get(k)))
                for k in ("mean", "median", "sample_sd", "min", "max")
            ]
        elif kind == "compare.extremes":
            named = [v["hi_key"], v["lo_key"], *v["hi_also"], *v["lo_also"]]
            if set(named) & ctx.dup_groups:
                return ["subject_ambiguous"]
            rows = [r for r in _group_rows(res) if r[1] is not None]
            by_name = {n: m for n, m, _ in rows}
            hm, lm = by_name.get(v["hi_key"]), by_name.get(v["lo_key"])
            if len(rows) < 2 or hm is None or lm is None:
                checks = [False]
            else:
                top, bottom = max(m for _, m, _ in rows), min(m for _, m, _ in rows)
                ratio = hm / lm if lm > 0 and hm > 0 else None
                checks = [
                    v["measure"] == clean_name(res["measure"]),
                    _same(hm, top), _same(lm, bottom),  # the named groups are the extremes of all groups
                    _same(v["hi_mean"], hm), _same(v["lo_mean"], lm), _same(v["difference"], hm - lm),
                    _eq(v["ratio"], ratio),
                    # every other group tied with an extreme is named, in result order, and nothing else
                    v["hi_also"] == [n for n, m, _ in rows if m == top and n != v["hi_key"]],
                    v["lo_also"] == [n for n, m, _ in rows if m == bottom and n != v["lo_key"]],
                ]  # fmt: skip
        elif kind == "compare.balance":
            rows_all = _group_rows(res)
            counts = [n for _, _, n in rows_all if n is not None]
            lo_n, hi_n = min(counts), max(counts)
            imbalanced = lo_n == 0 or hi_n / lo_n > IMBALANCE_RATIO
            checks = [
                len(counts) >= 2, v["n_max"] == hi_n, v["n_min"] == lo_n, v["imbalanced"] is imbalanced,
                v["ratio_rule"] == IMBALANCE_RATIO,
                any(n == v["key_max"] and c == hi_n for n, _, c in rows_all),
                any(n == v["key_min"] and c == lo_n for n, _, c in rows_all),
            ]  # fmt: skip
        elif kind == "cluster.overview":
            _resolve(ctx.core, fact["path"])
            checks = [
                v["k"] == res.get("k"), v["n_eligible"] == res.get("n_eligible"), v["n_total"] == res.get("n_rows_total"),
                v["n_excluded"] == res.get("n_excluded"), v["seed"] == res.get("solver", {}).get("seed"),
                v["n_init"] == res.get("solver", {}).get("n_init"), v["scaling"] == res.get("scaler", {}).get("kind"),
                v["features"] == [clean_name(f) for f in res.get("features", [])][:DISPLAY_FEATURES],
                _eq(v["inertia"], _finite(res.get("inertia_standardized"))),
            ]  # fmt: skip
        elif kind == "cluster.sizes":
            core_sizes = {c["id"]: c["size"] for c in res["clusters"]}
            n_eligible = res.get("n_eligible") or 0
            ids = [c["id"] for c in v["clusters"]]
            checks = [len(set(ids)) == len(ids), len(ids) > 0]
            checks += [core_sizes.get(c["id"]) == c["size"] for c in v["clusters"]]
            checks += [
                _eq(c["share"], c["size"] / n_eligible if n_eligible else None)
                for c in v["clusters"]
            ]
        elif kind == "cluster.centroid":
            c = _resolve(ctx.core, fact["path"])
            feats = res["features"][:DISPLAY_FEATURES]
            n_eligible = res.get("n_eligible") or 0
            checks = [
                v["id"] == c["id"], v["size"] == c["size"], v["features"] == [clean_name(f) for f in feats],
                _eq(v["share"], c["size"] / n_eligible if n_eligible else None),
                set(v["means"]) == {clean_name(f) for f in feats},
                len(v["standardized"]) == len(c["centroid_standardized"][:DISPLAY_FEATURES]),
            ]  # fmt: skip
            checks += [
                _eq(a, _finite(b))
                for a, b in zip(v["standardized"], c["centroid_standardized"], strict=False)
            ]
            checks += [_eq(v["means"].get(clean_name(f)), _finite((c["original_units"].get(f) or {}).get("mean"))) for f in feats]  # fmt: skip
        elif kind == "cluster.extremes":
            raws = [f for f in res["features"][:DISPLAY_FEATURES] if clean_name(f) == v["feature"]]
            if len(raws) > 1:
                return ["subject_ambiguous"]
            shown = res["clusters"][:DISPLAY_CLUSTERS]
            scope_ok = [v["n_shown"] == len(shown), v["n_total"] == len(res["clusters"])]
            means = {c["id"]: _finite((c["original_units"].get(raws[0]) or {}).get("mean")) for c in shown} if raws else {}  # fmt: skip
            defined = {i: m for i, m in means.items() if m is not None}
            if len(defined) < 2:
                checks = [False]
            else:
                top, bottom = max(defined.values()), min(defined.values())
                checks = [
                    v["hi_id"] in defined, v["lo_id"] in defined,
                    _same(v["hi_mean"], top), _same(v["lo_mean"], bottom),  # the extremes of the displayed clusters
                    _same(defined.get(v["hi_id"]), top), _same(defined.get(v["lo_id"]), bottom),
                    # every other displayed cluster tied with an extreme is named, in order, and the scope is stated
                    v["hi_also"] == [i for i, m in defined.items() if m == top and i != v["hi_id"]],
                    v["lo_also"] == [i for i, m in defined.items() if m == bottom and i != v["lo_id"]],
                    *scope_ok,
                ]  # fmt: skip
        elif kind.startswith("corr_matrix."):
            if ctx.dup_columns:
                return ["subject_ambiguous"]
            checks = _matrix_checks(kind, fact, ctx)
        else:
            return ["path_unresolved"]  # a kind this verifier does not know cannot be restated
    except (KeyError, IndexError):
        return ["path_unresolved"]
    except (TypeError, ValueError, AttributeError, StopIteration, ZeroDivisionError):
        return [
            "evidence_inconsistent"
        ]  # a stored value of the wrong type or shape cannot match the Core result
    return [] if all(checks) else ["evidence_inconsistent"]


def _matrix_checks(kind: str, fact: dict[str, Any], ctx: _Context) -> list[bool]:
    """Re-derive one correlation-matrix fact (T4's ``corr_matrix``) from the Core result. Written independently of
    ``facts._corr_matrix``: own pair enumeration, own strongest-pair rule with ties, own band table."""
    v, res = fact["values"], ctx.res
    names = [clean_name(c) for c in res["columns"]]
    coef, n_mat, und = res["coefficients"], res["n"], res["undefined"]
    p = len(names)
    off = [(i, j) for i in range(p) for j in range(i + 1, p)]
    defined = [(i, j) for i, j in off if _finite(coef[i][j]) is not None]
    undefined = [(i, j) for i, j in off if coef[i][j] is None]
    if kind == "corr_matrix.scope":
        lw = res.get("listwise")
        ns = [n_mat[i][j] for i, j in off]
        return [
            fact["path"] == "result.coefficients", v["method"] == res["method"], v["missing"] == res["missing"],
            v["n_columns"] == p, v["n_pairs"] == len(off), v["n_defined"] == len(defined),
            v["n_undefined"] == len(undefined), v["n_total"] == res.get("n_rows_total"),
            v["n_used"] == (lw["n_used"] if lw else None), v["n_excluded"] == (lw["n_excluded"] if lw else None),
            v["n_min"] == (min(ns) if ns else None), v["n_max"] == (max(ns) if ns else None),
        ]  # fmt: skip
    if kind in ("corr_matrix.strongest_positive", "corr_matrix.strongest_negative"):
        sg = 1 if kind.endswith("positive") else -1
        side = [(coef[i][j], i, j) for i, j in defined if sg * coef[i][j] > 0]
        if not side:
            return [False]  # no such pair exists, so no such fact may
        best = max(sg * c for c, _, _ in side) * sg
        tied = [(i, j) for c, i, j in side if c == best]
        i0, j0 = tied[0]
        listed = [
            {"x": names[i], "y": names[j], "n": n_mat[i][j]} for i, j in tied[:DISPLAY_MATRIX_PAIRS]
        ]
        return [
            fact["path"] == f"result.coefficients[{i0}][{j0}]", _same(v["coefficient"], best),
            v["strength"] == band(best), v["method"] == res["method"], v["pairs"] == listed,
            v["n_tied"] == len(tied),
        ]  # fmt: skip
    if kind == "corr_matrix.undefined":
        if not undefined:
            return [False]
        listed = [
            {"x": names[i], "y": names[j], "n": n_mat[i][j], "code": und[i][j]["code"]}
            for i, j in undefined[:DISPLAY_MATRIX_PAIRS]
        ]
        return [
            fact["path"] == "result.undefined",
            v["n_undefined"] == len(undefined),
            v["pairs"] == listed,
        ]
    if kind == "corr_matrix.not_psd":
        psd = res.get("psd_diagnostic") or {}
        return [
            fact["path"] == "result.psd_diagnostic",
            psd.get("classification") == "negative_eigenvalue_beyond_tolerance",
            _eq(v["min_eigenvalue"], _finite(psd.get("min_eigenvalue"))),
            _eq(v["tolerance"], _finite(psd.get("tolerance"))),
        ]  # fmt: skip
    return [False]  # a matrix fact kind this verifier does not know


# --- static argument domains (no Core access) ---------------------------------------------------------------------


def _static_args(predicate: str, args: dict[str, Any]) -> bool:
    """Exact keys, types and closed domains of the arguments. Everything after this may assume well-typed arguments."""
    keys = _DOMAIN[predicate][1] | {"evidence"}
    if predicate == "data_quality_issue":
        issue = args.get("issue")
        if not _is_str(issue) or issue not in _ISSUES:
            return False
        keys = keys | ({"n_max"} if issue == "group_size_imbalance" else set())
    if set(args) != keys:
        return False
    if predicate in ("association_direction", "association_strength_band"):
        key = "direction" if predicate == "association_direction" else "strength"
        domain = DIRECTIONS if key == "direction" else STRENGTH_LABELS
        return (
            _is_str(args["x"]) and _is_str(args["y"]) and _is_str(args["method"]) and args["method"] in METHODS
            and _is_str(args[key]) and args[key] in domain
        )  # fmt: skip
    if predicate in ("group_difference_direction", "group_ranking"):
        if not (_is_str(args["group_by"]) and _is_str(args["measure"])):
            return False
        if predicate == "group_difference_direction":
            return (
                _is_str(args["higher"])
                and _is_str(args["lower"])
                and args["higher"] != args["lower"]
            )
        keys_arg = args["keys"]
        return (
            _is_str(args["rank"]) and args["rank"] in ("highest", "lowest") and isinstance(keys_arg, list)
            and 0 < len(keys_arg) and all(_is_str(k) for k in keys_arg) and len(set(keys_arg)) == len(keys_arg)
        )  # fmt: skip
    if predicate == "cluster_sizes":
        listed = args["sizes"]
        return (
            _is_int(args["k"]) and args["k"] >= 1 and isinstance(args["complete"], bool)
            and isinstance(listed, list) and len(listed) > 0
            and all(isinstance(s, dict) and set(s) == {"id", "size"} and _is_int(s["id"]) and _is_int(s["size"]) and s["size"] >= 0 for s in listed)  # fmt: skip
            and len({s["id"] for s in listed}) == len(listed)
        )  # fmt: skip
    if predicate == "data_quality_issue":
        issue = args["issue"]
        if not _is_int(args["count"]) or args["count"] < 0:
            return False
        if issue == "missing_values":
            return _is_str(args["subject"])
        if args["subject"] is not None:
            return False
        return issue != "group_size_imbalance" or (_is_int(args["n_max"]) and args["n_max"] >= 0)
    # undefined_value
    return (args["subject"] is None or _is_str(args["subject"])) and _is_str(args["statistic"]) and (args["code"] is None or _is_str(args["code"]))  # fmt: skip


# --- predicate verifiers: each returns (reasons, n_for_hedge) ------------------------------------------------------


def _assoc(
    args: dict[str, Any], facts: list[dict[str, Any]], ctx: _Context, key: str
) -> tuple[list[str], int | None]:
    res = ctx.res
    if ctx.relate_dup:
        return ["subject_ambiguous"], None
    reasons: list[str] = []
    if args["method"] != res.get("method"):
        reasons.append("method_mismatch")
    if (args["x"], args["y"]) != (clean_name(res["x"]), clean_name(res["y"])):
        reasons.append("column_mismatch")
    if any(f["values"].get("x") != args["x"] or f["values"].get("y") != args["y"] for f in facts):
        reasons.append("evidence_subject_mismatch")
    coef = _finite(res.get("coefficient"))
    if coef is None:
        reasons.append(
            "evidence_undefined"
            if isinstance(res.get("undefined"), dict)
            else "evidence_inconsistent"
        )
        return reasons, None
    if abs(coef) > 1.0000001:
        return [*reasons, "evidence_inconsistent"], None
    if key == "direction":
        if args[key] != sign(coef):
            reasons.append("direction_mismatch")
        if any(f["values"].get("sign") != sign(coef) for f in facts):
            reasons.append("evidence_inconsistent")
    else:
        if args[key] != band(coef):
            reasons.append("band_mismatch")
        if any(f["values"].get("strength") != band(coef) for f in facts):
            reasons.append("evidence_inconsistent")
    n_used = res.get("n_used")
    return reasons, n_used if _is_int(n_used) else None


def _covered_keys(facts: list[dict[str, Any]]) -> set[str]:
    covered: set[str] = set()
    for f in facts:
        v = f["values"]
        if f["kind"] == "compare.extremes":
            covered |= {
                v["hi_key"],
                v["lo_key"],
                *v["hi_also"],
                *v["lo_also"],
            }  # the named ties are cited too
        else:
            covered.add(v["key"])
    return covered


def _scope(args: dict[str, Any], res: dict[str, Any]) -> list[str]:
    if (args["group_by"], args["measure"]) != (
        clean_name(res["group_by"]),
        clean_name(res["measure"]),
    ):
        return ["column_mismatch"]
    return []


def _difference(
    args: dict[str, Any], facts: list[dict[str, Any]], ctx: _Context
) -> tuple[list[str], int | None]:
    reasons = _scope(args, ctx.res)
    hi, lo = args["higher"], args["lower"]
    if {hi, lo} & ctx.dup_groups:
        return [*reasons, "subject_ambiguous"], None
    rows = _group_rows(ctx.res)
    if hi not in {r[0] for r in rows} or lo not in {r[0] for r in rows}:
        return [*reasons, "group_unknown"], None
    by_name = {n: (m, c) for n, m, c in rows if m is not None and c is not None}
    if hi not in by_name or lo not in by_name:
        return [*reasons, "evidence_undefined"], None
    if not {hi, lo} <= _covered_keys(facts):
        reasons.append("evidence_subject_mismatch")
    if by_name[hi][0] < by_name[lo][0]:
        reasons.append("ranking_mismatch")
    elif by_name[hi][0] == by_name[lo][0]:
        reasons.append("tie_undisclosed")
    return reasons, min(by_name[hi][1], by_name[lo][1])


def _ranking(
    args: dict[str, Any], facts: list[dict[str, Any]], ctx: _Context
) -> tuple[list[str], int | None]:
    reasons = _scope(args, ctx.res)
    rank, keys = args["rank"], args["keys"]
    if set(keys) & ctx.dup_groups:
        return [*reasons, "subject_ambiguous"], None
    rows = _group_rows(ctx.res)
    if not set(keys) <= {r[0] for r in rows}:
        return [*reasons, "group_unknown"], None
    defined = [(n, m, c) for n, m, c in rows if m is not None and c is not None]
    if len(defined) < 2 or not set(keys) <= {n for n, _, _ in defined}:
        return [*reasons, "evidence_undefined"], None
    extreme = (max if rank == "highest" else min)(m for _, m, _ in defined)
    tied = {n for n, m, _ in defined if m == extreme}
    if tied & ctx.dup_groups and set(keys) & tied:
        return [
            *reasons,
            "subject_ambiguous",
        ], None  # a claim that names none of the tied groups is simply wrong
    if not set(keys) <= _covered_keys(facts):
        reasons.append("evidence_subject_mismatch")
    if set(keys) == tied:
        pass
    elif set(keys) < tied:
        reasons.append("tie_undisclosed")
    else:
        reasons.append("ranking_mismatch")
    return reasons, min(c for _, _, c in defined)


def _clusters(
    args: dict[str, Any], facts: list[dict[str, Any]], ctx: _Context
) -> tuple[list[str], int | None]:
    res = ctx.res
    k, sizes = args["k"], args["sizes"]
    core = {c.get("id"): c.get("size") for c in res.get("clusters", [])}
    n_eligible = res.get("n_eligible")
    if (
        res.get("k") != len(core)
        or not all(_is_int(s) for s in core.values())
        or sum(core.values()) != n_eligible
    ):
        return ["evidence_inconsistent"], None
    reasons: list[str] = []
    if k != res["k"]:
        reasons.append("cluster_count_mismatch")
    if any(core.get(s["id"]) != s["size"] for s in sizes):
        reasons.append("cluster_size_mismatch")
    if args["complete"] != ({s["id"] for s in sizes} == set(core)):
        reasons.append(
            "cluster_count_mismatch"
        )  # complete says every cluster is listed, or that a subset is
    # evidence binding: k from a cited overview, each (id, size) from a cited sizes or centroid fact
    supported: set[tuple[Any, Any]] = set()
    for f in facts:
        v = f["values"]
        if f["kind"] == "cluster.sizes":
            supported |= {(c["id"], c["size"]) for c in v["clusters"]}
        elif f["kind"] == "cluster.centroid":
            supported.add((v["id"], v["size"]))
    overview_ok = any(f["kind"] == "cluster.overview" and f["values"]["k"] == k for f in facts)
    if not overview_ok or not all((s["id"], s["size"]) in supported for s in sizes):
        reasons.append("evidence_subject_mismatch")
    return reasons, None


def _binds_quality(args: dict[str, Any], facts: list[dict[str, Any]]) -> bool:
    """Every cited fact states exactly this issue, subject and count."""
    issue, subject, count = args["issue"], args["subject"], args["count"]
    for f in facts:
        v = f["values"]
        if issue == "rows_excluded":
            ok = v.get("n_excluded") == count
        elif issue == "missing_values":
            if f["kind"] == "inspect.missing":
                ok = any(c["name"] == subject and c["n_missing"] == count for c in v["columns"])
            else:
                ok = v.get("name") == subject and v.get("n_missing") == count
        elif issue == "missing_group_key":
            ok = v.get("n_missing_key") == count
        else:
            ok = v.get("n_min") == count and v.get("n_max") == args["n_max"]
        if not ok:
            return False
    return True


def _quality(
    args: dict[str, Any], facts: list[dict[str, Any]], ctx: _Context
) -> tuple[list[str], int | None]:
    res, issue = ctx.res, args["issue"]
    if any(f["kind"] not in _ISSUES[issue][1] for f in facts):
        return ["evidence_kind_not_allowed"], None
    count, subject = args["count"], args["subject"]
    bound = [] if _binds_quality(args, facts) else ["evidence_subject_mismatch"]
    if issue == "rows_excluded":
        n_ex = res.get("n_excluded")
        if ctx.op == "relate":
            parts = [res.get("excluded_missing_x_only"), res.get("excluded_missing_y_only"), res.get("excluded_missing_both")]  # fmt: skip
            consistent = all(_is_int(p) for p in parts) and sum(parts) == n_ex and res.get("n_used", -1) + (n_ex or 0) == res.get("n_rows_total")  # fmt: skip
        else:
            consistent = _is_int(n_ex) and res.get("n_eligible", -1) + n_ex == res.get(
                "n_rows_total"
            )
        if not consistent:
            return ["evidence_inconsistent"], None
        return [
            *bound,
            *(
                ["quality_count_mismatch"]
                if count != n_ex
                else ["issue_absent"]
                if n_ex == 0
                else []
            ),
        ], None
    if issue == "missing_values":
        if subject in ctx.dup_columns:
            return ["subject_ambiguous"], None
        col = next(
            (c for c in res.get("columns", []) if clean_name(c.get("name")) == subject), None
        )
        if col is None:
            return ["column_mismatch"], None
        if col["n_valid"] + col["n_missing"] != col["n_total"]:
            return ["evidence_inconsistent"], None
        reasons = list(bound)
        if count != col["n_missing"]:
            reasons.append("quality_count_mismatch")
        elif count == 0:
            reasons.append("issue_absent")
        return reasons, None
    if issue == "missing_group_key":
        n_miss = res.get("n_missing_group_key")
        if not _is_int(n_miss):
            return ["evidence_inconsistent"], None
        return [
            *bound,
            *(
                ["quality_count_mismatch"]
                if count != n_miss
                else ["issue_absent"]
                if n_miss == 0
                else []
            ),
        ], None
    # group_size_imbalance: count is the smallest group, n_max the largest (valid values)
    sizes = [g.get("n_valid") for g in res.get("groups", [])]
    if len(sizes) < 2 or not all(_is_int(s) for s in sizes):
        return ["evidence_inconsistent"], None
    lo, hi = min(sizes), max(sizes)
    if (count, args["n_max"]) != (lo, hi):
        return [*bound, "quality_count_mismatch"], None
    return [*bound, *([] if lo == 0 or hi / lo > IMBALANCE_RATIO else ["issue_absent"])], None


def _undefined(
    args: dict[str, Any], facts: list[dict[str, Any]], ctx: _Context
) -> tuple[list[str], int | None]:
    res, subject, stat, code = ctx.res, args["subject"], args["statistic"], args["code"]
    if ctx.op == "relate":
        if stat != "coefficient" or subject is not None:
            return ["invalid_argument"], None
        bound = [] if all(f["values"].get("coefficient") is None and f["values"].get("undefined") is not None and code in (None, f["values"]["undefined"]) for f in facts) else ["evidence_subject_mismatch"]  # fmt: skip
        und = res.get("undefined")
        if not isinstance(und, dict) or _finite(res.get("coefficient")) is not None:
            return [*bound, "undefined_not_present"], None
        return [
            *bound,
            *([] if code in (None, und.get("code")) else ["undefined_code_mismatch"]),
        ], None
    if stat not in STAT_NAMES or subject is None:
        return ["invalid_argument"], None
    if subject in (ctx.dup_columns if ctx.op == "inspect" else ctx.dup_groups):
        return ["subject_ambiguous"], None
    nodes = res.get("columns" if ctx.op == "inspect" else "groups", [])
    name_key = "name" if ctx.op == "inspect" else "key"
    node = next((n for n in nodes if clean_name(n.get(name_key)) == subject), None)
    if node is None:
        return ["column_mismatch" if ctx.op == "inspect" else "group_unknown"], None
    # the cited facts must be the facts of this very column or group (by stored name and by typed path)
    bound: list[str] = []
    for f in facts:
        try:
            at_path = clean_name(_fact_node(ctx, f).get(name_key))
        except (KeyError, IndexError, TypeError):
            at_path = None
        v = f["values"]
        if at_path != subject or v.get("name" if ctx.op == "inspect" else "key") != subject or stat not in v.get("undefined", []):  # fmt: skip
            bound = ["evidence_subject_mismatch"]
    und = node.get("undefined") or {}
    if stat not in und or _finite((node.get("stats") or {}).get(stat)) is not None:
        return [*bound, "undefined_not_present"], None
    return [*bound, *([] if code in (None, und[stat]) else ["undefined_code_mismatch"])], None


def _decisive(predicate: str, args: dict[str, Any]) -> tuple[Any, Any] | None:
    """``(subject, decisive value)`` for contradiction detection. Only called on statically well-typed arguments."""
    if predicate in ("association_direction", "association_strength_band"):
        key = "direction" if predicate == "association_direction" else "strength"
        return (predicate, args["x"], args["y"], args["method"]), args[key]
    if predicate == "group_difference_direction":
        pair = sorted((args["higher"], args["lower"]))
        return (predicate, args["group_by"], args["measure"], pair), args["higher"]
    if predicate == "group_ranking":
        return (predicate, args["group_by"], args["measure"], args["rank"]), sorted(args["keys"])
    if predicate == "cluster_sizes":
        return (predicate,), (args["k"], sorted((s["id"], s["size"]) for s in args["sizes"]))
    if predicate == "data_quality_issue":
        return (predicate, args["issue"], args["subject"]), (args["count"], args.get("n_max"))
    if predicate == "undefined_value":
        return (predicate, args["subject"], args["statistic"]), args["code"]
    return None


# --- one claim ----------------------------------------------------------------------------------------------------

_HEDGE_RANK = {h: i for i, h in enumerate(HEDGES)}


def _status(reasons: list[str]) -> str:
    if not reasons:
        return VERIFIED
    return REJECTED if any(r not in INSUFFICIENT_REASONS for r in reasons) else INSUFFICIENT


def _ordered(reasons: list[str] | set[str]) -> list[str]:
    return sorted(set(reasons), key=_ORDER.__getitem__)


def _verify_claim(
    claim: Any, ctx: _Context, limitations: set[str] | None
) -> tuple[dict[str, Any], bool]:
    """``(result, comparable)``; ``comparable`` is true only for claims with well-typed arguments."""
    cid = claim.get("id") if isinstance(claim, dict) and _is_str(claim.get("id")) else None
    predicate = (
        claim.get("predicate")
        if isinstance(claim, dict) and _is_str(claim.get("predicate"))
        else None
    )

    def out(reasons: list[str], comparable: bool = False) -> tuple[dict[str, Any], bool]:
        unique = _ordered(reasons)
        return {
            "id": cid,
            "predicate": predicate,
            "status": _status(unique),
            "reasons": unique,
        }, comparable

    if (
        not isinstance(claim, dict) or set(claim) != _CLAIM_KEYS or cid is None or not _ID.fullmatch(cid)
        or predicate is None or not isinstance(claim["args"], dict)
        or not (claim["result_sha256"] is None or _is_str(claim["result_sha256"]))
    ):  # fmt: skip
        return out(["invalid_claim_shape"])
    bad = _bounded(claim["args"]) or _bounded(claim["claim_level"]) or _bounded(claim["hedge"])
    if bad:
        return out([bad])
    if predicate in DEFERRED_PREDICATES:
        return out(["predicate_deferred"])
    if predicate not in SUPPORTED_PREDICATES:
        return out(["unsupported_predicate"])
    reasons: list[str] = []
    args = claim["args"]
    # claim level and hedge (closed vocabularies; nothing here licenses inference, prediction or causation)
    level, hedge = claim["claim_level"], claim["hedge"]
    if level == "causal":
        reasons.append("causal_claim_not_licensed")
    elif not _is_str(level) or level not in CLAIM_LEVELS:
        reasons.append("invalid_claim_level")
    elif CLAIM_LEVELS.index(level) > CLAIM_LEVELS.index(ANALYSIS_LEVEL[ctx.op]):
        reasons.append("claim_level_exceeds_analysis")
    if not _is_str(hedge) or hedge not in HEDGES:
        reasons.append("invalid_hedge")
    # exact result identity
    if claim["result_sha256"] is None:
        reasons.append("result_identity_missing")
    elif claim["result_sha256"] != ctx.sha:
        reasons.append("result_identity_mismatch")
    # argument domain: exact keys, types and closed lists first, then the operation
    if not _static_args(predicate, args):
        return out([*reasons, "invalid_argument"])
    ops, _, kinds = _DOMAIN[predicate]
    if predicate == "data_quality_issue":
        ops, kinds = _ISSUES[args["issue"]]
    if ctx.op not in ops:
        return out([*reasons, "operation_mismatch"], True)
    ref_reasons, facts = _check_refs(args, kinds, ctx)
    reasons += ref_reasons
    if ref_reasons:
        return out(reasons, True)
    for fact in facts:
        reasons += _restate(fact, ctx)
    # independent re-derivation from the Core result
    if predicate == "association_direction":
        found, n = _assoc(args, facts, ctx, "direction")
    elif predicate == "association_strength_band":
        found, n = _assoc(args, facts, ctx, "strength")
    elif predicate == "group_difference_direction":
        found, n = _difference(args, facts, ctx)
    elif predicate == "group_ranking":
        found, n = _ranking(args, facts, ctx)
    elif predicate == "cluster_sizes":
        found, n = _clusters(args, facts, ctx)
    elif predicate == "data_quality_issue":
        found, n = _quality(args, facts, ctx)
    else:
        found, n = _undefined(args, facts, ctx)
    reasons += found
    # applicable limitation and small-n hedge
    needed = _REQUIRED_LIMITATION.get(predicate)
    if limitations is not None and needed is not None and needed not in limitations:
        reasons.append("limitation_missing")
    if (
        n is not None
        and n < ctx.small_n
        and _is_str(hedge)
        and hedge in _HEDGE_RANK
        and _HEDGE_RANK[hedge] < _HEDGE_RANK["tentative"]
    ):
        reasons.append("hedge_insufficient_small_n")
    return out(reasons, True)


def _contradictions(
    claims: list[Any], results: list[dict[str, Any]], comparable: list[bool]
) -> None:
    """Mark claims that disagree about the same subject. Only well-typed claims are compared; a verified claim is
    true and is left alone."""
    groups: dict[str, list[int]] = {}
    decisive: dict[int, str] = {}
    for i, claim in enumerate(claims):
        if not comparable[i]:
            continue
        d = _decisive(claim["predicate"], claim["args"])
        subject, value = _canon(d[0]), _canon(d[1])  # type: ignore[index]
        if subject is None or value is None:
            continue
        groups.setdefault(subject, []).append(i)
        decisive[i] = value
    for members in groups.values():
        if len({decisive[i] for i in members}) < 2:
            continue
        for i in members:
            if results[i]["status"] != VERIFIED:
                reasons = _ordered({*results[i]["reasons"], "contradictory_claims"})
                results[i].update(reasons=reasons, status=_status(reasons))


def _report(
    ctx: _Context,
    claims: list[dict[str, Any]],
    document: list[dict[str, Any]] | None,
    reasons: list[str] | None = None,
    scope: dict[str, Any] | None = None,
) -> dict[str, Any]:
    batch = _ordered(reasons or [])
    statuses = [c["status"] for c in claims] + [d["status"] for d in (document or [])] + ([_status(batch)] if batch else [])  # fmt: skip
    overall = (
        REJECTED if REJECTED in statuses else INSUFFICIENT if INSUFFICIENT in statuses else VERIFIED
    )
    report: dict[str, Any] = {
        "version": VERIFIER_VERSION,
        "operation": ctx.op,
        "result_sha256": ctx.sha,
        "status": overall,
        "reasons": batch,
        "claims": claims,
        "rejected": [c["id"] for c in claims if c["status"] == REJECTED],
        "counts": {
            s: sum(1 for c in claims if c["status"] == s)
            for s in (VERIFIED, REJECTED, INSUFFICIENT)
        },
    }
    if document is not None:
        report["document"] = document
    if scope is not None:
        report["scope"] = scope
    return report


def _trusted_limitations(limitations: Any) -> set[str] | None:
    if limitations is None:
        return None
    if not isinstance(limitations, (set, frozenset, list, tuple)) or not all(
        _is_str(i) for i in limitations
    ):
        raise ValueError("limitations must be a collection of limitation ids")
    return set(limitations)


def verify_claims(
    claims: Any,
    core: dict[str, Any],
    *,
    result_sha256: str,
    limitations: set[str] | frozenset[str] | None = None,
    small_n: int = SMALL_N,
) -> dict[str, Any]:
    """Verify a batch of typed claims against the trusted Core result. Nothing is repaired or dropped silently.

    ``limitations`` (ids of the limitations the rendering carries) switches on the applicable-limitation check.
    Raises ``EvidenceError`` if ``core`` is not a Core result this layer understands and ``ValueError`` for a
    malformed ``result_sha256``, ``small_n`` or ``limitations``; those are trusted inputs, not claims. A batch that is
    not a list is ``invalid_batch``, one over ``MAX_CLAIMS`` is ``input_too_large`` (nothing is evaluated), and an
    empty batch is ``empty_batch`` (``insufficient``): it is never presented as verified evidence.
    """
    ctx = _Context(core, result_sha256, small_n)
    lim = _trusted_limitations(limitations)
    if not isinstance(claims, list):
        return _report(ctx, [], None, ["invalid_batch"])
    if len(claims) > MAX_CLAIMS:
        return _report(ctx, [], None, ["input_too_large"])
    if not claims:
        return _report(ctx, [], None, ["empty_batch"])
    pairs = [_verify_claim(c, ctx, lim) for c in claims]
    results = [p[0] for p in pairs]
    seen: set[str] = set()
    for r in results:
        if r["id"] is not None and r["id"] in seen:
            reasons = _ordered({*r["reasons"], "duplicate_claim_id"})
            r.update(reasons=reasons, status=_status(reasons))
        if r["id"] is not None:
            seen.add(r["id"])
    _contradictions(claims, results, [p[1] for p in pairs])
    return _report(ctx, results, None)


# --- the existing deterministic documents --------------------------------------------------------------------------


def _ref(fact: dict[str, Any]) -> dict[str, str]:
    return {"id": fact["id"], "kind": fact["kind"], "path": fact["path"]}


def _valid_finding(item: Any, ctx: _Context, lang: str) -> dict[str, Any] | None:
    """The trusted fact a finding is exactly the template sentence of, or ``None`` if it is anything else."""
    if (
        not isinstance(item, dict) or set(item) != {"id", "text", "evidence", "core"} or not _is_str(item["id"])
        or not _is_str(item["text"]) or not isinstance(item["evidence"], list) or item["evidence"] != [item["id"]]
        or not isinstance(item["core"], bool)
    ):  # fmt: skip
        return None
    fact = ctx.facts.get(item["id"])
    if fact is None or item["core"] is not fact["core"] or item["text"] != render_fact(fact, lang):
        return None
    return fact


def _limitation_ids(doc: Any) -> list[str]:
    items = doc.get("limitations") if isinstance(doc, dict) else None
    if not isinstance(items, list):
        return []
    return [i["id"] for i in items if isinstance(i, dict) and set(i) == {"id", "text"} and _is_str(i["id"]) and _is_str(i["text"])]  # fmt: skip


def derive_claims(
    doc: Any, core: dict[str, Any], *, result_sha256: str, small_n: int = SMALL_N
) -> list[dict[str, Any]]:
    """The typed claims the *validated, shown findings* of an ``axiom.insight/1`` document make.

    Only findings that are exactly the template sentence of a trusted fact are read; anything malformed is skipped
    (the document check reports it). This reads what each existing template sentence asserts (a sign, a band, a
    ranking, a count, an undefined value). The hedge of a derived claim is ``tentative`` only when the document
    itself carries a small-n caveat.
    """
    ctx = _Context(core, result_sha256, small_n)
    lang = doc.get("language") if isinstance(doc, dict) else None
    if (
        lang not in LANGUAGES
        or not isinstance(doc.get("findings"), list)
        or len(doc["findings"]) > MAX_DOC_LIST
    ):
        return []
    shown = {
        fact["id"]
        for item in doc["findings"]
        if (fact := _valid_finding(item, ctx, lang)) is not None
    }
    caveat = any(i in _SMALL_N_CAVEATS for i in _limitation_ids(doc))
    by_kind: dict[str, list[dict[str, Any]]] = {}
    for fact in ctx.fact_list:
        if fact["id"] in shown:
            by_kind.setdefault(fact["kind"], []).append(fact)
    claims: list[dict[str, Any]] = []

    def add(predicate: str, args: dict[str, Any], hedge_group: bool = False) -> None:
        claims.append({
            "id": f"d{len(claims) + 1}", "predicate": predicate, "args": args, "result_sha256": result_sha256,
            "claim_level": "descriptive", "hedge": "tentative" if hedge_group and caveat else "none",
        })  # fmt: skip

    for f in by_kind.get("relate.direction_strength", []):
        v = f["values"]
        base = {"evidence": [_ref(f)], "x": v["x"], "y": v["y"], "method": v["method"]}
        add("association_direction", {**base, "direction": v["sign"]}, True)
        add("association_strength_band", {**base, "strength": v["strength"]}, True)
    for f in by_kind.get("relate.association", []):
        if f["values"]["coefficient"] is None:
            add("undefined_value", {"evidence": [_ref(f)], "subject": None, "statistic": "coefficient", "code": f["values"]["undefined"]})  # fmt: skip
    for f in by_kind.get("relate.exclusion", []):
        add("data_quality_issue", {"evidence": [_ref(f)], "issue": "rows_excluded", "subject": None, "count": f["values"]["n_excluded"]})  # fmt: skip
    for f in by_kind.get("inspect.missing", []):
        for col in f["values"]["columns"]:
            add("data_quality_issue", {"evidence": [_ref(f)], "issue": "missing_values", "subject": col["name"], "count": col["n_missing"]})  # fmt: skip
    for kind in ("inspect.numeric", "inspect.text"):
        for f in by_kind.get(kind, []):
            v = f["values"]
            if (v["n_missing"] or 0) > 0:
                add("data_quality_issue", {"evidence": [_ref(f)], "issue": "missing_values", "subject": v["name"], "count": v["n_missing"]})  # fmt: skip
            for stat in v.get("undefined", []):
                add("undefined_value", {"evidence": [_ref(f)], "subject": v["name"], "statistic": stat, "code": None})  # fmt: skip
    for f in by_kind.get("compare.group", []):
        for stat in f["values"]["undefined"]:
            add("undefined_value", {"evidence": [_ref(f)], "subject": f["values"]["key"], "statistic": stat, "code": None})  # fmt: skip
    for f in by_kind.get("compare.scope", []):
        if (f["values"]["n_missing_key"] or 0) > 0:
            add("data_quality_issue", {"evidence": [_ref(f)], "issue": "missing_group_key", "subject": None, "count": f["values"]["n_missing_key"]})  # fmt: skip
    for f in by_kind.get("compare.extremes", []):
        v = f["values"]
        scope = {"group_by": clean_name(ctx.res["group_by"]), "measure": v["measure"]}
        add(
            "group_ranking",
            {
                "evidence": [_ref(f)],
                **scope,
                "rank": "highest",
                "keys": [v["hi_key"], *v["hi_also"]],
            },
            True,
        )
        add(
            "group_ranking",
            {
                "evidence": [_ref(f)],
                **scope,
                "rank": "lowest",
                "keys": [v["lo_key"], *v["lo_also"]],
            },
            True,
        )
        add("group_difference_direction", {"evidence": [_ref(f)], **scope, "higher": v["hi_key"], "lower": v["lo_key"]}, True)  # fmt: skip
    for f in by_kind.get("compare.balance", []):
        v = f["values"]
        if v["imbalanced"]:
            add("data_quality_issue", {"evidence": [_ref(f)], "issue": "group_size_imbalance", "subject": None, "count": v["n_min"], "n_max": v["n_max"]})  # fmt: skip
    for f in by_kind.get("cluster.overview", []):
        if (f["values"]["n_excluded"] or 0) > 0:
            add("data_quality_issue", {"evidence": [_ref(f)], "issue": "rows_excluded", "subject": None, "count": f["values"]["n_excluded"]})  # fmt: skip
        for s in by_kind.get("cluster.sizes", []):
            listed = [{"id": c["id"], "size": c["size"]} for c in s["values"]["clusters"]]
            add("cluster_sizes", {"evidence": [_ref(f), _ref(s)], "k": f["values"]["k"], "sizes": listed, "complete": len(listed) == f["values"]["k"]})  # fmt: skip
    return claims


def _doc_check(name: str, reasons: list[str]) -> dict[str, Any]:
    unique = _ordered(reasons)
    return {"check": name, "status": _status(unique), "reasons": unique}


def _evidence_entry(fact: dict[str, Any]) -> dict[str, Any]:
    return {k: fact[k] for k in ("id", "kind", "path", "columns", "values")}


def _doc_bounds(value: Any, depth: int = 0) -> bool:
    """True when an untrusted document stays within the depth, list and text bounds (no traversal beyond them)."""
    if depth > 8:
        return False
    if isinstance(value, str):
        return len(value) <= MAX_TEXT
    if isinstance(value, list):
        return len(value) <= MAX_DOC_LIST and all(_doc_bounds(v, depth + 1) for v in value)
    if isinstance(value, dict):
        return len(value) <= MAX_DOC_LIST and all(_doc_bounds(v, depth + 1) for v in value.values())
    return True


def _trusted_context(confirmed: Any, ctx: _Context) -> dict[str, str] | None:
    """``{column: tag}`` independently confirmed by the person (the service's Context), or ``None`` if not supplied."""
    if confirmed is None:
        return None
    if not isinstance(confirmed, dict) or len(confirmed) > MAX_CONTEXT_ENTRIES:
        raise ValueError("confirmed_context must be a short mapping of column to tag")
    try:
        known = {clean_name(c["name"]) for c in ctx.core["inputs"]["columns"]}
    except (KeyError, TypeError):
        known = None
    for col, tag in confirmed.items():
        if not _is_str(col) or not _is_str(tag) or tag not in CONTEXT_TAGS or (known is not None and clean_name(col) not in known):  # fmt: skip
            raise ValueError("confirmed_context has an unknown column or tag")
    return {clean_name(c): t for c, t in confirmed.items()}


def verify_document(
    doc: Any,
    core: dict[str, Any],
    *,
    result_sha256: str,
    confirmed_context: dict[str, str] | None = None,
    small_n: int = SMALL_N,
) -> dict[str, Any]:
    """Verify an ``axiom.insight/1`` document against the Core result it explains (the regression guard).

    The document's evidence, finding sentences, headline, limitations and hypotheses are compared with what the
    unchanged templates and facts produce from the trusted Core result, every restated value is re-read at its typed
    path, and the claims the findings make are derived and verified independently. A mismatch is reported, never
    corrected. The document is not modified.

    ``confirmed_context`` is the ``{column: tag}`` Context the person confirmed, supplied by the trusted caller. A
    document's own ``context`` field is never believed: without a confirmed context a non-empty document context or an
    economic hypothesis is ``context_unconfirmed`` (``insufficient``), and a differing one is ``context_mismatch``.

    The report's ``scope`` says what was and was not examined. ``source``, ``fallback``, ``next``, ``notices`` and
    ``model`` are not examined, ``scope.complete`` is always ``False``, and a passing report is not a clearance to
    display the whole document. ``insight_sha256`` is an integrity hash computed by the producer's own algorithm; it
    authenticates neither the context nor any model participation.
    """
    ctx = _Context(core, result_sha256, small_n)
    confirmed = _trusted_context(confirmed_context, ctx)
    scope = {
        "checked": sorted(DOC_KEYS - set(UNCHECKED_PARTS)),
        "unchecked": list(UNCHECKED_PARTS),
        "complete": False,
    }
    if not isinstance(doc, dict):
        return _report(ctx, [], [_doc_check("document", ["invalid_document_shape"])], None, scope)
    shape: list[str] = []
    if not _doc_bounds(doc):
        shape.append("input_too_large")
        return _report(ctx, [], [_doc_check("shape", shape)], None, scope)
    if set(doc) != DOC_KEYS:
        shape.append("invalid_document_shape")
    checks: list[dict[str, Any]] = [_doc_check("shape", shape)]
    lang = doc.get("language")
    # version, language, operation, identity
    r: list[str] = []
    if doc.get("version") != INSIGHT_VERSION:
        r.append("version_mismatch")
    if not _is_str(lang) or lang not in LANGUAGES:
        r.append("language_mismatch")
    if doc.get("operation") != ctx.op:
        r.append("operation_mismatch")
    ident = doc.get("identity")
    if not isinstance(ident, dict) or set(ident) != IDENTITY_KEYS:
        r.append("invalid_document_shape")
    ident = ident if isinstance(ident, dict) else {}
    if ident.get("result_sha256") is None:
        r.append("result_identity_missing")
    elif ident.get("result_sha256") != ctx.sha:
        r.append("result_identity_mismatch")
    if (
        ident.get("template_version") != TEMPLATE_VERSION
        or ident.get("catalogue_version") != CATALOGUE_VERSION
    ):
        r.append("version_mismatch")
    try:
        if ident.get("insight_sha256") != insight_hash(doc):
            r.append("insight_hash_mismatch")
    except (KeyError, TypeError, ValueError, AttributeError):
        r.append("insight_hash_mismatch")
    checks.append(_doc_check("identity", r))
    if not _is_str(lang) or lang not in LANGUAGES:
        return _report(ctx, [], checks, None, scope)
    # evidence equals the facts rebuilt from the Core result, and every restated value is re-read at its path
    r = []
    if _canon(doc.get("evidence")) != _canon([_evidence_entry(f) for f in ctx.fact_list]):
        r.append("evidence_forged")
    for fact in ctx.fact_list:
        r += _restate(fact, ctx)
    checks.append(_doc_check("evidence", r))
    # findings: exact fact, exact sentence, every core fact present
    r = []
    findings = doc.get("findings")
    seen: list[str] = []
    if not isinstance(findings, list):
        r.append("invalid_document_shape")
        findings = []
    for item in findings:
        fact = _valid_finding(item, ctx, lang)
        if fact is not None and fact["id"] not in seen:
            seen.append(fact["id"])
            continue
        valid_pointer = isinstance(item, dict) and set(item) == {"id", "text", "evidence", "core"} and _is_str(item["id"]) and item["id"] in ctx.facts and item["evidence"] == [item["id"]] and item["core"] is ctx.facts[item["id"]]["core"]  # fmt: skip
        if valid_pointer and item["id"] not in seen and fact is None:
            r.append("text_mismatch")  # the right fact, but not its template sentence
        else:
            r.append("finding_evidence_invalid")
    if any(f["core"] and f["id"] not in seen for f in ctx.fact_list):
        r.append("core_finding_missing")
    checks.append(_doc_check("findings", r))
    checks.append(_doc_check("headline", [] if doc.get("headline") == headline(ctx.op, ctx.fact_list, lang) else ["headline_mismatch"]))  # fmt: skip
    # limitations: exactly the fixed ones for the operation plus the dynamic ones this result needs, with their text
    r = []
    expected = {lid: texts[lang] for lid, texts in LIMITATIONS["all"] + LIMITATIONS.get(ctx.op, [])}
    if ctx.truncated:
        expected["l.truncated"] = _truncation_text(ctx.truncated, lang)
    if any(
        (f["kind"] == "relate.association" and f["values"]["undefined"])
        or f["kind"] == "corr_matrix.undefined"
        for f in ctx.fact_list
    ):
        expected["l.undefined"] = UNDEFINED_LIMITATION[lang]
    if any(
        f["kind"] == "relate.association"
        and _is_int(f["values"]["n_used"])
        and f["values"]["n_used"] < ctx.small_n
        for f in ctx.fact_list
    ):
        expected["l.relate_n"] = RELATE_N_LIMITATION[lang]
    items = doc.get("limitations")
    present: dict[str, str] = {}
    if not isinstance(items, list):
        r.append("invalid_document_shape")
        items = []
    for item in items:
        if not isinstance(item, dict) or set(item) != {"id", "text"} or not _is_str(item["id"]) or not _is_str(item["text"]):  # fmt: skip
            r.append("invalid_document_shape")
        elif item["id"] in present:
            r.append("limitation_duplicate")
        else:
            present[item["id"]] = item["text"]
    for lid, text in present.items():
        if lid not in expected:
            r.append("limitation_unexpected")
        elif text != expected[lid]:
            r.append("limitation_text_mismatch")
    r += ["limitation_missing" for lid in expected if lid not in present]
    if doc.get("truncated") != ctx.truncated:
        r.append("invalid_document_shape")
    checks.append(_doc_check("limitations", r))
    # context: the document's own tags are not believed
    r = []
    raw_context = doc.get("context")
    doc_context: dict[str, str] = {}
    if not isinstance(raw_context, list):
        r.append("invalid_document_shape")
        raw_context = []
    for entry in raw_context:
        if not isinstance(entry, dict) or set(entry) != {"column", "tag"} or not _is_str(entry["column"]) or not _is_str(entry["tag"]) or entry["column"] in doc_context:  # fmt: skip
            r.append("invalid_document_shape")
        else:
            doc_context[entry["column"]] = entry["tag"]
    if confirmed is not None:
        if doc_context != confirmed:
            r.append("context_mismatch")
    elif doc_context:
        r.append("context_unconfirmed")
    checks.append(_doc_check("context", r))
    # hypotheses stay hypotheses: catalogue text, applicable under the confirmed context, labelled
    r = []
    hypotheses = doc.get("hypotheses")
    if not isinstance(hypotheses, list):
        r.append("invalid_document_shape")
        hypotheses = []
    trusted_ctx = confirmed if confirmed is not None else {}
    applicable = {h.id for h in applicable_hypotheses(ctx.op, ctx.fact_list, trusted_ctx)}
    if confirmed is None:
        claimed = {h.id for h in applicable_hypotheses(ctx.op, ctx.fact_list, doc_context)}
    else:
        claimed = applicable
    for h in hypotheses:
        if (
            not isinstance(h, dict)
            or set(h) != {"id", "text", "economic", "label"}
            or not _is_str(h["id"])
        ):
            r.append("hypothesis_invalid")
            continue
        entry = HYPOTHESIS_BY_ID.get(h["id"])
        if entry is None or h["text"] != entry.text[lang] or h["economic"] is not entry.economic:
            r.append("hypothesis_invalid")
        elif entry.id not in applicable:
            r.append("context_unconfirmed" if entry.id in claimed else "hypothesis_invalid")
        elif h["label"] != "hypothesis":
            r.append("hypothesis_mislabelled")
    if any(
        _is_str(f.get("id")) and f["id"] in HYPOTHESIS_BY_ID
        for f in findings
        if isinstance(f, dict)
    ):
        r.append("hypothesis_mislabelled")
    checks.append(_doc_check("hypotheses", r))
    # the claims the validated findings make
    limits = {i for i in present}
    pairs = [_verify_claim(c, ctx, limits) for c in derive_claims(doc, core, result_sha256=result_sha256, small_n=small_n)]  # fmt: skip
    return _report(ctx, [p[0] for p in pairs], checks, None, scope)


__all__ = [
    "ANALYSIS_LEVEL",
    "CLAIM_LEVELS",
    "DEFERRED_PREDICATES",
    "DISPLAY_CLUSTERS",
    "HEDGES",
    "INSUFFICIENT_REASONS",
    "MAX_ARG_DEPTH",
    "MAX_ARG_ITEMS",
    "MAX_CLAIMS",
    "MAX_DOC_LIST",
    "MAX_TEXT",
    "PREDICATES",
    "REASONS",
    "REJECT_REASONS",
    "SMALL_N",
    "SUPPORTED_PREDICATES",
    "UNCHECKED_PARTS",
    "VERIFIER_VERSION",
    "band",
    "derive_claims",
    "sign",
    "verify_claims",
    "verify_document",
]
