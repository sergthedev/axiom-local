# FINAL-001 Q6: reconciliation of the PR #50 product-facing documentation

Issue #47, task Q6. PR #50 (`release/preview`, head `96847a17eac44132631f73550a469c42815e3038`, base this candidate's
`6bfe797`) was written by the Technical Lead during the pause. **This task did not push to, rebase, or overwrite that
branch.** It checked the statements against the verified implementation and prepared an additive patch
([preview-reconciliation.patch](preview-reconciliation.patch), made against that exact head) for the Technical Lead
or owner to apply or reject.

Why a patch and not a merge: merging `release/preview` into the engineering branch would delete `CLAUDE.md` and the
`.claude/skills/` files from it, which Q6 requires to stay there; editing the README on the engineering branch would
make it diverge from PR #50 and create avoidable conflicts.

## 1. Statement-by-statement check of PR #50

| Statement in PR #50 | Verified | Notes |
|---|---|---|
| Capability table (Inspect, Relate, Compare, Cluster, matrix, Guard, Passport, Insights, extensions) | yes | each row maps to implemented code with tests; the AX-01 and Studio rows correctly say "accuracy not established" and "native QA pending" |
| "No forecasting, regression, p-values, causal inference, arbitrary code execution, cloud inference or telemetry" | yes | consistent with the scope lock and the code; no such operation exists |
| Architecture diagram and "the model does not compute statistics" | yes | numbers come only from Core; `test_final_qa.py` also shows the service imports no model runtime |
| Quick start (`uv sync --locked`, `pytest`, `ruff`) | yes | all run in this task |
| Example commands (`axiom analyze`, `axiom replay`) | yes | run on the synthetic example; replay verdict `exact_match` |
| Relative links in the README and docs | yes | 0 broken in the PR #50 tree (script over all `*.md`) |
| Checkpoint `6bfe797e`: 2,355 passed, 4 skipped; Core CI macOS and Windows, Studio CI | yes | CI runs 46837989921 (macOS Core) and 46837990018 (Studio) belong to that head; I re-read the check runs |
| "Native QA, staged packaging ... remain open" | yes, still true | Q5 could not build or exercise the app (no Mac); recorded in the Q5 report |
| Model card, roadmap P0 to P9 | yes | match the repository evidence; P10 row is updated by the patch |
| `AGENTS.md`, `SECURITY.md`, `CITATION.cff` wording | consistent | no technical claim beyond the implementation; the removed skill references remain as historical provenance in `REFERENCES.md` and the log |

## 2. What the patch changes (and only this)

* README banner and verification section: replace the single-checkpoint paragraph with a table of the measured Q5 results
  (2,388 passed, 4 skipped; ruff clean; frontend 158 passed; intro hash unchanged), the commit they were measured at, the
  CI outcome at the final candidate head, and an explicit open-items list that now says the staged build was **not** produced.
* `docs/roadmap.md` P10 row and its footer link: Q5 offline QA done; staged build and native QA still open.
* No capability row, claim, license, authorship, citation or evidence text is changed.

## 3. Findings the Technical Lead may want to act on

* The README's "latest candidate native QA pending" is accurate and should stay until a Mac run exists.
* PR #50 is based on the candidate branch; after the patch is applied, its "2,355" figure is superseded by the table
  above, but it remains true for the checkpoint it names.
* The preview branch is public; removing files from the tree does not remove them from history.
