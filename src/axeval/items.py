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
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import ITEM_SCHEMA_VERSION

LANGUAGES = ("tr", "en", "mixed")
ITEM_TYPES = ("SU", "PX", "AM", "UN", "AD", "FU", "CX", "RF")
ACTIONS = ("PLAN", "CLARIFY", "REJECT")

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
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


class ItemError(ValueError):
    """A record that does not satisfy the draft item schema."""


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


def _check_id(value: Any, field: str, where: str) -> str:
    if not isinstance(value, str) or not _ID.match(value):
        raise ItemError(f"{where}: {field} must be an identifier string (got {value!r})")
    return value


def _outcome(raw: Any, where: str) -> Outcome:
    if not isinstance(raw, Mapping):
        raise ItemError(f"{where}: each acceptable outcome must be an object")
    action = raw.get("action")
    if action not in ACTIONS:
        raise ItemError(f"{where}: action must be one of {ACTIONS} (got {action!r})")
    extra = set(raw) - {"action", "plan", "reason_class"}
    if extra:
        raise ItemError(f"{where}: unknown outcome fields {sorted(extra)}")
    if action == "PLAN":
        plan = raw.get("plan")
        if not isinstance(plan, Mapping) or not plan:
            raise ItemError(f"{where}: a PLAN outcome needs a non-empty 'plan' object")
        if "reason_class" in raw:
            raise ItemError(f"{where}: a PLAN outcome has no reason_class")
        return Outcome("PLAN", plan=dict(plan))
    reason = raw.get("reason_class")
    if "plan" in raw:
        raise ItemError(f"{where}: a {action} outcome has no plan")
    _check_id(reason, "reason_class", where)
    return Outcome(action, reason_class=reason)


def parse_item(raw: Any, *, where: str = "item") -> Item:
    """Validate one decoded JSON object and return an :class:`Item`."""
    if not isinstance(raw, Mapping):
        raise ItemError(f"{where}: record must be a JSON object")
    missing = [f for f in _REQUIRED if f not in raw]
    if missing:
        raise ItemError(f"{where}: missing fields {missing}")
    extra = set(raw) - set(_REQUIRED) - set(_OPTIONAL)
    if extra:
        raise ItemError(f"{where}: unknown fields {sorted(extra)}")
    version = raw.get("schema_version", ITEM_SCHEMA_VERSION)
    if version != ITEM_SCHEMA_VERSION:
        raise ItemError(f"{where}: schema_version {version!r} is not {ITEM_SCHEMA_VERSION!r}")
    item_id = _check_id(raw["item_id"], "item_id", where)
    where = f"{where} ({item_id})"
    if not isinstance(raw["fictional_fixture"], bool):
        raise ItemError(f"{where}: fictional_fixture must be true or false")
    request = raw["request"]
    if not isinstance(request, str) or not request.strip():
        raise ItemError(f"{where}: request must be a non-empty string")
    if raw["language"] not in LANGUAGES:
        raise ItemError(f"{where}: language must be one of {LANGUAGES}")
    if raw["item_type"] not in ITEM_TYPES:
        raise ItemError(f"{where}: item_type must be one of {ITEM_TYPES}")
    headers = raw["headers"]
    if (
        not isinstance(headers, list)
        or not headers
        or not all(isinstance(h, str) and h.strip() for h in headers)
    ):
        raise ItemError(f"{where}: headers must be a non-empty list of non-empty strings")
    acceptable_raw = raw["acceptable"]
    if not isinstance(acceptable_raw, list) or not acceptable_raw:
        raise ItemError(f"{where}: acceptable must be a non-empty list (gold is a set)")
    acceptable = tuple(_outcome(o, where) for o in acceptable_raw)
    actions = {o.action for o in acceptable}
    item_type = raw["item_type"]
    # Minimal consistency with the item-type table of the protocol (section 2.3).
    if item_type in ("SU", "PX") and "PLAN" not in actions:
        raise ItemError(f"{where}: an {item_type} item needs at least one acceptable PLAN")
    if item_type == "AM" and "CLARIFY" not in actions:
        raise ItemError(f"{where}: an AM item needs CLARIFY among its acceptable outcomes")
    if item_type == "UN" and "REJECT" not in actions:
        raise ItemError(f"{where}: a UN item needs REJECT among its acceptable outcomes")
    paraphrase_of = raw.get("paraphrase_of")
    if paraphrase_of is not None:
        _check_id(paraphrase_of, "paraphrase_of", where)
        if paraphrase_of == item_id:
            raise ItemError(f"{where}: paraphrase_of must name another item")
    slices = raw.get("slices")
    if slices is not None and (
        not isinstance(slices, Mapping)
        or not all(isinstance(k, str) and isinstance(v, str) for k, v in slices.items())
    ):
        raise ItemError(f"{where}: slices must map strings to strings")
    return Item(
        item_id=item_id,
        fictional_fixture=raw["fictional_fixture"],
        request=request,
        language=raw["language"],
        item_type=item_type,
        schema_family=_check_id(raw["schema_family"], "schema_family", where),
        headers=tuple(headers),
        author_id=_check_id(raw["author_id"], "author_id", where),
        lineage_id=_check_id(raw["lineage_id"], "lineage_id", where),
        acceptable=acceptable,
        paraphrase_of=paraphrase_of,
        slices=dict(slices) if slices is not None else None,
    )


def check_collection(items: Iterable[Item]) -> list[Item]:
    """Collection-level checks: unique ids, resolvable links, no fixture/real mixing."""
    out = list(items)
    seen: set[str] = set()
    for item in out:
        if item.item_id in seen:
            raise ItemError(f"duplicate item_id {item.item_id!r}")
        seen.add(item.item_id)
    for item in out:
        if item.paraphrase_of is not None and item.paraphrase_of not in seen:
            raise ItemError(
                f"{item.item_id}: paraphrase_of names unknown item {item.paraphrase_of!r}"
            )
    kinds = {item.fictional_fixture for item in out}
    if len(kinds) > 1:
        raise ItemError("a collection must not mix fictional fixtures with real items")
    return out


def load_jsonl(path: str | Path) -> list[Item]:
    """Load and validate a JSON Lines file of item records (UTF-8, one object per line)."""
    items = []
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ItemError(f"line {number}: invalid JSON ({exc.msg})") from None
            items.append(parse_item(raw, where=f"line {number}"))
    return check_collection(items)
