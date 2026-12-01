# Sealed test custody protocol — DRAFT

Status: draft for owner decision (Issue #35). **No sealed split exists, no custodian has been named and nothing is in
custody.** This document claims no custody; it describes what custody would require and what it cannot guarantee.

## 1. What a seal can and cannot do

- A published SHA-256 manifest shows later that the sealed files were **not changed** after the freeze. It does **not**
  prevent anyone from reading them, and it does not show that nobody read them (DR-005 made the same point for AXBENCH).
- Confidentiality therefore rests on people and storage, not on hashes. The honest claim after a run is "held by the
  custodian under this protocol, with this access log", not "unseen".

## 2. Roles

| Role | Who (owner decision OD-7) | May | May not |
|---|---|---|---|
| Custodian | `[ ]`, a person; recommended: not an item author, annotator or developer | hold the only copies, run the frozen leakage check and the frozen evaluation harness, publish aggregate reports | edit items; share item text |
| Owner | repository owner | appoint the custodian; authorize each unsealing | read test items unless acting as custodian (then recorded) |
| Implementing tool (Claude Code), technical lead (ChatGPT), any AI tool | n/a | receive aggregate counts after the custodian's disclosure check | receive, read, summarise or process test or validation item text in any form |

AI tools are excluded because their inputs leave the custodian's control and because the implementing tool must not
see the items it will be judged on (ADR 0020, protocol section 9). This exclusion is separate from the system under
test: a later, explicitly authorized run of the local AX-01 pipeline on test items (permission P-7) is performed by the
custodian, on the custodian's machine, with a frozen harness, and does not send item text to any AI service.

**Reports.** Per-item outputs of the tools (component lists, leakage findings with item identifiers) stay with the
custodian. Identifiers are not proof of anonymity. Only aggregate counts are shared, after the custodian has checked
that they disclose nothing about item content.

## 3. Storage

- `[OWNER DECISION: medium]`, for example an encrypted removable volume plus one encrypted backup, kept offline.
- Never inside the Git repository, a cloud-synced folder, or **any folder connected to an AI tool** (including folders
  granted to an AI assistant on the development computer). A folder grant would let a tool read the files.
- Item-to-author links and consent forms are stored separately from item text (see the consent draft).

## 4. Freeze

1. Splits are assigned by `python -m axeval split` and checked by `python -m axeval leakage` (identifier-only output).
2. The manifest lists every split file and script with SHA-256; it is committed. Only test-split metadata (counts per
   type, language and family; component count) and hashes are public.
3. The leakage check that involves test items is run **by the custodian** in freeze mode (it fails closed on an
   empty or mismatched assignment, an unknown split name or an empty split). The report contains no request text or
   headers (`contains_request_text: false`, tested); its per-item findings stay with the custodian, and only aggregate
   counts are shared.
4. Custody (OD-7) is in place before any held-out material exists. Pilot material is never held-out.

## 5. Unsealing

- Only for a pre-registered analysis (permission P-7), once per analysis, with the custodian running the frozen
  harness. Per-item system outputs can quote or paraphrase item text, so they stay with the custodian; only the
  pre-registered aggregate tables leave.
- Every access (date, who, purpose, files, hash check result) is written to an access log kept by the custodian and
  summarised in the evaluation report.
- After an unsealing the test split is **spent** for that question; a new question needs a new pre-registration and,
  for a claim of independence, new items.

## 6. Incidents

If a test or validation item is seen by anyone outside this protocol (including an AI tool), or an unlogged access,
a hash mismatch or a storage breach is found:

1. the custodian records the incident and stops every evaluation that uses the affected split;
2. the affected freeze is **invalid**: no result from it supports a gate or a claim;
3. continuing needs a new, approved pre-registration and a new freeze. Removing the contaminated components after
   results have been seen and treating the remainder as the same registered test is not allowed;
4. the evaluation report states the incident.

Incidents are never hidden to protect a result.

## 7. Limits

- Custody depends on the custodian's discipline; there is no technical enforcement on a personal computer.
- Authors keep their own memory of what they wrote; author separation between splits limits but does not remove this.
- The burned AXBENCH validation set, the AXBENCH sealed final test and the TR04 held-out set are unaffected by this
  protocol and stay under their own rules.
