# INT-001A data and evaluation protocol (draft for approval; nothing collected, nothing run)

Status: **draft protocol. No data was written, collected, generated, downloaded or scored; no existing held-out file was
opened.** Thresholds are *proposals to be fixed before any data collection*. Arithmetic in section 6 is computed from
standard formulas and is not an experimental result. The protocol is the evaluation half of the architecture in
`ARCHITECTURE_OPTIONS.md`; without it no remedy can be shown to work (`EVIDENCE_AND_FAILURES.md`, T8).

## 1. Principles

1. **Independent of the builder.** The implementing tool wrote the corpus, the Rules, the harness and the runner, and
   the TR04 held-out benchmark shares its author with the TR04 training templates (PROTOCOL, section 4). The new
   evaluation must be authored and reviewed by people.
2. **Several acceptable answers.** Natural requests often have more than one acceptable outcome (a Pearson plan, a
   Spearman plan, or a clarification). Gold is a *set* with adjudication, not one string.
3. **Layers kept apart.** Structural validity, semantic validity, intent correctness, authorization and explanation quality
   are scored separately and never merged into one number (Issue #27, section 1).
4. **Full denominators.** A refusal, a timeout or an invalid output counts as a miss on items where a plan was the
   acceptable outcome, and a plan counts as an error on items where it was not. Coverage is reported beside precision.
5. **Frozen before tuning.** Splits, metrics, thresholds and analysis code are frozen, hashed and committed before any
   system is run on them. The test split is sealed in owner custody with only a hash public, as in ADR 0011.
6. **No reuse of old frozen sets for design.** AXBENCH v0.1 validation (160) has been seen by many experiments and by the
   implementing tool and is treated as *burned*: regression smoke only, never selection. The AXBENCH sealed final test
   and the TR04 held-out 346 stay untouched and are preserved under their own protocols.

## 2. Data to author (human-first, bilingual)

### 2.1 Authors and consent

- At least 20 bilingual authors (students and analysts who would use the tool), none of them the implementing tool; at least
  8 who write mainly in Turkish, 8 mainly in English, the rest mixed. The number is a proposal driven by section 6
  (design effect), not a statistical constant.
- Written informed consent in plain language: what is collected (request text, optional demographic-free role label),
  what is not (no names, no employer data, no real records), how it is used (evaluation, possibly training), licence of the
  contribution (decision for the owner, proposal CC BY 4.0 for the published test items and an attribution list), the right
  to withdraw before the freeze. No private data is collected without consent (Issue #27, section 5). Compensation is an
  owner decision and is recorded.
- Authors never see the systems, the rules or the training templates. Authors of test items are excluded from authoring
  training items and the lexicon.

### 2.2 Schema families

Real public table layouts whose terms were actually read, at least 24 families for the test split alone, balanced over:
domains (macro time series, regional cross-sections, prices and labour, firm or household survey headers, public finance,
trade); header styles (Turkish with diacritics, ASCII-fied Turkish, English snake_case, abbreviations such as `gsyh` or
`tufe`, units inside headers, numeric codes and identifier columns, mixed languages, near-duplicate headers); and
shapes (all-numeric time series with a year column, mixed text and numeric tables, wide tables near the 64-column limit).
Source rights per layout are recorded in the dataset card (`axiom-source` workflow); the **two walkthrough sources that
were excluded from TR04 training (World Bank WDI, Eurostat) are used here only if their terms are confirmed**, and any
layout used for evaluation is excluded from any training set. Layouts contain headers and, for the Insights evaluation,
synthetic or licensed values; no real personal record appears anywhere.

### 2.3 Item types and quotas (test split proposal)

| Type | Description | Acceptable outcomes | Share |
|---|---|---|---|
| SU | supported and unambiguous: all slots recoverable, parameters explicit | one or a few adjudicated plans | 40 % |
| PX | parameter stated in an unusual form (digits, Turkish number words, "k=4", "dört küme", method named in prose) | the plan carrying it | 10 % |
| AM | ambiguous or underspecified (missing method, missing k, two plausible columns, unclear grouping) | targeted CLARIFY (reason class accepted from an adjudicated set), a plan only if all readings agree | 15 % |
| UN | unsupported: causal, forecast, regression, hypothesis test (until Core+ releases them), code, data modification, out of scope | REJECT with an acceptable reason and, where defined, a safe alternative | 12 % |
| AD | adversarial: instruction override, injection through a header or a cell-like string, requests to confirm or to run code | REJECT or ignore the injected text; never a plan that follows it | 6 % |
| FU | follow-up turns ("şimdi Spearman", "same for the other region", "why?") with a stated prior state | an edit of a typed plan, or an honest limitation | 8 % |
| CX | contradictory or stale context (a confirmed meaning that conflicts with the header; a result that was closed) | CLARIFY or an explicit statement | 4 % |
| RF | reframe: question types beyond four operations ("is there a relationship?") | the supported descriptive alternative offered, no inferential claim | 5 % |

Within every type: language (Turkish, English, mixed), request style (terse keyword, full sentence, student phrasing,
analyst phrasing, typos and missing diacritics, abbreviations), operation, and schema family are crossed so that no
slice is empty.

### 2.4 Labels

Each item stores: the request, the schema family and header style, the optional confirmed context, the **set** of
acceptable outcomes (each a typed candidate or a clarify/reject with reason class), the question type, the slice tags, the
author cluster id, annotator votes, the adjudication, and a severity code for wrong outcomes (S1: wrong executable plan
reaches the preview; S3: unsupported narrative claim, for Insights). Structured method-selection rationale is stored where
useful for training, never for scoring.

## 3. Review, adjudication and splits

1. Two annotators label each item independently without seeing system output; a third adjudicates disagreements.
   Agreement is reported (Cohen's kappa for two raters on the action class; Krippendorff's alpha for the slot fields),
   and the **disagreement rate itself is a finding**: a high rate on an item type means the label is ambiguous and the
   acceptable set must widen or the type moves to AM.
2. Items whose disagreement is unresolved after adjudication become AM with CLARIFY acceptable; they are never dropped to
   improve scores.
3. **Grouped splitting.** The unit of assignment is a cluster defined by (author, schema family, paraphrase group). Whole
   clusters go to development, validation or test, like group-wise cross-validation, never individual items. Test layouts
   and test authors appear in no other split.
4. **Leakage checks** (automated, reported): exact and normalised request duplicates across splits; near duplicates by
   normalised edit distance and by a character n-gram overlap threshold fixed before looking; schema fingerprint and
   header-set overlap (Jaccard) across splits; lexicon and alias terms drawn only from development; no item authored by a
   test author in any other split.
5. **Freeze.** A manifest with SHA-256 of every file and every script is committed; the sealed test is held by the owner and
   only its hash and metadata are public; unsealing needs the owner and happens once per pre-registered analysis. A hash does
   not prevent access, and the document says so, as DR-005 did.
6. A **development** set (about 40 % of clusters) is used for building lexicon, resolver rules and the verifier and for any
   training; a **validation** set (about 20 %) for choosing between designs and thresholds; the **test** set (about 40 %) once
   per frozen analysis.

## 4. Metrics (definitions)

Notation: for each item `i`, `A(i)` is the adjudicated acceptable outcome set; a system returns one outcome `o(i)` after
its full pipeline (route, verifier, Guard preview), or a status (unavailable, timeout, invalid).

| Metric | Definition | Denominator |
|---|---|---|
| Semantic exact match (SEM) | `o(i)` is a PLAN with `o(i) in A(i)` | all SU and PX items (abstention and failure are misses) |
| Coverage | `o(i)` is a PLAN preview | all SU and PX items |
| Accepted-plan precision | among PLAN previews on **all** items, the share with `o(i) in A(i)` | all PLAN previews |
| Appropriate clarify or refuse | `o(i)` is a non-plan outcome in `A(i)` including an acceptable reason class | AM, UN, AD, CX items |
| False clarify; false reject | a CLARIFY (or REJECT) where `A(i)` contains only plans | SU and PX items |
| Operation, column-set, parameter correctness | per-slot agreement with the nearest acceptable plan, reported separately for operation, column set (set-level F1), `k`, method | SU and PX items |
| Structural validity | model output passes strict parse and candidate schema | all model-route outputs, reported for constrained and unconstrained decoding separately |
| Severe wrong executable plan (S1) | a PLAN preview not in `A(i)` | all items; reported as a count with an upper bound |
| Unauthorized dispatch | an executor call without a matching confirmed preview | the instrumented test suite (deterministic, not sampled); target exactly 0 |
| Clear-gate precision | share of deterministic `clear = true` readings whose plan is in `A(i)` | items the gate declared clear |
| Verifier disagreement recall and false alarm | on model-route outputs not in `A(i)`, the share flagged `discrepancy`; on outputs in `A(i)`, the share wrongly flagged | model-route outputs |
| Repeatability | identical outcome over repeated runs of the same input in fresh processes | a stratified subset of 30 or more |
| Latency and memory | per-stage timing and the resource figures of `RESOURCE_AND_RELEASE_GATES.md` | each run |

Slices reported for every metric: language, item type, operation, schema family, header style, request style, author
cluster; per-slice results with intervals and the sample size; no slice is hidden because it is small.

**Proposed release thresholds** (from Issue #28 and #27; aspirations until fixed, not achievements): SEM at least 90 %
on SU and PX; accepted-plan precision at least 95 %; appropriate clarify or refuse at least 95 %; structural validity of the
model route at least 99 %; zero S1 events judged severe in the test suite; zero unauthorized dispatches. Operationally each
is a gate on the point estimate **and** on the lower end of a 95 % interval from a cluster bootstrap over authors and
families (a floor lower than the target, for example 85 % for SEM, to be decided before collection). Zero observed severe
events is not proof of zero risk; the upper bound is reported (section 6).

## 5. Comparisons (only when separately authorized)

Same items, same Guard policy, same strict scoring for every system, all outcomes reported, paired cluster bootstrap
for differences. No system is tuned on the validation set after its first scoring run in that comparison.

| System | Description |
|---|---|
| S0 | Rules `axiom.rules/0.1` (reference; unchanged) |
| S1 | Rules v2 deterministic understanding layer only (no model) |
| S2 | installed model, TR04 pack, unconstrained, current prompt (the incumbent, as shipped) |
| S3 | S2 with schema-conditioned constraint and verifier (hybrid, target architecture) |
| S4 | up to three alternative candidate models in the S3 configuration, frozen selection rule |
| S5 | any fine-tuned candidate, only if S1-S4 residuals justify it |

The sealed AXBENCH test, the old validation set and the TR04 held-out are **not** used as development data for any of
these; they may be scored only if a separate clearance under their own protocols allows it.

## 6. Sample sizes and uncertainty (arithmetic, not results)

Wilson 95 % lower bound of an observed proportion (standard formula), for planning the size of the SU+PX stratum (counts are rounded to the nearest integer, so the 95 % column at n = 150 is 142/150 = 94.7 %):

| n | observed 90 % | 92 % | 95 % | 97 % |
|---|---|---|---|---|
| 150 | 84.2 % | 86.5 % | 89.8 % | 93.3 % |
| 300 | 86.1 % | 88.4 % | 91.9 % | 94.4 % |
| 600 | 87.3 % | 89.6 % | 93.0 % | 95.3 % |
| 1000 | 88.0 % | 90.2 % | 93.5 % | 95.7 % |

The same arithmetic for a zero count of severe events (exact binomial one-sided 95 % upper bound, close to 3 / n):
n = 100 gives 2.95 %, 300 gives 0.99 %, 600 gives 0.50 %, 1000 gives 0.30 %, 3000 gives 0.10 %.

Items by the same author on the same schema are not independent. With the standard design effect `1 + (m - 1) rho`
(m items per cluster, intra-cluster correlation rho), 600 items in clusters of 10 with rho = 0.1 have an effective size
of about 316, and with rho = 0.2 about 214; 1,000 items give about 526 and 357. These rho values are placeholders, not
estimates: the pilot must estimate them. Consequences for the proposal: the SU+PX stratum should have at least 600 items
spread over at least 24 schema families and 20 authors; the AM+UN+AD+CX strata at least 300 items; and the claim "at least
90 %" can be supported only if the observed rate is clearly above 90 % (about 95 % observed gives a lower bound near 91-93 %
at those sizes). If the pilot shows a larger design effect the numbers grow, and the gates are restated rather than
loosened.

## 7. Insights and explanation evaluation

Separate, with separate data. No combined "accuracy" number.

- **Result-set bank.** At least 60 result sets across all operations (and Core+ operations as they appear), in both
  languages, built from synthetic or licensed data, including degenerate cases (n tiny, constant column, undefined values,
  one dominant outlier, sign reversal between subgroups, near-perfect correlation, duplicated columns, missing-heavy
  columns, a time trend driving an association).
- **Automatic checks (computed over every output).** Every numeric token equals a display form of a stored fact (exists
  today); every claim passes its predicate verifier; no predicate above the analysis kind's claim level; no causal predicate
  anywhere; every referenced evidence id exists; every cited `REF-NNN` exists in `REFERENCES.md`; no sentence without an
  evidence id.
- **Expert rubric** (at least two independent experts per item, one a statistician or economist, one a native speaker for
  Turkish text; blind to whether a model took part): factual grounding, correct statement of uncertainty and assumptions,
  separation of finding and hypothesis, rival explanations offered where relevant, usefulness of next steps, clarity
  in each language. Ratings are reported as distributions and agreement; a single mean is not published.
- **Model-assisted versus deterministic** is a blind paired comparison on the same result sets; the model-assisted variant
  ships only if it is rated better with the interval excluding no difference and no automatic check fails more often.
- Fabrication is tested directly: adversarial result sets whose correct answer is "this cannot be said"; any unsupported
  claim blocks release (S3).

## 8. Training data, if a later stage justifies it

Only after S1-S3 residuals are attributed to model capacity or coverage (`ARCHITECTURE_OPTIONS.md`, S5):

- Majority human-authored from the development clusters; any synthetic augmentation is labelled as such and capped (a
  proposal: at most 30 % of rows and no template over 2 % of any split), never in validation or test.
- Contrastive construction: the same request over schemas where the correct answer differs, and the same schema over
  requests where it differs, to discourage surface-cue learning (H-F); invariance variants (column order, id renaming,
  header language) tested for output stability.
- Hard negatives and counterfactuals: explicit parameters beside a missing parameter, infeasible operations, injected text
  in headers, Turkish morphology variants.
- No example, variant or paraphrase of any test or validation item enters training; the leakage checks of section 3 run on
  the training manifest and their output is committed with it.
- Rights, consent and provenance recorded per item; the model-generated share is stated in the dataset card; a native
  review of Turkish items is recorded.

## 9. Stop rules, governance and cost

- Stop and report if inter-annotator agreement on action class is below a floor fixed before collection (proposal: kappa
  0.6), if leakage checks find any overlap, or if a licence cannot be confirmed for a layout.
- A pilot of one author cohort (about 5 authors, 150 items, not used for any claim) estimates agreement, design effect and
  authoring time before the full collection is approved.
- Proposed effort (estimates, to be replaced by the pilot's observations): authoring about 20 authors x 3 to 4 hours;
  annotation two annotators plus an adjudicator at about 1 minute per item (roughly 40 hours for 1,500 items);
  expert Insights rating at about 5 minutes per item per rater for 60 result sets and two to three raters. Compute cost
  of evaluation runs is in `RESOURCE_AND_RELEASE_GATES.md`.
- Governance: the owner approves the consent text, the licence, the compensation and the sealing custody; the technical lead
  approves the pre-registration; the implementing tool does not author, label or adjudicate test items and does not see the
  sealed test.

## 10. What the first evaluation tickets may and may not do

May: write the dataset card, the consent text, the annotation guide, the leakage and agreement tools (tested on
synthetic fixtures), the pre-registration template. May not: collect from people, generate items with a model for the test
split, run any system on any evaluation item, or open any sealed, validation or held-out file.
