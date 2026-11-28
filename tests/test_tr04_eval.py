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
    return [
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
    assert "EXP-010" in b["note"] and "never run" in b["note"]
    lim = CFG["limits"]
    assert lim["total_cap_s"] >= 2 * lim["model_system_cap_s"] + lim["rules_system_cap_s"]


# ------------------------------------------------------------------------------ default deny


def valid_clearance(**over) -> dict:
    base = {
        "schema": ev.CLEARANCE_SCHEMA,
        "purpose": "generate",
        "execution_commit": HEAD,
        "eval_config_sha256": "e" * 64,
        "systems": ["S0", "S1", "S2"],
        "granted_by": {"technical_lead": "ref-a", "owner": "ref-b"},
    }
    return base | over


def clear(c, **kw) -> list[str]:
    args = {"purpose": "generate", "system": "S0", "head_commit": HEAD, "config_sha256": "e" * 64}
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
    assert "clearance_systems" in clear(valid_clearance(systems=[]))
    assert "clearance_systems" in clear(valid_clearance(systems=["S9"]))
    assert "clearance_does_not_cover:S2" in clear(valid_clearance(systems=["S0"]), system="S2")
    assert "clearance_schema" in clear(valid_clearance(schema="x"))
    for who in ("technical_lead", "owner"):
        by = {"technical_lead": "a", "owner": "b"} | {who: " "}
        assert "clearance_needs_lead_and_owner" in clear(valid_clearance(granted_by=by))
    assert "clearance_needs_lead_and_owner" in clear(valid_clearance(granted_by="both"))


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

    assert any(p.startswith("record_count") for p in probs(lambda r: r.pop()))
    assert any(p.startswith("missing_ids") for p in probs(lambda r: r.pop()))
    assert any(p.startswith("duplicate_ids") for p in probs(lambda r: r.__setitem__(1, r[0])))
    assert any(p.startswith("unknown_ids") for p in probs(lambda r: r[0].update(example_id="zz")))
    assert "out_of_order" in probs(lambda r: r.insert(0, r.pop()))
    assert any(p.startswith("wrong_system") for p in probs(lambda r: r[0].update(system="S1")))
    assert any(p.startswith("status") for p in probs(lambda r: r[0].update(status="retried")))
    assert any(
        p.startswith("ok_without_text") for p in probs(lambda r: r[0].update(raw_output=None))
    )
    assert any(p.startswith("raw_output_type") for p in probs(lambda r: r[0].update(raw_output=5)))
    assert any(p.startswith("unexpected_keys") for p in probs(lambda r: r[0].update(repaired="x")))
    assert any(
        p.startswith("finish_reason") for p in probs(lambda r: r[0].update(finish_reason="eos"))
    )
    assert any(
        p.startswith("generation_tokens")
        for p in probs(lambda r: r[0].update(generation_tokens=999))
    )
    for bad in (float("nan"), float("inf"), True, "7"):
        assert any(
            p.startswith("non_finite_elapsed_ms")
            for p in probs(lambda r, b=bad: r[0].update(elapsed_ms=b))
        )


def test_errors_and_length_stops_stay_valid_records_and_stay_in_the_denominator() -> None:
    recs = gold_records(ROWS, "S0")
    recs[0].update(status="error", raw_output=None, error="RuntimeError", elapsed_ms=10.0)
    recs[1].update(status="timeout", raw_output=None)
    recs[2].update(finish_reason="length", generation_tokens=256, raw_output='{"action":"PL')
    assert ev.record_problems(ROWS, recs, "S0") == []
    summary = ev.score_systems(ROWS, {"S0": recs}, bootstrap_reps=50)["systems"]["S0"]["scored"]
    assert summary["summary"]["n"] == len(ROWS) and summary["summary"]["status"]["timeout"] == 1
    assert summary["summary"]["primary_semantic_exact_match"]["count"] < len(ROWS) - 2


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
    assert report["requirements_met"] is True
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
    assert report["requirements_met"] is False


# ------------------------------------------------------------------------------ the driver


drv = _load("tr04_eval_driver", ROOT / "training/tr04/eval.py")


def test_importing_the_driver_loads_no_model_library() -> None:
    assert not {"mlx", "mlx.core", "mlx_lm"} & set(sys.modules)


@pytest.mark.parametrize("cmd", ["generate", "sequence", "score"])
def test_every_gated_command_refuses_without_a_clearance_and_creates_nothing(
    cmd: str, tmp_path: Path, capsys
) -> None:
    out = tmp_path / "out"
    base = {
        "generate": ["generate", "--system", "S1", "--out", str(out), "--expect-commit", HEAD],
        "sequence": ["sequence", "--out", str(out), "--expect-commit", HEAD,
                     "--model-dir", str(tmp_path), "--adapter-dir", str(tmp_path),
                     "--clearance", str(tmp_path / "missing.json")],
        "score": ["score", "--records-root", str(tmp_path), "--out", str(out),
                  "--clearance", str(tmp_path / "missing.json")],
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
        assert drv.gate("generate", "S1", str(inside)) == [
            "clearance_file_missing_or_inside_the_repository"
        ]
    finally:
        inside.unlink()
    outside = tmp_path / "c.json"
    outside.write_text(json.dumps(valid_clearance(execution_commit=drv.head_commit())))
    got = drv.gate("generate", "S1", str(outside))
    assert "clearance_config_hash" in got  # a fixture hash is not the real config hash
    outside.write_text(
        json.dumps(
            valid_clearance(
                execution_commit=drv.head_commit(),
                eval_config_sha256=ev.sha256_file(ev.CONFIG_PATH),
                purpose="score",
            )
        )
    )
    assert drv.gate("generate", "S1", str(outside)) == ["clearance_purpose"]


def fake_sampler(battery_after: int | None = None):
    n = {"i": 0}

    def sample() -> dict:
        n["i"] += 1
        on_battery = battery_after is not None and n["i"] > battery_after
        return {"swap_used": 0, "pressure_level": 1,
                "power_source": "Battery Power" if on_battery else "AC Power"}  # fmt: skip

    return sample


def test_the_generation_loop_keeps_order_warmups_apart_and_writes_heartbeats(
    tmp_path: Path,
) -> None:
    items = ev.model_inputs(ROWS)
    warm = ev.model_inputs(fixture_rows(1))[:2]
    seen: list[str] = []

    def request(item):
        assert set(item) == {"id", "request", "schema"}  # gold never reaches a system
        seen.append(item["id"])
        return {"example_id": item["id"], "system": "x", "status": "ok", "raw_output": "{}",
                "elapsed_ms": 1.0, "generation_tps": 30.0}  # fmt: skip

    out = tmp_path / "S0" / "run"
    m = drv.run_generation("S0", items, warm, out, request, fake_sampler())
    assert m["status"] == "completed" and m["records"] == len(ROWS) and m["warmups"] == 2
    ids = [json.loads(x)["example_id"] for x in (out / "records.jsonl").read_text().splitlines()]
    assert ids == [r["id"] for r in ROWS]
    assert [
        json.loads(x)["example_id"] for x in (out / "warmup.jsonl").read_text().splitlines()
    ] == [w["id"] for w in warm]
    assert json.loads((out / "heartbeat.json").read_text())["n"] == len(ROWS)
    with pytest.raises(FileExistsError):  # a rerun needs a new directory: nothing is overwritten
        drv.run_generation("S0", items, warm, out, request, fake_sampler())


def test_a_stop_rule_ends_the_run_and_the_partial_records_stay(tmp_path: Path) -> None:
    items = ev.model_inputs(ROWS)

    def request(item):
        return {"example_id": item["id"], "system": "x", "status": "ok", "raw_output": "{}",
                "elapsed_ms": 1.0, "generation_tps": 30.0}  # fmt: skip

    out = tmp_path / "run"
    m = drv.run_generation("S0", items, [], out, request, fake_sampler(battery_after=5))
    assert m["status"] == "stopped" and "mains power" in m["stop_reason"]
    assert 0 < m["records"] < len(ROWS)
    lines = (out / "records.jsonl").read_text().splitlines()
    assert len(lines) == m["records"]
    assert json.loads((out / "measurements.json").read_text())["status"] == "stopped"


def test_an_unexpected_failure_is_recorded_as_failed_with_the_partial_evidence(
    tmp_path: Path,
) -> None:
    items = ev.model_inputs(ROWS)
    calls = {"n": 0}

    def request(item):
        calls["n"] += 1
        if calls["n"] == 4:
            raise RuntimeError("boom")
        return {"example_id": item["id"], "system": "x", "status": "ok", "raw_output": "{}",
                "elapsed_ms": 1.0, "generation_tps": 30.0}  # fmt: skip

    m = drv.run_generation("S0", items, [], tmp_path / "run", request, fake_sampler())
    assert m["status"] == "failed" and "RuntimeError" in m["failure"] and m["records"] == 3


def test_an_allocation_error_is_a_stop_and_is_recorded_not_retried(tmp_path: Path) -> None:
    router = drv.make_request("S0", lambda ri: (_ for _ in ()).throw(MemoryError("alloc")))
    items = ev.model_inputs(ROWS)
    m = drv.run_generation("S0", items, [], tmp_path / "run", router, fake_sampler())
    assert m["status"] == "stopped" and "allocation" in m["stop_reason"]
    rec = json.loads((tmp_path / "run" / "records.jsonl").read_text().splitlines()[0])
    assert rec["status"] == "error" and rec["error"].startswith("allocation")


def test_an_ordinary_router_error_stays_a_record_in_the_denominator(tmp_path: Path) -> None:
    router = drv.make_request("S0", lambda ri: (_ for _ in ()).throw(ValueError("bad")))
    m = drv.run_generation(
        "S0", ev.model_inputs(ROWS), [], tmp_path / "run", router, fake_sampler()
    )
    assert m["status"] == "completed" and m["records"] == len(ROWS)
    recs = [json.loads(x) for x in (tmp_path / "run" / "records.jsonl").read_text().splitlines()]
    assert {r["status"] for r in recs} == {"error"} and recs[0]["error"] == "ValueError"
    assert recs[0]["system"] == ev.SYSTEM_NAMES["S0"]


def test_the_rules_system_runs_on_model_inputs_only_and_its_records_pass_the_contract(
    tmp_path: Path,
) -> None:
    request = drv.make_request("S1", None)
    out = tmp_path / "run"
    m = drv.run_generation("S1", ev.model_inputs(ROWS), [], out, request, fake_sampler())
    assert m["status"] == "completed"
    recs = [json.loads(x) for x in (out / "records.jsonl").read_text().splitlines()]
    assert ev.record_problems(ROWS, recs, "S1") == []
    with pytest.raises(ValueError, match="only id, request and schema"):
        request({**ev.model_inputs(ROWS)[0], "gold": ROWS[0]["gold"]})


def test_the_generate_command_checks_its_arguments_before_anything_else(capsys) -> None:
    with pytest.raises(SystemExit):
        drv.main(["generate", "--system", "S0", "--out", "x", "--expect-commit", HEAD])
    assert re.search(r"--model-dir", capsys.readouterr().err)
