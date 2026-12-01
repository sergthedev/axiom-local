# Owner decision sheet — independent evaluation (DRAFT)

Status: open decisions (Issue #35). Nothing here is decided. ADR 0020 and the T1 governance record (D-7) leave all of
these to the owner; the technical lead approves the pre-registration. Each recommendation is a proposal.

## 1. Decisions needed before any collection

| ID | Decision | Options | Recommendation | Blocks |
|---|---|---|---|---|
| OD-1 | Number of pilot authors and items | 5 / 150 (proposal), fewer, more | 5 authors, 150 items, as a pilot only | P-1, P-3 |
| OD-2 | Number of authors and items for the full collection | protocol proposal about 20 authors, at least 600 SU+PX and 300 AM+UN+AD+CX items | decide after the pilot from measured agreement and design effect | full collection |
| OD-3 | Compensation | payment, voucher, attribution only, none (stated explicitly) | decide and state it in the consent text; no unpaid work assumed | P-1 |
| OD-4 | Licence of authored items | CC BY 4.0 (protocol proposal) for development; test unpublished until spent | as proposed | P-2 |
| OD-5 | Training use of development items | yes / no | decide now; it changes the consent text | P-2 |
| OD-6 | Severity tiers for G-F | A: every wrong plan is S1; B: blind S1/S2 grading | B, with the rubric fixed before collection ([pre-registration](PREREGISTRATION_TEMPLATE.md) section 6) | pre-registration |
| OD-7 | Custodian and storage of the sealed test | owner, or a named independent person; storage medium | a person who is not an author, annotator or developer; offline encrypted storage outside any folder shared with AI tools | P-5 |
| OD-8 | Thresholds and floors for G-C to G-G, coverage floor, maximum severe rate `U`, kappa floor | protocol proposals | fix all before collection; do not adjust after | pre-registration |
| OD-9 | Whether the owner may author or label items | yes / no | no for validation and test items (the owner has seen the system and its templates) | P-3 |
| OD-10 | Use of pilot items, and whether pilot authors may author test items | development only / discard; yes / no | development only; pilot authors do not author test items | P-3 |
| OD-11 | Withdrawal after freeze | remove from future releases only / other | as in the consent draft section 6 | P-2 |
| OD-12 | Legal review of the consent text and data handling | yes / no | the owner's call; this package makes no legal assessment | P-1 |
| OD-13 | Named adjudicator and expert reviewers (protocol D-6) | names or roles | named before annotation | P-4 |
| OD-14 | Recruitment route | network, university group, freelancers | owner's choice within the consent text | P-1 |

## 2. Separate permissions for later stages (none is granted by this package)

Each needs its own explicit authorization on GitHub, in this order:

| ID | Permission | Depends on |
|---|---|---|
| P-1 | Contact and recruit people for the pilot | OD-1, OD-3, OD-12, OD-14; approved consent text |
| P-2 | Collect consent | approved consent text (TR reviewed by a native speaker), OD-4, OD-5, OD-11 |
| P-3 | Pilot authoring (human-written items only) | P-2, OD-9, OD-10 |
| P-4 | Annotation and adjudication of pilot items | P-3, OD-13 |
| P-5 | Full collection, split assignment, freeze and sealing | pilot report, OD-2, OD-7, OD-8, a committed pre-registration |
| P-6 | Implement the scoring harness (outcome matching, metrics, slices), tested on invented fixtures only | technical lead approval; independent of any system run |
| P-7 | Run any system (S0 to S5) on validation or test items | P-5, P-6, a frozen pre-registration, compute authorization (D-10) |

Model-generated items for validation or test splits are excluded at every stage (ADR 0020).
