# Pilot proposal: recruitment, workload and conflict handling — DRAFT

Status: **proposal for owner decision (Issue #35).** Nobody has been recruited or contacted. The size (5 authors,
150 items) is the protocol's starting proposal (section 9) sized for a student budget; it is **not a quota and supports
no scientific claim**. All hours are **estimates** derived from the protocol's own estimates, to be replaced by the
times the pilot measures.

## 1. What the pilot is for

To learn, before the full collection is approved: whether the instructions and layout cards work; how long authoring,
labelling and adjudication take; how often reviewers disagree, by item type and language; how labels cluster within
authors; whether the consent and withdrawal process is practical; and whether author blocks give assignable groups. The
pilot does **not** measure any system and no system is run on it, so it **cannot** estimate how a model's errors
cluster within authors (the design effect that matters for the gates). Full-collection sizes are therefore planned by
sensitivity analysis over a range of correlations ([pre-registration](PREREGISTRATION_TEMPLATE.md) section 8).

## 2. Proposed design

| Element | Proposal |
|---|---|
| Authors | 5 (recommendation: 3 writing mainly in Turkish, 2 mainly in English or mixed); none of them the owner, the technical lead or an AI tool |
| Items | 30 per author, 150 in total |
| Layout cards | 10 schema families, **2 per author, not shared** (author blocks), so each author forms one split component |
| Reviewers | 2 independent annotators per item, blind to author and to each other |
| Adjudicator | 1, not an author or annotator of the same items |
| Expert review | 1 statistician or economist (acceptable plans and reason classes, on a sample); 1 native Turkish speaker (Turkish wording of cards and instructions) |
| Use of pilot items | development only or discarded; **never** validation, test or any held-out role (recommendation; OD-10). Recommendation: pilot authors do not author test items later, because their style will be known from development |

Item mix for 150 items following the protocol shares (rounded): SU 60, PX 15, AM 23, UN 18, AD 9, FU 12, CX 6, RF 7.

Why author blocks: two items that share an author, a layout family or a lineage must land in the same split, so
shared authors or layouts **merge** connected groups. Merging is not inevitably total: what matters is that the
connected groups that result can be placed in splits. Exclusive layouts per author are the simplest way to keep
groups small; several authors may also share layouts if their connected group as a whole is deliberately planned for
one split. When too much is shared, everything can collapse into one component and no grouped split exists (the tool
reports this as proven; see `tests/fixtures/axeval/items_entangled.jsonl`). When the greedy assignment simply does not
find a split within tolerance, the tool says so without claiming that none exists.

The 2/1/2 placement of five author blocks into a 40/20/40 split is a **feasibility exercise only**: it checks that the
tooling and the authoring plan produce assignable groups. All pilot material stays development (or is discarded); no
pilot item becomes validation or test material. Five clusters are also far too few for a reliable interval.

## 3. Workload (estimates, not measurements)

| Role | Count | Estimate per person | Basis |
|---|---|---|---|
| Author | 5 | about 2 h (30 items at about 3 min, plus 30 min onboarding) | protocol: 3 to 4 h for about 75 items per author |
| Annotator | 2 | about 2.5 h (150 items at about 1 min) plus onboarding | protocol: about 1 min per item |
| Adjudicator | 1 | 1 to 2 h, depending on the disagreement rate (unknown) | assumption: 20 to 40 % of items at about 2 min |
| Statistician or economist | 1 | about 2 h | assumption |
| Native Turkish reviewer | 1 | about 1 to 2 h | assumption |
| Owner (coordination, cards, consent records) | 1 | not estimated | |

Total participant time is roughly 20 person-hours. Cost is these hours times whatever compensation the owner decides
(OD-3); this proposal does not assume unpaid work. If the budget allows only part of the pilot, the order of priority is:
two annotators on fewer items (agreement is the main stop rule), then more authors, then expert review.

## 4. Recruitment (proposal only; no contact before permission P-1)

- Possible routes, for the owner to choose: students or analysts in the owner's network, a university group, or paid
  freelancers. Recruitment messages, if approved, use the consent text and make clear participation is voluntary.
- Eligibility: comfortable writing data-analysis requests in Turkish or English; has not used or seen AXIOM's code,
  rules or training data; agrees not to use AI tools.
- No personal data is collected beyond what the owner needs for consent, compensation and attribution, kept outside
  the repository.

## 5. Conflict handling

- Each participant declares conflicts (close collaboration with another participant, a supervision relationship, prior
  exposure to AXIOM's internals). Declared conflicts determine assignments, not exclusion by default.
- Nobody labels or adjudicates their own items or items of someone they supervise or work with closely.
- Disagreements between annotators go to the adjudicator; disagreements between the adjudicator and the owner or the
  technical lead are recorded with both views, and the item becomes AM if unresolved. Nobody overrides a label silently.
- The implementing tool and the technical lead do not author, label, adjudicate or read pilot item text that is meant to
  stay in a held-out role (pilot items are development only, so tooling may be tested on them once permission P-4 is
  given).

## 6. Outputs of the pilot (reported, whatever they show)

Authoring and labelling times; agreement per field, item type and language; disagreement categories; adjudication
outcomes, including `gold_unresolved` counts; split feasibility; clustering of labels within authors (not of model
errors); consent and withdrawal issues; revisions
proposed for the instructions, guide and quotas. A recommendation for the full collection size is then made from these
measurements, with the arithmetic of the pre-registration template.
