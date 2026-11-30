# ADR identifier reservations and provenance map

Status: **governance record** (INT-001B T1, Issue #31, parent #27; Technical Lead decision on the numbering collision,
INT-001A decision D-11). It reserves identifiers and records provenance. It does not move, rename, rewrite or merge any
file, branch or experiment record.

## The collision

Two lines of work, started from the same base, each wrote ADRs numbered 0013 and 0014 for different decisions:

- the **experiment lineage** (EXP-TR03 and EXP-TR04, PR #15 and PR #16, which build on the frozen experiment branches of
  PR #11 and PR #13), and
- the **product lineage** (Studio, PR #18, #20, #22, #24, #26, and the INT-001A research branch, PR #29), which also holds
  ADRs 0015 to 0020.

The two sets cannot be merged under the same numbers. Resolution (Technical Lead, Issue #31):

1. The product lineage **keeps** 0013 and 0014 (Studio) and 0015 to 0020.
2. The original experiment ADRs keep their files, text and hashes on their frozen branches, and are **reserved** the
   canonical identifiers **0021** (original EXP-TR03 ADR 0013) and **0022** (original EXP-TR04 ADR 0014) for the day
   they are integrated after separate, reviewed approval.
3. The next unused identifier after the reservations is **0023**.

Nothing was renamed or rewritten. The experiment branches stay frozen; no commit was added to them.

## Mapping

| Reserved canonical ID | Original ID | Original title | Frozen reference | Original path | Git blob | SHA-256 of the file at that reference |
|---|---|---|---|---|---|---|
| **0021** | 0013 | EXP-TR03 research protocol: eligibility, human gates and a bounded single-run LoRA plan | PR #15 head `150992f911659118bb7655b6e22c6261f99c2820`; byte-identical at PR #16 head `03ca6272810a45b5748b170cb471fc828794d650` | `docs/decisions/0013-exp-tr03-research-protocol.md` | `b019af344f4d0c39e6520c0245ba62690bbebc51` | `c7d877fef81fafd2e63f27200f526bafcc0a9e7b9cb212e0c9ec5d4b5ceb1afa` |
| **0022** | 0014 | EXP-TR04: a separate, automated, exploratory one-epoch run on audited synthetic data | PR #16 head `03ca6272810a45b5748b170cb471fc828794d650` | `docs/decisions/0014-exp-tr04-exploratory-automated-run.md` | `7f0d5088b8e79292e7420d427c87afd453324d54` | `ebb0c4f620256897625f4146090271cb73d2ab6d3bd5523542f8ac4078ad1070` |

The SHA-256 values were computed over the file bytes as stored in the named commit
(`git show <commit>:<path> | sha256sum`); the blob identifiers are Git's own. They identify the **original** text. A future
integration must carry these values in the integrated file's provenance header, and the integrated text must differ from
the original only in that header and in the identifier (and in cross-references that name the old identifier).

### Product-lineage identifiers that stay as they are (reference heads, not approvals)

| ID | File | Where it is (head) | Git blob |
|---|---|---|---|
| 0013 | `0013-studio-architecture.md` | PR #26 `1a7c3fee820557c1d366225c45f8bb0a2832174d`, PR #29 `15d31fcb2be4843eacaabf177208c2fccbe3e7e4` (same text) | `6658a34f2e1e8b7fa6698c2f24c04a13852eadd8` |
| 0014 | `0014-studio-packaging-ax01-integration-and-update-contract.md` | PR #26 and PR #29 (same text) | `e0305137e1f19e3cff85b339131c37ab446e5988` |
| 0015 | `0015-ax01-insights.md` | first at PR #24 `05bb3e246081f30a40fa3c064badb60f6916094e` | see the file at PR #29 |
| 0016 | `0016-studio-read-only-projections.md` | first at PR #26 | see the file at PR #29 |
| 0017 to 0020 | INT-001A ADRs | PR #29 | see the files at PR #29; this branch changes their status lines and appends acceptance records only |

Earlier revisions of the Studio 0013 and 0014 exist on earlier Studio branches (0013 at PR #18 `973967536def…` is a
different blob from the later 0013; 0014 at PR #20 `49a34929973d…` differs from the PR #26 text). The PR #26 and PR #29
texts are the reference for the product lineage.

## Historical references

A reference to "ADR 0013" or "ADR 0014" is **ambiguous across lineages**. Until the experiment ADRs are integrated:

- on the experiment branches, "ADR 0013" and "ADR 0014" mean EXP-TR03 and EXP-TR04 (future 0021 and 0022);
- on the product lineage, they mean the two Studio ADRs;
- when text must cite across lineages, write the lineage: "ADR 0013 (experiment lineage, reserved 0021)".

The experiment-lineage files that name the old identifiers and would need a reviewed edit at integration (not edited
now) are, at PR #16 head: `docs/decisions/0013-exp-tr03-research-protocol.md`,
`docs/decisions/0014-exp-tr04-exploratory-automated-run.md`, `docs/decisions/README.md`,
`docs/evidence/AI_CONTRIBUTIONS.md` and `docs/evidence/DEVELOPMENT_LOG.md`. The frozen branches of PR #11 and PR #13
contain no ADR with those numbers.

## Verification (2026-11-30)

Run on a fetch of every branch head and every pull-request head of the repository (`refs/heads/*` and `refs/pull/*/head`):

- `git ls-tree -r --name-only <ref> -- docs/decisions` for each ref, filtered for identifiers 0013 to 0029: no ref
  contains an ADR numbered 0021, 0022 or higher than 0020. The only ADR files numbered 0013 and 0014 are the two pairs
  described above.
- `git grep -E "ADR[ -]?002[12]\b|decisions/002[12]|\b002[12]-[a-z]"` over the same refs for Markdown, JSON, Python,
  YAML, TOML and CFF files: no match. (A broader text search matches only unrelated dataset row identifiers that contain
  the digits `0021`.)

Limit: the check covers the refs that existed and were fetched on that date. Re-run the two commands before integrating;
if a conflict appears, do not renumber an old record. Report it and propose the next unused identifier.

## Rules

1. Do not rename, rewrite or force-push any experiment branch or record. The originals stay byte-identical.
2. Do not use 0021 or 0022 for any other decision.
3. Integration of the experiment ADRs is a separate task with its own review; it must add a provenance header (original
   identifier, frozen reference, blob, SHA-256 above) and update cross-references in the same change.
4. New ADRs on the product lineage start at 0023 unless the Technical Lead assigns otherwise.
5. A reservation is not an acceptance of the reserved ADR's content.
