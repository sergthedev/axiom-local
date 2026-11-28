"""EXP-TR04 held-out evaluation: resource monitor, run binding and raw-evidence manifest.

PREPARATION ONLY (exploratory, AI-authored, not human-validated, not deployment-ready). Pure
logic, no model, no MLX: every function here is exercised by tests on synthetic fixtures and is
used by the gated commands of ``training/tr04/eval.py`` only after a separate clearance.

* ``monitor_sample`` / ``EvalMonitor``: the in-process stop rules of ``axbench.runwatch`` (swap,
  pressure, power; unchanged) **plus** the limits the frozen config names and that were not
  enforced before: the resident memory of this process, the MLX allocator peak (checked after the
  load and after every warm-up and request), thermal statements, strict finite non-negative values
  and an explicit GB / bytes conversion. A malformed sample is a stop, never a skipped check. The
  full trace is kept as evidence.
* ``binding_problems`` / ``consume_binding``: a ``generate`` child starts only inside a run that a
  supervisor created: one-shot, ordered, bound to the run identity. This is an operational
  barrier against starting the real generation by hand or twice; it is **not** a security
  boundary against someone who can write files on the machine.
* ``run_output_problems`` / ``build_manifest`` / ``manifest_problems``: the raw evidence of one run
  as one immutable manifest of SHA-256 hashes, and the check that scoring uses before it reads a
  single prediction.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from axbench.runwatch import AC_POWER, ProcessMonitor
from axiom_router.prompt import PROMPT_VERSION, SYSTEM_INSTRUCTION

from . import tr04_eval as ev
from . import tr04_eval_watch as watch

RUN_SCHEMA = ev.RUN_SCHEMA
BINDING_SCHEMA = ev.BINDING_SCHEMA
MANIFEST_SCHEMA = ev.MANIFEST_SCHEMA
TOKEN_ENV = "AXBENCH_TR04_EVAL_BIND_TOKEN"
MANIFEST_NAME = "RAW_MANIFEST.json"
RUN_NAME = "RUN.json"
SEQUENCE_NAME = "SEQUENCE_RESULT.json"
BATTERY = "Battery Power"
RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{7,63}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
SYSTEM_FILES = ev.SYSTEM_FILES


def _finite(x: Any) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool) and math.isfinite(x)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------------------ resource monitor


def monitor_sample(raw: Any, *, mlx_peak_bytes: Any, need_mlx: bool) -> dict[str, Any]:
    """The monitor's sample from one strict OS sample of **this** process (raises ``ValueError``).

    ``raw`` is the ``tr02.macos_sampler(os.getpid())`` shape: swap and resident memory in
    decimal GB, battery as a boolean, the thermal text. ``mlx_peak_bytes`` is what
    ``mx.get_peak_memory()`` returns (**bytes**); it is converted to decimal GB here, once.
    """
    bad = watch.sample_problem(raw, need_rss=True)
    if bad:
        raise ValueError(f"malformed_os_sample:{bad}")
    peak_gb: float | None = None
    if need_mlx:
        if not _finite(mlx_peak_bytes) or mlx_peak_bytes < 0:
            raise ValueError("malformed_mlx_peak")
        peak_gb = float(mlx_peak_bytes) / 1e9
    return {
        "swap_used": round(float(raw["swap_used_gb"]) * 1e9),
        "pressure_level": int(raw["pressure_level"]),
        "power_source": BATTERY if raw["on_battery"] else AC_POWER,
        "rss_gb": float(raw["rss_gb"]),
        "mlx_peak_gb": peak_gb,
        "therm": str(raw["therm"]),
    }


def monitor_sample_problem(sample: Any, *, need_mlx: bool) -> str | None:
    if not isinstance(sample, Mapping):
        return "not_an_object"
    swap = sample.get("swap_used")
    if not isinstance(swap, int) or isinstance(swap, bool) or swap < 0:
        return "swap_used"
    level = sample.get("pressure_level")
    if not isinstance(level, int) or isinstance(level, bool) or level not in watch.PRESSURE_LEVELS:
        return "pressure_level"
    if sample.get("power_source") not in (AC_POWER, BATTERY):
        return "power_source"
    if not _finite(sample.get("rss_gb")) or sample["rss_gb"] < 0:
        return "rss_gb"
    peak = sample.get("mlx_peak_gb")
    if need_mlx and (not _finite(peak) or peak < 0):
        return "mlx_peak_gb"
    if not need_mlx and peak is not None:
        return "mlx_peak_gb_without_mlx"
    if not isinstance(sample.get("therm"), str):
        return "therm"
    return None


@dataclass
class EvalMonitor(ProcessMonitor):
    """``ProcessMonitor`` plus the limits of the frozen config, thermal statements and a trace."""

    rss_limit_gb: float = 11.0
    mlx_peak_limit_gb: float = 10.0
    swap_limit_bytes: int = 2_000_000_000
    need_mlx: bool = True
    thermal_problems: Callable[[str], Sequence[str]] = lambda _t: []  # noqa: E731
    trace: list[dict[str, Any]] = field(default_factory=list)
    max_rss_gb: float = 0.0
    max_mlx_peak_gb: float = 0.0
    calls: int = 0

    def check(self, phase: str, sample: dict[str, Any]) -> str | None:  # type: ignore[override]
        if self.stopped:
            return self.stopped
        self.calls += 1
        bad = monitor_sample_problem(sample, need_mlx=self.need_mlx)
        if bad:
            self.stopped = f"{phase}: malformed_sample:{bad}"
            self.trace.append({"phase": phase, "n": self.calls, "malformed": bad})
            return self.stopped
        reason = super().check(phase, sample)
        growth = sample["swap_used"] - self.baseline["swap_used"]
        self.max_rss_gb = max(self.max_rss_gb, float(sample["rss_gb"]))
        peak = sample["mlx_peak_gb"]
        if peak is not None:
            self.max_mlx_peak_gb = max(self.max_mlx_peak_gb, float(peak))
        self.trace.append({
            "phase": phase, "n": self.calls, "rss_gb": sample["rss_gb"], "mlx_peak_gb": peak,
            "swap_growth_bytes": growth, "pressure_level": sample["pressure_level"],
        })  # fmt: skip
        if reason is None and growth > self.swap_limit_bytes:
            reason = f"{phase}: swap growth {growth} bytes above {self.swap_limit_bytes}"
        if reason is None and sample["rss_gb"] > self.rss_limit_gb:
            reason = f"{phase}: rss {sample['rss_gb']:.2f} GB above {self.rss_limit_gb:.2f} GB"
        if reason is None and peak is not None and peak > self.mlx_peak_limit_gb:
            reason = f"{phase}: mlx peak {peak:.2f} GB above {self.mlx_peak_limit_gb:.2f} GB"
        if reason is None:
            therm = list(self.thermal_problems(sample["therm"]))
            if therm:
                reason = f"{phase}: thermal_or_performance_warning:{'; '.join(therm)[:120]}"
        self.stopped = reason
        return reason

    def summary(self) -> dict[str, Any]:
        out = super().summary()
        out |= {
            "limits": {
                "rss_gb": self.rss_limit_gb, "mlx_peak_gb": self.mlx_peak_limit_gb,
                "swap_growth_bytes": self.swap_limit_bytes,
            },
            "max_rss_gb": self.max_rss_gb,
            "max_mlx_peak_gb": self.max_mlx_peak_gb if self.need_mlx else None,
            "need_mlx": self.need_mlx,
            "calls": self.calls,
            "trace": self.trace,
        }  # fmt: skip
        return out


def baseline_problems(
    baseline: Any,
    *,
    need_mlx: bool,
    rss_gb: float,
    thermal_problems: Callable[[str], Sequence[str]],
) -> list[str]:
    """Why a process may not load anything, from the sample taken **before** the model loads."""
    bad = monitor_sample_problem(baseline, need_mlx=need_mlx)
    if bad:
        return [f"baseline_malformed:{bad}"]
    out = []
    if baseline["power_source"] != AC_POWER:
        out.append("baseline_not_on_ac_power")
    if baseline["pressure_level"] != 1:
        out.append(f"baseline_memory_pressure:{baseline['pressure_level']}")
    if baseline["rss_gb"] > rss_gb:
        out.append("baseline_rss_above_limit")
    out += [f"baseline_thermal:{t}"[:120] for t in thermal_problems(baseline["therm"])]
    return out


# ------------------------------------------------------------------------------ run binding


def token_sha256(token: str) -> str:
    return sha256_text(token)


def make_run_record(
    *, run_id: str, commit: str, config_sha256: str, sequence: Sequence[str], supervisor_pid: int
) -> dict[str, Any]:
    return {
        "schema": RUN_SCHEMA, "run_id": run_id, "execution_commit": commit,
        "eval_config_sha256": config_sha256, "sequence": list(sequence),
        "supervisor_pid": supervisor_pid, "single_use": True,
    }  # fmt: skip


def make_binding(
    *,
    run_id: str,
    system: str,
    position: int,
    commit: str,
    config_sha256: str,
    token: str,
    supervisor_pid: int,
    marker: str,
    sequence: Sequence[str],
) -> dict[str, Any]:
    return {
        "schema": BINDING_SCHEMA, "run_id": run_id, "system": system, "position": position,
        "execution_commit": commit, "eval_config_sha256": config_sha256,
        "token_sha256": token_sha256(token), "supervisor_pid": supervisor_pid, "marker": marker,
        "sequence": list(sequence),
    }  # fmt: skip


def binding_problems(
    binding: Any,
    run: Any,
    *,
    system: str,
    token: str | None,
    parent_pid: int,
    commit: str,
    config_sha256: str,
    sequence: Sequence[str],
    argv_marker: str | None,
    root: Path,
) -> list[str]:
    """Why this ``generate`` process is not the one run its supervisor created (default deny)."""
    if not isinstance(binding, Mapping) or not isinstance(run, Mapping):
        return ["binding_or_run_record_missing_or_malformed"]
    p: list[str] = []
    if binding.get("schema") != BINDING_SCHEMA or run.get("schema") != RUN_SCHEMA:
        p.append("binding_schema")
    if not isinstance(binding.get("run_id"), str) or not RUN_ID.match(binding["run_id"]):
        p.append("run_id_format")
    if binding.get("run_id") != run.get("run_id"):
        p.append("run_id_differs_from_the_run_record")
    if binding.get("system") != system:
        p.append("binding_for_another_system")
    if list(binding.get("sequence", [])) != list(sequence) or list(run.get("sequence", [])) != list(
        sequence
    ):
        p.append("sequence_differs_from_the_frozen_order")
    elif binding.get("position") != list(sequence).index(system):
        p.append("position_differs_from_the_frozen_order")
    for rec, name in ((binding, "binding"), (run, "run_record")):
        if rec.get("execution_commit") != commit:
            p.append(f"{name}_commit_is_not_the_checked_out_head")
        if rec.get("eval_config_sha256") != config_sha256:
            p.append(f"{name}_config_hash")
    if not token or token_sha256(token) != binding.get("token_sha256"):
        p.append("bind_token_missing_or_wrong")
    if binding.get("supervisor_pid") != parent_pid or run.get("supervisor_pid") != parent_pid:
        p.append("not_started_by_the_supervisor_of_this_run")
    if not argv_marker or argv_marker != binding.get("marker"):
        p.append("run_marker_missing_or_wrong")
    p += predecessor_problems(root, system, sequence)
    return p


def predecessor_problems(root: Path, system: str, sequence: Sequence[str]) -> list[str]:
    """Earlier systems must have completed cleanly; this and later ones must not have started."""
    p: list[str] = []
    order = list(sequence)
    if system not in order:
        return ["system_not_in_sequence"]
    i = order.index(system)
    for s in order[:i]:
        try:
            wd = json.loads((root / s / "watchdog" / "WATCHDOG_RESULT.json").read_text("utf-8"))
            meas = json.loads((root / s / "run" / "measurements.json").read_text("utf-8"))
        except (OSError, ValueError):
            p.append(f"predecessor_not_finished:{s}")
            continue
        if wd.get("stopped") is not False or wd.get("child_exit_code") != 0:
            p.append(f"predecessor_not_clean:{s}")
        if meas.get("status") != "completed":
            p.append(f"predecessor_not_completed:{s}")
    for s in order[i:]:
        if (root / s / "run").exists():
            p.append(f"run_directory_already_exists:{s}")
        if (root / s / "binding.consumed").exists():
            p.append(f"binding_already_consumed:{s}")
    return p


def consume_binding(system_dir: Path) -> list[str]:
    """One shot: the marker is created exclusively, so a second start finds it and refuses."""
    try:
        with (system_dir / "binding.consumed").open("x", encoding="utf-8") as fh:
            fh.write(json.dumps({"consumed_by_pid": os.getpid()}) + "\n")
    except FileExistsError:
        return ["binding_already_consumed"]
    except OSError as exc:
        return [f"binding_not_consumable:{type(exc).__name__}"]
    return []


# ------------------------------------------------------------------------------ raw evidence


@dataclass(frozen=True)
class RunContext:
    cfg: Mapping[str, Any]
    rows: Sequence[Mapping[str, Any]]
    run_id: str
    commit: str
    config_sha256: str

    @property
    def warm_rows(self) -> list[dict[str, str]]:
        return [{"id": i} for i in self.cfg["warmup"]["ids"]]


def _jsonl(path: Path) -> list[Any]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def expected_measurement_identity(ctx: RunContext, system: str) -> dict[str, Any]:
    needs_model = bool(ctx.cfg["systems"][system]["needs_model"])
    return {
        "version": ev.EVAL_VERSION, "system": ev.SYSTEM_NAMES[system], "run_id": ctx.run_id,
        "execution_commit": ctx.commit, "eval_config_sha256": ctx.config_sha256,
        "rows": len(ctx.rows), "packages_verified": True, "offline_verified": True,
        "model_verified": needs_model, "adapter_verified": system == "S2",
    }  # fmt: skip


def run_output_problems(system_dir: Path, system: str, ctx: RunContext) -> list[str]:
    """The ``run/`` directory of one system, complete and coherent. Never repairs anything."""
    p: list[str] = []
    run = system_dir / "run"
    paths = {n: run / n for n in ("records.jsonl", "warmup.jsonl", "measurements.json")}
    paths["heartbeat.json"] = run / "heartbeat.json"
    missing = [n for n, f in paths.items() if not f.is_file()]
    if missing:
        return [f"missing_output:{n}" for n in missing]
    try:
        meas = json.loads(paths["measurements.json"].read_text("utf-8"))
        records = _jsonl(paths["records.jsonl"])
        warm = _jsonl(paths["warmup.jsonl"])
        beat = json.loads(paths["heartbeat.json"].read_text("utf-8"))
    except ValueError:
        return ["unreadable_output"]
    for key, want in expected_measurement_identity(ctx, system).items():
        if meas.get(key) != want:
            p.append(f"measurements_{key}")
    if meas.get("status") != "completed" or meas.get("stop_reason") or meas.get("failure"):
        p.append("run_not_completed")
    if meas.get("records") != len(records) or meas.get("warmups") != len(warm):
        p.append("measurement_counts_differ_from_files")
    if not _finite(meas.get("seconds")) or meas["seconds"] <= 0:
        p.append("measurement_seconds")
    p += [f"record:{x}" for x in ev.record_problems(ctx.rows, records, system)[:10]]
    warm_ids = list(ctx.cfg["warmup"]["ids"])
    p += [f"warmup:{x}" for x in ev.record_problems(ctx.warm_rows, warm, system)[:10]]
    if [w.get("example_id") for w in warm] != warm_ids:
        p.append("warmup_ids_differ_from_the_frozen_list")
    if not isinstance(beat, Mapping) or beat.get("n") != len(warm) + len(records):
        p.append("heartbeat_count_differs_from_the_requests")
    p += resource_problems(meas, system, ctx, calls=2 + len(warm) + len(records))
    return p[:50]


def resource_problems(
    meas: Mapping[str, Any], system: str, ctx: RunContext, *, calls: int
) -> list[str]:
    """The monitor's own summary must show every check, every limit kept, a clean stop state."""
    lim = ctx.cfg["limits"]
    mon = meas.get("resource_monitor")
    if not isinstance(mon, Mapping):
        return ["resource_monitor_missing"]
    p: list[str] = []
    needs_mlx = bool(ctx.cfg["systems"][system]["needs_model"])
    if mon.get("stopped") is not None:
        p.append("resource_monitor_stopped")
    if mon.get("calls") != calls or not isinstance(mon.get("trace"), list):
        p.append("resource_trace_incomplete")
    elif len(mon["trace"]) != calls:
        p.append("resource_trace_length")
    else:
        phases = [t.get("phase") for t in mon["trace"]]
        if phases[:2] != ["before_load", "after_load"]:
            p.append("resource_trace_not_around_the_load")
        for t in mon["trace"]:
            if not _finite(t.get("rss_gb")) or t["rss_gb"] < 0:
                p.append("resource_trace_rss")
                break
    if not _finite(mon.get("max_rss_gb")) or mon["max_rss_gb"] > lim["rss_gb"]:
        p.append("rss_above_limit_or_not_measured")
    peak = mon.get("max_mlx_peak_gb")
    if needs_mlx and (not _finite(peak) or peak > lim["mlx_peak_gb"]):
        p.append("mlx_peak_above_limit_or_not_measured")
    if not needs_mlx and peak is not None:
        p.append("mlx_peak_for_a_system_without_a_model")
    growth = mon.get("max_cumulative_swap_growth_bytes")
    if not _finite(growth) or growth > lim["swap_growth_gb"] * 1e9:
        p.append("swap_growth_above_limit_or_not_measured")
    if mon.get("max_pressure_level") not in (1, 2):
        p.append("memory_pressure_critical_or_not_measured")
    return p


def watchdog_problems(system_dir: Path) -> list[str]:
    try:
        res = json.loads((system_dir / "watchdog" / "WATCHDOG_RESULT.json").read_text("utf-8"))
    except (OSError, ValueError):
        return ["watchdog_result_unreadable"]
    p: list[str] = []
    if res.get("version") != watch.WATCH_VERSION:
        p.append("watchdog_version")
    if res.get("stopped") is not False or res.get("reason") is not None:
        p.append("watchdog_stopped")
    if res.get("launched") is not True or res.get("child_exit_code") != 0:
        p.append("watchdog_child_not_cleanly_exited")
    if res.get("survivors_found") != 0 or res.get("survivors_remaining") != 0:
        p.append("watchdog_survivors")
    if res.get("kill_errors"):
        p.append("watchdog_kill_errors")
    return p


def file_hashes(root: Path, skip: Sequence[str] = (MANIFEST_NAME,)) -> dict[str, str]:
    return {
        f.relative_to(root).as_posix(): ev.sha256_file(f)
        for f in sorted(root.rglob("*"))
        if f.is_file() and f.relative_to(root).as_posix() not in skip
    }


def build_manifest(root: Path, ctx: RunContext, systems_done: Mapping[str, Any]) -> dict[str, Any]:
    """One immutable description of the raw evidence. Call only after every system completed."""
    cfg = ctx.cfg
    summary = {}
    for s in ev.SYSTEMS:
        meas = json.loads((root / s / "run" / "measurements.json").read_text("utf-8"))
        mon = meas.get("resource_monitor") or {}  # a missing monitor is caught by verification
        summary[s] = {
            "records": meas.get("records"), "warmups": meas.get("warmups"),
            "seconds": meas.get("seconds"), "load_seconds": meas.get("load_seconds"),
            "max_rss_gb": mon.get("max_rss_gb"), "max_mlx_peak_gb": mon.get("max_mlx_peak_gb"),
            "max_swap_growth_bytes": mon.get("max_cumulative_swap_growth_bytes"),
            "child_exit_code": systems_done[s].get("child_exit_code"),
        }  # fmt: skip
    return {
        "schema": MANIFEST_SCHEMA, "run_id": ctx.run_id, "execution_commit": ctx.commit,
        "eval_config_sha256": ctx.config_sha256, "sequence": [x["system"] for x in cfg["sequence"]],
        "heldout": {
            "files_sha256": cfg["heldout"]["files_sha256"],
            "ordered_ids_sha256": cfg["heldout"]["ordered_ids_sha256"],
            "rows": cfg["heldout"]["rows"],
        },
        "model": {
            "repo_id": cfg["base_model"]["repo_id"], "revision": cfg["base_model"]["revision"],
            "files": {k: v["sha256"] for k, v in cfg["base_model"]["files"].items()},
        },
        "adapter": cfg["systems"]["S2"]["adapter"],
        "prompt": {
            "version": PROMPT_VERSION, "system_instruction_sha256": sha256_text(SYSTEM_INSTRUCTION),
        },
        "decoding": cfg["decoding"], "warmup_ids": cfg["warmup"]["ids"],
        "systems": summary, "files_sha256": file_hashes(root),
    }  # fmt: skip


def manifest_problems(root: Path, manifest: Any, ctx: RunContext) -> list[str]:
    """Everything scoring requires before it may read one prediction. Empty means complete."""
    if not isinstance(manifest, Mapping):
        return ["manifest_not_an_object"]
    cfg, p = ctx.cfg, []
    if manifest.get("schema") != MANIFEST_SCHEMA:
        p.append("manifest_schema")
    for key, want in (
        ("run_id", ctx.run_id), ("execution_commit", ctx.commit),
        ("eval_config_sha256", ctx.config_sha256),
        ("sequence", [x["system"] for x in cfg["sequence"]]),
        ("warmup_ids", cfg["warmup"]["ids"]), ("decoding", cfg["decoding"]),
        ("adapter", cfg["systems"]["S2"]["adapter"]),
    ):  # fmt: skip
        if manifest.get(key) != want:
            p.append(f"manifest_{key}")
    if manifest.get("heldout") != {
        "files_sha256": cfg["heldout"]["files_sha256"],
        "ordered_ids_sha256": cfg["heldout"]["ordered_ids_sha256"],
        "rows": cfg["heldout"]["rows"],
    }:
        p.append("manifest_heldout_pins")
    if manifest.get("model") != {
        "repo_id": cfg["base_model"]["repo_id"],
        "revision": cfg["base_model"]["revision"],
        "files": {k: v["sha256"] for k, v in cfg["base_model"]["files"].items()},
    }:
        p.append("manifest_model_pins")
    if manifest.get("prompt") != {
        "version": PROMPT_VERSION,
        "system_instruction_sha256": sha256_text(SYSTEM_INSTRUCTION),
    }:
        p.append("manifest_prompt")
    listed = manifest.get("files_sha256")
    if not isinstance(listed, Mapping) or not all(
        isinstance(v, str) and HEX64.match(v) for v in listed.values()
    ):
        return [*p, "manifest_file_hashes_malformed"]
    on_disk = {f.relative_to(root).as_posix() for f in root.rglob("*") if f.is_file()}
    on_disk.discard(MANIFEST_NAME)
    if on_disk != set(listed):
        p.append(f"files_differ_from_the_manifest:{sorted(on_disk ^ set(listed))[:3]}")
    for rel, sha in listed.items():
        f = root / rel
        if f.is_file() and ev.sha256_file(f) != sha:
            p.append(f"file_hash_differs:{rel}")
    if p:  # do not read content that does not match the manifest
        return p[:50]
    p += run_and_sequence_problems(root, ctx)
    return p[:50]


def run_and_sequence_problems(root: Path, ctx: RunContext) -> list[str]:
    p: list[str] = []
    order = [x["system"] for x in ctx.cfg["sequence"]]
    try:
        run = json.loads((root / RUN_NAME).read_text("utf-8"))
        seq = json.loads((root / SEQUENCE_NAME).read_text("utf-8"))
    except (OSError, ValueError):
        return ["run_or_sequence_record_unreadable"]
    if (
        run.get("schema") != RUN_SCHEMA
        or run.get("run_id") != ctx.run_id
        or run.get("execution_commit") != ctx.commit
        or run.get("eval_config_sha256") != ctx.config_sha256
        or run.get("sequence") != order
    ):
        p.append("run_record_identity")
    results = seq.get("results") if isinstance(seq, dict) else None
    if (
        not isinstance(results, dict)
        or seq.get("sequence") != order
        or sorted(results) != sorted(order)
    ):
        p.append("sequence_result_order")
    else:
        for s in order:
            r = results[s]
            if r.get("stopped") is not False or r.get("child_exit_code") != 0:
                p.append(f"sequence_result_not_clean:{s}")
    for s in order:
        mine = [f"{s}:missing_file:{rel}" for rel in SYSTEM_FILES if not (root / s / rel).is_file()]
        if mine:
            p += mine
            continue
        p += [f"{s}:{x}" for x in run_output_problems(root / s, s, ctx)]
        p += [f"{s}:{x}" for x in watchdog_problems(root / s)]
        try:
            b = json.loads((root / s / "binding.json").read_text("utf-8"))
        except ValueError:
            p.append(f"{s}:binding_unreadable")
            continue
        if b.get("run_id") != ctx.run_id or b.get("system") != s or b.get("sequence") != order:
            p.append(f"{s}:binding_identity")
    return p
