# INT-001A Core+ method roadmap (proposal only)

Status: **proposal. No calculation was executed, no dependency added, no code written.** Every statistical statement of
method (formula, convention) is either a standard definition stated here for review or attributed to a source that is
registered in `REFERENCES.md`; sources marked "bibliographic record only" there were verified to exist but were **not
re-read**, and the ticket that implements a method must read its source in full first. "Estimate" always means
arithmetic or design intent, never a result.

## 1. What exists, and what any addition touches

Inspected in the tree at PR #26 head (read only):

| Area | Today | Consequence for additions |
|---|---|---|
| Operations | `inspect`, `relate` (Pearson or Spearman, one pair), `compare` (per-group descriptive summaries), `cluster` (K-means, explicit k, seed, `n_init`, Lloyd, standardization) as four Pydantic plan models under `axiom.plan/1` (`plan.py`) | a new method is a new discriminated plan model, a result block, a validator in `passport_schema.py`, and an engine entry |
| Numerical policy | stdlib exact accumulation for mean/variance; exact-rational type-7 quartiles; power-of-two scaling around `statistics.correlation`; explicit undefined values with reasons; single-threaded K-means (ADR 0004, 0006) | new kernels follow the same discipline: exact or analysed arithmetic, explicit undefined, never a false zero |
| Accuracy method | oracle in a different formulation; NIST certified values; EXP-002 showed that a criterion revised after seeing a failure was **falsified on held-back data** | tolerances are derived a priori and frozen before measurement; a confirmation set is generated after the criteria are frozen |
| Missingness | complete-row policies per operation; exclusions counted by cause and listed by ordinal (capped) | every new method names its policy and reports `n` per quantity |
| Identity | raw bytes, typed dataset, bound plan and canonical result hashes; Passport and fresh-process replay (ADR 0005, 0007, 0008) | a new method must be replayable and must not change any existing result byte |
| Engine identity | the recorded field is `code.package_files_sha256`, the SHA-256 over the names and bytes of the installed `axiom/*.py` files (ADR 0007; earlier drafts called it `engine_sha256`) | **any** change in `axiom/` changes the engine identity of every future result; replay of an older Passport is then classified `different` and compared in `cross_environment_numeric` mode, not byte-exact (ADR 0008, mismatch table) |
| Dependencies | numpy 2.5.5, pydantic 2.14.4, scikit-learn 1.9.1, threadpoolctl 3.8.0; scipy 1.18.1 is locked as a transitive dependency of scikit-learn (`uv.lock`, REF-050) | `scipy.stats` distributions are available without a new package; statsmodels, pandas and patsy are not |
| Scope lock | four operations; forecasting and RAG out of scope (AGENTS.md) | CP3 forecasting and any retrieval need an explicit owner amendment (decision D-1) |

### 1.1 Decisions this roadmap needs (details in ADR 0019)

- **Dependencies.** Proposed policy: kernels in-house on numpy and scipy (already locked); `scipy` becomes a *direct*
  pinned dependency (no new package in the lock); `statsmodels` (0.15.0, BSD-3-Clause, REF-050, REF-076) only as a
  **development-only independent oracle**, never shipped in the Studio runtime, because it is a second implementation to
  compare with and not a second source of trust. `pandas` is not introduced. `linearmodels` (NCSA) is considered only for
  a later panel stage.
- **Engine identity.** Proposed for CP1: accept that the engine identity changes with the first new file and say so in the
  release note and ADR; old Passports keep replaying (numerically, within their recorded criteria). A per-operation code
  identity in a future `axiom.passport/2` is recorded as an option (rejected for CP1 because it changes the Passport schema
  for no calculation benefit yet).
- **Plan and result versions.** New operations are new tags in the plan union; each result block has its own version
  string (`axiom.result.<operation>/N`). Old Passports remain valid. A Passport that contains a new operation is not
  readable by an older engine: it fails with the existing stable unknown-operation error, which is acceptable and
  documented.

### 1.2 Method registry (proposed, `axiom.method-registry/1`)

One entry per method; the registry is data that tests iterate over, so that adding a method without its oracle, Guard
checks, interpretation card and UI contract fails CI.

```jsonc
{ "method_id": "relate.corr_matrix", "version": "1.0.0", "claim_level": "descriptive",
  "estimand": "pairwise association among selected numeric columns",
  "inputs": { "columns": "numeric, 2..64", "options": ["pearson|spearman", "missing: pairwise|listwise"] },
  "assumptions": [...], "missing_policy": "explicit option, default listwise?",   // see M1: decision in ticket
  "diagnostics": ["n_per_cell", "undefined_cells", "psd_check"],
  "result_schema": "axiom.result.corr_matrix/1",
  "oracle": ["exact_rational", "scipy.stats", "known_answer", "metamorphic"],
  "tolerance": { "frozen_before_measurement": true, "ref": "EXP-…" },
  "guard_checks": ["kinds", "limits", "policy_explicit"],
  "ui": ["heatmap", "table"], "insight_facts": ["strongest_pairs", "undefined_cells", "n_variation"],
  "method_card": "method.relate.corr_matrix", "refs": ["REF-0xx"] }
```

## 2. Staged releases and ordering

| Release | Content | Claim level | New dependency | Needs owner decision |
|---|---|---|---|---|
| **CP1** Data quality and description | correlation matrix; frequencies and cross-tabulation; outlier flags (disclosed rule, never removal); missingness profile | descriptive | none | none beyond ticket approval |
| **CP2** Uncertainty and tests | intervals; effect sizes; Welch two-group comparison; cross-tab association tests; multiple OLS with classical and HC3 standard errors and diagnostics; explicit multiple-testing policy | descriptive and inferential | `scipy` made direct; statsmodels dev-only | D-3 (dependency policy), D-6 (inference language in the product) |
| **CP3** Time and economics | time-axis validation; derived-dataset lineage (lag, difference, growth); autocorrelation; stationarity diagnostics; spurious-regression guard; optional benchmark forecasts with time-aware validation | descriptive, inferential, predictive | possibly statsmodels (decision) | **D-1 scope amendment for forecasting** |
| **CP4** Advanced | PCA, cluster diagnostics, panel fixed effects, causal-design guidance | exploratory, inferential | decided per method | only if CP1-CP3 and the assistant justify it |

Dependency order: M-registry and typed context (assistant S1) → CP1 → CP2 → CP3 → CP4. CP1 can start before any model
work. The first Core+ ticket is **CORE-PLUS-1a, correlation matrix** (section 3.1); the reason is that it reuses two
kernels whose accuracy is already established (ADR 0004, EXP-001/002), needs no new dependency and no distributional
assumption, makes the owner's flagship workflow ("relate, then see which variables matter") possible, and its one
genuinely new decision (the missing-data policy across pairs) is exactly the kind of explicit policy this project wants
to settle early. It is listed in `ROADMAP` as deferred item P3 already.

## 3. CP1: data quality and description

### 3.1 M1 correlation matrix (`relate.corr_matrix`)

- **Estimand.** Pairwise Pearson (linear) or Spearman (rank-based, monotone) association for every pair of 2 to 64
  selected numeric columns. Descriptive; no p-values, no intervals, no causal reading.
- **Inputs.** Numeric columns only (Guard: kinds, 2 to 64 columns, the cell count within the existing work caps). Options:
  `method`, `missing`.
- **Missing-data policy.** Two explicit policies, no silent default in the Core: `pairwise` (each cell uses the rows
  complete for that pair, so `n` varies per cell, reported in an `n` matrix) and `listwise` (rows complete across all
  selected columns, one `n`). The assistant default is a *product* decision for the lead: proposal `listwise` for
  matrices of at most 10 columns when it keeps at least 80 % of rows, otherwise it asks, because pairwise matrices need not
  be positive semi-definite (REF-015) and are therefore easy to misuse downstream. The thresholds are project conventions,
  not statistical constants, and are labelled so.
- **Diagnostics.** `n` per cell, undefined cells with reasons (constant column, fewer than 3 complete pairs, as in the
  existing kernel), the smallest eigenvalue of the pairwise matrix when pairwise (a disclosed check, not a repair), a
  warning when `n` differs across cells by more than a stated factor.
- **Output.** `axiom.result.corr_matrix/1`: column order as selected, matrix of finite values or `null` with a reason, `n`
  matrix, policy, per-column exclusion counts. Canonical JSON, no rounding.
- **Oracle and tolerance.** Per cell, the exact-rational oracle of ADR 0004 (absolute error at most 1e-12 on the seeded
  families, criterion already frozen there) plus cross-checks with `scipy.stats` and `numpy.corrcoef` (REF-050; same
  *inputs*, different implementation, so these are cross-checks, not independence from the arithmetic). Metamorphic tests:
  permuting columns permutes rows and columns of the matrix; symmetry exact by construction; positive affine maps of a
  column leave Pearson cells unchanged; monotone transforms leave Spearman cells unchanged; duplicate column gives 1.
- **Failure cases.** Constant column; fewer than 3 complete pairs in a pairwise cell; all-missing column; overflow range
  inputs (already handled per cell); 64 columns on 1,000,000 rows (cost bound proposed from the cluster-work analogue).
- **Guard checks.** Kinds numeric; `missing` explicit in the plan (no default is silently applied); column count within
  limits; refuse a selected column whose valid count is below the minimum for all its cells.
- **UI and Insights.** A heatmap with `n` on hover and a sortable pair table; facts: strongest positive and negative pairs,
  undefined cells, range of `n`; hypotheses are not offered from a matrix alone; the limitation text states "pairwise
  association, not causation, and not adjusted for the other columns".
- **Resources.** Compute is linear in pairs; no memory concern at the caps; no new dependency.
- **Passport.** New plan tag and result version; existing results unchanged; engine identity changes (section 1.1).

### 3.2 M2 frequencies and cross-tabulation (`compare.crosstab`)

- **Estimand.** Counts and shares of one or two categorical (text) columns, with an explicit label for missing keys
  (reported separately, as Compare does today).
- **Policy.** Integer arithmetic only; shares are exact rationals rounded once; order by Unicode code point (as Compare);
  a cardinality cap per column and a cell cap, refusing with the existing structured limit errors.
- **Oracle.** Python `Counter` is the independent implementation for integer counts; exact `Fraction` for shares.
  Tolerance: exact.
- **Guard.** Kinds text; both columns distinct; caps. **UI.** Table and stacked bars. **Insights.** Largest cells,
  empty cells, share definitions (row, column or total) written out so a percentage is never ambiguous.

### 3.3 M3 outlier flags (`inspect.outliers`)

- **Estimand.** A disclosed flagging rule on one numeric column: values outside the Tukey fences `[Q1 - 1.5 IQR, Q3 + 1.5
  IQR]` computed with the existing exact type-7 quartiles. A convention, not a test of any distribution; the factor is an
  explicit parameter.
- **Policy.** Flags are ordinals and values, capped list plus counts; **nothing is removed or changed**; flagged rows are
  not excluded from any other operation unless the person later builds a derived dataset (CP3 lineage).
- **Oracle.** exact-rational quartiles already validated (EXP-002); known-answer vectors for fences; metamorphic: affine
  maps move fences consistently; permutation invariance.
- **Time series use.** For a series with a confirmed time axis the same flags are shown by period ("unusual years"), with the
  caveat that a trend makes early and late values look unusual under a pooled rule; the card says so.

### 3.4 M4 missingness profile (`inspect.profile`)

An extension that reports, per column and per selected pair, how many rows each operation would use (the R1 eligibility
preview generalised to a result). Read-only, no estimation, shares the preview rules of ADR 0016.

## 4. CP2: uncertainty and tests

General rules, each a Guard or card requirement:

- The ASA statement on p-values (REF-072; bibliographic record only, to be read in the ticket) is adopted as policy:
  no "significant therefore important" wording, no stars, no automatic p-value ranking, the effect size and interval are
  always shown with a p-value, and `n` is always shown.
- Every inferential result states the assumption set and the claim level; the Insights verifier refuses a causal predicate
  on any of these results (ASSISTANT_CONTRACTS.md section 8).
- **Multiple-testing policy.** The Core reports raw p-values and the size of the declared *family* of tests; adjustment
  (Holm or Benjamini-Hochberg false discovery rate, REF-066) happens only when the person declares a family, and the
  adjusted value is shown beside the raw one with the method named. No procedure runs silently.
- Intervals have a stated confidence level (default 95 %) and a stated method; an interval whose assumptions fail the
  card's checks is shown with the failed check, not hidden.

| ID | Method | Estimand and assumptions | Inputs and missingness | Oracle | Failure cases |
|---|---|---|---|---|---|
| M5 | t-interval for a mean (`inspect.mean_ci`) | population mean; i.i.d. sample, roughly normal or large n | one numeric column, complete values; n at least 2 | exact-rational mean and SD (existing), t quantile cross-checked with `scipy.stats.t` and a high-precision dev-only oracle (mpmath) | n below 2; undefined SD; non-finite interval |
| M6 | Pearson interval by Fisher's z (`relate.pearson_ci`) | the correlation of a bivariate-normal population; approximate | n at least 4; complete pairs | arctanh/tanh identities with exact cross-check; known-answer vectors | n below 4; |r| = 1; heavy-tailed data (card warns). No Spearman interval until a method is chosen and registered; reported as undefined with a reason |
| M7 | Welch two-group comparison (`compare.welch`) | difference in means, unequal variances allowed; REF-065 (origin), REF-075 (reference implementation: `equal_var=False`) | exactly two groups named by the person; numeric measure; missing measures counted per group; each group n at least 2 | exact-rational group means/variances; Welch-Satterthwaite degrees of freedom from the exact values; p from the t distribution with a dev-only high-precision oracle; `scipy.stats.ttest_ind(equal_var=False)` as cross-check | a group with fewer than 2 values; zero variance in both groups; more than two groups (refused; guidance to the future ANOVA decision) |
| M8 | Effect sizes (`compare.effect_size`) | standardized mean difference with small-sample correction (REF-074, REF-073 to read first); the standardizer (pooled SD or average variance) is fixed in the ticket and named in the result | as M7 | exact-rational arithmetic; Hedges' correction factor verified against its definition | group n too small for the correction; zero standardizer |
| M9 | Association in a two-way table (`compare.assoc`) | chi-square test of independence and Cramér's V for general tables, Fisher's exact test for 2 x 2 tables; expected-count rule of thumb (at least 5) is a convention and is reported as a diagnostic | text by text columns from M2; cell counts are integers | Fisher: exact integer hypergeometric probabilities (independent by construction); chi-square statistic exact rational; p via `scipy.stats.chi2` with a high-precision dev-only cross-check | expected counts below 5 (warn, and refuse chi-square for tables larger than 2 x 2 until an exact method is chosen); empty rows or columns |
| M10 | Multiple linear regression with classical and HC3 standard errors (`model.ols`) | the conditional linear association of y with x's in this sample; **not causal**, not a prediction model unless validated; REF-067 (HC family origin), REF-068 (finite-sample study; the variant choice is justified from it in the ticket after reading it in full), REF-076 (reference implementation exposes HC0-HC3) | numeric y; 1 to 20 numeric x's; optional categorical x with explicit reference level and dummy coding named in the output; intercept always present and stated; listwise deletion with n reported | below | rank deficiency or condition number beyond an a-priori criterion: **refuse with the measured condition number**, no silent pivoting; leverage equal to 1 (HC3 undefined: reported); n minus p below a stated minimum; perfect fit; constant y or x |

### 4.1 M10 in more detail (the highest-risk method)

- **Computation.** Householder QR or SVD from numpy for the least-squares solution; residuals, leverages `h_ii` from the
  thin factor; classical covariance `s^2 (X'X)^-1` through the factor, HC3 covariance
  `(X'X)^-1 X' diag(e_i^2 / (1 - h_ii)^2) X (X'X)^-1`. Both are reported; the card explains which to read when. No
  stepwise selection, no automatic transformation, no automatic outlier removal.
- **Diagnostics always shown.** n, p, residual degrees of freedom, rank, condition number of the standardized design,
  residual summary, the largest leverage and the number of high-leverage rows by a disclosed rule, variance-inflation
  factors, R-squared and adjusted R-squared with the statement that R-squared is not a measure of validity.
- **Oracle strategy (independent, layered).**
  1. *Exact*: small designs solved with `Fraction` normal equations; coefficients, fitted values, residuals and both
     covariance matrices exact; ours must match to 1 ulp of the exact value for well-conditioned cases.
  2. *Certified*: the NIST linear least squares datasets Norris, Pontius, NoInt1, NoInt2, Longley, Filip and Wampler1 to
     Wampler5 (REF-078). The certified values are not read yet. The policy question that matters is what AXIOM does on the
     higher-difficulty sets (Filip, Wampler): the acceptance rule is "either match the certified digits to a frozen
     number of significant digits, or refuse with a condition-number message; never return wrong digits silently", with the
     criterion derived a priori from the conditioning and frozen before any comparison (the EXP-002 lesson).
  3. *Independent implementation*: statsmodels 0.15.0 OLS with `cov_type` HC3 (REF-076), development-only; agreement is
     reported as agreement of two implementations, not as correctness.
  4. *Metamorphic*: permuting rows leaves results unchanged; scaling a regressor by c scales its coefficient by 1/c and
     leaves fitted values unchanged; adding a constant to y shifts only the intercept; duplicating all rows halves
     classical SEs up to the df correction (documented exactly); dropping a duplicated column triggers the rank refusal.
- **Guard checks.** Explicit y, x list, reference levels, intercept flag (true), missing policy; refuse when
  `n - p < max(10, 5 p)` (a project convention, labelled, to be justified in the ticket); refuse rank deficiency; for a
  detected time axis, require the CP3 stationarity diagnostics or show the spurious-regression warning (REF-069).
- **UI and Insights.** Coefficient table with intervals (not stars), residual and leverage plots, a diagnostics panel;
  facts: coefficients with units, intervals, n, rank, flags; hypotheses come from the catalogue as *rival explanations*
  (omitted variables, reverse direction, common trends) and never as an effect; a "what to control" answer is a card
  about confounding, not a model suggestion.
- **Resources and licensing.** numpy and scipy only in the runtime; statsmodels (BSD-3-Clause) in the dev group.

## 5. CP3 and CP4

| ID | Method | What it needs that does not exist | Policy and oracle | Gate before it can start |
|---|---|---|---|---|
| M11 | Time-axis validation (`time.check`) | a confirmed time column and format (typed context); dates stay text unless a typed kind is added (ADR required: `axiom.dataset/1` changes if a date kind is added) | strict patterns (year, year-month, year-quarter, ISO date); duplicates, gaps, non-monotone order reported; **no imputation**; oracle: enumerated calendar tables | CP1 and typed context |
| M12 | Derived datasets: lag, difference, growth (log difference or percent change), standardization, log (`transform.*`) | a derived-dataset lineage: parent logical hash plus transform spec produce a new immutable dataset with its own identity that passes the ingest guard; the original is never mutated; the person authorizes each transform separately | exact definitions (growth versus log difference stated), undefined at the first period, never silently dropped; real versus nominal values only with a confirmed deflator column, a confirmed base year and matching units, otherwise refuse | ADR on lineage; CP1 |
| M13 | Autocorrelation | M11 | exact-rational autocovariance for small cases; documented estimator (denominator convention fixed in the ticket) | M11 |
| M14 | Stationarity diagnostics (Dickey-Fuller family, REF-070; KPSS, REF-071) | critical values or p-values require published response-surface tables or a dependency | decision: implement from published tables with a transcribed-and-checked table (error-prone) or take a dependency (statsmodels, heavy); recorded as D-4; oracle: statsmodels as dev-only cross-check; both tests reported together with the statement that they can disagree | D-4 |
| M15 | Spurious-regression guard (REF-069) | M11, M14 | Guard rule: a regression of one trending series on another without a stationarity check or differencing shows a blocking warning on the preview; thresholds frozen a priori | M10, M14 |
| M16 | Benchmark forecasts with time-aware validation (naive, seasonal naive, drift) | **scope amendment (D-1)**, M11 | evaluation by expanding windows only, with the naive forecast as a mandatory comparator on the same windows (REF-077); intervals only where the method's assumptions are stated; metamorphic test: truncating future observations must not change any earlier forecast (no look-ahead); no model selection on the evaluation windows | D-1, M11 |
| M17 | PCA and cluster diagnostics (CP4) | deterministic sign and ordering conventions for components; seeds for stability | SVD-based, explicit scaling, sign convention fixed; oracle: exact for small cases and an independent eigen-decomposition; cluster diagnostics are descriptive and never choose k automatically | CP2 |
| M18 | Panel fixed effects, difference-in-differences, instrumental variables (CP4) | panel structure and design assumptions; expert review | out of reach by design for now: causal designs are **not inferred from simple data**, and the card says what a person would need to establish one | independent statistician or economist reviewer |

## 6. Compatibility, versioning and the Passport

- Existing plans, results and Passports are byte-for-byte unchanged; a regression test compares the four existing
  operations with a direct Core run before and after each Core+ release (the R1 pattern, ADR 0016).
- Each method has a result version; changing a method's output means a new result version and a method-card version, never
  an edit of the old one. Results carry their method id and version in the canonical core so that a replay of an old
  Passport selects the old definition.
- Replay of a Passport made before a Core+ release is classified by the existing environment comparison; the engine
  identity difference is expected and is reported, not hidden.
- Cross-platform: new kernels follow the existing evidence discipline: same-environment replay first, a cross-platform
  comparison report on Windows CI where supported, and no claim of cross-platform agreement without it (ADR 0008).

## 7. Interaction with the assistant

Each registered method contributes: a plan model and result schema (Core), Guard checks, a method card (knowledge), insight
facts and claim predicates (explanation), a chart and table contract (UI) and a node type for the plan graph. The
assistant never needs special-case code for a method. A request for something not in the registry is answered from the
registry's `supported` list with a clear explanation and, where one exists, a safe alternative (J5 in
`ASSISTANT_CONTRACTS.md`).

## 8. Not proposed

Automatic model selection or stepwise regression; automatic transformations or outlier removal; "significance" labels;
causal language from any method; forecasting without time-aware validation and a naive comparator; any method that ships
without an independent oracle, a frozen tolerance, Guard checks and an expert-reviewed card.
