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
* ``insufficient``: the claim cannot be evaluated because the evidence it needs is missing or undefined.

Nothing here changes ``axiom.insight/1``, a template, a fact, a result or a Passport; it is not wired into the
service. See ``docs/evidence/int-001b/T7_CLAIM_VERIFIER.md`` for the contract, the predicate coverage and the limits.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

from . import CATALOGUE_VERSION, INSIGHT_VERSION, LANGUAGES, TEMPLATE_VERSION
from .catalogue import HYPOTHESIS_BY_ID, applicable_hypotheses
from .compose import insight_hash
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
}
HEDGES = ("none", "tentative", "hypothesis")
#: A group or sample with fewer valid values than this needs at least a ``tentative`` hedge. Policy parameter that
#: mirrors the existing catalogue rule ``h.small_groups`` (fewer than 10); it is a convention, not a statistical result.
SMALL_N = 10
#: The imbalance rule the compare template states (largest group more than this many times the smallest).
IMBALANCE_RATIO = 3.0

#: Documented rule-of-thumb bands for |coefficient| (``texts.BAND_NOTE``), written out independently of ``facts``.
_BANDS = ((0.1, "negligible"), (0.3, "weak"), (0.5, "moderate"), (0.8, "strong"))
STRENGTH_LABELS = ("negligible", "weak", "moderate", "strong", "very_strong")
DIRECTIONS = ("positive", "negative", "zero")
METHODS = ("pearson", "spearman")
STAT_NAMES = ("mean", "median", "q1", "q3", "iqr", "min", "max", "sample_sd", "sample_variance")

# --- reason codes -------------------------------------------------------------------------------------------------

#: Reasons that mean "cannot be evaluated" (verdict ``insufficient``); every other reason is a rejection.
INSUFFICIENT_REASONS = ("evidence_missing", "evidence_undefined", "result_identity_missing")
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
    "cluster_sizes": (("cluster",), frozenset({"k", "sizes"}), frozenset({"cluster.sizes", "cluster.overview", "cluster.centroid"})),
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
#: data_quality_issue: issue -> (operation, evidence kinds)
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
)  # limitation ids that count as a small-n caveat carried by a rendering


# --- small helpers ------------------------------------------------------------------------------------------------


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _canon(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def band(coefficient: float) -> str:
    """The documented rule-of-thumb band of a correlation coefficient (lower bounds inclusive)."""
    a = abs(coefficient)
    for limit, label in _BANDS:
        if a < limit:
            return label
    return "very_strong"


def sign(coefficient: float) -> str:
    return "positive" if coefficient > 0 else "negative" if coefficient < 0 else "zero"


def _walk_nonfinite(value: Any) -> str | None:
    """``nonfinite_argument`` for NaN/inf anywhere, ``invalid_argument`` for any float (no argument is a float)."""
    if isinstance(value, float):
        return "nonfinite_argument" if not math.isfinite(value) else "invalid_argument"
    if isinstance(value, dict):
        items: list[Any] = list(value.values())
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        return None
    for item in items:
        found = _walk_nonfinite(item)
        if found:
            return found
    return None


class _Context:
    """The trusted view of one Core result: its operation, result, facts and identity."""

    def __init__(self, core: dict[str, Any], result_sha256: str, small_n: int) -> None:
        if not isinstance(result_sha256, str) or not _SHA.fullmatch(result_sha256):
            raise ValueError("result_sha256 must be a lowercase 64-hex digest")
        try:
            self.op: str = core["operation"]
            self.res: dict[str, Any] = core["result"]
        except (KeyError, TypeError) as exc:
            raise EvidenceError("not a Core result") from exc
        self.core = core
        self.sha = result_sha256
        self.small_n = small_n
        facts, self.truncated, _ = build_facts(
            core
        )  # EvidenceError propagates: the Core result is the trusted input
        self.facts = {f["id"]: f for f in facts}
        self.fact_list = facts


# --- evidence references and restatement --------------------------------------------------------------------------


def _check_refs(
    args: dict[str, Any], allowed: frozenset[str], ctx: _Context
) -> tuple[list[str], list[dict[str, Any]]]:
    """Typed evidence references: present, known, exactly the trusted id/kind/path, and of an allowed kind."""
    reasons: list[str] = []
    refs = args.get("evidence")
    if not isinstance(refs, list) or not refs:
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


def _group_by_key(res: dict[str, Any], key: str) -> dict[str, Any] | None:
    return next((g for g in res.get("groups", []) if clean_name(g.get("key")) == key), None)


def _eq(a: Any, b: Any) -> bool:
    """Equal numbers (relative tolerance 1e-12), or both absent, or equal non-numbers."""
    if a is None or b is None:
        return a is None and b is None
    return _same(a, b)


def _restate(fact: dict[str, Any], ctx: _Context) -> list[str]:
    """Re-read the Core value behind a fact and compare it with the values the fact stores.

    Every one of the sixteen fact kinds is covered. Where the path names a single place it is resolved (a dangling
    path is ``path_unresolved``); the others are re-read by kind. Display-only bookkeeping that depends on the
    builder's own truncation constants (``n_shown``, ``truncated_input``) is only bounds-checked, and the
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
            path = fact["path"]
            col = _resolve(ctx.core, path[: -len(".stats")] if path.endswith(".stats") else path)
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
            g = _resolve(ctx.core, fact["path"][: -len(".stats")])
            checks = [
                v["key"] == clean_name(g["key"]), v["n_valid"] == g["n_valid"], v["n_missing"] == g["n_missing"],
                v["n_total"] == g["n_total"], v["undefined"] == sorted(g.get("undefined", {})),
            ]  # fmt: skip
            checks += [
                _eq(v[k], _finite(g["stats"].get(k)))
                for k in ("mean", "median", "sample_sd", "min", "max")
            ]
        elif kind == "compare.extremes":
            hi, lo = _group_by_key(res, v["hi_key"]), _group_by_key(res, v["lo_key"])
            hm = _finite(hi["stats"].get("mean")) if hi else None
            lm = _finite(lo["stats"].get("mean")) if lo else None
            if hm is None or lm is None:
                checks = [False]
            else:
                ratio = hm / lm if lm > 0 and hm > 0 else None
                checks = [
                    v["measure"] == clean_name(res["measure"]),
                    _same(v["hi_mean"], hm), _same(v["lo_mean"], lm), _same(v["difference"], hm - lm),
                    _eq(v["ratio"], ratio),
                ]  # fmt: skip
        elif kind == "compare.balance":
            groups = res["groups"]
            counts = [g["n_valid"] for g in groups if _is_int(g.get("n_valid"))]
            lo_n, hi_n = min(counts), max(counts)
            imbalanced = lo_n == 0 or hi_n / lo_n > IMBALANCE_RATIO
            checks = [
                len(counts) >= 2, v["n_max"] == hi_n, v["n_min"] == lo_n, v["imbalanced"] is imbalanced,
                v["ratio_rule"] == IMBALANCE_RATIO,
                (_group_by_key(res, v["key_max"]) or {}).get("n_valid") == hi_n,
                (_group_by_key(res, v["key_min"]) or {}).get("n_valid") == lo_n,
            ]  # fmt: skip
        elif kind == "cluster.overview":
            _resolve(ctx.core, fact["path"])
            checks = [
                v["k"] == res.get("k"), v["n_eligible"] == res.get("n_eligible"), v["n_total"] == res.get("n_rows_total"),
                v["n_excluded"] == res.get("n_excluded"), v["seed"] == res.get("solver", {}).get("seed"),
                v["n_init"] == res.get("solver", {}).get("n_init"), v["scaling"] == res.get("scaler", {}).get("kind"),
                v["features"] == [clean_name(f) for f in res.get("features", [])][:8],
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
            feats = res["features"][:8]
            n_eligible = res.get("n_eligible") or 0
            checks = [
                v["id"] == c["id"], v["size"] == c["size"], v["features"] == [clean_name(f) for f in feats],
                _eq(v["share"], c["size"] / n_eligible if n_eligible else None),
                set(v["means"]) == {clean_name(f) for f in feats},
                len(v["standardized"]) == len(c["centroid_standardized"][:8]),
            ]  # fmt: skip
            checks += [
                _eq(a, _finite(b))
                for a, b in zip(v["standardized"], c["centroid_standardized"], strict=False)
            ]
            checks += [_eq(v["means"].get(clean_name(f)), _finite((c["original_units"].get(f) or {}).get("mean"))) for f in feats]  # fmt: skip
        elif kind == "cluster.extremes":
            raw = next((f for f in res["features"] if clean_name(f) == v["feature"]), None)
            by_id = {
                c["id"]: _finite((c["original_units"].get(raw) or {}).get("mean"))
                for c in res["clusters"]
            }
            checks = [
                raw is not None, v["hi_id"] in by_id, v["lo_id"] in by_id,
                _eq(v["hi_mean"], by_id.get(v["hi_id"])), _eq(v["lo_mean"], by_id.get(v["lo_id"])),
                v["hi_mean"] >= v["lo_mean"],
            ]  # fmt: skip
        else:
            return ["path_unresolved"]  # a kind this verifier does not know cannot be restated
    except (KeyError, IndexError):
        return ["path_unresolved"]
    except (TypeError, ValueError, AttributeError, StopIteration, ZeroDivisionError):
        return [
            "evidence_inconsistent"
        ]  # a stored value of the wrong type or shape cannot match the Core result
    return [] if all(checks) else ["evidence_inconsistent"]


# --- predicate verifiers: each returns (reasons, n_for_hedge) ------------------------------------------------------


def _assoc(
    args: dict[str, Any], facts: list[dict[str, Any]], ctx: _Context, key: str
) -> tuple[list[str], int | None]:
    res = ctx.res
    reasons: list[str] = []
    if args["method"] not in METHODS:
        return ["invalid_argument"], None
    if args["method"] != res.get("method"):
        reasons.append("method_mismatch")
    if not all(isinstance(args[k], str) for k in ("x", "y")):
        return ["invalid_argument"], None
    if (args["x"], args["y"]) != (clean_name(res["x"]), clean_name(res["y"])):
        reasons.append("column_mismatch")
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
    domain = DIRECTIONS if key == "direction" else STRENGTH_LABELS
    if args[key] not in domain:
        return [*reasons, "invalid_argument"], None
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


def _group_means(res: dict[str, Any]) -> dict[str, tuple[float, int]]:
    out: dict[str, tuple[float, int]] = {}
    for g in res.get("groups", []):
        mean = _finite((g.get("stats") or {}).get("mean"))
        if mean is not None and _is_int(g.get("n_valid")):
            out.setdefault(clean_name(g.get("key")), (mean, g["n_valid"]))
    return out


def _covered_keys(facts: list[dict[str, Any]]) -> set[str]:
    covered: set[str] = set()
    for f in facts:
        v = f["values"]
        covered |= {v["hi_key"], v["lo_key"]} if f["kind"] == "compare.extremes" else {v["key"]}
    return covered


def _scope(args: dict[str, Any], res: dict[str, Any]) -> list[str]:
    if not all(isinstance(args[k], str) for k in ("group_by", "measure")):
        return ["invalid_argument"]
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
    if not (isinstance(hi, str) and isinstance(lo, str)) or hi == lo:
        return [*reasons, "invalid_argument"], None
    known = {clean_name(g.get("key")): g for g in ctx.res.get("groups", [])}
    if hi not in known or lo not in known:
        return [*reasons, "group_unknown"], None
    means = _group_means(ctx.res)
    if hi not in means or lo not in means:
        return [*reasons, "evidence_undefined"], None
    if not {hi, lo} <= _covered_keys(facts):
        reasons.append("evidence_subject_mismatch")
    if means[hi][0] < means[lo][0]:
        reasons.append("ranking_mismatch")
    elif means[hi][0] == means[lo][0]:
        reasons.append("tie_undisclosed")
    return reasons, min(means[hi][1], means[lo][1])


def _ranking(
    args: dict[str, Any], facts: list[dict[str, Any]], ctx: _Context
) -> tuple[list[str], int | None]:
    reasons = _scope(args, ctx.res)
    rank, keys = args["rank"], args["keys"]
    if rank not in ("highest", "lowest") or not isinstance(keys, list) or not keys or not all(isinstance(k, str) for k in keys) or len(set(keys)) != len(keys):  # fmt: skip
        return [*reasons, "invalid_argument"], None
    known = {clean_name(g.get("key")) for g in ctx.res.get("groups", [])}
    if not set(keys) <= known:
        return [*reasons, "group_unknown"], None
    means = _group_means(ctx.res)
    if len(means) < 2 or not set(keys) <= set(means):
        return [*reasons, "evidence_undefined"], None
    extreme = (max if rank == "highest" else min)(m for m, _ in means.values())
    tied = {k for k, (m, _) in means.items() if m == extreme}
    if not set(keys) <= _covered_keys(facts):
        reasons.append("evidence_subject_mismatch")
    if set(keys) == tied:
        pass
    elif set(keys) < tied:
        reasons.append("tie_undisclosed")
    else:
        reasons.append("ranking_mismatch")
    return reasons, min(n for _, n in means.values())


def _clusters(args: dict[str, Any], ctx: _Context) -> tuple[list[str], int | None]:
    res = ctx.res
    k, sizes = args["k"], args["sizes"]
    if not _is_int(k) or k < 1 or not isinstance(sizes, list) or not sizes:
        return ["invalid_argument"], None
    if not all(
        isinstance(s, dict) and set(s) == {"id", "size"} and _is_int(s["id"]) and _is_int(s["size"])
        for s in sizes
    ):
        return ["invalid_argument"], None
    if len({s["id"] for s in sizes}) != len(sizes):
        return ["invalid_argument"], None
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
    return reasons, None


def _quality(
    args: dict[str, Any], facts: list[dict[str, Any]], ctx: _Context
) -> tuple[list[str], int | None]:
    res, issue = ctx.res, args["issue"]
    expected_keys = {"issue", "subject", "count", "evidence"} | (
        {"n_max"} if issue == "group_size_imbalance" else set()
    )
    if (
        issue not in _ISSUES
        or set(args) != expected_keys
        or not _is_int(args["count"])
        or args["count"] < 0
    ):
        return ["invalid_argument"], None
    ops, kinds = _ISSUES[issue]
    if ctx.op not in ops:
        return ["operation_mismatch"], None
    if any(f["kind"] not in kinds for f in facts):
        return ["evidence_kind_not_allowed"], None
    count, subject = args["count"], args["subject"]
    if issue == "rows_excluded":
        if subject is not None:
            return ["invalid_argument"], None
        n_ex = res.get("n_excluded")
        if ctx.op == "relate":
            parts = [
                res.get("excluded_missing_x_only"),
                res.get("excluded_missing_y_only"),
                res.get("excluded_missing_both"),
            ]
            consistent = all(_is_int(p) for p in parts) and sum(parts) == n_ex and res.get("n_used", -1) + (n_ex or 0) == res.get("n_rows_total")  # fmt: skip
        else:
            consistent = _is_int(n_ex) and res.get("n_eligible", -1) + n_ex == res.get(
                "n_rows_total"
            )
        if not consistent:
            return ["evidence_inconsistent"], None
        return (
            ["quality_count_mismatch"] if count != n_ex else ["issue_absent"] if n_ex == 0 else []
        ), None
    if issue == "missing_values":
        if not isinstance(subject, str):
            return ["invalid_argument"], None
        col = next(
            (c for c in res.get("columns", []) if clean_name(c.get("name")) == subject), None
        )
        if col is None:
            return ["column_mismatch"], None
        if col["n_valid"] + col["n_missing"] != col["n_total"]:
            return ["evidence_inconsistent"], None
        reasons = [] if any(subject in f["columns"] for f in facts) else ["column_mismatch"]
        if count != col["n_missing"]:
            reasons.append("quality_count_mismatch")
        elif count == 0:
            reasons.append("issue_absent")
        return reasons, None
    if issue == "missing_group_key":
        n_miss = res.get("n_missing_group_key")
        if subject is not None:
            return ["invalid_argument"], None
        if not _is_int(n_miss):
            return ["evidence_inconsistent"], None
        return (
            ["quality_count_mismatch"]
            if count != n_miss
            else ["issue_absent"]
            if n_miss == 0
            else []
        ), None
    # group_size_imbalance: count is the smallest group, n_max the largest (valid values)
    sizes = [g.get("n_valid") for g in res.get("groups", [])]
    if (
        subject is not None
        or len(sizes) < 2
        or not all(_is_int(s) for s in sizes)
        or not _is_int(args["n_max"])
    ):
        return [
            "invalid_argument"
            if subject is not None or not _is_int(args["n_max"])
            else "evidence_inconsistent"
        ], None
    lo, hi = min(sizes), max(sizes)
    if (count, args["n_max"]) != (lo, hi):
        return ["quality_count_mismatch"], None
    return ([] if lo == 0 or hi / lo > IMBALANCE_RATIO else ["issue_absent"]), None


def _undefined(args: dict[str, Any], ctx: _Context) -> tuple[list[str], int | None]:
    res, subject, stat, code = ctx.res, args["subject"], args["statistic"], args["code"]
    if not isinstance(stat, str) or not (code is None or isinstance(code, str)) or not (subject is None or isinstance(subject, str)):  # fmt: skip
        return ["invalid_argument"], None
    if ctx.op == "relate":
        if stat != "coefficient" or subject is not None:
            return ["invalid_argument"], None
        und = res.get("undefined")
        if not isinstance(und, dict) or _finite(res.get("coefficient")) is not None:
            return ["undefined_not_present"], None
        return ([] if code in (None, und.get("code")) else ["undefined_code_mismatch"]), None
    if stat not in STAT_NAMES or subject is None:
        return ["invalid_argument"], None
    if ctx.op == "inspect":
        node = next(
            (c for c in res.get("columns", []) if clean_name(c.get("name")) == subject), None
        )
    else:
        node = _group_by_key(res, subject)
    if node is None:
        return ["column_mismatch" if ctx.op == "inspect" else "group_unknown"], None
    und = node.get("undefined") or {}
    if stat not in und or _finite((node.get("stats") or {}).get(stat)) is not None:
        return ["undefined_not_present"], None
    return ([] if code in (None, und[stat]) else ["undefined_code_mismatch"]), None


def _decisive(predicate: str, args: dict[str, Any]) -> tuple[Any, Any] | None:
    """``(subject, decisive value)`` for contradiction detection between claims about the same thing."""
    try:
        if predicate in ("association_direction", "association_strength_band"):
            key = "direction" if predicate == "association_direction" else "strength"
            return (predicate, args["x"], args["y"], args["method"]), args[key]
        if predicate == "group_difference_direction":
            pair = tuple(sorted((args["higher"], args["lower"])))
            return (predicate, args["group_by"], args["measure"], pair), args["higher"]
        if predicate == "group_ranking":
            return (predicate, args["group_by"], args["measure"], args["rank"]), tuple(
                sorted(args["keys"])
            )
        if predicate == "cluster_sizes":
            return (predicate,), (
                args["k"],
                tuple(sorted((s["id"], s["size"]) for s in args["sizes"])),
            )
        if predicate == "data_quality_issue":
            return (predicate, args["issue"], args["subject"]), (args["count"], args.get("n_max"))
        if predicate == "undefined_value":
            return (predicate, args["subject"], args["statistic"]), args["code"]
    except (KeyError, TypeError):
        return None
    return None


# --- one claim ----------------------------------------------------------------------------------------------------

_HEDGE_RANK = {h: i for i, h in enumerate(HEDGES)}


def _status(reasons: list[str]) -> str:
    if not reasons:
        return VERIFIED
    return REJECTED if any(r not in INSUFFICIENT_REASONS for r in reasons) else INSUFFICIENT


def _verify_claim(claim: Any, ctx: _Context, limitations: set[str] | None) -> dict[str, Any]:
    cid = claim.get("id") if isinstance(claim, dict) and isinstance(claim.get("id"), str) else None
    predicate = claim.get("predicate") if isinstance(claim, dict) else None

    def out(reasons: list[str]) -> dict[str, Any]:
        unique = sorted(set(reasons), key=_ORDER.__getitem__)
        return {
            "id": cid,
            "predicate": predicate if isinstance(predicate, str) else None,
            "status": _status(unique),
            "reasons": unique,
        }

    if not isinstance(claim, dict) or set(claim) != _CLAIM_KEYS or not isinstance(cid, str) or not _ID.fullmatch(cid) or not isinstance(predicate, str) or not isinstance(claim["args"], dict):  # fmt: skip
        return out(["invalid_claim_shape"])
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
    elif level not in CLAIM_LEVELS:
        reasons.append("invalid_claim_level")
    elif CLAIM_LEVELS.index(level) > CLAIM_LEVELS.index(ANALYSIS_LEVEL[ctx.op]):
        reasons.append("claim_level_exceeds_analysis")
    if hedge not in HEDGES:
        reasons.append("invalid_hedge")
    # exact result identity
    if claim["result_sha256"] is None:
        reasons.append("result_identity_missing")
    elif claim["result_sha256"] != ctx.sha:
        reasons.append("result_identity_mismatch")
    # argument domain
    ops, keys, kinds = _DOMAIN[predicate]
    bad = _walk_nonfinite(args)
    if bad:
        return out([*reasons, bad])
    if ctx.op not in ops:
        return out([*reasons, "operation_mismatch"])
    if predicate != "data_quality_issue" and set(args) != keys | {"evidence"}:
        return out([*reasons, "invalid_argument"])
    if predicate == "data_quality_issue" and args.get("issue") in _ISSUES:
        if ctx.op not in _ISSUES[args["issue"]][0]:
            return out([*reasons, "operation_mismatch"])
        kinds = _ISSUES[args["issue"]][1]
    ref_reasons, facts = _check_refs(args, kinds, ctx)
    reasons += ref_reasons
    if ref_reasons:
        return out(reasons)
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
        found, n = _clusters(args, ctx)
    elif predicate == "data_quality_issue":
        found, n = _quality(args, facts, ctx)
    else:
        found, n = _undefined(args, ctx)
    reasons += found
    # applicable limitation and small-n hedge
    needed = _REQUIRED_LIMITATION.get(predicate)
    if limitations is not None and needed is not None and needed not in limitations:
        reasons.append("limitation_missing")
    if (
        n is not None
        and n < ctx.small_n
        and hedge in _HEDGE_RANK
        and _HEDGE_RANK[hedge] < _HEDGE_RANK["tentative"]
    ):
        reasons.append("hedge_insufficient_small_n")
    return out(reasons)


def _contradictions(claims: list[Any], results: list[dict[str, Any]]) -> None:
    """Mark claims that disagree about the same subject. A claim already verified is true and is left alone."""
    groups: dict[str, list[int]] = {}
    for i, claim in enumerate(claims):
        if (
            isinstance(claim, dict)
            and isinstance(claim.get("args"), dict)
            and claim.get("predicate") in SUPPORTED_PREDICATES
        ):
            d = _decisive(claim["predicate"], claim["args"])
            if d is not None:
                groups.setdefault(_canon(d[0]), []).append(i)
    for members in groups.values():
        decisive = {
            _canon(_decisive(claims[i]["predicate"], claims[i]["args"])[1]) for i in members
        }  # type: ignore[index]
        if len(decisive) < 2:
            continue
        for i in members:
            if results[i]["status"] != VERIFIED:
                reasons = sorted(
                    {*results[i]["reasons"], "contradictory_claims"}, key=_ORDER.__getitem__
                )
                results[i].update(reasons=reasons, status=_status(reasons))


def _report(
    ctx: _Context, claims: list[dict[str, Any]], document: list[dict[str, Any]] | None
) -> dict[str, Any]:
    statuses = [c["status"] for c in claims] + [d["status"] for d in (document or [])]
    overall = (
        REJECTED if REJECTED in statuses else INSUFFICIENT if INSUFFICIENT in statuses else VERIFIED
    )
    report: dict[str, Any] = {
        "version": VERIFIER_VERSION,
        "operation": ctx.op,
        "result_sha256": ctx.sha,
        "status": overall,
        "claims": claims,
        "rejected": [c["id"] for c in claims if c["status"] == REJECTED],
        "counts": {
            s: sum(1 for c in claims if c["status"] == s)
            for s in (VERIFIED, REJECTED, INSUFFICIENT)
        },
    }
    if document is not None:
        report["document"] = document
    return report


def verify_claims(
    claims: list[Any],
    core: dict[str, Any],
    *,
    result_sha256: str,
    limitations: set[str] | frozenset[str] | None = None,
    small_n: int = SMALL_N,
) -> dict[str, Any]:
    """Verify a batch of typed claims against the trusted Core result. Nothing is repaired or dropped silently.

    ``limitations`` (ids of the limitations the rendering carries) switches on the applicable-limitation check.
    Raises ``EvidenceError`` if ``core`` is not a Core result this layer understands and ``ValueError`` for a
    malformed ``result_sha256``; both describe the trusted input, not a claim.
    """
    ctx = _Context(core, result_sha256, small_n)
    lim = set(limitations) if limitations is not None else None
    results = [_verify_claim(c, ctx, lim) for c in claims]
    seen: set[str] = set()
    for r in results:
        if r["id"] is not None and r["id"] in seen:
            reasons = sorted({*r["reasons"], "duplicate_claim_id"}, key=_ORDER.__getitem__)
            r.update(reasons=reasons, status=_status(reasons))
        if r["id"] is not None:
            seen.add(r["id"])
    _contradictions(claims, results)
    return _report(ctx, results, None)


# --- the existing deterministic documents --------------------------------------------------------------------------


def _ref(fact: dict[str, Any]) -> dict[str, str]:
    return {"id": fact["id"], "kind": fact["kind"], "path": fact["path"]}


def derive_claims(
    doc: dict[str, Any], core: dict[str, Any], *, result_sha256: str, small_n: int = SMALL_N
) -> list[dict[str, Any]]:
    """The typed claims the *shown findings* of an ``axiom.insight/1`` document make, built from the trusted facts.

    This reads what each existing template sentence asserts (a sign, a band, a ranking, a count, an undefined
    value). The hedge of a derived claim is ``tentative`` only when the document itself carries a small-n caveat.
    """
    ctx = _Context(core, result_sha256, small_n)
    shown = {f["evidence"][0] for f in doc.get("findings", []) if isinstance(f, dict) and isinstance(f.get("evidence"), list) and f["evidence"]}  # fmt: skip
    caveat = any(
        isinstance(item, dict) and item.get("id") in _SMALL_N_CAVEATS
        for item in doc.get("limitations", [])
    )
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
        add("association_direction", {**base, "direction": v["sign"]})
        add("association_strength_band", {**base, "strength": v["strength"]})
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
                add(
                    "undefined_value",
                    {"evidence": [_ref(f)], "subject": v["name"], "statistic": stat, "code": None},
                )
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
            {"evidence": [_ref(f)], **scope, "rank": "highest", "keys": [v["hi_key"]]},
            True,
        )
        add(
            "group_ranking",
            {"evidence": [_ref(f)], **scope, "rank": "lowest", "keys": [v["lo_key"]]},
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
            add(
                "cluster_sizes",
                {"evidence": [_ref(f), _ref(s)], "k": f["values"]["k"], "sizes": listed},
            )
    return claims


def _doc_check(name: str, reasons: list[str]) -> dict[str, Any]:
    unique = sorted(set(reasons), key=_ORDER.__getitem__)
    return {"check": name, "status": _status(unique), "reasons": unique}


def _evidence_entry(fact: dict[str, Any]) -> dict[str, Any]:
    return {k: fact[k] for k in ("id", "kind", "path", "columns", "values")}


def verify_document(
    doc: dict[str, Any], core: dict[str, Any], *, result_sha256: str, small_n: int = SMALL_N
) -> dict[str, Any]:
    """Verify an ``axiom.insight/1`` document against the Core result it explains (the regression guard).

    The document's evidence, finding sentences, headline, limitations and hypotheses are compared with what the
    unchanged templates and facts produce from the trusted Core result, every restated value is re-read at its typed
    path, and the claims the findings make are derived and verified independently. A mismatch is reported, never
    corrected. The document is not modified.
    """
    ctx = _Context(core, result_sha256, small_n)
    lang = doc.get("language") if isinstance(doc, dict) else None
    checks: list[dict[str, Any]] = []
    # version, language, operation, identity
    r: list[str] = []
    if doc.get("version") != INSIGHT_VERSION:
        r.append("version_mismatch")
    if lang not in LANGUAGES:
        r.append("language_mismatch")
    if doc.get("operation") != ctx.op:
        r.append("operation_mismatch")
    ident = doc.get("identity") if isinstance(doc.get("identity"), dict) else {}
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
    except (KeyError, TypeError):
        r.append("insight_hash_mismatch")
    checks.append(_doc_check("identity", r))
    if lang not in LANGUAGES:
        return _report(ctx, [], checks)
    # evidence equals the facts rebuilt from the Core result, and every restated value is re-read at its path
    r = []
    expected = [_evidence_entry(f) for f in ctx.fact_list]
    if _canon(doc.get("evidence")) != _canon(expected):
        r.append("evidence_forged")
    for fact in ctx.fact_list:
        r += _restate(fact, ctx)
    checks.append(_doc_check("evidence", r))
    # findings: exact fact, exact sentence, every core fact present
    r = []
    findings = doc.get("findings") if isinstance(doc.get("findings"), list) else []
    seen: list[str] = []
    for item in findings:
        if not isinstance(item, dict) or set(item) != {"id", "text", "evidence", "core"} or not isinstance(item["evidence"], list) or len(item["evidence"]) != 1 or item["evidence"][0] != item["id"]:  # fmt: skip
            r.append("finding_evidence_invalid")
            continue
        fact = ctx.facts.get(item["id"])
        if fact is None or item["id"] in seen or item["core"] is not fact["core"]:
            r.append("finding_evidence_invalid")
            continue
        seen.append(item["id"])
        if item["text"] != render_fact(fact, lang):
            r.append("text_mismatch")
    if not isinstance(doc.get("findings"), list) or any(
        f["core"] and f["id"] not in seen for f in ctx.fact_list
    ):
        r.append("core_finding_missing")
    checks.append(_doc_check("findings", r))
    checks.append(_doc_check("headline", [] if doc.get("headline") == headline(ctx.op, ctx.fact_list, lang) else ["headline_mismatch"]))  # fmt: skip
    # limitations that apply: the fixed ones for the operation, plus truncation and undefined values when they occur
    r = []
    present = {
        i["id"]: i.get("text")
        for i in doc.get("limitations", [])
        if isinstance(i, dict) and "id" in i
    }
    for lid, texts in LIMITATIONS["all"] + LIMITATIONS.get(ctx.op, []):
        if lid not in present:
            r.append("limitation_missing")
        elif present[lid] != texts[lang]:
            r.append("limitation_text_mismatch")
    if ctx.truncated and "l.truncated" not in present:
        r.append("limitation_missing")
    if any(f["kind"] == "relate.association" and f["values"]["undefined"] for f in ctx.fact_list) and "l.undefined" not in present:  # fmt: skip
        r.append("limitation_missing")
    checks.append(_doc_check("limitations", r))
    # hypotheses stay hypotheses: catalogue text, applicable, labelled
    r = []
    context = {c.get("column"): c.get("tag") for c in doc.get("context", []) if isinstance(c, dict)}
    applicable = {h.id for h in applicable_hypotheses(ctx.op, ctx.fact_list, context)}
    for h in doc.get("hypotheses", []):
        entry = HYPOTHESIS_BY_ID.get(h.get("id")) if isinstance(h, dict) else None
        if entry is None or entry.id not in applicable or h.get("text") != entry.text[lang] or h.get("economic") is not entry.economic:  # fmt: skip
            r.append("hypothesis_invalid")
        elif h.get("label") != "hypothesis":
            r.append("hypothesis_mislabelled")
    if any(f.get("id") in HYPOTHESIS_BY_ID for f in findings if isinstance(f, dict)):
        r.append("hypothesis_mislabelled")
    checks.append(_doc_check("hypotheses", r))
    # the claims the findings make
    derived = derive_claims(doc, core, result_sha256=result_sha256, small_n=small_n)
    limits = {i for i in present}
    claims = [_verify_claim(c, ctx, limits) for c in derived]
    return _report(ctx, claims, checks)


__all__ = [
    "ANALYSIS_LEVEL",
    "CLAIM_LEVELS",
    "DEFERRED_PREDICATES",
    "HEDGES",
    "INSUFFICIENT_REASONS",
    "PREDICATES",
    "REASONS",
    "REJECT_REASONS",
    "SMALL_N",
    "SUPPORTED_PREDICATES",
    "VERIFIER_VERSION",
    "band",
    "derive_claims",
    "sign",
    "verify_claims",
    "verify_document",
]
