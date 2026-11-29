#!/usr/bin/env python3
"""Reproduce the pre-rendered intro asset from the approved reference (STUDIO-002 intro hotfix).

    python3 studio/intro-source/build_intro.py [--work <scratch dir>] [--quality-pct 95] [--width 2880]

1. render_frames.mjs: every CSS animation of docs/studio/intro-reference.html is paused and seeked to i/60 s;
   one PNG per frame (204 frames = 3.40 s: the reference's 3.05 s choreography plus a 0.35 s hold of the final
   composition). Nothing is recorded in real time.
2. encode.swift (compiled here with swiftc): H.264 High, 60 fps, no B-frames, faststart, BT.709 matrix with the sRGB
   transfer tag, system VideoToolbox encoder.
3. The decoded video is compared to the rendered PNGs frame by frame (PSNR) and the manifest records everything.
4. The playable assets are written to studio/src/intro/assets/: the MP4, the first frame (video poster) and the
   final composition (still used for reduced motion and as the fallback if the video cannot play).

To change the intro later: edit the reference HTML (the animation source), run this script, review the frames,
commit the three assets and MANIFEST.json. Needs Node with playwright-core (studio/node_modules), Google Chrome and
the Xcode command-line tools. The MP4 bytes depend on the macOS encoder; the manifest records the reference hash,
the frame count and the decoded-versus-rendered error, which are the reproducible quantities.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDIO = HERE.parent
ASSETS = STUDIO / "src" / "intro" / "assets"
REFERENCE = HERE.parent.parent / "docs" / "studio" / "intro-reference.html"


def run(*cmd: str, cwd: Path | None = None) -> str:
    out = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if out.returncode != 0:
        raise SystemExit(
            f"failed ({out.returncode}): {' '.join(cmd[:4])}\n{(out.stdout + out.stderr)[-2000:]}"
        )
    return out.stdout


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "--work", type=Path, help="scratch folder for frames and the encoder (default: temporary)"
    )
    ap.add_argument("--quality-pct", type=int, default=95)
    ap.add_argument("--width", type=int, default=2880)
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--seconds", type=float, default=3.4)
    args = ap.parse_args()
    work = args.work or Path(tempfile.mkdtemp(prefix="axiom-intro-"))
    frames = work / "frames"
    if frames.exists():
        shutil.rmtree(frames)
    work.mkdir(parents=True, exist_ok=True)
    print("rendering frames ...", flush=True)
    run("node", str(HERE / "render_frames.mjs"), "--out", str(frames), "--fps", str(args.fps),
        "--seconds", str(args.seconds), "--width", str(args.width), cwd=STUDIO)  # fmt: skip
    encoder = work / "encode"
    run("swiftc", "-O", str(HERE / "encode.swift"), "-o", str(encoder))
    mp4 = work / "intro.mp4"
    print("encoding ...", flush=True)
    run(
        str(encoder),
        "encode",
        str(frames),
        str(mp4),
        "--quality-pct",
        str(args.quality_pct),
        "--fps",
        str(args.fps),
    )
    quality = json.loads(
        run(str(encoder), "compare", str(frames), str(mp4)).strip().splitlines()[-1]
    )
    info = run(str(encoder), "info", str(mp4)).strip()
    frame_files = sorted(frames.glob("frame_*.png"))
    ASSETS.mkdir(parents=True, exist_ok=True)
    video = ASSETS / f"intro-{args.width}x{args.width // 2}-{args.fps}fps.mp4"
    for old in ASSETS.glob("intro-*.mp4"):
        old.unlink()
    shutil.copy2(mp4, video)
    shutil.copy2(frame_files[0], ASSETS / "intro-first.png")
    shutil.copy2(frame_files[-1], ASSETS / "intro-final.png")
    frames_manifest = json.loads((frames / "manifest.json").read_text())
    manifest = {
        "schema": "axiom.intro-asset/1",
        "built_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "reference": {"path": "docs/studio/intro-reference.html", "sha256": sha256(REFERENCE)},
        "render": {
            k: frames_manifest[k]
            for k in ("stage_css_px", "device_scale_factor", "size_px", "fps", "frames", "chrome")
        },
        "encode": {
            "encoder": "AVFoundation H.264 (VideoToolbox), High profile, no B-frames, keyframe every 30, quality "
            f"{args.quality_pct}%, faststart",
            "stream": info,
            "macos": platform.mac_ver()[0],
        },
        "asset": {
            "file": video.name,
            "bytes": video.stat().st_size,
            "sha256": sha256(video),
            "duration_s": args.seconds,
            "frames": len(frame_files),
            "first_frame_sha256": sha256(ASSETS / "intro-first.png"),
            "final_frame_sha256": sha256(ASSETS / "intro-final.png"),
        },
        "fidelity_decoded_vs_render": quality,
        "frame_sha256": [r["sha256"] for r in frames_manifest["records"]],
    }
    (HERE / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(json.dumps({k: manifest[k] for k in ("asset", "fidelity_decoded_vs_render")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
