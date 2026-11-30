# ADR 0017: Staged hybrid architecture for AX-01 and the research assistant

- Status: Proposed (research only; awaiting technical review and owner approval)
- Date: 2026-11-30
- Issue / PR: Issues #27 and #28 (INT-001A); documentation-only draft PR targeting `feat/studio-005-product-excellence`,
  read-only snapshot at PR #26 head `1a7c3fee820557c1d366225c45f8bb0a2832174d`
- Extends ADR 0009 and ADR 0010 (candidate contract, Guard); changes neither

## Context

Five live requests on two public Turkish datasets (STUDIO-005) were all blocked or degraded before execution: a relationship
question became a Compare plan the Guard refused for column kinds; "4 clusters" was answered `missing_cluster_count`; two
Insights selections failed validation. The validator and Guard behaved as designed, so nothing wrong ran. The installed
TR04 adapter's task accuracy has never been measured: the 31/160, 12/160 and 73/160 figures belong to EXP-010's pilot
adapter, the untuned model and Rules v0.1 on an AI-reviewed draft corpus, and TR04's loss values are diagnostics only
(`docs/research/intelligence-001/EVIDENCE_AND_FAILURES.md`). The present design asks one small model to understand the
request, ground columns, judge feasibility, copy explicit parameters and decide when to refuse, with nothing that makes an
infeasible output impossible.

## Alternatives considered

A. Fine-tune the same model harder or on more rows. Rejected as the *first* step: it addresses only hypotheses H-A and H-F
and only with human-authored, independent variation; it cannot guarantee a constraint a mask can guarantee; no
evaluation exists to show it worked.
B. Staged hybrid (this ADR).
C. Replace the planner with a larger general model. Not supported by the 16 GB machine's ceiling for fine-tuning and
unmeasured for inference quality; kept as a pre-registered comparison (S3), not a decision.
D. Retrieval-augmented or multi-agent assistant that plans and executes freely. Rejected: it moves execution authority
toward the model and is out of the AGENTS.md scope lock.
E. Rules v0.1 only. Rejected: measured 26/160 wrong executable proposals and 0/21 on Compare (EXP-013).

## Decision

1. **Cascade.** A deterministic understanding layer reads the request against a typed dataset context
   (`axiom.context/1`, `axiom.request/1`). Only a request it declares *clear* (every slot exact or user-confirmed,
   unambiguous operation cue, explicit parameters, feasible) short-circuits the model; a clear refusal cue gives REJECT;
   a missing required parameter gives a targeted CLARIFY. Otherwise a schema-conditioned model proposes a candidate.
2. **Independent verifier.** Every candidate from any route is re-read against the request by code that does not share
   the model's output (`axiom.verdict/1`). A contradiction of a deterministic fact (k, method, column kind, a named
   column) becomes a CLARIFY that shows both readings. Nothing is repaired silently.
3. **The Guard is unchanged.** Plans reach the Core only through bind, preview, one-shot confirmation and dispatch
   (ADR 0010). The model never acts.
4. **High precision for the clear gate; recall may be low.** The clear gate is evaluated on its own precision before it
   may short-circuit the model. Rules v0.1 stays installable and selectable.
5. **Provenance on every preview.** Route and slot grounding are read-only metadata in the preview.
6. **Truthful failure states.** Model unavailable, timed out or constrained to nothing are statuses; the fallback is
   labelled and explicit.
7. **Insights.** The deterministic document stays the default. Model id selection is paused until a blind expert
   comparison shows a benefit; richer deterministic facts and claim-level verification come first (ADR 0018).
8. **Staging with exit gates and rollback** S0 to S5 as in `ARCHITECTURE_OPTIONS.md`: instrumentation, deterministic layer in
   shadow, constrained decoding in shadow, pre-registered model comparison, grounded explanations, and fine-tuning last.
9. **Reconciled evidence.** No document may cite the pilot-adapter figures as the installed adapter's accuracy.

## Tradeoffs and consequences

- More components, each testable without a model; slower to first visible improvement than a new adapter.
- The deterministic layer must be maintained in English and Turkish and will need a morphology strategy
  (`ARCHITECTURE_OPTIONS.md`, linking levels L0 to L5).
- Disagreement between routes produces more clarifications in the short term; the evaluation measures the trade.
- A request the layer cannot read and the model cannot be trusted with falls to the manual form, as today.

## Unvalidated assumptions

- That the clear gate can reach useful coverage at high precision (measure in shadow before routing).
- That the failures in the live record are mostly T3 to T5 and T7 (the record has no sub-codes; H-A to H-H list the
  falsifying tests).
- That the incumbent suffices once constrained (H-G is deliberately last).
- Thresholds in `RESOURCE_AND_RELEASE_GATES.md` are proposals, not results.

## References

REF-033, REF-042 to REF-048, REF-051 to REF-060, REF-063; ADR 0009, ADR 0010, ADR 0011, ADR 0014, ADR 0015;
`docs/research/intelligence-001/`.
