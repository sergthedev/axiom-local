"""EXP-TR04 held-out evaluation driver: PREPARED, NOT CLEARED, NOT EXECUTED.

Exploratory, AI-authored, not human-validated, not deployment-ready. This file generates nothing
by itself: ``generate``, ``sequence`` and ``score`` start only when a clearance file issued
**outside the repository** by the technical lead and the owner names this exact commit and the
SHA-256 of ``eval_config.json`` (default deny; ``axbench_tr.tr04_eval.clearance_problems``). The
repository holds no clearance, and preparing this driver is not one. The training driver
(``tr04.py``), the held-out files, the scorer and every threshold are used unchanged.

Commands (from the repository root, with ``uv run --locked --project envs/model python
training/tr04/eval.py <command>``):

* no weights, no generation: ``verify-config``, ``verify-inputs``, ``plan``, ``verify-model``,
  ``preflight`` (never starts a system; reports the clearance state);
* gated, separate clearances: ``generate`` (one system, one fresh process), ``sequence`` (the
  frozen order S1, S0, S2 under the external watchdog) and ``score`` (offline, a different
  clearance purpose).

Reused unchanged: the AXBENCH-TR prompt (``axiom.prompt/1``), the EXP-009 decoding settings and
in-process stop rules (``axbench.runwatch``), the Guard layer (``axbench.evaluate``), the frozen
scorer and paired bootstrap, and the TR02/TR04 verification helpers.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]

if str(REPO / "src") not in sys.path:  # also works from a plain ``python`` without the project
    sys.path.insert(0, str(REPO / "src"))

from axbench.evaluate import rule_router, run_router  # noqa: E402
from axbench.runwatch import (  # noqa: E402
    ProcessMonitor,
    SlowdownWatch,
    run_requests,
    timed_call,
)
from axbench.runwatch import preflight as os_preflight  # noqa: E402
from axbench_tr import tr04_eval as ev  # noqa: E402
from axbench_tr import tr04_eval_watch as watch  # noqa: E402
from axbench_tr import tr04_heldout as ho  # noqa: E402


def _load(name: str, path: Path) -> Any:
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    sys.modules[name] = module
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


drv = _load("tr04_driver", HERE / "tr04.py")  # training driver, read only (no weights loaded)
tr02 = drv.tr02


# ------------------------------------------------------------------------------------ gates


def head_commit() -> str:
    return subprocess.run(
        ["git", "-C", str(REPO), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True, timeout=60,
    ).stdout.strip()  # fmt: skip


def outside_repo(path: Path) -> bool:
    p = path.resolve()
    return REPO.resolve() != p and REPO.resolve() not in p.parents


def gate(purpose: str, system: str | None, clearance_path: str | None) -> list[str]:
    """Why a gated command may not start (empty list: it may). Default deny."""
    clearance: Mapping[str, Any] | None = None
    if clearance_path:
        path = Path(clearance_path)
        if not path.is_file() or not outside_repo(path):
            return ["clearance_file_missing_or_inside_the_repository"]
        clearance = json.loads(path.read_text("utf-8"))
    return ev.clearance_problems(
        clearance,
        purpose=purpose,
        system=system,
        head_commit=head_commit(),
        config_sha256=ev.sha256_file(ev.CONFIG_PATH),
    )


# ------------------------------------------------------------------------- generation loop


class Sink:
    """Append-only JSONL, created exclusively, flushed and synced after every record."""

    def __init__(self, path: Path) -> None:
        self.fh = open(path, "xb")  # noqa: SIM115 - closed in close()
        self.count = 0

    def emit(self, record: Mapping[str, Any]) -> None:
        self.fh.write((json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n").encode())
        self.fh.flush()
        os.fsync(self.fh.fileno())
        self.count += 1

    def close(self) -> None:
        self.fh.close()


def write_atomic(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes((json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode())
    os.replace(tmp, path)


def run_generation(
    system: str,
    items: Sequence[Mapping[str, Any]],
    warmups: Sequence[Mapping[str, Any]],
    out: Path,
    request: Callable[[Mapping[str, Any]], dict[str, Any]],
    sample: Callable[[], dict[str, Any]],
    *,
    meta: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """One system, one fresh output directory, rows in file order, every record kept.

    ``items`` hold only id, request and schema (``ev.model_inputs``). Nothing is retried,
    repaired or replaced: a failed request is a record with status ``error``, a stop rule ends
    the run with ``stopped`` and the partial records stay. Writes ``heartbeat.json`` after every
    request for the external watchdog.
    """
    out.mkdir(parents=True)  # a rerun needs a new directory
    sinks = {"warmup": Sink(out / "warmup.jsonl"), "records": Sink(out / "records.jsonl")}
    monitor = ProcessMonitor(baseline=sample())
    slow = SlowdownWatch()
    status, reason, failure = "running", None, None
    t0 = time.perf_counter()
    measurements: dict[str, Any] = {
        "version": ev.EVAL_VERSION, "system": ev.SYSTEM_NAMES[system], "status": status,
        "rows": len(items), **(meta or {}),
    }  # fmt: skip

    def beat(phase: str) -> Callable[[dict[str, Any]], None]:
        def emit(rec: dict[str, Any]) -> None:
            sinks[phase].emit(rec)
            write_atomic(out / "heartbeat.json", {"n": sinks["records"].count, "phase": phase})

        return emit

    write_atomic(out / "heartbeat.json", {"n": 0, "phase": "start"})
    write_atomic(out / "measurements.json", measurements)
    try:
        # Warm-ups: fixed corpus rows disjoint from the held-out set, never scored, never counted.
        reason = run_requests(warmups, request, sample, monitor, "warmup", beat("warmup"))
        if reason is None:
            reason = run_requests(items, request, sample, monitor, "records", beat("records"), slow)
        status = "stopped" if reason else "completed"
    except BaseException as exc:  # noqa: BLE001 - the partial records stay; this run is failed
        status, failure = "failed", f"{type(exc).__name__}: {exc}"
        if not isinstance(exc, Exception):
            raise
    finally:
        for s in sinks.values():
            s.close()
        if status == "completed" and sinks["records"].count != len(items):
            status, failure = "failed", "record_count_differs_from_rows"
        measurements |= {
            "status": status, "stop_reason": reason, "failure": failure,
            "records": sinks["records"].count, "warmups": sinks["warmup"].count,
            "seconds": time.perf_counter() - t0, "resource_monitor": monitor.summary(),
            "slowdown": slow.summary(),
        }  # fmt: skip
        write_atomic(out / "measurements.json", measurements)
    return measurements


def make_request(system: str, generate: Callable[[Any], dict[str, Any]] | None):
    """``request(item)`` -> a prediction record for one model input (id, request, schema only)."""
    from axiom_router.prompt import RouterInputError, build_router_input
    from axiom_router.schema import project_columns

    name = ev.SYSTEM_NAMES[system]
    router = rule_router() if system == "S1" else None

    def request(item: Mapping[str, Any]) -> dict[str, Any]:
        if set(item) != {"id", "request", "schema"}:
            raise ValueError("a model input may hold only id, request and schema")
        if router is not None:
            return run_router(router, [dict(item)], system=name)[0]
        view = project_columns([(c["name"], c["type"]) for c in item["schema"]["columns"]])
        record: dict[str, Any] = {"example_id": item["id"], "system": name}
        try:
            router_input = build_router_input(item["request"], view)
        except RouterInputError as exc:
            return {**record, "status": "error", "raw_output": None, "elapsed_ms": None,
                    "error": exc.code}  # fmt: skip
        assert generate is not None
        return timed_call(record, lambda: generate(router_input))

    return request


# ------------------------------------------------------------------------- model (lazy MLX)


class EvalRouter:
    """Qwen3 with MLX-LM as EXP-009 runs it; S2 loads the adapter as the TR04 reload phase did."""

    def __init__(self, model_dir: Path, adapter_dir: Path | None, hp: Mapping[str, Any]) -> None:
        import mlx.core as mx
        import numpy as np
        from mlx.utils import tree_flatten
        from mlx_lm import load

        mx.reset_peak_memory()
        tic = time.perf_counter()
        if adapter_dir is None:
            self.model, self.tokenizer = load(str(model_dir))
        else:
            self.model, self.tokenizer = load(str(model_dir), adapter_path=str(adapter_dir))
            saved = {
                k: np.array(v.astype(mx.float32))
                for k, v in mx.load(str(adapter_dir / tr02.ADAPTER_FILE)).items()
            }
            live = {
                k: np.array(v.astype(mx.float32))
                for k, v in tree_flatten(self.model.parameters())
                if k.rsplit(".", 1)[-1] in ("lora_a", "lora_b")
            }
            want = tr02.expected_lora_shapes(
                json.loads((model_dir / "config.json").read_text("utf-8")), hp
            )
            bad = tr02.lora_problems({k: v.shape for k, v in saved.items()}, want)
            bad += tr02.live_adapter_problems(saved, live)
            if bad:
                raise SystemExit("the loaded adapter is not the saved file: " + "; ".join(bad[:3]))
        mx.synchronize()
        self.load_seconds = time.perf_counter() - tic
        self.eos_token_ids = sorted(self.tokenizer.eos_token_ids)
        if self.eos_token_ids != ev.STOP_TOKEN_IDS:
            raise SystemExit(f"stop-token set {self.eos_token_ids} is not the reviewed set")

    def generate(self, router_input: Any) -> dict[str, Any]:
        from mlx_lm import stream_generate

        from axiom_router.prompt import chat_messages

        ids = self.tokenizer.apply_chat_template(
            chat_messages(router_input), add_generation_prompt=True, enable_thinking=False
        )
        text, last = "", None
        for resp in stream_generate(self.model, self.tokenizer, ids, max_tokens=ev.MAX_NEW_TOKENS):
            text += resp.text
            last = resp
        return {
            "raw_output": text, "prompt_tokens": len(ids),
            "generation_tokens": last.generation_tokens, "finish_reason": last.finish_reason,
            "generation_tps": last.generation_tps, "prompt_tps": last.prompt_tps,
        }  # fmt: skip


def os_sample() -> dict[str, Any]:
    """The in-process values of ``axbench.runwatch`` (EXP-009's sampler; macOS only)."""
    sys.path.insert(0, str(REPO / "envs" / "model"))
    from exp009_run import sample  # noqa: PLC0415 - sets HF offline variables, imports mlx lazily

    return sample()


# ------------------------------------------------------------------------------------ commands


def _inputs(cfg: Mapping[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(held-out model inputs in file order, warm-up model inputs); gold stays behind."""
    rows = ho.load_rows()
    bad = ev.heldout_problems(cfg, rows)
    if bad:
        raise SystemExit("held-out inputs differ from the frozen record: " + "; ".join(bad))
    from axbench_tr import tr04

    corpus = {r["id"]: r for r in sum(tr04.load(), [])}
    warm = [corpus[i] for i in cfg["warmup"]["ids"]]
    return ev.model_inputs(rows), ev.model_inputs(warm)


def _static_problems(cfg: Mapping[str, Any]) -> dict[str, list[str]]:
    rows = ho.load_rows()
    from axbench_tr import tr04

    corpus_ids = {r["id"] for r in sum(tr04.load(), [])}
    return {
        "config": ev.config_problems(cfg, drv.load_config()),
        "heldout": ev.heldout_problems(cfg, rows),
        "provenance": ev.provenance_problems(cfg),
        "prompts": ev.prompt_problems(rows),
        "warmup_not_in_corpus_or_in_heldout": [
            i for i in cfg["warmup"]["ids"] if i not in corpus_ids or i in {r["id"] for r in rows}
        ],
        "heldout_rebuild": ho.check(),
    }


def _adapter_problems(adapter_dir: Path, cfg: Mapping[str, Any]) -> list[str]:
    want = cfg["systems"]["S2"]["adapter"]
    pairs = (
        (want["file"], want["adapter_sha256"]),
        (tr02.ADAPTER_CONFIG, want["adapter_config_sha256"]),
    )
    out = []
    for name, sha in pairs:
        f = adapter_dir / name
        if not f.is_file() or ev.sha256_file(f) != sha:
            out.append(f"adapter_file_differs:{name}")
    extra = sorted(p.name for p in adapter_dir.iterdir() if p.name not in {n for n, _ in pairs})
    return out + [f"extra_adapter_dir_entry:{n}" for n in extra]


def cmd_preflight(a: argparse.Namespace, cfg: dict[str, Any]) -> int:
    """No weights are loaded and no system is started. Reports every refusal at once."""
    report: dict[str, Any] = {"static": _static_problems(cfg)}
    if a.model_dir:
        report["model"] = tr02.verify_model_dir(Path(a.model_dir), drv.load_config())
    if a.adapter_dir:
        report["adapter"] = _adapter_problems(Path(a.adapter_dir), cfg)
    report["tree"] = tr02.verify_clean_tree(a.expect_commit, REPO)
    report["packages"] = tr02.verify_packages(drv.load_config(), tr02.installed_versions())
    report["offline"] = tr02.verify_offline(os.environ)
    if a.out:
        report["out_dir"] = (
            []
            if outside_repo(Path(a.out)) and not Path(a.out).exists()
            else ["out_not_new_or_in_repo"]
        )
    try:
        base = drv.macos_sampler(None)
        bad = watch.sample_problem(base)
        therm = list(drv.tr03_tools.parse_therm(str(base.get("therm", ""))))
        report["os"] = [bad] if bad else ["on_battery"] if base["on_battery"] else (
            [f"pressure:{base['pressure_level']}"] if base["pressure_level"] != 1 else therm
        )  # fmt: skip
    except Exception as exc:  # noqa: BLE001 - an unreadable probe is a refusal
        report["os"] = [f"probe_failed:{type(exc).__name__}"]
    report["clearance"] = {
        p: gate(p, None, a.clearance) for p in ("generate", "score")
    }  # informational: never starts anything
    problems = {k: v for k, v in report.items() if k not in ("clearance", "static") and v}
    problems |= {k: v for k, v in report["static"].items() if v}
    print(json.dumps({"preflight": report, "started_nothing": True}, indent=1, default=str))
    return 1 if problems else 0


def cmd_generate(a: argparse.Namespace, cfg: dict[str, Any]) -> int:
    refusal = gate("generate", a.system, a.clearance)
    if refusal:
        print(json.dumps({"refused": refusal, "started_nothing": True}))
        return 4
    out = Path(a.out)
    problems = [*tr02.verify_clean_tree(a.expect_commit, REPO)]
    problems += [] if outside_repo(out) and not out.exists() else ["out_not_new_or_in_repo"]
    problems += [p for v in _static_problems(cfg).values() for p in v]
    sample = os_sample
    pre = os_preflight(sample())
    problems += [pre] if pre else []
    if cfg["systems"][a.system]["needs_model"]:
        problems += tr02.verify_model_dir(Path(a.model_dir), drv.load_config())
        if a.system == "S2":
            problems += _adapter_problems(Path(a.adapter_dir), cfg)
    if problems:
        print(json.dumps({"refused": problems[:10], "started_nothing": True}))
        return 4
    items, warm = _inputs(cfg)
    router = None
    if cfg["systems"][a.system]["needs_model"]:
        adapter = Path(a.adapter_dir) if a.system == "S2" else None
        router = EvalRouter(Path(a.model_dir), adapter, drv.load_config()["hyperparameters"])
    request = make_request(a.system, router.generate if router else None)
    meta = {"commit": a.expect_commit, "eval_config_sha256": ev.sha256_file(ev.CONFIG_PATH)}
    done = run_generation(a.system, items, warm, out, request, sample, meta=meta)
    print(json.dumps({k: done[k] for k in ("system", "status", "stop_reason", "records")}))
    return 0 if done["status"] == "completed" else 3


def cmd_sequence(a: argparse.Namespace, cfg: dict[str, Any]) -> int:
    """S1, S0, S2 in fresh processes under the external watchdog; the first stop ends it."""
    refusal = gate("generate", None, a.clearance)
    cleared = json.loads(Path(a.clearance).read_text("utf-8")) if not refusal else {}
    refusal += [
        f"clearance_does_not_cover:{s}" for s in ev.SYSTEMS if s not in cleared.get("systems", [])
    ]
    if refusal:
        print(json.dumps({"refused": refusal, "started_nothing": True}))
        return 4
    root, lim = Path(a.out), cfg["limits"]
    if not outside_repo(root) or root.exists():
        print(json.dumps({"refused": ["out_not_new_or_in_repo"], "started_nothing": True}))
        return 4
    root.mkdir(parents=True)
    t_start = time.monotonic()
    results: dict[str, Any] = {}
    for step in cfg["sequence"]:
        s = step["system"]
        cap = lim["rules_system_cap_s"] if s == "S1" else lim["model_system_cap_s"]
        rules = watch.WatchRules(
            total_cap_s=lim["total_cap_s"], phase_cap_s=cap,
            startup_silence_s=lim["startup_silence_s"], request_silence_s=lim["request_silence_s"],
            clock_drift_s=lim["clock_drift_s"], swap_growth_gb=lim["swap_growth_gb"],
            pressure_critical=lim["pressure_critical"],
            pressure_warning_level=lim["pressure_warning_level"],
            pressure_warning_samples=lim["pressure_warning_samples"], grace_s=lim["grace_s"],
        )  # fmt: skip
        sys_out = root / s
        cmd = [sys.executable, str(HERE / "eval.py"), "generate", "--system", s,
               "--out", str(sys_out / "run"), "--expect-commit", a.expect_commit,
               "--clearance", a.clearance]  # fmt: skip
        if cfg["systems"][s]["needs_model"]:
            cmd += ["--model-dir", a.model_dir]
        if s == "S2":
            cmd += ["--adapter-dir", a.adapter_dir]
        hb = sys_out / "run" / "heartbeat.json"

        def read_hb(path: Path = hb) -> Any:
            return json.loads(path.read_text("utf-8"))["n"] if path.is_file() else None

        res = watch.supervise_child(
            cmd, sys_out / "watchdog", rules,
            sampler=drv.macos_sampler, read_heartbeat=read_hb,
            thermal_problems=drv.tr03_tools.parse_therm,
            marker="eval.py generate", poll_s=float(lim["poll_s"]), total_start_mono=t_start,
        )  # fmt: skip
        results[s] = res
        if res["stopped"]:
            break  # no retry, no later system; partial evidence stays
    (root / "SEQUENCE_RESULT.json").write_text(json.dumps(results, indent=1, sort_keys=True) + "\n")
    print(json.dumps(results, indent=1, sort_keys=True))
    return 1 if any(r["stopped"] for r in results.values()) else 0


def cmd_score(a: argparse.Namespace, cfg: dict[str, Any]) -> int:
    refusal = gate("score", None, a.clearance)
    out = Path(a.out)
    if not outside_repo(out) or out.exists():
        refusal.append("out_not_new_or_in_repo")
    if refusal:
        print(json.dumps({"refused": refusal, "started_nothing": True}))
        return 4
    rows, root = ho.load_rows(), Path(a.records_root)
    records: dict[str, list[dict[str, Any]]] = {}
    for s in ev.SYSTEMS:
        run = root / s / "run"
        meas = json.loads((run / "measurements.json").read_text("utf-8"))
        wd = json.loads((root / s / "watchdog" / "WATCHDOG_RESULT.json").read_text("utf-8"))
        if meas.get("status") != "completed" or wd.get("stopped"):
            print(json.dumps({"refused": [f"system_not_completed:{s}"], "started_nothing": True}))
            return 4
        records[s] = [
            json.loads(x) for x in (run / "records.jsonl").read_text("utf-8").splitlines()
        ]
    report = ev.score_systems(rows, records, bootstrap_reps=2000)
    out.write_bytes(
        (json.dumps(report, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode()
    )
    print(json.dumps({"requirements_met": report["requirements_met"], "out": out.name}))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("verify-config", "verify-inputs", "plan"):
        sub.add_parser(name)
    p = sub.add_parser("verify-model")
    p.add_argument("--model-dir", required=True)
    p.add_argument("--adapter-dir")
    p = sub.add_parser("preflight")
    p.add_argument("--expect-commit", required=True)
    p.add_argument("--model-dir")
    p.add_argument("--adapter-dir")
    p.add_argument("--out")
    p.add_argument("--clearance")
    p = sub.add_parser("generate")
    p.add_argument("--system", required=True, choices=ev.SYSTEMS)
    for opt in ("out", "expect-commit"):
        p.add_argument(f"--{opt}", required=True)
    for opt in ("model-dir", "adapter-dir", "clearance"):
        p.add_argument(f"--{opt}")
    p = sub.add_parser("sequence")
    for opt in ("out", "expect-commit", "model-dir", "adapter-dir", "clearance"):
        p.add_argument(f"--{opt}", required=True)
    p = sub.add_parser("score")
    for opt in ("records-root", "out", "clearance"):
        p.add_argument(f"--{opt}", required=True)
    a = parser.parse_args(argv)
    cfg = ev.load_config()
    if a.cmd == "verify-config":
        problems = ev.config_problems(cfg, drv.load_config())
        print(json.dumps({"problems": problems}, indent=1))
        return 1 if problems else 0
    if a.cmd == "verify-inputs":
        problems = _static_problems(cfg)
        print(json.dumps({"problems": problems}, indent=1))
        return 1 if any(problems.values()) else 0
    if a.cmd == "plan":
        plan = {k: cfg[k] for k in ("sequence", "budget", "limits", "execution")}
        print(json.dumps(plan, indent=1))
        return 0
    if a.cmd == "verify-model":
        problems = tr02.verify_model_dir(Path(a.model_dir), drv.load_config())
        if a.adapter_dir:
            problems += _adapter_problems(Path(a.adapter_dir), cfg)
        print(json.dumps({"problems": problems}, indent=1))
        return 1 if problems else 0
    if a.cmd == "generate" and cfg["systems"][a.system]["needs_model"] and not a.model_dir:
        parser.error("--model-dir is required for S0 and S2")
    if a.cmd == "generate" and a.system == "S2" and not a.adapter_dir:
        parser.error("--adapter-dir is required for S2")
    return {"preflight": cmd_preflight, "generate": cmd_generate, "sequence": cmd_sequence,
            "score": cmd_score}[a.cmd](a, cfg)  # fmt: skip


if __name__ == "__main__":
    sys.exit(main())
