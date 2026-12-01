"""The Core+ method registry (ADR 0019 decision 1): every entry must point at real evidence.

Adding a method without its plan tag, result version, oracle tests, Guard rule, interface contract, insight
facts, method cards (EN and TR, expert review marked pending) and references fails here.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from axiom import ops_corr_matrix, plan
from axiom.method_registry import METHODS, REGISTRY_VERSION, method
from axiom.passport_schema import OPERATION_RESULTS
from axiom_router.guard import MANUAL_ONLY_OPERATIONS
from axiom_studio.insights_service import DETERMINISTIC_ONLY_OPERATIONS

ROOT = Path(__file__).resolve().parents[1]
IDS = [m["method_id"] for m in METHODS]


def test_registry_is_versioned_and_ids_are_unique() -> None:
    assert REGISTRY_VERSION == "axiom.method-registry/1"
    assert len(IDS) == len(set(IDS)) and IDS
    assert method("relate.corr_matrix")["operation"] == "corr_matrix"
    with pytest.raises(KeyError):
        method("relate.unknown")


@pytest.mark.parametrize("entry", METHODS, ids=IDS)
def test_every_entry_has_its_plan_result_and_passport_contract(entry) -> None:
    op = entry["operation"]
    assert op in {t.model_fields["operation"].annotation.__args__[0] for t in plan._PLAN_TYPES}  # noqa: SLF001
    assert op in OPERATION_RESULTS
    assert re.fullmatch(rf"axiom\.result\.{op}/\d+", entry["result_version"])
    assert entry["result_version"] == ops_corr_matrix.RESULT_VERSION
    assert entry["expert_review"] == "pending"


@pytest.mark.parametrize("entry", METHODS, ids=IDS)
def test_every_entry_points_at_existing_tests_cards_and_interface(entry) -> None:
    paths = [*entry["oracle_tests"], *entry["integration_tests"], entry["tolerances"]]
    paths += [entry["ui_contract"], entry["decision"], *entry["method_cards"].values()]
    for rel in paths:
        assert (ROOT / rel).is_file(), rel
    assert set(entry["method_cards"]) == {"en", "tr"}


@pytest.mark.parametrize("entry", METHODS, ids=IDS)
def test_method_cards_state_pending_review_and_limitations_and_cite_only_known_sources(entry) -> None:
    refs = (ROOT / "REFERENCES.md").read_text("utf-8")
    for ref in entry["references"]:
        assert f"| {ref} |" in refs, ref
    for lang, rel in entry["method_cards"].items():
        text = (ROOT / rel).read_text("utf-8")
        assert entry["method_id"] in text
        marker = "Expert review: pending" if lang == "en" else "Uzman incelemesi: bekliyor"
        assert marker in text
        for ref in re.findall(r"REF-\d{3}", text):
            assert ref in entry["references"], (rel, ref)
        heading = "## Limitations" if lang == "en" else "## Sınırlamalar"
        assert heading in text


@pytest.mark.parametrize("entry", METHODS, ids=IDS)
def test_guard_and_insight_contracts_match_the_entry(entry) -> None:
    op = entry["operation"]
    assert (op in MANUAL_ONLY_OPERATIONS) == (entry["guard"]["routes"] == ["manual"])
    assert (op in DETERMINISTIC_ONLY_OPERATIONS) == (entry["insight_mode"] == "deterministic_only")
    facts = (ROOT / "src/axiom_studio/insights/facts.py").read_text("utf-8")
    for kind in entry["insight_facts"]:
        assert f'"{kind}"' in facts, kind


@pytest.mark.parametrize("entry", METHODS, ids=IDS)
def test_every_closed_code_has_an_interface_text_in_both_languages(entry) -> None:
    for lang in ("en", "tr"):
        i18n = (ROOT / f"studio/src/i18n/{lang}.ts").read_text("utf-8")
        for code in entry["undefined_reasons"]:
            assert f'"cm.reason.{code}"' in i18n, (lang, code)
        for code in entry["diagnostics"]["psd_not_computed"]:
            assert f'"cm.psdNot.{code}"' in i18n, (lang, code)
        for code in entry["diagnostics"]["psd"]:
            assert f'"cm.psd.{code}"' in i18n, (lang, code)
