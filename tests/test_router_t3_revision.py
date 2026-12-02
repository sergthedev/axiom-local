"""INT-001B T3 review revision (Technical Lead, PR #39 comment 7302591700).

Decision 2: when the T2 reading carries any code of the reviewed verifier's ``READING_BLOCKERS``,
the grammar admits no PLAN at all; every CLARIFY and REJECT path stays completable, end of sequence
is unchanged, refusal keeps its priority, and ordinary missing or unresolved facts are not blockers.

Written before the fix. Invented fixtures only; no model, tokenizer or pack.
"""

from __future__ import annotations

import pytest

from _constrain_helpers import SMALL, THREE, oracle_accepts, read, view
from axiom_router import constrain
from axiom_router.constrain import TokenMask, build_grammar, token_vocabulary
from axiom_router.contract import CLARIFY_REASONS, OPERATIONS, REJECT_REASONS
from axiom_router.schema import project_columns
from axiom_router.understand import MAX_MENTIONS, understand
from axiom_router.verdict import READING_BLOCKERS

HEAD = '{"version":"axiom.candidate/1","action":'
EOS = 0

CAP_SCHEMA = project_columns([(f"w{i}x", "numeric") for i in range(64)])
CAP_TEXT = (
    "summarize "
    + " ".join(f"w{i}x" for i in range(64))
    + " "
    + " ".join(f"w{i}xs" for i in range(10))
)
NAME_SCHEMA = project_columns([("k=9", "numeric"), ("beta", "numeric"), ("region", "text")])


def _natural(schema, text):
    return schema, read(text, schema, SMALL)


COLLIDING_SCHEMA = project_columns(
    [("Gelir", "numeric"), ("gelir", "numeric"), ("region", "text"), ("beta", "numeric")]
)


BLOCKED = [
    ("format_characters", lambda: _natural(view(THREE), "summarize alpha​")),
    ("format_characters", lambda: _natural(view(THREE), "summarize ‮alpha")),
    ("negation", lambda: _natural(view(THREE), "summarize alpha without beta")),
    ("negation", lambda: _natural(view(THREE), "do not cluster alpha into 3 clusters")),
    ("negation", lambda: _natural(view(THREE), "correlation of alpha and beta, not pearson")),
    ("cue_inside_column_name", lambda: _natural(NAME_SCHEMA, "summarize k=9 and beta")),
    ("too_many_mentions", lambda: (CAP_SCHEMA, understand(CAP_TEXT, CAP_SCHEMA, limits=SMALL))),
    ("unexpected_parameter", lambda: _natural(view(THREE), "summarize alpha, k=3")),
    ("unexpected_parameter", lambda: _natural(view(THREE), "summarize alpha k=2")),
    # reached naturally: the all-columns Inspect candidate names collided columns, which the
    # validator rejects, so the T2 reader reports candidate_invalid (no synthetic fixture needed)
    ("candidate_invalid", lambda: _natural(COLLIDING_SCHEMA, "summarize all columns")),
]


def _vocab():
    tokens = {1 + i: bytes([b]) for i, b in enumerate(range(0x20, 0x7F))}
    tokens[500] = b'"PLAN"'
    tokens[501] = b'"PLAN","operation":"inspect","columns":["c1"]}'
    tokens[502] = b'"REJECT","reason":"out_of_scope"}'
    tokens[503] = b'"CLARIFY"'
    return token_vocabulary(tokens, EOS)


@pytest.mark.parametrize(
    ("blocker", "make"), BLOCKED, ids=[f"{b}-{i}" for i, (b, _) in enumerate(BLOCKED)]
)
def test_a_blocked_reading_admits_no_plan(blocker, make) -> None:
    schema, reading = make()
    assert blocker in reading.missing and blocker in READING_BLOCKERS
    if blocker == "too_many_mentions":
        assert len(reading.mentions) == MAX_MENTIONS
    grammar = build_grammar(schema, reading, limits=SMALL)
    assert grammar.plan_operations == ()
    expected = "refusal_cue" if reading.refusal_cues else "reading_blocked"
    assert grammar.facts["excluded_operations"] == {op: expected for op in OPERATIONS}
    assert blocker in grammar.facts["reading_blockers"]
    # character level: no PLAN prefix is live
    assert not grammar.is_live_prefix(HEAD + '"P')
    assert all("PLAN" not in b for b in grammar.branch_names)
    for op in OPERATIONS:
        plan = HEAD + f'"PLAN","operation":"{op}"'
        assert not grammar.is_live_prefix(plan)
    # abstention stays complete
    for reason in CLARIFY_REASONS:
        assert grammar.accepts(HEAD + f'"CLARIFY","reason":"{reason}"}}')
        assert grammar.accepts(HEAD + f'"CLARIFY","reason":"{reason}","operation":"cluster"}}')
        assert grammar.accepts(
            HEAD + f'"CLARIFY","reason":"{reason}","columns":["{schema.columns[0].id}"]}}'
        )
    for reason in REJECT_REASONS:
        assert grammar.accepts(HEAD + f'"REJECT","reason":"{reason}"}}')
    # token level: no PLAN token, end of sequence only after completion
    mask = TokenMask(grammar, _vocab())
    by = {data: tid for tid, data in mask.vocabulary.tokens}
    state = mask.start()
    for ch in HEAD:
        assert EOS not in mask.allowed(state)
        state = mask.advance(state, by[ch.encode()])
    allowed = set(mask.allowed(state))
    assert (
        by[b'"PLAN"'] not in allowed
        and by[b'"PLAN","operation":"inspect","columns":["c1"]}'] not in allowed
    )
    assert by[b'"CLARIFY"'] in allowed and by[b'"REJECT","reason":"out_of_scope"}'] in allowed
    assert EOS not in allowed
    state = mask.advance(state, by[b'"REJECT","reason":"out_of_scope"}'])
    assert mask.allowed(state) == (EOS,)
    assert mask.advance(state, EOS).finished


def test_the_policy_uses_the_reviewed_verifier_blocker_set() -> None:
    assert constrain.READING_BLOCKERS is READING_BLOCKERS
    assert constrain.EXCLUSION_REASONS == (
        "refusal_cue",
        "reading_blocked",
        "infeasible",
        "operation_cue",
        "k_unclear",
        "method_unclear",
        "no_feasible_slots",
    )


def test_refusal_keeps_priority_over_a_blocker() -> None:
    schema = view(THREE)
    reading = read(
        "predict alpha next year, then summarize beta and region without alpha", schema, SMALL
    )
    assert reading.refusal_cues and "negation" in reading.missing
    grammar = build_grammar(schema, reading, limits=SMALL)
    assert set(grammar.facts["excluded_operations"].values()) == {"refusal_cue"}
    assert grammar.facts["reading_blockers"] == ["negation"]
    assert grammar.accepts(HEAD + '"REJECT","reason":"forecasting"}')


def test_blocker_facts_hold_closed_codes_only() -> None:
    schema = view(THREE)
    reading = read("summarize alpha SECRETWORD without beta", schema, SMALL)
    facts = build_grammar(schema, reading, limits=SMALL).facts
    assert set(facts["reading_blockers"]) <= set(READING_BLOCKERS)
    assert "SECRETWORD" not in repr(facts)


@pytest.mark.parametrize(
    ("text", "op"),
    [
        ("summarize alphas", "inspect"),  # unresolved suggestion: not a blocker
        ("summarize", "inspect"),  # missing columns
        ("correlation of alpha and beta", "relate"),  # absent method
        ("cluster alpha and beta", "cluster"),  # absent k
        ("cluster alpha and beta into 3 clusters", "cluster"),  # clear
        ("compare beta by region", "compare"),  # clear
        ("hello", "inspect"),  # no operation cue
    ],
)
def test_controls_ordinary_missing_or_unresolved_facts_still_admit_plans(text, op) -> None:
    schema = view(THREE)
    reading = read(text, schema, SMALL)
    assert not set(reading.missing) & set(READING_BLOCKERS)
    grammar = build_grammar(schema, reading, limits=SMALL)
    assert op in grammar.plan_operations
    assert grammar.facts["reading_blockers"] == []
    assert grammar.is_live_prefix(HEAD + f'"PLAN","operation":"{op}"')


def test_recorded_request_shapes_are_not_blocked() -> None:
    from _understand_fixtures import MACRO_SHAPE, PROVINCES_SHAPE, REQUEST_1, REQUEST_3

    for shape, text, op in (
        (MACRO_SHAPE, REQUEST_1, "relate"),
        (PROVINCES_SHAPE, REQUEST_3, "cluster"),
    ):
        schema = project_columns(list(shape))
        reading = understand(text, schema)
        assert not set(reading.missing) & set(READING_BLOCKERS)
        assert op in build_grammar(schema, reading).plan_operations


def test_the_oracle_states_the_blocker_policy() -> None:
    schema, reading = _natural(view(THREE), "summarize alpha without beta")
    plan = HEAD + '"PLAN","operation":"inspect","columns":["c1","c2"]}'
    assert not oracle_accepts(plan, schema, reading, SMALL)
    assert oracle_accepts(HEAD + '"CLARIFY","reason":"invalid_parameter"}', schema, reading, SMALL)
