"""Entry point: ``python -I -m axiom_studio`` serves the JSON-lines protocol on stdio (ADR 0013).

stdout carries protocol responses only; diagnostics go to stderr. Light operations are answered
on the reader thread; heavy operations (file reads, computation) run one at a time on a worker
thread so the service stays responsive. End of input or a ``shutdown`` request ends the process.
"""

from __future__ import annotations

import os
import queue
import sys
import threading

from .protocol import (
    ProtocolError,
    error_response,
    ok_response,
    parse_request,
    read_request_line,
)
from .service import Service, error_fields


def serve(service: Service, stdin, stdout) -> int:
    write_lock = threading.Lock()
    work: queue.Queue = queue.Queue()
    model_work: queue.Queue = queue.Queue()
    operations = frozenset(service.operations)

    def send(data: bytes) -> None:
        with write_lock:
            stdout.write(data)
            stdout.flush()

    def run(request_id: str, op: str, params: dict) -> None:
        try:
            send(ok_response(request_id, service.dispatch(op, params)))
        except Exception as exc:  # noqa: BLE001 - every failure becomes a structured response
            code, message, kind, details = error_fields(exc)
            if code == "internal_error":
                print(f"internal error in {op}: {type(exc).__name__}", file=sys.stderr, flush=True)
            send(error_response(request_id, code, message, kind=kind, details=details))

    def worker(queue_: queue.Queue) -> None:
        while True:
            item = queue_.get()
            if item is None:
                return
            run(*item)

    thread = threading.Thread(target=worker, args=(work,), name="studio-heavy", daemon=True)
    thread.start()
    model_thread = threading.Thread(
        target=worker, args=(model_work,), name="studio-model", daemon=True
    )
    model_thread.start()
    while not service.shutdown_requested:
        line = read_request_line(stdin)
        if line is None:
            break
        try:
            request_id, op, params = parse_request(line, operations)
        except ProtocolError as exc:
            send(error_response(exc.request_id, exc.code, exc.message, kind="ProtocolError"))
            continue
        lane = service.lane(op)
        if lane == "heavy":
            work.put((request_id, op, params))
        elif lane == "model":
            service.preempt(op)  # a planner request outranks a running insight request
            model_work.put((request_id, op, params))
        else:
            run(request_id, op, params)
    service.close()  # the AX-01 worker and any child it owns end with the service
    work.put(None)
    model_work.put(None)
    thread.join(timeout=60)
    model_thread.join(timeout=60)
    return 0


def main() -> int:
    service = Service(data_dir=os.environ.get("AXIOM_STUDIO_DATA_DIR") or None)
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    print("axiom_studio ready", file=sys.stderr, flush=True)
    return serve(service, stdin, stdout)


if __name__ == "__main__":
    raise SystemExit(main())
