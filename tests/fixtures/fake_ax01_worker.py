"""FAKE AX-01 worker for automated tests. It contains no model and produces no real inference.

It speaks the same ``axiom.ax01-worker/1`` protocol as ``axiom_studio/ax01/worker.py`` and
misbehaves on request (``FAKE_AX01_MODE``) so that the supervisor, provider and service can be
tested for timeouts,
crashes, invalid or oversize replies and stale answers. The canned answer is ``FAKE_AX01_ANSWER``.
"""

import hashlib
import json
import os
import sys
import threading
import time

MODE = os.environ.get("FAKE_AX01_MODE", "ok")
ANSWER = os.environ.get(
    "FAKE_AX01_ANSWER", '{"version":"axiom.candidate/1","action":"REJECT","reason":"out_of_scope"}'
)
DELAY = float(os.environ.get("FAKE_AX01_DELAY", "0"))
PEAK = int(os.environ.get("FAKE_AX01_PEAK", "1000000000"))
OUT = sys.stdout.buffer
LOCK = threading.Lock()
cancel = threading.Event()
loaded = False
expect = {}


def send(obj, raw=None):
    with LOCK:
        OUT.write(
            raw if raw is not None else json.dumps(obj, separators=(",", ":")).encode() + b"\n"
        )
        OUT.flush()


def ok(rid, **result):
    send({"v": 1, "id": rid, "ok": True, "result": result})


def err(rid, code, message=""):
    send({"v": 1, "id": rid, "ok": False, "error": {"code": code, "message": message}})


def gen(rid, messages, timeout_s=3600.0, purpose="planner"):
    t0 = time.time()
    if MODE == "crash":
        os._exit(7)
    if MODE == "garbage":
        send(None, raw=b"this is not json\n")
        return
    if MODE == "oversize":
        send(None, raw=b'{"v":1,"id":"' + b"x" * (5 << 20) + b'"}\n')
        return
    if MODE == "wrong_id":
        ok("zzzz", status="ok", raw_output=ANSWER)
        return
    if MODE in ("hang", "slow", "late"):
        end = time.time() + (timeout_s if MODE == "hang" else DELAY)
        while time.time() < end:
            if cancel.is_set():
                ok(
                    rid,
                    status="cancelled",
                    elapsed_ms=1,
                    prompt_tokens=1,
                    mlx_peak_bytes=PEAK,
                    mlx_active_bytes=PEAK,
                )
                return
            time.sleep(0.02)
        if MODE == "hang":  # the worker-side deadline: report a timeout, never an answer
            ok(
                rid,
                status="timeout",
                elapsed_ms=round((time.time() - t0) * 1000, 1),
                prompt_tokens=1,
                mlx_peak_bytes=PEAK,
                mlx_active_bytes=PEAK,
            )
            return
    raw = json.dumps(messages) if MODE == "echo" else ANSWER
    if purpose == "insight":
        raw = os.environ.get("FAKE_AX01_INSIGHT_ANSWER", raw)
    ok(
        rid,
        status="ok",
        raw_output=raw,
        elapsed_ms=round((time.time() - t0) * 1000, 1),
        prompt_tokens=10,
        generation_tokens=5,
        finish_reason="stop",
        generation_tps=1.0,
        prompt_tps=1.0,
        mlx_peak_bytes=PEAK,
        mlx_active_bytes=PEAK,
    )


def main():
    global loaded, expect
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return
        req = json.loads(line)
        rid, op, params = req["id"], req["op"], req["params"]
        if op == "hello":
            ok(
                rid,
                protocol="axiom.ax01-worker/9" if MODE == "bad_protocol" else "axiom.ax01-worker/1",
                worker_version="fake",
                pid=os.getpid(),
                python="3.12",
                python_full="3.12.0",
                mlx="0.32.4",
                **{"mlx-lm": "0.32.2"},
                offline={"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"},
                network_guard=MODE != "no_guard",
                loaded=loaded,
            )
        elif op == "load":
            if MODE == "bad_load":
                err(rid, "adapter_mismatch", "fake")
            else:
                expect, loaded = params["expect"], True
                ok(
                    rid,
                    load_seconds=0.01,
                    mlx_active_bytes=PEAK,
                    mlx_peak_bytes=PEAK,
                    adapter={
                        "tensors": 32,
                        "parameters": 458752,
                        "all_finite": True,
                        "loaded_equals_saved": True,
                    },
                    stop_token_ids=expect["stop_token_ids"],
                )
        elif op == "generate":
            msgs = params["messages"]
            purpose = params.get("purpose", "planner")
            want = expect.get("insight_system_sha256" if purpose == "insight" else "system_sha256")
            if want is None or hashlib.sha256(msgs[0]["content"].encode()).hexdigest() != want:
                err(rid, "prompt_contract_mismatch")
                continue
            cancel.clear()
            threading.Thread(
                target=gen,
                args=(rid, msgs, float(params.get("timeout_s", 3600)), purpose),
                daemon=True,
            ).start()
        elif op == "cancel":
            cancel.set()
            ok(rid, cancel_requested=True)
        elif op == "unload":
            loaded = False
            ok(rid, unloaded=True, mlx_active_bytes=0, mlx_peak_bytes=PEAK)
        elif op == "shutdown":
            ok(rid, stopping=True)
            return
        else:
            err(rid, "unknown_operation")


main()
