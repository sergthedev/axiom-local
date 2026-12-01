# ADR 0024: Independent evaluation preparation tooling (`axeval`)

- Status: Proposed (INT-001C-0 T6, Issue #35); preparation only. No collection, scoring or model execution is authorized by it.
- Date: 2026-12-01
- Issue / PR: Issue #35; draft PR targeting the T1 branch (PR #37)
- Builds on ADR 0020 (accepted for protocol preparation only); does not change it

## Context

ADR 0020 requires grouped splits by author, schema family and paraphrase, automated leakage checks and agreement
statistics, all prepared and tested before any item exists. Issue #35 adds: split by disjoint author **and** family
**and** paraphrase lineage via connected components, report infeasible splits, keep the sealed test inaccessible to the
implementer, and test only on invented fixtures. The existing AXBENCH package (`src/axbench`) was written for
self-authored benchmarks; its package import pulls in the router (`axiom_router`) that the new evaluation will measure.

## Alternatives considered

- **Extend `axbench`.** Rejected: importing it loads the router and the generator of the burned benchmarks, so the
  evaluation's normalisation and vocabulary could silently coincide with the system under test.
- **Group by the tuple (author, family, lineage).** Rejected: two items sharing only an author would land in different
  splits. Connected components are the smallest grouping that satisfies all three disjointness constraints at once.
- **Random component assignment with a seed.** Not needed: a deterministic largest-first greedy assignment is
  reproducible without a seed and independent of input order; it does not search for an optimal balance.
- **Cut a large component to meet target shares.** Rejected: that is exactly the leakage the split exists to prevent.
  Infeasibility is reported instead, and the pilot proposal plans authoring in disjoint author blocks.
- **A third-party agreement or statistics library.** Rejected: no new dependency is authorized. Exact rational
  arithmetic in the standard library suffices; scikit-learn and SciPy (already in the lock) serve only as test oracles.

## Decision

1. A new package `src/axeval` that imports only the Python standard library (enforced by a test) and is added to the
   wheel's package list. No dependency or lock change.
2. Draft item schema `axeval.item/0.1-draft` with gold as a non-empty set of acceptable outcomes and an explicit
   `fictional_fixture` flag; files mixing fixtures with real items are refused.
3. Split units are connected components over shared author, family, lineage and explicit paraphrase links; whole
   components are assigned; infeasible plans are reported and never written.
4. Leakage reports contain identifiers, split names and similarity values only, so a custodian can share a report on a
   sealed split without disclosing it. Thresholds are proposals to be fixed in the pre-registration before use.
5. Agreement: Cohen's kappa and nominal Krippendorff's alpha in exact rational arithmetic; undefined values are `null`.
6. Bounds: Wilson, exact one-sided upper bound, zero-event sample size, design effect, seeded cluster bootstrap. No
   scoring of systems; a scoring harness is a later permission (P-6 in the owner decision sheet).

## Tradeoffs and consequences

- A small amount of interval code duplicates `axbench.stats` to keep the independence rule; both are tested against
  SciPy.
- The leakage checks are quadratic in the number of items; acceptable for the pilot, unmeasured for a full collection.
- Surface similarity cannot detect a paraphrase with few shared words; this is stated in every report's documentation.

## Unvalidated assumptions

- That the proposed thresholds (edit ratio 0.20, n-gram Jaccard 0.60, header Jaccard 0.80) separate real near
  duplicates from distinct requests; they are untested on real items and must be fixed by the owner and technical lead.
- That authors can be assigned exclusive layouts so that grouped splits are feasible at the full size.

## References

REF-085 (Krippendorff's alpha), REF-086 (Cohen's kappa as implemented in scikit-learn), REF-087 (Wilson and
Clopper-Pearson intervals as implemented in SciPy); ADR 0011, ADR 0020; `docs/evaluation/`.

## Revision (2026-12-01, Technical Lead review of PR #44, comment 7320290767)

Still Proposed. Changes made in response to the review, all inside the package and its documents:

- Public boundaries fail closed with closed error codes (`axeval.errors`): strict JSON (no duplicate keys, no
  non-finite constants), identifiers by full match, no value, text or path in any message. `leakage_report` in freeze
  mode rejects an empty corpus, an assignment that does not name exactly the items, unsupported split names and empty
  splits; a diagnostic mode exists and is never freeze-eligible. `assign` validates split names, finite shares,
  tolerance in [0, 1] and an empty corpus, and never assigns to a zero-target split.
- Split results distinguish "no feasible assignment found by the heuristic" from "proven infeasible" (simple
  certificates only).
- Set-valued labels use a typed encoding, so a set and a scalar cannot collide.
- A cluster bootstrap with all outcomes equal is flagged `degenerate` and documented as unusable for zero-event claims.
- The severity rubric follows owner decision OD-6 (option B, PR #44 comment 7323449978).

