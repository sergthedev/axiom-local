#!/usr/bin/env python3
"""Read-only inventory of AXIOM Studio app copies on this Mac (STUDIO-003). Changes nothing.

    uv run python studio/scripts/inventory_apps.py [--json]

Finds bundles with the identifier dev.axiom-local.studio from three independent sources (Spotlight, a bounded
walk of the usual build and application folders, Launch Services' registry) plus the Dock entries, and reports
for each: path, version, build commit, build time, whether it is ad-hoc signed and intact, size, whether a process
runs from it, and whether it is the canonical /Applications copy. Copies are never classified by file name alone.
It reads Info.plist and BUILD.json only; it does not open any user data.
"""

from __future__ import annotations

import argparse
import json
import os
import plistlib
import subprocess
import sys
from pathlib import Path

BUNDLE_ID = "dev.axiom-local.studio"
CANONICAL = Path("/Applications/AXIOM Studio.app")
LSREGISTER = "/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"


def run(*cmd: str) -> str:
    return subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout


def bundle_id(app: Path) -> str | None:
    try:
        with open(app / "Contents" / "Info.plist", "rb") as handle:
            return plistlib.load(handle).get("CFBundleIdentifier")
    except Exception:  # an unreadable Info.plist means: not a bundle we can identify
        return None


def walk(root: Path, depth: int) -> list[Path]:
    found: list[Path] = []
    if not root.is_dir():
        return found
    base = len(root.parts)
    for dirpath, dirnames, _ in os.walk(root, followlinks=False):
        here = Path(dirpath)
        if here.suffix == ".app":
            found.append(here)
            dirnames[:] = []
            continue
        if len(here.parts) - base >= depth:
            dirnames[:] = []
        dirnames[:] = [
            d for d in dirnames if d not in ("node_modules", ".git", "target", "frames", "Library")
        ]
    return found


def size_mb(path: Path) -> float:
    out = run("du", "-sk", str(path)).split()
    return round(int(out[0]) / 1024, 1) if out and out[0].isdigit() else 0.0


def describe(app: Path, running: list[str]) -> dict:
    try:
        build = json.loads((app / "Contents" / "Resources" / "BUILD.json").read_text())
    except (OSError, ValueError):
        build = {}
    try:
        with open(app / "Contents" / "Info.plist", "rb") as handle:
            info = plistlib.load(handle)
    except Exception:  # an unreadable Info.plist means: not a bundle we can identify
        info = {}
    sig = subprocess.run(
        ["codesign", "--verify", "--deep", "--strict", str(app)], capture_output=True, text=True
    )
    return {
        "path": str(app),
        "canonical": app.resolve() == CANONICAL.resolve() if CANONICAL.exists() else False,
        "version": info.get("CFBundleShortVersionString"),
        "commit": (build.get("source_commit") or "")[:12] or None,
        "dirty": build.get("source_dirty"),
        "built_utc": build.get("built_utc"),
        "intro_video_sha256": (build.get("intro_video_sha256") or "")[:12] or None,
        "signature": "intact" if sig.returncode == 0 else "NOT intact or not a finished bundle",
        "size_mb": size_mb(app),
        "running": any(str(app) in line for line in running),
        "has_bundled_runtime": (
            app / "Contents" / "Resources" / "runtime" / "bin" / "python3.12"
        ).exists(),
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    home = Path.home()
    candidates: dict[str, Path] = {}
    for line in run("mdfind", f"kMDItemCFBundleIdentifier == '{BUNDLE_ID}'").splitlines():
        if line.endswith(".app"):
            candidates[line] = Path(line)
    for root, depth in ((Path("/Applications"), 2), (home / "Applications", 2), (home / "axiom-studio-build", 5),
                        (home / "Desktop", 6), (home / "Downloads", 3), (Path("/private/tmp"), 5)):  # fmt: skip
        for app in walk(root, depth):
            if bundle_id(app) == BUNDLE_ID:
                candidates[str(app)] = app
    registered_raw = [
        ln.split("path:")[1].strip().split(" (")[0]
        for ln in run(LSREGISTER, "-dump").splitlines()
        if "path:" in ln and "AXIOM Studio" in ln
    ]
    registered = [p for p in registered_raw if Path(p).exists()]
    stale = sorted({p for p in registered_raw if not Path(p).exists()})
    dock = run("defaults", "read", "com.apple.dock", "persistent-apps")
    dock_axiom = [ln.strip() for ln in dock.splitlines() if "axiom" in ln.lower()]
    running = [
        ln
        for ln in run("ps", "-axo", "pid=,command=").splitlines()
        if "axiom-studio" in ln or "axiom_studio" in ln
    ]
    rows = sorted(
        (describe(p, running) for p in candidates.values() if p.exists()),
        key=lambda r: (not r["canonical"], r["path"]),
    )
    out = {"canonical_target": str(CANONICAL), "canonical_present": CANONICAL.exists(), "bundles": rows,
           "launch_services_registered_paths": sorted(set(registered)),
           "launch_services_stale_paths": stale, "dock_entries": dock_axiom,
           "running_processes": [ln.strip()[:160] for ln in running]}  # fmt: skip
    if args.json:
        print(json.dumps(out, indent=1))
        return 0
    print(f"canonical target {CANONICAL}: {'present' if CANONICAL.exists() else 'absent'}")
    for r in rows:
        flag = "CANONICAL" if r["canonical"] else "copy"
        print(
            f"- [{flag}] {r['path']}\n    v{r['version']} commit {r['commit']} dirty={r['dirty']} built {r['built_utc']} intro {r['intro_video_sha256']} | {r['signature']} | {r['size_mb']} MB | running={r['running']} | runtime={r['has_bundled_runtime']}"
        )
    print("Launch Services registered:", *out["launch_services_registered_paths"], sep="\n  ")
    print(
        "Launch Services stale (path no longer exists):",
        *out["launch_services_stale_paths"],
        sep="\n  ",
    )
    print("Dock entries mentioning AXIOM:", dock_axiom or "none")
    print("Running processes:", *out["running_processes"], sep="\n  ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
