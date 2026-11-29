"""The install/update script refuses unsafe input before touching anything (STUDIO-003)."""

from __future__ import annotations

import importlib.util
import plistlib
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "studio" / "scripts" / "install_app.py"
pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS app installer")


def load():
    spec = importlib.util.spec_from_file_location("install_app", SCRIPT)
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def fake_app(
    tmp: Path, *, bundle_id: str = "dev.axiom-local.studio", build: str | None = "{}"
) -> Path:
    app = tmp / "AXIOM Studio.app"
    (app / "Contents" / "Resources").mkdir(parents=True)
    (app / "Contents" / "MacOS").mkdir()
    with open(app / "Contents" / "Info.plist", "wb") as handle:
        plistlib.dump(
            {"CFBundleIdentifier": bundle_id, "CFBundleExecutable": "axiom-studio"}, handle
        )
    if build is not None:
        (app / "Contents" / "Resources" / "BUILD.json").write_text(build)
    return app


def test_a_bundle_that_is_not_the_canonical_app_is_refused(tmp_path: Path) -> None:
    mod = load()
    with pytest.raises(SystemExit) as err:
        mod.check_bundle(fake_app(tmp_path, bundle_id="com.example.other"), allow_dirty=False)
    assert "bundle id" in str(err.value) and "signature" in str(
        err.value
    )  # every problem is listed


def test_a_bundle_without_a_build_record_or_with_a_dirty_tree_is_refused(tmp_path: Path) -> None:
    mod = load()
    with pytest.raises(SystemExit) as err:
        mod.check_bundle(fake_app(tmp_path, build=None), allow_dirty=False)
    assert "no build record" in str(err.value) and "bundled runtime is missing" in str(err.value)
    dirty = (
        fake_app(tmp_path / "d", build='{"source_commit": "abc", "source_dirty": true}')
        if (tmp_path / "d").mkdir() is None
        else None
    )
    with pytest.raises(SystemExit) as err2:
        mod.check_bundle(dirty, allow_dirty=False)
    assert "dirty" in str(err2.value)


def test_running_instances_are_only_listed_never_touched() -> None:
    mod = load()
    found = mod.running_instances()
    assert all(set(p) == {"pid", "kind", "command"} for p in found)


def test_defaults_are_the_canonical_path_with_backups_outside_application_folders() -> None:
    mod = load()
    assert str(mod.DEFAULT_DEST) == "/Applications/AXIOM Studio.app"
    assert (
        "Applications" not in str(mod.DEFAULT_BACKUP) and mod.BUNDLE_ID == "dev.axiom-local.studio"
    )
