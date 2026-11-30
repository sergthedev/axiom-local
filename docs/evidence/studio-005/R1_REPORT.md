# STUDIO-005 R1 evidence: scientific display correctness and five workflow improvements

Owner-approved round R1 of Issue #25, continued on draft PR #26 (base `feat/studio-004-insights`). Decision record:
[ADR 0016](../../decisions/0016-studio-read-only-projections.md). Status: implemented, tested locally and used natively
on a staged build. The staged app was **not** installed in `/Applications`; nothing was merged, deleted or trained.
**Zero new model requests** in R1: the ledger in [MODEL_REQUESTS.md](MODEL_REQUESTS.md) stays at 5 of 6.

## What changed (all additive; the Core is untouched)

| Item | Resolution | Evidence |
|---|---|---|
| **A. Histogram range defect** | The service now reports the actual finite `min`/`max` of the same valid values as the bins. A constant column (NumPy widens its edges by ±0.5, so the old "Range" read 99.5 – 100.5 for a column of 100s) reports `constant` and draws no bars; no valid values, non-finite values and an unbinnable range report `unavailable`; an older payload without the extrema is labelled "Bin extent". The Inspector handles a rejected bridge call, a failed reply and a late answer for an earlier column. | before [01](screens-r1/before/01-constant-histogram.jpg), after [01](screens-r1/after/01-constant-histogram.jpg) |
| **B. U19 Cluster membership** | A paginated, filterable table of the Core's own assignments: cluster selector with counts, source row number, an optional identifying column (suggested: a name-like text column, always changeable), the feature values in original units, a left-out list kept apart, Turkish-aware search. Everything is read from `eligible_row_ordinals` and `assignments`, validated first (lengths, bounds, order, id range, the Core's own sizes). Duplicate or missing names are shown as they are; the row number is the identity. Without the file the authoritative row/cluster list still shows, with the matching-file action. | before [02](screens-r1/before/02-cluster-no-membership.jpg), after [02](screens-r1/after/02-cluster-membership-names.jpg), [07](screens-r1/after/07-membership-search-turkish-fold.jpg), [12](screens-r1/after/12-saved-linked-membership.jpg) |
| **C. U21 Missing-data preview** | Exact counts inside the Guard preview, computed read-only from the server's own record of the preview (token, digest, dataset identity); no client count or plan is accepted. Relate: union of missing rows; Cluster: complete cases, per-feature missing cells, "too few rows for k" warning; Compare: missing group key vs missing measure with separate denominators; Inspect: per-column cells, no invented exclusion. If unavailable, the preview and its confirmation work as before. | before [03](screens-r1/before/03-guard-preview-no-counts.jpg), after [03](screens-r1/after/03-guard-preview-missing-counts.jpg) |
| **D. U18 Reopen the matching file** | "Open matching data file" on a saved result uses the normal picker and schema review, then links the file only if BOTH its raw and its typed-data SHA-256 equal the saved result's. A wrong file, a same-name file with one changed value, a different byte layout or a different reading are refused with the reason and register nothing. A match is never activated: the open dataset, the Guard and previews stay as they are. A saved result gets no Passport (the interface explains why); nothing is recomputed. | before [05](screens-r1/before/05-saved-cluster-plot-unavailable.jpg), after [09](screens-r1/after/09-saved-cluster-top.jpg), [10](screens-r1/after/10-saved-wrong-file-refused.jpg), [11](screens-r1/after/11-saved-same-name-changed-value-refused.jpg), [12](screens-r1/after/12-saved-linked-membership.jpg) |
| **E. U20 Log10 display axes** | Independent per-axis linear / log10 control on Relate and Cluster scatter plots. Enabled only when every represented eligible value (and every centroid shown) is finite and strictly positive, judged by the service over all rows, not the drawn sample; otherwise disabled with the reason. Original-unit tick labels, "logarithmic display only" note, labelled axes, a native tooltip with original values on each point, a visible reset if an axis switch makes the domain invalid. No point is dropped or adjusted. | before [02](screens-r1/before/02-cluster-no-membership.jpg), after [06](screens-r1/after/06-log-axis-population.jpg), [05](screens-r1/after/05-log-unavailable-reason.jpg) |
| **F. U23 Typographic minus** | U+2212 for the leading sign of a negative number in labels, tables, ticks and the Inspector, in English and Turkish, through the one display formatter. Exact-value tooltips, exports, plans, canonical JSON and editable inputs stay ASCII; negative zero shows as 0; exponents and hyphens in identifiers, ranges and hashes are untouched. | before [04](screens-r1/before/04-relate-hyphen-minus.jpg), after [04](screens-r1/after/04-relate-typographic-minus.jpg) |
| **G. UX corrections** | Returning-user Overview Inspector shows next actions, not "First steps" ([08](screens-r1/after/08-overview-returning.jpg)). Core warnings in the interface language by a code-and-text whitelist with the original one click away and unknown text verbatim ([14](screens-r1/after/14-turkish-light-relate-saved-warnings.jpg)). The Insights outcome now follows the language. Headline elevated; possible explanations beyond the first two behind a disclosure (every limitation stays visible). AX-01 activity is owned by the request that started it (a late completion cannot clear a newer one, a bridge failure ends the status), the elapsed time is monotonic, no nested live region, Insights scrolling honours reduced motion. Information notices clear themselves after 8 s; refusals stay. | tests; screens as linked |

## Verification

| Check | Result |
|---|---|
| `uv run pytest` | **965 passed** (was 918; 47 new in `tests/test_studio_display_ops.py`) |
| `ruff check` / `ruff format --check` | clean |
| Frontend `eslint`, `tsc --noEmit`, `vitest run`, `vite build` | clean; **144 tests passed** (was 116; 28 new in `studio005r1.test.tsx` and `format.test.ts`) |
| `cargo test --locked` | 15 passed (the allow-list test covers the three new operations) |
| CI on the PR | see the PR; head at report time is stated in the PR comment |
| Staged build (`build_app.py --zip`) | arm64, ad hoc signature valid, no build paths embedded; commit and checksum in the PR comment |

New Python tests: histogram extrema (constant, singleton, empty, negative, extreme finite, bins unchanged for an
ordinary column), cluster membership (Core arrays, missing rows, pagination, filter, search, duplicate and missing
labels, saved result without the file, corrupt arrays, 3,000 rows), eligibility preview against the actual Core
result for every operation and missingness pattern (overlapping, zero eligible, constant feature, too few rows), no
dispatch and no Guard change before confirm, single use and stale handling, matching-file linking (correct, altered
value, reordered rows, different bytes, different reading, wrong file, cancelled, several datasets, the open dataset
kept), axis domains (non-positive value outside the drawn sample, extreme and constant positive values, centroids),
and **protected identities**: for each operation the result, plan and Passport hashes equal a direct Core run before
and after every new read path, and the Passport replays with `exact_match`.

## Protected values (unchanged)

- Intro video SHA-256 `3396a837640a223e2fd24eec88763aeb22aaaafa391ffbb8cb389742b8c29cf1`; the build record of each
  staged app repeats it. `src/axiom`, `src/axiom_router`, the planner and Insights prompts and validator, the model
  pack and adapter and the offline worker have an empty diff against the base.
- Native: the same plan on the same file gives the same result hash in the packaged app before and after R1
  (Relate `gdp_growth_pct` × `unemployment_pct`: `1663719ebf…712661`; saved Cluster result `15fb9abb4d…` opened by its
  stored hash).

## How it was verified natively

The packaged app before (the R0 staged build, commit `7939760`) and after (the R1 staged build), each with a
**throwaway HOME**, AX-01 auto-load off and no model pack installed (no model could be loaded or asked), driven with a
pid-scoped Accessibility driver and captured as the test copy's own window. Public data only (see
[DATA_SOURCES.md](DATA_SOURCES.md)) plus one small synthetic file for the checks that need a constant, negative or
skewed column (`synthetic_r1_checks.csv`, 20 rows, generated for this purpose, not committed). Scenes: constant
column; Cluster result with names, search and log axis; Relate with a missing value (preview and result); saved result
without the file, a wrong file, a same-name file with one changed value, and the correct file; Turkish, light, 13-inch
window (1280 × 800); keyboard entry in the search field. jsdom tests (Vitest) are not native evidence.

## Honest limits and remaining issues (not fixed, reported)

- One Mac, one person driving. Native checks were manual scenes, not a usability study.
- A same-values, different-bytes file (for example a different line-ending layout) is refused by design and covered
  by a Python test; the native scene for it was not captured because the provinces file already uses CRLF.
- Insights prose (Core and template text) keeps its ASCII hyphen-minus and wording ("Pearson correlation -0.023");
  only labels, tables and charts use U+2212. The Insights first observation still restates the headline number:
  both are Core-generated text and rewriting them is outside this authorization.
- Hypotheses beyond the first two are behind a disclosure; limitations are always visible.
- Points have native (mouse) tooltips; there is no keyboard focus ring per point.
- The preview counts are exact for the stated rules but remain a preview: the Core result after confirmation is the
  record. A cluster plan the Core refuses for another reason (for example a constant feature) is not predicted.
- The name-like label column is only a default suggestion.
- Error notices persist until dismissed; a failed link leaves its refusal on screen.
- Matching-file limitation: a saved result can only be linked to the exact original bytes parsed the original way;
  an edited, re-exported or re-encoded copy, however similar, is refused.
