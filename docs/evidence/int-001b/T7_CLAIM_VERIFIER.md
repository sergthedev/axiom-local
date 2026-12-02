# INT-001E-0 (T7): deterministic claim verification for Insights facts and templates

Issue #45 (parent roadmap #27; research #28, PR #29; ticket T7 of `docs/research/intelligence-001/TICKETS_AND_DEPENDENCIES.md`;
design in `ASSISTANT_CONTRACTS.md` section 8 and ADR 0018 item 5; existing Insights contract in ADR 0015).
Branch: one clean branch from the exact T1 head `3379e322fbe9935b6481c5d0b7b53c4eb3f3238b` (PR #37 branch), pull request
targeting that branch, **draft**. Nothing was merged, rebased, cherry-picked or integrated from another ticket (T2's head
was not consulted either: the verifier needs no T2 vocabulary).

Status of everything below (**revised after the Technical Lead review of the first head, see section 9**): **implemented on a draft branch and tested on tiny invented fixtures plus one run on the
synthetic example dataset; not wired into the service, not merged, not released, not installed.** No model was loaded,
imported or asked. This is a regression guard for existing deterministic text. It is not a model evaluation, not a
statistical validation, and no statistician or native speaker has reviewed it.

## 1. What was added, and what was not touched

| Added | Purpose |
|---|---|
| `src/axiom_studio/insights/verify.py` | pure verifier: typed claims, document regression guard, closed reason codes |
| `tests/_insight_fixtures.py` | tiny invented Core-shaped fixtures (all numbers written by hand) |
| `tests/test_insights_verify.py` | positive, adversarial, mutation, legacy-identity, no-model tests |
| `tests/test_insights_verify_revision.py` | regression tests of the Technical Lead review (section 9): untrusted shapes, bounds, subject binding, name collisions, limitations and scope, extremes restatement |
| this file; appended rows in `docs/evidence/CLAIMS.md` (`C-VERIFY-01` to `C-VERIFY-06`, a prefix chosen so numbers do not collide with `C-INT` or `C-EVAL` on parallel branches), `AI_CONTRIBUTIONS.md` and `DEVELOPMENT_LOG.md`; one row in `docs/evidence/INDEX.md` | evidence |

Unchanged on purpose (byte-identical to T1 head, checked with `git diff --stat 3379e32`): `facts.py`, `texts.py`,
`catalogue.py`, `compose.py`, `fmt.py`, `model.py`, `__init__.py`, the service, the interface, `axiom.insight/1`, the
public service contracts, every Core, Guard and Passport module, `pyproject.toml`, `uv.lock`, the registry, the AX-01
worker and every ADR (no ADR was needed: ADR 0018 item 5 already records the design; ADR identifiers 0023 and 0024 and
REF-079 to REF-087 were not used). No external source was consulted, so no REFERENCES entry was added.

## 2. Contract

```
verify_claims(claims, core, *, result_sha256, limitations=None, small_n=10)          -> report
verify_document(doc, core, *, result_sha256, confirmed_context=None, small_n=10)    -> report (with ``scope``)
derive_claims(doc, core, *, result_sha256, small_n=10)                              -> list of claims
```

`core` is the trusted Core result held by the service and `result_sha256` its identity; both are inputs the verifier
trusts, as are `small_n`, `limitations` and `confirmed_context` (the `{column: tag}` Context the person confirmed, held
by the service). A malformed trusted input raises: `ValueError` for a bad digest, a `small_n` that is not a positive
non-bool integer, a `limitations` that is not a collection of ids, a `confirmed_context` that is not a short mapping of a
known column to a catalogue tag; `EvidenceError` for a non-Core result. A claim, a document or a model proposal is never
trusted and **never raises**: any shape, however malformed or nested, yields a closed verdict (a test places each junk
value in every position of a claim of every predicate and of a document of every operation). The verifier reads only; it does not modify its inputs, repair a claim or drop one
silently, and the report is plain JSON-like data with no clock, path or host information (identical on every call).

**Claim** (exact key set, anything else is `invalid_claim_shape`):

```jsonc
{ "id": "k1",
  "predicate": "association_direction",            // closed vocabulary, section 3
  "args": { "evidence": [{"id": "e2", "kind": "relate.direction_strength", "path": "result.coefficient"}],
            "x": "alpha", "y": "beta", "method": "pearson", "direction": "negative" },
  "result_sha256": "…64 hex…",                       // must equal the trusted identity
  "claim_level": "descriptive",                      // descriptive | inferential | predictive | causal
  "hedge": "none" }                                  // none | tentative | hypothesis
```

* **Evidence references are typed**: `id`, `kind` and `path` must equal the fact the verifier rebuilds from the Core result
  (`build_facts`), and the kind must be one of the kinds allowed for the predicate. Missing, unknown, mismatched or
  wrong-kind evidence is reported with its own reason code.
* **Argument domains are closed and exact**: each predicate has a fixed key set; strings come from closed lists where
  the contract has one; integers are integers (a `bool` or a `float` is rejected); any NaN or infinity is
  `nonfinite_argument`. Types are validated before any lookup, so an unhashable or odd value cannot raise.
* **Bounds.** A batch over `MAX_CLAIMS` (256) is `input_too_large` and nothing is evaluated; arguments deeper than
  `MAX_ARG_DEPTH` (6), with more than `MAX_ARG_ITEMS` (64) items in one container, or a string over `MAX_TEXT` (20000)
  are `input_too_large`; document lists over `MAX_DOC_LIST` (512) likewise. A batch that is not a list is `invalid_batch`.
  **An empty batch is `empty_batch` (`insufficient`), never `verified`.**
* **Evidence is bound to the claim's subject.** A claim is not accepted because a matching-looking fact exists: the
  cited fact must be the fact of the very column, group, cluster or count the claim names, by stored name *and* by typed
  path (`evidence_subject_mismatch` otherwise). This holds for `undefined_value` (the cited column or group node must
  be the claimed one and carry the statistic in its undefined list) and for `cluster_sizes` (each claimed id and size
  must appear in a cited sizes or centroid fact, and k in a cited overview).
* **Subset versus full count.** `cluster_sizes` carries a boolean `complete`: `true` means "these are all k clusters",
  `false` means "these are some of them"; a mismatch with the Core is `cluster_count_mismatch`.
* **Display names are not identities.** `clean_name` turns control characters into spaces and truncates at 48
  characters, so two raw names can render identically. Any claim whose subject (or whose tied extreme set) is such a
  name is `subject_ambiguous` (`insufficient`), and so is a document over such a result; the verifier never silently
  picks one of the colliding names. A claim about a subject the collision does not touch is unaffected.
* **Independent checking.** Every supported predicate is re-derived from the *Core result itself* with code written
  separately from `facts.py` (own sign function, own band table, own ranking, own tie detection, own cluster sums, own
  imbalance rule), and the cited fact must agree with that re-derivation. A numeric token that matches a fact is never
  enough: the claim's sign, band, rank or count must be what the Core numbers give.
* **Levels and hedges.** All four operations license `descriptive` claims only (none computes inference), so
  `inferential` and `predictive` are `claim_level_exceeds_analysis` and `causal` is `causal_claim_not_licensed`.
  Fewer than `SMALL_N = 10` valid values involved (correlation `n_used`, any group in a group claim) require a hedge of at
  least `tentative`, otherwise `hedge_insufficient_small_n`. 10 mirrors the existing catalogue rule `h.small_groups`; it is
  a policy convention, not a statistical result, and is a parameter. When `limitations` is supplied, the limitation that
  applies to the predicate (`l.relate_causal`, `l.compare_desc`, `l.cluster_desc`) must be present.
* **Three verdicts.** `verified` (no reason), `insufficient` (only reasons of the cannot-be-evaluated kind: missing
  evidence, undefined Core value, missing identity), `rejected` (any other reason). A batch is `rejected` if any claim is,
  else `insufficient` if any is, else `verified`. Claims about the same subject that disagree are additionally marked
  `contradictory_claims` unless the claim is itself verified. Contradiction detection only compares claims whose
  arguments are well typed.

**Document regression guard** (`verify_document`) applies the same machinery to an existing `axiom.insight/1` document
in either language: identity and versions, `insight_sha256`, evidence equal to the rebuilt facts (a forged or changed
evidence value is `evidence_forged`), every finding is exactly the template sentence of its own fact, every core fact is
shown, the headline, hypotheses only from the catalogue, applicable and labelled as hypotheses, never among the
findings. It then derives the claims the shown findings make (a sign, a band, a ranking, a count, an undefined value) and
verifies each one independently.

* **Limitations are exact.** The document's limitations must be exactly the expected set: the fixed ones for the
  operation with their template text, plus the dynamic ones this result needs (`l.truncated` with the exact text naming
  the cut lists, `l.undefined` for an undefined correlation). A missing one is `limitation_missing`, an extra one
  `limitation_unexpected`, a repeated id `limitation_duplicate`, a changed text `limitation_text_mismatch`, a malformed
  entry or a `truncated` field that differs from the rebuilt one `invalid_document_shape`.
* **Context is independently confirmed.** A document's own `context` is never believed. With the trusted
  `confirmed_context` the document's context must equal it (`context_mismatch`), and a hypothesis that applies only
  under a context is checked against it; without one, a non-empty document context or a context-dependent (economic)
  hypothesis is `context_unconfirmed` (`insufficient`: not wrong, not verifiable).
* **Scope is stated, not implied.** The report carries `scope = {checked, unchecked, complete}`. `source`, `fallback`,
  `next`, `notices` and `model` are **not examined** (`UNCHECKED_PARTS`); `complete` is always `false`. The producer's
  `insight_sha256` covers every part but `model`, so an edit of an unexamined part is still caught as
  `insight_hash_mismatch` unless the hash is recomputed, but the *content* of those parts (and any model participation) is
  never judged. A passing document report is **not a clearance to display the whole document**: it says only that the
  checked parts are consistent with the Core result.

## 3. Predicate coverage

The closed list of `ASSISTANT_CONTRACTS.md` section 8 has ten predicates. Seven are supportable by what T1 computes; three
are **rejected as deferred** (`predicate_deferred`) because no operation computes the evidence they need, and nothing was
invented for them.

| Predicate | Status | Operations | Re-derived from the Core result | Evidence kinds accepted | Applicable limitation |
|---|---|---|---|---|---|
| `association_direction` | supported | relate | sign of the coefficient (positive, negative, zero), column order, method | `relate.direction_strength` | `l.relate_causal` |
| `association_strength_band` | supported | relate | documented band of \|coefficient\| (lower bounds inclusive: 0.1, 0.3, 0.5, 0.8), column order, method | `relate.direction_strength` | `l.relate_causal` |
| `group_difference_direction` | supported | compare | which of two named groups has the larger mean; equal means are `tie_undisclosed` | `compare.extremes`, `compare.group` | `l.compare_desc` |
| `group_ranking` | supported | compare | the full set of groups tied for highest or lowest mean among groups with a defined mean | `compare.extremes`, `compare.group` | `l.compare_desc` |
| `cluster_sizes` | supported | cluster | `k`, per-cluster size, sizes sum to `n_eligible` | `cluster.sizes`, `cluster.overview`, `cluster.centroid` | `l.cluster_desc` |
| `data_quality_issue` | supported | all four | issues `rows_excluded` (relate, cluster), `missing_values` (inspect, per column), `missing_group_key` (compare), `group_size_imbalance` (compare, rule: smallest group empty or largest more than 3 times the smallest) | `relate.exclusion`, `cluster.overview`, `inspect.missing`, `inspect.numeric`, `inspect.text`, `compare.scope`, `compare.balance` | none required |
| `undefined_value` | supported | relate, inspect, compare | the Core's undefined record (correlation, inspect statistic, group statistic) and, when asserted, its reason code | `relate.association`, `inspect.numeric`, `compare.group` | none required |
| `interval_includes_zero` | **deferred** | none | no interval of any kind is computed (`l.sample` states this in every document) | none | n/a |
| `effect_size_band` | **deferred** | none | no standardized effect size is computed; the correlation coefficient is covered by `association_strength_band` | none | n/a |
| `diagnostic_flag` | **deferred** | none | no assumption or model diagnostic is computed | none | n/a |

Not expressible in the closed list, and therefore not claims: the mean-versus-median contrast (`inspect.asymmetry`), the
descriptive statistics themselves, centroids, and the group means. Their stated values are still re-read from the Core
result (next table); the verifier adds no predicate for them because the contract's vocabulary is closed and T7 may not
extend it.

### Coverage by fact kind (the 16 kinds `build_facts` produces)

"Re-read" means each stored value of the fact is compared with the Core result by code in `verify._restate`
(a test perturbs every stored value of every kind and requires detection, except the two display constants listed in
section 6). "Predicates" lists the claims derived from the existing sentence.

| Fact kind | Re-read against the Core result | Predicates derived from its sentence |
|---|---|---|
| `relate.association` | coefficient, columns, method, counts, undefined code | `undefined_value` when undefined |
| `relate.direction_strength` | coefficient, sign, band | `association_direction`, `association_strength_band` |
| `relate.exclusion` | the four exclusion counts | `data_quality_issue` (`rows_excluded`) |
| `inspect.scope` | row and column counts | none |
| `inspect.numeric` | counts and eight statistics, undefined list | `data_quality_issue` (`missing_values`), `undefined_value` |
| `inspect.asymmetry` | mean, median, IQR, difference, ratio, direction | none (no vocabulary predicate) |
| `inspect.text` | counts | `data_quality_issue` (`missing_values`) |
| `inspect.missing` | per-column missing counts | `data_quality_issue` (`missing_values`) |
| `compare.scope` | measure, grouping, group and row counts, missing key count | `data_quality_issue` (`missing_group_key`) |
| `compare.group` | counts, five statistics, undefined list | `undefined_value` |
| `compare.extremes` | both group means, difference, ratio | `group_ranking` (highest and lowest), `group_difference_direction` |
| `compare.balance` | largest and smallest group size, imbalance flag, rule, the groups holding them | `data_quality_issue` (`group_size_imbalance`) when imbalanced |
| `cluster.overview` | k, row counts, features, seed, restarts, scaling, inertia | `data_quality_issue` (`rows_excluded`); with `cluster.sizes`: `cluster_sizes` |
| `cluster.sizes` | per-cluster sizes and shares | `cluster_sizes` |
| `cluster.centroid` | id, size, share, standardized centroid, per-feature means | none |
| `cluster.extremes` | highest and lowest cluster mean of a feature | none |

## 4. Reason codes

The vocabulary is closed (`verify.REASONS`, 57 codes; the first revision had 48); every code appears in a table-driven test
case or a dedicated test (a test checks that every code, predicate and fact kind is named in this document).

| Code | Verdict | Meaning |
|---|---|---|
| `evidence_missing` | insufficient | the claim cites no evidence reference |
| `evidence_undefined` | insufficient | the Core value the claim needs is undefined (no coefficient, no mean, fewer than two defined groups) |
| `result_identity_missing` | insufficient | the claim or document carries no result identity |
| `empty_batch` | insufficient | the batch holds no claim; an empty batch is never shown as verified |
| `subject_ambiguous` | insufficient | the subject (or a tied extreme) is a display name shared by several raw names, so the claim cannot be bound to one |
| `context_unconfirmed` | insufficient | the document context or an economic hypothesis has no independently confirmed context to check against |
| `invalid_batch` | rejected | the batch is not a list of claims |
| `input_too_large` | rejected | the batch, an argument or a document list exceeds the documented bounds |
| `invalid_document_shape` | rejected | the document, or a nested part of it, is not the exact `axiom.insight/1` shape |
| `limitation_unexpected` | rejected | the document carries a limitation the result does not call for |
| `limitation_duplicate` | rejected | a limitation id is repeated |
| `context_mismatch` | rejected | the document context differs from the confirmed context |
| `invalid_claim_shape` | rejected | not an object with exactly the claim keys, or an invalid id |
| `duplicate_claim_id` | rejected | two claims in one batch share an id |
| `unsupported_predicate` | rejected | predicate is not in the closed vocabulary |
| `predicate_deferred` | rejected | predicate is in the vocabulary but T1 evidence cannot support it (interval, effect size, diagnostic) |
| `invalid_argument` | rejected | wrong argument keys, types or domain (unknown direction, band, issue, rank; float where an integer is required; empty or duplicate keys) |
| `nonfinite_argument` | rejected | NaN or infinity anywhere in the arguments |
| `invalid_claim_level` | rejected | claim level outside the closed list |
| `claim_level_exceeds_analysis` | rejected | inferential or predictive claim for an analysis that licenses only descriptive claims |
| `causal_claim_not_licensed` | rejected | causal claim level; no operation licenses it |
| `invalid_hedge` | rejected | hedge outside `none`, `tentative`, `hypothesis` |
| `result_identity_mismatch` | rejected | result identity differs from the trusted Core result |
| `evidence_unknown` | rejected | cited evidence id does not exist in the facts of this result |
| `evidence_mismatch` | rejected | cited id exists but its kind or typed path differs from the trusted fact |
| `evidence_kind_not_allowed` | rejected | evidence kind is not an allowed source for this predicate |
| `evidence_subject_mismatch` | rejected | the cited facts do not concern the column, group, cluster or count the claim names |
| `evidence_inconsistent` | rejected | a stored or cited value disagrees with the Core value read independently, or the Core result breaks its own arithmetic |
| `path_unresolved` | rejected | a typed evidence path does not resolve in the Core result |
| `operation_mismatch` | rejected | predicate or issue does not describe this operation, or a document names another operation |
| `column_mismatch` | rejected | claimed column, measure or grouping differs from the result (or the evidence does not concern the claimed column) |
| `method_mismatch` | rejected | claimed correlation method differs from the result |
| `group_unknown` | rejected | claimed group key does not exist in the result |
| `direction_mismatch` | rejected | claimed sign differs from the sign of the Core coefficient |
| `band_mismatch` | rejected | claimed strength band differs from the documented band of the Core coefficient |
| `ranking_mismatch` | rejected | claimed highest, lowest or higher group is not what the Core means give |
| `tie_undisclosed` | rejected | equal means: the claim names fewer groups than are tied, or asserts a strict difference |
| `cluster_count_mismatch` | rejected | claimed k differs from the Core result |
| `cluster_size_mismatch` | rejected | a claimed cluster id or size differs from the Core result |
| `quality_count_mismatch` | rejected | claimed count differs from the Core count |
| `issue_absent` | rejected | the claimed data-quality issue does not occur (count zero, or the imbalance rule is not met) |
| `undefined_not_present` | rejected | the claimed statistic is defined in the Core result |
| `undefined_code_mismatch` | rejected | claimed reason code differs from the Core reason code |
| `limitation_missing` | rejected | a limitation that applies to the claim (or document), including the dynamic truncation and undefined ones, is absent |
| `hedge_insufficient_small_n` | rejected | fewer than `SMALL_N` valid values are involved and the hedge is `none` |
| `contradictory_claims` | rejected | claims about the same subject disagree and this one is not verified |
| `version_mismatch` | rejected | document, template or catalogue version differs from the current one |
| `language_mismatch` | rejected | document language is not `en` or `tr` |
| `insight_hash_mismatch` | rejected | the stored `insight_sha256` does not match the document content |
| `evidence_forged` | rejected | the document's evidence list differs from the facts rebuilt from the Core result |
| `finding_evidence_invalid` | rejected | a finding is malformed, cites another or an unknown fact, repeats a fact, or has a wrong core flag |
| `text_mismatch` | rejected | a finding sentence differs from the template rendering of its fact |
| `headline_mismatch` | rejected | the headline differs from the template headline |
| `core_finding_missing` | rejected | a core fact is not shown, or the findings list is malformed |
| `limitation_text_mismatch` | rejected | a limitation's text differs from the template text |
| `hypothesis_invalid` | rejected | hypothesis is unknown, not applicable to this result and context, or its text differs from the catalogue |
| `hypothesis_mislabelled` | rejected | a hypothesis is not labelled `hypothesis`, or a hypothesis id appears among the findings |

## 5. Verification (actual results)

All commands were run on the branch head named in the pull request, with the locked environment from `uv sync --locked`
(Python 3.12, no new dependency, `uv.lock` unchanged).

| Command | Result |
|---|---|
| `uv run pytest tests/test_insights_verify.py tests/test_insights_verify_revision.py` | 399 passed (206 + 193) |
| `uv run pytest tests/test_insights.py tests/test_insights_service.py` (unchanged Insights tests) | 66 passed |
| `uv run pytest` (whole Python suite) | 1445 passed, 4 skipped (the 4 are macOS-only installer tests); the T1 record gave 1046 passed, 4 skipped, so the difference is the 399 new tests of the verifier (first head: 207) |
| `uv run ruff check .` and `uv run ruff format --check .` | clean |

Frontend (vitest, `tsc`, eslint) and the native Studio build were not run locally: T7 changes no frontend, Rust or
packaged file. CI on macOS and Windows for the exact pushed head is recorded on the pull request, not here.

* **First head: tests were written alongside the code, not strictly before it** (the revision, section 9, was strictly tests first). The invented fixtures and the golden hashes of the
  eight legacy documents were recorded on the unmodified T1 base *before* `verify.py` existed (so they pin the T1
  behaviour, and the legacy-identity test passes unchanged). The first draft of `verify.py` was then written, and the test
  file after it; its failures were fixed in the helper and the module, not by loosening an expectation. This departs
  from the strict "tests first" order of the authorization and is recorded here rather than hidden.
* **Mutation check (local, one-off, not part of the repository).** 15 deliberate faults were injected one at a time into
  `verify.py` (band bound, sign rule, ranking comparison, tie detection, level check, small-n bound, cluster-sum check,
  evidence-forgery comparison, identity check, text comparison, evidence kind/path comparison, method check, subject
  coverage, causal rejection, contradiction grouping); the test file failed for each of the 15. A sixteenth (hedge
  comparison) did not apply because the formatter had reflowed that line, so it was not run. This shows the tests have
  teeth for those faults; it is not a proof of completeness.
* **Legacy documents unchanged.** `insight_sha256` of the eight deterministic fixture documents (four operations, two
  languages) equals the value recorded at T1 head; verification does not modify the document or the Core result.
* **No model, no network.** The module's imports are the standard library plus `facts`, `texts`, `catalogue` and
  `compose` (an AST test), the source contains no socket, subprocess, file or worker reference, and a fresh interpreter
  that imports it loads no `axiom_studio.ax01`, `insights.model`, `service`, `mlx`, `torch`, `socket` or HTTP module.
  No inference, training, download, benchmark or timing was run.

## 6. Gaps and limitations found (recorded, not repaired)

Per the authorization, a template or fact that cannot be verified without a broader change is recorded and left alone.

1. **Tied extremes (template gap, pinned by a test).** `compare.extremes` chooses the first of several groups with equal
   means, so its sentence "Highest group mean ... B" is incomplete when C ties B. The verifier reports `tie_undisclosed`
   for the derived `group_ranking` and `group_difference_direction` claims, and the document is otherwise exact. Fixing it
   needs a fact and template change (and a template version bump), which T7 may not make.
2. **No small-n hedge for correlations (template gap, pinned by a test).** Only the compare document carries a small-n
   caveat (`l.compare_n`, `h.small_groups`). A relate document built on fewer than 10 valid pairs asserts a direction and
   a band with no matching hedge, so the verifier reports `hedge_insufficient_small_n`. Relate and cluster limitations do
   not mention sample size.
3. **Band boundary wording.** The band note says "0.5 to 0.8 strong, above 0.8 very strong"; the code (and so the
   verifier, which pins it) puts exactly 0.8 in `very_strong` (lower bounds inclusive). Unchanged; flagged for wording review.
4. **Bands, the imbalance rule (3 times) and `SMALL_N` (10) are conventions**, not statistical results. They are written
   out in the verifier independently of `facts.py`, and a test pins the imbalance constant and the band grid against the
   fact builder so any drift is noticed, but neither convention has been reviewed by a statistician.
5. **Display-only constants.** `compare.extremes.truncated_input` is not re-derived and `compare.scope.n_shown` is only
   bounds-checked (they record where the builder cut a long list; re-deriving them would copy the builder's constants).
   The `l.truncated` limitation is still required whenever the builder reports a cut. The verifier's own
   `DISPLAY_CLUSTERS` (12) and `DISPLAY_FEATURES` (8) restate what the builder shows, and a test pins them to the builder.
6. **Exact reproduction, not understanding.** Findings are accepted only if they equal the template sentence of a rebuilt
   fact. Free prose, `next` steps, `notices` and follow-up plans are not claims and are not verified. A document that
   passes says: its evidence is the Core's, its sentences are the templates', and the qualitative claims those sentences
   make are consistent with the Core numbers. It does not say the templates are good statistics or good Turkish.
7. **Not independently reviewed.** No statistician or economist reviewed the predicates, bands, hedges or limitations, and
   no native speaker reviewed the Turkish (the verifier checks Turkish text only for exact equality with the existing
   template). The numbers in the fixtures are invented; correctness of the Core is validated elsewhere (EXP-001).
8. **Results with more than 12 clusters or more than 24 columns** are verified against the full Core result for
   predicates, while the documents describe only the first items; the truncation limitation is required (tested).
   `cluster.extremes` is now restated over the **displayed** scope (the first 12 clusters), exactly what the producer
   shows, instead of being skipped.
9. **Tied and truncated cluster extremes (template/fact gaps, recorded, not repaired).** Like `compare.extremes`,
   `cluster.extremes` names the first of several clusters with equal means, and with more than 12 clusters its values
   cover the displayed clusters only (cluster 13 may have the highest mean). In that case the 14-finding cap is already
   full of per-cluster sentences, so no extremes sentence is displayed, only the evidence entry carries it; the
   `l.truncated` limitation is present. The closed vocabulary has no predicate for cluster means, so no claim is derived.
   Both are pinned by tests (`test_known_gap_*`), and the producer is untouched. Analogous truncation by construction (not
   examined further, not repaired): only the first 8 features and the first 24 inspect columns are displayed; the
   `truncated` field and `l.truncated` are the only disclosure.
10. **Fields that are not examined.** `source`, `fallback`, `next`, `notices` and `model` are outside the verifier (see
    `scope`); the verifier cannot say that a model took part or did not.
11. **Claim strength vocabulary is minimal.** There is no "no missing values" or "no difference" claim: only positive
   issues, directions and rankings are expressible.

## 9. Revision after the Technical Lead review (PR #46, comment 7326389414)

The first head `137aeb9` was reviewed and four blocking corrections were requested. Only the verifier was corrected;
`facts.py`, `texts.py`, `catalogue.py`, `compose.py`, the service, every contract and `axiom.insight/1` are unchanged
(`git diff --stat 3379e32 -- src` lists only `verify.py`), and the three recorded template gaps stay open as blocking
integration tasks. "Ten" (`SMALL_N`) remains a provisional descriptive caution policy, not a statistical threshold.

**Order of work (strictly tests first).** `tests/test_insights_verify_revision.py` was committed first (`3be5637`) and run
against the unchanged reviewed verifier: **153 failed, 243 passed** (the failures are the review's four findings, each
as a failing test); the existing file was adjusted only where the contract changed on purpose (empty batch is not
verified, evidence of another subject is rejected, `cluster_sizes` gained `complete`). The verifier was then rewritten
until the tests passed. Three test expectations of mine were corrected during that work, each for a stated reason and none
by weakening what a defect must produce: an `undefined_value` claim may leave its reason code unstated (a true, weaker
claim; the documented contract); a ranking claim that names none of the colliding groups is simply false, so it is
`ranking_mismatch` rather than `subject_ambiguous` (and the verifier was changed to say so); and the unexamined parts of
a document are covered by the producer's integrity hash, so the test now recomputes the hash before showing that their
content does not change the verdict. The revision's known-gap test for more than 12 clusters first assumed an extremes
*sentence* appears in the findings; at 14 clusters the 14-finding cap leaves no room for it, so the test now pins what
actually happens (only the evidence entry carries it).

| Finding of the review | What changed | Tests |
|---|---|---|
| 1. Fail closed on untrusted shapes | types validated before any lookup; nested JSON, unhashable and oversize values yield closed verdicts; bounds (`MAX_CLAIMS` and the others in section 2); `small_n` must be a positive non-bool integer (`ValueError`); empty or malformed batch is never `verified` | every junk value in every position of every claim and document kind |
| 2. Bind claims to evidence subjects | `undefined_value` and `cluster_sizes` bind the cited facts to the named subject by name and typed path; `complete` separates a shown subset from the full count; display-name collisions are `subject_ambiguous` | subject-binding table, collision fixtures (groups, long groups, columns, relate columns) |
| 3. Document limitations and scope | exact dynamic limitation text, shapes, duplicates and allowed ids; independently confirmed context (`confirmed_context`); `scope` marks `source`, `fallback`, `next`, `notices`, `model` unexamined and `complete` is always false | limitation/scope table, context tests, scope tests |
| 4. Extremes | `cluster.extremes` restated over the displayed 12 clusters; intermediate-cluster substitution mutation; collision tests; the tied and truncated cases are pinned as known gaps (section 6, item 9) | restatement, mutation and known-gap tests |

**Measured (local):** 12 deliberate faults in the new logic (empty batch, claim bound, `complete`, cluster-size binding, name binding, ranking collision, limitation extra and duplicate, both context checks, `truncated`, scope completeness) were injected one at a time; 11 were caught. A first pass left three survivors (two ranking-collision guards and the unconfirmed-context reason), which showed test gaps; tests were added and those were then caught. A thirteenth fault no longer applied after a ranking change. The one surviving mutation removes the typed-path comparison inside the
`undefined_value` binding; it is redundant by construction (a cited reference must already equal the rebuilt fact, which
carries that path, and the stored name is compared as well), so it is recorded as an equivalent defence in depth rather
than a gap. This is a one-off local check, not part of the repository, and is not a proof of completeness.

## 10. Closing the recorded gaps in the composed candidate (FINAL-001 Q4, Issue #47; not part of PR #46)

PR #46 stays as accepted (offline-only, producers untouched). On the integration candidate (PR #49), after T4's template
version `/2`, the gaps of section 6 that the Technical Lead made blocking before any claim of verified Insights were
closed with a producer change, a version bump to `axiom.insight.templates/3`, and a verifier update. Tests were written
and committed first (43 of the 70 new tests failed on the composed head before the change).

| Gap (section 6) | Status in template `/3` | How |
|---|---|---|
| 1. Tied compare extremes | closed | `compare.extremes` lists every tied group (`hi_also`, `lo_also`); the sentence reads "B and C tied" (Turkish "B ve C eşit"); the derived ranking claim names all tied groups; a forged or empty tie list is `evidence_inconsistent` |
| 2. No relate small-n caution | closed | dynamic limitation `l.relate_n` when `n_used` is below 10; the verifier expects it exactly (text and presence), and a relate claim derived from such a document is hedged `tentative` |
| 3. Band boundary wording | closed | band note now states the inclusive bounds ("from 0.5 to under 0.8 strong, 0.8 or above very strong"; Turkish "0,8 ve üstü"); the code boundaries are unchanged and pinned (0.0999, 0.1, 0.2999, 0.3, ... 0.8) |
| 9. Tied and truncated cluster extremes | closed | `cluster.extremes` lists tied clusters and states `n_shown` and `n_total`; with more than 12 clusters the sentence says "Among the first 12 of 14 clusters only"; restated over the displayed scope |
| T4 `corr_matrix` and `/2` | reconciled | `corr_matrix` is a descriptive operation for the verifier; all five matrix fact kinds are re-derived independently from the Core result (own pair enumeration, own strongest-pair rule with ties, own band table); `l.undefined` is expected for undefined matrix pairs; column names that render identically are `subject_ambiguous`; no claim exists for a matrix (the closed vocabulary has none) |

"Ten" remains a **provisional descriptive caution policy**, not an inferential threshold; it is a parameter of the trusted
caller (`small_n`) and equals the producer constant by a test. No new reason code was needed (57 codes).

**Old and new golden evidence (retained, not rewritten).** The eight legacy `insight_sha256` values at template `/1`
(`LEGACY_HASHES`, T1 baseline) and at `/2` (`TEMPLATE2_HASHES`, composed tree) stay in the tests beside the new `/3`
values (`TEMPLATE3_HASHES`). Before the change, the SHA-256 of every finding sentence, headline and limitations list of
seven fixture families was recorded at `/2`; after it, every one is byte-identical except the one relate sentence whose
band note was reworded. The new Turkish wording (band note, tie phrases, `l.relate_n`) was written by the implementer and
has **not** been reviewed by a native speaker.

**Remaining before runtime wiring (unchanged):** confirm raw-identity binding of confirmed context including cleaned-name
collisions, resource budgets, and strict serialization at the real runtime boundary; the report is still a partial
document check, not a clearance to display a document; no expert or native-language review; no model evaluation.

## 7. Integration gates (not part of T7)

T7 stops at an offline regression guard. Before any runtime use, each of the following needs its own authorization:

* wiring the verifier into the Insights service or any model-assisted path (T7 adds no operation, protocol field or UI);
* the `axiom.insight/2` claim layer and its migration, report export, an expanded assistant;
* a template or fact change to close gaps 1 to 3 and 9 (requires a `TEMPLATE_VERSION` bump, new golden hashes and review);
* review of the predicates, bands, hedge policy and wording by a statistician or economist and a native Turkish speaker;
* any evaluation of model-proposed claims (needs the independent evaluation, ADR 0020, and a model-run authorization);
* T1's exact-head Studio CI debt and T6 acceptance remain separate gates and are not changed here.

## 8. Re-running

```
uv sync --locked
uv run pytest tests/test_insights_verify.py tests/test_insights_verify_revision.py   # this ticket
uv run pytest tests/test_insights.py tests/test_insights_service.py   # unchanged Insights tests
uv run ruff check . && uv run ruff format --check .
```
