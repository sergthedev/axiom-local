# Independent evaluation package (INT-001C-0, T6): drafts for owner and technical review

Status: **draft preparation only (Issue #35).** Nothing here has been approved, sent to anyone, signed or used.
No person was recruited or contacted, no consent was collected, no item was authored, generated or acquired, no
annotation was made, no system was run or scored, and no sealed, validation or held-out file was opened. Every number
below that is not a formula result is a **proposal** or an **estimate**, labelled as such.

The package implements the preparation step that [ADR 0020](../decisions/0020-evaluation-governance-and-release-gates.md)
accepted "for protocol preparation only" and follows
[DATA_EVAL_PROTOCOL_DRAFT.md](../research/intelligence-001/DATA_EVAL_PROTOCOL_DRAFT.md) and
[RESOURCE_AND_RELEASE_GATES.md](../research/intelligence-001/RESOURCE_AND_RELEASE_GATES.md). Where this package
differs from the protocol, the difference is stated in the document concerned and in the
[owner decision sheet](OWNER_DECISION_SHEET.md).

| Document | Purpose | Who must approve before use |
|---|---|---|
| [CONSENT_DRAFT_EN.md](CONSENT_DRAFT_EN.md), [CONSENT_DRAFT_TR.md](CONSENT_DRAFT_TR.md) | Draft information and consent text for authors and reviewers | Owner (content, licence, compensation, withdrawal, contact); native Turkish review; legal review is the owner's call |
| [AUTHOR_INSTRUCTIONS.md](AUTHOR_INSTRUCTIONS.md) | What item authors write and must not do | Owner and technical lead |
| [ANNOTATION_AND_ADJUDICATION_GUIDE.md](ANNOTATION_AND_ADJUDICATION_GUIDE.md) | Blind labelling of acceptable-outcome sets, severity rubric, adjudication, conflicts of interest | Technical lead; owner names the adjudicator |
| [DATASET_CARD_TEMPLATE.md](DATASET_CARD_TEMPLATE.md) | Dataset card with provenance, licence and consent-record fields | Owner (licence); technical lead |
| [SEALED_CUSTODY_PROTOCOL.md](SEALED_CUSTODY_PROTOCOL.md) | How a sealed test split would be held, checked and opened; what a hash does not do | Owner (custodian, medium) |
| [PREREGISTRATION_TEMPLATE.md](PREREGISTRATION_TEMPLATE.md) | Frozen analysis plan: metrics, denominators, gates, uncertainty, anti-gaming rules, Insights kept separate | Technical lead; owner fixes thresholds |
| [PILOT_PROPOSAL.md](PILOT_PROPOSAL.md) | Small pilot (proposal: 5 authors, 150 items), workload, recruitment and conflict handling | Owner |
| [OWNER_DECISION_SHEET.md](OWNER_DECISION_SHEET.md) | Every open owner decision, and the separate permissions each later stage needs | Owner |
| [TOOLING.md](TOOLING.md) | The `axeval` tools: item format, grouped splits, leakage and agreement checks, interval arithmetic | Technical lead |

Tooling: `src/axeval/` (standard library only; [ADR 0024](../decisions/0024-independent-evaluation-tooling.md)),
tested in `tests/test_axeval.py` on the invented fixtures in `tests/fixtures/axeval/`. The fixtures are not an
evaluation corpus and must never be copied into one.

Evidence and limitations of this step: [docs/evidence/int-001c-0/README.md](../evidence/int-001c-0/README.md).
