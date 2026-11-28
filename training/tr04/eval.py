"""EXP-TR04 held-out evaluation driver: PREPARED, NOT CLEARED, NOT EXECUTED.

Exploratory, AI-authored, not human-validated, not deployment-ready. This file generates nothing
by itself. The real generation can start **only** through ``sequence`` under a clearance file
issued **outside the repository** by the technical lead and the owner (exact commit, SHA-256 of
``eval_config.json``, all three systems, one run id; ``axbench_tr.tr04_eval.clearance_problems``),
and each ``generate`` child starts only inside that supervised run: it needs the one-shot
binding, token and run marker its supervisor created (``axbench_tr.tr04_eval_run``). ``generate``
accepts no clearance of its own and refuses to start when run by hand. Scoring is a separate
purpose with its own clearance, bound to the immutable raw-evidence manifest. A clearance is an
operational approval record, not cryptographic proof. The repository holds no clearance, and
preparing this driver is not one. The training driver (``tr04.py``), the held-out files, the
scorer and every threshold are used unchanged.

Commands (from the repository root, with ``uv run --locked --project envs/model python
training/tr04/eval.py <command>``):

* no weights, no generation, no clearance: ``verify-config``, ``verify-inputs``, ``plan``,
  ``verify-model`` (hashes only), ``preflight`` (reports; never starts a system) and
  ``selftest-watchdog`` (a bounded dummy child, real OS probes, no model, no benchmark row);
* gated: ``sequence`` (the frozen order S1, S0, S2, each in a fresh supervised process, ending
  in ``RAW_MANIFEST.json``), ``generate`` (internal: refuses outside a supervised run) and
  ``score`` (offline; a different clearance purpose).

Reused unchanged: the AXBENCH-TR prompt (``axiom.prompt/1``), the EXP-009 decoding settings and
in-process stop rules (``axbench.runwatch``), the Guard layer (``axbench.evaluate``), the frozen
scorer and paired bootstrap, and the TR02/TR04 verification helpers.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import secrets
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
from axbench.runwatch import SlowdownWatch, run_requests, timed_call  # noqa: E402
from axbench_tr import tr04_eval as ev  # noqa: E402
from axbench_tr import tr04_eval_run as run  # noqa: E402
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


def load_clearance(clearance_path: str | None) -> tuple[Mapping[str, Any] | None, list[str]]:
    """The clearance file, or the reason there is none. It must live outside the repository."""
    if not clearance_path:
        return None, ["no_clearance_file"]
    path = Path(clearance_path)
    if not path.is_file() or not outside_repo(path):
        return None, ["clearance_file_missing_or_inside_the_repository"]
    try:
        data = json.loads(path.read_text("utf-8"))
    except ValueError:
        return None, ["clearance_file_not_json"]
    return data, []


def gate(purpose: str, clearance_path: str | None, **bound: str | None) -> list[str]:
    """Why a gated command may not start (empty list: it may). Default deny.

    ``bound``: ``run_id``, ``raw_manifest_sha256``, ``generation_commit`` as found in the raw
    evidence, which the clearance must name exactly.
    """
    clearance, problems = load_clearance(clearance_path)
    if problems:
        return problems
    return ev.clearance_problems(
        clearance,
        purpose=purpose,
        head_commit=head_commit(),
        config_sha256=ev.sha256_file(ev.CONFIG_PATH),
        **bound,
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


def write_new(path: Path, obj: Any) -> None:
    """Exclusive create: an existing file is never overwritten."""
    with path.open("x", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


def run_generation(
    system: str,
    items: Sequence[Mapping[str, Any]],
    warmups: Sequence[Mapping[str, Any]],
    out: Path,
    loader: Callable[[], tuple[Callable[[Mapping[str, Any]], dict[str, Any]], dict[str, Any]]],
    sample: Callable[[], dict[str, Any]],
    *,
    limits: Mapping[str, Any],
    thermal_problems: Callable[[str], Sequence[str]],
    need_mlx: bool,
    meta: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """One system, one fresh output directory, rows in file order, every record kept.

    Order, all inside this process: the resource baseline is taken and checked **before** anything
    is loaded; one more check before the load; ``loader()`` (the only place a model is loaded)
    returns the request function; a check right after the load (MLX peak, resident memory); then
    warm-ups and rows, with a check after every request (warm-ups included). Any malformed sample
    or sampler failure ends the run as ``failed``; any limit ends it as ``stopped``; the partial
    records stay. Nothing is retried, repaired or replaced. ``heartbeat.json`` is rewritten after
    the load and after every request for the external watchdog (its count is warm-ups plus rows).
    """
    out.mkdir(parents=True)  # a rerun needs a new directory
    sinks = {"warmup": Sink(out / "warmup.jsonl"), "records": Sink(out / "records.jsonl")}
    slow = SlowdownWatch()
    monitor: run.EvalMonitor | None = None
    status, reason, failure = "running", None, None
    t0 = time.perf_counter()
    measurements: dict[str, Any] = {
        "version": ev.EVAL_VERSION, "system": ev.SYSTEM_NAMES[system], "status": status,
        "rows": len(items), **(meta or {}),
    }  # fmt: skip

    def beat(phase: str) -> Callable[[dict[str, Any]], None]:
        def emit(rec: dict[str, Any]) -> None:
            sinks[phase].emit(rec)
            n = sinks["warmup"].count + sinks["records"].count
            write_atomic(out / "heartbeat.json", {"n": n, "phase": phase})

        return emit

    write_atomic(out / "measurements.json", measurements)
    try:
        baseline = sample()  # before anything is loaded
        refusal = run.baseline_problems(
            baseline, need_mlx=need_mlx, rss_gb=float(limits["rss_gb"]),
            thermal_problems=thermal_problems,
        )  # fmt: skip
        if refusal:
            raise RuntimeError("baseline_refused:" + ";".join(refusal)[:200])
        monitor = run.EvalMonitor(
            baseline=baseline, rss_limit_gb=float(limits["rss_gb"]),
            mlx_peak_limit_gb=float(limits["mlx_peak_gb"]),
            swap_limit_bytes=round(float(limits["swap_growth_gb"]) * 1e9),
            need_mlx=need_mlx, thermal_problems=thermal_problems,
        )  # fmt: skip
        reason = monitor.check("before_load", sample())
        if reason is None:
            request, info = loader()
            measurements |= info
            reason = monitor.check("after_load", sample())
        if reason is None:
            write_atomic(out / "heartbeat.json", {"n": 0, "phase": "loaded"})
            # Warm-ups: fixed corpus rows disjoint from the held-out set, never scored.
            reason = run_requests(warmups, request, sample, monitor, "warmup", beat("warmup"))
        if reason is None:
            reason = run_requests(items, request, sample, monitor, "records", beat("records"), slow)
        status = "stopped" if reason else "completed"
    except BaseException as exc:  # noqa: BLE001 - the partial records stay; this run is failed
        status, failure = "failed", f"{type(exc).__name__}: {exc}"[:300]
        if not isinstance(exc, Exception):
            raise
    finally:
        for s in sinks.values():
            s.close()
        if status == "completed" and (
            sinks["records"].count != len(items) or sinks["warmup"].count != len(warmups)
        ):
            status, failure = "failed", "record_count_differs_from_rows"
        measurements |= {
            "status": status, "stop_reason": reason, "failure": failure,
            "records": sinks["records"].count, "warmups": sinks["warmup"].count,
            "seconds": time.perf_counter() - t0,
            "resource_monitor": monitor.summary() if monitor is not None else None,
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
            bad += [f"saved tensor not finite: {k}" for k, v in saved.items()
                    if not bool(np.isfinite(v).all())]  # fmt: skip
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


def make_sampler(need_mlx: bool) -> Callable[[], dict[str, Any]]:
    """The in-process resource sample of THIS process (swap, pressure, power, thermal, RSS, MLX).

    ``drv.macos_sampler`` (strict: an unreadable probe raises) gives decimal GB; the MLX peak is
    what ``mx.get_peak_memory()`` returns, in bytes, converted once in ``run.monitor_sample``.
    The EXP-009 runner module is deliberately not imported (it sets environment variables).
    """

    def peak_bytes() -> float | None:
        if not need_mlx:
            return None
        import mlx.core as mx

        return float(mx.get_peak_memory())

    def sample() -> dict[str, Any]:
        raw = drv.macos_sampler(os.getpid())
        return run.monitor_sample(raw, mlx_peak_bytes=peak_bytes(), need_mlx=need_mlx)

    return sample


# ------------------------------------------------------------------------------------ checks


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


def _adapter_problems(
    adapter_dir: Path, cfg: Mapping[str, Any], *, read_only: bool = False
) -> list[str]:
    """Exactly the two pinned files, hashed (no tensor is loaded), no links; optionally read-only.

    The real run reads the adapter from a **staging directory outside the repository** that holds
    exactly ``adapters.safetensors`` and ``adapter_config.json`` and is read-only (see
    ``EVAL_PREPARATION.md``). This function only hashes and inspects; it copies nothing.
    """
    want = cfg["systems"]["S2"]["adapter"]
    pairs = (
        (want["file"], want["adapter_sha256"]),
        (tr02.ADAPTER_CONFIG, want["adapter_config_sha256"]),
    )
    if not adapter_dir.is_dir():
        return ["adapter_dir_missing"]
    out = [] if outside_repo(adapter_dir) else ["adapter_dir_inside_the_repository"]
    for name, sha in pairs:
        f = adapter_dir / name
        if f.is_symlink():
            out.append(f"adapter_file_is_a_link:{name}")
        elif not f.is_file() or ev.sha256_file(f) != sha:
            out.append(f"adapter_file_differs:{name}")
        elif read_only and os.access(f, os.W_OK):
            out.append(f"adapter_file_writable:{name}")
    if read_only and os.access(adapter_dir, os.W_OK):
        out.append("adapter_dir_writable")
    extra = sorted(p.name for p in adapter_dir.iterdir() if p.name not in {n for n, _ in pairs})
    return out + [f"extra_adapter_dir_entry:{n}" for n in extra]


def runtime_problems() -> list[str]:
    """Actual Python, MLX and MLX-LM versions against the pins, and the offline flags, now.

    Checked in the supervisor and again in every child before anything is loaded; nothing relies
    on an imported module setting the offline variables.
    """
    versions = tr02.installed_versions()
    return tr02.verify_packages(drv.load_config(), versions) + tr02.verify_offline(os.environ)


def run_problems(
    a: argparse.Namespace, cfg: Mapping[str, Any], *, need_model: bool, need_adapter: bool
) -> list[str]:
    """Every precondition of a real run except the clearance. One list, nothing skipped."""
    p = [*tr02.verify_clean_tree(a.expect_commit, REPO)]
    p += runtime_problems()
    p += [x for v in _static_problems(cfg).values() for x in v]
    if need_model:
        model = Path(a.model_dir)
        p += [] if outside_repo(model) else ["model_dir_inside_the_repository"]
        p += tr02.verify_model_dir(model, drv.load_config())
    if need_adapter:
        p += _adapter_problems(Path(a.adapter_dir), cfg, read_only=True)
    return p


def os_baseline_problems() -> list[str]:
    try:
        base = drv.macos_sampler(None)
    except Exception as exc:  # noqa: BLE001 - an unreadable probe is a refusal
        return [f"probe_failed:{type(exc).__name__}"]
    bad = watch.sample_problem(base)
    if bad:
        return [bad]
    if base["on_battery"]:
        return ["on_battery"]
    if base["pressure_level"] != 1:
        return [f"pressure:{base['pressure_level']}"]
    return list(drv.tr03_tools.parse_therm(str(base.get("therm", ""))))


# ------------------------------------------------------------------------------------ commands


def cmd_preflight(a: argparse.Namespace, cfg: dict[str, Any]) -> int:
    """No weights are loaded and no system is started. Reports every refusal at once."""
    report: dict[str, Any] = {"static": _static_problems(cfg)}
    if a.model_dir:
        report["model"] = tr02.verify_model_dir(Path(a.model_dir), drv.load_config())
        if not outside_repo(Path(a.model_dir)):
            report["model"].append("model_dir_inside_the_repository")
    if a.adapter_dir:
        report["adapter"] = _adapter_problems(Path(a.adapter_dir), cfg)
        report["adapter_read_only_for_the_real_run"] = [
            x for x in _adapter_problems(Path(a.adapter_dir), cfg, read_only=True)
            if "writable" in x
        ]  # fmt: skip
    report["tree"] = tr02.verify_clean_tree(a.expect_commit, REPO)
    report["packages"] = tr02.verify_packages(drv.load_config(), tr02.installed_versions())
    report["offline"] = tr02.verify_offline(os.environ)
    if a.out:
        report["out_dir"] = (
            []
            if outside_repo(Path(a.out)) and not Path(a.out).exists()
            else ["out_not_new_or_in_repo"]
        )
    report["os"] = os_baseline_problems()
    report["clearance_state"] = {  # informational: never starts anything
        p: gate(p, a.clearance) for p in ("generate", "score")
    }
    informational = ("clearance_state", "static", "adapter_read_only_for_the_real_run")
    problems = {k: v for k, v in report.items() if k not in informational and v}
    problems |= {k: v for k, v in report["static"].items() if v}
    print(json.dumps({"preflight": report, "started_nothing": True}, indent=1, default=str))
    return 1 if problems else 0


def _refuse(problems: Sequence[str]) -> int:
    print(json.dumps({"refused": list(problems)[:12], "started_nothing": True}))
    return 4


def cmd_generate(a: argparse.Namespace, cfg: dict[str, Any]) -> int:
    """One system in one supervised process. Refuses unless its supervisor created this run.

    There is no clearance argument: the clearance is checked once by ``sequence``, and this
    process proves it belongs to that run with the one-shot binding, the token passed in its
    environment, its parent pid, the run marker and the frozen order.
    """
    token = os.environ.pop(run.TOKEN_ENV, None)  # not inherited by anything this process starts
    root = Path(a.run_root)
    sys_dir = root / a.system
    seq = [x["system"] for x in cfg["sequence"]]
    try:
        binding = json.loads((sys_dir / "binding.json").read_text("utf-8"))
        run_rec = json.loads((root / run.RUN_NAME).read_text("utf-8"))
    except (OSError, ValueError):
        binding = run_rec = None
    problems = run.binding_problems(
        binding, run_rec, system=a.system, token=token, parent_pid=os.getppid(),
        commit=head_commit(), config_sha256=ev.sha256_file(ev.CONFIG_PATH), sequence=seq,
        argv_marker=a.run_marker, root=root,
    )  # fmt: skip
    problems += [] if outside_repo(root) else ["run_root_inside_the_repository"]
    if a.expect_commit != head_commit():
        problems.append("expect_commit_is_not_the_checked_out_head")
    if problems:
        return _refuse(problems)
    needs_model = bool(cfg["systems"][a.system]["needs_model"])
    problems = run_problems(a, cfg, need_model=needs_model, need_adapter=a.system == "S2")
    problems += os_baseline_problems()
    if problems:
        return _refuse(problems)
    problems = run.consume_binding(sys_dir)  # one shot: from here on this authorization is spent
    if problems:
        return _refuse(problems)
    items, warm = _inputs(cfg)
    hp = drv.load_config()["hyperparameters"]

    def loader():
        router = None
        if needs_model:
            adapter = Path(a.adapter_dir) if a.system == "S2" else None
            router = EvalRouter(Path(a.model_dir), adapter, hp)
        info = {"load_seconds": router.load_seconds if router else 0.0}
        return make_request(a.system, router.generate if router else None), info

    meta = {
        "run_id": run_rec["run_id"], "execution_commit": head_commit(),
        "eval_config_sha256": ev.sha256_file(ev.CONFIG_PATH), "packages_verified": True,
        "offline_verified": True, "model_verified": needs_model,
        "adapter_verified": a.system == "S2",
    }  # fmt: skip
    done = run_generation(
        a.system, items, warm, sys_dir / "run", loader, make_sampler(needs_model),
        limits=cfg["limits"], thermal_problems=drv.tr03_tools.parse_therm, need_mlx=needs_model,
        meta=meta,
    )  # fmt: skip
    print(json.dumps({k: done[k] for k in ("system", "status", "stop_reason", "records")}))
    return 0 if done["status"] == "completed" else 3


def watch_rules(cfg: Mapping[str, Any], system: str) -> watch.WatchRules:
    lim = cfg["limits"]
    cap = lim["rules_system_cap_s"] if system == "S1" else lim["model_system_cap_s"]
    return watch.WatchRules(
        total_cap_s=lim["total_cap_s"], phase_cap_s=cap,
        startup_silence_s=lim["startup_silence_s"], request_silence_s=lim["request_silence_s"],
        clock_drift_s=lim["clock_drift_s"], swap_growth_gb=lim["swap_growth_gb"],
        rss_gb=lim["rss_gb"], pressure_critical=lim["pressure_critical"],
        pressure_warning_level=lim["pressure_warning_level"],
        pressure_warning_samples=lim["pressure_warning_samples"], grace_s=lim["grace_s"],
    )  # fmt: skip


def cmd_sequence(a: argparse.Namespace, cfg: dict[str, Any]) -> int:
    """S1, S0, S2 in fresh supervised processes; the first stop ends it; then the manifest."""
    refusal = gate("generate", a.clearance)
    clearance, _ = load_clearance(a.clearance)
    root = Path(a.out)
    refusal += [] if outside_repo(root) and not root.exists() else ["out_not_new_or_in_repo"]
    if refusal:
        return _refuse(refusal)
    refusal = run_problems(a, cfg, need_model=True, need_adapter=True)
    refusal += os_baseline_problems()
    if refusal:
        return _refuse(refusal)
    assert clearance is not None
    run_id = clearance["run_id"]
    commit, config_sha = head_commit(), ev.sha256_file(ev.CONFIG_PATH)
    seq = [x["system"] for x in cfg["sequence"]]
    root.mkdir(parents=True)
    write_new(root / run.RUN_NAME, run.make_run_record(
        run_id=run_id, commit=commit, config_sha256=config_sha, sequence=seq,
        supervisor_pid=os.getpid(),
    ))  # fmt: skip
    rows = ho.load_rows()
    ctx = run.RunContext(cfg, rows, run_id, commit, config_sha)
    t_start = time.monotonic()  # the total budget starts at the first launch
    results: dict[str, Any] = {}
    for position, s in enumerate(seq):
        sys_dir = root / s
        sys_dir.mkdir()
        token = secrets.token_hex(32)
        marker = f"tr04eval-{run_id}-{s}"
        write_new(sys_dir / "binding.json", run.make_binding(
            run_id=run_id, system=s, position=position, commit=commit, config_sha256=config_sha,
            token=token, supervisor_pid=os.getpid(), marker=marker, sequence=seq,
        ))  # fmt: skip
        cmd = [sys.executable, str(HERE / "eval.py"), "generate", "--system", s,
               "--run-root", str(root), "--expect-commit", a.expect_commit,
               "--run-marker", marker]  # fmt: skip
        if cfg["systems"][s]["needs_model"]:
            cmd += ["--model-dir", a.model_dir]
        if s == "S2":
            cmd += ["--adapter-dir", a.adapter_dir]
        env = {
            **os.environ,
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            run.TOKEN_ENV: token,
        }
        hb = sys_dir / "run" / "heartbeat.json"

        def read_hb(path: Path = hb) -> Any:
            return json.loads(path.read_text("utf-8"))["n"] if path.is_file() else None

        res = watch.supervise_child(
            cmd, sys_dir / "watchdog", watch_rules(cfg, s),
            sampler=drv.macos_sampler, read_heartbeat=read_hb,
            thermal_problems=drv.tr03_tools.parse_therm, marker=marker,
            poll_s=float(cfg["limits"]["poll_s"]), total_start_mono=t_start, env=env,
            outputs_problems=lambda d=sys_dir, system=s: run.run_output_problems(d, system, ctx),
        )  # fmt: skip
        results[s] = res
        if res["stopped"]:
            break  # no retry, no later system; partial evidence stays
    write_new(root / run.SEQUENCE_NAME, {"sequence": list(results), "results": results})
    done = list(results) == seq and not any(r["stopped"] for r in results.values())
    out: dict[str, Any] = {"completed": done, "systems": results}
    if done:
        manifest = run.build_manifest(root, ctx, results)
        write_new(root / run.MANIFEST_NAME, manifest)
        out["raw_manifest_sha256"] = ev.sha256_file(root / run.MANIFEST_NAME)
        out["manifest_problems"] = run.manifest_problems(root, manifest, ctx)
        done = not out["manifest_problems"]
    print(json.dumps(out, indent=1, sort_keys=True))
    return 0 if done else 1


def cmd_score(a: argparse.Namespace, cfg: dict[str, Any]) -> int:
    """Offline scoring of verified raw evidence under its own clearance. Failing is not exit 0."""
    root, out = Path(a.records_root), Path(a.out)
    refusal = [] if outside_repo(root) and root.is_dir() else ["records_root_missing_or_in_repo"]
    refusal += [] if outside_repo(out) and not out.exists() else ["out_not_new_or_in_repo"]
    manifest_path = root / run.MANIFEST_NAME
    manifest: Any = None
    try:
        manifest = json.loads(manifest_path.read_text("utf-8"))
    except (OSError, ValueError):
        refusal.append("raw_manifest_missing_or_not_json")
    if refusal:
        return _refuse(refusal)
    clearance, _ = load_clearance(a.clearance)
    raw_sha = ev.sha256_file(manifest_path)
    refusal = gate(
        "score", a.clearance, run_id=str(manifest.get("run_id")), raw_manifest_sha256=raw_sha,
        generation_commit=str(manifest.get("execution_commit")),
    )  # fmt: skip
    refusal += tr02.verify_clean_tree(a.expect_commit, REPO)
    refusal += [x for v in _static_problems(cfg).values() for x in v]
    if refusal:
        return _refuse(refusal)
    assert clearance is not None
    rows = ho.load_rows()
    ctx = run.RunContext(
        cfg, rows, clearance["run_id"], clearance["generation_commit"],
        ev.sha256_file(ev.CONFIG_PATH),
    )  # fmt: skip
    refusal = run.manifest_problems(root, manifest, ctx)  # hashes, identity, completeness
    if refusal:
        return _refuse(refusal)
    records = {
        s: [
            json.loads(x)
            for x in (root / s / "run" / "records.jsonl").read_text("utf-8").splitlines()
        ]
        for s in ev.SYSTEMS
    }
    identity = {
        "run_id": ctx.run_id, "raw_manifest_sha256": raw_sha, "generation_commit": ctx.commit,
        "scoring_commit": head_commit(), "eval_config_sha256": ctx.config_sha256,
        "systems": sorted(ev.SYSTEMS), "clearance_purpose": "score",
    }  # fmt: skip
    try:
        report = ev.score_systems(
            rows, records, bootstrap_reps=2000, expected_systems=clearance["systems"]
        )
    except ValueError as exc:  # a failed scoring is a recorded failure, not a silent success
        report = {"status": "scoring_refused", "requirements_met": False, "problem": str(exc)[:300]}
    report["identity"] = identity
    with out.open("x", encoding="utf-8") as fh:
        fh.write(json.dumps(report, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    ok = report.get("requirements_met") is True
    print(json.dumps({"status": report["status"], "requirements_met": ok, "out": out.name}))
    return 0 if ok else 1


# ------------------------------------------------------------------ no-weight watchdog self-test

DUMMY_CHILD = """
import json, subprocess, sys, time
hb, mode, marker = sys.argv[1], sys.argv[2], sys.argv[3]
def beat(n):
    open(hb, "w").write(json.dumps({"n": n}))
if mode == "ok":
    for n in range(1, 4):
        beat(n)
        time.sleep(0.6)
    sys.exit(0)
beat(1)
subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", marker])
time.sleep(600)
"""


def selftest_watchdog(
    out: Path, *, sampler: Callable[[int | None], Any], thermal_problems: Callable[[str], Any]
) -> dict[str, Any]:
    """A bounded dummy child under the real watchdog: clean exit, hang, scoped cleanup.

    No model, no MLX, no benchmark row, no clearance. ``out`` must be a new directory outside the
    repository. The dummy child is a tiny Python process; the "hang" case also starts one
    grandchild carrying the run marker, and a **bystander** carrying the same marker text outside
    the child's process tree is started here and must still be alive afterwards.
    """
    out.mkdir(parents=True)
    marker = f"tr04selftest-{secrets.token_hex(6)}"
    rules = watch.WatchRules(
        total_cap_s=120, phase_cap_s=60, startup_silence_s=20, request_silence_s=4,
        clock_drift_s=30, swap_growth_gb=2.0, rss_gb=11.0, grace_s=5,
    )  # fmt: skip
    bystander = subprocess.Popen(
        [sys.executable, "-I", "-c", "import time; time.sleep(600)", marker]
    )
    cases: dict[str, Any] = {}
    try:
        for mode in ("ok", "hang"):
            d = out / mode
            d.mkdir()
            hb = d / "hb.json"

            def read_hb(path: Path = hb) -> Any:
                return json.loads(path.read_text("utf-8"))["n"] if path.is_file() else None

            cases[mode] = watch.supervise_child(
                [sys.executable, "-I", "-c", DUMMY_CHILD, str(hb), mode, f"{marker}-{mode}"],
                d / "watchdog", rules, sampler=sampler, read_heartbeat=read_hb,
                thermal_problems=thermal_problems, marker=f"{marker}-{mode}", poll_s=0.5,
            )  # fmt: skip
        alive = bystander.poll() is None
        leftovers = [p for p, _ in watch.find_survivors(os.getpid(), marker) if p != bystander.pid]
    finally:
        bystander.kill()
        bystander.wait()
    ok, hang = cases["ok"], cases["hang"]
    checks = {
        "clean_exit_is_success": ok["stopped"] is False and ok["child_exit_code"] == 0,
        "clean_exit_last_heartbeat_3": ok["last_heartbeat"] == 3,
        "hang_is_stopped_as_silent": bool(hang["reason"])
        and str(hang["reason"]).startswith("child_silent"),
        "hang_stopped_promptly": hang["elapsed_s"] < 30,
        "hang_grandchild_found_and_removed": hang["survivors_found"] >= 1
        and hang["survivors_remaining"] == 0,
        "bystander_outside_the_tree_untouched": alive,
        "no_leftover_with_the_marker_in_the_tree": leftovers == [],
    }
    return {"cases": cases, "checks": checks, "passed": all(checks.values())}


def cmd_selftest(a: argparse.Namespace, cfg: dict[str, Any]) -> int:
    out = Path(a.out)
    if not outside_repo(out) or out.exists():
        return _refuse(["out_not_new_or_in_repo"])
    problems = os_baseline_problems()
    if problems:
        return _refuse(problems)
    result = selftest_watchdog(
        out, sampler=drv.macos_sampler, thermal_problems=drv.tr03_tools.parse_therm
    )
    write_new(out / "SELFTEST_RESULT.json", result)
    print(json.dumps({"passed": result["passed"], "checks": result["checks"]}, indent=1))
    return 0 if result["passed"] else 1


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
    for opt in ("model-dir", "adapter-dir", "out", "clearance"):
        p.add_argument(f"--{opt}")
    p = sub.add_parser("selftest-watchdog")
    p.add_argument("--out", required=True)
    p = sub.add_parser("generate", help="internal: refuses unless started by its supervisor")
    p.add_argument("--system", required=True, choices=ev.SYSTEMS)
    for opt in ("run-root", "expect-commit", "run-marker"):
        p.add_argument(f"--{opt}", required=True)
    for opt in ("model-dir", "adapter-dir"):
        p.add_argument(f"--{opt}")
    p = sub.add_parser("sequence")
    for opt in ("out", "expect-commit", "model-dir", "adapter-dir", "clearance"):
        p.add_argument(f"--{opt}", required=True)
    p = sub.add_parser("score")
    for opt in ("records-root", "out", "clearance", "expect-commit"):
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
        plan = {k: cfg[k] for k in ("sequence", "budget", "limits", "execution", "raw_evidence")}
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
            "score": cmd_score, "selftest-watchdog": cmd_selftest}[a.cmd](a, cfg)  # fmt: skip


if __name__ == "__main__":
    sys.exit(main())
