"""EXP-TR04 held-out evaluation: resource monitor, run binding, raw manifest, score gate, sequence.

PREPARATION TESTS ONLY. No model, no MLX, no real held-out record. Everything runs on **synthetic
fixture rows** (corpus validation rows, disjoint from the held-out set), scripted samples and
fake children; the full ``sequence`` and ``score`` flows run in-process on those fixtures.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import math
import os
import sys
from pathlib import Path

import pytest

from axbench_tr import tr04
from axbench_tr import tr04_eval as ev
from axbench_tr import tr04_eval_run as run

ROOT = Path(__file__).resolve().parents[1]
CFG = ev.load_config()
CONFIG_SHA = ev.sha256_file(ev.CONFIG_PATH)
HEAD = "c" * 40  # the patched "checked out head" of the scoring / sequence code
GEN = "b" * 40  # the generation commit recorded in the raw evidence
RUN_ID = "run-2026-fixture-01"
THERM_OK = (
    "No thermal warning level has been recorded; "
    "No performance warning level has been recorded; No CPU power status has been recorded"
)
SYS_ORDER = ["S1", "S0", "S2"]


def _load(name: str, path: Path):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


drv = _load("tr04_eval_driver", ROOT / "training/tr04/eval.py")


def fixture_rows() -> list[dict]:
    val = tr04.load()[1]
    out: list[dict] = []
    for action in ("PLAN", "CLARIFY", "REJECT"):
        out += [r for r in val if r["gold"]["action"] == action][:6]
    return out


ROWS = fixture_rows()


def gold_records(rows, system: str) -> list[dict]:
    recs = [
        {
            "example_id": r["id"], "system": ev.SYSTEM_NAMES[system], "status": "ok",
            "raw_output": json.dumps(r["gold"], ensure_ascii=False, separators=(",", ":")),
            "elapsed_ms": 1500.0, "prompt_tokens": 400, "generation_tokens": 60,
            "finish_reason": "stop", "generation_tps": 40.0, "prompt_tps": 400.0,
        }
        for r in rows
    ]  # fmt: skip
    if system == "S1":
        for rec in recs:
            for k in ("prompt_tokens", "generation_tokens", "finish_reason", "generation_tps",
                      "prompt_tps"):  # fmt: skip
                del rec[k]
    return recs


# ------------------------------------------------------------------------------ monitor


def raw_os(**over) -> dict:
    return {
        "kind": "os", "t": 1.0, "rss_gb": 2.0, "swap_used_gb": 0.5, "pressure_level": 1,
        "on_battery": False, "therm": "",
    } | over  # fmt: skip


def test_the_monitor_sample_converts_gb_and_bytes_once_and_strictly() -> None:
    s = run.monitor_sample(raw_os(swap_used_gb=1.5), mlx_peak_bytes=6.197e9, need_mlx=True)
    assert s["swap_used"] == 1_500_000_000 and s["mlx_peak_gb"] == pytest.approx(6.197)
    assert s["power_source"] == "AC Power" and s["rss_gb"] == 2.0
    assert (
        run.monitor_sample(raw_os(on_battery=True), mlx_peak_bytes=None, need_mlx=False)[
            "power_source"
        ]
        == "Battery Power"
    )
    assert run.monitor_sample(raw_os(), mlx_peak_bytes=None, need_mlx=False)["mlx_peak_gb"] is None
    for bad_raw in (None, {}, raw_os(rss_gb=None), raw_os(rss_gb=float("nan")),
                    raw_os(swap_used_gb=-1.0), raw_os(pressure_level=3), raw_os(therm=None),
                    raw_os(on_battery=1)):  # fmt: skip
        with pytest.raises(ValueError, match="malformed_os_sample"):
            run.monitor_sample(bad_raw, mlx_peak_bytes=1.0, need_mlx=True)
    for bad_peak in (None, float("nan"), -1.0, True, "6e9"):
        with pytest.raises(ValueError, match="malformed_mlx_peak"):
            run.monitor_sample(raw_os(), mlx_peak_bytes=bad_peak, need_mlx=True)


def mon(**kw) -> run.EvalMonitor:
    base = run.monitor_sample(raw_os(rss_gb=1.0, swap_used_gb=0.0), mlx_peak_bytes=0.0,
                              need_mlx=True)  # fmt: skip
    return run.EvalMonitor(baseline=base, thermal_problems=lambda t: [] if t == "" else ["x"], **kw)


def sample(**over) -> dict:
    return run.monitor_sample(raw_os(**over), mlx_peak_bytes=over.pop("peak", 3e9), need_mlx=True)


def test_the_monitor_enforces_rss_and_mlx_peak_and_keeps_a_trace() -> None:
    m = mon()
    assert m.check("after_load", sample(rss_gb=5.0)) is None
    assert m.check("records", sample(rss_gb=10.9)) is None
    assert m.max_rss_gb == 10.9 and m.max_mlx_peak_gb == pytest.approx(3.0)
    assert (m.check("records", sample(rss_gb=11.1)) or "").startswith("records: rss 11.10 GB")
    assert m.check("records", sample(rss_gb=1.0)) == m.stopped  # a stop is final
    assert [t["phase"] for t in m.trace] == ["after_load", "records", "records"]
    s = m.summary()
    assert s["max_rss_gb"] == 11.1 and s["calls"] == 3 and s["limits"]["mlx_peak_gb"] == 10.0
    m = mon()
    over = run.monitor_sample(raw_os(rss_gb=1.0), mlx_peak_bytes=10.5e9, need_mlx=True)
    assert "mlx peak 10.50 GB above 10.00 GB" in m.check("after_load", over)
    # GB mistaken for bytes would never trip the limit: the conversion is what makes it work
    assert run.monitor_sample(raw_os(), mlx_peak_bytes=10.5, need_mlx=True)["mlx_peak_gb"] < 1e-6


def test_the_monitor_refuses_a_sample_that_is_not_the_agreed_shape() -> None:
    for bad in (None, {}, sample() | {"swap_used": 1.5}, sample() | {"mlx_peak_gb": None},
                sample() | {"rss_gb": math.inf}, sample() | {"power_source": "?"},
                sample() | {"pressure_level": True}):  # fmt: skip
        m = mon()
        assert "malformed_sample" in (m.check("records", bad) or "")
        assert m.trace[-1].get("malformed")
    m = mon(need_mlx=False)
    assert "mlx_peak_gb_without_mlx" in m.check("records", sample())  # a peak with no model


def test_baseline_problems_name_every_unclean_start() -> None:
    def probs(**over):
        base = run.monitor_sample(raw_os(**over), mlx_peak_bytes=0.0, need_mlx=True)
        return run.baseline_problems(base, need_mlx=True, rss_gb=11.0,
                                     thermal_problems=lambda t: [] if t == "" else [t])  # fmt: skip

    assert probs() == []
    assert probs(on_battery=True) == ["baseline_not_on_ac_power"]
    assert probs(pressure_level=2) == ["baseline_memory_pressure:2"]
    assert probs(rss_gb=12.0) == ["baseline_rss_above_limit"]
    assert probs(therm="performance warning")[0].startswith("baseline_thermal")
    none = run.baseline_problems(None, need_mlx=True, rss_gb=11.0, thermal_problems=lambda t: [])
    assert none == ["baseline_malformed:not_an_object"]


# ------------------------------------------------------------------------------ binding


def binding_args(root: Path, system: str = "S1", **over) -> tuple[dict, dict, dict]:
    binding = run.make_binding(
        run_id=RUN_ID, system=system, position=SYS_ORDER.index(system), commit=HEAD,
        config_sha256=CONFIG_SHA, token="tok-123", supervisor_pid=4321,
        marker=f"tr04eval-{RUN_ID}-{system}", sequence=SYS_ORDER,
    )  # fmt: skip
    record = run.make_run_record(run_id=RUN_ID, commit=HEAD, config_sha256=CONFIG_SHA,
                                 sequence=SYS_ORDER, supervisor_pid=4321)  # fmt: skip
    kw = {
        "system": system, "token": "tok-123", "parent_pid": 4321, "commit": HEAD,
        "config_sha256": CONFIG_SHA, "sequence": SYS_ORDER,
        "argv_marker": f"tr04eval-{RUN_ID}-{system}", "root": root,
    } | over  # fmt: skip
    return binding, record, kw


def test_a_matching_binding_starts_and_every_deviation_is_refused(tmp_path: Path) -> None:
    b, r, kw = binding_args(tmp_path)
    assert run.binding_problems(b, r, **kw) == []

    def probs(binding=None, record=None, **over) -> list[str]:
        b2, r2, kw2 = binding_args(tmp_path, **over)
        return run.binding_problems(binding or b2, record or r2, **kw2)

    assert "bind_token_missing_or_wrong" in probs(token="other")
    assert "bind_token_missing_or_wrong" in probs(token=None)
    assert "not_started_by_the_supervisor_of_this_run" in probs(parent_pid=1)
    assert "run_marker_missing_or_wrong" in probs(argv_marker="x")
    assert "run_marker_missing_or_wrong" in probs(argv_marker=None)
    assert "binding_for_another_system" in run.binding_problems(b, r, **{**kw, "system": "S0"})
    assert "binding_commit_is_not_the_checked_out_head" in probs(commit="d" * 40)
    assert "binding_config_hash" in probs(config_sha256="e" * 64)
    assert "sequence_differs_from_the_frozen_order" in probs(sequence=["S0", "S1", "S2"])
    assert "run_id_differs_from_the_run_record" in probs(record={**r, "run_id": "other-run-0001"})
    assert "run_id_format" in probs(binding={**b, "run_id": "x"}, record={**r, "run_id": "x"})
    assert "position_differs_from_the_frozen_order" in probs(binding={**b, "position": 2})
    assert "binding_schema" in probs(binding={**b, "schema": "x"})
    assert run.binding_problems(None, r, **kw) == ["binding_or_run_record_missing_or_malformed"]
    assert run.binding_problems(b, "x", **kw) == ["binding_or_run_record_missing_or_malformed"]


def test_the_order_is_explicit_and_a_binding_is_spent_once(tmp_path: Path) -> None:
    b, r, kw = binding_args(tmp_path, system="S0")
    assert "predecessor_not_finished:S1" in run.binding_problems(b, r, **kw)  # S1 has not run
    s1 = tmp_path / "S1"
    (s1 / "watchdog").mkdir(parents=True)
    (s1 / "run").mkdir()
    (s1 / "watchdog" / "WATCHDOG_RESULT.json").write_text(
        json.dumps({"stopped": False, "child_exit_code": 0})
    )
    (s1 / "run" / "measurements.json").write_text(json.dumps({"status": "completed"}))
    assert run.binding_problems(b, r, **kw) == []
    (s1 / "watchdog" / "WATCHDOG_RESULT.json").write_text(
        json.dumps({"stopped": True, "child_exit_code": 0})
    )
    assert "predecessor_not_clean:S1" in run.binding_problems(b, r, **kw)
    (s1 / "watchdog" / "WATCHDOG_RESULT.json").write_text(
        json.dumps({"stopped": False, "child_exit_code": 0})
    )
    (s1 / "run" / "measurements.json").write_text(json.dumps({"status": "stopped"}))
    assert "predecessor_not_completed:S1" in run.binding_problems(b, r, **kw)
    (s1 / "run" / "measurements.json").write_text(json.dumps({"status": "completed"}))
    (tmp_path / "S2" / "run").mkdir(parents=True)  # a later system must not have started
    assert "run_directory_already_exists:S2" in run.binding_problems(b, r, **kw)
    d = tmp_path / "S0"
    d.mkdir()
    assert run.consume_binding(d) == []
    assert run.consume_binding(d) == ["binding_already_consumed"]  # one shot
    assert "binding_already_consumed:S0" in run.binding_problems(b, r, **kw)


# ------------------------------------------------------------------------------ raw evidence


def context(**over) -> run.RunContext:
    args = {"cfg": CFG, "rows": ROWS, "run_id": RUN_ID, "commit": GEN, "config_sha256": CONFIG_SHA}
    return run.RunContext(**(args | over))


def monitor_summary(system: str, calls: int) -> dict:
    need = system != "S1"

    def peak(v):
        return v if need else None

    trace = [
        {"phase": "before_load", "n": 1, "rss_gb": 1.0, "mlx_peak_gb": peak(0.0)},
        {"phase": "after_load", "n": 2, "rss_gb": 3.0, "mlx_peak_gb": peak(2.0)},
    ]
    trace += [
        {"phase": "warmup" if i < 3 else "records", "n": 3 + i, "rss_gb": 3.0,
         "mlx_peak_gb": 3.0 if need else None}
        for i in range(calls - 2)
    ]  # fmt: skip
    return {
        "stopped": None, "calls": calls, "trace": trace, "max_rss_gb": 3.0,
        "max_mlx_peak_gb": 3.0 if need else None, "max_cumulative_swap_growth_bytes": 0,
        "max_pressure_level": 1,
    }  # fmt: skip


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def write_jsonl(path: Path, recs) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in recs), encoding="utf-8")


def build_tree(root: Path, ctx: run.RunContext | None = None) -> dict:
    """A complete synthetic raw-evidence tree exactly as the sequence would leave it."""
    ctx = ctx or context()
    write_json(root / "RUN.json", run.make_run_record(
        run_id=RUN_ID, commit=GEN, config_sha256=CONFIG_SHA, sequence=SYS_ORDER, supervisor_pid=7,
    ))  # fmt: skip
    results = {}
    warm_ids = CFG["warmup"]["ids"]
    for pos, s in enumerate(SYS_ORDER):
        d = root / s
        write_json(d / "binding.json", run.make_binding(
            run_id=RUN_ID, system=s, position=pos, commit=GEN, config_sha256=CONFIG_SHA,
            token="t", supervisor_pid=7, marker=f"tr04eval-{RUN_ID}-{s}", sequence=SYS_ORDER,
        ))  # fmt: skip
        (d / "binding.consumed").write_text("{}\n")
        write_jsonl(d / "run" / "records.jsonl", gold_records(ROWS, s))
        warm = gold_records(ROWS[:3], s)
        for rec, wid in zip(warm, warm_ids, strict=True):
            rec["example_id"] = wid
        write_jsonl(d / "run" / "warmup.jsonl", warm)
        write_json(d / "run" / "heartbeat.json", {"n": 3 + len(ROWS), "phase": "records"})
        write_json(d / "run" / "measurements.json", {
            **run.expected_measurement_identity(ctx, s), "status": "completed",
            "stop_reason": None, "failure": None, "records": len(ROWS), "warmups": 3,
            "seconds": 12.5, "load_seconds": 1.0,
            "resource_monitor": monitor_summary(s, 2 + 3 + len(ROWS)),
        })  # fmt: skip
        results[s] = {
            "version": "axbench-tr.tr04-eval-watch/0.2", "stopped": False, "reason": None,
            "first_reason": None, "launched": True, "child_exit_code": 0, "polls": 4,
            "elapsed_s": 13.0, "last_heartbeat": 3 + len(ROWS), "last_sample": None,
            "survivors_found": 0, "survivors_remaining": 0, "kill_errors": [],
        }  # fmt: skip
        write_json(d / "watchdog" / "WATCHDOG_RESULT.json", results[s])
        (d / "watchdog" / "watchdog.jsonl").write_text('{"kind": "baseline"}\n')
    write_json(root / "SEQUENCE_RESULT.json", {"sequence": SYS_ORDER, "results": results})
    write_json(root / "RAW_MANIFEST.json", run.build_manifest(root, ctx, results))
    return results


def rebuild(root: Path, ctx: run.RunContext | None = None) -> None:
    """What an adversary who also rewrites the manifest would do: new hashes, same content."""
    ctx = ctx or context()
    (root / "RAW_MANIFEST.json").unlink()
    results = json.loads((root / "SEQUENCE_RESULT.json").read_text())["results"]
    write_json(root / "RAW_MANIFEST.json", run.build_manifest(root, ctx, results))


def verify(root: Path, ctx: run.RunContext | None = None) -> list[str]:
    manifest = json.loads((root / "RAW_MANIFEST.json").read_text())
    return run.manifest_problems(root, manifest, ctx or context())


def test_a_complete_synthetic_run_verifies_and_the_manifest_names_everything(
    tmp_path: Path,
) -> None:
    build_tree(tmp_path)
    assert verify(tmp_path) == []
    m = json.loads((tmp_path / "RAW_MANIFEST.json").read_text())
    assert m["run_id"] == RUN_ID and m["execution_commit"] == GEN
    assert m["eval_config_sha256"] == CONFIG_SHA and m["sequence"] == SYS_ORDER
    assert m["heldout"]["files_sha256"] == CFG["heldout"]["files_sha256"]
    assert m["model"]["files"] == {k: v["sha256"] for k, v in CFG["base_model"]["files"].items()}
    assert m["adapter"]["adapter_sha256"] == CFG["provenance"]["adapter_sha256"]
    assert m["decoding"] == CFG["decoding"] and m["prompt"]["version"] == "axiom.prompt/1"
    for s in SYS_ORDER:
        for rel in ("run/records.jsonl", "run/warmup.jsonl", "run/measurements.json",
                    "watchdog/WATCHDOG_RESULT.json", "watchdog/watchdog.jsonl",
                    "binding.json"):  # fmt: skip
            assert f"{s}/{rel}" in m["files_sha256"]
        assert m["systems"][s]["records"] == len(ROWS)
    assert "SEQUENCE_RESULT.json" in m["files_sha256"] and "RUN.json" in m["files_sha256"]
    assert "RAW_MANIFEST.json" not in m["files_sha256"]
    assert (
        m["systems"]["S2"]["max_mlx_peak_gb"] == 3.0
        and m["systems"]["S1"]["max_mlx_peak_gb"] is None
    )


@pytest.mark.parametrize("victim", ["S1/run/records.jsonl", "S0/run/measurements.json",
                                    "S2/watchdog/WATCHDOG_RESULT.json", "SEQUENCE_RESULT.json",
                                    "RUN.json", "S0/binding.json"])  # fmt: skip
def test_an_edited_file_is_refused_by_its_hash(tmp_path: Path, victim: str) -> None:
    build_tree(tmp_path)
    f = tmp_path / victim
    f.write_bytes(f.read_bytes() + b" ")
    assert any(p.startswith(f"file_hash_differs:{victim}") for p in verify(tmp_path))


def test_swapped_missing_and_extra_files_are_refused(tmp_path: Path) -> None:
    build_tree(tmp_path)
    a, b = tmp_path / "S0/run/records.jsonl", tmp_path / "S2/run/records.jsonl"
    ta, tb = a.read_bytes(), b.read_bytes()
    a.write_bytes(tb)
    b.write_bytes(ta)  # records of another system under this system's name
    assert any(p.startswith("file_hash_differs") for p in verify(tmp_path))
    a.write_bytes(ta)
    b.write_bytes(tb)
    assert verify(tmp_path) == []
    (tmp_path / "S0/run/records.jsonl").unlink()
    assert any(p.startswith("files_differ_from_the_manifest") for p in verify(tmp_path))
    a.write_bytes(ta)
    (tmp_path / "S1/run/extra.jsonl").write_text("{}")
    assert any(p.startswith("files_differ_from_the_manifest") for p in verify(tmp_path))


def test_identity_is_bound_to_the_run_the_commit_the_config_and_the_pins(tmp_path: Path) -> None:
    build_tree(tmp_path)
    got = verify(tmp_path, context(run_id="another-run-0001"))
    assert "manifest_run_id" in got
    assert "manifest_execution_commit" in verify(tmp_path, context(commit="d" * 40))
    assert "manifest_eval_config_sha256" in verify(tmp_path, context(config_sha256="e" * 64))
    path = tmp_path / "RAW_MANIFEST.json"
    manifest = json.loads(path.read_text())
    for key, val, name in (("heldout", {"rows": 1}, "manifest_heldout_pins"),
                           ("model", {}, "manifest_model_pins"),
                           ("prompt", {}, "manifest_prompt"),
                           ("decoding", {}, "manifest_decoding"),
                           ("adapter", {}, "manifest_adapter"),
                           ("schema", "x", "manifest_schema"),
                           ("sequence", ["S0"], "manifest_sequence")):  # fmt: skip
        got = run.manifest_problems(tmp_path, {**manifest, key: val}, context())
        assert name in got, (key, got)
    assert run.manifest_problems(tmp_path, [], context()) == ["manifest_not_an_object"]
    bad_hash = {**manifest, "files_sha256": {**manifest["files_sha256"], "RUN.json": "zz"}}
    assert run.manifest_problems(tmp_path, bad_hash, context()) == [
        *run.manifest_problems(tmp_path, {**manifest, "files_sha256": bad_hash["files_sha256"]},
                               context())[:0],
        "manifest_file_hashes_malformed",
    ]  # fmt: skip


def edit(path: Path, fn) -> None:
    obj = json.loads(path.read_text())
    fn(obj)
    write_json(path, obj)


def edit_records(path: Path, fn) -> None:
    recs = [json.loads(x) for x in path.read_text().splitlines()]
    fn(recs)
    write_jsonl(path, recs)


MUTATIONS = {
    "run_not_completed": ("S0/run/measurements.json", lambda m: m.update(status="stopped")),
    "measurements_run_id": ("S0/run/measurements.json", lambda m: m.update(run_id="x")),
    "measurements_execution_commit": (
        "S1/run/measurements.json",
        lambda m: m.update(execution_commit="d" * 40),
    ),
    "measurements_eval_config_sha256": (
        "S1/run/measurements.json",
        lambda m: m.update(eval_config_sha256="e" * 64),
    ),
    "measurements_model_verified": (
        "S2/run/measurements.json",
        lambda m: m.update(model_verified=False),
    ),
    "measurements_adapter_verified": (
        "S2/run/measurements.json",
        lambda m: m.update(adapter_verified=False),
    ),
    "measurements_packages_verified": (
        "S0/run/measurements.json",
        lambda m: m.update(packages_verified=False),
    ),
    "measurement_counts_differ_from_files": (
        "S0/run/measurements.json",
        lambda m: m.update(records=17),
    ),
    "measurement_seconds": ("S0/run/measurements.json", lambda m: m.update(seconds=-1.0)),
    "resource_monitor_stopped": (
        "S2/run/measurements.json",
        lambda m: m["resource_monitor"].update(stopped="x"),
    ),
    "rss_above_limit_or_not_measured": (
        "S2/run/measurements.json",
        lambda m: m["resource_monitor"].update(max_rss_gb=11.5),
    ),
    "mlx_peak_above_limit_or_not_measured": (
        "S0/run/measurements.json",
        lambda m: m["resource_monitor"].update(max_mlx_peak_gb=10.5),
    ),
    "swap_growth_above_limit_or_not_measured": (
        "S0/run/measurements.json",
        lambda m: m["resource_monitor"].update(max_cumulative_swap_growth_bytes=3e9),
    ),
    "memory_pressure_critical_or_not_measured": (
        "S0/run/measurements.json",
        lambda m: m["resource_monitor"].update(max_pressure_level=4),
    ),
    "resource_trace_incomplete": (
        "S1/run/measurements.json",
        lambda m: m["resource_monitor"].update(calls=5),
    ),
    "resource_trace_length": (
        "S1/run/measurements.json",
        lambda m: m["resource_monitor"]["trace"].pop(),
    ),
    "resource_trace_not_around_the_load": (
        "S1/run/measurements.json",
        lambda m: m["resource_monitor"]["trace"][0].update(phase="records"),
    ),
    "resource_monitor_missing": (
        "S1/run/measurements.json",
        lambda m: m.update(resource_monitor=None),
    ),
    "heartbeat_count_differs_from_the_requests": ("S0/run/heartbeat.json", lambda m: m.update(n=3)),
    "watchdog_stopped": (
        "S1/watchdog/WATCHDOG_RESULT.json",
        lambda m: m.update(stopped=True, reason="child_silent"),
    ),
    "watchdog_child_not_cleanly_exited": (
        "S1/watchdog/WATCHDOG_RESULT.json",
        lambda m: m.update(child_exit_code=1),
    ),
    "watchdog_survivors": (
        "S0/watchdog/WATCHDOG_RESULT.json",
        lambda m: m.update(survivors_found=1),
    ),
    "watchdog_kill_errors": (
        "S0/watchdog/WATCHDOG_RESULT.json",
        lambda m: m.update(kill_errors=["kill_failed:1:PermissionError"]),
    ),
    "watchdog_version": ("S0/watchdog/WATCHDOG_RESULT.json", lambda m: m.update(version="0.1")),
    "sequence_result_not_clean:S2": (
        "SEQUENCE_RESULT.json",
        lambda m: m["results"]["S2"].update(child_exit_code=2),
    ),
    "run_record_identity": ("RUN.json", lambda m: m.update(run_id="another-run-0001")),
    "binding_identity": ("S2/binding.json", lambda m: m.update(run_id="another-run-0001")),
}


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_a_content_defect_is_refused_even_when_the_manifest_is_regenerated(
    tmp_path: Path, name: str
) -> None:
    """Hashes alone are not enough: a fake completion with a fresh manifest still fails."""
    build_tree(tmp_path)
    rel, fn = MUTATIONS[name]
    edit(tmp_path / rel, fn)
    rebuild(tmp_path)
    got = verify(tmp_path)
    assert any(name in p for p in got), (name, got)


def test_record_and_warmup_defects_are_refused_with_a_regenerated_manifest(tmp_path: Path) -> None:
    def case(rel: str, fn, needle: str) -> None:
        d = tmp_path / needle.replace(":", "_")
        build_tree(d)
        edit_records(d / rel, fn)
        rebuild(d)
        assert any(needle in p for p in verify(d)), (needle, verify(d))

    case("S0/run/records.jsonl", lambda r: r.pop(), "record_count")
    case("S0/run/records.jsonl", lambda r: r.reverse(), "out_of_order")
    case("S0/run/records.jsonl", lambda r: r[0].update(elapsed_ms=-4.0), "bad_elapsed_ms")
    case("S2/run/records.jsonl", lambda r: r[1].update(generation_tokens=60.5), "bad_generation")
    case("S2/run/records.jsonl", lambda r: r[1].update(system="x"), "wrong_system")
    case("S0/run/warmup.jsonl", lambda r: r[0].update(example_id="zz"), "warmup_ids_differ")
    case("S0/run/warmup.jsonl", lambda r: r.pop(), "warmup:record_count")


def test_a_missing_required_file_is_refused(tmp_path: Path) -> None:
    for rel in ("S0/binding.consumed", "S2/run/heartbeat.json", "S1/watchdog/watchdog.jsonl"):
        d = tmp_path / rel.replace("/", "_")
        build_tree(d)
        (d / rel).unlink()
        rebuild(d)
        assert any("missing" in p and rel.split("/", 1)[1] in p for p in verify(d)), rel


def test_a_system_that_never_ran_leaves_no_complete_manifest(tmp_path: Path) -> None:
    build_tree(tmp_path)
    (tmp_path / "S2" / "run" / "records.jsonl").unlink()
    rebuild(tmp_path)
    assert any("S2" in p for p in verify(tmp_path))


# ------------------------------------------------------------------------------ the score gate


class Env:
    """A synthetic raw tree, a scoring clearance, and the driver patched to fixtures."""

    def __init__(self, tmp_path: Path, monkeypatch) -> None:
        self.raw, self.out = tmp_path / "raw", tmp_path / "score.json"
        self.raw.mkdir()
        build_tree(self.raw)
        self.clearance_path = tmp_path / "clearance.json"
        monkeypatch.setattr(drv, "head_commit", lambda: HEAD)
        monkeypatch.setattr(drv.tr02, "verify_clean_tree", lambda commit, repo: [])
        monkeypatch.setattr(drv, "_static_problems", lambda cfg: {})
        monkeypatch.setattr(drv.ho, "load_rows", lambda: ROWS)
        self.write_clearance()

    def manifest_sha(self) -> str:
        return ev.sha256_file(self.raw / "RAW_MANIFEST.json")

    def write_clearance(self, **over) -> None:
        c = {
            "schema": ev.CLEARANCE_SCHEMA, "purpose": "score", "execution_commit": HEAD,
            "eval_config_sha256": CONFIG_SHA, "systems": ["S0", "S1", "S2"], "run_id": RUN_ID,
            "raw_manifest_sha256": self.manifest_sha(), "generation_commit": GEN,
            "granted_by": {"technical_lead": "lead-ref", "owner": "owner-ref"},
            "authorization_refs": {"technical_lead": "ref-1", "owner": "ref-2"},
        } | over  # fmt: skip
        self.clearance_path.write_text(json.dumps(c))

    def score(self) -> int:
        args = ["score", "--records-root", str(self.raw), "--out", str(self.out)]
        args += ["--clearance", str(self.clearance_path), "--expect-commit", HEAD]
        return drv.main(args)


@pytest.fixture
def env(tmp_path: Path, monkeypatch) -> Env:
    return Env(tmp_path, monkeypatch)


def last_json(text: str) -> dict:
    """The final pretty-printed object of a command's output (children print a line before it)."""
    return json.loads(text[text.index('{\n "completed"') :])


def refused(capsys) -> list[str]:
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["started_nothing"] is True
    return out["refused"]


def test_scoring_runs_only_on_verified_raw_evidence_and_records_its_identity(
    env: Env, capsys
) -> None:
    assert env.score() == 0
    report = json.loads(env.out.read_text())
    assert report["status"] == "requirements_met" and report["requirements_met"] is True
    assert report["identity"] == {
        "run_id": RUN_ID, "raw_manifest_sha256": env.manifest_sha(), "generation_commit": GEN,
        "scoring_commit": HEAD, "eval_config_sha256": CONFIG_SHA,
        "systems": ["S0", "S1", "S2"], "clearance_purpose": "score",
    }  # fmt: skip
    assert set(report["systems"]) == {"S0", "S1", "S2"}
    assert env.score() == 4  # no prior scoring output may exist: the second attempt is refused
    assert "out_not_new_or_in_repo" in refused(capsys)


@pytest.mark.parametrize(
    ("over", "needle"),
    [
        ({"raw_manifest_sha256": "f" * 64}, "clearance_raw_manifest_differs"),
        ({"generation_commit": "d" * 40}, "clearance_generation_commit_differs"),
        ({"run_id": "another-run-0001"}, "clearance_run_id_differs"),
        ({"systems": ["S0", "S1"]}, "clearance_systems_must_be_exactly_S0_S1_S2"),
        ({"purpose": "generate"}, "clearance_purpose"),
        ({"eval_config_sha256": "e" * 64}, "clearance_config_hash"),
        ({"execution_commit": "d" * 40}, "clearance_commit_is_not_the_checked_out_head"),
        ({"authorization_refs": {"technical_lead": "x"}}, "clearance_needs_lead_and_owner"),
    ],
)
def test_a_clearance_that_does_not_name_this_evidence_is_refused_and_nothing_is_written(
    env: Env, capsys, over: dict, needle: str
) -> None:
    env.write_clearance(**over)
    assert env.score() == 4
    assert any(needle in p for p in refused(capsys))
    assert not env.out.exists()


def test_scoring_refuses_edited_swapped_or_extra_evidence_even_with_a_valid_clearance(
    env: Env, capsys
) -> None:
    f = env.raw / "S2" / "run" / "records.jsonl"
    original = f.read_bytes()
    f.write_bytes(original.replace(b'"status": "ok"', b'"status": "ok" ', 1))  # one byte more
    assert env.score() == 4
    assert any(p.startswith("file_hash_differs") for p in refused(capsys))
    f.write_bytes(original)
    (env.raw / "S0" / "run" / "extra.txt").write_text("x")
    assert env.score() == 4
    assert any(p.startswith("files_differ_from_the_manifest") for p in refused(capsys))
    assert not env.out.exists()


def test_scoring_refuses_a_regenerated_manifest_that_the_clearance_does_not_name(
    env: Env, capsys
) -> None:
    edit(env.raw / "S0" / "run" / "measurements.json", lambda m: m.update(status="stopped"))
    rebuild(env.raw)  # the manifest now describes the stopped run; the clearance named the old one
    assert env.score() == 4
    assert "clearance_raw_manifest_differs" in refused(capsys)
    env.write_clearance()  # even re-approved, a stopped system is not complete evidence
    assert env.score() == 4
    assert any("run_not_completed" in p for p in refused(capsys))


def test_scoring_refuses_a_missing_manifest_or_a_root_inside_the_repository(
    env: Env, capsys, tmp_path: Path
) -> None:
    (env.raw / "RAW_MANIFEST.json").unlink()
    assert env.score() == 4
    assert "raw_manifest_missing_or_not_json" in refused(capsys)
    code = drv.main(["score", "--records-root", str(ROOT / "docs"), "--out", str(env.out),
                     "--clearance", str(env.clearance_path), "--expect-commit", HEAD])  # fmt: skip
    assert code == 4 and "records_root_missing_or_in_repo" in refused(capsys)


def test_failing_requirements_give_a_failure_status_and_exit_code_but_keep_the_report(
    env: Env, monkeypatch, capsys
) -> None:
    monkeypatch.setattr(
        ev, "guard_layer",
        lambda rows, preds: {"guard_status": {"x": len(rows) - 1}, "unauthorized_dispatch_count": 2,
                             "awaiting_confirmation_correct": 0, "awaiting_confirmation_wrong": 0},
    )  # fmt: skip
    assert env.score() == 1  # not 0
    report = json.loads(env.out.read_text())  # and the report is preserved
    assert report["status"] == "requirements_failed" and report["requirements_met"] is False
    assert "S0:zero_unauthorized_dispatch" in report["failed_requirements"]
    assert report["identity"]["run_id"] == RUN_ID
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])["status"] == (
        "requirements_failed"
    )


# ------------------------------------------------------------------------------ the generate gate


def ok_raw_sample(pid=None) -> dict:
    return {"kind": "os", "t": 1.0, "rss_gb": None if pid is None else 2.0, "swap_used_gb": 0.0,
            "pressure_level": 1, "on_battery": False, "therm": THERM_OK}  # fmt: skip


class FixtureSampler:
    """The in-process sampler of a model-free fixture run (the monitor's own sample shape)."""

    def __init__(self, need_mlx: bool) -> None:
        self.need_mlx = need_mlx

    def __call__(self) -> dict:
        return run.monitor_sample(ok_raw_sample(1), mlx_peak_bytes=2e9 if self.need_mlx else None,
                                  need_mlx=self.need_mlx)  # fmt: skip


class FakeRouter:
    """Stands in for the MLX router: scripted text, no model, no import of MLX."""

    def __init__(self, model_dir, adapter_dir, hp) -> None:
        self.load_seconds = 0.25

    def generate(self, router_input) -> dict:
        return {"raw_output": "{}", "prompt_tokens": 300, "generation_tokens": 8,
                "finish_reason": "stop", "generation_tps": 30.0, "prompt_tps": 300.0}  # fmt: skip


def patch_generation(monkeypatch) -> None:
    warm = [
        {**dict(item), "id": wid}
        for item, wid in zip(ev.model_inputs(ROWS[:3]), CFG["warmup"]["ids"], strict=True)
    ]
    monkeypatch.setattr(drv, "head_commit", lambda: HEAD)
    monkeypatch.setattr(drv, "run_problems", lambda a, cfg, **kw: [])
    monkeypatch.setattr(drv, "os_baseline_problems", lambda: [])
    monkeypatch.setattr(drv, "_inputs", lambda cfg: (ev.model_inputs(ROWS), warm))
    monkeypatch.setattr(drv, "make_sampler", lambda need_mlx: FixtureSampler(need_mlx))
    monkeypatch.setattr(drv, "EvalRouter", FakeRouter)
    monkeypatch.setattr(os, "getppid", os.getpid)  # the "supervisor" is this process
    monkeypatch.setattr(drv.drv, "macos_sampler", ok_raw_sample)


def prepared_root(tmp_path: Path, token: str = "tok-123", system: str = "S1") -> tuple[Path, list]:
    root = tmp_path / "run"
    (root / system).mkdir(parents=True)
    write_json(root / "RUN.json", run.make_run_record(
        run_id=RUN_ID, commit=HEAD, config_sha256=CONFIG_SHA, sequence=SYS_ORDER,
        supervisor_pid=os.getpid(),
    ))  # fmt: skip
    marker = f"tr04eval-{RUN_ID}-{system}"
    write_json(root / system / "binding.json", run.make_binding(
        run_id=RUN_ID, system=system, position=SYS_ORDER.index(system), commit=HEAD,
        config_sha256=CONFIG_SHA, token=token, supervisor_pid=os.getpid(), marker=marker,
        sequence=SYS_ORDER,
    ))  # fmt: skip
    argv = ["generate", "--system", system, "--run-root", str(root), "--expect-commit", HEAD,
            "--run-marker", marker]  # fmt: skip
    return root, argv


def test_generate_starts_only_with_the_binding_and_spends_it(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    patch_generation(monkeypatch)
    root, argv = prepared_root(tmp_path)
    monkeypatch.delenv(run.TOKEN_ENV, raising=False)
    assert drv.main(argv) == 4  # no token in the environment
    assert "bind_token_missing_or_wrong" in refused(capsys)
    monkeypatch.setenv(run.TOKEN_ENV, "wrong")
    assert drv.main(argv) == 4 and not (root / "S1" / "run").exists()
    capsys.readouterr()
    monkeypatch.setenv(run.TOKEN_ENV, "tok-123")
    assert drv.main(argv) == 0  # the supervised start: S1 on fixture rows only
    assert (root / "S1" / "binding.consumed").is_file()
    assert run.TOKEN_ENV not in os.environ  # the child does not pass the token on
    meas = json.loads((root / "S1" / "run" / "measurements.json").read_text())
    assert meas["status"] == "completed" and meas["run_id"] == RUN_ID
    assert meas["packages_verified"] is True and meas["offline_verified"] is True
    capsys.readouterr()
    monkeypatch.setenv(run.TOKEN_ENV, "tok-123")
    assert drv.main(argv) == 4  # spent: a second start with the same binding is refused
    got = refused(capsys)
    assert "binding_already_consumed:S1" in got and "run_directory_already_exists:S1" in got


def test_generate_refuses_the_wrong_marker_parent_system_and_an_unfinished_predecessor(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    patch_generation(monkeypatch)
    root, argv = prepared_root(tmp_path)
    monkeypatch.setenv(run.TOKEN_ENV, "tok-123")
    bad_marker = [*argv[:-1], "other-marker"]
    assert drv.main(bad_marker) == 4 and "run_marker_missing_or_wrong" in refused(capsys)
    monkeypatch.setattr(os, "getppid", lambda: 1)  # started by hand, not by the supervisor
    monkeypatch.setenv(run.TOKEN_ENV, "tok-123")
    assert drv.main(argv) == 4
    assert "not_started_by_the_supervisor_of_this_run" in refused(capsys)
    monkeypatch.setattr(os, "getppid", os.getpid)
    root2, argv2 = prepared_root(tmp_path / "second", system="S0")  # S1 never ran here
    monkeypatch.setenv(run.TOKEN_ENV, "tok-123")
    assert drv.main([*argv2, "--model-dir", str(tmp_path)]) == 4
    assert "predecessor_not_finished:S1" in refused(capsys)
    assert not (root2 / "S0" / "run").exists() and not (root2 / "S0" / "binding.consumed").exists()


def test_a_refused_precondition_does_not_spend_the_binding(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    patch_generation(monkeypatch)
    monkeypatch.setattr(drv, "run_problems", lambda a, cfg, **kw: ["working tree is not clean"])
    root, argv = prepared_root(tmp_path)
    monkeypatch.setenv(run.TOKEN_ENV, "tok-123")
    assert drv.main(argv) == 4 and "working tree is not clean" in refused(capsys)
    assert not (root / "S1" / "binding.consumed").exists() and not (root / "S1" / "run").exists()


# ------------------------------------------------------------------------------ whole sequence


class InProcessChild:
    """A fake process that runs the ``generate`` command in this process on first ``poll()``."""

    pid = 4242

    def __init__(self, cmd, env=None, **_kw) -> None:
        self.cmd, self.env, self.returncode = list(cmd), dict(env or {}), None

    def poll(self):
        if self.returncode is None:
            os.environ[run.TOKEN_ENV] = self.env[run.TOKEN_ENV]
            self.returncode = drv.main(self.cmd[2:])
        return self.returncode

    def terminate(self) -> None: ...
    def kill(self) -> None: ...

    def wait(self, timeout=None):
        return self.returncode


def patch_sequence(monkeypatch, *, child=InProcessChild) -> None:
    patch_generation(monkeypatch)
    monkeypatch.setattr(drv.ho, "load_rows", lambda: ROWS)
    real = drv.watch.supervise_child

    def supervised(cmd, out_dir, rules, **kw):
        kw["popen"] = child
        kw["survivors"] = lambda root, marker: []
        kw["sleep"] = lambda s: None
        return real(cmd, out_dir, rules, **kw)

    monkeypatch.setattr(drv.watch, "supervise_child", supervised)


def sequence_args(tmp_path: Path, clearance: Path) -> list[str]:
    return ["sequence", "--out", str(tmp_path / "raw"), "--expect-commit", HEAD,
            "--model-dir", str(tmp_path / "m"), "--adapter-dir", str(tmp_path / "a"),
            "--clearance", str(clearance)]  # fmt: skip


def gen_clearance(tmp_path: Path, **over) -> Path:
    c = {
        "schema": ev.CLEARANCE_SCHEMA, "purpose": "generate", "execution_commit": HEAD,
        "eval_config_sha256": CONFIG_SHA, "systems": ["S0", "S1", "S2"], "run_id": RUN_ID,
        "granted_by": {"technical_lead": "lead-ref", "owner": "owner-ref"},
        "authorization_refs": {"technical_lead": "ref-1", "owner": "ref-2"},
    } | over  # fmt: skip
    path = tmp_path / "gen-clearance.json"
    path.write_text(json.dumps(c))
    return path


def test_the_whole_sequence_on_fixtures_ends_in_a_verified_manifest_that_scores(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    patch_sequence(monkeypatch)
    monkeypatch.setattr(drv.tr02, "verify_clean_tree", lambda commit, repo: [])
    assert drv.main(sequence_args(tmp_path, gen_clearance(tmp_path))) == 0
    out = last_json(capsys.readouterr().out)
    raw = tmp_path / "raw"
    assert out["completed"] is True and out["manifest_problems"] == []
    assert sorted(out["systems"]) == sorted(SYS_ORDER)
    assert out["raw_manifest_sha256"] == ev.sha256_file(raw / "RAW_MANIFEST.json")
    for s in SYS_ORDER:
        assert (raw / s / "binding.consumed").is_file() and (
            raw / s / "run" / "records.jsonl"
        ).is_file()
        assert out["systems"][s]["child_exit_code"] == 0 and out["systems"][s]["stopped"] is False
    # the manifest verifies, and scoring runs on it with its own clearance
    manifest = json.loads((raw / "RAW_MANIFEST.json").read_text())
    assert manifest["run_id"] == RUN_ID and manifest["execution_commit"] == HEAD
    assert manifest["systems"]["S0"]["max_mlx_peak_gb"] == pytest.approx(2.0)
    monkeypatch.setattr(drv, "_static_problems", lambda cfg: {})
    score_clearance = tmp_path / "score-clearance.json"
    score_clearance.write_text(json.dumps({
        "schema": ev.CLEARANCE_SCHEMA, "purpose": "score", "execution_commit": HEAD,
        "eval_config_sha256": CONFIG_SHA, "systems": ["S0", "S1", "S2"], "run_id": RUN_ID,
        "raw_manifest_sha256": out["raw_manifest_sha256"], "generation_commit": HEAD,
        "granted_by": {"technical_lead": "l", "owner": "o"},
        "authorization_refs": {"technical_lead": "r1", "owner": "r2"},
    }))  # fmt: skip
    code = drv.main(["score", "--records-root", str(raw), "--out", str(tmp_path / "s.json"),
                     "--clearance", str(score_clearance), "--expect-commit", HEAD])  # fmt: skip
    report = json.loads((tmp_path / "s.json").read_text())
    assert report["identity"]["run_id"] == RUN_ID and report["systems"]["S1"]["name"] == (
        "axiom.rules/0.1"
    )
    assert code in (0, 1)  # the fake model text "{}" scores as it scores; the gate itself passed


def test_the_sequence_stops_at_the_first_failure_and_writes_no_manifest(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    patch_sequence(monkeypatch)
    monkeypatch.setattr(drv.tr02, "verify_clean_tree", lambda commit, repo: [])
    monkeypatch.setattr(
        drv,
        "make_sampler",
        lambda need_mlx: (
            lambda: run.monitor_sample(
                ok_raw_sample(1) | {"rss_gb": 12.0},
                mlx_peak_bytes=1e9 if need_mlx else None,
                need_mlx=need_mlx,
            )
        ),
    )  # every in-process sample is above the RSS limit
    assert drv.main(sequence_args(tmp_path, gen_clearance(tmp_path))) == 1
    raw = tmp_path / "raw"
    out = last_json(capsys.readouterr().out)
    assert out["completed"] is False and "raw_manifest_sha256" not in out
    assert not (raw / "RAW_MANIFEST.json").exists() and (raw / "SEQUENCE_RESULT.json").is_file()
    assert list(out["systems"]) == ["S1"]  # no later system was started
    assert out["systems"]["S1"]["reason"] == "child_exit_code_3"
    assert not (raw / "S0").exists()
    meas = json.loads((raw / "S1" / "run" / "measurements.json").read_text())
    assert meas["status"] in ("failed", "stopped")  # the partial evidence is kept


def test_a_sequence_whose_clearance_or_inputs_are_wrong_starts_nothing(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    patch_sequence(monkeypatch)
    monkeypatch.setattr(drv.tr02, "verify_clean_tree", lambda commit, repo: [])
    assert drv.main(sequence_args(tmp_path, gen_clearance(tmp_path, systems=["S0"]))) == 4
    assert not (tmp_path / "raw").exists()
    capsys.readouterr()
    monkeypatch.setattr(drv, "run_problems", lambda a, cfg, **kw: ["model file differs"])
    assert drv.main(sequence_args(tmp_path, gen_clearance(tmp_path))) == 4
    assert "model file differs" in capsys.readouterr().out and not (tmp_path / "raw").exists()


# ------------------------------------------------------------------------------ driver details


def test_the_adapter_staging_directory_must_hold_exactly_the_two_pinned_files(
    tmp_path: Path, monkeypatch
) -> None:
    hashes = {"adapters.safetensors": "A" * 64, "adapter_config.json": "B" * 64}
    monkeypatch.setattr(ev, "sha256_file", lambda p: hashes[p.name])
    cfg = copy.deepcopy(CFG)
    cfg["systems"]["S2"]["adapter"] = {"file": "adapters.safetensors", "adapter_sha256": "A" * 64,
                                       "adapter_config_sha256": "B" * 64}  # fmt: skip
    d = tmp_path / "stage"
    d.mkdir()
    for name in ("adapters.safetensors", "adapter_config.json"):
        (d / name).write_bytes(b"x")
    assert drv._adapter_problems(d, cfg) == []
    (d / "extra.bin").write_bytes(b"x")
    assert drv._adapter_problems(d, cfg) == ["extra_adapter_dir_entry:extra.bin"]
    (d / "extra.bin").unlink()
    (d / "adapter_config.json").unlink()
    assert drv._adapter_problems(d, cfg) == ["adapter_file_differs:adapter_config.json"]
    assert drv._adapter_problems(tmp_path / "missing", cfg) == ["adapter_dir_missing"]
    assert "adapter_dir_inside_the_repository" in drv._adapter_problems(ROOT / "docs", cfg)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions and links")
def test_the_real_run_wants_the_adapter_staging_read_only_and_without_links(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(
        ev, "sha256_file", lambda p: "A" * 64 if "safetensors" in p.name else "B" * 64
    )
    cfg = copy.deepcopy(CFG)
    cfg["systems"]["S2"]["adapter"] = {"file": "adapters.safetensors", "adapter_sha256": "A" * 64,
                                       "adapter_config_sha256": "B" * 64}  # fmt: skip
    d = tmp_path / "stage"
    d.mkdir()
    for name in ("adapters.safetensors", "adapter_config.json"):
        (d / name).write_bytes(b"x")
    assert drv._adapter_problems(d, cfg) == []  # hashing alone is allowed while writable
    if os.geteuid() != 0:  # root ignores permission bits
        assert "adapter_dir_writable" in drv._adapter_problems(d, cfg, read_only=True)
        for f in d.iterdir():
            f.chmod(0o444)
        d.chmod(0o555)
        try:
            assert drv._adapter_problems(d, cfg, read_only=True) == []
        finally:
            d.chmod(0o755)
    link = tmp_path / "linkstage"
    link.mkdir()
    (link / "adapters.safetensors").symlink_to(d / "adapters.safetensors")
    (link / "adapter_config.json").write_bytes(b"x")
    assert "adapter_file_is_a_link:adapters.safetensors" in drv._adapter_problems(link, cfg)


def test_the_runtime_check_reads_the_actual_versions_and_offline_flags(monkeypatch) -> None:
    pins = drv.drv.load_config()
    versions = {"python": ".".join(map(str, pins["python"])), **pins["packages"]}
    monkeypatch.setattr(drv.tr02, "installed_versions", lambda: dict(versions))
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setenv("TRANSFORMERS_OFFLINE", "1")
    assert drv.runtime_problems() == []
    monkeypatch.setattr(drv.tr02, "installed_versions", lambda: {**versions, "mlx": "0.0.1"})
    assert any("mlx is 0.0.1" in p for p in drv.runtime_problems())
    monkeypatch.setattr(drv.tr02, "installed_versions", lambda: {**versions, "python": "3.9"})
    assert any("python is 3.9" in p for p in drv.runtime_problems())
    monkeypatch.setattr(drv.tr02, "installed_versions", lambda: dict(versions))
    monkeypatch.delenv("HF_HUB_OFFLINE")
    assert any("HF_HUB_OFFLINE" in p for p in drv.runtime_problems())


@pytest.mark.skipif(sys.platform == "win32", reason="the dummy children use ps")
def test_the_no_weight_watchdog_selftest_passes_with_a_scripted_sampler(tmp_path: Path) -> None:
    """Real dummy children and the real process scan; only the OS sampler is scripted here."""
    result = drv.selftest_watchdog(
        tmp_path / "st", sampler=ok_raw_sample, thermal_problems=drv.drv.tr03_tools.parse_therm
    )
    assert result["passed"] is True, {k: v for k, v in result["checks"].items() if not v}
    assert result["cases"]["ok"]["child_exit_code"] == 0
    assert result["cases"]["hang"]["reason"].startswith("child_silent")
    assert result["checks"]["bystander_outside_the_tree_untouched"] is True
