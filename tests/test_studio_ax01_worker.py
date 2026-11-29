"""AX-01 supervisor, provider and resource policy against the FAKE worker (STUDIO-002).

The fake worker (tests/fixtures/fake_ax01_worker.py) contains no model. These tests exercise:
handshake, timeout, crash, invalid and oversize replies, resource limits, cancel, unload, cleanup.
"""

from __future__ import annotations

import hashlib
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from _ax01_helpers import FAKE_WORKER, fake_factory, make_registry_and_pack, no_sample, posix_only
from axiom_router.prompt import SYSTEM_INSTRUCTION, chat_messages
from axiom_studio.ax01.client import WorkerClient, WorkerError
from axiom_studio.ax01.manifest import PackError
from axiom_studio.ax01.provider import Ax01Provider
from axiom_studio.ax01.resources import (
    ResourceLimits,
    ResourceMonitor,
    SampleError,
    parse_pressure_level,
    parse_rss_gb,
    parse_swapusage,
    parse_thermal,
    sample_os,
    violation,
)

LOAD = {
    "expect": {
        "stop_token_ids": [1],
        "system_sha256": hashlib.sha256(SYSTEM_INSTRUCTION.encode()).hexdigest(),
    }
}
MESSAGES = [
    {"role": "system", "content": SYSTEM_INSTRUCTION},
    {"role": "user", "content": '{"version":"axiom.prompt/1","schema":{},"request":"x"}'},
]


pytestmark = posix_only


def client(mode: str = "ok", **env: str) -> WorkerClient:
    c = WorkerClient(
        Path(sys.executable),
        FAKE_WORKER,
        env={"PATH": "/usr/bin:/bin", "FAKE_AX01_MODE": mode, **env},
    )
    c.start()
    return c


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_handshake_and_clean_stop_leave_no_process() -> None:
    c = client()
    pid = c.pid
    assert c.hello()["protocol"] == "axiom.ax01-worker/1"
    c.stop()
    assert pid is not None and not alive(pid)


def test_a_worker_speaking_another_protocol_is_refused_and_stopped() -> None:
    c = client("bad_protocol")
    pid = c.pid
    try:
        with pytest.raises(WorkerError) as err:
            c.hello()
        assert err.value.code == "worker_protocol_mismatch"
        deadline = time.time() + 5
        while alive(pid) and time.time() < deadline:  # type: ignore[arg-type]
            time.sleep(0.05)
        assert not alive(pid)  # type: ignore[arg-type]
    finally:
        c.stop()


def test_timeout_is_reported_and_the_late_answer_is_discarded() -> None:
    c = client("late", FAKE_AX01_DELAY="1.2")
    try:
        c.call("load", LOAD, 5)
        with pytest.raises(WorkerError) as err:
            c.call("generate", {"messages": MESSAGES, "max_tokens": 1, "timeout_s": 1}, 0.3)
        assert err.value.code in {"worker_timeout", "worker_error"}
        time.sleep(1.6)  # the late reply arrives now and must not poison the session
        assert c.alive
        assert c.call("hello", {}, 5)["protocol"] == "axiom.ax01-worker/1"
    finally:
        c.stop()


@pytest.mark.parametrize(
    ("mode", "code"),
    [
        ("crash", "worker_crashed"),
        ("garbage", "worker_protocol_violation"),
        ("oversize", "worker_protocol_violation"),
        ("wrong_id", "worker_protocol_violation"),
    ],
)
def test_crash_and_malformed_replies_end_in_a_stable_error_and_a_dead_worker(
    mode: str, code: str
) -> None:
    c = client(mode)
    pid = c.pid
    try:
        c.call("load", LOAD, 5)
        with pytest.raises(WorkerError) as err:
            c.call("generate", {"messages": MESSAGES, "max_tokens": 1, "timeout_s": 1}, 15)
        assert err.value.code == code
        deadline = time.time() + 5
        while alive(pid) and time.time() < deadline:  # type: ignore[arg-type]
            time.sleep(0.05)
        assert not alive(pid)  # type: ignore[arg-type]
        with pytest.raises(WorkerError):
            c.call("hello", {}, 1)  # no silent restart
    finally:
        c.stop()


def test_an_oversize_request_is_refused_before_it_is_written() -> None:
    c = client()
    try:
        with pytest.raises(WorkerError) as err:
            c.call("generate", {"messages": [], "pad": "x" * (600 * 1024)}, 5)
        assert err.value.code == "request_too_large"
        assert c.alive
    finally:
        c.stop()


def test_the_worker_dies_with_its_group_when_killed() -> None:
    c = client()
    pid = c.pid
    c.kill("test")
    deadline = time.time() + 5
    while alive(pid) and time.time() < deadline:  # type: ignore[arg-type]
        time.sleep(0.05)
    assert not alive(pid)  # type: ignore[arg-type]
    c.stop()


def test_a_worker_whose_parent_disappears_exits() -> None:
    """The real worker watches its parent. Start it via an intermediate process that then dies."""
    real = Path(__file__).parents[1] / "src/axiom_studio/ax01/worker.py"
    code = (
        "import subprocess,sys;"
        f"p=subprocess.Popen([sys.executable,'-I',r'{real}'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,"
        "stderr=subprocess.DEVNULL,start_new_session=True);print(p.pid,flush=True);"
        "import os;os._exit(0)"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    pid = int(out.stdout.strip())
    deadline = time.time() + 15
    while alive(pid) and time.time() < deadline:
        time.sleep(0.2)
    try:
        assert not alive(pid)
    finally:
        if alive(pid):
            os.kill(pid, signal.SIGKILL)


# ----------------------------------------------------------------------------------- resources


def test_samples_parse_and_unreadable_probes_stop() -> None:
    assert parse_swapusage("total = 1024.00M  used = 2.44M  free = 1021.56M") == pytest.approx(
        2.44e-3
    )
    assert parse_pressure_level("4\n") == 4
    assert parse_rss_gb("1000000\n") == pytest.approx(1.024)
    assert parse_thermal("Note: No thermal warning level has been recorded") is False
    assert parse_thermal("CPU_Speed_Limit = 80") is True
    for bad in (
        lambda: parse_swapusage("???"),
        lambda: parse_pressure_level("x"),
        lambda: parse_rss_gb(""),
    ):
        with pytest.raises(SampleError):
            bad()
    with pytest.raises(SampleError):
        parse_thermal("")

    def broken(*cmd: str) -> str:
        raise SampleError("boom")

    with pytest.raises(SampleError):
        sample_os(1, runner=broken)


def test_limits_are_the_frozen_conservative_ones() -> None:
    lim = ResourceLimits()
    assert (lim.mlx_peak_gb, lim.rss_gb, lim.swap_growth_gb, lim.pressure_critical) == (
        10.0,
        11.0,
        2.0,
        4,
    )
    base = no_sample(1)
    assert violation(base, lim, 0.5) is None
    assert violation({**base, "rss_gb": 11.5}, lim, 0.5) == "rss_limit"
    assert violation({**base, "swap_used_gb": 3.0}, lim, 0.5) == "swap_growth_limit"
    assert violation({**base, "pressure_level": 4}, lim, 0.5) == "memory_pressure_critical"
    assert violation({**base, "thermal_throttled": True}, lim, 0.5) == "thermal_throttled"
    assert violation(base, lim, 0.5, mlx_peak_bytes=10.5e9) == "mlx_peak_limit"
    assert violation({**base, "rss_gb": float("nan")}, lim, 0.5) == "invalid_sample"
    assert violation(base, lim, 0.5, mlx_peak_bytes=float("inf")) == "invalid_sample"


def test_the_monitor_stops_the_worker_on_a_violation_and_on_an_invalid_sample() -> None:
    hits: list[str] = []
    mon = ResourceMonitor(
        1, ResourceLimits(), 0.5, hits.append, interval=0.01,
        sampler=lambda pid: {**no_sample(pid), "rss_gb": 12.0},
    )  # fmt: skip
    mon.start()
    time.sleep(0.2)
    mon.stop()
    assert hits == ["rss_limit"]

    def failing(pid: int | None) -> dict:
        raise SampleError("unreadable")

    hits2: list[str] = []
    mon2 = ResourceMonitor(1, ResourceLimits(), 0.5, hits2.append, interval=0.01, sampler=failing)
    mon2.start()
    time.sleep(0.2)
    mon2.stop()
    assert hits2 == ["invalid_sample"]


# ----------------------------------------------------------------------------------- provider


def make_provider(tmp_path: Path, mode: str = "ok", sampler=no_sample, **env: str) -> Ax01Provider:
    reg, pack = make_registry_and_pack(tmp_path)
    p = Ax01Provider(
        tmp_path / "data",
        registry=reg,
        client_factory=fake_factory(mode, **env),
        sampler=sampler,
        platform_ok=lambda: True,
        monitor_interval=0.05,
    )
    p.install(pack)
    return p


def test_load_is_explicit_and_reports_real_state(tmp_path: Path) -> None:
    p = make_provider(tmp_path)
    assert p.state == "installed"  # installing a pack never starts a worker
    assert p._client is None  # noqa: SLF001
    out = p.load()
    assert p.state == "ready" and out["adapter"] == {
        "tensors": 32,
        "parameters": 458752,
        "all_finite": True,
        "loaded_equals_saved": True,
    }
    status = p.status()
    assert status["worker"]["network_guard"] is True
    assert status["worker"]["offline"] == {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
    assert status["limits"]["mlx_peak_gb"] == 10.0
    pid = p._client.pid  # noqa: SLF001
    with pytest.raises(PackError) as err:
        p.load()
    assert err.value.code == "already_loaded"
    p.unload()
    assert p.state == "installed" and not alive(pid)  # type: ignore[arg-type]
    assert p._monitor is None  # noqa: SLF001


def test_a_worker_that_does_not_confirm_offline_mode_is_not_used(tmp_path: Path) -> None:
    p = make_provider(tmp_path, "no_guard")
    with pytest.raises(WorkerError) as err:
        p.load()
    assert err.value.code == "offline_not_enforced"
    assert p.state == "error" and p._client is None  # noqa: SLF001


def test_a_load_error_from_the_worker_is_shown_and_not_retried(tmp_path: Path) -> None:
    p = make_provider(tmp_path, "bad_load")
    with pytest.raises(WorkerError):
        p.load()
    st = p.status()
    assert st["state"] == "error" and st["error"]["code"] == "worker_error:adapter_mismatch"
    assert p._client is None  # noqa: SLF001  (no silent restart)


def test_load_is_refused_when_the_machine_is_already_beyond_a_limit(tmp_path: Path) -> None:
    def pressured(pid: int | None) -> dict:
        return {**no_sample(pid), "pressure_level": 4}

    p = make_provider(tmp_path, sampler=pressured)
    with pytest.raises(PackError) as err:
        p.load()
    assert err.value.code == "memory_pressure_critical"
    assert p._client is None  # noqa: SLF001  (no worker was even started)


def test_an_unreadable_baseline_stops_the_load(tmp_path: Path) -> None:
    def broken(pid: int | None) -> dict:
        raise SampleError("unreadable")

    p = make_provider(tmp_path, sampler=broken)
    with pytest.raises(PackError) as err:
        p.load()
    assert err.value.code == "invalid_sample"


def test_a_resource_violation_while_serving_kills_the_worker(tmp_path: Path) -> None:
    state = {"hot": False}

    def sampler(pid: int | None) -> dict:
        return {**no_sample(pid), "rss_gb": 12.0 if state["hot"] and pid else 1.0}

    p = make_provider(tmp_path, "hang", sampler=sampler)
    p.load()
    pid = p._client.pid  # noqa: SLF001
    state["hot"] = True
    with pytest.raises(WorkerError) as err:
        p.generate(MESSAGES, timeout_s=20)
    assert err.value.code == "resource_violation"
    assert p.state == "error" and not alive(pid)  # type: ignore[arg-type]
    assert p.status()["error"]["message"] == "rss_limit"


def test_an_mlx_peak_above_the_limit_stops_after_the_request(tmp_path: Path) -> None:
    p = make_provider(tmp_path, FAKE_AX01_PEAK="11000000000")
    with pytest.raises(WorkerError) as err:
        p.load()  # the peak is reported at load time already
    assert err.value.code == "resource_violation"
    assert p.state == "error"


def test_generate_returns_raw_text_and_never_retries(tmp_path: Path) -> None:
    p = make_provider(tmp_path, FAKE_AX01_ANSWER="not json at all")
    p.load()
    out = p.generate(MESSAGES)
    assert out["status"] == "ok" and out["raw_output"] == "not json at all"  # no repair
    assert p.requests_made == 1 and p.state == "ready"
    assert p.last_request["status"] == "ok"  # type: ignore[index]


def test_cancel_stops_a_running_request(tmp_path: Path) -> None:
    import threading

    p = make_provider(tmp_path, "hang")
    p.load()
    result: dict = {}
    t = threading.Thread(target=lambda: result.update(p.generate(MESSAGES, timeout_s=30)))
    t.start()
    time.sleep(0.4)
    assert p.state == "busy" and p.cancel() is True
    t.join(10)
    assert result["status"] == "cancelled" and p.state == "ready"
    assert p.cancel() is False  # nothing running


def test_the_worker_side_deadline_reports_timeout_and_the_worker_stays_usable(
    tmp_path: Path,
) -> None:
    p = make_provider(tmp_path, "hang")
    p.load()
    out = p.generate(MESSAGES, timeout_s=0.6)
    assert out["status"] == "timeout" and "raw_output" not in out
    assert p.state == "ready" and p.requests_made == 1  # no retry, no restart


def test_a_silent_worker_is_cut_off_by_the_client_deadline(tmp_path: Path) -> None:
    p = make_provider(tmp_path, "late", FAKE_AX01_DELAY="40")
    p.load()
    c = p._client  # noqa: SLF001
    with pytest.raises(WorkerError) as err:
        c.call("generate", {"messages": MESSAGES, "max_tokens": 1, "timeout_s": 1}, 0.8)
    assert err.value.code == "worker_timeout"
    p.shutdown()


def test_messages_must_come_from_the_pinned_prompt_contract(tmp_path: Path) -> None:
    p = make_provider(tmp_path)
    p.load()
    with pytest.raises(WorkerError) as err:
        p.generate([{"role": "system", "content": "another instruction"}, MESSAGES[1]])
    assert (
        err.value.code == "worker_error"
        and err.value.details["worker_code"] == "prompt_contract_mismatch"
    )
    assert p.state == "ready"
    # sanity: the real router input maps to exactly these two messages
    assert [
        m["role"]
        for m in chat_messages(
            __import__("axiom_router.prompt", fromlist=["x"]).RouterInput("r", {})
        )
    ] == [
        "system",
        "user",
    ]


def test_unsupported_platform_and_missing_pack_are_actionable(tmp_path: Path) -> None:
    reg, _ = make_registry_and_pack(tmp_path)
    p = Ax01Provider(tmp_path / "d", registry=reg, platform_ok=lambda: False)
    assert p.state == "unsupported"
    with pytest.raises(PackError) as err:
        p.load()
    assert err.value.code == "unsupported_platform"
    q = Ax01Provider(tmp_path / "d2", registry=reg, platform_ok=lambda: True)
    assert q.state == "not_installed"
    with pytest.raises(PackError) as err2:
        q.load()
    assert err2.value.code == "not_installed"


# ------------------------------------- the real worker script (no model)

REAL_WORKER = Path(__file__).parents[1] / "src" / "axiom_studio" / "ax01" / "worker.py"


NETWORK_PROBE = """
import importlib.util, os, socket, sys

spec = importlib.util.spec_from_file_location("w", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)  # importing the worker disables sockets and sets the offline flags
assert os.environ["HF_HUB_OFFLINE"] == "1" and os.environ["TRANSFORMERS_OFFLINE"] == "1"


def attempt(fn):
    try:
        fn()
    except OSError:
        return "refused"
    return "connected"


print([
    attempt(lambda: socket.create_connection(("127.0.0.1", 9), 1)),
    attempt(lambda: socket.getaddrinfo("example.com", 80)),
    attempt(lambda: socket.socket().connect(("127.0.0.1", 9))),
])
"""


def test_the_real_worker_disables_the_network_before_anything_else() -> None:
    out = subprocess.run(
        [sys.executable, "-I", "-c", NETWORK_PROBE, str(REAL_WORKER)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "['refused', 'refused', 'refused']"


def test_the_real_worker_answers_hello_and_refuses_unknown_operations_and_bad_envelopes() -> None:
    p = subprocess.Popen(
        [sys.executable, "-I", str(REAL_WORKER)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={"PATH": "/usr/bin:/bin"},
    )
    assert p.stdin and p.stdout
    try:
        for line, expect in (
            (b'{"v":1,"id":"a","op":"hello","params":{}}', "protocol"),
            (b'{"v":1,"id":"b","op":"run_shell","params":{}}', "unknown_operation"),
            (b'{"v":1,"id":"c","op":"generate","params":{"messages":[]}}', "not_loaded"),
            (b'{"v":1,"id":"d","op":"hello","params":{},"x":1}', "invalid_request"),
            (b"not json", "invalid_request"),
            (b'{"v":1,"id":"e","op":"hello","params":{"a":NaN}}', "invalid_request"),
        ):
            p.stdin.write(line + b"\n")
            p.stdin.flush()
            reply = p.stdout.readline().decode()
            assert expect in reply, (line, reply)
    finally:
        p.stdin.close()
        assert p.wait(timeout=15) == 0  # end of input is a clean stop


# ------------------------------------ readiness is verified and stays truthful (STUDIO-003)


def test_ready_carries_the_evidence_of_what_was_actually_verified(tmp_path: Path) -> None:
    p = make_provider(tmp_path)
    assert p.status()["verification"] is None  # installed is not ready
    p.load()
    v = p.status()["verification"]
    assert v["files_hashed"] == 5 and v["worker_protocol"] == "axiom.ax01-worker/1"
    assert v["offline_confirmed"] is True and v["socket_guard"] is True
    assert v["adapter_equals_saved_file"] is True and v["adapter_all_finite"] is True
    assert v["adapter_tensors"] == 32 and v["stop_token_ids"] == [151643, 151645]
    assert v["generated_tokens_during_load"] == 0  # loading never generates
    p.unload()
    assert p.status()["verification"] is None


def test_a_worker_that_disappears_while_ready_is_reported_as_an_error_not_as_ready(
    tmp_path: Path,
) -> None:
    p = make_provider(tmp_path)
    p.load()
    pid = p._client.pid  # noqa: SLF001
    os.killpg(pid, signal.SIGKILL)  # external kill: crash, OOM kill, a person's Activity Monitor
    deadline = time.time() + 5
    status = p.status()
    while status["state"] == "ready" and time.time() < deadline:
        time.sleep(0.1)
        status = p.status()
    assert status["state"] == "error" and status["error"]["code"] == "worker_exited"
    assert status["verification"] is None and p._client is None  # noqa: SLF001
    with pytest.raises(PackError):
        p.generate(MESSAGES)  # no silent restart; the person loads it again explicitly


def test_a_resource_stop_while_idle_is_shown_as_a_resource_violation(tmp_path: Path) -> None:
    hot = {"on": False}

    def sampler(pid: int | None) -> dict:
        return {**no_sample(pid), "rss_gb": 12.0 if hot["on"] and pid else 1.0}

    p = make_provider(tmp_path, sampler=sampler)
    p.load()
    hot["on"] = True
    deadline = time.time() + 5
    status = p.status()
    while status["state"] == "ready" and time.time() < deadline:
        time.sleep(0.1)
        status = p.status()
    assert status["state"] == "error" and status["error"]["code"] == "resource_violation"
    assert status["error"]["message"] == "rss_limit"
