# Architecture Decision Records

One file per significant decision: `NNNN-short-title.md`, based on [0000-template.md](0000-template.md).
Statuses: Proposed, Accepted, Superseded, Rejected. Cite `REF-NNN` IDs from `REFERENCES.md`.

| ADR | Title | Status |
|-----|-------|--------|
| [0001](0001-initial-architecture.md) | Initial architecture and tooling | Accepted by technical lead; owner approval pending |
| [0002](0002-dependency-stack-and-python-version.md) | Dependency stack and Python version | Proposed |
| [0003](0003-input-guard-and-dataset-snapshot.md) | Input guard, dataset snapshot and provisional caps | Proposed |
| [0004](0004-statistical-kernels-and-accuracy-criteria.md) | Inspect, Relate and Compare kernels and accuracy criteria | Proposed |
| [0005](0005-typed-plans-binding-and-result-serialization.md) | Typed plans, plan binding and result serialization v1 | Proposed |
| [0006](0006-kmeans-contract-and-postconditions.md) | K-means contract and independent postconditions | Proposed |
| [0007](0007-analysis-passport-and-environment-capture.md) | Analysis Passport v1 and environment capture | Accepted (owner ratified 2026-11-25) |
| [0008](0008-replay-mismatch-classification-and-comparison-criteria.md) | Fresh-process replay, mismatch classification and comparison criteria | Accepted (owner ratified 2026-11-25) |
| [0009](0009-ax01-candidate-contract-and-schema-projection.md) | AX-01 candidate contract, schema projection and semantic validation | Proposed |
| [0010](0010-axiom-guard-confirmation-and-dispatch.md) | AXIOM Guard, explicit confirmation and one-shot dispatch | Proposed |
| [0011](0011-axbench-benchmark-metrics-and-sealing.md) | AXBENCH benchmark design, metrics and owner sealing of the final test | Proposed |
| [0012](0012-optional-model-environment.md) | Optional Apple Silicon model environment and experiment protocols | Proposed |
| [0013](0013-studio-architecture.md) | AXIOM Studio desktop architecture, bridge protocol and design system | Proposed |
| [0014](0014-studio-packaging-ax01-integration-and-update-contract.md) | Standalone Studio app, optional AX-01 worker and update contract | Proposed |
| [0015](0015-ax01-insights.md) | AX-01 Insights: an evidence-grounded interpretation layer | Proposed |
| [0016](0016-studio-read-only-projections.md) | Read-only display projections for Studio: histogram extrema, cluster members, eligibility preview, matching-file link, log axes | Proposed |
| [0017](0017-hybrid-staged-assistant-architecture.md) | Staged hybrid architecture for AX-01 and the research assistant (INT-001A) | Accepted as a bounded design decision (Issue #31); not a runtime authorization |
| [0018](0018-constrained-generation-and-claim-verification.md) | Schema-conditioned constrained generation and claim verification (INT-001A) | Accepted as a bounded design decision (Issue #31); not a runtime authorization |
| [0019](0019-core-plus-method-registry-and-dependency-policy.md) | Core+ method registry, dependency policy and engine identity (INT-001A) | Accepted with the approved dependency policy (Issue #31); not a build authorization |
| [0020](0020-evaluation-governance-and-release-gates.md) | Independent evaluation governance and release gates (INT-001A) | Accepted for protocol preparation only (Issue #31); collection and thresholds gated |
| [0023](0023-correlation-matrix.md) | Correlation matrix (`relate.corr_matrix`), the first Core+ method: plan, result, caps, cancellation, manual route, engine identity release note | Proposed (Issue #34); implemented on a draft PR under review |
| [0024](0024-independent-evaluation-tooling.md) | Independent evaluation preparation tooling `axeval` (INT-001C-0 T6, Issue #35) | Proposed |

Numbering: the experiment lineage (PR #15, #16) and the product lineage (PR #18 to #26) both used 0013 and 0014 for different
records. The product lineage keeps 0013 and 0014 and 0015 to 0020; the original experiment ADRs are **reserved 0021 and
0022** and nothing was renamed. The provenance map with original hashes and the verification is in
[ID_RESERVATIONS.md](ID_RESERVATIONS.md). ADR 0023 (Issue #34) and ADR 0024 (Issue #35) are used; the next unused identifier is 0025.

Status vocabulary: **Proposed** (written, not decided), **Accepted** (decided as a design; the row says exactly what is
and is not authorized), **Superseded**, **Rejected**. An accepted ADR is not an implemented or released feature, and no
row here claims that every earlier ADR was ratified: rows 0002 to 0006, 0009 to 0016 are still **Proposed**. What is
proposed, accepted and shipped is summarized in [GOVERNANCE_STATUS](../evidence/int-001b/GOVERNANCE_STATUS.md).
