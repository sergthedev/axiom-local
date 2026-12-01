# AXEVAL tooling (`src/axeval`) — draft

Status: implemented and unit-tested on invented fixtures (Issue #35). Not run on any real item. Design decision:
[ADR 0024](../decisions/0024-independent-evaluation-tooling.md).

## Item records (`axeval.item/0.1-draft`, JSON Lines)

| Field | Required | Meaning |
|---|---|---|
| `item_id` | yes | identifier (letters, digits, `._:-`) |
| `fictional_fixture` | yes | `true` only for invented test fixtures; a file may not mix fixtures and real items |
| `request` | yes | the request text |
| `language` | yes | `tr`, `en`, `mixed` |
| `item_type` | yes | `SU`, `PX`, `AM`, `UN`, `AD`, `FU`, `CX`, `RF` (protocol section 2.3) |
| `schema_family` | yes | layout family identifier |
| `headers` | yes | the layout's column names |
| `author_id` | yes | pseudonymous author code |
| `lineage_id` | yes | paraphrase lineage identifier |
| `acceptable` | yes | non-empty list of `{"action": "PLAN", "plan": {...}}` or `{"action": "CLARIFY" or "REJECT", "reason_class": "..."}` |
| `paraphrase_of` | no | explicit link to another item |
| `slices` | no | string-to-string slice tags |

Minimal consistency checks: SU and PX need a PLAN, AM needs CLARIFY, UN needs REJECT. The loader does not judge
whether a gold set is right.

## Commands

```
python -m axeval components ITEMS.jsonl          # connected components, split feasibility
python -m axeval split ITEMS.jsonl --out A.json  # whole components to splits; refuses to write if infeasible (exit 2)
python -m axeval leakage ITEMS.jsonl A.json      # identifier-only report; exit 1 on any finding
python -m axeval agreement LABELS.jsonl          # rows {item_id, rater_id, field, label}; kappa and alpha per field
python -m axeval bounds --n 150 --k 0 --successes 135
```

## What each tool guarantees, and what it does not

| Tool | Guarantees (tested) | Does not |
|---|---|---|
| Components | items sharing an author, family, lineage or paraphrase link are in one component (checked against a brute-force graph search on random inputs) | judge whether two differently worded requests are paraphrases |
| Split | whole components only; deterministic and order-independent; infeasible plans reported with reasons, never forced | balance item types or languages within splits (reported for review) |
| Leakage | cross-split exact duplicates after Turkish-aware folding, near duplicates by edit ratio and character n-grams, identical or overlapping layouts, grouping violations; reports contain no request text or headers | detect paraphrases with little surface overlap; check lexicon or alias provenance (no lexicon exists yet) |
| Agreement | Cohen's kappa equal to scikit-learn's on random inputs; Krippendorff's alpha reproduces the published examples (0.743, 0.095) and a second, pairwise formulation; undefined values are `null` | say whether a label is correct |
| Bounds | Wilson and exact one-sided bounds equal SciPy's; the protocol's section 6 tables reproduced | correct for clustering by itself (use the cluster bootstrap or the design effect) |

Complexity: leakage checks compare every cross-split pair (quadratic). Run time on a full collection has not been
measured.

The package imports only the standard library (a test enforces it), so it shares no normalisation, vocabulary or code
with the router it will one day be used to evaluate. No command scores a system.
