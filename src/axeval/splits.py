"""Grouped split assignment: connected components over author, schema family and lineage.

The protocol requires that no author, no schema family and no paraphrase lineage appears in more
than one split. Grouping by the tuple (author, family, lineage) is **not** enough: two items that
share only an author, or only a family, would still be separable. The unit of assignment is
therefore a connected component of the graph whose nodes are items and whose edges join any two
items that share an author, a schema family, a lineage, or an explicit ``paraphrase_of`` link.

Whole components are assigned to splits. When the components cannot approximate the target
shares (for example one component holds most of the items, or there are fewer components than
splits) the result is reported as **infeasible** with reasons; the tool never cuts a component to
meet a share. Infeasibility is a design finding: it usually means authors wrote across too many
families, and authoring must be planned in disjoint blocks (``docs/evaluation/PILOT_PROPOSAL.md``).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from .items import Item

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
    feasible: bool
    assignment: Mapping[str, str]
    reasons: tuple[str, ...]
    targets: Mapping[str, float]
    achieved: Mapping[str, float]
    n_items: int
    component_sizes: tuple[int, ...]
    split_components: Mapping[str, int] = field(default_factory=dict)

    def summary(self) -> dict[str, object]:
        """A JSON-ready summary with counts only (no request text)."""
        return {
            "feasible": self.feasible,
            "reasons": list(self.reasons),
            "n_items": self.n_items,
            "n_components": len(self.component_sizes),
            "largest_component": max(self.component_sizes, default=0),
            "component_sizes": list(self.component_sizes),
            "targets": dict(self.targets),
            "achieved": {k: round(v, 6) for k, v in self.achieved.items()},
            "components_per_split": dict(self.split_components),
        }


def assign(
    items: Sequence[Item],
    targets: Mapping[str, float] = PROPOSED_TARGETS,
    *,
    tolerance: float = PROPOSED_TOLERANCE,
) -> SplitPlan:
    """Assign whole components to splits greedily and report feasibility.

    Deterministic, no randomness: components are taken largest first (ties by smallest item id)
    and each goes to the split with the largest remaining item deficit (ties in ``targets``
    order). The plan is infeasible when a split with a positive target stays empty, or when an
    achieved share differs from its target by more than ``tolerance``.
    """
    if not targets or any(v < 0 for v in targets.values()):
        raise ValueError("targets must be non-negative shares")
    total = sum(targets.values())
    if abs(total - 1.0) > 1e-9:
        raise ValueError(f"target shares must sum to 1 (got {total})")
    comps = components(items)
    n = sum(len(c) for c in comps)
    counts = dict.fromkeys(targets, 0)
    per_split = dict.fromkeys(targets, 0)
    assignment: dict[str, str] = {}
    for comp in comps:
        split = max(targets, key=lambda s: (targets[s] * n - counts[s], -list(targets).index(s)))
        counts[split] += len(comp)
        per_split[split] += 1
        for item_id in comp:
            assignment[item_id] = split
    achieved = {s: (counts[s] / n if n else 0.0) for s in targets}
    reasons = []
    active = [s for s in targets if targets[s] > 0]
    if len(comps) < len(active):
        reasons.append(
            f"only {len(comps)} component(s) for {len(active)} splits with a positive target"
        )
    for s in active:
        if counts[s] == 0:
            reasons.append(f"split {s!r} is empty")
    for s in targets:
        gap = abs(achieved[s] - targets[s])
        if gap > tolerance + 1e-12:
            reasons.append(
                f"split {s!r} share {achieved[s]:.3f} misses target {targets[s]:.3f} "
                f"by more than {tolerance:.3f}"
            )
    if comps and n and len(comps[0]) / n > max(targets.values()) + tolerance:
        reasons.append(
            f"largest component holds {len(comps[0])} of {n} items, more than any split may hold"
        )
    return SplitPlan(
        feasible=not reasons,
        assignment=assignment,
        reasons=tuple(dict.fromkeys(reasons)),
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
