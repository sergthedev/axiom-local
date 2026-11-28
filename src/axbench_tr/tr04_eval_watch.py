"""Independent watchdog for one EXP-TR04 held-out generation child (pure logic, no model).

PREPARATION ONLY. Nothing in this module starts a model; it supervises whatever command it is
given and is exercised in tests with fake children, fake clocks and scripted samples.

What it adds on top of the in-process stop rules of ``axbench.runwatch`` (which live inside the
generating child and stay unchanged): a separate process that can still act when the child hangs.

* two clocks: its own ``time.monotonic()`` (total and per-process caps, never decreasing across
  polls) and a comparison with the wall clock (a drift above ``clock_drift_s`` since the start
  means a clock jump and stops); the total budget is checked before the launch and again at exit;
* a heartbeat: the child rewrites a small file after every request; the watchdog measures silence
  on **its own** monotonic clock (never by comparing clocks across processes), with a longer
  allowance before the first heartbeat (model load) than between requests;
* strict OS samples: a missing key, a wrong type, a non-finite number or a failed probe of a
  *live* child stops the run (fail closed); battery power, a critical memory pressure level, a
  sustained pressure warning, swap growth above the limit, the child's resident memory above the
  limit and any thermal or performance statement stop it. A child that has already exited is not
  probed by pid: a final sample without a pid is taken instead, so a clean exit is not reported as
  a failed probe;
* termination: ``terminate``, then ``kill`` after a grace period; then a no-survivor check scoped
  to the launched process tree and process group **and** a unique run marker (never any other
  process of the user), repeated after the kill; a survivor that remains, or a kill that fails, is
  a failure and is kept as evidence;
* append-only evidence: ``watchdog.jsonl`` (every poll, with the sanitized sample, the heartbeat
  and the exit status) and ``WATCHDOG_RESULT.json``, never overwritten.

Not exercised on real hardware by this change; see ``EVAL_PREPARATION.md`` for what a no-weight
preflight checks and what remains untested.
"""

from __future__ import annotations

import json
import math
import os
import signal
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

WATCH_VERSION = "axbench-tr.tr04-eval-watch/0.2"
OS_KEYS = ("swap_used_gb", "pressure_level", "on_battery", "therm")
SAMPLE_KEEP = ("kind", "t", "rss_gb", "swap_used_gb", "pressure_level", "on_battery", "therm")
PRESSURE_LEVELS = (1, 2, 4)  # kern.memorystatus_vm_pressure_level: normal, warning, critical


def _finite(x: Any) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool) and math.isfinite(x)


@dataclass(frozen=True)
class WatchRules:
    total_cap_s: float  # whole sequence, from the sequence start
    phase_cap_s: float  # this child
    startup_silence_s: float  # no heartbeat yet (model load and re-hash)
    request_silence_s: float  # heartbeat count unchanged
    clock_drift_s: float = 30.0
    swap_growth_gb: float = 2.0
    rss_gb: float = 11.0
    pressure_critical: int = 4
    pressure_warning_level: int = 2
    pressure_warning_samples: int = 12
    grace_s: float = 30.0

    def problems(self) -> list[str]:
        out = []
        for name in (
            "total_cap_s", "phase_cap_s", "startup_silence_s", "request_silence_s",
            "clock_drift_s", "swap_growth_gb", "rss_gb", "grace_s",
        ):  # fmt: skip
            if not _finite(getattr(self, name)) or not getattr(self, name) > 0:
                out.append(f"{name}_not_finite_positive")
        for name in ("pressure_critical", "pressure_warning_level", "pressure_warning_samples"):
            v = getattr(self, name)
            if not isinstance(v, int) or isinstance(v, bool) or v <= 0:
                out.append(f"{name}_not_positive_integer")
        if not out and self.phase_cap_s > self.total_cap_s:
            out.append("phase_cap_above_total_cap")
        return out


def sample_problem(sample: Any, *, need_rss: bool = False) -> str | None:
    """The first malformed field of an OS sample, or ``None``. Booleans are not numbers."""
    if not isinstance(sample, Mapping):
        return "not_an_object"
    for key in OS_KEYS:
        if key not in sample:
            return f"missing:{key}"
    swap = sample["swap_used_gb"]
    if not _finite(swap):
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
    rss = sample.get("rss_gb")
    if rss is not None and (not _finite(rss) or rss < 0):
        return "rss_gb"
    if need_rss and rss is None:
        return "rss_gb"
    return None


def sanitize_sample(sample: Any) -> Any:
    """The fields worth keeping in the evidence, without paths or free text beyond the thermal line."""
    if not isinstance(sample, Mapping):
        return None if sample is None else {"malformed": type(sample).__name__}
    out = {k: sample[k] for k in SAMPLE_KEEP if k in sample}
    if isinstance(out.get("therm"), str):
        out["therm"] = out["therm"][:300]
    return out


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
        self.last_mono = self.mono0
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
        if not _finite(mono) or not _finite(wall):
            return "malformed_clock"
        if mono < self.last_mono:  # nondecreasing across polls, not only against the start
            return "monotonic_clock_went_backwards"
        self.last_mono = float(mono)
        drift = (wall - self.wall0) - (mono - self.mono0)
        if abs(drift) > r.clock_drift_s:
            return f"clock_jump:{drift:.1f}s"
        if mono - self.total_mono0 > r.total_cap_s:
            return f"total_wall_cap:{mono - self.total_mono0:.0f}s>{r.total_cap_s:.0f}s"
        if mono - self.mono0 > r.phase_cap_s:
            return f"phase_wall_cap:{mono - self.mono0:.0f}s>{r.phase_cap_s:.0f}s"
        if sample is None:
            return "probe_failed"
        bad = sample_problem(sample, need_rss=child_alive)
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
        if sample.get("rss_gb") is not None and float(sample["rss_gb"]) > r.rss_gb:
            return f"rss_limit:{float(sample['rss_gb']):.2f}GB>{r.rss_gb:.2f}GB"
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


# ---------------------------------------------------------------------------- process scope


def _kill(pid: int) -> None:
    os.kill(pid, signal.SIGKILL)


def find_survivors(root_pid: int, marker: str) -> list[tuple[int, str]]:
    """Processes of **this user** that belong to the launched child and carry its run marker.

    Belonging means: the child itself, a descendant of it (by parent links), or a member of the
    process group the child leads (the child is started in its own session). The marker, unique
    to the run, must also be in the command line. Any other process, including one that merely
    contains the marker text but is outside the child's tree, is never returned and so never
    signalled. ``-ww`` matters: without it ``ps`` cuts the command line at the terminal width.
    """
    out = subprocess.run(
        ("ps", "-axww", "-o", "pid=,ppid=,pgid=,uid=,args="),
        capture_output=True, text=True, check=True, timeout=10,
    ).stdout  # fmt: skip
    procs: dict[int, tuple[int, int, int, str]] = {}
    for line in out.splitlines():
        parts = line.strip().split(None, 4)
        if len(parts) < 4 or not all(p.isdigit() for p in parts[:4]):
            continue
        pid, ppid, pgid, uid = (int(p) for p in parts[:4])
        procs[pid] = (ppid, pgid, uid, parts[4] if len(parts) > 4 else "")
    tree = {root_pid}
    grew = True
    while grew:
        grew = False
        for pid, (ppid, _pgid, _uid, _args) in procs.items():
            if ppid in tree and pid not in tree:
                tree.add(pid)
                grew = True
    mine = os.getuid() if hasattr(os, "getuid") else None
    found = []
    for pid, (_ppid, pgid, uid, args) in sorted(procs.items()):
        in_scope = pid in tree or pgid == root_pid
        if in_scope and marker in args and pid != os.getpid() and (mine is None or uid == mine):
            found.append((pid, args))
    return found


def _popen(cmd: Sequence[str], **kw: Any) -> Any:
    """The child leads its own session, so its process group is exactly its own tree."""
    return subprocess.Popen(list(cmd), start_new_session=(os.name == "posix"), **kw)


# ---------------------------------------------------------------------------- supervision loop


def _write_new(path: Path, obj: Any) -> None:
    with path.open("x", encoding="utf-8") as fh:  # never overwrite an earlier record
        fh.write(json.dumps(obj, indent=1, sort_keys=True) + "\n")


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
    popen: Callable[..., Any] = _popen,
    mono: Callable[[], float] = time.monotonic,
    wall: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
    survivors: Callable[[int, str], list[tuple[int, str]]] = find_survivors,
    kill_pid: Callable[[int], None] = _kill,
    total_start_mono: float | None = None,
    outputs_problems: Callable[[], Sequence[str]] | None = None,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Run ``cmd`` as a child under the watchdog. Returns the result (also written, never reused).

    ``out_dir`` must not exist. Nothing is launched when the rules are invalid, the total budget
    is already spent, or the baseline sample (taken before the launch) is missing, malformed or
    not clean (AC power, normal pressure, no thermal statement). Success needs exit code 0, no
    stop reason, no survivor and ``outputs_problems()`` empty.
    """
    out_dir.mkdir(parents=True)  # FileExistsError if it exists: no reuse, no overwrite
    log = (out_dir / "watchdog.jsonl").open("x", encoding="utf-8")
    t0m, t0w = mono(), wall()
    total0 = t0m if total_start_mono is None else float(total_start_mono)
    reason: str | None = None
    proc: Any = None
    code: int | None = None
    polls = 0
    last_hb: Any = None
    last_sample: Any = None
    kill_errors: list[str] = []
    left: list[tuple[int, str]] = []
    after_kill: list[tuple[int, str]] = []

    def note(**kw: Any) -> None:
        log.write(json.dumps({"mono": round(mono() - t0m, 3), **kw}, sort_keys=True) + "\n")
        log.flush()

    try:
        bad_rules = rules.problems()
        if bad_rules:
            reason = f"invalid_rules:{'; '.join(bad_rules)}"
        elif t0m - total0 > rules.total_cap_s:
            reason = f"total_wall_cap_before_launch:{t0m - total0:.0f}s>{rules.total_cap_s:.0f}s"
        base: Any = None
        if reason is None:
            try:
                base = sampler(None)
            except Exception as exc:  # noqa: BLE001 - no baseline, no launch
                reason = f"baseline_probe_failed:{type(exc).__name__}"
        if reason is None:
            bad = sample_problem(base)
            if bad:
                reason = f"malformed_baseline:{bad}"  # includes a sampler that returned None
            elif base["on_battery"]:
                reason = "baseline_on_battery_power"
            elif int(base["pressure_level"]) != 1:
                reason = f"baseline_memory_pressure:{base['pressure_level']}"
            else:
                therm = list(thermal_problems(base["therm"]))
                if therm:
                    reason = f"baseline_thermal:{'; '.join(therm)[:120]}"
        note(kind="baseline", sample=sanitize_sample(base), reason=reason)
        if reason is None:
            wd = Watchdog(
                rules, mono0=t0m, wall0=t0w, baseline_swap_gb=float(base["swap_used_gb"]),
                thermal_problems=thermal_problems, total_start_mono=total0,
            )  # fmt: skip
            kw: dict[str, Any] = {} if env is None else {"env": dict(env)}
            proc = popen(list(cmd), **kw)
            try:
                while reason is None:
                    sleep(poll_s)
                    polls += 1
                    rc = proc.poll()
                    try:
                        sample = sampler(proc.pid if rc is None else None)
                    except Exception:  # noqa: BLE001 - judged below
                        sample = None
                        if rc is None:  # it may have exited between the poll and the probe
                            rc = proc.poll()
                            if rc is not None:
                                try:
                                    sample = sampler(None)
                                except Exception:  # noqa: BLE001
                                    sample = None
                    try:
                        hb = read_heartbeat()
                    except Exception:  # noqa: BLE001 - an unreadable heartbeat is no progress
                        hb = None
                    last_hb, last_sample = hb, sample
                    reason = wd.check(
                        mono=mono(), wall=wall(), sample=sample, heartbeat_n=hb,
                        child_alive=rc is None,
                    )  # fmt: skip
                    note(kind="poll", n=polls, heartbeat=hb, child_returncode=rc,
                         sample=sanitize_sample(sample), reason=reason)  # fmt: skip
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
            try:
                left = list(survivors(proc.pid, marker))
            except Exception as exc:  # noqa: BLE001 - an unverifiable cleanup is a failure
                kill_errors.append(f"survivor_scan_failed:{type(exc).__name__}")
            for pid, _ in left:
                try:
                    kill_pid(pid)
                except ProcessLookupError:
                    pass  # already gone
                except OSError as exc:
                    kill_errors.append(f"kill_failed:{pid}:{type(exc).__name__}")
            if left:
                try:
                    after_kill = list(survivors(proc.pid, marker))
                except Exception as exc:  # noqa: BLE001
                    kill_errors.append(f"survivor_rescan_failed:{type(exc).__name__}")
                note(kind="survivors", found=[{"pid": p, "args": a[:200]} for p, a in left],
                     remaining_after_kill=[p for p, _ in after_kill], errors=kill_errors)  # fmt: skip
        log.close()
    ended = mono()
    if reason is None and code != 0:
        reason = f"child_exit_code_{code}"
    if proc is not None and reason is None:
        if ended - total0 > rules.total_cap_s:
            reason = f"total_wall_cap_at_exit:{ended - total0:.0f}s>{rules.total_cap_s:.0f}s"
        elif ended - t0m > rules.phase_cap_s:
            reason = f"phase_wall_cap_at_exit:{ended - t0m:.0f}s>{rules.phase_cap_s:.0f}s"
    first_reason = reason
    if after_kill:  # fail closed: a survivor that cannot be removed is the reason that matters
        reason = f"survivors_remain_after_kill:{len(after_kill)}"
    elif kill_errors:
        reason = reason or f"cleanup_failed:{kill_errors[0]}"
    elif left and reason is None:
        reason = f"survivors_after_exit:{len(left)}"
    if proc is not None and reason is None and outputs_problems is not None:
        bad_out = list(outputs_problems())
        if bad_out:
            reason = f"incomplete_outputs:{'; '.join(bad_out)[:200]}"
    result = {
        "version": WATCH_VERSION,
        "stopped": reason is not None,
        "reason": reason,
        "first_reason": first_reason,
        "launched": proc is not None,
        "child_exit_code": code,
        "polls": polls,
        "elapsed_s": round(ended - t0m, 3),
        "last_heartbeat": last_hb,
        "last_sample": sanitize_sample(last_sample),
        "survivors_found": len(left),
        "survivors_remaining": len(after_kill),
        "kill_errors": kill_errors,
    }
    _write_new(out_dir / "WATCHDOG_RESULT.json", result)
    return result
