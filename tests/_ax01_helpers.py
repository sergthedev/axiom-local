"""Shared helpers for the AX-01 tests: a small fake pack, its registry and a fake-worker factory."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from axiom_router.prompt import PROMPT_VERSION, SYSTEM_INSTRUCTION
from axiom_studio.ax01 import WORKER_PROTOCOL
from axiom_studio.ax01.client import WorkerClient
from axiom_studio.ax01.manifest import tree_sha256
from axiom_studio.insights import PROMPT_VERSION as INSIGHT_PROMPT_VERSION
from axiom_studio.insights.model import SYSTEM_SHA256 as INSIGHT_SYSTEM_SHA256

#: AX-01 supervision (process groups, symbolic links, MLX) is macOS/POSIX only.
posix_only = pytest.mark.skipif(
    sys.platform == "win32", reason="AX-01 worker supervision is POSIX/macOS only (no Windows MLX)"
)
FAKE_WORKER = Path(__file__).parent / "fixtures" / "fake_ax01_worker.py"
MODEL_FILES = ("config.json", "tokenizer.json", "model.safetensors")
ADAPTER_FILES = ("adapters.safetensors", "adapter_config.json")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_registry_and_pack(root: Path, *, version: str = "0.0.1") -> tuple[dict[str, Any], Path]:
    """A tiny pack (a few bytes per file, this Python as its runtime) and its registry."""
    pack = root / "pack"
    (pack / "model").mkdir(parents=True)
    (pack / "adapter").mkdir()
    (pack / "runtime" / "bin").mkdir(parents=True)
    os.symlink(sys.executable, pack / "runtime" / "bin" / "python3.12")
    files: dict[str, dict[str, dict[str, Any]]] = {"model": {}, "adapter": {}}
    for folder, names in (("model", MODEL_FILES), ("adapter", ADAPTER_FILES)):
        for name in names:
            data = f"fake {folder} {name}".encode()
            (pack / folder / name).write_bytes(data)
            files[folder][name] = {"bytes": len(data), "sha256": _sha(data)}
    entry = {
        "pack_id": "ax01-test-pack",
        "pack_version": version,
        "display_name": "AX-01 test pack",
        "status": "fixture",
        "model": {
            "repo_id": "test/fake",
            "revision": "0" * 40,
            "dtype": "bfloat16",
            "files": files["model"],
        },
        "adapter": {
            "files": files["adapter"],
            "tensors": 32,
            "parameters": 458752,
            "lora": {
                "rank": 8,
                "layers": 8,
                "keys": ["self_attn.q_proj", "self_attn.v_proj"],
                "scale": 20.0,
            },
        },
        "runtime": {"python": "3.12", "packages": {"mlx": "0.32.4", "mlx-lm": "0.32.2"}},
        "prompt": {
            "version": PROMPT_VERSION,
            "system_sha256": _sha(SYSTEM_INSTRUCTION.encode()),
            "enable_thinking": False,
        },
        "decoding": {
            "sampler": "greedy",
            "max_new_tokens": 256,
            "stop_token_ids": [151643, 151645],
        },
        "worker_protocol": WORKER_PROTOCOL,
        "insight": {
            "prompt": {"version": INSIGHT_PROMPT_VERSION, "system_sha256": INSIGHT_SYSTEM_SHA256},
            "max_new_tokens": 160,
        },
    }
    registry = {"schema": "axiom.ax01-registry/1", "packs": [entry]}
    manifest = {
        "schema": "axiom.ax01-pack/1",
        **{
            k: entry[k]
            for k in (
                "pack_id",
                "pack_version",
                "model",
                "adapter",
                "prompt",
                "decoding",
                "worker_protocol",
            )
        },
        "runtime": {
            **entry["runtime"],
            "executable": "runtime/bin/python3.12",
            "tree_sha256": tree_sha256(pack / "runtime"),
        },
    }
    (pack / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return registry, pack


def fake_factory(mode: str = "ok", **env: str) -> Callable[..., WorkerClient]:
    """Client factory that runs the FAKE worker script (never the real model worker)."""

    def factory(python: Path, script: Path, *, env: dict[str, str]) -> WorkerClient:  # noqa: ARG001
        return WorkerClient(python, FAKE_WORKER, env={**env, "FAKE_AX01_MODE": mode, **extra})

    extra = dict(env)
    return factory


def no_sample(pid: int | None) -> dict[str, Any]:
    """A calm, healthy OS sample (the tests never read the real machine)."""
    return {
        "t": 0.0,
        "rss_gb": None if pid is None else 1.0,
        "swap_used_gb": 0.5,
        "pressure_level": 1,
        "thermal_throttled": False,
    }
