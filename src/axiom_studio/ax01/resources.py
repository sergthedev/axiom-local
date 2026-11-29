"""Resource limits and OS sampling for the AX-01 worker (STUDIO-002).

The limits are the frozen conservative ones of the TR04 harness (MLX peak 10 GB, process resident set
11 GB, swap growth 2 GB, critical memory pressure) on a 16 GB Apple Silicon Mac. Samples come from the
operating system (`ps`, `sysctl`, `pmset` by absolute path) with fixed arguments. A probe that cannot be read, or a value
that is not finite, is a stop condition, never ignored. Sampling has limits of its own: the interval is
about one second, so a short spike between samples is not seen; the MLX peak is reported by the worker
itself and is checked after each request.
"""

from __future__ import annotations

import math
import re
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

GB = 1e9


@dataclass(frozen=True)
class ResourceLimits:
    mlx_peak_gb: float = 10.0
    rss_gb: float = 11.0
    swap_growth_gb: float = 2.0
    pressure_critical: int = 4


class SampleError(Exception):
    """A probe could not be read or returned an unusable value."""


def _run(*cmd: str) -> str:
    try:
        return subprocess.run(
            cmd, capture_output=True, text=True, check=True, timeout=10, stdin=subprocess.DEVNULL
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise SampleError(f"{cmd[0]} failed ({type(exc).__name__})") from None


def parse_swapusage(text: str) -> float:
    m = re.search(r"used\s*=\s*([\d.]+)\s*([KMGT])", text)
    if not m:
        raise SampleError("unrecognised swap usage")
    return float(m.group(1)) * {"K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12}[m.group(2)] / GB


def parse_pressure_level(text: str) -> int:
    try:
        return int(text.strip())
    except ValueError:
        raise SampleError("unrecognised pressure level") from None


def parse_rss_gb(text: str) -> float:
    try:
        return int(text.strip()) * 1024 / GB
    except ValueError:
        raise SampleError("unrecognised resident size") from None


def parse_thermal(text: str) -> bool:
    """True when `pmset -g therm` reports a speed or scheduler limit below 100 (throttling)."""
    if not text.strip():
        raise SampleError("empty thermal text")
    for m in re.finditer(r"(CPU_Speed_Limit|CPU_Scheduler_Limit)\s*=\s*(\d+)", text):
        if int(m.group(2)) < 100:
            return True
    return False


def sample_os(pid: int | None, runner: Callable[..., str] = _run) -> dict[str, Any]:
    """One OS sample. ``pid=None`` is the baseline before a worker exists (no resident size)."""
    return {
        "t": time.time(),
        "rss_gb": None
        if pid is None
        else parse_rss_gb(runner("/bin/ps", "-o", "rss=", "-p", str(pid))),
        "swap_used_gb": parse_swapusage(runner("/usr/sbin/sysctl", "-n", "vm.swapusage")),
        "pressure_level": parse_pressure_level(
            runner("/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level")
        ),
        "thermal_throttled": parse_thermal(runner("/usr/bin/pmset", "-g", "therm")),
    }


def violation(
    sample: dict[str, Any],
    limits: ResourceLimits,
    baseline_swap_gb: float,
    mlx_peak_bytes: float | None = None,
) -> str | None:
    """First violated limit as a stable code, or None. Non-finite values are violations."""
    for key in ("rss_gb", "swap_used_gb"):
        v = sample.get(key)
        if v is not None and (not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0):
            return "invalid_sample"
    if mlx_peak_bytes is not None and (not math.isfinite(mlx_peak_bytes) or mlx_peak_bytes < 0):
        return "invalid_sample"
    if sample.get("pressure_level", 0) >= limits.pressure_critical:
        return "memory_pressure_critical"
    if sample.get("thermal_throttled"):
        return "thermal_throttled"
    rss = sample.get("rss_gb")
    if rss is not None and rss > limits.rss_gb:
        return "rss_limit"
    if mlx_peak_bytes is not None and mlx_peak_bytes / GB > limits.mlx_peak_gb:
        return "mlx_peak_limit"
    if sample["swap_used_gb"] - baseline_swap_gb > limits.swap_growth_gb:
        return "swap_growth_limit"
    return None


class ResourceMonitor:
    """Samples the worker about once per ``interval`` while active; calls ``on_violation(code)`` once."""

    def __init__(
        self,
        pid: int,
        limits: ResourceLimits,
        baseline_swap_gb: float,
        on_violation: Callable[[str], None],
        *,
        interval: float = 1.0,
        sampler: Callable[[int | None], dict[str, Any]] = sample_os,
    ) -> None:
        self._pid = pid
        self._limits = limits
        self._baseline = baseline_swap_gb
        self._on_violation = on_violation
        self._interval = interval
        self._sampler = sampler
        self._stop = threading.Event()
        self.samples = 0
        self.peak_rss_gb = 0.0
        self.last: dict[str, Any] | None = None
        self._thread = threading.Thread(target=self._loop, name="ax01-monitor", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=15)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                sample = self._sampler(self._pid)
                reason = violation(sample, self._limits, self._baseline)
            except SampleError:
                sample, reason = None, "invalid_sample"
            except Exception:  # noqa: BLE001 - any monitor failure stops the worker
                sample, reason = None, "invalid_sample"
            if sample is not None:
                self.samples += 1
                self.last = sample
                self.peak_rss_gb = max(self.peak_rss_gb, sample["rss_gb"] or 0.0)
            if reason is not None:
                self._on_violation(reason)
                return
            self._stop.wait(self._interval)
