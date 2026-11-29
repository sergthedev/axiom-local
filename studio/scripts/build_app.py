#!/usr/bin/env python3
"""Build the standalone AXIOM Studio .app for Apple Silicon macOS (local owner build, STUDIO-002).

    uv run python studio/scripts/build_app.py --out <build folder outside the repository> [--zip]

Steps: (1) Tauri release build of the shell and web assets, app bundle only; (2) a relocatable Python
runtime with the locked Core packages and the axiom, axiom_router and axiom_studio code
(``runtime_tools.py core``), placed in ``Contents/Resources/runtime``; (3) build metadata and legal files;
(4) ad-hoc code signing of the whole bundle; (5) verification (signature, architecture, no reference to
this checkout in the launch path). Needs the build tools (Rust, Node, uv, Xcode command-line tools); the
finished app needs none of them. It is signed ad hoc for local use only: no Developer ID, no notarization.
The build never touches an installed copy of the application or any user data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STUDIO = ROOT / "studio"
APP_NAME = "AXIOM Studio.app"


def run(*cmd: str, cwd: Path | None = None, env: dict[str, str] | None = None) -> str:
    out = subprocess.run(
        cmd, cwd=cwd, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL
    )
    if out.returncode != 0:
        raise SystemExit(
            f"command failed ({out.returncode}): {' '.join(cmd[:5])}\n{(out.stdout + out.stderr)[-3000:]}"
        )
    return out.stdout + out.stderr


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(4 << 20):
            h.update(block)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--out", type=Path, required=True, help="build folder outside the repository")
    ap.add_argument(
        "--zip", action="store_true", help="also write a .zip of the app and print its SHA-256"
    )
    ap.add_argument("--skip-npm-ci", action="store_true")
    args = ap.parse_args()
    out = args.out.resolve()
    if ROOT in out.parents or out == ROOT:
        raise SystemExit("the build folder must be outside the repository")
    if platform.machine() != "arm64" or platform.system() != "Darwin":
        raise SystemExit("this build targets macOS on Apple Silicon")
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    rustup = Path("/opt/homebrew/opt/rustup/bin")
    env["PATH"] = f"{rustup}:{Path.home() / '.cargo' / 'bin'}:{env['PATH']}"
    # keep the build machine's paths out of the compiled binary
    env["RUSTFLAGS"] = f"--remap-path-prefix={ROOT}=axiom-local --remap-path-prefix={Path.home()}=~"

    commit = run("git", "rev-parse", "HEAD", cwd=ROOT).strip()
    dirty = bool(run("git", "status", "--porcelain", "--untracked-files=no", cwd=ROOT).strip())
    if not args.skip_npm_ci:
        run("npm", "ci", cwd=STUDIO, env=env)
    print("building the Tauri shell and web assets ...", flush=True)
    run("npx", "tauri", "build", "--bundles", "app", "--ci", cwd=STUDIO, env=env)
    built = STUDIO / "src-tauri" / "target" / "release" / "bundle" / "macos" / APP_NAME
    if not built.is_dir():
        raise SystemExit("tauri did not produce the app bundle")

    # The intro video is locked (STUDIO-003): the file Vite bundled must be exactly the one the manifest names.
    manifest = json.loads((STUDIO / "intro-source" / "MANIFEST.json").read_text())
    bundled = sorted((STUDIO / "dist" / "assets").glob("intro-*.mp4"))
    if len(bundled) != 1 or sha256(bundled[0]) != manifest["asset"]["sha256"]:
        raise SystemExit(
            "the bundled intro video does not match studio/intro-source/MANIFEST.json; refusing to build"
        )
    intro_sha = manifest["asset"]["sha256"]

    app = out / APP_NAME
    if app.exists():
        shutil.rmtree(app)
    run("ditto", str(built), str(app))
    res = app / "Contents" / "Resources"
    with tempfile.TemporaryDirectory() as tmp:
        runtime = Path(tmp) / "runtime"
        print("building the relocatable Core runtime ...", flush=True)
        run(
            sys.executable,
            str(STUDIO / "scripts" / "runtime_tools.py"),
            "core",
            "--dest",
            str(runtime),
        )
        run(sys.executable, str(STUDIO / "scripts" / "runtime_tools.py"), "verify", str(runtime),
            "--imports", "numpy", "scipy", "sklearn", "pydantic", "axiom", "axiom_router", "axiom_studio")  # fmt: skip
        run("ditto", str(runtime), str(res / "runtime"))
    legal = res / "legal"
    legal.mkdir(exist_ok=True)
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        shutil.copy2(ROOT / name, legal / name)
    info = {
        "app": "AXIOM Studio",
        "app_version": json.loads((STUDIO / "src-tauri" / "tauri.conf.json").read_text())[
            "version"
        ],
        "built_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "source_commit": commit,
        "source_dirty": dirty,
        "intro_video_sha256": intro_sha,
        "architecture": "arm64",
        "signing": "ad hoc (local use only); not notarized",
        "runtime": "relocatable CPython 3.12 with the packages locked in uv.lock",
    }
    (res / "BUILD.json").write_text(json.dumps(info, indent=2) + "\n")

    print("signing (ad hoc) ...", flush=True)
    run("xattr", "-cr", str(app))
    run("codesign", "--force", "--deep", "--sign", "-", "--timestamp=none", str(app))
    run("codesign", "--verify", "--deep", "--strict", "--verbose=2", str(app))
    exe = app / "Contents" / "MacOS" / "axiom-studio"
    arch = run("lipo", "-archs", str(exe)).strip()
    size_mb = sum(f.stat().st_size for f in app.rglob("*") if f.is_file()) / 1e6
    leaked = [p for p in (str(ROOT), str(Path.home())) if p.encode() in exe.read_bytes()]
    print(f"app: {app.name}  arch: {arch}  size: {size_mb:.0f} MB  signature: valid (ad hoc)")
    print(f"build paths embedded in the executable: {'yes' if leaked else 'no'}")
    if args.zip:
        archive = out / "AXIOM-Studio-arm64.zip"
        archive.unlink(missing_ok=True)
        run("ditto", "-c", "-k", "--keepParent", str(app), str(archive))
        print(
            f"zip: {archive.name}  {archive.stat().st_size / 1e6:.0f} MB  sha256 {sha256(archive)}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
