# EXP-014 pre-registration: correlation matrix (`relate.corr_matrix`) validation criteria

- Issue: #34 (INT-001B T4, CORE-PLUS-1a); start authorization: Issue #34 comment 7292660135
- Date: 2026-12-01
- Status: **frozen before any measurement.** This file is committed before the implementation, the test fixtures and
  any run of them. A criterion is never revised after a result is seen (the EXP-002 lesson): a failure is recorded as a
  failure, and a revised criterion would be a new, separately pre-registered experiment.

## What is measured

The correlation-matrix operation (`operation: "corr_matrix"`, method id `relate.corr_matrix`, result block
`axiom.result.corr_matrix/1`) against independent references. Every number below is a project acceptance criterion,
fixed a priori from the existing accuracy policy (ADR 0004, ADR 0008), not a statistical constant.

## Criteria (frozen)

| ID | Check | Criterion |
|---|---|---|
| C1 | Off-diagonal cell versus the exact oracle (`tests/oracles.py`: `Fraction` arithmetic, 60-digit `Decimal` square root; Spearman on exact average ranks) of the cell's own complete pairs | `abs(r - r_exact) <= 1e-12` (the ADR 0004 correlation criterion, unchanged) |
| C2 | Undefined cells | null exactly when the oracle's own guard says so: fewer than 3 complete pairs, or a constant column of the cell; near-constant (ADR 0004 relative-spread rule) only on the dedicated near-constant family. Reason code equal to the existing kernel's code for the same pairs |
| C3 | Kernel reuse | every off-diagonal cell is **bitwise equal** to `axiom.kernels.correlate` on the same complete pairs; in `pairwise` mode every cell is bitwise equal to the existing `relate` operation's coefficient on that column pair |
| C4 | Diagonal | exactly `1.0` when the column alone passes the same guards the kernel applies to the pair (column, column); otherwise null with that kernel reason |
| C5 | Symmetry | coefficient, `n` and reason matrices exactly symmetric (bitwise) |
| C6 | Cell counts | `n[i][j]` equals an independent count of rows with both values present (`pairwise`), or of rows complete in every selected column (`listwise`); exclusion counts and ordinals equal an independent recount |
| C7 | Cross-check (not independence) | `abs(r - scipy.stats.pearsonr / spearmanr) <= 1e-9` and `abs(r - numpy.corrcoef) <= 1e-9` (Pearson; numpy on ranks for Spearman), only on families whose offset-to-spread ratio is at most 1e3 (so that the libraries' own cancellation error stays far below the tolerance) |
| M1 | Column permutation | the matrix is permuted accordingly; each cell within `2e-12` of the unpermuted cell (two conforming results, ADR 0008) |
| M2 | Row permutation | each cell within `2e-12` |
| M3 | Positive affine map of one column, Pearson, with transforms that are exact in binary64 (integer-valued data, scale a power of two, integer shift) | each cell within `2e-12`; a negative power-of-two scale flips the sign of that column's off-diagonal cells, within `2e-12` |
| M4 | Strictly increasing transform of one column, Spearman (exact on integer data: `x -> x**3`, `x -> 2*x + 1`) | bitwise equal (ranks are identical, so the arithmetic is identical) |
| M5 | Duplicate column | the cell between a column and its copy within `1e-12` of `1.0` when defined |
| M6 | Every row duplicated | each cell within `2e-12` of the original (Pearson and Spearman are both unchanged in exact arithmetic) |
| P1 | Pairwise not positive semi-definite, explicit fixture | a three-column pairwise fixture whose exact pairwise matrix is `[[1, 1, 1], [1, 1, -1], [1, -1, 1]]` (smallest eigenvalue exactly `-1`) is classified `negative_eigenvalue_beyond_tolerance`; the matrix is reported unchanged (no repair) |
| P2 | Diagnostic tolerance | for a `p`-column fully finite matrix, `tol = p * 1e-12 + p * p * 2**-52 * frobenius_norm`; `min_eigenvalue < -tol` is `negative_eigenvalue_beyond_tolerance`, `abs(min_eigenvalue) <= tol` is `inconclusive_within_tolerance`, otherwise `no_negative_eigenvalue_beyond_tolerance` (never "is positive semi-definite"). Not computed, with a reason, when any cell is undefined, and not computed for `listwise` (positive semi-definite by construction in exact arithmetic) |
| L1 | Caps | 2 to 64 distinct numeric columns; the work proxy `n_rows * p * (p + 1) / 2 * w` with `w = 1` (Pearson) or `w = 1 + ceil(log2(max(n_rows, 2)))` (Spearman, two sorts per cell) must be at most `200,000,000`, else the plan is refused at binding with `corr_matrix_workload_too_large`. Provisional engineering cap, not a timing claim |
| R1 | Existing operations | the canonical result bytes, plan digests and result digests of `inspect`, `relate`, `compare` and `cluster` on the committed example plans are byte-identical before (T1 head `3379e322fbe9935b6481c5d0b7b53c4eb3f3238b`) and after the change; historical Passports in the repository still validate and their recorded digests are not rewritten |

## Fixture families (frozen)

Development families (seeds `0..119`, used while developing and in the committed unit tests):

- **D1 general**: `p` in 2..8 columns, `n` in 3..60 rows, values `offset + spread * gauss(0, 1)` with offset in
  {0, 1e3, 1e6} and spread in {1e-3, 1, 1e3}; missing rate in {0, 0.1, 0.3} independently per cell.
- **D2 ties**: integer values in a range of 4 to 6 per column (heavy ties), same shapes.
- **D3 edge**: all-missing column, constant column, `n < 3` cells, near-constant column (relative spread below
  `2**-40`), extreme magnitudes near `1e300` and `1e-300`, single non-missing value.
- **D4 cross-check subset**: D1 with offset/spread at most 1e3 and missing rate 0 (for C7).

Confirmation families (seeds `9000..9059`, disjoint from development): the D1 and D2 generators with these seeds,
**generated only after** this file and the implementation are committed and the development tests pass; run once; the
outcome is recorded in `MANIFEST.md` whatever it is.

## Not measured

No timing, no throughput and no memory measurement (no benchmark is authorized). No model, no held-out or sealed data, no
human data. Agreement between two implementations is not correctness; the exact oracle is the reference for C1.
