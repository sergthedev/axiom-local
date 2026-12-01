"""Schema-conditioned output constraint for ``axiom.candidate/1`` (INT-001B T3; offline only).

A pure, bounded, deterministic automaton over the **canonical subset** of ``axiom.candidate/1``,
conditioned on one schema projection (:class:`~axiom_router.schema.SchemaView`), the trusted
:class:`~axiom.limits.Limits` and the objective facts of one T2 reading
(:class:`~axiom_router.understand.Reading`), plus a token-mask interface over a caller-supplied
vocabulary. Design basis: ADR 0018 decision items 1 to 3; Issue #33. Nothing here loads a model, a
tokenizer, weights or a pack, generates text or is wired into any worker, route or prompt.

Canonical subset
    Exactly the strings :func:`~axiom_router.contract.candidate_to_json` produces: compact JSON
    with no whitespace, keys in the contract's field order (``version``, ``action``, then the
    operation or reason, then the slots), unset CLARIFY hints omitted, no escape sequences. Every
    character of every accepted string is ASCII, so the byte-level and the character-level automata
    coincide and any byte at or above ``0x80`` (any UTF-8 lead or continuation byte, valid or
    malformed) is dead.
    Parser-accepted variants outside the canonical subset (whitespace, another key order, an
    explicit ``null`` hint, escaped characters such as ``\\u0063``) are **rejected by design**.

What a string must satisfy to be accepted (the oracle the tests check exhaustively)
    1. it is canonical, it parses with :func:`~axiom_router.contract.parse_candidate` and it passes
       :func:`~axiom_router.semantic.validate_candidate` for the schema and limits;
    2. a ``REJECT`` (any of the contract's reasons) or a ``CLARIFY`` (any reason, an optional
       operation hint, optional existing column ids) needs nothing else: **abstention is always
       available**, whatever the reading says;
    3. a ``PLAN`` additionally needs: the operation feasible in the reading (``feasibility``), no
       refusal cue in the reading, no code of the verifier's ``READING_BLOCKERS`` in the reading's
       ``missing`` (review revision: a reading its own reader blocked admits no plan), no
       ``fail`` from any :func:`~axiom_router.verdict.verify` check,
       and, for Cluster, a ``k`` the reading reports as ``stated`` or ``absent`` and, for Relate, a
       method the reading reports as ``stated`` or ``absent`` (an unclear parameter is never
       resolved by the constraint: the plan is removed and only abstention remains).

    Concretely, rule 3 enforces only facts T2 establishes objectively: a stated ``k`` and a stated
    method are fixed; the operation is limited to the request's effective strong cues; every
    decided column must be used, and only decided columns may be used when every mention is
    decided; under an all-columns cue with no mention, Inspect must name every column. Suggestions
    (``suffix``, ``fuzzy1``, ``partial``, ``alias_suggested``) never constrain anything.

Guarantees and their limits
    The constraint guarantees structural validity, schema and limit feasibility and agreement with
    the represented facts. It does **not** guarantee semantic correctness or intent: an accepted
    plan can still be the wrong analysis, a ``consistent`` verdict is not authorization, and the
    validator, the verifier, the Guard and the confirmation flow stay in force unchanged. The Core's
    workload cap depends on the row count and is checked only at binding.

Bounds
    The state is a tuple of at most one thread per branch (at most nine branches), each holding an
    item index, at most three digits and one integer bit set of used column ids; no list of columns
    is ever enumerated. A step costs at most one scan of the schema (64 columns at most).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from axiom.limits import DEFAULT_LIMITS, Limits

from .contract import (
    CANDIDATE_VERSION,
    CLARIFY_REASONS,
    OPERATIONS,
    REJECT_REASONS,
    ClarifyCandidate,
    ClusterCandidate,
    CompareCandidate,
    InspectCandidate,
    RejectCandidate,
    RelateCandidate,
)
from .schema import MAX_PROMPT_COLUMNS, SchemaView
from .understand import Reading
from .verdict import READING_BLOCKERS

GRAMMAR_VERSION = "axiom.candidate-grammar/0.1"

ERROR_CODES: tuple[str, ...] = (
    "not_a_schema_view",
    "schema_too_wide",
    "invalid_schema",
    "invalid_reading",
    "schema_mismatch",
    "invalid_limits",
    "not_text",
    "not_bytes",
    "invalid_state",
    "invalid_vocabulary",
    "vocabulary_incomplete",
    "token_not_allowed",
    "unknown_token",
    "finished",
)

# Closed reasons a PLAN operation is absent from the grammar, in the order they are tested.
EXCLUSION_REASONS: tuple[str, ...] = (
    "refusal_cue",
    "reading_blocked",
    "infeasible",
    "operation_cue",
    "k_unclear",
    "method_unclear",
    "no_feasible_slots",
)

MAX_VOCAB_TOKENS = 262_144  # bound on a caller-supplied (mock) vocabulary
MAX_TOKEN_BYTES = 256

_ID_PATTERN = re.compile(r"c[1-9][0-9]{0,2}")
_DIGITS = "0123456789"


class ConstraintError(Exception):
    """Invalid input or a disallowed step. ``code`` is one of :data:`ERROR_CODES`."""

    def __init__(self, code: str, message: str) -> None:
        assert code in ERROR_CODES
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


# =========================================================================== contract-derived


def _bound(model: type, field: str, attr: str) -> int:
    """Read one numeric bound (``ge``, ``le``, ``max_length``) from a contract field's metadata."""
    for meta in model.model_fields[field].metadata:
        value = getattr(meta, attr, None)
        if isinstance(value, int):
            return value
    raise AssertionError(f"{model.__name__}.{field} has no {attr}")  # pragma: no cover


# Structural caps read from the contract models, so the grammar cannot drift from them.
INSPECT_MAX_COLUMNS = _bound(InspectCandidate, "columns", "max_length")  # 256
CLUSTER_MAX_FEATURES = _bound(ClusterCandidate, "features", "max_length")  # 64
CLUSTER_K_MIN = _bound(ClusterCandidate, "k", "ge")  # 2
CLUSTER_K_MAX = _bound(ClusterCandidate, "k", "le")  # 999
CLARIFY_MAX_COLUMNS = _bound(ClarifyCandidate, "columns", "max_length")  # 8
METHODS: tuple[str, ...] = RelateCandidate.model_fields["method"].annotation.__args__  # type: ignore[union-attr]

# Canonical key order: the order of the model fields (what candidate_to_json writes).
KEY_ORDER: dict[str, tuple[str, ...]] = {
    "inspect": tuple(InspectCandidate.model_fields),
    "relate": tuple(RelateCandidate.model_fields),
    "compare": tuple(CompareCandidate.model_fields),
    "cluster": tuple(ClusterCandidate.model_fields),
    "CLARIFY": tuple(ClarifyCandidate.model_fields),
    "REJECT": tuple(RejectCandidate.model_fields),
}


def _q(text: str) -> str:
    return '"' + text + '"'


# =========================================================================== items and branches
# An item is self-delimiting: it completes exactly on its last character, so each branch is
# deterministic and the automaton never needs an epsilon move.
#   ("L", text)        a literal
#   ("C", strings)     one of a prefix-free set of strings (each one quoted)
#   ("I", position)    one column id, quoted, for position 0 or 1 of a fixed-arity slot pair
#   ("S",)             a JSON array of distinct quoted column ids (the branch's list spec)
#   ("K",)             a canonical decimal integer in the branch's k range, then "}"


@dataclass(frozen=True, slots=True)
class _ListSpec:
    allowed: int  # bit set of ids that may appear
    required: int  # bit set of ids that must appear
    max_len: int


@dataclass(frozen=True, slots=True)
class _PairSpec:
    first: int  # bit set allowed at position 0
    second: int  # bit set allowed at position 1
    required: int


@dataclass(frozen=True, slots=True)
class _Branch:
    name: str
    items: tuple[tuple[Any, ...], ...]
    spec: _ListSpec | _PairSpec | None = None
    k_range: tuple[int, int] | None = None


@dataclass(frozen=True, slots=True)
class ConstraintState:
    """Opaque automaton state: one ``(branch, item, sub, used)`` thread per live branch."""

    threads: tuple[tuple[int, int, Any, int], ...]


def _popcount(value: int) -> int:
    return bin(value).count("1")


# =========================================================================== the grammar


class CandidateGrammar:
    """The canonical ``axiom.candidate/1`` language for one schema, reading and limits.

    Build it with :func:`build_grammar`. Immutable; every method is pure.
    """

    def __init__(
        self,
        ids: tuple[str, ...],
        branches: tuple[_Branch, ...],
        facts: dict[str, Any],
    ) -> None:
        self._ids = ids
        self._index = {cid: i for i, cid in enumerate(ids)}
        self._branches = branches
        self._facts = facts
        chars = set(_DIGITS) | set('"c[],}')
        for branch in branches:
            for item in branch.items:
                if item[0] == "L":
                    chars.update(item[1])
                elif item[0] == "C":
                    for s in item[1]:
                        chars.update(s)
        assert all(ord(ch) < 0x80 for ch in chars)
        self.alphabet: tuple[str, ...] = tuple(sorted(chars))
        self.start = ConstraintState(
            tuple((b, 0, self._initial(branch.items[0]), 0) for b, branch in enumerate(branches))
        )

    # ------------------------------------------------------------------ public surface

    @property
    def facts(self) -> dict[str, Any]:
        """What the grammar was conditioned on (closed identifiers and column ids only)."""
        return _copy(self._facts)

    @property
    def branch_names(self) -> tuple[str, ...]:
        return tuple(b.name for b in self._branches)

    @property
    def plan_operations(self) -> tuple[str, ...]:
        return tuple(self._facts["plan_operations"])

    def step(self, state: ConstraintState, ch: str) -> ConstraintState | None:
        """The state after one character, or ``None`` if no accepted string has that prefix."""
        if type(state) is not ConstraintState:
            raise ConstraintError("invalid_state", "not a ConstraintState")
        if not isinstance(ch, str) or len(ch) != 1:
            raise ConstraintError("not_text", "step takes exactly one character")
        if ord(ch) >= 0x80:
            return None
        out = []
        for thread in state.threads:
            nxt = self._step_thread(thread, ch)
            if nxt is not None:
                out.append(nxt)
        return ConstraintState(tuple(out)) if out else None

    def step_byte(self, state: ConstraintState, byte: int) -> ConstraintState | None:
        """Byte-level step. Every accepted string is ASCII, so any byte >= 0x80 is dead."""
        if not isinstance(byte, int) or isinstance(byte, bool) or not 0 <= byte <= 0xFF:
            raise ConstraintError("not_bytes", "a byte is an integer from 0 to 255")
        if byte >= 0x80:
            if type(state) is not ConstraintState:
                raise ConstraintError("invalid_state", "not a ConstraintState")
            return None
        return self.step(state, chr(byte))

    def feed(self, state: ConstraintState | None, text: str) -> ConstraintState | None:
        if not isinstance(text, str):
            raise ConstraintError("not_text", "feed takes text")
        for ch in text:
            if state is None:
                return None
            state = self.step(state, ch)
        return state

    def feed_bytes(self, state: ConstraintState | None, data: bytes) -> ConstraintState | None:
        if not isinstance(data, bytes | bytearray):
            raise ConstraintError("not_bytes", "feed_bytes takes bytes")
        for byte in data:
            if state is None:
                return None
            state = self.step_byte(state, byte)
        return state

    def is_accepting(self, state: ConstraintState | None) -> bool:
        if state is None:
            return False
        if type(state) is not ConstraintState:
            raise ConstraintError("invalid_state", "not a ConstraintState")
        return any(i == len(self._branches[b].items) for b, i, _, _ in state.threads)

    def allowed_chars(self, state: ConstraintState | None) -> tuple[str, ...]:
        """Characters that keep the prefix completable, in code-point order."""
        if state is None:
            return ()
        return tuple(ch for ch in self.alphabet if self.step(state, ch) is not None)

    def accepts(self, text: str) -> bool:
        return self.is_accepting(self.feed(self.start, text))

    def accepts_bytes(self, data: bytes) -> bool:
        return self.is_accepting(self.feed_bytes(self.start, data))

    def is_live_prefix(self, text: str) -> bool:
        return self.feed(self.start, text) is not None

    # ------------------------------------------------------------------ threads

    @staticmethod
    def _initial(item: tuple[Any, ...]) -> Any:
        kind = item[0]
        if kind == "L":
            return 0
        if kind in ("C", "K"):
            return ""
        return (0, "")  # "I" and "S": (phase, digits)

    def _advance(self, b: int, i: int, used: int) -> tuple[int, int, Any, int]:
        items = self._branches[b].items
        if i + 1 == len(items):
            return (b, i + 1, None, used)
        return (b, i + 1, self._initial(items[i + 1]), used)

    def _step_thread(
        self, thread: tuple[int, int, Any, int], ch: str
    ) -> tuple[int, int, Any, int] | None:
        b, i, sub, used = thread
        branch = self._branches[b]
        if i == len(branch.items):
            return None  # complete: nothing may follow the closing brace
        item = branch.items[i]
        kind = item[0]
        if kind == "L":
            text = item[1]
            if text[sub] != ch:
                return None
            if sub + 1 == len(text):
                return self._advance(b, i, used)
            return (b, i, sub + 1, used)
        if kind == "C":
            prefix = sub + ch
            if prefix in item[1]:
                return self._advance(b, i, used)
            if any(s.startswith(prefix) for s in item[1]):
                return (b, i, prefix, used)
            return None
        if kind == "K":
            lo, hi = branch.k_range  # type: ignore[misc]
            if ch == "}":
                if sub and _int_in_range(sub, lo, hi):
                    return self._advance(b, i, used)
                return None
            if ch in _DIGITS and _int_prefix_viable(sub + ch, lo, hi):
                return (b, i, sub + ch, used)
            return None
        if kind == "I":
            return self._step_pair_id(b, i, item[1], sub, used, ch)
        return self._step_list(b, i, sub, used, ch)

    def _addable(self, b: int, position: int | None, used: int, idx: int) -> bool:
        spec = self._branches[b].spec
        bit = 1 << idx
        if used & bit:
            return False
        if isinstance(spec, _ListSpec):
            if not spec.allowed & bit:
                return False
            after = used | bit
            return _popcount(spec.required & ~after) <= spec.max_len - _popcount(after)
        assert isinstance(spec, _PairSpec)
        if position == 0:
            if not spec.first & bit:
                return False
            rest = spec.required & ~bit
            if _popcount(rest) > 1:
                return False
            if rest:
                return bool(spec.second & rest)
            return bool(spec.second & ~bit)
        if not spec.second & bit:
            return False
        return not spec.required & ~(used | bit)

    def _id_step(
        self, b: int, position: int | None, phase: int, digits: str, used: int, ch: str
    ) -> tuple[str, Any] | None:
        """Shared id scanner: returns ("more", (phase, digits)) or ("done", new_used) or None."""
        if phase == 0:
            return ("more", (1, "")) if ch == '"' else None
        if phase == 1:
            return ("more", (2, "")) if ch == "c" else None
        if ch == '"':
            if not digits:
                return None
            idx = self._index.get("c" + digits)
            if idx is not None and self._addable(b, position, used, idx):
                return ("done", used | (1 << idx))
            return None
        if ch not in _DIGITS:
            return None
        prefix = "c" + digits + ch
        for idx, cid in enumerate(self._ids):
            if cid.startswith(prefix) and self._addable(b, position, used, idx):
                return ("more", (2, digits + ch))
        return None

    def _step_pair_id(
        self, b: int, i: int, position: int, sub: tuple[int, str], used: int, ch: str
    ) -> tuple[int, int, Any, int] | None:
        res = self._id_step(b, position, sub[0], sub[1], used, ch)
        if res is None:
            return None
        if res[0] == "done":
            return self._advance(b, i, res[1])
        return (b, i, res[1], used)

    def _step_list(
        self, b: int, i: int, sub: tuple[int, str], used: int, ch: str
    ) -> tuple[int, int, Any, int] | None:
        # phases: 0 expects "[", 1..3 scan an id (as phases 0..2 of _id_step), 4 follows an id
        phase, digits = sub
        spec = self._branches[b].spec
        assert isinstance(spec, _ListSpec)
        if phase == 0:
            return (b, i, (1, ""), used) if ch == "[" else None
        if phase == 4:
            if ch == "]":
                if used and not spec.required & ~used:
                    return self._advance(b, i, used)
                return None
            if ch == "," and any(self._addable(b, None, used, j) for j in range(len(self._ids))):
                return (b, i, (1, ""), used)
            return None
        res = self._id_step(b, None, phase - 1, digits, used, ch)
        if res is None:
            return None
        if res[0] == "done":
            return (b, i, (4, ""), res[1])
        return (b, i, (res[1][0] + 1, res[1][1]), used)


def _copy(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _copy(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_copy(v) for v in value]
    return value


def _int_in_range(digits: str, lo: int, hi: int) -> bool:
    if digits != "0" and digits.startswith("0"):
        return False  # not canonical JSON
    return lo <= int(digits) <= hi


def _int_prefix_viable(prefix: str, lo: int, hi: int) -> bool:
    """Is ``prefix`` the start of the canonical decimal form of some integer in [lo, hi]?"""
    if prefix.startswith("0"):
        return prefix == "0" and lo <= 0 <= hi
    if hi < 0 or lo > hi:
        return False
    p = int(prefix)
    for width in range(len(prefix), len(str(hi)) + 1):
        scale = 10 ** (width - len(prefix))
        if max(lo, p * scale) <= min(hi, (p + 1) * scale - 1):
            return True
    return False


# =========================================================================== building


def _check_view(view: Any) -> tuple[str, ...]:
    if type(view) is not SchemaView:
        raise ConstraintError("not_a_schema_view", "schema must be a SchemaView projection")
    if len(view.columns) > MAX_PROMPT_COLUMNS:
        raise ConstraintError("schema_too_wide", "schema exceeds the router column budget")
    ids = tuple(c.id for c in view.columns)
    if len(set(ids)) != len(ids) or not all(_ID_PATTERN.fullmatch(i) for i in ids):
        raise ConstraintError("invalid_schema", "column ids must be distinct c1..c999 ids")
    if any(c.kind not in ("numeric", "text") for c in view.columns):
        raise ConstraintError("invalid_schema", "column kind must be numeric or text")
    return ids


def _check_limits(limits: Any) -> None:
    if type(limits) is not Limits:
        raise ConstraintError("invalid_limits", "limits must be a Limits object")
    for name in ("max_columns", "max_k", "max_cluster_features"):
        value = getattr(limits, name)
        if not isinstance(value, int) or isinstance(value, bool):
            raise ConstraintError("invalid_limits", f"{name} must be an integer")


def build_grammar(
    view: SchemaView, reading: Reading, *, limits: Limits = DEFAULT_LIMITS
) -> CandidateGrammar:
    """Build the constraint for ``view`` and the T2 ``reading`` of the request (same ``limits``)."""
    ids = _check_view(view)
    if type(reading) is not Reading:
        raise ConstraintError("invalid_reading", "reading must come from understand()")
    if reading.schema_sha256 != view.schema_sha256:
        raise ConstraintError("schema_mismatch", "reading and schema projection differ")
    _check_limits(limits)

    index = {cid: i for i, cid in enumerate(ids)}
    every = (1 << len(ids)) - 1

    def mask(cols: Any) -> int:
        out = 0
        for cid in cols:
            out |= 1 << index[cid]
        return out

    collided = mask(cid for group in view.collisions for cid in group if cid in index)
    eligible = every & ~collided
    numeric = mask(c.id for c in view.columns if c.kind == "numeric") & eligible
    text = mask(c.id for c in view.columns if c.kind == "text") & eligible

    # ---- objective facts from the reading (exactly what the verifier treats as established)
    decided = reading.decided_columns()
    required = mask(decided)
    unresolved = any(m.status != "decided" for m in reading.mentions)
    only_named = bool(decided) and not unresolved
    all_cue = any(
        c.kind == "all_columns" and not c.negated and not c.inside_mention for c in reading.cues
    )
    all_columns = all_cue and not decided and not unresolved
    strong = sorted(
        {
            c.value
            for c in reading.operation_cues
            if c.strength == "strong" and not c.negated and not c.inside_mention
        }
    )
    refusal = bool(reading.refusal_cues)
    # Review revision (PR #39): a reading its own reader blocked admits no plan (the reviewed
    # verifier's closed set, not a copy of it); ordinary missing or unresolved facts do not block.
    blockers = [code for code in reading.missing if code in READING_BLOCKERS]

    def restrict(allowed: int) -> int:
        return allowed & required if only_named else allowed

    k_hi = min(CLUSTER_K_MAX, limits.max_k)
    if reading.k.status == "stated":
        k_value = reading.k.value
        k_range = (k_value, k_value) if CLUSTER_K_MIN <= k_value <= k_hi else (1, 0)
    else:
        k_value = None
        k_range = (CLUSTER_K_MIN, k_hi)
    method_set = (reading.method.value,) if reading.method.status == "stated" else tuple(METHODS)

    specs: dict[str, _ListSpec | _PairSpec] = {
        "inspect": _ListSpec(
            restrict(eligible),
            every if all_columns else required,
            min(INSPECT_MAX_COLUMNS, limits.max_columns),
        ),
        "relate": _PairSpec(restrict(numeric), restrict(numeric), required),
        "compare": _PairSpec(restrict(text), restrict(numeric), required),
        "cluster": _ListSpec(
            restrict(numeric), required, min(CLUSTER_MAX_FEATURES, limits.max_cluster_features)
        ),
    }

    excluded: dict[str, str] = {}
    live_ops: list[str] = []
    for op in OPERATIONS:
        if refusal:
            excluded[op] = "refusal_cue"
        elif blockers:
            excluded[op] = "reading_blocked"
        elif not reading.feasibility.get(op, False):
            excluded[op] = "infeasible"
        elif strong and op not in strong:
            excluded[op] = "operation_cue"
        elif op == "cluster" and reading.k.status not in ("stated", "absent"):
            excluded[op] = "k_unclear"
        elif op == "relate" and reading.method.status not in ("stated", "absent"):
            excluded[op] = "method_unclear"
        elif not _spec_live(specs[op], len(ids)) or (op == "cluster" and k_range[0] > k_range[1]):
            excluded[op] = "no_feasible_slots"
        else:
            live_ops.append(op)

    head = '{"version":' + _q(CANDIDATE_VERSION) + ',"action":'
    branches: list[_Branch] = []
    for op in live_ops:
        keys = KEY_ORDER[op]
        assert keys[:3] == ("version", "action", "operation")
        opener = ("L", head + _q("PLAN") + ',"operation":' + _q(op) + ",")
        if op in ("inspect", "cluster"):
            slot = keys[3]
            items: list[tuple[Any, ...]] = [opener, ("L", _q(slot) + ":"), ("S",)]
            if op == "cluster":
                assert keys[3:] == ("features", "k")
                items += [("L", ',"k":'), ("K",)]
            else:
                assert keys[3:] == ("columns",)
                items.append(("L", "}"))
            branches.append(
                _Branch(f"PLAN/{op}", tuple(items), specs[op], k_range if op == "cluster" else None)
            )
        else:
            first, second = keys[3], keys[4]
            items = [opener, ("L", _q(first) + ":"), ("I", 0), ("L", "," + _q(second) + ":")]
            items.append(("I", 1))
            if op == "relate":
                assert keys[3:] == ("x", "y", "method")
                items += [("L", ',"method":'), ("C", tuple(_q(m) for m in method_set)), ("L", "}")]
            else:
                assert keys[3:] == ("group_by", "measure")
                items.append(("L", "}"))
            branches.append(_Branch(f"PLAN/{op}", tuple(items), specs[op]))

    # Abstention: always present, never conditioned on the reading.
    assert KEY_ORDER["CLARIFY"] == ("version", "action", "reason", "operation", "columns")
    assert KEY_ORDER["REJECT"] == ("version", "action", "reason")
    reasons = ("C", tuple(_q(r) for r in CLARIFY_REASONS))
    clar = ("L", head + _q("CLARIFY") + ',"reason":')
    hint = [("L", ',"operation":'), ("C", tuple(_q(o) for o in OPERATIONS))]
    cols = [("L", ',"columns":'), ("S",)]
    hint_spec = _ListSpec(every, 0, CLARIFY_MAX_COLUMNS)
    branches.append(_Branch("CLARIFY", (clar, reasons, ("L", "}"))))
    branches.append(_Branch("CLARIFY+operation", (clar, reasons, *hint, ("L", "}"))))
    if ids:
        branches.append(_Branch("CLARIFY+columns", (clar, reasons, *cols, ("L", "}")), hint_spec))
        branches.append(
            _Branch(
                "CLARIFY+operation+columns", (clar, reasons, *hint, *cols, ("L", "}")), hint_spec
            )
        )
    branches.append(
        _Branch(
            "REJECT",
            (
                ("L", head + _q("REJECT") + ',"reason":'),
                ("C", tuple(_q(r) for r in REJECT_REASONS)),
                ("L", "}"),
            ),
        )
    )

    facts: dict[str, Any] = {
        "version": GRAMMAR_VERSION,
        "candidate_version": CANDIDATE_VERSION,
        "schema_sha256": view.schema_sha256,
        "request_sha256": reading.text_sha256,
        "plan_operations": list(live_ops),
        "excluded_operations": dict(excluded),
        "operation_cues": list(strong),
        "refusal_cue": refusal,
        "reading_blockers": list(blockers),
        "k": {
            "status": reading.k.status,
            "enforced": k_value,
            "range": [k_range[0], k_range[1]] if k_range[0] <= k_range[1] else None,
        },
        "method": {
            "status": reading.method.status,
            "enforced": reading.method.value if reading.method.status == "stated" else None,
        },
        "required_columns": list(decided),
        "only_named_columns": only_named,
        "all_columns": all_columns,
        "collided_columns": [cid for cid in ids if collided & (1 << index[cid])],
        "abstention": {"clarify": list(CLARIFY_REASONS), "reject": list(REJECT_REASONS)},
    }
    return CandidateGrammar(ids, tuple(branches), facts)


def _spec_live(spec: _ListSpec | _PairSpec, n: int) -> bool:
    if isinstance(spec, _ListSpec):
        if spec.required & ~spec.allowed or spec.max_len < 1:
            return False
        return _popcount(spec.required) <= spec.max_len and spec.allowed != 0
    for a in range(n):
        bit = 1 << a
        if not spec.first & bit:
            continue
        rest = spec.required & ~bit
        if _popcount(rest) > 1:
            continue
        if (rest and spec.second & rest) or (not rest and spec.second & ~bit):
            return True
    return False


# =========================================================================== token mask


@dataclass(frozen=True, slots=True)
class TokenVocabulary:
    """A caller-supplied token vocabulary: ``token id -> bytes`` and one end-of-sequence id.

    Only invented (mock) vocabularies are used in this ticket; nothing here reads a tokenizer file.
    """

    tokens: tuple[tuple[int, bytes], ...]
    eos_id: int


def token_vocabulary(tokens: Mapping[int, bytes], eos_id: int) -> TokenVocabulary:
    if not isinstance(tokens, Mapping) or len(tokens) > MAX_VOCAB_TOKENS:
        raise ConstraintError("invalid_vocabulary", "tokens must be a bounded mapping")
    if not isinstance(eos_id, int) or isinstance(eos_id, bool) or eos_id < 0:
        raise ConstraintError("invalid_vocabulary", "eos id must be a non-negative integer")
    out = []
    for tid, data in tokens.items():
        if not isinstance(tid, int) or isinstance(tid, bool) or tid < 0 or tid == eos_id:
            raise ConstraintError("invalid_vocabulary", "token ids are distinct integers >= 0")
        if not isinstance(data, bytes) or not 1 <= len(data) <= MAX_TOKEN_BYTES:
            raise ConstraintError("invalid_vocabulary", "each token is 1 to 256 bytes")
        out.append((tid, data))
    return TokenVocabulary(tuple(sorted(out)), eos_id)


@dataclass(frozen=True, slots=True)
class MaskState:
    """Decoding state: the grammar state, or finished after the end-of-sequence token."""

    state: ConstraintState | None
    finished: bool = False


class TokenMask:
    """Token-level mask over a :class:`TokenVocabulary` for one :class:`CandidateGrammar`.

    A token is allowed when every one of its bytes keeps the prefix completable; the end-of-sequence
    token is allowed exactly when the prefix is a complete accepted candidate. The vocabulary must
    contain every character of the grammar's alphabet as a single-byte token, so that every live
    character prefix can be continued and finished with tokens (no token-level dead end).
    """

    def __init__(self, grammar: CandidateGrammar, vocabulary: TokenVocabulary) -> None:
        if type(grammar) is not CandidateGrammar:
            raise ConstraintError("invalid_state", "grammar must be a CandidateGrammar")
        if type(vocabulary) is not TokenVocabulary:
            raise ConstraintError("invalid_vocabulary", "vocabulary must be a TokenVocabulary")
        singles = {data for _, data in vocabulary.tokens if len(data) == 1}
        missing = [ch for ch in grammar.alphabet if ch.encode("ascii") not in singles]
        if missing:
            raise ConstraintError(
                "vocabulary_incomplete", f"{len(missing)} grammar characters have no 1-byte token"
            )
        self.grammar = grammar
        self.vocabulary = vocabulary
        self._bytes = dict(vocabulary.tokens)
        # Byte trie: node -> (children, token ids ending here). Size is linear in the vocabulary.
        children: list[dict[int, int]] = [{}]
        ends: list[list[int]] = [[]]
        for tid, data in vocabulary.tokens:
            node = 0
            for byte in data:
                nxt = children[node].get(byte)
                if nxt is None:
                    nxt = len(children)
                    children[node][byte] = nxt
                    children.append({})
                    ends.append([])
                node = nxt
            ends[node].append(tid)
        self._children = tuple(tuple(sorted(c.items())) for c in children)
        self._ends = tuple(tuple(e) for e in ends)
        self.trie_edges = len(children) - 1

    def start(self) -> MaskState:
        return MaskState(self.grammar.start)

    def allowed_with_steps(self, state: MaskState) -> tuple[tuple[int, ...], int]:
        """Allowed token ids (sorted) and the number of trie edges evaluated (bounded)."""
        if type(state) is not MaskState:
            raise ConstraintError("invalid_state", "not a MaskState")
        if state.finished or state.state is None:
            return (), 0
        allowed: list[int] = []
        steps = 0
        stack: list[tuple[int, ConstraintState]] = [(0, state.state)]
        while stack:
            node, gstate = stack.pop()
            for byte, child in self._children[node]:
                steps += 1
                nxt = self.grammar.step_byte(gstate, byte)
                if nxt is None:
                    continue
                allowed.extend(self._ends[child])
                stack.append((child, nxt))
        if self.grammar.is_accepting(state.state):
            allowed.append(self.vocabulary.eos_id)
        return tuple(sorted(allowed)), steps

    def allowed(self, state: MaskState) -> tuple[int, ...]:
        return self.allowed_with_steps(state)[0]

    def advance(self, state: MaskState, token_id: int) -> MaskState:
        if type(state) is not MaskState:
            raise ConstraintError("invalid_state", "not a MaskState")
        if state.finished:
            raise ConstraintError("finished", "the candidate is already complete")
        if token_id == self.vocabulary.eos_id:
            if not self.grammar.is_accepting(state.state):
                raise ConstraintError("token_not_allowed", "end of sequence before completion")
            return MaskState(state.state, True)
        data = self._bytes.get(token_id)
        if data is None:
            raise ConstraintError("unknown_token", "token id is not in the vocabulary")
        nxt = self.grammar.feed_bytes(state.state, data)
        if nxt is None:
            raise ConstraintError("token_not_allowed", "token leaves the constrained language")
        return MaskState(nxt)
