"""Closed error codes for every public input boundary of ``axeval``.

An :class:`InputError` carries a code from :data:`CODES` and, where known, a 1-based line number.
Its message is built from those two values only, so it never contains request text, header names,
unvalidated identifiers, label values or file paths. Callers that show errors to anyone print
``code`` and ``line``, nothing else.
"""

from __future__ import annotations

CODES = frozenset(
    {
        "assignment_ids_mismatch",
        "duplicate_item_id",
        "empty_corpus",
        "input_unreadable",
        "invalid_argument",
        "invalid_assignment",
        "invalid_item",
        "invalid_json",
        "invalid_label_row",
        "invalid_targets",
        "invalid_tolerance",
        "mixed_fixture_and_real_items",
        "split_empty",
        "unknown_paraphrase_link",
        "unknown_split",
        "usage",
    }
)


# Field names that may appear in an error: the schema's own names, never values.
FIELDS = frozenset(
    {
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
        "paraphrase_of",
        "slices",
        "schema_version",
        "unknown_field",
        "action",
        "plan",
        "reason_class",
        "rater_id",
        "field",
        "label",
    }
)


class InputError(ValueError):
    """Invalid input rejected at a public boundary (fail closed)."""

    def __init__(self, code: str, line: int | None = None, field: str | None = None) -> None:
        if code not in CODES or (field is not None and field not in FIELDS):
            raise ValueError("unknown error code or field")
        self.code = code
        self.line = line
        self.field = field
        parts = [code]
        if field is not None:
            parts.append(f"field {field}")
        if line is not None:
            parts.append(f"line {line}")
        super().__init__(", ".join(parts))

    def as_dict(self) -> dict[str, object]:
        out: dict[str, object] = {"code": self.code, "line": self.line}
        if self.field is not None:
            out["field"] = self.field
        return out
