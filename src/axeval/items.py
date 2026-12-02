"""Item records of the independent evaluation (draft schema ``axeval.item/0.1-draft``).

One record per authored request. The fields follow ``DATA_EVAL_PROTOCOL_DRAFT.md`` sections 2.3
and 2.4 and the annotation guide in ``docs/evaluation/``. The schema is a draft: the owner and the
technical lead may change it before any collection. Validation here is structural; it does not
judge whether an acceptable-outcome set is *correct*, which is the annotators' and the
adjudicator's job.

Grouping keys used by the split tooling:

* ``author_id``: a pseudonymous author code (never a name or contact detail);
* ``schema_family``: the table layout family the request was written against;
* ``lineage_id``: the paraphrase lineage; every paraphrase of one request idea shares it;
* ``paraphrase_of``: an optional explicit link to another item, merged like a shared lineage.

``fictional_fixture`` must be ``true`` for invented test fixtures and ``false`` for real items.
A file that mixes the two is refused, so fixture text cannot drift into a corpus unnoticed.

Every rejection raises :class:`ItemError` with a closed code, the line and the schema field name;
the message never contains a value from the record (``axeval.errors``).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import ITEM_SCHEMA_VERSION
from .errors import InputError
from .jsonio import is_identifier, read_lines

LANGUAGES = ("tr", "en", "mixed")
ITEM_TYPES = ("SU", "PX", "AM", "UN", "AD", "FU", "CX", "RF")
ACTIONS = ("PLAN", "CLARIFY", "REJECT")

_REQUIRED = (
    "item_id",
    "fictional_fixture",
    "request",
    "language",
    "item_type",
    "schema_family",
    "headers",
    "author_id",
    "lineage_id",
    "acceptable",
)
_OPTIONAL = ("paraphrase_of", "slices", "schema_version")


class ItemError(InputError):
    """A record that does not satisfy the draft item schema (code ``invalid_item`` and others)."""

    def __init__(
        self, code: str = "invalid_item", line: int | None = None, field: str | None = None
    ):
        super().__init__(code, line, field)


@dataclass(frozen=True, slots=True)
class Outcome:
    """One acceptable outcome: a typed plan, or a clarify/reject with a reason class."""

    action: str
    plan: Mapping[str, Any] | None = None
    reason_class: str | None = None


@dataclass(frozen=True, slots=True)
class Item:
    item_id: str
    fictional_fixture: bool
    request: str
    language: str
    item_type: str
    schema_family: str
    headers: tuple[str, ...]
    author_id: str
    lineage_id: str
    acceptable: tuple[Outcome, ...]
    paraphrase_of: str | None = None
    slices: Mapping[str, str] | None = None


def _check_id(value: Any, field: str, line: int | None) -> str:
    if not is_identifier(value):
        raise ItemError("invalid_item", line, field)
    return value


def _outcome(raw: Any, line: int | None) -> Outcome:
    if not isinstance(raw, Mapping) or set(raw) - {"action", "plan", "reason_class"}:
        raise ItemError("invalid_item", line, "acceptable")
    action = raw.get("action")
    if action not in ACTIONS:
        raise ItemError("invalid_item", line, "action")
    if action == "PLAN":
        plan = raw.get("plan")
        if not isinstance(plan, Mapping) or not plan or "reason_class" in raw:
            raise ItemError("invalid_item", line, "plan")
        return Outcome("PLAN", plan=dict(plan))
    if "plan" in raw:
        raise ItemError("invalid_item", line, "plan")
    return Outcome(action, reason_class=_check_id(raw.get("reason_class"), "reason_class", line))


def parse_item(raw: Any, *, line: int | None = None) -> Item:
    """Validate one decoded JSON object and return an :class:`Item`."""
    if not isinstance(raw, Mapping):
        raise ItemError("invalid_item", line)
    for field in _REQUIRED:
        if field not in raw:
            raise ItemError("invalid_item", line, field)
    if set(raw) - set(_REQUIRED) - set(_OPTIONAL):
        raise ItemError("invalid_item", line, "unknown_field")
    if raw.get("schema_version", ITEM_SCHEMA_VERSION) != ITEM_SCHEMA_VERSION:
        raise ItemError("invalid_item", line, "schema_version")
    item_id = _check_id(raw["item_id"], "item_id", line)
    if not isinstance(raw["fictional_fixture"], bool):
        raise ItemError("invalid_item", line, "fictional_fixture")
    request = raw["request"]
    if not isinstance(request, str) or not request.strip():
        raise ItemError("invalid_item", line, "request")
    if raw["language"] not in LANGUAGES:
        raise ItemError("invalid_item", line, "language")
    item_type = raw["item_type"]
    if item_type not in ITEM_TYPES:
        raise ItemError("invalid_item", line, "item_type")
    headers = raw["headers"]
    if (
        not isinstance(headers, list)
        or not headers
        or not all(isinstance(h, str) and h.strip() for h in headers)
    ):
        raise ItemError("invalid_item", line, "headers")
    acceptable_raw = raw["acceptable"]
    if not isinstance(acceptable_raw, list) or not acceptable_raw:
        raise ItemError("invalid_item", line, "acceptable")
    acceptable = tuple(_outcome(o, line) for o in acceptable_raw)
    actions = {o.action for o in acceptable}
    # Minimal consistency with the item-type table of the protocol (section 2.3).
    if (
        (item_type in ("SU", "PX") and "PLAN" not in actions)
        or (item_type == "AM" and "CLARIFY" not in actions)
        or (item_type == "UN" and "REJECT" not in actions)
    ):
        raise ItemError("invalid_item", line, "acceptable")
    paraphrase_of = raw.get("paraphrase_of")
    if paraphrase_of is not None:
        _check_id(paraphrase_of, "paraphrase_of", line)
        if paraphrase_of == item_id:
            raise ItemError("invalid_item", line, "paraphrase_of")
    slices = raw.get("slices")
    if slices is not None and (
        not isinstance(slices, Mapping)
        or not all(is_identifier(k) and is_identifier(v) for k, v in slices.items())
    ):
        raise ItemError("invalid_item", line, "slices")
    return Item(
        item_id=item_id,
        fictional_fixture=raw["fictional_fixture"],
        request=request,
        language=raw["language"],
        item_type=item_type,
        schema_family=_check_id(raw["schema_family"], "schema_family", line),
        headers=tuple(headers),
        author_id=_check_id(raw["author_id"], "author_id", line),
        lineage_id=_check_id(raw["lineage_id"], "lineage_id", line),
        acceptable=acceptable,
        paraphrase_of=paraphrase_of,
        slices=dict(slices) if slices is not None else None,
    )


def check_collection(items: Iterable[Item]) -> list[Item]:
    """Collection-level checks: non-empty, unique ids, resolvable links, no fixture/real mixing."""
    out = list(items)
    if not out:
        raise InputError("empty_corpus")
    seen: set[str] = set()
    for item in out:
        if item.item_id in seen:
            raise InputError("duplicate_item_id")
        seen.add(item.item_id)
    for item in out:
        if item.paraphrase_of is not None and item.paraphrase_of not in seen:
            raise InputError("unknown_paraphrase_link")
    if len({item.fictional_fixture for item in out}) > 1:
        raise InputError("mixed_fixture_and_real_items")
    return out


def load_jsonl(path: str | Path) -> list[Item]:
    """Load and validate a JSON Lines file of item records (strict JSON, UTF-8)."""
    return check_collection(parse_item(raw, line=number) for number, raw in read_lines(path))
