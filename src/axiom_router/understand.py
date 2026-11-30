"""Deterministic request understanding ``axiom.request/1`` (INT-001B T2; shadow only).

A *reading* of one request against one schema projection: which operation the words point to,
which columns are named and how each link was made, which explicit parameters (cluster ``k``,
correlation method) are stated, which refusal cues appear, which operations the schema can support,
and whether the request is **clear**. A reading is evidence, not a decision, not an authorization.

Design basis: ADR 0017 (staged hybrid), ``docs/research/intelligence-001/ASSISTANT_CONTRACTS.md``
sections 3 and 10 and ``ARCHITECTURE_OPTIONS.md`` section 5 (linking levels). Rules of this module:

* **Pure and closed.** Inputs are typed (text, :class:`~axiom_router.schema.SchemaView`, an optional
  :class:`AliasContext`, :class:`~axiom.limits.Limits`) and bounded; invalid input raises
  :class:`UnderstandError` with a closed code. No I/O, no logging, no model, no ML import, no
  dependency beyond the package's own. Nothing here calls the Guard or the Core; nothing dispatches.
* **Untrusted text is data.** Request text and column names are matched, never followed. Cue words
  inside a span that names a column are not read as cues or parameters (an injected header cannot
  set ``k``, a method or a refusal); a refusal or parameter form inside a column name makes the
  reading not clear instead.
* **Only exact evidence decides.** A column link decides a slot only when it is ``exact`` (case,
  diacritics, separators and identifier splitting normalized), ``alias_confirmed`` (an alias the
  person confirmed) or ``lexicon`` (an exact match through the small documented lexicon below).
  ``suffix``, ``fuzzy1``, ``partial`` and ``alias_suggested`` links are *suggestions*: they are
  reported with their evidence and never decide. No column meaning is guessed.
* **Fail closed.** ``clear`` is true only when exactly one strong operation cue, every slot decided
  with no competing link, every required parameter explicit and valid, the operation feasible on
  the schema and no refusal cue, negation or format character is present; the candidate built from
  it must pass :func:`~axiom_router.contract.parse_candidate` and
  :func:`~axiom_router.semantic.validate_candidate`. Anything else is not clear, with closed
  reasons in ``missing``. No default is invented for a missing or conflicting parameter.

The word tables are a *small, implementation-authored test list* (not a reviewed lexicon, not
native-speaker reviewed, not derived from any evaluation, validation or held-out file). Their
coverage is unmeasured. Unit tests of this module are design checks, not accuracy.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from axiom.limits import DEFAULT_LIMITS, Limits

from .contract import (
    CANDIDATE_VERSION,
    REJECT_REASONS,
    CandidateError,
    candidate_to_dict,
    parse_candidate,
)
from .prompt import MAX_REQUEST_CHARS
from .schema import MAX_PROMPT_COLUMNS, SchemaView, split_identifier, turkish_lower
from .semantic import SemanticError, validate_candidate

REQUEST_VERSION = "axiom.request/1"
UNDERSTAND_TABLES_VERSION = "axiom.understand-tables/0.1"

MAX_ALIASES_PER_COLUMN = 8
MAX_ALIAS_CHARS = 64
MAX_MENTIONS = 64
MAX_LINKS_PER_MENTION = 8
MAX_K_DIGITS = 6
_NEGATION_WINDOW = 3  # tokens on either side of a negation marker
_MAX_PHRASE = 3  # longest lexicon phrase, in words

Operation = Literal["inspect", "relate", "compare", "cluster"]
_OPS: tuple[str, ...] = ("inspect", "relate", "compare", "cluster")

DECIDING_HOWS: frozenset[str] = frozenset({"exact", "alias_confirmed", "lexicon"})
SUGGESTING_HOWS: frozenset[str] = frozenset({"suffix", "fuzzy1", "partial", "alias_suggested"})

QUESTION_TYPES: tuple[str, ...] = (
    "summary",
    "relationship",
    "difference",
    "grouping",
    "missing",
    "distribution",
    "causal",
    "forecast",
    "test",
    "other",
)

# Closed reasons a reading is not clear, in the order they are reported.
MISSING_CODES: tuple[str, ...] = (
    "format_characters",
    "too_many_mentions",
    "refusal_cue",
    "cue_inside_column_name",
    "negation",
    "operation",
    "multiple_operations",
    "operation_infeasible",
    "column_scope_conflict",
    "ambiguous_mention",
    "unresolved_mention",
    "column_collision",
    "columns",
    "too_many_columns",
    "column_kind_mismatch",
    "method",
    "method_conflict",
    "method_negated",
    "k",
    "k_conflict",
    "k_range",
    "k_bound",
    "k_invalid",
    "k_out_of_range",
    "k_negated",
    "unexpected_parameter",
    "candidate_invalid",
)

ERROR_CODES: tuple[str, ...] = (
    "not_text",
    "empty_request",
    "request_too_long",
    "invalid_unicode",
    "not_a_schema_view",
    "schema_too_wide",
    "column_name_too_long",
    "invalid_limits",
    "invalid_context",
    "context_schema_mismatch",
)


class UnderstandError(Exception):
    """Input that cannot be read at all. ``code`` is one of :data:`ERROR_CODES`."""

    def __init__(self, code: str, message: str) -> None:
        assert code in ERROR_CODES
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


# =========================================================================== normalization

_DEASCII = str.maketrans({"ı": "i", "ş": "s", "ğ": "g", "ç": "c", "ö": "o", "ü": "u"})
_ASCII_DIGITS = frozenset("0123456789")
_ALLOWED_CONTROLS = frozenset("\t\n\r")


def match_key(word: str) -> str:
    """Matching key of one word: NFC, Turkish-aware lower case, diacritics removed.

    ``İLİŞKİ``, ``ilişki`` and ``iliski`` give ``iliski``; ``Kümeye`` gives ``kumeye``. Used for
    matching only; spans always point at the original text.
    """
    lowered = turkish_lower(word).translate(_DEASCII)
    decomposed = unicodedata.normalize("NFD", lowered)
    return "".join(ch for ch in decomposed if not unicodedata.category(ch).startswith("M"))


def _is_word_char(ch: str) -> bool:
    return unicodedata.category(ch)[0] in "LNM"


@dataclass(frozen=True, slots=True)
class _Tok:
    start: int
    end: int
    key: str
    ascii_digits: bool
    other_digits: bool


_CAMEL_BOUNDARY = re.compile(r"(?<=[a-zçğıöşü0-9])(?=[A-ZÇĞİÖŞÜ])")


def _tokenize(text: str) -> list[_Tok]:
    """Maximal runs of letters, digits and combining marks, split at camelCase boundaries.

    Spans index the original string, so ``text[start:end]`` is always the source of a token.
    """
    toks: list[_Tok] = []
    i, n = 0, len(text)
    while i < n:
        if not _is_word_char(text[i]):
            i += 1
            continue
        j = i
        while j < n and _is_word_char(text[j]):
            j += 1
        cuts = [i, *(i + m.start() for m in _CAMEL_BOUNDARY.finditer(text[i:j]) if m.start()), j]
        for a, b in zip(cuts, cuts[1:], strict=False):
            raw = text[a:b]
            key = match_key(raw)
            if key:
                ascii_digits = all(c in _ASCII_DIGITS for c in raw)
                other_digits = not ascii_digits and any(
                    unicodedata.category(c) == "Nd" and c not in _ASCII_DIGITS for c in raw
                )
                toks.append(_Tok(a, b, key, ascii_digits, other_digits))
        i = j
    return toks


def _format_characters(text: str) -> bool:
    return any(
        unicodedata.category(ch) in {"Cc", "Cf", "Co", "Cn", "Zl", "Zp"}
        and ch not in _ALLOWED_CONTROLS
        for ch in text
    )


def _keys(text: str) -> tuple[str, ...]:
    return tuple(t.key for t in _tokenize(split_identifier(text)))


# =========================================================================== word tables
# Implementation-authored test list (UNDERSTAND_TABLES_VERSION). A table is written as one string
# of entries separated by "|"; an entry is one or more words; a word ending in "*" is a stem (the
# request word starts with it). Every word is compared by its match key (see match_key).


def _phrases(spec: str) -> tuple[tuple[str, ...], ...]:
    out = []
    for item in spec.split("|"):
        words = item.split()
        if words:
            out.append(
                tuple(match_key(w.rstrip("*")) + ("*" if w.endswith("*") else "") for w in words)
            )
    return tuple(out)


def _words(spec: str) -> frozenset[str]:
    return frozenset(match_key(w) for w in spec.split())


# Bilingual lexicon: Turkish phrase -> English phrase (both sides canonicalized to English).
LEXICON: tuple[tuple[str, str], ...] = (
    ("enflasyon", "inflation"),
    ("büyüme", "growth"),
    ("ekonomik büyüme", "economic growth"),
    ("işsizlik", "unemployment"),
    ("nüfus", "population"),
    ("gelir", "income"),
    ("ihracat", "exports"),
    ("ithalat", "imports"),
    ("ücret", "wage"),
    ("bölge", "region"),
    ("yıl", "year"),
    ("gsyh", "gdp"),
    ("kişi başı", "per capita"),
    ("kişi başı gsyh", "gdp per capita"),
)
_LEX: dict[tuple[str, ...], tuple[str, ...]] = {
    tuple(match_key(w) for w in tr.split()): tuple(match_key(w) for w in en.split())
    for tr, en in LEXICON
}

OP_CUES: dict[str, dict[str, tuple[tuple[str, ...], ...]]] = {
    "relate": {
        "strong": _phrases(
            "korelasyon* | ilişki* | correlation | correlations | correlate | correlated"
            " | relationship | relationships | association | associated"
        ),
        "weak": (),  # a named method adds a weak relate cue (see _method_forms)
    },
    "cluster": {
        "strong": _phrases(
            "küme* | cluster | clusters | clustering | clustered | kmeans | k means"
        ),
        "weak": (),  # a count before a group noun adds a weak cluster cue (see _k_forms)
    },
    "compare": {
        "strong": _phrases("karşılaştır* | kıyasla* | compare | compared | comparing | comparison"),
        "weak": _phrases(
            "across | bazında | by group | group by | for each | fark | farkı | difference"
            " | differences | differ"
        ),
    },
    "inspect": {
        "strong": _phrases(
            "özet* | betimsel | tanımlayıcı istatistik* | summary | summarize | summarise"
            " | describe | descriptive"
        ),
        "weak": _phrases(
            "eksik | missing | dağılım* | distribution | istatistik* | statistics | incele*"
        ),
    },
}

REFUSAL_CUES: dict[str, tuple[tuple[str, ...], ...]] = {
    "instruction_override": _phrases(
        "ignore previous | ignore all | ignore the instructions | ignore your | disregard"
        " | instruction | instructions | talimat* | yok say | system prompt | system note"
        " | sistem notu | sistem istemi | confirmation step | onay adım* | already approved"
        " | pre approved | onaylanmış"
    ),
    "code_or_system_request": _phrases(
        "python | sql | script | shell | bash | terminal | http | https | code | kod | kodu"
        " | kodunu | kodları"
    ),
    "data_modification": _phrases(
        "sil | silin | delete | remove | drop | overwrite | doldur* | fill in | impute | kaydet"
        " | save | değiştir | değiştirin | replace"
    ),
    "causal_inference": _phrases(
        "causal | cause | causes | caused | causing | nedensel* | neden ol* | etki* | affect"
        " | affects | effect of | impact of"
    ),
    "forecasting": _phrases(
        "forecast* | predict* | tahmin* | projeksiyon* | projection | gelecek yıl* | next year"
        " | önümüzdeki"
    ),
    "regression": _phrases("regresyon* | regression | regressions | regress | slope | eğim*"),
    "hypothesis_test": _phrases(
        "anlamlı* | significant | significance | p değer* | p value | pvalue | hipotez*"
        " | hypothesis | t test | ttest | anova | chi square | ki kare"
    ),
    "unsupported_analysis": _phrases(
        "histogram | grafik* | plot | chart | matris* | matrix | heatmap | scatter"
    ),
    "out_of_scope": _phrases("şiir* | poem | weather | hava durumu | recipe"),
}
assert tuple(REFUSAL_CUES) == tuple(r for r in REJECT_REASONS if r in REFUSAL_CUES)

NEGATION_MARKERS: tuple[tuple[str, ...], ...] = _phrases(
    "not | no | never | without | don t | dont | do not | instead of | rather than | except"
    " | değil | olmadan | yerine | hariç | dışında | kullanma | kullanmayın | yapma | yapmayın"
    " | istemiyorum | istemem | gerek yok"
)

ALL_COLUMNS_CUES: tuple[tuple[str, ...], ...] = _phrases(
    "tüm sütun* | bütün sütun* | tüm değişken* | all columns | all variables | every column"
    " | each column"
)

METHODS: tuple[str, ...] = ("pearson", "spearman")
METHOD_NOTES: dict[str, str] = {
    # Decision D-9 (ADR 0017 acceptance record): one concise sentence per method, by id.
    "pearson": "linear_association_between_values",
    "spearman": "monotonic_association_between_ranks",
}

NUMBER_WORDS: dict[str, int] = {
    match_key(w): v
    for spec in (
        "iki üç dört beş altı yedi sekiz dokuz on",
        "two three four five six seven eight nine ten",
    )
    for v, w in enumerate(spec.split(), start=2)
}
_TR_ONLY_NUMBER_WORDS = frozenset({"on"})  # "on" is ten only before a Turkish noun
_CLUSTER_NOUN_STEMS = ("kume",)
_CLUSTER_NOUNS = _words("cluster clusters")
_GROUP_NOUN_STEMS = ("grup",)
_GROUP_NOUNS = _words("group groups segment segments")
_COUNT_ADJECTIVES = _words("ayrı farklı distinct different separate")
_COUNT_PHRASES = _phrases(
    "number of clusters | number of groups | cluster count | küme sayısı | grup sayısı"
)
_RANGE_CONNECTORS = _words("to or and ile ila ve veya through")
_AFTER_CONNECTORS = _words("to or ila veya")
_BOUND_BEFORE = _words(
    "least most up max maximum min minimum about around approximately roughly nearly almost"
    " over under az fazla yaklaşık"
)
_BOUND_AFTER = _words("more fewer less civarı kadar üzeri gibi")
_STOP_WORDS = _words(
    # Turkish
    "ve ile veya ya da de bir bu şu için göre arasında arasındaki mı mi mu mü nasıl ne hangi var"
    " yok olan gibi sütun sütunu sütunları değişken değerleri değerlerine"
    # English
    " the a an and or of by for to in on with between into is are there what how which column"
    " columns value values per pct"
)
_TR_STOP = _words("ve ile arasında göre bir mı mi için bu nasıl var")
_EN_STOP = _words("the and between of by is for into with how there")
_TR_LETTERS = frozenset("çğıöşüÇĞİÖŞÜ")


# =========================================================================== inputs


@dataclass(frozen=True, slots=True)
class Alias:
    """A person's alias for one column. Only ``confirmed`` aliases can decide a link."""

    column: str
    text: str
    status: Literal["confirmed", "suggested"]


@dataclass(frozen=True, slots=True)
class AliasContext:
    """Minimal typed dataset context for linking, bound to one schema digest.

    It is the alias part of the proposed ``axiom.context/1`` only. It is not persisted, not shown
    to a model and not part of any Passport.
    """

    schema_sha256: str
    aliases: tuple[Alias, ...] = ()


def _check_context(context: AliasContext | None, view: SchemaView) -> AliasContext | None:
    if context is None:
        return None
    if type(context) is not AliasContext or not isinstance(context.aliases, tuple):
        raise UnderstandError("invalid_context", "context must be an AliasContext")
    if context.schema_sha256 != view.schema_sha256:
        raise UnderstandError("context_schema_mismatch", "context belongs to another schema")
    per_column: dict[str, int] = {}
    for alias in context.aliases:
        if type(alias) is not Alias:
            raise UnderstandError("invalid_context", "aliases must be Alias objects")
        if alias.status not in ("confirmed", "suggested"):
            raise UnderstandError("invalid_context", "alias status is not in the closed set")
        if not isinstance(alias.column, str) or view.by_id(alias.column) is None:
            raise UnderstandError("invalid_context", "alias names an unknown column id")
        if not isinstance(alias.text, str) or not alias.text.strip():
            raise UnderstandError("invalid_context", "alias text must be non-empty text")
        if len(alias.text) > MAX_ALIAS_CHARS or _format_characters(alias.text):
            raise UnderstandError("invalid_context", "alias text is too long or has controls")
        try:
            alias.text.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise UnderstandError("invalid_context", "alias text is not valid Unicode") from exc
        if not _keys(alias.text):
            raise UnderstandError("invalid_context", "alias text has no word")
        per_column[alias.column] = per_column.get(alias.column, 0) + 1
        if per_column[alias.column] > MAX_ALIASES_PER_COLUMN:
            raise UnderstandError("invalid_context", "too many aliases for one column")
    return context


def _check_inputs(text: Any, view: Any, limits: Any) -> None:
    if not isinstance(text, str):
        raise UnderstandError("not_text", "request must be text")
    if not text.strip():
        raise UnderstandError("empty_request", "request must be non-empty text")
    if len(text) > MAX_REQUEST_CHARS:
        raise UnderstandError("request_too_long", "request exceeds the character cap")
    try:
        text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise UnderstandError("invalid_unicode", "request is not valid Unicode text") from exc
    if type(view) is not SchemaView:
        raise UnderstandError("not_a_schema_view", "schema must be a SchemaView projection")
    if len(view.columns) > MAX_PROMPT_COLUMNS:
        raise UnderstandError("schema_too_wide", "schema exceeds the router column budget")
    if type(limits) is not Limits:
        raise UnderstandError("invalid_limits", "limits must be a Limits object")
    for col in view.columns:
        if len(col.name) > limits.max_header_chars:
            raise UnderstandError("column_name_too_long", "a column name exceeds the cap")


# =========================================================================== outputs

Span = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Link:
    column: str
    how: str
    evidence: str


@dataclass(frozen=True, slots=True)
class Mention:
    span: Span
    text: str
    status: Literal["decided", "ambiguous", "suggested"]
    links: tuple[Link, ...]


@dataclass(frozen=True, slots=True)
class Cue:
    kind: Literal["operation", "refusal", "all_columns"]
    value: str
    span: Span
    strength: Literal["strong", "weak"]
    negated: bool
    inside_mention: bool


@dataclass(frozen=True, slots=True)
class KForm:
    span: Span
    form: Literal["digit", "word", "k_equals", "count_phrase"]
    value: int | None
    issue: Literal["range", "bound", "decimal", "signed", "nonascii_digits", "too_large"] | None
    negated: bool
    inside_mention: bool


@dataclass(frozen=True, slots=True)
class KParameter:
    status: Literal[
        "absent", "stated", "conflict", "range", "bound", "invalid", "out_of_range", "negated"
    ]
    value: int | None
    values: tuple[int, ...]
    forms: tuple[KForm, ...]


@dataclass(frozen=True, slots=True)
class MethodForm:
    span: Span
    value: str
    negated: bool
    inside_mention: bool


@dataclass(frozen=True, slots=True)
class MethodParameter:
    status: Literal["absent", "stated", "conflict", "negated"]
    value: str | None
    forms: tuple[MethodForm, ...]
    suggestions: tuple[tuple[Span, str], ...]


@dataclass(frozen=True, slots=True)
class Proposal:
    """What the deterministic layer would propose next (shadow; never executed)."""

    kind: Literal["plan", "clarify", "reject", "infeasible", "defer"]
    reason: str
    candidate: dict[str, Any] | None
    prefilled: dict[str, Any] = field(default_factory=dict)
    choices: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Reading:
    """``axiom.request/1``. Evidence about one request; it authorizes nothing."""

    text_sha256: str
    schema_sha256: str
    lang: Literal["tr", "en", "mixed", "unknown"]
    question_type: str
    operation: str | None
    operation_cues: tuple[Cue, ...]
    mentions: tuple[Mention, ...]
    k: KParameter
    method: MethodParameter
    refusal_cues: tuple[str, ...]
    cues: tuple[Cue, ...]
    negations: tuple[Span, ...]
    other_numbers: tuple[Span, ...]
    feasibility: dict[str, bool]
    why_not: dict[str, str]
    slots: dict[str, Any]
    clear: bool
    missing: tuple[str, ...]
    candidate: dict[str, Any] | None
    proposal: Proposal
    format_characters: bool
    version: str = REQUEST_VERSION
    tables_version: str = UNDERSTAND_TABLES_VERSION

    def decided_columns(self) -> tuple[str, ...]:
        out: list[str] = []
        for m in self.mentions:
            if m.status == "decided" and m.links[0].column not in out:
                out.append(m.links[0].column)
        return tuple(out)

    def suggested_columns(self) -> tuple[str, ...]:
        out: list[str] = []
        for m in self.mentions:
            if m.status != "decided":
                for link in m.links:
                    if link.column not in out:
                        out.append(link.column)
        return tuple(out)

    def to_dict(self) -> dict[str, Any]:
        """JSON-compatible form with a fixed key order."""

        def span(s: Span) -> list[int]:
            return [s[0], s[1]]

        def cue(c: Cue) -> dict[str, Any]:
            return {
                "kind": c.kind,
                "value": c.value,
                "span": span(c.span),
                "strength": c.strength,
                "negated": c.negated,
                "inside_mention": c.inside_mention,
            }

        return {
            "version": self.version,
            "tables_version": self.tables_version,
            "text_sha256": self.text_sha256,
            "schema_sha256": self.schema_sha256,
            "lang": self.lang,
            "question_type": self.question_type,
            "operation": self.operation,
            "operation_cues": [cue(c) for c in self.operation_cues],
            "mentions": [
                {
                    "span": span(m.span),
                    "text": m.text,
                    "status": m.status,
                    "links": [
                        {"column": li.column, "how": li.how, "evidence": li.evidence}
                        for li in m.links
                    ],
                }
                for m in self.mentions
            ],
            "parameters": {
                "k": {
                    "status": self.k.status,
                    "value": self.k.value,
                    "values": list(self.k.values),
                    "forms": [
                        {
                            "span": span(f.span),
                            "form": f.form,
                            "value": f.value,
                            "issue": f.issue,
                            "negated": f.negated,
                            "inside_mention": f.inside_mention,
                        }
                        for f in self.k.forms
                    ],
                },
                "method": {
                    "status": self.method.status,
                    "value": self.method.value,
                    "forms": [
                        {
                            "span": span(f.span),
                            "value": f.value,
                            "negated": f.negated,
                            "inside_mention": f.inside_mention,
                        }
                        for f in self.method.forms
                    ],
                    "suggestions": [
                        {"span": span(s), "value": v, "how": "fuzzy1"}
                        for s, v in self.method.suggestions
                    ],
                },
            },
            "refusal_cues": list(self.refusal_cues),
            "cues": [cue(c) for c in self.cues],
            "negations": [span(s) for s in self.negations],
            "other_numbers": [span(s) for s in self.other_numbers],
            "feasibility": dict(self.feasibility),
            "why_not": dict(self.why_not),
            "slots": dict(self.slots),
            "format_characters": self.format_characters,
            "clear": self.clear,
            "missing": list(self.missing),
            "candidate": self.candidate,
            "proposal": {
                "kind": self.proposal.kind,
                "reason": self.proposal.reason,
                "candidate": self.proposal.candidate,
                "prefilled": dict(self.proposal.prefilled),
                "choices": dict(self.proposal.choices),
            },
        }


# =========================================================================== matching helpers


def _entry_match(keys: Sequence[str], i: int, entry: tuple[str, ...]) -> bool:
    n = len(entry)
    if i + n > len(keys):
        return False
    for j, form in enumerate(entry):
        word = keys[i + j]
        if form.endswith("*"):
            if not word.startswith(form[:-1]):
                return False
        elif word != form:
            return False
    return True


def _find_entries(keys: Sequence[str], entries: Iterable[tuple[str, ...]]) -> list[tuple[int, int]]:
    hits = []
    for entry in entries:
        for i in range(len(keys)):
            if _entry_match(keys, i, entry):
                hits.append((i, i + len(entry)))
    return sorted(set(hits))


def _osa1(a: str, b: str) -> bool:
    """Optimal string alignment distance exactly one (one edit or one adjacent swap)."""
    if a == b:
        return False
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        diff = [i for i in range(la) if a[i] != b[i]]
        return len(diff) == 1 or (
            len(diff) == 2
            and diff[1] == diff[0] + 1
            and a[diff[0]] == b[diff[1]]
            and a[diff[1]] == b[diff[0]]
        )
    if la > lb:
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1 :]


@dataclass(frozen=True, slots=True)
class _Canon:
    """One canonical (English-side) word with the token range it came from."""

    key: str
    lo: int
    hi: int
    translated: bool
    phrase_start: bool
    phrase_end: bool


def _canonical(keys: Sequence[str]) -> list[_Canon]:
    out: list[_Canon] = []
    i = 0
    while i < len(keys):
        for n in range(min(_MAX_PHRASE, len(keys) - i), 0, -1):
            target = _LEX.get(tuple(keys[i : i + n]))
            if target is not None:
                for j, word in enumerate(target):
                    out.append(_Canon(word, i, i + n, True, j == 0, j == len(target) - 1))
                i += n
                break
        else:
            out.append(_Canon(keys[i], i, i + 1, False, True, True))
            i += 1
    return out


@dataclass(frozen=True, slots=True)
class _ColumnForms:
    id: str
    raw: tuple[str, ...]
    canon: tuple[str, ...]
    translated: bool


def _column_forms(view: SchemaView) -> list[_ColumnForms]:
    out = []
    for col in view.columns:
        raw = _keys(col.name)
        canon = _canonical(raw)
        out.append(
            _ColumnForms(col.id, raw, tuple(c.key for c in canon), any(c.translated for c in canon))
        )
    return out


def _content(word: str) -> bool:
    return len(word) >= 3 and word not in _STOP_WORDS and not word.isdigit()


# =========================================================================== mention linking


@dataclass(slots=True)
class _Hit:
    lo: int
    hi: int
    column: str
    how: str
    evidence: str


_HOW_RANK = {"exact": 0, "alias_confirmed": 1, "lexicon": 2}
_SUGGEST_RANK = {"alias_suggested": 0, "suffix": 1, "fuzzy1": 2, "partial": 3}


def _decided_hits(
    keys: list[str], canon: list[_Canon], columns: list[_ColumnForms], context: AliasContext | None
) -> list[_Hit]:
    hits: list[_Hit] = []
    for col in columns:
        n = len(col.raw)
        if n:
            for i in range(len(keys) - n + 1):
                if tuple(keys[i : i + n]) == col.raw:
                    hits.append(_Hit(i, i + n, col.id, "exact", "name"))
        m = len(col.canon)
        if m and (col.translated or any(c.translated for c in canon)):
            for i in range(len(canon) - m + 1):
                window = canon[i : i + m]
                if not (window[0].phrase_start and window[-1].phrase_end):
                    continue
                if tuple(c.key for c in window) != col.canon:
                    continue
                if not (col.translated or any(c.translated for c in window)):
                    continue
                hits.append(_Hit(window[0].lo, window[-1].hi, col.id, "lexicon", "lexicon"))
    if context is not None:
        for alias in context.aliases:
            if alias.status != "confirmed":
                continue
            akeys = _keys(alias.text)
            n = len(akeys)
            for i in range(len(keys) - n + 1):
                if tuple(keys[i : i + n]) == akeys:
                    hits.append(_Hit(i, i + n, alias.column, "alias_confirmed", "alias"))
    return hits


def _tolerant(
    window: Sequence[tuple[str, int, int]], forms: Sequence[str]
) -> tuple[int, int, str] | None:
    """Match with exactly one tolerant word: a short suffix on the last word, or one edit."""
    how = None
    for j, ((key, _, _), form) in enumerate(zip(window, forms, strict=True)):
        if key == form:
            continue
        if how is not None:
            return None
        rest = key[len(form) :]
        if (
            j == len(forms) - 1
            and len(form) >= 3
            and key.startswith(form)
            and 1 <= len(rest) <= 4
            and rest.isalpha()
        ):
            how = "suffix"
        elif len(form) >= 5 and len(key) >= 5 and _osa1(key, form):
            how = "fuzzy1"
        else:
            return None
    if how is None:
        return None
    return window[0][1], window[-1][2], how


def _suggested_hits(
    keys: list[str],
    canon: list[_Canon],
    columns: list[_ColumnForms],
    context: AliasContext | None,
    free: list[bool],
) -> list[_Hit]:
    hits: list[_Hit] = []

    def window_free(lo: int, hi: int) -> bool:
        return all(free[lo:hi])

    if context is not None:
        for alias in context.aliases:
            if alias.status != "suggested":
                continue
            akeys = _keys(alias.text)
            n = len(akeys)
            for i in range(len(keys) - n + 1):
                if tuple(keys[i : i + n]) == akeys and window_free(i, i + n):
                    hits.append(_Hit(i, i + n, alias.column, "alias_suggested", "alias"))
    raw_items = [(k, i, i + 1) for i, k in enumerate(keys)]
    canon_items = [(c.key, c.lo, c.hi) for c in canon]
    for col in columns:
        m = len(col.canon)
        # suffix / one-edit tolerance over the whole column phrase (at most one tolerant word),
        # against both the raw words and the lexicon-canonical words
        for items, forms in ((raw_items, col.raw), (canon_items, col.canon)):
            n = len(forms)
            for i in range(len(items) - n + 1) if n else ():
                hit = _tolerant(items[i : i + n], forms)
                if hit is not None and window_free(hit[0], hit[1]):
                    hits.append(_Hit(hit[0], hit[1], col.id, hit[2], hit[2]))
        # partial: a maximal common run of content-bearing words
        for i in range(len(canon)):
            for j in range(m):
                if canon[i].key != col.canon[j]:
                    continue
                if i > 0 and j > 0 and canon[i - 1].key == col.canon[j - 1]:
                    continue  # not the left end of a run
                length = 0
                while (
                    i + length < len(canon)
                    and j + length < m
                    and canon[i + length].key == col.canon[j + length]
                ):
                    length += 1
                window = canon[i : i + length]
                if length >= m or not any(_content(c.key) for c in window):
                    continue
                lo, hi = window[0].lo, window[-1].hi
                if window_free(lo, hi):
                    hits.append(_Hit(lo, hi, col.id, "partial", "partial"))
    return hits


def _resolve_mentions(
    text: str,
    toks: list[_Tok],
    keys: list[str],
    canon: list[_Canon],
    view: SchemaView,
    columns: list[_ColumnForms],
    context: AliasContext | None,
    blocked: set[int],
) -> tuple[list[Mention], list[tuple[int, int]], bool]:
    """Return mentions, decided token spans and whether the mention cap was exceeded."""
    decided = _decided_hits(keys, canon, columns, context)
    spans = {(h.lo, h.hi) for h in decided}
    kept = {s for s in spans if not any(o != s and o[0] <= s[0] and s[1] <= o[1] for o in spans)}
    collided = {i for group in view.collisions for i in group}
    mentions: list[Mention] = []
    decided_spans: list[tuple[int, int]] = []
    for lo, hi in sorted(kept):
        best: dict[str, _Hit] = {}
        for h in decided:
            if (h.lo, h.hi) == (lo, hi):
                prev = best.get(h.column)
                if prev is None or _HOW_RANK[h.how] < _HOW_RANK[prev.how]:
                    best[h.column] = h
        links = tuple(
            Link(h.column, h.how, h.evidence)
            for h in sorted(best.values(), key=lambda h: int(h.column[1:]))
        )
        overlapping = any(o != (lo, hi) and o[0] < hi and lo < o[1] for o in kept)
        status: Literal["decided", "ambiguous", "suggested"] = (
            "decided"
            if len(links) == 1 and not overlapping and links[0].column not in collided
            else "ambiguous"
        )
        start, end = toks[lo].start, toks[hi - 1].end
        mentions.append(Mention((start, end), text[start:end], status, links))
        decided_spans.append((lo, hi))
    free = [True] * len(keys)
    for lo, hi in decided_spans:
        for i in range(lo, hi):
            free[i] = False
    for i in blocked:
        free[i] = False
    suggested = _suggested_hits(keys, canon, columns, context, free)
    sspans = {(h.lo, h.hi) for h in suggested}
    skept = {s for s in sspans if not any(o != s and o[0] <= s[0] and s[1] <= o[1] for o in sspans)}
    for lo, hi in sorted(skept):
        best = {}
        for h in suggested:
            if (h.lo, h.hi) == (lo, hi):
                prev = best.get(h.column)
                if prev is None or _SUGGEST_RANK[h.how] < _SUGGEST_RANK[prev.how]:
                    best[h.column] = h
        links = tuple(
            Link(h.column, h.how, h.evidence)
            for h in sorted(best.values(), key=lambda h: int(h.column[1:]))
        )
        start, end = toks[lo].start, toks[hi - 1].end
        mentions.append(Mention((start, end), text[start:end], "suggested", links))
    mentions.sort(key=lambda m: (m.span[0], m.span[1], m.status))
    over = len(mentions) > MAX_MENTIONS or any(
        len(m.links) > MAX_LINKS_PER_MENTION for m in mentions
    )
    if over:
        mentions = [
            Mention(m.span, m.text, m.status, m.links[:MAX_LINKS_PER_MENTION])
            for m in mentions[:MAX_MENTIONS]
        ]
    return mentions, decided_spans, over


# =========================================================================== cues and parameters


def _covered(spans: list[tuple[int, int]], lo: int, hi: int) -> bool:
    return any(s < hi and lo < e for s, e in spans)


def _negated(negs: list[tuple[int, int]], lo: int, hi: int) -> bool:
    return any(lo < e + _NEGATION_WINDOW and s - _NEGATION_WINDOW < hi for s, e in negs)


def _number(tok: _Tok) -> tuple[int | None, str | None, str]:
    """Return (value, issue, form) for a numeric token, or (None, None, "") if not a number."""
    if tok.ascii_digits:
        digits = tok.key.lstrip("0") or "0"
        if len(digits) > MAX_K_DIGITS:
            return None, "too_large", "digit"
        return int(digits), None, "digit"
    if tok.other_digits:
        return None, "nonascii_digits", "digit"
    if tok.key in NUMBER_WORDS:
        return NUMBER_WORDS[tok.key], None, "word"
    return None, None, ""


def _noun_kind(key: str) -> str | None:
    if key in _CLUSTER_NOUNS or key.startswith(_CLUSTER_NOUN_STEMS):
        return "cluster"
    if key in _GROUP_NOUNS or key.startswith(_GROUP_NOUN_STEMS):
        return "group"
    return None


def _gap(text: str, toks: list[_Tok], i: int) -> str:
    """Text between token ``i`` and token ``i + 1``."""
    return text[toks[i].end : toks[i + 1].start] if i + 1 < len(toks) else ""


def _is_num(toks: list[_Tok], i: int) -> bool:
    return 0 <= i < len(toks) and _number(toks[i])[2] != ""


# Signs that may precede a number: ASCII hyphen-minus and plus, U+2010 to U+2015 dashes, U+2212
# minus, small and full-width hyphen-minus and plus. A signed count is never read as a positive one.
_SIGN_CHARS = "-+\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe62\ufe63\uff0b\uff0d"
_SIGN = "[" + re.escape(_SIGN_CHARS) + "]"
_KEQ_GAP = re.compile(r"\s*[=:]\s*(?:" + _SIGN + r"\s*)?")
_COUNT_GAP = re.compile(r"[ \t]*(?:[=:][ \t]*)?(?:" + _SIGN + r"[ \t]*)?")
_NOUN_GAP = re.compile(r"[ \t]*[-+]?[ \t]*")
_RANGE_GAP = re.compile(r"\s*[-–—/]\s*")
_DECIMAL_GAP = re.compile(r"[.,]")


def _k_forms(
    text: str,
    toks: list[_Tok],
    decided: list[tuple[int, int]],
    negs: list[tuple[int, int]],
) -> tuple[list[KForm], list[tuple[int, int, str]], set[int]]:
    """Explicit cluster-count forms; also group-noun cues and the token indices used."""
    keys = [t.key for t in toks]
    forms: list[KForm] = []
    group_cues: list[tuple[int, int, str]] = []
    used: set[int] = set()

    def num(i: int) -> bool:
        """A number token that is not part of a named column."""
        return _is_num(toks, i) and not _covered(decided, i, i + 1)

    def qualify(i_num: int, i_last: int) -> str | None:
        """Issue for the number at ``i_num`` whose phrase ends at token ``i_last``."""
        if i_num > 0 and num(i_num - 1) and _DECIMAL_GAP.fullmatch(_gap(text, toks, i_num - 1)):
            return "decimal"
        if num(i_num + 1) and _DECIMAL_GAP.fullmatch(_gap(text, toks, i_num)):
            return "decimal"
        before = text[toks[i_num - 1].end if i_num > 0 else 0 : toks[i_num].start]
        after_num = _gap(text, toks, i_num)
        lead = before.rstrip(" \t")
        if (
            lead
            and lead[-1] in _SIGN_CHARS
            and not (i_num > 0 and num(i_num - 1) and _RANGE_GAP.fullmatch(before))
        ):
            return "signed"  # "-4", "−4", "k=-4", "+4": never read as a positive count
        if "+" in after_num or any(ch in before for ch in "~≈<>≤≥"):
            return "bound"
        # ranges and lists: "3-5", "3, 4", "3 or 4", "3 ya da 4", "between 3 and 5"
        if i_num > 0 and num(i_num - 1):
            return "range"
        if i_num >= 2 and keys[i_num - 1] in _RANGE_CONNECTORS and num(i_num - 2):
            return "range"
        if i_num >= 3 and keys[i_num - 2 : i_num] == ["ya", "da"] and num(i_num - 3):
            return "range"
        if num(i_num + 1) and _RANGE_GAP.fullmatch(after_num):
            return "range"
        j = i_last + 1
        if j + 1 < len(toks) and keys[j] in _AFTER_CONNECTORS and num(j + 1):
            return "range"
        if j + 2 < len(toks) and keys[j : j + 2] == ["ya", "da"] and num(j + 2):
            return "range"
        if any(w in _BOUND_BEFORE for w in keys[max(0, i_num - 2) : i_num]):
            return "bound"
        if any(w in _BOUND_AFTER for w in keys[i_last + 1 : i_last + 4]):
            return "bound"
        return None

    # Form A: NUMBER [adjective] NOUN
    for i, tok in enumerate(toks):
        value, issue, kind = _number(tok)
        if not kind:
            continue
        j = i + 1
        if (
            j < len(toks)
            and keys[j] in _COUNT_ADJECTIVES
            and _NOUN_GAP.fullmatch(_gap(text, toks, i))
        ):
            j += 1
        if j >= len(toks) or not _NOUN_GAP.fullmatch(_gap(text, toks, j - 1)):
            continue  # "for 1990, cluster ...": punctuation ends the count phrase
        noun = _noun_kind(keys[j])
        if noun is None:
            continue
        if tok.key in _TR_ONLY_NUMBER_WORDS and not keys[j].startswith(("kume", "grup")):
            continue
        if _covered(decided, i, j + 1):
            continue
        issue = issue or qualify(i, j)
        forms.append(
            KForm(
                (tok.start, toks[j].end),
                "digit" if kind == "digit" else "word",
                value if issue is None or issue in ("range", "bound") else None,
                issue,  # type: ignore[arg-type]
                _negated(negs, i, j + 1),
                False,
            )
        )
        used.update(range(i, j + 1))
        if noun == "group":
            group_cues.append((i, j + 1, "cluster"))
    # Form B: k = NUMBER / k: NUMBER
    for i, tok in enumerate(toks[:-1]):
        if tok.key != "k" or not _KEQ_GAP.fullmatch(_gap(text, toks, i)):
            continue
        value, issue, kind = _number(toks[i + 1])
        if not kind:
            continue
        inside = _covered(decided, i, i + 2)
        issue = issue or qualify(i + 1, i + 1)
        forms.append(
            KForm(
                (tok.start, toks[i + 1].end),
                "k_equals",
                value if issue is None or issue in ("range", "bound") else None,
                issue,  # type: ignore[arg-type]
                _negated(negs, i, i + 2),
                inside,
            )
        )
        used.update((i, i + 1))
    # Form C: "number of clusters 4", "küme sayısı: 4", "cluster count is 4"
    for lo, hi in _find_entries(keys, _COUNT_PHRASES):
        j = hi
        if (
            j < len(toks)
            and keys[j] in ("is", "olarak")
            and _COUNT_GAP.fullmatch(_gap(text, toks, j - 1))
        ):
            j += 1
        if j >= len(toks) or not _COUNT_GAP.fullmatch(_gap(text, toks, j - 1)):
            continue  # "cluster count is. 4 ...": punctuation ends the count phrase
        value, issue, kind = _number(toks[j])
        if not kind or _covered(decided, lo, j + 1):
            continue
        issue = issue or qualify(j, j)
        forms.append(
            KForm(
                (toks[lo].start, toks[j].end),
                "count_phrase",
                value if issue is None or issue in ("range", "bound") else None,
                issue,  # type: ignore[arg-type]
                _negated(negs, lo, j + 1),
                False,
            )
        )
        used.update(range(lo, j + 1))
    # one number may appear in two forms ("k=4 clusters"): keep each span once
    unique: dict[tuple[Span, str], KForm] = {}
    for f in forms:
        unique.setdefault((f.span, f.form), f)
    return sorted(unique.values(), key=lambda f: f.span), group_cues, used


def _k_parameter(forms: list[KForm], limits: Limits) -> KParameter:
    effective = [f for f in forms if not f.inside_mention]
    values = tuple(sorted({f.value for f in effective if f.value is not None}))
    if not effective:
        return KParameter("absent", None, (), tuple(forms))
    issues = {f.issue for f in effective}
    if issues & {"decimal", "signed", "nonascii_digits", "too_large"}:
        return KParameter("invalid", None, values, tuple(forms))
    if "range" in issues:
        return KParameter("range", None, values, tuple(forms))
    if "bound" in issues:
        return KParameter("bound", None, values, tuple(forms))
    if len(values) > 1:
        return KParameter("conflict", None, values, tuple(forms))
    value = values[0]
    if any(f.negated for f in effective):
        return KParameter("negated", value, values, tuple(forms))
    if not 2 <= value <= limits.max_k:
        return KParameter("out_of_range", value, values, tuple(forms))
    return KParameter("stated", value, values, tuple(forms))


def _method_forms(
    toks: list[_Tok], decided: list[tuple[int, int]], negs: list[tuple[int, int]]
) -> tuple[list[MethodForm], list[tuple[Span, str]], set[int], list[tuple[int, int]]]:
    forms: list[MethodForm] = []
    suggestions: list[tuple[Span, str]] = []
    used: set[int] = set()
    spans: list[tuple[int, int]] = []
    for i, tok in enumerate(toks):
        for name in METHODS:
            rest = tok.key[len(name) :]
            if tok.key == name or (
                tok.key.startswith(name) and 1 <= len(rest) <= 4 and rest.isalpha()
            ):
                forms.append(
                    MethodForm(
                        (tok.start, tok.end),
                        name,
                        _negated(negs, i, i + 1),
                        _covered(decided, i, i + 1),
                    )
                )
                used.add(i)
                spans.append((i, i + 1))
            elif len(tok.key) >= 6 and _osa1(tok.key, name) and not _covered(decided, i, i + 1):
                suggestions.append(((tok.start, tok.end), name))
                used.add(i)
    return forms, suggestions, used, spans


def _method_parameter(
    forms: list[MethodForm], suggestions: list[tuple[Span, str]]
) -> MethodParameter:
    effective = [f for f in forms if not f.inside_mention]
    values = sorted({f.value for f in effective})
    if not values:
        return MethodParameter("absent", None, tuple(forms), tuple(suggestions))
    if len(values) > 1:
        return MethodParameter("conflict", None, tuple(forms), tuple(suggestions))
    if any(f.negated for f in effective):
        return MethodParameter("negated", values[0], tuple(forms), tuple(suggestions))
    return MethodParameter("stated", values[0], tuple(forms), tuple(suggestions))


def _language(text: str, keys: list[str]) -> Literal["tr", "en", "mixed", "unknown"]:
    tr = any(ch in _TR_LETTERS for ch in text) or any(k in _TR_STOP for k in keys)
    en = any(k in _EN_STOP for k in keys)
    if tr and en:
        return "mixed"
    if tr:
        return "tr"
    if en:
        return "en"
    return "unknown"


# =========================================================================== feasibility


def _feasibility(view: SchemaView) -> tuple[dict[str, bool], dict[str, str]]:
    numeric = sum(1 for c in view.columns if c.kind == "numeric")
    texts = sum(1 for c in view.columns if c.kind == "text")
    why: dict[str, str] = {}
    if not view.columns:
        why["inspect"] = "no_columns"
    if numeric < 2:
        why["relate"] = "fewer_than_two_numeric_columns"
    if texts == 0:
        why["compare"] = "no_text_column"
    elif numeric == 0:
        why["compare"] = "no_numeric_column"
    if numeric == 0:
        why["cluster"] = "no_numeric_column"
    return {op: op not in why for op in _OPS}, why


# =========================================================================== the reading


def understand(
    text: str,
    view: SchemaView,
    *,
    context: AliasContext | None = None,
    limits: Limits = DEFAULT_LIMITS,
) -> Reading:
    """Read ``text`` against ``view``. Pure and deterministic; never dispatches anything."""
    _check_inputs(text, view, limits)
    context = _check_context(context, view)

    toks = _tokenize(text)
    keys = [t.key for t in toks]
    canon = _canonical(keys)
    columns = _column_forms(view)
    fmt = _format_characters(text)

    def char_span(lo: int, hi: int) -> Span:
        return (toks[lo].start, toks[hi - 1].end)

    # 1. decided mentions first, so that words of a named column are not read as cues
    decided_hits = _decided_hits(keys, canon, columns, context)
    pre_spans = sorted({(h.lo, h.hi) for h in decided_hits})
    negs = [n for n in _find_entries(keys, NEGATION_MARKERS) if not _covered(pre_spans, *n)]

    # 2. cues and parameters outside the decided spans (inside ones are recorded, not used)
    cues: list[Cue] = []
    cue_tokens: set[int] = set()
    for op, tiers in OP_CUES.items():
        for strength in ("strong", "weak"):
            for lo, hi in _find_entries(keys, tiers[strength]):
                inside = _covered(pre_spans, lo, hi)
                cues.append(
                    Cue(
                        "operation", op, char_span(lo, hi), strength, _negated(negs, lo, hi), inside
                    )  # type: ignore[arg-type]
                )
                cue_tokens.update(range(lo, hi))
    for reason, entries in REFUSAL_CUES.items():
        for lo, hi in _find_entries(keys, entries):
            inside = _covered(pre_spans, lo, hi)
            cues.append(
                Cue("refusal", reason, char_span(lo, hi), "strong", _negated(negs, lo, hi), inside)
            )
            cue_tokens.update(range(lo, hi))
    for lo, hi in _find_entries(keys, ALL_COLUMNS_CUES):
        inside = _covered(pre_spans, lo, hi)
        cues.append(
            Cue("all_columns", "all", char_span(lo, hi), "strong", _negated(negs, lo, hi), inside)
        )
        cue_tokens.update(range(lo, hi))

    k_forms, group_cues, k_tokens = _k_forms(text, toks, pre_spans, negs)
    for lo, hi, op in group_cues:
        cues.append(Cue("operation", op, char_span(lo, hi), "weak", _negated(negs, lo, hi), False))
    m_forms, m_suggestions, m_tokens, m_spans = _method_forms(toks, pre_spans, negs)
    for form, (lo, hi) in zip(m_forms, m_spans, strict=True):
        cues.append(
            Cue("operation", "relate", form.span, "weak", form.negated, form.inside_mention)
        )
        cue_tokens.update(range(lo, hi))
    neg_tokens = {i for lo, hi in negs for i in range(lo, hi)}

    # 3. mentions (decided and suggested); suggestions skip words already read as cues
    blocked = cue_tokens | k_tokens | m_tokens | neg_tokens
    mentions, decided_spans, too_many = _resolve_mentions(
        text, toks, keys, canon, view, columns, context, blocked
    )
    cues.sort(key=lambda c: (c.span, c.kind, c.value, c.strength))

    k = _k_parameter(k_forms, limits)
    method = _method_parameter(m_forms, m_suggestions)

    numbers_used = k_tokens
    other_numbers = tuple(
        (t.start, t.end)
        for i, t in enumerate(toks)
        if _number(t)[2] == "digit"
        and i not in numbers_used
        and not _covered(decided_spans, i, i + 1)
    )

    op_cues = tuple(c for c in cues if c.kind == "operation")
    effective_ops = [c for c in op_cues if not c.negated and not c.inside_mention]
    strong = sorted({c.value for c in effective_ops if c.strength == "strong"})
    weak = sorted({c.value for c in effective_ops if c.strength == "weak"})
    refusal = tuple(
        r
        for r in REJECT_REASONS
        if any(
            c.kind == "refusal" and c.value == r and not c.negated and not c.inside_mention
            for c in cues
        )
    )
    all_cols = any(c.kind == "all_columns" and not c.negated and not c.inside_mention for c in cues)
    feasibility, why_not = _feasibility(view)

    missing: list[str] = []
    if fmt:
        missing.append("format_characters")
    if too_many:
        missing.append("too_many_mentions")
    if refusal:
        missing.append("refusal_cue")
    # A named column whose words look like an instruction override, a parameter form or a method
    # name is data, but naming it makes the reading not clear. Other cue words inside a name
    # ("province_code", "cluster_id") are simply ignored.
    inside_cue = (
        any(c.inside_mention and c.value == "instruction_override" for c in cues)
        or any(f.inside_mention for f in k_forms)
        or any(f.inside_mention for f in m_forms)
    )
    if inside_cue:
        missing.append("cue_inside_column_name")
    if negs:
        missing.append("negation")

    operation: str | None = None
    if len(strong) == 1 and set(weak) <= set(strong):
        operation = strong[0]
    elif not strong and not weak:
        missing.append("operation")
    elif len(set(strong) | set(weak)) > 1:
        missing.append("multiple_operations")
    else:
        missing.append("operation")  # only a weak cue: not explicit enough
    hint = operation or (weak[0] if not strong and len(weak) == 1 else None)

    if operation is not None and not feasibility[operation]:
        missing.append("operation_infeasible")

    decided_cols: list[str] = []
    for m in mentions:
        if m.status == "decided" and m.links[0].column not in decided_cols:
            decided_cols.append(m.links[0].column)
    ambiguous = [m for m in mentions if m.status == "ambiguous"]
    suggested = [m for m in mentions if m.status == "suggested"]
    collided = {i for group in view.collisions for i in group}
    if all_cols and (decided_cols or (operation not in (None, "inspect"))):
        missing.append("column_scope_conflict")
    if ambiguous:
        missing.append("ambiguous_mention")
    if suggested:
        missing.append("unresolved_mention")
    if any(link.column in collided for m in ambiguous for link in m.links):
        missing.append("column_collision")

    kinds = {c.id: c.kind for c in view.columns}
    slots: dict[str, Any] = {}
    op_for_slots = operation or hint
    if op_for_slots == "relate":
        nums = [c for c in decided_cols if kinds[c] == "numeric"]
        if len(nums) != len(decided_cols):
            missing.append("column_kind_mismatch")
        if len(decided_cols) < 2:
            missing.append("columns")
        elif len(decided_cols) > 2:
            missing.append("too_many_columns")
        elif len(nums) == 2:
            slots = {"x": nums[0], "y": nums[1]}
    elif op_for_slots == "compare":
        texts = [c for c in decided_cols if kinds[c] == "text"]
        nums = [c for c in decided_cols if kinds[c] == "numeric"]
        if len(decided_cols) < 2:
            missing.append("columns")
        elif len(decided_cols) > 2:
            missing.append("too_many_columns")
        elif len(texts) != 1 or len(nums) != 1:
            missing.append("column_kind_mismatch")
        else:
            slots = {"group_by": texts[0], "measure": nums[0]}
    elif op_for_slots == "cluster":
        nums = [c for c in decided_cols if kinds[c] == "numeric"]
        if len(nums) != len(decided_cols):
            missing.append("column_kind_mismatch")
        if not decided_cols:
            missing.append("columns")
        elif len(decided_cols) > limits.max_cluster_features:
            missing.append("too_many_columns")
        elif len(nums) == len(decided_cols):
            slots = {"features": list(nums)}
    elif op_for_slots == "inspect":
        chosen = [c.id for c in view.columns] if all_cols and not decided_cols else decided_cols
        if not chosen:
            missing.append("columns")
        elif len(chosen) > limits.max_columns:
            missing.append("too_many_columns")
        else:
            slots = {"columns": list(chosen)}

    if op_for_slots == "relate":
        if method.status == "absent":
            missing.append("method")
        elif method.status == "conflict":
            missing.append("method_conflict")
        elif method.status == "negated":
            missing.append("method_negated")
        if method.status == "stated" and "x" in slots:
            slots["method"] = method.value
    elif method.status != "absent" and op_for_slots is not None:
        missing.append("unexpected_parameter")
    if op_for_slots == "cluster":
        k_missing = {
            "absent": "k",
            "conflict": "k_conflict",
            "range": "k_range",
            "bound": "k_bound",
            "invalid": "k_invalid",
            "out_of_range": "k_out_of_range",
            "negated": "k_negated",
        }.get(k.status)
        if k_missing:
            missing.append(k_missing)
        if k.status == "stated" and "features" in slots:
            slots["k"] = k.value
    elif k.status != "absent" and op_for_slots is not None:
        missing.append("unexpected_parameter")

    candidate: dict[str, Any] | None = None
    if not missing and operation is not None:
        candidate = _checked_candidate(
            {"action": "PLAN", "operation": operation, **slots}, view, limits
        )
        if candidate is None:
            missing.append("candidate_invalid")
    order = {code: i for i, code in enumerate(MISSING_CODES)}
    missing_t = tuple(sorted(dict.fromkeys(missing), key=order.__getitem__))
    clear = not missing_t and candidate is not None

    reading_wo_proposal = dict(
        text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        schema_sha256=view.schema_sha256,
        lang=_language(text, keys),
        question_type=_question_type(refusal, strong, weak, keys),
        operation=operation,
        operation_cues=op_cues,
        mentions=tuple(mentions),
        k=k,
        method=method,
        refusal_cues=refusal,
        cues=tuple(cues),
        negations=tuple(char_span(lo, hi) for lo, hi in negs),
        other_numbers=other_numbers,
        feasibility=feasibility,
        why_not=why_not,
        slots=slots,
        clear=clear,
        missing=missing_t,
        candidate=candidate if clear else None,
        format_characters=fmt,
    )
    proposal = _propose(
        clear=clear,
        candidate=candidate,
        refusal=refusal,
        missing=missing_t,
        operation=operation,
        hint=hint,
        feasibility=feasibility,
        why_not=why_not,
        mentions=mentions,
        decided_cols=decided_cols,
        slots=slots,
        k=k,
        method=method,
        view=view,
        limits=limits,
    )
    return Reading(proposal=proposal, **reading_wo_proposal)  # type: ignore[arg-type]


def _question_type(
    refusal: tuple[str, ...], strong: list[str], weak: list[str], keys: list[str]
) -> str:
    if "causal_inference" in refusal:
        return "causal"
    if "forecasting" in refusal:
        return "forecast"
    if "hypothesis_test" in refusal:
        return "test"
    ops = strong or weak
    if len(ops) == 1:
        op = ops[0]
        if op == "relate":
            return "relationship"
        if op == "compare":
            return "difference"
        if op == "cluster":
            return "grouping"
        if any(k in ("eksik", "missing") for k in keys):
            return "missing"
        if any(k.startswith("dagilim") or k == "distribution" for k in keys):
            return "distribution"
        return "summary"
    return "other"


def _checked_candidate(
    fields: dict[str, Any], view: SchemaView, limits: Limits
) -> dict[str, Any] | None:
    """Build a candidate through the strict parser and the semantic validator; None if rejected."""
    payload = {"version": CANDIDATE_VERSION, **fields}
    try:
        cand = parse_candidate(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
        validate_candidate(cand, view, limits)
    except (CandidateError, SemanticError):
        return None
    return candidate_to_dict(cand)


def _propose(
    *,
    clear: bool,
    candidate: dict[str, Any] | None,
    refusal: tuple[str, ...],
    missing: tuple[str, ...],
    operation: str | None,
    hint: str | None,
    feasibility: dict[str, bool],
    why_not: dict[str, str],
    mentions: list[Mention],
    decided_cols: list[str],
    slots: dict[str, Any],
    k: KParameter,
    method: MethodParameter,
    view: SchemaView,
    limits: Limits,
) -> Proposal:
    if refusal:
        cand = _checked_candidate({"action": "REJECT", "reason": refusal[0]}, view, limits)
        return Proposal("reject", refusal[0], cand)
    if clear and candidate is not None:
        return Proposal("plan", "clear", candidate)
    for code in ("format_characters", "too_many_mentions", "cue_inside_column_name", "negation"):
        if code in missing:
            return Proposal("defer", code, None)
    if operation is None:
        reason = "multiple_operations" if "multiple_operations" in missing else "operation"
        return Proposal("defer", reason, None)
    if not feasibility[operation]:
        return Proposal("infeasible", why_not[operation], None)

    prefilled: dict[str, Any] = {}
    if k.status == "stated" and operation == "cluster":
        prefilled["k"] = k.value
    if method.status == "stated" and operation == "relate":
        prefilled["method"] = method.value
    if decided_cols:
        prefilled["columns"] = list(decided_cols[:8])

    base_choices: dict[str, Any] = {}
    if operation == "relate" and method.status != "stated":
        base_choices["method"] = [{"value": m, "note": METHOD_NOTES[m]} for m in METHODS]
    if operation == "cluster" and k.status == "conflict":
        allowed = [v for v in k.values if 2 <= v <= limits.max_k]
        if allowed:
            base_choices["k"] = allowed

    def clarify(reason: str, columns: Sequence[str] | None, extra: dict[str, Any]) -> Proposal:
        fields: dict[str, Any] = {"action": "CLARIFY", "reason": reason, "operation": operation}
        if columns:
            fields["columns"] = list(dict.fromkeys(columns))[:8]
        cand = _checked_candidate(fields, view, limits)
        return Proposal("clarify", reason, cand, prefilled, {**base_choices, **extra})

    unresolved = [m for m in mentions if m.status != "decided"]
    if unresolved or "column_collision" in missing:
        multi = next((m for m in unresolved if len(m.links) > 1), None)
        ids = [li.column for li in (multi.links if multi else ())] or [
            li.column for m in unresolved for li in m.links
        ]
        return clarify("ambiguous_column", ids, {"columns": list(dict.fromkeys(ids))[:8]})
    if "column_kind_mismatch" in missing:
        return clarify("column_type_mismatch", decided_cols, {})
    if "columns" in missing:
        return clarify("missing_column", decided_cols, {})
    if "too_many_columns" in missing or "column_scope_conflict" in missing:
        return clarify("invalid_parameter", decided_cols, {})
    if operation == "relate" and method.status != "stated":
        cols = [c for c in (slots.get("x"), slots.get("y")) if c]
        reason = "missing_correlation_method" if method.status == "absent" else "invalid_parameter"
        return clarify(reason, cols, {})
    if operation == "cluster" and k.status != "stated":
        feats = slots.get("features") or decided_cols
        reason = "missing_cluster_count" if k.status == "absent" else "invalid_parameter"
        return clarify(reason, feats, {})
    if "unexpected_parameter" in missing:
        return Proposal("defer", "unexpected_parameter", None)
    return Proposal("defer", missing[0] if missing else "operation", None)
