"""INT-001B T2: property tests for ``axiom.request/1`` and ``axiom.verdict/1``.

Seeded pseudo-random generation over synthetic schemas and request templates (the standard library
``random`` module; no new dependency). Each property is checked on a few hundred generated cases.
Passing says the rules hold on these generated shapes; it is not an accuracy or coverage figure.
"""

from __future__ import annotations

import json
import random

import pytest

from axiom_router.contract import parse_candidate
from axiom_router.schema import SchemaView, project_columns
from axiom_router.semantic import validate_candidate
from axiom_router.understand import UnderstandError, understand
from axiom_router.verdict import verify

CASES = 300
# Invented header words that are not cue, lexicon, number, negation or stop words.
POOL = (
    "alder",
    "birch",
    "cedar",
    "dune",
    "ember",
    "fjord",
    "grove",
    "heath",
    "inlet",
    "jetty",
    "knoll",
    "larch",
    "marsh",
    "nook",
    "orchard",
    "quarry",
    "ridge",
    "sorrel",
    "tundra",
    "umber",
)
EN_WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight"}
TR_WORDS = {2: "iki", 3: "üç", 4: "dört", 5: "beş", 6: "altı", 7: "yedi", 8: "sekiz", 9: "dokuz"}


def _schema(rng: random.Random, n_numeric: int, n_text: int) -> SchemaView:
    words = rng.sample(POOL, n_numeric + n_text)
    styles = (
        lambda w: w,
        lambda w: f"{w}_index",
        lambda w: f"{w}Total",
        lambda w: w.upper(),
    )
    cols = [(rng.choice(styles)(w), "numeric") for w in words[:n_numeric]]
    cols += [(rng.choice(styles)(w), "text") for w in words[n_numeric:]]
    rng.shuffle(cols)
    return project_columns(cols)


def _ids(view: SchemaView, kind: str) -> list[str]:
    return [c.id for c in view.columns if c.kind == kind]


def _join(rng: random.Random, names: list[str]) -> str:
    sep = rng.choice((" and ", " ve ", ", "))
    return sep.join(names)


def _k_phrase(rng: random.Random, k: int) -> tuple[str, str]:
    """Return (template with {cols}, form) that states k explicitly with a cluster cue."""
    options = [
        (f"cluster {{cols}} into {k} clusters", "digit"),
        (f"{{cols}} sütunlarını {k} kümeye ayır", "digit"),
        (f"cluster {{cols}} into {k} distinct clusters", "digit"),
        (f"k-means of {{cols}} with k={k}", "k_equals"),
        (f"k-means of {{cols}}, K : {k}", "k_equals"),
        (f"cluster {{cols}}; number of clusters {k}", "count_phrase"),
        (f"{{cols}} kümele, küme sayısı {k}", "count_phrase"),
    ]
    if k in EN_WORDS:
        word = rng.choice((EN_WORDS[k], EN_WORDS[k].upper(), EN_WORDS[k].title()))
        options.append((f"cluster {{cols}} into {word} clusters", "word"))
    if k in TR_WORDS:
        word = rng.choice((TR_WORDS[k], TR_WORDS[k].upper()))
        options.append((f"{{cols}} değerlerini {word} kümeye ayır", "word"))
    return rng.choice(options)


def _parse(candidate: dict):
    return parse_candidate(json.dumps(candidate, ensure_ascii=False))


def _spans_ok(text: str, reading) -> None:
    for m in reading.mentions:
        assert text[m.span[0] : m.span[1]] == m.text
    for c in reading.cues:
        assert 0 <= c.span[0] < c.span[1] <= len(text)
    for f in reading.k.forms:
        assert 0 <= f.span[0] < f.span[1] <= len(text)


@pytest.mark.parametrize("seed", range(3))
def test_stated_k_is_read_in_every_supported_form(seed) -> None:
    rng = random.Random(1000 + seed)
    for _ in range(CASES // 3):
        view = _schema(rng, rng.randint(2, 6), rng.randint(0, 3))
        nums = rng.sample(_ids(view, "numeric"), rng.randint(1, len(_ids(view, "numeric"))))
        k = rng.randint(2, 64)
        template, form = _k_phrase(rng, k)
        text = template.format(cols=_join(rng, [view.by_id(c).name for c in nums]))
        r = understand(text, view)
        assert r.k.status == "stated" and r.k.value == k, (text, r.k)
        assert form in {f.form for f in r.k.forms}, (text, r.k.forms)
        assert r.clear, (text, r.missing)
        assert r.candidate["k"] == k and r.candidate["features"] == nums
        validate_candidate(_parse(r.candidate), view)
        _spans_ok(text, r)
        # the verifier agrees with the reading's own candidate and catches any other k
        assert verify(_parse(r.candidate), r, view, route="rules").outcome == "consistent"
        other = dict(r.candidate, k=k + 1 if k < 64 else 2)
        v = verify(_parse(other), r, view, route="model")
        assert v.result("k_matches_request") == "fail" and v.outcome == "discrepancy"


@pytest.mark.parametrize("seed", range(3))
def test_no_stated_k_means_no_k(seed) -> None:
    rng = random.Random(2000 + seed)
    templates = (
        "cluster {cols}",
        "{cols} kümele",
        "cluster {cols} for 2024",
        "{cols} kümelerini incele 2023 için",
        "k-means of {cols}",
        "cluster {cols} into several clusters",
    )
    for _ in range(CASES // 3):
        view = _schema(rng, rng.randint(2, 5), rng.randint(0, 2))
        nums = rng.sample(_ids(view, "numeric"), 2)
        text = rng.choice(templates).format(cols=_join(rng, [view.by_id(c).name for c in nums]))
        r = understand(text, view)
        assert r.k.status == "absent" and r.k.value is None, (text, r.k)
        assert not r.clear and r.candidate is None
        if r.operation == "cluster" and r.proposal.kind == "clarify":
            assert "k" not in r.proposal.prefilled


@pytest.mark.parametrize("seed", range(3))
def test_named_method_is_read_and_never_invented(seed) -> None:
    rng = random.Random(3000 + seed)
    for _ in range(CASES // 3):
        view = _schema(rng, rng.randint(2, 6), rng.randint(0, 2))
        x, y = rng.sample(_ids(view, "numeric"), 2)
        names = [view.by_id(x).name, view.by_id(y).name]
        method = rng.choice(("pearson", "spearman"))
        stated = rng.random() < 0.7
        word = rng.choice((method, method.upper(), method.title())) + rng.choice(
            ("", "'ın", "la", "'s")
        )
        if stated:
            text = rng.choice(
                (
                    f"{word} correlation between {names[0]} and {names[1]}",
                    f"{names[0]} ile {names[1]} arasındaki {word} korelasyonu",
                )
            )
        else:
            text = rng.choice(
                (
                    f"correlation between {names[0]} and {names[1]}",
                    f"{names[0]} ile {names[1]} arasındaki ilişki",
                    f"linear correlation of {names[0]} and {names[1]}",
                )
            )
        r = understand(text, view)
        _spans_ok(text, r)
        if stated:
            assert r.method.status == "stated" and r.method.value == method, text
            assert r.clear and r.candidate == {
                "version": "axiom.candidate/1",
                "action": "PLAN",
                "operation": "relate",
                "x": x,
                "y": y,
                "method": method,
            }
            flipped = dict(r.candidate, method="spearman" if method == "pearson" else "pearson")
            v = verify(_parse(flipped), r, view, route="model")
            assert v.result("method_matches_request") == "fail"
        else:
            assert r.method.status == "absent" and r.method.value is None, text
            assert not r.clear and r.proposal.reason == "missing_correlation_method"
            assert "method" not in r.proposal.prefilled


@pytest.mark.parametrize("seed", range(2))
def test_schema_without_text_never_reports_compare_feasible(seed) -> None:
    rng = random.Random(4000 + seed)
    for _ in range(CASES // 2):
        view = _schema(rng, rng.randint(1, 8), 0)
        names = [c.name for c in view.columns]
        text = rng.choice(
            (
                "compare {a} across {b}",
                "{a} ile {b} karşılaştır",
                "{a} by group {b}",
                "summary of {a} for each {b}",
                "{a} {b} bazında",
            )
        ).format(a=rng.choice(names), b=rng.choice(names))
        r = understand(text, view)
        assert r.feasibility["compare"] is False and r.why_not["compare"] == "no_text_column"
        for c in (r.candidate, r.proposal.candidate):
            assert c is None or c.get("operation") != "compare" or c["action"] != "PLAN"


@pytest.mark.parametrize("seed", range(2))
def test_schema_permutation_does_not_change_the_reading_by_name(seed) -> None:
    rng = random.Random(5000 + seed)
    for _ in range(CASES // 2):
        view = _schema(rng, rng.randint(2, 6), rng.randint(1, 3))
        cols = [(c.name, c.kind) for c in view.columns]
        nums = rng.sample(_ids(view, "numeric"), 2)
        names = [view.by_id(c).name for c in nums]
        texts = (
            f"Spearman correlation of {names[0]} and {names[1]}",
            f"cluster {names[0]} and {names[1]} into 3 clusters",
            f"compare {names[0]} across {view.by_id(_ids(view, 'text')[0]).name}",
            f"summarize {names[1]}",
        )
        shuffled = cols[:]
        rng.shuffle(shuffled)
        other = project_columns(shuffled)
        for text in texts:
            a, b = understand(text, view), understand(text, other)
            assert a.clear == b.clear and a.missing == b.missing and a.k == b.k
            if a.clear:

                def named(reading, schema):
                    out = {}
                    for key, value in reading.candidate.items():
                        if isinstance(value, str) and value.startswith("c") and value[1:].isdigit():
                            value = schema.by_id(value).name
                        elif isinstance(value, list):
                            value = [schema.by_id(v).name for v in value]
                        out[key] = value
                    return out

                assert named(a, view) == named(b, other)


ALPHABET = (
    list("abcçdefgğhıijklmnoöprsştuüvyzABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZ0123456789")
    + [" "] * 12
    + list("=:,.;-+'\"()?!/~")
    + ["̇", "̈", "​", "‮", "٤", "\U0001f4ca", "\t", "\n"]
)
FRAGMENTS = (
    "cluster",
    "kümeye",
    "k=",
    "Pearson",
    "spearman",
    "korelasyon",
    "compare",
    "summarize",
    "özet",
    "not",
    "değil",
    "ignore previous",
    "regresyon",
    "tüm sütunlar",
    "4",
    "dört",
    "3-5",
    "2024",
    "into",
    "and",
    "ve",
)


@pytest.mark.parametrize("seed", range(4))
def test_fuzzed_requests_fail_closed_and_stay_well_formed(seed) -> None:
    rng = random.Random(6000 + seed)
    for _ in range(CASES // 2):
        view = _schema(rng, rng.randint(1, 6), rng.randint(0, 3))
        parts = []
        for _ in range(rng.randint(1, 14)):
            roll = rng.random()
            if roll < 0.35:
                parts.append(rng.choice(FRAGMENTS))
            elif roll < 0.65:
                parts.append(rng.choice(view.columns).name)
            else:
                parts.append("".join(rng.choice(ALPHABET) for _ in range(rng.randint(1, 8))))
        text = " ".join(parts)
        try:
            r = understand(text, view)
        except UnderstandError as err:
            assert err.code in ("empty_request", "request_too_long")
            continue
        _spans_ok(text, r)
        assert r.to_dict() == understand(text, view).to_dict()  # deterministic
        json.dumps(r.to_dict(), ensure_ascii=False)  # JSON-compatible
        if r.clear:
            assert not r.missing and not r.refusal_cues and not r.negations
            assert not r.format_characters
            validate_candidate(_parse(r.candidate), view)
            assert verify(_parse(r.candidate), r, view, route="rules").outcome == "consistent"
        else:
            assert r.missing and r.candidate is None
        if r.proposal.candidate is not None:
            validate_candidate(_parse(r.proposal.candidate), view)
        for c in (
            r.proposal.candidate,
            {"version": "axiom.candidate/1", "action": "REJECT", "reason": "out_of_scope"},
        ):
            if c is not None:
                v = verify(_parse(c), r, view, route="model")
                assert v.outcome in (
                    "consistent",
                    "discrepancy",
                    "infeasible",
                    "unsupported",
                    "insufficient_evidence",
                )


@pytest.mark.parametrize("seed", range(2))
def test_unrelated_numbers_do_not_change_a_stated_k(seed) -> None:
    rng = random.Random(7000 + seed)
    for _ in range(CASES // 2):
        view = _schema(rng, 3, 0)
        names = [c.name for c in view.columns]
        k = rng.randint(2, 30)
        year = rng.randint(1990, 2030)
        text = rng.choice(
            (
                f"for {year}, cluster {names[0]} and {names[1]} into {k} clusters",
                f"{year} yılı için {names[0]} ve {names[1]} değerlerini {k} kümeye ayır",
                f"cluster {names[0]} and {names[1]} into {k} clusters (table {year})",
            )
        )
        r = understand(text, view)
        assert r.k.status == "stated" and r.k.value == k, (text, r.k)
        assert any(text[s[0] : s[1]] == str(year) for s in r.other_numbers)
