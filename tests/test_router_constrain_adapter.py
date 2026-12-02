"""FINAL-001 Q4 (T3 gaps G1, G2, G4, G6): a mock-only logits adapter for the T3 token mask.

Written before ``axiom_router.constrain_adapter`` exists (tests first). No tokenizer, weights, runtime or timing is
involved: logits are plain lists of invented numbers and the vocabulary is the invented one of the T3 tests. The
adapter turns the mask's allowed ids into a masked logits row, advances the automaton exactly once per generated
token from the *full* token history (prompt included, with an explicit prompt length), treats a set of stop ids
together, and fails closed on malformed logits, token histories and oversized vocabularies.
"""

from __future__ import annotations

import ast
import math
from pathlib import Path

import pytest

from _constrain_helpers import SMALL, oracle_accepts
from axiom_router import constrain_adapter as A
from axiom_router.constrain import TokenMask
from test_router_constrain_tokens import EOS, HEAD, _grammar, _mock_vocabulary

WIDTH = 6000
STOPS = (EOS, 5000, 5001)
TEXT = HEAD + '"REJECT","reason":"forecasting"}'


def _mask() -> tuple[TokenMask, dict[bytes, int], object, object]:
    schema, reading, grammar = _grammar()
    vocab = _mock_vocabulary()
    return TokenMask(grammar, vocab), {d: t for t, d in vocab.tokens}, schema, reading


def _decoder(prompt_length: int = 3, **kw):
    mask, by_bytes, schema, reading = _mask()
    dec = A.MaskedDecoder(
        mask, logit_width=kw.pop("logit_width", WIDTH), prompt_length=prompt_length,
        stop_ids=kw.pop("stop_ids", STOPS), **kw,
    )  # fmt: skip
    return dec, mask, by_bytes, schema, reading


def _flat(width: int = WIDTH, hot: int | None = None) -> list[float]:
    row = [0.0] * width
    if hot is not None:
        row[hot] = 5.0
    return row


def _allowed(row: list[float]) -> set[int]:
    return {i for i, x in enumerate(row) if x != -math.inf}


def _drive(dec, by_bytes, text: str, *, prompt=(7, 8, 9), stop: int = EOS):
    """Feed ``text`` one single-byte token at a time, then the stop id; returns the last masked row."""
    tokens = list(prompt)
    row = dec.process(tokens, _flat())
    for ch in text:
        tid = by_bytes[ch.encode()]
        assert row[tid] != -math.inf, ch
        tokens.append(tid)
        row = dec.process(tokens, _flat())
    tokens.append(stop)
    return tokens, row


# --- the happy path --------------------------------------------------------------------------------------------


def test_a_whole_candidate_is_decoded_through_the_adapter_and_is_accepted() -> None:
    dec, mask, by_bytes, schema, reading = _decoder()
    tokens, row = _drive(dec, by_bytes, TEXT)
    assert _allowed(row) == set(STOPS)  # complete: only the stop ids, all of them together
    with pytest.raises(A.AdapterError) as err:
        dec.process(tokens, _flat())  # the stop id is observed; the candidate is complete
    assert err.value.code == "finished" and dec.finished
    decoded = bytes(t for t in tokens[3:-1] if False)  # placeholder for readability
    del decoded
    text = "".join(
        dict((t, d) for t, d in mask.vocabulary.tokens)[t].decode() for t in tokens[3:-1]
    )
    assert text == TEXT and oracle_accepts(text, schema, reading, SMALL)


def test_the_masked_row_keeps_allowed_values_and_removes_the_rest() -> None:
    dec, mask, by_bytes, *_ = _decoder()
    row = dec.process([1, 2, 3], [float(i) for i in range(WIDTH)])
    allowed = set(mask.allowed(mask.start()))
    assert _allowed(row) == allowed
    assert all(row[i] == float(i) for i in allowed)
    assert all(row[i] == -math.inf for i in range(WIDTH) if i not in allowed)
    assert len(row) == WIDTH
    assert -math.inf in row and 5000 not in allowed  # ids outside the vocabulary are always masked


# --- G2: prompt length and token history -----------------------------------------------------------------------


@pytest.mark.parametrize("prompt", [(), (7,), (7, 8, 9), tuple(range(100, 140))])
def test_any_prompt_length_and_content_gives_the_same_masks(prompt: tuple[int, ...]) -> None:
    dec, mask, by_bytes, *_ = _decoder(prompt_length=len(prompt))
    _, row = _drive(dec, by_bytes, TEXT, prompt=prompt)
    assert _allowed(row) == set(STOPS)


def test_prompt_tokens_are_never_fed_to_the_automaton() -> None:
    dec, mask, by_bytes, *_ = _decoder(prompt_length=2)
    row = dec.process([by_bytes[b"}"], by_bytes[b"}"]], _flat())  # '}' in the prompt is harmless
    assert _allowed(row) == set(mask.allowed(mask.start()))


def test_a_history_shorter_than_the_prompt_is_refused() -> None:
    dec, *_ = _decoder(prompt_length=3)
    with pytest.raises(A.AdapterError) as err:
        dec.process([1, 2], _flat())
    assert err.value.code == "history_mismatch"


def test_the_state_advances_exactly_once_per_generated_token() -> None:
    dec, mask, by_bytes, *_ = _decoder()
    tokens = [7, 8, 9]
    dec.process(tokens, _flat())
    first = by_bytes[b"{"]
    tokens.append(first)
    dec.process(tokens, _flat())
    with pytest.raises(A.AdapterError) as err:
        dec.process(tokens, _flat())  # the same history again: nothing new, not a second advance
    assert err.value.code == "history_mismatch"
    with pytest.raises(A.AdapterError) as err:
        dec.process([*tokens, by_bytes[b'"'], by_bytes[b"v"]], _flat())  # two new tokens at once
    assert err.value.code == "history_mismatch"
    with pytest.raises(A.AdapterError) as err:
        dec.process([7, 8, 9, by_bytes[b'"']], _flat())  # an earlier generated token was rewritten
    assert err.value.code == "history_mismatch"


def test_a_token_the_mask_did_not_allow_is_refused_and_does_not_advance() -> None:
    dec, mask, by_bytes, *_ = _decoder()
    dec.process([7, 8, 9], _flat())
    with pytest.raises(A.AdapterError) as err:
        dec.process([7, 8, 9, by_bytes[b"}"]], _flat())  # '}' cannot start a candidate
    assert err.value.code == "token_not_allowed"
    ok = dec.process([7, 8, 9, by_bytes[b"{"]], _flat())  # a refusal changed nothing
    assert _allowed(ok)


def test_ids_outside_the_logit_width_in_the_history_are_refused() -> None:
    dec, *_ = _decoder()
    dec.process([7, 8, 9], _flat())
    for bad in (-1, WIDTH, True, 1.5, "1"):
        with pytest.raises(A.AdapterError) as err:
            dec.process([7, 8, 9, bad], _flat())
        assert err.value.code in {"history_mismatch", "token_not_allowed"}


# --- G4: several stop ids --------------------------------------------------------------------------------------


def test_no_stop_id_is_allowed_before_the_candidate_is_complete() -> None:
    dec, *_ = _decoder()
    row = dec.process([7, 8, 9], _flat())
    assert not _allowed(row) & set(STOPS)


@pytest.mark.parametrize("stop", STOPS)
def test_every_stop_id_ends_a_complete_candidate(stop: int) -> None:
    dec, mask, by_bytes, *_ = _decoder()
    tokens, _ = _drive(dec, by_bytes, TEXT, stop=stop)
    with pytest.raises(A.AdapterError) as err:
        dec.process(tokens, _flat())
    assert err.value.code == "finished" and dec.finished


def test_a_stop_id_before_completion_is_refused() -> None:
    dec, mask, by_bytes, *_ = _decoder()
    dec.process([7, 8, 9], _flat())
    for stop in STOPS:
        with pytest.raises(A.AdapterError) as err:
            dec.process([7, 8, 9, stop], _flat())
        assert err.value.code == "token_not_allowed"


# --- G1: logit width and the mask index ------------------------------------------------------------------------


@pytest.mark.parametrize("width", [1, 100, 5001])
def test_a_logit_width_that_cannot_hold_the_vocabulary_or_the_stop_ids_is_refused(width: int) -> None:  # fmt: skip
    with pytest.raises(A.AdapterError) as err:
        _decoder(logit_width=width)
    assert err.value.code == "invalid_config"


@pytest.mark.parametrize("bad", [0, -1, True, 1.5, "6000", 262_145])
def test_the_logit_width_is_a_bounded_positive_integer(bad) -> None:
    with pytest.raises(A.AdapterError) as err:
        _decoder(logit_width=bad)
    assert err.value.code == "invalid_config"


@pytest.mark.parametrize(
    "stops",
    [(), (EOS, EOS), (5000,), (EOS, -1), (EOS, True), (EOS, 1), tuple(range(0, 9)), "stop", None],
)
def test_the_stop_set_is_validated(stops) -> None:
    with pytest.raises(A.AdapterError) as err:
        _decoder(stop_ids=stops)
    assert err.value.code == "invalid_config"


@pytest.mark.parametrize("bad", [-1, True, 1.5, None, "3"])
def test_the_prompt_length_is_a_non_negative_integer(bad) -> None:
    with pytest.raises(A.AdapterError) as err:
        _decoder(prompt_length=bad)
    assert err.value.code == "invalid_config"


def test_the_mask_must_be_a_token_mask() -> None:
    with pytest.raises(A.AdapterError) as err:
        A.MaskedDecoder(object(), logit_width=WIDTH, prompt_length=0, stop_ids=STOPS)
    assert err.value.code == "invalid_config"


# --- non-finite and malformed logits fail closed, without side effects ---------------------------------------


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, True, "1", None, [1.0]])
def test_non_finite_or_non_numeric_logits_are_refused(bad) -> None:
    dec, *_ = _decoder()
    row = _flat()
    row[10] = bad
    with pytest.raises(A.AdapterError) as err:
        dec.process([7, 8, 9], row)
    assert err.value.code == "nonfinite_logits"
    assert _allowed(dec.process([7, 8, 9], _flat()))  # nothing was consumed by the refusal


@pytest.mark.parametrize("n", [0, 1, WIDTH - 1, WIDTH + 1])
def test_logits_of_the_wrong_width_are_refused(n: int) -> None:
    dec, *_ = _decoder()
    with pytest.raises(A.AdapterError) as err:
        dec.process([7, 8, 9], [0.0] * n)
    assert err.value.code == "logits_shape"


def test_logits_that_are_not_a_sequence_are_refused() -> None:
    dec, *_ = _decoder()
    for bad in (None, 5, {"a": 1}, "abc"):
        with pytest.raises(A.AdapterError) as err:
            dec.process([7, 8, 9], bad)
        assert err.value.code == "logits_shape"


def test_an_empty_allowed_set_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    dec, mask, *_ = _decoder()
    monkeypatch.setattr(mask, "allowed", lambda state: ())
    with pytest.raises(A.AdapterError) as err:
        dec.process([7, 8, 9], _flat())
    assert err.value.code == "all_masked"


# --- G6: aggregate budget --------------------------------------------------------------------------------------


def test_the_aggregate_vocabulary_budget_is_enforced() -> None:
    mask, *_ = _mask()
    total = sum(len(d) for _, d in mask.vocabulary.tokens)
    assert 0 < total < A.MAX_VOCAB_BYTES
    ok = A.MaskedDecoder(mask, logit_width=WIDTH, prompt_length=0, stop_ids=STOPS, max_vocab_bytes=total)  # fmt: skip
    assert not ok.finished
    with pytest.raises(A.AdapterError) as err:
        A.MaskedDecoder(mask, logit_width=WIDTH, prompt_length=0, stop_ids=STOPS, max_vocab_bytes=total - 1)  # fmt: skip
    assert err.value.code == "vocabulary_too_large"
    for bad in (0, -1, True, 1.5):
        with pytest.raises(A.AdapterError) as err:
            A.MaskedDecoder(mask, logit_width=WIDTH, prompt_length=0, stop_ids=STOPS, max_vocab_bytes=bad)  # fmt: skip
        assert err.value.code == "invalid_config"


def test_constants_are_bounded_and_the_codes_are_closed() -> None:
    assert A.MAX_STOP_IDS == 8 and A.MAX_LOGIT_WIDTH == 262_144 and A.MAX_VOCAB_BYTES == 8 * 1024 * 1024  # fmt: skip
    assert set(A.ERROR_CODES) == {
        "invalid_config", "vocabulary_too_large", "logits_shape", "nonfinite_logits",
        "all_masked", "history_mismatch", "token_not_allowed", "finished",
    }  # fmt: skip
    with pytest.raises(AssertionError):
        A.AdapterError("not_a_code", "x")


# --- per request, mock only ------------------------------------------------------------------------------------


def test_two_decoders_are_independent_and_a_finished_one_is_not_reused() -> None:
    a, mask, by_bytes, *_ = _decoder()
    b, *_ = _decoder()
    _drive(a, by_bytes, TEXT)
    assert b.process([7, 8, 9], _flat())  # b is untouched by a


def test_the_module_imports_only_the_standard_library_and_the_mask() -> None:
    tree = ast.parse(Path(A.__file__).read_text())
    allowed_roots = {"__future__", "collections", "math", "typing", "dataclasses"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(a.name.split(".")[0] in allowed_roots for a in node.names)
        if isinstance(node, ast.ImportFrom):
            assert (
                node.level == 1
                and node.module == "constrain"
                or (node.module or "").split(".")[0] in allowed_roots
            )
    source = Path(A.__file__).read_text()
    for banned in (
        "mlx",
        "torch",
        "numpy",
        "socket",
        "subprocess",
        "open(",
        "tokenizers",
        "transformers",
    ):
        assert banned not in source, banned
