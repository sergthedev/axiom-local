# INT-001C-0 T6 report: independent evaluation preparation (Issue #35)

Recorded 2026-12-01. Authorization: Technical Lead start clearance on Issue #35 (comment 7292661221). Base: the exact
T1 head `3379e322fbe9935b6481c5d0b7b53c4eb3f3238b` (PR #37), verified against the remote before branching on a clean
tree. Draft PR targets the T1 branch `claude/project-thread-zvzbiz`. Independent of T2 to T5 (no merge, rebase or
cherry-pick from PR #38, #39, #41 or #43).

## What was done

| Deliverable | Where | Status |
|---|---|---|
| Draft consent text, English and Turkish | `docs/evaluation/CONSENT_DRAFT_EN.md`, `CONSENT_DRAFT_TR.md` | proposed; owner blanks open; Turkish needs native review |
| Author instructions | `docs/evaluation/AUTHOR_INSTRUCTIONS.md` | proposed |
| Annotation, severity rubric and adjudication guide; conflicts of interest | `docs/evaluation/ANNOTATION_AND_ADJUDICATION_GUIDE.md` | proposed |
| Dataset card with provenance, licence and consent-record fields | `docs/evaluation/DATASET_CARD_TEMPLATE.md` | template |
| Sealed custody protocol | `docs/evaluation/SEALED_CUSTODY_PROTOCOL.md` | proposed; **no custody exists** |
| Pre-registration template (denominators, slices, anti-gaming, gate reconciliation, Insights kept separate) | `docs/evaluation/PREREGISTRATION_TEMPLATE.md` | template |
| Pilot recruitment and workload proposal (5 authors, 150 items: a proposal, not a quota) | `docs/evaluation/PILOT_PROPOSAL.md` | proposed |
| Owner decision sheet and separate later permissions P-1 to P-7 | `docs/evaluation/OWNER_DECISION_SHEET.md` | open |
| Tooling: item schema, connected-component splits, leakage, agreement, bounds, CLI | `src/axeval/`, ADR 0024, `docs/evaluation/TOOLING.md` | implemented, tested on invented fixtures |
| Tests and fixtures | `tests/test_axeval.py`, `tests/fixtures/axeval/` | implemented |

## Findings worth the reviewer's attention

1. **The protocol's G-C and G-F gates conflict as written.** S1 is defined as any plan preview outside the acceptable
   set, so "zero S1" implies 100 % observed accepted-plan precision and the 95 % gate never binds. Two options are set
   out for the owner (pre-registration section 6, OD-6); the proposal is blind two-tier severity grading.
2. **Disjointness by author and family and lineage usually collapses to one component** unless authoring is planned in
   author blocks with exclusive layouts. The tool reports this as infeasible (fixture `items_entangled.jsonl`); the pilot
   proposal plans blocks.
3. **Zero observed severe events is a bound, not zero risk:** 150 items bound the rate at 1.98 %, 600 at 0.50 %; with a
   design effect of 2.8, 600 items behave like 214 (about 1.39 %). Formula results, not measurements.
4. **A Wilson lower bound of 95 %** needs at least 73 plans with none wrong; a precision gate on the lower bound is far
   stricter than one on the point estimate, so the floor must be fixed explicitly.
5. **Custody cannot be enforced by hashes**, and on the development computer any folder granted to an AI tool would
   expose sealed files; the custody draft excludes such folders and AI tools from test text.

## Verification

- `tests/test_axeval.py`: 32 tests. Oracles: scikit-learn `cohen_kappa_score` (REF-086); SciPy `binomtest` Wilson and
  exact intervals (REF-087); Krippendorff's published examples, nominal alpha 0.743 and binary alpha 0.095 (REF-085),
  plus a second, pairwise formulation of alpha; a brute-force graph search for components; a full Levenshtein for the
  banded edit distance; the arithmetic tables of `DATA_EVAL_PROTOCOL_DRAFT.md` section 6. Property-style checks on
  seeded random inputs: splits never straddle a group and do not depend on input order; agreement is invariant to
  label renaming and order; leakage reports never contain request text or headers.
- Independence: a test parses every `src/axeval` module and fails on any non-standard-library import.
- Local runs and CI: recorded on the pull request and on Issue #35 with the exact head (a file in the commit cannot
  carry its own commit SHA).

## Not done (by design or restriction)

No recruitment or contact, consent, item authoring, generation or acquisition, annotation, scoring, model load,
generation, inference or training, benchmark or timing run, download, installation beyond `uv sync --locked`, or
access to the AXBENCH validation or sealed test, the TR04 held-out set or any other held-out file. No change to
`src/axiom`, `src/axiom_router`, `src/axiom_studio`, `studio/`, the intro asset, the TR04 model, adapter or runtime, or
the frozen experiment branches. `pyproject.toml` gains `src/axeval` in the wheel package list only; `uv.lock` is
unchanged (`uv lock --check` passes). The engine identity `code.package_files_sha256` hashes only the `axiom`
package, so the new package does not change it. T7 was not started.

## Limitations

- All documents are drafts written by the implementing AI tool; none has had owner, technical-lead, legal or
  native-speaker review. The Turkish texts are flagged for native review.
- Thresholds for leakage and every gate are proposals; nothing has been calibrated on real items.
- Hour estimates in the pilot proposal derive from the protocol's own estimates and assumptions; they are not measured.
- The tools are tested on invented fixtures only; behaviour on a real corpus, including run time of the quadratic
  leakage checks, is unmeasured.
- Krippendorff's paper was read through an automated PDF text extraction; its equations were garbled, and the
  definitions were reconstructed from its worked numbers, which the implementation reproduces exactly.
- The wheel package-list change was not checked by building a wheel (that would install the build backend).
