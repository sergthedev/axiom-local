"""Command line for the evaluation preparation tools. Every command prints JSON to stdout.

    python -m axeval components ITEMS.jsonl
    python -m axeval split ITEMS.jsonl --out ASSIGNMENT.json [--targets development=0.4,...]
    python -m axeval leakage ITEMS.jsonl ASSIGNMENT.json [--diagnostic] [--max-edit-ratio ...]
    python -m axeval agreement LABELS.jsonl
    python -m axeval bounds --n 150 [--k 0] [--successes 135]

Exit status: 0 success; 1 leakage findings; 2 no feasible split found, or invalid input. ``split``
never writes an assignment it did not find feasible. No command prints request text, headers or
file paths; an error is printed as ``{"error": {"code": ..., "line": ...}}`` with a closed code.
Per-item output (component lists, leakage findings) carries identifiers: it stays with the
person who holds the items, and only aggregate counts are shared after a disclosure review.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from . import TOOL_VERSION
from .agreement import cohen_kappa, krippendorff_alpha_nominal, percent_agreement
from .bounds import binomial_upper_bound, items_needed_for_zero_event_bound, wilson_interval
from .errors import InputError
from .items import load_jsonl
from .jsonio import is_identifier, loads, read_lines, read_text
from .leakage import Thresholds, leakage_report
from .splits import PROPOSED_TARGETS, PROPOSED_TOLERANCE, SPLITS, assign, components


class _Parser(argparse.ArgumentParser):
    """Usage errors become a coded JSON error instead of echoing the offending argument."""

    def error(self, message: str) -> None:
        del message  # it may contain user-supplied values
        _print({"tool": TOOL_VERSION, "error": {"code": "usage", "line": None}})
        raise SystemExit(2)


def _print(obj: object) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def _targets(text: str | None) -> dict[str, float]:
    if not text:
        return dict(PROPOSED_TARGETS)
    out: dict[str, float] = {}
    for part in text.split(","):
        name, sep, value = part.partition("=")
        name = name.strip()
        if not sep or name not in SPLITS or name in out:
            raise InputError("invalid_targets")
        try:
            share = float(value)
        except ValueError:
            raise InputError("invalid_targets") from None
        if not math.isfinite(share):
            raise InputError("invalid_targets")
        out[name] = share
    return out


def _label_key(label: Any) -> tuple[str, Any] | None:
    """Typed, collision-free nominal encoding: a scalar, a set, or missing (``None``)."""
    if label is None:
        return None
    if is_identifier(label):
        return ("value", label)
    if (
        isinstance(label, list)
        and label
        and all(is_identifier(x) for x in label)
        and len(set(label)) == len(label)
    ):
        return ("set", tuple(sorted(label)))
    raise InputError("invalid_label_row")


def _labels(path: str) -> dict[str, object]:
    """Agreement per field from rows ``{"item_id", "rater_id", "field", "label"}``.

    Identifiers must be controlled pseudonymous identifiers; a label is an identifier, a non-empty
    list of distinct identifiers (a set, compared as a whole), or ``null`` (missing).
    """
    table: dict[str, dict[str, dict[str, Any]]] = {}
    for number, row in read_lines(path):
        if (
            not isinstance(row, dict)
            or set(row) != {"item_id", "rater_id", "field", "label"}
            or not all(is_identifier(row[k]) for k in ("item_id", "rater_id", "field"))
        ):
            raise InputError("invalid_label_row", number)
        try:
            key = _label_key(row["label"])
        except InputError:
            raise InputError("invalid_label_row", number) from None
        cell = table.setdefault(row["field"], {}).setdefault(row["item_id"], {})
        if row["rater_id"] in cell:
            raise InputError("invalid_label_row", number)
        cell[row["rater_id"]] = key
    if not table:
        raise InputError("empty_corpus")
    report: dict[str, object] = {}
    for field_name, units in sorted(table.items()):
        raters = sorted({r for cell in units.values() for r in cell})
        entry: dict[str, object] = {
            "n_units": len(units),
            "n_raters": len(raters),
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


def _run(args: argparse.Namespace) -> int:
    if args.command in ("components", "split"):
        items = load_jsonl(args.items)
        plan = assign(items, _targets(args.targets), tolerance=args.tolerance)
        summary = {"tool": TOOL_VERSION, **plan.summary()}
        if args.command == "components":
            summary["components"] = [list(c) for c in components(items)]
            _print(summary)
            return 0
        if not plan.found_feasible:
            summary["written"] = False
            _print(summary)
            return 2
        try:
            Path(args.out).write_text(
                json.dumps(dict(sorted(plan.assignment.items())), indent=2) + "\n", encoding="utf-8"
            )
        except OSError:
            raise InputError("input_unreadable") from None
        summary["written"] = True
        _print(summary)
        return 0
    if args.command == "leakage":
        items = load_jsonl(args.items)
        assignment = loads(read_text(args.assignment))
        thresholds = Thresholds(
            max_edit_ratio=args.max_edit_ratio,
            min_ngram_jaccard=args.min_ngram_jaccard,
            ngram_n=args.ngram_n,
            min_header_jaccard=args.min_header_jaccard,
        )
        mode = "diagnostic" if args.diagnostic else "freeze"
        report = leakage_report(items, assignment, thresholds, mode=mode)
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
        "one_sided_upper_bound_iid": binomial_upper_bound(args.k, args.n, args.level),
        "note": "exact bound assuming independent trials; planning arithmetic, not a result",
    }
    if args.successes is not None:
        out["successes"] = args.successes
        out["wilson_interval_iid"] = wilson_interval(args.successes, args.n, args.level)
    out["items_for_zero_event_bound_1pct"] = items_needed_for_zero_event_bound(0.01, args.level)
    _print(out)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _Parser(prog="python -m axeval", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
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
    p.add_argument(
        "--diagnostic", action="store_true", help="allow empty splits; never freeze-eligible"
    )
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
        return _run(args)
    except InputError as exc:
        _print({"tool": TOOL_VERSION, "error": exc.as_dict()})
        return 2
    except ValueError:
        # Argument values out of range (thresholds, bounds); the message is not echoed.
        _print({"tool": TOOL_VERSION, "error": {"code": "invalid_argument", "line": None}})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
