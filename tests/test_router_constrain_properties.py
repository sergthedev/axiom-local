"""INT-001B T3: bounded 64-column stress, state and step bounds, determinism, gold candidates of
synthetic requests, the documented limits of the approach and the import boundary.

Seeded standard-library ``random``; every schema and request is invented in code. These are design
and regression checks, not a benchmark (nothing is timed) and not an evaluation.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import random
import subprocess
import sys
from pathlib import Path

import pytest

from _constrain_helpers import SMALL, THREE, enumerate_language, oracle_accepts, read, view
from axiom.limits import DEFAULT_LIMITS, Limits
from axiom_router.constrain import ConstraintError, build_grammar
from axiom_router.contract import candidate_to_json, parse_candidate
from axiom_router.schema import project_columns
from axiom_router.understand import understand
from axiom_router.verdict import verify

ROOT = Path(__file__).resolve().parents[1]
WORDS = (
    "amber basalt cedar dune ember fjord garnet harbor iris jasper kelp lagoon marble nectar "
    "onyx pebble quartz ridge sorrel tundra umber valley willow yarrow zephyr acorn birch clover "
    "delta egret fern grove heron ivy juniper kestrel lichen maple nettle oak poppy quince reed "
    "sage thistle upland vetch wren yew aspen bramble cypress daisy elm flint gorse hazel indigo "
    "jade knoll larch moss nutmeg orchid pine quill rowan sedge teal"
).split()
assert len(set(WORDS)) >= 64

MAX_BRANCHES = 9
MAX_ID_DIGITS = 3


def _wide(kinds: str) -> object:
    """64 columns named by distinct words; ``kinds`` is 'numeric', 'mixed' or 'collide'."""
    cols = []
    for i, word in enumerate(WORDS[:64]):
        kind = "numeric" if kinds != "mixed" or i % 3 else "text"
        name = word
        if kinds == "collide" and i == 1:
            name = WORDS[0].upper()  # collides with WORDS[0] under the loose key
        cols.append((name, kind))
    return project_columns(cols)


def _check_state_bounds(grammar, state) -> None:
    assert len(state.threads) <= MAX_BRANCHES
    for _b, _i, sub, used in state.threads:
        assert used.bit_length() <= 64
        if isinstance(sub, tuple):
            assert len(sub[1]) <= MAX_ID_DIGITS
        elif isinstance(sub, str):
            assert len(sub) <= 32  # an enum prefix or at most three k digits


def _counting(grammar):
    calls = {"n": 0}
    original = grammar._addable

    def counted(*args):
        calls["n"] += 1
        return original(*args)

    grammar._addable = counted
    return calls


def _walk(grammar, rng: random.Random, comma_bias: float, max_steps: int = 2_000):
    calls = _counting(grammar)
    state, out = grammar.start, []
    for _ in range(max_steps):
        _check_state_bounds(grammar, state)
        allowed = grammar.allowed_chars(state)
        if grammar.is_accepting(state):
            assert allowed == ()
            return "".join(out), calls["n"]
        assert allowed
        ch = "," if "," in allowed and rng.random() < comma_bias else rng.choice(allowed)
        before = calls["n"]
        state = grammar.step(state, ch)
        # one character step scans the schema at most once per thread (64 ids x 9 branches)
        assert calls["n"] - before <= MAX_BRANCHES * 64
        out.append(ch)
    raise AssertionError("no completion within the step bound")


@pytest.mark.parametrize("kinds", ["numeric", "mixed", "collide"])
@pytest.mark.parametrize(
    "request_text",
    [
        "hello",
        "cluster {all} into 5 clusters",
        "summarize {some}",
        "correlation of {two} with spearman",
        "summarize all columns",
        "predict {two}",
    ],
)
def test_64_column_random_walks_complete_within_bounds_and_pass_the_oracle(
    kinds, request_text
) -> None:
    schema = _wide(kinds)
    nums = [c.name for c in schema.columns if c.kind == "numeric"]
    text = request_text.format(
        all=" ".join(nums), some=" ".join(nums[3:9]), two=" and ".join(nums[4:6])
    )
    reading = understand(text, schema)
    grammar = build_grammar(schema, reading)
    assert len(grammar.branch_names) <= MAX_BRANCHES
    rng = random.Random(int(hashlib.sha256((kinds + request_text).encode()).hexdigest()[:8], 16))
    longest = 0
    for i in range(12):
        out, _calls = _walk(grammar, rng, comma_bias=0.97 if i % 2 else 0.2)
        longest = max(longest, len(out))
        assert len(out.encode()) <= 4096
        assert oracle_accepts(out, schema, reading, DEFAULT_LIMITS), out
    assert longest > 100  # long lists were exercised, never enumerated


def test_64_features_are_reachable_and_the_cap_holds() -> None:
    schema = _wide("numeric")
    grammar = build_grammar(schema, understand("hello", schema))
    ids = [f"c{i}" for i in range(1, 65)]
    full = (
        '{"version":"axiom.candidate/1","action":"PLAN","operation":"cluster","features":'
        + json.dumps(ids, separators=(",", ":"))
        + ',"k":64}'
    )
    assert grammar.accepts(full)
    capped = build_grammar(
        schema, understand("hello", schema), limits=Limits(max_cluster_features=10)
    )
    assert not capped.accepts(full)
    ten = full.replace(
        json.dumps(ids, separators=(",", ":")), json.dumps(ids[:10], separators=(",", ":"))
    )
    assert capped.accepts(ten)
    assert capped.feed(capped.start, ten.split(',"k"')[0][:-1] + ",") is None  # no 11th feature


def test_mutated_64_column_strings_agree_with_the_oracle() -> None:
    """Independently checked negatives: one-character mutations of accepted strings."""
    schema = _wide("mixed")
    reading = understand("hello", schema)
    grammar = build_grammar(schema, reading)
    rng = random.Random(99)
    pool = list(grammar.alphabet) + [" ", "\n", "\\", "x", "ü"]
    checked = 0
    for _ in range(25):
        out, _ = _walk(grammar, rng, comma_bias=0.6)
        for _ in range(12):
            pos = rng.randrange(len(out))
            mutated = out[:pos] + rng.choice(pool) + out[pos + 1 :]
            if rng.random() < 0.3:
                mutated = out[:pos] + out[pos + 1 :]  # a deletion
            assert grammar.accepts(mutated) == oracle_accepts(
                mutated, schema, reading, DEFAULT_LIMITS
            )
            checked += 1
    assert checked == 300


# --------------------------------------------------------------------------- gold candidates


def _gen_requests(rng: random.Random, schema) -> list[str]:
    nums = [c.name for c in schema.columns if c.kind == "numeric"]
    texts = [c.name for c in schema.columns if c.kind == "text"]
    out = []
    for _ in range(30):
        pick = rng.sample(nums, min(len(nums), rng.randint(1, 3))) if nums else []
        k = rng.randint(1, 9)
        templates = [
            f"summarize {' and '.join(pick)}",
            f"cluster {' and '.join(pick)} into {k} clusters",
            f"cluster {' and '.join(pick)}",
            f"correlation of {' and '.join(pick[:2])}",
            f"correlation of {' and '.join(pick[:2])} with {rng.choice(['pearson', 'spearman'])}",
            f"{' ve '.join(pick)} sütunlarını {k} kümeye ayır",
            f"forecast {' and '.join(pick)}",
            f"do not summarize {' and '.join(pick)}",
            "summarize all columns",
        ]
        if texts and nums:
            templates.append(f"compare {pick[0]} by {rng.choice(texts)}")
        out.append(rng.choice(templates))
    return out


@pytest.mark.parametrize("seed", range(4))
def test_gold_candidates_of_synthetic_requests_are_accepted(seed) -> None:
    """(c) the clear candidate and every proposal candidate of the T2 reading are accepted."""
    rng = random.Random(3300 + seed)
    accepted_plans = 0
    for _ in range(4):
        words = rng.sample(WORDS, 6)
        cols = [(w, "numeric") for w in words[:4]] + [(w, "text") for w in words[4 : 4 + seed % 3]]
        schema = project_columns(cols)
        for text in _gen_requests(rng, schema):
            reading = understand(text, schema, limits=SMALL)
            grammar = build_grammar(schema, reading, limits=SMALL)
            for gold in (reading.candidate, reading.proposal.candidate):
                if gold is None:
                    continue
                canonical = candidate_to_json(parse_candidate(json.dumps(gold)))
                assert grammar.accepts(canonical), (text, canonical)
                accepted_plans += gold["action"] == "PLAN"
    assert accepted_plans > 10


def test_recorded_request_shapes() -> None:
    """STUDIO-005 shapes (header names and kinds only): the recorded Compare candidate on the
    all-numeric schema is unreachable; the recorded clarification stays reachable (abstention is
    never removed) and the verifier, not the grammar, reports its discrepancy."""
    from _understand_fixtures import (
        MACRO_SHAPE,
        PROVINCES_SHAPE,
        RECORDED_CANDIDATE_1,
        RECORDED_CANDIDATE_3,
        REQUEST_1,
        REQUEST_3,
    )

    macro = project_columns(list(MACRO_SHAPE))
    reading = understand(REQUEST_1, macro)
    grammar = build_grammar(macro, reading)
    assert not grammar.accepts(RECORDED_CANDIDATE_1)
    assert grammar.facts["excluded_operations"]["compare"] == "infeasible"
    assert grammar.plan_operations == ("relate",)
    gold = candidate_to_json(parse_candidate(json.dumps(reading.proposal.candidate)))
    assert grammar.accepts(gold)

    prov = project_columns(list(PROVINCES_SHAPE))
    reading = understand(REQUEST_3, prov)
    grammar = build_grammar(prov, reading)
    assert grammar.facts["k"]["enforced"] == 4
    assert grammar.accepts(RECORDED_CANDIDATE_3)
    assert verify(parse_candidate(RECORDED_CANDIDATE_3), reading, prov, route="model").outcome == (
        "discrepancy"
    )
    assert not grammar.accepts(
        '{"version":"axiom.candidate/1","action":"PLAN","operation":"cluster",'
        '"features":["c5","c8"],"k":3}'
    )


# --------------------------------------------------------------------------- documented limits


def test_known_limits_structure_and_feasibility_are_not_meaning() -> None:
    """(e) accepted is not correct: the grammar admits plans the verifier cannot call consistent."""
    schema = view(THREE)
    cases = [
        # no request facts: any feasible plan, any k within limits
        ("hello", '"operation":"cluster","features":["c2"],"k":2}'),
        # method absent: both methods are admitted; the person may have meant either
        (
            "correlation of alpha and beta",
            '"operation":"relate","x":"c1","y":"c2","method":"pearson"}',
        ),
        # (review revision: a blocked reading, e.g. a negation, now admits no plan at all; see
        # tests/test_router_t3_revision.py)
        # a suggestion never constrains, so an unrelated column is admitted
        ("summarize alphas", '"operation":"inspect","columns":["c3"]}'),
    ]
    for text, tail in cases:
        reading = read(text, schema, SMALL)
        grammar = build_grammar(schema, reading, limits=SMALL)
        plan = '{"version":"axiom.candidate/1","action":"PLAN",' + tail
        assert grammar.accepts(plan), text
        outcome = verify(
            parse_candidate(plan), reading, schema, route="model", limits=SMALL
        ).outcome
        assert outcome == "insufficient_evidence", (text, outcome)


# --------------------------------------------------------------------------- determinism

_DIGEST_CODE = """
import hashlib, json, sys
sys.path.insert(0, {tests!r})
from _constrain_helpers import SMALL, THREE, enumerate_language, read, view
from axiom_router.constrain import build_grammar
h = hashlib.sha256()
for text in ("hello", "cluster alpha and beta into 3 clusters", "summarize all columns"):
    s = view(THREE)
    g = build_grammar(s, read(text, s, SMALL), limits=SMALL)
    h.update(json.dumps(g.facts, sort_keys=True).encode())
    for item in enumerate_language(g):
        h.update(item.encode() + b"\\n")
print(h.hexdigest())
"""


def test_language_and_facts_are_identical_across_processes_and_hash_seeds() -> None:
    code = _DIGEST_CODE.format(tests=str(ROOT / "tests"))
    digests = set()
    for seed in ("0", "12345"):
        env = {**os.environ, "PYTHONHASHSEED": seed}
        out = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, check=True, env=env
        )
        digests.add(out.stdout.strip())
    local = hashlib.sha256()
    for text in ("hello", "cluster alpha and beta into 3 clusters", "summarize all columns"):
        s = view(THREE)
        g = build_grammar(s, read(text, s, SMALL), limits=SMALL)
        local.update(json.dumps(g.facts, sort_keys=True).encode())
        for item in enumerate_language(g):
            local.update(item.encode() + b"\n")
    assert digests == {local.hexdigest()}


# --------------------------------------------------------------------------- boundary

ALLOWED_IMPORTS = {"__future__", "re", "collections.abc", "dataclasses", "typing", "axiom.limits"}
ALLOWED_RELATIVE = {"contract", "schema", "understand", "verdict"}


def test_module_imports_no_model_runtime_and_calls_nothing_dangerous() -> None:
    tree = ast.parse((ROOT / "src" / "axiom_router" / "constrain.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name in ALLOWED_IMPORTS, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                assert node.module in ALLOWED_RELATIVE, node.module
            else:
                assert node.module in ALLOWED_IMPORTS, node.module
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in ("eval", "exec", "compile", "open", "__import__")
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
        n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
    }
    forbidden = {"logging", "print", "Guard", "execute", "confirm", "socket", "urllib", "Path"}
    assert not names & forbidden, names & forbidden


# FINAL-001 Q4: the mock-only logits adapter is the single permitted importer of the constraint.
# It is not imported by the Guard, the Service or any runtime path (asserted below).
CONSTRAINT_IMPORTERS = {"constrain_adapter.py"}


def test_nothing_imports_the_constraint_and_no_model_runtime_loads() -> None:
    for path in sorted((ROOT / "src").rglob("*.py")):
        if path.name == "constrain.py" or path.name in CONSTRAINT_IMPORTERS:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                names = [node.module or "", *(a.name for a in node.names)]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            else:
                continue
            assert not any(n.split(".")[-1] == "constrain" for n in names), path
    code = (
        "import sys, axiom_router.constrain; "
        "bad = [m for m in ('mlx', 'mlx_lm', 'torch', 'transformers', 'tokenizers', "
        "'safetensors', 'huggingface_hub', 'llguidance', 'xgrammar', 'outlines', "
        "'sentence_transformers') if m in sys.modules]; print(','.join(bad))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == ""


# The reviewed T2 modules at the pinned base e606b44 (LF-normalized): T3 does not change them.
T2_PINNED = {
    "src/axiom_router/understand.py": (
        "51b7090aebc718d465fab0f5b0d42712871b2ac124483880afa98fc90c48dc18"
    ),
    "src/axiom_router/verdict.py": (
        "b786c80ba524711b1069b6ab041b95c9b4794010c17cc31289802a190cf1df9b"
    ),
}


@pytest.mark.parametrize("path", sorted(T2_PINNED))
def test_reviewed_t2_modules_are_unchanged(path) -> None:
    data = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(data).hexdigest() == T2_PINNED[path]


def test_wide_schema_is_refused_not_cut() -> None:
    schema = project_columns([(f"w{i}", "numeric") for i in range(65)])
    small = project_columns([("w1", "numeric")])
    with pytest.raises(ConstraintError) as exc:
        build_grammar(schema, understand("hello", small))
    assert exc.value.code == "schema_too_wide"


def test_enumeration_helper_is_exact_on_a_one_column_schema() -> None:
    schema = project_columns([("alpha", "numeric")])
    grammar = build_grammar(schema, understand("summarize alpha", schema), limits=SMALL)
    plans = [s for s in enumerate_language(grammar) if '"PLAN"' in s]
    assert plans == [
        '{"version":"axiom.candidate/1","action":"PLAN","operation":"inspect","columns":["c1"]}'
    ]


def test_nothing_imports_the_mock_adapter() -> None:
    for path in sorted((ROOT / "src").rglob("*.py")):
        if path.name == "constrain_adapter.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                names = [node.module or "", *(a.name for a in node.names)]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            else:
                continue
            assert not any(n.split(".")[-1] == "constrain_adapter" for n in names), path
