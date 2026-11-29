#!/usr/bin/env python3
"""Assemble an AX-01 model pack from local, already-downloaded assets (STUDIO-002). Writes outside the repo.

    uv run python studio/scripts/make_model_pack.py \
        --model-dir <Qwen3-1.7B folder> --adapter-dir <folder holding the two TR04 adapter files> \
        --runtime-dir <runtime built by runtime_tools.py model> --out <new pack folder>

Every input is checked against ``src/axiom_studio/ax01/registry.json`` before anything is written: the ten
base-model files and the two adapter files must match the registered size and SHA-256 exactly (other files
in the input folders, such as logs or provenance notes, are NOT copied). Nothing is downloaded, trained or
modified; the inputs are only read. The result is checked again with the same verifier the application uses.
Weights are never committed to Git: keep the output outside the repository.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from axiom_studio.ax01 import PACK_SCHEMA
from axiom_studio.ax01.manifest import (
    PackError,
    load_registry,
    sha256_file,
    tree_sha256,
    verify_pack,
)


def clone(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(["/bin/cp", "-c", "-R", str(src), str(dst)], check=True, capture_output=True)
    except subprocess.CalledProcessError:
        if src.is_dir():
            shutil.copytree(src, dst, symlinks=True)
        else:
            shutil.copy2(src, dst)


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--model-dir", type=Path, required=True)
    ap.add_argument("--adapter-dir", type=Path, required=True)
    ap.add_argument("--runtime-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--pack-id", default="ax01-tr04-qwen3-1.7b")
    args = ap.parse_args()
    registry = load_registry()
    entry = next((e for e in registry["packs"] if e["pack_id"] == args.pack_id), None)
    if entry is None:
        raise SystemExit("unknown pack id")
    if args.out.exists():
        raise SystemExit("output folder exists; choose a new one")
    for label, folder, files in (
        ("model", args.model_dir, entry["model"]["files"]),
        ("adapter", args.adapter_dir, entry["adapter"]["files"]),
    ):
        for name, meta in files.items():
            path = folder / name
            if not path.is_file() or path.is_symlink() or path.stat().st_size != meta["bytes"]:
                raise SystemExit(f"{label}: {name} is missing or has the wrong size")
            if sha256_file(path) != meta["sha256"]:
                raise SystemExit(f"{label}: {name} does not match the registered SHA-256")
    py = args.runtime_dir / "bin" / "python3.12"
    if not py.is_file():
        raise SystemExit("runtime folder has no bin/python3.12")
    for name in entry["model"]["files"]:
        clone(args.model_dir / name, args.out / "model" / name)
    for name in entry["adapter"]["files"]:
        clone(args.adapter_dir / name, args.out / "adapter" / name)
    clone(args.runtime_dir, args.out / "runtime")
    manifest = {
        "schema": PACK_SCHEMA,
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
            "tree_sha256": tree_sha256(args.out / "runtime"),
        },
        "build": {"tool": "studio/scripts/make_model_pack.py", "note": entry.get("status")},
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    try:
        report, _ = verify_pack(args.out, registry)
        report.raise_if_bad()
    except PackError as exc:
        raise SystemExit(
            f"the assembled pack failed verification: {exc.code} {exc.details}"
        ) from None
    print(f"pack ready: {report.files_checked} files, {report.bytes_checked / 1e9:.2f} GB verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
