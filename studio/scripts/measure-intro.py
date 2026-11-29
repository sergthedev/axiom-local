#!/usr/bin/env python3
"""Measure the signature intro in the real desktop shell (WKWebView), several launches.

Starts the given executable (a Tauri release build or the executable inside an .app) with
AXIOM_STUDIO_PERF_OUT set, waits for the page's rAF frame report, closes the app, and prints a
summary. The first launch after a fresh build or after a pause is labelled "cold", the later ones
"warm" (see docs/evidence/studio-002 for the exact definition and limitations). rAF intervals are a
frame-scheduling proxy, not proof of what the display presented.

    python3 studio/scripts/measure-intro.py <executable> <output-dir> [--launches 6]
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path


def one_launch(exe: Path, out: Path, timeout: float) -> dict | None:
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "TMPDIR", "LANG", "USER")}
    env["AXIOM_STUDIO_PERF_OUT"] = str(out)
    started = time.time()
    proc = subprocess.Popen(
        [str(exe)],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    report = None
    try:
        while time.time() - started < timeout:
            if out.exists() and out.stat().st_size > 0:
                time.sleep(0.3)
                report = json.loads(out.read_text())
                break
            if proc.poll() is not None:
                break
            time.sleep(0.25)
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("exe", type=Path)
    ap.add_argument("outdir", type=Path)
    ap.add_argument("--launches", type=int, default=6)
    ap.add_argument("--timeout", type=float, default=30.0)
    ap.add_argument("--pause", type=float, default=2.0, help="seconds between launches")
    a = ap.parse_args()
    a.outdir.mkdir(parents=True, exist_ok=True)
    runs = []
    for i in range(a.launches):
        out = a.outdir / f"launch-{i + 1:02d}.json"
        out.unlink(missing_ok=True)
        rep = one_launch(a.exe, out, a.timeout)
        label = "cold" if i == 0 else "warm"
        if rep is None:
            print(f"launch {i + 1} ({label}): no report", file=sys.stderr)
        else:
            rep["launch"] = {"index": i + 1, "label": label}
            out.write_text(json.dumps(rep, indent=2))
            w = rep.get("intro_window") or {}
            v = rep.get("video") or {}
            print(
                f"launch {i + 1} ({label}): frames={w.get('frames')} median={w.get('median_ms')} "
                f"p95={w.get('p95_ms')} p99={w.get('p99_ms')} max={w.get('max_ms')} "
                f">20={w.get('over_20_ms')} >33={w.get('over_33_ms')} "
                f"| video: total={v.get('total_video_frames')} dropped={v.get('dropped_video_frames')} "
                f"corrupt={v.get('corrupted_video_frames')} presented={v.get('presented_callbacks')} "
                f">50={w.get('over_50_ms')} marks={rep.get('marks')}"
            )
            runs.append(rep)
        time.sleep(a.pause)
    (a.outdir / "summary.json").write_text(json.dumps({"launches": len(runs)}, indent=2))
    return 0 if runs else 1


if __name__ == "__main__":
    raise SystemExit(main())
