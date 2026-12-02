# Evidence index

| File | Purpose |
|------|---------|
| [CLAIMS.md](CLAIMS.md) | Project claims, each with a status and evidence link |
| [DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md) | Chronological record, including decisions, failures and tradeoffs |
| [AI_CONTRIBUTIONS.md](AI_CONTRIBUTIONS.md) | Actual AI/tool contributions and human checks |
| [experiments/](experiments/README.md) | Experiment manifests and their sanitized result files (EXP-001) |
| [intelligence-001/](intelligence-001/README.md) | INT-001A source snapshot (model, package and hardware metadata); research documents are in [docs/research/intelligence-001/](../research/intelligence-001/README.md) |
| [int-001b/](int-001b/README.md) | INT-001B T1 report: governance changes and diagnostic provenance (tests, limits), governance status, ledger template; T2 report: [deterministic understanding and verifier v0](int-001b/T2_UNDERSTANDING.md) (shadow only); T3 report: [schema-conditioned output constraint](int-001b/T3_CONSTRAINT.md) (offline automaton and mock token mask, not wired); [T5 runtime compatibility audit](int-001b/T5_RUNTIME_COMPATIBILITY.md) (static inspection) |
| [int-001c-0/](int-001c-0/README.md) | INT-001C-0 T6 report: independent evaluation preparation (draft documents in [docs/evaluation/](../evaluation/README.md), `axeval` tooling, tests, limits) |
| [int-001b/T7_CLAIM_VERIFIER.md](int-001b/T7_CLAIM_VERIFIER.md) | INT-001E-0 T7: deterministic claim verifier for existing Insights facts and templates (contract, predicate coverage, reason codes, gaps, gates) |

Statuses: **proposed** (idea only) · **implemented** (code/docs exist) · **measured** (observed in a recorded run)
· **independently verified** (reproduced against an independent reference or by a different reviewer).
No privacy-sensitive material (paths, chats, secrets, personal records) belongs here.
| [final-001/Q5_QA_REPORT.md](final-001/Q5_QA_REPORT.md) | FINAL-001 Q5: offline QA of the integration candidate, coverage map, measured results, staged-build blocker |
| [final-001/Q6_DOC_RECONCILIATION.md](final-001/Q6_DOC_RECONCILIATION.md) | FINAL-001 Q6: check of the PR #50 documentation against the implementation, with an additive patch ([preview-reconciliation.patch](final-001/preview-reconciliation.patch)); [cleanup manifest](final-001/CLEANUP_MANIFEST.md), [release notes draft](final-001/RELEASE_NOTES_DRAFT.md), [handoff script](final-001/HANDOFF_SCRIPT.md) |

| [final-002/README.md](final-002/README.md) | FINAL-002: research-preview distribution record (identities, pack cleanup, native smoke test of the distributed artifacts, isolation findings, redistribution basis, gate status) |
