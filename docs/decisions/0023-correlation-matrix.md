# ADR 0023: Correlation matrix (`relate.corr_matrix`), the first Core+ method

- Status: Proposed (Issue #34, INT-001B T4, CORE-PLUS-1a); implemented on a draft PR, **under technical review**.
  Expert review of the method: pending.
- Date: 2026-12-01
- Issue / PR: Issue #34; draft PR stacked on the T1 branch (`claude/project-thread-zvzbiz`, PR #37)
- Builds on ADR 0004 (kernels and accuracy), ADR 0005 (plans and canonical results), ADR 0007 and ADR 0008 (Passport and
  replay), ADR 0010 (Guard), ADR 0015 (Insights), ADR 0016 (eligibility preview), ADR 0019 (Core+ registry and dependency
  policy, as accepted in Issue #31). Changes none of them.

## Context

ADR 0019 authorizes, in principle and under review, one Core+ method: a correlation matrix
(`CORE_PLUS_ROADMAP.md` section 3.1). Issue #34 states the requirements: explicit method and missing policy, 2 to 64
distinct numeric columns within real resource caps, exact per-cell counts, null with a reason instead of a number when a
cell is undefined, exact symmetry, a disclosed (never repaired) positive-semi-definiteness diagnostic, kernel reuse, no
p-values or causal reading, a manual route through the existing Guard, deterministic Insights, a legitimate engine
identity change with legacy Passports kept intact, and validation criteria frozen before measurement (EXP-014).

## Alternatives considered

- **A new kernel on `numpy.corrcoef`** for speed: rejected. The existing kernel (`axiom.kernels.correlate`) is verified
  against an exact oracle (EXP-001, ADR 0004), applies the documented undefined rules, and lets every pairwise cell be
  bitwise equal to the Relate operation (criterion C3). Speed is bounded instead by a workload cap.
- **Extending `relate` with a list of columns**: rejected. It would change an existing plan schema and result bytes.
- **Refusing a plan at the Guard when a column cannot give any defined cell** (roadmap 3.1, "refuse a selected column
  whose valid count is below the minimum for all its cells"): not adopted. See decision 4.
- **A default missing policy** (roadmap 3.1 proposed `listwise` as an assistant default): not adopted, because only the
  manual route exists and the issue forbids a silent default. The person chooses every time.
- **Passport v2 with per-operation code identity**: rejected for now, as in ADR 0019.

## Decision

1. **Plan and result.** A new plan tag `corr_matrix` under the unchanged `axiom.plan/1` discriminated union, with
   required fields `columns` (2 to 64, distinct), `method` (`pearson` | `spearman`) and `missing` (`pairwise` |
   `listwise`). Old plans and their bytes and digests are unchanged. The result block carries its own version
   `axiom.result.corr_matrix/1` and method id `relate.corr_matrix`: columns in the selected order, a coefficient matrix
   (finite or null), an `n` matrix, an `undefined` matrix of `{code, columns}` or null, per-column valid and missing
   counts, a listwise block (rows used and excluded, capped excluded ordinals) or null, and the eigenvalue diagnostic.
   The canonical JSON serializer and the `axiom.result/1` core are unchanged.
2. **Computation.** Each upper-triangle cell calls `correlate` on that cell's complete rows (pairwise) or on the
   listwise-complete rows; the lower triangle is a mirror, so values, counts and reasons are exactly symmetric. The
   diagonal calls `correlate(x, x)`: exactly 1.0 when the column passes the same guards, otherwise null with that reason.
   Undefined reasons are the existing kernel's: `insufficient_data`, `constant_input`, `near_constant_input`.
3. **Eigenvalue diagnostic.** Only for a pairwise matrix with every cell defined: the smallest eigenvalue from
   `numpy.linalg.eigvalsh` under a one-thread limit, against `tol = p * 1e-12 + p^2 * 2^-52 * ||A||_F` (EXP-014 P2), with
   three classes that never assert positive semi-definiteness. Not computed (with a reason) when any cell is undefined
   (`matrix_has_undefined_cells`, **for both policies, checked first**: a matrix with a null cell is not a correlation
   matrix, so nothing about positive semi-definiteness is said of it), for a fully defined listwise matrix
   (`listwise_psd_in_exact_arithmetic`: the cells are correlations of the same rows, positive semi-definite in exact
   arithmetic), for a non-finite eigenvalue, and when LAPACK does not converge (`eigenvalue_not_converged`; the only
   failure numpy documents, REF-079). The diagnostic is excluded from the replay agreement criteria (it is a disclosure),
   while every coefficient cell uses the existing `axiom.agreement/1` correlation criterion; `CRITERIA_VERSION` is
   unchanged.
4. **Columns with too few values are computed, not refused.** A column that is all missing, constant or has fewer than
   three values gives null cells with the exact reason, and the read-only eligibility preview flags it (per-column valid
   counts, the pair-count range, the number of pairs below the minimum) before anything runs. Reason: a refusal would
   hide the per-cell reasons that the issue asks for, and a matrix with one empty column still describes the other
   pairs. This deviates from roadmap 3.1's proposed Guard refusal and is listed for the reviewer.
5. **Resource caps.** Columns: 2 to 64 and at most the existing `max_columns` limit. Work proxy
   `n_rows * p(p+1)/2 * w`, `w = 1` for Pearson and `1 + ceil(log2(max(n_rows, 2)))` for Spearman (two sorts per cell),
   at most 200,000,000, else binding refuses with `corr_matrix_workload_too_large`. These are module constants in
   `axiom.plan`, **not** new `Limits` fields, because `Limits` is recorded in every Passport and reconstructed with an
   exact field set; adding a field would break replay of every existing Passport. The cap is provisional and was not
   derived from a timing measurement (no benchmark is authorized). Memory (analytical, not measured): the result is
   `O(p^2)`; the run also holds a presence mask per selected column, `O(p * n)` entries, plus `O(n)` temporary storage
   per cell (the row-index list, the two value lists and the kernel's own copies or ranks) and `O(n)` for the listwise
   row list and excluded ordinals. With the existing `max_rows` (1,000,000) and the work cap together, `p * n` is at
   most about 1.9 x 10^7 (`p = 19` or `20`, `n` near 10^6), which is on the order of 150 MB of list pointers
   in CPython for the masks, plus tens of MB per cell for `n = 10^6`, on top of the dataset itself. These figures are
   upper estimates from the caps, not measurements.
6. **Cancellation (a request, not an interrupt).** `execute` and `run` accept an optional `cancel` callable; only the
   correlation matrix checks it: before every cell, once after the last cell, and once more after the diagnostic, all
   before the result is returned. A cancellation observed at any of these raises `ComputationError("cancelled")` and
   produces no result. A kernel call or the eigensolver that is already running is never interrupted, and a request that
   arrives after the final checkpoint is too late: the run completes and its result is stored as usual. The Studio
   sidecar's light operation `cancel_run` (on the Python, Rust and TypeScript allow-lists) therefore answers
   `{requested, active, supported}`: a request was recorded for an active, supporting run; it does not report that
   anything was cancelled. The outcome is whatever `confirm_run` then returns: the structured error `cancelled` (no
   analysis record, no recent entry, no Passport, no file; the Guard preview stays consumed and one-shot, and the
   service drops its copy; the next run is unaffected) or the finished analysis. The interface shows "Stop requested"
   and says the run ends at its next checkpoint, or finishes if it was already past the last one. Other operations are
   unaffected. The separate stale-preview repair of T0 (PR #36) is not part of this branch; its integration with
   cancelled and consumed previews needs a test when the two branches meet.
7. **Routes.** Manual route only. The Guard keeps `MANUAL_ONLY_OPERATIONS = {"corr_matrix"}`; a preview from any other
   source is refused with the existing `core_plan_invalid` code (unreachable today, because the router candidate
   contract cannot name the operation). The AX-01 candidate contract, prompt, rules router and shadow components are
   unchanged. `GUARD_POLICY_VERSION` is unchanged because no existing decision changes.
8. **Insights.** Deterministic only: `insight_generate` returns the template document with reason `deterministic_only`
   and never asks AX-01. Facts are the scope, the strongest positive and strongest negative pairs (diagonal excluded,
   ties kept and counted), undefined cells and a failed eigenvalue check. No hypothesis is generated from a matrix.
   `TEMPLATE_VERSION` moves to `axiom.insight.templates/2` because the template set grew.
9. **Dependency.** `scipy==1.18.1` becomes a direct pinned runtime dependency (ADR 0019, owner policy), at the version
   already locked; the lock gains only the two dependency lines, no package or version changes. The correlation matrix
   itself does not import SciPy; SciPy and NumPy are cross-checks in tests (EXP-014 C7). No `statsmodels`, no high-precision
   library, no `pandas`.
10. **Registry and method card.** `axiom.method-registry/1` (`src/axiom/method_registry.py`) holds the entry with
    `expert_review: "pending"`; a test iterates it. Method cards in English and Turkish are in `docs/methods/`.

## Review revision (Technical Lead review of PR #41, comment 7317603349)

Four corrections, none of them changes a pre-registered EXP-014 criterion or the first recorded confirmation run:

1. The builder starts a new matrix form with **no method and no missing policy** selected; the plan cannot be reviewed
   until both are chosen. Editing an existing plan keeps its explicit values; the other operations keep their defaults.
2. Undefined cells take precedence over the policy in the eigenvalue diagnostic (decision 3).
3. Cancellation has final checkpoints and request-versus-completion semantics (decision 6).
4. The internal-consistency check of a matrix block now also rejects: a pairwise count below the smallest possible
   intersection `max(0, valid_i + valid_j - n_rows)`; `insufficient_data` with `n >= 3` or any other reason with
   `n < 3`; `near_constant_input` for Spearman; a computed diagnostic with a tolerance below `p * 1e-12`; and a
   diagnostic reason that contradicts the matrix. These are objective contradictions in the record; values are not
   reconstructed and numerical correctness is not claimed. Existing operations' checks and bytes are untouched.

## Engine identity and release note

Release note (Issue #34): **the engine code identity changes.** `code.package_files_sha256` (ADR 0007) covers the
`axiom/*.py` files; this change adds `ops_corr_matrix.py` and `method_registry.py` and edits several modules, so every
Passport created before it records a different value. The consequences follow ADR 0008 unchanged:

- Older Passports are read as they are; no digest is recomputed and no file is rewritten.
- Replaying an older Passport on this engine observes the different `code.package_files_sha256` (with any other
  differences), so the environment status is `different` and the comparison mode `cross_environment_numeric`;
  `environment_match` fails and lists the field. Byte identity of the result is still reported as observed: ADR 0008
  gives verdict `exact_match` "whenever the bytes are identical" in that mode. This is a measured byte comparison, not a
  claim that the engine is unchanged.
- A Passport whose result is a correlation matrix is rejected by an engine that predates the operation, by the existing
  structural check (`invalid_passport`, unknown `operation`).
- A new correlation-matrix Passport replays on this engine in an exact mode.

The four existing operations produce byte-identical plans and results (EXP-014 R1).

## Tradeoffs and consequences

- The pairwise policy can give matrices that are not valid correlation matrices; this is disclosed, not repaired.
- Cells are computed one by one in Python, so large Spearman matrices are slow; the cap bounds the work, cancellation
  bounds the wait.
- The cap and the minimum of three pairs are project conventions, not statistical constants.

## Unvalidated assumptions

- That the work proxy tracks real cost closely enough on target machines (no timing was measured).
- That the eigenvalue tolerance separates rounding from true negativity for all matrices within the caps (EXP-014 tests
  constructed cases only).
- That the method card is statistically adequate: expert review is pending.

## References

REF-007, REF-010, REF-011, REF-015, REF-079; ADR 0004, 0005, 0007, 0008, 0010, 0015, 0016, 0019;
`docs/research/intelligence-001/CORE_PLUS_ROADMAP.md` section 3.1; EXP-014.
