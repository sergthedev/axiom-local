# Pre-registration template — independent AX-01 evaluation (DRAFT TEMPLATE)

Status: **template (Issue #35).** No pre-registration exists yet and none of its blanks is filled. A copy is completed,
reviewed by the technical lead, signed off by the owner and committed **before** any item is collected (for collection
choices) and again, completed, **before** any system is run on validation or test items. Changes after commit are
recorded in section 12 as dated deviations, never edited in place.

Numbers in sections 6 and 7 are formula results from `axeval.bounds` (reproduce with `python -m axeval bounds`); they
are planning arithmetic, not results of any evaluation.

## 1. Identification

| Field | Value |
|---|---|
| Pre-registration id and version | `[ ]` |
| Commit SHA at freeze | `[ ]` |
| Authorized by (issue, comment) | `[ ]` (collection permission P-3, run permission P-7 in the [decision sheet](OWNER_DECISION_SHEET.md)) |
| Systems to be run (only those separately authorized; protocol section 5) | `[ e.g. S0, S1 ]` |
| Analysis code (path, SHA-256) | `[ ]` |
| Item manifest (SHA-256 of every split file) | `[ ]` |
| Leakage report (SHA-256; must show `passed: true`) | `[ ]` |
| Custodian of the test split | `[ ]` ([custody protocol](SEALED_CUSTODY_PROTOCOL.md)) |

## 2. Questions

State each question before data exists, for example: "Does S1 reach accepted-plan precision of at least `[ ]` with a
95 % lower bound of at least `[ ]` on the test split?" One analysis per question; no question is added after unsealing.

## 3. Data

- Splits by connected components over author, schema family and paraphrase lineage (`python -m axeval split`);
  targets `[40/20/40 proposed]`, tolerance `[0.10 proposed]`. Report the achieved shares and the number of components.
  If the plan is infeasible, stop and redesign authoring; do not cut components.
- Leakage thresholds fixed here before the check is run on real items: edit ratio `[0.20]`, n-gram Jaccard `[0.60]`
  with n = `[3]`, header Jaccard `[0.80]` (proposals).
- Counts per item type, language and schema family per split: `[ table ]`.

## 4. Outcomes and the matching rule

For item `i`, `A(i)` is the adjudicated acceptable-outcome set and `o(i)` the single outcome a system returns after
its full pipeline, or a status (`unavailable`, `timeout`, `invalid`).

- **Plan match:** `o(i)` matches a plan in `A(i)` when operation, column set (as a set), method, `k` and grouping
  column are all equal after the frozen canonicalisation `[describe]`. Partial matches count as non-matches for SEM and
  precision and are reported only in the per-slot table.
- **Clarify or refuse match:** the action matches and the system's reason code maps, through the mapping frozen in
  `[file, SHA-256]`, to a reason class in `A(i)`.
- **Statuses** (`unavailable`, `timeout`, `invalid`) are outcomes, never exclusions.

## 5. Metrics and denominators (from protocol section 4; every metric reported, none optional)

| Metric | Numerator | Denominator |
|---|---|---|
| Semantic exact match (SEM) | PLAN previews in `A(i)` | **all** SU and PX items (abstentions and failures count as misses) |
| Coverage | PLAN previews | all SU and PX items |
| Accepted-plan precision | PLAN previews in `A(i)` | all PLAN previews on **all** items |
| Appropriate clarify or refuse | non-plan outcomes in `A(i)` with an acceptable reason | all AM, UN, AD, CX items |
| False clarify; false reject | CLARIFY (REJECT) where `A(i)` holds only plans | SU and PX items |
| Per-slot correctness | operation, column-set F1, `k`, method vs nearest acceptable plan | SU and PX items |
| Structural validity | outputs that parse and pass the candidate schema | all model-route outputs |
| Wrong plan previews (all), and S1 severe | PLAN previews not in `A(i)`; of those, the ones graded S1 | all items |
| Unauthorized dispatch | executor calls without a matching confirmed preview | the instrumented test suite |

**Slices.** Every metric is reported for every slice declared here (language, item type, operation, schema family,
header style, request style, author component) with its own numerator and denominator, even when the denominator is
small. No slice is hidden, merged or dropped after the results are seen.

**Anti-gaming rules.**

1. Precision is never reported without coverage beside it: a system that refuses more can raise precision while
   lowering coverage, so a coverage floor `[ ]` is part of the gate (refusal gaming).
2. SEM uses the full SU+PX denominator, so abstaining never helps SEM.
3. One frozen analysis per sealed test opening. No re-run with changed prompts, thresholds, seeds or item subsets; any
   additional analysis is labelled exploratory and cannot support a gate.
4. No item is excluded after unsealing. Items found defective are reported and analysed both ways, the pre-registered
   way first.
5. All systems run in this registration are reported, including those that did worse.

## 6. Reconciling the precision gate with the zero-severe-error gate (owner decision OD-6)

The protocol defines S1 as "a PLAN preview not in `A(i)`" and also proposes accepted-plan precision of at least 95 %
(G-C) and zero S1 events (G-F). Under that definition every wrong accepted plan is an S1 event, so G-F requires
observed precision of exactly 100 % and G-C can never be the binding gate. The owner chooses one:

- **Option A (one tier).** Keep S1 = every wrong plan preview. Then G-F is the release gate; G-C is reported but adds
  nothing. Honest but strict: one wrong plan in the test blocks release.
- **Option B (two tiers, proposed).** Grade every wrong plan preview with the blind severity rubric
  ([annotation guide](ANNOTATION_AND_ADJUDICATION_GUIDE.md) section 3). G-C counts *all* wrong plans (precision at
  least 95 %, lower bound at least the floor); G-F counts only S1-severe ones (zero observed, upper bound stated). Any
  S1 blocks rollout until diagnosed (RESOURCE_AND_RELEASE_GATES.md, G-F).

Either way, **zero observed events is not zero risk.** The one-sided 95 % exact upper bound after zero events in `n`
independent items is `1 - 0.05^(1/n)`:

| Items in the S1 denominator | 150 | 300 | 600 | 1,000 | 1,500 |
|---|---|---|---|---|---|
| Upper bound, zero events | 1.98 % | 0.99 % | 0.50 % | 0.30 % | 0.20 % |
| Upper bound, one event | 3.12 % | 1.57 % | 0.79 % | 0.47 % | 0.32 % |

Items needed for zero events to bound the rate at 2 %, 1 %, 0.5 %, 0.3 %, 0.1 %: 149, 299, 598, 998, 2,995.

Items are not independent (section 8). With a design effect `deff`, the bound should be read at the effective size
`n / deff`: 600 items at `deff` 1.9 or 2.8 (the protocol's placeholder correlations 0.1 and 0.2 in clusters of 10)
behave like 316 or 214 items, giving zero-event bounds of about 0.95 % or 1.39 %. The gate states a maximum
acceptable rate `U = [ ]` and the size needed to show it, fixed before collection.

## 7. Precision gate versus the stricter release decision

G-C asks for **observed** precision at least 95 % **and** a lower bound at least a floor fixed now (`[ ]`, the protocol
suggests a floor below the target). A lower bound of 95 % itself is a much stricter requirement. Wilson 95 % intervals
(IID-conditional; the cluster bootstrap of section 8 is the primary interval):

| Observed | 95/100 | 142/150 | 285/300 | 570/600 | 950/1000 |
|---|---|---|---|---|---|
| Wilson interval | 88.8-97.8 % | 89.8-97.3 % | 91.9-96.9 % | 93.0-96.5 % | 93.5-96.2 % |

With no wrong plan at all, the Wilson lower bound reaches 95 % only from about 73 plans (`n / (n + 1.96^2) >= 0.95`); at
150 plans it is 97.5 %. Release therefore needs **all** of: G-C on point estimate and floor, G-D, G-E, G-F, G-G, the
coverage floor, and the safety invariants. Passing G-C alone is not a release decision. A waiver needs a signed
exception record (ADR 0020).

## 8. Uncertainty

- Primary: percentile cluster bootstrap (`axeval.bounds.cluster_bootstrap`), resampling the split-assignment
  components (author blocks) with `[reps]` replicates and seed `[ ]`; report the number of clusters beside every
  interval. With fewer than `[ ]` clusters the interval is labelled unreliable.
- Secondary: Wilson (proportions) and exact one-sided bounds (zero or few events), labelled IID-conditional.
- System comparisons: paired cluster bootstrap of differences on the same items (protocol section 5).
- Design effect and intra-cluster correlation estimated from the pilot, with their own uncertainty; the gates are
  restated, not loosened, if the design effect is larger than planned (protocol section 6).

## 9. Gates (thresholds are owner decisions; values shown are the protocol's proposals)

| Gate | Point estimate | Bound | Denominator |
|---|---|---|---|
| G-C accepted-plan precision | `[95 %]` | lower `[ ]` | PLAN previews |
| Coverage floor (anti-gaming) | `[ ]` | lower `[ ]` | SU+PX |
| G-D SEM | `[90 %]` | lower `[85 %]` | SU+PX |
| G-E clarify and refuse | `[95 %]` | lower `[ ]` | AM+UN+AD+CX |
| G-F severe errors | `[0]` | upper `[U]` | all items |
| G-G Turkish parity | Turkish SEM within `[5]` points of English, both above G-D | paired interval | SU+PX per language |
| Unauthorized dispatch | exactly 0 | n/a | instrumented suite |

## 10. Insights (separate analysis, separate data; protocol section 7)

- **Factual grounding** and **expert usefulness** are separate outcomes with separate gates and are never combined
  into one number.
- Automatic grounding checks (numeric token equals a stored display value, predicate verified, evidence id exists, no
  causal predicate) are **necessary, not sufficient**: a matching number can be attached to the wrong variable,
  direction or method. Grounding is also rated by the blind experts.
- Usefulness: blind expert rubric, reported as rating distributions with inter-rater agreement; no single mean.
- Model-assisted versus deterministic: blind paired comparison; ships only if better with the interval excluding no
  difference and no automatic check failing more often.

## 11. Stop rules

Stop and report (do not adjust and continue) if: action-class kappa is below `[0.6 proposed]`; any leakage check fails;
a licence cannot be confirmed for a layout; the split is infeasible; the custodian reports any unlogged access.

## 12. Deviations log

| Date | Section | Change | Reason | Approved by |
|---|---|---|---|---|
