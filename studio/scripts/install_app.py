#!/usr/bin/env python3
"""Install or update the ONE canonical AXIOM Studio app, with backup and rollback (STUDIO-003).

    uv run python studio/scripts/install_app.py --app "<built>/AXIOM Studio.app" --plan      # show what would happen
    uv run python studio/scripts/install_app.py --app "<built>/AXIOM Studio.app" --yes       # do it
    uv run python studio/scripts/install_app.py --restore <archive.zip> --yes                # roll back
    uv run python studio/scripts/install_app.py --status                                     # what is installed, what is running

Target (default): /Applications/AXIOM Studio.app, bundle id dev.axiom-local.studio. What it does, in order:

1. Checks the new bundle (ad-hoc signature intact, arm64, bundle id, build record, clean source tree, bundled
   runtime present). Nothing is touched if a check fails.
2. Looks for instances running from the TARGET bundle (other copies are only reported). It never kills anything: with --quit-running it asks them to quit
   politely (the app stops its AX-01 worker and every child it owns) and waits; otherwise it stops and says so.
3. Backs up the current app (a .zip outside every application search path) and the user's data folder (settings,
   saved results and passports, the installed-pack record; the multi-gigabyte model pack is NOT copied: it is not
   user data and its originals are untouched). The backup folder defaults to ~/axiom-studio-build/rollback.
4. Stages the new bundle outside the application folder, verifies it, swaps it in with renames (so the target is never half-written),
   verifies it, registers it with Launch Services, and only then removes the replaced bundle (its backup exists).
5. Writes a line to install-log.jsonl in the backup folder. It never touches the Dock, the data folder's contents,
   the model pack, source CSVs, the repository or any other AXIOM app copy. It does not need sudo when the
   target folder is writable by you (it is, for administrators); if not, it stops and says so.

Restore: --restore <archive> puts a backed-up app back by the same safe swap (the current app is archived first).
Build the app with studio/scripts/build_app.py; update flow: docs/studio/INSTALL.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

BUNDLE_ID = "dev.axiom-local.studio"
DEFAULT_DEST = Path("/Applications/AXIOM Studio.app")
DEFAULT_BACKUP = Path.home() / "axiom-studio-build" / "rollback"
DATA_DIR = Path.home() / "Library" / "Application Support" / BUNDLE_ID


def run(*cmd: str, check: bool = True) -> subprocess.CompletedProcess:
    out = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if check and out.returncode != 0:
        raise SystemExit(
            f"failed ({out.returncode}): {' '.join(cmd[:4])}\n{(out.stdout + out.stderr)[-1500:]}"
        )
    return out


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(4 << 20):
            h.update(block)
    return h.hexdigest()


def stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def read_build(app: Path) -> dict:
    try:
        return json.loads((app / "Contents" / "Resources" / "BUILD.json").read_text())
    except (OSError, ValueError):
        return {}


def read_plist(app: Path) -> dict:
    try:
        with open(app / "Contents" / "Info.plist", "rb") as handle:
            return plistlib.load(handle)
    except (OSError, plistlib.InvalidFileException):
        return {}


def check_bundle(app: Path, allow_dirty: bool) -> dict:
    """Refuse anything that is not a clean, intact, arm64 AXIOM Studio bundle with its runtime."""
    problems = []
    if not app.is_dir():
        raise SystemExit(f"not an app bundle: {app.name}")
    info, build = read_plist(app), read_build(app)
    if info.get("CFBundleIdentifier") != BUNDLE_ID:
        problems.append(f"bundle id is {info.get('CFBundleIdentifier')}, expected {BUNDLE_ID}")
    if run("codesign", "--verify", "--deep", "--strict", str(app), check=False).returncode != 0:
        problems.append("code signature does not verify")
    exe = app / "Contents" / "MacOS" / info.get("CFBundleExecutable", "axiom-studio")
    if run("lipo", "-archs", str(exe), check=False).stdout.strip() != "arm64":
        problems.append("executable is not arm64 only")
    if not (app / "Contents" / "Resources" / "runtime" / "bin" / "python3.12").is_file():
        problems.append("bundled runtime is missing")
    if not build.get("source_commit"):
        problems.append("no build record (BUILD.json)")
    if build.get("source_dirty") and not allow_dirty:
        problems.append("built from a dirty source tree (use --allow-dirty to accept)")
    if not build.get("intro_video_sha256"):
        problems.append("build record lacks the intro video hash")
    if problems:
        raise SystemExit("refusing to install:\n  - " + "\n  - ".join(problems))
    return {"info": info, "build": build}


def running_instances() -> list[dict]:
    """AXIOM Studio processes (any copy) and AX-01 workers, found by executable path; read-only."""
    out = run("ps", "-axo", "pid=,ppid=,command=", check=False).stdout.splitlines()
    found = []
    for line in out:
        parts = line.strip().split(None, 2)
        if len(parts) < 3:
            continue
        pid, ppid, command = parts
        if (
            "AXIOM Studio.app/Contents/MacOS/axiom-studio" in command
            or "target/debug/axiom-studio" in command
        ):
            found.append({"pid": int(pid), "kind": "app", "command": command[:160]})
        elif "ax01/worker.py" in command:
            found.append({"pid": int(pid), "kind": "ax01-worker", "command": command[:160]})
        elif "-m axiom_studio" in command:
            found.append({"pid": int(pid), "kind": "service", "command": command[:160]})
    return found


def instances_of(app: Path) -> list[dict]:
    """Processes started from this exact bundle (other copies are not affected by replacing this one)."""
    return [p for p in running_instances() if str(app) in p["command"]]


def quit_politely(app: Path, timeout: float = 45.0) -> None:
    """Ask the instance running from this bundle (by path, never the others) to quit; wait for its children."""
    run("osascript", "-e", f'tell application "{app}" to quit', check=False)
    t0 = time.time()
    while time.time() - t0 < timeout:
        if not instances_of(app):
            return
        time.sleep(0.5)
    left = instances_of(app)
    raise SystemExit(
        f"AXIOM Studio is still running after {timeout:.0f} s (pids {[p['pid'] for p in left]}); nothing was changed. Quit it yourself and retry."
    )


def archive(src: Path, dest: Path) -> dict:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run("ditto", "-c", "-k", "--keepParent", str(src), str(dest))
    if run("unzip", "-tq", str(dest), check=False).returncode != 0:
        raise SystemExit(f"the archive {dest.name} did not verify; aborting before any change")
    return {"file": dest.name, "bytes": dest.stat().st_size, "sha256": sha256(dest)}


def backup_data(backup: Path, tag: str) -> dict | None:
    if not DATA_DIR.is_dir():
        return None
    work = backup / f".data-{tag}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    target = work / DATA_DIR.name
    # everything except the model pack payload (not user data; originals remain wherever they are)
    shutil.copytree(
        DATA_DIR, target, symlinks=True, ignore=shutil.ignore_patterns("packs", "cache")
    )
    info = archive(target, backup / f"AXIOM-Studio-data-{tag}.zip")
    shutil.rmtree(work)
    return info


def swap_in(staged: Path, dest: Path, tag: str) -> Path:
    """dest -> dest.replaced, staged -> dest (two renames inside one folder); returns the replaced path."""
    replaced = dest.with_name(f".{dest.name}.replaced-{tag}")
    had_old = dest.exists()
    try:
        if had_old:
            os.rename(dest, replaced)
        os.rename(staged, dest)
    except OSError as exc:
        if had_old and replaced.exists() and not dest.exists():
            os.rename(replaced, dest)  # put the old one back
        raise SystemExit(
            f"could not swap the bundle in ({exc}); the previous app was restored. Is {dest.parent} writable by you?"
        ) from None
    return replaced


LSREGISTER = "/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"


def unregister(path: Path) -> None:
    """Drop a transient bundle path from Launch Services so it never shows up as a second "AXIOM Studio"."""
    run(LSREGISTER, "-u", str(path), check=False)


def log(backup: Path, entry: dict) -> None:
    backup.mkdir(parents=True, exist_ok=True)
    with open(backup / "install-log.jsonl", "a") as handle:
        handle.write(json.dumps(entry) + "\n")


def describe(app: Path) -> str:
    b = read_build(app)
    return f"{b.get('app_version', '?')} commit {str(b.get('source_commit', '?'))[:12]} built {b.get('built_utc', '?')}"


def install(args: argparse.Namespace, source: Path) -> None:
    dest = args.dest
    backup = args.backup_dir
    new = check_bundle(source, args.allow_dirty)
    old_desc = describe(dest) if dest.exists() else "none installed"
    others = [
        p for p in running_instances() if p["kind"] == "app" and str(dest) not in p["command"]
    ]
    live = instances_of(dest) if dest.exists() else []
    print(
        f"new bundle : {describe(source)} (intro video {new['build']['intro_video_sha256'][:12]}…)"
    )
    print(f"installed  : {old_desc}")
    print(f"target     : {dest}")
    print(f"backup dir : {backup}")
    print(f"running from the target: {[(p['kind'], p['pid']) for p in live] or 'nothing'}")
    if others:
        print(
            f"note: other AXIOM Studio copies are running (pids {[p['pid'] for p in others]}); they are not touched, but quit them before opening the installed app (same bundle id)."
        )
    if args.plan:
        print(
            "plan: archive the installed app and the data folder (without the model pack), stage the new bundle, swap, verify, register."
        )
        return
    if not args.yes:
        raise SystemExit("add --yes to proceed (or --plan to only look)")
    if live:
        if not args.quit_running:
            raise SystemExit(
                "the target app is running; quit it (it stops its model worker too) or pass --quit-running to ask it to quit politely. Nothing was changed."
            )
        quit_politely(dest)
    tag = stamp()
    entry = {
        "utc": tag,
        "action": "install",
        "new": new["build"].get("source_commit"),
        "old": read_build(dest).get("source_commit") if dest.exists() else None,
    }
    if dest.exists():
        entry["app_backup"] = archive(
            dest,
            backup
            / f"AXIOM-Studio-app-{read_build(dest).get('app_version', 'x')}-{str(read_build(dest).get('source_commit', 'unknown'))[:12]}-{tag}.zip",
        )
    entry["data_backup"] = backup_data(backup, tag)
    # Stage OUTSIDE the application folder (so Launch Services never registers a transient bundle there), verify the
    # copy, then move it next to the target (same volume: a rename) and swap it in with two more renames.
    staging = backup / f".staging-{tag}"
    staging.mkdir(parents=True)
    hidden = dest.with_name(f".{dest.name}.staged-{tag}")
    try:
        staged = staging / dest.name
        run("ditto", str(source), str(staged))
        check_bundle(staged, args.allow_dirty)
        if read_build(staged) != read_build(source):
            raise SystemExit("the staged copy differs from the source build record; aborting")
        try:
            os.rename(staged, hidden)
        except OSError:  # another volume: copy next to the target instead
            run("ditto", str(staged), str(hidden))
        replaced = swap_in(hidden, dest, tag)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        unregister(hidden)
    final = check_bundle(dest, args.allow_dirty)
    run(
        "/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister",
        "-f",
        str(dest),
        check=False,
    )
    if replaced.exists():
        shutil.rmtree(replaced)  # the replaced bundle is backed up above
    entry["installed"] = {
        "commit": final["build"]["source_commit"],
        "intro_video_sha256": final["build"]["intro_video_sha256"],
    }
    log(backup, entry)
    print(f"installed {describe(dest)} at {dest}")
    print(
        f"rollback archive: {entry.get('app_backup', {}).get('file', '(there was no previous app)')}; data backup: {(entry['data_backup'] or {}).get('file')}"
    )


def restore(args: argparse.Namespace) -> None:
    zip_path = args.restore.resolve()
    if not zip_path.is_file():
        raise SystemExit("archive not found")
    work = args.backup_dir / f".restore-{stamp()}"
    work.mkdir(parents=True)
    try:
        run("ditto", "-x", "-k", str(zip_path), str(work))
        (restored,) = list(work.glob("*.app"))
        print(f"archive holds: {describe(restored)}")
        args.plan = args.plan
        install(args, restored)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def status(args: argparse.Namespace) -> None:
    dest = args.dest
    print(f"canonical target: {dest} ({'present' if dest.exists() else 'absent'})")
    if dest.exists():
        print(
            f"  {describe(dest)}; signature {'valid' if run('codesign', '--verify', '--deep', '--strict', str(dest), check=False).returncode == 0 else 'INVALID'}"
        )
    for p in running_instances():
        print(f"running: {p['kind']} pid {p['pid']}: {p['command']}")


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--app", type=Path, help="the built AXIOM Studio.app to install")
    ap.add_argument("--restore", type=Path, help="a rollback archive (.zip) to put back")
    ap.add_argument("--dest", type=Path, default=DEFAULT_DEST)
    ap.add_argument("--backup-dir", type=Path, default=DEFAULT_BACKUP)
    ap.add_argument("--plan", action="store_true", help="only show what would happen")
    ap.add_argument("--yes", action="store_true", help="confirm the replacement")
    ap.add_argument(
        "--quit-running",
        action="store_true",
        help="ask a running AXIOM Studio to quit politely first",
    )
    ap.add_argument("--allow-dirty", action="store_true")
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args()
    args.dest = args.dest.resolve() if args.dest.exists() else args.dest
    if args.status:
        status(args)
    elif args.restore:
        restore(args)
    elif args.app:
        install(args, args.app.resolve())
    else:
        ap.error("give --app, --restore or --status")
    return 0


if __name__ == "__main__":
    sys.exit(main())
