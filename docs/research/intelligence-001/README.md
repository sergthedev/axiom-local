# INT-001A: architecture and failure analysis (research only)

Issues #27 and #28. Status: **proposal for technical review.** No training, inference, benchmark, held-out access,
application installation, download, dependency change or runtime code change was part of this work. Snapshot read:
PR #26 head `1a7c3fee820557c1d366225c45f8bb0a2832174d` (read only; the PR was not modified).

| Document | What it answers |
|---|---|
| [EXECUTIVE_MEMO.md](EXECUTIVE_MEMO.md) | The recommendation, findings, first tickets, decisions requested, limits. Start here |
| [EVIDENCE_AND_FAILURES.md](EVIDENCE_AND_FAILURES.md) | What the evidence shows and does not; the five live failures traced through the pipeline; failure taxonomy; hypotheses with falsifying tests; discrepancies found |
| [ARCHITECTURE_OPTIONS.md](ARCHITECTURE_OPTIONS.md) | Options compared; the recommended staged hybrid; model candidates with licences and size estimates; linking levels; Insights options; stages and rollback |
| [ASSISTANT_CONTRACTS.md](ASSISTANT_CONTRACTS.md) | Typed contracts (context, request, verdict, plan graph, session, method card, insight/2, report), pseudocode, journeys, compatibility |
| [CORE_PLUS_ROADMAP.md](CORE_PLUS_ROADMAP.md) | Statistical methods to add, in stages, each with its oracle and acceptance criteria |
| [DATA_EVAL_PROTOCOL_DRAFT.md](DATA_EVAL_PROTOCOL_DRAFT.md) | Independent, human-authored evaluation: metrics, splits, sample-size arithmetic, comparisons, stop rules |
| [RESOURCE_AND_RELEASE_GATES.md](RESOURCE_AND_RELEASE_GATES.md) | Hardware budgets, readiness vocabulary, release gates G-A to G-K, safeguards, risks, human resources |
| [TICKETS_AND_DEPENDENCIES.md](TICKETS_AND_DEPENDENCIES.md) | Priority and dependency table, first proposed tickets with boundaries, decisions D-1 to D-11 |
| [SOURCES.md](SOURCES.md) | Source map with reading depth, limits and licences |

Related: ADRs [0017](../../decisions/0017-hybrid-staged-assistant-architecture.md),
[0018](../../decisions/0018-constrained-generation-and-claim-verification.md),
[0019](../../decisions/0019-core-plus-method-registry-and-dependency-policy.md),
[0020](../../decisions/0020-evaluation-governance-and-release-gates.md) (all Proposed); references REF-042 to REF-078 in
[REFERENCES.md](../../../REFERENCES.md); [evidence record](../../evidence/intelligence-001/README.md).

Vocabulary used throughout: four statuses are kept apart (**proposed, implemented, measured, independently verified**);
everything in this package is *proposed*. "S0 to S5" appears twice with different meanings: as **roadmap stages** in
`ARCHITECTURE_OPTIONS.md` and as **compared systems** in `DATA_EVAL_PROTOCOL_DRAFT.md`; each document says which it means.
Thresholds, sample sizes and budgets are arithmetic or proposals, not results.
