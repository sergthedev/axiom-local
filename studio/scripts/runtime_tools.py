#!/usr/bin/env python3
"""Relocatable Python runtimes for the Studio app and the AX-01 model pack (STUDIO-002).

Build-time tooling only (needs the repository, uv and the Homebrew Python 3.12 that the locked Core
environment already uses). The *output* is a self-contained directory that runs without Homebrew, uv, the
source tree or a shell PATH:

    <dest>/bin/python3.12        the interpreter (install names rewritten to be relative)
    <dest>/Python                the interpreter's dynamic library
    <dest>/lib/python3.12/...    the standard library (tests, GUI toolkits, installers removed)
    <dest>/lib/dylibs/*          third-party libraries the standard library links to (OpenSSL, xz, ...)
    <dest>/lib/python3.12/site-packages   the locked packages

Why not a freezer: Core's fresh-process replay starts ``sys.executable -m axiom...``; a real interpreter
keeps that behaviour unchanged. Why not python-build-standalone: it would add a second Python build whose
patch version could differ from the locked one; this reuses exactly the interpreter the Core is validated
on. Everything is ad-hoc signed (local use; no Developer ID, no notarization).

    runtime_tools.py core        --dest DIR   # interpreter + locked Core packages + axiom, axiom_router, axiom_studio
    runtime_tools.py model       --dest DIR   # interpreter + locked MLX-LM packages (no axiom code)
    runtime_tools.py verify      DIR          # no absolute non-system references; import smoke test
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SYSTEM_PREFIXES = ("/usr/lib/", "/System/Library/", "@loader_path", "@rpath", "@executable_path")
DROP_DIRS = (
    "test", "tests", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "turtle.py",
    "__pycache__", "config-3.12-darwin", "distutils", "pydoc_data",
    "sitecustomize.py",  # Homebrew's patch that adds the host site-packages: a bundle must not consult the host
)  # fmt: skip
MACHO_MAGIC = {b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca"}


def run(*cmd: str, cwd: Path | None = None, env: dict[str, str] | None = None) -> str:
    out = subprocess.run(
        cmd, cwd=cwd, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL
    )
    if out.returncode != 0:
        raise SystemExit(
            f"command failed ({out.returncode}): {' '.join(cmd[:4])}\n{out.stderr[-2000:]}"
        )
    return out.stdout


def is_macho(path: Path) -> bool:
    try:
        if path.is_symlink() or not path.is_file():
            return False
        with open(path, "rb") as handle:
            return handle.read(4) in MACHO_MAGIC
    except OSError:
        return False


def macho_files(root: Path) -> list[Path]:
    return [p for p in root.rglob("*") if is_macho(p)]


def install_id(path: Path) -> str | None:
    lines = run("otool", "-D", str(path)).splitlines()
    return lines[1].strip() if len(lines) > 1 else None


def deps(path: Path) -> list[str]:
    """Libraries ``path`` links to (not its own install name, which `otool -L` lists first for dylibs)."""
    lines = run("otool", "-L", str(path)).splitlines()[1:]
    out = [ln.strip().split(" (compatibility")[0] for ln in lines if ln.strip()]
    own = install_id(path)
    return [d for d in out if d != own]


def find_framework() -> Path:
    base = Path(run("python3.12", "-c", "import sys; print(sys.base_prefix)").strip())
    if not (base / "Python").is_file():
        raise SystemExit(f"{base} is not a framework build of Python 3.12 (no Python library)")
    return base


def copy_interpreter(src: Path, dest: Path) -> None:
    if dest.exists():
        raise SystemExit("destination exists; choose a new directory")
    (dest / "bin").mkdir(parents=True)
    shutil.copy2(src / "bin" / "python3.12", dest / "bin" / "python3.12")
    shutil.copy2(src / "Python", dest / "Python")
    shutil.copytree(
        src / "lib" / "python3.12",
        dest / "lib" / "python3.12",
        symlinks=True,
        ignore=shutil.ignore_patterns(*DROP_DIRS, "site-packages", "EXTERNALLY-MANAGED"),
    )
    (dest / "lib" / "python3.12" / "site-packages").mkdir()
    licence = dest / "lib" / "python3.12" / "LICENSE.txt"  # the PSF licence ships with the stdlib
    if licence.is_file():
        shutil.copy2(licence, dest / "PYTHON-LICENSE.txt")
    # bin/python3.12 is a launcher: it starts Resources/Python.app/Contents/MacOS/Python next to it
    app = dest / "Resources" / "Python.app" / "Contents"
    (app / "MacOS").mkdir(parents=True)
    shutil.copy2(
        src / "Resources" / "Python.app" / "Contents" / "MacOS" / "Python", app / "MacOS" / "Python"
    )
    shutil.copy2(src / "Resources" / "Python.app" / "Contents" / "Info.plist", app / "Info.plist")
    for exe, rel in (
        (dest / "bin" / "python3.12", "@executable_path/../Python"),
        (app / "MacOS" / "Python", "@executable_path/../../../../Python"),
    ):
        for dep in deps(exe):
            if dep.endswith("Python.framework/Versions/3.12/Python"):
                run("install_name_tool", "-change", dep, rel, str(exe))
    run("install_name_tool", "-id", "@executable_path/../Python", str(dest / "Python"))
    sign_all(dest)  # arm64 refuses to run a binary whose signature the edit above invalidated


def relocate_dylibs(dest: Path) -> list[str]:
    """Copy non-system dylibs the runtime links to into lib/dylibs and point everything at them."""
    store = dest / "lib" / "dylibs"
    copied: dict[str, Path] = {}
    queue = [p for p in macho_files(dest)]
    done: set[Path] = set()
    while queue:
        target = queue.pop()
        if target in done:
            continue
        done.add(target)
        for dep in deps(target):
            if (
                dep.startswith(SYSTEM_PREFIXES)
                or dep.startswith(str(dest))
                or not dep.startswith("/")
            ):
                # not absolute: a build-path leftover in a wheel (protobuf's upb links a "bazel-out/..."
                # name it never loads); the import smoke test in `verify` is what proves it harmless
                continue
            real = Path(os.path.realpath(dep))
            if not real.is_file():
                raise SystemExit(f"{target.name} links to {dep}, which does not exist here")
            name = Path(dep).name
            if name not in copied:
                store.mkdir(exist_ok=True)
                shutil.copy2(real, store / name)
                (store / name).chmod(0o755)
                run("install_name_tool", "-id", f"@loader_path/{name}", str(store / name))
                copied[name] = store / name
                queue.append(store / name)
            rel = os.path.relpath(store / name, target.parent)
            run("install_name_tool", "-change", dep, f"@loader_path/{rel}", str(target))
    return sorted(copied)


def external_references(root: Path) -> list[str]:
    bad: list[str] = []
    for path in macho_files(root):
        for dep in deps(path):
            if (
                dep.startswith("/")
                and not dep.startswith(SYSTEM_PREFIXES)
                and not dep.startswith(str(root))
            ):
                bad.append(f"{path.relative_to(root)} -> {dep}")
    return bad


def sign_all(root: Path) -> int:
    files = macho_files(root)

    def sign(path: Path) -> None:
        run("codesign", "--force", "--sign", "-", "--timestamp=none", str(path))

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(sign, files))
    return len(files)


def site_packages(dest: Path) -> Path:
    return dest / "lib" / "python3.12" / "site-packages"


def install_requirements(dest: Path, requirements: Path) -> None:
    # --target: write only into the runtime's own site-packages, never into another environment
    run(
        "uv", "pip", "install", "--target", str(site_packages(dest)), "--python", sys.executable,
        "--no-deps", "--require-hashes", "--only-binary", ":all:", "-r", str(requirements),
    )  # fmt: skip


def export_requirements(out: Path, *args: str) -> None:
    text = run(
        "uv",
        "export",
        "--frozen",
        "--no-emit-project",
        "--format",
        "requirements-txt",
        *args,
        cwd=ROOT,
    )
    out.write_text(text)


def build_core_wheel(workdir: Path) -> Path:
    """A wheel with exactly axiom, axiom_router and axiom_studio (no research code), built reproducibly."""
    pruned = workdir / "pruned"
    (pruned / "src").mkdir(parents=True)
    for name in ("axiom", "axiom_router", "axiom_studio"):
        shutil.copytree(
            ROOT / "src" / name, pruned / "src" / name, ignore=shutil.ignore_patterns("__pycache__")
        )
    for name in ("LICENSE", "README.md"):
        shutil.copy2(ROOT / name, pruned / name)
    text = (ROOT / "pyproject.toml").read_text()
    text = text.replace(
        'packages = ["src/axiom", "src/axiom_router", "src/axbench", "src/axiom_studio"]',
        'packages = ["src/axiom", "src/axiom_router", "src/axiom_studio"]',
    )
    (pruned / "pyproject.toml").write_text(text)
    out = workdir / "wheel"
    run("uv", "build", "--wheel", "--out-dir", str(out), str(pruned))
    (wheel,) = out.glob("axiom_local-*.whl")
    return wheel


def precompile(dest: Path) -> None:
    run(
        str(dest / "bin" / "python3.12"), "-I", "-m", "compileall", "-q", "-j", "0",
        "--invalidation-mode", "unchecked-hash", str(dest / "lib"),
    )  # fmt: skip


def cmd_core(args: argparse.Namespace) -> None:
    dest = args.dest.resolve()
    framework = find_framework()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        copy_interpreter(framework, dest)
        reqs = work / "core-requirements.txt"
        export_requirements(reqs, "--no-dev")
        install_requirements(dest, reqs)
        wheel = build_core_wheel(work)
        run(
            "uv", "pip", "install", "--target", str(site_packages(dest)), "--python", sys.executable,
            "--no-deps", str(wheel),
        )  # fmt: skip
        libs = relocate_dylibs(dest)
        signed = sign_all(
            dest
        )  # the edits above invalidate signatures; arm64 will not run unsigned code
        precompile(dest)
    print(f"core runtime at {dest.name}: relocated {libs}; signed {signed} Mach-O files")


def cmd_model(args: argparse.Namespace) -> None:
    dest = args.dest.resolve()
    framework = find_framework()
    with tempfile.TemporaryDirectory() as tmp:
        reqs = Path(tmp) / "model-requirements.txt"
        export_requirements(reqs, "--project", "envs/model", "--no-emit-package", "axiom-local")
        copy_interpreter(framework, dest)
        install_requirements(dest, reqs)
        libs = relocate_dylibs(dest)
        signed = sign_all(dest)
        precompile(dest)
    print(f"model runtime at {dest.name}: relocated {libs}; signed {signed} Mach-O files")


def cmd_verify(args: argparse.Namespace) -> None:
    root = args.dir.resolve()
    bad = external_references(root)
    for line in bad[:20]:
        print("EXTERNAL", line)
    py = root / "bin" / "python3.12"
    env = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent"}
    code = (
        "import sys, ssl, hashlib, decimal, lzma, sqlite3, json;"
        "print(sys.prefix, sys.version.split()[0]);"
        "stray = [p for p in sys.path if not p.startswith(sys.prefix)];"
        "assert not stray, stray"
    )
    print(run(str(py), "-I", "-c", code, env=env).strip().replace(str(root), "<runtime>"))
    for mod in args.imports:
        run(str(py), "-I", "-c", f"import {mod}", env=env)
        print("import ok:", mod)
    if bad:
        raise SystemExit(f"{len(bad)} external references remain")
    print("verify ok: no absolute non-system references")


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(required=True)
    for name, fn in (("core", cmd_core), ("model", cmd_model)):
        p = sub.add_parser(name)
        p.add_argument("--dest", type=Path, required=True)
        p.set_defaults(fn=fn)
    p = sub.add_parser("verify")
    p.add_argument("dir", type=Path)
    p.add_argument("--imports", nargs="*", default=[])
    p.set_defaults(fn=cmd_verify)
    args = ap.parse_args()
    args.fn(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
