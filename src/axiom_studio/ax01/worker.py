"""AX-01 worker process (STUDIO-002): one bounded model session behind ``axiom.ax01-worker/1``.

Run as ``<pack python> -I worker.py`` by the Studio service, never imported. It uses only the standard
library and the pinned MLX packages of the model pack: it does not import Core, the Guard or Studio, so the
model runtime stays outside the mandatory runtime. It speaks JSON lines on stdin/stdout, one object per
line, ``{"v":1,"id":..,"op":..,"params":{..}}`` -> ``{"v":1,"id":..,"ok":true|false,..}``.

Allow-listed operations: ``hello``, ``load``, ``generate``, ``cancel``, ``unload``, ``shutdown``. There is no
operation that runs code, reads a path other than the two directories given to ``load``, or reaches a
network: sockets are disabled before anything else is imported and the offline flags are verified. Prompt
and output text is never written to stderr. The worker exits when its parent disappears or stdin closes.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time

PROTOCOL = "axiom.ax01-worker/1"
MAX_LINE = 1 << 20
MAX_OUTPUT_CHARS = 64 * 1024
MAX_NEW_TOKENS = 256
WORKER_VERSION = "1"
_PARENT = os.getppid()


def _no_network() -> None:
    import socket

    def refuse(*_a, **_k):
        raise OSError("network access is disabled in the AX-01 worker")

    socket.socket.connect = refuse  # type: ignore[method-assign]
    socket.socket.connect_ex = refuse  # type: ignore[method-assign]
    socket.create_connection = refuse
    socket.getaddrinfo = refuse
    socket.gethostbyname = refuse


os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ.setdefault("NO_COLOR", "1")
_no_network()

_out_lock = threading.Lock()
_STDOUT = sys.stdout.buffer


def reply(rid, ok: bool, **body) -> None:
    payload = {"v": 1, "id": rid, "ok": ok, **body}
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    if len(data) + 1 > MAX_LINE:
        data = json.dumps(
            {"v": 1, "id": rid, "ok": False, "error": {"code": "reply_too_large"}},
            separators=(",", ":"),
        ).encode()
    with _out_lock:
        _STDOUT.write(data + b"\n")
        _STDOUT.flush()


def fail(rid, code: str, message: str = "") -> None:
    reply(rid, False, error={"code": code, "message": message[:200]})


def _watch_parent() -> None:
    while True:
        time.sleep(1.0)
        if os.getppid() != _PARENT:
            os._exit(3)


class Session:
    def __init__(self) -> None:
        self.model = None
        self.tokenizer = None
        self.expect: dict = {}
        self.busy = threading.Lock()
        self.cancel = threading.Event()
        self.current_id = None
        self.load_s = 0.0
        self.generated = 0

    # ------------------------------------------------------------------ hello
    def hello(self, rid, params) -> None:
        import importlib.metadata as md

        def ver(name):
            try:
                return md.version(name)
            except md.PackageNotFoundError:
                return None

        reply(
            rid,
            True,
            result={
                "protocol": PROTOCOL,
                "worker_version": WORKER_VERSION,
                "pid": os.getpid(),
                "python": f"{sys.version_info[0]}.{sys.version_info[1]}",
                "python_full": sys.version.split()[0],
                "mlx": ver("mlx"),
                "mlx-lm": ver("mlx-lm"),
                "offline": {
                    "HF_HUB_OFFLINE": os.environ.get("HF_HUB_OFFLINE"),
                    "TRANSFORMERS_OFFLINE": os.environ.get("TRANSFORMERS_OFFLINE"),
                },
                "network_guard": True,
                "loaded": self.model is not None,
            },
        )

    # ------------------------------------------------------------------ load
    def load(self, rid, params) -> None:
        if self.model is not None:
            return fail(rid, "already_loaded", "unload the model first")
        try:
            model_dir = str(params["model_dir"])
            adapter_dir = str(params["adapter_dir"])
            expect = params["expect"]
            versions = expect["versions"]
            mem_limit = int(params["memory_limit_bytes"])
        except (KeyError, TypeError, ValueError):
            return fail(
                rid,
                "invalid_params",
                "load needs model_dir, adapter_dir, expect, memory_limit_bytes",
            )
        import importlib.metadata as md

        for pkg, want in versions.items():
            try:
                have = md.version(pkg)
            except md.PackageNotFoundError:
                have = None
            if have != want:
                return fail(rid, "runtime_mismatch", f"{pkg} is {have}, expected {want}")
        if f"{sys.version_info[0]}.{sys.version_info[1]}" != expect["python"]:
            return fail(rid, "runtime_mismatch", "python version differs from the pack")
        if os.environ.get("HF_HUB_OFFLINE") != "1" or os.environ.get("TRANSFORMERS_OFFLINE") != "1":
            return fail(rid, "offline_flags_missing", "offline flags are not set")
        try:
            import mlx.core as mx
            import numpy as np
            from mlx.utils import tree_flatten
            from mlx_lm import load as mlx_load
        except Exception as exc:  # noqa: BLE001
            return fail(rid, "runtime_import_failed", type(exc).__name__)
        t0 = time.perf_counter()
        try:
            mx.set_memory_limit(mem_limit)
            mx.reset_peak_memory()
            model, tokenizer = mlx_load(model_dir, adapter_path=adapter_dir)
            saved = {
                k: np.array(v.astype(mx.float32))
                for k, v in mx.load(os.path.join(adapter_dir, "adapters.safetensors")).items()
            }
            live = {
                k: np.array(v.astype(mx.float32))
                for k, v in tree_flatten(model.parameters())
                if k.rsplit(".", 1)[-1] in ("lora_a", "lora_b")
            }
            problems = _adapter_problems(saved, live, model_dir, expect)
            if problems:
                del model, tokenizer
                return fail(rid, "adapter_mismatch", "; ".join(problems[:3]))
            mx.synchronize()
            eos = sorted(tokenizer.eos_token_ids)
            if eos != sorted(expect["stop_token_ids"]):
                del model, tokenizer
                return fail(rid, "stop_tokens_mismatch", f"stop ids are {eos}")
        except Exception as exc:  # noqa: BLE001
            return fail(rid, "load_failed", type(exc).__name__)
        self.model, self.tokenizer, self.expect = model, tokenizer, expect
        self.load_s = time.perf_counter() - t0
        reply(
            rid,
            True,
            result={
                "load_seconds": round(self.load_s, 3),
                "mlx_active_bytes": int(mx.get_active_memory()),
                "mlx_peak_bytes": int(mx.get_peak_memory()),
                "adapter": {
                    "tensors": len(saved),
                    "parameters": int(sum(v.size for v in saved.values())),
                    "all_finite": True,
                    "loaded_equals_saved": True,
                },
                "stop_token_ids": eos,
            },
        )

    # ------------------------------------------------------------------ generate
    def start_generate(self, rid, params) -> None:
        if self.model is None:
            return fail(rid, "not_loaded", "load the model first")
        try:
            messages = params["messages"]
            max_tokens = int(params["max_tokens"])
            timeout_s = float(params["timeout_s"])
        except (KeyError, TypeError, ValueError):
            return fail(rid, "invalid_params", "generate needs messages, max_tokens, timeout_s")
        purpose = params.get("purpose", "planner")
        if purpose not in ("planner", "insight"):
            return fail(rid, "invalid_params", "unknown purpose")
        contract = (
            self.expect.get("insight_system_sha256")
            if purpose == "insight"
            else self.expect["system_sha256"]
        )
        if contract is None:
            return fail(rid, "invalid_params", "this pack has no insight contract")
        if not (
            1 <= max_tokens <= min(MAX_NEW_TOKENS, int(self.expect.get("max_new_tokens", 256)))
        ):
            return fail(rid, "invalid_params", "max_tokens out of range")
        if not (0.5 <= timeout_s <= 300):
            return fail(rid, "invalid_params", "timeout_s out of range")
        ok = (
            isinstance(messages, list)
            and len(messages) == 2
            and all(isinstance(m, dict) and set(m) == {"role", "content"} for m in messages)
            and [m["role"] for m in messages] == ["system", "user"]
            and all(
                isinstance(m["content"], str) and 0 < len(m["content"]) <= 64 * 1024
                for m in messages
            )
        )
        if not ok:
            return fail(
                rid, "invalid_params", "messages must be exactly one system and one user message"
            )
        if hashlib.sha256(messages[0]["content"].encode()).hexdigest() != contract:
            return fail(
                rid, "prompt_contract_mismatch", "system instruction differs from the pack contract"
            )
        if not self.busy.acquire(blocking=False):
            return fail(rid, "busy", "another request is running")
        self.cancel.clear()
        self.current_id = rid
        threading.Thread(
            target=self._generate, args=(rid, messages, max_tokens, timeout_s), daemon=True
        ).start()

    def _generate(self, rid, messages, max_tokens: int, timeout_s: float) -> None:
        try:
            import mlx.core as mx
            from mlx_lm import stream_generate

            t0 = time.perf_counter()
            ids = self.tokenizer.apply_chat_template(
                messages, add_generation_prompt=True, enable_thinking=False
            )
            mx.reset_peak_memory()
            text, last, status = "", None, "ok"
            for resp in stream_generate(self.model, self.tokenizer, ids, max_tokens=max_tokens):
                text += resp.text
                last = resp
                if self.cancel.is_set():
                    status = "cancelled"
                    break
                if time.perf_counter() - t0 > timeout_s:
                    status = "timeout"
                    break
                if len(text) > MAX_OUTPUT_CHARS:
                    status = "output_too_large"
                    break
            elapsed = time.perf_counter() - t0
            self.generated += 1
            body = {
                "status": status,
                "elapsed_ms": round(elapsed * 1000, 1),
                "prompt_tokens": len(ids),
                "mlx_peak_bytes": int(mx.get_peak_memory()),
                "mlx_active_bytes": int(mx.get_active_memory()),
            }
            if status == "ok" and last is not None:
                body.update(
                    raw_output=text,
                    generation_tokens=int(last.generation_tokens),
                    finish_reason=str(last.finish_reason),
                    generation_tps=float(last.generation_tps),
                    prompt_tps=float(last.prompt_tps),
                )
            elif status == "ok":
                body.update(raw_output="", generation_tokens=0, finish_reason="stop")
            reply(rid, True, result=body)
        except Exception as exc:  # noqa: BLE001
            fail(rid, "generate_failed", type(exc).__name__)
        finally:
            self.current_id = None
            self.busy.release()

    def cancel_request(self, rid, params) -> None:
        self.cancel.set()
        reply(rid, True, result={"cancel_requested": self.current_id is not None})

    # ------------------------------------------------------------------ unload
    def unload(self, rid, params) -> None:
        if self.busy.locked():
            return fail(rid, "busy", "a request is running")
        import gc

        self.model = self.tokenizer = None
        gc.collect()
        peak = active = None
        try:
            import mlx.core as mx

            mx.clear_cache()
            peak, active = int(mx.get_peak_memory()), int(mx.get_active_memory())
        except Exception:  # noqa: BLE001
            pass
        reply(
            rid, True, result={"unloaded": True, "mlx_active_bytes": active, "mlx_peak_bytes": peak}
        )


def _adapter_problems(saved, live, model_dir: str, expect: dict) -> list[str]:
    """Names, shapes, finiteness and values of the loaded adapter against the saved file and the pin."""
    import numpy as np

    out: list[str] = []
    cfg = json.loads(open(os.path.join(model_dir, "config.json"), encoding="utf-8").read())
    if cfg.get("model_type") != "qwen3":
        out.append("model_type is not qwen3")
        return out
    lora = expect["lora"]
    hidden, heads, kv = (
        int(cfg["hidden_size"]),
        int(cfg["num_attention_heads"]),
        int(cfg["num_key_value_heads"]),
    )
    head_dim = int(cfg.get("head_dim", hidden // heads))
    n_layers, rank = int(cfg["num_hidden_layers"]), int(lora["rank"])
    outs = {"q_proj": heads * head_dim, "v_proj": kv * head_dim}
    want = {}
    for layer in range(n_layers - int(lora["layers"]), n_layers):
        for key in lora["keys"]:
            proj = key.split(".")[-1]
            base = f"model.layers.{layer}.{key}"
            want[f"{base}.lora_a"] = (hidden, rank)
            want[f"{base}.lora_b"] = (rank, outs[proj])
    shapes = {k: tuple(v.shape) for k, v in saved.items()}
    out += [f"missing tensor {n}" for n in want if n not in shapes]
    out += [f"unexpected tensor {n}" for n in shapes if n not in want]
    out += [f"shape of {n}" for n, s in want.items() if n in shapes and shapes[n] != s]
    if len(saved) != int(expect["tensors"]):
        out.append("tensor count differs from the pin")
    if sum(int(v.size) for v in saved.values()) != int(expect["parameters"]):
        out.append("parameter count differs from the pin")
    for n in sorted(set(saved) | set(live)):
        if n not in saved or n not in live:
            out.append(f"tensor {n} not in both saved and live")
        elif not bool(np.isfinite(saved[n]).all()) or not bool(np.isfinite(live[n]).all()):
            out.append(f"tensor {n} not finite")
        elif not np.array_equal(saved[n], live[n]):
            out.append(f"live tensor {n} differs from the saved file")
    return out[:8]


def main() -> int:
    threading.Thread(target=_watch_parent, daemon=True).start()
    session = Session()
    ops = {
        "hello": session.hello,
        "load": session.load,
        "generate": session.start_generate,
        "cancel": session.cancel_request,
        "unload": session.unload,
    }
    stdin = sys.stdin.buffer
    print("ax01_worker ready", file=sys.stderr, flush=True)
    while True:
        line = stdin.readline(MAX_LINE + 1)
        if not line:
            return 0
        if len(line) > MAX_LINE:
            fail(None, "request_too_large")
            return 2
        try:
            req = json.loads(
                line.decode("utf-8"), parse_constant=lambda n: (_ for _ in ()).throw(ValueError(n))
            )
            rid, op, params = req["id"], req["op"], req["params"]
            if (
                req.get("v") != 1
                or set(req) != {"v", "id", "op", "params"}
                or not isinstance(params, dict)
            ):
                raise ValueError("envelope")
            if not isinstance(rid, str) or not isinstance(op, str):
                raise ValueError("types")
        except (ValueError, KeyError, UnicodeDecodeError, RecursionError, TypeError):
            fail(None, "invalid_request")
            continue
        if op == "shutdown":
            reply(rid, True, result={"stopping": True})
            return 0
        handler = ops.get(op)
        if handler is None:
            fail(rid, "unknown_operation")
            continue
        try:
            handler(rid, params)
        except Exception as exc:  # noqa: BLE001
            fail(rid, "internal_error", type(exc).__name__)


if __name__ == "__main__":
    raise SystemExit(main())
