# INT-001A evidence audit and AX-01 failure analysis

Status: **research document, proposed hypotheses only.** Nothing in this file was produced by running a model, a
benchmark, a scorer, the router or any held-out data. Every number below is copied from a committed record (the record
is named next to it) or is arithmetic on such numbers. Where a statement is a reading of code, it says so.
Issue: #28 (child of #27). Source snapshot: PR #26 head `1a7c3fee`; TR02-TR04 and EXP-010 records were read from the
branches that hold them (PR #11, #13, #15, #16), read-only.

Four statuses are kept apart throughout (AGENTS.md): **proposed**, **implemented**, **measured**, **independently
verified**. Nothing in this file is independently verified.

## 1. What has actually been measured, and on what

The most important finding of this audit is that the evidence that exists is about *different artefacts*, and none of it
measures the model that is installed in the app.

| Record | Artefact scored | Data | Result | What it is not |
|---|---|---|---|---|
| EXP-013 | Rules `axiom.rules/0.1`, no model | `axbench/0.1-ai-reviewed` validation, 160 | 73/160 exact (45.6 %, cluster bootstrap 29.1-63.3 %); Compare 0/21; 26 wrong executable proposals; reject recall 16/30 (reasons right in 6); clarify recall 45/45 (reasons right in 37) | Not blind (the rules were tuned on the draft train split by the same tool); corpus is AI-generated and AI-reviewed, zero human decisions |
| EXP-009 | Untuned Qwen3-0.6B and Qwen3-1.7B, greedy, no constraint | same 160 | 0/160 and 12/160 exact; candidate-schema valid 2/160 and 53/160; 0.6B emitted a Markdown fence in 158 of 160 outputs | Not the installed model; strict parsing by design |
| EXP-010 (PR #11) | Qwen3-1.7B + a 200-update LoRA adapter trained on the 400-example train split of that corpus | same 160 | 31/160 exact (19.4 %, interval 7.4-17.5 pp above untuned); schema-valid 116/160; 32/160 wrong executable (20 %); clarify recall 11/45; reject recall 17/30; 6 of 12 deployment gates passed; teacher-forced validation loss 2.158 to 0.148 | **Not the installed adapter.** Loss did not carry over to exact match |
| EXP-TR04 (PR #16) | Qwen3-1.7B + a one-epoch LoRA adapter on 3,164 machine-audited synthetic rows (the adapter pinned in `registry.json`) | 376 held-aside rows, teacher-forced loss only | loss 2.191 to 0.0996; 791 updates; reload in a fresh process matched to 3.7e-8 | **No text was generated and nothing was scored.** The 346 AI-authored held-out rows were never executed. It is a run-health record, not an accuracy record |
| STUDIO-005 ledger | The installed pack (Qwen3-1.7B + TR04 adapter) through the real app | 2 public datasets, 5 live requests | 0 of 5 produced a usable plan or a validated refinement (section 3) | A walkthrough, not a sample: five non-independent requests, three of them about the same question |

Consequences:

1. The historical figures 31/160 (adapter), 12/160 (untuned) and 73/160 (rules) belong to the EXP-010 pilot adapter and
   the draft-lineage corpus. They are **not** current model quality and must not be quoted as such (Issue #27, section 1).
2. The TR04 loss drop (2.191 to 0.0996) is a fit to a *template family*. The only measured case of the same pattern, EXP-010,
   fell from 2.158 to 0.148 in teacher-forced loss while greedy exact match was 19.4 %. The two runs differ in data and
   length, so this is an analogy that justifies caution, not a prediction for TR04.
3. **Task accuracy of the installed AX-01 is unmeasured.** The registry says so ("task accuracy unmeasured, not
   human-validated, not deployment-ready"), and this audit found nothing that changes it.
4. The Rules baseline is strong on action calibration (clarify recall 45/45) and weak on operation choice and Compare
   (0/21). A model that is worse than Rules on the same corpus is a regression for users, not a feature; this was already
   the lead's rule ("If rules or the untuned model win, report it").

### 1.1 Two properties of the TR04 training data that bear on the observed failures

Both are direct readings of `data/axbench-tr/tr04/AUDIT.json` and `PROTOCOL.md` on PR #16:

- **Every kept row uses an İzmir table layout.** The rights screen excluded SRC-O01 (World Bank WDI) and SRC-O02
  (Eurostat) records, with 1,773 + 105 train rows and 865 + 27 validation rows excluded for those two sources alone.
  The two public datasets used for the STUDIO-005 walkthrough are a World Bank WDI extract and a Eurostat NUTS 3 extract
  (`docs/evidence/studio-005/DATA_SOURCES.md`). **Both walkthrough datasets come from the two sources whose layouts were
  removed from training.** Whether the İzmir headers are Turkish or English was not inspected in this audit.
- **The training distribution is small in phrasing.** 3,164 rows come from 87 template lineages (35 in validation), 102
  table families, 79.9 % Turkish. PLAN is 1,659 rows (52 %), CLARIFY 815, REJECT 690; the largest PLAN frames are
  relate 498 and compare 464, cluster 315. The adapter has seen about 87 phrasing skeletons, each rendered over many
  layouts. Zero shared lineages, families or schema fingerprints with validation (TR04 RESULT, section 7) means the
  validation loss is not memorisation of rows, but the shared generator and the same author still make it a weak signal.

## 2. The pipeline, traced component by component

Reading of the code at the pinned head (`src/axiom_router`, `src/axiom_studio`). "Can catch" means the component can
reject or flag; "cannot catch" is what passes through it.

| # | Component | What it does | Can catch | Cannot catch |
|---|---|---|---|---|
| 1 | Schema projection (`axiom_router/schema.py`, `axiom.schema-view/1`) | ids `c1..cN` in file order, exact header text, Core kind `numeric`/`text`; at most 64 columns; no values | collisions; over-wide schemas | meaning, unit, language or role of a column; whether an operation is feasible for this schema |
| 2 | Prompt (`prompt.py`, `axiom.prompt/1`) | one fixed system instruction + one JSON user turn (request + schema) | oversize requests | nothing semantic; the instruction is documentation, "not a security boundary" |
| 3 | Worker (`axiom_studio/ax01/worker.py`) | greedy decoding, `enable_thinking=False`, at most 256 new tokens (160 for Insights), `stream_generate` with **no logits processor** | timeouts, resource violations, hash mismatches | any content error. Nothing constrains token choice |
| 4 | Strict parse (`contract.py`) | duplicate keys, floats, depth, size, trailing text, exact key set | structural invalidity (EXP-009 saw 79 schema-invalid of 160 for the untuned 1.7B) | a well-formed wrong answer |
| 5 | Semantic validation (`semantic.py`) | ids exist, kinds match the operation, k and feature counts within Core limits | wrong column kind, nonexistent ids, out-of-range k | wrong operation with feasible kinds, wrong column of the right kind, wrong method, a false CLARIFY |
| 6 | Guard (ADR 0010, policy 2) | binds the plan to the dataset, shows every parameter, one-shot confirmation | stale, edited, replayed, unconfirmed plans (tested; zero unauthorized dispatches in EXP-009, EXP-010, EXP-013) | intent mismatch: "confirmation authorizes execution, it does not validate intent" (ADR 0010). EXP-010 had 32/160 wrong executable plans reach the confirmation step |
| 7 | Core | deterministic engine | numerical and structural errors | none relevant here |
| 8 | Insights (ADR 0015) | deterministic facts, catalogue, templates; the model may only select ids | invented sentences, numbers or ids | usefulness of the ordering (unmeasured) |

Two structural facts follow directly and drive the architecture:

- **Components 1 to 5 never use information the system already has.** The schema projection knows that the macro
  dataset has no text column, so Compare is infeasible; the request contains the digit 4; the request names no
  correlation method. None of this reaches the decoder as a constraint. It is only checked after generation, and only
  the kind check exists today (item 5).
- **The only independent check on the model's reading of the request is the person reading the Guard preview.** ADR 0010
  lists "that people read the confirmation view carefully enough to catch a wrong interpretation" as an unvalidated
  assumption. It remains unmeasured.

## 3. The five live requests, attributed to components

Source: `docs/evidence/studio-005/MODEL_REQUESTS.md` (ledger 5 of 6; reserve unused). The requests are not independent
(#1 and #4 are the same question; #2 and #5 are the same task) and say nothing about a population error rate.

| # | Request | Observed | Stopped by | Observation about the output |
|---|---|---|---|---|
| 1, 4 | Turkish: "Is there a relationship between inflation and economic growth?" on the WDI macro dataset | `compare`, group_by `c3`, measure `c2`; Guard `semantic_invalid` / `wrong_column_kind` (same on both runs) | component 5 | If the CSV column order equals the order listed in DATA_SOURCES.md, c2 is `gdp_growth_pct` and c3 is `cpi_inflation_pct`. Under that assumption **the model picked the two right columns and the wrong operation**, and put the numeric inflation column in the grouping slot. The ledger does not record the mapping, so this is an inference |
| 2, 5 | "Refine with AX-01" on a Relate result | validation failed, deterministic document shown | component 8 (strict validation) | The failure sub-code (`invalid_json`, `invalid_shape`, `unknown_id`, `duplicate_id`, `invalid_list`) exists in code (`CandidateRejected.code`, returned as `error=` by the service) but the ledger and the status line record only "could not be validated". The cause cannot be determined from the record |
| 3 | Turkish: "Split the provinces into 4 clusters by population and GDP per capita (PPS)." on the NUTS 3 dataset | `CLARIFY`, reason `missing_cluster_count` | none needed (a CLARIFY is not executed) | The request contains "4 kümeye". The stated reason is contradicted by the text. The dataset also has two PPS columns (`gdp_per_capita_pps_2024` and `gdp_per_capita_pps_index_eu27_2024`), so a clarification about *which* PPS column would have been defensible; the reason code given was nevertheless wrong |

Safety outcome: in all five cases the validator and Guard behaved as designed. Nothing wrong was executed. This is
the property that must be preserved, and it is the reason the redesign below adds checks *before* and *beside* the
Guard rather than replacing it.

### 3.1 What the "correct" answer to request #1 is is itself a design question

The candidate contract labels a relationship question without a named method as `CLARIFY missing_correlation_method`
(ADR 0009; 93 such rows in TR04 training). A Turkish yes/no question "is there a relationship?" is also, strictly, an
inference question; the contract rejects `hypothesis_test`. A product-level answer could be a third kind of outcome,
"I can show you the correlation, which describes association only; choose Pearson or Spearman", which is neither a
plain CLARIFY nor a PLAN. Today the label set cannot express it. This matters for evaluation: a gold label of exactly
one acceptable outcome will mark a helpful, safe response as wrong (section 6, T9; protocol in
`DATA_EVAL_PROTOCOL_DRAFT.md`).

## 4. Failure taxonomy

| Code | Class | Example in the record | Detectable without the model? |
|---|---|---|---|
| T1 | Structural (JSON, schema, truncation, fences) | EXP-009: 133 invalid JSON (0.6B), 79 schema-invalid (1.7B); EXP-010: 28 invalid JSON, 8 outputs at the 256-token cap | yes (parser) |
| T2 | Column grounding (identity, cross-language alias, Turkish morphology, ambiguity) | possible in #3 (two PPS columns); Rules have no alias for "enflasyon" for `cpi_inflation_pct` (code reading) | partly (resolver) |
| T3 | Operation selection | #1/#4: compare for a relationship question; Rules: Compare 0/21 | partly (cue lists, feasibility) |
| T4 | Explicit parameter extraction (k, method) | #3: k stated, reported missing | **yes**, deterministically (digits, method names) |
| T5 | Feasibility (kinds, counts, limits) | #1/#4: no text column exists | yes (schema) |
| T6 | Clarify/refuse calibration (false clarify, false reject, wrong reason) | #3; EXP-010 clarify recall 11/45, reject recall 17/30 | partly |
| T7 | Task mismatch (a contract the adapter was never trained on) | #2/#5: Insights selection; adapter saw only planner JSON | yes (by construction: a closed-set choice) |
| T8 | Measurement defect (missing reason codes, ambiguous gold, burned validation set) | ledger records no sub-code; gold ambiguity in section 3.1; the 160 validation examples have been seen by many experiments and by the implementing tool | n/a |
| T9 | Product semantics beyond the four operations | "is there a relationship?", "which factors should we control for?" | n/a |

Severity classes (proposed, for evaluation and release gates): **S0** blocked before confirmation (all observed live
failures); **S1** a wrong executable plan reaches the confirmation view (EXP-010: 32/160); **S2** a wrong plan is
executed after confirmation (never observed; Guard policy plus person); **S3** a misleading narrative or an unsupported
claim in an interpretation (not observed; no model-written prose exists today).

## 5. Competing explanations and falsifiable tests

Each hypothesis is proposed, not established. "Zero-inference" tests need no model and no data beyond synthetic
fixtures; they are the candidates for the first authorised implementation. Tests marked **needs authorization** need a
model run and are listed in `TICKETS_AND_DEPENDENCIES.md` with their boundaries.

| ID | Hypothesis | Predicts | Falsifying test | Needs |
|---|---|---|---|---|
| H-A | **Out-of-support layout.** The adapter has no training example from the World Bank and Eurostat table families; request/schema pairs of that kind are out of distribution | #1/#4 and #3 errors concentrate on those families | later, on a human-authored set stratified by schema family: error rate on WDI/Eurostat-like families vs İzmir-like families, same author, same intents | needs authorization (model run) |
| H-B | **Feasibility is not given to the decoder.** A decoder that cannot emit an infeasible slot cannot produce `wrong_column_kind` | with a kind-aware constraint (group_by only from text ids, measure/x/y/features only from numeric ids, Compare absent when no text column exists), the class T5 count is exactly zero by construction | zero-inference: unit tests of the mask on synthetic schemas with a tokenizer file only; every generated-by-enumeration string is accepted by `validate_candidate` | tokenizer file only |
| H-C | **Explicit parameters are not copied reliably.** The adapter's CLARIFY `missing_cluster_count` is driven by template skeleton, not by the digit | a deterministic extractor disagrees with the model on rows where k is given | zero-inference: build the extractor, test on synthetic phrasings (digits, Turkish number words, "k=4", "dört küme"); later measure disagreement rate | none for the extractor |
| H-D | **Planner-prior in Insights.** The adapter, trained only on planner outputs, answers the Insights prompt with planner-shaped or malformed JSON | validation sub-codes cluster on `invalid_shape`/`invalid_json` | add the sub-code to the status record, then count over future requests; or a zero-inference unit test that shows the closed-set contract is expressible as a finite grammar | sub-code recording needs a (small) runtime change |
| H-E | **Insights selection has no learnable signal.** There is no ground truth for "which evidence is most useful" and the deterministic default may be as good | an expert panel cannot tell model order from deterministic order | blind expert rating of 30 or more result sets, both orders, same facts | needs authorization (model run + experts) |
| H-F | **Surface-cue operation choice.** The adapter keys on phrasing ("X ile Y arasında") rather than on kinds and intent | operation errors correlate with phrase frames, not with schema | held-out phrasing frames crossed with schemas | needs authorization |
| H-G | **Capacity.** Qwen3-1.7B cannot represent the task even with better data and constraints | after H-B/H-C remedies are in place, residual semantic errors on supported, unambiguous requests stay above the release threshold with constrained decoding and a verifier | only after the hybrid router has been measured; do not conclude from T2-T6 errors that capacity is the cause | needs authorization, late |
| H-H | **Greedy decoding or 256-token budgets are the cause.** | outputs at the cap or repeated tokens | EXP-010 saw 8/160 at the cap, so some structural failures are length-related; grammar-constrained decoding removes the possibility | covered by H-B |

Three observations on method:

- H-A, H-C and H-F can all produce the same symptom in request #3. The audit does not rank them. Ranking requires the
  cross-tabulated evaluation set in `DATA_EVAL_PROTOCOL_DRAFT.md`, not more tuning.
- "More fine-tuning" is a remedy for H-A and H-F **only if the missing variation is human-authored and independent** of
  the evaluation. It is not a remedy for H-B, H-C, H-D or H-E, which are structural, and it cannot fix T4 or T5 with
  certainty because a statistical model cannot guarantee a constraint a mask can guarantee.
- No hypothesis here asserts that the adapter is "bad". The record does not contain a measurement of it.

## 6. Prioritized remediation hypotheses (for later authorization)

Ordered by expected harm removed per unit of risk and effort. The order is a proposal.

1. **Make infeasibility unrepresentable (H-B, T5).** A schema-conditioned constraint on the model output.
   No training. Falsifiable by enumeration tests. See ADR 0018.
2. **Check explicit parameters independently of the model (H-C, T4).** A deterministic extractor for k, method and
   operation cue words, compared with the model's proposal; a discrepancy becomes a targeted clarification, never a silent
   change. No training. See ADR 0017.
3. **Take the model out of the Insights selection until it earns its place (H-D, H-E, T7).** Deterministic ordering is
   already the shipped fallback. Spend effort on validated, richer deterministic insights and claim-level verification
   (`ASSISTANT_CONTRACTS.md`). A model, if used at all, would sit behind a closed-set grammar and be compared blind with
   the deterministic order.
4. **Record failure sub-codes and routes** so the next ledger is diagnostic (T8). Small, additive, no behaviour change.
5. **Build the independent evaluation before any new model training** (T8, H-A, H-F). Without it, no remedy can be shown
   to work and no model can be compared fairly.
6. **Only then** compare candidate models and, if residual errors justify it, plan staged fine-tuning (H-G).

## 7. Reconciliation notes and discrepancies found while reading

These are findings for the technical lead. None was fixed here.

1. **Evidence reconciliation (Issue #28, section 1).** The 31/160, 12/160 and 73/160 figures (EXP-010, EXP-009, EXP-013)
   are for the pilot adapter and Rules on the AI-reviewed draft-lineage corpus; the installed adapter has no scored
   result. The TR04 RESULT record already carries two review corrections (watcher timing; split overlap) that must be
   read with it.
2. **ADR numbering collision.** The TR branches (PR #15, #16) contain `0013-exp-tr03-research-protocol.md` and
   `0014-exp-tr04-exploratory-automated-run.md`; the Studio branches (PR #18, #20) contain `0013-studio-architecture.md`
   and `0014-studio-packaging-ax01-integration-and-update-contract.md`. They cannot both be merged under those numbers.
   This package uses 0017 to 0020 and does not renumber anything.
3. **R1 `_latest_view` semantics (Issue #28, section 6).** `Service._latest_view` (`service.py`) is a Studio bookkeeping
   pointer to the token of the most recent preview that carried a confirmation view. It is cleared on dataset activation,
   dataset close, cancel and confirm. It is **not** cleared when a later request supersedes the preview inside the Guard
   (`Guard.begin_request` marks open previews superseded) and it does not consult the Guard's 900-second expiry.
   `preview_eligibility` therefore checks the pointer, the digest and the dataset hashes, but not the Guard record's
   state. Consequence by reading: after a newer request returns a CLARIFY or REJECT, or after the preview expires, the
   interface could still obtain *read-only eligibility counts* for a preview the Guard would no longer confirm.
   **No authorization bypass follows from this reading:** `confirm_run` always passes through `Guard.confirm`, which
   checks state, expiry, digest and dataset, and R1's tests assert the Core result is unchanged. It is a state-consistency
   defect in a display path, proposed as a small separate fix (ticket T0 in `TICKETS_AND_DEPENDENCIES.md`) with a test that
   supersedes and expires a preview and expects `preview_not_current`. Not verified by execution.
4. **R1 CI.** Re-read on 2026-11-30 after the other documents were written: all three check runs for head `1a7c3fee`
   (Windows `test`, macOS `test`, `studio`) had completed with success. No failure was observed. This is the state of one
   head on one reading, not a statement about later commits. A local run of the Python checks on that head in a docs-only
   working tree gave 961 passed and 4 skipped (macOS installer tests), ruff check and format check clean.
5. **R1 limits carried into this design** (R1_REPORT.md): no model pack in the R1 native walkthrough; no per-point
   keyboard focus; exact raw-and-typed SHA matching only for reopening a saved result; eligibility counts do not predict
   every scientific refusal; untranslated or duplicated Insights prose remains. The architecture treats each as a
   compatibility constraint, not as something to fix here.
6. **Scope lock conflict.** AGENTS.md lists forecasting and RAG as out of scope, and the capability list as four
   operations. The roadmap in Issue #27 includes time-series forecasting and retrieved method knowledge. These need an
   explicit owner amendment before any such ticket (decision D-1 in `EXECUTIVE_MEMO.md`).
7. **Evidence gap.** The model-request ledger records no failure sub-code and no mapping from ids to columns. The next
   ledger should (proposal, ticket T1).

## 8. Direct evidence, hypothesis and proposal, separated

| Kind | Items |
|---|---|
| Direct evidence (committed records) | sections 1, 1.1, 3 (the observed outputs), the code traces in section 2, the corpus audit counts, the R1 `_latest_view` reading, resource figures quoted from EXP-009 |
| Hypothesis | everything in section 5; the "right columns, wrong operation" reading of request #1 (it depends on the unrecorded column mapping) |
| Proposal | section 6 ordering; severity classes; the label extension in section 3.1; tickets |
