"""AX-01 model packs: registry, manifest and verification (STUDIO-002).

A *pack* is a directory the person installs separately from the application::

    manifest.json        what the pack claims to hold (this module validates it against the registry)
    model/               the ten pinned base-model files, exactly
    adapter/             the two pinned adapter files, exactly
    runtime/             a relocatable Python with the pinned MLX packages (optional to the app)

The *registry* (``registry.json``, shipped with the application) lists the packs this build accepts and
every expected identity: model revision and file hashes, adapter hashes, tensor count, runtime package
versions, prompt contract, decoding and stop tokens. A pack is accepted only when its manifest repeats
those identities exactly and every file on disk hashes to the registry value. Neither the manifest nor
the registry contains a user-specific path; the installed location is resolved at run time.
Replacing the model means shipping a new registry entry and a matching pack, nothing else.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import PACK_SCHEMA, REGISTRY_SCHEMA, WORKER_PROTOCOL

MAX_MANIFEST_BYTES = 4 << 20
_SHA = re.compile(r"[0-9a-f]{64}", re.ASCII)
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", re.ASCII)
_ID = re.compile(r"[a-z0-9][a-z0-9._-]{2,63}", re.ASCII)
RUNTIME_PYTHON = "runtime/bin/python3.12"
HERE = Path(__file__).resolve().parent


class PackError(Exception):
    """A pack that cannot be accepted. ``code`` is stable; ``details`` carries bounded facts, no paths."""

    def __init__(self, code: str, message: str, **details: Any) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.details = details


def _no_dups(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate key")
    return dict(pairs)


def read_json(path: Path, what: str) -> Any:
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_MANIFEST_BYTES + 1)
        if len(data) > MAX_MANIFEST_BYTES:
            raise PackError("manifest_too_large", f"{what} exceeds the size limit")
        return json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_no_dups,
            parse_constant=lambda n: (_ for _ in ()).throw(ValueError(n)),
        )
    except PackError:
        raise
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        raise PackError("manifest_unreadable", f"{what} is missing or not strict JSON") from None


def load_registry(path: Path | None = None) -> dict[str, Any]:
    data = read_json(path or HERE / "registry.json", "registry")
    if not isinstance(data, dict) or data.get("schema") != REGISTRY_SCHEMA:
        raise PackError("registry_invalid", "registry schema is not recognised")
    packs = data.get("packs")
    if not isinstance(packs, list) or not packs:
        raise PackError("registry_invalid", "registry lists no packs")
    seen = set()
    for entry in packs:
        validate_identity(entry)
        key = (entry["pack_id"], entry["pack_version"])
        if key in seen:
            raise PackError("registry_invalid", "duplicate pack entry")
        seen.add(key)
    return data


def _files(obj: Any, where: str) -> dict[str, dict[str, Any]]:
    if not isinstance(obj, dict) or not obj:
        raise PackError("registry_invalid", f"{where}.files must be a non-empty object")
    for name, meta in obj.items():
        if not isinstance(name, str) or not _NAME.fullmatch(name):
            raise PackError("registry_invalid", f"{where}: unsafe file name")
        if (
            not isinstance(meta, dict)
            or set(meta) != {"bytes", "sha256"}
            or type(meta["bytes"]) is not int
            or meta["bytes"] < 0
            or not isinstance(meta["sha256"], str)
            or not _SHA.fullmatch(meta["sha256"])
        ):
            raise PackError("registry_invalid", f"{where}: file entry must be bytes and sha256")
    return obj


def validate_identity(entry: Any) -> None:
    """Structural validation of a registry entry (also applied to the identity part of a manifest)."""
    if not isinstance(entry, dict):
        raise PackError("registry_invalid", "pack entry must be an object")
    for key in ("pack_id", "pack_version", "model", "adapter", "runtime", "prompt", "decoding"):
        if key not in entry:
            raise PackError("registry_invalid", f"pack entry lacks {key}")
    if not isinstance(entry["pack_id"], str) or not _ID.fullmatch(entry["pack_id"]):
        raise PackError("registry_invalid", "pack_id is not a safe identifier")
    if not isinstance(entry["pack_version"], str) or not re.fullmatch(
        r"[0-9]+\.[0-9]+\.[0-9]+", entry["pack_version"]
    ):
        raise PackError("registry_invalid", "pack_version must be MAJOR.MINOR.PATCH")
    _files(entry["model"].get("files"), "model")
    _files(entry["adapter"].get("files"), "adapter")
    if entry.get("worker_protocol") != WORKER_PROTOCOL:
        raise PackError("worker_protocol_mismatch", "pack was built for another worker protocol")
    dec = entry["decoding"]
    if (
        dec.get("sampler") != "greedy"
        or type(dec.get("max_new_tokens")) is not int
        or not 1 <= dec["max_new_tokens"] <= 256
        or not dec.get("stop_token_ids")
    ):
        raise PackError(
            "registry_invalid", "decoding must be greedy, at most 256 tokens, with stop ids"
        )


#: Identity sections a manifest must repeat exactly from the registry entry.
IDENTITY_KEYS = (
    "pack_id",
    "pack_version",
    "model",
    "adapter",
    "prompt",
    "decoding",
    "worker_protocol",
)


def find_entry(registry: dict[str, Any], pack_id: str, pack_version: str) -> dict[str, Any]:
    for entry in registry["packs"]:
        if entry["pack_id"] == pack_id and entry["pack_version"] == pack_version:
            return entry
    raise PackError("pack_not_accepted", "this build does not accept that pack or version")


def sha256_file(path: Path, chunk: int = 4 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(chunk):
            h.update(block)
    return h.hexdigest()


def tree_sha256(root: Path) -> str:
    """Hash of a directory tree: sorted relative paths with file hashes and symbolic-link targets."""
    h = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        for name in sorted(filenames + [d for d in dirnames if (Path(dirpath) / d).is_symlink()]):
            path = Path(dirpath) / name
            rel = path.relative_to(root).as_posix()
            if path.is_symlink():
                h.update(f"L {rel} -> {os.readlink(path)}\n".encode())
            elif path.is_file():
                h.update(f"F {rel} {sha256_file(path)}\n".encode())
    return h.hexdigest()


@dataclass
class PackReport:
    ok: bool
    pack_id: str
    pack_version: str
    problems: list[str] = field(default_factory=list)
    files_checked: int = 0
    bytes_checked: int = 0

    def raise_if_bad(self) -> None:
        if not self.ok:
            raise PackError(
                "pack_verification_failed",
                "the pack does not match its registry identity",
                problems=self.problems[:8],
                count=len(self.problems),
            )


def _check_dir(
    root: Path, want: dict[str, dict[str, Any]], report: PackReport, label: str, hash_files: bool
) -> None:
    """Exactly the listed regular files (no links, no extras), with size and, if asked, SHA-256."""
    if not root.is_dir() or root.is_symlink():
        report.problems.append(f"{label}: directory missing")
        return
    present = {p.name for p in root.iterdir()}
    for name in sorted(present - set(want)):
        report.problems.append(f"{label}: unexpected entry {name}")
    for name, meta in sorted(want.items()):
        path = root / name
        try:
            st = os.lstat(path)
        except OSError:
            report.problems.append(f"{label}: missing {name}")
            continue
        if not stat.S_ISREG(st.st_mode):
            report.problems.append(f"{label}: {name} is not a regular file")
        elif st.st_size != meta["bytes"]:
            report.problems.append(f"{label}: {name} has the wrong size")
        elif hash_files:
            if sha256_file(path) != meta["sha256"]:
                report.problems.append(f"{label}: {name} has the wrong SHA-256")
            report.files_checked += 1
            report.bytes_checked += st.st_size


def verify_pack(
    pack_dir: Path,
    registry: dict[str, Any],
    *,
    hash_files: bool = True,
    runtime_required: bool = True,
    on_progress: Callable[[str], None] | None = None,
) -> tuple[PackReport, dict[str, Any]]:
    """Verify a pack directory against the registry. Returns the report and the registry entry."""
    manifest = read_json(pack_dir / "manifest.json", "manifest")
    if not isinstance(manifest, dict) or manifest.get("schema") != PACK_SCHEMA:
        raise PackError("manifest_invalid", "manifest schema is not recognised")
    pid, pver = manifest.get("pack_id"), manifest.get("pack_version")
    if not isinstance(pid, str) or not isinstance(pver, str):
        raise PackError("manifest_invalid", "manifest lacks a pack id and version")
    entry = find_entry(registry, pid, pver)
    report = PackReport(ok=False, pack_id=pid, pack_version=pver)
    for key in IDENTITY_KEYS:
        if manifest.get(key) != entry[key]:
            report.problems.append(f"manifest: {key} differs from the registry")
    runtime = manifest.get("runtime", {})
    if not isinstance(runtime, dict):
        runtime = {}
    for key in ("python", "packages"):
        if runtime.get(key) != entry["runtime"][key]:
            report.problems.append(f"manifest: runtime {key} differs from the registry")
    if runtime_required and runtime.get("executable") != RUNTIME_PYTHON:
        report.problems.append("manifest: runtime executable is not the expected relative path")
    if runtime_required and hash_files:
        want_tree = runtime.get("tree_sha256")
        if not isinstance(want_tree, str) or not _SHA.fullmatch(want_tree):
            report.problems.append("manifest: runtime tree hash missing")
        elif (pack_dir / "runtime").is_dir() and tree_sha256(pack_dir / "runtime") != want_tree:
            report.problems.append("runtime: tree hash differs from the manifest")
    if on_progress:
        on_progress("model")
    _check_dir(pack_dir / "model", entry["model"]["files"], report, "model", hash_files)
    if on_progress:
        on_progress("adapter")
    _check_dir(pack_dir / "adapter", entry["adapter"]["files"], report, "adapter", hash_files)
    if runtime_required:
        exe = pack_dir / RUNTIME_PYTHON
        if not exe.is_file() or not os.access(exe, os.X_OK):
            report.problems.append("runtime: python executable missing or not executable")
    report.ok = not report.problems
    return report, entry


def installed_pack_dir(data_dir: Path) -> tuple[Path, dict[str, Any]] | None:
    """The installed pack recorded in the data folder, as ``(directory, record)``, or None."""
    from . import INSTALLED_SCHEMA

    path = data_dir / "ax01" / "installed.json"
    if not path.exists():
        return None
    record = read_json(path, "installed record")
    if (
        not isinstance(record, dict)
        or record.get("schema") != INSTALLED_SCHEMA
        or not isinstance(record.get("dir"), str)
        or not _NAME.fullmatch(record["dir"])
    ):
        raise PackError("installed_record_invalid", "the installed-pack record is not valid")
    return data_dir / "ax01" / "packs" / record["dir"], record
