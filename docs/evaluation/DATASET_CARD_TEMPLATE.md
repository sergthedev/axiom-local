# Dataset card template — independent AX-01 evaluation set (DRAFT TEMPLATE)

Status: **template (Issue #35); no dataset exists.** Fill in only from records. Write "unknown" rather than guess.
Fields in `[ ]` are blanks; `[OWNER DECISION]` marks a choice the owner makes before collection.

## 1. Summary

| Field | Value |
|---|---|
| Name and version | `[ e.g. AXEVAL-TR/EN v0.1 ]` |
| Item schema | `axeval.item/0.1-draft` ([TOOLING.md](TOOLING.md)) |
| Status | proposed / collected / adjudicated / frozen / spent (one) |
| Purpose | evaluation of request understanding (plans, clarifications, refusals); Insights has its own card |
| Not for | training on validation or test items; any claim outside the described distribution |
| Pre-registration | `[ id, commit ]` |
| Manifest | `[ path, SHA-256 of each file ]` |

## 2. Composition (counts, not text)

| Split | Items | Components | Authors | Schema families | Lineages | TR / EN / mixed |
|---|---|---|---|---|---|---|
| development | | | | | | |
| validation | | | | | | |
| test (sealed) | | | | | | |

Per item type and per header style: `[ table ]`. Model-generated items: **0 in validation and test** (required); in
development: `[ count, labelled ]`.

## 3. Authors and reviewers

- Number of authors, reviewers, adjudicators and experts; role labels as declared; pseudonymous codes only.
- Recruitment route and compensation: `[OWNER DECISION]`.
- Consent: form version `[ ]`; consent record identifiers and dates are held by the owner; the card lists only the count
  of signed records and the form version. No personal data appears in the card or the repository.
- Conflict-of-interest declarations: count and how handled.

## 4. Provenance and licence of schema families (one row per family)

| Family id | Source (publisher, title) | URL | Version or access date | Terms read (REF-NNN) | Licence of the layout | What is used (headers only / synthetic values / licensed values) | Confirmed by, date |
|---|---|---|---|---|---|---|---|
| `[ ]` | | | | | | | |

A family whose terms cannot be confirmed is not used (protocol section 9). Any family used for evaluation is excluded
from every training set.

## 5. Licence of the items

- Development items: `[OWNER DECISION: proposal CC BY 4.0]`; validation items: `[ ]`; test items: `[ ]` (unpublished
  until spent, then `[ ]`).
- Attribution: `[OWNER DECISION]`.

## 6. Labelling

- Two independent reviewers per item; adjudication by `[role]`; guide version `[ ]`.
- Agreement before adjudication, per field, item type and language (kappa, alpha, number of items).
- Items reclassified to AM after unresolved disagreement: `[count]`. Items removed: must be 0, or listed with reasons.

## 7. Splits and leakage

- Split tool and version, targets, tolerance, achieved shares, component sizes.
- Leakage thresholds (as pre-registered) and the leakage report hash; result must be `passed: true`.

## 8. Custody

Custodian role, storage class, access log summary ([custody protocol](SEALED_CUSTODY_PROTOCOL.md)). Statement of what
the hash does and does not guarantee.

## 9. Known limitations

- Small author pool; shared cultural priors; Turkish and English coverage; domains of the layouts.
- Surface leakage checks cannot detect paraphrases with little word overlap.
- Anything learned from the pilot (agreement, design effect, time).

## 10. Changes

| Date | Version | Change | Reason |
|---|---|---|---|
