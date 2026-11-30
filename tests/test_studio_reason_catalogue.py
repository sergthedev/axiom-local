"""Every CLARIFY and REJECT reason of the router contract has a message in both UI languages.

The Analysis screen shows ``reason.<code>`` instead of the raw code (STUDIO-005). A reason added
to ``axiom_router.contract`` without a message would silently fall back to the code, so this test
keeps them in step.
"""

from __future__ import annotations

import re
from pathlib import Path

from axiom_router.contract import CLARIFY_REASONS, REJECT_REASONS

ROOT = Path(__file__).resolve().parents[1]
CATALOGUES = {
    "en": ROOT / "studio" / "src" / "i18n" / "en.ts",
    "tr": ROOT / "studio" / "src" / "i18n" / "tr.ts",
}


def _reason_keys(path: Path) -> set[str]:
    text = path.read_text(encoding="utf-8")
    return set(re.findall(r'^\s*"reason\.([a-z_]+)":\s*"[^"\n]+', text, flags=re.MULTILINE))


def test_every_contract_reason_has_a_message_in_both_languages() -> None:
    expected = set(CLARIFY_REASONS) | set(REJECT_REASONS)
    assert len(expected) == 18
    for language, path in CATALOGUES.items():
        keys = _reason_keys(path)
        assert expected <= keys, (language, sorted(expected - keys))


def test_no_message_for_a_reason_the_contract_does_not_have() -> None:
    expected = set(CLARIFY_REASONS) | set(REJECT_REASONS)
    for language, path in CATALOGUES.items():
        assert _reason_keys(path) <= expected, (language, sorted(_reason_keys(path) - expected))
