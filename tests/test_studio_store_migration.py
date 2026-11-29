"""Versioned local storage: migration, backup, rollback, newer-schema refusal (STUDIO-002)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from axiom_studio import store as store_module
from axiom_studio.service import Service
from axiom_studio.store import STORAGE_FILE, STORAGE_SCHEMA, Store


def legacy_folder(tmp_path: Path) -> Path:
    root = tmp_path / "data"
    root.mkdir()
    (root / "settings.json").write_text(json.dumps({"theme": "light", "language": "tr"}))
    (root / "recent.json").write_text(json.dumps([{"result_sha256": "a" * 64, "label": "kept"}]))
    (root / "results").mkdir()
    (root / "results" / ("b" * 64 + ".json")).write_bytes(b"saved result bytes")
    return root


def test_a_fresh_folder_gets_the_marker_and_no_backup(tmp_path: Path) -> None:
    st = Store(tmp_path / "fresh")
    assert st.available and st.migrated_from == 0 and st.incompatible is None
    assert json.loads((tmp_path / "fresh" / STORAGE_FILE).read_text()) == {"schema": STORAGE_SCHEMA}
    assert not (tmp_path / "fresh" / "backups").exists()


def test_an_unversioned_studio_001_folder_is_migrated_with_a_backup_and_keeps_every_byte(
    tmp_path: Path,
) -> None:
    root = legacy_folder(tmp_path)
    before = {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}
    st = Store(root)
    assert st.available and st.migrated_from == 0
    assert st.settings()["theme"] == "light" and st.settings()["language"] == "tr"  # survives
    assert st.recent()[0]["label"] == "kept"
    (backup,) = (root / "backups").iterdir()
    assert backup.name.endswith("-schema0")
    for name, data in before.items():
        assert (backup / name).read_bytes() == data  # backed up exactly
        assert (root / name).read_bytes() == data  # originals untouched by this migration
    assert (root / "results" / ("b" * 64 + ".json")).read_bytes() == b"saved result bytes"
    assert not list((root / "backups").glob("*.partial"))


def test_reopening_a_migrated_folder_does_not_migrate_or_back_up_again(tmp_path: Path) -> None:
    root = legacy_folder(tmp_path)
    Store(root)
    again = Store(root)
    assert again.available and again.migrated_from is None
    assert len(list((root / "backups").iterdir())) == 1


def test_a_failed_migration_leaves_the_data_exactly_as_it_was_and_fails_safe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = legacy_folder(tmp_path)
    before = {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}

    def boom(path: Path, data: bytes) -> None:
        if path.name == STORAGE_FILE:
            raise OSError("disk full")
        store_module.atomic_write.__wrapped__(path, data)  # type: ignore[attr-defined]

    real = store_module.atomic_write
    boom.__wrapped__ = real  # type: ignore[attr-defined]
    monkeypatch.setattr(store_module, "atomic_write", boom)
    st = Store(root)
    assert not st.available and st.incompatible["code"] == "storage_migration_failed"
    assert not (root / STORAGE_FILE).exists()  # no half-migrated marker
    for name, data in before.items():
        assert (root / name).read_bytes() == data
    assert st.settings()["theme"] == "dark"  # defaults, not a guess from unverified files


@pytest.mark.parametrize(
    ("content", "code"),
    [
        ('{"schema": "axiom.studio-store/9"}', "storage_newer"),
        ("not json", "storage_unreadable"),
        ('{"schema": "something-else/1"}', "storage_unrecognised"),
    ],
)
def test_an_incompatible_marker_turns_persistence_off_and_writes_nothing(
    tmp_path: Path, content: str, code: str
) -> None:
    root = tmp_path / "data"
    root.mkdir()
    (root / STORAGE_FILE).write_text(content)
    (root / "settings.json").write_text('{"theme": "light"}')
    st = Store(root)
    assert not st.available and st.incompatible["code"] == code
    with pytest.raises(Exception):  # noqa: B017
        st.save_blob("results", "c" * 64, b"x")
    assert (root / STORAGE_FILE).read_text() == content
    assert (root / "settings.json").read_text() == '{"theme": "light"}'
    assert not (root / "backups").exists() and not (root / "results").exists()


def test_the_service_reports_storage_state_and_capabilities_in_the_handshake(
    tmp_path: Path,
) -> None:
    root = legacy_folder(tmp_path)
    svc = Service(data_dir=root)
    hello = svc.dispatch("hello", {})
    caps = hello["capabilities"]
    assert caps["schema"] == "axiom.studio-capabilities/1"
    assert caps["storage"]["schema"] == STORAGE_SCHEMA and caps["storage"]["migrated_from"] == 0
    assert hello["persistence"] == {"available": True}
    assert "ax01_propose" in caps["operations"] and "shutdown" not in caps["operations"]
    assert caps["ax01_worker_protocol"] == "axiom.ax01-worker/1"
    assert {"service", "core", "guard_policy", "plan_policy", "prompt_contract"} <= set(
        caps["components"]
    )
    assert hello["settings"]["language"] == "tr"  # settings survived the upgrade
    newer = tmp_path / "newer"
    newer.mkdir()
    (newer / STORAGE_FILE).write_text('{"schema": "axiom.studio-store/9"}')
    refused = Service(data_dir=newer).dispatch("hello", {})
    assert refused["persistence"] == {"available": False}
    assert refused["capabilities"]["storage"]["incompatible"]["code"] == "storage_newer"


def test_the_ax01_autoload_setting_defaults_to_on_validates_and_persists(tmp_path: Path) -> None:
    from axiom_studio.store import StoreError

    st = Store(tmp_path / "data")
    assert st.settings()["ax01_autoload"] is True  # owner build: default enabled
    st.update_settings({"ax01_autoload": False})
    assert Store(tmp_path / "data").settings()["ax01_autoload"] is False  # survives a reopen
    for bad in ("yes", 1, None):
        with pytest.raises(StoreError):
            st.update_settings({"ax01_autoload": bad})
    # a settings file from before this setting existed gets the default, other values are kept
    old = tmp_path / "old"
    old.mkdir()
    (old / "settings.json").write_text('{"theme": "light", "language": "tr"}')
    reopened = Store(old).settings()
    assert (
        reopened["ax01_autoload"] is True
        and reopened["theme"] == "light"
        and reopened["language"] == "tr"
    )
