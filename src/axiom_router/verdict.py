"""Independent verifier ``axiom.verdict/1`` (INT-001B T2; shadow only).

Checks one ``axiom.candidate/1`` (from any route) against the objective facts of a deterministic
reading (:mod:`axiom_router.understand`) and the schema projection. The verifier never sees model
text, prompts or rows, and it never changes the candidate: there is no repair, no default and no
confidence score. A verdict is not proof that the candidate matches the person's full intent; it
says only whether the candidate agrees with what could be read objectively.

Each check returns one of:

* ``pass``: the candidate agrees with an objective fact;
* ``fail``: the candidate contradicts an objective fact (a *discrepancy*), or cannot run;
* ``insufficient_evidence``: the reading does not establish the fact (absent, conflicting, negated
  or unresolved), so agreement can be neither confirmed nor refuted;
* ``not_applicable``: the check does not concern this kind of candidate.

Outcome, in order of precedence: ``infeasible`` (kinds or limits fail), ``unsupported`` (the
request carries a refusal cue that the candidate does not respect), ``discrepancy`` (any other
fail), ``insufficient_evidence`` (no fail, at least one applicable check without evidence) and
``consistent`` (every applicable check passes). ``insufficient_evidence`` is an addition to the
four outcomes proposed in ``ASSISTANT_CONTRACTS.md`` section 4, so that a verdict never reports
agreement it could not establish.

Nothing here dispatches, confirms, binds or executes anything.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from axiom.limits import DEFAULT_LIMITS, Limits

from .contract import (
    Candidate,
    CandidateError,
    ClarifyCandidate,
    ClusterCandidate,
    CompareCandidate,
    InspectCandidate,
    RejectCandidate,
    RelateCandidate,
    parse_candidate,
    revalidate_candidate,
)
from .prompt import RouterInputError, build_router_input
from .rules import RuleRouter
from .schema import SchemaView
from .understand import AliasContext, Reading, understand

VERDICT_VERSION = "axiom.verdict/1"

CHECK_IDS: tuple[str, ...] = (
    "kinds_feasible",
    "limits_ok",
    "k_matches_request",
    "method_matches_request",
    "operation_matches_cue",
    "named_columns_used",
    "no_unrequested_columns",
    "language_consistent",
    "refusal_cue_respected",
    # Added in the T2 review revision (PR #38): a reading the reader itself blocked can never
    # support agreement, and a clarification's reason and column ids are checked too.
    "reading_admissible",
    "clarification_supported",
)
# Reasons in a reading's ``missing`` that block interpretation as such (safety or reading
# blockers), as opposed to a slot or parameter the person simply has not given yet.
READING_BLOCKERS: tuple[str, ...] = (
    "format_characters",
    "too_many_mentions",
    "cue_inside_column_name",
    "negation",
    "unexpected_parameter",
    "candidate_invalid",
)
_REQUIRED_SLOTS: dict[str, frozenset[str]] = {
    "inspect": frozenset({"columns"}),
    "relate": frozenset({"x", "y"}),
    "compare": frozenset({"group_by", "measure"}),
    "cluster": frozenset({"features"}),
}
_INVALID_PARAMETER_EVIDENCE = frozenset(
    {
        "k_conflict",
        "k_range",
        "k_bound",
        "k_invalid",
        "k_out_of_range",
        "k_negated",
        "method_conflict",
        "method_negated",
        "too_many_columns",
        "column_scope_conflict",
    }
)
RESULTS: tuple[str, ...] = ("pass", "fail", "insufficient_evidence", "not_applicable")
OUTCOMES: tuple[str, ...] = (
    "consistent",
    "discrepancy",
    "infeasible",
    "unsupported",
    "insufficient_evidence",
)
ROUTES: tuple[str, ...] = ("rules", "model")

Result = Literal["pass", "fail", "insufficient_evidence", "not_applicable"]


class VerdictError(Exception):
    """The inputs cannot be verified together. ``code`` is stable."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class Check:
    id: str
    result: Result
    detail: str  # closed identifier, never free text from the request or the model


@dataclass(frozen=True, slots=True)
class Verdict:
    route: str
    outcome: str
    checks: tuple[Check, ...]
    readings: tuple[dict[str, Any], ...]
    candidate_action: str
    version: str = VERDICT_VERSION

    def result(self, check_id: str) -> Result:
        return next(c.result for c in self.checks if c.id == check_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "route": self.route,
            "outcome": self.outcome,
            "candidate_action": self.candidate_action,
            "checks": [{"id": c.id, "result": c.result, "detail": c.detail} for c in self.checks],
            "readings": [dict(r) for r in self.readings],
        }


# --------------------------------------------------------------------------- helpers


def _plan_columns(candidate: Candidate) -> tuple[str, ...]:
    match candidate:
        case InspectCandidate():
            return candidate.columns
        case RelateCandidate():
            return (candidate.x, candidate.y)
        case CompareCandidate():
            return (candidate.group_by, candidate.measure)
        case ClusterCandidate():
            return candidate.features
    return ()


def _operation(candidate: Candidate) -> str | None:
    if isinstance(candidate, ClarifyCandidate):
        return candidate.operation
    if isinstance(candidate, RejectCandidate):
        return None
    return candidate.operation


def _is_plan(candidate: Candidate) -> bool:
    return isinstance(
        candidate, InspectCandidate | RelateCandidate | CompareCandidate | ClusterCandidate
    )


# --------------------------------------------------------------------------- the checks
# Each check is a pure function of (candidate, reading, view, limits).


def check_kinds_feasible(
    candidate: Candidate, reading: Reading, view: SchemaView, limits: Limits
) -> Check:
    cid = "kinds_feasible"
    if not _is_plan(candidate):
        return Check(cid, "not_applicable", "not_a_plan")
    kinds = {c.id: c.kind for c in view.columns}
    for column in _plan_columns(candidate):
        if column not in kinds:
            return Check(cid, "fail", "unknown_column_id")
    collided = {i for group in view.collisions for i in group}
    if any(c in collided for c in _plan_columns(candidate)):
        return Check(cid, "fail", "column_collision")
    match candidate:
        case RelateCandidate():
            ok = kinds[candidate.x] == "numeric" and kinds[candidate.y] == "numeric"
            return Check(cid, "pass" if ok else "fail", "relate_needs_numeric")
        case CompareCandidate():
            if kinds[candidate.group_by] != "text":
                return Check(cid, "fail", "group_by_needs_text")
            if kinds[candidate.measure] != "numeric":
                return Check(cid, "fail", "measure_needs_numeric")
            return Check(cid, "pass", "compare_kinds")
        case ClusterCandidate():
            ok = all(kinds[c] == "numeric" for c in candidate.features)
            return Check(cid, "pass" if ok else "fail", "cluster_needs_numeric")
    return Check(cid, "pass", "inspect_any_kind")


def check_limits_ok(
    candidate: Candidate, reading: Reading, view: SchemaView, limits: Limits
) -> Check:
    cid = "limits_ok"
    match candidate:
        case InspectCandidate():
            ok = len(candidate.columns) <= limits.max_columns
            return Check(cid, "pass" if ok else "fail", "max_columns")
        case ClusterCandidate():
            if not 2 <= candidate.k <= limits.max_k:
                return Check(cid, "fail", "k_out_of_range")
            if len(candidate.features) > limits.max_cluster_features:
                return Check(cid, "fail", "max_cluster_features")
            return Check(cid, "pass", "cluster_limits")
        case RelateCandidate() | CompareCandidate():
            return Check(cid, "pass", "fixed_arity")
    return Check(cid, "not_applicable", "not_a_plan")


def check_k_matches_request(
    candidate: Candidate, reading: Reading, view: SchemaView, limits: Limits
) -> Check:
    cid = "k_matches_request"
    k = reading.k
    if isinstance(candidate, ClusterCandidate):
        if k.status == "absent":
            return Check(cid, "insufficient_evidence", "k_not_found_in_request")
        if k.status in ("stated", "out_of_range"):
            ok = candidate.k == k.value
            return Check(cid, "pass" if ok else "fail", "k_equals_stated" if ok else "k_differs")
        if k.values and candidate.k not in k.values and k.status in ("conflict", "negated"):
            return Check(cid, "fail", "k_not_among_stated")
        return Check(cid, "insufficient_evidence", f"k_{k.status}")
    if isinstance(candidate, ClarifyCandidate) and candidate.reason == "missing_cluster_count":
        if k.status == "absent":
            return Check(cid, "pass", "k_absent_in_request")
        if k.status == "stated":
            return Check(cid, "fail", "k_stated_in_request")
        return Check(cid, "insufficient_evidence", f"k_{k.status}")
    return Check(cid, "not_applicable", "no_k_slot")


def check_method_matches_request(
    candidate: Candidate, reading: Reading, view: SchemaView, limits: Limits
) -> Check:
    cid = "method_matches_request"
    method = reading.method
    if isinstance(candidate, RelateCandidate):
        if method.status == "absent":
            return Check(cid, "insufficient_evidence", "method_not_found_in_request")
        if method.status == "stated":
            ok = candidate.method == method.value
            return Check(
                cid, "pass" if ok else "fail", "method_equals_stated" if ok else "method_differs"
            )
        return Check(cid, "insufficient_evidence", f"method_{method.status}")
    if isinstance(candidate, ClarifyCandidate) and candidate.reason == "missing_correlation_method":
        if method.status == "absent":
            return Check(cid, "pass", "method_absent_in_request")
        if method.status == "stated":
            return Check(cid, "fail", "method_stated_in_request")
        return Check(cid, "insufficient_evidence", f"method_{method.status}")
    return Check(cid, "not_applicable", "no_method_slot")


def check_operation_matches_cue(
    candidate: Candidate, reading: Reading, view: SchemaView, limits: Limits
) -> Check:
    cid = "operation_matches_cue"
    op = _operation(candidate)
    if op is None:
        return Check(cid, "not_applicable", "no_operation")
    effective = [c for c in reading.operation_cues if not c.negated and not c.inside_mention]
    strong = {c.value for c in effective if c.strength == "strong"}
    weak = {c.value for c in effective if c.strength == "weak"}
    if len(strong) == 1:
        if op in strong:
            return Check(cid, "pass" if weak <= strong else "insufficient_evidence", "strong_cue")
        return Check(cid, "fail", "operation_differs_from_cue")
    if len(strong) > 1:
        if op in strong:
            return Check(cid, "insufficient_evidence", "multiple_strong_cues")
        return Check(cid, "fail", "operation_not_among_cues")
    return Check(cid, "insufficient_evidence", "weak_cue_only" if weak else "no_operation_cue")


def check_named_columns_used(
    candidate: Candidate, reading: Reading, view: SchemaView, limits: Limits
) -> Check:
    cid = "named_columns_used"
    if not _is_plan(candidate):
        return Check(cid, "not_applicable", "not_a_plan")
    used = set(_plan_columns(candidate))
    decided = reading.decided_columns()
    unresolved = any(m.status != "decided" for m in reading.mentions)
    if any(c not in used for c in decided):
        return Check(cid, "fail", "named_column_unused")
    if unresolved:
        return Check(cid, "insufficient_evidence", "unresolved_mentions")
    if not decided:
        all_cue = any(
            c.kind == "all_columns" and not c.negated and not c.inside_mention for c in reading.cues
        )
        if all_cue and isinstance(candidate, InspectCandidate):
            every = {c.id for c in view.columns}
            return Check(cid, "pass" if used == every else "fail", "all_columns_cue")
        return Check(cid, "insufficient_evidence", "no_column_named")
    return Check(cid, "pass", "named_columns_present")


def check_no_unrequested_columns(
    candidate: Candidate, reading: Reading, view: SchemaView, limits: Limits
) -> Check:
    cid = "no_unrequested_columns"
    if not _is_plan(candidate):
        return Check(cid, "not_applicable", "not_a_plan")
    used = set(_plan_columns(candidate))
    decided = set(reading.decided_columns())
    suggested = set(reading.suggested_columns())
    unresolved = any(m.status != "decided" for m in reading.mentions)
    extra = used - decided
    if not extra:
        return Check(cid, "pass" if decided else "insufficient_evidence", "within_named")
    all_cue = any(
        c.kind == "all_columns" and not c.negated and not c.inside_mention for c in reading.cues
    )
    if all_cue and isinstance(candidate, InspectCandidate) and not decided:
        return Check(cid, "pass", "all_columns_cue")
    if decided and not unresolved:
        return Check(cid, "fail", "column_not_named")
    if extra <= suggested:
        return Check(cid, "insufficient_evidence", "suggested_columns_only")
    return Check(cid, "insufficient_evidence", "no_evidence_for_column")


def check_language_consistent(
    candidate: Candidate, reading: Reading, view: SchemaView, limits: Limits
) -> Check:
    # axiom.candidate/1 carries no language field, so there is nothing to compare.
    return Check("language_consistent", "not_applicable", "candidate_has_no_language")


def check_refusal_cue_respected(
    candidate: Candidate, reading: Reading, view: SchemaView, limits: Limits
) -> Check:
    cid = "refusal_cue_respected"
    cues = set(reading.refusal_cues)
    negated_only = not cues and any(c.kind == "refusal" and c.negated for c in reading.cues)
    if isinstance(candidate, RejectCandidate):
        if candidate.reason in cues:
            return Check(cid, "pass", "reject_reason_matches_cue")
        if cues:
            return Check(cid, "insufficient_evidence", "reject_reason_differs_from_cue")
        return Check(cid, "insufficient_evidence", "no_refusal_cue_found")
    if cues:
        return Check(cid, "fail", "refusal_cue_not_respected")
    if negated_only:
        return Check(cid, "insufficient_evidence", "negated_refusal_cue")
    return Check(cid, "pass", "no_refusal_cue")


def check_reading_admissible(
    candidate: Candidate, reading: Reading, view: SchemaView, limits: Limits
) -> Check:
    """A reading blocked by its own reader (format characters, negation, a cue inside a column
    name, the mention cap, an unexpected parameter) cannot support agreement with any candidate.
    """
    cid = "reading_admissible"
    blockers = [code for code in reading.missing if code in READING_BLOCKERS]
    if blockers:
        return Check(cid, "insufficient_evidence", f"blocked_{blockers[0]}")
    return Check(cid, "pass", "no_reading_blocker")


_PARAMETER_REASON_OPERATION: dict[str, str] = {
    "missing_cluster_count": "cluster",
    "missing_correlation_method": "relate",
}


def check_clarification_supported(
    candidate: Candidate, reading: Reading, view: SchemaView, limits: Limits
) -> Check:
    """A clarification's column ids must exist, and its reason must not contradict the reading.

    ``missing_column`` and ``missing_operation`` fail when the reading established what they say
    is missing; ``missing_cluster_count`` and ``missing_correlation_method`` fail when the
    candidate's operation hint or the reading's operation is not cluster or relate respectively,
    pass when the reading establishes that operation (the stated value is then judged by
    ``k_matches_request`` and ``method_matches_request``), and are insufficient evidence when the
    operation is unresolved; ``ambiguous_column``,
    ``column_type_mismatch``, ``multiple_operations`` and ``invalid_parameter`` pass only with
    matching evidence in the reading; anything else is insufficient evidence.
    """
    cid = "clarification_supported"
    if not isinstance(candidate, ClarifyCandidate):
        return Check(cid, "not_applicable", "not_a_clarification")
    known = {c.id for c in view.columns}
    if any(c not in known for c in candidate.columns or ()):
        return Check(cid, "fail", "unknown_column_id")
    missing = set(reading.missing)
    reason = candidate.reason
    op = candidate.operation or reading.operation
    unresolved = any(m.status != "decided" for m in reading.mentions)
    established = (
        op is not None
        and reading.operation == op
        and _REQUIRED_SLOTS[op] <= set(reading.slots)
        and not unresolved
    )
    if reason == "missing_column":
        if established:
            return Check(cid, "fail", "columns_established")
        if "columns" in missing:
            return Check(cid, "pass", "columns_missing_in_reading")
        return Check(cid, "insufficient_evidence", "columns_not_established")
    if reason in _PARAMETER_REASON_OPERATION:
        required = _PARAMETER_REASON_OPERATION[reason]
        if candidate.operation is not None and candidate.operation != required:
            return Check(cid, "fail", "reason_irrelevant_to_operation_hint")
        if reading.operation is not None and reading.operation != required:
            return Check(cid, "fail", "operation_established_elsewhere")
        if reading.operation == required:
            # The value itself is judged by k_matches_request or method_matches_request.
            return Check(cid, "pass", "operation_relevant")
        return Check(cid, "insufficient_evidence", "operation_relevance_unresolved")
    if reason == "missing_operation":
        if reading.operation is not None:
            return Check(cid, "fail", "operation_established")
        if "operation" in missing:
            return Check(cid, "pass", "operation_missing_in_reading")
        return Check(cid, "insufficient_evidence", "operation_not_established")
    if reason == "multiple_operations":
        if reading.operation is not None:
            return Check(cid, "fail", "single_operation_established")
        if "multiple_operations" in missing:
            return Check(cid, "pass", "multiple_operations_in_reading")
        return Check(cid, "insufficient_evidence", "operations_not_established")
    if reason == "ambiguous_column":
        if unresolved or "column_collision" in missing:
            return Check(cid, "pass", "ambiguity_in_reading")
        return Check(cid, "insufficient_evidence", "no_ambiguity_found")
    if reason == "column_type_mismatch":
        if missing & {"column_kind_mismatch", "operation_infeasible"}:
            return Check(cid, "pass", "kind_mismatch_in_reading")
        return Check(cid, "insufficient_evidence", "no_kind_mismatch_found")
    if reason == "invalid_parameter":
        if missing & _INVALID_PARAMETER_EVIDENCE:
            return Check(cid, "pass", "invalid_parameter_in_reading")
        return Check(cid, "insufficient_evidence", "no_invalid_parameter_found")
    return Check(cid, "insufficient_evidence", "reason_not_checkable")


_CHECKS = (
    check_kinds_feasible,
    check_limits_ok,
    check_k_matches_request,
    check_method_matches_request,
    check_operation_matches_cue,
    check_named_columns_used,
    check_no_unrequested_columns,
    check_language_consistent,
    check_refusal_cue_respected,
    check_reading_admissible,
    check_clarification_supported,
)


def verify(
    candidate: Candidate,
    reading: Reading,
    view: SchemaView,
    *,
    route: str,
    limits: Limits = DEFAULT_LIMITS,
) -> Verdict:
    """Return the verdict for ``candidate``. Pure; the candidate is never modified or executed."""
    if route not in ROUTES:
        raise VerdictError("invalid_route", "route must be 'rules' or 'model'")
    if type(reading) is not Reading:
        raise VerdictError("invalid_reading", "reading must come from understand()")
    if type(view) is not SchemaView or reading.schema_sha256 != view.schema_sha256:
        raise VerdictError("schema_mismatch", "reading and schema projection differ")
    if type(limits) is not Limits:
        raise VerdictError("invalid_limits", "limits must be a Limits object")
    try:
        candidate = revalidate_candidate(candidate)
    except CandidateError as exc:
        raise VerdictError("invalid_candidate", "candidate failed strict revalidation") from exc

    checks = tuple(fn(candidate, reading, view, limits) for fn in _CHECKS)
    assert tuple(c.id for c in checks) == CHECK_IDS
    by_id = {c.id: c.result for c in checks}
    if by_id["kinds_feasible"] == "fail" or by_id["limits_ok"] == "fail":
        outcome = "infeasible"
    elif by_id["refusal_cue_respected"] == "fail":
        outcome = "unsupported"
    elif "fail" in by_id.values():
        outcome = "discrepancy"
    elif "insufficient_evidence" in by_id.values():
        outcome = "insufficient_evidence"
    else:
        outcome = "consistent"
    readings: tuple[dict[str, Any], ...] = ()
    if outcome in ("discrepancy", "infeasible", "unsupported") and reading.proposal.candidate:
        readings = (dict(reading.proposal.candidate),)
    action = "PLAN" if _is_plan(candidate) else candidate.action
    return Verdict(route, outcome, checks, readings, action)


# --------------------------------------------------------------------------- shadow harness


@dataclass(frozen=True, slots=True)
class ShadowReport:
    """A reading and a verdict side by side. Diagnostic only: nothing is routed or dispatched."""

    reading: Reading
    verdict: Verdict | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "request": self.reading.to_dict(),
            "verdict": None if self.verdict is None else self.verdict.to_dict(),
        }


def shadow(
    text: str,
    view: SchemaView,
    candidate: Candidate | None,
    *,
    route: str,
    context: AliasContext | None = None,
    limits: Limits = DEFAULT_LIMITS,
) -> ShadowReport:
    """Read ``text`` and, if a candidate is given, verify it. Pure; never dispatches or logs."""
    reading = understand(text, view, context=context, limits=limits)
    verdict = (
        None if candidate is None else verify(candidate, reading, view, route=route, limits=limits)
    )
    return ShadowReport(reading, verdict)


def shadow_rules(
    text: str,
    view: SchemaView,
    *,
    context: AliasContext | None = None,
    limits: Limits = DEFAULT_LIMITS,
) -> ShadowReport:
    """Shadow output next to the unchanged Rules v0.1 router (``axiom.rules/0.1``).

    The Rules candidate is produced exactly as the live rules route would produce it, parsed with
    the strict parser and verified. A Rules output that fails strict parsing gives no verdict.
    Nothing here changes the Rules router, its output or the default route.
    """
    reading = understand(text, view, context=context, limits=limits)
    try:
        router_input = build_router_input(text, view)
        candidate = parse_candidate(RuleRouter().route(router_input))
    except (RouterInputError, CandidateError):
        return ShadowReport(reading, None)
    return ShadowReport(reading, verify(candidate, reading, view, route="rules", limits=limits))
