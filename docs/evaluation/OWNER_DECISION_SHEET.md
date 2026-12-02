# Owner decision sheet — independent evaluation (DRAFT)

Status: open decisions (Issue #35), except OD-6, which the owner decided on 2026-12-01. ADR 0020 and the T1
governance record (D-7) leave these to the owner; the technical lead approves each registration. Each recommendation is
a proposal. A decision recorded here is not a permission: the permissions in section 2 are separate.

## 1. Decisions

| ID | Decision | Options | Recommendation | Status | Needed before |
|---|---|---|---|---|---|
| OD-1 | Number of pilot authors and items | 5 / 150 (proposal), fewer, more | 5 authors, 150 items, as a pilot only | open | P-1 |
| OD-2 | Number of authors and items for the full collection | protocol proposal about 20 authors, at least 600 SU+PX and 300 AM+UN+AD+CX items | decide after the pilot, with sensitivity planning (pre-registration section 8) | open | P-5 |
| OD-3 | Compensation | payment, voucher, attribution only, none (stated explicitly) | decide and state it in the consent text; no unpaid work assumed | open | P-1 |
| OD-4 | Licence of authored items | CC BY 4.0 (protocol proposal) for development; test unpublished until spent | as proposed | open | P-2 |
| OD-5 | Training use of development items | yes / no | decide now; it changes the consent text | open | P-2 |
| OD-6 | Severity tiers for G-C and G-F | A: every wrong plan is S1; B: blind S1/S2 grading | B | **decided: option B**, 2026-12-01, [PR #44 comment 7323449978](https://github.com/sergthedev/axiom-local/pull/44#issuecomment-7323449978): every wrong plan counts against G-C; zero observed S1 mandatory; a pre-registered cluster-aware bound and an owner-approved maximum rate are still required; rubric in the [annotation guide](ANNOTATION_AND_ADJUDICATION_GUIDE.md) section 3 | rubric frozen before P-3 |
| OD-7 | Custodian and storage of the sealed test | owner, or a named independent person; storage medium | a person who is not an author, annotator or developer; offline encrypted storage outside any folder shared with AI tools | open | P-5 (before any held-out material exists) |
| OD-8a | Pilot agreement floor and pilot stop rules | protocol proposal: kappa 0.6 on the action class | fix in the pilot registration; do not adjust after | open | P-3 |
| OD-8b | Gate thresholds and floors (G-C to G-G), coverage floor, maximum severe rate `U`, minimum independent clusters | protocol proposals | fix in the full pre-registration; do not adjust after | open | P-5 |
| OD-9 | Whether the owner may author or label items | yes / no | no for validation and test items (the owner has seen the system and its templates) | open | P-3 |
| OD-10 | Use of pilot items, and whether pilot authors may author test items | development only / discard; yes / no | development only or discarded, never held-out; pilot authors do not author test items | open | P-3 |
| OD-11 | Withdrawal after freeze | remove from future releases only / other | as in the consent draft section 6 | open | P-2 |
| OD-12 | Legal review of the consent text and data handling | yes / no | the owner's call; this package makes no legal assessment | open | P-1 |
| OD-13 | Named adjudicator and expert reviewers (protocol D-6) | names or roles | named before annotation | open | P-4 |
| OD-14 | Recruitment route | network, university group, freelancers | owner's choice within the consent text | open | P-1 |

## 2. Separate permissions for later stages (none is granted by this package)

Each needs its own explicit authorization on GitHub, in this order. "Pilot registration" is a short committed record of
the pilot's procedures, agreement floor (OD-8a), stop rules and the frozen severity rubric; it is not the full
pre-registration, and the pilot produces no held-out material.

| ID | Permission | Depends on |
|---|---|---|
| P-1 | Contact and recruit people for the pilot | OD-1, OD-3, OD-12, OD-14; approved consent text |
| P-2 | Collect consent | approved consent text (TR reviewed by a native speaker), OD-4, OD-5, OD-11 |
| P-3 | Pilot authoring (human-written items only) | P-2, OD-6 rubric frozen, OD-8a, OD-9, OD-10, a committed pilot registration |
| P-4 | Annotation and adjudication of pilot items | P-3, OD-13 |
| P-5 | Full collection, split assignment, freeze and sealing | pilot report, OD-2, OD-7 (custody in place before any held-out material exists), OD-8b, a committed full pre-registration |
| P-6 | Implement the scoring harness (outcome matching, metrics, slices), tested on invented fixtures only | technical lead approval; independent of any system run |
| P-7 | Run any system (S0 to S5) on validation or test items, by the custodian on the custodian's machine with a frozen harness | P-5, P-6, a completed pre-registration, compute authorization (D-10) |

Model-generated items for validation or test splits are excluded at every stage (ADR 0020). The owner's approval of
OD-6 is not approval to recruit, collect consent or data, author real items, score a model, access validation,
held-out or sealed sets, load models, run inference, train, benchmark, download, install, merge, integrate or start T7.
