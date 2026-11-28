"""EXP-TR04 held-out evaluation watchdog: every failure path, with fake children and clocks.

No model, no MLX and no real held-out generation. One test starts a real, tiny, hanging Python
child to show that a silent process is stopped and no survivor remains.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from axbench_tr import tr04_eval_watch as w

OK = {"swap_used_gb": 0.0, "pressure_level": 1, "on_battery": False, "therm": "", "rss_gb": 1.0}
RULES = w.WatchRules(
    total_cap_s=1000, phase_cap_s=600, startup_silence_s=100, request_silence_s=30,
    pressure_warning_samples=3, grace_s=5,
)  # fmt: skip


def no_therm(text: str) -> list[str]:
    return [] if text == "" else ["thermal statement"]


def dog(**kw) -> w.Watchdog:
    return w.Watchdog(RULES, mono0=0.0, wall0=1000.0, baseline_swap_gb=0.5,
                      thermal_problems=no_therm, **kw)  # fmt: skip


def check(d: w.Watchdog, t: float, sample=OK, hb=0, alive=True, jump: float = 0.0):
    return d.check(mono=t, wall=1000.0 + t + jump, sample=sample, heartbeat_n=hb, child_alive=alive)


# ------------------------------------------------------------------------------ Watchdog rules


def test_a_healthy_run_is_never_stopped() -> None:
    d = dog()
    assert check(d, 5, hb=None) is None  # still loading
    assert [check(d, 10 + 5 * i, hb=i) for i in range(1, 30)] == [None] * 29


@pytest.mark.parametrize(
    ("kw", "prefix"),
    [
        ({"t": 1001}, "total_wall_cap"),
        ({"t": 601}, "phase_wall_cap"),
        ({"t": 10, "jump": 60}, "clock_jump"),
        ({"t": 10, "jump": -45}, "clock_jump"),
        ({"t": 10, "sample": None}, "probe_failed"),
        ({"t": 10, "sample": {**OK, "on_battery": True}}, "on_battery_power"),
        ({"t": 10, "sample": {**OK, "pressure_level": 4}}, "memory_pressure_critical"),
        ({"t": 10, "sample": {**OK, "swap_used_gb": 3.0}}, "swap_growth"),
        ({"t": 10, "sample": {**OK, "therm": "performance warning"}}, "thermal_or_performance"),
        ({"t": 10, "sample": {**OK, "rss_gb": 11.5}}, "rss_limit"),
    ],
)
def test_each_stop_rule_fires_on_its_own(kw: dict, prefix: str) -> None:
    t = kw.pop("t")
    assert (check(dog(), t, **kw) or "").startswith(prefix)


@pytest.mark.parametrize(
    "bad",
    [
        "not a dict",
        {k: v for k, v in OK.items() if k != "therm"},
        {**OK, "swap_used_gb": float("nan")},
        {**OK, "swap_used_gb": math.inf},
        {**OK, "swap_used_gb": True},
        {**OK, "swap_used_gb": "1.0"},
        {**OK, "swap_used_gb": -1.0},
        {**OK, "pressure_level": 3},
        {**OK, "pressure_level": True},
        {**OK, "pressure_level": "1"},
        {**OK, "on_battery": 0},
        {**OK, "therm": None},
        {**OK, "rss_gb": float("nan")},
        {**OK, "rss_gb": -1.0},
        {**OK, "rss_gb": "1"},
        {k: v for k, v in OK.items() if k != "rss_gb"},  # a live child must report its memory
    ],
)
def test_a_malformed_sample_stops_the_run(bad) -> None:
    assert (check(dog(), 10, sample=bad) or "").startswith("malformed_sample")


def test_malformed_clocks_and_a_backwards_monotonic_clock_stop_the_run() -> None:
    d = w.Watchdog(
        RULES, mono0=100.0, wall0=1100.0, baseline_swap_gb=0.0, thermal_problems=no_therm
    )
    assert d.check(mono=50.0, wall=1050.0, sample=OK, heartbeat_n=0) == (
        "monotonic_clock_went_backwards"
    )
    d = dog()  # nondecreasing across polls, not only against the start
    assert check(d, 10) is None and check(d, 20) is None
    assert check(d, 15) == "monotonic_clock_went_backwards"
    assert (
        check(
            dog(), 10, jump=0.0, alive=False, sample={k: v for k, v in OK.items() if k != "rss_gb"}
        )
        is None
    )
    assert dog().check(mono=float("nan"), wall=1.0, sample=OK, heartbeat_n=0) == "malformed_clock"


def test_a_sustained_pressure_warning_stops_but_a_single_one_does_not() -> None:
    warn = {**OK, "pressure_level": 2}
    d = dog()
    assert [check(d, 10 + i, sample=warn, hb=i) for i in range(2)] == [None, None]
    assert check(d, 13, sample=OK, hb=3) is None  # the run is reset by a normal sample
    out = [check(d, 20 + i, sample=warn, hb=10 + i) for i in range(3)]
    assert out[:2] == [None, None] and out[2].startswith("sustained_memory_pressure_warning")


def test_swap_growth_is_measured_from_the_baseline_not_from_zero() -> None:
    assert check(dog(), 10, sample={**OK, "swap_used_gb": 2.4}) is None  # 0.5 baseline, 1.9 growth
    assert check(dog(), 10, sample={**OK, "swap_used_gb": 2.6}).startswith("swap_growth")


def test_silence_before_the_first_heartbeat_and_between_requests() -> None:
    d = dog()
    assert check(d, 90, hb=None) is None
    assert check(d, 101, hb=None).startswith("child_never_started")
    d = dog()
    assert check(d, 10, hb=5) is None
    assert check(d, 39, hb=5) is None  # 29 s without progress
    assert check(d, 41, hb=5).startswith("child_silent")
    d = dog()
    assert [check(d, 10 + 25 * i, hb=i) for i in range(1, 8)] == [None] * 7  # progress resets


def test_a_finished_child_is_not_judged_silent_and_bad_heartbeats_are_refused() -> None:
    d = dog()
    assert check(d, 10, hb=5) is None
    assert check(d, 400, hb=5, alive=False) is None
    for bad in (-1, "3", True, 2.5):
        assert check(dog(), 10, hb=bad) == "malformed_heartbeat"
    d = dog()
    assert check(d, 10, hb=7) is None
    assert check(d, 12, hb=6) == "heartbeat_went_backwards"


@pytest.mark.parametrize(
    "field", ["total_cap_s", "phase_cap_s", "startup_silence_s", "request_silence_s",
              "clock_drift_s", "swap_growth_gb", "rss_gb", "grace_s"],
)  # fmt: skip
@pytest.mark.parametrize("bad", [0, -1, math.inf, math.nan, True, "5", None])
def test_every_limit_must_be_finite_and_positive(field: str, bad) -> None:
    base = {"total_cap_s": 100.0, "phase_cap_s": 50.0, "startup_silence_s": 5.0,
            "request_silence_s": 5.0}  # fmt: skip
    rules = w.WatchRules(**{**base, field: bad})
    assert any(p.startswith(field) for p in rules.problems())
    with pytest.raises(ValueError, match=field):
        w.Watchdog(rules, mono0=0, wall0=0, baseline_swap_gb=0, thermal_problems=no_therm)


def test_rules_must_be_positive_and_ordered() -> None:
    with pytest.raises(ValueError, match="phase_cap_above_total_cap"):
        w.Watchdog(w.WatchRules(10, 20, 1, 1), mono0=0, wall0=0, baseline_swap_gb=0,
                   thermal_problems=no_therm)  # fmt: skip
    with pytest.raises(ValueError, match="request_silence_s_not_finite_positive"):
        w.Watchdog(w.WatchRules(10, 5, 1, 0), mono0=0, wall0=0, baseline_swap_gb=0,
                   thermal_problems=no_therm)  # fmt: skip


# ------------------------------------------------------------------------------ supervise_child


class Clock:
    def __init__(self) -> None:
        self.t = 0.0
        self.jump = 0.0

    def mono(self) -> float:
        return self.t

    def wall(self) -> float:
        return 5000.0 + self.t + self.jump

    def sleep(self, s: float) -> None:
        self.t += s


class FakeChild:
    """exit_after: polls until it exits (None: hangs); ignores terminate if stubborn.

    ``script`` overrides ``poll``: successive return values, the last one repeating.
    """

    def __init__(self, exit_after: int | None, code: int = 0, stubborn: bool = False,
                 script: list | None = None) -> None:  # fmt: skip
        self.pid, self.polls, self.exit_after, self.code = 4242, 0, exit_after, code
        self.stubborn, self.signals, self.returncode = stubborn, [], None
        self.script = script

    def poll(self):
        self.polls += 1
        if self.script is not None:
            value = self.script[min(self.polls - 1, len(self.script) - 1)]
            self.returncode = value
            return value
        if self.exit_after is not None and self.polls > self.exit_after and self.returncode is None:
            self.returncode = self.code
        return self.returncode

    def terminate(self) -> None:
        self.signals.append("terminate")
        if not self.stubborn:
            self.returncode = -15

    def kill(self) -> None:
        self.signals.append("kill")
        self.returncode = -9

    def wait(self, timeout=None):
        if self.returncode is None:
            raise subprocess.TimeoutExpired("child", timeout)
        return self.returncode


def live_or_final(pid):
    """A live probe reports the child's memory; the final probe of an exited child has no pid."""
    return dict(OK) if pid is not None else {k: v for k, v in OK.items() if k != "rss_gb"}


def run(tmp_path: Path, child: FakeChild | None, *, heartbeat=None, sampler=None, clock=None,
        survivors=None, rules=RULES, out="wd", kill_pid=None, outputs_problems=None,
        total_start_mono=None, env=None):  # fmt: skip
    clock = clock or Clock()
    started: list = []
    beats = iter(heartbeat) if heartbeat is not None else None
    killed: list[int] = []

    def popen(cmd, **kw):
        started.append((list(cmd), kw))
        return child

    result = w.supervise_child(
        ["child", "--x"], tmp_path / out, rules,
        sampler=sampler or live_or_final,
        read_heartbeat=(
            (lambda: next(beats, None)) if beats is not None else (lambda: int(clock.t // 5))
        ),
        thermal_problems=no_therm, marker="MARK", poll_s=5.0, popen=popen,
        mono=clock.mono, wall=clock.wall, sleep=clock.sleep,
        survivors=survivors or (lambda root, marker: []), kill_pid=kill_pid or killed.append,
        outputs_problems=outputs_problems, total_start_mono=total_start_mono, env=env,
    )  # fmt: skip
    return result, started, killed, clock


def test_a_clean_child_completes_and_the_evidence_is_written_once(tmp_path: Path) -> None:
    result, started, _, _ = run(tmp_path, FakeChild(exit_after=4), env={"A": "1"})
    assert started == [(["child", "--x"], {"env": {"A": "1"}})]
    assert result["stopped"] is False and result["child_exit_code"] == 0
    assert result["launched"] is True and result["last_sample"]["pressure_level"] == 1
    wd = tmp_path / "wd"
    assert json.loads((wd / "WATCHDOG_RESULT.json").read_text()) == result
    lines = [json.loads(x) for x in (wd / "watchdog.jsonl").read_text().splitlines()]
    assert lines[0]["kind"] == "baseline" and lines[-1]["kind"] == "poll"
    assert lines[-1]["child_returncode"] == 0 and "heartbeat" in lines[-1]
    assert lines[1]["sample"]["rss_gb"] == 1.0  # the full sanitized sample, every poll
    with pytest.raises(FileExistsError):  # no reuse, no overwrite
        run(tmp_path, FakeChild(exit_after=1))


def test_a_nonzero_exit_is_a_stop_not_a_success(tmp_path: Path) -> None:
    result, _, _, _ = run(tmp_path, FakeChild(exit_after=2, code=3))
    assert result["stopped"] and result["reason"] == "child_exit_code_3"


def test_a_child_that_exits_between_the_poll_and_the_probe_is_not_a_failed_probe(
    tmp_path: Path,
) -> None:
    """poll() says running, the by-pid probe then fails because it exited, poll() now says 0."""
    seen: list = []

    def sampler(pid):
        seen.append(pid)
        if pid is not None:
            raise RuntimeError("no such process")
        return {k: v for k, v in OK.items() if k != "rss_gb"}

    child = FakeChild(exit_after=None, script=[None, 0])  # running, probe fails, re-poll: exited
    result, _, _, _ = run(tmp_path, child, sampler=sampler)
    assert result["stopped"] is False and result["reason"] is None, result
    assert result["child_exit_code"] == 0
    assert seen == [None, 4242, None]  # baseline, failed live probe, final probe without a pid


def test_a_child_that_exits_before_its_first_probe_is_a_success_if_clean(tmp_path: Path) -> None:
    result, _, _, _ = run(tmp_path, FakeChild(exit_after=None, script=[0]), sampler=live_or_final)
    assert result["stopped"] is False and result["child_exit_code"] == 0


def test_a_nonzero_exit_between_poll_and_probe_still_fails_on_the_exit_code(
    tmp_path: Path,
) -> None:
    def sampler(pid):
        if pid is not None:
            raise RuntimeError("gone")
        return {k: v for k, v in OK.items() if k != "rss_gb"}

    child = FakeChild(exit_after=None, script=[None, 9])
    result, _, _, _ = run(tmp_path, child, sampler=sampler)
    assert result["reason"] == "child_exit_code_9"


def test_complete_outputs_are_required_for_success(tmp_path: Path) -> None:
    result, _, _, _ = run(
        tmp_path, FakeChild(exit_after=2), outputs_problems=lambda: ["records_missing"]
    )
    assert result["stopped"] and result["reason"] == "incomplete_outputs:records_missing"
    result, _, _, _ = run(tmp_path, FakeChild(exit_after=2), out="wd2", outputs_problems=list)
    assert result["stopped"] is False


def test_a_hung_child_is_terminated_then_killed_when_it_ignores_terminate(tmp_path: Path) -> None:
    child = FakeChild(exit_after=None, stubborn=True)
    result, _, _, clock = run(tmp_path, child, heartbeat=[0, 1, 2, 2, 2, 2, 2, 2, 2, 2])
    assert result["stopped"] and result["reason"].startswith("child_silent")
    assert child.signals == ["terminate", "kill"] and result["child_exit_code"] == -9
    assert clock.t < 100  # stopped promptly, not at a cap


def test_a_child_that_never_writes_a_heartbeat_is_stopped(tmp_path: Path) -> None:
    child = FakeChild(exit_after=None)
    result, _, _, _ = run(tmp_path, child, heartbeat=[])
    assert result["reason"].startswith("child_never_started") and child.signals == ["terminate"]


def test_the_total_budget_is_checked_before_the_launch(tmp_path: Path) -> None:
    child = FakeChild(exit_after=1)
    result, started, _, _ = run(tmp_path, child, total_start_mono=-2000.0)
    assert started == [] and result["launched"] is False
    assert result["reason"].startswith("total_wall_cap_before_launch")


def test_the_total_cap_is_measured_from_the_sequence_start_not_from_this_child(
    tmp_path: Path,
) -> None:
    result, started, _, _ = run(
        tmp_path, FakeChild(exit_after=None), total_start_mono=-990.0, heartbeat=[1] * 20
    )
    assert started and result["reason"].startswith("total_wall_cap")


def test_the_budget_is_checked_again_at_the_exit(tmp_path: Path) -> None:
    clock = Clock()

    def late(root, marker):  # time passes during cleanup, after the last poll
        clock.t += 2000.0
        return []

    result, _, _, _ = run(tmp_path, FakeChild(exit_after=2), clock=clock, survivors=late)
    assert result["reason"].startswith("total_wall_cap_at_exit")


def test_a_clock_jump_during_the_run_stops_it(tmp_path: Path) -> None:
    clock = Clock()
    seen = {"n": 0}

    def sampler(pid):
        seen["n"] += 1
        if seen["n"] == 4:
            clock.jump = 120.0  # the wall clock leaps while the monotonic clock does not
        return dict(OK)

    result, _, _, _ = run(tmp_path, FakeChild(exit_after=None), sampler=sampler, clock=clock)
    assert result["reason"].startswith("clock_jump")


def test_a_monotonic_clock_that_steps_back_between_polls_stops_it(tmp_path: Path) -> None:
    clock = Clock()
    seen = {"n": 0}

    def sampler(pid):
        seen["n"] += 1
        if seen["n"] == 4:
            clock.t -= 8.0
        return dict(OK)

    result, _, _, _ = run(tmp_path, FakeChild(exit_after=None), sampler=sampler, clock=clock)
    assert result["reason"] == "monotonic_clock_went_backwards"


def test_invalid_rules_launch_nothing(tmp_path: Path) -> None:
    bad = w.WatchRules(total_cap_s=math.inf, phase_cap_s=10, startup_silence_s=5,
                       request_silence_s=5)  # fmt: skip
    result, started, _, _ = run(tmp_path, FakeChild(exit_after=1), rules=bad)
    assert started == [] and result["reason"].startswith("invalid_rules")


def test_a_failing_or_malformed_probe_mid_run_stops_the_run(tmp_path: Path) -> None:
    calls = {"n": 0}

    def flaky(pid):
        calls["n"] += 1
        if pid is None:
            return dict(OK)
        if calls["n"] == 3:
            raise RuntimeError("pmset failed")
        return dict(OK)

    result, _, _, _ = run(tmp_path, FakeChild(exit_after=None), sampler=flaky)
    assert result["reason"] == "probe_failed"
    result, _, _, _ = run(
        tmp_path, FakeChild(exit_after=None), out="wd2",
        sampler=lambda pid: dict(OK) if pid is None else {**OK, "swap_used_gb": "x"},
    )  # fmt: skip
    assert result["reason"].startswith("malformed_sample")


def test_the_childs_resident_memory_above_the_limit_stops_it(tmp_path: Path) -> None:
    child = FakeChild(exit_after=None)
    result, _, _, _ = run(
        tmp_path, child, sampler=lambda pid: {**OK, "rss_gb": 12.0 if pid else 1.0}
    )
    assert result["reason"].startswith("rss_limit") and child.signals == ["terminate"]


@pytest.mark.parametrize(
    ("bad", "prefix"),
    [
        ({**OK, "on_battery": True}, "baseline_on_battery_power"),
        ({**OK, "pressure_level": 2}, "baseline_memory_pressure"),
        ({**OK, "therm": "performance warning"}, "baseline_thermal"),
        ({**OK, "swap_used_gb": None}, "malformed_baseline"),
        (None, "malformed_baseline:not_an_object"),
        ("garbage", "malformed_baseline:not_an_object"),
    ],
)
def test_a_bad_baseline_means_nothing_is_launched(tmp_path: Path, bad, prefix: str) -> None:
    child = FakeChild(exit_after=1)
    result, started, _, _ = run(tmp_path, child, sampler=lambda pid: bad)
    assert started == [] and result["reason"].startswith(prefix)
    assert result["child_exit_code"] is None and result["launched"] is False


def test_an_unreadable_baseline_means_nothing_is_launched(tmp_path: Path) -> None:
    def boom(pid):
        raise OSError("no sysctl")

    result, started, _, _ = run(tmp_path, FakeChild(exit_after=1), sampler=boom)
    assert started == [] and result["reason"] == "baseline_probe_failed:OSError"


def test_survivors_are_killed_reported_and_fail_the_run_even_after_a_clean_exit(
    tmp_path: Path,
) -> None:
    scans: list = []

    def survivors(root, marker):
        scans.append((root, marker))
        return [(777, "python eval.py generate")] if len(scans) == 1 else []

    result, _, killed, _ = run(tmp_path, FakeChild(exit_after=2), survivors=survivors)
    assert killed == [777] and result["survivors_found"] == 1
    assert scans == [(4242, "MARK"), (4242, "MARK")]  # scoped to the launched pid, then re-scanned
    assert result["stopped"] and result["reason"] == "survivors_after_exit:1"
    assert result["survivors_remaining"] == 0
    log = (tmp_path / "wd" / "watchdog.jsonl").read_text()
    assert '"kind": "survivors"' in log


def test_a_survivor_that_cannot_be_killed_fails_closed_and_keeps_the_evidence(
    tmp_path: Path,
) -> None:
    def deny(pid):
        raise PermissionError("denied")

    result, _, _, _ = run(
        tmp_path, FakeChild(exit_after=2), kill_pid=deny,
        survivors=lambda root, marker: [(777, "python x")],
    )  # fmt: skip
    assert result["reason"] == "survivors_remain_after_kill:1"
    assert result["survivors_remaining"] == 1
    assert result["kill_errors"] == ["kill_failed:777:PermissionError"]
    assert json.loads((tmp_path / "wd" / "WATCHDOG_RESULT.json").read_text()) == result


def test_a_survivor_scan_that_fails_cannot_be_called_clean(tmp_path: Path) -> None:
    def broken(root, marker):
        raise OSError("ps failed")

    result, _, _, _ = run(tmp_path, FakeChild(exit_after=2), survivors=broken)
    assert result["stopped"] and result["reason"] == "cleanup_failed:survivor_scan_failed:OSError"


def test_a_survivor_stop_does_not_hide_an_earlier_reason(tmp_path: Path) -> None:
    scans: list = []

    def stuck(root, marker):
        scans.append(1)
        return [(5, "python x")]

    result, _, _, _ = run(tmp_path, FakeChild(exit_after=None), heartbeat=[], survivors=stuck)
    assert result["reason"] == "survivors_remain_after_kill:1"  # fail closed on the survivor
    assert result["first_reason"].startswith("child_never_started")  # the first cause is kept
    calls = {"n": 0}

    def removable(root, marker):
        calls["n"] += 1
        return [(5, "python x")] if calls["n"] == 1 else []  # gone on the re-scan

    result, _, _, _ = run(
        tmp_path, FakeChild(exit_after=None), heartbeat=[], out="wd2", survivors=removable
    )
    assert result["reason"].startswith("child_never_started")


def test_ctrl_c_stops_the_child_and_is_recorded(tmp_path: Path) -> None:
    clock = Clock()
    n = {"i": 0}

    def sleep(s):
        n["i"] += 1
        if n["i"] == 3:
            raise KeyboardInterrupt
        clock.sleep(s)

    child = FakeChild(exit_after=None)
    result = w.supervise_child(
        ["c"], tmp_path / "wd", RULES, sampler=lambda pid: dict(OK),
        read_heartbeat=lambda: int(clock.t // 5), thermal_problems=no_therm, marker="MARK",
        popen=lambda cmd, **kw: child, mono=clock.mono, wall=clock.wall, sleep=sleep,
        survivors=lambda root, marker: [], kill_pid=lambda p: None,
    )  # fmt: skip
    assert result["reason"] == "interrupted" and child.signals == ["terminate"]


# ------------------------------------------------------------------------------ real processes

POSIX = sys.platform != "win32"
SCAN = w.find_survivors if POSIX else (lambda root, marker: [])


def real_rules(**kw) -> w.WatchRules:
    base = {"total_cap_s": 60, "phase_cap_s": 30, "startup_silence_s": 20,
            "request_silence_s": 1.5, "grace_s": 5}  # fmt: skip
    return w.WatchRules(**{**base, **kw})


def test_a_real_dummy_child_that_exits_cleanly_is_a_success(tmp_path: Path) -> None:
    """No model: a tiny Python process writes heartbeats and exits 0 between two probes."""
    marker = "tr04_watch_test_clean_marker"
    hb = tmp_path / "hb.json"
    done = tmp_path / "done.txt"
    script = tmp_path / "clean.py"
    script.write_text(
        textwrap.dedent(f"""
        # {marker}
        import json, time
        for n in range(1, 4):
            open({str(hb)!r}, "w").write(json.dumps({{"n": n}}))
            time.sleep(0.2)
        open({str(done)!r}, "w").write("ok")
        """)
    )

    def read_hb():
        return json.loads(hb.read_text())["n"] if hb.is_file() else None

    result = w.supervise_child(
        [sys.executable, str(script), marker], tmp_path / "wd", real_rules(),
        sampler=lambda pid: dict(OK), read_heartbeat=read_hb, thermal_problems=no_therm,
        marker=marker, poll_s=0.1, survivors=SCAN,
        outputs_problems=lambda: [] if done.is_file() else ["done_missing"],
    )  # fmt: skip
    assert result["stopped"] is False and result["reason"] is None, result
    assert result["child_exit_code"] == 0 and result["survivors_found"] == 0
    assert result["last_heartbeat"] == 3 and result["launched"] is True


def test_a_real_silent_child_is_stopped_and_leaves_no_survivor(tmp_path: Path) -> None:
    marker = "tr04_watch_test_child_marker"
    script = tmp_path / "silent.py"
    hb = tmp_path / "hb.json"
    script.write_text(
        textwrap.dedent(f"""
        # {marker}
        import json, time
        open({str(hb)!r}, "w").write(json.dumps({{"n": 1}}))
        time.sleep(120)  # hangs after one heartbeat
        """)
    )

    def read_hb():
        return json.loads(hb.read_text())["n"] if hb.is_file() else None

    result = w.supervise_child(
        [sys.executable, str(script), marker], tmp_path / "wd", real_rules(),
        sampler=lambda pid: dict(OK), read_heartbeat=read_hb, thermal_problems=no_therm,
        marker=marker, poll_s=0.3, survivors=SCAN,
    )  # fmt: skip
    assert result["stopped"] and result["reason"].startswith("child_silent")
    assert result["child_exit_code"] != 0 and result["elapsed_s"] < 20
    if POSIX:
        assert w.find_survivors(os.getpid(), marker) == []


@pytest.mark.skipif(not POSIX, reason="uses ps and process groups")
def test_a_grandchild_that_outlives_a_hung_child_is_found_killed_and_reported(
    tmp_path: Path,
) -> None:
    marker = "tr04_watch_test_grandchild_marker"
    script = tmp_path / "parent.py"
    script.write_text(
        textwrap.dedent(f"""
        # {marker}
        import subprocess, sys, time
        subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)", {marker!r}])
        time.sleep(120)
        """)
    )
    result = w.supervise_child(
        [sys.executable, str(script), marker], tmp_path / "wd", real_rules(startup_silence_s=1.0),
        sampler=lambda pid: dict(OK), read_heartbeat=lambda: None, thermal_problems=no_therm,
        marker=marker, poll_s=0.3, survivors=w.find_survivors,
    )  # fmt: skip
    assert result["stopped"] and result["reason"].startswith("child_never_started")
    assert result["survivors_found"] >= 1 and result["survivors_remaining"] == 0
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and w.find_survivors(os.getpid(), marker):
        time.sleep(0.1)
    # the scan is scoped to a pid, so look for the marker over a fresh scan rooted at the group
    leftovers = subprocess.run(
        ("ps", "-axww", "-o", "args="), capture_output=True, text=True, check=True
    ).stdout
    assert marker not in leftovers.replace(f"'{marker}'", "")  # no process still carries it


@pytest.mark.skipif(not POSIX, reason="uses ps")
def test_the_survivor_scan_is_scoped_to_the_launched_tree_and_never_the_caller() -> None:
    marker = "tr04_survivor_scan_marker"
    padding = "x" * 200  # a long path before the marker must not hide it from the scan
    code = "import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)', sys.argv[2]]); time.sleep(30)"  # noqa: E501
    root = subprocess.Popen([sys.executable, "-c", code, padding, marker], start_new_session=True)
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", marker])
    try:
        found: list[int] = []
        for _ in range(60):
            found = [p for p, _ in w.find_survivors(root.pid, marker)]
            if len(found) >= 2:
                break
            time.sleep(0.1)
        assert root.pid in found and len(found) == 2  # the child and its descendant
        assert other.pid not in found  # same marker text, outside the tree: never touched
        assert os.getpid() not in found
        assert w.find_survivors(other.pid + 1_000_000, marker) == []
    finally:
        for p in (root, other):
            p.kill()
            p.wait()
        subprocess.run(("pkill", "-f", marker), check=False)
