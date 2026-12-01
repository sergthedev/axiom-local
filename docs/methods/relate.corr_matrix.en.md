# Method card: correlation matrix (`relate.corr_matrix`)

- Method id: `relate.corr_matrix` · plan tag `corr_matrix` (`axiom.plan/1`) · result block `axiom.result.corr_matrix/1`
- Registry: `axiom.method-registry/1` (`src/axiom/method_registry.py`)
- Decision: [ADR 0023](../decisions/0023-correlation-matrix.md) · Validation: [EXP-014](../evidence/experiments/EXP-014-corr-matrix-validation/)
- **Expert review: pending.** No independent statistician has reviewed this method or this card. Nothing here is an
  expert-approved scientific claim.

## What it computes

For 2 to 64 distinct numeric columns, the Pearson or the Spearman correlation coefficient of every pair of columns,
as a square matrix in the order the columns were selected. Each off-diagonal cell is computed by the same kernel as
the Relate operation (`axiom.kernels.correlate`), on that cell's own rows.

- **Pearson** describes linear association between two columns.
- **Spearman** is the Pearson correlation of the ranks (REF-015); equal values receive the average of their ranks
  (REF-007). It describes monotone association. With the pairwise policy the ranks are computed again for each pair,
  on that pair's rows only, as R does for pairwise completeness (REF-015).

The method (`pearson` or `spearman`) and the missing-value policy are **required plan fields**. There is no default.

## Missing values

- **Pairwise**: each cell uses the rows where both of its columns have a value. Cells can therefore describe
  different rows, and the count `n` is reported for every cell. R's manual notes that pairwise completeness can give a
  matrix that is not positive semi-definite, and missing entries when a pair has no complete rows (REF-015).
- **Listwise**: only rows with a value in every selected column are used, the same rows for every cell. The result
  reports how many rows were used and excluded, and the ordinals of excluded rows (capped).

The read-only eligibility preview shows these counts before anything runs.

## Undefined cells

A cell is null, never 0, with a reason:

| Reason | Rule (same as Relate, ADR 0004) |
|---|---|
| `insufficient_data` | fewer than 3 rows with both values |
| `constant_input` | a column is constant on the cell's rows |
| `near_constant_input` | Pearson only: a column's spread is at most 2^-40 of its magnitude after exact power-of-two scaling |

The diagonal is exactly 1 when the column alone passes the same rules, and null with that reason otherwise. The
matrix of values, counts and reasons is exactly symmetric.

## Diagnostic: smallest eigenvalue

Only for a pairwise matrix in which every cell is defined, AXIOM computes the smallest eigenvalue with
`numpy.linalg.eigvalsh` (LAPACK `_syevd`, eigenvalues in ascending order; REF-079) and compares it with a tolerance
`tol = p * 1e-12 + p^2 * 2^-52 * ||A||_F`:

- below `-tol`: `negative_eigenvalue_beyond_tolerance` (the matrix is not positive semi-definite), with a warning;
- within `±tol`: `inconclusive_within_tolerance`;
- above `tol`: `no_negative_eigenvalue_beyond_tolerance`.

AXIOM never states that a matrix *is* positive semi-definite from an approximate eigenvalue, and never repairs a matrix.
The diagnostic is not computed, with a reason, in these cases (checked in this order):

1. any cell is undefined, for either policy (`matrix_has_undefined_cells`): a matrix with a null cell is not a full
   correlation matrix, so nothing is said about it;
2. the matrix is listwise and every cell is defined (`listwise_psd_in_exact_arithmetic`): its cells are correlations of
   the same rows, positive semi-definite in exact arithmetic;
3. the eigenvalue is not finite, or the computation does not converge (`LinAlgError`, the only failure numpy
   documents; REF-079).

## Limitations

- Correlation is not causation. Nothing is adjusted for other variables.
- No p-values, confidence intervals, significance marks or multiple-comparison adjustment are computed. A matrix of
  `p` columns holds `p(p-1)/2` pairs, and the strongest of many pairs can be large by chance.
- Pearson measures only linear association and Spearman only monotone association; a strong non-monotone relation
  can give a coefficient near 0.
- Pairwise cells can describe different rows. Their values are not directly comparable, and the matrix need not be a
  valid correlation matrix.
- Listwise deletion can discard many rows; it describes only the complete rows.
- Spearman ties are averaged; heavy ties change what the coefficient describes.
- The workload is capped (`n_rows * p(p+1)/2 * w <= 200,000,000`, with `w = 1` for Pearson and
  `1 + ceil(log2(max(n_rows, 2)))` for Spearman). The cap is a provisional engineering bound, not a measured timing,
  and no claim is made about a 64 x 1,000,000 matrix.
- Stopping a run is a request. It is honoured at checkpoints (before each cell, after the last cell and after the
  diagnostic), never inside a kernel call or the eigensolver; a request that arrives too late lets the run finish and
  its result is shown. A stopped run leaves no result.
- Memory is not measured. Analytically it is the result (`p^2`) plus a presence mask per column (`p * n`) plus `O(n)`
  temporary storage per cell, which can reach hundreds of MB near the caps.
- The interface uses a fixed colour scale from -1 to 1 as a display aid only; every number shown is the stored value.
- Insights for a matrix are deterministic templates only: AX-01 is never asked, and no hypothesis is generated.

## Validation

EXP-014 (pre-registered before measurement): an exact rational oracle per cell (absolute error at most 1e-12), bitwise
equality with the Relate kernel and operation, exact symmetry, counts recounted independently, metamorphic tests
(permutations, positive affine maps, monotone transforms, duplicates), a fixture whose exact pairwise matrix has
eigenvalue -1, and a SciPy and NumPy cross-check (REF-010, REF-011) that is agreement, not proof of correctness.
All measurements are from one Linux x86_64 environment plus the repository's CI; see the manifest.

## Sources

- REF-007: Python `statistics.correlation`, ranked method (ties averaged).
- REF-010, REF-011: SciPy `pearsonr` and `spearmanr` manuals (cross-check only).
- REF-015: R `cor` manual (package stats 4.6.0), read in full on 2026-12-01.
- REF-079: NumPy `numpy.linalg.eigvalsh` manual (v2.5), read in full on 2026-12-01.
