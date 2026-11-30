# INT-001A executive memo

Date: 2026-11-30. Status: **proposal for technical review; no code, model run, training, benchmark or held-out access
was performed.** Issues #27 and #28. Read order for the rest of the package: this memo, then
[EVIDENCE_AND_FAILURES.md](EVIDENCE_AND_FAILURES.md), [ARCHITECTURE_OPTIONS.md](ARCHITECTURE_OPTIONS.md),
[TICKETS_AND_DEPENDENCIES.md](TICKETS_AND_DEPENDENCIES.md).

## 1. The answer in one paragraph

Do not treat the live failures as a signal to fine-tune harder. Nothing in the evidence shows what the installed
adapter can or cannot do, because its task accuracy was never measured. What the evidence does show is that the current
design asks one small statistical model to do five jobs at once (understand the request, resolve columns, judge
feasibility, copy explicit parameters, decide when to refuse) and gives it no structure that makes the infeasible
impossible to emit. The failure classes visible in the live record (operation choice, infeasible slots, an unread
explicit parameter, a task the adapter was never trained on) can each be attacked with a deterministic or constrained
component, without any training. The recommended path is a **staged hybrid**: a deterministic understanding layer
decides what it can and says when it cannot; a schema-conditioned constraint removes infeasible outputs from the model's
reach; an independent verifier checks the model's proposal against the request; the Guard and the person remain the only
path to execution. In parallel, the Core grows by independently verified methods, and an **independent, human-authored
evaluation** is built before any model is trained or compared. Fine-tuning is the last stage, entered only if residual
errors are attributable to model capacity or coverage.

## 2. What the evidence supports, and what it does not

| Statement | Status |
|---|---|
| In the five recorded live requests the validator and Guard blocked every wrong or unusable output; nothing wrong executed | observed in the STUDIO-005 record; safety property to preserve |
| Request 1/4 ("is there a relationship?") produced a Compare plan on two numeric columns and was refused for `wrong_column_kind` | observed; the columns were probably right and the operation wrong (conditional on the dataset's column order) |
| Request 3 ("4 clusters") returned `missing_cluster_count` although k is in the text | observed; the cause is not determined (H-A, H-C, H-F predict the same symptom) |
| Insights selection failed validation twice | observed; the sub-code was not recorded, so the cause is undetermined |
| The installed adapter reaches any particular task accuracy | **unmeasured**. The 31/160, 12/160 and 73/160 figures belong to EXP-010's pilot adapter, the untuned model and Rules v0.1, on an AI-reviewed draft corpus |
| TR04's training loss fell from 2.191 to 0.0996 | a diagnostic of fitting, not a measure of task quality; no generation was scored |
| Capacity of Qwen3-1.7B is the limit | **not shown** (H-G is deliberately last) |

## 3. Findings

1. **Failure is mostly structural, not only statistical.** Infeasible slots (a group-by on a numeric column, an operation
   with no eligible columns) and unread explicit parameters can be caught or prevented without a model.
2. **The measurement instrument is the larger gap.** The ledger records no failure sub-codes, the validation set has been
   seen by many experiments, gold labels allow one acceptable outcome per request, and no evaluation has human-authored,
   independent items. Without this, no change, including a better model, can be shown to help.
3. **The Insights model task is mismatched.** The adapter was trained only on planner JSON; Insights selection is a
   closed-set choice with no ground truth. The deterministic fallback is already the shipped behaviour and stays.
4. **The Core is the real asset and the real ceiling.** Four operations cannot answer an economist's next question
   (a correlation matrix, an interval, an effect size, a regression with robust errors). Each added method needs the
   same discipline as the first four: an independent oracle, frozen tolerances, metamorphic tests and a reviewed method
   card.
5. **The hardware is sufficient for a staged hybrid, not for a large local model.** On 16 GB with a 153 GB/s memory
   bandwidth, the incumbent's measured 36.2 tokens/s is within 4 % of the bandwidth bound for its bytes per token
   (arithmetic in `RESOURCE_AND_RELEASE_GATES.md`). A 4B-class candidate fits for inference but a 4B fine-tune is hard
   under the project's 10 GB ceiling. This is an estimate, not a measurement.
6. **Three discrepancies need the technical lead** (details in `EVIDENCE_AND_FAILURES.md`, section 7): an ADR numbering
   collision between the TR and Studio branches; a state-consistency gap in the R1 preview pointer (`_latest_view`
   versus the Guard record), with no authorization bypass found by reading; and a conflict between the roadmap and the
   AGENTS.md scope lock for forecasting and retrieval.

## 4. Recommended roadmap

Detailed stages, exit gates and rollback: `ARCHITECTURE_OPTIONS.md` section 7. Gates and thresholds:
`RESOURCE_AND_RELEASE_GATES.md` section 6. Acceptance numbers are **proposed** and must be frozen by the owner before
any measurement.

| Stage | What | Needs no model | Exit evidence (proposed) |
|---|---|---|---|
| S0 | Failure sub-codes and route labels; mask enumeration tests on synthetic schemas | yes | enumeration shows every masked string passes the validator or is a rejected case |
| S1 | Deterministic understanding layer in shadow, then for the clear gate | yes | clear-gate precision and coverage with intervals; Rules v0.1 stays selectable |
| S2 | Constrained decoding on the incumbent in shadow; constrained versus unconstrained comparison | needs run authorization | structural validity at least 99 % by construction; semantic quality not worse |
| S3 | Pre-registered bake-off of the incumbent and up to three candidates | needs authorization | selection by the frozen rule; the registry keeps the incumbent otherwise |
| S4 | Evidence-grounded Insights, method cards, reports; Core+ methods in parallel | Core+ yes | expert rubric; automatic grounding gates; zero fabricated numbers |
| S5 | Fine-tuning, only if S1-S3 residuals are attributable to the model | needs separate authorization per stage | pre-registered gain on the independent evaluation, no regression on severe errors |

Release gates G-A to G-K (accepted-plan precision at least 95 %, semantic exact match at least 90 %, zero severe S1
events with the upper bound stated, Turkish within 5 points of English, resource and rollback gates) are in the
resources document. They are targets to be fixed by the owner before data collection, not results.

## 5. Proposed first tickets

Roadmap labels only; none is opened or approved (Issue #27). Full table with dependencies and boundaries:
[TICKETS_AND_DEPENDENCIES.md](TICKETS_AND_DEPENDENCIES.md).

1. **T1, failure sub-codes and route labels** (small, additive, no behaviour change). It makes every later ledger
   diagnostic.
2. **T2, deterministic understanding layer v0, shadow only** (no model). It carries the parameter and feasibility logic
   and is the base for T3.
3. **T4, CORE-PLUS-1a, correlation matrix with an explicit missing-data policy** (Core; needs the owner's scope and the
   dependency decision D-3). First of the independently verified methods.

Also proposed and independent of those: **T0**, a small fix to keep the preview pointer consistent with the Guard (on
PR #26 or separately, the technical lead decides); **T5**, a read-only compatibility audit of the pinned runtime; **T6**,
the evaluation package; **T7**, a deterministic claim verifier for Insights text.

## 6. Decisions requested (D-1 to D-11)

Recommendations are in `TICKETS_AND_DEPENDENCIES.md` section 3. In order of how soon they block work:

| ID | Decision | Blocks |
|---|---|---|
| D-11 | Assign ADR numbers (collision between TR and Studio branches). This package uses 0017 to 0020 | accepting any ADR here |
| D-2 | Accept ADR 0017 and 0018 | T1 to T3 |
| D-3 | Dependency policy: `scipy` direct and pinned; `statsmodels` and a high-precision library as development oracles only; no `pandas` | T4 |
| D-5 | Accept the engine-identity change for Core+ (replay of older Passports compares numerically) or require a Passport 2 | T4 |
| D-1 | Amend the AGENTS.md scope lock for method cards by lookup now; benchmark forecasting later; no retrieval beyond lookup | CP3 and method cards |
| D-7 | Evaluation governance: consent, licence, compensation, author count (20), sealed-test custody | T6 collection |
| D-6, D-8, D-9 | Product language for inference; pause Insights model selection; policy for relationship questions without a method | wording and S4 |
| D-4, D-10 | Stationarity route (defer); compute authorization (not now) | CP3, S2 |

## 7. Risks that could change this recommendation

- The deterministic layer covers too little of real traffic to matter. Measured first, in shadow, before it routes.
- mlx-lm 0.32.2 may not load the newer candidate architectures. Ticket T5 checks; until then they are unverified.
- Constraining output may lower semantic quality (REF-058). The constrained-versus-unconstrained comparison is a gate.
- The author pool or the expert reviewer may not exist in time. Without them the independent evaluation, and therefore
  every claim of improvement, stays blocked; the roadmap says so rather than substituting model-written items.
- Scope growth: Core+ methods are each a research and verification effort; the plan sequences them and requires an
  independent oracle for each.

## 8. What this research did not do

No model was loaded, run, downloaded or trained. No benchmark was run and no held-out or sealed file was opened (the
TR04 held-out rows were never executed and were not read here). No application was installed and no runtime code was
changed. PR #26 and the protected branches were read, not modified. Sources and reading depth: [SOURCES.md](SOURCES.md).
The proposed numbers (thresholds, sample sizes, budgets) are arithmetic from cited figures or explicit proposals; none is
a measurement of the new design. Four statuses are kept apart throughout: **proposed, implemented, measured,
independently verified**. Everything here is *proposed*.

## 9. Checks the reviewer can repeat

- Read `docs/evidence/CLAIMS.md` entries C-INT-01 to C-INT-08 for what is and is not claimed.
- Compare each REF cited in these documents with `REFERENCES.md` and `SOURCES.md` for reading depth.
- Confirm the diff is documentation only (no change under `src`, `tests`, `studio`, or lock files) and that
  `docs/evidence/intelligence-001/SOURCE_SNAPSHOT.json` parses and contains no absolute path.
- The `_latest_view` finding is by reading `src/axiom_studio/service.py` at `1a7c3fee`; the proposed test is in T0.
