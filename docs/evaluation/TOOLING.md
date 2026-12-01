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
| `slices` | no | slice tags, identifier to identifier |

Minimal consistency checks: SU and PX need a PLAN, AM needs CLARIFY, UN needs REJECT. The loader does not judge
whether a gold set is right.

## Commands

```
python -m axeval components ITEMS.jsonl          # connected components, split feasibility (identifiers: local only)
python -m axeval split ITEMS.jsonl --out A.json  # whole components to splits; writes only a feasible assignment
python -m axeval leakage ITEMS.jsonl A.json      # freeze mode; exit 1 on any finding; --diagnostic allows empty splits
python -m axeval agreement LABELS.jsonl          # rows {item_id, rater_id, field, label}; kappa and alpha per field
python -m axeval bounds --n 150 --k 0 --successes 135
```

## Input boundary (fail closed)

- JSON is read strictly: duplicate keys and `NaN`/`Infinity` are rejected.
- Identifiers (`item_id`, `author_id`, `schema_family`, `lineage_id`, `reason_class`, slice tags, `rater_id`, label
  fields) must fully match `[A-Za-z0-9][A-Za-z0-9._:-]{0,63}`: controlled pseudonymous codes, never names.
- A corpus must be non-empty, with unique ids, resolvable paraphrase links and no mixing of fixtures and real items.
- `split` accepts only the split names `development`, `validation`, `test`, finite non-negative shares summing to 1,
  each name once, and a tolerance in [0, 1]; a split with target 0 never receives items.
- `leakage` in freeze mode requires the assignment to name exactly the corpus items, with supported split names and all
  three splits non-empty; otherwise it raises instead of reporting a pass. `--diagnostic` allows empty splits and is
  never `freeze_eligible`.
- Labels are an identifier, a non-empty list of distinct identifiers (a set, encoded with its type so that a set and a
  scalar never collide), or `null` for missing.
- Every error is printed as `{"error": {"code": ..., "line": ..., "field": ...}}` with a code from a closed list
  (`axeval.errors.CODES`) and, where relevant, a schema field name. No value, request text, header or file path is
  printed, and no traceback reaches the user for invalid input.

## What each tool guarantees, and what it does not

| Tool | Guarantees (tested) | Does not |
|---|---|---|
| Components | items sharing an author, family, lineage or paraphrase link are in one component (checked against a brute-force graph search on random inputs) | judge whether two differently worded requests are paraphrases |
| Split | whole components only; deterministic and order-independent; zero-target splits stay empty; `proven_infeasible` only with a certificate (too few components, or a component larger than any split may hold) | search exhaustively: "no feasible assignment found" by the greedy heuristic is not proof that none exists; balance item types or languages |
| Leakage | cross-split exact duplicates after Turkish-aware folding, near duplicates by edit ratio and character n-grams, identical or overlapping layouts, grouping violations; reports contain no request text or headers | detect paraphrases with little surface overlap; check lexicon or alias provenance (no lexicon exists yet); make identifiers anonymous |
| Agreement | Cohen's kappa equal to scikit-learn's on random inputs; Krippendorff's alpha reproduces the published examples (0.743, 0.095) and a second, pairwise formulation; undefined values are `null` | say whether a label is correct |
| Bounds | Wilson and exact one-sided bounds equal SciPy's; the protocol's section 6 tables reproduced; a bootstrap with all outcomes equal is flagged `degenerate` | correct for clustering by itself; the exact bounds assume independent trials and `n / deff` is a planning approximation; a degenerate bootstrap is never a zero-event bound |

Per-item outputs (component lists, leakage findings) carry identifiers. They stay with the person who holds the items
(the custodian for sealed material); only aggregate counts are shared, after a disclosure check.

Complexity: leakage checks compare every cross-split pair (quadratic). Run time on a full collection has not been
measured.

The package imports only the standard library (a test enforces it), so it shares no normalisation, vocabulary or code
with the router it will one day be used to evaluate. No command scores a system.
