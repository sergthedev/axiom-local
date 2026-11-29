"""Small bounded local persistence: settings, saved results and passports (ADR 0013).

Plain JSON files in one data directory chosen by the desktop shell (``AXIOM_STUDIO_DATA_DIR``).
Every write is atomic (temporary file, flush, fsync, rename). Saved results and passports are named
by their content hash and are never overwritten with different bytes; a recent-analysis record is
created only for an analysis that was actually executed by this application. When no data directory
is configured, persistence is reported as unavailable and nothing is written.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

MAX_RECENT = 50
MAX_FILE_BYTES = 64 << 20
_SHA = re.compile(r"[0-9a-f]{64}", re.ASCII)

DEFAULT_SETTINGS: dict[str, Any] = {
    "theme": "dark",
    "language": "en",
    "left_collapsed": False,
    "inspector_collapsed": False,
    "left_width": 232,
    "inspector_width": 312,
}
_CHOICES = {"theme": ("dark", "light", "system"), "language": ("en", "tr")}
_BOUNDS = {"left_width": (200, 420), "inspector_width": (280, 560)}
_BOOLS = ("left_collapsed", "inspector_collapsed")


class StoreError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def atomic_write(path: Path, data: bytes) -> None:
    """Write ``data`` to ``path`` atomically (replaced as a whole or not at all)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def validate_settings(patch: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in patch.items():
        if key in _CHOICES:
            if value not in _CHOICES[key]:
                raise StoreError("invalid_setting", f"{key} must be one of {_CHOICES[key]}")
        elif key in _BOUNDS:
            lo, hi = _BOUNDS[key]
            if type(value) is not int or not lo <= value <= hi:
                raise StoreError("invalid_setting", f"{key} must be an integer in {lo}..{hi}")
        elif key in _BOOLS:
            if type(value) is not bool:
                raise StoreError("invalid_setting", f"{key} must be true or false")
        else:
            raise StoreError("unknown_setting", f"unknown setting {key!r}")
        clean[key] = value
    return clean


class Store:
    def __init__(self, root: str | os.PathLike[str] | None) -> None:
        self.root = Path(root) if root else None
        self._settings = dict(DEFAULT_SETTINGS)
        if self.root is not None:
            self._load_settings()

    @property
    def available(self) -> bool:
        return self.root is not None

    # ------------------------------------------------------------------ settings

    def _load_settings(self) -> None:
        assert self.root is not None
        try:
            raw = (self.root / "settings.json").read_bytes()[:MAX_FILE_BYTES]
            data = json.loads(raw)
            if isinstance(data, dict):
                self._settings.update(
                    validate_settings({k: v for k, v in data.items() if k in DEFAULT_SETTINGS})
                )
        except (OSError, ValueError, StoreError):
            self._settings = dict(DEFAULT_SETTINGS)  # unreadable or invalid: defaults, not a crash

    def settings(self) -> dict[str, Any]:
        return dict(self._settings)

    def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        clean = validate_settings(patch)
        merged = {**self._settings, **clean}
        if self.root is not None:
            body = json.dumps(merged, indent=2, sort_keys=True).encode("utf-8") + b"\n"
            atomic_write(self.root / "settings.json", body)
        self._settings = merged
        return dict(merged)

    # ------------------------------------------------------------------ results and passports

    def _blob(self, folder: str, sha: str) -> Path:
        if self.root is None:
            raise StoreError("persistence_unavailable", "no data directory is configured")
        if not _SHA.fullmatch(sha):
            raise StoreError("invalid_identity", "not a SHA-256 hex digest")
        return self.root / folder / f"{sha}.json"

    def save_blob(self, folder: str, sha: str, data: bytes) -> Path:
        """Save content-addressed bytes. An existing file must hold identical bytes."""
        path = self._blob(folder, sha)
        if path.exists():
            if path.read_bytes() != data:
                raise StoreError("identity_conflict", "a different file already has this identity")
            return path
        atomic_write(path, data)
        return path

    def load_blob(self, folder: str, sha: str) -> bytes:
        path = self._blob(folder, sha)
        try:
            with open(path, "rb") as handle:
                data = handle.read(MAX_FILE_BYTES + 1)
        except OSError as exc:
            raise StoreError(
                "not_found", f"saved file not readable ({type(exc).__name__})"
            ) from exc
        if len(data) > MAX_FILE_BYTES:
            raise StoreError("file_too_large", "saved file exceeds the size limit")
        return data

    # ------------------------------------------------------------------ recent analyses

    def recent(self) -> list[dict[str, Any]]:
        if self.root is None:
            return []
        try:
            data = json.loads((self.root / "recent.json").read_bytes()[:MAX_FILE_BYTES])
        except (OSError, ValueError):
            return []
        if not isinstance(data, list):
            return []
        return [
            e
            for e in data
            if isinstance(e, dict) and _SHA.fullmatch(str(e.get("result_sha256", "")))
        ][:MAX_RECENT]

    def add_recent(self, entry: dict[str, Any]) -> None:
        if self.root is None:
            return
        items = [e for e in self.recent() if e.get("result_sha256") != entry["result_sha256"]]
        # An entry for the same result keeps its passport link; newer runs go first.
        prior = next(
            (e for e in self.recent() if e.get("result_sha256") == entry["result_sha256"]), {}
        )
        merged = {**prior, **entry}
        items.insert(0, merged)
        body = json.dumps(items[:MAX_RECENT], indent=2, ensure_ascii=False).encode("utf-8") + b"\n"
        atomic_write(self.root / "recent.json", body)
