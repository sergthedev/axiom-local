#!/usr/bin/env python3
"""End-to-end smoke test of the Python service from a given interpreter (a bundled runtime or the venv).

Starts ``<python> -I -B -m axiom_studio`` with a minimal environment, loads the synthetic example CSV,
confirms one Pearson analysis through the Guard, creates a passport (fresh-process analysis) and replays it
(fresh process). It uses no model and never calls AX-01. Prints one line per step and exits non-zero on the
first failure. Used for the packaged runtime and for the development environment alike.

    smoke_service.py <python> <example.csv> <data-dir> [--restart]
"""

from __future__ import annotations

import json
import subprocess
import sys

PROFILE = {
    "encoding": "utf-8",
    "delimiter": ",",
    "decimal": ".",
    "columns": [
        {"name": "region_id", "kind": "text"},
        {"name": "macro_region", "kind": "text"},
        {"name": "gdp_per_capita", "kind": "numeric"},
        {"name": "unemployment_rate", "kind": "numeric"},
        {"name": "education_years", "kind": "numeric"},
        {"name": "household_income", "kind": "numeric"},
    ],
}
PLAN = {"operation": "relate", "x": "education_years", "y": "gdp_per_capita", "method": "pearson"}


class Service:
    def __init__(self, python: str, data_dir: str) -> None:
        env = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "AXIOM_STUDIO_DATA_DIR": data_dir}
        self.p = subprocess.Popen(
            [python, "-I", "-B", "-m", "axiom_studio"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=env, cwd="/",
        )  # fmt: skip
        self.n = 0

    def call(self, op: str, **params):
        self.n += 1
        assert self.p.stdin and self.p.stdout
        line = json.dumps({"v": 1, "id": f"s{self.n}", "op": op, "params": params}) + "\n"
        self.p.stdin.write(line.encode())
        self.p.stdin.flush()
        reply = json.loads(self.p.stdout.readline())
        if not reply["ok"]:
            raise SystemExit(f"{op} failed: {reply['error']['code']}: {reply['error']['message']}")
        return reply["result"]

    def close(self) -> int:
        assert self.p.stdin
        self.p.stdin.close()
        return self.p.wait(timeout=60)


def main() -> int:
    python, csv, data_dir = sys.argv[1], sys.argv[2], sys.argv[3]
    svc = Service(python, data_dir)
    hello = svc.call("hello")
    print("hello", hello["protocol"], "persistence", hello["persistence"]["available"],
          "ax01", hello["modes"]["ax01"]["state"])  # fmt: skip
    env = svc.call("engine_status")
    print("engine", env["python"], env["machine"], "numpy", env["packages"].get("numpy"),
          "code_commit", env["code"].get("commit"))  # fmt: skip
    ds = svc.call("load_dataset", path=csv, profile=PROFILE)
    print("loaded", ds["n_rows"], "rows", ds["raw_sha256"][:12])
    review = svc.call("propose_plan", dataset_id=ds["dataset_id"], plan=PLAN)
    view = review["confirmation"]
    run = svc.call("confirm_run", dataset_id=ds["dataset_id"], token=view["token"],
                   digest=view["confirmation_digest"])  # fmt: skip
    print(
        "analysis", run["analysis_id"], "result", run["result_sha256"][:12], "source", run["source"]
    )
    passport = svc.call("create_passport", analysis_id=run["analysis_id"])["passport"]
    print("passport", passport["passport_sha256"][:12], "matches_confirmed_result",
          passport["matches_confirmed_result"])  # fmt: skip
    replay = svc.call("replay_passport", analysis_id=run["analysis_id"])["passport"]["replays"][-1]
    print("replay verdict", replay["verdict"], "environment", replay["environment_status"])
    if replay["verdict"] != "exact_match" or not passport["matches_confirmed_result"]:
        raise SystemExit("replay did not reproduce the result")
    rc = svc.close()
    print("exit", rc)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
