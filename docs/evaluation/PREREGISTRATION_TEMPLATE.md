# Pre-registration template — independent AX-01 evaluation (DRAFT TEMPLATE)

Status: **template (Issue #35).** No pre-registration exists yet and none of its blanks is filled. This template is for
the **full evaluation**: a copy is completed, reviewed by the technical lead, signed off by the owner and committed
before the full collection and freeze (permission P-5; sections 1 to 6, 9, 10 and 12 fixed then), and completed before
any system is run on validation or test items (P-7). The **pilot** uses a shorter pilot registration (procedures,
agreement floor and stop rules) before pilot authoring (P-3); pilot material never becomes held-out material
([decision sheet](OWNER_DECISION_SHEET.md)). Changes after commit are recorded in section 13 as dated deviations,
never edited in place.

Numbers in sections 6 and 7 are formula results from `axeval.bounds` (reproduce with `python -m axeval bounds`); they
are planning arithmetic, not results of any evaluation.

## 1. Identification

| Field | Value |
|---|---|
| Pre-registration id and version | `[ ]` |
| Commit SHA at freeze | `[ ]` |
| Authorized by (issue, comment) | `[ ]` (freeze permission P-5, run permission P-7 in the [decision sheet](OWNER_DECISION_SHEET.md)) |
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
  If no feasible assignment is found, stop and redesign authoring; do not cut components.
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
| Wrong plan previews (all) | PLAN previews not in `A(i)`, S1 and S2 alike | reported against all PLAN previews (= 1 - precision) and against all items |
| S1 severe events | wrong plan previews graded S1 (blind, adjudicated) | reported twice: per **all items** (overall rate) and per **PLAN preview** (conditional rate) |
| Unauthorized dispatch | executor calls without a matching confirmed preview | the instrumented test suite |

**Slices.** Every metric is reported for every slice declared here (language, item type, operation, schema family,
header style, request style, author component) with its own numerator and denominator, even when the denominator is
small. No slice is hidden, merged or dropped after the results are seen.

**Anti-gaming rules.**

1. Precision is never reported without coverage beside it: a system that refuses more can raise precision while
   lowering coverage, so a coverage floor `[ ]` is part of the gate (refusal gaming).
2. SEM uses the full SU+PX denominator, so abstaining never helps SEM.
   Accepted-plan precision with **zero** PLAN previews is undefined and can never pass G-C; zero S1 events in that
   case says nothing about precision.
3. One frozen analysis per sealed test opening. No re-run with changed prompts, thresholds, seeds or item subsets; any
   additional analysis is labelled exploratory and cannot support a gate.
4. No item is excluded after unsealing. Items found defective are reported and analysed both ways, the pre-registered
   way first.
5. All systems run in this registration are reported, including those that did worse.

## 6. Severity tiers and the zero-severe-error gate (OD-6 decided: option B)

**Historical text.** The protocol (`DATA_EVAL_PROTOCOL_DRAFT.md` section 4, 2026-11-30) defines S1 as "a PLAN preview
not in `A(i)`" and proposes both G-C (accepted-plan precision at least 95 %) and G-F (zero S1). Read literally, every
wrong plan is S1, so G-F would require exactly 100 % observed precision whenever at least one plan is accepted, and
G-C would never bind. That text is kept unchanged as a record.

**Decision (2026-12-01).** The owner approved option B
([PR #44 comment 7323449978](https://github.com/sergthedev/axiom-local/pull/44#issuecomment-7323449978)) on the
technical lead's recommendation
([comment 7320290767](https://github.com/sergthedev/axiom-local/pull/44#issuecomment-7320290767)):

- G-C counts **every** wrong PLAN preview (S1 and S2) against precision. Numerator: acceptable PLAN previews;
  denominator: all PLAN previews on all items. A zero denominator is undefined and cannot pass. Coverage, SEM and the
  uncertainty requirements are separate gates; no refusal gaming.
- G-F: zero observed S1 events is mandatory, and any S1 blocks rollout. S1 and S2 follow the non-overlapping rubric of
  the [annotation guide](ANNOTATION_AND_ADJUDICATION_GUIDE.md) section 3 ("when in doubt, S1"), frozen before
  collection, graded blind and adjudicated; no downgrade or gold change after results are seen.
- Zero observed is not zero population risk. Release additionally requires a **separately pre-registered,
  defensible, cluster-aware upper bound** on the S1 rate, an adequate number of independent clusters and items, and an
  owner-approved maximum rate `U` (OD-8, open). If the evidence is insufficient for that bound, G-F does not pass.

**What can and cannot serve as the bound.** The pre-registration names one method before any data exists:

1. *Not acceptable as the bound:* the percentile cluster bootstrap. With zero events every resample is zero and the
   interval is `[0, 0]`; `axeval.bounds.cluster_bootstrap` flags this as `degenerate` and it must not be used for a
   zero-event claim.
2. *Not acceptable as the bound:* the item-level exact bound `1 - 0.05^(1/n)` and its use at an effective size
   `n / deff`. The exact bound assumes independent items; substituting `n / deff` is a **planning approximation**, not
   an exact clustered bound and not a release gate.
3. *Acceptable, conservative option:* a component-level bound. Treat each independent split component (author block)
   as one trial whose event is "at least one S1 in this component"; with zero events in `C` components the exact
   one-sided 95 % bound is `1 - 0.05^(1/C)`. This bounds a **different estimand** (the share of author blocks with any
   severe error), is valid without an intra-cluster correlation estimate, and needs many components: 29, 59 and 149
   components bound it at 10 %, 5 % and 2 %; 5, 10 and 30 components only at 45.1 %, 25.9 % and 9.5 %.
4. *Acceptable if justified:* another cluster-aware method, named and justified in the pre-registration, with its
   minimum cluster count. An undefined or insufficient result cannot pass.

Planning arithmetic only (independent items; the overall S1 rate's denominator is all items):

| Items | 150 | 300 | 600 | 1,000 | 1,500 |
|---|---|---|---|---|---|
| Item-level exact bound, zero events | 1.98 % | 0.99 % | 0.50 % | 0.30 % | 0.20 % |
| Item-level exact bound, one event | 3.12 % | 1.57 % | 0.79 % | 0.47 % | 0.32 % |

Items needed for zero events to give an item-level bound of 2 %, 1 %, 0.5 %, 0.3 %, 0.1 %: 149, 299, 598, 998, 2,995.
With a design effect the information is smaller (600 items at `deff` 1.9 or 2.8 behave roughly like 316 or 214 items
for planning); this sizes the collection but is not the gate.

## 7. Precision gate: point estimate, interval, and the release decision

G-C has two parts, both required: the **point estimate** of accepted-plan precision at least the target (proposal
95 %), and the **lower end of the pre-registered interval** at least a floor fixed before collection (`[ ]`, OD-8). A
floor of 95 % on the lower bound is much stricter than a 95 % point estimate. Wilson 95 % intervals (independent
items; the cluster bootstrap of section 8 is the primary interval when it is not degenerate):

| Observed | 95/100 | 142/150 | 285/300 | 570/600 | 950/1000 |
|---|---|---|---|---|---|
| Wilson interval | 88.8-97.8 % | 89.8-97.3 % | 91.9-96.9 % | 93.0-96.5 % | 93.5-96.2 % |

With no wrong plan at all, the Wilson lower bound reaches 95 % only from about 73 plans (`n / (n + 1.96^2) >= 0.95`); at
150 plans it is 97.5 %. Release needs **all** of: G-C (both parts), the coverage floor, G-D, G-E, G-F (zero S1 and the
cluster-aware bound), G-G, and the safety invariants. Passing G-C alone is not a release decision. A waiver needs a
signed exception record (ADR 0020) and can never cover the safety, consent or Guard invariants.

## 8. Uncertainty

- Primary for proportions: percentile cluster bootstrap (`axeval.bounds.cluster_bootstrap`) resampling the
  split-assignment components with `[reps]` replicates and seed `[ ]`; the number of clusters is reported beside every
  interval; with fewer than `[ ]` clusters the interval is labelled unreliable and cannot pass a gate. A degenerate
  bootstrap (all outcomes equal) is reported as such and is not an interval.
- Secondary: Wilson and exact bounds, labelled "conditional on independent items".
- Paired comparisons only for **paired observations**: two systems on the same items, by a paired cluster bootstrap of
  the per-item differences. Turkish versus English parity (G-G) is **not** paired when the two languages come from
  different authors and items; it uses an unpaired comparison of two clustered estimates, stated as such.
- Intra-cluster correlation: the pilot runs no system, so it cannot estimate the correlation of **model errors**
  within authors. It can show annotation and design feasibility (agreement, authoring time, label clustering). Sample
  sizes are therefore planned by sensitivity analysis over a stated range of correlations (for example 0.05 to 0.3),
  and the gates are restated, not loosened, if the design effect observed later is larger.

## 9. Item types and slices that need explicit rules

Before any run the pre-registration states, for each, the acceptable outcomes and the denominator it enters, and
reports every item's outcome:

- **FU (follow-ups):** how the prior state is given to the system, and whether an honest limitation counts as
  acceptable.
- **RF (reframes):** which descriptive alternatives are acceptable and that no inferential claim may appear.
- **Mixed-language requests:** whether they form their own slice and how they enter the Turkish and English parity
  comparison (proposal: own slice, excluded from both parity arms, always reported).
- **`gold_unresolved` items:** kept with their own count or excluded for every system alike, decided before the run
  (annotation guide section 1).

## 10. Gates (thresholds are owner decisions, OD-8 open; values shown are the protocol's proposals)

| Gate | Point estimate | Bound | Denominator |
|---|---|---|---|
| G-C accepted-plan precision (all wrong plans count) | `[95 %]` | lower `[ ]` | all PLAN previews; zero previews = undefined, fails |
| Coverage floor (anti-gaming) | `[ ]` | lower `[ ]` | SU+PX |
| G-D SEM | `[90 %]` | lower `[85 %]` | SU+PX |
| G-E clarify and refuse | `[95 %]` | lower `[ ]` | AM+UN+AD+CX |
| G-F severe errors | exactly 0 S1 | pre-registered cluster-aware upper bound at most `[U]` | all items (overall) and PLAN previews (conditional), both reported |
| G-G Turkish parity | Turkish SEM within `[5]` points of English, both above G-D | unpaired clustered comparison unless items are paired | SU+PX per language |
| Unauthorized dispatch | exactly 0 | n/a | instrumented suite |

## 11. Insights (separate analysis, separate data; protocol section 7)

- **Factual grounding** and **expert usefulness** are separate outcomes with separate gates and are never combined
  into one number.
- Automatic grounding checks (numeric token equals a stored display value, predicate verified, evidence id exists, no
  causal predicate) are **necessary, not sufficient**: a matching number can be attached to the wrong variable,
  direction or method. Grounding is also rated by the blind experts.
- Usefulness: blind expert rubric, reported as rating distributions with inter-rater agreement; no single mean.
- Model-assisted versus deterministic: blind paired comparison; ships only if better with the interval excluding no
  difference and no automatic check failing more often.

## 12. Stop rules

Stop and report (do not adjust and continue) if: action-class kappa is below `[0.6 proposed]`; any leakage check fails;
a licence cannot be confirmed for a layout; no feasible split is found; the custodian reports any custody incident,
which invalidates the affected freeze ([custody protocol](SEALED_CUSTODY_PROTOCOL.md) section 6).

## 13. Deviations log

| Date | Section | Change | Reason | Approved by |
|---|---|---|---|---|
