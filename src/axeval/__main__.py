"""Command line for the evaluation preparation tools. Every command prints JSON to stdout.

    python -m axeval components ITEMS.jsonl
    python -m axeval split ITEMS.jsonl --out ASSIGNMENT.json [--targets development=0.4,...]
    python -m axeval leakage ITEMS.jsonl ASSIGNMENT.json [--max-edit-ratio ...]
    python -m axeval agreement LABELS.jsonl
    python -m axeval bounds --n 150 [--k 0] [--successes 135]

Exit status: 0 success; 1 leakage findings; 2 infeasible split or invalid input. ``split`` never
writes an assignment for an infeasible plan. No command prints request text or headers.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from . import TOOL_VERSION
from .agreement import cohen_kappa, krippendorff_alpha_nominal, percent_agreement
from .bounds import binomial_upper_bound, items_needed_for_zero_event_bound, wilson_interval
from .items import ItemError, load_jsonl
from .leakage import Thresholds, leakage_report
from .splits import PROPOSED_TARGETS, PROPOSED_TOLERANCE, assign, components


def _print(obj: object) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def _targets(text: str | None) -> dict[str, float]:
    if not text:
        return dict(PROPOSED_TARGETS)
    out = {}
    for part in text.split(","):
        name, _, value = part.partition("=")
        out[name.strip()] = float(value)
    return out


def _labels(path: str) -> dict[str, object]:
    """Agreement per field from rows ``{"item_id", "rater_id", "field", "label"}``."""
    table: dict[str, dict[str, dict[str, object]]] = {}
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            row = json.loads(line)
            if set(row) != {"item_id", "rater_id", "field", "label"}:
                raise ItemError(f"line {number}: expected item_id, rater_id, field, label")
            cell = table.setdefault(row["field"], {}).setdefault(row["item_id"], {})
            if row["rater_id"] in cell:
                raise ItemError(f"line {number}: duplicate label for this item, rater and field")
            label = row["label"]
            if isinstance(label, list):  # a set-valued label is one nominal category
                label = "|".join(sorted(str(x) for x in label))
            cell[row["rater_id"]] = label
    report: dict[str, object] = {}
    for field_name, units in sorted(table.items()):
        raters = sorted({r for cell in units.values() for r in cell})
        entry: dict[str, object] = {
            "n_units": len(units),
            "raters": raters,
            "krippendorff_alpha_nominal": krippendorff_alpha_nominal(
                {u: list(cell.values()) for u, cell in units.items()}
            ),
        }
        complete = all(
            set(cell) == set(raters) and None not in cell.values() for cell in units.values()
        )
        if len(raters) == 2 and complete:
            a = [units[u][raters[0]] for u in sorted(units)]
            b = [units[u][raters[1]] for u in sorted(units)]
            entry["cohen_kappa"] = cohen_kappa(a, b)
            entry["percent_agreement"] = percent_agreement(a, b)
        else:
            entry["cohen_kappa"] = None
            entry["cohen_kappa_note"] = "needs exactly two raters labelling every unit"
        report[field_name] = entry
    return {"tool": TOOL_VERSION, "fields": report}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m axeval", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("components", help="connected components and split feasibility")
    p.add_argument("items")
    p.add_argument("--targets")
    p.add_argument("--tolerance", type=float, default=PROPOSED_TOLERANCE)
    p = sub.add_parser("split", help="assign whole components to splits")
    p.add_argument("items")
    p.add_argument("--out", required=True)
    p.add_argument("--targets")
    p.add_argument("--tolerance", type=float, default=PROPOSED_TOLERANCE)
    p = sub.add_parser("leakage", help="cross-split leakage report (identifiers only)")
    p.add_argument("items")
    p.add_argument("assignment")
    defaults = Thresholds()
    p.add_argument("--max-edit-ratio", type=float, default=defaults.max_edit_ratio)
    p.add_argument("--min-ngram-jaccard", type=float, default=defaults.min_ngram_jaccard)
    p.add_argument("--ngram-n", type=int, default=defaults.ngram_n)
    p.add_argument("--min-header-jaccard", type=float, default=defaults.min_header_jaccard)
    p = sub.add_parser("agreement", help="agreement per labelled field")
    p.add_argument("labels")
    p = sub.add_parser("bounds", help="interval planning arithmetic")
    p.add_argument("--n", type=int, required=True)
    p.add_argument("--k", type=int, default=0, help="observed events, for the upper bound")
    p.add_argument("--successes", type=int, help="observed successes, for the Wilson interval")
    p.add_argument("--level", type=float, default=0.95)
    args = parser.parse_args(argv)

    try:
        if args.command in ("components", "split"):
            items = load_jsonl(args.items)
            plan = assign(items, _targets(args.targets), tolerance=args.tolerance)
            summary = {"tool": TOOL_VERSION, **plan.summary()}
            if args.command == "components":
                summary["components"] = [list(c) for c in components(items)]
                _print(summary)
                return 0
            if not plan.feasible:
                summary["written"] = None
                _print(summary)
                return 2
            out = Path(args.out)
            out.write_text(
                json.dumps(dict(sorted(plan.assignment.items())), indent=2) + "\n", encoding="utf-8"
            )
            summary["written"] = out.name
            _print(summary)
            return 0
        if args.command == "leakage":
            items = load_jsonl(args.items)
            assignment = json.loads(Path(args.assignment).read_text(encoding="utf-8"))
            thresholds = Thresholds(
                max_edit_ratio=args.max_edit_ratio,
                min_ngram_jaccard=args.min_ngram_jaccard,
                ngram_n=args.ngram_n,
                min_header_jaccard=args.min_header_jaccard,
            )
            report = leakage_report(items, assignment, thresholds)
            _print(report)
            return 0 if report["passed"] else 1
        if args.command == "agreement":
            _print(_labels(args.labels))
            return 0
        out: dict[str, object] = {
            "tool": TOOL_VERSION,
            "n": args.n,
            "level": args.level,
            "events": args.k,
            "one_sided_upper_bound": binomial_upper_bound(args.k, args.n, args.level),
        }
        if args.successes is not None:
            out["successes"] = args.successes
            out["wilson_interval"] = wilson_interval(args.successes, args.n, args.level)
        out["items_for_zero_event_bound_1pct"] = items_needed_for_zero_event_bound(0.01, args.level)
        _print(out)
        return 0
    except (ItemError, ValueError, OSError, json.JSONDecodeError) as exc:
        _print({"tool": TOOL_VERSION, "error": str(exc)})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
