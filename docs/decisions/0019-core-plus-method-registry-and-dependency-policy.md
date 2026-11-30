# ADR 0019: Core+ method registry, dependency policy and engine identity

- Status: Accepted with the approved dependency policy as a bounded design decision (Issue #31, INT-001B T1, 2026-11-30). **Not a build authorization**: no dependency edit and no Core+ code is part of T1. Originally proposed in INT-001A.
- Date: 2026-11-30
- Issue / PR: Issues #27 and #28 (INT-001A); documentation-only draft PR targeting `feat/studio-005-product-excellence`
- Extends ADR 0004, ADR 0005, ADR 0007, ADR 0008; changes none of them

## Context

The Core offers four operations (Inspect, Relate, Compare, Cluster). A research assistant needs more: a correlation
matrix, uncertainty intervals, effect sizes, regression with robust standard errors, later time-series diagnostics.
Each method must keep ADR 0004's standard: an independent oracle, frozen tolerances, metamorphic tests and a
reviewed explanation. `scipy` 1.18.1 is already locked as a transitive dependency of scikit-learn; `statsmodels` 0.15.0
(BSD-3-Clause) exists as an independent implementation (REF-050, REF-075, REF-076). The engine identity
(`engine_sha256`) is a SHA-256 over `axiom/*.py`, so any new file changes it and makes replay of older Passports compare
numerically (ADR 0007, ADR 0008). AGENTS.md lists forecasting and retrieval as out of scope.

## Alternatives considered

- Adopt `statsmodels` as a runtime dependency: rejected; it would be the implementation and the oracle at once, and it
  enlarges the packaged app.
- Add `pandas`: rejected; no need, large, and changes parsing semantics (ADR 0003).
- A Passport 2 with per-operation code identity: recorded as an option, rejected for CP1 because it changes the Passport
  schema for no calculation benefit yet.
- Interface-first (show more charts) without new methods: does not answer the research questions.

## Decision

1. **Method registry** (`axiom.method-registry/1`): one data entry per method (estimand, inputs, assumptions, missing
   policy, diagnostics, result schema, oracle layers, frozen tolerance reference, Guard checks, UI contract, insight
   facts, method card, references). CI iterates the registry, so adding a method without its oracle, Guard checks,
   method card and UI contract fails.
2. **Dependency policy.** Kernels in-house on numpy and scipy. `scipy` becomes a *direct* pinned dependency (no new
   package in the lock). `statsmodels` and a high-precision library are **development-only oracles**, never shipped.
   `pandas` is not introduced. `linearmodels` (NCSA) is considered only for a later panel stage.
3. **Engine identity.** For CP1 the identity changes with the first new file; this is stated in release notes. Older
   Passports keep replaying within their recorded criteria. A Passport that contains a new operation fails on an older
   engine with the existing unknown-operation error.
4. **Versions.** New operations are new plan tags; each result block has its own version (`axiom.result.<operation>/N`).
5. **Oracle layers per method:** exact rational where feasible, NIST StRD where a certified dataset exists (REF-016,
   REF-078), an independent library as development oracle, known-answer fixtures, metamorphic tests (scale, shift,
   permutation, duplication). Tolerances are frozen before measurement (the EXP-002 lesson).
6. **Explicit policies in the plan.** Missing-data handling (pairwise or listwise), multiplicity policy, standard-error
   type and interval level are plan fields the person sees, not defaults hidden in a kernel.
7. **Staged release** CP1 (matrix, crosstab, outlier flags, missingness profile), CP2 (intervals, Welch, effect sizes,
   chi-square or Fisher, OLS with classical and HC3 errors, multiple-testing policy), CP3 (time axis, lineage,
   diagnostics, benchmark forecasts), CP4 (PCA, panel and causal designs). CP3 forecasting and any retrieval beyond
   method-card lookup need an owner amendment of the scope lock (D-1). Nothing here is authorized to be built.
8. **Language of inference:** intervals and effect sizes first, p-values secondary, no significance stars, a standing
   warning that association is not causation, a spurious-regression guard before any regression on trending series
   (REF-069).

## Tradeoffs and consequences

- Each method is a separate verification effort; the roadmap sequences them and refuses a method without an oracle.
- Direct `scipy` pinning makes an existing transitive dependency explicit; its version moves are reviewed.
- Engine identity change means older results replay as "different environment" numerically, by design.

## Unvalidated assumptions

- That the oracle layers are sufficient for HC3 and for any method with small-sample corrections (needs an expert
  reviewer, D-6).
- That stationarity-test tables can be transcribed or derived without a new dependency (deferred, D-4).
- Bibliographic-only references (REF-065 to REF-074) must be read before method cards are written.

## References

REF-007, REF-009 to REF-012, REF-016, REF-017, REF-050, REF-065 to REF-078; ADR 0004 to ADR 0008;
`docs/research/intelligence-001/CORE_PLUS_ROADMAP.md`.

## Acceptance record (INT-001B T1, Issue #31)

**Accepted: the method registry design, oracle layers, explicit plan policies, staged release and the dependency
policy**, with the following clarifications from the Technical Lead.

1. **Dependency policy (owner-approved).**
   - `scipy` becomes a **direct, pinned** dependency at the version already locked. Inspection of `uv.lock` on this
     branch: `scipy` 1.18.1 is locked as a dependency of `scikit-learn` 1.9.1, so the pin adds no new package. The actual
     edit of `pyproject.toml` and `uv.lock` belongs to ticket **T4** and is **not** made in T1.
   - `statsmodels` and a high-precision library are **development-only oracles**, added only when a method needs them,
     never shipped in the application.
   - `pandas` is not introduced.
2. **Reconciliation.** `TICKETS_AND_DEPENDENCIES.md` section 2 (T4) said "`scipy` remains transitive in this ticket" while
   this ADR says "direct pinned". The owner's policy governs: **direct pinned, edited in T4**. The ticket text was
   amended to say so.
3. **Engine identity.** The first new file under `src/axiom/` changes the engine code identity. **Correction of a
   name:** the field the code records is `code.package_files_sha256` (`axiom.environment.package_files_sha256`, a SHA-256
   over the relative names and bytes of the `axiom` package's `.py` files; ADR 0007); the body of this ADR calls it
   `engine_sha256`, which exists only in that prose. The change is acknowledged. It must come with: legacy Passports and
   their historical digests unchanged (no recomputation, no rewrite); accurate replay classification (a changed code
   identity is an observed environment difference, so an older Passport replays in `cross_environment_numeric` mode under
   ADR 0008, and is reported by that ADR's categories, never as a byte-identical `exact_match` on the strength of a
   claim that nothing changed); an explicit release note; and a Passport that contains a new operation failing on an
   older engine with the existing unknown-operation error. **No Passport v2 now.**
4. **Authorized Core+ scope.** Only the **correlation matrix** (ticket T4, CORE-PLUS-1a) is explicitly authorized *in
   principle and under review*; it still needs its own approval and review gates before any code. This is not a broad
   method rollout. CP2 and later stages, benchmark forecasting and any retrieval beyond lookup stay excluded.
5. **Static method-card lookup** is allowed as design scope: local, versioned, static files shipped with the application and
   looked up by method identifier. It excludes retrieval over user text, embeddings, vector search, any network access and
   any model that writes method content. RAG, advanced retrieval and forecasting remain excluded by the scope lock in
   `AGENTS.md`.
6. Bibliographic-only references (REF-065 to REF-074) must be read in full before a method card relies on them.

Not shipped: nothing in this ADR is implemented. The scope lock text is in `AGENTS.md`; no other roadmap item can weaken it.
