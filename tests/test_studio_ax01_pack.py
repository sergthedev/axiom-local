"""AX-01 model packs: registry, manifest, verification, install, remove (STUDIO-002)."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from _ax01_helpers import fake_factory, make_registry_and_pack, no_sample, posix_only
from axiom_studio.ax01.manifest import (
    PackError,
    installed_pack_dir,
    load_registry,
    read_json,
    verify_pack,
)
from axiom_studio.ax01.provider import Ax01Provider


def test_shipped_registry_pins_the_tr04_identity() -> None:
    reg = load_registry()
    (entry,) = reg["packs"]
    assert entry["model"]["revision"] == "70d244cc86ccca08cf5af4e1e306ecf908b1ad5e"
    assert len(entry["model"]["files"]) == 10
    adapter = entry["adapter"]["files"]
    assert adapter["adapters.safetensors"]["sha256"] == (
        "233de39937a249874791bb3936ce3317df9525f9e3d5e0317f86b9f4e0ec15ec"
    )
    assert adapter["adapter_config.json"]["sha256"] == (
        "f3aaa07b59a559189cbcd2af64f90ade46560fc6787eb21a63c9e54282ce3541"
    )
    assert (entry["adapter"]["tensors"], entry["adapter"]["parameters"]) == (32, 458752)
    assert entry["runtime"]["packages"] == {"mlx": "0.32.4", "mlx-lm": "0.32.2"}
    assert entry["decoding"] == {
        "sampler": "greedy",
        "max_new_tokens": 256,
        "stop_token_ids": [151643, 151645],
    }
    assert (
        entry["prompt"]["version"] == "axiom.prompt/1"
        and entry["prompt"]["enable_thinking"] is False
    )


def test_registry_and_manifest_hold_no_user_path() -> None:
    text = (Path(__file__).parents[1] / "src/axiom_studio/ax01/registry.json").read_text()
    assert "/Users/" not in text and "/home/" not in text and "C:\\" not in text


@posix_only
def test_a_valid_pack_verifies(tmp_path: Path) -> None:
    reg, pack = make_registry_and_pack(tmp_path)
    report, entry = verify_pack(pack, reg)
    assert report.ok, report.problems
    assert report.files_checked == 5 and entry["pack_id"] == "ax01-test-pack"


@pytest.mark.parametrize(
    "damage",
    [
        "bad_hash",
        "bad_size",
        "extra_model_file",
        "missing_adapter",
        "symlinked_file",
        "bad_runtime_tree",
    ],
)
@posix_only
def test_a_damaged_pack_is_refused(tmp_path: Path, damage: str) -> None:
    reg, pack = make_registry_and_pack(tmp_path)
    model = pack / "model"
    if damage == "bad_hash":
        (model / "config.json").write_bytes(b"fake model config.jsoX")  # same size, other bytes
    elif damage == "bad_size":
        (model / "config.json").write_bytes(b"short")
    elif damage == "extra_model_file":
        (model / "PROVENANCE.json").write_text("{}")
    elif damage == "missing_adapter":
        (pack / "adapter" / "adapters.safetensors").unlink()
    elif damage == "symlinked_file":
        (model / "config.json").unlink()
        os.symlink(pack / "adapter" / "adapter_config.json", model / "config.json")
    elif damage == "bad_runtime_tree":
        (pack / "runtime" / "extra.txt").write_text("x")
    report, _ = verify_pack(pack, reg)
    assert not report.ok and report.problems
    with pytest.raises(PackError) as err:
        report.raise_if_bad()
    assert err.value.code == "pack_verification_failed"


@posix_only
def test_a_manifest_that_differs_from_the_registry_is_refused(tmp_path: Path) -> None:
    reg, pack = make_registry_and_pack(tmp_path)
    manifest = json.loads((pack / "manifest.json").read_text())
    manifest["adapter"]["parameters"] = 1
    manifest["decoding"]["max_new_tokens"] = 1024
    (pack / "manifest.json").write_text(json.dumps(manifest))
    report, _ = verify_pack(pack, reg)
    assert any("adapter differs" in p for p in report.problems)
    assert any("decoding differs" in p for p in report.problems)


@posix_only
def test_unknown_pack_version_and_schema_are_refused(tmp_path: Path) -> None:
    reg, pack = make_registry_and_pack(tmp_path)
    manifest = json.loads((pack / "manifest.json").read_text())
    manifest["pack_version"] = "9.9.9"
    (pack / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(PackError) as err:
        verify_pack(pack, reg)
    assert err.value.code == "pack_not_accepted"
    manifest["schema"] = "axiom.ax01-pack/99"
    (pack / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(PackError) as err2:
        verify_pack(pack, reg)
    assert err2.value.code == "manifest_invalid"


def test_manifest_json_must_be_strict(tmp_path: Path) -> None:
    for text in ('{"a":1,"a":2}', "{NaN", '{"x": NaN}', "[1,", "x" * 10):
        (tmp_path / "m.json").write_text(text)
        with pytest.raises(PackError) as err:
            read_json(tmp_path / "m.json", "manifest")
        assert err.value.code == "manifest_unreadable"
    (tmp_path / "big.json").write_bytes(b'{"x":"' + b"a" * (5 << 20) + b'"}')
    with pytest.raises(PackError) as err:
        read_json(tmp_path / "big.json", "manifest")
    assert err.value.code == "manifest_too_large"


def test_registry_entries_are_validated() -> None:
    from axiom_studio.ax01.manifest import validate_identity

    with pytest.raises(PackError):
        validate_identity({"pack_id": "x"})
    entry = load_registry()["packs"][0]
    bad = json.loads(json.dumps(entry))
    bad["model"]["files"]["../escape"] = {"bytes": 1, "sha256": "0" * 64}
    with pytest.raises(PackError):
        validate_identity(bad)
    bad2 = json.loads(json.dumps(entry))
    bad2["decoding"]["max_new_tokens"] = 4096
    with pytest.raises(PackError):
        validate_identity(bad2)
    bad3 = json.loads(json.dumps(entry))
    bad3["worker_protocol"] = "axiom.ax01-worker/2"
    with pytest.raises(PackError) as err:
        validate_identity(bad3)
    assert err.value.code == "worker_protocol_mismatch"


def provider(tmp_path: Path, reg: dict, mode: str = "ok") -> Ax01Provider:
    return Ax01Provider(
        tmp_path / "data",
        registry=reg,
        client_factory=fake_factory(mode),
        sampler=no_sample,
        platform_ok=lambda: True,
    )


@posix_only
def test_install_copies_verifies_and_records_atomically(tmp_path: Path) -> None:
    reg, pack = make_registry_and_pack(tmp_path)
    p = provider(tmp_path, reg)
    assert p.state == "not_installed"
    out = p.install(pack)
    assert out["installed"] and out["files_verified"] == 5
    assert p.state == "installed"
    found = installed_pack_dir(tmp_path / "data")
    assert found is not None and (found[0] / "manifest.json").is_file()
    record = json.loads((tmp_path / "data/ax01/installed.json").read_text())
    assert record["dir"] == "ax01-test-pack-0.0.1"
    assert str(tmp_path) not in json.dumps(record)  # relative to the data folder, no absolute path
    assert not list((tmp_path / "data/ax01/packs").glob(".staging-*"))  # no leftover staging
    # the source is untouched and a second install replaces cleanly
    assert (pack / "manifest.json").is_file()
    assert p.install(pack)["installed"]
    assert not list((tmp_path / "data/ax01/packs").glob(".old-*"))


@posix_only
def test_a_pack_that_fails_verification_installs_nothing(tmp_path: Path) -> None:
    reg, pack = make_registry_and_pack(tmp_path)
    (pack / "model" / "config.json").write_bytes(b"fake model config.jsoX")
    p = provider(tmp_path, reg)
    with pytest.raises(PackError) as err:
        p.install(pack)
    assert err.value.code == "pack_verification_failed"
    assert p.state == "not_installed"
    assert not (tmp_path / "data/ax01/installed.json").exists()
    assert not list((tmp_path / "data/ax01/packs").glob("*")) or not any(
        not x.name.startswith(".staging") for x in (tmp_path / "data/ax01/packs").glob("*")
    )


@posix_only
def test_remove_deletes_only_the_installed_copy(tmp_path: Path) -> None:
    reg, pack = make_registry_and_pack(tmp_path)
    p = provider(tmp_path, reg)
    p.install(pack)
    assert p.remove() == {"removed": True}
    assert p.state == "not_installed" and pack.is_dir()
    assert p.remove() == {"removed": False}


@posix_only
def test_a_tampered_installed_copy_is_refused_at_load_time(tmp_path: Path) -> None:
    reg, pack = make_registry_and_pack(tmp_path)
    p = provider(tmp_path, reg)
    p.install(pack)
    installed = installed_pack_dir(tmp_path / "data")[0]  # type: ignore[index]
    (installed / "adapter" / "adapters.safetensors").write_bytes(
        b"fake adapter adapters.safetensorX"
    )
    with pytest.raises(PackError) as err:
        p.load()
    assert err.value.code == "pack_verification_failed"
    assert p.state == "error" and p.status()["error"]["code"] == "pack_verification_failed"
    shutil.rmtree(installed)
