"""Cross-split leakage checks (DATA_EVAL_PROTOCOL_DRAFT.md section 3, item 4).

Checks across splits (pairs within one split are not leakage and are not compared):

1. grouping: an author, schema family, lineage or paraphrase link in more than one split;
2. exact duplicate requests after folding (case, diacritics, punctuation, spacing);
3. near duplicates: normalised Levenshtein ratio at most ``max_edit_ratio``, or character n-gram
   Jaccard at least ``min_ngram_jaccard``;
4. layouts, compared once per (split, family, header set): identical schema fingerprints, or
   header-set Jaccard at least ``min_header_jaccard``.

Thresholds must be fixed (and recorded in the pre-registration) **before** the checks are run on
real items; the defaults below are proposals, not calibrated values. Any finding rejects the split.

Reports carry identifiers, split names, check names and similarity values only, never request
text or headers. Identifiers are not proof of anonymity: a per-item report about a sealed split
stays with the custodian, and only aggregate counts are shared, after a disclosure review.
Invalid input (empty corpus, an assignment that does not name exactly the items, an unsupported
split name, an empty split in freeze mode) raises an error instead of producing a pass.
Passing these checks does not prove independence: a paraphrase that changes most words is not
detected by surface similarity, and shared cultural priors of authors are not measurable here.
The checks run in time quadratic in the number of items, which is acceptable for a pilot and for
the proposed full collection of about 1,500 items but should be measured before relying on it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from . import TOOL_VERSION
from .errors import InputError
from .items import Item, check_collection
from .jsonio import is_identifier
from .normalize import (
    char_ngrams,
    edit_ratio_at_most,
    header_set,
    jaccard,
    norm_fold,
    schema_fingerprint,
)
from .splits import SPLITS, straddling_groups


@dataclass(frozen=True)
class Thresholds:
    """Proposed thresholds (draft). Fix them in the pre-registration before looking at items."""

    max_edit_ratio: float = 0.20
    min_ngram_jaccard: float = 0.60
    ngram_n: int = 3
    min_header_jaccard: float = 0.80

    def __post_init__(self) -> None:
        for name in ("max_edit_ratio", "min_ngram_jaccard", "min_header_jaccard"):
            value = getattr(self, name)
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be within [0, 1]")
        if self.ngram_n < 1:
            raise ValueError("ngram_n must be positive")


def validate_assignment(
    items: Sequence[Item], assignment: Any, *, require_all_splits: bool = True
) -> dict[str, str]:
    """Fail closed: the assignment must name exactly the items, with supported split names.

    Raises :class:`InputError` with a closed code; no identifier or value is echoed.
    """
    check_collection(items)
    if not isinstance(assignment, Mapping) or not all(
        is_identifier(k) and isinstance(v, str) for k, v in assignment.items()
    ):
        raise InputError("invalid_assignment")
    if set(assignment) != {i.item_id for i in items}:
        raise InputError("assignment_ids_mismatch")
    if any(v not in SPLITS for v in assignment.values()):
        raise InputError("unknown_split")
    if require_all_splits and set(assignment.values()) != set(SPLITS):
        raise InputError("split_empty")
    return dict(assignment)


def leakage_report(
    items: Sequence[Item],
    assignment: Mapping[str, str],
    thresholds: Thresholds = Thresholds(),
    *,
    mode: str = "freeze",
) -> dict[str, object]:
    """Run every check and return a JSON-ready report.

    ``mode="freeze"`` (default) requires every item assigned to one of the three splits and all
    three splits non-empty; invalid input raises :class:`InputError` instead of reporting a pass.
    ``mode="diagnostic"`` allows empty splits for exploratory checks; its report is never
    ``freeze_eligible``. ``passed`` is true only with no finding.
    """
    if mode not in ("freeze", "diagnostic"):
        raise ValueError("mode must be 'freeze' or 'diagnostic'")
    items = list(items)
    assignment = validate_assignment(items, assignment, require_all_splits=mode == "freeze")
    findings: list[dict[str, object]] = list(straddling_groups(items, assignment))
    assigned = items
    folded = {i.item_id: norm_fold(i.request) for i in assigned}
    grams = {i.item_id: char_ngrams(i.request, thresholds.ngram_n) for i in assigned}
    headers = {i.item_id: header_set(i.headers) for i in assigned}
    prints = {i.item_id: schema_fingerprint(i.headers) for i in assigned}
    pairs = 0
    for x in range(len(assigned)):
        a = assigned[x]
        for y in range(x + 1, len(assigned)):
            b = assigned[y]
            sa, sb = assignment[a.item_id], assignment[b.item_id]
            if sa == sb:
                continue
            pairs += 1
            ids = sorted((a.item_id, b.item_id))
            splits = sorted({sa, sb})
            if folded[a.item_id] == folded[b.item_id]:
                findings.append(
                    {"check": "exact_duplicate_request", "items": ids, "splits": splits}
                )
            else:
                ratio = edit_ratio_at_most(
                    folded[a.item_id], folded[b.item_id], thresholds.max_edit_ratio
                )
                if ratio is not None:
                    findings.append(
                        {
                            "check": "near_duplicate_edit",
                            "items": ids,
                            "splits": splits,
                            "edit_ratio": round(ratio, 6),
                        }
                    )
                sim = jaccard(grams[a.item_id], grams[b.item_id])
                if sim >= thresholds.min_ngram_jaccard:
                    findings.append(
                        {
                            "check": "near_duplicate_ngram",
                            "items": ids,
                            "splits": splits,
                            "ngram_jaccard": round(sim, 6),
                        }
                    )
    # Layout checks run once per (split, family, layout) rather than per item pair.
    layouts: dict[tuple[str, str, str], frozenset[str]] = {}
    for i in assigned:
        layouts.setdefault(
            (assignment[i.item_id], i.schema_family, prints[i.item_id]), headers[i.item_id]
        )
    keys = sorted(layouts)
    for x in range(len(keys)):
        for y in range(x + 1, len(keys)):
            (sa, fa, pa), (sb, fb, pb) = keys[x], keys[y]
            if sa == sb:
                continue
            base = {"schema_families": sorted({fa, fb}), "splits": sorted({sa, sb})}
            if pa == pb:
                findings.append({"check": "identical_schema_fingerprint", **base})
                continue
            hj = jaccard(layouts[keys[x]], layouts[keys[y]])
            if hj >= thresholds.min_header_jaccard:
                findings.append(
                    {"check": "header_set_overlap", **base, "header_jaccard": round(hj, 6)}
                )
    by_check: dict[str, int] = {}
    for f in findings:
        by_check[str(f["check"])] = by_check.get(str(f["check"]), 0) + 1
    return {
        "tool": TOOL_VERSION,
        "mode": mode,
        "passed": not findings,
        "freeze_eligible": mode == "freeze" and not findings,
        "thresholds": asdict(thresholds),
        "n_items": len(items),
        "n_cross_split_pairs": pairs,
        "findings_by_check": dict(sorted(by_check.items())),
        "findings": findings,
        "contains_request_text": False,
    }
