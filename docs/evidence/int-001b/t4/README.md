# INT-001B T4: correlation matrix (`relate.corr_matrix`), CORE-PLUS-1a

Issue #34; Technical Lead start authorization: Issue #34 comment 7292660135. Branch stacked on the exact T1 head
`3379e322fbe9935b6481c5d0b7b53c4eb3f3238b` (PR #37); draft pull request targeting the T1 branch. Independent of T2 and
T3 (PR #38, #39): nothing from them was merged, cherry-picked or rebased, and T6 was not started.

Status of everything below: **implemented on a draft branch and tested on synthetic fixtures; not merged, not released,
not installed. Expert review of the method: pending.** No model was loaded or asked; no benchmark, timing, held-out or
human data.

## What changed

| Area | Change | Where |
|---|---|---|
| Plan | new tag `corr_matrix` (required `columns` 2..64 distinct, `method`, `missing`); old plans unchanged | `src/axiom/plan.py` |
| Result | `axiom.result.corr_matrix/1`, method id `relate.corr_matrix` | `src/axiom/ops_corr_matrix.py` |
| Caps | 2..64 columns and at most `max_columns`; work proxy at most 200,000,000 (`corr_matrix_workload_too_large`) | `src/axiom/plan.py` |
| Cancellation | optional `cancel` callable in `execute`/`run`, checked between cells; Studio `cancel_run` and a Stop button | `src/axiom/engine.py`, `src/axiom_studio/service.py`, allow-lists, `BuilderScreen.tsx` |
| Passport | schema variant, internal-consistency checks, agreement rules (coefficients by the correlation criterion; diagnostic non-gating) | `passport_schema.py`, `passport.py`, `agreement.py` |
| Guard | manual route only (`MANUAL_ONLY_OPERATIONS` is `{"corr_matrix"}`; other sources refused with `core_plan_invalid`) | `src/axiom_router/guard.py` |
| Preview | read-only eligibility: per-column counts, listwise rows used/excluded, pairwise pair-count range and pairs below the minimum | `src/axiom_studio/display_ops.py` |
| Interface | accessible heat-map table (selected order, fixed [-1, 1] scale, null drawn apart, per-cell `n` and reasons), sortable pair table, diagnostic card; EN/TR strings | `studio/src/components/CorrMatrix.tsx` and others |
| Insights | deterministic only (`deterministic_only`; AX-01 never asked); strongest pairs exclude the diagonal and keep ties; no hypotheses | `src/axiom_studio/insights*` |
| Registry and cards | `axiom.method-registry/1`; method cards EN/TR, expert review pending | `src/axiom/method_registry.py`, `docs/methods/` |
| Dependency | `scipy==1.18.1` direct pin; lock gains two dependency lines only | `pyproject.toml`, `uv.lock` |
| Decision | ADR 0023 with the engine-identity release note | `docs/decisions/0023-correlation-matrix.md` |
| Validation | EXP-014, pre-registered and run | `docs/evidence/experiments/EXP-014-corr-matrix-validation/` |

## Files in this folder

- `r1_identity_before.json`: digests of the five example plans and the EXP-005 reference Passports on the base.
- `r1_identity_after.json`: the same on the change (plus the new example plan).

## Points for the reviewer

1. Roadmap 3.1 proposed a Guard refusal for a column whose valid count cannot give any defined cell. T4 computes such cells
   as null with the exact reason and flags them in the eligibility preview instead (ADR 0023 decision 4).
2. The caps are module constants, not `Limits` fields, because adding a `Limits` field would break replay of every recorded
   Passport (ADR 0023 decision 5).
3. A legacy Passport replayed on this engine reports verdict `exact_match` in mode `cross_environment_numeric` with
   `code.package_files_sha256` among the differences. This is ADR 0008's existing rule (byte identity reported whenever
   observed); it is not a claim that the engine is unchanged.
4. `CRITERIA_VERSION` and `GUARD_POLICY_VERSION` are unchanged (additive); `TEMPLATE_VERSION` moved to
   `axiom.insight.templates/2`.
5. `test_the_dependency_policy_is_not_applied_early` (T1) asserted the absence of the direct pin; T4 applies the pin, so the
   test now asserts the exact approved state (`scipy==1.18.1`, no `statsmodels`, no `pandas`).
6. A fourth not-computed reason `eigenvalue_not_converged` was added after reading the NumPy manual (REF-079); it is recorded
   as an addition in the EXP-014 manifest.

## Review revision (Technical Lead comment 7317603349 on PR #41)

1. The matrix form starts with no method and no missing policy; both are required before review.
2. Undefined cells take precedence over the listwise reason in the eigenvalue diagnostic (both policies).
3. Cancellation: checkpoints after the last cell and after the diagnostic; `cancel_run` answers `{requested, active,
   supported}` (a request, not a completed cancellation); nothing is persisted when cancellation is observed; a request
   after the last checkpoint lets the run finish. Kernel calls and the eigensolver are never interrupted.
4. The consistency check for a matrix block rejects impossible pairwise counts, contradictory reasons, `near_constant_input`
   for Spearman and a computed tolerance below `p * 1e-12`.

Evidence clarifications: see the EXP-014 manifest ("first recorded confirmation run"; analytical memory; cancellation
limits). The frozen criteria and the first recorded confirmation output are unchanged. Still open: expert and native-language
review; the integration test against the T0 repair (PR #36) when the branches meet; T1's own Studio exact-head CI debt (separate).
