"""Regression tests for the Technical Lead review of PR #44 (comment 7320290767).

Fail-closed input boundaries, identifier-only errors, collision-free set labels, split validation
and the degenerate bootstrap. All inputs are invented; ``SENTINEL`` stands for any private value
(request text, a path, an unvalidated identifier) that must never reach stdout or stderr.
"""

from __future__ import annotations

import json
import math
import random
from collections import Counter
from pathlib import Path

import pytest

from axeval import __main__ as cli
from axeval.bounds import cluster_bootstrap
from axeval.errors import InputError
from axeval.items import Item, ItemError, Outcome, load_jsonl, parse_item
from axeval.leakage import leakage_report
from axeval.splits import assign

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "axeval"
SENTINEL = "SENTINEL7Q"


def _raw(**over):
    base = {
        "item_id": "FIX-900",
        "fictional_fixture": True,
        "request": "[FIXTURE] mean of fx_a",
        "language": "en",
        "item_type": "SU",
        "schema_family": "fx-fam-9",
        "headers": ["fx_a", "fx_b"],
        "author_id": "fx-author-9",
        "lineage_id": "fx-lin-900",
        "acceptable": [{"action": "PLAN", "plan": {"op": "inspect", "columns": ["fx_a"]}}],
    }
    base.update(over)
    return base


def _item(i, author, family, lineage) -> Item:
    return Item(
        item_id=f"FIX-{i:04d}",
        fictional_fixture=True,
        request=f"[FIXTURE] {chr(97 + i % 26) * 12} {i * 7919}",
        language="en",
        item_type="SU",
        schema_family=family,
        headers=(f"fx_{family}_a", f"fx_{family}_b"),
        author_id=author,
        lineage_id=lineage,
        acceptable=(Outcome("PLAN", plan={"op": "inspect"}),),
    )


def _blocks(n_blocks=5, size=2):
    return [
        _item(b * size + j, f"a{b}", f"f{b}", f"l{b}-{j}")
        for b in range(n_blocks)
        for j in range(size)
    ]


# --- identifiers and error text


@pytest.mark.parametrize(
    "raw",
    [
        _raw(item_id=f"{SENTINEL} x"),
        _raw(item_id=f"FIX-{SENTINEL}\n"),  # a trailing newline must not pass a `$` anchor
        _raw(author_id=f"{SENTINEL}!"),
        _raw(request=""),
        _raw(**{f"{SENTINEL}_field": 1}),
        _raw(language=SENTINEL),
        _raw(acceptable=[{"action": "REJECT", "reason_class": f"{SENTINEL} r"}]),
        _raw(acceptable=[{"action": SENTINEL, "reason_class": "r"}]),
        _raw(headers=[SENTINEL, 3]),
    ],
)
def test_item_errors_carry_codes_not_values(raw):
    with pytest.raises(ItemError) as info:
        parse_item(raw)
    assert SENTINEL not in str(info.value)
    assert info.value.code


def test_item_errors_do_not_echo_request_text():
    raw = _raw(
        item_type="SU",
        request=f"[FIXTURE] {SENTINEL}",
        acceptable=[{"action": "CLARIFY", "reason_class": "r"}],
    )
    with pytest.raises(ItemError) as info:
        parse_item(raw)
    assert SENTINEL not in str(info.value)


def test_strict_json_rejects_duplicate_keys_and_nonfinite_constants(tmp_path):
    good = json.dumps(_raw())
    dup = good[:-1] + ', "request": "' + SENTINEL + '"}'
    nan = good.replace('"fictional_fixture": true', '"fictional_fixture": true, "x": NaN')
    for text, code in ((dup, "invalid_json"), (nan, "invalid_json"), ("[1, 2]", "invalid_item")):
        path = tmp_path / "items.jsonl"
        path.write_text(text + "\n", encoding="utf-8")
        with pytest.raises(InputError) as info:
            load_jsonl(path)
        assert info.value.code == code and info.value.line == 1
        assert SENTINEL not in str(info.value)


def test_empty_item_file_is_refused(tmp_path):
    path = tmp_path / "empty.jsonl"
    path.write_text("\n", encoding="utf-8")
    with pytest.raises(InputError) as info:
        load_jsonl(path)
    assert info.value.code == "empty_corpus"


# --- leakage boundary fails closed


def test_leakage_refuses_empty_or_mismatched_inputs():
    items = _blocks()
    plan = assign(items).assignment
    with pytest.raises(InputError, match="empty_corpus"):
        leakage_report([], {})
    extra = dict(plan, **{"FIX-9999": "test"})
    with pytest.raises(InputError, match="assignment_ids_mismatch"):
        leakage_report(items, extra)
    missing = dict(plan)
    missing.pop(next(iter(missing)))
    with pytest.raises(InputError, match="assignment_ids_mismatch"):
        leakage_report(items, missing)
    unknown = dict(plan)
    unknown[next(iter(unknown))] = SENTINEL
    with pytest.raises(InputError) as info:
        leakage_report(items, unknown)
    assert info.value.code == "unknown_split" and SENTINEL not in str(info.value)
    with pytest.raises(InputError, match="invalid_assignment"):
        leakage_report(items, {k: 1 for k in plan})
    with pytest.raises(InputError, match="duplicate_item_id"):
        leakage_report(items + items[:1], plan)


def test_single_split_is_not_freeze_eligible():
    items = _blocks()
    everything_in_dev = {i.item_id: "development" for i in items}
    with pytest.raises(InputError, match="split_empty"):
        leakage_report(items, everything_in_dev)
    report = leakage_report(items, everything_in_dev, mode="diagnostic")
    assert report["mode"] == "diagnostic"
    assert report["freeze_eligible"] is False
    with pytest.raises(ValueError):
        leakage_report(items, everything_in_dev, mode="other")


def test_clean_freeze_report_is_freeze_eligible():
    items = _blocks()
    report = leakage_report(items, assign(items).assignment)
    assert (
        report["passed"] is True
        and report["freeze_eligible"] is True
        and report["mode"] == "freeze"
    )


# --- split assignment validation


def test_assign_validates_targets_tolerance_and_corpus():
    items = _blocks()
    for targets in (
        {"development": 0.5, "holdout": 0.5},
        {"development": math.nan, "test": 1.0},
        {"development": math.inf, "test": -math.inf},
        {},
    ):
        with pytest.raises(InputError, match="invalid_targets"):
            assign(items, targets)
    for tolerance in (-0.1, 1.5, math.nan, math.inf):
        with pytest.raises(InputError, match="invalid_tolerance"):
            assign(items, tolerance=tolerance)
    with pytest.raises(InputError, match="empty_corpus"):
        assign([])


def test_zero_target_split_never_receives_items():
    rng = random.Random(44)
    targets = {"development": 0.5, "validation": 0.0, "test": 0.5}
    for _ in range(200):
        sizes = [rng.randint(1, 6) for _ in range(rng.randint(1, 9))]
        items, k = [], 0
        for c, size in enumerate(sizes):
            for _ in range(size):
                items.append(_item(k, f"a{c}", f"f{c}", f"l{k}"))
                k += 1
        plan = assign(items, targets)
        assert "validation" not in set(plan.assignment.values())


def test_infeasibility_is_proven_only_when_it_is():
    one_component = [_item(i, "a1", f"f{i}", f"l{i}") for i in range(6)]
    plan = assign(one_component)
    assert not plan.found_feasible and plan.proven_infeasible
    # Sizes 4, 3, 3 with targets 40/20/40: the greedy puts 3 into validation (0.30) and misses
    # the tolerance, but no proof of impossibility exists in general, so it is not "proven".
    sizes = [4, 3, 3]
    items, k = [], 0
    for c, size in enumerate(sizes):
        for _ in range(size):
            items.append(_item(k, f"a{c}", f"f{c}", f"l{k}"))
            k += 1
    plan = assign(items, tolerance=0.05)
    assert not plan.found_feasible and not plan.proven_infeasible
    summary = plan.summary()
    assert summary["feasible_assignment_found"] is False
    assert "heuristic" in summary["search"]


def test_shared_layouts_merge_groups_but_not_necessarily_into_one():
    # Two authors share one layout family: one component; two other blocks stay separate.
    items = [
        _item(0, "a0", "shared", "l0"),
        _item(1, "a1", "shared", "l1"),
        _item(2, "a2", "f2", "l2"),
        _item(3, "a3", "f3", "l3"),
    ]
    plan = assign(items, tolerance=0.2)
    assert plan.component_sizes == (2, 1, 1)


# --- labels


def _write_labels(tmp_path, rows):
    path = tmp_path / "labels.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return str(path)


def _run(capsys, *argv):
    code = cli.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_set_labels_are_typed_and_order_free(tmp_path, capsys):
    rows = [
        {
            "item_id": "FIX-001",
            "rater_id": "fx-r1",
            "field": "action_set",
            "label": ["PLAN", "CLARIFY"],
        },
        {
            "item_id": "FIX-001",
            "rater_id": "fx-r2",
            "field": "action_set",
            "label": ["CLARIFY", "PLAN"],
        },
        {"item_id": "FIX-002", "rater_id": "fx-r1", "field": "action_set", "label": ["REJECT"]},
        {"item_id": "FIX-002", "rater_id": "fx-r2", "field": "action_set", "label": "REJECT"},
    ]
    code, out, _ = _run(capsys, "agreement", _write_labels(tmp_path, rows))
    report = json.loads(out)["fields"]["action_set"]
    assert code == 0
    # A one-element set and a scalar are different categories: one agreement, one disagreement.
    assert report["krippendorff_alpha_nominal"] < 1.0
    assert report["n_raters"] == 2 and "raters" not in report


@pytest.mark.parametrize(
    "row",
    [
        {"item_id": "FIX-001", "rater_id": f"{SENTINEL} r", "field": "action", "label": "PLAN"},
        {"item_id": "FIX-001", "rater_id": "fx-r1", "field": f"{SENTINEL}!", "label": "PLAN"},
        {"item_id": "FIX-001", "rater_id": "fx-r1", "field": "action", "label": f"{SENTINEL}|b"},
        {"item_id": "FIX-001", "rater_id": "fx-r1", "field": "action", "label": ["a", "a"]},
        {"item_id": "FIX-001", "rater_id": "fx-r1", "field": "action", "label": 3},
        {
            "item_id": "FIX-001",
            "rater_id": "fx-r1",
            "field": "action",
            "label": "PLAN",
            SENTINEL: 1,
        },
    ],
)
def test_malformed_label_rows_fail_without_leaking(tmp_path, capsys, row):
    code, out, err = _run(capsys, "agreement", _write_labels(tmp_path, [row]))
    assert code == 2
    assert SENTINEL not in out and SENTINEL not in err
    assert json.loads(out)["error"]["code"] == "invalid_label_row"


# --- CLI: closed error codes, no text, no traceback


def test_cli_errors_are_closed_codes_without_paths_or_values(tmp_path, capsys):
    missing = tmp_path / f"{SENTINEL}.jsonl"
    code, out, err = _run(capsys, "components", str(missing))
    assert code == 2 and json.loads(out)["error"] == {"code": "input_unreadable", "line": None}
    assert SENTINEL not in out + err

    items = tmp_path / "items.jsonl"
    items.write_text(json.dumps(_raw(item_id=f"{SENTINEL}!")) + "\n", encoding="utf-8")
    code, out, err = _run(capsys, "components", str(items))
    assert code == 2 and json.loads(out)["error"]["line"] == 1
    assert SENTINEL not in out + err

    feasible = str(FIX / "items_feasible.jsonl")
    for payload in (
        {"FIX-001": SENTINEL},
        {f"{SENTINEL} x": "test"},
        [SENTINEL],
        '{"FIX-001": "test", "FIX-001": "development"}',
        "{not json",
    ):
        path = tmp_path / "assignment.json"
        path.write_text(
            payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8"
        )
        code, out, err = _run(capsys, "leakage", feasible, str(path))
        assert code == 2, payload
        assert SENTINEL not in out + err
        assert "error" in json.loads(out)

    for targets in ("development=0.4,development=0.6", f"{SENTINEL}=1", "development=nan,test=1"):
        code, out, err = _run(
            capsys, "split", feasible, "--out", str(tmp_path / "a.json"), "--targets", targets
        )
        assert code == 2 and json.loads(out)["error"]["code"] == "invalid_targets"
        assert SENTINEL not in out + err


def test_cli_leakage_on_item_text_never_prints_it(tmp_path, capsys):
    rows = [
        _raw(
            item_id="FIX-1",
            request=f"[FIXTURE] {SENTINEL} one",
            author_id="a1",
            schema_family="f1",
            lineage_id="l1",
        ),
        _raw(
            item_id="FIX-2",
            request=f"[FIXTURE] {SENTINEL} one",
            author_id="a2",
            schema_family="f2",
            lineage_id="l2",
        ),
        _raw(
            item_id="FIX-3",
            request="[FIXTURE] other",
            author_id="a3",
            schema_family="f3",
            lineage_id="l3",
        ),
    ]
    items = tmp_path / "items.jsonl"
    items.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    assignment = tmp_path / "a.json"
    assignment.write_text(
        json.dumps({"FIX-1": "development", "FIX-2": "test", "FIX-3": "validation"}),
        encoding="utf-8",
    )
    code, out, err = _run(capsys, "leakage", str(items), str(assignment))
    assert code == 1
    assert SENTINEL not in out + err
    assert Counter(f["check"] for f in json.loads(out)["findings"])["exact_duplicate_request"] == 1


# --- uncertainty


def test_degenerate_bootstrap_is_flagged_and_not_a_zero_event_bound():
    result = cluster_bootstrap([0, 0, 0, 0], ["c1", "c1", "c2", "c3"], reps=100)
    assert result["interval"] == [0.0, 0.0]
    assert result["degenerate"] is True
    assert "not an upper confidence bound" in result["note"]
    mixed = cluster_bootstrap([0, 1, 0, 1], ["c1", "c1", "c2", "c3"], reps=100)
    assert mixed["degenerate"] is False


def test_component_level_bound_numbers_in_the_preregistration():
    from axeval.bounds import binomial_upper_bound, items_needed_for_zero_event_bound

    assert [items_needed_for_zero_event_bound(t) for t in (0.10, 0.05, 0.02)] == [29, 59, 149]
    assert [round(100 * binomial_upper_bound(0, c), 1) for c in (5, 10, 30)] == [45.1, 25.9, 9.5]
