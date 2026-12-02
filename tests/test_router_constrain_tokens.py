"""INT-001B T3: the token-mask interface over invented (mock) vocabularies.

No tokenizer file, pack, weights or model is read or loaded; every vocabulary below is written by
hand in this file. Masks are checked against a brute-force reference that feeds each token's bytes
to the character automaton one by one.
"""

from __future__ import annotations

import random

import pytest

from _constrain_helpers import SMALL, THREE, oracle_accepts, read, view
from axiom_router.constrain import (
    ConstraintError,
    MaskState,
    TokenMask,
    build_grammar,
    token_vocabulary,
)

EOS = 0
HEAD = '{"version":"axiom.candidate/1","action":'


def _single_char_tokens(start: int = 1) -> dict[int, bytes]:
    return {start + i: bytes([b]) for i, b in enumerate(range(0x20, 0x7F))}


def _mock_vocabulary():
    """Single printable ASCII bytes plus multi-character, boundary-crossing, whitespace,
    non-ASCII, partial UTF-8 and malformed tokens (all invented)."""
    tokens = _single_char_tokens()
    extra = [
        HEAD.encode(),
        b'{"',
        b"version",
        b'":"',
        b"axiom.candidate/1",
        b'","',
        b"action",
        b"PLAN",
        b'"PLAN"',
        b"CLARIFY",
        b"REJECT",
        b',"operation":"',
        b"inspect",
        b"cluster",
        b"relate",
        b"compare",
        b'","columns":["',
        b'"c1"',
        b'"c1',
        b"c1",
        b"c12",
        b'"c2"',
        b'","',
        b'"]',
        b'"]}',
        b'],"k":',
        b',"k":3}',
        b"3}",
        b"23",
        b"pearson",
        b'"pearson"}',
        b"spearman",
        b"reason",
        b"missing_column",
        b'"}',
        b"}}",
        b'"}\n',
        b' "',
        b" ",
        b"\n",
        b"\t",
        b"\\u0063",
        "ü".encode(),
        "ç".encode(),
        "İ".encode(),
        b"\xc3",
        b"\xff",
        b"\xc3\x28",
        b"\xed\xa0\x80",
        "​".encode(),
        b"\x00",
    ]
    next_id = max(tokens) + 1
    for data in extra:
        tokens[next_id] = data
        next_id += 1
    return token_vocabulary(tokens, EOS)


def _grammar(text: str = "hello"):
    schema = view(THREE)
    reading = read(text, schema, SMALL)
    return schema, reading, build_grammar(schema, reading, limits=SMALL)


def _reference_allowed(grammar, vocab, gstate) -> tuple[int, ...]:
    out = []
    for tid, data in vocab.tokens:
        state = gstate
        for byte in data:
            state = grammar.step_byte(state, byte)
            if state is None:
                break
        if state is not None:
            out.append(tid)
    if grammar.is_accepting(gstate):
        out.append(vocab.eos_id)
    return tuple(sorted(out))


@pytest.mark.parametrize(
    "text",
    [
        "hello",
        "cluster alpha and beta into 3 clusters",
        "correlation of alpha and beta with pearson",
        "predict alpha",
    ],
)
def test_mask_equals_brute_force_along_random_constrained_walks(text) -> None:
    schema, reading, grammar = _grammar(text)
    vocab = _mock_vocabulary()
    mask = TokenMask(grammar, vocab)
    rng = random.Random(20261201)
    for _ in range(60):
        state = mask.start()
        out = b""
        for _step in range(400):
            allowed, steps = mask.allowed_with_steps(state)
            assert allowed == _reference_allowed(grammar, vocab, state.state)
            assert allowed, "the allowed set is never empty before the end"
            assert steps <= mask.trie_edges
            tid = rng.choice(allowed)
            state = mask.advance(state, tid)
            if state.finished:
                break
            out += dict(vocab.tokens)[tid]
        assert state.finished
        assert mask.allowed(state) == ()
        decoded = out.decode("ascii")
        assert oracle_accepts(decoded, schema, reading, SMALL)


def test_eos_only_when_complete_and_nothing_after_it() -> None:
    _, _, grammar = _grammar()
    vocab = _mock_vocabulary()
    mask = TokenMask(grammar, vocab)
    state = mask.start()
    assert EOS not in mask.allowed(state)
    with pytest.raises(ConstraintError) as exc:
        mask.advance(state, EOS)  # early end of sequence
    assert exc.value.code == "token_not_allowed"
    text = HEAD + '"REJECT","reason":"forecasting"}'
    by_bytes = {data: tid for tid, data in vocab.tokens}
    for ch in text[:-1]:
        state = mask.advance(state, by_bytes[ch.encode()])
        assert EOS not in mask.allowed(state)
    state = mask.advance(state, by_bytes[b"}"])
    assert mask.allowed(state) == (EOS,)  # complete: only the end, no late content
    for late in (b"}", b" ", b"\n", b"}}", b'"}\n'):
        with pytest.raises(ConstraintError):
            mask.advance(state, by_bytes[late])
    done = mask.advance(state, EOS)
    assert done.finished and mask.allowed(done) == ()
    with pytest.raises(ConstraintError) as exc:
        mask.advance(done, by_bytes[b"}"])
    assert exc.value.code == "finished"


def test_multi_character_tokens_cross_item_boundaries() -> None:
    _, _, grammar = _grammar("cluster alpha and beta into 3 clusters")
    vocab = _mock_vocabulary()
    mask = TokenMask(grammar, vocab)
    by_bytes = {data: tid for tid, data in vocab.tokens}
    state = mask.start()
    for piece in (HEAD.encode(), b'"PLAN"', b',"operation":"', b"cluster", b'","', b"f"):
        state = mask.advance(state, by_bytes[piece])
    for ch in b'eatures":[':
        state = mask.advance(state, by_bytes[bytes([ch])])
    allowed = set(mask.allowed(state))
    assert by_bytes[b'"c1"'] in allowed and by_bytes[b'"c1'] in allowed
    assert by_bytes[b'"c2"'] in allowed
    assert by_bytes[b"c12"] not in allowed  # needs a quote first
    state = mask.advance(state, by_bytes[b'"c1"'])
    allowed = set(mask.allowed(state))
    # beta is a named column, so the list cannot close before it is used
    assert by_bytes[b'],"k":'] not in allowed and by_bytes[b","] in allowed
    state = mask.advance(state, by_bytes[b","])
    allowed = set(mask.allowed(state))
    assert by_bytes[b'"c2"'] in allowed and by_bytes[b'"c1"'] not in allowed  # distinct
    state = mask.advance(state, by_bytes[b'"c2"'])
    allowed = set(mask.allowed(state))
    assert by_bytes[b'],"k":'] in allowed and by_bytes[b'"]'] not in allowed
    assert by_bytes[b"23"] not in allowed and by_bytes[b","] not in allowed
    state = mask.advance(state, by_bytes[b'],"k":'])
    allowed = set(mask.allowed(state))
    assert by_bytes[b"3}"] in allowed and by_bytes[b"23"] not in allowed  # k is fixed at 3
    assert by_bytes[b',"k":3}'] not in allowed
    state = mask.advance(state, by_bytes[b"3}"])
    assert mask.allowed(state) == (EOS,)


def test_whitespace_non_ascii_partial_and_malformed_utf8_tokens_are_never_allowed() -> None:
    _, _, grammar = _grammar()
    vocab = _mock_vocabulary()
    mask = TokenMask(grammar, vocab)
    never = {
        tid
        for tid, data in vocab.tokens
        if any(b >= 0x80 for b in data) or any(b in b" \t\n\r\\" for b in data) or b"\x00" in data
    }
    rng = random.Random(7)
    for _ in range(40):
        state = mask.start()
        while not state.finished:
            allowed = mask.allowed(state)
            assert not never & set(allowed)
            state = mask.advance(state, rng.choice(allowed))


def test_vocabulary_must_cover_the_grammar_alphabet_with_single_bytes() -> None:
    _, _, grammar = _grammar()
    tokens = _single_char_tokens()
    del tokens[1 + (ord("k") - 0x20)]
    tokens[500] = b"k1"  # a multi-character token is not enough to guarantee completion
    with pytest.raises(ConstraintError) as exc:
        TokenMask(grammar, token_vocabulary(tokens, EOS))
    assert exc.value.code == "vocabulary_incomplete"


@pytest.mark.parametrize(
    ("tokens", "eos"),
    [
        ({1: b""}, 0),
        ({1: "a"}, 0),
        ({0: b"a"}, 0),
        ({-1: b"a"}, 0),
        ({True: b"a"}, 0),
        ({1: b"a" * 257}, 0),
        ({1: b"a"}, -1),
        ([(1, b"a")], 0),
    ],
)
def test_vocabulary_contract(tokens, eos) -> None:
    with pytest.raises(ConstraintError) as exc:
        token_vocabulary(tokens, eos)
    assert exc.value.code == "invalid_vocabulary"


def test_unknown_token_and_bad_states() -> None:
    _, _, grammar = _grammar()
    mask = TokenMask(grammar, _mock_vocabulary())
    with pytest.raises(ConstraintError) as exc:
        mask.advance(mask.start(), 10**6)
    assert exc.value.code == "unknown_token"
    with pytest.raises(ConstraintError) as exc:
        mask.allowed("state")
    assert exc.value.code == "invalid_state"
    with pytest.raises(ConstraintError):
        TokenMask("grammar", _mock_vocabulary())
    assert mask.allowed(MaskState(None)) == ()


def test_masks_are_deterministic() -> None:
    _, _, g1 = _grammar("hello")
    _, _, g2 = _grammar("hello")
    m1, m2 = TokenMask(g1, _mock_vocabulary()), TokenMask(g2, _mock_vocabulary())
    s1, s2 = m1.start(), m2.start()
    rng = random.Random(3)
    while not s1.finished:
        a1, a2 = m1.allowed(s1), m2.allowed(s2)
        assert a1 == a2 == tuple(sorted(a1))
        tid = rng.choice(a1)
        s1, s2 = m1.advance(s1, tid), m2.advance(s2, tid)
    assert s2.finished
