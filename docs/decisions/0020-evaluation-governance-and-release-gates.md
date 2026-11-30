# ADR 0020: Independent evaluation governance and release gates

- Status: Accepted for protocol preparation only (Issue #31, INT-001B T1, 2026-11-30). Collection, custody and every threshold remain gated; no model execution is authorized. Originally proposed in INT-001A.
- Date: 2026-11-30
- Issue / PR: Issues #27 and #28 (INT-001A); documentation-only draft PR targeting `feat/studio-005-product-excellence`
- Extends ADR 0011 (benchmark metrics and sealing); touches none of the sealed or held-out files

## Context

Every AX-01 experiment so far was scored on data the implementing tool helped author. The AXBENCH v0.1 validation set
(160) has been seen by many experiments and the tool; the TR04 held-out 346 rows share an author with the TR04 training
templates and were never executed. Natural requests often have several acceptable outcomes. Without an independent,
human-authored evaluation no change, including a better model, can be shown to help.

## Alternatives considered

- Reuse AXBENCH validation or the TR04 held-out for design. Rejected: burned or shared-author.
- Model-generated test items. Rejected for the sealed split; allowed only for labelled development smoke.
- Crowd-scale collection. Not proposed; a small authored pool with review is sufficient for the stated intervals.

## Decision

1. **Human-authored, bilingual (Turkish and English) items** from about 20 authors, grouped splits by author, schema
   family and paraphrase, so no author, schema family or paraphrase straddles splits.
2. **Gold is a set** of acceptable outcomes (plan, clarification, refusal) with adjudication; two reviewers and an
   agreement statistic; disagreements adjudicated by a named person.
3. **Layers scored separately:** structural validity, semantic exact match (SEM), coverage, accepted-plan precision,
   clarify and refuse appropriateness, severe S1 events (wrong executable plan reaching confirmation), unauthorized
   dispatch (must be zero). Full denominators: a refusal or timeout counts against items whose acceptable outcome was a
   plan, and a plan counts against items where it was not.
4. **Frozen before tuning.** Splits, metrics, thresholds and analysis code are hashed and committed before any run. The
   test split is sealed in owner custody with only its hash public (ADR 0011).
5. **Burned and sealed sets.** AXBENCH validation is regression smoke only; the AXBENCH sealed final test and the TR04
   held-out 346 stay untouched under their own protocols.
6. **Release gates G-A to G-K** (`RESOURCE_AND_RELEASE_GATES.md`): clear-gate precision, constrained route validity,
   accepted-plan precision at least 95 % with lower bound, SEM at least 90 %, clarify and refuse at least 95 %, zero S1
   events with an upper bound stated, Turkish within 5 points of English, explanation rubric, resource budget, rollback,
   per-method Core+ gate. All thresholds are proposals the owner fixes before collection; a waiver needs a signed
   exception record.
7. **Uncertainty is reported.** Wilson intervals for proportions and the rule of three for zero events, with the sample-size
   arithmetic of `DATA_EVAL_PROTOCOL_DRAFT.md` section 6.
8. **Systems compared** S0 to S5 (Rules v0.1; deterministic layer only; the installed model as shipped; the
   constrained and verified hybrid; up to three alternative models in the hybrid configuration under a frozen selection
   rule; any fine-tuned candidate only if residuals justify it) under identical items, same Guard policy and paired
   cluster-bootstrap differences; pre-registered, run only when separately authorized.
9. **Consent, licence and privacy** for authored items, compensation, custody and deletion are owner decisions (D-7) before
   any collection; no personal data enters the repository.
10. **Insights evaluation** by an expert rubric with blind comparison of orders and automatic grounding checks; zero
    fabricated numbers or citations; native-speaker review of Turkish text.

## Tradeoffs and consequences

- Cost and calendar time of recruiting authors and reviewers, estimated in the protocol; no model-written substitute.
- The sealed test can be spent once; analysis plans must be frozen first.
- Strict gates may block release for longer than a threshold-free approach.

## Unvalidated assumptions

- That 20 authors and the proposed quotas give intervals narrow enough for the gates (arithmetic only).
- That reviewers and an expert for method cards and Insights can be found (D-6, D-7).
- That adjudicated acceptable-outcome sets are stable across reviewers (measured in the pilot).

## References

REF-021, REF-031, REF-059 to REF-064, REF-072; ADR 0011, ADR 0012; `docs/research/intelligence-001/DATA_EVAL_PROTOCOL_DRAFT.md`.

## Acceptance record (INT-001B T1, Issue #31)

**Accepted.** The evaluation governance design (independent, human-authored, bilingual items; adjudicated acceptable-outcome
sets; grouped splits; layered scoring; freeze before tuning; burned and sealed sets; uncertainty reporting; systems
compared; Insights rubric) as the basis for *preparing* a protocol and its tooling.

**Still gated, owner decisions (D-7):** any collection from people; consent text, licence of authored items,
compensation, number of authors, custody and deletion; the final value of every threshold in G-A to G-K (all remain
proposals); the sealed-test custody; and any model execution or comparison of systems S0 to S5. Until those decisions are
made and recorded, no human data is collected and no evaluation is run. Existing burned and sealed sets (AXBENCH validation,
the sealed final test, the TR04 held-out 346) are untouched.

Not shipped: no evaluation exists. T1 adds only a ledger template for future authorized runs
([MODEL_REQUEST_LEDGER_TEMPLATE.md](../evidence/int-001b/MODEL_REQUEST_LEDGER_TEMPLATE.md)); the existing STUDIO-005
ledger is unchanged.
