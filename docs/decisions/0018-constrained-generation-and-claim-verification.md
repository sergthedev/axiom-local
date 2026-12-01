# ADR 0018: Schema-conditioned constrained generation and claim verification

- Status: Accepted as a bounded design decision (Issue #31, INT-001B T1, 2026-11-30). **Not a runtime authorization**: no mask, logits processor or worker change exists or is approved. Originally proposed in INT-001A.
- Date: 2026-11-30
- Issue / PR: Issues #27 and #28 (INT-001A); documentation-only draft PR targeting `feat/studio-005-product-excellence`
- Builds on ADR 0009 (candidate contract) and ADR 0015 (Insights); implements the model-facing half of ADR 0017

## Context

The worker passes no logits processor, so the model can emit any string and the validator rejects it afterwards.
EXP-009 recorded 133 invalid-JSON outputs (0.6B) and 79 schema-invalid outputs (1.7B); EXP-010 recorded 28 invalid-JSON
outputs and 8 at the 256-token cap. Infeasible slots (a group-by on a numeric column; Compare with no text column) and
unread explicit parameters are decidable from the schema and the request without a model. The installed mlx-lm exposes
`logits_processors` on `generate_step` and `stream_generate` (REF-048). Published work shows constrained decoding can
enforce a grammar (REF-055, REF-056) but that format restriction can lower reasoning accuracy (REF-058), so the effect on
semantic quality must be measured, not assumed.

## Alternatives considered

1. **Hand-written finite-state mask** over the candidate grammar and the schema's ids, via `logits_processors`. No
   dependency; the grammar is small (ADR 0009's exact key set).
2. **llguidance** (MIT, abi3 macOS arm64 wheel, no required dependencies; REF-051). Fallback if the hand-written mask
   proves inadequate. Needs the owner's dependency approval.
3. **xgrammar** (requires torch; REF-052). Rejected: size and ADR 0012's optional environment.
4. **llama.cpp GBNF** (REF-053). Requires a different runtime; rejected for the current stack.
5. **Outlines mlx-lm integration** (REF-054). Considered; adds a dependency for a grammar small enough to hand-write.
6. **Retry and repair** of invalid output. Rejected; ADR 0015 already forbids repair.

## Decision

1. **Mask derived from the schema projection** (`axiom.schema-view/1`): operation values from the supported set,
   `Compare` absent when the schema has no text column, `group_by` only text ids, `x`, `y`, `measure`, `features` only
   numeric ids, `k` within Core limits, reason codes from the ADR 0009 list. Invalid prefixes are unreachable, so
   structural validity is a property of construction.
2. **The validator stays.** The mask is defence in depth; `validate_candidate`, the Guard and the confirmation flow are
   unchanged and still run on every candidate.
3. **Enumeration tests first.** Before any model run, tests enumerate the mask on synthetic schemas with a tokenizer file
   only and show every string it admits passes `validate_candidate` or is a defined rejection. The gate "structural
   validity at least 99 % by construction" is verified by enumeration, not by sampling.
4. **Measure the cost.** A pre-registered constrained-versus-unconstrained comparison on the independent evaluation
   (ADR 0020) decides whether the mask becomes default; semantic quality must not be worse (REF-058).
5. **Insights claims.** For any explanation beyond the deterministic templates, claims are typed
   (`axiom.insight/2`): each claim cites evidence ids and a predicate from a closed list, and a verifier checks the
   predicate against the Core result. A claim with an unsupported predicate, number or id is dropped and recorded; the
   deterministic document is always present. Hypotheses and limitations remain labelled apart from observations.
6. **Failure sub-codes and route labels** are recorded in the ledger and status line (additive; no behaviour change).
7. **No runtime change is authorized by this ADR.** It records the design for review.

## Tradeoffs and consequences

- A mask couples the decoder to the schema projection; schema changes need mask tests.
- Constrained output removes malformed JSON but not wrong-but-valid plans; the verifier and evaluation address that.
- Hand-written masks need tokenizer-aware testing (multi-token ids, Turkish characters in column names).
- Claim verification covers claims the predicate list can express; free prose beyond it is not offered.

## Unvalidated assumptions

- That mlx-lm 0.32.2 `logits_processors` can carry the mask at acceptable latency (not measured; ticket T5 and later
  tests).
- That masking does not degrade semantic quality for this task (REF-058 warns it can; measure).
- That the predicate list covers the facts worth stating (expert review).

## References

REF-048, REF-051 to REF-058, REF-063, REF-064; ADR 0009, ADR 0012, ADR 0015; `docs/research/intelligence-001/`
(`ASSISTANT_CONTRACTS.md` sections 4 and 8).

## Acceptance record (INT-001B T1, Issue #31)

**Accepted.** The schema-conditioned constraint and independent claim verification as the design basis (decision items 1
to 5), with the validator and Guard unchanged as defence in depth (item 2).

**Not authorized.** Writing a mask (ticket T3), wiring `logits_processors` into the worker, adding `llguidance` or any
other dependency (needs the owner's approval), and any constrained-versus-unconstrained comparison. Enumeration tests
come before any model run (item 3). No Insights claim verifier exists yet (ticket T7).

**Item 6 (failure sub-codes and route labels)** is implemented by T1 as additive diagnostics, with the code names
verified against the code: planner `CandidateError`, `SemanticError`, `PlanError`, `WorkerError` and `PackError` codes
and the Insights validation codes `invalid_json`, `invalid_shape`, `unknown_id`, `duplicate_id` and `invalid_list`. They
are a closed allow-list with a safe `unspecified` fallback; the model's text, prompts, paths and rows are never
included; nothing is persisted or logged by default. No prompt, validator, decoding setting or Guard semantic changed.
It is a draft pull request, not merged or released.

## Dated note: INT-001B T3 offline grammar (Issue #33, draft PR #39, 2026-12-01)

Recorded on the T3 draft only; the text above, the status line and the original gates are unchanged. Decisions of the
Technical Lead review of PR #39 (comment 7302591700) for the **offline** grammar `axiom.candidate-grammar/0.1`
(`src/axiom_router/constrain.py`, report `docs/evidence/int-001b/T3_CONSTRAINT.md`):

1. **Canonical ASCII subset accepted** for this offline version: the grammar admits only the `candidate_to_json` form;
   whitespace, other key orders, explicit `null` hints and escapes are excluded by design. No general parser-equivalence
   or real-tokenizer coverage is claimed.
2. **A reading blocked by its own reader admits no plan**: any code of the verifier's `READING_BLOCKERS` removes every
   PLAN branch (closed exclusion code `reading_blocked`), refusal keeps priority, CLARIFY and REJECT stay; plans are not
   removed merely because a reading is not clear.
3. **Clarification filtering deferred**: every structurally valid CLARIFY and REJECT stays reachable; the independent
   verdict flags contradictions. Reachability is not approval.
4. **Timing gate deferred, not passed**: decision item 3's enumeration tests were run on invented schemas and mock
   vocabularies only; latency, peak memory, real-tokenizer compatibility and any effect on generation quality (decision
   item 4) remain unmeasured and need separate approval.

Still not authorized: wiring `logits_processors` into the worker, reading a real tokenizer, any model run, `llguidance`
or any other dependency, and any constrained-versus-unconstrained comparison.
