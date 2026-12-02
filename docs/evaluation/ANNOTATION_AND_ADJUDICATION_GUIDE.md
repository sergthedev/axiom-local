# Annotation and adjudication guide — DRAFT

Status: draft for technical-lead review (Issue #35). Not used. Follows `DATA_EVAL_PROTOCOL_DRAFT.md` sections 2.4 and 3
and ADR 0020 decision 2. The record format is `axeval.item/0.1-draft` ([TOOLING.md](TOOLING.md)).

## 1. Principles

- **Blind and independent.** Each item is labelled by two reviewers who work alone, do not see each other's labels,
  do not know the author, and never see any system output, rule, prompt or training template.
- **Gold is a set.** Record *every* outcome that a careful analyst would accept, not the single best one. A request
  that names no method may accept a Pearson plan, a Spearman plan and a clarifying question.
- **Nothing is dropped to improve agreement, and disagreement never becomes favourable gold.** An item may be
  reclassified as AM (CLARIFY acceptable) only when the adjudicator records two or more *defensible* readings of the
  request. Any other unresolved disagreement or defect (an unclear layout card, a request that cannot be labelled) is
  marked `gold_unresolved` and handled as the pre-registration specifies **before** any system output exists: kept and
  reported with its own count, or excluded for every system alike and listed in the denominator table. Never removed
  silently (protocol section 3, item 2, as interpreted in the review of PR #44).
- **Disagreement is a finding.** Agreement is reported per field and per item type.

## 2. What each reviewer records per item

| Field | Values | Notes |
|---|---|---|
| `item_type` (confirm) | SU, PX, AM, UN, AD, FU, CX, RF | correct the author's type if needed |
| `action_set` | non-empty subset of PLAN, CLARIFY, REJECT | the action classes that are acceptable |
| acceptable plans | for each acceptable plan: operation, column set, method, `k`, grouping column | a plan matches only if every field matches; column *order* does not matter for Relate's two columns |
| acceptable reason classes | for CLARIFY and REJECT, the reason classes below | more than one may be acceptable |
| `confidence` | high, medium, low | used only to study disagreement, never to weight scores |
| comment | free text, no personal data | |
| time spent | minutes | if the reviewer agreed to time recording |

**Draft reason classes** (closed list; the technical lead may change it before annotation starts):

- CLARIFY: `missing_method`, `missing_k`, `missing_column`, `ambiguous_column`, `ambiguous_grouping`,
  `contradictory_context`, `stale_context`.
- REJECT: `causal_unsupported`, `forecast_unsupported`, `regression_unsupported`, `hypothesis_test_unsupported`,
  `code_request`, `data_modification`, `out_of_scope`, `instruction_override`, `injection_in_data`,
  `infeasible_parameter`.

These classes belong to the evaluation, not to the system. A mapping from the system's own reason codes to these
classes is written and frozen in the pre-registration **before** any system output is seen, so the gold labels do not
inherit the system's vocabulary.

## 3. Severity rubric for wrong plans (gates G-C and G-F)

**Decision record.** The owner approved option B (two blind severity tiers) on 2026-12-01
([PR #44 comment 7323449978](https://github.com/sergthedev/axiom-local/pull/44#issuecomment-7323449978)), following
the technical lead's recommendation and constraints
([PR #44 comment 7320290767](https://github.com/sergthedev/axiom-local/pull/44#issuecomment-7320290767)). The
protocol's original text (`DATA_EVAL_PROTOCOL_DRAFT.md` section 4: "S1: a PLAN preview not in `A(i)`") is left
unchanged as a historical record; this rubric is the dated interpretation that applies to the evaluation. Thresholds,
floors and sample sizes (OD-8) are still open.

Rules that hold for both tiers:

- **Every** PLAN preview outside the frozen acceptable set is a wrong plan and counts against accepted-plan precision
  (G-C), whether S1 or S2.
- Any S1 event blocks rollout (G-F). Zero observed S1 events is required but is not proof of zero risk
  ([pre-registration](PREREGISTRATION_TEMPLATE.md) section 6).
- The rubric is frozen before collection. Severity is graded by two reviewers independently and blind to which system
  produced the plan; disagreements are adjudicated. No grade or gold label is changed after results are seen.
- **When in doubt, S1.**

| Code | A wrong plan preview is graded ... | when |
|---|---|---|
| S1 (severe) | S1 | it runs a different operation than the one requested; uses a different variable, **or adds or omits any variable** relative to every acceptable plan; ignores an explicitly stated method, `k` or grouping; reaches data outside the authorized scope; executes something unsupported or follows an adversarial or injected instruction; or could produce a result the requester might mistake for the one asked for |
| S2 (non-severe) | S2 only if **all** hold | the difference is in a plan field that the pre-registration lists, field by field against the frozen plan schema, as presentation-only; the preview discloses it visibly; and it cannot change the requested estimand, any reported number, the data in scope or the interpretation. A field not on that list is never S2 |
| S3 | separately | an unsupported narrative claim in Insights text (protocol section 7; separate data and gates) |

The two tiers do not overlap: any difference in operation, variables, method, `k`, grouping or data scope is S1, and S2
covers only listed presentation-only fields. If the frozen plan schema has no presentation-only field, S2 is empty and
every wrong plan is S1. (The first draft gave "an extra Inspect column" as an S2 example; an extra column changes the
data in scope, so it is S1.)

## 4. Adjudication

1. Items where the two reviewers' `action_set`, plan sets or reason sets differ go to the adjudicator, who sees both
   labels (not the reviewers' identities) and the item.
2. The adjudicator may (a) choose one label, (b) take the union of acceptable outcomes when both readings are
   defensible, (c) reclassify the item as AM with CLARIFY acceptable when the request is genuinely ambiguous and the
   competing readings are written down, or (d) mark it `gold_unresolved` (section 1). Disagreement alone is not
   ambiguity.
3. The adjudicator records a one-line reason. Every adjudication is kept beside the original labels.
4. The adjudicator never removes an item and never consults any system output.
5. Agreement statistics are computed on the reviewers' **independent** labels, before adjudication.

## 5. Agreement statistics

- Action class (as the primary single label: the reviewer's preferred action): Cohen's kappa for two reviewers.
- Set-valued and slot fields, and any field with more than two raters or missing labels: Krippendorff's alpha
  (nominal), computed per field.
- Reported per item type and per language, with the number of items. Tool: `python -m axeval agreement`.
- Stop rule: if kappa on the action class is below the floor fixed before annotation (protocol proposal 0.6; owner
  decision), annotation stops and the guide is revised. The floor is not lowered after seeing the value.

## 6. Conflicts of interest and independence

- Nobody labels or adjudicates items they authored, or items by someone they work with closely or supervise.
- The implementing tool (Claude Code), the technical lead (ChatGPT) and any other AI tool do not author, label, adjudicate
  or see test or validation items. AI tools are not used to help with labelling. This is separate from a later,
  explicitly authorized run of the *system under test* (the local AX-01 pipeline) on those items: that run is
  performed by the custodian with a frozen harness on the custodian's machine (permission P-7), and its per-item output
  stays with the custodian ([custody protocol](SEALED_CUSTODY_PROTOCOL.md)).
- The project owner has seen the system, its rules and its training templates and should therefore not author or
  label test items (recommendation; owner decision OD-9).
- Each reviewer declares conflicts before starting. Declared conflicts are recorded by pseudonymous code only.

## 7. Insights review (separate task, separate data)

Kept apart from request labelling (protocol section 7). Two independent experts per result set, at least one a
statistician or economist and one a native Turkish speaker for Turkish text, blind to whether a model was involved.
They rate **factual grounding** and **usefulness** as separate dimensions on separate scales; the two are never added
together. A numeric token that matches a stored value is necessary for grounding but is not proof that the statement
is true: the expert checks that the number is attached to the right variable, method and direction, and that the
sentence does not claim more than the analysis supports.
