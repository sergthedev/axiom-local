"""Independent oracle and enumeration helpers for the INT-001B T3 constraint tests.

The oracle decides acceptance from the existing contract only: the strict parser, the canonical
serializer, the semantic validator and the T2 verifier. It shares no code with
``axiom_router.constrain``. Every schema is built in code from (name, kind) pairs; no dataset file,
row, tokenizer or model is read.
"""

from __future__ import annotations

import itertools
import json
from collections.abc import Iterator

from axiom.limits import Limits
from axiom_router.contract import (
    CLARIFY_REASONS,
    OPERATIONS,
    REJECT_REASONS,
    CandidateError,
    candidate_to_json,
    parse_candidate,
)
from axiom_router.schema import SchemaView, project_columns
from axiom_router.semantic import SemanticError, validate_candidate
from axiom_router.understand import Reading, understand
from axiom_router.verdict import READING_BLOCKERS, verify

THREE = (("alpha", "numeric"), ("beta", "numeric"), ("region", "text"))
NUMERIC3 = (("alpha", "numeric"), ("beta", "numeric"), ("gamma", "numeric"))
COLLIDING = (("Gelir", "numeric"), ("gelir", "numeric"), ("region", "text"), ("beta", "numeric"))
TEXT_ONLY = (("region", "text"),)

SMALL = Limits(max_k=3)
TIGHT = Limits(max_k=3, max_columns=2, max_cluster_features=1)


def view(columns) -> SchemaView:
    return project_columns(list(columns))


def read(text: str, schema: SchemaView, limits: Limits) -> Reading:
    return understand(text, schema, limits=limits)


def oracle_accepts(text: str, schema: SchemaView, reading: Reading, limits: Limits) -> bool:
    """The documented acceptance rule, evaluated with the existing contract and verifier."""
    try:
        cand = parse_candidate(text)
    except CandidateError:
        return False
    if candidate_to_json(cand) != text:
        return False  # outside the canonical subset
    try:
        validate_candidate(cand, schema, limits)
    except SemanticError:
        return False
    if cand.action != "PLAN":
        return True  # abstention is always available
    op = cand.operation
    if reading.refusal_cues or not reading.feasibility[op]:
        return False
    if set(reading.missing) & set(READING_BLOCKERS):
        return False  # review revision (PR #39): a blocked reading admits no plan
    if op == "cluster" and reading.k.status not in ("stated", "absent"):
        return False
    if op == "relate" and reading.method.status not in ("stated", "absent"):
        return False
    verdict = verify(cand, reading, schema, route="model", limits=limits)
    return all(check.result != "fail" for check in verdict.checks)


def _dump(fields: dict) -> str:
    return json.dumps({"version": "axiom.candidate/1", **fields}, separators=(",", ":"))


def _lists(ids: list[str], max_len: int) -> Iterator[list[str]]:
    for n in range(1, min(max_len, len(ids)) + 1):
        for perm in itertools.permutations(ids, n):
            yield list(perm)


def universe(n_columns: int, max_k: int) -> list[str]:
    """Every canonical candidate over ids c1..c(n+1) (one id beyond the schema) and k in 0..max_k+2.

    Built from the contract's vocabularies by brute force, independently of the automaton; only
    strings that the strict parser accepts are kept, in canonical form.
    """
    ids = [f"c{i}" for i in range(1, n_columns + 2)]
    raw: list[dict] = []
    for cols in _lists(ids, len(ids)):
        raw.append({"action": "PLAN", "operation": "inspect", "columns": cols})
        for k in range(0, max_k + 3):
            raw.append({"action": "PLAN", "operation": "cluster", "features": cols, "k": k})
    for x, y in itertools.product(ids, ids):
        for method in ("pearson", "spearman"):
            raw.append({"action": "PLAN", "operation": "relate", "x": x, "y": y, "method": method})
        raw.append({"action": "PLAN", "operation": "compare", "group_by": x, "measure": y})
    hint_lists = [None, *_lists(ids, 8)]
    for reason in CLARIFY_REASONS:
        for op in (None, *OPERATIONS):
            for cols in hint_lists:
                fields: dict = {"action": "CLARIFY", "reason": reason}
                if op is not None:
                    fields["operation"] = op
                if cols is not None:
                    fields["columns"] = cols
                raw.append(fields)
    for reason in REJECT_REASONS:
        raw.append({"action": "REJECT", "reason": reason})
    out = []
    for fields in raw:
        try:
            out.append(candidate_to_json(parse_candidate(_dump(fields))))
        except CandidateError:
            continue
    assert len(set(out)) == len(out)
    return out


def enumerate_language(grammar, cap: int = 200_000) -> list[str]:
    """Every string the automaton accepts (depth-first over allowed characters).

    Fails if a live prefix has no allowed character and is not accepting (a dead end), or if an
    accepting state allows any further character.
    """
    out: list[str] = []
    stack = [(grammar.start, "")]
    while stack:
        state, prefix = stack.pop()
        allowed = grammar.allowed_chars(state)
        if grammar.is_accepting(state):
            assert allowed == (), prefix
            out.append(prefix)
            continue
        assert allowed, f"dead end after {prefix!r}"
        for ch in allowed:
            stack.append((grammar.step(state, ch), prefix + ch))
        assert len(out) < cap
    return sorted(out)
