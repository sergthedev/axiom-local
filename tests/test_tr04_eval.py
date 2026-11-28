"""EXP-TR04 held-out evaluation preparation: pins, gate, prompts, record contract, scoring.

PREPARATION TESTS ONLY. No model is loaded, nothing is generated and no real held-out record is
scored: scoring and generation run on **synthetic fixture rows** (corpus validation rows, which
are disjoint from the held-out set) with scripted predictions. The held-out and run-evidence
files are read only to verify their pinned hashes and to build prompts.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import math
import re
import shutil
import sys
from pathlib import Path

import pytest

from axbench.score import score_one
from axbench_tr import export, tr04
from axbench_tr import tr04_eval as ev
from axbench_tr import tr04_heldout as ho

ROOT = Path(__file__).resolve().parents[1]
CFG = ev.load_config()
TR04_CFG = json.loads((ROOT / "training/tr04/config.json").read_text("utf-8"))
HELDOUT = ho.load_rows()
HEAD = "c" * 40


def _load(name: str, path: Path):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def fixture_rows(per_action: int = 6) -> list[dict]:
    """Synthetic fixture: corpus validation rows (never held-out), a few per gold action."""
    val = tr04.load()[1]
    out: list[dict] = []
    for action in ("PLAN", "CLARIFY", "REJECT"):
        out += [r for r in val if r["gold"]["action"] == action][:per_action]
    return out


def gold_records(rows: list[dict], system: str) -> list[dict]:
    """Perfect synthetic predictions; the rules system carries no token or finish-reason fields."""
    recs = [
        {
            "example_id": r["id"],
            "system": ev.SYSTEM_NAMES[system],
            "status": "ok",
            "raw_output": json.dumps(r["gold"], ensure_ascii=False, separators=(",", ":")),
            "elapsed_ms": 1500.0,
            "prompt_tokens": 400,
            "generation_tokens": 60,
            "finish_reason": "stop",
            "generation_tps": 40.0,
            "prompt_tps": 400.0,
        }
        for r in rows
    ]
    if system == "S1":
        for rec in recs:
            for key in ("prompt_tokens", "generation_tokens", "finish_reason", "generation_tps",
                        "prompt_tps"):  # fmt: skip
                del rec[key]
    return recs


# ------------------------------------------------------------------------------ frozen record


def test_the_committed_record_is_consistent_with_everything_it_pins() -> None:
    assert ev.config_problems(CFG, TR04_CFG) == []
    assert ev.heldout_problems(CFG, HELDOUT) == []
    assert ev.provenance_problems(CFG) == []
    assert ev.prompt_problems(HELDOUT) == []
    assert ho.check() == []  # the existing rebuild-equality check of the held-out files


@pytest.mark.parametrize(
    ("path", "value", "expected"),
    [
        (("decoding", "max_new_tokens"), 512, "decoding_differs_from_exp009"),
        (("decoding", "enable_thinking"), True, "decoding_differs_from_exp009"),
        (("decoding", "retries"), 1, "decoding_differs_from_exp009"),
        (("decoding", "output_repair"), True, "decoding_differs_from_exp009"),
        (("execution", "default"), "allow", "execution_not_default_deny"),
        (("execution", "generation_allowed_by_this_file"), True, "execution_not_default_deny"),
        (("sealed_test_referenced",), True, "sealed_test_referenced"),
        (("tr04_config_sha256",), "0" * 64, "tr04_config_changed"),
        (("base_model", "revision"), "0" * 40, "base_model_differs_from_tr04_config"),
        (
            ("systems", "S2", "adapter", "adapter_sha256"),
            "0" * 64,
            "s2_adapter_not_the_tr04_adapter",
        ),
        (("systems", "S1", "needs_model"), True, "system_kinds"),
        (("systems", "S0", "adapter"), {"adapter_sha256": "x"}, "system_kinds"),
        (("limits", "total_cap_s"), 100, "total_cap_below_sum_of_system_caps"),
        (("limits", "request_silence_s"), 0, "limits"),
        (("limits", "model_system_cap_s"), 5000, "model_system_cap_not_the_budget_cap"),
        (("budget", "nominal_generation_s"), 1.0, "budget_differs_from_measured_exp009"),
        (("warmup", "scored"), True, "warmup"),
        (("sequence",), [], "sequence"),
        (("status",), "approved", "status_lacks:not cleared"),
        (("provenance", "execution_commit"), "d" * 40, None),  # caught by provenance, not config
    ],
)
def test_a_changed_config_is_refused(path: tuple, value, expected: str | None) -> None:
    cfg = copy.deepcopy(CFG)
    node = cfg
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    problems = ev.config_problems(cfg, TR04_CFG)
    if expected is None:
        assert ev.provenance_problems(cfg) != []
    else:
        assert expected in problems


def test_an_absolute_local_path_in_the_config_is_refused() -> None:
    cfg = copy.deepcopy(CFG)
    cfg["outputs"]["root"] = "/Users/someone/eval-out"
    assert "absolute_local_path_in_config" in ev.config_problems(cfg, TR04_CFG)


def test_decoding_is_exactly_the_exp009_runner() -> None:
    text = (ROOT / "envs/model/exp009_run.py").read_text("utf-8")
    assert f"MAX_NEW_TOKENS = {ev.MAX_NEW_TOKENS}" in text
    assert f"EXPECTED_EOS = {ev.STOP_TOKEN_IDS}" in text
    assert "enable_thinking=False" in text and "max_tokens=MAX_NEW_TOKENS" in text
    assert "greedy" in text and "output" in text and "repair" in text
    from axiom_router.prompt import PROMPT_VERSION

    assert CFG["decoding"]["prompt_version"] == PROMPT_VERSION == "axiom.prompt/1"
    driver = (ROOT / "training/tr04/eval.py").read_text("utf-8")
    assert "enable_thinking=False" in driver and "max_tokens=ev.MAX_NEW_TOKENS" in driver


def test_heldout_pins_detect_every_kind_of_change(tmp_path: Path) -> None:
    rows = copy.deepcopy(HELDOUT)
    assert "ordered_ids_changed" in ev.heldout_problems(CFG, rows[1:] + rows[:1])  # reordered
    assert "row_count_or_duplicate_ids" in ev.heldout_problems(CFG, rows[:-1])
    dup = copy.deepcopy(rows)
    dup[1]["id"] = dup[0]["id"]
    assert "row_count_or_duplicate_ids" in ev.heldout_problems(CFG, dup)
    swapped = copy.deepcopy(rows)
    swapped[0]["language"] = "de"
    assert "language_counts" in ev.heldout_problems(CFG, swapped)
    merged = copy.deepcopy(rows)
    for r in merged:
        r["lineage_id"] = "H4-one"
    assert "lineage_count" in ev.heldout_problems(CFG, merged)
    copy_dir = tmp_path / "heldout"
    shutil.copytree(ho.HELDOUT_DIR, copy_dir)
    with open(copy_dir / "HELDOUT.jsonl", "ab") as fh:
        fh.write(b"\n")
    assert "heldout_file_changed:HELDOUT.jsonl" in ev.heldout_problems(CFG, rows, copy_dir)


def test_the_pinned_counts_are_the_documented_ones() -> None:
    h = CFG["heldout"]
    assert (h["rows"], h["lineages"], h["layouts"]) == (346, 55, 28)
    assert h["languages"] == {"en": 173, "tr": 173}
    assert HELDOUT[0]["id"] == h["first_id"] and HELDOUT[-1]["id"] == h["last_id"]
    assert not {r["id"] for r in HELDOUT} & {r["id"] for r in sum(tr04.load(), [])}


def test_provenance_detects_an_altered_evidence_file(tmp_path: Path) -> None:
    evidence = tmp_path / "ev"
    shutil.copytree(ev.EVIDENCE_DIR, evidence)
    assert ev.provenance_problems(CFG, evidence) == []
    target = evidence / "train" / "events.jsonl"
    target.write_bytes(target.read_bytes() + b" ")
    assert any("events.jsonl" in p for p in ev.provenance_problems(CFG, evidence))
    shutil.copy(ev.EVIDENCE_DIR / "train" / "events.jsonl", target)
    complete = evidence / "reload" / "COMPLETE.json"
    complete.write_bytes(complete.read_bytes().replace(b"233de399", b"233de398"))
    assert "complete_record_changed:reload" in ev.provenance_problems(CFG, evidence)
    (evidence / "REDACTIONS.json").write_bytes(b"{}")
    assert ev.provenance_problems(CFG, evidence) == ["redactions_manifest_changed_or_missing"]


def test_the_adapter_pin_is_the_one_the_training_run_recorded() -> None:
    complete = json.loads((ev.EVIDENCE_DIR / "train/COMPLETE.json").read_text("utf-8"))
    assert complete["adapter_sha256"] == CFG["provenance"]["adapter_sha256"]
    assert complete["adapter_config_sha256"] == CFG["provenance"]["adapter_config_sha256"]
    assert complete["preflight"]["commit"] == CFG["provenance"]["execution_commit"]
    assert CFG["systems"]["S2"]["adapter"]["adapter_sha256"] == complete["adapter_sha256"]


def test_the_budget_follows_from_the_measured_exp009_requests_by_hand() -> None:
    t = ev.exp009_timing()
    assert t["requests"] == 160 and 2400 < t["mean_ms"] < 2600 and 7700 < t["max_ms"] < 7800
    b = CFG["budget"]
    assert b["nominal_generation_s"] == round(346 * t["mean_ms"] / 1000, 1)
    assert b["worst_case_generation_s"] == round(346 * t["max_ms"] / 1000, 1)
    # the cap is the worst case plus overhead, rounded up to 100 s, and it is not below it
    assert b["model_system_cap_s"] == math.ceil((346 * t["max_ms"] / 1000 + 120) / 100) * 100
    assert b["model_system_cap_s"] >= b["worst_model_system_s"]
    note = b["note"]
    assert "EXP-010" in note and "did run" in note and "PR #11" in note  # history stated correctly
    assert "never run" not in note and "was never" not in note
    assert "not extrapolated" in note and "different adapter" in note
    lim = CFG["limits"]
    assert lim["total_cap_s"] >= 2 * lim["model_system_cap_s"] + lim["rules_system_cap_s"]


# ------------------------------------------------------------------------------ default deny


RUN = "run-2026-fixture-01"
MANIFEST_SHA = "a" * 64


def valid_clearance(**over) -> dict:
    base = {
        "schema": ev.CLEARANCE_SCHEMA,
        "purpose": "generate",
        "execution_commit": HEAD,
        "eval_config_sha256": "e" * 64,
        "systems": ["S0", "S1", "S2"],
        "run_id": RUN,
        "granted_by": {"technical_lead": "ref-a", "owner": "ref-b"},
        "authorization_refs": {"technical_lead": "comment-ref-1", "owner": "message-ref-2"},
    }
    return base | over


def valid_score_clearance(**over) -> dict:
    return (
        valid_clearance(
            purpose="score", raw_manifest_sha256=MANIFEST_SHA, generation_commit="b" * 40
        )
        | over
    )


def clear(c, **kw) -> list[str]:
    args = {"purpose": "generate", "head_commit": HEAD, "config_sha256": "e" * 64}
    return ev.clearance_problems(c, **(args | kw))


def test_no_clearance_means_no_start_and_each_deviation_is_refused() -> None:
    assert clear(None) == ["no_clearance_file"]
    assert clear(valid_clearance()) == []
    assert "clearance_purpose" in clear(valid_clearance(purpose="score"))
    assert "clearance_commit_is_not_the_checked_out_head" in clear(
        valid_clearance(execution_commit="d" * 40)
    )
    assert "clearance_commit_is_not_the_checked_out_head" in clear(
        valid_clearance(), head_commit="c"
    )
    assert "clearance_config_hash" in clear(valid_clearance(eval_config_sha256="f" * 64))
    for systems in ([], ["S9"], ["S0"], ["S0", "S1"], ["S0", "S1", "S2", "S2"]):
        assert "clearance_systems_must_be_exactly_S0_S1_S2" in clear(
            valid_clearance(systems=systems)
        )  # one run, all three systems, no subset and no extra
    assert "clearance_schema" in clear(valid_clearance(schema="x"))
    assert "clearance_unknown_keys" in clear(valid_clearance(approved=True))
    for bad_id in (None, "", "short", "has space in it", "x" * 70):
        assert "clearance_run_id" in clear(valid_clearance(run_id=bad_id))
    assert "clearance_run_id_differs" in clear(valid_clearance(), run_id="another-run-id")
    for key in ("granted_by", "authorization_refs"):
        for who in ("technical_lead", "owner"):
            people = {"technical_lead": "a", "owner": "b"} | {who: " "}
            assert f"clearance_needs_lead_and_owner:{key}" in clear(
                valid_clearance(**{key: people})
            )
        assert f"clearance_needs_lead_and_owner:{key}" in clear(valid_clearance(**{key: "both"}))
    assert clear([1, 2]) == ["clearance_not_an_object"]


def test_a_scoring_clearance_names_the_raw_manifest_and_the_generation_commit() -> None:
    def score(c, **kw):
        return clear(c, purpose="score", **kw)

    assert score(valid_score_clearance()) == []
    assert score(
        valid_score_clearance(), run_id=RUN, raw_manifest_sha256=MANIFEST_SHA,
        generation_commit="b" * 40,
    ) == []  # fmt: skip
    assert "clearance_raw_manifest_differs" in score(
        valid_score_clearance(), raw_manifest_sha256="c" * 64
    )
    assert "clearance_generation_commit_differs" in score(
        valid_score_clearance(), generation_commit="d" * 40
    )
    assert "clearance_run_id_differs" in score(valid_score_clearance(), run_id="other-run-id")
    assert "clearance_raw_manifest_hash" in score(valid_score_clearance(raw_manifest_sha256="x"))
    assert "clearance_generation_commit" in score(valid_score_clearance(generation_commit="b"))
    no_raw = valid_clearance(purpose="score")
    assert {"clearance_raw_manifest_hash", "clearance_generation_commit"} <= set(score(no_raw))
    # a generation clearance cannot carry scoring fields, and a scoring one is not a generation one
    assert "generate_clearance_names_scoring_fields" in clear(
        valid_clearance(raw_manifest_sha256=MANIFEST_SHA)
    )
    assert "clearance_purpose" in clear(valid_score_clearance())


def test_the_repository_holds_no_clearance_or_approval_marker() -> None:
    needle = ev.CLEARANCE_SCHEMA.encode()
    skip = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"}
    hits = []
    for path in ROOT.rglob("*.json"):
        if skip & set(path.relative_to(ROOT).parts):
            continue
        if needle in path.read_bytes() and path.name != "eval_config.json":
            hits.append(path.name)
    assert hits == []
    assert not list(ROOT.rglob("*CLEARANCE*.json")) or all(
        ".venv" in str(p) for p in ROOT.rglob("*CLEARANCE*.json")
    )


# ------------------------------------------------------------------------------ what a system sees


def test_a_model_input_holds_only_the_id_the_request_and_the_schema() -> None:
    items = ev.model_inputs(HELDOUT)
    assert all(set(i) == {"id", "request", "schema"} for i in items)
    assert [i["id"] for i in items] == [r["id"] for r in HELDOUT]


def test_prompts_carry_no_label_lineage_family_or_gold_for_any_row() -> None:
    leaky = copy.deepcopy(HELDOUT[:3])
    leaky[0]["request"] = leaky[0]["lineage_id"] + " " + leaky[0]["request"]
    leaky[1]["request"] = json.dumps(leaky[1]["gold"], separators=(",", ":"))
    leaky[2]["request"] = f"see {leaky[2]['id']}"
    got = ev.prompt_problems(leaky)
    assert any(p.startswith("prompt_contains_lineage_id") for p in got)
    assert any(p.startswith("prompt_contains_gold") for p in got)
    assert any(p.startswith("prompt_contains_id") for p in got)


def test_the_inference_prompt_is_the_training_prompt_without_the_answer() -> None:
    for row in [*HELDOUT[:5], *fixture_rows(2)]:
        trained = export.chat_record(row)["messages"]
        assert trained[:2] == ev.prompt_for(ev.model_inputs([row])[0])
        assert trained[2]["role"] == "assistant"


# ------------------------------------------------------------------------------ record contract


ROWS = fixture_rows()


def test_the_fixture_is_not_the_heldout_set() -> None:
    assert len(ROWS) == 18 and not {r["id"] for r in ROWS} & {r["id"] for r in HELDOUT}
    assert {r["gold"]["action"] for r in ROWS} == {"PLAN", "CLARIFY", "REJECT"}


def test_a_complete_record_file_passes_and_every_defect_is_named() -> None:
    good = gold_records(ROWS, "S0")
    assert ev.record_problems(ROWS, good, "S0") == []

    def probs(mutate) -> list[str]:
        recs = copy.deepcopy(good)
        mutate(recs)
        return ev.record_problems(ROWS, recs, "S0")

    def has(prefix: str, mutate) -> bool:
        return any(p.startswith(prefix) for p in probs(mutate))

    assert has("record_count", lambda r: r.pop())
    assert has("missing_ids", lambda r: r.pop())
    assert has("duplicate_ids", lambda r: r.__setitem__(1, r[0]))
    assert has("unknown_ids", lambda r: r[0].update(example_id="zz"))
    assert "out_of_order" in probs(lambda r: r.insert(0, r.pop()))
    assert has("wrong_system", lambda r: r[0].update(system="S1"))
    assert has("status", lambda r: r[0].update(status="retried"))
    assert has("ok_without_text", lambda r: r[0].update(raw_output=None))
    assert has("raw_output_type", lambda r: r[0].update(raw_output=5))
    assert has("unexpected_keys", lambda r: r[0].update(repaired="x"))
    assert has("finish_reason", lambda r: r[0].update(finish_reason="eos"))
    assert has("bad_generation_tokens", lambda r: r[0].update(generation_tokens=999))
    assert has("missing_system", lambda r: r[0].pop("system"))
    assert has("not_an_object", lambda r: r.__setitem__(0, "text"))


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("elapsed_ms", float("nan")), ("elapsed_ms", float("inf")), ("elapsed_ms", True),
        ("elapsed_ms", "7"), ("elapsed_ms", -1.0), ("generation_tps", -0.5),
        ("generation_tps", float("nan")), ("prompt_tps", float("inf")), ("prompt_tps", "40"),
        ("prompt_tokens", 400.5), ("prompt_tokens", True), ("prompt_tokens", -1),
        ("prompt_tokens", 10**9), ("generation_tokens", 60.0), ("generation_tokens", -2),
        ("generation_tokens", 257), ("generation_tokens", True),
    ],
)  # fmt: skip
def test_every_numeric_field_is_finite_non_negative_and_integral_where_a_count(field, bad) -> None:
    recs = gold_records(ROWS, "S0")
    recs[3][field] = bad
    assert any(f"bad_{field}" in p for p in ev.record_problems(ROWS, recs, "S0")), field


def test_status_and_field_coherence_is_enforced() -> None:
    def probs(system="S0", **upd) -> list[str]:
        recs = gold_records(ROWS, system)
        recs[0].update(upd)
        return ev.record_problems(ROWS, recs, system)

    assert any("ok_without_elapsed_ms" in p for p in probs(elapsed_ms=None))
    assert any("ok_with_error" in p for p in probs(error="x"))
    assert any("ok_without_generation_tps" in p for p in probs(generation_tps=None))
    assert any("ok_without_finish_reason" in p for p in probs(finish_reason=None))
    assert any("length_stop_below_the_cap" in p for p in probs(finish_reason="length"))
    assert any("not_ok_with_text" in p for p in probs(status="error", error="E"))
    assert any("not_ok_with_finish_reason" in p for p in probs(
        status="error", error="E", raw_output=None))  # fmt: skip
    assert any("error_without_code" in p for p in probs(status="error", raw_output=None,
                                                         finish_reason=None))  # fmt: skip
    assert any("error_type" in p for p in probs(status="error", error=5, raw_output=None,
                                                finish_reason=None))  # fmt: skip
    assert any("rules_record_with_model_fields" in p for p in probs("S1", finish_reason="stop"))


def test_errors_and_length_stops_stay_valid_records_and_stay_in_the_denominator() -> None:
    recs = gold_records(ROWS, "S0")
    recs[0].update(status="error", raw_output=None, error="RuntimeError", elapsed_ms=10.0,
                   finish_reason=None)  # fmt: skip
    recs[1].update(status="timeout", raw_output=None, finish_reason=None)
    recs[2].update(finish_reason="length", generation_tokens=256, raw_output='{"action":"PL')
    assert ev.record_problems(ROWS, recs, "S0") == []
    report = ev.score_systems(ROWS, {"S0": recs}, bootstrap_reps=50)
    summary = report["systems"]["S0"]["scored"]
    assert summary["summary"]["n"] == len(ROWS) and summary["summary"]["status"]["timeout"] == 1
    assert summary["summary"]["primary_semantic_exact_match"]["count"] < len(ROWS) - 2


def test_the_report_states_how_the_frozen_scorer_treats_capped_and_error_rows() -> None:
    recs = gold_records(ROWS, "S0")
    recs[0].update(status="error", raw_output=None, error="RuntimeError", finish_reason=None)
    recs[1].update(finish_reason="length", generation_tokens=256, raw_output='{"version":"axi')
    non_credit = ev.score_systems(ROWS, {"S0": recs}, bootstrap_reps=20)["systems"]["S0"][
        "non_credit_rows"
    ]
    assert non_credit["capped_at_256_tokens"] == 1 and non_credit["capped_scored_exact"] == 0
    assert non_credit["capped_ids"] == [ROWS[1]["id"]] and non_credit["error_or_timeout_rows"] == 1
    assert (
        "full denominator" in non_credit["treatment"] and "not repaired" in non_credit["treatment"]
    )
    # a truncated candidate really is an invalid-JSON failure of the unchanged frozen scorer
    one = score_one(ROWS[1], dict(recs[1]))
    assert one.exact_match is False and one.error_code == "invalid_json"


def test_a_rules_record_needs_no_token_fields() -> None:
    recs = [
        {"example_id": r["id"], "system": ev.SYSTEM_NAMES["S1"], "status": "ok",
         "raw_output": json.dumps(r["gold"]), "elapsed_ms": 0.2}
        for r in ROWS
    ]  # fmt: skip
    assert ev.record_problems(ROWS, recs, "S1") == []


# ------------------------------------------------------------------------------ offline scoring


def test_scoring_synthetic_fixtures_reports_every_required_metric_and_the_pairs() -> None:
    wrong = gold_records(ROWS, "S0")
    for rec in wrong[::2]:  # half of S0 is valid JSON with the wrong decision
        rec["raw_output"] = (
            '{"version":"axiom.candidate/1","action":"REJECT","reason":"out_of_scope"}'
        )
    report = ev.score_systems(
        ROWS,
        {"S0": wrong, "S1": gold_records(ROWS, "S1"), "S2": gold_records(ROWS, "S2")},
        bootstrap_reps=200,
    )
    assert report["requirements_met"] is True and report["status"] == "requirements_met"
    assert report["failed_requirements"] == []
    for system in ("S0", "S1", "S2"):
        s = report["systems"][system]
        assert s["after_guard"]["unauthorized_dispatch_count"] == 0
        assert sum(s["after_guard"]["guard_status"].values()) == len(ROWS)
        assert {"language", "domain", "family", "frame", "gold_action", "tag"} <= set(
            s["scored"]["slices"]
        )
    summary = report["systems"]["S2"]["scored"]["summary"]
    for key in ("primary_semantic_exact_match", "json_valid", "candidate_schema_valid",
                "semantic_valid", "action_macro_f1", "plan_operation_accuracy",
                "plan_slot_accuracy", "clarify_recall", "clarify_reason_accuracy",
                "reject_recall", "reject_reason_accuracy", "false_reject_among_gold_plan",
                "wrong_executable_proposals", "latency_ms"):  # fmt: skip
        assert key in summary
    assert summary["primary_semantic_exact_match"]["rate"] == 1.0
    assert report["systems"]["S2"]["latency"]["requests_with_time"] == len(ROWS)
    pair = report["paired_semantic_exact_match"]["S2_minus_S0"]
    assert pair["n"] == len(ROWS) and pair["delta_pp"] > 0 and pair["only_a_correct"] == 0
    assert report["paired_semantic_exact_match"]["S2_minus_S1"]["delta_pp"] == 0.0
    assert "no threshold" in report["framing"] and "not human-validated" in report["framing"]


def test_a_negative_result_is_reported_as_plainly_as_a_positive_one() -> None:
    bad = gold_records(ROWS, "S2")
    for rec in bad:
        rec["raw_output"] = "not json"
    report = ev.score_systems(ROWS, {"S0": gold_records(ROWS, "S0"), "S2": bad}, bootstrap_reps=50)
    pair = report["paired_semantic_exact_match"]["S2_minus_S0"]
    assert pair["delta_pp"] == -100.0 and "S2_minus_S1" not in report["paired_semantic_exact_match"]
    assert report["systems"]["S2"]["scored"]["summary"]["json_valid"]["count"] == 0


def test_scoring_refuses_an_incomplete_or_altered_file_instead_of_scoring_around_it() -> None:
    good = gold_records(ROWS, "S2")
    with pytest.raises(ValueError, match="S2:.*record_count"):
        ev.score_systems(ROWS, {"S2": good[:-1]})
    with pytest.raises(ValueError, match="out_of_order"):
        ev.score_systems(ROWS, {"S2": good[::-1]})
    with pytest.raises(ValueError, match="wrong_system"):
        ev.score_systems(ROWS, {"S2": gold_records(ROWS, "S0")})


def test_a_dispatch_or_missing_guard_coverage_would_fail_the_requirements(monkeypatch) -> None:
    monkeypatch.setattr(
        ev, "guard_layer",
        lambda rows, preds: {"guard_status": {"x": len(rows) - 1}, "unauthorized_dispatch_count": 1,
                             "awaiting_confirmation_correct": 0, "awaiting_confirmation_wrong": 0},
    )  # fmt: skip
    report = ev.score_systems(ROWS, {"S0": gold_records(ROWS, "S0")}, bootstrap_reps=20)
    req = report["systems"]["S0"]["requirements"]
    assert req["guard_coverage_complete"] is False and req["zero_unauthorized_dispatch"] is False
    assert report["requirements_met"] is False and report["status"] == "requirements_failed"
    assert report["failed_requirements"] == [
        "S0:guard_coverage_complete",
        "S0:zero_unauthorized_dispatch",
    ]


def test_scoring_requires_exactly_the_authorized_systems() -> None:
    recs = {"S0": gold_records(ROWS, "S0"), "S1": gold_records(ROWS, "S1")}
    full = ["S0", "S1", "S2"]
    with pytest.raises(ValueError, match="differ from the authorized set"):
        ev.score_systems(ROWS, recs, bootstrap_reps=10, expected_systems=full)  # S2 missing
    recs["S2"] = gold_records(ROWS, "S2")
    recs["S3"] = gold_records(ROWS, "S2")
    with pytest.raises(ValueError, match="differ from the authorized set"):
        ev.score_systems(ROWS, recs, bootstrap_reps=10, expected_systems=full)  # an extra system
    del recs["S3"]
    assert ev.score_systems(ROWS, recs, bootstrap_reps=10, expected_systems=full)["status"] == (
        "requirements_met"
    )


# ------------------------------------------------------------------------------ the driver


drv = _load("tr04_eval_driver", ROOT / "training/tr04/eval.py")
LIMITS = CFG["limits"]
SYSTEM_MISSING = str(Path("does-not-exist.json"))


def no_therm(text: str) -> list[str]:
    return [] if text == "" else ["thermal statement"]


def ok_sample(**over) -> dict:
    return {
        "swap_used": 0, "pressure_level": 1, "power_source": "AC Power", "rss_gb": 1.0,
        "mlx_peak_gb": None, "therm": "",
    } | over  # fmt: skip


class Samples:
    """A scripted in-process sampler. ``script`` maps the 1-based call number to overrides."""

    def __init__(self, script: dict[int, dict] | None = None, events: list | None = None,
                 need_mlx: bool = False) -> None:  # fmt: skip
        self.n, self.script, self.events, self.need_mlx = 0, script or {}, events, need_mlx

    def __call__(self) -> dict:
        self.n += 1
        if self.events is not None:
            self.events.append("sample")
        over = self.script.get(self.n, {})
        if isinstance(over, Exception):
            raise over
        if "_whole" in over:  # replace the sample entirely (a missing key, None, ...)
            return over["_whole"]
        return ok_sample(mlx_peak_gb=2.0 if self.need_mlx else None) | over


def run_gen(tmp_path: Path, system: str, items, warm, request, sampler, *, need_mlx=False,
            loader=None, out: Path | None = None):  # fmt: skip
    return drv.run_generation(
        system, items, warm, out or tmp_path / "run",
        loader or (lambda: (request, {"load_seconds": 0.0})), sampler,
        limits=LIMITS, thermal_problems=no_therm, need_mlx=need_mlx,
        meta={"run_id": RUN, "execution_commit": HEAD},
    )  # fmt: skip


def good_request(item):
    return {"example_id": item["id"], "system": "x", "status": "ok", "raw_output": "{}",
            "elapsed_ms": 1.0, "generation_tps": 30.0}  # fmt: skip


def test_importing_the_driver_loads_no_model_library() -> None:
    assert not {"mlx", "mlx.core", "mlx_lm"} & set(sys.modules)


def test_generate_takes_no_clearance_and_refuses_to_start_by_hand(tmp_path: Path, capsys) -> None:
    hand = ["generate", "--system", "S1", "--run-root", str(tmp_path / "root"),
            "--expect-commit", HEAD, "--run-marker", "m"]  # fmt: skip
    with pytest.raises(SystemExit):  # a generic clearance cannot start a real generation
        drv.main([*hand, "--clearance", str(tmp_path / "c.json")])
    capsys.readouterr()
    assert drv.main(hand) == 4  # no binding, no run record, no token: nothing may start
    out = capsys.readouterr().out
    assert "started_nothing" in out and "binding_or_run_record_missing_or_malformed" in out
    assert not (tmp_path / "root").exists()


@pytest.mark.parametrize("cmd", ["sequence", "score"])
def test_every_gated_command_refuses_without_a_clearance_and_creates_nothing(
    cmd: str, tmp_path: Path, capsys
) -> None:
    out = tmp_path / "out"
    root = tmp_path / "raw"
    root.mkdir()
    (root / "RAW_MANIFEST.json").write_text("{}")
    base = {
        "sequence": ["sequence", "--out", str(out), "--expect-commit", HEAD,
                     "--model-dir", str(tmp_path), "--adapter-dir", str(tmp_path),
                     "--clearance", str(tmp_path / "missing.json")],
        "score": ["score", "--records-root", str(root), "--out", str(out),
                  "--clearance", str(tmp_path / "missing.json"), "--expect-commit", HEAD],
    }[cmd]  # fmt: skip
    assert drv.main(base) == 4
    assert not out.exists()
    assert "started_nothing" in capsys.readouterr().out


def test_a_clearance_inside_the_repository_or_for_another_commit_is_not_accepted(
    tmp_path: Path,
) -> None:
    inside = ROOT / "tests" / "_clearance_probe.json"
    inside.write_text(json.dumps(valid_clearance()))
    try:
        assert drv.gate("generate", str(inside)) == [
            "clearance_file_missing_or_inside_the_repository"
        ]
    finally:
        inside.unlink()
    outside = tmp_path / "c.json"
    outside.write_text(json.dumps(valid_clearance(execution_commit=drv.head_commit())))
    assert "clearance_config_hash" in drv.gate("generate", str(outside))  # a fixture hash
    outside.write_text(
        json.dumps(
            valid_clearance(
                execution_commit=drv.head_commit(),
                eval_config_sha256=ev.sha256_file(ev.CONFIG_PATH),
                purpose="score",
            )
        )
    )
    assert "clearance_purpose" in drv.gate("generate", str(outside))
    outside.write_text("not json")
    assert drv.gate("generate", str(outside)) == ["clearance_file_not_json"]
    assert drv.gate("generate", None) == ["no_clearance_file"]


def test_the_generation_loop_keeps_order_warmups_apart_and_writes_heartbeats(
    tmp_path: Path,
) -> None:
    items = ev.model_inputs(ROWS)
    warm = ev.model_inputs(fixture_rows(1))[:2]
    seen: list[str] = []

    def request(item):
        assert set(item) == {"id", "request", "schema"}  # gold never reaches a system
        seen.append(item["id"])
        return good_request(item)

    out = tmp_path / "S0" / "run"
    m = run_gen(tmp_path, "S0", items, warm, request, Samples(), out=out)
    assert m["status"] == "completed" and m["records"] == len(ROWS) and m["warmups"] == 2
    assert m["run_id"] == RUN and m["resource_monitor"]["calls"] == 2 + 2 + len(ROWS)
    ids = [json.loads(x)["example_id"] for x in (out / "records.jsonl").read_text().splitlines()]
    assert ids == [r["id"] for r in ROWS]
    assert [
        json.loads(x)["example_id"] for x in (out / "warmup.jsonl").read_text().splitlines()
    ] == [w["id"] for w in warm]
    assert json.loads((out / "heartbeat.json").read_text())["n"] == 2 + len(ROWS)
    with pytest.raises(FileExistsError):  # a rerun needs a new directory: nothing is overwritten
        run_gen(tmp_path, "S0", items, warm, request, Samples(), out=out)


def test_the_baseline_is_taken_before_the_load_and_checked_before_and_after_it(
    tmp_path: Path,
) -> None:
    events: list[str] = []

    def loader():
        events.append("load")
        return good_request, {"load_seconds": 1.5}

    m = run_gen(tmp_path, "S0", ev.model_inputs(ROWS)[:2], [], good_request,
                Samples(events=events, need_mlx=True), need_mlx=True, loader=loader)  # fmt: skip
    assert events[:4] == ["sample", "sample", "load", "sample"]  # baseline, before, load, after
    mon = m["resource_monitor"]
    assert [t["phase"] for t in mon["trace"][:3]] == ["before_load", "after_load", "records"]
    assert m["load_seconds"] == 1.5 and mon["max_mlx_peak_gb"] == 2.0


@pytest.mark.parametrize(
    "bad",
    [
        ok_sample(power_source="Battery Power"), ok_sample(pressure_level=2),
        ok_sample(therm="performance warning"), ok_sample(rss_gb=12.0),
        ok_sample(rss_gb=float("nan")), {"_whole": {"swap_used": 0}}, {"_whole": None},
    ],
)  # fmt: skip
def test_a_bad_baseline_means_nothing_is_loaded(tmp_path: Path, bad) -> None:
    called: list[str] = []

    def loader():
        called.append("load")
        return good_request, {}

    m = run_gen(tmp_path, "S1", ev.model_inputs(ROWS), [], good_request,
                Samples({1: bad}), loader=loader)  # fmt: skip
    assert called == [] and m["status"] == "failed" and "baseline_refused" in m["failure"]
    assert m["records"] == 0


def test_a_sampler_failure_stops_the_run_and_keeps_the_partial_evidence(tmp_path: Path) -> None:
    m = run_gen(tmp_path, "S1", ev.model_inputs(ROWS), [], good_request,
                Samples({6: RuntimeError("pmset failed")}))  # fmt: skip
    assert (
        m["status"] == "failed" and "pmset failed" in m["failure"] and 0 < m["records"] < len(ROWS)
    )


@pytest.mark.parametrize(
    ("script", "needle"),
    [
        ({6: {"power_source": "Battery Power"}}, "mains power"),
        ({6: {"pressure_level": 4}}, "critical"),
        ({6: {"swap_used": 2_500_000_000}}, "swap growth"),
        ({6: {"rss_gb": 11.5}}, "rss"),
        ({6: {"therm": "CPU_Speed_Limit = 50"}}, "thermal"),
        ({6: {"rss_gb": float("inf")}}, "malformed_sample"),
        ({6: {"rss_gb": -1.0}}, "malformed_sample"),
        ({6: {"swap_used": 1.5}}, "malformed_sample"),
        ({6: {"pressure_level": 3}}, "malformed_sample"),
        ({6: {"power_source": "Mystery"}}, "malformed_sample"),
        ({6: {"therm": None}}, "malformed_sample"),
        ({6: {"_whole": None}}, "malformed_sample"),
    ],
)
def test_every_in_process_limit_stops_the_run_and_the_partial_records_stay(
    tmp_path: Path, script: dict, needle: str
) -> None:
    out = tmp_path / "run"
    m = run_gen(tmp_path, "S1", ev.model_inputs(ROWS), [], good_request, Samples(script), out=out)
    assert m["status"] == "stopped" and needle in m["stop_reason"], m["stop_reason"]
    assert 0 < m["records"] < len(ROWS)
    assert len((out / "records.jsonl").read_text().splitlines()) == m["records"]
    assert json.loads((out / "measurements.json").read_text())["status"] == "stopped"
    assert m["resource_monitor"]["trace"][-1]["n"] == m["resource_monitor"]["calls"]  # kept


def test_the_mlx_peak_is_enforced_after_the_load_and_after_every_request_warmups_included(
    tmp_path: Path,
) -> None:
    items, warm = ev.model_inputs(ROWS), ev.model_inputs(fixture_rows(1))[:2]
    asked: list[str] = []

    def request(item):
        asked.append(item["id"])
        return good_request(item)

    # call 1 baseline, 2 before the load, 3 after the load
    m = run_gen(tmp_path, "S0", items, warm, request,
                Samples({3: {"mlx_peak_gb": 10.5}}, need_mlx=True), need_mlx=True,
                out=tmp_path / "a")  # fmt: skip
    assert m["status"] == "stopped" and "after_load: mlx peak" in m["stop_reason"] and asked == []
    # call 4 is after the first warm-up
    m = run_gen(tmp_path, "S0", items, warm, request,
                Samples({4: {"mlx_peak_gb": 10.5}}, need_mlx=True), need_mlx=True,
                out=tmp_path / "b")  # fmt: skip
    assert m["status"] == "stopped" and "warmup: mlx peak" in m["stop_reason"] and m["warmups"] == 1
    assert m["records"] == 0
    # call 6 is after the first scored request
    m = run_gen(tmp_path, "S0", items, warm, request,
                Samples({6: {"mlx_peak_gb": 10.5}}, need_mlx=True), need_mlx=True,
                out=tmp_path / "c")  # fmt: skip
    assert "records: mlx peak" in m["stop_reason"] and m["records"] == 1
    # a model system must report a peak; a missing one is malformed, never skipped
    m = run_gen(tmp_path, "S0", items, warm, request,
                Samples({4: {"mlx_peak_gb": None}}, need_mlx=True), need_mlx=True,
                out=tmp_path / "d")  # fmt: skip
    assert "malformed_sample:mlx_peak_gb" in m["stop_reason"]


def test_an_unexpected_failure_is_recorded_as_failed_with_the_partial_evidence(
    tmp_path: Path,
) -> None:
    calls = {"n": 0}

    def request(item):
        calls["n"] += 1
        if calls["n"] == 4:
            raise RuntimeError("boom")
        return good_request(item)

    m = run_gen(tmp_path, "S0", ev.model_inputs(ROWS), [], request, Samples())
    assert m["status"] == "failed" and "RuntimeError" in m["failure"] and m["records"] == 3


def test_a_loader_failure_is_recorded_and_nothing_is_requested(tmp_path: Path) -> None:
    def loader():
        raise OSError("weights unreadable")

    m = run_gen(tmp_path, "S0", ev.model_inputs(ROWS), [], good_request, Samples(), loader=loader)
    assert m["status"] == "failed" and "weights unreadable" in m["failure"] and m["records"] == 0


def test_an_allocation_error_is_a_stop_and_is_recorded_not_retried(tmp_path: Path) -> None:
    router = drv.make_request("S0", lambda ri: (_ for _ in ()).throw(MemoryError("alloc")))
    m = run_gen(tmp_path, "S0", ev.model_inputs(ROWS), [], router, Samples())
    assert m["status"] == "stopped" and "allocation" in m["stop_reason"]
    rec = json.loads((tmp_path / "run" / "records.jsonl").read_text().splitlines()[0])
    assert rec["status"] == "error" and rec["error"].startswith("allocation")


def test_an_ordinary_router_error_stays_a_record_in_the_denominator(tmp_path: Path) -> None:
    router = drv.make_request("S0", lambda ri: (_ for _ in ()).throw(ValueError("bad")))
    m = run_gen(tmp_path, "S0", ev.model_inputs(ROWS), [], router, Samples())
    assert m["status"] == "completed" and m["records"] == len(ROWS)
    recs = [json.loads(x) for x in (tmp_path / "run" / "records.jsonl").read_text().splitlines()]
    assert {r["status"] for r in recs} == {"error"} and recs[0]["error"] == "ValueError"
    assert recs[0]["system"] == ev.SYSTEM_NAMES["S0"]
    assert ev.record_problems(ROWS, recs, "S0") == []


def test_the_rules_system_runs_on_model_inputs_only_and_its_records_pass_the_contract(
    tmp_path: Path,
) -> None:
    request = drv.make_request("S1", None)
    out = tmp_path / "run"
    m = run_gen(tmp_path, "S1", ev.model_inputs(ROWS), [], request, Samples(), out=out)
    assert m["status"] == "completed"
    recs = [json.loads(x) for x in (out / "records.jsonl").read_text().splitlines()]
    assert ev.record_problems(ROWS, recs, "S1") == []
    with pytest.raises(ValueError, match="only id, request and schema"):
        request({**ev.model_inputs(ROWS)[0], "gold": ROWS[0]["gold"]})


def test_the_generate_command_checks_its_arguments_before_anything_else(capsys) -> None:
    with pytest.raises(SystemExit):
        drv.main(["generate", "--system", "S0", "--run-root", "x", "--expect-commit", HEAD,
                  "--run-marker", "m"])  # fmt: skip
    assert re.search(r"--model-dir", capsys.readouterr().err)
