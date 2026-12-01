"""INT-001B T4 (Issue #34), criterion R1: identities of the four existing operations.

Runs every committed example plan through the Core and prints, as JSON, the plan digest, the
result digest and the length of the canonical result bytes. Run it on the parent commit and on the
T4 head: equal output shows that the existing operations' plans and results are byte-identical. It
also checks that each historical EXP-005 reference Passport still passes structural validation and
its own integrity checks (recorded digests are only read, never rewritten). Identity is not
correctness; the numerical evidence is in EXP-001, EXP-002 and EXP-005.

Usage: uv run python benchmarks/t4_r1_identity.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from axiom import load_csv, parse_plan_json, run
from axiom.passport import integrity_checks, loads_passport, profile_from_dict
from axiom.plan import plan_sha256

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
REFERENCE = ROOT / "docs/evidence/experiments/EXP-005-cross-platform/reference"


def main() -> int:
    profile = profile_from_dict(
        json.loads((EXAMPLES / "profiles/synthetic_regions.json").read_text(encoding="utf-8"))
    )
    dataset = load_csv(EXAMPLES / "synthetic_regions.csv", profile)
    plans = {}
    for path in sorted((EXAMPLES / "plans").glob("*.json")):
        plan = parse_plan_json(path.read_text(encoding="utf-8"))
        result = run(dataset, plan)
        plans[path.name] = {
            "operation": plan.operation,
            "plan_sha256": plan_sha256(plan),
            "result_sha256": result.result_sha256,
            "canonical_bytes": len(result.canonical_json.encode("utf-8")),
        }
    passports = {}
    for path in sorted(REFERENCE.glob("*.passport.json")):
        passport = loads_passport(path.read_bytes())
        checks = integrity_checks(passport)
        passports[path.name] = {
            "result_sha256": passport["identity"]["result_sha256"],
            "integrity": sorted({c["status"] for c in checks}),
            "failed": [c["id"] for c in checks if c["status"] == "fail"],
        }
    out = {
        "dataset_sha256": dataset.logical_sha256,
        "plans": plans,
        "reference_passports": passports,
    }
    json.dump(out, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
