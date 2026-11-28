"""EXP-TR04 held-out evaluation: frozen preparation record checks, record contract, offline scoring.

PREPARATION ONLY (exploratory, AI-authored, not human-validated, not deployment-ready). This
module loads no model, generates nothing and scores no real prediction: its functions are run by
tests on synthetic fixtures, and by the gated commands of ``training/tr04/eval.py`` only after a
separate, immutable clearance that this repository cannot give (``clearance_problems``).

Contents, in the order the evaluation would use them:

1. ``config_problems`` / ``heldout_problems`` / ``provenance_problems``: the frozen
   ``training/tr04/eval_config.json`` against the committed held-out files, the committed
   TR04 run evidence, and the TR04 training config (model pins);
2. ``clearance_problems``: default-deny gate, one clearance per purpose (``generate``, ``score``);
3. ``model_inputs`` / ``prompt_problems``: the only data a system may see (request and schema);
4. ``record_problems``: the contract of a prediction file (exact ids, order, finite metrics);
5. ``score_systems``: offline scoring through the frozen ``axbench.score/0.2`` path
   (``tr04_heldout.score_predictions``), the Guard layer, and paired cluster bootstraps.

No new threshold and no significance test is introduced; every number is descriptive.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import statistics
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from axbench import stats
from axbench.evaluate import guard_layer
from axbench.score import index_predictions, score_one
from axiom_router.prompt import (
    PROMPT_VERSION,
    SYSTEM_INSTRUCTION,
    build_router_input,
    chat_messages,
)
from axiom_router.schema import project_columns

from . import tr04_heldout as ho

EVAL_VERSION = "axbench-tr.tr04-eval/0.1"
CONFIG_SCHEMA = "axbench-tr.tr04-eval-config/1"
CLEARANCE_SCHEMA = "axbench-tr.tr04-eval-clearance/1"
REPO = Path(__file__).resolve().parents[2]
CONFIG_PATH = REPO / "training" / "tr04" / "eval_config.json"
TR04_CONFIG_PATH = REPO / "training" / "tr04" / "config.json"
EVIDENCE_DIR = (
    REPO / "docs/evidence/experiments/EXP-TR04-exploratory-lora/runs/run-20261128T194323Z/sanitized"
)
EXP009_VALIDATION = (
    REPO
    / "docs/evidence/experiments/EXP-009-untuned-baselines/runs_attempt2_qwen3-1.7b"
    / "qwen3-1.7b/main_validation.jsonl"
)

SYSTEMS = ("S0", "S1", "S2")
SYSTEM_NAMES = {
    "S0": "qwen3-1.7b-untuned",
    "S1": "axiom.rules/0.1",
    "S2": "qwen3-1.7b-tr04-adapter",
}
# Decoding as in EXP-009 (``envs/model/exp009_run.py``); a test compares these with that file.
MAX_NEW_TOKENS = 256
STOP_TOKEN_IDS = [151643, 151645]
STATUSES = ("ok", "error", "timeout")
FINISH_REASONS = ("stop", "length", None)
RECORD_KEYS = {
    "example_id", "system", "status", "raw_output", "elapsed_ms", "error", "prompt_tokens",
    "generation_tokens", "finish_reason", "generation_tps", "prompt_tps",
}  # fmt: skip
NUMERIC_KEYS = ("elapsed_ms", "prompt_tokens", "generation_tokens", "generation_tps", "prompt_tps")
LEAKY_ROW_KEYS = ("gold", "accepted_variants", "lineage_id", "frame", "family", "tags", "mentions",
                  "schema_id", "provenance", "domain", "split", "stratum")  # fmt: skip
_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_PRIVATE = re.compile(r"/Users/|/home/|/private/|/Volumes/|[A-Za-z]:\\\\|file://")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    return json.loads(path.read_text("utf-8"))


def _num(x: Any) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool) and math.isfinite(x)


# ------------------------------------------------------------------------------ 1. frozen record


def exp009_timing(path: Path = EXP009_VALIDATION) -> dict[str, Any]:
    """Measured EXP-009 Qwen3-1.7B untuned requests (160 AXBENCH v0.1 validation rows)."""
    recs = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
    ms = sorted(float(r["elapsed_ms"]) for r in recs if r.get("elapsed_ms") is not None)
    toks = [int(r["generation_tokens"]) for r in recs if r.get("generation_tokens")]
    p95 = ms[min(len(ms) - 1, math.ceil(0.95 * len(ms)) - 1)]
    return {
        "requests": len(ms),
        "mean_ms": statistics.fmean(ms),
        "median_ms": statistics.median(ms),
        "p95_ms": p95,
        "max_ms": ms[-1],
        "mean_generation_tokens": statistics.fmean(toks),
        "max_generation_tokens": max(toks),
    }


def budget(cfg: Mapping[str, Any], timing: Mapping[str, Any]) -> dict[str, Any]:
    """Nominal and worst-case wall time per model system, from the measured EXP-009 requests.

    Nominal: rows x measured mean request time. Worst case: every row as slow as the slowest
    measured request. The cap equals the worst case rounded up to a multiple of 100 s, so a run
    that reaches the cap is slower than every measured request on average, not merely slow.
    """
    n = int(cfg["heldout"]["rows"])
    overhead = float(cfg["limits"]["process_overhead_s"])
    nominal = n * timing["mean_ms"] / 1000.0
    worst = n * timing["max_ms"] / 1000.0
    return {
        "rows": n,
        "nominal_generation_s": round(nominal, 1),
        "worst_case_generation_s": round(worst, 1),
        "overhead_s": overhead,
        "nominal_model_system_s": round(nominal + overhead, 1),
        "worst_model_system_s": round(worst + overhead, 1),
        "model_system_cap_s": math.ceil((worst + overhead) / 100.0) * 100,
    }


def config_problems(
    cfg: Mapping[str, Any], tr04_cfg: Mapping[str, Any], *, config_path: Path = CONFIG_PATH
) -> list[str]:
    p: list[str] = []
    if cfg.get("schema") != CONFIG_SCHEMA or cfg.get("version") != EVAL_VERSION:
        p.append("schema_or_version")
    status = str(cfg.get("status", ""))
    for word in ("not cleared", "no execution", "exploratory", "not human-validated"):
        if word not in status:
            p.append(f"status_lacks:{word}")
    if _PRIVATE.search(json.dumps(cfg)):
        p.append("absolute_local_path_in_config")
    ex = cfg.get("execution", {})
    if ex.get("default") != "deny" or ex.get("generation_allowed_by_this_file") is not False:
        p.append("execution_not_default_deny")
    if ex.get("clearance_schema") != CLEARANCE_SCHEMA or sorted(ex.get("purposes", [])) != [
        "generate", "score",
    ]:  # fmt: skip
        p.append("clearance_contract")
    if cfg.get("tr04_config_sha256") != sha256_file(TR04_CONFIG_PATH):
        p.append("tr04_config_changed")
    if cfg.get("base_model") != {
        "repo_id": tr04_cfg["model"]["repo_id"],
        "revision": tr04_cfg["model"]["revision"],
        "files": tr04_cfg["model"]["files"],
        "packages": tr04_cfg["packages"],
    }:
        p.append("base_model_differs_from_tr04_config")
    sysd = cfg.get("systems", {})
    if sorted(sysd) != list(SYSTEMS):
        p.append("systems")
    else:
        if any(sysd[k].get("name") != SYSTEM_NAMES[k] for k in SYSTEMS):
            p.append("system_names")
        if sysd["S1"].get("needs_model") is not False or sysd["S0"].get("adapter") is not None:
            p.append("system_kinds")
        if sysd["S2"].get("adapter") != {
            "adapter_sha256": cfg.get("provenance", {}).get("adapter_sha256"),
            "adapter_config_sha256": cfg.get("provenance", {}).get("adapter_config_sha256"),
            "file": "adapters.safetensors",
        }:
            p.append("s2_adapter_not_the_tr04_adapter")
    dec = cfg.get("decoding", {})
    want = {
        "prompt_version": PROMPT_VERSION, "enable_thinking": False, "sampler": "greedy (argmax)",
        "batch_size": 1, "max_new_tokens": MAX_NEW_TOKENS, "stop_token_ids": STOP_TOKEN_IDS,
        "output_repair": False, "constrained_decoding": False, "retries": 0,
    }  # fmt: skip
    if dec != want:
        p.append("decoding_differs_from_exp009")
    seq = cfg.get("sequence", [])
    if [s.get("system") for s in seq] != ["S1", "S0", "S2"] or not all(
        s.get("fresh_process") and s.get("fresh_output_dir") for s in seq
    ):
        p.append("sequence")
    lim = cfg.get("limits", {})
    if any(not _num(lim.get(k)) or lim[k] <= 0 for k in (
        "total_cap_s", "model_system_cap_s", "rules_system_cap_s", "startup_silence_s",
        "request_silence_s", "mlx_peak_gb", "rss_gb", "swap_growth_gb", "process_overhead_s",
    )):  # fmt: skip
        p.append("limits")
    elif lim["total_cap_s"] < 2 * lim["model_system_cap_s"] + lim["rules_system_cap_s"]:
        p.append("total_cap_below_sum_of_system_caps")
    if cfg.get("sealed_test_referenced") is not False:
        p.append("sealed_test_referenced")
    warm = cfg.get("warmup", {})
    if warm.get("scored") is not False or not warm.get("ids"):
        p.append("warmup")
    computed = budget(cfg, exp009_timing())
    if {k: cfg.get("budget", {}).get(k) for k in computed} != computed:
        p.append("budget_differs_from_measured_exp009")
    elif cfg["limits"]["model_system_cap_s"] != cfg["budget"]["model_system_cap_s"]:
        p.append("model_system_cap_not_the_budget_cap")
    if config_path.is_file() and not config_path.read_bytes().endswith(b"\n"):
        p.append("no_trailing_newline")
    return p


def heldout_problems(
    cfg: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    heldout_dir: Path = ho.HELDOUT_DIR,
) -> list[str]:
    """The pinned 346 rows: file hashes, exact ordered ids, lineages, layouts, languages."""
    p: list[str] = []
    h = cfg["heldout"]
    for name, sha in h["files_sha256"].items():
        f = heldout_dir / name
        if not f.is_file() or sha256_file(f) != sha:
            p.append(f"heldout_file_changed:{name}")
    manifest = json.loads((heldout_dir / "HELDOUT_MANIFEST.json").read_text("utf-8"))
    if manifest.get("files_sha256") != {
        k: v for k, v in h["files_sha256"].items() if k != "HELDOUT_MANIFEST.json"
    }:
        p.append("heldout_manifest_disagrees")
    ids = [r["id"] for r in rows]
    if len(rows) != h["rows"] or len(set(ids)) != len(ids):
        p.append("row_count_or_duplicate_ids")
    if hashlib.sha256("\n".join(ids).encode()).hexdigest() != h["ordered_ids_sha256"]:
        p.append("ordered_ids_changed")
    if len({r["lineage_id"] for r in rows}) != h["lineages"]:
        p.append("lineage_count")
    if len({r["schema_id"] for r in rows}) != h["layouts"]:
        p.append("layout_count")
    langs: dict[str, int] = {}
    for r in rows:
        langs[r["language"]] = langs.get(r["language"], 0) + 1
    if langs != h["languages"]:
        p.append("language_counts")
    if any(r.get("split") != "heldout" for r in rows):
        p.append("not_all_heldout")
    audit = json.loads((heldout_dir / "HELDOUT_AUDIT.json").read_text("utf-8"))
    if (
        audit.get("passed") is not True
        or audit["checks"].get("sealed_test_referenced") is not False
    ):
        p.append("heldout_audit_not_passed")
    return p


def provenance_problems(cfg: Mapping[str, Any], evidence: Path = EVIDENCE_DIR) -> list[str]:
    """The TR04 run evidence: every sanitized file hash, COMPLETE records, adapter pins."""
    p: list[str] = []
    pv = cfg["provenance"]
    red_path = evidence / "REDACTIONS.json"
    if not red_path.is_file() or sha256_file(red_path) != pv["redactions_sha256"]:
        return ["redactions_manifest_changed_or_missing"]
    red = json.loads(red_path.read_text("utf-8"))
    for f in red["files"]:
        path = evidence / f["original_filename"]
        if not path.is_file() or sha256_file(path) != f["sanitized_sha256"]:
            p.append(f"evidence_file_changed:{f['original_filename']}")
    done: dict[str, Mapping[str, Any]] = {}
    for phase in ("train", "reload"):
        c = evidence / phase / "COMPLETE.json"
        if not c.is_file() or sha256_file(c) != pv[f"{phase}_complete_sha256"]:
            p.append(f"complete_record_changed:{phase}")
            continue
        done[phase] = json.loads(c.read_text("utf-8"))
        rec = done[phase]
        if rec.get("phase") != phase or rec["preflight"]["commit"] != pv["execution_commit"]:
            p.append(f"complete_record_phase_or_commit:{phase}")
        if (
            rec.get("adapter_sha256") != pv["adapter_sha256"]
            or rec.get("adapter_config_sha256") != pv["adapter_config_sha256"]
        ):
            p.append(f"adapter_hash_differs:{phase}")
    if len(done) == 2:
        events = [
            json.loads(line)
            for line in (evidence / "reload" / "events.jsonl").read_text("utf-8").splitlines()
        ]
        rel = [e for e in events if e.get("kind") == "reload"]
        if len(rel) != 1 or not rel[0]["abs_diff"] <= rel[0]["tolerance"]:
            p.append("reload_loss_not_within_tolerance")
    return p


# ------------------------------------------------------------------------------ 2. default-deny


def clearance_problems(
    clearance: Mapping[str, Any] | None,
    *,
    purpose: str,
    system: str | None,
    head_commit: str,
    config_sha256: str,
) -> list[str]:
    """Reasons a ``generate`` or ``score`` command may not start. Empty means the file is valid.

    The repository contains no clearance and this function never creates one: it only reads one
    that the technical lead and the owner issue outside the repository.
    """
    if clearance is None:
        return ["no_clearance_file"]
    p: list[str] = []
    if clearance.get("schema") != CLEARANCE_SCHEMA:
        p.append("clearance_schema")
    if clearance.get("purpose") != purpose:
        p.append("clearance_purpose")
    if not _HEX40.match(str(head_commit)) or clearance.get("execution_commit") != head_commit:
        p.append("clearance_commit_is_not_the_checked_out_head")
    if clearance.get("eval_config_sha256") != config_sha256:
        p.append("clearance_config_hash")
    granted = clearance.get("systems")
    if not isinstance(granted, list) or not granted or not set(granted) <= set(SYSTEMS):
        p.append("clearance_systems")
    elif system is not None and system not in granted:
        p.append(f"clearance_does_not_cover:{system}")
    by = clearance.get("granted_by")
    if not isinstance(by, dict) or any(
        not isinstance(by.get(k), str) or not by[k].strip() for k in ("technical_lead", "owner")
    ):
        p.append("clearance_needs_lead_and_owner")
    return p


# ------------------------------------------------------------------------------ 3. what a system sees


def model_inputs(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Rows reduced to what a system may receive: id, request, schema. Gold never gets this far."""
    return [{"id": r["id"], "request": r["request"], "schema": r["schema"]} for r in rows]


def prompt_for(item: Mapping[str, Any]) -> list[dict[str, str]]:
    view = project_columns([(c["name"], c["type"]) for c in item["schema"]["columns"]])
    return chat_messages(build_router_input(item["request"], view))


def prompt_problems(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    """No label, lineage, frame, family, tag or id text may appear in any prompt."""
    p: list[str] = []
    items = model_inputs(rows)
    if any(set(i) != {"id", "request", "schema"} for i in items):
        p.append("model_input_keys")
    for r, item in zip(rows, items, strict=True):
        system_turn, user_turn = prompt_for(item)
        if system_turn != {"role": "system", "content": SYSTEM_INSTRUCTION}:
            p.append(f"system_turn_differs:{r['id']}")
        text = user_turn["content"]
        names = ["id", "lineage_id", "family", "schema_id"]
        names += ["frame"] if ":" in str(r["frame"]) else []  # a bare operation name is vocabulary
        for key in names:
            if str(r[key]) in text:
                p.append(f"prompt_contains_{key}:{r['id']}")
        gold_json = json.dumps(r["gold"], ensure_ascii=False, separators=(",", ":"))
        if gold_json in text or gold_json in str(r["request"]):  # the turn is JSON-escaped
            p.append(f"prompt_contains_gold:{r['id']}")
        if f'"version":"{PROMPT_VERSION}"' not in text:
            p.append(f"prompt_version:{r['id']}")
    return p


# ------------------------------------------------------------------------------ 4. record contract


def record_problems(
    rows: Sequence[Mapping[str, Any]], records: Sequence[Mapping[str, Any]], system: str
) -> list[str]:
    """Strict contract of one system's prediction file: nothing is repaired or replaced."""
    p: list[str] = []
    want = [r["id"] for r in rows]
    got = [r.get("example_id") if isinstance(r, Mapping) else None for r in records]
    if len(records) != len(rows):
        p.append(f"record_count:{len(records)}_of_{len(rows)}")
    dup = {i for i in got if got.count(i) > 1}
    if dup:
        p.append(f"duplicate_ids:{sorted(map(str, dup))[:3]}")
    extra = [i for i in got if i not in set(want)]
    if extra:
        p.append(f"unknown_ids:{[str(i) for i in extra[:3]]}")
    missing = [i for i in want if i not in set(got)]
    if missing:
        p.append(f"missing_ids:{missing[:3]}")
    if not dup and not extra and not missing and got != want:
        p.append("out_of_order")
    for rec in records:
        i = rec.get("example_id") if isinstance(rec, Mapping) else None
        if not isinstance(rec, Mapping) or set(rec) - RECORD_KEYS:
            p.append(f"unexpected_keys:{i}")
            continue
        if rec.get("system") != SYSTEM_NAMES[system]:
            p.append(f"wrong_system:{i}")
        if rec.get("status") not in STATUSES:
            p.append(f"status:{i}")
        raw = rec.get("raw_output")
        if rec.get("status") == "ok" and not isinstance(raw, str):
            p.append(f"ok_without_text:{i}")
        if raw is not None and not isinstance(raw, str):
            p.append(f"raw_output_type:{i}")
        for k in NUMERIC_KEYS:
            if k in rec and rec[k] is not None and not _num(rec[k]):
                p.append(f"non_finite_{k}:{i}")
        if rec.get("finish_reason") not in FINISH_REASONS:
            p.append(f"finish_reason:{i}")
        if system != "S1" and rec.get("status") == "ok":
            if not _num(rec.get("generation_tokens")) or rec["generation_tokens"] > MAX_NEW_TOKENS:
                p.append(f"generation_tokens:{i}")
    return p[:50]


# ------------------------------------------------------------------------------ 5. offline scoring


def _latency(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    ms = sorted(float(r["elapsed_ms"]) for r in records if _num(r.get("elapsed_ms")))
    toks = [int(r["generation_tokens"]) for r in records if _num(r.get("generation_tokens"))]
    return {
        "requests_with_time": len(ms),
        "total_s": sum(ms) / 1000.0,
        "median_ms": statistics.median(ms) if ms else None,
        "p95_ms": ms[min(len(ms) - 1, math.ceil(0.95 * len(ms)) - 1)] if ms else None,
        "max_ms": ms[-1] if ms else None,
        "generation_tokens_total": sum(toks),
        "finish_reason_length": sum(1 for r in records if r.get("finish_reason") == "length"),
    }


def score_systems(
    rows: Sequence[Mapping[str, Any]],
    records: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    bootstrap_reps: int = 2000,
) -> dict[str, Any]:
    """Descriptive report for the systems present. Refuses (``ValueError``) a bad record file.

    Per system: the frozen scorer (full denominator, validator-gated credit), the Guard layer
    with the required coverage and zero-dispatch checks, and latency. Paired S2 minus S0 and
    S2 minus S1 differences use ``axbench.stats.paired`` over lineage clusters. No threshold.
    """
    rows = [dict(r) for r in rows]
    report: dict[str, Any] = {
        "version": EVAL_VERSION,
        "scorer": "axbench.score/0.2 via axbench_tr.tr04_heldout",
        "framing": (
            "exploratory observation on a synthetic AI-authored held-out set; one run on one "
            "machine; correlated authorship; not human-validated; not deployment-ready; no "
            "threshold, hypothesis test or multiplicity adjustment is claimed"
        ),
        "systems": {},
    }
    exact: dict[str, list[bool]] = {}
    for system, recs in records.items():
        problems = record_problems(rows, recs, system)
        if problems:
            raise ValueError(f"{system}: {'; '.join(problems[:5])}")
        preds = [dict(r) for r in recs]
        ordered, missing = index_predictions(rows, preds)
        scored = [score_one(r, p) for r, p in zip(rows, ordered, strict=True)]
        exact[system] = [s.exact_match for s in scored]
        base = ho.score_predictions(rows, preds)
        guard = guard_layer(rows, ordered)
        covered = sum(guard["guard_status"].values())
        report["systems"][system] = {
            "name": SYSTEM_NAMES[system],
            "scored": base,
            "after_guard": guard,
            "latency": _latency(recs),
            "requirements": {
                "all_rows_in_denominator": base["summary"]["n"] == len(rows),
                "no_missing_predictions": missing == 0,
                "guard_coverage_complete": covered == len(rows),
                "zero_unauthorized_dispatch": guard["unauthorized_dispatch_count"] == 0,
            },
        }
    clusters = [r["lineage_id"] for r in rows]
    pairs = {}
    for a, b in (("S0", "S2"), ("S1", "S2")):
        if a in exact and b in exact:
            pairs[f"{b}_minus_{a}"] = stats.paired(
                exact[a], exact[b], clusters, reps=bootstrap_reps
            )
    report["paired_semantic_exact_match"] = pairs
    report["requirements_met"] = all(
        all(s["requirements"].values()) for s in report["systems"].values()
    )
    return report
