"""Independent watchdog for one EXP-TR04 held-out generation child (pure logic, no model).

PREPARATION ONLY. Nothing in this module starts a model; it supervises whatever command it is
given and is exercised in tests with fake children, fake clocks and scripted samples.

What it adds on top of the in-process stop rules of ``axbench.runwatch`` (which live inside the
generating child and stay unchanged): a separate process that can still act when the child hangs.

* two clocks: its own ``time.monotonic()`` (total and per-process caps) and a comparison with the
  wall clock (a drift above ``clock_drift_s`` since the start means a clock jump and stops);
* a heartbeat: the child rewrites a small file after every request; the watchdog measures silence
  on **its own** monotonic clock (never by comparing clocks across processes), with a longer
  allowance before the first heartbeat (model load) than between requests;
* strict OS samples: a missing key, a wrong type, a non-finite number or a failed probe stops the
  run (fail closed); battery power, a critical memory pressure level, a sustained pressure
  warning, swap growth above the limit and any thermal or performance statement stop it;
* termination: ``terminate``, then ``kill`` after a grace period, then a no-survivor check that
  kills and reports any process still matching the child's marker;
* append-only evidence: ``watchdog.jsonl`` (every poll) and ``WATCHDOG_RESULT.json``, never
  overwritten.

Not exercised on real hardware by this change; see ``EVAL_PREPARATION.md`` for what a no-weight
preflight checks and what remains untested.
"""

from __future__ import annotations

import json
import math
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

WATCH_VERSION = "axbench-tr.tr04-eval-watch/0.1"
OS_KEYS = ("swap_used_gb", "pressure_level", "on_battery", "therm")
PRESSURE_LEVELS = (1, 2, 4)  # kern.memorystatus_vm_pressure_level: normal, warning, critical


@dataclass(frozen=True)
class WatchRules:
    total_cap_s: float  # whole sequence, from the watchdog's first poll
    phase_cap_s: float  # this child
    startup_silence_s: float  # no heartbeat yet (model load and re-hash)
    request_silence_s: float  # heartbeat count unchanged
    clock_drift_s: float = 30.0
    swap_growth_gb: float = 2.0
    pressure_critical: int = 4
    pressure_warning_level: int = 2
    pressure_warning_samples: int = 12
    grace_s: float = 30.0

    def problems(self) -> list[str]:
        out = []
        for name in ("total_cap_s", "phase_cap_s", "startup_silence_s", "request_silence_s"):
            v = getattr(self, name)
            if not isinstance(v, int | float) or isinstance(v, bool) or not v > 0:
                out.append(f"{name}_not_positive")
        if self.phase_cap_s > self.total_cap_s:
            out.append("phase_cap_above_total_cap")
        return out


def sample_problem(sample: Any) -> str | None:
    """The first malformed field of an OS sample, or ``None``. Booleans are not numbers."""
    if not isinstance(sample, Mapping):
        return "not_an_object"
    for key in OS_KEYS:
        if key not in sample:
            return f"missing:{key}"
    swap = sample["swap_used_gb"]
    if not isinstance(swap, int | float) or isinstance(swap, bool) or not math.isfinite(swap):
        return "swap_used_gb"
    if swap < 0:
        return "swap_used_gb_negative"
    level = sample["pressure_level"]
    if not isinstance(level, int) or isinstance(level, bool) or level not in PRESSURE_LEVELS:
        return "pressure_level"
    if not isinstance(sample["on_battery"], bool):
        return "on_battery"
    if not isinstance(sample["therm"], str):
        return "therm"
    return None


class Watchdog:
    """Decides, poll by poll, whether the child must be stopped. No I/O, no sleeping."""

    def __init__(
        self,
        rules: WatchRules,
        *,
        mono0: float,
        wall0: float,
        baseline_swap_gb: float,
        thermal_problems: Callable[[str], Sequence[str]],
        total_start_mono: float | None = None,
    ) -> None:
        bad = rules.problems()
        if bad:
            raise ValueError("; ".join(bad))
        self.rules = rules
        self.mono0, self.wall0 = float(mono0), float(wall0)
        self.total_mono0 = self.mono0 if total_start_mono is None else float(total_start_mono)
        self.baseline_swap_gb = float(baseline_swap_gb)
        self.thermal_problems = thermal_problems
        self.last_n: int | None = None
        self.last_progress = self.mono0
        self.pressure_run = 0
        self.polls = 0

    def check(
        self,
        *,
        mono: float,
        wall: float,
        sample: Any,
        heartbeat_n: Any,
        child_alive: bool = True,
    ) -> str | None:
        """First stop reason for this poll, or ``None``. Checked in a fixed order."""
        self.polls += 1
        r = self.rules
        if not all(isinstance(x, int | float) and math.isfinite(x) for x in (mono, wall)):
            return "malformed_clock"
        if mono < self.mono0:
            return "monotonic_clock_went_backwards"
        drift = (wall - self.wall0) - (mono - self.mono0)
        if abs(drift) > r.clock_drift_s:
            return f"clock_jump:{drift:.1f}s"
        if mono - self.total_mono0 > r.total_cap_s:
            return f"total_wall_cap:{mono - self.total_mono0:.0f}s>{r.total_cap_s:.0f}s"
        if mono - self.mono0 > r.phase_cap_s:
            return f"phase_wall_cap:{mono - self.mono0:.0f}s>{r.phase_cap_s:.0f}s"
        if sample is None:
            return "probe_failed"
        bad = sample_problem(sample)
        if bad:
            return f"malformed_sample:{bad}"
        if sample["on_battery"]:
            return "on_battery_power"
        level = int(sample["pressure_level"])
        if level >= r.pressure_critical:
            return f"memory_pressure_critical:{level}"
        if level >= r.pressure_warning_level:
            self.pressure_run += 1
            if self.pressure_run >= r.pressure_warning_samples:
                return f"sustained_memory_pressure_warning:{self.pressure_run}_samples"
        else:
            self.pressure_run = 0
        growth = float(sample["swap_used_gb"]) - self.baseline_swap_gb
        if growth > r.swap_growth_gb:
            return f"swap_growth:{growth:.2f}GB>{r.swap_growth_gb:.2f}GB"
        therm = self.thermal_problems(sample["therm"])
        if therm:
            return f"thermal_or_performance_warning:{'; '.join(therm)[:120]}"
        return self._silence(mono, heartbeat_n, child_alive)

    def _silence(self, mono: float, n: Any, child_alive: bool) -> str | None:
        r = self.rules
        if n is not None:
            if not isinstance(n, int) or isinstance(n, bool) or n < 0:
                return "malformed_heartbeat"
            if self.last_n is not None and n < self.last_n:
                return "heartbeat_went_backwards"
            if self.last_n is None or n != self.last_n:
                self.last_n, self.last_progress = n, mono
        if not child_alive:
            return None  # a finished child is judged by its exit code, not by silence
        if self.last_n is None:
            if mono - self.mono0 > r.startup_silence_s:
                return f"child_never_started:{mono - self.mono0:.0f}s"
        elif mono - self.last_progress > r.request_silence_s:
            return f"child_silent:{mono - self.last_progress:.0f}s_at_{self.last_n}_requests"
        return None


# ---------------------------------------------------------------------------- supervision loop


def _write_new(path: Path, obj: Any) -> None:
    with path.open("x", encoding="utf-8") as fh:  # never overwrite an earlier record
        fh.write(json.dumps(obj, indent=1, sort_keys=True) + "\n")


def find_survivors(marker: str) -> list[tuple[int, str]]:
    """Processes whose command line contains ``marker`` (macOS and Linux ``ps``).

    ``-ww`` matters: without it ``ps`` cuts the command line at the terminal width (80 columns
    without a terminal) and a long path would hide the marker.
    """
    out = subprocess.run(
        ("ps", "-axww", "-o", "pid=,args="), capture_output=True, text=True, check=True, timeout=10
    ).stdout
    import os

    found = []
    for line in out.splitlines():
        pid_text, _, args = line.strip().partition(" ")
        if marker in args and pid_text.isdigit() and int(pid_text) != os.getpid():
            found.append((int(pid_text), args.strip()))
    return found


def supervise_child(
    cmd: Sequence[str],
    out_dir: Path,
    rules: WatchRules,
    *,
    sampler: Callable[[int | None], Any],
    read_heartbeat: Callable[[], Any],
    thermal_problems: Callable[[str], Sequence[str]],
    marker: str,
    poll_s: float = 5.0,
    popen: Callable[..., Any] = subprocess.Popen,
    mono: Callable[[], float] = time.monotonic,
    wall: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
    survivors: Callable[[str], list[tuple[int, str]]] = find_survivors,
    kill_pid: Callable[[int], None] | None = None,
    total_start_mono: float | None = None,
) -> dict[str, Any]:
    """Run ``cmd`` as a child under the watchdog. Returns the result (also written, never reused).

    ``out_dir`` must not exist. The baseline sample is taken before the launch and must itself be
    clean (AC power, normal pressure, no thermal statement); otherwise nothing is launched.
    """
    out_dir.mkdir(parents=True)  # FileExistsError if it exists: no reuse, no overwrite
    log = (out_dir / "watchdog.jsonl").open("x", encoding="utf-8")
    t0m, t0w = mono(), wall()
    reason: str | None = None
    proc: Any = None
    code: int | None = None
    polls = 0
    killed: list[int] = []
    left: list[tuple[int, str]] = []

    def note(**kw: Any) -> None:
        log.write(json.dumps({"mono": round(mono() - t0m, 3), **kw}, sort_keys=True) + "\n")
        log.flush()

    try:
        try:
            base = sampler(None)
        except Exception as exc:  # noqa: BLE001 - no baseline, no launch
            base, reason = None, f"baseline_probe_failed:{type(exc).__name__}"
        if base is not None:
            bad = sample_problem(base)
            if bad:
                reason = f"malformed_baseline:{bad}"
            elif base["on_battery"]:
                reason = "baseline_on_battery_power"
            elif int(base["pressure_level"]) != 1:
                reason = f"baseline_memory_pressure:{base['pressure_level']}"
            else:
                therm = list(thermal_problems(base["therm"]))
                if therm:
                    reason = f"baseline_thermal:{'; '.join(therm)[:120]}"
        note(kind="baseline", sample=base, reason=reason)
        if reason is None:
            wd = Watchdog(
                rules,
                mono0=t0m,
                wall0=t0w,
                baseline_swap_gb=float(base["swap_used_gb"]),
                thermal_problems=thermal_problems,
                total_start_mono=total_start_mono,
            )
            proc = popen(list(cmd))
            try:
                while reason is None:
                    sleep(poll_s)
                    polls += 1
                    try:
                        sample = sampler(proc.pid)
                    except Exception:  # noqa: BLE001 - judged by the watchdog (probe_failed)
                        sample = None
                    try:
                        hb = read_heartbeat()
                    except Exception:  # noqa: BLE001 - an unreadable heartbeat is no progress
                        hb = None
                    rc = proc.poll()
                    reason = wd.check(
                        mono=mono(), wall=wall(), sample=sample, heartbeat_n=hb,
                        child_alive=rc is None,
                    )  # fmt: skip
                    note(kind="poll", n=polls, heartbeat=hb, child_returncode=rc, reason=reason)
                    if reason is None and rc is not None:
                        break
            except KeyboardInterrupt:
                reason = "interrupted"
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(rules.grace_s)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                code = proc.returncode
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill()
        if proc is not None:
            left = survivors(marker)
            for pid, _ in left:
                try:
                    (kill_pid or _kill)(pid)
                    killed.append(pid)
                except OSError:
                    pass
            if left:
                note(kind="survivors", processes=[{"pid": p, "args": a[:200]} for p, a in left])
        log.close()
    if reason is None and code != 0:
        reason = f"child_exit_code_{code}"
    if reason is None and left:
        reason = f"survivors_after_exit:{len(left)}"
    result = {
        "version": WATCH_VERSION,
        "stopped": reason is not None,
        "reason": reason,
        "child_exit_code": code,
        "polls": polls,
        "elapsed_s": round(mono() - t0m, 3),
        "survivors_found": len(left),
        "survivors_killed": killed,
    }
    _write_new(out_dir / "WATCHDOG_RESULT.json", result)
    return result


def _kill(pid: int) -> None:
    import os
    import signal

    os.kill(pid, signal.SIGKILL)
