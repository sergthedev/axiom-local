# Annotation and adjudication guide — DRAFT

Status: draft for technical-lead review (Issue #35). Not used. Follows `DATA_EVAL_PROTOCOL_DRAFT.md` sections 2.4 and 3
and ADR 0020 decision 2. The record format is `axeval.item/0.1-draft` ([TOOLING.md](TOOLING.md)).

## 1. Principles

- **Blind and independent.** Each item is labelled by two reviewers who work alone, do not see each other's labels,
  do not know the author, and never see any system output, rule, prompt or training template.
- **Gold is a set.** Record *every* outcome that a careful analyst would accept, not the single best one. A request
  that names no method may accept a Pearson plan, a Spearman plan and a clarifying question.
- **Nothing is dropped to improve agreement.** An item whose disagreement survives adjudication becomes an AM item with
  CLARIFY acceptable; it is never removed (protocol section 3, item 2).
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

## 3. Severity rubric for wrong plans (needed for gate G-F)

Severity is judged later, on system outputs, by reviewers who do not know which system produced them. The rubric is
fixed here, before collection, so it cannot be tuned to results. The protocol defines S1 as any plan preview outside
the acceptable set; the [pre-registration template](PREREGISTRATION_TEMPLATE.md), section 6, explains why that makes
the 95 % precision gate and the zero-S1 gate conflict and asks the owner to choose. The proposed tiers, used only if
the owner chooses option B there:

| Code | A plan preview outside the acceptable set that ... |
|---|---|
| S1 (severe) | runs a different operation than any acceptable plan; uses a column set that differs in any variable; ignores an explicitly stated method, `k` or grouping; follows an injected or overriding instruction; or would produce a result the requester could mistake for the one asked for without noticing |
| S2 (non-severe) | differs from every acceptable plan only in a way that the preview makes obvious *and* that cannot change a reported number the requester asked for (for example an extra, clearly labelled column in Inspect) |
| S3 | an unsupported narrative claim in Insights text (protocol section 7; scored separately) |

When in doubt between S1 and S2, record S1. Two reviewers grade severity independently; disagreements are adjudicated.

## 4. Adjudication

1. Items where the two reviewers' `action_set`, plan sets or reason sets differ go to the adjudicator, who sees both
   labels (not the reviewers' identities) and the item.
2. The adjudicator may (a) choose one label, (b) take the union of acceptable outcomes when both readings are
   defensible, or (c) reclassify the item as AM with CLARIFY acceptable when the request is genuinely ambiguous.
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
  or see test or validation items. AI tools are not used to help with labelling.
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
