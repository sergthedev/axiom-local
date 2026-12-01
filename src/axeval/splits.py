"""Grouped split assignment: connected components over author, schema family and lineage.

The protocol requires that no author, no schema family and no paraphrase lineage appears in more
than one split. Grouping by the tuple (author, family, lineage) is **not** enough: two items that
share only an author, or only a family, would still be separable. The unit of assignment is
therefore a connected component of the graph whose nodes are items and whose edges join any two
items that share an author, a schema family, a lineage, or an explicit ``paraphrase_of`` link.

Whole components are assigned to splits; the tool never cuts a component to meet a share. The
assignment is a deterministic greedy heuristic: when it does not find an assignment within the
tolerance, that is reported with reasons, and it is called *proven* infeasible only when a simple
certificate shows that no assignment can exist. Shared authors or layouts merge groups; they do
not necessarily merge everything into one component, and connected groups can be deliberately
planned so that each lands in one split (``docs/evaluation/PILOT_PROPOSAL.md``).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from .errors import InputError
from .items import Item, check_collection

SPLITS = ("development", "validation", "test")
# DATA_EVAL_PROTOCOL_DRAFT.md section 3, item 6: about 40 / 20 / 40 % of clusters. Proposal only.
PROPOSED_TARGETS: Mapping[str, float] = {"development": 0.4, "validation": 0.2, "test": 0.4}
# Proposal: largest tolerated absolute gap between achieved and target item share. Owner decision.
PROPOSED_TOLERANCE = 0.10


class _DisjointSet:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            # Deterministic: the lexicographically smaller root wins.
            if rb < ra:
                ra, rb = rb, ra
            self.parent[rb] = ra


def components(items: Iterable[Item]) -> list[tuple[str, ...]]:
    """Connected components of items linked by author, family, lineage or ``paraphrase_of``.

    Returned sorted by descending size, then by smallest item id; item ids sorted within each.
    """
    ds = _DisjointSet()
    ids = []
    for item in items:
        node = f"item:{item.item_id}"
        ids.append(item.item_id)
        ds.find(node)
        ds.union(node, f"author:{item.author_id}")
        ds.union(node, f"family:{item.schema_family}")
        ds.union(node, f"lineage:{item.lineage_id}")
        if item.paraphrase_of is not None:
            ds.union(node, f"item:{item.paraphrase_of}")
    groups: dict[str, list[str]] = {}
    for item_id in ids:
        groups.setdefault(ds.find(f"item:{item_id}"), []).append(item_id)
    comps = [tuple(sorted(g)) for g in groups.values()]
    comps.sort(key=lambda c: (-len(c), c[0]))
    return comps


@dataclass(frozen=True)
class SplitPlan:
    """Result of :func:`assign`.

    ``found_feasible`` is true when the greedy heuristic found an assignment within tolerance.
    ``proven_infeasible`` is true only when a simple certificate shows that **no** assignment can
    meet the targets (fewer components than positive-target splits, or a component larger than any
    split may hold). When neither holds, the heuristic failed but a feasible assignment may exist.
    """

    found_feasible: bool
    proven_infeasible: bool
    assignment: Mapping[str, str]
    reasons: tuple[str, ...]
    targets: Mapping[str, float]
    achieved: Mapping[str, float]
    n_items: int
    component_sizes: tuple[int, ...]
    split_components: Mapping[str, int] = field(default_factory=dict)

    def summary(self) -> dict[str, object]:
        """A JSON-ready summary with counts only (no request text, no identifiers)."""
        return {
            "feasible_assignment_found": self.found_feasible,
            "proven_infeasible": self.proven_infeasible,
            "search": (
                "deterministic greedy heuristic; 'not found' is not a proof that no assignment "
                "exists unless proven_infeasible is true"
            ),
            "reasons": list(self.reasons),
            "n_items": self.n_items,
            "n_components": len(self.component_sizes),
            "largest_component": max(self.component_sizes, default=0),
            "component_sizes": list(self.component_sizes),
            "targets": dict(self.targets),
            "achieved": {k: round(v, 6) for k, v in self.achieved.items()},
            "components_per_split": dict(self.split_components),
        }


def validate_targets(targets: Mapping[str, float], tolerance: float) -> dict[str, float]:
    """Supported split names only, finite non-negative shares summing to 1, tolerance in [0, 1]."""
    if (
        not isinstance(targets, Mapping)
        or not targets
        or any(name not in SPLITS for name in targets)
        or any(
            isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v) or v < 0
            for v in targets.values()
        )
        or not any(v > 0 for v in targets.values())
        or abs(math.fsum(targets.values()) - 1.0) > 1e-9
    ):
        raise InputError("invalid_targets")
    if (
        isinstance(tolerance, bool)
        or not isinstance(tolerance, int | float)
        or not math.isfinite(tolerance)
        or not 0.0 <= tolerance <= 1.0
    ):
        raise InputError("invalid_tolerance")
    # Canonical order, so the result does not depend on the order the caller listed the splits in.
    return {name: float(targets[name]) for name in SPLITS if name in targets}


def assign(
    items: Sequence[Item],
    targets: Mapping[str, float] = PROPOSED_TARGETS,
    *,
    tolerance: float = PROPOSED_TOLERANCE,
) -> SplitPlan:
    """Assign whole components to splits greedily and report what was found.

    Deterministic, no randomness: components are taken largest first (ties by smallest item id)
    and each goes to the **positive-target** split with the largest remaining item deficit (ties
    in ``SPLITS`` order). A split with target 0 never receives items. The plan is not feasible
    when a positive-target split stays empty or an achieved share misses its target by more than
    ``tolerance``.
    """
    targets = validate_targets(targets, tolerance)
    items = check_collection(items)
    comps = components(items)
    n = sum(len(c) for c in comps)
    active = [s for s in targets if targets[s] > 0]
    counts = dict.fromkeys(targets, 0)
    per_split = dict.fromkeys(targets, 0)
    assignment: dict[str, str] = {}
    for comp in comps:
        split = max(active, key=lambda s: (targets[s] * n - counts[s], -active.index(s)))
        counts[split] += len(comp)
        per_split[split] += 1
        for item_id in comp:
            assignment[item_id] = split
    achieved = {s: counts[s] / n for s in targets}
    proofs = []
    if len(comps) < len(active):
        proofs.append(
            f"only {len(comps)} component(s) for {len(active)} splits with a positive target"
        )
    if len(comps[0]) / n > max(targets.values()) + tolerance + 1e-12:
        proofs.append(
            f"largest component holds {len(comps[0])} of {n} items, more than any split may hold"
        )
    reasons = list(proofs)
    for s in active:
        if counts[s] == 0:
            reasons.append(f"split {s!r} is empty")
    for s in targets:
        if abs(achieved[s] - targets[s]) > tolerance + 1e-12:
            reasons.append(
                f"split {s!r} share {achieved[s]:.3f} misses target {targets[s]:.3f} "
                f"by more than {tolerance:.3f}"
            )
    return SplitPlan(
        found_feasible=not reasons,
        proven_infeasible=bool(proofs),
        assignment=assignment,
        reasons=tuple(reasons),
        targets=dict(targets),
        achieved=achieved,
        n_items=n,
        component_sizes=tuple(len(c) for c in comps),
        split_components=per_split,
    )


def straddling_groups(
    items: Iterable[Item], assignment: Mapping[str, str]
) -> list[dict[str, object]]:
    """Every author, family, lineage or paraphrase link that appears in more than one split.

    Also reports items without an assignment. An empty list means the grouping constraint holds.
    Findings carry identifiers and split names only.
    """
    findings: list[dict[str, object]] = []
    seen: dict[tuple[str, str], set[str]] = {}
    items = list(items)
    for item in items:
        split = assignment.get(item.item_id)
        if split is None:
            findings.append({"check": "unassigned_item", "item_id": item.item_id})
            continue
        for kind, key in (
            ("author", item.author_id),
            ("schema_family", item.schema_family),
            ("lineage", item.lineage_id),
        ):
            seen.setdefault((kind, key), set()).add(split)
    for (kind, key), splits in sorted(seen.items()):
        if len(splits) > 1:
            findings.append(
                {"check": f"{kind}_in_several_splits", kind: key, "splits": sorted(splits)}
            )
    for item in items:
        if item.paraphrase_of is None:
            continue
        a, b = assignment.get(item.item_id), assignment.get(item.paraphrase_of)
        if a is not None and b is not None and a != b:
            findings.append(
                {
                    "check": "paraphrase_link_across_splits",
                    "item_id": item.item_id,
                    "paraphrase_of": item.paraphrase_of,
                    "splits": sorted({a, b}),
                }
            )
    return findings
