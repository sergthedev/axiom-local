"""INT-001B T1 governance records stay consistent (documentation guards; no model or data)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = ROOT / "docs" / "decisions"


def _status_line(path: Path) -> str:
    match = re.search(r"^- Status: (.*)$", path.read_text(encoding="utf-8"), re.MULTILINE)
    assert match, path
    return match.group(1)


def test_adr_status_lines_and_the_index_agree_for_0017_to_0020() -> None:
    index = (DECISIONS / "README.md").read_text(encoding="utf-8")
    for number in ("0017", "0018", "0019", "0020"):
        (path,) = DECISIONS.glob(f"{number}-*.md")
        status = _status_line(path)
        assert status.startswith("Accepted"), (number, status)
        assert (
            "runtime authorization" in status
            or "build authorization" in status
            or "protocol preparation only" in status
        )
        row = next(line for line in index.splitlines() if line.startswith(f"| [{number}]"))
        assert "Accepted" in row and "Proposed" not in row.split("|")[-2], row
        assert "## Acceptance record (INT-001B T1, Issue #31)" in path.read_text(encoding="utf-8")


def test_earlier_adrs_are_not_claimed_to_be_ratified() -> None:
    index = (DECISIONS / "README.md").read_text(encoding="utf-8")
    for number in (
        "0002",
        "0003",
        "0004",
        "0005",
        "0006",
        "0009",
        "0010",
        "0011",
        "0012",
        "0013",
        "0014",
        "0015",
        "0016",
    ):
        row = next(line for line in index.splitlines() if line.startswith(f"| [{number}]"))
        assert row.rstrip().endswith("| Proposed |"), row


def test_the_reserved_identifiers_are_unused_and_the_map_carries_the_original_hashes() -> None:
    assert not list(DECISIONS.glob("0021-*")) and not list(DECISIONS.glob("0022-*"))
    text = (DECISIONS / "ID_RESERVATIONS.md").read_text(encoding="utf-8")
    for reserved, original in (("0021", "0013"), ("0022", "0014")):
        row = next(
            line
            for line in text.splitlines()
            if line.startswith(f"| **{reserved}** | {original} |")
        )
        cells = [c.strip() for c in row.strip("|").split("|")]
        blob, sha = cells[-2].strip("`"), cells[-1].strip("`")
        assert re.fullmatch(r"[0-9a-f]{40}", blob) and re.fullmatch(r"[0-9a-f]{64}", sha), row
    assert "next unused identifier" in text.lower() and "0023" in text
    assert "docs/decisions/ID_RESERVATIONS.md" in (
        ROOT / "docs" / "evidence" / "int-001b" / "GOVERNANCE_STATUS.md"
    ).read_text(encoding="utf-8")


def test_the_scope_lock_keeps_its_exclusions_and_states_the_two_narrow_amendments() -> None:
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "RAG, forecasting" in agents  # the original exclusion line is intact
    assert "Static, local, versioned method-card lookup" in agents
    assert "correlation matrix" in agents and "explicitly authorized under review" in agents
    assert "no\nother roadmap item" in agents or "no other roadmap item" in agents.replace(
        "\n", " "
    )
    assert "Approved exception (stacked draft branches)" in agents
    assert "stacked draft branch" in (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "RAG" in agents.split("Still out of scope")[1].split("## ")[0]


def test_the_dependency_policy_is_applied_exactly_as_approved() -> None:
    # T1 asserted that scipy was not yet a direct dependency. T4 (Issue #34) applies the owner's
    # policy: scipy is direct and pinned at the version already locked; statsmodels and pandas
    # stay absent.
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    dependencies = pyproject.split("dependencies = [")[1].split("]")[0]
    assert '"scipy==1.18.1"' in dependencies
    assert "statsmodels" not in pyproject and "pandas" not in pyproject
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    assert lock.count('name = "scipy"\nversion = "1.18.1"') == 1
    assert '{ name = "scipy", specifier = "==1.18.1" }' in lock
    tickets = (
        ROOT / "docs" / "research" / "intelligence-001" / "TICKETS_AND_DEPENDENCIES.md"
    ).read_text(encoding="utf-8")
    assert "remains transitive in this ticket" not in tickets and "Amended by Issue #31" in tickets
