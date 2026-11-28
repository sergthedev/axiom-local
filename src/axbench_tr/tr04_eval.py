"""EXP-TR04 held-out evaluation: frozen preparation record checks, record contract, offline scoring.

PREPARATION ONLY (exploratory, AI-authored, not human-validated, not deployment-ready). This
module loads no model, generates nothing and scores no real prediction: its functions are run by
tests on synthetic fixtures, and by the gated commands of ``training/tr04/eval.py`` only after a
separate, immutable clearance that this repository cannot give (``clearance_problems``).

Contents, in the order the evaluation would use them:

1. ``config_problems`` / ``heldout_problems`` / ``provenance_problems``: the frozen
   ``training/tr04/eval_config.json`` against the committed held-out files, the committed
   TR04 run evidence, and the TR04 training config (model pins);
2. ``clearance_problems``: default-deny operational gate, one clearance per purpose
   (``generate``, ``score``), each bound to the commit, config, run identity and (for scoring) the
   immutable raw-evidence manifest. A clearance file is an **approval record that a person
   issues outside the repository, not cryptographic proof**: nothing here signs, and the code
   never creates or invents one;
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

EVAL_VERSION = "axbench-tr.tr04-eval/0.2"
CONFIG_SCHEMA = "axbench-tr.tr04-eval-config/1"
CLEARANCE_SCHEMA = "axbench-tr.tr04-eval-clearance/1"
RUN_SCHEMA = "axbench-tr.tr04-eval-run/1"
BINDING_SCHEMA = "axbench-tr.tr04-eval-binding/1"
MANIFEST_SCHEMA = "axbench-tr.tr04-eval-raw-manifest/1"
SYSTEM_FILES = (
    "binding.json", "binding.consumed",
    "run/records.jsonl", "run/warmup.jsonl", "run/measurements.json", "run/heartbeat.json",
    "watchdog/watchdog.jsonl", "watchdog/WATCHDOG_RESULT.json",
)  # fmt: skip
ROOT_FILES = ("RUN.json", "SEQUENCE_RESULT.json", "RAW_MANIFEST.json")
# What the frozen config must say about the raw evidence and the clearance contract.
RAW_EVIDENCE = {
    "run_schema": RUN_SCHEMA,
    "binding_schema": BINDING_SCHEMA,
    "manifest_schema": MANIFEST_SCHEMA,
    "per_system_files": list(SYSTEM_FILES),
    "root_files": list(ROOT_FILES),
    "clearance_fields": {
        "generate": [
            "schema",
            "purpose",
            "execution_commit",
            "eval_config_sha256",
            "systems",
            "run_id",
            "granted_by",
            "authorization_refs",
        ],
        "score": [
            "schema",
            "purpose",
            "execution_commit",
            "eval_config_sha256",
            "systems",
            "run_id",
            "granted_by",
            "authorization_refs",
            "raw_manifest_sha256",
            "generation_commit",
        ],
    },
    "gate_nature": (
        "an operational approval record issued by people outside the repository, bound to the "
        "exact commit, config hash, systems, purpose and run identity; it is not cryptographic "
        "proof, and nothing in the repository signs, creates or invents one"
    ),
}  # fmt: skip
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
MAX_PROMPT_TOKENS = 32768  # a sanity bound on one counted prompt, far above any frozen prompt
RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{7,63}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
CLEARANCE_KEYS = {
    "schema", "purpose", "execution_commit", "eval_config_sha256", "systems", "run_id",
    "granted_by", "authorization_refs", "raw_manifest_sha256", "generation_commit", "note",
    "issued_utc",
}  # fmt: skip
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
    if cfg.get("raw_evidence") != RAW_EVIDENCE:
        p.append("raw_evidence_contract")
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
    system: str | None = None,
    head_commit: str,
    config_sha256: str,
    run_id: str | None = None,
    raw_manifest_sha256: str | None = None,
    generation_commit: str | None = None,
) -> list[str]:
    """Reasons a ``generate`` or ``score`` command may not start. Empty means the file is valid.

    The repository contains no clearance and this function never creates one: it only reads one
    that the technical lead and the owner issue outside the repository. It is an operational
    approval gate (exact commit, config hash, systems, purpose, run identity, and for scoring the
    raw-evidence manifest hash), **not cryptographic proof of approval**: anyone who can write a
    file could write one, which is why the two authorization references are recorded separately
    and are checked by people, not by this code.
    """
    if clearance is None:
        return ["no_clearance_file"]
    if not isinstance(clearance, Mapping):
        return ["clearance_not_an_object"]
    p: list[str] = []
    if clearance.get("schema") != CLEARANCE_SCHEMA:
        p.append("clearance_schema")
    if set(clearance) - CLEARANCE_KEYS:
        p.append("clearance_unknown_keys")
    if clearance.get("purpose") != purpose or purpose not in ("generate", "score"):
        p.append("clearance_purpose")
    if not _HEX40.match(str(head_commit)) or clearance.get("execution_commit") != head_commit:
        p.append("clearance_commit_is_not_the_checked_out_head")
    if clearance.get("eval_config_sha256") != config_sha256:
        p.append("clearance_config_hash")
    granted = clearance.get("systems")
    if not isinstance(granted, list) or sorted(granted) != sorted(SYSTEMS):
        p.append("clearance_systems_must_be_exactly_S0_S1_S2")  # one run, all three, no subset
    elif system is not None and system not in granted:
        p.append(f"clearance_does_not_cover:{system}")
    rid = clearance.get("run_id")
    if not isinstance(rid, str) or not RUN_ID.match(rid):
        p.append("clearance_run_id")
    elif run_id is not None and rid != run_id:
        p.append("clearance_run_id_differs")
    for key in ("granted_by", "authorization_refs"):
        val = clearance.get(key)
        if not isinstance(val, dict) or any(
            not isinstance(val.get(k), str) or not val[k].strip()
            for k in ("technical_lead", "owner")
        ):
            p.append(f"clearance_needs_lead_and_owner:{key}")
    if purpose == "score":
        raw = clearance.get("raw_manifest_sha256")
        if not isinstance(raw, str) or not HEX64.match(raw):
            p.append("clearance_raw_manifest_hash")
        elif raw_manifest_sha256 is not None and raw != raw_manifest_sha256:
            p.append("clearance_raw_manifest_differs")
        gen = clearance.get("generation_commit")
        if not isinstance(gen, str) or not _HEX40.match(gen):
            p.append("clearance_generation_commit")
        elif generation_commit is not None and gen != generation_commit:
            p.append("clearance_generation_commit_differs")
    elif "raw_manifest_sha256" in clearance or "generation_commit" in clearance:
        p.append("generate_clearance_names_scoring_fields")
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


def _int_between(x: Any, low: int, high: int) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and low <= x <= high


def _record_problems_one(rec: Any, system: str) -> list[str]:
    """Field-by-field contract of one record (the id is in the message). Nothing is coerced."""
    if not isinstance(rec, Mapping):
        return ["not_an_object"]
    p: list[str] = []
    if set(rec) - RECORD_KEYS:
        return ["unexpected_keys"]
    for key in ("example_id", "system", "status"):
        if key not in rec:
            p.append(f"missing_{key}")
    if rec.get("system") != SYSTEM_NAMES[system]:
        p.append("wrong_system")
    status = rec.get("status")
    if status not in STATUSES:
        p.append("status")
    raw = rec.get("raw_output")
    if raw is not None and not isinstance(raw, str):
        p.append("raw_output_type")
    if "error" in rec and rec["error"] is not None and not isinstance(rec["error"], str):
        p.append("error_type")
    for key in ("elapsed_ms", "generation_tps", "prompt_tps"):
        v = rec.get(key)
        if v is not None and (not _num(v) or v < 0):
            p.append(f"bad_{key}")
    for key, high in (("prompt_tokens", MAX_PROMPT_TOKENS), ("generation_tokens", MAX_NEW_TOKENS)):
        v = rec.get(key)
        if v is not None and not _int_between(v, 0, high):
            p.append(f"bad_{key}")
    finish = rec.get("finish_reason")
    if finish not in FINISH_REASONS:
        p.append("finish_reason")
    if status == "ok":
        if not isinstance(raw, str):
            p.append("ok_without_text")
        if not _num(rec.get("elapsed_ms")):
            p.append("ok_without_elapsed_ms")
        if rec.get("error") is not None:
            p.append("ok_with_error")
        if system != "S1":
            for key in ("prompt_tokens", "generation_tokens", "generation_tps", "prompt_tps"):
                if rec.get(key) is None:
                    p.append(f"ok_without_{key}")
            if finish not in ("stop", "length"):
                p.append("ok_without_finish_reason")
            if finish == "length" and rec.get("generation_tokens") != MAX_NEW_TOKENS:
                p.append("length_stop_below_the_cap")
        elif finish is not None or any(
            rec.get(k) is not None for k in ("prompt_tokens", "generation_tokens")
        ):
            p.append("rules_record_with_model_fields")
    else:
        if raw is not None:
            p.append("not_ok_with_text")
        if finish is not None:
            p.append("not_ok_with_finish_reason")
        if status == "error" and not isinstance(rec.get("error"), str):
            p.append("error_without_code")
    return p


def record_problems(
    rows: Sequence[Mapping[str, Any]], records: Sequence[Mapping[str, Any]], system: str
) -> list[str]:
    """Strict contract of one system's prediction file: nothing is repaired or replaced.

    Exact ids in file order, one record per row, status/field coherence, finite non-negative
    times and rates, integral bounded token counts, a finish reason that matches the token count.
    Error rows and length-capped rows are valid records (they stay in the denominator).
    """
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
    for rec, i in zip(records, got, strict=False):
        p += [f"{x}:{i}" for x in _record_problems_one(rec, system)]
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


def _non_credit_rows(
    rows: Sequence[Mapping[str, Any]], recs: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """Error and length-capped rows, reported as the frozen scorer treats them (unchanged).

    The frozen scorer keeps every such row in the full denominator. An ``error`` record has no
    candidate and scores wrong on every metric. A length-capped output is scored on the text that
    was generated: a truncated JSON object is an ``invalid_json`` failure (wrong), and no row is
    completed, repaired, retried or dropped. Only a capped text that is by itself a complete,
    valid and correct candidate could still earn credit; ``capped_scored_exact`` counts those.
    """
    capped = [r for r in recs if r.get("finish_reason") == "length"]
    errors = [r for r in recs if r.get("status") != "ok"]
    by_id = {r["id"]: r for r in rows}
    exact = sum(1 for r in capped if score_one(by_id[r["example_id"]], dict(r)).exact_match)
    return {
        "capped_at_256_tokens": len(capped),
        "capped_ids": [r["example_id"] for r in capped][:50],
        "capped_scored_exact": exact,
        "error_or_timeout_rows": len(errors),
        "treatment": "kept in the full denominator by the frozen axbench.score/0.2; not repaired",
    }


def score_systems(
    rows: Sequence[Mapping[str, Any]],
    records: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    bootstrap_reps: int = 2000,
    expected_systems: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Descriptive report for the systems present. Refuses (``ValueError``) a bad record file.

    ``expected_systems``: the exact set the clearance authorized; a missing or extra system is an
    error, not a smaller report.

    Per system: the frozen scorer (full denominator, validator-gated credit), the Guard layer
    with the required coverage and zero-dispatch checks, and latency. Paired S2 minus S0 and
    S2 minus S1 differences use ``axbench.stats.paired`` over lineage clusters. No threshold.
    """
    rows = [dict(r) for r in rows]
    if expected_systems is not None and sorted(records) != sorted(expected_systems):
        raise ValueError(f"systems differ from the authorized set: {sorted(records)}")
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
            "non_credit_rows": _non_credit_rows(rows, recs),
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
    report["failed_requirements"] = sorted(
        f"{name}:{k}"
        for name, s in report["systems"].items()
        for k, ok in s["requirements"].items()
        if not ok
    )
    report["status"] = "requirements_met" if report["requirements_met"] else "requirements_failed"
    return report
