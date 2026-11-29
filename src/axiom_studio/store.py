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
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

STORAGE_SCHEMA = "axiom.studio-store/1"
STORAGE_FILE = "storage.json"
LEGACY_FILES = ("settings.json", "recent.json")  # the unversioned layout of STUDIO-001 (schema 0)
MAX_RECENT = 50
MAX_FILE_BYTES = 64 << 20
_SHA = re.compile(r"[0-9a-f]{64}", re.ASCII)

DEFAULT_SETTINGS: dict[str, Any] = {
    "theme": "dark",
    "language": "en",
    "left_collapsed": False,
    "inspector_collapsed": False,
    "ax01_autoload": True,  # owner build: load AX-01 once after the intro and the Core handshake
    "insights_enabled": True,  # show the Insights section on the Results screen
    "insights_auto_model": False,  # ask AX-01 to prioritise automatically (off: only on request)
    "left_width": 232,
    "inspector_width": 312,
}
_CHOICES = {"theme": ("dark", "light", "system"), "language": ("en", "tr")}
_BOUNDS = {"left_width": (200, 420), "inspector_width": (280, 560)}
_BOOLS = (
    "left_collapsed",
    "inspector_collapsed",
    "ax01_autoload",
    "insights_enabled",
    "insights_auto_model",
)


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


def _utc_stamp() -> str:
    from datetime import UTC, datetime

    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def _migrate_0_to_1(root: Path) -> None:
    """Schema 0 (no marker) to 1: the file layout is identical; the version marker is what is new.

    Settings and the recent list are copied to ``backups/<utc>-schema0/`` first (results and
    passports are content-addressed and immutable, so they are never touched). The marker is
    written last, atomically:
    until it exists the data is exactly as it was.
    """
    legacy = [name for name in LEGACY_FILES if (root / name).is_file()]
    if legacy:
        backup = root / "backups" / f"{_utc_stamp()}-schema0"
        staging = backup.with_name(backup.name + ".partial")
        staging.mkdir(parents=True, exist_ok=False)
        try:
            for name in legacy:
                atomic_write(staging / name, (root / name).read_bytes())
            os.replace(staging, backup)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
    _write_marker(root)


def _write_marker(root: Path) -> None:
    body = json.dumps({"schema": STORAGE_SCHEMA}, indent=2).encode("utf-8") + b"\n"
    atomic_write(root / STORAGE_FILE, body)


#: Migrations by the schema they start from. Each one is atomic or leaves the data as it was.
MIGRATIONS: dict[int, Callable[[Path], None]] = {0: _migrate_0_to_1}
CURRENT_SCHEMA = 1


def detect_schema(root: Path) -> int | str:
    """The stored schema number, 0 for the unversioned layout, or a string reason when unusable."""
    marker = root / STORAGE_FILE
    if not marker.exists():
        return 0
    try:
        data = json.loads(marker.read_bytes()[:MAX_FILE_BYTES])
    except (OSError, ValueError):
        return "storage_unreadable"
    schema = data.get("schema") if isinstance(data, dict) else None
    if not isinstance(schema, str) or not schema.startswith("axiom.studio-store/"):
        return "storage_unrecognised"
    try:
        return int(schema.rsplit("/", 1)[1])
    except ValueError:
        return "storage_unrecognised"


class Store:
    def __init__(self, root: str | os.PathLike[str] | None) -> None:
        self.root = Path(root) if root else None
        self._settings = dict(DEFAULT_SETTINGS)
        #: Set when the data folder cannot be used safely (newer schema, unreadable marker, failed
        #: migration). Persistence is then off: nothing is read as authoritative or written.
        self.incompatible: dict[str, Any] | None = None
        self.migrated_from: int | None = None
        if self.root is not None:
            self._open_layout()
        if self.root is not None:
            self._load_settings()

    def _open_layout(self) -> None:
        assert self.root is not None
        root = self.root
        try:
            root.mkdir(parents=True, exist_ok=True)
            found = detect_schema(root)
            if isinstance(found, str):
                raise StoreError(found, "the storage marker cannot be used")
            if found > CURRENT_SCHEMA:
                raise StoreError(
                    "storage_newer",
                    f"data folder uses schema {found}; this build supports up to {CURRENT_SCHEMA}",
                )
            start = found
            for step in range(found, CURRENT_SCHEMA):
                MIGRATIONS[step](root)
            if start < CURRENT_SCHEMA:
                self.migrated_from = start
        except (OSError, StoreError, KeyError) as exc:
            code = exc.code if isinstance(exc, StoreError) else "storage_migration_failed"
            self.incompatible = {"code": code, "supported": CURRENT_SCHEMA}
            self.root = None  # fail safe: no reads or writes against a layout we cannot vouch for

    def storage_info(self) -> dict[str, Any]:
        return {
            "schema": STORAGE_SCHEMA,
            "available": self.available,
            "migrated_from": self.migrated_from,
            "incompatible": self.incompatible,
        }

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
