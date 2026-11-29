#!/usr/bin/env python3
"""Recognize or install the AX-01 model pack into the app's data folder (STUDIO-003). No network, no download.

    uv run python studio/scripts/install_model_pack.py --runtime "<app>/Contents/Resources/runtime/bin/python3.12" \
        --pack ~/axiom-studio-build/ax01-pack [--data-dir <folder>] [--yes]

Uses the same service operations the application's "Install model pack..." button uses (`ax01_status`,
`ax01_install`), run by the app's own bundled Python, so the same registry, the same verification and the same
copy (an APFS clone when possible, so almost no extra disk) apply. If a pack is already installed and valid for the
registry it is recognized and reused without copying. The installed copy is then hashed file by file against the
pinned SHA-256 values (model files, adapter, adapter config) and the runtime tree hash. The source pack is only
read; nothing is deleted. The model is NOT loaded and nothing is generated here.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

BUNDLE_ID = "dev.axiom-local.studio"
DEFAULT_DATA = Path.home() / "Library" / "Application Support" / BUNDLE_ID

VERIFY = """
import json, sys
from pathlib import Path
from axiom_studio.ax01.manifest import installed_pack_dir, load_registry, verify_pack
data = Path(sys.argv[1])
found = installed_pack_dir(data)
if found is None:
    print(json.dumps({"installed": False}))
else:
    report, entry = verify_pack(found[0], load_registry(), hash_files=True)
    print(json.dumps({"installed": True, "ok": report.ok, "problems": report.problems, "files_hashed": report.files_checked,
                      "bytes_hashed": report.bytes_checked, "pack_id": entry["pack_id"], "pack_version": entry["pack_version"],
                      "adapter_sha256": entry["adapter"]["files"]["adapters.safetensors"]["sha256"],
                      "adapter_config_sha256": entry["adapter"]["files"]["adapter_config.json"]["sha256"],
                      "model_revision": entry["model"]["revision"], "mlx": entry["runtime"]["packages"]}))
"""


def service(python: Path, data: Path):
    env = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "AXIOM_STUDIO_DATA_DIR": str(data)}
    proc = subprocess.Popen([str(python), "-I", "-B", "-m", "axiom_studio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=env, cwd="/")  # fmt: skip
    counter = [0]

    def call(op: str, **params):
        counter[0] += 1
        assert proc.stdin and proc.stdout
        proc.stdin.write(
            (
                json.dumps({"v": 1, "id": f"i{counter[0]}", "op": op, "params": params}) + "\n"
            ).encode()
        )
        proc.stdin.flush()
        reply = json.loads(proc.stdout.readline())
        if not reply["ok"]:
            raise SystemExit(f"{op} failed: {reply['error']['code']}: {reply['error']['message']}")
        return reply["result"]

    def close():
        assert proc.stdin
        proc.stdin.close()
        proc.wait(timeout=60)

    return call, close


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--runtime", type=Path, required=True)
    ap.add_argument("--pack", type=Path, default=Path.home() / "axiom-studio-build" / "ax01-pack")
    ap.add_argument("--data-dir", type=Path, default=DEFAULT_DATA)
    ap.add_argument("--yes", action="store_true", help="install if no valid pack is present")
    args = ap.parse_args()
    check = subprocess.run(
        [str(args.runtime), "-I", "-c", VERIFY, str(args.data_dir)], capture_output=True, text=True
    )
    if check.returncode != 0:
        raise SystemExit(f"could not inspect the installed pack: {check.stderr[-500:]}")
    state = json.loads(check.stdout)
    print("installed pack before:", {k: state.get(k) for k in ("installed", "ok", "files_hashed")})
    if state["installed"] and state["ok"]:
        print("recognized: a valid pack is already installed; nothing was copied")
    else:
        if state["installed"] and not state["ok"]:
            raise SystemExit(
                f"an installed pack exists but does not verify ({state['problems'][:3]}); not replacing it automatically"
            )
        if not args.yes:
            raise SystemExit("no pack installed; add --yes to install the pack from --pack")
        call, close = service(args.runtime, args.data_dir)
        try:
            out = call("ax01_install", path=str(args.pack))
        finally:
            close()
        print("installed:", {k: v for k, v in out.items() if k != "status"})
        state = json.loads(
            subprocess.run(
                [str(args.runtime), "-I", "-c", VERIFY, str(args.data_dir)],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
        )
    print(json.dumps(state, indent=1))
    return 0 if state.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
